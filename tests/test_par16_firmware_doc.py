"""par-16 step 8: the records match the schematic.

  - docs/firmware-adc-change.md: every row of its three U30 pin-map tables (ball, net, old ADC pin,
    new ADC pin) equals the netlist before par-16 (ef3ebfa) and in the working tree, and the XDC block
    lists exactly the port A balls of the table;
  - docs/board-changes.md: a row marked applied with the par-16 step 6 commit exists for U8, U39
    (RT9013-30GB(Z00), C130823), the F3a parts, the straps, the series resistors, the VCM divider, the
    reference and supply caps, the F4e diodes and the removed parts; every ref of
    parts/adc2rx_changes.csv appears in one of those rows.
"""
import csv
import re

import pytest

from test_par16_adc import CHANGES, ROOT, nl  # noqa: F401  (nl is a fixture)

DOC = ROOT / "docs" / "firmware-adc-change.md"
BOARD = ROOT / "docs" / "board-changes.md"
STEP6 = "4e30259"


def _tables():
    rows = []
    for line in DOC.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == 5 and cells[1] and re.fullmatch(r"[A-Z]+\d+", cells[1]):
            rows.append(cells)
    return rows


def _pin(cell):
    m = re.search(r"\((\d+)\)", cell)
    return m.group(1) if m else None


def _u8_pin_on(nets, net_of_ref_pin, net, cross):
    """pin of U8 on `net`, or through the series element: cross = 'array' or 'disc'."""
    direct = [p for r, p in nets[net] if r == "U8"]
    if direct:
        return direct[0]
    for r, p in nets[net]:
        if cross == "array" and r.startswith("RN"):
            other = str(9 - int(p))
            n2 = net_of_ref_pin[(r, other)]
            return [q for rr, q in nets[n2] if rr == "U8"][0]
        if cross == "disc" and r in ("R309", "R310"):
            n2 = net_of_ref_pin[(r, "1")]
            return [q for rr, q in nets[n2] if rr == "U8"][0]
    return None


def test_pin_map_tables_match_netlists(nl):
    before, after = nl
    rows = _tables()
    assert len(rows) == 13 + 13 + 4
    for signal, ball, net, old, new in rows:
        cross = "array" if "adc_data" in signal else ("disc" if signal.startswith("adc_of") else None)
        assert after["net_of"][("U30", ball)] == net, (signal, ball)
        assert _u8_pin_on(after["nets"], after["net_of"], net, cross) == _pin(new), (signal, new)
        if old.startswith("none"):
            assert before["net_of"][("U30", ball)].startswith("unconnected-"), (signal, ball)
        else:
            assert before["net_of"][("U30", ball)] == net, (signal, ball)
            assert [p for r, p in before["nets"][net] if r == "U8"] == [_pin(old)], (signal, old)


def test_xdc_block_lists_port_a_balls():
    text = DOC.read_text()
    xdc = dict(re.findall(r"PACKAGE_PIN (\w+)\s+IOSTANDARD LVCMOS33 \} \[get_ports \{ adc_data_a\[(\d+)\] \}\]", text))
    got = {int(i): b for b, i in xdc.items()}
    want = {int(s.split("[")[1].rstrip("]")): ball for s, ball, *_ in _tables() if s.startswith("adc_data_a[")}
    assert len(got) == 12 and got == want


def _board_rows():
    out = []
    for line in BOARD.read_text().splitlines():
        if line.startswith("|") and f"applied ({STEP6}, par-16 step 6" in line:
            out.append(line)
    return out


def test_board_changes_rows():
    rows = _board_rows()
    text = "\n".join(rows)
    assert len(rows) >= 9
    for need in ("AD9238BSTZ-65", "C514277", "RT9013-30GB(Z00)", "C130823", "R315", "D8-D12", "RN1-RN6",
                 "R311-R314", "C310", "R91, R92, R93, R20, R21", "DFS", "F3a", "F4e", "thermal", "Supply rejection"):
        assert need in text or need.lower() in text.lower(), need
    # every ref of the change list is named in an applied par-16 row (ranges expanded by hand below)
    with CHANGES.open(newline="") as fh:
        refs = {r["refs"] for r in csv.DictReader(fh)}
    covered = {"U8", "U39", "U30", "R15", "R315", "R21", "R91", "R92", "R93", "R20", "D8", "D9", "D10", "D11",
               "D12", "RN1", "RN2", "RN3", "RN4", "RN5", "RN6", "R309", "R310", "R311", "R312", "R313", "R314",
               "C217", "C218", "C19", "C20", "C220", "C22", "C222", "C310", "C311", "C312", "C313"}
    assert refs <= covered, refs - covered
    # refs that a row names only as the end of a range ("RN1-RN6", "R311-R314", "D8-D12")
    in_range = {"RN2", "RN3", "RN4", "RN5", "R312", "R313", "R314", "D9", "D10", "D11"}
    for ref in refs - in_range:
        assert re.search(rf"\b{ref}\b", text), ref
    for rng in ("RN1-RN6", "R311-R314", "D8-D12"):
        assert rng in text, rng
