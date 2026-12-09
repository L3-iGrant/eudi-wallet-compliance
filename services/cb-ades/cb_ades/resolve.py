"""Dereferencing the URI references of the sigD header parameter (clause
5.2.8.2.1)."""

from __future__ import annotations

import urllib.request
from urllib.parse import urljoin

from cb_ades.components import Resolver


def http_resolver(base: str | None = None, timeout: float = 10) -> Resolver:
    """A resolver over HTTP and HTTPS. A relative reference is resolved
    against ``base``. A status outside 2xx raises ``urllib.error.HTTPError``."""

    def resolve(reference: str) -> bytes:
        url = urljoin(base, reference) if base else reference
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.read()

    return resolve
