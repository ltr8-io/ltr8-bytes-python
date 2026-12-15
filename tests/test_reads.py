"""What the suite cannot hold of a text's form: each character, the types, and what a read takes."""

import inspect
import string
from typing import Any

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesParser,
    BytesSyntaxError,
    bytes_text,
    is_valid_bytes,
    parse_bytes,
    try_parse_bytes,
)

ALPHABETS = {
    "base64": set(string.ascii_letters + string.digits + "+/"),
    "base64url": set(string.ascii_letters + string.digits + "-_"),
    "base32": set(string.ascii_uppercase + "234567"),
    "base16": set(string.hexdigits),
}
# A whole quantum of the encoding, whose first character is the one that a test changes.
QUANTA = {"base64": "AAAA", "base64url": "AAAA", "base32": "AAAAAAAA", "base16": "00"}


def _refusal(text: str, encoding: Any) -> tuple[str, int | None]:
    with pytest.raises(BytesSyntaxError) as caught:
        parse_bytes(text, encoding)
    return caught.value.reason, caught.value.index


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_character_of_the_alphabet_is_one_of_ascii_in_every_script(encoding: Any) -> None:
    # Every code point there is, in the first place of a quantum. What ``str.isalnum``, ``\w`` and
    # ``int(c, 16)`` take beyond ASCII is none of them, and no case of the suite tries each.
    quantum = QUANTA[encoding]
    accepted = {
        character
        for code_point in range(0x110000)
        if is_valid_bytes((character := chr(code_point)) + quantum[1:], encoding)
    }
    assert accepted == ALPHABETS[encoding]


def test_the_alphabets_are_the_standards() -> None:
    assert len(ALPHABETS["base64"]) == 64
    assert len(ALPHABETS["base64url"]) == 64
    assert len(ALPHABETS["base32"]) == 32
    assert len(ALPHABETS["base16"]) == 22
    # Each encoding takes the characters of its own and refuses the other's.
    assert parse_bytes("+/+/", "base64") == b"\xfb\xff\xbf"
    assert parse_bytes("-_-_", "base64url") == b"\xfb\xff\xbf"
    assert _refusal("-_-_", "base64") == ("CHARACTER", 0)
    assert _refusal("+/+/", "base64url") == ("CHARACTER", 0)
    assert _refusal("aaaaaaaa", "base32") == ("CHARACTER", 0)
    assert _refusal("AAAAAAA1", "base32") == ("CHARACTER", 7)
    assert parse_bytes("aAfF", "base16") == b"\xaa\xff"


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_empty_text_is_no_octets_and_no_refusal(encoding: Any) -> None:
    assert parse_bytes("", encoding) == b""
    assert try_parse_bytes("", encoding) == b""
    assert try_parse_bytes("", encoding) is not None
    assert is_valid_bytes("", encoding)
    assert bytes_text(b"", encoding) == ""
    assert BytesParser(encoding).parse("") == b""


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
    assert _refusal(text, encoding) == (reason, index)
    assert try_parse_bytes(text, encoding) is None
    assert not is_valid_bytes(text, encoding)
    assert BytesParser(encoding).try_parse(text) is None


@pytest.mark.parametrize(
    "wrong", [b"AAAA", bytearray(b"AAAA"), None, 1, ["A"], memoryview(b"AAAA")]
)
def test_a_text_is_a_str(wrong: Any) -> None:
    parser = BytesParser("base64")
    for read in (
        lambda text: parse_bytes(text, "base64"),
        lambda text: try_parse_bytes(text, "base64"),
        lambda text: is_valid_bytes(text, "base64"),
        parser.parse,
        parser.try_parse,
        parser.is_valid,
    ):
        with pytest.raises(TypeError, match="the text must be a str"):
            read(wrong)


def test_a_str_that_is_a_subclass_is_read_as_the_str_it_is() -> None:
    class Text(str):
        __slots__ = ()

    assert parse_bytes(Text("TWFu"), "base64") == b"Man"
    assert parse_bytes(Text("xTWFu"), "base64", 1) == b"Man"
    assert _refusal(Text("TWF"), "base64") == ("LENGTH", None)


@pytest.mark.parametrize("wrong", ["base65", "BASE64", "", "base64 ", "hex", "x" * 10_000])
def test_an_encoding_that_is_none_of_the_four_is_a_value_error_that_does_not_quote_it(
    wrong: str,
) -> None:
    expected = "the encoding is one of base64, base64url, base32, base16"
    for call in (
        lambda: parse_bytes("AAAA", wrong),  # type: ignore[arg-type]
        lambda: try_parse_bytes("AAAA", wrong),  # type: ignore[arg-type]
        lambda: is_valid_bytes("AAAA", wrong),  # type: ignore[arg-type]
        lambda: bytes_text(b"A", wrong),  # type: ignore[arg-type]
        lambda: BytesParser(wrong),  # type: ignore[arg-type]
    ):
        with pytest.raises(ValueError, match=expected) as caught:
            call()
        assert str(caught.value) == expected


@pytest.mark.parametrize("wrong", [None, 64, b"base64", ["base64"]])
def test_an_encoding_that_is_no_str_is_a_type_error(wrong: Any) -> None:
    for call in (
        lambda: parse_bytes("AAAA", wrong),
        lambda: try_parse_bytes("AAAA", wrong),
        lambda: is_valid_bytes("AAAA", wrong),
        lambda: bytes_text(b"A", wrong),
        lambda: BytesParser(wrong),
    ):
        with pytest.raises(TypeError, match="the encoding must be a str"):
            call()


def test_takes_its_text_and_encoding_by_place_alone() -> None:
    parser = BytesParser("base64")
    for read in (parse_bytes, try_parse_bytes, is_valid_bytes):
        parameters = inspect.signature(read).parameters
        assert list(parameters) == ["text", "encoding", "pos", "endpos"]
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["encoding"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    for method in (parser.parse, parser.try_parse, parser.is_valid):
        parameters = inspect.signature(method).parameters
        assert list(parameters) == ["text", "pos", "endpos"]
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY


def test_a_lone_surrogate_is_a_character_that_is_none() -> None:
    for encoding in BYTES_ENCODINGS:
        quantum = QUANTA[encoding]
        assert _refusal("\ud800" + quantum[1:], encoding) == ("CHARACTER", 0)
        assert _refusal(quantum[:-1] + "\udfff", encoding) == ("CHARACTER", len(quantum) - 1)
    # A high surrogate and a low one after it are two lone ones in a ``str``, a code point each.
    pair = chr(0xD83D) + chr(0xDE00)
    assert len(pair) == 2
    parser = BytesParser("base16", max_length=0)
    assert parser.try_parse(pair) is None
    with pytest.raises(BytesConstraintError) as caught:
        parser.parse(pair)
    assert (caught.value.constraint, caught.value.count) == ("MAX_LENGTH", 1)


def test_bytes_text_takes_the_three_kinds_of_octets() -> None:
    octets = bytes(range(256))
    for encoding in BYTES_ENCODINGS:
        expected = bytes_text(octets, encoding)
        assert bytes_text(bytearray(octets), encoding) == expected
        assert bytes_text(memoryview(octets), encoding) == expected
        assert parse_bytes(expected, encoding) == octets
        # A view that is not bytes in a row is read as the bytes it holds.
        assert bytes_text(memoryview(octets)[::2], encoding) == bytes_text(octets[::2], encoding)
        assert bytes_text(memoryview(octets).cast("B", (16, 16)), encoding) == expected
        # Of any item type, a type checker's ``memoryview[bytes]`` included.
        assert bytes_text(memoryview(b"a").cast("c"), encoding) == bytes_text(b"a", encoding)
        assert bytes_text(memoryview(b"\x01\x00\x00\x00\x02\x00\x00\x00").cast("I"), encoding) == (
            bytes_text(b"\x01\x00\x00\x00\x02\x00\x00\x00", encoding)
        )


@pytest.mark.parametrize("wrong", ["AAAA", None, 1, [1], (1, 2), range(3), 1.5])
def test_octets_are_not_a_str_or_anything_else(wrong: Any) -> None:
    for encoding in BYTES_ENCODINGS:
        with pytest.raises(TypeError, match="the octets must be bytes"):
            bytes_text(wrong, encoding)


def test_writes_what_rfc_4648_section_10_writes_in_upper_case_except_base16() -> None:
    assert bytes_text(b"foobar", "base16") == "666f6f626172"
    assert bytes_text(b"foobar", "base32") == "MZXW6YTBOI======"
    assert bytes_text(b"fooba", "base64") == "Zm9vYmE="
    assert bytes_text(b"\xfb\xff", "base64") == "+/8="
    assert bytes_text(b"\xfb\xff", "base64url") == "-_8="
    assert type(bytes_text(b"", "base64")) is str
