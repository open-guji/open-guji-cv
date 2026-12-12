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
