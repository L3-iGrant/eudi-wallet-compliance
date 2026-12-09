"""HTTP service that validates one CB-AdES signature for the EUDI Wallet
Compliance portal.

    uv run uvicorn cb_ades.service:app --port 8000

Settings (environment variables):

- CB_ADES_ALLOW_FETCHING=1 fetches missing certificates, CRLs and OCSP
  responses from the URLs in the certificates. Turn it on only behind an
  egress rule that blocks private addresses: the URLs come from the
  uploaded signature.
- CB_ADES_CORS_ORIGINS: comma-separated origins for a local web dev server.

The service keeps no copy of the input."""

from __future__ import annotations

import base64
import binascii
import os
import re
from importlib.metadata import version

from cryptography import x509
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from cb_ades.indication import assess

MAX_SIGNATURE_BYTES = 8 * 1024 * 1024
MAX_TRUST_ANCHORS = 20
MAX_CERTIFICATES = 50
MAX_DOCUMENTS = 10
MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
TOOL = f"iGrant.io cb-ades {version('cb-ades')}"

app = FastAPI(title="CB-AdES validation", version=version("cb-ades"))
if origins := os.environ.get("CB_ADES_CORS_ORIGINS"):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in origins.split(",")],
        allow_methods=["POST"],
        allow_headers=["Content-Type"],
    )


class Document(BaseModel):
    name: str = Field(description="The file name or URI of the data object")
    content: str = Field(description="The data object, base64")


class VerifyRequest(BaseModel):
    signature: str = Field(description="The signature, base64 or hex")
    trust_anchors: list[str] = Field(
        default_factory=list,
        description="PEM certificates of the trust anchors",
    )
    detached_payload: str | None = Field(
        default=None, description="The detached payload, base64"
    )
    documents: list[Document] = Field(
        default_factory=list,
        description="The signed data objects: those a sigD references, "
        "matched by URI or file name, or the detached payload",
    )
    certificates: list[str] = Field(
        default_factory=list,
        description="PEM certificates for the paths, such as intermediate CAs",
    )


class Control(BaseModel):
    id: str
    status: str
    note: str


class VerifyResponse(BaseModel):
    indication: str
    subindications: list[str]
    notes: list[str]
    level: str | None
    signers: int
    controls: list[Control]
    tool: str


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/verify", response_model=VerifyResponse)
def verify(request: VerifyRequest) -> VerifyResponse:
    # A sync endpoint runs in a worker thread, where validate_pki_sync may
    # start its own event loop.
    data = _bytes(request.signature, "signature")
    if len(data) > MAX_SIGNATURE_BYTES:
        raise HTTPException(413, "The signature is larger than 8 MB")
    if len(request.trust_anchors) > MAX_TRUST_ANCHORS:
        raise HTTPException(422, f"At most {MAX_TRUST_ANCHORS} trust anchors")
    roots = []
    for pem in request.trust_anchors:
        try:
            roots += x509.load_pem_x509_certificates(pem.encode())
        except ValueError as error:
            raise HTTPException(422, f"A trust anchor is not PEM: {error}")
    payload = (
        _bytes(request.detached_payload, "detached_payload")
        if request.detached_payload
        else None
    )
    if len(request.documents) > MAX_DOCUMENTS:
        raise HTTPException(422, f"At most {MAX_DOCUMENTS} documents")
    documents = {
        d.name: _bytes(d.content, "a document") for d in request.documents
    }
    if sum(map(len, documents.values())) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, "The documents are larger than 8 MB")
    if len(request.certificates) > MAX_CERTIFICATES:
        raise HTTPException(422, f"At most {MAX_CERTIFICATES} certificates")
    others = []
    for text in request.certificates:
        try:
            others += x509.load_pem_x509_certificates(text.encode())
        except ValueError as error:
            raise HTTPException(422, f"A certificate is not PEM: {error}")
    result = assess(
        data,
        roots,
        detached_payload=payload,
        documents=documents,
        certificates=others,
        allow_fetching=os.environ.get("CB_ADES_ALLOW_FETCHING") == "1",
    )
    return VerifyResponse(
        indication=result.verdict.indication,
        subindications=result.verdict.subindications,
        notes=result.verdict.notes,
        level=result.verdict.level,
        signers=result.signers,
        controls=[
            Control(id=f.control, status=f.status, note=f.note)
            for f in result.findings
        ],
        tool=TOOL,
    )


def _bytes(text: str, what: str) -> bytes:
    compact = re.sub(r"\s+", "", text)
    if re.fullmatch(r"(0x)?([0-9a-fA-F]{2})+", compact):
        return bytes.fromhex(compact.removeprefix("0x"))
    try:
        padded = compact + "=" * (-len(compact) % 4)
        return base64.b64decode(
            padded.replace("-", "+").replace("_", "/"), validate=True
        )
    except (binascii.Error, ValueError):
        raise HTTPException(422, f"{what} is neither hex nor base64")
