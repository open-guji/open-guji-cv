# -*- coding: utf-8 -*-
"""open_review_triage 单元测试与 CLI 冒烟校验。"""
from __future__ import annotations

import ast
import inspect
import json
import subprocess
import sys
from pathlib import Path

import pytest

from open_guji_cv.eval import open_review_triage as ORT
from open_guji_cv.products.kinds.recog import AdmitRec
from open_guji_cv.steps import cell_signals as CS


def test_pure_readonly_no_db_or_network_deps():
    """模块本身严禁引入 DB / 网络 / 重型 ML 依赖。"""
    tree = ast.parse(inspect.getsource(ORT))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & {"sqlite3", "psycopg", "psycopg2", "requests", "urllib", "torch", "numpy", "cv2", "PIL"})


@pytest.mark.parametrize(
    ("prov", "level", "expected"),
    [
        ("human", "human", "human"),
        ("promote", "human", "human"),
        ("promote", "auto", "auto"),
        ("auto", "auto", "auto"),
        ("human", "ai", "ai"),
        ("promote", "ai", "ai"),
        ("human", "voided", "voided"),
        ("promote", "voided", "voided"),
        ("promote", "", "unknown"),
        ("human", None, "unknown"),
        ("", "mystery", "unknown"),
        ("", "", "missing"),
        (None, None, "missing"),
    ],
)
def test_normalize_db_lib_origin(prov, level, expected):
    assert ORT.normalize_db_lib_origin(prov, level) == expected


def test_triage_cell_all_buckets_and_b1_clean_flag():
    # A_LOCKED_HOLD
    r_locked = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=False,
        char="日",
        channel=None,
        provenance="align",
        evidence={"human_unbound": {"char": "月", "status": "unanchored"}},
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_locked), current_char="日")["bucket"] == ORT.BUCKET_A_LOCKED_HOLD

    # A_HARD_VETO
    r_hard = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=False,
        char="日",
        channel=None,
        provenance="align",
        doubts=["tall_box"],
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_hard), current_char="日")["bucket"] == ORT.BUCKET_A_HARD_VETO

    # A_COMBO_RULE
    r_combo = AdmitRec(
        id="b:1:1:3",
        slot=3,
        admit=False,
        char="為",
        channel=None,
        provenance="align",
        evidence={"ref_only_form": {"why": "lib_tie"}, "ledger": {"v": 2, "ref": ["為", "equal"]}},
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_combo), current_char="為")["bucket"] == ORT.BUCKET_A_COMBO_RULE

    # A_PAIR_CLF_OPPOSE
    r_pco = AdmitRec(
        id="b:1:1:4",
        slot=4,
        admit=False,
        char="曾",
        channel=None,
        provenance="align",
        evidence={
            "pair_clf_oppose": True,
            "ledger": {"v": 2, "ref": ["曾", "equal"], "lib": ["曾", 0.95, "human"]},
        },
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_pco), current_char="曾")["bucket"] == ORT.BUCKET_A_PAIR_CLF_OPPOSE

    # B1_STRICT_DUAL (clean = True)
    r_b1_clean = AdmitRec(
        id="b:1:1:5",
        slot=5,
        admit=False,
        char="為",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "為", "match_ref"],
            "ledger": {"v": 2, "ref": ["為", "equal"], "lib": ["為", 0.95, "human", 0.05]},
        },
    )
    res_clean = ORT.triage_cell(
        CS.extract_cell_signals(r_b1_clean, gm_rec={"candidates": [["為", 0.95], ["爲", 0.90]]}),
        current_char="為",
    )
    assert res_clean["bucket"] == ORT.BUCKET_B1_STRICT_DUAL
    assert res_clean["b1_strict_dual_clean"] is True
    assert res_clean["ind_n"] == 2

    # B1_STRICT_DUAL excluded from clean by: 宋
    r_b1_song = r_b1_clean.model_copy(
        deep=True,
        update={
            "id": "b:1:1:6",
            "char": "宋",
            "evidence": {
                "trail_base": [True, "宋", "match_ref"],
                "ledger": {"v": 2, "ref": ["宋", "equal"], "lib": ["宋", 0.95, "human"]},
            },
        },
    )
    res_song = ORT.triage_cell(
        CS.extract_cell_signals(r_b1_song, gm_rec={"candidates": [["宋", 0.95], ["宗", 0.90]]}),
        current_char="宋",
    )
    assert res_song["bucket"] == ORT.BUCKET_B1_STRICT_DUAL
    assert res_song["b1_strict_dual_clean"] is False

    # B1_STRICT_DUAL excluded from clean by: PUA
    pua_ch = "\ue001"
    r_b1_pua = AdmitRec(
        id="b:1:1:7",
        slot=7,
        admit=False,
        char=pua_ch,
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, pua_ch, "match_ref"],
            "ledger": {"v": 2, "ref": [pua_ch, "equal"], "lib": [pua_ch, 0.95, "human"]},
        },
    )
    res_pua = ORT.triage_cell(
        CS.extract_cell_signals(r_b1_pua, gm_rec={"candidates": [[pua_ch, 0.95], ["甲", 0.80]]}),
        current_char=pua_ch,
    )
    assert res_pua["bucket"] == ORT.BUCKET_B1_STRICT_DUAL
    assert res_pua["b1_strict_dual_clean"] is False

    # B1_STRICT_DUAL excluded from clean by: lib_gap < 0.03 without PAIR_CLF; rescued WITH PAIR_CLF
    r_b1_gap = AdmitRec(
        id="b:1:1:8",
        slot=8,
        admit=False,
        char="甲",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "甲", "match_ref"],
            "ledger": {"v": 2, "ref": ["甲", "equal"], "lib": ["甲", 0.95, "human"]},
        },
    )
    res_gap_no_pc = ORT.triage_cell(
        CS.extract_cell_signals(r_b1_gap, gm_rec={"candidates": [["甲", 0.95], ["由", 0.94]]}),
        current_char="甲",
    )
    assert res_gap_no_pc["bucket"] == ORT.BUCKET_B1_STRICT_DUAL
    assert res_gap_no_pc["b1_strict_dual_clean"] is False

    res_gap_with_pc = ORT.triage_cell(
        CS.extract_cell_signals(
            r_b1_gap,
            gm_rec={
                "candidates": [["甲", 0.95], ["由", 0.94]],
                "stage": {"pair": [{"pair": "甲由", "lean": "甲", "char": "甲", "tier": 3}]},
            },
        ),
        current_char="甲",
    )
    assert res_gap_with_pc["bucket"] == ORT.BUCKET_B1_STRICT_DUAL
    assert res_gap_with_pc["b1_strict_dual_clean"] is True

    # B2_SPECIAL_IND1
    r_b2 = AdmitRec(
        id="b:1:1:9",
        slot=9,
        admit=False,
        char="○",
        channel="symbol_ref_blank",
        provenance="align",
        evidence={"trail_base": [False, None, None], "trail": [["symbol_ref_blank", "+", "○", "symbol_ref_blank"]]},
    )
    res_b2 = ORT.triage_cell(CS.extract_cell_signals(r_b2), current_char="○", current_channel="symbol_ref_blank")
    assert res_b2["bucket"] == ORT.BUCKET_B2_SPECIAL_IND1
    assert res_b2["ind_n"] < 2

    # C_IND0_NO_EVIDENCE
    r_c0 = AdmitRec(id="b:1:1:10", slot=10, admit=False, char=None, channel=None, provenance="align")
    assert ORT.triage_cell(CS.extract_cell_signals(r_c0))["bucket"] == ORT.BUCKET_C_IND0_NO_EVIDENCE

    # C_IND1_AUTO_OR_AI_LIB
    r_c_auto = AdmitRec(
        id="b:1:1:11",
        slot=11,
        admit=False,
        char="乙",
        channel=None,
        provenance="align",
        evidence={"ledger": {"v": 2, "ref": ["乙", "equal"], "lib": ["乙", 0.92, "auto"]}},
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_c_auto), current_char="乙")["bucket"] == ORT.BUCKET_C_IND1_AUTO_OR_AI_LIB

    # C_IND1_UNKNOWN_LVL
    r_c_unk = AdmitRec(
        id="b:1:1:12",
        slot=12,
        admit=False,
        char="丙",
        channel=None,
        provenance="align",
        evidence={"ledger": {"v": 2, "ref": ["丙", "equal"], "lib": ["丙", 0.92, "unknown"]}},
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_c_unk), current_char="丙")["bucket"] == ORT.BUCKET_C_IND1_UNKNOWN_LVL

    # C_IND1_SOFT_RISK
    r_c_soft = AdmitRec(
        id="b:1:1:13",
        slot=13,
        admit=False,
        char="丁",
        channel=None,
        provenance="align",
        doubts=["iron_near_pair"],
        evidence={"ledger": {"v": 2, "ref": ["丁", "equal"]}},
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_c_soft), current_char="丁")["bucket"] == ORT.BUCKET_C_IND1_SOFT_RISK

    # C_IND1_NO_SUPPORT
    r_c_nosup = AdmitRec(
        id="b:1:1:14",
        slot=14,
        admit=False,
        char="戊",
        channel=None,
        provenance="align",
        evidence={"ledger": {"v": 2, "ref": ["戊", "equal"]}},
    )
    assert ORT.triage_cell(CS.extract_cell_signals(r_c_nosup), current_char="戊")["bucket"] == ORT.BUCKET_C_IND1_NO_SUPPORT


def test_cluster_open_items_exact_ratio_math():
    items = [
        {"cell_id": f"b:1:1:{i}", "ws": "w1", "book": "bk", "char": "曾", "pair": "曾會", "pending_reason": "hard_pair", "bucket": "A_HARD_VETO"}
        for i in range(6)
    ] + [
        {"cell_id": f"b:1:2:{i}", "ws": "w1", "book": "bk", "char": "為", "pair": "為", "pending_reason": "variant_pair", "bucket": "B1_STRICT_DUAL"}
        for i in range(4)
    ]
    summary = ORT.cluster_open_items(items, key="ws_pair_reason")
    assert summary["total_cells"] == 10
    assert summary["total_clusters"] == 2
    assert summary["ratio"] == 5.0
    assert summary["reduction_pct"] == 80.0
    assert summary["top_clusters"][0]["cluster"] == ["w1", "曾會", "hard_pair"]
    assert summary["top_clusters"][0]["count"] == 6
    assert summary["top_clusters"][0]["share_pct"] == 60.0

    for k in ORT.CLUSTER_KEYS:
        out = ORT.cluster_open_items(items, key=k)
        assert out["total_cells"] == 10
        assert out["total_clusters"] >= 1

    empty = ORT.cluster_open_items([], key="book_reason")
    assert empty["total_cells"] == 0
    assert empty["total_clusters"] == 0
    assert empty["ratio"] == 0.0
    assert empty["reduction_pct"] == 0.0


def test_triage_workspace_and_cli_smoke(tmp_path: Path):
    vol = tmp_path / "mj_synth"
    # Use seed_admit fallback to also cover fallback reading
    sa = vol / "seed_admit"
    gm = vol / "glyph_match"
    ar = vol / "align_ref"
    sa.mkdir(parents=True)
    gm.mkdir(parents=True)
    ar.mkdir(parents=True)

    page_sa = {
        "seed_admit": {
            "page": 1,
            "columns": [
                {
                    "col": 1,
                    "chars": [
                        {
                            "id": "mj:1:1:1",
                            "slot": 1,
                            "admit": True,
                            "char": "脉",
                            "channel": "match_ref",
                            "provenance": "align",
                        },
                        {
                            "id": "mj:1:1:2",
                            "slot": 2,
                            "admit": False,
                            "char": "為",
                            "channel": None,
                            "provenance": "align",
                            "pending_reason": "variant_pair",
                            "evidence": {
                                "trail_base": [True, "為", "match_ref"],
                                "ledger": {"v": 2, "ref": ["為", "equal"], "lib": ["為", 0.96, "human"]},
                            },
                        },
                        {
                            "id": "mj:1:1:3",
                            "slot": 3,
                            "admit": False,
                            "char": "曷",
                            "channel": None,
                            "provenance": "align",
                            "pending_reason": "ruling_conflict",
                            "evidence": {"human_unbound": {"char": "渴", "status": "unanchored"}},
                        },
                    ],
                }
            ],
        }
    }
    page_gm = {
        "glyph_match": {
            "columns": [
                {
                    "col": 1,
                    "chars": [
                        {"id": "mj:1:1:2", "candidates": [["為", 0.96], ["爲", 0.90]]},
                    ],
                }
            ]
        }
    }
    page_ar = {
        "align_ref": {
            "chars": [
                {"id": "mj:1:1:2", "align_char": "為", "align_op": "equal"},
            ]
        }
    }

    (sa / "p0001.json").write_text(json.dumps(page_sa, ensure_ascii=False), encoding="utf-8")
    (gm / "p0001.json").write_text(json.dumps(page_gm, ensure_ascii=False), encoding="utf-8")
    (ar / "p0001.json").write_text(json.dumps(page_ar, ensure_ascii=False), encoding="utf-8")

    report = ORT.triage_workspace(vol, ws="ws_test", book="mj_synth", cluster_key="ws_pair_reason")
    assert report["decide_dir"] == "seed_admit"
    assert report["pages_scanned"] == 1
    assert report["total_cells"] == 3
    assert report["open_cells"] == 2
    assert report["bucket_counts"] == {
        ORT.BUCKET_A_LOCKED_HOLD: 1,
        ORT.BUCKET_B1_STRICT_DUAL: 1,
    }
    assert report["b1_strict_dual_clean_count"] == 1
    assert report["aux_products"]["glyph_match"] == 1
    assert report["aux_products"]["align_ref"] == 1
    assert report["aux_products"]["context_decide"] == 0

    # CLI smoke check (also passes --open-ids-json / --origins-json / --out-json)
    open_ids_path = tmp_path / "open_ids.json"
    origins_path = tmp_path / "origins.json"
    out_path = tmp_path / "out.json"
    open_ids_path.write_text(json.dumps(["mj:1:1:2", "mj:1:1:3"]), encoding="utf-8")
    origins_path.write_text(json.dumps({"mj:1:1:2": "human"}), encoding="utf-8")

    cli_script = Path(__file__).resolve().parents[2] / "scripts" / "triage_open_reviews.py"
    proc = subprocess.run(
        [
            sys.executable,
            str(cli_script),
            "--pack-dir",
            str(vol),
            "--ws",
            "ws_test",
            "--book",
            "mj_synth",
            "--open-ids-json",
            str(open_ids_path),
            "--origins-json",
            str(origins_path),
            "--out-json",
            str(out_path),
            "--cluster-key",
            "book_pair_reason",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "open=2/3" in proc.stdout
    written = json.loads(out_path.read_text(encoding="utf-8"))
    assert written["open_cells"] == 2
    assert written["clusters"]["key"] == "book_pair_reason"


def test_triage_workspace_hybrid_char_decide_over_seed_admit(tmp_path: Path):
    vol = tmp_path / "hyb_vol"
    cd = vol / "char_decide"
    sa = vol / "seed_admit"
    cd.mkdir(parents=True)
    sa.mkdir(parents=True)

    # p0001 exists in BOTH: char_decide must win over seed_admit
    p1_old = {
        "seed_admit": {
            "page": 1,
            "columns": [{"col": 1, "chars": [{"id": "h:1:1:1", "slot": 1, "admit": False, "char": "舊"}]}],
        }
    }
    p1_new = {
        "char_decide": {
            "page": 1,
            "columns": [{"col": 1, "chars": [{"id": "h:1:1:1", "slot": 1, "admit": False, "char": "新"}]}],
        }
    }
    # p0002 exists ONLY in seed_admit: fallback must include it
    p2_sa = {
        "seed_admit": {
            "page": 2,
            "columns": [{"col": 1, "chars": [{"id": "h:2:1:1", "slot": 1, "admit": False, "char": "留"}]}],
        }
    }
    (sa / "p0001.json").write_text(json.dumps(p1_old, ensure_ascii=False), encoding="utf-8")
    (cd / "p0001.json").write_text(json.dumps(p1_new, ensure_ascii=False), encoding="utf-8")
    (sa / "p0002.json").write_text(json.dumps(p2_sa, ensure_ascii=False), encoding="utf-8")

    report = ORT.triage_workspace(vol, ws="ws_hyb", book="hyb_vol")
    assert report["pages_scanned"] == 2
    assert report["decide_dir"] == "char_decide"
    assert report["decide_sources"] == {"char_decide": 1, "seed_admit": 1}
    assert report["total_cells"] == 2
    assert report["open_cells"] == 2
    by_id = {it["cell_id"]: it["current_char"] for it in report["items"]}
    assert by_id == {"h:1:1:1": "新", "h:2:1:1": "留"}


def test_resolve_origins_with_borrow_and_workspace(tmp_path: Path):
    """借库 <ws>: 前缀与裸 ID 在 resolve_origins_with_borrow 及 triage_workspace 中双向兼容且不猜冲突。"""
    # 1. Exact match beats bare fallback
    assert ORT.resolve_origins_with_borrow(
        {"988g3f0wsu:v2:1:2:3:4": "ai", "v2:1:2:3:4": "human"},
        "988g3f0wsu:v2:1:2:3:4",
    ) == "ai"
    # 2. Prefixed key falls back to bare origins entry
    assert ORT.resolve_origins_with_borrow(
        {"v2:1:2:3:4": "human"},
        "988g3f0wsu:v2:1:2:3:4",
    ) == "human"
    # 3. Bare key matches unique prefixed origins entry
    assert ORT.resolve_origins_with_borrow(
        {"988g3f0wsu:v2:1:2:3:4": "human"},
        "v2:1:2:3:4",
    ) == "human"
    # 4. Conflicting multi-ws prefixed entries for same bare key -> None (do not guess)
    assert ORT.resolve_origins_with_borrow(
        {"ws1:v2:1:2:3:4": "human", "ws2:v2:1:2:3:4": "ai"},
        "v2:1:2:3:4",
    ) is None
    # 5. Plain 4-part book:page:col:slot ID does not strip book prefix
    assert ORT.resolve_origins_with_borrow({"2:3:4": "human"}, "01:2:3:4") is None

    # 6. End-to-end triage_workspace: prefixed cand_id with bare origins AND bare cand_id with prefixed origins
    vol = tmp_path / "borrow_vol"
    cd = vol / "char_decide"
    gm = vol / "glyph_match"
    ar = vol / "align_ref"
    cd.mkdir(parents=True)
    gm.mkdir(parents=True)
    ar.mkdir(parents=True)

    page_cd = {
        "char_decide": {
            "page": 1,
            "columns": [
                {
                    "col": 1,
                    "chars": [
                        {"id": "bw:1:1:1", "slot": 1, "admit": False, "char": "為", "provenance": "align"},
                        {"id": "bw:1:1:2", "slot": 2, "admit": False, "char": "雲", "provenance": "align"},
                    ],
                }
            ],
        }
    }
    page_gm = {
        "glyph_match": {
            "columns": [
                {
                    "col": 1,
                    "chars": [
                        {"id": "bw:1:1:1", "candidates": [["為", 0.96], ["爲", 0.90]], "verdict": "same", "cand_id": "988g3f0wsu:v2:1:2:3:4"},
                        {"id": "bw:1:1:2", "candidates": [["雲", 0.95], ["云", 0.89]], "verdict": "same", "cand_id": "v2:9:8:7:6"},
                    ],
                }
            ]
        }
    }
    page_ar = {
        "align_ref": {
            "chars": [
                {"id": "bw:1:1:1", "align_char": "為", "align_op": "equal"},
                {"id": "bw:1:1:2", "align_char": "雲", "align_op": "equal"},
            ]
        }
    }
    (cd / "p0001.json").write_text(json.dumps(page_cd, ensure_ascii=False), encoding="utf-8")
    (gm / "p0001.json").write_text(json.dumps(page_gm, ensure_ascii=False), encoding="utf-8")
    (ar / "p0001.json").write_text(json.dumps(page_ar, ensure_ascii=False), encoding="utf-8")

    report = ORT.triage_workspace(
        vol,
        ws="ws_borrow",
        book="borrow_vol",
        origins={"v2:1:2:3:4": "human", "otherws:v2:9:8:7:6": "human"},
    )
    by_id = {it["cell_id"]: it for it in report["items"]}
    assert by_id["bw:1:1:1"]["lib_origin"] == "human"
    assert by_id["bw:1:1:1"]["bucket"] == ORT.BUCKET_B1_STRICT_DUAL
    assert by_id["bw:1:1:2"]["lib_origin"] == "human"
    assert by_id["bw:1:1:2"]["bucket"] == ORT.BUCKET_B1_STRICT_DUAL


def test_triage_scorecard_risk_ranking_and_cli_flag(tmp_path: Path):
    """可选 scorecard 按 raw p_error 降序排列高危待审格，且 scorecard=None 保持 100% 向后兼容。"""
    from open_guji_cv.steps.admit_policy import bundled_shadow_scorecard_path, load_shadow_scorecard

    card = load_shadow_scorecard("bundled")

    # Low-risk pending cell: strong dual evidence (human lib + exact ref + wide gap)
    r_low = AdmitRec(
        id="rk:1:1:1",
        slot=1,
        admit=False,
        char="為",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "為", "match_ref"],
            "ledger": {"v": 2, "ref": ["為", "equal"], "lib": ["為", 0.96, "human", 0.08]},
        },
    )
    # High-risk pending cell: near_form doubt + opposing ref + tiny lib gap + unsure verdict
    r_high = AdmitRec(
        id="rk:1:1:2",
        slot=2,
        admit=False,
        char="日",
        channel=None,
        provenance="align",
        doubts=["near_form", "tall_box"],
        evidence={"lib_origin": "missing"},
    )
    gm_low = {"candidates": [["為", 0.96], ["爲", 0.88]], "verdict": "same"}
    gm_high = {"candidates": [["日", 0.56], ["曰", 0.556]], "verdict": "unsure"}
    ar_low = {"align_char": "為", "align_op": "equal"}
    ar_high = {"align_char": "曰", "align_op": "replace"}

    sig_low = CS.extract_cell_signals(r_low, gm_rec=gm_low, align_rec=ar_low)
    sig_high = CS.extract_cell_signals(r_high, gm_rec=gm_high, align_rec=ar_high)

    # 1. Backward compatibility when scorecard=None
    plain_low = ORT.triage_cell(sig_low, current_char="為")
    assert "scorer_p_error" not in plain_low
    assert "scorer_top_reasons" not in plain_low
    assert "high_risk_rank" not in plain_low

    # 2. triage_cell with scorecard attaches rounded scorer_p_error and <=3 compact reasons
    scored_low = ORT.triage_cell(sig_low, current_char="為", scorecard=card)
    scored_high = ORT.triage_cell(sig_high, current_char="日", scorecard=card)
    assert isinstance(scored_low["scorer_p_error"], float)
    assert isinstance(scored_high["scorer_p_error"], float)
    assert 0.0 <= scored_low["scorer_p_error"] < scored_high["scorer_p_error"] <= 1.0
    assert isinstance(scored_high["scorer_top_reasons"], list)
    assert 1 <= len(scored_high["scorer_top_reasons"]) <= 3
    assert all(isinstance(s, str) for s in scored_high["scorer_top_reasons"])

    # 3. triage_workspace sorts pending items by scorer_p_error desc with high_risk_rank
    vol = tmp_path / "rank_vol"
    cd = vol / "char_decide"
    gm = vol / "glyph_match"
    ar = vol / "align_ref"
    cd.mkdir(parents=True)
    gm.mkdir(parents=True)
    ar.mkdir(parents=True)

    page_cd = {
        "char_decide": {
            "page": 1,
            "columns": [
                {
                    "col": 1,
                    "chars": [
                        {
                            "id": "rk:1:1:1",
                            "slot": 1,
                            "admit": False,
                            "char": "為",
                            "channel": None,
                            "provenance": "align",
                            "evidence": {
                                "trail_base": [True, "為", "match_ref"],
                                "ledger": {"v": 2, "ref": ["為", "equal"], "lib": ["為", 0.96, "human", 0.08]},
                            },
                        },
                        {
                            "id": "rk:1:1:2",
                            "slot": 2,
                            "admit": False,
                            "char": "日",
                            "channel": None,
                            "provenance": "align",
                            "doubts": ["near_form", "tall_box"],
                            "evidence": {"lib_origin": "missing"},
                        },
                    ],
                }
            ],
        }
    }
    page_gm = {
        "glyph_match": {
            "columns": [
                {
                    "col": 1,
                    "chars": [
                        {"id": "rk:1:1:1", **gm_low},
                        {"id": "rk:1:1:2", **gm_high},
                    ],
                }
            ]
        }
    }
    page_ar = {
        "align_ref": {
            "chars": [
                {"id": "rk:1:1:1", **ar_low},
                {"id": "rk:1:1:2", **ar_high},
            ]
        }
    }
    (cd / "p0001.json").write_text(json.dumps(page_cd, ensure_ascii=False), encoding="utf-8")
    (gm / "p0001.json").write_text(json.dumps(page_gm, ensure_ascii=False), encoding="utf-8")
    (ar / "p0001.json").write_text(json.dumps(page_ar, ensure_ascii=False), encoding="utf-8")

    # Without scorecard: original scan order preserved, no scorer fields
    rep_plain = ORT.triage_workspace(vol, ws="ws_rk", book="rank_vol")
    assert "scorer" not in rep_plain
    assert [it["cell_id"] for it in rep_plain["items"]] == ["rk:1:1:1", "rk:1:1:2"]
    assert all("scorer_p_error" not in it and "high_risk_rank" not in it for it in rep_plain["items"])

    # With scorecard: higher-risk rk:1:1:2 ranked #1 ahead of rk:1:1:1 (#2)
    rep_scored = ORT.triage_workspace(vol, ws="ws_rk", book="rank_vol", scorecard=card)
    assert rep_scored["scorer"]["fingerprint"] == card.fingerprint()
    assert rep_scored["scorer"]["threshold_p_error"] == 0.005
    assert rep_scored["scorer"]["high_risk_count"] >= 1
    assert [it["cell_id"] for it in rep_scored["items"]] == ["rk:1:1:2", "rk:1:1:1"]
    assert [it["high_risk_rank"] for it in rep_scored["items"]] == [1, 2]
    assert rep_scored["items"][0]["scorer_p_error"] > rep_scored["items"][1]["scorer_p_error"]

    # 4. CLI --scorecard bundled and explicit JSON path
    cli_script = Path(__file__).resolve().parents[2] / "scripts" / "triage_open_reviews.py"
    for spec in ("bundled", str(bundled_shadow_scorecard_path())):
        out_json = tmp_path / f"cli_{Path(spec).stem}.json"
        proc = subprocess.run(
            [
                sys.executable,
                str(cli_script),
                "--pack-dir",
                str(vol),
                "--ws",
                "ws_rk",
                "--book",
                "rank_vol",
                "--scorecard",
                spec,
                "--out-json",
                str(out_json),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert "high_risk=" in proc.stdout
        written = json.loads(out_json.read_text(encoding="utf-8"))
        assert [it["cell_id"] for it in written["items"]] == ["rk:1:1:2", "rk:1:1:1"]
        assert written["items"][0]["high_risk_rank"] == 1
        assert written["scorer"]["fingerprint"] == card.fingerprint()


