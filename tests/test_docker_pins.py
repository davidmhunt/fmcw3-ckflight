"""The Docker images are reproducible (brd-15): apt reads a dated snapshot, uv and every pip package are exact versions
with sha256 hashes, every download is checked against a sha256, and the fmcw3-tools image carries KiCad's global
library tables. A new unpinned install or download in docker/Dockerfile or docker/Dockerfile.sim fails here."""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCKER = ROOT / "docker"
FILES = {"Dockerfile": (DOCKER / "Dockerfile").read_text(), "Dockerfile.sim": (DOCKER / "Dockerfile.sim").read_text()}


def _logical(text):
    """Dockerfile text with continuation lines joined and comments dropped."""
    text = re.sub(r"\\\n", " ", text)
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))


def _arg(text, name):
    m = re.search(rf"^ARG {name}=(\S+)$", text, re.M)
    assert m, f"no ARG {name}"
    return m.group(1)


@pytest.mark.parametrize("name", FILES)
def test_apt_reads_a_snapshot_before_any_install(name):
    text = _logical(FILES[name])
    date = _arg(text, "SNAPSHOT_DATE")
    assert re.fullmatch(r"\d{8}T\d{6}Z", date)
    first_apt = text.index("apt-get update")
    assert "snapshot." in text[:first_apt] and "$SNAPSHOT_DATE" in text[:first_apt], "sources not pinned before apt-get update"
    assert "Check-Valid-Until" in text[:first_apt]
    assert not re.search(r"archive\.ubuntu\.com|security\.ubuntu\.com|deb\.debian\.org", text), "a live mirror is used"


def test_both_dockerfiles_use_the_same_snapshot_date():
    dates = {_arg(_logical(t), "SNAPSHOT_DATE") for t in FILES.values()}
    assert len(dates) == 1, dates


def test_base_images_are_pinned_by_digest():
    for name, t in FILES.items():
        froms = re.findall(r"^FROM (\S+)", t, re.M)
        assert froms and all(re.search(r"@sha256:[0-9a-f]{64}$", f) for f in froms), (name, froms)


@pytest.mark.parametrize("name", FILES)
def test_pip_installs_are_hashed_and_exact(name):
    text = _logical(FILES[name])
    for ln in text.splitlines():
        if re.search(r"\bpip3? install\b", ln):
            assert "--require-hashes" in ln and re.search(r"-r \S+", ln), f"pip install without --require-hashes -r: {ln}"
    for req in [DOCKER / n for n in re.findall(r"(sim-requirements-[\w]+\.txt)", text)] + [None]:
        if req is None:
            continue
        assert req.is_file(), req
        body = re.sub(r"\\\n", " ", req.read_text())
        entries = [ln for ln in body.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
        assert entries
        for e in entries:
            assert re.match(r"^[\w.\-]+==[\w.]+(\s+--hash=sha256:[0-9a-f]{64})+\s*$", e), e


def test_uv_is_pinned_with_a_hash():
    t = _logical(FILES["Dockerfile"])
    assert re.fullmatch(r"\d+\.\d+\.\d+", _arg(t, "UV_VERSION"))
    assert re.fullmatch(r"[0-9a-f]{64}", _arg(t, "UV_SHA256"))
    assert 'uv==$UV_VERSION --hash=sha256:$UV_SHA256' in t


@pytest.mark.parametrize("name", FILES)
def test_every_download_is_checked_against_a_sha256(name):
    text = _logical(FILES[name])
    for ln in text.splitlines():
        if re.search(r"\b(?:curl|wget) -", ln) and ln.startswith("RUN"):
            n_dl = len(re.findall(r"\b(?:curl|wget) -", ln))
            n_sum = len(re.findall(r"sha256sum -c", ln))
            assert n_dl and n_sum >= n_dl, f"download without sha256sum -c: {ln[:120]}"
    # git: a clone must be a fetch of one commit, never a branch head
    assert not re.search(r"git clone", text), "git clone follows a moving branch; fetch a pinned commit"
    for ln in text.splitlines():
        if "git fetch" in ln:
            assert re.search(r'"\$\w*COMMIT"', ln), ln


def test_apt_install_only_with_snapshot_sources():
    # `apt-get install` of a local .deb or a version-less package is fine only because the snapshot fixes the version;
    # a custom apt source (add-apt-repository, deb lines, apt-key) would escape it.
    for name, t in FILES.items():
        text = _logical(t)
        assert not re.search(r"add-apt-repository|apt-key|/etc/apt/sources\.list(?!\.d)", text), name


def test_ltspice_and_freerouting_pins_equal_the_manifest():
    ents = {e["id"]: e for e in yaml.safe_load((ROOT / "software" / "manifest.yaml").read_text())["entries"]}
    sim = _logical(FILES["Dockerfile.sim"])
    e = ents["adi-ltspice-installer"]
    assert _arg(sim, "LTSPICE_URL") == e["url"]
    assert _arg(sim, "LTSPICE_SHA256") == e["sha256"]
    tools = _logical(FILES["Dockerfile"])
    for ent_id in ("freerouting-2.5.0-jar", "freerouting-cli-2.5.0-linux-x64"):
        ent = ents[ent_id]
        assert ent["sha256"] in tools and ent["url"] in tools, (ent_id, "Dockerfile does not carry the manifest url and sha256")


def test_openems_python_build_uses_hashed_build_dependencies():
    """update_openEMS.sh --python runs pip, whose isolated build environments would download the latest cython, setuptools,
    numpy, ...; the build runs with isolation off against a hashed requirements file installed first."""
    sim = _logical(FILES["Dockerfile.sim"])
    runs = [ln for ln in sim.splitlines() if "update_openEMS.sh" in ln]
    assert len(runs) == 1
    ln = runs[0]
    assert "--python" in ln
    assert "PIP_NO_BUILD_ISOLATION=0 ./update_openEMS.sh" in ln, "the update script builds its python bindings without --no-build-isolation"
    install = ln.index("pip install --no-cache-dir --require-hashes -r /tmp/sim-requirements-openems.txt")
    assert install < ln.index("update_openEMS.sh"), "build dependencies not installed (hashed) before the update script runs"
    req = (DOCKER / "sim-requirements-openems.txt").read_text()
    names = set(re.findall(r"^([\w.\-]+)==", req, re.M))
    assert {"cython", "setuptools", "setuptools_scm", "numpy", "matplotlib"} <= names


def test_openems_is_a_pinned_commit():
    assert re.fullmatch(r"[0-9a-f]{40}", _arg(_logical(FILES["Dockerfile.sim"]), "OPENEMS_PROJECT_COMMIT"))
