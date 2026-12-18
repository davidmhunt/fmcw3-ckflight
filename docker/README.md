# docker/

Pinned Docker image `fmcw3-tools` for running ERC/DRC and the repo tooling reproducibly.
No KiCad GUI use. The simulation tools are in the separate `fmcw3-sim` image (`docker/Dockerfile.sim`).

Build: `docker build -t fmcw3-tools docker/` (the `./run` wrapper builds it on first use).

## Base image

`kicad/kicad:10.0.5` exists on Docker Hub (Debian 13 trixie, linux/amd64), so the exact tag
matching the native KiCad is used. It is pinned by index digest as well:

`sha256:182c8005cb775a2c448a4c18681d489f1ff472a761885eba3e08b07e3c0564de`

Added on top: Python 3.13, `uv`, `pandoc`, TeX Live (pdflatex, the PDF engine), `git`, `git-lfs`.

## Pinned versions (brd-15)

A rebuild on any machine installs the same versions:

- apt reads `snapshot.debian.org` (`fmcw3-tools`, Debian trixie) and `snapshot.ubuntu.com` (`fmcw3-sim`, Ubuntu noble;
  snapshot.debian.org holds Debian only) at one date, `ARG SNAPSHOT_DATE=20261217T000000Z` in both Dockerfiles.
  The base image's own apt sources are replaced and `Check-Valid-Until` is off (a snapshot's Release files expire).
  The Ubuntu snapshot is fetched without TLS peer verification (the base has no CA certificates yet); packages
  are still verified by the archive keyring.
- `uv` 0.13.9 (`UV_VERSION`, `UV_SHA256`: the PyPI wheel hash), installed with `pip --require-hashes`.
- `fmcw3-sim`: base `ubuntu:24.04@sha256:b70dd3c4...` (published 2026-12-14); pip packages in
  `docker/sim-requirements-{skrf,h5py,spicelib}.txt` (exact version plus every PyPI file hash: scikit-rf 2.2.0,
  numpy 2.5.5, scipy 1.18.1, pandas 3.1.1, h5py 3.16.0, spicelib 1.6.4, ...); openEMS-Project at commit
  `e361932a5053df131db3bce1c26f37727e774a79` (master of 2026-11-20); the LTspice installer by sha256 (the
  `adi-ltspice-installer` entry of `software/manifest.yaml`: ADI replaced the file on 2026-12-01, so the hash moved
  to `33b68384...`); Freerouting by sha256 as below.
- `fmcw3-sim` openEMS: its python build (`update_openEMS.sh --python`) runs pip with `PIP_NO_BUILD_ISOLATION=0`
  (pip reads the 0 as "disable isolation") against `docker/sim-requirements-openems.txt`, hashed build and runtime
  dependencies installed first (cython 3.3.2, setuptools 84.2.1, setuptools_scm 10.3.4, numpy 2.5.5, matplotlib
  3.11.2, ...), so pip's isolated build environments cannot fetch newer ones. Hashes are not given to pip as a
  constraints file because pip then refuses the local CSXCAD/openEMS directories. **`fmcw3-sim:candidate` is the
  pinned build; `fmcw3-sim:latest` is still the 2026-11-20 image until the two are compared** (a comparison run that
  is not part of brd-15), and only then is `latest` retagged.
- `tests/test_docker_pins.py` fails on an apt source that is not the snapshot, a `pip install` without
  `--require-hashes -r`, a download without `sha256sum -c`, a `git clone`, or a base image without a digest.

Moving the pin: choose a date at least as late as the base image(s), check
`curl -sIL http://snapshot.debian.org/archive/debian/<DATE>/dists/trixie/InRelease` answers 200 (and
`https://snapshot.ubuntu.com/ubuntu/<DATE>/dists/noble/InRelease`), set `SNAPSHOT_DATE` in both Dockerfiles to it,
rebuild under a candidate tag (`docker build -t fmcw3-tools:candidate -f docker/Dockerfile docker/`), compare
`checks/run_checks.sh` and the analysis checks with the candidate, then tag it `fmcw3-tools`.

## KiCad configuration

`KICAD_CONFIG_HOME=/opt/kicad-config` holds the global `sym-lib-table` and `fp-lib-table` under `10.0/`: one `KiCad`
Table entry each, pointing at the image's own `/usr/share/kicad/template/{sym,fp}-lib-table`, as a native install
sets them up. The directory is fixed and `a+rwX`, so any uid `./run` passes finds it (`HOME` is `/tmp` and empty).
Without it ERC reported stock libraries (`Package_DFN_QFN`, `Jumper`, `Device`, ...) as "not in the current
configuration".

Freerouting v2.5.0 (GPLv3, the par-15 routing study router), under `/opt/freerouting` and on
PATH:
- `freerouting-2.5.0.jar` (manifest id `freerouting-2.5.0-jar`) on OpenJDK 25
  (`openjdk-25-jre-headless` from Debian trixie apt), started by the wrapper `freerouting`
  (`java $FREEROUTING_JAVA_OPTS -jar /opt/freerouting/freerouting-2.5.0.jar "$@"`). This is the
  router in use.
- `freerouting-cli` (manifest id `freerouting-cli-2.5.0-linux-x64`), the native build with its
  runtime bundled. Kept for reference, not used: on this board it crashes with GraalVM
  "SerializationConstructorAccessor class not found" in `BoardSnapshotManager`.

Both are downloaded at build from the URL in `software/manifest.yaml` and checked against its
sha256 (`sha256sum -c`; the build fails on a mismatch). `tests/test_docker_freerouting.py` keeps
the Dockerfile's `ARG` values equal to the manifest. Nothing is installed on the host.
The image runs as root by default; `./run` passes the caller's uid. `HOME`, the uv cache and the
uv venv point at `/tmp` so an arbitrary uid works.

## Versions recorded from inside the image

- `kicad-cli version`: `10.0.5`
- `uv --version`: `uv 0.13.9 (x86_64-unknown-linux-gnu)`
- `python3 --version`: `Python 3.13.5`
- `soffice --version`: `LibreOffice 26.8.3.1 680(Build:1)` (`libreoffice-impress 4:26.8.3.1-0+deb13u1`; the
  image before the snapshot pin had 25.2.3)
- apt snapshot date: `20261217T000000Z`
- `pandoc --version`: `pandoc 3.1.11.1`
- `git lfs version`: `git-lfs/3.6.1`
- `pdflatex --version`: `pdfTeX 3.141592653-2.6-1.40.26 (TeX Live 2025/dev/Debian)`
- `java -version`: `openjdk version "25.0.5.1" 2026-11-17`
- `freerouting --help`: `Freerouting v2.5.0 (build-date: 2026-10-05)`

## Python environment volume

`./run` mounts the named volume `<image>-uv` (`fmcw3-tools-uv`, `fmcw3-sim-uv`) at `/uvenv` and points
`UV_CACHE_DIR` and `UV_PROJECT_ENVIRONMENT` there, overriding the `/tmp` values baked in the image (which are
lost with each `--rm` container). The volume is created on first use and made world-writable with
`chmod 1777` from a root container, because the container runs as the caller's uid. uv still syncs against
`uv.lock` on each call, so a changed lock file updates the environment. Reset: `docker volume rm fmcw3-tools-uv`.
