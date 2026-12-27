"""
A second reading of RFC 4648, as the hub's contract states it, that shares no code with the
library: it walks a text one character at a time, in quanta, and counts bits by hand. It is slow,
and the tests hold the library to it. Octets are walked an octet at a time, each one character of
the walk, and their characters are counted as the host's decoder of UTF-8 counts what it replaces.
"""

from __future__ import annotations

from typing import Any

ALPHABETS = {
    "base64": "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/",
    "base64url": "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_",
    "base32": "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567",
    "base16": "0123456789ABCDEF",
}
BITS = {"base64": 6, "base64url": 6, "base32": 5, "base16": 4}
QUANTUM = {"base64": 4, "base64url": 4, "base32": 8, "base16": 2}
MAX_PADDING = {"base64": 2, "base64url": 2, "base32": 6, "base16": 0}
DEFAULT_MAX = 16 * 1024 * 1024
UPPER_BOUND = 8 * DEFAULT_MAX


def value_of(encoding: str, character: str) -> int | None:
    """The six, five or four bits a character stands for, or None where it is no character of it."""
    if encoding == "base16":
        digits = "0123456789abcdef0123456789ABCDEF"
        place = digits.find(character) if len(character) == 1 else -1
        return None if place < 0 else place % 16
    place = ALPHABETS[encoding].find(character) if len(character) == 1 else -1
    return None if place < 0 else place


def code_points(text: str | bytes) -> int:
    # A character at a time, a lone surrogate one and each of two in a row one. Of octets, what
    # the host's decoder makes of them, which replaces each maximal subpart by one U+FFFD.
    if isinstance(text, bytes):
        return sum(1 for _ in text.decode("utf-8", "replace"))
    return sum(1 for _ in text)


def count_of(encoding: str, text: str | bytes) -> int:
    walked = _walked(text)
    padding = 0
    while padding < MAX_PADDING[encoding] and padding < len(walked):
        if walked[len(walked) - 1 - padding] != "=":
            break
        padding += 1
    return (code_points(text) - padding) * BITS[encoding] // 8


def _walked(text: str | bytes) -> str:
    """What is walked: the text, or a character for each octet, by its number."""
    return text if isinstance(text, str) else "".join(chr(octet) for octet in text)


def read(  # noqa: PLR0911, PLR0912, PLR0913, PLR0917 -- an answer for each rule, and each option
    encoding: str,
    given: str | bytes,
    length: int | None = None,
    min_length: int | None = None,
    max_length: int | None = None,
    allow_missing_padding: bool = False,
) -> tuple[Any, ...]:
    """``("ok", octets)``, ``("syntax", reason, index)`` or ``("constraint", option, count)``."""
    count = count_of(encoding, given)
    if min_length is not None and count < min_length:
        return ("constraint", "MIN_LENGTH", count)
    if max_length is not None:
        ceiling = max_length
    else:
        ceiling = UPPER_BOUND if length is not None else DEFAULT_MAX
    if count > ceiling:
        return ("constraint", "MAX_LENGTH", count)
    if length is not None and count != length:
        return ("constraint", "LENGTH", count)
    text = _walked(given)
    size = code_points(given)
    if allow_missing_padding:
        if size % 4 == 1 and not text.endswith("="):
            return ("syntax", "LENGTH", None)
        fault = _missing(encoding, text)
        if fault is not None:
            return ("syntax", *fault)
        return ("ok", _octets(encoding, text))
    quantum = QUANTUM[encoding]
    if size % quantum:
        return ("syntax", "LENGTH", None)
    if encoding in ("base64", "base64url"):
        fault = _padded_quanta(encoding, text)
    elif encoding == "base32":
        fault = _base32(text)
    else:
        fault = _base16(text)
    if fault is not None:
        return ("syntax", *fault)
    return ("ok", _octets(encoding, text))


def _padded_quanta(encoding: str, text: str) -> tuple[str, int] | None:
    for first in range(0, len(text), 4):
        for place in range(4):
            index = first + place
            character = text[index]
            if character != "=":
                if value_of(encoding, character) is None:
                    return ("CHARACTER", index)
                continue
            if place < 2:
                return ("PADDING", index)
            if place == 2 and text[index + 1] != "=":
                return ("PADDING", index)
            # The padding ends the quantum, and the text.
            end = first + 4
            return ("TRAILING", end) if end < len(text) else None
    return None


def _missing(encoding: str, text: str) -> tuple[str, int] | None:
    """The first fault of a text whose last quantum may lack its padding, or None."""
    for index, character in enumerate(text):
        if character != "=":
            if value_of(encoding, character) is None:
                return ("CHARACTER", index)
            continue
        place = index % 4
        if place < 2:
            return ("PADDING", index)
        end = index + 1
        if place == 2 and end < len(text):
            if text[end] != "=":
                return ("PADDING", index)
            end += 1
        return ("TRAILING", end) if end < len(text) else None
    return None


def _base32(text: str) -> tuple[str, int] | None:
    run = 0
    while run < len(text) and text[len(text) - 1 - run] == "=":
        run += 1
    if run not in (0, 1, 3, 4, 6):
        return ("PADDING", len(text) - run)
    for index, character in enumerate(text[: len(text) - run]):
        if value_of("base32", character) is None:
            return ("CHARACTER", index)
    return None


def _base16(text: str) -> tuple[str, int] | None:
    for index, character in enumerate(text):
        if value_of("base16", character) is None:
            return ("CHARACTER", index)
    return None


def _octets(encoding: str, text: str) -> bytes:
    """The octets by a register of bits, the last character's spare bits dropped."""
    out = bytearray()
    register = 0
    held = 0
    for character in text.rstrip("="):
        value = value_of(encoding, character)
        assert value is not None
        register = (register << BITS[encoding]) | value
        held += BITS[encoding]
        if held >= 8:
            held -= 8
            out.append((register >> held) & 255)
            register &= (1 << held) - 1
    return bytes(out)


def write(encoding: str, octets: bytes) -> str:
    """The padded text of the octets, by a register of bits."""
    bits = BITS[encoding]
    alphabet = ALPHABETS[encoding]
    if encoding == "base16":
        alphabet = alphabet.lower()
    out = []
    register = 0
    held = 0
    for octet in octets:
        register = (register << 8) | octet
        held += 8
        while held >= bits:
            held -= bits
            out.append(alphabet[(register >> held) & ((1 << bits) - 1)])
            register &= (1 << held) - 1
    if held:
        out.append(alphabet[(register << (bits - held)) & ((1 << bits) - 1)])
    quantum = QUANTUM[encoding]
    while len(out) % quantum:
        out.append("=")
    return "".join(out)
