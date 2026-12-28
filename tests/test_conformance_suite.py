"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

``run_suite`` asks every case of a suite of the library and reports what it asked and what failed.
The test of the real suite and the tests that plant a wrong answer both go through it. A suite that
is not fetched, or is of another commit, fails. ``LTR8_HUB_BYTES`` names a checkout of the hub to
read in place of ``.suite/``, so that a change of the suite is tried before the pin moves, and a
copy with wrong answers planted in it is shown to fail.
"""

import os
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from ltr8.bytes import BytesConstraintError, BytesFormat, BytesSyntaxError
from ltr8.bytes import _format as _library
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoFormat,
    Refused,
    Shape,
    Written,
    read_suite,
)

ROOT = Path(__file__).resolve().parent.parent

# The cases of each file at the commit pinned, from the hub's table of the families, so that a
# moved pin shows what it brings.
FAMILIES = {
    "alphabets.json": 554,
    "beyond-ascii.json": 320,
    "choice-length-limit.json": 411,
    "choice-missing-padding.json": 927,
    "choice-trailing-bits.json": 62,
    "first-fault.json": 35,
    "host-decoders.json": 149,
    "lengths.json": 70,
    "long-texts.json": 324,
    "missing-padding.json": 896,
    "module-tables.json": 48,
    "no-utf8.json": 555,
    "octets.json": 724,
    "options.json": 226,
    "padding.json": 145,
    "rfc-vectors.json": 28,
    "sampled.json": 600,
}
TOTAL = 6_074
SKIPPED = 0
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {"octets": 755, "lone_surrogates": 64, "allow_missing_padding": 927}
# The port reads a ``str`` and octets, so it has ``octets``. A ``str`` holds a lone surrogate, so it
# has that, and its format of base64 and base64url takes ``allow_missing_padding``. It lacks
# nothing, and skips no case.
DECLARED: frozenset[str] = frozenset()
# The cases that state an option below 0, which an unsigned type could not hold. This port holds
# them, and refuses each.
BELOW_ZERO = 12
OPTIONS_REFUSED = 68
# The cases read and accepted, which the writer is asked of, and those whose text is a ``str``.
ACCEPTED = 1_609
ACCEPTED_TEXTS = 1_609
# The cases refused for a constraint whose text, read with no bound, is of the encoding, and so
# whose octets the write refuses for the same constraint.
JUDGED = 199

# What the hub's README says of the formats.


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_bool(value: Any) -> bool:
    return type(value) is bool


def _is_value(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch("(?:[0-9a-f]{2})*", value) is not None


_BOUNDS = frozenset({"length", "min_length", "max_length"})
_OPTIONS: dict[str, Shape] = {
    "length": _is_int,
    "min_length": _is_int,
    "max_length": _is_int,
    "allow_missing_padding": _is_bool,
}
_REASONS = {"LENGTH": False, "CHARACTER": True, "PADDING": True, "TRAILING": True}


def _format_of(*reasons: str) -> Format:
    return Format(
        _is_value,
        _OPTIONS,
        {reason: _REASONS[reason] for reason in reasons},
        _BOUNDS,
        frozenset({"max_length"}),
        writes=True,
    )


FORMATS = {
    "base64": _format_of("LENGTH", "CHARACTER", "PADDING", "TRAILING"),
    "base64url": _format_of("LENGTH", "CHARACTER", "PADDING", "TRAILING"),
    "base32": _format_of("LENGTH", "CHARACTER", "PADDING"),
    "base16": _format_of("LENGTH", "CHARACTER"),
}


def marks(case: Case) -> frozenset[str]:
    """
    What the case asks that a port may be unable to: what the reader marks, and the hub's own, a
    case whose options name ``allow_missing_padding``.
    """
    own = {"allow_missing_padding"} if "allow_missing_padding" in case.options else set()
    return case.capabilities | own


# What the library answers, as the suite states it.

Read = Callable[..., Any]
Text = str | bytes


def _format(case: Case, options: Mapping[str, Any] | None = None) -> BytesFormat:
    """The format of the case's encoding, made with its options or with those given."""
    return BytesFormat(encoding=case.format, **(case.options if options is None else options))  # type: ignore[arg-type]


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Read]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and the one that answers whether. A case of base64 that sets
    no option is asked of the format of no option and of one made with none. Each format is asked
    through every read it has: to ``bytes``, through a value function, and of the text as given,
    each of the last two made to answer the octets so that one judgement holds them all.
    """
    made = [_format(case)]
    if case.format == "base64" and not case.options:
        made.insert(0, BytesFormat.STANDARD)
    for number, fmt in enumerate(made):
        name = "format" if number == len(made) - 1 else "STANDARD"
        yield f"{name}.read", fmt.read, fmt.try_read, fmt.is_valid
        yield f"{name}.read_value", *_through_value(fmt)
        yield f"{name}.read_str", *_through_str(fmt)


class _Held:
    """What a value function makes: the octets it is handed, and their type."""

    def __init__(self, octets: bytes) -> None:
        self.octets = octets
        self.kind = type(octets)


def _unheld(held: _Held | None) -> bytes | None:
    if held is None:
        return None
    if held.kind is not bytes:
        raise AssertionError(f"the value function was handed a {held.kind.__name__}")
    return held.octets


def _through_value(fmt: BytesFormat) -> tuple[Read, Read, Read]:
    def read(text: Text, pos: int, endpos: int) -> bytes | None:
        return _unheld(fmt.read_value(text, _Held, pos, endpos))

    def attempt(text: Text, pos: int, endpos: int) -> bytes | None:
        return _unheld(fmt.try_read_value(text, _Held, pos, endpos))

    return read, attempt, fmt.is_valid


def _through_str(fmt: BytesFormat) -> tuple[Read, Read, Read]:
    """The read of the text as given, which answers the range read, as a ``str``."""

    def given(text: Text, pos: int, endpos: int, read: str | None) -> bytes | None:
        if read is None:
            return None
        part = text[max(pos, 0) : endpos]
        expected = part if isinstance(part, str) else bytes(part).decode("ascii")
        if read != expected or type(read) is not str:
            raise AssertionError(f"read_str answered {read!a}, and not the text as given")
        return fmt.read(text, pos, endpos)

    def read(text: Text, pos: int, endpos: int) -> bytes | None:
        return given(text, pos, endpos, fmt.read_str(text, pos, endpos))

    def attempt(text: Text, pos: int, endpos: int) -> bytes | None:
        return given(text, pos, endpos, fmt.try_read_str(text, pos, endpos))

    return read, attempt, fmt.is_valid


# A case is asked of its text alone, and of its text in a larger one that goes on as the encoding
# does on either side, and whose length in UTF-8 is not its length. Octets stand among octets of
# the same, and one that is no UTF-8 after them.
_BEFORE = "\N{GREEK SMALL LETTER PI} = "
_AFTER = "AA=\N{GRINNING FACE}"
_BEFORE_OCTETS = _BEFORE.encode()
_AFTER_OCTETS = _AFTER.encode() + b"\xff"

# How many cases were asked the writer, and the judgement of their octets, for the tests that count
# them.
WRITTEN: Counter[str] = Counter()
JUDGEMENTS: Counter[str] = Counter()


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, NoFormat):
        try:
            _format(case)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return ["options: the options make a format"]
    if isinstance(case.outcome, Written):
        return ["value: the suite of this library writes no value case"]
    text: Text
    if case.text is not None:
        text = case.text
    elif case.octets is not None:
        text = case.octets
    else:
        raise AssertionError(f"{case.id} has no text")
    failures = _judge_text(case, text)
    if isinstance(case.text, str):
        failures += _judge_given(case, case.text)
    if isinstance(case.outcome, Accepted):
        failures += _judge_accepted(case, case.outcome)
    if isinstance(case.outcome, Broken):
        failures += _judge_broken(case, case.outcome)
    return failures


def _judge_text(case: Case, text: Text) -> list[str]:
    """Every read of the text, whole, in a larger one, quiet, the check, and of its UTF-8."""
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(read, text, 0, len(text))
        if answer != wanted:
            failures.append(f"read: {name}: {answer}, and not {wanted}")
        larger: Text
        if isinstance(text, str):
            larger, start = _BEFORE + text + _AFTER, len(_BEFORE)
        else:
            larger, start = _BEFORE_OCTETS + text + _AFTER_OCTETS, len(_BEFORE_OCTETS)
        expected = _expected(case, start)
        answer = _answer(read, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"range: {name} in a larger text: {answer}, and not {expected}")
        tried = _answer(attempt, text, 0, len(text), raising=False)
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"try: {name}, the read that answers None: {tried}")
        if valid(text, 0, len(text)) is not (wanted[0] == "read"):
            failures.append(f"valid: is_valid of {name}: {wanted[0] != 'read'}")
        if isinstance(text, str) and not _holds_a_lone_surrogate(text):
            # The text's UTF-8 is read as the text is, an index counting its octets.
            octets = text.encode()
            answer = _answer(read, bytearray(octets), 0, len(octets))
            converted = _in_octets(wanted, text)
            if answer != converted:
                failures.append(f"octets: {name} of the UTF-8: {answer}, and not {converted}")
    return failures


def _holds_a_lone_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(c) < 0xE000 for c in text)


def _in_octets(answer: tuple[object, ...], text: str) -> tuple[object, ...]:
    """An answer whose index counts code points, with that index counting the text's octets."""
    if answer[0] == "refused" and isinstance(answer[2], int):
        return (*answer[:2], len(text[: answer[2]].encode()))
    return answer


def _judge_given(case: Case, text: str) -> list[str]:
    """The text written as given: itself where it is read, and refused as the read refuses it."""
    wanted = _expected(case, 0)
    try:
        written = _format(case).write_str(text)
    except BytesSyntaxError as error:
        answer: tuple[object, ...] = ("refused", error.reason, error.index)
    except BytesConstraintError as error:
        answer = _broken(error)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        answer = ("raised", repr(error))
    else:
        if written != text or type(written) is not str:
            return [f"given: write_str: {written!a}, and not the text"]
        answer = ("read",)
    expected = wanted[:1] if wanted[0] == "read" else wanted
    return [] if answer == expected else [f"given: write_str: {answer}, and not {expected}"]


def _judge_accepted(case: Case, accepted: Accepted) -> list[str]:
    WRITTEN[case.id] += 1
    octets = bytes.fromhex(accepted.value)
    fmt = _format(case)
    failures = []
    # Under the case's options, which admit the octets read, and through every write and every
    # type of octets.
    for kind in (bytes, bytearray, memoryview):
        given = kind(octets)
        writes: list[tuple[str, Callable[[Any], str]]] = [
            ("write", fmt.write),
            ("write_value", fmt.write_value),
        ]
        for name, write in writes:
            try:
                written: object = write(given)
            except Exception as error:  # whatever else is raised fails the case, and not the run
                written = error
            if written != accepted.written:
                failures.append(f"written: {name} of {kind.__name__}: {written!a}")
    if not (fmt.is_writable(octets) and fmt.is_writable_value(bytearray(octets))):
        failures.append("written: is_writable answers False")
    # The text written is read again, under the case's options.
    again = fmt.try_read(accepted.written or "")
    if again != octets:
        failures.append(f"again: the written text is read as {again!r}")
    return failures


def _judge_broken(case: Case, broken: Broken) -> list[str]:
    """
    The judgement of the value that the text reads to by the case's options, which names the
    constraint of a text that breaks one: the write of its octets refuses them for it. The octets
    of a text that is no text of the encoding are no value, and none is judged.
    """
    if not _is_of_the_encoding(case):
        return []
    unbounded = {k: v for k, v in case.options.items() if k not in _BOUNDS}
    read = _format(case, unbounded | {"max_length": 134_217_728}).read(
        case.text if case.text is not None else case.octets or b""
    )
    JUDGEMENTS[case.id] += 1
    fmt = _format(case)
    # The count of a write is of the octets it would have written.
    stated = length_refused(case, broken.constraint.upper(), len(read))
    try:
        fmt.write(read)
    except BytesConstraintError as error:
        asked: object = _broken(error)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        asked = repr(error)
    else:
        asked = None
    failures = [] if asked == stated else [f"judged: write: {asked}, and not {stated}"]
    if fmt.is_writable(read):
        failures.append("judged: is_writable answers True")
    return failures


# What a text's characters of 6, 5 and 4 bits hold, and the most ``=`` that end it, which a count
# leaves out: the hub's README, The formats.
_BITS = {"base64": 6, "base64url": 6, "base32": 5, "base16": 4}
_PADS = {"base64": 2, "base64url": 2, "base32": 6, "base16": 0}
# The bound of a length where a case sets none: the contract's default maximum, 16 MiB, and the
# upper bound, 128 MiB, where a ``length`` is set (ltr8-io/ltr8-bytes#58), and no minimum.
_DEFAULT_MAX = 16_777_216
_UPPER_BOUND = 134_217_728


def octets_counted(case: Case, text: Text | bytearray, pos: int, endpos: int) -> int:
    """
    The octets a length refusal of the range counts, as the hub's README says: the characters of
    the range, those of a ``str`` or those its octets decode to, each maximal subpart of an
    ill-formed sequence one, as the decoder's U+FFFD stands for it, less the ``=`` that end it, at
    the bits of a character. It is counted here, and not by the library.
    """
    part = text[pos:endpos]
    characters = part if isinstance(part, str) else bytes(part).decode("utf-8", "replace")
    pads = 0
    while pads < _PADS[case.format] and pads < len(characters) and characters[-1 - pads] == "=":
        pads += 1
    return (len(characters) - pads) * _BITS[case.format] // 8


def length_bound(case: Case, constraint: str) -> int | None:
    """The figure a length refusal is held to: the case's option, or the contract's default."""
    options = case.options
    if constraint == "MAX_LENGTH":
        default = _UPPER_BOUND if "length" in options else _DEFAULT_MAX
        figure = options.get("max_length", default)
    else:
        figure = options.get(constraint.lower(), 0 if constraint == "MIN_LENGTH" else None)
    if figure is not None and type(figure) is not int:
        raise AssertionError(f"{case.id}: {constraint.lower()} is no integer")
    return figure


def length_refused(case: Case, constraint: str, count: int) -> tuple[object, ...]:
    """The answer of a refusal for a length: the constraint, the count, and the bound in force."""
    return ("broken", constraint, count, length_bound(case, constraint))


def _broken(error: BytesConstraintError) -> tuple[object, ...]:
    """
    A length refusal as the runner compares it: its constraint, its count and its bound, each
    compared exactly with the case's, since every constraint of this library is a length.
    """
    count, bound = error.count, error.bound
    if type(count) is not int or type(bound) is not int:
        return ("raised", f"a length refusal of count {count!r} and bound {bound!r}")
    if error.constraint not in ("MIN_LENGTH", "MAX_LENGTH", "LENGTH"):
        return ("raised", f"a constraint {error.constraint!r} that is no length")
    return ("broken", error.constraint, count, bound)


def _is_of_the_encoding(case: Case) -> bool:
    """Whether the text of the case is read with no bound: a case whose octets are judged."""
    unbounded = {k: v for k, v in case.options.items() if k not in _BOUNDS}
    fmt = _format(case, unbounded | {"max_length": 134_217_728})
    return fmt.is_valid(case.text if case.text is not None else case.octets or b"")


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index):
            return ("refused", reason, None if index is None else index + start)
        case Broken(constraint):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            # A length's count is of the case's text, counted here, and its bound the case's or the
            # default. A range of a larger text counts the range alone, which is the case's text.
            text = case.text if case.text is not None else case.octets or b""
            return length_refused(
                case, constraint.upper(), octets_counted(case, text, 0, len(text))
            )
        case Accepted(value):
            return ("read", bytes.fromhex(value))
    raise AssertionError(f"{case.id} states no answer to a read")


def _answer(  # noqa: PLR0911 -- an answer for each kind of thing a read can give
    read: Read, text: Text | bytearray, pos: int, endpos: int, *, raising: bool = True
) -> tuple[object, ...]:
    try:
        answer = read(text, pos, endpos)
    except BytesSyntaxError as error:
        return ("refused", error.reason, error.index)
    except BytesConstraintError as error:
        return _broken(error)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if answer is None and not raising:
        return ("read", None)
    if isinstance(answer, bool):
        return ("read", None) if not answer else ("valid",)
    if type(answer) is not bytes:
        return ("raised", f"{type(answer).__name__} is no bytes")
    return ("read", answer)


# The suite, run once.


@dataclass
class Report:
    """What ``run_suite`` asked of a suite, and what it found."""

    files: int = 0
    cases: int = 0
    run: int = 0
    skipped: Counter[str] = field(default_factory=Counter)
    # The failures of each case that failed, by its id, and the faults of the suite.
    failed: dict[str, list[str]] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)
    by_file: dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> int:
        return self.run - len(self.failed)


def run_suite(suite: Mapping[str, Family], declared: frozenset[str] = DECLARED) -> Report:
    """Asks every case of the suite that is not skipped, and reports. It raises nothing."""
    report = Report()
    for name, family in suite.items():
        report.faults += [f"{name or 'suite'}: {fault}" for fault in family.faults]
        if name:
            report.files += 1
            report.by_file[name] = len(family.cases)
        for case in family.cases:
            report.cases += 1
            marked = marks(case) & declared
            if marked:
                report.skipped.update(marked)
                continue
            report.run += 1
            failures = _judge_case(case)
            if failures:
                report.failed[case.id] = failures
    return report


def _judge_case(case: Case) -> list[str]:
    try:
        return judge(case)
    except Exception as error:  # a case that raises fails, and the others are asked
        return [f"raised {error!r}"]


def load_suite(root: Path) -> dict[str, Family]:
    """The suite of the checkout at ``root``: fetched, and fetched at the commit it pins."""
    other = os.environ.get("LTR8_HUB_BYTES")
    if other is not None:
        return read_suite(Path(other) / "conformance" / "cases", FORMATS)
    fetched = root / ".suite" / "PIN"
    pin = (root / "SUITE_PIN").read_text(encoding="ascii")
    if not fetched.is_file() or fetched.read_text(encoding="ascii") != pin:
        missing = "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
        return {"": Family(faults=[missing])}
    return read_suite(root / ".suite" / "cases", FORMATS)


@cache
def _suite() -> dict[str, Family]:
    return load_suite(ROOT)


def _cases() -> list[Case]:
    return [case for family in _suite().values() for case in family.cases]


@cache
def _report() -> Report:
    return run_suite(_suite())


@pytest.mark.parametrize("file", [*FAMILIES, ""], ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite().get(file)
    assert family is not None, f"{file} is not in the suite"
    prefix = f"{file or 'suite'}: "
    failures = [fault for fault in _report().faults if fault.startswith(prefix)]
    for case in family.cases:
        if case.id in _report().failed:
            failures += [f"{case.id}: {failure}" for failure in _report().failed[case.id]]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures[:50]), pytrace=False)


def test_asks_every_case_there_is() -> None:
    report = _report()
    assert report.faults == []
    assert report.failed == {}
    assert report.by_file == FAMILIES
    assert report.files == len(FAMILIES) == 17
    assert report.cases == TOTAL == sum(FAMILIES.values())
    cases = _cases()
    assert {case.format for case in cases} == set(FORMATS)
    marked = Counter(mark for case in cases for mark in marks(case))
    assert marked == CAPABILITIES
    assert marked.keys() >= DECLARED
    # The port lacks no capability, and skips no case: those of octets and of missing padding
    # among them, which 1.0.0 skipped or did not have.
    assert frozenset() == DECLARED
    assert report.skipped == Counter()
    assert sum(report.skipped.values()) == SKIPPED
    assert report.run == TOTAL - SKIPPED == 6_074
    assert report.passed == report.run
    # The cases of an option below 0 are run, and each is refused.
    below = [
        case
        for case in cases
        if any(type(n) is int and n < 0 for n in case.options.values())
        and isinstance(case.outcome, NoFormat)
    ]
    assert len(below) == BELOW_ZERO
    assert sum(isinstance(case.outcome, NoFormat) for case in cases) == OPTIONS_REFUSED
    # Missing padding set for base32 or base16 makes no format, and set to false it makes one.
    refused = [
        case
        for case in cases
        if case.options.get("allow_missing_padding") and case.format in {"base32", "base16"}
    ]
    assert refused
    assert all(isinstance(case.outcome, NoFormat) for case in refused)
    off = [case for case in cases if case.options.get("allow_missing_padding") is False]
    assert {case.format for case in off} >= {"base32", "base16", "base64"}
    assert not any(isinstance(case.outcome, NoFormat) for case in off)
    # Both kinds of a lone surrogate are run, and no case is of a value.
    assert sum("lone_surrogates" in case.capabilities for case in cases) == 64
    assert not any(isinstance(case.outcome, Written) for case in cases)


def test_asks_the_writer_of_every_accepted_case_and_the_judgement_of_a_broken_one() -> None:
    cases = [case for case in _cases() if not marks(case) & DECLARED]
    WRITTEN.clear()
    JUDGEMENTS.clear()
    for case in cases:
        if isinstance(case.outcome, Accepted):
            assert _judge_accepted(case, case.outcome) == [], case.id
        if isinstance(case.outcome, Broken):
            assert _judge_broken(case, case.outcome) == [], case.id
    accepted = [case for case in cases if isinstance(case.outcome, Accepted)]
    assert len(WRITTEN) == len(accepted) == ACCEPTED
    assert sum(case.text is not None for case in accepted) == ACCEPTED_TEXTS
    # Every case refused for an option whose text is of the encoding is judged, and no other.
    broken = [case for case in cases if isinstance(case.outcome, Broken)]
    assert len(JUDGEMENTS) == JUDGED < len(broken)


def test_the_pin_is_one_commit_and_the_suite_is_that_commit() -> None:
    pin = (ROOT / "SUITE_PIN").read_text(encoding="ascii")
    assert re.fullmatch("[0-9a-f]{40}\n", pin)
    if "LTR8_HUB_BYTES" not in os.environ:
        assert (ROOT / ".suite" / "PIN").read_text(encoding="ascii") == pin


def test_a_suite_that_is_not_fetched_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LTR8_HUB_BYTES", raising=False)
    pin = "0" * 40 + "\n"
    (tmp_path / "SUITE_PIN").write_text(pin, encoding="ascii")
    nothing = load_suite(tmp_path)
    report = run_suite(nothing)
    assert report.faults == [
        "suite: the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
    ]
    assert report.cases == 0
    # A suite of another commit is no better than none, though its files are there.
    (tmp_path / ".suite").mkdir()
    (tmp_path / ".suite" / "PIN").write_text("1" * 40 + "\n", encoding="ascii")
    assert load_suite(tmp_path).keys() == {""}
    assert run_suite({}).faults == []
    assert run_suite({}).cases == 0


def test_a_declared_capability_skips_exactly_the_cases_it_marks() -> None:
    report = run_suite(_suite(), frozenset({"allow_missing_padding"}))
    assert report.skipped == Counter({"allow_missing_padding": 927})
    assert report.run == TOTAL - 927
    both = run_suite(_suite(), frozenset({"allow_missing_padding", "octets"}))
    assert both.run == TOTAL - 1_642


# Wrong answers planted in the cases that the real suite holds, and asked through ``run_suite``.


def _planted(case: Case) -> Report:
    """
    The one case changed, run as the real suite is. A case is judged alone, and every other case
    passes in the real report, so the cases beside it would add nothing but time.
    """
    return run_suite({"planted": Family(cases=[case])})


def _first_and_last(select: Callable[[Case], bool]) -> list[Case]:
    chosen = [case for case in _cases() if not marks(case) & DECLARED and select(case)]
    assert chosen, "no case is of the kind"
    return [chosen[0], chosen[-1]]


# The checks of ``judge`` that a wrong answer fails, by what the wrong case is. A planted case
# fails exactly the checks it should, and no more or fewer: one that is gone is seen at once.
READ = frozenset({"read", "range"})
FLIPPED = READ | {"try", "valid"}
OCTETS = READ | {"try", "again", "written"}
Checks = frozenset[str] | tuple[frozenset[str], ...]


def _fails(case: Case, wrong: Case, checks: Checks) -> None:
    """The wrong case alone fails, in exactly the checks named, and the true one passes."""
    assert _report().failed.get(case.id) is None
    report = _planted(wrong)
    assert list(report.failed) == [case.id], case.id
    failed = frozenset(line.split(":")[0] for line in report.failed[case.id])
    allowed = checks if isinstance(checks, tuple) else (checks,)
    # A text that UTF-8 encodes is read as its octets too, which a wrong read fails as well, and is
    # written as given, which a wrong verdict, reason or index fails.
    if case.text is not None and not _holds_a_lone_surrogate(case.text):
        allowed = tuple(each | {"octets"} if "read" in each else each for each in allowed)
    assert failed in allowed, (case.id, sorted(failed), report.failed[case.id])


def _is(
    kind: type, fmt: str | None = None, *, options: bool | None = None
) -> Callable[[Case], bool]:
    def select(case: Case) -> bool:
        return (
            isinstance(case.outcome, kind)
            and (fmt is None or case.format == fmt)
            and (options is None or bool(case.options) is options)
        )

    return select


def _given(case: Case, checks: frozenset[str]) -> frozenset[str]:
    """A text of a ``str`` is written as given too, which a wrong verdict or reason fails."""
    return checks | {"given"} if case.text is not None else checks


@pytest.mark.parametrize("fmt", list(FORMATS))
def test_finds_a_wrong_reason_and_a_wrong_index(fmt: str) -> None:
    reasons = [reason for reason in _REASONS if reason in FORMATS[fmt].reasons]
    for case in _first_and_last(_is(Refused, fmt)):
        assert isinstance(case.outcome, Refused)
        other = "TRAILING" if case.outcome.reason == "CHARACTER" else "CHARACTER"
        assert other in reasons or fmt != "base64"
        wrong = replace(case, outcome=Refused(other, case.outcome.index or 0))
        _fails(case, wrong, _given(case, READ))
        index = case.outcome.index
        if index is None:
            continue
        moved = _given(case, READ)
        _fails(case, replace(case, outcome=Refused(case.outcome.reason, index + 1)), moved)
        if index:
            _fails(case, replace(case, outcome=Refused(case.outcome.reason, index - 1)), moved)


@pytest.mark.parametrize("fmt", list(FORMATS))
def test_finds_a_refusal_that_is_a_read_and_a_read_that_is_a_refusal(fmt: str) -> None:
    for case in _first_and_last(_is(Refused, fmt)):
        wrong = replace(case, outcome=Accepted("", ""))
        _fails(case, wrong, (_given(case, FLIPPED), _given(case, FLIPPED | {"again"})))
    for case in _first_and_last(_is(Accepted, fmt)):
        _fails(case, replace(case, outcome=Refused("CHARACTER", 0)), _given(case, FLIPPED))


@pytest.mark.parametrize("fmt", list(FORMATS))
def test_finds_wrong_octets_first_or_last_and_one_too_many_or_few(fmt: str) -> None:
    wanted = _first_and_last(lambda case: _is(Accepted, fmt)(case) and len(_accepted(case)) >= 4)
    wanted += _first_and_last(_is(Accepted, fmt, options=True))
    for case in wanted:
        value = _accepted(case)
        changes = ["00" + value[2:], value[:-2] + "ff", value + "00", value[:-2], "01" + value]
        for changed in changes:
            if changed == value:
                continue
            assert isinstance(case.outcome, Accepted)
            wrong = replace(case, outcome=Accepted(changed, case.outcome.written))
            _fails(case, wrong, OCTETS)


def _accepted(case: Case) -> str:
    assert isinstance(case.outcome, Accepted)
    value: str = case.outcome.value
    return value


@pytest.mark.parametrize("fmt", list(FORMATS))
def test_finds_a_wrong_written_text(fmt: str) -> None:
    for case in _first_and_last(_is(Accepted, fmt)):
        assert isinstance(case.outcome, Accepted)
        written = case.outcome.written or ""
        for wrong_text in (written + "AAAA", "", "=", written[1:] + "a"):
            if wrong_text == written:
                continue
            wrong = replace(case, outcome=Accepted(case.outcome.value, wrong_text))
            _fails(case, wrong, frozenset({"again", "written"}))


def test_finds_a_wrong_constraint() -> None:
    for fmt in FORMATS:
        for case in _first_and_last(_is(Broken, fmt)):
            assert isinstance(case.outcome, Broken)
            other = "max_length" if case.outcome.constraint == "min_length" else "min_length"
            checks = _given(case, READ | {"judged"} if _is_of_the_encoding(case) else READ)
            _fails(case, replace(case, outcome=Broken(other)), checks)
            # Read where the case refuses it, the empty octets are written too, which a minimum
            # refuses.
            wrong = replace(case, outcome=Accepted("", ""))
            _fails(
                case,
                wrong,
                (_given(case, FLIPPED), _given(case, FLIPPED | {"again", "written"})),
            )
    # A constraint that is refused for the options, in place of one that is read.
    for case in _first_and_last(_is(Accepted, options=True)):
        # The octets read are then judged, and the write takes them.
        _fails(
            case, replace(case, outcome=Broken("max_length")), _given(case, FLIPPED | {"judged"})
        )


def _plant_length(
    monkeypatch: pytest.MonkeyPatch, side: str, change: Callable[[int, int], tuple[int, int]]
) -> None:
    """
    The library's own refusal of a length, of a read and a write as given (``READ``) or of a write
    of octets (``WRITE``), handed the count and the bound that ``change`` makes of the right ones:
    a wrong answer planted in the library, which the runner must see.
    """
    if side == "READ":
        right = _library.constraint_error

        def made(constraint: Any, count: int, bound: int) -> BytesConstraintError:
            return right(constraint, *change(count, bound))

        monkeypatch.setattr(_library, "constraint_error", made)
        return
    refusal = type(BytesFormat.DEFAULT_WRITE_REFUSAL)
    written = refusal.length

    def length(self: Any, fmt: Any, constraint: Any, count: int, bound: int) -> Exception:
        return written(self, fmt, constraint, *change(count, bound))

    monkeypatch.setattr(refusal, "length", length)


_WRONG_FIGURES: dict[str, Callable[[int, int], tuple[int, int]]] = {
    "a count one more": lambda count, bound: (count + 1, bound),
    "a count one less": lambda count, bound: (count - 1, bound),
    "a bound one more": lambda count, bound: (count, bound + 1),
    "a bound one less": lambda count, bound: (count, bound - 1),
}


def _prefixes(lines: list[str]) -> frozenset[str]:
    return frozenset(line.split(":")[0] for line in lines)


@pytest.mark.parametrize("wrong", _WRONG_FIGURES)
def test_finds_a_wrong_count_and_a_wrong_bound_of_a_length_read_and_written(
    wrong: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each true case passes before the plant, and the report is made before it.
    report = _report()
    broken = [c for c in _cases() if isinstance(c.outcome, Broken) and not marks(c) & DECLARED]
    chosen: list[Case] = []
    for fmt in FORMATS:
        for name in ("min_length", "max_length", "length"):
            of = [c for c in broken if c.format == fmt and c.outcome == Broken(name)]
            assert of, (fmt, name)
            chosen += [of[0], of[-1]]
    octets = [c for c in broken if c.octets is not None]
    assert octets
    chosen += [octets[0], octets[-1]]
    # The suite holds no text past the default maximum, which is 16 MiB of octets: every case
    # refused for a maximum sets one, and the default is held by tests/test_limits.py.
    assert all("max_length" in c.options for c in broken if c.outcome == Broken("max_length"))
    judged = [c for c in chosen if _is_of_the_encoding(c)]
    assert {c.outcome for c in judged} >= {Broken("min_length"), Broken("max_length")}
    assert all(report.failed.get(c.id) is None for c in chosen)

    with monkeypatch.context() as planted:
        _plant_length(planted, "READ", _WRONG_FIGURES[wrong])
        for case in chosen:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            lines = failed.get(case.id, [])
            # The read, the read of the range, of the text's UTF-8 and the write as given.
            assert "read" in _prefixes(lines), (wrong, case.id, failed)
            assert _prefixes(lines) <= {"read", "range", "octets", "given"}, (wrong, case.id)
            if case.text is not None:
                assert "given" in _prefixes(lines), (wrong, case.id, failed)
    with monkeypatch.context() as planted:
        _plant_length(planted, "WRITE", _WRONG_FIGURES[wrong])
        for case in chosen:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            lines = failed.get(case.id, [])
            # A write of the octets the text holds, of the count of those octets.
            expected = {"judged"} if case in judged else set()
            assert _prefixes(lines) == expected, (wrong, case.id, failed)


def test_finds_a_wrong_setting_of_missing_padding() -> None:
    # A text that is read only with the option, or read otherwise, fails without it.
    plants = []
    for case in _cases():
        if not (case.options.get("allow_missing_padding") and case.format.startswith("base64")):
            continue
        unset = replace(
            case, options={k: v for k, v in case.options.items() if k != "allow_missing_padding"}
        )
        if judge(unset):
            plants.append((case, unset))
    assert len(plants) > 100
    for case, unset in [plants[0], plants[len(plants) // 2], plants[-1]]:
        report = _planted(unset)
        assert list(report.failed) == [case.id]


def _makes_a_format(fmt: str, options: dict[str, Any]) -> bool:
    try:
        BytesFormat(encoding=fmt, **options)  # type: ignore[arg-type]
    except ValueError:
        return False
    return True


def test_finds_a_wrong_option() -> None:
    # The options a case states are what the format is made of: others make another answer. A
    # plant is taken where the library, asked as the case asks, answers otherwise than the case.
    options: list[dict[str, Any]] = [
        {"max_length": 0},
        {"min_length": 8192, "max_length": 8192},
        {"length": 1},
        {"min_length": 1},
        {},
    ]
    for fmt in FORMATS:
        for kind in (Accepted, Broken, Refused):
            plants = []
            for case in _cases():
                if not (_is(kind, fmt, options=True)(case) and not marks(case) & DECLARED):
                    continue
                for chosen in options:
                    planted = replace(case, options=chosen)
                    if chosen != case.options and _makes_a_format(fmt, chosen) and judge(planted):
                        plants.append((case, planted))
                        break
            assert plants, (fmt, kind)
            for case, planted in [plants[0], plants[-1]]:
                report = _planted(planted)
                assert list(report.failed) == [case.id], case.id


def test_finds_options_that_admit_something_and_a_format_that_is_made_of_none() -> None:
    options = frozenset({"options"})
    for fmt in FORMATS:
        for case in _first_and_last(_is(NoFormat, fmt)):
            _fails(case, replace(case, options={"max_length": 12}), options)
            _fails(case, replace(case, options={"min_length": 0}), options)
    below = [case for case in _cases() if case.options.get("max_length", 0) < 0]
    assert below
    _fails(below[0], replace(below[0], options={"max_length": 0}), options)


def test_a_wrong_answer_in_a_copy_of_each_file_fails_that_case_alone() -> None:
    suite = _suite()
    for name in FAMILIES:
        run = [c for c in suite[name].cases if not marks(c) & DECLARED]
        case = run[-1]
        wrong = _wrong(case)
        changed = {name: replace(suite[name], cases=[wrong if c.id == case.id else c for c in run])}
        assert list(run_suite(changed).failed) == [case.id], name


def _wrong(case: Case) -> Case:
    match case.outcome:
        case Refused(reason, index):
            return replace(case, outcome=Refused(reason, 0 if index is None else index + 1))
        case Broken(constraint):
            return replace(
                case, outcome=Broken("min_length" if constraint == "max_length" else "max_length")
            )
        case NoFormat():
            return replace(case, options={})
        case Accepted(value, written):
            return replace(case, outcome=Accepted(value + "00", written))
        case Written(text):
            return replace(case, outcome=Written(text + "a"))
    raise AssertionError("an outcome")
