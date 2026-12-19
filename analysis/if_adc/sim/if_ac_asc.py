#!/usr/bin/env python3
"""Draw `sim/if_ac.asc`, the LTspice schematic of `sim/if_ac.cir` (both channels, typical case), with `tools/asc_draw.py`.

    ./run uv run python analysis/if_adc/sim/if_ac_asc.py            # write sim/if_ac.asc from the committed deck
    ./run uv run python analysis/if_adc/sim/if_ac_asc.py --check    # the .asc read back equals the deck; write nothing

Each channel is two rows, one per leg: the mixer's source and output resistance, the pull-up, the inductor (with its loss and
self-capacitance), the 2.2 nF across the legs, the coupling capacitor, the input resistor, U45's amplifier with its feedback, the series resistor and
the capacitors at the converter pin. Net names are the deck's (the KiCad nets, `n_`-prefixed and stripped of punctuation).
"""
from __future__ import annotations

import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import asc_draw as AD  # noqa: E402
from analysis.if_adc.models import if_network as N  # noqa: E402

CIR, ASC = HERE / "if_ac.cir", HERE / "if_ac.asc"


def elements() -> list[dict]:
    els = AD.elements_from_netlist(CIR.read_text())
    return [dict(e, symbol=r"OpAmps\\LT6231") if e["kind"] == "X" else e for e in els]


def _with(els, nets, kind=None, names=None):
    return [e for e in els if (kind is None or e["kind"] == kind) and (names is None or e["name"] in names) and all(n in e["nodes"] for n in nets)]


def draw() -> str:
    els = elements()
    by = {e["name"]: e for e in els}
    directives = [ln for ln in CIR.read_text().splitlines() if ln.startswith(".") and ln != ".end"]
    refs = sorted({e["name"] for e in els if re.fullmatch(r"[RCL]\d+", e["name"])} | {"U45"}, key=lambda s: (s[0], int(s[1:])))
    D = AD.Drawing(els, title="IFA-01: IF network and U45, mixer IF pins to the converter pins, typical case, both channels",
                   source="analysis/if_adc/sim/if_ac.cir; nets are the KiCad nets (analysis/_shared/netlist.py); U45 is the LT6232 quad, drawn as the LT6231 dual of the same die",
                   refs=refs, directives=[d for d in directives if d != ".lib LTC2.lib"] + [".lib LTC2.lib"],
                   notes=["Zero-ohm jumpers (R55-R58, R41, R42, R63, R64) are merged nodes, not drawn. The mixer is a +-0.5 V source behind half its output resistance per leg."])
    drawn = set()
    for ch, spec in N.CHANNELS.items():
        parts = spec["parts"]
        cls = lambda c: set(parts[c])  # noqa: E731
        for sign, amp in spec["amps"].items():
            x = by["X" + amp]
            inp, inm, out = x["nodes"][0], x["nodes"][1], x["nodes"][2]
            rin = _with(els, [inm], "R", cls("Rin"))[0]
            cac = _with(els, [[n for n in rin["nodes"] if n != inm][0]], "C", cls("Cac"))[0]
            post = [n for n in cac["nodes"] if n != [n for n in rin["nodes"] if n != inm][0]][0]
            ind = _with(els, [post], "L", cls("L"))[0]
            cp, rl = by["CP_" + ind["name"]], by["RL_" + ind["name"]]
            mix = rl["nodes"][0]
            rpu = _with(els, [mix], "R", cls("Rpu"))[0]
            rsrc = [e for e in els if e["name"].startswith(("ROP_", "ROM_")) and e["name"].endswith(ch) and mix in e["nodes"]][0]
            src = [n for n in rsrc["nodes"] if n != mix][0]
            vsrc = _with(els, [src], "V")[0]
            rfb = _with(els, [inm, out], "R", cls("Rfb"))[0]
            cfb = _with(els, [inm, out], "C", cls("Cfb"))[0]
            radc = _with(els, [out], "R", cls("Radc"))[0]
            pin = [n for n in radc["nodes"] if n != out][0]
            cad = _with(els, [pin], "C", cls("Cadc"))
            cd = _with(els, [post], "C", cls("Cd"))
            r = D.row(f"{ch}, {'+' if sign == '+' else '-'} leg: mixer source, pull-up, inductor, coupling, U45 {amp}, converter pin")
            r.start(src).shunt(vsrc["name"]).series(rsrc["name"]).shunt(rpu["name"], up=True).series(rl["name"]).series(ind["name"], across=(cp["name"],))
            if cd and cd[0]["name"] not in drawn:
                r.shunt(cd[0]["name"])
                drawn.add(cd[0]["name"])
            r.series(cac["name"]).series(rin["name"])
            r.block("X" + amp, inp="IN-", out="OUT", feedback=(rfb["name"], cfb["name"]))
            r.series(radc["name"])
            r.shunt(*[c["name"] for c in cad if c["name"] not in drawn])
            drawn.update(c["name"] for c in cad)
    r = D.row("rails: 3V3A (U45 supply), 5VF (mixer pull-ups), the converter's VCM outputs (U45 non-inverting inputs)")
    for v in sorted((e for e in els if e["kind"] == "V" and e["name"] not in D.taken), key=lambda e: e["name"]):
        r.start(v["nodes"][0]).shunt(v["name"])
    return D.asc()


def main(argv=None) -> int:
    text = draw()
    problems = AD.check_files(text, CIR.read_text(), symbols=None)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    if "--check" in (argv or sys.argv[1:]):
        if not ASC.is_file() or ASC.read_text() != text:
            print("sim/if_ac.asc differs from the drawing of sim/if_ac.cir", file=sys.stderr)
            return 1
        print("if_ac.asc OK")
        return 0
    ASC.write_text(text)
    print(f"wrote {ASC.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
