"""The COSE layer: encoding, decoding and the Sig_structure, checked
against pycose."""

import cbor2
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pycose.keys import CoseKey
from pycose.messages import Sign1Message, SignMessage

from cb_ades import cbor, cose
from cb_ades.cose import CoseSign, CoseSign1, CoseSignature


def test_sign1_round_trip_tagged_and_untagged():
    message = CoseSign1(b"\xa1\x01\x26", {}, b"payload", b"sig")

    assert cbor2.loads(message.encode()).tag == 18
    assert cose.decode(message.encode()) == message

    message.tagged = False
    assert isinstance(cbor2.loads(message.encode()), list)
    assert cose.decode(message.encode()) == message


def test_sign_round_trip():
    message = CoseSign(
        b"", {}, None, [CoseSignature(b"\xa1\x01\x26", {}, b"sig")]
    )

    assert cbor2.loads(message.encode()).tag == 98
    assert cose.decode(message.encode()) == message


def test_sig_structure_is_the_one_of_rfc_9052():
    assert cose.sig_structure(
        "Signature1", b"\xa0", None, b"", b"hi"
    ) == cbor2.dumps(["Signature1", b"\xa0", b"", b"hi"])
    assert cose.sig_structure(
        "Signature", b"", b"\xa0", b"aad", b"hi"
    ) == cbor2.dumps(["Signature", b"", b"\xa0", b"aad", b"hi"])


def pycose_decode(cls, data: bytes):
    """pycose 1.1 cannot read the tuples that cbor2 6 gives for a tag."""
    return cls.from_cose_obj(cbor.thaw(cbor2.loads(data).value), True)


def pycose_key(identity) -> CoseKey:
    pem = identity.certificate.public_key().public_bytes(
        Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
    )
    return CoseKey.from_pem_public_key(pem.decode())


def test_pycose_verifies_a_signature_of_this_package(signer, alice):
    from cb_ades import sign

    signature = sign(b"payload", signer)

    message = pycose_decode(Sign1Message, signature.encode())
    message.key = pycose_key(alice)
    assert message.verify_signature()


def test_pycose_verifies_a_cose_sign_of_this_package(signer, alice):
    from cb_ades import sign

    signature = sign(b"payload", signer, multi_signer=True)

    message = pycose_decode(SignMessage, signature.encode())
    message.signers[0].key = pycose_key(alice)
    assert message.signers[0].verify_signature()
