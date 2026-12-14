"""rx1-03 step 2: the AD9237 symbol and footprint match the datasheet.

Symbol: kicad-1rx/libs/fmcw3.lib, checked against the pin table (Table 6, p.8, Rev. C).
Footprint: KiCad's Package_DFN_QFN QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm, checked against the
CP-32-7 outline (Figure 47, p.22): 5.0 mm square body, 0.50 mm pitch, 3.10 mm square exposed pad
(2.95 to 3.25), leads 0.18 to 0.30 wide and 0.30 to 0.50 long.
"""
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "kicad-1rx" / "libs" / "fmcw3.lib"
FP_NAME = "QFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm"

# Datasheet Table 6: pin number -> mnemonic, plus the expected electrical type.
PINS = {
    1: ("MODE2", "I"), 2: ("CLK", "I"), 3: ("~OE", "I"), 4: ("PDWN", "I"), 5: ("GC", "I"),
    6: ("DNC", "N"), 7: ("D0", "O"), 8: ("D1", "O"), 9: ("D2", "O"), 10: ("D3", "O"),
    11: ("D4", "O"), 12: ("D5", "O"), 13: ("D6", "O"), 14: ("D7", "O"), 15: ("DGND", "W"),
    16: ("DRVDD", "W"), 17: ("D8", "O"), 18: ("D9", "O"), 19: ("D10", "O"), 20: ("D11", "O"),
    21: ("OTR", "O"), 22: ("MODE", "I"), 23: ("SENSE", "I"), 24: ("VREF", "B"),
    25: ("REFB", "P"), 26: ("REFT", "P"), 27: ("AVDD", "W"), 28: ("AGND", "W"),
    29: ("VIN+", "I"), 30: ("VIN-", "I"), 31: ("AGND", "W"), 32: ("AVDD", "W"),
    33: ("EP", "W"),
}


def _symbol_pins():
    text = LIB.read_text(encoding="utf-8")
    m = re.search(r"^DEF AD9237 .*?^ENDDEF$", text, re.S | re.M)
    assert m, "AD9237 symbol missing from kicad-1rx/libs/fmcw3.lib"
    pins = {}
    for line in m.group(0).splitlines():
        if line.startswith("X "):
            f = line.split()
            num = int(f[2])
            assert num not in pins, f"duplicate pin {num}"
            pins[num] = (f[1], f[-1])
    return m.group(0), pins


def test_symbol_pins_match_datasheet_table():
    _, pins = _symbol_pins()
    assert pins == PINS


def test_symbol_footprint_field_names_the_kicad_footprint():
    body, _ = _symbol_pins()
    assert f"Package_DFN_QFN:{FP_NAME}" in body


def _footprint_file():
    cands = []
    if os.environ.get("KICAD10_FOOTPRINT_DIR"):
        cands.append(Path(os.environ["KICAD10_FOOTPRINT_DIR"]))
    cands += [Path("/usr/share/kicad/footprints"), Path("/usr/local/share/kicad/footprints")]
    for c in cands:
        f = c / "Package_DFN_QFN.pretty" / f"{FP_NAME}.kicad_mod"
        if f.exists():
            return f
    pytest.skip("KiCad footprint library not installed")


def test_footprint_matches_cp_32_7_drawing():
    # Normalise: KiCad 10 writes quoted names and one token per line, older files do not.
    text = _footprint_file().read_text().replace('"', '')
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\( ", "(", text)
    text = re.sub(r" \)", ")", text)
    pads = {}
    for m in re.finditer(
            r'\(pad (\S*) smd (\w+) \(at ([^\s)]+) ([^\s)]+)\) \(size ([^\s)]+) ([^\s)]+)\)',
            text):
        name, _shape, x, y, w, h = m.groups()
        if name:
            pads[name] = tuple(float(v) for v in (x, y, w, h))
    assert sorted(pads, key=int) == [str(i) for i in range(1, 34)]

    # Pin 1 top left, counter-clockwise: 1-8 left (top to bottom), 9-16 bottom, 17-24 right
    # (bottom to top), 25-32 top (right to left). 8 leads per side at 0.50 mm pitch.
    for i in range(8):
        left, bottom, right, top = (pads[str(8 * k + 1 + i)] for k in range(4))
        assert left[0] == pytest.approx(-2.4375) and left[1] == pytest.approx(-1.75 + 0.5 * i)
        assert bottom[1] == pytest.approx(2.4375) and bottom[0] == pytest.approx(-1.75 + 0.5 * i)
        assert right[0] == pytest.approx(2.4375) and right[1] == pytest.approx(1.75 - 0.5 * i)
        assert top[1] == pytest.approx(-2.4375) and top[0] == pytest.approx(1.75 - 0.5 * i)

    # Lead pads: 0.25 mm wide (the drawing's lead width is 0.18 to 0.30) and 0.875 mm long, from
    # 2.0 mm to 2.875 mm from the centre: 0.5 mm under the 0.30-0.50 mm lead end of the 2.5 mm
    # half-body and 0.375 mm outside it for the solder fillet.
    for n in range(1, 33):
        x, y, w, h = pads[str(n)]
        short, long_ = sorted((w, h))
        assert short == pytest.approx(0.25) and long_ == pytest.approx(0.875)
        assert 0.18 <= short <= 0.30
        assert max(abs(x), abs(y)) + long_ / 2 == pytest.approx(2.875)

    # Exposed pad: 3.10 mm square (drawing 2.95 to 3.25), centred.
    x, y, w, h = pads["33"]
    assert (x, y) == (0.0, 0.0)
    assert w == pytest.approx(3.10) and h == pytest.approx(3.10)
    assert 2.95 <= w <= 3.25 and 2.95 <= h <= 3.25

    # Body outline on F.Fab is 5.0 mm square.
    xs, ys = [], []
    for chunk in text.split('(fp_')[1:]:
        # outline graphics only (lines and polygons); the first ')' closes (layer F.Fab)
        if chunk.split()[0] in ('line', 'poly') and re.search(r'\(layer F\.Fab\)', chunk[:400]):
            head = chunk.split('(layer F.Fab)')[0]
            for a, b in re.findall(r'\((?:xy|start|end) ([^\s)]+) ([^\s)]+)\)', head):
                xs.append(float(a))
                ys.append(float(b))
    assert xs
    assert max(xs) - min(xs) == pytest.approx(5.0)
    assert max(ys) - min(ys) == pytest.approx(5.0)
