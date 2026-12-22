"""seg.seam.bar_glue_tops／snap_bar_cuts：字顶细宽横与字身粘连时，切线上提到横顶（2026-12-22 CV2，康熙「正」上横）。"""
import numpy as np

from open_guji_cv.seg.seam import bar_glue_tops, snap_bar_cuts

W = 60
P = 90.0


def _zheng(img, y):
    """在 y 处画一个「正」：上横（厚 3、宽 40）、与下面竖笔隔 1px 白缝（竖笔 y+4…y+60）、下横。"""
    img[y:y + 3, 10:50] = True
    img[y + 4:y + 60, 28:32] = True
    img[y + 57:y + 60, 8:52] = True


def test_bar_over_stem_with_hairline_gap_is_lifted():
    img = np.zeros((300, W), bool)
    img[10:60, 20:40] = True           # 上一个字（占 10–60）
    _zheng(img, 100)                    # 正，上横 100–102，缝在 103，竖笔 104–159
    tops = bar_glue_tops(img, 0, 300, P)
    # 切线落在横与竖之间（103/104）：该挪到横顶 100
    assert tops.get(103) == 100 and tops.get(104) == 100
    cuts = snap_bar_cuts([0.0, 103.0, 200.0], tops, P)
    assert cuts == [0.0, 100.0, 200.0]


def test_clean_gap_above_bar_not_touched():
    img = np.zeros((300, W), bool)
    img[10:60, 20:40] = True
    _zheng(img, 100)
    tops = bar_glue_tops(img, 0, 300, P)
    cuts = snap_bar_cuts([0.0, 80.0, 200.0], tops, P)      # 80 在横上方的干净缝里
    assert cuts == [0.0, 80.0, 200.0]


def test_yi_er_san_not_touched():
    # 「三」：三道横各厚 3，间隔 >2px，不粘连；每块下面没有字身
    img = np.zeros((300, W), bool)
    for y in (100, 125, 150):
        img[y:y + 3, 10:50] = True
    tops = bar_glue_tops(img, 0, 300, P)
    assert tops == {}
    img2 = np.zeros((300, W), bool)
    img2[100:103, 10:50] = True        # 「一」单独
    assert bar_glue_tops(img2, 0, 300, P) == {}


def test_prev_char_bottom_touching_next_char_not_bar_head():
    # 上一个字的字身直接粘着下一个字（块的头是大字身，不是细横）：不动
    img = np.zeros((300, W), bool)
    img[20:99, 25:35] = True           # 竖笔很长，头部不是宽横
    img[99:102, 10:50] = True
    img[103:150, 28:32] = True
    assert bar_glue_tops(img, 0, 300, P) == {}


def test_snap_keeps_min_height():
    # 上提后上一格不得矮于 0.4 周期：不动
    img = np.zeros((300, W), bool)
    _zheng(img, 20)
    tops = bar_glue_tops(img, 0, 300, P)
    assert snap_bar_cuts([0.0, 23.0, 200.0], tops, P) == [0.0, 23.0, 200.0]


def test_default_off_params():
    from open_guji_cv.steps.row_segment import RowSegmentParams
    p = RowSegmentParams()
    assert p.jiazhu_bar_glue == 0.0 and "jiazhu_bar_glue" not in p.model_dump()
    assert RowSegmentParams(jiazhu_bar_glue=1.0).model_dump().get("jiazhu_bar_glue") == 1.0


def test_bar_hugging_upper_char_bottom_not_lifted():
    # 八角书名框上缘贴着上一字的底笔（康熙 03:14:8:17a 类）：横顶之上 3–6 行有上字的笔画，不上提（会劈进上字）
    img = np.zeros((300, W), bool)
    img[10:60, 20:40] = True
    img[60:70, 10:50] = True            # 上字底部宽笔（占 60–69）
    _zheng(img, 74)                     # 「横」74–76，离上字底笔只隔 4 行
    assert bar_glue_tops(img, 0, 300, P) == {}


def test_block_top_far_above_real_bar_not_lifted():
    # 块顶是细斜角（如八角框斜角上端），真横笔在其下 12 行：切线上提会把中间的笔画带进下格，不动
    img = np.zeros((300, W), bool)
    img[10:60, 20:40] = True
    for i in range(12):
        img[100 + i, 10 + 2 * i:12 + 2 * i] = True      # 斜角，每行只有 2px 宽
    _zheng(img, 112)
    assert bar_glue_tops(img, 0, 300, P) == {}
