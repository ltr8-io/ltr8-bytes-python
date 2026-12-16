"""What the library publishes, so that a name is added or removed only on purpose."""

import inspect
import pickle
from typing import Any, get_args, get_type_hints

import ltr8
import ltr8.bytes as library
from ltr8.bytes import BytesParser

# These are types of types and values, and have no name of their own to be shown or pickled by.
ALIASES = {"BYTES_ENCODINGS", "BytesEncoding", "Constraint", "Reason"}
FUNCTIONS = ["bytes_text", "is_valid_bytes", "parse_bytes", "try_parse_bytes"]


def _public(value: object) -> list[str]:
    return [name for name in dir(value) if not name.startswith("_")]


def test_publishes_these_names() -> None:
    assert library.__all__ == [
        "BYTES_ENCODINGS",
        "BytesConstraintError",
        "BytesEncoding",
        "BytesParser",
        "BytesParserError",
        "BytesSyntaxError",
        "Constraint",
        "Reason",
        *FUNCTIONS,
    ]
    # What a caller can reach in the package is these names and nothing else.
    assert sorted(_public(library)) == sorted(library.__all__)


def test_publishes_these_members() -> None:
    assert _public(BytesParser) == [
        "encoding",
        "is_valid",
        "length",
        "max_length",
        "min_length",
        "parse",
        "try_parse",
        "violation",
    ]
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


def test_every_option_is_by_keyword_and_the_encoding_by_place() -> None:
    parameters = inspect.signature(BytesParser).parameters
    assert list(parameters) == ["encoding", "length", "min_length", "max_length"]
    assert parameters["encoding"].kind is inspect.Parameter.POSITIONAL_ONLY
    assert all(
        parameters[name].kind is inspect.Parameter.KEYWORD_ONLY
        for name in ("length", "min_length", "max_length")
    )
    assert all(
        parameter.default is None for name, parameter in parameters.items() if name != "encoding"
    )


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name not in ALIASES:
            assert value.__module__ == "ltr8.bytes", name
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value), name
    for method in (BytesParser.parse, BytesParser.try_parse, BytesParser.is_valid):
        assert inspect.getdoc(method)
    assert inspect.getdoc(BytesParser.violation)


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
    assert get_type_hints(library.parse_bytes)["return"] is bytes
    assert get_type_hints(library.parse_bytes)["encoding"] == library.BytesEncoding
    assert get_type_hints(library.try_parse_bytes)["return"] == bytes | None
    assert get_type_hints(library.bytes_text)["return"] is str
    assert get_type_hints(BytesParser.violation)["return"] == library.Constraint | None
    assert get_type_hints(BytesParser.__init__)["length"] == int | None
    assert get_type_hints(BytesParser.__init__)["encoding"] == library.BytesEncoding
    octets = get_type_hints(library.bytes_text)["octets"]
    assert set(get_args(octets)) == {bytes, bytearray, memoryview}
    assert get_type_hints(BytesParser.violation)["octets"] == octets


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
