"""清边规则 2 的护栏四「靠身顶横保留」（CV3 12-23；形状判据共用 bar_rules.is_stroke_bar）。"""
import numpy as np

from open_guji_cv.clustering import normalize as N


def _glyph() -> np.ndarray:
    """笔宽 10 的 干 形字身（竖＋中横），100×100。"""
    b = np.zeros((100, 100), np.uint8)
    b[30:95, 45:55] = 1            # 竖
    b[60:70, 20:80] = 1            # 中横
    return b


def test_thin_top_bar_near_body_is_kept():
    b = _glyph(); b[8:11, 25:75] = 1                     # 3px 细顶横，离字身 19px（≈2 笔宽）
    assert N.remove_edge_specks(b)[9, 50] == 1


def test_top_bar_far_from_body_is_removed():
    b = _glyph(); b[1:4, 25:75] = 1                      # 离字身 26px（>3 笔宽）→ 仍当界行删
    assert N.remove_edge_specks(b)[2, 50] == 0


def test_full_width_line_is_removed():
    b = _glyph(); b[8:11, 0:100] = 1                     # 左右两头都碰到图块边 → 贯穿的界行
    assert N.remove_edge_specks(b)[9, 50] == 0


def test_bottom_half_bar_is_removed():
    b2 = np.zeros((100, 100), np.uint8); b2[10:65, 45:55] = 1; b2[30:40, 20:80] = 1; b2[96:99, 25:75] = 1
    assert N.remove_edge_specks(b2)[97, 50] == 0     # 下半部不保：贴字底的八角框底边与真底横分不开


def test_gap_cap_is_a_constant(monkeypatch):
    b = _glyph(); b[8:11, 25:75] = 1
    monkeypatch.setattr(N, "BODY_BAR_GAP_K", 1.0)        # 缝上限收到 1 笔宽 → 19px 的缝不保
    assert N.remove_edge_specks(b)[9, 50] == 0
