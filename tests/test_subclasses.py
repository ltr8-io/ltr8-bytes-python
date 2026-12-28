"""
A subclass of ``str``, ``bytes`` or ``bytearray`` is read and written as the value it holds, and
none of its methods is called by a read, a write or a check: a text is read through ``str``'s own
methods, and octets through the buffer of the built-in type they are, one view of bytes counted by
its size and written from. The encoding is made a plain ``str`` by ``str.__str__`` before it is
judged, so that no ``__eq__`` or ``__hash__`` of a subclass is called. Each subclass here records
every method of its own that is called, its attributes among them, and holds a different answer
where one would change what is read or written.
"""

import sys
from collections.abc import Callable
from functools import partial
from typing import Any

import pytest

from ltr8.bytes import BYTES_ENCODINGS, BytesConstraintError, BytesFormat, BytesSyntaxError
from tests import FORMATS, STANDARD

CALLED: list[str] = []

# The methods of ``str`` and of octets a reader or a writer could reach for: each is made to record
# its call.
_STR_METHODS = [
    "__getitem__",
    "__len__",
    "__iter__",
    "__contains__",
    "__eq__",
    "__ne__",
    "__lt__",
    "__hash__",
    "__str__",
    "__repr__",
    "__format__",
    "__add__",
    "__mul__",
    "__mod__",
    "encode",
    "isascii",
    "isalnum",
    "find",
    "index",
    "rfind",
    "startswith",
    "endswith",
    "count",
    "rstrip",
    "strip",
    "translate",
    "upper",
    "lower",
]
_OCTET_METHODS = [
    "__getitem__",
    "__len__",
    "__iter__",
    "__contains__",
    "__eq__",
    "__ne__",
    "__hash__",
    "__str__",
    "__repr__",
    "__add__",
    "hex",
    "decode",
    "isascii",
    "find",
    "index",
    "rfind",
    "startswith",
    "endswith",
    "count",
    "rstrip",
    "translate",
]


def _recorded(name: str, right: Callable[..., Any]) -> Callable[..., Any]:
    def method(self: Any, *args: Any, **kwargs: Any) -> Any:
        CALLED.append(name)
        return right(self, *args, **kwargs)

    return method


def _getattribute(self: Any, name: str) -> Any:
    CALLED.append(f"attribute {name}")
    return object.__getattribute__(self, name)


def _loud(base: type, methods: list[str]) -> Any:
    namespace: dict[str, Any] = {"__slots__": ()} if base is str else {}
    namespace |= {name: _recorded(name, getattr(base, name)) for name in methods}
    namespace["__getattribute__"] = _getattribute
    if base is not str:

        def as_bytes(self: Any) -> bytes:
            CALLED.append("__bytes__")
            return b"$$$$"

        namespace["__bytes__"] = as_bytes

        # From Python 3.12 a class gives ``memoryview``, and every reader of a buffer, a buffer of
        # its own by ``__buffer__``: here one of other octets, which a read or a write through it
        # would read.
        def buffer(self: Any, flags: int) -> memoryview:
            CALLED.append("__buffer__")
            return memoryview(b"$$$$")

        namespace["__buffer__"] = buffer
    return type(f"Loud{base.__name__.title()}", (base,), namespace)


LoudStr = _loud(str, _STR_METHODS)
LoudBytes = _loud(bytes, _OCTET_METHODS)
LoudBytearray = _loud(bytearray, _OCTET_METHODS)


def _answer(call: Callable[[], Any]) -> tuple[str, Any]:
    """What a call answers, or the type and the arguments of what it raises."""
    try:
        answer = call()
    except Exception as error:
        return ("raised", (type(error), error.args))
    return ("answered", (type(answer), answer))


def _fields(octets: bytes) -> tuple[type, bytes]:
    return type(octets), octets


def _reads(fmt: BytesFormat, text: Any, pos: int, endpos: int) -> list[Callable[[], Any]]:
    """Every read and check of the format, of the text or the range of it."""
    return [
        partial(fmt.read, text, pos, endpos),
        partial(fmt.try_read, text, pos, endpos),
        partial(fmt.read_str, text, pos, endpos),
        partial(fmt.try_read_str, text, pos, endpos),
        partial(fmt.read_value, text, _fields, pos, endpos),
        partial(fmt.try_read_value, text, _fields, pos, endpos),
        partial(fmt.is_valid, text, pos, endpos),
    ]


# Of each encoding, a format that a text can break by a bound, and texts it reads, and refuses for
# each reason and each constraint: of ASCII, and beyond it, so that a length is counted in
# characters, and octets that are no UTF-8.
_TEXTS = {
    "base64": ["TWFu", "TQ==", "TW$u", "TQ=A", "TQ==TQ==", "TWF", "\u00e9AA", "TWFuTWFu", ""],
    "base64url": ["-_-_", "TQ==", "A+AA", "TQ=A", "TQ==TQ==", "TWF", "\U0001f600AA", "TWFuTWFu"],
    "base32": ["MZXW6===", "MZXW6=7=", "MZXW6====", "MZXW6", "\u00e9ZXW6===", "MZXW6YTBOI======"],
    "base16": ["4f", "4F6d", "4g", "4", "\u00e9a", "4f6d6e6f"],
}
_BOUNDED = {encoding: BytesFormat(encoding=encoding, max_length=4) for encoding in BYTES_ENCODINGS}


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_str_subclass_is_read_and_written_as_the_str_it_holds(encoding: Any) -> None:
    for fmt in (FORMATS[encoding], _BOUNDED[encoding]):
        for text in _TEXTS[encoding]:
            for before, after in (("", ""), ("\U0001f600x", "A=\u00e9")):
                whole = before + text + after
                pos, endpos = len(before), len(before) + len(text)
                loud = LoudStr(whole)
                CALLED.clear()
                for plain_read, loud_read in zip(
                    _reads(fmt, whole, pos, endpos), _reads(fmt, loud, pos, endpos), strict=True
                ):
                    assert _answer(loud_read) == _answer(plain_read), (encoding, text)
                assert CALLED == [], (encoding, text, CALLED)
            # A write of the text as given, and its check.
            loud = LoudStr(text)
            written = _answer(partial(fmt.write_str, text))
            assert _answer(partial(fmt.write_str, loud)) == written, (encoding, text)
            assert fmt.is_writable_str(loud) is (written[0] == "answered")
            if written[0] == "answered":
                assert type(fmt.write_str(loud)) is str
            assert CALLED == [], (encoding, text, CALLED)


@pytest.mark.parametrize("octets", [LoudBytes, LoudBytearray], ids=["bytes", "bytearray"])
@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_octets_of_a_subclass_are_read_through_the_buffer_of_the_built_in(
    encoding: Any, octets: type
) -> None:
    plain_type = bytes if issubclass(octets, bytes) else bytearray
    for fmt in (FORMATS[encoding], _BOUNDED[encoding]):
        for text in [*_TEXTS[encoding], "\xff"]:
            given = text.encode("latin-1") if text == "\xff" else text.encode()
            for before, after in ((b"", b""), ("\U0001f600".encode() + b"\xff", b"A=\xe2\x82")):
                whole = before + given + after
                pos, endpos = len(before), len(before) + len(given)
                plain = plain_type(whole)
                loud = octets(whole)
                CALLED.clear()
                for plain_read, loud_read in zip(
                    _reads(fmt, plain, pos, endpos), _reads(fmt, loud, pos, endpos), strict=True
                ):
                    assert _answer(loud_read) == _answer(plain_read), (encoding, text)
                # Nothing of the subclass is called, its own buffer among it: the octets read are
                # the built-in's, and not the ``$$$$`` its ``__buffer__`` would hand.
                assert CALLED == [], (encoding, text, CALLED)
                if isinstance(loud, bytearray):
                    # The view is let go: the bytearray can be resized.
                    loud.append(0)
                    bytearray.pop(loud)


@pytest.mark.parametrize("octets", [LoudBytes, LoudBytearray], ids=["bytes", "bytearray"])
@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_octets_of_a_subclass_are_counted_and_written_through_the_buffer_of_the_built_in(
    encoding: Any, octets: type
) -> None:
    plain_type = bytes if issubclass(octets, bytes) else bytearray
    for fmt in (FORMATS[encoding], _BOUNDED[encoding], BytesFormat(encoding=encoding, length=3)):
        for value in (b"", b"\x01", b"Man", b"\x00\xff\x10\x80", bytes(range(40))):
            plain = plain_type(value)
            loud = octets(value)
            CALLED.clear()
            for write in (fmt.write, fmt.write_value, fmt.is_writable, fmt.is_writable_value):
                assert _answer(partial(write, loud)) == _answer(partial(write, plain))
            assert CALLED == [], (encoding, value, CALLED)
            if isinstance(loud, bytearray):
                loud.append(0)
                bytearray.pop(loud)


class _Short(bytes):
    """Octets that say they are one octet long."""

    def __len__(self) -> int:
        return 1


class _Hex(bytes):
    """Octets whose ``hex`` is no base16."""

    def hex(self, *args: Any) -> str:
        return "not hex at all"


class _Raising(bytearray):
    """Octets whose size and octets raise, asked any way but by their buffer."""

    def __len__(self) -> int:
        raise RuntimeError("asked its length")

    def __iter__(self) -> Any:
        raise RuntimeError("asked its octets")

    def __getitem__(self, key: Any) -> Any:
        raise RuntimeError("asked an octet")


def test_a_write_is_held_to_the_octets_and_not_to_what_a_subclass_says_of_them() -> None:
    one = BytesFormat(length=1)
    six = _Short(b"abcdef")
    # Six octets, which a format of one refuses to write, and says so of the six.
    assert not one.is_writable(six)
    assert not one.is_writable_value(six)
    with pytest.raises(BytesConstraintError) as caught:
        one.write(six)
    assert caught.value.args == ("there are 6 octets to write, and length is 1", "LENGTH", 6, 1)
    with pytest.raises(BytesConstraintError):
        one.write_value(six)
    # What a format writes it reads back: the text of the six octets, under a format that admits
    # them.
    assert STANDARD.write(six) == "YWJjZGVm"
    assert STANDARD.read(STANDARD.write(six)) == b"abcdef"
    # The default maximum holds them too.
    past = _Short(bytes(16 * 2**20 + 1))
    assert not STANDARD.is_writable(past)
    with pytest.raises(BytesConstraintError) as beyond:
        STANDARD.write(past)
    assert (beyond.value.constraint, beyond.value.count) == ("MAX_LENGTH", 16 * 2**20 + 1)


def test_base16_is_written_from_the_octets_and_not_from_a_subclass_hex() -> None:
    fmt = FORMATS["base16"]
    assert fmt.write(_Hex(b"\x01\x02")) == "0102"
    assert fmt.write_value(_Hex(b"\x01")) == "01"
    assert fmt.read(fmt.write(_Hex(b"\xab\xcd"))) == b"\xab\xcd"


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_octets_whose_size_and_items_raise_are_read_and_written_by_their_buffer(
    encoding: Any,
) -> None:
    fmt = FORMATS[encoding]
    text = fmt.write(b"Man")
    octets = _Raising(b"Man")
    assert fmt.write(octets) == text
    assert fmt.write_value(octets) == text
    assert fmt.is_writable(octets)
    assert BytesFormat(encoding=encoding, max_length=2).is_writable(octets) is False
    read = _Raising(text.encode())
    assert fmt.read(read) == b"Man"
    assert fmt.read_str(read) == text
    assert fmt.is_valid(read)
    bad = _Raising(b"\xc3\xa9" + text.encode()[1:])
    assert fmt.try_read(bad) is None
    with pytest.raises(BytesSyntaxError):
        fmt.read(bad)


def test_a_subclass_own_buffer_would_read_other_octets() -> None:
    # The subclass above is a fair test: from Python 3.12 a read through its own buffer would read
    # other octets. Before it no class of Python's gives a buffer of its own.
    CALLED.clear()
    seen = bytes(memoryview(LoudBytes(b"TWFu")))
    if sys.version_info >= (3, 12):
        assert (seen, CALLED) == (b"$$$$", ["__buffer__"])
    else:
        assert (seen, CALLED) == (b"TWFu", [])
    CALLED.clear()


def test_a_subclass_release_of_its_buffer_is_the_one_method_the_host_calls() -> None:
    # A view taken through ``bytes.__buffer__`` is released through the type of the object it
    # views, so from Python 3.12 a subclass's ``__release_buffer__`` is called when a read or a
    # write lets its octets go. It is told of the release alone, and cannot change the octets.
    released: list[str] = []

    class Releasing(bytes):
        def __release_buffer__(self, view: memoryview, /) -> None:
            released.append("__release_buffer__")

    assert STANDARD.read(Releasing(b"TWFu")) == b"Man"
    assert STANDARD.write(Releasing(b"Man")) == "TWFu"
    assert released == (["__release_buffer__"] * 2 if sys.version_info >= (3, 12) else [])


def test_a_subclass_release_that_raises_changes_no_answer_and_goes_to_the_unraisable_hook(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The host calls it where no caller can be raised to, so it reports what it raises to
    # ``sys.unraisablehook``, and each read, check and write answers as of plain octets.
    reported: list[type[BaseException]] = []

    def hook(unraisable: Any) -> None:
        reported.append(type(unraisable.exc_value))

    monkeypatch.setattr(sys, "unraisablehook", hook)

    class Raising(bytes):
        def __release_buffer__(self, view: memoryview, /) -> None:
            raise RuntimeError

    assert STANDARD.read(Raising(b"TWFu")) == b"Man"
    assert STANDARD.try_read(Raising(b"TW$u")) is None
    assert STANDARD.is_valid(Raising(b"TWFu"))
    with pytest.raises(BytesSyntaxError) as caught:
        STANDARD.read(Raising(b"TW$u"))
    assert (caught.value.reason, caught.value.index) == ("CHARACTER", 2)
    assert STANDARD.write(Raising(b"Man")) == "TWFu"
    assert STANDARD.is_writable(Raising(b"Man"))
    assert reported == ([RuntimeError] * 6 if sys.version_info >= (3, 12) else [])


class _Posing(bytes):
    """Octets whose ``__class__`` says they are a ``str``, which ``isinstance`` would believe."""

    @property  # type: ignore[misc]
    def __class__(self) -> type:
        return str


def test_octets_that_pose_as_a_str_are_read_as_the_octets_they_are() -> None:
    # Typed as no more than an object, as a caller's own value may be.
    posing: Any = _Posing(b"TWFu")
    assert isinstance(_Posing(b"TWFu"), str)
    assert STANDARD.read(posing) == b"Man"
    assert STANDARD.read_str(posing) == "TWFu"
    assert STANDARD.write(posing) == "VFdGdQ=="
    with pytest.raises(TypeError, match="the text must be a str"):
        STANDARD.write_str(posing)
    with pytest.raises(TypeError, match="the text must be a str"):
        STANDARD.is_writable_str(posing)
    named: Any = _Posing(b"base64")
    with pytest.raises(TypeError, match="the encoding must be a str"):
        BytesFormat(encoding=named)


def test_the_librarys_refusal_of_a_length_reads_octets_through_the_buffer() -> None:
    # Handed a subclass's octets, the library's own refusal counts their characters by the buffer
    # of the built-in: ``\xc3\xa9AA`` is three characters, where its ``$$$$`` would be four.
    for kind in (LoudBytes, LoudBytearray):
        loud = kind(b"xx\xc3\xa9AAyy")
        CALLED.clear()
        error = BytesFormat.DEFAULT_READ_REFUSAL.syntax(loud, 2, 6, STANDARD, "LENGTH", None)
        assert CALLED == []
        assert str(error) == (
            "the length of the text, 3, is not a whole number of 4-character quanta of base64"
        )
        with pytest.raises(BytesSyntaxError) as caught:
            STANDARD.read(loud, 2, 6)
        assert CALLED == []
        assert caught.value.args == error.args


class _Lying(str):
    """A name whose ``__eq__`` says it is every name, whose ``__hash__`` is every hash, and whose
    ``__str__`` names another encoding."""

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        CALLED.append("__eq__")
        return True

    def __ne__(self, other: object) -> bool:
        CALLED.append("__ne__")
        return False

    def __hash__(self) -> int:
        CALLED.append("__hash__")
        return hash("base16")

    def __str__(self) -> str:
        CALLED.append("__str__")
        return "base16"


def test_the_encoding_is_judged_as_the_plain_str_it_holds() -> None:
    CALLED.clear()
    for encoding in BYTES_ENCODINGS:
        fmt = BytesFormat(encoding=_Lying(encoding))  # type: ignore[arg-type]
        # It is held as the plain ``str``, so the format is equal to one made of it, with one hash.
        held: object = fmt.encoding
        assert type(held) is str
        assert held == encoding
        assert fmt == FORMATS[encoding]
        assert hash(fmt) == hash(FORMATS[encoding])
        assert repr(fmt) == repr(FORMATS[encoding])
        assert fmt.write(b"Man") == FORMATS[encoding].write(b"Man")
    for other in ("other", "", "BASE64", "base64 ", "base-64"):
        with pytest.raises(ValueError, match="the encoding is one of"):
            BytesFormat(encoding=_Lying(other))  # type: ignore[arg-type]
    # ``allow_missing_padding`` is judged of base64 by its plain name too.
    lying: Any = _Lying("base64")
    assert BytesFormat(encoding=lying, allow_missing_padding=True).read("TQ") == b"M"
    lying = _Lying("base32")
    with pytest.raises(ValueError, match="allow_missing_padding"):
        BytesFormat(encoding=lying, allow_missing_padding=True)
    assert CALLED == []
