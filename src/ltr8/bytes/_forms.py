"""
Four of the five forms of RFC 4648, and the scan that says why a text is none of them. Section 7's
base32hex is not read. A character is judged by an ASCII range, never by ``str.isalnum`` or the
like, which take the letters of every script. A ``str`` subclass is read by ``str``'s own methods,
so that nothing it overrides is run or shown.

Octets are scanned as the ``str`` that their latin-1 decoding is, a character an octet, so that an
index of it is an index of octets and an octet beyond ASCII is a character outside every alphabet.
"""

import re
from typing import NamedTuple

from ._errors import BytesEncoding, Reason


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


class SyntaxFault(NamedTuple):
    """
    Why a text is no text of the form: the reason, and its index into the whole text. Of
    ``'LENGTH'``, the characters of the range, which its message states: they are counted once.
    """

    reason: Reason
    place: int | None
    size: int = 0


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
# The characters, and the octets, judged in one step of a quiet read: few enough that a step holds
# little, many enough that the steps cost little.
_BLOCK = 16384
# Each alphabet as octets, which ``bytes.translate`` deletes, leaving what is outside it.
_ALPHABETS = {
    "base64": b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/",
    "base64url": b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_",
    "base32": b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567",
    "base16": b"0123456789ABCDEFabcdef",
}
# The characters of the alphabet that a last quantum holds, and the ``=`` after them, of each text
# of the form, and of each under missing padding.
_ENDINGS = {
    ("base64", False): frozenset({(0, 0), (3, 1), (2, 2)}),
    ("base64", True): frozenset({(0, 0), (2, 0), (3, 0), (2, 1), (3, 1), (2, 2)}),
    ("base32", False): frozenset({(0, 0), (7, 1), (5, 3), (4, 4), (2, 6)}),
    ("base16", False): frozenset({(0, 0)}),
}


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


def trailing_octets(view: memoryview, start: int, end: int, limit: int) -> int:
    """``trailing_run`` of octets: how many ``=`` end the range, but no more than ``limit``."""
    run = 0
    while run < limit and end - run > start and view[end - run - 1] == 0x3D:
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


def is_ascii_octets(view: memoryview, start: int, end: int) -> bool:
    """Whether the octets of the range are ASCII, judged a block at a time and copying no more."""
    # A loop and no generator, whose end, where it stops short, is an exception of its own.
    for block in range(start, end, _BLOCK):
        if not bytes(view[block : min(block + _BLOCK, end)]).isascii():
            return False
    return True


def is_text_of(text: str, start: int, end: int, form: Form, missing: bool) -> bool:
    """
    Whether an ASCII range whose length the form reads is a text of it: where ``refusal`` finds no
    fault. It looks for none, so it makes no exception and searches for no index: the run of
    ``=`` that ends the range, what of the last quantum stands before it, and that the rest is of
    the alphabet, a block at a time.
    """
    if form.name == "base32":
        run = whole_trailing_run(text, start, end)
    else:
        run = trailing_run(text, start, end, form.max_padding)
    body = end - start - run
    name = "base64" if form.quantum == 4 else form.name
    if (body % form.quantum, run) not in _ENDINGS[name, missing]:
        return False
    alphabet = _ALPHABETS[form.name]
    stop = start + body
    for block in range(start, stop, _BLOCK):
        piece = str.__getitem__(text, slice(block, min(block + _BLOCK, stop)))
        if str.encode(piece, "ascii").translate(None, alphabet):
            return False
    return True


def count_octets(form: Form, size: int, padding: int) -> int:
    """The octets that ``size`` characters stand for, ``padding`` of them being ``=``."""
    return (size - padding) * form.bits // 8


def takes_missing_padding(form: Form) -> bool:
    """Whether the form has the option ``allow_missing_padding``: base64 and base64url alone."""
    return form.quantum == 4


def is_whole(form: Form, size: int, ends_in_padding: bool, missing: bool) -> bool:
    """
    Whether a text of ``size`` characters is of a length the form reads. Under missing padding a
    last quantum of one character holds no octet, and is refused where no ``=`` ends the text: one
    that a ``=`` ends is read on, and refused at its first fault.
    """
    if missing:
        return size % 4 != 1 or ends_in_padding
    return size % form.quantum == 0


def refusal(  # noqa: PLR0913, PLR0917 -- the range, the form, the option and the size
    text: str, start: int, end: int, form: Form, missing: bool, size: int | None = None
) -> SyntaxFault | None:
    """
    Why ``text[start:end]`` is no text of the form, or None where it is one. The options are not
    judged here. ``size`` is the range's characters where they are not its length, as for octets
    decoded as latin-1, whose characters are counted as UTF-8 decodes them. It searches for the
    first character outside the alphabet, at C speed, and copies none of the text, and the fault
    is made from the index that search found, and the text is not searched again.
    """
    characters = end - start if size is None else size
    ends_in_padding = end > start and _char(text, end - 1) == "="
    if not is_whole(form, characters, ends_in_padding, missing):
        return SyntaxFault("LENGTH", None, characters)
    if form.name == "base32":
        return _base32(text, start, end, form)
    if form.name == "base16":
        return _character(text, start, end, form)
    return _base64(text, start, end, form, missing)


def _character(text: str, start: int, end: int, form: Form) -> SyntaxFault | None:
    found = form.outside.search(text, start, end)
    return None if found is None else SyntaxFault("CHARACTER", found.start())


def _base32(text: str, start: int, end: int, form: Form) -> SyntaxFault | None:
    run = whole_trailing_run(text, start, end)
    if run not in _BASE32_PADDING:
        return SyntaxFault("PADDING", end - run)
    return _character(text, start, end - run, form)


def _base64(text: str, start: int, end: int, form: Form, missing: bool) -> SyntaxFault | None:
    found = form.outside.search(text, start, end)
    if found is None:
        return None
    index = found.start()
    if _char(text, index) != "=":
        return SyntaxFault("CHARACTER", index)
    place = (index - start) % 4
    # A ``=`` is padding in the third or the fourth place of the last quantum alone: in the third
    # with another ``=`` after it, and in the fourth. Under missing padding a ``=`` in the third
    # place may end the text alone, and stands for the two.
    if place < 2:
        return SyntaxFault("PADDING", index)
    after = index + 1
    if place == 2:
        if after < end and _char(text, after) == "=":
            after += 1
        elif not (missing and after == end):
            return SyntaxFault("PADDING", index)
    if after < end:
        return SyntaxFault("TRAILING", after)
    return None
