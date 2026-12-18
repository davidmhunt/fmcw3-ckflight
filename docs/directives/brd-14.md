# brd-14: Checks that hold every later directive to its steps, tests, evidence and reviews
Status: done
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/steps.py --check brd-14 && ./run uv run python tools/analyze.py --check --breadth-only power layout thermal && ./run uv run pytest -q
Hardware: none

## Goal
The way a domain directive is carried out is checked by tools, not left to a prompt, whether it runs in
series or in a lane and whoever runs it (Claude or Antigravity). It holds when a directive that skips a
step commit, a hand check, a finding's source or one of its two reviews fails a command, when `power`,
`layout` and `thermal` (already done) still pass unchanged, and when `brd-08` and `brd-09` can be finished
under the new checks. Agreed with the user on 2026-12-18 after comparing the cost and quality of `brd-01`,
`brd-07`, `brd-02` and Antigravity's draft of `brd-09`.

## Steps
1. `tools/steps.py --check <id> [--ref <branch>]` and `tests/test_steps.py`. Every step in the directive's
   `## Steps` has a commit of the directive whose subject starts `<id> step N` and whose message ends
   `Directive: <id>`; an empty commit is allowed for a step that changes no files. A lane-landing commit
   counts for the steps its `Lane-step:` lines name (step 2). The check is skipped, with a line saying so,
   for a directive whose Status is `done`, and for one that is `approved` or `proposed` with no commits.
   Exit 1 lists each step with no commit.
2. `tools/lane.py`: `land` refuses a lane whose branch fails the step check, and writes one
   `Lane-step: N <sha> <subject>` line per step into the landing commit, since landing squashes the lane.
   `check` also runs the domain's gate in the lane (`analyze.py --check --breadth-only --strict-numbers`,
   the domain tests, `evaluations.py --check <domain>`); the only failure it lets through is a new finding
   with the lane's own prefix that no evaluation names yet, printed as the landing to-do. Update
   `tests/test_lane.py`.
3. Guard in `tests/test_architecture.py`: every directive whose Status is `running@...`, `awaiting review`
   or `blocked: ...` passes the step check. Every directive's Verify already runs this file.
4. `spec/gates.yaml` names the domains finished before these checks (`power`, `layout`, `thermal`); the
   guards of steps 5, 7 and 8 skip them and apply to every other populated domain, also after its
   directive is done. Nothing else may be added to that list without the user.
5. Test guards in `tests/test_architecture.py`: every `analysis/<domain>/models/*.py` is imported by a test
   of the domain; every evaluation of the domain in `spec/evaluations.yaml` has a test carrying
   `@pytest.mark.handcheck("<id>")` (marker registered in `pyproject.toml`); the guard reads the test's
   code and fails when a hand check uses anything from the domain's `models`. Domain tests may not assert
   on card layout or on the wording of a finding.
6. Report checks move into `tools/cardkit/`, so every build of every domain fails on them: each evaluation
   has a card, text fits its box, no font below the minimum, no table cell cut. Fix in the same place the
   open cardkit items in `runs/brd-02/notes.md` (two cases side by side on verdict lines and the gaps
   table, margins not as a percent of a Celsius limit, the cooling needed first on the verdict line, a
   readable Governing Equations panel, column widths that keep long part numbers, the 7 pt chart labels).
   Cover them in `tests/test_cardkit*.py`, then remove the `analysis/thermal/tests` cases they replace and
   keep those that tie a finding's numbers to coverage rows.
7. Findings evidence in `tests/test_findings.py`: a finding raised or answered by a directive outside the
   step 4 list carries `sources:`, a list of typed entries (netlist ref or net, datasheet id and page,
   firmware file and line, model row), each resolving to something that exists; a finding on a net U30
   drives carries `as_built:` with a firmware source saying what the as-built firmware does on that pin.
   `tools/render_findings.py` shows both.
8. `tools/audit.py --check <domain>` and a guard in `tests/test_architecture.py`: `audit.yaml` holds two
   reviews with different focus (numbers traced to sources; steps, acceptance and report), each listing
   the rows it sampled with its own re-derived values; every gap has a class (`number`, `rating`,
   `source`, `evidence`, `cosmetic`); a `number`, `rating` or `source` gap needs a recorded second round;
   a `cosmetic` gap names the cardkit note it went to. The file must be valid when present, and present
   once the domain's directive is `done` or `awaiting review`.
9. `tools/usage.py <id>`: input, cached and output tokens per model and wall clock for a directive, from
   the Claude Code session transcripts on the machine it runs on (it says so when there are none), with
   `--record` writing them through `friday result write <id> --metric`. Antigravity figures are read on a
   best-effort basis and labelled so. Tests use fixture transcripts only.
10. Documents: `docs/lane-brief.md`, the one brief both agents are given (what each check above enforces,
    step commits, about 60 calls per agent, the cards step on the mid-tier model, big steps split);
    `docs/analysis-rubric.md` section E and the audit section reworded to match steps 5 and 8;
    `PLAN.md` §5 Step 4 and its decisions list; `MANUAL.md` for `steps.py`, `audit.py`, `usage.py` and the
    new `lane.py` behaviour; the tool lines of `CLAUDE.md`; and the commit-subject rule in the `rules` of
    `.claude/friday.json`. Regenerate `STATUS.md`.

## Out of scope
- Finishing `brd-08` and `brd-09`. They follow this directive: `brd-08` under the new checks; `brd-09`
  with one "verified" commit per step in its lane (fixes and missing hand checks included, an empty commit
  where nothing changes), then the two reviews. `brd-08`'s seven lane commits name evaluations, not steps,
  so its finished steps get the same "verified" commits.
- Bringing `brd-01`, `brd-07` and `brd-02` up to the new checks. They are done and are skipped.
- Any change to the friday plugin (asked for in davidmhunt/friday issue 39).
- `spec/evaluations.yaml`, any result, limit or severity, and anything under `kicad/`.

## Rules
- Commit subjects start `brd-14 step N`, one or more commits per step.
- No number, verdict or severity of `power`, `layout` or `thermal` changes; their coverage and hand-over files stay as they are.
- Nothing under `.lanes/` is touched, and no lane is synced, landed, cleaned or dropped.
- Tests never read session transcripts or `~/.gemini` on the machine; they use fixtures.

## Allowed commands
- `./run uv run python tools/steps.py *`
- `./run uv run python tools/audit.py *`
- `./run uv run python tools/usage.py *`
- `./run uv run python tools/analyze.py *`
- `./run uv run python tools/evaluations.py *`
- `./run uv run python tools/render_findings.py *`
- `./run uv run python tools/render_status.py`
- `./run --native uv run python tools/lane.py status`
- `./run uv run pytest *`
- `friday commits *`
- `git grep *`
- `cat docs/*`
- `cat runs/*`
- `ls *`

## Log

### 2026-12-18
Commits:
- 68b847f brd-14: plan the step, test, evidence and review checks ahead of brd-08
- c2ac4c9 brd-14 step 4: spec/gates.yaml and tools/gates.py name the domains and directives finished before the checks
- 67f11ca brd-14 step 9: tools/usage.py reports tokens and wall clock per directive from session transcripts
- afde3dd brd-14 step 7: typed sources and the as-built line on findings, checked for directives after the earlier three
- fe17c5f brd-14 step 1: tools/steps.py checks that every step of a directive has its own commit
- 6cd886a brd-14 step 2: lane.py land refuses a lane with a step uncommitted and records Lane-step lines; check runs the domain gate in the lane
- 8f5b758 brd-14 step 3: guard that a started or active directive has a commit for every step
- 5ccb516 brd-14 step 5: guards that every model is tested, every evaluation has a hand check that does not call the models, and domain tests leave layout and wording alone
- bf9c4b5 brd-14 step 8: tools/audit.py checks the two-review audit record; evaluations.py accepts its reviews and gaps keys
- c878458 brd-14 step 10: the lane brief, rubric section E and the two-review record, PLAN.md, MANUAL.md, CLAUDE.md and the step-commit rule
- ec0e2a1 brd-14 step 6: cardkit fails a build on a missing card, text that does not fit, a font under 9 pt or a cut table cell; open cardkit items of the thermal review; thermal layout tests removed
- 65e2cef brd-14 step 10: the friday verification rule and two PLAN.md lines name the two-review audit
- 899b97a brd-14 step 6: thermal verdict lines and gaps table show still air and vented side by side, led by the cooling needed
- c918be4 brd-14 step 5: domain test folders are packages and import their domain by name, so the whole suite runs in one process; guard
- dae1cae brd-14 step 10: review fixes to the documents (audit record covers every evaluation, what the test guards enforce, the trailer wording, the pre-finish audit check)
- 1c7c768 brd-14 step 1: review fixes, Lane-step lines count only in a lane-landing commit and the step list is read as committed
- 746f98b brd-14 step 2: review fix, lane.py land runs the domain gate before it squashes
- a0fedb7 brd-14 step 8: review fixes, one reviewer under two spellings is one, a fix commit must exist, an open number gap names its finding
- f643ddb brd-14 step 7: review fixes, the running directive's findings are checked, as_built is asked for U30 I/O pins only, a bare ref expands to its signal nets, a page beyond the PDF fails
- 02c6244 brd-14 step 3: review fixes, the guards use the active directive, spec/gates.yaml is pinned, indented bare imports are caught
- 7f1c3e2 brd-14 step 5: review fixes, a hand check is a real test with an assert and no skip, local names do not count as models, number ties pass the wording rule
- 5282cdb brd-14 step 6: review fixes, the 9 pt check runs on every figure cardkit saves; thermal's verdict lead reads the two film coefficients from corners.yaml
Notes:
- brd-14 reviews 2026-12-18: two independent read-only verifier reviews (steps, scope and documents; whether each check can be defeated or trips falsely). Gaps fixed in commits dae1cae, 1c7c768, 746f98b, a0fedb7, f643ddb, 02c6244, 7f1c3e2 and 5282cdb. No number, verdict or severity of power, layout or thermal changed.
- differs from the step text: the step guard (step 3) also checks the directive named in .git/friday-active, because friday start leaves Status at approved; Lane-step lines count only in a lane-landing commit; the cardkit minimum font is 9 pt (the 12 pt of the deck standard is for the parts decks); only five thermal layout or wording tests were removed, thermal being in spec/gates.yaml.
- open: tools/coverage.py still words the status of a temperature row as a percent of its limit on the verdict "Rule" line; changing it bears on how status is judged, so it was left for the user.
- open: known limits of the guards, documented in their docstrings: a hand check that reaches a model through importlib, a conftest fixture or a second helper level is not caught; text fit and font checks are estimates and do not cover HTML, Markdown or PDF output.
- open: docs/directives/brd-08.md and brd-09.md still say "independent audit" in the singular; the tools require two reviews.
- found on the way: the whole suite (`pytest -q`) could not be collected, since two domains held test files of the same name; domain test folders are now packages, with a guard.
Verify: pass: every step has a commit; analyze --check --breadth-only power layout thermal PASSED (270 s, tree untouched); pytest 1314 passed, 22 skipped
Independent review: two independent read-only verifier reviews, gaps fixed and re-verified; see runs/brd-14/notes.md
