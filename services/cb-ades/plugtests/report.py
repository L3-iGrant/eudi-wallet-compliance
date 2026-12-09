"""Verification reports on the CB-AdES signatures of the other Plugtests
participants, in the format of the portal: the root element VALID,
INVALID or INDETERMINATE, the REPORT child with the test case, and
SUBINDICATION children with the sub-indication of ETSI EN 319 102-1 and
the reasons.

    uv run python -m plugtests.report plugtests/portal --out plugtests/out/reports
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path
from xml.sax.saxutils import escape

import cbor2
from cryptography import x509

import cb_ades
from cb_ades import CbAdesSignature, algorithms, labels
from cb_ades.errors import (
    ConformanceError,
    FormatError,
    SignatureError,
    TimestampError,
)
from cb_ades.pki import PkiError, validate_pki_sync
from plugtests.material import DATA, POLICY_ID, POLICY_URL

EVENT_POLICY_NAMES = {POLICY_ID, POLICY_URL, "urn:oid:0.4.0.0.19102.1.1.1"}
EARLIER_POLICY_SHA256 = bytes.fromhex(
    "23847ed7c44f463f558f598d22d57cf32cfa39d712bc51e627011e5f167954d3"
)

OWN = "IGRANT"
TOOL = f"iGrant.io cb-ades {version('cb-ades')} (Python), plugtests.report"


@dataclass
class Verdict:
    indication: str
    subindications: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def xml(self, report: str) -> str:
        children = [f"<REPORT>{escape(report)}</REPORT>"]
        children.append(f"<INFO>{TOOL}</INFO>")
        children += [
            f"<SUBINDICATION>{escape(s)}</SUBINDICATION>"
            for s in self.subindications
        ]
        children += [
            f"<SUBINDICATION>{escape(n)}</SUBINDICATION>" for n in self.notes
        ]
        body = "\n  ".join(children)
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f"<{self.indication}>\n  {body}\n</{self.indication}>\n"
        )


def trust_roots(data: Path) -> list[x509.Certificate]:
    """The self-signed certificates of the Data folder of the portal and of
    the archives in it: InfoCert's and the test PKIs of the participants."""
    blobs = []
    for path in data.rglob("*"):
        if path.suffix.lower() in (".cer", ".crt", ".der", ".pem"):
            blobs.append(path.read_bytes())
        elif path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if name.lower().endswith((".cer", ".crt", ".der", ".pem")):
                        blobs.append(archive.read(name))
    roots = {}
    for blob in blobs:
        for certificate in _certificates(blob):
            if certificate.issuer == certificate.subject:
                roots[
                    certificate.fingerprint(
                        certificate.signature_hash_algorithm or _sha256()
                    )
                ] = certificate
    return list(roots.values())


def _sha256():
    from cryptography.hazmat.primitives import hashes

    return hashes.SHA256()


def _certificates(blob: bytes) -> list[x509.Certificate]:
    try:
        if b"-----BEGIN CERTIFICATE-----" in blob:
            return x509.load_pem_x509_certificates(blob)
        return [x509.load_der_x509_certificate(blob)]
    except ValueError:
        return []


class Verifier:
    def __init__(self, *folders: Path):
        self.roots = [
            root for folder in folders for root in trust_roots(folder)
        ]
        self.policy = (DATA / "Data/signature_creation_policy.der").read_bytes()
        self.payload = (DATA / "Data/toBeSigned.txt").read_bytes()

    def resolve(self, uri: str) -> bytes:
        name = uri.rsplit("/", 1)[-1]
        path = DATA / f"public-{name}"
        if not path.exists():
            raise ValueError(f"Cannot obtain the data object {uri}")
        return path.read_bytes()

    def verdict(self, data: bytes) -> Verdict:
        try:
            message = cb_ades.cose.decode(data)
        except Exception as error:
            return Verdict("INVALID", ["FORMAT_FAILURE"], [f"REASON: {error}"])
        signers = (
            len(message.signatures)
            if isinstance(message, cb_ades.cose.CoseSign)
            else 1
        )
        verdicts = [
            self.signer_verdict(data, index) for index in range(signers)
        ]
        rank = {"INVALID": 0, "INDETERMINATE": 1, "VALID": 2}
        worst = min(verdicts, key=lambda v: rank[v.indication])
        if signers > 1:
            notes = [
                f"SIGNER {i + 1}: {v.indication} {' '.join(v.subindications)}".strip()
                for i, v in enumerate(verdicts)
            ]
            return Verdict(
                worst.indication, worst.subindications, notes + worst.notes
            )
        return worst

    def signer_verdict(self, data: bytes, index: int) -> Verdict:
        notes: list[str] = []
        try:
            result = cb_ades.verify(
                data,
                signer=index,
                resolve=self.resolve,
                detached_payload=self._detached(data, index),
            )
        except TimestampError as error:
            text = str(error)
            if "arcTst" in text:
                stripped, note = self._without_legacy_archive(data, index)
                if stripped is None:
                    return Verdict(
                        "INVALID", ["HASH_FAILURE"], [f"REASON: {text}"]
                    )
                notes.append(note)
                try:
                    result = cb_ades.verify(
                        stripped, signer=index, resolve=self.resolve
                    )
                except Exception as again:
                    return self._from_error(again)
            elif "later than the expiry" in text:
                return Verdict(
                    "INDETERMINATE",
                    ["OUT_OF_BOUNDS_NOT_REVOKED"],
                    [f"REASON: {text}"],
                )
            else:
                return Verdict("INVALID", ["HASH_FAILURE"], [f"REASON: {text}"])
        except Exception as error:
            return self._from_error(error)

        policy = result.signature.headers.policy
        if policy is not None:
            names = {policy.id.id} | {
                q.uri for q in policy.qualifiers or [] if q.uri
            }
            if names & EVENT_POLICY_NAMES:
                if (
                    policy.digest.value == EARLIER_POLICY_SHA256
                    and policy.digest.alg == algorithms.SHA256
                ):
                    notes.append(
                        "NOTE: sigPId has the digest of the earlier version of the signature policy "
                        "document (473 octets), replaced on the portal on 27 October 2026"
                    )
                elif not policy.digest.matches(self.policy):
                    return Verdict(
                        "INDETERMINATE",
                        ["POLICY_PROCESSING_ERROR"],
                        [
                            "REASON: the digest in sigPId does not match the signature policy document"
                        ],
                    )
            else:
                notes.append(
                    f"NOTE: signature policy {policy.id.id} is not the one of the event; its digest was not checked"
                )

        try:
            validation = validate_pki_sync(
                result,
                self.roots,
                allow_fetching=True,
                revocation_mode="soft-fail",
            )
        except PkiError as error:
            return self._from_pki(str(error), notes)
        except Exception as error:
            return Verdict(
                "INDETERMINATE",
                ["GENERIC"],
                notes + [f"REASON: {type(error).__name__}: {error}"],
            )

        notes.insert(0, f"LEVEL: CB-AdES-{result.level}")
        notes.append(
            f"SIGNER: {result.signing_certificate.subject.rfc4514_string()}"
        )
        notes.append(f"VALIDATION TIME: {validation.moment.isoformat()}")
        return Verdict("VALID", [], notes)

    def _detached(self, data: bytes, index: int) -> bytes | None:
        signature = CbAdesSignature.decode(data, index)
        if signature.payload is None and signature.headers.detached is None:
            return self.payload
        return None

    def _without_legacy_archive(self, data: bytes, index: int):
        """A signature whose arcTst covers the archive input wrapped in a
        byte string, as before the ESI interim meeting of 6 November 2026,
        without its arcTst elements, to validate it at the level below."""
        signature = CbAdesSignature.decode(data, index)
        elements = signature.unsigned_encoded
        for position, header in enumerate(signature.unsigned):
            if header.label != labels.ARC_TST:
                continue
            bare = signature.archive_timestamp_input(
                detached_payload=self._detached(data, index),
                resolve=self.resolve,
                before=position,
            )
            wrapped = cbor2.dumps(bare)
            if not all(
                t_ok(token.value, wrapped) for token in header.value.tokens
            ):
                return None, None
        kept = [
            e
            for e, h in zip(elements, signature.unsigned)
            if h.label != labels.ARC_TST
        ]
        signature.unprotected[labels.U_HEADERS] = kept
        note = (
            "NOTE: the arcTst message imprint covers the archive input wrapped in a CBOR byte string "
            "(the reading before the ESI interim meeting of 6 November 2026); the arcTst were not "
            "used and the signature was validated at the level below"
        )
        return signature.encode(), note

    def _from_error(self, error: Exception) -> Verdict:
        text = f"REASON: {error}"
        if isinstance(error, SignatureError):
            if "x5t" in str(error) or "certificate" in str(error):
                return Verdict(
                    "INDETERMINATE", ["NO_SIGNING_CERTIFICATE_FOUND"], [text]
                )
            if "policy" in str(error):
                return Verdict(
                    "INDETERMINATE", ["POLICY_PROCESSING_ERROR"], [text]
                )
            return Verdict("INVALID", ["SIG_CRYPTO_FAILURE"], [text])
        if isinstance(error, (FormatError, ConformanceError)):
            return Verdict("INVALID", ["FORMAT_FAILURE"], [text])
        if isinstance(error, ValueError) and "data object" in str(error):
            return Verdict("INDETERMINATE", ["SIGNED_DATA_NOT_FOUND"], [text])
        return Verdict(
            "INDETERMINATE",
            ["GENERIC"],
            [f"REASON: {type(error).__name__}: {error}"],
        )

    def _from_pki(self, text: str, notes: list[str]) -> Verdict:
        lowered = text.lower()
        if "revoked" in lowered:
            sub = "REVOKED_NO_POE"
        elif (
            "expired" in lowered
            or "not valid" in lowered
            or "validity" in lowered
        ):
            sub = "OUT_OF_BOUNDS_NOT_REVOKED"
        elif "path" in lowered or "trust" in lowered and "unable" in lowered:
            sub = "NO_CERTIFICATE_CHAIN_FOUND"
        else:
            sub = "CERTIFICATE_CHAIN_GENERAL_FAILURE"
        return Verdict("INDETERMINATE", [sub], notes + [f"REASON: {text}"])


def t_ok(token: bytes, data: bytes) -> bool:
    from cb_ades.timestamps import Rfc3161Token

    return Rfc3161Token.parse(token).covers(data)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "portal", type=Path, help="the unpacked Download All archive"
    )
    parser.add_argument(
        "--out", type=Path, default=Path(__file__).parent / "out/reports"
    )
    parser.add_argument(
        "--only", help="a regular expression on PARTICIPANT/FILE"
    )
    args = parser.parse_args(argv)

    verifier = Verifier(args.portal / "Data", DATA / "roots")
    args.out.mkdir(parents=True, exist_ok=True)
    tally: Counter = Counter()
    for path in sorted(args.portal.glob("*/*.cbor")):
        participant = path.parent.name
        if participant in (OWN, "Data"):
            continue
        if args.only and not re.search(args.only, f"{participant}/{path.name}"):
            continue
        verdict = verifier.verdict(path.read_bytes())
        name = f"Verification_of_{participant}_{path.stem}.xml"
        (args.out / name).write_text(verdict.xml(path.stem))
        tally[(verdict.indication, tuple(verdict.subindications))] += 1
        print(
            f"{participant:6} {path.stem:28} {verdict.indication} {' '.join(verdict.subindications)}"
        )
    print()
    for (indication, subs), count in tally.most_common():
        print(f"{count:5} {indication} {' '.join(subs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
