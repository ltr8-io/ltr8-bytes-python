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
- One dependency, of the ltr8 family: `ltr8-unicode-units`, which counts the characters of octets
  that are no ASCII, as UTF-8 decodes them.
- Typed: the package carries `py.typed`, and its own types pass `mypy --strict`.

Install it with `pip install ltr8-bytes`. It is imported as `ltr8.bytes`, and `ltr8` is a namespace
package that other ltr8 libraries share.

## A first look

Import the names, as these examples do. Nothing here binds the name `bytes`, which is the
language's.

```python
from ltr8.bytes import BytesFormat

STANDARD = BytesFormat.STANDARD
STANDARD.read("Zm9vYmFy")  # b'foobar'
BytesFormat(encoding="base32").read("MZXW6YTBOI======")  # b'foobar'
BytesFormat(encoding="base16").write(b"foobar")  # '666f6f626172'
BytesFormat(encoding="base64url").write(b"fooba")  # 'Zm9vYmE='
STANDARD.read(b"Zm9vYmFy")  # b'foobar'
```

A text that is refused raises a `ValueError` that says why and where. The message holds no
character of the text:

```python
from ltr8.bytes import BytesSyntaxError

try:
    STANDARD.read("Zm9v\nYmF")
except BytesSyntaxError as error:
    error.reason  # 'CHARACTER'
    error.index  # 4
    str(error)  # 'the character at index 4 is not of the base64 alphabet'
```

Beside each read is one whose name begins `try_`, which answers `None` where it refuses, and
`is_valid`, which answers whether. Neither raises, nor calls a refusal. The empty text is no
refusal: it is no octets, `b""`, which is false, so test the answer of `try_read` with
`is None`:

```python
STANDARD.try_read("Zm9vYmF")  # None
STANDARD.try_read("")  # b''
STANDARD.is_valid("Zm9v YmFy")  # False
```

A format takes options on the number of octets, and refuses a text for them before it reads a
character, naming the option. A write is held to them as a read is:

```python
from ltr8.bytes import BytesConstraintError

short = BytesFormat(encoding="base16", min_length=2, max_length=4)
short.read("beef")  # b'\xbe\xef'
try:
    short.read("be")
except BytesConstraintError as error:
    error.constraint  # 'MIN_LENGTH'
    error.count  # 1
short.is_writable(b"\x00" * 5)  # False
```

`allow_missing_padding` reads a text of base64 or base64url whose last quantum lacks its padding,
as RFC 9651 and RFC 7515 write it. A write pads always:

```python
unpadded = BytesFormat(encoding="base64url", allow_missing_padding=True)
unpadded.read("Zm9vYmE")  # b'fooba'
unpadded.write(b"fooba")  # 'Zm9vYmE='
```

A read can make a value of the caller's own, by a function handed the octets once the whole text is
read. A refusal of the caller's own is given to the format, and answers the exception that a
refused read or write raises. It is handed the very text the read was given, its range, the format,
and why:

```python
STANDARD.read_value("Zm9vYmFy", len)  # 6


class Refusal:
    def syntax(self, text, pos, endpos, fmt, reason, index):
        return ValueError(f"no {fmt.encoding}: {reason} at {index}")

    def length(self, text, pos, endpos, fmt, constraint, count, bound):
        return ValueError(f"{count} octets, over {bound}")


mine = BytesFormat(max_length=4, read_refusal=Refusal())
try:
    mine.read("Zm9vYmFy")
except ValueError as error:
    str(error)  # '6 octets, over 4'
```

## The public surface

Everything is in `ltr8.bytes`. The value is `bytes`, and the text a `str`, or its octets in `bytes`,
a `bytearray` or a `memoryview` of bytes, the type `Octets`. A text, a value and a refusal's
arguments are positional only, and each option is by keyword.

| Task                                                   | Name                                                          |
| ------------------------------------------------------ | ------------------------------------------------------------- |
| One of the four encodings                              | `BytesEncoding`: `"base64"`, `"base64url"`, `"base32"`, `"base16"` |
| All four, in the order of the RFC                      | `BYTES_ENCODINGS`, a tuple                                    |
| A format, made from options                            | `BytesFormat(*, encoding="base64", length=None, min_length=None, max_length=None, allow_missing_padding=False, read_refusal=None, write_refusal=None)` |
| The format of base64 and no option                     | `BytesFormat.STANDARD`                                        |
| What holds in a format                                 | `fmt.encoding`, `fmt.length`, `fmt.min_length`, `fmt.max_length`, `fmt.allow_missing_padding` |
| Read the octets, and raise a refusal                   | `fmt.read(text, /, pos=0, endpos=sys.maxsize)`          |
| Read the text as it is given, judged                   | `fmt.read_str(text, /, pos=0, endpos=sys.maxsize)`, a `str`   |
| Read a value of the caller's, from the octets          | `fmt.read_value(text, value, /, pos=0, endpos=sys.maxsize)`   |
| Each read, with `None` in place of a refusal           | `fmt.try_read`, `try_read_str`, `try_read_value`        |
| Whether a text is read                                 | `fmt.is_valid(text, /, pos=0, endpos=sys.maxsize)`, which reads the text and drops the octets |
| Write octets, or a text as given                       | `fmt.write(octets, /)`, `write_value(octets, /)`, `write_str(text, /)`, each a `str` |
| Whether each write writes                              | `fmt.is_writable`, `is_writable_value`, `is_writable_str` |
| A refusal of the caller's own                          | `BytesFormat.ReadRefusal`, `BytesFormat.WriteRefusal`, the methods each needs |
| The library's refusals                                 | `BytesFormat.DEFAULT_READ_REFUSAL`, `DEFAULT_WRITE_REFUSAL`   |
| A text that is not of the encoding                     | `BytesSyntaxError`: `reason`, `index`                         |
| Octets of a number that the options refuse             | `BytesConstraintError`: `constraint`, `count`, `bound`        |
| Either of them                                         | `BytesParserError`, a `ValueError`                            |
| The types of those names, to annotate with             | `Reason`, `Constraint`, `Octets`                              |

A format is immutable, hashable, equal to another of the same options and the same refusals, and it
pickles where its refusals do. Make one, keep it, and share it between threads. `min_length` is 0
where it is not set, and `max_length` is `None`: the bound in force is then 16 MiB, or 128 MiB where
`length` is set.

A refusal of the caller's is any object with the methods, called by position, each answering the
exception to raise; a format refuses one that lacks a method with a `TypeError` when it is made.
`ReadRefusal.syntax(text, pos, endpos, fmt, reason, index)` and
`ReadRefusal.length(text, pos, endpos, fmt, constraint, count, bound)` are handed the very object
the read was given and its range, held to the text. `WriteRefusal.syntax(text, fmt, reason, index)`
is handed the caller's text, of `write_str` alone, and `WriteRefusal.length(fmt, constraint, count,
bound)` no text and nothing of the octets. A write of octets is refused for their number alone,
since every octet has a text.

### The calls of 1.0.0, and those that take their place

| 1.0.0                                               | Now                                                             |
| --------------------------------------------------- | --------------------------------------------------------------- |
| `parse_bytes(text, encoding, ...)`                  | `BytesFormat(encoding=encoding).read(text, ...)`          |
| `try_parse_bytes`, `is_valid_bytes`                 | `fmt.try_read`, `fmt.is_valid`                            |
| `bytes_text(octets, encoding)`                      | `BytesFormat(encoding=encoding).write(octets)`, held to the format's bounds |
| `BytesParser(encoding, length=..., ...)`            | `BytesFormat(encoding=encoding, length=..., ...)`               |
| `parser.parse`, `try_parse`, `is_valid`             | `fmt.read`, `try_read`, `is_valid`                  |
| `parser.violation(octets)`                          | `fmt.is_writable(octets)`, and the `constraint` of the refused `write` |

## Conformance to RFC 4648

The library passes every case of the project's conformance suite, kept at the hub, at the commit its
file `SUITE_PIN` names: 6,790 cases of 18 files, written to version 3 of the case format. It runs
all 6,790 and skips none: the 859 cases of `octets`, the 985 of `allow_missing_padding`, the 64
cases of a text that holds a lone surrogate, as a `str` can, and the 564 that write a value, 508 of
them under options and 252 refused. Every refusal for a length is held to its count and its bound,
the 940 that state a count among them. Each case is asked of the format made of its options, or of
none where it sets none, of `STANDARD` where it is of base64 and sets no option, and of one made of
the same options with a caller's refusals, through every read: to the octets, to a value function,
and of the text as given; of the read that answers `None`, of the one that answers whether, of a
range of a larger text, of the text's UTF-8 as octets, of the write of the text as given, and of
every write and its check. A text refused for an option of length is read again without it, and its
octets written again under it are refused for the same option with the same count. A refusal holds
nothing of the text, whatever its length.

## The limits

Every read is limited in the octets its text holds, from the size of the text and before a character
of it is read. The limits are the library's own, and RFC 4648 sets none.

| What is parsed                                     | Default | Upper bound |
| -------------------------------------------------- | ------: | ----------: |
| base64, base64url, base32, base16, in octets decoded | 16 MiB (16,777,216) | 128 MiB (134,217,728) |

- **A text over the default is refused** with a `BytesConstraintError`, whose `constraint` is
  `'MAX_LENGTH'` and whose `count` is the octets it would hold, and not with a `BytesSyntaxError`:
  the text is not malformed, the library declines it. `read` raises the two apart.
  `try_read` and `is_valid` answer `None` and `False` for both, so a caller who wants to tell
  them apart reads with `read`. The message says octets: `the text holds 16777218
  octets, more than max_length 16777216`.
- **A caller raises the limit** with a format, to 128 MiB at most:

  ```python
  big = BytesFormat(max_length=64 * 1024 * 1024)
  big.max_length  # 67108864
  ```

- **The upper bound is the last.** A `max_length` above 128 MiB makes no format, and there is no way
  to say that there is no limit. A text beyond that takes a reader of one's own.
- **`min_length` and `length` count octets too.** A `length` is one size and needs no `max_length`
  beside it: a `length` of 20 MiB makes a format, whose maximum is then 128 MiB, judged before the
  length (ltr8-io/ltr8-bytes#58). A `min_length` above the default makes one only with a
  `max_length` or a `length` of as much. Options that admit nothing are a `ValueError`: one below 0
  or above 128 MiB, a `min_length` above the `max_length` that is set or the default, and a `length`
  outside the two. A `max_length` or a `length` of 0 admits the empty text alone.
- **The number is counted from the size of the text**: its code points, a lone surrogate one and
  each of two in a row one, whatever their octets of UTF-8, less the `=` that end it, up to two in
  base64 and base64url and six in base32. Of octets, it is the characters UTF-8 decodes them to,
  each maximal subpart of an ill-formed sequence one. For a text of
  the encoding it is the number of octets read. For any other it decides alone whether the options
  or the form refuse the text: `TW$=` counts two, so it is refused for its `$` where
  `length` is 2, and for its length where `length` is 3.
- **The options are judged before the length of the text, and the length before any character.** A
  text that the options refuse is refused for that, whatever else is wrong with it.
- **A read of a range holds the range alone.** What stands around it is no part of its size.
- **A write is limited as a read is**, by the number of octets to write, before any text is made.
  In 1.0.0 it was not limited. Its refusal says octets to write: `there are 16777217 octets to
  write, more than max_length 16777216`.

## What a read costs

Measured by `scripts/measure.py`, in one run on one machine. No test of the library holds a clock.

| One read, 16 MiB of octets            | base64 | base64url | base32 | base16 |
| ------------------------------------- | -----: | --------: | -----: | -----: |
| Python 3.11, `read`                   | 36 ms  | 50 ms     | 47 ms  | 7 ms   |
| Python 3.11, `try_read`               | 44 ms  | 58 ms     | 56 ms  | 20 ms  |
| Python 3.11, `read` of octets         | 39 ms  | 52 ms     | 51 ms  | 11 ms  |
| Python 3.15, `read`                   | 4 ms   | 14 ms     | 57 ms  | 14 ms  |
| Python 3.15, `try_read`               | 18 ms  | 27 ms     | 73 ms  | 34 ms  |
| Python 3.15, `read` of octets         | 7 ms   | 16 ms     | 60 ms  | 18 ms  |
| Memory beyond the text                | 1.00 x the octets | 2.02 x | 2.08 x | 1.00 x |
| Memory beyond the text, of octets     | 2.33 x | 3.35 x    | 3.68 x | 3.00 x |

The memory is the peak of `tracemalloc`, for zero octets as for any other. A read of a part of a
text copies the part once, and nothing of what stands before or after it: base64 of 16 MiB read from
a document holds 2.33 times the octets, which is the octets once and the part, 1.33 times, once. A
read of octets decodes its range once, as latin-1, and holds the same. The memory of a read of
128 MiB is eight times that, and so is its time, about. A write of 16 MiB takes 1 to 24 ms in every
encoding but base32 on 3.11, which takes 0.5 s; on 3.15 it takes 7 ms.

A quiet read, a name that begins `try_` and `is_valid`, makes no exception, where the host's
decoders raise one to refuse. So it judges the text first, by what ends it and whether the rest is
of the alphabet, a block at a time, and hands the decoder only a text of the form: that judgement is
the difference between the two reads above.

A text that is refused costs a quiet read less than reading it, a read that raises up to some 20
times as much, and either next to nothing where an ASCII text's size refuses it:

- A text over the limit is refused after looking at the end of it, to find its padding, and nothing
  else. A text of 1 GiB is refused at once, with no memory.
- A text beyond ASCII is sized by its length in code points, which `str` holds, so a text of any
  size is sized at once and in no memory. A part that holds one character beyond ASCII is refused
  at that, found in place, and is not copied to be asked. Octets beyond ASCII are counted in place
  by ltr8-unicode-units: 100 million `é` as octets are sized in 0.1 s and 0.04 MiB.
- A text that is refused for a character, read by a read that raises, is first offered to the
  decoder, which holds the octets it had made, and then searched once for the character, at about
  5 ns a character without a copy: base64 of 16 MiB is refused at its last quantum in 161 ms on 3.11
  and 97 ms on 3.15, and at its middle in 76 and 51 ms. A quiet read refuses the same texts in 4 to
  14 ms, and holds 0.05 MiB.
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
- **Missing padding** is an option of base64 and base64url alone, off where it is not given; a
  format of base32 or base16 is not made with it set. Under it the length is refused only where the
  last quantum is one character and no `=` ends the text. `TQ` and `TQ=` read as `TQ==`, and `TWE`
  as `TWE=`. A `=` is still `PADDING` where it begins a quantum or follows its first character, and
  where a single `=` after two characters is followed by something other than a second; more `=`
  than complete the quantum are `TRAILING` at the first too many (`TQ===` and `TWE==` at 4).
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
- **A text is a `str` or its octets.** An index counts code points of a `str` and octets of octets,
  from the start of the text. An octet beyond ASCII is outside every alphabet, and no `=`, and its
  index is the octet's: `éAAAAA==` is refused in base32 at 6 as a `str` and at 7 as its UTF-8.
  Octets are read in place, and no view of them is held after a read. A text that holds a lone
  surrogate is refused, as any other character that is not of the alphabet is.
- **A read takes a part of a larger text**, by `pos` and `endpos`, as `re.Pattern.match` does, but
  that an index too large to hold is held to the text, where `re` raises an `OverflowError`. The
  whole part has to be a text of the encoding, and an index counts from the start of the text:

  ```python
  document = "id=Zm9vYmFy;"
  STANDARD.read(document, 3, 11)  # b'foobar'
  STANDARD.try_read(document, 3)  # None
  ```

- **Writing pads always**, writes base32 in upper case and base16 in lower case. RFC 4648 section 8
  writes base16 in upper case; the lower case is the project's choice, and `bytes.hex()` is the
  same. `write` takes `bytes`, `bytearray` and a `memoryview` of any layout, as the bytes it
  holds, and a `str` is a `TypeError`. `write_str` answers the text as given, where the format
  reads it, and refuses it as the read would.
- **A subclass is read and written as the value it holds.** A `str` subclass is read through
  `str`'s own methods, and a subclass of `bytes` or `bytearray` through the buffer of the built-in
  type, which a write counts and writes from. No `__len__`, `__iter__`, `__getitem__`, `hex`,
  `encode`, `__str__`, `__eq__`, `__hash__` or `__buffer__` of a subclass is called by a read, a
  write or a check, so what it says of itself changes no answer. From Python 3.12 the host calls a
  subclass's `__release_buffer__` when the library lets the octets go; it changes nothing read. If
  it raises, the host hands the error to `sys.unraisablehook`, which prints it by default, and the
  read, the check or the write answers as it would of the plain octets. An encoding given as a
  `str` subclass is judged as the plain `str` it holds.
- **A list of options admits what it holds**: an option is unset where it is `None`, and a 0 is a
  number. A `bool` is no number, and neither is a `float` that equals one: both are a `TypeError`.
  A format holds plain `int`s of its own, and not the caller's objects.
- **The library's refusal holds nothing of the text, and `str(error)` can be logged whatever the
  text.** The
  message states the reason, the index, counted in the text passed, and a length or a count. No
  message, attribute, cause or note holds a character of the text, quoted or named. A caller that
  shows its text quotes it itself, with the `quote` of ltr8-unicode-units. The traceback of an error
  that was caught does hold the frames that read the text, as any exception's does: a caller who
  keeps errors drops that with `error.with_traceback(None)`.
- **An argument of the wrong type is a `TypeError`**, also from a read whose name begins `try_`, and
  an encoding that is none of the four is a `ValueError`. A value function that answers `None` is a
  `TypeError`, since no read answers `None` as a value.

## Why the standard library's answers differ

This library reads by `binascii` for base64, base64url and base16, and by `int` for base32. The
host judges a text that a read that raises reads: a text of base64 or base16 that it accepts is
never scanned by this library. A quiet read judges the text itself first, and hands the host only a
text of the form. The tests hold each host decoder, and the judgement, to the standard on each
Python (`tests/test_differential.py`, `tests/test_blocks.py`). A text that is refused is searched for its reason and index, by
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
examples of this page, and read, write and refuse texts and octets of 16 MiB and of 128 MiB. No test
alone needs more than 0.8 GB, measured, so about 1 GB is enough. A run of every test together peaked
at 3.9 GB on macOS, whose allocator keeps freed blocks.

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
