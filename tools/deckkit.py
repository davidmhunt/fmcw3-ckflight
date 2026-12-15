#!/usr/bin/env python3
"""Build an analysis deck (`deck.yaml`) from one review data file, `analysis/NN_name/review.yaml` (ana-13 step 2).

An analysis writes its models, its tests and `review.yaml`; it does not write slide layout. `review.yaml` holds words and
references to facts. The builder lays out the slides in the order of docs/design-review-decks.md:

    title, purpose, Survey (when the folder has a coverage.yaml that is not a draft: what was looked at, the coverage
    table, what the survey flags), how it was checked, system picture, corners, anchor, Methods (a divider, then a group
    per evaluation), Results and decisions (a divider, bottom line by root cause, decision table, item slides, the rest
    meets, risks and actions), Backup (tables, how to reproduce)

    ./run python3 tools/deckkit.py analysis/33_rf_chain             write deck.yaml and build/sources.csv
    ./run python3 tools/deckkit.py analysis/33_rf_chain --check     build in memory, print the outline, write nothing

What the data file may hold, field by field, is the scaffold of tools/new_analysis.py and the module's `SCHEMA` text below.

Rules the builder enforces (a DeckError names the field):

  * A number in prose is a fact. Text is written with `{fact}` (or `{fact|abs}`, `{fact|neg}`, `{fact|plus}`); a digit string that
    is not inside a reference is refused, except a requirement, method, decision, slide or row number, a refdes or part name
    (a digit glued to letters), and the phrases listed with a reason under `allow:`. A constant of the model that has no fact
    is declared under `facts:` with its value and source.
  * A status is derived, never typed. A check gives the facts of its typical, worst and worst-with-temperature results and its
    limit (value, type min, max or band, kind and source); the margin is computed and judged: Gap below the limit, Marginal
    inside the tight margin (3 dB, 10 %) or inside the stated uncertainty on either side, Meets otherwise. A check whose
    answer is a choice (`rule: choice`) is Decision needed (Gap when its `gap_if` fact is under its bound), one whose number is
    unpublished (`rule: unpublished`) is Not checked yet. A check against a reference that is not a limit (`rule: reference`: a
    floor the user has not yet turned into a criterion) is computed like a margin but is never a Gap or a Meets: it is Above
    reference floor (margin below zero at the worst case) or Below reference floor, counted apart in the bottom line; when the check
    states an uncertainty (`margin.uncertainty`) and the worst margin is inside it, the sign is not known and the word is At
    reference floor.
  * A slide reference is a key: `@@tx@@` (the item slide of check tx), `@@m1@@` or `@@m.key@@` (the first slide of a method),
    `@@d.key@@` (a decision's number), `@@row.key@@` (a check's row of the bottom line), `@@bottom@@`. The build fills the
    slide number; an unknown key is an error.
  * Tables of more than 12 rows are split over slides "(1 of 2)".
  * `build/sources.csv` lists, per slide, every fact it prints with its value, data file and key, model and model line, inputs.

The facts come from `build/facts.json` (name -> printed text) and `build/facts_sources.csv`, written by the analysis's own
facts step (the way `rfdata.py` of 33_rf_chain records them); `Facts` is the lookup.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
MEETS, MARGINAL, GAP, NOTYET, DECIDE, INFO = "Meets", "Marginal", "Gap", "Not checked yet", "Decision needed", "Information"
ABOVE_REF, BELOW_REF = "Above reference floor", "Below reference floor"      # a comparison with a reference that is not a limit (rule: reference)
AT_REF = "At reference floor"         # the same, when the worst margin is inside the stated uncertainty of the model: the sign is not known
# a minimum-type reference is on its wrong side below it: the words name the side, the severity is the floor's
MIN_BELOW_REF, MIN_ABOVE_REF, MIN_AT_REF = "Below reference minimum", "Above reference minimum", "At reference minimum"
SEVERITY = {GAP: 0, ABOVE_REF: 1, MIN_BELOW_REF: 1, MARGINAL: 2, DECIDE: 3, NOTYET: 4, AT_REF: 5, MIN_AT_REF: 5, BELOW_REF: 6,
            MIN_ABOVE_REF: 6, MEETS: 7, INFO: 8}
REF_STATUSES = (ABOVE_REF, BELOW_REF, AT_REF, MIN_BELOW_REF, MIN_ABOVE_REF, MIN_AT_REF)


def ref_status(m: float, unc: float | None, ltype: str = "max") -> str:
    """The words of a comparison with a reference (rule: reference): `m` the worst margin, negative on the wrong side. A
    max-type reference (a floor) is wrong above it, a min-type one below it; inside the uncertainty the side is not known."""
    minimum = ltype == "min"
    if unc is not None and abs(m) <= unc:
        return MIN_AT_REF if minimum else AT_REF
    if minimum:
        return MIN_BELOW_REF if m < 0 else MIN_ABOVE_REF
    return ABOVE_REF if m < 0 else BELOW_REF
TEMPLATE = "tools/templates/CPSL@Duke_Template.pptx"
ROWS_PER_SLIDE = 12
BOTTOM_PER_SLIDE = 5
RULES = ("margin", "reference", "choice", "unpublished", "information")
KINDS_NEEDED = "the limit's kind (absolute maximum, recommended operating range, the requirement, a recommendation)"

SCHEMA = """title, board, template, facts{name:{value,source}}, allow{phrase:reason}, status_rule{tight,unit},
purpose{covers,not_covered,reading_order,sources}, how{steps[{head,lines[]}],sources}, system{figure,bullet,sources}, decisions_per,
corners[{parameter,range,source,used_in}], worst_combination, anchors[{model,anchor,how_close,settles}], anchor_note,
evaluations[{key,name,about,question,method,parts,inputs,conditions,limits,picture{file,caption,sch_crop|board},sources,
  diagram{figure,title,bullets,width,sources}, figures[{title,figure|table,bullets|note,width,widths,size,max_h,sources}],
  run[{head,cmd,why}], test{head,cmd,why}, run_sources, rows[]}],
checks[{id,item,requirement|tag,rule,gap_if{fact,below},root,title,finding,why,result{typ,worst,worst_temp},result_text,
  limit{fact|lo,hi,type,unit,kind,source},margin{unit,tight,uncertainty,relative,judged[],facts[],text},method,figure,caption,
  options[{text,cost}],recommendation,status_note,how_extra,sources,bottom{title,dependents,number,consequence},rest{result,limit,margin}}],
rest{title,dependents,number,consequence,note,sources}, decisions[{id,check,question,options[{text,cost,consequence}],
  recommendation,gate}], risks[{item,check,owner,closes}], backup[{key,title,table|figure,size,widths,max_h,note,sources}],
reproduce[{head,cmd,why}], bottom_title_short (true: shorten the bottom-line title words when six statuses do not fit one line)
(the Survey section comes from coverage.yaml beside review.yaml: see tools/coverage.py SCHEMA; an evaluation's `rows`
lists the survey rows it answers)"""
SURVEY_PER = 6                       # rows per slide of the coverage table (seven columns at 12 pt; more is split again by the template)


class DeckError(Exception):
    pass


# --------------------------------------------------------------------------------------------------------- the facts
class Facts:
    """Facts by name: the printed text, its numeric value, and where each came from. `used` collects the names read since
    the last `take()` (the facts of one slide)."""

    def __init__(self, text: dict[str, str], sources: list[dict] | None = None):
        self._t = {k: str(v) for k, v in text.items()}
        self.src = {r["fact"]: r for r in (sources or [])}
        self.used: set[str] = set()

    @classmethod
    def from_dir(cls, adir: Path) -> "Facts":
        b = Path(adir) / "build"
        text = json.loads((b / "facts.json").read_text())
        src = []
        p = b / "facts_sources.csv"
        if p.exists():
            with p.open(newline="") as fh:
                src = list(csv.DictReader(fh))
        return cls(text, src)

    def declare(self, name: str, value, source: str) -> None:
        if name in self._t:
            raise DeckError(f"facts: {name!r} is already a fact of the analysis")
        self._t[name] = str(value)
        self.src[name] = dict(fact=name, value=str(value), file="review.yaml", key=f"facts.{name} ({source})", model="", line="", inputs="")

    def __contains__(self, name: str) -> bool:
        return name in self._t

    def text(self, name: str, mod: str | None = None) -> str:
        if name not in self._t:
            raise DeckError(f"{name!r} is not a fact (a number in a review is a fact of the analysis, or a stated constant under `facts:`)")
        self.used.add(name)
        s = self._t[name]
        if mod is None:
            return s
        v = self.value(name)
        nd = len(s.split(".")[1]) if "." in s else 0
        if mod == "abs":
            return f"{abs(v):.{nd}f}"
        if mod == "neg":
            return f"{-v:.{nd}f}"
        if mod == "plus":
            return f"{v:+.{nd}f}"
        raise DeckError(f"{{{name}|{mod}}}: unknown modifier (abs, neg, plus)")

    def value(self, name: str) -> float:
        if name not in self._t:
            raise DeckError(f"{name!r} is not a fact")
        self.used.add(name)
        m = re.match(r"\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", self._t[name].replace("−", "-"))
        if not m:
            raise DeckError(f"fact {name!r} = {self._t[name]!r} is not a number")
        return float(m.group(1))

    def decimals(self, *names: str) -> int:
        return max((len(self._t[n].split(".")[1]) if "." in self._t[n] else 0) for n in names)

    def take(self) -> set[str]:
        u, self.used = self.used, set()
        return u


REF = re.compile(r"\{([A-Za-z_]\w*)(?:\|(\w+))?\}")
SLIDE_REF = re.compile(r"@@([\w.]+)@@")
NUMBER = re.compile(r"(?<![\w.])\d[\d.,]*")
NUM_OK = re.compile(r"\b(?:Requirements?|Methods?|[Dd]ecisions?|[Ss]lides?|[Rr]ows?)\s+$")


def judge(margin: float, tight: float, unc: float | None = None) -> str:
    """Gap below the limit, Marginal inside `tight` of it or inside the uncertainty on either side, Meets otherwise."""
    if unc is not None and abs(margin) < unc:
        return MARGINAL
    if margin < 0:
        return GAP
    return MARGINAL if margin < tight else MEETS


def req_numbers(root: Path = ROOT) -> dict[str, int]:
    """Requirement numbers as in the table of docs/requirements.md, by lower-case name."""
    out = {}
    for line in (root / "docs" / "requirements.md").read_text().splitlines():
        m = re.match(r"\| REQ-(\d\d) \| ([^|]+) \|", line)
        if m:
            out[m.group(2).strip().lower()] = int(m.group(1))
    return out


def _g(x: float) -> str:
    return f"{x:g}"


# --------------------------------------------------------------------------------------------------------- the builder
class Builder:
    def __init__(self, review: dict, facts: Facts, adir: Path, hooks: dict | None = None, pictures: bool = False, survey=None):
        self.r = review
        self.F = facts
        self.adir = Path(adir)
        self.survey = survey            # a tools/coverage.py Survey (not a draft), or None: no Survey section
        self.hooks = hooks or {}
        self.render_pictures = pictures
        self.slides: list[tuple[str, dict]] = []
        self.used: dict[str, set[str]] = {}
        self.where = ""
        for name, d in (review.get("facts") or {}).items():
            if not isinstance(d, dict) or "value" not in d or not d.get("source"):
                raise DeckError(f"facts.{name}: a stated constant needs a value and its source")
            facts.declare(name, d["value"], d["source"])
        self.allow = review.get("allow") or {}
        for ph, why in self.allow.items():
            if not why:
                raise DeckError(f"allow: {ph!r} needs the reason it is not a fact")
        sr = review.get("status_rule") or {}
        self.tight = float(sr.get("tight", 3.0))
        self.unit = str(sr.get("unit", "dB"))
        self.evals = review.get("evaluations") or []
        self.checks = review.get("checks") or []
        self.ids = [c["id"] for c in self.checks]
        if len(set(self.ids)) != len(self.ids):
            raise DeckError("checks: an id is used twice")
        self.dec = review.get("decisions") or []
        self.dec_no = {d["id"]: i for i, d in enumerate(self.dec, 1)}
        self.ev = {}
        self.order: list[str] = []
        self.rows_n: dict[str, int] = {}

    # ----------------------------------------------------------------------------------------------- text
    def t(self, text, where: str = "") -> str:
        """Prose: facts filled in, a number that is not a fact refused. Slide references are left for the end."""
        if text is None:
            return ""
        s = str(text)
        where = where or self.where
        probe = s
        for ph in self.allow:
            probe = probe.replace(ph, " ")
        probe = re.sub(r"\b[12]-RX\b", " ", probe)          # the board's name
        probe = REF.sub(" ", probe)
        probe = SLIDE_REF.sub(" ", probe)
        for m in NUMBER.finditer(probe):
            if NUM_OK.search(probe[:m.start()]):
                continue
            raise DeckError(f"{where}: the number {m.group(0).rstrip('.,')!r} in {s[:70]!r} is not a fact (write {{fact}}, declare it under facts:, or list the phrase under allow:)")
        return REF.sub(lambda m: self.F.text(m.group(1), m.group(2)), s)

    def L(self, items, where: str = "") -> list[str]:
        return [self.t(x, where) for x in (items or [])]

    def raw(self, x) -> str:
        """A command: written as it is, with `{fact}` references filled (a what-if value), no number refused."""
        return REF.sub(lambda m: self.F.text(m.group(1), m.group(2)), str(x))

    # ----------------------------------------------------------------------------------------------- checks
    def evaluate(self, c: dict) -> dict:
        """The status of a check from its facts and rule, with the margins it was judged on."""
        self.where = f"checks.{c['id']}"
        self.F.take()
        if "status" in c:
            raise DeckError(f"{self.where}: a status is derived from the numbers and the rule, never typed")
        rule = c.get("rule", "margin")
        if rule not in RULES:
            raise DeckError(f"{self.where}: rule {rule!r} is not one of {RULES}")
        out = {"rule": rule, "margins": {}, "judged": None}
        mg = c.get("margin") or {}
        unit = mg.get("unit", self.unit)
        tight = float(mg.get("tight", self.tight))
        unc = self.F.value(mg["uncertainty"]) if mg.get("uncertainty") else None
        out.update(unit=unit, tight=tight, unc=unc)
        if rule == "unpublished":
            out["status"] = NOTYET
        elif rule == "information":
            out["status"] = INFO
        elif rule == "choice":
            g = c.get("gap_if")
            out["status"] = GAP if g and self.F.value(g["fact"]) < float(g["below"]) else DECIDE
        else:
            if mg.get("facts"):
                ms = {k: self.F.value(k) for k in mg["facts"]}
                nd = self.F.decimals(*mg["facts"])
            else:
                lim = c.get("limit") or {}
                res = c.get("result") or {}
                if not lim or not res:
                    raise DeckError(f"{self.where}: rule margin needs `limit` and `result` (or margin.facts)")
                if lim.get("type") not in ("min", "max", "band"):
                    raise DeckError(f"{self.where}: limit.type is min, max or band")
                if not lim.get("kind"):
                    raise DeckError(f"{self.where}: limit.kind missing: {KINDS_NEEDED}")
                cases = mg.get("judged") or [k for k in ("worst", "worst_temp") if k in res] or ["typ"]
                ms, names = {}, [res[k] for k in cases if k in res]
                for k in cases:
                    if k not in res:
                        raise DeckError(f"{self.where}: margin.judged names {k!r}, not in result")
                    v = self.F.value(res[k])
                    if lim["type"] == "band":
                        lo, hi = self.F.value(lim["lo"]), self.F.value(lim["hi"])
                        m = min(v - lo, hi - v)
                        ref = hi - lo
                    else:
                        ref = self.F.value(lim["fact"])
                        m = v - ref if lim["type"] == "min" else ref - v
                    ms[k] = m * 100 / abs(ref) if mg.get("relative") and ref else m
                nd = self.F.decimals(*names, *(lim[x] for x in ("fact", "lo", "hi") if x in lim))
            worst_k = min(ms, key=ms.get)
            out.update(margins=ms, worst=ms[worst_k], worst_case=worst_k, nd=0 if mg.get("relative") else nd)
            if rule == "reference":
                out["status"] = ref_status(ms[worst_k], unc, (c.get("limit") or {}).get("type", "max"))
            else:
                out["status"] = judge(ms[worst_k], tight, unc)
        out["used"] = self.F.take()
        return out

    def margin_text(self, c: dict, ev: dict) -> str:
        mg = c.get("margin") or {}
        if mg.get("text"):
            return self.t(mg["text"])
        if ev["rule"] != "margin":
            return "Not a number: no limit applies yet." if ev["rule"] == "unpublished" else "No limit applies."
        nd, u = ev["nd"], ev["unit"]
        label = {"typ": "typical", "worst": "worst over tolerance and supply", "worst_temp": "worst with the local temperature"}
        parts = [f"{v:+.{nd}f} {u} {label.get(k, 'by the model')}" for k, v in ev["margins"].items()]
        s = "; ".join(parts)
        if ev["unc"] is not None:
            s += f"; the model's uncertainty is +-{self.F.text(c['margin']['uncertainty'])} {u}"
        return s

    def limit_text(self, c: dict) -> str:
        lim = c.get("limit")
        if not lim:
            return self.t(c.get("limit_text", "No limit applies yet."))
        u = lim.get("unit", "")
        sp = f" {u}" if u else ""
        if lim["type"] == "band":
            body = f"{self.F.text(lim['lo'])} to {self.F.text(lim['hi'])}{sp}"
        else:
            body = f"{'At least' if lim['type'] == 'min' else 'At most'} {self.F.text(lim['fact'])}{sp}"
        src = f"; {self.t(lim['source'])}" if lim.get("source") else ""
        return f"{body} ({self.t(lim['kind'])}{src})."

    def result_text(self, c: dict) -> str:
        if c.get("result_text"):
            return self.t(c["result_text"])
        res = c.get("result") or {}
        u = (c.get("limit") or {}).get("unit", "")
        sp = f" {u}" if u else ""
        names = {"typ": "Typical", "worst": "worst over tolerance and supply", "worst_temp": "worst with the local temperature"}
        return "; ".join(f"{names[k]} {self.F.text(res[k])}{sp}" for k in names if k in res) + "."

    def method_ref(self, key: str) -> str:
        for i, e in enumerate(self.evals, 1):
            if e["key"] == key:
                return f"Method {i}: {e['name']}, slide @@m{i}@@"
        raise DeckError(f"{self.where}: method {key!r} is not an evaluation")

    # ----------------------------------------------------------------------------------------------- slides
    def add(self, key: str, s: dict) -> None:
        if any(k == key for k, _ in self.slides):
            raise DeckError(f"slide key {key!r} is used twice")
        self.used[key] = self.F.take()
        self.slides.append((key, s))

    def tag_of(self, c: dict) -> str:
        if c.get("tag"):
            return self.t(c["tag"])
        if c.get("requirement"):
            n = req_numbers().get(str(c["requirement"]).lower())
            if n is None:
                raise DeckError(f"{self.where}: requirement {c['requirement']!r} is not in docs/requirements.md")
            return f"Requirement {n}"
        raise DeckError(f"{self.where}: a check names its requirement (or a `tag`)")

    def item_slide(self, c: dict, ev: dict) -> dict:
        self.where = f"checks.{c['id']}"
        for k in ("title", "finding", "why", "recommendation"):
            if not c.get(k):
                raise DeckError(f"{self.where}: {k} is missing")
        self.F.used |= ev["used"]
        opts = "; ".join(f"{self.t(o['text'])} ({self.t(o['cost'])})" for o in c.get("options") or [])
        opts = opts + "." if opts else "None needed."
        how = self.method_ref(c["method"]) + "." if c.get("method") else "Read from the stored results."
        if c.get("how_extra"):
            how += " " + self.t(c["how_extra"])
        d = [x for x in self.dec if x.get("check") == c["id"]]
        note = c.get("status_note")
        if note:
            status = self.t(note)
        elif d:
            status = f"Open: your decision (decision @@d.{d[0]['id']}@@)."
        elif ev["status"] == NOTYET:
            status = "Open: waiting for data."
        elif ev["status"] in (ABOVE_REF, BELOW_REF, AT_REF):
            status = "Open: compared with a reference floor until your criterion is set."
        elif ev["status"] in REF_STATUSES:
            status = "Open: compared with a reference minimum until your criterion is set."
        else:
            status = "Open."
        rows = [["Finding", self.t(c["finding"])], ["Why it matters", self.t(c["why"])], ["Result", self.result_text(c)],
                ["Limit", self.limit_text(c)], ["Margin", self.margin_text(c, ev)], ["How obtained", how], ["Options", opts],
                ["Recommendation", self.t(c["recommendation"])], ["Status", status]]
        s = {"layout": "summary", "title": self.t(c["title"]), "pills": [f"Result: {ev['status']}"], "tag": self.tag_of(c), "rows": rows,
             "size": 12, "gap": 0.08, "sources": c.get("sources", ""), "val_w": 5.6}
        if c.get("figure"):
            s.update({"fig_h": 4.95, "figure": c["figure"], "caption": self.t(c.get("caption", ""))})
        return s

    def table_slides(self, key, title, head, rows, widths, sources="", extra=None, per=ROWS_PER_SLIDE, **kw):
        """A table, split over slides of at most `per` rows: 'Title (1 of 2)'."""
        pages = [rows[i:i + per] for i in range(0, len(rows), per)] or [[]]
        for i, pg in enumerate(pages, 1):
            t = title if len(pages) == 1 else f"{title} ({i} of {len(pages)})"
            s = {"layout": "table", "title": t, "size": 12, "max_h": 5.3, "head": head, "rows": pg, "widths": widths, "sources": sources}
            s.update(kw)
            if extra:
                s.update(extra)
            self.add(key if i == 1 else f"{key}_{i}", s)

    def build(self) -> tuple[list[dict], dict]:
        r = self.r
        for k in ("title", "purpose", "how", "system"):
            if not r.get(k):
                raise DeckError(f"review.yaml: {k} is missing")
        evs = {c["id"]: self.evaluate(c) for c in self.checks}
        self.ev = evs
        by_id = {c["id"]: c for c in self.checks}
        for c in self.checks:
            if c.get("root") and c["root"] not in by_id:
                raise DeckError(f"checks.{c['id']}: root {c['root']!r} is not a check")
        roots = [c for c in self.checks if not c.get("root")]
        group = {c["id"]: [c["id"]] + [d["id"] for d in self.checks if d.get("root") == c["id"]] for c in roots}
        gstat = {k: min((evs[i]["status"] for i in ids), key=SEVERITY.get) for k, ids in group.items()}
        rest_ids = [c["id"] for c in self.checks if evs[c["id"]]["status"] == MEETS]
        main = [c for c in roots if gstat[c["id"]] != MEETS or any(evs[i]["status"] != MEETS for i in group[c["id"]])]
        main.sort(key=lambda c: SEVERITY[gstat[c["id"]]])        # stable: the data file's order within a status
        self.order = [c["id"] for c in main]
        self.rows_n = {}
        for n, c in enumerate(main, 1):
            for i in group[c["id"]]:
                self.rows_n[i] = n
        rest_n = len(main) + 1
        for i in rest_ids:
            self.rows_n.setdefault(i, rest_n)
        self.F.take()
        self.front()
        self.methods()
        self.results(main, group, gstat, rest_ids, by_id)
        self.back()
        return self.finish()

    # ----------------------------------------------------------------------------------------------- the front
    def front(self):
        r = self.r
        self.where = "title"
        self.add("title", {"layout": "title", "title": self.t(r["title"]), "subtitle": "Prepared by: David Hunt", "subtitle_pt": 22})
        p = r["purpose"]
        self.where = "purpose"
        ev_lines = [f"{i}. {e['name']}: {self.t(e.get('about') or e.get('question')).rstrip('.')}." for i, e in enumerate(self.evals, 1)]
        self.add("purpose", {"layout": "summary", "title": self.t(p.get("title", "Purpose and scope of the review")), "val_w": 10.0, "size": 12.5, "rows": [
            ["This review", self.t(p["covers"])], ["Not covered", self.t(p["not_covered"])], ["Evaluations", ev_lines],
            ["Reading order", self.t(p.get("reading_order", "How it was checked, the methods one by one, then the results and the decisions asked of you."))]],
            "sources": p.get("sources", "")})
        if self.survey is not None:
            self.survey_section()
        h = r["how"]
        self.where = "how"
        steps = [{"head": self.t(s["head"]), "lines": self.L(s["lines"])} for s in h["steps"]]
        tight = f"{_g(self.tight)} {self.unit}" if self.unit != "%" else f"{_g(self.tight)} %"
        rules = h.get("rules") or [[MEETS, "inside its limit at the worst case", "nothing"], [MARGINAL, f"inside {tight} of a limit, or within the uncertainty", "watch it, check on the bench"],
                                   ["Gap", "outside a limit at the worst case", "a decision with options"], [DECIDE, "the answer is a choice", "a row of the decision table"],
                                   [NOTYET, "a number is missing", "named in Risks and actions"]]
        if any(c.get("rule") == "reference" for c in self.checks):       # one row of the legend (the slide holds five): Meets and Gap are for limits only
            rules[0] = [MEETS, "inside a limit (not a reference floor)", "nothing"]
        self.add("method", {"layout": "method", "title": "How it was checked", "steps": steps, "rule_head": ["Status", "Means", "What follows"],
                            "rules": rules, "sources": h.get("sources", "")})
        sy = r["system"]
        self.where = "system"
        if self.hooks.get("system"):
            self.hooks["system"](self.numbers(), {n: self.ev[i]["status"] for i, n in self.rows_n.items()})
        self.add("system", {"layout": "figure", "title": "System picture: " + self.t(sy.get("title", "the subsystem, its levels and findings")), "figure": sy["figure"],
                            "width": float(sy.get("width", 12.6)), "bullets": [self.t(sy.get("bullet", "The numbers are the rows of the bottom line (slide @@bottom@@), coloured by status."))],
                            "sources": sy.get("sources", "")})
        self.where = "corners"
        rows = [[self.t(c["parameter"]), self.t(c["range"]), self.t(c["source"]), self.t(c.get("used_in", ""))] for c in r.get("corners") or []]
        if r.get("worst_combination"):
            rows.append(["Worst case", self.t(r["worst_combination"]), "the audit rule", "typical and worst columns"])
        if not rows:
            raise DeckError("review.yaml: corners is missing")
        self.table_slides("corners", "Corners: what varies and the worst case", ["Parameter varied", "Range", "Source", "Used in"], rows,
                          [2.5, 5.2, 2.6, 2.3], r.get("corners_sources", ""), max_h=5.3)
        self.where = "anchors"
        an = [[self.t(a["model"]), self.t(a["anchor"]), self.t(a["how_close"]), self.t(a["settles"])] for a in r.get("anchors") or []]
        if not an:
            raise DeckError("review.yaml: anchors is missing (every headline is compared with an anchor that is not the model)")
        extra = {"note": self.t(r["anchor_note"])} if r.get("anchor_note") else None
        self.table_slides("anchor", "Corners: the anchor each model was compared with", ["Model", "Anchor", "How close", "What settles it"], an,
                          [2.0, 4.4, 3.4, 2.8], r.get("anchor_sources", ""), extra=extra, max_h=5.0)

    # ----------------------------------------------------------------------------------------------- the Survey
    def _num_text(self, n) -> str:
        """A number of a survey row: through the facts when it is one (so build/sources.csv lists it), else as resolved."""
        if n is None:
            return ""
        return self.F.text(n.fact) if n.fact and n.fact in self.F else n.text

    def survey_section(self):
        """Survey: what was looked at (counts by method and status, what was excluded and why), the coverage table, and what
        the survey flags with the deep dive each flagged row leads to (the survey-first rule of docs/history/goals/analysis.md)."""
        import coverage as cov
        sv = self.survey
        self.where = "coverage.yaml"
        if sv.errors:
            raise DeckError("coverage.yaml: " + "; ".join(sv.errors[:4]) + (f" (and {len(sv.errors) - 4} more)" if len(sv.errors) > 4 else "")
                            + " (tools/coverage.py --check)")
        sub = sv.spec.get("subject") or {}
        if not sub.get("title"):
            raise DeckError("coverage.yaml: subject.title is missing (the words of the Survey slide)")
        src = f"analysis/{self.adir.name}/coverage.yaml; tools/coverage.py; the netlist export of kicad"
        parts = sum(1 for k, _ in sv.subject if k == "part")
        nets = len(sv.subject) - parts
        excl = "; ".join(f"{self.t(reason, 'coverage.excluded')} ({len(items)})" for reason, items in sv.excluded) or "Nothing."
        nfl = len(sv.flagged)
        rows = [["Subject", self.t(sub["title"], "coverage.subject.title")],
                ["Items", f"{parts} parts and {nets} nets of the netlist, in {len(sv.rows)} rows; every item is in one row or excluded."],
                ["By method", ", ".join(f"{k} {v}" for k, v in sv.counts_method().items()) + "."],
                ["By status", ", ".join(f"{k} {v}" for k, v in sv.counts_status().items()) + "."],
                ["Excluded", excl],
                ["Flagged", (f"{nfl} {'row leads' if nfl == 1 else 'rows lead'} to a deep dive (slide @@survey_flags@@)."
                             if nfl else "No row is flagged (slide @@survey_flags@@).")]]
        self.add("survey", {"layout": "summary", "title": "Survey: what was looked at", "rows": rows, "size": 12.5, "val_w": 10.0,
                            "sources": src})
        trs = []
        for r in sv.rows:
            self.where = f"coverage.rows.{r.id}"
            u = r.spec.get("unit", "")
            res = []
            if r.typ:
                res.append(f"{self._num_text(r.typ)} {u}".strip())
            if r.worst:
                corner = (r.spec.get("result") or {}).get("corner", "")
                res.append(f"{self._num_text(r.worst)} {u}".strip() + (f" ({self.t(corner)})" if corner else ""))
            for n in (r.limit, r.lo, r.hi, r.uncertainty):
                self._num_text(n)
            trs.append([r.members_text(), self.t(r.spec.get("what", "")), r.method, "; ".join(res), cov.limit_text(r),
                        cov.margin_text(r), r.status])
        self.table_slides("survey_table", "Survey: each item and its result",
                          ["Item", "What it is", "Method", "Typical; worst (corner)", "Limit or reference", "Margin", "Status"], trs,
                          [1.7, 3.0, 1.3, 2.4, 1.7, 1.1, 1.4], src, per=SURVEY_PER, max_h=5.3)
        fr, notes = [], []
        for r in sv.flagged:
            self.where = f"coverage.rows.{r.id}"
            dd, fd = r.spec.get("deep_dive"), r.spec.get("finding")
            lead = []
            if dd and any(e.get("key") == dd for e in self.evals):
                lead.append(self.method_ref(dd))
            elif dd:
                lead.append("a model outside the deck (Sources line)")
                notes.append(str(dd))
            if fd:
                lead.append("a finding of the register (Sources line)")
                notes.append(str(fd))
            fr.append([r.members_text(), self.t(r.spec.get("what", "")), "; ".join(r.flags), "; ".join(lead)])
        if not fr:
            fr = [["None", "No row is under its threshold.", "", ""]]
        self.table_slides("survey_flags", "What the survey flags", ["Item", "What it is", "Why it is flagged", "Deep dive it leads to"],
                          fr, [1.8, 3.6, 3.2, 4.0], src + ("; " + ", ".join(notes) if notes else ""), per=SURVEY_PER, max_h=5.3,
                          extra={"note": "Flagged: worst-case margin under 3 dB or 10 %, out of range, not evaluated or no runnable model, or an uncertainty larger than the margin."})

    # ----------------------------------------------------------------------------------------------- Methods
    def numbers(self) -> dict:
        """Check id -> its row number of the bottom line (for the system picture's marks)."""
        return dict(self.rows_n)

    def render_picture(self, e: dict) -> None:
        pic = e.get("picture") or {}
        if not self.render_pictures or not (pic.get("sch_crop") or pic.get("board")):
            return
        sys.path.insert(0, str(ROOT / "tools"))
        import pictures
        b = self.adir / "build"
        board = ROOT / self.r.get("kicad", "kicad")
        out = b / pic["file"]
        title = self.t(pic.get("title", ""))
        if pic.get("sch_crop"):
            pictures.sch_crop(board / "fmcw3.kicad_sch", pic["sch_crop"], out, b / "geom" / "pdf", title=title)
        else:
            pictures.board_picture(board / "fmcw3.kicad_pcb", pic["board"], out, b / "geom", title=title, zoom=pic.get("zoom"))

    def methods(self):
        r = self.r
        if not self.evals:
            raise DeckError("review.yaml: evaluations is empty (an analysis deck has a Methods section)")
        self.add("methods", {"layout": "bullet", "title": "Methods", "bullets": [
            "One group per evaluation: what was done and with which parts, the model, the results, and how to run it."]})
        for n, e in enumerate(self.evals, 1):
            self.where = f"evaluations.{e.get('key', n)}"
            for k in ("key", "name", "question", "method", "parts", "inputs", "conditions", "limits", "picture"):
                if not e.get(k):
                    raise DeckError(f"{self.where}: {k} is missing")
            if len(e["name"].split()) > 3:
                raise DeckError(f"{self.where}: the name is one to three words ('Method 3: Regulators')")
            tag = f"Method {n}: {e['name']}"
            pic = e["picture"]
            self.render_picture(e)
            rows = [["Question", self.t(e["question"])], ["Method", self.t(e["method"])], ["Parts included", self.t(e["parts"])],
                    ["Inputs", self.t(e["inputs"])], ["Conditions", self.t(e["conditions"])], ["Limits of the model", self.t(e["limits"])]]
            self.add(f"m{n}", {"layout": "summary", "title": f"{e['name']}: what was done", "tag": tag, "rows": rows, "size": 11, "val_w": 5.0, "fig_h": 4.95,
                               "figure": pic["file"], "caption": self.t(pic.get("caption", "")), "sources": e.get("sources", "")})
            dg = e.get("diagram")
            if dg:
                s = {"layout": "figure", "title": f"{e['name']}: {self.t(dg.get('title', 'the calculation'))}", "tag": tag, "figure": dg["figure"],
                     "bullets": self.L(dg.get("bullets")), "sources": dg.get("sources", "")}
                if dg.get("width"):
                    s["width"] = dg["width"]
                self.add(f"m{n}_diagram", s)
            for i, f in enumerate(e.get("figures") or [], 1):
                if f.get("table"):
                    s = {"layout": "table", "title": self.t(f["title"]), "tag": tag, "size": float(f.get("size", 12)), "max_h": float(f.get("max_h", 4.0)),
                         "table": f["table"], "widths": f["widths"], "sources": f.get("sources", "")}
                    if f.get("note"):
                        s["note"] = self.t(f["note"])
                else:
                    s = {"layout": "figure", "title": self.t(f["title"]), "tag": tag, "figure": f["figure"], "bullets": self.L(f.get("bullets")),
                         "sources": f.get("sources", "")}
                    if f.get("width"):
                        s["width"] = f["width"]
                self.add(f"m{n}_f{i}", s)
            steps = list(e.get("run") or []) + ([e["test"]] if e.get("test") else [])
            if not steps:
                raise DeckError(f"{self.where}: run (the command that reruns it alone) and test are missing")
            self.add(f"m{n}_run", {"layout": "steps", "title": f"{e['name']}: how to run it and view the results", "tag": tag,
                                   "steps": [{"n": i, "head": self.t(s["head"]), "cmd": self.raw(s["cmd"]), "why": self.t(s["why"])} for i, s in enumerate(steps, 1)],
                                   "sources": e.get("run_sources", e.get("sources", ""))})

    # ----------------------------------------------------------------------------------------------- Results
    def results(self, main, group, gstat, rest_ids, by_id):
        self.add("results", {"layout": "bullet", "title": "Results and decisions", "bullets": [
            "The bottom line by root cause, the decisions asked of you, the item slides, and the risks and actions."]})
        rows = []
        for n, c in enumerate(main, 1):
            self.where = f"checks.{c['id']}"
            b = c.get("bottom") or {}
            for k in ("title", "number", "consequence"):
                if not b.get(k):
                    raise DeckError(f"{self.where}: bottom.{k} is missing")
            deps = [by_id[i] for i in group[c["id"]][1:]]
            deps.sort(key=lambda d: SEVERITY[self.ev[d["id"]]["status"]])
            dep = self.t(b["dependents"]) if b.get("dependents") else ("Dependents: " + "; ".join(self.t(d["item"]) for d in deps) if deps else "Dependents: none")
            slides_of = [i for i in group[c["id"]] if self.ev[i]["status"] != MEETS]
            ev = ("Slide " if len(slides_of) == 1 else "Slides ") + ", ".join(f"@@{i}@@" for i in slides_of)
            rows.append({"n": n, "title": self.t(b["title"]), "why": dep, "boards": {"text": self.t(b["number"])}, "change": gstat[c["id"]],
                         "bought": {"text": self.t(b["consequence"]), "small": ev}})
        if rest_ids:
            self.where = "rest"
            rs = self.r.get("rest") or {}
            for k in ("title", "number", "consequence"):
                if not rs.get(k):
                    raise DeckError(f"rest.{k} is missing (the row of the checks that meet their limits)")
            rows.append({"n": len(main) + 1, "title": self.t(rs["title"]), "why": self.t(rs.get("dependents", "")), "boards": {"text": self.t(rs["number"])},
                         "change": MEETS, "bought": {"text": self.t(rs["consequence"]), "small": "Slide @@rest@@"}})
        counts = {s: sum(1 for x in rows if x["change"] == s) for s in (GAP, ABOVE_REF, MIN_BELOW_REF, MARGINAL, DECIDE, NOTYET, AT_REF,
                                                                       MIN_AT_REF, BELOW_REF, MIN_ABOVE_REF)}
        words = {GAP: "gap", ABOVE_REF: "above", MARGINAL: "marginal", DECIDE: "decision", NOTYET: "not checked yet",
                 AT_REF: "at", BELOW_REF: "below",      # above and below the reference floor (the title is one line; the status chips of the rows say so in full)
                 MIN_BELOW_REF: "short of min", MIN_AT_REF: "at min", MIN_ABOVE_REF: "over min"}
        if any(counts[s] for s in REF_STATUSES):
            words[NOTYET] = "pending" if counts[AT_REF] or counts[MIN_AT_REF] else "unchecked"      # the title must stay on one line
        parts = [f"{v} {words[s]}{'s' if v != 1 and s in (GAP, DECIDE) else ''}" for s, v in counts.items() if v]
        btitle = "Bottom line: " + (", ".join(parts) if parts else "everything meets its limits")
        if len(btitle) > 53 and counts[NOTYET]:          # the title must stay on one line: the shortest word for Not checked yet
            words[NOTYET] = "open"
            parts = [f"{v} {words[s]}{'s' if v != 1 and s in (GAP, DECIDE) else ''}" for s, v in counts.items() if v]
            btitle = "Bottom line: " + ", ".join(parts)
        if len(btitle) > 53 and self.r.get("bottom_title_short"):         # review.yaml opts in; six statuses do not fit one line: the shortest words and no commas (the rows' status chips say them in full)
            short = {GAP: "gap", ABOVE_REF: "over", MARGINAL: "near", NOTYET: "open", AT_REF: "at", BELOW_REF: "under"}
            words.update({s: w for s, w in short.items() if s in words})
            btitle = "Bottom line: " + " ".join(f"{v} {words[s]}{'s' if v != 1 and s in (GAP, DECIDE) else ''}" for s, v in counts.items() if v)
        common = {"layout": "outline", "heads": ["#", "Root cause and what depends on it", "Key number", "Status", "Consequence"],
                  "col_x": [0.3, 0.85, 6.1, 8.6, 10.5], "col_w": [0.45, 5.2, 2.4, 1.85, 2.7], "row_h": 0.82, "sources": self.r.get("bottom_sources", "")}
        pages = [rows[i:i + BOTTOM_PER_SLIDE] for i in range(0, len(rows), BOTTOM_PER_SLIDE)]
        for i, pg in enumerate(pages):
            s = dict(common, title=btitle if i == 0 else f"Bottom line ({i + 1} of {len(pages)})", rows=pg)
            if i:
                s["start"] = i * BOTTOM_PER_SLIDE + 1
            self.add("bottom" if i == 0 else f"bottom{i + 1}", s)
        self.decisions()
        for cid in self.order:
            for i in [cid] + [d["id"] for d in self.checks if d.get("root") == cid]:
                if self.ev[i]["status"] != MEETS:
                    c = by_id[i]
                    self.where = f"checks.{i}"
                    self.add(i, self.item_slide(c, self.ev[i]))
        if rest_ids:
            self.where = "rest"
            rr = []
            for i in rest_ids:
                c = by_id[i]
                self.where = f"checks.{i}"
                self.F.take()
                rv = c.get("rest") or {}
                res = c.get("result") or {}
                u = (c.get("limit") or {}).get("unit", "")
                result = self.t(rv["result"]) if rv.get("result") else (f"{self.F.text(res.get('worst_temp') or res.get('worst') or res['typ'])} {u} worst".strip() if res else "")
                mg = self.t(rv["margin"]) if rv.get("margin") else (f"{self.ev[i]['worst']:+.{self.ev[i]['nd']}f} {self.ev[i]['unit']}" if "worst" in self.ev[i] else "")
                rr.append([self.t(c["item"]), result, self.t(rv["limit"]) if rv.get("limit") else self.limit_text(c), mg])
            rs = self.r.get("rest") or {}
            self.table_slides("rest", "The rest meets its limits", ["Check", "Result", "Limit", "Margin"], rr, [3.2, 3.8, 3.0, 2.6], rs.get("sources", ""),
                              extra={"tag": self.tag_of(by_id[rest_ids[0]]), "note": self.t(rs.get("note", "Result: Meets. Each is a worst-case figure with its condition named."))},
                              max_h=4.6)
        self.risks()

    def decisions(self):
        rows = []
        by_id = {c["id"]: c for c in self.checks}
        for n, d in enumerate(self.dec, 1):
            self.where = f"decisions.{d['id']}"
            if d.get("check") not in by_id:
                raise DeckError(f"{self.where}: check {d.get('check')!r} is not a check (the evidence slide)")
            opts = " ".join(f"{self.t(o['text'])}: {self.t(o['cost'])}" + (f"; {self.t(o['consequence'])}" if o.get("consequence") else "") + "." for o in d["options"])
            rows.append([f"{n}. {self.t(d['question'])}", opts.replace("..", "."), self.t(d["recommendation"]), self.t(d["gate"]), f"Slide @@{d['check']}@@"])
        if rows:
            self.table_slides("decisions", "Decisions: options, cost and consequence",
                              ["Decision", "Options, with the cost and consequence of each", "Recommendation", "Needed by", "Evidence"], rows,
                              [2.4, 5.7, 2.0, 1.4, 1.1], self.r.get("decisions_sources", ""), max_h=5.3, per=int(self.r.get("decisions_per", 6)))

    def risks(self):
        rows = []
        for k in self.r.get("risks") or []:
            self.where = "risks"
            if k["check"] not in self.rows_n:
                raise DeckError(f"risks: {k['check']!r} is not a check")
            if k["owner"] not in ("You", "Analysis", "Firmware", "Layout"):
                raise DeckError(f"risks: owner {k['owner']!r} is You, Analysis, Firmware or Layout")
            rows.append([self.t(k["item"]), f"@@row.{k['check']}@@", k["owner"], self.t(k["closes"])])
        gaps = [i for i in self.rows_n if self.ev[i]["status"] in (GAP, NOTYET) and not any(k["check"] == i for k in self.r.get("risks") or [])]
        if gaps:
            raise DeckError(f"risks: every Gap or Not-checked-yet item has an action; missing: {gaps}")
        rtitle = "Risks and actions: open items and who owns them" if len(rows) <= ROWS_PER_SLIDE else "Risks and actions: open items"
        self.table_slides("risks", rtitle, ["Item", "Row", "Owner", "What closes it, and when"], rows,     # paged: '(1 of 2)' must fit one line
                          [4.2, 0.7, 1.3, 6.4], self.r.get("risks_sources", ""), max_h=5.2,
                          extra={"fill": {2: {"you": "orange", "analysis": "neutral", "layout": "lavender", "firmware": "neutral"}}})

    # ----------------------------------------------------------------------------------------------- Backup
    def back(self):
        self.add("backup", {"layout": "bullet", "title": "Backup", "bullets": [self.t(self.r.get("backup_text", "Full tables and how to reproduce."))]})
        for b in self.r.get("backup") or []:
            self.where = f"backup.{b.get('key')}"
            if b.get("figure"):
                s = {"layout": "figure", "title": self.t(b["title"]), "figure": b["figure"], "bullets": self.L(b.get("bullets")), "sources": b.get("sources", "")}
            else:
                s = {"layout": "table", "title": self.t(b["title"]), "size": float(b.get("size", 11)), "max_h": float(b.get("max_h", 4.6)), "table": b["table"],
                     "widths": b["widths"], "sources": b.get("sources", "")}
                if b.get("note"):
                    s["note"] = self.t(b["note"])
            self.add(b["key"], s)
        steps = self.r.get("reproduce") or []
        if not steps:
            raise DeckError("review.yaml: reproduce is missing (How to reproduce)")
        self.add("repro", {"layout": "steps", "title": "How to reproduce", "steps": [
            {"n": i, "head": self.t(s["head"]), "cmd": self.raw(s["cmd"]), "why": self.t(s["why"])} for i, s in enumerate(steps, 1)],
            "sources": self.r.get("reproduce_sources", "")})

    # ----------------------------------------------------------------------------------------------- numbers of slides
    def finish(self):
        table: dict[str, int] = {}
        for i, (key, _) in enumerate(self.slides, 1):
            table[key] = i
        for n, e in enumerate(self.evals, 1):
            table[f"m.{e['key']}"] = table[f"m{n}"]
        for key, d in self.dec_no.items():
            table[f"d.{key}"] = d
        for i, n in self.rows_n.items():
            table[f"row.{i}"] = n

        def sub(x):
            if isinstance(x, str):
                def rep(m):
                    if m.group(1) not in table:
                        raise DeckError(f"slide reference @@{m.group(1)}@@ names no slide, method, decision or row")
                    return str(table[m.group(1)])
                return SLIDE_REF.sub(rep, x)
            if isinstance(x, list):
                return [sub(v) for v in x]
            if isinstance(x, dict):
                return {k: sub(v) for k, v in x.items()}
            return x
        slides = [sub(s) for _, s in self.slides]
        self.pos = table
        return slides, table

    def sources_rows(self) -> list[dict]:
        out = []
        for i, (key, s) in enumerate(self.slides, 1):
            for name in sorted(self.used.get(key, ())):
                r = self.F.src.get(name, {})
                out.append(dict(slide=i, title=str(s.get("title", ""))[:60], fact=name, value=self.F._t.get(name, ""), file=r.get("file", ""),
                                key=r.get("key", ""), model=r.get("model", ""), line=r.get("line", ""), inputs=r.get("inputs", "")))
        return out


SOURCES_COLS = ["slide", "title", "fact", "value", "file", "key", "model", "line", "inputs"]


def build_deck(review: dict, facts: Facts, adir: Path, hooks: dict | None = None, pictures: bool = False, survey=None):
    """(deck dict, Builder): the deck.yaml content and the builder holding the positions and the sources. `survey` is a
    tools/coverage.py Survey: with it the deck carries the Survey section after the purpose."""
    b = Builder(review, facts, adir, hooks, pictures, survey)
    slides, _ = b.build()
    deck = {"template": review.get("template", TEMPLATE), "targets": False, "standard": "design-review", "slides": slides}
    return deck, b


def load_survey(adir: Path, facts: Facts, write: bool = False):
    """The Survey of a folder's coverage.yaml for the deck, or None when there is none or it is a draft (`survey: draft`:
    nothing is read, the deck is as before). With `write`, build/coverage*.csv are written for the writeup."""
    sys.path.insert(0, str(ROOT / "tools"))
    import coverage
    mode = coverage.mode_of(adir)
    if mode is None or mode == "draft":
        return None
    try:
        sv = coverage.evaluate(adir, facts=dict(facts._t))
    except coverage.CoverageError as e:
        raise DeckError(f"coverage.yaml: {e}")
    if write:
        coverage.write_build(adir, sv)
    return sv


def write_deck(adir: Path, hooks: dict | None = None, pictures: bool = True, write: bool = True) -> tuple[dict, Builder]:
    adir = Path(adir)
    review = yaml.safe_load((adir / "review.yaml").read_text())
    facts = Facts.from_dir(adir)
    survey = load_survey(adir, facts, write)
    deck, b = build_deck(review, facts, adir, hooks, pictures, survey)
    if write:
        header = "# Written by tools/deckkit.py from review.yaml; edit that file, not this one.\n"
        (adir / "deck.yaml").write_text(header + yaml.safe_dump(deck, sort_keys=False, width=200))
        p = adir / "build" / "sources.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=SOURCES_COLS, lineterminator="\n")
            w.writeheader()
            w.writerows(b.sources_rows())
    return deck, b


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("analysis_dir")
    ap.add_argument("--check", action="store_true", help="build in memory, print the outline, write nothing")
    ap.add_argument("--no-pictures", action="store_true", help="do not draw the schematic crops and board pictures of the evaluations")
    a = ap.parse_args(argv)
    try:
        deck, b = write_deck(Path(a.analysis_dir).resolve(), pictures=not a.no_pictures, write=not a.check)
    except DeckError as e:
        print(f"deckkit: {e}", file=sys.stderr)
        return 1
    for i, s in enumerate(deck["slides"], 1):
        print(f"{i:3d}  {s['layout']:8s} {s.get('tag', ''):28s} {s.get('title', '')}")
    print(f"{len(deck['slides'])} slides" + ("" if a.check else f"; deck.yaml and build/sources.csv written in {a.analysis_dir}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
