"""
The octets of a text that is of the form, and the text of octets. The standard library's decoders
judge an accepted text: ``binascii.a2b_base64(strict_mode=True)`` that of base64, with a guard
here for what Python 3.11 reads, and ``binascii.unhexlify`` that of base16. Base64url and base32
are checked here, and the decoders do the arithmetic. Where a decoder refuses, or a guard does,
``_forms.refusal`` says why, and it is the only judge of the reason and the index. The
differential tests hold the decoders to the standard on each Python.
"""

import base64
import binascii
from collections.abc import Callable
from typing import Final

from ._forms import Form, trailing_run

_ALPHABET_32: Final = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
# The alphabet of base32 as the digits of ``int(text, 32)``, which are 0-9 and a-v.
_TO_DIGITS: Final = bytes.maketrans(_ALPHABET_32, b"0123456789abcdefghijklmnopqrstuv")
_URL_TO_STANDARD: Final = bytes.maketrans(b"-_+/", b"+/!!")
_STANDARD_TO_URL: Final = bytes.maketrans(b"+/", b"-_")
# Characters of base32 read in one step: a multiple of 8, so that each step ends on a quantum.
_BLOCK: Final = 1 << 20
# Quanta of base32 written at once.
_WRITE_QUANTA: Final = 1 << 16


def decode(  # noqa: PLR0913, PLR0917 -- the range, the form, and what is known of it
    text: str, start: int, end: int, form: Form, ascii_only: bool, missing: bool
) -> bytes | None:
    """
    The octets of ``text[start:end]``, whose length the form reads, or None where it is no text of
    the form. ``ascii_only`` says that the range is ASCII, as ``_forms.is_ascii`` finds; a range
    that is not is no text of the form, and is not copied. Under ``missing``, the option
    ``allow_missing_padding``, a text short of whole quanta is read as the text that ``=`` added at
    its end makes, as RFC 9651 reads a Byte Sequence; a text of whole quanta is read as it is.
    """
    if not ascii_only:
        return None
    part = str.__getitem__(text, slice(start, end))
    short = -(end - start) % 4 if missing else 0
    return _DECODERS[form.name](part + "=" * short if short else part)


def _base16(part: str) -> bytes | None:
    try:
        return binascii.unhexlify(part)
    except binascii.Error:
        return None


def _base64(part: str) -> bytes | None:
    # Python 3.11 reads padding that follows a whole quantum, ``TWFu====``, which is no text.
    if part.endswith("==="):
        return None
    try:
        return binascii.a2b_base64(part, strict_mode=True)
    except binascii.Error:
        return None


def _base64url(part: str) -> bytes | None:
    # The padding is the run at the end and nothing else is ``=``: a block of its own that ended in
    # padding would otherwise be read, and the text go on.
    padding = trailing_run(part, 0, len(part), 3)
    if padding > 2 or part.count("=") != padding:
        return None
    blocks = []
    for block in range(0, len(part), _BLOCK):
        # ``+`` and ``/`` are no characters of base64url: they become one that no decoder reads.
        data = part[block : block + _BLOCK].encode("ascii").translate(_URL_TO_STANDARD)
        try:
            blocks.append(binascii.a2b_base64(data, strict_mode=True))
        except binascii.Error:
            return None
    return b"".join(blocks)


def _octets(digits: bytes) -> bytes:
    # A digit before the block, so that the number is never small. On Python 3.14 and 3.15 the
    # number of a long run of zero digits was seen to keep the memory made for its digits, and
    # those versions reuse a few freed small integers: a program that kept an ordinary ``int`` then
    # kept a block of that memory. ``tests/test_limits.py`` holds it.
    count = len(digits) * 5 // 8
    return int(b"1" + digits, 32).to_bytes(count + 1, "big")[1:]


def _base32(part: str) -> bytes | None:
    padding = trailing_run(part, 0, len(part), 7)
    if padding not in (0, 1, 3, 4, 6):
        return None
    body = len(part) - padding
    whole = body - body % 8
    blocks = []
    for block in range(0, body, _BLOCK):
        data = part[block : min(block + _BLOCK, body)].encode("ascii")
        # ``int`` reads signs, spaces and underscores, so nothing but the alphabet is let through,
        # and a ``=`` before the run at the end is none of it.
        if data.translate(None, _ALPHABET_32):
            return None
        digits = data.translate(_TO_DIGITS)
        if block + _BLOCK <= whole:
            blocks.append(_octets(digits))
            continue
        # The last block: its whole quanta, and the characters of the quantum that padding ends.
        full = len(digits) - len(digits) % 8
        if full:
            blocks.append(_octets(digits[:full]))
        tail = digits[full:]
        if tail:
            bits = len(tail) * 5
            octets = bits // 8
            # The bits of the last character beyond the last octet are dropped, whatever they are.
            blocks.append((int(tail, 32) >> (bits - octets * 8)).to_bytes(octets, "big"))
    return b"".join(blocks)


_DECODERS: Final[dict[str, Callable[[str], bytes | None]]] = {
    "base64": _base64,
    "base64url": _base64url,
    "base32": _base32,
    "base16": _base16,
}


def encode(view: memoryview, form: Form) -> str:
    """
    The text of the octets of a view of bytes in a row, padded: base32 in upper case and base16 in
    lower. The view is read as the buffer it is, so nothing of a caller's subclass is called.
    """
    if form.name == "base16":
        return view.hex()
    if form.name == "base32":
        # In blocks of whole quanta, which the standard library's writer holds a small object for
        # each quantum of: a block at a time, a text of any size holds the text once, and its join.
        step = 5 * _WRITE_QUANTA
        return "".join(
            base64.b32encode(view[block : block + step]).decode("ascii")
            for block in range(0, view.nbytes, step)
        )
    data = binascii.b2a_base64(view, newline=False)
    if form.name == "base64url":
        data = data.translate(_STANDARD_TO_URL)
    return data.decode("ascii")
