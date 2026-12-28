"""
The edges of the blocks a read is made in, a long run of padding, the rest of a document, a
``str`` subclass, and the cost of a range. Each answer is held to the second reading in
``tests/reference.py``, or is stated here by hand.
"""

import itertools
from typing import Any

import pytest

from ltr8.bytes import (
    BytesConstraintError,
    BytesFormat,
    BytesParserError,
    BytesSyntaxError,
)
from ltr8.bytes._forms import FORMS, is_text_of, is_whole, refusal
from tests import FORMATS
from tests.reference import read as reference

# The characters of base64url and base32 a read hands to the host decoders at once. The test holds
# its own number, so that a library that changes its block is not read by its own.
BLOCK = 1 << 20
QUANTUM = {"base64": 4, "base64url": 4, "base32": 8, "base16": 2}


def _answer(text: str, encoding: Any, *where: int) -> tuple[Any, ...]:
    try:
        return ("ok", FORMATS[encoding].read(text, *where))
    except BytesSyntaxError as error:
        return ("syntax", error.reason, error.index)


@pytest.mark.parametrize("encoding", ["base64", "base64url", "base32"])
@pytest.mark.parametrize("place", range(-3, 3))
def test_an_equals_sign_at_the_edge_of_a_block_is_refused_where_the_second_reading_refuses_it(
    encoding: Any, place: int
) -> None:
    text = "A" * (BLOCK + 2 * QUANTUM[encoding])
    at = BLOCK + place
    text = text[:at] + "=" + text[at + 1 :]
    stated = reference(encoding, text)
    assert stated[0] == "syntax"
    assert _answer(text, encoding) == stated


@pytest.mark.parametrize("encoding", ["base64url", "base32"])
@pytest.mark.parametrize("place", range(-3, 3))
def test_padding_at_the_edge_of_a_block_with_characters_after_it(encoding: Any, place: int) -> None:
    text = "A" * (BLOCK + 2 * QUANTUM[encoding])
    at = BLOCK + place
    text = text[:at] + "==" + text[at + 2 :]
    stated = reference(encoding, text)
    assert stated[0] == "syntax"
    assert _answer(text, encoding) == stated


@pytest.mark.parametrize("encoding", ["base64", "base64url"])
def test_a_block_that_ends_in_padding_and_a_text_that_goes_on_is_no_text(encoding: Any) -> None:
    # The first block holds a ``=`` that ends a quantum: read alone it is a text, and it is the
    # text that has its one run of ``=`` at its end and no other.
    text = "A" * (BLOCK - 1) + "=" + "AAAA"
    assert _answer(text, encoding) == ("syntax", "TRAILING", BLOCK)
    assert FORMATS[encoding].try_read(text) is None
    # The same padding at the very end of a text is read.
    ends = "A" * (BLOCK - 1) + "="
    assert FORMATS[encoding].read(ends) == bytes(BLOCK // 4 * 3 - 1)


@pytest.mark.parametrize("encoding", ["base64", "base32"])
@pytest.mark.parametrize("run", [8, 4088, 4096, 4104, 8000, 8192, 12_288])
def test_a_long_run_of_equals_signs_is_refused_where_it_begins(encoding: Any, run: int) -> None:
    text = "A" * 8 + "=" * run
    assert _answer(text, encoding) == ("syntax", "PADDING", 8)
    assert reference(encoding, text) == ("syntax", "PADDING", 8)


@pytest.mark.parametrize("pos", [9, 4096, 5000])
def test_a_run_of_equals_signs_is_held_to_the_start_of_the_part(pos: int) -> None:
    text = "=" * (pos + 8)
    assert _answer(text, "base32", pos) == ("syntax", "PADDING", pos)
    # And the end of the part ends the run, whatever follows it.
    assert _answer("A" * 8 + "=" * 8 + "A" * 8, "base32", 8, 16) == ("syntax", "PADDING", 8)


class Odd(str):
    """A ``str`` whose own methods say what is not so, and whose ``repr`` shows another text."""

    __slots__ = ()

    def __getitem__(self, key: Any) -> Any:
        return "X" if isinstance(key, int) else Odd("X" * len(range(*key.indices(len(self)))))

    def __repr__(self) -> str:
        return "<Odd>"

    def __len__(self) -> int:
        return 0

    def isascii(self) -> bool:
        return True

    def __eq__(self, other: object) -> bool:
        return True

    __hash__ = str.__hash__


@pytest.mark.parametrize(
    ("text", "encoding", "stated"),
    [
        ("TWFu", "base64", ("ok", b"Man")),
        ("TW$u", "base64", ("syntax", "CHARACTER", 2)),
        ("T\U0001f600AA", "base64", ("syntax", "CHARACTER", 1)),
        ("TQ=A", "base64", ("syntax", "PADDING", 2)),
        ("TQ==TQ==", "base64", ("syntax", "TRAILING", 4)),
        ("-_-_", "base64url", ("ok", b"\xfb\xff\xbf")),
        ("A+AA", "base64url", ("syntax", "CHARACTER", 1)),
        ("MZXW6===", "base32", ("ok", b"foo")),
        ("MZXW6=7=", "base32", ("syntax", "CHARACTER", 5)),
        ("MZXW6====", "base32", ("syntax", "LENGTH", None)),
        ("MZXW6=======", "base32", ("syntax", "LENGTH", None)),
        ("4g", "base16", ("syntax", "CHARACTER", 1)),
        ("4f", "base16", ("ok", b"O")),
    ],
)
def test_a_str_subclass_is_read_as_the_str_it_is_and_shows_nothing_of_its_own(
    text: str, encoding: Any, stated: tuple[Any, ...]
) -> None:
    odd = Odd(text)
    assert _answer(odd, encoding) == stated
    assert _answer(odd, encoding, 0, 1_000_000) == stated
    with pytest.raises(BytesParserError) as caught:
        BytesFormat(encoding=encoding, length=100).read(odd)
    assert "Odd" not in str(caught.value)
    if stated[0] == "syntax" and stated[1] == "CHARACTER":
        with pytest.raises(BytesSyntaxError) as syntax:
            FORMATS[encoding].read(odd)
        assert "<Odd>" not in str(syntax.value)
        assert "'X'" not in str(syntax.value)


def test_the_message_of_a_character_holds_the_index_and_none_of_the_text() -> None:
    with pytest.raises(BytesSyntaxError) as caught:
        FORMATS["base64"].read(Odd("TW$u"))
    assert str(caught.value) == "the character at index 2 is not of the base64 alphabet"


def test_the_size_of_a_str_subclass_beyond_ascii_is_its_own_in_code_points() -> None:
    # The size is of the text, whatever the subclass says its pieces are.
    odd = Odd("T\U0001f600AA")
    with pytest.raises(BytesConstraintError) as caught:
        BytesFormat(encoding="base64", max_length=2).read(odd)
    assert caught.value.count == 4 * 6 // 8
    with pytest.raises(BytesConstraintError) as ranged:
        BytesFormat(encoding="base64", max_length=2).read(Odd("[T\U0001f600AA]"), 1, 5)
    assert ranged.value.count == 4 * 6 // 8


def test_the_count_of_octets_given_is_of_their_code_points_and_not_their_octets() -> None:
    # The four octets of U+1F600 are one code point of the text, as in a str: the count of the
    # value's octets is of four characters of six bits, and the bound beside it.
    fmt = BytesFormat(encoding="base64", max_length=2)
    for text, pos, endpos in (
        ("T\U0001f600AA".encode(), 0, 7),
        (bytearray(b"[T\xf0\x9f\x98\x80AA]"), 1, 8),
        (memoryview(b"[T\xf0\x9f\x98\x80AA]"), 1, 8),
    ):
        with pytest.raises(BytesConstraintError) as caught:
            fmt.read(text, pos, endpos)
        assert caught.value.args[1:] == ("MAX_LENGTH", 4 * 6 // 8, 2)
        assert (caught.value.count, caught.value.bound) == (3, 2)


@pytest.mark.parametrize(
    ("encoding", "document"),
    [("base64", "TQ=="), ("base64url", "TQ=="), ("base32", "MY======")],
)
def test_a_run_of_equals_signs_that_ends_a_part_stops_at_the_start_of_the_part(
    encoding: Any, document: str
) -> None:
    # The part is the last ``=`` alone, which is no quantum, and the ``=`` before it are no part of
    # it: it holds no octet.
    end = len(document)
    with pytest.raises(BytesConstraintError) as caught:
        BytesFormat(encoding=encoding, min_length=1).read(document, end - 1, end)
    assert (caught.value.constraint, caught.value.count) == ("MIN_LENGTH", 0)


@pytest.mark.parametrize(
    ("encoding", "text", "octets"),
    [("base64", "TQ==", b"M"), ("base64url", "TQ==", b"M"), ("base32", "MY======", b"f")],
)
def test_the_padding_of_a_str_subclass_is_counted_from_the_text_and_not_from_its_getitem(
    encoding: Any, text: str, octets: bytes
) -> None:
    # The count of the octets is the size less the padding, and the padding is found by what the
    # text holds at its end.
    assert BytesFormat(encoding=encoding, length=1).read(Odd(text)) == octets
    assert (
        BytesFormat(encoding=encoding, length=1).read(Odd("[" + text + "]"), 1, 1 + len(text))
        == octets
    )


@pytest.mark.parametrize("encoding", ["base64", "base64url", "base32", "base16"])
def test_the_quiet_judgement_and_the_scan_agree_on_every_short_ascii_text(encoding: Any) -> None:
    # A quiet read judges a text by what stands at its end and what is outside the alphabet, and
    # looks for no index; a read that raises finds the fault by the scan. The two agree.
    form = FORMS[encoding]
    pool = "A=$" if encoding != "base16" else "0=$"
    options = [False, True] if encoding.startswith("base64") else [False]
    checked = 0
    for size in range(13):
        for chosen in itertools.product(pool, repeat=size):
            text = "".join(chosen)
            for missing in options:
                if not is_whole(form, size, text.endswith("="), missing):
                    continue
                found = refusal(text, 0, size, form, missing)
                assert is_text_of(text, 0, size, form, missing) is (found is None), (text, found)
                checked += 1
    assert checked > 6_000


def test_the_quiet_judgement_reads_blocks_and_their_edges() -> None:
    # A character outside the alphabet in each place about the edge of a block of the judgement.
    for encoding in ("base64", "base32", "base16"):
        fmt = FORMATS[encoding]
        quantum = {"base64": 4, "base32": 8, "base16": 2}[encoding]
        whole = "A" * (3 * 16384 + 2 * quantum) if encoding != "base16" else "0" * (3 * 16384)
        assert fmt.is_valid(whole)
        for place in (16383, 16384, 16385, 2 * 16384, len(whole) - 1 - quantum):
            assert not fmt.is_valid(whole[:place] + "$" + whole[place + 1 :]), (encoding, place)


@pytest.mark.parametrize("place", [16383, 16384, 20000, 2 * 16384 + 1])
def test_octets_beyond_ascii_past_the_first_block_are_found(place: int) -> None:
    # Whether octets are ASCII is asked a block at a time: one beyond it in any block refuses them,
    # counted as a character and found where it stands, and a quiet read answers None.
    for encoding, fmt in FORMATS.items():
        quantum = {"base16": 2, "base32": 8}.get(encoding, 4)
        characters = place + 1 + (-(place + 1) % quantum)
        octets = bytearray(b"A" if encoding != "base16" else b"0") * characters
        octets[place : place + 1] = "\U000000e9".encode()
        with pytest.raises(BytesSyntaxError) as raised:
            fmt.read(octets)
        assert (raised.value.reason, raised.value.index) == ("CHARACTER", place), encoding
        assert fmt.try_read(octets) is None
        assert not fmt.is_valid(octets)
