"""CLI for cardkit: validate and render cards.yaml -> HTML, PPTX (+ PDF), Markdown, and audit_summary.json."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import render_html, render_md, render_pptx, schema as SC

REPO_ROOT = Path(__file__).resolve().parents[2]


PDF_FONT = "DejaVu Sans"          # has Ω µ ± ≤ ≥ → ° – and is installed natively and in the fmcw3-tools image
PDF_MONO_FONT = "DejaVu Sans Mono"


class PdfError(RuntimeError):
    """The report PDF (or the deck PDF) could not be built; the message carries the tool's error output."""


def pdf_engine() -> str | None:
    """The LaTeX engine of this machine: xelatex, else lualatex when its font loader (luaotfload) is installed. pdflatex is not
    used: it cannot set Ω or µ. None when there is no Unicode engine."""
    if shutil.which("xelatex"):
        return "xelatex"
    if shutil.which("lualatex") and shutil.which("kpsewhich"):
        r = subprocess.run(["kpsewhich", "luaotfload-main.lua"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return "lualatex"
    return None


def _pandoc_args(md: Path, out: Path) -> list[str]:
    return [str(md), "-o", str(out), "--toc", "--toc-depth=2", "-V", "geometry:margin=1.8cm", "-V", "fontsize=10pt",
            "-V", "colorlinks=true", "-V", f"mainfont={PDF_FONT}", "-V", f"sansfont={PDF_FONT}", "-V", f"monofont={PDF_MONO_FONT}"]


def _run(argv: list[str], what: str) -> subprocess.CompletedProcess:
    r = subprocess.run(argv, cwd=REPO_ROOT, capture_output=True, text=True)
    if r.returncode:
        tail = (r.stderr.strip() or r.stdout.strip())[-1500:]
        raise PdfError(f"{what} failed ({r.returncode}): {tail}")
    return r


def _repo_relative_images(text: str, md_path: Path) -> str:
    """The report links its images relative to its own folder; the PDF build runs from the repository root, so for it the links
    are rewritten relative to the root (or absolute when the report is outside the repository)."""
    def fix(m: re.Match) -> str:
        target = m.group(2)
        if re.match(r"(https?:|mailto:|#)", target):
            return m.group(0)
        p = Path(target) if target.startswith("/") else (md_path.parent / target)
        p = p.resolve()
        try:
            q = p.relative_to(REPO_ROOT)
        except ValueError:
            q = p
        return f"{m.group(1)}({q.as_posix()})"
    # only the target of a Markdown image is rewritten (spaces allowed inside it); prose and code blocks are left alone
    return re.sub(r"(!\[[^\]]*\])\(([^)\n]+)\)", fix, text)


def md_to_pdf(md_path: Path, pdf_path: Path) -> Path:
    """Compile the Markdown report to a PDF with pandoc and a Unicode LaTeX engine (xelatex, else lualatex), set in DejaVu Sans
    (Ω µ ± ≤ ≥ → ° – all print). Where the work happens:

      * this machine has pandoc and an engine (native with pandoc, or the container once its image has texlive-xetex): pandoc
        builds the PDF directly;
      * this machine has an engine but no pandoc (a native run): pandoc runs in the fmcw3-tools container (`./run --docker`)
        and writes the .tex, and the local engine compiles it (two passes, for the table of contents);
      * otherwise PdfError says what is missing.

    Raises PdfError with the tool's error output when the build fails."""
    md_path, pdf_path = md_path.resolve(), pdf_path.resolve()
    pandoc, engine = shutil.which("pandoc"), pdf_engine()

    def rel(p: Path) -> Path:
        try:
            return p.relative_to(REPO_ROOT)
        except ValueError:
            return p

    if pandoc and not engine:
        raise PdfError("pandoc is here but there is no Unicode LaTeX engine (xelatex, or lualatex with luaotfload), so Ω, µ and ± "
                       "cannot be set. In the container: rebuild the image (docker/Dockerfile now installs texlive-xetex): "
                       "`docker build -t fmcw3-tools docker/`; or run natively: `./run --native ...`")
    if not pandoc and not (engine and (REPO_ROOT / "run").is_file()):
        raise PdfError("neither pandoc nor a LaTeX engine is available: run through ./run")
    tmp_md = md_path.with_suffix(".pandoc.md")
    tmp_md.write_text(_repo_relative_images(md_path.read_text(), md_path))
    tex = md_path.with_suffix(".pandoc.tex")
    try:
        if pandoc:
            _run(["pandoc", *_pandoc_args(rel(tmp_md), rel(pdf_path)), f"--pdf-engine={engine}"], "pandoc")
        else:
            _run([str(REPO_ROOT / "run"), "--docker", "pandoc", *_pandoc_args(rel(tmp_md), rel(tex)), "-s"], "pandoc (container)")
            for _pass in range(2):
                _run([engine, "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={pdf_path.parent}",
                      f"-jobname={pdf_path.stem}", str(tex)], f"{engine}")
        if not pdf_path.is_file():
            raise PdfError(f"no {pdf_path.name} was produced")
    finally:
        tmp_md.unlink(missing_ok=True)
        tex.unlink(missing_ok=True)
        for ext in (".aux", ".log", ".out", ".toc"):
            pdf_path.with_suffix(ext).unlink(missing_ok=True)
    return pdf_path


def deck_to_pdf(pptx: Path, pdf: Path) -> Path:
    """Export the deck to PDF with LibreOffice (tools/deck_template.py); raises PdfError with the reason."""
    if str(REPO_ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "tools"))
    import deck_template as DT

    try:
        DT.build_deck_pdf(pptx, pdf)
    except SystemExit as exc:                       # deck_template reports failures by exiting with a message
        raise PdfError(str(exc.code if exc.code not in (None, 0, 1) else "LibreOffice export failed")) from exc
    if not pdf.is_file():
        raise PdfError(f"LibreOffice produced no {pdf.name}")
    return pdf


def layout_problems(bundle: dict) -> list[str]:
    """Lay the deck out in a throw-away file and return the text that does not fit (the `--check` overflow test)."""
    with tempfile.TemporaryDirectory() as tmp:
        _p, probs = render_pptx.render_pptx(bundle, Path(tmp) / "layout.pptx")
    return probs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render an evidence-card analysis bundle (cards.yaml) to HTML, PPTX, MD (+ PDFs), and audit JSON.")
    ap.add_argument("cards_yaml", help="Path to cards.yaml")
    ap.add_argument("--out", help="Output directory (default: reports/cards/<analysis name>/)")
    ap.add_argument("--stem", help="Output filename stem (default: <analysis_name>_cards)")
    ap.add_argument("--html", action="store_true", help="Build HTML only (or combine with --pptx / --md)")
    ap.add_argument("--pptx", action="store_true", help="Build PPTX (+ its PDF)")
    ap.add_argument("--md", action="store_true", help="Build the Markdown report (+ its PDF)")
    ap.add_argument("--no-pdf", action="store_true", help="Skip both PDFs (the report PDF and the deck PDF); otherwise a failed PDF build exits non-zero")
    ap.add_argument("--strict-numbers", action="store_true",
                    help="Typed numbers with a unit (not from a template, not in `literal:`) are errors, not warnings")
    ap.add_argument("--no-freshness", action="store_true",
                    help="Skip the stale-data checks (freshness record, .raw against .cir, figure age); for synthetic fixtures")
    ap.add_argument("--strict-freshness", action="store_true",
                    help="A data file a card reads that freshness.yaml does not cover is an error, not a warning")
    ap.add_argument("--check", action="store_true",
                    help="Validate (incl. stale data and a dry layout of the deck for overflow); exit 1 on any error, write nothing")
    args = ap.parse_args(argv)

    if args.check:                       # --check writes nothing into the repository or --out: charts and the dry layout go to a temp dir
        with tempfile.TemporaryDirectory(prefix="cardkit_check_") as tmp:
            return _main_run(args, Path(tmp) / "fig")
    return _main_run(args, (Path(args.out).resolve() / "fig") if args.out else None)


def _main_run(args, fig_dir: Path | None) -> int:
    cards_path = Path(args.cards_yaml).resolve()
    bundle = SC.load_bundle(cards_path, fig_dir=fig_dir, strict_numbers=args.strict_numbers, freshness=not args.no_freshness,
                          strict_freshness=args.strict_freshness)
    out_dir = Path(args.out).resolve() if args.out else SC.default_out_dir(Path(bundle["analysis_dir"]))
    stem = args.stem or f"{bundle['analysis_name']}_cards"

    errs = list(bundle["validation_errors"])
    warns = bundle["typed_number_warnings"]
    if warns and not args.strict_numbers:
        print(f"[cardkit] {len(warns)} typed number(s) with a unit (warning; --strict-numbers makes them errors):", file=sys.stderr)
        for w in warns:
            print(f"  - {w['where']}: '{w['text']}'", file=sys.stderr)
    if bundle["warnings"]:
        print(f"[cardkit] {len(bundle['warnings'])} warning(s):", file=sys.stderr)
        for w in bundle["warnings"]:
            print(f"  - {w}", file=sys.stderr)
    svg_errs = SC.svg_problems(bundle)
    if args.check:
        errs += svg_errs
        try:
            errs += [f"layout: {p}" for p in ([] if svg_errs else layout_problems(bundle))]
        except Exception as exc:                    # a deck that cannot be laid out is itself the finding
            errs.append(f"layout: the deck could not be laid out ({type(exc).__name__}: {exc})")
    if errs:
        print(f"[cardkit] {len(errs)} validation error(s) in {cards_path}:", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
    else:
        print(f"[cardkit] validation OK: {bundle['analysis_name']} ({len(bundle['cards'])} cards, {len(bundle['rows'])} survey rows in coverage.yaml)")

    if args.check:
        print("[cardkit] check " + (f"FAILED ({len(errs)} error(s))" if errs else "passed: nothing was written"))
        return 1 if errs else 0

    out_dir.mkdir(parents=True, exist_ok=True)
    audit_path = out_dir / f"{stem}.audit.json"
    audit_path.write_text(json.dumps(SC.audit_summary(bundle), indent=2))
    print("wrote", audit_path)

    failures: list[str] = []
    do_all = not (args.html or args.pptx or args.md)
    if do_all or args.html:
        hp = render_html.render_html(bundle, out_dir / f"{stem}.html")
        print("wrote", hp, f"({hp.stat().st_size // 1024} kB)")
    if do_all or args.md:
        mp = render_md.render_md(bundle, out_dir / f"{stem}.md")
        print("wrote", mp, f"({mp.stat().st_size // 1024} kB)")
        if svg_errs and not args.no_pdf:
            failures += [f"report PDF: {m}" for m in svg_errs]
        elif not args.no_pdf:
            tpdf = out_dir / f"{stem}.pdf"
            try:
                md_to_pdf(mp, tpdf)
                print("wrote", tpdf, f"({tpdf.stat().st_size // 1024} kB)")
            except PdfError as exc:
                failures.append(f"report PDF: {exc}")
    if (do_all or args.pptx) and svg_errs:
        failures += [f"deck: {m}" for m in svg_errs]
    elif do_all or args.pptx:
        pp, probs = render_pptx.render_pptx(bundle, out_dir / f"{stem}.pptx")
        print("wrote", pp, f"({pp.stat().st_size // 1024} kB)")
        for pr in probs:
            failures.append(f"layout: {pr}")
        if not args.no_pdf:
            pdf_path = out_dir / f"{stem}_ppt.pdf"
            try:
                deck_to_pdf(pp, pdf_path)
                print("wrote", pdf_path, f"({pdf_path.stat().st_size // 1024} kB)")
            except PdfError as exc:
                failures.append(f"deck PDF: {exc}")

    if failures:
        print(f"[cardkit] {len(failures)} problem(s) in the build:", file=sys.stderr)
        for f in failures:
            print(f"  - {f}", file=sys.stderr)
    print("[cardkit] build " + ("FAILED" if (errs or failures) else f"complete: every requested output was written to {out_dir}"))
    return 1 if (errs or failures) else 0
