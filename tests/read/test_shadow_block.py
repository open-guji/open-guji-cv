"""影子升档：AI 判的刻例不能放行，但仍能让只查 same 格的拦截跑起来（CV0 12-23）。"""
import numpy as np

from open_guji_cv.clustering.match import GlyphMatcher, MatchResult
from open_guji_cv.clustering.near_shape import NearShapeConfig, NearShapeDecision


def test_shadow_recorded_only_when_blocked_set_differs(monkeypatch):
    m = GlyphMatcher(near_shape=NearShapeConfig.from_any(True))
    m.trusted_ids = {"a"}
    m.block_ids = {"a", "ai"}
    m._ids, m._chars, m._patches, m._feats = [], [], [], []
    seen = []

    def fake(result, norm, feat, excl, pair, trusted):
        seen.append(set(trusted))
        win = "甲" if "ai" in trusted else None
        return MatchResult("unsure", None, None, 0.9, 0.0, [("甲", 0.9)], near_shape={"winner": win})

    monkeypatch.setattr(m, "_near_shape_with", fake)
    monkeypatch.setattr("open_guji_cv.clustering.match.trigger_pair", lambda c, cfg: (("甲", "乙"), None))
    r = MatchResult("unsure", None, None, 0.9, 0.0, [("甲", 0.9)])
    out = m._apply_near_shape(r, np.zeros((64, 64)), np.zeros(4), set())
    assert seen == [{"a"}, {"a", "ai"}]
    assert out.near_shape["winner"] is None
    assert out.near_shape_shadow[1] == {"winner": "甲"}
    m.block_ids = {"a"}
    assert m._apply_near_shape(r, np.zeros((64, 64)), np.zeros(4), set()).near_shape_shadow is None
