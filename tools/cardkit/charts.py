"""Built-in result charts of cardkit: a card's `result.chart` is drawn from data, so most cards need no plotting code.

    result:
      chart:
        type: waveform | bars | bode | xy     (or `panels: [ {type: ...}, ... ]` to put several side by side)
        title: ...

All numbers on a chart come from data (coverage rows, sim JSON or CSV, a stored LTspice `.raw`); the manifest holds only
labels. Every type draws limit lines labelled with their value and source, and marks and labels the typical and the worst
case with their values. The keys of each type are documented in MANUAL.md ("Built-in charts"); `build_chart()` returns the
numbers it marked so the audit JSON and the tests can compare them with the data.
"""
from __future__ import annotations

import ast
import csv
import math
import re
import textwrap
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.transforms import Bbox  # noqa: E402

from . import expr as EX  # noqa: E402
from . import ltraw  # noqa: E402
from . import report_checks as RC  # noqa: E402

TYP_C, WORST_C, GREY_C, LIM_C, REF_C, ALT_C = "#1a5fb4", "#c01c28", "#b8bec7", "#333333", "#7a4b00", "#26a269"
ROLE_COLOUR = {"typical": TYP_C, "worst": WORST_C, "neutral": GREY_C, "other": ALT_C, "reference": REF_C}
PALETTE = ["#1a5fb4", "#c01c28", "#26a269", "#c05a00", "#6a3d9a", "#0b2a5b", "#8a6d00", "#5f6b7a"]
FS = 9


class ChartError(Exception):
    """A chart cannot be drawn from its spec or data; the message is a validation error of the card."""


# ------------------------------------------------------------------------------------------------ small helpers
def _f(x: Any, what: str = "number") -> float:
    try:
        return float(x)
    except (TypeError, ValueError) as exc:
        raise ChartError(f"{what}: {x!r} is not a number") from exc


def _style(ax) -> None:
    ax.grid(True, color="#e3e6ea", lw=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=FS)


def _num_text(v: float, fmt: str = ".3g") -> str:
    t = format(v, fmt)
    return "0" if re.fullmatch(r"-0\.?0*", t) else t


def limit_num(n: Any) -> str:
    """A limit as text, one rule for every row: the value without trailing zeros ("50", "7.3", "-10"), not the digits of the row
    that happens to carry it (which printed the same 50 ms limit as 50.00 on one row and 50.0 on the next)."""
    if n is None:
        return ""
    t = f"{float(f'{float(n.value):.5g}'):g}"          # five significant digits, no trailing zeros
    return "0" if t in ("-0", "0") else t


def limit_text(row: Any) -> str:
    """The limit of a coverage row as `coverage.limit_text` words it, with `limit_num` numbers."""
    lim = row.spec.get("limit") or {}
    if not lim:
        return ""
    u = row.spec.get("unit", "")
    word = "reference " if lim.get("role") == "reference" else ""
    if lim["type"] == "band":
        return f"{word}{limit_num(row.lo)} to {limit_num(row.hi)} {u}".strip()
    return f"{word}{'at least' if lim['type'] == 'min' else 'at most'} {limit_num(row.limit)} {u}".strip()


def _wrap(s: str, n: int = 46) -> str:
    return "\n".join(textwrap.fill(p, n) for p in str(s).split("\n"))


def _eng_hz(f: float) -> str:
    for scale, u in ((1e9, "GHz"), (1e6, "MHz"), (1e3, "kHz")):
        if abs(f) >= scale:
            return f"{f / scale:.3g} {u}"
    return f"{f:.3g} Hz"


def _colour(c: Any, i: int = 0) -> str:
    if c in ROLE_COLOUR:
        return ROLE_COLOUR[c]
    if isinstance(c, str) and c:
        return c
    return PALETTE[i % len(PALETTE)]


def _axis(spec: Any) -> dict:
    """Axis spec {label, unit, scale, range, log}; a bare string is the label."""
    a = dict(spec) if isinstance(spec, dict) else ({"label": spec} if isinstance(spec, str) else {})
    a["scale"] = _f(a.get("scale", 1.0), "axis scale")
    return a


def _axlabel(ctx: "Ctx", a: dict, default: str = "") -> str:
    lab = ctx.text(a.get("label", default))
    u = a.get("unit")
    if u and f"({u})" not in lab:
        lab = f"{lab} ({u})" if lab else f"({u})"
    return lab


# ------------------------------------------------------------------------------------------------ context
class Ctx:
    """What a chart needs from the card: the resolver, the coverage rows, the analysis folder and the status colours."""

    def __init__(self, resolver, analysis_dir: Path, rows: dict, status_edge: dict, commands: list[str], where: str,
                 limit_source=None):
        self.res = resolver
        self.adir = Path(analysis_dir)
        self.rows = rows
        self.status_edge = status_edge
        self.commands = commands
        self.where = where
        self.limit_source = limit_source or (lambda r: "")
        self._raw: dict[Path, dict] = {}
        self._tables: dict[Path, dict] = {}

    # ---- text
    def text(self, s: Any) -> str:
        return self.res.expand(s, self.where) if s else ""

    def label(self, template: Any, **vals: Any) -> str:
        """Expand templates, then fill the `{v:.1f}`-style placeholders of a mark label with the plotted values."""
        t = self.text(template)
        try:
            return t.format(**vals)
        except (KeyError, IndexError, ValueError) as exc:
            raise ChartError(f"label {template!r}: cannot fill {exc} (placeholders: {', '.join(sorted(vals))})") from exc

    # ---- files
    def path(self, rel: str) -> Path:
        return self.res.resolve_path(rel)

    def table(self, source: str) -> dict[str, list]:
        """A CSV (header row), a JSON dict of lists or a JSON list of dicts as {column: [values]}."""
        p = self.path(source)
        if p not in self._tables:
            if not p.is_file():
                raise ChartError(f"data file not found: {source}")
            if p.suffix.lower() == ".csv":
                self.res.note_read(p, "csv")
                with p.open(newline="") as fh:
                    recs = list(csv.DictReader(fh))
                cols: dict[str, list] = {k: [] for k in (recs[0] if recs else {})}
                for rec in recs:
                    for k, v in rec.items():
                        try:
                            cols[k].append(float(v))
                        except (TypeError, ValueError):
                            cols[k].append(v)
            else:
                obj = self.res.load_data_file(source)
                if isinstance(obj, list):
                    cols = {k: [r.get(k) for r in obj] for k in (obj[0] if obj else {})}
                elif isinstance(obj, dict):
                    cols = {k: v for k, v in obj.items() if isinstance(v, list)}
                else:
                    raise ChartError(f"{source}: not a table")
            self._tables[p] = cols
        return self._tables[p]

    def column(self, source: str, col: str) -> list:
        t = self.table(source)
        if col not in t:
            raise ChartError(f"{source}: no column '{col}' (columns: {', '.join(map(str, t))})")
        return t[col]

    # ---- references
    def _data(self, spec: str):
        if "#" not in spec:
            return self.res.load_data_file(spec)
        file_part, key = spec.split("#", 1)
        parts = key.split(".")
        if "*" not in parts:
            return self.res.lookup_data(spec)
        i = parts.index("*")
        head = ".".join(parts[:i])
        base = self.res.lookup_data(f"{file_part}#{head}") if head else self.res.load_data_file(file_part)
        items = base if isinstance(base, list) else list(base.values())
        out = []
        for it in items:
            for tok in parts[i + 1:]:
                it = it[int(tok)] if isinstance(it, list) else it[tok]
            out.append(it)
        return out

    def ref(self, r: Any, what: str = "value"):
        """Resolve a data reference to a number or a list. Forms: `"file.json#a.b"`, `{data: file#a.b.*.c}`,
        `{data: file#rows, where: {k: v}, field: f}` (a column of a list of records, optionally `match`ed to other
        lists by key), `{row: id.field}`, `{fact: name}`, `{expr: "..."}`, `{csv: file, col: c}`, `{cir: file, param: p}`;
        any of them with `scale:` and `index:`."""
        if isinstance(r, str):
            r = {"data": r}
        if not isinstance(r, dict):
            raise ChartError(f"{what}: expected a data reference, got {r!r} (numbers on a chart come from data)")
        try:
            if "data" in r and "field" in r:
                v = self._records(r)
            elif "data" in r:
                v = self._data(str(r["data"]))
            elif "row" in r:
                v = self.res.row_number(str(r["row"]))
            elif "fact" in r:
                self.res.note_read(self.res.analysis_dir / "build" / "facts.json", "fact")
                v = float(self.res.facts[str(r["fact"])])
            elif "expr" in r:
                v = EX.evaluate(str(r["expr"]), self.res.access)
            elif "csv" in r or "source" in r:
                v = self.column(str(r.get("csv") or r["source"]), str(r["col"]))
            elif "cir" in r:
                tabs = ltraw.cir_case_tables(self.path(str(r["cir"])))
                if r.get("param") in tabs:
                    v = tabs[r["param"]]
                else:
                    v = ltraw.cir_param_value(self.path(str(r["cir"])), str(r.get("param")))
            else:
                raise ChartError(f"{what}: {r!r} is not a data reference (data, row, fact, expr, csv, cir)")
        except ChartError:
            raise
        except Exception as exc:
            raise ChartError(f"{what}: cannot resolve {r!r}: {exc}") from exc
        if "index" in r:
            v = v[int(r["index"])]
        if r.get("scale") is not None:
            s = _f(r["scale"], f"{what} scale")
            v = [x * s for x in v] if isinstance(v, list) else v * s
        if r.get("offset") is not None:
            o = _f(r["offset"], f"{what} offset")
            v = [x + o for x in v] if isinstance(v, list) else v + o
        return v

    def _records(self, r: dict) -> list:
        recs = self._data(str(r["data"]))
        if isinstance(recs, dict):
            recs = list(recs.values())
        for k, want in (r.get("where") or {}).items():
            recs = [x for x in recs if (x.get(k) in want if isinstance(want, list) else x.get(k) == want)]
        field = r["field"]
        match = r.get("match")
        if not match:
            return [x[field] for x in recs]
        keys = {k: self.ref(v, f"match {k}") for k, v in match.items()}
        n = len(next(iter(keys.values())))
        out = []
        for i in range(n):
            hit = [x for x in recs if all(math.isclose(float(x[k]), float(keys[k][i]), rel_tol=1e-6, abs_tol=1e-9) for k in keys)]
            if len(hit) != 1:
                raise ChartError(f"{r['data']}: {len(hit)} records match {({k: keys[k][i] for k in keys})}, need exactly one")
            out.append(hit[0][field])
        return out

    def numbers(self, r: Any, what: str = "values") -> list[float]:
        v = self.ref(r, what)
        return [_f(x, what) for x in (v if isinstance(v, list) else [v])]

    def number(self, r: Any, what: str = "value") -> float:
        v = self.ref(r, what)
        if isinstance(v, list):
            raise ChartError(f"{what}: {r!r} is a list, a single number is needed")
        return _f(v, what)

    # ---- limits
    def limits(self, specs: Any, axis: str = "y", scale: float = 1.0, default_axis: str = "y") -> list[dict]:
        """Limit lines from `limit:` / `limits:` entries: `{row: id}` (the limit of a coverage row; a band gives two lines),
        or `{value: <ref>, label: ..., source: ...}`. A label may use `{v:.1f}`, `{unit}` and `{src}`."""
        if not specs:
            return []
        out = []
        for sp in (specs if isinstance(specs, list) else [specs]):
            if isinstance(sp, str):
                sp = {"value": sp}
            if sp.get("axis", default_axis) != axis:
                continue
            sc = _f(sp.get("scale", scale), "limit scale")
            colour = _colour(sp["colour"]) if sp.get("colour") else LIM_C
            ls = {"dotted": ":", "dashed": "--", "solid": "-"}.get(sp.get("style", "dashed"), "--")
            if "row" in sp:
                rid = str(sp["row"])
                if rid not in self.rows:
                    raise ChartError(f"limit: unknown coverage row '{rid}'")
                r = self.rows[rid]
                unit = str(r.spec.get("unit", ""))
                src = self.limit_source(r)
                kind = (r.spec.get("limit") or {}).get("kind", "limit")
                lines = []
                if r.limit is not None:
                    lines.append((r.limit.value, limit_num(r.limit), kind))
                elif r.lo is not None and r.hi is not None:
                    lines += [(r.lo.value, limit_num(r.lo), f"{kind}, low"), (r.hi.value, limit_num(r.hi), f"{kind}, high")]
                elif sp.get("optional"):
                    continue
                else:
                    raise ChartError(f"limit: row '{rid}' has no limit")
                for val, txt, kd in lines:
                    lab = (self.label(sp["label"], v=val * sc, unit=unit, src=src, text=txt) if sp.get("label")
                           else f"{kd}: {txt} {unit}".rstrip() + (f" ({src})" if src else ""))
                    out.append(dict(value=val * sc, label=lab, source=src or f"row {rid}", colour=colour, ls=ls, row=rid))
            else:
                ref = sp.get("value", sp.get("data"))
                if ref is None:
                    raise ChartError(f"limit {sp!r}: give `row:` or `value:`")
                val = self.number(ref, "limit value") * sc
                src = self.text(sp.get("source", ""))
                lab = self.label(sp["label"], v=val, src=src, unit=sp.get("unit", "")) if sp.get("label") else f"limit {val:.3g}"
                out.append(dict(value=val, label=lab, source=src or (ref if isinstance(ref, str) else str(ref.get("data", ref))
                                                                         if isinstance(ref, dict) else ""),
                                colour=colour, ls=ls))
        return out

    # ---- raw / samples
    def raw(self, rel: str, cir: str | None, rerun: str | None) -> tuple[dict, dict]:
        p = self.path(rel)
        if not p.is_file():
            hint = rerun or (self.commands[0] if self.commands else "the analysis's simulation script")
            raise ChartError(f"raw file not found: {rel} (raw files are gitignored under build/); rerun: {hint}")
        info = dict(file=str(rel), state="unchecked", message="")
        cirp = self.path(cir) if cir else self.adir / "sim" / f"{p.stem}.cir"
        info["state"], info["message"] = ltraw.check_against_cir(p, cirp)
        if info["state"] == "mismatch":
            raise ChartError(info["message"])
        if p not in self._raw:
            self._raw[p] = ltraw.read_raw(p)
        return self._raw[p], info

    def status_colour(self, status: str) -> str:
        return self.status_edge.get(status, GREY_C)


def eval_trace(expr: str, arrays: dict[str, np.ndarray]) -> np.ndarray:
    """Evaluate a trace expression such as `V(out)`, `-V(out)/V(fbx)` or `V(a)-V(b)` over the arrays of one step."""
    lowered = {k.lower(): k for k in arrays}

    def get(name: str) -> np.ndarray:
        k = name if name in arrays else lowered.get(name.lower())
        if k is None:
            raise ChartError(f"trace '{name}' is not in the raw file (has {', '.join(list(arrays)[:12])} ...)")
        return arrays[k]

    def walk(n: ast.AST):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.Name):
            return get(n.id)
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id.upper() in ("V", "I") and len(n.args) == 1
                and isinstance(n.args[0], ast.Name)):
            return get(f"{n.func.id.upper()}({n.args[0].id})")
        if isinstance(n, ast.BinOp) and type(n.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
            a, b = walk(n.left), walk(n.right)
            return {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b, ast.Div: lambda: a / b}[type(n.op)]()
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = walk(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        raise ChartError(f"trace expression '{expr}': '{ast.unparse(n)}' is not allowed (V(x), I(x), + - * /, numbers)")

    try:
        return np.asarray(walk(ast.parse(expr.strip(), mode="eval")))
    except SyntaxError as exc:
        raise ChartError(f"trace expression '{expr}' does not parse") from exc


def _step_label(ctx: Ctx, sl: Any, n_steps: int) -> list[str]:
    """Per-step legend labels: a list, or {cir: file, template: 'case {n}: x {ktr*1e9:.1f}'} over the case tables."""
    if not sl:
        return [f"step {i + 1}" for i in range(n_steps)]
    if isinstance(sl, list):
        return [ctx.text(s) for s in sl]
    tabs = ltraw.cir_case_tables(ctx.path(str(sl["cir"])))
    tmpl = ctx.text(sl["template"])
    out = []
    for i in range(n_steps):
        def sub(m: re.Match) -> str:
            body, fmt = m.group(1), m.group(2)
            e = re.sub(r"\b([A-Za-z_]\w*)\b", lambda t: f"fact({t.group(1)})" if t.group(1) in tabs or t.group(1) == "n" else t.group(0), body)
            val = EX.evaluate(e, lambda k, a: (i + 1) if a == "n" else tabs[a][i])
            return format(val, (fmt or ":.3g")[1:])
        out.append(re.sub(r"\{([^{}:]+)(:[^{}]*)?\}", sub, tmpl))
    return out


def _pick(ctx: Ctx, sp: Any, series: list[np.ndarray], n: int, what: str, allowed: list[int] | None = None) -> int | None:
    """The index of a step chosen by `sp`: an int, {index}, {rule: max_peak|min_dip|max_final|min_final|max_pp},
    {from: <ref list>, pick: argmax|argmin} or {cir: file, match: {param: "expr"}}. With `allowed` (the steps drawn), a rule or
    a `from` picks among those steps only."""
    if sp is None:
        return None
    ok = list(range(n)) if allowed is None else sorted(set(allowed))

    def best(scores, fn):
        return ok[int(fn([scores[i] for i in ok]))]
    if isinstance(sp, int):
        return sp % n
    if "index" in sp:
        return int(sp["index"]) % n
    if "rule" in sp:
        rule = sp["rule"]
        fn = {"max_peak": lambda a: np.max(a), "min_dip": lambda a: -np.min(a), "max_final": lambda a: a[-1],
              "min_final": lambda a: -a[-1], "max_pp": lambda a: np.ptp(a)}.get(rule)
        if fn is None:
            raise ChartError(f"{what}: unknown rule '{rule}' (max_peak, min_dip, max_final, min_final, max_pp)")
        return best([fn(a) for a in series], np.argmax)
    if "from" in sp:
        vals = ctx.numbers(sp["from"], f"{what} from")
        if len(vals) != n:
            raise ChartError(f"{what}: `from` has {len(vals)} values for {n} steps")
        return best(vals, np.argmax if sp.get("pick", "argmax") == "argmax" else np.argmin)
    if "cir" in sp:
        tabs = ltraw.cir_case_tables(ctx.path(str(sp["cir"])))
        want = {k: EX.evaluate(str(v), ctx.res.access) for k, v in (sp.get("match") or {}).items()}
        for i in range(n):
            if all(math.isclose(tabs[k][i], w, rel_tol=1e-6, abs_tol=1e-12) for k, w in want.items()):
                return i
        raise ChartError(f"{what}: no step of {sp['cir']} has {want}")
    raise ChartError(f"{what}: {sp!r} selects nothing (index, rule, from, cir)")


# ------------------------------------------------------------------------------------------------ drawing helpers
def _draw_limits(ax, lims: list[dict], axis: str = "y") -> None:
    """Draw limit lines labelled with their value and source. Labels sit at the right end above the line; a label whose
    neighbour above is within 7 % of the axis range goes below its own line instead, so two labels never overprint."""
    lo, hi = ax.get_ylim() if axis == "y" else ax.get_xlim()
    is_log = (ax.get_yscale() == "log") if axis == "y" else (ax.get_xscale() == "log")
    if is_log and lo > 0 and hi > 0:
        lo_s, hi_s = math.log10(lo), math.log10(hi)
        to_s = lambda v: math.log10(v) if v > 0 else lo_s  # noqa: E731
    else:
        lo_s, hi_s = lo, hi
        to_s = lambda v: v  # noqa: E731
    span = abs(hi_s - lo_s) or 1.0
    vals = sorted(l["value"] for l in lims)
    for lim in lims:
        above = [v for v in vals if v > lim["value"]]
        crowded = bool(above) and abs(to_s(above[0]) - to_s(lim["value"])) < 0.07 * span
        if axis == "y":
            ax.axhline(lim["value"], color=lim["colour"], ls=lim["ls"], lw=1.2, zorder=2)
            ax.text(0.995, lim["value"], " " + lim["label"] + " ", transform=ax.get_yaxis_transform(), ha="right",
                    va="top" if crowded else "bottom", fontsize=FS, color=lim["colour"], zorder=6,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1.0))
        else:
            ax.axvline(lim["value"], color=lim["colour"], ls=lim["ls"], lw=1.2, zorder=2)
            frac = (to_s(lim["value"]) - lo_s) / span
            ha = "right" if frac > 0.55 else "left"
            ax.text(lim["value"], 0.99 if not crowded else 0.01, " " + lim["label"] + " ", transform=ax.get_xaxis_transform(),
                    ha=ha, va="top" if not crowded else "bottom", fontsize=FS, color=lim["colour"], zorder=6,
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=1.0))


def _expand_ylim(ax, values: list[float], pad: float = 0.12) -> None:
    lo, hi = ax.get_ylim()
    vals = [v for v in values if v is not None and np.isfinite(v)]
    if vals:
        lo, hi = min(lo, min(vals)), max(hi, max(vals))
        span = hi - lo or abs(hi) or 1.0
        ax.set_ylim(lo - pad * span * 0.3 if lo < 0 else lo, hi + pad * span)


def _legend(ax, handles, ncol: int = 1, where: str = "below") -> None:
    """Legend below the axes (the default: it never covers data), or inside them (where=inside, the least-covered corner;
    any matplotlib `loc` also works) when the manifest asks for it with `legend_at`."""
    if not handles:
        return
    if where == "below":
        for h in handles:
            h.set_label(_wrap(h.get_label(), 44 if ncol == 1 else 60))
        ax.legend(handles=handles, fontsize=FS, loc="upper center", bbox_to_anchor=(0.5, -0.24), frameon=False, ncol=ncol)
    else:
        for h in handles:
            h.set_label(_wrap(h.get_label(), 48))
        ax.legend(handles=handles, fontsize=FS, loc=where if where != "inside" else "best", framealpha=0.9, edgecolor="#cccccc")


def _line_handle(colour, label, lw=1.8, marker=None, ls="-"):
    return Line2D([], [], color=colour, lw=lw, marker=marker, ls=ls, ms=6, label=label)


# ------------------------------------------------------------------------------------------------ waveform
def _crop(x: np.ndarray, ys: list[np.ndarray], lo: float | None, hi: float | None):
    m = np.ones(len(x), bool)
    if lo is not None:
        m &= x >= lo
    if hi is not None:
        m &= x <= hi
    return x[m], [y[m] for y in ys]


def _stride(n: int, target: int = 4000) -> int:
    return max(1, n // target)


def _waveform_steps(ctx: Ctx, p: dict, meta: dict) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """The (x, y) arrays of every step, in the units of the raw file or the samples."""
    err = None
    if p.get("raw"):
        try:
            raw, info = ctx.raw(p["raw"], p.get("cir"), p.get("rerun"))
            meta["raw"] = info
            xk = raw["names"][0]
            xs = [st[xk] for st in raw["steps"]]
            if not p.get("trace"):
                raise ChartError("waveform: `trace` (e.g. V(out)) is required with `raw`")
            ys = [np.real(eval_trace(str(p["trace"]), st)) for st in raw["steps"]]
            return xs, ys
        except ChartError as exc:
            if not p.get("samples"):
                raise
            err = str(exc)
    if p.get("samples"):
        sm = p["samples"]
        x = ctx.ref(sm["x"], "samples.x")
        y = ctx.ref(sm["y"], "samples.y")
        if x and not isinstance(x[0], list):
            x, y = [x], [y]
        meta["raw"] = dict(file=None, state="samples", message=f"drawn from stored samples ({err or 'no raw file named'})")
        return [np.asarray(a, float) for a in x], [np.asarray(b, float) for b in y]
    raise ChartError("waveform: give `raw:` (an LTspice .raw) or `samples:` (JSON x and y lists)")


def _xy_crop(ctx: Ctx, xs: list[np.ndarray], ys: list[np.ndarray], xa: dict):
    win = xa.get("window")
    lo, hi = (None, None)
    if win:
        lo = ctx.number(win[0], "x.window") if isinstance(win[0], dict) else _f(win[0], "window")
        hi = ctx.number(win[1], "x.window") if isinstance(win[1], dict) else _f(win[1], "window")
    elif xa.get("range"):
        sc = xa["scale"]
        lo, hi = _f(xa["range"][0]) / sc + float(xa.get("zero_raw", 0)), _f(xa["range"][1]) / sc + float(xa.get("zero_raw", 0))
    out_x, out_y = [], []
    for x, y in zip(xs, ys):
        cx, (cy,) = _crop(x, [y], lo, hi)
        if len(cx) == 0:
            raise ChartError("waveform: the time window holds no points")
        out_x.append(cx)
        out_y.append(cy)
    x0 = 0.0
    if xa.get("zero") in ("window", "first"):
        x0 = lo if (lo is not None and xa["zero"] == "window") else float(out_x[0][0])
    elif isinstance(xa.get("zero"), dict):
        x0 = ctx.number(xa["zero"], "x.zero")
    elif xa.get("zero") not in (None, False):
        x0 = _f(xa["zero"], "x.zero")
    return out_x, out_y, x0


def draw_waveform(fig, slot, p: dict, ctx: Ctx, meta: dict) -> None:
    ax = fig.add_subplot(slot)
    _style(ax)
    xa, ya = _axis(p.get("x")), _axis(p.get("y"))
    xs_raw, ys_raw, = _waveform_steps(ctx, p, meta)
    xs_raw, ys_raw, x0 = _xy_crop(ctx, xs_raw, ys_raw, xa)
    n = len(ys_raw)
    use = [int(i) % n for i in p["use_steps"]] if p.get("use_steps") else list(range(n))
    if p.get("detrend") == "mean":
        ys_raw = [y - float(np.mean(y)) for y in ys_raw]
    if p.get("baseline") is not None:
        base = ctx.numbers(p["baseline"], "baseline")
        if len(base) < n:
            raise ChartError(f"waveform: baseline has {len(base)} values for {n} steps")
        ys_raw = [y - base[i] for i, y in enumerate(ys_raw)]
    ysc, xsc = ya["scale"], xa["scale"]
    mark = p.get("mark", "peak")
    pk = (lambda a: int(np.argmax(a))) if mark == "peak" else (lambda a: int(np.argmin(a)))
    hl = p.get("highlight") or {}
    chosen: dict[str, int | None] = {}
    for role in ("typical", "worst"):
        sp = hl.get(role)
        chosen[role] = None if sp is None else _pick(ctx, {k: v for k, v in sp.items() if k not in ("label", "value", "mark")}
                                                     if isinstance(sp, dict) else sp, [ys_raw[i] for i in range(n)], n,
                                                     f"highlight.{role}", allowed=use)
    by_step = p.get("colour") == "by_step" or (not hl and len(use) > 1 and len(use) <= 4)
    labels = _step_label(ctx, p.get("step_labels"), n)
    handles = []
    hl_idx = {i for i in chosen.values() if i is not None}
    colours = {i: PALETTE[k % len(PALETTE)] for k, i in enumerate(use)}
    allv: list[float] = []
    for i in use:
        x, y = (xs_raw[i] - x0) * xsc, ys_raw[i] * ysc
        s = _stride(len(x))
        allv += [float(y.min()), float(y.max())]
        if by_step:
            ax.plot(x[::s], y[::s], color=colours[i], lw=1.1, zorder=3)
            handles.append(_line_handle(colours[i], labels[i], 1.1))
        elif i not in hl_idx:
            ax.plot(x[::s], y[::s], color=GREY_C, lw=0.9, zorder=1)
    if not by_step and hl and any(i not in hl_idx for i in use) and hl.get("others_label"):
        handles.append(_line_handle(GREY_C, ctx.text(hl["others_label"]), 0.9))
    unit = ya.get("unit", "")
    marked: dict[str, dict] = {}
    role_handle: dict[str, Line2D] = {}
    for role in ("typical", "worst"):
        i = chosen[role]
        if i is None:
            continue
        if i not in use:
            raise ChartError(f"highlight.{role}: step {i + 1} is not among use_steps")
        sp = hl[role] if isinstance(hl[role], dict) else {}
        x, y = (xs_raw[i] - x0) * xsc, ys_raw[i] * ysc
        j = pk(y)
        val = float(y[j])
        recorded = None
        if sp.get("value") is not None:
            vals = ctx.numbers(sp["value"], f"highlight.{role}.value")
            if i >= len(vals):
                raise ChartError(f"highlight.{role}.value has {len(vals)} entries, step {i + 1} wanted")
            recorded = vals[i] * ysc
        shown = recorded if recorded is not None else val
        col = _colour(role)
        s = _stride(len(x))
        if not by_step:
            ax.plot(x[::s], y[::s], color=col, lw=1.8, zorder=4)
        ax.plot([x[j]], [val], "o" if mark == "peak" else "v", color=col, ms=7, zorder=5, mec="white")
        label_t = sp.get("label")
        marked_unsettled = False
        if sp.get("settled") is not None and sp.get("unsettled_label"):
            # a corner that does not settle has no step deviation: the label says so, from the run's own `settled` flag
            flags = ctx._data(str(sp["settled"]["data"] if isinstance(sp["settled"], dict) else sp["settled"]))
            if i >= len(flags):
                raise ChartError(f"highlight.{role}.settled has {len(flags)} entries, step {i + 1} wanted")
            if not flags[i]:
                label_t = sp["unsettled_label"]
                marked_unsettled = True
        lab = (ctx.label(label_t, v=shown, peak=val, step=i + 1, x=float(x[j]), unit=unit) if label_t
               else f"{role}: {'peak' if mark == 'peak' else 'dip'} {shown:.4g}" + (f" {unit}" if unit else ""))
        h = _line_handle(col, lab, 1.8) if not by_step else _line_handle(col, lab, 0, marker="o", ls="")
        handles.append(h)
        role_handle[role] = h
        if role == "worst" and p.get("annotate", True):
            ax.annotate(f"worst {val:.4g}" + (f" {unit}" if unit else ""), (x[j], val), xytext=(8, -16),
                        textcoords="offset points", fontsize=FS, color=col)
        marked[role] = dict(step=i + 1, value=shown, trace_value=val, x=float(x[j]), label=lab, **({'settled': False} if marked_unsettled else {}))
    if p.get("check"):
        ck = p["check"]
        rec = ctx.numbers(ck["value"], "check.value")
        tol = float(ck.get("tol", 0.005))
        abs_tol = float(ck.get("abs_tol", 0.0))
        full = [np.max(y) if mark == "peak" else np.min(y) for y in ys_raw]
        if len(rec) != len(full):
            raise ChartError(f"waveform: check.value has {len(rec)} values for {len(full)} steps")
        # relative to the recorded value; `abs_tol` (in the unit of the data) is an absolute allowance on top, never a floor of 1
        worst_d = max(max(0.0, abs(float(a) - float(b)) - abs_tol) / max(abs(float(b)), 1e-30) for a, b in zip(full, rec))
        meta["agreement"] = worst_d
        if worst_d > tol:
            raise ChartError(f"waveform: the plotted peaks differ from the recorded measurement {ck['value']} by "
                             f"{worst_d:.3g} (relative; tolerance {tol:g}); the stored run and the data disagree")
    lims = ctx.limits(p.get("limit", p.get("limits")), "y")
    ax.set_xlabel(_axlabel(ctx, xa, "time"), fontsize=FS)
    ax.set_ylabel(_axlabel(ctx, ya, p.get("trace", "")), fontsize=FS)
    if xa.get("range"):
        ax.set_xlim(*[_f(v) for v in xa["range"]])
    else:
        ax.margins(x=0.01)
    if ya.get("range"):
        ax.set_ylim(*[_f(v) for v in ya["range"]])
    elif ya.get("focus") == "typical" and chosen["typical"] is not None:
        yt = ys_raw[chosen["typical"]] * ysc
        span = float(yt.max() - yt.min()) or 1.0
        ax.set_ylim(float(yt.min()) - 0.6 * span, float(yt.max()) + 0.6 * span)
        lo_, hi_ = ax.get_ylim()
        for role, mk_ in marked.items():
            yy = ys_raw[mk_["step"] - 1] * ysc
            if float(yy.max()) > hi_ or float(yy.min()) < lo_ or not lo_ <= mk_["trace_value"] <= hi_:
                role_handle[role].set_label(role_handle[role].get_label() + " (partly off the plotted scale)")
                mk_["off_scale"] = True
    else:
        if all(v >= 0 for v in allv):
            ax.set_ylim(0, max(allv) * 1.12)
        _expand_ylim(ax, [l["value"] for l in lims] + allv)
    _draw_limits(ax, lims)
    if p.get("title"):
        ax.set_title(ctx.text(p["title"]), fontsize=10)
    if p.get("legend", True):
        _legend(ax, handles, where=p.get("legend_at", "below"))
    meta.update(type="waveform", marked=marked, limits=[dict(value=l["value"], label=l["label"], source=l["source"]) for l in lims],
                steps=n)


# ------------------------------------------------------------------------------------------------ bode
def _margins(f: np.ndarray, gain: np.ndarray, ph: np.ndarray) -> dict:
    """Crossover (first downward 0 dB crossing), phase margin 180 + phase there, and gain margin at the -180 degree crossing
    of the unwrapped phase (None when the phase never reaches it)."""
    lf = np.log10(f)
    out: dict[str, Any] = dict(fc=None, pm=None, gm=None, f180=None)
    for i in range(len(f) - 1):
        if gain[i] >= 0 > gain[i + 1]:
            t = gain[i] / (gain[i] - gain[i + 1])
            out["fc"] = float(10 ** (lf[i] + t * (lf[i + 1] - lf[i])))
            out["pm"] = float(180 + ph[i] + t * (ph[i + 1] - ph[i]))
            break
    for i in range(len(f) - 1):
        if ph[i] > -180 >= ph[i + 1]:
            t = (ph[i] + 180) / (ph[i] - ph[i + 1])
            out["f180"] = float(10 ** (lf[i] + t * (lf[i + 1] - lf[i])))
            out["gm"] = float(-(gain[i] + t * (gain[i + 1] - gain[i])))
            break
    return out


def _bode_curves(ctx: Ctx, p: dict, meta: dict) -> list[dict]:
    err = None
    if p.get("raw"):
        try:
            raw, info = ctx.raw(p["raw"], p.get("cir"), p.get("rerun"))
            meta["raw"] = info
            fk = raw["names"][0]
            out = []
            for st in raw["steps"]:
                T = eval_trace(str(p.get("response", "")), st) if p.get("response") else None
                if T is None:
                    raise ChartError("bode: `response` (e.g. -V(out)/V(fbx)) is required with `raw`")
                f = np.real(st[fk])
                ph = np.degrees(np.unwrap(np.angle(T)))
                ph = ph - 360 * round(float(ph[0]) / 360)
                out.append(dict(f=f, gain=20 * np.log10(np.abs(T)), ph=ph))
            return out
        except ChartError as exc:
            if not p.get("curves"):
                raise
            err = str(exc)
    if p.get("curves"):
        c = p["curves"]
        f = ctx.ref(c["freq"], "curves.freq")
        g = ctx.ref(c["gain_db"], "curves.gain_db")
        ph = ctx.ref(c["phase_deg"], "curves.phase_deg")
        if f and not isinstance(f[0], list):
            f, g, ph = [f], [g], [ph]
        if len(g) > 1 and len(f) == 1:
            f = f * len(g)
        meta["raw"] = dict(file=None, state="samples", message=f"drawn from stored arrays ({err or 'no raw file named'})")
        return [dict(f=np.asarray(a, float), gain=np.asarray(b, float), ph=np.asarray(d, float)) for a, b, d in zip(f, g, ph)]
    raise ChartError("bode: give `raw:` with `response:` (an AC LTspice .raw) or `curves:` (JSON arrays)")


def draw_bode(fig, slot, p: dict, ctx: Ctx, meta: dict) -> None:
    curves = _bode_curves(ctx, p, meta)
    n = len(curves)
    for c in curves:
        c.update(_margins(c["f"], c["gain"], c["ph"]))
    stack = p.get("stack", False)
    sub = slot.subgridspec(2, 1, hspace=0.12) if stack else slot.subgridspec(1, 2, wspace=0.28)
    a1 = fig.add_subplot(sub[0])
    a2 = fig.add_subplot(sub[1], sharex=a1) if stack else fig.add_subplot(sub[1])
    for ax in (a1, a2):
        _style(ax)
        ax.set_xscale("log")
    if stack:
        a1.tick_params(labelbottom=False)
    hl = p.get("highlight") or {"typical": {"index": 0}}
    pms = [c["pm"] if c["pm"] is not None else 1e9 for c in curves]
    chosen = {}
    for role in ("typical", "worst"):
        sp = hl.get(role)
        if sp is None:
            chosen[role] = None
        elif isinstance(sp, dict) and sp.get("rule") == "min_pm":
            chosen[role] = int(np.argmin(pms))
        else:
            chosen[role] = _pick(ctx, {k: v for k, v in sp.items() if k not in ("label",)} if isinstance(sp, dict) else sp,
                                 [c["gain"] for c in curves], n, f"highlight.{role}")
    hl_idx = {i for i in chosen.values() if i is not None}
    off = 0.0 if p.get("phase", "margin") == "raw" else 180.0
    for i, c in enumerate(curves):
        if i in hl_idx:
            continue
        a1.semilogx(c["f"], c["gain"], color=GREY_C, lw=0.8, zorder=1)
        a2.semilogx(c["f"], c["ph"] + off, color=GREY_C, lw=0.8, zorder=1)
    handles = []
    if len(curves) > len(hl_idx) and hl.get("others_label"):
        handles.append(_line_handle(GREY_C, ctx.text(hl["others_label"]), 0.9))
    marked: dict[str, dict] = {}
    for role in ("typical", "worst"):
        i = chosen[role]
        if i is None:
            continue
        c = curves[i]
        col = _colour(role)
        a1.semilogx(c["f"], c["gain"], color=col, lw=1.8, zorder=3)
        a2.semilogx(c["f"], c["ph"] + off, color=col, lw=1.8, zorder=3)
        if c["fc"] is not None:
            a1.plot(c["fc"], 0, "o", color=col, ms=7, zorder=5, mec="white")
            a2.plot(c["fc"], c["pm"] - (180 - off), "o", color=col, ms=7, zorder=5, mec="white")
        if c["f180"] is not None:
            a1.plot([c["f180"], c["f180"]], [0, -c["gm"]], color=col, lw=1.2, ls=":", zorder=4)
            a1.plot(c["f180"], -c["gm"], "s", color=col, ms=5, zorder=5)
        sp = hl.get(role) if isinstance(hl.get(role), dict) else {}
        if c["pm"] is None:
            body = "no 0 dB crossing"
        else:
            body = f"PM {c['pm']:.1f} deg at {_eng_hz(c['fc'])}"
            body += f", GM {c['gm']:.1f} dB at {_eng_hz(c['f180'])}" if c["gm"] is not None else ", no gain margin (phase stays above -180)"
        nan = float("nan")
        lab = (ctx.label(sp["label"], pm=c["pm"] if c["pm"] is not None else nan, fc=c["fc"] if c["fc"] is not None else nan,
                         gm=c["gm"] if c["gm"] is not None else nan, f180=c["f180"] if c["f180"] is not None else nan,
                         step=i + 1) if sp.get("label")
               else f"{role}: {body}")
        handles.append(_line_handle(col, lab, 1.8))
        marked[role] = dict(step=i + 1, pm=c["pm"], fc=c["fc"], gm=c["gm"], f180=c["f180"], label=lab)
    if p.get("check"):
        ck = p["check"]
        tol = float(ck.get("tol_deg", 0.5))
        for key, field in (("pm_deg", "pm"), ("fc_hz", "fc")):
            if ck.get(key) is None:
                continue
            rec = ctx.numbers(ck[key], f"check.{key}")
            if len(rec) != len(curves):
                raise ChartError(f"bode: check.{key} has {len(rec)} values for {len(curves)} curves")
            for i, c in enumerate(curves):
                got = c[field]
                bad = got is None or abs(got - rec[i]) > (tol if field == "pm" else 0.02 * abs(rec[i]))
                if bad:
                    raise ChartError(f"bode: step {i + 1} computes {field}={got} but the recorded {key} is {rec[i]:.4g}; "
                                     "the stored run and the data disagree")
        meta["agreement"] = True
    a1.axhline(0, color=LIM_C, lw=1)
    a2.axhline(0, color=LIM_C, lw=1)
    ya = _axis(p.get("y"))
    pa = _axis(p.get("phase_axis"))
    a1.set_ylabel(_axlabel(ctx, ya, "loop gain (dB)"), fontsize=FS)
    a2.set_ylabel(_axlabel(ctx, pa, "phase margin form: phase + 180 (deg)" if off else "phase (deg)"), fontsize=FS)
    xa = _axis(p.get("x"))
    a2.set_xlabel(_axlabel(ctx, xa, "frequency (Hz)"), fontsize=FS)
    if not stack:
        a1.set_xlabel(_axlabel(ctx, xa, "frequency (Hz)"), fontsize=FS)
    if xa.get("range"):
        for ax_ in (a1, a2):
            ax_.set_xlim(*[_f(v) for v in xa["range"]])
    if ya.get("range"):
        a1.set_ylim(*[_f(v) for v in ya["range"]])
    if pa.get("range"):
        a2.set_ylim(*[_f(v) for v in pa["range"]])
    pm_lims = ctx.limits(p.get("pm_limit"), "y")
    for l in pm_lims:
        l["value"] = l["value"] - (0 if off else 180)
    _draw_limits(a2, pm_lims)
    gm_lims = ctx.limits(p.get("gm_limit"), "y")
    for l in gm_lims:
        l["value"] = -abs(l["value"])
    _draw_limits(a1, gm_lims)
    a1.set_title(ctx.text(p.get("gain_title", "loop gain")), fontsize=10)
    a2.set_title(ctx.text(p.get("phase_title", "phase margin = this curve at the 0 dB crossing")), fontsize=10)
    _legend(a2, handles, where=p.get("legend_at", "below"))
    meta.update(type="bode", marked=marked, limits=[dict(value=l["value"], label=l["label"], source=l["source"]) for l in pm_lims + gm_lims],
                steps=n)


# ------------------------------------------------------------------------------------------------ bars
def _signed_margin(r, v: float) -> float:
    lt = (r.spec.get("limit") or {}).get("type", "max")
    if lt == "band" and r.lo is not None and r.hi is not None:
        return min(v - r.lo.value, r.hi.value - v)
    if r.limit is None:
        raise ChartError(f"row '{r.id}' has no limit to take a margin against")
    return (v - r.limit.value) if lt == "min" else (r.limit.value - v)


def _bars_data(ctx: Ctx, p: dict) -> dict:
    """Normalise the three input forms (rows, items, categories+series) to categories and series."""
    norm = p.get("normalise", "none")
    if norm not in ("none", "margin", "percent"):
        raise ChartError(f"bars: normalise is none, margin or percent, not {norm!r}")
    d: dict[str, Any] = dict(cats=[], series=[], status=[], catlims=None, units=set(), norm=norm, row_ids=[])
    if p.get("rows"):
        ids = [str(i) for i in p["rows"]]
        for rid in ids:
            if rid not in ctx.rows:
                raise ChartError(f"bars: unknown coverage row '{rid}'")
        rows = [ctx.rows[i] for i in ids]
        labels = p.get("labels") or [_wrap(str(r.spec.get("what", r.id)), 34) for r in rows]
        d["cats"] = [ctx.text(x) for x in labels]
        d["status"] = [r.status for r in rows]
        d["row_ids"] = ids
        d["units"] = {str(r.spec.get("unit", "")) for r in rows}
        cl = []
        for r in rows:
            cl.append(None if r.limit is None else r.limit.value)
        d["catlims"] = cl
        d["catlim_text"] = [None if r.limit is None else limit_num(r.limit) for r in rows]
        d["catlim_src"] = [ctx.limit_source(r) for r in rows]
        d["catbands"] = [(r.lo.value, r.hi.value) if r.limit is None and r.lo is not None and r.hi is not None else None for r in rows]
        for role, attr in (("typical", "typ"), ("worst", "worst")):
            vals, texts = [], []
            for r in rows:
                n = getattr(r, attr)
                if n is None:
                    vals.append(None)
                    texts.append("")
                    continue
                v = n.value
                if norm == "none":
                    vals.append(v)
                    texts.append(n.text)
                else:
                    m = _signed_margin(r, v)
                    if norm == "percent":
                        ref = abs(r.limit.value) if r.limit is not None else (r.hi.value - r.lo.value)
                        m = 100.0 * m / ref if ref else None
                    vals.append(m)
                    texts.append("" if m is None else f"{m:.3g}" + (" %" if norm == "percent" else ""))
            d["series"].append(dict(label=role, role=role, kind="bar", vals=vals, texts=texts))
        for ex in p.get("extra") or []:
            vals = []
            for rid in ids:
                spec = dict(ex["values"]) if isinstance(ex["values"], dict) else {"data": ex["values"]}
                spec = {k: (v.replace("{id}", rid) if isinstance(v, str) else v) for k, v in spec.items()}
                vals.append(ctx.number(spec, f"extra {ex.get('label', '')} for {rid}"))
            d["series"].append(dict(label=ctx.text(ex.get("label", "")), role=ex.get("role", "other"), kind=ex.get("kind", "marker"),
                                    marker=ex.get("marker", "D"), vals=vals, texts=[f"{v:.3g}" for v in vals], fmt=ex.get("fmt")))
    elif p.get("items"):
        items = p["items"]
        d["cats"] = [ctx.text(it.get("label", "")) for it in items]
        d["units"] = set()
        fmt = p.get("fmt", ".3g")
        for role, key in (("typical", "typ"), ("worst", "worst")):
            vals = []
            for it in items:
                ref = it.get(key, it.get(role))
                vals.append(ctx.number(ref, f"item {it.get('label')} {role}") if ref is not None else None)
            if all(v is None for v in vals):
                continue
            d["series"].append(dict(label=role, role=role, kind="bar", vals=vals, texts=[None if v is None else _num_text(v, fmt) for v in vals],
                                    item_roles=[it.get("role") for it in items]))
        if any(it.get("limit") is not None for it in items):
            d["catlims"] = [None if it.get("limit") is None else ctx.number(it["limit"], "item limit") for it in items]
            d["catlim_text"] = [None if v is None else f"{v:.3g}" for v in d["catlims"]]
            d["catlim_src"] = [""] * len(items)
    elif p.get("series"):
        cats = p.get("categories")
        if isinstance(cats, dict) and "cir" in cats:
            tabs = ltraw.cir_case_tables(ctx.path(str(cats["cir"])))
            tmpl = ctx.text(cats["template"])
            n = len(next(iter(tabs.values())))
            d["cats"] = []
            for i in range(n):
                def sub(m: re.Match, i=i) -> str:
                    e = re.sub(r"\b([A-Za-z_]\w*)\b", lambda t: f"fact({t.group(1)})" if t.group(1) in tabs else t.group(0), m.group(1))
                    return format(EX.evaluate(e, lambda k, a: tabs[a][i]), (m.group(2) or ":.3g")[1:])
                d["cats"].append(re.sub(r"\{([^{}:]+)(:[^{}]*)?\}", sub, tmpl))
        elif isinstance(cats, list):
            d["cats"] = [ctx.text(c) for c in cats]
        else:
            raise ChartError("bars: with `series`, `categories` is a list of labels or {cir: file, template: ...}")
        for k, s in enumerate(p["series"]):
            vals: list[float] = []
            for ref in (s["values"] if isinstance(s["values"], list) else [s["values"]]):
                v = ctx.ref(ref, f"series {s.get('label')}")
                vals += [_f(x) for x in (v if isinstance(v, list) else [v])]
            if len(vals) != len(d["cats"]):
                raise ChartError(f"bars: series '{s.get('label')}' has {len(vals)} values for {len(d['cats'])} categories")
            fmt = s.get("fmt", ".3g")
            d["series"].append(dict(label=ctx.text(s.get("label", f"series {k + 1}")), role=s.get("role", "neutral"),
                                    kind=s.get("kind", "bar"), marker=s.get("marker", "o"), vals=vals,
                                    texts=[_num_text(v, fmt) for v in vals], colour=s.get("colour"), fmt=fmt,
                                    label_pos=s.get("label_pos") or "right", labelled=s.get("labelled", True)))
    else:
        raise ChartError("bars: give `rows:`, `items:` or `categories:` with `series:`")
    if not d["cats"]:
        raise ChartError("bars: nothing to draw")
    return d


def draw_bars(fig, slot, p: dict, ctx: Ctx, meta: dict) -> None:
    ax = fig.add_subplot(slot)
    _style(ax)
    d = _bars_data(ctx, p)
    cats, series, norm = d["cats"], d["series"], d["norm"]
    nc = len(cats)
    horiz = {"h": True, "v": False}.get(p.get("orient"), nc > 5 or max(len(c) for c in cats) > 22)
    style = p.get("style", "bar")
    unit = p.get("unit") or (next(iter(d["units"])) if len(d["units"]) == 1 else "")
    if norm != "none" and not p.get("unit"):
        if norm == "percent":
            unit = "%"
        elif d["units"] and all(u.startswith("dB") for u in d["units"]):
            unit = "dB"
        else:
            unit = unit if len(d["units"]) == 1 else ""
    if norm == "none" and len(d["units"]) > 1:
        raise ChartError(f"bars: rows have different units ({', '.join(sorted(d['units']))}); set `normalise: margin` or `percent`")
    if style == "dumbbell":
        for s_ in series:
            s_["kind"], s_["marker"], s_["labelled"] = "marker", "o", False
    bar_series = [s for s in series if s["kind"] == "bar"]
    nb = max(1, len(bar_series))
    w = 0.78 / nb if style != "dumbbell" else 0.0
    pos = np.arange(nc, dtype=float)
    colour_by_status = bool(d["status"]) and p.get("colour_by", "status") == "status"

    def put_bar(i, off, val, **kw):
        (ax.barh if horiz else ax.bar)(pos[i] + off, val, w, **kw)

    def put_pt(i, off, val, marker, col, size=9, z=5):
        xs, ys = (val, pos[i] + off), (pos[i] + off, val)
        ax.plot(*(xs if horiz else ys), marker, color=col, ms=size, zorder=z, mec="white")

    def put_text(i, off, val, txt, col, where=None):
        if horiz:
            dx, dy, ha, va = {"left": (-7, 0, "right", "center"), "below": (0, -8, "center", "top"),
                              "above": (0, 6, "center", "bottom")}.get(where, (-7, 0, "right", "center") if val < 0
                                                                        else (7, 0, "left", "center"))
        else:
            dx, dy, ha, va = {"left": (-8, 0, "right", "center"), "right": (8, 0, "left", "center"),
                              "below": (0, -9, "center", "top")}.get(where, (0, 5 if val >= 0 else -9, "center",
                                                                        "bottom" if val >= 0 else "top"))
        ax.annotate(txt, (val, pos[i] + off) if horiz else (pos[i] + off, val), xytext=(dx, dy), textcoords="offset points",
                    fontsize=FS, ha=ha, va=va, color=col)

    handles, allv = [], []
    kb = 0
    for s in series:
        col = _colour(s.get("colour") or s["role"], kb)
        for i, v in enumerate(s["vals"]):
            if v is None:
                continue
            allv.append(v)
            if s["kind"] == "bar":
                off = (kb - (nb - 1) / 2) * w if style != "dumbbell" else 0.0
                c = col
                if s.get("item_roles") and s["item_roles"][i]:
                    c = _colour(s["item_roles"][i])
                if colour_by_status:
                    c = ctx.status_colour(d["status"][i])
                put_bar(i, off, v, color=c, alpha=0.45 if s["role"] == "typical" and colour_by_status else (0.55 if s["role"] == "typical" else 0.95),
                        zorder=3, edgecolor="white", lw=0.6)
                if s.get("labelled", True):
                    put_text(i, off, v, s["texts"][i], c, s.get("label_pos") if s.get("label_pos") != "right" else None)
            else:
                put_pt(i, 0.0, v, s.get("marker", "o"), col)
                if s.get("labelled", False):
                    put_text(i, 0.0, v, s["texts"][i], col, s.get("label_pos", "right"))
        if s["kind"] == "bar":
            kb += 1
        if s["kind"] == "bar" and colour_by_status:
            handles.append(Patch(facecolor="#9aa3ad", alpha=0.45 if s["role"] == "typical" else 0.95, label=f"{s['label']} (colour: row status)"))
        elif s["kind"] == "bar":
            handles.append(Patch(facecolor=col, alpha=0.55 if s["role"] == "typical" else 0.95, label=s["label"]))
        else:
            handles.append(Line2D([], [], color=col, marker=s.get("marker", "o"), ls="", ms=7, label=s["label"]))
    if style == "dumbbell":
        fmt = p.get("fmt", ".3g")
        for i in range(nc):
            vs = [s["vals"][i] for s in series if s["vals"][i] is not None]
            if len(vs) > 1:
                (ax.plot([min(vs), max(vs)], [pos[i]] * 2, color="#999", lw=2, zorder=1) if horiz
                 else ax.plot([pos[i]] * 2, [min(vs), max(vs)], color="#999", lw=2, zorder=1))
            if vs:
                put_text(i, 0.0, max(vs), " / ".join(_num_text(s["vals"][i], fmt) for s in series if s["vals"][i] is not None), "#333", "right")
    if colour_by_status:
        seen = sorted({s for s in d["status"]})
        handles += [Patch(facecolor=ctx.status_colour(s), label=s) for s in seen]
    # limits: global lines, or one tick per category when the limits differ (rows/items mode, no normalisation)
    glims = ctx.limits(p.get("limit", p.get("limits")), "x" if horiz else "y", default_axis="x" if horiz else "y")
    meta_limits = [dict(value=l["value"], label=l["label"], source=l["source"]) for l in glims]
    if norm != "none":
        zero = dict(value=0.0, label="at the limit (margin 0): inside " + ("to the right" if horiz else "above"),
                    source="rows' limits", colour=LIM_C, ls="--")
        glims = glims + [zero]
        meta_limits.append(dict(value=0.0, label=zero["label"], source=zero["source"]))
    elif d["catlims"] and not glims:
        vals = [v for v in d["catlims"] if v is not None]
        same = vals and all(math.isclose(v, vals[0], rel_tol=1e-9) for v in vals) and len(vals) == nc
        if same:
            src = {s for s in d.get("catlim_src", []) if s}
            lab = f"limit {d['catlim_text'][0]} {unit}".rstrip() + (f" ({'; '.join(sorted(src))})" if src else "")
            glims = [dict(value=vals[0], label=lab, source="; ".join(sorted(src)), colour=LIM_C, ls="--")]
            meta_limits.append(dict(value=vals[0], label=lab, source="; ".join(sorted(src))))
        else:
            for i, v in enumerate(d["catlims"]):
                if v is None:
                    continue
                span = [pos[i] - 0.42, pos[i] + 0.42]
                (ax.plot([v, v], span, color=LIM_C, lw=2.2, zorder=6) if horiz else ax.plot(span, [v, v], color=LIM_C, lw=2.2, zorder=6))
                lab = f"limit {d['catlim_text'][i]} {unit}".rstrip()
                if horiz:
                    ax.annotate(lab, (v, pos[i] - 0.3), xytext=(3, 0), textcoords="offset points", fontsize=FS, va="center", color=LIM_C)
                else:
                    ax.annotate(lab, (pos[i], v), xytext=(0, -9 if len(series) == 1 else 12), textcoords="offset points", fontsize=FS,
                                ha="center", color=LIM_C)
                allv.append(v)
                meta_limits.append(dict(value=v, label=lab, source=(d.get("catlim_src") or [""] * nc)[i], row=(d["row_ids"] or [None] * nc)[i]))
            handles.append(Line2D([], [], color=LIM_C, lw=2.2, label="limit of the row"))
    if norm == "none" and not glims and any(d.get("catbands") or []):
        for i, band in enumerate(d["catbands"]):
            if band is None:
                continue
            span = [pos[i] - 0.42, pos[i] + 0.42]
            for v in band:
                (ax.plot([v, v], span, color=LIM_C, lw=2.2, zorder=6) if horiz else ax.plot(span, [v, v], color=LIM_C, lw=2.2, zorder=6))
                allv.append(v)
                meta_limits.append(dict(value=v, label=f"band {'lower' if v == band[0] else 'upper'} limit {v:.3g} {unit}".rstrip(),
                                        source=(d.get("catlim_src") or [""] * nc)[i], row=(d["row_ids"] or [None] * nc)[i]))
        handles.append(Line2D([], [], color=LIM_C, lw=2.2, label="band limits of the row"))
    # axes
    if horiz:
        ax.set_yticks(pos)
        ax.set_yticklabels([_wrap(c, 30) for c in cats], fontsize=FS)
        ax.invert_yaxis()
        ax.set_ylim(nc - 0.4, -0.6)
        ax.grid(False, axis="y")
    else:
        ax.set_xticks(pos)
        ax.set_xticklabels([_wrap(c, 16) for c in cats], fontsize=FS)
        ax.set_xlim(-0.6, nc - 0.4)
        ax.grid(False, axis="x")
    va = _axis(p.get("value_axis", p.get("y")))
    vlab = _axlabel(ctx, va, ("margin to limit" if norm != "none" else "value") + (f" ({unit})" if unit and "(" not in va.get("label", "") and not va.get("unit") else ""))
    (ax.set_xlabel if horiz else ax.set_ylabel)(vlab, fontsize=FS)
    if p.get("category_label"):
        (ax.set_ylabel if horiz else ax.set_xlabel)(ctx.text(p["category_label"]), fontsize=FS)
    if not allv:
        raise ChartError("bars: no row has a typical or worst value to draw")
    rng = va.get("range")
    if va.get("log"):
        if norm != "none":
            raise ChartError("bars: log value_axis cannot be combined with normalise != none")
        pos_check = allv + [g["value"] for g in glims]
        if any(v <= 0 for v in pos_check):
            raise ChartError("bars: log value_axis requires strictly positive values and limits")
        (ax.set_xscale if horiz else ax.set_yscale)("log")
        if rng:
            lims = (_f(rng[0]), _f(rng[1]))
            if lims[0] <= 0 or lims[1] <= 0:
                raise ChartError("bars: log value_axis range must be strictly positive")
        else:
            lo_log, hi_log = math.log10(min(pos_check)), math.log10(max(pos_check))
            span_log = max(hi_log - lo_log, 0.5)
            lims = (10 ** (lo_log - 0.15 * span_log), 10 ** (hi_log + 0.18 * span_log))
    else:
        lo, hi = min(allv + [0.0]) if norm != "none" or min(allv) < 0 else 0.0, max(allv + [g["value"] for g in glims])
        span = (hi - lo) or abs(hi) or 1.0
        lims = (_f(rng[0]), _f(rng[1])) if rng else (lo - (0.12 * span if lo < 0 else 0), hi + 0.14 * span)
    (ax.set_xlim if horiz else ax.set_ylim)(*lims)
    _draw_limits(ax, glims, "x" if horiz else "y")
    if p.get("title"):
        ax.set_title(ctx.text(p["title"]), fontsize=10)
    if len(handles) > 1 or p.get("legend"):
        _legend(ax, handles, ncol=min(3, max(1, len(handles))), where=p.get("legend_at", "below"))
    marked = {s["role"] if s["role"] in ("typical", "worst") else s["label"]: dict(
        categories=cats, values=s["vals"], rows=d["row_ids"] or None) for s in series}
    meta.update(type="bars", marked=marked, limits=meta_limits, normalise=norm, status=d["status"] or None)


# ------------------------------------------------------------------------------------------------ xy
def draw_xy(fig, slot, p: dict, ctx: Ctx, meta: dict) -> None:
    ax = fig.add_subplot(slot)
    _style(ax)
    xa, ya = _axis(p.get("x")), _axis(p.get("y"))
    src = p.get("source")
    handles, allx, ally = [], [], []

    def col(v: Any, what: str) -> list[float]:
        if isinstance(v, str) and src and v in ctx.table(src):
            return [_f(a) for a in ctx.table(src)[v]]
        return ctx.numbers(v, what)

    xdef = p.get("x_values", xa.get("column", xa.get("key")))
    k = 0
    series_out = []
    for sp in p.get("series") or []:
        if "points" in sp:
            pts = sp["points"]
            obj = ctx.ref(pts["data"], "points.data")
            if not isinstance(obj, dict):
                raise ChartError("xy: points.data must be a dict whose keys carry the coordinates")
            rx = re.compile(pts["key"])
            groups: dict[str, list[tuple[float, float]]] = {}
            for key, val in obj.items():
                m = rx.search(str(key))
                if not m:
                    continue
                gname = m.group(int(pts.get("group", 0))) if pts.get("group") else "all"
                groups.setdefault(gname, []).append((float(m.group(int(pts.get("x", 1)))) * xa["scale"], float(val) * ya["scale"]))
            if not groups:
                raise ChartError(f"xy: no key of {pts['data']} matches {pts['key']}")
            for gname in sorted(groups, key=float if all(re.fullmatch(r"[0-9.]+", g) for g in groups) else str):
                xs_, ys_ = zip(*sorted(groups[gname]))
                c = _colour(sp.get("colour"), k)
                ax.plot(xs_, ys_, "o-", color=c, lw=1.4, ms=5, zorder=3)
                lab = ctx.label(sp.get("label", "{g}"), g=gname)
                handles.append(_line_handle(c, lab, 1.4, marker="o"))
                allx += list(xs_)
                ally += list(ys_)
                series_out.append(dict(label=lab, x=list(xs_), y=list(ys_)))
                k += 1
            continue
        x = col(sp.get("x", xdef), "series x")
        y = col(sp["y"], "series y")
        sx, sy = xa["scale"], ya["scale"]
        x = [v * sx for v in x]
        y = [v * sy for v in y]
        if len(x) != len(y):
            raise ChartError(f"xy: series '{sp.get('label')}' has {len(x)} x and {len(y)} y values")
        c = _colour(sp.get("role", sp.get("colour")), k)
        st = sp.get("style", "line")
        lab = ctx.text(sp.get("label", f"series {k + 1}"))
        ls = "-" if st in ("line", "both") else ""
        mk = sp.get("marker", "o") if st in ("marker", "both") else None
        (ax.step if st == "step" else ax.plot)(x, y, color=c, lw=1.5, ls=ls if st != "step" else "-", marker=mk, ms=5, zorder=3)
        handles.append(_line_handle(c, lab, 1.5 if ls or st == "step" else 0, marker=mk, ls=ls or ("-" if st == "step" else "")))
        allx += x
        ally += y
        series_out.append(dict(label=lab, x=x, y=y))
        k += 1
    if not series_out:
        raise ChartError("xy: give `series:` (each with x and y columns or references, or `points:`)")
    if xa.get("log"):
        ax.set_xscale("log")
    if ya.get("log"):
        ax.set_yscale("log")
    lims = ctx.limits(p.get("limit", p.get("limits")), "y", scale=ya["scale"])
    vlims = ctx.limits(p.get("limit", p.get("limits")), "x", scale=xa["scale"])
    marked: dict[str, dict] = {}
    for mk_ in p.get("marks") or []:
        role = mk_.get("role", "typical")
        c = _colour(role)
        mx = ctx.number(mk_["x"], "mark x") * xa["scale"]
        if mk_.get("y") == "limit":
            if not lims:
                raise ChartError("xy: mark y: limit needs a y limit line")
            my = lims[0]["value"]
        else:
            my = ctx.number(mk_["y"], "mark y") * ya["scale"]
        ax.plot([mx], [my], "o", color=c, ms=8, zorder=6, mec="white")
        lab = ctx.label(mk_["label"], x=mx, y=my) if mk_.get("label") else f"{role}: {mx:.3g}, {my:.3g}"
        ax.annotate(lab, (mx, my), xytext=tuple(mk_.get("offset", (-20, -30))), textcoords="offset points", fontsize=FS, color=c,
                    arrowprops=dict(arrowstyle="-", color=c))
        marked[role if role not in marked else f"{role}{len(marked)}"] = dict(x=mx, y=my, label=lab)
        allx.append(mx)
        ally.append(my)
    ax.set_xlabel(_axlabel(ctx, xa, "x"), fontsize=FS)
    ax.set_ylabel(_axlabel(ctx, ya, "y"), fontsize=FS)
    if xa.get("range"):
        ax.set_xlim(*[_f(v) for v in xa["range"]])
    if ya.get("range"):
        ax.set_ylim(*[_f(v) for v in ya["range"]])
    else:
        lo, hi = min(ally + [l["value"] for l in lims]), max(ally + [l["value"] for l in lims])
        span = (hi - lo) or 1.0
        if not ya.get("log"):
            ax.set_ylim(lo - 0.08 * span, hi + 0.12 * span)
    _draw_limits(ax, lims, "y")
    _draw_limits(ax, vlims, "x")
    if p.get("title"):
        ax.set_title(ctx.text(p["title"]), fontsize=10)
    if p.get("legend", True):
        _legend(ax, handles, where=p.get("legend_at", "below"))
    meta.update(type="xy", marked=marked, series=series_out,
                limits=[dict(value=l["value"], label=l["label"], source=l["source"]) for l in lims + vlims])


DRAW = {"waveform": draw_waveform, "bars": draw_bars, "bode": draw_bode, "xy": draw_xy}


def _separate_legends(fig, gs, hspace: float, step: float = 0.12, limit: int = 10) -> None:
    """Widen the gap between panel rows until no legend touches another panel (its title, ticks or labels): a legend drawn below
    its own axes must not sit on the title of the panel underneath."""
    if len(fig.axes) < 2:
        return
    for _ in range(limit):
        fig.canvas.draw()
        rend = fig.canvas.get_renderer()
        clash = False
        for ax in fig.axes:
            lg = ax.get_legend()
            if lg is None:
                continue
            e = lg.get_window_extent(rend)
            lb = Bbox.from_extents(e.x0 - 12, e.y0 - 12, e.x1 + 12, e.y1 + 12)     # a margin of its own: touching is a clash
            if any(o is not ax and lb.overlaps(o.get_tightbbox(rend)) for o in fig.axes):
                clash = True
                break
        if not clash:
            return
        hspace += step
        gs.update(hspace=hspace)


def build_chart(spec: dict, ctx: Ctx, out_png: Path) -> dict:
    """Draw `spec` (one chart or `panels:`) to `out_png`; return what was marked (for the audit JSON and the tests)."""
    if not isinstance(spec, dict):
        raise ChartError("result.chart must be a mapping")
    panels = spec.get("panels") or [spec]
    for i, pn in enumerate(panels):
        if pn.get("type") not in DRAW:
            raise ChartError(f"panel {i + 1}: type must be one of {', '.join(DRAW)} (got {pn.get('type')!r})")
    cols = int(spec.get("cols", len(panels)))
    nrows = math.ceil(len(panels) / cols)
    widths = spec.get("widths") or [1] * cols
    size = spec.get("size") or [5.0 * sum(widths) + 1.0 if cols > 1 else 10.0, 4.4 * nrows + 0.4]
    fig = plt.figure(figsize=tuple(size))
    try:
        gs = fig.add_gridspec(nrows, cols, width_ratios=widths, hspace=0.42, wspace=float(spec.get("wspace", 0.28)))
        metas = []
        for i, pn in enumerate(panels):
            m: dict = {}
            DRAW[pn["type"]](fig, gs[i // cols, i % cols], pn, ctx, m)
            metas.append(m)
        _separate_legends(fig, gs, 0.42)
        if spec.get("panels") and spec.get("title"):
            fig.suptitle(ctx.text(spec["title"]), fontsize=10.5)
        elif spec.get("title") and not panels[0].get("title"):
            fig.axes[0].set_title(ctx.text(spec["title"]), fontsize=10)
        small = RC.small_chart_text(fig)
        if small:
            raise ChartError("; ".join(small))
        out_png = Path(out_png)
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_png, dpi=170, bbox_inches="tight", facecolor="white")
    finally:
        plt.close(fig)
    return dict(file=str(out_png), panels=metas)
