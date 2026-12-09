"""The elements of the uHeaders unsigned header parameter (clause 5.3):
each a CBOR map with one member, wrapped in a byte string."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

from cb_ades import cbor, labels
from cb_ades.cbor import (
    byte_string,
    compact,
    mapping,
    optional,
    require,
    uri,
    uri_value,
)
from cb_ades.components import (
    ObjectId,
    PkiObject,
    TimestampContainer,
    x5chain_from_cbor,
    x5chain_to_cbor,
)
from cb_ades.references import References

KINDS = {
    labels.SIG_TST: "sigTst",
    labels.VAL_DATA: "valData",
    labels.ARC_TST: "arcTst",
    labels.REFS: "refs",
    labels.SIG_R_TST: "sigRTst",
    labels.RFS_TST: "rfsTst",
    labels.SIG_PST: "sigPSt",
    labels.COUNTER_SIGNATURE: "counterSignature",
    labels.COUNTER_SIGNATURE0: "counterSignature0",
    labels.X5CHAIN: "x5chain",
}
TIMESTAMP_LABELS = (
    labels.SIG_TST,
    labels.ARC_TST,
    labels.SIG_R_TST,
    labels.RFS_TST,
)


def _parse_list(items: Any, what: str, parse: Any) -> list:
    return [parse(item) for item in cbor.array(items, what)]


@dataclass
class CertificateValue:
    """X509OrOther (clause 5.3.4): a certificate value, X.509 (x509Cert)
    or of another type (otherCert)."""

    certificate: PkiObject
    x509: bool = True

    def to_cbor(self) -> dict:
        return {1 if self.x509 else 2: self.certificate.to_cbor()}

    @classmethod
    def from_cbor(
        cls, item: Any, what: str = "X509OrOther"
    ) -> CertificateValue:
        item = mapping(item, what)
        require(
            len(item) == 1 and set(item) <= {1, 2},
            f"{what} must have one member, x509Cert or otherCert",
        )
        key, value = next(iter(item.items()))
        return cls(PkiObject.from_cbor(value, what), x509=key == 1)


@dataclass
class ValidationData:
    """valData (clause 5.3.4): certificates and revocation values for
    validating any signature within the CB-AdES signature."""

    certificates: list[CertificateValue] | None = None
    crls: list[PkiObject] | None = None
    ocsps: list[PkiObject] | None = None
    other_revocation: list[PkiObject] | None = None

    @classmethod
    def of(
        cls,
        certificates: list[x509.Certificate] = (),
        crls: list[x509.CertificateRevocationList | bytes] = (),
        ocsps: list[bytes] = (),
    ) -> ValidationData:
        """From certificates and CRLs of the cryptography package, and
        DER-encoded OCSP responses."""
        return cls(
            certificates=[
                CertificateValue(PkiObject.of_certificate(c))
                for c in certificates
            ]
            or None,
            crls=[
                PkiObject(
                    c if isinstance(c, bytes) else c.public_bytes(Encoding.DER)
                )
                for c in crls
            ]
            or None,
            ocsps=[PkiObject(o) for o in ocsps] or None,
        )

    @property
    def x509_certificates(self) -> list[x509.Certificate]:
        return [
            x509.load_der_x509_certificate(value.certificate.value)
            for value in self.certificates or []
            if value.x509 and value.certificate.is_der
        ]

    def to_cbor(self) -> dict:
        revocation = compact(
            {
                1: [c.to_cbor() for c in self.crls] if self.crls else None,
                2: [o.to_cbor() for o in self.ocsps] if self.ocsps else None,
                3: [o.to_cbor() for o in self.other_revocation]
                if self.other_revocation
                else None,
            }
        )
        item = compact(
            {
                1: [c.to_cbor() for c in self.certificates]
                if self.certificates
                else None,
                2: revocation or None,
            }
        )
        require(item, "valData must not be empty")
        return item

    @classmethod
    def from_cbor(cls, item: Any, what: str = "valData") -> ValidationData:
        item = mapping(item, what)
        require(item, f"{what} must not be empty")
        revocation = optional(
            item.get(2), lambda v: mapping(v, f"{what} rVals")
        )
        if revocation is not None:
            require(revocation, f"{what} rVals must have at least one member")
        revocation = revocation or {}
        return cls(
            certificates=optional(
                item.get(1),
                lambda v: _parse_list(
                    v, f"{what} xVals", CertificateValue.from_cbor
                ),
            ),
            crls=optional(
                revocation.get(1),
                lambda v: _parse_list(
                    v, f"{what} crlVals", PkiObject.from_cbor
                ),
            ),
            ocsps=optional(
                revocation.get(2),
                lambda v: _parse_list(
                    v, f"{what} ocspVals", PkiObject.from_cbor
                ),
            ),
            other_revocation=optional(
                revocation.get(3),
                lambda v: _parse_list(
                    v, f"{what} otherVals", PkiObject.from_cbor
                ),
            ),
        )


@dataclass
class SignaturePolicyStore:
    """sigPSt (clause 5.3.2): the signature policy document itself, or a
    local URI where it is stored."""

    document: bytes | None = None
    local_uri: str | None = None
    spec: ObjectId | None = None

    def to_cbor(self) -> dict:
        require(
            (self.document is None) != (self.local_uri is None),
            "sigPSt holds the policy document or a local URI, not both",
        )
        if self.document is not None:
            document = {1: self.document}
        else:
            document = {2: uri(self.local_uri)}
        return compact({1: document, 2: optional(self.spec, ObjectId.to_cbor)})

    @classmethod
    def from_cbor(cls, item: Any, what: str = "sigPSt") -> SignaturePolicyStore:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the docOrLocalUri member")
        document = mapping(item[1], f"{what} docOrLocalUri")
        require(
            len(document) == 1 and set(document) <= {1, 2},
            f"{what} docOrLocalUri must have one member, sigPolDoc or sigPolLocalURI",
        )
        return cls(
            document=optional(
                document.get(1), lambda v: byte_string(v, f"{what} sigPolDoc")
            ),
            local_uri=optional(
                document.get(2),
                lambda v: uri_value(v, f"{what} sigPolLocalURI"),
            ),
            spec=optional(
                item.get(2), lambda v: ObjectId.from_cbor(v, f"{what} spDSpec")
            ),
        )


@dataclass
class UnsignedHeader:
    """One element of uHeaders: a map with one member, labelled as in
    table 8, wrapped in a byte string. ``value`` is the typed content for
    the elements of the specification, the CBOR item for the others."""

    label: int | str
    value: Any
    encoded: bytes

    @property
    def kind(self) -> str:
        return KINDS.get(self.label, str(self.label))

    @classmethod
    def of(cls, label: int | str, value: Any) -> UnsignedHeader:
        if label == labels.X5CHAIN:
            item = x5chain_to_cbor(value)
        elif hasattr(value, "to_cbor"):
            item = value.to_cbor()
        else:
            item = value
        return cls(label, value, cbor.dumps({label: item}))

    @classmethod
    def signature_timestamp(cls, *tokens: bytes) -> UnsignedHeader:
        return cls.of(labels.SIG_TST, TimestampContainer.of(*tokens))

    @classmethod
    def archive_timestamp(cls, *tokens: bytes) -> UnsignedHeader:
        return cls.of(labels.ARC_TST, TimestampContainer.of(*tokens))

    @classmethod
    def signature_and_references_timestamp(
        cls, *tokens: bytes
    ) -> UnsignedHeader:
        return cls.of(labels.SIG_R_TST, TimestampContainer.of(*tokens))

    @classmethod
    def references_timestamp(cls, *tokens: bytes) -> UnsignedHeader:
        return cls.of(labels.RFS_TST, TimestampContainer.of(*tokens))

    @classmethod
    def references(cls, refs: References) -> UnsignedHeader:
        return cls.of(labels.REFS, refs)

    @classmethod
    def validation_data(cls, data: ValidationData) -> UnsignedHeader:
        return cls.of(labels.VAL_DATA, data)

    @classmethod
    def policy_store(cls, store: SignaturePolicyStore) -> UnsignedHeader:
        return cls.of(labels.SIG_PST, store)

    @classmethod
    def x5chain(cls, certificates: list[x509.Certificate]) -> UnsignedHeader:
        return cls.of(
            labels.X5CHAIN, [c.public_bytes(Encoding.DER) for c in certificates]
        )

    @classmethod
    def decode(cls, encoded: bytes) -> UnsignedHeader:
        item = mapping(cbor.loads(encoded), "uHeaders element")
        require(
            len(item) == 1,
            "A uHeaders element is a map with one member (clause 5.3.1)",
        )
        label, value = next(iter(item.items()))
        return cls(label, _parse(label, value), encoded)


def _parse(label: int | str, value: Any) -> Any:
    if label in TIMESTAMP_LABELS:
        return TimestampContainer.from_cbor(value, KINDS[label])
    if label == labels.VAL_DATA:
        return ValidationData.from_cbor(value)
    if label == labels.REFS:
        return References.from_cbor(value)
    if label == labels.COUNTER_SIGNATURE0:
        return byte_string(value, "COSE_Countersignature0")
    if label == labels.SIG_PST:
        return SignaturePolicyStore.from_cbor(value)
    if label == labels.X5CHAIN:
        return x5chain_from_cbor(value)
    return value
