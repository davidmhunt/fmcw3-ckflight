"""Typed evidence of a finding (`sources:` and `as_built:` in `spec/findings.yaml`), brd-14 step 7.

A finding is *checked* when its `answered_by` (or `raised_by`) names a `brd-NN` / `dep-NN` directive that is not in
`spec/gates.yaml: earlier_directives` and whose Status is `done`, `awaiting review`, `running@...` or `blocked: ...`
(a directive that has not run yet is not checked). A checked finding carries:

  sources: a non-empty list of mappings with exactly one type each
    {netlist: "<ref>" | "<ref>.<pin>" | "<net name>"}   exists in the KiCad netlist of kicad/
    {datasheet: "<manifest id>", page: N}                id in datasheets/manifest.yaml, N a positive integer
    {firmware: "<path under spec/firmware/>", line: N | "N-M"}   file exists and has that line
    {model: "analysis/<domain>/models/<file>.py", row: "<coverage row id>"}   file exists, row is in the domain's coverage.yaml
  as_built: required when a `netlist` source is a U30 pin, or a net U30 drives. "Driven" here means "U30 has a pin on
    that net" (no direction is read). A mapping {state: "<one sentence>", firmware: "<path>", line: N | "N-M"}
    whose firmware reference resolves like a firmware source.

`problems(finding, root, netlist)` is pure: it returns error strings and reads only `root` and the netlist given
(the netlist of `root/kicad` when none is passed).
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TYPES = {"netlist": (), "datasheet": ("page",), "firmware": ("line",), "model": ("row",)}
OK_STATUS = re.compile(r"^(done|awaiting review|running@.*|blocked:.*)$")
DIRECTIVE = re.compile(r"\b(?:brd|dep)-\d{2}\b")
FPGA = "U30"


def _directive_status(root: Path, d: str) -> str:
    for base in ("docs/directives", "docs/history/directives"):
        p = root / base / f"{d}.md"
        if p.is_file():
            m = re.search(r"^Status:\s*(.+?)\s*$", p.read_text(), re.M)
            return m.group(1) if m else ""
    return ""


def is_checked(finding: dict, root: Path = ROOT) -> bool:
    """True when the finding names a directive past the earlier list whose Status shows it has run."""
    spec = importlib.util.spec_from_file_location("gates", ROOT / "tools" / "gates.py")
    gates = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gates)
    earlier = gates.earlier_directives(root)
    text = f"{finding.get('answered_by', '')} {finding.get('raised_by', '')}"
    return any(d not in earlier and OK_STATUS.match(_directive_status(root, d)) for d in DIRECTIVE.findall(text))


def read_netlist(root: Path = ROOT):
    """The netlist of `root/kicad`, through analysis/_shared/netlist.py (the reader every analysis uses)."""
    spec = importlib.util.spec_from_file_location("netlist_shared", ROOT / "analysis" / "_shared" / "netlist.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read(root / "kicad" / "fmcw3.kicad_sch")


def _line_ok(line) -> str:
    if isinstance(line, int) and not isinstance(line, bool) and line > 0:
        return ""
    m = re.fullmatch(r"(\d+)-(\d+)", str(line)) if isinstance(line, str) else None
    if m and 0 < int(m[1]) <= int(m[2]):
        return ""
    return f"line {line!r} must be N or 'N-M'"


def _lines_end(line) -> int:
    return int(str(line).split("-")[-1])


def _firmware_problem(ref: dict, root: Path) -> str:
    path, line = ref.get("firmware"), ref.get("line")
    if not isinstance(path, str) or not path.strip():
        return "firmware path missing"
    bad = _line_ok(line)
    if bad:
        return bad
    rel = path[len("spec/firmware/"):] if path.startswith("spec/firmware/") else path
    p = root / "spec" / "firmware" / rel
    if ".." in Path(rel).parts or not p.is_file():
        return f"firmware file spec/firmware/{rel} does not exist"
    n = len(p.read_text(errors="replace").splitlines())
    if _lines_end(line) > n:
        return f"spec/firmware/{rel} has {n} lines, not {_lines_end(line)}"
    return ""


def _net_of_name(name: str, nl):
    """('net', name) | ('pin', ref, pin) | None."""
    if name in nl.nets:
        return ("net", name)
    if "." in name:
        ref, pin = name.split(".", 1)
        if pin in getattr(nl, "byref", {}).get(ref, {}):
            return ("pin", ref, pin)
    elif name in nl.comps:
        return ("ref", name)
    return None


def _manifest_ids(root: Path) -> set[str]:
    data = yaml.safe_load((root / "datasheets" / "manifest.yaml").read_text()) or {}
    return {e["id"] for e in data.get("entries", []) if isinstance(e, dict) and "id" in e}


def _model_problem(src: dict, root: Path) -> str:
    path, row = src.get("model"), src.get("row")
    m = re.fullmatch(r"analysis/([A-Za-z0-9_]+)/models/[A-Za-z0-9_]+\.py", path) if isinstance(path, str) else None
    if not m:
        return f"model {path!r} is not analysis/<domain>/models/<file>.py"
    if not (root / path).is_file():
        return f"model file {path} does not exist"
    cov = root / "analysis" / m[1] / "coverage.yaml"
    rows = (yaml.safe_load(cov.read_text()) or {}).get("rows", []) if cov.is_file() else []
    if row not in {r.get("id") for r in rows if isinstance(r, dict)}:
        return f"row {row!r} is not in analysis/{m[1]}/coverage.yaml"
    return ""


def problems(finding: dict, root: Path = ROOT, netlist=None) -> list[str]:
    """Error strings for a checked finding's `sources` and `as_built` (the caller decides which findings to check)."""
    fid = finding.get("id", "?")
    out: list[str] = []
    src = finding.get("sources")
    if not isinstance(src, list) or not src:
        return [f"{fid}.sources: a finding of a directive past the earlier list needs a non-empty list of typed sources"]
    nl = netlist if netlist is not None else read_netlist(root)
    ids = _manifest_ids(root)
    needs_as_built = False
    for i, s in enumerate(src):
        tag = f"{fid}.sources[{i}]"
        kinds = [k for k in TYPES if isinstance(s, dict) and k in s]
        if len(kinds) != 1:
            out.append(f"{tag}: needs exactly one of {sorted(TYPES)}")
            continue
        k = kinds[0]
        extra = set(s) - {k, *TYPES[k]}
        if extra or any(x not in s for x in TYPES[k]):
            out.append(f"{tag}: a {k} source has keys {[k, *TYPES[k]]} only")
            continue
        if k == "netlist":
            hit = _net_of_name(str(s[k]), nl) if isinstance(s[k], str) else None
            if not hit:
                out.append(f"{tag}: {s[k]!r} is not a part, pin or net of the netlist")
            elif hit[0] == "pin" and hit[1] == FPGA:
                needs_as_built = True
            elif hit[0] == "net" and any(ref == FPGA for ref, _ in nl.nets[hit[1]]):
                needs_as_built = True
        elif k == "datasheet":
            pg = s["page"]
            if s[k] not in ids:
                out.append(f"{tag}: datasheet id {s[k]!r} is not in datasheets/manifest.yaml")
            if not (isinstance(pg, int) and not isinstance(pg, bool) and pg > 0):
                out.append(f"{tag}: page {pg!r} must be a positive integer")
        elif k == "firmware":
            bad = _firmware_problem(s, root)
            if bad:
                out.append(f"{tag}: {bad}")
        else:
            bad = _model_problem(s, root)
            if bad:
                out.append(f"{tag}: {bad}")
    ab = finding.get("as_built")
    if ab is None:
        if needs_as_built:
            out.append(f"{fid}.as_built: a source on a U30 pin or a net U30 drives needs as_built "
                       "{state, firmware, line}")
    elif not isinstance(ab, dict) or set(ab) != {"state", "firmware", "line"} or not str(ab.get("state", "")).strip():
        out.append(f"{fid}.as_built: keys must be exactly state, firmware, line (state not empty)")
    else:
        bad = _firmware_problem(ab, root)
        if bad:
            out.append(f"{fid}.as_built: {bad}")
    return out
