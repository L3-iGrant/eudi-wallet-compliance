"""The requirements of clauses 4 and 5 on the structure of a CB-AdES
signature, and the baseline levels of table 14 (clause 6.3).

Each rule carries the id of its control in the catalogue of the EUDI
Wallet Compliance portal (CB-AdES-<clause>-NN) and gives a ``Finding``.
``findings`` reports every rule; ``check_structure`` and ``check_level``
raise ``ConformanceError`` on the first enforced rule that fails. Rules
with ``enforce=False`` only report, so that ``verify`` stays as strict as
it was."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from cb_ades import labels
from cb_ades.components import TimestampContainer
from cb_ades.cose import CoseSign
from cb_ades.errors import CbAdesError, ConformanceError
from cb_ades.signature import CbAdesSignature, CounterSignature
from cb_ades.timestamps import Rfc3161Token
from cb_ades.unsigned import KINDS, TIMESTAMP_LABELS, UnsignedHeader

# The header parameters this package understands when crit names them.
UNDERSTOOD = {
    labels.ALG,
    labels.CRIT,
    labels.CONTENT_TYPE,
    labels.KID,
    labels.CWT_CLAIMS,
    labels.X5CHAIN,
    labels.X5T,
    labels.X5U,
    labels.X5TS,
    labels.SR_CMS,
    labels.SIG_PL,
    labels.SR_ATS,
    labels.ADO_TST,
    labels.SIG_PID,
    labels.SIG_D,
}

LEVELS = ("B-B", "B-T", "B-LT", "B-LTA")


@dataclass
class Finding:
    control: str
    status: str  # "pass", "fail" or "na"
    note: str

    def __post_init__(self) -> None:
        # The portal shows notes as sentences, like the notes of its EAA checks.
        if not self.note.endswith("."):
            self.note += "."


Outcome = tuple[str, str]


def _ok(note: str) -> Outcome:
    return "pass", note


def _bad(note: str) -> Outcome:
    return "fail", note


def _na(note: str) -> Outcome:
    return "na", note


@dataclass
class Rule:
    control: str
    check: Callable[..., Outcome]
    enforce: bool = True


# Rules on the structure, shared by every level: check(signature, unsigned).


def _body_u_headers(s: CbAdesSignature, unsigned) -> Outcome:
    if not isinstance(s.message, CoseSign):
        return _na("The signature is a COSE_Sign1; it has no separate body layer")
    if labels.U_HEADERS in s.message.unprotected:
        return _bad("A COSE_Sign has no uHeaders in its body layer (clause 4.4)")
    return _ok("The body layer of the COSE_Sign has no uHeaders")


def _only_u_headers(s: CbAdesSignature, unsigned) -> Outcome:
    extra = set(s.unprotected) - {labels.U_HEADERS}
    if extra:
        return _bad(
            "The unprotected header contains members other than uHeaders (clause 4.4): "
            + ", ".join(str(label) for label in sorted(extra, key=str))
        )
    return _ok("The unprotected header has no member other than uHeaders")


def _u_headers_not_empty(s: CbAdesSignature, unsigned) -> Outcome:
    if labels.U_HEADERS not in s.unprotected:
        return _na("uHeaders absent; the rule applies only when uHeaders is present")
    if not unsigned:
        return _bad("uHeaders must not be empty (clause 5.3.1)")
    return _ok(f"uHeaders has {len(unsigned)} elements")


def _alg(s: CbAdesSignature, unsigned) -> Outcome:
    if s.headers.alg is None:
        return _bad("alg is missing (clause 5.1.2)")
    return _ok(f"alg {s.headers.alg} is in the protected header")


def _iat(s: CbAdesSignature, unsigned) -> Outcome:
    if s.headers.signed_at is None:
        return _bad("The CWT claims with iat are missing (clause 5.1.9)")
    return _ok(f"iat {s.headers.signed_at.isoformat()} is in the protected header")


def _certificate_binding(s: CbAdesSignature, unsigned) -> Outcome:
    h = s.headers
    found = [
        name
        for name, value in (("x5t", h.x5t), ("x5ts", h.x5ts), ("x5chain", h.x5chain))
        if value is not None
    ]
    if not found:
        return _bad("One of x5t, x5ts or x5chain must be signed (clause 5.2.2)")
    return _ok(f"The protected header has {', '.join(found)}")


def _crit_understood(s: CbAdesSignature, unsigned) -> Outcome:
    crit = s.headers.crit
    if not crit:
        return _na("crit absent; the rule applies only when crit is present")
    for name in crit:
        if name not in UNDERSTOOD:
            return _bad(
                f"crit names the header parameter {name!r}, which is not understood"
            )
    return _ok("Every header parameter that crit names is understood")


def _counter_signature_sig_d(s: CbAdesSignature, unsigned) -> Outcome:
    counters = [s] if isinstance(s, CounterSignature) else s.counter_signatures
    if not counters:
        return _na("No counter signature; the rule applies only to counter signatures")
    if any(c.headers.detached is not None for c in counters):
        return _bad("A counter signature has no sigD (clause 5.2.8.1)")
    return _ok("No counter signature has sigD")


def _sig_d_detached(s: CbAdesSignature, unsigned) -> Outcome:
    if s.headers.detached is None:
        return _na("sigD absent; the rule applies only when sigD is present")
    if s.payload is not None:
        return _bad("sigD is only for a detached payload (clause 5.2.8.1)")
    return _ok("sigD is present and the payload is detached")


def _crit_names_sig_d(s: CbAdesSignature, unsigned) -> Outcome:
    if s.headers.detached is None:
        return _na("sigD absent; the rule applies only when sigD is present")
    if labels.SIG_D not in (s.headers.crit or []):
        return _bad("crit must name sigD (clause 5.1.10)")
    return _ok("crit names sigD")


def _no_content_type_with_sig_d(s: CbAdesSignature, unsigned) -> Outcome:
    if s.headers.detached is None:
        return _na("sigD absent; the rule applies only when sigD is present")
    if s.headers.content_type is not None:
        return _bad("content type is not allowed with sigD (clause 5.1.3)")
    return _ok("sigD is present and content type is absent")


def _rfc3161_only(s: CbAdesSignature, unsigned) -> Outcome:
    containers = [
        (header.kind, header.value)
        for header in unsigned
        if header.label in TIMESTAMP_LABELS
    ]
    if s.headers.payload_timestamps is not None:
        containers.insert(0, ("adoTst", s.headers.payload_timestamps))
    if not containers:
        return _na("No time-stamp container; the rule applies only when uHeaders holds one")
    for kind, container in containers:
        if not _is_rfc3161_only(container):
            return _bad(
                f"{kind} may only hold RFC 3161 time-stamps in a baseline signature (clause 6.3)"
            )
    return _ok(
        f"{', '.join(kind for kind, _ in containers)} hold only RFC 3161 time-stamps"
    )


def _one_signature_timestamp(s: CbAdesSignature, unsigned) -> Outcome:
    sig_tst = [h for h in unsigned if h.label == labels.SIG_TST]
    if not sig_tst:
        return _na("sigTst absent; the rule applies only when sigTst is present")
    if any(len(h.value.tokens) != 1 for h in sig_tst):
        return _bad("A sigTst contains one time-stamp (clause 6.3, requirement c)")
    return _ok(f"Each of the {len(sig_tst)} sigTst holds one time-stamp")


def _needs_refs(label: int) -> Callable[..., Outcome]:
    def check(s: CbAdesSignature, unsigned) -> Outcome:
        present = {h.label for h in unsigned}
        if label not in present:
            return _na(f"{KINDS[label]} absent; the rule applies only when {KINDS[label]} is present")
        if labels.REFS not in present:
            return _bad(f"{KINDS[label]} needs the refs element (annex A.1.2)")
        return _ok(f"{KINDS[label]} comes with refs")

    return check


def _policy_store(s: CbAdesSignature, unsigned) -> Outcome:
    if not any(h.label == labels.SIG_PST for h in unsigned):
        return _na("sigPSt absent; the rule applies only when sigPSt is present")
    if s.headers.policy is None:
        return _bad(
            "sigPSt needs the sigPId header parameter (clause 6.3, requirement b)"
        )
    return _ok("sigPSt comes with sigPId and its policy digest")


def _signed_only(label: int, name: str) -> Callable[..., Outcome]:
    def check(s: CbAdesSignature, unsigned) -> Outcome:
        if label in s.unprotected:
            return _bad(f"{name} is in the unprotected header")
        return _na(f"{name} is not in the unprotected header")

    return check


def _u_headers_unprotected(s: CbAdesSignature, unsigned) -> Outcome:
    if labels.U_HEADERS in s.headers.other:
        return _bad("uHeaders is in the protected header")
    if labels.U_HEADERS in s.unprotected:
        return _ok("uHeaders is in the unprotected header")
    return _na("uHeaders absent; the rule applies only when uHeaders is present")


def _val_data_not_empty(s: CbAdesSignature, unsigned) -> Outcome:
    values = [h.value for h in unsigned if h.label == labels.VAL_DATA]
    if not values:
        return _na("valData absent; the rule applies only when valData is present")
    for v in values:
        if not (v.certificates or v.crls or v.ocsps or v.other_revocation):
            return _bad("valData is an empty map (clause 5.3.4)")
    return _ok("Every valData has certificates or revocation values")


def _refs_not_empty(s: CbAdesSignature, unsigned) -> Outcome:
    values = [h.value for h in unsigned if h.label == labels.REFS]
    if not values:
        return _na("refs absent; the rule applies only when refs is present")
    for v in values:
        if not (v.certificates or v.crls or v.ocsps or v.other):
            return _bad("refs is an empty map (annex A.1.1)")
    return _ok("Every refs has references")


STRUCTURE_RULES = [
    Rule("CB-AdES-4.4-03", _body_u_headers),
    Rule("CB-AdES-4.4-01", _only_u_headers),
    Rule("CB-AdES-5.3.1.1-08", _u_headers_not_empty),
    Rule("CB-AdES-5.1.2-01", _alg),
    Rule("CB-AdES-6.3-10", _iat),
    Rule("CB-AdES-5.2.2-07", _certificate_binding),
    Rule("CB-AdES-5.1.10-02", _crit_understood),
    Rule("CB-AdES-5.2.8.1-09", _counter_signature_sig_d),
    Rule("CB-AdES-5.2.8.1-03", _sig_d_detached),
    Rule("CB-AdES-5.1.10-04", _crit_names_sig_d),
    Rule("CB-AdES-5.1.3-03", _no_content_type_with_sig_d),
    Rule("CB-AdES-6.3-02", _rfc3161_only),
    Rule("CB-AdES-6.3-32", _one_signature_timestamp),
    Rule("CB-AdES-A.1.2.1.1-03", _needs_refs(labels.SIG_R_TST)),
    Rule("CB-AdES-A.1.2.2.1-03", _needs_refs(labels.RFS_TST)),
    Rule("CB-AdES-6.3-31", _policy_store),
    # Report only: verify() did not check these before.
    Rule("CB-AdES-5.1.3-01", _signed_only(labels.CONTENT_TYPE, "content type"), False),
    Rule("CB-AdES-5.1.10-01", _signed_only(labels.CRIT, "crit"), False),
    Rule("CB-AdES-5.1.9-07", _signed_only(labels.CWT_CLAIMS, "The CWT claims header parameter"), False),
    Rule("CB-AdES-5.3.1.1-10", _u_headers_unprotected, False),
    Rule("CB-AdES-5.3.4-02", _val_data_not_empty, False),
    Rule("CB-AdES-A.1.1-04", _refs_not_empty, False),
]


# Rules of table 14 for a level: check(signature, unsigned, level).


def _level_signature_timestamp(s, unsigned, level: str) -> Outcome:
    if LEVELS.index(level) < 1:
        return _na(f"{level} needs no sigTst")
    if not any(h.label == labels.SIG_TST for h in unsigned):
        return _bad(f"{level} needs a signature time-stamp (sigTst)")
    return _ok(f"{level} has sigTst")


def _level_forbids(label: int) -> Callable[..., Outcome]:
    def check(s, unsigned, level: str) -> Outcome:
        present = any(h.label == label for h in unsigned)
        if LEVELS.index(level) >= 2 and present:
            return _bad(f"{level} must not contain {KINDS[label]} (table 14)")
        return _ok(
            f"{KINDS[label]} {'is' if present else 'is not'} present at {level}"
        )

    return check


def _level_validation_data(s, unsigned, level: str) -> Outcome:
    if LEVELS.index(level) < 2:
        return _na(f"{level} needs no validation data")
    present = {h.label for h in unsigned}
    if labels.VAL_DATA not in present and not _tokens_embed_certificates(unsigned):
        return _bad(
            f"{level} needs the validation data of the time-stamps, in valData "
            "or in the tokens (clause 6.3, requirement h)"
        )
    return _ok(f"{level} has the validation data of its time-stamps")


def _level_archive_timestamp(s, unsigned, level: str) -> Outcome:
    if LEVELS.index(level) < 3:
        return _na(f"{level} needs no arcTst")
    if not any(h.label == labels.ARC_TST for h in unsigned):
        return _bad(f"{level} needs an archive time-stamp (arcTst)")
    return _ok(f"{level} has arcTst")


LEVEL_RULES = [
    Rule("CB-AdES-6.3-21", _level_signature_timestamp),
    Rule("CB-AdES-6.3-23", _level_forbids(labels.REFS)),
    Rule("CB-AdES-6.3-24", _level_forbids(labels.SIG_R_TST)),
    Rule("CB-AdES-6.3-25", _level_forbids(labels.RFS_TST)),
    Rule("CB-AdES-6.3-37", _level_validation_data),
    Rule("CB-AdES-6.3-29", _level_archive_timestamp),
]

UNSIGNED_WELL_FORMED = "CB-AdES-5.3.1.1-04"

CONTROLS = [UNSIGNED_WELL_FORMED] + [
    rule.control for rule in STRUCTURE_RULES + LEVEL_RULES
]


def findings(signature: CbAdesSignature) -> list[Finding]:
    """One finding for each control in ``CONTROLS``. When uHeaders cannot
    be decoded, the rules on its elements are not applicable."""
    try:
        unsigned = signature.unsigned
        well_formed = Finding(
            UNSIGNED_WELL_FORMED,
            *(
                _ok("Each uHeaders element is a byte string that wraps one member")
                if labels.U_HEADERS in signature.unprotected
                else _na("uHeaders absent; the rule applies only when uHeaders is present")
            ),
        )
    except CbAdesError as error:
        unsigned = None
        well_formed = Finding(UNSIGNED_WELL_FORMED, "fail", str(error))
    out = [well_formed]
    if unsigned is None:
        out += [
            Finding(rule.control, "na", "uHeaders cannot be decoded")
            for rule in STRUCTURE_RULES + LEVEL_RULES
        ]
        return out
    level = _level(unsigned)
    out += [Finding(r.control, *r.check(signature, unsigned)) for r in STRUCTURE_RULES]
    out += [Finding(r.control, *r.check(signature, unsigned, level)) for r in LEVEL_RULES]
    return out


def check_structure(signature: CbAdesSignature) -> None:
    """Raises ``ConformanceError`` when the COSE structure or the header
    parameters break a rule that every level shares."""
    unsigned = signature.unsigned
    for rule in STRUCTURE_RULES:
        if rule.enforce:
            status, note = rule.check(signature, unsigned)
            if status == "fail":
                raise ConformanceError(note)


def level_of(signature: CbAdesSignature) -> str:
    """The baseline level the unsigned elements of a signature point to:
    B-LTA with an archive time-stamp, B-LT with validation data, B-T with a
    signature time-stamp, else B-B."""
    return _level(signature.unsigned)


def _level(unsigned: list[UnsignedHeader]) -> str:
    present = {header.label for header in unsigned}
    if labels.ARC_TST in present:
        return "B-LTA"
    if labels.VAL_DATA in present and labels.SIG_TST in present:
        return "B-LT"
    if labels.SIG_TST in present:
        return "B-T"
    return "B-B"


def check_level(signature: CbAdesSignature, level: str) -> None:
    """Raises ``ConformanceError`` when the signature misses what table 14
    requires of ``level``."""
    if level not in LEVELS:
        raise ValueError(f"Unknown level {level!r}; one of {', '.join(LEVELS)}")
    unsigned = signature.unsigned
    for rule in LEVEL_RULES:
        status, note = rule.check(signature, unsigned, level)
        if status == "fail":
            raise ConformanceError(note)


def _tokens_embed_certificates(unsigned: list[UnsignedHeader]) -> bool:
    for header in unsigned:
        if header.label in TIMESTAMP_LABELS:
            for token in header.value.tokens:
                if not Rfc3161Token.parse(token.value).certificates:
                    return False
    return True


def _is_rfc3161_only(container: TimestampContainer) -> bool:
    return all(token.is_rfc3161 for token in container.tokens)
