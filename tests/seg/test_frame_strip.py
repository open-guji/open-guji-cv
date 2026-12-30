"""frame_strip（CV2 2026-12-08）：圆圈、八角框抹白，单条直线、囗旁字、二三不误伤。"""
import numpy as np
import cv2

from open_guji_cv.seg.frame_strip import FrameStripParams, frame_strip, frame_strip_mask

P = FrameStripParams()


def _glyph(h=80, w=80):
    g = np.full((h, w), 255, np.uint8)
    cv2.line(g, (14, 40), (66, 40), 0, 4)
    cv2.line(g, (40, 14), (40, 66), 0, 4)
    return g


def test_ring_removed_char_kept():
    g = _glyph()
    cv2.ellipse(g, (40, 40), (39, 39), 0, 0, 360, 0, 1)
    m = frame_strip_mask(g, P)
    assert m.any() and not m[40, 40] and not m[40, 30]
    out = frame_strip(g, P)
    assert out[40, 40] == 0 and (out[1, 40] == 255)


def test_octagon_corner_removed():
    g = _glyph()
    pts = np.array([[15, 1], [65, 1], [78, 14], [78, 66], [65, 78], [15, 78], [1, 66], [1, 14]], np.int32)
    cv2.polylines(g, [pts], True, 0, 1)
    m = frame_strip_mask(g, P)
    assert m[0:3, 40].any() and m[40, 0:3].any() and not m[40, 40]


def test_single_bar_and_er_not_touched():
    g = _glyph()
    g[:, 77:79] = 0                      # 只有一条贴边竖线：归列图条带层
    assert not frame_strip_mask(g, P).any()
    e = np.full((80, 80), 255, np.uint8)
    e[14:20, 15:65] = 0
    e[60:66, 5:75] = 0                   # 「二」
    assert not frame_strip_mask(e, P).any()


def test_lone_circle_char_kept():
    g = np.full((80, 80), 255, np.uint8)
    cv2.ellipse(g, (40, 40), (39, 39), 0, 0, 360, 0, 3)   # 「○」整格只有圈
    assert not frame_strip_mask(g, P).any()


def test_square_box_char_kept():
    g = np.full((80, 80), 255, np.uint8)
    cv2.rectangle(g, (2, 2), (77, 77), 0, 2)           # 「囗」字自己的外框：四角都是方的
    cv2.line(g, (25, 25), (55, 55), 0, 4)
    cv2.line(g, (25, 55), (55, 25), 0, 4)
    assert not frame_strip_mask(g, P).any()


def test_gray_fringe_of_erased_frame_is_erased_too():
    """去框后不留抗锯齿灰边（Sheldon 12-08 标注：黑去掉了、灰残留）。"""
    g = _glyph()
    pts = np.array([[15, 1], [65, 1], [78, 14], [78, 66], [65, 78], [15, 78], [1, 66], [1, 14]], np.int32)
    cv2.polylines(g, [pts], True, 0, 1)
    ink = (g <= 128).astype(np.uint8)
    fringe = (cv2.dilate(ink, np.ones((3, 3), np.uint8)) > 0) & (g > 128)
    g[fringe] = 190                                    # 笔画边的抗锯齿灰
    o = frame_strip(g, P)
    ring = np.zeros(o.shape, bool)
    ring[:6, :] = ring[-6:, :] = ring[:, :6] = ring[:, -6:] = True
    assert (o[ring] >= 250).all()
    assert (o[30:50, 30:50] == g[30:50, 30:50]).all()   # 字不动


def test_broken_frame_pieces_top_bar_and_right_vertical_removed():
    """断成几段的框（一条横边＋一条竖边，没有一块拐弯片）也认：书名框印得断断续续。"""
    g = _glyph()
    cv2.line(g, (4, 2), (40, 2), 0, 2)         # 上边断成两段
    cv2.line(g, (46, 2), (62, 2), 0, 2)
    cv2.line(g, (77, 6), (77, 60), 0, 2)       # 右边竖线，与横边不相连
    m = frame_strip_mask(g, P)
    assert m[0:4, 10].any() and m[30, 74:79].any() and not m[40, 40]


def test_bar_plus_vertical_inside_char_not_taken_for_frame():
    """字内部的横＋竖（不贴边带）不算框。"""
    g = np.full((80, 80), 255, np.uint8)
    cv2.line(g, (20, 30), (60, 30), 0, 3)
    cv2.line(g, (40, 20), (40, 70), 0, 3)
    assert not frame_strip_mask(g, P).any()


def test_solo_edge_bar_opt_in_only():
    """贴外缘孤立极细满高竖线（康熙书名框 |韻／|正）：缺省关，开 solo_edge_bar=True 后抹掉且不伤字。"""
    g = _glyph()
    g[2:78, 0:3] = 0
    assert not frame_strip_mask(g, P).any()
    m = frame_strip_mask(g, FrameStripParams(solo_edge_bar=True))
    assert m[40, 0:3].all() and not m[40, 40]


def test_flat_top_stroke_offset_not_bent():
    """偏离顶边 ≥0.12s 但自身极扁（ch=3px，如 引 左上短横）不是拐弯框帽，不误抹。"""
    g = np.full((72, 59), 255, np.uint8)
    g[8:11, 0:15] = 0                    # 左上短横（自身高 3px）
    g[0:71, 49:59] = 0                   # 右竖
    cv2.line(g, (20, 25), (38, 60), 0, 4)
    assert not frame_strip_mask(g, P).any()


def test_flat_corner_serif_not_split_frame():
    """顶边一扁平笔锋（如 三 右上短尖 8×4，min(cw,ch)<0.08s）不当削角框证据，不误抹「三」。"""
    g = np.full((64, 70), 255, np.uint8)
    g[0:4, 56:64] = 0                    # 8×4 扁平笔锋
    g[3:7, 9:37] = 0                     # 上横
    g[32:36, 18:52] = 0                  # 中横
    g[61:64, 0:53] = 0                   # 底横
    assert not frame_strip_mask(g, P).any()

