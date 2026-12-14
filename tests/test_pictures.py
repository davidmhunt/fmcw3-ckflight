"""tools/pictures.py (ana-10 step 1): the circuit diagram holds every element of the committed netlist or schematic,
labelled with its value and the refdes it stands for; the schematic crop and the board picture highlight the refs."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import pictures as pic  # noqa: E402

SIM = ROOT / "tests" / "fixtures" / "pictures"
LABELS = {"V1": "adapter (CON2)", "Lcable": "CON2 lead", "Rcable": "CON2 contact"}
CIRCUITS = [(SIM / "hotplug_jack.cir", ["V1", "Lcable", "Rcable", "C64"]),
            (SIM / "hotplug_input.cir", ["V1", "Lcable", "Rcable", "C64", "C60", "C61", "C62", "C70", "C71", "C89"])]


def _cir_names(path):
    return [ln.split()[0] for ln in path.read_text().splitlines()
            if ln.strip() and not ln.startswith(("*", "."))]


@pytest.mark.parametrize("path,expect", CIRCUITS)
@pytest.mark.parametrize("ext", [".cir", ".asc"])
def test_every_netlist_element_is_in_the_picture_with_its_value(tmp_path, path, expect, ext):
    src = path.with_suffix(ext)
    r = pic.circuit_diagram(src, tmp_path / "c.png", LABELS)
    assert (tmp_path / "c.png").stat().st_size > 5000
    # the elements of the committed .cir (read independently, line by line), all drawn, none extra
    assert sorted(_cir_names(path.with_suffix(".cir"))) == sorted(expect)
    assert sorted(r["elements"]) == sorted(expect)
    text = "\n".join(r["texts"])
    for name in expect:
        label = LABELS.get(name, name)
        assert label in text, f"{label} is not printed"
    els = pic.parse_circuit(src)
    for name, (kind, _, _, val) in els.items():
        assert pic.format_value(kind, val) in text, f"value of {name} not printed"


def test_parallel_parts_are_drawn_as_one_symbol_that_names_them_all(tmp_path):
    path, expect = CIRCUITS[1]
    plain = pic.circuit_diagram(path.with_suffix(".cir"), tmp_path / "p.png", LABELS)
    grouped = pic.circuit_diagram(path.with_suffix(".cir"), tmp_path / "g.png", LABELS, group_parallel=True)
    assert sorted(grouped["elements"]) == sorted(expect) == sorted(plain["elements"])
    text = "\n".join(grouped["texts"])
    for name in expect:
        assert LABELS.get(name, name) in text
    assert "6 in parallel" in text and "C89" in text
    from PIL import Image
    assert Image.open(tmp_path / "g.png").width < 0.7 * Image.open(tmp_path / "p.png").width


def test_values_are_printed_with_units():
    assert pic.format_value("L", "1e-06") == "1 uH"
    assert pic.format_value("R", "0.1") == "100 mohm"
    assert pic.format_value("C", "2.2e-07") == "220 nF"
    assert pic.format_value("V", "PULSE(0 12.6 0 1n 1n 1)") == "step 0 to 12.6 V"
    assert pic.format_value("C", "Q=table(x,0,0,1,7e-06)") == "DC-bias charge table"


def test_a_circuit_that_is_not_a_ladder_is_refused(tmp_path):
    f = tmp_path / "x.cir"
    f.write_text("V1 a 0 5\nR1 a b 1\nR2 c d 1\nC1 b 0 1e-6\n.end\n")
    with pytest.raises(ValueError, match="not a ladder"):
        pic.circuit_diagram(f, tmp_path / "x.png")


needs_kicad = pytest.mark.skipif(not (shutil.which("kicad-cli") and shutil.which("gs")),
                                 reason="kicad-cli and Ghostscript needed (run through ./run)")


@needs_kicad
def test_schematic_crop_boxes_the_refs_on_their_sheet(tmp_path):
    r = pic.sch_crop(ROOT / "kicad" / "fmcw3.kicad_sch", ["C64", "FB11"], tmp_path / "s.png", tmp_path / "geom")
    assert r["instance"] == "power"
    assert r["refs"] == ["C64", "FB11"] and r["units"] >= 2
    assert (tmp_path / "s.png").stat().st_size > 10000


def _has_pcbnew():
    return any(subprocess.run([e, "-c", "import pcbnew"], capture_output=True).returncode == 0
               for e in (sys.executable, "/usr/bin/python3") if e)


@pytest.mark.skipif(not _has_pcbnew(), reason="pcbnew needed (./run --native or the tools image)")
def test_board_picture_marks_the_refs(tmp_path):
    r = pic.board_picture(ROOT / "kicad" / "fmcw3.kicad_pcb", ["U17", "U18"], tmp_path / "b.png", tmp_path / "geom",
                          zoom=12)
    assert r["refs"] == ["U17", "U18"] and len(r["boxes"]) == 2
    assert (tmp_path / "b.png").stat().st_size > 10000
    with pytest.raises(KeyError):
        pic.board_picture(ROOT / "kicad" / "fmcw3.kicad_pcb", ["ZZ99"], tmp_path / "z.png", tmp_path / "geom")
