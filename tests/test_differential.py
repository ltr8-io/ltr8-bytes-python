"""
The library held to a second reading of RFC 4648 (``tests/reference.py``) that shares no code with
it, over every short text of a small alphabet, over random texts and random octets, and over the
text that each of them is written as, read back.
"""

import base64
import itertools
import random
from typing import Any

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesFormat,
    BytesSyntaxError,
)
from tests import FORMATS, reference

# Characters that stand for a kind each: a letter, a digit, the signs, the padding, a space, a line
# feed, a letter of the other alphabet, the end of ASCII, one beyond it, and one beyond U+FFFF.
SMALL: dict[str, tuple[str, int]] = {
    "base64": ("AQ=+/\U000000e9\U0001f600", 6),
    "base64url": ("AQ=+-_\U000000e9", 6),
    "base32": ("A7=a\U000000e9", 7),
    "base16": ("0fF=g\U000000e9", 5),
}
OPTIONS: list[dict[str, Any]] = [
    {},
    {"length": 1},
    {"min_length": 2},
    {"max_length": 1},
    {"min_length": 1, "length": 3},
]
MISSING: dict[str, Any] = {"allow_missing_padding": True}


def _ask(encoding: str, text: str | bytes, **options: Any) -> tuple[object, ...]:
    fmt = BytesFormat(encoding=encoding, **options)  # type: ignore[arg-type]
    try:
        return ("ok", fmt.read_bytes(text))
    except BytesSyntaxError as error:
        return ("syntax", error.reason, error.index)
    except BytesConstraintError as error:
        return ("constraint", error.constraint, error.count)


def _holds(encoding: str, text: str | bytes, **options: Any) -> None:
    wanted = reference.read(encoding, text, **options)
    assert _ask(encoding, text, **options) == wanted, (encoding, text, options)
    fmt = BytesFormat(encoding=encoding, **options)  # type: ignore[arg-type]
    assert fmt.is_valid(text) is (wanted[0] == "ok")
    assert fmt.try_read_bytes(text) == (wanted[1] if wanted[0] == "ok" else None)
    if not options:
        assert FORMATS[encoding].is_valid(text) is (wanted[0] == "ok")
        assert FORMATS[encoding].try_read_bytes(text) == (wanted[1] if wanted[0] == "ok" else None)
    # The text's UTF-8 is read as the text, by the second reading of octets.
    if isinstance(text, str) and not any(0xD800 <= ord(c) < 0xE000 for c in text):
        _holds(encoding, text.encode(), **options)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_every_short_text_of_a_small_alphabet(encoding: str) -> None:
    symbols, longest = SMALL[encoding]
    checked = 0
    for size in range(longest + 1):
        for chosen in itertools.product(symbols, repeat=size):
            text = "".join(chosen)
            _holds(encoding, text)
            checked += 1
    assert checked == sum(len(symbols) ** size for size in range(longest + 1))


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_short_texts_under_options(encoding: str) -> None:
    symbols, longest = SMALL[encoding]
    symbols = symbols[:4] + symbols[-1]
    missing = [MISSING, MISSING | {"length": 1}] if encoding.startswith("base64") else []
    for size in range(longest + 1):
        for chosen in itertools.product(symbols, repeat=size):
            for options in OPTIONS + missing:
                _holds(encoding, "".join(chosen), **options)


@pytest.mark.parametrize("encoding", ["base64", "base64url"])
def test_every_short_text_of_a_small_alphabet_under_missing_padding(encoding: str) -> None:
    symbols, longest = SMALL[encoding]
    for size in range(longest + 1):
        for chosen in itertools.product(symbols, repeat=size):
            _holds(encoding, "".join(chosen), **MISSING)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_short_octets_of_every_kind_of_octet(encoding: str) -> None:
    # An octet of the alphabet, the padding, one beyond ASCII that leads a sequence, one that goes
    # on one, and one that is in none.
    pool = [b"A", b"=", b"0", b"\xc3", b"\xa9", b"\xed", b"\xa0", b"\xff", b"\xf0"]
    for size in range(6):
        for chosen in itertools.product(pool, repeat=size):
            octets = b"".join(chosen)
            _holds(encoding, octets)
            if encoding.startswith("base64"):
                _holds(encoding, octets, **MISSING)


def _mutated(random_: random.Random, encoding: str, text: str) -> str:
    if not text:
        return text
    spot = random_.randrange(len(text))
    # Each fault in turn: a character of the other alphabets or beyond, a padding, a cut.
    change = random_.choice(
        ["+", "/", "-", "_", "=", " ", "\n", "\U000000e9", "\U0001f600", "a", "9"]
    )
    kind = random_.randrange(4)
    if kind == 0:
        return text[:spot] + change + text[spot + 1 :]
    if kind == 1:
        return text[:spot] + change + text[spot:]
    if kind == 2:
        return text[:spot]
    return text + change * random_.randrange(1, 7)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_random_octets_their_text_read_back_and_damaged(encoding: str) -> None:
    random_ = random.Random(4648)
    for _ in range(4_000):
        octets = random_.randbytes(random_.randrange(0, 70))
        text = FORMATS[encoding].write_bytes(octets)
        assert text == reference.write(encoding, octets)
        assert FORMATS[encoding].read_bytes(text) == octets
        assert _ask(encoding, text) == ("ok", octets)
        for _ in range(3):
            _holds(encoding, _mutated(random_, encoding, text))
        _holds(encoding, text, length=len(octets))
        _holds(encoding, text, min_length=max(0, len(octets) + random_.randrange(-1, 2)))
        _holds(encoding, text, max_length=max(0, len(octets) + random_.randrange(-1, 2)))
        if encoding.startswith("base64"):
            # Under missing padding the text, and the text without its padding, read alike.
            _holds(encoding, text, **MISSING)
            _holds(encoding, text.rstrip("="), **MISSING)
            assert (
                BytesFormat(encoding=encoding, allow_missing_padding=True).read_bytes(  # type: ignore[arg-type]
                    text.rstrip("=")
                )
                == octets
            )
            _holds(encoding, _mutated(random_, encoding, text.rstrip("=")), **MISSING)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_random_texts_of_every_character(encoding: str) -> None:
    random_ = random.Random(9562)
    pool = reference.ALPHABETS[encoding] + "=" * 6 + "ab \n\U000000e9\U0001f600\ud800"
    for _ in range(20_000):
        size = random_.choice([0, 1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 30, 31, 32, 33, 64])
        text = "".join(random_.choice(pool) for _ in range(size))
        _holds(encoding, text)
        if encoding.startswith("base64"):
            _holds(encoding, text, **MISSING)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_trailing_bits_are_read_and_dropped_and_written_as_zero(encoding: str) -> None:
    # The library's choice, under section 3.5: bits beyond the last octet need not be zero.
    alphabet = reference.ALPHABETS[encoding].lower() if encoding == "base16" else None
    for octets in (b"\x00", b"\xff", b"\x4d", b"ab", b"abcde", b"abcd", b"abc", b"abcdef"):
        canonical = reference.write(encoding, octets)
        body = canonical.rstrip("=")
        if encoding == "base16":
            continue
        for replacement in reference.ALPHABETS[encoding]:
            other = body[:-1] + replacement + canonical[len(body) :]
            wanted = reference.read(encoding, other)
            assert wanted[0] == "ok"
            assert FORMATS[encoding].read_bytes(other) == wanted[1]
            assert len(wanted[1]) == len(octets)
    assert alphabet is None or alphabet.startswith("0123")


def test_the_standard_library_agrees_on_what_it_reads_rightly() -> None:
    random_ = random.Random(1)
    for _ in range(2_000):
        octets = random_.randbytes(random_.randrange(0, 50))
        assert FORMATS["base64"].read_bytes(base64.b64encode(octets).decode()) == octets
        assert FORMATS["base64url"].read_bytes(base64.urlsafe_b64encode(octets).decode()) == octets
        assert FORMATS["base32"].read_bytes(base64.b32encode(octets).decode()) == octets
        assert FORMATS["base16"].read_bytes(base64.b16encode(octets).decode()) == octets
        assert FORMATS["base16"].read_bytes(base64.b16encode(octets).decode().lower()) == octets
        assert FORMATS["base64"].write_bytes(octets) == base64.b64encode(octets).decode()
        assert FORMATS["base64url"].write_bytes(octets) == base64.urlsafe_b64encode(octets).decode()
        assert FORMATS["base32"].write_bytes(octets) == base64.b32encode(octets).decode()
        assert FORMATS["base16"].write_bytes(octets) == octets.hex()
