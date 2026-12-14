"""The exact index of the 31 deck, `build/sources.csv` in tools/deckkit.py's format (ana-01 audit review).

tools/where.py answers a number or a slide exactly when `build/sources.csv` has deckkit's columns (`deckkit.SOURCES_COLS`:
slide, title, fact, value, file, key, model, line, inputs). The kit analyses get it from deckkit; this deck is written by
figures.py (and methods.py) from f-strings over the dict `F`, so the index is built here from two exact pieces:

  * where each fact comes from: `fact_sources()` reads figures.py's own source (ast, nothing is run) and, for every
    `"name": expr` of the `F` literal, `F.update({...})` and `F["name"] = expr`, resolves the data reads of `expr`
    (`th["board_rise"]["typ"]["avg_c"]` -> `sim/thermal.json`, `board_rise.typ.avg_c`) through the module-level names
    bound to a `J("file.json")` (and their aliases, helper functions and comprehension variables); a non-constant index is
    `*`. A fact with no data read is `derived` at its line of figures.py;
  * which facts each slide prints: `Tracked` records the names read from `F` while a slide is built (figures.deck takes
    them at each slide), and a fact is listed on a slide only when its value as printed is a number on that slide. The
    Survey section's numbers are the `tools/coverage.py` references they were resolved from (`sim/survey.json#rows.X.typ`),
    listed under the fact of the same single data key when there is one.

`./run python3 tools/where.py analysis/31_power 45.5` then prints `exact` hits. Tested by tests/test_where.py.
(Named deck_index.py, not trace.py: this folder is first on figures.py's path and would shadow the standard library's trace.)
"""
from __future__ import annotations

import ast
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "tools"))
import where  # noqa: E402

LIMITS_FILE = "analysis/targets/limits.yaml"
SOURCES_COLS = ["slide", "title", "fact", "value", "file", "key", "model", "line", "inputs"]   # = deckkit.SOURCES_COLS


class Tracked(dict):
    """A dict of facts that records the names read through `[]` and `get` since the last `take()`."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.used: set[str] = set()

    def __getitem__(self, k):
        self.used.add(k)
        return super().__getitem__(k)

    def get(self, k, default=None):
        if k in self:
            self.used.add(k)
        return super().get(k, default)

    def take(self) -> set[str]:
        u, self.used = self.used, set()
        return u


# ------------------------------------------------------------------------------------------------ where each fact comes from
def _const(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, (str, int)) else None


class _Resolver:
    """Data reads of expressions of figures.py: a binding is a list of (file, key prefix)."""

    def __init__(self):
        self.env: dict[str, list] = {}       # name -> [(file, key)]
        self.funcs: dict[str, ast.AST] = {}  # single-return helper -> its return expression
        self.facts: dict[str, dict] = {}     # fact -> {"reads": [(file, key)], "line": n}

    def chain(self, node, env):
        """(root name, [key parts]) of a subscript chain `x["a"][i]["b"]`, or None."""
        keys = []
        while isinstance(node, ast.Subscript):
            c = _const(node.slice)
            keys.append(str(c) if c is not None else "*")
            node = node.value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("values", "items"):
            node = node.func.value
            keys.append("*")
        if isinstance(node, ast.Name):
            return node.id, list(reversed(keys))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "J" and node.args \
                and _const(node.args[0]):
            return ("J", f"sim/{_const(node.args[0])}"), list(reversed(keys))     # J("x.json")["key"]
        return None

    def reads(self, node, env=None) -> list:
        env = dict(self.env) if env is None else env
        out: list = []

        def add(xs):
            for x in xs:
                if x not in out:
                    out.append(x)

        def visit(n, env):
            if isinstance(n, ast.Subscript):
                ch = self.chain(n, env)
                if ch:
                    root, keys = ch
                    if isinstance(root, tuple):
                        add([(root[1], ".".join(keys))])
                        return
                    if root == "F" and keys and keys[0] in self.facts:
                        add(self.facts[keys[0]]["reads"])
                        return
                    if root in env:
                        add([(f, ".".join(x for x in [k] + keys if x)) for f, k in env[root]])
                        visit_children(n.slice if not isinstance(n.slice, ast.Constant) else None, env)
                        return
            if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)):
                env2 = dict(env)
                for g in n.generators:
                    ch = self.chain(g.iter, env2) if isinstance(g.iter, (ast.Subscript, ast.Call, ast.Name)) else None
                    bound = []
                    if ch and isinstance(ch[0], tuple):
                        bound = [(ch[0][1], ".".join(ch[1]))]
                    elif ch and ch[0] in env2:
                        bound = [(f, ".".join(x for x in [k] + ch[1] if x)) for f, k in env2[ch[0]]]
                        if isinstance(g.iter, ast.Name):
                            bound = [(f, (k + ".*") if k else "*") for f, k in bound]
                    for t in ast.walk(g.target):
                        if isinstance(t, ast.Name):
                            env2[t.id] = bound
                    for c in g.ifs:
                        visit(c, env2)
                for part in ([n.key, n.value] if isinstance(n, ast.DictComp) else [n.elt]):
                    visit(part, env2)
                return
            if isinstance(n, ast.Call):
                fn = n.func
                if isinstance(fn, ast.Name) and fn.id == "J" and n.args and _const(n.args[0]):
                    add([(f"sim/{_const(n.args[0])}", "")])
                    return
                if isinstance(fn, ast.Attribute) and fn.attr == "value" and isinstance(fn.value, ast.Name) and fn.value.id == "lm":
                    if len(n.args) > 1 and _const(n.args[1]):
                        add([(LIMITS_FILE, str(_const(n.args[1])))])
                        return
                if isinstance(fn, ast.Name) and fn.id in self.funcs:
                    add(self.reads(self.funcs[fn.id], env))
            if isinstance(n, ast.Name) and n.id in env and isinstance(n.ctx, ast.Load):
                add(env[n.id])
                return
            visit_children(n, env)

        def visit_children(n, env):
            if n is None:
                return
            for c in ast.iter_child_nodes(n):
                visit(c, env)

        visit(node, env)
        return out

    def bind(self, target, value):
        if isinstance(target, ast.Name):
            self.env[target.id] = self.reads(value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            # `a, b = (J(n) for n in ("a.json", "b.json"))` and `a, b = x["1"], x["2"]`
            elts = target.elts
            if isinstance(value, ast.GeneratorExp) and isinstance(value.generators[0].iter, ast.Tuple):
                names = [_const(e) for e in value.generators[0].iter.elts]
                for t, nm in zip(elts, names):
                    if isinstance(t, ast.Name) and nm:
                        self.env[t.id] = [(f"sim/{nm}", "")]
                return
            if isinstance(value, ast.Tuple) and len(value.elts) == len(elts):
                for t, v in zip(elts, value.elts):
                    self.bind(t, v)
                return
            r = self.reads(value)
            for t in elts:
                if isinstance(t, ast.Name):
                    self.env[t.id] = r

    def fact(self, name, value, line):
        self.facts[name] = {"reads": self.reads(value), "line": line}

    def dict_facts(self, d: ast.Dict):
        for k, v in zip(d.keys, d.values):
            if k is None:            # **{...}: a comprehension of names; each name gets the reads of the value
                if isinstance(v, ast.DictComp) and isinstance(v.key, ast.JoinedStr):
                    r = self.reads(v)
                    for g in v.generators:
                        if isinstance(g.iter, ast.Tuple):
                            for e in g.iter.elts:
                                c = _const(e)
                                if c is not None:
                                    nm = "".join(str(p.value) if isinstance(p, ast.Constant) else str(c) for p in v.key.values)
                                    self.facts[nm] = {"reads": r, "line": v.lineno}
                continue
            c = _const(k)
            if c is not None:
                self.fact(str(c), v, k.lineno)

    def statement(self, st):
        """A statement of the module or of a function: F definitions, and bindings when at module level."""
        if isinstance(st, ast.Assign):
            t = st.targets[0]
            if isinstance(t, ast.Name) and t.id == "F" and isinstance(st.value, ast.Dict):
                self.dict_facts(st.value)
                return True
            if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "F" and _const(t.slice) is not None:
                self.fact(str(_const(t.slice)), st.value, st.lineno)
                return True
        if isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
            fn = st.value.func
            if isinstance(fn, ast.Attribute) and fn.attr == "update" and isinstance(fn.value, ast.Name) and fn.value.id == "F" \
                    and st.value.args and isinstance(st.value.args[0], ast.Dict):
                self.dict_facts(st.value.args[0])
                return True
        return False


def fact_sources(src: Path = HERE / "figures.py") -> dict:
    """{fact: {"reads": [(file, key)], "line": n}} for every fact figures.py defines (static: the file is parsed, not run)."""
    tree = ast.parse(Path(src).read_text())
    r = _Resolver()
    for st in tree.body:
        if isinstance(st, ast.FunctionDef):
            rets = [n for n in ast.walk(st) if isinstance(n, ast.Return) and n.value is not None]
            if len(rets) == 1:
                r.funcs[st.name] = rets[0].value
            for sub in ast.walk(st):
                if isinstance(sub, (ast.Assign, ast.Expr)):
                    r.statement(sub)
            continue
        if r.statement(st):
            continue
        if isinstance(st, ast.Assign):
            for t in st.targets:
                r.bind(t, st.value)
    return r.facts


def source_row(adir: Path, idx: where.Index, name: str, src: dict) -> dict:
    """file, key, model, line, inputs of a fact."""
    reads = [x for x in src.get("reads", []) if x[1] or x[0] == LIMITS_FILE]
    files = list(dict.fromkeys(f for f, _ in reads))
    if not reads:
        return dict(file="figures.py", key=f"derived (figures.py:{src.get('line', '')})", model="figures.py",
                    line=f"figures.py:{src.get('line', '')}", inputs="")
    if len(files) == 1:
        key = "; ".join(k for _, k in reads)
        file = files[0]
    else:
        key = "; ".join(f"{f}#{k}" for f, k in reads)
        file = "; ".join(files)
    first_f, first_k = reads[0]
    model = idx.model(first_f) if not first_f.startswith("analysis/") else None
    line = idx.model_line(first_f, first_k.replace(".*", "")) if model else ""
    return dict(file=file, key=key, model=model or "", line=line if model else "", inputs=idx.inputs(first_f) if model else "")


def printed_numbers(adir: Path, slide: dict) -> set[str]:
    return {n for t in where.slide_texts(adir, slide) for n, _ in where.numbers_in(t)}


def _printed(value: str, numbers: set[str]) -> bool:
    v = str(value).strip()
    if not re.fullmatch(r"[-+]?\d[\d,]*(?:\.\d+)?", v):
        return False
    return any(where.same_value(n, v) for n in numbers)


def write_index(adir: Path, slides: list[dict], pools: list[set], survey_nums: list[list], facts: dict,
                out: Path | None = None) -> Path:
    """build/sources.csv in deckkit's format. `slides` the final slides (numbers substituted), `pools[i]` the fact names read
    while slide i was built, `survey_nums[i]` the coverage.Num of the Survey slide i (empty elsewhere)."""
    adir = Path(adir)
    idx = where.Index(adir)
    srcs = fact_sources(adir / "figures.py")
    rows_of = {name: source_row(adir, idx, name, s) for name, s in srcs.items()}
    by_key = {}
    for name, s in srcs.items():
        reads = s.get("reads", [])
        if len(reads) == 1:
            by_key.setdefault(reads[0], []).append(name)
    out = out or adir / "build" / "sources.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, (s, pool, nums) in enumerate(zip(slides, pools, survey_nums), 1):
        numbers = printed_numbers(adir, s)
        title = str(s.get("title", ""))[:60]
        seen = set()
        for name in sorted(pool):
            v = dict.__getitem__(facts, name) if name in facts else None
            if v is None or not _printed(v, numbers) or name in seen:
                continue
            seen.add(name)
            r = rows_of.get(name) or dict(file="figures.py", key="derived (outside figures.py)", model="figures.py", line="", inputs="")
            rows.append(dict(slide=i, title=title, fact=name, value=str(v), **r))
        for n in nums:
            if not _printed(n.text, numbers) or not n.source:
                continue
            if "#" in n.source:
                file, key = n.source.split("#", 1)
                same = [f for f in by_key.get((file, key), []) if f in facts and str(dict.__getitem__(facts, f)) == n.text]
                name = same[0] if same else key
                if name in seen:
                    continue
                seen.add(name)
                model = idx.model(file)
                rows.append(dict(slide=i, title=title, fact=name, value=n.text, file=file, key=key, model=model or "",
                                 line=idx.model_line(file, key) if model else "", inputs=idx.inputs(file) if model else ""))
            elif n.fact and n.fact in rows_of and n.fact not in seen:
                seen.add(n.fact)
                rows.append(dict(slide=i, title=title, fact=n.fact, value=n.text, **rows_of[n.fact]))
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=SOURCES_COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return out
