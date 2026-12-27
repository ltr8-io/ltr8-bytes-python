"""
Measures what a read and a write cost at the greatest lengths the options admit, and what a refused
text of any size costs: the time of the best of three runs, and the peak of memory that Python
allocated (``tracemalloc``), beyond the text that is given. It prints a table and asserts nothing:
no test of the library holds a figure of a clock.

    python scripts/measure.py

It reads the library in ``src/`` of this checkout, and needs about 1 GB for the largest text, and
more where the allocator keeps freed blocks.
"""

import contextlib
import gc
import sys
import time
import tracemalloc
from collections.abc import Callable
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesEncoding,
    BytesFormat,
    BytesParserError,
    BytesSyntaxError,
)

MIB = 1024 * 1024
# The characters and the padding of ``count`` zero octets, by the standard's tables.
ZERO = {
    "base64": ("A", 3, 4),
    "base64url": ("A", 3, 4),
    "base32": ("A", 5, 8),
    "base16": ("0", 1, 2),
}
TAILS = {
    "base64": ["", "AA==", "AAA="],
    "base64url": ["", "AA==", "AAA="],
    "base32": ["", "AA======", "AAAA====", "AAAAA===", "AAAAAAA="],
    "base16": [""],
}


def zeros_text(encoding: str, count: int) -> str:
    letter, octets, characters = ZERO[encoding]
    whole, rest = divmod(count, octets)
    return letter * (whole * characters) + TAILS[encoding][rest]


def best_of_three(run: Callable[[], object]) -> float:
    best = float("inf")
    for _ in range(3):
        gc.collect()
        started = time.perf_counter()
        with contextlib.suppress(BytesParserError):
            run()
        best = min(best, time.perf_counter() - started)
    return best


def peak(run: Callable[[], object]) -> int:
    gc.collect()
    tracemalloc.start()
    try:
        with contextlib.suppress(BytesParserError):
            run()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def row(label: str, size: int, run: Callable[[], object], octets: int | None = None) -> None:
    milliseconds = best_of_three(run) * 1000
    held = peak(run)
    ratio = "" if octets is None else f"{held / octets:5.2f} x the octets"
    print(f"{label:46} {size:>13,} {milliseconds:10.2f} ms {held / MIB:9.2f} MiB  {ratio}")


def reads(encoding: BytesEncoding, count: int, label: str) -> None:
    text = zeros_text(encoding, count)
    fmt = BytesFormat(encoding=encoding, max_length=128 * MIB)
    row(f"read {encoding} {label}", len(text), partial(fmt.read_bytes, text), count)
    if count == 16 * MIB:
        row(f"try_read {encoding} {label}", len(text), partial(fmt.try_read_bytes, text), count)
        octets = text.encode()
        row(
            f"read {encoding} {label}, of octets", len(text), partial(fmt.read_bytes, octets), count
        )


def writes(encoding: BytesEncoding, count: int, label: str) -> None:
    octets = bytes(count)
    size = len(zeros_text(encoding, count))
    fmt = BytesFormat(encoding=encoding)
    row(f"write {encoding} {label}", size, partial(fmt.write_bytes, octets))


def refused_for_size(label: str, text: str | bytes, encoding: BytesEncoding) -> None:
    row(label, len(text), partial(BytesFormat(encoding=encoding).read_bytes, text))


def refused_at_the_end(encoding: BytesEncoding) -> None:
    _, octets, characters = ZERO[encoding]
    text = zeros_text(encoding, 16 * MIB - 16 * MIB % octets)
    text = text[:-characters] + "$" * characters
    fmt = BytesFormat(encoding=encoding)
    row(f"{encoding}, a character at the end", len(text), partial(fmt.read_bytes, text))
    row(f"{encoding}, the same, try_read", len(text), partial(fmt.try_read_bytes, text))


def refused_in_the_middle(encoding: BytesEncoding) -> None:
    text = zeros_text(encoding, 16 * MIB)
    middle = len(text) // 2 // 8 * 8
    text = text[:middle] + "=" + text[middle + 1 :]
    fmt = BytesFormat(encoding=encoding)
    try:
        fmt.read_bytes(text)
    except BytesSyntaxError as error:
        reason = error.reason
    label = f"{encoding}, a = in the middle ({reason})"
    row(label, len(text), partial(fmt.read_bytes, text))
    row(f"{encoding}, the same, try_read", len(text), partial(fmt.try_read_bytes, text))


def main() -> None:
    print(sys.version.split()[0])
    print(f"{'':46} {'characters':>13} {'time':>13} {'peak':>13}")
    for encoding in BYTES_ENCODINGS:
        reads(encoding, 16 * MIB, "16 MiB")
        writes(encoding, 16 * MIB, "16 MiB")
        reads(encoding, 128 * MIB, "128 MiB")
    print()
    print("A text refused for its size, a character of it never read")
    for encoding in BYTES_ENCODINGS:
        refused_for_size(
            f"{encoding} 16 MiB and one more", zeros_text(encoding, 16 * MIB + 1), encoding
        )
    refused_for_size("base64, a text of 1 GiB", "A" * (1 << 30), "base64")
    refused_for_size("base64, 100 million of one beyond ASCII", "\u00e9" * 100_000_000, "base64")
    refused_for_size("base64, the same as octets", ("\u00e9" * 100_000_000).encode(), "base64")
    print()
    print("A text of 16 MiB refused for a character, at its end and in its middle")
    for encoding in BYTES_ENCODINGS:
        refused_at_the_end(encoding)
    for encoding in BYTES_ENCODINGS:
        refused_in_the_middle(encoding)


if __name__ == "__main__":
    main()
