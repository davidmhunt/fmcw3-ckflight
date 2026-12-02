# par-18: 2-RX Update PCB and layout (par-12, par-17, par-16 A2 flexible), worked through interactively with the user
Status: proposed
Goal: parts
Node: any
Deliverable: code
Accept: user
Verify: ./run checks/run_checks.sh && ./run parts/bom.py --offline --check && ./run uv run pytest tests/test_2rx_layout.py -q
Hardware: none

## Goal
`kicad/fmcw3.kicad_pcb` carries the par-12, par-17 and par-16 schematic changes (Update PCB done),
with the AD9238 in the A2 flexible arrangement (both output ports on separate buses) re-laid out
around U8 by the user with the agent alongside. par-15's flexible placement (analysis/16_adc_2rx)
is the starting proposal, not a script to apply. It holds when the board has no unrouted net, DRC
has no error type above the baseline (each new warning type named and explained), and par-15's
rules hold on the routed board: series resistors within a few mm of the ADC, every data net under
the critical length, the A2 timing and skew limits, and the clock keep-out (data at least 3x the
trace width from /ADC_CLK, ideally with ground between). (Added 2026-12-02 at the user's request:
A2 flexible as a later interactive re-layout.)

## Steps
1. Preconditions. Stop with `blocked` if par-12, par-17 or par-16 is not done. Read the
   hand-offs: par-12 Log and `runs/par-12/notes.md` (U12 moved by hand with `kicad_ipc.py` after
   Update PCB, footprint unchanged; C98/C89 nudges for U21; L5-L7 track ends), par-16's hand-off
   (U8 footprint, added and removed parts, U39 copper and thermal vias), par-15's placement (the
   15 moved parts), its open nets and its rules table, and rf-02's target widths if done.
2. Checklist `runs/par-18/checklist.md` and `tests/test_2rx_layout.py`: one line per item with its
   source; the test reads the saved board headless and checks placed refs, the unrouted count, the
   new footprints, and par-15's measurable rules (lengths, skew, series-resistor distance,
   keep-out gap) with par-15's own measurement code where it applies.
3. Session with the user (interactive; the user drives): Update PCB; U12 moved together through
   IPC; then the U8 area: the agent shows par-15's proposed positions through `kicad_ipc.py show`
   and, on request, applies a written-down move through IPC (one undoable commit, never saving);
   the user routes. After each save the agent runs DRC and the rule checks and updates the
   checklist.
4. Close: DRC against the baseline with every new item dispositioned; par-15's rules measured on
   the real board and recorded; `docs/board-changes.md` rows move to `laid out`; hand-off in the
   Log (for the 2-RX fab package, still to be planned).

## Review
- Open `kicad/fmcw3.kicad_pcb`: the U8 area against par-15's proposal, the clock keep-out, the
  series resistors near U8, U39 copper, U12; the rule results and DRC in the Log.

## Out of scope
- Any schematic change (a needed one stops the session and becomes a written change first).
- The 1-RX board (rx1-06).
- The 2-RX fab package and order.

## Rules
- Placement and routing are the user's; the agent edits the board only through IPC, only on the
  user's request in the session, never saving.
- Run `./run --native tools/kicad_ipc.py status` before any board access.

## Allowed commands
- `./run *`

## Log
