"""The tests of ltr8-bytes."""

from ltr8.bytes import BYTES_ENCODINGS, BytesFormat

# A lone surrogate is made, and never written in a source file.
LONE = chr(0xD800)

# The format of no option of each encoding, which most tests read with.
STANDARD = BytesFormat.STANDARD
# By a plain ``str``, so that a test may index it by a name it holds as one.
FORMATS: dict[str, BytesFormat] = {
    encoding: BytesFormat(encoding=encoding) for encoding in BYTES_ENCODINGS
}
