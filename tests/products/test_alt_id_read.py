"""备选列按 (列, alt_id) 取（跨板块接口第二节，cv #2355）：一列两份备选时取 a1、取 a2 各自正确，不互相覆盖；单份时与旧写法同。

`alt_id` 字段由第二步（CV2）加；这里用带 `alt_id` 的子类先把读口的行为钉住。
"""
from __future__ import annotations

from open_guji_cv.products.alt_id import alt_by_col, alt_col, alt_id_of
from open_guji_cv.products.alt_inherit import _spans
from open_guji_cv.products.kinds.chars import ColumnChars, PageChars
from open_guji_cv.products.kinds.read import ColumnCand, PageCand
from open_guji_cv.products.kinds.recog import ColumnMatch, PageMatch


class _AltChars(ColumnChars):
    alt_id: str = "a1"


class _AltMatch(ColumnMatch):
    alt_id: str = "a1"


class _AltCand(ColumnCand):
    alt_id: str = "a1"


def _two_alts(cls, **kw):
    return [cls(col=1, ok=True, alt_id="a1", **kw), cls(col=1, ok=True, alt_id="a2", **kw),
            cls(col=2, ok=True, alt_id="a1", **kw)]


def test_alt_by_col_picks_alt_id_without_overwrite():
    alts = _two_alts(_AltChars)
    assert alt_by_col(alts)[1] is alts[0]                    # 缺省 a1：不被同列 a2 盖掉
    assert alt_by_col(alts, "a1")[1] is alts[0]
    assert alt_by_col(alts, "a2") == {1: alts[1]}            # a2 只有 1 列有
    assert alt_by_col(alts, {1: "a2", 2: "a1"}) == {1: alts[1], 2: alts[2]}   # PageAdmit.alt_cols 新形状 {列: alt_id}
    assert alt_col(alts, 1, "a2") is alts[1] and alt_col(alts, 2, "a2") is None and alt_col(alts, 1) is alts[0]


def test_single_alt_without_alt_id_field_reads_as_a1():
    cols = [ColumnChars(col=3, ok=True)]                     # 现在的产物没有 alt_id 字段
    assert alt_id_of(cols[0]) == "a1"
    assert alt_by_col(cols) == {3: cols[0]} == {c.col: c for c in cols}      # 与旧写法逐一相同
    assert alt_by_col(None) == {} and alt_col([], 1) is None


def test_with_alt_swaps_requested_alt_id():
    for page_cls, main_cls, alt_cls in ((PageChars, ColumnChars, _AltChars), (PageMatch, ColumnMatch, _AltMatch)):
        main = [main_cls(col=1, ok=False), main_cls(col=2, ok=False)]
        a1, a2 = alt_cls(col=1, ok=True, alt_id="a1"), alt_cls(col=1, ok=True, alt_id="a2")
        pg = page_cls(page=1, columns=main, alt_columns=[a1, a2]) if page_cls is PageChars else \
            page_cls(page=1, db_fingerprint="x", columns=main, alt_columns=[a1, a2])
        assert pg.with_alt([1]).columns[0] is a1                         # 缺省 a1
        assert pg.with_alt([1], "a1").columns[0] is a1
        assert pg.with_alt([1], "a2").columns[0] is a2                   # 取 a2 不被 a1 覆盖、也不被 a2 覆盖掉 a1
        assert pg.with_alt([1], {1: "a2"}).columns[0] is a2
        assert pg.with_alt([1], "a2").columns[1] is main[1] and pg.with_alt([1]).alt_columns == []


def test_with_alt_drops_column_without_requested_alt_in_alt_own_kinds():
    main = [ColumnCand(col=1), ColumnCand(col=2)]
    a1 = _AltCand(col=1, alt_id="a1")
    pg = PageCand(page=1, columns=main, alt_columns=[a1])
    assert [c.col for c in pg.with_alt([1]).columns] == [1, 2] and pg.with_alt([1]).columns[0] is a1
    assert [c.col for c in pg.with_alt([1], "a2").columns] == [2]           # 没有 a2：丢掉，不退回读 a1 或主切法


def test_alt_inherit_spans_use_a1_not_last_copy():
    from types import SimpleNamespace as NS

    def col(alt_id, y0, y1):
        return NS(col=1, alt_id=alt_id, cells=[NS(slot=1, sub=None, y0=y0, y1=y1)])
    a1, a2 = col("a1", 0, 10), col("a2", 50, 60)
    assert _spans(alt_by_col([a1, a2]).values())[(1, 1, "")] == (0.0, 10.0)
