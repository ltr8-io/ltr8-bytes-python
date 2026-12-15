"""
Four of the five forms of RFC 4648, and the scan that says why a text is none of them. Section 7's
base32hex is not read. A character is judged by an ASCII range, never by ``str.isalnum`` or the
like, which take the letters of every script. A ``str`` subclass is read by ``str``'s own methods,
so that nothing it overrides is run or shown.
"""

import re
from typing import NamedTuple

from ._errors import BytesEncoding, BytesSyntaxError


class Form(NamedTuple):
    """What the standard says of an encoding, and the library's reading of it."""

    name: BytesEncoding
    # Characters of a quantum, bits of an octet's worth in a character, and the most ``=`` a text
    # ends in. The number of octets of a text is its characters, without those ``=``, times the
    # bits, divided by 8.
    quantum: int
    bits: int
    max_padding: int
    # A character outside the alphabet, with ``=`` among them.
    outside: "re.Pattern[str]"


FORMS: dict[str, Form] = {
    "base64": Form("base64", 4, 6, 2, re.compile("[^A-Za-z0-9+/]")),
    "base64url": Form("base64url", 4, 6, 2, re.compile("[^A-Za-z0-9_-]")),
    "base32": Form("base32", 8, 5, 6, re.compile("[^A-Z2-7]")),
    "base16": Form("base16", 2, 4, 0, re.compile("[^0-9A-Fa-f]")),
}
# A character beyond ASCII, a lone surrogate among them.
_BEYOND_ASCII = re.compile("[^\\x00-\\x7f]")
# The runs of ``=`` that end a text of base32: section 6 has a quantum for each.
_BASE32_PADDING = frozenset({0, 1, 3, 4, 6})
# The characters looked at in one step of a look for the end of a run of ``=``.
_RUN_BLOCK = 4096


def _char(text: str, index: int) -> str:
    # Taken by ``str``'s own method: a subclass's ``__getitem__`` and ``__repr__`` are its own.
    return str.__getitem__(text, index)


def trailing_run(text: str, start: int, end: int, limit: int) -> int:
    """
    How many ``=`` end ``text[start:end]``, but no more than ``limit``. It looks at no more
    characters than that.
    """
    run = 0
    while run < limit and end - run > start and _char(text, end - run - 1) == "=":
        run += 1
    return run


def whole_trailing_run(text: str, start: int, end: int) -> int:
    """How many ``=`` end ``text[start:end]``, of any number, in blocks and copying none of it."""
    run = 0
    while end - run > start:
        block = str.__getitem__(text, slice(max(start, end - run - _RUN_BLOCK), end - run))
        stripped = len(block) - len(block.rstrip("="))
        run += stripped
        if stripped < len(block):
            break
    return run


def is_ascii(text: str, start: int, end: int) -> bool:
    """
    Whether ``text[start:end]`` is ASCII. A text that is ASCII whole answers at once, and any other
    is searched in place for a character beyond ASCII, which copies none of it.
    """
    # By ``str``'s own method: a subclass's override is not run.
    return str.isascii(text) or _BEYOND_ASCII.search(text, start, end) is None


def count_octets(form: Form, size: int, padding: int) -> int:
    """The octets that ``size`` code points stand for, ``padding`` of them being ``=``."""
    return (size - padding) * form.bits // 8


def refusal(text: str, start: int, end: int, form: Form) -> BytesSyntaxError | None:
    """
    Why ``text[start:end]`` is no text of the form, or None where it is one. The options are not
    judged here. It searches for the first character outside the alphabet, at C speed, and copies
    none of the text. The error is built from the index that search found, and the text is not
    searched again.
    """
    size = end - start
    if size % form.quantum:
        return BytesSyntaxError(
            f"the length of the text, {size}, is not a whole number of "
            f"{form.quantum}-character quanta of {form.name}",
            "LENGTH",
            None,
        )
    if form.name == "base32":
        return _base32(text, start, end, form)
    if form.name == "base16":
        return _character(text, start, end, form)
    return _base64(text, start, end, form)


def _character(text: str, start: int, end: int, form: Form) -> BytesSyntaxError | None:
    found = form.outside.search(text, start, end)
    return None if found is None else _not_of_alphabet(text, found.start(), form)


def _not_of_alphabet(text: str, index: int, form: Form) -> BytesSyntaxError:
    # The message holds the index and the encoding, and nothing of the character that is there.
    return BytesSyntaxError(
        f"the character at index {index} is not of the {form.name} alphabet", "CHARACTER", index
    )


def _base32(text: str, start: int, end: int, form: Form) -> BytesSyntaxError | None:
    run = whole_trailing_run(text, start, end)
    if run not in _BASE32_PADDING:
        return BytesSyntaxError(
            f"the run of = that ends the text, from index {end - run}, has no quantum in base32",
            "PADDING",
            end - run,
        )
    return _character(text, start, end - run, form)


def _base64(text: str, start: int, end: int, form: Form) -> BytesSyntaxError | None:
    found = form.outside.search(text, start, end)
    if found is None:
        return None
    index = found.start()
    if _char(text, index) != "=":
        return _not_of_alphabet(text, index, form)
    place = (index - start) % 4
    # A ``=`` is padding in the third or the fourth place of the last quantum alone: in the third
    # with another ``=`` after it, and in the fourth.
    if place < 2 or (place == 2 and _char(text, index + 1) != "="):
        return BytesSyntaxError(
            f"the = at index {index} cannot end the text where it stands", "PADDING", index
        )
    after = index + (2 if place == 2 else 1)
    if after < end:
        return BytesSyntaxError(
            f"a character follows the padding, at index {after}", "TRAILING", after
        )
    return None
