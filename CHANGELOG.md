# Changelog

What each version of `ltr8-bytes` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## 1.1.0 - YYYY-MM-DD

The parser becomes a format, which reads octets from a text and writes them, by the family's rules
of a format (ltr8-io/ltr8-io-standards#99). Against 1.0.0 it removes released names, and changes
five answers: the five lines of What it must change that name a write, a maximum, `min_length`, a
read of octets and a subclass's write.

What a caller of 1.0.0 loses:

- The functions `parse_bytes`, `try_parse_bytes`, `is_valid_bytes` and `bytes_text`.
- `BytesParser`, with its `parse`, `try_parse`, `is_valid`, `violation` and its accessors.

What it gains:

- `BytesFormat`: one immutable object that reads octets from a text and writes them, made by its
  constructor with the keywords `encoding`, `'base64'` where it is not given, `length`,
  `min_length`, `max_length`, `allow_missing_padding`, `read_refusal` and `write_refusal`.
  `BytesFormat.STANDARD` is base64 of no other option. Its reads are `read`, `read_str`, the
  text as given, and `read_value`, a value of the caller's made from the octets, each with a `try_`
  beside it and `is_valid`, each of a text and of a range of one by `pos` and `endpos`. Its writes
  are `write`, `write_value` and `write_str`, each answering a `str`, with
  `is_writable`, `is_writable_value` and `is_writable_str`, true exactly where the write
  would write.
- A read takes octets as well as a `str`: `bytes`, a `bytearray` or a `memoryview` of bytes, read
  in place, its index counting octets. An octet beyond ASCII is outside every alphabet, and the
  options count the characters UTF-8 decodes the octets to, each maximal subpart one. The suite's
  859 cases of `octets` are now run.
- `allow_missing_padding`, of base64 and base64url (ltr8-io/ltr8-bytes#55): a last quantum short of
  its padding is read, `TQ` and `TQ=` as `TQ==`. A format of base32 or base16 is not made with it
  set. The suite's 985 cases of it are run.
- `BytesFormat.ReadRefusal` and `BytesFormat.WriteRefusal`, the methods a refusal of the caller's
  has, which answer the exception a refused read or write raises, and never a value. A read's
  `syntax` and `length` are handed the very object the read was given and its range. A write's
  `syntax`, of `write_str` alone, is handed the caller's text, and its `length` no text and nothing
  of the octets. `DEFAULT_READ_REFUSAL` and `DEFAULT_WRITE_REFUSAL` are the library's own.
  The two protocols are shown, pickled and found as of `ltr8.bytes`, as
  `ltr8.bytes.BytesFormat.ReadRefusal`, and so is every other public class.
- The type `Octets`.

What it must change:

- Each removed call becomes a call on a format, and the README's table gives the one for each.
  `parser.violation(octets)` is `is_writable`, and the constraint of the refused
  `write`.
- A write is held to the format's bounds, as a read is, so `STANDARD` refuses to write more than
  16 MiB of octets, with a `BytesConstraintError`. `bytes_text` wrote any number.
- Where `length` is set and `max_length` is not, the maximum is 128 MiB, judged before the length
  (ltr8-io/ltr8-bytes#58). A text of more than 134,217,728 octets under a `length` alone is refused
  for `MAX_LENGTH` with that bound, and not for `LENGTH`. `max_length` still answers `None` where it
  was not given.
- `min_length` answers 0 where it was not given, and not `None`.
- A read of octets, a `TypeError` in 1.0.0, is read.
- A write of a subclass of `bytes` or `bytearray` writes the octets it holds, through the buffer of
  the built-in type. `bytes_text` called the subclass's `hex` for base16, and wrote what it
  answered.
- Installing it installs a runtime dependency, of the family, where 1.0.0 had none:
  `ltr8-unicode-units` 1.x. Its `code_point_length` counts the characters of octets beyond ASCII,
  as UTF-8 decodes them, each maximal subpart one, in place; `len()` counts their octets, and a
  decode would copy them to a `str` to be counted. The Java port depends on it for the same count.

`BytesParserError`, `BytesSyntaxError` and its `Reason`, `BytesConstraintError` and its
`Constraint`, `BytesEncoding` and `BYTES_ENCODINGS` are unchanged, and so is every other answer of
a read of a `str` and every message of a read.

## 1.0.0 - 2026-12-17

The first release. It reads and writes the base encodings of RFC 4648: base64, base64url, base32
and base16. The value is the standard library's `bytes`, and the text a `str`. It depends on
nothing outside the standard library.

- The functions: `parse_bytes` reads a text strictly, as RFC 4648 writes it, to `bytes`.
  `try_parse_bytes` answers `None` in place of a refusal, `is_valid_bytes` answers whether, and
  `bytes_text` writes octets as text. Every read takes `pos` and `endpos`, as `re` does.
- The parser: `BytesParser` holds a text to `length`, `min_length` and `max_length`, in octets
  counted from the text's code points before it is read. A text of more than 16 MiB of octets is
  refused unless a `max_length` or a `length` raises that, to 128 MiB at most.
- A refusal is a `BytesParserError`, a `ValueError`: a `BytesSyntaxError`, with a `reason` and an
  `index`, or a `BytesConstraintError`, with the `constraint`, the `count` of octets and the
  `bound` it was held to. A later version may add a kind, so a caller keeps a default arm. A
  refusal holds nothing of the text: its message states the reason, the index and a length or a
  count.
