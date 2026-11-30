# par-13 Rev A mockup (agreed with the user, 2026-11-30)

The look and structure of the final parts deck, worked out slide by slide with the user before par-13
was revised. par-13 builds the real deck and report from the records; these scripts are the
reference, not the build.

- `build_revA.py`: the deck (python-pptx on `reports/templates/CPSL@Duke_Template.pptx`): title,
  design targets, a three-page outline, then items 1-18, each with a summary and board map, the
  schematic, options and analysis slides, and one slide per open follow-up.
- `revA_figs.py`: the figures (pcbnew and matplotlib, read headless from `kicad/` and `kicad-1rx/`):
  board maps and close-ups (with part previews from datasheet dimensions), schematic crops,
  options matrices and charts.

Run from the repo root, in this order (outputs go to `reports/temp/`, untracked):

    ./run --native python3 docs/references/par-13-revA/revA_figs.py
    ./run --native uv run python -I docs/references/par-13-revA/build_revA.py

The scripts hold literal values copied from the records on 2026-11-30, each with its source
in a comment or on the slide. par-13 reads them from the records instead.
