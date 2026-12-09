"""PKI validation of a verified CB-AdES signature on pyhanko and
pyhanko-certvalidator: the certification path of the signing certificate
and the time-stamp tokens, with the validation data the signature carries.
Optional: install the package with the ``pki`` extra."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable

from asn1crypto import x509 as asn1_x509
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from pyhanko.sign.validation.generic_cms import cms_basic_validation
from pyhanko.sign.validation.status import TimestampSignatureStatus
from pyhanko_certvalidator import CertificateValidator, ValidationContext
from pyhanko_certvalidator.authority import CertTrustAnchor, TrustQualifiers
from pyhanko_certvalidator.errors import PathError, ValidationError
from pyhanko_certvalidator.path import ValidationPath
from pyhanko_certvalidator.policy_decl import (
    CertRevTrustPolicy,
    FreshnessReqType,
    RevocationCheckingPolicy,
)

from cb_ades import labels
from cb_ades.errors import CbAdesError
from cb_ades.verification import VerificationResult


class PkiError(CbAdesError):
    """The signing certificate or a time-stamp token is not trusted."""


@dataclass
class PkiValidation:
    signing_certificate_path: ValidationPath
    moment: datetime
    timestamps: list[TimestampSignatureStatus] = field(default_factory=list)
    counter_signatures: list[PkiValidation] = field(default_factory=list)


async def validate_pki(
    result: VerificationResult,
    trust_roots: Iterable[x509.Certificate],
    *,
    moment: datetime | None = None,
    key_usage: Iterable[str] = (),
    revocation_mode: str = "soft-fail",
    allow_fetching: bool = False,
    certificates: Iterable[x509.Certificate] = (),
) -> PkiValidation:
    """Validates the certification path of the signing certificate and
    the signature of each time-stamp token, and the counter signatures
    the same way. Raises ``PkiError`` when one is not trusted.

    ``trust_roots`` are the only trust anchors. The certificates and
    revocation data come from the signature (x5chain, valData, the
    tokens) and ``certificates`` (such as intermediate CA certificates the
    signature lacks); ``allow_fetching`` fetches missing ones. ``moment`` is the
    validation time. By default the first of these that succeeds counts:
    now; at the time of the earliest signature time-stamp (the proof that
    the signature existed while the certificate was valid); both again
    with the revocation data issued after that time-stamp taken as fresh. A signing
    certificate issued after that time-stamp is not trusted. ``key_usage``: the keyUsage bits the signing
    certificate must have. ``revocation_mode`` is the one of
    pyhanko-certvalidator: soft-fail (the default) tolerates missing
    revocation data, hard-fail checks the certificates that name a CRL or
    OCSP source, and require checks every certificate, which is the mode
    for a B-LT signature that carries its revocation data."""
    signature = result.signature
    times = [t.time for t in result.timestamps if t.kind == "sigTst"]
    signature_time = min(times) if times else None
    # The ways to validate, the first that succeeds counts: now; at the
    # signature time-stamp; then both again with the revocation data issued
    # after the signature time-stamp taken as fresh.
    if moment is not None:
        attempts = [(moment, False)]
    else:
        now = datetime.now(timezone.utc)
        attempts = [(now, False)]
        if signature_time is not None:
            attempts += [
                (signature_time, False),
                (now, True),
                (signature_time, True),
            ]
    extra = list(certificates)
    certificates = list(signature.certificates) + extra
    crls: list[bytes] = []
    ocsps: list[bytes] = []
    for header in signature.unsigned_of(labels.VAL_DATA):
        certificates += header.value.x509_certificates
        crls += [crl.value for crl in header.value.crls or [] if crl.is_der]
        ocsps += [
            ocsp.value for ocsp in header.value.ocsps or [] if ocsp.is_der
        ]
    for timestamp in result.timestamps:
        certificates += timestamp.token.certificates

    def context_at(
        at: datetime, after_signature: bool = False
    ) -> ValidationContext:
        """``after_signature``: revocation data issued after the signature
        time-stamp is fresh enough however old it is now (the signature
        existed before), as for the long-term levels of AdES."""
        if after_signature:
            revocation = {
                "revinfo_policy": CertRevTrustPolicy(
                    RevocationCheckingPolicy.from_legacy(revocation_mode),
                    freshness=timedelta(0),
                    freshness_req_type=FreshnessReqType.TIME_AFTER_SIGNATURE,
                    retroactive_revinfo=True,
                ),
                "best_signature_time": signature_time,
            }
        else:
            revocation = {
                "revocation_mode": revocation_mode,
                "retroactive_revinfo": True,
            }
        return ValidationContext(
            trust_roots=[_trust_anchor(root) for root in trust_roots],
            other_certs=[_certificate(c) for c in certificates],
            moment=at,
            allow_fetching=allow_fetching,
            crls=crls,
            ocsps=ocsps,
            time_tolerance=timedelta(0),
            **revocation,
        )

    signing = result.signing_certificate
    if (
        signature_time is not None
        and signing.not_valid_before_utc > signature_time
    ):
        raise PkiError(
            "The signing certificate is not trusted: it was issued after the "
            "signature time-stamp"
        )
    path = None
    for moment, after_signature in attempts:
        context = context_at(moment, after_signature)
        validator = CertificateValidator(
            _certificate(signing), validation_context=context
        )
        try:
            path = await validator.async_validate_usage(set(key_usage))
            break
        except (PathError, ValidationError) as error:
            failure = error
    if path is None:
        raise PkiError(
            f"The signing certificate is not trusted: {failure}"
        ) from failure

    # Each time-stamp at its own time: an arcTst added years later comes
    # from a TSA whose certificate may postdate the signature time-stamp.
    statuses = []
    for timestamp in result.timestamps:
        own = max(moment, timestamp.time)
        tries = [(attempts[0][0], False), (own, False)]
        if signature_time is not None and len(attempts) > 1:
            tries += [(attempts[0][0], True), (own, True)]
        for at, after_signature in dict.fromkeys(tries):
            kwargs = await cms_basic_validation(
                timestamp.token.signed_data,
                validation_context=context_at(at, after_signature),
                status_kwargs={"timestamp": timestamp.time},
                key_usage_settings=TimestampSignatureStatus.default_usage_constraints(),
            )
            status = TimestampSignatureStatus(**kwargs)
            if status.intact and status.valid and status.trusted:
                break
        if not (status.intact and status.valid and status.trusted):
            raise PkiError(
                f"The {timestamp.kind} time-stamp is not trusted: {status.summary()}"
            )
        statuses.append(status)

    counter_signatures = [
        await validate_pki(
            counter,
            trust_roots,
            moment=moment,
            key_usage=key_usage,
            revocation_mode=revocation_mode,
            allow_fetching=allow_fetching,
            certificates=extra,
        )
        for counter in result.counter_signatures
    ]
    return PkiValidation(path, moment, statuses, counter_signatures)


def validate_pki_sync(
    result: VerificationResult,
    trust_roots: Iterable[x509.Certificate],
    **options,
) -> PkiValidation:
    """``validate_pki`` in an event loop of its own, for code that is not
    asynchronous. Refuses to run in a thread with a running event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Use validate_pki in asynchronous code")
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(
            validate_pki(result, trust_roots, **options)
        )
    finally:
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()


def _certificate(certificate: x509.Certificate) -> asn1_x509.Certificate:
    return asn1_x509.Certificate.load(certificate.public_bytes(Encoding.DER))


def _trust_anchor(root: x509.Certificate) -> CertTrustAnchor:
    """A trust root that keeps its own pathLenConstraint."""
    certificate = _certificate(root)
    limit = certificate.max_path_length
    return CertTrustAnchor(
        certificate,
        quals=TrustQualifiers(max_path_length=limit, max_aa_path_length=limit),
    )
