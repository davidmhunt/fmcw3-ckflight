"""par-15 step 2: the 2-RX power budget with the AD9238-65 at 40 MSPS in place of the LTC2292 (U8).

Reuses analysis 12 (par-11): the consumer walk of consumers.py (sim/consumers.json), the current table of
currents.py and the buck limits of loads.py. "today" is the analysis 12 table of the 2-RX board as it is. The
AD9238 variant changes only the rows below; every other consumer row is the same row of currents.py.

  removed  U8 LTC2292 VDD on 3V0 (78 / 95 mA) and OVDD on 3V3D (8.98 / 31.68 mA); R91 + R92 MODE divider on
           3V0 (0.20 mA). R20 and R93 (0 ohm SENSE straps) and the VCM capacitors carry no DC current.
  added    U8 AD9238 AVDD on 3V0, DRVDD on 3V3D; the new VCM bias divider on 3V0, read from step 4
           (sim/adc_input.json "vcm_bias": its proposal is one 1 k / 1 k divider per channel, as the 1-RX R990/R991,
           3.0 mA typ and bound); without that file, the step 2 stand-in (1.5 mA shared typ, 3.0 mA bound).
           The AD9238 logic inputs leak +-10 uA (adi-ad9238-datasheet p.6) and are not added.

AD9238 numbers (adi-ad9238-datasheet; PDF page = the printed "Page N of 46"):
  AVDD typ   p.13 Fig. 26, AVDD power vs sample rate, AD9238-65 curve at 40 MSPS: 575 mW, READ FROM THE GRAPH
             (600 dpi render of the page, gridlines 500/600 mW, +-5 mW); / 3.0 V = 191.7 mA. The -65 grade keeps
             its 65 MSPS bias at 40 MSPS, so it draws more than the -40 grade (about 335 mW there).
  AVDD bound p.4 sine-wave input power 698 mW max (-65 grade, 65 MSPS, AVDD 3 V, DRVDD 2.5 V, ~5 pF per
             output) / 3.0 V = 232.7 mA. It counts the DRVDD share too (as analysis 12 did for the AD9237),
             so it is high; IAVDD typ on p.4 is 200 mA at 65 MSPS.
  DRVDD typ  p.4 IDRVDD 14 mA typ (-65, 65 MSPS, 2.5 V, ~5 pF) scaled by 40/65 and 3.3/2.5 = 11.4 mA.
  DRVDD bound p.18 IDRVDD = VDRVDD x CLOAD x fCLOCK x N, every output toggling every clock:
             A2: 24 data + OTR_A + OTR_B = 26 outputs at 40 MHz;
             A1: 12 data + OTR on one port at 80 MHz (the multiplexed data rate is twice the sample rate, p.19)
             with the other port's OEB high: 13 x 80 = 26 x 40, the same product.
             CLOAD per output: sim/route.json key "cload_pf_per_output" when step 3 has written it, else 5 pF
             (the directive's stand-in). A 10 pF line (analysis 12's C_LOAD for the LTC2292 row) is shown too.

Buck efficiency (ti-lmr51420-datasheet p.7, VIN 12 V, FPWM curves, READ FROM THE GRAPHS; the PFM variant is
higher at light load, so FPWM is the lower figure):
  3V8  typ Fig. 7-1 (3.3 V out, 500 kHz), bound Fig. 7-3 (3.3 V out, 1.1 MHz); the sheet has no 3.8 V curve.
  5V6  Fig. 7-2 (5 V out, 1.1 MHz) for both; the sheet has no 5.6 V curve and no 500 kHz 5 V curve.
  1V0  no 1 V curve: the loss of the 3.3 V curve at the same current, Ploss = 3.3 I (1/eta - 1), is kept and
       applied to 1.008 V out (eta = Pout / (Pout + Ploss)); an estimate, stated as such.
The 12 V input is the three bucks plus the direct 12 V loads the netlist shows (U21 TPS7A4901 to /10V with
U7 TLV172 and the R306/R307 divider; R25 + LED D3). Analysis 12 counted the bucks only.

Run: ./run python3 analysis/16_adc_2rx/power.py [--check] [--show] [--jlc]   (writes sim/power.json)
  --jlc  re-reads the stock of the U39 options from the cached JLC parts database (parts/check_jlc.py);
         the numbers in OPTIONS are the 2026-12-02 read.
"""
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R12 = ROOT / "analysis" / "12_rail_loads"
sys.path.insert(0, str(R12))
import currents  # noqa: E402  (analysis 12 current table)
import loads  # noqa: E402     (analysis 12 buck limits and ripple)

OUT = HERE / "sim" / "power.json"
ROUTE = HERE / "sim" / "route.json"
ADC_INPUT = HERE / "sim" / "adc_input.json"   # step 4: the VCM bias divider (vcm_bias)
DS = "adi-ad9238-datasheet"
LTC = "adi-ltc2293-2292-2291-datasheet"
LP = "ti-lp5907-datasheet"
TLV = "ti-tlv755p-datasheet"
RT = "richtek-rt9013-datasheet"      # user-saved 2026-12-02, sha256 pinned (commit 3ab2991); PDF page = printed page
LMR = "ti-lmr51420-datasheet"

F_S = 40.0                       # MHz, Y2 40.000 MHz (currents.F_ADC)
V_3V8 = loads.vout("3V8")        # 3.809 V, R34/R35 divider and 0.6 V reference
V_AVDD = 3.0
V_DRVDD = 3.3                    # DRVDD on /3V3D (U25)
FIG26_MW = 575.0                 # p.13 Fig. 26, -65 curve at 40 MSPS (graph read)
SINE_MAX_MW = 698.0              # p.4, -65 sine-wave input power max
IDRVDD_P4 = 14.0                 # mA, p.4, -65 at 65 MSPS, 2.5 V
N_OUT = 26                       # outputs toggling at 40 MHz (A2), or 13 at 80 MHz (A1)
C_DEFAULT_PF = 5.0
C_SENS_PF = 10.0
VCM_R_K = 2.0                    # kohm, 1 k + 1 k divider from AVDD
TA = (25.0, 85.0)

THETA = {"LP5907": (193.4, LP, 5, "RthetaJA DBV (SOT-23) 193.4 C/W"),
         "TLV755P": (231.1, TLV, 5, "RthetaJA DBV (SOT-23-5) 231.1 C/W, JEDEC board (100.8 C/W on the TI EVM)"),
         "RT9013": (250.0, RT, 3, "SOT-23-5 thetaJA 250 C/W, JEDEC 51-3 low-conductivity board (Note 2)"),
         "AD9238": (54.0, DS, 7, "64-lead LQFP thetaJA 54 C/W, 4-layer board, still air"),
         "LTC2292": (20.0, LTC, 2, "TJMAX 125 C, thetaJA 20 C/W (QFN-64, exposed pad)")}
TJ_LIMIT = {"LP5907": (125.0, LP, 4, "operating junction temperature -40 to 125 C"),
            "TLV755P": (125.0, TLV, 5, "operating range TJ -40 to 125 C"),
            "RT9013": (125.0, RT, 3, "recommended operating junction temperature -40 to 125 C (150 C absolute maximum)"),
            "AD9238": (150.0, DS, 7, "junction temperature 150 C (absolute maximum); ambient -40 to 85 C"),
            "LTC2292": (125.0, LTC, 2, "TJMAX 125 C")}

# Graph reads of ti-lmr51420-datasheet p.7, FPWM VIN = 12 V curves: (load A, efficiency)
EFF = {
    "fig7-1": [(0.1, 0.846), (0.2, 0.904), (0.5, 0.935), (1.0, 0.925), (2.0, 0.895)],   # 3.3 V, 500 kHz
    "fig7-3": [(0.1, 0.783), (0.2, 0.866), (0.5, 0.910), (1.0, 0.905), (2.0, 0.870)],   # 3.3 V, 1.1 MHz
    "fig7-2": [(0.1, 0.838), (0.2, 0.900), (0.5, 0.931), (1.0, 0.929), (2.0, 0.902)],   # 5 V, 1.1 MHz
}
EFF_SRC = {"fig7-1": "Fig. 7-1, 3.3 V out, 500 kHz", "fig7-3": "Fig. 7-3, 3.3 V out, 1.1 MHz",
           "fig7-2": "Fig. 7-2, 5 V out, 1.1 MHz"}
EFF_USE = {"3V8": {"typ": "fig7-1", "max": "fig7-3"}, "5V6": {"typ": "fig7-2", "max": "fig7-2"},
           "1V0": {"typ": "fig7-1", "max": "fig7-3"}}
VIN = loads.VIN

# Direct 12 V loads (same today and with the AD9238); mA at 12 V.
V10 = 1.185 * (1 + 15.0 / 2.0)   # U21 TPS7A4901: VFB 1.185 V (ti-tps7a49-datasheet p.6), R306 15k / R307 2k
DIRECT_12V = [
    dict(ref="R25", part="R25 1k + LED D3 on /power/12V", how="computed",
         typ=round(VIN - currents.VF_TYP, 2), max=round(VIN - currents.VF_MIN, 2),
         src=[list(s) for s in currents.LED_SRC], why="(12 V - Vf) / 1 k, Vf 2.1 V typ, 1.8 V for the max"),
    dict(ref="U7", part="U7 TLV172 on /10V (through U21)", how="datasheet", typ=1.6, max=2.3,
         src=[["ti-tlv172-datasheet", 9, "IQ 1.6 typ / 2.3 max mA per amplifier, -40 to 125 C"]],
         why="U21 passes its load to 12 V one for one"),
    dict(ref="R306", part="R306 15k + R307 2k, U21 feedback divider", how="computed",
         typ=round(V10 / 17.0, 3), max=round(V10 / 17.0, 3),
         src=[["ti-tps7a49-datasheet", 6, "VFB 1.185 V"]], why=f"{V10:.2f} V / 17 k"),
    dict(ref="U21", part="U21 TPS7A4901 ground current", how="datasheet", typ=0.049, max=0.8,
         src=[["ti-tps7a49-datasheet", 6, "IGND 49 uA typ at 0 mA, 800 uA at 100 mA (the max used here)"]],
         why="its load is about 3 mA; the 100 mA row bounds it"),
]

RATING = {
    "U39": dict(mA=250.0, src=[[LP, 4, "IOUT 0 to 250 mA (recommended operating)"],
                               [LP, 5, "ISC short-circuit current limit 250 mA min, 500 typ, TA 25 C"]]),
    "U25": dict(mA=2000.0, src=[["st-ld39200-datasheet", 1, "2 A guaranteed output current"]]),
    "U18": dict(mA=loads.DC_LIMIT_A * 1000, peak_mA=loads.PEAK_LIMIT_A * 1000,
                src=[["coilank-aps1040m330a-datasheet", 6, "APS0650M330A Irms 2.32 A, Isat 3.53 A: DC <= 2/3 Irms "
                      "= 1.547 A, peak <= 0.6 Isat = 2.118 A (analysis 12 loads.py pass marks)"],
                     [LMR, 1, "LMR51420 2 A converter"]]),
    "12V": dict(mA=4000.0, src=[["tdk-mpz2012s101a-datasheet", 1, "FB11 MPZ2012S101AT000 rated current 4 A "
                                 "(the bead every 12 V load passes, CON2 to /power/12V)"]]),
}

# U39 options. JLC numbers: parts/cache/jlcpcb (bouni kicad-jlcpcb-tools database), read 2026-12-02; no JLC
# Basic or Preferred LDO fits (the library has 6 Basic and 3 Preferred LDOs: XC6206 200 mA SOT-23-3, AMS1117
# 1.1 V dropout against 0.81 V of headroom from 3V8, HT75xx 100 mA, 78xx; none is a 3.0 or 3.3 V, 500 mA,
# low-noise SOT-23-5). Need for 3 boards: 3 (one U39 per board).
NEED = 3
# RT9013 from the user-saved datasheet (richtek-rt9013-datasheet, DS9013-10 April 2011; 13 pages, PDF page = printed
# page). Read 2026-12-02: pinout p.2, ratings and thetaJA p.3, noise p.3, PSRR p.4 and the graph on p.7, dropout and
# current limit p.3, thermal formulas p.9.
RT_NOISE = ("p.3: 30 uVrms at VOUT 1.5 V, COUT 1 uF, IOUT 0 mA; bandwidth not stated; no 3.0 V or 3.3 V figure "
            "(not comparable to the LP5907's 6.5 uVrms in 10 Hz to 100 kHz)")
RT_PSRR = {"100 Hz": 50, "1 kHz": 52, "10 kHz": 50, "100 kHz": 38}
RT_PSRR_NOTE = ("p.4: -50 dB at 10 kHz, IOUT 100 mA (table); 100 Hz, 1 kHz and 100 kHz READ FROM THE p.7 GRAPH "
                "(VIN 2.5 to 2.6 V, 1.5 V out, 100 mA curve, +-3 dB)")
RT_SRC = [[RT, 2, "SOT-23-5 pinout VIN 1, GND 2, EN 3, NC 4, VOUT 5 (the LP5907 SOT-23 pinout; pin 4 is NC, not BP)"],
          [RT, 3, "500 mA; ILIM 0.5 min / 0.6 typ A; dropout 250 mV typ, 400 mV max at 500 mA; noise 30 uVrms "
                  "(VOUT 1.5 V, 0 mA); thetaJA SOT-23-5 250 C/W; Tj 125 C recommended, 150 C absolute"],
          [RT, 4, "PSRR -50 dB at 100 mA, 10 kHz"], [RT, 7, "PSRR graph (read from a graph)"],
          ["jlc", "C130823 / C47773", "JLC listing: stock and package only"]]
RT_PIN = ("confirmed on the datasheet (p.2): SOT-23-5 VIN 1, GND 2, EN 3, NC 4, VOUT 5 equals the LP5907 pinout "
          "(IN 1, GND 2, EN 3, NC 4, OUT 5); EN is CMOS and must not float, as U39 pin 3 is tied to 3V8")
OPTIONS = [
    dict(key="keep", label="keep the LP5907-3.0", mpn="LP5907MFX-3.0/NOPB", lcsc="C475492", library="Extended",
         stock=23808, vout=3.0, rating_mA=250.0, family="LP5907", pin_compatible=True, datasheet=LP,
         noise_uV=6.5, noise_note="IOUT 250 mA, 10 Hz to 100 kHz",
         psrr_db={"100 Hz": 90, "1 kHz": 82, "10 kHz": 65, "100 kHz": 60}, psrr_note="IOUT 20 mA",
         src=[[LP, 3, "SOT-23 pinout IN 1, GND 2, EN 3, NC 4, OUT 5"], [LP, 4, "IOUT 250 mA max"],
              [LP, 5, "noise 6.5 uVrms at 250 mA; PSRR 90/82/65/60 dB at 100 Hz/1/10/100 kHz; VDO 250 mV max at "
                      "250 mA (SOT-23); ISC 250 mA min; RthetaJA 193.4 C/W"]]),
    dict(key="tlv75530", label="TLV75530PDBVR, 3.0 V 500 mA", mpn="TLV75530PDBVR", lcsc="C507268",
         library="Extended", stock=6262, vout=3.0, rating_mA=500.0, family="TLV755P", pin_compatible=True,
         datasheet=TLV, noise_uV=71.5, noise_note="at VOUT 1.2 V, 50 mA, 10 Hz to 100 kHz (no 3.0 V figure; "
                                                   "an LDO without a noise-reduction pin is noisier at a higher VOUT)",
         psrr_db={"1 kHz": 52, "100 kHz": 46, "1 MHz": 52}, psrr_note="VIN = VOUT + 1 V, IOUT 50 mA",
         src=[[TLV, 3, "DBV pinout IN 1, GND 2, EN 3, NC 4, OUT 5 (the LP5907 SOT-23 pinout)"],
              [TLV, 4, "IOUT 500 mA max"],
              [TLV, 5, "ICL 560 min / 720 typ mA; RthetaJA DBV 231.1 C/W (JEDEC)"],
              [TLV, 6, "VDO 325 mV max at 500 mA (2.5 V <= VOUT < 3.3 V); PSRR 52/46/52 dB at 1 kHz/100 kHz/1 MHz; "
                       "noise 71.5 uVrms at 1.2 V"]]),
    dict(key="rt9013_30", label="RT9013-30GB, 3.0 V 500 mA", mpn="RT9013-30GB(Z00)", lcsc="C130823",
         library="Extended", stock=9250, vout=3.0, rating_mA=500.0, family="RT9013", pin_compatible=True,
         datasheet=RT, noise_uV=30.0, noise_note=RT_NOISE, psrr_db=RT_PSRR, psrr_note=RT_PSRR_NOTE,
         src=RT_SRC, pin_note=RT_PIN),
    dict(key="me6211_30", label="ME6211C30M5G-N, 3.0 V 500 mA", mpn="ME6211C30M5G-N", lcsc="C403651",
         library="Extended", stock=13743, vout=3.0, rating_mA=500.0, family="ME6211", pin_compatible=None,
         datasheet="microne-me6211-datasheet", noise_uV=50.0, noise_note="JLC listing (datasheet pending)",
         psrr_db={"1 kHz": 70}, psrr_note="JLC listing (datasheet pending)",
         src=[["jlc", "C403651", "JLC listing: 500 mA, 100 mV at 100 mA, 50 uVrms, 70 dB at 1 kHz, SOT-23-5"]],
         pin_note="pinout to confirm on the datasheet (microne-me6211-datasheet, user-fetch)"),
    dict(key="lp5907_33", label="AVDD at 3.3 V: LP5907MFX-3.3", mpn="LP5907MFX-3.3/NOPB", lcsc="C80670",
         library="Extended", stock=1984, vout=3.3, rating_mA=250.0, family="LP5907", pin_compatible=True,
         datasheet=LP, noise_uV=6.5, noise_note="IOUT 250 mA (same sheet; the -3.3 option)",
         psrr_db={"100 Hz": 90, "1 kHz": 82, "10 kHz": 65, "100 kHz": 60}, psrr_note="IOUT 20 mA",
         src=[[LP, 4, "IOUT 250 mA max"], [LP, 5, "as the -3.0"]]),
    dict(key="tlv75533", label="AVDD at 3.3 V: TLV75533PDBVR", mpn="TLV75533PDBVR", lcsc="C404027",
         library="Extended", stock=60707, vout=3.3, rating_mA=500.0, family="TLV755P", pin_compatible=True,
         datasheet=TLV, noise_uV=71.5, noise_note="at VOUT 1.2 V (no 3.3 V figure)",
         psrr_db={"1 kHz": 52, "100 kHz": 46, "1 MHz": 52}, psrr_note="IOUT 50 mA",
         src=[[TLV, 3, "pinout as the LP5907"], [TLV, 6, "VDO 238 mV max at 500 mA (3.3 V <= VOUT < 5 V)"]]),
    dict(key="rt9013_33", label="AVDD at 3.3 V: RT9013-33GB", mpn="RT9013-33GB", lcsc="C47773",
         library="Extended", stock=291613, vout=3.3, rating_mA=500.0, family="RT9013", pin_compatible=True,
         datasheet=RT, noise_uV=30.0, noise_note=RT_NOISE, psrr_db=RT_PSRR, psrr_note=RT_PSRR_NOTE,
         src=RT_SRC, pin_note=RT_PIN),
]

# Logic-level limits of the AD9238 inputs (OEB, DFS, CLK, DCS, MUX_SELECT, SHARED_REF, PDWN): -0.3 V to
# AVDD + 0.3 V (adi-ad9238-datasheet p.7). The drivers on the 2-RX board: /ADC_CLK from U6 PL133-37 (VDD from
# 3V3D through FB1, 33 ohm R15), OEB/PDWN from U30 bank I/O on VCCO = 3V3D. Their high level reaches the rail.
TOL_LDO = 0.02                   # ti-lp5907-datasheet p.5, output tolerance +-2 %
TOL_3V3D = 0.02                  # st-ld39200-datasheet p.1, 2 % over temperature
V_3V3D = 3.3


def interp_eff(curve, i_a):
    pts = EFF[curve]
    if i_a <= pts[0][0]:
        return pts[0][1]
    if i_a >= pts[-1][0]:
        return pts[-1][1]
    for (i0, e0), (i1, e1) in zip(pts, pts[1:]):
        if i0 <= i_a <= i1:
            t = (math.log10(i_a) - math.log10(i0)) / (math.log10(i1) - math.log10(i0))
            return e0 + t * (e1 - e0)


def eff(rail, which, i_a):
    curve = EFF_USE[rail][which]
    e = interp_eff(curve, i_a)
    if rail == "1V0":
        v = loads.vout("1V0")
        ploss = 3.3 * i_a * (1 / e - 1)
        return v * i_a / (v * i_a + ploss) if i_a > 0 else e
    return e


def cload():
    if ROUTE.is_file():
        d = json.loads(ROUTE.read_text())
        if d.get("cload_pf_per_output"):
            return float(d["cload_pf_per_output"]), "step 3 routed load (sim/route.json cload_pf_per_output)"
    return C_DEFAULT_PF, "5 pF per output, the directive's stand-in until step 3 gives the routed load"


def vcm_bias():
    """The VCM bias divider from step 4 (sim/adc_input.json "vcm_bias"), else the step 2 stand-in.

    Returns (count, total kohm per divider, source text)."""
    if ADC_INPUT.is_file():
        b = json.loads(ADC_INPUT.read_text()).get("vcm_bias")
        if b:
            return (int(b["count"]), (b["r_top_ohm"] + b["r_bot_ohm"]) / 1000.0,
                    f"step 4 proposal (sim/adc_input.json vcm_bias): {b['scheme']}, {b['count']} x "
                    f"{b['r_top_ohm'] / 1000:g} k / {b['r_bot_ohm'] / 1000:g} k from 3V0")
    return None, VCM_R_K, "step 2 stand-in: 1 k + 1 k, one shared (typ) or one per channel (bound)"


def drvdd_bound(c_pf):
    return round(V_DRVDD * c_pf * 1e-12 * F_S * 1e6 * N_OUT * 1e3, 2)


def ad9238_rows(c_pf, c_src):
    av_typ, av_max = round(FIG26_MW / V_AVDD, 1), round(SINE_MAX_MW / V_AVDD, 1)
    drv_typ = round(IDRVDD_P4 * F_S / 65.0 * V_DRVDD / 2.5, 2)
    return [
        dict(rail="3V8", ref="U8", path=["3V8", "U39"], role="ic", how="graph", typ=av_typ, max=av_max,
             part="AD9238BSTZ-65 AVDD at 40 MSPS (both channels)",
             src=[[DS, 13, f"Fig. 26 AVDD power vs FS, -65 curve at 40 MSPS: {FIG26_MW:g} mW, read from the graph"],
                  [DS, 4, "sine-wave input power 640 typ / 698 max mW (-65, 65 MSPS, AVDD 3 V, DRVDD 2.5 V); "
                          "IAVDD 200 mA typ"]],
             why=f"typ {FIG26_MW:g} mW / 3.0 V (graph read); bound 698 mW / 3.0 V (includes the DRVDD share)",
             note="read from a graph"),
        dict(rail="3V8", ref="U8", path=["3V8", "U25"], role="ic", how="computed", typ=drv_typ,
             max=drvdd_bound(c_pf), part=f"AD9238 DRVDD on 3V3D, {N_OUT} outputs x 40 MHz",
             src=[[DS, 4, "IDRVDD 14 mA typ (-65, 65 MSPS, DRVDD 2.5 V, ~5 pF per output)"],
                  [DS, 18, "IDRVDD = VDRVDD x CLOAD x fCLOCK x N"],
                  [DS, 19, "multiplexed data rate is two times the sample rate (A1)"]],
             why=f"typ 14 mA x 40/65 x 3.3/2.5; bound 3.3 V x {c_pf:g} pF x 40 MHz x {N_OUT} ({c_src}). "
                 f"A1: 13 outputs at 80 MHz, the same product",
             note=f"at {C_SENS_PF:g} pF the bound is {drvdd_bound(C_SENS_PF)} mA"),
        vcm_row(),
    ]


def vcm_row():
    n, rk, why = vcm_bias()
    if n is None:
        return dict(rail="3V8", ref="RVCM", path=["3V8", "U39"], role="divider", how="computed",
                    typ=round(V_AVDD / rk, 3), max=round(2 * V_AVDD / rk, 3),
                    part="new VCM bias divider 1 k + 1 k from 3V0 (step 4 sizes it)",
                    src=[], why="3.0 V / 2 k = 1.5 mA for one shared divider (typ); two dividers, one per channel, "
                                "3.0 mA (bound); refdes and values are step 4's", note="proposal")
    i = round(n * V_AVDD / rk, 3)
    return dict(rail="3V8", ref="RVCM", path=["3V8", "U39"], role="divider", how="computed", typ=i, max=i,
                part="new VCM bias divider(s) from 3V0 (step 4 proposal, analysis/16_adc_2rx/adc_input.py)",
                src=[[DS, 16, "VCMMIN = VREF/2, VCMMAX = (AVDD + VREF)/2; midsupply recommended"]],
                why=f"{n} x 3.0 V / {rk:g} k; {why}", note="proposal")


def vcm_count_k():
    n, rk, _ = vcm_bias()
    return (n, rk) if n is not None else (None, rk)


def boards(cons, c_pf, c_src):
    today, problems = currents.table("2rx", cons)
    assert not problems, problems
    u8 = [r for r in today if r["ref"] == "U8"]
    assert {tuple(r["path"]) for r in u8} == {("3V8", "U39"), ("3V8", "U25")}, u8
    assert any(r["ref"] == "R91" for r in today)
    ad = [r for r in today if r["ref"] not in ("U8", "R91")] + ad9238_rows(c_pf, c_src)
    return {"today": today, "ad9238": ad}


def total(rows, which, rail=None, path=None):
    return sum((r[which] or 0) for r in rows
               if (rail is None or r["rail"] == rail) and (path is None or r["path"] == path))


def budget(rows, vcc):
    out = {}
    for which in ("typ", "max"):
        u39 = total(rows, which, path=["3V8", "U39"])
        u39_gnd = total([r for r in rows if r["ref"] == "U39"], which, path=["3V8"])
        u25 = total(rows, which, path=["3V8", "U25"])
        rails = {"1V0": total(rows, which, rail="1V0") + vcc[which],
                 "3V8": total(rows, which, rail="3V8"), "5V6": total(rows, which, rail="5V6")}
        p_in, eff_used = {}, {}
        for rail, ma in rails.items():
            e = eff(rail, which, ma / 1000)
            eff_used[rail] = round(e, 4)
            p_in[rail] = loads.vout(rail) * ma / 1000 / e
        direct = sum(d[which] for d in DIRECT_12V)
        i12 = sum(p_in.values()) / VIN * 1000 + direct
        out[which] = dict(u39_out_mA=round(u39, 2), u39_in_mA=round(u39 + u39_gnd, 2), u25_out_mA=round(u25, 2),
                          rails_mA={k: round(v, 2) for k, v in rails.items()},
                          buck_eff=eff_used, buck_pin_W={k: round(v, 4) for k, v in p_in.items()},
                          direct_12v_mA=round(direct, 2), i12_mA=round(i12, 1),
                          p12_W=round(i12 * VIN / 1000, 3))
    rip = loads.ripple(V_3V8, loads.L_NOM_UH * (1 - loads.L_DROP), loads.FSW["500 kHz"]) * 1000
    out["max"]["u18_peak_mA"] = round(out["max"]["rails_mA"]["3V8"] + rip / 2, 1)
    out["ripple_3v8_pp_mA"] = round(rip, 1)
    return out


def margins(b):
    m = {}
    for which in ("typ", "max"):
        x = b[which]
        m[which] = {
            "U39": dict(load_mA=x["u39_out_mA"], rating_mA=RATING["U39"]["mA"],
                        margin_mA=round(RATING["U39"]["mA"] - x["u39_out_mA"], 1),
                        use_pct=round(100 * x["u39_out_mA"] / RATING["U39"]["mA"], 1)),
            "U25": dict(load_mA=x["u25_out_mA"], rating_mA=RATING["U25"]["mA"],
                        margin_mA=round(RATING["U25"]["mA"] - x["u25_out_mA"], 1),
                        use_pct=round(100 * x["u25_out_mA"] / RATING["U25"]["mA"], 1)),
            "U18": dict(load_mA=x["rails_mA"]["3V8"], rating_mA=round(RATING["U18"]["mA"], 1),
                        margin_mA=round(RATING["U18"]["mA"] - x["rails_mA"]["3V8"], 1),
                        use_pct=round(100 * x["rails_mA"]["3V8"] / RATING["U18"]["mA"], 1)),
            "12V": dict(load_mA=x["i12_mA"], rating_mA=RATING["12V"]["mA"],
                        margin_mA=round(RATING["12V"]["mA"] - x["i12_mA"], 1),
                        use_pct=round(100 * x["i12_mA"] / RATING["12V"]["mA"], 1)),
        }
    pk = b["max"]["u18_peak_mA"]
    m["max"]["U18"].update(peak_mA=pk, peak_limit_mA=round(RATING["U18"]["peak_mA"], 1),
                           peak_margin_mA=round(RATING["U18"]["peak_mA"] - pk, 1))
    return m


def ldo_thermal(i_out_mA, vout, family, ignd_mA=0.35):
    pd = (V_3V8 - vout) * i_out_mA / 1000 + V_3V8 * ignd_mA / 1000
    th = THETA.get(family)
    res = dict(pd_W=round(pd, 4))
    if th:
        lim = TJ_LIMIT[family][0]
        res.update(theta_C_W=th[0], tj_C={f"{ta:g}": round(ta + th[0] * pd, 1) for ta in TA}, tj_limit_C=lim)
        res["ok_85C"] = res["tj_C"]["85"] <= lim
    return res


def chip_thermal(pd_W, family):
    th, lim = THETA[family][0], TJ_LIMIT[family][0]
    tj = {f"{ta:g}": round(ta + th * pd_W, 1) for ta in TA}
    return dict(pd_W=round(pd_W, 4), theta_C_W=th, tj_C=tj, tj_limit_C=lim, ok_85C=tj["85"] <= lim)


def thermal(rows_by, b_by):
    out = {}
    for case, fam in (("today", "LTC2292"), ("ad9238", "AD9238")):
        rows = rows_by[case]
        u39 = {w: ldo_thermal(b_by[case][w]["u39_out_mA"], 3.0, "LP5907",
                              0.05 if w == "typ" else 0.35) for w in ("typ", "max")}
        av = {w: sum(r[w] for r in rows if r["ref"] == "U8" and r["path"] == ["3V8", "U39"]) for w in ("typ", "max")}
        dv = {w: sum(r[w] for r in rows if r["ref"] == "U8" and r["path"] == ["3V8", "U25"]) for w in ("typ", "max")}
        u8 = {w: chip_thermal((V_AVDD * av[w] + V_DRVDD * dv[w]) / 1000, fam) for w in ("typ", "max")}
        out[case] = {"U39": u39, "U8": u8, "u8_part": fam}
    out["sources"] = {k: v[1:] for k, v in THETA.items()} | {f"{k} limit": v[1:] for k, v in TJ_LIMIT.items()}
    out["note"] = ("U8 dissipation counts all of AVDD and DRVDD power (the CV^2 f of the output loads is dissipated "
                   "in the drivers); U39 dissipation is (3V8 - 3.0 V) x Iout + 3V8 x IGND, 3V8 = 3.809 V")
    return out


def input_limits(avdd):
    v_min = avdd * (1 - TOL_LDO)
    limit = v_min + 0.3
    drive = V_3V3D * (1 + TOL_3V3D)
    return dict(avdd_V=avdd, avdd_min_V=round(v_min, 3), limit_V=round(limit, 3), drive_high_max_V=round(drive, 3),
                margin_V=round(limit - drive, 3), nominal_margin_V=round(avdd + 0.3 - V_3V3D, 3),
                ok=limit >= drive)


def options(b_ad, rows_ad):
    av = {w: sum(r[w] for r in rows_ad if r["ref"] == "U8" and r["path"] == ["3V8", "U39"]) for w in ("typ", "max")}
    dv = {w: sum(r[w] for r in rows_ad if r["ref"] == "U8" and r["path"] == ["3V8", "U25"]) for w in ("typ", "max")}
    other = {w: b_ad[w]["u39_out_mA"] - av[w] - sum(r[w] for r in rows_ad if r["ref"] == "RVCM")
             for w in ("typ", "max")}
    res = []
    for o in OPTIONS:
        k = o["vout"] / 3.0
        # AVDD at 3.3 V: typ keeps the current (bias currents), the bound scales it as a resistive load
        n_div, rk = vcm_count_k()
        load = {"typ": av["typ"] + other["typ"] + (n_div or 1) * o["vout"] / rk,
                "max": av["max"] * k + other["max"] + (n_div or 2) * o["vout"] / rk}
        th = {w: ldo_thermal(load[w], o["vout"], o["family"], 0.35) for w in ("typ", "max")}
        lim = input_limits(o["vout"])
        p_avdd = {w: round(o["vout"] * load[w] / 1000, 3) for w in ("typ", "max")}
        r = dict(o)
        r.update(load_mA={w: round(v, 1) for w, v in load.items()},
                 use_pct={w: round(100 * v / o["rating_mA"], 1) for w, v in load.items()},
                 margin_mA={w: round(o["rating_mA"] - v, 1) for w, v in load.items()},
                 thermal=th, input_limits=lim, u39_out_power_W=p_avdd,
                 stock_ok=o["stock"] >= NEED, jlc_basic=o["library"] == "Basic",
                 noise_vs_lp5907_x=round(o["noise_uV"] / 6.5, 1))
        # U8 at this AVDD: AVDD power plus the DRVDD power of the AD9238 rows
        r["u8_thermal"] = {w: chip_thermal((o["vout"] * av[w] * (k if w == "max" else 1.0) + V_DRVDD * dv[w]) / 1000,
                                           "AD9238") for w in ("typ", "max")}
        r["fits_current"] = r["use_pct"]["max"] <= 100
        r["fits_thermal"] = th["max"].get("ok_85C")            # None: no theta-JA on file (datasheet pending)
        r["fits_input_limit"] = lim["ok"]
        res.append(r)
    return res


RECOMMENDATION = (
    "Recommendation (the choice is the user's): AVDD at 3.3 V from a 500 mA SOT-23-5 LDO on the existing U39 pads. "
    "That class of option clears the three limits this budget finds: the U39 load at the bound (the LP5907 runs "
    "at {keep_use}% of its 250 mA there, and its current limit is 250 mA minimum, ti-lp5907-datasheet p.4 and p.5), "
    "the U39 junction at 85 C ambient "
    "({keep_tj} C against 125 C for the LP5907-3.0 at 193.4 C/W, ti-lp5907-datasheet p.5, {tlv30_tj} C for the TLV75530 in its JEDEC package, "
    "{tlv33_tj} C for the TLV75533), and the AD9238 logic-input limit AVDD + 0.3 V, which the 3.3 V clock and "
    "FPGA lines exceed by up to {lim30} V at AVDD 3.0 V (as they do today on the LTC2292, adi-ltc2293-2292-2291-datasheet p.2) and clear by "
    "{lim33} V at AVDD 3.3 V. U8 then reaches {u8_33} C at 85 C ambient at the bound (150 C limit). "
    "Part: RT9013-33GB (JLC C47773, Extended, {rt_stock} in stock). Checked against its datasheet on file "
    "(richtek-rt9013-datasheet): pin-compatible with the LP5907 (SOT-23-5 pin 4 is NC, p.2), 500 mA and 250 mV "
    "dropout against 0.5 V of headroom (p.3), thetaJA 250 C/W (p.3) giving {rt_tj} C at 85 C ambient at the "
    "bound (125 C limit). The price is noise and rejection: 30 uVrms at 1.5 V out (p.3, no 3.3 V figure, "
    "bandwidth not stated) against the LP5907's 6.5 uVrms (ti-lp5907-datasheet p.5), and PSRR 50 dB at 10 kHz (p.4) "
    "against 65 dB (ti-lp5907-datasheet p.5); the "
    "ADC supply is a noise path, and the lowest-noise 3.3 V option is the LP5907-3.3 ({lp33_use}% of its rating "
    "at the bound, {lp33_typ}% typical). The alternative is TLV75533PDBVR (C404027, pin-compatible; 71.5 uVrms "
    "at 1.2 V out, ti-tlv755p-datasheet p.6, theta-JA 231.1 C/W p.5). What the RT9013's extra supply noise does to the AD9238 is not simulated (no supply "
    "noise model of the ADC is on file), so it is an open point for you. Keeping the LP5907-3.0 holds at 25 C "
    "typical but leaves "
    "{keep_margin} mA at the bound and {keep_th} C of junction margin at 85 C, and keeps the input-limit "
    "excess; the LP5907-3.3 fixes the input limit but runs at {lp33_use}% of its rating at the bound.")


def build():
    cons = json.load(open(currents.CONSUMERS))
    vcc_j = json.load(open(loads.VCCINT))["estimate"]
    vcc = {"typ": vcc_j["typ_mA"], "max": vcc_j["max_mA"]}
    c_pf, c_src = cload()
    rows = boards(cons, c_pf, c_src)
    b = {k: budget(v, vcc) for k, v in rows.items()}
    m = {k: margins(v) for k, v in b.items()}
    th = thermal(rows, b)
    opts = options(b["ad9238"], rows["ad9238"])
    ob = {o["key"]: o for o in opts}
    rec = RECOMMENDATION.format(
        keep_use=ob["keep"]["use_pct"]["max"], keep_tj=ob["keep"]["thermal"]["max"]["tj_C"]["85"],
        tlv30_tj=ob["tlv75530"]["thermal"]["max"]["tj_C"]["85"],
        tlv33_tj=ob["tlv75533"]["thermal"]["max"]["tj_C"]["85"],
        lim30=-ob["keep"]["input_limits"]["margin_V"], lim33=ob["lp5907_33"]["input_limits"]["margin_V"],
        u8_33=ob["rt9013_33"]["u8_thermal"]["max"]["tj_C"]["85"], rt_stock=ob["rt9013_33"]["stock"],
        keep_margin=ob["keep"]["margin_mA"]["max"],
        keep_th=round(125.0 - ob["keep"]["thermal"]["max"]["tj_C"]["85"], 1),
        lp33_use=ob["lp5907_33"]["use_pct"]["max"], lp33_typ=ob["lp5907_33"]["use_pct"]["typ"],
        rt_tj=ob["rt9013_33"]["thermal"]["max"]["tj_C"]["85"])
    changed = {k: [r for r in rows[k] if r["ref"] in ("U8", "R91", "RVCM")] for k in rows}
    d = dict(
        source="analysis/16_adc_2rx/power.py; analysis 12 consumers.json, currents.py, loads.py, vccint.json; mA",
        board="2rx", f_s_MHz=F_S, v_3v8=round(V_3V8, 4), cload_pf=c_pf, cload_source=c_src,
        vcm_bias_source=vcm_bias()[2],
        drvdd_bound_at_10pF_mA=drvdd_bound(C_SENS_PF),
        ad9238=dict(fig26_mW=FIG26_MW, fig26_read="read from the graph (p.13 Fig. 26), +-5 mW",
                    avdd_typ_mA=round(FIG26_MW / V_AVDD, 1), avdd_bound_mA=round(SINE_MAX_MW / V_AVDD, 1),
                    n_outputs=N_OUT),
        changed_rows=changed, vccint_mA=vcc, direct_12v=DIRECT_12V,
        efficiency=dict(points=EFF, source={k: [LMR, 7, v + ", FPWM, VIN 12 V, read from the graph"]
                                            for k, v in EFF_SRC.items()}, use=EFF_USE),
        ratings=RATING, budget=b, margins=m, thermal=th,
        input_limits={"avdd_3v0": input_limits(3.0), "avdd_3v3": input_limits(3.3),
                      "src": [[DS, 7, "OEB, DFS, CLK, DCS, MUX_SELECT, SHARED_REF, PDWN to AGND: -0.3 V to AVDD + 0.3 V"],
                              [LTC, 2, "LTC2292 digital input voltage -0.3 V to VDD + 0.3 V (the same limit today)"],
                              [LP, 5, "output tolerance +-2 %"], ["st-ld39200-datasheet", 1, "2 % over temperature (3V3D)"],
                              [DS, 4, "AVDD 2.7 to 3.6 V"]]},
        u39_options=opts, u39_need=NEED,
        jlc_note=("JLC stock from the cached kicad-jlcpcb-tools database read 2026-12-02; no Basic or Preferred "
                  "LDO fits; every option is Extended"),
        recommendation=rec,
        delta_mA={w: {"U39": round(b["ad9238"][w]["u39_out_mA"] - b["today"][w]["u39_out_mA"], 1),
                      "U25": round(b["ad9238"][w]["u25_out_mA"] - b["today"][w]["u25_out_mA"], 1),
                      "3V8": round(b["ad9238"][w]["rails_mA"]["3V8"] - b["today"][w]["rails_mA"]["3V8"], 1),
                      "12V": round(b["ad9238"][w]["i12_mA"] - b["today"][w]["i12_mA"], 1)}
                  for w in ("typ", "max")},
    )
    return d


def check(d):
    b, m, th = d["budget"], d["margins"], d["thermal"]
    # the today budget is analysis 12's: 3V8 sums equal currents.total
    cons = json.load(open(currents.CONSUMERS))
    rows, _ = currents.table("2rx", cons)
    for w in ("typ", "max"):
        assert abs(b["today"][w]["rails_mA"]["3V8"] - currents.total(rows, "3V8", w)) < 0.2, w
        assert b["today"][w]["u39_out_mA"] <= b["ad9238"][w]["u39_out_mA"], w
        for case in ("today", "ad9238"):
            x = b[case][w]
            assert x["u39_in_mA"] >= x["u39_out_mA"]
            assert x["rails_mA"]["3V8"] >= x["u39_in_mA"] + x["u25_out_mA"]
            # 1V0 at about 0.1 A is the light-load end of the curves (about 0.6); the others sit near 0.9
            assert 0.5 < min(x["buck_eff"].values()) and max(x["buck_eff"].values()) < 0.96
            assert min(x["buck_eff"]["3V8"], x["buck_eff"]["5V6"]) > 0.85
            assert x["i12_mA"] * VIN / 1000 > sum(loads.vout(r) * v / 1000 for r, v in x["rails_mA"].items())
    # the AD9238 rows: typ is the graph read, the bound the p.4 maximum; DRVDD from the p.18 formula
    ad = d["ad9238"]
    assert abs(ad["avdd_typ_mA"] - 191.7) < 0.1 and abs(ad["avdd_bound_mA"] - 232.7) < 0.1
    assert ad["avdd_typ_mA"] < 200.0 < ad["avdd_bound_mA"]            # p.4 IAVDD typ at 65 MSPS sits between
    u8d = next(r for r in d["changed_rows"]["ad9238"] if r["ref"] == "U8" and r["path"][-1] == "U25")
    assert abs(u8d["max"] - V_DRVDD * d["cload_pf"] * 1e-12 * 40e6 * 26 * 1e3) < 0.01
    assert not any(r["ref"] in ("R91",) for r in d["changed_rows"]["ad9238"])
    # every datasheet citation names a manifest id and a page
    import yaml
    ids = {e["id"] for e in yaml.safe_load(open(ROOT / "datasheets" / "manifest.yaml"))["entries"]}
    for r in d["changed_rows"]["ad9238"] + d["direct_12v"]:
        for sid, page, what in r["src"]:
            assert sid in ids and isinstance(page, int) and what, (r["ref"], sid)
    for o in d["u39_options"]:
        assert o["datasheet"] in ids, o["key"]
        for s in o["src"]:
            assert s[0] == "jlc" or (s[0] in ids and isinstance(s[1], int)), (o["key"], s)
        assert o["stock_ok"], o["key"]
        assert (o["fits_thermal"] is None) == (o["family"] not in THETA), o["key"]
        assert o["fits_input_limit"] == (o["vout"] >= 3.3), o["key"]
    ob = {o["key"]: o for o in d["u39_options"]}
    # the facts the recommendation rests on
    assert ob["keep"]["use_pct"]["max"] > 90 and ob["lp5907_33"]["use_pct"]["max"] > 100
    assert ob["tlv75530"]["fits_thermal"] is False and ob["tlv75533"]["fits_thermal"] is True
    assert ob["tlv75533"]["fits_current"] and ob["rt9013_33"]["fits_current"]
    assert ob["rt9013_33"]["fits_thermal"] is True and ob["rt9013_33"]["pin_compatible"] is True   # datasheet p.2, p.3
    assert ob["rt9013_33"]["u8_thermal"]["max"]["ok_85C"]
    # margins are rating - load
    for case in m.values():
        for w in case.values():
            for k, x in w.items():
                assert abs(x["rating_mA"] - x["load_mA"] - x["margin_mA"]) < 0.2, k
    # thermal: junction = ambient + theta x Pd
    for case in ("today", "ad9238"):
        for part in ("U39", "U8"):
            for w in ("typ", "max"):
                t = th[case][part][w]
                assert abs(t["tj_C"]["85"] - 85 - t["theta_C_W"] * t["pd_W"]) < 0.1
    assert d["input_limits"]["avdd_3v3"]["ok"] and not d["input_limits"]["avdd_3v0"]["ok"]
    assert d["recommendation"].startswith("Recommendation")
    return True


def show(d):
    b, m = d["budget"], d["margins"]
    print(f"CLOAD {d['cload_pf']} pF ({d['cload_source']}); AD9238 AVDD typ {d['ad9238']['avdd_typ_mA']} mA "
          f"(Fig. 26, graph read), bound {d['ad9238']['avdd_bound_mA']} mA")
    print(f"{'':10}{'today typ':>11}{'today max':>11}{'AD9238 typ':>12}{'AD9238 max':>12}  rating")
    for k, lab in (("U39", "U39 3V0"), ("U25", "U25 3V3D"), ("U18", "U18 3V8"), ("12V", "12 V in")):
        v = [m[c][w][k]["load_mA"] for c in ("today", "ad9238") for w in ("typ", "max")]
        print(f"{lab:10}" + "".join(f"{x:11.1f}" for x in v[:2]) + "".join(f"{x:12.1f}" for x in v[2:])
              + f"  {m['today']['typ'][k]['rating_mA']:.0f} mA")
    for c in ("today", "ad9238"):
        print(f"  {c}: U39 use typ/max {m[c]['typ']['U39']['use_pct']}/{m[c]['max']['U39']['use_pct']} %; "
              f"U18 peak {m[c]['max']['U18']['peak_mA']} mA of {m[c]['max']['U18']['peak_limit_mA']}; "
              f"12 V {b[c]['typ']['p12_W']}/{b[c]['max']['p12_W']} W; eff typ {b[c]['typ']['buck_eff']}")
    th = d["thermal"]
    for c in ("today", "ad9238"):
        for p in ("U39", "U8"):
            t = th[c][p]
            print(f"  {c} {p}: Pd {t['typ']['pd_W']}/{t['max']['pd_W']} W, Tj at 25 C {t['typ']['tj_C']['25']}/"
                  f"{t['max']['tj_C']['25']}, at 85 C {t['typ']['tj_C']['85']}/{t['max']['tj_C']['85']} "
                  f"(limit {t['max']['tj_limit_C']})")
    il = d["input_limits"]
    print(f"  input limit AVDD 3.0: margin {il['avdd_3v0']['margin_V']} V; AVDD 3.3: {il['avdd_3v3']['margin_V']} V")
    print("U39 options:")
    for o in d["u39_options"]:
        t = o["thermal"]["max"]
        print(f"  {o['label']:34} {o['lcsc']:9} {o['library']:9} stock {o['stock']:>7}  load max {o['load_mA']['max']:6.1f} "
              f"mA ({o['use_pct']['max']:5.1f} %)  Tj85 {t.get('tj_C', {}).get('85', 'n/a')}  noise {o['noise_uV']} uV "
              f"input margin {o['input_limits']['margin_V']} V  U8 Tj85 {o['u8_thermal']['max']['tj_C']['85']}  "
              f"current/thermal/input {o['fits_current']}/{o['fits_thermal']}/{o['fits_input_limit']}")
    print(d["recommendation"])


def jlc(d):
    sys.path.insert(0, str(ROOT / "parts"))
    import check_jlc
    db = check_jlc.Db(check_jlc.ensure_db(offline=True))
    for o in d["u39_options"]:
        rec = db.by_lcsc(o["lcsc"])
        now = rec[0]["stock"] if rec else None
        print(f"  {o['lcsc']:9} {o['mpn']:22} recorded {o['stock']:>7}  cache now {now}")


if __name__ == "__main__":
    data = build()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    if "--show" in sys.argv:
        show(data)
    if "--jlc" in sys.argv:
        jlc(data)
    if "--check" in sys.argv:
        check(data)
        print("power: check ok")
