"""Structured Markdown text-report renderer for cardkit (feeds styled XeLaTeX PDF via cli.py)."""
from __future__ import annotations

import os
from pathlib import Path

from . import schema as SC
from . import visuals as VIS


def _rel(p, out_path) -> str:
    """An image path relative to the folder of the Markdown file, so the report can be moved or opened elsewhere."""
    return os.path.relpath(Path(p).resolve(), Path(out_path).resolve().parent).replace(os.sep, "/")


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    if not headers:
        return ""
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    lines = [
        "| " + " | ".join(esc(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in rows:
        padded = list(r) + [""] * (len(headers) - len(r))
        lines.append("| " + " | ".join(esc(c) for c in padded[: len(headers)]) + " |")
    return "\n".join(lines)


def _sheet_md(sh: dict | None) -> str:
    if not sh:
        return ""
    page = f", p. {sh['page']}" if sh.get("page") is not None else ""
    ref = f"{sh['id']}{page}"
    if sh.get("file"):
        return f" (`{ref}` — `{sh['file']}`)"
    return f" (`{ref}`)"


def _eq_block(equations: list[str], notes: list[str] | None = None) -> list[str]:
    """Emit native LaTeX display math blocks (`$$...$$`) for crisp rendering in Markdown & XeLaTeX PDF."""
    out: list[str] = []
    for eq in equations:
        s = str(eq).strip().strip("$")
        if s:
            out += ["$$", s, "$$", ""]
    for n in (notes or []):
        out.append(f"- {n}")
    if notes:
        out.append("")
    return out


def render_md(bundle: dict, out_path: Path) -> Path:
    """Render the bundle to a clean, self-contained Markdown report."""
    rows = bundle["rows"]
    cards = bundle["cards"]
    short_labels = bundle.get("short_labels") or {}
    card_of_row = {rid: c["id"] for c in cards for rid in c["rows"]}
    slice_rows = [rid for c in cards for rid in c["rows"] if rid in rows]
    core_rows = [rid for c in cards if not c["outside"] for rid in c["rows"] if rid in rows]

    counts: dict[str, int] = {}
    for rid in core_rows:
        st = rows[rid].status
        counts[st] = counts.get(st, 0) + 1

    out = [
        f"# {bundle['title']}",
        "",
        f"*{bundle['subtitle']}* — Analysis: `{bundle['analysis_name']}`",
        "",
    ]
    if bundle["summary"]:
        out += [bundle["summary"], ""]

    summary_bits = [f"**{st}:** {counts[st]}" for st in SC.STATUS_ORDER if st in counts]
    out += [f"**Core survey rows ({len(core_rows)}):** " + " | ".join(summary_bits), ""]

    ctx = bundle.get("context")
    if ctx:
        out += ["## Scope and System Context", ""]
        if ctx.get("in_scope"):
            out += [f"- **In scope:** {ctx['in_scope']}"]
        if ctx.get("out_of_scope"):
            out += [f"- **Out of scope:** {ctx['out_of_scope']}"]
        if ctx.get("conditions"):
            out += ["- **Operating conditions and corners:**"]
            for cond in ctx["conditions"]:
                out.append(f"  - {cond}")
        out.append("")
        if ctx.get("system_figure"):
            out += [f"![System context]({_rel(ctx['system_figure'], out_path)})", ""]
            if ctx.get("system_caption"):
                out += [f"*{ctx['system_caption']}*", ""]

    # Upfront executive triage: Flagged Gaps, Marginals & Recommended Next Steps (grouped cleanly by finding/card)
    att = bundle.get("attention_items") or []
    if att:
        grouped: list[dict] = []
        by_key: dict[tuple[str, str], dict] = {}
        for it in att:
            key = (it["card_id"], it["finding"])
            item_txt = f"{it['label']} ({it['margin']})" if it["margin"] else it["label"]
            if key not in by_key:
                rec = dict(
                    finding=SC.finding_label(it),
                    status=it["status"],
                    items=[item_txt],
                    deep_dive=it.get("deep_dive_short", ""),
                    next_step=it["next_step"] or "See card",
                )
                by_key[key] = rec
                grouped.append(rec)
            else:
                rec = by_key[key]
                rec["items"].append(item_txt)
                if it.get("deep_dive_short") and not rec["deep_dive"]:
                    rec["deep_dive"] = it["deep_dive_short"]
                if SC.STATUS_ORDER.index(it["status"]) < SC.STATUS_ORDER.index(rec["status"]):
                    rec["status"] = it["status"]
        out += [f"## Attention Required: Flagged Gaps & Next Steps ({len(att)} rows in {len(grouped)} groups)", ""]
        out.append(
            _md_table(
                ["Finding", "Worst", "Flagged Items (Margin)", "Recommended Next Step"],
                [
                    [
                        f"**{g['finding']}**",
                        f"**{g['status']}**",
                        "; ".join(g["items"]),
                        (
                            (f"*[{g['deep_dive']}]* " if (g["deep_dive"] and g["deep_dive"] not in (g["next_step"] or "")) else "")
                            + g["next_step"]
                        ),
                    ]
                    for g in grouped
                ],
            )
        )
        out.append("")

    dd_recs = bundle.get("deep_recommendations") or []
    if dd_recs:
        out += ["## Deep-Dive Recommendations (Traced to Findings)", ""]
        out.append(
            _md_table(
                ["Deep Dive", "Traced Findings & Rows", "Recommendation", "Next Step"],
                [
                    [
                        f"**{r['short']}**",
                        ", ".join(f"**{f}**" for f in r["findings"]) + (f" ({', '.join(r['raised_labels'])})" if r["raised_labels"] else ""),
                        r["verdict"],
                        r["next_step"],
                    ]
                    for r in dd_recs
                ],
            )
        )
        out.append("")

    if bundle["decisions"]:
        out += ["## Decisions Needed", ""]
        out.append(
            _md_table(
                ["Decision", "Recommendation", "Needed by"],
                [[d["question"], d["recommendation"], d["gate"]] for d in bundle["decisions"]],
            )
        )
        out.append("")

    if bundle.get("proposed_changes"):
        out += ["## Proposed Changes and Action Plan", ""]
        out.append(
            _md_table(
                ["Area / Refdes", "Proposed Change", "Margin / Effect", "Impact", "Finding", "Owner", "Gate"],
                [
                    [ch["area"], ch["change"], ch["effect"], ch["impact"], ch["finding"], ch["owner"], ch["gate"]]
                    for ch in bundle["proposed_changes"]
                ],
            )
        )
        out.append("")

    # Compact, page-fitting 7-column Survey Table (leads with Gap/Marginal/Decision, keeps all Meets/Info in full)
    out += ["## Full Survey Table (Flagged First, Full Coverage)", ""]
    ordered_slice = sorted(
        slice_rows,
        key=lambda rid: (SC.STATUS_ORDER.index(rows[rid].status) if rows[rid].status in SC.STATUS_ORDER else 99),
    )
    s_rows = []
    for rid in ordered_slice:
        r = rows[rid]
        u = SC.row_unit(r)
        corner = (r.spec.get("result") or {}).get("corner", "")
        answers = ", ".join(str(x) for x in (r.spec.get("answers") or []))     # the evaluation ids of spec/evaluations.yaml
        s_rows.append(
            [
                short_labels.get(rid, rid) + (f" ({answers})" if answers else ""),
                r.members_text(),
                f"{r.typ.text} {u}".strip() if r.typ else "",
                (f"{r.worst.text} {u}".strip() + (f" ({corner})" if corner else "")) if r.worst else "",
                SC.CH.limit_text(r),
                SC.COV.margin_text(r),
                f"**{r.status}**",
            ]
        )
    out.append(_md_table(["Item", "Refdes", "Typical", "Worst (Corner)", "Limit / Ref", "Margin", "Status"], s_rows))
    out.append("")

    for c in cards:
        badge = " [DEEP DIVE]" if c["kind"] == "deep_dive" else (" [TABLE]" if c["kind"] == "table" else "")
        out += ["---", "", f"## {c['title']}{badge}", ""]
        if c["kind"] == "deep_dive" and c["raised_by"]:
            out += [f"*Raised by:* {', '.join(f'`{r}`' for r in c['raised_by'])}", ""]
        elif c["rows"]:
            out += [f"*Survey rows:* {', '.join(f'`{r}` (**{rows[r].status}**)' for r in c['rows'] if r in rows)}", ""]

        if c["question"]:
            out += [f"> **Question:** {c['question']}", ""]

        if c["visual"] or c["visual2"]:
            first = True
            for v in (c["visual"], c["visual2"]):
                if not v:
                    continue
                head = "### Schematic, Connections & Equations" if v["type"] != "table" else "### Summary Table"
                if first:
                    out += [head, ""]
                    first = False
                if v["type"] == "table":
                    out += [_md_table(v["table"]["headers"], v["table"]["rows"]), ""]
                elif v["type"] == "formula" and v.get("equations"):
                    if v.get("title"):
                        out += [f"**{v['title']}**", ""]
                    out += _eq_block(v["equations"], v.get("notes"))
                elif v.get("png"):
                    out += [f"![{c['short']}]({_rel(v['png'], out_path)})", ""]
            note = VIS.roles_note(c["visual"], c["visual2"])
            if note:
                out += [f"*{note}*", ""]
            if c["visual_note"]:
                out += [f"*{c['visual_note']}*", ""]

        if c.get("equations"):
            out += ["### Governing Equations", ""]
            out += _eq_block(c["equations"])

        if c["model"] or c["inputs"] or c["corners"] or c["commands"] or c["open_tool"] or c["corner_table"]:
            out += ["### 3. What Was Run", ""]
            if c["model"]:
                out += [f"- **Model / method:** {c['model']}"]
            if c["inputs"]:
                out += ["- **Inputs & datasheets:**"]
                for inp in c["inputs"]:
                    out.append(f"  - {inp['text']}{_sheet_md(inp['sheet'])}")
            if c["corners"]:
                out += ["- **Corners searched:**"]
                for cn in c["corners"]:
                    out.append(f"  - {cn}")
            if c["open_tool"]:
                out += [f"- **Open in tool:** `{c['open_tool']}`"]
            if c["commands"]:
                out += ["- **Rerun:** " + " ; ".join(f"`{cmd}`" for cmd in c["commands"])]
            out.append("")
            if c["corner_table"]:
                ct = c["corner_table"]
                out += [f"**{ct['title'] or 'Corner table'}**", "", _md_table(ct["headers"], ct["rows"]), ""]

        if c["result_figure"] or c["result_table"] or c["moved"]:
            out += ["### Result", ""]
            if c["result_figure"]:
                out += [f"![Result: {c['short']}]({_rel(c['result_figure'], out_path)})", ""]
            if c["result_table"]:
                out += [_md_table(c["result_table"]["headers"], c["result_table"]["rows"]), ""]
            if c["result_note"]:
                out += [f"*{c['result_note']}*", ""]
            if c["moved"]:
                out += [f"> **How the number moved:** {c['moved']}", ""]

        if c["rows"] or c["dd_verdict"] or c.get("next_step") or c["changes"]:
            out += ["### Verdict & Next Step", ""]
            if c["dd_verdict"]:
                out += [f"**Deep-dive verdict:** {c['dd_verdict']}", ""]
            if c.get("next_step"):
                out += [f"> **Recommended next step:** {c['next_step']}", ""]
            # Lead with Gap / Marginal / Decision rows first; keep every Meets / Information row in full detail after them
            attn_set = {"Gap", "Above reference floor", "Below reference minimum", "Marginal", "Decision needed", "Not checked yet"}
            valid_rids = [rid for rid in c["rows"] if rid in rows]
            flagged_rids = sorted(
                [rid for rid in valid_rids if rows[rid].status in attn_set],
                key=lambda rid: SC.STATUS_ORDER.index(rows[rid].status) if rows[rid].status in SC.STATUS_ORDER else 99,
            )
            passing_rids = [rid for rid in valid_rids if rows[rid].status not in attn_set]

            def _emit_row_verdicts(rids: list[str]) -> None:
                for rid in rids:
                    r = rows[rid]
                    v = c["verdicts"][rid]
                    out.append(f"- **{short_labels.get(rid, rid)}** (`{rid}`, {r.members_text()}) — **{r.status}**{_sheet_md(v.get('sheet'))}")
                    for ln in v["lines"]:
                        out.append(f"  - {ln}")

            if flagged_rids and passing_rids:
                out += ["**Items Needing Attention (Gap / Marginal)**", ""]
                _emit_row_verdicts(flagged_rids)
                out += ["", "**Passing & Informational Items (Full Arithmetic)**", ""]
                _emit_row_verdicts(passing_rids)
            else:
                _emit_row_verdicts(flagged_rids + passing_rids)
            if c["changes"]:
                out += ["", f"**What would change it:** {c['changes']}", ""]

        if c["findings"] or c["deep"] or c["no_follow"] or c.get("row_no_follow"):
            out += ["### Related Findings", ""]
            for f in c["findings"]:
                out.append(f"- **{f['id']}**{SC.severity_suffix(f)}: {f['what']}")
            if c["deep"]:
                out.append(f"- Deep dive: `{c['deep']}`")
            if c["no_follow"]:
                out.append(f"- {c['no_follow']}")
            for rid, nf_txt in (c.get("row_no_follow") or {}).items():
                out.append(f"- **{short_labels.get(rid, rid)}** *(no follow)*: {nf_txt}")
            out.append("")

    if bundle["conclusions"]:
        out += ["---", "", "## Conclusions", ""]
        for ln in bundle["conclusions"]:
            out.append(f"- {ln}")
        out.append("")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out))
    return out_path
