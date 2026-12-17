# Changelog

What each version of `ltr8-bytes` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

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
