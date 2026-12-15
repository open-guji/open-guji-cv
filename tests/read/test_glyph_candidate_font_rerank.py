import numpy as np

from open_guji_cv.steps.glyph_candidate import GlyphCandidateParams, permute_head


def test_permute_head_重排前k名且保持分值集合():
    s = np.array([0.9, 0.8, 0.7, 0.1, 0.05], np.float32)
    top = np.array([0, 1, 2])
    out = permute_head(s, top, np.array([0.2, 0.9, 0.5], np.float32))
    assert out[1] == 0.9 and out[2] == 0.8 and out[0] == 0.7     # m 最高的字拿最高分
    assert list(out[3:]) == [0.1, 0.05]                          # 其余不动


def test_permute_head_m_相同保持原序():
    s = np.array([0.9, 0.8, 0.7], np.float32)
    out = permute_head(s, np.array([0, 1, 2]), np.array([0.5, 0.5, 0.5], np.float32))
    assert list(out) == [0.9, 0.8, 0.7]


def test_缺省不进参数指纹():
    d = GlyphCandidateParams().model_dump()
    assert "font_rerank" not in d and "font_rerank_k" not in d
    d2 = GlyphCandidateParams(font_rerank="max").model_dump()
    assert d2["font_rerank"] == "max" and d2["font_rerank_k"] == 30
