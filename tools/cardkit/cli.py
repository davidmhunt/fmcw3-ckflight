"""CLI for cardkit: validate and render cards.yaml -> HTML, PPTX (+ PDF), Markdown, and audit_summary.json."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import render_html, render_md, render_pptx, schema as SC

REPO_ROOT = Path(__file__).resolve().parents[2]


_PDFLATEX_SUBS = [
    ("Ω", "ohm"),
    ("µ", "u"),
    ("μ", "u"),
    ("≥", ">="),
    ("≤", "<="),
    ("→", "->"),
    ("←", "<-"),
    ("±", "+/-"),
    ("×", "x"),
    ("°", " deg"),
    ("·", "|"),
    ("—", "--"),
    ("–", "-"),
    ("…", "..."),
]


def _sanitize_pdflatex(text: str) -> str:
    for a, b in _PDFLATEX_SUBS:
        text = text.replace(a, b)
    return text


def _md_to_pdf(md_path: Path, pdf_path: Path) -> bool:
    """Compile Markdown report to a formatted native PDF via pandoc (native or ./run --docker fallback)."""
    md_path = md_path.resolve()
    pdf_path = pdf_path.resolve()
    try:
        rel_pdf = pdf_path.relative_to(REPO_ROOT)
    except ValueError:
        rel_pdf = pdf_path

    txt = _sanitize_pdflatex(md_path.read_text().replace(str(REPO_ROOT) + "/", ""))
    tmp_md = md_path.with_suffix(".pandoc.md")
    tmp_md.write_text(txt)
    try:
        try:
            rel_tmp = tmp_md.relative_to(REPO_ROOT)
        except ValueError:
            rel_tmp = tmp_md
        base_args = [
            str(rel_tmp),
            "-o",
            str(rel_pdf),
            "--toc",
            "--toc-depth=2",
            "-V",
            "geometry:margin=1.8cm",
            "-V",
            "fontsize=10pt",
            "-V",
            "colorlinks=true",
        ]
        if shutil.which("pandoc"):
            r = subprocess.run(["pandoc"] + base_args, cwd=REPO_ROOT, capture_output=True, text=True)
            if r.returncode == 0:
                return True
            print(f"  [warn] pandoc failed: {r.stderr.strip()[:240]}", file=sys.stderr)
            return False

        run_sh = REPO_ROOT / "run"
        if run_sh.is_file():
            r = subprocess.run([str(run_sh), "--docker", "pandoc"] + base_args, cwd=REPO_ROOT, capture_output=True, text=True)
            if r.returncode == 0:
                return True
            print(f"  [warn] docker pandoc failed: {r.stderr.strip()[:240]}", file=sys.stderr)
    finally:
        tmp_md.unlink(missing_ok=True)
    return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render an evidence-card analysis bundle (cards.yaml) to HTML, PPTX, MD, and audit JSON.")
    ap.add_argument("cards_yaml", help="Path to cards.yaml")
    ap.add_argument("--out", help="Output directory (default: reports/cards/<analysis name>/)")
    ap.add_argument("--stem", help="Output filename stem (default: <analysis_name>_cards)")
    ap.add_argument("--html", action="store_true", help="Build HTML only (or combine with --pptx / --md)")
    ap.add_argument("--pptx", action="store_true", help="Build PPTX")
    ap.add_argument("--md", action="store_true", help="Build Markdown report")
    ap.add_argument("--no-pdf", action="store_true", help="Skip LibreOffice PPTX->PDF export")
    ap.add_argument("--strict-numbers", action="store_true",
                    help="Typed numbers with a unit (not from a template, not in `literal:`) are errors, not warnings")
    ap.add_argument("--check", action="store_true", help="Validate only; exit 1 on any error, write nothing")
    args = ap.parse_args(argv)

    cards_path = Path(args.cards_yaml).resolve()
    fig_dir = (Path(args.out).resolve() / "fig") if args.out else None
    bundle = SC.load_bundle(cards_path, fig_dir=fig_dir, strict_numbers=args.strict_numbers)
    out_dir = Path(args.out).resolve() if args.out else SC.default_out_dir(Path(bundle["analysis_dir"]))
    stem = args.stem or f"{bundle['analysis_name']}_cards"

    errs = bundle["validation_errors"]
    warns = bundle["typed_number_warnings"]
    if warns and not args.strict_numbers:
        print(f"[cardkit] {len(warns)} typed number(s) with a unit (warning; --strict-numbers makes them errors):", file=sys.stderr)
        for w in warns:
            print(f"  - {w['where']}: '{w['text']}'", file=sys.stderr)
    if errs:
        print(f"[cardkit] {len(errs)} validation error(s) in {cards_path}:", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
    else:
        print(f"[cardkit] OK: {bundle['analysis_name']} ({len(bundle['cards'])} cards, {len(bundle['rows'])} survey rows in coverage.yaml)")

    if args.check:
        return 1 if errs else 0

    out_dir.mkdir(parents=True, exist_ok=True)
    audit_path = out_dir / f"{stem}.audit.json"
    audit_path.write_text(json.dumps(SC.audit_summary(bundle), indent=2))
    print("wrote", audit_path)

    do_all = not (args.html or args.pptx or args.md)
    if do_all or args.html:
        hp = render_html.render_html(bundle, out_dir / f"{stem}.html")
        print("wrote", hp, f"({hp.stat().st_size // 1024} kB)")
    if do_all or args.md:
        mp = render_md.render_md(bundle, out_dir / f"{stem}.md")
        print("wrote", mp, f"({mp.stat().st_size // 1024} kB)")
        if not args.no_pdf:
            tpdf = out_dir / f"{stem}.pdf"
            if _md_to_pdf(mp, tpdf):
                print("wrote", tpdf, f"({tpdf.stat().st_size // 1024} kB)")
    if do_all or args.pptx:
        pp, probs = render_pptx.render_pptx(bundle, out_dir / f"{stem}.pptx")
        print("wrote", pp, f"({pp.stat().st_size // 1024} kB)")
        for pr in probs:
            print("  layout note:", pr)
        if not args.no_pdf:
            if str(REPO_ROOT / "tools") not in sys.path:
                sys.path.insert(0, str(REPO_ROOT / "tools"))
            import build_report as BR

            pdf_path = out_dir / f"{stem}_ppt.pdf"
            BR.build_deck_pdf(pp, pdf_path)
            print("wrote", pdf_path, f"({pdf_path.stat().st_size // 1024} kB)")

    return 1 if errs else 0
