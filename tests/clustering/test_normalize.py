"""normalize.py 单测：归一化的平移/尺度不变性与空图处理。"""

import random

import numpy as np

from open_guji_cv.clustering.normalize import (NORM_SIZE, ink_bbox,
                                               normalize_patch,
                                               sauvola_binarize)
from open_guji_cv.clustering.synth import synthetic_glyph


def _to_gray(binary: np.ndarray, canvas: int = 100,
             offset: tuple[int, int] = (10, 10)) -> np.ndarray:
    """二值字形放到大灰度画布上（白底黑字）。"""
    gray = np.full((canvas, canvas), 230, dtype=np.uint8)
    h, w = binary.shape
    y, x = offset
    region = gray[y:y + h, x:x + w]
    region[binary > 0] = 25
    return gray


def test_output_shape_and_dtype():
    glyph = synthetic_glyph(random.Random(1))
    out = normalize_patch(_to_gray(glyph))
    assert out.shape == (NORM_SIZE, NORM_SIZE)
    assert out.dtype == np.uint8
    assert set(np.unique(out)).issubset({0, 1})


def test_empty_patch_returns_zeros():
    gray = np.full((80, 60), 240, dtype=np.uint8)
    out = normalize_patch(gray)
    assert not out.any()


def test_translation_invariance():
    """同一字形放在画布不同位置，归一化结果应几乎一致。"""
    glyph = synthetic_glyph(random.Random(2))
    a = normalize_patch(_to_gray(glyph, offset=(5, 5)))
    b = normalize_patch(_to_gray(glyph, offset=(25, 20)))
    inter = np.count_nonzero(a & b)
    union = np.count_nonzero(a | b)
    assert inter / union > 0.9


def test_scale_invariance():
    """同一字形不同缩放，归一化后应高度重叠。"""
    import cv2
    glyph = synthetic_glyph(random.Random(3))
    big = cv2.resize(glyph * 255, (120, 120), interpolation=cv2.INTER_NEAREST)
    big = (big > 127).astype(np.uint8)
    a = normalize_patch(_to_gray(glyph, canvas=110))
    b = normalize_patch(_to_gray(big, canvas=160))
    inter = np.count_nonzero(a & b)
    union = np.count_nonzero(a | b)
    assert inter / union > 0.75


def test_sauvola_dark_text_on_light():
    gray = np.full((50, 50), 220, dtype=np.uint8)
    gray[20:30, 10:40] = 30
    binary = sauvola_binarize(gray)
    assert binary[25, 25] == 1
    assert binary[5, 5] == 0


def test_ink_bbox():
    img = np.zeros((10, 10), dtype=np.uint8)
    assert ink_bbox(img) is None
    img[2:5, 3:7] = 1
    assert ink_bbox(img) == (3, 2, 7, 5)


# ── P3 重写 remove_edge_specks 的定向单测（2026-08-23）──────────────

def _canvas(h=140, w=150):
    return np.full((h, w), 235, dtype=np.uint8)


def test_parallel_stroke_at_edge_is_kept():
    """「二」的底横贴到图块底边也不能删——旧 shallow_tb 的实锤误杀
    （vol02:157:2:4）。笔画厚（10px），够不着细线档。"""
    g = _canvas()
    g[55:65, 30:120] = 25                      # 上横
    g[130:140, 30:120] = 25                    # 底横：贴底边
    out = normalize_patch(g, stroke_width=None)
    n, _, stats, _ = __import__('cv2').connectedComponentsWithStats(out, 8)
    assert n - 1 == 2, f"底横被删了（组件数 {n-1}）"


def test_thin_line_removed_anywhere():
    """版框/界行细线（3px）不论贴不贴边都删——golden 集 031/034/036 根因。"""
    import cv2
    g = _canvas()
    g[40:105, 40:105] = 235
    cv2.rectangle(g, (45, 45), (105, 105), 25, 8)   # 主体：厚笔画方框
    g[118:121, 10:145] = 25                    # 中下部一条细横线，不贴边
    out = normalize_patch(g, stroke_width=None)
    ys, xs = np.nonzero(out)
    # 细线若保留，归一图高度会被它撑满；删除后墨迹接近方形
    hh = ys.max() - ys.min() + 1
    ww = xs.max() - xs.min() + 1
    assert abs(hh - ww) <= hh * 0.25, f"细线残留（h={hh} w={ww}）"


def test_crossing_vline_removed():
    """贯穿字身的界行竖线（不贴左右边）也要删——golden 036。"""
    import cv2
    g = _canvas()
    cv2.rectangle(g, (45, 45), (110, 110), 25, 9)
    g[3:137, 70:73] = 25                       # 3px 竖线纵贯，居中
    # 竖线与方框相交会连通——把线挪到不相交的位置
    g2 = _canvas()
    cv2.rectangle(g2, (30, 45), (90, 110), 25, 9)
    g2[3:137, 120:123] = 25                    # 纵贯竖线，在主体右侧
    out = normalize_patch(g2, stroke_width=None)
    ys, xs = np.nonzero(out)
    ww = xs.max() - xs.min() + 1
    hh = ys.max() - ys.min() + 1
    assert ww <= hh * 1.3, f"竖线残留把宽度撑开（h={hh} w={ww}）"


def test_lone_hbar_char_survives():
    """「一」自己就是主体（最大组件），细线档的护栏必须保它。"""
    g = _canvas()
    g[65:74, 25:130] = 25
    out = normalize_patch(g, stroke_width=None)
    assert out.sum() > 100


def test_padding_band_debris_removed_but_core_dot_kept():
    """padding 带小残片删；核心区里的游离点画（之/亦的点）保留。"""
    g = _canvas()
    g[50:105, 45:105] = 25                     # 主体大块
    g[3:9, 60:80] = 25                         # 顶部 padding 带里的邻字残片
    g[28:36, 70:78] = 25                       # 核心区上部的游离点（之/文 的点）
    out = normalize_patch(g, stroke_width=None)
    n, _, stats, _ = __import__('cv2').connectedComponentsWithStats(out, 8)
    assert n - 1 == 2, f"应保留主体+点共 2 个组件，实得 {n-1}"


def test_thin_line_position_guard():
    """细线判据带位置守卫：字身中部的细长横是笔画，不是版框。

    实锤 vol01:26:3:5「壽」——中部一条磨损印细（3~4px）、又断开、又跨
    半宽的真横，被位置无关的细线判据当界行删掉（用户在库页面上看出
    「短笔画被消掉」）。守卫后：外带的竖界行照删，中部细横必须留。
    """
    import numpy as np
    from open_guji_cv.clustering.normalize import remove_edge_specks

    h = w = 120
    img = np.zeros((h, w), dtype=np.uint8)
    # 主体：一个厚笔画的方框（最大组件）
    img[20:100, 30:38] = 1
    img[20:28, 30:90] = 1
    # 中部细长横（厚 3px、跨 70px > 0.5w）——真笔画，必须保留
    img[58:61, 25:95] = 1
    # 贴右边的细竖线（界行）——照删
    img[5:115, 114:117] = 1
    out = remove_edge_specks(img)
    assert out[59, 60] == 1, "字身中部的细横被误删"
    assert out[60, 115] == 0, "外带的竖界行没删掉"


# ── 细线规则的相对笔宽护栏（2026-11-17，全唐文字形库 569 例残图）──────────────

def _huai_like(h=200, w=196):
    """仿全唐文「懷」的紧框图块：右边一个厚实的主体，左边一根 7px 粗、几乎通高、
    自成连通体的竖（忄 的竖）。图块 200px 时旧的绝对上限是 8.8px。"""
    img = np.zeros((h, w), dtype=np.uint8)
    img[10:190, 70:80] = 1                     # 主体：几根 8～10px 的笔画连成一块
    img[10:20, 70:190] = 1
    img[95:104, 70:190] = 1
    img[180:190, 70:190] = 1
    img[10:190, 180:190] = 1
    img[6:192, 22:29] = 1                      # 忄 的竖：7px 粗，落在左外带
    return img


def test_thin_radical_stroke_is_kept():
    """与字身笔画同一量级的偏旁竖不是界行（懷 的忄，v2:009:95:7:11 等）。"""
    from open_guji_cv.clustering.normalize import remove_edge_specks
    img = _huai_like()
    out = remove_edge_specks(img)
    assert out[100, 25] == 1, "忄 的竖被当界行删了"
    # 关掉护栏＝旧行为，竖会被删——证明这条测试测的就是护栏
    old = remove_edge_specks(img, line_stroke_ratio=None)
    assert old[100, 25] == 0


def test_bottom_hbar_of_tight_crop_is_kept():
    """宣／望 的底横：7px 粗、贴底、与上面不相连，旧上限下被删（v2:009:145:8:17）。"""
    from open_guji_cv.clustering.normalize import remove_edge_specks
    img = np.zeros((181, 200), dtype=np.uint8)
    img[5:15, 20:180] = 1                      # 宝盖
    img[5:60, 20:30] = 1
    img[5:60, 170:180] = 1
    img[160:167, 4:196] = 1                    # 底横，自成连通体
    out = remove_edge_specks(img)
    assert out[163, 100] == 1, "底横被当版框删了"
    assert remove_edge_specks(img, line_stroke_ratio=None)[163, 100] == 0


def test_real_frame_line_still_removed_at_fine_scale():
    """真界行照删：200px 图块里一根 3px、贴边通高的线，主体笔画 9px。"""
    from open_guji_cv.clustering.normalize import remove_edge_specks
    img = _huai_like()
    img[0:200, 193:196] = 1                    # 贴右缘的界行
    out = remove_edge_specks(img)
    assert out[100, 194] == 0, "界行没删掉"
    assert out[100, 25] == 1


def test_stroke_width_px():
    from open_guji_cv.clustering.normalize import stroke_width_px
    img = np.zeros((60, 60), dtype=np.uint8)
    img[10:50, 20:28] = 1                      # 8px 粗的竖
    img[28:31, 0:60] = 1                       # 3px 的细线，面积小，拉不动中位数
    assert stroke_width_px(img) == 8.0
    assert stroke_width_px(np.zeros((8, 8), dtype=np.uint8)) == 0.0


def test_inner_pad_debris_knob(monkeypatch):
    """`PAD_DEBRIS_INNER_AREA_RATIO`：不贴边的小块另设上限（缺省不开）。"""
    from open_guji_cv.clustering import normalize as N
    monkeypatch.setattr(N, "STROKE_KEEP", None)          # 只测这个旋钮，关掉「像笔画的小块不删」
    img = _huai_like()
    img[60:100, 2:14] = 1                      # 忄 的左点：离左缘 2px，不贴边；面积约为主体的 7%
    assert N.remove_edge_specks(img)[80, 8] == 0          # 当 padding 带碎屑删
    monkeypatch.setattr(N, "PAD_DEBRIS_INNER_AREA_RATIO", 0.05)
    assert N.remove_edge_specks(img)[80, 8] == 1
    img[60:100, 0:14] = 1                      # 贴到左缘：照旧按 0.25 删
    assert N.remove_edge_specks(img)[80, 8] == 0


def test_side_dot_of_radical_is_kept():
    """忄 的左点（贴图块左缘、落在外带、面积小）是真笔画，规则 3 和 `_drop_stray_components`
    都不该删：它和字的笔画一样粗、细长、紧挨字身（`STROKE_KEEP`，2026-11-17 第二轮）。"""
    from open_guji_cv.clustering import normalize as N
    for x0 in (0, 2):                           # 贴边、不贴边都留
        img = _huai_like()
        img[60:100, x0:x0 + 12] = 1
        assert N.remove_edge_specks(img)[80, x0 + 6] == 1
        assert N._drop_stray_components(N.remove_edge_specks(img))[80, x0 + 6] == 1


def test_small_debris_is_still_removed(monkeypatch):
    """护栏只放过像笔画的：近方的小块、比笔画细得多的小块、离字身远的小块照删。"""
    from open_guji_cv.clustering import normalize as N
    sw = N.stroke_width_px(_huai_like())
    blob = _huai_like(); blob[4:14, 2:12] = 1                  # 近方小块（长宽比 1）
    assert N.remove_edge_specks(blob)[8, 6] == 0
    thin = _huai_like(); thin[60:100, 2:5] = 1                 # 3px 细条，远细于笔宽
    assert sw >= 8 and N.remove_edge_specks(thin)[80, 3] == 0
    monkeypatch.setattr(N, "STROKE_KEEP", None)                # 关掉护栏回到旧行为
    dot = _huai_like(); dot[60:100, 0:12] = 1
    assert N.remove_edge_specks(dot)[80, 6] == 0


# ── 护栏四「靠身横线保留」BODY_LINE_KEEP（2026-12-22，缺省关）──────────
def _kangxi_like():
    """康熙宋体式：横细竖粗。主体＝竖＋底横（9px 粗），顶上悬着一条 4px 的细顶横。"""
    img = np.zeros((120, 120), dtype=np.uint8)
    img[18:100, 55:64] = 1                     # 竖
    img[92:100, 20:100] = 1                    # 底横（与竖相连）
    img[10:14, 30:90] = 1                      # 细顶横，自成连通体、离主体 4px
    return img


def test_body_line_keep_default_off_still_strips_thin_top_bar():
    from open_guji_cv.clustering import normalize as N
    assert N.BODY_LINE_KEEP is None
    assert N.remove_edge_specks(_kangxi_like())[12, 60] == 0


def test_body_line_keep_retains_bar_adjacent_to_body(monkeypatch):
    from open_guji_cv.clustering import normalize as N
    monkeypatch.setattr(N, "BODY_LINE_KEEP", (0.7, 1.2, 1.2))
    img = _kangxi_like()
    assert N.remove_edge_specks(img)[12, 60] == 1, "靠身的细顶横应保留"
    # 底横缺省不保（贴字底的八角框底边分不开）：把 _kangxi_like 的顶横挪到底部
    bot = np.zeros((120, 120), dtype=np.uint8)
    bot[8:100, 55:64] = 1; bot[8:16, 20:100] = 1; bot[104:108, 30:90] = 1
    assert N.remove_edge_specks(bot)[106, 60] == 0
    monkeypatch.setattr(N, "BODY_LINE_KEEP_BOTTOM", True)
    assert N.remove_edge_specks(bot)[106, 60] == 1
    monkeypatch.setattr(N, "BODY_LINE_KEEP_BOTTOM", False)
    img[112:115, 0:120] = 1                    # 整幅横贯、离主体 12px 的版框：照删
    assert N.remove_edge_specks(img)[113, 60] == 0


def test_body_line_keep_far_or_overlong_line_removed(monkeypatch):
    from open_guji_cv.clustering import normalize as N
    monkeypatch.setattr(N, "BODY_LINE_KEEP", (0.7, 1.2, 1.2))
    img = _kangxi_like()
    img[10:14, 30:90] = 0
    img[1:5, 0:120] = 1                        # 比主体宽 1.5 倍的线（主体宽 80）
    assert N.remove_edge_specks(img)[3, 60] == 0
    img[1:5, 0:120] = 0
    img[1:5, 30:90] = 1                        # 离主体 13px（> 1.2 倍笔宽）
    assert N.remove_edge_specks(img)[3, 60] == 0
