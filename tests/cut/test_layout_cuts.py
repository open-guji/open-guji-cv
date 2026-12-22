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


def _anchored(**kw):
    return _row(top_y=756.0, **kw)


def test_top_anchor_shifts_cuts_by_top_y_difference():
    """页坐标顶锚：表行带 top_y，格线按「表的 top_y − 现在的 top_y」平移，不再看列图高（全唐文 001 p51:5，top_y 756→738）。"""
    r = _anchored()
    assert _layout_cuts(r, 1018, 0, 738.0) == [18.0, 218.0, 418.0, 618.0, 818.0, 1018.0]        # 顶端上提 18：下移 18
    assert _layout_cuts(r, 1000, 0, 756.0) == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0]           # 顶没动：原样
    assert _layout_cuts(r, 1030, 0, 756.0) == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0]           # 只底端变高（dev 5 页）：照套
    assert _layout_cuts(r, 1000, 0, 776.0) is None                                                # 顶端下移 20：首条跑到列图顶之上，不套


def test_top_anchor_rejects_out_of_range_or_unfit():
    r = _anchored()
    assert _layout_cuts(r, 900, 0, 756.0) is None                                                 # 底端变矮到末条之上：不套
    assert _layout_cuts(r, 1000, 0, 756.0 - 401) is None                                          # 平移过大：不套
    assert _layout_cuts(r, 1000, 0, None) == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0]            # 没给现 top_y：按旧规矩（列图高）
    assert _layout_cuts(r, 1018, 0, None) is None
    assert _layout_cuts(_row(), 1018, 0, 738.0) is None                                            # 表行没有 top_y：旧规矩，不平移
