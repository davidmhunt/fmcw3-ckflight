"""ana-05 step 3: what the supply noise of step 2 does to the radar: the FM sidebands of the VCO from its supply and from the tune line
(and the spur they make in the IF band through the TX leakage), the ripple at the ADC supply in dBFS, the ripple on the mixer
pull-up rail and on the IF amplifier supply through the IF gain of ana-04 in dBFS, and the noise on the clock supply (handed to ana-06).

    ./run --native python3 analysis/35_supply_noise/effects.py [--check] [--show] [--verbose] [--set NAME=VALUE]

Inputs.  Each effect reads the tones of one tap of `sim/paths.json` (step 2: V peak at the pin, in the three cases typical /
worst over tolerance, supply and ambient / worst with the local temperature), nothing else of step 2. Refdes, values and nets
come from the netlist (U7 gain from R5 and R6; the pull-ups R51 to R54 and the IF chain through analysis/34_if_adc/if_model.py).

VCO supply (U10) and tune line (U7).  A ripple v (V peak) at frequency fm pushes the oscillator by dF = K v (K = the pushing figure in
Hz/V; for the tune line K = Kv the tuning gain times the tune-line voltage the op-amp passes). The phase deviation is beta = K v / fm and the
sideband of the carrier is J1(beta) / J0(beta), 20 log10(beta / 2) for small beta (the formula of limits.yaml vco_supply_ripple_max_uv).
The leakage of the transmitter into the receiver reaches the mixer with a delay tau against the LO, so the mixer sees the phase difference
beta [sin(wt) - sin(w (t - tau))] = 2 beta sin(pi fm tau) cos(...): a phase modulation of the beat of the leakage with amplitude
2 beta sin(pi fm tau), whose two sidebands at (beat) +- fm are each 20 log10(beta |sin(pi fm tau)|) below the leakage beat. The spur in the IF band
is that sideband on the leakage level at the antenna port (ana-03 handover: TX power less the isolation, the target set's 40 dB placeholder);
in dBFS it is that level less the full scale of the ADC referred to the antenna port at the frequency (ana-04's
`P_fs(f) = V_peak^2 / (2 R200 G g(f)^2)`). tau is the user's antenna and cable geometry (0.33 to 10 ns assumed, ana-03).

Tune line.  The TLV172 (U7, non-inverting, gain 1 + R6 / R5) takes the 10 V rail as its positive supply: the ripple is an input-referred
offset of v 10^(-PSRR(fm)/20), multiplied by the gain, with the PSRR curve of the sheet (Fig. 6 p11). The charge-pump loop around the
tune line is not credited (the open-loop bound; the loop attenuates what is inside its bandwidth, above it nothing).
Every tone is one frequency: the current a converter draws at that frequency, the 12 V node's impedance at it (every capacitor the netlist
puts on /power/12V), U21's rejection at it, U7's rejection at it, the sideband at it; the worst is the largest over the frequencies of the
converters' range (0.95, 1.1, 1.25 MHz) and the three converters. The worst case lowers U7's rejection by the reading error of the graph
(4 dB) and an assumed gain-bandwidth spread (3 dB: the sheet gives GBP 10 MHz typical, no minimum): the sheet's DC typ-to-min gap (120 and
100 dB) is not carried to 1 MHz, where the rejection is set by the gain-bandwidth product. `local_capacitor_bound` repeats the effect with
the 12 V ripple of the converters' local capacitors alone (sources.py `v1_local_v`), the figure that holds if the layout isolates them from the
other 12 V capacitors (an upper bound, reported beside the model value; the track inductance between them is not modelled). `uncertainty`
stacks the reading errors (see `uncertainty()`).

ADC supply (U8, LTC2292).  The sheet gives no supply rejection figure: 0 dB is credited, so the ripple reaches the conversion as an
input-referred error of the same size (an upper bound). dBFS = 20 log10(v / V_peak of full scale).

Mixer pull-up rail (R51 to R54 on /mixer/5VF).  A ripple v on the rail acts through the pull-up as a current v / R_pull into the IF node, which the
IF model of ana-04 (if_model.system, the same circuit that gives the gain g(f) from V200 to the ADC pins) turns into a voltage at the pins.
The ripple is on both pull-ups of a channel, so it is common mode; it becomes differential through the pull-up mismatch (two parts at
opposite ends of their tolerance: 2 x tolerance of the MPN). The headline credits that; the table also gives the level with no credit
(the whole ripple differential) as the bound.

IF amplifier supply (U45, LT6232 on /3V3A).  The positive-supply rejection curve of the sheet (p13) applied to the difference of the two
amplifiers of a channel (the worst curve is lowered by the reading error of the graph, 5 dB, and the spread of the gain-bandwidth product,
20 log10(215 / 150) = 3.1 dB, p7; the sheet's DC match gap, 115 dB typical against 84 minimum, is not carried to 1 MHz). The match of the two
channels at frequency is not on the sheet: the typical case takes it as the single-amplifier curve, the worst cases add the one-sided corner of
opposite-sign errors, 20 log10(2) = 6.0 dB (`LT_MATCH_DB`). The offset is multiplied by the noise gain 1 + R30 / R28 (an upper
bound: the source impedance of the mixer adds to R28), and the differential output reaches the ADC pins unchanged.

Clock supply (Y2, U6 on the FB1 side of /3V3D).  Handed to ana-06: the tones at the pin and the one published sensitivity (the TCXO's
frequency / voltage coefficient, a static +-0.1 ppm for Vcc +-5 %), the reference phase deviation it gives. The dynamic (fm in the kHz to MHz
range) sensitivity of the TCXO and of the PL133-37 buffer is not on a sheet: a bench item (finding raised in step 9).

After the ADC the output is decimated to the output rate (limits.yaml output_rate_hz); a tone at fm lands at |fm - k fs_out| and counts in
the IF band when that is between the IF minimum and maximum of the target set. No credit is taken for the decimation filter (an upper bound).

Limits.  The comparison limits (limits.yaml spur_limit_dbm, vco_supply_ripple_max_uv, adc_headroom_db) are open: they wait for the user's
chirp, antennas and spur criterion. The table gives the level of every effect and, as a reference, the input-referred noise floor of the
IF band (ana-04) so the reader sees the size; it chooses no limit.

Validity.  Small-signal; single tones at the frequencies of step 1; the pushing figure is a typical value at Vtune = 5 V (no minimum or
maximum is on the sheet, the worst case multiplies it by PUSH_WORST, assumed); the tuning-gain curve is read from a graph (+-10 %);
the leakage delay and the isolation are placeholders of the user's antenna design; the PLL loop and the decimation filter are not credited.

Which row is the worst.  The checks compare a level at the ANTENNA PORT with a floor at the antenna port, so within a case the worst tone is the one with the
largest level in dBm, not in dBFS (the two orders differ: the IF gain that refers a level at the ADC to the antenna port changes with frequency). A ripple that
enters after the mixer (ADC supply, mixer pull-ups, IF amplifier supply) is a fixed voltage at the ADC, so referred to the antenna port it is largest at the LOW
end of the receive and IF gains: the worst cases are evaluated at both ends of the gain and the larger level is the worst (`gain_corner` of each row). The worst
case is then never below the typical in dBm, which `check` enforces. For the same effects the full scale is referred to the antenna port with the IF gain at
the FOLDED output frequency (a target's beat at that frequency is what the same ADC level would be equivalent to), not at the tone's own frequency; the
tone's own frequency would refer a 6 MHz ripple through the IF filter's roll-off and overstate it by tens of decibels.

Sources of each constant are beside it below (sheet and page).
"""
from __future__ import annotations

import functools
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402

whatif.early(__doc__)
for p in (ROOT / "analysis" / "34_if_adc", ROOT / "analysis" / "31_power", HERE):
    sys.path.insert(0, str(p))
import adc_numbers as AN  # noqa: E402
import if_model as M  # noqa: E402
import targets as T  # noqa: E402
import limits as LIM  # noqa: E402

DATA = whatif.data_dir(HERE)
PATHS = DATA / "sim" / "paths.json"
OUT = DATA / "sim" / "effects.json"
OVERLOAD = ROOT / "analysis" / "33_rf_chain" / "overload.json"      # the leakage geometry only (delays): rf_inputs.handover()
RX_CSV = ROOT / "analysis" / "33_rf_chain" / "rx_path.csv"           # superseded as a level source (ana-05 audit): rf_inputs.row()
NOISE = ROOT / "analysis" / "34_if_adc" / "sim" / "noise.json"

CASES = ("typ", "ambient", "local_worst")
CASE_TEXT = {"typ": "typical", "ambient": "worst over tolerance, supply and ambient", "local_worst": "worst with the local temperature"}
# case -> (receive gain case of rx_path.csv, IF gain curve, leak case of the ana-03 handover, PSRR state)
CASE_KEYS = {"typ": ("typ", "typ", "typ", "typ"), "ambient": ("tol_high", "hi", "high", "worst"),
             "local_worst": ("temp_high", "hi_wt", "high", "worst")}
# The same with the receive and IF gains at their LOW ends. A ripple that enters after the mixer (the ADC supply, the pull-up rail, the IF amplifier
# supply) is a fixed voltage at the ADC; referred to the antenna port it is largest when the gain in front of it is lowest, so for those effects the
# worst direction of the check (a level at the antenna port against a floor at the antenna port) is the low gain, not the high one.
CASE_KEYS_LOW = {"typ": CASE_KEYS["typ"], "ambient": ("tol_low", "lo", "high", "worst"), "local_worst": ("temp_low", "lo_wt", "high", "worst")}

# ---- constants, each with its source ---------------------------------------------------------------------------------------
HMC = "adi-hmc431lp4-datasheet"
PUSH_HZ_PER_V = 12e6        # HMC431 p1 (Electrical Specifications): pushing at Vtune = +5 V, 12 MHz/V typical, no min or max on the sheet
PUSH_WORST = 2.0            # ASSUMED (no sheet figure): the worst case allows twice the typical pushing; a finding (bench) settles it
# HMC431 p2 (printed 11-85), "Sensitivity vs. Tuning Voltage, Vcc = +3 V", read on a 110 dpi render (+-10 %): (Vtune V, MHz/V), 25 C curve
KV_READ = [(0.0, 455.0), (1.0, 215.0), (2.0, 140.0), (3.0, 120.0), (4.0, 108.0), (5.0, 98.0), (6.0, 90.0), (7.0, 80.0), (8.0, 73.0),
           (9.0, 68.0), (10.0, 63.0)]
KV_READ_ERR = 0.10
# HMC431 p2 "Frequency vs. Tuning Voltage, T = 25 C": the 5.6 to 5.9 GHz band is Vtune of about 2.2 to 5.2 V (read, +-0.5 V)
VTUNE_BAND = (2.2, 5.2)
VTUNE_CENTRE = 4.0
TLV = "ti-tlv172-datasheet"
# TLV172 p11 Fig. 6, +PSRR referred to input, read on a 110 dpi render (+-4 dB): (Hz, dB); above 1 MHz the slope -20 dB/dec holds
TLV_PSRR = [(1.0, 120.0), (10.0, 118.0), (100.0, 100.0), (1e3, 80.0), (1e4, 60.0), (1e5, 40.0), (1e6, 18.0)]
TLV_PSRR_READ_ERR_DB = 4.0   # the reading error of Fig. 6 above
# The worst case of an amplifier's supply rejection AT A TONE FREQUENCY. The sheets' typ-to-min gap is a DC figure (TLV172 p6: PSRR 120 dB typ,
# 100 dB min; LT6232 p4: PSRR match 115 typ, 84 / 79 min); at 1 MHz the rejection of an amplifier is set by its open-loop gain, which falls
# with frequency in proportion to its gain-bandwidth product, so the DC gap does not carry there. The worst curve is the read curve lowered by
# the reading error of the graph and by the spread of the gain-bandwidth product (20 log10(GBW typ / GBW min)):
# TLV172: GBP 10 MHz typical (p9), no minimum on the sheet: ASSUMED spread of 3 dB (the LT6232's is 3.1 dB, below); a bench item
TLV_GBW_SPREAD_DB = 3.0
LT = "adi-lt6232-datasheet"
# LT6232 p13 "Power Supply Rejection Ratio vs Frequency", positive supply, VS = 5 V, 0 V, read on a 100 dpi render (+-5 dB): (Hz, dB)
LT_PSRR = [(1e3, 110.0), (3e3, 108.0), (1e4, 98.0), (1e5, 78.0), (1e6, 58.0), (1e7, 32.0), (1e8, 8.0)]
LT_PSRR_READ_ERR_DB = 5.0
LT_GBW_TYP_MHZ, LT_GBW_MIN_MHZ = 215.0, 150.0      # p7 electrical characteristics: GBW at 1 MHz 150 min, 215 typ (the 5 V, 0 V table on p4 gives typ 200 only)
LT_GBW_SPREAD_DB = 20 * math.log10(LT_GBW_TYP_MHZ / LT_GBW_MIN_MHZ)
# The curve is the rejection of ONE amplifier; the output sees the difference of the two amplifiers of a channel. Two amplifiers whose rejections at the tone
# frequency are equal in size and of opposite sign add to twice the single-amplifier error, +6 dB: a known one-sided term (the match of the two channels
# at frequency is not on the sheet), a corner of the worst cases and not of the typical one.
LT_MATCH_DB = 20 * math.log10(2.0)
TUNE_KV_READ_ERR_DB = 20 * math.log10(1 + KV_READ_ERR)     # the tuning-gain curve's +-10 % as a level in dB
U21_READ_ERR_DB = 3.0           # the TPS7A4901 rejection curve (Fig. 18 p9), read +-3 dB: paths.py TPS7A49 unc_db, the worst curve applies it
EPSON_FV_PPM = 0.1              # epson tg2520smn p2: frequency / voltage coefficient +-0.1 ppm for Vcc +-5 % (static)
EPSON_VCC_BAND = 0.05
XO_VCC_V = 3.3                  # the 3V3D rail (U25 = LD39200PU33R, a fixed 3.3 V part; the test compares the MPN)
XO_HZ = 40e6                    # the TCXO frequency (Y2, "40 MHz TCXO" in the netlist value / mpn; ADC clock, docs/firmware-asbuilt.md section 3)


# ---- small functions ------------------------------------------------------------------------------------------------------
def j0(x: float) -> float:
    return sum((-1) ** k * (x / 2) ** (2 * k) / math.factorial(k) ** 2 for k in range(25))


def j1(x: float) -> float:
    return sum((-1) ** k * (x / 2) ** (2 * k + 1) / (math.factorial(k) * math.factorial(k + 1)) for k in range(25))


def sideband_dbc(beta: float) -> float:
    """First sideband of a sinusoidally phase-modulated carrier, dB relative to the carrier: 20 log10(J1(beta) / J0(beta))."""
    return 20 * math.log10(abs(j1(beta) / j0(beta)))


def beat_sideband_db(beta: float, fm_hz: float, tau_s: float) -> float:
    """Each sideband of the leakage beat, dB below the beat, when the transmitter's own FM (index beta at fm) reaches the mixer
    through a delay tau: the beat is phase modulated by 2 beta sin(pi fm tau); its first sideband is J1 of that over J0."""
    return sideband_dbc(2 * beta * abs(math.sin(math.pi * fm_hz * tau_s)))


def interp_log(table, f_hz, tail_db_per_dec=None, floor=0.0):
    xs, ys = zip(*table)
    if f_hz > xs[-1] and tail_db_per_dec is not None:
        return max(floor, ys[-1] - tail_db_per_dec * math.log10(f_hz / xs[-1]))
    return float(np.interp(math.log10(f_hz), np.log10(xs), ys))


def tlv_psrr_db(f_hz, state):
    v = interp_log(TLV_PSRR, f_hz, tail_db_per_dec=20.0)
    return v if state == "typ" else v - (TLV_PSRR_READ_ERR_DB + TLV_GBW_SPREAD_DB)


def lt_psrr_match_db(f_hz, state):
    v = interp_log(LT_PSRR, f_hz)
    return v if state == "typ" else v - (LT_PSRR_READ_ERR_DB + LT_GBW_SPREAD_DB + LT_MATCH_DB)


def uncertainty(tune, lp5907_curve_db=1.5):
    """The uncertainty of the tune-line margin, dB (the margin moves one for one with the level of the spur, which for a small index moves
    as the tone at the tune line). The independent readings add in root-sum-square: U21's rejection curve (+-3 dB, Fig. 18 p9), U7's
    (+-4 dB, Fig. 6 p11) and the tuning gain (+-10 %, 0.83 dB). The one-sided term is separate and added: the capacitor bound, how much
    lower the margin is if the layout isolates the local capacitors from the rest of the 12 V node (the worst case of the local-capacitor
    bound against the model value). The total is the root-sum-square plus that term."""
    rss = math.sqrt(U21_READ_ERR_DB ** 2 + TLV_PSRR_READ_ERR_DB ** 2 + TUNE_KV_READ_ERR_DB ** 2)
    cap = max(0.0, tune["local_capacitor_bound"]["cases"]["ambient"]["worst"]["spur_antenna_dbm"] - tune["cases"]["ambient"]["worst"]["spur_antenna_dbm"])
    return dict(tune=dict(u21_curve_db=U21_READ_ERR_DB, u7_curve_db=TLV_PSRR_READ_ERR_DB, tuning_gain_db=TUNE_KV_READ_ERR_DB, rss_db=rss,
                          capacitor_bound_db=cap, total_db=rss + cap,
                          how="root-sum-square of the three reading errors, plus the one-sided capacitor bound (the margin is up to that much "
                              "lower if the layout isolates the local capacitors); the assumed gain-bandwidth spread of U7 is a corner of the "
                              "worst case, not part of this"),
                ifamp=dict(curve_db=LT_PSRR_READ_ERR_DB, total_db=LT_PSRR_READ_ERR_DB,
                           how="the reading error of the LT6232 curve (p13); the gain-bandwidth spread and the 6 dB of opposite-sign match are corners "
                               "of the worst case"),
                adc=dict(curve_db=lp5907_curve_db, total_db=lp5907_curve_db,
                         how="the reading error of the LP5907 rejection curve of U39 (paths.json regulators.LP5907.unc_db, TI Fig. 5-20 p10): the one "
                             "independent reading between the converter's supply regulator and the ADC pin; the converter's own rejection is credited "
                             "zero, which makes the level an upper bound (the margin is only ever higher), and the gain corners are corners of the worst case"))


def kv_hz_per_v(state):
    """Tuning gain: typical at the centre of the band, the worst the largest of the curve over the band, plus the reading error."""
    if state == "typ":
        return float(np.interp(VTUNE_CENTRE, *zip(*KV_READ))) * 1e6
    vs = np.linspace(VTUNE_BAND[0], VTUNE_BAND[1], 50)
    return float(np.max(np.interp(vs, *zip(*KV_READ)))) * 1e6 * (1 + KV_READ_ERR)


def fold(f_hz, fs_out):
    return abs(f_hz - round(f_hz / fs_out) * fs_out)


def level_dbfs_peak(v_pk, v_fs_pk):
    return 20 * math.log10(v_pk / v_fs_pk)


# ---- the receiver side: full scale at the antenna port, IF gain, leakage -----------------------------------------------------
@functools.lru_cache(maxsize=None)
def rx_gain_db(case):
    """Gain from the antenna port to the mixer output of a case (typ, tol_low, tol_high, temp_low, temp_high): the RF figures of record,
    analysis/33_rf_chain/sim/survey_cascade.json through analysis/34_if_adc/rf_inputs.py (one number per quantity across analyses;
    ana-05 audit: rx_path.csv was the old copy)."""
    import rf_inputs as RFI
    return float(RFI.row(case)["gain_to_mixer_output_db"])


def leak_at_antenna_dbm(ts):
    """The TX leakage at the antenna port (dBm): the TX power of record (rf_inputs.tx_dbm: typ, and the highest for the worst cases) less the
    target set's placeholder isolation tx_rx_isolation_db (ana-05 audit: overload.json's level was the old TX copy)."""
    import rf_inputs as RFI
    iso = float(T.value(ts, "tx_rx_isolation_db"))
    return {"typ": RFI.tx_dbm("typ") - iso, "high": RFI.tx_dbm("high") - iso}


def pfs_dbm(g_if_db, g_rx_db, v_fs_pk, r200):
    """Antenna power (dBm) that gives a sine of v_fs_pk (peak, differential) at the ADC pins (ana-04 headroom.py pfs_dbm)."""
    g = 10 ** (g_rx_db / 10)
    p_w = (v_fs_pk / 10 ** (g_if_db / 20)) ** 2 / (2 * r200 * g)
    return 10 * math.log10(p_w) + 30


class Chain:
    """The IF gain of ana-04 (typical, and the highest over every sign combination of its tolerance groups at the ambient ends, and with
    every part at its local temperature) evaluated on a frequency list."""

    def __init__(self, freqs, ambient):
        self.nl = M.netlist()
        self.f = np.array(sorted(set(freqs)))
        self.vals = M.values("a", None, 25.0, self.nl)
        self.g = {"typ": M.db(M.gain(self.vals, self.f, "a"))}
        env = M.envelope(self.f, "a", temps=ambient, nl=self.nl)
        self.g["hi"], self.g["lo"] = env["hi_db"], env["lo_db"]
        envl = M.envelope(self.f, "a", temps=ambient, nl=self.nl, local=M.local_temps(self.nl))
        self.g["hi_wt"], self.g["lo_wt"] = envl["hi_db"], envl["lo_db"]

    def gain_db(self, kind, f):
        return float(self.g[kind][int(np.argmin(np.abs(self.f - f)))])

    def pull_current_per_v200(self):
        """Norton current of the mixer leg per volt of V200 (the source the IF model drives node m with)."""
        r_int = self.vals["rint_leg"]
        return 1.0 / (2 * r_int * M.V200_LOAD_OHM / (2 * r_int + M.V200_LOAD_OHM))


def tone_rows(paths, key, tap, case, field="level_v"):
    """{f: row of paths.json} the largest tone (by `field`) at each frequency of one tap in one case. Step 2 picked each worst corner for the
    largest level at the tap; an effect weights the tones differently (the IF gain falls with frequency, the sideband falls as 1 / fm), so a
    worst case also takes the typical corner's level at a frequency where that is larger (both are states of the board): the worst is never
    below the typical."""
    cases = paths["paths"][key]["taps"][tap]["cases"]
    best = {}
    for c in ((case,) if case == "typ" else ("typ", case)):
        for r in cases[c]["tones"]:
            f = round(r["f_hz"], 3)
            if f not in best or r[field] > best[f][field]:
                best[f] = dict(r, from_case=c)
    return best


def tones(paths, key, tap, case, field="level_v"):
    """(f, V peak) of the tones of one tap in one case (`tone_rows`), sorted by frequency."""
    return [(f, r[field]) for f, r in sorted(tone_rows(paths, key, tap, case, field).items())]


def all_freqs(paths, picks):
    return [f for key, tap in picks for c in CASES for f, _ in tones(paths, key, tap, c)]


# ---- the build ------------------------------------------------------------------------------------------------------------
PICKS = {"vco": ("3V0", "Net-(U10-VCC)"), "tune": ("10V", "/10V"), "adc": ("ADC3V0", "/fpga/adc/3V0"),
         "mixer": ("5V", "/mixer/5VF"), "ifamp": ("3V3A", "/3V3A"), "clock": ("3V3D", "Net-(U6-VDD)")}
PULLUP_REFS = ("R51", "R52", "R53", "R54")
IF_BAND_REF = "analysis/34_if_adc/sim/noise.json (input-referred noise of the IF band)"


def build():
    paths = json.loads(PATHS.read_text())
    ts = T.load("default")
    p = T.params(ts)
    if_min, if_max = float(p["if_min_hz"]["value"]), float(p["if_max_hz"]["value"])
    if_str = float(p["if_max_stretch_hz"]["value"])
    ambient = (float(T.value(ts, "ambient_min_c")), float(T.value(ts, "ambient_max_c")))
    lims = LIM.load("default")
    fs_out = float(LIM.value(lims, "output_rate_hz"))
    ho = json.loads(OVERLOAD.read_text())["handover"]
    leak = leak_at_antenna_dbm(ts)
    delays = {k: float(v) * 1e-9 for k, v in ho["delay_ns"].items()}
    v_fs = float(AN.v(AN.LTC2292, "span_vpp")) / 2
    r200 = M.V200_LOAD_OHM
    nl = M.netlist()
    gain_ref = {"R5": float(M.NET.ohms(nl.comps["R5"]["value"])), "R6": float(M.NET.ohms(nl.comps["R6"]["value"]))}
    g_tune = 1 + gain_ref["R6"] / gain_ref["R5"]
    g_noise_if = 1 + M.nominal("R30", nl) / M.nominal("R28", nl)
    freqs = all_freqs(paths, PICKS.values())
    chain = Chain(freqs + [max(fold(f, fs_out), if_min) for f in freqs], ambient)      # the tones and where each lands in the output band
    i_d = chain.pull_current_per_v200()
    r_pull = M.nominal("R54", nl)
    pull_tol = M.tolerance("R54", nl)[0]
    mismatch = 2 * pull_tol
    out = dict(source="analysis/35_supply_noise/effects.py (ana-05 step 3); tones from sim/paths.json (step 2)", case_text=CASE_TEXT,
               inputs=dict(if_min_hz=if_min, if_max_hz=if_max, if_max_stretch_hz=if_str, output_rate_hz=fs_out, ambient_c=list(ambient),
                           v_peak_full_scale_v=v_fs, r200_ohm=r200, tune_gain=g_tune, if_noise_gain=g_noise_if, pull_up_ohm=r_pull,
                           pull_up_mismatch=mismatch, leak_at_antenna_dbm=leak, delay_s=delays,
                           push_hz_per_v=PUSH_HZ_PER_V, push_worst=PUSH_WORST, kv_typ_hz_per_v=kv_hz_per_v("typ"),
                           kv_worst_hz_per_v=kv_hz_per_v("worst"), vtune_band_v=list(VTUNE_BAND),
                           u21_read_err_db=U21_READ_ERR_DB, u7_read_err_db=TLV_PSRR_READ_ERR_DB, u7_gbw_spread_db=TLV_GBW_SPREAD_DB,
                           u7_gbw_spread_assumed=True, u7_worst_shift_db=TLV_PSRR_READ_ERR_DB + TLV_GBW_SPREAD_DB,
                           lt_read_err_db=LT_PSRR_READ_ERR_DB, lt_gbw_spread_db=LT_GBW_SPREAD_DB,
                           lt_match_db=LT_MATCH_DB, lt_worst_shift_db=LT_PSRR_READ_ERR_DB + LT_GBW_SPREAD_DB + LT_MATCH_DB, kv_read_err=KV_READ_ERR,
                           bank_12v_refs=sorted(r for x in paths["paths"]["10V"]["lumps"][paths["paths"]["10V"]["in_net"]] for r in x["refs"])),
               limits={k: dict(id=k, status=lims[k]["status"], settles=lims[k].get("settles")) for k in
                       ("spur_limit_dbm", "vco_supply_ripple_max_uv", "adc_headroom_db")},
               effects={})

    def directions(case):
        """The gain states a post-mixer effect is evaluated in: the case's own, and for the worst cases also the low-gain one (see CASE_KEYS_LOW)."""
        return (False,) if case == "typ" else (False, True)

    def common(f, case, low=False, at_output=False):
        """(IF gain at f, full scale at the antenna port, the folded frequency, in band, in the stretch band). `at_output`: a ripple that enters after the
        mixer lands at the folded output frequency, where a target's beat would be amplified by the IF gain of THAT frequency, so the full scale is referred
        to the antenna port with the IF gain at the folded frequency (kept inside the IF band: below its minimum the band's gain is taken)."""
        rxk, ifk, lk, _ps = (CASE_KEYS_LOW if low else CASE_KEYS)[case]
        g_if = chain.gain_db(ifk, f)
        fo = fold(f, fs_out)
        pf = pfs_dbm(chain.gain_db(ifk, max(fo, if_min)) if at_output else g_if, rx_gain_db(rxk), v_fs, r200)
        return g_if, pf, fo, (if_min <= fo <= if_max), (if_min <= fo <= if_str)

    # -- FM effects (VCO supply, tune line) -----------------------------------------------------------------------------------
    def fm_cases(name, k_of, field="level_v"):
        """The FM effect of the tones of a tap in each case; `field` is the level carried by the tones of paths.json (the model value, or
        `level_bound_v` the local-capacitor upper bound of the 12 V node). Every row is one frequency: the ripple at that frequency, the
        U7 rejection at that frequency, the sideband at that frequency."""
        key, tap = PICKS[name]
        res = {}
        for case in CASES:
            rxk, ifk, lk, ps = CASE_KEYS[case]
            rows = []
            trow = tone_rows(paths, key, tap, case, field)
            for f, v in tones(paths, key, tap, case, field):
                v_eff = v
                if name == "tune":
                    v_eff = v * 10 ** (-tlv_psrr_db(f, ps) / 20) * g_tune      # input-referred offset times the amplifier gain
                beta = k_of(case) * v_eff / f
                taus = [delays["typ"]] if case == "typ" else list(delays.values())
                sb_beat = max(beat_sideband_db(beta, f, t) for t in taus)
                g_if, pf, fo, inband, instr = common(f, case)
                p_ant = leak[lk] + sb_beat
                rows.append(dict(f_hz=f, v_ripple_v=v, v_deviation_source_v=v_eff, beta=beta, deviation_hz=k_of(case) * v_eff,
                                 sideband_dbc=sideband_dbc(beta), spur_dbc_of_leak=sb_beat, spur_antenna_dbm=p_ant,
                                 spur_dbfs=p_ant - pf, f_out_hz=fo, in_if_band=inband, in_stretch_band=instr, if_gain_db=g_if,
                                 **({"tlv_psrr_db": tlv_psrr_db(f, ps), "u7_gain": g_tune, "source": trow[f]["source"], "corner_of_case": trow[f]["from_case"],
                                     "i_input_a": trow[f]["i_a"], "z_node_ohm": trow[f]["z_node_ohm"], "v_node_v": trow[f]["v_node_v"],
                                     "u21_gain_db": trow[f]["gain_db"], "v_local_bound_v": trow[f]["v_local_bound_v"]}
                                    if name == "tune" else {})))
            best = max(rows, key=lambda r: r["spur_antenna_dbm"])        # the check is the level at the antenna port, so the worst tone is by that
            ins = [r for r in rows if r["in_if_band"]]
            res[case] = dict(rows=rows, worst=best, worst_in_band=max(ins, key=lambda r: r["spur_antenna_dbm"]) if ins else None,
                             worst_sideband_dbc=max(r["sideband_dbc"] for r in rows))
        return dict(path=key, tap=tap, cases=res)

    k_vco = lambda case: PUSH_HZ_PER_V * (1 if case == "typ" else PUSH_WORST)       # noqa: E731
    k_tune = lambda case: kv_hz_per_v("typ" if case == "typ" else "worst")          # noqa: E731
    out["effects"]["vco"] = fm_cases("vco", k_vco)
    out["effects"]["tune"] = fm_cases("tune", k_tune)
    # the upper bound of the 12 V node ripple: only the local capacitors of each converter, as if the layout isolated them from the others
    bound = fm_cases("tune", k_tune, "level_bound_v")
    out["effects"]["tune"]["local_capacitor_bound"] = dict(
        label="upper bound if the layout isolates each converter's local input capacitors from the other 12 V capacitors (track inductance "
              "between them is not modelled: a question for layout-review)", cases=bound["cases"])
    out["uncertainty"] = uncertainty(out["effects"]["tune"], float(paths["regulators"]["LP5907"]["unc_db"]))

    # -- ADC supply -------------------------------------------------------------------------------------------------------------
    key, tap = PICKS["adc"]
    res = {}
    for case in CASES:
        rows = []
        for f, v in tones(paths, key, tap, case):
            for low in directions(case):
                _g, pf, fo, _ib, _is = common(f, case, low, at_output=True)
                lv = level_dbfs_peak(v, v_fs)
                rows.append(dict(f_hz=f, v_ripple_v=v, level_dbfs=lv, p_fs_dbm=pf, level_antenna_dbm=lv + pf, f_out_hz=fo,
                                 in_if_band=if_min <= fo <= if_max, gain_corner="low" if low else "as case"))
        res[case] = dict(rows=rows, worst=max(rows, key=lambda r: r["level_antenna_dbm"]),
                         worst_in_band=max([r for r in rows if r["in_if_band"]], key=lambda r: r["level_antenna_dbm"], default=None))
    out["effects"]["adc"] = dict(path=key, tap=tap, credit_db=0.0, cases=res)

    # -- mixer pull-up rail ------------------------------------------------------------------------------------------------------
    key, tap = PICKS["mixer"]
    res = {}
    for case in CASES:
        rows = []
        for f, v in tones(paths, key, tap, case):
            for low in directions(case):
                ifk = (CASE_KEYS_LOW if low else CASE_KEYS)[case][1]
                g = 10 ** (chain.gain_db(ifk, f) / 20)
                v200_eq = (v / r_pull) / i_d                  # the V200 that gives the same node current as the ripple through the pull-up
                v_nocredit = v200_eq * g
                v_diff = v_nocredit * mismatch
                _g, pf, fo, _ib, _is = common(f, case, low, at_output=True)
                rows.append(dict(f_hz=f, v_ripple_v=v, v200_equivalent_v=v200_eq, if_gain_db=20 * math.log10(g), v_pins_bound_v=v_nocredit,
                                 v_pins_v=v_diff, level_dbfs=level_dbfs_peak(v_diff, v_fs), level_dbfs_bound=level_dbfs_peak(v_nocredit, v_fs),
                                 p_fs_dbm=pf, level_antenna_dbm=level_dbfs_peak(v_diff, v_fs) + pf, f_out_hz=fo, in_if_band=if_min <= fo <= if_max,
                                 gain_corner="low" if low else "as case"))
        res[case] = dict(rows=rows, worst=max(rows, key=lambda r: r["level_antenna_dbm"]),
                         worst_in_band=max([r for r in rows if r["in_if_band"]], key=lambda r: r["level_antenna_dbm"], default=None))
    out["effects"]["mixer"] = dict(path=key, tap=tap, refs=list(PULLUP_REFS), mismatch=mismatch, cases=res)

    # -- IF amplifier supply -------------------------------------------------------------------------------------------------------
    key, tap = PICKS["ifamp"]
    res = {}
    for case in CASES:
        ps = CASE_KEYS[case][3]
        rows = []
        for f, v in tones(paths, key, tap, case):
            eps = v * 10 ** (-lt_psrr_match_db(f, ps) / 20)
            v_pins = eps * g_noise_if
            for low in directions(case):
                _g, pf, fo, _ib, _is = common(f, case, low, at_output=True)
                ifk = (CASE_KEYS_LOW if low else CASE_KEYS)[case][1]
                rows.append(dict(f_hz=f, v_ripple_v=v, psrr_match_db=lt_psrr_match_db(f, ps), v_pins_v=v_pins, level_dbfs=level_dbfs_peak(v_pins, v_fs),
                                 if_gain_at_output_db=chain.gain_db(ifk, max(fo, if_min)),      # the IF gain that refers the full scale: at the folded output frequency
                                 p_fs_dbm=pf, level_antenna_dbm=level_dbfs_peak(v_pins, v_fs) + pf, f_out_hz=fo, in_if_band=if_min <= fo <= if_max,
                                 gain_corner="low" if low else "as case"))
        res[case] = dict(rows=rows, worst=max(rows, key=lambda r: r["level_antenna_dbm"]),
                         worst_in_band=max([r for r in rows if r["in_if_band"]], key=lambda r: r["level_antenna_dbm"], default=None))
    out["effects"]["ifamp"] = dict(path=key, tap=tap, cases=res)

    # -- clock supply (handed to ana-06) ------------------------------------------------------------------------------------------
    key, tap = PICKS["clock"]
    dfv = EPSON_FV_PPM * 1e-6 * XO_HZ / (EPSON_VCC_BAND * XO_VCC_V)      # Hz per V (static)
    res = {}
    for case in CASES:
        rows = []
        for f, v in tones(paths, key, tap, case):
            beta_ref = dfv * v / f
            rows.append(dict(f_hz=f, v_ripple_v=v, ref_deviation_hz=dfv * v, ref_phase_rad=beta_ref, ref_sideband_dbc=sideband_dbc(beta_ref)))
        res[case] = dict(rows=rows, worst=max(rows, key=lambda r: r["v_ripple_v"]))
    out["effects"]["clock"] = dict(path=key, tap=tap, static_hz_per_v=dfv,
                                   note="static coefficient only (epson tg2520smn p2); the dynamic sensitivity of the TCXO and of the "
                                        "PL133-37 buffer to supply noise at kHz to MHz is unpublished: a bench item; ana-06 multiplies the "
                                        "reference phase by the PLL's N inside the loop bandwidth",
                                   cases=res)
    out["reference_if_noise"] = dict(src=IF_BAND_REF)
    return out


def check(d):
    for name, e in d["effects"].items():
        lv = []
        for c in CASES:
            w = e["cases"][c]["worst"]
            lv.append(w.get("spur_antenna_dbm", w.get("level_antenna_dbm")) if name != "clock" else w["v_ripple_v"])      # the level the check compares
        assert lv[0] <= min(lv[1:]) + 1e-9, (name, "typical above a worst case", lv)
    return True


def files(d):
    return {OUT: whatif.dumps(d)}


def _w(r, k):
    return r[k]


def show(d):
    for name, e in d["effects"].items():
        print(f"{name}: path {e['path']}, tap {e['tap']}")
        for c in CASES:
            w = e["cases"][c]["worst"]
            wi = e["cases"][c].get("worst_in_band")
            if name in ("vco", "tune"):
                print(f"   {CASE_TEXT[c]:44s} sideband {e['cases'][c]['worst_sideband_dbc']:7.1f} dBc, worst spur {w['spur_dbfs']:7.1f} dBFS at "
                      f"{w['f_hz'] / 1e6:.3f} MHz (in band {w['in_if_band']}), in-band worst "
                      + (f"{wi['spur_dbfs']:.1f} dBFS" if wi else "none"))
            elif name == "clock":
                print(f"   {CASE_TEXT[c]:44s} ripple {w['v_ripple_v'] * 1e6:8.2f} uV at {w['f_hz'] / 1e6:.3f} MHz, reference phase {w['ref_phase_rad']:.2e} rad")
            else:
                print(f"   {CASE_TEXT[c]:44s} {w['level_dbfs']:7.1f} dBFS at {w['f_hz'] / 1e6:.3f} MHz (folds to {w['f_out_hz'] / 1e6:.3f} MHz), in band worst "
                      + (f"{wi['level_dbfs']:.1f} dBFS" if wi else "none"))
        if name == "tune":
            for c in CASES:
                w = e["local_capacitor_bound"]["cases"][c]["worst"]
                print(f"   upper bound, local capacitors only, {CASE_TEXT[c]:25s} sideband {e['local_capacitor_bound']['cases'][c]['worst_sideband_dbc']:7.1f} dBc, "
                      f"spur {w['spur_dbfs']:7.1f} dBFS at {w['f_hz'] / 1e6:.3f} MHz")
    u = d["uncertainty"]["tune"]
    print(f"tune-line margin uncertainty: +-{u['rss_db']:.1f} dB (rss of {u['u21_curve_db']:g}, {u['u7_curve_db']:g}, {u['tuning_gain_db']:.2f}) "
          f"plus {u['capacitor_bound_db']:.1f} dB one-sided capacitor bound = {u['total_db']:.1f} dB")


def headlines(d):
    out = []
    for name, e in d["effects"].items():
        for c in CASES:
            w = e["cases"][c]["worst"]
            if name in ("vco", "tune"):
                out += [(f"{name}: worst FM sideband, {CASE_TEXT[c]}", e["cases"][c]["worst_sideband_dbc"], "dBc"),
                        (f"{name}: worst spur, {CASE_TEXT[c]}", w["spur_dbfs"], "dBFS")]
            elif name == "clock":
                out.append((f"{name}: largest ripple, {CASE_TEXT[c]}", w["v_ripple_v"] * 1e6, "uV"))
            else:
                out.append((f"{name}: worst level, {CASE_TEXT[c]}", w["level_dbfs"], "dBFS"))
        if name == "tune":
            for c in CASES:
                b = e["local_capacitor_bound"]["cases"][c]
                out += [(f"tune, local-capacitor upper bound: worst FM sideband, {CASE_TEXT[c]}", b["worst_sideband_dbc"], "dBc"),
                        (f"tune, local-capacitor upper bound: worst spur, {CASE_TEXT[c]}", b["worst"]["spur_dbfs"], "dBFS")]
    out.append(("tune-line margin uncertainty", d["uncertainty"]["tune"]["total_db"], "dB"))
    return out


def main(argv=None):
    a = whatif.parser(__doc__).parse_args(argv)
    return whatif.run(a, name="effects", here=HERE, build=build, check=check, headlines=headlines, files=files, show=show)


if __name__ == "__main__":
    sys.exit(main())
