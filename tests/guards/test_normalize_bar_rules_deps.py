# -*- coding: utf-8 -*-
"""`clustering.normalize` 的清边规则 2 调 `clustering.bar_rules.is_stroke_bar`（惰性 import，CV3 12-23 #2861）。

`test_code_deps_coverage` 只看 Step 模块自己的 import，不顺着 `code_deps` 里的模块往下走，所以这条传递依赖它抓不到：
凡是把 `clustering.normalize` 列进 `code_deps` 的 Step，也必须列 `clustering.bar_rules`，否则改 `bar_rules` 阈值时这些步不会判过期。
"""
import open_guji_cv.steps  # noqa: F401  —— 注册全部 Step
from open_guji_cv.core.step import STEPS


def test_steps_using_normalize_also_list_bar_rules():
    bad = []
    for name, step in STEPS.items():
        deps = tuple(getattr(step.spec, "code_deps", ()) or ())
        if "open_guji_cv.clustering.normalize" in deps and "open_guji_cv.clustering.bar_rules" not in deps:
            bad.append(name)
    assert not bad, f"这些 Step 列了 clustering.normalize 却没列 clustering.bar_rules：{bad}"


def test_normalize_imports_bar_rules():
    """护栏本身：normalize 还在用 bar_rules（不用了，本守卫和 code_deps 里的 bar_rules 可以一起撤）。"""
    import inspect
    from open_guji_cv.clustering import normalize
    assert "bar_rules" in inspect.getsource(normalize)
