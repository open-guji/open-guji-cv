"""列首尾字框贴内框线重收（cell_shrink.end_frame_refit → refit_end_box，CV2 2026-11-30）。"""
import numpy as np

from open_guji_cv.steps.cell_shrink import CellShrinkParams, refit_end_box

W, H = 200, 400
PER = 100.0
QUAD = [[W - 1 - 20, 200], [W - 1 - 180, 200], [W - 1 - 180, 330], [W - 1 - 20, 330]]   # x 右上原点


def _tr(box):
    x0, y0, x1, y1 = box
    return (W - 1 - x1, y0, W - 1 - x0, y1)


def _page(line_y=320, dotted=False):
    g = np.full((H, W), 255, np.uint8)
    if dotted:
        for x in range(20, 181, 12):
            g[line_y:line_y + 4, x:x + 7] = 0
    else:
        g[line_y:line_y + 6, 15:186] = 0
    return g


def test_feet_cut_by_trim_restored():
    g = _page()
    g[220:320, 95:105] = 0          # 一竖，字脚一直落到线上
    old = (80, 212, 120, 300)        # 列图上被削掉、只到 292 的旧框（含外扩 8）
    got = refit_end_box(g, QUAD, _tr(old), "tail", PER, 8)
    assert got is not None
    box, patch, why = got
    assert why == "feet"
    assert box[3] == 320 - 1 + 2    # 线沿再进 2 行
    assert patch.min() == 0


def test_clip_padding_over_line():
    g = _page()
    g[230:305, 95:105] = 0           # 字底 304，与线（320）之间空 15 行
    old = (80, 222, 120, 326)        # 外扩框压过线
    box, _, why = refit_end_box(g, QUAD, _tr(old), "tail", PER, 8)
    assert why == "clip" and box[3] == 305


def test_no_line_or_nothing_to_do():
    g = np.full((H, W), 255, np.uint8)
    g[230:305, 95:105] = 0
    assert refit_end_box(g, QUAD, _tr((80, 222, 120, 313)), "tail", PER, 8) is None
    g = _page()
    g[230:305, 95:105] = 0
    assert refit_end_box(g, QUAD, _tr((80, 222, 120, 306)), "tail", PER, 8) is None   # 框没越过空行


def test_dotted_line_fragments_not_taken():
    g = _page(line_y=316, dotted=True)
    g[230:300, 95:105] = 0
    got = refit_end_box(g, QUAD, _tr((80, 222, 120, 308)), "tail", PER, 8)
    assert got is None or got[0][3] <= 316


def test_switch_off_not_dumped():
    assert "end_frame_refit" not in CellShrinkParams().model_dump()           # 2026-12-21 起缺省开：开着不进 dump
    assert CellShrinkParams().end_frame_refit is True
    assert CellShrinkParams(end_frame_refit=False).model_dump()["end_frame_refit"] is False


def test_clip_keeps_loose_ink_in_box():
    g = _page()
    g[230:290, 95:105] = 0           # 字底 289
    g[306:310, 110:115] = 0          # 字与线之间、离线十几行的离群小块（不够点的个头）（史記「年」头上那种）：原框罩着就不收
    assert refit_end_box(g, QUAD, _tr((80, 222, 120, 312)), "tail", PER, 8) is None
