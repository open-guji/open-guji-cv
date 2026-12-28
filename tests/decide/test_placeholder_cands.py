"""Unit tests for U5: placeholder (〓/□/○) filtering in cands, char_decide_reasons, and eval_cands."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from open_guji_cv.eval import cands_bench as CB
from open_guji_cv.steps import char_decide_reasons as R
from open_guji_cv.utils.gap import GAP_SET, PLACEHOLDERS, is_ref_missing, top_real_cand


def test_placeholder_constant_and_gap_isolation():
    assert PLACEHOLDERS == frozenset({"〓", "□", "○"})
    # ○ must remain excluded from GAP_SET / is_ref_missing (reference punctuation semantics)
    assert "○" not in GAP_SET
    assert not is_ref_missing("○")
    assert is_ref_missing("〓") and is_ref_missing("□")


@pytest.mark.parametrize(
    "cands,expected",
    [
        ([], None),
        (None, None),
        ([("〓", 0.99)], None),
        ([("□", 0.95), ("○", 0.80)], None),
        ([("〓", 0.99), ("天", 0.85)], "天"),
        ([("□", 0.95), ("○", 0.85), ("地", 0.70)], "地"),
        ([("人", 0.98), ("入", 0.80)], "人"),
        (["〓", "□", "玄"], "玄"),
        (["○"], None),
        ([[], ("", 0.5), ("黄", 0.6)], "黄"),
    ],
)
def test_top_real_cand(cands, expected):
    assert top_real_cand(cands) == expected


def test_cell_top_and_strong_agree_skip_placeholder_rank0():
    c = R.Cell(id="b:1:1:1", ref="天", char="天", cands=[("〓", 0.99), ("天", 0.97)])
    assert c.top == "天"
    # Do not pair rank-1 char with rank-0 placeholder score for strong_agree/top_clear
    assert not c.strong_agree
    assert not c.top_clear

    real = R.Cell(id="b:1:1:2", ref="天", char="天", cands=[("天", 0.97)])
    assert real.top == "天"
    assert real.strong_agree
    assert real.top_clear


def test_all_placeholder_cands_do_not_fabricate_ref_conflict():
    ctx = R.build_context([])
    for ph in ("〓", "□", "○"):
        c_rep = R.Cell(id="b:1:1:1", ref="天", ref_op="replace", char=ph, cands=[(ph, 0.99)])
        assert R.classify(c_rep, ctx) == "lib_unrecognized"
        assert R.ref_ocr_kind(c_rep, ctx) == "no_top"

        c_none = R.Cell(id="b:1:1:2", ref="天", ref_op="replace", char=None, cands=[(ph, 0.99)])
        assert R.classify(c_none, ctx) == "lib_unrecognized"
        assert R.ref_ocr_kind(c_none, ctx) == "no_top"

        c_eq = R.Cell(id="b:1:1:3", ref="天", ref_op="equal", char=ph, cands=[(ph, 0.99)])
        assert R.classify(c_eq, ctx) == "lib_unrecognized"

    # When lib_miss is set and lib_own >= 1, fallback must not fabricate ref_ocr_diff either
    c_miss = R.Cell(id="b:1:1:4", ref="天", ref_op="replace", char="〓", cands=[("〓", 0.99)], doubts=["lib_miss"])
    assert R.classify(c_miss, R.build_context([], lib_own=lambda _: 10)) == "lib_unrecognized"


def test_real_conflict_and_intentional_placeholder_rules_preserved():
    ctx = R.build_context([])
    # Real char differing from ref still hits ref_ocr_diff even when cands are placeholders
    c_real_diff = R.Cell(id="b:1:1:1", ref="天", ref_op="replace", char="地", cands=[("〓", 0.99)])
    assert R.classify(c_real_diff, ctx) == "ref_ocr_diff"

    # Intentional ref_lacuna (□/〓 in ref) preserved
    c_box = R.Cell(id="b:1:1:2", ref="□", char="倐", cands=[("倐", 0.96)])
    assert R.classify(c_box, ctx) == "ref_lacuna"
    assert R.kind_of("ref_lacuna", c_box, ctx) == "box"

    c_drop = R.Cell(id="b:1:1:3", ref="〓", char="x", cands=[("x", 0.9)])
    assert R.classify(c_drop, ctx) == "ref_lacuna"
    assert R.kind_of("ref_lacuna", c_drop, ctx) == "dropped"

    # Intentional ref_gap (missing ref) preserved
    assert R.classify(R.Cell(id="b:1:1:4", ref=None, char="x", cands=[("x", 0.9)]), ctx) == "ref_gap"

    # Intentional symbol_cell (○ in top-3 when ref is blank) preserved
    assert R.classify(R.Cell(id="b:1:1:5", ref=None, char=None, cands=[("○", 0.9)]), ctx) == "symbol_cell"


def test_lib_unrecognized_kind_and_hard_pair_ignore_leading_placeholder():
    c = R.Cell(id="b:1:1:1", ref="天", char="天", cands=[("〓", 0.99), ("天", 0.97), ("地", 0.90)])
    assert R.lib_unrecognized_kind(c, R.Context()) == "clear"

    c_low = R.Cell(id="b:1:1:2", ref="天", char="天", cands=[("□", 0.99), ("天", 0.80)])
    assert R.lib_unrecognized_kind(c_low, R.Context()) == "low_cov"

    c_hard = R.Cell(id="b:1:1:3", ref="日", char="曰", cands=[("〓", 0.99), ("己", 0.90)])
    assert R.classify(c_hard, R.Context()) == "hard_pair"
    assert R.detail_of("hard_pair", c_hard) == "己/日/曰"


def test_eval_cands_placeholder_top1_rate_metric():
    assert CB.placeholder_top1_rate([]) == 0.0
    assert CB.placeholder_top1_rate([[], None]) == 0.0
    assert CB.placeholder_top1_rate([[("〓", 0.9)], [("天", 0.8)], [("□", 0.7)], [("○", 0.6)]]) == 0.75
    assert CB.placeholder_top1_rate([["天"], ["地"]]) == 0.0

    # Verify build_report includes placeholder_top1_rate without dropping existing keys
    args = SimpleNamespace(w=0.005)
    st = {
        "per": [
            {"layer": "A", "book": "史記", "st": {}, "r_lib": 1, "r_rare": 1, "r_full": 1, "r_cand": 1, "lib_clean": True, "has_pool": True, "lib_ph_top1": True, "cand_ph_top1": True},
            {"layer": "A", "book": "史記", "st": {}, "r_lib": 2, "r_rare": 2, "r_full": 2, "r_cand": 2, "lib_clean": True, "has_pool": True, "lib_ph_top1": False, "cand_ph_top1": False},
        ],
        "rows": [{}, {}],
        "nonchar": {},
        "img": SimpleNamespace(pack=SimpleNamespace(version="test-emb")),
        "lm": None,
        "parts": {"3c"},
        "t0": 0.0,
    }
    rep = CB.build_report(args, st)
    assert rep["placeholder_top1_rate"] == 0.5
    grp = rep["groups"]["A·史記"]["3c"]
    assert grp["placeholder_top1_rate"] == 0.5
    assert grp["lib_placeholder_top1_rate"] == 0.5
    # Existing keys preserved
    assert "3a前5" in grp and "glyph_candidate(产线3c)" in grp
