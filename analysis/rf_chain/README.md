# analysis/rf_chain/ (brd-04)

The TX path, the PLL arm, the LO path and both receive chains of the 2-RX board, from the VCO and the SMAs to the mixer output.

- `rf_nets.py` writes `analysis/_shared/rf_nets.yaml` (the 39 RF nets in six chains, selected from the netlist). `inputs.py` reads the power, thermal, layout, chirp and target inputs.
- `sim/coupler_z1.py`: openEMS model of the printed coupler Z1 (RFC-04); results are cached in `sim/em/` and the domain build only reads the cache. Without it the rows that need Z1 say "EM run not cached".
- `models/cascade.py` (RFC-01, RFC-03, LO level), `models/bias.py` (RFC-02, RFC-06), `models/receive.py` (RFC-05, RFC-11), `models/levels.py` (RFC-07, RFC-09: leakage, compression, isolation needed, IIP3 and IIP2), `models/ports.py` (RFC-08), `models/stability.py` (RFC-10), `models/harmonics.py` (RFC-12); `publish.py` writes `analysis/_shared/handover/rf_chain.yaml`; `models/common.py` holds the Touchstone reader, the 2- and 3-port algebra and the thermal edge reading.
- `survey.py` runs the models and writes `sim/survey.json`; `views.py` turns the results into rows and writes `coverage.yaml` (`survey.py --coverage`); `run.py` is the driver `tools/analyze.py` calls.
- Run: `./run uv run python tools/analyze.py rf_chain`; what-if: `./run uv run python analysis/rf_chain/survey.py --set R302=47`.

Thermal rule: `thermal.yaml` is pessimistic (convection only). A part whose local temperature is beyond the range its sheet characterises is evaluated at the edge of that range, the row is flagged and names T9, P9 or the case. Typical (vented, datasheet typical values, matched reflections), typical spread (typical values, typical reflection magnitudes at every phase) and the all-extremes corner (sheet minima or maxima together, hot or cold corner, extreme reflections at their worst phase) are kept apart.

Stages with no vendor S-parameter file (U10, U12, U3, U11/U16, U9/U13, U29, the SMAs, the DC blocks) are behavioural from their sheets and flagged (R24). U14 uses `qpa9501.s2p`, the baluns `5400bl15b050.s3p` (the fitted 5400BL15B0050001E).
