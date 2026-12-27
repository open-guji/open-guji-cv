"""列端版框细线（extractor.strip_frame_line）：列尾格里横贯窗口的虚线抹掉，字的底横、只有一横的「一」不动。"""
import numpy as np

from open_guji_cv.clustering.extractor import strip_frame_line

W, H = 180, 140      # 图块：内容窗口 [0, 180)，格界 [10, 130)


def _patch():
    p = np.full((H, W), 255, np.uint8)
    p[20:100, 80:90] = 0          # 字：一竖
    p[60:66, 40:130] = 0          # 一横（0.5 窗宽）
    return p


def test_dashed_line_below_char_is_removed():
    p = _patch()
    for x in range(8, 172, 12):   # 虚线框：每 12px 墨 8px，跨满窗口
        p[110:114, x:x + 8] = 0
    out = strip_frame_line(p, 10, 130, 0, W)
    assert (out[105:] == 255).all()
    assert (out[20:100, 80:90] == 0).all()


def test_char_bottom_stroke_kept():
    p = _patch()
    p[96:102, 45:135] = 0          # 底横 0.5 窗宽：不是框
    out = strip_frame_line(p, 10, 130, 0, W)
    assert (out == p).all()


def test_lone_bar_without_char_above_kept():
    p = np.full((H, W), 255, np.uint8)
    p[110:114, 5:175] = 0          # 线内侧没墨：不剥（交给渣格闸）
    out = strip_frame_line(p, 10, 130, 0, W)
    assert (out == p).all()


def test_wide_bottom_stroke_with_feet_kept_frame_below_removed():
    """「其」「兵」：满宽底横下面还有两点，底横是字的；再往下那条才是框。"""
    p = _patch()
    p[88:94, 12:168] = 0           # 满宽底横
    p[96:110, 40:62] = 0           # 两点
    p[96:110, 118:140] = 0
    p[120:123, 8:172] = 0          # 框线
    out = strip_frame_line(p, 10, 130, 0, W)
    assert (out[:118] == p[:118]).all()
    assert (out[118:] == 255).all()


def test_top_line_for_head_cell():
    p = _patch()
    p[14:18, 6:174] = 0
    out = strip_frame_line(p, 10, 130, 0, W, bottom=False)
    assert (out[:18] == 255).all()
    assert (out[20:100, 80:90] == 0).all()


def test_full_width_stroke_deep_inside_cell_kept():
    """离格外沿超过 FRAME_LINE_ZONE 的满宽横是字的（列首「詩」「周」的上横）。"""
    p = _patch()
    p[70:74, 6:174] = 0            # 离下沿 56px = 0.47 格
    out = strip_frame_line(p, 10, 130, 0, W)
    assert (out == p).all()


def _dashed(p, y0, y1, x0=25, x1=145, on=3, off=8):
    for x in range(x0, x1, on + off):
        p[y0:y1, x:x + on] = 0


def test_faint_dashed_line_needs_page_line_position():
    """淡虚线（覆盖不到 FRAME_LINE_COV、两头缺点）：单格认不出，给了全页线位就剥。"""
    p = _patch()
    _dashed(p, 115, 118)
    assert (strip_frame_line(p, 10, 130, 0, W) == p).all()
    out = strip_frame_line(p, 10, 130, 0, W, line_ys=((116.0, 3.0),))
    assert (out[112:] == 255).all()
    assert (out[20:100, 80:90] == 0).all()


def test_solid_stroke_on_page_line_position_kept():
    """压在全页线位上的字底横是一整笔（列尾「土」），不当淡线剥。"""
    p = _patch()
    p[110:116, 30:150] = 0
    out = strip_frame_line(p, 10, 130, 0, W, line_ys=((113.0, 3.0),))
    assert (out == p).all()


def test_page_frame_line_offsets_consensus():
    from open_guji_cv.clustering.extractor import page_frame_line_offsets
    cols = []
    for k in range(5):
        img = np.full((400, 180), 255, np.uint8)
        img[370 - (k % 2):373 - (k % 2), 5:175] = 0     # 离版框 400 约 28px，各列 ±1
        if k == 0:
            img[300:304, 5:175] = 0                      # 只有一列有的线：不成线位
        cols.append((img, 0.0, 180.0, 400.0))
    offs = page_frame_line_offsets(cols, cell_h=120.0, bottom=True)
    assert len(offs) == 1 and 27 <= offs[0][0] <= 30 and offs[0][1] == 3


def test_double_frame_with_joining_ink_removed():
    """「乾」：字下隔着白行是一道粗内框，内外两道框之间有竖向连墨，两道一起剥。"""
    p = np.full((H + 20, W), 255, np.uint8)
    p[20:100, 80:90] = 0
    p[108:120, 6:174] = 0          # 内框（离字 8 行白）
    for x in (10, 60, 110, 160):   # 两道框之间的连墨
        p[120:128, x:x + 6] = 0
    p[128:132, 6:174] = 0          # 外框
    out = strip_frame_line(p, 10, 130, 0, W)
    assert (out[106:] == 255).all()
    assert (out[20:100, 80:90] == 0).all()


def test_char_foot_on_inner_frame_with_outer_frame_kept():
    """字脚压在内框上、下面还有外框：内框连着字，不当框剥（只剥外框），字的底横不动。"""
    p = _patch()
    p[96:104, 12:168] = 0          # 满宽底横，紧贴内框
    p[104:107, 6:174] = 0          # 内框
    for x in range(10, 170, 20):   # 两道框之间连墨多（原判据就不剥内框）
        p[107:118, x:x + 8] = 0
    p[118:122, 6:174] = 0
    out = strip_frame_line(p, 10, 130, 0, W)
    assert (out[:104] == p[:104]).all()


def test_thick_solid_bar_removed_even_touching_head_char():
    """「尚」：列首又厚又满的粗版框，贴着字也剥。"""
    p = _patch()
    p[10:34, 4:176] = 0            # 24 行粗框（> FRAME_LINE_THICK 格高），满宽
    p[34:40, 84:88] = 0            # 字头的点贴着框
    out = strip_frame_line(p, 10, 130, 0, W, bottom=False)
    assert (out[:34] == 255).all()
    assert (out[20:100, 80:90][14:] == 0).all()


def test_short_solid_line_matching_page_line_removed():
    """「而」：双边框内框贴着字脚、两头没到窗边（跨度不到 FRAME_LINE_SPAN），位置和厚度都跟全页线位对上就剥。"""
    p = _patch()
    p[100:112, 40:48] = 0          # 字脚压到线上
    p[100:112, 120:128] = 0
    p[112:116, 28:156] = 0         # 4 行实线，0.81 窗宽、两头没到窗边
    assert (strip_frame_line(p, 10, 130, 0, W) == p).all()
    out = strip_frame_line(p, 10, 130, 0, W, line_ys=((113.5, 4.0),))
    assert (out[112:] == 255).all()
    assert (out[20:100, 80:90] == 0).all()



H2 = 260     # 粗框用的高图块：格界 [10, 250)（格高 240，跟全唐文嘉慶本差不多）


def _thick_frame_patch():
    """粗版框（全唐文嘉慶本）：中间 4 行满宽，上毛边 4 行、下毛边 10 行覆盖一半多、跨度不满；毛边与字之间隔 8 行白。"""
    p = np.full((H2, W), 255, np.uint8)
    p[20:200, 80:90] = 0             # 字：一竖
    p[100:106, 40:130] = 0           # 一横
    p[216:220, 30:120] = 0           # 上毛边
    p[220:224, 4:176] = 0            # 线芯：满宽
    p[224:234, 50:150] = 0           # 下毛边（墨量超过 FRAME_LINE_TAIL）
    return p


def test_thick_frame_fringe_kept_without_grow():
    """缺省（grow 关）：毛边当「线外有墨」，整条不剥（旧行为，别的书产物不变）。"""
    p = _thick_frame_patch()
    out = strip_frame_line(p, 10, 250, 0, W)
    assert (out == p).all()


def test_thick_frame_with_grow_is_removed_char_kept():
    p = _thick_frame_patch()
    out = strip_frame_line(p, 10, 250, 0, W, grow=True)
    assert (out[208:] == 255).all()
    assert (out[20:200, 80:90] == 0).all()
    assert (out[100:106, 40:130] == 0).all()


def test_thick_top_frame_with_grow_for_head_cell():
    p = _thick_frame_patch()[::-1].copy()
    out = strip_frame_line(p, 10, 250, 0, W, bottom=False, grow=True)
    assert (out[:H2 - 208] == 255).all()
    assert (out[H2 - 200:H2 - 20, 80:90] == 0).all()


def test_grow_does_not_strip_char_touching_frame():
    """字脚连着毛边、中间没有白行：列首格不剥（宁留框渣不吞字）。"""
    p = _thick_frame_patch()
    p[196:216, 30:120] = 0           # 字的底部墨铺满，一直连到毛边
    q = p[::-1].copy()
    out = strip_frame_line(q, 10, 250, 0, W, bottom=False, grow=True)
    assert (out == q).all()


# ── 跨列连续性校验（_line_continues_across_cols）────────────────────


def _page_with_col(col_patch: np.ndarray, col_x0: int = 200, col_y0: int = 100,
                   page_h: int = 360, page_w: int = 600) -> np.ndarray:
    """把单列图块放进空白整页，返回整页灰度图。"""
    page = np.full((page_h, page_w), 255, np.uint8)
    h, w = col_patch.shape
    page[col_y0:col_y0 + h, col_x0:col_x0 + w] = col_patch
    return page


def test_cross_col_rejects_glyph_bar_stopping_in_column():
    """列尾字的满宽横画（生/二/三/遲）停在列窗内、不跨出界行：传入原页后保留不剥。"""
    p = _patch()
    p[110:116, 6:174] = 0            # 列窗内满宽横画
    page = _page_with_col(p, col_x0=200, col_y0=100)
    # 不传原页（旧行为）：会剥掉
    assert (strip_frame_line(p, 10, 130, 0, W)[110:] == 255).all()
    # 传入原页：停在列窗内，不剥
    out = strip_frame_line(p, 10, 130, 0, W,
                           cont_img=page, cont_map=lambda x, y: (x + 200.0, y + 100.0))
    assert (out == p).all()


def test_cross_col_rejects_vertical_rule_false_continuity():
    """列窗两侧紧贴着贯穿整页的界行竖线、线外是白纸：跳过竖线列，不能误判为框线。"""
    p = _patch()
    p[110:116, 6:174] = 0            # 字的底横，一直抵到界行
    page = _page_with_col(p, col_x0=200, col_y0=100)
    page[:, 196:201] = 0             # 左界行竖线（全高）
    page[:, 379:384] = 0             # 右界行竖线（全高）
    out = strip_frame_line(p, 10, 130, 0, W,
                           cont_img=page, cont_map=lambda x, y: (x + 200.0, y + 100.0))
    assert (out == p).all()


def test_cross_col_rejects_neighbor_glyph_bar_with_gutter_gap():
    """邻列恰好在相同 y 也有一横，但列窗外有空白缝隙不连续：仍判字横画、保留。"""
    p = _patch()
    p[110:116, 12:168] = 0
    page = _page_with_col(p, col_x0=200, col_y0=100)
    page[210:216, 20:175] = 0        # 左邻列的字横，但 [175, 200) 为空白缝
    page[210:216, 415:560] = 0       # 右邻列的字横，但 [380, 415) 为空白缝
    out = strip_frame_line(p, 10, 130, 0, W,
                           cont_img=page, cont_map=lambda x, y: (x + 200.0, y + 100.0))
    assert (out == p).all()


def test_cross_col_strips_bowed_single_border():
    """单边版框弓弯（略带斜率、跨列连续）：传入原页仍照剥。"""
    p = _patch()
    p[110:120, :] = 0                # 本列内粗单边框
    page = _page_with_col(p, col_x0=200, col_y0=100)
    for x in range(40, 560):         # 整页向左右连续延伸并带轻微弓弯/斜率
        dy = int(round(0.02 * (x - 290)))
        page[210 + dy:220 + dy, x] = 0
    out = strip_frame_line(p, 10, 130, 0, W,
                           cont_img=page, cont_map=lambda x, y: (x + 200.0, y + 100.0))
    assert (out[110:] == 255).all()
    assert (out[20:100, 80:90] == 0).all()


def test_cross_col_strips_faded_double_border_inner_hairline():
    """双边版框淡内细线（断成虚线、跨过界行竖线并在邻列延续）：照剥。"""
    p = _patch()
    for x in range(0, W, 10):
        p[112:116, x:x + 8] = 0
    page = _page_with_col(p, col_x0=200, col_y0=100)
    page[:, 197:200] = 0             # 界行竖线
    page[:, 380:383] = 0
    for x in range(40, 560, 10):     # 邻列淡虚线延续（80% 覆盖、小断点）
        page[212:216, x:x + 8] = 0
    out = strip_frame_line(p, 10, 130, 0, W,
                           cont_img=page, cont_map=lambda x, y: (x + 200.0, y + 100.0))
    assert (out[112:] == 255).all()


def test_cross_col_handles_outermost_edge_columns():
    """最左／最右列只有一侧有邻列：只要存在的那一侧连续就照剥。"""
    p = _patch()
    p[112:118, :] = 0
    # 最左列：左界就是页边 x=0，只有右侧有邻列
    page_l = _page_with_col(p, col_x0=0, col_y0=100, page_w=420)
    page_l[212:218, :380] = 0
    out_l = strip_frame_line(p, 10, 130, 0, W,
                             cont_img=page_l, cont_map=lambda x, y: (x, y + 100.0))
    assert (out_l[112:] == 255).all()
    # 最右列：右界就是页边 x=420，只有左侧有邻列
    page_r = _page_with_col(p, col_x0=240, col_y0=100, page_w=420)
    page_r[212:218, 40:420] = 0
    out_r = strip_frame_line(p, 10, 130, 0, W,
                             cont_img=page_r, cont_map=lambda x, y: (x + 240.0, y + 100.0))
    assert (out_r[112:] == 255).all()


def test_cross_col_symmetric_top_line():
    """bottom=False（列首格）对称生效：字的上横保留、跨列上框线剥掉。"""
    p_bar = _patch()
    p_bar[14:18, 6:174] = 0
    page_bar = _page_with_col(p_bar, col_x0=200, col_y0=100)
    assert (strip_frame_line(p_bar, 10, 130, 0, W, bottom=False,
                             cont_img=page_bar, cont_map=lambda x, y: (x + 200.0, y + 100.0)) == p_bar).all()

    p_frm = _patch()
    p_frm[14:18, :] = 0
    page_frm = _page_with_col(p_frm, col_x0=200, col_y0=100)
    page_frm[114:118, 40:560] = 0
    out_frm = strip_frame_line(p_frm, 10, 130, 0, W, bottom=False,
                               cont_img=page_frm, cont_map=lambda x, y: (x + 200.0, y + 100.0))
    assert (out_frm[:18] == 255).all()
    assert (out_frm[20:100, 80:90] == 0).all()

