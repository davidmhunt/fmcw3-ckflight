"""ana-03 step 6: the datasheet readings of the TX model (tx.py: power at the SMA, the harmonics, the PA's pin 9), written once with
their sheet and page and imported by the model and the tests. The typical, minimum and maximum figures of the stages are in
`stages.csv` (build_stages.py); only what that table does not hold is here.

Page numbers are PDF pages of the files in datasheets/files/. A reading from a graph carries its reading uncertainty.
"""
from __future__ import annotations

PA = "qorvo-qpa9501-datasheet"
VCO = "adi-hmc431lp4-datasheet"
PAD = "minicircuits-yat-3a-datasheet"
TQP = "qorvo-tqp5525-datasheet"

# ---- the PA's small-signal gain against temperature (p5 Wideband Gain vs. Frequency, VCC 5 V, +85 / +25 / -40 C) -------------
# Read from the graph at 5.8 GHz (the 25 C curve reads about 31.5 dB there; Electrical Specifications p2 gives 32 dB typical).
PA_GAIN_T_DB = {-40: 33.7, 25: 31.5, 85: 29.0}
PA_GAIN_T_READ_DB = 0.3
PA_GAIN_T_SRC = f"{PA} p5 Wideband Gain vs. Frequency (read from the graph at 5.8 GHz, +-{PA_GAIN_T_READ_DB} dB)"
PA_T_DATA_MAX_C = 85              # the curves stop at 85 C: no hotter reading exists (the part is rated to TAMB 105 C, p2)
PA_T_DATA_MIN_C = -40
# The same graph at its high-frequency end (7.8 GHz, the last point plotted): the gain has fallen to about 0 dB (25 C) and is still falling.
PA_GAIN_EDGE_DB = {-40: 3.0, 25: 0.0, 85: -3.0}
PA_GAIN_EDGE_GHZ = 7.8
PA_GAIN_EDGE_READ_DB = 1.0
PA_PLOT_GHZ = (3.8, 7.8)

# ---- the VCO output power against temperature (p2 Output Power vs. Tuning Voltage, Vcc 3 V, +25 / +85 / -40 C) --------------
# Read at a tuning voltage of 3 to 4 V (5.7 to 5.85 GHz on the Frequency vs. Tuning Voltage graph): the 85 C curve lies about 0.4 dB under the 25 C one.
VCO_P_T_DELTA_DB = {-40: -0.1, 25: 0.0, 85: -0.4}
VCO_P_T_READ_DB = 0.3
VCO_P_T_SRC = f"{VCO} p2 Output Power vs. Tuning Voltage (read from the graph near 5.8 GHz, +-{VCO_P_T_READ_DB} dB)"

# ---- the harmonics -------------------------------------------------------------------------------------------------------------
VCO_HARMONIC_DBC = {2: -15.0, 3: -30.0}          # p1 Electrical Specifications, Harmonics 2nd -15 dBc, 3rd -30 dBc (typical only; Vcc 3 V, 25 C)
VCO_HARMONIC_SRC = f"{VCO} p1 Electrical Specifications: Harmonics 2nd -15 dBc typ, 3rd -30 dBc typ (no minimum or maximum)"
PAD_SPEC_RANGE_GHZ = (5.0, 15.0)                 # the attenuation limits of p2 cover 5-15 GHz: 2.5 min, 2.98 typ, 3.5 max
PAD_SPEC_MIN_DB = 2.5
PAD_SRC = f"{PAD} p2 Electrical Specifications, 5-15 GHz: attenuation min 2.5, typ 2.98, max 3.5 dB (25 C)"
TQP_HARMONIC_DBM_MHZ = -45.0                     # tqp5525 p3: 2nd and 3rd harmonics -45 dBm/MHz typ at Pout 22 to 27.5 dBm (11ac VHT20 MCS0): a different part
TQP_HARMONIC_SRC = (f"{TQP} p3 Electrical Specifications: 2nd and 3rd harmonics -45 dBm/MHz typ at Pout +22 to +27.5 dBm, 11ac VHT20 MCS0 "
                    "(the TQP5525 is the part this board was drawn for; the QPA9501 sheet gives no harmonic figure)")
PA_HARMONIC_PUBLISHED = False                    # the QPA9501 datasheet (rev. J) has no harmonic row anywhere

# Candidate harmonic limits for a what-if (dBc under the fundamental): NOT requirements and not a regulatory statement: the project
# has none (docs/requirements.md open questions: the regulatory position; ana-08 cites the emission text).
LIMITS_DBC = (-20.0, -30.0, -40.0, -50.0, -60.0)
FILTER_EDGE_MARGIN = 1.05                        # the filter's cutoff at 1.05 x the top of the band (REQ-01: 5.9 GHz)
FILTER_RIPPLE_DB = 0.1                           # Chebyshev passband ripple of the ideal-filter order estimate
BAND_GHZ = (5.6, 5.8, 5.9)                       # REQ-01

# ---- the PA's supply pins: the two Qorvo evaluation schematics (finding R1) ------------------------------------------------------
# Read from the schematic images of the datasheets (the schematics are drawings, not netlists): where pin 9 goes.
PA_PINS = {9: "VCC3 (third stage), per p6 Pin Configuration", 18: "VCC3 (third stage)", 19: "VCC2", 20: "VCC1"}
EVAL = {
    "QPA9501PCB401": dict(source=f"{PA} p4 Evaluation Board (schematic and BOM)",
                          pin9="wired to the Vcc3 node: the same net as pin 18, which R3 (0 ohm) feeds from J3-8; C8 10 uF and C9 220 pF with R5 2 ohm decouple that node",
                          pin9_fed=True, vcc1_series="R7 27 ohm (the note beside it: 'Only for 5V operation')",
                          decoupling="C8 10 uF, C9 220 pF + R5 2 ohm on Vcc3; C6 0.1 uF on Vcc1; C7 0.1 uF on Vcc2"),
    "TQP5525PCK401": dict(source=f"{TQP} p4 Evaluation Board Schematic and Layout",
                          pin9="wired to the VCC3 line by a conductor that goes round the package from the pin-9 side (the VCC3 label at pin 9 with C11 10 uF and C10 220 pF + R6 2 ohm)",
                          pin9_fed=True, vcc1_series="R7 27 ohm",
                          decoupling="C8 10 uF, C9 220 pF + R5 2 ohm on VCC3; C11, C10 + R6 at pin 9; C6, C7 0.1 uF"),
}
PA_INTERNAL_TIE_PUBLISHED = False                # no sheet says pins 9 and 18 are joined inside the package
