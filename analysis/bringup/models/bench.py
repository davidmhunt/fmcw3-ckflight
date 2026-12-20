"""BRU-04: RF access and the bench measurements the open findings already ask for (pure, no disk).

RF access (PLAN.md section 5 and Rule 9: no test pad on an RF trace, RF access is by u.FL taps only). A bench reading point of the TX,
LO and receive chains is a single-ended RF net of `rf_nets.yaml` that
  (powered)    has a pin of a powered IC (an IC, reference class U, with a pin on a rail or supply net of BRU-01): the input and
               output of every VCO, amplifier, PA and LNA is read,
  (connector)  carries an SMA or u.FL connector footprint (the TX output, the two receive inputs),
  (balun)      is the last single-ended net before a balanced pair (a u.FL cannot tap a pair), or
  (finding)    is named by a bench measurement of an open finding.
The board gives access today when a connector footprint (SMA, u.FL) of the board file has a pad on the net.

Bench measurements: every open finding outside this domain whose `answered_by` or `options` text asks for a bench, bring-up or other
measurement (the sentences with a measurement word), with the instrument its words name and the nets it names (a rail by name, a net
or pin in its `sources`, a connector, or the RF nets of a part when an RF instrument is named). Access of a target:
a net of BRU-01 is reached when its probe pad is a passive, header or test pad within the screening distance of a ground pad; an RF
net when it has a connector footprint on it today.
"""
from __future__ import annotations

import re
from typing import Any

MEAS = re.compile(r"bring-?up|bench|measure|oscilloscope|\bscope\b|spectrum analy|network analy|\bVNA\b|\bLCR\b|\bmeter\b|multimeter|\bDMM\b", re.I)
INSTRUMENTS = [(r"oscilloscope|\bscope\b", "oscilloscope"), (r"spectrum analy", "spectrum analyser"), (r"network analy|\bVNA\b", "network analyser"),
               (r"\bLCR\b", "LCR meter"), (r"multimeter|\bDMM\b|\bmeter\b", "meter")]
RF_INSTRUMENTS = {"spectrum analyser", "network analyser"}
CONNECTOR = re.compile(r"SMA|UFL|U\.FL|MMCX|SMP", re.I)
CHAINS = ("TX", "LO", "RX1", "RX2")
REF = re.compile(r"\b([A-Z]{1,3}\d+)(?:\.(\w+))?\b")


def connectors(pads: list[dict[str, Any]]) -> dict[str, list[str]]:
    """net -> the connector references (SMA, u.FL footprints) with a signal pad on it in the board file."""
    out: dict[str, list[str]] = {}
    for p in pads:
        if CONNECTOR.search(p["footprint"]) and p["net"] and p["net"] != "GND":
            out.setdefault(p["net"], [])
            if p["ref"] not in out[p["net"]]:
                out[p["net"]].append(p["ref"])
    return out


def powered_ics(nl, powered_nets: set[str]) -> set[str]:
    return {ref for ref, pins in nl.byref.items() if re.match(r"U\d", ref) and any(n in powered_nets for n in pins.values())}


def asked(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The open findings outside the domain that ask for a measurement: id, severity, the measurement sentences, the instruments."""
    out = []
    for f in findings:
        if f.get("status") != "open" or f["id"].startswith("BU"):
            continue
        text = " ".join(str(f.get(k, "")) for k in ("answered_by", "options"))
        sents = [s.strip() for s in re.split(r"(?<=[.;])\s+", text) if MEAS.search(s)]
        if not sents:
            continue
        joined = " ".join(sents)
        ins = [name for rx, name in INSTRUMENTS if re.search(rx, joined, re.I)]
        out.append({"id": f["id"], "severity": f["severity"], "ask": sents, "instruments": ins or ["not named in the finding"],
                    "sources": [x["netlist"] for x in f.get("sources", []) if "netlist" in x], "what": f["what"]})
    return out


def rf_points(nl, rf_nets: dict[str, dict[str, Any]], conn: dict[str, list[str]], powered: set[str], named_by: dict[str, list[str]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(points, excluded) of the TX, LO and receive chains with the reasons each is a bench reading point and the access of today."""
    pts, excl = [], []
    chain_nets = {n: v for n, v in rf_nets.items() if v["chain"] in CHAINS or n in named_by}
    order = list(CHAINS) + sorted({v["chain"] for v in chain_nets.values()} - set(CHAINS))
    for n, v in sorted(chain_nets.items(), key=lambda kv: (order.index(kv[1]["chain"]), kv[1]["order"])):
        if v["kind"] != "single-ended":
            excl.append({"net": n, "chain": v["chain"], "order": v["order"], "reason": f"{v['kind']} pair: a single u.FL tap cannot read it; read at the single-ended net before the balun"})
            continue
        refs = {p.split(".")[0] for p in v["parts"]}
        why = []
        pw = sorted(r for r in refs if r in powered)
        if pw:
            why.append(f"(powered) pin of the powered IC {', '.join(pw)}")
        if n in conn:
            why.append(f"(connector) {', '.join(conn[n])} is a connector footprint on the net")
        nxt = [m for m, w in chain_nets.items() if w["chain"] == v["chain"] and w["order"] == v["order"] + 1]
        if nxt and chain_nets[nxt[0]]["kind"] != "single-ended":
            why.append(f"(balun) last single-ended net before the balanced pair {nxt[0]}")
        if named_by.get(n):
            why.append("(finding) named by the measurement of " + ", ".join(named_by[n]))
        if not why:
            continue
        pts.append({"net": n, "chain": v["chain"], "order": v["order"], "parts": v["parts"], "why": why, "connectors": conn.get(n, []), "access_today": bool(conn.get(n)),
                    "findings": named_by.get(n, [])})
    return pts, excl


def targets(ask: dict[str, Any], *, nl, rails: dict[str, str], rf_nets: dict[str, dict[str, Any]], access: dict[str, dict[str, Any]], conn: dict[str, list[str]], reach: float,
            tx_connector_nets: list[str]) -> list[dict[str, Any]]:
    """The nets a measurement names and whether the board gives access to each today."""
    text = " ".join(ask["ask"])
    found: dict[str, str] = {}
    for r, n in rails.items():
        if re.search(rf"(?<![A-Za-z0-9_/]){re.escape(r)}(?![A-Za-z0-9_])", text):
            found.setdefault(n, f"rail {r} named in the finding")
    for s in ask["sources"]:
        if s in nl.nets:
            found.setdefault(s, "net in the finding's sources")
        elif "." in s and s.split(".")[0] in nl.byref and s.split(".")[1] in nl.byref[s.split(".")[0]]:
            found.setdefault(nl.byref[s.split(".")[0]][s.split(".")[1]], f"pin {s} in the finding's sources")
    conn_refs = {r for refs in conn.values() for r in refs}
    mentioned = {m.group(1) for m in REF.finditer(text)} | set(s for s in ask["sources"] if s in conn_refs)
    for ref in sorted(mentioned & conn_refs):
        for n, refs in conn.items():
            if ref in refs:
                found.setdefault(n, f"connector {ref} named in the finding")
    if re.search(r"\bSMA\b", text):
        for n in tx_connector_nets:
            found.setdefault(n, "the SMA named in the finding (the TX output connector)")
    # a configuration, reset, enable, power-good or clock net named in capitals by its signal name (INIT_B, DONE, PROG_B, RESET, ...): the name of
    # the net, or the name digital_io gives the signal (its rule of selection reads `... enable_reset_pg_polarity DONE_0`)
    for n, a in access.items():
        if a["cls"] in ("config", "reset", "enable", "power_good", "clock"):
            toks = {re.sub(r"_\d+$", "", n.rsplit("/", 1)[-1]) if not n.startswith("Net-(") else ""}
            m = re.search(r"enable_reset_pg_polarity (\S+)$", a["rule"])
            if m:
                toks.add(re.sub(r"_\d+$", "", m.group(1).rsplit("/", 1)[-1]))
            for tok in sorted(toks):
                if len(tok) >= 4 and re.fullmatch(r"[A-Z][A-Z0-9_]*", tok) and re.search(rf"(?<![A-Za-z0-9_/]){re.escape(tok)}(?![A-Za-z0-9_])", text):
                    found.setdefault(n, f"signal {tok} named in the finding")
    if re.search(r"\beach rail\b", text, re.I):
        for r, n in rails.items():
            found.setdefault(n, "each rail, as the finding words it")
    has_conn = any(h.startswith("connector") or h.startswith("the SMA") for h in found.values())
    if any(i in RF_INSTRUMENTS for i in ask["instruments"]) and not has_conn:
        for s in ask["sources"]:
            if s in nl.byref and re.match(r"U\d", s):
                for n, v in rf_nets.items():
                    if any(p.split(".")[0] == s for p in v["parts"]):
                        found.setdefault(n, f"RF net of {s} (an RF instrument is named)")
    out = []
    for n, how in found.items():
        if n in rf_nets:
            ok = bool(conn.get(n))
            out.append({"net": n, "kind": "rf", "how": how, "access": ok, "detail": ("connector " + ", ".join(conn[n])) if ok else "no u.FL or SMA footprint on this net in the board file"})
        elif n in access:
            b = access[n]["best"]
            ok = bool(b) and b["rank"] <= 2 and b["ground_mm"] is not None and b["ground_mm"] <= reach and not access[n]["board_differs"]
            det = (f"{b['ref']}.{b['pad']}, ground pad {b['ground_mm']} mm" if b and ok else
                   "only an IC or connector pad" if b and b["rank"] == 3 else "no probe pad within the screening distance, or the board file is behind the schematic" if b else "no pad on an outer layer")
            out.append({"net": n, "kind": "probe", "how": how, "access": ok, "detail": det})
        else:
            out.append({"net": n, "kind": "other", "how": how, "access": None, "detail": "net not in the access survey (BRU-01) or the RF nets: access not screened"})
    return out


def analyse(nl, *, rf_nets: dict[str, dict[str, Any]], pads: list[dict[str, Any]], access: dict[str, dict[str, Any]], rails: dict[str, str],
            findings: list[dict[str, Any]], reach: float) -> dict[str, Any]:
    conn = connectors(pads)
    powered_nets = {n for n, a in access.items() if a["cls"] in ("rail", "supply")}
    powered = powered_ics(nl, powered_nets)
    asks = asked(findings)
    tx_conn = sorted(n for n, refs in conn.items() if n in rf_nets and rf_nets[n]["chain"] == "TX")
    ms = []
    base = {a["id"]: targets(a, nl=nl, rails=rails, rf_nets=rf_nets, access=access, conn=conn, reach=reach, tx_connector_nets=tx_conn) for a in asks}
    for a in asks:
        t = list(base[a["id"]])
        refs_to = sorted({m.group(1) for m in REF.finditer(" ".join(a["ask"]))} & (set(base) - {a["id"]}))
        for other in refs_to:
            have = {x["net"] for x in t}
            t += [{**x, "how": f"{x['how']}; inherited from finding {other}, which this finding's text names"} for x in base[other] if x["net"] not in have]
        what_refs = {m.group(1) for m in REF.finditer(a["what"])}
        parts = sorted({x.split(".")[0] for x in list(a["sources"]) + sorted(what_refs) if x.split(".")[0] in nl.comps})
        known = [x for x in t if x["access"] is not None]
        n_ok = sum(1 for x in known if x["access"])
        state = ("not stated" if not t else "not surveyed" if not known else "yes" if n_ok == len(t) else "none" if n_ok == 0 and len(known) == len(t)
                 else "partly")
        ms.append({**a, "targets": t, "parts": parts, "inherited_from": refs_to, "n_targets": len(t), "n_known": len(known), "n_access": n_ok, "n_without": len(known) - n_ok, "access_today": state,
                   "rf": any(x["kind"] == "rf" for x in t)})
    named_by: dict[str, list[str]] = {}
    for m in ms:
        for t in m["targets"]:
            if t["kind"] == "rf":
                named_by.setdefault(t["net"], []).append(m["id"])
    pts, excl = rf_points(nl, rf_nets, conn, powered, named_by)
    return {"rf_points": pts, "rf_excluded": excl, "measurements": ms, "connectors": conn, "powered_ics": sorted(powered),
            "counts": {"rf_points": len(pts), "rf_points_with_access": sum(1 for p in pts if p["access_today"]), "rf_points_without_access": sum(1 for p in pts if not p["access_today"]),
                       "measurements": len(ms), "with_access": sum(1 for m in ms if m["access_today"] == "yes"),
                       "without_access": sum(1 for m in ms if m["access_today"] in ("none", "partly")), "not_stated": sum(1 for m in ms if m["access_today"] in ("not stated", "not surveyed")),
                       "connector_footprints": sorted({r for refs in conn.values() for r in refs})}}
