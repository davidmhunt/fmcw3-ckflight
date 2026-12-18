# brd-15: Docker as a full, pinned equal of native KiCad, and lanes whose gate runs in it
Status: approved
Goal: analysis-breadth
Node: any
Deliverable: code
Verify: ./run uv run python tools/steps.py --check brd-15 && ./run uv run pytest -q && ./run checks/run_checks.sh
Hardware: none

## Goal
The `fmcw3-tools` image gives the same KiCad results as a correctly set up native KiCad 10.0.5, and a rebuild on
any machine installs the same versions. `tools/lane.py` runs its domain gate through `./run`, so lanes check and
land on a machine with Docker and no native KiCad (Alfred). It holds when `lane.py check` passes for both open
lanes on Alfred, when ERC and DRC from the rebuilt image match the native laptop install by type, and when every
version the image installs is fixed in the repo and checked by a test. Agreed with the user on 2026-12-18, after
`lane.py check brd-09` failed on Alfred for want of a native `kicad-cli`.

## Steps
1. `tools/lane.py`: the three gate commands (`analyze.py --check --breadth-only --strict-numbers`, the domain
   tests, `evaluations.py --check <domain>`) run through `./run` in the lane, so they use Docker when it is
   available and the host otherwise. `lane.py`'s own git and worktree commands stay native. Update
   `tests/test_lane.py`. Show it by `lane.py check brd-09` passing on Alfred, apart from the unlinked `IO`
   findings it lets through.
2. KiCad configuration in the image: the global `sym-lib-table` and `fp-lib-table` (the `KiCad` table entry
   pointing at the image's own KiCad 10 libraries, as a native install sets up) are part of the image, in a
   config directory found whatever uid `./run` starts the container with. Compare ERC by type before and after:
   the "not in the current configuration" library warnings are gone. A test reads the Dockerfile for it.
3. Pinned versions: apt in both `docker/Dockerfile` and `docker/Dockerfile.sim` reads from `snapshot.debian.org`
   at one fixed date (the trixie packages of that day), `uv` is installed at one fixed version, and every other
   download is pinned by version and checksum (as Freerouting already is). A test (alongside
   `tests/test_docker_freerouting.py`) fails when an unpinned `apt-get install`, `pip install` or download is
   added. Record the date and the versions in `software/manifest.yaml` or `docker/README.md`.
4. [heavy] Rebuild and prove it changes nothing but what steps 2 and 3 intend. Heavy because: the old image
   is the reference for every result so far, so the new one is built under a candidate tag first and swapped in
   only after the comparison, while lanes may still be using the old one. With the candidate: `checks/run_checks.sh`
   (errors and DRC by type identical; ERC differs only by the step 2 warnings), `analyze.py --check
   --breadth-only --strict-numbers` for `power`, `layout` and `thermal` (unchanged, git tree untouched), one
   card report built with its `_ppt.pdf` (LibreOffice) and one parts deck from `tools/build_report.py`. Record
   any difference in `runs/brd-15/notes.md`, then tag the candidate `fmcw3-tools`.
5. Native against Docker, after the user moves the laptop to the KiCad 10 symbol and footprint libraries:
   run ERC and DRC on the laptop (ssh `Jason`, output to a temp directory, read-only, nothing under `kicad/`
   written, and only while KiCad has the project closed there) and compare them by type with the new image.
   Rewrite the "Native vs Docker" section of `checks/README.md` with the result. If they match, the checks
   baseline may be recorded with either; say so in `checks/README.md`, `MANUAL.md` and the tool lines of
   `CLAUDE.md`. If they do not, name the difference and keep `--native` for recording. Then re-record
   `checks/baseline.json`, `checks/erc.json` and `checks/drc.json` (with the new image if they match, else
   natively) and update the counts in `checks/README.md`, so the recorded baseline reflects the KiCad 10
   libraries rather than the laptop's old 7.0.11 ones (the laptop moved to the 10.0.9 libraries on 2026-12-18).
6. Documents: `MANUAL.md` (§1 setup: the pinned image and how to move the pin date; §10 lanes: the gate runs
   through `./run`), `docker/README.md`, `PLAN.md` (this directive in Step 4), and `STATUS.md` regenerated.

## Out of scope
- Finishing, reviewing or landing `brd-08` and `brd-09`. They wait for this directive; their lanes may keep
  drafting meanwhile.
- Installing anything on the laptop or on Alfred's host; the laptop's library upgrade is the user's.
- Any change under `kicad/`, to `spec/`, or to any number, verdict or severity of an analysis.
- Moving KiCad itself off 10.0.5.

## Rules
- Commit subjects start `brd-15 step N`, one or more commits per step, each with the trailer `Directive: brd-15`.
- The image tag `fmcw3-tools` is replaced only in step 4, and only when no lane agent is running a command in it.
- The laptop is used read-only over ssh: batch `kicad-cli` runs into a temp directory, nothing installed, nothing
  in the repo there changed.

## Log
- 2026-12-18: step 5 amended at the user's request: re-record the checks baseline after the native/Docker
  comparison (the native ERC moved by 14 `lib_symbol_mismatch` warnings when the laptop left the 7.0.11 libraries).
