"""RFC 3161 time-stamp tokens, and what the time-stamps of a CB-AdES
signature cover (clauses 5.2.6, 5.3.3 and 5.3.5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from asn1crypto import cms
from cryptography import x509

from cb_ades import algorithms, cbor
from cb_ades.components import DetachedReferences, Resolver
from cb_ades.errors import TimestampError

if TYPE_CHECKING:
    from cb_ades.signature import CbAdesSignature


@dataclass
class Rfc3161Token:
    """A parsed RFC 3161 TimeStampToken: its time and message imprint, and
    its SignedData for a validator such as pyhanko."""

    der: bytes
    time: datetime
    hash_algorithm: str
    message_imprint: bytes
    signed_data: cms.SignedData

    @classmethod
    def parse(cls, der: bytes) -> Rfc3161Token:
        try:
            info = cms.ContentInfo.load(der)
            if info["content_type"].native != "signed_data":
                raise TimestampError("The token is not CMS SignedData")
            signed_data = info["content"]
            content = signed_data["encap_content_info"]
            if content["content_type"].native != "tst_info":
                raise TimestampError("The token does not hold a TSTInfo")
            tst_info = content["content"].parsed
            imprint = tst_info["message_imprint"]
            return cls(
                der,
                tst_info["gen_time"].native,
                imprint["hash_algorithm"]["algorithm"].native,
                imprint["hashed_message"].native,
                signed_data,
            )
        except (ValueError, TypeError, KeyError) as error:
            raise TimestampError(f"Not an RFC 3161 time-stamp token: {error}")

    def covers(self, data: bytes) -> bool:
        return algorithms.digest_matches(
            self.hash_algorithm, data, self.message_imprint
        )

    @property
    def certificates(self) -> list[x509.Certificate]:
        """The certificates embedded in the token, the TSA certificate
        among them when the TSA included it."""
        certificates = self.signed_data["certificates"]
        if not certificates:
            return []
        return [
            x509.load_der_x509_certificate(choice.chosen.dump())
            for choice in certificates
            if choice.name == "certificate"
        ]


def payload_timestamp_input(
    payload: bytes | None,
    detached: DetachedReferences | None = None,
    resolve: Resolver | None = None,
) -> bytes:
    """What an adoTst time-stamp covers (clause 5.2.6): the payload as a
    CBOR byte string, or the data objects that sigD references,
    concatenated."""
    if detached is not None:
        return detached.resolve(resolve)
    if payload is None:
        raise ValueError("The payload is needed for the payload time-stamp")
    return cbor.dumps(payload)


def archive_timestamp_input(
    signature: CbAdesSignature,
    payload: bytes,
    external_aad: bytes = b"",
    before: int | None = None,
) -> bytes:
    """What an arcTst time-stamp covers (clause 5.3.5.3): the encoded CBOR
    array of the context, the protected headers, the external data, the
    payload, the other fields of a counter signature, the signature value
    and the elements of uHeaders. For generation all elements; for
    validation, ``before`` is the index of the arcTst that holds the
    token, and only the elements before it."""
    items: list[Any] = [signature.context, signature.body_protected]
    if signature.signer_protected is not None:
        items.append(signature.signer_protected)
    items += [external_aad, payload]
    if signature.other_fields is not None:
        items.append(signature.other_fields)
    items.append(signature.signature_value)
    elements = signature.unsigned_encoded
    if before is not None:
        elements = elements[:before]
    items += elements or [b""]
    return cbor.dumps(items)
