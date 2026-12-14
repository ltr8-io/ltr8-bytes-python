# Changelog

What each version of `ltr8-bytes` changed. The versions are the project's, the same in every port.

## Unreleased

- Added: the library. `parse_bytes` reads a text of base64, base64url, base32 or base16 strictly,
  as RFC 4648 writes them, to `bytes`, and refuses any other text with a `BytesSyntaxError` that
  gives its reason and its index. `try_parse_bytes` and `is_valid_bytes` answer without an
  exception, and `bytes_text` writes octets as text. `BytesParser` holds `length`, `min_length` and
  `max_length`, in octets, and refuses a text for them with a `BytesConstraintError` that names the
  option. A text of more than 16 MiB of octets is refused unless a `max_length` or a `length`
  raises that, to 128 MiB at most ([ltr8-io/ltr8-bytes#22](https://github.com/ltr8-io/ltr8-bytes/issues/22)).
