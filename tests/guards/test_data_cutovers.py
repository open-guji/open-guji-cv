"""守卫：读口／数据契约切换登记表字段齐全、版本号合法、步名已注册；violations 判断正确。"""
import re

from open_guji_cv.core import data_cutovers as dc

VER = re.compile(r"^\d+\.\d+\.\d+$")


def test_rows_complete():
    import yaml
    raw = yaml.safe_load(dc._PATH.read_text(encoding="utf-8"))
    ids = set()
    for r in raw["cutovers"]:
        assert set(dc.FIELDS) <= set(r), r.get("id")
        assert r["id"] not in ids
        ids.add(r["id"])
        assert r["kind"] in dc.KINDS
        assert VER.match(str(r["min_cv"]))
        assert r["min_manager"] is None or VER.match(str(r["min_manager"]))
    assert dc.load()


def test_steps_registered():
    import open_guji_cv.steps  # noqa: F401  —— 注册全部 Step
    from open_guji_cv.core.step import STEPS
    known = set(STEPS)
    for c in dc.load():
        if c.steps != "all":
            assert set(c.steps) <= known, (c.id, set(c.steps) - known)


def test_text_decision_1213():
    assert [c.id for c in dc.violations("0.10.67", at="2026-12-15T00:00:00Z", steps=["char_decide"])] == ["text-decision-1213"]
    assert dc.violations("0.10.68", at="2026-12-15T00:00:00Z") == []
    assert dc.violations("0.10.67", at="2026-12-12T00:00:00Z") == []
    assert dc.violations("0.10.67", at="2026-12-15T00:00:00Z", steps=["row_segment"]) == []
    assert dc.violations("v0.10.62", at="2026-12-15T00:00:00Z")
