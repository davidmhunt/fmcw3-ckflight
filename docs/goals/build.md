# build: Layout once per board on the resized outline, post-layout checks, ordering BOMs and fab packages
Status: blocked: par-19
Base: falcon_development
Land: pr

## Goal
Each board is laid out once, after the change passes: the outline resized, Update PCB run for
every accepted schematic change, placement and routing by the user with the agent alongside, the
layout-dependent checks run again on the finished board, and an order package built at a new path
with every sourced part in hand. It holds when both boards have no unrouted net and no DRC error
type above their baselines, the post-layout checks pass or are dispositioned, and JLCPCB's quote
page has taken each order package.

## Directives
1. par-18: 2-RX board outline, Update PCB and layout, worked through interactively with the user
2. par-05: Ordering BOMs from the schematic that DigiKey and JLCPCB ingest directly
3. par-19: Runbooks: how to rerun and inspect every analysis and simulation (backfill)

## Notes
- 2026-12-08 (the user): the 1-RX is shelved; rx1-06 and rx1-04 moved to the blocked goal
  `rx1-shelved`. This goal builds the 2-RX only. Board growth (the user, 2026-12-08): up to
  10-20 mm, in height (both the top and bottom edges) and in width on the side away from the
  SMAs; the RF chain stays where it is.
- Created 2026-12-03 when the plan was revised (the user): the five directives above moved here
  from `parts`, which now ends at the schematic baseline and the sourcing report. They are listed
  as they were written and are **rewritten when this goal is planned**, after the first change
  pass (`/friday:plan`, after ana-09 and the `changes` goal): the order, the post-layout checks
  (impedance, layout checks, ERC/DRC, rebuild everything and the coverage check) and a 2-RX fab
  package are added then. par-05 and rx1-04 were approved under `parts`; they are back to
  `proposed` because they will be rewritten.
- Board outline (the user, 2026-12-03): the board grows a little to make room, as a once-per-board
  setup at the start of each layout directive. Both boards are 103.96 x 47.69 mm today. The
  right edge carries the three SMAs and the RF lines and the left edge the USB-C and power jack,
  so the growth is in height (the top or bottom edge), sized from the change list and the
  mechanical envelope of spec-01.
- par-19 is blocked (see its Log); the user chose on 2026-12-03 to accept its two known gaps when
  this goal is planned. It is last so it does not hold the layout directives.
- Base is `falcon_development` since 2026-12-15 (`friday/analysis` is merged and deleted); it becomes the
  `changes` branch when that goal exists.
- New fab outputs go to new paths, never `production/`.

## Rules
- Placement, routing and the outline are the user's. The agent edits a board only through IPC,
  only on the user's request in a session, never saving; schematic changes are not made here.
- `kicad-1rx/` is under the same rules as `kicad/`: check `tools/kicad_ipc.py status` (with
  `--project kicad-1rx`) before any board access.
- No order is placed, and nothing is uploaded, by the agent.

## Log
