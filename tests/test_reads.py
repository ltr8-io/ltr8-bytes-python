"""What the suite cannot hold of a text's form: each character, the types, and what a read takes."""

import inspect
import string
from collections.abc import Callable
from typing import Any

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesFormat,
    BytesSyntaxError,
)
from tests import FORMATS

ALPHABETS = {
    "base64": set(string.ascii_letters + string.digits + "+/"),
    "base64url": set(string.ascii_letters + string.digits + "-_"),
    "base32": set(string.ascii_uppercase + "234567"),
    "base16": set(string.hexdigits),
}
# A whole quantum of the encoding, whose first character is the one that a test changes.
QUANTA = {"base64": "AAAA", "base64url": "AAAA", "base32": "AAAAAAAA", "base16": "00"}


def _refusal(text: str | bytes | bytearray, encoding: Any) -> tuple[str, int | None]:
    with pytest.raises(BytesSyntaxError) as caught:
        FORMATS[encoding].read_bytes(text)
    return caught.value.reason, caught.value.index


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_character_of_the_alphabet_is_one_of_ascii_in_every_script(encoding: Any) -> None:
    # Every code point there is, in the first place of a quantum. What ``str.isalnum``, ``\w`` and
    # ``int(c, 16)`` take beyond ASCII is none of them, and no case of the suite tries each.
    quantum = QUANTA[encoding]
    fmt = FORMATS[encoding]
    accepted = {
        character
        for code_point in range(0x110000)
        if fmt.is_valid((character := chr(code_point)) + quantum[1:])
    }
    assert accepted == ALPHABETS[encoding]
    # And every octet there is, of octets.
    octets = {octet for octet in range(256) if fmt.is_valid(bytes([octet]) + quantum[1:].encode())}
    assert octets == {ord(character) for character in ALPHABETS[encoding]}


def test_the_alphabets_are_the_standards() -> None:
    assert len(ALPHABETS["base64"]) == 64
    assert len(ALPHABETS["base64url"]) == 64
    assert len(ALPHABETS["base32"]) == 32
    assert len(ALPHABETS["base16"]) == 22
    # Each encoding takes the characters of its own and refuses the other's.
    assert FORMATS["base64"].read_bytes("+/+/") == b"\xfb\xff\xbf"
    assert FORMATS["base64url"].read_bytes("-_-_") == b"\xfb\xff\xbf"
    assert _refusal("-_-_", "base64") == ("CHARACTER", 0)
    assert _refusal("+/+/", "base64url") == ("CHARACTER", 0)
    assert _refusal("aaaaaaaa", "base32") == ("CHARACTER", 0)
    assert _refusal("AAAAAAA1", "base32") == ("CHARACTER", 7)
    assert FORMATS["base16"].read_bytes("aAfF") == b"\xaa\xff"


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_empty_text_is_no_octets_and_no_refusal(encoding: Any) -> None:
    fmt = FORMATS[encoding]
    for empty in ("", b"", bytearray(), memoryview(b"")):
        assert fmt.read_bytes(empty) == b""
        assert fmt.try_read_bytes(empty) == b""
        assert fmt.try_read_bytes(empty) is not None
        assert fmt.is_valid(empty)
        assert fmt.read_str(empty) == ""
    assert fmt.write_bytes(b"") == ""
    assert fmt.write_str("") == ""


@pytest.mark.parametrize(
    ("text", "encoding", "reason", "index"),
    [
        # A character beyond U+FFFF before the index counts as one, where UTF-16 counts two.
        ("\U0001f600AAAAA==", "base32", "PADDING", 6),
        ("\U0001f600A$A", "base64", "CHARACTER", 0),
        ("A\U0001f600A=", "base64", "CHARACTER", 1),
        ("AA\U0001f600=", "base64", "CHARACTER", 2),
        ("\U0001f600\U0001f600", "base16", "CHARACTER", 0),
        ("0\U0001f600", "base16", "CHARACTER", 1),
        ("AA=A", "base64", "PADDING", 2),
        ("AA==A", "base64", "LENGTH", None),
        ("AA==AAAA", "base64", "TRAILING", 4),
        ("AAA=AAAA", "base64url", "TRAILING", 4),
        ("AA======", "base64", "TRAILING", 4),
        ("=AAA", "base64", "PADDING", 0),
        ("A=AA", "base64", "PADDING", 1),
        ("AAAAAAAA========", "base32", "PADDING", 8),
        ("AAAAAA==", "base32", "PADDING", 6),
        ("A77$7777", "base32", "CHARACTER", 3),
        ("$AAAAA==", "base32", "PADDING", 6),
        ("A=AAAAAA", "base32", "CHARACTER", 1),
        ("AAA", "base16", "LENGTH", None),
        ("0=", "base16", "CHARACTER", 1),
        ("\ud800\ud800", "base16", "CHARACTER", 0),
        ("\n", "base64", "LENGTH", None),
        ("AAAA\n", "base64", "LENGTH", None),
        ("AAA\n", "base64", "CHARACTER", 3),
        ("AA A", "base64", "CHARACTER", 2),
    ],
)
def test_refuses_for_the_reason_and_the_index_the_contract_gives(
    text: str, encoding: Any, reason: str, index: int | None
) -> None:
    fmt = FORMATS[encoding]
    assert _refusal(text, encoding) == (reason, index)
    assert fmt.try_read_bytes(text) is None
    assert not fmt.is_valid(text)
    assert BytesFormat(encoding=encoding).try_read_bytes(text) is None
    # Its UTF-8, where there is one, is refused for the same, an index counting octets.
    if "\ud800" not in text:
        octets = text.encode()
        moved = None if index is None else len(text[:index].encode())
        assert _refusal(octets, encoding) == (reason, moved)
        assert fmt.try_read_bytes(octets) is None


@pytest.mark.parametrize(
    ("octets", "encoding", "reason", "index"),
    [
        # An octet beyond ASCII is outside every alphabet, and no ``=``.
        (b"\xffAAA", "base64", "CHARACTER", 0),
        (b"AA\xbd=", "base64", "CHARACTER", 2),
        # The characters UTF-8 decodes them to are counted, each maximal subpart one.
        (b"\xe2\x82AAA", "base64", "CHARACTER", 0),
        (b"\xe2\x82AA", "base64", "LENGTH", None),
        (b"\xed\xa0\x80A", "base64", "CHARACTER", 0),
        (b"\xed\xa0\x80AAAAA==", "base32", "LENGTH", None),
        (b"\xed\xa0\x80AAA==", "base32", "PADDING", 6),
        (b"\xc3\xa9AAAAA==", "base32", "PADDING", 7),
        (b"0\xc3", "base16", "CHARACTER", 1),
    ],
)
def test_octets_that_are_no_text_of_the_encoding_are_refused_at_an_octet(
    octets: bytes, encoding: Any, reason: str, index: int | None
) -> None:
    assert _refusal(octets, encoding) == (reason, index)
    assert _refusal(bytearray(octets), encoding) == (reason, index)
    assert FORMATS[encoding].try_read_bytes(memoryview(octets)) is None


@pytest.mark.parametrize("wrong", [None, 1, ["A"], 1.5, ("A",)])
def test_a_text_is_a_str_or_octets(wrong: Any) -> None:
    fmt = FORMATS["base64"]
    for read in (fmt.read_bytes, fmt.try_read_bytes, fmt.is_valid, fmt.read_str, fmt.try_read_str):
        with pytest.raises(TypeError, match="the text must be a str, bytes"):
            read(wrong)
    writes: tuple[Callable[[Any], object], ...] = (fmt.write_str, fmt.is_writable_str)
    for write in writes:
        with pytest.raises(TypeError, match="the text must be a str"):
            write(wrong)
        with pytest.raises(TypeError, match="the text must be a str"):
            write(b"AAAA")


def test_octets_are_read_as_the_bytes_a_view_holds_in_a_row() -> None:
    fmt = FORMATS["base16"]
    assert fmt.read_bytes(memoryview(b"0a0b").cast("c")) == b"\n\x0b"
    assert fmt.read_bytes(memoryview(b"0a0b0c0d").cast("B", (2, 4))) == b"\n\x0b\x0c\x0d"
    with pytest.raises(TypeError, match="one run of bytes"):
        fmt.read_bytes(memoryview(b"0a0b")[::2])
    with pytest.raises(TypeError, match="not of wider items"):
        fmt.read_bytes(memoryview(b"0a0b").cast("H"))


def test_a_str_that_is_a_subclass_is_read_as_the_str_it_is() -> None:
    class Text(str):
        __slots__ = ()

    fmt = FORMATS["base64"]
    assert fmt.read_bytes(Text("TWFu")) == b"Man"
    assert fmt.read_bytes(Text("xTWFu"), 1) == b"Man"
    assert _refusal(Text("TWF"), "base64") == ("LENGTH", None)
    assert type(fmt.read_str(Text("TWFu"))) is str
    assert type(fmt.write_str(Text("TWFu"))) is str


@pytest.mark.parametrize("wrong", ["base65", "BASE64", "", "base64 ", "hex", "x" * 10_000])
def test_an_encoding_that_is_none_of_the_four_is_a_value_error_that_does_not_quote_it(
    wrong: str,
) -> None:
    expected = "the encoding is one of base64, base64url, base32, base16"
    with pytest.raises(ValueError, match=expected) as caught:
        BytesFormat(encoding=wrong)  # type: ignore[arg-type]
    assert str(caught.value) == expected


@pytest.mark.parametrize("wrong", [None, 64, b"base64", ["base64"]])
def test_an_encoding_that_is_no_str_is_a_type_error(wrong: Any) -> None:
    with pytest.raises(TypeError, match="the encoding must be a str"):
        BytesFormat(encoding=wrong)


def test_takes_its_text_by_place_and_its_options_by_name_alone() -> None:
    fmt = FORMATS["base64"]
    for method in (fmt.read_bytes, fmt.try_read_bytes, fmt.is_valid, fmt.read_str):
        parameters = inspect.signature(method).parameters
        assert list(parameters) == ["text", "pos", "endpos"]
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    for valued in (fmt.read_value, fmt.try_read_value):
        parameters = inspect.signature(valued).parameters
        assert list(parameters) == ["text", "value", "pos", "endpos"]
        assert parameters["value"].kind is inspect.Parameter.POSITIONAL_ONLY
    made = inspect.signature(BytesFormat).parameters.values()
    assert all(parameter.kind is inspect.Parameter.KEYWORD_ONLY for parameter in made)
    with pytest.raises(TypeError):
        BytesFormat("base64")  # type: ignore[call-arg]


def test_a_lone_surrogate_is_a_character_that_is_none() -> None:
    for encoding in BYTES_ENCODINGS:
        quantum = QUANTA[encoding]
        assert _refusal("\ud800" + quantum[1:], encoding) == ("CHARACTER", 0)
        assert _refusal(quantum[:-1] + "\udfff", encoding) == ("CHARACTER", len(quantum) - 1)
    # A high surrogate and a low one after it are two lone ones in a ``str``, a code point each.
    pair = chr(0xD83D) + chr(0xDE00)
    assert len(pair) == 2
    fmt = BytesFormat(encoding="base16", max_length=0)
    assert fmt.try_read_bytes(pair) is None
    with pytest.raises(BytesConstraintError) as caught:
        fmt.read_bytes(pair)
    assert (caught.value.constraint, caught.value.count) == ("MAX_LENGTH", 1)


def test_a_write_takes_the_three_kinds_of_octets() -> None:
    octets = bytes(range(256))
    for encoding in BYTES_ENCODINGS:
        fmt = FORMATS[encoding]
        expected = fmt.write_bytes(octets)
        assert fmt.write_bytes(bytearray(octets)) == expected
        assert fmt.write_bytes(memoryview(octets)) == expected
        assert fmt.write_value(memoryview(octets)) == expected
        assert fmt.read_bytes(expected) == octets
        # A view that is not bytes in a row is read as the bytes it holds.
        assert fmt.write_bytes(memoryview(octets)[::2]) == fmt.write_bytes(octets[::2])
        assert fmt.write_bytes(memoryview(octets).cast("B", (16, 16))) == expected
        # Of any item type, a type checker's ``memoryview[bytes]`` included.
        assert fmt.write_bytes(memoryview(b"a").cast("c")) == fmt.write_bytes(b"a")
        wide = b"\x01\x00\x00\x00\x02\x00\x00\x00"
        assert fmt.write_bytes(memoryview(wide).cast("I")) == fmt.write_bytes(wide)
        assert fmt.is_writable_bytes(memoryview(wide).cast("I"))


@pytest.mark.parametrize("wrong", ["AAAA", None, 1, [1], (1, 2), range(3), 1.5])
def test_octets_are_not_a_str_or_anything_else(wrong: Any) -> None:
    for encoding in BYTES_ENCODINGS:
        fmt = FORMATS[encoding]
        for write in (fmt.write_bytes, fmt.write_value, fmt.is_writable_bytes):
            with pytest.raises(TypeError, match="the octets must be bytes"):
                write(wrong)


def test_writes_what_rfc_4648_section_10_writes_in_upper_case_except_base16() -> None:
    assert FORMATS["base16"].write_bytes(b"foobar") == "666f6f626172"
    assert FORMATS["base32"].write_bytes(b"foobar") == "MZXW6YTBOI======"
    assert FORMATS["base64"].write_bytes(b"fooba") == "Zm9vYmE="
    assert FORMATS["base64"].write_bytes(b"\xfb\xff") == "+/8="
    assert FORMATS["base64url"].write_bytes(b"\xfb\xff") == "-_8="
    assert type(FORMATS["base64"].write_bytes(b"")) is str
    # Under missing padding the write still pads.
    assert BytesFormat(allow_missing_padding=True).write_bytes(b"M") == "TQ=="
