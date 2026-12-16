#!/usr/bin/env python3
"""Board compiler for Pillar 3 engineering analyses (PLAN.md Rules 2-6, 8, 9).

Single fast entry point for running, checking staleness, validating rules, and updating
`analysis/index.yaml` + `analysis/INDEX.md`.

Commands:
  ./run uv run python tools/analyze.py <domain> [...]       run domain(s): models -> tests -> cards -> index
  ./run uv run python tools/analyze.py --all                run all populated domains (parallel where independent)
  ./run uv run python tools/analyze.py --stale [domain...]  report stale domains without writing anything
  ./run uv run python tools/analyze.py --check [domain...]  validate Rules 2-6, 8, 9 without writing anything
      --no-placeholders     fail if any hand-over or survey row is still placeholder: true (Rule 3)
      --strict-numbers      pass --strict-numbers to cardkit --check
      --breadth-only        enforce empty deep/ (Step 4 mode; Step 2 prototype power/headroom exempted)
      --skip-tests          skip invoking pytest on domain tests (used when called from inside pytest)
      --budget SEC          wall-clock budget per domain in seconds (default 1200.0, Rule 6)

`--check` also runs the domain part of `tools/evaluations.py --check` (every planned evaluation of `spec/evaluations.yaml`
answered by a coverage.yaml row, by the planned method): a missing evaluation fails it. A run only warns about missing
evaluations, and refreshes `docs/evaluations.md` with the index.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
ANALYSIS_DIR = REPO_ROOT / "analysis"
SPEC_DIR = REPO_ROOT / "spec"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import coverage as COV  # noqa: E402
import freshness as FR  # noqa: E402
import handover as HO  # noqa: E402

DOMAINS = HO.DOMAINS
DIRECTIVE_MAP = {
    "power": "brd-01",
    "thermal": "brd-02",
    "sequencing": "brd-03",
    "rf_chain": "brd-04",
    "if_adc": "brd-05",
    "supply_noise": "brd-06",
    "layout": "brd-07",
    "clocks": "brd-08",
    "digital_io": "brd-09",
    "spurs": "brd-10",
    "bringup": "brd-12",
    "system": "brd-11",
}
HANDOVER_OWNERS = set(HO.HANDOVER_OWNERS)
# Step 2 prototype deep dive permitted during Step 4 breadth-only check (PLAN.md Rule 8)
PROTOTYPE_DEEP: set[tuple[str, str]] = {("power", "headroom")}
PROTOTYPE_DEEP_CARDS: set[tuple[str, str]] = {("power", "p10_headroom_deep")}

TIGHT_DB = 3.0
TIGHT_PCT = 10.0


def _is_db_unit(unit: str) -> bool:
    u = (unit or "").strip().lower()
    return u == "db" or u.startswith("db")


def _load_finding_ids(spec_dir: Path = SPEC_DIR) -> set[str]:
    p = Path(spec_dir) / "findings.yaml"
    if not p.is_file():
        return set()
    raw = yaml.safe_load(p.read_text()) or {}
    return {str(f["id"]) for f in raw.get("findings", []) if isinstance(f, dict) and "id" in f}


def _git_status_porcelain(repo: Path = REPO_ROOT) -> str:
    r = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return r.stdout


def populated_domains(analysis_dir: Path = ANALYSIS_DIR) -> list[str]:
    """Return domains that have a runnable breadth model (`survey.py` or `coverage.yaml`)."""
    adir = Path(analysis_dir)
    out = []
    for dom in DOMAINS:
        d = adir / dom
        if (d / "survey.py").is_file() or (d / "coverage.yaml").is_file():
            out.append(dom)
    return out


def domain_stage(dom: str, analysis_dir: Path = ANALYSIS_DIR) -> str:
    """Classify a domain's current stage: empty | prototype | breadth | depth."""
    d = Path(analysis_dir) / dom
    if not ((d / "survey.py").is_file() or (d / "coverage.yaml").is_file()):
        return "empty"
    deep_topics = _deep_topics(dom, analysis_dir)
    sfile = d / "sim" / "survey.json"
    if sfile.is_file():
        try:
            sdata = json.loads(sfile.read_text())
            if sdata.get("stage"):
                return str(sdata["stage"])
        except (OSError, json.JSONDecodeError):
            pass
    if deep_topics:
        return "depth"
    return "breadth"


def _deep_topics(dom: str, analysis_dir: Path = ANALYSIS_DIR) -> list[Path]:
    ddir = Path(analysis_dir) / dom / "deep"
    if not ddir.is_dir():
        return []
    return sorted(p for p in ddir.iterdir() if p.is_dir() and not p.name.startswith((".", "__")))


# ---------------------------------------------------------------------------- Rule 9: survey.json flagging
def row_meets_flag_criterion(row: dict[str, Any]) -> tuple[bool, str]:
    """Check PLAN.md Rule 9 flagging criteria for one `sim/survey.json` row.

    Returns `(should_flag, reason)`.
    """
    if row.get("out_of_range"):
        return True, "out of model validity range"
    if row.get("runnable") is False:
        return True, "no runnable model"
    status = str(row.get("status", ""))
    if status in ("Gap", "Marginal", "Not checked yet", "Above reference floor", "Below reference minimum"):
        return True, f"status is {status!r}"
    role = str(row.get("limit_role", "limit")).lower()
    if role == "reference":
        # Reference rows do not use the 3 dB / 10 % tight-margin band (matching tools/coverage.py)
        return False, ""
    margin = row.get("margin")
    unit = str(row.get("unit", ""))
    if margin is not None:
        m = float(margin)
        if m < 0:
            return True, f"negative margin ({m:g} {unit})"
        if _is_db_unit(unit):
            if m < TIGHT_DB:
                return True, f"margin {m:.2f} {unit} < {TIGHT_DB:g} dB"
        else:
            mrel = row.get("margin_rel_pct")
            if mrel is not None and float(mrel) < TIGHT_PCT:
                return True, f"relative margin {float(mrel):.1f}% < {TIGHT_PCT:g}%"
        unc = row.get("uncertainty")
        if unc is not None and float(unc) > m:
            return True, f"uncertainty ({float(unc):g}) exceeds margin ({m:g})"
    return False, ""


def check_survey_rule9(
    dom: str,
    *,
    analysis_dir: Path = ANALYSIS_DIR,
    spec_dir: Path = SPEC_DIR,
) -> list[str]:
    """Validate Rule 9 on `analysis/<dom>/sim/survey.json`."""
    errs: list[str] = []
    sfile = Path(analysis_dir) / dom / "sim" / "survey.json"
    if not sfile.is_file():
        return [f"{dom}: missing sim/survey.json"]
    try:
        data = json.loads(sfile.read_text())
    except json.JSONDecodeError as exc:
        return [f"{dom}: sim/survey.json is invalid JSON ({exc})"]

    findings = _load_finding_ids(spec_dir)
    rows_obj = data.get("rows")
    if isinstance(rows_obj, dict):
        rows_list = [{"id": k, **v} if isinstance(v, dict) and "id" not in v else v for k, v in rows_obj.items()]
    elif isinstance(rows_obj, list):
        rows_list = rows_obj
    else:
        return [f"{dom}: sim/survey.json must contain a 'rows' list or mapping"]

    if not rows_list:
        return [f"{dom}: sim/survey.json contains no rows"]

    for r in rows_list:
        if not isinstance(r, dict):
            errs.append(f"{dom}: sim/survey.json has non-mapping row {r!r}")
            continue
        rid = str(r.get("id", "<missing-id>"))
        should_flag, why = row_meets_flag_criterion(r)
        needs_depth = bool(r.get("needs_depth", False))
        fid = r.get("finding")
        if should_flag:
            if not needs_depth:
                errs.append(f"Rule 9 ({dom}#row:{rid}): meets flag criterion ({why}) but needs_depth is not true")
            if not fid:
                errs.append(f"Rule 9 ({dom}#row:{rid}): meets flag criterion ({why}) but has no finding ID")
        if fid:
            fids = [fid] if isinstance(fid, str) else list(fid)
            for one in fids:
                if str(one) not in findings:
                    errs.append(f"Rule 9 ({dom}#row:{rid}): finding {one!r} not found in spec/findings.yaml")
    return errs


# ---------------------------------------------------------------------------- Rule 8: deep/ & raised_by:
def check_deep_rule8(
    dom: str,
    *,
    analysis_dir: Path = ANALYSIS_DIR,
    spec_dir: Path = SPEC_DIR,
    breadth_only: bool = False,
) -> list[str]:
    """Structural Rule 8 checks on `analysis/<dom>/deep/<topic>/` and `cards.yaml` deep_dive cards."""
    errs: list[str] = []
    topics = _deep_topics(dom, analysis_dir)
    cards_path = Path(analysis_dir) / dom / "cards.yaml"
    cards_raw = yaml.safe_load(cards_path.read_text()) if cards_path.is_file() else {}
    cards = (cards_raw or {}).get("cards", []) or []
    dd_cards = [c for c in cards if isinstance(c, dict) and c.get("kind") == "deep_dive"]
    findings = _load_finding_ids(spec_dir)

    if breadth_only:
        for t in topics:
            if (dom, t.name) not in PROTOTYPE_DEEP:
                errs.append(
                    f"Rule 8 (--breadth-only): {dom}/deep/{t.name}/ must stay empty during Step 4 Breadth"
                )
        for c in dd_cards:
            cid = str(c.get("id", "<unknown>"))
            if (dom, cid) not in PROTOTYPE_DEEP_CARDS:
                errs.append(
                    f"Rule 8 (--breadth-only): {dom}#card:{cid} uses kind: deep_dive during Step 4 Breadth"
                )

    for c in dd_cards:
        cid = c.get("id", "<unknown>")
        rb = c.get("raised_by") or []
        if not rb:
            errs.append(f"Rule 8 ({dom}#card:{cid}): deep_dive card missing non-empty raised_by:")
        c_fids = c.get("findings") or []
        for f in c_fids:
            if str(f) not in findings:
                errs.append(f"Rule 8 ({dom}#card:{cid}): finding {f!r} not in spec/findings.yaml")

    for t in topics:
        has_model = any(t.glob("*.py"))
        if not has_model:
            errs.append(f"Rule 8 ({dom}/deep/{t.name}/): deep-dive folder has no Python model script")
        # Require at least one deep_dive card referencing this topic or having raised_by:
        if not dd_cards:
            errs.append(
                f"Rule 8 ({dom}/deep/{t.name}/): deep-dive folder exists but cards.yaml has no kind: deep_dive card"
            )
    return errs


# ---------------------------------------------------------------------------- Index generator
def update_index(analysis_dir: Path = ANALYSIS_DIR, handover_dir: Path = HO.HANDOVER_DIR) -> None:
    """Regenerate `analysis/index.yaml` and `analysis/INDEX.md` from live domain folders."""
    adir = Path(analysis_dir)
    hdir = Path(handover_dir)
    entries = []
    md_rows = []
    for dom in DOMAINS:
        stg = domain_stage(dom, adir)
        directive = DIRECTIVE_MAP[dom]
        item: dict[str, Any] = {"name": dom, "stage": stg, "directive": directive}
        ho_rel = None
        if dom in HANDOVER_OWNERS:
            ho_rel = f"analysis/_shared/handover/{dom}.yaml"
            item["handover"] = ho_rel
        # Count rows & flagged if survey.json exists
        sfile = adir / dom / "sim" / "survey.json"
        row_count = 0
        flagged_count = 0
        has_ph = False
        if sfile.is_file():
            try:
                sd = json.loads(sfile.read_text())
                rows_obj = sd.get("rows") or []
                rlist = list(rows_obj.values()) if isinstance(rows_obj, dict) else list(rows_obj)
                row_count = len(rlist)
                flagged_count = sum(1 for r in rlist if isinstance(r, dict) and r.get("needs_depth"))
                has_ph = any(isinstance(r, dict) and r.get("placeholder") for r in rlist)
            except (OSError, json.JSONDecodeError):
                pass
        if row_count:
            item["rows"] = row_count
            item["flagged"] = flagged_count
            item["placeholder"] = has_ph
        entries.append(item)

        ho_status = "—"
        if dom in HANDOVER_OWNERS:
            hp = hdir / f"{dom}.yaml"
            if hp.is_file():
                hdoc = yaml.safe_load(hp.read_text()) or {}
                ho_status = f"`{dom}.yaml` (placeholder)" if hdoc.get("placeholder") else f"`{dom}.yaml`"
            else:
                ho_status = f"`{dom}.yaml` (not yet published)"
        counts_str = f"{row_count} ({flagged_count} flagged)" if row_count else "—"
        md_rows.append(f"| `{dom}` | {stg} | `{directive}` | {counts_str} | {ho_status} |")

    yaml_header = (
        "# Pillar 3 semantic domains (generated by tools/analyze.py).\n"
    )
    (adir / "index.yaml").write_text(yaml_header + yaml.safe_dump({"domains": entries}, sort_keys=False))

    md = [
        "# Analysis Domain Index",
        "",
        "Generated by `tools/analyze.py` (`PLAN.md` Pillar 3). Each domain stands alone under",
        "`analysis/<domain>/`, publishes its cross-domain outputs to `analysis/_shared/handover/<domain>.yaml`,",
        "and renders through `tools/cardkit/`.",
        "",
        "| Domain | Stage | Directive | Survey Rows | Hand-Over |",
        "|---|---|---|---|---|",
        *md_rows,
        "",
    ]
    (adir / "INDEX.md").write_text("\n".join(md))


# ---------------------------------------------------------------------------- Execution & check
def _run_cmd(argv: list[str], cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True)


def check_stale(domains: list[str], analysis_dir: Path = ANALYSIS_DIR) -> tuple[list[str], dict[str, list[str]]]:
    """Return `(stale_domains, {dom: problems})` without writing any files (Rule 4)."""
    adir = Path(analysis_dir)
    stale: list[str] = []
    details: dict[str, list[str]] = {}
    for dom in domains:
        d = adir / dom
        if not (d / "freshness.yaml").is_file():
            probs = [f"{dom}: missing freshness.yaml (Rule 4)"]
        else:
            probs = FR.problems(d)
        details[dom] = probs
        if probs:
            stale.append(dom)
    return stale, details


def check_domain(
    dom: str,
    *,
    analysis_dir: Path = ANALYSIS_DIR,
    spec_dir: Path = SPEC_DIR,
    strict_numbers: bool = False,
    breadth_only: bool = False,
    skip_tests: bool = False,
    budget_s: float = 1200.0,
) -> tuple[list[str], float]:
    """Validate one populated domain without writing tracked files. Returns `(errors, elapsed_s)`."""
    t0 = time.monotonic()
    errs: list[str] = []
    d = Path(analysis_dir) / dom

    # 1. Rule 4: Freshness
    if not (d / "freshness.yaml").is_file():
        errs.append(f"{dom}: missing freshness.yaml (Rule 4)")
    else:
        for p in FR.problems(d):
            errs.append(f"Rule 4 ({dom}): {p}")

    # 2. Rule 9: survey.json margin/flagging + findings validation
    errs.extend(check_survey_rule9(dom, analysis_dir=analysis_dir, spec_dir=spec_dir))

    # 3. Rule 8: deep/ & raised_by:
    errs.extend(check_deep_rule8(dom, analysis_dir=analysis_dir, spec_dir=spec_dir, breadth_only=breadth_only))

    # 4. Model self-check (--check and --show both write nothing)
    runner = d / "run.py" if (d / "run.py").is_file() else (d / "survey.py" if (d / "survey.py").is_file() else None)
    if runner is not None:
        r = _run_cmd([sys.executable, str(runner), "--check"])
        if r.returncode != 0:
            tail = (r.stderr.strip() or r.stdout.strip())[-1200:]
            errs.append(f"{dom}: {runner.name} --check failed:\n{tail}")
        rs = _run_cmd([sys.executable, str(runner), "--show"])
        if rs.returncode != 0:
            tail = (rs.stderr.strip() or rs.stdout.strip())[-1200:]
            errs.append(f"{dom}: {runner.name} --show failed:\n{tail}")
        elif not rs.stdout.strip():
            errs.append(f"{dom}: {runner.name} --show produced empty output")

    # 5. Coverage check
    if (d / "coverage.yaml").is_file():
        r = _run_cmd([sys.executable, str(TOOLS_DIR / "coverage.py"), str(d), "--check"])
        if r.returncode != 0:
            tail = (r.stderr.strip() or r.stdout.strip())[-1200:]
            errs.append(f"{dom}: coverage.py --check failed:\n{tail}")
    else:
        errs.append(f"{dom}: missing coverage.yaml")

    # 6. Cardkit check (writes nothing)
    if (d / "cards.yaml").is_file():
        cmd = [sys.executable, str(TOOLS_DIR / "render_cards.py"), str(d / "cards.yaml"), "--check", "--strict-freshness"]
        if strict_numbers:
            cmd.append("--strict-numbers")
        r = _run_cmd(cmd)
        if r.returncode != 0:
            tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
            errs.append(f"{dom}: cardkit --check failed:\n{tail}")
    else:
        errs.append(f"{dom}: missing cards.yaml")

    # 7. Co-located domain tests
    tdir = d / "tests"
    if not skip_tests and tdir.is_dir() and list(tdir.glob("test_*.py")):
        r = _run_cmd([sys.executable, "-m", "pytest", str(tdir), "-q"])
        if r.returncode != 0:
            tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
            errs.append(f"{dom}: pytest failed:\n{tail}")

    # 8. Evaluations register: every planned evaluation answered, by the planned method (tools/evaluations.py)
    import evaluations as EV  # late: evaluations imports this module

    errs.extend(f"evaluations ({dom}): {e}" for e in EV.domain_problems(Path(analysis_dir).resolve().parent, dom))

    elapsed = time.monotonic() - t0
    if elapsed > budget_s:
        errs.append(f"Rule 6 ({dom}): check took {elapsed:.1f} s, exceeding {budget_s:.0f} s wall-clock budget")
    return errs, elapsed


def run_domain(
    dom: str,
    *,
    analysis_dir: Path = ANALYSIS_DIR,
    strict_numbers: bool = False,
    no_pdf: bool = False,
    skip_tests: bool = False,
    budget_s: float = 1200.0,
) -> tuple[list[str], float]:
    """Run one domain: model(s) -> freshness record -> tests -> cardkit render."""
    t0 = time.monotonic()
    errs: list[str] = []
    d = Path(analysis_dir) / dom

    runner = d / "run.py" if (d / "run.py").is_file() else (d / "survey.py" if (d / "survey.py").is_file() else None)
    if runner is None:
        return [f"{dom}: neither run.py nor survey.py found"], 0.0

    r = _run_cmd([sys.executable, str(runner)])
    if r.returncode != 0:
        tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
        return [f"{dom}: {runner.name} failed:\n{tail}"], time.monotonic() - t0

    if (d / "freshness.yaml").is_file():
        FR.write_record(d)

    tdir = d / "tests"
    if not skip_tests and tdir.is_dir() and list(tdir.glob("test_*.py")):
        r = _run_cmd([sys.executable, "-m", "pytest", str(tdir), "-q"])
        if r.returncode != 0:
            tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
            errs.append(f"{dom}: pytest failed:\n{tail}")

    if (d / "cards.yaml").is_file():
        cmd = [sys.executable, str(TOOLS_DIR / "render_cards.py"), str(d / "cards.yaml"), "--strict-freshness"]
        if strict_numbers:
            cmd.append("--strict-numbers")
        if no_pdf:
            cmd.append("--no-pdf")
        r = _run_cmd(cmd)
        if r.returncode != 0:
            tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
            errs.append(f"{dom}: cardkit render failed:\n{tail}")

    # Planned evaluations not answered yet: a warning here, an error of --check
    import evaluations as EV  # late: evaluations imports this module

    try:
        gone = EV.missing(Path(analysis_dir).resolve().parent, dom)
    except EV.EvalError as exc:
        print(f"[analyze] warning: {dom}: {exc}")
        gone = []
    if gone:
        print(f"[analyze] warning: {dom}: {len(gone)} planned evaluation(s) not answered yet: {', '.join(gone)}")

    elapsed = time.monotonic() - t0
    if elapsed > budget_s:
        errs.append(f"Rule 6 ({dom}): run took {elapsed:.1f} s, exceeding {budget_s:.0f} s wall-clock budget")
    return errs, elapsed


def _execution_waves(domains: list[str], handover_dir: Path = HO.HANDOVER_DIR) -> list[list[str]]:
    """Group domains into parallel waves respecting hand-over consumption (`consumes:`)."""
    remaining = list(domains)
    deps: dict[str, set[str]] = {d: set() for d in domains}
    for d in domains:
        hp = handover_dir / f"{d}.yaml"
        if hp.is_file():
            doc = yaml.safe_load(hp.read_text()) or {}
            for c in doc.get("consumes", []) or []:
                up = str(c).split(".", 1)[0]
                if up in deps and up != d:
                    deps[d].add(up)
    waves: list[list[str]] = []
    done: set[str] = set()
    while remaining:
        ready = [d for d in remaining if deps[d].issubset(done)]
        if not ready:
            raise HO.HandoverError(
                f"Rule 5 domain-level cycle prevents topological wave ordering among: {', '.join(remaining)}"
            )
        waves.append(ready)
        for d in ready:
            remaining.remove(d)
            done.add(d)
    return waves


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Board compiler for Pillar 3 engineering analyses (PLAN.md Rules 2-6, 8, 9).")
    ap.add_argument("domains", nargs="*", help=f"Domain name(s) to run/check ({', '.join(DOMAINS)})")
    ap.add_argument("--all", action="store_true", help="Target all populated domains")
    ap.add_argument("--stale", action="store_true", help="Report stale domains without modifying files (Rule 4)")
    ap.add_argument("--check", action="store_true", help="Validate without writing tracked files (Rules 2-6, 8, 9)")
    ap.add_argument("--no-placeholders", action="store_true", help="Fail if any placeholder hand-over or survey row remains (Rule 3)")
    ap.add_argument("--strict-numbers", action="store_true", help="Enforce cardkit --strict-numbers")
    ap.add_argument("--breadth-only", action="store_true", help="Fail on non-prototype deep/ folders (Rule 8 Step 4 mode)")
    ap.add_argument("--no-pdf", action="store_true", help="Skip PDF compilation when rendering cards")
    ap.add_argument("--skip-tests", action="store_true", help="Skip invoking pytest on domain tests")
    ap.add_argument("--budget", type=float, default=1200.0, help="Wall-clock hang guard per domain in seconds (default 1200; not a target to trim analyses for)")
    ap.add_argument("--jobs", type=int, default=4, help="Max parallel domains for --all (default 4)")
    args = ap.parse_args(argv)

    unknown = [d for d in args.domains if d not in DOMAINS]
    if unknown:
        print(f"[analyze] unknown domain(s): {', '.join(unknown)}; valid: {', '.join(DOMAINS)}", file=sys.stderr)
        return 2

    if args.all or (not args.domains and (args.check or args.stale)):
        targets = populated_domains()
    elif args.domains:
        targets = args.domains
    else:
        ap.print_help()
        return 2

    if args.stale:
        if not targets:
            print("[analyze] no populated domains to check for staleness")
            return 0
        stale, details = check_stale(targets)
        for dom in targets:
            if details[dom]:
                print(f"STALE  {dom}:")
                for p in details[dom]:
                    print(f"  - {p}")
            else:
                print(f"FRESH  {dom}")
        return 1 if stale else 0

    if args.check:
        t_total = time.monotonic()
        before_git = _git_status_porcelain()
        all_errs: list[str] = []

        # Hand-overs (Rules 2, 3, 5)
        all_errs.extend(HO.validate_all(no_placeholders=args.no_placeholders))

        for dom in targets:
            errs, dt = check_domain(
                dom,
                strict_numbers=args.strict_numbers,
                breadth_only=args.breadth_only,
                skip_tests=args.skip_tests,
                budget_s=args.budget,
            )
            status = "OK" if not errs else f"FAILED ({len(errs)} error(s))"
            print(f"[analyze] check {dom}: {status} ({dt:.1f} s)")
            all_errs.extend(errs)

        after_git = _git_status_porcelain()
        if after_git != before_git:
            all_errs.append(
                "Rule 6 git-clean violation: --check modified repository state!\n"
                f"Before:\n{before_git or '(clean)'}\nAfter:\n{after_git or '(clean)'}"
            )

        if all_errs:
            print(f"[analyze] check FAILED ({len(all_errs)} error(s), {time.monotonic() - t_total:.1f} s):", file=sys.stderr)
            for e in all_errs:
                print(f"  - {e}", file=sys.stderr)
            return 1
        print(
            f"[analyze] check PASSED ({len(targets)} domain(s), {time.monotonic() - t_total:.1f} s, git tree untouched)"
        )
        return 0

    # Normal run mode: execute domains (parallel waves when --all or multiple domains)
    if not targets:
        print("[analyze] no populated domains to run")
        return 0

    t_total = time.monotonic()
    all_errs = []
    waves = _execution_waves(targets)
    for wave in waves:
        if len(wave) == 1 or args.jobs <= 1:
            for dom in wave:
                errs, dt = run_domain(
                    dom,
                    strict_numbers=args.strict_numbers,
                    no_pdf=args.no_pdf,
                    skip_tests=args.skip_tests,
                    budget_s=args.budget,
                )
                print(f"[analyze] run {dom}: {'OK' if not errs else 'FAILED'} ({dt:.1f} s)")
                all_errs.extend(errs)
        else:
            with ThreadPoolExecutor(max_workers=min(args.jobs, len(wave))) as ex:
                futs = {
                    ex.submit(
                        run_domain,
                        dom,
                        strict_numbers=args.strict_numbers,
                        no_pdf=args.no_pdf,
                        skip_tests=args.skip_tests,
                        budget_s=args.budget,
                    ): dom
                    for dom in wave
                }
                for fut in as_completed(futs):
                    dom = futs[fut]
                    errs, dt = fut.result()
                    print(f"[analyze] run {dom}: {'OK' if not errs else 'FAILED'} ({dt:.1f} s)")
                    all_errs.extend(errs)

    # Validate hand-overs after run and refresh index
    all_errs.extend(HO.validate_all(no_placeholders=args.no_placeholders))
    update_index()
    import evaluations as EV  # late: evaluations imports this module

    try:
        EV.write_status(REPO_ROOT)
    except EV.EvalError as exc:
        print(f"[analyze] warning: docs/evaluations.md not refreshed: {exc}")

    if all_errs:
        print(f"[analyze] FAILED ({len(all_errs)} error(s), {time.monotonic() - t_total:.1f} s):", file=sys.stderr)
        for e in all_errs:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"[analyze] DONE ({len(targets)} domain(s), {time.monotonic() - t_total:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
