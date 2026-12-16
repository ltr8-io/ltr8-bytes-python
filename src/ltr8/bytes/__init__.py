"""
Reads and writes the base encodings of RFC 4648: base64, base64url, base32 and base16.

The value is the standard library's ``bytes``, and the text a ``str``, which this library does not
wrap. ``parse_bytes`` reads a text strictly, and the standard library's decoders are not the way to
ask whether a text is of an encoding: ``base64.b64decode`` skips what it does not know and
``base64.urlsafe_b64decode`` takes the other alphabet's characters, ``bytes.fromhex`` skips spaces.
Here only the alphabet and the padding are read.

A refusal is a ``BytesParserError``, which is a ``ValueError``: a ``BytesSyntaxError`` with a reason
and an index, or a ``BytesConstraintError`` that names the option broken. Beside each read is one
whose name begins ``try_``, which answers None in place of a refusal, and ``is_valid_bytes``.

A text that holds more than 16 MiB of octets is refused, before it is read, unless a
``BytesParser`` is made with a larger ``max_length`` or an exact ``length``, to 128 MiB at most.
Writing is not limited. Of the five forms of RFC 4648, base32hex, section 7, is not read.
"""

from ._errors import (
    BytesConstraintError,
    BytesEncoding,
    BytesParserError,
    BytesSyntaxError,
    Constraint,
    Reason,
)
from ._parser import BytesParser, bytes_text, is_valid_bytes, parse_bytes, try_parse_bytes

BYTES_ENCODINGS: tuple[BytesEncoding, ...] = ("base64", "base64url", "base32", "base16")

__all__ = [
    "BYTES_ENCODINGS",
    "BytesConstraintError",
    "BytesEncoding",
    "BytesParser",
    "BytesParserError",
    "BytesSyntaxError",
    "Constraint",
    "Reason",
    "bytes_text",
    "is_valid_bytes",
    "parse_bytes",
    "try_parse_bytes",
]

# Shown, and pickled, by the name a caller imports it by.
for _public in (BytesConstraintError, BytesParserError, BytesParser, BytesSyntaxError):
    _public.__module__ = __name__
for _function in (bytes_text, is_valid_bytes, parse_bytes, try_parse_bytes):
    _function.__module__ = __name__
del _public, _function
