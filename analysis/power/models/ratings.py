"""PWR-08: the rails against the ratings of the passives on them, at the 70 C board ambient.

Capacitor voltage (the DC across each capacitor on a rail, a bead's downstream net, a regulator's bootstrap or its
adjust and feedback pins, against the rated voltage on the part's own sheet), bead and choke current (the PWR-02 load
through each, against the sheet's rated current), and resistor and LED power (the PWR-10 dissipation against the sheet's
rating). `thermal` (brd-02) judges the same parts at their local temperature; here the temperature is the board ambient
of `spec/limits.yaml`, at which no sheet on file derates a rating (resistor 70 C, bead 85 C, LED 25 C with no curve).

Stress is the highest value the PWR-01 corners give: the rated-bound maximum of the rail for a voltage, the PWR-02
maximum for a current, the PWR-10 maximum for a power. The typical figure is the nominal one. Surges (hot plug, a fault)
belong to PWR-07 and PWR-09; a part's ripple heating to PWR-05 and PWR-07. Page numbers are 1-indexed PDF pages of
`datasheets/files/`; `TABLE` registers every datasheet constant added here so the test can compare it with the page text.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402
from analysis._shared.parts import passives as PAS  # noqa: E402
from . import dissipation as DIS  # noqa: E402
from .common import RAIL_NETS  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const

LMRS = "ti-lmr51420-datasheet"
RES = "dk-0402wgf1001tce"

# ---------------------------------------------------------------------------------------------- capacitor ratings
# rated voltage by MPN: (value, manifest id, page, what). Samsung: the "Description" line of page 1; the 0402CG sheet's
# ordering code on page 4 ("500" is 50 x 10^0 V); Murata GRM: part numbering code 1H = DC 50 V, page 9.
CAP_RATING: dict[str, dict[str, Any]] = {
    "CL21A106KAYNNNE": {"v": c("cl21a106_v", 25.0, "dk-cl21a106kaynnne", 1, "Description: CAP, 10uF, 25V, +-10%, X5R, 0805", symbol="25V"),
                        "sheet": "dk-cl21a106kaynnne", "page": 1},
    "CL32A107MPVNNNE": {"v": c("cl32a107_v", 10.0, "dk-cl32a107mpvnnne", 1, "Description: CAP, 100uF, 10V, +-20%, X5R, 1210", symbol="10V"),
                        "sheet": "dk-cl32a107mpvnnne", "page": 1},
    "CL31A476MPHNNNE": {"v": c("cl31a476_v", 10.0, "dk-cl31a476mphnnne", 1, "Description: CAP, 47uF, 10V, +-20%, X5R, 1206", symbol="10V"),
                        "sheet": "dk-cl31a476mphnnne", "page": 1},
    "CL10A475KO8NNNC": {"v": c("cl10a475_v", 16.0, "dk-cl10a475ko8nnnc", 1, "Description: CAP, 4.7uF, 16V, +-10%, X5R, 0603", symbol="16V"),
                        "sheet": "dk-cl10a475ko8nnnc", "page": 1},
    "CL10A105KB8NNNC": {"v": c("cl10a105_v", 50.0, "dk-cl10a105kb8nnnc", 1, "Description: CAP, 1uF, 50V, +-10%, X5R, 0603", symbol="50V"),
                        "sheet": "dk-cl10a105kb8nnnc", "page": 1},
    "CL05A474KP5NNNC": {"v": c("cl05a474_v", 10.0, "dk-cl05a474kp5nnnc", 1, "Description: CAP, 470nF, 10V, +-10%, X5R, 0402", symbol="10V"),
                        "sheet": "dk-cl05a474kp5nnnc", "page": 1},
    "CL05B104KO5NNNC": {"v": c("cl05b104_v", 16.0, "dk-cl05b104ko5nnnc", 1, "Description: CAP, 100nF, 16V, +-10%, X7R, 0402", symbol="16V"),
                        "sheet": "dk-cl05b104ko5nnnc", "page": 1},
    "CL05B103KB5NNNC": {"v": c("cl05b103_v", 50.0, "dk-cl05b103kb5nnnc", 1, "Description: CAP, 10nF, 50V, +-10%, X7R, 0402", symbol="50V"),
                        "sheet": "dk-cl05b103kb5nnnc", "page": 1},
    "CL05C100JB5NNNC": {"v": c("cl05c100_v", 50.0, "dk-cl05c100jb5nnnc", 1, "Description: CAP, 10pF, 50V, +-5%, C0G, 0402", symbol="50V"),
                        "sheet": "dk-cl05c100jb5nnnc", "page": 1},
    "0402CG101J500NT": {"v": c("0402cg101_v", 50.0, "dk-0402cg101j500nt", 4, "Ordering code 500 = 50 x 10^0, rated voltage 50 V (Rated Voltage)", symbol="Rated Voltage"),
                        "sheet": "dk-0402cg101j500nt", "page": 4},
    "GRM1555C1H221JA01D": {"v": c("grm1555c1h221_v", 50.0, "dk-grm1555c1h221ja01d", 9, "Rated Voltage code 1H = DC50V", symbol="Rated Voltage"),
                           "sheet": "dk-grm1555c1h221ja01d", "page": 9},
}
CB_SW_MAX_V = c("lmr51420_cb_sw_max_v", 5.5, LMRS, 4, "Sec. 7.1 absolute maximum CB to SW 5.5 V: the bootstrap capacitor's voltage is held inside it", symbol="CB to SW")

# ---------------------------------------------------------------------------------------------- resistor and LED ratings
R0402_P_W = c("r0402wgf_p_rated_w", 0.0625, RES, 4, "Sec. 6: power rating of the 0402 type at 70 C, 1/16 W (derated from 70 C to zero at 155 C, Sec. 9)",
              source_kind="derived")
R0402_V_MAX = c("r0402wgf_v_max", 50.0, RES, 5, "Sec. 7 Ratings: 0402 maximum working voltage 50 V", symbol="Working Voltage")
KENTO = "kento-kt-0603-led-datasheet"
LED_PD_MW = c("kt0603r_pd_mw", 40.0, KENTO, 3, "Sec. 4 absolute maximum Power Dissipation 40 mW at Ta = 25 C (no derating curve on the sheet)", symbol="Power Dissipation")
LED_PD_W = LED_PD_MW / 1000.0
LED_IF_A = c("kt0603r_if_a", 0.025, KENTO, 3, "Sec. 4 absolute maximum DC Forward Current 25 mA", symbol="Forward Current")
LED_T_MAX_C = c("kt0603r_t_max_c", 85.0, KENTO, 3, "Sec. 4 operating temperature range -40 to +85 C", symbol="Operating Temperature")

# ---------------------------------------------------------------------------------------------- named assumptions
A_VEN = ("A-VEN: R22 and R23 (100 ohm, from the 3V0 supply to the LNA V_ENABLE pins of U11 and U16) carry a current the SKY65404 sheet does not give; "
         "the whole supply current of the part (PWR-02) is taken through each as a bound, which is more than the enable pin takes")
A_TEMP = ("A-TAMB: every rating is read at the 70 C board ambient (REQ-05); the resistor and the bead sheets give full rating there, the LED sheet "
          "gives 40 mW at 25 C with no curve and is taken as is; the local temperatures are brd-02's")
A_NET = ("A-NET: a capacitor's far side is taken at 0 V when it is a feedback, adjust or snubber net (the other pin then carries the full rail, the "
         "pessimistic side); a net behind a bead or choke is taken at its rail (no DC drop credited)")

BEADS_BLM = ("FB1", "FB2", "FB3", "FB5", "FB6", "FB7", "FB8", "FB12", "FB13", "FB14")


def rail_of_net(net: str) -> str | None:
    for r, n in RAIL_NETS.items():
        if n == net:
            return r
    return None


def _neighbours(nl: NL.Netlist, net: str) -> list[str]:
    """Nets one series part (a bead or R302) away from `net`; the RF chokes L1-L4 lead out to the amplifiers' RF nets, not to a supply."""
    out = []
    for ref, _ in nl.nets[net]:
        if ref.startswith("FB") or ref == "R302":
            out += [n for n in nl.byref[ref].values() if n != net]
    return out


def source_rail(nl: NL.Netlist, net: str) -> str | None:
    """The rail a net is fed from through beads and R302; None when it reaches none."""
    seen, todo = {net}, [net]
    while todo:
        n = todo.pop()
        r = rail_of_net(n)
        if r:
            return r
        for m in _neighbours(nl, n):
            if m not in seen:
                seen.add(m)
                todo.append(m)
    return None


NR_NETS = {"Net-(U21-NR{slash}SS)": "10V"}      # a reference node cannot sit above the output it is derived for (A-NET)


def cap_voltages(nl: NL.Netlist, ref: str, rails: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The DC stress of capacitor `ref`: group, typical and highest voltage across it."""
    n1, n2 = nl.byref[ref]["1"], nl.byref[ref]["2"]
    if "-CB)" in n1 + n2:
        return {"group": "boot", "v_typ": CB_SW_MAX_V, "v_max": CB_SW_MAX_V, "basis": "CB to SW is held inside its 5.5 V absolute maximum (LMR51420 p4)"}
    vt, vm, grp = [], [], []
    for n in (n1, n2):
        if n == "GND":
            vt.append(0.0)
            vm.append(0.0)
            continue
        r = source_rail(nl, n) or NR_NETS.get(n)
        if r is None:
            vt.append(0.0)
            vm.append(0.0)
        else:
            vt.append(rails[r]["cases"]["typ"]["nom"])
            vm.append(rails[r]["cases"]["rated_bound"]["max"])
            grp.append(r)
    adj = any(("-ADJ)" in n or "-FB)" in n or "NR{slash}SS" in n) for n in (n1, n2))
    g = "nr" if adj else (grp[0] if grp else "none")
    return {"group": g, "v_typ": abs(vt[0] - vt[1]), "v_max": abs(vm[0] - vm[1]),
            "basis": "rail" if not adj else "regulator adjust, feedback or noise-reduction pin: far side at 0 V (A-NET)"}


def evaluate(nl: NL.Netlist, rails: dict[str, dict[str, Any]], loadres: dict[str, Any], diss: list[dict[str, Any]], *,
             amb_c: float) -> dict[str, Any]:
    """The five rating groups of PWR-08."""
    # ---- capacitors: every fitted capacitor of the subject (the nets of the rails and what hangs behind them)
    caps: dict[str, list[dict[str, Any]]] = {}
    for ref, comp in sorted(nl.comps.items(), key=lambda kv: (len(kv[0]), kv[0])):
        if not ref.startswith("C") or comp["value"] == "DNP" or comp["mpn"] not in CAP_RATING:
            continue
        nets = set(nl.byref.get(ref, {}).values())
        if "1" not in nl.byref.get(ref, {}) or "2" not in nl.byref[ref]:
            continue
        v = cap_voltages(nl, ref, rails)
        if v["group"] == "none":
            continue
        rt = CAP_RATING[comp["mpn"]]
        caps.setdefault(v["group"], []).append({
            "ref": ref, "mpn": comp["mpn"], "value": comp["value"], "rated_v": rt["v"], "sheet": rt["sheet"], "page": rt["page"],
            "v_typ": v["v_typ"], "v_max": v["v_max"], "ratio": v["v_max"] / rt["v"], "basis": v["basis"], "nets": sorted(nets)})
    cap_groups: dict[str, dict[str, Any]] = {}
    for g, parts in caps.items():
        b = max(parts, key=lambda p: p["ratio"])
        cap_groups[g] = {"group": g, "parts": parts, "binding": b, "n": len(parts), "least_rated_v": min(p["rated_v"] for p in parts)}

    # ---- beads and chokes: the PWR-02 current through each
    row = {r["id"]: r for r in loadres["rows"]}
    beads = []
    for fb, ids in DIS.BEAD_LOADS.items():
        i_t, i_m = sum(row[i]["typ_a"] for i in ids), sum(row[i]["max_a"] for i in ids)
        if fb in ("FB12", "FB14"):
            i_t, i_m = row["u33_phy"]["typ_a"], row["u33_phy"]["max_a"]
        rated = PAS.FB11_I_RATED_85C_A if fb == "FB11" else PAS.BLM18PG_I_RATED_85C_A
        beads.append({"ref": fb, "typ_a": i_t, "max_a": i_m, "rated_a": rated, "ratio": i_m / rated, "rail": row[ids[0]]["rail"],
                      "assumed": fb == "FB4", "mpn": nl.comps[fb]["mpn"]})
    i12 = loadres["rails"]["12V"]
    beads.append({"ref": "FB11", "typ_a": i12["typ_a"], "max_a": i12["max_a"], "rated_a": PAS.FB11_I_RATED_85C_A,
                  "ratio": i12["max_a"] / PAS.FB11_I_RATED_85C_A, "rail": "12V", "assumed": False, "mpn": nl.comps["FB11"]["mpn"]})
    chokes = []
    for lref, (rid, _dcr, irated, _sheet, _page) in DIS.CHOKE_LOADS.items():
        chokes.append({"ref": lref, "typ_a": row[rid]["typ_a"], "max_a": row[rid]["max_a"], "rated_a": irated, "ratio": row[rid]["max_a"] / irated,
                       "rail": "3V0", "mpn": nl.comps[lref]["mpn"]})

    # ---- resistors and LEDs: PWR-10 power against the rating
    byref = {d["ref"]: d for d in diss}
    for ref in [r for r in byref if r.startswith("R")] + ["R22", "R23"]:
        if nl.comps[ref]["fp"] != "SMD_0402":
            raise RuntimeError(f"{ref} is not 0402: its rating is not the one read here")

    def res(ref: str, typ: float, mx: float, why: str, assumed: bool = False) -> dict[str, Any]:
        return {"ref": ref, "ohm": nl.r(ref), "typ_w": typ, "max_w": mx, "rated_w": R0402_P_W, "ratio": mx / R0402_P_W, "why": why, "assumed": assumed}

    led_r = [res(r, byref[r]["typ_w"], byref[r]["max_w"], "LED series resistor") for r in ("R24", "R111", "R25", "R301", "R109", "R27")]
    pull_r = [res(r, byref[r]["typ_w"], byref[r]["max_w"], "pull-up held low, bias or mode divider")
              for r in ("R14", "R112", "R117", "R118", "R72", "R73", "R104", "R308", "R91", "R49")]
    for ref, rid in (("R22", "u11_icc"), ("R23", "u16_icc")):
        r = nl.r(ref)
        pull_r.append(res(ref, row[rid]["typ_a"] ** 2 * r, row[rid]["max_a"] ** 2 * r * (1 + PAS.R0402_TOL), "LNA enable resistor, whole supply current as the bound (A-VEN)", True))
    div_r = []
    for rail, rd in rails.items():
        d = rd.get("divider")
        if not d:
            continue
        vt, vm = rd["cases"]["typ"]["nom"], rd["cases"]["rated_bound"]["max"]
        rt, rb = d["r_top_ohm"], d["r_bot_ohm"]
        for ref, ohm in ((d["r_top"], rt), (d["r_bot"], rb)):
            div_r.append(res(ref, (vt * ohm / (rt + rb)) ** 2 / ohm, (vm * ohm / (rt + rb)) ** 2 / ohm * (1 + PAS.R0402_TOL) ** 2,
                             f"feedback divider of {rail}"))
    leds = []
    for d in ("D1", "D2", "D3", "D5", "D6", "D7"):
        p = byref[d]
        leds.append({"ref": d, "typ_w": p["typ_w"], "max_w": p["max_w"], "rated_w": LED_PD_W, "ratio": p["max_w"] / LED_PD_W, "rail": p["rail"],
                     "i_max_a": row[DIS.LED_BRANCHES[d][0]]["max_a"], "i_rated_a": LED_IF_A})
    return {"amb_c": amb_c, "caps": cap_groups, "beads": beads, "chokes": chokes,
            "res": {"led": led_r, "pull": pull_r, "div": div_r}, "leds": leds}
