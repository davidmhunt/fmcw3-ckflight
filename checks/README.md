# checks/

ERC/DRC gate for the KiCad project in `kicad/` (KiCad 10.0.5 `kicad-cli`).

Run `checks/run_checks.sh`. It runs ERC and DRC into a temp dir and exits 0 only when
error counts are not above `baseline.json`, and DRC has 0 unconnected items and 0
schematic-parity issues. Warning counts are printed, never compared (DRC jitters:
`solder_mask_bridge` varies by +/-1 on identical input). `checks/run_checks.sh --record`
rewrites `baseline.json`, `erc.json` and `drc.json` from the current project.

`--project DIR` (default `kicad`) checks another project. `checks/run_checks.sh --project
kicad-1rx` checks the 1-RX variant in `kicad-1rx/` against `baseline-1rx.json`; with `--record`
it rewrites `baseline-1rx.json`, `erc-1rx.json` and `drc-1rx.json`, never the 2-RX ones. An unknown
directory fails with `unknown project directory`.

`erc.json` and `drc.json` are one representative run on the restructured project.

## Native vs Docker (brd-15 step 5, compared on 2026-12-18)

The pinned `fmcw3-tools` image matches native KiCad. A second machine (laptop, `kicad-cli` 10.0.5,
KiCad symbol and footprint libraries 10.0.9) ran ERC and DRC natively; the image's reports were
compared with them by (severity, type) and are identical:

- ERC 1147: `power_pin_not_driven` 1 error; `endpoint_off_grid` 224; `footprint_link_issues` 339;
  `lib_symbol_issues` 532; `lib_symbol_mismatch` 49; `pin_to_pin` 2.
- DRC: `clearance` 4 errors; `isolated_copper` 6; `lib_footprint_issues` 199;
  `nonmirrored_text_on_back_layer` 1; `unconnected` 0; schematic parity 0; `solder_mask_bridge`
  199 native vs 200 in Docker (the +/-1 jitter).

So `--record` may be run with either `./run checks/run_checks.sh --record` (Docker) or `--native`;
use the image so the record does not depend on the host's KiCad libraries. The earlier "Docker ERC
has extra library-config warnings" gap (fnd-03) is closed: the image carries KiCad's global library
tables (see `docker/README.md`). Raw laptop reports are in `runs/brd-15/native-laptop/` (untracked).

About 532 `lib_symbol_issues` and 339 `footprint_link_issues` warnings come from the project library
tables naming only `fmcw3`; stock-library parts are resolved through the global tables. Making the
project libraries self-contained is an open decision in `PLAN.md` §7 ("Self-contained project libraries").

## Current baseline (brd-15 step 5, recorded in Docker)

| Check | Type | Severity | Count |
|-------|------|----------|------:|
| ERC | power_pin_not_driven | error | 1 |
| ERC | lib_symbol_issues | warning | 532 |
| ERC | lib_symbol_mismatch | warning | 49 |
| ERC | footprint_link_issues | warning | 339 |
| ERC | endpoint_off_grid | warning | 224 |
| ERC | pin_to_pin | warning | 2 |
| DRC | clearance | error | 4 |
| DRC | solder_mask_bridge | warning | 200 (jitters) |
| DRC | lib_footprint_issues | warning | 199 |
| DRC | isolated_copper | warning | 6 |
| DRC | nonmirrored_text_on_back_layer | warning | 1 |
| DRC | unconnected items / schematic parity | - | 0 / 0 |

The table below is the older fnd-02 comparison, kept as history.

## Before / after counts (as forked, cf34c04, vs after fnd-02 step 4)

Before (old `reports/`) is upstream as forked; after is the re-recorded baseline after the
library tables were rewritten (step 4). No schematic or board file content changed.

| Check | Type | Severity | Before | After |
|-------|------|----------|-------:|------:|
| ERC | power_pin_not_driven | error | 1 | 1 |
| ERC | lib_symbol_issues | warning | 558 | 526 |
| ERC | lib_symbol_mismatch | warning | 0 | 32 |
| ERC | footprint_link_issues | warning | 335 | 335 |
| ERC | endpoint_off_grid | warning | 222 | 222 |
| ERC | pin_to_pin | warning | 2 | 2 |
| DRC | clearance | error | 4 | 4 |
| DRC | solder_mask_bridge | warning | 200 | 200 |
| DRC | lib_footprint_issues | warning | 199 | 199 |
| DRC | isolated_copper | warning | 6 | 6 |
| DRC | nonmirrored_text_on_back_layer | warning | 1 | 1 |
| DRC | unconnected items / schematic parity | - | 0 / 0 | 0 / 0 |

ERC total is unchanged (1118); 32 symbols moved from "library symbol issue" to "library
symbol differs from schematic copy" because their libraries now resolve. Pre-existing
findings are left for goal `layout-review`.

Netlist equality (before vs after the move, step 6): components and nets are identical.
The only difference is the netlist `(libraries ...)` block, which lost 11 libraries that
existed only at `/home/ck` on upstream's machine and cannot be restored. The user accepted
this on 2026-11-19 as library metadata, not an electrical change.
