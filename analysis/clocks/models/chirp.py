"""CLK-03: tuning voltage, chirp tracking, settling after the ramp start and the flyback of the PLL U1 / U7 / U10, as fitted.

Two parts:

1. The tuning voltage each chirp of `spec/chirp.yaml` needs (the band 5.60 to 5.90 GHz of REQ-01 and the as-built sweep from 5.20 GHz,
   N1), at -40, 25 and 85 C, against the HMC431LP4's band (5.5 to 6.1 GHz, p1) and tune range (0 to 10 V, p1), U7's output swing
   (TLV172 p9) and the charge pump's specified range (0.5 V to VP - 0.5 V, ADF4158 p4). Static: the VCO curve of `loop` only.

2. A large-signal time simulation of every chirp at both PFD cases (`simulate`), run over three repetitions so the last one starts
   after a flyback as the board does. The flyback is a step of the whole sweep (300 or 800 MHz) and can push the phase detector into
   cycle slips, the charge pump out of its compliance, U7 into slew or onto a rail and the VCO off its curve, where a linear settling
   time no longer holds. The simulation keeps each of those limits and records where it hits them; `linear_settle` gives the linear
   loop's own answer (the closed loop of `loop.transfers`, inverted to time), and each row compares the two and says where the linear
   one stops holding.

The behavioural model, one PFD period at a time (sub-steps of about 5 ns inside it):
  - the PFD and charge pump: phase error phi (in PFD cycles) sampled once per PFD period, mean current ICP x phi over the period;
    phi wraps by one cycle at +-1 (a cycle slip of the tri-state PFD, A-PFDW); no cycle slip reduction (A-CSR);
  - the charge-pump compliance: either the full current up to the rails ("ideal") or a current that falls linearly to zero over the
    last 0.5 V to each rail ("soft"); the sheet gives the current only inside 0.5 V to VP - 0.5 V (A-CPC); VCP is held in 0 to VP;
  - the filter: C14 (+ U7's 4 pF) at CP, C10 in series with R4 (R4 || R2 when SW1 is closed, A-SW1D);
  - U7: closed-loop gain A0 / (1 + A0 R5 / (R5 + R6)) with the one pole GBW x R5 / (R5 + R6), slew-limited at 10 V/us (TLV172 p9),
    held inside its output swing (95 mV from each rail, the 10V rail at its lowest, p9);
  - the VCO: f(Vtune) at 25 C in two readings of p2 (the smoothed frequency curve, the sensitivity curve integrated), shifted by
    0.8 MHz/C (p1) to the case temperature (A-KVT); the tune port's own pole (at about 60 MHz, p4) is left out (A-PORT);
  - the reference: the programmed staircase, from the decoded words (CLK-02): start, step, steps, step time, delay. One cycle is the
    ramp and then the delay at the start frequency (Delay Between Ramps, sheet p29, Figure 39); the repetition is ramp + delay.

"Settled" is |f - f_programmed| below one ramp step (the words' own frequency resolution, CLK-02): no sheet or requirement sets a
settling tolerance for this board, so the settling rows are a flag, not a fail, when it is missed. The ADF4158's own digital lock
detect (24 PFD cycles under 15 ns, LDP = 0, p19) is reported beside it. The 40 MHz PFD is the board as built (main); 20 MHz is a
special case, never the board. Nothing here is imported from a sibling domain.
"""
from __future__ import annotations

import math
import pathlib
import sys
from typing import Any

import numpy as np
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
for _p in (ROOT / "tools", ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import analysis_kit as AK  # noqa: E402
import limits as LIM  # noqa: E402
from . import loop as LOOP  # noqa: E402
from . import registers as REG  # noqa: E402

ADF, HMC, TLV = LOOP.ADF, LOOP.HMC, LOOP.TLV
TABLE = AK.Constants()
c = TABLE.const

HMC_F_MIN_GHZ = c("hmc431_f_min_ghz", 5.5, HMC, 1, "Frequency Range 5.5 - 6.1 GHz", symbol="Frequency Range")
HMC_F_MAX_GHZ = c("hmc431_f_max_ghz", 6.1, HMC, 1, "Frequency Range 5.5 - 6.1 GHz", symbol="Frequency Range")
HMC_VT_MIN_V = c("hmc431_vtune_min_v", 0.0, HMC, 1, "Tune Voltage (Vtune) 0 to 10 V", symbol="Tune Voltage")
U7_SR_V_PER_US = c("tlv172_slew_rate_v_per_us", 10.0, TLV, 9, "SR Slew rate 10 V/us typ, G = +1", symbol="Slew rate")
LD_WINDOW_NS = c("adf4158_ld_window_ns", 15.0, ADF, 19, "LDP = 0: 24 consecutive PFD cycles of 15 ns before digital lock detect is set",
                 symbol="Lock Detect Precision")
LD_CYCLES = c("adf4158_ld_cycles", 24, ADF, 19, "LDP = 0: 24 consecutive PFD cycles of 15 ns before digital lock detect is set",
              symbol="consecutive")
DELAY_PAGE = c("adf4158_delay_between_ramps_page", 29, ADF, 29, "Delay Between Ramps: a delay between bursts in sawtooth mode "
               "(Figure 39); ramp delay fast lock 'useful for sawtooth ramps to mitigate the frequency overshoot'", source_kind="derived")

DT_TARGET_S = 5e-9          # sub-step; a test shows the results do not move at 1 ns
PERIODS = 3                 # chirp repetitions simulated; the last is measured, the one before checks it is periodic
TEMPS_C = (LOOP.VCO_T_MIN_C, 25.0, LOOP.VCO_T_MAX_C)
GAIN_CORNERS = ("slow", "nominal", "fast")        # ICP x (1 -+ tol) with C14, C10 x (1 +- tol)
COMPLIANCE = ("ideal", "soft")
KV_READINGS = ("slope", "sens")             # the VCO curve: the smoothed frequency curve, or the sensitivity curve integrated
SMOOTH_SIGMA_V = 0.15                       # Gaussian smoothing of the digitised frequency curve (A-KVT); a test bounds its residual
SW1_DELAY = (False, True)

ASSUMPTIONS = [
    {"id": "A-PFDW", "what": "the PFD and charge pump as a sampled phase error: mean current ICP x phi per PFD period, phi wrapping by one "
     "cycle at +-1 (a cycle slip)", "why": "the usual behavioural model of a tri-state PFD; the sheet gives no large-signal model"},
    {"id": "A-CSR", "what": "cycle slip reduction is not modelled", "why": "it is enabled (R2 DB28) but its conditions are not all met "
     "(code 14, not the minimum; the duty is not known, CLK-02), and the sheet does not give its current steps in a usable form; without "
     "it the flyback is slower or equal, so the settling is on the safe side"},
    {"id": "A-CPC", "what": "outside 0.5 V to VP - 0.5 V the charge-pump current is either kept (ideal) or falls linearly to zero at the "
     "rail (soft); both are simulated", "why": "the sheet specifies ICP only inside that range (p4); the truth lies between or beyond"},
    {"id": "A-SW1D", "what": "in the ramp delay SW1 is either open or closed (R2 || R4) at the programmed current; both are simulated",
     "why": "R7 sets ramp delay fast lock while R4 selects the ramp divider; the sheet says fast lock does not work in ramp mode (p32)"},
    {"id": "A-U7T", "what": "U7 in time: one closed-loop pole at GBW x R5 / (R5 + R6), the typical 10 V/us slew rate (G = +1) and the "
     "95 mV output swing from each rail", "why": "the sheet's typical figures (p9); the slew rate at a gain of 2 is taken as the same"},
    {"id": "A-PORT", "what": "the VCO follows U7's output at once: the tune port pole (about 60 MHz, p4) and its 10 uA leakage are left out",
     "why": "60 times above U7's 5 MHz pole; the linear model (loop) keeps it"},
    {"id": "A-KVT", "what": "the VCO frequency against Vtune in two readings, both searched: the digitised 25 C frequency curve (p2) "
     f"smoothed with a {SMOOTH_SIGMA_V:g} V Gaussian, and the sensitivity curve (p2) integrated and set to the frequency curve by least "
     "squares; each shifted by 0.8 MHz/C (p1) to the case temperature",
     "why": "the curves are typical; the straight-line joins of the digitised points put a step in Kv every 0.25 V, which a ramp turns "
     "into false tracking errors, so the curve is smoothed (inside its reading of +-10 MHz, a test checks)"},
    {"id": "A-TOL", "what": "settled means |f - f_programmed| below one ramp step (the words' resolution: 200 kHz for the as-built chirp "
     "at 40 MHz, 7.5 kHz for the planning chirp)", "why": "no sheet or requirement sets a settling tolerance for this board; the "
     "ADF4158's lock detect (p19) is reported beside it"},
    {"id": "A-RAILS", "what": "VP (5V through FB2) and U7's 10V at their lowest of the power hand-over's ambient case",
     "why": "the least headroom for the charge pump and U7"},
]


# ------------------------------------------------------------------------------------------------ inputs
def chirp_inputs() -> dict[str, dict[str, Any]]:
    """The decoded ramp of every chirp at each PFD case (CLK-02), the case's charge-pump code and the chirp's status."""
    reg = REG.analyse()
    spec = yaml.safe_load(REG.CHIRP_YAML.read_text())
    out = {}
    for key, case in reg["cases"].items():
        f = case["fields"]
        out[key] = dict(chirp=case["chirp"], pfd_case=case["pfd_case"], pfd_status=case["pfd_status"],
                        chirp_status=spec["chirps"][case["chirp"]]["status"], pfd_hz=f["pfd_hz"], start_hz=f["start_hz"],
                        step_hz=f["step_hz"], steps=f["steps"], timer_s=f["timer_s"], delay_s=f["delay_s"], ramp_s=f["ramp_s"],
                        sweep_hz=f["sweep_hz"], stop_hz=f["stop_hz"], cp_code=f["cp_code"], ldp=f["ldp"], rset=reg["rset_ohm"],
                        ramp_mode=f["ramp_mode"])
    return out


def band_req() -> tuple[float, float]:
    """REQ-01, spec/targets.yaml design.freq_min_ghz and freq_max_ghz."""
    t = yaml.safe_load((ROOT / "spec" / "targets.yaml").read_text())["design"]
    return float(t["freq_min_ghz"]["value"]), float(t["freq_max_ghz"]["value"])


def prf_min_hz() -> float:
    """REQ-08: the smallest repetition rate that samples the platform Doppler for any beam (spec/limits.yaml)."""
    return float(LIM.value(LIM.load(), "prf_min_any_beam_hz"))


# ------------------------------------------------------------------------------------------------ the static tuning voltage
def tuning(f_lo_ghz: float, f_hi_ghz: float, rails: dict[str, float]) -> dict[str, Any]:
    """Vtune and VCP over a span at -40, 25 and 85 C against every range that bounds them."""
    parts = LOOP.loop_parts()
    gain = 1 + parts["r6"] / parts["r5"]
    pts = []
    for f in np.linspace(f_lo_ghz, f_hi_ghz, 61):
        for t in TEMPS_C:
            v = float(LOOP.vtune_at(f, t))
            pts.append(dict(f_ghz=float(f), t_c=t, vtune=v, vcp=v / gain))
    ok = [p for p in pts if not math.isnan(p["vtune"])]
    off_curve = [p for p in pts if math.isnan(p["vtune"])]
    u7_lo, u7_hi = LOOP.U7_SWING_V, rails["v10_min"] - LOOP.U7_SWING_V
    cp_lo, cp_hi = LOOP.CP_EDGE_V, rails["vp_min"] - LOOP.CP_EDGE_V
    vmin = min(ok, key=lambda p: p["vtune"])
    vmax = max(ok, key=lambda p: p["vtune"])
    edges = {(p["f_ghz"], p["t_c"]): p["vtune"] for p in ok if p["f_ghz"] in (f_lo_ghz, f_hi_ghz) or
             math.isclose(p["f_ghz"], f_lo_ghz) or math.isclose(p["f_ghz"], f_hi_ghz)}
    return dict(points=pts, vmin=vmin, vmax=vmax, off_curve=off_curve, edges=edges,
                u7_out=(u7_lo, u7_hi), vco_tune=(HMC_VT_MIN_V, LOOP.VCO_VT_MAX_V), cp_range=(cp_lo, cp_hi),
                u7_vcm_max=rails["v10_min"] - LOOP.U7_VCM_HEAD_V,
                cp_out=[p for p in ok if not (cp_lo < p["vcp"] < cp_hi)],
                u7_out_bad=[p for p in ok if not (u7_lo < p["vtune"] < u7_hi)],
                vco_bad=[p for p in ok if not (HMC_VT_MIN_V <= p["vtune"] <= LOOP.VCO_VT_MAX_V)])


# ------------------------------------------------------------------------------------------------ the VCO curve in time
_GRID_V = 0.005


def vco_tables() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """(Vtune grid, f Hz at 25 C) for each reading of A-KVT, on a 5 mV grid over the digitised span 0.04 to 9.96 V."""
    v_pts, f_pts = LOOP._FV[:, 0], LOOP._FV[:, 1] * 1e9
    pad = int(4 * SMOOTH_SIGMA_V / _GRID_V) + 1
    g = np.arange(v_pts[0] - pad * _GRID_V, v_pts[-1] + pad * _GRID_V + _GRID_V / 2, _GRID_V)
    f = np.interp(g, v_pts, f_pts)
    lo, hi = g < v_pts[0], g > v_pts[-1]
    f[lo] = f_pts[0] + (g[lo] - v_pts[0]) * (f_pts[1] - f_pts[0]) / (v_pts[1] - v_pts[0])     # the end segments carried on
    f[hi] = f_pts[-1] + (g[hi] - v_pts[-1]) * (f_pts[-1] - f_pts[-2]) / (v_pts[-1] - v_pts[-2])
    k = np.exp(-0.5 * (np.arange(-pad, pad + 1) * _GRID_V / SMOOTH_SIGMA_V) ** 2)
    fs = np.convolve(f, k / k.sum(), mode="same")
    keep = (g >= v_pts[0] - 1e-9) & (g <= v_pts[-1] + 1e-9)
    gv, slope = g[keep], fs[keep]
    kv = LOOP.kv_sens(gv)
    sens = np.concatenate([[0.0], np.cumsum((kv[1:] + kv[:-1]) / 2 * np.diff(gv))])
    sens = sens + np.mean(f_pts - np.interp(v_pts, gv, sens))
    return {"slope": (gv, slope), "sens": (gv, sens)}


def vtune_on(table: tuple[np.ndarray, np.ndarray], f_hz: float, t_c: float) -> float:
    gv, fv = table
    g = f_hz + LOOP.VCO_DRIFT_HZ_PER_C * (t_c - 25.0)
    return math.nan if not (fv[0] <= g <= fv[-1]) else float(np.interp(g, fv, gv))


# ------------------------------------------------------------------------------------------------ the time simulation
def corner_set(parts: dict, icp_a: float) -> list[dict[str, Any]]:
    """Every corner of the large-signal run: VCO temperature, VCO-curve reading, loop-gain corner, compliance model, SW1 in the delay."""
    out = []
    ctol = (LOOP.C14_TOL, LOOP.C10_TOL)
    for t in TEMPS_C:
        for kv in KV_READINGS:
            for g in GAIN_CORNERS:
                s = {"slow": -1, "nominal": 0, "fast": 1}[g]
                for comp in COMPLIANCE:
                    for sw in SW1_DELAY:
                        out.append(dict(t_c=t, kv=kv, gain=g, compliance=comp, sw1_delay=sw, icp=icp_a * (1 + s * LOOP.ICP_TOL),
                                        c1=parts["c14"] * (1 - s * ctol[0]) + LOOP.U7_CIN_CM_F, c2=parts["c10"] * (1 - s * ctol[1]),
                                        label=f"VCO {t:g} C ({kv} curve), {g} loop gain (ICP {'x%.3f' % (1 + s * LOOP.ICP_TOL)}), "
                                              f"{comp} compliance, SW1 {'closed' if sw else 'open'} in the delay"))
    return out


def schedule(ch: dict, periods: int = PERIODS) -> dict[str, Any]:
    """The programmed frequency per PFD period: `periods` cycles of ramp then delay, starting locked at the start frequency."""
    pfd = ch["pfd_hz"]
    pps = int(round(ch["timer_s"] * pfd))
    n_ramp = ch["steps"] * pps
    n_delay = int(round(ch["delay_s"] * pfd))
    ramp = ch["start_hz"] + ch["step_hz"] * (np.arange(n_ramp) // pps)
    cyc = np.concatenate([ramp, np.full(n_delay, ch["start_hz"])])
    in_delay = np.concatenate([np.zeros(n_ramp, bool), np.ones(n_delay, bool)])
    return dict(target=np.tile(cyc, periods), in_delay=np.tile(in_delay, periods), n_ramp=n_ramp, n_delay=n_delay,
                n_cycle=n_ramp + n_delay, periods=periods)


def simulate(target: np.ndarray, in_delay: np.ndarray, pfd_hz: float, corners: list[dict], rails: dict[str, float],
             parts: dict | None = None, dt_target: float = DT_TARGET_S, record_from: int = 0) -> dict[str, np.ndarray]:
    """The behavioural loop over the PFD periods of `target` (Hz), for every corner at once. Records, per PFD period from `record_from`,
    the VCO frequency, VCP, Vtune, the sampled phase error and whether a cycle slip, U7 slew or U7 clipping happened in it."""
    parts = parts or LOOP.loop_parts()
    m = len(corners)
    sub = max(1, int(round(1.0 / pfd_hz / dt_target)))
    dt = 1.0 / pfd_hz / sub
    beta = parts["r5"] / (parts["r5"] + parts["r6"])
    a0 = 10 ** (LOOP.U7_A0_TYP_DB / 20)
    g_eff = a0 / (1 + a0 * beta)
    tau = 1.0 / (2 * math.pi * LOOP.U7_GBW_HZ * beta)
    decay = math.exp(-dt / tau)
    sr_dv = U7_SR_V_PER_US * 1e6 * dt
    vp, v10 = rails["vp_min"], rails["v10_min"]
    vo_lo, vo_hi = LOOP.U7_SWING_V, v10 - LOOP.U7_SWING_V
    edge = LOOP.CP_EDGE_V
    icp = np.array([x["icp"] for x in corners])
    c1 = np.array([x["c1"] for x in corners])
    c2 = np.array([x["c2"] for x in corners])
    tc = np.array([x["t_c"] for x in corners])
    soft = np.array([x["compliance"] == "soft" for x in corners])
    sw = np.array([x["sw1_delay"] for x in corners])
    r_open = np.full(m, parts["r4"])
    r_closed = np.where(sw, parts["r4"] * parts["r2"] / (parts["r4"] + parts["r2"]), parts["r4"])
    tabs = vco_tables()
    (gv_s, fv_s), (gv_k, fv_k) = tabs["slope"], tabs["sens"]
    use_sens = np.array([x.get("kv", "slope") == "sens" for x in corners])
    shift = LOOP.VCO_DRIFT_HZ_PER_C * (tc - 25.0)
    # locked at the first target
    vo = np.array([vtune_on(tabs[x.get("kv", "slope")], target[0], x["t_c"]) for x in corners])
    if np.isnan(vo).any():
        raise ValueError("the start frequency is off the VCO curve at a corner temperature")
    vcp = vo / g_eff
    vc = vcp.copy()
    phi = np.zeros(m)
    n = len(target)
    nrec = n - record_from
    rec = {k: np.empty((nrec, m), np.float32) for k in ("f", "vcp", "vo", "phi")}
    for k in ("slip", "slew", "clip"):
        rec[k] = np.zeros((nrec, m), bool)
    def exact(r):
        """The filter over one sub-step with the current held, exactly: x' = A x + B i with A = [[-a, a], [b, -b]], a = 1 / (R c1),
        b = 1 / (R c2); A^2 = -(a + b) A gives exp(A dt) = I + A (1 - e) / lam and its integral dt I + A (dt - (1 - e) / lam) / lam."""
        a, b = 1.0 / (r * c1), 1.0 / (r * c2)
        lam = a + b
        e = np.exp(-lam * dt)
        p = (1.0 - e) / lam
        q = (dt - p) / lam
        return dict(p11=1 - a * p, p12=a * p, p21=b * p, p22=1 - b * p, g1=(dt - a * q) / c1, g2=(b * q) / c1)

    ex_open, ex_closed = exact(r_open), exact(r_closed)
    f = np.where(use_sens, np.interp(vo, gv_k, fv_k), np.interp(vo, gv_s, fv_s)) - shift
    for k in range(n):
        ft = target[k]
        ex = ex_closed if in_delay[k] else ex_open
        cur = icp * phi
        scale = np.where(cur > 0, np.clip((vp - vcp) / edge, 0.0, 1.0), np.clip(vcp / edge, 0.0, 1.0))
        cur = np.where(soft, cur * scale, cur)
        slip = np.zeros(m, bool)
        slew = np.zeros(m, bool)
        clip = np.zeros(m, bool)
        kn = dt * pfd_hz / ft
        for _ in range(sub):
            v0 = vcp
            vcp, vc = (ex["p11"] * vcp + ex["p12"] * vc + ex["g1"] * cur, ex["p21"] * vcp + ex["p22"] * vc + ex["g2"] * cur)
            vcp = np.clip(vcp, 0.0, vp)
            want = g_eff * 0.5 * (v0 + vcp)                                # U7's input over the sub-step
            dv = (want - vo) * (1.0 - decay)
            big = np.abs(dv) > sr_dv
            slew |= big
            vo = vo + np.clip(dv, -sr_dv, sr_dv)
            lo, hi = vo < vo_lo, vo > vo_hi
            clip |= lo | hi
            vo = np.clip(vo, vo_lo, vo_hi)
            f_new = np.where(use_sens, np.interp(vo, gv_k, fv_k), np.interp(vo, gv_s, fv_s)) - shift
            phi = phi + (ft - 0.5 * (f + f_new)) * kn                  # trapezoid over the sub-step
            f = f_new
            up, dn = phi >= 1.0, phi <= -1.0
            slip |= up | dn
            phi = phi - up + dn
        j = k - record_from
        if j >= 0:
            rec["f"][j], rec["vcp"][j], rec["vo"][j], rec["phi"][j] = f, vcp, vo, phi
            rec["slip"][j], rec["slew"][j], rec["clip"][j] = slip, slew, clip
    rec["dt"] = dt
    rec["sub"] = sub
    return rec


def _settle_index(err: np.ndarray, tol: float) -> int:
    """Index after the last sample with |err| > tol (0 when it never exceeds, len when the last one does)."""
    bad = np.nonzero(np.abs(err) > tol)[0]
    return 0 if len(bad) == 0 else int(bad[-1]) + 1


def _lock_detect(phi: np.ndarray, tpfd: float) -> int | None:
    """PFD periods until 24 consecutive periods under 15 ns of phase error (ADF4158 digital lock detect, LDP = 0, p19); None if never."""
    ok = np.abs(phi) * tpfd < LD_WINDOW_NS * 1e-9
    run = 0
    for i, x in enumerate(ok):
        run = run + 1 if x else 0
        if run >= LD_CYCLES:
            return i + 1
    return None


def measure(ch: dict, sch: dict, rec: dict, rails: dict, j: int, cycle: int) -> dict[str, Any]:
    """Every figure of one corner `j` over the cycle `cycle` (0-based within the record)."""
    tpfd = 1.0 / ch["pfd_hz"]
    nr, nd = sch["n_ramp"], sch["n_delay"]
    a = cycle * sch["n_cycle"]
    seg = slice(a, a + sch["n_cycle"])
    tgt = sch["target"][-rec["f"].shape[0]:][seg]
    f = rec["f"][seg, j].astype(float)
    phi = rec["phi"][seg, j].astype(float)
    vcp = rec["vcp"][seg, j].astype(float)
    vo = rec["vo"][seg, j].astype(float)
    # the reference: in the ramp the mean of the programmed staircase (a step's level plus half a step at the end of its period),
    # in the delay the start frequency
    ref = tgt + np.where(np.arange(len(tgt)) < nr, ch["step_hz"] / 2, 0.0)
    err = f - ref
    tol = ch["step_hz"]
    # the ramp: settling after its start (the transient, sought in the first half), then tracking and linearity once settled; an
    # error above one step in the second half is tracking (the VCO curve's shape), reported as such and not as settling
    er = err[:nr]
    h = nr // 2
    i_rs = _settle_index(er[:h], tol)
    ramp_settled = i_rs < h
    t = (np.arange(nr) + 1) * tpfd
    half = slice(h, nr)
    if ramp_settled:
        fit = np.polyfit(t[i_rs:] - t[i_rs], f[i_rs:nr] - f[i_rs], 1)
        dev = (f[i_rs:nr] - f[i_rs]) - np.polyval(fit, t[i_rs:] - t[i_rs])
        lin_dev = float(np.max(np.abs(dev)))
        track_pk = float(np.max(np.abs(er[i_rs:])))
        track_rms = float(np.sqrt(np.mean(er[i_rs:] ** 2)))
    else:
        lin_dev = track_pk = track_rms = math.nan
    fit_all = np.polyfit(t, f[:nr] - f[0], 1)
    lin_dev_all = float(np.max(np.abs(f[:nr] - f[0] - np.polyval(fit_all, t))))
    track_half_pk = float(np.max(np.abs(er[half])))
    fit_h = np.polyfit(t[half] - t[h], f[half] - f[h], 1)
    lin_dev_half = float(np.max(np.abs(f[half] - f[h] - np.polyval(fit_h, t[half] - t[h]))))
    # the delay: the flyback
    ed = err[nr:]
    i_fb = _settle_index(ed, tol)
    fb_settled = i_fb < nd
    ld = _lock_detect(phi[nr:], tpfd)
    cp_lo, cp_hi = LOOP.CP_EDGE_V, rails["vp_min"] - LOOP.CP_EDGE_V

    def regions(s: slice) -> dict[str, Any]:
        out_cp = (vcp[s] <= cp_lo) | (vcp[s] >= cp_hi)
        return dict(slips=int(rec["slip"][seg, j][s].sum()), cp_out_s=float(out_cp.sum() * tpfd), slew_s=float(rec["slew"][seg, j][s].sum() * tpfd),
                    clip_s=float(rec["clip"][seg, j][s].sum() * tpfd))

    return dict(
        ramp_settle_s=float(i_rs * tpfd) if ramp_settled else math.inf, ramp_settled=ramp_settled,
        ramp_err_at_start_hz=float(er[0]), track_pk_hz=track_pk, track_half_pk_hz=track_half_pk, ramp_err_mid_hz=float(er[h - 1]), track_rms_hz=track_rms, lin_dev_hz=lin_dev, lin_dev_all_hz=lin_dev_all, lin_dev_half_hz=lin_dev_half,
        phi_ramp_cycles=float(np.mean(phi[half])), phi_ramp_ns=float(np.mean(phi[half]) * tpfd * 1e9),
        fb_settle_s=float(i_fb * tpfd) if fb_settled else math.inf, fb_settled=fb_settled, fb_err_end_hz=float(ed[-1]),
        fb_peak_hz=float(ed[np.argmax(np.abs(ed))]), fb_lock_detect_s=None if ld is None else ld * tpfd,
        f_min_hz=float(f.min()), f_max_hz=float(f.max()), vtune_min=float(vo.min()), vtune_max=float(vo.max()),
        vcp_min=float(vcp.min()), vcp_max=float(vcp.max()), ramp_regions=regions(slice(0, nr)), delay_regions=regions(slice(nr, None)),
        err_series=err, f_series=f, vtune_series=vo, vcp_series=vcp, phi_series=phi)


# ------------------------------------------------------------------------------------------------ the linear answer
def linear_error(pfd_case: str, f_ghz: float, t_c: float, kind: str, t: np.ndarray, sw1: bool = False,
                 df: float = 2e3, fmax: float = 40e6) -> np.ndarray | None:
    """Frequency error of the linear loop (`loop.transfers`, nominal parts), per unit of input: for kind "step" a unit frequency step,
    for kind "ramp" a unit slope (Hz/s), by the cosine transform e(t) = (2 / pi) int Re[E(jw) X(jw)] cos(wt) dw of the causal
    response, with E = 1 / (1 + T). None when the linear loop is unstable there (the transform then does not converge)."""
    f = np.arange(df / 2, fmax, df)
    tr = LOOP.transfers(pfd_case, f_ghz, t_c, f=f, sw1=sw1)
    m = LOOP.margins_from(tr["open"] / tr["k"], np.array([tr["k"]]), f)
    if not (m["pm"][0] > 0 and m["gm"][0] > 0):
        return None
    s = 2j * np.pi * f
    x = tr["vco"] / s if kind == "step" else tr["vco"] / s ** 2
    re = np.real(x)
    out = np.empty(len(t))
    for i in range(0, len(t), 256):
        tt = t[i:i + 256]
        out[i:i + 256] = 4 * df * (np.cos(2 * np.pi * np.outer(tt, f)) @ re)
    return out


def linear_settle(pfd_case: str, f_ghz: float, t_c: float, kind: str, amount: float, tol: float, t_max: float,
                  sw1: bool = False) -> float | None:
    """Time for the linear loop's error after a step (amount in Hz) or a ramp start (amount in Hz/s) to stay under tol; None if the
    linear loop is unstable there, inf if it does not settle within t_max."""
    t = np.linspace(0.0, t_max, 1501)[1:]
    e = linear_error(pfd_case, f_ghz, t_c, kind, t, sw1)
    if e is None:
        return None
    i = _settle_index(e * amount, tol)
    return math.inf if i >= len(t) else float(t[i - 1]) if i > 0 else 0.0


# ------------------------------------------------------------------------------------------------ the analysis
def _row(case: str, key: str, name: str, value: Any, unit: str, limit: str, page: int | None, status: str, note: str, **extra) -> dict:
    return dict(case=case, id=key, field=name, value=value, unit=unit, limit=limit, page=page, status=status, note=note, **extra)


def _us(x: float | None) -> str:
    if x is None:
        return "none (the linear loop is unstable there)"
    return "not within the window" if math.isinf(x) else f"{x * 1e6:.2f} us"


def run_case(ch: dict, parts: dict, rails: dict) -> dict[str, Any]:
    """The large-signal run of one chirp at one PFD case over every corner, and its figures."""
    icp = REG.icp(ch["cp_code"], ch["rset"])
    cs = corner_set(parts, icp)
    sch = schedule(ch)
    rec_from = (sch["periods"] - 2) * sch["n_cycle"]
    rec = simulate(sch["target"], sch["in_delay"], ch["pfd_hz"], cs, rails, parts, record_from=rec_from)
    out = []
    for j, cn in enumerate(cs):
        last = measure(ch, sch, rec, rails, j, 1)
        prev = measure(ch, sch, rec, rails, j, 0)
        periodic = float(np.max(np.abs(last["err_series"] - prev["err_series"])))
        out.append(dict(corner=cn, m=last, periodic_hz=periodic))
    return dict(corners=out, schedule=dict(n_ramp=sch["n_ramp"], n_delay=sch["n_delay"], n_cycle=sch["n_cycle"], periods=sch["periods"]),
                dt=rec["dt"], sub=rec["sub"], icp_a=icp)


def _typ(res: dict) -> dict:
    """The typical corner: VCO at 25 C on the sensitivity curve (the sheet's Kv, as CLK-01's typical), nominal loop gain, ideal
    compliance, SW1 open."""
    return next(x for x in res["corners"] if x["corner"]["t_c"] == 25.0 and x["corner"]["kv"] == "sens" and x["corner"]["gain"] == "nominal"
                and x["corner"]["compliance"] == "ideal" and not x["corner"]["sw1_delay"])


def _worst(res: dict, key: str, settled_key: str | None = None, err_key: str | None = None) -> dict:
    def score(x):
        m = x["m"]
        if settled_key and not m[settled_key]:
            return (1, abs(m[err_key]))
        v = m[key]
        return (0, -math.inf if v is None or (isinstance(v, float) and math.isnan(v)) else v)
    return max(res["corners"], key=score)


def _trace(x: dict, tpfd: float, n_ramp: int, max_pts: int = 4000) -> dict[str, list]:
    """A decimated trace of a corner's last cycle (time from the ramp start) and a full-resolution window around the flyback."""
    m = x["m"]
    n = len(m["f_series"])
    st = max(1, n // max_pts)
    t = (np.arange(n) + 1) * tpfd
    lo, hi = max(0, n_ramp - int(2e-6 / tpfd)), n
    return dict(t_us=(t[::st] * 1e6).round(4).tolist(), err_mhz=(m["err_series"][::st] / 1e6).round(6).tolist(),
                vtune_v=m["vtune_series"][::st].round(4).tolist(), vcp_v=m["vcp_series"][::st].round(4).tolist(),
                fb_t_us=((t[lo:hi] - n_ramp * tpfd) * 1e6).round(4).tolist(), fb_err_mhz=(m["err_series"][lo:hi] / 1e6).round(6).tolist(),
                fb_vtune_v=m["vtune_series"][lo:hi].round(4).tolist(), fb_vcp_v=m["vcp_series"][lo:hi].round(4).tolist(),
                fb_phi=m["phi_series"][lo:hi].round(4).tolist())


def _strip(x: dict) -> dict:
    m = {k: v for k, v in x["m"].items() if not k.endswith("_series")}
    return dict(corner={k: v for k, v in x["corner"].items()}, m=m, periodic_hz=x["periodic_hz"])


def analyse() -> dict[str, Any]:
    parts = LOOP.loop_parts()
    rails = LOOP.rail_minima()
    req = band_req()
    prf_min = prf_min_hz()
    chs = chirp_inputs()
    out: dict[str, Any] = dict(assumptions=ASSUMPTIONS, rails=rails, band_req_ghz=req, prf_min_hz=prf_min, tuning={}, cases={}, rows=[])
    for key, ch in chs.items():
        f_lo, f_hi = ch["start_hz"] / 1e9, ch["stop_hz"] / 1e9
        tun = tuning(f_lo, f_hi, rails)
        out["tuning"][key] = {k: v for k, v in tun.items() if k != "points"}
        res = run_case(ch, parts, rails)
        tpfd = 1.0 / ch["pfd_hz"]
        typ, rows = _typ(res), []
        pname = ch["pfd_case"]
        label = "40 MHz as built" if pname == "main" else "20 MHz special (not the board as built)"
        if ch["chirp"] == "host250":
            label += "; the 250 us chirp runs only in TEST_MUX = 1, where the ADF4158 is not programmed: the words as the code would compute"
        elif ch["chirp"] == "planning":
            label += "; the planning chirp (1 ms ramp, 10 us delay and the sawtooth are placeholders)"
        add = lambda *a, **kw: rows.append(_row(key, *a, pfd_status=ch["pfd_status"], **kw))  # noqa: E731
        # --- the band
        vco_ok = HMC_F_MIN_GHZ <= f_lo and f_hi <= HMC_F_MAX_GHZ
        add("vco_band", "Sweep against the HMC431LP4 band", f"{f_lo:.3f} to {f_hi:.3f}", "GHz",
            f"{HMC_F_MIN_GHZ:g} to {HMC_F_MAX_GHZ:g} GHz (HMC431LP4 Frequency Range, p1)", 1, "pass" if vco_ok else "fail",
            f"{label}: " + ("inside the band" if vco_ok else f"starts {(HMC_F_MIN_GHZ - f_lo) * 1e3:.0f} MHz below the VCO's band "
                            "(the curve of p2 still reaches it, typical only: N1)" if f_lo < HMC_F_MIN_GHZ else "ends above the band"),
            typ=f_lo, worst=f_lo, corner="the start frequency")
        tol_ghz = ch["step_hz"] / 1e9
        req_ok = req[0] - tol_ghz <= f_lo and f_hi <= req[1] + tol_ghz
        add("req_band", "Sweep against REQ-01", f"{f_lo:.3f} to {f_hi:.3f}", "GHz", f"{req[0]:.2f} to {req[1]:.2f} GHz (REQ-01, "
            "spec/targets.yaml design.freq_min_ghz, freq_max_ghz), to one ramp step", None, "pass" if req_ok else "fail",
            f"{label}: " + (f"the sweep stays in the required band (the rounded words end {(f_hi - req[1]) * 1e6:+.1f} kHz from its top)"
                            if req_ok else
                            f"{max(0.0, req[0] - f_lo) * 1e3:.0f} MHz below and {max(0.0, f_hi - req[1]) * 1e3:.0f} MHz above the "
                            "required band (N1)"), typ=f_hi - f_lo, worst=f_hi - f_lo, corner="the whole sweep")
        # --- the tuning voltage over the sweep and temperature
        vmin, vmax = tun["vmin"], tun["vmax"]
        hard = bool(tun["u7_out_bad"] or tun["vco_bad"] or tun["off_curve"])
        add("vtune", "Tuning voltage over the sweep, -40 to 85 C", f"{vmin['vtune']:.2f} to {vmax['vtune']:.2f}", "V",
            f"U7 output {tun['u7_out'][0]:.3f} to {tun['u7_out'][1]:.2f} V (TLV172 p9, 10V at its lowest); VCO 0 to 10 V (HMC431 p1)", 9,
            "fail" if hard else "pass",
            f"{label}: least {vmin['vtune']:.2f} V at {vmin['f_ghz']:.3f} GHz, {vmin['t_c']:g} C; most {vmax['vtune']:.2f} V at "
            f"{vmax['f_ghz']:.3f} GHz, {vmax['t_c']:g} C" + (f"; {len(tun['off_curve'])} points off the VCO curve" if tun["off_curve"] else ""),
            typ=round(float(LOOP.vtune_at(f_lo)), 3), worst=round(vmin["vtune"], 3), corner=f"{vmin['f_ghz']:.3f} GHz, VCO {vmin['t_c']:g} C")
        cpb = tun["cp_out"]
        add("vcp", "Charge-pump voltage VCP = Vtune / 2 over the sweep, -40 to 85 C", f"{vmin['vcp']:.2f} to {vmax['vcp']:.2f}", "V",
            f"{tun['cp_range'][0]:g} to {tun['cp_range'][1]:.2f} V (ICP specified inside, ADF4158 p4; VP at its lowest); U7 input <= "
            f"{tun['u7_vcm_max']:.2f} V (TLV172 p9)", 4, "flag" if cpb or vmax["vcp"] > tun["u7_vcm_max"] else "pass",
            f"{label}: " + (f"below {tun['cp_range'][0]:g} V from {min(p['f_ghz'] for p in cpb):.3f} to {max(p['f_ghz'] for p in cpb):.3f} GHz "
                            "at " + ", ".join("%g C" % t for t in sorted({p["t_c"] for p in cpb})) + "; there the current is not specified and the "
                            "loop gain of CLK-01 does not hold" if cpb else "inside the specified range everywhere"),
            typ=round(float(LOOP.vtune_at(f_lo)) / 2, 3), worst=round(vmin["vcp"], 3), corner=f"{vmin['f_ghz']:.3f} GHz, VCO {vmin['t_c']:g} C")
        # --- the large-signal run
        wf = _worst(res, "fb_settle_s", "fb_settled", "fb_err_end_hz")
        tm, wm = typ["m"], wf["m"]
        lin_fb = linear_settle(pname, f_lo, 25.0, "step", ch["sweep_hz"], ch["step_hz"], 60e-6)
        reg_t = tm["delay_regions"]
        nonlin_t = [k for k, v in (("cycle slips", reg_t["slips"]), ("charge pump outside 0.5 V to VP - 0.5 V", reg_t["cp_out_s"]),
                                   ("U7 slewing", reg_t["slew_s"]), ("U7 at a rail", reg_t["clip_s"])) if v]
        fb_status = "pass" if all(x["m"]["fb_settled"] for x in res["corners"]) else "flag"
        add("flyback", "Flyback settling within the ramp delay", round(wm["fb_settle_s"] * 1e6, 2) if wm["fb_settled"] else None, "us",
            f"<= {ch['delay_s'] * 1e6:g} us, the ramp delay (words, CLK-02; delay between ramps, ADF4158 p29), to one ramp step "
            f"({ch['step_hz'] / 1e3:.1f} kHz, A-TOL)", DELAY_PAGE, fb_status,
            f"{label}: a {ch['sweep_hz'] / 1e6:.0f} MHz step down. Typical {_us(tm['fb_settle_s'] if tm['fb_settled'] else math.inf)}"
            + ("" if tm["fb_settled"] else " (still %+.0f kHz off at the ramp start)" % (tm["fb_err_end_hz"] / 1e3)) + "; worst "
            + (f"{_us(wm['fb_settle_s'])}" if wm["fb_settled"] else f"not settled: {wm['fb_err_end_hz'] / 1e3:+.0f} kHz off when the next ramp starts")
            + f" at {wf['corner']['label']}. The linear loop at the start frequency would take {_us(lin_fb)}; "
            + (f"it does not hold here: in the typical flyback the loop is non-linear ({', '.join(nonlin_t)})" if nonlin_t else
               "the typical flyback stays linear, so it holds there"),
            typ=None if not tm["fb_settled"] else round(tm["fb_settle_s"] * 1e6, 2),
            worst=None if not wm["fb_settled"] else round(wm["fb_settle_s"] * 1e6, 2), corner=wf["corner"]["label"],
            linear_us=None if lin_fb is None else (math.inf if math.isinf(lin_fb) else round(lin_fb * 1e6, 2)))
        # lock detect after the flyback
        lds = [x["m"]["fb_lock_detect_s"] for x in res["corners"]]
        wl = max(lds, key=lambda v: math.inf if v is None else v)
        add("lock_detect", "Digital lock detect after the flyback (24 PFD cycles under 15 ns)",
            None if wl is None else round(wl * 1e6, 2), "us", f"within the {ch['delay_s'] * 1e6:g} us delay (LDP = {ch['ldp']}, ADF4158 p19)", 19,
            "pass" if wl is not None and wl <= ch["delay_s"] else "flag",
            f"{label}: typical {_us(tm['fb_lock_detect_s'] if tm['fb_lock_detect_s'] is not None else math.inf)}, worst "
            f"{_us(wl if wl is not None else math.inf)}; the part's own lock criterion (phase only), looser than one ramp step. It can assert while the loop is still slipping: "
            "the PFD's one-cycle wrap (A-PFDW) lets a slipping loop pass 24 cycles under 15 ns, so it is information; the flyback row, which holds the frequency to one ramp step, "
            "decides (CK2). The FPGA does not read it (MUXOUT carries the ramp status)", typ=None if tm["fb_lock_detect_s"] is None else round(tm["fb_lock_detect_s"] * 1e6, 2),
            worst=None if wl is None else round(wl * 1e6, 2), corner="the slowest corner")
        # the ramp start
        wr = _worst(res, "ramp_settle_s", "ramp_settled", "ramp_err_mid_hz")
        rm = wr["m"]
        slope = ch["sweep_hz"] / ch["ramp_s"]
        lin_rs = linear_settle(pname, f_lo, 25.0, "ramp", slope, ch["step_hz"], min(ch["ramp_s"], 60e-6))
        frac = rm["ramp_settle_s"] / ch["ramp_s"] if rm["ramp_settled"] else math.nan
        n_uns = sum(1 for x in res["corners"] if not x["m"]["ramp_settled"])
        add("ramp_settle", "Settling after the ramp start", round(rm["ramp_settle_s"] * 1e6, 2) if rm["ramp_settled"] else None, "us",
            f"settles in the first half of the {ch['ramp_s'] * 1e6:g} us ramp to one ramp step ({ch['step_hz'] / 1e3:.1f} kHz, A-TOL); no "
            "requirement sets the usable part of the ramp", None, "pass" if not n_uns else "flag",
            f"{label}: typical {_us(tm['ramp_settle_s'])}"
            + (f" ({tm['ramp_settle_s'] / ch['ramp_s'] * 100:.1f} % of the ramp)" if tm["ramp_settled"] else "") + ", worst "
            + (f"{_us(rm['ramp_settle_s'])} ({frac * 100:.1f} %)" if rm["ramp_settled"] else
               f"not settled at mid-ramp ({rm['ramp_err_mid_hz'] / 1e3:+.0f} kHz there; {n_uns} of {len(res['corners'])} corners)")
            + f" at {wr['corner']['label']}; it includes what is left of the flyback. The linear loop from rest at the start frequency: "
            f"{_us(lin_rs)}. The FPGA samples the whole ramp (control.vhd), so the unsettled part is in the data",
            typ=round(tm["ramp_settle_s"] * 1e6, 2) if tm["ramp_settled"] else None,
            worst=round(rm["ramp_settle_s"] * 1e6, 2) if rm["ramp_settled"] else None, corner=wr["corner"]["label"],
            fraction=None if math.isnan(frac) else round(frac, 4), unsettled_corners=n_uns,
            linear_us=None if lin_rs is None else (math.inf if math.isinf(lin_rs) else round(lin_rs * 1e6, 2)))
        # tracking and linearity
        wk = _worst(res, "track_half_pk_hz")
        add("tracking", "Tracking error in the second half of the ramp (peak)", round(wk["m"]["track_half_pk_hz"] / 1e3, 2), "kHz",
            "no sheet or requirement sets one (the chirp is the user's); flagged above one ramp step", None,
            "pass" if wk["m"]["track_half_pk_hz"] <= ch["step_hz"] else "flag",
            f"{label}: |f - programmed ramp|, typical {tm['track_half_pk_hz'] / 1e3:.2f} kHz, worst {wk['m']['track_half_pk_hz'] / 1e3:.2f} kHz "
            f"at {wk['corner']['label']}; set by how Kv changes along the ramp. On the frequency-curve reading it carries the curve's "
            "reading noise (+-10 MHz on f, A-KVT), so a figure of about one ramp step there is the curve's, not the loop's",
            typ=round(tm["track_half_pk_hz"] / 1e3, 3), worst=round(wk["m"]["track_half_pk_hz"] / 1e3, 3), corner=wk["corner"]["label"])
        wt = max(res["corners"], key=lambda x: x["m"]["lin_dev_all_hz"])
        wh = max(res["corners"], key=lambda x: x["m"]["lin_dev_half_hz"])
        add("linearity", "Chirp linearity: peak deviation from a straight line over the whole ramp (what the FPGA samples)",
            round(wt["m"]["lin_dev_all_hz"] / 1e3, 1), "kHz", "no sheet or requirement sets a linearity limit (the chirp is the user's); "
            "flagged above one ramp step", None, "pass" if wt["m"]["lin_dev_all_hz"] <= ch["step_hz"] else "flag",
            f"{label}: typical {tm['lin_dev_all_hz'] / 1e3:.1f} kHz ({tm['lin_dev_all_hz'] / ch['sweep_hz'] * 1e6:.0f} ppm of the sweep), "
            f"worst {wt['m']['lin_dev_all_hz'] / 1e3:.1f} kHz ({wt['m']['lin_dev_all_hz'] / ch['sweep_hz'] * 1e6:.0f} ppm) at "
            f"{wt['corner']['label']}, both set by the start of the ramp. Over the second half alone: {tm['lin_dev_half_hz'] / 1e3:.2f} kHz "
            f"typical, {wh['m']['lin_dev_half_hz'] / 1e3:.2f} kHz worst"
            + (f". Tracking error once settled: {tm['track_rms_hz'] / 1e3:.2f} kHz rms, {tm['track_pk_hz'] / 1e3:.2f} kHz peak (typical)"
               if tm["ramp_settled"] else ""),
            typ=round(tm["lin_dev_all_hz"] / 1e3, 3), worst=round(wt["m"]["lin_dev_all_hz"] / 1e3, 3), corner=wt["corner"]["label"],
            half_typ_khz=round(tm["lin_dev_half_hz"] / 1e3, 3), half_worst_khz=round(wh["m"]["lin_dev_half_hz"] / 1e3, 3))
        phis = [x["m"]["phi_ramp_ns"] for x in res["corners"]]
        add("ramp_phase", "Phase error at the PFD in the ramp (mean over its second half)", round(tm["phi_ramp_ns"], 3), "ns",
            f"|phi| < 1 PFD period ({tpfd * 1e9:g} ns) for a linear PFD; under {LD_WINDOW_NS:g} ns keeps lock detect (p19)", 19,
            "pass" if max(abs(p) for p in phis) < min(tpfd * 1e9, LD_WINDOW_NS) else "flag",
            f"{label}: the charge pump supplies Ctot x slope / (Kv x 2) to ramp the tune line; {min(phis):.3f} to {max(phis):.3f} ns over "
            "every corner", typ=round(tm["phi_ramp_ns"], 3), worst=round(max(phis, key=abs), 3), corner="largest over every corner")
        # the linear region over the whole cycle
        nl = []
        for x in res["corners"]:
            for part, rg in (("ramp", x["m"]["ramp_regions"]), ("delay", x["m"]["delay_regions"])):
                if rg["slips"] or rg["cp_out_s"] or rg["slew_s"] or rg["clip_s"]:
                    nl.append((x, part, rg))
        def _desc(rg):
            return ", ".join(s for s in (f"{rg['slips']} slips" if rg["slips"] else "",
                                         f"charge pump out of range {rg['cp_out_s'] * 1e6:.2f} us" if rg["cp_out_s"] else "",
                                         f"U7 slewing {rg['slew_s'] * 1e6:.2f} us" if rg["slew_s"] else "",
                                         f"U7 at a rail {rg['clip_s'] * 1e6:.2f} us" if rg["clip_s"] else "") if s)
        tr_r, tr_d = typ["m"]["ramp_regions"], typ["m"]["delay_regions"]
        add("linear_region", "Where the linear loop holds over a cycle", len(nl), "corner-parts",
            "no cycle slip, charge pump inside 0.5 V to VP - 0.5 V (p4), U7 not slewing (10 V/us, p9) and off its rails", 4,
            "pass" if not nl else "flag",
            f"{label}: typical ramp: {_desc(tr_r) or 'linear'}; typical delay: {_desc(tr_d) or 'linear'}. "
            + (f"{len(nl)} of {2 * len(res['corners'])} corner ramp/delay parts leave it" if nl else "every corner stays linear"),
            typ=sum(1 for v in (tr_r, tr_d) if v["slips"] or v["cp_out_s"] or v["slew_s"] or v["clip_s"]), worst=len(nl),
            corner="count over every corner")
        # the frequency the VCO reaches
        fmin = min(res["corners"], key=lambda x: x["m"]["f_min_hz"])
        add("undershoot", "Lowest VCO frequency over the cycle", round(fmin["m"]["f_min_hz"] / 1e9, 4), "GHz",
            f">= {REG.RFIN_MIN_GHZ:g} GHz (RFIN, ADF4158 p4); flagged below {HMC_F_MIN_GHZ:g} GHz (HMC431 band, p1), where only the typical "
            "curve describes the VCO", 1,
            "fail" if fmin["m"]["f_min_hz"] < REG.RFIN_MIN_GHZ * 1e9 else ("pass" if fmin["m"]["f_min_hz"] >= HMC_F_MIN_GHZ * 1e9 else "flag"),
            f"{label}: the flyback overshoots {(ch['start_hz'] - fmin['m']['f_min_hz']) / 1e6:.1f} MHz below the start at "
            f"{fmin['corner']['label']}; typical {typ['m']['f_min_hz'] / 1e9:.4f} GHz "
            f"({(ch['start_hz'] - typ['m']['f_min_hz']) / 1e6:.1f} MHz below)", typ=round(typ["m"]["f_min_hz"] / 1e9, 4), worst=round(fmin["m"]["f_min_hz"] / 1e9, 4),
            corner=fmin["corner"]["label"])
        # repetition
        rep = ch["ramp_s"] + ch["delay_s"]
        add("repetition", "Chirp repetition rate 1 / (ramp + delay)", round(1 / rep, 1), "Hz",
            f">= {prf_min:.1f} Hz (REQ-08, spec/limits.yaml prf_min_any_beam_hz)", None, "pass" if 1 / rep >= prf_min else "fail",
            f"{label}: {ch['ramp_s'] * 1e6:g} us + {ch['delay_s'] * 1e6:g} us = {rep * 1e6:g} us; the delay is "
            f"{ch['delay_s'] / rep * 100:.1f} % of the cycle", typ=round(1 / rep, 1), worst=round(1 / rep, 1), corner="the programmed words")
        per = max(x["periodic_hz"] for x in res["corners"])
        out["cases"][key] = dict(chirp=ch["chirp"], pfd_case=pname, pfd_status=ch["pfd_status"], chirp_status=ch["chirp_status"],
                                 inputs={k: v for k, v in ch.items()}, dt_s=res["dt"], sub=res["sub"], icp_a=res["icp_a"],
                                 schedule=res["schedule"], periodic_hz=per, linear_flyback_s=lin_fb, linear_ramp_s=lin_rs,
                                 corners=[_strip(x) for x in res["corners"]],
                                 traces=dict(typ=_trace(typ, tpfd, res["schedule"]["n_ramp"]), worst_flyback=_trace(wf, tpfd, res["schedule"]["n_ramp"]),
                                             worst_label=wf["corner"]["label"]))
        out["rows"].extend(rows)
    return out


if __name__ == "__main__":
    import time
    t0 = time.time()
    res = analyse()
    for k, v in res["cases"].items():
        print(f"{k:18s} dt {v['dt_s'] * 1e9:.1f} ns periodic {v['periodic_hz'] / 1e3:.2f} kHz lin fb {v['linear_flyback_s']} lin ramp {v['linear_ramp_s']}")
    for r in res["rows"]:
        print(f"  {r['status'].upper():4s} {r['case']:18s} {r['id']:13s} {r['value']} {r['unit']} | {r['note'][:260]}")
    print(f"{time.time() - t0:.0f} s")
