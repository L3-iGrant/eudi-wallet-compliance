"""The HTTP service and the control ids of the conformance rules."""

import base64
import json
import re
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.serialization import Encoding
from fastapi.testclient import TestClient

from cb_ades import (
    DetachedReferences,
    SignedHeaders,
    Signer,
    ValidationData,
    labels,
    sign,
)
from cb_ades.conformance import CONTROLS
from cb_ades.service import app
from cb_ades.tests.conftest import make_identity

REPO = Path(__file__).resolve().parents[4]
client = TestClient(app)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def pem(identity) -> str:
    return identity.certificate.public_bytes(Encoding.PEM).decode()


def post(data: bytes, *anchors, **fields) -> dict:
    response = client.post(
        "/verify",
        json={
            "signature": b64(data),
            "trust_anchors": [pem(a) for a in anchors],
            **fields,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def statuses(body: dict) -> dict:
    return {c["id"]: c["status"] for c in body["controls"]}


@pytest.fixture
def b_lt(signer, tsa, ca, tsa_identity) -> bytes:
    signature = sign(b"the document", signer)
    signature.add_signature_timestamp(
        tsa(signature.signature_timestamp_input())
    )
    signature.add_validation_data(
        ValidationData.of([ca.certificate, tsa_identity.certificate])
    )
    return signature.encode()


def test_a_trusted_b_lt_signature_is_valid(b_lt, ca):
    body = post(b_lt, ca)
    assert body["indication"] == "VALID"
    assert body["level"] == "B-LT"
    assert set(statuses(body)) == set(CONTROLS)
    assert "fail" not in statuses(body).values()
    assert statuses(body)["CB-AdES-6.3-37"] == "pass"


def test_without_trust_anchor_the_chain_is_not_found(b_lt):
    body = post(b_lt)
    assert body["indication"] == "INDETERMINATE"
    assert body["subindications"] == ["NO_CERTIFICATE_CHAIN_FOUND"]
    assert "fail" not in statuses(body).values()


def test_a_member_beside_u_headers_is_a_format_failure(signer, ca):
    signature = sign(b"the document", signer)
    signature.unprotected[labels.CONTENT_TYPE] = 0
    body = post(signature.encode(), ca)
    assert body["indication"] == "INVALID"
    assert body["subindications"] == ["FORMAT_FAILURE"]
    found = statuses(body)
    assert found["CB-AdES-4.4-01"] == "fail"
    assert found["CB-AdES-5.1.3-01"] == "fail"


def test_input_that_is_not_cose_is_a_format_failure():
    body = post(b"\x01\x02")
    assert body["indication"] == "INVALID"
    assert set(statuses(body).values()) == {"na"}


def test_input_that_is_neither_hex_nor_base64_is_rejected():
    response = client.post("/verify", json={"signature": "not *base64*"})
    assert response.status_code == 422


def test_every_control_is_in_the_catalogue_and_in_the_engine_list():
    catalogue = set()
    for path in (REPO / "packages/controls/data/cb-ades").glob("*.yaml"):
        catalogue |= set(re.findall(r"^- id: (\S+)$", path.read_text(), re.M))
    assert set(CONTROLS) <= catalogue
    engine = REPO / "packages/engine/src/checks/cb-ades-controls.json"
    assert json.loads(engine.read_text()) == CONTROLS


OBJECTS = {
    "https://example.com/files/a.pdf": b"object a",
    "https://example.com/files/b.pdf": b"object b",
}


@pytest.fixture
def referencing(signer) -> bytes:
    headers = SignedHeaders(detached=DetachedReferences.by_uri(list(OBJECTS)))
    return sign(None, signer, headers, resolve=OBJECTS.__getitem__).encode()


def test_the_data_objects_of_sig_d_are_matched_by_file_name(referencing, ca):
    documents = [
        {"name": "a.pdf", "content": b64(b"object a")},
        {"name": "b.pdf", "content": b64(b"object b")},
    ]
    body = post(referencing, ca, documents=documents)
    assert body["indication"] == "VALID"


def test_a_missing_data_object_of_sig_d_is_signed_data_not_found(
    referencing, ca
):
    documents = [{"name": "a.pdf", "content": b64(b"object a")}]
    body = post(referencing, ca, documents=documents)
    assert body["indication"] == "INDETERMINATE"
    assert body["subindications"] == ["SIGNED_DATA_NOT_FOUND"]


def test_a_single_document_is_the_detached_payload(signer, ca):
    data = sign(b"the document", signer, detached=True).encode()
    body = post(
        data,
        ca,
        documents=[{"name": "doc.txt", "content": b64(b"the document")}],
    )
    assert body["indication"] == "VALID"


def test_an_intermediate_certificate_can_be_given_separately(ca):
    intermediate = make_identity("Intermediate", issuer=ca, ca=True)
    alice = make_identity("Alice", issuer=intermediate)
    data = sign(
        b"the document",
        Signer(alice.certificate, chain=[], private_key=alice.key),
    ).encode()

    missing = post(data, ca)
    given = post(data, ca, certificates=[pem(intermediate)])

    assert missing["subindications"] == ["NO_CERTIFICATE_CHAIN_FOUND"]
    assert any("intermediate" in note.lower() for note in missing["notes"])
    assert given["indication"] == "VALID"
