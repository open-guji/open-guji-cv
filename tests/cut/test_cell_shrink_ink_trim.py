"""cell_shrink `ink_trim`（按字形条件浅修字框，CV2 2026-11-30）：判据 `ink_trim_box` 与开关不进 dump。"""
import numpy as np

from open_guji_cv.steps.cell_shrink import CellShrinkParams, InkTrimParams, ink_trim_box


def _box(h=40, w=30):
    return np.zeros((h, w), dtype=bool)


def test_margin_trimmed_only_where_edge_blank():
    ink = _box()
    ink[2:38, 2:28] = True                      # 四周各留 2px（TIGHT_MARGIN）
    assert ink_trim_box(ink, InkTrimParams(keep_px=0)) == (2, 2, 2, 2)
    ink[:, 0] = False
    ink[10:20, 0:2] = True                      # 左边笔画贴边：左边不收，其余照收
    assert ink_trim_box(ink, InkTrimParams(keep_px=0)) == (0, 2, 2, 2)


def test_max_px_and_keep_px():
    ink = _box()
    ink[5:35, 6:24] = True                      # 离边 5–6px：最多收 max_px
    assert ink_trim_box(ink, InkTrimParams(keep_px=0)) == (2, 2, 2, 2)
    assert ink_trim_box(ink, InkTrimParams(max_px=9, keep_px=1)) == (5, 4, 5, 4)


def test_speck_outside_body_trimmed_whole():
    ink = _box(60, 40)
    ink[10:50, 2:30] = True                     # 字身
    ink[1:3, 36:38] = True                      # 右上角孤立墨点 4px：整段收到字身
    # 上边、右边原本最外的墨是墨点：去掉后整段收到字身（上 10、右 10）；左、下照常最多 2px
    assert ink_trim_box(ink, InkTrimParams(keep_px=0)) == (2, 10, 10, 2)


def test_speck_off_and_small_char_kept():
    ink = _box(60, 40)
    ink[10:50, 2:30] = True
    ink[1:3, 36:38] = True
    assert ink_trim_box(ink, InkTrimParams(keep_px=0, speck_px=0)) == (2, 1, 2, 2)
    tiny = _box(20, 20)
    tiny[8:11, 8:12] = True                     # 整格只有一个小墨块：没有字身，不当墨点
    assert ink_trim_box(tiny, InkTrimParams(keep_px=0)) == (2, 2, 2, 2)


def test_off_by_default_not_in_dump():
    assert "ink_trim" not in CellShrinkParams(ink_trim=None).model_dump(context={"hash": True})   # 书层 null 关＝改缺省前指纹
    assert CellShrinkParams().ink_trim == InkTrimParams()                                 # 11-30 起缺省开
    off = CellShrinkParams(ink_trim=False)                                              # 书层写 false 关
    assert off.ink_trim is None and "ink_trim" not in off.model_dump(context={"hash": True})
    assert CellShrinkParams.model_validate(off.model_dump(mode="json")).ink_trim is None    # 普通 dump 写 false，重建仍关
    from open_guji_cv.core.book_config import merge
    lay = merge({"params": {"cell_shrink": {}}}, {"params": {"cell_shrink": {"ink_trim": False}}})
    assert CellShrinkParams(**lay["params"]["cell_shrink"]).ink_trim is None
    assert CellShrinkParams(ink_trim=InkTrimParams()).model_dump()["ink_trim"]["keep_px"] == 0


def test_keep2_keeps_margin_drops_speck():
    ink = _box(60, 40)
    ink[10:50, 2:30] = True
    ink[1:3, 36:38] = True                      # 右上角墨点
    assert ink_trim_box(ink, InkTrimParams(keep_px=2)) == (0, 8, 8, 2)   # keep_px 2 留边：墨点那两边收到离字身 2px；下边空 10px，照常最多收 2


def test_broken_stroke_tip_kept():
    ink = _box(60, 60)
    ink[10:50, 20:50] = True                    # 字身
    for k in range(12):                         # 左下一段斜笔尖（外接框是方的，但很细长）：不当墨点
        ink[38 + k, 16 - k] = True
    assert ink_trim_box(ink, InkTrimParams(keep_px=0))[0] == 2      # 笔尖贴着框边以内 5px：左边只收 max_px，不整段收到字身
    assert ink_trim_box(ink, InkTrimParams(keep_px=0, stroke_len=100))[0] > 2   # 不认笔尖时会当墨点整段收


def test_top_center_dot_kept_corner_dot_dropped():
    ink = _box(60, 40)
    ink[20:58, 2:38] = True                     # 字身
    ink[5:8, 19:22] = True                      # 字头居中的點（白、主）：留
    assert ink_trim_box(ink, InkTrimParams(keep_px=0))[1] == 2
    ink[5:8, 19:22] = False
    ink[5:8, 34:37] = True                      # 右上角的墨点：去掉，上边整段收到字身
    assert ink_trim_box(ink, InkTrimParams(keep_px=0))[1] == 20


def test_flat_glyph_keeps_short_side_margin():
    ink = _box(16, 100)
    ink[2:14, 2:98] = True                      # 「一」：墨高 12、宽 96
    assert ink_trim_box(ink, InkTrimParams(keep_px=0)) == (2, 0, 2, 0)          # 上下不收，免得高低于 seg_box_check 框线阈
    assert ink_trim_box(ink, InkTrimParams(keep_px=0, flat_ratio=0)) == (2, 2, 2, 2)
    tall = _box(100, 16)
    tall[2:98, 2:14] = True                     # 「丨」：左右不收
    assert ink_trim_box(tall, InkTrimParams(keep_px=0)) == (0, 2, 0, 2)


def test_flat_glyph_trims_speck_blank_keeping_margin():
    # 99:40:1:8b 「一」：18px 横画下方 51px 处有 12px 孤立墨点（R5-1）。
    # 去墨点后 flat_ratio 应保留 2px TIGHT_MARGIN，而非把下边收量清零留下整段空白。
    ink = _box(75, 83)
    ink[2:20, 0:80] = True                      # 横画：高 18、宽 80（ratio=0.225 < 0.25）
    ink[71:74, 35:39] = True                    # 底部 12px 圆墨点
    assert ink_trim_box(ink, InkTrimParams(keep_px=0)) == (0, 0, 2, 53)
    assert ink_trim_box(ink, InkTrimParams(keep_px=5)) == (0, 0, 0, 50)
    # 竖向扁条「丨」右侧带孤立墨点：对称处理
    tall = _box(83, 75)
    tall[0:80, 2:20] = True
    tall[35:39, 71:74] = True
    assert ink_trim_box(tall, InkTrimParams(keep_px=0)) == (0, 0, 53, 2)

