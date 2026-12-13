"""The typed-number rule of cardkit: a number with a unit in prose must come from a template, not from the author's hand.

A result such as "59.2 ms" typed into a card goes stale silently when the simulation behind it is rerun. `typed_numbers()`
walks the text fields of a manifest (cards and the top-level summary, context, conclusions, decisions and proposed
changes), removes every `{...}` template, and reports each remaining number followed by a unit unless it is declared:

  * its exact text is listed in `literal:` (per card, or at the top of the manifest for the whole file): true constants such
    as a part value ("470 nF") or a requirement ("24.4 dBm");
  * it is listed in the top-level `names:` list: a rail or net designator written with a unit ("12 V" for the 12 V rail). A name
    is a label, not a result, so it is also left out of the shadow-result warning below;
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
    top_lit = list(map(str, raw.get("literal") or [])) + list(map(str, raw.get("names") or []))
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


def _top_texts(raw: dict, extra_texts) -> Iterator[tuple[str, Any]]:
    for key in ("title", "subtitle", "summary"):
        yield key, raw.get(key)
    ctx = raw.get("context") or {}
    for key in ("in_scope", "out_of_scope", "system_caption"):
        yield f"context.{key}", ctx.get(key)
    for i, c in enumerate(ctx.get("conditions") or []):
        yield f"context.conditions[{i}]", c
    for i, c in enumerate(raw.get("conclusions") or []):
        yield f"conclusions[{i}]", c
    for key in ("decisions", "proposed_changes"):
        for i, d in enumerate(raw.get(key) or []):
            if isinstance(d, dict) and not set(d) <= {"findings", "see"}:
                for f, v in d.items():
                    if f not in ("findings", "finding"):
                        yield f"{key}[{i}].{f}", v
    for where, text, _lit in extra_texts:
        yield where, text


def literal_warnings(raw: dict, rows: dict, extra_texts: list = (), unit_of=None) -> list[str]:
    """Warnings about `literal:` entries that hide something.

    A literal is exempt from the typed-number rule everywhere in its scope, so it must be a true constant:
      * it is a bare number and unit (not a phrase such as "12 V jack") equal to the typical or worst value of a coverage row: a result copied by hand, which would go stale
        when the model is rerun (it should be a `{row: ...}` template);
      * a top-level entry used on one card only (it belongs in that card's `literal:`), or on none (unused, delete it).
    `rows` is {id: row}; `unit_of(row)` gives a row's unit (default: the row's `unit` spec)."""
    unit_of = unit_of or (lambda r: str(r.spec.get("unit", "")))
    out: list[str] = []
    lits = [(where, str(x)) for where, src in (("top-level literal", raw.get("literal") or []),) for x in src]
    for c in raw.get("cards") or []:
        lits += [(f"card:{c.get('id')} literal", str(x)) for x in c.get("literal") or []]
    for where, lit in lits:
        m = TYPED.fullmatch(lit.strip().strip("()").strip())     # only a bare number+unit can pass for a result
        if not m:
            continue
        num = re.sub(r"\s", "", m.group("num")).replace(",", ".").replace("−", "-")
        if re.search(r"[0-9][\-–—]|to", num):
            continue
        try:
            val = float(num)
        except ValueError:
            continue
        for rid, r in rows.items():
            u = unit_of(r)
            if u != m.group("unit"):
                continue
            for field in ("typ", "worst"):
                n = getattr(r, field, None)
                if n is None:
                    continue
                try:
                    same = abs(float(str(n.text).replace("−", "-")) - val) < 1e-12
                except ValueError:
                    same = False
                if same:
                    out.append(f"{where} '{lit}' equals the {'typical' if field == 'typ' else 'worst'} value of coverage row "
                               f"'{rid}': a result typed by hand goes stale; use {{row: {rid}.{field}}} (or an {{expr:}})")
    top = [str(x) for x in raw.get("literal") or []]
    if top:
        top_text = [t for _w, t in _top_texts(raw, extra_texts) if isinstance(t, str)]
        for lit in top:
            on_cards = [c.get("id") for c in raw.get("cards") or []
                        if any(isinstance(t, str) and lit in t for _f, t in _texts(c))]
            at_top = any(lit in t for t in top_text)
            if not on_cards and not at_top:
                out.append(f"top-level literal '{lit}' is not used in any text: delete it")
            elif len(on_cards) == 1 and not at_top:
                out.append(f"top-level literal '{lit}' is used on one card only ('{on_cards[0]}'): move it to that card's `literal:`")
    return out
