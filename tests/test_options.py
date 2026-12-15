"""The options of a parser: what makes none, what each judges, and what a parser holds."""

import copy
import enum
import pickle
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesParser,
    BytesSyntaxError,
    is_valid_bytes,
    parse_bytes,
)

MIB = 1024 * 1024
UPPER = 128 * MIB


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"length": -1}, "length is below 0"),
        ({"min_length": -1}, "min_length is below 0"),
        ({"max_length": -1}, "max_length is below 0"),
        ({"length": UPPER + 1}, f"length is above {UPPER}, the upper bound"),
        ({"min_length": UPPER + 1}, f"min_length is above {UPPER}, the upper bound"),
        ({"max_length": UPPER + 1}, f"max_length is above {UPPER}, the upper bound"),
        ({"length": 10**30}, f"length is above {UPPER}, the upper bound"),
        ({"max_length": 10**5000}, f"max_length is above {UPPER}, the upper bound"),
        ({"min_length": -(10**5000)}, "min_length is below 0"),
        # A minimum above the maximum, which is 16 MiB where nothing else sets it.
        ({"min_length": 16 * MIB + 1}, "min_length is above max_length, set or by default"),
        ({"min_length": 2, "max_length": 1}, "min_length is above max_length, set or by default"),
        ({"min_length": 1, "max_length": 0}, "min_length is above max_length, set or by default"),
        # An exact number outside the two.
        ({"length": 1, "min_length": 2}, "length is below min_length"),
        # Where the number that is above is 0 or the one that is below it is.
        ({"length": 0, "min_length": 1}, "length is below min_length"),
        ({"length": 1, "max_length": 0}, "length is above max_length"),
        ({"length": 2, "max_length": 1}, "length is above max_length"),
        ({"length": 16 * MIB + 1, "max_length": 16 * MIB}, "length is above max_length"),
    ],
)
def test_options_that_admit_nothing_make_no_parser(
    encoding: Any, options: dict[str, int], message: str
) -> None:
    with pytest.raises(ValueError, match="^" + message + "$") as caught:
        BytesParser(encoding, **options)
    assert str(caught.value) == message
    assert type(caught.value) is ValueError


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"length": 0},
        {"max_length": 0},
        {"min_length": 0},
        {"length": UPPER},
        {"max_length": UPPER},
        {"min_length": UPPER, "max_length": UPPER},
        {"min_length": 16 * MIB},
        {"length": 20 * MIB},
        # A length needs no maximum beside it: it is a choice of one size.
        {"length": 20 * MIB, "min_length": 20 * MIB},
        {"length": 20 * MIB, "min_length": 1},
        {"min_length": 20 * MIB, "max_length": 20 * MIB},
        {"min_length": 1, "max_length": 1, "length": 1},
        {"length": 16 * MIB, "max_length": 16 * MIB},
    ],
)
def test_options_that_admit_something_make_a_parser(options: dict[str, int]) -> None:
    for encoding in BYTES_ENCODINGS:
        parser = BytesParser(encoding, **options)
        assert (parser.length, parser.min_length, parser.max_length) == (
            options.get("length"),
            options.get("min_length"),
            options.get("max_length"),
        )
        assert parser.encoding == encoding


@pytest.mark.parametrize("wrong", [1.0, 3.5, "3", b"3", object(), [3], True, False, Decimal(3)])
def test_an_option_that_is_no_whole_number_is_a_type_error(wrong: Any) -> None:
    for name in ("length", "min_length", "max_length"):
        with pytest.raises(TypeError) as caught:
            BytesParser("base64", **{name: wrong})
        assert str(caught.value) == f"{name} must be an int, not {type(wrong).__name__}"


def test_an_option_of_none_is_an_option_that_is_not_set() -> None:
    assert BytesParser("base64", length=None, min_length=None, max_length=None) == BytesParser(
        "base64"
    )
    assert BytesParser("base64", max_length=0).parse("") == b""


def test_a_float_and_a_fraction_are_no_options_though_they_equal_a_whole_number() -> None:
    wrong: Any
    for wrong in (2.0, Fraction(2, 1), Decimal(2)):
        with pytest.raises(TypeError):
            BytesParser("base16", length=wrong)


class Number(enum.IntEnum):
    TWO = 2


def test_a_parser_holds_plain_ints_and_not_the_callers_objects() -> None:
    parser = BytesParser("base16", length=Number.TWO, min_length=Number.TWO)
    assert type(parser.length) is int
    assert type(parser.min_length) is int
    assert repr(parser) == "BytesParser('base16', length=2, min_length=2)"
    assert pickle.loads(pickle.dumps(parser)) == parser
    assert b"Number" not in pickle.dumps(parser)
    assert parser == BytesParser("base16", length=2, min_length=2)


def test_a_parser_pickles_as_its_options_alone() -> None:
    # Not the form it reads by, which holds a compiled pattern of a private module.
    data = pickle.dumps(BytesParser("base32", length=3))
    assert b"_forms" not in data
    assert b"Form" not in data
    assert len(data) < 200


def test_the_encoding_is_held_as_the_librarys_own_str() -> None:
    class Name(str):
        __slots__ = ()

    parser = BytesParser(Name("base64"))  # type: ignore[arg-type]
    held: Any = parser.encoding
    assert type(held) is str
    assert "Name" not in repr(parser)
    assert parser == BytesParser("base64")


def test_two_parsers_of_the_same_options_are_equal_hash_alike_and_copy_whole() -> None:
    first = BytesParser("base32", min_length=1, max_length=9)
    second = BytesParser("base32", max_length=9, min_length=1)
    assert first == second
    assert hash(first) == hash(second)
    assert len({first, second}) == 1
    for other in (
        BytesParser("base16", min_length=1, max_length=9),
        BytesParser("base32", min_length=1, max_length=8),
        BytesParser("base32", min_length=2, max_length=9),
        BytesParser("base32", min_length=1, max_length=9, length=5),
        BytesParser("base32"),
    ):
        assert first != other
    assert first != "base32"
    assert first.__eq__(3) is NotImplemented
    assert repr(first) == "BytesParser('base32', min_length=1, max_length=9)"
    assert repr(BytesParser("base64url")) == "BytesParser('base64url')"
    for clone in (copy.copy(first), copy.deepcopy(first), pickle.loads(pickle.dumps(first))):
        assert clone == first


def test_a_parser_is_immutable() -> None:
    parser = BytesParser("base64")
    for name in ("encoding", "length", "min_length", "max_length", "other"):
        with pytest.raises(AttributeError):
            setattr(parser, name, 1)
    assert not hasattr(parser, "__dict__")


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_each_option_judges_the_octets_and_names_the_first_it_breaks(
    encoding: Any,
) -> None:
    text = {"base64": "TWFu", "base64url": "TWFu", "base32": "ORSXG5A=", "base16": "666f6f"}[
        encoding
    ]
    held = 3 if encoding != "base32" else 4
    options: Any
    for options, constraint in (
        ({"min_length": held + 1}, "MIN_LENGTH"),
        ({"max_length": held - 1}, "MAX_LENGTH"),
        ({"length": held + 1}, "LENGTH"),
        ({"length": held - 1}, "LENGTH"),
        # The first of the three, where more than one is broken.
        ({"min_length": held + 1, "max_length": held + 1}, "MIN_LENGTH"),
        ({"min_length": 0, "max_length": held - 1, "length": held - 1}, "MAX_LENGTH"),
        ({"min_length": held + 1, "max_length": held + 1, "length": held + 1}, "MIN_LENGTH"),
        ({"max_length": held + 1, "length": held + 1}, "LENGTH"),
    ):
        parser = BytesParser(encoding, **options)
        assert parser.try_parse(text) is None
        assert not parser.is_valid(text)
        with pytest.raises(BytesConstraintError) as caught:
            parser.parse(text)
        assert (caught.value.constraint, caught.value.count) == (constraint, held)
    for options in ({"length": held}, {"min_length": held}, {"max_length": held}, {}):
        assert len(BytesParser(encoding, **options).parse(text)) == held


def test_the_default_maximum_is_16_mib_unless_a_length_is_set() -> None:
    # A text of 16 MiB and one octet more, as a size and not as a text: the parser of an exact
    # number of that many octets admits them, the default does not (``test_limits.py`` reads them).
    assert BytesParser("base64", length=16 * MIB + 1).length == 16 * MIB + 1
    with pytest.raises(ValueError, match="above max_length"):
        BytesParser("base64", min_length=16 * MIB + 1)
    assert BytesParser("base64", min_length=16 * MIB).max_length is None


def test_violation_judges_a_number_of_octets_and_names_nothing_of_their_content() -> None:
    parser = BytesParser("base64", min_length=2, max_length=4)
    assert parser.violation(b"") == "MIN_LENGTH"
    assert parser.violation(b"a") == "MIN_LENGTH"
    assert parser.violation(b"ab") is None
    assert parser.violation(bytearray(b"abcd")) is None
    assert parser.violation(memoryview(b"abcde")) == "MAX_LENGTH"
    # A view of items of 4 octets is judged by its octets.
    assert parser.violation(memoryview(b"abcdefgh").cast("I")) == "MAX_LENGTH"
    assert BytesParser("base64", length=3).violation(b"abc") is None
    assert BytesParser("base64", length=3).violation(b"ab") == "LENGTH"
    assert BytesParser("base64").violation(b"x" * (16 * MIB)) is None
    assert BytesParser("base64").violation(b"x" * (16 * MIB + 1)) == "MAX_LENGTH"
    assert BytesParser("base64", length=20 * MIB).violation(b"") == "LENGTH"
    for wrong in ("ab", None, 3, [1]):
        with pytest.raises(TypeError, match="the octets must be bytes"):
            parser.violation(wrong)  # type: ignore[arg-type]


def test_the_default_parser_and_the_plain_reads_judge_alike() -> None:
    assert parse_bytes("TWFu", "base64") == BytesParser("base64").parse("TWFu")
    assert is_valid_bytes("TWFu", "base64") is BytesParser("base64").is_valid("TWFu")


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_options_are_judged_before_the_length_and_before_any_character(encoding: Any) -> None:
    # Each text is malformed in a way, and the options refuse it first, by its size.
    quantum = {"base64": 4, "base64url": 4, "base32": 8, "base16": 2}[encoding]
    broken = ["$" * (quantum * 3), "$" * (quantum * 3 + 1), "=" * quantum, "\U000000e9" * quantum]
    for text in broken:
        for options, constraint in (
            ({"max_length": 0}, "MAX_LENGTH"),
            ({"length": 1000}, "LENGTH"),
            ({"min_length": 1000}, "MIN_LENGTH"),
        ):
            with pytest.raises(BytesConstraintError) as caught:
                BytesParser(encoding, **options).parse(text)
            assert caught.value.constraint == constraint
    # Where the options admit it, the length is the next to be judged, and then the characters.
    with pytest.raises(BytesSyntaxError) as syntax:
        BytesParser(encoding).parse("$" * (quantum + 1))
    assert syntax.value.reason == "LENGTH"
    with pytest.raises(BytesSyntaxError) as syntax:
        BytesParser(encoding).parse("$" * quantum)
    assert syntax.value.reason == "CHARACTER"


def test_the_count_is_the_code_points_less_the_padding() -> None:
    def counted(text: str, encoding: Any) -> int:
        with pytest.raises(BytesConstraintError) as caught:
            BytesParser(encoding, max_length=0).parse(text)
        return caught.value.count

    # ``TW$=`` counts two. A character counts one however many octets of UTF-8 it takes, and so does
    # a lone surrogate.
    assert counted("TW$=", "base64") == 2
    assert counted("TW$=", "base64url") == 2
    assert counted("\U000000e9AAA", "base64") == 3
    assert counted("\U0001f600AAA", "base64") == 3
    assert counted("\ud800AAA", "base64") == 3
    # Two ``=`` at most are padding in base64, so the third is a character of the count.
    assert counted("AAA===", "base64") == 4 * 6 // 8
    assert counted("A=======", "base32") == (8 - 6) * 5 // 8
    # Base16 has no padding, so ``=`` is a character.
    assert counted("AA=", "base16") == 3 * 4 // 8


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_maximum_of_0_is_shown_as_0_and_not_as_the_default(encoding: Any) -> None:
    with pytest.raises(BytesConstraintError) as caught:
        BytesParser(encoding, max_length=0).parse("TWFu" if encoding != "base16" else "4d")
    assert caught.value.constraint == "MAX_LENGTH"
    assert str(caught.value).endswith("more than max_length 0")
    # Where no maximum is set the message shows the default, and where a length is set it does not
    # speak of a maximum.
    with pytest.raises(BytesConstraintError) as default:
        parse_bytes("A" * (16 * MIB * 4 // 3 + 4), "base64")
    assert str(default.value).endswith(f"more than max_length {16 * MIB}")
    with pytest.raises(BytesConstraintError) as exact:
        BytesParser(encoding, length=0).parse("TWFu" if encoding != "base16" else "4d")
    assert exact.value.constraint == "LENGTH"
    assert str(exact.value).endswith("and length is 0")


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_part_of_no_characters_is_a_text_that_is_valid_and_reads_to_no_octets(
    encoding: Any,
) -> None:
    # The empty part is a text, and its octets, b"", are false: it is no refusal.
    assert is_valid_bytes("TWFu", encoding, 4) is True
    assert is_valid_bytes("TWFu", encoding, 0, 0) is True
    assert is_valid_bytes("", encoding) is True
    assert parse_bytes("TWFu", encoding, 4) == b""
    parser = BytesParser(encoding)
    assert parser.is_valid("TWFu", 4) is True
    assert parser.try_parse("TWFu", 4) == b""
    assert parser.try_parse("TWFu", 4) is not None
    # And a parser that wants an octet refuses it, and says why.
    wanting = BytesParser(encoding, min_length=1)
    assert wanting.is_valid("TWFu", 4) is False
    assert wanting.try_parse("TWFu", 4) is None
    # A text that is no text is not valid, and a text of the other encoding is not.
    assert is_valid_bytes("T$Fu", encoding) is False
