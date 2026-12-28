"""
The format as a caller meets it: a refusal of its own and what it is handed, the quiet reads that
make no exception, the write rule, the reads of octets, and a binding made by shape alone.
"""

import inspect
import pickle
import random
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import FrameType
from typing import Any, get_type_hints

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesFormat,
    BytesSyntaxError,
)
from tests import FORMATS, LONE, STANDARD

_LIBRARY = str(Path(BytesFormat.__init__.__code__.co_filename).parent)


class Caught(Exception):
    """A caller's own refusal, which holds what it was handed."""

    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class Refusal:
    """A refusal of the caller's, read or write, answering its exception with all it is handed."""

    def __init__(self) -> None:
        self.calls = 0

    def syntax(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("syntax", *handed)

    def length(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("length", *handed)


def _caught(call: Callable[[], object]) -> tuple[object, ...]:
    with pytest.raises(Caught) as caught:
        call()
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    return caught.value.handed


def _reads(fmt: BytesFormat) -> list[Callable[..., object]]:
    return [
        fmt.read,
        fmt.read_str,
        lambda text, *rest: fmt.read_value(text, bytearray, *rest),
    ]


def test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why() -> None:
    reader = Refusal()
    fmt = BytesFormat(max_length=6, read_refusal=reader)
    text = "\U0001f600TW$u"
    octets = bytearray(text.encode())
    for read in _reads(fmt):
        handed = _caught(lambda read=read: read(text, 1))  # type: ignore[misc]
        assert handed[0] == "syntax"
        assert handed[1] is text
        assert handed[2:] == (1, 5, fmt, "CHARACTER", 3)
        handed = _caught(lambda read=read: read(octets, 4))  # type: ignore[misc]
        assert handed[1] is octets
        assert handed[2:] == (4, 8, fmt, "CHARACTER", 6)
        handed = _caught(lambda read=read: read("TWFuTWFuTWFu", 0, 99))  # type: ignore[misc]
        assert handed == ("length", "TWFuTWFuTWFu", 0, 12, fmt, "MAX_LENGTH", 9, 6)
        # Octets beyond ASCII are counted in characters, and the range is of octets.
        view = memoryview("\U000000e9".encode() * 12)
        handed = _caught(lambda read=read, view=view: read(view))  # type: ignore[misc]
        assert handed[1] is view
        assert handed[2:] == (0, 24, fmt, "MAX_LENGTH", 9, 6)
        handed = _caught(lambda read=read: read("TWF"))  # type: ignore[misc]
        assert handed == ("syntax", "TWF", 0, 3, fmt, "LENGTH", None)
    assert reader.calls == 15


def test_a_read_refusal_of_a_minimum_is_handed_the_count_and_the_bound() -> None:
    fmt = BytesFormat(encoding="base16", min_length=4, read_refusal=Refusal())
    assert _caught(lambda: fmt.read("00\U0001f600")) == (
        "length",
        "00\U0001f600",
        0,
        3,
        fmt,
        "MIN_LENGTH",
        1,
        4,
    )


def test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception() -> None:
    reader, writer = Refusal(), Refusal()
    texts: list[str | bytes] = [
        "TWFuT",
        "TW$u",
        "TWFu" * 9000 + "TW$u",
        f"TWF{LONE}",
        "T===",
        "TWFuTQ=A",
        b"TW$u",
        b"TW\xc3\xa9",
        b"\xed\xa0\x80A",
        b"A" * 60_001,
    ]
    for encoding in BYTES_ENCODINGS:
        options: list[dict[str, Any]] = [{}, {"max_length": 8}, {"length": 2}]
        if encoding.startswith("base64"):
            options.append({"allow_missing_padding": True, "max_length": 9})
        for chosen in options:
            fmt = BytesFormat(
                encoding=encoding, read_refusal=reader, write_refusal=writer, **chosen
            )
            for text in texts:
                with _no_exception_raised():
                    assert fmt.try_read(text) is None
                    assert fmt.try_read_str(text) is None
                    assert fmt.try_read_value(text, bytes) is None
                    assert fmt.is_valid(text) is False
                    if isinstance(text, str):
                        assert fmt.is_writable_str(text) is False
            with _no_exception_raised():
                # Each option refuses 9,000 octets, and none refuses 16 MiB and one more.
                assert fmt.is_writable(b"x" * 9000) is not bool(chosen)
                assert fmt.is_writable_value(bytearray(16 * 1024 * 1024 + 1)) is False
    assert (reader.calls, writer.calls) == (0, 0)


@contextmanager
def _no_exception_raised() -> Iterator[None]:
    # Every exception raised in a frame of Python is an event of the tracer, caught or not. The
    # frames held are this library's.
    raised: list[str] = []

    def trace(frame: FrameType, event: str, argument: Any) -> Any:
        if event == "exception" and _LIBRARY in frame.f_code.co_filename:
            raised.append(f"{argument[0].__name__} in {frame.f_code.co_name}")
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(before)
    assert raised == []


def test_a_wrong_type_still_raises_from_a_quiet_read() -> None:
    for read in (STANDARD.try_read, STANDARD.try_read_str, STANDARD.is_valid):
        with pytest.raises(TypeError):
            read(["TWFu"])  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            read("TWFu", 1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        STANDARD.is_writable("TWFu")  # type: ignore[arg-type]


def test_a_write_refusal_is_handed_text_and_never_the_octets() -> None:
    writer = Refusal()
    fmt = BytesFormat(max_length=4, write_refusal=writer)
    assert _caught(lambda: fmt.write_str("TW$u")) == ("syntax", "TW$u", fmt, "CHARACTER", 2)
    assert _caught(lambda: fmt.write_str("TWF")) == ("syntax", "TWF", fmt, "LENGTH", None)
    text = "TWFuTWFu"
    assert _caught(lambda: fmt.write_str(text)) == ("length", fmt, "MAX_LENGTH", 6, 4)
    assert _caught(lambda: fmt.write(b"secret")) == ("length", fmt, "MAX_LENGTH", 6, 4)
    assert _caught(lambda: fmt.write_value(bytearray(5))) == ("length", fmt, "MAX_LENGTH", 5, 4)
    least = BytesFormat(encoding="base32", min_length=8, write_refusal=writer)
    assert _caught(lambda: least.write(b"")) == ("length", least, "MIN_LENGTH", 0, 8)
    assert writer.calls == 6


def test_the_librarys_refusals_hold_nothing_of_what_they_are_handed() -> None:
    secret = "SECRET$\U0001f600"
    for call in (
        lambda: STANDARD.read(secret),
        lambda: STANDARD.read(secret.encode()),
        lambda: BytesFormat(max_length=3).read(secret),
        lambda: STANDARD.write_str(secret),
        lambda: BytesFormat(max_length=3).write(b"SECRET"),
        lambda: BytesFormat(max_length=3).write_str(secret),
    ):
        with pytest.raises((BytesSyntaxError, BytesConstraintError)) as caught:
            call()
        error = caught.value
        assert type(error) in {BytesSyntaxError, BytesConstraintError}
        assert "SECRET" not in str(error)
        assert "SECRET" not in repr(error.args)
        assert all(type(arg) in {str, int, type(None)} for arg in error.args)
        assert error.__context__ is None
        assert error.__cause__ is None
        assert "SECRET" not in repr(vars(error))
    # The library's refusal ignores what it is handed but the size of a length: the same error
    # for any text.
    read = BytesFormat.DEFAULT_READ_REFUSAL
    one = read.syntax("TW$u", 0, 4, STANDARD, "CHARACTER", 2)
    two = read.syntax(b"other", 1, 3, FORMATS["base64url"], "CHARACTER", 2)
    assert one.args[1:] == two.args[1:] == ("CHARACTER", 2)
    assert one.args[0] == "the character at index 2 is not of the base64 alphabet"
    assert read.length(b"x", 0, 1, STANDARD, "LENGTH", 3, 4).args == (
        "the text holds 3 octets, and length is 4",
        "LENGTH",
        3,
        4,
    )
    write = BytesFormat.DEFAULT_WRITE_REFUSAL
    assert write.length(STANDARD, "MAX_LENGTH", 9, 4).args == (
        "there are 9 octets to write, more than max_length 4",
        "MAX_LENGTH",
        9,
        4,
    )
    assert write.syntax("TW$u", STANDARD, "CHARACTER", 2).args == one.args


def test_a_refused_write_answers_nothing_and_a_written_text_reads_back() -> None:
    random_ = random.Random(11)
    checked = 0
    for _ in range(20_000):
        octets = random_.randbytes(random_.randrange(0, 12))
        encoding = random_.choice(BYTES_ENCODINGS)
        most = random_.choice([None, 0, 3, 8, 20])
        least = random_.choice([None, 0, 2, 5])
        exact = random_.choice([None, None, len(octets), 4])
        missing = encoding.startswith("base64") and random_.random() < 0.5
        try:
            fmt = BytesFormat(
                encoding=encoding,
                max_length=most,
                min_length=least,
                length=exact,
                allow_missing_padding=missing,
            )
        except ValueError:
            continue
        writable = fmt.is_writable(octets)
        try:
            written = fmt.write(octets)
        except BytesConstraintError:
            assert not writable
            assert not fmt.is_writable_value(octets)
            continue
        assert writable
        checked += 1
        # What a format writes, it reads back to the same octets, through every read.
        assert fmt.read(written) == octets
        assert fmt.write_value(octets) == written
        assert fmt.read_str(written) == fmt.write_str(written) == written
        assert fmt.read_value(written, bytearray) == bytearray(octets)
        assert fmt.read(written.encode()) == octets
        assert fmt.read(bytearray(written.encode())) == octets
    assert checked > 5_000


def test_what_a_format_reads_it_writes_as_given_and_its_octets_to_the_same_octets() -> None:
    random_ = random.Random(12)
    pieces = ["TWFu", "TQ==", "TWE=", "AA", "A", "=", "$", "\U000000e9", "-_", "+/", "QQ"]
    read = 0
    for _ in range(20_000):
        text = "".join(random_.choice(pieces) for _ in range(random_.randrange(0, 5)))
        encoding: Any = random_.choice(["base64", "base64url"])
        missing = random_.random() < 0.5
        least = random_.choice([None, 0, 2, 4])
        fmt = BytesFormat(
            encoding=encoding, min_length=least, max_length=30, allow_missing_padding=missing
        )
        octets = fmt.try_read(text)
        if octets is None:
            assert not fmt.is_writable_str(text)
            continue
        read += 1
        # The text as read is written as given, under every option.
        assert fmt.write_str(text) == text
        # Its octets are written to a text the format reads to them: padded, which a text read
        # under missing padding may not be, and which is no longer.
        written = fmt.write(octets)
        assert fmt.read(written) == octets
        assert len(written) >= len(text) or not missing
    assert read > 2_000


def test_a_value_function_is_called_once_after_the_text_is_judged_and_never_answers_none() -> None:
    calls: list[object] = []

    def value(octets: bytes) -> int:
        calls.append(octets)
        return len(octets)

    assert STANDARD.read_value("TWFu", value) == 3
    assert calls == [b"Man"]
    assert type(calls[0]) is bytes
    calls.clear()
    with pytest.raises(BytesSyntaxError):
        STANDARD.read_value("TW$u", value)
    assert STANDARD.try_read_value("TW$u", value) is None
    assert STANDARD.try_read_value(b"TW$u", value) is None
    assert calls == []
    # The empty text is no refusal, and is handed the empty octets.
    assert STANDARD.read_value("", value) == 0
    assert calls == [b""]
    # A value function that answers None breaks its type, and is held to it at run time.
    nothing: Any = lambda octets: None  # noqa: E731
    reads: list[Callable[..., object]] = [STANDARD.read_value, STANDARD.try_read_value]
    for read in reads:
        with pytest.raises(TypeError, match=r"^the value function answered None"):
            read("TWFu", nothing)
        with pytest.raises(TypeError, match=r"^the value function answered None"):
            read(b"", nothing)


def test_octets_are_read_in_place_and_a_bytearray_is_let_go() -> None:
    buffer = bytearray(b"xxTWFuy$")
    assert STANDARD.read(buffer, 2, 6) == b"Man"
    assert STANDARD.read_str(memoryview(buffer), 2, 6) == "TWFu"
    assert type(STANDARD.read_str(buffer, 2, 6)) is str
    # No view of it is held after a read, a refused one among them.
    with pytest.raises(BytesSyntaxError):
        STANDARD.read(buffer)
    assert STANDARD.try_read(buffer) is None
    buffer.extend(b"more")
    del buffer[:]
    # Nor after a read that raises from within, while its error and the error's frames are held.
    buffer.extend(b"TWFu")
    with pytest.raises(TypeError) as caught_type:
        STANDARD.read(buffer, 1.5)  # type: ignore[arg-type]
    held = caught_type.value
    buffer.extend(b"more")
    del buffer[:]
    assert held.__traceback__ is not None
    # Nor by a value function, which is handed bytes of its own.
    buffer.extend(b"TWFu")
    kept: list[bytes] = []

    def keep(octets: bytes) -> bytes:
        kept.append(octets)
        return octets

    STANDARD.read_value(buffer, keep)
    buffer.extend(b"more")
    del buffer[:]
    assert kept == [b"Man"]


def test_a_write_and_its_check_let_a_bytearray_go_a_refused_write_among_them() -> None:
    buffer = bytearray(b"ab")
    refusing = BytesFormat(length=1)
    # A refused write, while its error and the error's frames are held.
    for write in (refusing.write, refusing.write_value):
        with pytest.raises(BytesConstraintError) as caught:
            write(buffer)
        held = caught.value
        buffer.extend(b"x")
        del buffer[2:]
        assert held.__traceback__ is not None
    # A check of a write, refused or not, and a write.
    for check in (refusing.is_writable, refusing.is_writable_value, STANDARD.is_writable):
        check(buffer)
        buffer.extend(b"x")
        del buffer[2:]
    assert STANDARD.write(buffer) == "YWI="
    buffer.extend(b"x")
    assert bytes(buffer) == b"abx"


def test_octets_beyond_ascii_are_refused_at_their_first_octet_and_counted_as_utf_8() -> None:
    with pytest.raises(BytesSyntaxError) as caught:
        STANDARD.read("TW\U000000e9u".encode())
    assert (caught.value.reason, caught.value.index) == ("CHARACTER", 2)
    # Five octets that decode to four characters: a whole quantum, so refused for a character.
    with pytest.raises(BytesSyntaxError) as caught:
        STANDARD.read("\U000000e9AAA".encode())
    assert (caught.value.reason, caught.value.index) == ("CHARACTER", 0)
    # Under the option a last quantum of one character is refused for its length.
    missing = BytesFormat(allow_missing_padding=True)
    with pytest.raises(BytesSyntaxError) as caught:
        missing.read("TWFu\U000000e9".encode())
    assert (caught.value.reason, caught.value.index) == ("LENGTH", None)
    with pytest.raises(BytesSyntaxError) as caught:
        missing.read("TWFu\U000000e9A".encode())
    assert (caught.value.reason, caught.value.index) == ("CHARACTER", 4)


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("TWFu", b"Man"),
        ("TWE", b"Ma"),
        ("TWE=", b"Ma"),
        ("TQ", b"M"),
        ("TQ=", b"M"),
        ("TQ==", b"M"),
        ("", b""),
        ("TWFuTWE", b"ManMa"),
        ("TWFuTQ=", b"ManM"),
        ("TWFu=", ("PADDING", 4)),
        ("TWFuT=", ("PADDING", 5)),
        ("TWFuTQ===", ("TRAILING", 8)),
        ("TWFuTQ=A", ("PADDING", 6)),
        ("TWFuTWE==", ("TRAILING", 8)),
        ("TWFuTWE=TWFu", ("TRAILING", 8)),
        ("TWFu$", ("LENGTH", None)),
        ("TWFuT", ("LENGTH", None)),
        ("TWFu$=", ("CHARACTER", 4)),
        ("$WFuTQ", ("CHARACTER", 0)),
        ("T", ("LENGTH", None)),
        ("=", ("PADDING", 0)),
    ],
)
def test_missing_padding_reads_a_short_last_quantum_as_the_hub_states(
    text: str, answer: bytes | tuple[str, int | None]
) -> None:
    for encoding in ("base64", "base64url"):
        fmt = BytesFormat(encoding=encoding, allow_missing_padding=True)
        for given in (text, text.encode(), "\U0001f600" + text):
            start = 1 if given != text and isinstance(given, str) else 0
            if isinstance(answer, bytes):
                assert fmt.read(given, start) == answer
                continue
            with pytest.raises(BytesSyntaxError) as caught:
                fmt.read(given, start)
            index = answer[1]
            assert (caught.value.reason, caught.value.index) == (
                answer[0],
                None if index is None else index + start,
            )
        # A write pads, always.
        if isinstance(answer, bytes):
            assert fmt.write(answer) == FORMATS[encoding].write(answer)


def test_a_format_is_shared_between_threads() -> None:
    fmt = BytesFormat(encoding="base32", max_length=64)
    texts = [fmt.write(bytes([n]) * (n % 40)) for n in range(200)]
    errors: list[BaseException] = []

    def work() -> None:
        try:
            for text in texts * 20:
                octets = fmt.read(text)
                assert fmt.write(octets) == text
                assert fmt.read(text.encode()) == octets
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []


def test_a_format_of_the_callers_refusals_compares_and_pickles_by_them() -> None:
    reader = Refusal()
    fmt = BytesFormat(read_refusal=reader)
    assert fmt == BytesFormat(read_refusal=reader)
    assert fmt != BytesFormat(read_refusal=Refusal())
    assert fmt != STANDARD
    assert repr(fmt).startswith("BytesFormat(read_refusal=<")
    # The library's own are the format of none.
    assert (
        BytesFormat(
            read_refusal=BytesFormat.DEFAULT_READ_REFUSAL,
            write_refusal=BytesFormat.DEFAULT_WRITE_REFUSAL,
        )
        == STANDARD
    )
    assert pickle.loads(pickle.dumps(STANDARD)) == STANDARD
    # And a write refusal of the caller's, as the read's is.
    writer = Refusal()
    written = BytesFormat(write_refusal=writer)
    assert written == BytesFormat(write_refusal=writer)
    assert hash(written) == hash(BytesFormat(write_refusal=writer))
    assert written != BytesFormat(write_refusal=Refusal())
    assert written != STANDARD
    assert written != fmt
    assert len({STANDARD, written, BytesFormat(write_refusal=writer)}) == 2
    assert repr(written).startswith("BytesFormat(write_refusal=<")
    assert BytesFormat(read_refusal=reader, write_refusal=writer) != fmt
    with pytest.raises(TypeError, match="read_refusal has no method syntax"):
        BytesFormat(read_refusal=object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="write_refusal has no method syntax"):
        BytesFormat(write_refusal=3)  # type: ignore[arg-type]


# A caller that binds a field's type to one read and one write, by shape and with no table of
# names, as a serializer of a schema would.


def _bindings(fmt: BytesFormat) -> dict[str, tuple[Callable[..., Any], Callable[..., Any]]]:
    """For each type a read answers, the one read of a text and the one write of that type."""
    reads: dict[Any, list[Callable[..., Any]]] = {}
    writes: dict[Any, list[Callable[..., Any]]] = {}
    for name, member in inspect.getmembers(fmt, inspect.ismethod):
        if name.startswith("_"):
            continue
        hints = get_type_hints(member)
        parameters = list(inspect.signature(member).parameters.values())
        answer = hints.get("return")
        # A quiet read answers a union with None, and the check a bool: neither is a read bound.
        shape = [p.name for p in parameters] == ["text", "pos", "endpos"]
        if shape and answer is not bool and not getattr(answer, "__args__", None):
            reads.setdefault(answer, []).append(member)
        if (
            len(parameters) == 1
            and answer is str
            and parameters[0].kind is parameters[0].POSITIONAL_ONLY
        ):
            written = hints[parameters[0].name]
            # The write of octets takes any of the three, which binds the read of ``bytes``.
            if written is not str:
                written = bytes if bytes in getattr(written, "__args__", ()) else written
            if name in {"write_value"}:
                continue
            writes.setdefault(written, []).append(member)
    assert all(len(found) == 1 for found in [*reads.values(), *writes.values()]), (reads, writes)
    return {answer.__name__: (found[0], writes[answer][0]) for answer, found in reads.items()}


class Blob:
    """A type of the caller's own, which binds through the value function and the write."""

    def __init__(self, octets: bytes) -> None:
        self.octets = octets

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Blob) and other.octets == self.octets

    def __hash__(self) -> int:
        return hash(self.octets)


def test_a_caller_binds_each_type_by_shape() -> None:
    for fmt in (STANDARD, FORMATS["base32"], BytesFormat(allow_missing_padding=True)):
        bound = _bindings(fmt)
        assert sorted(bound) == ["bytes", "str"]
        read, write = bound["bytes"]
        octets = read(fmt.write(b"Man"))
        assert write(octets) == fmt.write(b"Man")
        read_str, write_str = bound["str"]
        text = fmt.write(b"a")
        assert write_str(read_str(text)) == text

        # The caller's own type, through the value function inserted when the binding is made.
        def read_blob(text: str, fmt: BytesFormat = fmt) -> Blob:
            return fmt.read_value(text, Blob)

        def write_blob(blob: Blob, fmt: BytesFormat = fmt) -> str:
            return fmt.write_value(blob.octets)

        blob = read_blob(fmt.write(b"\x00\xff"))
        assert blob == Blob(b"\x00\xff")
        assert read_blob(write_blob(blob)) == blob
