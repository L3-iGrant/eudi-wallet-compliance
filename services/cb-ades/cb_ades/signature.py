"""A CB-AdES signature: a COSE_Sign1, one signer of a COSE_Sign, or a
counter signature, read through the header parameters of ETSI TS 119
152-1, and augmented with unsigned elements."""

from __future__ import annotations

from typing import Any

from cryptography import x509

from cb_ades import cbor, labels, references, timestamps
from cb_ades.cbor import array, byte_string, mapping, require
from cb_ades.components import Resolver, SignedHeaders
from cb_ades.cose import (
    CoseSign,
    CoseSign1,
    CoseSignature,
    decode,
    sig_structure,
)
from cb_ades.errors import TimestampError
from cb_ades.references import References
from cb_ades.unsigned import (
    SignaturePolicyStore,
    UnsignedHeader,
    ValidationData,
)


class CbAdesSignature:
    def __init__(self, message: CoseSign1 | CoseSign, signer: int = 0):
        if isinstance(message, CoseSign):
            require(
                0 <= signer < len(message.signatures),
                f"The COSE_Sign has no signer {signer}",
            )
        self.message = message
        self.signer = signer
        self._headers: SignedHeaders | None = None

    @classmethod
    def decode(cls, data: bytes, signer: int = 0) -> CbAdesSignature:
        return cls(decode(data), signer)

    def encode(self) -> bytes:
        return self.message.encode()

    @property
    def is_sign1(self) -> bool:
        return isinstance(self.message, CoseSign1)

    @property
    def layer(self) -> CoseSign1 | CoseSignature:
        """The layer that carries the CB-AdES header parameters: the body of
        a COSE_Sign1, the signer of a COSE_Sign."""
        if isinstance(self.message, CoseSign):
            return self.message.signatures[self.signer]
        return self.message

    # The fields of the Sig_structure (RFC 9052 clause 4.4), which the
    # archive time-stamp covers as well (clause 5.3.5.3).

    @property
    def context(self) -> str:
        return self.message.context

    @property
    def body_protected(self) -> bytes:
        return self.message.protected

    @property
    def signer_protected(self) -> bytes | None:
        return (
            self.layer.protected if isinstance(self.message, CoseSign) else None
        )

    @property
    def other_fields(self) -> list[bytes] | None:
        return None

    @property
    def protected(self) -> bytes:
        return self.layer.protected

    @property
    def unprotected(self) -> dict:
        return self.layer.unprotected

    @property
    def headers(self) -> SignedHeaders:
        if self._headers is None:
            self._headers = SignedHeaders.decode(self.protected)
        return self._headers

    @property
    def payload(self) -> bytes | None:
        return self.message.payload

    @property
    def signature_value(self) -> bytes:
        return self.layer.signature

    def to_be_signed(self, payload: bytes, external_aad: bytes = b"") -> bytes:
        return sig_structure(
            self.context,
            self.body_protected,
            self.signer_protected,
            external_aad,
            payload,
            self.other_fields,
        )

    @property
    def unsigned_encoded(self) -> list[bytes]:
        """The elements of uHeaders as encoded, in their order."""
        elements = self.unprotected.get(labels.U_HEADERS)
        if elements is None:
            return []
        return [
            byte_string(e, "uHeaders element")
            for e in array(elements, "uHeaders")
        ]

    @property
    def unsigned(self) -> list[UnsignedHeader]:
        return [UnsignedHeader.decode(e) for e in self.unsigned_encoded]

    def unsigned_of(self, label: int | str) -> list[UnsignedHeader]:
        return [header for header in self.unsigned if header.label == label]

    def append_unsigned(self, header: UnsignedHeader) -> UnsignedHeader:
        """Adds an element at the end of uHeaders (clause 5.3.1)."""
        self.unprotected.setdefault(labels.U_HEADERS, []).append(header.encoded)
        return header

    @property
    def certificates(self) -> list[x509.Certificate]:
        """The certificates of x5chain, signed, else unsigned; the signing
        certificate first."""
        if self.headers.x5chain is not None:
            return self.headers.certificates
        for header in self.unsigned_of(labels.X5CHAIN):
            return [x509.load_der_x509_certificate(der) for der in header.value]
        return []

    @property
    def counter_signatures(self) -> list[CounterSignature]:
        """The counter signatures in uHeaders (clause 5.1.6), each a
        COSE_Countersignature of RFC 9338."""
        found = []
        for index, header in enumerate(self.unsigned):
            if header.label != labels.COUNTER_SIGNATURE:
                continue
            value = array(header.value, "COSE_Countersignature")
            if isinstance(value[0], bytes):
                found.append(
                    CounterSignature(self, _cose_signature(value), index)
                )
            else:
                for position, item in enumerate(value):
                    found.append(
                        CounterSignature(
                            self, _cose_signature(item), index, position
                        )
                    )
        return found

    def signed_payload(
        self,
        detached_payload: bytes | None = None,
        resolve: Resolver | None = None,
    ) -> bytes:
        """The bytes that the COSE payload contributes to the signature:
        the attached payload, the detached payload, or what the sigD header
        parameter says (clause 5.2.8)."""
        if self.payload is not None:
            return self.payload
        detached = self.headers.detached
        if detached is None:
            if detached_payload is None:
                raise ValueError(
                    "The payload is detached: pass detached_payload"
                )
            return detached_payload
        if detached.by_hash:
            return b""
        return detached.resolve(resolve)

    def timestamped_payload(
        self,
        detached_payload: bytes | None = None,
        resolve: Resolver | None = None,
    ) -> bytes:
        """The COSE payload as the time-stamps see it: the attached or
        detached payload, or the data objects that sigD references,
        concatenated, whatever the mechanism (clause 5.2.8.2.3)."""
        detached = self.headers.detached
        if detached is not None:
            return detached.resolve(resolve)
        if self.payload is not None:
            return self.payload
        if detached_payload is None:
            raise ValueError("The payload is detached: pass detached_payload")
        return detached_payload

    def payload_timestamp_input(
        self,
        detached_payload: bytes | None = None,
        resolve: Resolver | None = None,
    ) -> bytes:
        """What the adoTst time-stamps cover (clause 5.2.6)."""
        payload = self.payload if self.payload is not None else detached_payload
        return timestamps.payload_timestamp_input(
            payload, self.headers.detached, resolve
        )

    def signature_timestamp_input(self) -> bytes:
        """What a sigTst time-stamp covers (clause 5.3.3)."""
        return self.signature_value

    def archive_timestamp_input(
        self,
        detached_payload: bytes | None = None,
        external_aad: bytes = b"",
        resolve: Resolver | None = None,
        before: int | None = None,
    ) -> bytes:
        """What an arcTst time-stamp covers (clause 5.3.5.3): everything in
        the signature, including the elements of uHeaders so far."""
        payload = self.timestamped_payload(detached_payload, resolve)
        return timestamps.archive_timestamp_input(
            self, payload, external_aad, before
        )

    def references_timestamp_input(
        self, with_signature_value: bool = True
    ) -> bytes:
        """What a sigRTst (with the signature value) or an rfsTst time-stamp
        covers (annex A.1.2)."""
        return references.references_timestamp_input(self, with_signature_value)

    def add_signature_timestamp(self, token: bytes) -> UnsignedHeader:
        """Adds a sigTst with one RFC 3161 token over the signature value:
        the signature reaches level B-T."""
        if not timestamps.Rfc3161Token.parse(token).covers(
            self.signature_value
        ):
            raise TimestampError(
                "The time-stamp token does not cover the signature value"
            )
        return self.append_unsigned(UnsignedHeader.signature_timestamp(token))

    def add_archive_timestamp(
        self,
        *tokens: bytes,
        detached_payload: bytes | None = None,
        external_aad: bytes = b"",
        resolve: Resolver | None = None,
    ) -> UnsignedHeader:
        """Adds an arcTst with RFC 3161 tokens over the whole signature
        (clause 5.3.5.2): the signature reaches level B-LTA. The validation
        data the signature needs must be added before."""
        covered = self.archive_timestamp_input(
            detached_payload, external_aad, resolve
        )
        _check_tokens(tokens, covered, "the archive time-stamp input")
        return self.append_unsigned(UnsignedHeader.archive_timestamp(*tokens))

    def add_validation_data(self, data: ValidationData) -> UnsignedHeader:
        return self.append_unsigned(UnsignedHeader.validation_data(data))

    def add_policy_store(self, store: SignaturePolicyStore) -> UnsignedHeader:
        return self.append_unsigned(UnsignedHeader.policy_store(store))

    def add_references(self, refs: References) -> UnsignedHeader:
        return self.append_unsigned(UnsignedHeader.references(refs))

    def add_references_timestamp(
        self, *tokens: bytes, with_signature_value: bool = True
    ) -> UnsignedHeader:
        """Adds a sigRTst, or an rfsTst without the signature value, over
        the sigTst and refs elements (annex A.1.2)."""
        if not self.unsigned_of(labels.REFS):
            raise ValueError(
                "A time-stamp on references needs the refs element"
            )
        covered = self.references_timestamp_input(with_signature_value)
        _check_tokens(tokens, covered, "the references")
        if with_signature_value:
            return self.append_unsigned(
                UnsignedHeader.signature_and_references_timestamp(*tokens)
            )
        return self.append_unsigned(
            UnsignedHeader.references_timestamp(*tokens)
        )


class CounterSignature(CbAdesSignature):
    """A counter signature (clause 5.1.6, RFC 9338) of ``target``: a
    COSE_Countersignature, which is a COSE_Signature, in its uHeaders. It
    signs the Countersign_structure, with the signature value of a
    COSE_Sign1 target in other_fields."""

    def __init__(
        self,
        target: CbAdesSignature,
        layer: CoseSignature,
        element: int | None = None,
        position: int | None = None,
    ):
        self.target = target
        self._layer = layer
        self.element = element
        self.position = position
        self._headers = None

    @property
    def message(self) -> CoseSign1 | CoseSign:
        return self.target.message

    @property
    def is_sign1(self) -> bool:
        return False

    @property
    def layer(self) -> CoseSignature:
        return self._layer

    @property
    def context(self) -> str:
        return (
            "CounterSignatureV2"
            if self.other_fields is not None
            else "CounterSignature"
        )

    @property
    def body_protected(self) -> bytes:
        return self.target.protected

    @property
    def signer_protected(self) -> bytes:
        return self.layer.protected

    @property
    def other_fields(self) -> list[bytes] | None:
        return [self.target.signature_value] if self.target.is_sign1 else None

    @property
    def payload(self) -> bytes | None:
        return self.target.payload

    def signed_payload(
        self,
        detached_payload: bytes | None = None,
        resolve: Resolver | None = None,
    ) -> bytes:
        """The payload field of the Countersign_structure: the second bstr
        field of the target (RFC 9338 clause 3.3). That is the payload of a
        COSE_Sign1, and the signature value of a COSE_Signature or of a
        counter signature, which have only two bstr fields."""
        if not self.target.is_sign1:
            return self.target.signature_value
        return self.target.signed_payload(detached_payload, resolve)

    def timestamped_payload(
        self,
        detached_payload: bytes | None = None,
        resolve: Resolver | None = None,
    ) -> bytes:
        if not self.target.is_sign1:
            return self.target.signature_value
        return self.target.timestamped_payload(detached_payload, resolve)

    def to_cbor(self) -> list:
        return [self.protected, self.unprotected, self.signature_value]

    def encode(self) -> bytes:
        return cbor.dumps(self.to_cbor())

    def attach(self) -> None:
        """Places the counter signature in the uHeaders of its target."""
        self.element = len(self.target.unsigned_encoded)
        self.target.append_unsigned(
            UnsignedHeader.of(labels.COUNTER_SIGNATURE, self.to_cbor())
        )

    def append_unsigned(self, header: UnsignedHeader) -> UnsignedHeader:
        super().append_unsigned(header)
        if self.element is not None:
            self._store()
        return header

    def _store(self) -> None:
        elements = self.target.unprotected[labels.U_HEADERS]
        value = self.to_cbor()
        if self.position is not None:
            value = list(UnsignedHeader.decode(elements[self.element]).value)
            value[self.position] = self.to_cbor()
        elements[self.element] = UnsignedHeader.of(
            labels.COUNTER_SIGNATURE, value
        ).encoded


def _cose_signature(item: Any) -> CoseSignature:
    parts = array(item, "COSE_Countersignature", at_least=3)
    require(
        len(parts) == 3, "A COSE_Countersignature is an array of three elements"
    )
    return CoseSignature(
        byte_string(parts[0], "protected header"),
        mapping(parts[1], "unprotected header"),
        byte_string(parts[2], "signature"),
    )


def _check_tokens(tokens: tuple[bytes, ...], covered: bytes, what: str) -> None:
    for token in tokens:
        if not timestamps.Rfc3161Token.parse(token).covers(covered):
            raise TimestampError(f"The time-stamp token does not cover {what}")
