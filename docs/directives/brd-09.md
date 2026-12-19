# brd-09: digital_io, FPGA pins, configuration, USB, SD and the ADC bus
Status: done
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/analyze.py --check --breadth-only --strict-numbers digital_io && ./run uv run pytest tests/test_architecture.py tests/test_handover_and_analyze.py tests/test_docs_paths.py tests/test_manual.py tests/test_findings.py analysis/digital_io/tests -q
Hardware: none

## Goal
`analysis/digital_io/`, built from an empty folder, screens every pin of U30 (XC7A100T) and the digital parts on
the other end: configuration (U40 flash, mode pins, JTAG through U33), USB (U33, U32, J1), the SD socket CON1,
the header J2, the ADC bus to U8, the control lines to U1, U29 and U14, and the FPGA's LEDs and buttons. It
holds when the seven evaluations below each have a result in `coverage.yaml`, `digital_io.yaml` publishes bank
VCCO, configuration, JTAG, USB and SD throughput, enable, reset and power-good polarity and an interface
summary, and the two findings named below rest on this domain alone.

## Evaluations
<!-- evaluations:begin (generated from spec/evaluations.yaml by tools/evaluations.py --write; do not edit) -->
Consumes: `power`. Requirements: REQ-03. Creates: nothing.

| Id | Evaluation | Screening method | Least method | Findings |
|---|---|---|---|---|
| DIO-01 | Every FPGA pin: bank, VCCO, I/O standard, far-end part and its limit | netlist and firmware constraints | datasheet | IO1, IO2 |
| DIO-02 | ADC bus: levels, setup and hold, channel order | timing sum | calculation | IO3 |
| DIO-03 | Overstress in steady state and during configuration | level against absolute maximum | calculation | P30 |
| DIO-04 | Boot: mode pins, flash, configuration signals, JTAG through the FT2232H | datasheet check | datasheet | - |
| DIO-05 | USB stream rate, SD card and the J2 header | throughput arithmetic | calculation | IO4, IO5 |
| DIO-06 | ESD on USB, SD and J2; digital LEDs and buttons | datasheet check | datasheet | P7 |
| DIO-07 | FPGA decoupling count per rail | count against the Xilinx guide | datasheet | IO6 |
<!-- evaluations:end -->

## Steps
1. Inputs: the pin table from the netlist, checked against the package file
   `datasheets/files/amd/xc7a100tftg256pkg.txt`; VCCO and every far-end supply from `power.yaml`; sampling,
   clocks and stream from `docs/firmware-asbuilt.md`. Extract the firmware's constraints file (I/O standard,
   drive and termination per pin) and the HDL of the ADC, USB and SD interfaces into `spec/firmware/digital_io/`,
   byte for byte from commit cb7f097 of the public repo `davidmhunt/fmcw3-ckflight-fw`, cloned read-only into
   `runs/brd-09/fw`, with a README that gives each file's path and commit. If the repo cannot be reached, each
   row that needs them is flagged.
2. DIO-01, `models/pins.py`: every U30 pin: bank, VCCO rail and voltage, the far-end part and pin, and that pin's
   thresholds and absolute maximum from its own sheet against the FPGA's from DS181. Unconnected pins are
   counted, not judged.
3. DIO-02, `models/adc_bus.py`: U8's output levels against the bank's VCCO and input thresholds; setup and hold
   at the 40 MHz clock on both edges, channel A rising and B falling, from the LTC2292 output delay and the
   DS181 input timing; channel order from the netlist against the firmware's.
4. DIO-03, `models/overstress.py`: every pin the FPGA drives or receives, in steady state and during
   configuration with PUDC_B tied to ground through R70 (R69 not fitted): the pull-up state from UG470 and
   DS181, the level at the far end against its absolute maximum, and whether it enables something early (P30:
   /MIX_ENBL to U29, /ADF_CE to U1, /PA_EN to U14 with R300). Rail-to-rail timing during power-up is `brd-03`'s.
5. DIO-04, `models/boot.py`: M0 to M2, PROG_B (SW2), INIT_B and DONE against UG470; flash U40 size, mode and
   clock against the XC7A100T bitstream; the JTAG path from U33 through JP1 to JP4 against the FT2232H sheet.
6. DIO-05, `models/throughput.py`: the USB stream with U33 in the mode the netlist wires (CLKOUT to U30 D13)
   against REQ-03 and `host_stream_min_mbyte_s`, at the as-built 2 MSPS and the 5 and 8 MSPS targets; the SD
   interface on CON1; the J2 pins. The firmware's own state-machine rate comes from its HDL (step 1).
7. DIO-06, `models/protection.py`: what sits between each external pin and its IC on J1 (D+, D-, VBUS, CC), CON1
   and J2, against each IC's ESD rating (P7); D2 and D6 current against the pin drive and the LED sheet; SW1
   (RESET) and SW2 (PROG_B) pull-ups against their pins.
8. DIO-07, `models/decoupling_count.py`: capacitors per FPGA supply rail and VCCO bank, counted from the netlist,
   against the Xilinx PCB design guide (UG483) for this package. UG483 is not on file: add it as a new
   `datasheets/manifest.yaml` entry, or flag the row. Distance to the pins is `brd-07`'s.
9. Publish `digital_io.yaml`: bank VCCO per bank; configuration mode, flash and JTAG path; USB, SD and J2
   throughput; every enable, reset and power-good line with its polarity and its state during configuration;
   and an interface summary per far-end part.
10. Rewrite the evidence of the two findings, P30 and P7, from the new results, and confirm, correct or close
    each. Neither is mandatory depth. New findings take the `IO` prefix. Check every severity against its
    consequence.
11. Cards for every evaluation, with a bank and connection picture, the equation and the verdict. Then run
    `./run uv run python tools/analyze.py digital_io`, and look at every page of the PDF and the PPTX.

## Acceptance
- Each evaluation is answered by at least one `coverage.yaml` row (`answers:`) with a result, a limit and the source of that limit.
- Every U30 pin in the netlist is a row, and the pin table agrees with the package file or each difference is listed.
- Every row that needs the constraints file or the firmware HDL cites the extracted file and line, or is flagged.
- The timing sum of the ADC bus is checked by hand arithmetic in a test that does not call the model.
- The independent audit traces each number it samples to the netlist, a datasheet page, a firmware extract or a model in this domain, not to an earlier analysis, and is recorded per evaluation in `analysis/digital_io/audit.yaml`.

## Out of scope
- Pin swaps, added ESD parts, pull resistors or a new interface, and any firmware change: findings only.
- Power-up order and pins driven from another rail (`brd-03`), decoupling distance (`brd-07`), test access (`brd-12`).
- Signal-integrity simulation of the buses (Step 5).

## Rules
- This directive changes only `analysis/digital_io/`, `analysis/_shared/handover/digital_io.yaml`, its findings in `spec/findings.yaml`, new files under `analysis/_shared/` and `spec/`, and new entries in `datasheets/manifest.yaml`. No existing shared file is edited.
- No firmware file is edited, and none is proposed.

## Allowed commands
- `gh repo clone davidmhunt/fmcw3-ckflight-fw runs/brd-09/fw`
- `git -C runs/brd-09/fw checkout cb7f097eaf21b407d9dcd2f65e28b1143f1d12d5`
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/coverage.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python analysis/digital_io/*`
- `./run uv run pytest *`
- `./run tools/fetch_sources.py *`
- `git grep *`
- `cat analysis/*`
- `cat docs/*`
- `cat spec/*`
- `cat runs/*`
- `head analysis/*`
- `head docs/*`
- `head spec/*`
- `head runs/*`
- `ls *`

## Log

### 2026-12-18
Commits:
- 7c7d4d6 brd-09: digital_io drafted in lane/brd-09
- bcbc8b6 brd-09: IO1 to IO6 owned by DIO-01, DIO-02, DIO-05, DIO-07; thermal freshness re-stamped for the UG483 manifest entry (numbers unchanged); IO2 as_built line as a number
- b55c90d brd-09: STATUS lists the wave 2c findings for review; PLAN marks waves 2b+ and 2c done
- 7ec4d9f brd-09: power's hand-over test checks placeholders on power.yaml only
Notes:
- step 11 cardkit limitation (cosmetic): in the PPTX, a card with more than 3 rows gets a compact result table (Item, Worst, Limit, Status), so the per-row "why" line (row_lead) shows in the PDF and on cards of up to 3 rows (DIO-06 a, DIO-07) but not on the PPTX result slide of the larger cards.
- step 11 cardkit limitation (cosmetic): `\text{...}` in an equation of the PPTX equation panel is rendered as italic math with the spaces dropped, so wording stays out of equations in this domain.
- step 11 cardkit limitation (cosmetic): wide figures (aspect over 1.45) overlap the equation panel on the PPTX slide; the domain figures were redrawn near 4:3 to avoid it.
- step 11 cardkit limitation (cosmetic): the card `verdict:` key is not read by cardkit; the verdict prose comes from `row_lead` (per row, from sim/survey.json notes), `changes` and `next_step`. A card without `changes` has no blank line before "Related Findings" and the heading leaks into the last bullet (and the contents).
- step 11 cardkit limitation (cosmetic): the "Flagged gaps" table lists a finding once per group of rows, so IO1 and IO2 appear twice.

- cardkit notes: the PPT versions of the DIO-02/03/06 pictures render at about a quarter of the slide (cardkit slide layout limit); tools/cardkit left unchanged in brd-09 round 2.
Verify: pass: analyze --check --breadth-only --strict-numbers digital_io PASSED (tree untouched); full pytest 1462 passed, 22 skipped
Independent review: two independent read-only reviews (numbers; steps and report), round 2 recheck and a further recheck of the round-2 fixes; recorded in analysis/digital_io/audit.yaml (audit.py --check ok); P7 B by the user's decision
