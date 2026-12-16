"""The reads of a text, the writer, and a parser made from options."""

import sys
from collections.abc import Callable
from functools import partial
from typing import Any, final, get_args

from ._codec import encode
from ._errors import BytesEncoding, BytesParserError, Constraint, Octets
from ._forms import FORMS, Form
from ._read import DEFAULT_MAX, UPPER_BOUND, Options, read

_ENCODINGS: tuple[BytesEncoding, ...] = get_args(BytesEncoding)
_NONE = Options()
_OCTETS = "the octets must be bytes, a bytearray or a memoryview, not {}"


def _form(encoding: BytesEncoding) -> Form:
    if not isinstance(encoding, str):
        raise TypeError(f"the encoding must be a str, not {type(encoding).__name__}")
    form = FORMS.get(encoding)
    if form is None:
        # What is wrong is not quoted, since it may be of any length.
        raise ValueError(f"the encoding is one of {', '.join(_ENCODINGS)}")
    return form


def parse_bytes(
    text: str, encoding: BytesEncoding, /, pos: int = 0, endpos: int = sys.maxsize
) -> bytes:
    """
    Reads a text of one of RFC 4648's four encodings to its octets, strictly: only the alphabet and
    the padding, which base64, base64url and base32 end in and base16 has none of. A space, a line
    break, a character beyond ASCII and a character of another alphabet are refused. Base32 is read
    in upper case alone and base16 in either case. Bits beyond the last octet in a final character
    are not held to zero.

    A text that holds more than 16 MiB, 16,777,216 octets, is refused before any character of it is
    read. ``BytesParser`` raises that maximum.

    ``pos`` and ``endpos`` read a part of a larger text with no copy of the rest, as
    ``re.Pattern.match`` takes them: a negative one is 0, and one past the text is its end. The
    whole part has to be a text of the encoding, and an index counts from the start of the text.

    Raises:
        BytesSyntaxError: if the text is not of the encoding.
        BytesConstraintError: if it holds more octets than the default maximum.
        TypeError: if the text is not a ``str``, which bytes are not, or an index is no ``int``.
        ValueError: if the encoding is none of the four.
    """
    return read(text, _form(encoding), _NONE, pos, endpos)


def try_parse_bytes(
    text: str, encoding: BytesEncoding, /, pos: int = 0, endpos: int = sys.maxsize
) -> bytes | None:
    """
    As ``parse_bytes``, with None in place of either refusal. The empty text is no refusal: it is
    ``b""``, which is false, so test the answer with ``is None``. A wrong type still raises.
    """
    try:
        return read(text, _form(encoding), _NONE, pos, endpos)
    except BytesParserError:
        return None


def is_valid_bytes(
    text: str, encoding: BytesEncoding, /, pos: int = 0, endpos: int = sys.maxsize
) -> bool:
    """Whether ``parse_bytes`` reads the text, or the part of it, without a refusal."""
    return try_parse_bytes(text, encoding, pos, endpos) is not None


def bytes_text(octets: Octets, encoding: BytesEncoding, /) -> str:
    """
    The text of the octets in the encoding, always padded, base32 in upper case and base16 in lower
    case, which RFC 4648 section 8 writes in upper. Writing is not limited.

    Raises:
        TypeError: if the octets are not ``bytes``, a ``bytearray`` or a ``memoryview``, as a
            ``str`` is not.
        ValueError: if the encoding is none of the four.
    """
    form = _form(encoding)
    if isinstance(octets, memoryview):
        # Any other layout is read as the bytes it holds.
        if octets.format != "B" or octets.ndim != 1 or not octets.contiguous:
            octets = memoryview(octets.tobytes())
    elif not isinstance(octets, bytes | bytearray):
        raise TypeError(_OCTETS.format(type(octets).__name__))
    return encode(octets, form)


def _whole(name: str, given: object) -> int | None:
    if given is None:
        return None
    # A bool is an int in Python, and no number of octets.
    if not isinstance(given, int) or isinstance(given, bool):
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    if given < 0:
        raise ValueError(f"{name} is below 0")
    if given > UPPER_BOUND:
        raise ValueError(f"{name} is above {UPPER_BOUND}, the upper bound")
    # A plain int: an IntEnum given would otherwise be shown and pickled as itself.
    return int.__index__(given)


@final
class BytesParser:
    """
    Reads a text of one encoding as ``parse_bytes`` does, with options on the number of octets. It
    is immutable, so it may be shared between threads, and two of the same options are equal.

    Each option counts octets, from the size of the text and before any character of it is read:
    its code points, a lone surrogate one, less the ``=`` that end it, at the bits of a character.
    ``max_length`` is 16 MiB where it and ``length`` are not set, and 128 MiB, 134,217,728, is the
    most any option is. A ``length`` needs no ``max_length``. The options are refused where one is
    below 0 or above 128 MiB, where ``min_length`` is above ``max_length``, set or by default, and
    where ``length`` is outside them. A ``max_length`` or a ``length`` of 0 admits the empty text
    alone.

    Every read takes ``pos`` and ``endpos``, as ``parse_bytes`` does, and holds the part to the
    options alone.

    Args:
        encoding: One of ``'base64'``, ``'base64url'``, ``'base32'`` and ``'base16'``.
        length: The exact number of octets, or None.
        min_length: The fewest, or None.
        max_length: The most, or None.

    Raises:
        TypeError: if an option is not an ``int``, a ``bool`` among them, or the encoding is not a
            ``str``.
        ValueError: if the options admit nothing, or the encoding is none of the four.
    """

    __slots__ = ("_encoding", "_form", "_options")

    _encoding: BytesEncoding
    _form: Form
    _options: Options

    def __init__(
        self,
        encoding: BytesEncoding,
        /,
        *,
        length: int | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
    ) -> None:
        form = _form(encoding)
        options = Options(
            _whole("length", length),
            _whole("min_length", min_length),
            _whole("max_length", max_length),
        )
        # The maximum is its default where no exact number takes its place.
        ceiling = options.max_length
        if ceiling is None and options.length is None:
            ceiling = DEFAULT_MAX
        if options.min_length is not None and ceiling is not None and options.min_length > ceiling:
            raise ValueError("min_length is above max_length, set or by default")
        if options.length is not None:
            if options.min_length is not None and options.length < options.min_length:
                raise ValueError("length is below min_length")
            if options.max_length is not None and options.length > options.max_length:
                raise ValueError("length is above max_length")
        # A name of the library's own, so that what a parser holds is not the caller's object.
        self._encoding = form.name
        self._form = form
        self._options = options

    @property
    def encoding(self) -> BytesEncoding:
        """The encoding it reads."""
        return self._encoding

    @property
    def length(self) -> int | None:
        """The exact number of octets, or None where none is set."""
        return self._options.length

    @property
    def min_length(self) -> int | None:
        """The fewest octets, or None where none is set."""
        return self._options.min_length

    @property
    def max_length(self) -> int | None:
        """The most octets that was set, or None: then it is 16 MiB, unless ``length`` is set."""
        return self._options.max_length

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bytes:
        """
        As ``parse_bytes``, held to the options.

        Raises:
            BytesSyntaxError: if the text is not of the encoding.
            BytesConstraintError: if the octets it holds are a number the options do not admit.
        """
        return read(text, self._form, self._options, pos, endpos)

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bytes | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return read(text, self._form, self._options, pos, endpos)
        except BytesParserError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def violation(self, octets: Octets, /) -> Constraint | None:
        """
        The option that this many octets break, the first of ``'MIN_LENGTH'``, ``'MAX_LENGTH'`` and
        ``'LENGTH'``, or None where they break none. It judges the number of octets and nothing
        of their content.
        """
        if not isinstance(octets, bytes | bytearray | memoryview):
            raise TypeError(_OCTETS.format(type(octets).__name__))
        size = octets.nbytes if isinstance(octets, memoryview) else len(octets)
        return self._options.violation(size)

    def _given(self) -> dict[str, Any]:
        given = {
            "length": self._options.length,
            "min_length": self._options.min_length,
            "max_length": self._options.max_length,
        }
        return {name: number for name, number in given.items() if number is not None}

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BytesParser):
            return NotImplemented
        return (self._encoding, self._options) == (other._encoding, other._options)

    def __hash__(self) -> int:
        return hash((self._encoding, self._options))

    def __repr__(self) -> str:
        options = "".join(f", {name}={number}" for name, number in self._given().items())
        return f"BytesParser({self._encoding!r}{options})"

    def __reduce__(self) -> tuple[Callable[[], "BytesParser"], tuple[()]]:
        return partial(BytesParser, self._encoding, **self._given()), ()
