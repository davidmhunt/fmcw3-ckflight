# par-14 Rev A mockup (agreed with the user, 2026-12-01)

The look and structure of the parts-availability deck, mocked up after the par-13 Rev A deck and
approved by the user before par-14 was revised. par-14 builds the real deck and report from the
availability snapshot and par-13's template tools; these scripts are the reference, not the build.

- `avail_figs.py`: reads a snapshot folder (`lines.csv`, `summary.json`) and the previous one;
  splits status into cannot build 3 / no spare / low margin / no stock data / in stock; draws the
  stock-margin chart, the how-it-is-bought bars and one need-against-stock bar per flagged line;
  lists the changes since the previous snapshot. It applied a 2-RX U45 override (3 bought) that
  par-13 has since recorded in `parts/final_parts.csv`.
- `build_avail_revA.py`: the deck on `reports/templates/CPSL@Duke_Template.pptx`, using the slide
  helpers of `../par-13-revA/build_revA.py`: title; at a glance; how each line is checked; outline
  of the lines that need a decision; stock margin of every line; items 1-4 (mixer U29 1-RX, op-amp
  U45 2-RX, R19 both, VCO U10 shared stock), each with a summary and board map, a need-against-stock
  chart or the schematic, and a follow-up slide; closest calls; both boards on the same JLC stock;
  parts bought outside JLC stock; changes since the previous snapshot; how to rerun; appendix of
  every line per board.

Run from the repo root (outputs go to `reports/temp/`, untracked), with a snapshot folder from
`parts/availability_report.py`:

    ./run --native python3 -I docs/references/par-14-revA/avail_figs.py parts/out/availability/<date>
    ./run --native uv run python -I docs/references/par-14-revA/build_avail_revA.py

The item texts (why it matters, ways to close it, decision needed) are literal in the script,
written on 2026-12-01 from the snapshot of that day; par-14 keeps them in a record file instead.
