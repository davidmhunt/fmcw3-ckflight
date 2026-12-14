"""parts/apply_fields.py: field edits only (par-04 step 2). Everything runs on copies in tmp_path."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "parts"))
import apply_fields as af  # noqa: E402

# Sheets as committed at 81bf54b, before par-04 step 3 applied the fields to the live ones
# (git show 81bf54b:kicad/<sheet>.kicad_sch); the tests need a pre-apply state.
FIXTURES = ROOT / "tests" / "fixtures"
MIXER_PRE = FIXTURES / "mixer_pre_apply.kicad_sch"
RX_PRE = FIXTURES / "rx_pre_apply.kicad_sch"

FIELDS = {
    "U26": {"MPN": "5400BL15B0050001E", "Manufacturer": "Johanson", "LCSC": "C1"},
    "R22": {"MPN": "not in this sheet"},
}


def test_fields_added_and_nothing_else_changes(tmp_path):
    src = MIXER_PRE.read_text()
    sheet = tmp_path / "mixer.kicad_sch"
    sheet.write_text(src)
    old = sheet.read_text()
    new, changes = af.edit_text(old, FIELDS)
    assert {(r, f) for r, f, o, n in changes} == {
        ("U26", "MPN"), ("U26", "Manufacturer"), ("U26", "LCSC")}
    # removing exactly the new nodes gives back every original byte
    stripped = new
    for ref, f, o, n in changes:
        assert o == ""
        start = stripped.index(f'\n\t\t(property "{f}" "{n}"')
        end = af.close_of(stripped, stripped.index("(", start))
        stripped = stripped[:start] + stripped[end:]
    assert stripped == old
    # the same field set again is a no-op (idempotent)
    again, ch2 = af.edit_text(new, FIELDS)
    assert ch2 == [] and again == new
    # step 3 applied the real field set to the live sheet, so applying it again changes nothing
    live = (ROOT / "kicad" / "mixer.kicad_sch").read_text()
    assert af.edit_text(live, af.load_fields()["2rx"])[1] == []


def test_existing_field_only_has_its_value_replaced():
    src = MIXER_PRE.read_text()
    once, _ = af.edit_text(src, {"U26": {"MPN": "AAA"}})
    twice, ch = af.edit_text(once, {"U26": {"MPN": "BBB"}})
    assert ch == [("U26", "MPN", "AAA", "BBB")]
    assert twice == once.replace('"MPN" "AAA"', '"MPN" "BBB"')


def test_quotes_are_escaped():
    src = RX_PRE.read_text()
    new, ch = af.edit_text(src, {"R22": {"MPN": 'A"B'}})
    assert ch and '(property "MPN" "A\\"B"' in new
    assert af.edit_text(new, {"R22": {"MPN": 'A"B'}})[1] == []


def test_shared_symbol_of_a_twice_used_sheet():
    src = RX_PRE.read_text()
    refs = [r for r, _, _ in af.symbols(src)]
    assert any(set(r) >= {"C42", "C52"} for r in refs)
    _, ch = af.edit_text(src, {"C52": {"MPN": "X"}})
    assert [(r, f) for r, f, _, _ in ch] == [("C52", "MPN")]
    with pytest.raises(af.ApplyError, match="share one symbol"):
        af.edit_text(src, {"C42": {"MPN": "X"}, "C52": {"MPN": "Y"}})


def test_field_set_per_board():
    f = af.load_fields()
    assert f["2rx"]["U6"]["MPN"] == "PL133-37TI-R"
    assert f["1rx"]["U6"]["MPN"] == "PL133-37TC-R"
    assert f["1rx"]["U6"]["LCSC"] == "C626278" and "LCSC" not in f["2rx"]["U6"]
    # U45 of kicad-1rx keeps the 2-RX par-04 fields until rx1-03
    assert f["1rx"]["U45"] == f["2rx"]["U45"]
    assert f["2rx"]["U45"]["MPN"] == "LT6232CGN#PBF" and f["2rx"]["U45"]["LCSC"] == "C673022"
    # hand-solder parts, per board
    for board, refs in (("2rx", {"P1", "P2", "U15"}), ("1rx", {"P1", "U15"})):
        assert {r for r, v in f[board].items() if v.get("Assembly") == "hand-solder"} == refs
    # parts applied by a later directive and not-fitted parts get nothing here
    assert "U21" not in f["2rx"] and "L5" not in f["2rx"] and "R19" not in f["1rx"]
    # no field is empty
    assert all(v for b in f.values() for fs in b.values() for v in fs.values())


@pytest.fixture
def project_copy(tmp_path):
    """The project as of 81bf54b (before step 3 filled the fields): the live tree for everything
    but the schematics, and every .kicad_sch taken from that commit."""
    d = tmp_path / "kicad"
    shutil.copytree(ROOT / "kicad", d, ignore=shutil.ignore_patterns("*.kicad_pcb", "*-backups",
                                                                      "fp-info-cache", "*.lck"))
    git = ["git", "-C", str(ROOT)]
    r = subprocess.run(git + ["ls-tree", "--name-only", "81bf54b", "kicad/"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("commit 81bf54b not available")
    for p in d.glob("*.kicad_sch"):
        p.unlink()
    for name in r.stdout.split():
        if name.endswith(".kicad_sch"):
            blob = subprocess.run(git + ["show", f"81bf54b:{name}"], capture_output=True, check=True)
            (d / Path(name).name).write_bytes(blob.stdout)
    return d


def test_every_field_ref_is_placed(project_copy):
    f = af.load_fields()
    _, missing = af.plan(project_copy, f["2rx"])
    # refs shared with a twice-used sheet are placed through their instance reference
    assert missing == []


def test_dry_run_writes_nothing_and_apply_refuses_unless_closed(project_copy, capsys):
    before = {p.name: p.read_bytes() for p in project_copy.glob("*.kicad_sch")}
    # the project name must be one of the known directories, so use the real name on a symlink-free copy
    assert af.main(["--project", str(project_copy)], status_fn=lambda d: "closed") == 0
    assert {p.name: p.read_bytes() for p in project_copy.glob("*.kicad_sch")} == before
    assert af.main(["--project", str(project_copy), "--apply"], status_fn=lambda d: "ipc") == 3
    assert "refusing to write" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in project_copy.glob("*.kicad_sch")} == before
    assert af.main(["--project", str(project_copy), "--apply"], status_fn=lambda d: "other") == 3
    assert {p.name: p.read_bytes() for p in project_copy.glob("*.kicad_sch")} == before


def test_apply_on_copy_keeps_the_netlist(project_copy, tmp_path):
    """Apply to a copy of the whole project: kicad-cli reads it, the netlist is equal apart from
    the new fields, and the BOM has an MPN on the refs of the field set."""
    if shutil.which("kicad-cli") is None:
        pytest.skip("kicad-cli not on PATH")
    f = af.load_fields()["2rx"]

    def netlist(d, out):
        r = subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                            "-o", str(out), str(d / "fmcw3.kicad_sch")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return out.read_text()

    def strip(text):
        # drop the export's date header and the (field ...) and (property ...) entries of the new fields
        import re
        names = "|".join(re.escape(n) for n in af.FIELD_ORDER)
        s = r'"(?:[^"\\]|\\.)*"'
        text = re.sub(r"\(date [^\n]*\n", "", text)
        text = re.sub(rf'\n\t*\(field\n\t*\(name "(?:{names})"\) {s}\)', "", text)
        text = re.sub(rf'\n\t*\(property\n\t*\(name "(?:{names})"\)\n\t*\(value {s}\)\n\t*\)', "", text)
        return text

    before = netlist(project_copy, tmp_path / "before.net")
    assert af.main(["--project", str(project_copy), "--apply"], status_fn=lambda d: "closed") == 0
    after = netlist(project_copy, tmp_path / "after.net")
    # the apply really wrote fields: compare without the export date line
    import re
    nodate = lambda t: re.sub(r"\(date [^\n]*\n", "", t)  # noqa: E731
    assert nodate(before) != nodate(after)
    assert after.count('(name "MPN")') > before.count('(name "MPN")')
    assert strip(before) == strip(after)
    assert f"BLM18KG221SN1D" in after
