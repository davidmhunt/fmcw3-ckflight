#!/usr/bin/env python3
"""rf-01 step 2, ana-03 step 1: write analysis/33_rf_chain/stages.csv, the per-stage RF numbers at 5.8 GHz.

One row per stage of chain.yaml (2-RX) and chain_1rx.yaml (1-RX); a stage whose parts and numbers
are the same on both boards has one row with boards = "2rx,1rx". The 1-RX rows are kept only until the
report and deck are rewritten (ana-03 step 7); the 1-RX is shelved and no model of this folder is extended
for it. The 2-RX component values (splitter arms, the IF amplifier resistors and their tolerance codes) are
read from the netlist of kicad/ when this file is built (analysis/31_power/netlist.py, `kicad-cli sch export
netlist`), not typed. Columns:

  stage_id, boards, refdes, part, role, freq_ghz, freq_note,
  gain_db / gain_src            gain (+) or loss (-) at 5.8 GHz, dB; IF amp: differential voltage gain
  nf_db / nf_src                noise figure (a passive at 290 K: its loss)
  op1db_dbm / op1db_src         output 1 dB compression point
  max_in_dbm / max_in_src       highest input the part takes (absolute maximum, rated power or the top of
                                the recommended range; max_in_src says which)
  min_in_dbm / min_in_src       lowest recommended input (LO drive, PLL RFIN)
  out_level_dbm / out_level_src output level of a source (VCO)
  fs_vpp / snr_dbc / adc_src    ADC full scale (differential, V p-p) and SNR
  gain_includes                 what else the gain number contains (the ADL5802 conversion gain includes
                                its balun, so step 3 must not count the balun twice)
  data_basis                    datasheet | datasheet+s2p | datasheet-only | computed | assumed | unpublished
  sparam_file, sparam_s21_db    vendor S-parameter file (par-02 manifest id) and its |S21| at 5.8 GHz
                                (a balun: the S21 to one balanced port)
  vendor_gain_db                the gain the vendor file gives at 5.8 GHz in the same terms as gain_db (a
                                balun: the power sum of both balanced ports); blank where no file is on record
  vendor_minus_typ_db           vendor_gain_db minus gain_db (QPA9501: the file is 1.1 dB under the datasheet)
  gain_min_db / gain_max_db     lowest and highest gain (a loss is negative) the sources support, typical
                                lying between; nf_min_db / nf_max_db, op1db_min_dbm / op1db_max_dbm and
                                out_level_min_dbm / out_level_max_dbm likewise. minmax_src says where each
                                bound comes from, and for a blank bound why it is blank ("unpublished:" the
                                source gives a typical value only; "pending:" a later step of ana-03 fills it)
  t_amb_min_c / t_amb_max_c     the ambient of the requirements (analysis/targets/default.yaml)
  values_at                     the temperature the typical and bound figures of the row hold at
  t_rated_min_c / t_rated_max_c / t_rated_src   the part's rated operating range and the datasheet page
                                (blank, with "no rating read", for a part whose rating is not on file: a finding)
  t_local_min_c / t_local_max_c / t_local_typ_max_c   the local temperature of the part from ana-01
                                (analysis/31_power/local_temperature.csv), at the cold and hot ambient
  t_corner_max_c / t_status     the hot temperature an electrical corner may use, clamped at the rated maximum,
                                and "within rating", "above rating" (a thermal finding of ana-01, not an
                                electrical corner) or "unrated"
  note

Every value cell has a source cell naming the par-02 manifest id (datasheets/manifest.yaml), the PDF page
and the test condition, or the repo file it is computed from. Page numbers are PDF pages. Where a figure
is read from a graph the source says so. Run:  ./run uv run python analysis/33_rf_chain/build_stages.py
"""
import csv
import importlib.util
import itertools
import json
import math
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
OUT = HERE / "stages.csv"
FILES = ROOT / "datasheets" / "files"
F0 = 5.8e9
sys.path.insert(0, str(ROOT / "tools"))
import targets as tgt  # noqa: E402  (tools/targets.py)


def _load(name, path):
    """Import a module of another analysis folder by path (their names would clash on sys.path)."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RX = _load("rfchain_rxdata", HERE / "rxdata.py")                                  # the mixer and gain-block curves (ana-03 step 4)
N = _load("ana01_netlist", ROOT / "analysis" / "31_power" / "netlist.py")        # the 2-RX netlist, one source of values
SP = _load("rfchain_splitter", HERE / "splitter.py")                              # the splitter bound (ana-03 step 2)
LOCAL_T_CSV = ROOT / "analysis" / "31_power" / "local_temperature.csv"
PASSIVES_CSV = HERE / "passives.csv"
COUPLER_JSON = HERE / "coupler.json"

COLUMNS = ["stage_id", "boards", "refdes", "part", "role", "freq_ghz", "freq_note",
           "gain_db", "gain_src", "nf_db", "nf_src", "op1db_dbm", "op1db_src",
           "max_in_dbm", "max_in_src", "min_in_dbm", "min_in_src",
           "out_level_dbm", "out_level_src", "fs_vpp", "snr_dbc", "adc_src",
           "gain_includes", "data_basis", "sparam_file", "sparam_s21_db",
           "vendor_gain_db", "vendor_minus_typ_db",
           "gain_min_db", "gain_max_db", "nf_min_db", "nf_max_db", "op1db_min_dbm", "op1db_max_dbm",
           "out_level_min_dbm", "out_level_max_dbm", "minmax_src",
           "t_amb_min_c", "t_amb_max_c", "values_at", "t_rated_min_c", "t_rated_max_c", "t_rated_src",
           "t_local_min_c", "t_local_max_c", "t_local_typ_max_c", "t_corner_max_c", "t_status", "note"]


# ---- Touchstone ------------------------------------------------------------------------------------------
def read_touchstone(text, nports):
    """Return (freqs_hz, {(i, j): [dB]}) from a dB/angle Touchstone text (nports 2 or 3)."""
    unit, fmt = 1.0, None
    nums = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("!"):
            continue
        if ln.startswith("#"):
            tok = ln[1:].upper().split()
            unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}[tok[0]]
            fmt = tok[2]
            continue
        nums += [float(x) for x in ln.split()]
    if fmt != "DB":
        raise ValueError("only dB/angle Touchstone is handled")
    per = 1 + 2 * nports * nports
    freqs, data = [], {(i, j): [] for i in range(nports) for j in range(nports)}
    for k in range(0, len(nums) - per + 1, per):
        rec = nums[k:k + per]
        freqs.append(rec[0] * unit)
        vals = rec[1:]
        for i in range(nports):
            for j in range(nports):
                # 2-port files list S11 S21 S12 S22; 3-port files list S11 S12 S13 / S21 ... row by row
                idx = (j * 2 + i) if nports == 2 else (i * nports + j)
                data[(i, j)].append(vals[2 * idx])
    return freqs, data


def at(freqs, db, f=F0):
    """Linear interpolation in dB at f (exact points are returned as they are)."""
    for a, b, x, y in zip(freqs, freqs[1:], db, db[1:]):
        if a <= f <= b:
            return x if b == a else x + (y - x) * (f - a) / (b - a)
    raise ValueError(f"{f} Hz outside the file")


def sparams():
    """The three vendor files on file (par-02): TRF37A73 s2p (zip), QPA9501 s2p, Johanson 5400BL15B050 s3p."""
    out = {}
    with zipfile.ZipFile(FILES / "ti" / "slam237.zip") as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".s2p"))
        out["trf"] = read_touchstone(z.read(name).decode(errors="ignore"), 2)
    out["qpa"] = read_touchstone((FILES / "qorvo" / "qpa9501.s2p").read_text(errors="ignore"), 2)
    out["bal"] = read_touchstone((FILES / "johanson" / "5400bl15b050.s3p").read_text(errors="ignore"), 3)
    return out


def balun_il(s3):
    """Mean insertion loss of the unbalanced port to the two balanced ports (power sum), dB, at 5.8 GHz."""
    f, d = s3
    s21 = at(f, d[(1, 0)])
    s31 = at(f, d[(2, 0)])
    return -10 * math.log10(10 ** (s21 / 10) + 10 ** (s31 / 10)), s21, s31, at(f, d[(0, 0)])


# ---- hand calculations -------------------------------------------------------------------------------------
def star_splitter(r=16.9, z0=50.0):
    """3-resistor star, all arms r ohm, ports 50 ohm: S21 in dB (any pair), and the share of the input power
    that the input arm resistor dissipates. Worked by hand in tests/test_level_plan.py as well."""
    zin = r + (r + z0) / 2          # input arm + the two output arms (r + z0 each) in parallel
    # source Vs = 1 with z0 behind it: current i = Vs / (z0 + zin); centre node = i * (r + z0) / 2
    i = 1.0 / (z0 + zin)
    vcenter = i * (r + z0) / 2
    vb = vcenter * z0 / (r + z0)    # voltage across the 50 ohm load of one output port
    s21 = 2 * vb                    # S21 = 2 V2 / Vs for equal port impedances
    p_in = i * i * zin              # power into the arm network
    p_r_in = i * i * r              # of which in the input arm resistor
    return 20 * math.log10(s21), p_r_in / p_in, zin


def star_arms(ra, rb, rc, z0=50.0):
    """Star with an input arm ra and output arms rb (TX) and rc (PLL), ports z0: (S21, S31) in dB. For equal
    arms this is star_splitter(); the tests work the unequal case by hand."""
    zb, zc = rb + z0, rc + z0
    zpar = zb * zc / (zb + zc)
    vc = zpar / (z0 + ra + zpar)              # centre node for a source of 1 V behind z0
    return 20 * math.log10(2 * vc * z0 / zb), 20 * math.log10(2 * vc * z0 / zc)


def star_bounds(ra, rb, rc, tol, z0=50.0):
    """(min, max) of S21 and of S31 in dB over the 2^3 corners of every arm at +-tol."""
    s21, s31 = [], []
    for sa, sb, sc in itertools.product((1 - tol, 1 + tol), repeat=3):
        a, b = star_arms(ra * sa, rb * sb, rc * sc, z0)
        s21.append(a)
        s31.append(b)
    return (min(s21), max(s21)), (min(s31), max(s31))


def resistor_tol(mpn):
    """Tolerance from the Uniroyal 0402WG series code (F = 1 %, J = 5 %), dk-0402wgf169jtce / dk-0402wgf1001tce."""
    m = re.match(r"0402WG([FJ])", mpn)
    if not m:
        raise ValueError(f"resistor MPN {mpn!r} is not a 0402WG part: its tolerance is not known")
    return {"F": 0.01, "J": 0.05}[m.group(1)]


def amp_gain_bounds(nl, rin, rfb):
    """Differential gain of an inverting stage with input resistors `rin` and feedback resistors `rfb` (refdes
    lists, both legs): typical and the +-tolerance corners, in dB."""
    ri, rf = sum(nl.r(r) for r in rin), sum(nl.r(r) for r in rfb)
    ti = max(resistor_tol(nl.comps[r]["mpn"]) for r in rin)
    tf = max(resistor_tol(nl.comps[r]["mpn"]) for r in rfb)
    g = lambda i, f: 20 * math.log10(f / i)  # noqa: E731
    return g(ri, rf), g(ri * (1 + ti), rf * (1 - tf)), g(ri * (1 - ti), rf * (1 + tf))


def dbm(w):
    return 10 * math.log10(w / 1e-3)


def build():
    nl = N.read()
    CPL = json.loads(COUPLER_JSON.read_text())             # the coupler Z1 of the openEMS run (coupler.py, ana-03 step 3)
    sp = sparams()
    f_t, d_t = sp["trf"]
    trf_s21 = at(f_t, d_t[(1, 0)])
    f_q, d_q = sp["qpa"]
    qpa_s21 = at(f_q, d_q[(1, 0)])
    bal_il, bal_s21, bal_s31, bal_s11 = balun_il(sp["bal"])
    r_arm = nl.r("R9")
    if not (nl.r("R11") == nl.r("R12") == r_arm):
        raise ValueError("R9, R11 and R12 differ in the netlist: the splitter rows assume three equal arms")
    split_mpn = nl.comps["R9"]["mpn"]
    split_tol = resistor_tol(split_mpn)
    split_s21, split_share, split_zin = star_splitter(r_arm)
    split_max = dbm(0.0625 / split_share)          # 1/16 W on the input arm resistor R9
    # ana-03 step 2 (R5): every phase of the reflections of the unterminated PLL input, the TX arm and the VCO (splitter.py)
    sb = SP.headline(r_arm, r_arm, r_arm, split_tol, at(f_q, d_q[(0, 0)]))
    tx_lo, tx_hi, pll_lo, pll_hi = sb["tx_min_db"], sb["tx_max_db"], sb["pll_min_db"], sb["pll_max_db"]
    (tb_lo, tb_hi), _ = star_bounds(r_arm, r_arm, r_arm, split_tol)          # the tolerance corners alone (step 1)
    r_part = f"{split_mpn} {r_arm:g} ohm {split_tol * 100:g}% 1/16 W"

    TRF_DS = "ti-trf37a73-datasheet"
    rows = []

    def add(**kw):
        row = {c: "" for c in COLUMNS}
        row.update({k: ("" if v is None else v) for k, v in kw.items()})
        row["freq_ghz"] = row["freq_ghz"] if row["freq_ghz"] != "" else 5.8
        rows.append(row)
        return row

    r = lambda x, n=2: round(x, n)
    ASM_C = ("assumed: 0.1 dB, the figure par-07 uses for C300 (analysis/02_pa/candidates.yaml, 'Drive at RFIN'); "
             "no S-parameter file for the part (dk-cl05c100jb5nnnc p1: C0G 10 pF 0402, no RF data), step 4 checks it")
    ASM_C18 = ("assumed: 0.1 dB as for C300 (analysis/02_pa/candidates.yaml); no S-parameter file for the part "
               "(dk-0402cg180j500nt: C0G 18 pF 0402, no RF data), step 4 checks it")
    BOTH = "2rx,1rx"

    # ---- VCO and splitter ---------------------------------------------------------------------------------------
    add(stage_id="vco", boards=BOTH, refdes="U10", part="HMC431LP4E", role="VCO, source of TX, LO and PLL feed",
        freq_note="band 5.5-6.1 GHz; power is not stated at 5.8 GHz alone",
        out_level_dbm=2, out_level_src="adi-hmc431lp4-datasheet p1 Electrical Specifications: Power Output typ +2 dBm (min -1 dBm), Vcc 3 V, 25 C; "
        "p2 'Output Power vs. Tuning Voltage' graph",
        data_basis="datasheet", note="source: gain, NF and compression do not apply; harmonics 2nd -15 dBc, 3rd -30 dBc (p1)")
    for sid, ref, role, extra in [
            ("split_in", "R9", "splitter input arm (3 x 16.9 ohm star)", "input arm; carries the input current of the star"),
            ("split_tx", "R11", "splitter arm to the TX pad U12", "arm to the TX pad"),
            ("split_pll", "R12", "splitter arm to the ADF4158 RFIN", "arm to the PLL")]:
        row = dict(stage_id=sid, boards=BOTH, refdes=ref, part=r_part, role=role,
                   data_basis="computed", note=extra)
        if sid == "split_in":
            row.update(max_in_dbm=r(split_max), max_in_src=(
                f"computed: 1/16 W on R9 (dk-0402wgf169jtce: 0402 'WG' = 1/16 W) / {split_share:.4f} share of the input power in R9 "
                "(star with 50 ohm ports)"))
        else:
            row.update(gain_db=r(split_s21), gain_src=(
                f"computed: 3 x {r_arm:g} ohm star in 50 ohm ports, S21 = 2 Vb/Vs = {split_s21:.3f} dB (an ideal 16.67 ohm star gives -6.02 dB); "
                f"value {r_arm:g} ohm from the netlist (R9 R11 R12), tolerance {split_tol * 100:g}% from the MPN code (dk-0402wgf169jtce)"),
                nf_db=r(-split_s21), nf_src="computed: matched passive at 290 K, NF = loss")
            lo_, hi_ = (tx_lo, tx_hi) if sid == "split_tx" else (pll_lo, pll_hi)
            what = ("the gain into the TX pad U12 (the wave incident on the pad: its and the PA's 50 ohm S21 hold their own mismatch)" if sid == "split_tx" else
                    "the level the ADF4158 sees (available power of the arm as a 50 ohm generator, the datasheet's reference)")
            row.update(gain_min_db=r(lo_), gain_max_db=r(hi_), nf_min_db=r(max(0.0, -hi_)), nf_max_db=r(-lo_),
                       minmax_src=(f"computed: splitter.py (ana-03 step 2, finding R5): {what} over the 2^3 corners of R9, R11, R12 at "
                                   f"+-{split_tol * 100:g}% (tolerance code of {split_mpn}, dk-0402wgf169jtce) and every phase of the reflections "
                                   f"of the PLL input (any passive load, |Gamma| up to {sb['gamma_load']:g}: the ADF4158 datasheet gives no RFIN impedance, p11 Figure 17), "
                                   f"of the TX arm (|Gamma| {sb['gamma_tx']:.2f}: YAT-3A+ VSWR 1.7 max, 2.5 dB least loss, QPA9501 S11 from its S-parameter file) "
                                   f"and of the VCO output (|Gamma| {sb['gamma_vco']:.2f}: HMC431LP4 return loss 6 dB typ); typical = matched 50 ohm ports"))
            row["note"] = extra + (f"; the star input impedance is {split_zin:.2f} ohm (match to 50 ohm: S11 about -37 dB); "
                                   f"resistor tolerance alone moves the loss by {max(split_s21 - tb_lo, tb_hi - split_s21):.2f} dB at most")
        add(**row)
    # ---- TX path --------------------------------------------------------------------------------------------------
    add(stage_id="pad_tx", boards=BOTH, refdes="U12", part="YAT-3A+", role="3 dB attenuator ahead of the PA",
        freq_note="typical performance table lists 5.0 and 8.0 GHz; 5.8 GHz is interpolated between them",
        gain_db=-2.92, gain_src="minicircuits-yat-3a-datasheet p4 Typical Performance Data, 25 C, 50 ohm CPW, Pin -10 dBm: 2.91 dB at 5.0 GHz, 2.95 dB at 8.0 GHz (interpolated); p2 limits at 5-15 GHz 2.5 min, 2.98 typ, 3.5 max",
        nf_db=2.92, nf_src="computed: matched passive at 290 K, NF = loss",
        max_in_dbm=33.0, max_in_src="minicircuits-yat-3a-datasheet p2 Maximum Ratings: RF input power 2 W at 25 C case (derated linearly to 1 W at 85 C)",
        data_basis="datasheet", note="VSWR 1.11 at 5 GHz, 1.20 typ 5-15 GHz (p2, p4); no S-parameter file on file")
    add(stage_id="dcblock_pa", boards=BOTH, refdes="C300", part="CL05C100JB5NNNC 10 pF", role="DC block between pad and PA",
        gain_db=-0.1, gain_src=ASM_C, nf_db=0.1, nf_src="computed: passive at 290 K, NF = loss",
        data_basis="assumed")
    add(stage_id="pa", boards=BOTH, refdes="U14", part="QPA9501TR13", role="power amplifier",
        freq_note="the datasheet lists 5800 MHz",
        gain_db=32, gain_src=(f"qorvo-qpa9501-datasheet p2 Electrical Specifications, 5800 MHz Small Signal Gain typ 32 dB (min 29.5, max 36), "
                              f"VCC 5.0 V, PA_EN 3.0 V, 25 C; the 2015 S-parameter file reads {qpa_s21:.2f} dB at 5.8 GHz (bias not stated)"),
        nf_db=7, nf_src="qorvo-qpa9501-datasheet p2 Noise Figure typ 7 dB (no frequency stated), same conditions",
        op1db_dbm=33, op1db_src="qorvo-qpa9501-datasheet p2 P1dB at 5800 MHz typ +33 dBm (min +29.5 dBm), same conditions",
        max_in_dbm=5, max_in_src="qorvo-qpa9501-datasheet p2 Absolute Maximum Ratings: RF input power, CW, 50 ohm, 25 C, +5 dBm",
        data_basis="datasheet+s2p", sparam_file="qorvo-qpa9501-sparams", sparam_s21_db=r(qpa_s21),
        note="Psat not given; input P1dB about +2 dBm (33 - 32 + 1, derived); Icc 450-650 mA at 22 dBm average (p2); Value field of U14 still reads TQP5525, MPN QPA9501TR13")
    add(stage_id="coupler", boards=BOTH, refdes="Z1", part="printed 15 dB directional coupler",
        role="through path U14 to SMA U15 (coupled port goes to the LO pad U3)",
        gain_db=-0.5, gain_src="assumed: about 0.5 dB U14 to the SMA (3.3 mm of line plus the printed coupler; ideal through loss 0.14 dB = 10 log10(1 - 10^-1.5)); analysis/02_pa/candidates.yaml 'Output loss', directive par-07; no datasheet exists",
        nf_db=0.5, nf_src="computed: passive at 290 K, NF = loss",
        data_basis="assumed", note="no vendor data; the coupler was tuned by CST in the upstream design (docs/surveys/upstream-survey.md, commit 5bd5c1a); measure with a VNA or a coax test point before relying on it")
    cpl_typ = CPL["cases"][CPL["headline_case"]]["spots"]["5.80"]["coupling_with_line_loss_db"]
    add(stage_id="coupler_cpl", boards=BOTH, refdes="Z1", part="printed directional coupler (footprint name: 15 dB)",
        role="coupled port to the LO pad U3 (stage id 'coupler' in the chain files, port out_coupled)",
        gain_db=-cpl_typ, gain_src=(f"computed: openEMS model of the footprint on JLC06161H-3313, case {CPL['headline_case']} (the mask openings the board draws), "
                                    f"coupling at 5.8 GHz plus the {CPL['line_loss']['db']:.2f} dB of the line (coupler.json, coupler.py, finding R6); "
                                    "the footprint name's 15 dB is the nominal the upstream design was tuned for"),
        nf_db=cpl_typ, nf_src="computed: passive at 290 K, NF = loss",
        data_basis="computed", note="no measurement of Z1 exists: a VNA on the first board settles it (finding R6); the LO level scales with it dB for dB")
    add(stage_id="coupler_term", boards=BOTH, refdes="R17", part="0402WGF499JTCE 49.9 ohm", role="termination of the isolated port",
        data_basis="unpublished", note="no RF number: it takes only the leakage of the isolated port")
    add(stage_id="tx_out", boards=BOTH, refdes="U15", part="CONSMA003.062", role="TX antenna connector",
        data_basis="unpublished", note="dk-consma003.062 is a mechanical drawing, no VSWR or insertion loss; connector loss is inside the 0.5 dB assumed for the coupler row; the 1-RX board has not decided its SMA (rx1-sma)")

    # ---- LO path ----------------------------------------------------------------------------------------------------
    add(stage_id="pad_lo", boards=BOTH, refdes="U3", part="PAT1220-C-6DB-T5", role="6 dB attenuator on the coupled LO",
        gain_db=-6.0, gain_src="pat1220-attenuator-datasheet p4 'PAT1220 6dB attenuation' graph (read from the graph: -6.0 dB flat to 10 GHz); p1 tolerance +-0.3 dB (PAT1220 column)",
        nf_db=6.0, nf_src="computed: matched passive at 290 K, NF = loss",
        max_in_dbm=20.0, max_in_src="pat1220-attenuator-datasheet p1 Rated power 100 mW (PAT1220) at 70 C ambient; derating curve p3",
        data_basis="datasheet", note="operating frequency DC-10 GHz, VSWR <1.3 (p1; the DC-3 GHz limit in analysis/02_pa is the PAT1632's column, not the PAT1220's); the susumu-pat1220-model S-parameter file is not on file")
    add(stage_id="lo_vias", boards=BOTH, refdes="F1,F2", part="Via", role="RF track and vias carrying the LO from the coupler to the mixer sheet",
        gain_db=-CPL["lo_path"]["total_db"], gain_src=(f"computed: the tracks of the nets Net-(U3-Pad2) and /LO ({CPL['lo_path']['track_loss_db']} dB, analysis 18's loss per millimetre on "
                                                       f"JLC06161H-3313) and the two layer changes ({CPL['lo_path']['via_total_db']} dB, openEMS of analysis 18); coupler.json lo_path"),
        nf_db=CPL["lo_path"]["total_db"], nf_src="computed: passive at 290 K, NF = loss",
        data_basis="computed", note="analysis 18 does not state the uncertainty of its line loss, so the row has no bounds")
    # balun rows: 2-RX Johanson file, 1-RX TDK datasheet only
    j_note = (f"S-parameter file johanson-5400bl15b050-sparams (measured 9 May 2008): S21 {bal_s21:.2f} dB and S31 {bal_s31:.2f} dB to the two "
              f"balanced ports, S11 {bal_s11:.1f} dB at 5.8 GHz; the file is for the legacy P/N 5400BL15B050")
    j_gain = dict(
        gain_db=r(-bal_il), gain_src=(f"johanson-5400bl15b050-sparams: power sum of |S21|^2 and |S31|^2 at 5.8 GHz = {bal_il:.2f} dB loss; "
                                      "johanson-5400bl15b0050001e-datasheet p1 Insertion Loss 1.0 dB max (passband 4900-5875 MHz)"),
        nf_db=r(bal_il), nf_src="computed: passive at 290 K, NF = loss",
        max_in_dbm=33.0, max_in_src="johanson-5400bl15b0050001e-datasheet p1 Maximum Ratings: power capacity 2 W max CW",
        data_basis="datasheet+s2p", sparam_file="johanson-5400bl15b050-sparams", sparam_s21_db=r(bal_s21),
        note=j_note + "; phase difference 180 +-10 deg, amplitude difference 2 dB max, return loss 9.5 dB min (datasheet p1)")
    t_gain = dict(
        gain_db=-0.8, gain_src="tdk-hhm1907b1-datasheet p3 Electrical Characteristics: insertion loss 0.8 dB max, 4900-5950 MHz (no typical value given)",
        nf_db=0.8, nf_src="computed: passive at 290 K, NF = loss (worst case)",
        data_basis="datasheet-only",
        note="datasheet-only (no S-parameter file on file): amplitude balance +-2.5 dB, phase balance 170-190 deg, return loss 10 dB min at the unbalanced port (p3); "
             "no power rating stated, so max input is not published; the 0.8 dB is the maximum, a typical loss is lower")
    add(stage_id="balun_lo", boards="2rx", refdes="U26", part="5400BL15B0050001E", role="LO balun (single-ended to differential)", **j_gain)
    add(stage_id="balun_lo", boards="1rx", refdes="U26", part="HHM1907B1", role="LO balun (single-ended to differential)", **t_gain)
    add(stage_id="dcblock_lo", boards=BOTH, refdes="C109,C110", part="CL05C100JB5NNNC 10 pF", role="LO DC blocks to the mixer",
        gain_db=-0.1, gain_src=ASM_C, nf_db=0.1, nf_src="computed: passive at 290 K, NF = loss", data_basis="assumed")

    # ---- mixer, per-board notes -----------------------------------------------------------------------------------
    mix_common = dict(
        refdes="U29", part="ADL5802ACPZ-R7",
        freq_note="the datasheet lists 5500 MHz (gain, NF, P1dB, IP3) and plots gain vs RF 4.9-6.1 GHz; 5800 MHz appears only in the blocking row and the spur table",
        gain_db=-3.0,
        gain_src="adi-adl5802-datasheet p4 Table 1, Dynamic Performance at fRF = 5500 MHz: Power Conversion Gain -3 dB (fn 15, 16: VS 5 V, VSET 4.8 V, LO 0 dBm, IF 380 MHz); p18 Fig. 54 (read from the graph) shows about -2.3 dB at 5.8 GHz, 25 C",
        nf_db=14, nf_src="adi-adl5802-datasheet p4 Table 1 at fRF = 5500 MHz: SSB noise figure 14 dB (VSET 4.8 V, LO 0 dBm); p18 Fig. 57 NF vs VSET",
        op1db_dbm=9, op1db_src="derived: input P1dB +13 dBm (adi-adl5802-datasheet p4 Table 1, fRF = 5500 MHz) + conversion gain -3 dB - 1 dB; the part is a mixer, so this is the equivalent output level into a 200 ohm differential load, not a datasheet figure",
        max_in_dbm=20, max_in_src="adi-adl5802-datasheet p5 Table 2 Absolute Maximum Ratings: RF input power 20 dBm (recommended input P1dB +13 dBm, p4)",
        gain_includes="RF balun 5400BL15B050, 4:1 IF transformer TC4-1W+ and PCB loss (p4 fn 16): do not subtract the balun row again without adding its loss back",
        data_basis="datasheet")
    mix_note_2 = ("no S-parameter file on file (adi-adl5802-sparams is a pending user-fetch, docs/user-fetch.md); RF channel stage 'mixer' of both receive paths (RF1 and RF2); VSET bias is R49 2 k with R50 DNP (board), the datasheet figures are at VSET 4.8 V; "
                  "IF load on the board is 49.9 ohm pull-ups (R51-R54) with the op amp input behind it, not the 200 ohm / TC4-1W+ of the test circuit; "
                  "IF2/OP2 is RX1 (P1), IF1/OP1 is RX2 (P2)")
    mix_note_1 = ("no S-parameter file on file (adi-adl5802-sparams is a pending user-fetch); only RF2 / OP2 (RX1, P1) is used; the balun in front is the TDK HHM1907B1, so the 5400BL15B050 loss inside the -3 dB is not the board's; "
                  "VSET bias is R49 2 k with R50 DNP, datasheet figures are at VSET 4.8 V; IF load is 49.9 ohm pull-ups with the op amp behind")
    add(stage_id="mixer", boards="2rx", role="dual down-converter, RF1 and RF2 into OP1 and OP2", note=mix_note_2, **mix_common)
    add(stage_id="mixer", boards="1rx", role="dual down-converter, RF2 only", note=mix_note_1, **mix_common)
    add(stage_id="mixer_lo", boards=BOTH, refdes="U29", part="ADL5802ACPZ-R7", role="mixer LO input (shared by both channels), pins 9 and 10",
        freq_note="LO frequency range 100-6000 MHz; the LO is 153-380 MHz below the RF in the test circuits, the radar LO equals the transmit frequency less the beat",
        min_in_dbm=-10, min_in_src="adi-adl5802-datasheet p3 Table 1 LO Interface: LO Power min -10 dBm (typ 0 dBm, max +10 dBm)",
        max_in_dbm=10, max_in_src="adi-adl5802-datasheet p3 Table 1 LO Interface: LO Power max +10 dBm (top of the specified range; no separate absolute maximum for the LO pins in Table 2, p5)",
        data_basis="datasheet", note="LO return loss 18 dB typ, 50 ohm, ac-coupled (p3, p6); the datasheet's 5.5 GHz figures use 0 dBm LO")

    # ---- PLL feed -----------------------------------------------------------------------------------------------------
    add(stage_id="dcblock_pll", boards=BOTH, refdes="C11,C8", part="CL05C100JB5NNNC 10 pF", role="DC block into the ADF4158 RFINA (C8 bypasses RFINB)",
        gain_db=-0.1, gain_src=ASM_C, nf_db=0.1, nf_src="computed: passive at 290 K, NF = loss", data_basis="assumed")
    add(stage_id="pll", boards=BOTH, refdes="U1", part="ADF4158CCPZ-RL7", role="PLL synthesizer, RFINA",
        freq_note="the RF input range 0.5-6.1 GHz; -10 to 0 dBm applies above 4 GHz",
        min_in_dbm=-10, min_in_src="adi-adf4158-datasheet p4 Table 1: RF Input Frequency (RFIN) 0.5-6.1 GHz, -10 dBm minimum to 0 dBm maximum",
        max_in_dbm=0, max_in_src="adi-adf4158-datasheet p4 Table 1: 0 dBm maximum (the top of the specified range)",
        data_basis="datasheet",
        note="phase detector frequency max 32 MHz (adi-adf4158-datasheet p4 Table 1, 'Phase Detector Frequency'); the firmware runs 40 MHz with R counter 1, see step 3 and docs/surveys/upstream-survey.md")

    # ---- receive chains ---------------------------------------------------------------------------------------------
    def rx_chain(pref, ant, lna, dc1, gain, dc2, balun, dc3, boards, bal_rows):
        add(stage_id=f"{pref}_sma", boards=boards, refdes=",".join(ant), part="CONSMA003.062 + 0.5 pF shunt GJM1555C1HR50WB01D", role=f"RX antenna connector {ant[0]}; {ant[1]} 0.5 pF shunt on the LNA input",
            data_basis="unpublished",
            note="no connector RF data (dk-consma003.062 is a drawing); the 0.5 pF shunt (GJM1555C1HR50WB01D) is the input match the SKY65404 datasheet asks for (p2) and is checked in step 4 with the Murata S-parameter file")
        add(stage_id=f"{pref}_lna", boards=boards, refdes=lna, part="SKY65404-31", role=f"LNA {lna}",
            freq_note="the datasheet gives band figures for 4900-5900 MHz; none at 5.8 GHz alone",
            gain_db=13, gain_src="skyworks-sky65404-datasheet p3 Table 4, 4900-5900 MHz, Enable Mode: gain typ 13 dB (min 11, max 16), VCC 3 V, V_ENABLE 3 V, 25 C",
            nf_db=1.0, nf_src="skyworks-sky65404-datasheet p3 Table 4: noise figure typ 1.0 dB (0.8 min, 1.5 max), same band and conditions",
            op1db_dbm=8, op1db_src="derived: in-band input P1dB -4 dBm typ (skyworks-sky65404-datasheet p3 Table 4, min -5, max -2) + gain 13 dB - 1 dB; the datasheet gives no output P1dB",
            max_in_dbm=1, max_in_src="skyworks-sky65404-datasheet p2 Table 2 Absolute Maximum Ratings: RF input power +1 dBm with the LNA enabled (+10 dBm disabled)",
            data_basis="datasheet",
            note="IIP3 +7 dBm typ (p3); S-parameters are shown only as a graph (p4 Fig. 3), the S2P file skyworks-sky65404-sparams is a pending user-fetch (docs/user-fetch.md)")
        add(stage_id=f"{pref}_dc1", boards=boards, refdes=dc1, part="0402CG180J500NT 18 pF", role="DC block between LNA and gain block",
            gain_db=-0.1, gain_src=ASM_C18, nf_db=0.1, nf_src="computed: passive at 290 K, NF = loss", data_basis="assumed")
        add(stage_id=f"{pref}_gain", boards=boards, refdes=gain, part="TRF37A73IDSGR", role=f"gain block {gain[0]}",
            freq_note="datasheet table lists 5000 and 6000 MHz; 5.8 GHz from the S2P file and the graphs",
            gain_db=r(trf_s21, 1), gain_src=(f"ti-trf37a73-sparams (SLAM237 HP8720D, 27 May 2014): S21 {trf_s21:.2f} dB at 5.8 GHz; "
                                              f"{TRF_DS} p5 Table 6.5: 11 dB at 5000 MHz, 10.5 dB at 6000 MHz; VCC 3.3 V, 25 C"),
            nf_db=5.7, nf_src=f"{TRF_DS} p7 Fig. 7 'NF vs Frequency', 25 C, 3.3 V (read from the graph at 5.8 GHz, +-0.2 dB); the table value 4.5 dB is at 2000 MHz only (p5)",
            op1db_dbm=9.3, op1db_src=f"{TRF_DS} p6 Fig. 3 'OP1dB vs Frequency', 25 C, 3.3 V (read from the graph at 5.8 GHz, +-0.5 dB); the table value 14.5 dBm is at 2000 MHz only (p5)",
            max_in_dbm=10, max_in_src=f"{TRF_DS} p4 Absolute Maximum Ratings: input power 10 dBm (the recommended range is < 3 dBm, p9)",
            data_basis="datasheet+s2p", sparam_file="ti-trf37a73-sparams", sparam_s21_db=r(trf_s21),
            note="OIP3 about 21.5 dBm at 5.8 GHz (p6 Fig. 5, read from the graph); L1/L3 9.9 nH bias choke self-resonance is step 4")
        add(stage_id=f"{pref}_dc2", boards=boards, refdes=dc2, part="0402CG180J500NT 18 pF", role="DC block after the gain block",
            gain_db=-0.1, gain_src=ASM_C18, nf_db=0.1, nf_src="computed: passive at 290 K, NF = loss", data_basis="assumed")
        for bb, bal_row in bal_rows:
            add(stage_id=f"{pref}_balun", boards=bb, refdes=balun, role=f"RF balun {balun}", **bal_row)
        add(stage_id=f"{pref}_dc3", boards=boards, refdes=dc3, part="CL05C100JB5NNNC 10 pF", role="DC blocks to the mixer RF inputs",
            gain_db=-0.1, gain_src=ASM_C, nf_db=0.1, nf_src="computed: passive at 290 K, NF = loss", data_basis="assumed")

    # receive chain 1 (P1) is on both boards, its balun differs; receive chain 2 (P2) is on the 2-RX board only
    rx_chain("p1", ("P1", "C48"), "U11", "C46", "U9", "C42", "U27", "C111,C112", BOTH,
             [("2rx", dict(part="5400BL15B0050001E", **j_gain)), ("1rx", dict(part="HHM1907B1", **t_gain))])
    rx_chain("p2", ("P2", "C57"), "U16", "C55", "U13", "C52", "U28", "C113,C114", "2rx",
             [("2rx", dict(part="5400BL15B0050001E", **j_gain))])

    # ---- IF, ADC ---------------------------------------------------------------------------------------------------------
    lt = "adi-lt6232-datasheet"
    def amp_gain(rin, rfb):
        g, glo, ghi = amp_gain_bounds(nl, rin, rfb)
        ri, rf_ = sum(nl.r(x) for x in rin), sum(nl.r(x) for x in rfb)
        tol = max(resistor_tol(nl.comps[x]["mpn"]) for x in rin + rfb)
        return dict(
            gain_db=r(g), gain_min_db=r(glo), gain_max_db=r(ghi),
            gain_src=(f"computed: differential gain ({'+'.join(rfb)})/({'+'.join(rin)}) = {rf_:g}/{ri:g} ohm = {rf_ / ri:g} = {g:.2f} dB "
                      f"(netlist values); {lt} p4 GBW 200 MHz at 1 MHz, VS 5 V, so the closed-loop bandwidth is about 18 MHz (noise gain 11)"),
            minmax_src=(f"computed: feedback resistors at -{tol * 100:g}% and input resistors at +{tol * 100:g}% and the reverse "
                        "(tolerance code of the MPN); the op amp's own gain error is far below this at the IF (GBW 200 MHz); resistor TCR not applied"))
    amp_common = dict(
        freq_note="IF band (beat frequency, up to about 1 MHz at the ADC), not 5.8 GHz",
        data_basis="datasheet",
        note=f"input common-mode range 1.5-4 V guaranteed by CMRR at VS = 5 V and input current abs max +-40 mA ({lt} p3, p2; the common mode is /ADC_VCMA or /ADC_VCMB), "
             f"so a power maximum does not apply; input noise 1.1 nV/rtHz typ at 10 kHz, 1 pA/rtHz balanced current noise, Rs 10 k ({lt} p3); the NF at the IF depends on the source (mixer output with 49.9 ohm pull-ups and 1 k input resistors) and is computed in step 3; "
             "output is rail to rail (p1); the IF filter ahead of it (L12/L13 or L14/L15 2.2 uH, C13 or C36 2.2 nF across) is a datasheet-only passive checked in step 3")
    add(stage_id="if2_load", boards=BOTH, refdes="R53,R54,JP9,JP10", part="0402WGF499JTCE 49.9 ohm", role="IF2 open-collector loads to 5VF",
        data_basis="unpublished", note="DC loads of the mixer outputs; test-pad jumpers JP9 and JP10 bridged; ADL5802 voltage conversion gain 5.67 dB into 200 ohm differential (adi-adl5802-datasheet p4 fn 4, p4 Table 1 at 5500 MHz)")
    add(stage_id="if2_filter", boards=BOTH, refdes="R57,R58,L13,L12,C13,C9,C16", part="CMI201209U2R2KT 2.2 uH / 2.2 nF / 10 nF", role="IF2 filter into the amplifier",
        freq_note="IF band", data_basis="unpublished", note="passive RLC network, corner and loss computed in step 3 from the values; inductor data: dk-cmi201209u2r2kt")
    if2_gain = amp_gain(["R26", "R28"], ["R29", "R30"])
    if1_gain = amp_gain(["R31", "R38"], ["R39", "R40"])
    add(stage_id="if2_amp", boards="2rx", refdes="U45", part=nl.comps["U45"]["mpn"], role="IF2 differential amplifier (amps A and B, RX1)",
        **amp_common, **if2_gain)
    add(stage_id="if2_amp", boards="1rx", refdes="U45", part="LT6231CS8#TRPBF", role="IF2 differential amplifier (amps A and B of the dual, RX1)",
        **{**amp_common, **if2_gain, "note": amp_common["note"] + "; the LT6231 is the dual of the same family on the same datasheet (adi-lt6232-datasheet covers LT6230/6231/6232)"})
    add(stage_id="if2_link", boards=BOTH, refdes="R41,R42,JP5,JP6", part="0402WGF0000TCE 0 ohm", role="0 ohm links to /ADC2",
        data_basis="unpublished", freq_note="IF band", note="DC and IF only")
    add(stage_id="adc_rc_a", boards="2rx", refdes="R97,R99", part="0402WGF499JTCE 49.9 ohm", role="ADC channel A series resistors",
        data_basis="unpublished", freq_note="IF band", note="series 49.9 ohm into the LTC2292 input sample and hold: 15 ohm, 1 pF parasitic and 4 pF switched (adi-ltc2293-2292-2291-datasheet p16); the RC corner is ana-04's")
    add(stage_id="adc_rc", boards="1rx", refdes="R97,R99", part="0402WGF499JTCE 49.9 ohm", role="ADC series resistors",
        data_basis="unpublished", freq_note="IF band", note="series 49.9 ohm into the 7 pF input capacitance (adi-ad9237-datasheet p3 Table 1)")
    # The board carries the LTC2292 again (par-20, netlist U8) but this table still holds the AD9238 figures of
    # rf-01: the ADC is ana-04's and enters only the IF noise referral, and analysis/30_requirements/capability.py
    # applies its LTC2292 correction from this baseline (a different SNR convention would double count it).
    # The mismatch is stated here and in the part cell until ana-04 replaces the figure.
    ad38 = dict(
        part=f"{nl.comps['U8']['mpn']} (figures of the AD9238BSTZ-65, the fallback ADC)", fs_vpp=2.0, snr_dbc=70.3,
        adc_src=("adi-ad9238-datasheet p4 Table 1: input span 2.0 V p-p (VREF 1.0 V, SENSE to AGND, p19 Table 7, par-16 straps); "
                 "p5 Table 2: SNR 70.3 dBc typ, fIN 2.4 MHz, 25 C, -0.5 dBFS, 65 MSPS grade (the board clocks 40 MSPS); NOT the board's ADC: "
                 "U8 is the LTC2292 (par-20), whose SNR 71.4 dB typ at 5 MHz (adi-ltc2293-2292-2291-datasheet p3) ana-04 puts here"),
        freq_note="IF band, ADC clock 40 MHz (Y2); not 5.8 GHz", data_basis="datasheet",
        note="full scale 2 V p-p differential = +-1 V; absolute maximum at the VIN pins is -0.3 V to AVDD + 0.3 V (adi-ad9238-datasheet p7 Table 5), a voltage limit not a power; "
             "SNR is relative to the input signal (p15); the figures are the fallback AD9238's, the board's LTC2292 is ana-04's (a finding for ana-04)")
    add(stage_id="adc_a", boards="2rx", refdes="U8", role="ADC channel A (IF2, RX1, P1)", **ad38)
    add(stage_id="adc_b", boards="2rx", refdes="U8", role="ADC channel B (IF1, RX2, P2)", **ad38)
    add(stage_id="adc", boards="1rx", refdes="U8", part="AD9237BCPZ-40", role="ADC (IF2, RX1, P1)",
        fs_vpp=2.0, snr_dbc=66.5,
        adc_src=("adi-ad9237-datasheet p3 Table 1: input span 2 V p-p (VREF 1.0 V, MODE2 0 V); p4 Table 2: SNR 66.5 dBc, fIN 2.4 MHz, "
                 "-40 grade column, 25 C (the board clocks 40 MSPS)"),
        freq_note="IF band, ADC clock 40 MHz; not 5.8 GHz", data_basis="datasheet",
        note="full scale 2 V p-p differential; absolute maximum at VIN+ VIN- is -0.3 V to AVDD + 0.3 V (adi-ad9237-datasheet p7 Table 5), a voltage limit not a power; the SNR column assignment (-20, -40, -65) is read from the table header order")
    # chain 2 IF
    add(stage_id="if1_load", boards="2rx", refdes="R51,R52,JP11,JP12", part="0402WGF499JTCE 49.9 ohm", role="IF1 open-collector loads to 5VF",
        data_basis="unpublished", note="as if2_load (RX2, P2)")
    add(stage_id="if1_filter", boards="2rx", refdes="R55,R56,L14,L15,C36,C37,C38", part="CMI201209U2R2KT 2.2 uH / 2.2 nF / 10 nF", role="IF1 filter into the amplifier",
        freq_note="IF band", data_basis="unpublished", note="as if2_filter (RX2, P2)")
    add(stage_id="if1_amp", boards="2rx", refdes="U45", part=nl.comps["U45"]["mpn"], role="IF1 differential amplifier (amps C and D, RX2)",
        **amp_common, **if1_gain)
    add(stage_id="if1_link", boards="2rx", refdes="R63,R64,JP7,JP8", part="0402WGF0000TCE 0 ohm", role="0 ohm links to /ADC1",
        data_basis="unpublished", freq_note="IF band", note="DC and IF only")
    add(stage_id="adc_rc_b", boards="2rx", refdes="R98,R100", part="0402WGF499JTCE 49.9 ohm", role="ADC channel B series resistors",
        data_basis="unpublished", freq_note="IF band", note="as adc_rc_a")
    annotate(rows, vendor=dict(pa=qpa_s21, gain=trf_s21, balun=-bal_il))
    return rows


# ---- minimum, maximum, temperature and vendor value (ana-03 step 1) ----------------------------------------------
PASSIVE_LOSS_SRC = ("passives.csv id {id}: the conservative stand-in model (ESL and ESR of the Murata 0402 C0G file with the largest loss) "
                    "gives {loss:.3f} dB at 5.8 GHz, the lowest gain; the lossless block is the highest gain (physical bound, not a datasheet "
                    "figure); the typical value stays the 0.1 dB assumption until the passives are measured")
NO_RATING = "no rating read: the datasheet or the part's rated operating range is not on file for this stage (a finding of this analysis)"
# stage id -> (rated min C, rated max C, source). `junction` marks a rating of the junction, compared with the board temperature.
RATED = {
    "vco": (-40, 85, "adi-hmc431lp4-datasheet p3 Operating Temperature -40 to +85 C"),
    "pad_tx": (-40, 85, "minicircuits-yat-3a-datasheet p2 Maximum Ratings: operating case temperature -40 to 85 C"),
    "pa": (-40, 105, "qorvo-qpa9501-datasheet p2 Recommended Operating Conditions: TAMB -40 to +105 C"),
    "pad_lo": (-55, 125, "pat1220-attenuator-datasheet p1 operating temperature -55 to +125 C"),
    "balun_lo": (-40, 85, "johanson-5400bl15b0050001e-datasheet p1 Operating Temperature -40 to +85 C"),
    "mixer": (-40, 85, "adi-adl5802-datasheet p5 Table 2 Operating Temperature Range -40 to +85 C"),
    "mixer_lo": (-40, 85, "adi-adl5802-datasheet p5 Table 2 Operating Temperature Range -40 to +85 C"),
    "pll": (-40, 125, "adi-adf4158-datasheet p5 operating temperature for C version -40 to +125 C"),
    "lna": (-40, 85, "skyworks-sky65404-datasheet p2 Operating temperature TA -40 to +85 C"),
    "gain": (-40, 125, "ti-trf37a73-datasheet p4 6.3 Recommended Operating Conditions: operating junction temperature -40 to 125 C (a junction rating)"),
    "amp": (-40, 85, "adi-lt6232-datasheet p2 Operating Temperature Range -40 to 85 C"),
}
VALUES_AT = {
    "vco": "25 C only (p1 Electrical Specifications)",
    "pad_tx": "25 C (p2 header: specifications at 25 C)",
    "pa": "25 C only (p2: specifications are not guaranteed over all recommended operating conditions)",
    "pad_lo": "typical and tolerance as published; temperature not stated",
    "balun_lo": "min and max over the operating temperature range (p1 note 1), typical at 25 C",
    "mixer": "typical at 25 C (p4 Table 1, TA = 25 C); min and max from the temperature curves of p18 and p19 (-40, 25, 85 C), VSET 2 to 5 V (read from the graphs)",
    "lna": "25 C (p3 Table 4)",
    "gain": "typical at 25 C (p5); min and max from the temperature curves, -40 to 85 C, VCC 3.3 V (p6 Fig. 2 and Fig. 4, read from the graph)",
    "amp": "resistor tolerance only (computed); the op amp at 25 C",
}


def _floor1(x):
    """x rounded down to 0.1 (a bound read from a graph is quoted outward)."""
    return math.floor(round(x * 10, 6)) / 10


def _ceil1(x):
    return math.ceil(round(x * 10, 6)) / 10


def _kind(stage_id):
    """Group of a stage id for the rating and temperature tables."""
    for suffix in ("lna", "gain", "amp"):
        if stage_id.endswith("_" + suffix):
            return suffix
    for pre, kind in (("balun_lo", "balun_lo"), ("mixer_lo", "mixer_lo")):
        if stage_id == pre:
            return kind
    if stage_id.endswith("_balun"):
        return "balun_lo"
    return stage_id


def _local_temperatures():
    out = {}
    for r in csv.DictReader(LOCAL_T_CSV.open()):
        out[r["refdes"]] = r
    return out


def annotate(rows, vendor):
    """Add the minimum and maximum beside the typical value, the vendor-file gain, the ambient of the requirements,
    the rated range and the local temperature of the part to every row (the columns documented at the top)."""
    pas = {r["id"]: r for r in csv.DictReader(PASSIVES_CSV.open())}
    P = tgt.params(tgt.load("default"))
    amb_lo, amb_hi = P["ambient_min_c"]["value"], P["ambient_max_c"]["value"]
    local = _local_temperatures()
    r2 = lambda x: round(x, 2)  # noqa: E731
    dc_loss = {"10": -float(pas["dc10"]["s21_db"]), "18": -float(pas["dc18"]["s21_db"])}
    cj = json.loads(COUPLER_JSON.read_text())
    bands = [c["coupling_band_5p6_5p9_db"] for c in cj["cases"].values()]
    cpl = dict(line=cj["line_loss"]["db"], lo=min(b[0] for b in bands) + cj["line_loss"]["db"],
               hi=max(b[1] for b in bands) + cj["line_loss"]["db"],
               through=cj["cases"][cj["headline_case"]]["spots"]["5.80"]["through_loss_db"])

    def bounds(row):
        """dict of the bound columns for one row, or {} where the row carries no number."""
        sid, part = row["stage_id"], row["part"]
        out = {}
        if sid == "vco":
            out.update(out_level_min_dbm=-1, minmax_src=("adi-hmc431lp4-datasheet p1 Electrical Specifications: Power Output min -1 dBm (typ +2 dBm); "
                                                         "unpublished: no maximum, the typical value is the highest on record"))
        elif sid == "pad_tx":
            out.update(gain_min_db=-3.5, gain_max_db=-2.5, nf_min_db=2.5, nf_max_db=3.5,
                       minmax_src="minicircuits-yat-3a-datasheet p2 Electrical Specifications, 5-15 GHz: attenuation min 2.5, typ 2.98, max 3.5 dB (25 C)")
        elif sid == "pa":
            out.update(gain_min_db=29.5, gain_max_db=36, op1db_min_dbm=29.5,
                       minmax_src=("qorvo-qpa9501-datasheet p2 Electrical Specifications, 5800 MHz: Small Signal Gain min 29.5, typ 32, max 36 dB; "
                                   "P1dB min +29.5, typ +33 dBm; unpublished: no maximum P1dB, no minimum or maximum noise figure (typical 7 dB only)"))
        elif sid == "coupler":
            ideal = 10 * math.log10(1 - 10 ** -1.5)
            out.update(gain_max_db=r2(ideal), nf_min_db=r2(-ideal),
                       minmax_src=(f"computed: the lossless 15 dB coupler passes {ideal:.2f} dB (10 log10(1 - 10^-1.5)), the highest gain; lowest gain "
                                   f"unpublished: the assumed 0.5 dB covers the 3.3 mm of line, the connector and the coupler; the openEMS through loss "
                                   f"({cpl['through']:.2f} dB with its line) is inside it, so it gives no lower bound"))
        elif sid == "coupler_cpl":
            out.update(gain_min_db=-r2(cpl["hi"]), gain_max_db=-r2(cpl["lo"]), nf_min_db=r2(cpl["lo"]), nf_max_db=r2(cpl["hi"]),
                       minmax_src=(f"computed: coupling of the openEMS cases over 5.6 to 5.9 GHz ({cpl['lo'] - cpl['line']:.2f} to {cpl['hi'] - cpl['line']:.2f} dB: "
                                   "mesh 0.18, 0.12, 0.09 mm and the mask over the coupler 15 and 30 um) plus the line loss "
                                   f"({cpl['line']:.2f} dB); coupler.json"))
        elif sid == "pad_lo":
            out.update(gain_min_db=-6.3, gain_max_db=-5.7, nf_min_db=5.7, nf_max_db=6.3,
                       minmax_src="pat1220-attenuator-datasheet p1: attenuation tolerance +-0.3 dB (PAT1220 column)")
        elif sid in ("balun_lo", "p1_balun", "p2_balun") and part.startswith("5400BL"):
            out.update(gain_min_db=-1.0, gain_max_db=0.0, nf_min_db=0.0, nf_max_db=1.0,
                       minmax_src=("johanson-5400bl15b0050001e-datasheet p1: insertion loss 1.0 dB max over the operating temperature range (note 1); "
                                   "the lossless balun is the highest gain (physical bound; the datasheet gives no minimum loss)"))
        elif sid in ("balun_lo", "p1_balun") and part == "HHM1907B1":
            out.update(gain_min_db=-0.8, gain_max_db=0.0, nf_min_db=0.0, nf_max_db=0.8,
                       minmax_src="tdk-hhm1907b1-datasheet p3: insertion loss 0.8 dB max; the lossless balun is the highest gain (physical bound)")
        elif sid.startswith("dcblock") or re.fullmatch(r"p[12]_dc[123]", sid):
            k = "18" if "18 pF" in part else "10"
            out.update(gain_min_db=-r2(dc_loss[k]), gain_max_db=0.0, nf_min_db=0.0, nf_max_db=r2(dc_loss[k]),
                       minmax_src=PASSIVE_LOSS_SRC.format(id="dc" + k, loss=dc_loss[k]))
        elif sid == "mixer":
            # ana-03 step 4 (finding R8): the sheet's curves over the radar band, the requirements' temperature range (the hot end
            # clamped at the rated 85 C) and VSET 2 to 5 V (R49 sets VSET, the sheet gives no voltage for it); rxdata.py holds the readings
            b = RX.adl_bounds(amb_lo, RATED["mixer"][1])
            p_pub = RX.adl_bounds(amb_lo, RATED["mixer"][1], RX.P60_VSET)
            g_lo, g_hi = _floor1(b["gain_incl_min_db"]), _ceil1(b["gain_incl_max_db"])
            out.update(gain_min_db=g_lo, gain_max_db=g_hi, nf_min_db=_floor1(b["nf_min_db"]), nf_max_db=_ceil1(b["nf_max_db"]),
                       op1db_min_dbm=r2(_floor1(p_pub["ip1db_min_dbm"]) + g_lo - 1), op1db_max_dbm=r2(_ceil1(b["ip1db_max_dbm"]) + g_hi - 1),
                       minmax_src=("adi-adl5802-datasheet p18 Fig. 54 and 55 (gain through the test circuit against RF frequency and temperature, "
                                   "VSET 4.8 V, and against VSET, read from the graphs, +-0.2 dB), p18 Fig. 57 (noise figure against VSET, 25 C) and p19 Fig. 61 "
                                   f"(against temperature, VSET 2 V), over 5.6 to 5.9 GHz, {amb_lo:g} to {RATED['mixer'][1]:g} C and VSET {RX.ADL_VSET_SPAN_V[0]:g} to "
                                   f"{RX.ADL_VSET_SPAN_V[1]:g} V, the span the sheet plots (the board's VSET is set by R49 to 5VF; the sheet gives no VSET for it); "
                                   "the input 1 dB point is published at VSET 5 V only (p19 Fig. 60): the op1db bounds use it (input 1 dB point + gain - 1), and below 5 V it "
                                   "falls (p24: the V-to-I bias sets IP3 and P1dB; derived by following IIP3, p18 Fig. 57, "
                                   f"{RX.adl_bounds(amb_lo, RATED['mixer'][1])['ip1db_min_dbm']:.1f} dBm at VSET 2 V, in rx_path.py); "
                                   "the Table 1 NF of 14 dB at VSET 4.8 V disagrees with Fig. 57 (about 18.6 dB at 4.8 V; 13.5 dB at 2 V), finding R12"))
        elif re.fullmatch(r"p[12]_lna", sid):
            out.update(gain_min_db=11, gain_max_db=16, nf_min_db=0.8, nf_max_db=1.5, op1db_min_dbm=5, op1db_max_dbm=13,
                       minmax_src=("skyworks-sky65404-datasheet p3 Table 4, 4900-5900 MHz: gain min 11, max 16 dB; noise figure min 0.8, max 1.5 dB; "
                                   "input P1dB min -5, max -2 dBm, so output P1dB = -5 + 11 - 1 = +5 dBm and -2 + 16 - 1 = +13 dBm (derived)"))
        elif re.fullmatch(r"p[12]_gain", sid):
            out.update(gain_min_db=10.1, gain_max_db=11.2, op1db_min_dbm=9.0, op1db_max_dbm=10.0,
                       nf_min_db=_floor1(RX.TRF_NF_T_DB[-40]), nf_max_db=_ceil1(RX.TRF_NF_T_DB[85]),
                       minmax_src=("ti-trf37a73-datasheet p6 Fig. 2 (gain vs temperature, VCC 3.3 V, read from the graph at 5.8 GHz, +-0.2 dB): about 11.2 dB at -40 C, "
                                   "10.8 dB at 25 C, 10.1 dB at 85 C; Fig. 1: the 3.0 to 3.45 V curves lie within 0.2 dB at 5.8 GHz (3.0 V: -0.13 dB); "
                                   "p6 Fig. 4 (OP1dB vs temperature, +-0.3 dB): about 10.0 dBm at -40 C, 9.0 dBm at 85 C; "
                                   "p7 Fig. 8 (NF vs temperature, VCC 3.3 V, +-0.1 dB): about 5.15 dB at -40 C, 5.7 dB at 25 C, 6.25 dB at 85 C; the curves stop at 85 C "
                                   "(rx_path.py adds the supply: the pin sits at 2.93 to 3.06 V, below the sheet's 3.0 V at the low end, finding R13)"))
        elif sid in ("if2_amp", "if1_amp"):
            pass                          # filled from the computed corners by add()
        return out

    for row in rows:
        sid = row["stage_id"]
        for k, v in bounds(row).items():
            if row[k] == "" or k == "minmax_src":
                row[k] = v
        # a typical gain, noise figure or output level with no bound filled explains why
        has_typ = any(row[c] != "" for c in ("gain_db", "nf_db", "op1db_dbm", "out_level_dbm"))
        if has_typ and row["minmax_src"] == "":
            row["minmax_src"] = "unpublished: the source gives a typical value only"
        # vendor-file gain in the terms of gain_db
        if row["sparam_file"]:
            kind = "pa" if sid == "pa" else ("gain" if sid.endswith("_gain") else "balun")
            vg = vendor[kind]
            row["vendor_gain_db"] = r2(vg)
            row["vendor_minus_typ_db"] = r2(vg - float(row["gain_db"]))
        # temperature
        kind = _kind(sid)
        row["t_amb_min_c"], row["t_amb_max_c"] = amb_lo, amb_hi
        row["values_at"] = VALUES_AT.get(kind, "")
        tdk = row["part"] == "HHM1907B1"
        rated = RATED.get(kind) if not tdk else None
        if rated:
            row["t_rated_min_c"], row["t_rated_max_c"], row["t_rated_src"] = rated
        else:
            row["t_rated_src"] = NO_RATING
        refs = [x for x in row["refdes"].split(",") if x in local]
        if refs:
            lo = min(float(local[x]["t_local_min_c"]) for x in refs)
            hi = max(float(local[x]["t_local_max_c"]) for x in refs)
            typ = max(float(local[x]["t_local_typ_max_c"]) for x in refs)
            row["t_local_min_c"], row["t_local_max_c"], row["t_local_typ_max_c"] = lo, hi, typ
            if rated:
                row["t_corner_max_c"] = min(hi, rated[1])
                row["t_status"] = "above rating" if hi > rated[1] else "within rating"
            else:
                row["t_corner_max_c"] = ""
                row["t_status"] = "unrated"
        else:
            row["t_status"] = "unrated" if not rated else "no local temperature"
    return rows


def csv_text(rows) -> str:
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def show(rows) -> None:
    """The stage table as an aligned table: typical, minimum and maximum of the gain and the noise figure."""
    head = ["stage", "refdes", "gain", "min", "max", "NF", "min", "max", "basis"]
    body = [[r["stage_id"], r["refdes"][:12], r["gain_db"], r["gain_min_db"], r["gain_max_db"], r["nf_db"], r["nf_min_db"], r["nf_max_db"], r["data_basis"]]
            for r in rows if any(r[k] != "" for k in ("gain_db", "nf_db"))]
    w = [max(len(str(x)) for x in col) for col in zip(head, *body)]
    for line in [head, ["-" * n for n in w], *body]:
        print("  ".join(str(c).ljust(n) for c, n in zip(line, w)).rstrip())


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="build in memory and compare with stages.csv; writes nothing; exit 1 when they differ")
    ap.add_argument("--show", action="store_true", help="print the table (gain and noise figure with minimum and maximum), write nothing")
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                    help="not available: the stage table is read from the netlist, the datasheets and the other models; change those, or "
                         "use the model that owns the input (splitter.py, coupler.py, rx_path.py: --set)")
    a = ap.parse_args(argv)
    if a.set:
        ap.error("build_stages.py takes no --set: its inputs belong to the models it reads (see --help)")
    rows = build()
    text = csv_text(rows)
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"build_stages: stale: {OUT.relative_to(ROOT)} differs from what the netlist, the datasheets and the models give now; "
                  "run without --check (this check wrote nothing)")
            return 1
        print(f"build_stages: check ok; {OUT.name} up to date ({len(rows)} rows, nothing written)")
        return 0
    if a.show:
        show(rows)
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
