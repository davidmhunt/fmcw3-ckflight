# fmcw3-ckflight

Fork of [`ckflight/FMCW3-Kicad`](https://github.com/ckflight/FMCW3-Kicad): a 6-layer,
Artix-7 (XC7A100T, U30), 5.8 GHz FMCW radar board. FPGA, HMC431LP4 VCO, dual RX with
ADL5802 mixer and ADA4940 IF amplifiers, LTC2292 ADC, FT2232H USB FIFO. KiCad 10 project in
`kicad/`. This fork is a review of the design (parts, RF chain, impedance, testability,
ERC/DRC, spurs), used as a submodule of the Falcon parent repo under `hardware/`.

**New here? Start with [`MANUAL.md`](MANUAL.md)**: setup, every `./run` mode, every tool and
every software download in one place.

## Folder map

| Path | What |
|------|------|
| `kicad/` | The KiCad 10 project: `fmcw3.kicad_pro`, `fmcw3.kicad_sch` + ten sheets, `fmcw3.kicad_pcb`, `fmcw3.pretty/`, `libs/`, lib tables. |
| `production/` | Upstream's as-ordered JLCPCB fab package, the XC7A35T build. Not regenerated. |
| `checks/` | ERC/DRC gate (`run_checks.sh`), `baseline.json`, recorded reports. |
| `spec/` | Board-level specs (`targets.yaml`, `limits.yaml`, `evaluations.yaml`, `findings.yaml`, `regulatory.md`, `firmware/`). |
| `parts/` | BOM groups, DigiKey/JLC/global availability checks, order packs, and operational parts decks (`parts/reports/{decisions,availability}/`). |
| `docs/` | `goals/`, `directives/` (friday plan), `analysis-rubric.md`, `findings.md`, `requirements.md`, `board-changes.md`, `surveys/`, `references/`. |
| `analysis/`, `reports/`, `datasheets/`, `docker/` | Standalone Pillar 3 domains (`analysis/<domain>/`, `analysis/_shared/`), built reports (gitignored), datasheet/model manifest, Docker images. |
| `software/` | Tool installers: `manifest.yaml` (committed), downloads in `software/files/` (gitignored). See `MANUAL.md`. |
| `legacy/` | Upstream's old exports, unused; see `legacy/README.md`. |

## Running the checks

```
./run checks/run_checks.sh            # ERC + DRC against checks/baseline.json
./run checks/run_checks.sh --record   # re-record baseline and reports
./run --docker <cmd...>               # force the pinned fmcw3-tools image
./run --native <cmd...>               # force the host (needs kicad-cli 10.0.5)
./run uv run pytest -q                # Python test suite (tests/ + analysis/*/tests/, excludes @pytest.mark.sim)
```

Engineering analyses (Pillar 3, [`analysis/README.md`](analysis/README.md)) and operational parts decks
(Pillar 2, `parts/reports/`). Built outputs in `reports/` are gitignored and never committed.

```
./run uv run python tools/analyze.py power                           # run survey/deep -> freshness -> tests -> cardkit HTML/PPTX/PDF
./run uv run python tools/analyze.py --all                           # run all populated domains in parallel topological waves
./run uv run python tools/analyze.py --stale                         # report stale domains without writing files
./run uv run python tools/analyze.py --check --strict-numbers power  # validate Rules 2-6, 8, 9 without writing tracked files
./run tools/build_report.py parts/reports/decisions                  # build reports/parts/decisions.{pdf,pptx,_ppt.pdf}
./run tools/build_report.py parts/reports/availability --check       # validate availability deck without writing tracked files
```

Editing rules for `kicad/`: check `./run --native tools/kicad_ipc.py status` first. With the project
open, the agent makes written-down board edits live through IPC while you watch (you review and save;
Schematic Editor closed); schematic edits need KiCad closed. Design decisions stay yours. See
`docs/setup.md` and `docs/kicad-ipc.md`.

`./run` uses Docker when available and falls back to native; see `docs/setup.md`. It exits 0 only when error counts are not above the baseline and
DRC has 0 unconnected items and 0 schematic-parity issues. The upstream design is not
ERC/DRC clean; see `checks/README.md`.

## Roadmap

The plan of record is `PLAN.md` and today's state is `STATUS.md`. Goals live in `docs/goals/`, in
the order they run:

- `foundation`: clean layout, repeatable environment, report pipeline (done).
- `parts`: BOM with DigiKey and JLCPCB availability, datasheets, sourcing, and 2-RX schematic baseline (done).
- `rf-review`: RF level plan and 50 ohm impedance review, first pass (done).
- `analysis-breadth` (Step 4, `brd-01`..`brd-12`): 11 standalone domains (`power`, `thermal`, `sequencing`,
  `rf_chain`, `if_adc`, `supply_noise`, `layout`, `clocks`, `digital_io`, `spurs`, `bringup`) in topological
  waves plus `system` (`brd-11`) convergence sweep and ranked Depth Backlog.
- `analysis-depth` (Step 5, `dep-01`..`dep-N`): targeted deep dives selected from the Breadth backlog,
  Order-Gate finding dispositions, `docs/bringup-procedure.md` bench checklist, and Schematic Change List #1.
- `changes` (Step 6): apply accepted schematic changes and re-verify via `tools/analyze.py --all`.
- `build` (Step 6, 2-RX only): outline resize, single layout pass, post-layout checks, ordering BOMs, and fab package.

## Upstream and licence

Upstream is `ckflight/FMCW3-Kicad` (author Cenk Keskin); its README is kept as
`docs/upstream-readme.md`. Related repos: firmware
[`ckflight/FMCW3`](https://github.com/ckflight/FMCW3) (forked as
[`davidmhunt/fmcw3-ckflight-fw`](https://github.com/davidmhunt/fmcw3-ckflight-fw)) and the
host software `FMCW_RADAR`, `FMCW_RADAR_2v2`.

Licensed under GPLv3, as upstream states; full text in `LICENSE`.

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
