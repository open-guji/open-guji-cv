"""自由版式管线 keben_free（block_detect → column_trace → cell_cut）在合成页上的行为。

合成页：四周粗框＋一条分栏横线，上下两块各 10 列；每列「3 个大字 → 5 对双行小注 → 2 个大字」。
大字是 100 见方的「丰」形（中段有墨），小注是两个 42 见方的小字并排、中间留缝。
"""

from __future__ import annotations

import numpy as np
import pytest

import open_guji_cv.steps  # noqa: F401  —— 注册 Step
from tests.helpers import make_book, make_ctx, run_steps

W, H = 1600, 2800
FRAME = (100, 150, 1500, 2700)        # x0, y0, x1, y1（框线中心）
DIV_Y = 900
PITCH = 130


def _glyph(img, x0, y0, s, t=None):
    """s 见方的「丰」：三横一竖，横画之间留白（字内缝）。笔画粗约字身 1/8（刻本大字的
    横画比栏线粗得多；各列横画在合成页上齐平，太细会被当成一条浅栏线）。"""
    t = t or max(3, s // 8)
    for k in range(3):
        y = y0 + int((k + 0.5) * s / 3) - t // 2
        img[y:y + t, x0:x0 + s] = 20
    img[y0:y0 + s, x0 + s // 2 - t // 2:x0 + s // 2 + t // 2 + 1] = 20


def _column(img, xr, y0, y1):
    """一列（右沿 xr）：3 大字、5 对小注、2 大字，自上而下。返回 (大字数, 小注对数)。"""
    y = y0 + 20
    xb = xr - 15 - 100
    n_big = n_note = 0
    for _ in range(3):
        if y + 100 > y1:
            break
        _glyph(img, xb, y, 100); y += 115; n_big += 1
    for _ in range(5):
        if y + 42 > y1:
            break
        _glyph(img, xr - 15 - 42, y, 42)          # 右线
        _glyph(img, xr - 15 - 100, y, 42)         # 左线（中间留 16px 缝）
        y += 52; n_note += 1
    for _ in range(2):
        if y + 100 > y1:
            break
        _glyph(img, xb, y, 100); y += 115; n_big += 1
    return n_big, n_note


def synth_free_page():
    img = np.full((H, W), 225, np.uint8)
    x0, y0, x1, y1 = FRAME
    img[y0 - 8:y0 + 8, x0 - 8:x1 + 8] = 25
    img[y1 - 8:y1 + 8, x0 - 8:x1 + 8] = 25
    img[y0 - 8:y1 + 8, x0 - 8:x0 + 8] = 25
    img[y0 - 8:y1 + 8, x1 - 8:x1 + 8] = 25
    img[DIV_Y - 5:DIV_Y + 5, x0:x1] = 25
    expect = []
    for top, bot in ((y0 + 15, DIV_Y - 15), (DIV_Y + 15, y1 - 15)):
        for c in range(10):
            expect.append(_column(img, x1 - 20 - c * PITCH, top, bot))
    return img, expect


@pytest.fixture
def ran(tmp_path):
    img, expect = synth_free_page()
    ctx = make_ctx(tmp_path, make_book("tfree", pipeline="keben_free"), raw={1: img})
    out = run_steps(ctx, 1, ["block_detect", "column_trace", "cell_cut"])
    return ctx, out, expect


def test_blocks_split_by_divider(ran):
    _, out, _ = ran
    lb = out["layout_blocks"]
    assert lb.page_type == "body"
    assert [b.kind for b in lb.blocks] == ["text", "text"]
    # 读序：上块在前；分栏线在两块之间
    assert lb.blocks[0].box[3] <= DIV_Y + 2 and lb.blocks[1].box[1] >= DIV_Y - 2


def test_columns_found_without_rules(ran):
    _, out, _ = ran
    fc = out["free_columns"]
    assert [b.n for b in fc.blocks] == [10, 10]
    assert [c.col for c in fc.columns] == list(range(1, 21))
    # 第 1 列在最右：右上原点下它的右缝 x_tr 最小
    assert fc.columns[0].right[0] < fc.columns[1].right[0]


def test_cells_big_and_notes(ran):
    _, out, expect = ran
    cells = out["free_cells"].cells
    ok = 0
    for col, (n_big, n_note) in enumerate(expect, start=1):
        mine = [c for c in cells if c.col == col]
        kinds = [c.kind for c in mine]
        if (kinds.count("char") == n_big and kinds.count("jiazhu_a") == n_note
                and kinds.count("jiazhu_b") == n_note):
            ok += 1
    assert ok >= 18, f"逐列全对 {ok}/20"


def test_note_reading_order_right_line_first(ran):
    _, out, _ = ran
    col1 = [c for c in out["free_cells"].cells if c.col == 1]
    kinds = [c.kind for c in sorted(col1, key=lambda c: c.order)]
    a, b = kinds.index("jiazhu_a"), kinds.index("jiazhu_b")
    assert a < b


def test_hint_skip_and_cols(tmp_path):
    img, _ = synth_free_page()
    book = make_book("tfree", pipeline="keben_free",
                     layout_hints={"1": "skip", "2": {"cols": [9, None]}})
    ctx = make_ctx(tmp_path, book, raw={1: img, 2: img})
    out = run_steps(ctx, 1, ["block_detect", "column_trace", "cell_cut"])
    assert out["layout_blocks"].page_type == "skip"
    assert out["free_cells"].cells == []
    out = run_steps(ctx, 2, ["block_detect", "column_trace"])
    assert [b.n for b in out["free_columns"].blocks] == [9, 10]
    assert out["free_columns"].blocks[0].n_source == "hint"


def test_hint_manual_box(tmp_path):
    img, _ = synth_free_page()
    x0, y0, x1, _ = FRAME
    book = make_book("tfree", pipeline="keben_free",
                     layout_hints={"1": {"blocks": [{"box": [x0 + 10, y0 + 10, x1 - 10, DIV_Y - 10], "cols": 10}]}})
    ctx = make_ctx(tmp_path, book, raw={1: img})
    out = run_steps(ctx, 1, ["block_detect", "column_trace"])
    assert [b.source for b in out["layout_blocks"].blocks] == ["hint"]
    assert [b.n for b in out["free_columns"].blocks] == [10]


def test_pitch_hint_grid_skips_banxin(tmp_path):
    """书脊一侧（奇数页在左）有浅版心线和几个小字：等宽网格只盖正文 10 列，版心裁出块外。"""
    img, _ = synth_free_page()
    x0, y0, x1, y1 = FRAME
    img[y0:y1, x0 + 55:x0 + 57] = 170                 # 浅：过不了墨阈，只有细竖线图看得见
    for y in (300, 1200, 2000):
        _glyph(img, x0 + 15, y, 30)                   # 版心里的书名、页码
    book = make_book("tfree", pipeline="keben_free", layout_hints={"1-3": {"pitch": 130}},
                     params={"block_detect": {"banxin": "odd_left"}})
    ctx = make_ctx(tmp_path, book, raw={1: img})
    out = run_steps(ctx, 1, ["block_detect", "column_trace"])
    lb, fc = out["layout_blocks"], out["free_columns"]
    assert lb.spine == "left" and lb.banxin is not None
    assert all(b.pitch_hint == 130 for b in lb.blocks)
    assert [b.n for b in fc.blocks] == [10, 10]
    assert {b.n_source for b in fc.blocks} == {"grid"}
    # 每列左右缝夹住该列的字（列 c 的右沿 x1-20-c·PITCH，字在其左 15–115px）
    for c in fc.columns:
        k = (c.col - 1) % 10
        xr_tl = x1 - 20 - k * PITCH
        r_tl = W - 1 - np.median(c.right)
        l_tl = W - 1 - np.median(c.left)
        assert r_tl >= xr_tl - 15 and l_tl <= xr_tl - 115


def test_split_hint_without_rule(tmp_path):
    """分栏没有线：人标大约 y，吸到两栏之间最空的那一行。"""
    img, _ = synth_free_page()
    x0, _, x1, _ = FRAME
    img[DIV_Y - 5:DIV_Y + 5, x0:x1] = 225              # 抹掉分栏线
    book = make_book("tfree", pipeline="keben_free", layout_hints={"1": {"splits": [DIV_Y + 30]}})
    ctx = make_ctx(tmp_path, book, raw={1: img})
    lb = run_steps(ctx, 1, ["block_detect"])["layout_blocks"]
    assert len(lb.blocks) == 2
    assert abs(lb.blocks[0].box[3] - DIV_Y) < 40 and abs(lb.blocks[1].box[1] - DIV_Y) < 40


def test_hints_merge_range_then_page():
    from open_guji_cv.utils.layout_hints import parse_layout_hints
    h = parse_layout_hints({"9": {"cols": [12, None]}, "5-20": {"pitch": 115}, "35-40": {"pitch": [None, 143]}})
    assert h[9].cols_for(0) == 12 and h[9].pitch_for(0) == 115 and h[10].cols_for(0) is None
    assert h[36].pitch_for(0) is None and h[36].pitch_for(1) == 143


def test_parse_hints_rejects_bad_shape():
    from open_guji_cv.utils.layout_hints import parse_layout_hints
    with pytest.raises(ValueError):
        parse_layout_hints({"3": {"type": "picture"}})
    with pytest.raises(ValueError):
        parse_layout_hints({"3": {"blocks": [{"box": [1, 2, 3, 4]}, {"cols": 3}]}})
    h = parse_layout_hints({"5-7": "skip", "9": {"cols": 12}})
    assert sorted(h) == [5, 6, 7, 9] and h[6].type == "skip" and h[9].cols_for(1) == 12


def test_pipeline_selected_by_book_field():
    from open_guji_cv.core.pipeline import default_pipeline_id
    assert default_pipeline_id(make_book("x", pipeline="keben_free")) == "guji_default@free"
    assert default_pipeline_id(make_book("x", layout="free")) == "guji_default@free"
    assert default_pipeline_id(make_book("x")) == "guji_default@grid"


def _mixed_page():
    """混排（游学鳌头 15b 那种）：下栏右两列一路到底，左边八列再分三层。左边两条横线只盖住下栏宽的约八成。"""
    img, _ = synth_free_page()
    x0, y0, x1, y1 = FRAME
    xv = x1 - 20 - 2 * PITCH + 5                      # 第 2、3 列之间（右两列在右）
    img[DIV_Y + 5:y1, xv - 2:xv + 2] = 25
    ys = (DIV_Y + (y1 - DIV_Y) // 3, DIV_Y + 2 * (y1 - DIV_Y) // 3)
    for y in ys:
        img[y - 2:y + 2, x0:xv] = 25
    return img, xv, ys


def _tl_boxes(lb):
    boxes = [tuple(W - 1 - v if i in (0, 2) else v for i, v in enumerate(b.box)) for b in lb.blocks]
    return [(min(b[0], b[2]), b[1], max(b[0], b[2]), b[3]) for b in boxes]    # 换回左上原点


def test_partial_line_does_not_split_without_hint(tmp_path):
    """没人标时只切首尾贯穿的线：混排页左边的半截横线（约八成宽）不切，免得整栏读序乱。"""
    img, _, _ = _mixed_page()
    ctx = make_ctx(tmp_path, make_book("tfree", pipeline="keben_free"), raw={1: img})
    tl = _tl_boxes(run_steps(ctx, 1, ["block_detect"])["layout_blocks"])
    assert len(tl) == 2 and abs(tl[0][3] - DIV_Y) <= 2 and abs(tl[1][1] - DIV_Y) <= 2, tl


def test_tree_hint_splits_mixed_layout(tmp_path):
    """人标版面树：上下 1:2，下栏右 2 列、左 8 列，左边均分 3 层。人给的是约数，切位吸到线上。"""
    img, xv, ys = _mixed_page()
    tree = {"h": [1, 2], "parts": [{"cols": 10}, {"v": [2, 8], "parts": [{"cols": 2}, {"h": 3, "cols": 8}]}]}
    book = make_book("tfree", pipeline="keben_free", layout_hints={"1": {"tree": tree}})
    ctx = make_ctx(tmp_path, book, raw={1: img})
    lb = run_steps(ctx, 1, ["block_detect"])["layout_blocks"]
    tl = _tl_boxes(lb)
    assert len(tl) == 5, tl
    top, right, *left = tl
    assert abs(top[3] - DIV_Y) <= 2 and abs(right[1] - DIV_Y) <= 2 and right[0] > xv - 20            # 上栏；下栏右两列
    assert all(b[2] < xv for b in left)                                  # 左边三层，自上而下
    assert all(abs(left[i][3] - ys[i]) <= 2 and abs(left[i + 1][1] - ys[i]) <= 2 for i in (0, 1))
    assert abs(top[3] - DIV_Y) < 20 and abs(left[0][3] - ys[0]) < 20    # 吸到线上，不是按比例的位置
    assert [b.cols_hint for b in lb.blocks] == [10, 2, 8, 8, 8]


def test_tree_hint_rejects_bad_shape():
    from open_guji_cv.utils.layout_hints import parse_layout_hints
    with pytest.raises(ValueError):
        parse_layout_hints({"3": {"tree": {"h": 2, "v": 2}}})
    with pytest.raises(ValueError):
        parse_layout_hints({"3": {"tree": {"h": 2, "parts": [{}, {}, {}]}}})


def _ruled_page():
    """有界栏但不规律的正文（游学鳌头 99–102 下栏那种）：列宽不齐（右边标题列窄），竖界栏浅、有断口，
    每列各自的横界栏高低错开；每段一个大字。最左一列下半空着，有一截没够到列宽一半的横栏残段。"""
    img = np.full((H, W), 225, np.uint8)
    x0, y0, x1, y1 = FRAME
    for a, b in ((y0 - 8, y0 + 8), (y1 - 8, y1 + 8)):
        img[a:b, x0 - 8:x1 + 8] = 25
    img[y0 - 8:y1 + 8, x0 - 8:x0 + 8] = 25
    img[y0 - 8:y1 + 8, x1 - 8:x1 + 8] = 25
    widths = [100, 160, 150, 165, 155, 160, 155, 150]           # 自右而左；最左一列铺到块边（约 185）
    edges = [x1 - 10]
    for w in widths:
        edges.append(edges[-1] - w)
    edges.append(x0 + 10)
    for x in edges[1:-1]:                                         # 浅竖界栏，木版磨损处断开
        for y in range(y0, y1, 70):
            img[y:y + 60, x - 1:x + 2] = 140
    cols = []
    for i, (xr, xl) in enumerate(zip(edges[:-1], edges[1:])):
        ys = [y0]
        step = 230 + 20 * (i % 3)
        y = y0 + 40 + 15 * (i % 4)
        while y + step < y1 - 40:
            y += step
            ys.append(y)
        ys.append(y1)
        if i == len(edges) - 2:
            ys = ys[:4] + [y1]                                    # 最左列下半整格空着
            img[ys[3] + 120:ys[3] + 123, xl + 10:xl + 60] = 140   # 半截横栏残段（不到列宽一半）
        for a in ys[1:-1]:
            img[a - 1:a + 2, xl + 2:xr - 1] = 140                 # 浅横界栏
        for a, b in zip(ys[:-1], ys[1:]):
            if b < ys[-1] or i < len(edges) - 2:
                s = min(110, xr - xl - 30, b - a - 40)
                _glyph(img, (xl + xr) // 2 - s // 2, (a + b) // 2 - s // 2, s, t=12)   # 笔画比界栏粗
        cols.append((xr, xl, ys[1:-1]))
    return img, cols


def test_ruled_block_columns_follow_rules_and_break_at_hrules(tmp_path):
    """ruled：列宽不硬求一致（标题列窄也成一列），每列在横界栏处断开，字框不跨界栏、界栏残段不当字。"""
    img, cols = _ruled_page()
    x0, y0, x1, y1 = FRAME
    book = make_book("tfree", pipeline="keben_free",
                     layout_hints={"1": {"blocks": [{"box": [x0 + 10, y0 + 10, x1 - 10, y1 - 10],
                                                     "ruled": True, "pitch": 150}]}})
    ctx = make_ctx(tmp_path, book, raw={1: img})
    out = run_steps(ctx, 1, ["block_detect", "column_trace", "cell_cut"])
    fc = out["free_columns"]
    assert [b.n_source for b in fc.blocks] == ["ruled"]
    assert len(fc.columns) == len(cols)
    for c, (xr, xl, ys) in zip(fc.columns, cols):
        r_tl, l_tl = W - 1 - np.median(c.right), W - 1 - np.median(c.left)
        # 内部列界落在竖界栏上（最外两条是块边，网格两端可浮到墨边）
        assert (xr == x1 - 10 or abs(r_tl - xr) < 25) and (xl == x0 + 10 or abs(l_tl - xl) < 25), (c.col, r_tl, l_tl)
        assert len(c.breaks) == len(ys) and all(abs(a - b) < 6 for a, b in zip(c.breaks, ys)), (c.col, c.breaks, ys)
    cells = out["free_cells"].cells
    for c in fc.columns:
        mine = [k for k in cells if k.col == c.col]
        full = len(c.breaks) + (0 if c.col == len(cols) else 1)              # 最左列最后一段空着
        assert {k.rule_seg for k in mine} == set(range(1, full + 1)), c.col     # 每段有字，空处不出框（残段不当字）
        for k in mine:
            assert not any(k.box[1] < y < k.box[3] for y in c.breaks)        # 字框不跨界栏
            assert k.rule_seg >= 1


def test_ruled_flag_in_hints():
    from open_guji_cv.utils.layout_hints import parse_layout_hints
    h = parse_layout_hints({"99": {"blocks": [{"kind": "skip"}, {"ruled": True, "pitch": 150}]}})
    assert h[99].kind_for(1) == "text" and h[99].ruled_for(1) and not h[99].ruled_for(0)
    with pytest.raises(ValueError):
        parse_layout_hints({"99": {"blocks": [{"kind": "table"}]}})


def test_align_blocks_share_grid_and_ends_hug_block(tmp_path):
    """人标 align 同组的上下两块共用一套列线；网格两端就是块边（不留窄条）。"""
    img, _ = synth_free_page()
    book = make_book("tfree", pipeline="keben_free",
                     layout_hints={"1": {"pitch": 130, "cols": 10, "align": [[1, 2]]}})
    ctx = make_ctx(tmp_path, book, raw={1: img})
    out = run_steps(ctx, 1, ["block_detect", "column_trace"])
    lb, fc = out["layout_blocks"], out["free_columns"]
    assert [b.align for b in lb.blocks] == [1, 1]
    assert [b.n_source for b in fc.blocks] == ["align", "align"]
    top = [c for c in fc.columns if c.block == 1]
    bot = [c for c in fc.columns if c.block == 2]
    for a, b in zip(top, bot):
        assert abs(a.right[-1] - b.right[0]) <= 1 and abs(a.left[-1] - b.left[0]) <= 1
    for blk, cols in ((lb.blocks[0], top), (lb.blocks[1], bot)):
        x0, _, x1, _ = blk.box                       # 右上原点：x0 是右沿
        assert abs(cols[0].right[0] - x0) <= 1 and abs(cols[-1].left[0] - x1) <= 1


def test_align_in_hints():
    from open_guji_cv.utils.layout_hints import parse_layout_hints
    h = parse_layout_hints({"10-16": {"align": [[1, 2, 3]]}, "15-16": {"align": [[2, 3]]}})
    assert h[10].align_for(0) == 1 and h[15].align_for(0) is None and h[15].align_for(2) == 1
    with pytest.raises(ValueError):
        parse_layout_hints({"9": {"align": [1, 3]}})


def test_gap_terms_box_counts_as_crossed():
    """竖线落进标题框里（框和框里的字之间是空白）也算劈开了框；列间空白正中离墨块最远。"""
    from open_guji_cv.impl.free.free_columns import gap_terms
    body = np.zeros((300, 200), bool)
    body[50:250, 20:40] = True                     # 一列字（墨块）
    body[40:260, 100:102] = body[40:260, 178:180] = True   # 框的左右边
    body[40:42, 100:180] = body[258:260, 100:180] = True   # 框的上下边
    body[80:200, 130:150] = True                   # 框里的字
    cross, near = gap_terms(body, cap=20)
    assert cross[115] >= 1 and cross[70] == 0       # 框里空白劈框；字列与框之间是真空白
    assert near[70] > near[95] and near[70] == 1.0


def test_snap_frame_edges_to_inner_edge_of_frame_band():
    """粗框线／双线框：框线位置吸到墨带内沿，块从内沿起，不留空白；没找到的边不动。"""
    from open_guji_cv.impl.free.free_blocks import Frame, snap_frame_edges
    ink = np.zeros((400, 300), bool)
    ink[50:62, 30:270] = True                      # 上边粗框线 50–61
    ink[50:350, 30:42] = True                      # 左边粗框线 30–41
    ink[50:350, 258:270] = True                    # 右边
    fr = snap_frame_edges(ink, Frame(top=52.0, bottom=380.0, left=33.0, right=262.0,
                                     found={"top": True, "bottom": False, "left": True, "right": True}))
    assert fr.top == 62 and fr.left == 42 and fr.right == 257
    assert fr.bottom == 380.0                      # 没找到的边留兜底值
    fr = snap_frame_edges(ink, Frame(top=80.0, bottom=380.0, left=60.0, right=240.0,
                                     found={"top": True, "bottom": False, "left": True, "right": True}))
    assert fr.top == 62 and fr.left == 42 and fr.right == 257   # 认在框里面：往外找到墨带


def test_join_segments_bent_frame_line():
    """框线中段弯一下，两段各自票数不够：首尾相接的连成一条、票数相加；双线（相距远）不连。"""
    from open_guji_cv.impl.free.free_blocks import Rule, join_segments
    a = Rule("h", 303.0, -0.039, 790, 1380, 3)
    b = Rule("h", 292.0, -0.019, 200, 789, 3)
    c = Rule("h", 300.0, 0.0, 200, 1380, 5)         # 平行的另一条
    out = join_segments([a, b, c])
    assert len(out) == 2
    j = next(r for r in out if r.n_strips == 6)
    assert j.lo == 200 and j.hi == 1380 and abs(j.at(800) - 272) < 10


def test_rectify_straightens_slanted_frame():
    """框斜了（透视、倾斜）：沿框量内沿拟曲线、拉正后框线变成竖直／水平，矩形在原框的平均位置。"""
    import cv2

    from open_guji_cv.impl.free.free_blocks import Frame
    from open_guji_cv.impl.free.free_rectify import fit_frame_curves, make_warp, rectify_gray
    H, W = 900, 700
    img = np.full((H, W), 230, np.uint8)
    quad = np.array([[100, 120], [600, 100], [620, 820], [90, 800]], np.int32)   # 左上、右上、右下、左下
    cv2.polylines(img, [quad], True, 20, 10)
    ink = img < 128
    fr = Frame(top=110.0, bottom=810.0, left=95.0, right=610.0,
               found={"top": True, "bottom": True, "left": True, "right": True})
    curves = fit_frame_curves(ink, fr, fr.found)
    assert curves is not None
    warp = make_warp(curves, fr, (W, H))
    out = rectify_gray(img, warp) < 128
    x0, y0, x1, y1 = (int(round(v)) for v in warp["rect"])
    # 拉正后：左右框线的墨贴在矩形外侧一条竖带里，上下框线在一条横带里
    for y in (y0 + 50, (y0 + y1) // 2, y1 - 50):
        assert out[y, x0 - 6:x0].any() and not out[y, x0 + 3:x0 + 40].any()
        assert out[y, x1:x1 + 6].any() and not out[y, x1 - 40:x1 - 3].any()
    for x in (x0 + 50, (x0 + x1) // 2, x1 - 50):
        assert out[y0 - 6:y0, x].any() and not out[y0 + 3:y0 + 40, x].any()


def test_rectify_straightens_slanted_split_line():
    """框是正的，框里的分栏横线是斜的、断断续续：量出来一起拉正，拉正后在一条水平带里。"""
    import cv2

    from open_guji_cv.impl.free.free_blocks import Frame
    from open_guji_cv.impl.free.free_rectify import fit_frame_curves, make_warp, rectify_gray, trace_hline
    H, W = 900, 700
    img = np.full((H, W), 230, np.uint8)
    cv2.rectangle(img, (100, 100), (600, 800), 20, 10)
    for x in range(110, 590, 40):                      # 断线：左高右低差 24px，每段 28px 长
        cv2.line(img, (x, 440 + (x - 100) * 24 // 500), (x + 28, 440 + (x + 28 - 100) * 24 // 500), 20, 3)
    ink = img < 128
    fr = Frame(top=105.0, bottom=795.0, left=105.0, right=595.0,
               found={"top": True, "bottom": True, "left": True, "right": True})
    mid = trace_hline(ink.astype(np.float32), 450, 120, 580)
    assert mid is not None
    warp = make_warp(fit_frame_curves(ink, fr, fr.found), fr, (W, H), [mid])
    assert len(warp["mids"]) == 1
    yy = int(round(warp["mids"][0]["y"]))
    out = rectify_gray(img, warp) < 128
    rows = [np.flatnonzero(out[yy - 20:yy + 21, x]) for x in (130, 330, 530)]
    assert all(len(r) for r in rows)
    assert max(r.mean() for r in rows) - min(r.mean() for r in rows) <= 3


def test_seam_cost_keeps_off_strokes_and_ignores_specks():
    """走缝代价：笔画 1，笔画旁 halo 内有代价，界栏的小点便宜——窄缝里缝离字留空、走过小点。"""
    from open_guji_cv.impl.free.free_columns import min_ink_seam, seam_cost
    ink = np.zeros((120, 60), bool)
    ink[:, 10:24] = True                              # 左边一列字（简化成墨条）
    ink[:, 40:54] = True                              # 右边一列字
    for y in range(0, 120, 12):                       # 缝正中一串界栏小点
        ink[y:y + 3, 31:33] = True
    c = seam_cost(ink)
    assert c[5, 31] < 0.5 and c[5, 25] > 0 and c[5, 32] < 1
    x = min_ink_seam(c, np.full(120, 25.0), 6)        # 从贴着左列的位置出发
    assert np.all((x >= 28) & (x <= 35))              # 离两边字都 ≥ halo（4px），可以走过小点


def test_grid_seams_follow_dashed_rules():
    """虚线界栏（一段段短划）：认成界栏，切线顺着界栏走（不在列间空白正中）。"""
    from open_guji_cv.impl.free.free_blocks import thin_vlines
    from open_guji_cv.impl.free.free_columns import grid_columns
    h, w, pitch = 800, 600, 100
    img = np.full((h, w), 230, np.uint8)
    for k in range(6):                                # 每列字偏右：列间空白正中离界栏 ~12px
        x0 = k * pitch + 30
        for y in range(20, h - 60, 70):
            _glyph(img, x0, y, 50)
    rules = [100, 200, 300, 400, 500]
    for x in rules:
        for y in range(0, h, 20):                     # 12px 短划、8px 断口
            img[y:y + 12, x - 1:x + 2] = 40
    ink = img < 128
    lines = thin_vlines(img, 51, length=11, bridge=41)
    bc = grid_columns(ink, lines, pitch=pitch, n=6, fixed_ends=True, cross=1.0, center=0.5,
                      rule_min=0.65, snap=0.15)
    cuts = sorted(int(np.median(c.left)) for c in bc.columns)[1:]
    assert all(abs(c - r) <= 3 for c, r in zip(cuts, rules))


def test_grid_seams_follow_slanted_dashed_rules():
    """各条界栏斜得不一样（扫描拉伸不匀）：逐条顺着线找，切线贴在各自的界栏上。"""
    from open_guji_cv.impl.free.free_blocks import thin_vlines
    from open_guji_cv.impl.free.free_columns import grid_columns
    h, w, pitch = 900, 600, 100
    img = np.full((h, w), 230, np.uint8)
    slopes = [0.0, 0.02, -0.02, 0.03, -0.01]          # 每条界栏自己的斜率（dx/dy）
    rules = [100, 200, 300, 400, 500]
    for k in range(6):
        for y in range(20, h - 60, 70):
            _glyph(img, k * pitch + 25 + int(slopes[min(k, 4)] * (y - h / 2) * 0), y, 45)
    for x, sl in zip(rules, slopes):
        for y in range(0, h, 20):
            xx = int(round(x + sl * (y - h / 2)))
            img[y:y + 12, xx - 1:xx + 2] = 40
    ink = img < 128
    lines = thin_vlines(img, 51, length=11, bridge=41)
    bc = grid_columns(ink, lines, pitch=pitch, n=6, fixed_ends=True, cross=3.0, center=0.5, rule_min=0.65)
    seams = sorted((c.left for c in bc.columns), key=lambda a: float(np.median(a)))[1:]
    for sm, x, sl in zip(seams, rules, slopes):
        for y in (60, h // 2, h - 60):
            assert abs(sm[y] - (x + sl * (y - h / 2))) <= 4


def test_trace_side_thin_frame_line_does_not_look_inward():
    """量到的框线本身是细线：不再往里找「细内框」——往里是字（p32 左框）。"""
    from open_guji_cv.impl.free.free_rectify import _bands
    prof = np.zeros(200)
    prof[50:54] = 1.0                                 # 细框线
    prof[70:78] = 1.0                                 # 往里 16px 处字的竖画
    e1, e2 = _bands(prof, 52, 1, 0.5, 30, 45, 12)
    assert e1 == 54 and e2 is None
    prof[30:54] = 1.0                                 # 粗外框 + 往里的细线：取细线
    prof[70:78] = 0.0
    prof[62:65] = 1.0
    e1, e2 = _bands(prof, 40, 1, 0.5, 30, 45, 12)
    assert e1 == 54 and e2 == 65


def _col_img(items, wc=130, h=900):
    """列图（True＝墨）：items 是 (x0, y0, 字身) 的「丰」。"""
    img = np.full((h, wc), 225, np.uint8)
    for x0, y0, s in items:
        _glyph(img, x0, y0, s, t=max(3, s // 8))
    return img < 128


def test_segment_mixed_finds_big_between_notes():
    from open_guji_cv.impl.free.free_cells import segment_mixed
    items = [(20, 20, 90)]                                     # 居中大字（宽 0.69 列宽：过 wmin 0.5、不被当正文列）
    items += [(x, y, 40) for y in (130, 180) for x in (80, 15)]  # 两对小注（右、左）
    items += [(20, 240, 90)]
    kinds = [c.kind for c in segment_mixed(_col_img(items))]
    assert kinds == ["char", "jiazhu_a", "jiazhu_a", "jiazhu_b", "jiazhu_b", "char"]


def test_segment_ocr_uses_lines_for_offset_big_and_counts():
    """大字偏右、不居中（规则认不出），识别行给了大字行和两条并排小注行，按行定区、按字数切。"""
    from open_guji_cv.impl.free.free_cells import segment_ocr
    items = [(62, 20 + 70 * k, 60) for k in range(3)]             # 三个偏右的大字
    items += [(x, 240 + 50 * k, 40) for k in range(3) for x in (82, 12)]  # 三对小注
    lines = [(40, 15, 128, 225, "甲乙丙", 0.95),
             (75, 235, 128, 390, "子丑寅", 0.9), (5, 235, 58, 390, "卯辰巳", 0.9)]
    cells = segment_ocr(_col_img(items), lines)
    assert [c.kind for c in cells] == ["char"] * 3 + ["jiazhu_a"] * 3 + ["jiazhu_b"] * 3
    assert all(c.y1 - c.y0 < 70 for c in cells)


def test_segment_ocr_horizontal_pair_and_missed_ink_fall_back_to_rules():
    """一对小注被横着读成「右左」一行 → 小注区；识别漏掉的大字留给规则。"""
    from open_guji_cv.impl.free.free_cells import segment_ocr
    items = [(82, 20, 40), (12, 20, 40), (20, 120, 90)]
    cells = segment_ocr(_col_img(items), [(8, 15, 126, 64, "右左", 0.95)])
    assert [c.kind for c in cells] == ["jiazhu_a", "jiazhu_b", "char"]


def test_tree_label_by_level():
    from open_guji_cv.impl.free.free_blocks import tree_label
    assert [tree_label(p) for p in [(0, 0), (0, 1), (1,), (2, 1, 0)]] == ["1a", "1b", "2", "3b1"]


def test_fmt_hint_parsed_and_checked():
    from open_guji_cv.utils.layout_hints import parse_layout_hints as parse_hints
    h = parse_hints({10: {"blocks": [{"cols": 24, "fmt": "plain"}, {}]}})[10]
    assert h.fmt_for(0) == "plain" and h.fmt_for(1) is None
    with pytest.raises(ValueError):
        parse_hints({10: {"blocks": [{"fmt": "notes"}]}})
    with pytest.raises(ValueError):
        parse_hints({9: {"tree": {"v": 2, "parts": [{"fmt": "x"}, {}]}}})


def test_segment_plain_uses_hinted_char_height():
    """标题列：字比列宽小，按块里识别出的字高切，不按列宽并成一个框。"""
    from open_guji_cv.impl.free.free_cells import segment_plain
    img = _col_img([(30, 10, 64), (30, 80, 64)], wc=130, h=200)
    assert len(segment_plain(img, col_w=120)) == 1
    assert [c.kind for c in segment_plain(img, col_w=120, em_hint=66)] == ["char", "char"]


def test_segment_mixed_text_column_and_2x2_note_block_are_not_heads():
    """单行正文列（字与字头一般大，一条线）不认大字头；两线各两字粘成的 2×2 小注块中央有纵向空带，也不是一字。"""
    from open_guji_cv.impl.free.free_cells import segment_mixed
    text = [(35, 20 + 70 * k, 60) for k in range(8)]           # 一列 8 个单行正文字，宽 0.46 列宽
    assert all(c.kind != "char" for c in segment_mixed(_col_img(text)))
    u = np.zeros((300, 130), bool)                              # 两条竖线（两线小注）顶上粘连：2×2 小注块的样子，宽 0.73 列宽（走拼字路径）
    u[40:140, 4:40] = True
    u[40:140, 64:99] = True
    u[40:44, 4:99] = True
    assert not [c for c in segment_mixed(u) if c.kind == "char"]


def test_flat_fix_flags_frame_top_line_and_merges_split_strokes():
    """小注线上的扁条：紧贴下一个正常字上方＝书名框顶边线，标 flat；下一格也是扁的、合起来不超一字＝「三」被切开的笔画，并。"""
    from open_guji_cv.impl.free.free_cells import MixedParams, _flat_fix
    prm = MixedParams(flat_fix=True)
    em = 90.0
    assert _flat_fix([(10, 25), (28, 118), (140, 230)], em, prm) == [(10, 25, True), (28, 118, False), (140, 230, False)]
    assert _flat_fix([(168, 188), (192, 238)], em, prm) == [(168, 238, False)]                    # 一横＋二横 → 三
    assert _flat_fix([(10, 25), (70, 160)], em, prm) == [(10, 25, False), (70, 160, False)]       # 离得远是独立的「一」，不动


def test_end_lines_flags_wide_flat_first_and_last_cells_only():
    """小注线首／尾格又宽又扁（≥0.45 列宽、高≤0.55 字身）＝版框顶／底线，标 flat；窄的真「一」、中间的格不动。"""
    from open_guji_cv.impl.free.free_cells import MixedParams, _end_lines
    img = np.zeros((300, 242), bool)
    img[5:15, 40:160] = True          # 顶线：宽 120 > 0.45*242
    img[100:110, 70:150] = True       # 中间的一横（宽 80，也不是首尾）
    img[250:260, 70:150] = True       # 尾部真「一」宽 80 < 109
    segs = [(0, 20, False), (95, 115, False), (245, 265, False)]
    got = _end_lines(segs, img, 90.0, 242, MixedParams(end_line_w=0.45))
    assert [s[2] for s in got] == [True, False, False]


def test_pitch_ac_finds_char_pitch_when_ink_width_overestimates():
    """em_ac：行墨量自相关的峰＝字距（墨宽×1.08 估偏大时纠回）；线太短或无周期时退回原估计。"""
    import numpy as np
    from open_guji_cv.impl.free.free_cells import MixedParams, _pitch_ac
    prof = np.zeros(1200)
    for k in range(10):
        prof[k * 110 + 5:k * 110 + 95] = 40 + (k % 3) * 5
    prm = MixedParams(em_ac=True)
    assert abs(_pitch_ac(prof, 130.0, prm) - 110) <= 3
    assert _pitch_ac(prof[:250], 130.0, prm) == 130.0                      # 不到 3 字
    assert _pitch_ac(np.ones(1200), 130.0, prm) == 130.0                   # 无周期


def test_seam_note_block_tells_two_line_note_block_from_a_big_head():
    """seam_vr：中缝很空、区又高（≥ seam_hw × 列宽）＝两线 2×2/2×3 小注块；单个大字（中缝有墨）不是。"""
    import numpy as np
    from open_guji_cv.impl.free.free_cells import MixedParams, _seam_note_block
    prm = MixedParams(seam_vr=0.22)
    wc = 240
    block = np.zeros((330, wc), bool)
    for y0 in (10, 120, 230):                       # 两线各 3 字，中缝 100–140 空
        block[y0:y0 + 90, 20:100] = True
        block[y0:y0 + 90, 140:220] = True
    assert _seam_note_block(block, prm)
    head = np.zeros((330, wc), bool)
    head[10:320, 30:210] = True                     # 一整块大墨团：中缝有墨
    assert not _seam_note_block(head, prm)
    assert not _seam_note_block(block[:150], prm)   # 太矮（< 1.1 列宽）不判


def test_snap_cuts_to_gaps_moves_inner_cuts_into_the_emptiest_gap():
    """grid_snap_gap：内部切线挪到 ± reach 列距内最空的缝；两端不动；挪不了（会挤到邻线 0.75 列距内）就不动。"""
    import numpy as np
    from open_guji_cv.impl.free.free_columns import _snap_cuts_to_gaps
    prof = np.ones(1000) * 10.0
    prof[290:310] = 0.0                        # x=300 一条空缝
    prof[590:610] = 0.0
    got = _snap_cuts_to_gaps(prof, [0, 330, 640, 999], 300.0, 0.2)
    assert got[0] == 0 and got[-1] == 999
    assert abs(got[1] - 300) <= 12 and abs(got[2] - 600) <= 45     # 640 超出 0.2×300=60 内的缝 600，取到缝内


def test_column_trace_grid_snap_gap_only_in_dump_when_set():
    """缺省关时 params dump 里没有 grid_snap_gap（params_hash 与加字段之前逐位相同，column_trace 不白过期）；给了值才进 dump。"""
    from open_guji_cv.steps.column_trace import ColumnTraceParams
    assert "grid_snap_gap" not in ColumnTraceParams().model_dump()
    assert ColumnTraceParams(grid_snap_gap=0.2).model_dump()["grid_snap_gap"] == 0.2


def test_grp_done_keeps_a_complete_head_from_swallowing_neighbouring_note_chars():
    """整字大的头（近方、宽高 ≥ 0.7 列宽）紧挨上下小注字（间隙 ≤ 0.06 列宽）：缺省照旧拼成一块（外框含小字），
    grp_done 开了头只认头自己；小字不挡着的头照旧认。"""
    from open_guji_cv.impl.free.free_cells import MixedParams, big_spans
    wc = 250
    img = np.zeros((600, wc), np.uint8)
    img[300:500, 10:240] = 1                      # 头：230×200
    img[250:290, 80:170] = 1                      # 上方小字（40 高，间隙 10）
    img[510:550, 80:170] = 1                      # 下方小字
    old = big_spans(img, MixedParams())
    assert len(old) == 1 and old[0][1] - old[0][0] >= 300          # 笔画连块外扩 1px，下同
    new = big_spans(img, MixedParams(grp_done=0.7))
    assert len(new) == 1 and 200 <= new[0][1] - new[0][0] <= 204 and new[0][0] >= 297
    lone = np.zeros((600, wc), np.uint8)
    lone[300:500, 10:240] = 1
    assert big_spans(lone, MixedParams(grp_done=0.7)) == big_spans(lone, MixedParams())


def test_grp_done_off_is_not_in_the_params_dump():
    from open_guji_cv.steps.cell_cut import CellCutParams
    assert "grp_done" not in CellCutParams().model_dump()
    assert CellCutParams(grp_done=0.7).model_dump()["grp_done"] == 0.7


def test_ocr_ruled_off_is_not_in_the_params_dump():
    from open_guji_cv.steps.cell_cut import CellCutParams
    assert "ocr_ruled" not in CellCutParams().model_dump()
    assert CellCutParams(ocr_ruled=True).model_dump()["ocr_ruled"] is True


def _banxin_profiles(W=3000, left=100, right=2300, true_x=360, decoy_x=140, line=0.03, decoy=0.09):
    prof = np.zeros(W, np.float32)
    prof[decoy_x] = decoy        # 框内侧的外框双线：离框边近、比版心线强
    prof[true_x] = line          # 淡的版心线
    ink = np.full(W, 0.2, np.float32)
    ink[left:true_x - 3] = 0.05  # 版心条里字少
    ink[true_x - 3:true_x + 4] = 0.0
    return prof, ink


def test_banxin_grid_picks_the_line_that_makes_the_body_one_grid_wide():
    from open_guji_cv.impl.free.free_blocks import find_banxin, find_banxin_grid
    prof, ink = _banxin_profiles(true_x=364)                 # 框 100..2300，正文 8×242＝1936 → 版心线在 364
    assert find_banxin(prof, 100, 2300, ["left"], lo=20, hi=320)[1] == 140.0          # 旧办法：取最强的框内侧线
    assert find_banxin_grid(prof, ink, 100, 2300, ["left"], 8 * 242, 242) == ("left", 364.0)


def test_banxin_grid_falls_back_to_the_emptiest_gap_when_the_line_is_too_faint():
    from open_guji_cv.impl.free.free_blocks import find_banxin_grid
    prof, ink = _banxin_profiles(true_x=364, line=0.0)
    assert 361 <= find_banxin_grid(prof, ink, 100, 2300, ["left"], 8 * 242, 242)[1] <= 367


def test_banxin_grid_leaves_a_frame_that_is_already_body_wide_and_gives_up_off_grid():
    from open_guji_cv.impl.free.free_blocks import find_banxin_grid
    prof, ink = _banxin_profiles()
    assert find_banxin_grid(prof, ink, 100, 100 + 8 * 242, ["left"], 8 * 242, 242) == ("left", None)
    assert find_banxin_grid(prof, ink, 100, 2300, ["left"], 20 * 242, 242) is None     # 窗落在框外


def test_banxin_pick_off_is_not_in_the_params_dump():
    from open_guji_cv.steps.block_detect import BlockDetectParams
    assert "banxin_pick" not in BlockDetectParams().model_dump()
    assert BlockDetectParams(banxin_pick="grid").model_dump()["banxin_pick"] == "grid"


def test_note_pair_splits_horizontal_note_pair_but_not_a_head():
    """检字表「X部」：大字区里左右两个小字、中缝全空 → 右 a／左 b 两格；单个大字头、半列宽的自带缝字（八）不拆；缺省关。"""
    import numpy as np
    from open_guji_cv.impl.free.free_cells import OcrParams, segment_ocr
    wc = 200
    img = np.zeros((520, wc), bool)
    img[20:180, 40:160] = True                    # 大字头
    img[240:330, 20:90] = True                    # 左字「部」
    img[250:330, 110:170] = True                  # 右字
    img[400:500, 60:75] = True                    # 「八」：半列宽自带缝
    img[400:500, 125:140] = True
    lines = [(0, 0, wc, 520, "头部X八", 0.99)]
    off = segment_ocr(img, lines)
    assert not any(c.kind == "jiazhu_a" for c in off)
    on = segment_ocr(img, lines, OcrParams(pair=True))
    assert sorted(c.kind for c in on if c.kind != "char") == ["jiazhu_a", "jiazhu_b"]
    a = next(c for c in on if c.kind == "jiazhu_a")
    b = next(c for c in on if c.kind == "jiazhu_b")
    assert a.x0 > b.x1 - 1 and a.zone == b.zone
    assert sum(1 for c in on if c.kind == "char") == 2        # 大字头＋「八」
