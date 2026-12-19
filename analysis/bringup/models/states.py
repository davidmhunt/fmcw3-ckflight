"""Step 3: every powered state an option (or, later, a stage) creates is matched to a state `sequencing` judged (pure, no disk).

`sequencing.yaml safe_powered_states` holds 33 states, each a set of powered rails with a verdict `safe`, `unsafe` or `not screened`.
A created state is matched by the identical set of powered rails; a state with no identical set, or with a part left unpowered inside a
powered rail (a break that cuts the FPGA pins off a rail whose regulator runs), is `not judged`. Only `safe` is safe: `not screened`,
`unsafe` and `not judged` each need a finding and are never assumed safe.

The rule of PLAN.md section 5 for the FPGA rail breaks (closed together with the power off, never one at a time) is checked by
`close_together_violations`: a state that leaves some FPGA rail breaks open and others closed is a violation.
"""
from __future__ import annotations

from typing import Any

SAFE, UNSAFE, NOT_SCREENED, NOT_JUDGED = "safe", "unsafe", "not screened", "not judged"
VERDICTS = (SAFE, UNSAFE, NOT_SCREENED, NOT_JUDGED)


def match_state(rails_on: set[str], isolated: list[str], seq_states: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The `sequencing` state with the same rail set (and no part left unpowered inside a powered rail), else not judged, with the nearest one."""
    exact = sorted(k for k, s in seq_states.items() if set(s["rails_on"]) == set(rails_on))
    near = min(seq_states, key=lambda k: (len(set(seq_states[k]["rails_on"]) ^ set(rails_on)), k))
    diff = sorted(set(seq_states[near]["rails_on"]) ^ set(rails_on))
    if exact and not isolated:
        s = seq_states[exact[0]]
        return {"key": exact[0], "verdict": s["verdict"], "why": s["verdict_why"], "nearest": exact[0], "nearest_verdict": s["verdict"], "diff": []}
    why = ("a part of a powered rail is left unpowered by the break: sequencing judges rails, not the pins of one part" if exact
           else "no state of sequencing powers this set of rails")
    return {"key": None, "verdict": NOT_JUDGED, "why": why, "nearest": near, "nearest_verdict": seq_states[near]["verdict"], "diff": diff}


def judge_states(created: list[dict[str, Any]], seq_states: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Each created state (`rails_on`, `isolated`) with the verdict of the state `sequencing` judged for it."""
    out = []
    for c in created:
        m = match_state(set(c["rails_on"]), list(c.get("isolated", [])), seq_states)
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


def judge_options(iso: dict[str, Any], seq: dict[str, Any]) -> dict[str, Any]:
    """`isolation.analyse` result with each option's states judged, the counts and the close-together check."""
    seq_states = seq["states"]
    for oid, o in iso["options"].items():
        o["states"] = judge_states(o["states"], seq_states)
        o["counts"] = counts(o["states"])
        o["n_not_safe"] = len(not_safe(o["states"]))
        o["close_together_violations"] = close_together_violations(o, iso["fpga_rails"]) if oid == "a" else []
    iso["n_sequencing_states"] = len(seq_states)
    return iso
