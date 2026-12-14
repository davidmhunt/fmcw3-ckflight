"""ana-03 step 5: the datasheet and standard figures of the overload and protection model (overload.py), written once with
their sheet and page and imported by the model and the tests. The compression and absolute-maximum figures of the receive
stages themselves are in `stages.csv` (build_stages.py) and `rxdata.py`; only what those do not hold is here.

Page numbers are PDF pages of the files in datasheets/files/.
"""
from __future__ import annotations

LNA = "skyworks-sky65404-datasheet"
PA = "qorvo-qpa9501-datasheet"

# ---- the LNA (U11, U16) ---------------------------------------------------------------------------------------------------
LNA_ABS_MAX_ENABLED_DBM = 1.0     # p2 Table 2 Absolute Maximum Ratings: RF input power, LNA enabled, +1 dBm (stages.csv max_in_dbm of p1_lna)
LNA_ABS_MAX_DISABLED_DBM = 10.0   # p2 Table 2: RF input power, LNA disabled, +10 dBm
LNA_ESD = dict(hbm_v=150.0, hbm_class="Class 0", cdm_v=500.0, cdm_class="Class 3", mm_v=50.0, mm_class="Class A")   # p2 Table 2 Electrostatic discharge
LNA_ESD_NOTE = ("p2: 'Static charges may easily produce potentials of several kilovolts on the human body or equipment, which can "
                "discharge without detection' (the ESD HANDLING note under Table 2)")
LNA_INPUT_DC_BLOCKED = True       # p1 Figure 1 LNA Block Diagram: a series capacitor at RF_IN (and RF_OUT) inside the part: no DC path from the pin
LNA_MATCH = "p2 Technical Description: 'requires a shunt capacitor match at the RF input port (pin 3)'; p5 Figure 10: 0.5 pF (C48, C57 on the board)"

# ---- the PA (U14) ----------------------------------------------------------------------------------------------------------
PA_ESD = dict(hbm_class="Class 1C", hbm_v_min=1000.0, hbm_v_max=2000.0, cdm_class="Class C3")   # p10 Handling Precautions (ESDA/JEDEC JS-001-2012; JESD22-C101F)
PA_OUTPUT_DC_BLOCKED = True       # p1 Functional Block Diagram: a series capacitor at RFOUT (pin 13) inside the part
PA_STABILITY = "p2 Stability: Pout = +28 dBm, VSWR 6:1, all phases: all non-harmonic outputs below -50 dBc/100 kHz"

# ---- the standards -------------------------------------------------------------------------------------------------------------
HBM_R_OHM = 1500.0                # ESDA/JEDEC JS-001: the human body model discharges 100 pF through 1.5 kohm
HBM_C_F = 100e-12
HBM_CLASS_LIMITS = "JS-001 HBM classes: 0 below 250 V, 1C 1000 to below 2000 V"
# Stress levels for a what-if. They are NOT requirements: the project has no ESD requirement (limits.yaml has none), so the model
# reports the rating against each level and the user sets the level. IEC 61000-4-2 contact-discharge test levels 1 to 4.
STRESS_KV = (2.0, 4.0, 6.0, 8.0)
HEADLINE_STRESS_KV = 2.0

# ---- the option elements (ideal, no parasitics; the sheet gives no S-parameter file for the LNA) ---------------------------
Z0_OHM = 50.0
SHUNT_L_NH = (5.6, 10.0, 22.0)    # a range of inductors to ground at the port, nH
ESD_DIODE_C_PF = (0.1, 0.2, 0.5)  # a range of low-capacitance diodes to ground, pF
HEADLINE_L_NH = 10.0
HEADLINE_C_PF = 0.2
BAND_GHZ = (5.6, 5.8, 5.9)        # REQ-01
F_DESIGN_GHZ = 5.8                # the stub is cut to a quarter wave here

# ---- the leakage delay (the user's geometry: assumed, not a requirement) ----------------------------------------------------
LEAK_PATH_M = (0.1, 3.0)          # lowest and highest path length from the TX connector to the RX connector, metres: an assumption
LEAK_PATH_SOURCE = ("assumed: the TX-to-RX leakage path is the user's antenna and cable geometry (limits.yaml leakage_phase_noise_dbm_hz "
                    "and tx_rx_isolation_min_db are open); 0.1 m is the board alone, 3 m a long cable; the typical is level_plan.ASSUMED "
                    "leak_delay_s")
AS_BUILT_CHIRP = dict(bandwidth_hz=800e6, duration_s=100e-6,
                      source="docs/firmware-asbuilt.md section 2 (FMCW3_record.py: 800 MHz from 5.20 GHz; the ramp is 100 us); finding N1")
