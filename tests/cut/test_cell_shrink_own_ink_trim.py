"""cell_shrink.own_ink_trim：整块连通墨判归属，只抹探进框的邻字细笔画，只收被抹的墨探出的那几边。"""
import numpy as np

from open_guji_cv.steps.cell_shrink import OWN_INK_TRIM, CellShrinkParams, _column_comps, _own_ink_trim


class _Cell:
    y0, y1 = 100.0, 200.0        # 格高 100


BOX = (5, 70, 65, 230)


def _run(img):
    x0, y0, x1, y1 = BOX
    patch = img[y0:y1, x0:x1].copy()
    return _own_ink_trim(img, patch, tuple(float(v) for v in BOX), _Cell(), _column_comps(img))


def _img():
    img = np.full((300, 70), 255, np.uint8)
    img[100:150, 15:55] = 0      # 本字
    return img


def test_default_on():
    assert OWN_INK_TRIM is True                         # 已收成代码常量（开关清理 12-23）
    assert "own_ink_trim" not in CellShrinkParams().model_dump()


def test_drops_neighbor_stroke_and_only_shrinks_touched_side():
    img = _img()
    img[10:95, 28:30] = 0        # 邻字细笔画：质心 y≈52 在本格外，大半在框外（框起 y=70）
    q, nb = _run(img)
    assert nb == (5.0, 100.0, 65.0, 230.0)   # 只收上边，左右下边留原位
    assert q.shape == (130, 60)


def test_untouched_sides_keep_original_edge():
    img = _img()
    img[10:95, 28:30] = 0        # 只有上边探进邻字笔画：左右下边（含本来比墨宽的留白）不动
    _, nb = _run(img)
    assert (nb[0], nb[2], nb[3]) == (5.0, 65.0, 230.0)


def test_keeps_small_specks():
    img = _img()
    img[70:75, 5:8] = 0          # 污点：高 5 < 12，保留
    _, nb = _run(img)
    assert nb == tuple(float(v) for v in BOX)
