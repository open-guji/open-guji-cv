"""`cell_shrink.side_rule_trim`（字框左右边带进的界行／版框竖线，CV2 2026-12-02）与 bench `cut-lr-frame` 的判法。数据自造。"""
import cv2
import numpy as np

from open_guji_cv.eval.benches import cut_lr as L
from open_guji_cv.steps.cell_shrink import CellShrinkParams, SideRuleTrimParams, side_rule_trim_box


def _page(line_x=None, char=(30, 40, 60, 80), touch=False):
    g = np.full((200, 1900), 255, np.uint8)     # 页宽 1900（参数按页宽比例）
    x0, y0, x1, y1 = char
    g[y0:y1, x0:x1] = 0                                  # 「字」：实心块
    if line_x is not None:
        g[0:200, line_x:line_x + 3] = 0                  # 界行：整页高的竖线
        if touch:
            g[60:63, x1:line_x] = 0                      # 字的横笔连到线上
    ink = g < 128
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    return g, ink, lab, st


def test_trim_right_rule():
    _, ink, lab, st = _page(line_x=66)
    got = side_rule_trim_box(ink, lab, st, (28, 35, 70, 85), SideRuleTrimParams())
    assert got == (30, 60)


def test_no_rule_no_change():
    _, ink, lab, st = _page()
    assert side_rule_trim_box(ink, lab, st, (28, 35, 70, 85), SideRuleTrimParams()) is None


def test_guard_stroke_connected_to_rule():
    # 横笔连到线：笔画与线同一墨块，收框只丢线列；字块本身不是「非长线墨」，但块被切开后剩下的仍贴墨收
    _, ink, lab, st = _page(line_x=66, touch=True)
    got = side_rule_trim_box(ink, lab, st, (28, 35, 70, 85), SideRuleTrimParams())
    assert got is None or got[1] <= 66


def test_guard_lost_ink():
    g, _, _, _ = _page(line_x=66)
    g[40:80, 62:65] = 0                                   # 线内侧紧贴一截不出框的竖笔（字的）：收框会丢掉它
    g[40:80, 61] = 255
    ink = g < 128
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    p = SideRuleTrimParams(inset=6 / 1900, keep_lost=10 / 1900 ** 2)
    assert side_rule_trim_box(ink, lab, st, (28, 35, 70, 85), p) is None


def test_params_default_on_and_off_hash():
    on = CellShrinkParams()
    assert on.side_rule_trim is not None
    off = CellShrinkParams(side_rule_trim=False)
    assert off.side_rule_trim is None
    assert "side_rule_trim" not in off.model_dump(context={"hash": True})
    assert off.model_dump()["side_rule_trim"] is False


def test_bench_judge_frame_and_cut():
    g, _, _, _ = _page(line_x=66)
    pg = L.PageInk(g)
    W = pg.W
    def tr(x0, y0, x1, y1):                               # 原图左上右开 → bbox_page 右上原点
        return [W - x1, y0, W - 1 - x0, y1 - 1]
    gold = tr(28, 35, 70, 85)
    assert L.judge(pg, gold, gold)["frame"]
    j = L.judge(pg, gold, tr(30, 35, 60, 85))
    assert not j["frame"] and not j["cut"]
    j = L.judge(pg, gold, tr(30, 35, 50, 85))            # 收进字里
    assert j["cut"]


def test_stroke_touching_rule_not_trimmed():
    """字的竖笔碰界行（墨块连成一条长线），框里占高够的列是笔画不是线：不收（汉书 2:159:7 列首「以」）。"""
    import cv2

    from open_guji_cv.steps.cell_shrink import SideRuleTrimParams, side_rule_trim_box
    W, H = 1900, 600
    ink = np.zeros((H, W), bool)
    ink[0:H, 100:105] = True                 # 界行在框外左边
    ink[200:300, 112:121] = True             # 字的左竖（在框内）
    ink[290:296, 104:113] = True             # 底下一横连到界行
    ink[210:290, 140:180] = True             # 字的右半
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    assert side_rule_trim_box(ink, lab, st, (108, 195, 185, 305), SideRuleTrimParams()) is None


def test_lost_bar_ignores_frame_bar_in_guard():
    """列窗外扩后字框上沿咬进版框上横条几行：横条算成框外丢墨把保护触发，界行没收（脉经 1:47:4:head:1）。lost_bar 缺省关。"""
    g = np.full((200, 1900), 255, np.uint8)
    g[40:80, 30:60] = 0                                   # 字
    g[40:200, 66:69] = 0                                  # 界行（上端离横条 2 行，不连）
    g[30:38, :] = 0                                       # 版框上横条（整页宽）
    ink = g < 128
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    box = (28, 31, 70, 85)                                # 上沿咬进横条 7 行
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=0)) != (30, 60)          # 关：横条撑着框
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=2.0)) == (30, 60)


def test_lost_bar_bar_merged_with_far_vline_still_bar():
    """横条与框外左侧竖线连成一大块（外接框又宽又高，不扁）：只看框内形状，仍是横条（脉经 1:47:4:head:1 管线二值图，MJ 12-21）。"""
    g = np.full((900, 1900), 255, np.uint8)
    g[40:80, 30:60] = 0                                   # 字
    g[40:200, 66:69] = 0                                  # 界行
    g[30:38, 0:1500] = 0                                  # 版框上横条（宽）
    g[30:900, 0:4] = 0                                    # 左侧竖线，与横条相连成 L 形大块
    ink = g < 128
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    box = (28, 31, 70, 85)
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=0)) != (30, 60)
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=2.0)) == (30, 60)


def test_lost_bar_slanted_bar_partial_bite_still_bar():
    """页有倾斜：横条斜着只在框上沿咬进一小段（每行盖不满半个框宽，框内共几十像素）——仍是横条（脉经 1:47:4:head:1 管线二值图，MJ 12-21）。"""
    g = np.full((900, 1900), 255, np.uint8)
    g[40:80, 30:60] = 0                                   # 字
    g[40:200, 66:69] = 0                                  # 界行
    for xx in range(0, 340):                              # 斜横条：下沿到框内（x 28~70）只低到 y=31→28，咬进上沿(y0=28) 4→0 行
        bot = 34 - int(xx * 0.1)
        g[max(0, bot - 8):bot + 1, xx] = 0
    g[:, 0:4] = 0
    ink = g < 128
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    box = (28, 28, 70, 85)
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=0)) != (30, 60)
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=2.0)) == (30, 60)


def test_lost_bar_tall_wide_stroke_is_not_bar():
    """邻字的长撇捺：外接框宽≥2×框宽但不扁（高≥宽/2），不算横条——不能被掩掉后让保护／贴墨判成别的结果（全上古 010 p170:10:3）。"""
    g = np.full((300, 1900), 255, np.uint8)
    g[40:290, 30:33] = 0                                  # 左界行（伸出框上下）
    for k in range(120):                                  # 斜粗笔：宽 ~120、高 ~120，穿过框
        g[100 + k, 60 + k:70 + k] = 0
    ink = g < 128
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    box = (28, 90, 70, 230)
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams()) == side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=0))


def test_lost_bar_default_not_in_hash_off_is():
    d = CellShrinkParams().model_dump(context={"hash": True})
    assert "lost_bar" not in (d.get("side_rule_trim") or {})
    off = CellShrinkParams(side_rule_trim={"lost_bar": 0}).model_dump(context={"hash": True})
    assert off["side_rule_trim"]["lost_bar"] == 0


def test_lost_bar_rule_fragment_not_lost():
    """界行上端断开的一小段（没伸出框）不算丢墨（脉经 1:47:4:head:1 的 id121）；贴着线、不与线 x 重叠的真笔画照旧算。"""
    def build(extra=None):
        g = np.full((200, 1900), 255, np.uint8)
        g[40:80, 30:60] = 0                               # 字
        g[60:200, 66:69] = 0                              # 界行（下端伸出框）
        g[36:52, 66:69] = 0                               # 界行上端断开的细段（框内）
        if extra:
            g[extra] = 0
        ink = g < 128
        _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
        return ink, lab, st
    box = (28, 31, 70, 85)
    ink, lab, st = build()
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=0)) is None              # 关：断段被算丢墨，不收
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams()) == (30, 60)               # 缺省开
    assert side_rule_trim_box(ink, lab, st, box, SideRuleTrimParams(lost_bar=2.0)) == (30, 60)
    # 与线 x 重叠但太粗(16px，不是线的断段，是字的笔画)：仍算丢墨，不收
    ink2, lab2, st2 = build((slice(36, 52), slice(64, 80)))
    assert side_rule_trim_box(ink2, lab2, st2, box, SideRuleTrimParams(lost_bar=2.0)) is None
