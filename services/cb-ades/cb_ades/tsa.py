"""An RFC 3161 time-stamping client over HTTP, for the time-stamps of a
CB-AdES signature: data in, DER-encoded token out."""

from __future__ import annotations

import base64
import secrets
import urllib.request
from typing import Callable

from asn1crypto import algos, cms, tsp

from cb_ades import algorithms
from cb_ades.errors import TimestampError

TimeStampingAuthority = Callable[[bytes], bytes]


def http_timestamper(
    url: str,
    digest: str = "sha256",
    auth: tuple[str, str] | None = None,
    timeout: float = 30,
) -> TimeStampingAuthority:
    """A time-stamping authority at ``url``: the function digests the data
    it gets, posts a TimeStampReq with a nonce and the certificate request
    flag, and gives the DER-encoded TimeStampToken of the response.
    ``auth`` is a user name and password for HTTP basic authentication."""

    def timestamp(data: bytes) -> bytes:
        nonce = secrets.randbits(64)
        request = tsp.TimeStampReq(
            {
                "version": 1,
                "message_imprint": tsp.MessageImprint(
                    {
                        "hash_algorithm": algos.DigestAlgorithm(
                            {"algorithm": digest}
                        ),
                        "hashed_message": algorithms.digest(digest, data),
                    }
                ),
                "nonce": nonce,
                "cert_req": True,
            }
        )
        headers = {"Content-Type": "application/timestamp-query"}
        if auth is not None:
            credentials = base64.b64encode(":".join(auth).encode()).decode()
            headers["Authorization"] = f"Basic {credentials}"
        http_request = urllib.request.Request(url, request.dump(), headers)
        try:
            with urllib.request.urlopen(
                http_request, timeout=timeout
            ) as response:
                body = response.read()
        except OSError as error:
            raise TimestampError(
                f"The time-stamping authority at {url} did not answer: {error}"
            )
        return _token(body, nonce)

    return timestamp


def _token(body: bytes, nonce: int) -> bytes:
    try:
        response = tsp.TimeStampResp.load(body)
        status = response["status"]
        if status["status"].native not in ("granted", "granted_with_mods"):
            texts = "; ".join(status["status_string"].native or [])
            raise TimestampError(
                f"The time-stamping authority refused the request: {texts}"
            )
        token: cms.ContentInfo = response["time_stamp_token"]
        tst_info = token["content"]["encap_content_info"]["content"].parsed
        if tst_info["nonce"].native != nonce:
            raise TimestampError("The time-stamp token has the wrong nonce")
        return token.dump()
    except (ValueError, TypeError, KeyError) as error:
        raise TimestampError(f"Not a time-stamp response: {error}")
