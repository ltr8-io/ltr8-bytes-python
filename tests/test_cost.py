"""
What a refused read of octets costs as they grow: a few calls a block, and never one a character or
an ill-formed subpart, and a time that grows as the octets do. The second is the one test of the
library that reads a clock: it compares two sizes of the same text, each the fastest of a few runs,
so that a machine's speed and its load cancel, and it fails on a cost of the square of the size.
The octets of a refused read are decoded once, to count their characters.
"""

import sys
import time
from collections.abc import Callable
from types import FrameType
from typing import Any

import pytest

from ltr8.bytes import BYTES_ENCODINGS, BytesFormat, _format, _read

EMOJI = "\U0001f600".encode()
LETTER = {"base64": b"A", "base64url": b"_", "base32": b"A", "base16": b"a"}
QUANTUM = {"base64": 4, "base64url": 4, "base32": 8, "base16": 2}


def _fill(unit: bytes, size: int, tail: bytes = b"") -> bytes:
    body = size - len(tail)
    return (unit * (body // len(unit) + 1))[:body] + tail


def _worst(encoding: str, size: int) -> dict[str, bytes]:
    """
    Octets of ``size`` the format refuses, whose every octet a raising read looks at: each kind of
    ill-formed UTF-8, whose characters the bound counts, four-octet characters, and the alphabet
    up to a fault at its end, of ASCII and beyond it.
    """
    letter = LETTER[encoding]
    return {
        "FF": _fill(b"\xff", size),
        "E2 82": _fill(b"\xe2\x82", size),
        "ED A0 80": _fill(b"\xed\xa0\x80", size),
        "F4 90 80 80": _fill(b"\xf4\x90\x80\x80", size),
        "C0 AF": _fill(b"\xc0\xaf", size),
        "U+1F600 FF": _fill(EMOJI + b"\xff", size),
        "letter FF": _fill(letter + b"\xff", size),
        "alphabet $": _fill(letter, size, b"$"),
        "alphabet e-acute": _fill(letter, size, b"\xc3\xa9" * QUANTUM[encoding]),
    }


def _refused(call: Callable[[Any], object], octets: bytes) -> None:
    """The read, which refuses by raising, or by answering None or False where it is quiet."""
    try:
        answer = call(octets)
    except ValueError:
        return
    if answer is not None and answer is not False:
        raise AssertionError("the octets were read")


def _calls(call: Callable[[Any], object], octets: bytes) -> int:
    """The calls made by a refused read, of Python's functions and of the host's."""
    made = 0

    def count(frame: FrameType, event: str, arg: object) -> None:
        nonlocal made
        if event in {"call", "c_call"}:
            made += 1

    sys.setprofile(count)
    try:
        _refused(call, octets)
    finally:
        sys.setprofile(None)
    return made


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_refused_read_of_octets_makes_a_few_calls_a_block_and_none_a_character(
    encoding: Any,
) -> None:
    fmt = BytesFormat(encoding=encoding)
    for kind, octets in _worst(encoding, 100_000).items():
        assert fmt.try_read(octets) is None
        # About a hundred today, for 100,000 octets: a call a character would be 100,000.
        assert _calls(fmt.read, octets) < 1_000, (encoding, kind)
        assert _calls(fmt.try_read, octets) < 1_000, (encoding, kind)
        assert _calls(fmt.is_valid, octets) < 1_000, (encoding, kind)


def _fastest(call: Callable[[Any], object], octets: bytes, rounds: int = 7) -> float:
    times = []
    for _ in range(rounds):
        start = time.perf_counter()
        _refused(call, octets)
        times.append(time.perf_counter() - start)
    return min(times)


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_refused_read_of_100000_octets_costs_about_ten_times_one_of_10000(
    encoding: Any,
) -> None:
    fmt = BytesFormat(encoding=encoding)
    small = _worst(encoding, 10_000)
    for kind, octets in _worst(encoding, 100_000).items():
        ratio = _fastest(fmt.read, octets) / _fastest(fmt.read, small[kind])
        # Ten times as many octets cost ten times as much at most, and less where a read's fixed
        # cost is a part of it; the square of the size would cost a hundred times.
        assert ratio < 40, (encoding, kind, ratio)


def test_octets_beyond_ascii_are_decoded_once_by_a_refused_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The count of their characters is made once, and the library's refusal states it in its
    # message from that count, and does not decode the octets a second time to make it.
    counted: list[tuple[int, int]] = []
    for module in (_read, _format):
        right = module.code_point_length

        def counting(text: Any, pos: int, endpos: int, right: Any = right) -> int:
            counted.append((pos, endpos))
            return int(right(text, pos, endpos))

        monkeypatch.setattr(module, "code_point_length", counting)
    larger = b"\xc3\xa9 " + b"\xc3\xa9AA" + b"\xff"
    for fmt in (BytesFormat(), BytesFormat(length=1), BytesFormat(encoding="base32")):
        for octets, pos, endpos in ((b"\xc3\xa9AA", 0, 4), (larger, 3, 7), (b"\xffAAAA", 0, 5)):
            counted.clear()
            with pytest.raises(ValueError):  # noqa: PT011 -- a syntax or a constraint refusal
                fmt.read(octets, pos, endpos)
            assert counted == [(pos, endpos)], (fmt, octets)
            # A quiet read counts none of them.
            counted.clear()
            assert fmt.try_read(octets, pos, endpos) is None
            assert not fmt.is_valid(octets, pos, endpos)
            assert counted == []
