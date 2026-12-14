"""ana-01 audit (survey, stage 1): the core power circuits of the 2-RX board as LTspice circuits, each a committed .cir and a
wired .asc (survey_spice.py), with the behavioural models fitted to the datasheets' own figures.

Why behavioural: TI's PSpice models are encrypted (and the LMR51420XF one is the 500 kHz variant, not the 1.1 MHz part
fitted), PSpice is not approved (2026-12-08), and ST's LD39200 model is a pending user fetch (docs/user-fetch.md). Each model
below is built from the sheet; every number it is fitted to is named with sheet and page, and every number the sheet does
not give is an ASSUMPTION with the range the survey varies it over (CORNERS).

1. LMR51420 bucks U17, U18, U19 (`sv_buck_<ref>_loop` .ac, `sv_buck_<ref>_step` .tran) and the anchor (`sv_buck_anchor_*`).
   Averaged peak-current-mode model: an averaged switch (d x VIN), the inductor with its DCR, the output capacitance with its
   ESR, the feedback divider of the board, a transconductance error amplifier with a type-II network (Ro, Rc + Cc, Cp), and
   the modulator of a peak-current-mode converter with slope compensation,
       d = (Vc/Ri - iL - Vout Ts / 2L) / (Ts (Se - Vout / 2L)),
   which is Ridley's model at low frequency (it gives his pole Ts (mc D' - 0.5) / LC exactly), followed by his sampling
   double pole at fsw/2 with Q = 1 / (pi (mc D' - 0.5)) (an RLC on the control voltage). The sheet (ti-lmr51420-datasheet)
   gives fsw (p5), Vfb (p5), the peak current limit (p5), the soft-start time tSS (p5), the validated L and COUT (Tables 9-1
   and 9-2, p16) and one measured load step of its example design (Figure 9-6, p20: 12 V to 5 V, 500 kHz, 10 uH, 44 uF,
   1.5 A to 0.5 A and back). It does not give the error-amplifier gm, the network, the current-sense gain or the slope ramp.
   So: the ramp is ASSUMED to be KS times the steepest down-slope of the variant's own table (12 V out: 12 V / 22 uH for
   500 kHz, 12 V / 8.2 uH for 1.1 MHz), KS 0.75 typical over 0.5 (the least that keeps the current loop stable at any duty)
   to 1.0; gm and Ri only enter as Rc gm / Ri, so gm = 1 mS and Ri = 1 V/A are scales, not figures; Ro is fitted to the DC
   step of Vout across Figure 9-6's load step (finite error-amplifier gain); Rc and Cc are fitted to the peak deviation and
   recovery of Figure 9-6 (FIG96 below, read from the plot with its reading error); Cp puts a pole at half the 500 kHz
   frequency (an assumption). The 1.1 MHz part is ASSUMED to have the same network (the tables halve COUT when they halve
   L and double fsw, which keeps the crossover the same fraction of fsw with an unchanged network); the model must keep the
   two 1.1 MHz rows of Table 9-2 stable before it is used at 33 uH (the anchor loop circuit holds all three designs).
   Range of validity: continuous conduction, below the current limit, frequencies under fsw/2; not light-load or start-up
   into the current limit (the averaged model has no cycle skipping and no minimum on-time).
2. The switching board circuit `sv_board_12v`: the three bucks switching (clock, slope ramp, peak-current comparator and
   latch with the 70 ns blanking of tON_MIN, p5; the same error amplifier) on the shared 12 V node with EVERY capacitor of the
   netlist on it (C64 at the jack, the bead FB11 as TDK's model, C70, C71, C60, C61, C62, C89 at their DC-bias capacitance at
   12 V, input12v.cap_corners) and the trace between the converters as an inductance per millimetre of the board's
   x-distance (0 and 0.7 nH/mm, ASSUMED; part_positions.json), U21's input as its load: start-up over the real 4 ms soft start,
   output ripple, inductor ripple, the ripple of the whole 12 V node and of each converter's input, and the RMS current in
   each 12 V capacitor.
3. The hot plug with the whole input network and FB11 `sv_hotplug_fb11`: the committed charge-table capacitors
   (hotplug_circuit.py) at C64, the bead model, then C70, C71, C60, C61, C62 (charge tables) and C89, over the cable grid of
   input12v.ASSUME.
4. Linear regulators `sv_ldo_<ref>_loop` (.ac) and `sv_ldo_<ref>_step` (.tran: DC operating point at the typical and the
   lowest input, then the load step): an error amplifier (gain A0, pole fa), a gate pole fg, a pass transconductance limited
   by the dropout resistance Ron = VDROP(max) / IOUT(max) (the dropout at a current below the rated one taken in proportion,
   a pass device in its resistive region; the sheet's maximum at 2 A is the bound), the board's output capacitors (the sum of
   the net's parts, derated, with ESR 3 to 10 mohm per part plus 0 to 5 mohm of plane), the feedback divider with its
   feed-forward capacitor (C96, C97, C99, C309) and the load. Fitted:
     LD39200 (U22 to U25): fa and fg so that the phase margin is zero along the lower edge of the stability plan, Figure 20
       (st-ld39200-datasheet p13, read from the plot, FIG20), at the ASSUMED test condition 3.3 V fixed output, 100 mA, A0 60
       dB and the pass gm of a device at 0.3 V overdrive.
     LP5907 (U20, U39): the loop transconductance from the load-transient row of the electrical table (ti-lp5907-datasheet p5:
       40 mV for 1 to 250 mA in 10 us with COUT 1 uF), the gate pole so that the sheet's least COUT (0.7 uF, p6) has 45 degrees
       (ASSUMED, 30 to 60).
     TPS7A4901 (U21): the loop transconductance from Figure 23 (ti-tps7a49-datasheet p10: about 30 mV for 1 to 120 mA at
       COUT 10 uF, read from the plot), the gate pole so that the least COUT (2.2 uF, p5) has 45 degrees (ASSUMED).

Run:
    ./run python3 analysis/31_power/survey_circuits.py [--check]   write (or compare) sim/sv_*.cir, .asc, sv_*.asy
    ./run python3 analysis/31_power/survey_circuits.py --fit       refit the LMR51420 network and the LDO poles to the sheets
                                                                   (about 2 minutes; writes sim/survey_fit.json)
then LTspice (survey_ltspice.py).
"""
from __future__ import annotations

import cmath
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
import datasheet as _DS  # noqa: E402  (the sheet figures defined once: tests/test_power_constants.py)
import survey_spice as SP  # noqa: E402

SIM = HERE / "sim"
FIT = SIM / "survey_fit.json"
BEAD_MOD = "datasheets/files/tdk/mpz2012s101at000_p.mod"       # tdk-mpz2012s101a-spice (fetched, not committed: TDK's terms)
BEAD_SUB = "MPZ2012S101AT000_p"

# ---- figures of the sheets that are not in datasheet.py (graph readings and table rows), with sheet and page ------------
LMR = "ti-lmr51420-datasheet"
LMR_TSS = (3.2e-3, 4.0e-3, 5.4e-3)          # p5 tSS internal fixed soft-start 3.2 / 4.0 / 5.4 ms
BOARD_TSS = 1.0e-3                          # the soft-start of sv_board_12v: faster than the sheet's 3.2 ms minimum, so the start-up
                                            # peak and inrush it gives are bounds, and 1.6 ms of switching keeps the run short
LMR_TABLE_12V = {"X": (12.0, 22e-6), "Y": (12.0, 8.2e-6)}   # p16 Tables 9-1 / 9-2: the 12 V row, L (the steepest down-slope)
ANCHOR_X = dict(vin=12.0, vo=5.0, rfbt=100e3, rfbb=13.7e3, l=10e-6, cout=44e-6, esr=0.005 / 2, fsw=0.5e6, i_hi=1.5, i_lo=0.5,
                src=(LMR, 17, "Table 9-3 and 9.2.2: 12 V to 5 V, 500 kHz, 10 uH, 2 x 22 uF (5 mohm), step 0.5 to 1.5 A"))
ANCHOR_Y = [dict(vin=12.0, vo=3.3, rfbt=100e3, rfbb=22.1e3, l=3.3e-6, cout=20e-6, esr=0.005 / 2, fsw=1.1e6, i_typ=1.0,
                 src=(LMR, 16, "Table 9-2, 3.3 V row: 3.3 uH, 2 x 10 uF")),
            dict(vin=12.0, vo=5.0, rfbt=100e3, rfbb=13.7e3, l=4.7e-6, cout=20e-6, esr=0.005 / 2, fsw=1.1e6, i_typ=1.0,
                 src=(LMR, 16, "Table 9-2, 5 V row: 4.7 uH, 2 x 10 uF"))]
# Figure 9-6 (p20), read at 300 dpi: 200 mV/div, 200 us/div; reading error about a fifth of a division (40 mV, 8 us)
FIG96 = dict(over_mv=(236.0, 20.0), under_mv=(226.0, 20.0), recover_us=(44.0, 15.0), dc_shift_mv=(18.0, 7.0),
             src=(LMR, 20, "Figure 9-6 load transient: peak deviation +236 / -226 mV, back within a fifth of the peak 39 to 49 us "
                           "after the step, Vout 18 mV higher at 0.5 A than at 1.5 A"))
ASSUMED_LMR = dict(gm=1e-3, ri=1.0, ks=(0.5, 0.75, 1.0), dcr_anchor=0.03, cp_pole_frac=0.5, load_slew_s=1e-6, dmax=0.95)

LD = "st-ld39200-datasheet"
# the lower edge of the stable area above the plot's 10 mohm floor (from 10 uF up the area reaches the floor: the edge there is
# at or below 10 mohm, not read); p1 and Figure 27 (p14): stable with a 10 uF ceramic and CBYP 470 nF (CHECK20)
FIG20 = dict(points=[(1e-6, 0.05), (2e-6, 0.04), (4e-6, 0.03), (6e-6, 0.017), (8e-6, 0.012)],
             err=0.1, src=(LD, 13, "Figure 20 stability plan: lower edge of the stable area, ESR at 100 kHz against nominal COUT "
                                   "(0.01 ohm is the floor of the plot)"))
CHECK20 = dict(c=10e-6, esr=0.005, src=(LD, 14, "p1 'stable with ceramic capacitors on the output (10 uF)'; Figure 27 load "
                                                "transient with COUT 10 uF and CBYP 470 nF"))
# ASSUMED test condition of Figure 20 (not stated): the adjustable part at 3.3 V with the optional CBYP across R1 (Figure 3),
# so the loop gain near crossover is that of unity feedback, as on the board's U22 to U24 (C96, C97, C99); 100 mA
ASSUMED_LD = dict(vout=3.3, iout=0.1, a0=1000.0, vov=0.3, vref=0.5, r2=1e3, cbyp=470e-9)
LP = "ti-lp5907-datasheet"
LP_STEP = dict(di=0.249, dv=0.040, cout=1e-6, cmin=0.7e-6, esr_min=0.005, vref=1.2,
               src=(LP, 5, "5.5 load transient 1 to 250 mA in 10 us: dVOUT -40 / +40 mV (COUT 1 uF); p6 COUT 0.7 uF minimum"))
TPS = "ti-tps7a49-datasheet"
TPS_STEP = dict(di=0.119, dv=0.030, dv_err=0.010, cout=10e-6, cmin=2.2e-6, esr=0.005,
                src=(TPS, 10, "Figure 23 load transient 1 to 120 mA, COUT 10 uF: about 30 mV (read, +-10 mV); p5 COUT 2.2 uF minimum"))
PM_AT_CMIN = (30.0, 45.0, 60.0)            # ASSUMED phase margin the sheet's least COUT keeps (LP5907, TPS7A4901)
ESR_PART = (0.003, 0.005, 0.010)           # regulators.json mlcc_esr_ohm (3 to 10 mohm, Samsung plot near 1 MHz), typ 5
ESR_PLANE = (0.0, 0.002, 0.005)            # ASSUMED plane and via resistance in series with the lumped capacitance
TRACE_NH_PER_MM = 0.7                      # ASSUMED 12 V trace inductance (0.5 to 1 nH/mm, the audit's range)


def _load(name):
    return json.loads((SIM / name).read_text())


def nl():
    import netlist  # noqa: PLC0415
    return netlist.read()


def ohm(ref, n=None):
    import netlist  # noqa: PLC0415
    return netlist.ohms((n or nl()).comps[ref]["value"])


def farad(ref, n=None):
    import netlist  # noqa: PLC0415
    return netlist.farads((n or nl()).comps[ref]["value"])


def g(x):
    return "%.6g" % x


# ---- LMR51420 averaged model: the analytic loop gain (the same equations as the circuit) ---------------------------------
def buck_derived(p):
    """Derived quantities of a buck case dict (vin, vo, l, fsw, ks, se_ref): Ts, Se (A/s), mc, Qp, Fh element values."""
    ts = 1.0 / p["fsw"]
    se = p["ks"] * p["se_ref"]
    d0 = p["vo"] / p["vin"]
    sn = (p["vin"] - p["vo"]) / p["l"]
    mc = 1.0 + se / sn
    qp = 1.0 / (math.pi * (mc * (1 - d0) - 0.5))
    cf = 1e-9
    lf = 1.0 / ((math.pi * p["fsw"]) ** 2 * cf)
    rf = math.sqrt(lf / cf) / qp
    return dict(ts=ts, se=se, d0=d0, mc=mc, qp=qp, cf=cf, lf=lf, rf=rf)


def buck_T(p, comp, f):
    """Loop gain at f of the averaged model (break at the top of the divider): T = -v_out / v_x."""
    s = 2j * math.pi * f
    dv = buck_derived(p)
    beta = p["rfbb"] / (p["rfbt"] + p["rfbb"])
    zc = 1.0 / (1.0 / comp["ro"] + 1.0 / (comp["rc"] + 1.0 / (s * comp["cc"])) + s * comp["cp"])
    fh = 1.0 / (1.0 + s * dv["rf"] * dv["cf"] + s * s * dv["lf"] * dv["cf"])
    zl = s * p["l"] + p["dcr"]
    yo = 1.0 / p["rload"] + 1.0 / (p["esr"] + 1.0 / (s * p["cout"]))
    den = dv["ts"] * (dv["se"] - p["vo"] / (2 * p["l"]))
    kd = dv["ts"] * (1 - dv["d0"]) / (2 * p["l"])
    a = comp["gm"] * beta * zc * fh
    return a * p["vin"] / (comp["ri"] * den) / (1.0 + zl * yo + p["vin"] * (yo + kd) / den)


def margins(tf, f_lo=10.0, f_hi=5e6, n=600):
    """(crossover Hz, phase margin deg, gain margin dB) of a loop gain function on a log grid (first |T| = 1 crossing,
    phase unwrapped from the lowest frequency)."""
    fs = [f_lo * (f_hi / f_lo) ** (k / (n - 1)) for k in range(n)]
    vals = [tf(f) for f in fs]
    ph, prev = [], None
    for v in vals:
        a = math.degrees(cmath.phase(v))
        if prev is not None:
            while a - prev > 180:
                a -= 360
            while a - prev < -180:
                a += 360
        ph.append(a)
        prev = a
    mags = [abs(v) for v in vals]
    fc = pm = None
    for k in range(1, n):
        if mags[k - 1] >= 1.0 > mags[k]:
            t = math.log(mags[k - 1]) / (math.log(mags[k - 1]) - math.log(mags[k]))
            fc = math.exp(math.log(fs[k - 1]) + t * (math.log(fs[k]) - math.log(fs[k - 1])))
            pk = ph[k - 1] + t * (ph[k] - ph[k - 1])
            pm = _pm(pk)
            break
    gm_db = None
    for k in range(1, n):
        if (ph[k - 1] + 180) * (ph[k] + 180) <= 0 or (ph[k - 1] + 540) * (ph[k] + 540) <= 0:
            if fc is not None and fs[k] > fc:
                gm_db = -20 * math.log10(max(mags[k], 1e-12))
                break
    return fc, pm, gm_db


def _pm(phase_deg):
    """Phase margin from the unwrapped phase of T at crossover: the distance to -180 (mod 360)."""
    x = (phase_deg + 180.0) % 360.0
    return x if x <= 180.0 else x - 360.0


# ---- LMR51420 averaged model in time (RK4): the fit to Figure 9-6 ---------------------------------------------------------
def buck_step_sim(p, comp, dt=25e-9, t_settle=60e-6, t_hold=220e-6):
    """Averaged model of the circuit, integrated: load i_hi, then i_lo at t_settle, then i_hi at t_settle + t_hold.
    Returns (over_mv, under_mv, recover_us (mean of the two), dc_shift_mv)."""
    dv = buck_derived(p)
    beta = p["rfbb"] / (p["rfbt"] + p["rfbb"])
    gm, ri, ro, rc, cc, cp = comp["gm"], comp["ri"], comp["ro"], comp["rc"], comp["cc"], comp["cp"]
    L, C, esr, rl, vin = p["l"], p["cout"], p["esr"], p["dcr"], p["vin"]
    ts, se = dv["ts"], dv["se"]
    vref = 0.6
    tr = ASSUMED_LMR["load_slew_s"]

    def iload(t):
        x = p["i_hi"] - (p["i_hi"] - p["i_lo"]) * (min(max((t - t_settle) / tr, 0), 1) - min(max((t - t_settle - t_hold) / tr, 0), 1))
        return x

    def duty(vfh, il, vout):
        num = min(vfh / ri, 3.5) - il - vout * ts / (2 * L)
        return min(max(num / (ts * (se - vout / (2 * L))), 0.0), ASSUMED_LMR["dmax"])

    # DC start: vout from the finite gain, comp from the modulator
    il = p["i_hi"]
    vout = p["vo"]
    for _ in range(20):
        d = (vout + rl * il) / vin
        vcomp = ri * (il + vout * ts / (2 * L) + d * ts * (se - vout / (2 * L)))
        vout = (vref - vcomp / (gm * ro)) / beta
    x = [il, vout, vcomp, vcomp, 0.0, vcomp]       # iL, vcap, vcomp, vCc, iLf, vfh

    def f(t, x):
        il, vc, vcomp, vcc, ilf, vfh = x
        io = iload(t)
        vout = vc + esr * (il - io)
        d = duty(vfh, il, vout)
        iea = gm * (vref - vout * beta)
        return [(d * vin - vout - rl * il) / L, (il - io) / C,
                (iea - vcomp / ro - (vcomp - vcc) / rc) / cp, (vcomp - vcc) / rc / cc,
                (vcomp - dv["rf"] * ilf - vfh) / dv["lf"], ilf / dv["cf"]]

    t, tend = 0.0, t_settle + 2 * t_hold
    ts_, vs_ = [], []
    while t < tend:
        k1 = f(t, x)
        k2 = f(t + dt / 2, [a + dt / 2 * b for a, b in zip(x, k1)])
        k3 = f(t + dt / 2, [a + dt / 2 * b for a, b in zip(x, k2)])
        k4 = f(t + dt, [a + dt * b for a, b in zip(x, k3)])
        x = [a + dt / 6 * (b + 2 * c + 2 * d_ + e) for a, b, c, d_, e in zip(x, k1, k2, k3, k4)]
        t += dt
        ts_.append(t)
        vs_.append(x[1] + esr * (x[0] - iload(t)))

    def seg(a, b):
        return [(tt, v) for tt, v in zip(ts_, vs_) if a <= tt < b]

    pre = seg(t_settle - 5e-6, t_settle)[-1][1]
    s1 = seg(t_settle, t_settle + t_hold)
    s2 = seg(t_settle + t_hold, tend)
    end1, end2 = s1[-1][1], s2[-1][1]
    pk1 = max(s1, key=lambda z: z[1])
    pk2 = min(s2, key=lambda z: z[1])
    over, under = pk1[1] - pre, end1 - pk2[1]

    def rec(s, pk, end, t0):
        dev = abs(pk[1] - end)
        for tt, v in s:
            if tt > pk[0] and abs(v - end) < 0.2 * dev:
                return (tt - t0) * 1e6
        return (s[-1][0] - t0) * 1e6

    r1, r2 = rec(s1, pk1, end1, t_settle), rec(s2, pk2, end2, t_settle + t_hold)
    return over * 1e3, under * 1e3, (r1 + r2) / 2, (end1 - pre) * 1e3


def anchor_case(ks=0.75):
    a = dict(ANCHOR_X)
    a.update(ks=ks, se_ref=LMR_TABLE_12V["X"][0] / LMR_TABLE_12V["X"][1], dcr=ASSUMED_LMR["dcr_anchor"] + 0.1,
             rload=a["vo"] / a["i_hi"])
    return a


def comp_from(rc, fz, ro, fsw_x=0.5e6):
    return dict(gm=ASSUMED_LMR["gm"], ri=ASSUMED_LMR["ri"], ro=ro, rc=rc, cc=1.0 / (2 * math.pi * rc * fz),
                cp=1.0 / (2 * math.pi * rc * ASSUMED_LMR["cp_pole_frac"] * fsw_x))


def ro_from_fig96():
    a = ANCHOR_X
    di = a["i_hi"] - a["i_lo"]
    # Vfb moves by di * Ri / (gm Ro); Vout by that times Vout / Vfb
    return di * ASSUMED_LMR["ri"] * (a["vo"] / 0.6) / (FIG96["dc_shift_mv"][0] * 1e-3) / ASSUMED_LMR["gm"]


def fit_buck(verbose=True):
    """Rc and the zero of Rc Cc fitted to Figure 9-6 (grid, then a finer grid around the best)."""
    ro = ro_from_fig96()
    p = anchor_case()

    def cost(rc, fz):
        o, u, r, _ = buck_step_sim(p, comp_from(rc, fz, ro))
        return (((o - FIG96["over_mv"][0]) / FIG96["over_mv"][1]) ** 2 + ((u - FIG96["under_mv"][0]) / FIG96["under_mv"][1]) ** 2
                + ((r - FIG96["recover_us"][0]) / FIG96["recover_us"][1]) ** 2), (o, u, r)

    best = None
    grid_rc = [15e3 * 1.25 ** k for k in range(10)]
    grid_fz = [0.5e3 * 1.6 ** k for k in range(8)]
    for rc in grid_rc:
        for fz in grid_fz:
            c, obs = cost(rc, fz)
            if best is None or c < best[0]:
                best = (c, rc, fz, obs)
    for _ in range(2):
        c0, rc0, fz0, _ = best
        for rc in [rc0 * m for m in (0.88, 0.94, 1.0, 1.06, 1.13)]:
            for fz in [fz0 * m for m in (0.8, 0.9, 1.0, 1.1, 1.25)]:
                c, obs = cost(rc, fz)
                if c < best[0]:
                    best = (c, rc, fz, obs)
    c, rc, fz, obs = best
    out = dict(ro=ro, rc=rc, fz=fz, cost=c, observed=dict(over_mv=obs[0], under_mv=obs[1], recover_us=obs[2]),
               comp=comp_from(rc, fz, ro))
    if verbose:
        print("LMR51420 fit to Figure 9-6: Ro %.0f k, Rc %.1f k, fz %.0f Hz (Cc %.3g F, Cp %.3g F); model %.0f / %.0f mV, %.0f us; cost %.2f"
              % (ro / 1e3, rc / 1e3, fz, out["comp"]["cc"], out["comp"]["cp"], obs[0], obs[1], obs[2], c))
    return out


# ---- LDO analytic loop -------------------------------------------------------------------------------------------------
def ldo_T(p, f):
    """Loop gain of the behavioural LDO at f: beta(s) * A0/(1 + s/wa) * 1/(1 + s/wg) * gp * Zout(s); break at the top of
    the divider (the feed-forward capacitor across the top resistor)."""
    s = 2j * math.pi * f
    zt = p["rt"] if not p.get("cff") else 1.0 / (1.0 / p["rt"] + s * p["cff"])
    beta = p["rb"] / (p["rb"] + zt)
    zout = 1.0 / (1.0 / p["rload"] + 1.0 / (p["esr"] + 1.0 / (s * p["cout"])))
    return beta * p["a0"] / (1 + s / (2 * math.pi * p["fa"])) / (1 + s / (2 * math.pi * p["fg"])) * p["gp"] * zout


def _nelder(fun, x0, steps, iters=300):
    pts = [list(x0)] + [[x + (st if i == j else 0) for j, x in enumerate(x0)] for i, st in enumerate(steps)]
    vals = [fun(p) for p in pts]
    for _ in range(iters):
        order = sorted(range(len(pts)), key=lambda i: vals[i])
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        cen = [sum(p[j] for p in pts[:-1]) / (len(pts) - 1) for j in range(len(x0))]
        xr = [c + (c - w) for c, w in zip(cen, pts[-1])]
        fr = fun(xr)
        if fr < vals[0]:
            xe = [c + 2 * (c - w) for c, w in zip(cen, pts[-1])]
            fe = fun(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = [c + 0.5 * (w - c) for c, w in zip(cen, pts[-1])]
            fc = fun(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0]] + [[a + 0.5 * (b - a) for a, b in zip(pts[0], p)] for p in pts[1:]]
                vals = [vals[0]] + [fun(p) for p in pts[1:]]
    k = min(range(len(pts)), key=lambda i: vals[i])
    return pts[k], vals[k]


def ld_sheet_case(c, esr, fa, fg):
    a = ASSUMED_LD
    return dict(rt=a["r2"] * (a["vout"] / a["vref"] - 1.0), rb=a["r2"], cff=a["cbyp"], rload=a["vout"] / a["iout"], esr=esr,
                cout=c, a0=a["a0"], gp=2 * a["iout"] / a["vov"], fa=fa, fg=fg)


def fit_ld39200(verbose=True):
    def cost(x):
        fa, fg = 10 ** x[0], 10 ** x[1]
        e = 0.0
        for c, esr in FIG20["points"]:
            _, pm, _ = margins(lambda f: ldo_T(ld_sheet_case(c, esr, fa, fg), f), 10, 2e7, 300)
            e += (pm if pm is not None else 90.0) ** 2
        return e

    best = None
    for x0 in ([2.0, 5.0], [3.0, 5.5], [1.0, 4.5]):
        x, v = _nelder(cost, x0, [0.3, 0.3], 120)
        if best is None or v < best[1]:
            best = (x, v)
    fa, fg = 10 ** best[0][0], 10 ** best[0][1]
    pms = [margins(lambda f: ldo_T(ld_sheet_case(c, esr, fa, fg), f), 10, 2e7, 300)[1] for c, esr in FIG20["points"]]
    pm_check = margins(lambda f: ldo_T(ld_sheet_case(CHECK20["c"], CHECK20["esr"], fa, fg), f), 10, 2e7, 300)[1]
    if verbose:
        print("LD39200 fit to Figure 20: fa %.3g Hz, fg %.3g Hz; phase margin on the edge %s deg; at 10 uF / 5 mohm %.1f deg"
              % (fa, fg, ["%.1f" % x for x in pms], pm_check))
    return dict(fa=fa, fg=fg, pm_on_edge_deg=pms, rms_deg=math.sqrt(best[1] / len(FIG20["points"])), pm_check20_deg=pm_check)


def fit_out_pole_ldo(step, pm_target):
    """LP5907 / TPS7A4901: loop transconductance G (A/V, beta A0 gp) from the sheet's load step (first order: dV = dI / (wc C),
    wc = G / C) and the gate pole that leaves `pm_target` degrees at the sheet's least COUT."""
    wc = step["di"] / (step["cout"] * step["dv"])
    G = wc * step["cout"]
    fc_min = G / step["cmin"] / (2 * math.pi)
    fg = fc_min / math.tan(math.radians(90.0 - pm_target))
    return dict(G=G, fg=fg, fc_sheet_hz=wc / (2 * math.pi), fc_cmin_hz=fc_min)


def fit_all():
    out = dict(source="survey_circuits.py --fit", buck=fit_buck(), ld39200=fit_ld39200(),
               lp5907={str(pm): fit_out_pole_ldo(LP_STEP, pm) for pm in PM_AT_CMIN},
               tps7a49={str(pm): fit_out_pole_ldo(TPS_STEP, pm) for pm in PM_AT_CMIN})
    out["buck"]["comp"] = {k: v for k, v in out["buck"]["comp"].items()}
    FIT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print("wrote", FIT.relative_to(ROOT))
    return out


# ---- the board's buck cases --------------------------------------------------------------------------------------------
BUCKS = {"U17": dict(rail="1V0", out="/1V0", l="L5", rt="R32", rb="R33"),
         "U18": dict(rail="3V8", out="/3V8", l="L6", rt="R34", rb="R35"),
         "U19": dict(rail="5V6", out="/power/5V6", l="L7", rt="R36", rb="R37")}


def buck_board_cases(ref, comp):
    """Every corner of a board buck (VIN, fsw, L, COUT, KS) with its analytic margin; the list LTspice runs."""
    import datasheet as DS  # noqa: PLC0415
    b = BUCKS[ref]
    n = nl()
    r = _load("bucks.json")["rails"][b["rail"]]
    o = r["output_ripple"]
    rt, rb = ohm(b["rt"], n), ohm(b["rb"], n)
    vo = 0.6 * (rt + rb) / rb
    ncap = max(1, len(o["caps"]))
    base = dict(vo=vo, rfbt=rt, rfbb=rb, dcr=DS.IND_DCR_MAX + (DS.LMR_RDS_HS + DS.LMR_RDS_LS) / 2,
                se_ref=LMR_TABLE_12V["Y"][0] / LMR_TABLE_12V["Y"][1], rload=vo / r["load_a"]["typ"],
                esr=ESR_PART[1] / ncap + ESR_PLANE[1])
    fs = DS.LMR_FSW["Y"]
    cases = []
    for vin in (11.4, 12.0, 12.6):
        for fsw in (fs["min"], fs["typ"], fs["max"]):
            for l in (33e-6 * 0.8, 33e-6, 33e-6 * 1.2):
                for ck, c in (("min", o["c_min_uF"]), ("typ", o["c_typ_uF"]), ("max", o["c_max_uF"])):
                    for ks in ASSUMED_LMR["ks"]:
                        p = dict(base, vin=vin, fsw=fsw, l=l, cout=c * 1e-6, ks=ks, ckey=ck)
                        fc, pm, gmm = margins(lambda f: buck_T(p, comp, f))
                        cases.append(dict(p=p, fc=fc, pm=pm, gm=gmm))
    typ = next(c for c in cases if c["p"]["vin"] == 12.0 and c["p"]["fsw"] == fs["typ"] and c["p"]["l"] == 33e-6
               and c["p"]["ckey"] == "typ" and c["p"]["ks"] == 0.75)
    worst = min(cases, key=lambda c: c["pm"] if c["pm"] is not None else -999)
    return typ, worst, cases


def step_cases(cs):
    """The corners of the load-step circuit: typical, the worst loop corner, and the weakest of the one-at-a-time ends (a
    corner that may still settle, so the step has a worst settled value beside an unsettled worst corner)."""
    rest = [c for c in cs[2:] if c["pm"] is not None]
    return [cs[0], cs[1]] + ([min(rest, key=lambda c: c["pm"])] if rest else [])


def chosen_buck_cases(ref, comp):
    """The cases LTspice runs: typical, the worst of the grid, and one-at-a-time ends of COUT, L, KS (eight at most)."""
    typ, worst, cases = buck_board_cases(ref, comp)
    t = typ["p"]
    pick = [typ, worst]
    for key, vals in (("ckey", ("min", "max")), ("l", (t["l"] * 0.8, t["l"] * 1.2)), ("ks", (0.5, 1.0))):
        for v in vals:
            for c in cases:
                p = c["p"]
                if p[key] == v and all(p[k] == t[k] for k in ("vin", "fsw", "l", "ckey", "ks") if k != key):
                    pick.append(c)
                    break
    seen, out = set(), []
    for c in pick:
        k = tuple(sorted((a, b) for a, b in c["p"].items()))
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


# ---- circuit descriptions ----------------------------------------------------------------------------------------------
def _table(name, case_vals):
    return "%s=table(case,%s)" % (name, ",".join("%d,%s" % (i + 1, g(v)) for i, v in enumerate(case_vals)))


def buck_desc(key, cases, comp, step, refs, out_label, title):
    """An averaged buck circuit; `cases` is a list of parameter dicts (one .step each); `refs` names the board parts
    (inductor, divider) or the sheet's (anchor). `step`: False -> .ac loop circuit, True -> .tran start-up and load step."""
    lref, rt, rb = refs
    n = len(cases)
    els = {
        "V1": ("vin", "0", "{vinp}"),
        "Bsw": ("sw", "0", "V=V(d)*V(vin)"),
        lref: ("sw", "out", "{lp} Rser={dcrp}"),
        "Cout": ("out", "0", "{coutp} Rser={esrp}"),
        "Rload": ("out", "0", "{rldp}"),
        rt: ("fbx", "fb", "{rtp}"),
        rb: ("fb", "0", "{rbp}"),
        "Vref": ("ref", "0", "PWL(0 0 {tss} 0.6)" if step else "0.6"),
        "Bea": ("0", "comp", "I=gm*(V(ref)-V(fb))"),
        "Ro": ("comp", "0", "{ro}"),
        "Rc": ("comp", "cc", "{rc}"),
        "Cc": ("cc", "0", "{cc}"),
        "Cp": ("comp", "0", "{cp}"),
        "Bfh": ("fhi", "0", "V=V(comp)"),
        "Rf": ("fhi", "fha", "{rf}"),
        "Lf": ("fha", "fh", "{lf}"),
        "Cf": ("fh", "0", "{cf}"),
        "Bd": ("d", "0", "V=limit((min(V(fh)/ri,ilim)-I(%s)-V(out)*ts/(2*lp))/(ts*(se-V(out)/(2*lp))),0,dmax)" % lref),
    }
    if step:
        els["Vinj"] = ("fbx", "out", "0")
        els["Bstep"] = ("out", "0", "I=dip*(limit((time-t1)/tr,0,1)-limit((time-t2)/tr,0,1))")
    else:
        els["Vinj"] = ("fbx", "out", "0 AC 1")
    out_shunts = [["Cout"], ["Rload"]] + ([["Bstep"]] if step else [])
    rows = [dict(label="power stage: VIN, averaged switch, %s, output capacitance (%s), load" % (lref, out_label),
                 ops=[("N", "vin"), ("S", [["V1"]]), ("N", "sw"), ("S", [["Bsw"]]), ("H", lref), ("S", out_shunts),
                      ("H", "Vinj"), ("S", [[rt, rb]])]),
            dict(label="error amplifier (gm) and its network Ro, Rc + Cc, Cp; reference with soft start",
                 ops=[("N", "ref"), ("S", [["Vref"]]), ("N", "comp"), ("S", [["Bea"], ["Ro"], ["Rc", "Cc"], ["Cp"]])]),
            dict(label="sampling double pole at fsw/2 (Ridley) and the peak-current modulator with slope compensation",
                 ops=[("N", "fhi"), ("S", [["Bfh"]]), ("H", "Rf"), ("H", "Lf"), ("S", [["Cf"]]), ("N", "d"), ("S", [["Bd"]])])]
    keys = ["vinp", "vop", "lp", "coutp", "fswp", "ksp", "serefp", "rtp", "rbp", "esrp", "rldp", "dcrp"]
    src = {"vinp": "vin", "vop": "vo", "lp": "l", "coutp": "cout", "fswp": "fsw", "ksp": "ks", "serefp": "se_ref",
           "rtp": "rfbt", "rbp": "rfbb", "esrp": "esr", "rldp": "rload", "dcrp": "dcr"}
    dirs = []
    if n > 1:
        dirs.append(".step param case 1 %d 1" % n)
    else:
        dirs.append(".param case=1")
    for k in keys:
        vals = [c[src[k]] for c in cases]
        dirs.append(".param " + (_table(k, vals) if len(set(vals)) > 1 else "%s=%s" % (k, g(vals[0]))))
    dirs += [".param gm=%s ri=%s ro=%s rc=%s cc=%s cp=%s ilim=3.5 dmax=%s" % (
        g(comp["gm"]), g(comp["ri"]), g(comp["ro"]), g(comp["rc"]), g(comp["cc"]), g(comp["cp"]), g(ASSUMED_LMR["dmax"])),
        ".param ts=1/fswp se=ksp*serefp d0=vop/vinp mc=1+se/((vinp-vop)/lp) qp=1/(pi*(mc*(1-d0)-0.5))",
        ".param cf=1n lf=1/((pi*fswp)**2*cf) rf=sqrt(lf/cf)/qp"]
    if step:
        c0 = cases[0]
        dirs += [".param tss=%s t1=%s t2=%s tr=%s dip=%s" % (g(LMR_TSS[1]), g(c0["t1"]), g(c0["t2"]), g(ASSUMED_LMR["load_slew_s"]),
                                                             g(c0["dip"])),
                 ".tran 0 %s 0 %s" % (g(c0["t2"] + 0.4e-3), g(0.2e-6))]
    else:
        # the modulator's slope term (se - V(out)/2L) changes sign far above the set point: the operating point is started at
        # the set point so the solver does not find that second, non-physical solution (d at its limit)
        dirs += [".nodeset V(out)={vop}", ".ac dec 40 10 3Meg"]
    notes = ["averaged peak-current-mode model of the LMR51420 (survey_circuits.py docstring): fitted to ti-lmr51420-datasheet "
             "Figure 9-6 (p20); gm, Ri scales; Ro, Rc, Cc fitted; Cp, KS assumed",
             "loop gain T = -V(out)/V(fbx) (Vinj in series at the top of the divider)" if not step else
             "start-up over the soft start (Vref ramp, tSS p5), then the load step dip at t1 and back at t2"]
    return dict(title=title, notes=notes, rows=rows, elements=els, directives=dirs)


def board_desc(comp):
    """The three bucks switching on the shared 12 V node with every capacitor of the netlist (sv_board_12v)."""
    import datasheet as DS  # noqa: PLC0415
    import input12v as I  # noqa: PLC0415
    n = nl()
    pos = _load("part_positions.json")["parts"]
    els, dirs = {}, []
    # input network: adapter, cable, C64, FB11, C70 C71 at the bead, then the chain along x
    els["V1"] = ("adp", "0", "PWL(0 0 100u 12)")
    els["Lcable"] = ("adp", "a", "%s" % g(I.ASSUME["l_central_uh"] * 1e-6))
    els["Rcable"] = ("a", "con", "%s" % g(I.ASSUME["r_central_ohm"]))
    cv = {r: I.cap_corners(r)["typ"] * 1e-6 for r in ("C64", "C70", "C71", "C60", "C61", "C62", "C89")}
    for r, node in (("C64", "con"), ("C70", "n12"), ("C71", "n12"), ("C60", "n17"), ("C61", "n18"), ("C62", "n19"), ("C89", "n21")):
        els[r] = (node, "0", "%s Rser=%s" % (g(cv[r]), g(ESR_PART[1])))   # no ESL: 0.5 nH is 3 mohm at 1 MHz, and
        # with it LTspice adds a parallel capacitance that resonates at GHz and forces picosecond steps
    els["XFB11"] = ("con", "n12", BEAD_SUB)
    chain = [("n12", "n17", "FB11", "U17"), ("n17", "n18", "U17", "U18"), ("n18", "n19", "U18", "U19"), ("n19", "n21", "U19", "U21")]
    dist = {}
    for a, b, pa, pb in chain:
        d = abs(pos[pb]["x_mm"] - pos[pa]["x_mm"])
        dist[b] = d
        els["Ltr" + b[1:]] = (a, b, "{ktr*%s+1p} Rser=1m" % g(d * 1e-9))
    i21 = _load("regulators.json")["regulators"]["U21"]["load"]["typ_a"] + 0.0002
    els["RinU21"] = ("n21", "0", g(12.0 / i21))
    rows = [dict(label="12 V input: adapter (V1), cable (assumed, input12v.ASSUME), C64 at CON2, the bead FB11 (TDK model), C70 C71",
                 ops=[("N", "adp"), ("S", [["V1"]]), ("H", "Lcable"), ("H", "Rcable"), ("S", [["C64"]]), ("H", "XFB11"),
                      ("S", [["C70"], ["C71"]])]),
            dict(label="12 V rail along the board: trace inductance (ktr nH/mm x the x-distance), each converter's input "
                       "capacitor and input current, U21's input",
                 ops=[("N", "n12"), ("H", "Ltr17"), ("S", [["C60"], ["Bin17"]]), ("H", "Ltr18"), ("S", [["C61"], ["Bin18"]]),
                      ("H", "Ltr19"), ("S", [["C62"], ["Bin19"]]), ("H", "Ltr21"), ("S", [["C89"], ["RinU21"]])])]
    rails = _load("bucks.json")["rails"]
    se = 0.75 * LMR_TABLE_12V["Y"][0] / LMR_TABLE_12V["Y"][1]
    fsw = DS.LMR_FSW["Y"]["typ"]
    meas = []
    for k, (ref, b) in enumerate(BUCKS.items()):
        tag = ref[1:]
        r = rails[b["rail"]]
        o = r["output_ripple"]
        rt, rb = ohm(b["rt"], n), ohm(b["rb"], n)
        vo = 0.6 * (rt + rb) / rb
        nin = "n" + tag
        els["Bin" + tag] = (nin, "0", "I=V(qd%s)*I(%s)" % (tag, b["l"]))
        els["Bsw" + tag] = ("sw" + tag, "0", "V=V(qd%s)*V(%s)" % (tag, nin))
        els["Rds" + tag] = ("sw" + tag, "swx" + tag, g((DS.LMR_RDS_HS + DS.LMR_RDS_LS) / 2))
        els[b["l"]] = ("swx" + tag, "o" + tag, "33u Rser=%s" % g(DS.IND_DCR_MAX))
        els["Co" + tag] = ("o" + tag, "0", "%s Rser=%s" % (g(o["c_typ_uF"] * 1e-6), g(ESR_PART[1] / max(1, len(o["caps"])) + ESR_PLANE[1])))
        els["Rl" + tag] = ("o" + tag, "0", g(vo / r["load_a"]["typ"]))
        els[b["rt"]] = ("o" + tag, "fb" + tag, g(rt))
        els[b["rb"]] = ("fb" + tag, "0", g(rb))
        els["Vref" + tag] = ("ref" + tag, "0", "PWL(0 0 %s 0.6)" % g(BOARD_TSS))
        els["Bea" + tag] = ("0", "comp" + tag, "I=gm*(V(ref%s)-V(fb%s))" % (tag, tag))
        els["Ro" + tag] = ("comp" + tag, "0", "{ro}")
        els["Rc" + tag] = ("comp" + tag, "cc" + tag, "{rc}")
        els["Cc" + tag] = ("cc" + tag, "0", "{cc}")
        els["Cp" + tag] = ("comp" + tag, "0", "{cp}")
        els["Vclk" + tag] = ("clk" + tag, "0", "PULSE(0 1 {ph%s} 2n 2n %s %s)" % (tag, g(_DS.LMR_TON_MIN), g(1 / fsw)))
        els["Vramp" + tag] = ("ramp" + tag, "0", "PULSE(0 %s {ph%s} %s 4n 0 %s)" % (g(se * ASSUMED_LMR["ri"] / fsw), tag, g(1 / fsw - 8e-9), g(1 / fsw)))
        # the latch: q is set by the clock when the error amplifier asks for current (else the cycle is skipped, as the
        # part does at light load), held for the 70 ns blanking (tON_MIN), then reset by the peak-current comparator or the
        # current limit; it holds its state through qd, a 1 ns RC copy of itself that also drives the switch
        els["Bq" + tag] = ("q" + tag, "0", "V=if(V(clk{t})>0.5&(V(qd{t})>0.5|V(comp{t})>I({l})*ri+V(ramp{t})),1,if(I({l})*ri+V(ramp{t})>V(comp{t}),0,if(I({l})>ilim,0,if(V(qd{t})>0.5,1,0)))) tripdv=0.5 tripdt=1n"
                           .format(t=tag, l=b["l"]))
        els["Rq" + tag] = ("q" + tag, "qd" + tag, "1k")
        els["Cq" + tag] = ("qd" + tag, "0", "1p")
        rows.append(dict(label="%s %s buck, power stage: switch (q), RDS(on), %s 33 uH (DCR max), output capacitance (typical, "
                               "derated), load (typical), divider %s %s" % (ref, b["rail"], b["l"], b["rt"], b["rb"]),
                         ops=[("N", "sw" + tag), ("S", [["Bsw" + tag]]), ("H", "Rds" + tag), ("H", b["l"]),
                              ("S", [["Co" + tag], ["Rl" + tag], [b["rt"], b["rb"]]])]))
        rows.append(dict(label="%s control: soft-start reference, error amplifier and network, clock (70 ns blanking = tON_MIN), "
                               "slope ramp, peak-current latch" % ref,
                         ops=[("N", "ref" + tag), ("S", [["Vref" + tag]]), ("N", "comp" + tag),
                              ("S", [["Bea" + tag], ["Ro" + tag], ["Rc" + tag, "Cc" + tag], ["Cp" + tag]]),
                              ("N", "clk" + tag), ("S", [["Vclk" + tag]]), ("N", "ramp" + tag), ("S", [["Vramp" + tag]]),
                              ("N", "q" + tag), ("S", [["Bq" + tag]]), ("H", "Rq" + tag), ("S", [["Cq" + tag]])]))
        meas += [".meas TRAN rip_o%s PP V(o%s) FROM 1.4m TO 1.6m" % (tag, tag),
                 ".meas TRAN ripi_%s PP I(%s) FROM 1.4m TO 1.6m" % (tag, b["l"]),
                 ".meas TRAN avg_o%s AVG V(o%s) FROM 1.4m TO 1.6m" % (tag, tag),
                 ".meas TRAN vmax_o%s MAX V(o%s) FROM 0 TO 1.6m" % (tag, tag),
                 ".meas TRAN ipk_%s MAX I(%s) FROM 0 TO 1.6m" % (tag, b["l"]),
                 ".meas TRAN t90_o%s WHEN V(o%s)=%s RISE=1" % (tag, tag, g(0.9 * vo))]
    for node in ("con", "n12", "n17", "n18", "n19", "n21"):
        meas.append(".meas TRAN rip_%s PP V(%s) FROM 1.4m TO 1.6m" % (node, node))
    for r in ("C64", "C70", "C71", "C60", "C61", "C62", "C89"):
        meas.append(".meas TRAN irms_%s RMS I(%s) FROM 1.4m TO 1.6m" % (r, r))
    ph = {"17": (0, 0, 0), "18": (0, 0, 1 / (3 * fsw)), "19": (0, 0, 2 / (3 * fsw))}
    dirs = [".include mpz2012s101at000_p.mod", ".step param case 1 3 1",
            ".param " + _table("ktr", [0, TRACE_NH_PER_MM, TRACE_NH_PER_MM])]
    for tag, v in ph.items():
        dirs.append(".param " + _table("ph" + tag, v))
    dirs += [".param gm=%s ri=%s ro=%s rc=%s cc=%s cp=%s ilim=3.5" % (g(comp["gm"]), g(comp["ri"]), g(comp["ro"]), g(comp["rc"]),
                                                                      g(comp["cc"]), g(comp["cp"]))]
    # save only what the measurements read: every node and current of 4.6 ms of switching is gigabytes
    save = ["V(o%s)" % t for t in ("17", "18", "19")] + ["I(%s)" % BUCKS["U" + t]["l"] for t in ("17", "18", "19")]
    save += ["V(%s)" % n for n in ("con", "n12", "n17", "n18", "n19", "n21")]
    save += ["I(%s)" % r for r in ("C64", "C70", "C71", "C60", "C61", "C62", "C89", "Lcable")]
    dirs += [".save " + " ".join(save)] + meas + [".tran 0 1.6m 0 20n uic"]
    notes = ["case 1: one 12 V node (ktr 0), clocks in phase; case 2: %.1f nH/mm of trace, in phase; case 3: trace, clocks a third "
             "of a period apart (free-running converters drift between the two)" % TRACE_NH_PER_MM,
             "the TDK bead model is .include'd from %s (fetched by tools/fetch_sources.py; TDK's terms forbid copying it here)" % BEAD_MOD]
    return dict(title="ana-01 audit: the three LMR51420 bucks switching on the shared 12 V node with every 12 V capacitor (sv_board_12v)",
                notes=notes, rows=rows, elements=els, directives=dirs), dist


def hotplug_desc():
    """The hot plug with the whole input network and FB11 (sv_hotplug_fb11)."""
    import hotplug_circuit as H  # noqa: PLC0415
    import input12v as I  # noqa: PLC0415
    pos = _load("part_positions.json")["parts"]
    tab = H.q_table()
    els = {"V1": ("adp", "0", "PULSE(0 %s 0 1n 1n 1)" % g(I.VIN_MAX)),
           "Lcable": ("adp", "a", "{lc}"), "Rcable": ("a", "con", "{rc}"),
           "C64": ("con", "0", tab), "XFB11": ("con", "n12", BEAD_SUB), "C70": ("n12", "0", tab), "C71": ("n12", "0", tab)}
    chain = [("n12", "n17", "FB11", "U17", "C60"), ("n17", "n18", "U17", "U18", "C61"), ("n18", "n19", "U18", "U19", "C62"),
             ("n19", "n21", "U19", "U21", "C89")]
    ops = [("N", "n12")]
    for a, b, pa, pb, cref in chain:
        d = abs(pos[pb]["x_mm"] - pos[pa]["x_mm"])
        els["Ltr" + b[1:]] = (a, b, "%s Rser=1m" % g(TRACE_NH_PER_MM * d * 1e-9))
        els[cref] = (b, "0", tab if cref != "C89" else g(farad("C89") * H.corner_scale()))
        ops += [("H", "Ltr" + b[1:]), ("S", [[cref]])]
    pairs = [(l, r) for l in I.ASSUME["l_uh"] for r in (0.03, 0.10, 0.40)]
    rows = [dict(label="adapter step to %.1f V behind the cable (assumed range), C64 at CON2, the bead FB11 (TDK model), C70 C71" % I.VIN_MAX,
                 ops=[("N", "adp"), ("S", [["V1"]]), ("H", "Lcable"), ("H", "Rcable"), ("S", [["C64"]]), ("H", "XFB11"),
                      ("S", [["C70"], ["C71"]])]),
            dict(label="the 12 V rail along the board (0.7 nH/mm assumed) with C60, C61, C62 and C89", ops=ops)]
    dirs = [".include mpz2012s101at000_p.mod", ".step param case 1 %d 1" % len(pairs),
            ".param " + _table("lc", [l * 1e-6 for l, _ in pairs]), ".param " + _table("rc", [r for _, r in pairs]),
            ".meas TRAN vpk_con MAX V(con)", ".meas TRAN vpk_n12 MAX V(n12)", ".meas TRAN vpk_n21 MAX V(n21)",
            ".meas TRAN ipk MAX I(Lcable)", ".tran 0 60u 0 5n"]
    notes = ["each 10 uF part is the charge table of hotplug_circuit.py (the vendor DC-bias curve at the least-capacitance corner); "
             "C89 constant; the bead is TDK's small-signal model (0 A bias: the 1 to 10 A of the plug-in saturates a real bead, "
             "which lowers its impedance: the result brackets with the committed jack (bead open) and input (bead shorted) cases)",
             "the TDK bead model is .include'd from %s" % BEAD_MOD]
    return dict(title="ana-01 audit: hot plug of the 12 V input with the whole input network and FB11 (sv_hotplug_fb11)",
                notes=notes, rows=rows, elements=els, directives=dirs), pairs


# ---- LDO circuits ------------------------------------------------------------------------------------------------------
LDOS = {"U22": dict(family="LD39200", out="/5V", rt="R43", rb="R44", cff="C96", vref=0.5),
        "U23": dict(family="LD39200", out="/1V8", rt="R45", rb="R46", cff="C97", vref=0.5),
        "U24": dict(family="LD39200", out="/3V3A", rt="R47", rb="R48", cff="C99", vref=0.5),
        "U25": dict(family="LD39200", out="/3V3D", rt=None, rb=None, cff=None, vref=0.5),
        "U20": dict(family="LP5907", out="/3V0", rt=None, rb=None, cff=None, vref=LP_STEP["vref"]),
        "U39": dict(family="LP5907", out="/fpga/adc/3V0", rt=None, rb=None, cff=None, vref=LP_STEP["vref"]),
        "U21": dict(family="TPS7A49", out="/10V", rt="R306", rb="R307", cff="C309", vref=_DS.TPS_VFB)}


def ldo_params(ref, fit):
    """Typical loop parameters of a board LDO and its corners (each a dict for ldo_T)."""
    import datasheet as DS  # noqa: PLC0415
    spec = LDOS[ref]
    rg = _load("regulators.json")["regulators"][ref]
    cap = rg["capacitance"]
    n = nl()
    vo = rg["vout_v"]["typ"]
    if spec["rt"]:
        rt, rb = ohm(spec["rt"], n), ohm(spec["rb"], n)
        cff = farad(spec["cff"], n)
    else:
        rb = 100e3
        rt = rb * (vo / spec["vref"] - 1.0)     # internal divider (a scale: only the ratio enters)
        cff = 0.0
    ityp, imax = rg["load"]["typ_a"], rg["load"]["max_a"]
    ncap = max(1, cap.get("n_parts", 0) or round(cap["nominal_uF"] / 10.0) or 1)
    if spec["family"] == "LD39200":
        a0, gp = ASSUMED_LD["a0"], 2 * max(ityp, 1e-3) / ASSUMED_LD["vov"]
        fa, fg = fit["ld39200"]["fa"], fit["ld39200"]["fg"]
        ron = (DS.LD_VDO["max"] / DS.LD_IOUT_MAX, DS.LD_VDO["typ"] / DS.LD_IOUT_MAX)
        ilim = 3.5
    else:
        f = fit["lp5907" if spec["family"] == "LP5907" else "tps7a49"]["45.0"]
        gp = 1.0
        beta_hf = 1.0 if cff else rb / (rb + rt)
        a0 = f["G"] / (beta_hf * gp)
        fa, fg = 1e12, f["fg"]
        if spec["family"] == "LP5907":
            ron = (DS.LP_VDO_MAX / DS.LP_IOUT_MAX, 0.5 * DS.LP_VDO_MAX / DS.LP_IOUT_MAX)
            ilim = DS.LP_ISC_MIN * 1.5
        else:
            ron = (DS.TPS_VDO["max"] / DS.TPS_IOUT_MAX, DS.TPS_VDO["typ"] / DS.TPS_IOUT_MAX)
            ilim = 0.3
    base = dict(rt=rt, rb=rb, cff=cff, a0=a0, gp=gp, fa=fa, fg=fg, vo=vo, vref=spec["vref"], ron=ron, ilim=ilim,
                ityp=ityp, imax=imax, vin=rg["vin_v"], family=spec["family"])
    behind = cap.get("behind_beads_uF", 0.0) or 0.0
    corners = []
    for ck, c, eidx in (("min", cap["c_min_shown_uF"] or cap["c_min_upper_uF"], 2), ("typ", cap["c_typ_uF"], 1),
                        ("max", cap["c_max_uF"], 0), ("typ+behind beads", cap["c_typ_uF"] + behind, 1),
                        ("nominal (the plot's basis)", cap["nominal_uF"], 1)):
        if ck == "typ+behind beads" and not behind:
            continue
        esr = ESR_PART[eidx] / ncap + ESR_PLANE[eidx]
        for load in ("typ", "max"):
            corners.append(dict(base, ckey=ck, cout=max(c, 0.05) * 1e-6, esr=esr, load=load,
                                rload=vo / (ityp if load == "typ" else imax)))
    return base, corners


def ldo_desc(ref, corners, step, title):
    spec = LDOS[ref]
    b = corners[0]
    rt_name = spec["rt"] or "Rdt" + ref[1:]
    rb_name = spec["rb"] or "Rdb" + ref[1:]
    els = {"V1": ("vin", "0", "{vinp}"),
           "Bpass": ("vin", "out", "I=max(0,min(min(gp*V(g),(V(vin)-V(out))/ron),ilim))"),
           "Cout": ("out", "0", "{coutp} Rser={esrp}"),
           "Rload": ("out", "0", "{rldp}"),
           rt_name: ("fbx", "adj", g(b["rt"])),
           rb_name: ("adj", "0", g(b["rb"])),
           "Vref": ("ref", "0", g(b["vref"])),
           "Bea": ("0", "ea", "I=gma*(V(ref)-V(adj))"),
           "Rea": ("ea", "0", "{rea}"),
           "Cea": ("ea", "0", "{cea}"),
           "Bg": ("gi", "0", "V=V(ea)"),
           "Rg": ("gi", "g", "1k"),
           "Cg": ("g", "0", "{cg}")}
    fb_chain = [[rt_name, rb_name]]
    if b["cff"]:
        els[spec["cff"]] = ("fbx", "adj", g(b["cff"]))
    els["Vinj"] = ("fbx", "out", "0" if step else "0 AC 1")
    if step:
        els["Bstep"] = ("out", "0", "I=dip*limit((time-t1)/tr,0,1)")
    ops_fb = [("H", "Vinj"), ("S", fb_chain)]
    if b["cff"]:
        ops_fb = [("H", "Vinj"), ("S", [[rt_name, rb_name]]), ("H", spec["cff"])]
        # the feed-forward capacitor sits across the top resistor: drawn as a series part from fbx to adj after the chain
    rows = [dict(label="%s: input, pass device (transconductance, dropout resistance Ron, limit), output capacitance (the net's "
                       "parts, derated, ESR), load%s" % (ref, ", load step" if step else ""),
                 ops=[("N", "vin"), ("S", [["V1"]]), ("H", "Bpass"),
                      ("S", [["Cout"], ["Rload"]] + ([["Bstep"]] if step else []))] + ops_fb),
            dict(label="error amplifier (gain gma Rea, pole Rea Cea), gate pole (Rg Cg), reference",
                 ops=[("N", "ref"), ("S", [["Vref"]]), ("N", "ea"), ("S", [["Bea"], ["Rea"], ["Cea"]]), ("N", "gi"),
                      ("S", [["Bg"]]), ("H", "Rg"), ("S", [["Cg"]])])]
    n = len(corners)
    gma = 1e-3
    vals = {"vinp": [c["vinp"] for c in corners], "coutp": [c["cout"] for c in corners], "esrp": [c["esr"] for c in corners],
            "rldp": [c["rload"] for c in corners]}
    dirs = [".step param case 1 %d 1" % n if n > 1 else ".param case=1"]
    for k, v in vals.items():
        dirs.append(".param " + (_table(k, v) if len(set(v)) > 1 else "%s=%s" % (k, g(v[0]))))
    dirs.append(".param gma=%s rea=%s cea=%s cg=%s gp=%s ron=%s ilim=%s" % (
        g(gma), g(b["a0"] / gma), g(1.0 / (2 * math.pi * b["fa"] * b["a0"] / gma)), g(1.0 / (2 * math.pi * b["fg"] * 1e3)),
        g(b["gp"]), g(b["ron"][0]), g(b["ilim"])))
    if step:
        dirs += [".param t1=300u tr=1u dip=%s" % g(b["imax"] - b["ityp"]), ".tran 0 600u 0 0.2u"]
    else:
        dirs.append(".ac dec 40 10 30Meg")
    notes = ["behavioural %s (survey_circuits.py docstring); loop gain T = -V(out)/V(fbx)" % b["family"] if not step else
             "behavioural %s: DC operating point (the regulator settles from t = 0) at each input and load, then a load step to "
             "the maximum load at 300 us" % b["family"]]
    return dict(title=title, notes=notes, rows=rows, elements=els, directives=dirs)


def ldo_cases(ref, fit, step):
    base, corners = ldo_params(ref, fit)
    if not step:
        for c in corners:
            c["vinp"] = base["vin"]["typ"]
        return corners
    out = []
    for vk in ("typ", "min"):
        for c in corners:
            if c["ckey"] in ("typ",) and c["load"] == "typ":
                out.append(dict(c, vinp=base["vin"][vk], vkey=vk))
    return out


# ---- the set of circuits -----------------------------------------------------------------------------------------------
def all_descs():
    fit = json.loads(FIT.read_text())
    comp = fit["buck"]["comp"]
    out = {}
    # anchor: the sheet's example (500 kHz) and the two 1.1 MHz rows of Table 9-2
    ax = anchor_case()
    ay = [dict(a, ks=0.75, se_ref=LMR_TABLE_12V["Y"][0] / LMR_TABLE_12V["Y"][1], dcr=0.03 + 0.1, rload=a["vo"] / a["i_typ"]) for a in ANCHOR_Y]
    out["sv_buck_anchor_loop"] = buck_desc("anchor", [ax] + ay, comp, False, ("Lx", "Rfbt", "Rfbb"), "the sheet's COUT",
                                           "ana-01 audit: LMR51420 averaged model on the sheet's own designs (case 1 Figure 9-6, "
                                           "500 kHz; cases 2, 3 Table 9-2, 1.1 MHz): the anchor")
    axs = dict(ax, rload=ax["vo"] / ax["i_hi"], t1=LMR_TSS[1] + 1e-3, t2=LMR_TSS[1] + 1.3e-3, dip=-(ax["i_hi"] - ax["i_lo"]))
    out["sv_buck_anchor_step"] = buck_desc("anchor", [axs], comp, True, ("Lx", "Rfbt", "Rfbb"), "the sheet's COUT",
                                           "ana-01 audit: LMR51420 averaged model, Figure 9-6 load step (1.5 A to 0.5 A at t1, back at t2)")
    for ref, b in BUCKS.items():
        cs = chosen_buck_cases(ref, comp)
        ps = [c["p"] for c in cs]
        out["sv_buck_%s_loop" % ref.lower()] = buck_desc(ref, ps, comp, False, (b["l"], b["rt"], b["rb"]),
                                                          "derated sum of the net's capacitors",
                                                          "ana-01 audit: %s (%s) loop gain, LMR51420 averaged model with the board's "
                                                          "33 uH and derated COUT: typical, worst and one-at-a-time corners" % (ref, b["rail"]))
        r = _load("bucks.json")["rails"][b["rail"]]
        steps = []
        for c in step_cases(cs):
            p = dict(c["p"], t1=LMR_TSS[1] + 1.5e-3, t2=LMR_TSS[1] + 2.5e-3, dip=r["load_a"]["max"] - r["load_a"]["typ"])
            steps.append(p)
        out["sv_buck_%s_step" % ref.lower()] = buck_desc(ref, steps, comp, True, (b["l"], b["rt"], b["rb"]),
                                                          "derated sum of the net's capacitors",
                                                          "ana-01 audit: %s (%s) start-up and load step (typical to maximum load), "
                                                          "typical, worst-margin and weakest one-at-a-time corners" % (ref, b["rail"]))
    out["sv_board_12v"], _ = board_desc(comp)
    out["sv_hotplug_fb11"], _ = hotplug_desc()
    for ref in LDOS:
        out["sv_ldo_%s_loop" % ref.lower()] = ldo_desc(ref, ldo_cases(ref, fit, False), False,
                                                        "ana-01 audit: %s (%s) loop gain, behavioural %s with the board's output "
                                                        "network: capacitance and ESR corners at typical and maximum load"
                                                        % (ref, LDOS[ref]["out"], LDOS[ref]["family"]))
        out["sv_ldo_%s_step" % ref.lower()] = ldo_desc(ref, ldo_cases(ref, fit, True), True,
                                                        "ana-01 audit: %s (%s) DC operating point at the typical and lowest input, "
                                                        "then the load step to the maximum load" % (ref, LDOS[ref]["out"]))
    return out


def files():
    out = {}
    for name, d in all_descs().items():
        asc, syms = SP.asc_and_symbols(d)
        out[name + ".cir"] = SP.cir_text(d)
        out[name + ".asc"] = asc
        out.update(syms)
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    if "--fit" in argv:
        fit_all()
        if "--only-fit" in argv:
            return 0
    check = "--check" in argv
    ok = True
    for fn, text in files().items():
        p = SIM / fn
        if check:
            if not p.exists() or p.read_text() != text:
                print(f"{p.relative_to(ROOT)} is stale")
                ok = False
        else:
            p.write_text(text)
    if not check:
        print("wrote %d files to %s" % (len(files()), SIM.relative_to(ROOT)))
    else:
        print("survey circuits: " + ("check ok" if ok else "stale"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
