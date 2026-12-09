"""Augmentation tests: the other participants' CB-B-B-5, CB-B-T-1 and
CB-B-LT-1 signatures raised to a higher level with iGrant's test TSA, as
the Aug test cases of the portal define, in files named
Aug<LEVEL>-<N>_<PARTICIPANT>_<TEST CASE>.cbor. Only signatures that our own
report found VALID are augmented, and each result is verified at its level.

    uv run python -m plugtests.augment plugtests/portal --pki plugtests/secrets-pki
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import re
import sys
import zipfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

import cb_ades
from cb_ades import CbAdesSignature, ValidationData, labels
from cb_ades.pki import _certificate, _trust_anchor
from plugtests.generate import add_lta, add_t
from plugtests.material import DATA, HERE, test_pki_material
from plugtests.report import OWN, Verifier, _certificates

# test case: (original test case, unsigned elements to add, level reached)
CASES = {
    "AugT-1": ("CB-B-B-5", "T", "B-T"),
    "AugLT-1": ("CB-B-T-1", "LT", "B-LT"),
    "AugLT-2": ("CB-B-B-5", "T LT", "B-LT"),
    "AugLTA-1": ("CB-B-LT-1", "LTA", "B-LTA"),
    "AugLTA-2": ("CB-B-B-5", "T LT LTA", "B-LTA"),
}


def certificate_pool(portal: Path) -> list:
    """Every certificate we know of, to build the paths of other
    participants' signing certificates and TSAs."""
    pool = []
    for folder in (portal / "Data", DATA / "roots"):
        for path in folder.rglob("*"):
            if path.suffix.lower() in (".cer", ".crt", ".der", ".pem"):
                pool += _certificates(path.read_bytes())
            elif path.suffix.lower() == ".zip":
                with zipfile.ZipFile(path) as archive:
                    for name in archive.namelist():
                        if name.lower().endswith(
                            (".cer", ".crt", ".der", ".pem")
                        ):
                            pool += _certificates(archive.read(name))
    return pool


def collected_validation_data(
    signature: CbAdesSignature, roots: list, pool: list, next_tsa=None
) -> ValidationData | None:
    """The certificates, CRLs and OCSP responses that a full online
    validation of the signer and of every time-stamp (and of ``next_tsa``,
    the TSA about to add an arcTst) uses and that the signature does not
    carry yet, so that it validates offline."""
    from pyhanko.sign.validation.generic_cms import cms_basic_validation
    from pyhanko.sign.validation.status import TimestampSignatureStatus
    from pyhanko_certvalidator import CertificateValidator, ValidationContext

    result = cb_ades.verify(signature.encode())
    present = {c.public_bytes(Encoding.DER) for c in signature.certificates}
    crls, ocsps = set(), set()
    for header in signature.unsigned_of(labels.VAL_DATA):
        present |= {
            c.public_bytes(Encoding.DER) for c in header.value.x509_certificates
        }
        crls |= {c.value for c in header.value.crls or []}
        ocsps |= {o.value for o in header.value.ocsps or []}
    known = list(signature.certificates)
    for header in signature.unsigned_of(labels.VAL_DATA):
        known += header.value.x509_certificates
    for timestamp in result.timestamps:
        known += timestamp.token.certificates
    context = ValidationContext(
        trust_roots=[_trust_anchor(root) for root in roots],
        other_certs=[_certificate(c) for c in known + pool],
        crls=list(crls),
        ocsps=list(ocsps),
        allow_fetching=True,
        revocation_mode="hard-fail",
        retroactive_revinfo=True,
    )

    async def collect():
        paths = [
            await CertificateValidator(
                _certificate(result.signing_certificate),
                validation_context=context,
            ).async_validate_usage(set())
        ]
        for timestamp in result.timestamps:
            await cms_basic_validation(
                timestamp.token.signed_data,
                validation_context=context,
                key_usage_settings=TimestampSignatureStatus.default_usage_constraints(),
            )
        tsas = [t.token for t in result.timestamps]
        for token in tsas:
            signer = _token_signer(token)
            paths.append(
                await CertificateValidator(
                    _certificate(signer), validation_context=context
                ).async_validate_usage(
                    set(), extended_key_usage={"time_stamping"}
                )
            )
        if next_tsa is not None:
            paths.append(
                await CertificateValidator(
                    _certificate(next_tsa), validation_context=context
                ).async_validate_usage(
                    set(), extended_key_usage={"time_stamping"}
                )
            )
        return paths

    paths = asyncio.run(collect())
    certificates = []
    for path in paths:
        for cert in path.iter_certs(include_root=True):
            der = cert.dump()
            if der not in present:
                present.add(der)
                certificates.append(x509.load_der_x509_certificate(der))
    new_crls = [c.dump() for c in context.crls if c.dump() not in crls]
    new_ocsps = [o.dump() for o in context.ocsps if o.dump() not in ocsps]
    if not (certificates or new_crls or new_ocsps):
        return None
    return ValidationData.of(certificates, new_crls, new_ocsps)


def _token_signer(token) -> x509.Certificate:
    signer_info = token.signed_data["signer_infos"][0]
    sid = signer_info["sid"].chosen
    for certificate in token.certificates:
        if certificate.serial_number == sid["serial_number"].native:
            return certificate
    raise ValueError("The TSA certificate is not in the time-stamp token")


def augment(material, original: bytes, steps: str, pool: list, roots) -> bytes:
    signature = CbAdesSignature.decode(original)
    m = dataclasses.replace(material)
    tsa_certificate = material.certificate_pool[1]
    for step in steps.split():
        if step == "T":
            add_t(m, signature)
        elif step in ("LT", "LTA"):
            data = collected_validation_data(
                signature,
                roots,
                pool,
                next_tsa=tsa_certificate if step == "LTA" else None,
            )
            if data is not None:
                signature.add_validation_data(data)
            if step == "LTA":
                add_lta(m, signature)
    material.tokens = m.tokens
    return signature.encode()


def offline_problem(data: bytes, verifier) -> str | None:
    """Validation with only what the file carries, as an archive or the
    iGrant.io validation service sees it."""
    from cb_ades.pki import validate_pki_sync

    try:
        result = cb_ades.verify(data, resolve=verifier.resolve)
        validate_pki_sync(
            result,
            verifier.roots,
            allow_fetching=False,
            revocation_mode="soft-fail",
        )
    except Exception as error:
        return f"{type(error).__name__}: {error}"
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "portal", type=Path, help="the unpacked Download All archive"
    )
    parser.add_argument("--pki", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HERE / "out/IGRANT-aug")
    parser.add_argument(
        "--only", help="a regular expression on the output name"
    )
    args = parser.parse_args(argv)

    material = test_pki_material(args.pki)
    pool = certificate_pool(args.portal)
    verifier = Verifier(
        args.portal / "Data", DATA / "roots", args.pki / "public"
    )
    reports = HERE / "out/reports"
    args.out.mkdir(parents=True, exist_ok=True)
    written = skipped = 0
    for aug, (source, steps, level) in CASES.items():
        for path in sorted(args.portal.glob(f"*/{source}.cbor")):
            participant = path.parent.name
            if participant in (OWN, "ETSI", "Data"):
                continue
            name = f"{aug}_{participant}_{source}"
            if args.only and not re.search(args.only, name):
                continue
            report = reports / f"Verification_of_{participant}_{source}.xml"
            if not report.exists() or "<VALID>" not in report.read_text():
                print(
                    f"{name:32} skipped: our report on the original is not VALID"
                )
                skipped += 1
                continue
            try:
                data = augment(
                    material, path.read_bytes(), steps, pool, verifier.roots
                )
                result = cb_ades.verify(data, resolve=verifier.resolve)
                if result.level != level:
                    raise ValueError(f"level {result.level}, expected {level}")
                if level != "B-T" and (
                    problem := offline_problem(data, verifier)
                ):
                    raise ValueError(f"offline: {problem}")
                verdict = verifier.verdict(data)
                if verdict.indication != "VALID":
                    raise ValueError(
                        f"{verdict.indication} {verdict.subindications} {verdict.notes[-1:]}"
                    )
            except Exception as error:
                print(
                    f"{name:32} FAILED: {type(error).__name__}: {str(error)[:150]}"
                )
                skipped += 1
                continue
            (args.out / f"{name}.cbor").write_bytes(data)
            written += 1
            print(f"{name:32} {level}")
    print(
        f"{written} written, {skipped} skipped, {material.tokens} time-stamps"
    )
    with zipfile.ZipFile(args.out.with_suffix(".zip"), "w") as archive:
        for path in sorted(args.out.glob("*.cbor")):
            archive.write(path, path.name)
    print(args.out.with_suffix(".zip"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
