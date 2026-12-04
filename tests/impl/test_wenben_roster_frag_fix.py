"""row_segment 书级开关 roster_frag_fix：题署列块数碰巧等于字数、实则碎块并字（汉书 01 册 65:2「列傳第二十二」类）。"""
import numpy as np

from open_guji_cv.impl.wenben.roster_segment import RosterColumn, RosterItem, refit_column
from open_guji_cv.steps.row_segment import RowSegmentParams


def _col():
    """列图：列、傳、第 三个整字块；「二」上横（20px）单成一块；下一块＝「二」下横＋「十」（并字）；末位「二」。"""
    ink = np.zeros((900, 120), bool)
    for y0, y1 in ((10, 130), (140, 260), (270, 390)):
        ink[y0:y1, 20:100] = True
    ink[400:420, 20:100] = True            # 「二」上横（碎块）
    ink[430:450, 20:100] = True            # 「二」下横
    ink[480:600, 55:65] = True             # 「十」竖
    ink[530:540, 20:100] = True            # 「十」横
    ink[700:720, 20:100] = True            # 末位「二」上横
    ink[740:760, 20:100] = True            # 末位「二」下横
    items = [RosterItem(y0=a, x0=20, y1=b, x1=100) for a, b in
             ((10, 130), (140, 260), (270, 390), (400, 420), (430, 600), (700, 760))]
    return ink, RosterColumn(items=items, em=120.0, flags=["roster"]) if _has_flags() else RosterColumn(items=items, em=120.0)


def _has_flags():
    import inspect
    return "flags" in inspect.signature(RosterColumn).parameters


def test_default_on_and_not_in_dump():
    assert RowSegmentParams().roster_frag_fix is True            # 缺省开
    assert "roster_frag_fix" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(roster_frag_fix=False).model_dump()["roster_frag_fix"] is False


def test_off_keeps_fragment_blocks():
    ink, rc = _col()
    assert refit_column(rc, ink, "列傳第二十二", em=120.0) is False
    assert len(rc.items) == 6 and rc.items[3].y1 - rc.items[3].y0 == 20


def test_on_merges_fragment_and_resplits():
    ink, rc = _col()
    assert refit_column(rc, ink, "列傳第二十二", em=120.0, frag_fix=True) is True
    assert len(rc.items) == 6
    ys = sorted((it.y0, it.y1) for it in rc.items)
    assert ys[3][1] - ys[3][0] > 0.3 * 120          # 「二」不再是 20px 碎块
    assert "roster_ref_refit" in rc.flags


def test_on_leaves_correct_column_alone():
    ink, rc = _col()
    rc.items = [RosterItem(y0=a, x0=20, y1=b, x1=100) for a, b in
                ((10, 130), (140, 260), (270, 390), (400, 450), (480, 600), (700, 760))]
    assert refit_column(rc, ink, "列傳第二十二", em=120.0, frag_fix=True) is False


def test_keben_impl_has_no_frag_fix_param():
    """刻本职名实现（殿本等）没有 frag_fix 参数：row_segment 不传，开着也不走这条路径、产物不变。"""
    import inspect

    from open_guji_cv.impl.keben import roster_segment as keben
    from open_guji_cv.impl.wenben import roster_segment as wenben
    assert "frag_fix" not in inspect.signature(keben.segment_roster_page).parameters
    assert "frag_fix" in inspect.signature(wenben.segment_roster_page).parameters
