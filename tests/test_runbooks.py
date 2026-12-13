"""Every analysis folder has a runbook README.md that follows analysis/RUNBOOK_TEMPLATE.md (par-19)."""
import re
import shlex
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
ANALYSIS = ROOT / "analysis"
SECTIONS = [
    "Rebuild everything",
    "Simulations and models",
    "Inputs and sources",
    "Outputs",
    "Tests",
    "Known gaps",
]
# The outline of the audit of 2026-12-12 (organization.md section (b)): required ahead of SECTIONS once the folder's
# coverage.yaml is not a draft (a folder without one keeps the six sections above).
SURVEY_SECTIONS = ["What this answers", "Survey", "Evaluation map", "Read in this order"]
SIM_SUFFIXES = {".asc", ".cir", ".net"}
FILE_EXT = r"py|sh|asc|cir|net|csv|json|yaml|yml|md|txt|kicad_sch|kicad_pcb|kicad_pro|pptx|pdf"
# Tools a command may name instead of a repo script.
EXTERNAL_TOOLS = {"kicad-cli", "pytest", "freerouting", "ngspice", "ltspice", "git", "make", "pandoc"}
# Generated or not committed: a path under these need not exist.
GENERATED = ("build/", "reports/", "runs/")
RUN_MODES = {"--docker", "--native", "--sim", "--sim-gui", "--print"}


def analysis_folders():
    return sorted(p for p in ANALYSIS.iterdir() if p.is_dir() and re.match(r"\d\d_", p.name))


def split_sections(text):
    """Map the title of each `## ` section to its body, in file order."""
    parts = re.split(r"^## +(.+?) *$", text, flags=re.M)
    return list(zip(parts[1::2], parts[2::2]))


def section_problems(text):
    titles = [t for t, _ in split_sections(text)]
    missing = [s for s in SECTIONS if s not in titles]
    if missing:
        return [f"missing sections: {missing}"]
    order = [t for t in titles if t in SECTIONS]
    return [] if order == SECTIONS else [f"sections out of order: {order}"]


def survey_section_problems(text):
    """The four sections of the survey-first outline, in order, before 'Rebuild everything'."""
    titles = [t for t, _ in split_sections(text)]
    missing = [s for s in SURVEY_SECTIONS if s not in titles]
    if missing:
        return [f"missing survey-first sections: {missing}"]
    order = [t for t in titles if t in SURVEY_SECTIONS]
    if order != SURVEY_SECTIONS:
        return [f"survey-first sections out of order: {order}"]
    if "Rebuild everything" in titles and titles.index(SURVEY_SECTIONS[-1]) > titles.index("Rebuild everything"):
        return ["the survey-first sections come before 'Rebuild everything'"]
    return []


def survey_ready(folder):
    """True when the folder has a coverage.yaml that is not a draft (`survey: draft`)."""
    p = folder / "coverage.yaml"
    if not p.exists():
        return False
    return str((yaml.safe_load(p.read_text()) or {}).get("survey", "normal")) != "draft"


def command_lines(text):
    """Command lines: lines of fenced blocks, and inline code spans that start with ./run."""
    cmds, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            if line.strip() and not line.lstrip().startswith("#"):
                cmds.append(line.strip())
        else:
            cmds += re.findall(r"`(\./run [^`]+)`", line)
    return cmds


def _exists(token, folder):
    token = token.strip("\"'(),;:")
    if not token or any(c in token for c in "*<>{}$|") or "NN" in token or "..." in token:
        return True
    if token.startswith(GENERATED) or re.match(r"analysis/[^/]+/build/", token):   # an analysis's own build output
        return True
    rel = token.rstrip("/")
    return (ROOT / rel).exists() or (folder / rel).exists()


def command_problems(cmd, folder):
    """A command names an existing script or tool, and every path it carries exists."""
    try:
        words = shlex.split(cmd)
    except ValueError:
        return [f"unparsable command: {cmd}"]
    # a nested `sh -c "..."` is checked on its inner text too
    inner = [w for w in words if " " in w]
    words = [w for w in words if " " not in w] + [x for w in inner for x in w.split()]
    words = [w for w in words if w not in RUN_MODES and w not in ("uv", "run", "python3", "python", "sh", "-c", "xvfb-run", "-a", "-u")]
    probs, named = [], False
    for w in words:
        if w.startswith("-"):
            continue
        if re.search(rf"\.({FILE_EXT})$", w) or "/" in w:
            if not _exists(w, folder):
                probs.append(f"path does not exist: {w}  (in: {cmd})")
            elif re.search(r"\.(py|sh)$", w):
                named = True
        elif w in EXTERNAL_TOOLS:
            named = True
    if not named and not probs:
        probs.append(f"command names no existing script or tool: {cmd}")
    return probs


def path_problems(text, folder):
    """Every repo path written as an inline code span exists."""
    probs = []
    for span in re.findall(r"`([^`\n]+)`", text):
        if span.startswith(".") or " " in span:  # a bare extension like `.asc`, or a command
            continue
        has_dir = "/" in span
        code = re.search(r"\.(py|sh|asc|cir|net)$", span)
        data = re.search(rf"\.({FILE_EXT})/?$", span)
        if not (has_dir and (data or span.endswith("/") or span.split("/")[0] in {p.name for p in ROOT.iterdir()})) and not code:
            continue
        if not _exists(span, folder):
            probs.append(f"path does not exist: {span}")
    return probs


def sim_files(folder):
    """LTspice/ngspice files and openEMS scripts kept in the folder."""
    found = []
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder).parts
        if not p.is_file() or "build" in rel or "__pycache__" in rel:
            continue
        if p.suffix in SIM_SUFFIXES:
            found.append(p)
        elif p.suffix == ".py" and re.search(r"^\s*(import|from)\s+(openEMS|CSXCAD)\b", p.read_text(), re.M):
            found.append(p)
    return found


def sim_problems(text, folder):
    sims = dict(split_sections(text)).get("Simulations and models", "")
    return [f"simulation file not listed under 'Simulations and models': {p.relative_to(folder)}"
            for p in sim_files(folder) if p.name not in sims]


def deck_problems(folder):
    deck = folder / "deck.yaml"
    if not deck.exists():
        return []
    slides = (yaml.safe_load(deck.read_text()) or {}).get("slides", [])
    if any("how to reproduce" in str(s.get("title", "")).lower() for s in slides):
        return []
    return ['deck.yaml has no "How to reproduce" slide']


def runbook_problems(folder):
    readme = folder / "README.md"
    if not readme.exists():
        return ["no README.md runbook (see analysis/RUNBOOK_TEMPLATE.md)"]
    text = readme.read_text()
    probs = section_problems(text)
    if survey_ready(folder):
        probs += survey_section_problems(text)
    probs += path_problems(text, folder)
    for cmd in command_lines(text):
        probs += command_problems(cmd, folder)
    probs += sim_problems(text, folder)
    probs += deck_problems(folder)
    return probs


@pytest.mark.parametrize("folder", analysis_folders(), ids=lambda p: p.name)
def test_runbook(folder):
    probs = runbook_problems(folder)
    assert not probs, f"{folder.name}/README.md:\n  " + "\n  ".join(probs)


def test_analysis_folders_found():
    assert len(analysis_folders()) >= 12


def test_template_has_the_sections_in_order():
    text = (ANALYSIS / "RUNBOOK_TEMPLATE.md").read_text()
    assert section_problems(text) == []
    assert survey_section_problems(text) == []


def test_survey_sections_are_required_only_once_the_survey_is_not_a_draft(tmp_path):
    assert survey_section_problems(GOOD)
    full = "\n".join(f"## {s}\n\ntext\n" for s in SURVEY_SECTIONS) + GOOD
    assert survey_section_problems(full) == []
    assert survey_section_problems(GOOD + "\n".join(f"## {s}\n\ntext\n" for s in SURVEY_SECTIONS))
    assert not survey_ready(tmp_path)
    (tmp_path / "coverage.yaml").write_text("survey: draft\n")
    assert not survey_ready(tmp_path)
    (tmp_path / "coverage.yaml").write_text("survey: normal\n")
    assert survey_ready(tmp_path)


def test_analysis_readme_points_to_template():
    assert "RUNBOOK_TEMPLATE.md" in (ANALYSIS / "README.md").read_text()


# The checker itself, on small synthetic runbooks.
GOOD = "\n".join(f"## {s}\n\ntext\n" for s in SECTIONS)


def test_checker_accepts_sections_and_rejects_missing_or_misordered():
    assert section_problems(GOOD) == []
    assert section_problems(GOOD.replace("## Outputs", "## Results"))
    swapped = GOOD.replace("## Outputs", "## @@").replace("## Tests", "## Outputs").replace("## @@", "## Tests")
    assert section_problems(swapped)


def test_checker_commands(tmp_path):
    ok = "./run uv run pytest tests/test_runbooks.py -q"
    assert command_problems(ok, tmp_path) == []
    assert command_problems("./run tools/build_report.py analysis/00_baseline", tmp_path) == []
    assert command_problems("./run --native python3 tools/nope.py", tmp_path)
    assert command_problems("./run --sim-gui ltspice analysis/00_baseline/x.asc", tmp_path)
    assert command_problems("./run frobnicate", tmp_path)
    assert command_problems('./run --sim sh -c "xvfb-run -a python3 -u tools/nope.py"', tmp_path)


def test_checker_paths_and_sims(tmp_path):
    assert path_problems("see `tools/build_report.py` and `sim/x.json`", ROOT / "analysis" / "00_baseline")
    assert path_problems("see `tools/build_report.py` and `build/x.png`", tmp_path) == []
    (tmp_path / "m.asc").write_text("Version 4")
    assert sim_problems(GOOD, tmp_path)
    listed = GOOD.replace("## Simulations and models\n", "## Simulations and models\n\n`m.asc`\n")
    assert sim_problems(listed, tmp_path) == []
    (tmp_path / "em.py").write_text("import openEMS\n")
    assert any("em.py" in p for p in sim_problems(listed, tmp_path))


def test_checker_deck(tmp_path):
    (tmp_path / "deck.yaml").write_text("slides:\n- title: Question\n")
    assert deck_problems(tmp_path)
    (tmp_path / "deck.yaml").write_text("slides:\n- title: How to reproduce\n")
    assert deck_problems(tmp_path) == []
