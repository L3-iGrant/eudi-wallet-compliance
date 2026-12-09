"""The baseline levels B-LT and B-LTA: validation data, the archive
time-stamp and what it covers, and the level checks of table 14."""

import cbor2
import pytest

from cb_ades import (
    CertificateReference,
    ConformanceError,
    References,
    TimestampError,
    UnsignedHeader,
    ValidationData,
    labels,
    sign,
    verify,
)
from cb_ades.conformance import level_of


def b_t_signature(signer, tsa, payload=b"the document", **kwargs):
    signature = sign(payload, signer, **kwargs)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    return signature


def test_the_levels_follow_the_unsigned_elements(signer, tsa, ca, tsa_identity):
    signature = sign(b"the document", signer)
    assert level_of(signature) == "B-B"

    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    assert level_of(signature) == "B-T"

    signature.add_validation_data(
        ValidationData.of([ca.certificate, tsa_identity.certificate])
    )
    assert level_of(signature) == "B-LT"

    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))
    assert level_of(signature) == "B-LTA"
    assert verify(signature.encode()).level == "B-LTA"


def test_a_b_lta_signature_verifies_with_all_its_time_stamps(
    signer, tsa, ca, tsa_identity
):
    signature = b_t_signature(signer, tsa)
    signature.add_validation_data(
        ValidationData.of([ca.certificate, tsa_identity.certificate])
    )
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))

    result = verify(signature.encode(), level="B-LTA")

    assert [t.kind for t in result.timestamps] == ["sigTst", "arcTst"]
    assert [h.kind for h in result.signature.unsigned] == [
        "sigTst",
        "valData",
        "arcTst",
    ]


def test_the_archive_time_stamp_covers_the_whole_signature(signer, tsa, ca):
    signature = b_t_signature(signer, tsa)
    signature.add_validation_data(ValidationData.of([ca.certificate]))
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))
    elements = signature.unprotected[labels.U_HEADERS]

    assert cbor2.loads(signature.archive_timestamp_input(before=2)) == [
        "Signature1",
        signature.protected,
        b"",
        b"the document",
        signature.signature_value,
        elements[0],
        elements[1],
    ]


def test_an_element_changed_after_the_archive_time_stamp_is_caught(
    signer, tsa, ca, bob
):
    signature = b_t_signature(signer, tsa)
    signature.add_validation_data(ValidationData.of([ca.certificate]))
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))
    signature.unprotected[labels.U_HEADERS][1] = UnsignedHeader.validation_data(
        ValidationData.of([bob.certificate])
    ).encoded

    with pytest.raises(TimestampError, match="arcTst"):
        verify(signature.encode())


def test_a_later_archive_time_stamp_covers_the_earlier_one(
    signer, tsa, ca, tsa_identity
):
    signature = b_t_signature(signer, tsa)
    signature.add_validation_data(ValidationData.of([ca.certificate]))
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))
    signature.add_validation_data(ValidationData.of([tsa_identity.certificate]))
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))

    result = verify(signature.encode())

    assert [h.kind for h in result.signature.unsigned] == [
        "sigTst",
        "valData",
        "arcTst",
        "valData",
        "arcTst",
    ]
    assert [t.kind for t in result.timestamps] == ["sigTst", "arcTst", "arcTst"]


def test_an_archive_time_stamp_over_other_data_is_refused(signer, tsa):
    signature = b_t_signature(signer, tsa)

    with pytest.raises(TimestampError, match="archive time-stamp input"):
        signature.add_archive_timestamp(tsa(b"other data"))


def test_the_archive_time_stamp_of_a_cose_sign_covers_both_protected_headers(
    signer, tsa, ca
):
    signature = b_t_signature(signer, tsa, multi_signer=True)
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))

    assert cbor2.loads(signature.archive_timestamp_input(before=1))[:3] == [
        "Signature",
        signature.message.protected,
        signature.protected,
    ]
    assert verify(signature.encode()).level == "B-LTA"


def test_the_archive_time_stamp_of_a_detached_payload(signer, tsa):
    signature = b_t_signature(signer, tsa, detached=True)
    signature.add_archive_timestamp(
        tsa(
            signature.archive_timestamp_input(detached_payload=b"the document")
        ),
        detached_payload=b"the document",
    )

    result = verify(signature.encode(), detached_payload=b"the document")

    assert result.level == "B-LTA"


def test_a_level_can_be_demanded(signer, tsa):
    signature = b_t_signature(signer, tsa)

    assert verify(signature.encode(), level="B-T").level == "B-T"
    with pytest.raises(ConformanceError, match="is B-T, not B-LTA"):
        verify(signature.encode(), level="B-LTA")


def test_b_lt_forbids_the_references_of_annex_a(signer, tsa, ca):
    signature = b_t_signature(signer, tsa)
    signature.add_validation_data(ValidationData.of([ca.certificate]))
    signature.add_references(
        References(certificates=[CertificateReference.of(ca.certificate)])
    )

    with pytest.raises(ConformanceError, match="must not contain refs"):
        verify(signature.encode())


def test_an_archive_time_stamp_needs_a_signature_time_stamp(signer, tsa):
    signature = sign(b"the document", signer)
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))

    with pytest.raises(ConformanceError, match="needs a signature time-stamp"):
        verify(signature.encode())
