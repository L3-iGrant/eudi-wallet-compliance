"""The CBOR form of the clause 5 types: each type encodes to the map or
array of the specification and reads back to the same value."""

import cbor2
import pytest

from cb_ades import (
    AttributeItem,
    CertHash,
    CertifiedAttribute,
    DetachedReferences,
    FormatError,
    ObjectId,
    PkiObject,
    PolicyQualifier,
    SignaturePolicyIdentifier,
    SignatureProductionPlace,
    SignedHeaders,
    SignerAttributes,
    SignerCommitment,
    TimestampContainer,
    UserNotice,
    labels,
)
from cb_ades.algorithms import ES256, SHA256


def uri(value: str) -> cbor2.CBORTag:
    return cbor2.CBORTag(32, value)


def test_object_id_is_a_map_with_uri_tags():
    object_id = ObjectId(
        "urn:oid:1.2.3", "A policy", ["http://example.com/policy.pdf"]
    )

    assert object_id.to_cbor() == {
        1: uri("urn:oid:1.2.3"),
        2: "A policy",
        3: [uri("http://example.com/policy.pdf")],
    }
    assert ObjectId.from_cbor(object_id.to_cbor()) == object_id


def test_object_id_needs_the_id():
    with pytest.raises(FormatError, match="id member"):
        ObjectId.from_cbor({2: "no id"})


def test_pki_object_is_der_by_default():
    pki_object = PkiObject(b"\x30\x00")

    assert pki_object.to_cbor() == {1: b"\x30\x00"}
    assert pki_object.is_der
    assert PkiObject.from_cbor(
        {1: b"\x30\x00", 2: uri("http://example.com/pem")}
    ).encoding == ("http://example.com/pem")


def test_timestamp_container_wraps_tokens_as_rfc3161_by_default():
    container = TimestampContainer.of(b"token-1", b"token-2")

    assert container.to_cbor() == {1: [{1: b"token-1"}, {1: b"token-2"}]}
    assert all(token.is_rfc3161 for token in container.tokens)
    assert TimestampContainer.from_cbor(container.to_cbor()) == container


def test_cert_hash_digests_the_certificate(alice):
    cert_hash = CertHash.of_certificate(alice.certificate)

    assert cert_hash.alg == SHA256
    assert len(cert_hash.value) == 32
    assert cert_hash.matches_certificate(alice.certificate)
    assert cert_hash.to_cbor() == [SHA256, cert_hash.value]


def test_signer_commitment_of_a_commitment_type():
    commitment = SignerCommitment.of(labels.PROOF_OF_APPROVAL)

    assert commitment.to_cbor() == {1: {1: uri(labels.PROOF_OF_APPROVAL)}}
    assert SignerCommitment.from_cbor(commitment.to_cbor()) == commitment


def test_production_place_uses_the_postal_address_keys():
    place = SignatureProductionPlace(
        country="SE", locality="Stockholm", postal_code="111 22"
    )

    assert place.to_cbor() == {1: "SE", 2: "Stockholm", 5: "111 22"}
    assert SignatureProductionPlace.from_cbor(place.to_cbor()) == place


def test_production_place_needs_a_member():
    with pytest.raises(FormatError, match="at least one member"):
        SignatureProductionPlace().to_cbor()


def test_signer_attributes_hold_certified_claimed_and_asserted_attributes():
    attributes = SignerAttributes(
        certified=[CertifiedAttribute(PkiObject(b"attr-cert"))],
        signed_assertions=[AttributeItem("application/vc+jwt", ["eyJ..."])],
        claimed=[AttributeItem("text/plain", ["CFO", "Board member"])],
    )

    assert attributes.to_cbor() == {
        1: [{1: {1: b"attr-cert"}}],
        2: [["application/vc+jwt", "eyJ..."]],
        3: [["text/plain", "CFO", "Board member"]],
    }
    assert SignerAttributes.from_cbor(attributes.to_cbor()) == attributes


def test_attribute_item_also_reads_the_values_as_one_array():
    item = AttributeItem.from_cbor(["text/plain", ["CFO", "Board member"]])

    assert item == AttributeItem("text/plain", ["CFO", "Board member"])


def test_signature_policy_identifier_with_qualifiers():
    policy = SignaturePolicyIdentifier(
        id=ObjectId("http://example.com/policy"),
        digest=CertHash(SHA256, b"\x01" * 32),
        digest_per_spec=True,
        qualifiers=[
            PolicyQualifier(uri="http://example.com/policy.pdf"),
            PolicyQualifier(user_notice=UserNotice(text="Read the policy")),
            PolicyQualifier(spec=ObjectId("http://example.com/policy-syntax")),
        ],
    )

    assert policy.to_cbor() == {
        1: {1: uri("http://example.com/policy")},
        2: [SHA256, b"\x01" * 32],
        3: True,
        4: [
            {1: uri("http://example.com/policy.pdf")},
            {2: {2: "Read the policy"}},
            {3: {1: uri("http://example.com/policy-syntax")}},
        ],
    }
    assert SignaturePolicyIdentifier.from_cbor(policy.to_cbor()) == policy


def test_digest_per_spec_needs_the_spec_qualifier():
    policy = SignaturePolicyIdentifier(
        ObjectId("http://example.com/policy"),
        CertHash(SHA256, b"\x01" * 32),
        digest_per_spec=True,
    )

    with pytest.raises(FormatError, match="spDSpec"):
        policy.to_cbor()


def test_detached_references_by_uri_hash_carry_the_digests():
    references = DetachedReferences.by_uri_hash(
        ["http://example.com/a", "http://example.com/b"],
        [b"object a", b"object b"],
    )

    assert references.by_hash
    assert references.to_cbor() == {
        1: uri(labels.OBJECT_ID_BY_URI_HASH),
        2: ["http://example.com/a", "http://example.com/b"],
        3: SHA256,
        4: [CertHash.of(b"object a").value, CertHash.of(b"object b").value],
    }
    assert DetachedReferences.from_cbor(references.to_cbor()) == references


def test_detached_references_by_uri_reject_digests():
    with pytest.raises(FormatError, match="ObjectIdByURI has no hashM"):
        DetachedReferences.from_cbor(
            {
                1: uri(labels.OBJECT_ID_BY_URI),
                2: ["http://example.com/a"],
                3: SHA256,
                4: [b"x"],
            }
        )


def test_signed_headers_map_uses_the_labels_of_the_specification(alice):
    headers = SignedHeaders(
        alg=ES256,
        cwt_claims={labels.IAT: 1_800_000_000},
        x5t=CertHash.of_certificate(alice.certificate),
        commitments=[SignerCommitment.of(labels.PROOF_OF_ORIGIN)],
        production_place=SignatureProductionPlace(country="SE"),
        other={"vendor": "x"},
    )

    assert headers.to_map() == {
        labels.ALG: ES256,
        labels.CWT_CLAIMS: {labels.IAT: 1_800_000_000},
        labels.X5T: headers.x5t.to_cbor(),
        labels.SR_CMS: [{1: {1: uri(labels.PROOF_OF_ORIGIN)}}],
        labels.SIG_PL: {1: "SE"},
        "vendor": "x",
    }
    assert SignedHeaders.decode(headers.encode()) == headers
    assert headers.signed_at.year == 2027


def test_x5chain_is_a_byte_string_for_one_certificate_and_an_array_for_more():
    one = SignedHeaders(x5chain=[b"cert"])
    two = SignedHeaders(x5chain=[b"cert", b"ca"])

    assert one.to_map() == {labels.X5CHAIN: b"cert"}
    assert two.to_map() == {labels.X5CHAIN: [b"cert", b"ca"]}
    assert SignedHeaders.from_map(one.to_map()).x5chain == [b"cert"]
    assert SignedHeaders.from_map(two.to_map()).x5chain == [b"cert", b"ca"]


def test_x5ts_needs_at_least_two_references():
    with pytest.raises(FormatError, match="at least 2"):
        SignedHeaders.from_map({labels.X5TS: [[SHA256, b"\x01" * 32]]})
