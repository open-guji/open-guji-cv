"""守卫：cv 版本契约表字段齐全、版本号合法、步名已注册；violations／min_manager 判断正确。"""
import re

from open_guji_cv.core import data_cutovers as dc

VER = re.compile(r"^\d+\.\d+\.\d+$")
CODE = re.compile(r"^[A-Z][A-Z0-9_]+$")


def test_rows_complete():
    import yaml
    raw = yaml.safe_load(dc._PATH.read_text(encoding="utf-8"))
    ids, codes = set(), set()
    for r in raw["cutovers"]:
        assert set(dc.FIELDS) <= set(r), r.get("id")
        assert r["id"] not in ids and r["code"] not in codes
        ids.add(r["id"]); codes.add(r["code"])
        assert r["kind"] in dc.KINDS
        assert VER.match(str(r["cv"]))
        assert CODE.match(r["code"])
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
    assert [c.code for c in dc.violations("0.10.67", at="2026-12-15T00:00:00Z", steps=["char_decide"])] == ["HUMAN_READER_TEXT_DECISION"]
    assert dc.violations("0.10.68", at="2026-12-15T00:00:00Z") == []
    assert dc.violations("0.10.67", at="2026-12-12T00:00:00Z") == []
    assert dc.violations("0.10.67", at="2026-12-15T00:00:00Z", steps=["row_segment"]) == []
    assert dc.violations("v0.10.62", at="2026-12-15T00:00:00Z")


def test_min_manager():
    assert dc.min_manager("0.10.67") is None
    assert dc.min_manager("0.10.68") == "0.7.152"
    assert dc.min_manager("0.12.12") == "0.7.152"
    assert dc.min_manager("v0.12.13") == "0.8.80"
    assert dc.min_manager("0.12.14.dev3+gabc") == "0.8.80"
    # format 行没有 at，不算读口切换
    assert all(c.code != "PRODUCT_VARIANT_TIE" for c in dc.violations("0.12.0", at="2026-12-30T00:00:00Z"))
