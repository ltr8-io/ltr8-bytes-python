"""The refusals: each message whole, what they carry, and that they pickle and keep no text."""

import copy
import pickle
from typing import Any

import pytest

from ltr8.bytes import (
    BytesConstraintError,
    BytesError,
    BytesParser,
    BytesSyntaxError,
    parse_bytes,
)

# What stands before the part read, so that its index is not its place in the part, and the
# characters that a message quotes: ASCII, a control character, one beyond ASCII, one beyond
# U+FFFF, a lone surrogate, and a quote.
BEFORE = "\U000000e9\U0001f600 "


def _syntax(text: str, encoding: Any, *options: int) -> BytesSyntaxError:
    with pytest.raises(BytesSyntaxError) as caught:
        parse_bytes(text, encoding, *options)
    return caught.value


@pytest.mark.parametrize(
    ("character", "shown"),
    [
        ("$", "'$'"),
        ("\n", "'\\n'"),
        ("\x00", "'\\x00'"),
        ("\x7f", "'\\x7f'"),
        ("\U000000e9", "'\\xe9'"),
        ("\U0000ff21", "'\\uff21'"),
        ("\U0001f600", "'\\U0001f600'"),
        ("\ud800", "'\\ud800'"),
        ("'", '"\'"'),
        ("\\", "'\\\\'"),
        ("-", "'-'"),
    ],
)
def test_the_message_of_a_character_shows_it_as_an_escape(character: str, shown: str) -> None:
    start = len(BEFORE)
    error = _syntax(BEFORE + "AA" + character + "A", "base64", start)
    assert (error.reason, error.index) == ("CHARACTER", start + 2)
    assert str(error) == (
        f"the character at index {start + 2}, {shown}, is not of the base64 alphabet"
    )
    error = _syntax(BEFORE + "AA" + character + "A", "base16", start)
    assert (
        str(error) == f"the character at index {start + 2}, {shown}, is not of the base16 alphabet"
    )
    error = _syntax(BEFORE + "AA" + character + "AAAAA", "base32", start)
    assert (
        str(error) == f"the character at index {start + 2}, {shown}, is not of the base32 alphabet"
    )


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


def test_the_message_of_a_constraint_is_as_stated_and_quotes_no_text() -> None:
    text = "$" * 4_000_000
    for parser, message in (
        (
            BytesParser("base16", min_length=3_000_000),
            "the text holds 2000000 octets, fewer than min_length 3000000",
        ),
        (
            BytesParser("base16", max_length=1_000_000),
            "the text holds 2000000 octets, more than max_length 1000000",
        ),
        (BytesParser("base16", length=1), "the text holds 2000000 octets, and length is 1"),
    ):
        with pytest.raises(BytesConstraintError) as caught:
            parser.parse(text)
        assert str(caught.value) == message
        assert "$" not in str(caught.value)
    with pytest.raises(BytesConstraintError) as caught:
        parse_bytes("A" * 22_369_624, "base64")
    assert str(caught.value) == "the text holds 16777218 octets, more than max_length 16777216"
    assert caught.value.args == (str(caught.value), "MAX_LENGTH", 16_777_218)


def test_a_refusal_is_a_bytes_error_and_a_value_error() -> None:
    for error in (_syntax("A", "base64"), BytesConstraintError("m", "LENGTH", 1)):
        assert isinstance(error, BytesError)
        assert isinstance(error, ValueError)
    assert BytesSyntaxError.__mro__[1:3] == (BytesError, ValueError)
    assert BytesConstraintError.__mro__[1:3] == (BytesError, ValueError)


def test_a_refusal_for_length_has_no_index_and_the_others_have_one() -> None:
    assert _syntax("A", "base64").index is None
    assert _syntax("$AAA", "base64").index == 0
    assert _syntax("A=AA", "base64").index == 1
    assert _syntax("AA==A===", "base64").index == 4
    with pytest.raises(BytesConstraintError) as caught:
        BytesParser("base64", length=1).parse("AAAA")
    assert not hasattr(caught.value, "index")


def test_keeps_nothing_of_the_text() -> None:
    text = "the-secret\n" * 3 + "AAAA"
    error = _syntax(text, "base64")
    for held in (*error.args, vars(error).values()):
        assert "secret" not in repr(held)
    assert "secret" not in repr(error)
    assert "secret" not in str(error)
    with pytest.raises(BytesConstraintError) as caught:
        BytesParser("base64", length=1).parse(text)
    assert "secret" not in repr(caught.value)


def test_holds_the_text_by_its_traceback_alone() -> None:
    # As any exception's does: the frame of the caller holds it. ``with_traceback(None)`` lets go.
    error = _syntax("AAA\n", "base64")
    assert error.with_traceback(None).__traceback__ is None


def test_pickles_and_copies_whole() -> None:
    errors: list[BytesError] = [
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
