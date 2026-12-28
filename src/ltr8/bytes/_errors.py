"""The refusals of a text, read or written, and the types of what they carry."""

from typing import TYPE_CHECKING, Any, Literal, TypeAlias

# A minor version may add an encoding; a caller that matches every encoding keeps a default arm.
BytesEncoding: TypeAlias = Literal["base64", "base64url", "base32", "base16"]
# A minor version may add a reason; a caller that matches every reason keeps a default arm.
Reason: TypeAlias = Literal["LENGTH", "CHARACTER", "PADDING", "TRAILING"]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal["MIN_LENGTH", "MAX_LENGTH", "LENGTH"]
# A memoryview of any item type is taken, as the bytes it holds: ``memoryview(b"a").cast("c")`` is
# a ``memoryview[bytes]``, which a type checker takes to be another type than ``memoryview[int]``.
# At run time ``memoryview`` is no generic before Python 3.14, so it stands bare there.
if TYPE_CHECKING:
    Octets: TypeAlias = "bytes | bytearray | memoryview[Any]"
else:
    Octets = bytes | bytearray | memoryview


class BytesParserError(ValueError):
    """
    Raised by the library's refusal of a text, read or written, and of octets to write. It is always
    a ``BytesSyntaxError`` or a ``BytesConstraintError``.
    """


class BytesSyntaxError(BytesParserError):
    """
    Raised when a text, read or written as given, is not of the encoding.

    ``str(error)``, the message, may be logged whatever the text: it states the reason, and an
    index or a length, and holds no character of the text. No attribute holds the text, and the
    error has no cause or context. The traceback of an error that was caught does hold the frames
    that read the text, as any exception's does: ``error.with_traceback(None)`` lets go of it. A
    caller that shows its text quotes it itself, with ``ltr8.unicode_units.quote``.

    Attributes:
        reason: Why the text was refused. The options are judged first, then the length, then the
            characters.

            - ``'LENGTH'``: the text is not a whole number of the encoding's quanta, 4 characters
              in base64 and base64url, 8 in base32 and 2 in base16; under
              ``allow_missing_padding``, its last quantum is one character and no ``=`` ends it.
              The message states the length of the text, which is its code points.
            - ``'CHARACTER'``: the character at ``index`` is not of the alphabet, where one of it
              belongs. The message states the index.
            - ``'PADDING'``: the ``=`` at ``index`` cannot end the text where it stands, or, in
              base32, the run of ``=`` that ends it has no quantum. The message states the index.
              Under ``allow_missing_padding`` a single ``=`` after two characters of a quantum may
              end the text, and is refused where something other than a second ``=`` follows.
            - ``'TRAILING'``: the character at ``index`` follows the padding of base64 or
              base64url. The message states the index.
        index: Where, as an index into the text passed, of code points of a ``str`` and of octets
            of octets, and not into the part that ``pos`` and ``endpos`` gave. ``None`` for
            ``'LENGTH'``.
    """

    reason: Reason
    index: int | None

    def __init__(self, message: str, reason: Reason, index: int | None) -> None:
        # All three are the exception's args, so that it pickles and copies as any exception does.
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class BytesConstraintError(BytesParserError):
    """
    Raised when the octets that a text's size says it holds, or the octets to write, are a number
    that the options of a format, or the default maximum, do not admit. It has no index: a text may
    be malformed as well, and is not read.

    Attributes:
        constraint: The option broken: the first of ``'MIN_LENGTH'``, ``'MAX_LENGTH'`` and
            ``'LENGTH'`` that the number breaks. ``'MAX_LENGTH'`` is also the default maximum,
            16 MiB, where no option is set, and 128 MiB where only ``length`` is.
        count: The number of octets counted from the size of the text, which is the number of
            octets read where the text is of the encoding, or the number of octets to write.
        bound: The figure the number of octets was held to, an ``int``: the ``min_length``, the
            ``max_length`` or the ``length``, as ``constraint`` says, and for the default maximum
            the default. It is the bound and nothing of the text.
    """

    constraint: Constraint
    count: int
    bound: int | None

    def __init__(
        self, message: str, constraint: Constraint, count: int, bound: int | None = None
    ) -> None:
        super().__init__(message, constraint, count, bound)
        self.constraint = constraint
        self.count = count
        self.bound = bound

    def __str__(self) -> str:
        return str(self.args[0])
