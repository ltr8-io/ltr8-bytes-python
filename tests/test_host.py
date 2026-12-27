"""
What the standard library's decoders take that RFC 4648 does not, each shown to be read by them and
refused here, so that the README's account of them is true and a Python that changes one is found.
"""

import base64
import binascii
import contextlib
import gc

import pytest

from ltr8.bytes import BytesFormat, BytesParserError, BytesSyntaxError
from tests import FORMATS


def _refused(text: str, encoding: str) -> tuple[str, int | None]:
    with pytest.raises(BytesSyntaxError) as caught:
        FORMATS[encoding].read_bytes(text)
    return caught.value.reason, caught.value.index


def test_b64decode_skips_what_it_does_not_know_and_this_library_refuses_it() -> None:
    assert base64.b64decode("TW Fu") == b"Man"
    assert base64.b64decode("TWFu\n") == b"Man"
    assert base64.b64decode("TW$Fu") == b"Man"
    assert base64.b64decode("TWFu=") == b"Man"
    assert _refused("TW Fu", "base64") == ("LENGTH", None)
    assert _refused("TW Fu\n\n\n", "base64") == ("CHARACTER", 2)
    assert _refused("TW$F", "base64") == ("CHARACTER", 2)
    assert _refused("TWFu=", "base64") == ("LENGTH", None)


@pytest.mark.filterwarnings("ignore::FutureWarning")
def test_urlsafe_b64decode_takes_the_other_alphabets_characters() -> None:
    assert base64.urlsafe_b64decode("+/+/") == b"\xfb\xff\xbf"
    assert _refused("+/+/", "base64url") == ("CHARACTER", 0)
    assert _refused("-_-_", "base64") == ("CHARACTER", 0)


def test_fromhex_skips_spaces_and_unhexlify_does_not() -> None:
    assert bytes.fromhex("0f 0f") == b"\x0f\x0f"
    assert bytes.fromhex(" 0f ") == b"\x0f"
    assert _refused("0f 0", "base16") == ("CHARACTER", 2)
    with pytest.raises(binascii.Error):
        binascii.unhexlify(" 0f ")


def test_the_default_of_a2b_base64_skips_and_its_strict_mode_does_not() -> None:
    assert binascii.a2b_base64("TWFu\n") == b"Man"
    assert binascii.a2b_base64("TW\nFu") == b"Man"
    with pytest.raises(binascii.Error):
        binascii.a2b_base64("TWFu\n", strict_mode=True)
    assert _refused("TWFu\n", "base64") == ("LENGTH", None)
    assert _refused("TWF\n", "base64") == ("CHARACTER", 3)


def test_b32decode_reads_lower_case_only_where_asked_and_this_library_never() -> None:
    assert base64.b32decode("mzxw6ytb", casefold=True) == b"fooba"
    assert _refused("mzxw6ytb", "base32") == ("CHARACTER", 0)


def test_padding_past_a_whole_quantum_is_refused_where_3_11_reads_it() -> None:
    # Python 3.11 reads this as ``Man``, and later lines refuse it: this library refuses it in all.
    assert _refused("TWFu====", "base64") == ("PADDING", 4)
    assert _refused("TWFu====", "base64url") == ("PADDING", 4)
    assert _refused("TWFu===", "base64") == ("LENGTH", None)


@pytest.mark.parametrize("sign", ["+", "-", " ", "_", "\n", "\t", "0x"])
def test_int_reads_a_sign_a_space_and_an_underscore_and_base32_refuses_each(sign: str) -> None:
    # ``int(text, 32)`` of 8 digits with one of these in it is a number, and no text of base32.
    digits = "0000" + "0000"
    for place in range(7):
        text = (digits[:place] + sign + digits[place:])[:8]
        try:
            int(text, 32)
        except ValueError:
            continue
        # What ``int`` reads, the library refuses, at the first character that is not of base32.
        # The text is 8 characters here, so it is refused for a character and not its length.
        assert _refused(text.replace("0", "A"), "base32")[0] == "CHARACTER", text


def test_a_refusal_leaves_no_cycle_for_the_collector() -> None:
    # An exception that is held by a frame that its traceback holds waits for the collector, and a
    # loop of refusals piles up until it runs.
    gc.collect()
    gc.disable()
    try:
        for _ in range(500):
            for fmt in (FORMATS["base64"], FORMATS["base32"]):
                for read in (fmt.read_bytes, fmt.try_read_bytes, fmt.write_str):
                    with contextlib.suppress(BytesParserError):
                        read("AAA$")
                with contextlib.suppress(BytesParserError):
                    fmt.read_bytes(b"A\xff")
            BytesFormat(encoding="base16", length=1).try_read_bytes("AAAA")
            with contextlib.suppress(BytesParserError):
                BytesFormat(encoding="base16", length=1).read_bytes("AAAA")
        assert gc.collect() == 0
    finally:
        gc.enable()
