# Changelog

What each version of `ltr8-bytes` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

- Changed: the base of every refusal is `BytesParserError`, a `ValueError`, named after the parser
  that raises it, and no longer `BytesError`. It is a `BytesSyntaxError` or a
  `BytesConstraintError`, and no other; a later version may add a kind, so a caller keeps a default
  arm. The conformance suite is pinned to hub commit `1cd85b7`
  ([ltr8-io/ltr8-bytes#44](https://github.com/ltr8-io/ltr8-bytes/issues/44)).
- Added: a `BytesConstraintError` carries `bound`, the figure the number of octets was held to: the
  `min_length`, the `max_length` or the `length`, and the default maximum where none is set. It is
  the bound and nothing of the text. `count` stays.
- Added: the library. `parse_bytes` reads a text of base64, base64url, base32 or base16 strictly,
  as RFC 4648 writes them, to `bytes`, and refuses any other text with a `BytesSyntaxError` that
  gives its reason and its index. `try_parse_bytes` and `is_valid_bytes` answer without an
  exception, and `bytes_text` writes octets as text. `BytesParser` holds `length`, `min_length` and
  `max_length`, in octets, and refuses a text for them with a `BytesConstraintError` that names the
  option. A text of more than 16 MiB of octets is refused unless a `max_length` or a `length`
  raises that, to 128 MiB at most ([ltr8-io/ltr8-bytes#22](https://github.com/ltr8-io/ltr8-bytes/issues/22)).
- Changed: the options `length`, `min_length` and `max_length` count the octets that the text's
  code points stand for, one for each code point, a lone surrogate among them, where they counted
  the octets of its UTF-8. The defaults, 16 MiB and 128 MiB at most, do not change, and no accepted
  text does, since an accepted text is ASCII. A text beyond ASCII is sized at once, and is no longer
  counted in blocks. The conformance suite is pinned at ltr8-io/ltr8-bytes `481fae9`
  ([ltr8-io/ltr8-bytes#32](https://github.com/ltr8-io/ltr8-bytes/issues/32)).
- Removed: the character in the message of a `BytesSyntaxError` for `'CHARACTER'`. A refusal holds
  nothing of the text: its message states the reason, the index and a length or a count
  ([ltr8-io/ltr8-bytes#34](https://github.com/ltr8-io/ltr8-bytes/issues/34)).
