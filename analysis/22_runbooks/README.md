# 22_runbooks: runbook

The index of every analysis and its runbook, the result of running every runbook command, and the known gaps;
directive par-19 (runbooks for every analysis folder).

## Rebuild everything

```
./run tools/build_report.py analysis/22_runbooks
```

Runs `figures.py`, which reads `analyses.csv`, `run_results.csv`, `gaps.csv` and the `README.md` of each analysis
folder (it stops when a runbook lacks one of the six template sections), then builds `reports/22_runbooks.pdf`,
`.pptx` and `_ppt.pdf` (gitignored). It takes about 20 s and needs no simulator. The deck needs
`reports/templates/CPSL@Duke_Template.pptx` (not committed). `deck.yaml` is written by `figures.py`: edit that, not
the deck.

## Simulations and models

None. There is no `.asc`, `.cir` or `.net` file and no simulation here. The simulations are those of the other
analyses, each listed in its own runbook; `build/index.csv` of this report lists their tools and the number of
LTspice runs, and none has a GUI command yet (Known gaps).

## Inputs and sources

- `analysis/22_runbooks/analyses.csv`: one row per analysis (what it answers, tools, LTspice runs, GUI state), from
  the runbooks and `MANUAL.md` section 4a.
- `analysis/22_runbooks/run_results.csv`: the par-19 step 3 run (2026-12-02 and 03), one row per runbook command,
  from `runs/par-19/notes.md` (untracked).
- `analysis/22_runbooks/gaps.csv`: the known gaps, taken from the Known gaps sections of the runbooks.
- `analysis/NN_*/README.md` of every analysis folder, read headless.

## Outputs

- `build/` (generated): `index.csv`, `by_folder.csv`, `failed.csv`, `changed.csv`, `gaps_table.csv`, `runtime.png`,
  `facts.json` (every number of `writeup.md` and the deck).
- `writeup.md`, `deck.yaml` (written by `figures.py`), and `reports/22_runbooks.pdf`, `.pptx`, `_ppt.pdf` (built, not
  committed).

## Tests

- Every runbook's sections, paths, commands and the "How to reproduce" slide:
  `./run uv run pytest tests/test_runbooks.py -q`.
- The headline numbers (commands run, pass, fail, changed, gaps) against `run_results.csv` and `gaps.csv`, and that no
  runbook offers a `--sim-gui` command: `./run uv run pytest tests/test_runbooks_report.py -q`.

## Known gaps

- The run results are a record of one run (2026-12-02 and 03); rerunning a command does not update
  `run_results.csv`.
- `runs/par-19/notes.md` is untracked, so `run_results.csv` is the committed copy of it.
