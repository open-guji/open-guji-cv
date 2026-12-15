import numpy as np

from open_guji_cv.steps.glyph_candidate import GlyphCandidateParams, overlay_head, rank_cell


def test_overlay_head_取较大分_其余不动():
    s = np.array([0.9, 0.8, 0.7, 0.1, 0.05], np.float32)
    out = overlay_head(s, np.array([0, 1, 2]), np.array([0.2, 0.95, -1.0], np.float32))
    assert list(out) == [np.float32(0.9), np.float32(0.95), np.float32(0.7), np.float32(0.1), np.float32(0.05)]
    assert s[1] == np.float32(0.8)                                  # 不改入参


def test_overlay_后输出次序与分一致():
    chars = list("甲乙丙丁戊")
    s = np.array([0.9, 0.8, 0.7, 0.1, 0.05], np.float32)
    s2 = overlay_head(s, np.array([0, 1, 2]), np.array([0.2, 0.95, 0.5], np.float32))
    cands, _ = rank_cell(s2, chars, {c: i for i, c in enumerate(chars)}, lambda c: [], 5, 0, 0)
    assert [c for c, _ in cands][:3] == ["乙", "甲", "丙"]
    sc = [x for _, x in cands]
    assert sc == sorted(sc, reverse=True)                           # 下游再按分排也不变


def test_缺省不进参数指纹():
    d = GlyphCandidateParams().model_dump()
    assert "font_rerank" not in d and "font_rerank_k" not in d
    d2 = GlyphCandidateParams(font_rerank="max").model_dump()
    assert d2["font_rerank"] == "max" and d2["font_rerank_k"] == 60
