"""Generates the CB-AdES signatures of the 2026 Plugtests test cases
(CB-B-B-1 to -23, CB-B-T-1 to -3, CB-B-LT-1 to -3, CB-B-LTA-1 to -5) and
checks each with the library.

    uv run python -m plugtests.generate --local
    uv run python -m plugtests.generate --secrets plugtests/secrets.env
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path
from typing import Callable

from cryptography.hazmat.primitives.serialization import Encoding

import cb_ades
from cb_ades import (
    AttributeItem,
    CbAdesSignature,
    CertHash,
    CertifiedAttribute,
    DetachedReferences,
    ObjectId,
    PkiObject,
    PolicyQualifier,
    SignaturePolicyIdentifier,
    SignatureProductionPlace,
    SignedHeaders,
    SignerAttributes,
    SignerCommitment,
    TimestampContainer,
    ValidationData,
    algorithms,
    countersign,
    issuer_serial,
    labels,
    sign,
)
from cb_ades.timestamps import Rfc3161Token, payload_timestamp_input
from cb_ades.unsigned import SignaturePolicyStore
from plugtests.material import (
    HERE,
    POLICY_ID,
    POLICY_URL,
    SIGD_URLS,
    Material,
    local_material,
    make_test_pki,
    portal_material,
    test_pki_material,
)

TEXT = "text/plain"
CASES: dict[str, Callable[[Material], bytes]] = {}


def case(name: str):
    def register(function):
        CASES[name] = function
        return function

    return register


# Building blocks


def sign1(
    m: Material, headers: SignedHeaders | None = None, **kwargs
) -> CbAdesSignature:
    return sign(m.payload, m.signers[0], headers, tagged=False, **kwargs)


def sign_two(m: Material, tagged: bool = False) -> list[CbAdesSignature]:
    first = sign(m.payload, m.signers[0], multi_signer=True, tagged=tagged)
    second = sign(None, m.signers[1], add_to=first)
    return [first, second]


def policy(m: Material) -> SignaturePolicyIdentifier:
    return SignaturePolicyIdentifier(
        id=ObjectId(POLICY_ID),
        digest=CertHash.of(m.policy, algorithms.SHA256),
        qualifiers=[PolicyQualifier(uri=POLICY_URL)],
    )


def present_certificates(
    signature: CbAdesSignature, tokens: list[bytes]
) -> set[bytes]:
    present = {c.public_bytes(Encoding.DER) for c in signature.certificates}
    for token in tokens:
        present |= {
            c.public_bytes(Encoding.DER)
            for c in Rfc3161Token.parse(token).certificates
        }
    for header in signature.unsigned_of(labels.VAL_DATA):
        present |= {
            c.public_bytes(Encoding.DER) for c in header.value.x509_certificates
        }
    return present


def tsa_signer(m: Material, token: bytes):
    """The certificate that signed a time-stamp token, from the token or
    from the certificate pool."""
    from asn1crypto import cms

    signer_info = cms.ContentInfo.load(token)["content"]["signer_infos"][0]
    sid = signer_info["sid"].chosen
    candidates = Rfc3161Token.parse(token).certificates + m.certificate_pool
    for certificate in candidates:
        if (
            certificate.serial_number == sid["serial_number"].native
            and certificate.issuer.public_bytes() == sid["issuer"].dump()
        ):
            return certificate
    raise ValueError(
        "The certificate of the TSA is neither in the token nor known"
    )


def validation_data(
    m: Material, signature: CbAdesSignature, token: bytes
) -> ValidationData:
    """valData for the signing certificate and the TSA of ``token``: the
    certificates of their paths not already in the signature, and the
    revocation data of every certificate that is not a trust anchor."""
    tokens = [
        t.value
        for header in signature.unsigned
        if header.label in (labels.SIG_TST, labels.ARC_TST)
        for t in header.value.tokens
    ] + [token]
    present = present_certificates(signature, tokens)
    tsa_certificate = tsa_signer(m, token)
    paths = []
    for leaf in (signature.certificates[0], tsa_certificate):
        path, current = [leaf], leaf
        while (
            issuer := m.issuer_of(current)
        ) is not None and issuer not in path:
            path.append(issuer)
            current = issuer
        paths.append(path)
    certificates, crls, ocsps = [], [], []
    for path in paths:
        for certificate in path:
            der = certificate.public_bytes(Encoding.DER)
            if der not in present:
                certificates.append(certificate)
                present.add(der)
        for certificate, issuer in zip(path, path[1:]):
            found_crls, found_ocsps = m.revocation(certificate, issuer)
            crls += [c for c in found_crls if c not in crls]
            ocsps += [o for o in found_ocsps if o not in ocsps]
    return ValidationData.of(certificates, crls, ocsps)


def add_t(m: Material, signature: CbAdesSignature) -> bytes:
    token = m.timestamp(signature.signature_timestamp_input())
    signature.add_signature_timestamp(token)
    return token


def add_lt(m: Material, signature: CbAdesSignature, token: bytes) -> None:
    signature.add_validation_data(validation_data(m, signature, token))


def add_lta(m: Material, signature: CbAdesSignature) -> bytes:
    token = m.timestamp(signature.archive_timestamp_input())
    signature.add_archive_timestamp(token)
    return token


def to_lta(m: Material, signature: CbAdesSignature, archives: int = 1) -> None:
    token = add_t(m, signature)
    add_lt(m, signature, token)
    for number in range(archives):
        token = add_lta(m, signature)
        if number + 1 < archives:
            add_lt(m, signature, token)


# CB-AdES-B-B


@case("CB-B-B-1")
def b1(m):
    return sign(m.payload, m.signers[0], tagged=True).encode()


@case("CB-B-B-2")
def b2(m):
    return sign_two(m, tagged=True)[0].encode()


@case("CB-B-B-3")
def b3(m):
    return sign_two(m)[0].encode()


@case("CB-B-B-4")
def b4(m):
    first, second = sign_two(m)
    countersign(first, m.signers[2])
    countersign(second, m.signers[2])
    return first.encode()


@case("CB-B-B-5")
def b5(m):
    return sign1(m, SignedHeaders(content_type=TEXT)).encode()


@case("CB-B-B-6")
def b6(m):
    return sign1(
        m, SignedHeaders(kid=issuer_serial(m.signers[0].certificate))
    ).encode()


@case("CB-B-B-7")
def b7(m):
    return sign(
        m.payload, m.signers[0], tagged=True, certificate_reference="x5ts"
    ).encode()


@case("CB-B-B-8")
def b8(m):
    return sign1(m, SignedHeaders(crit=[labels.X5CHAIN])).encode()


@case("CB-B-B-9")
def b9(m):
    return sign1(
        m, SignedHeaders(x5t=CertHash.of_certificate(m.signers[0].certificate))
    ).encode()


@case("CB-B-B-10")
def b10(m):
    certificates = m.signers[0].certificates
    return sign1(
        m,
        SignedHeaders(x5ts=[CertHash.of_certificate(c) for c in certificates]),
    ).encode()


@case("CB-B-B-11")
def b11(m):
    detached = DetachedReferences.by_uri(SIGD_URLS, ["application/pdf"] * 2)
    return sign(
        None,
        m.signers[0],
        SignedHeaders(detached=detached),
        tagged=False,
        resolve=m.resolve,
    ).encode()


@case("CB-B-B-12")
def b12(m):
    detached = DetachedReferences.by_uri_hash(
        SIGD_URLS,
        [m.resolve(u) for u in SIGD_URLS],
        content_types=["application/pdf"] * 2,
    )
    return sign(
        None,
        m.signers[0],
        SignedHeaders(detached=detached),
        tagged=False,
        resolve=m.resolve,
    ).encode()


@case("CB-B-B-13")
def b13(m):
    attributes = SignerAttributes(
        claimed=[AttributeItem(TEXT, [{1: "CB-AdES plugtests participant"}])]
    )
    return sign1(m, SignedHeaders(signer_attributes=attributes)).encode()


@case("CB-B-B-14")
def b14(m):
    attributes = SignerAttributes(
        certified=[CertifiedAttribute(PkiObject(m.attribute_certificate))]
    )
    return sign1(m, SignedHeaders(signer_attributes=attributes)).encode()


@case("CB-B-B-15")
def b15(m):
    return sign1(
        m,
        SignedHeaders(
            commitments=[SignerCommitment.of(labels.PROOF_OF_ORIGIN)]
        ),
    ).encode()


@case("CB-B-B-16")
def b16(m):
    place = SignatureProductionPlace(
        country="FR", locality="Sophia Antipolis", postal_code="06921"
    )
    return sign1(m, SignedHeaders(production_place=place)).encode()


@case("CB-B-B-17")
def b17(m):
    return sign1(m, SignedHeaders(policy=policy(m))).encode()


@case("CB-B-B-18")
def b18(m):
    signature = sign1(m, SignedHeaders(policy=policy(m)))
    signature.add_policy_store(SignaturePolicyStore(document=m.policy))
    return signature.encode()


@case("CB-B-B-19")
def b19(m):
    token = m.timestamp(payload_timestamp_input(m.payload))
    return sign1(
        m, SignedHeaders(payload_timestamps=TimestampContainer.of(token))
    ).encode()


@case("CB-B-B-20")
def b20(m):
    signature = sign1(m)
    countersign(signature, m.signers[1])
    return signature.encode()


@case("CB-B-B-21")
def b21(m):
    signature = sign1(m)
    first = countersign(signature, m.signers[1])
    countersign(first, m.signers[2])
    return signature.encode()


@case("CB-B-B-22")
def b22(m):
    x5t = CertHash.of_certificate(m.signers[0].certificate, algorithms.SHA512)
    return sign1(m, SignedHeaders(content_type=TEXT, x5t=x5t)).encode()


@case("CB-B-B-23")
def b23(m):
    commitments = [
        SignerCommitment.of(
            labels.PROOF_OF_CREATION, "The signer has created the signed data"
        ),
        SignerCommitment.of(
            labels.PROOF_OF_APPROVAL,
            "The signer has approved the content of the signed data",
        ),
    ]
    return sign1(
        m, SignedHeaders(content_type=TEXT, commitments=commitments)
    ).encode()


# CB-AdES-B-T, B-LT and B-LTA: one function per level of the same signature


def t1(m):
    return sign1(m, SignedHeaders(content_type=TEXT))


def t2(m):
    return sign1(
        m,
        SignedHeaders(
            commitments=[SignerCommitment.of(labels.PROOF_OF_ORIGIN)]
        ),
    )


def t4(m):
    x5t = CertHash.of_certificate(m.signers[0].certificate, algorithms.SHA512)
    return sign1(m, SignedHeaders(x5t=x5t))


for number, build in ((1, t1), (2, t2)):

    def make(build=build):
        def bt(m):
            signature = build(m)
            add_t(m, signature)
            return signature.encode()

        def blt(m):
            signature = build(m)
            add_lt(m, signature, add_t(m, signature))
            return signature.encode()

        def blta(m):
            signature = build(m)
            to_lta(m, signature)
            return signature.encode()

        return bt, blt, blta

    bt, blt, blta = make()
    CASES[f"CB-B-T-{number}"] = bt
    CASES[f"CB-B-LT-{number}"] = blt
    CASES[f"CB-B-LTA-{number}"] = blta


@case("CB-B-T-3")
def bt3(m):
    signatures = sign_two(m)
    for signature in signatures:
        add_t(m, signature)
    return signatures[0].encode()


@case("CB-B-LT-3")
def blt3(m):
    signatures = sign_two(m)
    for signature in signatures:
        add_lt(m, signature, add_t(m, signature))
    return signatures[0].encode()


@case("CB-B-LTA-3")
def blta3(m):
    signatures = sign_two(m)
    for signature in signatures:
        to_lta(m, signature)
    return signatures[0].encode()


@case("CB-B-LTA-4")
def blta4(m):
    signature = t4(m)
    to_lta(m, signature, archives=2)
    return signature.encode()


@case("CB-B-LTA-5")
def blta5(m):
    signatures = sign_two(m)
    for signature in signatures:
        to_lta(m, signature, archives=2)
    return signatures[0].encode()


ORDER = (
    [f"CB-B-B-{n}" for n in range(1, 24)]
    + [f"CB-B-T-{n}" for n in range(1, 4)]
    + [f"CB-B-LT-{n}" for n in range(1, 4)]
    + [f"CB-B-LTA-{n}" for n in range(1, 6)]
)
EXPECTED_LEVEL = {"B": "B-B", "T": "B-T", "LT": "B-LT", "LTA": "B-LTA"}


def check(name: str, data: bytes, m: Material) -> str:
    result = cb_ades.verify(data, resolve=m.resolve)
    level = EXPECTED_LEVEL[name.split("-")[2]]
    if result.level != level:
        raise AssertionError(f"level {result.level}, expected {level}")
    signers = (
        2 if isinstance(result.signature.message, cb_ades.cose.CoseSign) else 1
    )
    for index in range(1, signers):
        other = cb_ades.verify(data, signer=index, resolve=m.resolve)
        if other.level != level:
            raise AssertionError(f"signer {index}: level {other.level}")
    return result.level


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--local", action="store_true", help="a local test PKI and TSA"
    )
    source.add_argument("--secrets", type=Path, help="the portal credentials")
    source.add_argument(
        "--pki",
        type=Path,
        help="iGrant's test PKI (plugtests/secrets-pki), made on first use",
    )
    parser.add_argument("--out", type=Path)
    parser.add_argument("cases", nargs="*", help="test cases, default all")
    args = parser.parse_args(argv)

    if args.local:
        m = local_material()
        out = args.out or HERE / "out/local"
    elif args.pki:
        if not (args.pki / "root.cer").exists():
            make_test_pki(args.pki)
        m = test_pki_material(args.pki)
        out = args.out or HERE / "out/IGRANT"
    else:
        m = portal_material(args.secrets, HERE / "secrets-aa")
        out = args.out or HERE / "out/IGRANT"
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name in args.cases or ORDER:
        try:
            data = CASES[name](m)
            level = check(name, data, m)
            (out / f"{name}.cbor").write_bytes(data)
            print(f"{name:12} {level:14} {len(data):6} bytes")
        except Exception as error:
            failed += 1
            print(f"{name:12} FAILED: {type(error).__name__}: {error}")
    print(f"{m.tokens} time-stamps requested")
    with zipfile.ZipFile(out.with_suffix(".zip"), "w") as archive:
        for path in sorted(out.glob("*.cbor")):
            archive.write(path, path.name)
    print(f"{out.with_suffix('.zip')}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
