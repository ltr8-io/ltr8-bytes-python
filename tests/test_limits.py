"""
The greatest lengths the options admit, and one octet more, and what a refused text of any size
costs. No test here reads a clock: a rule that a read looks no further is held by what it looks at.
"""

import contextlib
import gc
import tracemalloc
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesFormat,
    BytesParserError,
    BytesSyntaxError,
)
from ltr8.bytes._forms import FORMS
from tests import FORMATS, STANDARD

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
            assert FORMATS[encoding].read(zeros_text(encoding, count)) == bytes(count)


def _is_zeros(octets: bytes, count: int) -> bool:
    return len(octets) == count and octets.count(0) == count


def _is_zeros_text(text: str, encoding: str, count: int) -> bool:
    """Whether ``text`` is ``zeros_text(encoding, count)``, judged without making that text."""
    octets, tails, characters, zero = TAILS[encoding]
    whole, rest = divmod(count, octets)
    body = whole * characters
    return (
        len(text) == body + len(tails[rest])
        and text.count(zero, 0, body) == body
        and text.endswith(tails[rest])
    )


def test_is_zeros_text_tells_the_text_of_zeros_from_any_other() -> None:
    for encoding in BYTES_ENCODINGS:
        for count in range(12):
            text = zeros_text(encoding, count)
            assert _is_zeros_text(text, encoding, count)
            assert not _is_zeros_text(text, encoding, count + 1)
            if text:
                assert not _is_zeros_text("B" + text[1:], encoding, count)
                assert not _is_zeros_text(text[:-1] + "B", encoding, count)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_default_admits_16_mib_and_refuses_one_octet_more(encoding: Any) -> None:
    text = zeros_text(encoding, DEFAULT)
    octets = FORMATS[encoding].read(text)
    assert _is_zeros(octets, DEFAULT)
    assert BytesFormat(encoding=encoding).read(text) == octets
    assert FORMATS[encoding].is_valid(text)
    del octets
    text = zeros_text(encoding, DEFAULT + 1)
    with pytest.raises(BytesConstraintError) as caught:
        FORMATS[encoding].read(text)
    assert (caught.value.constraint, caught.value.count, caught.value.bound) == (
        "MAX_LENGTH",
        DEFAULT + 1,
        DEFAULT,
    )
    assert FORMATS[encoding].try_read(text) is None
    assert not FORMATS[encoding].is_valid(text)
    with pytest.raises(BytesConstraintError):
        BytesFormat(encoding=encoding).read(text)
    # Where a caller raises the limit, the same text is read.
    raised = BytesFormat(encoding=encoding, max_length=DEFAULT + 1)
    assert _is_zeros(raised.read(text), DEFAULT + 1)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_octets_are_held_to_the_default_as_a_text_is(encoding: Any) -> None:
    fmt = FORMATS[encoding]
    octets = bytearray(zeros_text(encoding, DEFAULT).encode())
    assert _is_zeros(fmt.read(octets), DEFAULT)
    octets = bytearray(zeros_text(encoding, DEFAULT + 1).encode())
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read(octets)
    assert (caught.value.constraint, caught.value.count, caught.value.bound) == (
        "MAX_LENGTH",
        DEFAULT + 1,
        DEFAULT,
    )
    assert fmt.try_read(memoryview(octets)) is None


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_write_is_held_to_the_default_and_refused_before_any_text_is_made(
    encoding: Any,
) -> None:
    fmt = FORMATS[encoding]
    octets = bytes(DEFAULT)
    assert fmt.write(octets) == zeros_text(encoding, DEFAULT)
    assert fmt.is_writable(octets)
    octets = bytes(DEFAULT + 1)
    tracemalloc.start()
    try:
        with pytest.raises(BytesConstraintError) as caught:
            fmt.write(octets)
        assert not fmt.is_writable(octets)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert (caught.value.constraint, caught.value.count, caught.value.bound) == (
        "MAX_LENGTH",
        DEFAULT + 1,
        DEFAULT,
    )
    assert peak < 20_000, peak
    raised = BytesFormat(encoding=encoding, max_length=DEFAULT + 1)
    assert raised.write(octets) == zeros_text(encoding, DEFAULT + 1)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_beside_a_length_the_maximum_is_the_upper_bound_and_judged_first(encoding: Any) -> None:
    # ltr8-io/ltr8-bytes#58: a length below the upper bound and no maximum. The upper bound is
    # judged as a maximum is, before the length, and is the bound the refusal holds.
    fmt = BytesFormat(encoding=encoding, length=10)
    assert fmt.max_length is None
    text = zeros_text(encoding, UPPER)
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read(text)
    assert (caught.value.constraint, caught.value.count, caught.value.bound) == (
        "LENGTH",
        UPPER,
        10,
    )
    del text
    gc.collect()
    text = zeros_text(encoding, UPPER + 1)
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read(text)
    assert (caught.value.constraint, caught.value.count, caught.value.bound) == (
        "MAX_LENGTH",
        UPPER + 1,
        UPPER,
    )
    assert not fmt.is_valid(text)
    del text
    gc.collect()
    # And a write of the octets, as the read: the upper bound's octets for the length, and one
    # more for the maximum, each with its number of octets as its count.
    octets = bytes(UPPER)
    with pytest.raises(BytesConstraintError) as written:
        fmt.write(octets)
    assert (written.value.constraint, written.value.count, written.value.bound) == (
        "LENGTH",
        UPPER,
        10,
    )
    assert not fmt.is_writable(octets)
    del octets
    octets = bytes(UPPER + 1)
    with pytest.raises(BytesConstraintError) as written:
        fmt.write(octets)
    assert (written.value.constraint, written.value.count, written.value.bound) == (
        "MAX_LENGTH",
        UPPER + 1,
        UPPER,
    )
    assert not fmt.is_writable(octets)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_upper_bound_admits_128_mib_and_refuses_one_octet_more(encoding: Any) -> None:
    fmt = BytesFormat(encoding=encoding, max_length=UPPER)
    text = zeros_text(encoding, UPPER)
    octets = fmt.read(text)
    assert _is_zeros(octets, UPPER)
    del text
    gc.collect()
    # The same octets written are the same text, compared in place, with no second copy of it.
    written = fmt.write(octets)
    del octets
    gc.collect()
    assert _is_zeros_text(written, encoding, UPPER)
    del written
    gc.collect()
    text = zeros_text(encoding, UPPER + 1)
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read(text)
    assert (caught.value.constraint, caught.value.count, caught.value.bound) == (
        "MAX_LENGTH",
        UPPER + 1,
        UPPER,
    )
    assert not fmt.is_valid(text)
    del text
    gc.collect()
    octets = bytes(UPPER + 1)
    with pytest.raises(BytesConstraintError) as refused:
        fmt.write(octets)
    assert (refused.value.constraint, refused.value.count, refused.value.bound) == (
        "MAX_LENGTH",
        UPPER + 1,
        UPPER,
    )
    assert not fmt.is_writable(octets)
    del octets
    # There is no way to say that there is no limit.
    with pytest.raises(ValueError, match="the upper bound"):
        BytesFormat(encoding=encoding, max_length=UPPER + 1)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_an_exact_number_beyond_the_default_needs_no_maximum(encoding: Any) -> None:
    count = 20 * MIB
    fmt = BytesFormat(encoding=encoding, length=count)
    assert _is_zeros(fmt.read(zeros_text(encoding, count)), count)
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read(zeros_text(encoding, count + 1))
    assert (caught.value.constraint, caught.value.count) == ("LENGTH", count + 1)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_minimum_beyond_the_default_with_a_maximum_of_as_much(encoding: Any) -> None:
    fmt = BytesFormat(encoding=encoding, min_length=20 * MIB, max_length=20 * MIB)
    assert _is_zeros(fmt.read(zeros_text(encoding, 20 * MIB)), 20 * MIB)
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read(zeros_text(encoding, 20 * MIB - 1))
    assert caught.value.constraint == "MIN_LENGTH"


# What a read holds at its peak, in the octets it makes, measured on 3.11 and on 3.15 by
# ``tracemalloc`` over texts of 16 MiB of octets (the README's table):
#
#   base64 and base16 hand the whole text to the decoder, and hold the octets once: 1.00.
#   base64url reads blocks and joins them: 2.02.
#   base32 does the same, and holds 2.08, for zero octets as for any other.
#
# The bounds are those figures and a little over. A copy of the text would be 1.33 times the octets
# for base64 and base64url, 1.6 for base32 and 2 for base16, and is more than the little.
HELD = {"base64": 1.05, "base16": 1.05, "base64url": 2.1, "base32": 2.1}
# What a read that is refused after most of its octets were made holds, in the same unit: 1.00,
# 1.13, and 1.19 for base32.
REFUSED = {"base64": 1.05, "base16": 1.05, "base64url": 1.2, "base32": 1.2}
# The text of each encoding in octets: its characters for each octet.
TEXT = {"base64": 4 / 3, "base64url": 4 / 3, "base32": 8 / 5, "base16": 2.0}


def _peak(call: Callable[[], Any]) -> tuple[Any, int]:
    tracemalloc.start()
    try:
        answer = call()
        return answer, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_read_holds_a_small_multiple_of_its_octets_and_no_copy_of_the_text(
    encoding: Any,
) -> None:
    count = 8 * MIB
    text = zeros_text(encoding, count)
    FORMATS[encoding].read(text)
    octets, peak = _peak(lambda: FORMATS[encoding].read(text))
    assert _is_zeros(octets, count)
    assert peak <= HELD[encoding] * count + MIB, (encoding, peak / count)
    # A write holds the text, and the octets are the caller's.
    written, peak = _peak(lambda: FORMATS[encoding].write(octets))
    assert written == text
    assert peak <= 2.1 * len(text) + MIB, (encoding, peak / len(text))


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_part_of_a_document_is_copied_once_and_what_stands_around_it_not_at_all(
    encoding: Any,
) -> None:
    count = 8 * MIB
    text = zeros_text(encoding, count)
    document = "[" * 3 * MIB + text + "]" * 3 * MIB
    start = 3 * MIB
    end = start + len(text)
    FORMATS[encoding].read(document, start, end)
    octets, peak = _peak(lambda: FORMATS[encoding].read(document, start, end))
    assert _is_zeros(octets, count)
    # The read of the whole text, and the part, copied once to be read. A copy of what stands
    # before it, or after it, is 3 MiB at least more, and the whole document 6 MiB more.
    assert peak <= (HELD[encoding] + TEXT[encoding]) * count + MIB, (encoding, peak / count)
    assert peak >= TEXT[encoding] * count, (encoding, peak / count)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_part_beyond_ascii_that_is_refused_is_not_copied_to_be_asked_if_it_is_ascii(
    encoding: Any,
) -> None:
    # A character beyond the BMP, in a text of 16 MiB of octets and a whole number of quanta: the
    # decoder is not given it, and nothing of it is copied as a text of four bytes a character.
    octets, _, quantum, _ = TAILS[encoding]
    room = DEFAULT - 64
    inner = zeros_text(encoding, room - room % octets)
    inner = "\U0001f600" + inner[1:]
    assert len(inner) % quantum == 0
    # A part of a larger text, so that a copy of it is not the text itself.
    text = "[" + inner + "]"
    with pytest.raises(BytesSyntaxError) as caught:
        FORMATS[encoding].read(text, 1, len(text) - 1)
    assert (caught.value.reason, caught.value.index) == ("CHARACTER", 1)
    _, peak = _peak(lambda: _refusal(text, encoding, 1, len(text) - 1))
    assert peak < MIB, (encoding, peak)


def _refusal_by(fmt: BytesFormat, text: str | bytes) -> None:
    with contextlib.suppress(BytesParserError):
        fmt.read(text)


def _refusal(text: str, encoding: Any, *part: int) -> None:
    with contextlib.suppress(BytesParserError):
        BytesFormat(encoding=encoding).read(text, *part)


class Spy:
    """A stand-in for the pattern of an alphabet, that says how often it was searched."""

    def __init__(self, pattern: Any) -> None:
        self.pattern = pattern
        self.searches = 0
        self.given: list[tuple[Any, ...]] = []

    def search(self, *given: Any) -> Any:
        self.searches += 1
        self.given.append(given)
        return self.pattern.search(*given)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_an_ascii_text_over_the_limit_is_refused_without_a_scan_of_it(
    encoding: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = zeros_text(encoding, DEFAULT + 1)
    # A character that is of no alphabet, beyond the limit: it is the size that is refused.
    spy = Spy(FORMS[encoding].outside)
    monkeypatch.setitem(FORMS, encoding, FORMS[encoding]._replace(outside=spy))  # type: ignore[arg-type]
    # A format takes its form when it is made, so one made after the patch searches by the spy.
    spied = BytesFormat(encoding=encoding)
    for read in (
        spied.read,
        spied.write_str,
        BytesFormat(encoding=encoding).read,
        BytesFormat(encoding=encoding, min_length=DEFAULT + 2, max_length=DEFAULT + 2).try_read,
    ):
        with contextlib.suppress(BytesParserError):
            read(text)
    assert spy.searches == 0
    # The spy does see a scan: a text within the limit that has a character of no alphabet is given
    # one.
    quantum = TAILS[encoding][2]
    small = zeros_text(encoding, 40)
    with pytest.raises(BytesSyntaxError):
        spied.read(small[:-quantum] + "$" * quantum)
    assert spy.searches > 0


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
@pytest.mark.parametrize("fault", ["$", "="])
def test_a_text_that_is_refused_is_searched_once_for_what_is_wrong_with_it(
    encoding: Any, fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    spy = Spy(FORMS[encoding].outside)
    monkeypatch.setitem(FORMS, encoding, FORMS[encoding]._replace(outside=spy))  # type: ignore[arg-type]
    spied = BytesFormat(encoding=encoding)
    quantum = TAILS[encoding][2]
    text = zeros_text(encoding, 600)
    # A character, or a ``=`` where none can be, a quantum from the end.
    at = len(text) - 2 * quantum + 1
    damaged = text[:at] + fault + text[at + 1 :]
    with pytest.raises(BytesSyntaxError):
        spied.read(damaged)
    assert spy.searches == 1
    # The search is over the text itself, from an index to an index: no part of it is copied first.
    (given,) = spy.given
    assert given[0] is damaged
    assert [type(place) for place in given[1:]] == [int, int]
    # And over a part of a larger text, the same text.
    larger = "[" + damaged + "]"
    spy.given.clear()
    with pytest.raises(BytesSyntaxError):
        spied.read(larger, 1, len(larger) - 1)
    (given,) = spy.given
    assert given[0] is larger


def test_a_huge_ascii_text_is_refused_for_its_size_without_a_copy_or_a_scan() -> None:
    text = "A" * (1 << 28)
    fmt = BytesFormat(encoding="base64")
    reads: tuple[Callable[[], object], ...] = (
        lambda: STANDARD.read(text),
        lambda: STANDARD.write_str(text),
        lambda: fmt.read(text),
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
            BytesFormat(encoding="base64", length=1).read(text)
        assert not BytesFormat(encoding="base32", length=1).is_valid(text)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 20_000, peak


def test_a_text_beyond_ascii_is_sized_in_code_points_and_none_of_it_is_read_or_encoded() -> None:
    size = 16 * _BLOCK + 17
    text = "\U000000e9" * size
    fmt = BytesFormat(encoding="base16", max_length=5)
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read(text)
    # A code point is one, whatever its octets of UTF-8, and nothing is summed in blocks.
    assert caught.value.count == size * 4 // 8
    _, peak = _peak(lambda: _refusal_by(fmt, text))
    assert peak < 20_000, peak


def test_a_huge_text_beyond_ascii_costs_no_memory_and_is_counted_in_code_points() -> None:
    for character in ("\U000000e9", "\U0001f600", "\ud800"):
        text = character * 60_000_000
        fmt = BytesFormat(encoding="base16", length=1)
        reads: tuple[Callable[[str], object], ...] = (
            STANDARD.read,
            fmt.read,
        )
        for read in reads:
            tracemalloc.start()
            try:
                with pytest.raises(BytesConstraintError) as caught:
                    read(text)
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            # One a code point, and not the octets of UTF-8 it takes: 2, 4 or 3.
            assert caught.value.count in (60_000_000 * 6 // 8, 60_000_000 * 4 // 8)
            assert peak < 100_000, peak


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
            FORMATS[encoding].read(text)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert caught.value.reason == "CHARACTER"
    assert caught.value.index == len(text) - quantum
    # What a decoder holds before it refuses: the octets the text would have held at most, and a few
    # blocks of a million characters. A copy of the text would be more.
    assert peak <= REFUSED[encoding] * DEFAULT + MIB // 4, (encoding, peak / DEFAULT)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
@pytest.mark.parametrize("size", [1 << 20, 2 << 20])
def test_reads_of_zeros_leave_no_memory_held_by_the_integers_a_program_keeps(
    encoding: Any, size: int
) -> None:
    # Python 3.14 and later keep a few small integers that were freed, to use again, and an ``int``
    # of a long run of zero digits is small whatever the digits cost: a read that made one would
    # leave the memory made for its digits to the first ``int`` that a program keeps.
    octets, _, quantum, _ = TAILS[encoding]
    whole = zeros_text(encoding, size // quantum * octets)
    texts = [whole, whole[:-quantum] + zeros_text(encoding, octets - 1)[-quantum:]]
    fmt = BytesFormat(encoding=encoding, max_length=UPPER)
    for text in texts:
        fmt.read(text)
        gc.collect()
        tracemalloc.start()
        try:
            kept = []
            for number in range(150):
                fmt.read(text)
                kept.append(number + 10**6)
            gc.collect()
            held = tracemalloc.get_traced_memory()[0]
        finally:
            tracemalloc.stop()
        assert len(kept) == 150
        assert held < MIB, (encoding, size, held)


def test_octets_beyond_ascii_are_counted_as_utf_8_decodes_them_and_none_is_copied() -> None:
    # Octets of ``é``, and octets that are no UTF-8, each maximal subpart a character.
    for unit, characters in ((b"\xc3\xa9", 1), (b"\xed\xa0\x80", 3), (b"\xff", 1)):
        octets = bytearray(unit * 20_000_000)
        fmt = BytesFormat(encoding="base16", length=1)
        # The quiet read refuses at the first octet beyond ASCII, and holds nothing.
        _, peak = _peak(partial(fmt.try_read, octets))
        assert peak < 20_000, (unit, peak)
        assert not fmt.is_valid(octets)
        tracemalloc.start()
        try:
            with pytest.raises(BytesConstraintError) as caught:
                fmt.read(octets)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        count = 20_000_000 * characters * 4 // 8
        assert (caught.value.constraint, caught.value.count) == ("LENGTH", count)
        # The raising read counts the characters in blocks, and copies no octets whole.
        assert peak < 4 * MIB, (unit, peak)
        # The bound too counts characters: octets of more than 4 a character of 16 MiB are
        # refused by a quiet read before any of them is looked at.
        assert not STANDARD.is_valid(octets)


def test_a_quiet_read_refuses_octets_too_many_for_the_bound_however_they_decode() -> None:
    octets = bytearray(b"A" * (4 * (DEFAULT * 4 // 3 + 4)))
    _, peak = _peak(lambda: STANDARD.try_read(octets))
    assert peak < 20_000, peak
    with pytest.raises(BytesConstraintError):
        STANDARD.read(octets)
