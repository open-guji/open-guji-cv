"""row_segment.roster_title_dp：题名列块数＝字数但切线落在字内（后汉书册09「後漢書卷三十六」「書」被劈成聿｜日）。"""
import numpy as np

from open_guji_cv.impl.wenben.roster_segment import RosterColumn, RosterItem, refit_column
from open_guji_cv.steps.row_segment import RowSegmentParams

CH = ((20, 140), (150, 270), (280, 400), (410, 525), (540, 630), (645, 755), (765, 870))   # 字块（真）


def _col(items_y):
    ink = np.zeros((900, 120), bool)
    for a, b in CH:
        ink[a:b, 20:100] = True
    ink[335:345, 20:100] = False           # 「書」中间一条白缝（字内空隙，比字间白缝窄不了多少）
    items = [RosterItem(y0=a, x0=20, y1=b, x1=100) for a, b in items_y]
    return ink, RosterColumn(items=items, em=120.0)


def test_default_off_and_not_in_dump():
    assert RowSegmentParams().roster_title_dp is False
    assert "roster_title_dp" not in RowSegmentParams().model_dump()


def test_off_keeps_wrong_cuts():
    # 現状：書被劈——第3块只到白缝，第4块带着书的下半和卷
    cur = ((20, 140), (150, 270), (280, 335), (345, 525), (540, 630), (645, 755), (765, 870))
    ink, rc = _col(cur)
    assert refit_column(rc, ink, "後漢書卷三十六", em=120.0) is False


def test_on_resplits_at_char_gap():
    cur = ((20, 140), (150, 270), (280, 335), (345, 525), (540, 630), (645, 755), (765, 870))
    ink, rc = _col(cur)
    assert refit_column(rc, ink, "後漢書卷三十六", em=120.0, title_dp=True) is True
    assert len(rc.items) == 7
    ys = sorted((it.y0, it.y1) for it in rc.items)
    assert all(abs(a - b) <= 12 for (a, _), (b, _) in zip(ys, CH))


def test_on_leaves_correct_column_alone():
    ink, rc = _col(CH)
    assert refit_column(rc, ink, "後漢書卷三十六", em=120.0, title_dp=True) is False
