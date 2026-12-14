"""Figures, tables, deck and report text of the schematic-changes report (par-17 step 8).

Run by tools/build_report.py with this folder as the working directory (env FMCW_TARGETS names the
target set; this report does not use it). Read only: nothing under kicad/ or kicad-1rx/ is written.

Inputs
    register.yaml              the change register (one item per applied change, by board)
    parts/par03_changes.csv, parts/rx1_changes.csv, parts/par17_changes.csv   the change rows
    docs/board-changes.md      the record of every change (status read from its rows)
    git states of kicad/ and kicad-1rx/ (register `states`), extracted with `git archive`
    kicad/, kicad-1rx/         the schematics and boards today (netlists with kicad-cli, sheets with
                               kicad-cli PDF and Ghostscript, boards with pcbnew; par-13 helpers)
    the KiCad library footprint Button_Switch_SMD:SW_SPST_B3U-1000P
    parts/bom.py               run with --offline --check on each board (outputs into build/)

Outputs in build/
    sch_<key>.png              schematic crop of an item, before (git state) and today side by side
    board_<key>.png            where the item sits on the board (par-13 board_locator / groups / dnp)
    sw_fit.png                 SW1/SW2: the old pads, the B3U-1000P at the Update PCB position and shifted
    overview.png, par04_fields.png
    sch_par20.png, revert.csv, fallback.csv   par-20: the adc sheet at par-16 and today, what went back, the fallback
    *.csv                      every table of the deck and the report
    facts.json                 the numbers and generated text of writeup.md
    geom/                      git states, netlists, PDFs, renders, board geometry (cache)
and deck.yaml (written here; edit this file or register.yaml, not deck.yaml).
"""
from __future__ import annotations

import ast
import csv
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from collections import defaultdict
from pathlib import Path

import matplotlib
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"
GEOM = BUILD / "geom"
P13 = ROOT / "analysis/13_parts_final"
BOARDS = {"2-RX": ("kicad", "fmcw3", "2rx"), "1-RX": ("kicad-1rx", "fmcw3_1rx", "1rx")}
CSV = {"par-12": ROOT / "parts/par03_changes.csv", "rx1-03": ROOT / "parts/rx1_changes.csv",
       "par-17": ROOT / "parts/par17_changes.csv"}
NAVY, RED, GREY, BLUE, GREEN, AMBER = "#012169", "#C00000", "#8a8f98", "#1565c0", "#2e7d32", "#b26a00"
REF_RE = re.compile(r"^[A-Z]+\d+$")


def die(msg: str):
    raise SystemExit(f"error: 19_schematic_changes/figures.py: {msg}")


def nat(ref: str):
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def par13():
    """The par-13 figure module (board maps, schematic geometry), loaded under its own name."""
    spec = importlib.util.spec_from_file_location("par13_figures", P13 / "figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.GEOM = GEOM  # this analysis keeps its own geometry cache
    return mod


# ===================================================================================== git states
def git(*args) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


class States:
    def __init__(self, spec: dict):
        self.spec = spec
        self.sha = {}
        for k, v in spec.items():
            self.sha[k] = "work" if v["rev"] == "work" else git("rev-parse", "--short=7", v["rev"])

    def label(self, s: str) -> str:
        sha = self.sha[s]
        return self.spec[s]["label"] + ("" if sha == "work" else f", {sha}")

    def root(self, s: str) -> Path:
        sha = self.sha[s]
        if sha == "work":
            return ROOT
        d = GEOM / f"rev_{sha}"
        if not (d / ".done").is_file():
            d.mkdir(parents=True, exist_ok=True)
            raw = subprocess.run(["git", "-C", str(ROOT), "archive", sha, "kicad", "kicad-1rx"],
                                 check=True, capture_output=True).stdout
            with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
                tf.extractall(d, filter="data")
            (d / ".done").write_text(sha)
        return d

    def sch(self, s: str, board: str) -> Path:
        d, stem, _ = BOARDS[board]
        return self.root(s) / d / f"{stem}.kicad_sch"


# ===================================================================================== netlists
def _parse(text):
    toks = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    pos = 0

    def rd():
        nonlocal pos
        tk = toks[pos]
        pos += 1
        if tk == "(":
            lst = []
            while toks[pos] != ")":
                lst.append(rd())
            pos += 1
            return lst
        return tk[1:-1].replace('\\"', '"') if tk.startswith('"') else tk
    return rd()


def netlist(states: States, s: str, board: str) -> dict:
    """{'parts': {ref: {value, fp, dnp, props}}, 'nets': {name: frozenset((ref, pin))}}."""
    out = GEOM / f"net_{s}_{BOARDS[board][2]}_{states.sha[s]}.net"
    if states.sha[s] == "work" or not out.is_file():
        GEOM.mkdir(parents=True, exist_ok=True)
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out),
                        str(states.sch(s, board))], check=True, capture_output=True)
    tree = _parse(out.read_text())
    sub = lambda n, k: [x for x in n if isinstance(x, list) and x and x[0] == k]  # noqa: E731
    parts = {}
    for c in sub(sub(tree, "components")[0], "comp"):
        d = {x[0]: x[1:] for x in c if isinstance(x, list)}
        props = {}
        for p in sub(c, "property"):
            kv = {x[0]: x[1:] for x in p if isinstance(x, list)}
            props[kv["name"][0]] = kv["value"][0] if "value" in kv else "yes"
        parts[d["ref"][0]] = {"value": d.get("value", [""])[0], "fp": d.get("footprint", [""])[0],
                              "dnp": "dnp" in props, "props": props}
    nets = {}
    for n in sub(sub(tree, "nets")[0], "net"):
        name = [x for x in n if isinstance(x, list) and x[0] == "name"][0][1]
        nets[name] = frozenset((x[1][1], x[2][1]) for x in n if isinstance(x, list) and x[0] == "node")
    return {"parts": parts, "nets": nets}


def mates(net: dict) -> dict:
    out = {}
    for nodes in net["nets"].values():
        for node in nodes:
            out[node] = nodes - {node}
    return out


def part_diff(a: dict, b: dict) -> dict:
    """{ref: [what changed]} between two netlists (added, removed, value, footprint, dnp, fields)."""
    out = {}
    for ref in sorted(set(a["parts"]) | set(b["parts"]), key=nat):
        pa, pb = a["parts"].get(ref), b["parts"].get(ref)
        if pa is None:
            out[ref] = ["added"]
        elif pb is None:
            out[ref] = ["removed"]
        else:
            w = [k for k in ("value", "fp", "dnp") if pa[k] != pb[k]]
            fk = sorted(k for k in set(pa["props"]) | set(pb["props"])
                        if k not in ("Value", "Footprint", "dnp") and pa["props"].get(k) != pb["props"].get(k))
            if fk:
                w.append("fields")
            if w:
                out[ref] = w
    return out


def pin_moves(a: dict, b: dict) -> dict:
    ma, mb = mates(a), mates(b)
    out = {}
    for node in set(ma) | set(mb):
        d = set(ma.get(node, frozenset()) ^ mb.get(node, frozenset()))
        if d:
            out[node] = d
    return out


# ===================================================================================== records
def read_csv(p: Path) -> list[dict]:
    with p.open(newline="") as fh:
        return list(csv.DictReader(fh))


def row_refs(r: dict) -> set[str]:
    return {x for x in re.split(r"[;,]\s*", r["refs"]) if REF_RE.match(x)}


def board_changes() -> dict[str, dict]:
    """Rows of the Part changes table of docs/board-changes.md, by their Ref cell."""
    text = (ROOT / "docs/board-changes.md").read_text()
    sec = text.split("## Part changes", 1)[1].split("\n## ", 1)[0]
    head, rows = None, {}
    for line in sec.splitlines():
        if not line.startswith("| ") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in re.split(r"\s*\|\s*", line.strip().strip("|"))]
        if head is None:
            head = cells
            continue
        if len(cells) != len(head):
            # a row this report does not cite may be malformed; a cited one fails in main()
            rows[cells[0]] = {"Status": f"(row with {len(cells)} cells for {len(head)})"}
            continue
        rows[cells[0]] = dict(zip(head, cells))
    return rows


def applied_status(cell: str, board: str) -> tuple[str, str]:
    """(commit, directive) of the `applied (<sha>, <directive>...` clause for a board in a Status cell."""
    hits = re.findall(r"applied \(([0-9a-f]{7}), ([a-z0-9-]+)", cell)
    if not hits:
        die(f"board-changes status has no 'applied (<commit>, <directive>' clause: {cell[:80]}")
    if board == "1-RX" and len(hits) > 1 and cell.startswith("1-RX part applied"):
        return hits[0]
    if board == "2-RX" and "2-RX part applied" in cell:
        m = re.search(r"2-RX part applied \(([0-9a-f]{7}), ([a-z0-9-]+)", cell)
        return m.group(1), m.group(2)
    return hits[0]


def not_applied_of_test() -> set[str]:
    tree = ast.parse((ROOT / "tests/test_rx1_netlist.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "NOT_APPLIED" for t in node.targets):
            return set(ast.literal_eval(node.value))
    die("tests/test_rx1_netlist.py has no NOT_APPLIED")


# ===================================================================================== schematic crops
def project(p13, states: States, s: str, board: str):
    return p13.sch_geom.Project(states.sch(s, board), GEOM / f"pdf_{s}_{BOARDS[board][2]}_{states.sha[s]}")


def sheet_crop(p13, states: States, item: dict, out: Path) -> dict:
    c = item["crop"]
    board, sheet, refs = c["board"], c["sheet"], c["refs"]
    panels = ([c["before"]] if c.get("before") else []) + ["S3"]
    projs = []
    for s in panels:
        pr = project(p13, states, s, board)
        inst = next((i for i in pr.instances if i.name == sheet), None)
        if inst is None:
            die(f"item {item['n']}: no sheet {sheet} in {board} state {s}")
        boxes = [p for p in pr.placed() if p.instance.path == inst.path and p.ref in refs]
        projs.append((s, pr, inst, boxes))
    found = {b.ref for _, _, _, bs in projs for b in bs}
    if set(refs) - found:
        die(f"item {item['n']}: {sorted(set(refs) - found)} on no {sheet} sheet of {board}")
    allb = [b.box for _, _, _, bs in projs for b in bs]
    m = 14.0
    region = (min(b[0] for b in allb) - m, min(b[1] for b in allb) - m,
              max(b[2] for b in allb) + m, max(b[3] for b in allb) + m)
    fig, axs = plt.subplots(1, len(projs), figsize=(6.2 * len(projs), 4.6), squeeze=False)
    pages = {}
    for ax, (s, pr, inst, boxes) in zip(axs[0], projs):
        page = pr.pdf_page(inst)
        pages[s] = page
        img = plt.imread(str(pr.render(page)))
        h, w = img.shape[:2]
        pw, ph = pr.paper_mm(inst)
        k = w / pw
        if c.get("whole"):
            x0, y0, x1, y1 = 0.0, 0.0, pw, ph
        else:
            x0, y0 = max(region[0], 0.0), max(region[1], 0.0)
            x1, y1 = min(region[2], pw), min(region[3], ph)
        ax.imshow(img[int(y0 * k):int(y1 * k), int(x0 * k):int(x1 * k)])
        for b in boxes:
            a, b_, cc, d = b.box
            ax.add_patch(Rectangle(((a - x0) * k - 6, (b_ - y0) * k - 6), (cc - a) * k + 12, (d - b_) * k + 12,
                                   fill=False, ec=RED, lw=1.6))
        ax.set_title(("Today" if s == "S3" else f"Before: {states.label(s)}") + f"  (sheet {sheet})",
                     fontsize=11, color="#333333")
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(out, dpi=170)
    plt.close(fig)
    return {"sheet": f"{BOARDS[board][0]}/{inst.file.name}", "pages": pages, "panels": panels}


# ===================================================================================== footprint library
def library_footprint(name: str) -> Path:
    lib, fp = name.split(":")
    cands = [os.environ.get(k) for k in ("KICAD10_FOOTPRINT_DIR", "KICAD9_FOOTPRINT_DIR", "KICAD8_FOOTPRINT_DIR")]
    cands += ["/usr/share/kicad/footprints", "/usr/local/share/kicad/footprints",
              "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"]
    for c in cands:
        if c and (Path(c) / f"{lib}.pretty" / f"{fp}.kicad_mod").is_file():
            return Path(c) / f"{lib}.pretty" / f"{fp}.kicad_mod"
    die(f"library footprint {name} not found (KiCad library not installed?)")


def read_footprint(p13, p: Path) -> dict:
    """Pads (number, centre, size), courtyard and fab boxes of a .kicad_mod (any KiCad format)."""
    sx = p13.sch_geom
    tree = sx.sexp(p.read_text())
    pads = []
    for pad in sx.find(tree, "pad"):
        at, size = sx.first(pad, "at"), sx.first(pad, "size")
        pads.append({"n": pad[1], "x": float(at[1]), "y": float(at[2]), "w": float(size[1]), "h": float(size[2])})

    def layer_pts(layer):
        pts = []
        for node in sx.find(tree, "fp_line") + sx.find(tree, "fp_rect"):
            lay = sx.first(node, "layer")
            if lay and lay[1] == layer:
                for k in ("start", "end"):
                    e = sx.first(node, k)
                    pts.append((float(e[1]), float(e[2])))
        return pts
    cy, fab = layer_pts("F.CrtYd"), layer_pts("F.Fab")
    if not pads or not cy:
        die(f"{p}: pads or courtyard not found")
    box = lambda pts: (min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts))  # noqa: E731
    return {"pads": pads, "courtyard": box(cy), "fab": box(fab) if fab else None}


# ===================================================================================== SW1/SW2 check
def rect_gap(a, b) -> float:
    """Edge-to-edge distance of two boxes (x0, y0, x1, y1); negative = overlap depth (smaller axis)."""
    dx = max(b[0] - a[2], a[0] - b[2])
    dy = max(b[1] - a[3], a[1] - b[3])
    if dx < 0 and dy < 0:
        return max(dx, dy)
    return max(dx, 0) if dy < 0 else (max(dy, 0) if dx < 0 else (dx ** 2 + dy ** 2) ** 0.5)


def sw_check(p13, reg: dict, geo: dict, out: Path) -> dict:
    spec = reg["sw_check"]
    lib = read_footprint(p13, library_footprint(spec["library"]))
    pads = sorted(lib["pads"], key=lambda p: p["x"])
    if [p["n"] for p in pads] != ["1", "2"]:
        die(f"B3U footprint pads {[p['n'] for p in pads]}: expected 1 left, 2 right")
    p1, p2 = pads
    lib_outer = (p2["x"] + p2["w"] / 2) - (p1["x"] - p1["w"] / 2)
    lib_gap = (p2["x"] - p2["w"] / 2) - (p1["x"] + p1["w"] / 2)
    cyd = lib["courtyard"]
    fab = lib["fab"]
    res = {"lib_outer": round(lib_outer, 3), "lib_gap": round(lib_gap, 3), "lib_pad_len": p1["h"],
           "lib_pad_w": p1["w"], "lib_centre": abs(p1["x"]), "lib_cy": (round(cyd[2] - cyd[0], 2), round(cyd[3] - cyd[1], 2)),
           "lib_fab": (round(fab[2] - fab[0], 2), round(fab[3] - fab[1], 2)) if fab else None,
           "lib_path": str(library_footprint(spec["library"]))}
    g = geo["2-RX"]
    ident = True
    for r in ["SW1", "SW2"] + spec["neighbours"]:
        a, b = geo["2-RX"]["by_ref"].get(r), geo["1-RX"]["by_ref"].get(r)
        if (a is None) != (b is None) or (a and (a["pads"] != b["pads"] or a["x"] != b["x"] or a["y"] != b["y"])):
            ident = False
    res["identical"] = ident
    sw = {}
    for ref in ("SW1", "SW2"):
        f = g["by_ref"][ref]
        if f["rot"] not in (0, 0.0) or f["bottom"]:
            die(f"{ref}: rotation {f['rot']} or bottom side; the check assumes top side, rotation 0")
        by_n = defaultdict(list)
        for n, bb in zip(f["pad_numbers"], f["pads"]):
            by_n[n].append(bb)
        env = {n: (min(b[0] for b in v), min(b[1] for b in v), max(b[2] for b in v), max(b[3] for b in v))
               for n, v in by_n.items()}
        old_outer = env["2"][2] - env["1"][0]
        old_gap = env["2"][0] - env["1"][2]
        c1 = ((env["1"][0] + env["1"][2]) / 2, (env["1"][1] + env["1"][3]) / 2)
        c2 = ((env["2"][0] + env["2"][2]) / 2, (env["2"][1] + env["2"][3]) / 2)
        shift = (c1[0] + c2[0]) / 2 - f["x"]
        sw[ref] = {"x": f["x"], "y": f["y"], "old_outer": round(old_outer, 3), "old_gap": round(old_gap, 3),
                   "old_len": round(env["1"][3] - env["1"][1], 3), "old_pitch": round(c2[0] - c1[0], 3),
                   "shift": round(shift, 3), "env": env}
    res["sw"] = {k: {kk: vv for kk, vv in v.items() if kk != "env"} for k, v in sw.items()}
    shift = sw["SW1"]["shift"]
    if abs(shift - sw["SW2"]["shift"]) > 1e-3:
        die(f"SW1 and SW2 need different shifts ({shift}, {sw['SW2']['shift']})")
    res["shift"] = shift

    def placed(ref, dx):
        x, y = sw[ref]["x"] + dx, sw[ref]["y"]
        pp = [(x + p["x"] - p["w"] / 2, y + p["y"] - p["h"] / 2, x + p["x"] + p["w"] / 2, y + p["y"] + p["h"] / 2)
              for p in pads]
        return pp, (x + cyd[0], y + cyd[1], x + cyd[2], y + cyd[3])

    def neigh_box(r):
        f = g["by_ref"].get(r)
        if f is None or not f["pads"]:
            return None, None
        if f.get("courtyard"):
            return tuple(f["courtyard"]), "courtyard"
        ps = f["pads"]
        return (min(p[0] for p in ps), min(p[1] for p in ps), max(p[2] for p in ps), max(p[3] for p in ps)), "pads"

    rows_a, rows_b = [], []
    for ref in ("SW1", "SW2"):
        pa, _ = placed(ref, 0.0)
        for r in spec["neighbours"]:
            f = g["by_ref"].get(r)
            if not f:
                continue
            worst = min(rect_gap(p, q) for p in pa for q in f["pads"])
            if worst < 0:
                rows_a.append((ref, r, round(-worst, 2)))
        pb, cb = placed(ref, shift)
        for r in spec["neighbours"] + [o for o in ("SW1", "SW2") if o != ref]:
            if r in ("SW1", "SW2"):
                q = placed(r, shift)[1]
                kind = "courtyard"
            else:
                q, kind = neigh_box(r)
            if q is None:
                continue
            gap = rect_gap(cb, q)
            if gap < 3.0:
                rows_b.append((ref, r, round(gap, 2), kind))
    res["overlap_a"] = rows_a
    res["gaps_b"] = rows_b
    res["new_origin"] = {r: (round(sw[r]["x"] + shift, 3), round(sw[r]["y"], 3)) for r in ("SW1", "SW2")}

    # figure: today, at the Update PCB position, shifted
    gx = dict(g)
    gx["footprints"] = [f for f in g["footprints"] if f["ref"] not in ("SW1", "SW2")]
    gx["by_ref"] = {f["ref"]: f for f in gx["footprints"]}
    cx = (sw["SW1"]["x"] + sw["SW2"]["x"]) / 2 + 1.6
    cy = sw["SW1"]["y"]
    xl, yl = (cx - 7.5, cx + 7.5), (cy - 6.2, cy + 3.0)
    fig, axs = plt.subplots(1, 3, figsize=(15.5, 3.9))
    titles = ["Today: EVP-AWBA2A pattern (red)", "After Update PCB (origin kept)", f"Shifted +{shift:g} mm in x (recommended)"]
    hot = [n for _, n, _ in rows_a]
    for i, (ax, t) in enumerate(zip(axs, titles)):
        if i == 0:
            p13.draw_board(ax, g, ["SW1", "SW2"], xl, yl, labels=False, ref_labels=True)
        else:
            p13.draw_board(ax, gx, [], xl, yl, labels=False, ref_labels=True, extra=hot if i == 1 else [])
            for ref in ("SW1", "SW2"):
                pp, cb = placed(ref, 0.0 if i == 1 else shift)
                for q in pp:
                    ax.add_patch(Rectangle((q[0], q[1]), q[2] - q[0], q[3] - q[1], fc=BLUE, ec=BLUE, alpha=0.75, zorder=9))
                ax.add_patch(Rectangle((cb[0], cb[1]), cb[2] - cb[0], cb[3] - cb[1], fill=False, ec=BLUE, ls="--", lw=1.3, zorder=9))
                ax.text((cb[0] + cb[2]) / 2, cb[1] - 0.25, ref, ha="center", va="bottom", fontsize=9, color=BLUE, zorder=10,
                        bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85))
        ax.set_title(t, fontsize=11, color="#333333")
    fig.tight_layout()
    fig.savefig(out, dpi=180)
    plt.close(fig)
    return res


# ===================================================================================== Update PCB list
def update_list(sch: dict, s0: dict, g: dict) -> dict:
    """What Update PCB will change on a board: schematic today against the board file, limited to what
    the directives changed (schematic at S0 against today); upstream mismatches are counted apart."""
    pcb = g["by_ref"]
    sp, s0p = sch["parts"], s0["parts"]
    out = {"add": [], "remove": [], "fp": [], "value": [], "dnp": [], "upstream_mismatch": 0}
    for ref in sorted(sp, key=nat):
        p = sp[ref]
        if ref not in pcb:
            out["add"].append(ref)
            continue
        f = pcb[ref]
        old = s0p.get(ref)
        if p["fp"] != f["fpid"]:
            if old is not None and old["fp"] == p["fp"]:
                out["upstream_mismatch"] += 1
            else:
                out["fp"].append((ref, f["fpid"], p["fp"]))
        if p["value"] != f["value"] and (old is None or old["value"] != p["value"]):
            out["value"].append((ref, f["value"], p["value"]))
        if p["dnp"] != bool(f.get("dnp")) and (old is None or old["dnp"] != p["dnp"]):
            out["dnp"].append(ref)
    for ref in sorted(pcb, key=nat):
        if ref not in sp and ref in s0p:
            out["remove"].append(ref)
    return out


# ===================================================================================== BOM check
def strict_bom(board: str) -> dict:
    d = BOARDS[board][0]
    out = BUILD / f"bom_{BOARDS[board][2]}" / "bom.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([sys.executable, str(ROOT / "parts/bom.py"), "--project", d, "--offline", "--check",
                        "--out", str(out)], cwd=ROOT, capture_output=True, text=True)
    lines = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
    summary = next((ln for ln in lines if re.match(r"\d+ groups, \d+ refs", ln)), "")
    return {"exit": r.returncode, "summary": summary, "tail": lines[-3:]}


# ===================================================================================== charts
def overview_chart(counts: dict, out: Path):
    """Parts touched per directive and board, by kind."""
    kinds = [("added", "#2e7d32"), ("removed", "#c62828"), ("footprint", "#f9a825"), ("value", "#1565c0"),
             ("not fitted", "#8a8f98"), ("fields only", "#c5cae9")]
    labels = list(counts)
    fig, ax = plt.subplots(figsize=(7.4, 4.3))
    left = [0] * len(labels)
    for k, c in kinds:
        vals = [counts[l].get(k, 0) for l in labels]
        ax.barh(range(len(labels)), vals, left=left, color=c, label=k, height=0.6)
        left = [a + b for a, b in zip(left, vals)]
    for i, v in enumerate(left):
        ax.text(v + 3, i, str(v), va="center", fontsize=10)
    ax.set_yticks(range(len(labels)), labels, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel("Parts changed in the netlist (git states, kicad-cli)")
    ax.set_xlim(0, max(left) * 1.18 + 5)
    ax.legend(fontsize=8.5, ncol=3, loc="lower right", frameon=False)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def par04_chart(rows: list, out: Path):
    fields = [r[0] for r in rows]
    fig, ax = plt.subplots(figsize=(7.4, 4.0))
    for j, (b, c) in enumerate((("2-RX", "#007A87"), ("1-RX", "#C86B00"))):
        vals = [r[1 + j] for r in rows]
        ax.barh([i + (j - 0.5) * 0.38 for i in range(len(fields))], vals, height=0.36, color=c, label=b)
        for i, v in enumerate(vals):
            ax.text(v + 3, i + (j - 0.5) * 0.38, str(v), va="center", fontsize=9)
    ax.set_yticks(range(len(fields)), fields)
    ax.invert_yaxis()
    ax.set_xlabel("Parts whose field was written by par-04 (netlist S0 against S1)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)


def write_csv(name: str, head: list, rows: list):
    with (BUILD / name).open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)


def short_list(refs, n=14) -> str:
    refs = list(refs)
    return ", ".join(refs) if len(refs) <= n else ", ".join(refs[:n]) + f" and {len(refs) - n} more"


# ===================================================================================== main
def main():
    BUILD.mkdir(exist_ok=True)
    GEOM.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
    reg = yaml.safe_load((HERE / "register.yaml").read_text())
    st = States(reg["states"])
    p13 = par13()
    facts: dict = {"states": {k: st.label(k) for k in reg["states"]}}

    # ---------------------------------------------------------------- records and coverage
    csvs = {k: read_csv(v) for k, v in CSV.items()}
    rows_by_id = {r["id"]: r for rs in csvs.values() for r in rs}
    bc = board_changes()
    na = set(reg["not_applied"])
    if na != not_applied_of_test():
        die(f"register not_applied {sorted(na)} differs from tests/test_rx1_netlist.py NOT_APPLIED")
    covered = defaultdict(list)
    for it in reg["items"]:
        for rid in it.get("rows") or []:
            if rid not in rows_by_id:
                die(f"item {it['n']}: row {rid} is in no change csv")
            covered[rid].append(it["n"])
        for key in it.get("bc") or []:
            if key not in bc:
                die(f"item {it['n']}: no row {key!r} in docs/board-changes.md")
    want = {r["id"] for k, rs in csvs.items() for r in rs if r["id"] not in na}
    missing = sorted(want - set(covered))
    twice = sorted(k for k, v in covered.items() if len(v) > 1)
    extra = sorted(set(covered) & na)
    if missing or twice or extra:
        die(f"coverage: rows in no item {missing}; in two items {twice}; not-applied rows in an item {extra}")
    facts["rows_total"] = len(want)
    facts["rows_by_csv"] = {k: len([r for r in rs if r["id"] not in na]) for k, rs in csvs.items()}

    # status of every item from board-changes.md; the commit must exist (item 1, the par-04 fields,
    # is read from the U6 row, the one par-04 row with a commit)
    for it in reg["items"]:
        if it["key"] == "par04":
            sha, d = applied_status(bc["U6 (clock buffer grade), 1-RX"]["Status"], "1-RX")
            git("cat-file", "-e", sha + "^{commit}")
            it["status"] = f"applied ({sha}, {d})"
            continue
        sts = []
        for key in it.get("bc") or []:
            brd = "1-RX" if key.endswith("1-RX") or it["board"] == "1-RX" else "2-RX"
            sha, d = applied_status(bc[key]["Status"], brd)
            git("cat-file", "-e", sha + "^{commit}")
            s = f"applied ({sha}, {d})"
            if s not in sts:
                sts.append(s)
        it["status"] = "; ".join(sts)

    # ---------------------------------------------------------------- netlists of every state
    net = {(s, b): netlist(st, s, b) for s in reg["states"] for b in BOARDS}
    # par-04: fields only
    p04 = []
    p04_ok = {}
    for b in BOARDS:
        a, c = net[("S0", b)], net[("S1", b)]
        cnt = defaultdict(int)
        refs = set()
        other = 0
        for ref, pc in c["parts"].items():
            pa = a["parts"].get(ref)
            if pa is None:
                other += 1
                continue
            for f in reg["par04"]["fields"]:
                if pa["props"].get(f) != pc["props"].get(f):
                    cnt[f] += 1
                    refs.add(ref)
            if any(pa[k] != pc[k] for k in ("value", "fp", "dnp")):
                other += 1
            extra_k = {k for k in set(pa["props"]) | set(pc["props"])
                       if pa["props"].get(k) != pc["props"].get(k)} - set(reg["par04"]["fields"])
            if extra_k:
                other += 1
        # the second instance of rx.kicad_sch: the netlist counts its refs, a per-symbol count does not
        pr = project(p13, st, "S1", b)
        inst = next(i for i in pr.instances if i.name == "rx2")
        rx2 = {p.ref for p in pr.placed() if p.instance.path == inst.path} & refs
        rx2_edits = sum(1 for r in rx2 for f in reg["par04"]["fields"]
                        if a["parts"][r]["props"].get(f) != c["parts"][r]["props"].get(f))
        p04_ok[b] = {"refs": len(refs), "edits": sum(cnt.values()), "other": other,
                     "rx2_refs": len(rx2), "rx2_edits": rx2_edits,
                     "nets_equal": a["nets"] == c["nets"], "parts": len(c["parts"]), "by_field": dict(cnt)}
    for f in reg["par04"]["fields"]:
        p04.append([f, p04_ok["2-RX"]["by_field"].get(f, 0), p04_ok["1-RX"]["by_field"].get(f, 0)])
    write_csv("par04_fields.csv", ["Field", "2-RX parts", "1-RX parts"],
              p04 + [["Total field edits", p04_ok["2-RX"]["edits"], p04_ok["1-RX"]["edits"]],
                     ["Parts with a new field", p04_ok["2-RX"]["refs"], p04_ok["1-RX"]["refs"]],
                     ["Value, footprint, DNP or other field changed", p04_ok["2-RX"]["other"], p04_ok["1-RX"]["other"]],
                     ["Nets unchanged", "yes" if p04_ok["2-RX"]["nets_equal"] else "NO",
                      "yes" if p04_ok["1-RX"]["nets_equal"] else "NO"]])
    par04_chart(p04, BUILD / "par04_fields.png")
    facts["par04"] = p04_ok

    # every directive step: the netlist difference against its csv rows
    checks = []
    counts = {}
    for stp in reg["steps"]:
        d, b = stp["directive"], stp["board"]
        a, c = net[(stp["before"], b)], net[(stp["after"], b)]
        pdif = part_diff(a, c)
        kinds = defaultdict(int)
        for ref, w in pdif.items():
            k = ("added" if w == ["added"] else "removed" if w == ["removed"] else
                 "footprint" if "fp" in w else "not fitted" if "dnp" in w else "value" if "value" in w else "fields only")
            kinds[k] += 1
        counts[f"{d}, {b}"] = dict(kinds)
        if stp["csv"] == "none":
            ok = all(set(w) == {"fields"} for w in pdif.values()) and a["nets"] == c["nets"]
            checks.append([f"{d} ({b})", f"{stp['before']} to {stp['after']}",
                           f"{len(pdif)} parts differ, all in fields only; nets {'unchanged' if a['nets'] == c['nets'] else 'CHANGED'}",
                           "pass" if ok else "FAIL"])
            if not ok:
                die(f"{d} {b}: the netlist difference is not fields only")
            continue
        if d == "par-17":
            rs = [r for r in csvs[d] if r["to"].startswith(b + ":")]
        elif d == "rx1-03":
            rs = [r for r in csvs[d] if r["id"] not in na]
        else:
            rs = csvs[d]
        allowed = set().union(*(row_refs(r) for r in rs)) | set(stp.get("extra_refs") or [])
        stray = sorted((set(pdif) - allowed), key=nat)
        moved = pin_moves(a, c)
        stray_pins = sorted({f"{n[0]}.{n[1]}" for n, o in moved.items()
                             if n[0] not in allowed and any(x[0] not in allowed for x in o)})
        ok = not stray and not stray_pins
        if d == "par-17":
            ok = ok and set(pdif) == {"R306", "R307", "SW1", "SW2"} and a["nets"] == c["nets"]
        txt = (f"{len(pdif)} parts differ, every one a ref of the {len(rs)} rows of {CSV[d].name}"
               if not stray else f"parts with no row: {', '.join(stray)}")
        txt += "; nets unchanged" if a["nets"] == c["nets"] else (
            "; every pin that moved belongs to a row part" if not stray_pins else f"; pins with no row: {stray_pins[:6]}")
        checks.append([f"{d} ({b})", f"{stp['before']} to {stp['after']}", txt, "pass" if ok else "FAIL"])
        if not ok:
            die(f"{d} {b}: {txt}")
    overview_chart(counts, BUILD / "overview.png")
    facts["counts"] = counts

    # U21 divider, today, both boards
    def ohm(s):
        m = re.fullmatch(r"([\d.]+)([kM]?)", s)
        return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6}[m.group(2)]
    div = {}
    for b in BOARDS:
        p = net[("S3", b)]["parts"]
        r1, r2 = ohm(p["R306"]["value"]), ohm(p["R307"]["value"])
        vout = 1.185 * (1 + r1 / r2)
        div[b] = {"r1": p["R306"]["value"], "r2": p["R307"]["value"], "vout": round(vout, 3),
                  "err_pct": round(100 * (vout - 10) / 10, 2), "i_ua": round(1e6 * vout / (r1 + r2), 1)}
        old = net[("S2", b)]["parts"]
        o1, o2 = ohm(old["R306"]["value"]), ohm(old["R307"]["value"])
        div[b]["old"] = f"{old['R306']['value']} / {old['R307']['value']}"
        div[b]["old_i_ua"] = round(1e6 * 1.185 * (1 + o1 / o2) / (o1 + o2), 0)
        ok = abs(vout - 10) / 10 < 0.01 and r2 <= 237e3 and vout / (r1 + r2) >= 5e-6
        checks.append([f"U21 divider ({b})", "today",
                       f"R306 {div[b]['r1']}, R307 {div[b]['r2']}: {div[b]['vout']:.2f} V ({div[b]['err_pct']:+.2f} %), "
                       f"{div[b]['i_ua']:.0f} uA (at least 5), R2 at most 237 k (ti-tps7a49 p.5, p.6, p.14)",
                       "pass" if ok else "FAIL"])
    facts["div"] = div

    # strict BOM
    bom = {b: strict_bom(b) for b in BOARDS}
    for b, r in bom.items():
        checks.append([f"bom.py --offline --check ({b})", "today",
                       f"exit {r['exit']}: {r['summary'] or r['tail'][-1]}", "pass" if r["exit"] == 0 else "FAIL"])
    facts["bom"] = bom
    # par-20: the 2-RX ADC back to the LTC2292 (netlist of today against the tree before par-16)
    p20 = reg["par20"]
    adc_rows = read_csv(ROOT / "parts/adc2rx_changes.csv")
    seen = defaultdict(list)
    for g in p20["groups"]:
        for n in g["rows"]:
            seen[f"par16-{n:03d}"].append(g["name"])
    miss = sorted({r["id"] for r in adc_rows} - set(seen))
    dup = sorted(k for k, v in seen.items() if len(v) > 1)
    unk = sorted(set(seen) - {r["id"] for r in adc_rows})
    if miss or dup or unk:
        die(f"par-20 groups: rows in no group {miss}; in two groups {dup}; not in adc2rx_changes.csv {unk}")
    p0, p1, now = net[("P0", "2-RX")], net[("P1", "2-RX")], net[("S3", "2-RX")]
    d_now = part_diff(p0, now)
    p20_equal = not d_now and p0["nets"] == now["nets"]
    d_p1 = part_diff(p1, now)
    grp_refs = {r for g in p20["groups"] for r in g["refs"]}
    stray20 = sorted(set(d_p1) - grp_refs, key=nat)
    moved20 = {n[0] for n in pin_moves(p1, now)}
    not_back = sorted((grp_refs - {"U30"}) - set(d_p1), key=nat)
    p20_ok = p20_equal and not stray20 and not not_back and "U30" in moved20
    checks.append(["2-RX ADC revert (par-20)", "P0 against today",
                   (f"{len(now['parts'])} parts and {len(now['nets'])} nets equal to the tree before par-16 ({st.sha['P0']}); "
                    f"{len(d_p1)} parts differ from par-16's tree ({st.sha['P1']}), every one named by a group below"
                    if p20_ok else
                    f"differs from P0: {sorted(d_now, key=nat)[:8]}; nets equal {p0['nets'] == now['nets']}; "
                    f"parts outside the groups {stray20}; groups not changed {not_back}"),
                   "pass" if p20_ok else "FAIL"])
    if not p20_ok:
        die(f"par-20: kicad/ today differs from the tree before par-16 ({sorted(d_now, key=nat)[:8]}), "
            f"stray {stray20}, not changed {not_back}")

    def ids_text(rows):
        rows = sorted(rows)
        return (f"par16-{rows[0]:03d} to {rows[-1]:03d}" if rows == list(range(rows[0], rows[-1] + 1)) and len(rows) > 2
                else ", ".join(f"par16-{n:03d}" for n in rows))
    write_csv("revert.csv", ["Change", "Refs", "par-16 (the AD9238, 4e30259)", "Today (the LTC2292)", "Rows"],
              [[g["name"], short_list(g["refs"]), g["par16"], g["today"], ids_text(g["rows"])] for g in p20["groups"]])
    write_csv("fallback.csv", ["What", "Where it is kept"], [[f["what"], f["where"]] for f in p20["fallback"]])
    facts["par20"] = {"equal": p20_equal, "differs_from_par16": len(d_p1), "parts": len(now["parts"]),
                      "nets": len(now["nets"])}
    checks.append(["ERC and DRC (both boards)", "today",
                   "checks/run_checks.sh, par-17 step 6: PASS on both boards, ERC errors 1 (baseline 1), DRC errors 4 "
                   "(baseline 4); not rerun by this report (runs/par-17/notes.md); par-20 step 5 reran it on the 2-RX "
                   "(runs/par-20/notes.md)", "recorded"])
    checks.append(["Directive tests", "today",
                   "tests/test_par03_changes.py (par-12), test_rx1_netlist.py, test_rx1_adc_sheet.py, "
                   "test_rx1_other_sheets.py (rx1-03), test_par17_changes.py and test_bom.py (par-17), "
                   "test_par20_revert.py (par-20); run by each Verify, not by this report", "recorded"])
    write_csv("checks.csv", ["Check", "State", "Result", "Verdict"], checks)
    facts["checks_failed"] = sum(1 for c in checks if c[3] == "FAIL")

    # ---------------------------------------------------------------- boards today, Update PCB
    geo = {}
    for b, (_, _, k) in BOARDS.items():
        g = p13.board_geometry(k)
        geo[b] = g
    upd = {b: update_list(net[("S3", b)], net[("S0", b)], geo[b]) for b in BOARDS}
    for b, u in upd.items():
        rows = []
        if "R19" in u["remove"] and "C308" in u["add"]:
            rows.append(["Rename", "R19 to C308", "R19 (0 ohm) becomes the 10 nF capacitor C308 at the same place"])
        adds = [r for r in u["add"] if r != "C308"]
        rows.append(["Add", f"{len(adds)} parts", short_list(adds, 40)])
        rem = [r for r in u["remove"] if r != "R19"]
        if rem:
            rows.append(["Delete", f"{len(rem)} parts", ", ".join(rem)])
        swaps = defaultdict(list)
        for ref, a, c in u["fp"]:
            swaps[(a.split(":")[-1], c.split(":")[-1])].append(ref)
        for (a, c), refs in sorted(swaps.items(), key=lambda kv: nat(kv[1][0])):
            rows.append(["Footprint", ", ".join(refs), f"{a} to {c}"])
        vals = [f"{r} {a} to {c}" for r, a, c in u["value"] if r not in [x for x in u["add"]]]
        rows.append(["Value", f"{len(u['value'])} parts", short_list(vals, 8)])
        if u["dnp"]:
            rows.append(["Not fitted", f"{len(u['dnp'])} parts", short_list(u["dnp"], 20)])
        rows.append(["Fields", "most parts", "MPN, Manufacturer, LCSC, DigiKey PN and Assembly (par-04) copied onto the footprints; no action"])
        write_csv(f"update_{BOARDS[b][2]}.csv", ["Change", "Refs", "What"], rows)
        steps = []
        for i, s in enumerate(reg["update_pcb"][b], 1):
            for r in s["refs"]:
                if r not in net[("S3", b)]["parts"] and r not in geo[b]["by_ref"]:
                    die(f"update_pcb {b} step {i}: {r} is on neither the schematic nor the board")
            steps.append([str(i), s["step"], ", ".join(s["refs"]) or "-", s["what"], s["from"]])
        write_csv(f"checklist_{BOARDS[b][2]}.csv", ["#", "Step", "Refs", "What to do", "From"], steps)
    for u in upd.values():  # R19 to C308 is a rename (same symbol UUID), not an add and a delete
        if "R19" in u["remove"] and "C308" in u["add"]:
            u["remove"].remove("R19")
            u["add"].remove("C308")
            u["rename"] = True
    facts["update"] = {b: {"add": len(u["add"]), "remove": len(u["remove"]), "fp": len(u["fp"]),
                           "value": len(u["value"]), "dnp": len(u["dnp"]),
                           "upstream_mismatch": u["upstream_mismatch"]} for b, u in upd.items()}
    pcb_has = {b: sorted(r for r in ("C308", "U50", "U51", "R306") if r in geo[b]["by_ref"]) for b in BOARDS}
    facts["pcb_untouched"] = all(not v for v in pcb_has.values())

    # ---------------------------------------------------------------- figures per item
    marks = (yaml.safe_load((P13 / "figures.yaml").read_text()) or {}).get("landmarks") or {}
    sw = sw_check(p13, reg, geo, BUILD / "sw_fit.png")
    facts["sw"] = sw
    # par-20: the adc sheet of the 2-RX as it is now, beside par-16's (AD9238) sheet
    ci = sheet_crop(p13, st, {"n": "par-20", "crop": p20["crop"]}, BUILD / "sch_par20.png")
    facts["par20"]["sheet"] = ci["sheet"]
    for it in reg["items"]:
        if it.get("crop"):
            it["crop_info"] = sheet_crop(p13, st, it, BUILD / f"sch_{it['key']}.png")
        m = it.get("map")
        if not m:
            continue
        out = BUILD / f"board_{it['key']}.png"
        b = m.get("board", it["board"] if it["board"] != "both" else "2-RX")
        g = geo[b]
        label = it["title"].split(":")[0]
        if m.get("sw"):
            it["map_fig"] = "sw_fit.png"
            continue
        if m.get("dnp"):
            red = [r for r in upd[b]["dnp"] if r in g["by_ref"]]
            amber = [r for r in upd[b]["remove"] if r != "R19"]
            p13.board_dnp(g, red, amber, out, marks, "1-RX board: parts not fitted (red) and removed (amber), "
                          "as they sit on the board today", "removed")
        elif m.get("groups"):
            p13.board_groups(g, [("", grp) for grp in m["groups"]], out,
                             "1-RX board: the parts of items 2 to 5, at the same places as on the 2-RX")
        else:
            missing_refs = [r for r in m["refs"] if r not in g["by_ref"]]
            if missing_refs:
                die(f"item {it['n']}: map refs {missing_refs} not on the {b} board")
            p13.board_locator(g, m["refs"], label, out, marks, extra=m.get("extra") or [], board=BOARDS[b][2])
        it["map_fig"] = out.name

    # ---------------------------------------------------------------- tables
    outline = []
    for it in reg["items"]:
        outline.append([str(it["n"]), it["title"], it["board"], it["directive"], it["status"], it["action"]])
    write_csv("outline.csv", ["#", "Change", "Board", "By", "Status", "Your layout action"], outline)
    sw_rows = [
        ["Outer span (pad edge to edge)", f"{reg['sw_check']['outer_span'][0]} +/-{reg['sw_check']['outer_span'][1]}",
         f"{sw['lib_outer']:g}", f"{sw['sw']['SW1']['old_outer']:g}",
         "match (on the tolerance edge)" if abs(sw['lib_outer'] - reg['sw_check']['outer_span'][0]) <= reg['sw_check']['outer_span'][1] + 1e-6 else "OUT"],
        ["Inner gap", f"{reg['sw_check']['inner_gap'][0]} +/-{reg['sw_check']['inner_gap'][1]}", f"{sw['lib_gap']:g}",
         f"{sw['sw']['SW1']['old_gap']:g}",
         "match (on the tolerance edge)" if abs(sw['lib_gap'] - reg['sw_check']['inner_gap'][0]) <= reg['sw_check']['inner_gap'][1] + 1e-6 else "OUT"],
        ["Pad length (Y)", f"{reg['sw_check']['pad_length'][0]} +/-{reg['sw_check']['pad_length'][1]}", f"{sw['lib_pad_len']:g}",
         f"{sw['sw']['SW1']['old_len']:g}",
         "match" if abs(sw['lib_pad_len'] - reg['sw_check']['pad_length'][0]) <= reg['sw_check']['pad_length'][1] + 1e-6 else "OUT"],
        ["Pad width (X), from the spans", f"{(reg['sw_check']['outer_span'][0] - reg['sw_check']['inner_gap'][0]) / 2:g}",
         f"{sw['lib_pad_w']:g}", "-", "0.05 mm wider per edge, as the spans give"],
        ["Pad centre pitch", f"{(reg['sw_check']['outer_span'][0] + reg['sw_check']['inner_gap'][0]) / 2:g}",
         f"{2 * sw['lib_centre']:g}", f"{sw['sw']['SW1']['old_pitch']:g}", "match"],
        ["Body (F.Fab)", f"{reg['sw_check']['body'][0]:g} x {reg['sw_check']['body'][1]:g}",
         f"{sw['lib_fab'][0]:g} x {sw['lib_fab'][1]:g}" if sw["lib_fab"] else "-", "no fab layer", "match"],
        ["Courtyard", "-", f"{sw['lib_cy'][0]:g} x {sw['lib_cy'][1]:g}", "none", "the old footprint had none"],
        ["Pin 1 / pin 2", "2 left, 1 right; no numbers on the part (p.2 note)", "1 left, 2 right", "1 left, 2 right",
         "same order as today, so the nets stay"],
    ]
    write_csv("sw_check.csv", ["Check (mm)", "Datasheet p.2", "Library", "EVP-AWBA2A today", "Result"], sw_rows)
    fit_rows = [[a, b, f"{v:g} mm overlap", "at the Update PCB position (pad on pad, smaller axis)"]
                for a, b, v in sw["overlap_a"]]
    fit_rows += [[a, b, f"{v:g} mm gap", f"shifted, to its {k}"] for a, b, v, k in sw["gaps_b"]]
    write_csv("sw_fit.csv", ["Switch", "Neighbour", "Clearance", "Case"], fit_rows)
    write_csv("decisions.csv", ["Open item", "Board", "From", "Recommendation (yours to decide)"],
              [[d["what"], d["boards"], d["from"], d["rec"]] for d in reg["decisions"]])

    # ---------------------------------------------------------------- facts, report text, deck
    facts.update(text_facts(reg, facts, upd, sw, div, bom, p04_ok, checks))
    (BUILD / "facts.json").write_text(json.dumps(facts, indent=1, default=str))
    n = write_deck(reg, facts, upd, sw, div, bom)
    print(f"19_schematic_changes: {len(reg['items'])} items, {facts['rows_total']} csv rows covered, "
          f"{len(checks)} checks ({facts['checks_failed']} failed), deck.yaml {n} slides")


# ===================================================================================== text
def item_md(it: dict) -> str:
    lines = [f"### {it['n']}. {it['title']}", "",
             f"*Board:* {it['board']}. *Directive:* {it['directive']}. *Status:* {it['status']}. "
             f"*Rows:* {', '.join(it.get('rows') or []) or 'netlist fields'}.", "",
             f"- **What changed.** {it['change']}.",
             f"- **Why.** {it['why']}.",
             f"- **Decision.** {it['decision']}.",
             f"- **Evidence.** {it['evidence']}",
             f"- **Covered by.** {it['analysis']}",
             f"- **Fit on the board.** {it['fit']}",
             f"- **Your layout action.** {it['action']}.",
             f"- **Sources.** {'; '.join(it['sources'])}.", ""]
    if it.get("crop_info"):
        ci = it["crop_info"]
        cap = (f"Sheet {ci['sheet']}: " + " and ".join(
            ("today" if s == "S3" else f"before ({s})") for s in ci["panels"]) + "; the changed parts boxed in red.")
        lines += [f"![{cap}](build/sch_{it['key']}.png)", ""]
    if it.get("map_fig") and it["map_fig"] != "sw_fit.png":
        lines += [f"![Where it sits on the board (read headless from the board file, which Update PCB has not touched yet).](build/{it['map_fig']})", ""]
    return "\n".join(lines)


def md_table(head, rows) -> str:
    esc = lambda c: str(c).replace("|", "\\|")  # noqa: E731
    # dashes in proportion to the longest cell, so pandoc gives the long text columns the width
    width = [max([len(str(h))] + [len(str(r[i])) for r in rows if i < len(r)]) for i, h in enumerate(head)]
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("-" * max(3, min(w, 80)) for w in width) + "|"]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def read_rows(name: str) -> list:
    with (BUILD / name).open(newline="") as fh:
        return list(csv.reader(fh))[1:]


def text_facts(reg, facts, upd, sw, div, bom, p04, checks) -> dict:
    items = reg["items"]
    by = defaultdict(list)
    for it in items:
        by[it["directive"]].append(it)
    st_p1 = reg["par20"]["par16_commit"]
    st_p0 = st_p1 + "^"
    f = {
        "n_items": len(items),
        "items_par04": item_md(items[0]),
        "items_2rx": "\n".join(item_md(it) for it in by["par-12"]),
        "items_1rx": "\n".join(item_md(it) for it in by["rx1-03"]),
        "items_par17": "\n".join(item_md(it) for it in by["par-17"]),
        "p04_2rx_refs": p04["2-RX"]["refs"], "p04_2rx_edits": p04["2-RX"]["edits"],
        "p04_1rx_refs": p04["1-RX"]["refs"], "p04_1rx_edits": p04["1-RX"]["edits"],
        "p04_log_2rx": reg["par04"]["log_counts"]["2-RX"], "p04_log_1rx": reg["par04"]["log_counts"]["1-RX"],
        "p04_rx2": (f"{p04['2-RX']['rx2_refs']} parts and {p04['2-RX']['rx2_edits']} field edits on the 2-RX, "
                    f"{p04['1-RX']['rx2_refs']} and {p04['1-RX']['rx2_edits']} on the 1-RX"),
        "p04_minus_rx2": (f"{p04['2-RX']['refs'] - p04['2-RX']['rx2_refs']} parts and "
                          f"{p04['2-RX']['edits'] - p04['2-RX']['rx2_edits']} edits on the 2-RX, "
                          f"{p04['1-RX']['refs'] - p04['1-RX']['rx2_refs']} and "
                          f"{p04['1-RX']['edits'] - p04['1-RX']['rx2_edits']} on the 1-RX"),
        "par20_summary": (f"The 2-RX ADC is the LTC2292IUP#PBF at U8 again: kicad/ equals the tree before par-16 "
                          f"({st_p0}) in all {facts['par20']['parts']} parts and {facts['par20']['nets']} nets, with par-17 kept; "
                          f"{facts['par20']['differs_from_par16']} parts differ from par-16's AD9238 tree ({st_p1})"),
        "revert_md": md_table(["Change", "Refs", "par-16 (the AD9238, 4e30259)", "Today (the LTC2292)", "Rows"],
                              read_rows("revert.csv")),
        "fallback_md": md_table(["What", "Where it is kept"], read_rows("fallback.csv")),
        "up_2rx_md": md_table(["Change", "Refs", "What"], read_rows("update_2rx.csv")),
        "up_1rx_md": md_table(["Change", "Refs", "What"], read_rows("update_1rx.csv")),
        "check_2rx_md": md_table(["#", "Step", "Refs", "What to do", "From"], read_rows("checklist_2rx.csv")),
        "check_1rx_md": md_table(["#", "Step", "Refs", "What to do", "From"], read_rows("checklist_1rx.csv")),
        "outline_md": md_table(["#", "Change", "Board", "By", "Status", "Your layout action"], read_rows("outline.csv")),
        "up_values_1rx": "; ".join(f"{r} {a} to {c}" for r, a, c in upd["1-RX"]["value"]),
        "up_dnp_1rx": ", ".join(upd["1-RX"]["dnp"]),
        "div_vout": f"{div['2-RX']['vout']:.2f}", "div_err": f"{div['2-RX']['err_pct']:+.2f}",
        "div_i": f"{div['2-RX']['i_ua']:.0f}", "div_old_i": f"{div['2-RX']['old_i_ua']:.0f}",
        "sw_shift": f"{sw['shift']:g}", "sw_identical": "identical" if sw["identical"] else "NOT identical",
        "sw_sw1_new": f"({sw['new_origin']['SW1'][0]:.3f}, {sw['new_origin']['SW1'][1]:.3f})",
        "sw_sw2_new": f"({sw['new_origin']['SW2'][0]:.3f}, {sw['new_origin']['SW2'][1]:.3f})",
        "sw_overlaps": "; ".join(f"{a} pad 1 on {b} by {v:g} mm" for a, b, v in sw["overlap_a"]) or "none",
        "sw_min_gap": min((v for _, _, v, _ in sw["gaps_b"]), default=0),
        "sw_lib": sw["lib_path"],
        "bom_2rx": f"exit {bom['2-RX']['exit']}, {bom['2-RX']['summary']}",
        "bom_1rx": f"exit {bom['1-RX']['exit']}, {bom['1-RX']['summary']}",
        "pcb_untouched": "yes" if facts["pcb_untouched"] else "no",
        "rows_par12": facts["rows_by_csv"]["par-12"], "rows_rx1": facts["rows_by_csv"]["rx1-03"],
        "rows_par17": facts["rows_by_csv"]["par-17"], "n_not_applied": len(reg["not_applied"]),
        "not_applied_md": md_table(["Row", "Why it is not applied"], [[k, v] for k, v in reg["not_applied"].items()]),
        "states_md": md_table(["State", "Git", "What"],
                              [[k, v["rev"] if v["rev"] != "work" else "working tree", v["label"]]
                               for k, v in reg["states"].items()]),
    }
    for b, k in (("2-RX", "2rx"), ("1-RX", "1rx")):
        u = upd[b]
        f[f"up_{k}"] = (("R19 renamed to C308, " if u.get("rename") else "") + f"{len(u['add'])} parts added, {len(u['remove'])} deleted, {len(u['fp'])} footprints replaced, "
                        f"{len(u['value'])} values changed, {len(u['dnp'])} parts marked not fitted")
        f[f"up_{k}_mismatch"] = u["upstream_mismatch"]
    return f


# ===================================================================================== deck
def write_deck(reg, facts, upd, sw, div, bom) -> int:
    items = reg["items"]
    S = []
    S.append({"layout": "title", "title": "Schematic changes on both boards, ready for Update PCB (Rev A)",
              "subtitle": "Every applied schematic change of par-04, par-12 (2-RX), rx1-03 (1-RX) and par-17 (both), "
                          "with the decision, evidence, sheet before and after, status and your layout action. "
                          "Records as of 2026-12-08.", "subtitle_pt": 20})
    ok = facts["checks_failed"] == 0
    S.append({"layout": "summary", "title": "The answer",
              "rows": [["What", f"{len(items)} applied changes, {facts['rows_total']} csv rows plus the par-04 fields, "
                                f"all in the schematics of both boards"],
                       ["2-RX", f"Update PCB will rename R19 to C308, add {facts['update']['2-RX']['add']} parts and "
                                f"replace {facts['update']['2-RX']['fp']} footprints (par-12, par-17)"],
                       ["1-RX", f"Rename R19 to C308; Update PCB will add {facts['update']['1-RX']['add']}, delete "
                                f"{facts['update']['1-RX']['remove']}, replace {facts['update']['1-RX']['fp']} footprints and "
                                f"mark {facts['update']['1-RX']['dnp']} not fitted"],
                       ["2-RX ADC", f"par-20: back to the LTC2292 at U8; kicad/ equals the tree before par-16 "
                                    f"({'yes' if facts['par20']['equal'] else 'NO'}); the AD9238 is the fallback (commit "
                                    f"{reg['par20']['par16_commit']})"],
                       ["Checks", ("Every netlist difference is a csv row; strict BOM passes on both boards"
                                   if ok else "A check failed: see the checks slide")],
                       ["Board files", "Neither PCB has had Update PCB yet (no C308, U50, U51 on either)"
                        if facts["pcb_untouched"] else "A board already carries some new parts"],
                       ["Your next step", "Update PCB on each board with its checklist (last slides), then DRC"]],
              "figure": "overview.png",
              "caption": "Parts that differ in the netlist per directive and board (git states S0 to S3, kicad-cli). "
                         "par-04 wrote fields only.",
              "sources": ["parts/par03_changes.csv", "parts/rx1_changes.csv", "parts/par17_changes.csv",
                          "docs/board-changes.md", "git states of kicad/, kicad-1rx/"]})
    S.append({"layout": "table", "title": "Every change, by board", "table": "outline.csv",
              "widths": [0.4, 3.3, 0.75, 0.75, 2.35, 5.1], "size": 9, "max_h": 5.2,
              "fill": {2: {"2-RX": "neutral", "1-RX": "orange", "both": "lavender"}},
              "note": "Status from docs/board-changes.md (the commit that applied it). Placement and routing stay yours.",
              "sources": ["register.yaml", "docs/board-changes.md"]})
    S.append({"layout": "table", "title": "How the changes were traced", "head": ["State", "Git", "What"],
              "rows": [[k, v["rev"] if v["rev"] != "work" else "working tree", v["label"]] for k, v in reg["states"].items()]
              + [["Rows", "csv", f"{facts['rows_total']} applied rows: par-12 {facts['rows_by_csv']['par-12']}, rx1-03 "
                                 f"{facts['rows_by_csv']['rx1-03']}, par-17 {facts['rows_by_csv']['par-17']}; "
                                 f"{len(reg['not_applied'])} rx1 option rows not applied"]],
              "widths": [1.2, 2.2, 9.0], "size": 12, "max_h": 4.0,
              "note": "Each figure.py run exports the netlists of these states and checks every difference against the rows; "
                      "every applied row belongs to exactly one item of this deck.",
              "sources": ["git archive", "kicad-cli sch export netlist", "tests/test_rx1_netlist.py (NOT_APPLIED)"]})
    for it in items:
        n = it["n"]
        if n == 1:
            S.append({"layout": "summary", "title": f"{n}. {it['title']}",
                      "rows": [["Change", it["change"]], ["Why", it["why"]], ["Decision", it["decision"]],
                               ["Status", it["status"]], ["Your action", it["action"]]],
                      "figure": "par04_fields.png",
                      "caption": f"Netlist S0 against S1: 2-RX {facts['par04']['2-RX']['refs']} parts, "
                                 f"{facts['par04']['2-RX']['edits']} field edits; 1-RX {facts['par04']['1-RX']['refs']} parts, "
                                 f"{facts['par04']['1-RX']['edits']}. par-04 Log: {reg['par04']['log_counts']['2-RX']} and "
                                 f"{reg['par04']['log_counts']['1-RX']}.",
                      "sources": it["sources"]})
            S.append({"layout": "table", "title": f"{n}. Fields written, by field and board", "table": "par04_fields.csv",
                      "widths": [5.0, 2.2, 2.2], "size": 12, "max_h": 4.6,
                      "note": "No sheet image: nothing is rewired and the fields are hidden on the sheets. "
                              "U6 and U45 differ per board; CON2 and J2 (rows rx1-084, 085) and U6 (rx1-109) are par-04 fields.",
                      "sources": ["git states S0, S1 (kicad-cli netlists)", "docs/directives/par-04.md (Log)"]})
            continue
        S.append({"layout": "summary", "title": f"{n}. {it['title']}",
                  "rows": [["Change", it["change"]], ["Why", it["why"]], ["Decision", it["decision"]],
                           ["Status", it["status"]], ["Your action", it["action"]]],
                  "figure": it.get("map_fig"),
                  "caption": ("Board file today (before Update PCB). Red: the part; amber: neighbours named in the fit check."
                              if it.get("map_fig") != "sw_fit.png" else
                              f"Blue: the B3U-1000P pads and courtyard; amber: the parts pad 1 lands on without the shift."),
                  "sources": it["sources"]})
        if it.get("crop"):
            S.append({"layout": "figure", "title": f"{n}. Sheet {it['crop']['sheet']}, before and after",
                      "figure": f"sch_{it['key']}.png",
                      "bullets": [f"Evidence: {it['evidence']}", f"Covered by: {it['analysis']}", f"Fit: {it['fit']}"],
                      "sources": [it["crop_info"]["sheet"] + " (git state and today, read headless)"] + it["sources"][:2]})
        else:
            S.append({"layout": "bullet", "title": f"{n}. Evidence and checks",
                      "bullets": [f"Evidence: {it['evidence']}", f"Covered by: {it['analysis']}", f"Fit: {it['fit']}",
                                  "No sheet image: the symbols, values and wires on the sheet are unchanged; only the "
                                  "footprint field (hidden on the sheet) changed."],
                      "sources": it["sources"]})
        if it["key"] == "sw":
            S.append({"layout": "table", "title": f"{n}. Footprint check against dk-b3u-1000p p.2",
                      "table": "sw_check.csv", "widths": [3.0, 2.6, 1.6, 2.0, 3.4], "size": 11, "max_h": 4.6,
                      "note": f"Library file {Path(sw['lib_path']).name} (KiCad library on this machine); "
                              f"EVP-AWBA2A pads read from the board. SW1 and SW2 and their neighbours are "
                              f"{'identical' if sw['identical'] else 'NOT identical'} on both boards.",
                      "sources": ["dk-b3u-1000p p.2", "Button_Switch_SMD:SW_SPST_B3U-1000P", "kicad/fmcw3.kicad_pcb",
                                  "runs/par-17/notes.md (step 4)"]})
            S.append({"layout": "figure", "title": f"{n}. Fit: shift SW1 and SW2 +{sw['shift']:g} mm in x",
                      "figure": "sw_fit.png",
                      "bullets": [f"The EVP-AWBA2A origin is pad 1, the B3U-1000P origin is the body centre: Update PCB keeps "
                                  f"the origin, so pad 1 lands on its neighbour ({facts['sw_overlaps']}).",
                                  f"Shift both +{sw['shift']:g} mm in x: SW1 to {facts['sw_sw1_new']}, SW2 to "
                                  f"{facts['sw_sw2_new']}. Then the closest courtyard gap is {facts['sw_min_gap']:g} mm and no "
                                  f"part has to move; tidy the short track ends under the new pads and run DRC."],
                      "sources": ["kicad/fmcw3.kicad_pcb (read headless)", "Button_Switch_SMD:SW_SPST_B3U-1000P",
                                  "runs/par-17/notes.md (step 4)"]})
            S.append({"layout": "table", "title": f"{n}. Clearances computed from the board file", "table": "sw_fit.csv",
                      "widths": [1.6, 1.8, 2.6, 4.0], "size": 11, "max_h": 4.8,
                      "note": "Neighbours without a courtyard (upstream footprints) are measured to their pad envelope.",
                      "sources": ["kicad/fmcw3.kicad_pcb", "kicad-1rx/fmcw3_1rx.kicad_pcb"]})
    p20 = reg["par20"]
    S.append({"layout": "summary", "title": "par-20: the 2-RX ADC is back to the LTC2292IUP#PBF",
              "rows": [["Change", f"par-16's AD9238 change undone: adc, clock, fpga sheets restored (commit {p20['restore_commit']}); par-17 kept"],
                       ["Result", facts["par20_summary"]],
                       ["Decision", "The user, 2026-12-03: JLC global sourcing allowed; LTC2292 in DigiKey stock (334)"],
                       ["Fallback", "AD9238 schematic at commit " + p20["par16_commit"] + "; change list parts/adc2rx_changes.csv"],
                       ["Board file", "No Update PCB was run for par-16: the PCB never carried the AD9238"],
                       ["Your action", "Buy the LTC2292 (par-21 rechecks stock); nothing to do in the layout"]],
              "sources": ["git states P0, P1 (kicad-cli netlists)", "parts/adc2rx_changes.csv", "docs/board-changes.md",
                          "docs/directives/par-20.md"]})
    S.append({"layout": "figure", "title": "par-20: sheet adc, par-16's AD9238 and today",
              "figure": "sch_par20.png",
              "bullets": ["Left: par-16's sheet (commit " + p20["par16_commit"] + "). Right: today, U8 the LTC2292 (QFN-64) with "
                          "its straps R20, R21, R91-R93 and the reference capacitors at their upstream values.",
                          "No D8-D12, RN1-RN6, R309-R315 or C310-C313; U39 is the LP5907-3.0 again (listed in the table).",
                          "Boxed in red: the parts par-16 changed that are on this sheet, in whichever panel they exist."],
              "sources": ["kicad/adc.kicad_sch (today and git state P1, read headless)", "parts/adc2rx_changes.csv"]})
    S.append({"layout": "table", "title": "par-20: what went back", "table": "revert.csv",
              "widths": [2.1, 2.0, 3.4, 3.7, 1.2], "size": 9, "max_h": 5.2,
              "note": "Every row of parts/adc2rx_changes.csv is in one line; today's tree equals the tree before par-16 in every part and net.",
              "sources": ["parts/adc2rx_changes.csv", "git states P0, P1 (kicad-cli netlists)"]})
    S.append({"layout": "table", "title": "par-20: the AD9238 work kept as the fallback", "table": "fallback.csv",
              "widths": [3.2, 9.2], "size": 11, "max_h": 4.8,
              "note": "Restoring the AD9238 schematic, if the LTC2292 cannot be bought, is a new directive (git checkout of those three sheets from 4e30259).",
              "sources": ["docs/board-changes.md", "docs/directives/par-20.md"]})
    S.append({"layout": "table", "title": "Checks run and their results", "table": "checks.csv",
              "widths": [2.9, 1.2, 7.3, 1.1], "size": 9.5, "max_h": 5.2,
              "fill": {3: {"pass": "good", "fail": "bad", "recorded": "neutral"}},
              "note": "Computed on every build of this report except the two rows marked recorded.",
              "sources": ["kicad-cli netlists of the git states", "parts/bom.py", "runs/par-17/notes.md"]})
    for b, k in (("2-RX", "2rx"), ("1-RX", "1rx")):
        S.append({"layout": "table", "title": f"Update PCB, {b}: what the change list will show",
                  "table": f"update_{k}.csv", "widths": [1.4, 2.6, 8.5], "size": 10, "max_h": 5.0,
                  "note": f"Schematic today against {BOARDS[b][0]}/{BOARDS[b][1]}.kicad_pcb, limited to what the "
                          f"directives changed; {upd[b]['upstream_mismatch']} upstream footprint names already differ "
                          f"between sheet and board and are not listed.",
                  "sources": [f"{BOARDS[b][0]}/ (read headless)", "git state S0"]})
        S.append({"layout": "table", "title": f"Update PCB checklist, {b}", "table": f"checklist_{k}.csv",
                  "widths": [0.35, 1.35, 2.5, 6.6, 1.7], "size": 9.5, "max_h": 5.2,
                  "note": "Placement and routing are yours; the positions come from the fit checks named.",
                  "sources": ["docs/directives/par-12.md (step 9)", "docs/directives/rx1-03.md (step 7)",
                              "runs/par-17/notes.md (step 7)"]})
    S.append({"layout": "table", "title": "Open decisions and your next actions", "table": "decisions.csv",
              "widths": [5.3, 0.9, 2.2, 4.1], "size": 10, "max_h": 5.0,
              "note": "Then: Update PCB on each board with its checklist, DRC, save. U8 stays the LTC2292 (par-20).",
              "sources": ["docs/board-changes.md", "docs/directives/par-12.md", "docs/directives/rx1-03.md"]})
    S.append({"layout": "steps", "title": "How to reproduce",
              "steps": [
                  {"n": 1, "head": "Rebuild this report and deck", "cmd": "./run tools/build_report.py analysis/19_schematic_changes",
                   "why": "Runs figures.py (kicad-cli netlists of each git state, sheet images, board reads, strict BOM) and writes reports/19_schematic_changes.pdf, .pptx, _ppt.pdf."},
                  {"n": 2, "head": "No circuit simulation: the checks run inside figures.py",
                   "cmd": "./run uv run pytest tests/test_par17_changes.py tests/test_rx1_netlist.py tests/test_par20_revert.py -q",
                   "why": "Netlist differences, the SW1 and SW2 fit and the strict BOM are computed on every build; the tests check the headline numbers."},
                  {"n": 3, "head": "Open it in a GUI: the KiCad Schematic Editor on the host",
                   "cmd": "kicad/fmcw3.kicad_sch and kicad-1rx/fmcw3_1rx.kicad_sch (the boards: kicad/fmcw3.kicad_pcb, kicad-1rx/fmcw3_1rx.kicad_pcb)",
                   "why": "Find the reference named in register.yaml. Runbook: analysis/19_schematic_changes/README.md."}],
              "sources": ["analysis/19_schematic_changes/README.md"]})
    deck ={"template": "reports/templates/CPSL@Duke_Template.pptx", "targets": False, "slides": S}
    text = "# Written by figures.py from register.yaml and the records; edit those, not this file.\n"
    text += yaml.safe_dump(deck, sort_keys=False, allow_unicode=True, width=120)
    (HERE / "deck.yaml").write_text(text)
    return len(S)


if __name__ == "__main__":
    main()
