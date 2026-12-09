"""PKI validation on pyhanko: the signing certificate path, the
time-stamp tokens and the counter signatures, with the trust roots given
and the validation data of the signature."""

from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes

from cb_ades import Signer, ValidationData, countersign, sign, verify
from cb_ades.pki import PkiError, validate_pki_sync
from cb_ades.tests.conftest import make_identity, make_tsa


def b_lt_signature(signer, tsa, ca, tsa_identity):
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    signature.add_validation_data(
        ValidationData.of([ca.certificate, tsa_identity.certificate])
    )
    return signature


def test_a_trusted_signature_and_time_stamp(signer, tsa, ca, tsa_identity):
    signature = b_lt_signature(signer, tsa, ca, tsa_identity)
    result = verify(signature.encode())

    validation = validate_pki_sync(result, [ca.certificate])

    assert validation.signing_certificate_path.pkix_len == 1
    assert validation.moment == result.timestamps[0].time
    assert [s.trusted for s in validation.timestamps] == [True]


def test_an_unknown_root_is_not_trusted(signer, tsa, ca, tsa_identity):
    signature = b_lt_signature(signer, tsa, ca, tsa_identity)
    other_ca = make_identity("Other CA", ca=True)

    with pytest.raises(PkiError, match="signing certificate is not trusted"):
        validate_pki_sync(verify(signature.encode()), [other_ca.certificate])


def test_a_time_stamp_of_an_unknown_authority_is_not_trusted(signer, ca):
    rogue_ca = make_identity("Rogue CA", ca=True)
    rogue_tsa = make_tsa(
        make_identity(
            "Rogue TSA", issuer=rogue_ca, rsa_key=True, time_stamping=True
        )
    )
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        rogue_tsa(signature.signature_timestamp_input())
    )

    with pytest.raises(PkiError, match="sigTst time-stamp is not trusted"):
        validate_pki_sync(verify(signature.encode()), [ca.certificate])


def test_the_moment_is_now_without_a_signature_time_stamp(signer, ca):
    signature = sign(b"the document", signer)
    before = datetime.now(timezone.utc)

    validation = validate_pki_sync(verify(signature.encode()), [ca.certificate])

    assert validation.moment >= before
    assert validation.timestamps == []


def test_a_revoked_signing_certificate_fails_when_revocation_data_is_required(
    signer, tsa, ca, alice, tsa_identity
):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    revoked = (
        x509.RevokedCertificateBuilder()
        .serial_number(alice.certificate.serial_number)
        .revocation_date(now - timedelta(hours=1))
        .build()
    )
    crl = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(ca.certificate.subject)
        .last_update(now)
        .next_update(now + timedelta(days=1))
        .add_revoked_certificate(revoked)
        .sign(ca.key, hashes.SHA256())
    )
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    signature.add_validation_data(
        ValidationData.of(
            [ca.certificate, tsa_identity.certificate], crls=[crl]
        )
    )

    with pytest.raises(PkiError, match="not trusted"):
        validate_pki_sync(
            verify(signature.encode()),
            [ca.certificate],
            revocation_mode="require",
        )


def test_the_counter_signatures_are_validated_too(
    signer, other_signer, ca, bob
):
    signature = sign(b"the document", signer)
    countersign(signature, other_signer)

    validation = validate_pki_sync(verify(signature.encode()), [ca.certificate])

    assert len(validation.counter_signatures) == 1

    rogue = make_identity("Rogue", issuer=make_identity("Rogue CA", ca=True))
    countersign(signature, Signer(rogue.certificate, private_key=rogue.key))
    with pytest.raises(PkiError):
        validate_pki_sync(verify(signature.encode()), [ca.certificate])


def test_an_archive_time_stamp_is_validated_at_its_own_time():
    """A signature time-stamped in the past, augmented to B-LTA today by a
    TSA whose certificate was issued after the signature time-stamp."""
    then = datetime.now(timezone.utc) - timedelta(days=10)
    long_ago = then - timedelta(days=20)
    ca = make_identity("CA", ca=True, valid_from=long_ago)
    alice = make_identity("Alice", issuer=ca, valid_from=long_ago)
    old_tsa = make_identity(
        "Old TSA",
        issuer=ca,
        rsa_key=True,
        time_stamping=True,
        valid_from=long_ago,
    )
    new_tsa = make_identity(
        "New TSA", issuer=ca, rsa_key=True, time_stamping=True
    )
    signature = sign(
        b"the document",
        Signer(
            alice.certificate, chain=[ca.certificate], private_key=alice.key
        ),
    )
    signature.add_signature_timestamp(
        make_tsa(old_tsa, fixed_time=then)(
            signature.signature_timestamp_input()
        )
    )
    signature.add_validation_data(ValidationData.of([old_tsa.certificate]))
    signature.add_archive_timestamp(
        make_tsa(new_tsa)(signature.archive_timestamp_input())
    )

    validation = validate_pki_sync(verify(signature.encode()), [ca.certificate])

    assert validation.moment == then.replace(
        microsecond=validation.moment.microsecond
    )
    assert [s.trusted for s in validation.timestamps] == [True, True]
