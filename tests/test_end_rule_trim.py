"""cell_shrink `end_rule_trim`（seg.end_rule）：列端字框剥上下版框线。自造数据。"""
import numpy as np

from open_guji_cv.seg.end_rule import EndRuleTrimParams, end_rule_trim_box, frame_rows

P = EndRuleTrimParams()
W, H = 1800, 400                                  # 半页宽按真书（史記约 1790px），阈值按它的比例算


def _page(line_y=(100, 104), dashed=False):
    ink = np.zeros((H, W), np.uint8)
    y0, y1 = line_y
    if dashed:
        for x in range(0, W, 20):
            ink[y0:y1, x:x + 14] = 1
    else:
        ink[y0:y1, :] = 1                        # 通栏横框线
    for x in (200, 400):                         # 竖界行
        ink[50:350, x:x + 3] = 1
    return ink


def _char(ink, top, bottom, x0=240, x1=360):
    ink[top:bottom, x0 + 10:x1 - 10:7] = 1       # 竖笔若干
    ink[top + 20, x0 + 5:x1 - 5] = 1             # 一横（只在本列）
    return ink


def _tr(lx0, y0, lx1, y1):
    """左上原点 [lx0, lx1) → 右上原点 bbox_page。"""
    return (W - 1 - lx1 + 0.0, float(y0), W - 1 - lx0 + 0.0, float(y1))


def test_frame_rows_finds_line_not_char_stroke():
    ink = _char(_page(), 106, 200)
    rows = frame_rows(ink, 60, 160, 210, 395, 185, P)
    assert {100, 101, 102, 103} <= rows
    assert 126 not in rows                        # 字的横画只在本列，不算线


def test_head_box_with_line_rows_is_trimmed():
    ink = _char(_page(), 106, 200)
    ny, info = end_rule_trim_box(ink, _tr(240, 102, 360, 200), "head", (210, 395), 185, P)
    assert ny == 106 and info["rows"] == 2      # 框里 102、103 两行线收掉，贴到字墨第一行


def test_one_px_counts():
    ink = _char(_page(), 106, 200)
    ny, _ = end_rule_trim_box(ink, _tr(240, 103, 360, 200), "head", (210, 395), 185, P)
    assert ny == 106


def test_clean_box_untouched():
    ink = _char(_page(), 110, 200)
    ny, _ = end_rule_trim_box(ink, _tr(240, 110, 360, 200), "head", (210, 395), 185, P)
    assert ny is None


def test_tail_dashed_line():
    ink = _page(line_y=(300, 303), dashed=True)
    ink = _char(ink, 150, 296)
    ny, info = end_rule_trim_box(ink, _tr(240, 150, 360, 303), "tail", (210, 395), 185, P)
    assert ny == 296 and info["rows"] >= 3


def test_stroke_crossing_line_keeps_box():
    ink = _char(_page(), 106, 200)
    ink[60:106, 300:304] = 1                     # 字的竖笔越过框线往上伸：框顶是笔画，线在字里面，不收（越框字整字进框）
    ny, _ = end_rule_trim_box(ink, _tr(240, 60, 360, 200), "head", (210, 395), 185, P)
    assert ny is None


def test_params_false_is_off_and_not_hashed():
    from open_guji_cv.steps.cell_shrink import CellShrinkParams
    assert CellShrinkParams().end_rule_trim is not None
    off = CellShrinkParams(end_rule_trim=False)
    assert off.end_rule_trim is None
    assert "end_rule_trim" not in off.model_dump(context={"hash": True})
    assert off.model_dump()["end_rule_trim"] is False


def test_sides_retightened_after_line_removed():
    """紧框原先被比字宽的框线撑开：线剥掉后左右边收回到字墨（汉书 02:82:8:21，左边空 40px）。"""
    from types import SimpleNamespace
    from open_guji_cv.steps.cell_shrink import _trim_end_rule
    ink = _page(line_y=(300, 304))
    ink = _char(ink, 150, 296, x0=280, x1=360)          # 字墨 x 285–355
    gray = np.where(ink > 0, 0, 255).astype(np.uint8)
    r = SimpleNamespace(cell_type="char", bbox_page=_tr(240, 150, 360, 302), slot=1, sub=None, flags=[], height=152.0, width=120.0)
    ctx = SimpleNamespace(raw_page=lambda page: gray)
    _trim_end_rule(ctx, 1, [SimpleNamespace(chars=[r])], P)
    x0, y0, x1, y1 = r.bbox_page
    assert y1 == 296
    assert round(W - 1 - x1) == 285                     # 左边收回到字墨
    assert round(W - 1 - x0) == 355 and r.width == 120 - 45 - 5   # 右边也收回（字墨到 354）
