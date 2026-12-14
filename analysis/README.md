# analysis/

One folder per analysis, named `NN_name` (for example `00_baseline`), holding its inputs, scripts
and the report built from them. `tools/build_report.py` turns a folder into `reports/NN_name.pdf`
and `reports/NN_name.pptx`.

## Which analysis is which

[`INDEX.md`](INDEX.md) lists every folder here with its status (current, superseded by NN, reference or
fallback), directive, question and report file, and the order to read the current ones (30, 31, 32, 33, 34, 35).
It is generated from [`index.yaml`](index.yaml) by `tools/analysis_index.py`; a new folder gets its row there
(`tests/test_analysis_index.py` fails without it).

## Folder layout

```
analysis/NN_name/
  writeup.md    the full write-up (pandoc Markdown, becomes the PDF)
  deck.yaml     the slide list (becomes the .pptx)
  figures.py    regenerates every figure and table into build/
  build/        generated figures and tables (gitignored, never hand-edited)
  <data files>  optional inputs the script reads (CSV, JSON, YAML)
```

No figure or table is made by hand: if it appears in the report or deck, `figures.py` wrote it
into `build/`.

## README.md (runbook)

Every analysis folder has a `README.md` runbook that follows [`RUNBOOK_TEMPLATE.md`](RUNBOOK_TEMPLATE.md):
the one command that rebuilds it, each simulation or model step with its command and the command
that opens it in a GUI, the inputs with sources, the outputs, the tests and the known gaps. The
deck has a "How to reproduce" slide that points at it. `tests/test_runbooks.py` checks both.

## writeup.md

The source is `writeup.md`, never `report.md` or another report-named file: Claude Code refuses
to let subagents write report files. Built outputs stay `reports/NN_name.pdf` and `.pptx`.

Every report starts with these five sections, in this order:

1. Question: what the analysis answers, in one or two sentences.
2. Inputs and assumptions: the target set name (`analysis/targets/<name>.yaml`) and its values as
   used (`{{targets}}` prints them: design group first, then performance, with range resolution
   shown as derived), plus any other input and its source. Values still marked `assumed` are
   said to be so. Every deck gets design and performance target slides right after the title.
3. Method: how the answer is computed, short enough to be repeated by hand.
4. Findings: results, referencing figures and tables from `build/`.
5. Open decisions for the user: each decision, the options, the evidence and a recommendation.
   Design decisions are the user's; the report prepares them, it does not make them.

## deck.yaml

A list of slides under `slides:`. Each slide has:

- `title`: slide title.
- `layout`: one of `title`, `bullet`, `figure`, `table`, `decisions`.
- `bullets`: list of short strings (bullet and decisions layouts).
- `figure` or `table`: file name in `build/` (figure and table layouts).
- `note`: speaker note.

An optional top-level `template: <path>` (a pptx, relative to the analysis folder or the repo
root) draws the deck on that file's title slide and "Body slide Type 1" layout, drops the
template's sample slides and the theme's shape shadows, and adds these layouts (slide keys in
brackets; a figure is a file in `build/` or a path from the repo root; `sources` is a string or a
list, printed as the Sources line):

- `title`: `title`, `subtitle`; the first slide only.
- `outline`: `rows` (`{section: text}` or `{n, title, why, boards, change, bought}`; a chip value
  is one label, or a list for one chip per board), optional `followups` (`heading`, `note`,
  `rows` of `{what, frm, where}`).
- `summary`: `rows` (`[label, text]`), `figure`, `caption`.
- `figure`: `figure`, `bullets` or `caption`, optional `width`.
- `figure_pair`: `figures` (two), `bullets` or `caption`.
- `figure_bullets`: `figure`, `bullets`, optional `fig_w`.
- `table`: `head`, `rows` (or `table: file.csv` in `build/`, first row the head), `widths`, `size`,
  `max_h`, `note`; split across slides when long ("(1 of 2)"). Cell colours by rule: `fill:
  {col: {leading word: good|warn|bad|neutral}}` and `fill_sign: [cols]` (over 0 red, else green).
- `followup`: `fields` (`[label, text]`), optional `figure`, `fig_w`; carries the "Open follow-up" tag.
- `bullet`, `decisions`: `bullets`.

`targets: true` on a slide stands in for the standard design-targets slide. The check draws the
deck in memory and fails on a title that wraps to a second line and on text the estimate says does
not fit its box. Without `template:` the layouts above are not available and nothing changes.

Every referenced file must exist after `figures.py` runs; the `--check` flag of the build tool
fails on a missing figure, an unresolved reference, or text that overflows its text box.

## figures.py

Run by the build tool with the analysis folder as the working directory's target. It reads the
data files and the chosen target set (through `tools/targets.py`) and writes every figure (PNG)
and table (CSV) into `build/`. It must be re-runnable and deterministic.
