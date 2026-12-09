"""Creating and verifying CB-AdES-B-B signatures."""

from datetime import datetime, timezone

import pytest

from cb_ades import (
    ConformanceError,
    DetachedReferences,
    SignatureError,
    SignatureProductionPlace,
    SignedHeaders,
    Signer,
    SignerCommitment,
    labels,
    prepare,
    sign,
    verify,
)
from cb_ades.algorithms import ES256


def test_an_attached_signature_verifies(signer, alice, ca):
    signed_at = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)

    signature = sign(b"the document", signer, signed_at=signed_at)
    result = verify(signature.encode())

    assert result.signing_certificate == alice.certificate
    assert result.signed_at == signed_at
    assert result.signature.payload == b"the document"
    assert result.signature.certificates == [alice.certificate, ca.certificate]
    assert result.signature.headers.alg == ES256


def test_the_signing_time_defaults_to_now(signer):
    before = datetime.now(timezone.utc).replace(microsecond=0)

    signature = sign(b"the document", signer)

    assert signature.headers.signed_at >= before


def test_a_detached_signature_needs_its_payload(signer):
    signature = sign(b"the document", signer, detached=True)

    assert signature.payload is None
    verify(signature.encode(), detached_payload=b"the document")
    with pytest.raises(ValueError, match="detached_payload"):
        verify(signature.encode())
    with pytest.raises(SignatureError):
        verify(signature.encode(), detached_payload=b"another document")


def test_a_changed_payload_does_not_verify(signer):
    signature = sign(b"the document", signer)
    signature.message.payload = b"the changed document"

    with pytest.raises(SignatureError, match="does not verify"):
        verify(signature.encode())


def test_externally_supplied_data_is_part_of_the_signature(signer):
    signature = sign(b"the document", signer, external_aad=b"context")

    verify(signature.encode(), external_aad=b"context")
    with pytest.raises(SignatureError):
        verify(signature.encode())


def test_the_signed_headers_travel_with_the_signature(signer):
    headers = SignedHeaders(
        content_type="text/plain",
        commitments=[SignerCommitment.of(labels.PROOF_OF_APPROVAL)],
        production_place=SignatureProductionPlace(
            country="SE", locality="Stockholm"
        ),
    )

    signature = sign(b"the document", signer, headers)
    read = verify(signature.encode()).signature.headers

    assert read.content_type == "text/plain"
    assert read.commitments == headers.commitments
    assert read.production_place == headers.production_place


def test_a_certificate_digest_binds_the_certificate(signer, alice, bob):
    signature = sign(b"the document", signer, certificate_reference="x5t")

    assert signature.headers.x5chain is None
    assert signature.headers.x5t.matches_certificate(alice.certificate)
    assert verify(signature.encode()).signing_certificate == alice.certificate
    with pytest.raises(SignatureError, match="x5t does not match"):
        verify(signature.encode(), signing_certificate=bob.certificate)


def test_digests_of_the_chain_start_with_the_signing_certificate(
    signer, alice, ca
):
    signature = sign(b"the document", signer, certificate_reference="x5ts")

    assert [
        h.matches_certificate(c)
        for h, c in zip(
            signature.headers.x5ts, [alice.certificate, ca.certificate]
        )
    ] == [True, True]
    verify(signature.encode(), signing_certificate=alice.certificate)


def test_a_key_that_signs_elsewhere(alice, ca):
    calls = []

    def kms_sign(to_be_signed: bytes) -> bytes:
        calls.append(to_be_signed)
        return Signer(alice.certificate, private_key=alice.key).signature(
            to_be_signed
        )

    signature = sign(
        b"the document",
        Signer(alice.certificate, [ca.certificate], sign=kms_sign),
    )

    assert len(calls) == 1
    verify(signature.encode())


def test_prepare_then_finish_for_an_asynchronous_signer(signer, alice):
    prepared = prepare(b"the document", signer)
    signature_value = signer.signature(prepared.to_be_signed)

    signature = prepared.finish(signature_value)

    verify(signature.encode())


def test_detached_objects_referenced_by_uri(signer):
    objects = {
        "http://example.com/a": b"object a",
        "http://example.com/b": b"object b",
    }
    headers = SignedHeaders(detached=DetachedReferences.by_uri(list(objects)))

    signature = sign(None, signer, headers, resolve=objects.__getitem__)

    assert signature.payload is None
    assert signature.headers.crit == [labels.SIG_D]
    verify(signature.encode(), resolve=objects.__getitem__)
    with pytest.raises(SignatureError):
        verify(signature.encode(), resolve=lambda ref: b"something else")


def test_detached_objects_referenced_by_uri_and_digest(signer):
    objects = {
        "http://example.com/a": b"object a",
        "http://example.com/b": b"object b",
    }
    headers = SignedHeaders(
        detached=DetachedReferences.by_uri_hash(
            list(objects), list(objects.values())
        )
    )

    signature = sign(None, signer, headers)

    verify(signature.encode())
    changed = {**objects, "http://example.com/b": b"changed"}
    with pytest.raises(SignatureError, match="does not match its digest"):
        verify(signature.encode(), resolve=changed.__getitem__)


def test_a_cose_sign_takes_several_signers(signer, other_signer, alice, bob):
    signature = sign(b"the document", signer, multi_signer=True)
    sign(None, other_signer, add_to=signature)

    data = signature.encode()
    assert verify(data, signer=0).signing_certificate == alice.certificate
    assert verify(data, signer=1).signing_certificate == bob.certificate


def test_the_structure_rules_of_clause_4(signer):
    signature = sign(b"the document", signer)
    signature.unprotected[99] = "not allowed"

    with pytest.raises(ConformanceError, match="other than uHeaders"):
        verify(signature.encode())


def test_a_signature_without_signing_time_does_not_conform(signer):
    signature = sign(b"the document", signer)
    headers = signature.headers
    headers.cwt_claims = None
    signature.message.protected = headers.encode()

    with pytest.raises(ConformanceError, match="iat"):
        verify(signature.encode())


def test_the_kid_is_the_issuer_serial_of_the_certificate(signer, alice):
    from asn1crypto import tsp

    from cb_ades import issuer_serial

    signature = sign(
        b"the document",
        signer,
        SignedHeaders(kid=issuer_serial(alice.certificate)),
    )

    parsed = tsp.IssuerSerial.load(
        verify(signature.encode()).signature.headers.kid
    )
    assert parsed["serial_number"].native == alice.certificate.serial_number
    assert parsed["issuer"][0].name == "directory_name"


def test_detached_objects_fetched_over_http(signer, tmp_path):
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from urllib.error import HTTPError

    from cb_ades import http_resolver

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    (tmp_path / "a.txt").write_bytes(b"object a")
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=str(tmp_path))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        resolve = http_resolver(base=f"http://127.0.0.1:{server.server_port}/")
        headers = SignedHeaders(detached=DetachedReferences.by_uri(["a.txt"]))

        signature = sign(None, signer, headers, resolve=resolve)

        verify(signature.encode(), resolve=resolve)
        with pytest.raises(HTTPError):
            resolve("missing.txt")
    finally:
        server.shutdown()
