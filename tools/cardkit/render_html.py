"""Interactive self-contained HTML audit dashboard renderer for cardkit."""
from __future__ import annotations

import base64
import html
from pathlib import Path

from . import schema as SC
from . import visuals as VIS

CSS = """
*{box-sizing:border-box}
body{font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color:#1d232b;background:#f5f7fa;margin:0;line-height:1.45;font-size:14.5px}
.shell{display:flex;min-height:100vh}
nav.sidebar{width:260px;flex:0 0 260px;background:#0e1f3a;color:#e6ecf5;padding:18px 14px 40px;position:sticky;top:0;height:100vh;overflow-y:auto;font-size:13px}
nav.sidebar h2{font-size:14.5px;color:#fff;margin:0 0 6px;line-height:1.3}
nav.sidebar .meta{color:#9db2ce;font-size:12px;margin-bottom:12px}
nav.sidebar input.search{width:100%;padding:6px 9px;border-radius:6px;border:1px solid #2b446e;background:#162c50;color:#fff;font-size:12.5px;margin-bottom:12px}
nav.sidebar input.search::placeholder{color:#8fa6c7}
nav.sidebar .nav-sec{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#8fa6c7;margin:12px 0 4px}
nav.sidebar a{display:flex;align-items:center;gap:7px;color:#d8e3f2;text-decoration:none;padding:4px 7px;border-radius:5px;margin:1px 0;font-size:12.8px}
nav.sidebar a:hover{background:#1c3661;color:#fff}
nav.sidebar a.deep{padding-left:20px;color:#f5d6a3}
nav.sidebar .dot{width:8px;height:8px;border-radius:50%;flex:0 0 8px}
main{flex:1;min-width:0;max-width:1220px;padding:24px 32px 80px;margin:0 auto}
h1{font-size:25px;margin:0 0 4px;color:#0b2a5b}
h2{font-size:20px;color:#0b2a5b;margin:0 0 6px}
h3{font-size:13.5px;text-transform:uppercase;letter-spacing:.05em;color:#4a5562;margin:18px 0 8px;border-bottom:1px solid #e1e5ea;padding-bottom:3px}
.sub{color:#5a6573;margin:0 0 14px;font-size:13.5px}
.kpi-strip{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 16px}
.kpi{background:#fff;border:1px solid #dde2e8;border-radius:8px;padding:7px 12px;display:flex;align-items:center;gap:8px;font-size:13px}
.kpi b{font-size:16px}
.chip{display:inline-block;border-radius:11px;padding:1px 9px;font-size:12px;border:1px solid;white-space:nowrap;font-weight:500}
table{border-collapse:collapse;width:100%;background:white}
th,td{border:1px solid #e1e5ea;padding:5px 8px;vertical-align:top;text-align:left}
th{background:#f1f4f8;font-weight:600;font-size:12.5px}
td{font-size:13px}
.tbl-wrap{overflow-x:auto;margin:6px 0}
.card{background:white;border:1px solid #dde2e8;border-radius:9px;padding:20px 24px;margin:24px 0;box-shadow:0 1px 3px rgba(0,0,0,.04)}
.card.deep{border-left:6px solid #b86b00;background:#fffdf8}
.card.table-card{border-left:6px solid #1f5fa8;background:#fcfdff}
.tag{font-size:11.5px;color:#7a4b00;text-transform:uppercase;letter-spacing:.05em;font-weight:600;margin-bottom:4px}
.card.table-card .tag{color:#1f5fa8}
.fig{max-width:100%;border:1px solid #eef0f3;background:white;border-radius:4px}
.fig svg{max-width:100%;height:auto;display:block}
.legend{margin:6px 0 4px}
.legend span{margin-right:14px;font-size:12.5px;display:inline-block}
.verdict{border-left:4px solid;padding:7px 12px;margin:8px 0;background:#fbfcfd;border-radius:0 4px 4px 0}
.verdict p{margin:3px 0;font-size:13.5px}
.cmd-wrap{position:relative;margin:4px 0}
.cmd{font-family:ui-monospace,Consolas,monospace;font-size:12px;background:#f3f5f8;padding:8px 64px 8px 10px;border-radius:5px;white-space:pre-wrap;overflow-x:auto;border:1px solid #e3e7ed}
.copy-btn{position:absolute;top:5px;right:6px;font-size:11px;padding:2px 8px;border:1px solid #c5cdd8;background:#fff;border-radius:4px;cursor:pointer;color:#334155}
.copy-btn:hover{background:#0b2a5b;color:#fff;border-color:#0b2a5b}
details{margin:8px 0}
summary{cursor:pointer;color:#1a5fb4;font-size:13.5px;font-weight:500}
.filters{margin:10px 0}
.filters button{border:1px solid #c9d0d8;background:white;border-radius:14px;padding:3px 11px;margin:0 4px 6px 0;cursor:pointer;font-size:12.5px}
.filters button.on{background:#0b2a5b;color:white;border-color:#0b2a5b}
.moved{background:#fff6e5;border:1px solid #f0d9a8;padding:9px 13px;border-radius:5px;margin:10px 0}
.decisions{background:#eef4fc;border:1px solid #c5daf5;border-radius:8px;padding:14px 18px;margin:16px 0}
.decisions h3{margin-top:0;border-bottom-color:#c5daf5;color:#143d73}
.attention-box{background:#fff8f6;border:1px solid #f2c4be;border-left:5px solid #b3261e;border-radius:8px;padding:14px 18px;margin:16px 0}
.attention-box h3{margin-top:0;border-bottom-color:#f2c4be;color:#991b1b}
.nextstep{background:#eef6ff;border-left:4px solid #0b3d91;padding:8px 12px;margin:10px 0;border-radius:0 5px 5px 0;font-size:13.5px}
.eq-box{background:#fafbfd;border:1px solid #e1e5ea;border-radius:6px;padding:8px 10px;margin:8px 0}
.context-box{background:#fff;border:1px solid #dde2e8;border-radius:9px;padding:16px 20px;margin:16px 0}
.context-grid{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start}
@media (max-width:960px){.context-grid{grid-template-columns:1fr}}
.changes-box{background:#f7fbf7;border:1px solid #c6e2c6;border-radius:9px;padding:16px 20px;margin:18px 0}
.changes-box h3{margin-top:0;border-bottom-color:#c6e2c6;color:#1f5e24}
.sheet-link{display:inline-block;font-size:12px;background:#eef3fa;color:#154a8a;border:1px solid #c8d9ee;border-radius:4px;padding:0 6px;margin-left:5px;text-decoration:none}
.sheet-link:hover{background:#dbe8f8}
a{color:#1a5fb4}
.muted{color:#6a7480;font-size:12.8px}
.kv td:first-child{width:175px;color:#4a5562;font-weight:600;background:#fafbfc}
@media (max-width:960px){.shell{display:block} nav.sidebar{width:100%;height:auto;position:static}}
@media print{nav.sidebar,.filters,.copy-btn{display:none!important} body{background:white;font-size:10.5pt} main{max-width:none;padding:0} .card{break-inside:avoid-page;box-shadow:none} details>summary{display:none}}
"""

JS = """
var activeStatus='all', activeQuery='';
function applyRows(){
  document.querySelectorAll('#survey tbody tr').forEach(tr=>{
    var st = tr.dataset.status;
    var ok = activeStatus==='all'
      || (activeStatus==='flagged' ? tr.dataset.flagged==='1'
      : activeStatus==='attention' ? (st==='Gap' || st==='Marginal' || st==='Decision needed' || st==='Above reference floor' || st==='Below reference minimum' || tr.dataset.flagged==='1')
      : st===activeStatus);
    if(ok && activeQuery) ok = tr.innerText.toLowerCase().includes(activeQuery);
    tr.style.display = ok ? '' : 'none';
  });
}
function filt(s,btn){
  document.querySelectorAll('.filters button').forEach(b=>b.classList.remove('on'));
  btn.classList.add('on');
  activeStatus=s;
  applyRows();
}
function searchAll(q){
  activeQuery=(q||'').trim().toLowerCase();
  applyRows();
  document.querySelectorAll('nav.sidebar a.card-link').forEach(a=>{
    a.style.display=(!activeQuery || a.dataset.search.includes(activeQuery))?'flex':'none';
  });
}
function copyCmd(btn){
  const text=btn.previousElementSibling.innerText;
  const done=()=>{btn.innerText='Copied';setTimeout(()=>btn.innerText='Copy',1200);};
  const fallback=()=>{
    const ta=document.createElement('textarea');ta.value=text;ta.style.position='fixed';ta.style.opacity='0';
    document.body.appendChild(ta);ta.select();
    try{document.execCommand('copy');done();}catch(e){}
    document.body.removeChild(ta);
  };
  if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(text).then(done,fallback);}else{fallback();}
}
window.addEventListener('beforeprint',()=>document.querySelectorAll('details').forEach(d=>d.open=true));
"""


_ROLE_COL = {"Blue": "#0b3d91", "Orange": "#c05a00", "Grey": "#6b6b6b"}


def _roles_html(note: str) -> str:
    out = []
    for sent in [x for x in note.split(". ") if x]:
        col = _ROLE_COL.get(sent.split(":")[0], "#333")
        out.append(f"<span style='color:{col}'>&#9632; {_esc(sent.rstrip('.'))}</span>")
    return "".join(out)


def _esc(s) -> str:
    return html.escape(str(s))


def _answers_html(r) -> str:
    """The evaluation ids of spec/evaluations.yaml a coverage row answers (`answers:`), under its id."""
    ids = [str(x) for x in (r.spec.get("answers") or [])]
    return f"<br><span class='muted'>{_esc(', '.join(ids))}</span>" if ids else ""


def _chip(status: str) -> str:
    fill = SC.STATUS_FILL.get(status, "#eee")
    edge = SC.STATUS_EDGE.get(status, "#888")
    return f"<span class='chip' style='background:{fill};border-color:{edge};color:#1d232b'>{_esc(status)}</span>"


_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def _img64(p: Path) -> str:
    """An image file as an inline element: an SVG is inlined (its XML prolog stripped), a raster is a data URI of its own type."""
    p = Path(p)
    if p.suffix.lower() == ".svg":
        t = p.read_text()
        return f"<div class='fig'>{t[t.find('<svg'):]}</div>"
    from PIL import Image

    w = Image.open(p).size[0]
    style = " style='max-width:min(100%,860px)'" if w < 1500 else ""
    mime = _MIME.get(p.suffix.lower(), "image/png")
    b64 = base64.b64encode(p.read_bytes()).decode()
    return f"<img class='fig'{style} alt='' src='data:{mime};base64,{b64}'>"


def _sheet_badge(sh: dict | None) -> str:
    if not sh:
        return ""
    page = f" p.{sh['page']}" if sh.get("page") is not None else ""
    label = f"{sh['id']}{page}"
    tip = _esc(sh.get("title", label))
    href = None
    if sh.get("exists_local") and sh.get("abs_file"):
        href = f"file://{sh['abs_file']}" + (f"#page={sh['page']}" if sh.get("page") is not None else "")
    elif sh.get("url"):
        href = sh["url"]
    if href:
        return f"<a class='sheet-link' href='{_esc(href)}' target='_blank' title='{tip}'>{_esc(label)}</a>"
    return f"<span class='sheet-link' title='{tip}'>{_esc(label)}</span>"


def _cmd_block(text: str) -> str:
    return f"<div class='cmd-wrap'><div class='cmd'>{_esc(text)}</div><button class='copy-btn' onclick='copyCmd(this)'>Copy</button></div>"


def _html_table(tbl: dict) -> str:
    headers = tbl.get("headers", [])
    rows = tbl.get("rows", [])
    status_col = tbl.get("status_col")
    sc_idx = headers.index(status_col) if (status_col and status_col in headers) else -1
    ths = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    trs = []
    for r in rows:
        tds = []
        for i, cell in enumerate(r):
            if i == sc_idx and cell in SC.STATUS_FILL:
                tds.append(f"<td>{_chip(cell)}</td>")
            else:
                tds.append(f"<td>{_esc(cell)}</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    out = f"<div class='tbl-wrap'><table><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
    if tbl.get("note"):
        out += f"<p class='muted'>{_esc(tbl['note'])}</p>"
    return out


def _card_worst_status(c: dict, rows: dict) -> str:
    sts = [rows[rid].status for rid in c["rows"] if rid in rows]
    if not sts:
        return "Information" if c["kind"] != "deep_dive" else "Marginal"
    return min(sts, key=lambda s: SC.STATUS_ORDER.index(s) if s in SC.STATUS_ORDER else 99)


def _render_visual(v: dict | None) -> str:
    if not v:
        return ""
    if v["type"] == "table":
        return _html_table(v["table"])
    if v.get("svg"):
        return f"<div class='fig'>{v['svg']}</div>"
    if v.get("png"):
        return _img64(v["png"])
    return ""


def _render_card(c: dict, bundle: dict, card_of_row: dict[str, str]) -> str:
    rows = bundle["rows"]
    cards = bundle["cards"]
    short_labels = bundle.get("short_labels") or {}
    deep = c["kind"] == "deep_dive"
    is_table = c["kind"] == "table"
    cls = "card deep" if deep else ("card table-card" if is_table else "card")
    p = [f"<section class='{cls}' id='{_esc(c['id'])}'>"]

    if deep:
        raisers = ", ".join(
            f"<a href='#{_esc(card_of_row.get(r, 'top'))}'>{_esc(r)}</a>" for r in c["raised_by"]
        )
        p.append(f"<div class='tag'>Deep dive &middot; raised by {raisers}</div>")
    elif is_table:
        p.append("<div class='tag'>Budget / summary table card</div>")
    elif c.get("outside"):
        p.append("<div class='tag'>Outside core slice (format demonstration)</div>")

    st_chips = " &nbsp; ".join(
        f"<span class='muted'>{_esc(r)}</span> {_chip(rows[r].status)}" for r in c["rows"] if r in rows
    )
    p.append(f"<h2>{_esc(c['title'])}</h2>")
    p.append(f"<div>{st_chips}" + (" &middot; " if st_chips else "") + "<a href='#top'>back to survey</a></div>")

    if c["question"]:
        p.append(f"<h3>1. Question</h3><p>{_esc(c['question'])}</p>")

    if c["visual"] or c["visual2"]:
        sec_title = "2. Budget table" if (c["visual"] and c["visual"]["type"] == "table") else "2. Diagram / circuit"
        p.append(f"<h3>{sec_title}</h3>")
        p.append(_render_visual(c["visual"]))
        if c["visual2"]:
            p.append(f"<div style='margin-top:8px'>{_render_visual(c['visual2'])}</div>")
        note = VIS.roles_note(c["visual"], c["visual2"])
        if note:
            p.append(f"<p class='legend'>{_roles_html(note)}</p>")
        if c["visual_note"]:
            p.append(f"<p class='muted'>{_esc(c['visual_note'])}</p>")

    # Section 3: What was run
    has_run = any([c["model"], c.get("equations_png"), c["inputs"], c["corners"], c["open_tool"], c["corner_table"], c["commands"], c["netlist"]])
    if has_run:
        p.append("<h3>3. What was run</h3>")
        if c.get("equations_png"):
            p.append(f"<div class='eq-box'><div class='muted' style='margin-bottom:4px'><b>Governing equations</b></div>{_img64(c['equations_png'])}</div>")
        p.append("<table class='kv'>")
        if c["model"]:
            p.append(f"<tr><td>Model / method</td><td>{_esc(c['model'])}</td></tr>")
        if c["inputs"]:
            lis = "".join(f"<li>{_esc(inp['text'])}{_sheet_badge(inp['sheet'])}</li>" for inp in c["inputs"])
            p.append(f"<tr><td>Inputs &amp; datasheets</td><td><ul style='margin:0;padding-left:18px'>{lis}</ul></td></tr>")
        if c["corners"]:
            lis = "".join(f"<li>{_esc(x)}</li>" for x in c["corners"])
            p.append(f"<tr><td>Corners searched</td><td><ul style='margin:0;padding-left:18px'>{lis}</ul></td></tr>")
        if c["open_tool"]:
            p.append(f"<tr><td>Open in tool</td><td>{_cmd_block(c['open_tool'])}</td></tr>")
        p.append("</table>")
        if c["corner_table"]:
            ct = c["corner_table"]
            p.append(f"<details><summary>{_esc(ct['title'] or 'Corner table')}</summary>{_html_table(ct)}</details>")
        if c["commands"]:
            p.append(f"<details><summary>Rerun commands</summary>{_cmd_block(chr(10).join(c['commands']))}</details>")
        if c["netlist"]:
            p.append(f"<details><summary>Netlist (.cir) as run</summary>{_cmd_block(c['netlist'])}</details>")

    # Section 4: Result
    if c["result_figure"] or c["result_table"] or c["moved"]:
        p.append("<h3>4. Result</h3>")
        if c["result_figure"]:
            p.append(_img64(c["result_figure"]))
        if c["result_table"]:
            p.append(_html_table(c["result_table"]))
        if c["result_note"]:
            p.append(f"<p class='muted'>{_esc(c['result_note'])}</p>")
        if deep and c["moved"]:
            p.append(f"<div class='moved'><b>How the number moved.</b> {_esc(c['moved'])}</div>")

    # Section 5: Verdict
    if deep and c["dd_verdict"] or c["rows"] or c["changes"]:
        p.append("<h3>5. Verdict</h3>")
        if deep and c["dd_verdict"]:
            p.append(f"<div class='verdict' style='border-color:#b86b00'><p><b>Recommendation.</b> {_esc(c['dd_verdict'])}</p></div>")
        # Lead with Gap / Marginal / Decision rows first; keep every Meets / Information row in full detail after them
        attn_set = {"Gap", "Above reference floor", "Below reference minimum", "Marginal", "Decision needed", "Not checked yet"}
        valid_rids = [rid for rid in c["rows"] if rid in rows]
        flagged_rids = sorted(
            [rid for rid in valid_rids if rows[rid].status in attn_set],
            key=lambda rid: SC.STATUS_ORDER.index(rows[rid].status) if rows[rid].status in SC.STATUS_ORDER else 99,
        )
        passing_rids = [rid for rid in valid_rids if rows[rid].status not in attn_set]
        for group_title, group_rids in (
            (("Items needing attention", flagged_rids), ("Passing & informational items (full arithmetic)", passing_rids))
            if (flagged_rids and passing_rids)
            else (("", flagged_rids + passing_rids),)
        ):
            if group_title:
                p.append(f"<p class='muted' style='margin:10px 0 4px'><b>{_esc(group_title)}</b></p>")
            for rid in group_rids:
                r = rows[rid]
                v = c["verdicts"][rid]
                edge = SC.STATUS_EDGE.get(r.status, "#999")
                p.append(
                    f"<div class='verdict' style='border-color:{edge}'><p><b>{_esc(rid)}</b> "
                    f"({_esc(r.members_text())}) {_chip(r.status)}{_sheet_badge(v.get('sheet'))}</p>"
                    + "".join(f"<p>{_esc(ln)}</p>" for ln in v["lines"])
                    + "</div>"
                )
        if c.get("next_step"):
            p.append(f"<div class='nextstep'><b>Recommended next step.</b> {_esc(c['next_step'])}</div>")
        if c["changes"]:
            p.append(f"<p><b>What would change it.</b> {_esc(c['changes'])}</p>")

    # Section 6: Where it leads
    if c["findings"] or c["deep"] or c["no_follow"] or c.get("row_no_follow"):
        p.append("<h3>6. Where it leads</h3><ul>")
        for f in c["findings"]:
            sev = SC.severity_suffix(f)
            p.append(f"<li><b>{_esc(f['id'])}</b>{_esc(sev)}: {_esc(f['what'])}</li>")
        if c["deep"]:
            d = next((x for x in cards if x["id"] == c["deep"]), None)
            if d:
                p.append(f"<li>Deep dive: <a href='#{_esc(d['id'])}'>{_esc(d['title'])}</a></li>")
        if c["no_follow"]:
            p.append(f"<li>{_esc(c['no_follow'])}</li>")
        for rid, nf_txt in (c.get("row_no_follow") or {}).items():
            p.append(f"<li><b>{_esc(short_labels.get(rid, rid))}</b> (no follow): {_esc(nf_txt)}</li>")
        p.append("</ul>")

    p.append("</section>")
    return "\n".join(p)


def render_html(bundle: dict, out_path: Path) -> Path:
    """Render the complete interactive HTML audit dashboard."""
    rows = bundle["rows"]
    cards = bundle["cards"]
    card_of_row = {rid: c["id"] for c in cards for rid in c["rows"]}
    slice_rows = [rid for c in cards for rid in c["rows"] if rid in rows]
    core_rows = [rid for c in cards if not c["outside"] for rid in c["rows"] if rid in rows]

    counts: dict[str, int] = {}
    for rid in core_rows:
        st = rows[rid].status
        counts[st] = counts.get(st, 0) + 1

    # Sidebar navigation
    nav = [
        "<nav class='sidebar'>",
        f"<h2>{_esc(bundle['title'])}</h2>",
        f"<div class='meta'>{_esc(bundle['analysis_name'])} &middot; {len(cards)} cards</div>",
        "<input class='search' type='search' placeholder='Filter refdes, row, card…' oninput='searchAll(this.value)'>",
        "<div class='nav-sec'>Overview</div>",
        "<a href='#top'><span class='dot' style='background:#6ea8fe'></span>Survey table</a>",
    ]
    if bundle.get("context"):
        nav.append("<a href='#context'><span class='dot' style='background:#4a6fa5'></span>Scope &amp; context</a>")
    if bundle.get("attention_items"):
        nav.append("<a href='#attention'><span class='dot' style='background:#b3261e'></span>Gaps &amp; next steps</a>")
    if bundle["decisions"]:
        nav.append("<a href='#decisions'><span class='dot' style='background:#1f5fa8'></span>Decisions needed</a>")
    if bundle.get("proposed_changes"):
        nav.append("<a href='#changes'><span class='dot' style='background:#2e7d32'></span>Proposed changes</a>")
    nav.append("<div class='nav-sec'>Evidence cards</div>")
    for c in cards:
        st = _card_worst_status(c, rows)
        col = "#b86b00" if c["kind"] == "deep_dive" else SC.STATUS_EDGE.get(st, "#8fa6c7")
        cls = "card-link deep" if c["kind"] == "deep_dive" else "card-link"
        prefix = "&#8627; " if c["kind"] == "deep_dive" else ""
        members = " ".join(rows[r].members_text() for r in c["rows"] if r in rows)
        search_txt = _esc((c["short"] + " " + c["title"] + " " + " ".join(c["rows"]) + " " + members).lower())
        nav.append(
            f"<a class='{cls}' href='#{_esc(c['id'])}' data-search='{search_txt}'>"
            f"<span class='dot' style='background:{col}'></span>{prefix}{_esc(c['short'])}</a>"
        )
    nav.append("</nav>")

    # Main content
    body = [f"<h1 id='top'>{_esc(bundle['title'])}</h1>"]
    body.append(
        f"<p class='sub'>{_esc(bundle['subtitle'])} &middot; Source: <code>{_esc(Path(bundle['source_yaml']).name)}</code> "
        f"+ <code>analysis/{_esc(bundle['analysis_name'])}/coverage.yaml</code></p>"
    )
    if bundle["summary"]:
        body.append(f"<p>{_esc(bundle['summary'])}</p>")

    # KPI strip
    kpis = [f"<div class='kpi'><b>{len(core_rows)}</b><span>survey rows</span></div>"]
    for st in SC.STATUS_ORDER:
        if st in counts:
            kpis.append(f"<div class='kpi'>{_chip(st)} <b>{counts[st]}</b></div>")
    body.append("<div class='kpi-strip'>" + "".join(kpis) + "</div>")

    # Scope & System Context
    ctx = bundle.get("context")
    if ctx:
        body.append("<div class='context-box' id='context'><h3>Scope &amp; system context</h3>")
        left_parts = []
        if ctx.get("in_scope"):
            left_parts.append(f"<p><b>In scope:</b> {_esc(ctx['in_scope'])}</p>")
        if ctx.get("out_of_scope"):
            left_parts.append(f"<p><b>Out of scope:</b> {_esc(ctx['out_of_scope'])}</p>")
        if ctx.get("conditions"):
            lis = "".join(f"<li>{_esc(x)}</li>" for x in ctx["conditions"])
            left_parts.append(f"<p><b>Operating conditions &amp; corners:</b></p><ul style='margin:4px 0 0;padding-left:18px'>{lis}</ul>")
        if ctx.get("system_figure"):
            cap = f"<p class='muted'>{_esc(ctx['system_caption'])}</p>" if ctx.get("system_caption") else ""
            body.append(
                f"<div class='context-grid'><div>{''.join(left_parts)}</div>"
                f"<div>{_img64(ctx['system_figure'])}{cap}</div></div>"
            )
        else:
            body.append("".join(left_parts))
        body.append("</div>")

    # Attention Required: Flagged Gaps, Marginals & Next Steps
    if bundle.get("attention_items"):
        att_rows = []
        for it in bundle["attention_items"]:
            lim_bit = f" vs {_esc(it['limit'])}" if it["limit"] else ""
            m_bit = f" ({_esc(it['margin'])})" if it["margin"] else ""
            dd_link = (
                f" <a href='#{_esc(it['deep_dive_id'])}' style='font-weight:600;color:#8a5300'>[{_esc(it['deep_dive_short'])}]</a>"
                if it.get("deep_dive_id")
                else ""
            )
            att_rows.append(
                f"<tr><td><a href='#{_esc(it['card_id'])}'>{_esc(it['label'])}</a></td>"
                f"<td>{_chip(it['status'])}</td>"
                f"<td>{_esc(it['worst'])}{lim_bit}{m_bit}</td>"
                f"<td><b>{_esc(SC.finding_label(it))}</b>{dd_link}</td>"
                f"<td>{_esc(it['next_step'])}</td></tr>"
            )
        body.append(
            "<div class='attention-box' id='attention'>"
            f"<h3>Attention required: flagged gaps, marginals &amp; next steps ({len(bundle['attention_items'])})</h3>"
            "<div class='tbl-wrap'><table><thead><tr>"
            "<th>Item</th><th>Status</th><th>Worst vs Limit (Margin)</th><th>Finding / Deep Dive</th><th>Recommended next step</th>"
            "</tr></thead><tbody>" + "".join(att_rows) + "</tbody></table></div></div>"
        )

    # Deep-Dive Recommendations (traced directly to flagged findings & rows)
    if bundle.get("deep_recommendations"):
        dd_trs = []
        for r in bundle["deep_recommendations"]:
            f_txt = ", ".join(f"<b>{_esc(f)}</b>" for f in r["findings"])
            r_links = ", ".join(
                f"<a href='#{_esc(card_of_row.get(rid, 'top'))}'>{_esc(bundle['short_labels'].get(rid, rid))}</a>"
                for rid in r["raised_by"]
            )
            trace_cell = f"{f_txt}" + (f"<br><span class='muted'>{r_links}</span>" if r_links else "")
            dd_trs.append(
                f"<tr><td><a href='#{_esc(r['card_id'])}'><b>{_esc(r['short'])}</b></a></td>"
                f"<td>{trace_cell}</td>"
                f"<td>{_esc(r['verdict'])}</td>"
                f"<td>{_esc(r['next_step'])}</td></tr>"
            )
        body.append(
            "<div class='changes-box' id='deep-recs'>"
            f"<h3>Deep-dive recommendations (traced to findings)</h3>"
            "<div class='tbl-wrap'><table><thead><tr>"
            "<th>Deep dive</th><th>Traced findings &amp; rows</th><th>Recommendation</th><th>Next step</th>"
            "</tr></thead><tbody>" + "".join(dd_trs) + "</tbody></table></div></div>"
        )

    # Decisions box
    if bundle["decisions"]:
        body.append("<div class='decisions' id='decisions'><h3>Decisions needed</h3><ul>")
        for d in bundle["decisions"]:
            gate = f" <span class='muted'>(needed by: {_esc(d['gate'])})</span>" if d.get("gate") else ""
            rec = f" <b>Rec:</b> {_esc(d['recommendation'])}" if d.get("recommendation") else ""
            body.append(f"<li><b>{_esc(d['question'])}</b>{rec}{gate}</li>")
        body.append("</ul></div>")

    # Proposed Changes & Action Plan
    if bundle.get("proposed_changes"):
        ch_rows = [
            [ch["area"], ch["change"], ch["effect"], ch["impact"], ch["finding"], ch["owner"], ch["gate"]]
            for ch in bundle["proposed_changes"]
        ]
        ch_tbl = dict(
            headers=["Area / Refdes", "Proposed change", "Margin / effect", "BOM / layout impact", "Finding", "Owner", "Gate"],
            rows=ch_rows,
        )
        body.append(f"<div class='changes-box' id='changes'><h3>Proposed changes &amp; action plan</h3>{_html_table(ch_tbl)}</div>")

    # Survey table
    body.append("<h2>Survey table</h2>")
    present_statuses = [st for st in SC.STATUS_ORDER if any(rows[r].status == st for r in slice_rows)]
    btns = [
        "<button class='on' onclick=\"filt('all',this)\">All</button>",
        "<button onclick=\"filt('attention',this)\">Decisions &amp; Gaps</button>",
        "<button onclick=\"filt('flagged',this)\">Flagged only</button>",
    ] + [f"<button onclick=\"filt('{_esc(s)}',this)\">{_esc(s)}</button>" for s in present_statuses]
    body.append("<div class='filters'>Show: " + "".join(btns) + "</div>")

    ordered_slice = sorted(
        slice_rows,
        key=lambda rid: (SC.STATUS_ORDER.index(rows[rid].status) if rows[rid].status in SC.STATUS_ORDER else 99),
    )
    head = ["Row", "What is checked", "Items", "Method", "Typical", "Worst (corner)", "Limit / ref", "Margin", "Status", "Card"]
    trs = []
    for rid in ordered_slice:
        r = rows[rid]
        u = SC.row_unit(r)
        corner = (r.spec.get("result") or {}).get("corner", "")
        cid = card_of_row[rid]
        cname = next(c["short"] for c in cards if c["id"] == cid)
        flagged = "1" if getattr(r, "flagged", False) else "0"
        typ_s = f"{r.typ.text} {u}".strip() if r.typ else ""
        worst_s = (f"{r.worst.text} {u}".strip() + (f" ({corner})" if corner else "")) if r.worst else ""
        trs.append(
            f"<tr data-status='{_esc(r.status)}' data-flagged='{flagged}'>"
            f"<td><a href='#{_esc(cid)}'>{_esc(rid)}</a>{_answers_html(r)}</td>"
            f"<td>{_esc(r.spec.get('what', ''))}</td>"
            f"<td>{_esc(r.members_text())}</td>"
            f"<td>{_esc(r.method)}</td>"
            f"<td>{_esc(typ_s)}</td>"
            f"<td>{_esc(worst_s)}</td>"
            f"<td>{_esc(SC.CH.limit_text(r))}</td>"
            f"<td>{_esc(SC.margin_text(r))}</td>"
            f"<td>{_chip(r.status)}</td>"
            f"<td><a href='#{_esc(cid)}'>{_esc(cname)}</a></td></tr>"
        )
    body.append(
        "<div class='tbl-wrap'><table id='survey'><thead><tr>"
        + "".join(f"<th>{h}</th>" for h in head)
        + "</tr></thead><tbody>"
        + "".join(trs)
        + "</tbody></table></div>"
    )

    for c in cards:
        body.append(_render_card(c, bundle, card_of_row))

    if bundle["conclusions"]:
        body.append("<section class='card'><h2>Conclusions</h2><ul>")
        for ln in bundle["conclusions"]:
            body.append(f"<li>{_esc(ln)}</li>")
        body.append("</ul></section>")

    html_doc = (
        f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{_esc(bundle['title'])}</title>"
        f"<style>{CSS}</style><script>{JS}</script></head>"
        f"<body><div class='shell'>{''.join(nav)}<main>{''.join(body)}</main></div></body></html>"
    )
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc)
    return out_path
