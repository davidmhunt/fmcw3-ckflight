"""ana-02 step 3: every limit the sequencing runs are judged against, written before any result.

Each limit has a value, a unit, the datasheet id with its PDF page, and a status:
  datasheet  a figure of a datasheet on file (id and page)
  open       no datasheet on file gives it; no value is chosen here; it is raised for the user (the goal rule: an
             analysis that needs a limit that does not exist stops and raises it) and the runs report the quantity
             without a pass or fail until the user sets it
and a type (LIMIT_TYPE, ana-02 audit A8 and the deck standard): absolute maximum, recommended operating, specification
(DS181 Table 7 ramp), lifetime requirement (VCCO - VCCAUX time per cycle, based on 240,000 cycles), latch-up test,
characteristic, recommendation, open. A latch-up test figure says what the part survived without latching up in a test;
it is not a current the part may carry in use, so nothing here is judged "inside" it as if it were a rating.
Nothing is read from a result. powerup.py takes the LTC2292 figures from here, tests/test_sequencing.py works each
of them again by hand.

    ./run --native python3 analysis/32_sequencing/limits.py        prints the table
"""
from __future__ import annotations

AMD = "amd-ds181-artix7-datasheet"
ADI = "adi-ltc2293-2292-2291-datasheet"

# ---- Artix-7 XC7A100T (U30): power-on sequence, ramp time, VCCO minus VCCAUX ---------------------------------------
# which board rail feeds which FPGA supply (netlist of kicad/: U30 balls on /1V0, /1V8, /3V3D; powerup_board.RAILS)
FPGA_SUPPLY_RAIL = {"VCCINT": "1V0", "VCCBRAM": "1V0", "VCCAUX": "1V8", "VCCO": "3V3D"}

# the recommended power-on order (DS181 p.8, "Power-On/Off Power Supply Sequencing"): VCCINT, VCCBRAM, VCCAUX, VCCO;
# power-off is the reverse. VCCINT and VCCBRAM share 1V0, so they ramp together. A recommendation, not an absolute
# rating: "to achieve minimum current draw and ensure that the I/Os are 3-stated at power-on". A rail that comes up
# out of this order is a finding with the time it is out of order, not a failure of the part.
POWER_ON_ORDER = ("1V0", "1V8", "3V3D")
POWER_OFF_ORDER = tuple(reversed(POWER_ON_ORDER))
ORDER_SOURCE = (AMD, 8)

# Table 7, "Power Supply Ramp Time" (DS181 p.9): ramp time from GND to 90 % of the rail, minimum and maximum, ms
RAMP_MS = {"VCCINT": (0.2, 50.0), "VCCBRAM": (0.2, 50.0), "VCCAUX": (0.2, 50.0), "VCCO": (0.2, 50.0)}
RAMP_SOURCE = (AMD, 9)
RAIL_RAMP_MS = {"1V0": RAMP_MS["VCCINT"], "1V8": RAMP_MS["VCCAUX"], "3V3D": RAMP_MS["VCCO"]}   # 1V0 also VCCBRAM, same

# VCCO - VCCAUX for VCCO = 3.3 V in HR banks (DS181 p.8, bullets): must not exceed 2.625 V for longer than
# TVCCO2VCCAUX per power-on/off cycle (any split between ramp up and ramp down). Table 7 gives the time against the
# junction temperature (p.9), based on 240,000 cycles at VCCO 3.3 V.
VCCO_MINUS_VCCAUX_V = 2.625
TVCCO2VCCAUX_MS = ((85.0, 800.0), (100.0, 500.0), (125.0, 300.0))        # (Tj in C, maximum ms), p.9
VCCO_ABS_MAX_V, VCCAUX_ABS_MAX_V = 3.6, 2.0                                # Table 1, p.1
VCCO_REC_MAX_V, VCCAUX_REC_MAX_V = 3.465, 1.89                             # Table 2, p.2
TJ_ABS_MAX_C = 125.0                                                       # Table 1, p.2
# FPGA pin: input voltage -0.4 V to VCCO + 0.55 V absolute (Table 1, p.1); the recommended range is -0.2 V to
# VCCO + 0.2 V (Table 2, p.2), with a maximum of 10 mA through any pin of a powered or unpowered bank when it
# forward biases the clamp diode (IIN, Table 2, p.2).
FPGA_PIN_ABS_V = (-0.4, 0.55)             # below GND, above VCCO
FPGA_PIN_I_CLAMP_A = 10e-3


def tvcco2vccaux_max_ms(tj_c: float) -> float:
    """Table 7 TVCCO2VCCAUX at the junction temperature: the figure of the next listed temperature at or above Tj (the
    table gives 85, 100 and 125 C; below 85 C it gives nothing and the 85 C figure is the stated one; above 125 C
    the part is outside its rating)."""
    for t, ms in TVCCO2VCCAUX_MS:
        if tj_c <= t:
            return ms
    raise ValueError("Tj %.0f C is above the 125 C absolute maximum of DS181 Table 1" % tj_c)


def time_above_ms(t_ms, v_hi, v_lo, threshold_v: float = VCCO_MINUS_VCCAUX_V) -> float:
    """Time, ms, that v_hi - v_lo exceeds the threshold, by linear interpolation of two sampled waveforms on the
    same time axis (the sequencing run's VCCO and VCCAUX). A pair of samples that straddles the threshold counts the
    fraction of the interval above it."""
    total = 0.0
    for i in range(1, len(t_ms)):
        d0, d1 = v_hi[i - 1] - v_lo[i - 1] - threshold_v, v_hi[i] - v_lo[i] - threshold_v
        dt = t_ms[i] - t_ms[i - 1]
        if d0 >= 0 and d1 >= 0:
            total += dt
        elif d0 > 0 > d1 or d1 > 0 > d0:
            f = max(d0, d1) / (abs(d0) + abs(d1))
            total += dt * f
    return total


def order_violations(t_up_ms: dict) -> list:
    """Pairs (earlier, later) of the recommended order that the run broke: t_up_ms maps a board rail to the time its
    ramp reaches 90 %; the rail listed first in POWER_ON_ORDER must not reach it after one listed later."""
    out = []
    for i, a in enumerate(POWER_ON_ORDER):
        for b in POWER_ON_ORDER[i + 1:]:
            if t_up_ms[a] > t_up_ms[b]:
                out.append((a, b, t_up_ms[a] - t_up_ms[b]))
    return out


def ramp_ok(rail: str, ramp_ms: float) -> bool:
    lo, hi = RAIL_RAMP_MS[rail]
    return lo <= ramp_ms <= hi


# ---- LTC2292 (U8) ---------------------------------------------------------------------------------------------
# (value, datasheet id, PDF page, what). The figures of the absolute maximum table are page 2; Note 3 is page 5.
LTC2292 = {
    "abs_over_v": (0.3, ADI, 2, "analog and digital input voltage -0.3 V to VDD + 0.3 V"),
    "abs_under_v": (-0.3, ADI, 2, "the same row: the lower bound, volts below GND"),
    "vdd_abs_max_v": (4.0, ADI, 2, "supply voltage VDD 4 V"),
    "i_clamp_analog_a": (0.100, ADI, 5, "Note 3: the analog inputs are clamped by internal diodes and take more than "
                                        "100 mA below GND or above VDD without latch-up (not a lifetime rating)"),
    # Note 3 in full (p.5): "When these pin voltages are taken below GND or above VDD, they will be clamped by internal
    # diodes. This product can handle input currents of greater than 100mA below GND or above VDD without latchup." It is
    # attached to the Analog Input Voltage row of p.2 only. A latch-up immunity statement: the part does not latch up at
    # 100 mA; it is not a continuous clamp current the part may carry, and the sheet gives none for any pin.
    "i_clamp_logic_a": (None, ADI, 5, "Note 3 names the analog inputs only; no clamp current is stated for CLK, MUX, "
                                      "OE, SHDN. Open: the criterion for these pins is raised for the user (ana-02 step 3)"),
    "i_logic_in_a": (10e-6, ADI, 4, "logic input current -10 to +10 uA for VIN 0 V to VDD (in range, not a clamp figure)"),
    "vih_min_v": (2.0, ADI, 4, "logic high, VDD = 3 V"),
    "vil_max_v": (0.8, ADI, 4, "logic low, VDD = 3 V"),
    "c_ain_f": (4e-12, ADI, 17, "sampling capacitor CSAMPLE of each analog input"),
    "c_logic_f": (3e-12, ADI, 4, "logic input capacitance"),
    "clk_pw_min_ns": (5.0, ADI, 5, "CLK high and low time min, 40 Msps, duty cycle stabilizer on (MODE at 2/3 VDD)"),
    "vcm_v": (1.5, ADI, 4, "VCM output voltage 1.475 to 1.525 V, IOUT = 0"),
    "vcm_rout_ohm": (4.0, ADI, 4, "VCM output resistance, -1 mA to 1 mA"),
    "full_scale_diff_peak_v": (1.0, ADI, 12, "SENSE tied to VDD (R93, R20): +/-1 V input range"),
}

# The type of each limit (see the module docstring). The absolute maximum table of the LTC2292 (p.2) is headed
# "OVDD = VDD (Notes 1, 2)": its ratings are stated for OVDD equal to VDD, and the sheet gives none for OVDD above VDD.
LIMIT_TYPE = {
    "abs_over_v": "absolute maximum", "abs_under_v": "absolute maximum", "vdd_abs_max_v": "absolute maximum",
    "i_clamp_analog_a": "latch-up test", "i_clamp_logic_a": "open",
    "i_logic_in_a": "characteristic", "vih_min_v": "characteristic", "vil_max_v": "characteristic",
    "c_ain_f": "characteristic", "c_logic_f": "characteristic", "clk_pw_min_ns": "recommended operating",
    "vcm_v": "characteristic", "vcm_rout_ohm": "characteristic", "full_scale_diff_peak_v": "characteristic",
    "power_on_order": "recommendation", "ramp_ms": "specification (Table 7)", "vcco_minus_vccaux_v": "lifetime requirement",
    "tvcco2vccaux_ms": "lifetime requirement", "fpga_pin_abs_v": "absolute maximum", "fpga_pin_i_clamp_a": "recommended operating",
}

# The over-voltage of a pin while VDD is down rests on the clamp diodes inside the LTC2292: Note 3 says the pins "will be
# clamped by internal diodes" and gives no current against voltage for them, so the runs bracket them with a weak, a
# typical and a strong diode of assumed Is and Rs (powerup_sim.DIODES, assumption A1) and report the worst. The magnitudes of the
# over-voltage and of the clamp current therefore cannot be checked against the part; the voltage limit (p.2, an absolute
# maximum) is exceeded by every bracket, which is what the verdict rests on.
ADC_DIODE_BASIS = "assumed (weak / typical / strong Is and Rs); Note 3 p.5 states the diodes exist, not their I-V"

# The clamp current a pin of the LTC2292 may carry in use is in no datasheet on file, for the analog inputs (Note 3 is a
# latch-up test figure, above) and for the logic pins (CLKA, CLKB, MUX, OEA, OEB, SHDNA, SHDNB, which Note 3 does not
# name). No value is chosen. Criterion until the user sets one: the voltage limit above (-0.3 V to VDD + 0.3 V, p.2) is
# the pass limit; the clamp current of each pin is reported, not judged, and the analog current is shown beside the
# 100 mA latch-up figure for scale only. Proposal for the user (not applied, finding P24): judge every pin against the
# 10 mA of DS181 Table 2 (IIN), the recommended-operating figure the FPGA side of the same signals carries. Source of the
# proposal: that DS181 figure only, no LTC2292 figure; hence open.
LOGIC_CLAMP_STATUS = "open"
LOGIC_CLAMP_PROPOSED_A = FPGA_PIN_I_CLAMP_A

# which limit applies to which kind of LTC2292 pin (powerup_board.ADC_PINS kinds)
PIN_KIND_CLAMP_KEY = {"analog": "i_clamp_analog_a", "clock": "i_clamp_logic_a", "control": "i_clamp_logic_a"}


def pin_voltage_window(vdd_v: float) -> tuple:
    """Lowest and highest voltage a pin of the LTC2292 may see while VDD (3V0) is at vdd_v: -0.3 V to VDD + 0.3 V.
    At VDD = 0 it is -0.3 V to +0.3 V, so any signal driven into a pin while 3V0 is down is over the limit."""
    return (LTC2292["abs_under_v"][0], vdd_v + LTC2292["abs_over_v"][0])


def pin_margin_v(v_pin: float, vdd_v: float) -> float:
    """Voltage margin to the nearer end of the window, V (negative: over the absolute maximum)."""
    lo, hi = pin_voltage_window(vdd_v)
    return min(hi - v_pin, v_pin - lo)


def clamp_limit_a(kind: str):
    """The current figure the sheet gives for a pin kind, A: for the analog inputs the 100 mA latch-up test figure of Note 3
    (not a continuous rating, LIMIT_TYPE); None where the sheet gives nothing (reported, not judged)."""
    return LTC2292[PIN_KIND_CLAMP_KEY[kind]][0]


def clamp_ok(kind: str, i_a: float):
    """True when the current is under the sheet's figure for the pin kind. For the analog inputs that figure is the latch-up
    test of Note 3, so True means "under the current the part was shown not to latch up at", not "inside a rating"."""
    lim = clamp_limit_a(kind)
    return None if lim is None else abs(i_a) <= lim


def table() -> list:
    """(limit, value, unit, source, status, type) rows."""
    rows = []
    for t, i in enumerate(POWER_ON_ORDER):
        rows.append(("power-on order %d" % (t + 1), i, "", "%s p.%d" % ORDER_SOURCE, "datasheet", LIMIT_TYPE["power_on_order"]))
    for rail, (lo, hi) in RAIL_RAMP_MS.items():
        rows.append(("ramp time to 90 %% %s" % rail, "%.1f to %.0f" % (lo, hi), "ms", "%s p.%d" % RAMP_SOURCE, "datasheet",
                     LIMIT_TYPE["ramp_ms"]))
    rows.append(("VCCO - VCCAUX above", VCCO_MINUS_VCCAUX_V, "V", "%s p.8" % AMD, "datasheet", LIMIT_TYPE["vcco_minus_vccaux_v"]))
    for tj, ms in TVCCO2VCCAUX_MS:
        rows.append(("  allowed time at Tj %.0f C" % tj, ms, "ms", "%s p.9" % AMD, "datasheet", LIMIT_TYPE["tvcco2vccaux_ms"]))
    for k, (v, ds, p, what) in LTC2292.items():
        rows.append((k, "open" if v is None else v, "", "%s p.%d" % (ds, p), "open" if v is None else "datasheet", LIMIT_TYPE[k]))
    return rows


if __name__ == "__main__":
    for r in table():
        print("%-34s %-14s %-3s %-46s %-9s %s" % r)
