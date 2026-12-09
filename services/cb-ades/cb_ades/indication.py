"""The validation result of a CB-AdES signature as an indication and
sub-indications of ETSI EN 319 102-1, with the findings of the
conformance rules for each control of the catalogue."""

from __future__ import annotations

from dataclasses import dataclass, field

from cryptography import x509

import cb_ades
from cb_ades import conformance
from cb_ades.cose import CoseSign
from cb_ades.errors import (
    ConformanceError,
    FormatError,
    SignatureError,
    TimestampError,
)
from cb_ades.pki import PkiError, validate_pki_sync
from cb_ades.signature import CbAdesSignature

RANK = {"INVALID": 0, "INDETERMINATE": 1, "VALID": 2}
SEVERITY = {"fail": 2, "pass": 1, "na": 0}


@dataclass
class Verdict:
    indication: str
    subindications: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    level: str | None = None


@dataclass
class Assessment:
    verdict: Verdict
    signers: int
    findings: list[conformance.Finding]


def assess(
    data: bytes,
    trust_roots: list[x509.Certificate],
    *,
    detached_payload: bytes | None = None,
    allow_fetching: bool = False,
) -> Assessment:
    """The verdict on every signer (the worst one counts) and the findings
    of the conformance rules (the worst finding of the signers counts)."""
    try:
        message = cb_ades.cose.decode(data)
    except Exception as error:
        return Assessment(
            Verdict("INVALID", ["FORMAT_FAILURE"], [f"REASON: {error}"]),
            0,
            [
                conformance.Finding(c, "na", "The input is not a COSE signature")
                for c in conformance.CONTROLS
            ],
        )
    signers = len(message.signatures) if isinstance(message, CoseSign) else 1
    verdicts = []
    findings: dict[str, conformance.Finding] = {}
    for index in range(signers):
        verdicts.append(
            _signer_verdict(
                data, index, trust_roots, detached_payload, allow_fetching
            )
        )
        for finding in conformance.findings(CbAdesSignature(message, index)):
            if signers > 1:
                finding.note = f"Signer {index + 1}: {finding.note}"
            kept = findings.get(finding.control)
            if kept is None or SEVERITY[finding.status] > SEVERITY[kept.status]:
                findings[finding.control] = finding
    worst = min(verdicts, key=lambda v: RANK[v.indication])
    if signers > 1:
        worst = Verdict(
            worst.indication,
            worst.subindications,
            [
                f"SIGNER {i + 1}: {v.indication} {' '.join(v.subindications)}".strip()
                for i, v in enumerate(verdicts)
            ]
            + worst.notes,
            worst.level,
        )
    return Assessment(worst, signers, list(findings.values()))


def _signer_verdict(
    data: bytes,
    index: int,
    trust_roots: list[x509.Certificate],
    detached_payload: bytes | None,
    allow_fetching: bool,
) -> Verdict:
    try:
        result = cb_ades.verify(
            data, signer=index, detached_payload=detached_payload
        )
    except TimestampError as error:
        text = f"REASON: {error}"
        if "later than the expiry" in str(error):
            return Verdict("INDETERMINATE", ["OUT_OF_BOUNDS_NOT_REVOKED"], [text])
        return Verdict("INVALID", ["HASH_FAILURE"], [text])
    except Exception as error:
        return _from_error(error)

    notes = []
    if result.signature.headers.policy is not None:
        notes.append(
            "NOTE: the digest of the signature policy document was not checked"
        )
    try:
        validation = validate_pki_sync(
            result,
            trust_roots,
            allow_fetching=allow_fetching,
            revocation_mode="soft-fail",
        )
    except PkiError as error:
        return _from_pki(str(error), notes, result.level)
    except Exception as error:
        return Verdict(
            "INDETERMINATE",
            ["GENERIC"],
            notes + [f"REASON: {type(error).__name__}: {error}"],
            result.level,
        )
    notes.insert(0, f"LEVEL: CB-AdES-{result.level}")
    notes.append(f"SIGNER: {result.signing_certificate.subject.rfc4514_string()}")
    notes.append(f"VALIDATION TIME: {validation.moment.isoformat()}")
    return Verdict("VALID", [], notes, result.level)


def _from_error(error: Exception) -> Verdict:
    text = f"REASON: {error}"
    if isinstance(error, SignatureError):
        if "x5t" in str(error) or "certificate" in str(error):
            return Verdict("INDETERMINATE", ["NO_SIGNING_CERTIFICATE_FOUND"], [text])
        if "policy" in str(error):
            return Verdict("INDETERMINATE", ["POLICY_PROCESSING_ERROR"], [text])
        return Verdict("INVALID", ["SIG_CRYPTO_FAILURE"], [text])
    if isinstance(error, (FormatError, ConformanceError)):
        return Verdict("INVALID", ["FORMAT_FAILURE"], [text])
    if isinstance(error, ValueError) and "data object" in str(error):
        return Verdict("INDETERMINATE", ["SIGNED_DATA_NOT_FOUND"], [text])
    return Verdict(
        "INDETERMINATE", ["GENERIC"], [f"REASON: {type(error).__name__}: {error}"]
    )


def _from_pki(text: str, notes: list[str], level: str) -> Verdict:
    lowered = text.lower()
    if "revoked" in lowered:
        sub = "REVOKED_NO_POE"
    elif "expired" in lowered or "not valid" in lowered or "validity" in lowered:
        sub = "OUT_OF_BOUNDS_NOT_REVOKED"
    elif "path" in lowered or "trust" in lowered and "unable" in lowered:
        sub = "NO_CERTIFICATE_CHAIN_FOUND"
    else:
        sub = "CERTIFICATE_CHAIN_GENERAL_FAILURE"
    return Verdict("INDETERMINATE", [sub], notes + [f"REASON: {text}"], level)
