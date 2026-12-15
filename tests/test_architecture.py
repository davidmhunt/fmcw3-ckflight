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
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analyze as AN  # noqa: E402
import handover as HO  # noqa: E402
ANALYSIS = ROOT / "analysis"
TOOLS = ROOT / "tools"
PARTS_REPORTS = ROOT / "parts" / "reports"
TESTS = ROOT / "tests"

DOMAINS = (
    "power",
    "thermal",
    "sequencing",
    "rf_chain",
    "if_adc",
    "supply_noise",
    "layout",
    "clocks",
    "digital_io",
    "spurs",
    "system",
)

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
    # Literal references to analysis/<domain>/ (excluding _shared and new_analysis scaffold templates)
    analysis_ref_re = re.compile(r"analysis/([a-z0-9_]+)/")
    for py in _iter_py(TOOLS):
        tree = ast.parse(py.read_text(), filename=str(py))
        for mod in _ast_imports(tree):
            parts = mod.split(".")
            if parts[0] == "analysis" and (len(parts) < 2 or parts[1] != "_shared"):
                violations.append(f"{py.relative_to(ROOT)}: imports {mod}")
        if py.name == "new_analysis.py":
            continue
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


def test_rule8_deep_structure_valid():
    errs: list[str] = []
    for dom in AN.populated_domains():
        errs.extend(AN.check_deep_rule8(dom, breadth_only=True))
    assert errs == [], "Deep-dive structure errors (Rule 8):\n" + "\n".join(errs)


def test_rule9_survey_flagging_and_findings_valid():
    errs: list[str] = []
    for dom in AN.populated_domains():
        errs.extend(AN.check_survey_rule9(dom))
    assert errs == [], "Survey flagging errors (Rule 9):\n" + "\n".join(errs)
