"""The refusals: each message whole, what they carry, and that they pickle and keep no text."""

import copy
import pickle
from typing import Any

import pytest

from ltr8.bytes import (
    BytesConstraintError,
    BytesFormat,
    BytesParserError,
    BytesSyntaxError,
    Octets,
)
from tests import FORMATS, STANDARD

# What stands before the part read, so that its index is not its place in the part, and the
# characters that a message quotes: ASCII, a control character, one beyond ASCII, one beyond
# U+FFFF, a lone surrogate, and a quote.
BEFORE = "\U000000e9\U0001f600 "


def _syntax(text: str | Octets, encoding: Any, *options: int) -> BytesSyntaxError:
    with pytest.raises(BytesSyntaxError) as caught:
        FORMATS[encoding].read(text, *options)
    return caught.value


@pytest.mark.parametrize(
    "character",
    ["$", "\n", "\x00", "\x7f", "\U000000e9", "\U0000ff21", "\U0001f600", "\ud800", "'", "\\", "-"],
)
def test_the_message_of_a_character_states_the_index_and_holds_nothing_of_the_text(
    character: str,
) -> None:
    start = len(BEFORE)
    for encoding, tail in (("base64", "A"), ("base16", "A"), ("base32", "AAAAA")):
        error = _syntax(BEFORE + "AA" + character + tail, encoding, start)
        assert (error.reason, error.index) == ("CHARACTER", start + 2)
        message = f"the character at index {start + 2} is not of the {encoding} alphabet"
        assert str(error) == message
        # The message is the same for every character, so it holds none of this one.
        assert character not in str(error)
        assert error.__cause__ is None
        assert error.__context__ is None


def test_the_messages_of_each_other_kind_of_refusal_are_these() -> None:
    start = len(BEFORE)
    cases = [
        (
            BEFORE + "AAA",
            "base64",
            "the length of the text, 3, is not a whole number of 4-character quanta of base64",
        ),
        (
            BEFORE + "AAAAA",
            "base64url",
            "the length of the text, 5, is not a whole number of 4-character quanta of base64url",
        ),
        (
            BEFORE + "AAAAAAA",
            "base32",
            "the length of the text, 7, is not a whole number of 8-character quanta of base32",
        ),
        (
            BEFORE + "A",
            "base16",
            "the length of the text, 1, is not a whole number of 2-character quanta of base16",
        ),
        (
            BEFORE + "A=AA",
            "base64",
            f"the = at index {start + 1} cannot end the text where it stands",
        ),
        (
            BEFORE + "AA=A",
            "base64url",
            f"the = at index {start + 2} cannot end the text where it stands",
        ),
        (
            BEFORE + "AAAAAA==",
            "base32",
            f"the run of = that ends the text, from index {start + 6}, has no quantum in base32",
        ),
        (
            BEFORE + "AAAAAAAA========",
            "base32",
            f"the run of = that ends the text, from index {start + 8}, has no quantum in base32",
        ),
        (BEFORE + "AA==AAAA", "base64", f"a character follows the padding, at index {start + 4}"),
        (
            BEFORE + "AAA=====",
            "base64url",
            f"a character follows the padding, at index {start + 4}",
        ),
    ]
    for text, encoding, message in cases:
        assert str(_syntax(text, encoding, start)) == message
        # A text written as given is refused in the same words.
        with pytest.raises(BytesSyntaxError) as caught:
            FORMATS[encoding].write_str(text[start:])
        assert caught.value.args == _syntax(text[start:], encoding).args


def test_the_messages_of_octets_state_their_index_and_their_length_in_characters() -> None:
    before = BEFORE.encode()
    start = len(before)
    assert str(_syntax(before + b"AA$A", "base64", start)) == (
        f"the character at index {start + 2} is not of the base64 alphabet"
    )
    # The length is of the characters UTF-8 decodes them to, each maximal subpart one.
    assert str(_syntax(b"\xed\xa0\x80AAAA", "base64")) == (
        "the length of the text, 7, is not a whole number of 4-character quanta of base64"
    )
    assert str(_syntax(b"\xc3\xa9AAAAA==", "base32")) == (
        "the run of = that ends the text, from index 7, has no quantum in base32"
    )


@pytest.mark.parametrize(
    ("octets", "characters"),
    [
        (b"\xc3\xa9AA", 3),
        ("\U0001f600AAAAA".encode(), 6),
        (b"\xe2\x82AA", 3),
        (b"\xff\xc3\xa9A", 3),
        (b"\xed\xa0\x80\xc3\xa9AAA", 7),
    ],
)
def test_the_length_of_octets_beyond_ascii_is_stated_in_characters_and_not_in_octets(
    octets: bytes, characters: int
) -> None:
    # Well-formed UTF-8 and ill-formed, each maximal subpart a character: their octets are more.
    assert len(octets) != characters
    stated = (
        f"the length of the text, {characters}, is not a whole number of 4-character quanta of "
        "base64"
    )
    before, after = "\u00e9 ".encode(), b"A\xff"
    for kind in (bytes, bytearray, memoryview):
        assert str(_syntax(kind(octets), "base64")) == stated
        larger = kind(before + octets + after)
        assert str(_syntax(larger, "base64", len(before), len(before) + len(octets))) == stated
        # The library's refusal, asked by a caller of its own, counts the range it is handed.
        handed = BytesFormat.DEFAULT_READ_REFUSAL.syntax(
            larger, len(before), len(before) + len(octets), STANDARD, "LENGTH", None
        )
        assert str(handed) == stated
    # Of a ``str``, the range's code points.
    text = octets.decode("utf-8", "replace")
    assert (
        str(BytesFormat.DEFAULT_READ_REFUSAL.syntax(text, 0, len(text), STANDARD, "LENGTH", None))
        == stated
    )


def test_the_message_of_a_length_under_missing_padding_names_the_one_character_left() -> None:
    fmt = BytesFormat(encoding="base64url", allow_missing_padding=True)
    with pytest.raises(BytesSyntaxError) as caught:
        fmt.read("TWFuT")
    assert str(caught.value) == (
        "the length of the text, 5, leaves one character in its last quantum of base64url, which "
        "holds no octet"
    )
    assert caught.value.args == (str(caught.value), "LENGTH", None)


def test_the_message_of_a_constraint_is_as_stated_and_quotes_no_text() -> None:
    text = "$" * 4_000_000
    for fmt, message in (
        (
            BytesFormat(encoding="base16", min_length=3_000_000),
            "the text holds 2000000 octets, fewer than min_length 3000000",
        ),
        (
            BytesFormat(encoding="base16", max_length=1_000_000),
            "the text holds 2000000 octets, more than max_length 1000000",
        ),
        (
            BytesFormat(encoding="base16", length=1),
            "the text holds 2000000 octets, and length is 1",
        ),
    ):
        for refused in (fmt.read, fmt.write_str):
            with pytest.raises(BytesConstraintError) as caught:
                refused(text)
            assert str(caught.value) == message
            assert "$" not in str(caught.value)
    with pytest.raises(BytesConstraintError) as caught:
        STANDARD.read("A" * 22_369_624)
    assert str(caught.value) == "the text holds 16777218 octets, more than max_length 16777216"
    assert caught.value.args == (str(caught.value), "MAX_LENGTH", 16_777_218, 16_777_216)
    assert caught.value.bound == 16_777_216


def test_the_message_of_a_write_of_octets_speaks_of_octets_to_write() -> None:
    for fmt, message in (
        (
            BytesFormat(encoding="base16", min_length=3),
            "there are 2 octets to write, fewer than min_length 3",
        ),
        (
            BytesFormat(encoding="base32", max_length=1),
            "there are 2 octets to write, more than max_length 1",
        ),
        (BytesFormat(length=1), "there are 2 octets to write, and length is 1"),
    ):
        for write in (fmt.write, fmt.write_value):
            with pytest.raises(BytesConstraintError) as caught:
                write(b"\xff\xfe")
            assert str(caught.value) == message
            assert caught.value.args[1:] == (caught.value.constraint, 2, caught.value.bound)


def test_a_constraint_carries_the_bound_it_was_held_to() -> None:
    cases = [
        (BytesFormat(encoding="base16", min_length=5), "AABB", "MIN_LENGTH", 5),
        (BytesFormat(encoding="base16", max_length=1), "AABB", "MAX_LENGTH", 1),
        (BytesFormat(encoding="base16", length=3), "AABB", "LENGTH", 3),
    ]
    for fmt, text, constraint, bound in cases:
        for refused in (
            fmt.read,
            fmt.write_str,
            lambda text, fmt=fmt: fmt.write(bytes.fromhex(text)),
        ):
            with pytest.raises(BytesConstraintError) as caught:
                refused(text)
            assert (caught.value.constraint, caught.value.bound) == (constraint, bound)
            assert caught.value.count == 2


def test_a_refusal_is_a_bytes_error_and_a_value_error() -> None:
    for error in (_syntax("A", "base64"), BytesConstraintError("m", "LENGTH", 1)):
        assert isinstance(error, BytesParserError)
        assert isinstance(error, ValueError)
    assert BytesSyntaxError.__mro__[1:3] == (BytesParserError, ValueError)
    assert BytesConstraintError.__mro__[1:3] == (BytesParserError, ValueError)


def test_a_refusal_for_length_has_no_index_and_the_others_have_one() -> None:
    assert _syntax("A", "base64").index is None
    assert _syntax("$AAA", "base64").index == 0
    assert _syntax("A=AA", "base64").index == 1
    assert _syntax("AA==A===", "base64").index == 4
    with pytest.raises(BytesConstraintError) as caught:
        BytesFormat(length=1).read("AAAA")
    assert not hasattr(caught.value, "index")


# A text of each encoding that carries a key, as a token does, in the alphabet of its form.
KEYS = {
    "base64": "c2VjcmV0S2V5MTIzNDU2",
    "base64url": "c2VjcmV0LV9LZXk-Pz8_",
    "base32": "ONSWG4TFOQWWK6ZRGI2TK===",
    "base16": "7365637265744b6579313233",
}
# A character that no message holds, beyond ASCII among them.
FAULTS = ("$", "\u00e9", "\U0001f600", "\ud800")


def _holds_nothing(error: BytesParserError, text: str) -> None:
    """No message, field, argument, cause, context or note holds a run of three characters."""
    shown = [repr(error), str(error), repr(error.args), repr(vars(error))]
    assert error.__cause__ is None
    assert error.__context__ is None
    assert not getattr(error, "__notes__", [])
    for at in range(len(text) - 2):
        run = text[at : at + 3]
        for one in shown:
            assert run not in one, (run, one)
    for character in set(text):
        if ord(character) > 0x7E:
            assert not any(character in one for one in shown)


def _refusals(encoding: Any, key: str) -> list[tuple[BytesParserError, str]]:
    """Every kind of refusal that a text of the key can have, each with its text."""
    found: list[tuple[BytesParserError, str]] = []
    texts = [key + "A", key[:-1], key + "=", key + "=A"]
    texts += [key[:3] + fault + key[4:] for fault in FAULTS]
    texts += [key + fault + key for fault in FAULTS]
    texts += [key[:-4] + "A=AA", key[:-4] + "AA==" + key, key[:16] + "AAAAAA=="]
    for text in texts:
        for pos, endpos in ((0, 10**9), (2, len(text) - 1)):
            for given in (text, text.encode() if "\ud800" not in text else text):
                try:
                    FORMATS[encoding].read(given, pos, endpos)
                except BytesSyntaxError as error:
                    found.append((error, text))
        for fmt in (
            BytesFormat(encoding=encoding, length=1),
            BytesFormat(encoding=encoding, min_length=1000),
            BytesFormat(encoding=encoding, max_length=1),
        ):
            for refused in (fmt.read, fmt.write_str):
                try:
                    refused(text)
                except BytesParserError as error:
                    found.append((error, text))
            try:
                fmt.write(text.encode("utf-8", "surrogatepass"))
            except BytesParserError as error:
                found.append((error, text))
    return found


@pytest.mark.parametrize("encoding", ["base64", "base64url", "base32", "base16"])
def test_a_refusal_holds_nothing_of_the_text_on_every_path(encoding: Any) -> None:
    refusals = _refusals(encoding, KEYS[encoding])
    kinds = {
        (error.reason if isinstance(error, BytesSyntaxError) else error.constraint)
        for error, _ in refusals
        if isinstance(error, BytesSyntaxError | BytesConstraintError)
    }
    assert {"LENGTH", "CHARACTER", "MIN_LENGTH", "MAX_LENGTH"} <= kinds
    if encoding != "base16":
        assert "PADDING" in kinds
    assert len(refusals) > 60
    for error, text in refusals:
        _holds_nothing(error, text)


def test_a_refusal_of_each_reason_is_made_where_it_is_raised_and_has_no_cause() -> None:
    # The decoder of the host refuses first, and its error is no cause of the one raised.
    for text in ("QUJD\n", "QUJD=", "QU=D", "QUJDRA=A"):
        error = _syntax(text, "base64")
        assert error.__cause__ is None
        assert error.__context__ is None
        assert error.__suppress_context__ is False


def test_holds_the_text_by_its_traceback_alone() -> None:
    # As any exception's does: the frame of the caller holds it. ``with_traceback(None)`` lets go.
    error = _syntax("AAA\n", "base64")
    assert error.with_traceback(None).__traceback__ is None


def test_pickles_and_copies_whole() -> None:
    errors: list[BytesParserError] = [
        _syntax("AAA$", "base64"),
        _syntax("AAA", "base32"),
        BytesConstraintError("the message", "MIN_LENGTH", 7),
    ]
    for error in errors:
        error.add_note("a note")
        for clone in (
            pickle.loads(pickle.dumps(error)),
            copy.copy(error),
            copy.deepcopy(error),
        ):
            assert type(clone) is type(error)
            assert clone.args == error.args
            assert str(clone) == str(error)
            assert vars(clone) == vars(error)
    syntax = pickle.loads(pickle.dumps(errors[0]))
    assert (syntax.reason, syntax.index) == ("CHARACTER", 3)
    constraint = pickle.loads(pickle.dumps(errors[2]))
    assert (constraint.constraint, constraint.count) == ("MIN_LENGTH", 7)
