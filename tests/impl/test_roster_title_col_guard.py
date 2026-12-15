"""row_segment.roster_title_dp 开时题名列按列生效的两道守卫（`RowSegmentStep._title_col_guard`，后汉书 2026-12-15）。"""
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.steps.row_segment import RowSegmentStep


def _col(c: int, n: int, kind: str = "char") -> ColumnCells:
    cells = [CellRec(slot=i + 1, pos=i + 1, y0=i * 100.0, y1=(i + 1) * 100.0, x0=0, x1=100, kind=kind, order=i + 1) for i in range(n)]
    return ColumnCells(col=c, ok=True, n_body_slots=n, cells=cells)


def _header_cols(refs, anchor=None, loose=False):
    from open_guji_cv.impl.wenben.roster_segment import header_cols
    return header_cols(refs, anchor=anchor, loose=loose)


class _Step(RowSegmentStep):
    """`_run_roster` 换成桩：不丢印块（keep_seal）时给整理本字数那么多格，丢印块的老办法给 0 格。"""
    calls: list = []

    def _run_roster(self, ctx, p, page, gate, wins, only=None, despeckle=None, chen_fallback=False, keep_seal=False):
        type(self).calls.append((sorted(only or []), keep_seal))
        return PageCells(page=page, period=100.0, ref_w=100.0, columns=[_col(c, 5 if keep_seal else 0) for c in sorted(only or [])])


def _guard(refs, got, grid_n, hkw):
    st = _Step.__new__(_Step)
    _Step.calls = []
    pc = PageCells(page=1, period=100.0, ref_w=100.0, columns=[_col(c, n) for c, n in grid_n.items()])
    return st._title_col_guard(None, None, 1, None, None, pc, got, refs, set(), _header_cols, hkw)


def test_zero_cell_title_column_rebuilt_without_seal_drop():
    # 印框过大把整列题名当印文丢光（0 格）：重切不丢印块，恰好＝整理本字数才采用
    refs = {1: "後漢書卷六", 2: "宋宣城太守范煜撰"}
    got = {1: _col(1, 0)}
    out = _guard(refs, got, {1: 21, 2: 21}, {"anchor": "後漢書"})
    assert _Step.calls == [([1], True)]
    assert len(out[1].cells) == 5


def test_rebuild_not_adopted_when_count_still_wrong():
    refs = {1: "後漢書卷六十"}                 # 6 字，桩只给 5 格
    out = _guard(refs, {1: _col(1, 0)}, {1: 21}, {"anchor": "後漢書"})
    assert len(out[1].cells) == 0              # 保持原样


def test_loose_only_column_needs_grid_cut_wrong_and_count_right():
    refs = {1: "志第一律歴上", 2: "志第二律歴中", 3: "志第三律歴下"}
    hkw = {"anchor": "後漢書", "loose": True}
    got = {1: _col(1, 6), 2: _col(2, 6), 3: _col(3, 5)}
    out = _guard(refs, got, {1: 6, 2: 7, 3: 7}, hkw)
    assert 1 not in out       # 格网切格数本来就对（6＝6）：不动
    assert 2 in out           # 格网切 7≠6、职名分支 6＝6：采用
    assert 3 not in out       # 职名分支 5≠6：不采用


def test_anchor_column_kept_as_before_even_if_count_differs():
    refs = {1: "後漢書卷六", 2: "志第一律歴上"}
    got = {1: _col(1, 5)}
    out = _guard(refs, got, {1: 5}, {"anchor": "後漢書", "loose": True})
    assert 1 in out
