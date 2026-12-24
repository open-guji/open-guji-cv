"""格位表人定格线 `cuts`（row_segment._layout_cuts）的校验：格数照线、列图高对不上或线乱序就不套。"""
from open_guji_cv.steps.row_segment import LAYOUT_CUTS_H_TOL, _layout_cuts


def _row(**kw):
    r = {"slots": [1, 2, 3], "notes": [], "half": [], "raised": 0, "col_h": 1000,
         "cuts": [0, 200, 400, 600, 800, 1000]}
    r.update(kw)
    return r


def test_ok_gives_lines():
    assert _layout_cuts(_row(), 1000, 0) == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0]


def test_col_h_tolerance():
    assert _layout_cuts(_row(), 1000 + LAYOUT_CUTS_H_TOL, 0) is not None
    assert _layout_cuts(_row(), 1000 + LAYOUT_CUTS_H_TOL + 1, 0) is None


def test_missing_col_h_or_bad_order():
    r = _row()
    del r["col_h"]
    assert _layout_cuts(r, 1000, 0) is None
    assert _layout_cuts(_row(cuts=[0, 200, 200, 600]), 1000, 0) is None


def test_slots_must_fit():
    # 5 格装不下表的 6 号格
    assert _layout_cuts(_row(slots=[1, 6]), 1000, 0) is None
    # 抬头 1 格时正文只剩 4 格
    assert _layout_cuts(_row(slots=[-1, 1, 5]), 1000, 1) is None
    assert _layout_cuts(_row(slots=[-1, 1, 4]), 1000, 1) is not None


class _Map:
    """假的 ColumnMapper：页 y ＝ top + y*scale（列中线处）。"""

    def __init__(self, top, scale=1.0):
        self.top, self.scale = top, scale

    def to_page_tl(self, x, y):
        return (x, self.top + y * self.scale)


def _anchored(top=756.0, scale=1.0, **kw):
    base = _row(**kw)
    base["cuts_page"] = [top + y * scale for y in base["cuts"]]
    return base


def test_page_anchor_follows_column_window_change():
    """页坐标锚：表行带 cuts_page，格线按现在的列窗换回列图 y，不再看列图高（全唐文 001 p51:5 顶端上提 18px、dev 5 页只底端变）。"""
    r = _anchored(756.0)
    assert _layout_cuts(r, 1018, 0, _Map(738.0), 100.0) == [18.0, 218.0, 418.0, 618.0, 818.0, 1018.0]   # 顶端上提 18：下移 18
    assert _layout_cuts(r, 1000, 0, _Map(756.0), 100.0) == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0]    # 几何没变：表里原值
    assert _layout_cuts(r, 1030, 0, _Map(756.0), 100.0) == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0]    # 只底端变高：照套
    got = _layout_cuts(r, 1000, 0, _Map(756.0, 1.02), 100.0)                                               # 左右线斜率变：y 比例变
    assert got is not None and abs(got[-1] - 1000 / 1.02) < 0.1 and abs(got[1] - 200 / 1.02) < 0.1
    assert _layout_cuts(r, 1000, 0, _Map(776.0), 100.0) is None                                            # 列窗顶下移 20：首条在列图顶之上，不套


def test_page_anchor_rejects_out_of_range_or_unfit():
    r = _anchored(756.0)
    assert _layout_cuts(r, 900, 0, _Map(756.0), 100.0) is None                                            # 列图底在末条之上：不套
    assert _layout_cuts(r, 1000, 0, None, None) == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0]              # 没给 mapper：按旧规矩（列图高）
    assert _layout_cuts(r, 1018, 0, None, None) is None
    assert _layout_cuts(_row(), 1018, 0, _Map(738.0), 100.0) is None                                       # 表行没有 cuts_page：旧规矩，不平移
    bad = dict(_anchored(756.0), cuts_page=[1, 2, 3])
    assert _layout_cuts(bad, 1000, 0, _Map(756.0), 100.0) is None                                         # 页坐标条数对不上：不套
