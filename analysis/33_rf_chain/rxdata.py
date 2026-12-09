"""ana-03 step 4: the datasheet figures of the two active receive parts that the stage table (build_stages.py), the receive
model (rx_path.py) and the tests all read. One source: a figure is written here once, with its sheet, page and how it was
read, and imported everywhere else.

Two parts, at 5.8 GHz:

  ADL5802 (U29, the dual mixer, adi-adl5802-datasheet): the conversion gain, noise figure and input 1 dB point against
  temperature and against VSET (the bias pin, R49 on the board), the IF output stage (internal load, output resistance, the
  dc current the pull-ups must carry) and the output bias range.
  TRF37A73 (U9, U13, the gain blocks, ti-trf37a73-datasheet): gain, noise figure and output 1 dB point against supply and
  against temperature.

Figures read from a graph are good to the stated reading error (the graph was read at 300 dpi against its grid, by eye
between grid lines); a table value is exact. Page numbers are PDF pages. The conventions the sheets use are kept in the
names: `incl` is a gain measured through the test circuit (the RF balun 5400BL15B050, the IF transformer TC4-1W+ and the
PCB, p4 footnote 16, p18), which the board does not have; the model adds the RF balun's own loss back (level_plan).
"""
from __future__ import annotations

ADL = "adi-adl5802-datasheet"
TRF = "ti-trf37a73-datasheet"
F_BAND_GHZ = (5.6, 5.8, 5.9)           # the radar's band, REQ-01 (5.60 to 5.90 GHz); 5.8 GHz is the centre the stage table uses
READ_DB = 0.2                          # reading error of a level read from a graph, dB (+-)


# ---- helpers ----------------------------------------------------------------------------------------------------------
def interp(points: dict, x: float, extrapolate: bool = False) -> float:
    """Piecewise linear value of {x: y} at x; outside the points the end value, or the end segment's slope when `extrapolate`."""
    xs = sorted(points)
    if x <= xs[0]:
        if not extrapolate or len(xs) < 2 or x == xs[0]:
            return points[xs[0]]
        a, b = xs[0], xs[1]
        return points[a] + (points[b] - points[a]) / (b - a) * (x - a)
    if x >= xs[-1]:
        if not extrapolate or len(xs) < 2 or x == xs[-1]:
            return points[xs[-1]]
        a, b = xs[-2], xs[-1]
        return points[b] + (points[b] - points[a]) / (b - a) * (x - b)
    for a, b in zip(xs, xs[1:]):
        if a <= x <= b:
            return points[a] + (points[b] - points[a]) * (x - a) / (b - a)
    raise AssertionError(x)


# ---- ADL5802 ------------------------------------------------------------------------------------------------------------
# Table 1 (p3, p4), the 5500 MHz block: VS 5 V, VSET 4.8 V, LO 0 dBm, IF 380 MHz, TA 25 C, through the test circuit.
ADL_TABLE = dict(
    gain_incl_db=-3.0,          # p4 Table 1 Power Conversion Gain, footnote 16: including the 4:1 IF transformer, the RF and LO baluns, PCB
    nf_ssb_db=14.0,             # p4 Table 1 SSB Noise Figure (the VSET of this row is in doubt, see NF_VSET)
    ip1db_dbm=13.0,             # p4 Table 1 Input 1 dB Compression Point
    vcg_db=5.67,                # p4 Table 1 Voltage Conversion Gain into 200 ohm differential (footnote 4), not through the test circuit
    z_load_ohm=200.0,           # p4 footnote 4: Z_LOAD, the load impedance at the output, differential
    z_source_ohm=50.0,          # p4 footnote 4: Z_SOURCE, differential
    iip3_dbm=23.0,              # p4 Table 1 Input Third Order Intercept
)
ADL_SUPPLY_V = (4.75, 5.0, 5.25)        # p3 Table 1 Power Interface: Supply Voltage min / typ / max
ADL_BIAS_V = (4.75, 5.25)               # p3 Table 1 Output Interface: DC Bias Voltage min and max (the pull-up supply of the outputs), externally generated
ADL_ABS_MAX_V = 5.5                     # p5 Table 2: OP1+, OP1-, OP2+, OP2- 5.5 V
ADL_ISUPPLY_MA = dict(typ=220.0, max=300.0)   # p3 Table 1 Quiescent Current (VSET 4 V), resistor programmable
ADL_LEG_DC_MA = 45.0                    # p26 IF Port: the pull-up chokes' dc current handling "must be at least 45 mA" (one output leg)
ADL_R_INT_LEG_OHM = 100.0               # p24 Mixer Load: "a pair of 100 ohm resistors connected to the positive supply" (one per output)
ADL_R_OUT_DIFF_OHM = 255.0              # p10 Fig. 23 resistance of the R || C equivalent of the differential output, flat below 100 MHz (read, +-10 ohm); p3: 240 ohm at 200 MHz
ADL_VSET_SPAN_V = (2.0, 5.0)            # p7 Fig. 5, p18 Fig. 55 and 57: the range the sheet plots; p24 recommends about 4 to 5 V for IP3 and 2 to 3 V for noise figure
ADL_VSET_PIN_OHM = 675.0                # p24 Bias Circuit: the VSET pin impedance is about 675 ohm in series with two diodes and an internal current source

# Fig. 54 (p18): power conversion gain incl. the test circuit against RF frequency at 5.6, 5.8 and 5.9 GHz, VSET 4.8 V, IF 380 MHz.
# The curve colours follow the legend of Fig. 61 (blue -40, green +25, red +85 C); the +25 C curve passes -3.1 dB at 5.5 GHz, the Table 1 value.
G54_INCL_DB = {5.6: {-40: -1.7, 25: -2.5, 85: -3.2},
               5.8: {-40: -1.4, 25: -2.15, 85: -2.8},
               5.9: {-40: -1.3, 25: -2.0, 85: -2.65}}
# Fig. 55 (p18): gain incl. the test circuit against VSET, 25 C, 5.5 GHz (one curve; the Table 1 conditions are VSET 4.8 V)
G55_INCL_DB = {2.0: -2.55, 3.0: -2.15, 4.0: -2.6, 4.5: -2.8, 5.0: -3.35}
VSET_TABLE = 4.8                        # p4 footnote 15: the VSET of the 5500 MHz block
# Fig. 57 (p18): SSB noise figure (through the RF balun) and input IP3 against VSET, 25 C, 5.5 GHz
NF57_DB = {2.0: 13.5, 3.0: 15.0, 4.0: 17.1, 5.0: 19.2}
IIP3_57_DBM = {2.0: 15.0, 3.0: 18.8, 4.0: 21.4, 5.0: 22.8}
# Fig. 61 (p19): SSB noise figure against temperature at VSET 2.0 V, flat across 5.6 to 5.9 GHz (read at 5.8 GHz)
NF61_T_DB = {-40: 11.4, 25: 13.6, 85: 13.6}
# Fig. 60 (p19): input 1 dB point against temperature at VSET 5 V, at 5.6, 5.8 and 5.9 GHz
P60_DBM = {5.6: {-40: 12.3, 25: 13.0, 85: 13.7},
           5.8: {-40: 12.3, 25: 13.1, 85: 13.3},
           5.9: {-40: 11.7, 25: 12.0, 85: 13.0}}
P60_VSET = 5.0
# The sheet gives the input 1 dB point at VSET 5 V only (Fig. 60) and says the V-to-I bias current sets both IP3 and P1dB
# (p24 RF Voltage to Current Converter); the point at another VSET is derived by taking P1dB to follow IIP3 (Fig. 57): derived, not published.


def adl_gain_incl_db(f_ghz: float, t_c: float, vset: float) -> float:
    """Conversion gain through the test circuit: Fig. 54 at the temperature (between the plotted -40, 25 and 85 C curves,
    held at 85 C above it) plus the change with VSET relative to the 4.8 V of Fig. 54 (Fig. 55)."""
    g = interp(G54_INCL_DB[f_ghz], t_c)
    return g + interp(G55_INCL_DB, vset) - interp(G55_INCL_DB, VSET_TABLE)


def adl_nf_db(t_c: float, vset: float) -> float:
    """SSB noise figure: Fig. 57 against VSET at 25 C plus the change with temperature of Fig. 61 (taken from VSET 2 V to every VSET)."""
    return interp(NF57_DB, vset) + interp(NF61_T_DB, t_c) - NF61_T_DB[25]


def adl_ip1db_dbm(f_ghz: float, t_c: float, vset: float) -> float:
    """Input 1 dB point: Fig. 60 (VSET 5 V) against temperature, less the fall of IIP3 from 5 V to `vset` (derived below 5 V)."""
    return interp(P60_DBM[f_ghz], t_c) - (interp(IIP3_57_DBM, P60_VSET) - interp(IIP3_57_DBM, vset))


def vset_grid(span=ADL_VSET_SPAN_V, step=0.25):
    lo, hi = span
    n = int(round((hi - lo) / step))
    return [lo + k * step for k in range(n + 1)]


def adl_bounds(t_cold: float, t_hot: float, vset=None) -> dict:
    """Lowest and highest gain (incl. the test circuit), noise figure and input 1 dB point the sheet supports over the radar
    band 5.6 to 5.9 GHz, the temperature range [t_cold, t_hot] and the VSET span (or one `vset`). Each bound is a corner of
    the plotted figures; the corners are not independent, so a bound is the extreme of the set, not a statistical limit."""
    vs = vset_grid() if vset is None else [float(vset)]
    temps = sorted({t_cold, t_hot})
    g, nf, p = [], [], []
    for v in vs:
        for t in temps:
            nf.append(adl_nf_db(t, v))
            for f in F_BAND_GHZ:
                g.append(adl_gain_incl_db(f, t, v))
                p.append(adl_ip1db_dbm(f, t, v))
    return dict(gain_incl_min_db=min(g), gain_incl_max_db=max(g), nf_min_db=min(nf), nf_max_db=max(nf),
                ip1db_min_dbm=min(p), ip1db_max_dbm=max(p), vset_v=vs[0] if len(vs) == 1 else list(ADL_VSET_SPAN_V),
                t_c=temps)


def vcg_core_gain_db() -> float:
    """Power conversion gain of the core into the 200 ohm reference, from the voltage conversion gain (p4 footnote 4):
    VCG - 10 log10(Z_load / Z_source) = 5.67 - 6.02 = -0.35 dB, with every loss of the test circuit taken out."""
    import math
    return ADL_TABLE["vcg_db"] - 10 * math.log10(ADL_TABLE["z_load_ohm"] / ADL_TABLE["z_source_ohm"])


# ---- TRF37A73 -----------------------------------------------------------------------------------------------------------
TRF_SUPPLY_V = (3.0, 3.3, 3.45)         # p4 6.3 Recommended Operating Conditions: VCC min / nom / max
TRF_ABS_MAX_V = 3.6                     # p4 6.1 Absolute Maximum Ratings
# p6 Fig. 1, 3, p7 Fig. 7 and 9: the 25 C curves at VCC 3.0, 3.15, 3.3, 3.45 V, read at 5.8 GHz, as a change from the 3.3 V curve
# (the 3.3 V curve is the one the table values and the S2P file hold at). Reading error 0.05 dB (gain), 0.05 dB (NF), 0.3 dB (OP1dB).
TRF_D_GAIN_DB = {3.0: -0.13, 3.15: -0.03, 3.3: 0.0, 3.45: 0.02}
TRF_D_NF_DB = {3.0: -0.07, 3.15: -0.04, 3.3: 0.0, 3.45: 0.03}
TRF_D_OP1DB_DBM = {3.0: -0.1, 3.15: 0.0, 3.3: 0.0, 3.45: 0.0}      # the curves overlap at 5.8 GHz
TRF_ICC_MA = {3.0: 52.6, 3.15: 53.7, 3.3: 54.9, 3.45: 55.6}         # p7 Fig. 9 (flat in frequency)
# Below the sheet's 3.0 V no curve exists: the change is carried on at the slope of the lowest segment (gain, NF), and for the
# output 1 dB point at the slope the low-frequency curves show between 3.45 and 3.0 V (p6 Fig. 3: 15.8 to 14.8 dBm at 0.5 GHz,
# 2.2 dB/V), the headroom-limited end of the range. An extrapolation, flagged wherever it is used.
TRF_OP1DB_SLOPE_BELOW_DB_PER_V = 1.0 / 0.45
# p6 Fig. 2, 4 and p7 Fig. 8 (VCC 3.3 V): gain, output 1 dB point and noise figure against temperature at 5.8 GHz, as read for
# stages.csv (gain and OP1dB) and here (noise figure, which stages.csv had called unpublished). Curves stop at 85 C.
TRF_GAIN_T_DB = {-40: 11.2, 25: 10.8, 85: 10.1}
TRF_OP1DB_T_DBM = {-40: 10.0, 25: 9.3, 85: 9.0}
TRF_NF_T_DB = {-40: 5.15, 25: 5.7, 85: 6.25}
TRF_T_MAX_DATA_C = 85                   # the highest temperature of the curves (the junction rating is 125 C, p4: no data between)


def trf_supply_delta(table: dict, vcc: float, slope_below=None) -> float:
    """Change of a quantity from its 3.3 V value at supply `vcc`: the curves between 3.0 and 3.45 V, the end segment's slope
    below 3.0 V (or `slope_below` per volt when given)."""
    if vcc < 3.0 and slope_below is not None:
        return table[3.0] - slope_below * (3.0 - vcc)
    return interp(table, vcc, extrapolate=True)


def trf_at(vcc: float, t_c: float, typ_gain: float, typ_nf: float, typ_op1db: float) -> dict:
    """Gain, noise figure and output 1 dB point at supply `vcc` and temperature `t_c`: the typical (25 C, 3.3 V) value plus the
    change with temperature (Fig. 2, 4, 8, held at 85 C above the curves) plus the change with supply (Fig. 1, 3, 7, taken as
    the same at every temperature: the sheet gives the supply curves at 25 C only)."""
    d_t = lambda tab: interp(tab, min(t_c, TRF_T_MAX_DATA_C)) - tab[25]  # noqa: E731
    return dict(
        gain_db=typ_gain + d_t(TRF_GAIN_T_DB) + trf_supply_delta(TRF_D_GAIN_DB, vcc),
        nf_db=typ_nf + d_t(TRF_NF_T_DB) + trf_supply_delta(TRF_D_NF_DB, vcc),
        op1db_dbm=typ_op1db + d_t(TRF_OP1DB_T_DBM) + trf_supply_delta(TRF_D_OP1DB_DBM, vcc, TRF_OP1DB_SLOPE_BELOW_DB_PER_V),
        icc_ma=interp(TRF_ICC_MA, vcc, extrapolate=True))
