"""The typed-number rule of cardkit: a number with a unit in prose must come from a template, not from the author's hand.

A result such as "59.2 ms" typed into a card goes stale silently when the simulation behind it is rerun. `typed_numbers()`
walks the text fields of a manifest (cards and the top-level summary, context, conclusions, decisions and proposed
changes), removes every `{...}` template, and reports each remaining number followed by a unit unless it is declared:

  * its exact text is listed in `literal:` (per card, or at the top of the manifest for the whole file): true constants such
    as a part value ("470 nF"), a requirement ("24.4 dBm") or a rail name ("12 V");
  * it is in an `inputs:` entry with a `sheet:` reference (a datasheet figure is tied to its source);
  * it is in a command, path, netlist, file or table-file field (not scanned at all).

Refdes (U23), finding ids (P4), rail names written as 1V8 or 3V3A and ids never match: the number must stand alone and be
followed by the unit as a word.
"""
from __future__ import annotations

import re
from typing import Any, Iterator

UNITS = ("GHz", "MHz", "kHz", "Hz", "dBm", "dBc", "dBi", "dBFS", "dBV", "dB", "kV", "mV", "µV", "uV", "nV", "V",
         "mA", "µA", "uA", "nA", "A", "mW", "µW", "uW", "kW", "W", "ms", "µs", "us", "ns", "ps", "s",
         "mΩ", "kΩ", "MΩ", "Ω", "ohm", "mohm", "kohm", "°C", "°", "deg", "µH", "uH", "nH", "mH", "H",
         "µF", "uF", "nF", "pF", "mF", "F", "ppm", "%", "K", "mm", "mil", "cm", "m")
_UNIT_RE = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_NUM = r"[+\-−]?\d+(?:[.,]\d+)?"
# a number or a range (2.4–13.0, 4.7-10, 11.4 to 12.6) closed by a unit; not part of a word (U23, 1V8) or a larger number
TYPED = re.compile(
    rf"(?<![\w.])(?P<num>{_NUM}(?:\s?(?:–|—|-|to)\s?{_NUM})?)\s?(?P<unit>{_UNIT_RE})(?![\w]|\.\d)"
)
_SINGLE = {"V", "A", "W", "F", "H", "K", "s", "m"}
_TEMPLATE = re.compile(r"\{(?:data|row|fact|expr):[^}]*\}")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def scan(text: Any, literal: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Typed number+unit strings of `text` that are neither template output nor in `literal`."""
    if not isinstance(text, str) or not text:
        return []
    s = _TEMPLATE.sub(" ", text)
    for lit in sorted(map(str, literal), key=len, reverse=True):
        s = s.replace(lit, " ")
    hits = []
    for m in TYPED.finditer(s):
        last = re.split(r"\s?(?:–|—|-|to)\s?", m.group("num"))[-1]
        attached = m.group(0)[len(m.group("num")):len(m.group(0)) - len(m.group("unit"))] == ""
        # "5V", "12V": a small whole number glued to a one-letter unit is a rail name, not a result
        if attached and m.group("unit") in _SINGLE and re.fullmatch(r"\d{1,2}", last):
            continue
        hits.append(_norm(m.group(0)))
    return hits


def _texts(card: dict) -> Iterator[tuple[str, Any]]:
    """The prose fields of a card that the rule covers (not commands, tool launchers, netlists, files)."""
    for k in ("short", "title", "question", "visual_note", "model", "moved", "dd_verdict", "changes", "no_follow"):
        yield k, card.get(k)
    for k in ("visual", "visual2"):
        v = card.get(k) or {}
        if isinstance(v, dict):
            yield f"{k}.title", v.get("title")
            for i, e in enumerate(v.get("equations") or []):
                yield f"{k}.equations[{i}]", e
            for i, e in enumerate(v.get("notes") or []):
                yield f"{k}.notes[{i}]", e
    for i, inp in enumerate(card.get("inputs") or []):
        if isinstance(inp, dict):
            if not inp.get("sheet"):           # a datasheet figure is tied to its source by the sheet reference
                yield f"inputs[{i}]", inp.get("text")
        else:
            yield f"inputs[{i}]", inp
    for i, cn in enumerate(card.get("corners") or []):
        yield f"corners[{i}]", cn
    res = card.get("result") or {}
    yield "result.note", res.get("note")
    yield from _chart_texts(res.get("chart"), "result.chart")
    for key in ("corner_table",):
        yield from _table_texts(card.get(key), key)
    yield from _table_texts(res.get("table"), "result.table")


_CHART_TEXT_KEYS = {"title", "label", "xlabel", "ylabel", "category_label", "note", "text", "template", "gain_title", "phase_title",
                    "others_label", "source"}


def _chart_texts(node: Any, where: str) -> Iterator[tuple[str, Any]]:
    """The label texts of a `result.chart` spec (titles, axis and series labels, mark labels), at any depth."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in _CHART_TEXT_KEYS and isinstance(v, str):
                yield f"{where}.{k}", v
            else:
                yield from _chart_texts(v, f"{where}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            if isinstance(v, str) and where.endswith(("categories", "labels", "step_labels")):
                yield f"{where}[{i}]", v
            else:
                yield from _chart_texts(v, f"{where}[{i}]")


def _table_texts(tbl: Any, where: str) -> Iterator[tuple[str, Any]]:
    if not isinstance(tbl, dict) or tbl.get("csv"):
        return
    yield f"{where}.title", tbl.get("title")
    yield f"{where}.note", tbl.get("note")
    for r, row in enumerate(tbl.get("rows") or []):
        for c, cell in enumerate(row):
            yield f"{where}[{r}][{c}]", cell


def typed_numbers(raw: dict, extra_texts: list[tuple[str, Any, list[str]]] = ()) -> list[dict]:
    """Typed-number warnings of a manifest `raw`. `extra_texts` is [(where, text, literal)] for text held outside the
    manifest that is rendered into it (the decision and proposed-change text of the findings register)."""
    top_lit = list(map(str, raw.get("literal") or []))
    out: list[dict] = []

    def add(where: str, text: Any, lit: list[str]) -> None:
        for hit in scan(text, lit):
            out.append(dict(where=where, text=hit))

    for key in ("title", "subtitle", "summary"):
        add(key, raw.get(key), top_lit)
    ctx = raw.get("context") or {}
    for key in ("in_scope", "out_of_scope", "system_caption"):
        add(f"context.{key}", ctx.get(key), top_lit)
    for i, c in enumerate(ctx.get("conditions") or []):
        add(f"context.conditions[{i}]", c, top_lit)
    for i, c in enumerate(raw.get("conclusions") or []):
        add(f"conclusions[{i}]", c, top_lit)
    for key in ("decisions", "proposed_changes"):
        for i, d in enumerate(raw.get(key) or []):
            if isinstance(d, dict) and not set(d) <= {"findings", "see"}:       # an inline entry
                for f, v in d.items():
                    if f not in ("findings", "finding"):
                        add(f"{key}[{i}].{f}", v, top_lit)
    for c in raw.get("cards") or []:
        lit = top_lit + list(map(str, c.get("literal") or []))
        for f, v in _texts(c):
            add(f"card:{c.get('id')}.{f}", v, lit)
    for where, text, lit in extra_texts:
        add(where, text, top_lit + list(lit))
    return out
