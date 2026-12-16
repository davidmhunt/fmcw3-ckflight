"""LAY-05: ERC and DRC joined with `dispositions.yaml`, and the project's design rules against JLC's limits.

Inputs
  - a fresh `kicad-cli sch erc` and `kicad-cli pcb drc` run on `kicad/fmcw3.kicad_sch` and `.kicad_pcb`
    (read-only; the reports go to `analysis/layout/build/rules/`, never under `kicad/` or `checks/`). The run is
    repeated when the sha256 of the project files differs from the stamp of the cached run; with no `kicad-cli`
    the cached run is used and says so (`fresh: false`);
  - `analysis/layout/dispositions.yaml`: a disposition (fix, exclude, accept, each with a reason) for every violation
    TYPE, and one for every violation of severity `error` on its own, matched by the uuids of its items;
  - `kicad/fmcw3.kicad_pro` (design rules), the board file through `extract.read_board()` (vias, pads, tracks), and
    `docs/references/jlc-capabilities-2026-12-15.md` (JLC's limits and how sure that file is of each).

Disposition words
  fix      the design changes (the user's call; this domain changes nothing under `kicad/`);
  exclude  the report item is not about the board (library configuration, an artefact of how the file is drawn);
           it may be excluded in KiCad;
  accept   the item is true and the board stays as it is, for the reason written.

Nothing here depends on an exact count: a type is "disposed" by its name, and `solder_mask_bridge` jitters by one
between runs of the same file. Counts are reported, never compared.

Design rules against JLC. A project rule is a threshold the DRC checks. It `meets` JLC when the threshold is no
looser than JLC's limit (the DRC would catch what JLC cannot make), `weaker` when it is looser, `not_set` when the
project has no such rule. Each JLC limit carries the mark the reference file gives it: `published` ([R]/[H]), or
`unconfirmed` / `unpublished` (a search snippet, an inference, or absent from the page). Every row whose limit,
or whose applicability to the board, is not published is flagged. `board_vs_jlc()` then measures the file's own
vias, holes, pads and silk against the same limits, so a weaker rule is judged by what is on the board.

Run `./run uv run python analysis/layout/models/rules.py` for the summary.
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import pathlib
import shutil
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.layout.models import extract as EX  # noqa: E402

KICAD = ROOT / "kicad"
SCH = KICAD / "fmcw3.kicad_sch"
PCB = KICAD / "fmcw3.kicad_pcb"
PRO = KICAD / "fmcw3.kicad_pro"
DISP = ROOT / "analysis" / "layout" / "dispositions.yaml"
JLC_REF = ROOT / "docs" / "references" / "jlc-capabilities-2026-12-15.md"
RUN_DIR = ROOT / "analysis" / "layout" / "build" / "rules"

ACTIONS = ("fix", "exclude", "accept")


# ---------------------------------------------------------------- the fresh run
def _inputs_hash() -> str:
    h = hashlib.sha256()
    for p in sorted(KICAD.glob("*.kicad_sch")) + [PCB, PRO]:
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _kicad_cli() -> str | None:
    return shutil.which("kicad-cli")


def run_checks(refresh: bool = False) -> dict:
    """ERC and DRC reports as dicts. A run is made when the project files differ from the cached one."""
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    stamp = RUN_DIR / "stamp.json"
    want = _inputs_hash()
    cached = None
    if stamp.exists():
        try:
            cached = json.loads(stamp.read_text())
        except ValueError:
            cached = None
    have_cache = (RUN_DIR / "erc.json").exists() and (RUN_DIR / "drc.json").exists()
    cli = _kicad_cli()
    fresh = False
    if cli and (refresh or not have_cache or not cached or cached.get("sha256") != want):
        subprocess.run([cli, "sch", "erc", "--format", "json", "-o", str(RUN_DIR / "erc.json"), str(SCH)],
                       check=True, capture_output=True, timeout=300)
        subprocess.run([cli, "pcb", "drc", "--format", "json", "-o", str(RUN_DIR / "drc.json"), str(PCB)],
                       check=True, capture_output=True, timeout=300)
        stamp.write_text(json.dumps({"sha256": want}))
        fresh = True
    elif not have_cache:
        raise RuntimeError("no kicad-cli on PATH and no cached ERC/DRC run in " + str(RUN_DIR))
    erc = json.loads((RUN_DIR / "erc.json").read_text())
    drc = json.loads((RUN_DIR / "drc.json").read_text())
    cache_matches = bool(cached and cached.get("sha256") == want)
    return {"erc": erc, "drc": drc, "fresh": fresh, "cache_matches_files": cache_matches or fresh,
            "kicad_version": drc.get("kicad_version", ""), "date": drc.get("date", "")}


# ---------------------------------------------------------------- the violations
def _uuid8(s: str) -> str:
    return s[:8]


def violations(runs: dict) -> list[dict]:
    """Flat list of {check, type, severity, description, items:[{description,pos,uuid8}], sheet, key}."""
    out = []
    for sh in runs["erc"].get("sheets", []):
        for v in sh.get("violations", []):
            out.append({"check": "erc", "sheet": sh.get("path", "/"), **_norm(v)})
    for v in runs["drc"].get("violations", []):
        out.append({"check": "drc", "sheet": "", **_norm(v)})
    return out


def _norm(v: dict) -> dict:
    items = [{"description": i.get("description", ""), "pos": i.get("pos", {}), "uuid8": _uuid8(i.get("uuid", ""))}
             for i in v.get("items", [])]
    return {"type": v["type"], "severity": v["severity"], "description": v.get("description", ""), "items": items,
            "key": v["type"] + "|" + ",".join(sorted(i["uuid8"] for i in items))}


def load_dispositions(path: pathlib.Path = DISP) -> dict:
    return yaml.safe_load(path.read_text())


def join(runs: dict | None = None, disp: dict | None = None) -> dict:
    """Join the run with the dispositions.

    Returns `types` (one row per check and violation type: count, severity, action, reason), `errors` (one row per
    severity-error violation with its own disposition), and the lists that make the join fail:
    `undisposed_types`, `undisposed_errors`, `bad_actions`, `stale_types`, `stale_errors`.
    """
    runs = runs or run_checks()
    disp = disp or load_dispositions()
    vios = violations(runs)
    by_type: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for v in vios:
        by_type[(v["check"], v["type"])].append(v)

    trows, undisposed_types, bad = [], [], []
    for (chk, typ), vs in sorted(by_type.items()):
        d = (disp.get(chk) or {}).get(typ)
        sev = sorted({v["severity"] for v in vs})
        row = {"check": chk, "type": typ, "count": len(vs), "severities": sev,
               "action": d.get("action") if d else None, "reason": d.get("reason", "") if d else "",
               "sheets": sorted({v["sheet"] for v in vs if v["sheet"]})}
        if not d or not d.get("reason"):
            undisposed_types.append(f"{chk}:{typ}")
        elif d.get("action") not in ACTIONS + ("per_error",):
            bad.append(f"{chk}:{typ}: action {d.get('action')!r}")
        elif d.get("action") == "per_error" and "error" not in sev:
            bad.append(f"{chk}:{typ}: per_error but the run has no error of this type")
        trows.append(row)
    stale_types = sorted(f"{chk}:{typ}" for chk in ("erc", "drc") for typ in (disp.get(chk) or {})
                         if (chk, typ) not in by_type)

    ed = {(e["check"], e["type"], tuple(sorted(str(i) for i in e["items"]))): e for e in disp.get("errors", [])}
    erows, undisposed_errors, used = [], [], set()
    for v in vios:
        if v["severity"] != "error":
            continue
        k = (v["check"], v["type"], tuple(sorted(i["uuid8"] for i in v["items"])))
        e = ed.get(k)
        if e is not None:
            used.add(k)
        if not e or not e.get("reason") or e.get("action") not in ACTIONS:
            undisposed_errors.append(v["key"])
        erows.append({"check": v["check"], "type": v["type"], "id": e.get("id") if e else None,
                      "description": v["description"], "items": [i["description"] for i in v["items"]],
                      "pos": [i["pos"] for i in v["items"]], "key": v["key"],
                      "action": e.get("action") if e else None, "reason": e.get("reason", "") if e else ""})
    stale_errors = sorted(e["id"] for k, e in ed.items() if k not in used)
    return {"types": trows, "errors": erows, "undisposed_types": undisposed_types,
            "undisposed_errors": undisposed_errors, "bad_actions": bad, "stale_types": stale_types,
            "stale_errors": stale_errors, "n_violations": len(vios), "fresh": runs["fresh"],
            "kicad_version": runs["kicad_version"], "date": runs["date"],
            "drc_unconnected": len(runs["drc"].get("unconnected_items", [])),
            "drc_parity": len(runs["drc"].get("schematic_parity", [])),
            "exclusions_in_project": project_exclusions()}


def project_exclusions() -> list[dict]:
    """DRC exclusions stored in the project file, and whether today's run still reports their type."""
    pro = json.loads(PRO.read_text())
    out = []
    for key, note in pro["board"]["design_settings"].get("drc_exclusions", []):
        typ, _x, _y, *uu = key.split("|")
        out.append({"type": typ, "items": [u[:8] for u in uu if u and u != "0" * 36 and set(u) != {"0", "-"}],
                    "comment": note})
    return out


# ---------------------------------------------------------------- JLC limits, as the reference file prints them
# `label` is the row as printed in the reference file (a test checks every label is in it). `mark`: published (read
# from the rendered page or help article, [R]/[H]), unconfirmed (snippet or inference), unpublished (absent).
# `rule` is the key in `kicad/fmcw3.kicad_pro` board.design_settings.rules (None: the project has no such rule).
# `flag`: why the limit, or its application to this board, is not certain; empty when it is.
def _row(rule, label, limit, mark, flag="", note="", unit="mm"):
    return {"rule": rule, "label": label, "limit": limit, "mark": mark, "flag": flag, "note": note, "unit": unit}


INNER_OUTER = ("the reference file says the inner-layer / outer-layer track limit is not published separately; its "
               "capabilities rows are by copper weight and layer count only, and only the help article names 0.5 oz "
               "(and says 0.09 mm, with 3 mil at extra cost)")

JLC_LIMITS = [
    _row("min_clearance", "Min. track width and spacing (1 oz)", 0.09, "published", INNER_OUTER,
         "multilayer sub-row, 3.5 mil; 1-2 layer boards 0.10 mm. Tolerance +-20 % on the width"),
    _row("min_track_width", "Min. track width and spacing (1 oz)", 0.09, "published", INNER_OUTER,
         "same row as the spacing"),
    _row("min_clearance", "Pad to track clearance (1oz)", 0.10, "published", "",
         "0.09 mm locally for BGA pads only"),
    _row("min_clearance", "SMD pad to pad clearance (different nets)", 0.15, "published", "",
         "the DRC has one clearance for every pair; JLC asks 0.15 mm between SMD pads of different nets"),
    _row("min_via_diameter", "Via note 3 (cost)", 0.45, "published",
         "the extra charge is not published ('Amount not published'); the threshold is",
         "a 0.2 or 0.25 mm hole with a via diameter below 0.45 mm costs extra"),
    _row("min_through_hole_diameter", "Min. Via hole size/diameter", 0.15, "published", "",
         "0.15 mm hole; 0.2 mm preferred (via note 2); 0.1 / 0.15 mm holes cost extra"),
    _row("min_via_annular_width", "PTH annular ring", 0.15, "published",
         "the file does not say whether the PTH annular ring row (absolute minimum 0.15 mm, 0.20 mm recommended) "
         "also governs vias; via note 1 asks only a via diameter 0.1 mm (0.15 mm preferred) larger than the hole, "
         "which is a ring of 0.05 mm (0.075 mm), and JLC's own smallest via (0.15 / 0.25 mm) has a ring of 0.05 mm",
         "absolute minimum, 1 oz multilayer; recommended 0.20 mm"),
    _row("min_hole_clearance", "Via hole to Track", 0.20, "published", "",
         "hole edge to track; PTH to track is 0.28 mm, NPTH to track 0.2 mm"),
    _row("min_hole_clearance", "PTH to Track", 0.28, "published", "", "0.35 mm recommended"),
    _row("min_hole_clearance", "Inner layer via hole to copper clearance", 0.20, "published", "", ""),
    _row("min_hole_clearance", "Inner layer PTH pad hole to copper clearance", 0.30, "published", "", ""),
    _row("min_hole_to_hole", "Via Hole-to-Hole Spacing", 0.20, "published", "", "hole edge to hole edge"),
    _row("min_hole_to_hole", "Pad Hole-to-Hole Spacing", 0.45, "published", "", "hole edge to hole edge"),
    _row("min_copper_edge_clearance", "Routed", 0.20, "published", "",
         "copper to a routed board edge; V-cut asks 0.4 mm, which depends on how the order is panelised"),
    _row("min_copper_edge_clearance", "V-Cut", 0.40, "published", "", "applies only if the order uses V-cut"),
    _row("solder_mask_to_copper_clearance", "Soldermask Expansion", 0.09, "published", "",
         "'Keep at least 0.09 mm clearance between soldermask openings and neighboring traces'"),
    _row(None, "Soldermask bridge", 0.10, "published", "",
         "1 oz (outer copper of this stackup); the bridge for 0.5 oz is not published, and the mask is on the outer "
         "layers only. The project sets no minimum mask web (no `solder_mask_min_width`)"),
    _row("min_silk_clearance", "Pad To Silkscreen", 0.15, "published", "", ""),
    _row("min_text_height", "Minimum text height", 1.0, "published", "", "40 mil"),
    _row("min_text_thickness", "Minimum Line Width", 0.15, "published", "", "legend line width"),
    _row(None, "Minimum SMD pad", 0.25, "published", "", "0.25 x 0.25 mm; the project has no rule for it"),
    _row(None, "BGA", 0.20, "unconfirmed",
         "the page does not say what 0.2 mm is; read as the minimum BGA pad diameter by inference from note 1 only. "
         "Minimum BGA pitch: not published",
         "BGA pad to trace clearance >= 0.1 mm (0.09 mm multilayer); the project has no BGA rule"),
    _row(None, "NPTH hole size tolerance", None, "unpublished",
         "not published for rigid FR-4 (a search snippet cites +-0.05 mm from the HDI article, not opened)",
         "applies to the mounting holes"),
]


def _project_rules() -> dict:
    return json.loads(PRO.read_text())["board"]["design_settings"]["rules"]


def design_rules() -> list[dict]:
    """Every JLC row against the project's rule: meets / weaker / not_set / not_comparable, with the flag."""
    pr = _project_rules()
    out = []
    for r in JLC_LIMITS:
        v = pr.get(r["rule"]) if r["rule"] else None
        if r["limit"] is None:
            verdict = "not_comparable"
        elif r["rule"] is None or v is None:
            verdict = "not_set"
        elif v + 1e-9 >= r["limit"]:
            verdict = "meets"
        else:
            verdict = "weaker"
        flagged = bool(r["flag"]) or r["mark"] != "published"
        out.append({**r, "project": v, "verdict": verdict, "flagged": flagged})
    return out


def reference_text() -> str:
    return JLC_REF.read_text()


# ---------------------------------------------------------------- the board against the same limits
def _near(x: float, nominal: float, tol: float = 0.006) -> bool:
    return abs(x - nominal) <= tol


def jlc_extra_cost(size: float, drill: float) -> bool:
    """Via note 3: a 0.1 or 0.15 mm hole at any diameter, or a 0.2 or 0.25 mm hole with diameter below 0.45 mm."""
    if drill is None:
        return False
    if _near(drill, 0.10) or _near(drill, 0.15):
        return True
    return (_near(drill, 0.20) or _near(drill, 0.25)) and size < 0.45 - 1e-9


class _Grid:
    def __init__(self, cell: float = 2.0):
        self.c = cell
        self.d: dict[tuple[int, int], list] = collections.defaultdict(list)

    def add(self, bbox, obj):
        c = self.c
        for ix in range(int(math.floor(bbox[0] / c)), int(math.floor(bbox[2] / c)) + 1):
            for iy in range(int(math.floor(bbox[1] / c)), int(math.floor(bbox[3] / c)) + 1):
                self.d[(ix, iy)].append(obj)

    def near(self, x, y, r):
        c = self.c
        seen, out = set(), []
        for ix in range(int(math.floor((x - r) / c)), int(math.floor((x + r) / c)) + 1):
            for iy in range(int(math.floor((y - r) / c)), int(math.floor((y + r) / c)) + 1):
                for o in self.d.get((ix, iy), ()):
                    if id(o) not in seen:
                        seen.add(id(o))
                        out.append(o)
        return out


def _seg_dist(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _holes(board: EX.Board) -> list[dict]:
    hs = [{"kind": "via", "ref": "", "at": v.at, "r": v.drill / 2, "net": v.net, "drill": v.drill, "size": v.size}
          for v in board.vias]
    for p in board.pads:
        if p.drill and p.kind in ("thru_hole", "np_thru_hole"):
            hs.append({"kind": "npth" if p.kind == "np_thru_hole" else "pth", "ref": p.ref, "pad": p.number,
                       "at": p.at, "r": p.drill / 2, "net": p.net, "drill": p.drill, "size": min(p.size)})
    return hs


def hole_checks(board: EX.Board) -> dict:
    hs = _holes(board)
    # hole to track (different net, every copper layer; an arc is taken as two chords)
    g = _Grid(2.0)
    for t in board.tracks:
        segs = [(t.start, t.end)] if t.kind == "segment" else [(t.start, t.mid), (t.mid, t.end)]
        for a, b in segs:
            bb = (min(a[0], b[0]) - t.width, min(a[1], b[1]) - t.width, max(a[0], b[0]) + t.width,
                  max(a[1], b[1]) + t.width)
            g.add(bb, (a, b, t.width, t.net, t.layer))
    h2t = {"via": [], "pth": [], "npth": []}
    for h in hs:
        best = None
        for a, b, w, net, ly in g.near(h["at"][0], h["at"][1], 1.0):
            if net == h["net"] and net:
                continue
            gap = _seg_dist(h["at"][0], h["at"][1], a[0], a[1], b[0], b[1]) - h["r"] - w / 2
            if best is None or gap < best[0]:
                best = (gap, ly, net)
        if best is not None:
            h2t[h["kind"]].append({"gap": best[0], "ref": h["ref"], "at": h["at"], "layer": best[1], "net": best[2],
                                   "hole_net": h["net"]})
    # hole to hole (edge to edge)
    gh = _Grid(2.0)
    for i, h in enumerate(hs):
        gh.add((h["at"][0] - h["r"], h["at"][1] - h["r"], h["at"][0] + h["r"], h["at"][1] + h["r"]), (i, h))
    h2h = {"via-via": [], "with-pad": []}
    seen = set()
    for i, h in enumerate(hs):
        for j, o in gh.near(h["at"][0], h["at"][1], 1.0):
            if j <= i or (i, j) in seen:
                continue
            seen.add((i, j))
            gap = math.dist(h["at"], o["at"]) - h["r"] - o["r"]
            if gap > 1.0:
                continue
            kind = "via-via" if h["kind"] == "via" and o["kind"] == "via" else "with-pad"
            h2h[kind].append({"gap": gap, "a": h.get("ref") or "via", "b": o.get("ref") or "via", "at": h["at"]})

    def stat(rows, limit):
        parts = collections.Counter(f"{r['a']}/{r['b']}" for r in rows if r["gap"] < limit - 1e-9)
        gaps = [r["gap"] for r in rows]
        below = sorted((r for r in rows if r["gap"] < limit - 1e-9), key=lambda r: r["gap"])
        return {"n": len(rows), "min": min(gaps) if gaps else None, "limit": limit, "n_below": len(below),
                "by_part": dict(parts.most_common(8)),
                "worst": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k != "at"}
                          | {"at": [round(c, 2) for c in r["at"]]} for r in below[:6]]}
    return {"via_to_track": stat(h2t["via"], 0.20), "pth_to_track": stat(h2t["pth"], 0.28),
            "npth_to_track": stat(h2t["npth"], 0.20), "via_to_via": stat(h2h["via-via"], 0.20),
            "hole_to_pad_hole": stat(h2h["with-pad"], 0.45),
            "note": "gap is hole edge to track edge on any copper layer (arcs as two chords), tracks of another net "
                    "only; hole edge to hole edge for pairs closer than 1 mm"}


def _bbox_gap(a, b) -> float:
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def pad_checks(board: EX.Board) -> dict:
    smd = [p for p in board.pads if p.kind == "smd" and p.number != ""]   # "" are paste apertures
    g = _Grid(1.0)
    for p in smd:
        g.add(p.bbox, p)
    rows = []
    seen = set()
    for p in smd:
        side = "F" if "F.Cu" in p.layers else "B"
        for o in g.near((p.bbox[0] + p.bbox[2]) / 2, (p.bbox[1] + p.bbox[3]) / 2, 1.0):
            if o is p or id(o) in seen:
                continue
            if ("F.Cu" in o.layers) != ("F.Cu" in p.layers):
                continue
            if o.net == p.net and p.net:
                continue
            gap = _bbox_gap(p.bbox, o.bbox)
            if gap < 0.15 - 1e-9:
                rows.append((gap, p, o))
        seen.add(id(p))
    # a pair is seen once from each end; keep one
    uniq = {}
    for gap, p, o in rows:
        k = tuple(sorted([(p.ref, p.number), (o.ref, o.number)]))
        uniq[k] = gap
    by_ref = collections.Counter(k[0][0] if k[0][0] == k[1][0] else f"{k[0][0]}/{k[1][0]}" for k in uniq)
    small = [p for p in smd if min(p.size) < 0.25 - 1e-9]
    small_by = collections.defaultdict(list)
    for p in small:
        small_by[p.ref].append(f"{p.number} {p.size[0]:g}x{p.size[1]:g}")
    thru = [p for p in board.pads if p.kind == "thru_hole" and p.drill]
    rings = [((min(p.size) - p.drill) / 2, p) for p in thru]
    low = sorted(((r, p) for r, p in rings if r < 0.15 - 1e-9), key=lambda t: t[0])
    # via-like pad holes (small drill in a small pad): the via cost rule applied to them, flagged as an assumption
    via_like = collections.defaultdict(list)
    for p in thru:
        if p.drill < 0.45:
            via_like[(p.drill, round(min(p.size), 3))].append(p.ref)
    return {"smd_pairs_below_0p15": len(uniq), "smd_pair_min_gap": min(uniq.values()) if uniq else None,
            "smd_pairs_by_part": dict(by_ref.most_common(12)),
            "smd_pairs_below_0p1016": sum(1 for v in uniq.values() if v < 0.1016 - 1e-9),
            "smd_small": {ref: v for ref, v in sorted(small_by.items())},
            "n_smd_small": len(small),
            "pth_ring_min": min(r for r, _ in rings) if rings else None,
            "pth_ring_below_0p15": [{"ref": p.ref, "pad": p.number, "ring": round(r, 3), "drill": p.drill,
                                     "size": list(p.size)} for r, p in low[:8]],
            "n_pth_ring_below_0p15": len(low),
            "pad_holes_under_0p45": [{"drill": d, "pad_min": s, "n": len(v), "refs": sorted(set(v))[:8],
                                      "extra_cost": jlc_extra_cost(s, d)}
                                     for (d, s), v in sorted(via_like.items())],
            "note": "pad-to-pad gaps are between the pads' copper boxes in the board frame (a lower bound on the "
                    "true gap of a round or rotated pad; unnumbered paste apertures are left out)"}


def via_table(board: EX.Board) -> dict:
    c = collections.Counter((v.size, v.drill) for v in board.vias)
    rows = []
    for (size, drill), n in sorted(c.items()):
        ring = (size - drill) / 2
        rows.append({"size": size, "drill": drill, "n": n, "ring": round(ring, 4), "extra_cost": jlc_extra_cost(size, drill),
                     "margin_to_0p45": round(size - 0.45, 3),
                     "ring_below_0p15": ring < 0.15 - 1e-9, "size_minus_drill": round(size - drill, 3)})
    return {"rows": rows, "n_vias": len(board.vias), "n_extra_cost": sum(r["n"] for r in rows if r["extra_cost"]),
            "note": "a via charged extra is one with a 0.1 / 0.15 mm hole, or a 0.2 / 0.25 mm hole under 0.45 mm "
                    "(drills within 0.006 mm of those values are read as them: 0.254 is 0.25). The amount is not "
                    "published. The 0.46 mm vias clear the 0.45 mm threshold by 0.01 mm"}


def _silk(tree) -> dict:
    sizes = []

    def walk(n):
        if not isinstance(n, list):
            return
        if n and isinstance(n[0], str):
            lay = EX._kid(n, "layer")
            eff = EX._kid(n, "effects")
            if lay and eff and lay[1] in ("F.SilkS", "B.SilkS", "F.Silkscreen", "B.Silkscreen"):
                font = EX._kid(eff, "font")
                size = EX._kid(font, "size") if font else None
                th = EX._kid(font, "thickness") if font else None
                hidden = any((k is not None and (len(k) == 1 or k[1] == "yes"))
                             for k in (EX._kid(eff, "hide"), EX._kid(n, "hide")))
                if size and not hidden:
                    sizes.append((float(size[1]), float(th[1]) if th else None))
        for k in n:
            walk(k)
    walk(tree)
    return sizes


def silk_checks(tree) -> dict:
    s = _silk(tree)
    hs = [h for h, _ in s]
    ts = [t for _, t in s if t is not None]
    return {"n_text": len(s), "min_height": min(hs) if hs else None,
            "n_height_below_1p0": sum(1 for h in hs if h < 1.0 - 1e-9),
            "min_thickness": min(ts) if ts else None,
            "n_thickness_below_0p15": sum(1 for t in ts if t < 0.15 - 1e-9),
            "note": "visible text on the silkscreen layers (hidden text is skipped); JLC's minimum text height is "
                    "1.0 mm and its minimum line width 0.15 mm"}


def board_vs_jlc(board: EX.Board | None = None) -> dict:
    board = board or EX.read_board()
    tree = EX.parse_sexpr(PCB.read_text())
    tr = [t.width for t in board.tracks]
    return {"vias": via_table(board), "holes": hole_checks(board), "pads": pad_checks(board),
            "silk": silk_checks(tree), "min_track_width": min(tr) if tr else None,
            "n_tracks_below_0p09": sum(1 for w in tr if w < 0.09 - 1e-9),
            "track_widths": sorted(collections.Counter(round(w, 4) for w in tr).items())[:6]}


# ---------------------------------------------------------------- everything
def analyse(refresh: bool = False) -> dict:
    board = EX.read_board()
    return {"join": join(run_checks(refresh)), "rules": design_rules(), "board": board_vs_jlc(board)}


def main() -> int:
    r = analyse()
    j = r["join"]
    print(f"KiCad {j['kicad_version']}, run {'made now' if j['fresh'] else 'from the cache'} ({j['date']}); "
          f"{j['n_violations']} violations; DRC unconnected {j['drc_unconnected']}, parity {j['drc_parity']}")
    for t in j["types"]:
        print(f"  {t['check']:3s} {t['type']:26s} {','.join(t['severities']):8s} n={t['count']:4d} {t['action']}")
    for e in j["errors"]:
        print(f"  ERROR {e['id']} {e['type']}: {e['action']}  {' | '.join(e['items'])}")
    for k in ("undisposed_types", "undisposed_errors", "bad_actions", "stale_types", "stale_errors"):
        print(f"  {k}: {j[k]}")
    print("project exclusions in kicad/fmcw3.kicad_pro:", j["exclusions_in_project"])
    for d in r["rules"]:
        print(f"  {d['verdict']:14s} {'FLAG ' if d['flagged'] else '     '}{d['rule'] or '-':32s} "
              f"project {d['project']} vs JLC {d['limit']} ({d['label']}, {d['mark']})")
    b = r["board"]
    print("vias:", b["vias"]["rows"])
    print("holes:", {k: v for k, v in b["holes"].items() if k != "note"})
    print("pads:", b["pads"])
    print("silk:", b["silk"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
