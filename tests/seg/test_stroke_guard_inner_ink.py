"""column_band.stroke_guard_inner_ink（缺省关）：窄条内侧紧挨字身、又不是贯通线的，是字的竖笔（引的丨），不当界行抹。

起因：全上古文（SGW）清界行抹笔 95 列看图 19 列真丢整条竖笔。构造图：右侧贴边界行（x=252）、与字身隔白缝的窄竖笔（x=214–234，占本横条 70% 行）、字身在内侧。
"""
import numpy as np

from open_guji_cv.seg.profile import column_text_band


def _slab():
    g = np.full((240, 255), 255, np.uint8)
    g[:, 252:255] = 0                       # 贴边界行
    g[20:190, 214:235] = 0                  # 与字身隔缝的窄竖笔
    g[:, 120:190] = np.where(np.arange(240)[:, None] % 3 == 0, 0, 255)   # 字身（内侧）
    return g


def _ctx(g):
    ctx = (g < 128).mean(axis=0)
    ctx[214:235] = 0.44                     # 上下横条里邻字笔画垫高到 0.44，高于 stroke_guard 0.35、低于贯通线
    return ctx


def test_default_erases_bar():
    g = _slab()
    left, right = column_text_band(g, stroke_guard=0.35, first_valley=True, bar_context=_ctx(g))
    assert right <= 214


def test_inner_ink_keeps_bar():
    g = _slab()
    left, right = column_text_band(g, stroke_guard=0.35, first_valley=True, guard_inner_ink=0.10, bar_context=_ctx(g))
    assert right >= 235


def test_through_line_still_erased():
    g = _slab()
    ctx = _ctx(g)
    ctx[214:235] = 0.9                      # 一路贯通的线：照抹
    left, right = column_text_band(g, stroke_guard=0.35, first_valley=True, guard_inner_ink=0.10, bar_context=ctx)
    assert right <= 214


def test_narrow_stub_not_protected():
    """宽 ≤ guard_narrow（11px）的窄条本来就按界行抹（列尾断开的界行残段），护笔不管：后汉书25 bench 页 8 列假阳。"""
    g = np.full((240, 255), 255, np.uint8)
    g[:, 252:255] = 0
    g[20:190, 220:226] = 0                  # 6px 宽的窄条，内侧紧挨字身
    g[:, 120:190] = np.where(np.arange(240)[:, None] % 3 == 0, 0, 255)
    ctx = (g < 128).mean(axis=0)
    ctx[220:226] = 0.44
    left, right = column_text_band(g, stroke_guard=0.35, first_valley=True, guard_inner_ink=0.10, bar_context=ctx)
    assert right <= 220
