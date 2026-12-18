#!/usr/bin/env python3
"""The evaluations register, `spec/evaluations.yaml`, checked against the results, and the tables generated from it.

Every planned evaluation has a permanent id (PWR-07), a domain and a directive. A `coverage.yaml` row names the evaluations
it answers (`answers: [PWR-07]`); a coverage.yaml may carry `method_changes: {PWR-07: "why a weaker method is enough"}`.
Nothing here keeps a status: it is worked out from the results.

    ./run uv run python tools/evaluations.py                     the status of every evaluation, counted per domain
    ./run uv run python tools/evaluations.py --check [DOMAIN...] exit 1 on a problem; writes nothing
    ./run uv run python tools/evaluations.py --write             regenerate the directive blocks and docs/evaluations.md
    ./run uv run python tools/evaluations.py --audits            every populated domain but `system` has its audit.yaml
    ./run uv run python tools/evaluations.py --complete          no evaluation of a breadth directive is left `planned`

`--check` checks: the register is well formed; every `answers` id exists and belongs to the row's domain; every planned
evaluation of a checked domain (the named ones, else every populated one) is answered by a row with a result, or by a `not
evaluated` row with a `reason` and a `finding`; every row answers at least one evaluation; the planned method is met
(simulation by a simulated or behavioural row, calculation by those or a calculated one, datasheet by any evaluated row),
else `method_changes` gives the reason; a published hand-over consumes exactly the domains the register says (not checked
for `all`); an audit.yaml, where there is one, is well formed; every non-closed finding is owned by exactly one evaluation,
and the first brd-NN of its `answered_by` is that evaluation's directive; the generated blocks and docs/evaluations.md are
current. `--audits` and `--complete` add their rule to `--check`, or run alone.

A directive block (between `<!-- evaluations:begin ...` and `<!-- evaluations:end -->`) holds no status, because a
directive is frozen once approved. A row is flagged as `sim/survey.json` records it (`needs_depth`, which Rule 9 of
tools/analyze.py keeps equal to the flag rule of tools/coverage.py); a row missing from survey.json is flagged by
tools/coverage.py's own number rules, run without the netlist.

audit.yaml (analysis/<domain>/audit.yaml, written by the main session from the independent audit):
    directive: brd-01
    date: 2026-12-20
    auditor: verifier
    evaluations:
      PWR-01: {checked: "what was recomputed or read", result: pass | fixed | finding}
"""
from __future__ import annotations

import argparse
import copy
import datetime
import json
import re
import sys
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import analyze as AN  # noqa: E402
import coverage as COV  # noqa: E402

REGISTER = Path("spec/evaluations.yaml")
FINDINGS = Path("spec/findings.yaml")
STATUS_DOC = Path("docs/evaluations.md")
DIRECTIVES = Path("docs/directives")
GOAL = Path("docs/goals/analysis-breadth.md")
HANDOVERS = Path("analysis/_shared/handover")
BEGIN, END = "<!-- evaluations:begin", "<!-- evaluations:end -->"

METHODS = ("simulation", "calculation", "datasheet")
# the coverage.yaml row methods that meet each planned method
MEETS = {
    "simulation": {"simulated", "behavioural"},
    "calculation": {"simulated", "behavioural", "calculated"},
    "datasheet": {"simulated", "behavioural", "calculated", "datasheet"},
}
NOT_EVALUATED = "not evaluated"
STATUSES = ("planned", "done", "flagged", "not evaluated")
AUDIT_KEYS = {"directive", "date", "auditor", "evaluations"}
AUDIT_OPTIONAL = {"reviews", "gaps"}     # the two-review record of brd-14, checked by tools/audit.py
AUDIT_RESULTS = ("pass", "fixed", "finding")
NO_AUDIT = {"system"}       # brd-11 audits the convergence itself
DAGGER = "†"
BRD = re.compile(r"\bbrd-\d{2}\b")


class EvalError(Exception):
    """A file cannot be read at all."""


# ------------------------------------------------------------------------------------------------------ reading
MAX_ANSWERS = 2               # one result cannot stand for a whole domain


def _yaml(p: Path):
    try:
        return yaml.safe_load(p.read_text())
    except yaml.YAMLError as e:
        raise EvalError(f"{p}: not valid YAML ({e})")


def load_register(root: Path = ROOT) -> dict:
    p = Path(root) / REGISTER
    if not p.is_file():
        raise EvalError(f"{REGISTER} does not exist")
    reg = _yaml(p) or {}
    if not isinstance(reg, dict) or not isinstance(reg.get("domains"), dict) or not isinstance(reg.get("evaluations"), list):
        raise EvalError(f"{REGISTER}: needs a `domains:` mapping and an `evaluations:` list")
    return reg


def load_findings(root: Path = ROOT) -> list[dict]:
    p = Path(root) / FINDINGS
    if not p.is_file():
        return []
    return [f for f in (_yaml(p) or {}).get("findings") or [] if isinstance(f, dict)]


def mandatory_depth() -> frozenset:
    from cardkit.schema import MANDATORY_DEPTH_FINDINGS    # imported late: cardkit pulls in matplotlib
    return MANDATORY_DEPTH_FINDINGS


def evals_by_id(reg: dict) -> dict:
    return {str(e.get("id")): e for e in reg["evaluations"] if isinstance(e, dict)}


def of_domain(reg: dict, dom: str) -> list[dict]:
    return [e for e in reg["evaluations"] if isinstance(e, dict) and e.get("domain") == dom]


def load_coverage(root: Path, dom: str) -> dict | None:
    p = Path(root) / "analysis" / dom / "coverage.yaml"
    if not p.is_file():
        return None
    cov = _yaml(p) or {}
    if not isinstance(cov, dict):
        raise EvalError(f"analysis/{dom}/coverage.yaml: not a mapping")
    return cov


def _rows(cov: dict | None) -> list[dict]:
    return [r for r in (cov or {}).get("rows") or [] if isinstance(r, dict)]


def _answers(row: dict) -> list:
    a = row.get("answers")
    return a if isinstance(a, list) else []


def has_result(row: dict) -> bool:
    r = row.get("result")
    return row.get("method") != NOT_EVALUATED and isinstance(r, dict) and (r.get("typ") is not None or r.get("worst") is not None)


def not_evaluated_ok(row: dict) -> bool:
    return row.get("method") == NOT_EVALUATED and bool(row.get("reason")) and bool(row.get("finding"))


# ------------------------------------------------------------------------------------------------------ the register
def register_problems(reg: dict, finding_ids: set | None = None) -> list[str]:
    """The register is well formed: domains known with a unique prefix and their analyze.DIRECTIVE_MAP directive; ids
    unique, `<prefix>-NN` of their domain; directive, method, wording and findings valid; `raised_by` an existing id."""
    bad: list[str] = []
    doms = reg["domains"]
    prefixes: dict[str, str] = {}
    for dom, d in doms.items():
        w = f"domains.{dom}"
        if dom not in AN.DOMAINS:
            bad.append(f"{w}: not a domain of tools/analyze.py ({', '.join(AN.DOMAINS)})")
        if not isinstance(d, dict):
            bad.append(f"{w}: not a mapping")
            continue
        if not re.fullmatch(r"[A-Z]{2,4}", str(d.get("prefix", ""))):
            bad.append(f"{w}.prefix: {d.get('prefix')!r} is two to four capitals")
        elif d["prefix"] in prefixes:
            bad.append(f"{w}.prefix: {d['prefix']} is also the prefix of {prefixes[d['prefix']]}")
        else:
            prefixes[d["prefix"]] = dom
        if d.get("directive") != AN.DIRECTIVE_MAP.get(dom):
            bad.append(f"{w}.directive: {d.get('directive')!r}, but tools/analyze.py gives {AN.DIRECTIVE_MAP.get(dom)!r}")
        c = d.get("consumes")
        if c != "all" and (not isinstance(c, list) or any(x not in doms or x == dom for x in c)):
            bad.append(f"{w}.consumes: `all` or a list of other domains of the register, not {c!r}")
        for k in ("requirements", "creates"):
            if not isinstance(d.get(k), list):
                bad.append(f"{w}.{k}: a list")
        for x in d.get("requirements") or []:
            if not re.fullmatch(r"REQ-\d{2}", str(x)):
                bad.append(f"{w}.requirements: {x!r} is not a REQ-NN id")
    missing = [x for x in AN.DOMAINS if x not in doms]
    if missing:
        bad.append(f"domains: {', '.join(missing)} missing")

    ids: set[str] = set()
    all_ids = {str(e.get("id")) for e in reg["evaluations"] if isinstance(e, dict)}
    for i, e in enumerate(reg["evaluations"]):
        if not isinstance(e, dict) or not e.get("id"):
            bad.append(f"evaluations[{i}]: a mapping with an `id`")
            continue
        eid = str(e["id"])
        w = f"evaluations.{eid}"
        if eid in ids:
            bad.append(f"{w}: the id is used twice")
        ids.add(eid)
        extra = set(e) - {"id", "domain", "directive", "what", "how", "method", "findings", "raised_by"}
        if extra:
            bad.append(f"{w}: unknown field(s) {sorted(extra)}")
        dom = e.get("domain")
        d = doms.get(dom) if isinstance(doms.get(dom), dict) else None
        if d is None:
            bad.append(f"{w}.domain: {dom!r} is not a domain of the register")
        elif not re.fullmatch(rf"{re.escape(str(d.get('prefix')))}-\d{{2}}", eid):
            bad.append(f"{w}: the id of a {dom} evaluation is {d.get('prefix')}-NN")
        rb = e.get("raised_by")
        if rb is None:
            if dom in AN.DIRECTIVE_MAP and e.get("directive") != AN.DIRECTIVE_MAP[dom]:
                bad.append(f"{w}.directive: {e.get('directive')!r}, but {dom} is {AN.DIRECTIVE_MAP[dom]} (tools/analyze.py)")
        else:
            if str(rb) not in all_ids or str(rb) == eid:
                bad.append(f"{w}.raised_by: {rb!r} is not another evaluation of the register")
            if not re.fullmatch(r"dep-\d{2}", str(e.get("directive", ""))):
                bad.append(f"{w}.directive: a deep dive (raised_by) belongs to a dep-NN directive, not {e.get('directive')!r}")
        if e.get("method") not in METHODS:
            bad.append(f"{w}.method: {e.get('method')!r} is one of {METHODS}")
        for k in ("what", "how"):
            if not isinstance(e.get(k), str) or not e[k].strip():
                bad.append(f"{w}.{k}: missing")
        fl = e.get("findings")
        if not isinstance(fl, list):
            bad.append(f"{w}.findings: a list (empty when none)")
        elif finding_ids is not None:
            for f in fl:
                if str(f) not in finding_ids:
                    bad.append(f"{w}.findings: {f!r} is not an id of {FINDINGS}")
    return bad


def findings_problems(reg: dict, findings: list[dict]) -> list[str]:
    """Every non-closed finding is owned by exactly one evaluation, and the first brd-NN of its `answered_by` is that
    evaluation's directive."""
    owner: dict[str, list[dict]] = {}
    for e in reg["evaluations"]:
        if isinstance(e, dict):
            for f in e.get("findings") or []:
                owner.setdefault(str(f), []).append(e)
    bad = []
    for f in findings:
        if f.get("status") == "closed":
            continue
        fid = str(f.get("id"))
        own = owner.get(fid, [])
        if not own:
            bad.append(f"finding {fid} ({f.get('status')}): owned by no evaluation of {REGISTER}")
            continue
        if len(own) > 1:
            bad.append(f"finding {fid}: owned by {len(own)} evaluations ({', '.join(str(e['id']) for e in own)}); one owns it")
            continue
        m = BRD.search(str(f.get("answered_by", "")))
        want = own[0].get("directive")
        if not m or m.group(0) != want:
            bad.append(f"finding {fid}: owned by {own[0]['id']} ({want}), but the first brd-NN of its answered_by is "
                       f"{m.group(0) if m else 'missing'}")
    return bad


# ------------------------------------------------------------------------------------------------------ the results
def _survey_flags(root: Path, dom: str) -> dict:
    p = Path(root) / "analysis" / dom / "sim" / "survey.json"
    if not p.is_file():
        return {}
    try:
        rows = json.loads(p.read_text()).get("rows") or {}
    except (OSError, json.JSONDecodeError, AttributeError):
        return {}
    items = rows.values() if isinstance(rows, dict) else rows
    return {str(r["id"]): bool(r.get("needs_depth")) for r in items if isinstance(r, dict) and r.get("id")}


def _coverage_flagged(adir: Path, row: dict, res=None) -> bool:
    """tools/coverage.py's flag of one row, from its numbers alone (no netlist); `res` a COV.Resolver of the folder to reuse."""
    r = COV.Row(str(row.get("id")), copy.deepcopy(row))
    COV._numbers(r, res or COV.Resolver(adir), [], [], [], {}, None, adir)
    return r.flagged


def row_flags(root: Path, dom: str, cov: dict | None) -> dict[str, bool]:
    survey = _survey_flags(root, dom)
    adir = Path(root) / "analysis" / dom
    res = COV.Resolver(adir)
    out = {}
    for row in _rows(cov):
        rid = str(row.get("id"))
        if row.get("method") == NOT_EVALUATED:
            out[rid] = True
        elif rid in survey:
            out[rid] = survey[rid]
        else:
            out[rid] = _coverage_flagged(adir, row, res)
    return out


def answering(cov: dict | None) -> dict[str, list[dict]]:
    """{evaluation id: [rows that answer it and count: a result, or `not evaluated`]}."""
    out: dict[str, list[dict]] = {}
    for row in _rows(cov):
        if has_result(row) or row.get("method") == NOT_EVALUATED:
            for a in _answers(row):
                out.setdefault(str(a), []).append(row)
    return out


def statuses(root: Path = ROOT, reg: dict | None = None) -> dict[str, str]:
    """{evaluation id: planned | done | flagged | not evaluated}, from each domain's coverage.yaml."""
    reg = reg or load_register(root)
    out = {}
    for dom in reg["domains"]:
        cov = load_coverage(root, dom)
        ans = answering(cov)
        flags = row_flags(root, dom, cov) if cov else {}
        for e in of_domain(reg, dom):
            rows = ans.get(str(e["id"]), [])
            if not rows:
                out[e["id"]] = "planned"
            elif all(r.get("method") == NOT_EVALUATED for r in rows):
                out[e["id"]] = "not evaluated"
            elif any(flags.get(str(r.get("id"))) for r in rows):
                out[e["id"]] = "flagged"
            else:
                out[e["id"]] = "done"
    return out


def missing(root: Path, dom: str, reg: dict | None = None) -> list[str]:
    """The ids of the domain's planned evaluations that no row answers yet (with a result, or `not evaluated` with a
    reason and a finding)."""
    reg = reg or load_register(root)
    cov = load_coverage(root, dom)
    got = set()
    for row in _rows(cov):
        if has_result(row) or not_evaluated_ok(row):
            got |= {str(a) for a in _answers(row)}
    return [str(e["id"]) for e in of_domain(reg, dom) if str(e["id"]) not in got]


def audit_format_problems(root: Path, dom: str, reg: dict) -> list[str]:
    p = Path(root) / "analysis" / dom / "audit.yaml"
    w = f"analysis/{dom}/audit.yaml"
    try:
        a = _yaml(p)
    except EvalError as e:
        return [str(e)]
    if not isinstance(a, dict):
        return [f"{w}: a mapping of {sorted(AUDIT_KEYS)}"]
    bad = []
    if set(a) - AUDIT_OPTIONAL != AUDIT_KEYS:
        bad.append(f"{w}: keys are exactly {sorted(AUDIT_KEYS)} (and optionally {sorted(AUDIT_OPTIONAL)}), not {sorted(a)}")
    want = (reg["domains"].get(dom) or {}).get("directive")
    if a.get("directive") != want:
        bad.append(f"{w}.directive: {a.get('directive')!r}, but {dom} is {want}")
    dt = a.get("date")
    if not isinstance(dt, datetime.date) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(dt or "")):
        bad.append(f"{w}.date: YYYY-MM-DD, not {dt!r}")
    if not str(a.get("auditor") or "").strip():
        bad.append(f"{w}.auditor: missing")
    evs = a.get("evaluations")
    own = {str(e["id"]) for e in of_domain(reg, dom)}
    if not isinstance(evs, dict) or not evs:
        bad.append(f"{w}.evaluations: a mapping of evaluation id to {{checked, result}}")
        return bad
    for eid, rec in evs.items():
        x = f"{w}.evaluations.{eid}"
        if str(eid) not in own:
            bad.append(f"{x}: not an evaluation of {dom}")
        if not isinstance(rec, dict) or set(rec) != {"checked", "result"}:
            bad.append(f"{x}: a mapping of exactly `checked` and `result`")
            continue
        if not str(rec.get("checked") or "").strip():
            bad.append(f"{x}.checked: what was recomputed or read, not empty")
        if rec.get("result") not in AUDIT_RESULTS:
            bad.append(f"{x}.result: {rec.get('result')!r} is one of {AUDIT_RESULTS}")
    return bad


def domain_problems(root: Path, dom: str, reg: dict | None = None) -> list[str]:
    """The domain part of --check: answers, missing evaluations, rows that answer none, methods, the hand-over's
    consumes, and the audit.yaml format when the file exists."""
    root = Path(root)
    try:
        reg = reg or load_register(root)
        cov = load_coverage(root, dom)
    except EvalError as e:
        return [str(e)]
    if dom not in reg["domains"]:
        return [f"{dom}: not a domain of {REGISTER}"]
    bad: list[str] = []
    by_id = evals_by_id(reg)
    own = {str(e["id"]): e for e in of_domain(reg, dom)}
    w = f"analysis/{dom}/coverage.yaml"
    rows = _rows(cov)
    for row in rows:
        rw = f"{w} rows.{row.get('id')}"
        a = row.get("answers")
        if a is None or a == []:
            bad.append(f"{rw}: answers no evaluation (give `answers: [{reg['domains'][dom]['prefix']}-NN]`)")
            continue
        if not isinstance(a, list):
            bad.append(f"{rw}.answers: a list of evaluation ids")
            continue
        if len(a) > MAX_ANSWERS:
            bad.append(f"{rw}.answers: {len(a)} evaluations; one row answers at most {MAX_ANSWERS}, so give each its own row")
        for x in a:
            if str(x) not in by_id:
                bad.append(f"{rw}.answers: {x!r} is not an evaluation of {REGISTER}")
            elif str(x) not in own:
                bad.append(f"{rw}.answers: {x} belongs to {by_id[str(x)].get('domain')}, not {dom}")
    mc = (cov or {}).get("method_changes") or {}
    if not isinstance(mc, dict):
        bad.append(f"{w}.method_changes: a mapping of evaluation id to the reason")
        mc = {}
    for k, v in mc.items():
        if str(k) not in own:
            bad.append(f"{w}.method_changes: {k!r} is not an evaluation of {dom}")
        if not isinstance(v, str) or not v.strip():
            bad.append(f"{w}.method_changes.{k}: the reason is missing")

    gone = missing(root, dom, reg)
    if gone:
        bad.append(f"{dom}: {len(gone)} planned evaluation(s) not answered by a row with a result (or a `not evaluated` "
                   f"row with a reason and a finding): {', '.join(gone)}")
    for eid, e in own.items():
        done = [r for r in rows if eid in map(str, _answers(r)) and has_result(r)]
        if not done:
            continue
        if not any(r.get("method") in MEETS.get(e.get("method"), set()) for r in done):
            got = sorted({str(r.get("method")) for r in done})
            if not (isinstance(mc.get(eid), str) and mc[eid].strip()):
                bad.append(f"{eid}: planned at least {e.get('method')}, answered only by {', '.join(got)} row(s); give the "
                           f"reason under `method_changes: {{{eid}: ...}}` in {w}")

    want = reg["domains"][dom].get("consumes")
    hp = root / HANDOVERS / f"{dom}.yaml"
    if want != "all" and hp.is_file():
        try:
            doc = _yaml(hp) or {}
        except EvalError as e:
            bad.append(str(e))
            doc = {}
        got = {str(c).split(".", 1)[0] for c in doc.get("consumes") or []}
        if got != set(want or []):
            bad.append(f"{HANDOVERS}/{dom}.yaml consumes {sorted(got) or 'nothing'}, but {REGISTER} says "
                       f"{sorted(want or []) or 'nothing'}")
    if (root / "analysis" / dom / "audit.yaml").is_file():
        bad += audit_format_problems(root, dom, reg)
    return bad


# ------------------------------------------------------------------------------------------------------ audits, complete
def audits_problems(root: Path = ROOT, reg: dict | None = None) -> list[str]:
    """Every populated domain but `system` has a well-formed audit.yaml that records every evaluation owning a severity A
    finding or a mandatory-depth finding."""
    root = Path(root)
    reg = reg or load_register(root)
    sev_a = {str(f["id"]) for f in load_findings(root) if f.get("severity") == "A"}
    deep = mandatory_depth()
    bad = []
    for dom in AN.populated_domains(root / "analysis"):
        if dom in NO_AUDIT:
            continue
        p = root / "analysis" / dom / "audit.yaml"
        if not p.is_file():
            bad.append(f"analysis/{dom}/audit.yaml is missing (the independent audit, recorded per evaluation)")
            continue
        fmt = audit_format_problems(root, dom, reg)
        bad += fmt
        recorded = {str(k) for k in ((_yaml(p) or {}).get("evaluations") or {})} if not fmt else set()
        for e in of_domain(reg, dom):
            need = sorted({str(f) for f in e.get("findings") or []} & (sev_a | deep))
            if need and not fmt and str(e["id"]) not in recorded:
                bad.append(f"analysis/{dom}/audit.yaml: {e['id']} owns {', '.join(need)} (severity A or mandatory depth) "
                           f"and is not recorded")
    return bad


def complete_problems(root: Path = ROOT, reg: dict | None = None) -> list[str]:
    reg = reg or load_register(root)
    st = statuses(root, reg)
    left = [e for e in reg["evaluations"] if BRD.fullmatch(str(e.get("directive", ""))) and st.get(e["id"]) == "planned"]
    if not left:
        return []
    by: dict[str, list[str]] = {}
    for e in left:
        by.setdefault(e["directive"], []).append(e["id"])
    return [f"{d}: {len(ids)} evaluation(s) still planned: {', '.join(ids)}" for d, ids in sorted(by.items())]


# ------------------------------------------------------------------------------------------------------ generated text
def _cell(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def _findings_text(e: dict, deep: frozenset) -> str:
    return ", ".join(f"{f}{DAGGER if str(f) in deep else ''}" for f in e.get("findings") or []) or "-"


def _dagger_note(rows: list[dict], deep: frozenset) -> list[str]:
    if any(str(f) in deep for e in rows for f in e.get("findings") or []):
        return ["", f"{DAGGER} A finding `PLAN.md` names as mandatory depth: it is screened here, stays flagged and cannot "
                    "be closed in this step."]
    return []


def _list(xs, code: bool) -> str:
    if not xs:
        return "nothing"
    return ", ".join(f"`{x}`" if code else str(x) for x in xs)


def directive_block(reg: dict, did: str, deep: frozenset | None = None) -> str:
    """The lines between the markers of docs/directives/<did>.md: what the domain consumes, its requirements and the files
    it creates, then its evaluations. No status: a directive is frozen once approved."""
    deep = mandatory_depth() if deep is None else deep
    out = []
    for dom, d in reg["domains"].items():
        if isinstance(d, dict) and d.get("directive") == did:
            c = d.get("consumes")
            cons = "every domain's hand-over" if c == "all" else _list(c, True)
            out.append(f"Consumes: {cons}. Requirements: {_list(d.get('requirements'), False)}. "
                       f"Creates: {_list(d.get('creates'), True)}.")
    evs = [e for e in reg["evaluations"] if isinstance(e, dict) and e.get("directive") == did]
    if not evs:
        return "\n".join(out + ([""] if out else []) + [f"No evaluation of `{REGISTER}` belongs to {did}."])
    if out:
        out.append("")
    out += ["| Id | Evaluation | Screening method | Least method | Findings |", "|---|---|---|---|---|"]
    out += [f"| {e['id']} | {_cell(e.get('what', ''))} | {_cell(e.get('how', ''))} | {e.get('method')} | "
            f"{_findings_text(e, deep)} |" for e in evs]
    out += _dagger_note(evs, deep)
    return "\n".join(out)


def _split(text: str) -> tuple[str, str, str] | None:
    """(head up to and including the begin line, the block, the tail from the end marker), or None without markers."""
    m = re.search(rf"(?m)^{re.escape(BEGIN)}[^\n]*\n", text)
    if not m:
        return None
    e = text.find(END, m.end())
    if e < 0 or not (e == 0 or text[e - 1] == "\n"):
        return None
    return text[:m.end()], text[m.end():e], text[e:]


def _directive_ids(reg: dict) -> list[str]:
    ids = [d.get("directive") for d in reg["domains"].values() if isinstance(d, dict)]
    ids += [e.get("directive") for e in reg["evaluations"] if isinstance(e, dict)]
    return sorted({str(x) for x in ids if x})


def directive_files(root: Path, reg: dict, deep: frozenset | None = None) -> tuple[dict[Path, str], list[str]]:
    """({directive file: its text with the block regenerated}, problems): every directive of the register needs its file
    with both markers; any other directive file with the markers is regenerated too."""
    root = Path(root)
    deep = mandatory_depth() if deep is None else deep
    out, bad = {}, []
    ddir = root / DIRECTIVES
    files = {p.stem: p for p in sorted(ddir.glob("*.md"))} if ddir.is_dir() else {}
    for did in _directive_ids(reg):
        if did not in files:
            bad.append(f"{DIRECTIVES}/{did}.md does not exist, so its evaluations block cannot be generated")
    for did, p in files.items():
        text = p.read_text()
        parts = _split(text)
        if parts is None:
            if did in _directive_ids(reg):
                bad.append(f"{DIRECTIVES}/{did}.md has no `{BEGIN} ...` and `{END}` lines (each on its own line)")
            continue
        head, _, tail = parts
        out[p] = head + directive_block(reg, did, deep) + "\n" + tail
    return out, bad


def _goal_order(root: Path, reg: dict) -> list[str]:
    """The domains in the goal's directive order (its `## Directives` list), else in the register's order."""
    p = Path(root) / GOAL
    dom_of = {d.get("directive"): dom for dom, d in reg["domains"].items() if isinstance(d, dict)}
    order = []
    if p.is_file():
        m = re.search(r"(?ms)^## Directives\n(.*?)(?=^## |\Z)", p.read_text())
        for did in re.findall(r"(?m)^\d+\.\s+(brd-\d{2})\b", m.group(1) if m else ""):
            if did in dom_of and dom_of[did] not in order:
                order.append(dom_of[did])
    return order + [d for d in reg["domains"] if d not in order]


def _anchor(dom: str) -> str:
    return dom.replace("_", "-")


def _severity(findings: list[dict]) -> dict[str, str]:
    return {str(f.get("id")): str(f.get("severity") or "?") for f in findings}


def _findings_sev_text(e: dict, deep: frozenset, sev: dict[str, str]) -> str:
    return ", ".join(f"{f}{DAGGER if str(f) in deep else ''} (severity {sev.get(str(f), '?')})"
                     for f in e.get("findings") or []) or "-"


def _summary(root: Path, dom: str, d: dict) -> str:
    """The domain header's `summary`, else the first paragraph of analysis/<dom>/README.md that is not a heading."""
    if str(d.get("summary") or "").strip():
        return " ".join(str(d["summary"]).split())
    p = Path(root) / "analysis" / dom / "README.md"
    if p.is_file():
        for para in re.split(r"\n\s*\n", p.read_text()):
            para = para.strip()
            if para and not para.startswith("#"):
                return " ".join(para.split())
    return "No summary."


def _audit_results(root: Path, dom: str) -> tuple[dict | None, dict]:
    p = Path(root) / "analysis" / dom / "audit.yaml"
    if not p.is_file():
        return None, {}
    try:
        a = _yaml(p)
    except EvalError:
        return None, {}
    if not isinstance(a, dict) or not isinstance(a.get("evaluations"), dict):
        return None, {}
    return a, {str(k): v.get("result") for k, v in a["evaluations"].items() if isinstance(v, dict)}


def status_doc(root: Path = ROOT, reg: dict | None = None, deep: frozenset | None = None) -> str:
    root = Path(root)
    reg = reg or load_register(root)
    deep = mandatory_depth() if deep is None else deep
    st = statuses(root, reg)
    sev = _severity(load_findings(root))
    order = _goal_order(root, reg)
    lines = [
        "# Evaluations",
        "",
        f"Generated from `{REGISTER}`, each domain's `coverage.yaml` and `audit.yaml`, and `{FINDINGS}` by",
        "`tools/evaluations.py --write` (and by `tools/analyze.py` after a run); do not edit.",
        "",
        "## How to read this",
        "",
        "- One section per analysis domain, in the order of the goal's directives. A domain says what it covers, which directive",
        "  owns it, the requirements it answers, the hand-overs it reads and what it publishes, where its report is, and its audit.",
        "- Each evaluation has a permanent id, what is evaluated, how it is screened, the least method that counts (simulation,",
        "  calculation or datasheet), the open findings it has to answer with their severity (A damages the board or it will not",
        "  work without rework, B marginal or outside a datasheet limit, C robustness), and its status.",
        f"- {DAGGER} marks a finding `PLAN.md` names as mandatory depth: it is screened in breadth, stays flagged and cannot be",
        "  closed there.",
        "- The register is the only place an evaluation is planned; the status is worked out from the results: `planned` (no row",
        "  answers it yet), `done` (answered, no answering row flagged), `flagged` (an answering row is flagged: a margin under",
        "  10 % or 3 dB, out of range, no runnable model, or not evaluated beside other rows), `not evaluated` (answered only by",
        "  `not evaluated` rows, each with its reason and finding).",
        "- Audit: the independent audit records `pass`, `fixed` or `finding` per evaluation; a domain without `audit.yaml` is not",
        "  audited yet.",
        "",
        "## Contents",
        "",
        "- [Summary](#summary)",
    ]
    lines += [f"- [{dom}](#{_anchor(dom)}-{reg['domains'][dom].get('directive')}) ({reg['domains'][dom].get('directive')}, "
              f"{len(of_domain(reg, dom))} evaluations)" for dom in order]
    lines += [
        "",
        "## Summary",
        "",
        "| Domain | Directive | Evaluations | Planned | Done | Flagged | Not evaluated |",
        "|---|---|---|---|---|---|---|",
    ]
    tot = {s: 0 for s in STATUSES}
    for dom in order:
        evs = of_domain(reg, dom)
        n = {s: sum(st[e["id"]] == s for e in evs) for s in STATUSES}
        for s in STATUSES:
            tot[s] += n[s]
        lines.append(f"| `{dom}` | {reg['domains'][dom].get('directive')} | {len(evs)} | " +
                     " | ".join(str(n[s]) for s in STATUSES) + " |")
    lines.append(f"| All | | {sum(tot.values())} | " + " | ".join(str(tot[s]) for s in STATUSES) + " |")
    for dom in order:
        d = reg["domains"][dom]
        evs = of_domain(reg, dom)
        c = d.get("consumes")
        cons = "every domain's hand-over" if c == "all" else _list(c, True)
        audit, res = _audit_results(root, dom)
        hand = (root / HANDOVERS / f"{dom}.yaml").is_file()
        pub = [f"hand-over `{HANDOVERS}/{dom}.yaml`"] if hand else []
        pub += [f"`{x}`" for x in d.get("creates") or []]
        lines += ["", f"## {dom} ({d.get('directive')})", "", _summary(root, dom, d), "",
                  f"- Directive: {d.get('directive')}. Requirements: {_list(d.get('requirements'), False)}.",
                  f"- Reads: {cons}. Publishes: {', '.join(pub) if pub else 'nothing'}.",
                  f"- Report: `reports/cards/{dom}/{dom}_cards.pdf` (built, not committed).",
                  "- Audit: " + (f"{audit.get('directive')}, {audit.get('date')}, {audit.get('auditor')}."
                                 if audit else "not audited yet.")]
        if not evs:
            lines += ["", "No evaluations."]
            continue
        head = ["Id", "Evaluation", "How", "Method", "Findings", "Status"] + (["Audit"] if audit else [])
        lines += ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for e in evs:
            row = [e["id"], _cell(e.get("what", "")), _cell(e.get("how", "")), str(e.get("method")),
                   _cell(_findings_sev_text(e, deep, sev)), st[e["id"]]]
            if audit:
                row.append(str(res.get(str(e["id"]), "not recorded")))
            lines.append("| " + " | ".join(row) + " |")
    if any(str(f) in deep for e in reg["evaluations"] for f in e.get("findings") or []):
        lines += ["", f"{DAGGER} A finding `PLAN.md` names as mandatory depth: it is screened in breadth, stays flagged and "
                      "cannot be closed there."]
    return "\n".join(lines) + "\n"


def write_status(root: Path = ROOT) -> Path:
    p = Path(root) / STATUS_DOC
    p.parent.mkdir(parents=True, exist_ok=True)
    text = status_doc(root)
    if not p.is_file() or p.read_text() != text:
        p.write_text(text)
    return p


def generated_problems(root: Path, reg: dict, deep: frozenset | None = None) -> list[str]:
    root = Path(root)
    deep = mandatory_depth() if deep is None else deep
    files, bad = directive_files(root, reg, deep)
    for p, text in files.items():
        if p.read_text() != text:
            bad.append(f"{p.relative_to(root)}: the evaluations block is out of date (run tools/evaluations.py --write)")
    sp = root / STATUS_DOC
    if not sp.is_file() or sp.read_text() != status_doc(root, reg, deep):
        bad.append(f"{STATUS_DOC} is missing or out of date (run tools/evaluations.py --write)")
    return bad


# ------------------------------------------------------------------------------------------------------ the check
def check(root: Path = ROOT, domains: list[str] | None = None, audits: bool = False, complete: bool = False,
          generated: bool = True) -> list[str]:
    """Every problem of --check (and of --audits / --complete when asked). `domains` None: every populated domain."""
    root = Path(root)
    try:
        reg = load_register(root)
        findings = load_findings(root)
    except EvalError as e:
        return [str(e)]
    bad = register_problems(reg, {str(f["id"]) for f in findings} if findings else None)
    bad += findings_problems(reg, findings)
    doms = AN.populated_domains(root / "analysis") if domains is None else domains
    for dom in doms:
        bad += domain_problems(root, dom, reg)
    if generated:
        bad += generated_problems(root, reg)
    if audits:
        bad += audits_problems(root, reg)
    if complete:
        bad += complete_problems(root, reg)
    return bad


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("domains", nargs="*", help="with --check: the domains to check (default: every populated domain)")
    ap.add_argument("--check", action="store_true", help="exit 1 on a problem; writes nothing")
    ap.add_argument("--write", action="store_true", help="regenerate the directive blocks and docs/evaluations.md")
    ap.add_argument("--audits", action="store_true", help="every populated domain but system has a complete audit.yaml")
    ap.add_argument("--complete", action="store_true", help="no evaluation of a breadth directive is left planned")
    a = ap.parse_args(argv)
    unknown = [d for d in a.domains if d not in AN.DOMAINS]
    if unknown:
        print(f"[evaluations] unknown domain(s): {', '.join(unknown)}", file=sys.stderr)
        return 2
    try:
        reg = load_register(root)
    except EvalError as e:
        print(f"[evaluations] {e}", file=sys.stderr)
        return 1
    bad: list[str] = []
    if a.write:
        files, bad = directive_files(root, reg)
        for p, text in files.items():
            if p.read_text() != text:
                p.write_text(text)
                print(f"wrote {p.relative_to(root)}")
        p = write_status(root)
        print(f"wrote {p.relative_to(root)}")
    if a.check or a.audits or a.complete:
        if a.check:
            bad += check(root, a.domains or None, audits=a.audits, complete=a.complete, generated=not a.write)
        else:
            bad += audits_problems(root, reg) if a.audits else []
            bad += complete_problems(root, reg) if a.complete else []
    if not (a.write or a.check or a.audits or a.complete):
        st = statuses(root, reg)
        for dom in _goal_order(root, reg):
            ids = [e["id"] for e in of_domain(reg, dom)]
            counts = ", ".join(f"{s} {n}" for s in STATUSES if (n := sum(st[i] == s for i in ids)))
            print(f"{dom:<13} {reg['domains'][dom].get('directive')}  {len(ids)} evaluation(s): {counts}")
        return 0
    bad = list(dict.fromkeys(bad))
    for b in bad:
        print(f"error: {b}", file=sys.stderr)
    if bad:
        print(f"[evaluations] {len(bad)} problem(s)", file=sys.stderr)
        return 1
    print("[evaluations] check ok" if (a.check or a.audits or a.complete) else "[evaluations] written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
