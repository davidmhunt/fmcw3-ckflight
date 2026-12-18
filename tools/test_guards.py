"""brd-14 step 5: guards on the tests of one analysis domain, as pure functions `(domain, root) -> [error]`.

Not a pytest file despite the name (pytest collects only `tests/` and `analysis/`); `tests/test_architecture.py`
calls these for every checked populated domain, `tests/test_test_guards.py` proves each on fixture trees.

  models_unimported(d, root)   rule a: every `analysis/<d>/models/*.py` is imported by a test of the domain.
  missing_handchecks(d, root)  rule b: every evaluation id of the domain has a counting `@pytest.mark.handcheck("<ID>")` test: a
                               function `test_*` in a `test_*.py` file, with a plain `assert` in its body, and no skip, skipif or xfail.
  handcheck_uses_models(d, root) rule c: a hand check does not use anything from the domain's models.
  layout_or_wording(d, root)   rule d: domain tests do not assert on card layout or finding wording.
  problems(d, root)            all four.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import evaluations as EV  # noqa: E402

WORDING_KEYS = frozenset({"what", "evidence", "options", "decision"})
NUMBER_PARSERS = frozenset({"float", "int", "findall", "finditer"})
NUMBER_FORMATTERS = frozenset({"str", "format", "round"})    # a number turned into text, then searched for in a finding


def _test_files(domain: str, root: Path) -> list[Path]:
    return sorted((Path(root) / "analysis" / domain / "tests").glob("*.py"))


def _parse(p: Path) -> ast.Module | None:
    try:
        return ast.parse(p.read_text(), filename=str(p))
    except SyntaxError:
        return None


def _rel(p: Path, root: Path) -> str:
    return str(p.relative_to(root)) if p.is_relative_to(root) else str(p)


def _models_module(domain: str, module: str | None, level: int) -> tuple[bool, str]:
    """For an ImportFrom: (is it the domain's models package or a module in it, dotted path below `models`)."""
    mod = module or ""
    if level == 0:
        pre = f"analysis.{domain}.models"
        if mod == pre:
            return True, ""
        if mod.startswith(pre + "."):
            return True, mod[len(pre) + 1:]
        return False, ""
    # relative: `from ..models import x`, `from ...models.x import y`, `from .models import x`
    if mod == "models":
        return True, ""
    if mod.startswith("models."):
        return True, mod[len("models."):]
    return False, ""


# ---- rule a -------------------------------------------------------------------------------------------------------

def imported_models(domain: str, root: Path) -> set[str]:
    """Names of `models/<m>.py` imported by the domain's tests (absolute and relative forms)."""
    pre = f"analysis.{domain}.models"
    found: set[str] = set()
    for p in _test_files(domain, root):
        tree = _parse(p)
        if tree is None:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.name.startswith(pre + "."):
                        found.add(a.name[len(pre) + 1:].split(".")[0])
            elif isinstance(n, ast.ImportFrom):
                ok, sub = _models_module(domain, n.module, n.level)
                if ok and sub:
                    found.add(sub.split(".")[0])
                elif ok:
                    found.update(a.name for a in n.names)
                elif n.level == 0 and n.module == f"analysis.{domain}" and any(a.name == "models" for a in n.names):
                    pass  # `from analysis.<d> import models` imports the package only
                elif n.level >= 1 and n.module is None:
                    pass
    return found


def models_unimported(domain: str, root: Path = ROOT) -> list[str]:
    mdir = Path(root) / "analysis" / domain / "models"
    if not mdir.is_dir():
        return []
    have = imported_models(domain, root)
    return [f"analysis/{domain}/models/{p.name}: not imported by any test under analysis/{domain}/tests/"
            for p in sorted(mdir.glob("*.py")) if p.name != "__init__.py" and p.stem not in have]


# ---- rule b / c ---------------------------------------------------------------------------------------------------

def _handcheck_ids(fn: ast.AST) -> list[str]:
    ids: list[str] = []
    for d in getattr(fn, "decorator_list", []):
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "handcheck":
            ids += [str(a.value) for a in d.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
    return ids


def _functions(tree: ast.Module):
    return [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _mark_name(d: ast.AST) -> str:
    """`skip` for `pytest.mark.skip`, `pytest.mark.skip(...)`, `mark.skip`; "" when it is not a mark expression."""
    if isinstance(d, ast.Call):
        d = d.func
    if isinstance(d, ast.Attribute):
        return d.attr
    return ""


SKIP_MARKS = frozenset({"skip", "skipif", "xfail"})


def _module_skip_marks(tree: ast.Module) -> list[str]:
    out: list[str] = []
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in n.targets):
            elts = n.value.elts if isinstance(n.value, (ast.List, ast.Tuple)) else [n.value]
            out += [_mark_name(e) for e in elts if _mark_name(e) in SKIP_MARKS]
    return out


def handcheck_rejections(fn: ast.AST, tree: ast.Module, path: Path) -> list[str]:
    """Why a function carrying a handcheck marker does not count (empty when it counts)."""
    why: list[str] = []
    if not path.name.startswith("test_"):
        why.append(f"file `{path.name}` is not named test_*.py")
    if not getattr(fn, "name", "").startswith("test_"):
        why.append(f"function `{getattr(fn, 'name', '?')}` is not named test_*")
    if not any(isinstance(n, ast.Assert) for n in ast.walk(fn)):
        why.append("its body has no `assert` statement")
    for d in getattr(fn, "decorator_list", []):
        if _mark_name(d) in SKIP_MARKS:
            why.append(f"it carries the `{_mark_name(d)}` mark")
    for m in _module_skip_marks(tree):
        why.append(f"the module `pytestmark` carries `{m}`")
    return why


def handchecks(domain: str, root: Path = ROOT, rejected: list[str] | None = None) -> dict[str, list[tuple[Path, ast.AST, ast.Module]]]:
    """Evaluation id -> the hand-check test functions that count for it. A marked function that does not count (see
    `handcheck_rejections`) is appended to `rejected` as a message when a list is given."""
    out: dict[str, list] = {}
    for p in _test_files(domain, root):
        tree = _parse(p)
        if tree is None:
            continue
        for fn in _functions(tree):
            ids = _handcheck_ids(fn)
            if not ids:
                continue
            why = handcheck_rejections(fn, tree, p)
            if why:
                if rejected is not None:
                    rejected.append(f"{_rel(p, Path(root))}::{fn.name}: handcheck {', '.join(ids)} does not count: " + "; ".join(why))
                continue
            for i in ids:
                out.setdefault(i, []).append((p, fn, tree))
    return out


def domain_eval_ids(domain: str, root: Path = ROOT) -> list[str]:
    reg = EV.load_register(Path(root))
    return [str(e["id"]) for e in EV.of_domain(reg, domain)]


def missing_handchecks(domain: str, root: Path = ROOT) -> list[str]:
    rej: list[str] = []
    have = handchecks(domain, root, rej)
    errs = [f"{i}: no test under analysis/{domain}/tests/ is decorated @pytest.mark.handcheck(\"{i}\") "
            f"and counts (a `test_*` function in a `test_*.py` file, with an `assert`, not skipped or xfailed)"
            for i in domain_eval_ids(domain, root) if i not in have]
    return errs + rej


def _model_names(domain: str, tree: ast.Module) -> tuple[set[str], list[str]]:
    """Names this module binds from the domain's models, and dotted prefixes (`analysis.d.models...`) to catch."""
    names: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            ok, _ = _models_module(domain, n.module, n.level)
            if ok:
                names.update(a.asname or a.name for a in n.names)
            elif n.level >= 1 and n.module is None:
                names.update(a.asname or a.name for a in n.names if a.name == "models")
            elif n.level == 0 and n.module == f"analysis.{domain}":
                names.update(a.asname or a.name for a in n.names if a.name == "models")
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.name.startswith(f"analysis.{domain}.models") and a.asname:
                    names.add(a.asname)
    return names, [f"analysis.{domain}.models"]


def _dotted(n: ast.AST) -> str:
    parts = []
    while isinstance(n, ast.Attribute):
        parts.append(n.attr)
        n = n.value
    if isinstance(n, ast.Name):
        parts.append(n.id)
    return ".".join(reversed(parts))


def _local_names(fn: ast.AST) -> set[str]:
    """Names bound inside a function: parameters, assignment / for / with-as / comprehension / walrus / except targets."""
    out: set[str] = set()
    args = getattr(fn, "args", None)
    if args is not None:
        out.update(a.arg for a in args.posonlyargs + args.args + args.kwonlyargs)
        out.update(a.arg for a in (args.vararg, args.kwarg) if a is not None)
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            out.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
    return out


def _uses(fn: ast.AST, names: set[str], prefixes: list[str], domain: str) -> list[str]:
    hits: list[str] = []
    names = names - _local_names(fn)    # a name the function binds itself shadows the imported model name
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and n.id in names:
            hits.append(n.id)
        elif isinstance(n, ast.Attribute):
            d = _dotted(n)
            if any(d == p or d.startswith(p + ".") for p in prefixes):
                hits.append(d)
        elif isinstance(n, ast.ImportFrom) and _models_module(domain, n.module, n.level)[0]:
            hits.append("import from " + ("." * n.level) + (n.module or ""))
        elif isinstance(n, ast.Import) and any(a.name.startswith(prefixes[0]) for a in n.names):
            hits.append("import " + n.names[0].name)
    return sorted(set(hits))


def handcheck_uses_models(domain: str, root: Path = ROOT) -> list[str]:
    """Rule c. A function carrying `@pytest.mark.handcheck(...)` may not reference a name the test module imports from
    `analysis.<domain>.models...` (module aliases included), an `analysis.<domain>.models...` attribute chain, or import from
    the models inside its body. One level of helpers is followed: a function defined in the same test file that the hand
    check calls by name is read the same way.

    Limits: it reads names only. A model reached through another module (a shared test helper, a conftest fixture, a
    `tools/` or `_shared` function that wraps the model, `getattr`/`importlib`, a fixture argument) is not seen, and
    helpers of helpers (two levels) are not followed. It proves a hand check does not import the model, not that its
    expected values are independent of it."""
    errs: list[str] = []
    for ids, entries in handchecks(domain, root).items():
        for p, fn, tree in entries:
            names, prefixes = _model_names(domain, tree)
            top = {f.name: f for f in tree.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
            where = f"{_rel(p, Path(root))}::{fn.name} (handcheck {ids})"
            for h in _uses(fn, names, prefixes, domain):
                errs.append(f"{where}: uses the domain model `{h}`")
            for c in ast.walk(fn):
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in top and top[c.func.id] is not fn:
                    for h in _uses(top[c.func.id], names, prefixes, domain):
                        errs.append(f"{where}: helper `{c.func.id}` uses the domain model `{h}`")
    return sorted(set(errs))


# ---- rule d -------------------------------------------------------------------------------------------------------

def _has_wording_seed(e: ast.AST, tainted: set[str]) -> bool:
    for n in ast.walk(e):
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and n.slice.value in WORDING_KEYS:
            return True
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args
                and isinstance(n.args[0], ast.Constant) and n.args[0].value in WORDING_KEYS):
            return True
        if isinstance(n, ast.Name) and n.id in tainted:
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in tainted:
            return True
    return False


def _parses_numbers(e: ast.AST) -> bool:
    """A number tie: the text is parsed for numbers, or a number rendered to text is searched in it."""
    for n in ast.walk(e):
        if isinstance(n, ast.Call):
            f = n.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if name in NUMBER_PARSERS or name in NUMBER_FORMATTERS:
                return True
        elif isinstance(n, ast.FormattedValue) and n.format_spec is not None:
            return True
    return False


def layout_or_wording(domain: str, root: Path = ROOT) -> list[str]:
    """Rule d, a deterministic approximation:
      * a test file that imports `tools.cardkit` / `cardkit` fails;
      * a test file with the string `cards.yaml` in it fails (it opens the domain's card layout);
      * in a test file that names `findings.yaml`, an `assert` fails when it uses a text taken from the `what`, `evidence`,
        `options` or `decision` key of a finding (one name or helper function deep: a name assigned from it, or a helper
        that returns it), unless the same assert is a number tie. PASSES: the assert parses numbers out of the text
        (`float(...)`, `int(...)`, `re.findall(...)`, `re.finditer(...)`), or searches a number rendered as text in it
        (`str(x) in text`, `f"{x:.1f}" in text`, `format(x, ".1f") in text`, `round(x, 1)`). FAILS: equality, `in`,
        `startswith` and similar tests of literal words against those four keys. `.values()` of a finding is no longer a
        trigger (only the four keys are).
    Exact for the first two. The third is a heuristic: it can miss wording reached through a name assigned inside a
    comprehension or in another module, and it can pass a text assertion that also happens to call `int(...)` or `str(...)`
    on something that is not a number."""
    errs: list[str] = []
    for p in _test_files(domain, root):
        tree = _parse(p)
        if tree is None:
            continue
        rel = _rel(p, Path(root))
        for n in ast.walk(tree):
            if isinstance(n, ast.Import) and any("cardkit" in a.name.split(".") for a in n.names):
                errs.append(f"{rel}:{n.lineno}: imports cardkit (card layout belongs to tools/cardkit/ tests)")
            elif isinstance(n, ast.ImportFrom) and ("cardkit" in (n.module or "").split(".") or any(a.name == "cardkit" for a in n.names)):
                errs.append(f"{rel}:{n.lineno}: imports cardkit (card layout belongs to tools/cardkit/ tests)")
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and "cards.yaml" in n.value:
                errs.append(f"{rel}:{n.lineno}: reads cards.yaml (card layout belongs to tools/cardkit/ tests)")
        if not any(isinstance(n, ast.Constant) and isinstance(n.value, str) and "findings.yaml" in n.value for n in ast.walk(tree)):
            continue
        tainted: set[str] = set()
        for _ in range(4):    # fixpoint over assignments and helper functions
            before = len(tainted)
            for n in ast.walk(tree):
                if isinstance(n, ast.Assign) and _has_wording_seed(n.value, tainted) and not _parses_numbers(n.value):
                    tainted.update(t.id for t in n.targets if isinstance(t, ast.Name))
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if any(isinstance(r, ast.Return) and r.value is not None and _has_wording_seed(r.value, tainted) for r in ast.walk(n)):
                        tainted.add(n.name)
            if len(tainted) == before:
                break
        for n in ast.walk(tree):
            if isinstance(n, ast.Assert) and _has_wording_seed(n.test, tainted) and not _parses_numbers(n.test):
                errs.append(f"{rel}:{n.lineno}: asserts on the wording of a finding (what/evidence/options/decision text)")
    return errs


def problems(domain: str, root: Path = ROOT) -> list[str]:
    root = Path(root)
    return (models_unimported(domain, root) + missing_handchecks(domain, root)
            + handcheck_uses_models(domain, root) + layout_or_wording(domain, root))
