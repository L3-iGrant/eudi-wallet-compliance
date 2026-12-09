"""The references to validation data of annex A and the time-stamps on
them, sigRTst and rfsTst."""

from datetime import datetime, timedelta, timezone

import cbor2
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509 import ocsp

from cb_ades import (
    CertHash,
    CertificateReference,
    ConformanceError,
    CrlReference,
    OcspReference,
    References,
    TimestampError,
    UnsignedHeader,
    labels,
    sign,
    verify,
)


def make_crl(ca) -> x509.CertificateRevocationList:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return (
        x509.CertificateRevocationListBuilder()
        .issuer_name(ca.certificate.subject)
        .last_update(now)
        .next_update(now + timedelta(days=1))
        .add_extension(x509.CRLNumber(7), critical=False)
        .sign(ca.key, hashes.SHA256())
    )


def make_ocsp_response(ca, certificate: x509.Certificate) -> bytes:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    response = (
        ocsp.OCSPResponseBuilder()
        .add_response(
            cert=certificate,
            issuer=ca.certificate,
            algorithm=hashes.SHA256(),
            cert_status=ocsp.OCSPCertStatus.GOOD,
            this_update=now,
            next_update=now + timedelta(days=1),
            revocation_time=None,
            revocation_reason=None,
        )
        .responder_id(ocsp.OCSPResponderEncoding.NAME, ca.certificate)
        .sign(ca.key, hashes.SHA256())
    )
    return response.public_bytes(Encoding.DER)


def b_t_signature(signer, tsa):
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    return signature


def test_references_to_a_certificate_a_crl_and_an_ocsp_response(ca, alice):
    crl = make_crl(ca)
    response = make_ocsp_response(ca, alice.certificate)
    refs = References(
        certificates=[
            CertificateReference.of(
                ca.certificate, x5u="http://example.com/ca.der"
            )
        ],
        crls=[CrlReference.of(crl)],
        ocsps=[OcspReference.of(response)],
    )

    item = refs.to_cbor()

    assert item[1] == [
        {
            1: CertHash.of_certificate(ca.certificate).to_cbor(),
            3: cbor2.CBORTag(32, "http://example.com/ca.der"),
        }
    ]
    crl_id = item[2][1][0][2]
    assert crl_id[1] == ca.certificate.subject.public_bytes()
    assert crl_id[2] == cbor2.CBORTag(
        0, crl.last_update_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    assert crl_id[3] == 7
    ocsp_id = item[2][2][0][2]
    assert ocsp_id[1] == {1: ca.certificate.subject.public_bytes()}
    assert item[2][2][0][1] == CertHash.of(response).to_cbor()
    assert References.from_cbor(cbor2.loads(cbor2.dumps(item))) == refs


def test_the_time_stamps_on_references(signer, tsa, ca):
    signature = b_t_signature(signer, tsa)
    signature.add_references(
        References(certificates=[CertificateReference.of(ca.certificate)])
    )
    signature.add_references_timestamp(
        tsa(signature.references_timestamp_input())
    )
    signature.add_references_timestamp(
        tsa(signature.references_timestamp_input(with_signature_value=False)),
        with_signature_value=False,
    )

    result = verify(signature.encode())

    assert [h.kind for h in result.signature.unsigned] == [
        "sigTst",
        "refs",
        "sigRTst",
        "rfsTst",
    ]
    assert [t.kind for t in result.timestamps] == [
        "sigTst",
        "sigRTst",
        "rfsTst",
    ]
    assert result.level == "B-T"
    elements = signature.unprotected[labels.U_HEADERS]
    assert cbor2.loads(signature.references_timestamp_input()) == [
        signature.signature_value,
        elements[0],
        elements[1],
    ]
    assert cbor2.loads(
        signature.references_timestamp_input(with_signature_value=False)
    ) == [
        elements[0],
        elements[1],
    ]


def test_a_time_stamp_on_references_needs_references(signer, tsa):
    signature = sign(b"the document", signer)

    with pytest.raises(ValueError, match="needs the refs element"):
        signature.add_references_timestamp(tsa(b"anything"))

    signature.append_unsigned(
        UnsignedHeader.signature_and_references_timestamp(tsa(b"anything"))
    )
    with pytest.raises(
        ConformanceError, match="sigRTst needs the refs element"
    ):
        verify(signature.encode())


def test_references_must_not_name_the_signing_certificate(signer, alice):
    signature = sign(b"the document", signer)
    signature.add_references(
        References(certificates=[CertificateReference.of(alice.certificate)])
    )

    with pytest.raises(ConformanceError, match="signing certificate"):
        verify(signature.encode())


def test_a_changed_reference_is_caught_by_its_time_stamp(signer, tsa, ca, bob):
    signature = b_t_signature(signer, tsa)
    signature.add_references(
        References(certificates=[CertificateReference.of(ca.certificate)])
    )
    signature.add_references_timestamp(
        tsa(signature.references_timestamp_input())
    )
    changed = UnsignedHeader.references(
        References(certificates=[CertificateReference.of(bob.certificate)])
    )
    signature.unprotected[labels.U_HEADERS][1] = changed.encoded

    with pytest.raises(TimestampError, match="sigRTst"):
        verify(signature.encode())
