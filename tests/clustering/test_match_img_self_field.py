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
