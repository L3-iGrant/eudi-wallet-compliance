class CbAdesError(Exception):
    """The base of the errors of this package."""


class FormatError(CbAdesError):
    """The CBOR structure does not follow ETSI TS 119 152-1."""


class ConformanceError(CbAdesError):
    """The signature breaks a requirement of a CB-AdES baseline level."""


class SignatureError(CbAdesError):
    """The COSE signature value does not verify, or cannot be computed."""


class TimestampError(CbAdesError):
    """A time-stamp token does not cover the components it should."""
