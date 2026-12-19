"""PDF-verified digital I/O, configuration, USB, flash, LED, switch, and decoupling constants.

Every constant below is verified directly against `datasheets/files/` (1-indexed PDF pages; PLAN.md Rule 7).
Added for `analysis/digital_io/` (`brd-09`); auto-discovered by `analysis._shared.parts.ALL_TABLES`.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analysis_kit as AK  # noqa: E402

TABLE = AK.Constants()
c = TABLE.const

# ---------------------------------------------------------------------------- U30 XC7A100T-1FTG256I
DS181 = "amd-ds181-artix7-datasheet"
UG470 = "amd-ug470-7series-config"
UG483 = "amd-ug483-7series-pcb"

# DS181 Table 1 (p. 1) & Table 2 (pp. 2-3): HR I/O input limits & clamp current
U30_VIN_ABS_OV_V = c("u30_vin_abs_ov_v", 0.55, DS181, 1, "Table 1 Abs Max HR I/O VIN = VCCO + 0.55 V", symbol="VCCO")
U30_VIN_ABS_MIN_V = c("u30_vin_abs_min_v", -0.40, DS181, 1, "Table 1 Abs Max HR I/O VIN min = -0.40 V", symbol="VIN")
U30_VIN_REC_OV_V = c("u30_vin_rec_ov_v", 0.20, DS181, 2, "Table 2 Rec Op HR I/O VIN = VCCO + 0.20 V", symbol="VCCO")
U30_IIN_CLAMP_MAX_A = c("u30_iin_clamp_max_a", 0.010, DS181, 2, "Table 2 Rec Op IIN max clamp current per pin = 10 mA", symbol="IIN")

# DS181 Table 3 (p. 3): Pad pull-up current at VCCO = 3.3 V
U30_IRPU_3V3_MIN_A = c("u30_irpu_3v3_min_a", 90e-6, DS181, 3, "Table 3 IRPU pad pull-up min @ VCCO=3.3 V, VIN=0 V = 90 uA", symbol="IRPU")
U30_IRPU_3V3_MAX_A = c("u30_irpu_3v3_max_a", 330e-6, DS181, 3, "Table 3 IRPU pad pull-up max @ VCCO=3.3 V, VIN=0 V = 330 uA", symbol="IRPU")

# DS181 Table 8 (pp. 9-10): LVCMOS33 DC levels (HR banks)
U30_LVCMOS33_VIL_MAX_V = c("u30_lvcmos33_vil_max_v", 0.8, DS181, 9, "Table 8 LVCMOS33 VIL max = 0.8 V", symbol="LVCMOS33")
U30_LVCMOS33_VIH_MIN_V = c("u30_lvcmos33_vih_min_v", 2.000, DS181, 9, "Table 8 LVCMOS33 VIH min = 2.000 V", symbol="LVCMOS33")
U30_LVCMOS33_VIH_MAX_V = c("u30_lvcmos33_vih_max_v", 3.450, DS181, 9, "Table 8 LVCMOS33 VIH max = 3.450 V", symbol="LVCMOS33")
U30_LVCMOS33_VOL_MAX_V = c("u30_lvcmos33_vol_max_v", 0.400, DS181, 9, "Table 8 LVCMOS33 VOL max = 0.400 V", symbol="LVCMOS33")
U30_LVCMOS33_VOH_DROP_V = c("u30_lvcmos33_voh_drop_v", 0.400, DS181, 9, "Table 8 LVCMOS33 VOH min = VCCO - 0.400 V", symbol="LVCMOS33")
U30_LVCMOS33_DRIVE_DEF_MA = c("u30_lvcmos33_drive_def_ma", 12.0, UG470, 17, "UG470 p.17 dedicated config pins (DONE, D2) drive strength = 12 mA", symbol="12")
# SelectIO user pins (D6 at B12, PA_EN at T2): the LVCMOS33 default DRIVE is 12 mA (UG471 SelectIO Resources, LVCMOS drive-strength
# table; AMD DS181 Table 8 lists the 12 mA test current). spec/firmware/digital_io/pinout.xdc sets no DRIVE property on any pin, so the
# default applies. The UG471 PDF is not in datasheets/files and not in datasheets/manifest.yaml: typed source, not PDF-verified.
U30_SELECTIO_DRIVE_DEF_MA = 12.0
U30_SELECTIO_DRIVE_SOURCE = "UG471 (7 Series SelectIO Resources) LVCMOS33 default DRIVE = 12 mA; pdf not local (typed source); no DRIVE in pinout.xdc"

# DS181 Table 45 (p. 46), Table 21 (p. 23), Table 49 (p. 49): Input timing (-1 speed grade)
U30_TPSMMCMCC_NS = c("u30_tpsmmcmcc_ns", 3.36, DS181, 46, "Table 45 TPSMMCMCC setup w/ MMCM (XC7A100T -1) = 3.36 ns", symbol="TPSMMCMCC")
U30_TPHMMCMCC_NS = c("u30_tphmmcmcc_ns", -0.62, DS181, 46, "Table 45 TPHMMCMCC hold w/ MMCM (XC7A100T -1) = -0.62 ns", symbol="TPHMMCMCC")
U30_TIDOCK_NS = c("u30_tidock_ns", 0.01, DS181, 23, "Table 21 ILOGIC TIDOCK setup (-1) = 0.01 ns", symbol="TIDOCK")
U30_TIOCKD_NS = c("u30_tiockd_ns", 0.33, DS181, 23, "Table 21 ILOGIC TIOCKD hold (-1) = 0.33 ns", symbol="TIOCKD")
# DS181 IOB switching characteristics, LVCMOS33 (p. 17) vs SSTL15_S (p. 18): IOB pad-to-input delay TIOPI, -1 speed grade. Table 45 setup/hold is for SSTL15,
# so a LVCMOS33 data pin has TIOPI(LVCMOS33) - TIOPI(SSTL15_S) more input delay than the table (the clock pin, also LVCMOS33, would offset it).
U30_TIOPI_LVCMOS33_NS = c("u30_tiopi_lvcmos33_ns", 1.41, DS181, 17, "IOB input buffer delay TIOPI LVCMOS33 (-1) = 1.41 ns", symbol="LVCMOS33")
U30_TIOPI_SSTL15_NS = c("u30_tiopi_sstl15_ns", 0.75, DS181, 18, "IOB input buffer delay TIOPI SSTL15_S (-1) = 0.75 ns", symbol="SSTL15_S")
U30_TPKGSKEW_PS = c("u30_tpkgskew_ps", 120.0, DS181, 49, "Table 49 TPKGSKEW XC7A100T FTG256 = 120 ps", symbol="TPKGSKEW")

# DS181 Table 66 (p. 58): Master SPI CCLK startup
U30_FMCCK_START_MHZ = c("u30_fmcck_start_mhz", 3.00, DS181, 58, "Table 66 FMCCK_START default CCLK = 3.00 MHz typ", symbol="FMCCK_START")
U30_FMCCKTOL_PCT = c("u30_fmccktol_pct", 50.0, DS181, 58, "Table 66 FMCCKTOL tolerance = +-50%", symbol="FMCCKTOL")

# UG470: Configuration parameters
U30_BITSTREAM_BITS = c("u30_bitstream_bits", 30606304, UG470, 10, "Table 1-1 XC7A100T uncompressed bitstream = 30,606,304 bits (comma-formatted in PDF)", source_kind="derived", symbol="7A100T")
U30_PROGB_RPU_MAX_OHM = c("u30_progb_rpu_max_ohm", 4700.0, UG470, 21, "Table 2-4 PROGRAM_B pull-up <= 4.7 kOhm", symbol="PROGRAM_B")
U30_INITB_RPU_MAX_OHM = c("u30_initb_rpu_max_ohm", 4700.0, UG470, 21, "Table 2-4 INIT_B pull-up <= 4.7 kOhm", symbol="INIT_B")
U30_FCSB_RPU_MAX_OHM = c("u30_fcsb_rpu_max_ohm", 4700.0, UG470, 27, "Table 2-4 FCS_B pull-up <= 4.7 kOhm", symbol="FCS_B")
U30_DONE_INT_RPU_OHM = c("u30_done_int_rpu_ohm", 10000.0, UG470, 22, "Table 2-4 DONE internal pull-up ~10 kOhm", symbol="DONE")
U30_MODE_R_MAX_OHM = c("u30_mode_r_max_ohm", 1000.0, UG470, 20, "Table 2-4 M[2:0] tie resistor <= 1 kOhm", symbol="M[2:0]")
U30_PUDCB_R_MAX_OHM = c("u30_pudcb_r_max_ohm", 1000.0, UG470, 22, "Table 2-4 PUDC_B tie resistor <= 1 kOhm", symbol="PUDC_B")

# UG483 Table 2-2 (p. 15) & Note 3 (p. 16): XC7A100T FTG256 decoupling capacitor counts
UG483_VCCINT_330U = c("ug483_vccint_330u", 1, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCINT 330 uF = 1", symbol="FTG256")
UG483_VCCINT_4U7 = c("ug483_vccint_4u7", 6, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCINT 4.7 uF = 6", symbol="FTG256")
UG483_VCCINT_0U47 = c("ug483_vccint_0u47", 8, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCINT 0.47 uF = 8", symbol="FTG256")
UG483_VCCBRAM_100U = c("ug483_vccbram_100u", 1, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCBRAM 100 uF = 1", symbol="FTG256")
UG483_VCCBRAM_0U47 = c("ug483_vccbram_0u47", 2, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCBRAM 0.47 uF = 2", symbol="FTG256")
UG483_VCCAUX_47U = c("ug483_vccaux_47u", 1, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCAUX 47 uF = 1", symbol="FTG256")
UG483_VCCAUX_4U7 = c("ug483_vccaux_4u7", 2, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCAUX 4.7 uF = 2", symbol="FTG256")
UG483_VCCAUX_0U47 = c("ug483_vccaux_0u47", 3, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCAUX 0.47 uF = 3", symbol="FTG256")
UG483_VCCO0_47U = c("ug483_vcco0_47u", 1, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCO Bank 0 47 uF = 1", symbol="FTG256")
UG483_VCCO_PER_BANK_4U7 = c("ug483_vcco_per_bank_4u7", 2, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCO per bank 4.7 uF = 2", symbol="FTG256")
UG483_VCCO_PER_BANK_0U47 = c("ug483_vcco_per_bank_0u47", 4, UG483, 15, "Table 2-2 XC7A100T FTG256 VCCO per bank 0.47 uF = 4", symbol="FTG256")
UG483_VCCO_SHARED_47U = c("ug483_vcco_shared_47u", 1, UG483, 16, "Table 2-2 Note 3: one 47 uF (or 100 uF) per up to 4 shared VCCO banks", symbol="47")

# ---------------------------------------------------------------------------- U8 LTC2292IUP#PBF
LTC2292 = "adi-ltc2293-2292-2291-datasheet"
LTC2292_DIN_ABS_OV_V = c("ltc2292_din_abs_ov_v", 0.3, LTC2292, 2, "Abs Max Digital Input Voltage = VDD + 0.3 V", symbol="VDD")
LTC2292_VIH_MIN_V = c("ltc2292_vih_min_v", 2.0, LTC2292, 4, "Logic Inputs VIH min = 2 V (VDD=3 V)", symbol="VIH")
LTC2292_VIL_MAX_V = c("ltc2292_vil_max_v", 0.8, LTC2292, 4, "Logic Inputs VIL max = 0.8 V (VDD=3 V)", symbol="VIL")
LTC2292_VOH_MIN_3V_V = c("ltc2292_voh_min_3v_v", 2.7, LTC2292, 4, "Logic Outputs VOH min = 2.7 V (OVDD=3 V, IO=-200 uA)", symbol="VOH")
LTC2292_VOL_MAX_3V_V = c("ltc2292_vol_max_3v_v", 0.4, LTC2292, 4, "Logic Outputs VOL max = 0.4 V (OVDD=3 V, IO=1.6 mA)", symbol="VOL")
LTC2292_TD_MIN_NS = c("ltc2292_td_min_ns", 1.4, LTC2292, 5, "Timing Characteristics tD / tMD min = 1.4 ns (CL=5 pF)", symbol="tD")
LTC2292_TD_TYP_NS = c("ltc2292_td_typ_ns", 2.7, LTC2292, 5, "Timing Characteristics tD / tMD typ = 2.7 ns (CL=5 pF)", symbol="tD")
LTC2292_TD_MAX_NS = c("ltc2292_td_max_ns", 5.4, LTC2292, 5, "Timing Characteristics tD / tMD max = 5.4 ns (CL=5 pF)", symbol="tD")
# Note 3 (p.5, ">100 mA without latchup") is attached to the Analog Input Voltage row only, not to the Digital Input Voltage row
# (CLK/OE/SHDN/MUX/MODE), so it is not used for the digital inputs (IO1).

# ---------------------------------------------------------------------------- U1 ADF4158CCPZ-RL7
ADF4158 = "adi-adf4158-datasheet"
ADF4158_DIO_ABS_OV_V = c("adf4158_dio_abs_ov_v", 0.3, ADF4158, 7, "Table 4 Abs Max Digital I/O = VDD + 0.3 V", symbol="VDD")
ADF4158_VINH_MIN_V = c("adf4158_vinh_min_v", 1.4, ADF4158, 4, "Table 1 Logic Inputs VINH min = 1.4 V", symbol="VINH")
ADF4158_VINL_MAX_V = c("adf4158_vinl_max_v", 0.6, ADF4158, 4, "Table 1 Logic Inputs VINL max = 0.6 V", symbol="VINL")
ADF4158_VOH_DROP_V = c("adf4158_voh_drop_v", 0.4, ADF4158, 4, "Table 1 MUXOUT CMOS VOH min = VDD - 0.4 V", symbol="VOH")
ADF4158_VOL_MAX_V = c("adf4158_vol_max_v", 0.4, ADF4158, 4, "Table 1 MUXOUT VOL max = 0.4 V (IOL=500 uA)", symbol="VOL")
ADF4158_IDD_TYP_MA = c("adf4158_idd_typ_ma", 23.0, ADF4158, 4, "Table 1 IDD typ = 23 mA when CE=HIGH", symbol="IDD")
ADF4158_IDD_MAX_MA = c("adf4158_idd_max_ma", 32.0, ADF4158, 4, "Table 1 IDD max = 32 mA when CE=HIGH", symbol="IDD")

# ---------------------------------------------------------------------------- U29 ADL5802ACPZ-R7
ADL5802 = "adi-adl5802-datasheet"
ADL5802_ENBL_ABS_MAX_V = c("adl5802_enbl_abs_max_v", 5.5, ADL5802, 5, "Table 2 Abs Max VSET, ENBL = 5.5 V", symbol="ENBL")
ADL5802_IDIS_TYP_MA = c("adl5802_idis_typ_ma", 170.0, ADL5802, 3, "Table 1 Disable Current = 170 mA typ (ENBL pulled high)", symbol="170")

# ---------------------------------------------------------------------------- U14 QPA9501TR13 / TQP5525
QPA9501 = "qorvo-qpa9501-datasheet"
TQP5525 = "qorvo-tqp5525-datasheet"
QPA9501_PAEN_VIH_MIN_V = c("qpa9501_paen_vih_min_v", 1.8, QPA9501, 2, "Electrical Specs PA_EN VIH min = 1.8 V", symbol="PA_EN")
QPA9501_PAEN_VIL_MAX_V = c("qpa9501_paen_vil_max_v", 0.45, QPA9501, 2, "Electrical Specs PA_EN VIL max = 0.45 V", symbol="PA_EN")
QPA9501_PAEN_IEN_MAX_A = c("qpa9501_paen_ien_max_a", 100e-6, QPA9501, 2, "Electrical Specs PA Enable Current max = 100 uA", symbol="PA")
QPA9501_DET_NORF_MAX_V = c("qpa9501_det_norf_max_v", 0.40, QPA9501, 2, "Electrical Specs DET voltage No RF max = 0.40 V", symbol="0.40")
QPA9501_DET_CURVE_MAX_V = c("qpa9501_det_curve_max_v", 1.0, QPA9501, 5, "Vdet vs Output Power plot reaches about 1.0 V at the top of the range; the table (p.2) gives No RF 0.25/0.35/0.40 V and 0.68 V typ at 22 dBm with no maximum", source_kind="curve", symbol="Vdet")
TQP5525_DET_MAX_27P5_V = c("tqp5525_det_max_27p5_v", 1.20, TQP5525, 3, "Electrical Specs DET voltage at Pout=+27.5 dBm max = 1.20 V", symbol="1.20")

# ---------------------------------------------------------------------------- U6 PL133-37
PL133 = "microchip-pl133-37-datasheet"
PL133_VOH_MIN_V = c("pl133_voh_min_v", 2.4, PL133, 3, "DC Specs VOH min = 2.4 V (VDD=3.3 V, IOH=-12 mA)", symbol="VOH")
PL133_SKEW_PS = c("pl133_skew_ps", 250.0, PL133, 3, "Switching: Output to Output Skew 250 ps, all outputs equally loaded", symbol="Skew")
PL133_VOL_MAX_V = c("pl133_vol_max_v", 0.4, PL133, 3, "DC Specs VOL max = 0.4 V (VDD=3.3 V, IOL=+12 mA)", symbol="VOL")

# ---------------------------------------------------------------------------- U33 FT2232HL-REEL
FT2232H = "ftdi-ft2232h-datasheet"
FT2232H_SYNC_FIFO_MAX_MBS = c("ft2232h_sync_fifo_max_mbs", 40.0, FT2232H, 1, "Features Sync 245 FIFO up to 40 Mbytes/Sec", symbol="40")
FT2232H_SYNC_FIFO_SUST_MBS = c("ft2232h_sync_fifo_sust_mbs", 25.0, FT2232H, 26, "Sec. 4.1 Sync FIFO > 25 Mbytes/second", symbol="25")
FT2232H_ASYNC_FIFO_MAX_MBS = c("ft2232h_async_fifo_max_mbs", 8.0, FT2232H, 1, "Features Async 245 FIFO up to 8 Mbyte/Sec", symbol="8")
FT2232H_CLKOUT_MHZ = c("ft2232h_clkout_mhz", 60.0, FT2232H, 12, "Table 3.6 CLKOUT = 60 MHz in Sync 245 FIFO mode", symbol="60")
FT2232H_IO_ABS_MAX_V = c("ft2232h_io_abs_max_v", 5.8, FT2232H, 47, "Table 5.1 Abs Max CBUS/DBUS input = +5.8 V (5 V tolerant)", symbol="5.8")
FT2232H_USB_ABS_MAX_V = c("ft2232h_usb_abs_max_v", 3.63, FT2232H, 47, "Table 5.1 Abs Max USBDP/USBDM = +3.63 V", symbol="3.63")
FT2232H_VIH_MIN_V = c("ft2232h_vih_min_v", 2.00, FT2232H, 48, "Table 5.3 VIH min = 2.00 V (VCCIO=3.3 V)", symbol="Vih")
FT2232H_VIL_MAX_V = c("ft2232h_vil_max_v", 0.80, FT2232H, 48, "Table 5.3 VIL max = 0.80 V (VCCIO=3.3 V)", symbol="Vil")
FT2232H_VOH_MIN_V = c("ft2232h_voh_min_v", 2.40, FT2232H, 48, "Table 5.3 VOH min = 2.40 V (VCCIO=3.3 V, 4 mA drive)", symbol="Voh")
FT2232H_VOL_MAX_V = c("ft2232h_vol_max_v", 0.40, FT2232H, 48, "Table 5.3 VOL max = 0.40 V (VCCIO=3.3 V, 4 mA drive)", symbol="Vol")
FT2232H_ESD_HBM_KV = c("ft2232h_esd_hbm_kv", 2.0, FT2232H, 49, "Sec. 5.3 ESD HBM = +-2 kV typ (no IEC 61000-4-2)", symbol="2kV")

# ---------------------------------------------------------------------------- U40 W25Q128JVPIQ
W25Q128 = "winbond-w25q128jv-datasheet"
W25Q128_SIZE_MBIT = c("w25q128_size_mbit", 128, W25Q128, 5, "Sec. 1 W25Q128JV capacity = 128M-bit (16 MB)", symbol="128M")
W25Q128_VIO_ABS_OV_V = c("w25q128_vio_abs_ov_v", 0.4, W25Q128, 61, "Sec. 9.1 Abs Max VIO = VCC + 0.4 V", symbol="VCC")
W25Q128_VIH_RATIO = c("w25q128_vih_ratio", 0.7, W25Q128, 63, "Sec. 9.4 VIH min = VCC x 0.7", symbol="VIH")
W25Q128_VIL_RATIO = c("w25q128_vil_ratio", 0.3, W25Q128, 63, "Sec. 9.4 VIL max = VCC x 0.3", symbol="VIL")
W25Q128_VOL_MAX_V = c("w25q128_vol_max_v", 0.2, W25Q128, 63, "Sec. 9.4 VOL max = 0.2 V (IOL=100 uA)", symbol="VOL")
W25Q128_VOH_DROP_V = c("w25q128_voh_drop_v", 0.2, W25Q128, 63, "Sec. 9.4 VOH min = VCC - 0.2 V (IOH=-100 uA)", symbol="VOH")
W25Q128_FAST_READ_MHZ = c("w25q128_fast_read_mhz", 133.0, W25Q128, 65, "Sec. 9.6 Fast Read (0Bh) max clock FR = 133 MHz (3.0-3.6 V)", symbol="FR")
W25Q128_STD_READ_MHZ = c("w25q128_std_read_mhz", 50.0, W25Q128, 65, "Sec. 9.6 Read Data (03h) max clock fR = 50 MHz", symbol="fR")

# ---------------------------------------------------------------------------- D2, D5, D6 KT-0603R LED
KT0603R = "kento-kt-0603-led-datasheet"
LED_VF_MIN_V = c("kt0603r_vf_min_v", 1.8, KT0603R, 3, "Sec. 5 VF min = 1.8 V (IF=20 mA, Ta=25 C)", symbol="VF")
LED_VF_TYP_V = c("kt0603r_vf_typ_v", 2.08, KT0603R, 5, "Sec. 7 IF vs VF curve ~2.08 V at 20 mA", source_kind="curve", symbol="VF")
LED_VF_MAX_V = c("kt0603r_vf_max_v", 2.4, KT0603R, 3, "Sec. 5 VF max = 2.4 V (IF=20 mA, Ta=25 C)", symbol="VF")
LED_IF_MAX_MA = c("kt0603r_if_max_ma", 25.0, KT0603R, 3, "Sec. 4 Abs Max DC Forward Current IF = 25 mA (25 C)", symbol="25")

# ---------------------------------------------------------------------------- SW1, SW2 B3U-1000P
B3U1000P = "dk-b3u-1000p"
SW_IMIN_RATED_MA = c("b3u1000p_imin_rated_ma", 1.0, B3U1000P, 1, "Ratings contact rating 1 to 50 mA, 3 to 12 VDC", symbol="50")
SW_IMAX_RATED_MA = c("b3u1000p_imax_rated_ma", 50.0, B3U1000P, 1, "Ratings contact rating 1 to 50 mA", symbol="50")
SW_IMIN_APPLICABLE_UA = c("b3u1000p_imin_applicable_ua", 10.0, B3U1000P, 1, "Minimum applicable load (ref) = 10 uA at 1 VDC", symbol="10")
