"""题名列「後漢書卷三」：三字粘成一带被匀切、書下半单成一块，五块对五字却错位（CV2 2026-12-12）。dense_refit 全列 DP 重切。"""
import numpy as np

from open_guji_cv.impl.wenben import roster_segment as rs


def _col():
    ink = np.zeros((900, 120), dtype=bool)
    # 带1 142–466（後漢聿粘连，内部只有字内笔画缝，不留白行）、日 469–509、卷 513–632、三 649–726
    for a, b in ((142, 466), (469, 509), (513, 632)):
        ink[a:b, 30:90] = True
    for y in (649, 685, 722):
        ink[y:y + 4, 20:100] = True
    ink[649:726, 58:62] = True
    return ink


def _rc():
    its = [rs.RosterItem(y0=142, y1=304, x0=30, x1=90, dense_guess=True),
           rs.RosterItem(y0=304, y1=466, x0=30, x1=90, dense_guess=True),
           rs.RosterItem(y0=469, y1=509, x0=30, x1=90), rs.RosterItem(y0=513, y1=632, x0=30, x1=90),
           rs.RosterItem(y0=649, y1=726, x0=20, x1=100)]
    return rs.RosterColumn(items=its, em=128.0)


def test_dense_refit_fixes_fragment():
    rc = _rc()
    assert rs.refit_column(rc, _col(), "後漢書卷三", em=128.0, dense_refit=True)
    ys = [(it.y0, it.y1) for it in rc.items]
    assert len(ys) == 5 and min(b - a for a, b in ys) > 60
    assert "roster_ref_refit" in rc.flags


def test_dense_refit_off_keeps_old_path():
    rc = _rc()
    before = [(it.y0, it.y1) for it in rc.items]
    rs.refit_column(rc, _col(), "後漢書卷三", em=128.0, dense_refit=False)
    assert [(it.y0, it.y1) for it in rc.items] != [(142, 265), (265, 385), (385, 509), (513, 632), (649, 726)]


def test_drop_stain_specks_keeps_near_glyph_dots_drops_far_specks():
    ink = np.zeros((600, 200), dtype=bool)
    ink[300:400, 40:140] = True          # 字主体
    ink[290:296, 20:26] = True           # 离主体近的偏旁点：留
    for y in range(20, 60, 14):          # 远处污渍碎点：丢
        ink[y:y + 6, 100:106] = True
    out = rs.drop_stain_specks(ink, 195.0)
    assert out[300:400, 40:140].all() and out[290:296, 20:26].all()
    assert not out[:100].any()


def test_segment_roster_page_em_fixed_ignored_by_default():
    import inspect
    sig = inspect.signature(rs.segment_roster_page).parameters
    assert sig["em_fixed"].default is None and sig["stain_clean"].default is False
