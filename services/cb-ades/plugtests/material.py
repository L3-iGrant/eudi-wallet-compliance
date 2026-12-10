"""The material of the CB-AdES Plugtests: the signers, the time-stamping
authority, the revocation data of the certificates, the attribute
certificate of CB-B-B-14, the signature policy and the data objects of
sigD. ``local_material`` builds a test PKI on the spot; ``portal_material``
reads the InfoCert credentials of the Plugtests portal from a secrets file
that the caller never prints."""

from __future__ import annotations

import os
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from asn1crypto import algos, cms, core, ocsp
from asn1crypto import x509 as asn1_x509
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import Encoding, pkcs12
from cryptography.x509.oid import AuthorityInformationAccessOID, NameOID

from cb_ades import Signer
from cb_ades.tsa import http_timestamper

HERE = Path(__file__).parent
DATA = HERE / "data"

PORTAL = "https://signature-plugtests.etsi.org/api/public/"
POLICY_ID = "urn:oid:0.4.0.19102.1.1.1"
POLICY_URL = PORTAL + "signature_creation_policy.der"
SIGD_URLS = [PORTAL + "sigD1.pdf", PORTAL + "sigD2.pdf"]

TimeStampingAuthority = Callable[[bytes], bytes]
Revocation = Callable[[x509.Certificate, x509.Certificate], tuple[list, list]]


@dataclass
class Material:
    signers: list[Signer]
    tsa: TimeStampingAuthority
    revocation: Revocation
    certificate_pool: list[x509.Certificate]
    attribute_certificate: bytes
    payload: bytes = field(
        default_factory=lambda: (DATA / "Data/toBeSigned.txt").read_bytes()
    )
    policy: bytes = field(
        default_factory=lambda: (
            DATA / "Data/signature_creation_policy.der"
        ).read_bytes()
    )
    tokens: int = 0

    def timestamp(self, data: bytes) -> bytes:
        self.tokens += 1
        return self.tsa(data)

    def resolve(self, uri: str) -> bytes:
        name = uri.rsplit("/", 1)[-1]
        return (DATA / f"public-{name}").read_bytes()

    def issuer_of(
        self, certificate: x509.Certificate
    ) -> x509.Certificate | None:
        if certificate.issuer == certificate.subject:
            return None
        for candidate in self.certificate_pool:
            if candidate.subject == certificate.issuer:
                return candidate
        return None


def _self_signed(certificate: x509.Certificate) -> bool:
    return certificate.issuer == certificate.subject


# Local test PKI


def _name(common_name: str) -> x509.Name:
    return x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
            x509.NameAttribute(
                NameOID.ORGANIZATION_NAME, "iGrant local test PKI"
            ),
            x509.NameAttribute(NameOID.COUNTRY_NAME, "SE"),
        ]
    )


def _certificate(
    name: str,
    key,
    issuer_name: x509.Name | None = None,
    issuer_key=None,
    ca: bool = False,
    time_stamping: bool = False,
) -> x509.Certificate:
    now = datetime.now(timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(_name(name))
        .issuer_name(issuer_name or _name(name))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=365))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), True)
    )
    if time_stamping:
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.TIME_STAMPING]),
            True,
        )
    return builder.sign(issuer_key or key, hashes.SHA256())


def local_material() -> Material:
    """Three signers (two ECDSA P-256, one RSA) and a TSA under one local CA,
    with CRLs made on demand: for runs without the portal credentials."""
    from cb_ades.tests.conftest import Identity, make_tsa

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = _certificate("Local Test CA", ca_key, ca=True)

    def issued(name: str, key, **kwargs) -> tuple:
        return key, _certificate(name, key, ca.subject, ca_key, **kwargs)

    keys = [
        issued("Local Signer 01", ec.generate_private_key(ec.SECP256R1())),
        issued("Local Signer 02", ec.generate_private_key(ec.SECP256R1())),
        issued(
            "Local Signer 03",
            rsa.generate_private_key(public_exponent=65537, key_size=2048),
        ),
    ]
    tsa_key, tsa_certificate = issued(
        "Local TSA",
        rsa.generate_private_key(public_exponent=65537, key_size=2048),
        time_stamping=True,
    )

    def revocation(certificate, issuer):
        now = datetime.now(timezone.utc)
        crl = (
            x509.CertificateRevocationListBuilder()
            .issuer_name(issuer.subject)
            .last_update(now)
            .next_update(now + timedelta(days=7))
            .sign(ca_key, hashes.SHA256())
        )
        return [crl], []

    signers = [
        Signer(certificate, chain=[ca], private_key=key)
        for key, certificate in keys
    ]
    return Material(
        signers=signers,
        tsa=make_tsa(Identity(tsa_key, tsa_certificate)),
        revocation=revocation,
        certificate_pool=[ca, tsa_certificate],
        attribute_certificate=attribute_certificate(
            signers[0].certificate, *_local_attribute_authority()
        ),
    )


def _local_attribute_authority():
    key = ec.generate_private_key(ec.SECP256R1())
    return key, _certificate("Local Attribute Authority", key)


# iGrant's own test PKI for the Plugtests

PKI_URL = "https://eudi-wallet-compliance.igrant.io/cb-ades/plugtests-2026/"
CRL_URL = PKI_URL + "igrant-test-root.crl"
ROOT_URL = PKI_URL + "igrant-test-root.cer"
PKI_NOT_BEFORE = datetime(2026, 12, 1, tzinfo=timezone.utc)
PKI_NOT_AFTER = datetime(2028, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
CRL_NEXT_UPDATE = datetime(2027, 1, 31, 23, 59, 59, tzinfo=timezone.utc)


def _igrant_name(common_name: str, person: bool = False) -> x509.Name:
    attributes = [
        x509.NameAttribute(NameOID.COUNTRY_NAME, "SE"),
        x509.NameAttribute(NameOID.LOCALITY_NAME, "Stockholm"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "iGrant Technologies AB"),
        x509.NameAttribute(
            NameOID.ORGANIZATIONAL_UNIT_NAME, "CB-AdES Plugtests 2026"
        ),
        x509.NameAttribute(NameOID.COMMON_NAME, common_name),
    ]
    if person:
        attributes.append(
            x509.NameAttribute(NameOID.EMAIL_ADDRESS, "support@igrant.io")
        )
    return x509.Name(attributes)


def _key_usage(**flags) -> x509.KeyUsage:
    names = (
        "digital_signature content_commitment key_encipherment "
        "data_encipherment key_agreement key_cert_sign crl_sign "
        "encipher_only decipher_only"
    ).split()
    return x509.KeyUsage(**{n: flags.get(n, False) for n in names})


def _issue(subject, key, root, root_key, usage, extended=None, ca=False):
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(root.subject if root else subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(PKI_NOT_BEFORE)
        .not_valid_after(PKI_NOT_AFTER)
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), True)
        .add_extension(usage, True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False
        )
    )
    if root is not None:
        builder = (
            builder.add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(
                    root.public_key()
                ),
                False,
            )
            .add_extension(
                x509.CRLDistributionPoints(
                    [
                        x509.DistributionPoint(
                            [x509.UniformResourceIdentifier(CRL_URL)],
                            None,
                            None,
                            None,
                        )
                    ]
                ),
                False,
            )
            .add_extension(
                x509.AuthorityInformationAccess(
                    [
                        x509.AccessDescription(
                            AuthorityInformationAccessOID.CA_ISSUERS,
                            x509.UniformResourceIdentifier(ROOT_URL),
                        )
                    ]
                ),
                False,
            )
        )
    if extended:
        builder = builder.add_extension(x509.ExtendedKeyUsage(extended), True)
    return builder.sign(root_key or key, hashes.SHA256())


def _save_key(path: Path, key) -> None:
    path.write_bytes(
        key.private_bytes(
            Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    path.chmod(0o600)


def make_test_pki(directory: Path) -> None:
    """Create iGrant's test PKI once: a root CA, three signers (two ECDSA
    P-256, one RSA 3072), a time-stamping authority and an attribute
    authority, all issued by the root, and the root's CRL. Keys stay in
    ``directory``; ``public/`` holds what is published."""
    if (directory / "root.cer").exists():
        raise SystemExit(f"{directory} already holds a test PKI")
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o700)
    public = directory / "public"
    public.mkdir(exist_ok=True)

    root_key = ec.generate_private_key(ec.SECP384R1())
    root = _issue(
        _igrant_name("iGrant CB-AdES Plugtests 2026 Test Root CA"),
        root_key,
        None,
        None,
        _key_usage(key_cert_sign=True, crl_sign=True),
        ca=True,
    )
    entities = {
        "signer1": ("iGrant CB-AdES Test Signer 01", "ec", True),
        "signer2": ("iGrant CB-AdES Test Signer 02", "ec", True),
        "signer3": ("iGrant CB-AdES Test Signer 03", "rsa", True),
        "tsa": ("iGrant CB-AdES Test TSA", "rsa", False),
        "aa": ("iGrant CB-AdES Test Attribute Authority", "ec", False),
    }
    for name, (common_name, kind, person) in entities.items():
        key = (
            ec.generate_private_key(ec.SECP256R1())
            if kind == "ec"
            else rsa.generate_private_key(public_exponent=65537, key_size=3072)
        )
        extended = None
        if name == "tsa":
            usage = _key_usage(digital_signature=True)
            extended = [x509.ExtendedKeyUsageOID.TIME_STAMPING]
        elif name == "aa":
            usage = _key_usage(digital_signature=True)
        else:
            usage = _key_usage(digital_signature=True, content_commitment=True)
        certificate = _issue(
            _igrant_name(common_name, person),
            key,
            root,
            root_key,
            usage,
            extended,
        )
        _save_key(directory / f"{name}-key.pem", key)
        der = certificate.public_bytes(Encoding.DER)
        (directory / f"{name}.cer").write_bytes(der)
        (public / f"igrant-test-{name}.cer").write_bytes(der)

    crl = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(root.subject)
        .last_update(datetime.now(timezone.utc).replace(microsecond=0))
        .next_update(CRL_NEXT_UPDATE)
        .add_extension(x509.CRLNumber(1), False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(
                root.public_key()
            ),
            False,
        )
        .sign(root_key, hashes.SHA256())
    )
    _save_key(directory / "root-key.pem", root_key)
    root_der = root.public_bytes(Encoding.DER)
    (directory / "root.cer").write_bytes(root_der)
    (public / "igrant-test-root.cer").write_bytes(root_der)
    (public / "igrant-test-root.crl").write_bytes(
        crl.public_bytes(Encoding.DER)
    )


def test_pki_material(directory: Path) -> Material:
    """The signers, TSA and attribute authority of iGrant's test PKI made by
    ``make_test_pki``; the revocation data is the published CRL."""
    from cb_ades.tests.conftest import Identity, make_tsa

    def load(name: str):
        key = serialization.load_pem_private_key(
            (directory / f"{name}-key.pem").read_bytes(), None
        )
        cert = x509.load_der_x509_certificate(
            (directory / f"{name}.cer").read_bytes()
        )
        return key, cert

    root = x509.load_der_x509_certificate((directory / "root.cer").read_bytes())
    crl = (directory / "public/igrant-test-root.crl").read_bytes()
    signers = []
    for number in (1, 2, 3):
        key, certificate = load(f"signer{number}")
        signers.append(Signer(certificate, chain=[root], private_key=key))
    tsa_key, tsa_certificate = load("tsa")
    aa_key, aa_certificate = load("aa")

    def revocation(certificate, issuer):
        if issuer.subject == root.subject:
            return [crl], []
        return online_revocation(certificate, issuer)

    return Material(
        signers=signers,
        tsa=make_tsa(Identity(tsa_key, tsa_certificate)),
        revocation=revocation,
        certificate_pool=[root, tsa_certificate, aa_certificate],
        attribute_certificate=attribute_certificate(
            signers[0].certificate, aa_key, aa_certificate
        ),
    )


# The portal credentials


def read_secrets(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return values


def _load_p12(path: str, password: str | None) -> Signer:
    key, certificate, chain = pkcs12.load_key_and_certificates(
        Path(path).expanduser().read_bytes(),
        password.encode() if password else None,
    )
    return Signer(certificate, chain=list(chain or []), private_key=key)


def portal_material(secrets_path: Path, attribute_authority: Path) -> Material:
    """The InfoCert signers and TSA account of the Plugtests portal.

    The secrets file holds CBADES_SIGNER1_P12 and CBADES_SIGNER1_PASSWORD,
    the same for SIGNER2 and SIGNER3 (optional: signer 1 stands in), and
    CBADES_TSA_URL, CBADES_TSA_USER and CBADES_TSA_PASSWORD."""
    secrets = {
        **read_secrets(secrets_path),
        **{k: v for k, v in os.environ.items() if k.startswith("CBADES_")},
    }
    signers = []
    for number in (1, 2, 3):
        p12 = secrets.get(f"CBADES_SIGNER{number}_P12")
        if p12:
            signers.append(
                _load_p12(p12, secrets.get(f"CBADES_SIGNER{number}_PASSWORD"))
            )
    if not signers:
        raise SystemExit("No CBADES_SIGNER1_P12 in the secrets file")
    while len(signers) < 3:
        signers.append(signers[-1])
    auth = None
    if secrets.get("CBADES_TSA_USER"):
        auth = (
            secrets["CBADES_TSA_USER"],
            secrets.get("CBADES_TSA_PASSWORD", ""),
        )
    tsa = http_timestamper(secrets["CBADES_TSA_URL"], auth=auth)
    pool = [
        x509.load_der_x509_certificate(p.read_bytes())
        for p in (DATA / "Data").glob("*.cer")
    ]
    for signer in signers:
        pool += signer.chain
    key, authority = _attribute_authority(attribute_authority)
    return Material(
        signers=signers,
        tsa=tsa,
        revocation=online_revocation,
        certificate_pool=pool,
        attribute_certificate=attribute_certificate(
            signers[0].certificate, key, authority
        ),
    )


def _attribute_authority(directory: Path):
    """iGrant's own attribute authority for CB-B-B-14, kept between runs so
    that its certificate can be published once."""
    key_path, cert_path = directory / "aa-key.pem", directory / "aa.cer"
    if key_path.exists():
        key = serialization.load_pem_private_key(key_path.read_bytes(), None)
        return key, x509.load_der_x509_certificate(cert_path.read_bytes())
    directory.mkdir(parents=True, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    name = x509.Name(
        [
            x509.NameAttribute(
                NameOID.COMMON_NAME, "iGrant CB-AdES Test Attribute Authority"
            ),
            x509.NameAttribute(
                NameOID.ORGANIZATION_NAME, "iGrant Technologies AB"
            ),
            x509.NameAttribute(NameOID.COUNTRY_NAME, "SE"),
        ]
    )
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            True,
        )
        .sign(key, hashes.SHA256())
    )
    key_path.write_bytes(
        key.private_bytes(
            Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_path.chmod(0o600)
    cert_path.write_bytes(certificate.public_bytes(Encoding.DER))
    return key, certificate


# Revocation data and the attribute certificate


def online_revocation(certificate, issuer) -> tuple[list, list]:
    """An OCSP response from the responder of the certificate, else the CRL
    of its distribution point: (crls, ocsp responses), DER-encoded."""
    try:
        aia = certificate.extensions.get_extension_for_class(
            x509.AuthorityInformationAccess
        ).value
        urls = [
            d.access_location.value
            for d in aia
            if d.access_method == AuthorityInformationAccessOID.OCSP
        ]
    except x509.ExtensionNotFound:
        urls = []
    for url in urls:
        response = _ocsp(url, certificate, issuer)
        if response is not None:
            return [], [response]
    try:
        points = certificate.extensions.get_extension_for_class(
            x509.CRLDistributionPoints
        ).value
    except x509.ExtensionNotFound:
        return [], []
    for point in points:
        for name in point.full_name or []:
            if isinstance(
                name, x509.UniformResourceIdentifier
            ) and name.value.startswith("http"):
                with urllib.request.urlopen(name.value, timeout=30) as reply:
                    return [reply.read()], []
    return [], []


def _ocsp(url: str, certificate, issuer) -> bytes | None:
    cert = asn1_x509.Certificate.load(certificate.public_bytes(Encoding.DER))
    issuer_cert = asn1_x509.Certificate.load(issuer.public_bytes(Encoding.DER))
    request = ocsp.OCSPRequest(
        {
            "tbs_request": {
                "request_list": [
                    {
                        "req_cert": {
                            "hash_algorithm": {"algorithm": "sha1"},
                            "issuer_name_hash": getattr(cert.issuer, "sha1"),
                            "issuer_key_hash": issuer_cert.public_key.sha1,
                            "serial_number": cert.serial_number,
                        }
                    }
                ]
            }
        }
    )
    http = urllib.request.Request(
        url, request.dump(), {"Content-Type": "application/ocsp-request"}
    )
    try:
        with urllib.request.urlopen(http, timeout=30) as reply:
            body = reply.read()
    except OSError:
        return None
    response = ocsp.OCSPResponse.load(body)
    if response["response_status"].native != "successful":
        return None
    return body


def attribute_certificate(
    holder: x509.Certificate, key, authority: x509.Certificate
) -> bytes:
    """An X.509 attribute certificate (RFC 5755) for the holder, with the
    role of a CB-AdES Plugtests participant."""
    holder_asn1 = asn1_x509.Certificate.load(holder.public_bytes(Encoding.DER))
    authority_asn1 = asn1_x509.Certificate.load(
        authority.public_bytes(Encoding.DER)
    )
    now = datetime.now(timezone.utc).replace(microsecond=0)
    ecdsa = isinstance(key, ec.EllipticCurvePrivateKey)
    algorithm = algos.SignedDigestAlgorithm(
        {"algorithm": "sha256_ecdsa" if ecdsa else "sha256_rsa"}
    )
    info = cms.AttributeCertificateInfoV2(
        {
            "version": "v2",
            "holder": cms.Holder(
                {
                    "base_certificate_id": cms.IssuerSerial(
                        {
                            "issuer": [
                                asn1_x509.GeneralName(
                                    name="directory_name",
                                    value=holder_asn1.issuer,
                                )
                            ],
                            "serial": holder_asn1.serial_number,
                        }
                    )
                }
            ),
            "issuer": cms.AttCertIssuer(
                name="v2_form",
                value=cms.V2Form(
                    {
                        "issuer_name": [
                            asn1_x509.GeneralName(
                                name="directory_name",
                                value=authority_asn1.subject,
                            )
                        ]
                    }
                ),
            ),
            "signature": algorithm,
            "serial_number": x509.random_serial_number(),
            "att_cert_validity_period": {
                "not_before_time": core.GeneralizedTime(
                    now - timedelta(days=1)
                ),
                "not_after_time": core.GeneralizedTime(
                    now + timedelta(days=365)
                ),
            },
            "attributes": [
                {
                    "type": "role",
                    "values": [
                        {
                            "role_name": asn1_x509.GeneralName(
                                name="uniform_resource_identifier",
                                value="urn:etsi:cb-ades-plugtests:participant",
                            )
                        }
                    ],
                }
            ],
            # noRevAvail (RFC 5755, 4.3.6): no revocation information is
            # published for this attribute certificate.
            "extensions": [
                {
                    "extn_id": "2.5.29.56",
                    "critical": False,
                    "extn_value": core.Null().dump(),
                }
            ],
        }
    )
    data = info.dump()
    if ecdsa:
        signature = key.sign(data, ec.ECDSA(hashes.SHA256()))
    else:
        from cryptography.hazmat.primitives.asymmetric import padding

        signature = key.sign(data, padding.PKCS1v15(), hashes.SHA256())
    return cms.AttributeCertificateV2(
        {
            "ac_info": info,
            "signature_algorithm": algorithm,
            "signature": signature,
        }
    ).dump()


__all__ = [
    "Material",
    "local_material",
    "portal_material",
    "POLICY_ID",
    "POLICY_URL",
    "SIGD_URLS",
]
