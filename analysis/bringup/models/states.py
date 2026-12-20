"""Step 3: every powered state an option (or, later, a stage) creates is matched to a state `sequencing` judged (pure, no disk).

`sequencing.yaml safe_powered_states` holds 33 states, each a set of powered rails with a verdict `safe`, `unsafe` or `not screened`.
A created state is matched by the identical set of powered rails, and its verdict covers entering it, sitting in it and leaving it by a 12 V removal
(the `judged_from` phases of the hand-over: the worst of the three, `n/a` being no condition); a state with no identical set, or with a part left unpowered inside a
powered rail (a break that cuts the FPGA pins off a rail whose regulator runs), is `not judged`. Only `safe` is safe: `not screened`,
`unsafe` and `not judged` each need a finding and are never assumed safe.

The rule of PLAN.md section 5 for the FPGA rail breaks (closed together with the power off, never one at a time) is checked by
`close_together_violations`: a state that leaves some FPGA rail breaks open and others closed is a violation.
"""
from __future__ import annotations

from typing import Any

SAFE, UNSAFE, NOT_SCREENED, NOT_JUDGED = "safe", "unsafe", "not screened", "not judged"
VERDICTS = (SAFE, UNSAFE, NOT_SCREENED, NOT_JUDGED)


PHASES = ("enter", "sit", "leave")     # entering the state (regulator start), sitting in it (settled), leaving it (12 V removal)
_ORDER = {"safe": 0, "n/a": 0, "not screened": 1, "unsafe": 2}
PHASE_WORD = {"enter": "entering it", "sit": "sitting in it", "leave": "leaving it (12 V removal)"}


def combine(phases: dict[str, str]) -> str:
    """The verdict of a state over its three phases: unsafe if any is, else not screened if any is, else safe (`n/a` is no condition)."""
    worst = max(phases.values(), key=lambda v: _ORDER.get(v, 1))
    return worst if worst in (SAFE, UNSAFE, NOT_SCREENED) else (SAFE if worst == "n/a" else NOT_SCREENED)


def phase_detail(state: dict[str, Any], row_findings: dict[str, str] | None = None) -> dict[str, Any]:
    """Verdict per phase and, for entering and leaving, the rows behind a verdict that is not safe, each with the finding sequencing names for it."""
    rf = row_findings or {}
    jf = state.get("judged_from", {})
    out: dict[str, Any] = {}
    for ph in PHASES:
        d = jf.get(ph, {"verdict": "n/a", "rows": []})
        if ph == "sit":
            d = {"verdict": state["verdict"], "rows": d.get("rows", [])}     # `verdict` of a state is its settled (sitting) condition
        rows = [{"row": r["row"], "verdict": r["verdict"], "finding": rf.get(r["row"], "")} for r in d.get("rows", []) if r["verdict"] in (UNSAFE, NOT_SCREENED)]
        out[ph] = {"verdict": d["verdict"], "rows": rows}
    return out


def match_state(rails_on: set[str], isolated: list[str], seq_states: dict[str, dict[str, Any]], row_findings: dict[str, str] | None = None) -> dict[str, Any]:
    """The `sequencing` state with the same rail set (and no part left unpowered inside a powered rail), else not judged, with the nearest one.

    The verdict of a matched state covers its three phases from `judged_from`: entering it, sitting in it (`verdict`, the settled state)
    and leaving it by a 12 V removal; a state is safe only if each of the three is safe (or has no such phase, `n/a`)."""
    exact = sorted(k for k, s in seq_states.items() if set(s["rails_on"]) == set(rails_on))
    near = min(seq_states, key=lambda k: (len(set(seq_states[k]["rails_on"]) ^ set(rails_on)), k))
    diff = sorted(set(seq_states[near]["rails_on"]) ^ set(rails_on))
    if exact and not isolated:
        s = seq_states[exact[0]]
        ph = phase_detail(s, row_findings)
        pv = {k: v["verdict"] for k, v in ph.items()}
        v = combine(pv)
        why = s["verdict_why"] if v == s["verdict"] and all(x in ("n/a", s["verdict"]) for x in pv.values()) else (
            "; ".join(f"{PHASE_WORD[k]} {x}" for k, x in pv.items() if x != "n/a") + f" (sitting in it: {s['verdict_why']})")
        return {"key": exact[0], "verdict": v, "why": why, "nearest": exact[0], "nearest_verdict": v, "diff": [], "phases": pv, "phase_rows": ph}
    why = ("a part of a powered rail is left unpowered by the break: sequencing judges rails, not the pins of one part" if exact
           else "no state of sequencing powers this set of rails")
    nv = combine({k: v["verdict"] for k, v in phase_detail(seq_states[near], row_findings).items()})
    return {"key": None, "verdict": NOT_JUDGED, "why": why, "nearest": near, "nearest_verdict": nv, "diff": diff, "phases": {}, "phase_rows": {}}


def judge_states(created: list[dict[str, Any]], seq_states: dict[str, dict[str, Any]], row_findings: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Each created state (`rails_on`, `isolated`) with the verdict of the state `sequencing` judged for it (entering, sitting, leaving)."""
    out = []
    for c in created:
        m = match_state(set(c["rails_on"]), list(c.get("isolated", [])), seq_states, row_findings)
        out.append({**c, **{f"seq_{k}": v for k, v in m.items()}})
    return out


def counts(judged: list[dict[str, Any]]) -> dict[str, int]:
    c = {v: 0 for v in VERDICTS}
    for s in judged:
        c[s["seq_verdict"]] += 1
    return c


def not_safe(judged: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The states that need a finding: everything `sequencing` did not judge safe."""
    return [s for s in judged if s["seq_verdict"] != SAFE]


def close_together_violations(option: dict[str, Any], fpga_rails: list[str]) -> list[str]:
    """A state of an option that has some FPGA rail breaks open and others closed (PLAN.md section 5: closed together, never one at a time)."""
    bad = []
    for s in option["states"]:
        if not option["n_breaks"]:
            continue
        open_ = {x.split(" ", 1)[1] for x in s["isolated"] if x.split(" ", 1)[0] and " " in x}
        if open_ and open_ != set(fpga_rails):
            bad.append(f"{s['id']}: breaks open for {sorted(open_)} but not for {sorted(set(fpga_rails) - open_)}")
    return bad


def judge_options(iso: dict[str, Any], seq: dict[str, Any], row_findings: dict[str, str] | None = None) -> dict[str, Any]:
    """`isolation.analyse` result with each option's states judged, the counts and the close-together check."""
    seq_states = seq["states"]
    for oid, o in iso["options"].items():
        o["states"] = judge_states(o["states"], seq_states, row_findings)
        o["counts"] = counts(o["states"])
        o["n_not_safe"] = len(not_safe(o["states"]))
        o["close_together_violations"] = close_together_violations(o, iso["fpga_rails"]) if oid == "a" else []
    iso["n_sequencing_states"] = len(seq_states)
    return iso
