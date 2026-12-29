"""
ltr8-bytes' adapter to the reader of its hub's suite (``tests/hub/``): the one place the library's
names meet the suite's. ``tests/test_hub_suite.py`` runs the shared tests through it.

The hub's four formats are one class of the library, ``BytesFormat``, of four encodings: each is
made of its encoding and the case's options, and the four are tallied under the one name.
"""

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import ltr8.bytes as package
from ltr8.bytes import (
    BYTES_ENCODINGS,
    BytesConstraintError,
    BytesEncoding,
    BytesFormat,
    BytesSyntaxError,
)
from tests.hub.suite import (
    Adapter,
    Calls,
    Case,
    Counts,
    FormatAdapter,
    Handed,
    Json,
    Listing,
    Options,
    PortRefusal,
    Read,
    RefusalKind,
    Shape,
    Write,
    WriteText,
)

ROOT = Path(__file__).resolve().parent.parent
PIN = (ROOT / "SUITE_PIN").read_text(encoding="ascii").strip()
_LARGEST = 2**53 - 1
# 128 MiB, the most octets any option admits (the README, The options).
_CEILING = 134_217_728


# ── the shapes of the README ─────────────────────────────────────────────────────────────────


def _int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _bool(value: Any) -> bool:
    return type(value) is bool


def _octets(value: Any) -> bool:
    """A value: the octets as lower-case base16, two digits an octet (the README, The formats)."""
    return type(value) is str and re.fullmatch(r"(?:[0-9a-f]{2})*", value) is not None


_OPTIONS: dict[str, Shape] = {
    "min_length": _int,
    "max_length": _int,
    "length": _int,
    "allow_missing_padding": _bool,
}
_LENGTHS = frozenset({"min_length", "max_length", "length"})
# Each reason of a format, and whether a case of it states an index (The reasons).
_REASONS: dict[str, dict[str, bool]] = {
    "base64": {"LENGTH": False, "CHARACTER": True, "PADDING": True, "TRAILING": True},
    "base64url": {"LENGTH": False, "CHARACTER": True, "PADDING": True, "TRAILING": True},
    "base32": {"LENGTH": False, "CHARACTER": True, "PADDING": True},
    "base16": {"LENGTH": False, "CHARACTER": True},
}


def _listing(kind: str) -> Listing:
    # The three options of length count the octets, the value's own unit, and are judged of the
    # text's size before its form: a value refused for one is read again and written again.
    return Listing(
        options=_OPTIONS,
        reasons=_REASONS[kind],
        constraints=_LENGTHS,
        value=_octets,
        defaults=frozenset({"max_length"}),
        writes=True,
        writes_value=True,
        value_lengths=_LENGTHS,
    )


# ── the values ───────────────────────────────────────────────────────────────────────────────


def _value(fields: Json) -> Any:
    """The library's value of a case's ``value``: the host's octets."""
    if type(fields) is not str:
        raise AssertionError(f"a value of octets is a str, not a {type(fields).__name__}")
    return bytes.fromhex(fields)


def _fields(value: Any) -> Json:
    """The octets as a case states them; an ``AssertionError`` of what is no ``bytes``."""
    if type(value) is not bytes:
        raise AssertionError(f"a {type(value).__name__}, and not bytes")
    return value.hex()


# ── the reads ────────────────────────────────────────────────────────────────────────────────

_ANSWERED = object()


def _value_function(calls: Calls) -> tuple[Any, ...]:
    def value(*parts: Any) -> object:
        calls.append(parts)
        return _ANSWERED

    return (value,)


def _through_value(result: Any, calls: Calls) -> Json:
    """The octets ``read_value`` handed its value function, once and alone."""
    if result is not _ANSWERED or len(calls) != 1 or len(calls[0]) != 1:
        raise AssertionError(f"the value function was called {len(calls)} times, with {calls!a}")
    return _fields(calls[0][0])


def _through_str(result: Any, calls: Calls) -> Json:
    if type(result) is not str:
        raise AssertionError(f"read_str answered a {type(result).__name__}")
    return result


def _as_given(accepted: Json, text: str) -> Json:
    return text


_READS = (
    Read("read", "raising", answer=lambda v, c: _fields(v)),
    Read("try_read", "quiet", answer=lambda v, c: _fields(v)),
    Read("is_valid", "whether"),
    # The value function is handed the value alone: the octets.
    Read("read_value", "raising", _value_function, answer=_through_value, handed=Handed(1)),
    Read("try_read_value", "quiet", _value_function, answer=_through_value, handed=Handed(1)),
    Read("read_str", "raising", answer=_through_str, expected=_as_given),
    Read("try_read_str", "quiet", answer=_through_str, expected=_as_given),
)


# ── the writes ───────────────────────────────────────────────────────────────────────────────

# ``write`` is given the octets read, ``bytes``, and ``write_value`` a ``bytearray`` of them, a
# caller's own octets, so that both are written through the suite. A ``memoryview`` is written by
# the port's own tests: test_reads.py::test_a_write_takes_the_three_kinds_of_octets and
# test_options.py::test_a_write_judges_a_number_of_octets_and_names_nothing_of_their_content.
_WRITES = (
    Write("write", lambda fields, held: (held,), "is_writable"),
    Write("write_value", lambda fields, held: (bytearray(held),), "is_writable_value"),
)


# ── the formats ──────────────────────────────────────────────────────────────────────────────

_CLASSES: dict[RefusalKind, type[BaseException]] = {
    "syntax": BytesSyntaxError,
    "constraint": BytesConstraintError,
}


def _maker(kind: BytesEncoding) -> Callable[[Options | None, Any], Any]:
    def make(options: Options | None, callers: Any) -> Any:
        given: dict[str, Any] = dict(options or {})
        if callers is not None:
            given |= {"read_refusal": callers.read, "write_refusal": callers.write}
        return BytesFormat(encoding=kind, **given)

    return make


def _handed(side: str, method: str, handed: Mapping[str, Any]) -> PortRefusal:
    """What the library handed the reader's caller refusal, as the reader holds a refusal."""
    if method == "syntax":
        return PortRefusal("syntax", handed["reason"], index=handed["index"])
    if method == "length":
        return PortRefusal(
            "constraint", handed["constraint"], count=handed["count"], bound=handed["bound"]
        )
    raise AssertionError(f"no refusal of the library is handed to {method}")


def _spelling(kind: BytesEncoding) -> Callable[[Case, Json], str | None]:
    """The text a write of the octets would write with no option of length, as the library
    spells it, which a refused write's refusal must not hold."""
    spelt = BytesFormat(encoding=kind, max_length=_CEILING)

    def spell(case: Case, fields: Json) -> str | None:
        octets = _value(fields)
        return spelt.write(octets) if len(octets) <= _CEILING else None

    return spell


_UNASKED = {
    "encoding": "an option, the format's own: each format of the hub is made of its encoding",
    "length": "an option, held through the format the case's options make",
    "min_length": "an option, as length",
    "max_length": "an option, as length",
    "allow_missing_padding": "an option, as length",
    "DEFAULT_READ_REFUSAL": "the refusal a format made of no refusal raises, which is asked",
    "DEFAULT_WRITE_REFUSAL": "the same, of a write",
    "ReadRefusal": "the protocol of the reader's caller refusal of a read",
    "WriteRefusal": "the protocol of the reader's caller refusal of a write",
}


def _hidden(case: Case) -> list[str]:
    """A text of base64 is a key or a token as often as not (What a refusal holds): a refusal holds
    nothing of the text whole, whatever its length."""
    return [case.input] if case.input else []


def _format(kind: BytesEncoding) -> FormatAdapter:
    unasked = dict(_UNASKED)
    if kind != "base64":
        unasked["STANDARD"] = "the format of base64 and no option, asked of base64's cases"
    else:
        unasked["STANDARD"] = "asked as the format of no option, beside the one made of none"
    return FormatAdapter(
        listing=_listing(kind),
        factory="BytesFormat",
        make=_maker(kind),
        refusal_class=_CLASSES,
        reads=_READS,
        writes=_WRITES,
        write_text=WriteText("write_str", "is_writable_str"),
        standard=("STANDARD", BytesFormat.STANDARD) if kind == "base64" else None,
        protocols=(BytesFormat.ReadRefusal, BytesFormat.WriteRefusal),
        handed=_handed,
        options_refusal=(ValueError, TypeError),
        value=_value,
        fields=_fields,
        spelling=_spelling(kind),
        hidden_parts=_hidden,
        unasked=unasked,
    )


def _refusal(thrown: BaseException) -> PortRefusal | None:
    """The library's refusal as the reader holds it."""
    if isinstance(thrown, BytesSyntaxError):
        return PortRefusal("syntax", thrown.reason, index=thrown.index)
    if isinstance(thrown, BytesConstraintError):
        return PortRefusal("constraint", thrown.constraint, count=thrown.count, bound=thrown.bound)
    return None


def _missing_padding(case: Case) -> bool:
    """The hub's own capability: a case whose options name the option, set or ``false``, and
    every case of ``choice-missing-padding`` (The capabilities)."""
    return "allow_missing_padding" in (case.options or {}) or case.id.startswith(
        "choice-missing-padding."
    )


ADAPTER = Adapter(
    hub="ltr8-bytes",
    pin=PIN,
    root=ROOT,
    formats={kind: _format(kind) for kind in BYTES_ENCODINGS},
    # The figures at the pin: the cases judged, and each entry point's questions over them.
    counts=Counts(
        run=6_790,
        skipped={},
        asked={
            "BytesFormat": 80,
            "BytesFormat with the reader's refusals": 80,
            "by BytesFormat": 587_125,
            "by BytesFormat with the reader's refusals": 587_125,
            "by STANDARD": 142_096,
            "is_valid(a bytes whose methods lie)": 13_637,
            "is_valid(a memoryview of a part)": 13_637,
            "is_valid(a range of a bytearray)": 13_637,
            "is_valid(a range of a memoryview)": 13_637,
            "is_valid(a range of a str in its own characters)": 11_685,
            "is_valid(a range of a str)": 11_855,
            "is_valid(a range of a str beside lone surrogates)": 11_855,
            "is_valid(a range of bytes in its own characters)": 13_467,
            "is_valid(a range of bytes)": 13_637,
            "is_valid(bytearray)": 13_637,
            "is_valid(bytes)": 13_637,
            "is_valid(memoryview)": 13_637,
            "is_valid(str)": 11_855,
            "is_valid(a str whose methods lie)": 11_855,
            "is_writable": 4_842,
            "is_writable again": 398,
            "is_writable_str": 11_855,
            "is_writable_value": 4_842,
            "is_writable_value again": 398,
            "read again": 688,
            "read again, nothing read": 489,
            "read back": 1_609,
            "read(a bytes whose methods lie)": 13_637,
            "read(a memoryview of a part)": 13_637,
            "read(a range of a bytearray)": 13_637,
            "read(a range of a memoryview)": 13_637,
            "read(a range of a str in its own characters)": 11_685,
            "read(a range of a str)": 11_855,
            "read(a range of a str beside lone surrogates)": 11_855,
            "read(a range of bytes in its own characters)": 13_467,
            "read(a range of bytes)": 13_637,
            "read(bytearray)": 13_637,
            "read(bytes)": 13_637,
            "read(memoryview)": 13_637,
            "read(str)": 11_855,
            "read(a str whose methods lie)": 11_855,
            "read_str(a bytes whose methods lie)": 13_637,
            "read_str(a memoryview of a part)": 13_637,
            "read_str(a range of a bytearray)": 13_637,
            "read_str(a range of a memoryview)": 13_637,
            "read_str(a range of a str in its own characters)": 11_685,
            "read_str(a range of a str)": 11_855,
            "read_str(a range of a str beside lone surrogates)": 11_855,
            "read_str(a range of bytes in its own characters)": 13_467,
            "read_str(a range of bytes)": 13_637,
            "read_str(bytearray)": 13_637,
            "read_str(bytes)": 13_637,
            "read_str(memoryview)": 13_637,
            "read_str(str)": 11_855,
            "read_str(a str whose methods lie)": 11_855,
            "read_value(a bytes whose methods lie)": 13_637,
            "read_value(a memoryview of a part)": 13_637,
            "read_value(a range of a bytearray)": 13_637,
            "read_value(a range of a memoryview)": 13_637,
            "read_value(a range of a str in its own characters)": 11_685,
            "read_value(a range of a str)": 11_855,
            "read_value(a range of a str beside lone surrogates)": 11_855,
            "read_value(a range of bytes in its own characters)": 13_467,
            "read_value(a range of bytes)": 13_637,
            "read_value(bytearray)": 13_637,
            "read_value(bytes)": 13_637,
            "read_value(memoryview)": 13_637,
            "read_value(str)": 11_855,
            "read_value(a str whose methods lie)": 11_855,
            "try_read(a bytes whose methods lie)": 13_637,
            "try_read(a memoryview of a part)": 13_637,
            "try_read(a range of a bytearray)": 13_637,
            "try_read(a range of a memoryview)": 13_637,
            "try_read(a range of a str in its own characters)": 11_685,
            "try_read(a range of a str)": 11_855,
            "try_read(a range of a str beside lone surrogates)": 11_855,
            "try_read(a range of bytes in its own characters)": 13_467,
            "try_read(a range of bytes)": 13_637,
            "try_read(bytearray)": 13_637,
            "try_read(bytes)": 13_637,
            "try_read(memoryview)": 13_637,
            "try_read(str)": 11_855,
            "try_read(a str whose methods lie)": 11_855,
            "try_read_str(a bytes whose methods lie)": 13_637,
            "try_read_str(a memoryview of a part)": 13_637,
            "try_read_str(a range of a bytearray)": 13_637,
            "try_read_str(a range of a memoryview)": 13_637,
            "try_read_str(a range of a str in its own characters)": 11_685,
            "try_read_str(a range of a str)": 11_855,
            "try_read_str(a range of a str beside lone surrogates)": 11_855,
            "try_read_str(a range of bytes in its own characters)": 13_467,
            "try_read_str(a range of bytes)": 13_637,
            "try_read_str(bytearray)": 13_637,
            "try_read_str(bytes)": 13_637,
            "try_read_str(memoryview)": 13_637,
            "try_read_str(str)": 11_855,
            "try_read_str(a str whose methods lie)": 11_855,
            "try_read_value(a bytes whose methods lie)": 13_637,
            "try_read_value(a memoryview of a part)": 13_637,
            "try_read_value(a range of a bytearray)": 13_637,
            "try_read_value(a range of a memoryview)": 13_637,
            "try_read_value(a range of a str in its own characters)": 11_685,
            "try_read_value(a range of a str)": 11_855,
            "try_read_value(a range of a str beside lone surrogates)": 11_855,
            "try_read_value(a range of bytes in its own characters)": 13_467,
            "try_read_value(a range of bytes)": 13_637,
            "try_read_value(bytearray)": 13_637,
            "try_read_value(bytes)": 13_637,
            "try_read_value(memoryview)": 13_637,
            "try_read_value(str)": 11_855,
            "try_read_value(a str whose methods lie)": 11_855,
            "write": 4_842,
            "write again": 398,
            "write_str": 11_855,
            "write_value": 4_842,
            "write_value again": 398,
        },
    ),
    package=package,
    set_aside={
        "BYTES_ENCODINGS": "the names of the four encodings, each the hub's name of a format",
        "BytesEncoding": "a type of the names an encoding holds",
        "Constraint": "a type of the names a constraint refusal holds",
        "Reason": "a type of the names a syntax refusal holds",
        "Octets": "a type of the octets a read takes, each of which the reader gives",
        "BytesParserError": "the base of the two refusals",
    },
    refusal_classes={
        "syntax": (BytesSyntaxError,),
        "constraint": (BytesConstraintError,),
        "limit": (),
        "unwritable": (),
    },
    refusal=_refusal,
    refusal_fields={
        "reason": "name",
        "constraint": "name",
        "index": "figure",
        "count": "figure",
        "bound": "bound",
    },
    own={"allow_missing_padding": _missing_padding},
    # The README's sections the reader does not read by their headings: what each asks.
    sections={
        "The formats": (
            "its table of the formats, read for their names and held to the listing; its rules of"
            " a text, of octets and of a write, asked through every case of each format"
        ),
        "The reasons": "the reasons, read and held to the listing",
        "What a refusal holds": (
            "the contract's rule, which the reader holds of every refusal, and of the text whole"
            " by hidden_parts"
        ),
        "The options": (
            "its table of the options, read and held to the listing, and each option asked through"
            " each case that sets it; the texts and the octets of 16 MiB and of 128 MiB that no"
            " case holds, read, written and refused with their bounds and counts, are held by"
            " test_limits.py::test_the_default_admits_16_mib_and_refuses_one_octet_more,"
            " ::test_a_write_is_held_to_the_default_and_refused_before_any_text_is_made,"
            " ::test_the_upper_bound_admits_128_mib_and_refuses_one_octet_more and"
            " ::test_beside_a_length_the_maximum_is_the_upper_bound_and_judged_first; an option"
            " that is no whole number by"
            " test_options.py::test_an_option_that_is_no_whole_number_is_a_type_error"
        ),
        "A write": "the writes of each format, asked through each case's value and text written",
        "Missing padding": (
            "the option allow_missing_padding, asked through each case that sets it, true or false"
        ),
        "The choices": "the choices within families, asked through their cases",
        "The tools": "the hub's tools, of which the shared tests run the plants",
    },
)
