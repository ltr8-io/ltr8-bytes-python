# ltr8-bytes — RFC 4648 base encodings

A Python library, `ltr8.bytes`. It depends on nothing. Every module but `__init__.py` is private:

| File | What it holds |
|---|---|
| `_read.py` | The read: the range that `pos` and `endpos` give, the options and their judgement of the size, the order of what is judged, and the refusal of a text |
| `_forms.py` | The four forms, each with its quantum, its bits and its padding, and the scan that says why a text is none of them |
| `_codec.py` | The octets of a text that is of the form, by the standard library's decoders, and the text of octets |
| `_utf8_length.py` | The size of a range of a text in UTF-8, in blocks |
| `_parser.py` | `parse_bytes`, `try_parse_bytes`, `is_valid_bytes`, `bytes_text`, and `BytesParser` |
| `_errors.py` | The refusals and the types of their values |

**The value is the standard library's `bytes`, and the text a `str`; the port defines no type for
either.** It reads the text itself, strictly, since the host's decoders read more than RFC 4648
does (`tests/test_host.py` runs each). It judges a text by its own scan: the standard library's
`binascii.a2b_base64` and `binascii.unhexlify` do the arithmetic of base64 and base16 and are
trusted with nothing else, and base32 is read by `int(digits, 32)` after the digits are checked.
`re` is the engine of the scan, with every character written as an ASCII range: no `str.isalnum`,
`\w` or `int(text, 16)` judges a text.

`README.md` is the account a consumer reads. Outstanding work is the hub's issues, and this
repository keeps no list of its own.

This repository is the Python port of the ltr8-bytes project, one library in several languages,
managed from its hub, `../ltr8-bytes` ([ltr8-io/ltr8-bytes](https://github.com/ltr8-io/ltr8-bytes)),
whose `CLAUDE.md` describes the flow across repositories. The hub holds what every port shares:

- the issues, for every port: this repository takes none;
- `conformance/cases/`, the conformance suite, whose `README.md` is the contract of what every port
  answers. The tests here read it at the hub commit `SUITE_PIN` names;
- `docs/surface.md`, each public name in each language;
- `docs/differences.md`, the differences between ports that are deliberate, and the capabilities a
  port lacks. This port lacks none;
- `docs/releasing.md`, the rules every release keeps.

Three of the project's rules bear on every change here:

- **No port is the reference.** RFC 4648 is, and the hub's contract. What another port answers
  settles nothing.
- **A change starts from an issue at the hub**, which a commit and a pull request name as
  `Refs ltr8-io/ltr8-bytes#N` and never close. Issues are off in this repository, and third parties
  cannot open pull requests here (`CONTRIBUTING.md`).
- **The version is the project's**, in lockstep with every port.

## Provenance

Written from the hub's documents, its conformance suite and RFC 4648, with no other port's code
read. Nothing was imported. The tests that are not the suite's are this port's own, and so is the
second reading that `tests/reference.py` is, which `tests/test_differential.py` holds the library
to.

## Build

**This list is the CI job, in order** (`.github/workflows/ci.yml`).

```bash
python -m pip install --upgrade pip  # a dependency group needs pip 25.1 or later
python -m pip install --group dev
ruff check
ruff format --check
mypy                                 # --strict, over src and tests
scripts/fetch-suite.sh               # the conformance suite, into .suite/, at SUITE_PIN
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment, imports it
```

CI runs the job on Python 3.11, the oldest `pyproject.toml` admits, and on the newest released line,
3.15. The tests make texts of 16 MiB and of 128 MiB and one octet more, and need about 3 GB.

- The tests run against `src/`, with nothing installed. `scripts/smoke.sh` takes the one wheel in
  `dist/`, so `dist/` holds only what the build just left there.
- `scripts/fetch-suite.sh` takes the suite from the sibling checkout `../ltr8-bytes` where that
  holds the commit, and otherwise from GitHub, with no token. A suite that is not fetched, or is of
  another commit, fails the tests and is never skipped.
- `LTR8_HUB_BYTES` names another checkout of the hub to read the cases of, so that a change to the
  suite is tried before the pin moves. With it, the hub's `ltr8cases.py plant` shows that the reader
  finds a fault: give `--out` a directory `conformance/cases` within the one it names.
- `python scripts/measure.py` prints the time and the memory of a read and a write at the greatest
  lengths, and of a refused text of any size, which the README's What a read costs states. No test
  holds a clock.

## Shipping a change

Every change reaches `main` through a pull request, prose included.

1. The change serves an issue at the hub, unless it is of prose alone. It is made on a branch from
   an up-to-date `main`.
2. A fix starts from its test, seen to fail without it.
3. The whole of Build passes on Python 3.11 and on 3.15, each in an environment of its own.
4. `README.md` and the Invariants below are true of the branch, and `CHANGELOG.md` has what a user
   sees, under `## Unreleased`.
5. Each commit and the pull request name the issue as `Refs ltr8-io/ltr8-bytes#N`, never with a
   closing keyword.
6. A CI result is believed only once its run is matched to the head commit by its SHA
   (`gh run list --commit <sha>`).
7. A pull request of code is read by someone who did not write it. The manager merges it, with a
   merge commit, and deletes its branch.

## Releasing

None has been made. A version published on PyPI is permanent, and no version is set anywhere until
the owner has agreed it. `version` in `pyproject.toml` is a placeholder, `0.0.0.dev0`, and the
classifier `Private :: Do Not Upload` has PyPI refuse the package. `pyproject.toml` names no
`authors`: that is the owner's to settle.

1. Before the first tag, the owner makes the environment `pypi` in this repository, with themselves
   as required reviewer and the tags `v*` alone admitted, and a pending trusted publisher on PyPI:
   owner `ltr8-io`, repository `ltr8-bytes-python`, workflow `release.yml`, environment `pypi`.
   Without the environment the workflow would wait for nobody.
2. A pull request sets `version`, in PEP 440's spelling, gives the changelog's section its version
   and day, and, the first time, removes the classifier and gives the README its install line. On
   the owner's word its merge commit is tagged `v<version>`.
3. The tag runs `.github/workflows/release.yml`. It refuses a tag that is not the version or is not
   on `main`, runs the CI job on Python 3.11, and waits at the environment for the owner, whose
   approval publishes.
4. A pull request sets `version` to the next development version.

## Conventions

- Python 3.11, and no runtime dependency. The dev tools are the `dev` dependency group, each pinned
  exactly.
- `ltr8` is a namespace package, with no `src/ltr8/__init__.py`.
- **A comment says why, never what.** Present tense, current contract. The public surface is the one
  place a docstring says what.
- A behaviour is pinned by a test that asserts results exactly. A message is compared whole.
- No control character, bidirectional control or lone surrogate in source or tests, nor a character
  beyond ASCII: an escape, written `\U000000e9` and not `é`. A lone surrogate is `chr(0xD800)` or
  an escape in a string that a test passes on.
- An internal contradiction is an explicit `raise AssertionError(...)`, never an `assert` statement
  in `src/`, which `python -O` strips.
- A refusal is raised where it is made, by `raise _syntax(...)`, and never held by a name of the
  frame that raises it: the error, its traceback and the frame would be a cycle that waits for the
  collector.
- 100 columns, prose and code, tables and URLs excepted. `ruff format` wraps no comment.
- **No test reads a clock.** A rule that a read looks no further is held by what it looks at, or by
  the memory it holds.

## Invariants

Each is easy to break silently; the test that holds it is named, and was seen to fail with the rule
broken.

- **Every case of the suite is asked, and passes**: 3,256 at the pin, none skipped, with the count
  of each file asserted (`test_conformance_suite.py::test_answers_every_case` and
  `::test_asks_every_case_there_is`). Each is asked of the plain read, of a parser made with its
  options or with none, of the read that answers None, of the one that answers whether, of a range
  of a larger text, of the writer, and of the judgement of the octets by the options
  (`::test_asks_the_judgement_of_a_value_where_there_is_one`). A case is never changed to fit the
  port.
- **A suite that is not fetched, or is of another commit, fails** and never skips
  (`test_conformance_suite.py::test_a_suite_that_is_not_fetched_fails`). A wrong answer in a copy of
  the cases fails it (`::test_finds_a_wrong_answer`, and `ltr8cases.py plant` as Build says).
- **The suite's reader passes over nothing it does not know** (`test_suite_reader.py`, as the
  other Python ports have it).
  `suite_reader.py` knows nothing of base encodings, so that another port can take it.
- **The library agrees with a second reading** that shares no code with it: a walk of the text one
  character at a time, in quanta, with a register of bits, and a count of the UTF-8 by hand. Over
  every short text of a small alphabet, with and without options, over random octets, their text
  and the text damaged, and over random texts of every character (`test_differential.py`).
- **The options are judged first, from the size of the text and before any character**, then the
  length of the text in code points, then the characters
  (`test_options.py::test_the_options_are_judged_before_the_length_and_before_any_character`). The
  number counted is the octets of the text's UTF-8, a lone surrogate three, less the `=` that end it
  (`test_options.py::test_the_count_is_the_octets_of_utf8_less_the_padding`).
  Where more than one option is broken the first of `MIN_LENGTH`, `MAX_LENGTH` and `LENGTH` is named
  (`test_options.py::test_each_option_judges_the_octets_and_names_the_first_it_breaks`).
- **The default maximum is 16 MiB and the upper bound 128 MiB**, each read and refused one octet
  beyond, in every encoding
  (`test_limits.py::test_the_default_admits_16_mib_and_refuses_one_octet_more` and
  `::test_the_upper_bound_admits_128_mib_and_refuses_one_octet_more`). A `length` needs no maximum,
  and a `min_length` beyond the default needs one of as much
  (`::test_an_exact_number_beyond_the_default_needs_no_maximum`,
  `::test_a_minimum_beyond_the_default_with_a_maximum_of_as_much`). Options that admit nothing make
  no parser, each rule broken once, with its message
  (`test_options.py::test_options_that_admit_nothing_make_no_parser`).
- **A refused text costs no more than its size says, and a text of any size costs a block.** A text
  over the limit is looked at in its last six characters alone
  (`test_limits.py::test_an_ascii_text_over_the_limit_is_refused_after_looking_at_its_end_alone`,
  `::test_a_huge_ascii_text_is_refused_for_its_size_without_a_copy_or_a_scan`), a text beyond ASCII
  is counted in blocks of 65,536 characters, each once
  (`::test_a_text_beyond_ascii_is_counted_in_blocks_and_none_of_it_is_encoded_at_once`,
  `::test_a_huge_text_beyond_ascii_costs_a_block_of_memory_and_no_more`), and a text refused for a
  character holds at most the octets it would have held
  (`::test_a_refused_text_of_the_largest_size_holds_no_more_than_the_octets_it_would_have_held`).
- **A read holds the octets once, or twice for base64url and base32, and never the text again**
  (`test_limits.py::test_the_memory_of_a_read_is_the_octets_once_or_twice_and_not_the_text`).
- **A character is one of ASCII's, in every place of every code point there is**
  (`test_reads.py::test_a_character_of_the_alphabet_is_one_of_ascii_in_every_script`). `\w`,
  `str.isalnum` and `int(c, 16)` take the letters and digits of every script, and the suite would
  not show it.
- **The reasons and indexes are the contract's**, an index in code points, with a character beyond
  U+FFFF before it (`test_reads.py::test_refuses_for_the_reason_and_the_index_the_contract_gives`).
  A refusal for `LENGTH` has no index.
- **The host's decoders are trusted with arithmetic alone.** Python 3.11's strict base64 reads
  `TWFu====`, which a guard refuses
  (`test_host.py::test_padding_past_a_whole_quantum_is_refused_where_3_11_reads_it`).
  `int` reads a sign, a space and an underscore in what is base32's digits, and the digits are
  checked first
  (`test_host.py::test_int_reads_a_sign_a_space_and_an_underscore_and_base32_refuses_each`).
  Base64url refuses `+` and `/` (`test_reads.py::test_the_alphabets_are_the_standards`).
- **Bits beyond the last octet are read and dropped, and written as zero**
  (`test_differential.py::test_trailing_bits_are_read_and_dropped_and_written_as_zero`, and the
  suite's `choice-trailing-bits`).
- **Writing pads always, base32 in upper case and base16 in lower case**
  (`test_reads.py::test_writes_what_rfc_4648_section_10_writes_in_upper_case_except_base16`,
  `test_differential.py`). `bytes_text` takes `bytes`, `bytearray` and `memoryview`, and any other
  type is a `TypeError` (`test_reads.py::test_octets_are_not_a_str_or_anything_else`).
- **`pos` and `endpos` are held to the text as `re` holds them**, but that an index too large to
  hold is held too, where `re` raises. An index counts from the start of the text, what stands
  around a part changes no answer, and the rest of a text is not copied (`test_ranges.py`).
- **A text is a `str`**, and bytes are a `TypeError` that says so, also from a read whose name
  begins `try_` (`test_reads.py::test_a_text_is_a_str`). An encoding that is none of the four is a
  `ValueError` that does not quote it, and one that is no `str` a `TypeError`
  (`::test_an_encoding_that_is_none_of_the_four_is_a_value_error_that_does_not_quote_it`,
  `::test_an_encoding_that_is_no_str_is_a_type_error`).
- **An option is a whole number, and a `bool` is none**, a `float` that equals one neither
  (`test_options.py::test_an_option_that_is_no_whole_number_is_a_type_error`). A parser holds plain
  `int`s and its own `str` (`::test_a_parser_holds_plain_ints_and_not_the_callers_objects`,
  `::test_the_encoding_is_held_as_the_librarys_own_str`), is equal to another of the same options,
  hashes alike, and pickles and copies whole
  (`::test_two_parsers_of_the_same_options_are_equal_hash_alike_and_copy_whole`). It is immutable
  (`::test_a_parser_is_immutable`). Its pickle holds its options alone
  (`::test_a_parser_pickles_as_its_options_alone`).
- **The message of a refusal is safe to log, and the refusal is not always.** A message is exactly
  the one stated, shows one character of the text at most, as an escape, quotes no text, and no
  value of any length given as an option
  (`test_refusals.py::test_the_message_of_a_character_shows_it_as_an_escape`,
  `::test_the_messages_of_each_other_kind_of_refusal_are_these`,
  `::test_the_message_of_a_constraint_is_as_stated_and_quotes_no_text`, and the messages of
  `test_options.py::test_options_that_admit_nothing_make_no_parser`). No attribute of a refusal
  holds the text, though its traceback does, as any exception's does
  (`test_refusals.py::test_keeps_nothing_of_the_text`,
  `::test_holds_the_text_by_its_traceback_alone`). A refusal pickles and copies whole, with what a
  caller added (`::test_pickles_and_copies_whole`). An exception that does not pickle breaks the
  pool of the process that raises it.
- **A refusal leaves no cycle for the collector**
  (`test_host.py::test_a_refusal_leaves_no_cycle_for_the_collector`).
- **Every type hint of a public class and function resolves**
  (`test_surface.py::test_every_type_hint_resolves`). `__init__.py` names each class as of
  `ltr8.bytes`, and what reads the hints of a class looks for their names there. So no module has
  `from __future__ import annotations`, which would leave a hint as a name.
- **The wheel holds nothing outside `ltr8/bytes/`** (`scripts/smoke.sh`). An `ltr8/__init__.py`
  would hide `ltr8.uuid`.
- **The public surface is exactly what `test_surface.py` lists.** The least is public: a name can be
  added after 1.0.0 and not removed. The library defines no type of octets
  (`test_surface.py::test_defines_no_type_of_octets`).
- **The README's examples answer as they are written, and its figures of the limits are held**
  (`test_readme.py`).

## Its design in Python

These are this port's own choices, in Python's idiom.

- The value is `bytes`, and the text a `str`. A `bytes` text is a `TypeError`, so the port reads no
  octets and lacks no capability: the suite has no case of `octets`, and the 64 of a lone surrogate
  are run.
- An index, `pos` and `endpos` count code points. The size of a text is the octets of its UTF-8:
  `text.isascii()` says that it is its length, and any other text is counted a block of 65,536
  characters at a time, with `surrogatepass`, so that a lone surrogate counts three. Two surrogates
  in a row are two lone ones, in a `str`, and count six.
- An option is unset where it is `None`, and a 0 is a number.
- The reasons and constraints are strings, `Reason` and `Constraint`, the suite's, and a constraint
  is its option's name in upper case.
- `try_parse_bytes` answers None for every refusal, and only for a refusal: a wrong type still
  raises. The empty text is `b""`. `is_valid_bytes` is `try_parse_bytes(...) is not None`.
- A refusal of the options is a `ValueError`, the `TypeError` where an option is of a wrong type.
  A refusal for a number of octets is a `BytesConstraintError`, with the number counted in `count`.
- `parser.violation(octets)` judges the number of octets of `bytes`, `bytearray` or `memoryview`,
  and nothing of what they hold.
- The port has no read of octets as a text, and no read that answers why a text is refused without
  raising it, for the surface asks neither of Python.
- Where a text is refused after the decoder has run, the scan that finds why uses a regular
  expression over the range, which copies nothing, at about 10 ns a character.
