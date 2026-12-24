"""3a 组／书级追加形近护栏 `glyph_match.guard_pairs`（CV3 12-01）：关着参数不变、写错报错、开着判 same 的字落表就降 unsure。"""
from dataclasses import dataclass

import pytest

from open_guji_cv.core.book import load_book
from open_guji_cv.steps.glyph_match import GlyphMatchParams, guard_partner_map


def test_off_keeps_params_dump():
    d = GlyphMatchParams(db_path="x.db").model_dump()
    assert "guard_pairs" not in d
    d = GlyphMatchParams(db_path="x.db", guard_pairs=["司可"]).model_dump()
    assert d["guard_pairs"] == ["司可"]


def test_partner_map_and_rejects():
    m = guard_partner_map(["司可", "奔弃", "可叵"])
    assert m["可"] == frozenset("司叵") and m["弃"] == frozenset("奔")
    assert guard_partner_map([]) == {}
    for bad in (["司"], ["司可同"], ["司司"]):
        with pytest.raises(ValueError):
            GlyphMatchParams(db_path="x.db", guard_pairs=bad)


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.parametrize("pairs,want", [([], "same"), (["乙丙"], "same"), (["甲乙"], "unsure")])
def test_demotes_same_in_pairs(tmp_path, monkeypatch, ws, fixture_page, pairs, want):
    import open_guji_cv.steps  # noqa: F401
    from helpers import run_keben_from_raw
    from open_guji_cv.clustering.match import MatchResult
    from open_guji_cv.core.step import STEPS

    @dataclass
    class _StubMatcher:
        def library_matrix(self):          # 批 4：整页合批恒开；空库 = 逐格判
            import numpy as _np
            return _np.zeros((0, 0), _np.float32)

        def match(self, img, exclude_id=None):
            return MatchResult(verdict="same", char="甲", matched_id="v2:lib:1:1:1",
                               cov=0.997, wmax=3.0, candidates=[("甲", 0.997)], n_verified=1)

    ctx, _ = run_keben_from_raw(tmp_path, monkeypatch, book=load_book("keben"), gray=fixture_page)
    step = STEPS["glyph_match"]
    monkeypatch.setattr(type(step), "_matcher", lambda self, p: _StubMatcher())
    ctx.params["glyph_match"] = GlyphMatchParams(db_fingerprint="testfp", font_tier=False,
                                                 guard_pairs=pairs)
    recs = [r for cc in step.run_page(ctx, 1)["glyph_match"].columns for r in cc.chars]
    assert recs
    assert {r.verdict for r in recs} == {want}
    if want == "unsure":
        r = recs[0]
        assert r.guard == "never_match" and r.char is None and r.matched_id is None
        assert [c for c, _ in r.candidates] == ["甲", "乙"]
