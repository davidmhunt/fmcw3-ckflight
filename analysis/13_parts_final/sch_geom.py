"""Schematic geometry for the par-13 figures, read headless from the sheet files.

No pcbnew and no GUI: the sheet files are parsed as s-expressions, the PDF comes from
`kicad-cli sch export pdf` and Ghostscript (`gs`, native and in the fmcw3-tools image) renders
its pages and extracts their text.

- `Project(root)`: the sheet hierarchy from the root sheet, one `Instance` per placed sheet (a sheet
  file used twice, like rx.kicad_sch, is two instances with their own references and PDF page).
- `Project.boxes(ref)`: the bounding box of every placed unit of a reference, in page millimetres,
  with the symbol's rotation and mirror applied (multi-unit symbols give one box per unit).
- `Project.pdf_page(instance)`: the page of the exported PDF that shows an instance, found from the
  references printed on each page.
- `Project.pin_check()`: transformed pin ends that land on a wire end, label, junction, no-connect
  or another pin, the test that the transform is right.
"""
from __future__ import annotations

import math
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

PAPER_MM = {"A5": (210.0, 148.0), "A4": (297.0, 210.0), "A3": (420.0, 297.0), "A2": (594.0, 420.0),
            "A1": (841.0, 594.0), "A0": (1189.0, 841.0), "A": (279.4, 215.9), "B": (431.8, 279.4),
            "C": (558.8, 431.8), "D": (863.6, 558.8), "E": (1117.6, 863.6),
            "USLetter": (279.4, 215.9), "USLegal": (355.6, 215.9), "USLedger": (431.8, 279.4)}


# ------------------------------------------------------------------------------ s-expressions
def sexp(text: str):
    tok = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    st: list[list] = [[]]
    for t in tok:
        if t == "(":
            st.append([])
        elif t == ")":
            x = st.pop()
            st[-1].append(x)
        else:
            st[-1].append(t[1:-1].replace('\\"', '"') if t.startswith('"') else t)
    return st[0][0]


def find(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def first(node, key):
    f = find(node, key)
    return f[0] if f else None


# ------------------------------------------------------------------------------ transform
def place(x: float, y: float, at: tuple[float, float, int], mirror: str | None) -> tuple[float, float]:
    """A library point (y up) to sheet millimetres (y down) for a symbol at (X, Y, rotation) with an
    optional mirror. KiCad: the rotation turns the drawing counter-clockwise on the sheet; the
    mirror is applied after the rotation (`mirror x` flips top to bottom, `mirror y` left to right).
    Checked by pin_check(): every pin end lands on a connection."""
    X, Y, rot = at
    sx, sy = x, -y                      # library y up to sheet y down
    a = math.radians(rot)
    c, s = round(math.cos(a)), round(math.sin(a))
    # counter-clockwise on a y-down sheet
    rx, ry = sx * c + sy * s, -sx * s + sy * c
    if mirror == "x":
        ry = -ry
    elif mirror == "y":
        rx = -rx
    return X + rx, Y + ry


# ------------------------------------------------------------------------------ project
@dataclass
class Instance:
    file: Path
    path: str            # "/root-uuid/sheet-uuid"
    name: str
    page_no: str         # the sheet's page number in the root (not the PDF page)
    tree: list = field(repr=False, default_factory=list)


@dataclass
class Placed:
    ref: str
    unit: int
    value: str
    lib_id: str
    at: tuple
    mirror: str | None
    box: tuple           # x0, y0, x1, y1 mm
    pins: list           # [(x, y)] pin ends, mm
    instance: Instance


class Project:
    def __init__(self, root: Path, pdf_dir: Path | None = None):
        self.root = Path(root)
        self.dir = self.root.parent
        self.pdf_dir = Path(pdf_dir) if pdf_dir else None
        self._trees: dict[Path, list] = {}
        self.instances: list[Instance] = []
        rt = self._tree(self.root)
        ru = first(rt, "uuid")[1]
        self.instances.append(Instance(self.root, f"/{ru}", "root", "1", rt))
        self._walk(rt, f"/{ru}")
        self._placed: list[Placed] | None = None
        self._page_text: list[set[str]] | None = None

    def _tree(self, p: Path):
        p = Path(p)
        if p not in self._trees:
            self._trees[p] = sexp(p.read_text())
        return self._trees[p]

    def _walk(self, tree, path):
        for sh in find(tree, "sheet"):
            props = {q[1]: q[2] for q in find(sh, "property")}
            uid = first(sh, "uuid")[1]
            f = self.dir / props.get("Sheetfile", props.get("Sheet file", ""))
            page = ""
            for inst in find(sh, "instances"):
                for proj in find(inst, "project"):
                    for pp in find(proj, "path"):
                        if pp[1] == path and first(pp, "page"):
                            page = first(pp, "page")[1]
            sub = self._tree(f)
            ipath = f"{path}/{uid}"
            self.instances.append(Instance(f, ipath, props.get("Sheetname", props.get("Sheet name", f.stem)),
                                           page, sub))
            self._walk(sub, ipath)

    # -------------------------------------------------------------- symbols
    @staticmethod
    def _lib_shapes(lib, unit: int, style: int = 1):
        pts, pins = [], []
        for sub in find(lib, "symbol"):
            m = re.search(r"_(\d+)_(\d+)$", sub[1])
            if not m:
                continue
            u, st = int(m.group(1)), int(m.group(2))
            if u not in (0, unit) or st not in (0, style):
                continue
            for r in find(sub, "rectangle"):
                for k in ("start", "end"):
                    e = first(r, k)
                    pts.append((float(e[1]), float(e[2])))
            for pl in find(sub, "polyline") + find(sub, "bezier"):
                for xy in find(first(pl, "pts"), "xy"):
                    pts.append((float(xy[1]), float(xy[2])))
            for ar in find(sub, "arc"):
                for k in ("start", "mid", "end"):
                    e = first(ar, k)
                    if e:
                        pts.append((float(e[1]), float(e[2])))
            for ci in find(sub, "circle"):
                c, r = first(ci, "center"), float(first(ci, "radius")[1])
                cx, cy = float(c[1]), float(c[2])
                pts += [(cx - r, cy - r), (cx + r, cy + r)]
            for pin in find(sub, "pin"):
                a = first(pin, "at")
                px, py, pr = float(a[1]), float(a[2]), int(float(a[3])) if len(a) > 3 else 0
                ln = float(first(pin, "length")[1])
                d = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[pr % 360]
                pts += [(px, py), (px + d[0] * ln, py + d[1] * ln)]
                pins.append((px, py))
        return pts, pins

    def placed(self) -> list[Placed]:
        """Every placed symbol unit of every sheet instance, with its reference in that instance."""
        if self._placed is not None:
            return self._placed
        out = []
        for inst in self.instances:
            tree = inst.tree
            ls = first(tree, "lib_symbols")
            libs = {s[1]: s for s in find(ls, "symbol")} if ls else {}
            for sym in find(tree, "symbol"):
                lid = first(sym, "lib_id")
                if not lid:
                    continue
                props = {p[1]: p[2] for p in find(sym, "property")}
                ref, unit = props.get("Reference", "?"), int(first(sym, "unit")[1]) if first(sym, "unit") else 1
                for i in find(sym, "instances"):
                    for proj in find(i, "project"):
                        for pp in find(proj, "path"):
                            if pp[1] == inst.path:
                                ref = first(pp, "reference")[1]
                                if first(pp, "unit"):
                                    unit = int(first(pp, "unit")[1])
                a = first(sym, "at")
                at = (float(a[1]), float(a[2]), int(float(a[3])) if len(a) > 3 else 0)
                mir = first(sym, "mirror")
                mir = mir[1] if mir else None
                style = int(first(sym, "body_style")[1]) if first(sym, "body_style") else (
                    int(first(sym, "convert")[1]) if first(sym, "convert") else 1)
                lib = libs.get(lid[1])
                if lib is None:
                    continue
                pts, pins = self._lib_shapes(lib, unit, style)
                if not pts:
                    continue
                sp = [place(x, y, at, mir) for x, y in pts]
                xs, ys = [p[0] for p in sp], [p[1] for p in sp]
                out.append(Placed(ref, unit, props.get("Value", ""), lid[1], at, mir,
                                  (min(xs), min(ys), max(xs), max(ys)),
                                  [place(x, y, at, mir) for x, y in pins], inst))
        self._placed = out
        return out

    def boxes(self, ref: str) -> list[Placed]:
        return [p for p in self.placed() if p.ref == ref]

    def instance_of(self, refs) -> Instance:
        """The one sheet instance that holds every ref in refs (error if none or split)."""
        refs = [refs] if isinstance(refs, str) else list(refs)
        found = {}
        for r in refs:
            ps = self.boxes(r)
            if not ps:
                raise KeyError(f"{r}: no symbol in {self.root.parent.name}")
            found[r] = {p.instance.path for p in ps}
        common = set.intersection(*found.values())
        if len(common) != 1:
            raise KeyError(f"{refs}: not on one sheet instance ({found})")
        path = common.pop()
        return next(i for i in self.instances if i.path == path)

    # -------------------------------------------------------------- connectivity check
    def pin_check(self) -> tuple[int, int, list[str]]:
        """(pin ends on a connection, pin ends in total, the first misses). A wrong transform puts
        most pin ends of rotated or mirrored symbols off their wires."""
        hits = tot = 0
        miss = []
        by_inst: dict[str, list[Placed]] = {}
        for p in self.placed():
            by_inst.setdefault(p.instance.path, []).append(p)
        for inst in self.instances:
            pts = set()
            t = inst.tree
            for w in find(t, "wire") + find(t, "bus"):
                for xy in find(first(w, "pts"), "xy"):
                    pts.add((round(float(xy[1]), 2), round(float(xy[2]), 2)))
            for key in ("label", "global_label", "hierarchical_label", "junction", "no_connect"):
                for lab in find(t, key):
                    a = first(lab, "at")
                    pts.add((round(float(a[1]), 2), round(float(a[2]), 2)))
            for sh in find(t, "sheet"):
                for pin in find(sh, "pin"):
                    a = first(pin, "at")
                    pts.add((round(float(a[1]), 2), round(float(a[2]), 2)))
            syms = by_inst.get(inst.path, [])
            allpins: dict[tuple, int] = {}
            for p in syms:
                for q in p.pins:
                    k = (round(q[0], 2), round(q[1], 2))
                    allpins[k] = allpins.get(k, 0) + 1
            for p in syms:
                for q in p.pins:
                    k = (round(q[0], 2), round(q[1], 2))
                    tot += 1
                    if k in pts or allpins.get(k, 0) > 1:
                        hits += 1
                    elif len(miss) < 20:
                        miss.append(f"{inst.name}:{p.ref}.{p.unit} rot {p.at[2]} mirror {p.mirror} at {k}")
        return hits, tot, miss

    # -------------------------------------------------------------- PDF
    def paper_mm(self, inst: Instance) -> tuple[float, float]:
        pap = first(inst.tree, "paper")
        if pap is None:
            return PAPER_MM["A4"]
        if pap[1] == "User":
            w, h = float(pap[2]), float(pap[3])
        else:
            w, h = PAPER_MM[pap[1]]
        return (h, w) if "portrait" in pap else (w, h)

    def pdf(self) -> Path:
        if self.pdf_dir is None:
            raise ValueError("no pdf_dir")
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        out = self.pdf_dir / f"{self.root.stem}.pdf"
        src = max(p.stat().st_mtime for p in self.dir.glob("*.kicad_sch"))
        if not out.is_file() or out.stat().st_mtime < src:
            subprocess.run(["kicad-cli", "sch", "export", "pdf", "--exclude-drawing-sheet", "-o", str(out),
                            str(self.root)], check=True, capture_output=True)
        return out

    def page_text(self) -> list[str]:
        """The text printed on each PDF page (Ghostscript txtwrite)."""
        if self._page_text is not None:
            return self._page_text
        gs = shutil.which("gs")
        if not gs:
            raise SystemExit("error: Ghostscript (gs) not found: run through ./run")
        pdf = self.pdf()
        tdir = self.pdf_dir / f"{self.root.stem}_text"
        tdir.mkdir(exist_ok=True)
        for f in tdir.glob("p*.txt"):
            f.unlink()
        subprocess.run([gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=txtwrite",
                        f"-sOutputFile={tdir}/p%03d.txt", str(pdf)], check=True, capture_output=True)
        pages = sorted(tdir.glob("p*.txt"))
        self._page_text = [f.read_text(errors="replace") for f in pages]
        return self._page_text

    def printed(self, ref: str, page: int) -> bool:
        """True when the reference is printed on the 1-based PDF page. A unit of a multi-unit symbol
        prints as the reference and a letter (U30A), and txtwrite may run two strings together (Y2Y2),
        so the match only needs no letter or digit before it and no digit after it."""
        return re.search(rf"(?<![A-Za-z0-9]){re.escape(ref)}(?![0-9])", self.page_text()[page - 1]) is not None

    def pdf_page(self, inst: Instance) -> int:
        """1-based PDF page of an instance: the page that prints most of its references."""
        refs = {p.ref for p in self.placed() if p.instance.path == inst.path and not p.ref.startswith("#")}
        texts = self.page_text()
        if not refs:
            raise KeyError(f"{inst.name}: no references to find its page")
        scores = [sum(self.printed(r, i + 1) for r in refs) for i in range(len(texts))]
        best = max(range(len(texts)), key=lambda i: scores[i])
        if scores[best] < 0.5 * len(refs):
            raise KeyError(f"{inst.name}: no PDF page prints half its references ({scores[best]} of {len(refs)})")
        return best + 1

    def render(self, page: int, dpi: int = 200) -> Path:
        gs = shutil.which("gs")
        if not gs:
            raise SystemExit("error: Ghostscript (gs) not found: run through ./run")
        pdf = self.pdf()
        out = self.pdf_dir / f"{self.root.stem}_p{page}_{dpi}.png"
        if not out.is_file() or out.stat().st_mtime < pdf.stat().st_mtime:
            subprocess.run([gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=png16m", f"-r{dpi}",
                            "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4", f"-dFirstPage={page}",
                            f"-dLastPage={page}", f"-sOutputFile={out}", str(pdf)], check=True,
                           capture_output=True)
        return out
