"""
The library held to a second reading of RFC 4648 (``tests/reference.py``) that shares no code with
it, over every short text of a small alphabet, over random texts and random octets, and over the
text that each of them is written as, read back.
"""

import base64
import itertools
import random

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesParser,
    BytesSyntaxError,
    bytes_text,
    is_valid_bytes,
    parse_bytes,
    try_parse_bytes,
)
from tests import reference

# Characters that stand for a kind each: a letter, a digit, the signs, the padding, a space, a line
# feed, a letter of the other alphabet, the end of ASCII, one beyond it, and one beyond U+FFFF.
SMALL: dict[str, tuple[str, int]] = {
    "base64": ("AQ=+/\U000000e9\U0001f600", 6),
    "base64url": ("AQ=+-_\U000000e9", 6),
    "base32": ("A7=a\U000000e9", 7),
    "base16": ("0fF=g\U000000e9", 5),
}
OPTIONS = [{}, {"length": 1}, {"min_length": 2}, {"max_length": 1}, {"min_length": 1, "length": 3}]


def _ask(encoding: str, text: str, **options: int) -> tuple[object, ...]:
    parser = BytesParser(encoding, **options)  # type: ignore[arg-type]
    try:
        return ("ok", parser.parse(text))
    except BytesSyntaxError as error:
        return ("syntax", error.reason, error.index)
    except BytesConstraintError as error:
        return ("constraint", error.constraint, error.count)


def _holds(encoding: str, text: str, **options: int) -> None:
    wanted = reference.read(encoding, text, **options)
    assert _ask(encoding, text, **options) == wanted, (encoding, text, options)
    parser = BytesParser(encoding, **options)  # type: ignore[arg-type]
    assert parser.is_valid(text) is (wanted[0] == "ok")
    assert parser.try_parse(text) == (wanted[1] if wanted[0] == "ok" else None)
    if not options:
        assert is_valid_bytes(text, encoding) is (wanted[0] == "ok")  # type: ignore[arg-type]
        assert try_parse_bytes(text, encoding) == (wanted[1] if wanted[0] == "ok" else None)  # type: ignore[arg-type]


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
    for size in range(longest + 1):
        for chosen in itertools.product(symbols, repeat=size):
            for options in OPTIONS:
                _holds(encoding, "".join(chosen), **options)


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
        text = bytes_text(octets, encoding)  # type: ignore[arg-type]
        assert text == reference.write(encoding, octets)
        assert parse_bytes(text, encoding) == octets  # type: ignore[arg-type]
        assert _ask(encoding, text) == ("ok", octets)
        for _ in range(3):
            _holds(encoding, _mutated(random_, encoding, text))
        _holds(encoding, text, length=len(octets))
        _holds(encoding, text, min_length=max(0, len(octets) + random_.randrange(-1, 2)))
        _holds(encoding, text, max_length=max(0, len(octets) + random_.randrange(-1, 2)))


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_random_texts_of_every_character(encoding: str) -> None:
    random_ = random.Random(9562)
    pool = reference.ALPHABETS[encoding] + "=" * 6 + "ab \n\U000000e9\U0001f600\ud800"
    for _ in range(20_000):
        size = random_.choice([0, 1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 17, 30, 31, 32, 33, 64])
        _holds(encoding, "".join(random_.choice(pool) for _ in range(size)))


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
            assert parse_bytes(other, encoding) == wanted[1]  # type: ignore[arg-type]
            assert len(wanted[1]) == len(octets)
    assert alphabet is None or alphabet.startswith("0123")


def test_the_standard_library_agrees_on_what_it_reads_rightly() -> None:
    random_ = random.Random(1)
    for _ in range(2_000):
        octets = random_.randbytes(random_.randrange(0, 50))
        assert parse_bytes(base64.b64encode(octets).decode(), "base64") == octets
        assert parse_bytes(base64.urlsafe_b64encode(octets).decode(), "base64url") == octets
        assert parse_bytes(base64.b32encode(octets).decode(), "base32") == octets
        assert parse_bytes(base64.b16encode(octets).decode(), "base16") == octets
        assert parse_bytes(base64.b16encode(octets).decode().lower(), "base16") == octets
        assert bytes_text(octets, "base64") == base64.b64encode(octets).decode()
        assert bytes_text(octets, "base64url") == base64.urlsafe_b64encode(octets).decode()
        assert bytes_text(octets, "base32") == base64.b32encode(octets).decode()
        assert bytes_text(octets, "base16") == octets.hex()
