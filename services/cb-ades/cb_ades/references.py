"""The references to validation data of annex A: the refs element, and
what the time-stamps on them, sigRTst and rfsTst, cover."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509 import ocsp

from cb_ades import algorithms, cbor, labels
from cb_ades.cbor import (
    array,
    byte_string,
    compact,
    date_time,
    date_time_value,
    mapping,
    optional,
    require,
    uri,
    uri_value,
)
from cb_ades.components import CertHash

if TYPE_CHECKING:
    from cb_ades.signature import CbAdesSignature


@dataclass
class CertificateReference:
    """CertId (clause A.1.1): the digest of a certificate, with the kid
    and a URL as hints."""

    digest: CertHash
    kid: int | str | bytes | None = None
    x5u: str | None = None

    @classmethod
    def of(
        cls,
        certificate: x509.Certificate,
        alg: int | str = algorithms.SHA256,
        x5u: str | None = None,
    ) -> CertificateReference:
        return cls(CertHash.of_certificate(certificate, alg), x5u=x5u)

    def to_cbor(self) -> dict:
        return compact(
            {1: self.digest.to_cbor(), 2: self.kid, 3: optional(self.x5u, uri)}
        )

    @classmethod
    def from_cbor(cls, item: Any, what: str = "CertId") -> CertificateReference:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the x5t member")
        kid = item.get(2)
        require(
            kid is None or isinstance(kid, (int, str, bytes)),
            f"{what} kid must be an integer, text or bytes",
        )
        return cls(
            digest=CertHash.from_cbor(item[1], f"{what} x5t"),
            kid=kid,
            x5u=optional(item.get(3), lambda v: uri_value(v, f"{what} x5u")),
        )


@dataclass
class CrlReference:
    """CRLRef (clause A.1.1): the digest of a DER-encoded CRL, and the
    CRLId that names it: its issuer, issue time and number."""

    digest: CertHash
    issuer: bytes | None = None
    issue_time: datetime | None = None
    number: int | None = None
    uri: str | None = None

    @classmethod
    def of(
        cls,
        crl: x509.CertificateRevocationList,
        alg: int | str = algorithms.SHA256,
        uri: str | None = None,
    ) -> CrlReference:
        try:
            number = crl.extensions.get_extension_for_class(
                x509.CRLNumber
            ).value.crl_number
        except x509.ExtensionNotFound:
            number = None
        return cls(
            CertHash.of(crl.public_bytes(Encoding.DER), alg),
            issuer=crl.issuer.public_bytes(),
            issue_time=crl.last_update_utc,
            number=number,
            uri=uri,
        )

    def to_cbor(self) -> dict:
        crl_id = None
        if self.issuer is not None or self.issue_time is not None:
            require(
                self.issuer is not None and self.issue_time is not None,
                "A CRLId needs both the issuer and the issue time",
            )
            crl_id = compact(
                {
                    1: self.issuer,
                    2: date_time(self.issue_time),
                    3: self.number,
                    4: optional(self.uri, uri),
                }
            )
        return compact({1: self.digest.to_cbor(), 2: crl_id})

    @classmethod
    def from_cbor(cls, item: Any, what: str = "CRLRef") -> CrlReference:
        item = mapping(item, what)
        require(1 in item, f"{what} must have the digAlgVal member")
        reference = cls(CertHash.from_cbor(item[1], f"{what} digAlgVal"))
        if 2 in item:
            crl_id = mapping(item[2], f"{what} crlId")
            require(
                1 in crl_id and 2 in crl_id,
                f"{what} crlId must have the issuer and issueTime members",
            )
            number = crl_id.get(3)
            require(
                number is None or (isinstance(number, int) and number >= 0),
                f"{what} number must be an unsigned integer",
            )
            reference.issuer = byte_string(crl_id[1], f"{what} issuer")
            reference.issue_time = date_time_value(
                crl_id[2], f"{what} issueTime"
            )
            reference.number = number
            reference.uri = optional(
                crl_id.get(4), lambda v: uri_value(v, f"{what} uri")
            )
        return reference


@dataclass
class OcspReference:
    """OCSPRef (clause A.1.1): the digest of a DER-encoded OCSPResponse and
    the OCSPId that names it: the responder, by name or by key, and the
    production time."""

    digest: CertHash
    produced_at: datetime
    responder_name: bytes | None = None
    responder_key: bytes | None = None
    uri: str | None = None

    @classmethod
    def of(
        cls,
        response: bytes,
        alg: int | str = algorithms.SHA256,
        uri: str | None = None,
    ) -> OcspReference:
        parsed = ocsp.load_der_ocsp_response(response)
        name = parsed.responder_name
        return cls(
            CertHash.of(response, alg),
            produced_at=parsed.produced_at_utc,
            responder_name=name.public_bytes() if name is not None else None,
            responder_key=parsed.responder_key_hash if name is None else None,
            uri=uri,
        )

    def to_cbor(self) -> dict:
        require(
            (self.responder_name is None) != (self.responder_key is None),
            "An OCSPId names the responder by name or by key",
        )
        if self.responder_name is not None:
            responder = {1: self.responder_name}
        else:
            responder = {2: self.responder_key}
        ocsp_id = compact(
            {
                1: responder,
                2: date_time(self.produced_at),
                3: optional(self.uri, uri),
            }
        )
        return {1: self.digest.to_cbor(), 2: ocsp_id}

    @classmethod
    def from_cbor(cls, item: Any, what: str = "OCSPRef") -> OcspReference:
        item = mapping(item, what)
        require(
            1 in item and 2 in item,
            f"{what} must have the digAlgVal and ocspId members",
        )
        ocsp_id = mapping(item[2], f"{what} ocspId")
        require(
            1 in ocsp_id and 2 in ocsp_id,
            f"{what} ocspId must have the responder and producedAt members",
        )
        responder = mapping(ocsp_id[1], f"{what} responderChoice")
        require(
            len(responder) == 1 and set(responder) <= {1, 2},
            f"{what} responderChoice is responderIdByName or responderIdByKey",
        )
        return cls(
            digest=CertHash.from_cbor(item[1], f"{what} digAlgVal"),
            produced_at=date_time_value(ocsp_id[2], f"{what} producedAt"),
            responder_name=optional(
                responder.get(1),
                lambda v: byte_string(v, f"{what} responderIdByName"),
            ),
            responder_key=optional(
                responder.get(2),
                lambda v: byte_string(v, f"{what} responderIdByKey"),
            ),
            uri=optional(ocsp_id.get(3), lambda v: uri_value(v, f"{what} uri")),
        )


@dataclass
class References:
    """refs (clause A.1.1): references to the certificates and revocation
    data that validate the signatures within the CB-AdES signature, the
    signing certificate excepted."""

    certificates: list[CertificateReference] | None = None
    crls: list[CrlReference] | None = None
    ocsps: list[OcspReference] | None = None
    other: list[Any] | None = None

    def to_cbor(self) -> dict:
        revocation = compact(
            {
                1: [r.to_cbor() for r in self.crls] if self.crls else None,
                2: [r.to_cbor() for r in self.ocsps] if self.ocsps else None,
                3: self.other or None,
            }
        )
        item = compact(
            {
                1: [r.to_cbor() for r in self.certificates]
                if self.certificates
                else None,
                2: revocation or None,
            }
        )
        require(item, "refs must not be empty")
        return item

    @classmethod
    def from_cbor(cls, item: Any, what: str = "refs") -> References:
        item = mapping(item, what)
        require(item, f"{what} must not be empty")
        revocation = optional(
            item.get(2), lambda v: mapping(v, f"{what} rRefs")
        )
        if revocation is not None:
            require(revocation, f"{what} rRefs must not be empty")
        revocation = revocation or {}
        return cls(
            certificates=optional(
                item.get(1),
                lambda v: [
                    CertificateReference.from_cbor(r)
                    for r in array(v, f"{what} xRefs")
                ],
            ),
            crls=optional(
                revocation.get(1),
                lambda v: [
                    CrlReference.from_cbor(r)
                    for r in array(v, f"{what} crlRefs")
                ],
            ),
            ocsps=optional(
                revocation.get(2),
                lambda v: [
                    OcspReference.from_cbor(r)
                    for r in array(v, f"{what} ocspRefs")
                ],
            ),
            other=optional(
                revocation.get(3), lambda v: list(array(v, f"{what} otherRefs"))
            ),
        )


def references_timestamp_input(
    signature: CbAdesSignature, with_signature_value: bool
) -> bytes:
    """What a sigRTst (with the signature value) or an rfsTst time-stamp
    covers (clause A.1.2): the sigTst and refs elements of uHeaders in
    their order, as an encoded CBOR array."""
    items: list[Any] = (
        [signature.signature_value] if with_signature_value else []
    )
    elements = [
        header.encoded
        for header in signature.unsigned
        if header.label in (labels.SIG_TST, labels.REFS)
    ]
    items += elements or [b""]
    return cbor.dumps(items)
