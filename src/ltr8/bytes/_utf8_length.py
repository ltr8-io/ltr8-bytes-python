"""
The size of a text in UTF-8, in bytes. A code point is one to four of them, and a lone surrogate,
which UTF-8 does not have, counts as three.
"""

# Code points encoded at once, so that a text of any size costs a block of memory and no more.
_BLOCK = 1 << 16


def utf8_size(text: str, start: int, end: int) -> int:
    """The bytes of UTF-8 of ``text[start:end]``, which nothing of the rest of the text changes."""
    # By ``str``'s own methods: a subclass's overrides are not run.
    if str.isascii(text):
        return end - start
    size = 0
    for block in range(start, end, _BLOCK):
        part = str.__getitem__(text, slice(block, min(block + _BLOCK, end)))
        size += len(part.encode("utf-8", "surrogatepass"))
    return size
