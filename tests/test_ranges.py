"""A read of a part of a larger text, whose ``pos`` and ``endpos`` are as ``re`` takes them."""

import re
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesFormat,
    BytesSyntaxError,
)
from tests import FORMATS, STANDARD

OCTETS = bytes(range(1, 40))
# What stands around a part: nothing, characters of the alphabet, padding, a character beyond ASCII,
# one beyond U+FFFF, and a lone surrogate.
AROUND = ["", "A", "=", "A" * 40, "=" * 9, "\U000000e9", "\U0001f600", "\ud800"]
# And around octets: the same, an octet that is no UTF-8 in place of the lone surrogate.
AROUND_OCTETS = [b"", b"A", b"=", b"A" * 40, b"=" * 9, b"\xc3\xa9", b"\xf0\x9f\x98\x80", b"\xff"]


def _answer(read: Any, *arguments: Any) -> tuple[object, ...]:
    try:
        return ("read", read(*arguments))
    except BytesSyntaxError as error:
        return ("syntax", error.reason, error.index)
    except BytesConstraintError as error:
        return ("constraint", error.constraint, error.count)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_reads_a_part_by_place_or_by_name(encoding: Any) -> None:
    fmt = FORMATS[encoding]
    text = fmt.write_bytes(OCTETS)
    for document in ("id: " + text + ";", ("id: " + text + ";").encode()):
        end = 4 + len(text)
        assert fmt.read_bytes(document, 4, end) == OCTETS
        assert fmt.read_bytes(document, pos=4, endpos=end) == OCTETS
        assert fmt.read_str(document, 4, end) == text
        assert fmt.read_value(document, bytearray, 4, end) == bytearray(OCTETS)
        assert fmt.is_valid(document, 4, end)
        assert not fmt.is_valid(document, 4)
        assert not fmt.is_valid(document)
        assert fmt.try_read_bytes(document, 4) is None
        assert fmt.try_read_str(document, 4) is None
        assert fmt.try_read_value(document, bytearray, 4) is None
    assert fmt.read_bytes("= " + text, 2) == OCTETS
    assert fmt.read_bytes(text + ";", endpos=len(text)) == OCTETS
    assert fmt.read_bytes(bytearray(b"= " + text.encode()), 2) == OCTETS


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_what_stands_around_a_part_changes_no_answer(encoding: Any) -> None:
    fmt = FORMATS[encoding]
    text = fmt.write_bytes(OCTETS)
    broken = text[:9] + "$" + text[10:]
    exact = BytesFormat(encoding=encoding, length=len(OCTETS))
    short = BytesFormat(encoding=encoding, max_length=len(OCTETS) - 1)
    arounds: list[tuple[Any, Any, Any]] = [
        (before, after, str) for before in AROUND for after in AROUND
    ]
    arounds += [(before, after, bytes) for before in AROUND_OCTETS for after in AROUND_OCTETS]
    for before, after, kind in arounds:
        start = len(before)
        body_of: Callable[[str], Any] = (lambda t: t) if kind is str else str.encode
        for body, expected in (
            (body_of(text), ("read", OCTETS)),
            (body_of(broken), ("syntax", "CHARACTER", start + 9)),
        ):
            document = before + body + after
            end = start + len(body)
            assert _answer(fmt.read_bytes, document, start, end) == expected
            assert _answer(exact.read_bytes, document, start, end) == expected
        document = before + body_of(text) + after
        end = start + len(text)
        # The options hold the part alone: its octets, and not those of what stands around it.
        assert _answer(short.read_bytes, document, start, end) == (
            "constraint",
            "MAX_LENGTH",
            len(OCTETS),
        )


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_an_index_counts_from_the_start_of_the_text_in_code_points_or_octets(
    encoding: Any,
) -> None:
    before = "\U000000e9" * 3 + "\U0001f600" + " "
    start = len(before)
    fmt = FORMATS[encoding]
    text = fmt.write_bytes(OCTETS)
    for position in (0, 7, len(text) - 1):
        damaged = text[:position] + "\U0001f600" + text[position + 1 :]
        for read in (fmt.read_bytes, BytesFormat(encoding=encoding).read_str):
            assert _answer(read, before + damaged, start) == (
                "syntax",
                "CHARACTER",
                start + position,
            )
            # Of octets, the index counts octets, from the start of the octets given.
            octets = (before + damaged).encode()
            assert _answer(read, octets, len(before.encode())) == (
                "syntax",
                "CHARACTER",
                len(before.encode()) + position,
            )
            # Too short for the part's quanta: no index, and the part's own size.
            assert _answer(read, before + text[:-1], start) == ("syntax", "LENGTH", None)
            assert _answer(read, (before + text[:-1]).encode(), len(before.encode())) == (
                "syntax",
                "LENGTH",
                None,
            )


def test_the_end_of_a_part_ends_a_run_of_padding() -> None:
    # The part ends where ``endpos`` says, and the padding after it is not a part of it.
    assert STANDARD.read_bytes("TWE=====", 0, 4) == b"Ma"
    assert FORMATS["base32"].read_bytes("AAAAAAA=======", 0, 8) == b"\x00" * 4
    assert STANDARD.read_bytes("xxMQ==", 2) == b"1"
    assert STANDARD.read_bytes(b"xxMQ==", 2) == b"1"
    for text in ("xxMQ==yy", b"xxMQ==yy"):
        with pytest.raises(BytesSyntaxError) as caught:
            STANDARD.read_bytes(text, 2)
        assert (caught.value.reason, caught.value.index) == ("LENGTH", None)
    for text in ("xxMQ==yyyy", b"xxMQ==yyyy"):
        with pytest.raises(BytesSyntaxError) as caught:
            STANDARD.read_bytes(text, 2)
        assert (caught.value.reason, caught.value.index) == ("TRAILING", 6)


def test_holds_both_to_the_text_as_re_does() -> None:
    text = "TWFu"
    for pos in range(-3, 7):
        for endpos in range(-3, 7):
            expected = re.compile("[A-Za-z0-9+/]{4}").fullmatch(text, pos, endpos) is not None
            # A part of no characters is the empty text, which is no refusal.
            empty = max(min(endpos, 4), pos, 0) == max(pos, 0)
            for given in (text, text.encode(), bytearray(text.encode())):
                assert STANDARD.is_valid(given, pos, endpos) is expected or empty, (pos, endpos)
    assert STANDARD.read_bytes(text, 4, 2) == b""
    assert STANDARD.read_bytes(text, 9, 9) == b""
    assert STANDARD.read_bytes(text, -9, 99) == b"Man"
    assert STANDARD.read_bytes(b"TWFu", 4, 2) == b""
    assert STANDARD.read_bytes(b"TWFu", -9, 99) == b"Man"


def test_holds_an_index_too_large_to_hold_to_the_text_where_re_raises() -> None:
    large = 10**30
    with pytest.raises(OverflowError):
        re.compile("a").match("a", large)
    for text in ("TWFu", b"TWFu"):
        assert STANDARD.read_bytes(text, -large, large) == b"Man"
        assert BytesFormat().read_bytes(text, -large) == b"Man"
        assert STANDARD.read_bytes(text, large, large) == b""
        assert STANDARD.read_bytes(text, large, 0) == b""
        assert STANDARD.read_bytes(text, 0, -large) == b""
        assert STANDARD.try_read_bytes(text, 2, large) is None
        assert not STANDARD.is_valid(text, 1)


@pytest.mark.parametrize("wrong", ["1", 0.0, 3.0, None])
def test_takes_an_index_alone(wrong: Any) -> None:
    fmt = STANDARD
    reads = (
        fmt.read_bytes,
        fmt.try_read_bytes,
        fmt.is_valid,
        fmt.read_str,
        fmt.try_read_str,
        lambda *a: fmt.read_value(a[0], bytes, *a[1:]),
        lambda *a: fmt.try_read_value(a[0], bytes, *a[1:]),
    )
    for read in reads:
        for text in ("TWFu", b"TWFu"):
            with pytest.raises(TypeError):
                read(text, wrong)
            with pytest.raises(TypeError):
                read(text, 0, wrong)


@pytest.mark.parametrize("kind", [str, bytes, bytearray])
def test_copies_nothing_of_the_rest(kind: Any) -> None:
    # A read that sliced the rest would copy the document at each read, and take the square of its
    # length.
    text = "TWFu" * 4
    whole = "[" + (text + ",") * 100_000 + "\U000000e9]"
    document = whole if kind is str else kind(whole.encode())
    fmt = STANDARD
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        # At the start of the document, in its middle and at its end: a read that sliced what stands
        # before the part, or after it, would copy the document in two of the three.
        for unit in [*range(200), *range(50_000, 50_200), *range(99_800, 100_000)]:
            place = 1 + 17 * unit
            assert fmt.read_bytes(document, place, place + 16) == b"Man" * 4
            assert fmt.try_read_bytes(document, place, place + 15) is None
            assert fmt.try_read_bytes(document, place, place + 17) is None
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 20_000
