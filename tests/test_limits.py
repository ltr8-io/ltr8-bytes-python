"""
The greatest lengths the options admit, and one octet more, and what a refused text of any size
costs. No test here reads a clock: a rule that a read looks no further is held by what it looks at.
"""

import contextlib
import gc
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesError,
    BytesParser,
    BytesSyntaxError,
    bytes_text,
    is_valid_bytes,
    parse_bytes,
    try_parse_bytes,
)

MIB = 1024 * 1024
# The characters of a text beyond ASCII that are counted at once, as the README says.
_BLOCK = 65_536
DEFAULT = 16 * MIB
UPPER = 128 * MIB

# The text of ``count`` zero octets, as RFC 4648 writes it: whole quanta of the letter for zero, and
# the quantum that ends it.
TAILS = {
    "base64": (3, ["", "AA==", "AAA="], 4, "A"),
    "base64url": (3, ["", "AA==", "AAA="], 4, "A"),
    "base32": (5, ["", "AA======", "AAAA====", "AAAAA===", "AAAAAAA="], 8, "A"),
    "base16": (1, [""], 2, "0"),
}


def zeros_text(encoding: str, count: int) -> str:
    """The text of ``count`` zero octets, made without the library."""
    octets, tails, characters, zero = TAILS[encoding]
    whole, rest = divmod(count, octets)
    return zero * (whole * characters) + tails[rest]


def test_zeros_text_is_the_standards_text_of_zeros() -> None:
    assert zeros_text("base64", 1) == "AA=="
    assert zeros_text("base64", 4) == "AAAAAA=="
    assert zeros_text("base32", 4) == "AAAAAAA="
    assert zeros_text("base32", 6) == "AAAAAAAAAA======"
    assert zeros_text("base16", 3) == "000000"
    for encoding in BYTES_ENCODINGS:
        for count in range(30):
            assert parse_bytes(zeros_text(encoding, count), encoding) == bytes(count)


def _is_zeros(octets: bytes, count: int) -> bool:
    return len(octets) == count and octets.count(0) == count


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_default_admits_16_mib_and_refuses_one_octet_more(encoding: Any) -> None:
    text = zeros_text(encoding, DEFAULT)
    octets = parse_bytes(text, encoding)
    assert _is_zeros(octets, DEFAULT)
    assert BytesParser(encoding).parse(text) == octets
    assert is_valid_bytes(text, encoding)
    del octets
    text = zeros_text(encoding, DEFAULT + 1)
    with pytest.raises(BytesConstraintError) as caught:
        parse_bytes(text, encoding)
    assert (caught.value.constraint, caught.value.count) == ("MAX_LENGTH", DEFAULT + 1)
    assert try_parse_bytes(text, encoding) is None
    assert not is_valid_bytes(text, encoding)
    with pytest.raises(BytesConstraintError):
        BytesParser(encoding).parse(text)
    # Where a caller raises the limit, the same text is read.
    assert _is_zeros(BytesParser(encoding, max_length=DEFAULT + 1).parse(text), DEFAULT + 1)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_upper_bound_admits_128_mib_and_refuses_one_octet_more(encoding: Any) -> None:
    parser = BytesParser(encoding, max_length=UPPER)
    text = zeros_text(encoding, UPPER)
    octets = parser.parse(text)
    assert _is_zeros(octets, UPPER)
    del octets
    del text
    gc.collect()
    text = zeros_text(encoding, UPPER + 1)
    with pytest.raises(BytesConstraintError) as caught:
        parser.parse(text)
    assert (caught.value.constraint, caught.value.count) == ("MAX_LENGTH", UPPER + 1)
    assert not parser.is_valid(text)
    # There is no way to say that there is no limit.
    with pytest.raises(ValueError, match="the upper bound"):
        BytesParser(encoding, max_length=UPPER + 1)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_an_exact_number_beyond_the_default_needs_no_maximum(encoding: Any) -> None:
    count = 20 * MIB
    parser = BytesParser(encoding, length=count)
    assert _is_zeros(parser.parse(zeros_text(encoding, count)), count)
    with pytest.raises(BytesConstraintError) as caught:
        parser.parse(zeros_text(encoding, count + 1))
    assert (caught.value.constraint, caught.value.count) == ("LENGTH", count + 1)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_minimum_beyond_the_default_with_a_maximum_of_as_much(encoding: Any) -> None:
    parser = BytesParser(encoding, min_length=20 * MIB, max_length=20 * MIB)
    assert _is_zeros(parser.parse(zeros_text(encoding, 20 * MIB)), 20 * MIB)
    with pytest.raises(BytesConstraintError) as caught:
        parser.parse(zeros_text(encoding, 20 * MIB - 1))
    assert caught.value.constraint == "MIN_LENGTH"


# What a read holds beyond the text it is given, in the octets it makes: base64 and base16 hand the
# decoder the text and hold the octets alone, and the others read in blocks and join them.
# What a read that is refused after most of its octets were made holds, in the same unit.
REFUSED = {"base64": 1.0, "base16": 1.0, "base64url": 1.2, "base32": 2.4}
HELD = {"base64": 1.05, "base16": 1.05, "base64url": 2.1, "base32": 3.3}


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_memory_of_a_read_is_the_octets_once_or_twice_and_not_the_text(
    encoding: Any,
) -> None:
    count = 8 * MIB
    text = zeros_text(encoding, count)
    parse_bytes(text, encoding)
    tracemalloc.start()
    try:
        octets = parse_bytes(text, encoding)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert _is_zeros(octets, count)
    assert peak <= HELD[encoding] * count + MIB, (encoding, peak / count)
    # A write holds the text, and the octets are the caller's.
    tracemalloc.start()
    try:
        written = bytes_text(octets, encoding)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert written == text
    assert peak <= 2.1 * len(text) + MIB, (encoding, peak / len(text))


class Watched(str):
    """A ``str`` that says what is asked of it: each method called, and each index looked at."""

    __slots__ = ()
    LOG: list[object] = []  # noqa: RUF012

    def __getattribute__(self, name: str) -> Any:
        Watched.LOG.append(name)
        return super().__getattribute__(name)

    def __getitem__(self, key: Any) -> Any:
        Watched.LOG.append(("item", key))
        return super().__getitem__(key)


def _asked(read: Any, text: str) -> list[object]:
    Watched.LOG.clear()
    with contextlib.suppress(BytesError):
        read(text)
    return list(Watched.LOG)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_an_ascii_text_over_the_limit_is_refused_after_looking_at_its_end_alone(
    encoding: Any,
) -> None:
    text = Watched(zeros_text(encoding, DEFAULT + 1))
    for read in (
        lambda text: parse_bytes(text, encoding),
        BytesParser(encoding).parse,
        BytesParser(encoding, min_length=DEFAULT + 2, max_length=DEFAULT + 2).try_parse,
    ):
        asked = _asked(read, text)
        # Whether it is ASCII, and the at most six characters at its end that a padding is.
        assert asked.count("isascii") == 1
        items = [entry for entry in asked if entry != "isascii"]
        assert all(isinstance(entry, tuple) and entry[0] == "item" for entry in items), asked
        assert all(type(entry[1]) is int for entry in items), asked  # type: ignore[index]
        assert len(items) <= 7, asked


def test_a_huge_ascii_text_is_refused_for_its_size_without_a_copy_or_a_scan() -> None:
    text = "A" * (1 << 28)
    parser = BytesParser("base64")
    reads: tuple[Callable[[], object], ...] = (
        lambda: parse_bytes(text, "base64"),
        lambda: parser.parse(text),
    )
    for read in reads:
        tracemalloc.start()
        try:
            with pytest.raises(BytesConstraintError) as caught:
                read()
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert (caught.value.constraint, caught.value.count) == ("MAX_LENGTH", (1 << 28) * 6 // 8)
        assert peak < 20_000, peak
    # A text of a wrong length is refused for its length before any character is read.
    text += "A"
    tracemalloc.start()
    try:
        with pytest.raises(BytesConstraintError):
            BytesParser("base64", length=1).parse(text)
        assert not BytesParser("base32", length=1).is_valid(text)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 20_000, peak


def test_a_text_beyond_ascii_is_counted_in_blocks_and_none_of_it_is_encoded_at_once() -> None:
    size = 8 * _BLOCK + 17
    text = Watched("\U000000e9" * size)
    for read in (
        lambda text: parse_bytes(text, "base16"),
        BytesParser("base16", max_length=5).parse,
    ):
        asked = _asked(read, text)
        slices = [entry[1] for entry in asked if isinstance(entry, tuple)]
        assert all(isinstance(piece, slice) for piece in slices)
        # Each piece of at most a block, one after another, and each character once.
        lengths = [piece.stop - piece.start for piece in slices]
        assert max(lengths) <= _BLOCK
        assert sum(lengths) == size
        assert [piece.start for piece in slices] == list(range(0, size, _BLOCK))


def test_a_huge_text_beyond_ascii_costs_a_block_of_memory_and_no_more() -> None:
    text = "\U000000e9" * 60_000_000
    reads: tuple[Callable[[], object], ...] = (
        lambda: parse_bytes(text, "base64"),
        lambda: BytesParser("base16", length=1).parse(text),
    )
    for read in reads:
        tracemalloc.start()
        try:
            with pytest.raises(BytesConstraintError) as caught:
                read()
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        # Two octets a character, and a count that is the sum of the blocks.
        assert caught.value.count in (60_000_000 * 2 * 6 // 8, 60_000_000 * 2 * 4 // 8)
        assert peak < 1_000_000, peak


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_refused_text_of_the_largest_size_holds_no_more_than_the_octets_it_would_have_held(
    encoding: Any,
) -> None:
    # A text within the limit that is refused for a character at its very end: a decoder that
    # refuses it leaves no octets, and the scan for the reason copies nothing.
    octets, _, quantum, _ = TAILS[encoding]
    text = zeros_text(encoding, DEFAULT - DEFAULT % octets)
    text = text[:-quantum] + "$" * quantum
    assert len(text) % quantum == 0
    tracemalloc.start()
    try:
        with pytest.raises(BytesSyntaxError) as caught:
            parse_bytes(text, encoding)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert caught.value.reason == "CHARACTER"
    assert caught.value.index == len(text) - quantum
    # What a decoder holds before it refuses: the octets the text would have held at most, and a few
    # blocks of a million characters. A copy of the text would be more.
    assert peak <= REFUSED[encoding] * DEFAULT + 2 * MIB, (encoding, peak / DEFAULT)
