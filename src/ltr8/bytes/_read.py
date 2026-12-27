"""
The read of a text or of octets under options: its range, its size, the octets it holds, and the
fault that refuses it. Nothing here raises a refusal: a read answers the octets, or a ``Fault``, so
that a quiet read and a check make no exception.
"""

from operator import index
from typing import NamedTuple, TypeAlias

from ltr8.unicode_units import code_point_length

from ._codec import decode
from ._errors import Constraint
from ._forms import (
    Form,
    SyntaxFault,
    count_octets,
    is_ascii,
    is_ascii_octets,
    is_text_of,
    is_whole,
    refusal,
    trailing_octets,
    trailing_run,
)

DEFAULT_MAX = 16 * 1024 * 1024
UPPER_BOUND = 8 * DEFAULT_MAX


class LengthFault(NamedTuple):
    """Why a text is refused for its number of octets: the bound broken, the count and the bound."""

    constraint: Constraint
    number: int
    bound: int


class Refused(NamedTuple):
    """What a quiet read answers of a text it refuses, where it looks for no reason."""


REFUSED = Refused()
Fault: TypeAlias = SyntaxFault | LengthFault | Refused


class Options(NamedTuple):
    """The options of a format, each unset where it is None. They are already admitted."""

    length: int | None = None
    min_length: int | None = None
    max_length: int | None = None

    @property
    def most(self) -> int:
        """
        The most octets admitted: what was set, or the default, 16 MiB, but where an exact number
        is set, which is a choice of one size and has no default beside it: then the upper bound.
        """
        if self.max_length is not None:
            return self.max_length
        return UPPER_BOUND if self.length is not None else DEFAULT_MAX

    def fault(self, count: int) -> LengthFault | None:
        """The first of the three that ``count`` octets break, with its bound, or None."""
        if self.min_length is not None and count < self.min_length:
            return LengthFault("MIN_LENGTH", count, self.min_length)
        most = self.most
        if count > most:
            return LengthFault("MAX_LENGTH", count, most)
        if self.length is not None and count != self.length:
            return LengthFault("LENGTH", count, self.length)
        return None


def clamp(size: int, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range of a text or octets of ``size`` that ``pos`` and ``endpos`` give, each held to it as
    ``re`` holds it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def read(  # noqa: PLR0913, PLR0917 -- the range, the form, the options, and how quiet
    text: str, start: int, end: int, form: Form, options: Options, missing: bool, quiet: bool
) -> bytes | Fault:
    """
    The octets of the range of the text, or the fault that refuses it. A read that raises hands the
    text to the decoder first, and looks for the reason where it refuses. A quiet read, which makes
    no exception, as a decoder of the host does where it refuses, scans the text first, and hands
    the decoder only a text of the form.
    """
    # What the options judge is the size of the text, its code points, before any character of it
    # is read. A lone surrogate is one, as is each of two in a row.
    padding = trailing_run(text, start, end, form.max_padding)
    size = end - start
    fault = options.fault(count_octets(form, size, padding))
    if fault is not None:
        return fault
    if not is_whole(form, size, padding > 0, missing):
        return SyntaxFault("LENGTH", None, size)
    ascii_only = is_ascii(text, start, end)
    if quiet:
        return _quiet(text, start, end, form, missing) if ascii_only else REFUSED
    octets = decode(text, start, end, form, ascii_only, missing)
    if octets is not None:
        return octets
    return _scanned(text, start, end, form, missing, None, 0)


def _quiet(text: str, start: int, end: int, form: Form, missing: bool) -> bytes | Refused:
    """The octets of an ASCII range that is a text of the form, or that it is refused."""
    if not is_text_of(text, start, end, form, missing):
        return REFUSED
    octets = decode(text, start, end, form, True, missing)
    return REFUSED if octets is None else octets


def read_octets(  # noqa: PLR0911, PLR0913, PLR0917 -- the range, the form, the options, how quiet
    view: memoryview,
    start: int,
    end: int,
    form: Form,
    options: Options,
    missing: bool,
    quiet: bool,
) -> bytes | Fault:
    """
    The octets that the octets of the range are the text of, or the fault. Their characters are
    those UTF-8 decodes them to, each maximal subpart of a sequence that is no UTF-8 one, and an
    octet beyond ASCII is in no alphabet. A text of the form is ASCII, so its characters are its
    octets, and it is read as the ``str`` it is, made once its size is judged. Any other is refused,
    and a quiet read says so as soon as it sees an octet beyond ASCII.
    """
    padding = trailing_octets(view, start, end, form.max_padding)
    octets = end - start
    # Each character of UTF-8 is one to four octets, and a maximal subpart one to three, so a quiet
    # read refuses octets too many for the bound however they decode, and reads none of them.
    if quiet and count_octets(form, -(-octets // 4), padding) > options.most:
        return REFUSED
    ascii_only = is_ascii_octets(view, start, end)
    if not ascii_only and quiet:
        return REFUSED
    size = octets if ascii_only else code_point_length(view, start, end)
    fault = options.fault(count_octets(form, size, padding))
    if fault is not None:
        return fault
    if not is_whole(form, size, padding > 0, missing):
        return SyntaxFault("LENGTH", None, size)
    # Each octet a character of its own, so that an index of the text is an index of the octets.
    text = str(view[start:end], "latin-1")
    if quiet:
        return _quiet(text, 0, octets, form, missing)
    if ascii_only:
        read = decode(text, 0, octets, form, True, missing)
        if read is not None:
            return read
    return _scanned(text, 0, octets, form, missing, size, start)


def _scanned(  # noqa: PLR0913, PLR0917 -- the range, the form, its characters and its place
    text: str, start: int, end: int, form: Form, missing: bool, size: int | None, offset: int
) -> SyntaxFault:
    found = refusal(text, start, end, form, missing, size)
    if found is None:
        raise AssertionError("a text of the form was not read")
    if found.place is None or not offset:
        return found
    return SyntaxFault(found.reason, found.place + offset)
