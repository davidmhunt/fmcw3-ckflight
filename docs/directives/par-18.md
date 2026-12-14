# par-18: 2-RX board outline, Update PCB and layout, worked through interactively with the user
Status: proposed
Goal: build
Node: any
Deliverable: code
Accept: user
Verify: ./run checks/run_checks.sh && ./run parts/bom.py --offline --check && ./run uv run pytest tests/test_2rx_layout.py -q
Hardware: none

## Goal
`kicad/fmcw3.kicad_pcb` is on the resized outline and carries every accepted schematic change
(par-12, par-17 and the change passes; Update PCB done), placed and routed by the user with the
agent alongside. It holds when the board has no unrouted net, DRC has no error type above the
baseline (each new warning type named and explained), and every checklist item is closed.
(Added 2026-12-02 at the user's request.)

Amended 2026-12-03 (the user): moved to the goal `build`. The 2-RX keeps the LTC2292 (par-20), so
there is no re-layout around U8 and the AD9238 A2 placement of par-15 is not used. The board
outline is resized first, once (step 2). This directive is rewritten when `build` is planned.

## Steps
1. Preconditions. Stop with `blocked` if par-12, par-17 or par-20 is not done. Read the hand-offs:
   par-12 Log and `runs/par-12/notes.md` (U12 moved by hand with `kicad_ipc.py` after Update PCB;
   C98 and C89 nudges for U21; L5-L7 track ends; U50 and U51), par-17's SW1/SW2 notes, the
   change passes' hand-offs, and the impedance result of `layout-review` for the RF track widths.
2. Board outline, once, before Update PCB. The new size comes from the user, from the change list
   and the mechanical envelope of spec-01 (today 103.96 x 47.69 mm; growth in height, the SMA
   edge and the USB-C and jack edge stay where they are). The agent writes the change down
   first (`runs/par-18/outline.md`: the new corner coordinates, which edge moves, the three
   mounting holes kept or moved, the zones to extend); the user draws it, or asks the agent to
   apply it through IPC. Then the zones are extended and refilled, stitching vias added along
   the new edge, and the DRC baseline re-recorded for the new outline
   (`./run --native checks/run_checks.sh --record`) with every type whose count changed named
   in the Log.
3. Checklist `runs/par-18/checklist.md` and `tests/test_2rx_layout.py`: one line per item with its
   source; the test reads the saved board headless and checks the outline size, the placed refs,
   the unrouted count and the new footprints.
4. Session with the user (interactive; the user drives): Update PCB; U12 moved together through
   IPC; then item by item, `kicad_ipc.py show` the parts, the user places and routes, and on
   request the agent applies a written-down move through IPC (one undoable commit, never
   saving). After each save the agent runs DRC and updates the checklist.
5. Close: DRC against the baseline with every new item dispositioned; `docs/board-changes.md`
   rows move to `laid out`; hand-off in the Log for the 2-RX fab package.

## Review
- Open `kicad/fmcw3.kicad_pcb`: the new outline, U12, U21, L5-L7, U50 and U51, SW1 and SW2, and
  every checklist item in `runs/par-18/checklist.md`; the DRC result in the Log.

## Out of scope
- Any schematic change (a needed one stops the session and becomes a written change first).
- The 1-RX board (rx1-06).
- The 2-RX fab package and order.

## Rules
- Placement, routing and the outline are the user's; the agent edits the board only through IPC,
  only on the user's request in the session, never saving.
- Run `./run --native tools/kicad_ipc.py status` before any board access.

## Allowed commands
- `./run *`

## Log
