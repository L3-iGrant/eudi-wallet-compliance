"""Verification of CB-AdES signatures: the structure, the binding of the
signing certificate, the COSE signature value, the baseline level and the
time-stamps."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from cryptography import x509

from cb_ades import algorithms, conformance, labels
from cb_ades.components import Resolver, TimestampContainer
from cb_ades.errors import ConformanceError, SignatureError, TimestampError
from cb_ades.signature import CbAdesSignature
from cb_ades.timestamps import Rfc3161Token


@dataclass
class VerifiedTimestamp:
    kind: str
    time: datetime
    token: Rfc3161Token


@dataclass
class VerificationResult:
    signature: CbAdesSignature
    signing_certificate: x509.Certificate
    signed_at: datetime | None
    level: str
    timestamps: list[VerifiedTimestamp] = field(default_factory=list)
    counter_signatures: list[VerificationResult] = field(default_factory=list)


def verify(
    data: bytes | CbAdesSignature,
    *,
    detached_payload: bytes | None = None,
    external_aad: bytes = b"",
    resolve: Resolver | None = None,
    signing_certificate: x509.Certificate | None = None,
    signer: int = 0,
    level: str | None = None,
) -> VerificationResult:
    """Checks the structure of a CB-AdES signature, its signature value and
    the message imprints of its time-stamps, and gives its signing
    certificate, claimed signing time, baseline level and time-stamps.
    Raises a ``CbAdesError`` otherwise. The validity of the certificates
    and of the time-stamp tokens themselves is not checked here.

    The level is the one the unsigned elements point to, checked against
    table 14; ``level`` demands at least that level.

    ``signing_certificate`` is needed when the signature carries no
    certificate. ``resolve`` dereferences the data objects of a sigD
    header parameter; with ObjectIdByURIHash it is optional for the
    signature and checks the objects against their digests. ``signer``
    selects the signer of a COSE_Sign."""
    if isinstance(data, bytes):
        signature = CbAdesSignature.decode(data, signer)
    else:
        signature = data
    conformance.check_structure(signature)
    certificate = _signing_certificate(signature, signing_certificate)
    payload = signature.signed_payload(detached_payload, resolve)
    detached = signature.headers.detached
    if detached is not None and detached.by_hash and resolve is not None:
        detached.resolve(resolve)
    algorithms.verify(
        signature.headers.alg,
        certificate.public_key(),
        signature.to_be_signed(payload, external_aad),
        signature.signature_value,
    )
    _check_policy_store(signature)
    found = conformance.level_of(signature)
    conformance.check_level(signature, found)
    if level is not None and conformance.LEVELS.index(
        found
    ) < conformance.LEVELS.index(level):
        raise ConformanceError(f"The signature is {found}, not {level}")
    _check_references(signature, certificate)
    timestamps = _check_timestamps(
        signature, certificate, detached_payload, external_aad, resolve
    )
    counter_signatures = [
        verify(
            counter,
            detached_payload=detached_payload,
            external_aad=external_aad,
            resolve=resolve,
        )
        for counter in signature.counter_signatures
    ]
    return VerificationResult(
        signature,
        certificate,
        signature.headers.signed_at,
        found,
        timestamps,
        counter_signatures,
    )


def _signing_certificate(
    signature: CbAdesSignature, given: x509.Certificate | None
) -> x509.Certificate:
    headers = signature.headers
    carried = signature.certificates
    certificate = given or (carried[0] if carried else None)
    if certificate is None:
        raise SignatureError(
            "No signing certificate: the signature carries none, pass signing_certificate"
        )
    if headers.x5chain is not None and headers.certificates[0] != certificate:
        raise SignatureError(
            "The given signing certificate is not the first of x5chain"
        )
    if headers.x5t is not None and not headers.x5t.matches_certificate(
        certificate
    ):
        raise SignatureError("x5t does not match the signing certificate")
    if headers.x5ts is not None and not headers.x5ts[0].matches_certificate(
        certificate
    ):
        raise SignatureError(
            "The first reference of x5ts does not match the signing certificate"
        )
    return certificate


def _check_policy_store(signature: CbAdesSignature) -> None:
    policy = signature.headers.policy
    for header in signature.unsigned_of(labels.SIG_PST):
        document = header.value.document
        if document is not None and not policy.digest.matches(document):
            raise SignatureError(
                "The policy document in sigPSt does not match the digest in sigPId"
            )


def _check_references(
    signature: CbAdesSignature, certificate: x509.Certificate
) -> None:
    for header in signature.unsigned_of(labels.REFS):
        for reference in header.value.certificates or []:
            if reference.digest.matches_certificate(certificate):
                raise ConformanceError(
                    "refs must not reference the signing certificate (annex A.1.1)"
                )


def _check_timestamps(
    signature: CbAdesSignature,
    certificate: x509.Certificate,
    detached_payload: bytes | None,
    external_aad: bytes,
    resolve: Resolver | None,
) -> list[VerifiedTimestamp]:
    verified = []
    payload_timestamps = signature.headers.payload_timestamps
    if payload_timestamps is not None:
        covered = signature.payload_timestamp_input(detached_payload, resolve)
        verified += _check_container("adoTst", payload_timestamps, covered)
    for index, header in enumerate(signature.unsigned):
        if header.label == labels.SIG_TST:
            for timestamp in _check_container(
                "sigTst", header.value, signature.signature_value
            ):
                if timestamp.time > certificate.not_valid_after_utc:
                    raise TimestampError(
                        "The signature time-stamp is later than the expiry of the signing certificate"
                    )
                verified.append(timestamp)
        elif header.label == labels.ARC_TST:
            covered = signature.archive_timestamp_input(
                detached_payload, external_aad, resolve, before=index
            )
            verified += _check_container("arcTst", header.value, covered)
        elif header.label in (labels.SIG_R_TST, labels.RFS_TST):
            covered = signature.references_timestamp_input(
                with_signature_value=header.label == labels.SIG_R_TST
            )
            verified += _check_container(header.kind, header.value, covered)
    return verified


def _check_container(
    kind: str, container: TimestampContainer, covered: bytes
) -> list[VerifiedTimestamp]:
    verified = []
    for token in container.tokens:
        parsed = Rfc3161Token.parse(token.value)
        if not parsed.covers(covered):
            raise TimestampError(
                f"A {kind} time-stamp does not cover what it should"
            )
        verified.append(VerifiedTimestamp(kind, parsed.time, parsed))
    return verified
