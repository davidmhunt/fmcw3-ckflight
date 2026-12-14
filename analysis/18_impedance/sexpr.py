"""Minimal KiCad s-expression reader (strings, atoms, nested lists), no dependencies."""
from __future__ import annotations

import re

_TOK = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


def parse(text: str) -> list:
    """Return the top-level list. Quoted strings stay str; bare atoms stay str too, numbers are
    left to the caller (`float(x)`), because KiCad uses bare words and numbers alike."""
    stack: list[list] = [[]]
    pos = 0
    n = len(text)
    match = _TOK.match
    while pos < n:
        m = match(text, pos)
        if not m:
            break
        pos = m.end()
        o, c, s, a = m.groups()
        if o:
            new: list = []
            stack[-1].append(new)
            stack.append(new)
        elif c:
            stack.pop()
        elif s is not None:
            stack[-1].append(s)
        else:
            stack[-1].append(a)
    return stack[0][0]


def find(node: list, key: str) -> list | None:
    for c in node:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def findall(node: list, key: str) -> list[list]:
    return [c for c in node if isinstance(c, list) and c and c[0] == key]
