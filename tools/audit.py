#!/usr/bin/env python3
"""brd-14 step 8: check `analysis/<domain>/audit.yaml`, the record of the two independent reviews.

  tools/audit.py --check <domain>     exit 1 when the file is missing or invalid, listing each problem

Schema (see docs/analysis-rubric.md; the first four keys are the earlier format):
  directive, date, auditor
  evaluations: {<EVAL-ID>: {checked: str, result: pass|fixed|finding}}   one entry per evaluation id of the domain
  reviews:  two or more of {reviewer, focus: numbers|steps, round: 1|2, sampled: [{row, claimed, rederived, source}],
            rechecked: [gap ids]   (round 2 only)}
            round 1 covers both focus values with different reviewers; `row` is a row id of the domain's coverage.yaml.
  gaps:     list (may be empty) of {id, class: number|rating|source|evidence|cosmetic, found_by: <reviewer>,
            fixed_in: <commit sha or "open">, note: str (non-empty for cosmetic: the cardkit note it went to)}
            a gap of class number, rating or source needs a round-2 review that lists its id under `rechecked`.
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import evaluations as EV  # noqa: E402

FOCUS = ("numbers", "steps")
GAP_CLASSES = ("number", "rating", "source", "evidence", "cosmetic")
SECOND_ROUND = ("number", "rating", "source")
RESULTS = ("pass", "fixed", "finding")
KEYS = {"directive", "date", "auditor", "evaluations", "reviews", "gaps"}


def path(domain: str, root: Path = ROOT) -> Path:
    return Path(root) / "analysis" / domain / "audit.yaml"


def _s(v) -> str:
    return str(v).strip() if v is not None else ""


def problems(domain: str, root: Path = ROOT, require_present: bool = True) -> list[str]:
    root = Path(root)
    p = path(domain, root)
    w = f"analysis/{domain}/audit.yaml"
    if not p.is_file():
        return [f"{w}: missing (two reviews are recorded here before the directive is awaiting review or done)"] if require_present else []
    try:
        a = yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        return [f"{w}: not valid YAML ({e})"]
    if not isinstance(a, dict):
        return [f"{w}: a mapping of {sorted(KEYS)}"]
    bad: list[str] = []
    if set(a) != KEYS:
        bad.append(f"{w}: keys are exactly {sorted(KEYS)}, not {sorted(a)}")
    try:
        reg = EV.load_register(root)
    except EV.EvalError as e:
        return bad + [str(e)]
    want = (reg["domains"].get(domain) or {}).get("directive")
    if a.get("directive") != want:
        bad.append(f"{w}.directive: {a.get('directive')!r}, but {domain} is {want}")
    dt = a.get("date")
    if not isinstance(dt, datetime.date) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", _s(dt)):
        bad.append(f"{w}.date: YYYY-MM-DD, not {dt!r}")
    if not _s(a.get("auditor")):
        bad.append(f"{w}.auditor: missing")

    own = [str(e["id"]) for e in EV.of_domain(reg, domain)]
    evs = a.get("evaluations")
    if not isinstance(evs, dict) or not evs:
        bad.append(f"{w}.evaluations: a mapping of evaluation id to {{checked, result}}")
    else:
        for eid, rec in evs.items():
            x = f"{w}.evaluations.{eid}"
            if str(eid) not in own:
                bad.append(f"{x}: not an evaluation of {domain}")
            if not isinstance(rec, dict) or set(rec) != {"checked", "result"}:
                bad.append(f"{x}: a mapping of exactly `checked` and `result`")
                continue
            if not _s(rec.get("checked")):
                bad.append(f"{x}.checked: what was recomputed or read, not empty")
            if rec.get("result") not in RESULTS:
                bad.append(f"{x}.result: {rec.get('result')!r} is one of {RESULTS}")
        bad += [f"{w}.evaluations.{i}: missing (every evaluation of {domain} is audited)" for i in own if i not in {str(k) for k in evs}]

    rows = {str(r.get("id")) for r in EV._rows(EV.load_coverage(root, domain))}
    reviews = a.get("reviews")
    reviewers: set[str] = set()
    rechecked: set[str] = set()
    if not isinstance(reviews, list) or len(reviews) < 2:
        bad.append(f"{w}.reviews: a list of two or more reviews (focus numbers and focus steps)")
        reviews = [] if not isinstance(reviews, list) else reviews
    r1_focus: set[str] = set()
    r1_names: set[str] = set()
    for i, r in enumerate(reviews):
        x = f"{w}.reviews[{i}]"
        if not isinstance(r, dict):
            bad.append(f"{x}: a mapping of reviewer, focus, round, sampled")
            continue
        name = _s(r.get("reviewer"))
        if not name:
            bad.append(f"{x}.reviewer: missing")
        reviewers.add(name)
        if r.get("focus") not in FOCUS:
            bad.append(f"{x}.focus: {r.get('focus')!r} is one of {FOCUS}")
        if r.get("round") not in (1, 2) or isinstance(r.get("round"), bool):
            bad.append(f"{x}.round: 1 or 2, not {r.get('round')!r}")
        elif r["round"] == 1:
            r1_focus.add(r.get("focus"))
            r1_names.add(name)
        s = r.get("sampled")
        if not isinstance(s, list) or not s:
            bad.append(f"{x}.sampled: a non-empty list of {{row, claimed, rederived, source}}")
        else:
            for j, e in enumerate(s):
                y = f"{x}.sampled[{j}]"
                if not isinstance(e, dict) or not {"row", "claimed", "rederived", "source"} <= set(e):
                    bad.append(f"{y}: a mapping with row, claimed, rederived, source")
                    continue
                if str(e["row"]) not in rows:
                    bad.append(f"{y}.row: {e['row']!r} is not a row id of analysis/{domain}/coverage.yaml")
                if e["claimed"] is None or e["rederived"] is None:
                    bad.append(f"{y}: claimed and rederived are both recorded")
                if not _s(e["source"]):
                    bad.append(f"{y}.source: where the re-derived value came from")
        if r.get("round") == 2:
            rc = r.get("rechecked")
            if not isinstance(rc, list) or not rc:
                bad.append(f"{x}.rechecked: a round-2 review lists the gap ids it rechecked")
            else:
                rechecked.update(str(g) for g in rc)
    if reviews and not set(FOCUS) <= r1_focus:
        bad.append(f"{w}.reviews: round 1 covers both focus values {FOCUS}, has {sorted(f for f in r1_focus if f)}")
    if reviews and len(r1_names - {""}) < 2:
        bad.append(f"{w}.reviews: round 1 is by two different reviewers, has {sorted(r1_names - {''})}")

    gaps = a.get("gaps")
    if not isinstance(gaps, list):
        bad.append(f"{w}.gaps: a list (empty when the reviews found none)")
        gaps = []
    ids: set[str] = set()
    for i, g in enumerate(gaps):
        x = f"{w}.gaps[{i}]"
        if not isinstance(g, dict):
            bad.append(f"{x}: a mapping of id, class, found_by, fixed_in, note")
            continue
        gid = _s(g.get("id"))
        if not gid:
            bad.append(f"{x}.id: missing")
        elif gid in ids:
            bad.append(f"{x}.id: {gid!r} twice")
        ids.add(gid)
        cls = g.get("class")
        if cls not in GAP_CLASSES:
            bad.append(f"{x}.class: {cls!r} is one of {GAP_CLASSES}")
        if _s(g.get("found_by")) not in reviewers:
            bad.append(f"{x}.found_by: {g.get('found_by')!r} is not a reviewer in `reviews`")
        fx = _s(g.get("fixed_in"))
        if not (fx == "open" or re.fullmatch(r"[0-9a-f]{7,40}", fx)):
            bad.append(f"{x}.fixed_in: a commit sha or \"open\", not {g.get('fixed_in')!r}")
        if cls == "cosmetic" and not _s(g.get("note")):
            bad.append(f"{x}.note: a cosmetic gap names the cardkit note it went to (runs/<id>/notes.md line or issue)")
        if cls in SECOND_ROUND and gid and gid not in rechecked:
            bad.append(f"{x}: a {cls} gap needs a round-2 review that lists {gid!r} under `rechecked`")
    bad += [f"{w}.reviews: round 2 rechecks {g!r}, which is not a gap id" for g in sorted(rechecked - ids)]
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", metavar="DOMAIN", required=True)
    ap.add_argument("--root", default=str(ROOT), help="repository root (a lane worktree)")
    ns = ap.parse_args(argv)
    errs = problems(ns.check, Path(ns.root), require_present=True)
    if errs:
        print("\n".join(errs))
        return 1
    print(f"analysis/{ns.check}/audit.yaml: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
