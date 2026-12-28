"""What the library publishes, so that a name is added or removed only on purpose."""

import copy
import inspect
import pickle
from typing import Any, get_args, get_type_hints

import ltr8
import ltr8.bytes as library
from ltr8.bytes import BytesFormat

# These are types of types and values, and have no name of their own to be shown or pickled by.
ALIASES = {"BYTES_ENCODINGS", "BytesEncoding", "Constraint", "Octets", "Reason"}
READS = ["is_valid", "read", "read_str", "try_read", "try_read_str"]
VALUE_READS = ["read_value", "try_read_value"]
WRITES = [
    "is_writable",
    "is_writable_str",
    "is_writable_value",
    "write",
    "write_str",
    "write_value",
]
OPTIONS = ["allow_missing_padding", "encoding", "length", "max_length", "min_length"]
CONSTANTS = ["DEFAULT_READ_REFUSAL", "DEFAULT_WRITE_REFUSAL", "STANDARD"]


def _public(value: object) -> list[str]:
    return [name for name in dir(value) if not name.startswith("_")]


def test_publishes_these_names() -> None:
    assert library.__all__ == [
        "BYTES_ENCODINGS",
        "BytesConstraintError",
        "BytesEncoding",
        "BytesFormat",
        "BytesParserError",
        "BytesSyntaxError",
        "Constraint",
        "Octets",
        "Reason",
    ]
    # What a caller can reach in the package is these names and nothing else.
    assert sorted(_public(library)) == sorted(library.__all__)


def test_publishes_these_members() -> None:
    assert _public(BytesFormat) == sorted(
        [*CONSTANTS, "ReadRefusal", "WriteRefusal", *OPTIONS, *READS, *VALUE_READS, *WRITES]
    )
    assert _public(BytesFormat.ReadRefusal) == ["length", "syntax"]
    assert _public(BytesFormat.WriteRefusal) == ["length", "syntax"]
    for refusal in (BytesFormat.DEFAULT_READ_REFUSAL, BytesFormat.DEFAULT_WRITE_REFUSAL):
        assert _public(refusal) == _public(type(refusal)) == ["length", "syntax"], refusal
    assert inspect.get_annotations(library.BytesSyntaxError) == {
        "reason": library.Reason,
        "index": int | None,
    }
    assert inspect.get_annotations(library.BytesConstraintError) == {
        "constraint": library.Constraint,
        "count": int,
        "bound": int | None,
    }
    assert _public(library.BytesParserError) == ["add_note", "args", "with_traceback"]
    assert library.BytesSyntaxError.__mro__[1] is library.BytesParserError
    assert library.BytesConstraintError.__mro__[1] is library.BytesParserError
    assert library.BytesParserError.__mro__[1] is ValueError
    assert BytesFormat.__mro__ == (BytesFormat, object)


def test_the_reads_take_the_text_by_place_and_the_range_by_either() -> None:
    for name in READS:
        parameters = inspect.signature(getattr(BytesFormat.STANDARD, name)).parameters
        assert list(parameters) == ["text", "pos", "endpos"], name
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].default == 0
        assert parameters["endpos"].default == 2**63 - 1
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameters["endpos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    for name in VALUE_READS:
        parameters = inspect.signature(getattr(BytesFormat.STANDARD, name)).parameters
        assert list(parameters) == ["text", "value", "pos", "endpos"], name
        assert [parameters[p].kind for p in ("text", "value")] == [
            inspect.Parameter.POSITIONAL_ONLY
        ] * 2
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    for name in WRITES:
        parameters = inspect.signature(getattr(BytesFormat.STANDARD, name)).parameters
        (parameter,) = parameters.values()
        assert parameter.kind is inspect.Parameter.POSITIONAL_ONLY, name
    # Every option is by keyword alone.
    parameters = inspect.signature(BytesFormat).parameters
    assert list(parameters) == [
        "encoding",
        "length",
        "min_length",
        "max_length",
        "allow_missing_padding",
        "read_refusal",
        "write_refusal",
    ]
    assert {p.kind for p in parameters.values()} == {inspect.Parameter.KEYWORD_ONLY}
    assert parameters["encoding"].default == "base64"
    assert parameters["allow_missing_padding"].default is False
    assert all(
        parameters[name].default is None
        for name in ("length", "min_length", "max_length", "read_refusal", "write_refusal")
    )


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name not in ALIASES:
            assert value.__module__ == "ltr8.bytes", name
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value), name
    for member in (*READS, *VALUE_READS, *WRITES, *OPTIONS):
        assert inspect.getdoc(getattr(BytesFormat, member)), member
    for protocol in (BytesFormat.ReadRefusal, BytesFormat.WriteRefusal):
        assert inspect.getdoc(protocol)
        for member in _public(protocol):
            assert inspect.getdoc(getattr(protocol, member)), member
    # The library's refusals are shown and pickled by the names a caller reaches them by.
    for name in ("DEFAULT_READ_REFUSAL", "DEFAULT_WRITE_REFUSAL", "STANDARD"):
        value = getattr(BytesFormat, name)
        assert pickle.loads(pickle.dumps(value)) == value
    assert repr(BytesFormat.DEFAULT_READ_REFUSAL) == "BytesFormat.DEFAULT_READ_REFUSAL"
    assert pickle.loads(pickle.dumps(BytesFormat.DEFAULT_WRITE_REFUSAL)) is (
        BytesFormat.DEFAULT_WRITE_REFUSAL
    )


def _public_classes() -> list[type]:
    """Every class of the surface, and every class nested in one as a public attribute."""
    found: list[type] = []
    waiting = [getattr(library, name) for name in sorted(library.__all__)]
    while waiting:
        member = waiting.pop()
        if not inspect.isclass(member) or member in found:
            continue
        found.append(member)
        waiting += [
            value
            for attribute, value in vars(member).items()
            if not attribute.startswith("_") and inspect.isclass(value)
        ]
    return found


def test_every_public_class_names_the_package_and_is_found_by_its_name() -> None:
    classes = _public_classes()
    nested = {cls.__qualname__ for cls in classes if "." in cls.__qualname__}
    assert nested == {"BytesFormat.ReadRefusal", "BytesFormat.WriteRefusal"}
    for cls in classes:
        assert cls.__module__ == "ltr8.bytes", cls.__qualname__
        # The pair finds the class, so that a pickle by reference and a copy give it back.
        found: object = library
        for part in cls.__qualname__.split("."):
            found = getattr(found, part)
        assert found is cls, cls.__qualname__
        assert pickle.loads(pickle.dumps(cls)) is cls
        assert copy.copy(cls) is cls
        assert copy.deepcopy(cls) is cls
    # The library's own refusals are of private classes, and none is among them.
    for refusal in (BytesFormat.DEFAULT_READ_REFUSAL, BytesFormat.DEFAULT_WRITE_REFUSAL):
        assert type(refusal) not in classes
    signature = str(inspect.signature(BytesFormat))
    assert "_format" not in signature
    assert "read_refusal: ltr8.bytes.BytesFormat.ReadRefusal | None" in signature
    assert "write_refusal: ltr8.bytes.BytesFormat.WriteRefusal | None" in signature
    for protocol in (BytesFormat.ReadRefusal, BytesFormat.WriteRefusal):
        get_type_hints(protocol)
        for method in ("syntax", "length"):
            assert "return" in get_type_hints(getattr(protocol, method))


def test_every_type_hint_resolves() -> None:
    # What reads hints, to make a converter or a schema of a class, fails on one it cannot find.
    for name in library.__all__:
        value: Any = getattr(library, name)
        if inspect.isclass(value):
            get_type_hints(value, include_extras=True)
            for member in vars(value).values():
                if isinstance(member, property):
                    assert member.fget is not None
                    get_type_hints(member.fget)
                elif inspect.isfunction(member):
                    get_type_hints(member)
        elif name not in ALIASES:
            get_type_hints(value)
    assert get_type_hints(library.BytesSyntaxError)["reason"] == library.Reason
    assert get_type_hints(library.BytesSyntaxError)["index"] == int | None
    assert get_type_hints(library.BytesConstraintError)["constraint"] == library.Constraint
    assert get_type_hints(BytesFormat.read)["return"] is bytes
    assert get_type_hints(BytesFormat.read)["text"] == str | library.Octets
    assert get_type_hints(BytesFormat.try_read)["return"] == bytes | None
    assert get_type_hints(BytesFormat.read_str)["return"] is str
    assert get_type_hints(BytesFormat.write)["return"] is str
    assert get_type_hints(BytesFormat.write_str)["text"] is str
    assert get_type_hints(BytesFormat.is_writable)["return"] is bool
    assert get_type_hints(BytesFormat.__init__)["length"] == int | None
    assert get_type_hints(BytesFormat.__init__)["encoding"] == library.BytesEncoding
    assert get_type_hints(BytesFormat.__init__)["allow_missing_padding"] is bool
    assert get_type_hints(BytesFormat.min_length.fget)["return"] is int  # type: ignore[attr-defined]
    assert get_type_hints(BytesFormat.max_length.fget)["return"] == int | None  # type: ignore[attr-defined]
    octets = get_type_hints(BytesFormat.write)["octets"]
    assert set(get_args(octets)) == {bytes, bytearray, memoryview}
    assert octets == library.Octets
    for protocol in (BytesFormat.ReadRefusal, BytesFormat.WriteRefusal):
        for member in _public(protocol):
            hints = get_type_hints(getattr(protocol, member))
            assert hints["return"] is Exception
            assert hints["fmt"] is BytesFormat


def test_names_the_values_a_caller_may_meet() -> None:
    assert get_args(library.Reason) == ("LENGTH", "CHARACTER", "PADDING", "TRAILING")
    assert get_args(library.Constraint) == ("MIN_LENGTH", "MAX_LENGTH", "LENGTH")
    assert get_args(library.BytesEncoding) == ("base64", "base64url", "base32", "base16")
    # All four, in the order of the RFC's sections 4, 5, 6 and 8, and immutable.
    assert get_args(library.BytesEncoding) == library.BYTES_ENCODINGS
    assert type(library.BYTES_ENCODINGS) is tuple


def test_defines_no_type_of_octets() -> None:
    # The value is the standard library's ``bytes``, and the library defines none beside it.
    for name in library.__all__:
        value: Any = getattr(library, name)
        assert not (inspect.isclass(value) and issubclass(value, bytes | bytearray)), name
    assert not hasattr(library, "Bytes")


def test_is_published_in_a_namespace_package() -> None:
    # Another distribution publishes its own module under ltr8, which a regular package would
    # shadow.
    assert getattr(ltr8, "__file__", None) is None
    assert ltr8.__spec__ is not None
    assert ltr8.__spec__.submodule_search_locations is not None
