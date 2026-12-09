"""The cb-ades command: sign, verify and inspect CB-AdES signatures.

    cb-ades sign document.cbor --key key.pem --cert cert.pem --chain ca.pem \\
        --level B-T --tsa https://freetsa.org/tsr --out document.cbades
    cb-ades verify document.cbades [--payload document.cbor] [--trust-root ca.pem]
    cb-ades inspect document.cbades
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from cryptography import x509
from cryptography.hazmat.primitives.serialization import (
    load_der_private_key,
    load_pem_private_key,
)

from cb_ades import (
    CbAdesError,
    CbAdesSignature,
    Rfc3161Token,
    SignatureProductionPlace,
    SignedHeaders,
    Signer,
    SignerCommitment,
    ValidationData,
    labels,
    sign,
    verify,
)
from cb_ades.conformance import LEVELS
from cb_ades.tsa import http_timestamper
from cb_ades.verification import VerificationResult


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cb-ades", description=__doc__.split("\n")[0]
    )
    commands = parser.add_subparsers(dest="command", required=True)

    signing = commands.add_parser("sign", help="sign a file")
    signing.add_argument("payload", type=Path, help="the file to sign")
    signing.add_argument(
        "--key", type=Path, required=True, help="the private key, PEM or DER"
    )
    signing.add_argument(
        "--cert",
        type=Path,
        required=True,
        help="the signing certificate, PEM or DER",
    )
    signing.add_argument(
        "--chain",
        type=Path,
        nargs="*",
        default=[],
        help="the certificates of the path, PEM or DER",
    )
    signing.add_argument("--level", choices=LEVELS, default="B-B")
    signing.add_argument(
        "--tsa",
        help="the URL of the RFC 3161 time-stamping authority (B-T and above)",
    )
    signing.add_argument(
        "--tsa-auth",
        metavar="USER:PASSWORD",
        help="basic authentication for the TSA",
    )
    signing.add_argument(
        "--crl",
        type=Path,
        nargs="*",
        default=[],
        help="DER CRLs for the validation data (B-LT)",
    )
    signing.add_argument(
        "--ocsp",
        type=Path,
        nargs="*",
        default=[],
        help="DER OCSP responses for the validation data (B-LT)",
    )
    signing.add_argument(
        "--detached",
        action="store_true",
        help="leave the payload out of the signature",
    )
    signing.add_argument(
        "--content-type", help="the content type of the payload"
    )
    signing.add_argument(
        "--commitment",
        action="append",
        default=[],
        help="a commitment type URI, for example the ProofOfApproval of annex C",
    )
    signing.add_argument(
        "--country", help="the country of the signature production place"
    )
    signing.add_argument(
        "--locality", help="the locality of the signature production place"
    )
    signing.add_argument(
        "--certificate-reference",
        choices=["x5chain", "x5t", "x5ts"],
        default="x5chain",
    )
    signing.add_argument(
        "--multi-signer",
        action="store_true",
        help="a COSE_Sign instead of a COSE_Sign1",
    )
    signing.add_argument(
        "--untagged",
        action="store_true",
        help="no CBOR tag around the COSE structure",
    )
    signing.add_argument(
        "--out",
        "-o",
        type=Path,
        help="the output file (default: the payload file plus .cbades)",
    )
    signing.set_defaults(run=_sign)

    verifying = commands.add_parser("verify", help="verify a signature")
    verifying.add_argument("signature", type=Path)
    verifying.add_argument("--payload", type=Path, help="the detached payload")
    verifying.add_argument(
        "--cert",
        type=Path,
        help="the signing certificate, when the signature carries none",
    )
    verifying.add_argument(
        "--level", choices=LEVELS, help="the level to demand"
    )
    verifying.add_argument(
        "--trust-root",
        type=Path,
        nargs="*",
        default=[],
        help="trust anchors: also validates the certificates and time-stamp tokens",
    )
    verifying.add_argument(
        "--revocation",
        choices=["soft-fail", "hard-fail", "require"],
        default="soft-fail",
    )
    verifying.add_argument(
        "--signer", type=int, default=0, help="the signer of a COSE_Sign"
    )
    verifying.set_defaults(run=_verify)

    inspecting = commands.add_parser(
        "inspect", help="show the structure of a signature without verifying it"
    )
    inspecting.add_argument("signature", type=Path)
    inspecting.add_argument(
        "--signer", type=int, default=0, help="the signer of a COSE_Sign"
    )
    inspecting.set_defaults(run=_inspect)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (CbAdesError, ValueError, OSError) as error:
        print(f"cb-ades: {error}", file=sys.stderr)
        return 1


def _sign(args: argparse.Namespace) -> int:
    payload = args.payload.read_bytes()
    signer = Signer(
        _certificate(args.cert),
        chain=[c for path in args.chain for c in _certificates(path)],
        private_key=_private_key(args.key),
    )
    place = None
    if args.country or args.locality:
        place = SignatureProductionPlace(
            country=args.country, locality=args.locality
        )
    headers = SignedHeaders(
        content_type=args.content_type,
        commitments=[SignerCommitment.of(uri) for uri in args.commitment]
        or None,
        production_place=place,
    )
    rank = LEVELS.index(args.level)
    if rank >= 1 and not args.tsa:
        raise ValueError(
            f"{args.level} needs a time-stamping authority: --tsa URL"
        )
    auth = tuple(args.tsa_auth.split(":", 1)) if args.tsa_auth else None
    tsa = http_timestamper(args.tsa, auth=auth) if args.tsa else None
    detached = payload if args.detached else None

    signature = sign(
        payload,
        signer,
        headers,
        detached=args.detached,
        certificate_reference=args.certificate_reference,
        multi_signer=args.multi_signer,
        tagged=not args.untagged,
    )
    if rank >= 1:
        token = tsa(signature.signature_timestamp_input())
        signature.add_signature_timestamp(token)
    if rank >= 2:
        data = ValidationData.of(
            Rfc3161Token.parse(token).certificates,
            [path.read_bytes() for path in args.crl],
            [path.read_bytes() for path in args.ocsp],
        )
        if data.certificates or data.crls or data.ocsps:
            signature.add_validation_data(data)
        else:
            print(
                "cb-ades: no validation data to add: the TSA embedded no certificate and no --crl or --ocsp was given",
                file=sys.stderr,
            )
    if rank >= 3:
        token = tsa(
            signature.archive_timestamp_input(detached_payload=detached)
        )
        signature.add_archive_timestamp(token, detached_payload=detached)

    out = args.out or args.payload.with_name(args.payload.name + ".cbades")
    out.write_bytes(signature.encode())
    print(f"{out}: {_describe(verify(signature, detached_payload=detached))}")
    return 0


def _verify(args: argparse.Namespace) -> int:
    result = verify(
        args.signature.read_bytes(),
        detached_payload=args.payload.read_bytes() if args.payload else None,
        signing_certificate=_certificate(args.cert) if args.cert else None,
        level=args.level,
        signer=args.signer,
    )
    print(_describe(result))
    for timestamp in result.timestamps:
        print(f"  {timestamp.kind}: {timestamp.time.isoformat()}")
    for counter in result.counter_signatures:
        print(f"  counter signature: {_describe(counter)}")
    if args.trust_root:
        from cb_ades.pki import validate_pki_sync

        roots = [c for path in args.trust_root for c in _certificates(path)]
        validation = validate_pki_sync(
            result, roots, revocation_mode=args.revocation
        )
        print(
            f"  trusted: path of {validation.signing_certificate_path.pkix_len} certificate(s) at {validation.moment.isoformat()}, {len(validation.timestamps)} time-stamp(s)"
        )
    return 0


def _inspect(args: argparse.Namespace) -> int:
    signature = CbAdesSignature.decode(args.signature.read_bytes(), args.signer)
    message = signature.message
    structure = "COSE_Sign1" if signature.is_sign1 else "COSE_Sign"
    print(f"{structure}, {'tagged' if message.tagged else 'untagged'}")
    if signature.payload is None:
        print("payload: detached")
    else:
        print(f"payload: {len(signature.payload)} bytes")
    print("protected header parameters:")
    for name, value in _header_lines(signature.headers):
        print(f"  {name}: {value}")
    print(f"signature value: {len(signature.signature_value)} bytes")
    print("uHeaders:")
    for header in signature.unsigned:
        print(f"  {header.kind}: {_summary(header.label, header.value)}")
    return 0


def _describe(result: VerificationResult) -> str:
    subject = result.signing_certificate.subject.rfc4514_string()
    signed_at = (
        result.signed_at.isoformat() if result.signed_at else "no signing time"
    )
    return f"{result.level}, signed by {subject} at {signed_at}, {len(result.timestamps)} time-stamp(s)"


def _header_lines(headers: SignedHeaders) -> list[tuple[str, str]]:
    lines = []
    for name, value in vars(headers).items():
        if value is None or value == {}:
            continue
        if name == "cwt_claims":
            value = (
                f"iat {headers.signed_at.isoformat()}"
                if headers.signed_at
                else value
            )
        elif name == "x5chain":
            value = ", ".join(
                c.subject.rfc4514_string() for c in headers.certificates
            )
        elif isinstance(value, bytes):
            value = f"{len(value)} bytes"
        lines.append((name, str(value)))
    return lines


def _summary(label: int | str, value: object) -> str:
    if label in (
        labels.SIG_TST,
        labels.ARC_TST,
        labels.SIG_R_TST,
        labels.RFS_TST,
    ):
        times = [
            Rfc3161Token.parse(t.value).time.isoformat() for t in value.tokens
        ]
        return ", ".join(times)
    if label == labels.VAL_DATA:
        return (
            f"{len(value.certificates or [])} certificate(s), {len(value.crls or [])} CRL(s), "
            f"{len(value.ocsps or [])} OCSP response(s)"
        )
    if label == labels.X5CHAIN:
        return ", ".join(
            x509.load_der_x509_certificate(c).subject.rfc4514_string()
            for c in value
        )
    if label == labels.COUNTER_SIGNATURE:
        return "a counter signature"
    return str(value)


def _certificate(path: Path) -> x509.Certificate:
    return _certificates(path)[0]


def _certificates(path: Path) -> list[x509.Certificate]:
    data = path.read_bytes()
    if b"-----BEGIN" in data:
        return x509.load_pem_x509_certificates(data)
    return [x509.load_der_x509_certificate(data)]


def _private_key(path: Path):
    data = path.read_bytes()
    if b"-----BEGIN" in data:
        return load_pem_private_key(data, password=None)
    return load_der_private_key(data, password=None)


if __name__ == "__main__":
    sys.exit(main())
