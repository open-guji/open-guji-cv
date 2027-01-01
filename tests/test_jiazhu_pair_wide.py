"""`jiazhu_pair_wide_aspect`（2026-12-10，CV2；全唐文「字｜闕」并排两小字被当左右结构整字摘出段）与 `cell_aspect_ring` 的单测。"""
import numpy as np

from open_guji_cv.gates.cell_foreign import ring_ink
from open_guji_cv.impl.keben import jiazhu_split as js


def _pair_patch(w_each=100, h=120, gap=20, pad=8):
    """白底，左右各一块实心方墨（上下通到格高）＝两个并排小字的几何；宽高比 (2*w_each+gap)/h。"""
    W = 2 * w_each + gap + 2 * pad
    p = np.full((h, W), 255, np.uint8)
    p[:, pad:pad + w_each] = 0
    p[:, pad + w_each + gap:pad + 2 * w_each + gap] = 0
    return p


def test_wide_pair_not_whole_char_when_enabled():
    p = _pair_patch()
    assert js._ink_aspect(p) > 1.5
    assert js.pair_is_whole_char(p) is True                      # 旧行为：两半通高、无白带 → 整字
    assert js.pair_is_whole_char(p, wide_aspect=1.5) is False    # 开关开：扁到不像一个字
    assert js.pair_is_whole_char(p, wide_aspect=0.0) is True     # 0＝关，逐字节同旧


def test_square_char_still_whole_char():
    p = _pair_patch(w_each=50, gap=6)                            # 近方（左右结构）
    assert js._ink_aspect(p) < 1.5
    assert js.pair_is_whole_char(p, wide_aspect=1.5) is True


def test_ink_left():
    p = np.full((50, 100), 255, np.uint8)
    p[:, 60:90] = 0
    assert abs(js._ink_left(p) - 0.60) < 0.02
    assert js._ink_left(np.full((50, 100), 255, np.uint8)) == 1.0


def test_ring_ink():
    g = np.full((100, 100), 255, np.uint8)
    box = (40, 40, 60, 60)
    assert ring_ink(g, box, 3) == 0.0
    g[38:62, 38:62] = 0                                          # 框外 2px 一圈全黑
    g[40:60, 40:60] = 255
    assert ring_ink(g, box, 3) > 0.5


def test_wide_pair_like_needs_clear_waist():
    """笔画相连的宽单字（中缝不白）不是并排两字；中缝全白的才是（QTW 12-10 抽看：115:62:7「遺」被拆）。"""
    import numpy as np
    from open_guji_cv.impl.keben import jiazhu_split as js
    pair = np.full((200, 350), 255, np.uint8)
    pair[20:180, 20:150] = 0
    pair[20:180, 200:330] = 0           # 两块之间 50px 全白
    assert js.wide_pair_like(pair, 128, 1.4)
    joined = pair.copy()
    joined[90:130, :] = 0               # 横贯中缝的粗笔
    joined[20:180, 170:190] = 0         # 竖连中缝
    assert not js.wide_pair_like(joined, 128, 1.4)


def test_split_balanced_one_sided_ink():
    """缝两侧都有字才算真并排；只有一侧有字（后汉书 10:3:6：整宽字被偏心缝劈成窄条）不是。"""
    import numpy as np
    from open_guji_cv.impl.keben import jiazhu_split as js
    pair = np.full((200, 200), 255, np.uint8)
    pair[20:180, 10:90] = 0
    pair[20:180, 110:190] = 0
    assert js.split_balanced(pair, 100)
    one = np.full((200, 200), 255, np.uint8)
    one[20:180, 5:190] = 0                  # 整宽字
    assert not js.split_balanced(one, 38)   # 缝在 19%：左侧只有 ~18% 的墨


def _note_pair(t, h=94, w=190):
    """并排两小字，笔画宽 t；右字外有书名框。"""
    p = np.full((h, w), 255, np.uint8)
    for x in (12, 108):
        for y in range(20, 78, 3 * t + 6):
            p[y:y + t, x:x + 70] = 0
        p[20:80, x + 33:x + 33 + t] = 0
    return p


def test_thin_pair_seam_finds_two_small_chars():
    from open_guji_cv.impl.keben.jiazhu_split import thin_pair_seam
    cx = thin_pair_seam(_note_pair(3), 94)
    assert cx is not None and 82 <= cx <= 108
    assert thin_pair_seam(_note_pair(9), 94) is None      # 粗笔画＝字头大字，不拆
    solo = np.full((94, 190), 255, np.uint8)
    solo[20:75, 70:120:9] = 0                              # 居中单行小字
    assert thin_pair_seam(solo, 94) is None
