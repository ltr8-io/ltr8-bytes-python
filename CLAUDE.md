# ltr8-bytes — RFC 4648 base encodings

A Python library, `ltr8.bytes`. It depends on nothing. Every module but `__init__.py` is private:

| File | What it holds |
|---|---|
| `_read.py` | The read: the range that `pos` and `endpos` give, the options and their judgement of the size, the order of what is judged, and the refusal of a text |
| `_forms.py` | Four of the five forms of RFC 4648 (section 7, base32hex, is not read), each with its quantum, its bits and its padding, and the scan that says why a text is none of them |
| `_codec.py` | The octets of a text, by the standard library's decoders, which judge a text that is read, and the text of octets |
| `_parser.py` | `parse_bytes`, `try_parse_bytes`, `is_valid_bytes`, `bytes_text`, and `BytesParser` |
| `_errors.py` | The refusals and the types of their values |

**The value is the standard library's `bytes`, and the text a `str`; the port defines no type for
either.** It reads the text itself, strictly, since the host's decoders read more than RFC 4648
does (`tests/test_host.py` runs each). The host judges a text that is
accepted: `binascii.a2b_base64(strict_mode=True)` for base64, with a guard for what 3.11 reads, and
`binascii.unhexlify` for base16, and no scan of this library sees such a text. Base64url and base32
are checked by this library first, and the decoders do the arithmetic. The differential tests hold
each decoder to the standard, on each Python (`tests/test_differential.py`). A text that is refused
is searched by this library's own scan for its reason and index, and `re` is its engine, with every
character written as an ASCII range: no `str.isalnum`, `\w` or `int(text, 16)` judges a text.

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
  port lacks. This port lacks `octets`, and 555 cases are skipped;
- `docs/releasing.md`, the rules every release keeps.

Three of the project's rules bear on every change here:

- **No port is the reference.** RFC 4648 is, and the hub's contract. What another port answers
  settles nothing.
- **A change starts from an issue at the hub**, which a commit and a pull request name as
  `Refs ltr8-io/ltr8-bytes#N` and never close. Issues are off in this repository, and third parties
  cannot open pull requests here (`CONTRIBUTING.md`).
- **The ports agree on `MAJOR.MINOR`, and the patch is this port's own.** A minor or major
  version is released in every port together, on the owner's word, and this port with nothing to
  change still releases the number. A patch is this port's alone: a fix to a defect against the
  suite, to the cost or to the build, or packaging Python alone needs. It changes no surface and
  no answer the suite asks for, and moves no other port's number. A prerelease is this port's own
  and claims no alignment.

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

CI runs the job on Python 3.11.0, the oldest `pyproject.toml` admits, on `ubuntu-24.04`, since
`actions/setup-python` has no 3.11 before 3.11.15 for `ubuntu-26.04`, and on the newest released
line, 3.15, on `ubuntu-26.04`. The job is named `Python 3.11`, as `main`'s protection asks. CPython
3.11.0 to 3.11.4 has a fault in `re` that a pattern may meet. The tests make texts of 16 MiB and of
128 MiB and one octet more. No test alone needs more than 0.6 GB, measured, so about 1 GB is enough.
A run of every test together peaked at 3.3 GB on macOS, whose allocator keeps freed blocks.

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
classifier `Private :: Do Not Upload` has PyPI refuse the package.

1. Before the first tag, the owner makes the environment `pypi` in this repository, with themselves
   as required reviewer and the tags `v*` alone admitted, and a pending trusted publisher on PyPI:
   owner `ltr8-io`, repository `ltr8-bytes-python`, workflow `release.yml`, environment `pypi`.
   Without the environment the workflow would wait for nobody.
2. A pull request sets `version`, in PEP 440's spelling, gives the changelog's section its version
   and day, and, the first time, removes the classifier `Private :: Do Not Upload` and gives the
   README its install line in place of its line that nothing is released. Once CI is green for its
   merge commit on `main`, matched by SHA, that commit is tagged `v<version>`, on the owner's word.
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

- **Every case of the suite is asked, and passes**: 3,927 at the pin, of which 3,372 are run and
  555, the cases of `octets`, are skipped (the port lacks that capability), with the count of each
  file asserted (`test_conformance_suite.py::test_answers_every_case` and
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
  character at a time, in quanta, with a register of bits, and a count of the code points by hand.
  Over every short text of a small alphabet, with and without options, over random octets, their
  text and the text damaged, and over random texts of every character (`test_differential.py`).
- **The options are judged first, from the size of the text and before any character**, then the
  length of the text in code points, then the characters
  (`test_options.py::test_the_options_are_judged_before_the_length_and_before_any_character`). The
  number counted is the octets the text's code points stand for, a lone surrogate one, less the `=`
  that end it (`test_options.py::test_the_count_is_the_code_points_less_the_padding`).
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
- **A refused text costs up to some 20 times what reading it does, and the size of a text costs
  nothing.** A text
  over the limit is looked at in its last six characters alone
  (`test_limits.py::test_an_ascii_text_over_the_limit_is_refused_without_a_scan_of_it`,
  `::test_a_huge_ascii_text_is_refused_for_its_size_without_a_copy_or_a_scan`), a text beyond ASCII
  is sized by its code points, which is its length, and none of it is read or encoded for that
  (`::test_a_text_beyond_ascii_is_sized_in_code_points_and_none_of_it_is_read_or_encoded`,
  `::test_a_huge_text_beyond_ascii_costs_no_memory_and_is_counted_in_code_points`), and a text
  refused for a character holds the octets the decoder had made when it refused, up to 1.0 times
  the octets for base64 and base16, 1.13 for base64url and 1.19 for base32
  (`::test_a_refused_text_of_the_largest_size_holds_no_more_than_the_octets_it_would_have_held`),
  and is searched once for the character
  (`::test_a_text_that_is_refused_is_searched_once_for_what_is_wrong_with_it`). A part with a
  character beyond ASCII is not copied to be asked whether it is ASCII
  (`::test_a_part_beyond_ascii_that_is_refused_is_not_copied_to_be_asked_if_it_is_ascii`).
- **A read holds a small multiple of its octets, measured, and never a copy of the text**: at
  16 MiB of octets, by `tracemalloc`, base64 and base16 hold 1.00 times the octets, base64url 2.02,
  and base32 2.08, for zero octets as for any other. A
  part of a larger text is copied once and what stands around it not at all, which adds the text to
  the figures: 2.33, 3.35, 3.68 and 3.00 times
  (`test_limits.py::test_a_read_holds_a_small_multiple_of_its_octets_and_no_copy_of_the_text`,
  `::test_a_part_of_a_document_is_copied_once_and_what_stands_around_it_not_at_all`). The bounds are
  these figures and a little over, so that a copy of the text, which is 1.33 times the octets or
  more, is seen.
  A read of zeros leaves nothing held by the integers that a program keeps: base32 puts a digit
  before a block, so that the number is never small, and a Python that reuses freed small integers
  keeps no block of memory for one
  (`test_limits.py::test_reads_of_zeros_leave_no_memory_held_by_the_integers_a_program_keeps`).
- **A character is one of ASCII's, in every place of every code point there is**
  (`test_reads.py::test_a_character_of_the_alphabet_is_one_of_ascii_in_every_script`). `\w`,
  `str.isalnum` and `int(c, 16)` take the letters and digits of every script, and the suite would
  not show it.
- **The reasons and indexes are the contract's**, an index in code points, with a character beyond
  U+FFFF before it (`test_reads.py::test_refuses_for_the_reason_and_the_index_the_contract_gives`).
  A refusal for `LENGTH` has no index.
- **The host judges an accepted text of base64 and base16, and is trusted with arithmetic in
  base64url and base32.** Python 3.11's strict base64 reads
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
  around a part changes no answer, and the rest of a text is not copied, whether the part stands at
  the start of the document, in its middle or at its end
  (`test_ranges.py::test_copies_nothing_of_the_rest`).
- **The blocks of a read are no edge of an answer.** A `=` at and about the edge of a block, in
  base64url and base32, and a run of `=` longer than one block that the scan for its start looks
  through, are refused where they stand, and a run is held to the start of the part
  (`test_blocks.py`).
- **A `str` subclass is read as the `str` it is.** Its `__getitem__`, `__len__`, `isascii` and
  `__repr__` are not run, and a message shows the character of the text
  (`test_blocks.py::test_a_str_subclass_is_read_as_the_str_it_is_and_shows_nothing_of_its_own`).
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
- **A refusal holds nothing of the text, and is safe to log.** A message is exactly the one stated:
  the reason, the index and a length or a count, with no character of the text, quoted or named,
  and no value of any length given as an option
  (`test_refusals.py::test_the_message_of_a_character_states_the_index_and_holds_nothing_of_the_text`,
  `::test_a_refusal_holds_nothing_of_the_text_on_every_path`, which holds every reason, every
  constraint, every encoding, whole and ranged, to no run of three characters in a message, an
  argument, a field, a cause, a context or a note,
  `::test_the_messages_of_each_other_kind_of_refusal_are_these`,
  `::test_the_message_of_a_constraint_is_as_stated_and_quotes_no_text`, and the messages of
  `test_options.py::test_options_that_admit_nothing_make_no_parser`). No attribute of a refusal
  holds the text, though its traceback does, as any exception's does
  (`::test_holds_the_text_by_its_traceback_alone`). A refusal pickles and copies whole, with what a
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
  octets: it lacks the capability `octets`, 555 cases are skipped, and the 64 of a lone surrogate
  are run.
- An index, `pos` and `endpos` count code points, and so does the size of a text, `endpos - pos`,
  which is the host's own answer for a `str` and which ltr8-unicode-units' surface leaves to the
  host. A lone surrogate counts one, and two in a row count two. This port calls no function of
  ltr8-unicode-units and so does not depend on it. Whether a range is ASCII is asked by a search in
  place, never by a copy.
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
  expression over the range, which copies nothing, at about 5 ns a character.
