"""ana-01 step 4: thermal. The dissipation of every hot part of the 2-RX board, the board's own heating, and the
junction temperature of the PA (U14), the ADC (U8), the FPGA (U30), U39, U20, the LD39200s (U22 to U25), U21 and the
bucks (U17 to U19) at the required ambient (finding P9). The cooling the requirement implies, or the margin.

Method: the board-copper method of analysis/20_adc_2rx_apply/thermal.py (the AD9238 fallback record), imported and not
written again: the board is a circular plate of the board's area, losing heat on both faces to the air with a film
coefficient h (annular-fin / Bessel solution, Incropera & DeWitt sec. 3.6.3), conductance k t of the GND copper. What
this step adds to that file is every source on the same plate at once (superposition):

  T_plate under part i = Ta + P_board / (2 h A)                      the board's own average heating (A = board area)
                         + sum over j != i of P_j z(r_ij)            the hot spots of the other parts, above the average
                         + P_i (R_plane,i - 1 / (2 h A))             its own spreading, from a source disc of radius a_i
  Tj,i                 = T_plate under part i + P_i theta_i          theta_i the part's own path to the plate

  z(r)        plate_coupling(): the plate's temperature field of a source at the centre (insulated edge), minus the average
              rise; r is the distance between the two centres (not less than the source's radius a_j). A source off the
              plate's centre sees the insulated edge differently: that is part of the stated uncertainty.
  a_i         equivalent radius of the part's body: sqrt(body area / pi) (body size from the footprint name of the
              netlist; the FTG256 from ug475 Table 5-1).
  P_board     input power at 12 V (loads.py, with the QPA9501 floor) less the RF power that leaves at the SMA
              (tx_power_min_dbm, limits.yaml). P_i the listed hot spots; the rest is spread uniformly (it is in P_board).

theta_i is one of three, by what the datasheet gives:
  ep      junction to the exposed pad (theta JC) plus the pad's own copper: the pad straight through the prepreg and the
          F.Cu copper around it as an annular fin (top_copper_conductance of the 20 file) in parallel with the GND vias
          under the pad (each: barrel to L2 GND, via_resistance of the 20 file). U14 (QPA9501, theta JC 17 C/W to the
          paddle) and the LD39200s (U22 to U24 DFN8: 4 C/W; U25 DFN6: 10 C/W).
  lead    junction to board (theta JB) plus the GND lead's path to L2 (lead_conductances of the 20 file, pin 2): U39 and
          U20, LP5907 (theta JB 45.8 C/W).
  corr    the datasheet's theta JA (a JEDEC board) less the plate resistance of the JEDEC board (76.2 x 114.3 mm, two 35 um
          planes) for the same body and h: the package and the sheet board's lead path are kept, the spreading is this
          board's. U8 (theta JA 20 C/W), U30 (18.2 C/W), U21 (63.4), U17 to U19 (107.8; the sheet says this value is for
          comparison only).

Cases (each at ambient 70 C required, and 85 C goal; the junction limit of each part is in PARTS):
  typ     typical powers, every GND fill weighted by its area as the plate's copper, h = 10 W/m^2 K
  worst   maximum powers (every consumer at its datasheet maximum, supply at its limit, the QPA9501 at its 22 dBm floor),
          the L2 and L5 GND planes only as the plate's copper, h = 10 W/m^2 K
  h = 7 and 15 W/m^2 K for the worst case, as the spread of the film coefficient (free convection plus radiation in still
  air, with no enclosure and no airflow; the requirement states neither).
The headline is the worst case at h = 10; its uncertainty is the h = 7 to 15 spread and the copper case.

The cooling the requirement implies: for each part the film coefficient h at which Tj = its limit at 70 C (`h_required`,
bisection), and the highest ambient with the board in still air (`ta_max`). A part whose limit is not reached at any h
(the package path alone is too hot) says so.

The QPA9501 current at the required TX power is not on file (loads.py: unknown, the 22 dBm floor is a lower bound), so
the PA, U22 and the 5V6 buck are lower bounds; `pa_current_limit_ma` is the PA supply current at which U14 reaches its
junction limit with everything else unchanged but the heat that current adds.

Run:
  ./run --native python3 -I analysis/31_power/thermal.py --geom   reads kicad/fmcw3.kicad_pcb with pcbnew
                                                                  (sim/thermal_geom.json)
  ./run python3 analysis/31_power/thermal.py [--check] [--show]   computes sim/thermal.json from the geometry, loads.json,
                                                                  regulators.json and currents.json
"""
import argparse
import importlib.util
import json
import math
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import bucks as B  # noqa: E402
import limits as _limits  # noqa: E402

PCB = ROOT / "kicad" / "fmcw3.kicad_pcb"
GEOM = HERE / "sim" / "thermal_geom.json"
OUT = HERE / "sim" / "thermal.json"
LOADS = HERE / "sim" / "loads.json"
REGS = HERE / "sim" / "regulators.json"
CURRENTS = HERE / "sim" / "currents.json"
VCCINT = HERE / "sim" / "vccint.json"
NL = B.NL


def _import_20():
    spec = importlib.util.spec_from_file_location("thermal20", ROOT / "analysis" / "20_adc_2rx_apply" / "thermal.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T20 = _import_20()
# The 20 file integrates K_nu with 4000 Simpson steps; 300 give the same value to 1e-13 (the integrand is smooth, checked
# in tests/test_power.py) and this step solves the plate hundreds of times (the film coefficient bisection).
T20.bessel_k.__defaults__ = (300,)

T_AMB = {"required": B.T_HOT, "goal": B.T_HOT_GOAL}
H_MAIN, H_SENS = T20.H_AIR, T20.H_SENS            # 10, (7, 15) W/m^2 K
P_RF_W = 10 ** (_limits.value(B.LIM, "tx_power_min_dbm") / 10) * 1e-3    # RF power leaving at the SMA, W

QPA, LTC, DS181, UG475 = "qorvo-qpa9501-datasheet", "adi-ltc2292-datasheet", "amd-ds181-artix7-datasheet", "amd-ug475-pkg-pinout"
LD, LP, TPS, LMR = "st-ld39200-datasheet", "ti-lp5907-datasheet", "ti-tps7a49-datasheet", "ti-lmr51420-datasheet"

# the hot parts: refdes -> how its junction reaches the board, its limit and the sources of the numbers
PARTS = {
    "U14": dict(name="QPA9501 PA", method="ep", theta=(17.0, QPA, 2, "thermal resistance junction to backside paddle, 17 C/W"),
                tj_limit=(170.0, QPA, 2, "absolute maximum Tj for more than 10^6 hours MTTF: 170 C"), body_mm=(4.0, 4.0)),
    "U8": dict(name="LTC2292 ADC", method="corr", theta=(20.0, LTC, 2, "64-lead 9 x 9 mm QFN, TJMAX 125 C, thetaJA 20 C/W"),
               tj_limit=(125.0, LTC, 2, "TJMAX 125 C"), body_mm=(9.0, 9.0)),
    "U30": dict(name="XC7A100T FPGA", method="corr", theta=(18.2, UG475, 310, "Table 5-1 FT/FTG256 17 x 17 XC7A100T: thetaJB 6.9, "
                                                                           "thetaJA 18.2, thetaJC 3.34 C/W (JEDEC four-layer board)"),
                tj_limit=(100.0, DS181, 3, "Tj operating range, industrial (I) grade -40 to 100 C (MPN XC7A100T-1FTG256I; the "
                                           "schematic value reads -1FTG256C, commercial 0 to 85 C); absolute maximum 125 C, p2"),
                tj_limit_c_grade=(85.0, DS181, 3, "commercial (C) grade 0 to 85 C"), body_mm=(17.0, 17.0)),
    "U39": dict(name="LP5907-3.0 (ADC 3.0 V)", method="lead", theta=(45.8, LP, 5, "DBV thetaJB 45.8 C/W"),
                tj_limit=(125.0, LP, 4, "TJ -40 to 125 C"), body_mm=(2.9, 1.6)),
    "U20": dict(name="LP5907-3.0 (3.0 V)", method="lead", theta=(45.8, LP, 5, "DBV thetaJB 45.8 C/W"),
                tj_limit=(125.0, LP, 4, "TJ -40 to 125 C"), body_mm=(2.9, 1.6)),
    "U22": dict(name="LD39200 5.0 V", method="ep", theta=(4.0, LD, 5, "Table 4 RthJC DFN8 4 x 4 mm: 4 C/W"),
                tj_limit=(125.0, LD, 5, "Table 3 TJ-OP -40 to 125 C"), body_mm=(4.0, 4.0)),
    "U23": dict(name="LD39200 1.8 V", method="ep", theta=(4.0, LD, 5, "Table 4 RthJC DFN8 4 x 4 mm: 4 C/W"),
                tj_limit=(125.0, LD, 5, "Table 3 TJ-OP -40 to 125 C"), body_mm=(4.0, 4.0)),
    "U24": dict(name="LD39200 3.3 V analog", method="ep", theta=(4.0, LD, 5, "Table 4 RthJC DFN8 4 x 4 mm: 4 C/W"),
                tj_limit=(125.0, LD, 5, "Table 3 TJ-OP -40 to 125 C"), body_mm=(4.0, 4.0)),
    "U25": dict(name="LD39200 3.3 V digital", method="ep", theta=(10.0, LD, 5, "Table 4 RthJC DFN6 3 x 3 mm: 10 C/W"),
                tj_limit=(125.0, LD, 5, "Table 3 TJ-OP -40 to 125 C"), body_mm=(3.0, 3.0)),
    "U21": dict(name="TPS7A4901 10 V", method="corr", theta=(63.4, TPS, 6, "RthJA 63.4 C/W (DGN HVSSOP PowerPAD, JEDEC)"),
                tj_limit=(125.0, TPS, 5, "TJ -40 to 125 C"), body_mm=(3.0, 3.0)),
    "U17": dict(name="LMR51420 1.0 V buck", method="corr", theta=(107.8, LMR, 5, "RthJA 107.8 C/W, simulated 4-layer JEDEC (the "
                                                                                    "sheet: for comparison, not design)"),
                tj_limit=(150.0, LMR, 4, "TJ -40 to 150 C"), body_mm=(2.9, 1.6)),
    "U18": dict(name="LMR51420 3.8 V buck", method="corr", theta=(107.8, LMR, 5, "RthJA 107.8 C/W"),
                tj_limit=(150.0, LMR, 4, "TJ -40 to 150 C"), body_mm=(2.9, 1.6)),
    "U19": dict(name="LMR51420 5.6 V buck", method="corr", theta=(107.8, LMR, 5, "RthJA 107.8 C/W"),
                tj_limit=(150.0, LMR, 4, "TJ -40 to 150 C"), body_mm=(2.9, 1.6)),
}
BUCK_OF = {"U17": "1V0", "U18": "3V8", "U19": "5V6"}
EXPECTED_MPN = {"U14": "QPA9501TR13", "U8": "LTC2292IUP#PBF", "U30": "XC7A100T-1FTG256I", "U39": "LP5907MFX-3.0/NOPB",
                "U20": "LP5907MFX-3.0/NOPB", "U22": "LD39200DPUR", "U23": "LD39200DPUR", "U24": "LD39200DPUR",
                "U25": "LD39200PU33R", "U21": "TPS7A4901DGNR", "U17": "LMR51420YFDDCR", "U18": "LMR51420YFDDCR",
                "U19": "LMR51420YFDDCR"}
EXPECTED_FP = {"U14": "QFN-20-1EP_4x4mm", "U8": "QFN-64-1EP_9x9mm", "U22": "DFN-8-1EP_4x4mm", "U23": "DFN-8-1EP_4x4mm",
               "U24": "DFN-8-1EP_4x4mm", "U25": "DFN-6-1EP_3x3mm", "U39": "SOT-23-5", "U20": "SOT-23-5"}
EP_PAD = {"U14": None, "U22": None, "U23": None, "U24": None, "U25": None}     # the largest pad of the footprint


def check_expected(nl=NL):
    bad = []
    for ref, mpn in EXPECTED_MPN.items():
        if nl.comps.get(ref, {}).get("mpn") != mpn:
            bad.append(f"{ref}: MPN {nl.comps.get(ref, {}).get('mpn')!r}, model expects {mpn!r}")
    for ref, fp in EXPECTED_FP.items():
        if not nl.comps.get(ref, {}).get("fp", "").startswith(fp):
            bad.append(f"{ref}: footprint {nl.comps.get(ref, {}).get('fp')!r}, model expects {fp!r}")
        m = re.search(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)mm", nl.comps.get(ref, {}).get("fp", ""))
        if m and ref in PARTS and (float(m.group(1)), float(m.group(2))) != PARTS[ref]["body_mm"]:
            bad.append(f"{ref}: body {m.group(1)} x {m.group(2)} mm of the footprint name differs from the model's "
                       f"{PARTS[ref]['body_mm']}")
    for ref, rail in BUCK_OF.items():
        if nl.byref[ref].get("3") != "/power/12V" and "/power/12V" not in nl.byref[ref].values():
            bad.append(f"{ref} is not on /power/12V")
    return bad


# ---------------------------------------------------------------- geometry (pcbnew)
def read_geometry():
    """The board as read by analysis/20_adc_2rx_apply/thermal.py read_geometry, for every part of PARTS: the stack-up,
    the board area, the GND fills, the centre of each part, and the pads the path methods need (every pad of a `lead`
    part; the exposed pad with the GND vias under it of an `ep` part)."""
    import pcbnew  # noqa: PLC0415  (system KiCad Python, ./run --native python3 -I)

    text = PCB.read_text()
    block = text[text.index("(stackup"):text.index("(copper_finish")]
    stack = []
    for m in re.finditer(r'\(layer "([^"]+)"\s*\(type "([^"]+)"\)\s*(?:\(thickness ([0-9.]+)\))?', block):
        name, typ, t = m.group(1), m.group(2), m.group(3)
        if t is None or "Mask" in typ:
            continue
        stack.append(dict(name=name, type=typ, t_mm=float(t)))
    board = pcbnew.LoadBoard(str(PCB))
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline, True)
    area_mm2 = outline.Area() / 1e12
    bb = board.GetBoardEdgesBoundingBox()
    mm = pcbnew.ToMM
    gnd_fill, zones = {}, []
    for z in board.Zones():
        for lid in z.GetLayerSet().Seq():
            if not pcbnew.IsCopperLayer(lid):
                continue
            a = z.GetFilledPolysList(lid).Area() / 1e12 if z.HasFilledPolysForLayer(lid) else 0.0
            if a <= 0:
                continue
            lname = pcbnew.LayerName(lid)
            zones.append((z, lid, lname, a))
            if z.GetNetname() == "GND":
                gnd_fill[lname] = round(gnd_fill.get(lname, 0.0) + a, 1)

    def zones_at(net, pos):
        return [dict(layer=ln, area_mm2=round(a, 1)) for z, lid, ln, a in zones
                if z.GetNetname() == net and z.HitTestFilledArea(lid, pos)]

    def local_fcu_fill(net, pos, radius_mm):
        circle = pcbnew.SHAPE_POLY_SET()
        circle.NewOutline()
        r = pcbnew.FromMM(radius_mm)
        for k in range(72):
            ang = 2 * math.pi * k / 72
            circle.Append(int(pos.x + r * math.cos(ang)), int(pos.y + r * math.sin(ang)))
        total = 0.0
        for z, lid, lname, a in zones:
            if z.GetNetname() != net or lid != pcbnew.F_Cu or not z.HitTestFilledArea(lid, pos):
                continue
            fill = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(lid))
            fill.BooleanIntersection(circle)
            fill.Fracture()
            for i in range(fill.OutlineCount()):
                if fill.Outline(i).PointInside(pos):
                    total += fill.Outline(i).Area() / 1e12
        return round(total, 2)

    vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]

    def pad_record(pad, under_pad_only):
        p, s, net = pad.GetPosition(), pad.GetSize(pcbnew.F_Cu), pad.GetNetname()
        rec = dict(number=pad.GetNumber(), net=net, x_mm=round(mm(p.x), 3), y_mm=round(mm(p.y), 3),
                   w_mm=round(mm(min(s.x, s.y)), 3), l_mm=round(mm(max(s.x, s.y)), 3), vias=[], track_w_mm=0.0,
                   track_area_mm2=0.0, zones_at_pad=zones_at(net, p) if net else [],
                   fcu_fill_local_mm2={str(r): local_fcu_fill(net, p, r) for r in T20.LOCAL_R_MM} if net else {})
        if not net:
            return rec
        for t in tracks:
            if t.GetNetname() != net or t.GetLayer() != pcbnew.F_Cu:
                continue
            if any(pad.HitTest(q) for q in (t.GetStart(), t.GetEnd())):
                rec["track_w_mm"] = max(rec["track_w_mm"], round(mm(t.GetWidth()), 3))
            if math.hypot(mm(t.GetStart().x - p.x), mm(t.GetStart().y - p.y)) < 3.0:
                rec["track_area_mm2"] += mm(t.GetWidth()) * mm(t.GetLength())
        rec["track_area_mm2"] = round(rec["track_area_mm2"], 3)
        for v in vias:
            q = v.GetPosition()
            d = math.hypot(mm(q.x - p.x), mm(q.y - p.y))
            if v.GetNetname() != net:
                continue
            if (pad.HitTest(q) if under_pad_only else d < 3.0):
                inner = [zz for zz in zones_at(net, q) if zz["layer"] not in ("F.Cu", "B.Cu")]
                rec["vias"].append(dict(d_mm=round(d, 3), drill_mm=round(mm(v.GetDrillValue()), 3), planes=inner))
        rec["vias"].sort(key=lambda r: r["d_mm"])
        return rec

    parts = {}
    for ref, spec in PARTS.items():
        fp = board.FindFootprintByReference(ref)
        pads = list(fp.Pads())
        xs = [mm(p.GetPosition().x) for p in pads]
        ys = [mm(p.GetPosition().y) for p in pads]
        rec = dict(x_mm=round((min(xs) + max(xs)) / 2, 3), y_mm=round((min(ys) + max(ys)) / 2, 3), footprint=str(fp.GetFPIDAsString()),
                   n_pads=len(pads))
        if spec["method"] == "lead":
            rec["pads"] = sorted((pad_record(p, False) for p in pads), key=lambda r: r["number"])
        elif spec["method"] == "ep":
            ep = max(pads, key=lambda p: mm(p.GetSize(pcbnew.F_Cu).x) * mm(p.GetSize(pcbnew.F_Cu).y))
            rec["ep"] = pad_record(ep, True)
            # a footprint "with thermal vias" holds them as plated pads of the exposed pad's number, not as board vias
            for p in pads:
                if p is not ep and p.GetNumber() == ep.GetNumber() and p.GetDrillSizeX() > 0:
                    q = p.GetPosition()
                    rec["ep"]["vias"].append(dict(d_mm=round(math.hypot(mm(q.x - ep.GetPosition().x),
                                                                        mm(q.y - ep.GetPosition().y)), 3),
                                                  drill_mm=round(mm(p.GetDrillSizeX()), 3), planes=[], in_footprint=True))
            rec["ep"]["vias"].sort(key=lambda r: r["d_mm"])
        parts[ref] = rec
    return dict(source="kicad/fmcw3.kicad_pcb read with pcbnew " + pcbnew.Version(), stackup=stack,
                board_area_mm2=round(area_mm2, 1), board_bbox_mm=[round(mm(bb.GetWidth()), 2), round(mm(bb.GetHeight()), 2)],
                gnd_fill_mm2=gnd_fill, parts=parts)


# ---------------------------------------------------------------- dissipation of each part
def _loads():
    return json.loads(LOADS.read_text())


def _regs():
    return json.loads(REGS.read_text())["regulators"]


def part_powers():
    """Dissipation of every hot part, W: {'typ': {ref: W}, 'max': {ref: W}}, the rest of the board and the total, with
    what each is made of. Input power at 12 V (loads.py, floor included) less the RF leaving at the SMA."""
    loads, regs = _loads(), _regs()
    cur = json.loads(CURRENTS.read_text())
    v3 = json.loads(VCCINT.read_text())["estimate"]
    out = {}
    for which, ext in (("typ", "typ"), ("max", "max")):
        p, why = {}, {}
        bud = loads["budget"]["with_floor"][which]
        vcase = "typ" if which == "typ" else "max"

        def volts(path):
            last = path[-1]
            if last in regs:
                return regs[last]["vout_v"][vcase]
            if last == "12V":
                return 12.0 if which == "typ" else B.VIN_MAX
            return loads["rails"][last]["vout_v"]

        # regulators: the dissipation of regulators.py
        for ref in ("U20", "U39", "U21", "U22", "U23", "U24", "U25"):
            if ref in PARTS:
                p[ref] = regs[ref]["dissipation"]["p_typ_w" if which == "typ" else "p_worst_w"]
                why[ref] = "regulators.py dissipation (Vin - Vout) Iout + Vin Iq"
        # bucks: input power less output power less the inductor copper (the inductor is not the IC)
        for ref, rail in BUCK_OF.items():
            r = loads["rails"][rail]
            i_a = bud["rails_mA"][rail] / 1000.0
            loss = bud["buck_pin_W"][rail] - r["vout_v"] * i_a
            cu = r["copper_loss_typ_w"] if which == "typ" else r["copper_loss_max_w"]
            p[ref] = max(loss - cu, 0.0)
            why[ref] = (f"buck input power {bud['buck_pin_W'][rail]:.3f} W less output {r['vout_v'] * i_a:.3f} W less the "
                        f"inductor copper {cu:.3f} W (loads.py)")
        # rows of currents.json for the ADC, the FPGA; the PA from its floor
        for ref in ("U8", "U30"):
            pw, parts = 0.0, []
            for row in cur["rows"]:
                if row["ref"] != ref:
                    continue
                i_ma = row[ext]
                if i_ma is None:
                    i_ma = v3[f"{ext}_mA"]                      # the FPGA core (vccint.py)
                v = volts(row["path"])
                pw += v * i_ma / 1000.0
                parts.append(f"{row['part'][:34]} {i_ma:g} mA x {v:.3f} V")
            p[ref] = pw
            why[ref] = "; ".join(parts)
        u14 = next(r for r in cur["rows"] if r["ref"] == "U14")
        i_pa = u14["floor"][ext] / 1000.0
        v_pa = regs["U22"]["vout_v"][vcase]
        p["U14"] = v_pa * i_pa - P_RF_W
        why["U14"] = (f"floor {u14['floor'][ext]:g} mA (22 dBm, qorvo p2; the current at the required power is not on file) x "
                      f"{v_pa:.3f} V less the {P_RF_W * 1e3:.0f} mW leaving at the SMA")
        total = bud["p12_W"] - P_RF_W
        rest = total - sum(p.values())
        out[which] = dict(p_w=p, why=why, total_w=total, p12_w=bud["p12_W"], rest_w=rest, pa_floor_ma=u14["floor"][ext],
                          pa_v=v_pa)
    return out


# ---------------------------------------------------------------- the board-copper model
def copper_cases(geom):
    b, plates = T20.plate_cases(geom)
    return b, {"typ": plates["all GND fills"], "worst": plates["L2+L5"]}


def body_radius_m(ref):
    w, l = PARTS[ref]["body_mm"]
    return math.sqrt(w * l / math.pi) * 1e-3


def package_to_plate(ref, geom):
    """theta_i: the part's own path from the junction to the plate under it, C/W, with its pieces."""
    spec = PARTS[ref]
    th = spec["theta"][0]
    stack = geom["stackup"]
    g = geom["parts"][ref]
    if spec["method"] == "ep":
        ep = g["ep"]
        a_pad = ep["w_mm"] * ep["l_mm"]
        extra = ep["fcu_fill_local_mm2"].get(str(T20.LOCAL_R_MM[-1]), 0.0) + ep["track_area_mm2"]
        g_top = T20.top_copper_conductance(stack, a_pad, extra)
        r_via = [T20.via_resistance(T20.depth_to(stack, "In1.Cu"), v["drill_mm"] * 1e-3) for v in ep["vias"]]
        g_via = sum(1.0 / r for r in r_via)
        r_leads = 1.0 / (g_top + g_via)
        return dict(method="ep", theta_pkg_C_W=th, r_leads_C_W=r_leads, total_C_W=th + r_leads, n_vias=len(ep["vias"]),
                    r_via_each_C_W=(r_via[0] if r_via else None), r_top_C_W=1.0 / g_top, ep_pad_mm2=a_pad,
                    note=f"theta JC {th} C/W + the {a_pad:.1f} mm^2 pad through the prepreg and its F.Cu copper in parallel "
                         f"with {len(ep['vias'])} GND vias to L2")
    if spec["method"] == "lead":
        res = T20.lead_conductances(dict(stackup=stack, u39=dict(pads=g["pads"])))
        r_gnd = res["2"]["R_C_W"]
        return dict(method="lead", theta_pkg_C_W=th, r_leads_C_W=r_gnd, total_C_W=th + r_gnd, leads=res,
                    note=f"theta JB {th} C/W + the GND lead (pin 2) to L2: {r_gnd} C/W")
    return dict(method="corr", theta_pkg_C_W=th, r_leads_C_W=None, total_C_W=None,
                note=f"theta JA {th} C/W of a JEDEC board less that board's plate resistance for this body")


def jedec_plate_resistance(ref, h):
    kt = T20.K_CU * sum(T20.JEDEC_HIGHK["plane_um"]) * 1e-6
    b = math.sqrt(T20.JEDEC_HIGHK["w_mm"] * T20.JEDEC_HIGHK["l_mm"] * 1e-6 / math.pi)
    return T20.plate_resistance(kt, h, body_radius_m(ref), b)


class Plate:
    """One plate (a copper case, a film coefficient): the per-source spreading resistance and the couplings."""

    def __init__(self, geom, case, h):
        self.geom, self.h = geom, h
        self.b, cases = copper_cases(geom)
        self.kt = cases[case]["kt"]
        self.t_um = cases[case]["t_um"]
        self.area = geom["board_area_mm2"] * 1e-6
        self.avg = 1.0 / (2.0 * h * self.area)                    # C/W, the average rise per watt
        self.r_plane = {ref: T20.plate_resistance(self.kt, h, body_radius_m(ref), self.b) for ref in PARTS}
        self.pkg = {}
        for ref, spec in PARTS.items():
            p = package_to_plate(ref, geom)
            if spec["method"] == "corr":
                p["jedec_plane_C_W"] = jedec_plate_resistance(ref, h)
                p["total_C_W"] = spec["theta"][0] - p["jedec_plane_C_W"]
            self.pkg[ref] = p
        self._z = {}

    def dist_m(self, i, j):
        gi, gj = self.geom["parts"][i], self.geom["parts"][j]
        return math.hypot(gi["x_mm"] - gj["x_mm"], gi["y_mm"] - gj["y_mm"]) * 1e-3

    def z(self, i, j):
        """Plate temperature at part i per watt at part j, above the plate average (C/W)."""
        key = (i, j)
        if key not in self._z:
            r = max(self.dist_m(i, j), body_radius_m(j))
            self._z[key] = T20.plate_coupling(self.kt, self.h, r, self.b)
        return self._z[key]

    def solve(self, p, p_total, ta):
        """Plate and junction temperatures of every part: ({ref: dict})."""
        res = {}
        for i in PARTS:
            plate = ta + p_total * self.avg + sum(p[j] * self.z(i, j) for j in PARTS if j != i) \
                + p[i] * (self.r_plane[i] - self.avg)
            tj = plate + p[i] * self.pkg[i]["total_C_W"]
            res[i] = dict(p_w=p[i], t_plate_c=plate, tj_c=tj, rise_avg_c=p_total * self.avg,
                          rise_neighbours_c=sum(p[j] * self.z(i, j) for j in PARTS if j != i),
                          rise_spreading_c=p[i] * (self.r_plane[i] - self.avg),
                          rise_package_c=p[i] * self.pkg[i]["total_C_W"])
        return res

    def board_rise(self, p, p_total, x_mm, y_mm):
        """Rise of the plate at a point of the board above the ambient, C (what step 5 reads for any part): the average
        plus every hot part's coupling at its distance (not less than its radius)."""
        t = p_total * self.avg
        for j in PARTS:
            gj = self.geom["parts"][j]
            r = max(math.hypot(gj["x_mm"] - x_mm, gj["y_mm"] - y_mm) * 1e-3, body_radius_m(j))
            t += p[j] * T20.plate_coupling(self.kt, self.h, r, self.b)
        return t


def pa_with_current(pw, i_ma):
    """Powers with the PA at i_ma: the PA, U22 (the extra current across its drop) and the 5V6 buck (its loss at its
    efficiency) change; the extra input power is the board's extra heat."""
    loads, regs = _loads(), _regs()
    d_i = (i_ma - pw["pa_floor_ma"]) / 1000.0
    p = dict(pw["p_w"])
    p["U14"] += pw["pa_v"] * d_i
    ri = regs["U22"]
    p["U22"] += (ri["vin_v"][pw["which"]] - pw["pa_v"]) * d_i
    eff = loads["budget"]["with_floor"]["max"]["buck_eff"]["5V6"]
    v56 = loads["rails"]["5V6"]["vout_v"]
    p["U19"] += v56 * d_i * (1.0 / eff - 1.0)
    return p, pw["total_w"] + v56 * d_i / eff


# ---------------------------------------------------------------- the model
def compute(geom):
    bad = check_expected()
    assert not bad, bad
    pws = part_powers()
    pws["typ"]["which"], pws["max"]["which"] = "typ", "max"
    out = dict(
        step="ana-01 step 4", method=__doc__.split("Method:")[1].split("Run:")[0].strip(),
        inputs=dict(geom=str(GEOM.relative_to(ROOT)), board_area_mm2=geom["board_area_mm2"], board_bbox_mm=geom["board_bbox_mm"],
                    h_main=H_MAIN, h_sens=list(H_SENS), p_rf_w=P_RF_W, tx_power_min_dbm=_limits.value(B.LIM, "tx_power_min_dbm"),
                    ambient_c=T_AMB, k_cu=T20.K_CU, k_fr4=T20.K_FR4, via_plating_um=T20.T_PLATING * 1e6),
        parts={ref: dict(name=s["name"], method=s["method"], theta=list(s["theta"]), tj_limit=list(s["tj_limit"]),
                         body_mm=list(s["body_mm"]), x_mm=geom["parts"][ref]["x_mm"], y_mm=geom["parts"][ref]["y_mm"])
               for ref, s in PARTS.items()},
        powers={k: dict(p_w={r: round(v, 4) for r, v in x["p_w"].items()}, why=x["why"], total_w=round(x["total_w"], 3),
                        p12_w=x["p12_w"], rest_w=round(x["rest_w"], 3), pa_floor_ma=x["pa_floor_ma"], pa_v=round(x["pa_v"], 3))
                for k, x in pws.items()},
        cases={})
    runs = (("typ", "typ", "typ", H_MAIN), ("worst", "max", "worst", H_MAIN),
            ("worst_h7", "max", "worst", H_SENS[0]), ("worst_h15", "max", "worst", H_SENS[1]))
    for name, pk, cu, h in runs:
        pl = Plate(geom, cu, h)
        pw = pws[pk]
        rec = dict(copper=cu, copper_t_um=pl.t_um, h=h, board_avg_rise_c=round(pw["total_w"] * pl.avg, 1),
                   board_total_w=round(pw["total_w"], 3), by_ambient={}, packages={r: {k: v for k, v in x.items() if k != "leads"}
                                                                                  for r, x in pl.pkg.items()},
                   r_plane_c_w={r: round(v, 2) for r, v in pl.r_plane.items()})
        for aname, ta in T_AMB.items():
            sol = pl.solve(pw["p_w"], pw["total_w"], ta)
            rec["by_ambient"][aname] = {r: dict(p_w=round(v["p_w"], 4), t_plate_c=round(v["t_plate_c"], 1), tj_c=round(v["tj_c"], 1),
                                                margin_c=round(PARTS[r]["tj_limit"][0] - v["tj_c"], 1),
                                                rise_avg_c=round(v["rise_avg_c"], 1), rise_neighbours_c=round(v["rise_neighbours_c"], 1),
                                                rise_spreading_c=round(v["rise_spreading_c"], 1),
                                                rise_package_c=round(v["rise_package_c"], 1))
                                        for r, v in sol.items()}
        out["cases"][name] = rec
    # the cooling the requirement implies, and the highest still-air ambient (worst case)
    out["cooling"] = cooling(geom, pws["max"])
    out["pa_current_limit_ma"] = pa_current_limit(geom, pws["max"])
    cold = Plate(geom, "worst", H_MAIN)
    sol0 = cold.solve(pws["max"]["p_w"], pws["max"]["total_w"], B.T_COLD)
    out["cold_ambient"] = {r: round(v["tj_c"], 1) for r, v in sol0.items()}
    out["board_rise"] = {k: dict(avg_c=round(pws[pk]["total_w"] * Plate(geom, cu, H_MAIN).avg, 1))
                         for k, pk, cu in (("typ", "typ", "typ"), ("worst", "max", "worst"))}
    return out


def tj_at_h(geom, pw, h, ta, case="worst"):
    pl = Plate(geom, case, h)
    return pl.solve(pw["p_w"], pw["total_w"], ta)


def cooling(geom, pw):
    """Per part: the film coefficient at which Tj = its limit at the required ambient, and the highest ambient in still
    air (h = 10)."""
    res = {}
    sol_main = tj_at_h(geom, pw, H_MAIN, T_AMB["required"])
    h_hi = 5000.0
    sol_hi = tj_at_h(geom, pw, h_hi, T_AMB["required"])
    for ref, spec in PARTS.items():
        lim = spec["tj_limit"][0]
        rise = sol_main[ref]["tj_c"] - T_AMB["required"]
        rec = dict(limit_c=lim, tj_still_air_c=round(sol_main[ref]["tj_c"], 1), ta_max_c=round(lim - rise, 1),
                   ok_still_air=sol_main[ref]["tj_c"] <= lim)
        if sol_main[ref]["tj_c"] <= lim:
            rec["h_required"] = None
        elif sol_hi[ref]["tj_c"] > lim:
            rec["h_required"] = "not reachable"
            rec["tj_at_h5000_c"] = round(sol_hi[ref]["tj_c"], 1)
        else:
            lo, hi = H_MAIN, h_hi
            for _ in range(40):
                mid = math.sqrt(lo * hi)
                if tj_at_h(geom, pw, mid, T_AMB["required"])[ref]["tj_c"] > lim:
                    lo = mid
                else:
                    hi = mid
            rec["h_required"] = round(hi, 1)
        res[ref] = rec
    return res


def pa_current_limit(geom, pw):
    pl = Plate(geom, "worst", H_MAIN)
    lim = PARTS["U14"]["tj_limit"][0]

    def tj(i_ma):
        p, tot = pa_with_current(pw, i_ma)
        return pl.solve(p, tot, T_AMB["required"])["U14"]["tj_c"]

    lo, hi = 0.0, 3000.0
    if tj(hi) < lim:
        return dict(limit_ma=None, note="not reached below 3 A")
    for _ in range(50):
        mid = (lo + hi) / 2
        if tj(mid) > lim:
            hi = mid
        else:
            lo = mid
    return dict(limit_ma=round(hi, 0), floor_ma=pw["pa_floor_ma"], tj_at_floor_c=round(tj(pw["pa_floor_ma"]), 1),
                limit_c=lim, ambient_c=T_AMB["required"], sensitivity_c_per_100ma=round(tj(pw["pa_floor_ma"] + 100) - tj(pw["pa_floor_ma"]), 1))


def check(res):
    assert not check_expected()
    for k, x in res["powers"].items():
        assert x["rest_w"] >= 0, (k, "the listed parts dissipate more than the board")
    for name, c in res["cases"].items():
        for aname, parts in c["by_ambient"].items():
            for r, v in parts.items():
                assert v["tj_c"] >= T_AMB[aname] - 1e-9, (name, r)
    assert res["cases"]["worst"]["by_ambient"]["required"]["U14"]["tj_c"] >= res["cases"]["typ"]["by_ambient"]["required"]["U14"]["tj_c"]
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--geom", action="store_true", help="read the board with pcbnew (sim/thermal_geom.json)")
    ap.add_argument("--check", action="store_true", help="fail when sim/thermal.json is not what this run computes")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args(argv)
    if args.geom:
        GEOM.parent.mkdir(parents=True, exist_ok=True)
        GEOM.write_text(json.dumps(read_geometry(), indent=1, sort_keys=True) + "\n")
        print(f"wrote {GEOM.relative_to(ROOT)}")
        return 0
    res = compute(json.loads(GEOM.read_text()))
    text = json.dumps(res, indent=1, sort_keys=True, default=str) + "\n"
    if args.check:
        check(res)
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run without --check")
            return 1
        print(f"{OUT.relative_to(ROOT)} up to date; thermal: check ok")
    else:
        OUT.write_text(text)
        print(f"wrote {OUT.relative_to(ROOT)}")
    if args.show:
        show(res)
    return 0


def show(res):
    for k, x in res["powers"].items():
        print(f"{k}: board {x['total_w']} W (12 V input {x['p12_w']} W less {res['inputs']['p_rf_w'] * 1e3:.0f} mW RF), "
              f"listed {round(sum(x['p_w'].values()), 3)} W, rest {x['rest_w']} W; " +
              ", ".join(f"{r} {v:.3f}" for r, v in x["p_w"].items()))
    for name, c in res["cases"].items():
        print(f"case {name}: copper {c['copper']} ({c['copper_t_um']} um), h {c['h']}, board average rise {c['board_avg_rise_c']} C")
        for aname, parts in c["by_ambient"].items():
            print(f"  ambient {aname} {T_AMB[aname]} C: " + "; ".join(
                f"{r} {v['tj_c']:.0f} C ({v['margin_c']:+.0f})" for r, v in parts.items()))
    print("cooling at 70 C:")
    for r, v in res["cooling"].items():
        print(f"  {r} limit {v['limit_c']}: Tj still air {v['tj_still_air_c']} Ta max {v['ta_max_c']} h_req {v['h_required']}")
    print("PA current limit:", res["pa_current_limit_ma"])
    print("cold ambient Tj:", res["cold_ambient"])


if __name__ == "__main__":
    sys.exit(main())
