#!/usr/bin/env python3
"""Write MPN, Manufacturer, DigiKey PN, LCSC (and Assembly) fields into the schematic symbols (par-04).

usage: parts/apply_fields.py [--project DIR ...] [--apply] [--final-parts parts/final_parts.csv]
                             [--decisions parts/legacy/decisions.csv]

Default is a dry run: it prints, per project and per ref, the fields that would be added or
changed. `--apply` writes the `.kicad_sch` files of the project, directly, and only when
`./run --native tools/kicad_ipc.py status --project DIR` prints `closed` (checked immediately
before the write of each project); otherwise it refuses and writes nothing. KiCad 10 has no
schematic API, so there is no IPC path (see docs/kicad-ipc.md). Projects default to both
`kicad` (2-RX) and `kicad-1rx` (1-RX).

Where the fields come from: parts/final_parts.csv is the one record of the user's par-03 choices
per board (`2rx` = kicad/, `1rx` = kicad-1rx/); parts/decisions.csv is the record of why. A row
supplies fields when its `applied_by` is `par-04`: MPN = chosen_mpn, Manufacturer, DigiKey PN =
digikey_pn, LCSC = lcsc (empty values are not written), and Assembly = hand-solder when its
route is `hand-solder` (so par-05 can leave the part out of the JLC files). Rows applied by a
later directive (par-12, rx1-03: footprint or design changes) and rows with no part (not fitted,
mechanical) get nothing here. One exception, stated by the directive: U45 of kicad-1rx/ takes
the 2-RX par-04 fields (LT6232CGN#PBF) until rx1-03 swaps it to the LT6231CS8#TRPBF. Where
decisions.csv names a different MPN than the row, the dry run says so.

The edit is a field edit only. For each symbol (top-level `(symbol` with a `lib_id`) of each
sheet, a new `(property "NAME" "VALUE" (at X Y 0) (effects (font (size 1.27 1.27)) (hide yes)))`
node is inserted right after the symbol's last existing property; a property that already has
the name only gets its value string replaced. Every other byte of the file is untouched.

API: load_fields(final_parts, decisions) -> {board: {ref: {field: value}}};
     symbols(text) -> [(ref, start, end)]; edit_text(text, fields) -> (new_text, [change]);
     plan(project_dir, fields) -> {Path: (old, new, [change])}; status(project_dir) -> str.
"""
from __future__ import annotations

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FINAL_PARTS = ROOT / "parts" / "final_parts.csv"
DECISIONS = ROOT / "parts" / "legacy" / "decisions.csv"
BOARDS = {"kicad": "2rx", "kicad-1rx": "1rx"}
FIELD_ORDER = ["MPN", "Manufacturer", "DigiKey PN", "LCSC", "Assembly"]
# (board, ref) -> (board whose par-04 row supplies the fields): directive step 3, 2026-11-23
BORROW = {("1rx", "U45"): "2rx"}


class ApplyError(Exception):
    """A refusal or a failed check; the message says what to do."""


# ---------------------------------------------------------------- the field set

def split_refs(text: str) -> list[str]:
    return [r.strip() for r in (text or "").split(";") if r.strip()]


def row_fields(row: dict) -> dict[str, str]:
    out = {"MPN": row["chosen_mpn"], "Manufacturer": row["manufacturer"],
           "DigiKey PN": row["digikey_pn"], "LCSC": row["lcsc"]}
    if row["route"] == "hand-solder":
        out["Assembly"] = "hand-solder"
    return {k: v.strip() for k, v in out.items() if v and v.strip()}


def load_fields(final_parts: Path = FINAL_PARTS) -> dict[str, dict[str, dict[str, str]]]:
    """{board: {ref: {field: value}}} for the rows applied by par-04, plus the borrowed refs."""
    with Path(final_parts).open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    out: dict[str, dict[str, dict[str, str]]] = {b: {} for b in BOARDS.values()}
    for r in rows:
        if r["applied_by"] != "par-04":
            continue
        for ref in split_refs(r["refs"]):
            out[r["board"]][ref] = row_fields(r)
    for (board, ref), src in BORROW.items():
        if ref in out[src]:
            out[board][ref] = dict(out[src][ref])
    return out


def decision_notes(fields: dict[str, dict[str, dict[str, str]]], decisions: Path = DECISIONS) -> dict:
    """{(board, ref): text} where decisions.csv names a different MPN than the field set."""
    if not Path(decisions).is_file():
        return {}
    with Path(decisions).open(newline="") as fh:
        dec = {r["ref"].strip(): r for r in csv.DictReader(fh) if r.get("ref", "").strip()}
    notes = {}
    for board, refs in fields.items():
        for ref, f in refs.items():
            d = dec.get(ref)
            if d and d.get("MPN", "").strip() and d["MPN"].strip() != f.get("MPN"):
                notes[(board, ref)] = f"decisions.csv has MPN {d['MPN'].strip()}"
    return notes


# ---------------------------------------------------------------- S-expression scanning

def close_of(text: str, i: int) -> int:
    """Index just past the `)` that closes the `(` at text[i]; strings are skipped."""
    depth, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ApplyError("unbalanced parentheses in the schematic")


def children(text: str, start: int, end: int):
    """(name, s, e) of every child list of the list at text[start:end]."""
    i = start + 1
    while i < end - 1:
        c = text[i]
        if c == '"':
            i += 1
            while text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "(":
            e = close_of(text, i)
            m = re.match(r"\(\s*([^\s()\"]+)", text[i:i + 80])
            yield (m.group(1) if m else "", i, e)
            i = e
            continue
        i += 1


def symbols(text: str) -> list[tuple[list[str], int, int]]:
    """([references], start, end) of every placed symbol (top-level `symbol` with a `lib_id`).

    A sheet used twice (rx.kicad_sch) holds one symbol block with one `(reference ...)` per
    instance, so a block can carry several references; the Reference property comes first."""
    root = text.index("(kicad_sch")
    out = []
    for name, s, e in children(text, root, close_of(text, root)):
        if name != "symbol":
            continue
        kids = list(children(text, s, e))
        if not any(k[0] == "lib_id" for k in kids):
            continue
        refs: list[str] = []
        for k, ks, ke in kids:
            if k == "property":
                m = re.match(r'\(property\s+"([^"]*)"\s+"((?:[^"\\]|\\.)*)"', text[ks:ke])
                if m and m.group(1) == "Reference":
                    refs.append(m.group(2))
            elif k == "instances":
                refs += re.findall(r'\(reference\s+"((?:[^"\\]|\\.)*)"', text[ks:ke])
        refs = list(dict.fromkeys(refs))
        if refs:
            out.append((refs, s, e))
    return out


def quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def property_node(name: str, value: str, x: str, y: str) -> str:
    return (f'\t\t(property {quote(name)} {quote(value)}\n'
            f'\t\t\t(at {x} {y} 0)\n'
            f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n'
            f'\t\t\t\t(hide yes)\n\t\t\t)\n\t\t)')


def edit_symbol(block: str, fields: dict[str, str]) -> tuple[str, list[tuple[str, str, str]]]:
    """(new block, [(field, old, new)]); old is '' for an added field."""
    kids = list(children(block, 0, len(block)))
    at = next(block[s:e] for k, s, e in kids if k == "at")
    m = re.match(r"\(at\s+(\S+)\s+(\S+)", at)
    x, y = m.group(1), m.group(2)
    props = {}
    for k, s, e in kids:
        if k == "property":
            pm = re.match(r'\(property\s+"([^"]*)"\s+"((?:[^"\\]|\\.)*)"', block[s:e])
            if pm:
                props[pm.group(1)] = (pm.group(2), s, e)
    last_end = max(e for k, s, e in kids if k == "property")
    edits: list[tuple[int, int, str]] = []      # (start, end, replacement)
    added = ""
    changes = []
    for name in FIELD_ORDER:
        if name not in fields:
            continue
        value = fields[name]
        if name in props:
            old, s, e = props[name]
            if old != value.replace("\\", "\\\\").replace('"', '\\"'):
                node = block[s:e]
                nm = re.match(r'(\(property\s+"[^"]*"\s+)"((?:[^"\\]|\\.)*)"', node)
                edits.append((s + nm.start(2) - 1, s + nm.end(2) + 1, quote(value)))
                changes.append((name, old, value))
        else:
            added += "\n" + property_node(name, value, x, y)
            changes.append((name, "", value))
    if added:
        edits.append((last_end, last_end, added))
    for s, e, rep in sorted(edits, reverse=True):
        block = block[:s] + rep + block[e:]
    return block, changes


def block_fields(refs: list[str], fields: dict[str, dict[str, str]]) -> dict[str, str]:
    """The field set of a symbol block: the union over its references; two different values for
    one field are a conflict (the block is shared, so it can hold only one)."""
    merged: dict[str, str] = {}
    for ref in refs:
        for k, v in fields.get(ref, {}).items():
            if merged.setdefault(k, v) != v:
                raise ApplyError(f"{'/'.join(refs)} share one symbol but want different {k}: "
                                 f"{merged[k]!r} and {v!r}")
    return merged


def edit_text(text: str, fields: dict[str, dict[str, str]]) -> tuple[str, list[tuple[str, str, str, str]]]:
    """Apply `fields` {ref: {field: value}} to one sheet's text: (new text, [(ref, field, old, new)])."""
    out, last, changes = [], 0, []
    for refs, s, e in symbols(text):
        want = block_fields(refs, fields)
        if not want:
            continue
        new, ch = edit_symbol(text[s:e], want)
        if not ch:
            continue
        out.append(text[last:s])
        out.append(new)
        last = e
        label = "/".join(r for r in refs if r in fields)
        changes += [(label, f, o, n) for f, o, n in ch]
    out.append(text[last:])
    return "".join(out), changes


# ---------------------------------------------------------------- projects

def project_sheets(project_dir: Path) -> list[Path]:
    return sorted(Path(project_dir).glob("*.kicad_sch"))


def plan(project_dir: Path, fields: dict[str, dict[str, str]]):
    """({sheet: (old, new, changes)} for sheets that change, [refs not placed in any sheet])."""
    result, seen = {}, set()
    for sheet in project_sheets(project_dir):
        old = sheet.read_text()
        seen |= {r for refs, _, _ in symbols(old) for r in refs}
        new, ch = edit_text(old, fields)
        if ch:
            result[sheet] = (old, new, ch)
    return result, sorted(set(fields) - seen)


def status(project_dir: Path) -> str:
    """The last line `tools/kicad_ipc.py status` prints for the project (closed, other, ipc)."""
    r = subprocess.run([str(ROOT / "run"), "--native", "tools/kicad_ipc.py", "status",
                        "--project", str(project_dir)], capture_output=True, text=True, cwd=ROOT)
    lines = (r.stdout or "").strip().splitlines()
    if r.returncode != 0 or not lines:
        raise ApplyError(f"could not read the KiCad status of {project_dir}: "
                         f"{(r.stderr or r.stdout).strip()[:200]}")
    return lines[-1].strip()


def ref_key(ref: str):
    m = re.match(r"^(\D*)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def report(name: str, planned, missing, notes) -> list[str]:
    lines = [f"== {name}"]
    per_ref: dict[str, list] = {}
    for sheet, (_, _, ch) in planned.items():
        for ref, f, o, n in ch:
            per_ref.setdefault(ref, []).append((sheet.name, f, o, n))
    for ref in sorted(per_ref, key=ref_key):
        sheet = per_ref[ref][0][0]
        lines.append(f"{ref} ({sheet})" + (f"  [{notes[ref]}]" if ref in notes else ""))
        for _, f, o, n in per_ref[ref]:
            lines.append(f"  {f}: {o!r} -> {n!r}" if o else f"  + {f} = {n!r}")
    for ref in missing:
        lines.append(f"{ref}: NOT PLACED in any sheet of {name}")
    lines.append(f"{len(per_ref)} refs, {sum(len(c) for _, _, c in planned.values())} field edits in "
                 f"{len(planned)} sheets" + (f"; {len(missing)} refs not placed" if missing else ""))
    return lines


def main(argv=None, status_fn=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project", action="append", metavar="DIR",
                    help="KiCad project directory (repeat; default kicad and kicad-1rx)")
    ap.add_argument("--apply", action="store_true",
                    help="write the sheets (default: dry run, nothing written)")
    ap.add_argument("--final-parts", type=Path, default=FINAL_PARTS)
    ap.add_argument("--decisions", type=Path, default=DECISIONS)
    a = ap.parse_args(argv)
    status_fn = status_fn or status

    all_fields = load_fields(a.final_parts)
    all_notes = decision_notes(all_fields, a.decisions)
    rc = 0
    work = []
    for d in a.project or list(BOARDS):
        dirp = Path(d) if Path(d).is_absolute() else ROOT / d
        board = BOARDS.get(dirp.name)
        if board is None:
            print(f"error: {d} is not one of {sorted(BOARDS)}", file=sys.stderr)
            return 2
        try:
            planned, missing = plan(dirp, all_fields[board])
        except ApplyError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        notes = {ref: t for (b, ref), t in all_notes.items() if b == board}
        print("\n".join(report(dirp.name, planned, missing, notes)))
        if missing:
            rc = 1
        work.append((dirp, planned))
    if not a.apply:
        print("dry run: nothing written (use --apply)")
        return rc
    if rc:
        print("refusing to write: refs missing from the schematic", file=sys.stderr)
        return rc
    for dirp, planned in work:
        st = status_fn(dirp)
        if st != "closed":
            print(f"refusing to write {dirp.name}: KiCad status is {st!r}, not 'closed'; "
                  "close KiCad (or the project) and run again", file=sys.stderr)
            return 3
        for sheet, (_, new, _) in planned.items():
            sheet.write_text(new)
        print(f"wrote {len(planned)} sheets in {dirp.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
