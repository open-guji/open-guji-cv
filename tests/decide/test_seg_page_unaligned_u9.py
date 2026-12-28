"""Unit tests for U9: tightening `seg_page_unaligned` / `seg_col_unaligned`.

Covers:
- Coherent high-confidence unaligned page (`062:189`-like, `alt0 >= 0.95`): NOT flagged
  `seg_page_unaligned` / `seg_col_unaligned`, candidate char preserved (not blanked to `□`).
- Coherent high-confidence page with `has_ref` mismatch (`page_weak` branch): NOT flagged
  `seg_page_unaligned`, routes to `ref_ocr_diff` / `ref_final_diff`.
- Low-confidence unaligned cells (pure low-conf page, mixed high+low page, and isolated
  high-conf cell among low-conf neighbors): still routed to `seg_page_unaligned`.
- Valid paired `a/b` jiazhu column (`075:109:9`-like, 5 sub-cells with no ref): NOT flagged
  `seg_col_unaligned` / `seg_page_unaligned` and excluded from `page_noref` / `col_noref`.
- Unpaired `a`-only sub-cells, jiazhu columns with `seg_defect`/`jiazhu_uneven`, and body
  cells sharing a column with paired jiazhu: remain subject to unaligned/defect checks.
- `page_cells` integration: full-column pairing & high-conf adjacency across admitted cells.
"""
from __future__ import annotations

from types import SimpleNamespace

from open_guji_cv.steps import char_decide_reasons as R


def test_coherent_high_conf_unaligned_page_not_flagged_or_blanked():
    # 062:189-like short Tang elegy: 16 cells across 3 columns, alt0 >= 0.972, ref=None
    text = "士林闃寂兮人物疎涕零如雨兮心躊躇"
    assert len(text) == 16
    cells = []
    for i, ch in enumerate(text):
        col = 1 + i // 6
        slot = 1 + i % 6
        cells.append(
            R.Cell(
                id=f"062:189:{col}:{slot}",
                char=ch,
                ref=None,
                cands=[(ch, 0.972 + (i % 3) * 0.005)],
            )
        )
    x = R.build_context(cells)
    for c in cells:
        assert R.classify(c, x) == "ref_gap"
        assert c.char != "□" and c.char is not None


def test_coherent_high_conf_blanked_char_with_strong_cand_not_s01():
    # Even if upstream left char="□" or None while top candidate alt0 >= 0.95 coherently,
    # seg_page_unaligned and seg_col_unaligned must NOT fire.
    # Note: char="□" with ref=None matches higher-priority symbol_cell (L06), while char=None falls through to ref_gap.
    cells = [
        R.Cell(
            id=f"062:189:{1 + i // 6}:{1 + i % 6}",
            char=("□" if i % 2 == 0 else None),
            ref=None,
            cands=[("士", 0.975)],
        )
        for i in range(12)
    ]
    x = R.build_context(cells)
    for c in cells:
        assert not R.RULES["seg_page_unaligned"](c, x)
        assert not R.RULES["seg_col_unaligned"](c, x)
        if c.char is None:
            assert R.classify(c, x) == "ref_gap"
        else:
            assert R.classify(c, x) == "symbol_cell"


def test_coherent_high_conf_page_weak_not_s01():
    # 098:61-62-like: ref present but disagrees across >= 10 cells while model alt0 >= 0.95
    cells = [
        R.Cell(
            id=f"098:61:{1 + i // 6}:{1 + i % 6}",
            char="士",
            ref="土",
            ref_op="replace",
            col_agree=0.0,
            cands=[("士", 0.965)],
        )
        for i in range(12)
    ]
    x = R.build_context(cells)
    assert {R.classify(c, x) for c in cells} == {"ref_ocr_diff"}


def test_low_conf_unaligned_page_still_s01():
    cells = [
        R.Cell(
            id=f"b:10:{1 + i // 6}:{1 + i % 6}",
            char="人",
            ref=None,
            cands=[("人", 0.65)],
        )
        for i in range(12)
    ]
    x = R.build_context(cells)
    assert {R.classify(c, x) for c in cells} == {"seg_page_unaligned"}


def test_mixed_page_protects_coherent_high_conf_and_routes_low_conf_to_s01():
    high = [
        R.Cell(id=f"062:189:1:{i + 1}", char="士", ref=None, cands=[("士", 0.98)])
        for i in range(6)
    ]
    high2 = [
        R.Cell(id=f"062:189:2:{i + 1}", char="林", ref=None, cands=[("林", 0.97)])
        for i in range(4)
    ]
    low = [
        R.Cell(id=f"062:189:3:{i + 1}", char="疑", ref=None, cands=[("疑", 0.55)])
        for i in range(2)
    ]
    x = R.build_context(high + high2 + low)
    assert {R.classify(c, x) for c in high + high2} == {"ref_gap"}
    assert {R.classify(c, x) for c in low} == {"seg_page_unaligned"}


def test_isolated_high_conf_cell_among_low_conf_remains_s01():
    cells = [
        R.Cell(
            id=f"b:10:{1 + i // 6}:{1 + i % 6}",
            char="人",
            ref=None,
            cands=[("人", 0.98 if i == 2 else 0.45)],
        )
        for i in range(12)
    ]
    x = R.build_context(cells)
    assert R.classify(cells[2], x) == "seg_page_unaligned"


def test_conflicting_or_placeholder_top_cand_not_exempt():
    conflict = [
        R.Cell(id=f"b:10:{1 + i // 6}:{1 + i % 6}", char="林", ref=None, cands=[("士", 0.99)])
        for i in range(12)
    ]
    x_c = R.build_context(conflict)
    assert {R.classify(c, x_c) for c in conflict} == {"seg_page_unaligned"}

    placeholder = [
        R.Cell(id=f"b:10:{1 + i // 6}:{1 + i % 6}", char=None, ref=None, cands=[("〓", 0.99)])
        for i in range(12)
    ]
    x_p = R.build_context(placeholder)
    assert {R.classify(c, x_p) for c in placeholder} == {"seg_page_unaligned"}


def test_valid_paired_jiazhu_column_not_flagged_unaligned():
    # 075:109:9-like: 5 valid a/b jiazhu cells (2 paired slots + 1 tail sub-cell), no ref, low conf
    ids = ["1a", "1b", "2a", "2b", "3a"]
    cells = [
        R.Cell(id=f"075:109:9:{s}", char="注", ref=None, cands=[("注", 0.70)])
        for s in ids
    ]
    x = R.build_context(cells)
    assert {R.classify(c, x) for c in cells} == {"ref_gap"}
    assert x.col_noref["075:109:9"] == 0
    assert x.page_noref["075:109"] == 0


def test_valid_paired_jiazhu_via_sub_field_not_flagged_and_does_not_inflate_page_total():
    # 6 valid paired jiazhu cells + 4 body cells without ref:
    # jiazhu cells must not inflate page_noref past PAGE_MIN (10).
    jz = [
        R.Cell(
            id=f"075:109:9:{1 + i // 2}",
            sub=("a" if i % 2 == 0 else "b"),
            char="注",
            ref=None,
            cands=[("注", 0.60)],
        )
        for i in range(6)
    ]
    body = [
        R.Cell(id=f"075:109:1:{i + 1}", char="文", ref=None, cands=[("文", 0.60)])
        for i in range(4)
    ]
    x = R.build_context(jz + body)
    assert x.page_noref["075:109"] == 4
    assert {R.classify(c, x) for c in jz + body} == {"ref_gap"}


def test_unpaired_a_only_sub_cells_and_seg_bad_jiazhu_not_exempt():
    unpaired = [
        R.Cell(id=f"075:109:9:{i + 1}a", char="注", ref=None, cands=[("注", 0.60)])
        for i in range(5)
    ]
    x_u = R.build_context(unpaired)
    assert {R.classify(c, x_u) for c in unpaired} == {"seg_col_unaligned"}

    # Paired a/b column with jiazhu_uneven doubt on one cell: not exempt from unaligned/seg_defect
    bad = [
        R.Cell(
            id=f"075:109:9:{s}",
            char="注",
            ref=None,
            cands=[("注", 0.60)],
            doubts=(["jiazhu_uneven"] if s == "1a" else []),
        )
        for s in ("1a", "1b", "2a", "2b", "3a")
    ]
    x_b = R.build_context(bad)
    assert R.classify(bad[0], x_b) == "seg_defect"
    assert R.classify(bad[1], x_b) == "seg_col_unaligned"


def test_body_cells_sharing_col_with_paired_jiazhu_stay_s02():
    jz = [
        R.Cell(id=f"075:109:9:{s}", char="注", ref=None, cands=[("注", 0.60)])
        for s in ("1a", "1b", "2a", "2b")
    ]
    body = [
        R.Cell(id=f"075:109:9:{i + 3}", char="文", ref=None, cands=[("文", 0.60)])
        for i in range(5)
    ]
    x = R.build_context(jz + body)
    assert {R.classify(c, x) for c in jz} == {"ref_gap"}
    assert {R.classify(c, x) for c in body} == {"seg_col_unaligned"}


def test_page_cells_uses_full_column_for_jiazhu_pairing_and_high_conf_adj():
    # Col 9: 1b and 2b are admitted; remaining 5 pending jiazhu cells still see pairing across full column.
    # Col 1: row 2 is admitted high-conf; pending row 1 high-conf sees adjacency.
    # Col 2: 5 pending low-conf body cells with no ref -> seg_col_unaligned.
    page_admit = {
        "columns": [
            {
                "col": 1,
                "chars": [
                    {"id": "075:109:1:1", "slot": 1, "admit": False, "char": "士"},
                    {"id": "075:109:1:2", "slot": 2, "admit": True, "char": "林"},
                ],
            },
            {
                "col": 2,
                "chars": [
                    {"id": f"075:109:2:{i}", "slot": i, "admit": False, "char": "疑"}
                    for i in range(1, 6)
                ],
            },
            {
                "col": 9,
                "chars": [
                    {"id": "075:109:9:1a", "slot": 1, "sub": "a", "admit": False, "char": "注"},
                    {"id": "075:109:9:1b", "slot": 1, "sub": "b", "admit": True, "char": "解"},
                    {"id": "075:109:9:2a", "slot": 2, "sub": "a", "admit": False, "char": "釋"},
                    {"id": "075:109:9:2b", "slot": 2, "sub": "b", "admit": True, "char": "云"},
                    {"id": "075:109:9:3a", "slot": 3, "sub": "a", "admit": False, "char": "甲"},
                    {"id": "075:109:9:3b", "slot": 3, "sub": "b", "admit": False, "char": "乙"},
                    {"id": "075:109:9:4a", "slot": 4, "sub": "a", "admit": False, "char": "丙"},
                ],
            },
        ]
    }
    gm = {
        "columns": [
            {
                "col": 1,
                "chars": [
                    {"id": "075:109:1:1", "candidates": [["士", 0.98]]},
                    {"id": "075:109:1:2", "candidates": [["林", 0.99]]},
                ],
            },
            {
                "col": 2,
                "chars": [
                    {"id": f"075:109:2:{i}", "candidates": [["疑", 0.50]]}
                    for i in range(1, 6)
                ],
            },
            {
                "col": 9,
                "chars": [
                    {"id": f"075:109:9:{s}", "candidates": [["注", 0.60]]}
                    for s in ("1a", "1b", "2a", "2b", "3a", "3b", "4a")
                ],
            },
        ]
    }

    orig_dump = R._dump
    try:
        R._dump = lambda _ctx, kind, _page: gm if kind == "glyph_match" else None
        cells = R.page_cells(SimpleNamespace(), 109, page_admit)
    finally:
        R._dump = orig_dump

    assert cells["075:109:1:1"].adj_high_conf is True
    assert cells["075:109:9:1a"].col_jiazhu_ok is True
    assert cells["075:109:9:1a"].is_jiazhu is True
    assert cells["075:109:2:1"].col_jiazhu_ok is False

    x = R.build_context(list(cells.values()))
    assert R.classify(cells["075:109:1:1"], x) == "ref_gap"
    assert R.classify(cells["075:109:9:1a"], x) == "ref_gap"
    assert R.classify(cells["075:109:9:4a"], x) == "ref_gap"
    assert R.classify(cells["075:109:2:1"], x) == "seg_col_unaligned"


def test_page_cells_admitted_seg_defect_blocks_jiazhu_exemption():
    page_admit = {
        "columns": [
            {
                "col": 9,
                "chars": [
                    {"id": "075:109:9:1a", "slot": 1, "sub": "a", "admit": False, "char": "注"},
                    {"id": "075:109:9:1b", "slot": 1, "sub": "b", "admit": True, "char": "解", "doubts": ["seg_defect"]},
                    {"id": "075:109:9:2a", "slot": 2, "sub": "a", "admit": False, "char": "釋"},
                    {"id": "075:109:9:2b", "slot": 2, "sub": "b", "admit": False, "char": "云"},
                    {"id": "075:109:9:3a", "slot": 3, "sub": "a", "admit": False, "char": "甲"},
                    {"id": "075:109:9:3b", "slot": 3, "sub": "b", "admit": False, "char": "乙"},
                ],
            }
        ]
    }
    orig_dump = R._dump
    try:
        R._dump = lambda _ctx, kind, _page: None
        cells = R.page_cells(SimpleNamespace(), 109, page_admit)
    finally:
        R._dump = orig_dump

    assert cells["075:109:9:1a"].col_jiazhu_ok is False
    x = R.build_context(list(cells.values()))
    assert {R.classify(c, x) for c in cells.values()} == {"seg_col_unaligned"}

