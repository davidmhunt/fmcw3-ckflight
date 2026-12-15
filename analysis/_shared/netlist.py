"""Headless 2-RX KiCad netlist loader, cached by schematic content hash.

`kicad-cli sch export netlist` of `kicad/fmcw3.kicad_sch` (nothing is written under `kicad/` or the
repository; the schematic-hash cache lives in the system temp directory). Only the 2-RX board is read;
the 1-RX is shelved (goal `rx1-shelved`).

API
  schematic_hash(sch) -> sha256 hex digest of all `*.kicad_sch` files in `sch.parent`
  read(sch=SCH)       -> Netlist (cached in-process and on disk by schematic hash)
  Netlist.comps       {ref: dict(value, mpn, lcsc, fp, sheet)}
  Netlist.nets        {net: [(ref, pin), ...]}
  Netlist.byref       {ref: {pin: net}}
  ohms(text)          "4.7k" -> 4700.0     farads(text)  "4.7u" -> 4.7e-6
"""
import functools
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import whatif  # noqa: E402  (`--set REF=VALUE` replaces a part value for one run, ana-12 step 7)
SCH = ROOT / "kicad" / "fmcw3.kicad_sch"

_SI = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}


def _num(text):
    """'4.7k' / '100n' / '0' / '2R2'-free values of this schematic; the first number with its SI suffix."""
    m = re.match(r"^\s*([0-9.]+)\s*([pnumkKMG]?)", text)
    if not m:
        raise ValueError(f"not a value: {text!r}")
    return float(m.group(1)) * _SI[m.group(2)]


def ohms(text):
    return _num(text)


def farads(text):
    return _num(text)


def henries(text):
    return _num(text)


class Netlist:
    def __init__(self, comps, nets):
        self.comps, self.nets = comps, nets
        self.byref = {}
        for n, nodes in nets.items():
            for ref, pin in nodes:
                self.byref.setdefault(ref, {})[pin] = n

    def value(self, ref):
        return self.comps[ref]["value"]

    def net(self, ref, pin):
        return self.byref[ref][pin]

    def r(self, ref):
        """Resistance of a resistor of the netlist, ohms."""
        assert ref[0] == "R", ref
        return ohms(self.comps[ref]["value"])


def _tokens(text):
    return re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)


def parse(text):
    toks = _tokens(text)
    pos = 0

    def rd():
        nonlocal pos
        tk = toks[pos]
        pos += 1
        if tk == "(":
            lst = []
            while toks[pos] != ")":
                lst.append(rd())
            pos += 1
            return lst
        return tk.strip('"')

    tree = rd()
    sub = lambda n, k: [x for x in n if isinstance(x, list) and x and x[0] == k]
    comps = {}
    for c in sub(sub(tree, "components")[0], "comp"):
        d = {x[0]: x[1:] for x in c if isinstance(x, list)}
        fields = {}
        for f in sub(d.get("fields", []), "field"):
            name = [x for x in f if isinstance(x, list) and x[0] == "name"][0][1]
            rest = [x for x in f[1:] if isinstance(x, str)]
            fields[name] = rest[0] if rest else ""
        comps[d["ref"][0]] = dict(value=d.get("value", [""])[0],
                                  fp=d.get("footprint", [""])[0].split(":")[-1],
                                  mpn=fields.get("MPN", ""), lcsc=fields.get("LCSC", ""),
                                  sheet=d["sheetpath"][0][1] if "sheetpath" in d else "")
    nets = {}
    for n in sub(sub(tree, "nets")[0], "net"):
        name = [x for x in n if isinstance(x, list) and x[0] == "name"][0][1]
        nets[name] = [(x[1][1], x[2][1]) for x in n if isinstance(x, list) and x[0] == "node"]
    return comps, nets


def schematic_hash(sch=SCH) -> str:
    """SHA-256 over all *.kicad_sch files in sch.parent (order-independent by filename)."""
    p = pathlib.Path(sch).resolve()
    h = hashlib.sha256()
    files = sorted(p.parent.glob("*.kicad_sch"))
    if not files:
        files = [p]
    for f in files:
        h.update(f.name.encode("utf-8"))
        h.update(b"\0")
        h.update(f.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _cache_dir() -> pathlib.Path:
    return pathlib.Path(tempfile.gettempdir()) / "fmcw3_netlist_cache"


def export(sch=SCH, use_cache: bool = True):
    p = pathlib.Path(sch).resolve()
    cache_file = None
    if use_cache and p.is_file():
        try:
            cache_file = _cache_dir() / f"{schematic_hash(p)[:24]}.net"
            if cache_file.is_file():
                return Netlist(*parse(cache_file.read_text()))
        except OSError:
            cache_file = None
    out = pathlib.Path(tempfile.mkdtemp()) / "n.net"
    try:
        subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr",
                        "-o", str(out), str(p)], check=True, capture_output=True)
        text = out.read_text()
        if cache_file is not None:
            try:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                tmp = cache_file.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_text(text)
                os.replace(tmp, cache_file)
            except OSError:
                pass
        return Netlist(*parse(text))
    finally:
        shutil.rmtree(out.parent, ignore_errors=True)


@functools.lru_cache(maxsize=None)
def read(sch=SCH):
    nl = export(sch)
    whatif.apply_netlist(nl)
    return nl


def verify_spice_topology(
    nl: Netlist,
    *,
    parts: dict[str, dict[str, str]] | None = None,
    connections: dict[str, dict[str, str] | set[str] | list[str] | tuple[str, ...]] | None = None,
    cir_path: pathlib.Path | None = None,
    asc_path: pathlib.Path | None = None,
    optional_in_deck: set[str] | None = None,
) -> list[str]:
    """Verify SPICE deck assumptions (fitted MPN/footprint/value & pin-net topology) against live `kicad/`.

    Returns a list of mismatch strings (empty == exact match).
    - `parts`: `{ref: {mpn?, mpn_prefix?, mpn_contains?, fp?, fp_contains?, value?}}`
    - `connections`: `{ref: {pin: expected_net}}` or `{ref: {net_a, net_b}}` (exact set of connected nets)
    - `cir_path` / `asc_path`: checks that every non-DNP declared board `ref` (unless in `optional_in_deck`)
      appears as an identifier token in the committed `.cir` / `.asc` file.
    """
    errs: list[str] = []
    opt = set(optional_in_deck or ())
    checked_refs: set[str] = set()

    for ref, spec in (parts or {}).items():
        if ref not in nl.comps:
            errs.append(f"part {ref}: missing from live kicad/ netlist")
            continue
        comp = nl.comps[ref]
        if comp["value"].upper() != "DNP":
            checked_refs.add(ref)
        if "mpn" in spec and comp["mpn"] != spec["mpn"]:
            errs.append(f"part {ref}: expected MPN {spec['mpn']!r}, live kicad/ has {comp['mpn']!r}")
        if "mpn_prefix" in spec and not comp["mpn"].startswith(spec["mpn_prefix"]):
            errs.append(f"part {ref}: expected MPN prefix {spec['mpn_prefix']!r}, live kicad/ has {comp['mpn']!r}")
        if "mpn_contains" in spec and spec["mpn_contains"] not in comp["mpn"]:
            errs.append(f"part {ref}: expected MPN containing {spec['mpn_contains']!r}, live kicad/ has {comp['mpn']!r}")
        if "fp" in spec and comp["fp"] != spec["fp"]:
            errs.append(f"part {ref}: expected footprint {spec['fp']!r}, live kicad/ has {comp['fp']!r}")
        if "fp_contains" in spec and spec["fp_contains"] not in comp["fp"]:
            errs.append(f"part {ref}: expected footprint containing {spec['fp_contains']!r}, live kicad/ has {comp['fp']!r}")
        if "value" in spec and comp["value"] != spec["value"]:
            errs.append(f"part {ref}: expected value {spec['value']!r}, live kicad/ has {comp['value']!r}")

    for ref, conn in (connections or {}).items():
        if ref not in nl.byref:
            errs.append(f"topology {ref}: missing from live kicad/ netlist")
            continue
        if nl.comps.get(ref, {}).get("value", "").upper() != "DNP":
            checked_refs.add(ref)
        actual_pins = nl.byref[ref]
        if isinstance(conn, dict):
            for pin, expected_net in conn.items():
                got = actual_pins.get(str(pin))
                if got != expected_net:
                    errs.append(f"topology {ref} pin {pin}: expected net {expected_net!r}, live kicad/ has {got!r}")
        else:
            exp_nets = set(conn)
            got_nets = set(actual_pins.values())
            if got_nets != exp_nets:
                errs.append(f"topology {ref}: expected nets {sorted(exp_nets)}, live kicad/ has {sorted(got_nets)}")

    for label, fpath in (("cir", cir_path), ("asc", asc_path)):
        if fpath is None:
            continue
        p = pathlib.Path(fpath)
        if not p.is_file():
            errs.append(f"{label} file missing: {p}")
            continue
        text = p.read_text()
        for ref in sorted(checked_refs - opt):
            if not re.search(rf"(?<![A-Za-z0-9]){re.escape(ref)}(?![A-Za-z0-9])", text):
                errs.append(f"{label} ({p.name}): board part {ref} not found in committed deck")
    return errs


def assert_spice_topology(nl: Netlist, **kwargs) -> None:
    """Assert `verify_spice_topology(nl, **kwargs)` returns zero errors."""
    errs = verify_spice_topology(nl, **kwargs)
    assert errs == [], "SPICE-vs-KiCad topology/MPN mismatch:\n" + "\n".join(f"  - {e}" for e in errs)


if __name__ == "__main__":
    nl = read()
    print(f"{len(nl.comps)} parts, {len(nl.nets)} nets from {SCH.relative_to(ROOT)}")
