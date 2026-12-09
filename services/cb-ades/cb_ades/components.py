"""The CBOR types of ETSI TS 119 152-1 clause 5 as dataclasses. Each has
``to_cbor``, giving the CBOR data item, and ``from_cbor``, its parser,
which raises ``FormatError`` on a syntax error."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from asn1crypto import tsp
from asn1crypto import x509 as asn1_x509
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

from cb_ades import algorithms, cbor, labels
from cb_ades.cbor import (
    array,
    byte_string,
    compact,
    label,
    mapping,
    optional,
    require,
    text,
    uri,
    uri_value,
)
from cb_ades.errors import SignatureError

Resolver = Callable[[str], bytes]


def _parse_list(items: Any, what: str, parse: Callable[[Any], Any]) -> list:
    return [parse(item) for item in array(items, what)]


@dataclass
class CertHash:
    """COSE_CertHash (RFC 9360) and DigAlgVal: a digest algorithm identifier
    and the digest value."""

    alg: int | str
    value: bytes

    @classmethod
    def of(cls, data: bytes, alg: int | str = algorithms.SHA256) -> CertHash:
        return cls(alg, algorithms.digest(alg, data))

    @classmethod
    def of_certificate(
        cls, certificate: x509.Certificate, alg: int | str = algorithms.SHA256
    ) -> CertHash:
        return cls.of(certificate.public_bytes(Encoding.DER), alg)

    def matches(self, data: bytes) -> bool:
        return algorithms.digest_matches(self.alg, data, self.value)

    def matches_certificate(self, certificate: x509.Certificate) -> bool:
        return self.matches(certificate.public_bytes(Encoding.DER))

    def to_cbor(self) -> list:
        return [self.alg, self.value]

    @classmethod
    def from_cbor(cls, item: Any, what: str = "COSE_CertHash") -> CertHash:
        pair = array(item, what, at_least=2)
        require(len(pair) == 2, f"{what} must have two elements")
        return cls(
            label(pair[0], f"{what} hashAlg"),
            byte_string(pair[1], f"{what} hashValue"),
        )


@dataclass
class ObjectId:
    """oId (clause 5.4.1): the URI of an object, with an optional
    description and references to the documents specifying it."""

    id: str
    description: str | None = None
    doc_refs: list[str] | None = None

    def to_cbor(self) -> dict:
        return compact(
            {
                1: uri(self.id),
                2: self.description,
                3: [uri(ref) for ref in self.doc_refs]
                if self.doc_refs
                else None,
            }
        )

    @classmethod
    def from_cbor(cls, item: Any, what: str = "oId") -> ObjectId:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the id member")
        return cls(
            id=uri_value(item[1], f"{what} id"),
            description=optional(
                item.get(2), lambda v: text(v, f"{what} desc")
            ),
            doc_refs=optional(
                item.get(3),
                lambda v: _parse_list(
                    v,
                    f"{what} docRefs",
                    lambda r: uri_value(r, f"{what} docRefs"),
                ),
            ),
        )


@dataclass
class PkiObject:
    """pkiOb (clause 5.4.2): an encoded PKI object, DER unless ``encoding``
    says otherwise."""

    value: bytes
    encoding: str | None = None
    spec_ref: str | None = None

    @classmethod
    def of_certificate(cls, certificate: x509.Certificate) -> PkiObject:
        return cls(certificate.public_bytes(Encoding.DER))

    @classmethod
    def of_crl(cls, crl: x509.CertificateRevocationList) -> PkiObject:
        return cls(crl.public_bytes(Encoding.DER))

    @property
    def is_der(self) -> bool:
        return self.encoding in (None, labels.DER_ENCODING)

    def to_cbor(self) -> dict:
        return compact(
            {
                1: self.value,
                2: optional(self.encoding, uri),
                3: optional(self.spec_ref, uri),
            }
        )

    @classmethod
    def from_cbor(cls, item: Any, what: str = "pkiOb") -> PkiObject:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the val member")
        return cls(
            value=byte_string(item[1], f"{what} val"),
            encoding=optional(
                item.get(2), lambda v: uri_value(v, f"{what} encoding")
            ),
            spec_ref=optional(
                item.get(3), lambda v: uri_value(v, f"{what} specRef")
            ),
        )


@dataclass
class TimestampToken:
    """TstToken (clause 5.4.3.3). An RFC 3161 token has only ``value``, the
    DER-encoded TimeStampToken."""

    value: bytes
    type: str | None = None
    encoding: str | None = None
    spec_ref: str | None = None

    @property
    def is_rfc3161(self) -> bool:
        return (
            self.type is None
            and self.encoding is None
            and self.spec_ref is None
        )

    def to_cbor(self) -> dict:
        return compact(
            {
                1: self.value,
                2: self.type,
                3: optional(self.encoding, uri),
                4: optional(self.spec_ref, uri),
            }
        )

    @classmethod
    def from_cbor(cls, item: Any, what: str = "TstToken") -> TimestampToken:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the val member")
        return cls(
            value=byte_string(item[1], f"{what} val"),
            type=optional(item.get(2), lambda v: text(v, f"{what} type")),
            encoding=optional(
                item.get(3), lambda v: uri_value(v, f"{what} encoding")
            ),
            spec_ref=optional(
                item.get(4), lambda v: uri_value(v, f"{what} specRef")
            ),
        )


@dataclass
class TimestampContainer:
    """tstContainer (clause 5.4.3.3): one or more time-stamp tokens on the
    same data."""

    tokens: list[TimestampToken]

    @classmethod
    def of(cls, *tokens: bytes) -> TimestampContainer:
        return cls([TimestampToken(token) for token in tokens])

    def to_cbor(self) -> dict:
        return {1: [token.to_cbor() for token in self.tokens]}

    @classmethod
    def from_cbor(
        cls, item: Any, what: str = "tstContainer"
    ) -> TimestampContainer:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the tstTokens member")
        return cls(
            _parse_list(
                item[1],
                f"{what} tstTokens",
                lambda t: TimestampToken.from_cbor(t, f"{what} TstToken"),
            )
        )


@dataclass
class SignerCommitment:
    """SrCm (clause 5.2.3): one commitment of the signer, identified by a
    URI (the annex C commitments are constants of ``labels``)."""

    id: ObjectId
    qualifiers: list[Any] | None = None

    @classmethod
    def of(
        cls, commitment: str, description: str | None = None
    ) -> SignerCommitment:
        return cls(ObjectId(commitment, description))

    def to_cbor(self) -> dict:
        return compact({1: self.id.to_cbor(), 2: self.qualifiers or None})

    @classmethod
    def from_cbor(cls, item: Any, what: str = "SrCm") -> SignerCommitment:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the commId member")
        return cls(
            id=ObjectId.from_cbor(item[1], f"{what} commId"),
            qualifiers=optional(
                item.get(2), lambda v: list(array(v, f"{what} commQuals"))
            ),
        )


@dataclass
class SignatureProductionPlace:
    """sigPl (clause 5.2.4): the address of the signer, after
    schema.org/PostalAddress."""

    country: str | None = None
    locality: str | None = None
    region: str | None = None
    post_office_box: str | None = None
    postal_code: str | None = None
    street: str | None = None

    _MEMBERS = (
        "country",
        "locality",
        "region",
        "post_office_box",
        "postal_code",
        "street",
    )

    def to_cbor(self) -> dict:
        item = compact(
            {
                key: getattr(self, name)
                for key, name in enumerate(self._MEMBERS, start=1)
            }
        )
        require(item, "sigPl must have at least one member")
        return item

    @classmethod
    def from_cbor(
        cls, item: Any, what: str = "sigPl"
    ) -> SignatureProductionPlace:
        item = mapping(item, what)
        require(item, f"{what} must have at least one member")
        require(
            set(item) <= set(range(1, 7)),
            f"{what} has a member with an unknown key",
        )
        return cls(
            **{
                name: optional(
                    item.get(key), lambda v: text(v, f"{what} {name}")
                )
                for key, name in enumerate(cls._MEMBERS, start=1)
            }
        )


@dataclass
class CertifiedAttribute:
    """CertifiedAttr (clause 5.2.5): an attribute certificate, X.509
    (``x509AttrCert``) or of another type (``otherAttrCert``)."""

    certificate: PkiObject
    x509: bool = True

    def to_cbor(self) -> dict:
        return {1 if self.x509 else 2: self.certificate.to_cbor()}

    @classmethod
    def from_cbor(
        cls, item: Any, what: str = "CertifiedAttr"
    ) -> CertifiedAttribute:
        item = mapping(item, what)
        require(
            len(item) == 1 and set(item) <= {1, 2},
            f"{what} must have one member, x509AttrCert or otherAttrCert",
        )
        key, value = next(iter(item.items()))
        return cls(PkiObject.from_cbor(value, what), x509=key == 1)


@dataclass
class AttributeItem:
    """NotCertifiedItem (clause 5.2.5): claimed attributes or signed
    assertions of one media type. Encoded as the CDDL says, the values after
    the media type; an array ``[mediaType, [values]]`` is also read."""

    media_type: str
    values: list[Any]

    def to_cbor(self) -> list:
        require(self.values, "NotCertifiedItem must have at least one value")
        return [self.media_type, *self.values]

    @classmethod
    def from_cbor(
        cls, item: Any, what: str = "NotCertifiedItem"
    ) -> AttributeItem:
        item = array(item, what, at_least=2)
        values = item[1:]
        if len(values) == 1 and isinstance(values[0], list):
            values = list(array(values[0], f"{what} qVals"))
        return cls(text(item[0], f"{what} mediaType"), values)


@dataclass
class SignerAttributes:
    """srAts (clause 5.2.5): the attributes of the signer, certified by an
    attribute authority, asserted by a third party, or claimed."""

    certified: list[CertifiedAttribute] | None = None
    signed_assertions: list[AttributeItem] | None = None
    claimed: list[AttributeItem] | None = None

    def to_cbor(self) -> dict:
        item = compact(
            {
                1: [a.to_cbor() for a in self.certified]
                if self.certified
                else None,
                2: [a.to_cbor() for a in self.signed_assertions]
                if self.signed_assertions
                else None,
                3: [a.to_cbor() for a in self.claimed]
                if self.claimed
                else None,
            }
        )
        require(item, "srAts must not be empty")
        return item

    @classmethod
    def from_cbor(cls, item: Any, what: str = "srAts") -> SignerAttributes:
        item = mapping(item, what)
        require(item, f"{what} must not be empty")
        require(
            set(item) <= {1, 2, 3}, f"{what} has a member with an unknown key"
        )
        return cls(
            certified=optional(
                item.get(1),
                lambda v: _parse_list(
                    v, f"{what} certified", CertifiedAttribute.from_cbor
                ),
            ),
            signed_assertions=optional(
                item.get(2),
                lambda v: _parse_list(
                    v, f"{what} signedAssertions", AttributeItem.from_cbor
                ),
            ),
            claimed=optional(
                item.get(3),
                lambda v: _parse_list(
                    v, f"{what} claimed", AttributeItem.from_cbor
                ),
            ),
        )


@dataclass
class UserNotice:
    """SpUserNotice (clause 5.2.7.2): a notice shown when the signature is
    validated, as a text, or as notice numbers of an organisation."""

    organisation: str | None = None
    notice_numbers: list[int] | None = None
    text: str | None = None

    def to_cbor(self) -> dict:
        notice_ref = None
        if self.organisation is not None or self.notice_numbers is not None:
            require(
                self.organisation is not None and self.notice_numbers,
                "A notice reference needs both the organisation and the notice numbers",
            )
            notice_ref = {1: self.organisation, 2: self.notice_numbers}
        item = compact({1: notice_ref, 2: self.text})
        require(item, "spUserNotice must have a notice reference or a text")
        return item

    @classmethod
    def from_cbor(cls, item: Any, what: str = "spUserNotice") -> UserNotice:
        item = mapping(item, what)
        require(item, f"{what} must have a notice reference or a text")
        notice = cls(
            text=optional(item.get(2), lambda v: text(v, f"{what} explText"))
        )
        if 1 in item:
            ref = mapping(item[1], f"{what} noticeRef")
            require(
                1 in ref and 2 in ref,
                f"{what} noticeRef must have org and noticeNumbers",
            )
            numbers = array(ref[2], f"{what} noticeNumbers")
            require(
                all(
                    isinstance(n, int) and not isinstance(n, bool) and n >= 0
                    for n in numbers
                ),
                f"{what} noticeNumbers must be unsigned integers",
            )
            notice.organisation = text(ref[1], f"{what} org")
            notice.notice_numbers = list(numbers)
        return notice


@dataclass
class PolicyQualifier:
    """SigPQual (clause 5.2.7.2): the URL of the policy document, a user
    notice, the specification of the policy syntax, or other qualifiers."""

    uri: str | None = None
    user_notice: UserNotice | None = None
    spec: ObjectId | None = None
    other: dict[Any, Any] | None = None

    def to_cbor(self) -> dict:
        item = {
            **(self.other or {}),
            **compact(
                {
                    1: optional(self.uri, uri),
                    2: optional(self.user_notice, UserNotice.to_cbor),
                    3: optional(self.spec, ObjectId.to_cbor),
                }
            ),
        }
        require(item, "A signature policy qualifier must not be empty")
        return item

    @classmethod
    def from_cbor(cls, item: Any, what: str = "SigPQual") -> PolicyQualifier:
        item = mapping(item, what)
        require(item, f"{what} must not be empty")
        other = {
            key: value for key, value in item.items() if key not in (1, 2, 3)
        }
        return cls(
            uri=optional(item.get(1), lambda v: uri_value(v, f"{what} spURI")),
            user_notice=optional(item.get(2), UserNotice.from_cbor),
            spec=optional(
                item.get(3), lambda v: ObjectId.from_cbor(v, f"{what} spDSpec")
            ),
            other=other or None,
        )


@dataclass
class SignaturePolicyIdentifier:
    """sigPId (clause 5.2.7): the signature policy and the digest of its
    document."""

    id: ObjectId
    digest: CertHash
    digest_per_spec: bool = False
    qualifiers: list[PolicyQualifier] | None = None

    @property
    def spec(self) -> ObjectId | None:
        for qualifier in self.qualifiers or []:
            if qualifier.spec is not None:
                return qualifier.spec
        return None

    def to_cbor(self) -> dict:
        require(
            not self.digest_per_spec or self.spec is not None,
            "digPSp needs the spDSpec qualifier",
        )
        return compact(
            {
                1: self.id.to_cbor(),
                2: self.digest.to_cbor(),
                3: True if self.digest_per_spec else None,
                4: [q.to_cbor() for q in self.qualifiers]
                if self.qualifiers
                else None,
            }
        )

    @classmethod
    def from_cbor(
        cls, item: Any, what: str = "sigPId"
    ) -> SignaturePolicyIdentifier:
        item = mapping(item, what)
        require(
            1 in item and 2 in item,
            f"{what} must have the id and digAlgVal members",
        )
        digest_per_spec = item.get(3, False)
        require(
            isinstance(digest_per_spec, bool),
            f"{what} digPSp must be a boolean",
        )
        policy = cls(
            id=ObjectId.from_cbor(item[1], f"{what} id"),
            digest=CertHash.from_cbor(item[2], f"{what} digAlgVal"),
            digest_per_spec=digest_per_spec,
            qualifiers=optional(
                item.get(4),
                lambda v: _parse_list(
                    v, f"{what} sigPQuals", PolicyQualifier.from_cbor
                ),
            ),
        )
        require(
            not digest_per_spec or policy.spec is not None,
            f"{what} digPSp needs the spDSpec qualifier",
        )
        return policy


@dataclass
class DetachedReferences:
    """sigD (clause 5.2.8): references to the detached data objects that
    form the COSE payload, and the mechanism that processes them."""

    references: list[str]
    mechanism: str = labels.OBJECT_ID_BY_URI
    hash_alg: int | str | None = None
    hash_values: list[bytes] | None = None
    content_types: list[str | None] | None = None

    @classmethod
    def by_uri(
        cls,
        references: list[str],
        content_types: list[str | None] | None = None,
    ) -> DetachedReferences:
        return cls(
            references, labels.OBJECT_ID_BY_URI, content_types=content_types
        )

    @classmethod
    def by_uri_hash(
        cls,
        references: list[str],
        objects: list[bytes],
        hash_alg: int | str = algorithms.SHA256,
        content_types: list[str | None] | None = None,
    ) -> DetachedReferences:
        require(len(objects) == len(references), "One object per reference")
        return cls(
            references,
            labels.OBJECT_ID_BY_URI_HASH,
            hash_alg,
            [algorithms.digest(hash_alg, data) for data in objects],
            content_types,
        )

    @property
    def by_hash(self) -> bool:
        return self.mechanism == labels.OBJECT_ID_BY_URI_HASH

    def resolve(self, resolve: Resolver | None) -> bytes:
        """The data objects, dereferenced and concatenated (clause
        5.2.8.2.2); for ObjectIdByURIHash they must match the digests."""
        if self.mechanism not in (
            labels.OBJECT_ID_BY_URI,
            labels.OBJECT_ID_BY_URI_HASH,
        ):
            raise SignatureError(f"Unknown sigD mechanism {self.mechanism}")
        if resolve is None:
            raise ValueError(
                "The payload is referenced by sigD: pass a resolver"
            )
        objects = [resolve(reference) for reference in self.references]
        if self.by_hash:
            for reference, data, expected in zip(
                self.references, objects, self.hash_values or []
            ):
                if not algorithms.digest_matches(self.hash_alg, data, expected):
                    raise SignatureError(
                        f"The object {reference} does not match its digest in sigD"
                    )
        return b"".join(objects)

    def to_cbor(self) -> dict:
        return compact(
            {
                1: uri(self.mechanism),
                2: self.references,
                3: self.hash_alg,
                4: self.hash_values,
                5: self.content_types,
            }
        )

    @classmethod
    def from_cbor(cls, item: Any, what: str = "sigD") -> DetachedReferences:
        item = mapping(item, what)
        require(
            1 in item and 2 in item,
            f"{what} must have the mId and pars members",
        )
        references = _parse_list(
            item[2], f"{what} pars", lambda r: text(r, f"{what} pars")
        )
        detached = cls(
            references=references,
            mechanism=uri_value(item[1], f"{what} mId"),
            hash_alg=optional(item.get(3), lambda v: label(v, f"{what} hashM")),
            hash_values=optional(
                item.get(4),
                lambda v: _parse_list(
                    v,
                    f"{what} hashV",
                    lambda h: byte_string(h, f"{what} hashV"),
                ),
            ),
            content_types=optional(
                item.get(5), lambda v: list(array(v, f"{what} ctys"))
            ),
        )
        require(
            (detached.hash_alg is None) == (detached.hash_values is None),
            f"{what} hashM and hashV go together",
        )
        if detached.hash_values is not None:
            require(
                len(detached.hash_values) == len(references),
                f"{what} hashV needs one digest per reference",
            )
        if detached.content_types is not None:
            require(
                len(detached.content_types) == len(references),
                f"{what} ctys needs one element per reference",
            )
            require(
                all(
                    c is None or isinstance(c, (int, str))
                    for c in detached.content_types
                ),
                f"{what} ctys elements must be content types or null",
            )
        if detached.mechanism == labels.OBJECT_ID_BY_URI:
            require(
                detached.hash_alg is None,
                "ObjectIdByURI has no hashM and hashV",
            )
        if detached.by_hash:
            require(
                detached.hash_alg is not None,
                "ObjectIdByURIHash needs hashM and hashV",
            )
        return detached


def issuer_serial(certificate: x509.Certificate) -> bytes:
    """The DER-encoded IssuerSerial of a certificate (RFC 5035), the
    recommended content of kid (clause 5.1.4)."""
    parsed = asn1_x509.Certificate.load(certificate.public_bytes(Encoding.DER))
    issuer = asn1_x509.GeneralName(name="directory_name", value=parsed.issuer)
    return tsp.IssuerSerial(
        {
            "issuer": asn1_x509.GeneralNames([issuer]),
            "serial_number": parsed.serial_number,
        }
    ).dump()


@dataclass
class SignedHeaders:
    """The protected header parameters of a CB-AdES signature (clauses 5.1
    and 5.2). ``other`` keeps the header parameters that the specification
    does not profile."""

    alg: int | str | None = None
    content_type: int | str | None = None
    kid: bytes | None = None
    x5u: str | None = None
    x5t: CertHash | None = None
    x5chain: list[bytes] | None = None
    crit: list[int | str] | None = None
    cwt_claims: dict[Any, Any] | None = None
    x5ts: list[CertHash] | None = None
    commitments: list[SignerCommitment] | None = None
    production_place: SignatureProductionPlace | None = None
    signer_attributes: SignerAttributes | None = None
    payload_timestamps: TimestampContainer | None = None
    policy: SignaturePolicyIdentifier | None = None
    detached: DetachedReferences | None = None
    other: dict[Any, Any] = field(default_factory=dict)

    @property
    def signed_at(self) -> datetime | None:
        """The iat claim of the CWT claims header parameter."""
        issued_at = (self.cwt_claims or {}).get(labels.IAT)
        if issued_at is None:
            return None
        return datetime.fromtimestamp(issued_at, timezone.utc)

    @property
    def certificates(self) -> list[x509.Certificate]:
        return [
            x509.load_der_x509_certificate(der) for der in self.x5chain or []
        ]

    def to_map(self) -> dict:
        profiled = compact(
            {
                labels.ALG: self.alg,
                labels.CRIT: self.crit,
                labels.CONTENT_TYPE: self.content_type,
                labels.KID: self.kid,
                labels.CWT_CLAIMS: self.cwt_claims,
                labels.X5CHAIN: x5chain_to_cbor(self.x5chain),
                labels.X5T: optional(self.x5t, CertHash.to_cbor),
                labels.X5U: optional(self.x5u, uri),
                labels.X5TS: [h.to_cbor() for h in self.x5ts]
                if self.x5ts
                else None,
                labels.SR_CMS: [c.to_cbor() for c in self.commitments]
                if self.commitments
                else None,
                labels.SIG_PL: optional(
                    self.production_place, SignatureProductionPlace.to_cbor
                ),
                labels.SR_ATS: optional(
                    self.signer_attributes, SignerAttributes.to_cbor
                ),
                labels.ADO_TST: optional(
                    self.payload_timestamps, TimestampContainer.to_cbor
                ),
                labels.SIG_PID: optional(
                    self.policy, SignaturePolicyIdentifier.to_cbor
                ),
                labels.SIG_D: optional(
                    self.detached, DetachedReferences.to_cbor
                ),
            }
        )
        return {**self.other, **profiled}

    def encode(self) -> bytes:
        item = self.to_map()
        return cbor.dumps(item) if item else b""

    @classmethod
    def from_map(cls, item: dict) -> SignedHeaders:
        item = mapping(item, "protected header")
        claims = optional(
            item.get(labels.CWT_CLAIMS), lambda v: mapping(v, "CWT claims")
        )
        if claims is not None and labels.IAT in claims:
            require(
                isinstance(claims[labels.IAT], (int, float))
                and not isinstance(claims[labels.IAT], bool),
                "iat must be a NumericDate",
            )
        headers = cls(
            alg=optional(item.get(labels.ALG), lambda v: label(v, "alg")),
            content_type=optional(
                item.get(labels.CONTENT_TYPE),
                lambda v: label(v, "content type"),
            ),
            kid=optional(item.get(labels.KID), lambda v: byte_string(v, "kid")),
            x5u=optional(item.get(labels.X5U), lambda v: uri_value(v, "x5u")),
            x5t=optional(
                item.get(labels.X5T), lambda v: CertHash.from_cbor(v, "x5t")
            ),
            x5chain=optional(item.get(labels.X5CHAIN), x5chain_from_cbor),
            crit=optional(
                item.get(labels.CRIT),
                lambda v: _parse_list(
                    v, "crit", lambda c: label(c, "crit label")
                ),
            ),
            cwt_claims=claims,
            x5ts=optional(
                item.get(labels.X5TS),
                lambda v: _parse_list(
                    array(v, "x5ts", at_least=2),
                    "x5ts",
                    lambda h: CertHash.from_cbor(h, "x5ts"),
                ),
            ),
            commitments=optional(
                item.get(labels.SR_CMS),
                lambda v: _parse_list(v, "srCms", SignerCommitment.from_cbor),
            ),
            production_place=optional(
                item.get(labels.SIG_PL), SignatureProductionPlace.from_cbor
            ),
            signer_attributes=optional(
                item.get(labels.SR_ATS), SignerAttributes.from_cbor
            ),
            payload_timestamps=optional(
                item.get(labels.ADO_TST),
                lambda v: TimestampContainer.from_cbor(v, "adoTst"),
            ),
            policy=optional(
                item.get(labels.SIG_PID), SignaturePolicyIdentifier.from_cbor
            ),
            detached=optional(
                item.get(labels.SIG_D), DetachedReferences.from_cbor
            ),
            other={
                key: value
                for key, value in item.items()
                if key not in _PROFILED
            },
        )
        return headers

    @classmethod
    def decode(cls, protected: bytes) -> SignedHeaders:
        return cls.from_map(cbor.loads(protected) if protected else {})


_PROFILED = {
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


def x5chain_to_cbor(certificates: list[bytes] | None) -> Any:
    """COSE_X509 (RFC 9360): one certificate as a byte string, more as an
    array."""
    if not certificates:
        return None
    return certificates[0] if len(certificates) == 1 else list(certificates)


def x5chain_from_cbor(item: Any) -> list[bytes]:
    if isinstance(item, bytes):
        return [item]
    return _parse_list(
        array(item, "x5chain", at_least=2),
        "x5chain",
        lambda c: byte_string(c, "x5chain certificate"),
    )
