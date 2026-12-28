"""The format: the reads and the writes of octets, in one encoding and under one set of options."""

import sys
from collections.abc import Callable
from functools import partial
from typing import Any, ClassVar, Protocol, TypeGuard, TypeVar, cast, final, get_args

from ltr8.unicode_units import code_point_length

from ._codec import encode
from ._errors import (
    BytesConstraintError,
    BytesEncoding,
    BytesSyntaxError,
    Constraint,
    Octets,
    Reason,
)
from ._forms import FORMS, Form, SyntaxFault, takes_missing_padding
from ._read import UPPER_BOUND, Fault, LengthFault, Options, clamp, read, read_octets

T = TypeVar("T")

_END = sys.maxsize
_ENCODINGS: tuple[BytesEncoding, ...] = get_args(BytesEncoding)
_OCTETS = "the octets must be bytes, a bytearray or a memoryview, not {}"


def _is_str(text: object) -> TypeGuard[str]:
    """
    Whether ``text`` is a ``str``, of a subclass or not, by its type: ``isinstance`` asks an
    object's ``__class__`` where its type fails, which a subclass of octets may answer itself.
    """
    return issubclass(type(text), str)


def _is_octets(text: object) -> TypeGuard[Octets]:
    """Whether ``text`` is ``bytes``, a ``bytearray`` or a ``memoryview``, by its type."""
    return issubclass(type(text), bytes | bytearray | memoryview)


def _form(encoding: object) -> Form:
    if not _is_str(encoding):
        raise TypeError(f"the encoding must be a str, not {type(encoding).__name__}")
    # A plain ``str``, made before it is looked up: by ``str``'s own hash and equality, so that no
    # ``__eq__`` or ``__hash__`` of a subclass is called.
    form = FORMS.get(str.__str__(encoding))
    if form is None:
        # What is wrong is not quoted, since it may be of any length.
        raise ValueError(f"the encoding is one of {', '.join(_ENCODINGS)}")
    return form


def _whole(name: str, given: object) -> int | None:
    if given is None:
        return None
    # A bool is an int in Python, and no number of octets. Of the type, as ``_is_str`` says.
    kind = type(given)
    if not issubclass(kind, int) or issubclass(kind, bool):
        raise TypeError(f"{name} must be an int, not {kind.__name__}")
    # A plain int, made before it is compared: an ``int`` subclass may compare as it likes, and an
    # ``IntEnum`` would otherwise be shown and pickled as itself.
    whole = int.__index__(given)  # type: ignore[arg-type]
    if whole < 0:
        raise ValueError(f"{name} is below 0")
    if whole > UPPER_BOUND:
        raise ValueError(f"{name} is above {UPPER_BOUND}, the upper bound")
    return whole


def _refusal(name: str, given: object, methods: tuple[str, ...]) -> None:
    for method in methods:
        if not callable(getattr(given, method, None)):
            raise TypeError(f"{name} has no method {method}, which a refusal answers")


# What ``memoryview`` asks of a buffer, ``inspect.BufferFlags.FULL_RO``: its format, its shape and
# its strides, read only.
_FULL_RO = 0x11C
# The buffers of the built-in types, from Python 3.12, where a class may give one of its own by
# ``__buffer__``, which ``memoryview`` and every reader of a buffer would then call. Before it no
# class of Python's can, and ``memoryview`` reads the built-in's.
_BYTES_BUFFER: Callable[[bytes, int], memoryview] | None = getattr(bytes, "__buffer__", None)
_BYTEARRAY_BUFFER: Callable[[bytearray, int], memoryview] | None = getattr(
    bytearray, "__buffer__", None
)


def _buffer(octets: Octets) -> memoryview:
    """
    A view of the octets, taken by the buffer of the built-in type they are and never through a
    subclass's methods. A ``memoryview`` has no subclass.
    """
    kind = type(octets)
    if kind is bytes or kind is bytearray or kind is memoryview or _BYTES_BUFFER is None:
        return memoryview(octets)
    if issubclass(kind, bytes):
        return _BYTES_BUFFER(octets, _FULL_RO)  # type: ignore[arg-type]
    if _BYTEARRAY_BUFFER is None:
        raise AssertionError("bytearray has a buffer where bytes has one")
    return _BYTEARRAY_BUFFER(octets, _FULL_RO)  # type: ignore[arg-type]


def _byte_view(octets: Octets) -> memoryview:
    """
    The octets of a text as one view of bytes, which the caller releases, so that a ``bytearray``
    can be resized after a read, a refused one among them. Made with no ``with``, so that a quiet
    read raises nothing, not even a generator's end.
    """
    whole = _buffer(octets)
    if not whole.c_contiguous:
        whole.release()
        raise TypeError("the octets must be one run of bytes")
    if whole.format == "B" and whole.ndim == 1:
        return whole
    if whole.itemsize != 1:
        whole.release()
        raise TypeError("the octets must be a run of bytes, not of wider items")
    view = whole.cast("B")
    whole.release()
    return view


def _written(octets: object) -> memoryview:
    """
    The octets to write as one view of bytes, which the caller releases: of a ``memoryview`` of any
    layout the bytes it holds, and of ``bytes`` or a ``bytearray`` the buffer of the built-in, so
    that a subclass's ``__len__``, ``hex`` or ``__buffer__`` is never what is counted or written.
    """
    if not _is_octets(octets):
        raise TypeError(_OCTETS.format(type(octets).__name__))
    whole = _buffer(octets)
    if whole.format == "B" and whole.ndim == 1 and whole.c_contiguous:
        return whole
    view = memoryview(whole.tobytes())
    whole.release()
    return view


def _part(text: str, start: int, end: int) -> str:
    """The range as a plain ``str``: the text itself where it is one and is all of it."""
    if start == 0 and end == str.__len__(text) and type(text) is str:
        return text
    return str.__getitem__(text, slice(start, end))


@final
class BytesFormat:
    """
    Reads octets from the text of one of RFC 4648's encodings and writes them back, under one set
    of options. It is immutable, holds nothing of a read, and may be shared between threads as
    freely as the refusals it is made with; the library's may.

    A read is strict: the alphabet and the padding of the encoding and nothing else. A space, a
    line break, a character beyond ASCII and a character of another alphabet are refused. Base32 is
    read in upper case alone, and base16 in either case. Bits beyond the last octet in a final
    character are read and dropped. A write pads always, and writes base32 in upper case and base16
    in lower case, and the bits after the last octet as zero.

    Every option but the encoding and ``allow_missing_padding`` counts octets, from the size of a
    text and before any character of it is read: its code points, less the ``=`` that end it, at the
    bits of a character. Octets are counted as the characters UTF-8 decodes them to, each maximal
    subpart of a sequence that is no UTF-8 one. A text, or octets to write, of more than 16 MiB,
    16,777,216 octets, is refused, unless ``max_length`` raises that or ``length`` sets an exact
    number, to 128 MiB, 134,217,728, at most.

    A read takes a ``str``, or octets (``bytes``, ``bytearray``, ``memoryview``) of ASCII, and
    ``pos`` and ``endpos``, as ``re.Pattern.match`` takes them, to read a part of a larger one:
    below 0 is 0, past the end is the end. An index counts code points of a ``str`` and octets of
    octets, from the start of what was given. A refused read raises what the format's
    ``read_refusal`` answers. A read whose name begins ``try_`` answers None in place of refusing,
    and ``is_valid`` a ``bool``; neither calls a refusal or makes an exception.

    A write answers the text that a read of this format reads back to the same octets, and refuses
    where that read would refuse it: octets of a number the options refuse, and a text given to
    ``write_str`` that the read refuses. A refused write raises what the format's
    ``write_refusal`` answers.

    Args:
        encoding: ``'base64'``, ``'base64url'``, ``'base32'`` or ``'base16'``: ``'base64'`` where
            it is not given.
        length: The exact number of octets, or None. With it, ``max_length`` has no default, and
            128 MiB is the most.
        min_length: The fewest octets, or None, which is 0.
        max_length: The most octets, or None: then 16 MiB, unless ``length`` is set.
        allow_missing_padding: Whether a last quantum of base64 or base64url may be short of its
            padding, as RFC 9651 and RFC 7515 write it: ``TQ`` and ``TQ=`` are read as ``TQ==``,
            and ``TWE`` as ``TWE=``. Off where it is not given, which is RFC 4648's reading. A
            last quantum of one character is still refused, for ``'LENGTH'`` where no ``=`` ends
            the text and for ``'PADDING'`` at its ``=``, and more ``=`` than complete the quantum
            for ``'TRAILING'`` at the first too many. A format of base32 or base16 is not made with
            it set.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if an option is of a wrong type, a ``bool`` for a number among them, the
            encoding is no ``str``, or a refusal lacks a method it must have.
        ValueError: if the encoding is none of the four, the options admit no number of octets,
            one being below 0 or above 128 MiB, a ``min_length`` above the ``max_length`` set or by
            default, or a ``length`` outside them, or ``allow_missing_padding`` is set for base32
            or base16.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``BytesFormat`` raises in place of the octets of a text it refuses: each
        method answers the exception, and the format raises it. It is called only where a read
        refuses, never by a quiet read or ``is_valid``, and by position. Each method is handed the
        very object the read was given, the same reference, a ``str`` or the caller's octets, and
        the range read, then the format that refused, whose options it may read back, then why.
        Nothing handed is to be kept past the call.
        """

        def syntax(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "BytesFormat",
            reason: Reason,
            index: int | None,
            /,
        ) -> Exception:
            """The exception for a range that is no text of the format's encoding: the reason, and
            its index into ``text``, not into the range, or None for ``'LENGTH'``."""
            ...

        def length(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str | Octets,
            pos: int,
            endpos: int,
            fmt: "BytesFormat",
            constraint: Constraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The exception for a range whose size says it holds ``count`` octets, which break
            ``constraint``, whose figure is ``bound``: judged before the form, so the range may be
            no text of the encoding."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``BytesFormat`` raises in place of a text it refuses: each method answers
        the exception, and the format raises it, called by position and only where a write
        refuses. Each is handed the format that refused, then why. ``syntax`` is reached by
        ``write_str`` alone and is handed the caller's own text. ``length`` is reached by every
        write, and is handed no text and nothing of the octets: the count and the bound. A write of
        octets is refused for nothing else, since every octet has a text.
        """

        def syntax(
            self, text: str, fmt: "BytesFormat", reason: Reason, index: int | None, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def length(
            self, fmt: "BytesFormat", constraint: Constraint, count: int, bound: int, /
        ) -> Exception:
            """The exception for a write of ``count`` octets, which break ``constraint``, whose
            figure is ``bound``. Of a text, the count is the octets its code points stand for."""
            ...

    STANDARD: ClassVar["BytesFormat"]
    """Base64 and no other option: RFC 4648's reading, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: a ``BytesSyntaxError`` or a ``BytesConstraintError``,
    holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write: a ``BytesSyntaxError`` or a ``BytesConstraintError``,
    holding nothing of the text or the octets."""

    __slots__ = ("_form", "_missing", "_options", "_read_refusal", "_write_refusal")

    _form: Form
    _missing: bool
    _options: Options
    _read_refusal: ReadRefusal
    _write_refusal: WriteRefusal

    def __init__(  # noqa: PLR0913 -- the options, each by keyword
        self,
        *,
        encoding: BytesEncoding = "base64",
        length: int | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        allow_missing_padding: bool = False,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        form = _form(encoding)
        options = Options(
            _whole("length", length),
            _whole("min_length", min_length) or 0,
            _whole("max_length", max_length),
        )
        if options.min_length is not None and options.min_length > options.most:
            raise ValueError("min_length is above max_length, set or by default")
        if options.length is not None:
            if options.min_length is not None and options.length < options.min_length:
                raise ValueError("length is below min_length")
            if options.max_length is not None and options.length > options.max_length:
                raise ValueError("length is above max_length")
        # Of the type, as ``_is_str`` says: no class is a subclass of ``bool``.
        if type(allow_missing_padding) is not bool:
            raise TypeError(
                f"allow_missing_padding must be a bool, not {type(allow_missing_padding).__name__}"
            )
        if allow_missing_padding and not takes_missing_padding(form):
            raise ValueError(
                f"allow_missing_padding is an option of base64 and base64url, and {form.name} "
                "does not take it"
            )
        reading = _READ if read_refusal is None else read_refusal
        writing = _WRITE if write_refusal is None else write_refusal
        _refusal("read_refusal", reading, ("syntax", "length"))
        _refusal("write_refusal", writing, ("syntax", "length"))
        setting = object.__setattr__
        setting(self, "_form", form)
        setting(self, "_missing", allow_missing_padding)
        setting(self, "_options", options)
        setting(self, "_read_refusal", reading)
        setting(self, "_write_refusal", writing)

    @property
    def encoding(self) -> BytesEncoding:
        """The encoding read and written: ``'base64'`` where none was given."""
        return self._form.name

    @property
    def length(self) -> int | None:
        """The exact number of octets, or None where none is set, since then none is required."""
        return self._options.length

    @property
    def min_length(self) -> int:
        """The fewest octets in force: what was given, or 0."""
        return self._options.min_length or 0

    @property
    def max_length(self) -> int | None:
        """
        The most octets that was given, or None. Then the bound in force is 16 MiB, 16,777,216, or
        where ``length`` is set, 128 MiB, 134,217,728, the most any option admits.
        """
        return self._options.max_length

    @property
    def allow_missing_padding(self) -> bool:
        """Whether a last quantum of base64 or base64url may be short of its padding."""
        return self._missing

    # The reads.

    def read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bytes:
        """
        The octets that the text, or the range of it, is the text of in the format's encoding.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``BytesSyntaxError`` or a ``BytesConstraintError``.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        found, start, end = self._judge(text, pos, endpos, False)
        if not isinstance(found, bytes):
            raise self._refused(text, start, end, found)
        return found

    def try_read(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bytes | None:
        """
        As ``read``, with None in place of a refusal. The empty text is no refusal: it is
        ``b""``, which is false, so test the answer with ``is None``. A wrong type raises.
        """
        found = self._judge(text, pos, endpos, True)[0]
        return found if isinstance(found, bytes) else None

    def read_value(
        self, text: str | Octets, value: Callable[[bytes], T], /, pos: int = 0, endpos: int = _END
    ) -> T:
        """
        What ``value`` makes of the octets: it is handed them, new ``bytes`` of exactly the octets,
        and called once, after the whole text is judged, so a refused text calls it never.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, which no read answers, the text is neither a
                ``str`` nor octets, or an index is no ``int``.
        """
        found, start, end = self._judge(text, pos, endpos, False)
        if not isinstance(found, bytes):
            raise self._refused(text, start, end, found)
        return _valued(value, found)

    def try_read_value(
        self, text: str | Octets, value: Callable[[bytes], T], /, pos: int = 0, endpos: int = _END
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. A value of None raises."""
        found = self._judge(text, pos, endpos, True)[0]
        return _valued(value, found) if isinstance(found, bytes) else None

    def read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str:
        """
        The text, or the range of it, as it was given, judged as ``read`` judges it: a plain
        ``str``, the text itself where it is one and is all of it, and of octets the ASCII they
        are.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is neither a ``str`` nor octets, or an index is no ``int``.
        """
        found, start, end = self._judge(text, pos, endpos, False)
        if not isinstance(found, bytes):
            raise self._refused(text, start, end, found)
        return _as_given(text, start, end)

    def try_read_str(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        found, start, end = self._judge(text, pos, endpos, True)
        return _as_given(text, start, end) if isinstance(found, bytes) else None

    def is_valid(self, text: str | Octets, /, pos: int = 0, endpos: int = _END) -> bool:
        """
        Whether a read of the text, or the range of it, would answer, and not refuse it. It reads
        the text and drops the octets, so it costs what a read does.
        """
        return isinstance(self._judge(text, pos, endpos, True)[0], bytes)

    # The writes.

    def write(self, octets: Octets, /) -> str:
        """
        The text of the octets, which a read of this format reads back to the same octets: padded,
        base32 in upper case and base16 in lower case. A ``memoryview`` of any layout is written as
        the bytes it holds.

        Raises:
            Exception: what the format's ``write_refusal`` answers, by default a
                ``BytesConstraintError``, where the options refuse the number of octets.
            TypeError: if the octets are not ``bytes``, a ``bytearray`` or a ``memoryview``.
        """
        view = _written(octets)
        try:
            fault = self._options.fault(view.nbytes)
            if fault is None:
                return encode(view, self._form)
        finally:
            view.release()
        raise self._write_refusal.length(self, fault.constraint, fault.number, fault.bound)

    def is_writable(self, octets: Octets, /) -> bool:
        """
        Whether ``write`` writes the octets: true exactly where the options admit their
        number. It makes no text. A wrong type raises.
        """
        view = _written(octets)
        count = view.nbytes
        view.release()
        return self._options.fault(count) is None

    def write_value(self, octets: Octets, /) -> str:
        """
        The text of the octets that ``read_value`` hands its value function, so that a caller's own
        type is written as it is read: what ``write`` writes.

        Raises:
            Exception: what the format's ``write_refusal`` answers.
            TypeError: if the octets are not ``bytes``, a ``bytearray`` or a ``memoryview``.
        """
        return self.write(octets)

    def is_writable_value(self, octets: Octets, /) -> bool:
        """Whether ``write_value`` writes the octets, as ``is_writable`` answers."""
        return self.is_writable(octets)

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it. It reads the text and
        drops the octets, as ``is_valid`` does.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse the
                text: its ``syntax``, handed the text, the reason and the index, or its ``length``,
                handed the constraint, the count and the bound and no text.
            TypeError: if the text is no ``str``.
        """
        if not _is_str(text):
            raise TypeError(f"the text must be a str, not {type(text).__name__}")
        size = str.__len__(text)
        found = read(text, 0, size, self._form, self._options, self._missing, False)
        if isinstance(found, SyntaxFault):
            raise self._write_refusal.syntax(text, self, found.reason, found.place)
        if isinstance(found, LengthFault):
            if self._write_refusal is _WRITE:
                # The library's own words a text's count as a read's: what its code points hold.
                raise constraint_error(found.constraint, found.number, found.bound)
            raise self._write_refusal.length(self, found.constraint, found.number, found.bound)
        return _part(text, 0, size)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of a ``str``."""
        if not _is_str(text):
            raise TypeError(f"the text must be a str, not {type(text).__name__}")
        return self.is_valid(text)

    # What the reads and the writes share.

    def _judge(
        self, text: str | Octets, pos: int, endpos: int, quiet: bool
    ) -> tuple[bytes | Fault, int, int]:
        if _is_str(text):
            start, end = clamp(str.__len__(text), pos, endpos)
            found = read(text, start, end, self._form, self._options, self._missing, quiet)
            return found, start, end
        if not _is_octets(text):
            raise TypeError(
                "the text must be a str, bytes, a bytearray or a memoryview, not "
                + type(text).__name__
            )
        view = _byte_view(text)
        try:
            start, end = clamp(view.nbytes, pos, endpos)
            found = read_octets(view, start, end, self._form, self._options, self._missing, quiet)
        finally:
            view.release()
        return found, start, end

    def _refused(self, text: str | Octets, start: int, end: int, fault: Fault) -> Exception:
        if isinstance(fault, SyntaxFault):
            if self._read_refusal is _READ:
                # The library's own words a length with the characters the read counted, so that
                # octets are not decoded a second time to count them.
                return syntax_error(self, fault.reason, fault.place, fault.size)
            return self._read_refusal.syntax(text, start, end, self, fault.reason, fault.place)
        if isinstance(fault, LengthFault):
            return self._read_refusal.length(
                text, start, end, self, fault.constraint, fault.number, fault.bound
            )
        raise AssertionError("a read that refuses was answered as a quiet one")

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._form.name != "base64":
            given["encoding"] = self._form.name
        options = self._options
        if options.length is not None:
            given["length"] = options.length
        if options.min_length:
            given["min_length"] = options.min_length
        if options.max_length is not None:
            given["max_length"] = options.max_length
        if self._missing:
            given["allow_missing_padding"] = True
        if self._read_refusal is not _READ:
            given["read_refusal"] = self._read_refusal
        if self._write_refusal is not _WRITE:
            given["write_refusal"] = self._write_refusal
        return given

    def _key(self) -> tuple[object, ...]:
        return (
            self._form.name,
            self._options,
            self._missing,
            self._read_refusal,
            self._write_refusal,
        )

    def __eq__(self, other: object) -> bool:
        # Of the type, as ``_is_str`` says: an object whose ``__class__`` claims to be a format has
        # none of its key.
        if type(other) is not BytesFormat:
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((BytesFormat, *self._key()))

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={value!r}" for name, value in self._given().items())
        return f"BytesFormat({options})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a BytesFormat does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a BytesFormat does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(BytesFormat, **self._given()), ()


def _valued(value: Callable[[bytes], T], octets: bytes) -> T:
    made = value(octets)
    if made is None:
        raise TypeError("the value function answered None, which no read answers")
    return made


def _as_given(text: str | Octets, start: int, end: int) -> str:
    if _is_str(text):
        return _part(text, start, end)
    view = _byte_view(cast(Octets, text))
    try:
        return str(view[start:end], "ascii")
    finally:
        view.release()


class _LibraryReadRefusal:
    """The library's refusal of a read, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str | Octets,
        pos: int,
        endpos: int,
        fmt: BytesFormat,
        reason: Reason,
        index: int | None,
        /,
    ) -> Exception:
        # The message of a length states it, in the characters the read counted: of a ``str`` the
        # range's code points, and of octets the characters UTF-8 decodes them to, read through the
        # built-in's buffer.
        if reason != "LENGTH":
            return syntax_error(fmt, reason, index, 0)
        if _is_str(text):
            return syntax_error(fmt, reason, index, endpos - pos)
        view = _byte_view(cast(Octets, text))
        try:
            size = code_point_length(view, pos, endpos)
        finally:
            view.release()
        return syntax_error(fmt, reason, index, size)

    def length(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str | Octets,
        pos: int,
        endpos: int,
        fmt: BytesFormat,
        constraint: Constraint,
        count: int,
        bound: int,
        /,
    ) -> Exception:
        return constraint_error(constraint, count, bound)

    def __repr__(self) -> str:
        return "BytesFormat.DEFAULT_READ_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (BytesFormat, "DEFAULT_READ_REFUSAL")


class _LibraryWriteRefusal:
    """The library's refusal of a write, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(
        self, text: str, fmt: BytesFormat, reason: Reason, index: int | None, /
    ) -> Exception:
        size = str.__len__(text) if reason == "LENGTH" else 0
        return syntax_error(fmt, reason, index, size)

    def length(
        self, fmt: BytesFormat, constraint: Constraint, count: int, bound: int, /
    ) -> Exception:
        if constraint == "MIN_LENGTH":
            message = f"there are {count} octets to write, fewer than min_length {bound}"
        elif constraint == "MAX_LENGTH":
            message = f"there are {count} octets to write, more than max_length {bound}"
        else:
            message = f"there are {count} octets to write, and length is {bound}"
        return BytesConstraintError(message, constraint, count, bound)

    def __repr__(self) -> str:
        return "BytesFormat.DEFAULT_WRITE_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (BytesFormat, "DEFAULT_WRITE_REFUSAL")


def syntax_error(
    fmt: BytesFormat, reason: Reason, index: int | None, size: int
) -> BytesSyntaxError:
    """The library's refusal of a text, whose message holds the reason, the index and the size."""
    form = FORMS[fmt.encoding]
    if reason == "LENGTH":
        if fmt.allow_missing_padding:
            message = (
                f"the length of the text, {size}, leaves one character in its last quantum of "
                f"{form.name}, which holds no octet"
            )
        else:
            message = (
                f"the length of the text, {size}, is not a whole number of "
                f"{form.quantum}-character quanta of {form.name}"
            )
    elif reason == "CHARACTER":
        message = f"the character at index {index} is not of the {form.name} alphabet"
    elif reason == "PADDING" and form.name == "base32":
        message = f"the run of = that ends the text, from index {index}, has no quantum in base32"
    elif reason == "PADDING":
        message = f"the = at index {index} cannot end the text where it stands"
    else:
        message = f"a character follows the padding, at index {index}"
    return BytesSyntaxError(message, reason, index)


def constraint_error(constraint: Constraint, count: int, bound: int) -> BytesConstraintError:
    """The library's refusal of a text's count of octets, whose message holds the figures."""
    if constraint == "MIN_LENGTH":
        message = f"the text holds {count} octets, fewer than min_length {bound}"
    elif constraint == "MAX_LENGTH":
        message = f"the text holds {count} octets, more than max_length {bound}"
    else:
        message = f"the text holds {count} octets, and length is {bound}"
    return BytesConstraintError(message, constraint, count, bound)


_READ = _LibraryReadRefusal()
_WRITE = _LibraryWriteRefusal()
BytesFormat.DEFAULT_READ_REFUSAL = _READ
BytesFormat.DEFAULT_WRITE_REFUSAL = _WRITE
BytesFormat.STANDARD = BytesFormat()
