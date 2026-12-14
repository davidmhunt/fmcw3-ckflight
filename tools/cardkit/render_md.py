"""Structured Markdown text-report renderer for cardkit."""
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


def render_md(bundle: dict, out_path: Path) -> Path:
    """Render the bundle to a clean, self-contained Markdown report."""
    rows = bundle["rows"]
    cards = bundle["cards"]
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
                ["Area / Refdes", "Proposed Change", "Margin / Effect", "BOM / Layout Impact", "Finding", "Owner", "Gate"],
                [
                    [ch["area"], ch["change"], ch["effect"], ch["impact"], ch["finding"], ch["owner"], ch["gate"]]
                    for ch in bundle["proposed_changes"]
                ],
            )
        )
        out.append("")

    out += ["## Survey Table", ""]
    s_rows = []
    for rid in slice_rows:
        r = rows[rid]
        u = SC.row_unit(r)
        corner = (r.spec.get("result") or {}).get("corner", "")
        cid = card_of_row[rid]
        s_rows.append(
            [
                f"`{rid}`",
                r.spec.get("what", ""),
                r.members_text(),
                r.method,
                f"{r.typ.text} {u}".strip() if r.typ else "",
                (f"{r.worst.text} {u}".strip() + (f" ({corner})" if corner else "")) if r.worst else "",
                SC.CH.limit_text(r),
                SC.COV.margin_text(r),
                f"**{r.status}**",
                cid,
            ]
        )
    out.append(_md_table(["Row", "What", "Items", "Method", "Typical", "Worst", "Limit/Ref", "Margin", "Status", "Card"], s_rows))
    out.append("")

    for c in cards:
        badge = " [DEEP DIVE]" if c["kind"] == "deep_dive" else (" [TABLE]" if c["kind"] == "table" else "")
        out += [f"---", "", f"## {c['title']}{badge}", ""]
        if c["kind"] == "deep_dive" and c["raised_by"]:
            out += [f"*Raised by:* {', '.join(f'`{r}`' for r in c['raised_by'])}", ""]
        elif c["rows"]:
            out += [f"*Survey rows:* {', '.join(f'`{r}` ({rows[r].status})' for r in c['rows'] if r in rows)}", ""]

        if c["question"]:
            out += ["### 1. Question", "", c["question"], ""]

        if c["visual"] or c["visual2"]:
            first = True
            for v in (c["visual"], c["visual2"]):
                if not v:
                    continue
                head = "### 2. Budget / Summary Table" if v["type"] == "table" else "### 2. Diagram / Circuit"
                if first:
                    out += [head, ""]
                    first = False
                if v["type"] == "table":
                    out += [_md_table(v["table"]["headers"], v["table"]["rows"]), ""]
                elif v.get("png"):
                    out += [f"![{c['short']}]({_rel(v['png'], out_path)})", ""]
            note = VIS.roles_note(c["visual"], c["visual2"])
            if note:
                out += [f"*{note}*", ""]
            if c["visual_note"]:
                out += [f"*{c['visual_note']}*", ""]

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
                out += ["- **Rerun commands:**", "  ```bash"]
                for cmd in c["commands"]:
                    out.append(f"  {cmd}")
                out.append("  ```")
            out.append("")
            if c["corner_table"]:
                ct = c["corner_table"]
                out += [f"**{ct['title'] or 'Corner table'}**", "", _md_table(ct["headers"], ct["rows"]), ""]

        if c["result_figure"] or c["result_table"] or c["moved"]:
            out += ["### 4. Result", ""]
            if c["result_figure"]:
                out += [f"![Result: {c['short']}]({_rel(c['result_figure'], out_path)})", ""]
            if c["result_table"]:
                out += [_md_table(c["result_table"]["headers"], c["result_table"]["rows"]), ""]
            if c["result_note"]:
                out += [f"*{c['result_note']}*", ""]
            if c["moved"]:
                out += [f"> **How the number moved:** {c['moved']}", ""]

        if c["rows"] or c["dd_verdict"] or c["changes"]:
            out += ["### 5. Verdict", ""]
            if c["dd_verdict"]:
                out += [f"**Deep-dive verdict:** {c['dd_verdict']}", ""]
            for rid in c["rows"]:
                if rid not in rows:
                    continue
                r = rows[rid]
                v = c["verdicts"][rid]
                out.append(f"- **`{rid}`** ({r.members_text()}) — **{r.status}**{_sheet_md(v.get('sheet'))}")
                for ln in v["lines"]:
                    out.append(f"  - {ln}")
            if c["changes"]:
                out += ["", f"**What would change it:** {c['changes']}", ""]

        if c["findings"] or c["deep"] or c["no_follow"]:
            out += ["### 6. Where It Leads", ""]
            for f in c["findings"]:
                out.append(f"- **{f['id']}**: {f['what']}")
            if c["deep"]:
                out.append(f"- Deep dive: `{c['deep']}`")
            if c["no_follow"]:
                out.append(f"- {c['no_follow']}")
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
