"""COSE algorithm identifiers (IANA COSE Algorithms) bound to the
cryptography package: signing, verification and digests."""

from __future__ import annotations

import hmac
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import (
    ec,
    ed448,
    ed25519,
    padding,
    rsa,
)
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)

from cb_ades.errors import SignatureError

ES256 = -7
ES384 = -35
ES512 = -36
ESP256 = -9
ESP384 = -51
ESP512 = -52
EDDSA = -8
ED25519 = -19
ED448 = -53
PS256 = -37
PS384 = -38
PS512 = -39
RS256 = -257
RS384 = -258
RS512 = -259

SHA1 = -14
SHA256 = -16
SHA512_256 = -17
SHA384 = -43
SHA512 = -44

_DIGESTS: dict[int, type[hashes.HashAlgorithm]] = {
    SHA1: hashes.SHA1,
    SHA256: hashes.SHA256,
    SHA512_256: hashes.SHA512_256,
    SHA384: hashes.SHA384,
    SHA512: hashes.SHA512,
}
_DIGEST_NAMES = {
    "sha1": SHA1,
    "sha256": SHA256,
    "sha384": SHA384,
    "sha512": SHA512,
    "sha512_256": SHA512_256,
}
# ECDSA: curve, digest, bytes per coordinate in the signature (R || S).
_ECDSA: dict[int, tuple[type[ec.EllipticCurve], type, int]] = {
    ES256: (ec.SECP256R1, hashes.SHA256, 32),
    ES384: (ec.SECP384R1, hashes.SHA384, 48),
    ES512: (ec.SECP521R1, hashes.SHA512, 66),
    ESP256: (ec.SECP256R1, hashes.SHA256, 32),
    ESP384: (ec.SECP384R1, hashes.SHA384, 48),
    ESP512: (ec.SECP521R1, hashes.SHA512, 66),
}
_RSA_PSS = {PS256: hashes.SHA256, PS384: hashes.SHA384, PS512: hashes.SHA512}
_RSA_PKCS1 = {RS256: hashes.SHA256, RS384: hashes.SHA384, RS512: hashes.SHA512}
_EDDSA = (EDDSA, ED25519, ED448)

NAMES = {
    ES256: "ES256",
    ES384: "ES384",
    ES512: "ES512",
    ESP256: "ESP256",
    ESP384: "ESP384",
    ESP512: "ESP512",
    EDDSA: "EdDSA",
    ED25519: "Ed25519",
    ED448: "Ed448",
    PS256: "PS256",
    PS384: "PS384",
    PS512: "PS512",
    RS256: "RS256",
    RS384: "RS384",
    RS512: "RS512",
    SHA1: "SHA-1",
    SHA256: "SHA-256",
    SHA512_256: "SHA-512/256",
    SHA384: "SHA-384",
    SHA512: "SHA-512",
}


def digest_algorithm(alg: int | str) -> hashes.HashAlgorithm:
    """The digest algorithm of a COSE identifier, or of a name as used in
    RFC 3161 tokens (``sha256``)."""
    if isinstance(alg, str):
        alg = _DIGEST_NAMES.get(alg.lower().replace("-", ""), alg)
    if alg not in _DIGESTS:
        raise SignatureError(f"Unsupported digest algorithm {alg!r}")
    return _DIGESTS[alg]()


def digest(alg: int | str, data: bytes) -> bytes:
    hasher = hashes.Hash(digest_algorithm(alg))
    hasher.update(data)
    return hasher.finalize()


def digest_matches(alg: int | str, data: bytes, expected: bytes) -> bool:
    return hmac.compare_digest(digest(alg, data), expected)


def default_algorithm(key: Any) -> int:
    """The signature algorithm that fits a private or public key."""
    if isinstance(key, (ec.EllipticCurvePrivateKey, ec.EllipticCurvePublicKey)):
        for alg in (ES256, ES384, ES512):
            if isinstance(key.curve, _ECDSA[alg][0]):
                return alg
        raise SignatureError(f"No COSE algorithm for curve {key.curve.name}")
    if isinstance(key, (ed25519.Ed25519PrivateKey, ed25519.Ed25519PublicKey)):
        return EDDSA
    if isinstance(key, (ed448.Ed448PrivateKey, ed448.Ed448PublicKey)):
        return EDDSA
    if isinstance(key, (rsa.RSAPrivateKey, rsa.RSAPublicKey)):
        return PS256
    raise SignatureError(f"Unsupported key type {type(key).__name__}")


def sign(alg: int, private_key: Any, data: bytes) -> bytes:
    """The COSE signature of ``data`` (for ECDSA: R || S)."""
    try:
        if alg in _ECDSA:
            curve, digest_cls, size = _ECDSA[alg]
            _check_curve(private_key, curve, alg)
            der = private_key.sign(data, ec.ECDSA(digest_cls()))
            r, s = decode_dss_signature(der)
            return r.to_bytes(size, "big") + s.to_bytes(size, "big")
        if alg in _EDDSA:
            return private_key.sign(data)
        if alg in _RSA_PSS:
            digest_cls = _RSA_PSS[alg]()
            return private_key.sign(data, _pss(digest_cls), digest_cls)
        if alg in _RSA_PKCS1:
            return private_key.sign(data, padding.PKCS1v15(), _RSA_PKCS1[alg]())
    except (AttributeError, TypeError, ValueError) as error:
        raise SignatureError(f"Cannot sign with {NAMES.get(alg, alg)}: {error}")
    raise SignatureError(f"Unsupported signature algorithm {alg}")


def verify(alg: int, public_key: Any, data: bytes, signature: bytes) -> None:
    """Raises ``SignatureError`` when ``signature`` is not the signature of
    ``data`` by the key."""
    try:
        if alg in _ECDSA:
            curve, digest_cls, size = _ECDSA[alg]
            _check_curve(public_key, curve, alg)
            if len(signature) != 2 * size:
                raise SignatureError("The ECDSA signature has the wrong length")
            r = int.from_bytes(signature[:size], "big")
            s = int.from_bytes(signature[size:], "big")
            der = encode_dss_signature(r, s)
            public_key.verify(der, data, ec.ECDSA(digest_cls()))
        elif alg in _EDDSA:
            public_key.verify(signature, data)
        elif alg in _RSA_PSS:
            digest_cls = _RSA_PSS[alg]()
            public_key.verify(signature, data, _pss(digest_cls), digest_cls)
        elif alg in _RSA_PKCS1:
            public_key.verify(
                signature, data, padding.PKCS1v15(), _RSA_PKCS1[alg]()
            )
        else:
            raise SignatureError(f"Unsupported signature algorithm {alg}")
    except InvalidSignature:
        raise SignatureError("The signature value does not verify")
    except (AttributeError, TypeError, ValueError) as error:
        raise SignatureError(
            f"Cannot verify with {NAMES.get(alg, alg)}: {error}"
        )


def _pss(digest_cls: hashes.HashAlgorithm) -> padding.PSS:
    return padding.PSS(
        mgf=padding.MGF1(digest_cls), salt_length=digest_cls.digest_size
    )


def _check_curve(key: Any, curve: type[ec.EllipticCurve], alg: int) -> None:
    if not isinstance(getattr(key, "curve", None), curve):
        raise SignatureError(
            f"{NAMES[alg]} needs a {curve.name} key, not {type(key).__name__}"
        )
