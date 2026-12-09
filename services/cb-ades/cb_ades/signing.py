"""Creation of CB-AdES-B-B signatures (clause 6.3, table 14)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

from cb_ades import algorithms, labels
from cb_ades.components import CertHash, Resolver, SignedHeaders
from cb_ades.cose import CoseSign, CoseSign1, CoseSignature
from cb_ades.errors import SignatureError
from cb_ades.signature import CbAdesSignature, CounterSignature
from cb_ades.unsigned import UnsignedHeader

CertificateReference = Literal["x5chain", "x5t", "x5ts"]


@dataclass
class Signer:
    """Who signs: the signing certificate, the rest of its certification
    path, and the private key, or a function that signs for it (a KMS)
    and returns the COSE signature of the bytes it gets."""

    certificate: x509.Certificate
    chain: list[x509.Certificate] = field(default_factory=list)
    private_key: Any = None
    sign: Callable[[bytes], bytes] | None = None
    algorithm: int | None = None

    def __post_init__(self) -> None:
        if self.algorithm is None:
            self.algorithm = algorithms.default_algorithm(
                self.certificate.public_key()
            )

    @property
    def certificates(self) -> list[x509.Certificate]:
        return [self.certificate, *self.chain]

    def signature(self, to_be_signed: bytes) -> bytes:
        if self.sign is not None:
            return self.sign(to_be_signed)
        if self.private_key is not None:
            return algorithms.sign(
                self.algorithm, self.private_key, to_be_signed
            )
        raise SignatureError(
            "The signer has neither a private key nor a sign function"
        )


@dataclass
class PreparedSignature:
    """A signature that waits for its signature value, for a key that signs
    elsewhere (a KMS): sign ``to_be_signed`` with the algorithm of the
    signer and pass the result to ``finish``."""

    signature: CbAdesSignature
    to_be_signed: bytes

    def finish(self, signature_value: bytes) -> CbAdesSignature:
        self.signature.layer.signature = signature_value
        if isinstance(self.signature, CounterSignature):
            self.signature.attach()
        return self.signature


def sign(
    payload: bytes | None,
    signer: Signer,
    headers: SignedHeaders | None = None,
    *,
    detached: bool = False,
    external_aad: bytes = b"",
    certificate_reference: CertificateReference = "x5chain",
    signed_at: datetime | None = None,
    resolve: Resolver | None = None,
    multi_signer: bool = False,
    tagged: bool = True,
    add_to: CbAdesSignature | None = None,
) -> CbAdesSignature:
    """A CB-AdES-B-B signature over ``payload``, attached unless ``detached``
    is set or ``headers.detached`` references the data objects (sigD).

    ``certificate_reference`` chooses how the signing certificate is bound
    to the signature: the whole chain signed (x5chain), its digest (x5t) or
    the digests of the chain (x5ts); in the last two cases the chain goes
    unsigned into uHeaders. ``multi_signer`` builds a COSE_Sign instead
    of a COSE_Sign1; ``add_to`` adds this signer to an existing COSE_Sign,
    ``payload`` being its detached payload, if any."""
    prepared = prepare(
        payload,
        signer,
        headers,
        detached=detached,
        external_aad=external_aad,
        certificate_reference=certificate_reference,
        signed_at=signed_at,
        resolve=resolve,
        multi_signer=multi_signer,
        tagged=tagged,
        add_to=add_to,
    )
    return prepared.finish(signer.signature(prepared.to_be_signed))


def prepare(
    payload: bytes | None,
    signer: Signer,
    headers: SignedHeaders | None = None,
    *,
    detached: bool = False,
    external_aad: bytes = b"",
    certificate_reference: CertificateReference = "x5chain",
    signed_at: datetime | None = None,
    resolve: Resolver | None = None,
    multi_signer: bool = False,
    tagged: bool = True,
    add_to: CbAdesSignature | None = None,
) -> PreparedSignature:
    """The same as ``sign``, without signing: the result carries the bytes
    to sign."""
    headers = _complete(headers, signer, certificate_reference, signed_at)
    protected = headers.encode()
    if add_to is not None:
        message = add_to.message
        if not isinstance(message, CoseSign):
            raise ValueError("Only a COSE_Sign takes more signers")
        if message.payload is not None and payload is not None:
            raise ValueError("The COSE_Sign has its payload attached")
        message.signatures.append(CoseSignature(protected, {}, b""))
        signature = CbAdesSignature(message, len(message.signatures) - 1)
    else:
        attached = _attached_payload(payload, headers, detached)
        if multi_signer:
            message = CoseSign(
                b"", {}, attached, [CoseSignature(protected, {}, b"")], tagged
            )
        else:
            message = CoseSign1(protected, {}, attached, b"", tagged)
        signature = CbAdesSignature(message)
    if certificate_reference != "x5chain":
        signature.append_unsigned(UnsignedHeader.x5chain(signer.certificates))
    signed_payload = signature.signed_payload(payload, resolve)
    return PreparedSignature(
        signature, signature.to_be_signed(signed_payload, external_aad)
    )


def countersign(
    target: CbAdesSignature,
    signer: Signer,
    headers: SignedHeaders | None = None,
    *,
    detached_payload: bytes | None = None,
    external_aad: bytes = b"",
    certificate_reference: CertificateReference = "x5chain",
    signed_at: datetime | None = None,
    resolve: Resolver | None = None,
) -> CounterSignature:
    """A CB-AdES counter signature of ``target`` (clause 5.1.6), placed in
    its uHeaders. ``detached_payload`` and ``resolve`` give the payload of
    the target when it is detached."""
    prepared = prepare_countersignature(
        target,
        signer,
        headers,
        detached_payload=detached_payload,
        external_aad=external_aad,
        certificate_reference=certificate_reference,
        signed_at=signed_at,
        resolve=resolve,
    )
    return prepared.finish(signer.signature(prepared.to_be_signed))


def prepare_countersignature(
    target: CbAdesSignature,
    signer: Signer,
    headers: SignedHeaders | None = None,
    *,
    detached_payload: bytes | None = None,
    external_aad: bytes = b"",
    certificate_reference: CertificateReference = "x5chain",
    signed_at: datetime | None = None,
    resolve: Resolver | None = None,
) -> PreparedSignature:
    """The same as ``countersign``, without signing; ``finish`` places the
    counter signature in the target."""
    headers = _complete(headers, signer, certificate_reference, signed_at)
    if headers.detached is not None:
        raise ValueError("A counter signature has no sigD (clause 5.2.8.1)")
    counter = CounterSignature(target, CoseSignature(headers.encode(), {}, b""))
    if certificate_reference != "x5chain":
        counter.append_unsigned(UnsignedHeader.x5chain(signer.certificates))
    payload = counter.signed_payload(detached_payload, resolve)
    return PreparedSignature(
        counter, counter.to_be_signed(payload, external_aad)
    )


def _attached_payload(
    payload: bytes | None, headers: SignedHeaders, detached: bool
) -> bytes | None:
    if headers.detached is not None:
        if payload is not None:
            raise ValueError("A signature with sigD has no payload of its own")
        return None
    if payload is None:
        raise ValueError(
            "A payload is needed, or detached references in the headers"
        )
    return None if detached else payload


def _complete(
    headers: SignedHeaders | None,
    signer: Signer,
    certificate_reference: CertificateReference,
    signed_at: datetime | None,
) -> SignedHeaders:
    """The header parameters that table 14 requires, added to the ones
    given."""
    headers = replace(headers) if headers is not None else SignedHeaders()
    headers.alg = signer.algorithm
    claims = dict(headers.cwt_claims or {})
    if signed_at is not None or labels.IAT not in claims:
        claims[labels.IAT] = int(
            (signed_at or datetime.now(timezone.utc)).timestamp()
        )
    headers.cwt_claims = claims
    if certificate_reference == "x5chain":
        headers.x5chain = [
            c.public_bytes(Encoding.DER) for c in signer.certificates
        ]
    elif certificate_reference == "x5t":
        headers.x5t = CertHash.of_certificate(signer.certificate)
    elif certificate_reference == "x5ts":
        if len(signer.certificates) < 2:
            raise ValueError(
                "x5ts needs the signing certificate and its certification path"
            )
        headers.x5ts = [CertHash.of_certificate(c) for c in signer.certificates]
    else:
        raise ValueError(
            f"Unknown certificate reference {certificate_reference!r}"
        )
    if headers.detached is not None:
        if headers.content_type is not None:
            raise ValueError(
                "content type is not allowed with sigD (clause 5.1.3)"
            )
        crit = list(headers.crit or [])
        if labels.SIG_D not in crit:
            crit.append(labels.SIG_D)
        headers.crit = crit
    return headers
