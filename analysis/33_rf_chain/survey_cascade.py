#!/usr/bin/env python3
"""ana-03 audit survey: the full-chain S-parameter cascade of the TX, LO, PLL and receive paths (the model of record).

Swept over 5.4 to 6.0 GHz (corner row freq_info_ghz); every check is judged over the requirement band REQ-01, 5.6 to 5.9
GHz (corner row freq_ghz: `summary`), and the whole sweep is reported beside it as information (`summary_info`).

The dB cascade of level_plan.py adds 50 ohm gains, so it assumes matched stages; this file solves the chain as one
network, so every mismatch between stages is in it. Each part is a two-, three- or four-port S matrix at 50 ohm,
connected port to port; the external ports (the VCO, the PLL pin, the TX port, the mixer legs, the RX ports) are
terminated afterwards, so the unknown reflections (VCO output, PLL pin, TX-port load) are searched over every phase in
one batched solve. Numpy only.

Parts and their models (`MODELS` below, printed into the result):
  vendor files     QPA9501 S2P (U14, scaled to the corner's gain), TRF37A73 S2P (U9, U13), Johanson 5400BL15B050 S3P
                   (U26, U27, U28); the RLC models of passives.py fitted to the Murata files (C48, C57 0.5 pF; L1, L3 choke;
                   the 10/18 pF DC blocks as the 220 pF / 10 nF stand-in parasitics)
  simulated        Z1: the coupled-line 4-port fitted to the openEMS run (sim/coupler_lines.json), with the 2D solve's
                   copper-thickness correction as the strong-coupling corner; every RF route as its segments of
                   analysis 18 (impedance, effective permittivity, length and loss of each segment, the SMA launch pads
                   included); the vias F1, F2 as their openEMS loss (coupler.json lo_path)
  behavioural      VCO U10 (source of the datasheet power behind its return loss), YAT-3A+ U12 and PAT1220 U3 (pads of the
                   datasheet loss and VSWR), SKY65404 U11, U16 (gain, return loss, isolation of Table 4), ADL5802 U29 RF
                   and LO ports (50 ohm differential, return loss), ADF4158 RFINA (any passive load, R10), the TX load
  ideal            the SMA connector bodies U15, P1, P2 (no maker data; their launch pads are in the routes); the star
                   junction node

The corners are the rows of data/corners.yaml (the one corner table); nothing here varies a factor that is not a row.
Compression is not in a linear network: the PA's 1 dB point is judged beside it (behavioural against its supply).

    ./run uv run python analysis/33_rf_chain/survey_cascade.py [--check]

Writes sim/survey_cascade.json. `--check` recomputes and compares, writing nothing.
"""
from __future__ import annotations

import argparse
import cmath
import csv
import itertools
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FILES = ROOT / "datasheets" / "files"
IMP = ROOT / "analysis" / "18_impedance" / "data" / "impedance_2rx.csv"
OUT = HERE / "sim" / "survey_cascade.json"
Z0 = 50.0
C0 = 299792458.0
NPH = 24                                   # phases searched for an unknown reflection (15 degree steps)
CORNERS = yaml.safe_load((HERE / "data" / "corners.yaml").read_text())["factors"]
USED = set()


def K(name: str, end: str = "typ") -> float:
    """A value of the corner table (the only source of a varied factor)."""
    USED.add(name)
    return float(CORNERS[name][end])


def freqs() -> list[float]:
    """The sweep: the information band (5.4 to 6.0 GHz), which holds the judged band (REQ-01, 5.6 to 5.9 GHz)."""
    lo, hi = K("freq_info_ghz", "lo"), K("freq_info_ghz", "hi")
    assert lo <= K("freq_ghz", "lo") and K("freq_ghz", "hi") <= hi
    return [round((lo + k * 0.05) * 1e9) for k in range(int(round((hi - lo) / 0.05)) + 1)]


def in_band(f_ghz: float) -> bool:
    """Inside the judged band (corner row freq_ghz)."""
    return K("freq_ghz", "lo") - 1e-9 <= f_ghz <= K("freq_ghz", "hi") + 1e-9


# ------------------------------------------------------------------------------------------------ vendor files
def read_ts(text: str, n: int):
    unit, fmt, nums = 1.0, "MA", []
    for ln in text.splitlines():
        ln = ln.split("!")[0].strip()
        if not ln:
            continue
        if ln.startswith("#"):
            tok = ln[1:].upper().split()
            unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[tok[0]]
            fmt = tok[2]
            continue
        nums += [float(x) for x in ln.split()]
    per = 1 + 2 * n * n
    fs, ss = [], []
    for k in range(0, len(nums) - per + 1, per):
        rec = nums[k:k + per]
        v = rec[1:]
        m = np.zeros((n, n), complex)
        for i in range(n):
            for j in range(n):
                idx = (j * 2 + i) if n == 2 else (i * n + j)
                a, b = v[2 * idx], v[2 * idx + 1]
                m[i, j] = {"RI": complex(a, b), "MA": cmath.rect(a, math.radians(b)),
                           "DB": cmath.rect(10 ** (a / 20), math.radians(b))}[fmt]
        fs.append(rec[0] * unit)
        ss.append(m)
    return np.array(fs), np.array(ss)


def interp_s(fs, ss, f):
    out = np.zeros(ss.shape[1:], complex)
    for i in range(ss.shape[1]):
        for j in range(ss.shape[2]):
            mag = np.interp(f, fs, np.abs(ss[:, i, j]))
            ph = np.interp(f, fs, np.unwrap(np.angle(ss[:, i, j])))
            out[i, j] = mag * np.exp(1j * ph)
    return out


def vendor():
    with zipfile.ZipFile(FILES / "ti" / "slam237.zip") as z:
        trf = read_ts(z.read(next(n for n in z.namelist() if n.lower().endswith(".s2p"))).decode(errors="ignore"), 2)
    return {"qpa": read_ts((FILES / "qorvo" / "qpa9501.s2p").read_text(errors="ignore"), 2), "trf": trf,
            "bal": read_ts((FILES / "johanson" / "5400bl15b050.s3p").read_text(errors="ignore"), 3)}


VENDOR = vendor()
PASS = json.loads((HERE / "passives.json").read_text())["models"]
CPL = json.loads((HERE / "sim" / "coupler_lines.json").read_text())
LOPATH = json.loads((HERE / "coupler.json").read_text())["lo_path"]


# ------------------------------------------------------------------------------------------------ elements
def series_z(z):
    d = z + 2 * Z0
    return np.array([[z / d, 2 * Z0 / d], [2 * Z0 / d, z / d]], complex)


def one_port(z):
    return np.array([[(z - Z0) / (z + Z0)]], complex)


def tee():
    return np.full((3, 3), 2 / 3, complex) - np.eye(3)


def line(z, er, length_mm, loss_db, f):
    a = (loss_db / 8.686) if length_mm > 0 else 0.0           # nepers over the segment
    g = a + 1j * 2 * math.pi * f * math.sqrt(er) * length_mm * 1e-3 / C0
    d = 2 * z * Z0 * cmath.cosh(g) + (z * z + Z0 * Z0) * cmath.sinh(g)
    s11 = (z * z - Z0 * Z0) * cmath.sinh(g) / d
    s21 = 2 * z * Z0 / d
    return np.array([[s11, s21], [s21, s11]], complex)


def pad(loss_db, gamma):
    t = 10 ** (-loss_db / 20)
    return np.array([[gamma, t], [t, gamma]], complex)


def amp(gain_db, s11, s22, s12_db, phase_deg=-120.0):
    return np.array([[s11, 10 ** (-s12_db / 20) * cmath.exp(1j * math.radians(phase_deg))],
                     [10 ** (gain_db / 20) * cmath.exp(1j * math.radians(phase_deg)), s22]], complex)


def vswr_gamma(v, phase_deg=0.0):
    return (v - 1) / (v + 1) * cmath.exp(1j * math.radians(phase_deg))


def rl_gamma(rl_db, phase_deg=0.0):
    return 10 ** (-rl_db / 20) * cmath.exp(1j * math.radians(phase_deg))


def z_rlc(f, r=0.0, l=0.0, c=None):
    w = 2 * math.pi * f
    return r + 1j * w * l + (1 / (1j * w * c) if c else 0)


def dcblock(f, c_f, esl):
    return series_z(z_rlc(f, PASS["standin"]["esr_ohm"], esl, c_f))


def shunt_c05(f):
    m = PASS["sh05"]
    return one_port(z_rlc(f, m["r_ohm"], m["l_h"], m["c_f"]))


def choke(f, cold_z):
    """The gain block's choke (L1/L3, the RLC fitted to the Murata file: L with its winding capacitance) in series with
    the cold end's impedance to ground."""
    m = PASS["chk99"]
    w = 2 * math.pi * f
    zl = m["r_ohm"] + 1j * w * m["l_h"]
    zc = 1 / (1j * w * m["cp_f"])
    return one_port(zl * zc / (zl + zc) + cold_z)


def cold_end(f, refs):
    """C44 10 pF, C180 100 pF, C179 10 nF (or C53, C213, C206) in parallel, each with the stand-in parasitics."""
    y = 0
    for c in refs:
        y += 1 / z_rlc(f, PASS["standin"]["esr_ohm"], PASS["standin"]["esl_h"], c)
    return 1 / y


def scale21(s, db):
    s = s.copy()
    s[1, 0] *= 10 ** (db / 20)
    return s


def balun(f, extra_db):
    s = interp_s(*VENDOR["bal"], f)
    k = 10 ** (-extra_db / 20)
    s[1:, 0] *= k
    s[0, 1:] *= k
    return s


def z1(f, coupling_db):
    """Z1 4-port: the coupled-line model fitted to the openEMS run of record (35 um copper, sim/coupler_lines.json
    fit_record), its coupling factor scaled (Z0e Z0o held) so that the coupling at 5.8 GHz is the corner's `coupling_db`."""
    p = {k: CPL["fit_record"][k] for k in ("z0e_ohm", "z0o_ohm", "ere", "ero")}
    shift = coupling_db - CPL["record_5p8"]["coupling_db"]
    if abs(shift) > 1e-9:
        zr = math.sqrt(p["z0e_ohm"] * p["z0o_ohm"])
        k = (p["z0e_ohm"] - p["z0o_ohm"]) / (p["z0e_ohm"] + p["z0o_ohm"]) * 10 ** (-shift / 20)
        p["z0e_ohm"], p["z0o_ohm"] = zr * math.sqrt((1 + k) / (1 - k)), zr * math.sqrt((1 - k) / (1 + k))
    lpm = CPL["geometry"]["loss_db_per_mm"]
    ln = CPL["geometry"]["length_mm"] * 1e-3

    def ls(z, er):
        a = lpm * 1e3 / 8.686
        g = (a + 1j * 2 * math.pi * f * math.sqrt(er) / C0) * ln
        d = 2 * z * Z0 * cmath.cosh(g) + (z * z + Z0 * Z0) * cmath.sinh(g)
        return (z * z - Z0 * Z0) * cmath.sinh(g) / d, 2 * z * Z0 / d
    s11e, s21e = ls(p["z0e_ohm"], p["ere"])
    s11o, s21o = ls(p["z0o_ohm"], p["ero"])
    a, t, c, i = (s11e + s11o) / 2, (s21e + s21o) / 2, (s11e - s11o) / 2, (s21e - s21o) / 2
    return np.array([[a, t, c, i], [t, a, i, c], [c, i, a, t], [i, c, t, a]], complex)


def _segments():
    out = {}
    for r in csv.DictReader(open(IMP)):
        if r["board"] != "2rx":
            continue
        out.setdefault(r["net"], []).append(r)
    for n in out:
        out[n].sort(key=lambda r: int(r["seg"]))
    return out


SEGS = _segments()


def route(net, f, reverse=False):
    """The net as its segments of analysis 18 in series (a segment without an impedance, a via region, as its loss)."""
    rows = SEGS.get(net, [])
    mats = []
    for r in (reversed(rows) if reverse else rows):
        ln = float(r["length_mm"] or 0)
        loss = float(r["loss_jlc_db"] or 0)
        if r["z_jlc_ohm"] and r["er_eff"]:
            mats.append(line(float(r["z_jlc_ohm"]), float(r["er_eff"]), ln, loss, f))
        elif loss:
            mats.append(pad(loss, 0))
    return mats


# ------------------------------------------------------------------------------------------------ network solver
class Net:
    def __init__(self):
        self.parts, self.links, self.n = [], [], 0

    def add(self, s, *labels):
        assert s.shape == (len(labels), len(labels)), labels
        self.parts.append((np.asarray(s, complex), labels))

    def chain(self, a, mats, b, tag):
        """Two-ports in series from label a to label b."""
        prev = a
        for k, m in enumerate(mats):
            self.add(m, f"{tag}{k}.1", f"{tag}{k}.2")
            self.link(prev, f"{tag}{k}.1")
            prev = f"{tag}{k}.2"
        self.link(prev, b)

    def link(self, a, b):
        self.links.append((a, b))

    def solve(self, ext):
        labels = [l for _, ls in self.parts for l in ls]
        idx = {l: i for i, l in enumerate(labels)}
        assert len(idx) == len(labels), "a label is used twice"
        n = len(labels)
        S = np.zeros((n, n), complex)
        k = 0
        for s, ls in self.parts:
            m = len(ls)
            S[k:k + m, k:k + m] = s
            k += m
        partner, alias = {}, {}
        for a, b in self.links:
            if a not in idx or b not in idx:          # a link to an external name: that port is the external port
                name, port = (a, b) if a not in idx else (b, a)
                alias[name] = port
                continue
            partner[a], partner[b] = b, a
        ext = [alias.get(l, l) for l in ext]
        internal = [l for l in labels if l in partner]
        missing = set(labels) - set(internal) - set(ext)
        assert not missing, f"unconnected ports {sorted(missing)}"
        e = [idx[l] for l in ext]
        i = [idx[l] for l in internal]
        pos = {l: k for k, l in enumerate(internal)}
        P = np.zeros((len(i), len(i)))
        for l in internal:
            P[pos[l], pos[partner[l]]] = 1.0
        See, Sei, Sie, Sii = S[np.ix_(e, e)], S[np.ix_(e, i)], S[np.ix_(i, e)], S[np.ix_(i, i)]
        return See + Sei @ np.linalg.solve(np.eye(len(i)) - P @ Sii, P @ Sie)


def terminate(S, gammas, a0):
    """b = (I - S G)^-1 S a0 for a batch of reflection sets gammas (..., n) and source waves a0 (n,)."""
    n = S.shape[0]
    G = np.zeros(gammas.shape + (n,), complex)
    idx = np.arange(n)
    G[..., idx, idx] = gammas
    A = np.eye(n) - S @ G
    return np.linalg.solve(A, np.broadcast_to(S @ a0, gammas.shape)[..., None])[..., 0]


# ------------------------------------------------------------------------------------------------ the TX / LO / PLL network
TX_EXT = ["vco", "pll", "ant", "lop", "lon"]


def tx_network(f, c):
    net = Net()
    esl = c["split_esl"] * 1e-9
    r = 16.9
    net.add(tee(), "star.a", "star.b", "star.c")
    net.chain("vco", route("Net-(U10-RFOUT)", f) + [series_z(r + 2j * math.pi * f * esl)], "star.a", "r9")
    net.chain("star.b", [series_z(r + 2j * math.pi * f * esl)] + route("Net-(U12-RF-IN)", f) +
              [pad(c["yat_loss"], c["yat_gamma"])] + route("Net-(U12-RF-OUT)", f) + [dcblock(f, 10e-12, c["dc_esl"])] +
              route("Net-(U14-RFIN)", f) + [scale21(interp_s(*VENDOR["qpa"], f), c["pa_scale"])] +
              route("Net-(U14-RFOUT)", f), "z1.1", "txa")
    net.chain("star.c", [series_z(r + 2j * math.pi * f * esl)] + route("Net-(C11-Pad1)", f) +
              [dcblock(f, 10e-12, c["dc_esl"])] + route("Net-(U1-RFINA)", f), "pll", "pllarm")
    net.add(z1(f, c["z1"]), "z1.1", "z1.2", "z1.3", "z1.4")
    net.chain("z1.2", route("Net-(U15-Pad1)", f), "ant", "txout")
    net.add(one_port(49.9 + 2j * math.pi * f * c["r17_esl"] * 1e-9), "r17")
    net.chain("z1.4", route("Net-(R17-Pad2)", f), "r17", "iso")
    vias = [pad(LOPATH["via_loss_db"]["F1"], 0), pad(LOPATH["via_loss_db"]["F2"], 0)]
    net.chain("z1.3", route("Net-(U3-Pad2)", f) + [pad(c["pat_loss"], c["pat_gamma"])] + route("/LO", f) + vias,
              "bal.1", "lo")
    net.add(balun(f, c["bal_extra"]), "bal.1", "bal.2", "bal.3")
    net.chain("bal.2", route("Net-(U26-OUTP)", f) + [dcblock(f, 10e-12, c["dc_esl"])] + route("Net-(U29-LOIN)", f), "lon", "lon_")
    net.chain("bal.3", route("Net-(U26-OUTN)", f) + [dcblock(f, 10e-12, c["dc_esl"])] + route("Net-(U29-LOIP)", f), "lop", "lop_")
    return net.solve(TX_EXT)


def pa_out_section(f, c):
    """PA output to the TX port (route, Z1 through, route) with R17 and the LO branch terminated: its S21 into 50 ohm."""
    net = Net()
    net.chain("pa", route("Net-(U14-RFOUT)", f), "z1.1", "a")
    net.add(z1(f, c["z1"]), "z1.1", "z1.2", "z1.3", "z1.4")
    net.chain("z1.2", route("Net-(U15-Pad1)", f), "ant", "b")
    net.add(one_port(49.9 + 2j * math.pi * f * c["r17_esl"] * 1e-9), "r17")
    net.chain("z1.4", route("Net-(R17-Pad2)", f), "r17", "iso")
    net.add(one_port(Z0 * (1 + c["pat_gamma"]) / (1 - c["pat_gamma"])), "padin")
    net.chain("z1.3", route("Net-(U3-Pad2)", f), "padin", "cp")
    return net.solve(["pa", "ant"])


def tx_case(name):
    """A corner of the TX/LO/PLL network: 'typ', 'low' (every factor at its end that lowers the levels), 'high'."""
    lo, hi = name == "low", name == "high"
    yat_g = vswr_gamma(K("yat_vswr", "hi" if (lo or hi) else "typ"))
    pat_g = vswr_gamma(K("pat_vswr", "hi" if (lo or hi) else "typ"))
    return dict(
        split_esl=K("split_esl_nh", "hi" if lo else ("lo" if hi else "typ")),
        yat_loss=K("yat_loss_db", "hi" if lo else ("lo" if hi else "typ")), yat_gamma=yat_g,
        dc_esl=K("dcblock_esl_nh", "hi" if lo else ("lo" if hi else "typ")) * 1e-9,
        pa_scale=(K("pa_gain_db", "lo" if lo else ("hi" if hi else "typ")) - K("pa_gain_db", "typ")),
        # the corner row's coupling: the openEMS run of record, weak end (mesh and the pour) for the minima, strong for the maxima
        z1=K("z1_model", "hi" if lo else ("lo" if hi else "typ")),
        r17_esl=K("r17_esl_nh", "hi" if (lo or hi) else "typ"),
        pat_loss=K("pat_loss_db", "hi" if lo else ("lo" if hi else "typ")), pat_gamma=pat_g,
        bal_extra=K("balun_extra_db", "hi" if lo else "typ"),
    )


def leg_gamma(ohm, rl_db=None, sign=1.0):
    g = (ohm - Z0) / (ohm + Z0)
    if rl_db is None:
        return g
    # the mixer port's own mismatch on top of its nominal leg load, as a reflection of the given return loss
    return g + sign * 10 ** (-rl_db / 20) * (1 - abs(g) ** 2)


def phases(mag):
    return mag * np.exp(1j * np.linspace(0, 2 * np.pi, NPH, endpoint=False))


def dbm(p):
    return 10 * np.log10(np.maximum(p, 1e-30)) + 30


def evaluate_tx(S, p_vco_dbm, g_vco, g_pll, g_ant, g_leg):
    """Levels for every combination of the reflection sets: TX into the load, LO into the two legs, the PLL pin's
    voltage as dBm into 50 ohm."""
    V, P, A = np.meshgrid(g_vco, g_pll, g_ant, indexing="ij")
    gam = np.stack([V, P, A, np.full(V.shape, g_leg), np.full(V.shape, g_leg)], axis=-1)
    a0 = np.zeros(5, complex)
    a0[0] = math.sqrt(10 ** ((p_vco_dbm - 30) / 10))
    b = terminate(S, gam, a0)
    p_ant = np.abs(b[..., 2]) ** 2 * (1 - np.abs(A) ** 2)
    p_lo = (np.abs(b[..., 3]) ** 2 + np.abs(b[..., 4]) ** 2) * (1 - abs(g_leg) ** 2)
    # the PLL pin as a generator (as splitter.py): the available power at the pin with the other ports terminated, which
    # the pin's own (unknown) reflection does not change
    g0 = gam.copy()
    g0[..., 1] = 0
    bm = terminate(S, g0, a0)[..., 1]
    e = np.zeros(5, complex)
    e[1] = 1.0
    gs = terminate(S, g0, e)[..., 1]
    p_pll = np.abs(bm) ** 2 / (1 - np.abs(gs) ** 2)
    return dbm(p_ant), dbm(p_lo), dbm(p_pll)


def tx_temperature(t):
    from txdata import PA_GAIN_T_DB, VCO_P_T_DELTA_DB
    from rxdata import interp
    return interp(PA_GAIN_T_DB, t) - PA_GAIN_T_DB[25], interp(VCO_P_T_DELTA_DB, t)


def run_tx():
    sys.path.insert(0, str(HERE))
    out = {"f_ghz": [], "typ": {}, "low": {}, "low_local": {}, "high": {}, "lo_vs_load": {}, "pa": {}}
    keys = ("tx_dbm", "lo_dbm", "pll_dbm")
    for d in ("typ", "low", "low_local", "high"):
        out[d] = {k: [] for k in keys}
    out["lo_vs_load"] = {k: [] for k in ("lo_matched_dbm", "vswr2_min_dbm", "vswr2_max_dbm", "open_min_dbm", "open_max_dbm",
                                         "tx_vswr2_min_dbm", "tx_vswr2_max_dbm")}
    out["leg50"] = {"lo_dbm": []}
    out["pa"] = {"out_typ_dbm": [], "out_section_loss_db": [], "in_typ_dbm": []}
    t_hot, t_local, t_cold = K("t_amb_c", "hi"), K("t_local_c", "hi"), K("t_amb_c", "lo")
    leg = leg_gamma(K("balun_leg_ohm", "typ"))
    z0g = np.array([0j])
    cases = {"typ": tx_case("typ"), "low": tx_case("low"), "high": tx_case("high")}
    for f in freqs():
        out["f_ghz"].append(round(f / 1e9, 3))
        # typical: every reflection at its typical (matched VCO, PLL pin and load)
        S = tx_network(f, cases["typ"])
        t, l, p = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, z0g, leg)
        for k, v in zip(keys, (t, l, p)):
            out["typ"][k].append(round(float(v.ravel()[0]), 3))
        # the TX-port load through Z1's directivity (typical parts)
        _, l2, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, phases(0.333), leg)
        t2, _, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, phases(0.333), leg)
        _, l3, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, phases(K("ant_tx_gamma", "hi")), leg)
        lv = out["lo_vs_load"]
        lv["lo_matched_dbm"].append(round(float(l.ravel()[0]), 3))
        lv["vswr2_min_dbm"].append(round(float(l2.min()), 3)); lv["vswr2_max_dbm"].append(round(float(l2.max()), 3))
        lv["open_min_dbm"].append(round(float(l3.min()), 3)); lv["open_max_dbm"].append(round(float(l3.max()), 3))
        lv["tx_vswr2_min_dbm"].append(round(float(t2.min()), 3)); lv["tx_vswr2_max_dbm"].append(round(float(t2.max()), 3))
        # the balun legs at 50 ohm (the S3P's own reference) instead of 25 ohm
        _, l50, _ = evaluate_tx(S, K("vco_pout_dbm"), z0g, z0g, z0g, leg_gamma(K("balun_leg_ohm", "hi")))
        out["leg50"]["lo_dbm"].append(round(float(l50.ravel()[0]), 3))
        # PA output and the section loss after it
        so = pa_out_section(f, cases["typ"])
        loss = -20 * math.log10(abs(so[1, 0]))
        out["pa"]["out_section_loss_db"].append(round(loss, 3))
        out["pa"]["out_typ_dbm"].append(round(float(t.ravel()[0]) + loss, 3))
        # worst low and high: parts at their ends, temperature, and every phase of the VCO and PLL reflections
        for case, temp in (("low", t_hot), ("low_local", t_local), ("high", t_cold)):
            c = cases["high" if case == "high" else "low"]
            dg, dp = tx_temperature(temp)
            best = None
            for ph_yat, ph_pat in itertools.product((0.0, 180.0), (0.0, 180.0)):
                c2 = dict(c, yat_gamma=c["yat_gamma"] * cmath.exp(1j * math.radians(ph_yat)),
                          pat_gamma=c["pat_gamma"] * cmath.exp(1j * math.radians(ph_pat)),
                          pa_scale=c["pa_scale"] + dg)
                S2 = tx_network(f, c2)
                pv = (K("vco_pout_dbm", "lo") if case != "high" else K("vco_pout_dbm", "hi")) + dp
                legs = (leg_gamma(K("balun_leg_ohm", "lo"), K("mixer_rl_db", "lo"), +1.0),
                        leg_gamma(K("balun_leg_ohm", "lo"), K("mixer_rl_db", "lo"), -1.0),
                        leg_gamma(K("balun_leg_ohm", "hi")))
                for lg in legs:
                    t3, l3_, p3 = evaluate_tx(S2, pv, phases(K("vco_gamma", "hi")), phases(K("pll_gamma", "hi")), z0g, lg)
                    v = (t3.min(), l3_.min(), p3.min()) if case != "high" else (t3.max(), l3_.max(), p3.max())
                    if best is None:
                        best = list(v)
                    else:
                        best = [min(a, b) if case != "high" else max(a, b) for a, b in zip(best, v)]
            for k, v in zip(keys, best):
                out[case][k].append(round(float(v), 3))
    return out


# ------------------------------------------------------------------------------------------------ the receive network
RX = {"rx1": dict(sma_net="Net-(U11-RF_IN)", lna_out="Net-(U11-RF_OUT)", trf_in="Net-(U9-RFIN)", trf_out="Net-(U9-RFOUT)",
                  rf="/RF1", bal_p="Net-(U27-OUTP)", bal_n="Net-(U27-OUTN)", mix_p="Net-(U29-RF2+)", mix_n="Net-(U29-RF2-)",
                  cold=(10e-12, 100e-12, 10e-9)),
      "rx2": dict(sma_net="Net-(U16-RF_IN)", lna_out="Net-(U16-RF_OUT)", trf_in="Net-(U13-RFIN)", trf_out="Net-(U13-RFOUT)",
                  rf="/RF2", bal_p="Net-(U28-OUTP)", bal_n="Net-(U28-OUTN)", mix_p="Net-(U29-RF1+)", mix_n="Net-(U29-RF1-)",
                  cold=(10e-12, 100e-12, 10e-9))}


def rx_network(f, ch, c):
    d = RX[ch]
    net = Net()
    g_in = rl_gamma(c["lna_rl"], c["ph_in"])
    g_out = rl_gamma(c["lna_rl"], c["ph_out"])
    # C48 / C57 (the 0.5 pF shunt at the LNA input) is the match of the datasheet's evaluation board, so it is inside the
    # behavioural LNA's Table 4 return loss and noise figure; adding it again would count it twice. Its real effect on the
    # match needs the SKY65404 S2P (to fetch).
    net.chain("ant", route(d["sma_net"], f) + [amp(c["lna_gain"], g_in, g_out, c["lna_s12"])] + route(d["lna_out"], f) +
              [dcblock(f, 18e-12, c["dc_esl"])] + route(d["trf_in"], f) +
              [scale21(interp_s(*VENDOR["trf"], f), c["trf_delta"])], "ch.a", "mid")
    net.add(tee(), "ch.a", "ch.b", "ch.c")
    net.add(choke(f, cold_end(f, d["cold"])), "l1")
    net.link("ch.c", "l1")
    net.chain("ch.b", route(d["trf_out"], f) + [dcblock(f, 18e-12, c["dc_esl"])] + route(d["rf"], f), "bal.1", "out")
    net.add(balun(f, c["bal_extra"]), "bal.1", "bal.2", "bal.3")
    net.chain("bal.2", route(d["bal_n"], f) + [dcblock(f, 10e-12, c["dc_esl"])] + route(d["mix_n"], f), "mn", "mn_")
    net.chain("bal.3", route(d["bal_p"], f) + [dcblock(f, 10e-12, c["dc_esl"])] + route(d["mix_p"], f), "mp", "mp_")
    return net.solve(["ant", "mp", "mn"])


def rx_input_loss(f, ch, c):
    """P1 to the LNA input (route, C48) between 50 ohm ports: the loss that adds to the noise figure."""
    d = RX[ch]
    net2 = Net()             # the route from the SMA to the LNA pin (C48 is inside the LNA's datasheet match)
    net2.chain("ant", route(d["sma_net"], f), "lna", "in")
    S = net2.solve(["ant", "lna"])
    return -10 * math.log10(abs(S[1, 0]) ** 2 / (1 - abs(S[0, 0]) ** 2))     # available-gain loss from a matched source


def rx_gain(S, g_leg):
    gam = np.array([0j, g_leg, g_leg])
    a0 = np.array([1, 0, 0], complex)
    b = terminate(S, gam[None, :], a0)[0]
    p = (abs(b[1]) ** 2 + abs(b[2]) ** 2) * (1 - abs(g_leg) ** 2)
    # input match with the legs terminated
    s11 = b[0]
    return 10 * math.log10(p), -20 * math.log10(max(abs(s11), 1e-9))


def rx_case(name):
    lo, hi = name == "low", name == "high"
    return dict(lna_gain=K("lna_gain_db", "lo" if lo else ("hi" if hi else "typ")),
                lna_rl=K("lna_rl_db", "lo" if (lo or hi) else "typ"),
                lna_s12=K("lna_s12_db", "lo" if (lo or hi) else "typ"),
                trf_delta=K("trf_gain_delta_db", "lo" if lo else ("hi" if hi else "typ")),
                dc_esl=K("dcblock_esl_nh", "hi" if lo else ("lo" if hi else "typ")) * 1e-9,
                bal_extra=K("balun_extra_db", "hi" if lo else "typ"), ph_in=0.0, ph_out=0.0)


def run_rx():
    out = {}
    for ch in RX:
        o = {"f_ghz": [], "gain_typ_db": [], "gain_low_db": [], "gain_high_db": [], "rl_in_typ_db": [], "rl_in_worst_db": [],
             "input_loss_db": [], "gain_leg50_db": []}
        for f in freqs():
            o["f_ghz"].append(round(f / 1e9, 3))
            ct = rx_case("typ")
            g, rl = rx_gain(rx_network(f, ch, ct), leg_gamma(K("balun_leg_ohm", "typ")))
            o["gain_typ_db"].append(round(g, 3)); o["rl_in_typ_db"].append(round(rl, 3))
            g50, _ = rx_gain(rx_network(f, ch, ct), leg_gamma(K("balun_leg_ohm", "hi")))
            o["gain_leg50_db"].append(round(g50, 3))
            o["input_loss_db"].append(round(rx_input_loss(f, ch, ct), 3))
            for case in ("low", "high"):
                c = rx_case(case)
                vals, rls = [], []
                for pi_, po in itertools.product((0, 90, 180, 270), repeat=2):
                    for lohm in (K("balun_leg_ohm", "lo"), K("balun_leg_ohm", "hi")):
                        gg, rr = rx_gain(rx_network(f, ch, dict(c, ph_in=pi_, ph_out=po)), leg_gamma(lohm))
                        vals.append(gg); rls.append(rr)
                o[f"gain_{case}_db"].append(round(min(vals) if case == "low" else max(vals), 3))
                if case == "low":
                    o["rl_in_worst_db"].append(round(min(rls), 3))
        out[ch] = o
    return out


# ------------------------------------------------------------------------------------------------ PA compression (behavioural)
def pa_compression(pa_out_typ_dbm):
    """The PA's output 1 dB point at its supply, scaled from the 5 V figure as P1dB(V) = P1dB(5) + 20 log10((V - Vk)/(5 - Vk))
    (behavioural: the sheet publishes no curve against VCC), against the PA output at the typical TX level."""
    res = {}
    for vk_end in ("typ", "hi"):
        vk = K("pa_knee_v", vk_end)
        for v_end in ("lo", "typ"):
            v = K("pa_vcc_v", v_end)
            d = 20 * math.log10((v - vk) / (5.0 - vk))
            res[f"vcc_{v_end}_knee_{vk_end}"] = {"vcc_v": v, "knee_v": vk, "delta_db": round(d, 3),
                                                 "p1db_min_dbm": round(K("pa_p1db_dbm", "lo") + d, 3),
                                                 "p1db_typ_dbm": round(K("pa_p1db_dbm", "typ") + d, 3)}
    worst = res["vcc_lo_knee_hi"]
    out_max = max(pa_out_typ_dbm)
    res["pa_out_typ_max_dbm"] = round(out_max, 3)
    res["margin_typ_db"] = round(res["vcc_typ_knee_typ"]["p1db_typ_dbm"] - out_max, 3)
    res["margin_worst_db"] = round(worst["p1db_min_dbm"] - out_max, 3)
    res["corner"] = "P1dB at its minimum, the supply at its 4.05 V dip, the knee at 0.6 V, the highest typical PA output over the band"
    return res


MODELS = {
    "vendor": ["U14 QPA9501 (qorvo-qpa9501-sparams)", "U9, U13 TRF37A73 (ti-trf37a73-sparams)",
               "U26, U27, U28 Johanson 5400BL15B050 (johanson-5400bl15b050-sparams)"],
    "vendor-fitted RLC (passives.py)": ["C48, C57 0.5 pF (GJM1555C1HR50WB01D)", "L1, L3 9.9 nH (LQW15AN9N9J80D)",
                                        "C300, C11, C109 to C114 10 pF and C42, C46, C52, C55 18 pF (220 pF / 10 nF stand-in parasitics)",
                                        "C44, C53, C179, C180, C206, C213 at the choke's cold end (stand-in parasitics)"],
    "simulated": ["Z1 (coupled-line model fitted to openEMS, sim/coupler_lines.json)",
                  "every RF route as its analysis-18 segments (impedance, permittivity, loss), SMA launch pads included",
                  "vias F1, F2 (openEMS loss, coupler.json lo_path)"],
    "behavioural": ["U10 HMC431 source (power, 6 dB return loss)", "U12 YAT-3A+ (loss, VSWR)", "U3 PAT1220 (loss, VSWR)",
                    "U11, U16 SKY65404-31 (gain, return loss, isolation)", "U29 ADL5802 RF and LO ports (50 ohm differential, return loss)",
                    "U1 ADF4158 RFINA (any passive load)", "R9, R11, R12 and R17 with an assumed ESL", "the TX-port load"],
    "ideal": ["U15, P1, P2 connector bodies", "the star node"],
    "to fetch (user)": ["skyworks-sky65404-sparams (U11, U16)", "adi-adl5802-sparams (U29 ports)", "susumu PAT1220 S2P (U3)",
                        "Mini-Circuits YAT-3A+ S2P (U12, not in the manifest)", "a 10 pF and an 18 pF 0402 C0G S2P (the DC blocks)"],
}


def compute() -> dict:
    sys.path.insert(0, str(HERE))
    tx = run_tx()
    rx = run_rx()
    band = [k for k, f in enumerate(tx["f_ghz"]) if in_band(f)]
    comp = pa_compression([tx["pa"]["out_typ_dbm"][k] for k in band])
    summ = summarize(tx, rx, band)
    summ_info = summarize(tx, rx, list(range(len(tx["f_ghz"]))))
    return finish(tx, rx, comp, summ, summ_info)


def summarize(tx, rx, idx) -> dict:
    """The headline numbers over the sweep points `idx` (the judged band, or the whole sweep for information)."""
    i58 = tx["f_ghz"].index(5.8)

    def ext(vals, fn, sub=None):
        v = [vals[k] for k in (idx if sub is None else sub)]
        return round(fn(v), 3)
    band = idx
    lv = tx["lo_vs_load"]
    summ = {
        "f_lo_ghz": tx["f_ghz"][idx[0]], "f_hi_ghz": tx["f_ghz"][idx[-1]],
        "tx_typ_5p8_dbm": tx["typ"]["tx_dbm"][i58],
        "tx_typ_min_dbm": ext(tx["typ"]["tx_dbm"], min), "tx_typ_min_req_band_dbm": ext(tx["typ"]["tx_dbm"], min, band),
        "tx_low_min_dbm": ext(tx["low"]["tx_dbm"], min), "tx_low_local_min_dbm": ext(tx["low_local"]["tx_dbm"], min),
        "tx_table_gain_typ_5p8_dbm": round(tx["typ"]["tx_dbm"][i58] + K("pa_gain_table_db") - K("pa_gain_db"), 3),
        "lo_typ_5p8_dbm": tx["typ"]["lo_dbm"][i58], "lo_typ_min_dbm": ext(tx["typ"]["lo_dbm"], min),
        "lo_typ_max_dbm": ext(tx["typ"]["lo_dbm"], max),
        "lo_low_min_dbm": ext(tx["low"]["lo_dbm"], min), "lo_low_local_min_dbm": ext(tx["low_local"]["lo_dbm"], min),
        "lo_high_max_dbm": ext(tx["high"]["lo_dbm"], max),
        "lo_leg50_5p8_dbm": tx["leg50"]["lo_dbm"][i58],
        "lo_vswr2_swing_db": round(max(max(lv["vswr2_max_dbm"][k] - lv["lo_matched_dbm"][k],
                                           lv["lo_matched_dbm"][k] - lv["vswr2_min_dbm"][k]) for k in idx), 3),
        "lo_vswr2_min_dbm": ext(lv["vswr2_min_dbm"], min),
        "lo_open_min_delta_db": round(min(lv["open_min_dbm"][k] - lv["lo_matched_dbm"][k] for k in idx), 3),
        "lo_open_max_delta_db": round(max(lv["open_max_dbm"][k] - lv["lo_matched_dbm"][k] for k in idx), 3),
        "lo_open_min_dbm": ext(tx["lo_vs_load"]["open_min_dbm"], min),
        "pll_typ_5p8_dbm": tx["typ"]["pll_dbm"][i58], "pll_low_min_dbm": ext(tx["low"]["pll_dbm"], min),
        "pll_low_local_min_dbm": ext(tx["low_local"]["pll_dbm"], min), "pll_high_max_dbm": ext(tx["high"]["pll_dbm"], max),
        "pa_out_section_loss_5p8_db": tx["pa"]["out_section_loss_db"][i58],
        # the PA input: its output less its gain at 5.8 GHz (typical: the S2P; high: the maximum gain at the cold ambient)
        "pa_in_typ_5p8_dbm": round(tx["pa"]["out_typ_dbm"][i58] - K("pa_gain_db"), 3),
        "tx_high_max_dbm": ext(tx["high"]["tx_dbm"], max),
        "pa_out_high_dbm": round(ext(tx["high"]["tx_dbm"], max) + tx["pa"]["out_section_loss_db"][i58], 3),
        "pa_in_high_dbm": round(ext(tx["high"]["tx_dbm"], max) + tx["pa"]["out_section_loss_db"][i58]
                                - K("pa_gain_db", "hi") - tx_temperature(K("t_amb_c", "lo"))[0], 3),
    }
    for ch in RX:
        o = rx[ch]
        summ[f"{ch}_gain_typ_5p8_db"] = o["gain_typ_db"][i58]
        summ[f"{ch}_gain_low_min_db"] = ext(o["gain_low_db"], min)
        summ[f"{ch}_gain_high_max_db"] = ext(o["gain_high_db"], max)
        summ[f"{ch}_gain_ripple_typ_db"] = round(ext(o["gain_typ_db"], max) - ext(o["gain_typ_db"], min), 3)
        summ[f"{ch}_rl_in_typ_min_db"] = ext(o["rl_in_typ_db"], min)
        summ[f"{ch}_rl_in_worst_db"] = ext(o["rl_in_worst_db"], min)
        summ[f"{ch}_input_loss_max_db"] = ext(o["input_loss_db"], max)
        summ[f"{ch}_gain_leg50_5p8_db"] = o["gain_leg50_db"][i58]
        # front-end noise figure to the gain block's output by Friis, with the route loss ahead of the LNA that the dB
        # cascade leaves out (50 ohm noise figures: no part publishes noise parameters); 0.18 dB is the 18 pF block C46's
        # stand-in loss (passives.json checks dc18)
        for case, l_in, nf_l, g_l, nf_t in (("typ", o["input_loss_db"][i58], K("lna_nf_db"), K("lna_gain_db"), K("trf_nf_db")),
                                             ("worst", ext(o["input_loss_db"], max), K("lna_nf_db", "hi"), K("lna_gain_db", "lo"),
                                              K("trf_nf_db", "hi"))):
            f_tot = 10 ** (l_in / 10) * (10 ** (nf_l / 10) + (10 ** (nf_t / 10) - 1) / 10 ** ((g_l - 0.18) / 10))
            summ[f"{ch}_nf_fe_{case}_db"] = round(10 * math.log10(f_tot), 3)
    return summ


def finish(tx, rx, comp, summ, summ_info) -> dict:
    # every RF route on its own between 50 ohm ports at 5.8 GHz (its segments as above)
    f58 = 5.8e9
    routes = {}
    for net_name, rows in sorted(SEGS.items()):
        mats = route(net_name, f58)
        if not mats:
            continue
        n = Net()
        n.chain("a", mats, "b", "r")
        s = n.solve(["a", "b"])
        zs = [float(r["z_jlc_ohm"]) for r in rows if r["z_jlc_ohm"]]
        routes[net_name] = {"length_mm": round(sum(float(r["length_mm"] or 0) for r in rows), 3),
                            "loss_db": round(sum(float(r["loss_jlc_db"] or 0) for r in rows), 4),
                            "z_min_ohm": min(zs), "z_max_ohm": max(zs),
                            "s21_db": round(20 * math.log10(abs(s[1, 0])), 4),
                            "rl_db": round(-20 * math.log10(max(abs(s[0, 0]), 1e-9)), 2)}
    # the star alone: match at the VCO port and the split, with the resistors' ESL at its typical and highest
    star = {}
    for end in ("lo", "typ", "hi"):
        esl = K("split_esl_nh", end) * 1e-9
        n = Net()
        n.add(tee(), "s.a", "s.b", "s.c")
        zr = series_z(16.9 + 2j * math.pi * f58 * esl)
        for k, lab in enumerate(("a", "b", "c")):
            n.add(zr, f"r{k}.1", f"r{k}.2")
            n.link(f"r{k}.2", f"s.{lab}")
            n.link(f"p{k}", f"r{k}.1")
        s = n.solve(["p0", "p1", "p2"])
        star[end] = {"esl_nh": K("split_esl_nh", end), "s11_db": round(20 * math.log10(max(abs(s[0, 0]), 1e-9)), 2),
                     "s21_db": round(20 * math.log10(abs(s[1, 0])), 3)}
    # the isolated-port load R17: the LO at 5.8 GHz with its ESL at either end (typical parts otherwise)
    r17 = {}
    for end in ("lo", "hi"):
        c = dict(tx_case("typ"), r17_esl=K("r17_esl_nh", end))
        _, l, _ = evaluate_tx(tx_network(f58, c), K("vco_pout_dbm"), np.array([0j]), np.array([0j]), np.array([0j]),
                              leg_gamma(K("balun_leg_ohm")))
        r17[end] = round(float(l.ravel()[0]), 3)
    r17["swing_db"] = round(abs(r17["hi"] - r17["lo"]), 3)
    unused = sorted(set(CORNERS) - USED)
    return {"what": "full-chain S-parameter cascade of the 2-RX RF chain, swept 5.4 to 6.0 GHz, judged over REQ-01 "
                    "5.6 to 5.9 GHz (summary); summary_info is the whole sweep (ana-03 audit)",
            "models": MODELS, "factors_used": sorted(USED), "summary": summ, "summary_info": summ_info, "tx": tx, "rx": rx,
            "pa_compression": comp, "routes_5p8": routes, "star_5p8": star, "r17_lo_dbm": r17,
            "corner_rows_not_used_here": unused}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    res = compute()
    text = json.dumps(res, indent=1, sort_keys=True) + "\n"
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print("survey_cascade.json differs from the model", file=sys.stderr)
            return 1
        print("survey_cascade.json current")
        return 0
    OUT.write_text(text)
    for k, v in res["summary"].items():
        print(f"{k:34s} {v}")
    print("pa compression margin typ/worst", res["pa_compression"]["margin_typ_db"], res["pa_compression"]["margin_worst_db"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
