"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

There is a test for each file of the suite, which fails with every case of it that failed, and tests
of the suite as a whole. A suite that is not fetched, or is of another commit, fails them all.
``LTR8_HUB_BYTES`` names a checkout of the hub to read in place of ``.suite/``, so that a change of
the suite is tried before the pin moves, and a copy with wrong answers planted in it is shown to
fail.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from ltr8.bytes import (
    BytesConstraintError,
    BytesParser,
    BytesSyntaxError,
    bytes_text,
    is_valid_bytes,
    parse_bytes,
    try_parse_bytes,
)
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoParser,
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
    "beyond-ascii.json": 312,
    "choice-length-limit.json": 311,
    "choice-trailing-bits.json": 62,
    "first-fault.json": 35,
    "host-decoders.json": 149,
    "lengths.json": 70,
    "module-tables.json": 48,
    "no-utf8.json": 549,
    "octets.json": 724,
    "options.json": 226,
    "padding.json": 145,
    "rfc-vectors.json": 28,
    "sampled.json": 600,
}
TOTAL = 3_813
SKIPPED = 549
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {"lone_surrogates": 64, "octets": 549}
# The port reads a ``str`` alone, and a ``bytes`` text is a ``TypeError``: it lacks ``octets``, and
# skips the cases of octets that are no UTF-8. A ``str`` holds a lone surrogate, so it has that.
DECLARED: frozenset[str] = frozenset({"octets"})
# The cases that state an option below 0, which an unsigned type could not hold. This port holds
# them, and refuses each.
BELOW_ZERO = 12
OPTIONS_REFUSED = 64

# What the hub's README says of the formats.


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_value(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch("(?:[0-9a-f]{2})*", value) is not None


_OPTIONS: dict[str, Shape] = {"length": _is_int, "min_length": _is_int, "max_length": _is_int}
_REASONS = {"LENGTH": False, "CHARACTER": True, "PADDING": True, "TRAILING": True}


def _format(*reasons: str) -> Format:
    return Format(
        _is_value,
        _OPTIONS,
        {reason: _REASONS[reason] for reason in reasons},
        frozenset(_OPTIONS),
        frozenset({"max_length"}),
        writes=True,
    )


FORMATS = {
    "base64": _format("LENGTH", "CHARACTER", "PADDING", "TRAILING"),
    "base64url": _format("LENGTH", "CHARACTER", "PADDING", "TRAILING"),
    "base32": _format("LENGTH", "CHARACTER", "PADDING"),
    "base16": _format("LENGTH", "CHARACTER"),
}

# What the library answers, as the suite states it.

Read = Callable[[str, int, int], Any]
"""A read of a text, from an index to an index."""


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Callable[[str, int, int], bool]]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and the one that answers whether. A case that sets no option
    is asked of the plain reads and of a parser made with none.
    """
    encoding: Any = case.format
    if not case.options:
        yield (
            "parse_bytes",
            lambda text, pos, endpos: parse_bytes(text, encoding, pos, endpos),
            lambda text, pos, endpos: try_parse_bytes(text, encoding, pos, endpos),
            lambda text, pos, endpos: is_valid_bytes(text, encoding, pos, endpos),
        )
    parser = BytesParser(encoding, **case.options)
    yield "parser.parse", parser.parse, parser.try_parse, parser.is_valid


# A case is asked of its text alone, and of its text in a larger one that goes on as the encoding
# does on either side, and whose length in UTF-8 is not its length.
_BEFORE = "\N{GREEK SMALL LETTER PI} = "
_AFTER = "AA=\N{GRINNING FACE}"

# How many cases were asked the judgement of a value by the options, for the test that counts them.
JUDGED: Counter[str] = Counter()


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    encoding: Any = case.format
    if isinstance(case.outcome, NoParser):
        try:
            BytesParser(encoding, **case.options)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"the options raise {error!r}, and not a ValueError"]
        return ["the options make a parser"]
    if case.text is None:
        raise AssertionError(f"{case.id} has no text")
    text = case.text
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(read, text, 0, len(text))
        if answer != wanted:
            failures.append(f"{name}: {answer}, and not {wanted}")
        larger, start = _BEFORE + text + _AFTER, len(_BEFORE)
        expected = _expected(case, start)
        answer = _answer(read, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"{name} in a larger text: {answer}, and not {expected}")
        tried = _answer(attempt, text, 0, len(text), raising=False)
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"{name}, the read that answers None: {tried}")
        if valid(text, 0, len(text)) is not (wanted[0] == "read"):
            failures.append(f"is_valid of {name}: {wanted[0] != 'read'}")
    failures += _written(case, encoding)
    failures += _judged(case, encoding)
    return failures


def _written(case: Case, encoding: Any) -> list[str]:
    if not isinstance(case.outcome, Accepted):
        return []
    octets = bytes.fromhex(case.outcome.value)
    failures = []
    for kind in (bytes, bytearray, memoryview):
        written = bytes_text(kind(octets), encoding)
        if written != case.outcome.written:
            failures.append(f"bytes_text of a {kind.__name__}: {written!a}")
    return failures


def _judged(case: Case, encoding: Any) -> list[str]:
    """
    The judgement of the value that the text reads to by the case's options, which names the
    constraint of a text that breaks one, and none for a text that is read. The octets of a text
    that is no text of the encoding are no value, and none is judged.
    """
    parser = BytesParser(encoding, **case.options)
    if isinstance(case.outcome, Accepted):
        octets = bytes.fromhex(case.outcome.value)
        stated = None
    elif isinstance(case.outcome, Broken):
        # The value read with every option taken away.
        read = try_parse_bytes(case.text or "", encoding)
        if read is None:
            return []
        octets, stated = read, case.outcome.constraint.upper()
    else:
        return []
    JUDGED[case.id] += 1
    asked = parser.violation(octets)
    return [] if asked == stated else [f"violation: {asked}, and not {stated}"]


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index):
            return ("refused", reason, None if index is None else index + start)
        case Broken(constraint):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            return ("broken", constraint.upper())
        case Accepted(value):
            return ("read", bytes.fromhex(value))
    raise AssertionError(f"{case.id} states no answer to a read")


def _answer(
    read: Read, text: str, pos: int, endpos: int, *, raising: bool = True
) -> tuple[object, ...]:
    try:
        answer = read(text, pos, endpos)
    except BytesSyntaxError as error:
        return ("refused", error.reason, error.index)
    except BytesConstraintError as error:
        return ("broken", error.constraint)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if answer is None and not raising:
        return ("read", None)
    if isinstance(answer, bool):
        return ("read", None) if not answer else ("valid",)
    assert type(answer) is bytes
    return ("read", answer)


# The suite, read once.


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


def _is_run(case: Case) -> bool:
    return not case.capabilities & DECLARED


@pytest.mark.parametrize("file", _suite(), ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite()[file]
    failures = [f"fault: {fault}" for fault in family.faults]
    for case in family.cases:
        if _is_run(case):
            failures += [f"{case.id}: {failure}" for failure in judge(case)]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures[:50]), pytrace=False)


def test_asks_every_case_there_is() -> None:
    suite = _suite()
    assert [fault for family in suite.values() for fault in family.faults] == []
    assert {name: len(family.cases) for name, family in suite.items() if name} == FAMILIES
    cases = [case for family in suite.values() for case in family.cases]
    assert len(cases) == TOTAL == sum(FAMILIES.values())
    assert {case.format for case in cases} == set(FORMATS)
    marked = Counter(mark for case in cases for mark in case.capabilities)
    assert marked == CAPABILITIES
    assert marked.keys() >= DECLARED
    # The cases that mark a capability the port lacks are skipped, and no others.
    assert frozenset({"octets"}) == DECLARED
    skipped = [case for case in cases if not _is_run(case)]
    assert len(skipped) == SKIPPED
    assert all("octets" in case.capabilities for case in skipped)
    assert len(cases) - len(skipped) == 3_264
    # The cases of an option below 0 are run, and each is refused.
    below = [
        case
        for case in cases
        if any(number < 0 for number in case.options.values())
        and isinstance(case.outcome, NoParser)
    ]
    assert len(below) == BELOW_ZERO
    assert sum(isinstance(case.outcome, NoParser) for case in cases) == OPTIONS_REFUSED
    # Both kinds of a lone surrogate are run.
    assert sum("lone_surrogates" in case.capabilities for case in cases) == 64


def test_asks_the_judgement_of_a_value_where_there_is_one() -> None:
    suite = _suite()
    cases = [case for family in suite.values() for case in family.cases if _is_run(case)]
    JUDGED.clear()
    for case in cases:
        if not isinstance(case.outcome, NoParser):
            assert _judged(case, case.format) == [], case.id
    accepted = sum(isinstance(case.outcome, Accepted) for case in cases)
    broken = [case for case in cases if isinstance(case.outcome, Broken)]
    # Every accepted case is judged, and so is each case refused for an option whose text is of the
    # encoding.
    assert len(JUDGED) > accepted
    assert accepted == 1_272
    assert len(broken) == 284
    assert len(JUDGED) - accepted == 125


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
    assert [fault for family in nothing.values() for fault in family.faults] == [
        "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
    ]
    assert sum(len(family.cases) for family in nothing.values()) == 0
    # A suite of another commit is no better than none, though its files are there.
    (tmp_path / ".suite").mkdir()
    (tmp_path / ".suite" / "PIN").write_text("1" * 40 + "\n", encoding="ascii")
    assert load_suite(tmp_path).keys() == {""}


def test_finds_a_wrong_answer() -> None:
    """Each kind of statement, made wrong in a case of each, fails that case."""
    asked = set()
    for family in _suite().values():
        for case in family.cases:
            if not _is_run(case):
                continue
            kind = (
                type(case.outcome),
                getattr(case.outcome, "reason", None),
                case.format,
                bool(case.options),
            )
            if kind not in asked:
                asked.add(kind)
                assert judge(case) == [], case.id
                assert judge(_made_wrong(case)), case.id
    kinds = {(kind.__name__, reason, options) for kind, reason, _, options in asked}
    assert kinds >= {
        ("Accepted", None, False),
        ("Accepted", None, True),
        ("Refused", "LENGTH", False),
        ("Refused", "CHARACTER", False),
        ("Refused", "PADDING", False),
        ("Refused", "TRAILING", False),
        ("Broken", None, True),
        ("NoParser", None, True),
    }


def _made_wrong(case: Case) -> Case:
    match case.outcome:
        case Refused(reason, index):
            return replace(case, outcome=Refused(reason, 0 if index is None else index + 1))
        case Broken(constraint):
            return replace(case, outcome=Broken("length" if constraint == "min_length" else "x"))
        case NoParser():
            return replace(case, options={})
        case Accepted(value, written):
            return replace(case, outcome=Accepted(value + "00", written))
        case Written(text):
            return replace(case, outcome=Written(text + "0"))
    raise AssertionError("an outcome")
