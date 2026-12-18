"""Architecture guards enforcing PLAN.md Rules 1-5, 7-11 (Steps 1-2).

- Rule 1 (Stand alone): analysis/<x>/ reads/imports only itself, analysis/_shared/, spec/,
  parts/out/, and tools/. tools/ never imports any analysis/<x>/ (only analysis/_shared/ allowed).
- Rule 2/3/5 (Hand-overs): schema, owner == stem, freshness.yaml output ownership, placeholder
  propagation, and acyclic quantity-level DAG via tools/handover.py.
- Rule 4 (Stale is an error): populated domains pass tools/freshness.py checks.
- Rule 7 (Port and re-check at breadth): no code or data file under analysis/ or tools/ imports
  or references archive/.
- Rule 8 (Deep dives are new work): structural deep/ and raised_by: validation.
- Rule 9 (Breadth flags and stops): sim/survey.json margin/flagging and findings ID validation.
- Rule 10 (One report flow per pillar): analysis/<domain>/ renders exclusively through cardkit
  (forbids writeup.md, deck.yaml, deck_gen.py, review.yaml, and imports of build_report / deckkit /
  deck_template). parts/reports/ forbids cardkit imports and cards.yaml.
- Rule 11 (Tests never write tracked files; simulator tests marked @pytest.mark.sim):
  pyproject.toml configures testpaths and excludes 'sim' by default; simulator-invoking test files
  carry @pytest.mark.sim.
"""
from __future__ import annotations

import ast
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analyze as AN  # noqa: E402
import handover as HO  # noqa: E402
import yaml  # noqa: E402
from helpers.old_refs import find_old_refs  # noqa: E402

ANALYSIS = ROOT / "analysis"
TOOLS = ROOT / "tools"
PARTS_REPORTS = ROOT / "parts" / "reports"
TESTS = ROOT / "tests"

DOMAINS = HO.DOMAINS

FORBIDDEN_DOMAIN_FILES = ("writeup.md", "deck.yaml", "deck_gen.py", "review.yaml")
FORBIDDEN_DOMAIN_IMPORTS = {"build_report", "deckkit", "deck_template"}
SIM_EXEC_RE = re.compile(r"\b(?:ngspice|openEMS|xvfb-run|fmcw3-sim|ltspice_smoke)\b")


def _iter_py(root: Path):
    if not root.is_dir():
        return
    for p in sorted(root.rglob("*.py")):
        if "__pycache__" in p.parts or "build" in p.parts:
            continue
        yield p


def _ast_imports(tree: ast.AST) -> set[str]:
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                mods.add(node.module)
    return mods


def _ast_string_literals(tree: ast.AST) -> list[str]:
    """Return all non-docstring string literals in a module AST."""
    doc_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                doc_ids.add(id(node.body[0].value))
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_ids:
            out.append(node.value)
    return out


# ---------------------------------------------------------------------------- Target layout
def test_target_domain_layout_exists():
    assert (ROOT / "spec" / "targets.yaml").is_file()
    assert (ROOT / "spec" / "limits.yaml").is_file()
    assert (ROOT / "spec" / "findings.yaml").is_file()
    assert (ANALYSIS / "_shared" / "netlist.py").is_file()
    assert (ANALYSIS / "_shared" / "handover").is_dir()
    for dom in DOMAINS:
        assert (ANALYSIS / dom).is_dir(), f"missing domain directory analysis/{dom}/"
    legacy_dirs = [p.name for p in ANALYSIS.iterdir() if p.is_dir() and re.match(r"^\d\d_", p.name)]
    assert legacy_dirs == [], f"legacy numbered dirs still under analysis/: {legacy_dirs}"


# ---------------------------------------------------------------------------- Rule 1: Stand alone
def test_rule1_domains_stand_alone():
    violations: list[str] = []
    other_domain_re = re.compile(r"analysis/([a-z0-9_]+)/")
    for dom in DOMAINS:
        dom_dir = ANALYSIS / dom
        for py in _iter_py(dom_dir):
            tree = ast.parse(py.read_text(), filename=str(py))
            for mod in _ast_imports(tree):
                parts = mod.split(".")
                if parts[0] == "analysis" and len(parts) > 1 and parts[1] not in ("_shared", dom):
                    violations.append(f"{py.relative_to(ROOT)}: imports {mod}")
            for lit in _ast_string_literals(tree):
                for m in other_domain_re.finditer(lit):
                    target = m.group(1)
                    if target not in ("_shared", dom):
                        violations.append(f"{py.relative_to(ROOT)}: path literal references analysis/{target}/")
    assert violations == [], "Rule 1 violations:\n" + "\n".join(violations)


def test_rule1_tools_never_import_analysis_domains():
    violations: list[str] = []
    # Literal references to analysis/<domain>/ (excluding _shared)
    analysis_ref_re = re.compile(r"analysis/([a-z0-9_]+)/")
    for py in _iter_py(TOOLS):
        tree = ast.parse(py.read_text(), filename=str(py))
        for mod in _ast_imports(tree):
            parts = mod.split(".")
            if parts[0] == "analysis" and (len(parts) < 2 or parts[1] != "_shared"):
                violations.append(f"{py.relative_to(ROOT)}: imports {mod}")
        for lit in _ast_string_literals(tree):
            for m in analysis_ref_re.finditer(lit):
                target = m.group(1)
                if target != "_shared":
                    violations.append(f"{py.relative_to(ROOT)}: references analysis/{target}/")
    assert violations == [], "Rule 1 violations in tools/:\n" + "\n".join(violations)


# ---------------------------------------------------------------------------- Rule 7: No archive/ refs
def test_rule7_no_archive_references_in_analysis_or_tools():
    violations: list[str] = []
    archive_re = re.compile(r"(?:^|['\"\s(])archive/")
    for base in (ANALYSIS, TOOLS):
        for p in sorted(base.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts or "build" in p.parts:
                continue
            if p.suffix not in (".py", ".yaml", ".yml", ".json", ".cir", ".asc"):
                continue
            text = p.read_text(errors="ignore")
            if p.suffix == ".py":
                tree = ast.parse(text, filename=str(p))
                for mod in _ast_imports(tree):
                    if mod == "archive" or mod.startswith("archive."):
                        violations.append(f"{p.relative_to(ROOT)}: imports {mod}")
                for lit in _ast_string_literals(tree):
                    if archive_re.search(lit):
                        violations.append(f"{p.relative_to(ROOT)}: string literal references archive/")
            else:
                for i, ln in enumerate(text.splitlines(), 1):
                    if ln.lstrip().startswith("#"):
                        continue
                    if archive_re.search(ln):
                        violations.append(f"{p.relative_to(ROOT)}:{i}: references archive/")
    assert violations == [], "Rule 7 violations:\n" + "\n".join(violations)


# ---------------------------------------------------------------------------- Rule 7b: a new analysis never names an old one
ANALYSIS_TEXT_SUFFIXES = (".py", ".yaml", ".yml", ".json", ".cir", ".asc", ".md")


def old_reference_hits(suffix: str, text: str) -> list[str]:
    """Old-analysis references in one analysis/ file: every spelling in raw text (comments, docstrings and
    prose included), plus, in Python, a string literal "archive" (a path component) and archive imports."""
    hits = [f"{kind}: {frag!r}" for kind, frag in find_old_refs(text)]
    if suffix == ".py":
        tree = ast.parse(text)
        hits += [f"import: {m}" for m in sorted(_ast_imports(tree)) if m.split(".")[0] == "archive"]
        hits += [
            "archive path component: 'archive'"
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.strip("/\\").lower() == "archive"
        ]
    return hits


def test_rule7b_analysis_never_references_old_analyses():
    violations: list[str] = []
    for p in sorted(ANALYSIS.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts or "build" in p.parts or p.suffix not in ANALYSIS_TEXT_SUFFIXES:
            continue
        for h in old_reference_hits(p.suffix, p.read_text(errors="ignore")):
            violations.append(f"{p.relative_to(ROOT)}: {h}")
    assert violations == [], "Rule 7b violations (a new analysis stands alone):\n" + "\n".join(violations)


SHARED_INPUTS = (
    "spec/limits.yaml", "spec/targets.yaml", "spec/regulatory.md",
    "tools/limits.py", "tools/targets.py", "tools/whatif.py", "tools/coverage.py", "tools/freshness.py",
    "tools/analysis_kit.py",
)


def test_rule7b_shared_inputs_never_reference_old_analyses():
    """The limits, targets, regulatory text and the shared tools a domain hashes carry no old-analysis reference."""
    violations: list[str] = []
    for rel in SHARED_INPUTS:
        p = ROOT / rel
        assert p.is_file(), rel
        for h in old_reference_hits(p.suffix, p.read_text(errors="ignore")):
            violations.append(f"{rel}: {h}")
    assert violations == [], "Rule 7b violations (shared inputs):\n" + "\n".join(violations)


def test_rule7b_guard_catches_every_hole_and_passes_clean_text():
    py = lambda t: old_reference_hits(".py", t)  # noqa: E731
    md = lambda t: old_reference_hits(".md", t)  # noqa: E731
    # holes of the old Rule 7
    assert py('p = ROOT / "archive" / "analysis"\n')
    assert py('p = Path("archive")\n')
    assert py("import archive.analysis.x\n")
    assert py("# see archive/analysis/x\n")
    assert md("See the old results in `archive/analysis/` for context.")
    assert md("see ..\\archive\\x") and md("path: ../archive")
    assert md("Ported from analysis/33_rf_chain/tx.py")
    assert py("x = 1  # analysis/31_power")
    for name in ("00_baseline", "02_pa", "35_supply_noise", "20_adc_2rx_apply"):
        assert md(f"the {name} model"), name
    for ident in ("ana-03", "lay-02", "rf-01", "rx1-05"):
        assert py(f"# {ident} step 7\n"), ident
        assert md(f"(see {ident})"), ident
    # clean
    assert py('p = ROOT / "analysis" / "power"\n# par-17 changes C97\n') == []
    assert md("Each domain stands alone. The archived-data flag is unrelated; par-20 and par-17 are parts records.") == []
    assert md("Use analyze.py; the rf-chain domain, a tx-lay-1 net, ana-1 and rx1-5 are ordinary words.") == []
    assert py("n = 'archives'\ndef f(layer_01): return 31_000 if False else 0\n".replace("31_000", "310")) == []


# ---------------------------------------------------------------------------- Rule 10: One report flow per pillar
def test_rule10_analysis_domains_use_cardkit_only():
    violations: list[str] = []
    for dom in DOMAINS:
        dom_dir = ANALYSIS / dom
        for fname in FORBIDDEN_DOMAIN_FILES:
            if (dom_dir / fname).exists():
                violations.append(f"analysis/{dom}/{fname}: forbidden legacy report file")
        for py in _iter_py(dom_dir):
            tree = ast.parse(py.read_text(), filename=str(py))
            for mod in _ast_imports(tree):
                top = mod.split(".")[0]
                if top in FORBIDDEN_DOMAIN_IMPORTS:
                    violations.append(f"{py.relative_to(ROOT)}: imports forbidden legacy report tool {mod}")
    assert violations == [], "Rule 10 violations in analysis/:\n" + "\n".join(violations)


def test_rule10_parts_reports_never_use_cardkit():
    violations: list[str] = []
    assert (PARTS_REPORTS / "decisions" / "deck.yaml").is_file()
    assert (PARTS_REPORTS / "availability" / "deck.yaml").is_file()
    for cards in PARTS_REPORTS.rglob("cards.yaml"):
        violations.append(f"{cards.relative_to(ROOT)}: cards.yaml forbidden under parts/reports/")
    for py in _iter_py(PARTS_REPORTS):
        tree = ast.parse(py.read_text(), filename=str(py))
        for mod in _ast_imports(tree):
            if mod == "cardkit" or mod.startswith("cardkit.") or mod.endswith(".cardkit"):
                violations.append(f"{py.relative_to(ROOT)}: imports cardkit ({mod})")
    assert violations == [], "Rule 10 violations in parts/reports/:\n" + "\n".join(violations)


# ---------------------------------------------------------------------------- Rule 11: pytest config & @pytest.mark.sim
def test_rule11_pyproject_excludes_sim_and_includes_analysis():
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text())
    ini = cfg["tool"]["pytest"]["ini_options"]
    assert ini["testpaths"] == ["tests", "analysis"]
    assert "not sim" in ini.get("addopts", "")
    assert "archive" in ini.get("norecursedirs", [])
    assert "build" in ini.get("norecursedirs", [])


def test_rule11_simulator_tests_carry_sim_marker():
    violations: list[str] = []
    test_files = [
        *sorted(TESTS.glob("test_*.py")),
        *sorted(ANALYSIS.glob("*/tests/test_*.py")),
    ]
    for tf in test_files:
        if tf.name in ("test_architecture.py", "test_run_sim_gui.py"):
            continue
        text = tf.read_text()
        if SIM_EXEC_RE.search(text):
            if "pytest.mark.sim" not in text:
                violations.append(f"{tf.relative_to(ROOT)}: calls simulator without @pytest.mark.sim")
    assert violations == [], "Rule 11 violations:\n" + "\n".join(violations)


# ---------------------------------------------------------------------------- Rules 2, 3, 4, 5, 8, 9 (Step 2)
def test_rule2_3_5_handovers_valid_owned_and_acyclic():
    errs = HO.validate_all()
    assert errs == [], "Hand-over validation errors (Rules 2/3/5):\n" + "\n".join(errs)


def test_rule4_populated_domains_are_fresh():
    doms = AN.populated_domains()
    stale, details = AN.check_stale(doms)
    errs = [f"{d}: {p}" for d in stale for p in details[d]]
    assert errs == [], "Stale analysis domains (Rule 4):\n" + "\n".join(errs)


def _freshness_input_paths(dom_dir: Path) -> list[str]:
    """Resolve `inputs:` entries in `analysis/<dom>/freshness.yaml` to repo-relative POSIX strings."""
    fyaml = dom_dir / "freshness.yaml"
    if not fyaml.is_file():
        return []
    cfg = yaml.safe_load(fyaml.read_text()) or {}
    out: list[str] = []
    for pat in cfg.get("inputs", []) or []:
        matches = list(dom_dir.glob(pat))
        if not matches:
            cand = (dom_dir / pat).resolve()
            matches = [cand]
        for m in matches:
            try:
                out.append(m.resolve().relative_to(ROOT.resolve()).as_posix())
            except ValueError:
                out.append(m.resolve().as_posix())
    return out


def _shared_modules_used(dom_dir: Path) -> set[str]:
    """Every `analysis/_shared/` module the domain's models import, followed through the shared modules themselves."""
    shared = ANALYSIS / "_shared"

    def targets(py: Path) -> set[Path]:
        found: set[Path] = set()
        pkg = py.parent.relative_to(ROOT).parts
        for node in ast.walk(ast.parse(py.read_text(), filename=str(py))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                stem = ".".join(pkg[: len(pkg) - node.level + 1]) if node.level else ""
                mod = ".".join(x for x in (stem, node.module) if x)
                names = [mod, *(f"{mod}.{a.name}" for a in node.names)]
            else:
                continue
            for n in names:
                if n.startswith("analysis._shared."):
                    p = ROOT / Path(*n.split("."))
                    found |= {q for q in (p.with_suffix(".py"), p / "__init__.py") if q.is_file()}
        return found

    todo = {t for py in _iter_py(dom_dir) if "tests" not in py.relative_to(dom_dir).parts for t in targets(py)}
    seen: set[Path] = set()
    while todo:
        py = todo.pop()
        if py not in seen:
            seen.add(py)
            todo |= targets(py) - seen
    # `__init__.py` files are package plumbing without data; listing them would make every domain stale with each new package.
    return {p.relative_to(ROOT).as_posix() for p in seen if p.is_relative_to(shared) and p.name != "__init__.py"}


def test_rule4_no_wildcard_over_shared_files():
    """A wildcard over `_shared/` or `spec/` makes a domain stale whenever another domain (or lane) adds a file there."""
    bad = [
        f"analysis/{dom}: {pat}"
        for dom in AN.populated_domains()
        for pat in (yaml.safe_load((ANALYSIS / dom / "freshness.yaml").read_text()) or {}).get("inputs") or []
        if any(c in pat for c in "*?[") and ("_shared/" in pat or "/spec/" in pat)
    ]
    # The same in code: a globbed producer hash would rewrite the hand-over, and with it every consumer's inputs.
    bad += [
        f"{py.relative_to(ROOT)}:{n}: {line.strip()}"
        for dom in AN.populated_domains()
        for py in _iter_py(ANALYSIS / dom)
        for n, line in enumerate(py.read_text().splitlines(), 1)
        if "_shared" in line and ".glob(" in line
    ]
    assert bad == [], "name each shared input in freshness.yaml and in the producer hash:\n" + "\n".join(bad)


def test_rule4_freshness_input_coverage_guards():
    """Rule 4: domains reading PCB geometry (`board`), `parts/out/`, or `spec/firmware/` must hash them in freshness.yaml."""
    violations: list[str] = []
    for dom in AN.populated_domains():
        dom_dir = ANALYSIS / dom
        reads_board = False
        reads_parts_out = False
        reads_firmware = False
        for py in _iter_py(dom_dir):
            if "tests" in py.relative_to(dom_dir).parts:
                continue
            tree = ast.parse(py.read_text(), filename=str(py))
            for mod in _ast_imports(tree):
                if mod == "analysis._shared.board" or mod.endswith(".board"):
                    reads_board = True
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module == "analysis._shared":
                    if any(a.name == "board" for a in node.names):
                        reads_board = True
            for lit in _ast_string_literals(tree):
                if "parts/out/" in lit or lit.rstrip("/") == "parts/out":
                    reads_parts_out = True
                if "spec/firmware/" in lit or lit.rstrip("/") == "spec/firmware":
                    reads_firmware = True
        inputs = _freshness_input_paths(dom_dir)
        for dep in sorted(_shared_modules_used(dom_dir) - set(inputs)):
            violations.append(f"analysis/{dom}: imports {dep} but freshness.yaml inputs: omits it")
        if reads_board and "kicad/fmcw3.kicad_pcb" not in inputs:
            violations.append(f"analysis/{dom}: imports board.py but freshness.yaml inputs: omits kicad/fmcw3.kicad_pcb")
        if reads_parts_out and not any(p.startswith("parts/out/") for p in inputs):
            violations.append(f"analysis/{dom}: reads parts/out/ but freshness.yaml inputs: omits consumed parts/out/* file(s)")
        if reads_firmware and not any(p.startswith("spec/firmware/") for p in inputs):
            violations.append(f"analysis/{dom}: reads spec/firmware/ but freshness.yaml inputs: omits spec/firmware/*")
    assert violations == [], "Rule 4 freshness input-coverage violations:\n" + "\n".join(violations)


def test_rule6_populated_domains_have_set_smoke_test():
    """Step 3 CLI smoke guard: every populated domain with run.py/survey.py has a `--set` smoke test in tests/."""
    violations: list[str] = []
    for dom in AN.populated_domains():
        dom_dir = ANALYSIS / dom
        if not ((dom_dir / "run.py").is_file() or (dom_dir / "survey.py").is_file()):
            continue
        tfiles = sorted((dom_dir / "tests").glob("test_*.py")) if (dom_dir / "tests").is_dir() else []
        if not any("--set" in tf.read_text() for tf in tfiles):
            violations.append(f"analysis/{dom}/tests/: missing a `--set` what-if CLI smoke test")
    assert violations == [], "CLI smoke violations:\n" + "\n".join(violations)


def test_rule8_deep_structure_valid():
    """Rule 8 structural check (stage-aware: `--breadth-only` is enforced by Step 4 directive gates, not global pytest)."""
    errs: list[str] = []
    for dom in AN.populated_domains():
        errs.extend(AN.check_deep_rule8(dom, breadth_only=False))
    assert errs == [], "Deep-dive structure errors (Rule 8):\n" + "\n".join(errs)


def test_rule9_survey_flagging_and_findings_valid():
    errs: list[str] = []
    for dom in AN.populated_domains():
        errs.extend(AN.check_survey_rule9(dom))
    assert errs == [], "Survey flagging errors (Rule 9):\n" + "\n".join(errs)


def test_brd14_started_directives_have_a_commit_for_every_step():
    """brd-14 step 3: a directive that is running, awaiting review or blocked has a `<id> step N` commit for each of its steps
    (tools/steps.py). Directives finished before the checks (spec/gates.yaml) are skipped."""
    import gates as GATES
    import steps as STEPS

    earlier = GATES.earlier_directives()
    # `friday start` leaves Status at `approved` and records the running directive in .git/friday-active, so the
    # active directive is checked whatever its Status line says.
    active = GATES.active_directive(ROOT)
    violations: list[str] = []
    for p in sorted((ROOT / "docs" / "directives").glob("*.md")):
        m = re.search(r"^Status:\s*(.+?)\s*$", p.read_text(), re.M)
        status = m.group(1).lower() if m else ""
        started = status.startswith(("running@", "blocked:")) or status == "awaiting review" or p.stem == active
        if p.stem in earlier or status == "done" or not started:
            continue
        skip, missing = STEPS.check(ROOT, p.stem)
        violations += [f"{p.stem}: {x}" for x in missing]
    assert violations == [], "directives with a step that has no commit (tools/steps.py --check <id>):\n" + "\n".join(violations)


# ---- brd-14 steps 5 and 8: guards on the tests and the audit record of every checked populated domain ----------------

def test_brd14_active_directive_reads_the_friday_marker(tmp_path):
    import gates as GATES

    assert GATES.active_directive(tmp_path) is None                       # no .git
    (tmp_path / ".git").mkdir()
    assert GATES.active_directive(tmp_path) is None                       # no marker
    (tmp_path / ".git" / "friday-active").write_text('{"id": "brd-09"}')
    assert GATES.active_directive(tmp_path) == "brd-09"
    for bad in ("not json", "[]", '{"id": 9}', "{}"):
        (tmp_path / ".git" / "friday-active").write_text(bad)
        assert GATES.active_directive(tmp_path) is None, bad
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / ".git").write_text("gitdir: ../elsewhere\n")                    # a worktree: `.git` is a file
    assert GATES.active_directive(wt) is None


def test_brd14_the_earlier_lists_are_pinned():
    """spec/gates.yaml names what the brd-14 checks skip. Only the user extends these lists; the user changes this test in
    the same commit."""
    import gates as GATES

    data = GATES._load(ROOT)
    assert data.get("earlier_domains") == ["power", "layout", "thermal"], "only the user extends earlier_domains (and this test with it)"
    assert data.get("earlier_directives") == ["brd-01", "brd-07", "brd-02"], "only the user extends earlier_directives (and this test with it)"


def _checked_domains() -> list[str]:
    import gates as GATES

    return [d for d in AN.populated_domains() if GATES.checked(d)]


def _guard(rule) -> None:
    import test_guards as TG

    errs = [e for d in _checked_domains() for e in getattr(TG, rule)(d, ROOT)]
    assert errs == [], f"tools/test_guards.py {rule}:\n" + "\n".join(errs)


def test_brd14_every_model_is_imported_by_a_domain_test():
    _guard("models_unimported")


def test_brd14_every_evaluation_has_a_handcheck_test():
    _guard("missing_handchecks")


def test_brd14_handchecks_use_nothing_from_the_domain_models():
    _guard("handcheck_uses_models")


def test_brd14_domain_tests_do_not_assert_on_card_layout_or_finding_wording():
    _guard("layout_or_wording")


def test_brd14_audit_yaml_is_valid_and_present_once_the_directive_is_awaiting_review_or_done():
    import audit as AUDIT

    errs: list[str] = []
    for d in _checked_domains():
        p = ROOT / "docs" / "directives" / f"{AN.DIRECTIVE_MAP[d]}.md"
        m = re.search(r"^Status:\s*(.+?)\s*$", p.read_text(), re.M) if p.is_file() else None
        status = m.group(1).lower() if m else ""
        errs += AUDIT.problems(d, ROOT, require_present=status in ("done", "awaiting review"))
    assert errs == [], "audit.yaml problems (tools/audit.py --check <domain>):\n" + "\n".join(errs)


BARE_DOMAIN_MODULES = "survey|run|publish|views|diagrams|manifests|models"


def bare_domain_imports(text: str) -> list[re.Match]:
    """`import survey` / `from models import x` at any indentation (inside a function too), but not `from analysis.<d> import
    survey`, `import survey_helpers` or `import models.x as y` of a longer name."""
    return list(re.finditer(rf"^[ \t]*(?:import|from)[ \t]+({BARE_DOMAIN_MODULES})\b(?![_.\w])", text, re.M)) + \
        list(re.finditer(rf"^[ \t]*(?:import|from)[ \t]+({BARE_DOMAIN_MODULES})\.\w+", text, re.M))


def test_brd14_bare_import_guard_catches_indented_imports_only_of_the_bare_names():
    hit = lambda t: [m.group(1) for m in bare_domain_imports(t)]  # noqa: E731
    assert hit("import manifests\n") == ["manifests"]
    assert hit("def f():\n    import manifests\n") == ["manifests"]
    assert hit("def f():\n\tfrom models import x\n") == ["models"]
    assert hit("    import survey as s\n") == ["survey"]
    assert hit("from analysis.thermal import survey\n") == []
    assert hit("    from analysis.thermal.models import x\n") == []
    assert hit("import survey_helpers\n") == []
    assert hit("    import runner, models_x\n") == []
    assert hit("# import survey\nx = 'import survey'\n") == []


def test_brd14_domain_tests_are_packages_and_import_their_domain_by_name():
    """brd-14 step 5: the whole suite runs in one pytest process, so two domains may hold a test file of the same name.
    That works only when each `analysis/<domain>/tests/` is a package (`__init__.py`) and a test imports its domain's
    modules as `analysis.<domain>.<module>`, never by a bare name another domain also has (`import survey`)."""
    bad: list[str] = []
    for d in sorted((ROOT / "analysis").glob("*/tests")):
        if not any(d.glob("test_*.py")):
            continue
        if not (d / "__init__.py").is_file():
            bad.append(f"{d.relative_to(ROOT)}: no __init__.py")
        for f in sorted(d.glob("*.py")):
            bad += [f"{f.relative_to(ROOT)}: bare `{m.group(0)}`; import analysis.{d.parent.name}.{m.group(1)}"
                    for m in bare_domain_imports(f.read_text())]
    assert bad == [], "domain tests that collide when the whole suite runs:\n" + "\n".join(bad)
