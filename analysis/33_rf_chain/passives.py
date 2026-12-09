#!/usr/bin/env python3
"""rf-01 step 4: passive checks at 5.8 GHz.

What it checks (each result has a pass / marginal / fail and the evidence it rests on):

  dc18    the 18 pF DC blocks (C42, C46, C52, C55): insertion loss and return loss, against the 0.1 dB
          the level plan assumes (stages.csv, `assumed`). The maker (FH) has no S-parameter file for
          0402CG180J500NT (manifest fh-0402cg180j500nt-model: none found), so the model is a series RLC:
          C = 18 pF (nominal), ESL and ESR taken from the Murata 0402 C0G files on file (220 pF, 2.2 nF, 10 nF)
          at 5.8 GHz; the largest ESL of the three is used (the conservative case), the smallest is the
          sensitivity. This is a stand-in, labelled so in every output.
  dc10    the same for the 10 pF DC blocks the level plan also assumes at 0.1 dB (C300, C109-C114, C11).
  sh05    the 0.5 pF shunt at the LNA input (C48, C57): Murata GJM1555C1HR50WB01D S-parameter file (series
          mode), its impedance at 5.8 GHz, effective capacitance, and the effect of a shunt of that impedance
          on a 50 ohm line.
  chk99   the 9.9 nH bias chokes on the TRF37A73 outputs (L1, L3): Murata LQW15AN9N9J80D S-parameter file,
          impedance and self-resonance, shunt loading of the 50 ohm output; against the 100 nH the TRF37A73
          datasheet is characterised with, and the datasheet SRF minimum.
  ind06   the 0.6 nH supply inductors on the LNAs (L2, L4): TDK MLG1005S0N6BT000 file, impedance (information).
  split   the 3 x 16.9 ohm star splitter R9, R11, R12: S-matrix with 50 ohm ports, tolerance, load sensitivity,
          dissipation.
  pad3    U12 YAT-3A+ (3 dB): attenuation and VSWR at 5.8 GHz against nominal, the ideal T-pad values, the
          effect on the PA input match, power against rating.
  pad6    U3 PAT1220-C-6DB (6 dB): the same.

Writes passives.csv and passives.json here, and the circuit-level simulation as an LTspice netlist and
schematic in sim/ (passives.net, passives.asc; see passives_sim.py, which runs it). The model of every
simulated circuit is defined here once, so the netlist, the schematic and the hand calculation use the same numbers.

Run:  ./run uv run python analysis/33_rf_chain/passives.py
"""
import cmath
import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FILES = ROOT / "datasheets" / "files"
SIM = HERE / "sim"
F0 = 5.8e9
Z0 = 50.0
BAND = (5.6e9, 5.9e9)          # target-set band, analysis/targets/default.yaml freq_min/freq_max

# ---- the sources of every number ------------------------------------------------------------------------------
SRC = {
    "gjm": "murata-gjm1555c1hr50wb01d-model (datasheets/files/murata/gjm1555c1hr50wb01d.s2p, series mode, 100 MHz-20 GHz)",
    "lqw": "murata-lqw15an9n9j80d-model (datasheets/files/murata/lqw15an9n9j80d.s2p, series mode, 50 MHz-20 GHz)",
    "mlg": "tdk-mlg1005s0n6bt000-model (datasheets/files/tdk/mlg1005s0n6bt000.s2p)",
    "c221": "mlcc-grm1555c1h221ja01d-model (datasheets/files/murata/grm1555c1h221ja01d.s2p, 220 pF 0402 C0G)",
    "c222": "mlcc-grm1555c1h222ga01d-model (datasheets/files/murata/grm1555c1h222ga01d.s2p, 2.2 nF 0402 C0G)",
    "c103": "mlcc-grm1555c1h103je01d-model (datasheets/files/murata/grm1555c1h103je01d.s2p, 10 nF 0402 C0G)",
    "fh": "fh-0402cg180j500nt-model: no S-parameter file at the maker (manifest), stand-in model from the Murata 0402 C0G files",
    "lqw_ds": "dk-lqw15an9n9j80d p6 (PDF page 6 of the Murata sheet): 9.9 nH +-5%, Q min 32, DC resistance 0.081 ohm, SRF min 6.0 GHz, rated 1400 mA",
    "trf_ds": "ti-trf37a73-datasheet p5 (6.5 Electrical Characteristics): VCC 3V3, LOUT = 100 nH, C1 = C2 = 1000 pF, ZS = ZL = 50 ohm; p9 Figure 13 (RF choke)",
    "sky_ds": "skyworks sky65404-31 datasheet p5 Figure 10 (evaluation board: C3 0.5 pF on RF_IN, L1 0.6 nH on VCC, C2 0.1 uF); p3 Table 4 (S11 -10 dB typ, -6 dB max, 4900-5900 MHz, ZS = 50 ohm)",
    "yat": "minicircuits-yat-3a-datasheet p2 (attenuation 2.5 min, 2.98 typ, 3.5 max and VSWR 1.20 typ, 1.7 max at 5-15 GHz; 2 W maximum) and p4 (2.91 dB at 5 GHz, 2.95 dB at 8 GHz, VSWR 1.11 and 1.19; 5.8 GHz interpolated)",
    "pat": "pat1220-attenuator-datasheet p1 (PAT1220: +-0.3 dB tolerance, VSWR < 1.3, DC-10 GHz, rated power 100 mW at 70 C) and p4 (6 dB attenuation and VSWR graphs)",
    "res": "dk-0402wgf169jtce (0402 'WG' 1/16 W, 16.9 ohm 1%)",
    "qpa": "qorvo-qpa9501-sparams (datasheets/files/qorvo/qpa9501.s2p)",
}

# Murata 0402 C0G reference files, used for the ESL and ESR of the 18 pF and 10 pF stand-in (nominal values)
CAP_REFS = [("c221", "grm1555c1h221ja01d.s2p", 220e-12, "220 pF"),
            ("c222", "grm1555c1h222ga01d.s2p", 2.2e-9, "2.2 nF"),
            ("c103", "grm1555c1h103je01d.s2p", 10e-9, "10 nF")]


# ---- Touchstone (any of RI, MA, DB), two ports ------------------------------------------------------------------
def read_s2p(path):
    """Return (freqs_hz, s11, s21) as lists of complex; the files here are 2-port, order S11 S21 S12 S22."""
    unit, fmt = 1.0, "MA"
    f, s11, s21 = [], [], []
    for line in Path(path).read_text(errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("!"):
            continue
        if line.startswith("#"):
            tok = line[1:].upper().split()
            unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[tok[0]]
            fmt = tok[2]
            continue
        v = [float(x) for x in line.split()]
        if len(v) < 9:
            continue

        def cx(a, b):
            if fmt == "RI":
                return complex(a, b)
            if fmt == "MA":
                return cmath.rect(a, math.radians(b))
            return cmath.rect(10 ** (a / 20), math.radians(b))
        f.append(v[0] * unit)
        s11.append(cx(v[1], v[2]))
        s21.append(cx(v[3], v[4]))
    return f, s11, s21


def interp(f, y, x):
    """Linear interpolation of a complex series at x (real and imaginary parts separately)."""
    for k in range(len(f) - 1):
        if f[k] <= x <= f[k + 1]:
            t = 0.0 if f[k + 1] == f[k] else (x - f[k]) / (f[k + 1] - f[k])
            return y[k] + (y[k + 1] - y[k]) * t
    raise ValueError("%g Hz outside the file" % x)


def z_series(s21, z0=Z0):
    """Impedance of a two-terminal element measured in series between two z0 ports: S21 = 2 z0 / (2 z0 + Z)."""
    return 2 * z0 * (1 / s21 - 1)


def load_z(name):
    f, _, s21 = read_s2p(FILES / name)
    return f, [z_series(s) for s in s21]


# ---- two-terminal element models ------------------------------------------------------------------------------
def w(f):
    return 2 * math.pi * f


def z_cap(f, c, l, r):
    return r + 1j * w(f) * l + 1 / (1j * w(f) * c)


def z_choke(f, l, cp, r):
    """(r + jwL) in parallel with cp: the usual wirewound chip inductor model."""
    return (r + 1j * w(f) * l) / (1 - w(f) ** 2 * l * cp + 1j * w(f) * r * cp)


def db(x):
    return 20 * math.log10(abs(x))


def s_series(z, z0=Z0):
    """S21 and S11 of a series impedance between z0 ports."""
    return 2 * z0 / (2 * z0 + z), z / (2 * z0 + z)


def s_shunt(z, z0=Z0):
    """S21 and S11 of a shunt impedance to ground on a z0 line."""
    return 2 * z / (2 * z + z0), -z0 / (2 * z + z0)


def r4(x):
    """Round to 4 significant digits (the values written to the netlist)."""
    return float("%.4g" % x)


# ---- fits ---------------------------------------------------------------------------------------------------
def fit_cap_parasitics(f, z, c, f0=F0):
    """ESL and ESR of a capacitor of known value c from its impedance at f0 (series RLC)."""
    zz = interp(f, z, f0)
    esl = (zz.imag + 1 / (w(f0) * c)) / w(f0)
    return esl, zz.real


def fit_cap_value(f, z, lo=0.1e9, hi=0.5e9):
    """Capacitance from the low-frequency end of a small capacitor's file (ESL is negligible there)."""
    vals = []
    for fk, zk in zip(f, z):
        if lo <= fk <= hi:
            vals.append(-1 / (w(fk) * zk.imag))
    vals.sort()
    return vals[len(vals) // 2]


def fit_choke(f, z, f0=F0, f_low=0.5e9):
    """(L, Cp, Rs) of (Rs + jwL) || Cp: L from the impedance at f_low, then Cp and Rs from the impedance at f0
    (two real equations, solved by Newton with a numerical Jacobian)."""
    l = interp(f, z, f_low).imag / w(f_low)
    target = interp(f, z, f0)
    cp, rs = 0.03e-12, 2.0
    for _ in range(60):
        def g(cp_, rs_):
            d = z_choke(f0, l, cp_, rs_) - target
            return d.real, d.imag
        a, b = g(cp, rs)
        hc, hr = cp * 1e-4 + 1e-17, rs * 1e-4 + 1e-9
        a1, b1 = g(cp + hc, rs)
        a2, b2 = g(cp, rs + hr)
        j11, j21 = (a1 - a) / hc, (b1 - b) / hc
        j12, j22 = (a2 - a) / hr, (b2 - b) / hr
        det = j11 * j22 - j12 * j21
        dcp = (a * j22 - b * j12) / det
        drs = (b * j11 - a * j21) / det
        cp, rs = cp - dcp, rs - drs
        if abs(dcp) < 1e-20 and abs(drs) < 1e-9:
            break
    return l, cp, rs


def srf_of(f, z, above=1e9):
    """First frequency above `above` where the reactance of the file's impedance changes sign from + to -, or None."""
    for k in range(len(f) - 1):
        if f[k] >= above and z[k].imag > 0 >= z[k + 1].imag:
            t = z[k].imag / (z[k].imag - z[k + 1].imag)
            return f[k] + t * (f[k + 1] - f[k])
    return None


def zpeak(f, z, above=1e9):
    """Frequency of the highest |Z| of the file above `above` (the parallel resonance of a choke)."""
    best = max((abs(zk), fk) for fk, zk in zip(f, z) if fk >= above)
    return best[1], best[0]


# ---- the models used everywhere (built once from the files) --------------------------------------------------------
def build_models():
    m = {}
    refs = []
    for key, fname, c, label in CAP_REFS:
        f, z = load_z("murata/" + fname)
        esl, esr = fit_cap_parasitics(f, z, c)
        refs.append({"id": key, "label": label, "c_f": c, "esl_h": esl, "esr_ohm": esr, "src": SRC[key]})
    m["cap_refs"] = refs
    esl_max = max(r["esl_h"] for r in refs)
    esl_min = min(r["esl_h"] for r in refs)
    esr_max = max(r["esr_ohm"] for r in refs)
    m["standin"] = {"esl_h": r4(esl_max), "esl_min_h": r4(esl_min), "esr_ohm": r4(esr_max)}
    # 18 pF and 10 pF DC blocks: nominal C with the conservative parasitics
    m["dc18"] = {"c_f": 18e-12, "l_h": r4(esl_max), "r_ohm": r4(esr_max)}
    m["dc10"] = {"c_f": 10e-12, "l_h": r4(esl_max), "r_ohm": r4(esr_max)}
    # 0.5 pF shunt: GJM1555 file (series mode: the same two-terminal impedance when one end is grounded)
    f, z = load_z("murata/gjm1555c1hr50wb01d.s2p")
    c = fit_cap_value(f, z)
    esl, esr = fit_cap_parasitics(f, z, c)
    m["sh05"] = {"c_f": r4(c), "l_h": r4(esl), "r_ohm": r4(esr)}
    # 9.9 nH choke: LQW15AN9N9J80D
    f, z = load_z("murata/lqw15an9n9j80d.s2p")
    l, cp, rs = fit_choke(f, z)
    m["chk99"] = {"l_h": r4(l), "cp_f": r4(cp), "r_ohm": r4(rs)}
    # splitter and pads
    m["split"] = {"r_ohm": 16.9}
    for tag, att in (("pad3", 3.0), ("pad6", 6.0)):
        m[tag] = tpad(att)
    return m


def tpad(att_db, z0=Z0):
    """Ideal T-pad and pi-pad resistor values for att_db between z0 ports."""
    k = 10 ** (att_db / 20)
    return {"att_db": att_db, "t_series_ohm": r4(z0 * (k - 1) / (k + 1)), "t_shunt_ohm": r4(2 * z0 * k / (k * k - 1)),
            "pi_shunt_ohm": r4(z0 * (k + 1) / (k - 1)), "pi_series_ohm": r4(z0 * (k * k - 1) / (2 * k))}


# ---- circuit-level benches (netlist == schematic == hand calculation) -------------------------------------------------
# Each bench: 1 V AC source with 50 ohm behind it, the element(s), 50 ohm load(s). S21 = 2 V(out), S11 = 2 V(in) - 1.
# elements: (name, node1, node2, value) ; value is a float (ohm, F, H) or the text 'AC 1' for the source.
def benches(m):
    B = []

    def add(tag, title, elems, ports):
        B.append({"tag": tag, "title": title, "elements": elems, "ports": ports})

    d = m["dc18"]
    add("dc18", "18 pF DC block, stand-in RLC (Murata 0402 C0G ESL and ESR)",
        [("Vdc18", "dc18_s", "0", "AC 1"), ("Rsdc18", "dc18_s", "dc18_in", Z0),
         ("Cdc18", "dc18_in", "dc18_a", d["c_f"]), ("Ldc18", "dc18_a", "dc18_b", d["l_h"]),
         ("Rdc18", "dc18_b", "dc18_out", d["r_ohm"]), ("RLdc18", "dc18_out", "0", Z0)],
        {"in": "dc18_in", "out": "dc18_out"})
    s = m["sh05"]
    add("sh05", "0.5 pF shunt, GJM1555C1HR50WB01D RLC fit, on a 50 ohm line",
        [("Vsh05", "sh05_s", "0", "AC 1"), ("Rssh05", "sh05_s", "sh05_in", Z0),
         ("Csh05", "sh05_in", "sh05_a", s["c_f"]), ("Lsh05", "sh05_a", "sh05_b", s["l_h"]),
         ("Rsh05", "sh05_b", "0", s["r_ohm"]), ("RLsh05", "sh05_in", "0", Z0)],
        {"in": "sh05_in", "out": "sh05_in"})
    c = m["chk99"]
    add("chk99", "9.9 nH bias choke, LQW15AN9N9J80D RLC fit, shunt on a 50 ohm line (supply end at RF ground)",
        [("Vchk99", "chk99_s", "0", "AC 1"), ("Rschk99", "chk99_s", "chk99_in", Z0),
         ("Lchk99", "chk99_in", "chk99_a", c["l_h"]), ("Rchk99", "chk99_a", "0", c["r_ohm"]),
         ("Cchk99", "chk99_in", "0", c["cp_f"]), ("RLchk99", "chk99_in", "0", Z0)],
        {"in": "chk99_in", "out": "chk99_in"})
    r = m["split"]["r_ohm"]
    add("split", "3 x 16.9 ohm star splitter R9 R11 R12 (VCO arm R9, TX arm R11, PLL arm R12), 50 ohm ports",
        [("Vsplit", "split_s", "0", "AC 1"), ("Rssplit", "split_s", "split_in", Z0),
         ("R9", "split_in", "split_c", r), ("R11", "split_c", "split_tx", r), ("R12", "split_c", "split_pll", r),
         ("RLtx", "split_tx", "0", Z0), ("RLpll", "split_pll", "0", Z0)],
        {"in": "split_in", "out": "split_tx", "out2": "split_pll"})
    for tag, name in (("pad3", "3 dB"), ("pad6", "6 dB")):
        p = m[tag]
        add(tag, "ideal %s T-pad (series %.4g ohm, shunt %.4g ohm); the vendor pad's internal values are not published"
            % (name, p["t_series_ohm"], p["t_shunt_ohm"]),
            [("V" + tag, tag + "_s", "0", "AC 1"), ("Rs" + tag, tag + "_s", tag + "_in", Z0),
             ("Ra" + tag, tag + "_in", tag + "_c", p["t_series_ohm"]),
             ("Rb" + tag, tag + "_c", tag + "_out", p["t_series_ohm"]),
             ("Rc" + tag, tag + "_c", "0", p["t_shunt_ohm"]), ("RL" + tag, tag + "_out", "0", Z0)],
            {"in": tag + "_in", "out": tag + "_out"})
    return B


SIM_FREQS = [1e9, 2e9, 3e9, 4e9, 5e9, 5.6e9, 5.8e9, 5.9e9, 6e9, 7e9, 8e9, 9e9]


def solve_bench(tag, m, f):
    """Hand calculation of a bench: {'s11','s21'[,'s31']} complex, from the same model values as the netlist."""
    if tag == "dc18":
        d = m["dc18"]
        s21, s11 = s_series(z_cap(f, d["c_f"], d["l_h"], d["r_ohm"]))
        return {"s11": s11, "s21": s21}
    if tag == "sh05":
        d = m["sh05"]
        s21, s11 = s_shunt(z_cap(f, d["c_f"], d["l_h"], d["r_ohm"]))
        return {"s11": s11, "s21": s21}
    if tag == "chk99":
        d = m["chk99"]
        s21, s11 = s_shunt(z_choke(f, d["l_h"], d["cp_f"], d["r_ohm"]))
        return {"s11": s11, "s21": s21}
    if tag == "split":
        return star(m["split"]["r_ohm"], Z0, Z0)
    if tag in ("pad3", "pad6"):
        p = m[tag]
        ra, rc = p["t_series_ohm"], p["t_shunt_ohm"]
        # T-pad into z0: zin = ra + rc || (ra + z0); the centre node divides to the output
        zb = ra + Z0
        zc = rc * zb / (rc + zb)
        zin = ra + zc
        vin = zin / (Z0 + zin)                       # at the input node, source 1 V
        vc = vin * zc / zin
        vout = vc * Z0 / zb
        return {"s11": 2 * vin - 1, "s21": 2 * vout}
    raise KeyError(tag)


def star(r, z2, z3, z1=Z0):
    """Star of three equal resistors r, ports z1 (input), z2 and z3 (outputs); source 1 V behind z1.
    Returns S11 = 2 V1 - 1 (for z1 = Z0), S21 = 2 V2, S31 = 2 V3 (normalised to a Z0 system)."""
    # centre node voltage vc from the current balance: (v1 - vc)/r = vc/(r+z2) + vc/(r+z3)
    ya, yb = 1 / (r + z2), 1 / (r + z3)
    # the input node sees the 1 V source through z1: (1 - v1)/z1 = (v1 - vc)/r
    # solve the two equations: v1 = vc * (1 + r*(ya+yb)); (1 - v1)/z1 = (v1 - vc)/r
    k = 1 + r * (ya + yb)
    vc = 1.0 / (k * (1 + z1 / r) - z1 / r)
    v1 = k * vc
    v2 = vc * z2 / (r + z2)
    v3 = vc * z3 / (r + z3)
    return {"s11": 2 * v1 - 1, "s21": 2 * v2, "s31": 2 * v3}


# ---- netlist and schematic ---------------------------------------------------------------------------------------
def fmt_value(v):
    return v if isinstance(v, str) else "%.4g" % v


def netlist_text(m):
    L = ["* rf-01 step 4: passive checks at 5.8 GHz (analysis/33_rf_chain/passives.py generates this file and passives.asc)",
         "* Each bench: 1 V AC source, 50 ohm source resistor, the element, 50 ohm load(s). S21 = 2 V(out), S11 = 2 V(in) - 1."]
    for b in benches(m):
        L.append("* %s: %s" % (b["tag"], b["title"]))
        for name, n1, n2, v in b["elements"]:
            L.append("%s %s %s %s" % (name, n1, n2, fmt_value(v)))
    L.append(".ac list " + " ".join("%g" % f for f in SIM_FREQS))
    L.append(".end")
    return "\n".join(L) + "\n"


def parse_netlist(text):
    """Elements of a netlist as {name: (kind, n1, n2, value)}; value is a float or the source text."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "*.;+":
            continue
        t = line.split()
        name = t[0]
        if name[0].upper() == "V":
            out[name] = ("V", t[1], t[2], " ".join(t[3:]))
        else:
            out[name] = (name[0].upper(), t[1], t[2], float(t[3]))
    return out


def netlist_ac_directive(text):
    for line in text.splitlines():
        if line.lower().startswith(".ac"):
            return line
    return ""


# ---- checks ------------------------------------------------------------------------------------------------------
def status(value, pass_max, marginal_max):
    return "pass" if value <= pass_max else ("marginal" if value <= marginal_max else "fail")


def read_levels():
    """Highest input level per refdes over the datasheet-spread 2-RX scenarios of levels.csv (the step-3 level plan).
    The `*bound*` scenarios (the splitter bound of ana-03 step 2) are left out: past the PA's compression a linear cascade
    overstates every level (the PA input is past its 1 dB point there), so they are judged in the level plan, not
    against a part's power rating."""
    top = {}
    with open(HERE / "levels.csv", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["board"] != "2rx" or not row["p_in_dbm"] or "bound" in row["scenario"]:
                continue
            p = float(row["p_in_dbm"])
            for rd in row["refdes"].split(","):
                top[rd] = max(top.get(rd, -999.0), p)
    return top


def read_assumed_loss():
    """The DC-block loss the level plan assumes (stages.csv), dB; read from the C42 row."""
    with open(HERE / "stages.csv", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["refdes"] == "C42":
                return abs(float(row["gain_db"]))
    raise KeyError("C42 not in stages.csv")


def checks(m):
    out = []
    levels = read_levels()
    assumed = read_assumed_loss()
    st = m["standin"]

    # ---- DC blocks
    for tag, label, refs, boards, src_c in (
            ("dc18", "18 pF", "C42, C46 (2-RX also C52, C55)", "2rx, 1rx (C52, C55 not fitted on 1-RX)", "0402CG180J500NT"),
            ("dc10", "10 pF", "C300, C109-C112 (2-RX also C113, C114), C11", "2rx, 1rx", "CL05C100JB5NNNC")):
        d = m[tag]
        z = z_cap(F0, d["c_f"], d["l_h"], d["r_ohm"])
        s21, s11 = s_series(z)
        # the same C with the ESL and ESR of each reference file: the spread of the stand-in
        spread = [(-db(s_series(z_cap(F0, d["c_f"], r["esl_h"], r["esr_ohm"]))[0]), r["label"], r["esl_h"], r["esr_ohm"])
                  for r in m["cap_refs"]]
        best = min(spread)
        s21lo = 10 ** (-best[0] / 20)
        loss = -db(s21)
        # effect of the extra loss over the assumed one on the cascade noise figure: the block sits after the LNA
        # (SKY65404-31 typ gain 13 dB, NF 1.0 dB, datasheet p3 Table 4), the 18 pF blocks C46 and C42 only
        f_lna = 10 ** (1.0 / 10)
        dnf = 10 * math.log10(1 + ((10 ** (loss / 10) - 10 ** (assumed / 10)) / 10 ** (13.0 / 10)) / f_lna)
        srf = 1 / (2 * math.pi * math.sqrt(d["c_f"] * d["l_h"]))
        out.append({
            "id": tag, "refdes": refs, "boards": boards, "part": "%s %s" % (src_c, label), "what": "%s DC block at 5.8 GHz" % label,
            "f_ghz": 5.8, "s21_db": round(db(s21), 3), "s11_db": round(db(s11), 2),
            "z_re_ohm": round(z.real, 3), "z_im_ohm": round(z.imag, 3), "srf_ghz": round(srf / 1e9, 2),
            "assumed_loss_db": assumed, "loss_db": round(loss, 3), "loss_db_best": round(best[0], 3),
            "status": status(loss, assumed, 3 * assumed), "basis": "stand-in model (no vendor file for the part)",
            "source": "%s; ESL %.3g nH and ESR %.3g ohm from the Murata 0402 C0G file with the largest loss (the conservative case), C nominal; %s"
                      % (SRC["fh"] if tag == "dc18" else "dk-cl05c100jb5nnnc p1: C0G 10 pF 0402, no RF data (stand-in model from the Murata 0402 C0G files)",
                         d["l_h"] * 1e9, d["r_ohm"], "; ".join(SRC[r["id"]].split(" (")[0] for r in m["cap_refs"])),
            "note": ("series resonance at %.2f GHz, so at 5.8 GHz the block is inductive (%+.1f ohm net); loss %.3f dB in the conservative case "
                     "(ESL %.3g nH, ESR %.2f ohm) and %.3f dB with the parasitics of the %s file (ESL %.3g nH, ESR %.2f ohm), against %.2f dB assumed in "
                     "stages.csv; return loss %.1f dB; %s; a board's pads and vias add inductance the model does not have"
                     % (srf / 1e9, z.imag, loss, d["l_h"] * 1e9, d["r_ohm"], best[0], best[1], best[2] * 1e9, best[3], assumed, -db(s11),
                        ("the extra loss over the assumed one moves the receive cascade noise figure by %.4f dB (C46 and C42 sit after the LNA)" % dnf)
                        if tag == "dc18" else
                        ("the extra %.2f dB over the assumed one at C300 lowers the PA drive, and so the TX power, by up to the same amount; "
                         "C109-C112 and C113, C114 are in the LO and RF paths of the mixer" % (loss - assumed)))),
        })

    # ---- 0.5 pF shunt
    f, zf = load_z("murata/gjm1555c1hr50wb01d.s2p")
    z = interp(f, zf, F0)
    s21, s11 = s_shunt(z)
    c_eff = -1 / (w(F0) * z.imag)
    c_nom = 0.5e-12
    dev = c_eff / c_nom - 1
    s = m["sh05"]
    out.append({
        "id": "sh05", "refdes": "C48 (2-RX also C57)", "boards": "2rx, 1rx (C57 not fitted on 1-RX)",
        "part": "GJM1555C1HR50WB01D 0.5 pF", "what": "shunt on the LNA RF_IN at 5.8 GHz",
        "f_ghz": 5.8, "s21_db": round(db(s21), 3), "s11_db": round(db(s11), 2),
        "z_re_ohm": round(z.real, 3), "z_im_ohm": round(z.imag, 3), "srf_ghz": round(1 / (2 * math.pi * math.sqrt(s["c_f"] * s["l_h"])) / 1e9, 1),
        "c_eff_pf": round(c_eff * 1e12, 3), "c_dev_pct": round(dev * 100, 1),
        "status": "pass" if abs(dev) <= 0.10 else ("marginal" if abs(dev) <= 0.30 else "fail"),
        "basis": "datasheet+s2p (Murata file; the file is the part's own two-terminal impedance)",
        "source": "%s; %s" % (SRC["gjm"], SRC["sky_ds"]),
        "note": ("fitted C %.3g pF, ESL %.3g nH, ESR %.3g ohm; at 5.8 GHz the part is %.2f %+.1fj ohm, an effective %.3f pF (%+.0f%% against the 0.5 pF "
                 "of the Skyworks evaluation board, Figure 10 C3); on a plain 50 ohm line it would cost %.2f dB and give a %.1f dB return loss, "
                 "but the LNA input is not 50 ohm (the value is a match element); whether %+.0f%% matters needs the SKY65404 S-parameter file "
                 "(user-fetch pending, docs/user-fetch.md) with C48 in front of it"
                 % (s["c_f"] * 1e12, s["l_h"] * 1e9, s["r_ohm"], z.real, z.imag, c_eff * 1e12, dev * 100, -db(s21), -db(s11), dev * 100)),
    })

    # ---- 9.9 nH chokes
    f, zf = load_z("murata/lqw15an9n9j80d.s2p")
    z = interp(f, zf, F0)
    s21, s11 = s_shunt(z)
    f_pk, z_pk = zpeak(f, zf)
    srf = srf_of(f, zf)
    l_nom = 9.9e-9
    # worst case in the band: L at -5%, no self-capacitance (the lowest |Z| the inductor model allows)
    z_worst = 1j * w(BAND[0]) * l_nom * 0.95
    s21_worst, _ = s_shunt(z_worst)
    z100 = 1j * w(F0) * 100e-9
    s21_100, s11_100 = s_shunt(z100)
    loss = -db(s21)
    c = m["chk99"]
    out.append({
        "id": "chk99", "refdes": "L1, L3 (L3 not fitted on 1-RX)", "boards": "2rx, 1rx (L3 not fitted on 1-RX)",
        "part": "LQW15AN9N9J80D 9.9 nH", "what": "RF choke on the TRF37A73 RFOUT/VCC at 5.8 GHz",
        "f_ghz": 5.8, "s21_db": round(db(s21), 3), "s11_db": round(db(s11), 2),
        "z_re_ohm": round(z.real, 2), "z_im_ohm": round(z.imag, 1), "srf_ghz": round((srf or f_pk) / 1e9, 1),
        "loss_db": round(loss, 3), "loss_db_worst": round(-db(s21_worst), 3), "loss_db_100nh": round(-db(s21_100), 3),
        "status": status(max(loss, -db(s21_worst)), 0.1, 0.3) if (srf or f_pk) >= 1.2 * F0 else "marginal",
        "basis": "datasheet+s2p (Murata file; datasheet SRF minimum)",
        "source": "%s; %s; %s" % (SRC["lqw"], SRC["lqw_ds"], SRC["trf_ds"]),
        "note": ("|Z| = %.0f ohm at 5.8 GHz (%.1f%+.0fj), a shunt loss of %.3f dB on the 50 ohm output (%.3f dB for the 100 nH the TRF37A73 is characterised with, "
                 "|Z| %.0f ohm); worst case in the band with L -5%% and no self-capacitance %.3f dB; the measured file is inductive up to its self-resonance "
                 "(impedance peak %.0f ohm at %.1f GHz, reactance changes sign at %s), while the datasheet only guarantees SRF >= 6.0 GHz, %.1f%% above 5.8 GHz and "
                 "%.1f%% above the 5.9 GHz band edge; an SRF just above the carrier is a parallel resonance, which raises the choke impedance, so the datasheet "
                 "minimum is not a loading risk at 5.8 GHz (the inductive worst case above already costs only %.3f dB); the model fitted to the file: "
                 "L %.3g nH, Cp %.3g pF, Rs %.2g ohm (matched at 5.8 GHz)"
                 % (abs(z), z.real, z.imag, loss, -db(s21_100), abs(z100), -db(s21_worst), z_pk, f_pk / 1e9,
                    "%.1f GHz" % (srf / 1e9) if srf else "no frequency below 20 GHz", (6.0e9 / F0 - 1) * 100, (6.0e9 / BAND[1] - 1) * 100,
                    -db(s21_worst), c["l_h"] * 1e9, c["cp_f"] * 1e12, c["r_ohm"])),
    })

    # ---- 0.6 nH supply inductor (information)
    f, zf = load_z("tdk/mlg1005s0n6bt000.s2p")
    z = interp(f, zf, F0)
    out.append({
        "id": "ind06", "refdes": "L2, L4 (L4 not fitted on 1-RX)", "boards": "2rx, 1rx (L4 not fitted on 1-RX)",
        "part": "MLG1005S0N6BT000 0.6 nH", "what": "LNA supply inductor at 5.8 GHz",
        "f_ghz": 5.8, "s21_db": "", "s11_db": "", "z_re_ohm": round(z.real, 2), "z_im_ohm": round(z.imag, 1), "srf_ghz": "",
        "status": "info", "basis": "datasheet+s2p",
        "source": "%s; %s" % (SRC["mlg"], SRC["sky_ds"]),
        "note": ("the Skyworks evaluation board has this value on VCC (Figure 10 L1 0.6 nH), so it is the vendor's circuit; the file gives %.1f%+.1fj ohm at 5.8 GHz "
                 "(an effective %.2f nH against 0.6 nH nominal); no limit to check against, listed for the record"
                 % (z.real, z.imag, z.imag / w(F0) * 1e9)),
    })

    # ---- splitter
    r = m["split"]["r_ohm"]
    ideal = Z0 / 3
    sp = star(r, Z0, Z0)
    spi = star(ideal, Z0, Z0)
    worst = {"s21": 0.0, "s11": -999.0}
    for d1 in (-0.01, 0.01):
        for d2 in (-0.01, 0.01):
            for d3 in (-0.01, 0.01):
                # tolerance on the three resistors individually: a general star solve
                v = star3(r * (1 + d1), r * (1 + d2), r * (1 + d3))
                worst["s21"] = max(worst["s21"], abs(db(v["s21"]) - db(sp["s21"])), abs(db(v["s31"]) - db(sp["s21"])))
                worst["s11"] = max(worst["s11"], db(v["s11"]))
    zin = r + (r + Z0) / 2
    i = 1 / (Z0 + zin)
    share = (i * i * r) / (i * i * zin)
    p_r9 = levels.get("R9", float("nan"))
    p_w = 1e-3 * 10 ** (p_r9 / 10) * share
    load_sens = []
    for zl in (25.0, 50.0, 100.0):
        v = star(r, Z0, zl)
        load_sens.append({"pll_load_ohm": zl, "s11_db": round(db(v["s11"]), 1), "tx_arm_db": round(db(v["s21"]), 2),
                          "pll_arm_db": round(db(v["s31"]), 2)})
    out.append({
        "id": "split", "refdes": "R9, R11, R12", "boards": "2rx, 1rx", "part": "0402WGF169JTCE 16.9 ohm 1% x3",
        "what": "3-resistor star splitter at 5.8 GHz",
        "f_ghz": 5.8, "s21_db": round(db(sp["s21"]), 3), "s11_db": round(db(sp["s11"]), 1),
        "z_re_ohm": round(zin, 2), "z_im_ohm": 0, "srf_ghz": "",
        "status": "pass" if (db(sp["s11"]) < -30 and abs(db(sp["s21"]) + 6.02) < 0.1 and worst["s21"] < 0.1) else "marginal",
        "basis": "computed (ideal resistors, 50 ohm ports)",
        "source": "%s; levels.csv (VCO output at R9, level plan step 3)" % SRC["res"],
        "note": ("S21 = S31 = %.3f dB (a lossless splitter would be -3.01 dB; an ideal %.2f ohm star gives %.2f dB and a perfect match), S11 %.1f dB, "
                 "port-to-port isolation S23 = S21 by symmetry; 1%% resistors move either arm by at most %.3f dB and S11 stays below %.1f dB; with the PLL arm "
                 "terminated in 25 ohm or 100 ohm instead of 50 the TX arm moves to %.2f dB and %.2f dB (the ADF4158 RFIN impedance is not modelled); "
                 "R9 carries %.1f%% of the input power: %.2f mW at the highest VCO level of the level plan (%.1f dBm) against 62.5 mW (1/16 W); "
                 "16.9 ohm is the E96 value, 16.5 ohm is slightly nearer 16.67 ohm and not needed"
                 % (db(sp["s21"]), ideal, db(spi["s21"]), db(sp["s11"]), worst["s21"], worst["s11"],
                    load_sens[0]["tx_arm_db"], load_sens[2]["tx_arm_db"], share * 100, p_w * 1e3, p_r9)),
        "sensitivity": load_sens,
    })

    # ---- pads
    from_qpa = qpa_s11_db()
    for tag, refd, part, nominal, src_key, att_typ, vswr_typ, vswr_max, rating_dbm, in_ref in (
            ("pad3", "U12", "YAT-3A+", 3.0, "yat", 2.92, 1.20, 1.7, 33.0, "U12"),
            ("pad6", "U3", "PAT1220-C-6DB-T5", 6.0, "pat", 6.0, 1.3, 1.3, 20.0, "U3")):
        p = m[tag]
        rl_typ = vswr_to_rl(vswr_typ)
        rl_max = vswr_to_rl(vswr_max)
        pin = levels.get(in_ref, float("nan"))
        s_t = solve_bench(tag, m, F0)
        tol = 0.3 if tag == "pad6" else 0.5      # PAT1220 +-0.3 dB (p1); YAT-3A+ min/max 2.5 / 3.5 dB around 3
        dev = abs(att_typ - nominal)
        note = ("ideal %.0f dB T-pad: series %.4g ohm, shunt %.4g ohm (pi: shunt %.4g, series %.4g); the ideal circuit gives %.3f dB and S11 %.1f dB, the vendor does not publish "
                "the internal values; datasheet %s: %.2f dB at 5.8 GHz (nominal %.0f, %+.2f dB), VSWR %.2f typ (return loss %.1f dB), limit %.2f (%.1f dB); "
                "highest input in the level plan %.1f dBm against %.0f dBm rated (%.1f dB margin)"
                % (nominal, p["t_series_ohm"], p["t_shunt_ohm"], p["pi_shunt_ohm"], p["pi_series_ohm"], -db(s_t["s21"]), db(s_t["s11"]),
                   part, att_typ, nominal, att_typ - nominal, vswr_typ, rl_typ, vswr_max, rl_max, pin, rating_dbm, rating_dbm - pin))
        if tag == "pad3":
            gain_pad = att_typ + assumed
            note += ("; the pad improves the match seen from the splitter: the QPA9501 input return loss at 5.8 GHz is %.1f dB (S11 of the vendor file), "
                     "seen through the pad and C300 it is %.1f dB" % (-from_qpa, -from_qpa + 2 * gain_pad))
        out.append({
            "id": tag, "refdes": refd, "boards": "2rx, 1rx", "part": part, "what": "%.0f dB fixed attenuator at 5.8 GHz" % nominal,
            "f_ghz": 5.8, "s21_db": -att_typ, "s11_db": round(-rl_typ, 1), "z_re_ohm": "", "z_im_ohm": "", "srf_ghz": "",
            "pin_max_dbm": pin, "rating_dbm": rating_dbm,
            "status": "pass" if (dev <= tol and pin <= rating_dbm - 3 and rl_max >= 10) else "marginal",
            "basis": "datasheet (no S-parameter file on file); ideal T-pad computed",
            "source": SRC[src_key] + ("; " + SRC["qpa"] if tag == "pad3" else ""), "note": note,
        })
    return out


def star3(r1, r2, r3, z1=Z0, z2=Z0, z3=Z0):
    """Star with three different arm resistors: port 1 input (source 1 V behind z1), ports 2 and 3 loaded."""
    # nodal analysis, unknowns v1 (input node), vc (centre)
    g1 = 1 / z1
    a, b, c = 1 / r1, 1 / (r2 + z2), 1 / (r3 + z3)
    # node v1: (v1 - 1) g1 + (v1 - vc) a = 0 ; node vc: (vc - v1) a + vc (b + c) = 0
    vc = a * (g1 / (g1 + a)) / (a + b + c - a * a / (g1 + a))
    v1 = (g1 + a * vc) / (g1 + a)
    v2 = vc * z2 / (r2 + z2)
    v3 = vc * z3 / (r3 + z3)
    return {"s11": 2 * v1 - 1, "s21": 2 * v2, "s31": 2 * v3}


def vswr_to_rl(vswr):
    g = (vswr - 1) / (vswr + 1)
    return -20 * math.log10(g)


def qpa_s11_db():
    f, s11, _ = read_s2p(FILES / "qorvo" / "qpa9501.s2p")
    return db(interp(f, s11, F0))


# ---- output --------------------------------------------------------------------------------------------------
CSV_COLUMNS = ["id", "refdes", "boards", "part", "what", "f_ghz", "s21_db", "s11_db", "z_re_ohm", "z_im_ohm", "srf_ghz",
               "status", "basis", "source", "note"]


def outputs(m, rows) -> dict:
    """The four files this model writes, as text: {path: text}."""
    import io
    from passives_asc import asc_text
    buf = io.StringIO()
    wr = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, extrasaction="ignore", lineterminator="\r\n")
    wr.writeheader()
    wr.writerows(rows)
    return {SIM / "passives.net": netlist_text(m), SIM / "passives.asc": asc_text(m), HERE / "passives.csv": buf.getvalue(),
            HERE / "passives.json": json.dumps({"models": m, "checks": rows, "statuses": {r["id"]: r["status"] for r in rows}}, indent=1,
                                               default=str) + "\n"}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="build in memory and compare with the committed files; writes nothing; exit 1 when they differ")
    ap.add_argument("--show", action="store_true", help="print one line per check (S21, S11, status), write nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="not available: the part values are read from the netlist and the vendor files; change those (the LTspice benches run through passives_sim.py)")
    a = ap.parse_args(argv)
    if a.set:
        ap.error("passives.py takes no --set (see --help)")
    m = build_models()
    rows = checks(m)
    files = outputs(m, rows)
    if a.check:
        stale = [p.relative_to(HERE).as_posix() for p, t in files.items() if not p.exists() or p.read_bytes().decode() != t]
        if stale:
            print(f"passives: stale: {', '.join(stale)} differ from what this run computes; run without --check (this check wrote nothing)")
            return 1
        print(f"passives: check ok; {len(files)} files up to date (nothing written)")
        return 0
    if not a.show:
        SIM.mkdir(exist_ok=True)
        for p, t in files.items():
            p.write_bytes(t.encode())
    print("%-6s %-9s %8s %8s  %s" % ("id", "status", "S21 dB", "S11 dB", "what"))
    print("%-6s %-9s %8s %8s  %s" % ("-" * 6, "-" * 9, "-" * 8, "-" * 8, "-" * 4))
    num = lambda x: "%.2f" % float(x) if str(x) not in ("", "None") else ""  # noqa: E731
    for r in rows:
        print("%-6s %-9s %8s %8s  %s" % (r["id"], r["status"], num(r["s21_db"]), num(r["s11_db"]), r["what"]))
    return 0


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(HERE))
    sys.exit(main())
