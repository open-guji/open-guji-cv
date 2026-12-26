"""MatchResult.img_self／img_self_top（12-25 CV3）：没查＝None，查过没命中＝[]，命中写全。"""
import numpy as np

from open_guji_cv.products.kinds.recog import MatchRec


def test_matchrec_serializes_img_self():
    base = dict(id="b:1:1:1", slot=1, verdict="unsure")
    assert "img_self" not in MatchRec(**base).model_dump()
    assert MatchRec(**base, img_self=[]).model_dump()["img_self"] == []
    d = MatchRec(**base, img_self=[["v2:1:1:1:1", "other"]], img_self_top=["日", 0.99]).model_dump()
    assert d["img_self"] == [["v2:1:1:1:1", "other"]] and d["img_self_top"] == ["日", 0.99]


def test_matcher_fields(monkeypatch):
    from tests.clustering.test_match_img_self import _lib
    monkeypatch.delenv("GUJI_IMG_SELF", raising=False)
    m, a = _lib({"bk:1:9:9"})
    r = m.match(a, exclude_id="bk:1:1:1")
    assert r.img_self == [["bk:1:9:9", "machine"]] and r.img_self_top and r.img_self_top[0] == "龍"
    rng = np.random.default_rng(99)
    r2 = m.match((rng.random((64, 64)) > 0.7).astype(np.uint8), exclude_id="bk:1:1:1")
    assert r2.img_self == [] and r2.img_self_top is None          # 查过没命中
    assert m.match(a).img_self is None                              # 没传 exclude_id＝没查


def test_not_checked_states_are_none_not_empty(monkeypatch):
    from tests.clustering.test_match_img_self import _lib
    rng = np.random.default_rng(5)
    other = (rng.random((64, 64)) > 0.7).astype(np.uint8)
    # machine_rows 没装 → 没查
    monkeypatch.delenv("GUJI_IMG_SELF", raising=False)
    m, a = _lib(None)
    assert m.match(a, exclude_id="bk:1:1:1").img_self is None
    # GUJI_IMG_SELF=0 → 没查
    monkeypatch.setenv("GUJI_IMG_SELF", "0")
    m, a = _lib({"bk:1:9:9"})
    assert m.match(a, exclude_id="bk:1:1:1").img_self is None
    # machine 对照模式 → 没查（哪怕本格没有同图刻例）
    monkeypatch.setenv("GUJI_IMG_SELF", "machine")
    m, a = _lib({"bk:1:9:9"})
    assert m.match(other, exclude_id="bk:1:1:1").img_self is None
    assert m.match(a, exclude_id="bk:1:1:1").img_self is None


def test_report_switch(monkeypatch):
    from open_guji_cv.steps.glyph_match import _IMG_SELF_REPORT
    monkeypatch.delenv("GUJI_IMG_SELF_REPORT", raising=False)
    assert not _IMG_SELF_REPORT()
    monkeypatch.setenv("GUJI_IMG_SELF_REPORT", "1")
    assert _IMG_SELF_REPORT()
    from open_guji_cv.products.kinds.recog import PageMatch
    assert "img_self_report" not in PageMatch(page=1).model_dump()
    assert PageMatch(page=1, img_self_report=True).model_dump()["img_self_report"] is True


def test_same_cell_row_without_u_makes_it_unchecked(monkeypatch):
    from tests.clustering.test_match_img_self import _lib
    monkeypatch.delenv("GUJI_IMG_SELF", raising=False)
    rng = np.random.default_rng(11)
    m, a = _lib({"bk:1:9:9"})
    other = (rng.random((64, 64)) > 0.7).astype(np.uint8)
    m.add("bk:1:1:1", "龍", other)          # 同格号、图不同、没 u：认不准是不是本格的
    m.row_meta = {}
    assert m.match(a, exclude_id="bk:1:1:1").img_self is None
    m.row_meta = {"bk:1:1:1": (7, None)}    # 有 u（且与本格同）→ 认得准
    r = m.match(a, exclude_id="bk:1:1:1")
    assert r.img_self is not None
