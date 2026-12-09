#!/usr/bin/env python3
"""Net changes to the 2-RX board: upstream schematic against kicad/ today (par-22 step 3).

Reads both schematics headless: the upstream commit the fork started from (UPSTREAM, 5fba6a3, the
upstream tip named in docs/surveys/upstream-survey.md; the first fork commit cf34c04 follows it) is
taken from git into a temporary folder, and `kicad-cli sch export netlist --format kicadxml` is run
on it and on kicad/. Per refdes it lists what differs:

  added / removed   the refdes is only on one side
  changed           value, footprint or symbol (library part) differs
  fields            only fields differ (MPN, Manufacturer, DigiKey, LCSC from par-04): one summary row

and matches each structural change to its decision in decisions.yaml (the `refs` of an item for the
2-RX board). A change with no decision, or a decision that says the board changes and has no change,
is an error: `--check` and the build fail on it.

    ./run analysis/13_parts_final/net_changes.py [--check] [--csv build/net_changes.csv]
"""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DECISIONS = HERE / "decisions.yaml"
UPSTREAM = "5fba6a3"  # upstream tip the fork started from (docs/surveys/upstream-survey.md)

# Properties that only say where a part sits in the sheet hierarchy.
SHEET_PROPS = {"Sheetname", "Sheetfile"}


def export_netlist(project_dir: Path, out: Path) -> None:
    sch = project_dir / "fmcw3.kicad_sch"
    subprocess.run(
        ["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), str(sch)],
        check=True, capture_output=True, text=True)


def upstream_project(dest: Path, commit: str = UPSTREAM) -> Path:
    """Write the schematics and project file of `commit` into dest/up.

    Upstream keeps its project at the repository root; the fork moved it to kicad/ (5ebde7f).
    """
    kdir = dest / "up"
    kdir.mkdir(parents=True, exist_ok=True)
    names = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "--name-only", commit],
                           check=True, capture_output=True, text=True).stdout.split("\n")
    for name in names:
        if name.endswith((".kicad_sch", ".kicad_pro")):
            data = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{name}"],
                                  check=True, capture_output=True).stdout
            (kdir / name).write_bytes(data)
    return kdir


def read_components(xml_path: Path) -> dict[str, dict]:
    comps: dict[str, dict] = {}
    for c in ET.parse(xml_path).getroot().iter("comp"):
        ref = c.get("ref")
        if not ref or ref.startswith("#"):
            continue
        ls = c.find("libsource")
        fields = {f.get("name"): (f.text or "").strip() for f in c.iter("field")}
        props = {p.get("name"): p.get("value", "") for p in c.findall("property")
                 if p.get("name") not in SHEET_PROPS}
        comps[ref] = {
            "value": (c.findtext("value") or "").strip(),
            "footprint": (c.findtext("footprint") or "").strip(),
            "part": ls.get("part", "") if ls is not None else "",
            "fields": fields,
            "props": props,
        }
    return comps


def refkey(ref: str):
    i = len(ref.rstrip("0123456789"))
    return (ref[:i], int(ref[i:]) if ref[i:].isdigit() else 0, ref)


def diff(up: dict[str, dict], cur: dict[str, dict]) -> list[dict]:
    """One row per refdes that differs: kind added, removed, changed, fields."""
    rows = []
    for ref in sorted(set(up) | set(cur), key=refkey):
        a, b = up.get(ref), cur.get(ref)
        if a is None or b is None:
            src = b or a
            rows.append({"ref": ref, "kind": "added" if a is None else "removed",
                         "what": "part, value, footprint", "upstream": "" if a is None else f"{a['value']} [{a['footprint']}]",
                         "now": "" if b is None else f"{b['value']} [{b['footprint']}]",
                         "field_names": "", "part": src["part"]})
            continue
        what, before, after = [], [], []
        for key in ("part", "value", "footprint"):
            if a[key] != b[key]:
                what.append(key)
                before.append(a[key])
                after.append(b[key])
        if what:
            rows.append({"ref": ref, "kind": "changed", "what": ", ".join(what),
                         "upstream": " | ".join(before), "now": " | ".join(after),
                         "field_names": "", "part": b["part"]})
            continue
        names = sorted(n for n in set(a["fields"]) | set(b["fields"])
                       if a["fields"].get(n, "") != b["fields"].get(n, ""))
        names += sorted(n for n in set(a["props"]) | set(b["props"])
                        if a["props"].get(n, "") != b["props"].get(n, ""))
        if names:
            rows.append({"ref": ref, "kind": "fields", "what": "fields", "upstream": "", "now": "",
                         "field_names": ";".join(names), "part": b["part"]})
    return rows


def decision_refs(decisions: dict) -> dict[str, list[int]]:
    """refdes -> ids of the items that name it for the 2-RX board."""
    out: dict[str, list[int]] = {}
    for item in decisions["items"]:
        refs = item.get("refs") or {}
        for ref in refs.get("2rx", []) if isinstance(refs, dict) else []:
            out.setdefault(ref, []).append(item["id"])
    # decided changes with no item yet (decisions.yaml net_change_decisions), by their string id
    for extra in decisions.get("net_change_decisions") or []:
        for ref in extra["refs"]:
            out.setdefault(ref, []).append(extra["id"])
    return out


def claims_change(item: dict) -> bool:
    """True when the item says the 2-RX board differs from upstream's."""
    refs = item.get("refs") or {}
    if not isinstance(refs, dict) or not refs.get("2rx"):
        return False
    bc = item.get("board_change")
    if isinstance(bc, dict):
        bc = bc.get("2rx")
    return bc != "No board change"


def match(rows: list[dict], decisions: dict) -> tuple[list[dict], list[str]]:
    """Add `items` (decision ids) to each structural row; return it and the errors."""
    by_ref = decision_refs(decisions)
    errors, differing = [], set()
    for r in rows:
        # A field-only row is the summary row; its decision (the part number of item N) is
        # named when the ref is in an item, but a field-only ref needs none.
        r["items"] = by_ref.get(r["ref"], [])
        differing.add(r["ref"])
        if r["kind"] != "fields" and not r["items"]:
            errors.append(f"change with no decision: {r['ref']} ({r['kind']}: {r['what']})")
    for item in decisions["items"]:
        if claims_change(item) and not differing & set(item["refs"]["2rx"]):
            errors.append(f"decision with no change: item {item['id']} ({item['key']}) names "
                          f"{', '.join(item['refs']['2rx'])} and none differs from upstream")
    for extra in decisions.get("net_change_decisions") or []:
        if not differing & set(extra["refs"]):
            errors.append(f"decision with no change: {extra['id']} names {', '.join(extra['refs'])} "
                          "and none differs from upstream")
    return rows, errors


def summary(rows: list[dict]) -> dict:
    fields = [r for r in rows if r["kind"] == "fields"]
    names = sorted({n for r in fields for n in r["field_names"].split(";") if n})
    return {"structural": [r for r in rows if r["kind"] != "fields"],
            "field_refs": [r["ref"] for r in fields], "field_names": names}


def net_changes(decisions_path: Path = DECISIONS, commit: str = UPSTREAM) -> tuple[list[dict], list[str]]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        up_dir = upstream_project(tmp, commit)
        export_netlist(up_dir, tmp / "up.xml")
        export_netlist(ROOT / "kicad", tmp / "cur.xml")
        rows = diff(read_components(tmp / "up.xml"), read_components(tmp / "cur.xml"))
    return match(rows, yaml.safe_load(decisions_path.read_text()))


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["ref", "kind", "what", "upstream", "now", "field_names", "items"]
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow([";".join(map(str, r[c])) if c == "items" else r[c] for c in cols])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 on a change without a decision or the reverse")
    ap.add_argument("--csv", default=str(HERE / "build" / "net_changes.csv"))
    args = ap.parse_args(argv)
    rows, errors = net_changes()
    write_csv(rows, Path(args.csv))
    s = summary(rows)
    print(f"{len(s['structural'])} structural changes against upstream {UPSTREAM}; "
          f"{len(s['field_refs'])} parts with field-only changes ({', '.join(s['field_names'])})")
    for r in s["structural"]:
        print(f"  {r['ref']:6} {r['kind']:8} {r['what']}: {r['upstream']} -> {r['now']}  items {r['items']}")
    for e in errors:
        print("ERROR:", e, file=sys.stderr)
    return 1 if errors and args.check else 0


if __name__ == "__main__":
    raise SystemExit(main())
