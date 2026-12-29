"""
The README's examples, run as they are written, and the figures it states of the limits. In an
example, an expression with a comment after it has the value whose ``repr`` the comment is.
"""

import ast
import re
from pathlib import Path
from typing import Any

import pytest

import ltr8.bytes as library
from ltr8.bytes import BytesFormat

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
# The prose as one line, which is wrapped.
PROSE = " ".join(README.split())
# A block within a list is indented, and so is its fence.
_BLOCK = re.compile(r"^( *)```python\n(.*?)^\1```$", re.MULTILINE | re.DOTALL)
_STATED = re.compile(r"  # (.*)$")


class _Stated(ast.NodeTransformer):
    """Passes each expression that has a comment to ``check``, with the comment."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self.count = 0

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        assert node.end_lineno is not None
        comment = _STATED.search(self._lines[node.end_lineno - 1])
        if comment is None:
            return node
        self.count += 1
        arguments = [node.value, ast.Constant(comment[1])]
        return ast.Expr(ast.Call(ast.Name("check", ast.Load()), arguments, []))


def test_the_examples_answer_as_written() -> None:
    def check(value: object, stated: str) -> None:
        assert repr(value) == stated

    # One after another, as a reader meets them, so a later one uses the names of an earlier.
    names: dict[str, Any] = {"check": check}
    blocks = _BLOCK.findall(README)
    assert len(blocks) == README.count("```python") == 8
    stated = 0
    for indent, block in blocks:
        source = "".join(line.removeprefix(indent) for line in block.splitlines(keepends=True))
        transformer = _Stated(source.splitlines())
        tree = ast.fix_missing_locations(transformer.visit(ast.parse(source)))
        exec(compile(tree, "README.md", "exec"), names)
        # A comment after anything but an expression would not be checked.
        assert transformer.count == len(re.findall(_STATED.pattern, source, re.MULTILINE))
        stated += transformer.count
    assert stated == 22
    # No example binds the name that is the language's.
    assert "bytes" not in {name for name in names if name != "__builtins__"}


def test_names_every_public_name() -> None:
    for name in library.__all__:
        assert f"`{name}" in README, name


def test_states_the_limits_and_the_conformance_counts() -> None:
    assert "16 MiB (16,777,216)" in PROSE
    assert "128 MiB (134,217,728)" in PROSE
    assert "6,790 cases of 18 files, written to version 3 of the case format" in PROSE
    assert "It runs all 6,790 and skips none" in PROSE
    assert "the 859 cases of `octets`, the 985 of `allow_missing_padding`" in PROSE
    assert "the 64 cases of a text that holds a lone surrogate" in PROSE
    assert "the 564 that write a value, 508 of them under options and 252 refused" in PROSE
    assert "the 940 that state a count among them" in PROSE
    # The figures are those the library holds.
    assert BytesFormat(max_length=134_217_728).max_length == 134_217_728
    assert "the text holds 16777218 octets, more than max_length 16777216" in PROSE
    assert "there are 16777217 octets to write, more than max_length 16777216" in PROSE
    with pytest.raises(
        ValueError, match=r"^there are 16777217 octets to write, more than"
    ) as caught:
        BytesFormat.STANDARD.write(bytes(16_777_217))
    assert str(caught.value) == "there are 16777217 octets to write, more than max_length 16777216"
    assert BytesFormat.STANDARD.read("TW$=", 0, 0) == b""
