"""Lexer and recursive-descent parser for the QuantCard expression language.

Grammar (functional syntax only; it is exactly the canonical form QuantCard uses for
alpha identity, so every expression has one unambiguous meaning)::

    expression := operand EOF
    operand    := number | "-" number | IDENT [ "(" [ arg { "," arg } [","] ] ")" | ":" IDENT ]
    arg        := IDENT "=" operand | operand
    number     := DIGITS ["." DIGITS] [("e"|"E") ["+"|"-"] DIGITS] | "." DIGITS [...]

* ``name(...)`` is an operator call, ``name`` / ``name:agg`` a datafield, numbers are
  scalar constants. Named arguments (``window=20``) are operator parameters.
* No infix arithmetic, no attribute access, no strings: nothing is ever evaluated by
  Python. The parser only builds :mod:`studio.expression.ast` nodes.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .ast import Call, Expr, FieldRef, Kwarg, Number

#: Hard nesting guard so pathological input cannot exhaust the recursion stack.
#: The user-facing depth limit is enforced (with a nicer message) by the validator.
MAX_NESTING = 64

_TOKEN_RE = re.compile(
    r"""
    (?P<ws>\s+)
  | (?P<number>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<punct>[(),:=\-])
    """,
    re.VERBOSE,
)


class ExpressionSyntaxError(ValueError):
    def __init__(self, code: str, message: str, span: tuple[int, int]):
        super().__init__(message)
        self.code = code
        self.message = message
        self.span = span


@dataclass(slots=True)
class Token:
    kind: str  # number | ident | ( ) , : = - | eof
    text: str
    start: int
    end: int


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    pos = 0
    n = len(source)
    while pos < n:
        ch = source[pos]
        if ord(ch) > 127:
            raise ExpressionSyntaxError(
                "invalid_character", f"non-ASCII character {ch!r} is not allowed", (pos, pos + 1)
            )
        m = _TOKEN_RE.match(source, pos)
        if not m:
            hint = ""
            if ch in "+*/":
                hint = " (use add, sub, mul or div; infix arithmetic is not supported)"
            elif ch in "[]{}\"'":
                hint = " (only operator calls, datafields and numbers are allowed)"
            raise ExpressionSyntaxError("invalid_character", f"unexpected character {ch!r}{hint}", (pos, pos + 1))
        kind = m.lastgroup
        text = m.group()
        if kind == "number":
            # Reject "20abc" style junk glued to a number.
            end = m.end()
            if end < n and (source[end].isalpha() or source[end] == "_"):
                j = end
                while j < n and (source[j].isalnum() or source[j] == "_"):
                    j += 1
                raise ExpressionSyntaxError("invalid_number", f"invalid number {source[pos:j]!r}", (pos, j))
        if kind != "ws":
            tokens.append(Token(text if kind == "punct" else kind, text, pos, m.end()))
        pos = m.end()
    tokens.append(Token("eof", "", n, n))
    return tokens


class _Parser:
    def __init__(self, source: str):
        self.source = source
        self.tokens = tokenize(source)
        self.i = 0

    # -- helpers -------------------------------------------------------
    @property
    def tok(self) -> Token:
        return self.tokens[self.i]

    def peek(self, k: int = 1) -> Token:
        return self.tokens[min(self.i + k, len(self.tokens) - 1)]

    def advance(self) -> Token:
        t = self.tokens[self.i]
        self.i += 1
        return t

    def describe(self, t: Token) -> str:
        return "end of expression" if t.kind == "eof" else repr(t.text)

    def fail(self, code: str, message: str, t: Token | None = None) -> ExpressionSyntaxError:
        t = t or self.tok
        span = (t.start, max(t.end, t.start + 1)) if t.kind != "eof" else (max(0, t.start - 1), t.start) if t.start else (0, 0)
        return ExpressionSyntaxError(code, message, span)

    # -- grammar -------------------------------------------------------
    def parse(self) -> Expr:
        if self.tok.kind == "eof":
            raise ExpressionSyntaxError("empty_expression", "expression is empty", (0, 0))
        node = self.operand(0)
        if self.tok.kind != "eof":
            t = self.tok
            if t.kind == ")":
                raise self.fail("unbalanced_parenthesis", "unmatched ')'")
            raise self.fail(
                "unexpected_token",
                f"unexpected {self.describe(t)} after a complete expression; combine expressions with an operator such as add(a, b)",
            )
        return node

    def operand(self, nesting: int) -> Expr:
        if nesting > MAX_NESTING:
            raise self.fail("too_deep", f"expression is nested more than {MAX_NESTING} levels")
        t = self.tok
        if t.kind == "-":
            self.advance()
            num = self.tok
            if num.kind != "number":
                raise self.fail(
                    "unexpected_token",
                    "'-' is only allowed directly before a number; use neg(x) to negate an expression",
                    t,
                )
            self.advance()
            return self._number(num, negative=True, start=t.start)
        if t.kind == "number":
            self.advance()
            return self._number(t)
        if t.kind == "ident":
            self.advance()
            if self.tok.kind == "(":
                return self.call(t, nesting)
            if self.tok.kind == ":":
                colon = self.advance()
                agg = self.tok
                if agg.kind != "ident":
                    raise self.fail("expected_aggregation", "expected an aggregation name after ':' (e.g. close:last)", agg if agg.kind != "eof" else colon)
                self.advance()
                return FieldRef(t.text, agg.text, (t.start, agg.end), (t.start, t.end), (agg.start, agg.end))
            return FieldRef(t.text, None, (t.start, t.end), (t.start, t.end))
        if t.kind == "(":
            raise self.fail("unexpected_token", "unexpected '('; parentheses are only used for operator calls like rank(x)")
        if t.kind == "eof":
            raise self.fail("unexpected_end", "expression ended unexpectedly; an operand is missing")
        raise self.fail("unexpected_token", f"unexpected {self.describe(t)}; expected a datafield, operator call or number")

    def _number(self, t: Token, *, negative: bool = False, start: int | None = None) -> Number:
        value = float(t.text)
        if not math.isfinite(value):
            raise ExpressionSyntaxError("invalid_number", f"number {t.text!r} is out of range", (start if start is not None else t.start, t.end))
        is_int = re.fullmatch(r"\d+", t.text) is not None
        text = f"-{t.text}" if negative else t.text
        return Number(-value if negative else value, is_int, text, (start if start is not None else t.start, t.end))

    def call(self, name: Token, nesting: int) -> Call:
        open_paren = self.advance()  # "("
        args: list[Expr] = []
        kwargs: list[Kwarg] = []
        misplaced = []
        if self.tok.kind == ")":
            close = self.advance()
            return Call(name.text, args, kwargs, (name.start, close.end), (name.start, name.end))
        while True:
            if self.tok.kind == "ident" and self.peek().kind == "=":
                key = self.advance()
                self.advance()  # "="
                if self.tok.kind in (",", ")", "eof"):
                    raise self.fail("expected_value", f"expected a value for parameter '{key.text}'")
                value = self.operand(nesting + 1)
                end = value.span[1]
                kwargs.append(Kwarg(key.text, value, (key.start, end), (key.start, key.end)))
            else:
                if self.tok.kind == "=":
                    raise self.fail("unexpected_token", "unexpected '='; parameter names must be identifiers, e.g. window=20")
                arg = self.operand(nesting + 1)
                if kwargs:
                    misplaced.append(arg.span)
                args.append(arg)
            if self.tok.kind == ",":
                self.advance()
                if self.tok.kind == ")":  # trailing comma
                    break
                continue
            if self.tok.kind == ")":
                break
            if self.tok.kind == "eof":
                raise ExpressionSyntaxError(
                    "unbalanced_parenthesis",
                    f"missing ')' to close {name.text}(",
                    (open_paren.start, open_paren.end),
                )
            raise self.fail("unexpected_token", f"unexpected {self.describe(self.tok)}; expected ',' or ')'")
        close = self.advance()
        return Call(name.text, args, kwargs, (name.start, close.end), (name.start, name.end), misplaced)


def parse(source: str) -> Expr:
    """Parse ``source`` into an AST. Raises :class:`ExpressionSyntaxError`."""
    return _Parser(source).parse()
