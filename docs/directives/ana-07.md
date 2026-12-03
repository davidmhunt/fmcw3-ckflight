# ana-07: FPGA I/O and digital interfaces: levels, timing, overstress and the firmware hand-off
Status: approved
Goal: analysis
Node: any
Deliverable: slides
Verify: ./run uv run pytest tests/test_digital_io.py -q && ./run tools/build_report.py analysis/37_digital_io --check
Hardware: none

## Goal
Every FPGA pin of both boards checked against what it connects to: bank voltage and I/O standard,
ADC data timing, what each pin can do to the part on the other end during configuration, power-up
and a firmware fault, and the notes the firmware needs for both ADCs. It holds when the
`37_digital_io` report lists every pin with a result, the firmware hand-off is complete, and
findings I5 and P7 are answered in `docs/findings.md`.

## Steps
1. Pin table per board, from the netlist and the firmware constraints at the commit of
   `docs/firmware-asbuilt.md` (`analysis/37_digital_io/pins.py`; reuse
   `analysis/11_board_1rx/data_path.py`): bank, VCCO, I/O standard, direction, the part and pin on
   the other end with its input limits. List every mismatch, and every pin that rx1-03 (1-RX)
   moved against the constraints file; the 2-RX keeps upstream's ADC pins (par-20).
2. ADC interface, both boards: output delay, the clock path to the ADC and to the FPGA (series
   resistors, the 1-RX divider, clamp capacitance), setup and hold at the FPGA from
   amd-ds181-artix7-datasheet, the capture edge. Channel order on the 2-RX: derive from the
   LTC2292 MUX pin description and the firmware's capture code which clock phase of the
   multiplexed bus carries which receive channel, as the record the firmware and the bring-up
   procedure use.
3. Overstress: every FPGA-driven pin into a part on another rail (the ADC control pins, the
   ADF4158 lines, the mixer and PA enables), at steady state, with the configuration-time
   pull-ups, and in the power-up states of ana-02, against that part's absolute maximum; the
   upstream history of a burned ADF data pin and mixer enable
   (`docs/surveys/upstream-survey.md`). Options: series resistors.
4. Configuration and connectors: mode pins, flash, JTAG and FT2232 wiring against their datasheets
   with pages; protection on USB and the other external connectors (P7); the J2 header and SD card
   exposure; the 1-RX ADC outputs without series resistors (I5); the FPGA decoupling capacitor
   count per rail against the Xilinx guidance (count only; placement is `layout-review`).
5. Firmware hand-off, into `docs/firmware-requirements.md`: the 2-RX keeps upstream's LTC2292
   capture, with the channel order of step 2 and the input-delay constraint; the 1-RX note for
   the AD9237 (one stream, latency, the samples to discard after power-down is released, unused
   pins, the input-delay constraint). `docs/firmware-adc-change.md` is the AD9238 fallback record
   since par-20 and is not corrected here.
6. Tests (`tests/test_digital_io.py`: every constrained pin exists on the netlist at the named
   ball; the timing sums by hand), report and deck with runbook, `docs/findings.md`.

## Acceptance
- Every FPGA pin with a net has a row for both boards: bank, standard, far-end part and limit, and
  a result.
- The setup and hold margins are stated for both boards with the delays they are summed from, each
  with a datasheet page.
- The channel-order conclusion quotes the LTC2292 pin description and the firmware lines it rests
  on, and says what a bench tone test would show.
- Every pin into another rail's part has its worst-case level against the absolute maximum.
- I5 and P7 each end confirmed, corrected or closed in `docs/findings.md`, with options.
- The deck has no more than 25 slides.

## Out of scope
- Signal integrity from the layout (no IBIS model on file; `layout-review` takes trace lengths).
- Any schematic or firmware change.

## Allowed commands
- `./run *`

## Log
