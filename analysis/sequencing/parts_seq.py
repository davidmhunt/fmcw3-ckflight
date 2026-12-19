"""Datasheet constants of `analysis/sequencing/` (`brd-03`): start-up, enable, UVLO, supervisor and pin-rating figures, each with its manifest id and 1-indexed PDF page.

The family constants that other domains already verified (`_shared/parts/*`) are read from there by `inputs.py`; this file holds what the sequencing screen adds: the start and stop behaviour of the
regulators, the supervisor figures, the absolute maxima of the pins another rail can drive, and the FPGA's ramp and sequencing rules. `TABLE` is checked against the PDF pages by a test of this domain
(`tests/test_parts_seq.py`); a `curve` entry is digitised from a plot (`sim/digitise.py`), a `derived` entry is arithmetic on table entries.

Pages are the PDF's own (equal to the printed page for every sheet here, except where the entry says otherwise).
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const

# ---- TI LMR51420YFDDCR, the three bucks U17 to U19 (ti-lmr51420-datasheet) --------------------------------------------------------------------------------------------------------------------
LMR = "ti-lmr51420-datasheet"
LMR_UVLO_R_TYP_V = c("lmr_uvlo_rising_typ_v", 3.89, LMR, 5, "7.5 UVLO: VIN UVLO rising threshold, typ 3.89 V")
LMR_UVLO_R_MAX_V = c("lmr_uvlo_rising_max_v", 4.5, LMR, 5, "7.5 UVLO: VIN UVLO rising threshold, max 4.5 V")
LMR_UVLO_F_MIN_V = c("lmr_uvlo_falling_min_v", 3.35, LMR, 5, "7.5 UVLO: VIN UVLO falling threshold, min 3.35 V")
LMR_UVLO_F_TYP_V = c("lmr_uvlo_falling_typ_v", 3.58, LMR, 5, "7.5 UVLO: VIN UVLO falling threshold, typ 3.58 V")
LMR_TSS_MIN_S = c("lmr_tss_min_s", 3.2e-3, LMR, 5, "7.5 STARTUP: internal fixed soft-start time tSS, min 3.2 ms", source_kind="derived")
LMR_TSS_TYP_S = c("lmr_tss_typ_s", 4.0e-3, LMR, 5, "7.5 STARTUP: internal fixed soft-start time tSS, typ 4.0 ms", source_kind="derived")
LMR_TSS_MAX_S = c("lmr_tss_max_s", 5.4e-3, LMR, 5, "7.5 STARTUP: internal fixed soft-start time tSS, max 5.4 ms", source_kind="derived")
LMR_IHS_TYP_A = c("lmr_ihs_peak_typ_a", 3.5, LMR, 5, "7.5 OVERCURRENT: high-side peak current limit IHS_PK(OC), typ 3.5 A")
LMR_IHS_MIN_A = c("lmr_ihs_peak_min_a", 2.7, LMR, 5, "7.5 OVERCURRENT: high-side peak current limit IHS_PK(OC), min 2.7 A")
LMR_ILS_NEG_A = c("lmr_ils_neg_a", 1.0, LMR, 6, "7.5: ILS(NOC) low-side negative current limit, FPWM only, 1 A (the FPWM part sinks up to this from the output)")
LMR_HICCUP_S = c("lmr_hiccup_s", 135e-3, LMR, 14, "8.3.6: hiccup off time tHICCUP 135 ms typical", source_kind="derived")
LMR_RDSON_HS_OHM = c("lmr_rdson_hs_ohm", 0.12, LMR, 5, "7.5 RDSON(HS) high-side MOSFET on-resistance, TJ = 25 C, typ 0.12 ohm (input-to-output drop at low input voltage)")
LMR_EN_RISE_MAX_V = c("lmr_en_rising_max_v", 1.36, LMR, 5, "7.5 ENABLE: EN voltage rising threshold, max 1.36 V")

# ---- ST LD39200 (st-ld39200-datasheet; DS10079 Rev 3, page n of 29 = PDF page n) --------------------------------------------------------------------------------------------------------------
LD = "st-ld39200-datasheet"
LD_EN_LOW_MAX_V = c("ld_en_low_max_v", 0.5, LD, 7, "Table 5 (adjustable) VEN enable input logic low, 0.5 V max")
LD_EN_HIGH_MIN_V = c("ld_en_high_min_v", 1.2, LD, 7, "Table 5 (adjustable) VEN enable input logic high, 1.2 V min")
LD_ISC_TYP_A = c("ld_isc_typ_a", 3.5, LD, 7, "Table 5 ISC short-circuit current, VOUT = 0 V, typ 3.5 A (no min or max)")
LD_PG_RISE = c("ld_pg_rising_fraction", 0.92, LD, 7, "Table 5 PG power-good threshold rising edge 0.92 x VOUT")
LD_PG_FALL = c("ld_pg_falling_fraction", 0.80, LD, 7, "Table 5 PG power-good threshold falling edge 0.8 x VOUT")
LD_PG_VOL_V = c("ld_pg_vol_v", 0.4, LD, 7, "Table 5 PG output voltage low, Isink = 6 mA, max 0.4 V")
LD_PG_ISINK_A = c("ld_pg_isink_a", 6e-3, LD, 7, "Table 5 PG output voltage low, Isink = 6 mA")
LD_ADJ_ABS_MIN_V = c("ld_adj_abs_min_v", -0.3, LD, 5, "Table 3 VADJ adjustable voltage, absolute maximum -0.3 to 2 V")
LD_ADJ_ABS_MAX_V = c("ld_adj_abs_max_v", 2.0, LD, 5, "Table 3 VADJ adjustable voltage, absolute maximum -0.3 to 2 V")
LD_OUT_ABS_MIN_V = c("ld_out_abs_min_v", -0.3, LD, 5, "Table 3 VOUT / VSENSE output voltage, absolute maximum -0.3 to 7 V")
LD_VIN_OP_MIN_V = c("ld_vin_op_min_v", 1.25, LD, 7, "Table 5: enable thresholds are specified for 1.25 V < VIN < 6.0 V; the device is not specified below VIN = 1.25 V")
LD_SINK_OFF_UA = c("ld_sink_off_ua", 3.0, LD, 9, "6.5: with EN low and VOUT > 0 V a small current (few uA) is sunk from OUT; 3 uA taken as 'a few' (assumption A-SINK, no number on the sheet)", source_kind="derived")
LD_T90_FIG23_S = c("ld_t90_fig23_s", 172e-6, LD, 13, "Figure 23 Enable startup, no Cbyp (VIN 3.7 V, VOUT 3.3 V, IOUT 100 mA, 10 uF, 200 us/div): EN edge to 90 % of VOUT (digitised by sim/digitise.py, +-1 pixel = +-3 us)", source_kind="curve")
LD_T90_FIG24_S = c("ld_t90_fig24_s", 56.4e-3, LD, 13, "Figure 24 Enable startup, Cbyp = 470 nF (40 ms/div): EN edge to 90 % of VOUT, VOUT 3.3 V (digitised by sim/digitise.py, +-1 pixel = +-0.6 ms; the sheet does not state the resistor across which the 470 nF sits)", source_kind="curve")

# ---- TI TPS7A4901DGNR, U21 (ti-tps7a49-datasheet) --------------------------------------------------------------------------------------------------------------------------------------------------
TPS = "ti-tps7a49-datasheet"
TPS_EN_HIGH_MIN_V = c("tps7a49_en_high_min_v", 2.1, TPS, 6, "6.5 VEN(high) enable high-level voltage, min 2.1 V (the enable rising threshold is somewhere between VEN(low) max and this)")
TPS_EN_LOW_MAX_V = c("tps7a49_en_low_max_v", 0.4, TPS, 6, "6.5 VEN(low) enable low-level voltage, max 0.4 V")
TPS_TSS_MS_PER_NF = c("tps7a49_tss_ms_per_nf", 1.4, TPS, 12, "8.3.2 Equation 1: tSS (ms) = 1.4 x CNR/SS (nF)")
TPS_ILIM_TYP_A = c("tps7a49_ilim_typ_a", 0.309, TPS, 12, "8.3.1: the current limit is 309 mA typical")
TPS_OUT_IN_ABS_MAX_V = c("tps7a49_out_in_abs_max_v", 0.3, TPS, 5, "6.1 OUT pin to IN pin: -36 to 0.3 V absolute maximum")
TPS_FB_IN_ABS_MAX_V = c("tps7a49_fb_in_abs_max_v", 0.3, TPS, 5, "6.1 FB pin to IN pin: -36 to 0.3 V absolute maximum")
TPS_NRSS_IN_ABS_MAX_V = c("tps7a49_nrss_in_abs_max_v", 0.3, TPS, 5, "6.1 NR/SS pin to IN pin: -36 to 0.3 V absolute maximum")
TPS_ADJ_FB_ABS_MIN_V = c("tps7a49_fb_abs_min_v", -0.3, TPS, 5, "6.1 FB pin to GND pin: -0.3 to 2 V")
TPS_VIN_MIN_V = c("tps7a49_vin_min_v", 3.0, TPS, 5, "6.3 VIN input supply voltage min 3 V")

# ---- TI LP5907MFX-3.0, U20 and U39 (ti-lp5907-datasheet) -------------------------------------------------------------------------------------------------------------------------------------------
LP = "ti-lp5907-datasheet"
LP_VIN_MIN_V = c("lp5907_vin_min_v", 2.2, LP, 4, "5.3 Recommended Operating Conditions: VIN input supply voltage min 2.2 V (the electrical characteristics of 5.5 start at VIN = 2.2 V, p5)")
LP_VIH_V = c("lp5907_vih_v", 1.2, LP, 6, "5.5 VIH high input threshold, VEN rising until the output is enabled, min 1.2 V")
LP_VIL_V = c("lp5907_vil_v", 0.4, LP, 6, "5.5 VIL low input threshold, VEN falling until the output is disabled, max 0.4 V")
LP_TON_TYP_S = c("lp5907_ton_typ_s", 80e-6, LP, 6, "5.5 tON turn-on time, from VEN > VIH to VOUT = 95 % of VOUT(NOM), typ 80 us", source_kind="derived")
LP_TON_MAX_S = c("lp5907_ton_max_s", 150e-6, LP, 6, "5.5 tON turn-on time, max 150 us", source_kind="derived")
LP_OS_START = c("lp5907_overshoot_startup", 0.05, LP, 6, "5.5 overshoot on start-up, stated as a share of VOUT(NOM), max 5 % (verified by design)")
LP_OS_EN = c("lp5907_overshoot_en", 0.01, LP, 6, "5.5 overshoot on start-up with EN, share of VOUT(NOM), max 1 %, for VIN = VOUT + 1 V to 5.5 V, 0.7 uF < COUT < 10 uF (the board: VIN 3.8 V for VOUT 3.0 V, and COUT outside that range: outside the stated condition)")
LP_ISC_MIN_A = c("lp5907_isc_min_a", 0.25, LP, 5, "5.5 ISC short-circuit current limit, min 250 mA")
LP_OUT_IN_ABS_V = c("lp5907_out_over_in_abs_v", 0.3, LP, 4, "5.1 Absolute Maximum Ratings, note (2): abs max VOUT is the lesser of VIN + 0.3 V or 6 V (OUT above IN by at most 0.3 V)")
LP_RAD_OHM = c("lp5907_rad_ohm", 230.0, LP, 5, "5.5 RAD output automatic discharge 230 ohm, with VEN < VIL (output disabled)")

# ---- TI TPS3808G09DBVR (U50) and TPS3808G18DBVR (U51) (ti-tps3808-datasheet) ------------------------------------------------------------------------------------------------------------------------
SUP = "ti-tps3808-datasheet"
SUP_VIT_G09_V = c("tps3808_vit_g09_v", 0.84, SUP, 3, "Table 4-1: TPS3808G09 threshold voltage VIT 0.84 V")
SUP_VIT_G18_V = c("tps3808_vit_g18_v", 1.67, SUP, 3, "Table 4-1: TPS3808G18 threshold voltage VIT 1.67 V")
SUP_VIT_TOL = c("tps3808_vit_tol", 0.015, SUP, 6, "6.5 VIT negative-going input threshold accuracy, VIT <= 3.3 V, -1.5 % min / +1.5 % max (over TJ -40 to 125 C)")
SUP_VIT_TOL_85 = c("tps3808_vit_tol_85c", 0.0125, SUP, 6, "6.5 VIT negative-going input threshold accuracy, VIT <= 3.3 V, -40 C < TJ < 85 C row: -1.25 % min / +1.25 % max")
SUP_VHYS_MAX = c("tps3808_vhys_max", 0.025, SUP, 6, "6.5 VHYS hysteresis on VIT, fixed versions, 1 % typ / 2.5 % max of VIT")
SUP_VHYS_TYP = c("tps3808_vhys_typ", 0.01, SUP, 6, "6.5 VHYS hysteresis on VIT, fixed versions, 1 % typ")
SUP_TD_MIN_S = c("tps3808_td_min_s", 12e-3, SUP, 7, "6.6 td reset delay time, CT = open, min 12 ms (U50 and U51 leave CT open)", source_kind="derived")
SUP_TD_TYP_S = c("tps3808_td_typ_s", 20e-3, SUP, 7, "6.6 td reset delay time, CT = open, typ 20 ms", source_kind="derived")
SUP_TD_MAX_S = c("tps3808_td_max_s", 28e-3, SUP, 7, "6.6 td reset delay time, CT = open, max 28 ms", source_kind="derived")
SUP_VPOR_V = c("tps3808_vpor_v", 0.8, SUP, 6, "6.5 VPOR power-up reset voltage, the lowest supply voltage at which RESET becomes active, max 0.8 V")
SUP_VDD_MIN_V = c("tps3808_vdd_min_v", 1.7, SUP, 6, "6.5 VDD input supply range 1.7 V min (-40 to 125 C)")
SUP_SENSE_TW_S = c("tps3808_sense_tw_s", 20e-6, SUP, 7, "6.6 tw input pulse width to RESET, SENSE, 20 us typ (VIH = 1.05 VIT, VIL = 0.95 VIT)", source_kind="derived")
SUP_PD_S = c("tps3808_sense_to_reset_s", 20e-6, SUP, 7, "6.6 high-to-low RESET delay from SENSE, 20 us typ", source_kind="derived")
SUP_RESET_VOL_V = c("tps3808_reset_vol_v", 0.4, SUP, 6, "6.5 VOL low-level output voltage 0.4 V max, 1.8 V <= VDD <= 6.5 V, IOL = 1 mA")

# ---- AMD Artix-7 FPGA, DS181 (amd-ds181-artix7-datasheet) ------------------------------------------------------------------------------------------------------------------------------------------
FP = "amd-ds181-artix7-datasheet"
FP_RAMP_MIN_S = c("ds181_ramp_min_s", 0.2e-3, FP, 9, "Table 7 TVCCINT / TVCCO / TVCCAUX / TVCCBRAM ramp time GND to 90 %, min 0.2 ms", source_kind="derived")
FP_RAMP_MAX_S = c("ds181_ramp_max_s", 50e-3, FP, 9, "Table 7 ramp time GND to 90 %, max 50 ms")
FP_VCCO2AUX_V = c("ds181_vcco_vccaux_v", 2.625, FP, 8, "Power-On/Off sequencing: VCCO - VCCAUX must not exceed 2.625 V for longer than TVCCO2VCCAUX (3.3 V HR banks)")
FP_T_VCCO2AUX_85_S = c("ds181_t_vcco2vccaux_85c_s", 0.800, FP, 9, "Table 7 TVCCO2VCCAUX, TJ = 85 C, max 800 ms per power cycle")
FP_T_VCCO2AUX_100_S = c("ds181_t_vcco2vccaux_100c_s", 0.500, FP, 9, "Table 7 TVCCO2VCCAUX, TJ = 100 C, max 500 ms per power cycle")
FP_T_VCCO2AUX_125_S = c("ds181_t_vcco2vccaux_125c_s", 0.300, FP, 9, "Table 7 TVCCO2VCCAUX, TJ = 125 C, max 300 ms per power cycle")
FP_VCCINT_ABS_V = c("ds181_vccint_abs_max_v", 1.1, FP, 1, "Table 1 absolute maximum VCCINT -0.5 to 1.1 V (VCCBRAM the same)")
FP_VCCAUX_ABS_V = c("ds181_vccaux_abs_max_v", 2.0, FP, 1, "Table 1 absolute maximum VCCAUX -0.5 to 2.0 V")
FP_VCCO_ABS_V = c("ds181_vcco_abs_max_v", 3.6, FP, 1, "Table 1 absolute maximum VCCO for HR I/O banks -0.5 to 3.6 V")
FP_IO_ABS_MIN_V = c("ds181_io_abs_min_v", -0.4, FP, 1, "Table 1 VIN I/O input voltage, absolute maximum -0.4 V to VCCO + 0.55 V")
FP_IO_ABS_OVER_V = c("ds181_io_abs_over_v", 0.55, FP, 1, "Table 1 VIN I/O input voltage, absolute maximum -0.4 V to VCCO + 0.55 V")
FP_VDRINT_V = c("ds181_vdrint_v", 0.75, FP, 3, "Table 3 VDRINT data retention VCCINT voltage, below which configuration data might be lost, min 0.75 V")
FP_VDRI_V = c("ds181_vdri_v", 1.5, FP, 3, "Table 3 VDRI data retention VCCAUX voltage, below which configuration data might be lost, min 1.5 V")
FP_IIN_MA = c("ds181_iin_ma", 10.0, FP, 2, "Table 2 recommended operating conditions IIN: maximum current through any pin in a powered or unpowered bank when forward biasing the clamp diode, 10 mA")
FP_VIN_OVER_REC_V = c("ds181_vin_over_rec_v", 0.20, FP, 2, "Table 2 VIN I/O input voltage recommended operating: -0.20 V to VCCO + 0.20 V")
FP_TJ_C_MAX_C = c("ds181_tj_commercial_max_c", 85.0, FP, 3, "Table 2 junction temperature operating range for commercial (C) devices, 0 to 85 C (U30 is the -1FTG256C)")
FP_TPOR_MIN_S = c("ds181_tpor_min_s", 10e-3, FP, 58, "Table 66 TPOR power-on reset, 10 ms min (both ramp-rate rows)", source_kind="derived")
FP_TPOR_MAX_1MS_S = c("ds181_tpor_max_1ms_s", 35e-3, FP, 58, "Table 66 TPOR power-on reset for a 1 ms ramp rate time, 35 ms max (10/35 ms Min/Max)", source_kind="derived")
FP_TPOR_MAX_50MS_S = c("ds181_tpor_max_50ms_s", 50e-3, FP, 58, "Table 66 TPOR power-on reset for a 50 ms ramp rate time, 50 ms max (10/50 ms Min/Max)", source_kind="derived")

# ---- other pins another rail can drive --------------------------------------------------------------------------------------------------------------------------------------------------------------
ADF = "adi-adf4158-datasheet"
ADF_IO_OVER_V = c("adf4158_io_abs_over_v", 0.3, ADF, 7, "Table 4 digital I/O voltage to GND and REFIN, RFIN to GND: -0.3 V to VDD + 0.3 V")
ADF_IO_ABS_MIN_V = c("adf4158_io_abs_min_v", -0.3, ADF, 7, "Table 4 digital I/O voltage to GND: -0.3 V to VDD + 0.3 V")
ADF_VP_VDD_MIN_V = c("adf4158_vp_vdd_min_v", -0.3, ADF, 7, "Table 4 VP to VDD: -0.3 V to +5.8 V")
ADF_VP_VDD_MAX_V = c("adf4158_vp_vdd_max_v", 5.8, ADF, 7, "Table 4 VP to VDD: -0.3 V to +5.8 V")

ADC = "adi-ltc2293-2292-2291-datasheet"
ADC_IN_OVER_V = c("ltc2292_in_abs_over_v", 0.3, ADC, 2, "Absolute Maximum Ratings: Analog Input Voltage (Note 3) and Digital Input Voltage -0.3 V to (VDD + 0.3 V)")
ADC_IN_ABS_MIN_V = c("ltc2292_in_abs_min_v", -0.3, ADC, 2, "Absolute Maximum Ratings: Analog Input Voltage (Note 3) and Digital Input Voltage -0.3 V to (VDD + 0.3 V)")
ADC_LATCHUP_MA = c("ltc2292_latchup_ma", 100.0, ADC, 5, "Note 3: clamped by internal diodes; the product can handle input currents of greater than 100 mA below GND or above VDD without latchup (a latch-up figure, not a continuous clamp rating)")
ADC_VDD_ABS_V = c("ltc2292_vdd_abs_max_v", 4.0, ADC, 2, "Absolute Maximum Ratings: supply voltage VDD 4 V (the table is headed OVDD = VDD)")
ADC_OVDD_MIN_V = c("ltc2292_ovdd_min_v", 0.5, ADC, 5, "Power Requirements: OVDD output supply voltage, min 0.5 V (recommended operating, the sheet's Note 9)")

TLV = "ti-tlv172-datasheet"
TLV_IN_OVER_V = c("tlv172_in_abs_over_v", 0.5, TLV, 7, "7.1 signal input pin, common-mode: (V-) - 0.5 V to (V+) + 0.5 V", symbol="Common-mode")
TLV_IN_CLAMP_MA = c("tlv172_in_clamp_ma", 10.0, TLV, 7, "7.1 signal input pin current -10 to 10 mA; transient conditions beyond the voltage rating must be current limited to 10 mA")

VCO = "adi-hmc431lp4-datasheet"
VCO_VTUNE_MAX_V = c("hmc431_vtune_abs_max_v", 11.0, VCO, 3, "Absolute Maximum Ratings: Vtune 0 to +11 V")

PAQ = "qorvo-qpa9501-datasheet"          # U14 is QPA9501TR13 (netlist MPN); the upstream design used the TQP5525
PA_EN_HIGH_MIN_V = c("qpa9501_pa_en_high_min_v", 1.8, PAQ, 2, "Electrical Specifications, PA Enable Voltage: input voltage for high state min +1.8 V, typ +3.0 V, max VCC1")
PA_EN_LOW_MAX_V = c("qpa9501_pa_en_low_max_v", 0.45, PAQ, 2, "Electrical Specifications, PA Enable Voltage: input voltage for low state max +0.45 V")
PA_EN_I_MAX_A = c("qpa9501_pa_en_i_max_a", 100e-6, PAQ, 2, "Electrical Specifications: PA Enable Current max 100 uA")
PA_DEVICE_ABS_V = c("qpa9501_device_abs_v", 6.0, PAQ, 2, "Absolute Maximum Ratings: Device Voltage +6.0 V (one figure for the device; no per-pin rating for PA_EN)")
PA_VCC_MIN_V = c("qpa9501_vcc_min_v", 3.15, PAQ, 2, "Recommended Operating Conditions: VCC1, VCC2, VCC3 min +3.15 V (typ +5, max +5.5 V)")
PA_DET_NOISE_MAX_V = c("qpa9501_det_no_rf_max_v", 0.40, PAQ, 2, "Electrical Specifications, Detector Voltage with no RF: min +0.25, typ +0.35, max +0.40 V")
PA_TD_MIN_S = c("qpa9501_td_min_s", 1e-6, PAQ, 3, "Timing Diagram p3: Td >= 1 us between the steps of the RF/DC power on/off sequence", source_kind="derived")
PA_SEQ_RULE = ("qorvo-qpa9501-datasheet p3 Timing Diagram, RF/DC Power On/Off Sequence: 'Apply VCC prior to turning on or pulsing PA enable. Turn off PA enable prior to turning off VCC. "
               "Turn on PA enable prior to applying RF signal. Turn off RF signal prior to turning off PA enable.' (Td >= 1 us between steps)")

MIX = "adi-adl5802-datasheet"
MIX_ENBL_ABS_V = c("adl5802_enbl_abs_v", 5.5, MIX, 5, "Table 2 absolute maximum: VSET, ENBL 5.5 V")

FT = "ftdi-ft2232h-datasheet"
FT_CBUS_ABS_MIN_V = c("ft2232h_cbus_abs_min_v", -0.3, FT, 47, "Table 5.1 DC input voltage, high-impedance bidirectional (CBUS and DBUS powered from VCCIO): -0.3 to +5.8 V")
FT_CBUS_ABS_MAX_V = c("ft2232h_cbus_abs_max_v", 5.8, FT, 47, "Table 5.1 DC input voltage, high-impedance bidirectional (CBUS and DBUS powered from VCCIO): -0.3 to +5.8 V")
FT_OTHER_OVER_V = c("ft2232h_other_in_over_v", 0.5, FT, 47, "Table 5.1 DC input voltage, all other inputs: -0.5 V to VCCIO + 0.5 V")
FT_OUT_I_MA = c("ft2232h_out_i_ma", 16.0, FT, 47, "Table 5.1 DC output current, outputs, 16 mA")
FT_VCCIO_ABS_V = c("ft2232h_vccio_abs_v", 4.0, FT, 47, "Table 5.1 VCCIO IO voltage, absolute maximum -0.3 to +4.0 V")
FT_DM_ABS_MAX_V = c("ft2232h_dm_abs_max_v", 3.63, FT, 47, "Table 5.1 DC input voltage USBDP and USBDM, absolute maximum -0.5 to +3.63 V (no condition on the supply is stated)")
FT_VCCIO_MIN_V = c("ft2232h_vccio_min_v", 2.97, FT, 47, "Table 5.2 VCCIO operating supply voltage, min 2.97 V (cells are 5 V tolerant)")
FT_VIH_MIN_V = c("ft2232h_vih_min_v", 2.00, FT, 48, "Table 5.3 Vih input high switching threshold, LVTTL, min 2.00 V (VCCIO = 3.3 V)")
FT_ICC1R_MA = c("ft2232h_icc1r_ma", 5.0, FT, 47, "Table 5.2 Icc1r core reset supply current, typ 5 mA, device in reset (VCORE = 1.8 V)")
FT_VPHY_MIN_V = c("ft2232h_vphy_min_v", 3.0, FT, 49, "Table 5.4 VPHY, VPLL PHY operating supply voltage, min 3.0 V")

LT = "adi-lt6232-datasheet"
LT_IN_I_MA = c("lt6232_in_current_ma", 40.0, LT, 2, "Absolute Maximum Ratings: input current (Note 2) +-40 mA")
