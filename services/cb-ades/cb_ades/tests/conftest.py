"""Test material: a CA, signing certificates issued by it, signers, and a
time-stamping authority (pyhanko's dummy TSA, which signs with RSA)."""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Iterator

import pytest
from asn1crypto import cms, core, tsp
from asn1crypto import keys as asn1_keys
from asn1crypto import x509 as asn1_x509
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.asymmetric.padding import PKCS1v15
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_der_private_key,
)
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from pyhanko.sign.general import (
    as_signing_certificate_v2,
    get_pyca_cryptography_hash,
    simple_cms_attribute,
)
from pyhanko.sign.timestamps.common_utils import handle_tsp_response
from pyhanko.sign.timestamps.dummy_client import DummyTimeStamper

from cb_ades import Signer

TimeStampingAuthority = Callable[[bytes], bytes]


@dataclass
class Identity:
    key: Any
    certificate: x509.Certificate


def make_identity(
    name: str,
    issuer: Identity | None = None,
    ca: bool = False,
    rsa_key: bool = False,
    valid_days: int = 365,
    time_stamping: bool = False,
    valid_from: datetime | None = None,
) -> Identity:
    if rsa_key:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    else:
        key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    issuer_name = issuer.certificate.subject if issuer else subject
    issuer_key = issuer.key if issuer else key
    now = datetime.now(timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer_name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(valid_from or now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=valid_days))
        .add_extension(
            x509.BasicConstraints(ca=ca, path_length=None), critical=True
        )
    )
    if time_stamping:
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.TIME_STAMPING]),
            critical=True,
        )
    return Identity(key, builder.sign(issuer_key, hashes.SHA256()))


class Sha256TimeStamper(DummyTimeStamper):
    """pyhanko's test TSA, naming its certificate with ESSCertIDv2 and
    SHA-256 (RFC 5816) instead of the SHA-1 ESSCertID."""

    def _sign_tst_info(self, tst_info_data, md_algorithm, dt):
        digest = hashes.Hash(get_pyca_cryptography_hash(md_algorithm))
        digest.update(tst_info_data)
        signed_attrs = cms.CMSAttributes(
            [
                simple_cms_attribute("content_type", "tst_info"),
                simple_cms_attribute(
                    "signing_time", cms.Time({"utc_time": core.UTCTime(dt)})
                ),
                simple_cms_attribute(
                    "signing_certificate_v2",
                    as_signing_certificate_v2(self.tsa_cert, "sha256"),
                ),
                simple_cms_attribute("message_digest", digest.finalize()),
            ]
        )
        key = load_der_private_key(self.tsa_key.dump(), password=None)
        signature = key.sign(
            signed_attrs.dump(),
            PKCS1v15(),
            get_pyca_cryptography_hash(md_algorithm.upper()),
        )
        return signature, signed_attrs


def make_stamper(
    identity: Identity, fixed_time: datetime | None = None
) -> DummyTimeStamper:
    return Sha256TimeStamper(
        asn1_x509.Certificate.load(
            identity.certificate.public_bytes(Encoding.DER)
        ),
        asn1_keys.PrivateKeyInfo.load(
            identity.key.private_bytes(
                Encoding.DER, PrivateFormat.PKCS8, NoEncryption()
            )
        ),
        fixed_dt=fixed_time,
    )


def make_tsa(
    identity: Identity, fixed_time: datetime | None = None
) -> TimeStampingAuthority:
    """A time-stamping authority: data in, DER-encoded RFC 3161 token out."""
    stamper = make_stamper(identity, fixed_time)

    def timestamp(data: bytes) -> bytes:
        nonce, request = stamper.request_cms(
            hashlib.sha256(data).digest(), "sha256"
        )
        response = stamper.request_tsa_response(request)
        return handle_tsp_response(response, nonce).dump()

    return timestamp


@pytest.fixture(scope="session")
def ca() -> Identity:
    return make_identity("Test CA", ca=True)


@pytest.fixture(scope="session")
def alice(ca: Identity) -> Identity:
    return make_identity("Alice", issuer=ca)


@pytest.fixture(scope="session")
def bob(ca: Identity) -> Identity:
    return make_identity("Bob", issuer=ca)


@pytest.fixture(scope="session")
def tsa_identity(ca: Identity) -> Identity:
    return make_identity(
        "Test TSA", issuer=ca, rsa_key=True, time_stamping=True
    )


@pytest.fixture(scope="session")
def tsa(tsa_identity: Identity) -> TimeStampingAuthority:
    return make_tsa(tsa_identity)


@pytest.fixture
def signer(alice: Identity, ca: Identity) -> Signer:
    return Signer(
        alice.certificate, chain=[ca.certificate], private_key=alice.key
    )


@pytest.fixture
def other_signer(bob: Identity, ca: Identity) -> Signer:
    return Signer(bob.certificate, chain=[ca.certificate], private_key=bob.key)


@pytest.fixture(scope="session")
def tsa_url(tsa_identity: Identity) -> Iterator[str]:
    """The dummy TSA behind the HTTP protocol of RFC 3161."""
    stamper = make_stamper(tsa_identity)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            response = stamper.request_tsa_response(tsp.TimeStampReq.load(body))
            self.send_response(200)
            self.send_header("Content-Type", "application/timestamp-reply")
            self.end_headers()
            self.wfile.write(response.dump())

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/tsr"
    server.shutdown()
