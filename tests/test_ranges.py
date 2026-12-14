"""A read of a part of a larger text, whose ``pos`` and ``endpos`` are as ``re`` takes them."""

import re
import tracemalloc
from typing import Any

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

OCTETS = bytes(range(1, 40))
# What stands around a part: nothing, characters of the alphabet, padding, a character beyond ASCII,
# one beyond U+FFFF, and a lone surrogate.
AROUND = ["", "A", "=", "A" * 40, "=" * 9, "\U000000e9", "\U0001f600", "\ud800"]


def _answer(read: Any, *arguments: Any) -> tuple[object, ...]:
    try:
        return ("read", read(*arguments))
    except BytesSyntaxError as error:
        return ("syntax", error.reason, error.index)
    except BytesConstraintError as error:
        return ("constraint", error.constraint, error.count)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_reads_a_part_by_place_or_by_name(encoding: Any) -> None:
    text = bytes_text(OCTETS, encoding)
    parser = BytesParser(encoding)
    document = "id: " + text + ";"
    end = 4 + len(text)
    assert parse_bytes(document, encoding, 4, end) == OCTETS
    assert parse_bytes(document, encoding, pos=4, endpos=end) == OCTETS
    assert parse_bytes("= " + text, encoding, 2) == OCTETS
    assert parse_bytes(text + ";", encoding, endpos=len(text)) == OCTETS
    assert parser.parse(document, 4, end) == OCTETS
    assert is_valid_bytes(document, encoding, 4, end)
    assert not is_valid_bytes(document, encoding, 4)
    assert not is_valid_bytes(document, encoding)
    assert try_parse_bytes(document, encoding, 4) is None
    assert parser.try_parse(document, 4) is None
    assert not parser.is_valid(document, 4)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_what_stands_around_a_part_changes_no_answer(encoding: Any) -> None:
    text = bytes_text(OCTETS, encoding)
    broken = text[:9] + "$" + text[10:]
    parser = BytesParser(encoding, length=len(OCTETS))
    short = BytesParser(encoding, max_length=len(OCTETS) - 1)
    for before in AROUND:
        for after in AROUND:
            start = len(before)
            for body, expected in (
                (text, ("read", OCTETS)),
                (broken, ("syntax", "CHARACTER", start + 9)),
            ):
                document = before + body + after
                end = start + len(body)
                assert _answer(parse_bytes, document, encoding, start, end) == expected
                assert _answer(parser.parse, document, start, end) == expected
            document = before + text + after
            end = start + len(text)
            # The options hold the part alone: its octets, and not those of what stands around it.
            assert _answer(short.parse, document, start, end) == (
                "constraint",
                "MAX_LENGTH",
                len(OCTETS),
            )


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_an_index_counts_from_the_start_of_the_text_in_code_points(encoding: Any) -> None:
    before = "\U000000e9" * 3 + "\U0001f600" + " "
    start = len(before)
    text = bytes_text(OCTETS, encoding)
    for position in (0, 7, len(text) - 1):
        damaged = text[:position] + "\U0001f600" + text[position + 1 :]
        for read in (lambda *a: parse_bytes(a[0], encoding, *a[1:]), BytesParser(encoding).parse):
            assert _answer(read, before + damaged, start) == (
                "syntax",
                "CHARACTER",
                start + position,
            )
            # Too short for the part's quanta: no index, and the part's own size.
            assert _answer(read, before + text[:-1], start) == ("syntax", "LENGTH", None)


def test_the_end_of_a_part_ends_a_run_of_padding() -> None:
    # The part ends where ``endpos`` says, and the padding after it is not a part of it.
    assert parse_bytes("TWE=====", "base64", 0, 4) == b"Ma"
    assert parse_bytes("AAAAAAA=======", "base32", 0, 8) == b"\x00" * 4
    assert parse_bytes("xxMQ==", "base64", 2) == b"1"
    with pytest.raises(BytesSyntaxError) as caught:
        parse_bytes("xxMQ==yy", "base64", 2)
    assert (caught.value.reason, caught.value.index) == ("LENGTH", None)
    with pytest.raises(BytesSyntaxError) as caught:
        parse_bytes("xxMQ==yyyy", "base64", 2)
    assert (caught.value.reason, caught.value.index) == ("TRAILING", 6)


def test_holds_both_to_the_text_as_re_does() -> None:
    text = "TWFu"
    for pos in range(-3, 7):
        for endpos in range(-3, 7):
            expected = re.compile("[A-Za-z0-9+/]{4}").fullmatch(text, pos, endpos) is not None
            assert is_valid_bytes(text, "base64", pos, endpos) is expected or (
                # A part of no characters is the empty text, which is no refusal.
                max(min(endpos, 4), pos, 0) == max(pos, 0)
            ), (pos, endpos)
    assert parse_bytes(text, "base64", 4, 2) == b""
    assert parse_bytes(text, "base64", 9, 9) == b""
    assert parse_bytes(text, "base64", -9, 99) == b"Man"


def test_holds_an_index_too_large_to_hold_to_the_text_where_re_raises() -> None:
    large = 10**30
    with pytest.raises(OverflowError):
        re.compile("a").match("a", large)
    assert parse_bytes("TWFu", "base64", -large, large) == b"Man"
    assert BytesParser("base64").parse("TWFu", -large) == b"Man"
    assert parse_bytes("TWFu", "base64", large, large) == b""
    assert parse_bytes("TWFu", "base64", large, 0) == b""
    assert parse_bytes("TWFu", "base64", 0, -large) == b""
    assert try_parse_bytes("TWFu", "base64", 2, large) is None
    assert not is_valid_bytes("TWFu", "base64", 1)


@pytest.mark.parametrize("wrong", ["1", 0.0, 3.0, None])
def test_takes_an_index_alone(wrong: Any) -> None:
    parser = BytesParser("base64")
    reads = (
        lambda *a: parse_bytes(a[0], "base64", *a[1:]),
        lambda *a: try_parse_bytes(a[0], "base64", *a[1:]),
        lambda *a: is_valid_bytes(a[0], "base64", *a[1:]),
        parser.parse,
        parser.try_parse,
        parser.is_valid,
    )
    for read in reads:
        with pytest.raises(TypeError):
            read("TWFu", wrong)
        with pytest.raises(TypeError):
            read("TWFu", 0, wrong)


def test_copies_nothing_of_the_rest() -> None:
    # A read that sliced the rest would copy the document at each read, and take the square of its
    # length.
    text = "TWFu" * 4
    document = "[" + (text + ",") * 100_000 + "\U000000e9]"
    parser = BytesParser("base64")
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        # At the start of the document, in its middle and at its end: a read that sliced what stands
        # before the part, or after it, would copy the document in two of the three.
        for unit in [*range(200), *range(50_000, 50_200), *range(99_800, 100_000)]:
            place = 1 + 17 * unit
            assert parse_bytes(document, "base64", place, place + 16) == b"Man" * 4
            assert try_parse_bytes(document, "base64", place, place + 15) is None
            assert parser.try_parse(document, place, place + 17) is None
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 20_000
