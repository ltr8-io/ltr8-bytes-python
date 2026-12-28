"""The options of a format: what makes none, what each judges, and what a format holds."""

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
    BytesFormat,
    BytesSyntaxError,
)
from tests import FORMATS, STANDARD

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
def test_options_that_admit_nothing_make_no_format(
    encoding: Any, options: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match="^" + message + "$") as caught:
        BytesFormat(encoding=encoding, **options)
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
def test_options_that_admit_something_make_a_format(options: dict[str, Any]) -> None:
    for encoding in BYTES_ENCODINGS:
        fmt = BytesFormat(encoding=encoding, **options)
        # A minimum that is not set is 0, and a maximum that is not set is None: the bound in force
        # is then the default, or the upper bound beside a length.
        assert (fmt.length, fmt.min_length, fmt.max_length) == (
            options.get("length"),
            options.get("min_length", 0),
            options.get("max_length"),
        )
        assert fmt.encoding == encoding
        assert fmt.allow_missing_padding is False


@pytest.mark.parametrize("encoding", ["base32", "base16"])
def test_missing_padding_set_makes_no_format_of_base32_or_base16(encoding: Any) -> None:
    message = (
        f"allow_missing_padding is an option of base64 and base64url, and {encoding} does not "
        "take it"
    )
    with pytest.raises(ValueError, match="^" + message + "$") as caught:
        BytesFormat(encoding=encoding, allow_missing_padding=True)
    assert type(caught.value) is ValueError
    # Set to False it is the format of no option.
    assert BytesFormat(encoding=encoding, allow_missing_padding=False) == FORMATS[encoding]
    for taking in ("base64", "base64url"):
        fmt = BytesFormat(encoding=taking, allow_missing_padding=True)
        assert fmt.allow_missing_padding is True
        assert fmt != FORMATS[taking]


@pytest.mark.parametrize("wrong", [1, 0, None, "true", 1.0])
def test_missing_padding_is_a_bool_and_nothing_else(wrong: Any) -> None:
    with pytest.raises(TypeError) as caught:
        BytesFormat(allow_missing_padding=wrong)
    assert str(caught.value) == f"allow_missing_padding must be a bool, not {type(wrong).__name__}"


class _PosingAsBool:
    """An object whose ``__class__`` says it is a ``bool``, which ``isinstance`` would believe."""

    @property  # type: ignore[misc]
    def __class__(self) -> type:
        return bool

    def __bool__(self) -> bool:
        return True


def test_missing_padding_is_told_a_bool_by_its_own_type_and_not_by_its_class() -> None:
    posing: Any = _PosingAsBool()
    assert isinstance(posing, bool)
    with pytest.raises(TypeError) as caught:
        BytesFormat(allow_missing_padding=posing)
    assert str(caught.value) == "allow_missing_padding must be a bool, not _PosingAsBool"


@pytest.mark.parametrize("wrong", [1.0, 3.5, "3", b"3", object(), [3], True, False, Decimal(3)])
def test_an_option_that_is_no_whole_number_is_a_type_error(wrong: Any) -> None:
    for name in ("length", "min_length", "max_length"):
        with pytest.raises(TypeError) as caught:
            BytesFormat(encoding="base64", **{name: wrong})
        assert str(caught.value) == f"{name} must be an int, not {type(wrong).__name__}"


def test_an_option_of_none_is_an_option_that_is_not_set() -> None:
    unset = BytesFormat(encoding="base64", length=None, min_length=None, max_length=None)
    assert unset == BytesFormat() == STANDARD
    assert BytesFormat(encoding="base64", max_length=0).read("") == b""
    # A minimum of 0 is the minimum there is where none is set, and the same format.
    assert BytesFormat(min_length=0) == STANDARD
    assert STANDARD.min_length == 0
    assert type(STANDARD.min_length) is int
    assert STANDARD.max_length is None
    assert repr(BytesFormat(min_length=0)) == "BytesFormat()"
    # A maximum of the default is a maximum given, and not the same format, though it reads alike.
    assert BytesFormat(max_length=16 * MIB) != STANDARD
    assert BytesFormat(max_length=16 * MIB).max_length == 16 * MIB


def test_a_float_and_a_fraction_are_no_options_though_they_equal_a_whole_number() -> None:
    wrong: Any
    for wrong in (2.0, Fraction(2, 1), Decimal(2)):
        with pytest.raises(TypeError):
            BytesFormat(encoding="base16", length=wrong)


class Number(enum.IntEnum):
    TWO = 2


def test_a_format_holds_plain_ints_and_not_the_callers_objects() -> None:
    fmt = BytesFormat(encoding="base16", length=Number.TWO, min_length=Number.TWO)
    assert type(fmt.length) is int
    assert type(fmt.min_length) is int
    assert repr(fmt) == "BytesFormat(encoding='base16', length=2, min_length=2)"
    assert pickle.loads(pickle.dumps(fmt)) == fmt
    assert b"Number" not in pickle.dumps(fmt)
    assert fmt == BytesFormat(encoding="base16", length=2, min_length=2)


def test_a_format_pickles_as_its_options_alone() -> None:
    # Not the form it reads by, which holds a compiled pattern of a private module.
    data = pickle.dumps(BytesFormat(encoding="base32", length=3))
    assert b"_forms" not in data
    assert b"ltr8.bytes._" not in data
    assert b"Pattern" not in data
    assert len(data) < 200


def test_the_encoding_is_held_as_the_librarys_own_str() -> None:
    class Name(str):
        __slots__ = ()

    fmt = BytesFormat(encoding=Name("base64"))  # type: ignore[arg-type]
    held: Any = fmt.encoding
    assert type(held) is str
    assert "Name" not in repr(fmt)
    assert fmt == BytesFormat(encoding="base64")


def test_two_formats_of_the_same_options_are_equal_hash_alike_and_copy_whole() -> None:
    first = BytesFormat(encoding="base32", min_length=1, max_length=9)
    second = BytesFormat(encoding="base32", max_length=9, min_length=1)
    assert first == second
    assert hash(first) == hash(second)
    assert len({first, second}) == 1
    for other in (
        BytesFormat(encoding="base16", min_length=1, max_length=9),
        BytesFormat(encoding="base32", min_length=1, max_length=8),
        BytesFormat(encoding="base32", min_length=2, max_length=9),
        BytesFormat(encoding="base32", min_length=1, max_length=9, length=5),
        BytesFormat(encoding="base32"),
        BytesFormat(encoding="base64", min_length=1, max_length=9),
    ):
        assert first != other
    assert first != "base32"
    assert first.__eq__(3) is NotImplemented
    assert repr(first) == "BytesFormat(encoding='base32', min_length=1, max_length=9)"
    assert repr(BytesFormat(encoding="base64url")) == "BytesFormat(encoding='base64url')"
    assert repr(BytesFormat(allow_missing_padding=True)) == (
        "BytesFormat(allow_missing_padding=True)"
    )
    missing = BytesFormat(encoding="base64url", allow_missing_padding=True)
    assert pickle.loads(pickle.dumps(missing)) == missing
    assert missing != BytesFormat(encoding="base64url")
    for clone in (copy.copy(first), copy.deepcopy(first), pickle.loads(pickle.dumps(first))):
        assert clone == first


class _PosingAsFormat:
    """An object whose ``__class__`` says it is a format, which ``isinstance`` would believe."""

    @property  # type: ignore[misc]
    def __class__(self) -> type:
        return BytesFormat


def test_a_format_is_compared_with_a_format_by_its_type_and_not_by_its_class() -> None:
    posing: Any = _PosingAsFormat()
    assert isinstance(posing, BytesFormat)
    assert STANDARD.__eq__(posing) is NotImplemented
    assert posing != STANDARD


def test_a_format_is_immutable() -> None:
    fmt = BytesFormat(encoding="base64")
    names = ("encoding", "length", "min_length", "max_length", "allow_missing_padding", "_form")
    for name in (*names, "other"):
        with pytest.raises(AttributeError):
            setattr(fmt, name, 1)
        with pytest.raises(AttributeError):
            delattr(fmt, name)
    assert not hasattr(fmt, "__dict__")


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
        fmt = BytesFormat(encoding=encoding, **options)
        assert fmt.try_read(text) is None
        assert not fmt.is_valid(text)
        with pytest.raises(BytesConstraintError) as caught:
            fmt.read(text)
        assert (caught.value.constraint, caught.value.count) == (constraint, held)
    for options in ({"length": held}, {"min_length": held}, {"max_length": held}, {}):
        assert len(BytesFormat(encoding=encoding, **options).read(text)) == held


def test_the_default_maximum_is_16_mib_unless_a_length_is_set() -> None:
    # A text of 16 MiB and one octet more, as a size and not as a text: the format of an exact
    # number of that many octets admits them, the default does not (``test_limits.py`` reads them).
    assert BytesFormat(encoding="base64", length=16 * MIB + 1).length == 16 * MIB + 1
    with pytest.raises(ValueError, match="above max_length"):
        BytesFormat(encoding="base64", min_length=16 * MIB + 1)
    assert BytesFormat(encoding="base64", min_length=16 * MIB).max_length is None
    # Beside a length the bound in force is the upper bound, which no length is above, so a
    # minimum up to it is admitted beside one, and the accessor still answers None.
    beside = BytesFormat(length=20 * MIB, min_length=20 * MIB)
    assert beside.max_length is None


def _write_refusal(fmt: BytesFormat, octets: Any) -> tuple[str, int, int | None] | None:
    try:
        fmt.write(octets)
    except BytesConstraintError as error:
        return error.constraint, error.count, error.bound
    return None


def test_a_write_judges_a_number_of_octets_and_names_nothing_of_their_content() -> None:
    fmt = BytesFormat(encoding="base64", min_length=2, max_length=4)
    assert _write_refusal(fmt, b"") == ("MIN_LENGTH", 0, 2)
    assert _write_refusal(fmt, b"a") == ("MIN_LENGTH", 1, 2)
    assert _write_refusal(fmt, b"ab") is None
    assert _write_refusal(fmt, bytearray(b"abcd")) is None
    assert _write_refusal(fmt, memoryview(b"abcde")) == ("MAX_LENGTH", 5, 4)
    # A view of items of 4 octets is judged by its octets.
    assert _write_refusal(fmt, memoryview(b"abcdefgh").cast("I")) == ("MAX_LENGTH", 8, 4)
    assert not fmt.is_writable(memoryview(b"abcdefgh").cast("I"))
    assert fmt.is_writable(memoryview(b"abcd").cast("I"))
    assert _write_refusal(BytesFormat(length=3), b"abc") is None
    assert _write_refusal(BytesFormat(length=3), b"ab") == ("LENGTH", 2, 3)
    assert STANDARD.is_writable(b"x" * (16 * MIB))
    assert _write_refusal(STANDARD, b"x" * (16 * MIB + 1)) == ("MAX_LENGTH", 16 * MIB + 1, 16 * MIB)
    assert _write_refusal(BytesFormat(length=20 * MIB), b"") == ("LENGTH", 0, 20 * MIB)
    wrong: Any
    for wrong in ("ab", None, 3, [1]):
        with pytest.raises(TypeError, match="the octets must be bytes"):
            fmt.is_writable(wrong)
        with pytest.raises(TypeError, match="the octets must be bytes"):
            fmt.write(wrong)


def test_the_standard_format_and_the_format_of_no_option_judge_alike() -> None:
    assert STANDARD.read("TWFu") == BytesFormat(encoding="base64").read("TWFu")
    assert STANDARD.is_valid("TWFu") is BytesFormat().is_valid("TWFu")
    assert STANDARD is BytesFormat.STANDARD
    assert FORMATS["base64"] == STANDARD


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_the_options_are_judged_before_the_length_and_before_any_character(encoding: Any) -> None:
    # Each text is malformed in a way, and the options refuse it first, by its size.
    quantum = {"base64": 4, "base64url": 4, "base32": 8, "base16": 2}[encoding]
    broken = ["$" * (quantum * 3), "$" * (quantum * 3 + 1), "=" * quantum, "\U000000e9" * quantum]
    for text in broken:
        options: Any
        for options, constraint in (
            ({"max_length": 0}, "MAX_LENGTH"),
            ({"length": 1000}, "LENGTH"),
            ({"min_length": 1000}, "MIN_LENGTH"),
        ):
            with pytest.raises(BytesConstraintError) as caught:
                BytesFormat(encoding=encoding, **options).read(text)
            assert caught.value.constraint == constraint
    # Where the options admit it, the length is the next to be judged, and then the characters.
    with pytest.raises(BytesSyntaxError) as syntax:
        BytesFormat(encoding=encoding).read("$" * (quantum + 1))
    assert syntax.value.reason == "LENGTH"
    with pytest.raises(BytesSyntaxError) as syntax:
        BytesFormat(encoding=encoding).read("$" * quantum)
    assert syntax.value.reason == "CHARACTER"


def test_the_count_is_the_code_points_less_the_padding() -> None:
    def counted(text: str, encoding: Any) -> int:
        with pytest.raises(BytesConstraintError) as caught:
            BytesFormat(encoding=encoding, max_length=0).read(text)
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


# Answers of the hub's suite past the pin, at version 3 of the case format, which the suite's
# reader of version 2 cannot read: each row is a case of the hub's ``main``, named by its id. A read
# is of a ``str`` or of octets, and a write of octets.
_PAST_THE_PIN: list[tuple[str, str, str, dict[str, Any], Any, Any]] = [
    # The characters of octets that are no UTF-8, each maximal subpart one, counted from the size.
    (
        "no-utf8.base64.counted.1",
        "read",
        "base64",
        {"length": 1},
        b"T\xe2\x82",
        ("syntax", "LENGTH", None),
    ),
    (
        "no-utf8.base64.counted.2",
        "read",
        "base64",
        {"length": 2},
        b"T\xe2\x82",
        ("length", "LENGTH", 1),
    ),
    (
        "no-utf8.base64.counted.4",
        "read",
        "base64",
        {"max_length": 0},
        b"T\xe2\x82",
        ("length", "MAX_LENGTH", 1),
    ),
    (
        "no-utf8.base32.counted.3",
        "read",
        "base32",
        {"min_length": 2},
        b"M\xe2\x82",
        ("length", "MIN_LENGTH", 1),
    ),
    # A character beyond the BMP counts one, and the options are judged before it.
    (
        "choice-length-limit.base64.count.1",
        "read",
        "base64",
        {"length": 2},
        "TW\U0001f600=",
        ("syntax", "CHARACTER", 2),
    ),
    (
        "choice-length-limit.base64.count.5",
        "read",
        "base64",
        {"max_length": 1},
        "TW\U0001f600=",
        ("length", "MAX_LENGTH", 2),
    ),
    (
        "choice-length-limit.base16.count.2",
        "read",
        "base16",
        {"length": 3},
        "4\U0001f600\U0001f600d",
        ("length", "LENGTH", 2),
    ),
    # The ``=`` that end a text are not counted: two at most in base64, six in base32, and none in
    # base16.
    (
        "choice-length-limit.base64.padding.2",
        "read",
        "base64",
        {"length": 1},
        "=",
        ("length", "LENGTH", 0),
    ),
    (
        "choice-length-limit.base64.padding.6",
        "read",
        "base64",
        {"length": 2},
        "====",
        ("length", "LENGTH", 1),
    ),
    (
        "choice-length-limit.base32.padding.8",
        "read",
        "base32",
        {"length": 2},
        "========",
        ("length", "LENGTH", 1),
    ),
    (
        "choice-length-limit.base32.padding.13",
        "read",
        "base32",
        {"max_length": 6},
        "AAAAAAAA========",
        ("syntax", "PADDING", 8),
    ),
    (
        "choice-length-limit.base32.padding.15",
        "read",
        "base32",
        {"max_length": 5},
        "AAAAAAAA========",
        ("length", "MAX_LENGTH", 6),
    ),
    (
        "choice-length-limit.base16.padding.7",
        "read",
        "base16",
        {"length": 3},
        "====",
        ("length", "LENGTH", 2),
    ),
    # A write is judged as the read of its text is, in the read's order, the octets its count.
    (
        "writing.base64.order.1",
        "write",
        "base64",
        {"length": 4, "min_length": 4},
        b"foo",
        ("length", "MIN_LENGTH", 3),
    ),
    (
        "writing.base64.order.2",
        "write",
        "base64",
        {"length": 2, "max_length": 2},
        b"foo",
        ("length", "MAX_LENGTH", 3),
    ),
    ("writing.base64.zero.5", "write", "base64", {"length": 0}, b"f", ("length", "LENGTH", 1)),
    ("writing.base64.zero.6", "write", "base64", {"min_length": 0}, b"f", "Zg=="),
    (
        "choice-length-limit.base32.write-bounds.1",
        "write",
        "base32",
        {"min_length": 16 * MIB},
        b"M",
        ("length", "MIN_LENGTH", 1),
    ),
    (
        "choice-length-limit.base32.write-bounds.3",
        "write",
        "base32",
        {"max_length": UPPER},
        b"M",
        "JU======",
    ),
    (
        "choice-length-limit.base16.write-bounds.8",
        "write",
        "base16",
        {"length": UPPER, "max_length": UPPER},
        b"M",
        ("length", "LENGTH", 1),
    ),
    (
        "choice-missing-padding.base64.write-off.3",
        "write",
        "base64",
        {"allow_missing_padding": False, "max_length": 1},
        b"Ma",
        ("length", "MAX_LENGTH", 2),
    ),
]


def _answer(call: Any) -> Any:
    try:
        return call()
    except BytesSyntaxError as error:
        return "syntax", error.reason, error.index
    except BytesConstraintError as error:
        return "length", error.constraint, error.count


@pytest.mark.parametrize(
    ("kind", "encoding", "options", "subject", "expected"),
    [row[1:] for row in _PAST_THE_PIN],
    ids=[row[0] for row in _PAST_THE_PIN],
)
def test_answers_the_cases_the_hub_has_added_past_the_pin(
    kind: str, encoding: Any, options: dict[str, Any], subject: Any, expected: Any
) -> None:
    fmt = BytesFormat(encoding=encoding, **options)
    if kind == "read":
        # Every character before an index of these is ASCII, so the index of the UTF-8 is the same.
        octets = bytearray(subject.encode() if isinstance(subject, str) else subject)
        for text in (subject, octets):
            assert _answer(lambda text=text: fmt.read(text)) == expected
            assert fmt.try_read(text) is None
            assert not fmt.is_valid(text)
        if isinstance(subject, str):
            assert _answer(lambda: fmt.write_str(subject)) == expected
            assert not fmt.is_writable_str(subject)
        return
    for write in (fmt.write, fmt.write_value):
        assert _answer(lambda write=write: write(subject)) == expected
    writable = isinstance(expected, str)
    assert fmt.is_writable(subject) is writable
    assert fmt.is_writable_value(subject) is writable
    if writable:
        assert fmt.read(expected) == subject


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_maximum_of_0_is_shown_as_0_and_not_as_the_default(encoding: Any) -> None:
    with pytest.raises(BytesConstraintError) as caught:
        BytesFormat(encoding=encoding, max_length=0).read("TWFu" if encoding != "base16" else "4d")
    assert caught.value.constraint == "MAX_LENGTH"
    assert str(caught.value).endswith("more than max_length 0")
    # Where no maximum is set the message shows the default, and where a length is set it does not
    # speak of a maximum.
    with pytest.raises(BytesConstraintError) as default:
        STANDARD.read("A" * (16 * MIB * 4 // 3 + 4))
    assert str(default.value).endswith(f"more than max_length {16 * MIB}")
    with pytest.raises(BytesConstraintError) as exact:
        BytesFormat(encoding=encoding, length=0).read("TWFu" if encoding != "base16" else "4d")
    assert exact.value.constraint == "LENGTH"
    assert str(exact.value).endswith("and length is 0")


@pytest.mark.parametrize("encoding", BYTES_ENCODINGS)
def test_a_part_of_no_characters_is_a_text_that_is_valid_and_reads_to_no_octets(
    encoding: Any,
) -> None:
    # The empty part is a text, and its octets, b"", are false: it is no refusal.
    plain = FORMATS[encoding]
    assert plain.is_valid("TWFu", 4) is True
    assert plain.is_valid("TWFu", 0, 0) is True
    assert plain.is_valid("") is True
    assert plain.read("TWFu", 4) == b""
    fmt = BytesFormat(encoding=encoding)
    assert fmt.is_valid("TWFu", 4) is True
    assert fmt.try_read("TWFu", 4) == b""
    assert fmt.try_read("TWFu", 4) is not None
    # And a format that wants an octet refuses it, and says why.
    wanting = BytesFormat(encoding=encoding, min_length=1)
    assert wanting.is_valid("TWFu", 4) is False
    assert wanting.try_read("TWFu", 4) is None
    # A text that is no text is not valid, and a text of the other encoding is not.
    assert plain.is_valid("T$Fu") is False
