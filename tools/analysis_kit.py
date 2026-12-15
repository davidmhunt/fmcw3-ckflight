#!/usr/bin/env python3
"""The pieces every analysis folder repeats, once (ana-13 step 4): the driver behind `run.py`, the corner search, the cached
simulation runner, the datasheet-constant table and the freshness record. `tools/whatif.py` stays the base of the `--set`
command line; this module imports it and moves nothing out of it. The pieces were moved from `analysis/31_power/run.py`,
`analysis/33_rf_chain/run.py`, `analysis/32_sequencing/simcache.py`, `analysis/31_power/datasheet.py` and
`analysis/31_power/bucks.py` (the clamp), not written again.

    Driver(HERE, __doc__, pre=[...], loop=[...], post=[...], loop_files=[...], owns={...}).main()
        one command for the folder: the models in order, the loop repeated until none of its files changes, stop at the first
        failure; `--from NAME`, `--check` (writes nothing), `--show` (the committed tables), `--set NAME=VALUE`, `--whatif LABEL`,
        `--case` (a hook), `--help`. A whole run writes the freshness record.
    sign_combinations / worst_case / three_cases / clamp_temperature / assert_monotonic
        the corner search over every sign combination, the three reported cases (typical, worst over tolerance and supply,
        worst with the local temperature on top) and the clamp of a local temperature at the part's rated maximum.
    SimRunner
        LTspice runs cached by the hash of the netlist, at most 4 jobs, an estimate printed first, `.meas` results and a short
        `.save` list. Run it under `./run --sim-batch`.
    Constants
        the datasheet-constant table: value, sheet (manifest id) and page; `lookup(name)` is what the tests import.
    freshness_record(here) / freshness_problems(here)
        the record of the input hashes written after a whole run and its comparison with the inputs now.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import whatif  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MAX_JOBS = 4


# ---------------------------------------------------------------------------------------------------- freshness
def freshness_record(here) -> Path:
    """Write `freshness.sha256.json` of an analysis folder (the hash of every input freshness.yaml names)."""
    import freshness
    return freshness.write_record(Path(here))


def freshness_problems(here) -> list[str]:
    """What is stale in an analysis folder: the inputs that changed since the record, as tools/freshness.py words them."""
    import freshness
    return freshness.problems(Path(here))


# ---------------------------------------------------------------------------------------------------- corners
def clamp_temperature(t_c: float, t_rated_max_c: float | None) -> float:
    """A local temperature used for an electrical corner, clamped at the part's rated maximum (None: no rating, no clamp).
    A part hotter than its rating is a thermal finding, not an electrical corner."""
    return t_c if t_rated_max_c is None else min(t_c, t_rated_max_c)


def sign_combinations(ranges: dict):
    """Every combination of the values of each parameter: ranges {name: (lo, typ, hi) or any sequence}; yields {name: value}.
    A tolerance that is defined is applied: nothing is left to a monotonic guess."""
    names = list(ranges)
    for vals in itertools.product(*(tuple(ranges[n]) for n in names)):
        yield dict(zip(names, vals))


def worst_case(fn, ranges: dict) -> dict:
    """fn(**params) -> number evaluated at every combination: {"min", "max", "min_at", "max_at", "n"}."""
    best = {"min": None, "max": None, "min_at": None, "max_at": None, "n": 0}
    for p in sign_combinations(ranges):
        v = fn(**p)
        best["n"] += 1
        if best["min"] is None or v < best["min"]:
            best["min"], best["min_at"] = v, p
        if best["max"] is None or v > best["max"]:
            best["max"], best["max_at"] = v, p
    return best


def three_cases(fn, ranges: dict, local: dict | None = None) -> dict:
    """The three cases every check reports. ranges {name: (lo, typ, hi)}; `local` replaces the range of the names whose
    value moves with the local temperature (already clamped, see clamp_temperature). Returns
    {"typ": v, "worst": worst_case(...), "local_worst": worst_case(...)}; with no `local` the last equals the second."""
    typ = fn(**{n: r[1] for n, r in ranges.items()})
    worst = worst_case(fn, ranges)
    wide = dict(ranges, **(local or {}))
    return {"typ": typ, "worst": worst, "local_worst": worst_case(fn, wide) if local else worst}


def assert_monotonic(fn, ranges: dict, name: str, increasing: bool = True) -> None:
    """For a test that proves the direction instead of searching: fn rises (or falls) with `name` at every combination of the
    other parameters, so the worst corner is at an end of its range."""
    others = {n: r for n, r in ranges.items() if n != name}
    lo, hi = ranges[name][0], ranges[name][-1]
    for p in sign_combinations(others):
        a, b = fn(**p, **{name: lo}), fn(**p, **{name: hi})
        assert (b >= a) if increasing else (b <= a), f"not monotonic in {name} at {p}"


# ---------------------------------------------------------------------------------------------------- constants
VALID_SOURCE_KINDS = ("table", "curve", "derived")
_PDF_PAGE_CACHE: dict[tuple[str, int], str] = {}


def extract_pdf_page_text(pdf_path: Path, page: int) -> str:
    """Extract text from 1-indexed `page` of a local PDF using `pypdf` (cached in-process)."""
    p = Path(pdf_path).resolve()
    key = (str(p), int(page))
    if key in _PDF_PAGE_CACHE:
        return _PDF_PAGE_CACHE[key]
    from pypdf import PdfReader

    reader = PdfReader(str(p))
    if page < 1 or page > len(reader.pages):
        raise IndexError(f"{p.name}: PDF page {page} out of range (1..{len(reader.pages)})")
    text = reader.pages[page - 1].extract_text() or ""
    _PDF_PAGE_CACHE[key] = text
    return text


def _fmt_num_variants(v: float) -> set[str]:
    """Generate clean decimal/integer representations of positive/signed float `v` for PDF table matching."""
    out: set[str] = set()
    av = abs(float(v))
    if av == 0.0:
        return {"0", "0.0"}
    # Try compact significant/decimal forms without scientific notation
    for decimals in range(0, 5):
        s = f"{av:.{decimals}f}"
        if float(s) == 0.0:
            continue
        if abs(float(s) - av) <= max(1e-6 * av, 1e-12):
            out.add(s)
            if "." in s:
                stripped = s.rstrip("0").rstrip(".")
                if stripped:
                    out.add(stripped)
            elif len(s) >= 4:
                out.add(f"{int(round(av)):,}")
    if float(v) < 0:
        out |= {f"-{x}" for x in list(out)} | {f"–{x}" for x in list(out)} | {f"−{x}" for x in list(out)}
    return out


def _si_numeric_candidates(name: str, value: float, what: str) -> set[str]:
    """Map an SI-stored constant into candidate datasheet display numbers (V/mV, A/mA/uA/nA, Hz/kHz/MHz, Ohm/mOhm/kOhm, %)."""
    lname = name.lower()
    lwhat = what.lower()
    scales: list[float] = [1.0]
    if lname.endswith("_v"):
        scales.extend([1e3, 1e6])  # V, mV, uV
    elif lname.endswith("_a"):
        scales.extend([1e3, 1e6, 1e9])  # A, mA, uA, nA
    elif lname.endswith("_hz"):
        scales.extend([1e-3, 1e-6, 1e-9])  # Hz, kHz, MHz, GHz
    elif lname.endswith("_ohm"):
        scales.extend([1e3, 1e-3, 1e-6])  # Ohm, mOhm, kOhm, MOhm
    elif lname.endswith("_f"):
        scales.extend([1e6, 1e9, 1e12])  # F, uF, nF, pF
    elif lname.endswith("_h"):
        scales.extend([1e3, 1e6, 1e9])  # H, mH, uH, nH
    elif "tol" in lname or "%" in lwhat or "accuracy" in lwhat:
        scales.append(100.0)  # fraction -> percent
    cands: set[str] = set()
    for sc in scales:
        scaled = value * sc
        if scaled == 0.0 or (1e-4 <= abs(scaled) <= 1e7):
            cands |= _fmt_num_variants(scaled)
    return cands


def _derive_keywords(name: str, what: str, explicit_symbol: str | None = None) -> list[str]:
    """Build candidate identifying parameter symbols/keywords to verify alongside the numeric value on a PDF page."""
    if explicit_symbol:
        return [explicit_symbol]
    kws: list[str] = []
    # Extract uppercase/mixed-case electrical symbols from `what` (e.g. VFB, VADJ, IADJ, VCCINT, VDROP, RTHJA, TCR, DCR)
    for raw_tok in re.findall(r"\b[A-Za-z][A-Za-z0-9_/-]{1,20}\b", what):
        for tok in raw_tok.split("/"):
            tl = tok.lower()
            if tl in {
                "table", "sec", "note", "rec", "op", "abs", "max", "min", "typ", "at", "over", "for", "and", "the",
                "to", "in", "on", "of", "no", "or", "is", "by", "vs", "fig", "pdf", "fixed", "only", "floor", "range",
                "conditions", "characteristics", "specifications", "ratings", "values", "after", "initial", "device",
                "selection", "grade", "speed", "single", "supply", "operating", "nominal", "overall", "total", "both",
                "behind", "shared", "budget", "across", "part", "specific", "printed", "specified", "published", "margin",
            }:
                continue
            if any(ch.isupper() for ch in tok) and len(tok) >= 2:
                kws.append(tok)
    # Add domain-standard fallback terms from `name`
    lname = name.lower()
    fallback_map = (
        ("vdo", ["dropout", "vdrop", "vdo"]),
        ("vfb", ["vfb", "feedback"]),
        ("ifb", ["ifb", "feedback"]),
        ("vadj", ["vadj", "adj"]),
        ("iadj", ["iadj", "adj"]),
        ("svr", ["svr", "psrr", "ripple"]),
        ("rthja", ["rthja", "θja", "junction-to-ambient", "junction to ambient", "thermal"]),
        ("rthjc", ["rthjc", "θjc", "junction-to-case", "junction to case", "thermal"]),
        ("fsw", ["fsw", "frequency", "switching"]),
        ("dcr", ["resistance", "dcr", "r dc", "dc resistance"]),
        ("tcr", ["tcr", "temperature coefficient", "ppm"]),
        ("tol", ["tolerance", "accuracy", "%"]),
        ("tref", ["25", "reference", "temperature"]),
        ("t_max", ["temperature", "155", "125", "operating"]),
        ("t_min", ["temperature", "operating"]),
        ("tj", ["junction", "tj", "temperature"]),
        ("ta_", ["ambient", "ta", "temperature"]),
        ("vin", ["vin", "input", "supply"]),
        ("vout", ["vout", "output"]),
        ("vcc", ["vcc", "supply"]),
        ("vdd", ["vdd", "supply"]),
        ("ovdd", ["ovdd", "supply"]),
        ("vpos", ["vpos", "supply"]),
        ("vplus", ["v+", "supply", "voltage"]),
        ("vs_", ["supply", "voltage"]),
        ("vp_", ["vp", "charge pump"]),
        ("ven", ["enable", "ven"]),
        ("sense", ["sense", "vsense"]),
        ("i_rated", ["rated current", "current"]),
        ("icc", ["icc", "current", "supply"]),
        ("idd", ["idd", "current"]),
        ("ipos", ["ipos", "quiescent", "current"]),
        ("icp", ["icp", "charge pump", "current"]),
        ("headroom", ["vout", "vin"]),
    )
    for key, extras in fallback_map:
        if key in lname:
            kws.extend(extras)
    # Deduplicate preserving order
    seen: set[str] = set()
    uniq: list[str] = []
    for k in kws:
        kl = k.lower()
        if kl not in seen:
            seen.add(kl)
            uniq.append(k)
    return uniq or [name]


def _page_has_number(page_text: str, candidates: set[str]) -> bool:
    for cand in sorted(candidates, key=len, reverse=True):
        pat = rf"(?<![0-9.]){re.escape(cand)}(?![0-9])"
        if re.search(pat, page_text):
            return True
    return False


def _page_has_keyword(page_text: str, keywords: list[str]) -> bool:
    norm_page = re.sub(r"\s+", " ", page_text).lower()
    compact_page = re.sub(r"[\s_\-–—()]+", "", norm_page)
    for kw in keywords:
        kl = kw.lower().strip()
        if not kl:
            continue
        if kl in norm_page:
            return True
        kc = re.sub(r"[\s_\-–—()]+", "", kl)
        if len(kc) >= 2 and kc in compact_page:
            return True
    return False


class Constants:
    """A table of datasheet constants. `const(name, value, sheet, page, what, source_kind='table', symbol=None)`
    registers one (sheet is the manifest id, page the 1-indexed PDF page) and returns the value;
    `lookup(name)` returns it, `source(name)` returns `(sheet, page, what)`.

    `source_kind`:
      - `"table"` (default): read directly from a datasheet table; checked by `verify_pdf_tables(...)`.
      - `"curve"`: digitized from a datasheet plot/figure; exempt from PDF table-text extraction (verified visually by `verifier`).
      - `"derived"`: computed from multiple table entries or notes; exempt from raw single-token PDF lookup (verified by `verifier`).

    Note: Passing `verify_pdf_tables(...)` is **necessary, not sufficient** — it catches transcription
    typos, unit/decimal slips, and wrong PDF pages, while the independent `verifier` checks the exact
    table row, operating condition, limit type, and all `curve`/`derived` entries.
    """

    def __init__(self):
        self.src: dict[str, tuple] = {}
        self.values: dict[str, object] = {}
        self.kinds: dict[str, str] = {}
        self.symbols: dict[str, str | None] = {}

    def const(self, name, value, sheet, page, what, *, source_kind: str = "table", symbol: str | None = None):
        assert isinstance(page, int) and page >= 1, name
        assert name not in self.src, f"{name} defined twice"
        if source_kind not in VALID_SOURCE_KINDS:
            raise ValueError(f"{name}: invalid source_kind {source_kind!r} (expected one of {VALID_SOURCE_KINDS})")
        self.src[name] = (sheet, page, what)
        self.values[name] = value
        self.kinds[name] = source_kind
        self.symbols[name] = symbol
        return value

    def lookup(self, name):
        return self.values[name]

    def source(self, name):
        return self.src[name]

    def source_kind(self, name) -> str:
        return self.kinds.get(name, "table")

    def problems(self, manifest_ids) -> list[str]:
        """Entries whose sheet is not a manifest id or whose page is not an integer (for the test)."""
        ids = set(manifest_ids)
        return [f"{n}: {s!r} is not in the manifest" if s not in ids else f"{n}: page {p!r}"
                for n, (s, p, _) in self.src.items() if s not in ids or not isinstance(p, int)]

    def verify_pdf_tables(
        self,
        manifest_entries: list[dict],
        *,
        root: Path = ROOT,
        require_pdfs: bool = True,
    ) -> list[str]:
        """Verify `table`-sourced constants against their cited local PDF pages in `datasheets/files/`.

        Checks that both an SI-normalized numeric representation of `value` and an identifying parameter
        symbol/keyword appear on the cited 1-indexed PDF page. Exempts `curve` and `derived` entries.
        Necessary, not sufficient: catches typos/wrong pages; `verifier` checks row/condition/limit-type.
        """
        by_id = {e["id"]: e for e in manifest_entries if isinstance(e, dict) and "id" in e}
        errs: list[str] = []
        for name, (sheet, page, what) in self.src.items():
            kind = self.kinds.get(name, "table")
            if kind in ("curve", "derived"):
                continue
            entry = by_id.get(sheet)
            if not entry:
                errs.append(f"{name}: manifest id {sheet!r} not found")
                continue
            rel = entry.get("file")
            if not rel:
                errs.append(f"{name}: manifest entry {sheet!r} has no local file path")
                continue
            pdf_path = Path(root) / rel
            if not pdf_path.is_file():
                if require_pdfs:
                    errs.append(f"{name}: cited local PDF missing ({rel})")
                continue
            if pdf_path.suffix.lower() != ".pdf":
                continue
            try:
                page_text = extract_pdf_page_text(pdf_path, page)
            except Exception as exc:
                errs.append(f"{name}: failed to read {rel} p{page}: {exc}")
                continue
            val = self.values[name]
            if isinstance(val, (int, float)):
                cands = _si_numeric_candidates(name, float(val), what)
                if not _page_has_number(page_text, cands):
                    errs.append(
                        f"{name}={val!r}: no normalized match ({sorted(cands)[:8]}) found on {rel} p{page} ({what})"
                    )
            kws = _derive_keywords(name, what, self.symbols.get(name))
            if not _page_has_keyword(page_text, kws):
                errs.append(
                    f"{name}: no identifying parameter symbol/keyword ({kws[:6]}) found on {rel} p{page} ({what})"
                )
        return errs


# ---------------------------------------------------------------------------------------------------- simulation runner
_MEAS = re.compile(r"^\s*(\w+)\s*(?::[^=\n]*)?=\s*([-+0-9.eE]+)", re.M)


def parse_meas(log: str) -> dict:
    """`.meas` results of an LTspice log: {name: value} from lines `name: expr=value` or `name=value`."""
    return {m.group(1).lower(): float(m.group(2)) for m in _MEAS.finditer(log)
            if re.fullmatch(r"[-+0-9.eE]+", m.group(2)) and not m.group(1).isdigit()}


def add_save(text: str, names) -> str:
    """The netlist with a short `.save` list (only the traces the analysis reads): faster runs, smaller cache entries."""
    if re.search(r"^\.save\b", text, re.I | re.M):
        return text
    line = ".save " + " ".join(names)
    return re.sub(r"^(\.end\b)", line + r"\n\1", text, count=1, flags=re.I | re.M) if re.search(
        r"^\.end\b", text, re.I | re.M) else text + "\n" + line + "\n"


class _Trace:
    def __init__(self, a):
        self.a = a

    def get_wave(self, i=0):
        return self.a


class Raw:
    """A cached run in the shape of a spicelib RawRead (get_trace_names, get_trace().get_wave())."""

    def __init__(self, d: dict):
        import numpy as np
        self.d = {("time" if k == "t" else k): np.asarray(v, dtype=float) for k, v in d.items()
                  if k not in ("log_warn", "meas")}
        self.low = {k.lower(): k for k in self.d}

    def get_trace_names(self):
        return list(self.d)

    def get_trace(self, name):
        return _Trace(self.d[self.low[name.lower()]])


class SimRunner:
    """LTspice runs cached by the hash of the netlist, shared between the scripts of an analysis.

    `backend` has `setup()` (once: the Wine prefix), `work` (a Path), `run(text, label, ton_us=, timeout=)` -> (raw, log) and
    `time_axis(raw)`; `key_extra(text, **kw)` adds what else changes the result (a model's turn-on time) to the hash.
    A case whose key is in `cache_dir` is read, not simulated; `pmap` runs cases at most 4 at a time and prints an estimate.
    """

    def __init__(self, cache_dir, version: str, backend, key_extra=None):
        self.cache = Path(cache_dir)
        self.version = version
        self.backend = backend
        self.key_extra = key_extra
        self.stats = {"runs": 0, "hits": 0, "sim_s": 0.0}
        self._lock = threading.Lock()
        self._ready = False

    def ensure(self):
        with self._lock:
            if not self._ready:
                self.backend.setup()
                self.backend.work.mkdir(parents=True, exist_ok=True)
                self._ready = True

    def key(self, text: str, **kw) -> str:
        h = hashlib.sha256()
        h.update(self.version.encode())
        if self.key_extra:
            h.update(self.key_extra(text, **kw))
        h.update(text.encode())
        return h.hexdigest()[:24]

    def cached(self, text: str, **kw):
        p = self.cache / (self.key(text, **kw) + ".npz")
        return p if p.exists() else None

    def run(self, text: str, names=None, timeout: float = 300.0, **kw) -> dict:
        """{"t": [...], name: [...], "log_warn": bool, "meas": {...}} of one netlist; from the cache when it ran before.
        `names` are the traces kept (None: every trace); the `.meas` results of the log are in "meas"."""
        import numpy as np
        k = self.key(text, **kw)
        p = self.cache / (k + ".npz")
        if p.exists():
            with self._lock:
                self.stats["hits"] += 1
            z = np.load(p, allow_pickle=False)
            out = {n: z[n] for n in z.files if not n.startswith("_")}
            out["log_warn"] = bool(z["_log_warn"]) if "_log_warn" in z.files else False
            out["meas"] = {n[6:]: float(z[n]) for n in z.files if n.startswith("_meas_")}
            return out
        self.ensure()
        t0 = time.time()
        raw, log = self.backend.run(text, "c" + k[:16], timeout=timeout, **kw)
        have = {n.lower(): n for n in raw.get_trace_names()}
        want = names or list(raw.get_trace_names()[1:])
        out = {"t": self.backend.time_axis(raw)}
        for n in want:
            out[n] = np.real(np.asarray(raw.get_trace(have[n.lower()]).get_wave(0))).astype(np.float32)
        warn = bool(re.search(r"timestep too small|singular matrix", log, re.I))
        meas = parse_meas(log)
        self.cache.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp.npz")
        np.savez_compressed(tmp, _log_warn=np.array(warn), **{f"_meas_{n}": np.array(v) for n, v in meas.items()}, **out)
        os.replace(tmp, p)
        with self._lock:
            self.stats["runs"] += 1
            self.stats["sim_s"] += time.time() - t0
        try:                                  # the raw file is not kept: the cache holds the traces
            for f in (self.backend.work / ("c" + k[:16])).glob("*.raw"):
                f.unlink()
        except OSError:
            pass
        out["log_warn"], out["meas"] = warn, meas
        return out

    def run_raw(self, text: str, timeout: float = 300.0, **kw):
        """(Raw, log_warn) of one netlist through the cache."""
        r = self.run(text, None, timeout=timeout, **kw)
        return Raw(r), r["log_warn"]

    def pmap(self, fn, items, jobs: int = 3, label: str = "", est_s: float = 0.0):
        """fn over items, `jobs` at a time (never above 4); prints the case count and an estimate for a cold run."""
        items = list(items)
        jobs = max(1, min(MAX_JOBS, int(jobs)))
        if label:
            print("%s: %d cases, %d jobs%s" % (label, len(items), jobs,
                  (", about %.0f s if none is cached" % (est_s * len(items) / jobs)) if est_s else ""), flush=True)
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            return list(ex.map(fn, items))

    def summary(self) -> str:
        s = self.stats
        return "LTspice runs %d (%.0f s of simulator time), cache hits %d" % (s["runs"], s["sim_s"], s["hits"])


# ---------------------------------------------------------------------------------------------------- the driver
class Driver:
    """The command behind an analysis folder's `run.py` (moved from the run.py of 31_power and 33_rf_chain).

    pre / loop / post   model names (`NAME.py` in the folder), run in this order; the loop is repeated until none of
                        `loop_files` (paths under the folder) changes, at most `max_iter` passes.
    owns                {model: {input names}}: with it a `--set` runs the models that own the input, alone, in the scratch
                        folder (33_rf_chain); without it `--set` runs the whole chain there (31_power), tables of `evaluations`.
    show_always         print every model's table at the end of a normal run (33) instead of only for a what-if (31).
    cases               optional hook `cases(args) -> int` for `--case NAME`; `extra(ap)` adds more arguments.
    """

    def __init__(self, here, doc, pre=(), loop=(), post=(), loop_files=(), owns=None, evaluations=None, max_iter=8,
                 show_always=False, cases=None, extra=None):
        self.here, self.doc = Path(here).resolve(), doc or ""
        self.root = self.here.parents[1]
        self.pre, self.loop, self.post = list(pre), list(loop), list(post)
        self.loop_files = [Path(p) for p in loop_files]
        self.owns, self.max_iter, self.show_always = owns, max_iter, show_always
        self.evaluations = evaluations if evaluations is not None else self.pre + self.loop + self.post
        self.cases, self.extra = cases, extra

    @property
    def names(self):
        return self.pre + self.loop + self.post

    def parser(self) -> argparse.ArgumentParser:
        ap = argparse.ArgumentParser(description=self.doc.strip().split("\n\n")[0].replace("\n", " "),
                                     epilog=self.doc, formatter_class=argparse.RawDescriptionHelpFormatter)
        ap.add_argument("--from", dest="start", choices=self.names, default=None, help="skip the models before this one "
                        "(the loop is still iterated when this is in it or before it)")
        ap.add_argument("--max-iter", type=int, default=self.max_iter,
                        help="passes of the loop before the command fails (default %(default)s)")
        ap.add_argument("--check", action="store_true", help="every model's own --check; writes nothing")
        ap.add_argument("--show", action="store_true", help="every model's table of the committed state, aligned; writes nothing")
        ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                        help="a what-if for this run only; written to build/whatif/<tag>/")
        ap.add_argument("--whatif", metavar="LABEL", default=None, help="with --set: keep the scratch folder as build/whatif/LABEL/")
        if self.owns is None:
            ap.add_argument("--fresh", action="store_true", help="accepted for compatibility: a whole-chain what-if always "
                            "starts from the committed data")
        if self.cases:
            ap.add_argument("--case", metavar="NAME", help="one case of the analysis (the hook of this folder)")
        if self.extra:
            self.extra(ap)
        return ap

    def digest(self, data: Path) -> dict:
        out = {}
        for p in self.loop_files:
            q = data / p.relative_to(self.here) if p.is_absolute() else data / p
            out[p.name] = hashlib.sha256(q.read_bytes()).hexdigest() if q.exists() else None
        return out

    def run_model(self, name, env, flags=(), quiet=False):
        t0 = time.time()
        r = subprocess.run([sys.executable, str(self.here / f"{name}.py"), *flags], cwd=self.root, capture_output=True,
                           text=True, env=env)
        if r.returncode != 0:
            print(f"run: {name}.py {' '.join(flags)} failed (exit {r.returncode}); stopping\n{r.stdout[-2500:]}\n{r.stderr[-3000:]}")
            sys.exit(1)
        if not quiet:
            print(f"  {' '.join([name + '.py', *flags])} ok ({time.time() - t0:.0f} s)")
        return r.stdout

    def _owned_whatif(self, a, env, skip) -> int:
        sets = whatif.sets_from(a.set)
        owners = {}
        for item in a.set:
            for n in whatif._expand(item.split("=", 1)[0]):
                hit = [m for m, own in self.owns.items() if n in own]
                if not hit:
                    sys.exit(f"run: --set {n}=...: no model of this analysis owns {n!r}; the names are "
                             + "; ".join(f"{m}: {', '.join(sorted(o))}" for m, o in self.owns.items()))
                for m in hit:
                    owners.setdefault(m, []).append(f"{n}={item.split('=', 1)[1]}")
        print(f"what if {', '.join(f'{k}={v}' for k, v in sets.items())}: each model that owns the input runs alone in "
              f"{whatif.scratch_dir(self.here, sets).relative_to(self.root)}/ (the committed data is untouched; later models "
              f"read the committed files)")
        for m in [x for x in self.names if x in owners and x not in skip]:
            print(f"\n== {m}")
            print(self.run_model(m, env, [f for kv in owners[m] for f in ("--set", kv)], quiet=True).rstrip())
        return 0

    def _keep(self, a, sets) -> None:
        if a.whatif:
            dst = self.here / "build" / "whatif" / a.whatif
            shutil.rmtree(dst, ignore_errors=True)
            src = whatif.scratch_dir(self.here, sets)
            if src.exists():
                shutil.copytree(src, dst)
                print(f"\nrun: scratch folder copied to {dst.relative_to(self.root)}/")

    def main(self, argv=None) -> int:
        a = self.parser().parse_args(argv)
        if self.cases and getattr(a, "case", None):
            return self.cases(a)
        skip = self.names[:self.names.index(a.start)] if a.start else []
        env = dict(os.environ)
        env.pop(whatif.ENV, None)
        data = self.here
        sets = whatif.sets_from(a.set)
        if sets:
            if a.check or a.show:
                sys.exit("run: --check compares with the committed data; it takes no --set (--set is a what-if run; --show reads the committed data too)")
            if self.owns is not None:
                rc = self._owned_whatif(a, env, skip)
                self._keep(a, sets)
                return rc
            data = whatif.prepare(self.here, whatif.fresh(self.here, sets))
            env = whatif.env_for(self.here, sets, direct=False)
            print(f"what if {', '.join(f'{k}={v}' for k, v in sets.items())}: the whole chain in {data.relative_to(self.root)} "
                  f"(the committed data is untouched)")
        if a.check or a.show:
            flag = "--check" if a.check else "--show"
            for name in self.names:
                if name in skip:
                    continue
                out = self.run_model(name, env, (flag,))
                if a.show:
                    print(out)
            print("run: " + ("every model's check passed, the committed data is up to date; nothing was written"
                             if a.check else "done"))
            return 0
        last = {}
        for name in self.pre:
            if name not in skip:
                last[name] = self.run_model(name, env)
        loop = [n for n in self.loop if n not in skip]
        if loop:
            before = self.digest(data)
            for k in range(1, a.max_iter + 1):
                print(f"loop pass {k}: {', '.join(loop)}")
                for name in loop:
                    last[name] = self.run_model(name, env)
                after = self.digest(data)
                changed = sorted(f for f in after if after[f] != before[f])
                print(f"  changed in pass {k}: {', '.join(changed) if changed else 'nothing: fixed point'}")
                if not changed:
                    break
                before = after
            else:
                print(f"run: the loop did not reach a fixed point in {a.max_iter} passes; last pass changed {changed}")
                return 1
            print(f"the loop is at its fixed point after pass {k} (pass {k} changed nothing)")
        for name in self.post:
            if name not in skip:
                last[name] = self.run_model(name, env)
        if sets or self.show_always:
            for name in (self.evaluations if sets else self.names):
                if name in last:
                    print(f"\n== {name}\n{last[name].rstrip()}")
        if sets:
            self._keep(a, sets)
        elif not skip:
            print(f"\n  {freshness_record(self.here).relative_to(self.root)} written")
        print("run: done")
        return 0
