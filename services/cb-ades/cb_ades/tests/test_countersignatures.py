"""Counter signatures (clause 5.1.6, RFC 9338)."""

import cbor2
import pytest

from cb_ades import (
    DetachedReferences,
    SignatureError,
    SignedHeaders,
    TimestampError,
    UnsignedHeader,
    ValidationData,
    countersign,
    labels,
    prepare_countersignature,
    sign,
    verify,
)


def test_a_counter_signature_of_a_cose_sign1(signer, other_signer, alice, bob):
    signature = sign(b"the document", signer)
    counter = countersign(signature, other_signer)

    result = verify(signature.encode())

    assert result.signing_certificate == alice.certificate
    assert [c.signing_certificate for c in result.counter_signatures] == [
        bob.certificate
    ]
    assert result.signature.unsigned[0].kind == "counterSignature"
    assert cbor2.loads(counter.to_be_signed(b"the document")) == [
        "CounterSignatureV2",
        signature.protected,
        counter.protected,
        b"",
        b"the document",
        [signature.signature_value],
    ]


def test_a_counter_signature_of_a_cose_sign_signer(signer, other_signer, bob):
    signature = sign(b"the document", signer, multi_signer=True)
    counter = countersign(signature, other_signer)

    # A COSE_Signature has two bstr fields: its protected header and its
    # signature value, which takes the place of the payload (RFC 9338
    # clause 3.3).
    assert cbor2.loads(counter.to_be_signed(counter.signed_payload())) == [
        "CounterSignature",
        signature.protected,
        counter.protected,
        b"",
        signature.signature_value,
    ]
    assert (
        verify(signature.encode()).counter_signatures[0].signing_certificate
        == bob.certificate
    )


def test_a_counter_signature_of_a_counter_signature(signer, other_signer, alice):
    signature = sign(b"the document", signer)
    first = countersign(signature, other_signer)
    second = countersign(first, signer)

    assert cbor2.loads(second.to_be_signed(second.signed_payload())) == [
        "CounterSignature",
        first.protected,
        second.protected,
        b"",
        first.signature_value,
    ]
    result = verify(signature.encode())
    nested = result.counter_signatures[0].counter_signatures
    assert [c.signing_certificate for c in nested] == [alice.certificate]


def test_a_counter_signature_covers_the_signature_value_it_counter_signs(
    signer, other_signer
):
    signature = sign(b"the document", signer)
    countersign(signature, other_signer)
    signature.message.signature = bytes(64)

    with pytest.raises(SignatureError):
        verify(signature.counter_signatures[0])


def test_a_counter_signature_can_be_time_stamped(signer, other_signer, tsa):
    signature = sign(b"the document", signer)
    counter = countersign(signature, other_signer)
    counter.add_signature_timestamp(tsa(counter.signature_timestamp_input()))

    result = verify(signature.encode())

    assert result.level == "B-B"
    assert result.counter_signatures[0].level == "B-T"
    assert [
        h.kind for h in result.counter_signatures[0].signature.unsigned
    ] == ["sigTst"]


def test_a_counter_signature_carries_its_chain_unsigned_when_its_digest_is_signed(
    signer, other_signer, bob, ca
):
    signature = sign(b"the document", signer)
    countersign(signature, other_signer, certificate_reference="x5t")

    read = verify(signature.encode()).counter_signatures[0]

    assert read.signing_certificate == bob.certificate
    assert read.signature.certificates == [bob.certificate, ca.certificate]


def test_a_counter_signature_of_a_detached_payload(signer, other_signer):
    signature = sign(b"the document", signer, detached=True)
    countersign(signature, other_signer, detached_payload=b"the document")

    result = verify(signature.encode(), detached_payload=b"the document")

    assert len(result.counter_signatures) == 1


def test_a_counter_signature_has_no_sigd(signer, other_signer):
    signature = sign(b"the document", signer)
    headers = SignedHeaders(
        detached=DetachedReferences.by_uri(["http://example.com/a"])
    )

    with pytest.raises(ValueError, match="no sigD"):
        countersign(signature, other_signer, headers)


def test_prepare_then_finish_a_counter_signature(signer, other_signer, bob):
    signature = sign(b"the document", signer)
    prepared = prepare_countersignature(signature, other_signer)

    prepared.finish(other_signer.signature(prepared.to_be_signed))

    assert (
        verify(signature.encode()).counter_signatures[0].signing_certificate
        == bob.certificate
    )


def test_the_archive_time_stamp_covers_the_counter_signatures(
    signer, other_signer, tsa, ca
):
    signature = sign(b"the document", signer)
    countersign(signature, other_signer)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    signature.add_validation_data(ValidationData.of([ca.certificate]))
    signature.add_archive_timestamp(tsa(signature.archive_timestamp_input()))
    assert verify(signature.encode()).level == "B-LTA"

    signature.counter_signatures[0].add_validation_data(
        ValidationData.of([ca.certificate])
    )

    with pytest.raises(TimestampError, match="arcTst"):
        verify(signature.encode())


def test_several_counter_signatures_in_one_element(
    signer, other_signer, alice, bob
):
    signature = sign(b"the document", signer)
    first = countersign(signature, other_signer)
    second = countersign(signature, signer)
    signature.unprotected[labels.U_HEADERS] = [
        UnsignedHeader.of(
            labels.COUNTER_SIGNATURE, [first.to_cbor(), second.to_cbor()]
        ).encoded
    ]

    result = verify(signature.encode())

    assert [c.signing_certificate for c in result.counter_signatures] == [
        bob.certificate,
        alice.certificate,
    ]
