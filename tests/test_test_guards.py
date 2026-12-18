"""tools/test_guards.py (brd-14 step 5) on fixture trees: each rule fails the bad case and passes the good one."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import test_guards as TG  # noqa: E402

D = "demo"


def tree(tmp_path: Path, models=("a", "b"), ids=("DEM-01", "DEM-02"), tests: dict[str, str] | None = None) -> Path:
    (tmp_path / "spec").mkdir()
    reg = {"domains": {D: {"directive": "d-1"}},
           "evaluations": [{"id": i, "domain": D, "directive": "d-1"} for i in ids]}
    (tmp_path / "spec" / "evaluations.yaml").write_text(yaml.safe_dump(reg))
    m = tmp_path / "analysis" / D / "models"
    m.mkdir(parents=True)
    (m / "__init__.py").write_text("")
    for x in models:
        (m / f"{x}.py").write_text("def f():\n    return 1\n")
    t = tmp_path / "analysis" / D / "tests"
    t.mkdir()
    for name, src in (tests or {}).items():
        (t / name).write_text(src)
    return tmp_path


# ---- rule a -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("src", [
    "import analysis.demo.models.a\nimport analysis.demo.models.b as B\n",
    "from analysis.demo.models import a, b\n",
    "from analysis.demo.models.a import f\nfrom analysis.demo.models.b import f as g\n",
    "from ..models import a\nfrom ..models.b import f\n",
    "def test_x():\n    from analysis.demo.models import a as A, b\n",
])
def test_rule_a_import_forms_count(tmp_path, src):
    root = tree(tmp_path, tests={"test_x.py": src})
    assert TG.models_unimported(D, root) == []


def test_rule_a_unimported_model_fails(tmp_path):
    root = tree(tmp_path, tests={"test_x.py": "from analysis.demo.models import a\n"})
    errs = TG.models_unimported(D, root)
    assert len(errs) == 1 and "models/b.py" in errs[0]


def test_rule_a_package_import_alone_does_not_count(tmp_path):
    root = tree(tmp_path, models=("a",), tests={"test_x.py": "from analysis.demo import models\nimport analysis.demo.models\n"})
    assert len(TG.models_unimported(D, root)) == 1


# ---- rule b -----------------------------------------------------------------------------------------------------

def test_rule_b_every_id_needs_a_handcheck(tmp_path):
    src = ('import pytest\n\n@pytest.mark.handcheck("DEM-01")\ndef test_one():\n    assert 1\n')
    errs = TG.missing_handchecks(D, tree(tmp_path, tests={"test_x.py": src}))
    assert len(errs) == 1 and errs[0].startswith("DEM-02")


def test_rule_b_one_marker_may_name_several_ids(tmp_path):
    src = 'import pytest\n\n@pytest.mark.handcheck("DEM-01", "DEM-02")\ndef test_both():\n    assert 1\n'
    assert TG.missing_handchecks(D, tree(tmp_path, tests={"test_x.py": src})) == []


def test_rule_b_a_plain_test_is_not_a_handcheck(tmp_path):
    src = 'import pytest\n\n@pytest.mark.sim\ndef test_both():\n    assert 1\n'
    assert len(TG.missing_handchecks(D, tree(tmp_path, tests={"test_x.py": src}))) == 2


@pytest.mark.parametrize("head,reason", [
    ('@pytest.mark.skip\n', "skip"),
    ('@pytest.mark.skip(reason="x")\n', "skip"),
    ('@pytest.mark.skipif(True, reason="x")\n', "skipif"),
    ('@pytest.mark.xfail\n', "xfail"),
])
def test_rule_b_skipped_handcheck_does_not_count(tmp_path, head, reason):
    src = f'import pytest\n\n{head}@pytest.mark.handcheck("DEM-01", "DEM-02")\ndef test_h():\n    assert 1\n'
    errs = TG.missing_handchecks(D, tree(tmp_path, tests={"test_x.py": src}))
    assert len(errs) == 3 and any(f"carries the `{reason}` mark" in e for e in errs)


def test_rule_b_module_pytestmark_skip_does_not_count(tmp_path):
    src = 'import pytest\npytestmark = [pytest.mark.skipif(True, reason="x")]\n\n@pytest.mark.handcheck("DEM-01", "DEM-02")\ndef test_h():\n    assert 1\n'
    errs = TG.missing_handchecks(D, tree(tmp_path, tests={"test_x.py": src}))
    assert any("pytestmark" in e and "skipif" in e for e in errs)


def test_rule_b_no_assert_does_not_count(tmp_path):
    src = 'import pytest\n\n@pytest.mark.handcheck("DEM-01", "DEM-02")\ndef test_h():\n    x = 1\n'
    errs = TG.missing_handchecks(D, tree(tmp_path, tests={"test_x.py": src}))
    assert any("no `assert`" in e for e in errs) and len(errs) == 3


def test_rule_b_helper_not_named_test_or_file_not_test_does_not_count(tmp_path):
    src = 'import pytest\n\n@pytest.mark.handcheck("DEM-01", "DEM-02")\ndef check_h():\n    assert 1\n'
    errs = TG.missing_handchecks(D, tree(tmp_path, tests={"test_x.py": src}))
    assert any("not named test_*" in e for e in errs)
    other = tmp_path / "other"
    other.mkdir()
    errs = TG.missing_handchecks(D, tree(other, tests={"helpers.py": src.replace("check_h", "test_h")}))
    assert any("not named test_*.py" in e for e in errs)


# ---- rule c -----------------------------------------------------------------------------------------------------

HEAD = "import pytest\nfrom analysis.demo.models import a as A\nfrom analysis.demo.models.b import f\n\n"


def test_rule_c_clean_handcheck_passes(tmp_path):
    src = HEAD + '@pytest.mark.handcheck("DEM-01")\ndef test_h():\n    assert 2 * 3 == 6\n'
    assert TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src})) == []


@pytest.mark.parametrize("body", ["assert A.f() == 1", "assert f() == 1", "assert analysis.demo.models.a.f() == 1"])
def test_rule_c_model_use_fails(tmp_path, body):
    src = HEAD + f'@pytest.mark.handcheck("DEM-01")\ndef test_h():\n    {body}\n'
    errs = TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src}))
    assert errs and "test_h" in errs[0]


@pytest.mark.parametrize("body", [
    "f = 3\n    assert f == 3",
    "for A in range(2):\n        assert A >= 0",
    "with open('x') as f:\n        assert f",
    "assert [f for f in range(2)] == [0, 1]",
])
def test_rule_c_local_name_shadows_a_model_name(tmp_path, body):
    src = HEAD + f'@pytest.mark.handcheck("DEM-01")\ndef test_h():\n    {body}\n'
    assert TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src})) == []


def test_rule_c_parameter_shadows_a_model_name(tmp_path):
    src = HEAD + '@pytest.mark.handcheck("DEM-01")\ndef test_h(f):\n    assert f == 1\n'
    assert TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src})) == []


def test_rule_c_import_inside_the_body_fails(tmp_path):
    src = 'import pytest\n\n@pytest.mark.handcheck("DEM-01")\ndef test_h():\n    from analysis.demo.models import a\n    assert a.f() == 1\n'
    assert TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src}))


def test_rule_c_helper_one_level_is_followed(tmp_path):
    src = (HEAD + 'def helper():\n    return f()\n\n@pytest.mark.handcheck("DEM-01")\ndef test_h():\n    assert helper() == 1\n')
    errs = TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src}))
    assert len(errs) == 1 and "helper `helper`" in errs[0]


def test_rule_c_model_use_in_a_plain_test_is_fine(tmp_path):
    src = HEAD + 'def test_plain():\n    assert f() == 1\n'
    assert TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src})) == []


def test_rule_c_limit_helper_two_levels_deep_is_not_seen(tmp_path):
    """The stated limit: only one level of helpers is followed."""
    src = (HEAD + 'def inner():\n    return f()\n\ndef outer():\n    return inner()\n\n'
           '@pytest.mark.handcheck("DEM-01")\ndef test_h():\n    assert outer() == 1\n')
    assert TG.handcheck_uses_models(D, tree(tmp_path, tests={"test_x.py": src})) == []


# ---- rule d -----------------------------------------------------------------------------------------------------

FIND = ('import yaml\nfrom pathlib import Path\n'
        'F = {x["id"]: x for x in yaml.safe_load(Path("spec/findings.yaml").read_text())["findings"]}\n')


@pytest.mark.parametrize("src", [
    "import cardkit\n",
    "from tools.cardkit import render\n",
    "from cardkit.schema import X\n",
    'import yaml\nCARDS = yaml.safe_load(open("analysis/demo/cards.yaml"))\n',
])
def test_rule_d_cardkit_and_cards_yaml_fail(tmp_path, src):
    errs = TG.layout_or_wording(D, tree(tmp_path, tests={"test_x.py": src}))
    assert errs and ("cardkit" in errs[0] or "cards.yaml" in errs[0])


@pytest.mark.parametrize("assertion", [
    'assert "dissipates" in F["T8"]["what"]',
    'what = F["T8"]["what"]\n    assert what.startswith("U14")',
    'assert F["T8"].get("decision") == "x"',
    'assert "U14" in text("T8")',
])
def test_rule_d_wording_assertion_fails(tmp_path, assertion):
    src = FIND + 'def text(i):\n    return " ".join([F[i]["what"], F[i]["evidence"]])\n\ndef test_w():\n    ' + assertion + "\n"
    errs = TG.layout_or_wording(D, tree(tmp_path, tests={"test_x.py": src}))
    assert errs and "wording" in errs[0]


def test_rule_d_numbers_parsed_from_a_finding_are_allowed(tmp_path):
    src = FIND + ('import re\n\ndef test_n():\n    n = float(re.findall(r"[0-9.]+", F["T8"]["what"])[0])\n'
                  '    assert abs(n - 72.0) < 1\n    assert float(re.findall(r"[0-9.]+", F["T8"]["evidence"])[0]) > 0\n')
    assert TG.layout_or_wording(D, tree(tmp_path, tests={"test_x.py": src})) == []


@pytest.mark.parametrize("assertion", [
    'assert str(72) in F["T8"]["what"]',
    'assert f"{t:.1f}" in F["T8"]["evidence"]',
    'assert format(t, ".1f") in F["T8"]["what"]',
    'assert str(round(t, 1)) in F["T8"]["evidence"]',
    'assert any(str(v) in " ".join(F["T8"].values()) for v in (1, 2))',
    'assert len(" ".join(F["T8"].values())) > 0',
])
def test_rule_d_number_ties_and_values_pass(tmp_path, assertion):
    src = FIND + "def test_n():\n    t = 72.04\n    " + assertion + "\n"
    assert TG.layout_or_wording(D, tree(tmp_path, tests={"test_x.py": src})) == []


@pytest.mark.parametrize("assertion", [
    'assert F["T8"]["what"] == "U14 dissipates"',
    'assert "dissipates" in F["T8"]["evidence"]',
    'assert any("x" in o for o in F["T8"]["options"])',
    'assert F["T8"]["decision"].startswith("keep")',
])
def test_rule_d_literal_words_still_fail(tmp_path, assertion):
    src = FIND + "def test_w():\n    " + assertion + "\n"
    assert TG.layout_or_wording(D, tree(tmp_path, tests={"test_x.py": src}))


def test_rule_d_other_finding_fields_are_allowed(tmp_path):
    src = FIND + 'def test_s():\n    assert F["T8"]["severity"] == "A"\n    assert F["T8"]["id"] == "T8"\n'
    assert TG.layout_or_wording(D, tree(tmp_path, tests={"test_x.py": src})) == []


def test_rule_d_wording_in_a_file_without_findings_yaml_is_not_seen(tmp_path):
    """Heuristic limit: only files that name findings.yaml are read for wording."""
    src = 'def test_s(f):\n    assert "x" in f["what"]\n'
    assert TG.layout_or_wording(D, tree(tmp_path, tests={"test_x.py": src})) == []


def test_problems_collects_all_rules(tmp_path):
    root = tree(tmp_path, tests={"test_x.py": "import cardkit\n"})
    assert len(TG.problems(D, root)) == 2 + 2 + 1   # two unimported models, two missing hand checks, one cardkit import
