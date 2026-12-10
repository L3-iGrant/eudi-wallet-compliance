"""Time-stamps: RFC 3161 tokens, the signature time-stamp of level B-T,
the payload time-stamp adoTst, and the other unsigned elements."""

from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.serialization import Encoding

from cb_ades import (
    CbAdesSignature,
    CertHash,
    ConformanceError,
    ObjectId,
    Rfc3161Token,
    SignaturePolicyIdentifier,
    SignaturePolicyStore,
    SignedHeaders,
    Signer,
    TimestampContainer,
    UnsignedHeader,
    ValidationData,
    labels,
    sign,
    timestamps,
    verify,
)
from cb_ades.errors import SignatureError, TimestampError
from cb_ades.tests.conftest import make_identity, make_tsa


def test_a_token_is_parsed_with_its_time_and_imprint(tsa):
    token = Rfc3161Token.parse(tsa(b"data"))

    assert token.covers(b"data")
    assert not token.covers(b"other data")
    assert token.hash_algorithm == "sha256"
    assert token.time.tzinfo is not None
    assert token.certificates[0].subject.rfc4514_string() == "CN=Test TSA"


def test_the_test_tsa_names_its_certificate_with_sha256(tsa):
    """ESSCertIDv2 (RFC 5816), not the SHA-1 ESSCertID: validators that
    follow TS 119 312 do not accept SHA-1."""
    from asn1crypto import cms

    signed_data = cms.ContentInfo.load(tsa(b"data"))["content"]
    attributes = {
        a["type"].native: a["values"][0]
        for a in signed_data["signer_infos"][0]["signed_attrs"]
    }

    assert "signing_certificate" not in attributes
    cert_id = attributes["signing_certificate_v2"]["certs"][0]
    assert cert_id["hash_algorithm"]["algorithm"].native == "sha256"


def test_something_else_is_not_a_token():
    with pytest.raises(TimestampError, match="Not an RFC 3161"):
        Rfc3161Token.parse(b"not a token")


def test_a_signature_time_stamp_makes_a_b_t_signature(signer, tsa):
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )

    result = verify(signature.encode())

    assert [t.kind for t in result.timestamps] == ["sigTst"]
    assert result.timestamps[0].time >= result.signed_at
    assert result.signature.unsigned[0].kind == "sigTst"


def test_a_time_stamp_over_other_data_is_refused(signer, tsa):
    signature = sign(b"the document", signer)

    with pytest.raises(
        TimestampError, match="does not cover the signature value"
    ):
        signature.add_signature_timestamp(tsa(b"other data"))


def test_a_replaced_signature_time_stamp_fails_verification(signer, tsa):
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    other = UnsignedHeader.signature_timestamp(tsa(b"other data"))
    signature.unprotected[labels.U_HEADERS][0] = other.encoded

    with pytest.raises(TimestampError, match="sigTst"):
        verify(signature.encode())


def test_a_signature_time_stamp_after_the_certificate_expiry_is_refused(
    ca, tsa_identity
):
    short_lived = make_identity("Short lived", issuer=ca, valid_days=1)
    signer = Signer(
        short_lived.certificate, [ca.certificate], private_key=short_lived.key
    )
    late_tsa = make_tsa(
        tsa_identity, fixed_time=datetime.now(timezone.utc) + timedelta(days=2)
    )
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        late_tsa(signature.signature_timestamp_input())
    )

    with pytest.raises(TimestampError, match="expiry"):
        verify(signature.encode())


def test_a_signature_time_stamp_holds_one_token(signer, tsa):
    signature = sign(b"the document", signer)
    value = signature.signature_timestamp_input()
    signature.append_unsigned(
        UnsignedHeader.signature_timestamp(tsa(value), tsa(value))
    )

    with pytest.raises(ConformanceError, match="one time-stamp"):
        verify(signature.encode())


def test_a_payload_time_stamp_proves_the_payload_existed_before_signing(
    signer, tsa
):
    token = tsa(timestamps.payload_timestamp_input(b"the document"))
    headers = SignedHeaders(payload_timestamps=TimestampContainer.of(token))

    signed_at = datetime.now(timezone.utc) + timedelta(seconds=1)

    signature = sign(b"the document", signer, headers, signed_at=signed_at)
    result = verify(signature.encode())

    assert [t.kind for t in result.timestamps] == ["adoTst"]
    assert result.timestamps[0].time <= result.signed_at


def test_a_payload_time_stamp_over_other_data_fails(signer, tsa):
    token = tsa(timestamps.payload_timestamp_input(b"other document"))
    headers = SignedHeaders(payload_timestamps=TimestampContainer.of(token))
    signature = sign(b"the document", signer, headers)

    with pytest.raises(TimestampError, match="adoTst"):
        verify(signature.encode())


def test_a_payload_time_stamp_of_a_detached_payload(signer, tsa):
    token = tsa(timestamps.payload_timestamp_input(b"the document"))
    headers = SignedHeaders(payload_timestamps=TimestampContainer.of(token))
    signature = sign(b"the document", signer, headers, detached=True)

    result = verify(signature.encode(), detached_payload=b"the document")

    assert result.timestamps[0].kind == "adoTst"


def test_baseline_signatures_carry_only_rfc_3161_tokens(signer):
    container = TimestampContainer.of(b"token")
    container.tokens[0].type = "other"
    signature = sign(b"the document", signer)
    signature.append_unsigned(UnsignedHeader.of(labels.SIG_TST, container))

    with pytest.raises(ConformanceError, match="RFC 3161"):
        verify(signature.encode())


def test_the_chain_travels_unsigned_when_only_its_digest_is_signed(
    signer, alice, ca, tsa
):
    signature = sign(b"the document", signer, certificate_reference="x5t")
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )

    read = CbAdesSignature.decode(signature.encode())

    assert [h.kind for h in read.unsigned] == ["x5chain", "sigTst"]
    assert read.certificates == [alice.certificate, ca.certificate]
    assert verify(read).signing_certificate == alice.certificate


def test_a_swapped_unsigned_chain_does_not_match_the_digest(signer, bob, ca):
    signature = sign(b"the document", signer, certificate_reference="x5t")
    swapped = UnsignedHeader.x5chain([bob.certificate, ca.certificate])
    signature.unprotected[labels.U_HEADERS][0] = swapped.encoded

    with pytest.raises(SignatureError, match="x5t does not match"):
        verify(signature.encode())


def test_validation_data_holds_certificates_and_revocation_values(signer, ca):
    signature = sign(b"the document", signer)
    signature.add_validation_data(
        ValidationData.of([ca.certificate], ocsps=[b"ocsp-response"])
    )

    data = CbAdesSignature.decode(signature.encode()).unsigned[0].value

    assert data.x509_certificates == [ca.certificate]
    assert data.ocsps[0].value == b"ocsp-response"
    assert data.to_cbor() == {
        1: [{1: {1: ca.certificate.public_bytes(Encoding.DER)}}],
        2: {2: [{1: b"ocsp-response"}]},
    }


def test_the_policy_store_carries_the_document_of_the_signed_policy(signer):
    document = b"the signature policy"
    headers = SignedHeaders(
        policy=SignaturePolicyIdentifier(
            ObjectId("http://example.com/policy"), CertHash.of(document)
        )
    )
    signature = sign(b"the document", signer, headers)
    signature.add_policy_store(SignaturePolicyStore(document=document))

    read = verify(signature.encode()).signature.unsigned[0].value

    assert read == SignaturePolicyStore(document=document)


def test_the_policy_store_must_match_the_signed_digest(signer):
    headers = SignedHeaders(
        policy=SignaturePolicyIdentifier(
            ObjectId("http://example.com/policy"), CertHash.of(b"policy")
        )
    )
    signature = sign(b"the document", signer, headers)
    signature.add_policy_store(SignaturePolicyStore(document=b"another policy"))

    with pytest.raises(SignatureError, match="does not match the digest"):
        verify(signature.encode())


def test_the_policy_store_needs_a_signed_policy(signer):
    signature = sign(b"the document", signer)
    signature.add_policy_store(
        SignaturePolicyStore(local_uri="file:///policies/1")
    )

    with pytest.raises(ConformanceError, match="sigPId"):
        verify(signature.encode())
