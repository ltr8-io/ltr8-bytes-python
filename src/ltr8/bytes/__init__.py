"""
Reads and writes the base encodings of RFC 4648: base64, base64url, base32 and base16.

The value is the standard library's ``bytes``, and the text a ``str``, which this library does not
wrap. A ``BytesFormat`` reads a text strictly, and writes octets to the text it reads back. The
standard library's decoders are not the way to ask whether a text is of an encoding:
``base64.b64decode`` skips what it does not know and ``base64.urlsafe_b64decode`` takes the other
alphabet's characters, ``bytes.fromhex`` skips spaces. Here only the alphabet and the padding are
read.

A read takes a ``str`` or octets of ASCII. A refusal of the library's is a ``BytesParserError``,
which is a ``ValueError``: a ``BytesSyntaxError`` with a reason and an index, or a
``BytesConstraintError`` that names the option broken. A format made with a refusal of the
caller's raises what it answers. Beside each read is one whose name begins ``try_``, which answers
None in place of a refusal, and ``is_valid``; beside each write one whose name begins
``is_writable_``.

A text that holds more than 16 MiB of octets is refused, before it is read, and so are more octets
to write, unless a ``BytesFormat`` is made with a larger ``max_length`` or an exact ``length``, to
128 MiB at most. Of the five forms of RFC 4648, base32hex, section 7, is not read.
"""

from ._errors import (
    BytesConstraintError,
    BytesEncoding,
    BytesParserError,
    BytesSyntaxError,
    Constraint,
    Octets,
    Reason,
)
from ._format import BytesFormat

BYTES_ENCODINGS: tuple[BytesEncoding, ...] = ("base64", "base64url", "base32", "base16")

__all__ = [
    "BYTES_ENCODINGS",
    "BytesConstraintError",
    "BytesEncoding",
    "BytesFormat",
    "BytesParserError",
    "BytesSyntaxError",
    "Constraint",
    "Octets",
    "Reason",
]

# Shown, and pickled, by the name a caller imports it by; a nested one is found by the package and
# its ``__qualname__``, ``BytesFormat.ReadRefusal``.
for _public in (
    BytesConstraintError,
    BytesFormat,
    BytesFormat.ReadRefusal,
    BytesFormat.WriteRefusal,
    BytesParserError,
    BytesSyntaxError,
):
    _public.__module__ = __name__
del _public
