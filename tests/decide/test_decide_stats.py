"""decide_stats（CV4 2026-12-22）：合成产物，不碰真书。"""
import json

from open_guji_cv.eval import decide_stats as ds


def _vol(tmp_path, with_env=True):
    b = tmp_path / "bk"
    (b / "char_decide").mkdir(parents=True)
    chars = []
    spec = [(True, "甲", "match_ref", None, {"wenyi": 1}),
            (True, "乙", "match_ref", None, {"trail": [["noref_bar", "-", None, None]]}),
            (True, "丙", "pair_clf", None, {"pair_clf_admit": {"pair": "髙高", "clf": "x"}}),
            (True, "丁", "human", None, {"pin_level": "ai"}),
            (False, "戊", None, "ref_gap", {}), (False, "己", None, "ref_gap", {}),
            (False, "庚", None, "seg_defect", {"trail": [["small_box", "-", None, None]]})]
    for i, (a, c, ch, pr, ev) in enumerate(spec, 1):
        chars.append({"id": f"bk:1:1:{i}", "slot": i, "admit": a, "char": c if a else None, "channel": ch,
                      "provenance": "human" if ch == "human" else "match", "pending_reason": pr, "doubts": [], "evidence": ev})
    (b / "char_decide" / "p0001.json").write_text(json.dumps({"char_decide": {"page": 1, "alt_cols": [4], "columns": [{"col": 1, "chars": chars}]}}), "utf-8")
    if with_env:
        (b / "_deps.json").write_text(json.dumps({"glyph_db": {"path": "/x/glyph-g24.db", "exemplars": 10, "fingerprint": "ff", "store_has_exemplars": True}}), "utf-8")
        ent = {"key": "p0001", "status": "ok", "self_hash": "h", "cv_commit": "c" * 40, "cv_version": "0.12.12", "param_parts": {}}
        (b / "char_decide" / "_manifest.jsonl").write_text(json.dumps(ent) + "\n", "utf-8")
    return b


def test_final_and_evidence(tmp_path):
    st = ds.decide_stats(_vol(tmp_path))
    assert st[("decide_final", "cells")].value == 7
    assert st[("decide_final", "admit_rate")].value == round(4 / 7, 6)
    assert st[("decide_final", "seg_defect_pending_rate")].value == round(1 / 7, 6)
    assert st[("decide_final", "channel_share.match_ref")].value == 0.5 and st[("decide_final", "channel_share.human")].value == 0.25
    assert st[("decide_final", "reason_share.ref_gap")].value == round(2 / 3, 6)
    assert st[("decide_final", "human_share")].value == round(1 / 7, 6)
    assert st[("decide_final", "ai_pin_admit_cells")].value == 1
    assert st[("decide_final", "ruling_class.ai")].value == 0.25
    assert st[("decide_final", "ruling_unknown_level_cells")].value == 0
    assert st[("decide_final", "pair_clf_admit_cells")].value == 1
    assert st[("decide_final", "alt_col_count")].value == 1
    assert st[("decide_evidence", "non_match_ref_admit_rate")].value == 0.5
    assert st[("decide_evidence", "gate_hit.small_box")].value == 1
    assert st[("decide_evidence", "gate_hit.noref_bar")].value == 1
    assert st[("decide_evidence", "admit_with_wenyi_rate")].value == round(1 / 3, 6)   # 机器放行 3 格里 1 格有文意证据
    assert st[("decide_evidence", "trail_act.minus")].value == 2
    assert st[("decide_evidence", "trail_act.plus")].value == 0
    assert st[("decide_evidence", "trail_multiflip_cells")].value == 0
    assert st[("decide_evidence", "ledger_single_ev_share")].value is None
    assert st[("decide_evidence", "ledger_multi_ev_share")].value is None
    assert st[("cell_state", "cell_state_coverage")].value is None
    assert st[("decide_env", "comparable")].value in (0, 1)


def test_no_product_no_keys(tmp_path):
    (tmp_path / "empty").mkdir()
    assert ds.decide_stats(tmp_path / "empty") == {}


def test_tvq_format_and_small_sample(tmp_path):
    st = ds.decide_stats(_vol(tmp_path))
    st[("decide_final", "missing_demo")] = ds.Stat(None, "rate", None)
    rows = ds.to_tvq("bk", "1", st, "2026-12-22T08:00:00Z")
    r = {x["tag"]: x for x in rows}
    x = r["BOOK.bk.1.DEC.ADMIT_RATE"]
    assert set(x) == {"ts", "tag", "value", "n", "window", "unit", "quality", "src", "detail"}
    assert x["quality"] == "UNCERTAIN" and x["n"] == 7 and x["unit"] == "ratio"       # n<20
    assert "BOOK.bk.1.DEC.CHANNEL_SHARE_MATCH_REF" in r
    assert "BOOK.bk.1.DEC.SEG_DEFECT_PENDING_RATE" in r
    assert "BOOK.bk.1.DEC.GATE_HIT_SMALL_BOX" in r
    assert r["BOOK.bk.1.DEC.CELL_STATE_COVERAGE"]["value"] is None
    assert r["BOOK.bk.1.DEC.CELL_STATE_COVERAGE"]["quality"] == "MISSING"
    assert r["BOOK.bk.1.DEC.LEDGER_SINGLE_EV_SHARE"]["quality"] == "MISSING"
    m = r["BOOK.bk.1.DEC.MISSING_DEMO"]
    assert m["value"] is None and m["quality"] == "MISSING" and m["n"] is None
    prog = ds.to_rows(st)
    assert {"section", "key", "value", "unit"} <= set(prog[0])


def test_cell_state_trail_ledger_and_probe_ai_pin(tmp_path):
    b = tmp_path / "bk2"
    (b / "char_decide").mkdir(parents=True)
    (b / "cell_state").mkdir(parents=True)
    chars = [
        {"id": "bk2:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "match_ref",
         "provenance": "align", "pending_reason": None, "doubts": [],
         "evidence": {"ledger": {"v": 2, "c": ["lib", "ref"]},
                      "trail": [["lane_a", "+", "甲", "match_ref"], ["pair_form", "c", "甲", "match_ref"]]}},
        {"id": "bk2:1:1:2", "slot": 2, "admit": True, "char": "乙", "channel": "human",
         "provenance": "human", "pending_reason": None, "doubts": [],
         "evidence": {"pin_level": "ai", "ledger": {"v": 2, "c": ["lib"]},
                      "probe_ai_pin": ["pair_check", "second_evidence_missing"]}},
        {"id": "bk2:1:1:3", "slot": 3, "admit": False, "char": None, "channel": None,
         "provenance": "match", "pending_reason": "near_form_guard", "doubts": [],
         "evidence": {"trail": [["g1", "-", "丙", None], ["g2", "r", "丁", None]]}},
    ]
    (b / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars}]}}), "utf-8"
    )
    cs_page = {
        "cell_state": {
            "page": 1,
            "alt_ran": True,
            "cells": [
                {"id": "bk2:1:1:1", "col": 1, "slot": 1, "state": "char"},
                {"id": "bk2:1:1:2", "col": 1, "slot": 2, "state": "seal"},
                {"id": "bk2:1:1:3", "col": 1, "slot": 3, "state": "seg_bad"},
                {"id": "bk2:1:1:4", "col": 1, "slot": 4, "state": "non_char"},
            ],
            "occluded": {"bk2:1:1:2": [0.8, "乙", "coord"]},
            "seal_blank": [{"col": 1, "slot": 2, "sub": "", "seal_score": 0.9, "overlap": 0.8}],
            "seg_box": {"bk2:1:1:3": ["tall"]},
            "ink_flags": {"bk2:1:1:2": ["ink_seal"], "bk2:1:1:4": ["ink_speck"]},
            "jiazhu_uneven": {"1": [[1, 2]]},
            "header_lines": {"1": "卷一", "2": "卷二"},
        }
    }
    (b / "cell_state" / "p0001.json").write_text(json.dumps(cs_page), "utf-8")
    st = ds.decide_stats(b)
    assert st[("cell_state", "cell_state_coverage")].value == 1.0
    assert st[("cell_state", "cell_state_alt_ran_pages")].value == 1
    assert st[("cell_state", "cell_state_share.char")].value == 0.25
    assert st[("cell_state", "cell_state_share.blank")].value == 0.0
    assert st[("cell_state", "cell_state_share.occluded")].value == 0.0
    assert st[("cell_state", "cell_state_share.seal")].value == 0.25
    assert st[("cell_state", "cell_state_share.seg_bad")].value == 0.25
    assert st[("cell_state", "cell_state_share.non_char")].value == 0.25
    assert st[("cell_state", "cell_state_detector.occluded")].value == 1
    assert st[("cell_state", "cell_state_detector.seal_blank")].value == 1
    assert st[("cell_state", "cell_state_detector.seg_box")].value == 1
    assert st[("cell_state", "cell_state_detector.ink_seal")].value == 1
    assert st[("cell_state", "cell_state_detector.ink_speck")].value == 1
    assert st[("cell_state", "cell_state_detector.jiazhu_uneven")].value == 1
    assert st[("cell_state", "cell_state_detector.header_lines")].value == 2
    assert st[("decide_evidence", "trail_act.plus")].value == 1
    assert st[("decide_evidence", "trail_act.minus")].value == 1
    assert st[("decide_evidence", "trail_act.char_fix")].value == 1
    assert st[("decide_evidence", "trail_act.review_fix")].value == 1
    assert st[("decide_evidence", "trail_multiflip_cells")].value == 2
    assert st[("decide_evidence", "ledger_single_ev_share")].value == 0.5
    assert st[("decide_evidence", "ledger_multi_ev_share")].value == 0.5
    assert st[("decide_evidence", "probe_ai_pin_pair_check_cells")].value == 1
    assert st[("decide_evidence", "probe_ai_pin_second_ev_cells")].value == 1
    rows = {x["tag"]: x for x in ds.to_tvq("bk2", "1", st, "2026-12-26T00:00:00Z")}
    for expected in (
        "BOOK.bk2.1.DEC.CELL_STATE_COVERAGE",
        "BOOK.bk2.1.DEC.CELL_STATE_ALT_RAN_PAGES",
        "BOOK.bk2.1.DEC.CELL_STATE_SHARE_CHAR",
        "BOOK.bk2.1.DEC.CELL_STATE_DETECTOR_INK_SEAL",
        "BOOK.bk2.1.DEC.TRAIL_ACT_PLUS",
        "BOOK.bk2.1.DEC.TRAIL_MULTIFLIP_CELLS",
        "BOOK.bk2.1.DEC.LEDGER_SINGLE_EV_SHARE",
        "BOOK.bk2.1.DEC.LEDGER_MULTI_EV_SHARE",
        "BOOK.bk2.1.DEC.PROBE_AI_PIN_PAIR_CHECK_CELLS",
        "BOOK.bk2.1.DEC.PROBE_AI_PIN_SECOND_EV_CELLS",
        "BOOK.bk2.1.DEC.TRAIL_UNTRACKED_CELLS",
    ):
        assert expected in rows
    # 旧包无 trail_untracked 字段：必须输出 None + MISSING，绝不伪造 0
    assert rows["BOOK.bk2.1.DEC.TRAIL_UNTRACKED_CELLS"]["value"] is None
    assert rows["BOOK.bk2.1.DEC.TRAIL_UNTRACKED_CELLS"]["quality"] == "MISSING"
    # 旧包无 decision_trace：不出 signal_hit / policy_hit
    assert not any("SIGNAL_HIT_" in k or "POLICY_HIT_" in k for k in rows)


def test_trail_untracked_and_policy_trace_metrics(tmp_path):
    b = tmp_path / "bk3"
    (b / "char_decide").mkdir(parents=True)
    chars_p1 = [
        {
            "id": "bk3:1:1:1",
            "slot": 1,
            "admit": False,
            "char": "為",
            "channel": None,
            "provenance": "align",
            "pending_reason": "near_form_guard",
            "doubts": ["ref_only_form"],
            "evidence": {
                "trail": [["ref_only_form", "-", "為", None]],
                "decision_trace": {
                    "mode": "compat",
                    "compat": False,
                    "shadow": False,
                    "agree": True,
                    "ind": ["TEXT_REF"],
                    "ind_n": 1,
                    "hits": ["ref_only_form"],
                    "pick": "為",
                },
            },
        },
        {
            "id": "bk3:1:1:2",
            "slot": 2,
            "admit": True,
            "char": "日",
            "channel": "match_ref",
            "provenance": "align",
            "pending_reason": None,
            "doubts": [],
            "evidence": {
                "decision_trace": {
                    "mode": "compat",
                    "compat": True,
                    "shadow": True,
                    "agree": True,
                    "ind": ["GLYPH_LIB_IND", "TEXT_REF"],
                    "ind_n": 2,
                    "hits": [],
                    "pick": "日",
                }
            },
        },
    ]
    (b / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "trail_untracked": 0, "columns": [{"col": 1, "chars": chars_p1}]}}),
        "utf-8",
    )
    (b / "char_decide" / "p0002.json").write_text(
        json.dumps({"char_decide": {"page": 2, "trail_untracked": 2, "columns": [{"col": 1, "chars": [chars_p1[1]]}]}}),
        "utf-8",
    )
    st = ds.decide_stats(b)
    assert st[("decide_evidence", "trail_untracked_cells")].value == 2
    assert st[("decide_evidence", "signal_hit.TEXT_REF")].value == 3
    assert st[("decide_evidence", "signal_hit.GLYPH_LIB_IND")].value == 2
    assert st[("decide_evidence", "policy_hit.ref_only_form")].value == 1
    rows = {x["tag"]: x for x in ds.to_tvq("bk3", "1", st, "2026-12-26T00:00:00Z")}
    assert rows["BOOK.bk3.1.DEC.TRAIL_UNTRACKED_CELLS"]["value"] == 2
    assert rows["BOOK.bk3.1.DEC.TRAIL_UNTRACKED_CELLS"]["quality"] == "GOOD"
    assert rows["BOOK.bk3.1.DEC.SIGNAL_HIT_TEXT_REF"]["value"] == 3
    assert rows["BOOK.bk3.1.DEC.POLICY_HIT_REF_ONLY_FORM"]["value"] == 1


def test_policy_1_to_0_reason_breakdown(tmp_path):
    """compat=True & shadow=False 且带 decision_trace.reason 时，decide_stats 输出 policy_1_to_0_reason.<reason>。"""
    b = tmp_path / "bk_p10"
    (b / "char_decide").mkdir(parents=True)
    chars = [
        {"id": "bk:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "match_solo", "evidence": {
            "decision_trace": {"mode": "compat", "compat": True, "shadow": False, "agree": False, "reason": "hold:coord_conflict"},
        }},
        {"id": "bk:1:1:2", "slot": 2, "admit": True, "char": "乙", "channel": "match_ref", "evidence": {
            "decision_trace": {"mode": "compat", "compat": True, "shadow": False, "agree": False, "reason": "hold:variant_tie"},
        }},
        {"id": "bk:1:1:3", "slot": 3, "admit": True, "char": "丙", "channel": "match_ref", "evidence": {
            "decision_trace": {"mode": "compat", "compat": True, "shadow": False, "agree": False, "reason": "hold:variant_tie"},
        }},
        {"id": "bk:1:1:4", "slot": 4, "admit": False, "char": "丁", "channel": None, "evidence": {
            "decision_trace": {"mode": "compat", "compat": False, "shadow": False, "agree": True, "reason": "hold:variant_tie"},
        }},
    ]
    (b / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars}]}}),
        "utf-8",
    )
    st = ds.decide_stats(b)
    assert st[("decide_evidence", "policy_1_to_0_reason.hold:variant_tie")].value == 2
    assert st[("decide_evidence", "policy_1_to_0_reason.hold:coord_conflict")].value == 1


def test_w15_probes_and_shadow_scorer_stats(tmp_path):
    """W15 SCADA 指标：缺 decision_trace/scorer 时严格 None+MISSING，存在时准确计数与比率。"""
    # Case 1: no decision_trace at all -> all 4 metrics None + MISSING
    b1 = tmp_path / "w15_miss"
    (b1 / "char_decide").mkdir(parents=True)
    (b1 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": [
            {"id": "w15_miss:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "match_ref", "evidence": {}},
        ]}]}}),
        "utf-8",
    )
    st1 = ds.decide_stats(b1)
    for k in (
        "probe_ai_lib_channel_cells",
        "probe_split_ref_oppose_cells",
        "scorer_shadow_agree_rate",
        "scorer_high_risk_admit_cells",
    ):
        assert st1[("decide_evidence", k)].value is None
    rows1 = {x["tag"]: x for x in ds.to_tvq("w15_miss", "1", st1, "2026-12-27T00:00:00Z")}
    for tag in (
        "BOOK.w15_miss.1.DEC.PROBE_AI_LIB_CHANNEL_CELLS",
        "BOOK.w15_miss.1.DEC.PROBE_SPLIT_REF_OPPOSE_CELLS",
        "BOOK.w15_miss.1.DEC.SCORER_SHADOW_AGREE_RATE",
        "BOOK.w15_miss.1.DEC.SCORER_HIGH_RISK_ADMIT_CELLS",
    ):
        assert rows1[tag]["value"] is None
        assert rows1[tag]["quality"] == "MISSING"

    # Case 2: decision_trace present (0 hits), no scorer -> probes 0 (GOOD), scorer still None+MISSING
    b2 = tmp_path / "w15_trace_only"
    (b2 / "char_decide").mkdir(parents=True)
    (b2 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": [
            {"id": "w15_trace_only:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "match_ref",
             "evidence": {"decision_trace": {"hits": []}}},
        ]}]}}),
        "utf-8",
    )
    st2 = ds.decide_stats(b2)
    assert st2[("decide_evidence", "probe_ai_lib_channel_cells")].value == 0
    assert st2[("decide_evidence", "probe_split_ref_oppose_cells")].value == 0
    assert st2[("decide_evidence", "scorer_shadow_agree_rate")].value is None
    assert st2[("decide_evidence", "scorer_high_risk_admit_cells")].value is None

    # Case 3: decision_trace with W15 probes + scorer compact payloads
    b3 = tmp_path / "w15_full"
    (b3 / "char_decide").mkdir(parents=True)
    chars3 = [
        # agree admit (p_err <= thr, rail=None) + ai_lib probe
        {"id": "w15_full:1:1:1", "slot": 1, "admit": True, "char": "甲", "channel": "ref_lib",
         "evidence": {"decision_trace": {
             "hits": ["ai_lib_in_lib_channel"],
             "scorer": {"p_err": 0.001, "thr": 0.002, "logit": 6.9, "top_pos": [], "top_neg": [], "rail": None},
         }}},
        # high-risk admit (admit=True, p_err > thr) + split_ref probe
        {"id": "w15_full:1:1:2", "slot": 2, "admit": True, "char": "已", "channel": "split_ref",
         "evidence": {"decision_trace": {
             "hits": ["split_ref_lib_oppose"],
             "scorer": {"p_err": 0.05, "thr": 0.002, "logit": 2.9, "top_pos": [], "top_neg": [], "rail": None},
         }}},
        # agree hold via rail_block (admit=False, p_err=0.0, rail="hold:tall_box" -> sc_admit=False)
        {"id": "w15_full:1:1:3", "slot": 3, "admit": False, "char": "乙", "channel": None,
         "evidence": {"decision_trace": {
             "hits": ["tall_box", "ai_lib_in_lib_channel"],
             "scorer": {"p_err": 0.0, "thr": 0.002, "logit": 10.0, "top_pos": [], "top_neg": [], "rail": "hold:tall_box"},
         }}},
        # disagree hold (admit=False, scorer says admit=True) -> not high_risk_admit
        {"id": "w15_full:1:1:4", "slot": 4, "admit": False, "char": "丙", "channel": None,
         "evidence": {"decision_trace": {
             "hits": [],
             "scorer": {"p_err": 0.0005, "thr": 0.002, "logit": 7.6, "top_pos": [], "top_neg": [], "rail": None},
         }}},
    ]
    (b3 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars3}]}}),
        "utf-8",
    )
    st3 = ds.decide_stats(b3)
    assert st3[("decide_evidence", "probe_ai_lib_channel_cells")].value == 2
    assert st3[("decide_evidence", "probe_split_ref_oppose_cells")].value == 1
    assert st3[("decide_evidence", "scorer_shadow_agree_rate")].value == 0.5
    assert st3[("decide_evidence", "scorer_shadow_agree_rate")].n == 4
    assert st3[("decide_evidence", "scorer_shadow_agree_rate")].detail == {
        "agree": 2,
        "disagree": 2,
        "traced_scored": 4,
        "traced_agree": 2,
    }
    assert st3[("decide_evidence", "scorer_high_risk_admit_cells")].value == 1
    rows3 = {x["tag"]: x for x in ds.to_tvq("w15_full", "1", st3, "2026-12-27T00:00:00Z")}
    assert rows3["BOOK.w15_full.1.DEC.PROBE_AI_LIB_CHANNEL_CELLS"]["value"] == 2
    assert rows3["BOOK.w15_full.1.DEC.PROBE_AI_LIB_CHANNEL_CELLS"]["quality"] == "GOOD"
    assert rows3["BOOK.w15_full.1.DEC.PROBE_SPLIT_REF_OPPOSE_CELLS"]["value"] == 1
    assert rows3["BOOK.w15_full.1.DEC.SCORER_SHADOW_AGREE_RATE"]["value"] == 0.5
    assert rows3["BOOK.w15_full.1.DEC.SCORER_SHADOW_AGREE_RATE"]["quality"] == "UNCERTAIN"  # n=4 < 20
    assert rows3["BOOK.w15_full.1.DEC.SCORER_HIGH_RISK_ADMIT_CELLS"]["value"] == 1
    assert rows3["BOOK.w15_full.1.DEC.SCORER_HIGH_RISK_ADMIT_CELLS"]["quality"] == "GOOD"


def test_scorer_shadow_agree_rate_sparse_write_and_reverse_disagree(tmp_path):
    """稀疏写回下 scorer_shadow_agree_rate 必须以全册格数 n 为分母，不因跳过干净一致格产生选择偏差。"""
    # 1. 100 cells: 98 untraced clean agrees + 1 traced agree + 1 traced high-risk disagree -> 0.99 (not 0.50)
    b1 = tmp_path / "sparse_hr"
    (b1 / "char_decide").mkdir(parents=True)
    chars1 = [
        {"id": f"sparse_hr:1:1:{i}", "slot": i, "admit": True, "char": "甲", "channel": "match_ref", "evidence": {}}
        for i in range(1, 99)
    ]
    chars1.append({
        "id": "sparse_hr:1:1:99",
        "slot": 99,
        "admit": True,
        "char": "乙",
        "channel": "match_ref",
        "evidence": {
            "decision_trace": {
                "hits": [],
                "scorer": {"p_err": 0.001, "thr": 0.005, "logit": 6.9, "top_pos": [], "top_neg": [], "rail": None},
            }
        },
    })
    chars1.append({
        "id": "sparse_hr:1:1:100",
        "slot": 100,
        "admit": True,
        "char": "丙",
        "channel": "match_solo",
        "evidence": {
            "decision_trace": {
                "hits": [],
                "scorer": {"p_err": 0.05, "thr": 0.005, "logit": 2.9, "top_pos": [], "top_neg": [], "rail": None},
            }
        },
    })
    (b1 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars1}]}}),
        "utf-8",
    )
    st1 = ds.decide_stats(b1)
    rate1 = st1[("decide_evidence", "scorer_shadow_agree_rate")]
    assert rate1.value == 0.99
    assert rate1.n == 100
    assert rate1.detail == {"agree": 99, "disagree": 1, "traced_scored": 2, "traced_agree": 1}
    assert st1[("decide_evidence", "scorer_high_risk_admit_cells")].value == 1
    assert st1[("decide_evidence", "scorer_high_risk_admit_cells")].n == 100
    assert st1[("decide_evidence", "scorer_high_risk_admit_cells")].detail == {"scored_cells": 2}
    rows1 = {x["tag"]: x for x in ds.to_tvq("sparse_hr", "1", st1, "2026-12-27T00:00:00Z")}
    assert rows1["BOOK.sparse_hr.1.DEC.SCORER_SHADOW_AGREE_RATE"]["value"] == 0.99
    assert rows1["BOOK.sparse_hr.1.DEC.SCORER_SHADOW_AGREE_RATE"]["n"] == 100
    assert rows1["BOOK.sparse_hr.1.DEC.SCORER_SHADOW_AGREE_RATE"]["quality"] == "GOOD"

    # 2. Reverse disagreement (admit=False, sc_admit=True) is also counted in disagree (not high_risk_admit)
    b2 = tmp_path / "sparse_rev"
    (b2 / "char_decide").mkdir(parents=True)
    chars2 = [
        {"id": f"sparse_rev:1:1:{i}", "slot": i, "admit": True, "char": "甲", "channel": "match_ref", "evidence": {}}
        for i in range(1, 98)
    ]
    chars2.extend([
        {
            "id": "sparse_rev:1:1:98",
            "slot": 98,
            "admit": True,
            "char": "乙",
            "channel": "match_ref",
            "evidence": {
                "decision_trace": {
                    "hits": [],
                    "scorer": {"p_err": 0.001, "thr": 0.005, "logit": 6.9, "top_pos": [], "top_neg": [], "rail": None},
                }
            },
        },
        {
            "id": "sparse_rev:1:1:99",
            "slot": 99,
            "admit": True,
            "char": "丙",
            "channel": "match_solo",
            "evidence": {
                "decision_trace": {
                    "hits": [],
                    "scorer": {"p_err": 0.05, "thr": 0.005, "logit": 2.9, "top_pos": [], "top_neg": [], "rail": None},
                }
            },
        },
        {
            "id": "sparse_rev:1:1:100",
            "slot": 100,
            "admit": False,
            "char": "丁",
            "channel": None,
            "evidence": {
                "decision_trace": {
                    "hits": [],
                    "scorer": {"p_err": 0.0005, "thr": 0.005, "logit": 7.6, "top_pos": [], "top_neg": [], "rail": None},
                }
            },
        },
    ])
    (b2 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars2}]}}),
        "utf-8",
    )
    st2 = ds.decide_stats(b2)
    rate2 = st2[("decide_evidence", "scorer_shadow_agree_rate")]
    assert rate2.value == 0.98
    assert rate2.n == 100
    assert rate2.detail == {"agree": 98, "disagree": 2, "traced_scored": 3, "traced_agree": 1}
    assert st2[("decide_evidence", "scorer_high_risk_admit_cells")].value == 1

    # 3. Volume with zero decision_trace.scorer still emits None + MISSING
    b3 = tmp_path / "sparse_no_scorer"
    (b3 / "char_decide").mkdir(parents=True)
    chars3 = [
        {"id": f"sparse_no_scorer:1:1:{i}", "slot": i, "admit": True, "char": "甲", "channel": "match_ref", "evidence": {}}
        for i in range(1, 100)
    ]
    chars3.append({
        "id": "sparse_no_scorer:1:1:100",
        "slot": 100,
        "admit": False,
        "char": "丁",
        "channel": None,
        "evidence": {"decision_trace": {"hits": []}},
    })
    (b3 / "char_decide" / "p0001.json").write_text(
        json.dumps({"char_decide": {"page": 1, "columns": [{"col": 1, "chars": chars3}]}}),
        "utf-8",
    )
    st3 = ds.decide_stats(b3)
    assert st3[("decide_evidence", "scorer_shadow_agree_rate")].value is None
    assert st3[("decide_evidence", "scorer_shadow_agree_rate")].n == 0
    assert st3[("decide_evidence", "scorer_high_risk_admit_cells")].value is None
    assert st3[("decide_evidence", "scorer_high_risk_admit_cells")].n == 100
    rows3 = {x["tag"]: x for x in ds.to_tvq("sparse_no_scorer", "1", st3, "2026-12-27T00:00:00Z")}
    assert rows3["BOOK.sparse_no_scorer.1.DEC.SCORER_SHADOW_AGREE_RATE"]["quality"] == "MISSING"
    assert rows3["BOOK.sparse_no_scorer.1.DEC.SCORER_HIGH_RISK_ADMIT_CELLS"]["quality"] == "MISSING"



