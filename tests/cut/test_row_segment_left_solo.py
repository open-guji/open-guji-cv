"""row_segment.jiazhu_left_solo（左行单行小注，CV2 2026-12-22）：只有左行有字的连续段不发假 a 格、写列旗。"""
import numpy as np
from types import SimpleNamespace as NS

from open_guji_cv.steps.row_segment import RowSegmentParams, _left_solo_runs

THR = 128


class _Cell:
    """同真 Cell：sub 由 kind 推出，只读。"""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    @property
    def sub(self):
        return self.kind[-1] if str(self.kind).startswith("jiazhu_") else None


def _cell(slot, sub, x0, x1, y0, y1, ink=0.13, gap=None):
    return _Cell(slot=slot, kind=f"jiazhu_{sub}", x0=float(x0), x1=float(x1), y0=float(y0), y1=float(y1),
                 ink_ratio=ink, gap_center=gap)


def _col(n_slots, left_slots, h=100, w=200, a_slots=(), lone_a_slots=()):
    """n_slots 格的列图：left_slots 左半（x 20..70）有大块墨；a_slots 右半（x 120..170）有字。"""
    img = np.full((n_slots * h, w), 255, np.uint8)
    cells = []
    for s in range(1, n_slots + 1):
        y0, y1 = (s - 1) * h, s * h
        if s in left_slots:
            img[y0 + 20:y0 + 80, 20:70] = 0
        if s in a_slots:
            img[y0 + 20:y0 + 80, 120:170] = 0
        if s in lone_a_slots:                           # 左行的字，发成了宽 a 格（x0 往左伸）
            img[y0 + 20:y0 + 80, 20:70] = 0
            cells.append(_cell(s, "a", 10, 195, y0, y1, ink=0.05, gap=100))
            continue
        cells.append(_cell(s, "b", 5, 100, y0, y1, gap=100))
        cells.append(_cell(s, "a", 100, 195, y0, y1, gap=100, ink=0.13 if s in a_slots else 0.01))
    return img, NS(cells=cells)


def test_run_of_b_only_drops_fake_a_and_flags():
    img, r = _col(8, left_slots=set(range(1, 9)), a_slots={1, 2})
    runs = _left_solo_runs(r, img, THR)
    assert runs == [(3, 8)]
    assert not any(c.sub == "a" and c.slot >= 3 for c in r.cells)
    assert sum(c.sub == "b" for c in r.cells) == 8 and sum(c.sub == "a" for c in r.cells) == 2


def test_lone_wide_a_with_left_ink_becomes_b():
    img, r = _col(8, left_slots=set(range(1, 9)), a_slots={1, 2}, lone_a_slots={5})
    runs = _left_solo_runs(r, img, THR)
    assert runs == [(3, 8)]
    c5 = [c for c in r.cells if c.slot == 5]
    assert len(c5) == 1 and c5[0].sub == "b" and c5[0].kind == "jiazhu_b"


def test_short_run_and_normal_pairs_untouched():
    img, r = _col(6, left_slots=set(range(1, 7)), a_slots={1, 2, 3, 4, 5, 6})
    n = len(r.cells)
    assert _left_solo_runs(r, img, THR) == [] and len(r.cells) == n
    img, r = _col(6, left_slots=set(range(1, 7)), a_slots={1, 2, 3})        # 只剩 3 格只有左行 < 4
    n = len(r.cells)
    assert _left_solo_runs(r, img, THR) == [] and len(r.cells) == n


def test_param_default_off_not_dumped():
    p = RowSegmentParams()
    assert p.jiazhu_left_solo is False and "jiazhu_left_solo" not in p.model_dump()
    assert RowSegmentParams(jiazhu_left_solo=True).model_dump().get("jiazhu_left_solo") is True


def test_left_line_only_shape():
    from open_guji_cv.impl.keben.jiazhu_split import left_line_only
    left = np.full((100, 200), 255, np.uint8); left[20:80, 20:90] = 0
    whole = np.full((100, 200), 255, np.uint8); whole[20:80, 10:190] = 0
    right = np.full((100, 200), 255, np.uint8); right[20:80, 110:180] = 0
    assert left_line_only(left, THR) and not left_line_only(whole, THR) and not left_line_only(right, THR)
