# ltr8-bytes

`ltr8-bytes` reads and writes four of the five base encodings of [RFC
4648](https://www.rfc-editor.org/rfc/rfc4648): base64, base64url, base32 and base16. It reads a text
strictly, says why and where it refuses one, and writes octets as text. Octets are carried as text
where only text can go. Base32hex, section 7, is not read or written.

The value is Python's own `bytes`, and the text a `str`. This library defines no type for either.
The standard library's decoders read more than the RFC does, so they are no way to ask whether a
text is of an encoding: `base64.b64decode` skips what it does not know, `base64.urlsafe_b64decode`
takes the other alphabet's characters, and `bytes.fromhex` skips spaces. This library reads the
alphabet and the padding of the RFC and nothing else.

It is the Python port of the ltr8-bytes project, whose hub is
[ltr8-io/ltr8-bytes](https://github.com/ltr8-io/ltr8-bytes). Every port reads and refuses alike, by
the project's conformance suite.

## Requirements

- Python 3.11 or later.
- No dependencies: the library imports nothing outside the standard library.
- Typed: the package carries `py.typed`, and its own types pass `mypy --strict`.

Install it with `pip install ltr8-bytes`. It is imported as `ltr8.bytes`, and `ltr8` is a namespace
package that other ltr8 libraries share.

## A first look

Import the names, as these examples do. Nothing here binds the name `bytes`, which is the
language's.

```python
from ltr8.bytes import bytes_text, parse_bytes

parse_bytes("Zm9vYmFy", "base64")  # b'foobar'
parse_bytes("MZXW6YTBOI======", "base32")  # b'foobar'
bytes_text(b"foobar", "base16")  # '666f6f626172'
bytes_text(b"fooba", "base64url")  # 'Zm9vYmE='
```

A text that is refused raises a `ValueError` that says why and where:

```python
from ltr8.bytes import BytesSyntaxError

try:
    parse_bytes("Zm9v\nYmF", "base64")
except BytesSyntaxError as error:
    error.reason  # 'CHARACTER'
    error.index  # 4
    str(error)  # 'the character at index 4 is not of the base64 alphabet'
```

Beside the read are one whose name begins `try_`, for a caller who wants no exception, and one that
answers whether. The empty text is no refusal: it is no octets, `b""`, which is false, so test the
answer of `try_parse_bytes` with `is None`:

```python
from ltr8.bytes import is_valid_bytes, try_parse_bytes

try_parse_bytes("Zm9vYmF", "base64")  # None
try_parse_bytes("", "base64")  # b''
is_valid_bytes("Zm9v YmFy", "base64")  # False
```

A parser takes options on the number of octets, and refuses a text for them before it reads a
character, naming the option:

```python
from ltr8.bytes import BytesConstraintError, BytesParser

parser = BytesParser("base16", min_length=2, max_length=4)
parser.parse("beef")  # b'\xbe\xef'
try:
    parser.parse("be")
except BytesConstraintError as error:
    error.constraint  # 'MIN_LENGTH'
    error.count  # 1
```

## The public surface

Everything is in `ltr8.bytes`. The value is `bytes`, and the text a `str`.

| Task                                                   | Name                                                          |
| ------------------------------------------------------ | ------------------------------------------------------------- |
| One of the four encodings                              | `BytesEncoding`: `"base64"`, `"base64url"`, `"base32"`, `"base16"` |
| All four, in the order of the RFC                      | `BYTES_ENCODINGS`, a tuple                                    |
| Read a text, and raise a refusal                       | `parse_bytes(text, encoding, /, pos=0, endpos=sys.maxsize)`   |
| Read it, with `None` in place of a refusal             | `try_parse_bytes`                                             |
| Whether a text is of the encoding                      | `is_valid_bytes`, which reads the text and drops the octets   |
| The text of octets, padded                             | `bytes_text(octets, encoding, /)`, of `bytes`, `bytearray` or `memoryview` |
| Read under options                                     | `BytesParser(encoding, /, *, length=None, min_length=None, max_length=None)`; `parse`, `try_parse`, `is_valid` |
| What it was made of                                    | `parser.encoding`, `parser.length`, `parser.min_length`, `parser.max_length` |
| The option that this many octets break, if any         | `parser.violation(octets)`, a `Constraint` or `None`          |
| A text that is not of the encoding                     | `BytesSyntaxError`: `reason`, `index`                         |
| Octets of a number that the options refuse             | `BytesConstraintError`: `constraint`, `count`, `bound`        |
| Either of them                                         | `BytesParserError`, a `ValueError`                            |
| The types of those names, to annotate with             | `Reason`, `Constraint`                                        |

A parser is immutable, hashable and equal to another of the same options, and it pickles. Make one,
keep it, and share it between threads. Every option is passed by keyword.

## Conformance to RFC 4648

The library passes every case of the project's conformance suite, kept at the hub, at the commit its
file `SUITE_PIN` names: 3,927 cases of 14 files. It runs 3,372 and skips 555, the cases of `octets`,
a capability this port lacks, since it reads a `str` alone. It runs the 64 cases of a text that
holds a lone surrogate, as a `str` can. Each case is asked of
the plain reads, of a parser made with its options, of the read that answers `None`, of the one that
answers whether, and of a range of a larger text.

## The limits

Every read is limited in the octets its text holds, from the size of the text and before a character
of it is read. The limits are the library's own, and RFC 4648 sets none.

| What is parsed                                     | Default | Upper bound |
| -------------------------------------------------- | ------: | ----------: |
| base64, base64url, base32, base16, in octets decoded | 16 MiB (16,777,216) | 128 MiB (134,217,728) |

- **A text over the default is refused** with a `BytesConstraintError`, whose `constraint` is
  `'MAX_LENGTH'` and whose `count` is the octets it would hold, and not with a `BytesSyntaxError`:
  the text is not malformed, the library declines it. `parse_bytes` raises the two apart.
  `try_parse_bytes` and `is_valid_bytes` answer `None` and `False` for both, so a caller who wants
  to tell them apart reads with `parse_bytes`. The message says octets: `the text holds 16777218
  octets, more than max_length 16777216`.
- **A caller raises the limit** with a parser, to 128 MiB at most:

  ```python
  big = BytesParser("base64", max_length=64 * 1024 * 1024)
  big.max_length  # 67108864
  ```

- **The upper bound is the last.** A `max_length` above 128 MiB makes no parser, and there is no way
  to say that there is no limit. A text beyond that takes a parser of one's own.
- **`min_length` and `length` count octets too.** A `length` is one size and needs no `max_length`
  beside it: a `length` of 20 MiB makes a parser. A `min_length` above the default makes one only
  with a `max_length` of as much. Options that admit nothing are a `ValueError`: one below 0 or
  above 128 MiB, a `min_length` above the `max_length` that is set or the default, and a `length`
  outside the two. A `max_length` or a `length` of 0 admits the empty text alone.
- **The number is counted from the size of the text**: its code points, a lone surrogate one and
  each of two in a row one, whatever their octets of UTF-8, less the `=` that end it, up to two in
  base64 and base64url and six in base32. For a text of
  the encoding it is the number of octets read. For any other it decides alone whether the options
  or the form refuse the text: `TW$=` counts two, so it is refused for its `$` where
  `length` is 2, and for its length where `length` is 3.
- **The options are judged before the length of the text, and the length before any character.** A
  text that the options refuse is refused for that, whatever else is wrong with it.
- **A read of a range holds the range alone.** What stands around it is no part of its size.
- **Writing is not limited.**

## What a read costs

Measured by `scripts/measure.py`, in one run on one machine. No test of the library holds a clock.

| One read, 16 MiB of octets | base64 | base64url | base32 | base16 |
| -------------------------- | -----: | --------: | -----: | -----: |
| Python 3.11, time          | 28 ms  | 41 ms     | 55 ms  | 7 ms   |
| Python 3.15, time          | 5 ms   | 14 ms     | 58 ms  | 14 ms  |
| Memory beyond the text     | 1.00 x the octets | 2.02 x | 2.08 x | 1.00 x |

The memory is the peak of `tracemalloc`, for zero octets as for any other. A read of a part of a
text copies the part once, and nothing of what stands before or after it: base64 of 16 MiB read from
a document holds 2.33 times the octets, which is the octets once and the part, 1.33 times, once. The
memory of a read of 128 MiB is eight times that, and so is its time. A write of 16 MiB takes 1 to 19
ms in every encoding but base32, which takes 0.5 s on 3.11 and 8 ms on 3.15.

A text that is refused costs up to some 20 times what reading it does, and next to nothing where an
ASCII text's size refuses it:

- A text over the limit is refused after looking at the end of it, to find its padding, and nothing
  else. A text of 1 GiB is refused at once, with no memory.
- A text beyond ASCII is sized by its length in code points, which `str` holds, so a text of any
  size is sized at once and in no memory. A part that holds one character beyond ASCII is refused
  at that, found in place, and is not copied to be asked.
- A text that is refused for a character is first offered to the decoder, which holds the octets it
  had made, and then searched once for the character, at about 5 ns a character without a copy:
  base64 of 16 MiB is read in 28 ms on 3.11 and 5 ms on 3.15, and is refused at its last quantum in
  124 ms and 105 ms, and refused at its middle in 59 and 51 ms. The search is the most of that, and
  the host decoder's own refusal is the rest.
- The octets that a refused text of base64 and base16 holds are as many as the decoder had made, up
  to the octets the text would have held: 1.0 times. Base64url holds 1.13 times, and base32 1.19.

## Rules a newcomer meets

- **A text holds the alphabet and the padding and nothing else.** A space, a line break, a character
  beyond ASCII and a character of another alphabet are each refused, as RFC 4648 section 3.3
  requires. A character is one of ASCII: a letter or a digit of another script, which `str.isalnum`
  and `int(text, 16)` take, is refused. Base32 is upper case only, and base16 is read in either
  case, mixed included.
- **The length is judged before any character**, in code points, and is a whole number of quanta: 4
  characters in base64 and base64url, 8 in base32 and 2 in base16. Its reason is `LENGTH`, with no
  index. So `éAAA` is refused for its first character and not for its length.
- **The reasons are four**: `LENGTH`, `CHARACTER`, `PADDING` and `TRAILING`. A constraint is the
  name of its option in upper case: `MIN_LENGTH`, `MAX_LENGTH` or `LENGTH`. The reason, the index
  and the constraint are the same in every port, and a message is this port's own. A minor version
  may add an encoding, a reason or a constraint; a caller that matches every one keeps a default
  arm.
- **Base64 and base64url are judged from the left.** A `=` that begins a quantum, follows its first
  character, or follows its second without a second `=`, is `PADDING` at that `=`. A character after
  the padding is `TRAILING` at the first of them. Base32 is judged for the run of `=` that ends it,
  which is 0, 1, 3, 4 or 6 long, and then from the left, so a `=` before that run is a character
  outside the alphabet.
- **Bits beyond the last octet need not be zero.** `TR==` is read as the octet that `TQ==` names.
  RFC 4648 section 3.5 lets a decoder refuse them, and this library does not.
- **A text is a `str`**, and an index counts code points from the start of the text. A `bytes` is a
  `TypeError`: decode it first. A text that holds a lone surrogate is refused, as any other
  character that is not of the alphabet is.
- **A read takes a part of a larger text**, by `pos` and `endpos`, as `re.Pattern.match` does, but
  that an index too large to hold is held to the text, where `re` raises an `OverflowError`. The
  whole part has to be a text of the encoding, and an index counts from the start of the text:

  ```python
  document = "id=Zm9vYmFy;"
  parse_bytes(document, "base64", 3, 11)  # b'foobar'
  try_parse_bytes(document, "base64", 3)  # None
  ```

- **Writing pads always**, writes base32 in upper case and base16 in lower case. RFC 4648 section 8
  writes base16 in upper case; the lower case is the project's choice, and `bytes.hex()` is the
  same. `bytes_text` takes `bytes`, `bytearray` and `memoryview`, and a `str` is a `TypeError`.
- **A list of options admits what it holds**: an option is unset where it is `None`, and a 0 is a
  number. A `bool` is no number, and neither is a `float` that equals one: both are a `TypeError`.
  A parser holds plain `int`s of its own, and not the caller's objects.
- **A refusal holds nothing of the text, and `str(error)` can be logged whatever the text.** The
  message states the reason, the index, counted in the text passed, and a length or a count. No
  message, attribute, cause or note holds a character of the text, quoted or named. A caller that
  shows its text quotes it itself, with the `quote` of ltr8-unicode-units. The traceback of an error
  that was caught does hold the frames that read the text, as any exception's does: a caller who
  keeps errors drops that with `error.with_traceback(None)`.
- **An argument of the wrong type is a `TypeError`**, also from a read whose name begins `try_`, and
  an encoding that is none of the four is a `ValueError`.

## Why the standard library's answers differ

This library reads by `binascii` for base64, base64url and base16, and by `int` for base32. The
host judges a text that is read: a text of base64 or base16 that is accepted is never scanned by
this library, and the tests hold each host decoder to the standard on each Python
(`tests/test_differential.py`). A text that is refused is searched for its reason and index, by
this library's own scan, so that it gives the suite's answer for every text. What the
standard library reads that RFC 4648 does not, and this library refuses:

| Host                                   | Reads                                                          |
| -------------------------------------- | -------------------------------------------------------------- |
| `base64.b64decode(text)`               | a space, a line feed, `$` and any other ASCII character it does not know, skipped, and padding that follows a whole quantum, `TWFu====`; a character beyond ASCII is a `ValueError` and is not skipped |
| `base64.urlsafe_b64decode(text)`       | `+` and `/`, which are base64's                                |
| `binascii.a2b_base64(text)`            | a line feed, a space, `$` and any other character it does not know, skipped; with `strict_mode=True` on 3.11, padding that follows a whole quantum, `TWFu====` |
| `bytes.fromhex(text)`                  | a space between the pairs of digits                            |
| `base64.b32decode(text, casefold=True)`| lower case                                                     |

## Building

```
python -m pip install --group dev    # pip 25.1 or later
ruff check
ruff format --check
mypy
scripts/fetch-suite.sh               # fetches the project's conformance suite into .suite/
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment and imports it
python scripts/measure.py            # the figures of What a read costs
```

The tests include the conformance suite, and fail where it is not fetched. They also run the
examples of this page, and read and refuse texts of 16 MiB and of 128 MiB. No test alone needs more
than 0.6 GB, measured, so about 1 GB is enough. A run of every test together peaked at 3.3 GB on
macOS, whose allocator keeps freed blocks.

## Issues and contributions

This library is the Python port of the ltr8-bytes project, whose hub is
[ltr8-io/ltr8-bytes](https://github.com/ltr8-io/ltr8-bytes). Every port at the same `MAJOR.MINOR`
has the same surface and gives the same answers; the patch is each port's own. The project's
documentation is published at https://ltr8.io.

A problem with this library is reported at the hub's
[issues](https://github.com/ltr8-io/ltr8-bytes/issues). Pull requests are not accepted here: the
ports must stay in conformance, so a change is made by the project across every port at once, from
an issue at the hub, which a pull request to one port cannot do. The hub's
[CONTRIBUTING.md](https://github.com/ltr8-io/ltr8-bytes/blob/main/CONTRIBUTING.md) gives the policy
in full.

## Origin

This port was written from the hub's documents, its conformance suite and RFC 4648, and from no
other port's code. Like every port of the project, it knows nothing of TSON and is useful without
it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](https://github.com/ltr8-io/ltr8-bytes-python/blob/main/LICENSE).
