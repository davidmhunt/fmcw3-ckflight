"""The typed-number rule of cardkit: a number with a unit in prose must come from a template, not from the author's hand.

A result such as "59.2 ms" typed into a card goes stale silently when the simulation behind it is rerun. `typed_numbers()`
walks every string of a manifest (cards, charts, tables, formula visuals, labels, groups, the top-level summary, context,
conclusions, decisions and proposed changes) except the non-prose keys (`NON_PROSE`: ids, files, commands, refs, patterns),
removes every `{...}` template, and reports each remaining number followed by a unit unless it is declared:

  * its exact text is listed in `literal:` (per card, or at the top of the manifest for the whole file): true constants such
    as a part value ("470 nF") or a requirement ("24.4 dBm");
  * it is listed in the top-level `names:` list: a rail or net designator written with a unit ("12 V" for the 12 V rail). A name
    is a label, not a result, so it is also left out of the shadow-result warning below;
  * it is in an `inputs:` entry with a `sheet:` reference (a datasheet figure is tied to its source);
  * it is in a command, path, netlist, file or table-file field (not scanned at all).

Refdes (U23), finding ids (P4), rail names written as 1V8 or 3V3A and ids never match: the number must stand alone and be
followed by the unit (glued or after a space). A glued form ("24V", "5V") is a typed number like any other and is exempt only
when listed in `names:`. Also recognised: LaTeX units (`23.6\\,\\mathrm{dBm}`, `3.3\\text{ V}`), a number in parentheses
("(3.3) V"), scientific notation ("1.2e3 Hz") and compound units (V/µs, nV/√Hz, dBm/Hz, °C/W, ppm/°C ...).
"""
from __future__ import annotations

import re
from typing import Any, Iterator

UNITS = ("GHz", "MHz", "kHz", "Hz", "dBm/Hz", "dBc/Hz", "dBFS/Hz", "dBm", "dBc", "dBi", "dBFS", "dBV", "dB/dec", "dB/oct", "dB",
         "kV", "mV", "µV", "uV", "nV", "Vpp", "Vrms", "Vp-p", "V", "mA", "µA", "uA", "nA", "A", "mW", "µW", "uW", "kW", "W",
         "ms", "µs", "us", "ns", "ps", "fs", "s", "mΩ", "kΩ", "MΩ", "Ω", "ohm", "mohm", "kohm", "°C", "°", "deg",
         "µH", "uH", "nH", "mH", "H", "µF", "uF", "nF", "pF", "mF", "fF", "F", "ppm", "%", "K", "mm", "µm", "um", "nm", "mil",
         "cm", "m", "MSPS", "kSPS", "GSPS", "SPS", "LSB", "bits", "bit",
         "nV/√Hz", "µV/√Hz", "uV/√Hz", "pA/√Hz", "nA/√Hz", "V/√Hz", "V/µs", "V/us", "V/ns", "mV/µs", "A/µs", "A/us", "mA/V", "mV/V",
         "mV/A", "V/V", "V/A", "A/V", "dB/V", "°C/W", "K/W", "W/K", "W/°C", "ppm/°C", "ppm/K", "mV/°C", "µV/°C", "nA/°C", "dBc/°C")
_UNIT_RE = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_NUM = r"[+\-−]?\d+(?:[.,]\d+)?(?:[eE][+\-−]?\d+)?"
# a number or a range (2.4–13.0, 4.7-10, 11.4 to 12.6) closed by a unit, or a number in parentheses "(3.3) V"; not part of a word
# (U23, 1V8) or a larger number
TYPED = re.compile(
    rf"(?<![\w.])(?P<paren>\(\s*)?(?P<num>{_NUM}(?:\s?(?:–|—|-|to)\s?{_NUM})?)(?(paren)\s*\))\s?(?P<unit>{_UNIT_RE})(?![\w]|\.\d)"
)
_TEMPLATE = re.compile(r"\{(?:data|row|fact|expr):[^}]*\}")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def literal_pattern(lit: str) -> re.Pattern:
    """A pattern matching the declared text `lit` only as a whole token: not inside a longer number or word ("6 dB" is not in
    "23.6 dBm" or "0.6 dB", "24 V" not in "1.24 V", "5 %" not in "15 %", "50 ms" not in "150 ms"), not behind a sign that is
    attached to a digit (the "6 dB" of "-6 dB" is another number; the "10 nF" of "4.7-10 nF" is a range end and still counts),
    and not followed by a word character or a decimal part."""
    lit = _norm(str(lit))
    body = r"\s+".join(re.escape(w) for w in lit.split(" "))
    return re.compile(r"(?<![\w.,])(?<!(?<!\d)[+\-−])" + body + r"(?!\w|\.\d)")


def strip_literals(text: str, literal) -> str:
    """`text` with every declared literal (token-boundary match only) replaced by a space."""
    for lit in sorted(map(str, literal), key=len, reverse=True):
        if lit.strip():
            text = literal_pattern(lit).sub(" ", text)
    return text


_LATEX_WRAP = re.compile(r"\\(?:mathrm|text|textrm|mathit|mathsf|operatorname|unit)\s*\{([^{}]*)\}")
_LATEX_SPACE = re.compile(r"\\[,;:! ]|\\quad|\\qquad|~")


def latex_plain(text: str) -> str:
    """The text of a LaTeX math string as it reads: `23.6\\,\\mathrm{dBm}` -> `23.6 dBm`, `3.3\\text{ V}` -> `3.3  V`,
    `\\mu\\mathrm{s}` -> `µs`, `^\\circ\\mathrm{C}` -> `°C`."""
    if "\\" not in text and "~" not in text and "$" not in text:
        return text
    t = _LATEX_SPACE.sub(" ", text)
    for _ in range(3):
        t = _LATEX_WRAP.sub(lambda m: m.group(1), t)
    t = (t.replace("\\mu", "µ").replace("\\Omega", "Ω").replace("\\%", "%").replace("^\\circ", "°").replace("\\circ", "°")
         .replace("\\sqrt{Hz}", "√Hz").replace("$", " ").replace("\\times", "×").replace("\\pm", "±"))
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\s*\{\s*\}\s*", " ", t))


def scan(text: Any, literal: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Typed number+unit strings of `text` that are neither template output nor in `literal`. LaTeX units are read as the text
    they set; a glued form such as "24V" counts unless it is listed in `literal` (the manifest's `names:` ends up there)."""
    if not isinstance(text, str) or not text:
        return []
    s = strip_literals(latex_plain(_TEMPLATE.sub(" ", text)), literal)
    hits = []
    for m in TYPED.finditer(s):
        hits.append(_norm(m.group(0)))
    return hits


# Keys whose strings are not prose: ids, files, commands, refs, regexes, drawing parameters and the declarations themselves
# (`literal:`, `names:`). Every other string of the manifest is scanned, so a new text field is covered without a change here.
NON_PROSE = frozenset({
    "id", "ids", "analysis", "board", "kind", "type", "file", "files", "csv", "data", "commands", "command", "open_tool", "netlist",
    "netlists", "raw", "cir", "asc", "svg", "png", "figure", "system_figure", "regex", "pattern", "assumed_pat", "board_pat", "model_pat",
    "ref", "refs", "sheet", "page", "findings", "finding", "from", "see", "raised_by", "deep", "status_col", "key", "keys", "column",
    "columns_from", "x", "y", "xcol", "ycol", "trace", "traces", "var", "vars", "fmt", "format", "unit", "units", "orient", "normalise",
    "scale", "font", "width", "height", "y_window", "moves", "value_subs", "color", "colour", "fill", "edge", "style", "marker",
    "linestyle", "line", "literal", "names", "corners_source", "slice_only", "role", "roles", "source_yaml", "rerun", 
    "scale_y", "yscale", "xscale", "cmd", "script", "sim", "run", "kicad",
})


def _walk(node: Any, path: str, key: str = "") -> Iterator[tuple[str, str]]:
    """(path, string) of every prose string under `node`."""
    if isinstance(node, str):
        if key not in NON_PROSE and not _looks_like_ref(node):
            yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            if k in NON_PROSE:
                continue
            if k == "text" and "sheet" in node:        # a datasheet figure is tied to its source by the sheet reference
                continue
            yield from _walk(v, f"{path}.{k}" if path else str(k), str(k))
    elif isinstance(node, list):
        if key == "rows" and node and all(isinstance(x, str) for x in node):
            return                                    # a list of coverage row ids, not cells
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]", "" if isinstance(v, list) else key)       # the cells of a table row are prose


def _looks_like_ref(s: str) -> bool:
    """A file name, path, reference or colour is not prose (`sim/x.json#a.b`, `build/rf.png`, `./run ...`, `#1f5fa8`)."""
    t = s.strip()
    return bool(re.fullmatch(r"#[0-9a-fA-F]{3,8}", t) or re.match(r"(\./|\.\./|sim/|build/|data/|analysis/|tools/)", t)
                or re.fullmatch(r"[\w./-]+\.(json|yaml|yml|csv|png|svg|raw|cir|asc|net|py|xml|s\dp|md)(#\S*)?", t))


def _texts(card: dict) -> Iterator[tuple[str, Any]]:
    """The prose strings of a card the rule covers (everything except the non-prose keys)."""
    yield from _walk({k: v for k, v in card.items() if k != "literal"}, "")


def _top_texts(raw: dict, extra_texts) -> Iterator[tuple[str, Any]]:
    for k, v in raw.items():
        if k in ("cards", "decisions", "proposed_changes"):
            continue
        yield from _walk(v, k, k)
    for key in ("decisions", "proposed_changes"):
        for i, d in enumerate(raw.get(key) or []):
            if isinstance(d, dict) and not set(d) <= {"findings", "from", "see"}:       # an inline entry
                for f, v in d.items():
                    if f not in ("findings", "finding", "from", "see"):
                        yield f"{key}[{i}].{f}", v
    for where, text, _lit in extra_texts:
        yield where, text


def typed_numbers(raw: dict, extra_texts: list[tuple[str, Any, list[str]]] = ()) -> list[dict]:
    """Typed-number warnings of a manifest `raw`. `extra_texts` is [(where, text, literal)] for text held outside the
    manifest that is rendered into it (the decision and proposed-change text of the findings register)."""
    top_lit = list(map(str, raw.get("literal") or [])) + list(map(str, raw.get("names") or []))
    out: list[dict] = []

    def add(where: str, text: Any, lit: list[str]) -> None:
        for hit in scan(text, lit):
            out.append(dict(where=where, text=hit))

    for where, text in _top_texts(raw, ()):
        add(where, text, top_lit)
    for c in raw.get("cards") or []:
        lit = top_lit + list(map(str, c.get("literal") or []))
        for f, v in _texts(c):
            add(f"card:{c.get('id')}.{f}", v, lit)
    for where, text, lit in extra_texts:
        add(where, text, top_lit + list(lit))
    return out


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
                        if any(isinstance(t, str) and literal_pattern(lit).search(latex_plain(t)) for _f, t in _texts(c))]
            at_top = any(literal_pattern(lit).search(latex_plain(t)) for t in top_text)
            if not on_cards and not at_top:
                out.append(f"top-level literal '{lit}' is not used in any text: delete it")
            elif len(on_cards) == 1 and not at_top:
                out.append(f"top-level literal '{lit}' is used on one card only ('{on_cards[0]}'): move it to that card's `literal:`")
    return out
