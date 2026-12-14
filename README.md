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
| `parts/` | BOM groups, DigiKey availability check. |
| `docs/` | `goals/`, `directives/` (friday plan), `surveys/`, `references/` (review plan), `upstream-readme.md`. |
| `analysis/`, `reports/`, `datasheets/`, `docker/` | Analyses, built reports (gitignored), datasheet and model manifest, Docker images; each has its own README. |
| `software/` | Tool installers: `manifest.yaml` (committed), downloads in `software/files/` (gitignored). See `MANUAL.md`. |
| `legacy/` | Upstream's old exports, unused; see `legacy/README.md`. |

## Running the checks

```
./run checks/run_checks.sh            # ERC + DRC against checks/baseline.json
./run checks/run_checks.sh --record   # re-record baseline and reports
./run --docker <cmd...>               # force the pinned fmcw3-tools image
./run --native <cmd...>               # force the host (needs kicad-cli 10.0.5)
./run uv run pytest tests -q          # Python tests
```

Reports and decks (convention in `analysis/README.md`, target sets in `spec/`).
Built `reports/*.pdf` and `.pptx` are gitignored: built locally, never committed.

```
./run tools/build_report.py analysis/00_baseline                    # build reports/00_baseline.pdf, .pptx and _ppt.pdf (deck as PDF)
./run tools/build_report.py parts/reports/decisions --targets NAME   # use spec/NAME.yaml (default: spec/targets.yaml)
./run tools/build_report.py analysis/00_baseline --check            # figures, references, slide overflow
./run tools/build_all.py [--check]                                  # rebuild every analysis with a deck.yaml
./run uv run pytest tests -q                                        # targets, overflow check, fixture build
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
- `parts`: BOM with DigiKey and JLCPCB availability, datasheets, sourcing, and the schematic
  baseline of both boards.
- `rf-review`: RF level plan and 50 ohm impedance review, first pass.
- `analysis`: the agreed requirements, then one reproducible analysis per subsystem (power,
  sequencing, RF chain, IF and ADC, supply noise, clock and PLL, FPGA I/O, spurs) and the design
  review.
- `layout-review`: ERC/DRC triage, layout and impedance checks, testability and bring-up plan.
- `changes` (not planned yet): the schematic changes accepted at each design review.
- `build`: the outline resize and layout once per board, post-layout checks, ordering BOMs and
  fab packages.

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
