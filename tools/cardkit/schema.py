"""Core schema loader, resolver, verdict engine, validator, and agent-audit exporter for cardkit.

A single `cards.yaml` (beside or pointing to an analysis folder's `coverage.yaml` and data files) is loaded into a
normalized `Bundle` dict that drives all three renderers (HTML, PPTX, Markdown) and the agent audit summary.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "tools"))

import coverage as COV  # noqa: E402
from . import expr as EX  # noqa: E402
from . import numbers as NUM  # noqa: E402
from . import charts as CH  # noqa: E402
from . import emfig as EMF  # noqa: E402
from . import visuals as VIS  # noqa: E402
from . import board as BOARD  # noqa: E402

STATUS_ORDER = [
    "Gap",
    "Above reference floor",
    "Below reference minimum",
    "Marginal",
    "Decision needed",
    "Not checked yet",
    "At reference floor",
    "At reference minimum",
    "Below reference floor",
    "Above reference minimum",
    "Information",
    "Meets",
]



def attention_key(item: dict) -> tuple[int, int]:
    """Order of the "Attention required" list: findings of severity A first, then worst status."""
    st = item["status"]
    return (0 if item.get("severity_a") else 1, STATUS_ORDER.index(st) if st in STATUS_ORDER else 99)


def finding_label(item: dict) -> str:
    """The finding id(s) with each one's severity from spec/findings.yaml, e.g. `P4 (severity A)`; never typed in a card."""
    sevs = item.get("severities") or {}
    if sevs:
        return ", ".join(f"{k} (severity {v})" if v else k for k, v in sevs.items())
    return f"{item['finding']} (severity A)" if item.get("severity_a") else item["finding"]


def severity_suffix(f: dict) -> str:
    return f" (severity {f['severity']})" if f.get("severity") else ""


def finding_ids(text: str) -> list[str]:
    return [x for x in re.split(r"[,\s]+", str(text)) if x and x != "—"]


STATUS_FILL = {
    "Gap": "#F6C6C6",
    "Above reference floor": "#FCE1C8",
    "Below reference minimum": "#FCE1C8",
    "Marginal": "#FCE1C8",
    "Decision needed": "#D6E4F5",
    "Not checked yet": "#E3E7EE",
    "At reference floor": "#FFF3C4",
    "At reference minimum": "#FFF3C4",
    "Below reference floor": "#DDE6F0",
    "Above reference minimum": "#DDE6F0",
    "Information": "#E3E7EE",
    "Meets": "#D8EED8",
}

STATUS_EDGE = {
    "Gap": "#b3261e",
    "Above reference floor": "#c05a00",
    "Below reference minimum": "#c05a00",
    "Marginal": "#c05a00",
    "Decision needed": "#1f5fa8",
    "Not checked yet": "#5f6b7a",
    "At reference floor": "#8a6d00",
    "At reference minimum": "#8a6d00",
    "Below reference floor": "#3d5a73",
    "Above reference minimum": "#3d5a73",
    "Information": "#5f6b7a",
    "Meets": "#2e7d32",
}


def fmt_num(x: Any, decimals: int = 1) -> str:
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    s = f"{float(x):.{decimals}f}"
    return "0" if re.fullmatch(r"-0\.?0*", s) else s


def default_out_dir(analysis_dir: Path) -> Path:
    """reports/cards/<NN_name>/ (gitignored): where rendered cards go unless --out is given."""
    return REPO_ROOT / "reports" / "cards" / Path(analysis_dir).name


def _load_datasheets() -> dict[str, dict]:
    p = REPO_ROOT / "datasheets" / "manifest.yaml"
    if not p.is_file():
        return {}
    raw = yaml.safe_load(p.read_text()) or {}
    return {e["id"]: e for e in raw.get("entries", []) if isinstance(e, dict) and "id" in e}


def _load_findings() -> dict[str, dict]:
    p = REPO_ROOT / "spec" / "findings.yaml"
    if not p.is_file():
        return {}
    raw = yaml.safe_load(p.read_text()) or {}
    return {str(f["id"]): f for f in raw.get("findings", []) if isinstance(f, dict) and "id" in f}


class Resolver:
    """Resolves {data: file#path[:fmt]}, {row: id.field}, and {fact: name} references."""

    def __init__(self, analysis_dir: Path, cards_dir: Path, rows: dict[str, Any], facts: dict[str, str]):
        self.analysis_dir = analysis_dir
        self.cards_dir = cards_dir
        self.rows = rows
        self.facts = facts
        self._cache: dict[Path, Any] = {}
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.board_project = "kicad"
        self.current = ""                               # the card whose text or chart is being resolved
        self.reads: dict[Path, dict[str, set]] = {}     # {file: {kind: {card, ...}}} of every data file read

    def note_read(self, p: Path, kind: str = "data") -> None:
        self.reads.setdefault(Path(p).resolve(), {}).setdefault(kind, set()).add(self.current or "manifest")

    def board_refs(self) -> frozenset[str]:
        if getattr(self, "board_override", None) is not None:
            return self.board_override
        return BOARD.board_refdes(self.board_project)

    def resolve_path(self, rel: str | Path) -> Path:
        p = Path(rel)
        if p.is_absolute():
            return p
        for base in (self.cards_dir, self.analysis_dir, REPO_ROOT):
            cand = base / p
            if cand.exists():
                return cand
        return self.analysis_dir / p

    def load_data_file(self, rel: str) -> Any:
        p = self.resolve_path(rel)
        if p.is_file():
            self.note_read(p)
        if p not in self._cache:
            if not p.is_file():
                raise FileNotFoundError(f"data file not found: {rel} (checked {self.cards_dir}, {self.analysis_dir}, {REPO_ROOT})")
            if p.suffix.lower() in (".yaml", ".yml"):
                self._cache[p] = yaml.safe_load(p.read_text())
            else:
                self._cache[p] = json.loads(p.read_text())
        return self._cache[p]

    def lookup_data(self, expr: str) -> Any:
        """Resolve 'file.json#a.b.0' -> value. Handles dict keys that contain dots (e.g., '1.1 MHz')."""
        if "#" not in expr:
            return self.load_data_file(expr)
        file_part, key_part = expr.split("#", 1)
        obj = self.load_data_file(file_part)
        rem = key_part
        while rem:
            if isinstance(obj, dict) and rem in obj:
                return obj[rem]
            if "." in rem:
                tok, rest = rem.split(".", 1)
            else:
                tok, rest = rem, ""
            if isinstance(obj, list):
                obj = obj[int(tok)]
            elif isinstance(obj, dict):
                obj = obj[tok]
            else:
                raise KeyError(f"cannot descend '{tok}' in {expr}")
            rem = rest
        return obj

    _MISSING = object()

    def lookup_row(self, expr: str, fmt: str | None = None, default: str | None = None) -> str:
        """Resolve 'row_id.field' where field is typ|worst|limit|limit_val|lo|hi|margin|margin_rel|uncertainty|status|unit|members|
        corner. `fmt` formats a numeric field (`.2f`); `default` is printed when the row has no such number (without it a
        missing number is an error: a silent "-" in a sentence is a result that is not there)."""
        rid, field = expr.split(".", 1)
        r = self.rows[rid]
        u = str(r.spec.get("unit", ""))
        num_fields = {"typ": r.typ, "worst": r.worst, "limit_val": r.limit or None, "lo": r.lo, "hi": r.hi}
        if field in num_fields or field in ("margin", "margin_rel", "uncertainty"):
            if field in num_fields:
                n = num_fields[field]
                if field == "limit_val" and n is None and r.lo is not None and r.hi is not None and fmt is None:
                    return f"{CH.limit_num(r.lo)} to {CH.limit_num(r.hi)}"
                val = None if n is None else n.value
                text = None if n is None else (CH.limit_num(n) if field in ("limit_val", "lo", "hi") else n.text)
            elif field == "margin":
                val = r.margin
                text = None if val is None else margin_text(r)
            elif field == "margin_rel":
                val = r.margin_rel
                text = None if val is None else f"{val:.0f}"
            else:
                val = r.uncertainty.value if r.uncertainty else None
                text = None if val is None else r.uncertainty.text
            if val is None:
                if default is not None:
                    return default
                raise ValueError(f"row '{rid}' has no {field} (write {{row: {rid}.{field}|n/a}} to print a default)")
            if fmt:
                return EX.format_value(val, fmt)
            return text
        if fmt:
            raise KeyError(f"row field '{field}' is not numeric, so the format '{fmt}' does not apply")
        if field == "limit":
            return CH.limit_text(r)
        if field == "status":
            return r.status
        if field == "unit":
            return u
        if field == "members":
            return r.members_text()
        if field == "corner":
            return (r.spec.get("result") or {}).get("corner", "")
        raise KeyError(f"unknown row field '{field}' in {expr}")

    _PAT = re.compile(r"\{(data|row|fact|expr):([^}]+)\}")

    _ROW_NUM = {"typ", "worst", "limit_val", "lo", "hi", "margin", "margin_rel", "uncertainty"}

    def row_number(self, expr: str) -> float:
        """Numeric field of a coverage row, for `{expr: row(id.field)}`."""
        rid, field = expr.split(".", 1)
        r = self.rows[rid]
        if field not in self._ROW_NUM:
            raise KeyError(f"row field '{field}' is not numeric (use one of {', '.join(sorted(self._ROW_NUM))})")
        v = r.limit if field == "limit_val" else getattr(r, field)
        if v is None:
            raise ValueError(f"row {rid} has no {field}")
        return float(v.value if hasattr(v, "value") else v)

    def access(self, kind: str, arg: str) -> float:
        if kind == "row":
            return self.row_number(arg)
        if kind == "data":
            return float(self.lookup_data(arg))
        self.note_read(self.analysis_dir / "build" / "facts.json", "fact")
        return float(self.facts[arg])

    def expand(self, text: Any, where: str = "") -> str:
        if text is None:
            return ""
        s = str(text)

        def repl(m):
            kind, body = m.group(1), m.group(2).strip()
            if kind == "expr":
                try:
                    return EX.render(body, self.access)
                except Exception as exc:
                    self.errors.append(f"{where}: failed to resolve {{expr:{m.group(2)}}}: {exc}")
                    return m.group(0)
            default = None
            if "|" in body:
                body, default = (x.strip() for x in body.rsplit("|", 1))
            body, fmt = EX.split_format(body)
            body = body.strip()
            try:
                if kind == "data":
                    try:
                        val = self.lookup_data(body)
                    except (KeyError, IndexError):
                        if default is None:
                            raise
                        val = None
                    if val is None and default is not None:
                        return default
                    if fmt:
                        return EX.format_value(val, fmt)
                    if isinstance(val, float):
                        return fmt_num(val, 2)
                    return str(val)
                if kind == "row":
                    return self.lookup_row(body, fmt, default)
                if kind == "fact":
                    self.note_read(self.analysis_dir / "build" / "facts.json", "fact")
                    if default is not None and self.facts.get(body) is None:
                        return default
                    val = self.facts[body]
                    return EX.format_value(val, fmt) if fmt else str(val)
            except Exception as exc:
                self.errors.append(f"{where}: failed to resolve {{{kind}:{m.group(2)}}}: {exc}")
                return m.group(0)
            return m.group(0)

        return self._PAT.sub(repl, s)


def resolve_sheet(sheet_id: str | None, page: Any, datasheets: dict[str, dict]) -> dict | None:
    if not sheet_id:
        return None
    entry = datasheets.get(sheet_id)
    if not entry:
        return dict(id=sheet_id, page=page, title=sheet_id, file=None, url=None, exists_local=False, known=False)
    rel_file = entry.get("file")
    abs_file = (REPO_ROOT / rel_file) if rel_file else None
    return dict(
        id=sheet_id,
        page=page,
        title=entry.get("title", sheet_id),
        file=str(rel_file) if rel_file else None,
        abs_file=str(abs_file) if abs_file else None,
        url=entry.get("url"),
        exists_local=bool(abs_file and abs_file.is_file()),
        known=True,
    )


def load_table(spec: dict, resolver: Resolver, where: str = "") -> dict:
    """Load a table from inline headers/rows or from a CSV file."""
    title = resolver.expand(spec.get("title", ""), where)
    status_col = spec.get("status_col")
    note = resolver.expand(spec.get("note", ""), where)
    if "csv" in spec:
        p = resolver.resolve_path(spec["csv"])
        if not p.is_file():
            resolver.errors.append(f"{where}: table CSV not found: {spec['csv']}")
            return dict(title=title, headers=[], rows=[], status_col=status_col, note=note, source=spec["csv"])
        resolver.note_read(p, "csv")
        with p.open(newline="") as fh:
            raw_rows = list(csv.reader(fh))
        if not raw_rows:
            return dict(title=title, headers=[], rows=[], status_col=status_col, note=note, source=spec["csv"])
        headers = raw_rows[0]
        body = raw_rows[1:]
        cols = spec.get("columns")
        if cols:
            unknown = [c for c in cols if c not in headers]
            if unknown:
                resolver.errors.append(f"{where}: table CSV {spec['csv']} has no column {', '.join(map(repr, unknown))} "
                                       f"(columns: {', '.join(headers)})")
            idx = [headers.index(c) for c in cols if c in headers]
            headers = [headers[i] for i in idx]
            body = [[r[i] if i < len(r) else "" for i in idx] for r in body]
        max_rows = spec.get("max_rows")
        if max_rows:
            body = body[: int(max_rows)]
        return dict(title=title, headers=headers, rows=body, status_col=status_col, note=note, source=spec["csv"])

    if "data" in spec:
        return _data_table(spec, resolver, title, status_col, note, where)

    headers = [resolver.expand(h, where) for h in spec.get("headers", [])]
    rows = [[resolver.expand(cell, where) for cell in r] for r in spec.get("rows", [])]
    return dict(title=title, headers=headers, rows=rows, status_col=status_col, note=note, source=None)


def _row_refs(node: Any) -> list[tuple[str, str]]:
    """[(kind, ref)] of the `data:` and `fact:` references anywhere in a coverage row's spec (the numbers a row shows)."""
    out: list[tuple[str, str]] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("data", "fact") and isinstance(v, str):
                out.append((k, v))
            else:
                out += _row_refs(v)
    elif isinstance(node, list):
        for v in node:
            out += _row_refs(v)
    return out


def _data_table(spec: dict, resolver: "Resolver", title: str, status_col: Any, note: str, where: str) -> dict:
    """A table built from JSON or YAML data: `data: file#path` names a list of records (or a mapping of records, whose key is the
    column `_key`) and `columns:` lists the keys to show, each a key or `{key, label, fmt}` (`fmt` such as `.1f` for numbers)."""
    src = spec["data"]
    try:
        obj = resolver.lookup_data(src)
    except Exception as exc:
        resolver.errors.append(f"{where}: table data {src}: {exc}")
        return dict(title=title, headers=[], rows=[], status_col=status_col, note=note, source=src)
    if isinstance(obj, dict):
        recs = [dict(v if isinstance(v, dict) else {"value": v}, _key=k) for k, v in obj.items()]
    elif isinstance(obj, list):
        recs = [r if isinstance(r, dict) else {"value": r} for r in obj]
    else:
        resolver.errors.append(f"{where}: table data {src} is not a list or mapping of records")
        return dict(title=title, headers=[], rows=[], status_col=status_col, note=note, source=src)
    cols = spec.get("columns") or [k for k in (recs[0] if recs else {}) if not str(k).startswith("_")]
    cols = [c if isinstance(c, dict) else {"key": c} for c in cols]
    headers = [resolver.expand(c.get("label", c["key"]), where) for c in cols]
    body = []
    for rec in recs[: int(spec["max_rows"])] if spec.get("max_rows") else recs:
        line = []
        for c in cols:
            if c["key"] not in rec and "default" not in c:
                resolver.errors.append(f"{where}: table data {src} has no key '{c['key']}' in a record (give `default:` to allow it)")
            v = rec.get(c["key"], c.get("default", ""))
            if c.get("fmt") and isinstance(v, (int, float)) and not isinstance(v, bool):
                v = format(float(v), c["fmt"])
            elif isinstance(v, float):
                v = fmt_num(v, 2)
            line.append(str(v))
        body.append(line)
    return dict(title=title, headers=headers, rows=body, status_col=status_col, note=note, source=src)


def row_unit(r: Any) -> str:
    return str(r.spec.get("unit", ""))


def _limit_sheet_entry(lim: dict) -> dict | None:
    """The sheet-carrying dict of a limit: the limit itself, else its `lo` or `hi` bound."""
    if "sheet" in lim:
        return lim
    for k in ("lo", "hi"):
        if isinstance(lim.get(k), dict) and "sheet" in lim[k]:
            return lim[k]
    return None


def row_limit_sheet(r: Any, datasheets: dict[str, dict]) -> dict | None:
    e = _limit_sheet_entry(r.spec.get("limit") or {})
    return resolve_sheet(e["sheet"], e.get("page"), datasheets) if e else None


def row_limit_source_text(r: Any) -> str:
    lim = r.spec.get("limit") or {}
    e = _limit_sheet_entry(lim)
    if e:
        return f"{e['sheet']}, p. {e['page']}" if e.get("page") is not None else str(e["sheet"])
    if "data" in lim:
        return str(lim["data"])
    return ""


def _tx(r: Any, n: Any) -> str:
    d = r.spec.get("digits", 2)
    t = fmt_num(n.value, d)
    return fmt_num(n.value, d + 1) if float(t) == 0 and n.value != 0 else n.text


def is_temperature(u: str) -> bool:
    """A temperature unit (`C`, `°C`, `degC`, `K`, optionally followed by a qualifier such as `C Tj` or `C local`). A margin to a
    temperature limit is an absolute difference in that unit: a percent of a Celsius limit depends on where zero was put, so it
    is not shown."""
    w = str(u).strip().split(" ")[0]
    return w in ("C", "°C", "℃", "degC", "K")


def margin_text(r: Any) -> str:
    """The margin of a row for the tables and the verdict lines: `tools/coverage.py`'s text, without the percent of the limit when
    the unit is a temperature (the margin is then the absolute difference, with its unit)."""
    t = COV.margin_text(r)
    if is_temperature(row_unit(r)):
        t = re.sub(r"\s*\(-?\d+(\.\d+)? ?%\)\s*$", "", t)
    return t


def margin_unit(u: str) -> str:
    """The unit of a difference of two values of unit `u`: dB for any level in dB (dBm, dBc, dBFS, dBV, dBi, dBm/Hz, dBc/Hz),
    else the unit itself (a difference of two temperatures in °C stays °C)."""
    return "dB" if COV.is_db(u) else u


def judge_inputs(r: Any) -> tuple[str, float | None, float, float | None]:
    """(basis, m, tight, uncertainty) exactly as tools/coverage.py hands them to `_judge` / `ref_status`: basis is `db` (margin in
    dB, tight 3 dB), `pct` (margin as a percent of the limit, tight 10 %, uncertainty converted to percent) or `abs` (the limit is
    zero, so no percent exists: the margin in the unit, tight 0)."""
    u = row_unit(r)
    unc = r.uncertainty.value if r.uncertainty else None
    if COV.is_db(u):
        return "db", r.margin, COV.TIGHT_DB, unc
    if r.margin_rel is not None:
        lim = r.spec.get("limit") or {}
        ref = (r.hi.value - r.lo.value) if lim.get("type") == "band" else abs(r.limit.value)
        return "pct", r.margin_rel, COV.TIGHT_PCT, (100.0 * unc / ref if unc is not None and ref else None)
    return "abs", r.margin, 0.0, unc


def _case_words(labels: dict | None) -> tuple[str, str]:
    """(typical, worst) words of a result line: a card's `case_labels`, else the plain words."""
    labels = labels or {}
    return str(labels.get("typical") or "typical"), str(labels.get("worst") or "worst")


def verdict(r: Any, datasheets: dict[str, dict], labels: dict | None = None, lead: str = "") -> dict:
    """Generic verdict arithmetic derived strictly from tools/coverage.py Row. The `rule` entry of the result holds the inputs
    of the status rule ({basis, m, tight, unc, kind}) so that a test can recompute the status with `coverage._judge`."""
    u = row_unit(r)
    mu = margin_unit(u)
    lim = r.spec.get("limit") or {}
    sheet_ref = row_limit_sheet(r, datasheets)
    lines: list[str] = []

    if r.method == "not evaluated":
        lines.append(f"Not evaluated. Reason recorded in survey: {r.spec.get('reason', 'not stated')}.")
        lines.append(f"Rule: an unevaluated row is {r.status} and is flagged.")
        return dict(status=r.status, lines=lines, sheet=sheet_ref, rule=dict(kind="not evaluated"))

    if getattr(r, "unresolved", ""):
        lines.append(f"A number of this row could not be read ({r.unresolved}). Rule: the row is {r.status} until it can.")
        return dict(status=r.status, lines=lines, sheet=sheet_ref, rule=dict(kind="unresolved"))

    typ = f"{_tx(r, r.typ)} {u}".strip() if r.typ else "-"
    if r.worst:
        corner = (r.spec.get("result") or {}).get("corner", "")
        wtxt = f"{_tx(r, r.worst)} {u}".strip() + (f" (worst corner: {corner})" if corner else "")
        tl, wl = _case_words(labels)
        lines.append(f"Result: {tl} {typ}; {wl} {wtxt}." if labels else f"Result: typical {typ}; worst {wtxt}.")
    else:
        lines.append(f"Result: typical {typ}; no bounded worst-case number recorded (see note / plot).")

    if lead:
        lines.insert(0, lead)
    if r.spec.get("out_of_range"):
        lines.append(f"Out of model validity range: {r.spec['out_of_range']}.")
    if r.spec.get("runnable") is False:
        lines.append("Model note: vendor simulation model is not runnable here (row flagged).")

    if not lim:
        if r.status == COV.DECIDE:
            lines.append(f"Limit: none set for this item, so no margin is computed. Rule: a row without a limit is {r.status} "
                         "only when its survey entry says so (`status: Decision needed`): a choice is open on it.")
        else:
            lines.append(f"Limit: none set for this item, so no margin is computed. Rule: a row without a limit is {r.status} "
                         "(the survey entry does not mark a decision).")
        return dict(status=r.status, lines=lines, sheet=sheet_ref, rule=dict(kind="no limit"))

    v = r.worst or r.typ
    which = "worst" if r.worst else "typical"
    src = row_limit_source_text(r)
    kind = lim.get("kind", "")
    meta = "; ".join(x for x in (kind, src) if x)
    meta_s = f" ({meta})" if meta else ""

    if lim["type"] == "band":
        lines.append(f"Limit: {CH.limit_num(r.lo)} to {CH.limit_num(r.hi)} {u}{meta_s}.")
    else:
        word = "at least" if lim["type"] == "min" else "at most"
        lines.append(f"Limit: {word} {CH.limit_num(r.limit)} {u}{meta_s}.")

    m = r.margin
    nd = r.spec.get("digits", 2)
    is_db = COV.is_db(u)
    basis, jm, tight, junc = judge_inputs(r)
    rule = dict(kind="reference" if lim.get("role") == "reference" else "limit", basis=basis, m=jm, tight=tight, unc=junc,
                limit_type=lim["type"], status=r.status)

    if m is None:
        lines.append(f"No result to judge against the limit. Rule: status is {r.status}.")
        rule["kind"] = "no result"
        return dict(status=r.status, lines=lines, sheet=sheet_ref, rule=rule)

    if lim.get("role") == "reference":
        unc = r.uncertainty.value if r.uncertainty else None
        unc_s = f"; stated uncertainty {fmt_num(unc, nd)} {mu}" if unc is not None else ""
        lines.append(f"Margin = {which} vs reference = {fmt_num(m, nd)} {mu}{unc_s}.")
        side = "above" if lim["type"] == "min" else "below"
        wrong = "below" if lim["type"] == "min" else "above"
        at = f"within the stated uncertainty of the reference → {COV.ref_status(0.0, 1.0, lim['type'])}; " if unc is not None else ""
        lines.append(
            "Rule: a reference is design guidance, not a hard limit (never Gap or Meets); "
            f"{at}else on the {wrong} side → {COV.ref_status(-1.0, None, lim['type'])}, on the {side} side → "
            f"{COV.ref_status(1.0, None, lim['type'])}. Here: {r.status}."
        )
        return dict(status=r.status, lines=lines, sheet=sheet_ref, rule=rule)

    if lim["type"] == "band":
        lines.append(
            f"Margin = nearer band edge = min({v.text} - {CH.limit_num(r.lo)}, {CH.limit_num(r.hi)} - {v.text}) = "
            f"{fmt_num(m, max(nd, 2))} {mu}"
            + (f" ({fmt_num(r.margin_rel, 0)} % of band width)." if r.margin_rel is not None and not is_db and not is_temperature(u) else ".")
        )
    elif lim["type"] == "min":
        lines.append(
            f"Margin = {which} - limit = {v.text} - {CH.limit_num(r.limit)} = {fmt_num(m, nd)} {mu}"
            + (f" ({fmt_num(r.margin_rel, 0)} % of limit)." if not is_db and not is_temperature(u) and r.margin_rel is not None else ".")
        )
    else:
        lines.append(
            f"Margin = limit - {which} = {CH.limit_num(r.limit)} - {v.text} = {fmt_num(m, nd)} {mu}"
            + (f" ({fmt_num(r.margin_rel, 0)} % of limit)." if not is_db and not is_temperature(u) and r.margin_rel is not None else ".")
        )

    if basis == "db":
        tight_desc, unit_desc = f"{COV.TIGHT_DB:g} dB", "the margin in dB"
    elif basis == "pct":
        tight_desc, unit_desc = f"{COV.TIGHT_PCT:g} %", "the margin as a percent of the limit"
    else:
        tight_desc, unit_desc = "", "the margin in " + (mu or "the row's unit")
    unc = r.uncertainty.value if r.uncertainty else None
    unc_rule = ""
    if unc is not None:
        unc_rule = ("a margin inside the stated uncertainty (|margin| < "
                    + (f"{fmt_num(junc, 1)} % of the limit = {fmt_num(unc, nd)} {mu}" if basis == "pct" else f"{fmt_num(unc, nd)} {mu}")
                    + ") is Marginal; otherwise ")
    if basis == "abs":
        lines.append(f"Rule ({unit_desc}; the limit is zero, so no percent margin exists and there is no tight band): "
                     f"{unc_rule}< 0 is Gap, else Meets → {r.status}.")
    else:
        lines.append(f"Rule ({unit_desc}): {unc_rule}< 0 is Gap, < {tight_desc} Marginal, else Meets → {r.status}.")
    return dict(status=r.status, lines=lines, sheet=sheet_ref, rule=rule)


def verdict_short(r: Any, labels: dict | None = None, lead: str = "") -> str:
    """Compact one-line verdict string for slides. With `labels` (a card's `case_labels`) and both a typical and a worst number, the
    line shows the two cases side by side; `lead` (the card's `row_lead` for the row) starts it."""
    text = _verdict_short(r, labels)
    return f"{lead} {text}".strip() if lead else text


def _verdict_short(r: Any, labels: dict | None) -> str:
    u = row_unit(r)
    mu = margin_unit(u)
    lim = r.spec.get("limit") or {}
    nd = r.spec.get("digits", 2)
    is_db = COV.is_db(u)
    if r.method == "not evaluated":
        reason = r.spec.get("reason", "not evaluated")
        return f"Not evaluated: {reason}"
    if getattr(r, "unresolved", ""):
        return f"A number of this row could not be read ({r.status})."
    if not lim:
        base = f"Typical {r.typ.text} {u}".strip() if r.typ else "No numeric result"
        if r.worst:
            base += f", worst {r.worst.text} {u}".strip()
        return base + f"; no limit set ({r.status})."
    v = r.worst or r.typ
    which = "Worst" if r.worst else "Typical (worst unbounded)"
    if r.margin is None or v is None:
        return f"No result to judge against the limit ({r.status})."
    if lim.get("role") == "reference":
        unc = r.uncertainty.value if r.uncertainty else None
        unc_s = f" (unc. {fmt_num(unc, nd)} {mu})" if unc is not None else ""
        return f"{which} {fmt_num(v.value, nd)} {u} vs {CH.limit_num(r.limit)} {u} ref: {fmt_num(r.margin, nd)} {mu}{unc_s}."
    if lim["type"] == "band":
        pct = f" ({fmt_num(r.margin_rel, 0)}%)" if (r.margin_rel is not None and not is_db and not is_temperature(u)) else ""
        return f"{which} {v.text} {u} in [{CH.limit_num(r.lo)}, {CH.limit_num(r.hi)}] {u}: margin {fmt_num(r.margin, max(nd, 2))} {mu}{pct}."
    word = "min" if lim["type"] == "min" else "max"
    if labels and r.worst and r.typ and lim["type"] in ("min", "max"):
        tl, wl = _case_words(labels)
        return (f"{wl} {fmt_num(r.worst.value, nd)} {u}, {tl} {fmt_num(r.typ.value, nd)} {u} vs {CH.limit_num(r.limit)} {u} {word}: "
                f"margin {fmt_num(r.margin, nd)} {mu} ({wl}).")
    pct = f" ({fmt_num(r.margin_rel, 0)}%)" if (not is_db and not is_temperature(u) and r.margin_rel is not None) else ""
    return f"{which} {fmt_num(v.value, nd)} {u} vs {CH.limit_num(r.limit)} {u} {word}: margin {fmt_num(r.margin, nd)} {mu}{pct}."


def _load_corners_index(spec: dict, resolver: Resolver) -> dict[str, str]:
    """Load a corner lookup map from corners_source (supports list of {parameter,...} or dict of {key:{...}})."""
    src = spec.get("corners_source")
    if not src:
        return {}
    try:
        raw = resolver.lookup_data(src)
    except Exception as exc:
        resolver.errors.append(f"corners_source '{src}': {exc}")
        return {}
    out: dict[str, str] = {}
    if isinstance(raw, list):
        for c in raw:
            if isinstance(c, dict) and "parameter" in c:
                out[c["parameter"]] = f"{c['parameter']}: {c.get('range', '')} ({c.get('source', '')})."
                if c.get("key"):
                    out[str(c["key"])] = out[c["parameter"]]
    elif isinstance(raw, dict):
        for k, c in raw.items():
            if isinstance(c, dict):
                label = c.get("parameter") or c.get("label") or k
                rng = c.get("range") or (f"{c.get('lo')} to {c.get('hi')} {c.get('unit', '')}".strip() if "lo" in c else "")
                src_t = c.get("source", "")
                out[k] = f"{label}: {rng}" + (f" ({src_t})" if src_t else "") + "."
                out[label] = out[k]
    return out


def _resolve_visual(spec: dict | None, analysis_dir: Path, resolver: Resolver, fig_dir: Path, card_id: str, suffix: str = "") -> dict | None:
    if not spec:
        return None
    vtype = spec.get("type", "image")
    if vtype == "asc":
        asc_path = resolver.resolve_path(spec["file"])
        if not asc_path.is_file():
            resolver.errors.append(f"card '{card_id}': .asc file not found: {spec['file']}")
            return None
        out_png = fig_dir / f"v_{card_id}{suffix}.png"
        vis = VIS.draw_asc(
            asc_path,
            out_png,
            assumed_pat=spec.get("assumed_pat"),
            board_pat=spec.get("board_pat"),
            model_pat=spec.get("model_pat"),
            board_refs=resolver.board_refs(),
            y_window=tuple(spec["y_window"]) if spec.get("y_window") else None,
            keep_labels=spec.get("keep_labels", True),
            scale=float(spec.get("scale", 1 / 80.0)),
            font=float(spec.get("font", 11)),
            title=resolver.expand(spec.get("title"), f"card:{card_id}.visual") or None,
            moves=spec.get("moves", ()),
            value_subs=spec.get("value_subs"),
        )
        vis["file"] = asc_path
        resolver.errors += VIS.roles_problems(card_id, vis)
        resolver.warnings += [f"card '{card_id}': {n} is drawn as a board part but is not a refdes of the board ({spec['file']})"
                              for n in vis["board_not_on_board"]]
        return vis
    if vtype == "em":
        out_png = fig_dir / f"v_{card_id}{suffix}.png"
        try:
            meta = EMF.draw(spec, out_png)
        except EMF.EmFigError as exc:
            resolver.errors.append(f"card '{card_id}': em visual: {exc}")
            return None
        return dict(type="em", png=out_png, svg=None, board=[], assumed=[], model=[], stepped=False, file=out_png, em=meta)
    if vtype == "formula":
        out_png = fig_dir / f"v_{card_id}{suffix}.png"
        title = resolver.expand(spec.get("title", ""), f"card:{card_id}.visual.title")
        eqs = [resolver.expand(e, f"card:{card_id}.visual.eq") for e in spec.get("equations", [])]
        notes = [resolver.expand(n, f"card:{card_id}.visual.note") for n in spec.get("notes", [])]
        vis = VIS.draw_formula(out_png, title, eqs, notes, width=float(spec.get("width", 9.5)))
        vis["equations"] = eqs
        vis["notes"] = notes
        vis["title"] = title
        return vis
    if vtype in ("image", "kicad"):
        p = resolver.resolve_path(spec["file"])
        if not p.is_file():
            resolver.errors.append(f"card '{card_id}': visual file not found: {spec['file']}")
            return None
        svg = (lambda t: t[t.find("<svg"):])(p.read_text()) if p.suffix.lower() == ".svg" else None
        return dict(type=vtype, png=p, svg=svg, board=spec.get("board", []), assumed=spec.get("assumed", []), model=[], stepped=False,
                    file=p)
    if vtype == "table":
        tbl = load_table(spec, resolver, f"card:{card_id}.visual")
        return dict(type="table", table=tbl, png=None, svg=None, board=[], assumed=[], model=[], stepped=False)
    resolver.errors.append(f"card '{card_id}': unknown visual type '{vtype}'")
    return None


_DECISION_KEYS = ("question", "recommendation", "gate")
_CHANGE_KEYS = ("area", "change", "effect", "cost", "owner", "gate")


def _register_entry(reg: dict, fid: str, field: str, errors: list[str], where: str) -> tuple[str, dict] | None:
    """The finding that holds the text of `field` ('decision' | 'proposed_change') for `fid`: follows one `see:` pointer."""
    seen = []
    cur = fid
    while True:
        f = reg.get(cur)
        if f is None:
            errors.append(f"{where}: finding '{cur}' not in spec/findings.yaml")
            return None
        ent = f.get(field)
        if not isinstance(ent, dict):
            errors.append(f"{where}: finding '{cur}' has no `{field}` in spec/findings.yaml")
            return None
        if "see" not in ent:
            return cur, ent
        seen.append(cur)
        cur = str(ent["see"])
        if cur in seen:
            errors.append(f"{where}: `{field}: see:` loop through {', '.join(seen)}")
            return None


def build_register_table(items: list, field: str, reg: dict, resolver: "Resolver", where: str,
                         texts: list[tuple[str, Any, list[str]]]) -> list[dict]:
    """The `decisions:` or `proposed_changes:` table of a manifest, built from the findings register.

    An item is a finding id ("P4"), a group `{findings: [P4, P22, P31]}` (optionally `from: P4`, the finding holding the text),
    or an inline entry (a dict with question/recommendation/gate or area/change/effect/cost/owner/gate, kept for
    compatibility). Ids that point to one register entry (`decision: {see: P4}`) become one row listing all of them.
    """
    keys = _DECISION_KEYS if field == "decision" else _CHANGE_KEYS
    rows: list[dict] = []
    by_holder: dict[str, dict] = {}
    for i, it in enumerate(items or []):
        w = f"{where}[{i}]"
        if isinstance(it, dict) and not set(it) <= {"findings", "from", "see"}:
            ent = {k: resolver.expand(it.get(k, ""), f"{w}.{k}") for k in keys}
            if field == "proposed_change" and not ent["cost"]:
                ent["cost"] = resolver.expand(it.get("impact", ""), f"{w}.impact")
            fl = it.get("findings", it.get("finding", []))
            fl = [x.strip() for x in fl.split(",")] if isinstance(fl, str) else [str(x) for x in fl]
            rows.append(dict(ent, findings=fl, source="inline"))
            continue
        ids = [str(it)] if not isinstance(it, dict) else [str(x) for x in it.get("findings", [])]
        if isinstance(it, dict) and "from" in it:
            src = str(it["from"])
            ids_order = [src] + [x for x in ids if x != src]
            for fid in ids:
                if fid not in reg:
                    resolver.errors.append(f"{w}: finding '{fid}' not in spec/findings.yaml")
            hit = _register_entry(reg, src, field, resolver.errors, w)
            if hit is None:
                continue
            holder, ent = hit
            for fid in ids_order[1:]:
                own = (reg.get(fid) or {}).get(field)
                if not isinstance(own, dict) or "see" in own:
                    if isinstance(own, dict):
                        h2 = _register_entry(reg, fid, field, [], w)
                        if h2 is not None and h2[0] != holder:
                            resolver.errors.append(f"{w}: finding '{fid}' points (`see:`) to '{h2[0]}', not to '{holder}' "
                                                   f"(the `from:` of its group)")
                    continue                                    # no entry of its own: it inherits the `from:` text
                if any(own.get(k) != ent.get(k) for k in keys):
                    resolver.errors.append(f"{w}: finding '{fid}' has its own `{field}` text that differs from '{holder}' "
                                           f"(the `from:` of its group); make it `see: {holder}` or take it out of the group")
            groups = [(holder, ent, ids_order)]
        else:
            groups = []
            for fid in ids:
                hit = _register_entry(reg, fid, field, resolver.errors, w)
                if hit is not None:
                    groups.append((hit[0], hit[1], [fid]))
        for holder, ent, members in groups:
            row = by_holder.get(holder)
            if row is None:
                row = dict(findings=[], source=f"register:{holder}")
                for k in keys:
                    v = ent.get(k, ent.get("impact", "") if k == "cost" else "")
                    if k != "cost" and not str(v).strip() and k in ("question", "recommendation", "area", "change", "effect"):
                        resolver.errors.append(f"{w}: register {holder}.{field}.{k} is empty")
                    row[k] = resolver.expand(v, f"register:{holder}.{field}.{k}")
                    texts.append((f"register:{holder}.{field}.{k}", v, []))
                by_holder[holder] = row
                rows.append(row)
            for fid in members:
                if fid not in row["findings"]:
                    row["findings"].append(fid)
    return rows


def load_bundle(cards_yaml: Path, fig_dir: Path | None = None, strict_numbers: bool = False, freshness: bool = True,
                strict_freshness: bool = False, injected: dict | None = None) -> dict:
    """Load `cards.yaml` + its analysis's `coverage.yaml` into a complete, resolved Bundle.

    With `freshness` (the default) the stale-data checks of `cardkit.checks` run as part of validation (a stale analysis, a
    stored .raw that is not of its .cir, a figure older than the data); `freshness=False` skips them (`--no-freshness`)."""
    cards_yaml = Path(cards_yaml).resolve()
    raw = yaml.safe_load(cards_yaml.read_text()) or {}
    cards_dir = cards_yaml.parent

    adir_rel = raw.get("analysis")
    if adir_rel:
        analysis_dir = (REPO_ROOT / adir_rel).resolve() if not Path(adir_rel).is_absolute() else Path(adir_rel)
    else:
        analysis_dir = cards_dir

    fig_dir = Path(fig_dir) if fig_dir else default_out_dir(analysis_dir) / "fig"
    fig_dir.mkdir(parents=True, exist_ok=True)

    inj = injected or {}          # test hooks: {netlist, register, datasheets, evaluations, board_refs} replace the repository's own
    cov_kw: dict[str, Any] = {}
    if "netlist" in inj:
        cov_kw["nl"] = inj["netlist"]
    if "register" in inj:
        cov_kw["findings"] = set(inj["register"])
    if "datasheets" in inj:
        cov_kw["manifest_ids"] = set(inj["datasheets"])
    if "evaluations" in inj:
        cov_kw["evaluations"] = inj["evaluations"]
    sv_all = COV.evaluate(analysis_dir, **cov_kw)
    rows = {r.id: r for r in sv_all.rows}
    datasheets = inj["datasheets"] if "datasheets" in inj else _load_datasheets()
    findings_reg = inj["register"] if "register" in inj else _load_findings()

    facts_path = analysis_dir / "build" / "facts.json"
    facts = json.loads(facts_path.read_text()) if facts_path.is_file() else {}

    resolver = Resolver(analysis_dir, cards_dir, rows, facts)
    resolver.board_project = str(raw.get("board", "kicad"))
    resolver.board_override = frozenset(inj["board_refs"]) if "board_refs" in inj else None
    corners_idx = _load_corners_index(raw, resolver)

    short_labels: dict[str, str] = {}
    for rid, r in rows.items():
        short_labels[rid] = (raw.get("short_labels") or {}).get(rid, r.spec.get("what", rid))

    # Normalize cards
    cards: list[dict] = []
    for c in raw.get("cards", []):
        cid = c["id"]
        kind = c.get("kind", "survey")  # survey | deep_dive | table
        where = f"card:{cid}"
        if not str(c.get("short") or "").strip():
            resolver.errors.append(f"card '{cid}' has no short: (the short title used on slides and in the overview when the full title does not fit)")
        resolver.current = f"card '{cid}'"
        vis1 = _resolve_visual(c.get("visual"), analysis_dir, resolver, fig_dir, cid)
        vis2 = _resolve_visual(c.get("visual2"), analysis_dir, resolver, fig_dir, cid, suffix="_2")

        # Normalize inputs (strings or {text, sheet, page})
        inputs_norm = []
        for item in c.get("inputs", []):
            if isinstance(item, dict):
                sh = resolve_sheet(item.get("sheet"), item.get("page"), datasheets)
                inputs_norm.append(dict(text=resolver.expand(item.get("text", ""), where), sheet=sh))
            else:
                inputs_norm.append(dict(text=resolver.expand(item, where), sheet=None))

        # Normalize corners
        corners_norm = []
        for cn in c.get("corners", []):
            if isinstance(cn, str) and cn in corners_idx:
                corners_norm.append(corners_idx[cn])
            else:
                corners_norm.append(resolver.expand(cn, where))

        # Corner table (collapsible)
        ct_spec = c.get("corner_table")
        corner_table = load_table(ct_spec, resolver, f"{where}.corner_table") if ct_spec else None

        # Result (figure and/or primary budget table)
        res_spec = c.get("result") or {}
        res_fig = None
        if res_spec.get("figure"):
            rp = resolver.resolve_path(res_spec["figure"])
            if rp.is_file():
                res_fig = rp
            else:
                resolver.errors.append(f"{where}: result figure not found: {res_spec['figure']}")
        res_chart = None
        if res_spec.get("chart"):
            if res_fig:
                resolver.errors.append(f"{where}: result has both `figure` and `chart`; use one")
            else:
                try:
                    cctx = CH.Ctx(resolver, analysis_dir, rows, STATUS_EDGE, list(c.get("commands", [])), where,
                                  limit_source=row_limit_source_text)
                    res_chart = CH.build_chart(res_spec["chart"], cctx, fig_dir / f"chart_{cid}.png")
                    res_fig = Path(res_chart["file"])
                except CH.ChartError as exc:
                    resolver.errors.append(f"{where}: chart: {exc}")
        res_em = bool(res_spec.get("em"))
        if res_spec.get("em"):
            if res_fig:
                resolver.errors.append(f"{where}: result has an `em` figure and another figure or chart; use one")
            else:
                rv = _resolve_visual(dict(res_spec["em"], type="em"), analysis_dir, resolver, fig_dir, cid, suffix="_r")
                if rv:
                    res_fig = rv["png"]
        res_table = load_table(res_spec["table"], resolver, f"{where}.result.table") if res_spec.get("table") else None

        # Netlists (.cir files)
        netlist_text = None
        netlist_paths: list[Path] = []
        netlist_files = c.get("netlists") or ([c["netlist"]] if c.get("netlist") else [])
        if netlist_files:
            chunks = []
            for nf in netlist_files:
                np_ = resolver.resolve_path(nf)
                if np_.is_file():
                    netlist_paths.append(np_)
                    chunks.append(f"* --- {nf} ---\n" + np_.read_text())
                else:
                    resolver.errors.append(f"{where}: netlist not found: {nf}")
            if chunks:
                netlist_text = "\n\n".join(chunks)

        # Commands & tool launchers
        cmds = [resolver.expand(x, where) for x in c.get("commands", [])]
        open_tool = resolver.expand(c.get("open_tool", ""), where)

        # Auto-merge findings from card + its coverage rows
        card_rows = list(c.get("rows", []))
        fids: list[str] = []
        for fid in c.get("findings", []):
            if str(fid) not in fids:
                fids.append(str(fid))
        for rid in card_rows:
            if rid in rows and rows[rid].spec.get("finding"):
                fid = str(rows[rid].spec["finding"])
                if fid not in fids:
                    fids.append(fid)
        findings_resolved = []
        for fid in fids:
            fobj = findings_reg.get(fid)
            findings_resolved.append(
                dict(
                    id=fid,
                    what=fobj["what"] if fobj else "(not found in spec/findings.yaml)",
                    severity=fobj.get("severity", "") if fobj else "",
                    status=fobj.get("status", "") if fobj else "",
                    known=bool(fobj),
                )
            )

        # Per-row verdicts
        row_verdicts = {}
        for rid in card_rows:
            if rid in rows:
                for ref_kind, ref in _row_refs(rows[rid].spec):
                    if ref_kind == "fact":
                        resolver.note_read(analysis_dir / "build" / "facts.json", "fact")
                    else:
                        rp = resolver.resolve_path(ref.split("#", 1)[0])
                        if rp.is_file():
                            resolver.note_read(rp)
                row_verdicts[rid] = verdict(rows[rid], datasheets, c.get("case_labels"),
                                            resolver.expand(str((c.get("row_lead") or {}).get(rid, "")), where))
            else:
                resolver.errors.append(f"{where}: unknown coverage row '{rid}'")

        # Optional LaTeX equations attached to the card (independent of visual/visual2)
        eq_list = [resolver.expand(e, f"{where}.equations") for e in c.get("equations", []) or []]
        eq_png = None
        if eq_list:
            eq_vis = VIS.draw_formula(fig_dir / f"eq_{cid}.png", "Governing Equations", eq_list, [], width=5.8)
            eq_png = eq_vis.get("png")

        cards.append(
            dict(
                id=cid,
                short=resolver.expand(c.get("short") or c.get("title") or cid, where),
                kind=kind,
                title=resolver.expand(c.get("title", cid), where),
                outside=bool(c.get("outside", False)),
                rows=card_rows,
                raised_by=list(c.get("raised_by", [])),
                question=resolver.expand(c.get("question", ""), where),
                visual=vis1,
                visual2=vis2,
                visual_note=resolver.expand(c.get("visual_note", ""), where),
                equations=eq_list,
                equations_png=eq_png,
                model=resolver.expand(c.get("model", ""), where),
                inputs=inputs_norm,
                corners=corners_norm,
                corner_table=corner_table,
                commands=cmds,
                open_tool=open_tool,
                netlist=netlist_text,
                netlist_paths=netlist_paths,
                result_chart_spec=bool(res_spec.get("chart")),
                result_em=res_em,
                result_figure=res_fig,
                result_chart=res_chart,
                result_table=res_table,
                result_note=resolver.expand(res_spec.get("note", ""), where),
                moved=resolver.expand(c.get("moved", ""), where),
                dd_verdict=resolver.expand(c.get("dd_verdict", ""), where),
                changes=resolver.expand(c.get("changes", ""), where),
                next_step=resolver.expand(c.get("next_step", ""), where),
                case_labels={k: resolver.expand(str(v), where) for k, v in (c.get("case_labels") or {}).items()},
                row_lead={k: resolver.expand(str(v), where) for k, v in (c.get("row_lead") or {}).items()},
                row_next_steps={
                    str(k): resolver.expand(v, f"{where}.row_next_steps.{k}")
                    for k, v in (c.get("row_next_steps") or {}).items()
                },
                row_no_follow={
                    str(k): resolver.expand(v, f"{where}.row_no_follow.{k}")
                    for k, v in (c.get("row_no_follow") or {}).items()
                },
                findings=findings_resolved,
                deep=c.get("deep"),
                no_follow=resolver.expand(c.get("no_follow", ""), where),
                verdicts=row_verdicts,
            )
        )

    resolver.current = ""
    # Groups for overview map (auto-derive from cards if omitted)
    groups = raw.get("groups") or []
    if not groups:
        groups = [
            dict(name=c["short"], rows=c["rows"], outside=c["outside"])
            for c in cards
            if c["rows"]
        ]

    # Optional scope & system context
    ctx_raw = raw.get("context") or {}
    ctx_fig = None
    if ctx_raw.get("system_figure"):
        cfp = resolver.resolve_path(ctx_raw["system_figure"])
        if cfp.is_file():
            ctx_fig = cfp
        else:
            resolver.errors.append(f"context.system_figure not found: {ctx_raw['system_figure']}")
    context = dict(
        in_scope=resolver.expand(ctx_raw.get("in_scope", ""), "context.in_scope"),
        out_of_scope=resolver.expand(ctx_raw.get("out_of_scope", ""), "context.out_of_scope"),
        conditions=[resolver.expand(x, "context.conditions") for x in ctx_raw.get("conditions", [])],
        system_figure=ctx_fig,
        system_caption=resolver.expand(ctx_raw.get("system_caption", ""), "context.system_caption"),
    ) if ctx_raw else None

    # Decisions and proposed changes: finding ids resolved against the register (or inline entries)
    extra_texts: list[tuple[str, Any, list[str]]] = []
    proposed_changes = build_register_table(raw.get("proposed_changes", []), "proposed_change", findings_reg, resolver,
                                            "proposed_changes", extra_texts)
    for ch in proposed_changes:
        ch["impact"] = ch.get("cost", "")
        ch["finding"] = ", ".join(ch["findings"])
    decisions = build_register_table(raw.get("decisions", []), "decision", findings_reg, resolver, "decisions", extra_texts)

    # Deep-dive recommendations: trace every kind: deep_dive card back to its raised_by rows & findings
    deep_recommendations: list[dict[str, Any]] = []
    dd_by_row: dict[str, dict[str, Any]] = {}
    dd_by_finding: dict[str, dict[str, Any]] = {}
    for c in cards:
        if c["kind"] != "deep_dive":
            continue
        f_ids = [f["id"] for f in c["findings"]]
        rec = dict(
            card_id=c["id"],
            short=c["short"],
            title=c["title"],
            raised_by=list(c["raised_by"]),
            raised_labels=[short_labels.get(r, r) for r in c["raised_by"]],
            findings=f_ids,
            verdict=c["dd_verdict"] or c["next_step"] or c["changes"] or "",
            next_step=c["next_step"] or c["changes"] or "",
            moved=c["moved"] or "",
            changes=c["changes"] or "",
        )
        deep_recommendations.append(rec)
        for rid in c["raised_by"]:
            dd_by_row[rid] = rec
        for fid in f_ids:
            dd_by_finding.setdefault(fid, rec)

    # Attention items: every flagged Gap / Marginal / Decision-needed row across core cards (severity A first, then by status)
    attention_statuses = {"Gap", "Above reference floor", "Below reference minimum", "Marginal", "Decision needed", "Not checked yet"}
    attention_items: list[dict[str, Any]] = []
    for c in cards:
        if c["outside"]:
            continue
        for rid in c["rows"]:
            if rid not in rows:
                continue
            r = rows[rid]
            if r.status not in attention_statuses and not getattr(r, "flagged", False):
                continue
            u = row_unit(r)
            worst_txt = f"{r.worst.text} {u}".strip() if r.worst else (f"{r.typ.text} {u}".strip() if r.typ else "-")
            f_str = str(r.spec.get("finding") or (", ".join(f["id"] for f in c["findings"]) or "—"))
            sev_a = any((findings_reg.get(x) or {}).get("severity") == "A" for x in re.split(r"[,\s]+", f_str) if x)
            traced_dd = dd_by_row.get(rid) or dd_by_finding.get(f_str)
            row_override_ns = (c.get("row_next_steps") or {}).get(rid)
            resolved_ns = (
                row_override_ns
                if row_override_ns is not None
                else (traced_dd["next_step"] if (traced_dd and rid in dd_by_row) else (c["next_step"] or c["changes"] or ""))
            )
            sevs = {x: str((findings_reg.get(x) or {}).get("severity") or "") for x in finding_ids(f_str)}
            attention_items.append(
                dict(
                    severities=sevs,
                    row_id=rid,
                    label=short_labels.get(rid, rid),
                    what=r.spec.get("what", ""),
                    card_id=c["id"],
                    card_short=c["short"],
                    status=r.status,
                    worst=worst_txt,
                    limit=CH.limit_text(r),
                    margin=margin_text(r),
                    cases=(" / ".join(f"{w_} {n_.text} {u}".strip() for w_, n_ in
                                      ((_case_words(c.get("case_labels"))[1], r.worst), (_case_words(c.get("case_labels"))[0], r.typ)) if n_)
                           if c.get("case_labels") and r.worst and r.typ else ""),
                    lead=str((c.get("row_lead") or {}).get(rid, "")),
                    finding=f_str,
                    severity_a=sev_a,
                    deep_dive_id=traced_dd["card_id"] if traced_dd else "",
                    deep_dive_short=traced_dd["short"] if traced_dd else "",
                    next_step=resolved_ns,
                )
            )
    attention_items.sort(key=attention_key)

    bundle = dict(
        source_yaml=str(cards_yaml),
        analysis_dir=str(analysis_dir),
        analysis_name=analysis_dir.name,
        title=resolver.expand(raw.get("title", analysis_dir.name), "title"),
        subtitle=resolver.expand(raw.get("subtitle", "Prepared by: David Hunt"), "subtitle"),
        summary=resolver.expand(raw.get("summary", ""), "summary"),
        slice_only=bool(raw.get("slice_only", False)),
        context=context,
        proposed_changes=proposed_changes,
        groups=groups,
        short_labels=short_labels,
        conclusions=[resolver.expand(x, "conclusions") for x in raw.get("conclusions", [])],
        decisions=decisions,
        attention_items=attention_items,
        deep_recommendations=deep_recommendations,
        cards=cards,
        rows=rows,
        coverage=sv_all,
        datasheets=datasheets,
        findings_reg=findings_reg,
        resolver_errors=resolver.errors,
        data_reads={str(p): {k: sorted(v) for k, v in kinds.items()} for p, kinds in resolver.reads.items()},
        warnings=resolver.warnings,
        typed_number_warnings=NUM.typed_numbers(raw, extra_texts),
        strict_numbers=False,
    )
    bundle["strict_numbers"] = strict_numbers
    bundle["strict_freshness"] = strict_freshness
    bundle["literal_warnings"] = NUM.literal_warnings(raw, rows, extra_texts, unit_of=row_unit)
    bundle["warnings"] = list(bundle["warnings"]) + bundle["literal_warnings"]
    bundle["validation_errors"] = validate(bundle)
    if freshness:
        from . import checks as CHK
        errs, warns = CHK.freshness(bundle)
        bundle["validation_errors"] += errs
        bundle["warnings"] += warns
    return bundle


CARD_KINDS = ("survey", "deep_dive", "table")

# PLAN.md §3 Mandatory-Depth / Bench-Required Topics: may NEVER be closed via Breadth no_follow / row_no_follow
MANDATORY_DEPTH_FINDINGS = frozenset({
    "P2", "P18", "P36",          # buck & LDO loop stability
    "R2", "N2",                  # PLL loop filter stability
    "P4", "P22",                 # 12 V hot-plug transient
    "R4", "R5", "R7", "R15", "I9",  # RF matching & TX-to-RX isolation
})


def validate(bundle: dict) -> list[str]:
    """Validate bundle completeness, provenance, anti-drift guards, and linkage for agent-based reviewers."""
    errs = list(bundle.get("resolver_errors", []))
    if bundle.get("strict_numbers"):
        errs += [f"typed number '{w['text']}' in {w['where']} (use a template, or list it in `literal:`)"
                 for w in bundle.get("typed_number_warnings", [])]
    rows = bundle["rows"]
    cards = bundle["cards"]
    card_ids = {c["id"] for c in cards}
    pc_finding_ids = {
        str(fid)
        for ch in bundle.get("proposed_changes", [])
        for fid in (ch.get("findings") or [])
    }

    seen_rows: dict[str, str] = {}
    raised_rows: set[str] = set()

    seen_ids: set[str] = set()
    for c in cards:
        cid = c["id"]
        if cid in seen_ids:
            errs.append(f"duplicate card id '{cid}' (ids are links and must be unique)")
        seen_ids.add(cid)
        if c["kind"] not in CARD_KINDS:
            errs.append(f"card '{cid}': unknown kind '{c['kind']}' (use one of {', '.join(CARD_KINDS)})")
        elif c["kind"] == "deep_dive" and c["rows"]:
            errs.append(f"card '{cid}': a deep_dive has no `rows:` (use `raised_by:`); rows belong on a survey or table card")
        if c["kind"] in ("survey", "table"):
            for rid in c["rows"]:
                if rid not in rows:
                    continue
                if rid in seen_rows:
                    errs.append(f"row '{rid}' appears on multiple cards ('{seen_rows[rid]}' and '{cid}')")
                seen_rows[rid] = cid
            # Anti-drift check 1: multi-finding card should provide row_next_steps:
            card_row_fids = {
                str(rows[rid].spec["finding"])
                for rid in c["rows"]
                if rid in rows and rows[rid].spec.get("finding")
            }
            all_card_fids = card_row_fids | {f["id"] for f in c["findings"]}
            if len(all_card_fids) > 1 and not c.get("row_next_steps"):
                errs.append(
                    f"card '{cid}' spans multiple distinct finding IDs ({', '.join(sorted(all_card_fids))}) "
                    "without `row_next_steps:` per-row overrides"
                )
        if c["kind"] == "deep_dive":
            for rid in c["raised_by"]:
                if rid not in rows:
                    errs.append(f"deep dive '{cid}': unknown raised_by row '{rid}'")
                else:
                    raised_rows.add(rid)
            # Anti-drift check 2: every deep_dive card's finding ID must appear in proposed_changes:
            for f in c["findings"]:
                if f["id"] not in pc_finding_ids:
                    errs.append(
                        f"deep dive '{cid}': finding '{f['id']}' is missing from top-level `proposed_changes:`"
                    )
        # Validate row_no_follow keys & forbid no_follow / row_no_follow on mandatory-depth findings at Breadth
        rnf = c.get("row_no_follow") or {}
        for rid in rnf:
            if rid not in c["rows"]:
                errs.append(f"card '{cid}': row_no_follow key '{rid}' is not in this card's rows")
        if c["kind"] != "deep_dive":
            if c.get("no_follow"):
                nf_fids = {f["id"] for f in c["findings"]} | {
                    str(rows[rid].spec["finding"])
                    for rid in c["rows"]
                    if rid in rows and rows[rid].spec.get("finding")
                }
                bad_md = sorted(nf_fids & MANDATORY_DEPTH_FINDINGS)
                if bad_md:
                    errs.append(
                        f"card '{cid}': `no_follow:` is forbidden on mandatory-depth finding ID(s) {', '.join(bad_md)} "
                        "(PLAN.md §3 — must enter Step 5 Depth or receive explicit verify_on_bringup disposition)"
                    )
            for rid, nf_txt in rnf.items():
                if not nf_txt:
                    continue
                rfids: set[str] = set()
                if rid in rows and rows[rid].spec.get("finding"):
                    rfids.add(str(rows[rid].spec["finding"]))
                elif len(c["findings"]) == 1:
                    rfids.add(c["findings"][0]["id"])
                bad_md = sorted(rfids & MANDATORY_DEPTH_FINDINGS)
                if bad_md:
                    errs.append(
                        f"card '{cid}' row '{rid}': `row_no_follow:` is forbidden on mandatory-depth finding ID(s) "
                        f"{', '.join(bad_md)} (PLAN.md §3)"
                    )
        if c.get("deep") and c["deep"] not in card_ids:
            errs.append(f"card '{cid}': deep link '{c['deep']}' does not match any card id")
        if re.search(r"assumptions?\s*[:\-–—=]?\s*(are\s+)?(none|nil|n/a|no assumptions)\b", c.get("visual_note") or "", re.I):
            vs = [v for v in (c.get("visual"), c.get("visual2")) if v and (v.get("type") == "asc" or v.get("board"))]
            listed = sorted({n for v in vs for n in v.get("assumed", [])})
            if listed:
                errs.append(f"card '{cid}': visual_note says the assumptions are none, but the diagram lists assumptions "
                            f"({', '.join(listed[:6])}{' ...' if len(listed) > 6 else ''}); the generated diagram note is the record")
        for f in c["findings"]:
            if not f["known"]:
                errs.append(f"card '{cid}': finding '{f['id']}' not in spec/findings.yaml")
        for inp in c["inputs"]:
            if inp["sheet"] and not inp["sheet"]["known"]:
                errs.append(f"card '{cid}': datasheet '{inp['sheet']['id']}' not in datasheets/manifest.yaml")

    if not bundle["slice_only"]:
        missing = sorted(set(rows.keys()) - set(seen_rows.keys()))
        if missing:
            errs.append(f"{len(missing)} coverage.yaml row(s) not assigned to any card: {', '.join(missing[:10])}")

    # Check flagged rows in covered slice have a deep dive, finding, or explicit no_follow / row_no_follow
    card_by_id = {c["id"]: c for c in cards}
    for rid, cid in seen_rows.items():
        r = rows[rid]
        if getattr(r, "flagged", False):
            c = card_by_id[cid]
            has_dd = rid in raised_rows or bool(c.get("deep"))
            has_finding = bool(r.spec.get("finding")) or bool(c["findings"])
            has_nf = bool(c.get("no_follow")) or bool((c.get("row_no_follow") or {}).get(rid))
            if not (has_dd or has_finding or has_nf):
                errs.append(f"flagged row '{rid}' on card '{cid}' has no deep dive, finding, or no_follow")

    return errs


def audit_summary(bundle: dict) -> dict:
    """Emit a compact, machine-readable JSON audit summary for agent reviewers."""
    rows = bundle["rows"]
    covered_ids = [rid for c in bundle["cards"] for rid in c["rows"] if rid in rows]
    core_ids = [rid for c in bundle["cards"] if not c["outside"] for rid in c["rows"] if rid in rows]
    counts: dict[str, int] = {}
    for rid in core_ids:
        st = rows[rid].status
        counts[st] = counts.get(st, 0) + 1

    row_records = []
    card_of = {rid: c["id"] for c in bundle["cards"] for rid in c["rows"]}
    for rid in covered_ids:
        r = rows[rid]
        row_records.append(
            dict(
                id=rid,
                card=card_of.get(rid),
                what=r.spec.get("what", ""),
                members=r.members_text(),
                method=r.method,
                unit=row_unit(r),
                typ=r.typ.value if r.typ else None,
                worst=r.worst.value if r.worst else None,
                corner=(r.spec.get("result") or {}).get("corner", ""),
                limit=CH.limit_text(r),
                margin=r.margin,
                margin_rel_pct=r.margin_rel,
                uncertainty=r.uncertainty.value if r.uncertainty else None,
                status=r.status,
                flagged=bool(getattr(r, "flagged", False)),
                finding=r.spec.get("finding"),
            )
        )

    card_records = [
        dict(
            id=c["id"],
            kind=c["kind"],
            title=c["title"],
            rows=c["rows"],
            raised_by=c["raised_by"],
            findings=[f["id"] for f in c["findings"]],
            moved=c["moved"] or None,
            dd_verdict=c["dd_verdict"] or None,
            next_step=c["next_step"] or None,
            has_result_figure=bool(c["result_figure"]),
            chart=c.get("result_chart"),
            has_result_table=bool(c["result_table"]),
            deep=c["deep"],
        )
        for c in bundle["cards"]
    ]

    return dict(
        analysis=bundle["analysis_name"],
        title=bundle["title"],
        slice_only=bundle["slice_only"],
        total_coverage_rows=len(rows),
        covered_rows=len(covered_ids),
        core_rows=len(core_ids),
        status_counts=counts,
        decisions=bundle["decisions"],
        attention_items=bundle.get("attention_items", []),
        deep_recommendations=bundle.get("deep_recommendations", []),
        proposed_changes=bundle["proposed_changes"],
        validation_errors=bundle["validation_errors"],
        typed_number_warnings=bundle.get("typed_number_warnings", []),
        rows=row_records,
        cards=card_records,
    )


def svg_problems(bundle: dict) -> list[str]:
    """One message per SVG image file the cards use. The HTML inlines an SVG; the PPTX and the PDF of the Markdown report take
    raster images only, so each message names the card and the file and says to convert it."""
    out: list[str] = []

    def add(where: str, f) -> None:
        if f and Path(f).suffix.lower() == ".svg":
            out.append(f"{where}: {Path(f).name} is an SVG, which the PPTX and the report PDF cannot embed; convert it to PNG "
                       f"and point the card at the PNG")

    for c in bundle["cards"]:
        if not c.get("result_chart"):
            add(f"card '{c['id']}' result.figure", c.get("result_figure"))
        for k in ("visual", "visual2"):
            v = c.get(k)
            if v and v.get("type") in ("image", "kicad"):
                add(f"card '{c['id']}' {k}", v.get("file"))
    add("context.system_figure", (bundle.get("context") or {}).get("system_figure"))
    return out
