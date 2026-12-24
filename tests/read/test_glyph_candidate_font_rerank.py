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


def test_keep_top1_原首位不动_其余照重排_分不超过原首位():
    s = np.array([0.9, 0.8, 0.7, 0.1, 0.05], np.float32)
    top = np.array([0, 1, 2])
    m = np.array([0.2, 0.95, 0.93], np.float32)      # 乙、丙 的字体分都高过原首位甲
    free = overlay_head(s, top, m)
    assert int(np.argmax(free)) == 1                  # 不保：乙抢到第 1
    kept = overlay_head(s, top, m, keep_top1=True)
    order = list(np.argsort(-kept))
    assert order[:3] == [0, 1, 2]                     # 保：甲仍第 1，乙丙次序照重排
    assert kept[0] == s[0] and kept[1] < s[0] and kept[2] < kept[1]
    assert list(kept[3:]) == list(s[3:])


def test_keep_top1_只在开着时进指纹():
    assert "font_rerank_keep_top1" not in GlyphCandidateParams(font_rerank="max").model_dump()
    assert "font_rerank_keep_top1" not in GlyphCandidateParams(font_rerank_keep_top1=True).model_dump()
    d = GlyphCandidateParams(font_rerank="max", font_rerank_keep_top1=True).model_dump()
    assert d["font_rerank_keep_top1"] is True


def test_late_step_shares_every_font_rerank_key():
    """按需 3c 从 `glyph_candidate` 取算法键：漏一个键，书配置在 late 路上就静默不生效（12-24 keep_top1 漏过）。"""
    from open_guji_cv.steps.glyph_candidate import GlyphCandidateParams
    from open_guji_cv.steps.glyph_candidate_late import _SHARED
    assert {k for k in GlyphCandidateParams.model_fields if k.startswith("font_rerank")} <= set(_SHARED)


def test_late_step_shares_every_font_rerank_key():
    """3c 按需步（glyph_candidate_late）从 glyph_candidate 取算法键；`font_rerank*` 系列加了新键必须同时进 `_SHARED`，
    否则走按需路的书配了不生效（font_rerank_keep_top1 漏过一次，CV0 12-24 发现）。"""
    from open_guji_cv.steps.glyph_candidate_late import _SHARED
    keys = {k for k in GlyphCandidateParams.model_fields if k.startswith("font_rerank")}
    assert keys and keys <= set(_SHARED), f"glyph_candidate 有而 3c 按需步没取的 font_rerank 键：{sorted(keys - set(_SHARED))}"
