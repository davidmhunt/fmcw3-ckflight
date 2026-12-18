# brd-15: Docker as a full, pinned equal of native KiCad, and lanes whose gate runs in it
Status: done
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

### 2026-12-18
Commits:
- b865c8e brd-15 step 3: pin test messages no longer read as a simulator call (rule 11 guard)
- 75b3bf6 brd-15 step 6: STATUS lists the unswapped simulation image
- e11a9ad brd-15 step 3: review fixes, openEMS python build deps pinned by hash; LTspice installer re-fetched
- 37b62fb brd-15 step 6: review fixes, stale native-recording advice removed
- 4693d9a brd-15 step 6: manual, docker README, PLAN and STATUS for the pinned image and the lane gate
- 885fc29 brd-15 step 5: native and Docker KiCad match; checks baseline re-recorded with the pinned image
- 8bf2344 brd-15 step 4: candidate image compared with the current one; versions recorded
- 7d987b5 brd-15 step 3: pinned apt snapshot, uv, pip packages, openEMS commit and LTspice hash
- 47af8bf brd-15: plan amended at the user's request (step 5 re-records the checks baseline); PLAN.md §7 gains the project-library clean-up as an open decision
- 44505ac brd-15 step 2: KiCad global library tables in the fmcw3-tools image
- 83f6d31 brd-15 step 1: lane gate commands run through the lane's own ./run
- 8252f6d brd-15: plan, Docker as a full pinned equal of native KiCad and the lane gate run in it (approved by the user 2026-12-18)
Notes:
- Step 2/3 candidate `fmcw3-tools:candidate` (apt snapshot 20261217T000000Z, uv 0.13.9 with hash, KICAD_CONFIG_HOME=/opt/kicad-config). `fmcw3-tools` (latest) untouched.
- ERC by type on kicad/fmcw3.kicad_sch, run as uid 1000, repo mounted read-only. OLD (fmcw3-tools latest) vs CANDIDATE:
  endpoint_off_grid 224 / 224; footprint_link_issues 351 / 339; lib_symbol_issues 547 / 531 (+1 "Symbol not found in library Connector", as native); lib_symbol_mismatch 34 / 49 (+12 Jumper, +3 Device: those symbols are now found and differ from the schematic copy, previously "library not configured"); pin_to_pin 2 / 2; error power_pin_not_driven 1 / 1. Totals 1159 / 1147. Errors identical.
- Remaining "does not include the symbol/footprint library" warnings (531 + 339 -> 870 incl. in both) are the project's own library names, unchanged by the config; the 7 footprint + 14 symbol stock-library ones listed in checks/README.md are gone. Native (laptop, older libraries) was 1118: footprint_link 335, lib_symbol_issues 526, mismatch 34; step 5 compares after the laptop upgrade.
- Versions in candidate vs old: libreoffice-impress 26.8.3.1-0+deb13u1 vs 25.2.3-2+deb13u12 (the old image's apt layer was older than its build date said); pandoc 3.1.11.1, git-lfs 3.6.1, pdfTeX 2026-era 1.40.26, openjdk 25.0.5.1, python 3.13.5, uv 0.13.9 all unchanged. LibreOffice differs: step 4 must compare the _ppt.pdf.
- Dockerfile.sim: snapshot.ubuntu.com serves https and the ubuntu base has no CA certs, so TLS peer verification is off for that host only (signed by archive keyring). LTspice64.msi at ADI changed on 2026-12-01: sha256 now 33b68384..., manifest updated (was f22163f1...).

#### Step 5 native side, captured early (2026-12-18, laptop window)
- The laptop (ssh Jason) runs kicad-cli 10.0.5 with kicad-symbols and kicad-footprints 10.0.9~ubuntu24.04.1. Its global sym-lib-table is `KiCad` (Table → /usr/share/kicad/template/sym-lib-table) plus `getting-started`.
- The input was Alfred's `kicad/` at 47af8bf, tarred and unpacked in a laptop temp dir (since deleted). The laptop repo was not touched.
- Raw reports are in runs/brd-15/native-laptop/{erc,drc}.json.
- ERC total is 1147:
  - power_pin_not_driven: 1 error;
  - endpoint_off_grid: 224;
  - footprint_link_issues: 339;
  - lib_symbol_issues: 532;
  - lib_symbol_mismatch: 49;
  - pin_to_pin: 2.
- DRC total is 409:
  - clearance: 4 errors;
  - isolated_copper: 6;
  - lib_footprint_issues: 199;
  - nonmirrored_text_on_back_layer: 1;
  - solder_mask_bridge: 199 (this count jitters).
- Step 5 compares these with the candidate image. It doesn't need the laptop again unless that comparison shows a difference the image can't explain.
- fmcw3-sim:candidate was built in full (exit 0) from Dockerfile.sim with snapshot.ubuntu.com 20261217, hashed pip requirement files, openEMS-Project at e361932a (master of 2026-11-20), LTspice sha256 check. fmcw3-sim (latest) untouched.

#### Step 4 (2026-12-18): candidate fmcw3-tools:candidate vs fmcw3-tools (latest)
- Both run with `docker run` using the same arguments as ./run (uid 1000, repo at /work, own uv volume; the candidate used a new volume fmcw3-tools-candidate-uv). Reports in runs/brd-15/s4/{old,cand}/.
- checks/run_checks.sh: both PASS (ERC errors 1/1, DRC errors 4/4, unconnected 0, parity 0). By type, old vs candidate:
  ERC: endpoint_off_grid 224/224; footprint_link_issues 351/339; lib_symbol_issues 547/532; lib_symbol_mismatch 34/49; pin_to_pin 2/2; error power_pin_not_driven 1/1. Only the step 2 library differences.
  DRC: clearance 4/4; isolated_copper 6/6; lib_footprint_issues 199/199; nonmirrored_text_on_back_layer 1/1; solder_mask_bridge 199/200 (jitter); unconnected 0/0; parity 0/0.
- tools/analyze.py --check --breadth-only --strict-numbers power layout thermal: PASSED with both images, git tree untouched. Candidate 518 s (power 39, layout 259, thermal 219), old 272 s (32, 28, 212). Candidate layout was slow only because its uv volume was cold on the first run.
- Power cards (render_cards.py analysis/power/cards.yaml --pptx --md, strict numbers, --out scratch): PDF 141/141 pages; PPTX 117/117 slides; _ppt.pdf 117/117 pages. PPTX file sizes identical (5383371 bytes). Pages 3, 40, 100 of each _ppt.pdf rendered: pixel difference only in the Duke logo box top right (anti-aliasing, 446 pixels over threshold per page); text, diagram and layout identical. The overlap of the equation block and the "Question" text on page 40 is in both (pre-existing). No LibreOffice 25.2 vs 26.8 layout difference seen.
- Parts deck (build_report.py parts/reports/decisions): PDF 94/94 pages, _ppt.pdf 35/35, `--check` "check ok: decisions (30 slides)" with both. Output went to the gitignored reports/parts/; the previous copy is in runs/brd-15/s4/parts-before.
- git status after: clean. Nothing under kicad/ or checks/ touched.
- Verdict: candidate is fit to become fmcw3-tools.

#### Step 5 comparison (candidate vs laptop native, captured 2026-12-18)
- ERC by (severity, type), candidate / laptop: power_pin_not_driven (error) 1/1; endpoint_off_grid 224/224; footprint_link_issues 339/339; lib_symbol_issues 532/532; lib_symbol_mismatch 49/49; pin_to_pin 2/2. Identical.
- DRC: clearance (error) 4/4; isolated_copper 6/6; lib_footprint_issues 199/199; nonmirrored_text_on_back_layer 1/1; unconnected_items 0/0; schematic_parity 0/0; solder_mask_bridge 200/199 (jitter). Identical apart from the jitter.

#### Step 1 demonstration (recorded by the orchestrator, 2026-12-18)
- On Alfred (no native kicad-cli), after 83f6d31: `./run --native uv run python tools/lane.py check brd-09` printed
  "lane brd-09: every change is its own, and the digital_io gate passes". The only findings it let through were the unlinked IO findings, listed under "to link at landing".
- Later the same day, on the pre-brd15 image: `lane.py check brd-08` printed "lane brd-08: every change is its own, and the clocks gate passes", and listed only CK1-CK4 as unlinked.
- The review run of `lane.py check brd-09` that failed ran while a fix agent was editing the lane, which is why the lane had uncommitted files. The failure was in the lane's content, not in the gate's tooling. The check is re-run before landing.

#### Review fixes
- openEMS python build deps: docker/sim-requirements-openems.txt holds 15 packages (cython 3.3.2, setuptools 84.2.1, setuptools_scm 10.3.4, vcs-versioning 2.6.0, packaging 26.4, numpy 2.5.5, matplotlib 3.11.2, contourpy, cycler, fonttools, kiwisolver, pillow, pyparsing, python-dateutil, tzdata) with every PyPI hash; the openEMS RUN installs it with --require-hashes and runs update_openEMS.sh with PIP_NO_BUILD_ISOLATION=0. A hashed PIP_CONSTRAINT was tried first and fails: pip enters hash mode and refuses the local CSXCAD/openEMS directories.
- fmcw3-sim:candidate rebuilt (about 25 min); its build log shows only "Successfully installed CSXCAD" and "openEMS" (no build-environment downloads); the venv has cython 3.3.2, setuptools 84.2.1, setuptools-scm 10.3.4, numpy 2.5.5, matplotlib 3.11.2. fmcw3-sim:latest not retagged (still 2026-11-20).
- LTspice installer re-fetched (old file moved aside, tools/fetch_sources.py refetch): sha256 33b68384da4b8133c31867097374a1dab3e7b86040544a0d2f2e5ca7385e2e20; fetch_sources.py --check: ok. The fetch run rewrote fetch_error dates in datasheets/manifest.yaml and docs/user-fetch.md; reverted.
- Docs: README, CLAUDE.md, MANUAL.md, checks/run_checks.sh, docker/README.md corrected (commit 37b62fb).
Verify: pass: every step has a commit; pytest 1328 passed, 22 skipped; run_checks PASS (ERC errors 1/1, DRC errors 4/4)
Independent review: two independent read-only verifier reviews (steps 1-4 code and image; steps 5-6 baseline and docs); gaps fixed (openEMS build deps hashed, LTspice re-fetched, stale native-recording advice, rule-11 test wording) and re-verified; see runs/brd-15/notes.md
