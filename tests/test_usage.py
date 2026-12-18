"""Tests for tools/usage.py; fixtures are built in tmp_path, never ~/.claude or ~/.gemini."""
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import usage  # noqa: E402

REPO = Path("/x/y/repo")


def turn(ts, mid, req, model="m-a", i=1, cw=2, cr=3, o=4):
    return {"type": "assistant", "timestamp": ts, "requestId": req,
            "message": {"id": mid, "model": model, "usage": {
                "input_tokens": i, "cache_creation_input_tokens": cw,
                "cache_read_input_tokens": cr, "output_tokens": o}}}


def user(text):
    return {"type": "user", "message": {"content": text}}


def write(path, recs):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")


def dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def make_tree(tmp_path):
    p = tmp_path / usage.project_key(REPO)
    write(p / "s1.jsonl", [
        turn("2026-01-01T10:00:00Z", "a", "r1"),
        turn("2026-01-01T10:00:00Z", "a", "r1"),  # duplicate content block
        turn("2026-01-01T10:05:00Z", "b", "r2", model="m-b"),
        turn("2026-01-01T12:00:00Z", "c", "r3"),  # outside window
    ])
    write(p / "s1/subagents/agent-1.jsonl", [
        user("do brd-02 work, brd-02 again and brd-03 once"),
        turn("2026-01-05T10:00:00Z", "d", "r4", o=10)])
    write(p / "s1/subagents/deep/agent-2.jsonl", [
        user("brd-03 only"), turn("2026-01-05T10:01:00Z", "e", "r5")])
    write(p / "s1/subagents/agent-3.jsonl", [
        user("brd-02 and brd-03"), turn("2026-01-05T10:02:00Z", "f", "r6")])
    return tmp_path


def test_dedupe_and_fields():
    recs = [turn("2026-01-01T10:00:00Z", "a", "r1"), turn("2026-01-01T10:00:00Z", "a", "r1")]
    t = usage.assistant_turns(recs)
    assert len(t) == 1 and (t[0]["input"], t[0]["cache_write"], t[0]["cache_read"], t[0]["output"]) == (1, 2, 3, 4)


def test_attribution_rule():
    assert usage.attribute_subagent("brd-02 brd-02 brd-03", "brd-02") == "brd-02"
    assert usage.attribute_subagent("brd-02 brd-03", "brd-02") is None
    assert usage.attribute_subagent("nothing here", "brd-02") is None


def test_collect_and_summarise(tmp_path):
    root = make_tree(tmp_path)
    raw = usage.collect(root, REPO, "brd-02", dt("2026-01-01T09:00:00Z"), dt("2026-01-01T11:00:00Z"))
    s = usage.summarise(raw)
    assert s["transcripts"] == 4
    assert s["total"]["calls"] == 3  # 2 main in window + 1 subagent
    assert s["total"]["output"] == 4 + 4 + 10
    assert set(s["models"]) == {"m-a", "m-b"}
    assert s["unattributed_subagents"]["brd-03"]["calls"] == 1
    assert s["unattributed_subagents"]["(none or tie)"]["calls"] == 1


def test_time_stats():
    turns = usage.assistant_turns([
        turn("2026-01-01T10:00:00Z", "a", "1"), turn("2026-01-01T10:05:00Z", "b", "2"),
        turn("2026-01-01T12:00:00Z", "c", "3")])
    st = usage.time_stats(turns)
    assert st["wall_clock_h"] == 2.0
    assert st["active_h"] == round(300 / 3600, 3)


def test_no_transcripts_message(tmp_path):
    s = usage.summarise(usage.collect(tmp_path, REPO, "brd-02", None, None))
    msg = usage.render(s)
    assert "another machine" in msg and "\n" not in msg


def test_none_attributed_message(tmp_path):
    root = make_tree(tmp_path)
    s = usage.summarise(usage.collect(root, REPO, "zzz-99", None, None))
    assert "no transcript turns attributed" in usage.render(s)


def test_record_command_and_cli(tmp_path, monkeypatch, capsys):
    root = make_tree(tmp_path)
    calls = []
    monkeypatch.setattr(usage.subprocess, "run", lambda cmd, **k: calls.append(cmd))
    rc = usage.main(["brd-02", "--projects-dir", str(root), "--repo", str(REPO),
                     "--since", "2026-01-01T09:00:00Z", "--until", "2026-01-01T11:00:00Z",
                     "--record", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["total"]["calls"] == 3
    assert calls[0][:4] == ["friday", "result", "write", "brd-02"]
    assert "tokens_output=18" in calls[0] and any(c.startswith("active_h=") for c in calls[0])


# ---- antigravity ----

def varint(n):
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def vfield(f, n):
    return varint(f << 3) + varint(n)


def lfield(f, data):
    return varint(f << 3 | 2) + varint(len(data)) + data


def blob(model, inp, out, cached, think, secs, nanos):
    usage_msg = vfield(2, inp) + vfield(3, out) + vfield(5, cached) + vfield(9, think)
    msg = lfield(4, usage_msg) + lfield(11, vfield(1, secs) + vfield(2, nanos)) + lfield(21, model.encode())
    return lfield(1, msg) + varint(7 << 3 | 5) + b"\0\0\0\0"  # trailing fixed32 exercises wire type 5


def test_antigravity(tmp_path):
    (tmp_path / "conversations").mkdir()
    db = tmp_path / "conversations" / "abc123-extra.db"
    con = sqlite3.connect(db)
    con.execute("create table gen_metadata(idx integer, data blob)")
    con.executemany("insert into gen_metadata values (?,?)", [
        (0, blob("gem", 100, 20, 300, 5, 2, 500_000_000)),
        (1, blob("gem", 50, 10, 0, 1, 1, 0)),
        (2, blob("other", 1, 1, 1, 1, 0, 0))])
    con.commit()
    con.close()
    a = usage.antigravity_usage("abc123", tmp_path)
    g = a["models"]["gem"]
    assert (g["input"], g["output"], g["cached"], g["thinking"], g["calls"]) == (150, 30, 300, 6, 2)
    assert abs(g["seconds"] - 3.5) < 1e-9
    assert "best effort, unlabelled fields" in usage.render_antigravity(a)
    assert usage.antigravity_usage("nope", tmp_path)["databases"] == []


def test_pb_malformed_is_quiet():
    assert usage.parse_pb(b"\x0a\xff") == [] or isinstance(usage.parse_pb(b"\x0a\xff"), list)
