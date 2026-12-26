# -*- coding: utf-8 -*-
"""Unit tests for open_guji_cv.eval.gold_book_bench and scripts/run_gold_book_bench.py."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from open_guji_cv.eval.gold_book_bench import (
    compute_gate_3num,
    evaluate_gold_slice,
    format_gold_tvq,
    load_gold_books,
    wilson_ci,
)


def _same_variant(a: str, b: str) -> bool:
    return {a, b} == {"髙", "高"} or {a, b} == {"爲", "為"}


def test_wilson_ci_exact_bounds():
    assert wilson_ci(0, 0) == (None, None)
    assert wilson_ci(0, -5) == (None, None)

    lo0, hi30 = wilson_ci(0, 30)
    assert lo0 == 0.0
    assert hi30 == pytest.approx(0.113514, abs=1e-5)

    lo0_300, hi300 = wilson_ci(0, 300)
    assert lo0_300 == 0.0
    assert hi300 == pytest.approx(0.012643, abs=1e-5)

    lo1, hi1 = wilson_ci(1, 300)
    assert lo1 == pytest.approx(0.000589, abs=1e-5)
    assert hi1 == pytest.approx(0.018636, abs=1e-5)

    lo_all, hi_all = wilson_ci(10, 10)
    assert hi_all == 1.0
    assert lo_all is not None and 0.7 < lo_all < 0.8

    with pytest.raises(ValueError):
        wilson_ci(5, 3)
    with pytest.raises(ValueError):
        wilson_ci(-1, 10)


def test_compute_gate_3num_and_multistep_trail():
    recs = [
        # Confirmed (false hold / 误拦): pre_char "甲" matches gold "甲"
        {
            "id": "b:1:1:1",
            "admit": False,
            "char": None,
            "evidence": {
                "trail_base": [True, "甲", "match_ref"],
                "trail": [["gate_a", "-", None, None]],
            },
        },
        # Confirmed via same_semantic_variant: pre_char "髙" matches gold "高"
        {
            "id": "b:1:1:2",
            "admit": False,
            "char": None,
            "evidence": {
                "trail_base": [True, "髙", "match_ref"],
                "trail": [["gate_a", "-", None, None]],
            },
        },
        # Overridden (true hold / 真拦): pre_char "乙" != gold "丙"
        {
            "id": "b:1:1:3",
            "admit": False,
            "char": None,
            "evidence": {
                "trail_base": [True, "乙", "pair_clf"],
                "trail": [["gate_b", "-", None, None]],
            },
        },
        # Multi-step trail: gate_a wrongly demotes "丁", then promoted as "戊", then gate_b rightly demotes "戊"
        {
            "id": "b:1:1:4",
            "admit": False,
            "char": None,
            "evidence": {
                "trail_base": [True, "丁", "match_ref"],
                "trail": [
                    ["gate_a", "-", None, None],
                    ["re_admit", "+", "戊", "fallback"],
                    ["gate_b", "-", None, None],
                ],
            },
        },
        # Unlabeled cell: increments hit_unlabeled only
        {
            "id": "b:1:1:5",
            "admit": False,
            "char": None,
            "evidence": {
                "trail_base": [True, "己", "match_ref"],
                "trail": [["gate_a", "-", None, None]],
            },
        },
        # Synthetic/legacy cell without trail_base where step[2] carries the char
        {
            "id": "b:1:1:6",
            "admit": False,
            "char": None,
            "evidence": {
                "trail": [["gate_c", "-", "庚", None]],
            },
        },
    ]
    gold = {
        "b:1:1:1": "甲",
        "b:1:1:2": "高",
        "b:1:1:3": "丙",
        "b:1:1:4": "丁",
        "b:1:1:6": "辛",
    }
    res = compute_gate_3num(recs, gold, same_semantic_variant=_same_variant)
    assert res == {
        "gate_a": {"hit": 3, "confirmed": 3, "overridden": 0, "hit_unlabeled": 1},
        "gate_b": {"hit": 2, "confirmed": 0, "overridden": 2, "hit_unlabeled": 0},
        "gate_c": {"hit": 1, "confirmed": 0, "overridden": 1, "hit_unlabeled": 0},
    }


def test_evaluate_gold_slice_and_tvq_missing_unbiased():
    recs = [
        # Exact match admit
        {"id": "b:1:1:1", "admit": True, "char": "甲", "channel": "match_ref", "evidence": {}},
        # Variant diff admit (still matched, counted in variant_diff_cells)
        {"id": "b:1:1:2", "admit": True, "char": "髙", "channel": "match_ref", "evidence": {}},
        # Wrong admit
        {"id": "b:1:1:3", "admit": True, "char": "乙", "channel": "pair_clf", "evidence": {}},
        # False hold (demoted right char)
        {
            "id": "b:1:1:4",
            "admit": False,
            "char": None,
            "channel": None,
            "evidence": {
                "trail_base": [True, "丙", "match_ref"],
                "trail": [["near_guard", "-", None, None]],
            },
        },
        # True hold (demoted wrong char)
        {
            "id": "b:1:1:5",
            "admit": False,
            "char": None,
            "channel": None,
            "evidence": {
                "trail_base": [True, "丁", "match_ref"],
                "trail": [["near_guard", "-", None, None]],
            },
        },
        # Unlabeled admit
        {"id": "b:1:1:6", "admit": True, "char": "己", "channel": "match_ref", "evidence": {}},
    ]
    gold = {
        "b:1:1:1": "甲",
        "b:1:1:2": "高",
        "b:1:1:3": "丙",
        "b:1:1:4": "丙",
        "b:1:1:5": "戊",
    }

    rep_biased = evaluate_gold_slice(
        recs,
        gold,
        ws="96mid1ogzk",
        vol="01",
        same_semantic_variant=_same_variant,
        unbiased_sample=False,
        ts="2026-12-26T20:00:00Z",
    )
    assert rep_biased["total_cells"] == 6
    assert rep_biased["gold_total_cells"] == 5
    assert rep_biased["admitted_cells"] == 4
    assert rep_biased["pending_cells"] == 2
    assert rep_biased["admit_rate"] == pytest.approx(4 / 6, abs=1e-6)
    assert rep_biased["review_rate"] == pytest.approx(2 / 6, abs=1e-6)
    assert rep_biased["gold_match_cells"] == 2
    assert rep_biased["wrong_admit_cells"] == 1
    assert rep_biased["variant_diff_cells"] == 1
    assert rep_biased["gold_match_rate"] == pytest.approx(2 / 3, abs=1e-6)
    assert rep_biased["wrong_admit_rate"] == pytest.approx(1 / 3, abs=1e-6)
    assert rep_biased["false_hold_cells"] == 1
    assert rep_biased["true_hold_cells"] == 1
    assert rep_biased["gold_suspect_cells"] == 0
    assert rep_biased["unbiased_error_rate"] is None
    assert rep_biased["gate_3num"]["near_guard"] == {
        "hit": 2,
        "confirmed": 1,
        "overridden": 1,
        "hit_unlabeled": 0,
    }

    by_cat = {m["cell_id"]: m for m in rep_biased["mismatches"]}
    assert by_cat["b:1:1:2"]["category"] == "variant_diff"
    assert by_cat["b:1:1:3"]["category"] == "wrong_admit"
    assert by_cat["b:1:1:4"]["category"] == "false_hold"
    assert by_cat["b:1:1:4"]["pre_char"] == "丙"
    assert by_cat["b:1:1:4"]["last_minus_gate"] == "near_guard"

    tvq_biased = {row["tag"]: row for row in format_gold_tvq(rep_biased)}
    for tag_suffix in (
        "GOLD_MATCH_RATE",
        "GOLD_WRONG_ADMIT_CELLS",
        "GOLD_WRONG_ADMIT_RATE",
        "GOLD_WRONG_ADMIT_WILSON95_HI",
        "GOLD_FALSE_HOLD_CELLS",
        "GOLD_TRUE_HOLD_CELLS",
        "GOLD_SUSPECT_CELLS",
        "UNBIASED_ERROR_RATE",
        "GATE_HIT_NEAR_GUARD",
        "GATE_CONFIRMED_NEAR_GUARD",
        "GATE_OVERRIDDEN_NEAR_GUARD",
    ):
        assert f"BOOK.96mid1ogzk.01.DEC.{tag_suffix}" in tvq_biased
    unb_row = tvq_biased["BOOK.96mid1ogzk.01.DEC.UNBIASED_ERROR_RATE"]
    assert unb_row["value"] is None
    assert unb_row["quality"] == "MISSING"
    assert set(unb_row) == {"ts", "tag", "value", "n", "window", "unit", "quality", "src", "detail"}
    assert tvq_biased["BOOK.96mid1ogzk.01.DEC.GOLD_MATCH_RATE"]["quality"] == "UNCERTAIN"  # n=3 < 20

    rep_unb = evaluate_gold_slice(
        recs,
        gold,
        ws="96mid1ogzk",
        vol="01",
        same_semantic_variant=_same_variant,
        unbiased_sample=True,
        ts="2026-12-26T20:00:00Z",
    )
    assert rep_unb["unbiased_error_rate"] == pytest.approx(1 / 3, abs=1e-6)
    tvq_unb = {row["tag"]: row for row in format_gold_tvq(rep_unb)}
    assert tvq_unb["BOOK.96mid1ogzk.01.DEC.UNBIASED_ERROR_RATE"]["value"] == pytest.approx(1 / 3, abs=1e-6)
    assert tvq_unb["BOOK.96mid1ogzk.01.DEC.UNBIASED_ERROR_RATE"]["quality"] == "UNCERTAIN"  # n=3 < 20


def test_load_gold_books_and_cli_smoke(tmp_path: Path):
    books = load_gold_books()
    assert any(b.get("ws") == "96mid1ogzk" for b in books)
    entry = next(b for b in books if b.get("ws") == "96mid1ogzk")
    assert entry["name"] == "四库总目武英殿"
    assert entry["tier"] == "silver_gold"
    assert entry["est_error_rate_max"] == 0.0001
    assert entry["default_sample_vols"] == []

    # Synthetic pack dir smoke test
    vol_dir = tmp_path / "pack" / "01"
    (vol_dir / "char_decide").mkdir(parents=True)
    page_doc = {
        "char_decide": {
            "page": 1,
            "columns": [
                {
                    "col": 1,
                    "chars": [
                        {"id": "96mid1ogzk:1:1:1", "admit": True, "char": "天", "channel": "match_ref", "evidence": {}},
                        {
                            "id": "96mid1ogzk:1:1:2",
                            "admit": False,
                            "char": None,
                            "channel": None,
                            "evidence": {
                                "trail_base": [True, "地", "match_ref"],
                                "trail": [["g_demo", "-", None, None]],
                            },
                        },
                    ],
                }
            ],
        }
    }
    (vol_dir / "char_decide" / "p0001.json").write_text(json.dumps(page_doc, ensure_ascii=False), encoding="utf-8")
    gold_path = tmp_path / "gold.json"
    gold_path.write_text(
        json.dumps({"96mid1ogzk:1:1:1": "天", "96mid1ogzk:1:1:2": "地"}, ensure_ascii=False),
        encoding="utf-8",
    )
    out_json = tmp_path / "report.json"
    out_jsonl = tmp_path / "report.jsonl"
    script = Path(__file__).resolve().parents[2] / "scripts" / "run_gold_book_bench.py"
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--pack-dir",
            str(tmp_path / "pack"),
            "--ws",
            "96mid1ogzk",
            "--vol",
            "01",
            "--gold-json",
            str(gold_path),
            "--out-json",
            str(out_json),
            "--out-jsonl",
            str(out_jsonl),
            "--unbiased",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "ws=96mid1ogzk vol=01" in proc.stdout
    rep = json.loads(out_json.read_text(encoding="utf-8"))
    assert rep["gold_match_cells"] == 1
    assert rep["wrong_admit_cells"] == 0
    assert rep["false_hold_cells"] == 1
    assert rep["unbiased_error_rate"] == 0.0
    rows = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    tags = {r["tag"] for r in rows}
    assert "BOOK.96mid1ogzk.01.DEC.GOLD_WRONG_ADMIT_WILSON95_HI" in tags
    assert "BOOK.96mid1ogzk.01.DEC.GATE_CONFIRMED_G_DEMO" in tags
