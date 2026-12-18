# fmcw3-ckflight

Fork of [`ckflight/FMCW3-Kicad`](https://github.com/ckflight/FMCW3-Kicad): a 6-layer,
Artix-7 (`XC7A100T`, `U30`), 5.8 GHz FMCW radar board (HMC431LP4 VCO, dual RX with
ADL5802 mixer and ADA4940 IF amplifiers, LTC2292 ADC, FT2232H USB FIFO). Used as a
submodule of the Falcon parent repo under `hardware/`.

- **Active board:** **2-RX** (`kicad/`, KiCad 10, 4 boards). The 1-RX variant (`kicad-1rx/`) was shelved on 2026-12-08 and is frozen.
- **New here?** Start with [`MANUAL.md`](MANUAL.md) (setup, `./run`, every CLI tool, software downloads).
- **Plan & live state:** [`PLAN.md`](PLAN.md) (architecture, rules, gates) · [`STATUS.md`](STATUS.md) (current state & what's waiting on you) · [`docs/evaluations.md`](docs/evaluations.md) (every domain and its planned evaluations, generated).

## Architecture: Three Pillars & the "Board Compiler"

1. **Pillar 1 — Environment, KiCad & Simulation (`./run`, `docker/`, `checks/`, `datasheets/`, `software/`, `tools/`):** Pinned KiCad 10.0.5, ERC/DRC baseline gate, KiCad IPC client, ngspice/LTspice/openEMS/scikit-rf sim container, and `tools/cardkit/`.
2. **Pillar 2 — Parts, Datasheets & Sourcing (`parts/`, `parts/reports/`):** Headless BOM extraction, DigiKey + JLCPCB + global-sourcing checks, order packs, and the two operational parts decks (`decisions` and `availability`, rendered via `tools/build_report.py`).
3. **Pillar 3 — Engineering Analysis Suite (`spec/`, `analysis/`):** Twelve standalone 2-RX domains (`analysis/<domain>/`) that read the live `kicad/` netlist, publish typed cross-domain contracts to `analysis/_shared/handover/<owner>.yaml` (strict acyclic DAG), check planned coverage against `spec/evaluations.yaml`, and render exclusively through `tools/cardkit/` (`cards.yaml` → HTML, PPTX+PDF, Markdown+XeLaTeX PDF). One command detects staleness and re-verifies the board after any schematic change.

## Folder map

| Path | What |
|---|---|
| `kicad/` | Active 2-RX KiCad 10 project (`fmcw3.kicad_pro`, root + 10 schematic sheets, PCB, footprints, libs). |
| `kicad-1rx/` | Shelved 1-RX KiCad 10 variant (frozen 2026-12-08; excluded from default tests). |
| `checks/` | ERC/DRC gate (`run_checks.sh`), `baseline.json`, recorded reports. |
| `spec/` | Board-level specs (`targets.yaml`, `limits.yaml`, `evaluations.yaml`, `findings.yaml`, `regulatory.md`, `firmware/`). |
| `analysis/` | Standalone Pillar 3 domains (`power`, `thermal`, `sequencing`, `rf_chain`, `if_adc`, `supply_noise`, `layout`, `clocks`, `digital_io`, `spurs`, `bringup`, `system`), `analysis/_shared/`, and generated [`INDEX.md`](analysis/INDEX.md). |
| `parts/` | BOM groups, DigiKey/JLC/global availability checks, inventory, order packs, and operational parts decks (`parts/reports/{decisions,availability}/`). |
| `tools/` | Board compiler (`analyze.py`, `evaluations.py`, `handover.py`, `cardkit/`, `coverage.py`, `freshness.py`, `whatif.py`), register renderers (`render_findings.py`, `render_status.py`), `lane.py`, `kicad_ipc.py`, `build_report.py`, and tracked deck template. |
| `tests/` | Repo guards (`test_architecture.py`, `test_docs_paths.py`, `test_manual.py`, `test_findings.py`, `test_evaluations.py`, `test_status.py`, `test_lane.py`) and tool/parts tests; domain tests live under `analysis/<domain>/tests/`. |
| `docs/` | Live Friday `goals/` & `directives/`, `analysis-rubric.md`, `cardkit.md`, `evaluations.md`, `findings.md`, `requirements.md`, `board-changes.md`, `par-03-choices.md`, `references/`, `surveys/`, and `history/` (finished/superseded goals, directives, and snapshots). |
| `reports/` | Gitignored built outputs: `reports/cards/<domain>/` (Pillar 3) and `reports/parts/` (Pillar 2). Never committed. |
| `datasheets/`, `docker/`, `software/` | Datasheet/vendor-model manifest, Dockerfiles (`fmcw3-tools`, `fmcw3-sim`), and tool installer manifest (`software/files/` gitignored). |
| `production/`, `legacy/` | Upstream's as-ordered XC7A35T JLCPCB package and old exports. Frozen; never regenerate in place. |
| `archive/` | Temporary pre-reset porting reference (`archive/{analysis,tests,tools}/`); never imported by live code; deleted at `brd-13`. |

## Everyday commands

```sh
# Environment, KiCad checks & test suite
./run checks/run_checks.sh                       # ERC + DRC against checks/baseline.json
./run checks/run_checks.sh --record              # re-record baseline (Docker and a native KiCad 10 install give the same counts)
./run uv run pytest -q                           # full suite (tests/ + analysis/*/tests/, excludes @pytest.mark.sim)

# Pillar 3 — Engineering analyses ("Board Compiler")
./run uv run python tools/analyze.py power                           # run survey/deep -> freshness -> tests -> cardkit outputs
./run uv run python tools/analyze.py --all                           # run all populated domains in topological waves
./run uv run python tools/analyze.py --stale                         # report stale domains without writing files
./run uv run python tools/analyze.py --check --strict-numbers power  # validate Rules 2-6, 8, 9 without writing tracked files
./run uv run python analysis/power/run.py --set R47=17.5k            # one-run what-if override (no tracked edits)
./run uv run python tools/evaluations.py --check                     # verify spec/evaluations.yaml vs coverage.yaml & audits
./run uv run python tools/handover.py --check                        # verify cross-domain hand-over DAG & contracts
./run uv run python tools/render_findings.py --check                 # verify docs/findings.md matches spec/findings.yaml
./run uv run python tools/render_status.py --check                   # verify STATUS.md live snapshot block is current

# Pillar 2 — Operational parts decks
./run tools/build_report.py parts/reports/decisions                  # build reports/parts/decisions.{pdf,pptx,_ppt.pdf}
./run tools/build_report.py parts/reports/availability --check       # validate availability deck without writing tracked files

# Parallel drafting lanes (Step 4 breadth waves; native only)
./run --native uv run python tools/lane.py status                    # list active .lanes/<id> worktrees
```

**Editing rules for `kicad/`:** check `./run --native tools/kicad_ipc.py status` first. With KiCad
open, board edits go through IPC while you watch (you review and save; Schematic Editor closed);
schematic edits require KiCad closed. Electrical, part, and layout decisions stay yours. See
[`docs/setup.md`](docs/setup.md) and [`docs/kicad-ipc.md`](docs/kicad-ipc.md).

`./run` uses Docker (`fmcw3-tools`) when available and falls back to native (`kicad-cli 10.0.5`).
`checks/run_checks.sh` exits 0 when error counts are not above `checks/baseline.json` and DRC has
0 unconnected items and 0 schematic-parity issues (upstream is not ERC/DRC clean; see
[`checks/README.md`](checks/README.md)).

## Roadmap

The plan of record is [`PLAN.md`](PLAN.md), live progress is in [`STATUS.md`](STATUS.md) and
[`docs/evaluations.md`](docs/evaluations.md), and finished/superseded goals live in
[`docs/history/README.md`](docs/history/README.md).

- **Done (pre-reset & Steps 0–3):** `foundation`, `parts`, `rf-review`, `analysis-audit`, repo reset, `analysis/power/` prototype slice, and audit-prevention hardening.
- **`analysis-breadth` (Step 4, approved, `brd-01`..`brd-13`):** 11 standalone domains (`power`, `layout`, `thermal`, `clocks`, `digital_io`, `rf_chain`, `if_adc`, `supply_noise`, `sequencing`, `spurs`, `bringup`) in topological waves, `system` (`brd-11`) convergence sweep & ranked Depth Backlog, and `brd-13` close-out removing `archive/`.
- **`analysis-depth` (Step 5, `dep-01`..`dep-N`):** Targeted deep dives selected from the Breadth backlog, Order-Gate finding dispositions, `docs/bringup-procedure.md` bench checklist, `docs/firmware-requirements.md`, and Schematic Change List #1.
- **`changes` & `build` (Step 6, 2-RX only):** Apply accepted schematic changes, re-verify via `tools/analyze.py --all`, outline resize, single layout pass, post-layout checks, ordering BOMs, and fab package.

## Upstream and licence

Upstream is `ckflight/FMCW3-Kicad` (author Cenk Keskin); its README is kept as
[`docs/upstream-readme.md`](docs/upstream-readme.md). Related repos: firmware
[`ckflight/FMCW3`](https://github.com/ckflight/FMCW3) (forked as
[`davidmhunt/fmcw3-ckflight-fw`](https://github.com/davidmhunt/fmcw3-ckflight-fw)) and the
host software `FMCW_RADAR`, `FMCW_RADAR_2v2`.

Licensed under GPLv3, as upstream states; full text in [`LICENSE`](LICENSE).

## Archived upstream branches

The upstream branches below were tagged (annotated) and then deleted from `origin`; each
tag points at the former branch tip.

| Branch | Tagged commit | Tag | Merged into main |
|---|---|---|---|
| `jlcpcb_v2` | `100aed1743` | `archive/jlcpcb_v2` | yes |
| `jlcpcb_version` | `3af22f786f` | `archive/jlcpcb_version` | yes |
| `lt6232_implement` | `256c33f6f3` | `archive/lt6232_implement` | yes |
| `lt6232_ld3920_33` | `546dfd13b2` | `archive/lt6232_ld3920_33` | yes |
| `oshpark_version` | `e39d97a5c4` | `archive/oshpark_version` | no |
