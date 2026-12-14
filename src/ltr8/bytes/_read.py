"""The read of a text, under options: its range, its size, the octets it holds, and its refusal."""

import sys
from operator import index
from typing import NamedTuple

from ._codec import decode
from ._errors import BytesConstraintError, BytesSyntaxError, Constraint
from ._forms import Form, count_octets, refusal, trailing_run
from ._utf8_length import utf8_size

DEFAULT_MAX = 16 * 1024 * 1024
UPPER_BOUND = 8 * DEFAULT_MAX


class Options(NamedTuple):
    """The options of a parser, each unset where it is None. They are already admitted."""

    length: int | None = None
    min_length: int | None = None
    max_length: int | None = None

    def violation(self, count: int) -> Constraint | None:
        """The first of the three that ``count`` octets break, or None."""
        if self.min_length is not None and count < self.min_length:
            return "MIN_LENGTH"
        # The default maximum stands where no exact number is set.
        limit = self.max_length
        if limit is None and self.length is None:
            limit = DEFAULT_MAX
        if limit is not None and count > limit:
            return "MAX_LENGTH"
        if self.length is not None and count != self.length:
            return "LENGTH"
        return None


def span(text: str, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range of ``text`` that ``pos`` and ``endpos`` give, each held to the text as ``re`` holds
    it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    if not isinstance(text, str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    size = str.__len__(text)
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def read(text: str, form: Form, options: Options, pos: int = 0, endpos: int = sys.maxsize) -> bytes:
    """The octets of the range of the text, or the refusal of it."""
    start, end = span(text, pos, endpos)
    # What the options judge is the size of the text, before any character of it is read.
    padding = trailing_run(text, start, end, form.max_padding)
    size = utf8_size(text, start, end)
    count = count_octets(form, size, padding)
    broken = options.violation(count)
    if broken is not None:
        raise _constraint(broken, count, options)
    # A range is ASCII exactly where its size in UTF-8 is its length: no copy is made to ask.
    whole = (end - start) % form.quantum == 0
    octets = decode(text, start, end, form, size == end - start) if whole else None
    if octets is None:
        raise _syntax(text, start, end, form)
    return octets


def _syntax(text: str, start: int, end: int, form: Form) -> BytesSyntaxError:
    # Raised where it is made and held by no name, so that the error, its traceback and the frame
    # are no cycle that waits for the collector.
    error = refusal(text, start, end, form)
    if error is None:
        raise AssertionError("a text of the form was not read")
    return error


def _constraint(broken: Constraint, count: int, options: Options) -> BytesConstraintError:
    if broken == "MIN_LENGTH":
        message = f"the text holds {count} octets, fewer than min_length {options.min_length}"
    elif broken == "MAX_LENGTH":
        limit = DEFAULT_MAX if options.max_length is None else options.max_length
        message = f"the text holds {count} octets, more than max_length {limit}"
    else:
        message = f"the text holds {count} octets, and length is {options.length}"
    return BytesConstraintError(message, broken, count)
