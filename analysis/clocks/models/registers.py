"""CLK-02: the ADF4158 register words of each chirp, decoded against the datasheet (U1).

The words are the ones `spec/firmware/firmware_chirp_registers.csv` holds for the three chirps of `spec/chirp.yaml` at the as-built
40 MHz PFD (the main case), and the same chirps' words at the 20 MHz PFD (a special case: the rate commit fa60e8b had), made by `words()`
below, a Python copy of the firmware arithmetic (helloworld.c `ADF4158_Init` and `ADF4158_Configure_Sweep`, commit cb7f097) that
reproduces the CSV word for word at 40 MHz (a test checks it). No board was read back: every row says "as the code computes".

Each row of `analyse()` is one judgement: the field, the value, the datasheet limit or condition with its page, the status
(`pass`, `fail`, `flag` for what the sheet does not settle or another evaluation decides) and the basis. Datasheet page numbers are
1-indexed PDF pages of `datasheets/files/adi/adf4158.pdf` (Rev. I); `TABLE` registers every constant so a test compares it with the page.
Nothing here is imported from a sibling domain.
"""
from __future__ import annotations

import csv
import math
import pathlib
import sys
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import analysis_kit as AK  # noqa: E402
from analysis._shared import netlist as NL  # noqa: E402

SHEET = "adi-adf4158-datasheet"
TABLE = AK.Constants()
c = TABLE.const

# ------------------------------------------------------------------------------------------------ datasheet constants
PFD_MAX_MHZ = c("pfd_max_mhz", 32.0, SHEET, 4, "Phase Detector Frequency, maximum 32 MHz", symbol="Phase Detector Frequency")
REFIN_MIN_MHZ = c("refin_min_mhz", 10.0, SHEET, 4, "REFIN Input Frequency, minimum 10 MHz", symbol="REFIN Input Frequency")
REFIN_MAX_MHZ = c("refin_max_mhz", 260.0, SHEET, 4, "REFIN Input Frequency, maximum 260 MHz", symbol="REFIN Input Frequency")
RFIN_MAX_GHZ = c("rfin_max_ghz", 6.1, SHEET, 4, "RF Input Frequency (RFIN), maximum 6.1 GHz", symbol="RF Input Frequency")
RFIN_MIN_GHZ = c("rfin_min_ghz", 0.5, SHEET, 4, "RF Input Frequency (RFIN), minimum 0.5 GHz", symbol="RF Input Frequency")
RSET_MIN_KOHM = c("rset_min_kohm", 2.7, SHEET, 4, "RSET Range, minimum 2.7 kOhm", symbol="RSET Range")
RSET_MAX_KOHM = c("rset_max_kohm", 10.0, SHEET, 4, "RSET Range, maximum 10 kOhm", symbol="RSET Range")
ICP_HIGH_MA = c("icp_high_ma", 5.0, SHEET, 4, "ICP Sink/Source high value 5 mA with RSET = 5.1 kOhm", symbol="ICP Sink/Source")
ICP_ACC_PCT = c("icp_accuracy_pct", 2.5, SHEET, 4, "ICP absolute accuracy 2.5 % with RSET = 5.1 kOhm", symbol="Absolute Accuracy")
ICP_K = c("icp_k_v", 25.5, SHEET, 8, "ICPmax = 25.5 / RSET (pin 23 RSET description; the equation does not extract as text, so it is checked by 25.5 / 5.1 k = 5 mA, the p4 high value, in a test)", source_kind="derived", symbol="RSET")
NMIN_89 = c("nmin_prescaler_89", 75, SHEET, 17, "Prescaler 8/9: NMIN = 75", symbol="NMIN")
CSR_DUTY_LO = c("csr_duty_min_pct", 45.0, SHEET, 26, "Cycle slip reduction needs 45% to 55% duty cycle at the PFD", symbol="duty cycle")
CSR_DUTY_HI = c("csr_duty_max_pct", 55.0, SHEET, 26, "Cycle slip reduction needs 45% to 55% duty cycle at the PFD", symbol="duty cycle")
STEPS_MAX = c("steps_max", 1048575, SHEET, 23, "20-bit step word, largest value 1048575", symbol="STEP")
DEV_MAX = c("dev_word_max", 32767, SHEET, 22, "16-bit deviation word, largest positive value 32,767", symbol="DEVIATION")
DEV_OFFSET_MAX = c("dev_offset_max", 9, SHEET, 22, "4-bit deviation offset word table runs 0 to 9", symbol="DEV OFFSET")
CLK_MAX = c("clk_divider_max", 4095, SHEET, 18, "12-bit CLK1 divider, largest value 4095", symbol="CLK1")
DELAY_WORD_MAX = c("delay_word_max", 4095, SHEET, 24, "12-bit delay start word, largest value 4095", symbol="DELAY")
INT_STEP_MAX = c("int_excursion_max", 256, SHEET, 27, "The INT value cannot be incremented by more than 2^8 = 256 from its starting value", symbol="INT value")
R_MAX = c("r_counter_max", 32, SHEET, 18, "5-bit R-counter, division ratios 1 to 32", symbol="R-COUNTER")
ICP_STEP_UA = c("icp_lsb_ua", 312.5, SHEET, 4, "ICP low value 312.5 uA with RSET = 5.1 kOhm; code n gives (n + 1) times this", symbol="Low Value")

FIRMWARE_COMMIT = "cb7f097"
BASIS = ("The words are what the firmware code computes (a Python copy of `ADF4158_Init` and `ADF4158_Configure_Sweep`, commit "
         f"{FIRMWARE_COMMIT}; the CSV for 40 MHz). No board was read back.")

# ------------------------------------------------------------------------------------------------ inputs
CHIRP_YAML = ROOT / "spec" / "chirp.yaml"
CSV_PATH = ROOT / "spec" / "firmware" / "firmware_chirp_registers.csv"
REGS = ("R7", "R6", "R5", "R4", "R3", "R2", "R1", "R0")        # the firmware's write order


def load_chirps() -> dict[str, Any]:
    return yaml.safe_load(CHIRP_YAML.read_text())


def load_csv() -> dict[str, dict[str, str]]:
    with CSV_PATH.open() as fh:
        return {r["chirp"]: r for r in csv.DictReader(fh)}


def csv_words(row: dict[str, str]) -> dict[str, int]:
    return {r: int(row[r], 16) for r in REGS}


def _f32(x: float) -> float:
    import numpy as np
    return float(np.float32(x))


def words(start_hz: float, bw_hz: float, ramp_s: float, delay_s: float, ref_hz: float = 40e6, r_counter: int = 1,
          cp_code: int = 14) -> dict[str, Any]:
    """The firmware arithmetic: the register words, with the intermediate numbers. FREQ_PFD there is FREQ_REF / R; the ramp and delay
    times are 32 bit floats there (helloworld.c lines 376-377); the CLK1 rounding and the DEV offset search are copied."""
    pfd = ref_hz / r_counter
    fres = pfd / (1 << 25)
    ramp = _f32(_f32(round(ramp_s * 1e6)) / _f32(1e6))
    delay = _f32(_f32(round(delay_s * 1e6)) / _f32(1e6))
    n_frac = start_hz / pfd
    n = int(n_frac)
    frac_msb = int((n_frac - n) * (1 << 12))
    frac_lsb = int((((n_frac - n) * (1 << 12)) - frac_msb) * (1 << 13))
    delay_counts = max(1, int(round(delay * pfd)))
    if delay_counts <= 4095:
        clk1, delay_word = 1, delay_counts
    else:
        clk1 = min(4095, max(1, (delay_counts + 4094) // 4095))
        delay_word = min(4095, max(1, delay_counts // clk1))
    timer = clk1 / pfd
    steps = min(1048575, max(1, int(round(ramp / timer))))
    fdev = bw_hz / steps
    ratio = fdev / (fres * (1 << 15))
    dev_offset = min(15, max(0, int(math.ceil(math.log2(ratio))) if ratio > 1.0 else 0))
    dev = min(65535, max(1, int(round(fdev / (fres * (1 << dev_offset))))))
    w = {
        "R7": (1 << 18) | (1 << 17) | (1 << 16) | (1 << 15) | (delay_word << 3) | 7,
        "R6": (steps << 3) | 6,
        "R5": (dev_offset << 19) | (dev << 3) | 5,
        "R4": (3 << 21) | (3 << 19) | (1 << 7) | 4,
        "R3": (1 << 6) | 3,
        "R2": (1 << 28) | (cp_code << 24) | (1 << 22) | (r_counter << 15) | (clk1 << 3) | 2,
        "R1": (frac_lsb << 15) | 1,
        "R0": (1 << 31) | (15 << 27) | (n << 15) | (frac_msb << 3),
    }
    return dict(pfd_hz=pfd, n=n, frac_msb=frac_msb, frac_lsb=frac_lsb, clk1=clk1, delay_word=delay_word, steps=steps,
                dev_offset=dev_offset, dev=dev, words=w)


# ------------------------------------------------------------------------------------------------ decode
def _b(w: int, hi: int, lo: int | None = None) -> int:
    lo = hi if lo is None else lo
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


# bits the sheet defines per register (Figures 23 to 30); a set bit outside them is a reserved bit set (p15-p24)
_DEFINED = {
    "R0": (1 << 32) - 1,
    "R1": ((1 << 13) - 1) << 15 | 0b111,
    "R2": (1 << 28) | (0xF << 24) | (1 << 22) | (1 << 21) | (1 << 20) | (0x1F << 15) | (0xFFF << 3) | 0b111,
    "R3": (1 << 15) | (1 << 14) | (0b11 << 10) | (1 << 9) | (1 << 8) | (1 << 7) | (1 << 6) | (1 << 5) | (1 << 4) | (1 << 3) | 0b111,
    "R4": (1 << 31) | (0x1F << 26) | (0b11 << 23) | (0b11 << 21) | (0b11 << 19) | (0xFFF << 7) | 0b111,
    "R5": (1 << 30) - 1,
    "R6": (1 << 24) - 1,
    "R7": (1 << 19) - 1,
}
_CONTROL = {"R0": 0, "R1": 1, "R2": 2, "R3": 3, "R4": 4, "R5": 5, "R6": 6, "R7": 7}


def decode(w: dict[str, int], pfd_hz: float, ref_hz: float = 40e6) -> dict[str, Any]:
    """Every field of R0 to R7 and the numbers they give. `pfd_hz` is the case's PFD (the words do not carry the reference)."""
    f: dict[str, Any] = {}
    for r in REGS:
        f[f"{r}_control_ok"] = _b(w[r], 2, 0) == _CONTROL[r]
        f[f"{r}_reserved_clear"] = (w[r] & ~_DEFINED[r] & 0xFFFFFFFF) == 0
    r0, r1, r2, r3, r4, r5, r6, r7 = (w[k] for k in ("R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7"))
    f.update(ramp_on=_b(r0, 31), muxout=_b(r0, 30, 27), n=_b(r0, 26, 15), frac_msb=_b(r0, 14, 3), frac_lsb=_b(r1, 27, 15))
    f["frac"] = (f["frac_msb"] << 13) | f["frac_lsb"]
    f.update(csr=_b(r2, 28), cp_code=_b(r2, 27, 24), prescaler89=_b(r2, 22), rdiv2=_b(r2, 21), doubler=_b(r2, 20),
             r_counter=_b(r2, 19, 15), clk1=_b(r2, 14, 3))
    f.update(n_sel=_b(r3, 15), sd_reset_off=_b(r3, 14), ramp_mode=_b(r3, 11, 10), psk=_b(r3, 9), fsk=_b(r3, 8), ldp=_b(r3, 7),
             pd_positive=_b(r3, 6), power_down=_b(r3, 5), cp_three_state=_b(r3, 4), counter_reset=_b(r3, 3))
    f.update(le_sel=_b(r4, 31), sd_mode=_b(r4, 30, 26), neg_bleed=_b(r4, 24, 23), readback=_b(r4, 22, 21), clk_div_mode=_b(r4, 20, 19),
             clk2=_b(r4, 18, 7))
    dev = _b(r5, 18, 3)
    f.update(tx_ramp_clk=_b(r5, 29), par_ramp=_b(r5, 28), interrupt=_b(r5, 27, 26), fsk_ramp=_b(r5, 25), ramp2=_b(r5, 24),
             dev_sel=_b(r5, 23), dev_offset=_b(r5, 22, 19), dev_raw=dev, dev=dev - (1 << 16) if dev >= (1 << 15) else dev)
    f.update(step_sel=_b(r6, 23), steps=_b(r6, 22, 3))
    f.update(ramp_delay_fast_lock=_b(r7, 18), ramp_delay=_b(r7, 17), delay_clk_pfd_x_clk1=_b(r7, 16), delay_start_en=_b(r7, 15),
             delay_word=_b(r7, 14, 3))
    # what the words give (sheet equations 2, 4, 9, 10, 15 and the delay example, pages 25 to 29)
    fres = pfd_hz / (1 << 25)
    f["pfd_hz"] = pfd_hz
    f["reference_hz"] = ref_hz
    f["r_from_ref_hz"] = ref_hz * (1 + f["doubler"]) / (f["r_counter"] * (1 + f["rdiv2"]))
    f["start_hz"] = (f["n"] + f["frac"] / (1 << 25)) * pfd_hz
    f["timer_s"] = f["clk1"] * f["clk2"] / pfd_hz
    f["step_hz"] = f["dev"] * (1 << f["dev_offset"]) * fres
    f["sweep_hz"] = f["step_hz"] * f["steps"]
    f["stop_hz"] = f["start_hz"] + f["sweep_hz"]
    f["ramp_s"] = f["steps"] * f["timer_s"]
    f["delay_s"] = f["delay_word"] * (f["clk1"] if f["delay_clk_pfd_x_clk1"] else 1) / pfd_hz
    f["int_excursion"] = int(math.floor(f["stop_hz"] / pfd_hz)) - f["n"]
    f["sd_offset_hz"] = pfd_hz / (1 << 26)
    return f


def icp(code: int, rset_ohm: float) -> float:
    """Charge-pump current in amperes: (code + 1) steps of ICPmax / 16, ICPmax = 25.5 / RSET (sheet p8, Figure 25 p18)."""
    return (code + 1) * ICP_K / rset_ohm / 16.0


def rset_ohm() -> float:
    """RSET of U1: the value of R1 in the netlist (R1 sits between U1 pin 23 RSET and GND)."""
    nl = NL.read()
    assert nl.net("U1", "23") == nl.net("R1", "1") and nl.net("R1", "2") == "GND"
    return nl.r("R1")


# ------------------------------------------------------------------------------------------------ judgement
def _row(case: str, key: str, name: str, value: Any, unit: str, limit: str, page: int | None, status: str, note: str) -> dict:
    return dict(case=case, id=key, field=name, value=value, unit=unit, limit=limit, page=page, status=status, note=note)


def judge(case: str, chirp: dict, f: dict, rset: float) -> list[dict]:
    """The rows of one case (a chirp at a PFD) from the decoded fields."""
    pf = f["pfd_hz"] / 1e6
    special = "20 MHz special" if abs(pf - 20.0) < 1e-9 else "40 MHz as built"
    rows: list[dict] = []
    add = lambda *a: rows.append(_row(case, *a))  # noqa: E731
    # ---- PFD, reference, R
    add("pfd", "PFD frequency", pf, "MHz", f"<= {PFD_MAX_MHZ:g} MHz (Table 1, p4; p25: 'the PFD cannot be operated above 32 MHz')", 4,
        "fail" if pf > PFD_MAX_MHZ else "pass",
        f"{special}: {pf - PFD_MAX_MHZ:+.1f} MHz against the limit ({pf / PFD_MAX_MHZ * 100:.0f} % of it)")
    add("refin", "REFIN frequency", f["reference_hz"] / 1e6, "MHz", f"{REFIN_MIN_MHZ:g} to {REFIN_MAX_MHZ:g} MHz, doubler off (p4)", 4,
        "pass" if REFIN_MIN_MHZ <= f["reference_hz"] / 1e6 <= REFIN_MAX_MHZ and not f["doubler"] else "fail",
        "reference doubler bit R2 DB20 = %d; its 16 MHz limit does not apply while it is off" % f["doubler"])
    add("rcounter", "R counter, RDIV2, doubler", f"R={f['r_counter']}, RDIV2={f['rdiv2']}, D={f['doubler']}", "", f"R 1 to {R_MAX} (p18)", 18,
        "pass" if 1 <= f["r_counter"] <= R_MAX and abs(f["r_from_ref_hz"] - f["pfd_hz"]) < 1 else "fail",
        f"fPFD = REFIN x (1 + D) / (R x (1 + T)) = {f['r_from_ref_hz'] / 1e6:g} MHz (eq. 5, p25)")
    # ---- N and the RF range
    add("nmin", "INT against NMIN, prescaler 8/9", f["n"], "", f"INT >= {NMIN_89} with P = 8/9 (p17); P = 4/5 only below 3 GHz", 17,
        "pass" if f["prescaler89"] and f["n"] >= NMIN_89 else "fail",
        f"R2 DB22 = {f['prescaler89']} (8/9); the output is {f['start_hz'] / 1e9:.3f} GHz, above the 3 GHz that P = 4/5 allows")
    add("frac", "FRAC (R0 MSB, R1 LSB)", f["frac"], "", "FRAC = 0 puts the output on an integer multiple of the PFD (eq. 4, p25)", 25,
        "flag" if f["frac"] == 0 else "pass",
        "the start is an integer multiple of the PFD: every chirp starts on an integer-boundary spur position (CLK-07 positions them)")
    add("rf_start", "RF start frequency from N and FRAC", f["start_hz"] / 1e9, "GHz",
        f"= {chirp['start_ghz']['value']:g} GHz requested; RFIN {RFIN_MIN_GHZ:g} to {RFIN_MAX_GHZ:g} GHz (p4)", 4,
        "pass" if abs(f["start_hz"] / 1e9 - chirp["start_ghz"]["value"]) < 1e-6 and RFIN_MIN_GHZ <= f["start_hz"] / 1e9 <= RFIN_MAX_GHZ else "fail",
        "RFIN is taken to see the VCO frequency (the coupler loss is not in this step)")
    margin = RFIN_MAX_GHZ - f["stop_hz"] / 1e9
    add("rf_stop", "RF stop frequency", f["stop_hz"] / 1e9, "GHz", f"<= {RFIN_MAX_GHZ:g} GHz (RFIN, p4)", 4,
        "pass" if margin >= 0 else "fail", f"{margin * 1000:.0f} MHz below the RFIN limit at the end of the ramp")
    add("int_excursion", "INT excursion over the ramp", f["int_excursion"], "", f"<= {INT_STEP_MAX} (p27)", 27,
        "pass" if f["int_excursion"] <= INT_STEP_MAX else "fail", f"{f['sweep_hz'] / f['pfd_hz']:.1f} PFD periods of sweep")
    # ---- ramp words
    bw_ppm = (f["sweep_hz"] / (chirp["bandwidth_mhz"]["value"] * 1e6) - 1) * 1e6
    add("bandwidth", "Sweep from the words", f["sweep_hz"] / 1e6, "MHz", f"= {chirp['bandwidth_mhz']['value']:g} MHz requested", 27,
        "pass" if abs(bw_ppm) < 1000 else "flag", f"DEV and the step count are rounded: {bw_ppm:+.0f} ppm of the request")
    add("dev", "DEV word and offset", f"{f['dev']} x 2^{f['dev_offset']}", "", f"DEV <= {DEV_MAX} (signed 16 bit), offset <= {DEV_OFFSET_MAX} (p22)", 22,
        "pass" if 0 < f["dev"] <= DEV_MAX and f["dev_offset"] <= DEV_OFFSET_MAX else "fail",
        f"step {f['step_hz']:.1f} Hz; resolution of the step {pfd_res(f):.3f} Hz")
    add("steps", "Step word", f["steps"], "", f"1 to {STEPS_MAX} (p23)", 23, "pass" if 0 < f["steps"] <= STEPS_MAX else "fail",
        f"ramp = steps x CLK1 x CLK2 / fPFD = {f['ramp_s'] * 1e6:.3f} us against {chirp['ramp_us']['value']:g} us requested (eq. 10, p27)")
    add("timer", "Step time CLK1 x CLK2 / fPFD", f["timer_s"] * 1e9, "ns", f"CLK1, CLK2 <= {CLK_MAX} (p18, p21)", 21,
        "pass" if 0 < f["clk1"] <= CLK_MAX and 0 < f["clk2"] <= CLK_MAX else "fail", f"CLK1 = {f['clk1']}, CLK2 = {f['clk2']}")
    add("delay", "Ramp delay", f["delay_s"] * 1e6, "us", f"= {chirp['delay_us']['value']:g} us requested; word <= {DELAY_WORD_MAX} (p24)", 24,
        "pass" if abs(f["delay_s"] * 1e6 - chirp["delay_us"]["value"]) < 1e-6 and f["delay_word"] <= DELAY_WORD_MAX else "fail",
        f"delay = tPFD x CLK1 x word = {f['delay_word']} periods (worked example, p29); delay word limit p24; delay enable R7 DB15 = {f['delay_start_en']}")
    add("ramp_mode", "Ramp mode R3 DB[11:10]", f["ramp_mode"], "", "00 continuous sawtooth, 01 triangular (p20)", 20,
        "pass" if f["ramp_mode"] == 0 and chirp["waveform"]["value"] == "sawtooth" else "fail", "the chirp is a sawtooth; ramp on = R0 DB31 = %d" % f["ramp_on"])
    # ---- cycle slip reduction
    add("csr_enabled", "Cycle slip reduction R2 DB28", f["csr"], "", "1 enables it (p18)", 18, "pass" if f["csr"] else "flag", "enabled")
    add("csr_polarity", "CSR condition 1: phase-detector polarity positive", f["pd_positive"], "", "R3 DB6 = 1 (p17, p26)", 17,
        "pass" if f["pd_positive"] else "fail", "the bit is set; whether positive is the right sign for the VCO behind U7 is CLK-01's")
    add("csr_icp", "CSR condition 2: charge-pump current at a minimum", f["cp_code"], "code",
        "'the charge pump current setting must be set to a minimum' (p17, p26); the sheet gives no number", 17,
        "fail" if f["cp_code"] != 0 else "pass",
        f"code {f['cp_code']} is not the smallest code (0): {icp(f['cp_code'], rset) * 1e3:.2f} mA against {icp(0, rset) * 1e3:.2f} mA; "
        "failed as the sheet words it; how much current still lets CSR work the sheet does not say")
    duty = ("a 40 MHz clipped sine through U6 CLK1 and R16: duty not known (CLK-05)" if f["r_counter"] == 1 else
            "R = 2 without the divide-by-2 bit; the sheet's way to a 50 % duty is RDIV2 (p26), which is 0")
    add("csr_duty", "CSR condition 3: 45 % to 55 % duty at the PFD", None, "%", f"{CSR_DUTY_LO:g} to {CSR_DUTY_HI:g} % (p26)", 26, "flag", duty)
    # ---- charge pump
    i_set = icp(f["cp_code"], rset)
    i_max = ICP_K / rset
    add("icp", "Charge-pump current, code %d with RSET %.2f k" % (f["cp_code"], rset / 1e3), i_set * 1e3, "mA",
        f"RSET {RSET_MIN_KOHM:g} to {RSET_MAX_KOHM:g} kOhm (p4); ICP <= {ICP_HIGH_MA:g} mA", 4,
        "pass" if RSET_MIN_KOHM <= rset / 1e3 <= RSET_MAX_KOHM and i_max * 1e3 <= ICP_HIGH_MA else "fail",
        f"ICPmax = 25.5 / RSET = {i_max * 1e3:.3f} mA, so {i_set * 1e3:.3f} mA at code {f['cp_code']}; {i_set / icp(f['cp_code'], 5100.0) * 100 - 100:+.1f} % "
        f"against the 4.69 mA the firmware's comment assumes for 5.1 k; the sheet's +-{ICP_ACC_PCT:g} % holds for 5.1 k only (p4)")
    # ---- other function bits
    add("muxout", "MUXOUT R0 DB[30:27] and readback bits R4 DB[22:21]", f"{f['muxout']} / {f['readback']}", "",
        "R0 code 15 = readback to MUXOUT; R4 readback bits table lists 00 disabled and 10 enabled (p15, p21)", 21,
        "flag" if f["readback"] not in (0, 2) else "pass",
        f"the code writes R4 readback = {f['readback']} (both bits set), a combination the sheet's table does not list; the FPGA reads the "
        "ramp status on MUXOUT, so the pin function is what the board needs, but the sheet does not state this code")
    add("neg_bleed", "Negative bleed current R4 DB[24:23]", f["neg_bleed"], "", "must be off while readback to MUXOUT is used (p21)", 21,
        "pass" if f["neg_bleed"] == 0 else "fail", "off; the dead-zone spur benefit of the bleed is not used (CLK-07)")
    add("rdf", "Ramp delay fast lock R7 DB18 with clock divider mode R4 DB[20:19]", f"{f['ramp_delay_fast_lock']} / {f['clk_div_mode']}", "",
        "R7 DB18 (p24); fast lock needs R4 mode 01 and the SW1 network; 'fast lock does not work in ramp mode' (p32)", 24, "flag" if f["ramp_delay_fast_lock"] else "pass",
        "R7 sets ramp delay fast lock while R4 selects the ramp divider (11), not the fast-lock divider; SW1 goes to R2 and C10 in the netlist. "
        "What the part does in the delay is not stated; the loop model (CLK-01) treats SW1 as open or closed")
    add("init_sequence", "Initialisation: R6 and R5 loaded twice", 1, "write", "R6 and R5 each with SEL = 0 and SEL = 1 (p25)", 25, "flag",
        "the firmware writes each of R7 to R0 once (docs/firmware-asbuilt.md section 4); the second words (STEP SEL 1, DEV SEL 1) matter only for a second ramp, "
        "which is off (R5 DB24 = %d)" % f["ramp2"])
    add("sd", "Sigma-delta modulator R4 DB[30:26] and reset R3 DB14", f"{f['sd_mode']} / reset on write={1 - f['sd_reset_off']}", "",
        "00000 normal; R3 DB14 = 0 resets it on every R0 write (p20, p21)", 21, "pass" if f["sd_mode"] == 0 else "flag",
        "normal operation; the offset of fPFD / 2^26 = %.2f Hz on the output is negligible" % f["sd_offset_hz"])
    reserved = [r for r in REGS if not (f[f"{r}_control_ok"] and f[f"{r}_reserved_clear"])]
    add("reserved", "Control bits and reserved bits of R0 to R7", "all clear" if not reserved else ",".join(reserved), "",
        "control bits DB[2:0] = register number, reserved bits 0 (p13 to p24)", 13, "pass" if not reserved else "fail",
        "the words carry each register's own control bits" if not reserved else "a control or reserved bit differs from the sheet")
    return rows


def pfd_res(f: dict) -> float:
    return f["pfd_hz"] / (1 << 25) * (1 << f["dev_offset"])


# ------------------------------------------------------------------------------------------------ the analysis
def analyse() -> dict[str, Any]:
    """Every chirp at both PFD cases: words, decoded fields and judged rows."""
    spec = load_chirps()
    table = load_csv()
    rset = rset_ohm()
    out: dict[str, Any] = dict(basis=BASIS, firmware_commit=FIRMWARE_COMMIT, rset_ohm=rset, cases={}, rows=[])
    for pname, pcase in spec["pfd_cases"].items():
        ref = pcase["reference_mhz"]["value"] * 1e6
        r = int(pcase["r_counter"]["value"])
        for cname, chirp in spec["chirps"].items():
            w = words(chirp["start_ghz"]["value"] * 1e9, chirp["bandwidth_mhz"]["value"] * 1e6, chirp["ramp_us"]["value"] * 1e-6,
                      chirp["delay_us"]["value"] * 1e-6, ref, r)
            source = "firmware_chirp_registers.csv" if pname == "main" else "words() at R = 2 (not in the CSV)"
            if pname == "main":
                csv_w = csv_words(table[chirp["csv_row"]])
                assert csv_w == w["words"], f"{cname}: the CSV words differ from words()"
                use = csv_w
            else:
                use = w["words"]
            f = decode(use, ref / r, ref)
            case = f"{cname}@{pname}"
            rows = judge(case, chirp, f, rset)
            out["cases"][case] = dict(chirp=cname, pfd_case=pname, source=source, words={k: f"0x{v:08X}" for k, v in use.items()}, fields=f,
                                      pfd_status=spec["pfd_cases"][pname]["status"], rows=rows)
            out["rows"].extend(rows)
    return out


if __name__ == "__main__":
    res = analyse()
    for k, v in res["cases"].items():
        print(k, v["source"], v["words"])
        for r in v["rows"]:
            if r["status"] != "pass":
                print("   ", r["status"].upper(), r["id"], r["value"], r["note"][:100])
