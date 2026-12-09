"""COSE_Sign1 and COSE_Sign (RFC 9052) as plain structures. A protected
header stays the byte string it was received as, so that the signature and
the time-stamps over it keep verifying."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cbor2

from cb_ades import cbor
from cb_ades.cbor import array, byte_string, mapping, require

SIGN1_TAG = 18
SIGN_TAG = 98


def sig_structure(
    context: str,
    body_protected: bytes,
    signer_protected: bytes | None,
    external_aad: bytes,
    payload: bytes,
    other_fields: list[bytes] | None = None,
) -> bytes:
    """The Sig_structure that is signed (RFC 9052 clause 4.4), or the
    Countersign_structure (RFC 9338 clause 3.3) when ``other_fields`` or a
    countersignature context is given."""
    structure: list[Any] = [context, body_protected]
    if signer_protected is not None:
        structure.append(signer_protected)
    structure += [external_aad, payload]
    if other_fields is not None:
        structure.append(other_fields)
    return cbor.dumps(structure)


@dataclass
class CoseSign1:
    protected: bytes
    unprotected: dict[Any, Any]
    payload: bytes | None
    signature: bytes
    tagged: bool = True

    context = "Signature1"

    def to_be_signed(self, payload: bytes, external_aad: bytes = b"") -> bytes:
        return sig_structure(
            self.context, self.protected, None, external_aad, payload
        )

    def encode(self) -> bytes:
        items = [self.protected, self.unprotected, self.payload, self.signature]
        return _encode(items, SIGN1_TAG if self.tagged else None)


@dataclass
class CoseSignature:
    protected: bytes
    unprotected: dict[Any, Any]
    signature: bytes


@dataclass
class CoseSign:
    protected: bytes
    unprotected: dict[Any, Any]
    payload: bytes | None
    signatures: list[CoseSignature]
    tagged: bool = True

    context = "Signature"

    def to_be_signed(
        self, signer_protected: bytes, payload: bytes, external_aad: bytes = b""
    ) -> bytes:
        return sig_structure(
            self.context,
            self.protected,
            signer_protected,
            external_aad,
            payload,
        )

    def encode(self) -> bytes:
        signatures = [
            [s.protected, s.unprotected, s.signature] for s in self.signatures
        ]
        items = [self.protected, self.unprotected, self.payload, signatures]
        return _encode(items, SIGN_TAG if self.tagged else None)


def _encode(items: list, tag: int | None) -> bytes:
    return cbor.dumps(items if tag is None else cbor2.CBORTag(tag, items))


def decode(data: bytes) -> CoseSign1 | CoseSign:
    """A COSE_Sign1 or COSE_Sign, tagged or not. An untagged array is a
    COSE_Sign1 when its last element is the signature byte string."""
    item = cbor.loads(data)
    tag = None
    if isinstance(item, cbor2.CBORTag):
        tag, item = item.tag, item.value
        require(
            tag in (SIGN1_TAG, SIGN_TAG),
            f"CBOR tag {tag} is not a COSE signature",
        )
    parts = array(item, "COSE signature", at_least=4)
    require(len(parts) == 4, "A COSE signature is an array of four elements")
    protected = byte_string(parts[0], "protected header")
    unprotected = mapping(parts[1], "unprotected header")
    payload = parts[2]
    require(
        payload is None or isinstance(payload, bytes),
        "payload must be a byte string or nil",
    )
    last = parts[3]
    if tag == SIGN1_TAG or (tag is None and isinstance(last, bytes)):
        signature = byte_string(last, "signature")
        return CoseSign1(
            protected, unprotected, payload, signature, tagged=tag is not None
        )
    signatures = [_decode_signature(s) for s in array(last, "signatures")]
    return CoseSign(
        protected, unprotected, payload, signatures, tagged=tag is not None
    )


def _decode_signature(item: Any) -> CoseSignature:
    parts = array(item, "COSE_Signature", at_least=3)
    require(len(parts) == 3, "A COSE_Signature is an array of three elements")
    return CoseSignature(
        byte_string(parts[0], "protected header"),
        mapping(parts[1], "unprotected header"),
        byte_string(parts[2], "signature"),
    )
