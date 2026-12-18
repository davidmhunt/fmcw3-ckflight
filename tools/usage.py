#!/usr/bin/env python3
"""Tokens and wall clock for one directive, from Claude Code session transcripts.

Reliable: token counts per (message.id, requestId) from `usage` blocks, counted once per file;
per-model totals; subagent attribution when the first user message names the directive id
clearly (most mentions wins).
Not reliable: main-session attribution is by time window (first to last commit carrying the
`Directive: <id>` trailer, or --since/--until), so work outside the commits, or two directives
interleaved, is misplaced. Sessions run on another machine are invisible here. Active time is
the sum of gaps under 10 minutes between attributed turns, an estimate of attention, not billing.
Antigravity (`--antigravity`) is best effort, unlabelled fields: the protobuf has no schema, so
field meanings are inferred and may be wrong.

Usage: tools/usage.py <id> [--record] [--json] [--projects-dir DIR] [--since ISO] [--until ISO]
       [--antigravity CONV_ID [--antigravity-dir DIR]]
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ID_RE = re.compile(r"\b[a-z]+-\d{2}\b")
GAP_S = 600
FIELDS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


# ---- parsing -------------------------------------------------------------------------------

def parse_ts(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def project_key(repo: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(repo))


def read_jsonl(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def assistant_turns(records: list[dict]) -> list[dict]:
    """Unique assistant turns: {ts, model, input, cache_write, cache_read, output}."""
    seen: set[tuple] = set()
    turns = []
    for r in records:
        if r.get("type") != "assistant":
            continue
        m = r.get("message") or {}
        u = m.get("usage")
        if not isinstance(u, dict) or "timestamp" not in r:
            continue
        key = (m.get("id"), r.get("requestId"))
        if key in seen and key != (None, None):
            continue
        seen.add(key)
        turns.append({
            "ts": parse_ts(r["timestamp"]),
            "model": m.get("model") or "unknown",
            "input": int(u.get("input_tokens") or 0),
            "cache_write": int(u.get("cache_creation_input_tokens") or 0),
            "cache_read": int(u.get("cache_read_input_tokens") or 0),
            "output": int(u.get("output_tokens") or 0),
        })
    return turns


def first_user_text(records: list[dict]) -> str:
    for r in records:
        if r.get("type") != "user":
            continue
        c = (r.get("message") or {}).get("content")
        if isinstance(c, str):
            return c
        if isinstance(c, list):
            return " ".join(b.get("text", "") for b in c if isinstance(b, dict))
        return ""
    return ""


def attribute_subagent(text: str, directive: str) -> str | None:
    """Return the directive id named most often in `text`, or None on a tie or no id."""
    counts = Counter(ID_RE.findall(text))
    if not counts:
        return None
    top = counts.most_common(2)
    if len(top) > 1 and top[0][1] == top[1][1]:
        return None
    return top[0][0]


# ---- aggregation ---------------------------------------------------------------------------

def aggregate(turns: list[dict]) -> dict:
    models: dict[str, dict[str, int]] = {}
    for t in turns:
        row = models.setdefault(t["model"], dict(input=0, cache_write=0, cache_read=0, output=0, calls=0))
        for k in ("input", "cache_write", "cache_read", "output"):
            row[k] += t[k]
        row["calls"] += 1
    total = dict(input=0, cache_write=0, cache_read=0, output=0, calls=0)
    for row in models.values():
        for k in total:
            total[k] += row[k]
    return {"models": models, "total": total}


def time_stats(turns: list[dict]) -> dict:
    ts = sorted(t["ts"] for t in turns)
    if not ts:
        return {"wall_clock_h": 0.0, "active_h": 0.0, "first": None, "last": None}
    active = sum((b - a).total_seconds() for a, b in zip(ts, ts[1:]) if (b - a).total_seconds() < GAP_S)
    return {
        "wall_clock_h": round((ts[-1] - ts[0]).total_seconds() / 3600, 3),
        "active_h": round(active / 3600, 3),
        "first": ts[0].isoformat(),
        "last": ts[-1].isoformat(),
    }


def in_window(turns: list[dict], since: datetime | None, until: datetime | None) -> list[dict]:
    return [t for t in turns if (since is None or t["ts"] >= since) and (until is None or t["ts"] <= until)]


def git_window(directive: str, repo: Path = REPO) -> tuple[datetime | None, datetime | None]:
    p = subprocess.run(
        ["git", "-C", str(repo), "log", "--all", "--format=%aI", f"--grep=^Directive: {directive}$"],
        capture_output=True, text=True,
    )
    dates = [parse_ts(x) for x in p.stdout.split() if x]
    if not dates:
        return None, None
    return min(dates), max(dates)


def collect(projects_dir: Path, repo: Path, directive: str,
            since: datetime | None, until: datetime | None) -> dict:
    pdir = projects_dir / project_key(repo)
    result = {"directive": directive, "project_dir": str(pdir), "transcripts": 0,
              "window": [since.isoformat() if since else None, until.isoformat() if until else None],
              "buckets": {}, "unattributed_subagents": {}}
    if not pdir.is_dir():
        return result
    main_turns: list[dict] = []
    sub_turns: list[dict] = []
    other: list[dict] = []
    for f in sorted(pdir.glob("*.jsonl")):
        result["transcripts"] += 1
        main_turns += assistant_turns(read_jsonl(f))
    for f in sorted(pdir.glob("*/subagents/**/agent-*.jsonl")):
        result["transcripts"] += 1
        recs = read_jsonl(f)
        turns = assistant_turns(recs)
        owner = attribute_subagent(first_user_text(recs), directive)
        if owner == directive:
            sub_turns += turns
        else:
            other += turns
            label = owner or "(none or tie)"
            b = result["unattributed_subagents"].setdefault(label, [])
            b += turns
    main_in = in_window(main_turns, since, until) if (since or until) else []
    result["buckets"]["subagent: first user message names the id most often"] = sub_turns
    result["buckets"]["main session: turn inside the directive's commit window"] = main_in
    return result


def summarise(raw: dict) -> dict:
    attributed: list[dict] = []
    buckets = {}
    for name, turns in raw["buckets"].items():
        buckets[name] = aggregate(turns)
        attributed += turns
    agg = aggregate(attributed)
    out = {
        "directive": raw["directive"], "transcripts": raw["transcripts"], "window": raw["window"],
        "buckets": {k: v["total"] for k, v in buckets.items()},
        "models": agg["models"], "total": agg["total"],
        "unattributed_subagents": {k: aggregate(v)["total"] for k, v in raw["unattributed_subagents"].items()},
    }
    out.update(time_stats(attributed))
    return out


def render(s: dict) -> str:
    if s["transcripts"] == 0:
        return (f"{s['directive']}: no Claude Code transcripts for this project on this machine "
                "(sessions run on another machine are not visible here).")
    if s["total"]["calls"] == 0:
        return (f"{s['directive']}: no transcript turns attributed on this machine "
                f"({s['transcripts']} transcripts seen; sessions run on another machine are not visible here).")
    lines = [f"{s['directive']}: tokens and time from Claude Code transcripts"]
    lines.append(f"{'model':<28}{'input':>12}{'cache write':>14}{'cache read':>14}{'output':>12}{'calls':>8}")
    for m, r in sorted(s["models"].items()):
        lines.append(f"{m:<28}{r['input']:>12}{r['cache_write']:>14}{r['cache_read']:>14}{r['output']:>12}{r['calls']:>8}")
    t = s["total"]
    lines.append(f"{'TOTAL':<28}{t['input']:>12}{t['cache_write']:>14}{t['cache_read']:>14}{t['output']:>12}{t['calls']:>8}")
    lines.append(f"wall clock {s['wall_clock_h']} h ({s['first']} to {s['last']}); active {s['active_h']} h (gaps < 10 min)")
    lines.append("attribution rules:")
    for k, v in s["buckets"].items():
        lines.append(f"  {k}: {v['calls']} calls")
    if s["unattributed_subagents"]:
        lines.append("unattributed subagents (not counted above):")
        for k, v in s["unattributed_subagents"].items():
            lines.append(f"  {k}: input {v['input']} write {v['cache_write']} read {v['cache_read']} "
                         f"output {v['output']} calls {v['calls']}")
    return "\n".join(lines)


def record_command(directive: str, s: dict) -> list[str]:
    t = s["total"]
    return ["friday", "result", "write", directive,
            "--metric", f"tokens_input={t['input']}",
            "--metric", f"tokens_cache_read={t['cache_read']}",
            "--metric", f"tokens_cache_write={t['cache_write']}",
            "--metric", f"tokens_output={t['output']}",
            "--metric", f"wall_clock_h={s['wall_clock_h']}",
            "--metric", f"active_h={s['active_h']}"]


# ---- antigravity (best effort) -------------------------------------------------------------

def read_varint(b: bytes, i: int) -> tuple[int, int]:
    n = shift = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 0x7F) << shift
        if not c & 0x80:
            return n, i
        shift += 7


def parse_pb(b: bytes) -> list[tuple[int, int, object]]:
    """Minimal protobuf reader: [(field, wire_type, value)]; stops quietly on malformed input."""
    out = []
    i = 0
    try:
        while i < len(b):
            key, i = read_varint(b, i)
            f, w = key >> 3, key & 7
            if w == 0:
                v, i = read_varint(b, i)
            elif w == 1:
                v, i = b[i:i + 8], i + 8
            elif w == 2:
                n, i = read_varint(b, i)
                v, i = b[i:i + n], i + n
            elif w == 5:
                v, i = b[i:i + 4], i + 4
            else:
                break
            out.append((f, w, v))
    except IndexError:
        pass
    return out


def _first(fields, num, wire=None):
    for f, w, v in fields:
        if f == num and (wire is None or w == wire):
            return v
    return None


def parse_gen_metadata(blob: bytes) -> dict | None:
    msg = _first(parse_pb(blob), 1, 2)
    if msg is None:
        return None
    mf = parse_pb(msg)
    usage = _first(mf, 4, 2)
    uf = {f: v for f, w, v in parse_pb(usage) if w == 0} if usage is not None else {}
    label = _first(mf, 21, 2)
    dur = _first(mf, 11, 2)
    secs = 0.0
    if dur is not None:
        df = {f: v for f, w, v in parse_pb(dur) if w == 0}
        secs = df.get(1, 0) + df.get(2, 0) / 1e9
    return {
        "model": label.decode("utf-8", "replace") if label else "unknown",
        "input": uf.get(2, 0), "output": uf.get(3, 0), "cached": uf.get(5, 0),
        "thinking": uf.get(9, 0), "seconds": secs,
    }


def antigravity_usage(conv_id: str, adir: Path) -> dict:
    rows: dict[str, dict] = {}
    dbs = sorted((adir / "conversations").glob(f"{conv_id}*.db"))
    for db in dbs:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            for _idx, blob in con.execute("select idx, data from gen_metadata order by idx"):
                p = parse_gen_metadata(bytes(blob))
                if not p:
                    continue
                r = rows.setdefault(p["model"], dict(input=0, output=0, cached=0, thinking=0, seconds=0.0, calls=0))
                for k in ("input", "output", "cached", "thinking", "seconds"):
                    r[k] += p[k]
                r["calls"] += 1
        finally:
            con.close()
    return {"label": "best effort, unlabelled fields", "conversation": conv_id,
            "databases": [str(d) for d in dbs], "models": rows}


def render_antigravity(a: dict) -> str:
    if not a["databases"]:
        return f"antigravity {a['conversation']}: no conversation database found (best effort, unlabelled fields)."
    lines = [f"antigravity {a['conversation']} ({a['label']}):",
             f"{'model':<28}{'input':>12}{'cached':>12}{'output':>12}{'thinking':>12}{'seconds':>10}{'calls':>7}"]
    for m, r in sorted(a["models"].items()):
        lines.append(f"{m:<28}{r['input']:>12}{r['cached']:>12}{r['output']:>12}{r['thinking']:>12}"
                     f"{r['seconds']:>10.1f}{r['calls']:>7}")
    return "\n".join(lines)


# ---- CLI -----------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("id")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--projects-dir", default=str(Path.home() / ".claude" / "projects"))
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--repo", default=str(REPO), help=argparse.SUPPRESS)
    ap.add_argument("--antigravity", metavar="CONV_ID")
    ap.add_argument("--antigravity-dir", default=str(Path.home() / ".gemini" / "antigravity-cli"))
    a = ap.parse_args(argv)

    repo = Path(a.repo)
    since = parse_ts(a.since) if a.since else None
    until = parse_ts(a.until) if a.until else None
    if since is None and until is None:
        since, until = git_window(a.id, repo)
    raw = collect(Path(a.projects_dir), repo, a.id, since, until)
    s = summarise(raw)
    ag = antigravity_usage(a.antigravity, Path(a.antigravity_dir)) if a.antigravity else None

    if a.json:
        out = dict(s)
        if ag:
            out["antigravity"] = ag
        print(json.dumps(out, indent=2, default=str))
    else:
        print(render(s))
        if ag:
            print(render_antigravity(ag))
    if a.record and s["total"]["calls"]:
        subprocess.run(record_command(a.id, s), check=False)
    elif a.record:
        print("nothing attributed: --record skipped", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
