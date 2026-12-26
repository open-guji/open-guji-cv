"""Phase 3C 统一 `{main, a1..aK}` 多候选裁决器单元测试（`best_alt_per_col` 与 `summarize_alt_winners`）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.products.kinds.recog import (
    AdmitRec,
    AlignRec,
    ColRefLen,
    ColumnAdmit,
    ColumnMatch,
    CoordRec,
    MatchRec,
    PageAdmit,
    PageAlignRef,
    PageMatch,
)
from open_guji_cv.steps.seed_admit_altcut import best_alt_per_col, summarize_alt_winners


def _adm(col: int, items: list[tuple[bool, str, str | None, str | None, dict | None]]) -> PageAdmit:
    """items: [(admit, char, channel, sub, evidence)]"""
    chars = [
        AdmitRec(
            id=f"b:1:{col}:{i + 1}{sub or ''}",
            slot=i + 1,
            sub=sub,
            admit=admit,
            char=ch,
            channel=chan,
            evidence=dict(ev or {}),
        )
        for i, (admit, ch, chan, sub, ev) in enumerate(items)
    ]
    n_auto = sum(1 for r in chars if r.admit)
    n_rev = sum(1 for r in chars if not r.admit and "excluded" not in r.evidence)
    return PageAdmit(page=1, n_auto=n_auto, n_review=n_rev, columns=[ColumnAdmit(col=col, chars=chars)])


def _cell(slot: int, *, kind: str = "char", sub: str | None = None) -> CellRec:
    return CellRec(slot=slot, pos=slot, y0=0.0, y1=10.0, x0=0.0, x1=10.0, kind=kind, sub=sub, order=slot)


def _col_cells(col: int, alt_id: str | None, cells: list[CellRec], *, origin: str | None = None) -> ColumnCells:
    return ColumnCells(col=col, ok=True, n_body_slots=len(cells), cells=cells, alt_id=alt_id, origin=origin)


def _page_cells(alt_columns: list[ColumnCells]) -> PageCells:
    return PageCells(page=1, period=10.0, ref_w=10.0, columns=[], alt_columns=alt_columns)


def _ref_eq(col: int, n_eq: int, crl: ColRefLen | None = None, *, coord_note: str = "") -> PageAlignRef:
    chars = [
        AlignRec(id=f"b:1:{col}:{i + 1}", col=col, slot=i + 1, align_char="甲", align_op="equal")
        for i in range(n_eq)
    ]
    return PageAlignRef(
        page=1,
        chars=chars,
        coord_note=coord_note,
        col_ref_len={str(col): crl} if crl is not None else {},
    )


def _ref_coord(col: int, chars: list[str]) -> PageAlignRef:
    return PageAlignRef(
        page=1,
        coord=[CoordRec(id=f"b:1:{col}:{i + 1}", col=col, slot=i + 1, ref_char=ch) for i, ch in enumerate(chars)],
        coord_cols=[col],
    )


def _gm(col: int, chars: list[str]) -> PageMatch:
    recs = [
        MatchRec(
            id=f"b:1:{col}:{i + 1}",
            slot=i + 1,
            verdict="same",
            char=ch,
            cov=0.95,
            candidates=[(ch, 0.95)],
        )
        for i, ch in enumerate(chars)
    ]
    return PageMatch(page=1, db_fingerprint="test", columns=[ColumnMatch(col=col, ok=True, chars=recs)])


# ── ① 旧 3 元组调用（不传额外参数）完整保留 (review, -backed, idx) ─────────────────────────────
def test_legacy_three_tuple_preserves_review_backed_idx():
    col = 3
    ref = PageAlignRef(page=1)
    main = _adm(col, [(False, "x", None, None, None)] * 4)

    # 待审数：a2 (1) < a1 (2) == a3 (2) → a2 胜
    a1 = _adm(col, [(True, "甲", "match_ref", None, None)] * 2 + [(False, "甲", None, None, None)] * 2)
    a2 = _adm(col, [(True, "乙", "coord_fallback", None, None)] * 3 + [(False, "乙", None, None, None)])
    a3 = _adm(col, [(True, "丙", "match_ref", None, None)] * 2 + [(False, "丙", None, None, None)] * 2)
    assert best_alt_per_col({col: [("a1", a1, ref), ("a2", a2, ref), ("a3", a3, ref)]}, main, ref) == {col: "a2"}

    # 待审同为 1：背书 a3 (3) > a1 (1) → a3 胜
    a1_b = _adm(col, [(True, "甲", "match_ref", None, None), (True, "甲", "coord_fallback", None, None),
                      (True, "甲", "coord_fallback", None, None), (False, "甲", None, None, None)])
    a3_b = _adm(col, [(True, "丙", "match_ref", None, None)] * 3 + [(False, "丙", None, None, None)])
    assert best_alt_per_col({col: [("a1", a1_b, ref), ("a3", a3_b, ref)]}, main, ref) == {col: "a3"}

    # 待审与背书全相同：序号小者胜（a1 < a2 < a3）
    assert best_alt_per_col({col: [("a3", a3_b, ref), ("a2", a3_b, ref), ("a1", a3_b, ref)]}, main, ref) == {col: "a1"}


# ── ② 完整大藏经 (n_c, n_a, n_b) 签名下 L1 优先于 d_tot 与 review ────────────────────────────
def test_full_sig_l1_picks_a2_over_a1_with_same_or_worse_review():
    col = 5
    # 复现 side_flip：ref=(0, 20, 21), n=41
    # a1: (0, 21, 20) → d_tot=0, L1=2（review=1 更好）
    # a2: (0, 21, 21) → d_tot=1, L1=1（review=2 更差，但完整签名 L1 更小，应胜出）
    crl = ColRefLen(n=41, n_c=0, n_a=20, n_b=21, line=10, src="coord")
    ref_main = _ref_eq(col, 0, crl)
    ref_a1 = _ref_eq(col, 5, crl)
    ref_a2 = _ref_eq(col, 5, crl)
    main = _adm(col, [(False, "x", None, None, None)] * 4)

    a1_cells = [_cell(i + 1, kind="jiazhu_a", sub="a") for i in range(21)] + [
        _cell(i + 1, kind="jiazhu_b", sub="b") for i in range(20)
    ]
    a2_cells = [_cell(i + 1, kind="jiazhu_a", sub="a") for i in range(21)] + [
        _cell(i + 1, kind="jiazhu_b", sub="b") for i in range(21)
    ]
    cells = _page_cells([
        _col_cells(col, "a1", a1_cells, origin="noprior"),
        _col_cells(col, "a2", a2_cells, origin="model"),
    ])

    a1_adm = _adm(col, [(True, "甲", "match_ref", "a", None)] * 3 + [(False, "甲", None, "a", None)])
    a2_adm = _adm(col, [(True, "乙", "match_ref", "a", None)] * 2 + [(False, "乙", None, "a", None)] * 2)

    got = best_alt_per_col(
        {col: [("a1", a1_adm, ref_a1), ("a2", a2_adm, ref_a2)]},
        main,
        ref_main,
        cells=cells,
        col_ref_lens=ref_main.col_ref_len,
    )
    assert got == {col: "a2"}

    # 同样的 L1（a1: d_tot=0 vs a2: d_tot=3）时，d_tot 小的胜出
    crl2 = ColRefLen(n=17, n_c=0, n_a=8, n_b=9, line=1, src="coord")
    ref2 = _ref_eq(col, 0, crl2)
    c1 = [_cell(i + 1, kind="jiazhu_a", sub="a") for i in range(9)] + [_cell(i + 1, kind="jiazhu_b", sub="b") for i in range(8)]
    c2 = [_cell(i + 1, kind="jiazhu_a", sub="a") for i in range(10)] + [_cell(i + 1, kind="jiazhu_b", sub="b") for i in range(9)]
    cells2 = _page_cells([_col_cells(col, "a1", c1), _col_cells(col, "a2", c2)])
    assert best_alt_per_col(
        {col: [("a1", a2_adm, ref2), ("a2", a1_adm, ref2)]},
        main,
        ref2,
        cells=cells2,
        col_ref_lens=ref2.col_ref_len,
    ) == {col: "a1"}


def test_full_sig_cells_counts_blank_jiazhu_solo_and_excluded():
    col = 6
    # 目标签名：(n_c=1, n_a=2, n_b=1, n=4)
    crl = ColRefLen(n=4, n_c=1, n_a=2, n_b=1, line=5, src="coord")
    ref_main = _ref_eq(col, 0, crl)
    ref_opt = _ref_eq(col, 0, crl)
    main = _adm(col, [(False, "x", None, None, None)] * 2)

    # a1 的第 1 格在 adm 中标 excluded，扣除后 1 char + 1 jiazhu_solo + 1 a + 1 b → (1,2,1) L1=0
    a1_cells = [
        _cell(1, kind="char"),
        _cell(2, kind="char"),
        _cell(3, kind="blank"),
        _cell(4, kind="jiazhu_solo"),
        _cell(5, kind="jiazhu_a", sub="a"),
        _cell(5, kind="jiazhu_b", sub="b"),
    ]
    a1_adm = _adm(col, [
        (False, "甲", None, None, {"excluded": "human:noise"}),
        (False, "乙", None, None, None),
        (False, "丙", None, None, None),
    ])
    # a2：2 char + 1 a + 1 b → (2,1,1) L1=2（虽然 review 少仍应输给 L1=0 的 a1）
    a2_cells = [
        _cell(1, kind="char"),
        _cell(2, kind="char"),
        _cell(3, kind="jiazhu_a", sub="a"),
        _cell(3, kind="jiazhu_b", sub="b"),
    ]
    a2_adm = _adm(col, [(True, "甲", "match_ref", None, None)] * 3)
    cells = _page_cells([_col_cells(col, "a1", a1_cells), _col_cells(col, "a2", a2_cells)])

    got = best_alt_per_col(
        {col: [("a1", a1_adm, ref_opt), ("a2", a2_adm, ref_opt)]},
        main,
        ref_main,
        cells=cells,
        col_ref_lens=ref_main.col_ref_len,
    )
    assert got == {col: "a1"}


def test_l1_disabled_when_partial_untrusted_or_drifted():
    col = 5
    main = _adm(col, [(False, "x", None, None, None)] * 4)
    a1_adm = _adm(col, [(True, "甲", "match_ref", "a", None)] * 3 + [(False, "甲", None, "a", None)])
    a2_adm = _adm(col, [(True, "乙", "match_ref", "a", None)] * 2 + [(False, "乙", None, "a", None)] * 2)
    a1_cells = [_cell(i + 1, kind="jiazhu_a", sub="a") for i in range(21)] + [_cell(i + 1, kind="jiazhu_b", sub="b") for i in range(20)]
    a2_cells = [_cell(i + 1, kind="jiazhu_a", sub="a") for i in range(21)] + [_cell(i + 1, kind="jiazhu_b", sub="b") for i in range(21)]
    cells = _page_cells([_col_cells(col, "a1", a1_cells), _col_cells(col, "a2", a2_cells)])

    # 不完整签名 / 不可信 src / 行偏移 / alt line 漂移 / 缺 cells → 一律退回 review，选 a1
    cases = [
        (_ref_eq(col, 0, ColRefLen(n=41, n_c=0, n_a=None, n_b=None, line=10, src="coord")), _ref_eq(col, 0), cells),
        (_ref_eq(col, 0, ColRefLen(n=41, n_c=0, n_a=20, n_b=21, line=10, src="fallback")), _ref_eq(col, 0), cells),
        (_ref_eq(col, 0, ColRefLen(n=41, n_c=0, n_a=20, n_b=21, line=10, src="coord"), coord_note="疑似行偏移"), _ref_eq(col, 0), cells),
        (
            _ref_eq(col, 0, ColRefLen(n=41, n_c=0, n_a=20, n_b=21, line=10, src="coord")),
            _ref_eq(col, 0, ColRefLen(n=41, n_c=0, n_a=20, n_b=21, line=11, src="coord_dp")),
            cells,
        ),
        (_ref_eq(col, 0, ColRefLen(n=41, n_c=0, n_a=20, n_b=21, line=10, src="coord")), _ref_eq(col, 0), None),
    ]
    for ref_main, ref_a2, cur_cells in cases:
        got = best_alt_per_col(
            {col: [("a1", a1_adm, ref_main), ("a2", a2_adm, ref_a2)]},
            main,
            ref_main,
            cells=cur_cells,
            col_ref_lens=ref_main.col_ref_len,
        )
        assert got == {col: "a1"}


# ── ③ _ref_hits 高者胜过 _ref_hits 低者（review 相同）───────────────────────────────────────
def test_ref_hits_breaks_review_tie_in_equal_and_coord_modes():
    col = 4
    main = _adm(col, [(False, "x", None, None, None)] * 4)
    # 两个候选待审同为 1、背书同为 3
    adm = _adm(col, [(True, "甲", "match_ref", None, None)] * 3 + [(False, "甲", None, None, None)])

    # 模式 A：逐字对齐 equal（无需 libs_by_id）
    got_eq = best_alt_per_col(
        {col: [("a1", adm, _ref_eq(col, 2)), ("a2", adm, _ref_eq(col, 4)), ("a3", adm, _ref_eq(col, 3))]},
        main,
        _ref_eq(col, 1),
    )
    assert got_eq == {col: "a2"}

    # 模式 B：坐标对位 + libs_by_id（坐标字 == 字形库首位）
    ref_c = _ref_coord(col, ["甲", "乙", "丙", "丁"])
    libs = {
        "a1": _gm(col, ["甲", "戊", "戊", "戊"]),  # 1 hit
        "a2": _gm(col, ["甲", "乙", "丙", "戊"]),  # 3 hits
        "a3": _gm(col, ["甲", "乙", "戊", "戊"]),  # 2 hits
    }
    got_coord = best_alt_per_col(
        {col: [("a1", adm, ref_c), ("a2", adm, ref_c), ("a3", adm, ref_c)]},
        main,
        ref_c,
        libs_by_id=libs,
    )
    assert got_coord == {col: "a2"}

    # 无 libs_by_id 时 coord 命中全为 0 → 退回旧平局规则，序号小的 a1 胜
    assert best_alt_per_col(
        {col: [("a1", adm, ref_c), ("a2", adm, ref_c)]},
        main,
        ref_c,
    ) == {col: "a1"}


# ── ④ summarize_alt_winners 只读统计 ─────────────────────────────────────────────────────────
def test_summarize_alt_winners_counts_by_origin_and_pool():
    cells = _page_cells([
        _col_cells(1, "a1", [], origin="model"),
        _col_cells(1, "a2", [], origin="noprior"),
        _col_cells(2, "a1", [], origin="noprior"),
        _col_cells(3, "a1", [], origin=None),
        _col_cells(4, "a1", [], origin="dzg_runs"),
    ])
    res_multi = PageAdmit(page=1, alt_cols={1: "a1", 2: "a1", 3: "a1", 4: "a1"})
    assert summarize_alt_winners(res_multi, cells) == {
        "pool_total_alts": 5,
        "pool_cols": 4,
        "model": 1,
        "noprior": 1,
        "unknown": 1,
        "dzg_runs": 1,
    }

    # 多备选胜出（列 1 选 a2 而非 a1）
    res_a2 = PageAdmit(page=1, alt_cols={1: "a2", 2: "a1"})
    assert summarize_alt_winners(res_a2, cells) == {
        "pool_total_alts": 5,
        "pool_cols": 4,
        "noprior": 2,
    }

    # 旧形状 [col] 与空 / None 输入
    res_legacy = PageAdmit(page=1, alt_cols=[1, 2])
    assert summarize_alt_winners(res_legacy, cells) == {
        "pool_total_alts": 5,
        "pool_cols": 4,
        "model": 1,
        "noprior": 1,
    }
    assert summarize_alt_winners(PageAdmit(page=1), cells) == {"pool_total_alts": 5, "pool_cols": 4}
    assert summarize_alt_winners(NS(alt_cols={1: "a1"}), None) == {
        "pool_total_alts": 0,
        "pool_cols": 0,
        "unknown": 1,
    }
