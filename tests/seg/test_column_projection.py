"""column_projection 单测：合成图验证射影矫正 + 去噪。"""
import cv2
import numpy as np

from open_guji_cv.seg.frame_types import BorderDetectionResult, HeadRaiseBorder, HLine, VLine
from open_guji_cv.impl.keben.column import (
    column_border_trim,
    strip_column_borders,
    strip_column_rules,
    warp_page_columns,
)
from open_guji_cv.seg.profile import column_profile, column_row_profile, column_text_band, denoise_column
from open_guji_cv.seg.warp import BOTTOM_PAD, column_bounds, page_column_windows, warp_column

H, W = 200, 160


def _tilted_column_image(left_x_top, left_x_bot, right_x_top, right_x_bot):
    """画一个原图坐标(左上角原点)下、顶/底端点各自给定的倾斜列（白底黑列）。"""
    img = np.full((H, W), 255, dtype=np.uint8)
    poly = np.array([[left_x_top, 0], [right_x_top, 0],
                      [right_x_bot, H - 1], [left_x_bot, H - 1]], dtype=np.int32)
    cv2.fillPoly(img, [poly], 0)
    return img


def test_warp_column_straightens_tilted_column_into_solid_rectangle():
    """列区域整片是墨（倾斜的黑色条带），矫正之后应该变成一个几乎全黑的
    竖直矩形——如果射影矩阵算错了，矫正区域会漏出白底，均值会明显偏高。"""
    left_top, left_bot = 40, 60    # 左边线：顶端 x=40，底端 x=60（有倾斜）
    right_top, right_bot = 100, 120  # 右边线：顶端 x=100，底端 x=120
    img = _tilted_column_image(left_top, left_bot, right_top, right_bot)

    left = VLine.from_endpoints(left_top, 0, left_bot, H - 1, W)
    right = VLine.from_endpoints(right_top, 0, right_bot, H - 1, W)

    warped = warp_column(img, left, right)
    assert warped.shape[0] == H - 1
    assert abs(warped.shape[1] - 60) <= 2
    assert warped.mean() < 20  # 几乎全黑


def test_warp_column_rejects_degenerate_range():
    left = VLine(x_at_top=10, slope=0.0)
    right = VLine(x_at_top=50, slope=0.0)
    img = np.zeros((H, W), dtype=np.uint8)
    try:
        warp_column(img, left, right, top_y=100, bottom_y=100)
        assert False, "should have raised"
    except ValueError:
        pass


def test_denoise_column_removes_isolated_dot_keeps_stroke():
    img = np.full((80, 60), 255, dtype=np.uint8)
    img[20:60, 25:30] = 0       # 一笔竖画，40x5，面积远大于阈值
    img[5:7, 5:7] = 0            # 孤立小点，2x2=4像素

    out = denoise_column(img, ink_threshold=128, min_blob_area=6)

    assert (out[20:60, 25:30] == 0).all()   # 笔画原样保留
    assert (out[5:7, 5:7] == 255).all()      # 小点被清成背景


# ---- Step2 新增：竖直方向投影 / 文字带边界 / 界行清除 ----

def _column_with_rules(width=180, height=1200, rule_w=5, char_w=110):
    """合成一条矫正后的列：左右各一条贯穿全高的界行，中间是等间隔的字块。"""
    img = np.full((height, width), 255, dtype=np.uint8)
    img[:, :rule_w] = 0                       # 左界行
    img[:, width - rule_w:] = 0               # 右界行
    x0 = (width - char_w) // 2
    for k in range(10):                        # 10 个字块，块间留空
        y0 = 20 + k * 115
        img[y0:y0 + 90, x0:x0 + char_w] = 0
    return img


def test_column_profile_is_ink_fraction_per_x():
    img = _column_with_rules()
    prof = column_profile(img)
    assert prof.shape == (img.shape[1],)
    assert prof[0] == 1.0                      # 界行贯穿全高
    assert prof[img.shape[1] // 2] < 0.85      # 字身有块间空隙，到不了满格
    assert prof[6] == 0.0                       # 界行和字之间的留白


def test_column_text_band_excludes_rules_keeps_chars():
    img = _column_with_rules(width=180, rule_w=5, char_w=110)
    left, right = column_text_band(img)
    assert 5 <= left <= 8                       # 吃掉界行，没吃进留白太多
    assert 172 <= right <= 175                  # 半开区间，右端不含
    x0 = (180 - 110) // 2
    assert left <= x0 and right >= x0 + 110     # 字身完整落在带内


def test_column_text_band_leaves_rule_free_side_alone():
    """版心侧没有界行（被装订切掉）时，那一侧不该被啃。"""
    img = _column_with_rules()
    img[:, :5] = 255                            # 抹掉左界行
    left, right = column_text_band(img)
    assert left == 0
    assert right < img.shape[1]                  # 右侧界行照常吃掉


def test_column_text_band_leaves_a_solid_ink_column_untouched():
    """整列全是墨（退化输入）：窗口里没有谷，最低点就是边缘那一格，
    扫到它立刻停 —— 一个像素也不啃，更不会返回空带。"""
    img = np.zeros((400, 100), dtype=np.uint8)
    assert column_text_band(img) == (0, 100)


def test_column_text_band_stops_at_a_low_plateau_instead_of_eating_through_it():
    """界行衰减到一个不归零的低平台（vol01/33 c5 右侧那种贯穿全高的淡竖痕）时，
    平台本身就是窗口最低点，扫到它就该停，不能一路啃到上限。"""
    img = np.full((1000, 120), 255, dtype=np.uint8)
    img[:, :4] = 0                              # 界行本体
    img[:10, 4:9] = 0                            # 衰减尾
    img[:12, 9:40] = 0                           # 贯穿不了全高、但压着的淡竖痕(1.2%)
    img[200:900, 45:100] = 0                     # 字身
    left, _ = column_text_band(img)
    assert 4 <= left <= 9                        # 停在界行尾，没吃进 9~40 那片淡痕


def test_strip_column_rules_whitens_edges_keeps_shape_and_chars():
    img = _column_with_rules()
    out = strip_column_rules(img)
    assert out.shape == img.shape               # 抹白不裁切，坐标系不漂
    prof = column_profile(out)
    assert prof[0] == 0.0 and prof[-1] == 0.0
    x0 = (180 - 110) // 2
    assert (out[20:110, x0:x0 + 110] == 0).all()  # 首字原样保留


def test_column_bounds_uses_page_right_anchor_and_head_raise():
    top = HLine(y_at_right=500.0, slope=-0.03, kind="top")
    bottom = HLine(y_at_right=2900.0, slope=-0.005, kind="bottom")
    assert column_bounds(top, bottom) == (500.0, 2900.0)      # 一律取 x=0 锚点
    assert column_bounds(top, bottom, head_raise_inner_y=330.0) == (330.0, 2900.0)


# ---- Step2 新增：上下版框残墨（水平投影三档 a/b/c）----

def _column_with_top_border(border_h=0, gap=12, glued=False, height=600, width=180):
    """合成一条已去掉侧界行的列：顶部可选一条版框线，之后留间隙或直接接上字。"""
    img = np.full((height, width), 255, dtype=np.uint8)
    if border_h:
        img[:border_h, :] = 0                    # 版框：贯穿整宽
    y0 = border_h if glued else border_h + gap   # glued=版框和首字之间没间隙
    for k in range(4):                            # 几个字块
        top = y0 + k * 120
        img[top:top + 95, 35:145] = 0
    return img


def test_column_row_profile_is_ink_fraction_per_y():
    img = _column_with_top_border(border_h=4)
    prof = column_row_profile(img)
    assert prof.shape == (img.shape[0],)
    assert prof[0] == 1.0            # 版框贯穿整宽
    assert prof[6] == 0.0             # 间隙里没墨


def test_column_row_profile_respects_text_band():
    """界行不排除掉，每一行都有底噪，"归不归零"这个判据就废了。"""
    img = _column_with_top_border(border_h=4)
    img[:, :5] = 0                    # 补一条没清掉的左界行
    assert column_row_profile(img)[10] > 0            # 整幅算：间隙(4~15行)里也有墨
    assert column_row_profile(img, band=(6, 180))[10] == 0   # 带内算：干净


def test_column_border_trim_case_a_removes_whole_border_run():
    img = _column_with_top_border(border_h=5, gap=14)
    (top_px, top_case), (bot_px, bot_case) = column_border_trim(img)
    assert (top_case, top_px) == ("a", 5)
    assert (bot_case, bot_px) == ("c", 0)   # 底部本来就没墨


def test_column_border_trim_case_b_only_takes_glue_px():
    """版框跟首字粘连、看不到间隙时，只削 glue_px，不敢整段切。"""
    img = _column_with_top_border(border_h=5, glued=True)
    (top_px, top_case), _ = column_border_trim(img, glue_px=3)
    assert (top_case, top_px) == ("b", 3)


def test_column_border_trim_case_c_leaves_clean_edge_alone():
    img = _column_with_top_border(border_h=0, gap=20)
    (top_px, top_case), _ = column_border_trim(img)
    assert (top_case, top_px) == ("c", 0)


def test_strip_column_borders_whitens_only_the_border_rows():
    img = _column_with_top_border(border_h=5, gap=14)
    out = strip_column_borders(img)
    assert out.shape == img.shape
    assert (out[:5] == 255).all()                    # 版框抹掉
    assert (out[19:114, 35:145] == 0).all()          # 首字原样保留


def _column_with_inset_border(blank=12, border_h=4, gap=10, height=600, width=180):
    """版框"内缩"：边缘先一段空白，往里才是版框线，再往里才是字。
    column_bounds 取页面右端 x=0 锚点、锚点越过该列真实版框时就长这样。"""
    img = np.full((height, width), 255, dtype=np.uint8)
    img[blank:blank + border_h, :] = 0
    y0 = blank + border_h + gap
    for k in range(4):
        img[y0 + k * 120:y0 + k * 120 + 95, 35:145] = 0
    return img


def test_column_border_trim_case_d_reaches_an_inset_border():
    """只看"边缘有没有墨"会把内缩版框整条漏掉（32列金标里下端有8条是这种）。"""
    img = _column_with_inset_border(blank=12, border_h=4)
    (top_px, top_case), _ = column_border_trim(img)
    assert (top_case, top_px) == ("d", 16)      # 空白 + 横线一起削


def _column_with_head_stroke(blank=51, thick=17, x0=60, x1=140, width=190, height=600):
    """列首一道横画（「一」）：离窗口顶 `blank` 行、厚 `thick` 行、只占带宽约 40%，后面隔白才是正文大字。"""
    img = np.full((height, width), 255, dtype=np.uint8)
    img[blank:blank + thick, x0:x1] = 0
    y0 = blank + thick + 50
    for k in range(4):
        img[y0 + k * 120:y0 + k * 120 + 95, 40:150] = 0
    return img


def test_inset_char_veto_keeps_a_head_stroke_that_old_rule_took_for_an_inset_border():
    """后汉书 01:168:7「各一等」：top_layers=1 后窗口顶落在内框线上，列首「一」离顶 51 行、厚 17 行、跨度 <0.75，
    旧判据当内缩版框（d 档）整段削掉；inset_char_veto 认它是字，什么都不削。"""
    img = _column_with_head_stroke()
    (top_px, top_case), _ = column_border_trim(img)
    assert (top_case, top_px) == ("d", 68)                       # 旧行为
    (top_px, top_case), _ = column_border_trim(img, inset_char_veto=True)
    assert (top_case, top_px) == ("c", 0)


def test_inset_char_veto_still_trims_a_full_width_inset_border_and_a_worn_thin_one():
    full = _column_with_inset_border(blank=40, border_h=14)        # 通栏、离顶远：真内缩版框，照削
    (top_px, top_case), _ = column_border_trim(full, inset_char_veto=True)
    assert (top_case, top_px) == ("d", 54)
    thin = _column_with_head_stroke(blank=40, thick=7, x0=20, x1=100)   # 磨细的残线（7 行 <0.06 带宽）：照旧按版框削
    (top_px, top_case), _ = column_border_trim(thin, inset_char_veto=True)
    assert (top_case, top_px) == ("d", 47)


def test_column_border_trim_does_not_mistake_the_first_char_for_a_border():
    """边缘空白之后直接是首字（厚 95 行、顶边是细的）时，什么都不该削。"""
    img = _column_with_inset_border(blank=12, border_h=0, gap=0)
    (top_px, top_case), _ = column_border_trim(img)
    assert (top_case, top_px) == ("c", 0)


def test_column_border_trim_row_coverage_alone_would_have_failed():
    """负结果护栏：字身里带满宽长横画的那一行，行墨占比跟版框线一样高——
    只用"墨占比高"判会把它当版框切掉。厚度判据必须扛住这一条。"""
    img = _column_with_inset_border(blank=12, border_h=0, gap=0)
    img[40:52, 5:175] = 0                        # 首字里一道贯穿全宽的长横
    assert column_row_profile(img)[45] > 0.9     # 这一行确实"满宽"
    (top_px, top_case), _ = column_border_trim(img)
    assert (top_case, top_px) == ("c", 0)        # 仍然不动


# --- 逐列矫正窗口 -------------------------------------------------------

def _result_with_tilted_top(n_cols=9, w=1000, h=800, top_slope=0.02, head_raise=()):
    """版框上边是斜的（slope=0.02 → 整页宽度上落差 20px），用来测"页级锚点
    不能代替逐列取值"。"""
    xs = np.linspace(80, w - 80, n_cols + 1)
    verticals = [VLine(x_at_top=float(x), slope=0.0) for x in sorted(xs)]
    return BorderDetectionResult(
        width=w, height=h,
        top=HLine(y_at_right=200.0, slope=top_slope, kind="top"),
        bottom=HLine(y_at_right=700.0, slope=top_slope, kind="bottom"),
        verticals=verticals, head_raise=list(head_raise))


def test_page_column_windows_tracks_tilted_border_per_column():
    """版框斜着走，每一列的 top_y 必须跟着走——这正是页级标量做不到的：
    旧做法整页共用 top.y_at(0)，实测 14 页 126 列里最大偏 54.4px。"""
    res = _result_with_tilted_top()
    wins = page_column_windows(res)
    assert len(wins) == 9
    page_anchor = res.top.y_at(0.0)
    for wnd in wins:
        assert abs(wnd.top_y - wnd.border_top_y) < 1e-6      # 普通列贴着版框
        assert abs(wnd.border_top_in_column) < 1e-6          # 版框正好在列图第 0 行
    # 越靠左(col 越大)离页级锚点越远，且单调
    offs = [w_.top_y - page_anchor for w_ in wins]
    assert offs == sorted(offs, reverse=True) or offs == sorted(offs)
    assert abs(offs[-1]) > abs(offs[0]) + 5


def test_page_column_windows_extends_above_border_for_raised_column():
    """抬头列必须上探到抬头框的内边框——否则列图裁在主版框上，抬头字整段
    在版框以上，直接没了（14 页实测 15 个抬头列各被切掉 106~200px）。"""
    box = HeadRaiseBorder(col=3, inner_y=120.0, outer_y=80.0)
    res = _result_with_tilted_top(head_raise=[box])
    wins = {w_.col: w_ for w_ in page_column_windows(res, head_pad=0.0)}
    raised = wins[3]
    assert raised.raised is True
    assert raised.top_y == 120.0
    # HEAD_PAD：线心之上再开一截，抬头字才不被窗口顶边切（2026-09-08 vol01/32「太祖」）
    padded = {w_.col: w_ for w_ in page_column_windows(res, head_pad=30.0)}
    assert padded[3].top_y == 90.0
    assert padded[2].top_y == wins[2].top_y, "普通列不受 head_pad 影响"
    # 主版框在列图坐标里落在正数位置，Step 3 的 border_top 要用它
    assert raised.border_top_in_column > 80
    assert wins[2].raised is False and abs(wins[2].border_top_in_column) < 1e-6


def test_page_column_windows_never_starts_below_the_border():
    """上界永远不越过版框往下——越过就等于主动切掉正文顶端。"""
    res = _result_with_tilted_top()
    for wnd in page_column_windows(res, body_pad=-50.0):
        assert wnd.top_y <= wnd.border_top_y + 1e-9


def test_warp_page_columns_returns_one_image_per_column():
    res = _result_with_tilted_top()
    gray = np.full((res.height, res.width), 255, dtype=np.uint8)
    out = warp_page_columns(gray, res)
    assert len(out) == 9
    for wnd, img in out:
        assert img.shape[0] == int(round(wnd.bottom_y - wnd.top_y))
        assert img.shape[1] > 0


def test_warp_column_three_segment_stacks_strips_seamlessly():
    """折线边线：按折点分三带射影后拼接，总高 = 窗口高，宽度三带一致，
    且一条随折线弯的竖直墨线在列图里必须变成一根直的竖线。"""
    import numpy as np
    from open_guji_cv.seg.frame_types import VLine
    from open_guji_cv.seg.warp import warp_column
    w, h = 800, 1500
    gray = np.full((h, w), 255, np.uint8)
    # 左边线折线：中段往左鼓 20px；右边线直
    left = VLine(x_at_top=500.0, slope=0.0, k2=0.0, k3=0.0, y1=600.0, y2=1000.0)
    # 手工构造中段偏移：k1 使 x(600)=520，k2=0 保持，k3 回到 500 at 1400
    left = VLine(x_at_top=500.0 - (20 / 600.0) * 0, slope=20.0 / 600.0,
                 k2=0.0, k3=-20.0 / 400.0, y1=600.0, y2=1000.0)
    right = VLine(x_at_top=320.0, slope=0.0)
    # 在左边线内侧 10px 画一根"跟着弯"的墨线
    for y in range(200, 1400):
        xo = (w - 1) - int(round(left.x_at(y) - 10))
        gray[y, xo - 1:xo + 2] = 0
    img = warp_column(gray, left, right, 200.0, 1400.0)
    assert img.shape[0] == 1200
    # 拼出来的列图里，那根墨线在各带的 x 应一致（直了）
    xs = []
    for y in (100, 500, 700, 900, 1100):
        row = img[y]
        dark = np.where(row < 128)[0]
        assert len(dark) > 0
        xs.append(dark.mean())
    assert max(xs) - min(xs) <= 3.0


def test_bottom_pad_opens_window_below_detected_border():
    """下界要开到探出的下版框之外——`detect_borders` 的下版框系统性偏上。

    钉住 2026-09-03 的修复：原先上下界都是零余量，列窗切在末字中部，
    dev_set 155 列实测下界外还剩字墨中位 21px、最大 69px，83% 的列切掉 >5px
    （目视：vol01/60c4、vol02/181c5、vol01/137c6、vol01/24c1 的
    「托」「更」「著」「淵」下半被切）。多开进来的版框线由 clean_column 抹掉。
    """
    res = _result_with_tilted_top()
    wins = {w.col: w for w in page_column_windows(res)}
    for w in wins.values():
        assert w.bottom_y > w.border_bottom_y, (
            f"c{w.col} 下界 {w.bottom_y} 没开到版框 {w.border_bottom_y} 之外")
        assert w.bottom_y - w.border_bottom_y <= BOTTOM_PAD + 1e-6

    # body_pad 只管上界，不该再影响下界
    a = page_column_windows(res, body_pad=0.0)
    b = page_column_windows(res, body_pad=30.0)
    assert [w.bottom_y for w in a] == [w.bottom_y for w in b], \
        "body_pad 不该动下界（下界归 bottom_pad 管）"
    assert all(y2 < y1 for y1, y2 in zip((w.top_y for w in a), (w.top_y for w in b))), \
        "body_pad 应当只把上界往上开"


def test_bottom_pad_zero_restores_old_behaviour():
    """bottom_pad=0 时回到「下界=版框」，保证这个参数是纯增量、可关掉。"""
    res = _result_with_tilted_top()
    for w in page_column_windows(res, bottom_pad=0.0):
        assert abs(w.bottom_y - w.border_bottom_y) < 1e-6


def test_inset_char_veto_does_not_keep_a_ragged_bottom_frame_blob_near_the_end():
    """脉经第1册下端内缩框线黑块（离端点 ~26 行、厚 20、跨度 0.5）：下端要离端点 ≥0.22 带宽才认作字，这块照旧按版框削。"""
    img = _column_with_head_stroke(blank=26, thick=20, x0=40, x1=135)[::-1].copy()   # 翻过来＝块在下端
    _, (bot_px, bot_case) = column_border_trim(img, inset_char_veto=True)
    assert bot_case == "d" and bot_px > 0
    far = _column_with_head_stroke(blank=51, thick=17)[::-1].copy()                  # 真「一」离下端 51 行：留着
    _, (bot_px, bot_case) = column_border_trim(far, inset_char_veto=True)
    assert (bot_case, bot_px) == ("c", 0)


def test_second_layer_far_from_inner_requires_third_margin_t():
    """下端 second_layer 候选离 Step1 内框线 > THIRD_NEAR_INNER 时，边距回退须达 THIRD_MARGIN_T (0.95)。

    回归四库总目 03:97:9:21「士→十」：外框 d=5..19 削掉后，距 hint=39.5 足 16.5 行处的末字横画（跨度 0.53）
    因界行抖动单行 m=0.82 > median(0.45)+0.3 被误当内框剥掉。改用 THIRD_MARGIN_T 后：
    - 远于 hint+10、跨度不足、m=0.82 → 不剥（保字）
    - 远于 hint+10、跨度不足、m=1.00 → 照剥（保真内框）
    - 近于 hint+10、跨度不足、m=0.82 → 照剥
    - 远于 hint+10、通栏跨度 ≥0.85、m=0.0 → 照剥
    """
    h, w = 400, 186
    band = (6, 180)
    hint = 39.5

    def make_col(cand_start: int, cand_x0: int, cand_x1: int, margin_peak: float):
        img = np.full((h, w), 255, dtype=np.uint8)
        # 外框（离底 5..19 → d 档削 20 行）
        img[h - 20:h - 5, band[0]:band[1]] = 0
        # 残淡内框迹（d=38..41，行墨 ~0.11 < inset_min_peak=0.15，跳过后仍继续扫到 cand_start）
        img[h - 41:h - 38, 100:120] = 0
        # 候选横画/内框（厚 9 行，峰值 ~0.5..0.9）
        img[h - (cand_start + 9):h - cand_start, cand_x0:cand_x1] = 0
        # 构造边距剖面（底向上）：常态 0.45，候选峰处为 margin_peak
        mprof = np.full(h, 0.45, dtype=np.float64)
        mprof[h - (cand_start + 5)] = margin_peak
        return img, mprof

    # 1. 远于 hint+10、窄横画、界行抖动 m=0.82 → 拒剥（保留末字横画）
    img, mprof = make_col(56, 46, 138, 0.82)
    _, (px, case) = column_border_trim(
        img, band=band, margin_profile=mprof,
        layers=(2, 2), layer_gap=(36.6, 27.4), layer_hint=(None, hint),
    )
    assert (case, px) == ("d", 20)

    # 2. 远于 hint+10、窄横画、真满边距 m=1.00 → 照剥
    img, mprof = make_col(56, 46, 138, 1.00)
    _, (px, case) = column_border_trim(
        img, band=band, margin_profile=mprof,
        layers=(2, 2), layer_gap=(36.6, 27.4), layer_hint=(None, hint),
    )
    assert case == "d2" and px > 56

    # 3. 近于 hint+10、窄横画、m=0.82 → 照剥
    img, mprof = make_col(45, 46, 138, 0.82)
    _, (px, case) = column_border_trim(
        img, band=band, margin_profile=mprof,
        layers=(2, 2), layer_gap=(36.6, 27.4), layer_hint=(None, hint),
    )
    assert case == "d2" and px > 45

    # 4. 远于 hint+10、通栏跨度 ≥0.85、m=0.0 → 照剥（走 extent 分支）
    img, _ = make_col(56, 10, 176, 0.0)
    _, (px, case) = column_border_trim(
        img, band=band, margin_profile=np.zeros(h, dtype=np.float64),
        layers=(2, 2), layer_gap=(36.6, 27.4), layer_hint=(None, hint),
    )
    assert case == "d2" and px > 56

