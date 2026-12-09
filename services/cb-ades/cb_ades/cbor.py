"""CBOR helpers: deterministic encoding (RFC 9052 clause 9), URI tags and
the checks shared by the parsers."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

import cbor2

from cb_ades.errors import FormatError

URI_TAG = 32
DATE_TIME_TAG = 0


def dumps(value: Any) -> bytes:
    return cbor2.dumps(value, canonical=True)


def loads(data: bytes) -> Any:
    try:
        return thaw(cbor2.loads(data))
    except Exception as error:
        raise FormatError(f"Invalid CBOR: {error}") from error


def thaw(item: Any) -> Any:
    """Lists and dicts for the tuples and frozendicts that cbor2 gives
    inside a tagged item."""
    if isinstance(item, cbor2.CBORTag):
        return cbor2.CBORTag(item.tag, thaw(item.value))
    if isinstance(item, (list, tuple)):
        return [thaw(element) for element in item]
    if isinstance(item, Mapping):
        return {thaw(key): thaw(value) for key, value in item.items()}
    return item


def uri(value: str) -> cbor2.CBORTag:
    return cbor2.CBORTag(URI_TAG, value)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise FormatError(message)


def uri_value(item: Any, what: str) -> str:
    if isinstance(item, cbor2.CBORTag) and item.tag == URI_TAG:
        item = item.value
    require(isinstance(item, str), f"{what} must be a URI text string")
    return item


def text(item: Any, what: str) -> str:
    require(isinstance(item, str), f"{what} must be a text string")
    return item


def byte_string(item: Any, what: str) -> bytes:
    require(isinstance(item, bytes), f"{what} must be a byte string")
    return item


def array(item: Any, what: str, at_least: int = 1) -> list:
    require(isinstance(item, list), f"{what} must be an array")
    require(
        len(item) >= at_least,
        f"{what} must have at least {at_least} element(s)",
    )
    return item


def mapping(item: Any, what: str) -> dict:
    require(isinstance(item, dict), f"{what} must be a map")
    return item


def label(item: Any, what: str) -> int | str:
    require(
        isinstance(item, (int, str)) and not isinstance(item, bool),
        f"{what} must be an integer or a text string",
    )
    return item


def optional(value: Any, convert: Any) -> Any:
    return None if value is None else convert(value)


def compact(item: dict) -> dict:
    """The map without the members whose value is None."""
    return {key: value for key, value in item.items() if value is not None}


def date_time(value: datetime) -> cbor2.CBORTag:
    """A tag 0 date-time (RFC 3339, UTC, whole seconds)."""
    text = value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return cbor2.CBORTag(DATE_TIME_TAG, text)


def date_time_value(item: Any, what: str) -> datetime:
    """The date-time of a tag 0 item; cbor2 gives it decoded already."""
    if isinstance(item, cbor2.CBORTag) and item.tag == DATE_TIME_TAG:
        item = item.value
    if isinstance(item, str):
        try:
            item = datetime.fromisoformat(item.replace("Z", "+00:00"))
        except ValueError:
            raise FormatError(f"{what} must be an RFC 3339 date-time")
    require(isinstance(item, datetime), f"{what} must be a tag 0 date-time")
    if item.tzinfo is None:
        item = item.replace(tzinfo=timezone.utc)
    return item
