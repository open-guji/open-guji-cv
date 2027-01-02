# -*- coding: utf-8 -*-
"""admit_policy 声明式策略引擎单元测试。"""
from __future__ import annotations

import pytest

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
from open_guji_cv.steps import admit_policy as AP
from open_guji_cv.steps import admit_rules as AR
from open_guji_cv.steps import admit_score as AS
from open_guji_cv.steps import cell_signals as CS


def test_policy_rules_100_percent_coverage():
    """契约锁死：admit_rules 新增任何 RISKS/LOCKED/CHANNEL_HOLDS/PLANNED 而 POLICY_RULES 漏登就红。"""
    covered = AP.covered_legacy_gates()
    assert not (set(AR.RISKS) - covered), f"RISKS 漏登: {sorted(set(AR.RISKS) - covered)}"
    assert not (set(AR.CHANNEL_HOLDS) - covered), f"CHANNEL_HOLDS 漏登: {sorted(set(AR.CHANNEL_HOLDS) - covered)}"
    assert not (set(AR.PLANNED) - covered), f"PLANNED 漏登: {sorted(set(AR.PLANNED) - covered)}"

    locked_ids = {r.legacy_gate for r in AP.POLICY_RULES if r.action == AP.PolicyAction.LOCKED_HOLD}
    assert AR.LOCKED <= locked_ids, f"LOCKED 未全为 LOCKED_HOLD: {sorted(AR.LOCKED - locked_ids)}"
    for rule in AP.POLICY_RULES:
        if rule.action == AP.PolicyAction.LOCKED_HOLD:
            assert rule.overridable is False
            assert rule.exempt_sources == frozenset()


def test_locked_hold_cannot_be_constructed_overridable():
    with pytest.raises(ValueError):
        AP.PolicyRule(
            id="bad",
            action=AP.PolicyAction.LOCKED_HOLD,
            layer=AP.RuleLayer.ENTRY_LOCK,
            priority=1,
            overridable=True,
        )
    with pytest.raises(ValueError):
        AP.PolicyRule(
            id="bad2",
            action=AP.PolicyAction.LOCKED_HOLD,
            layer=AP.RuleLayer.ENTRY_LOCK,
            priority=1,
            exempt_sources=frozenset({"user"}),
            overridable=False,
        )


def test_locked_hold_cannot_be_overridden_in_engine_or_compat():
    """LOCKED_HOLD 在 engine 与 compat 模式下均不可被 user pin / dual independent / legacy_overrides 突破。"""
    for locked_gate in sorted(AR.LOCKED):
        rec = AdmitRec(
            id="b:1:1:1",
            slot=1,
            admit=False,
            char="日",
            channel=None,
            provenance="human",
            doubts=[locked_gate] if locked_gate not in ("vis_ruling", "table_hold") else [],
            evidence={
                "pin_level": "human",
                "trail_base": [True, "日", "human"],
                "trail": [[locked_gate, "-", "日", None]],
                "ledger": {"v": 2, "lib": ["日", 0.99, "human"], "ref": ["日", "equal"], "c": ["lib", "ref"]},
            },
        )
        sig = CS.extract_cell_signals(rec)
        c_res = AP.decide_admit(sig, legacy_overrides={locked_gate: "pass"}, mode="compat")
        e_res = AP.decide_admit(sig, legacy_overrides={locked_gate: "pass"}, mode="engine")
        assert c_res.admit is False, f"compat bypassed LOCKED {locked_gate}"
        assert e_res.admit is False, f"engine bypassed LOCKED {locked_gate}"
        assert e_res.reason_code == f"hold:{locked_gate}"


def test_pick_char_decoupled_from_decide_admit():
    """pick_char 只回答输出哪个字，decide_admit 只回答放不放，二者完全解耦。"""
    rec = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=False,
        char=None,
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "甲", "match_ref"],
            "trail": [["pair_form", "c", "乙", "match_ref"], ["tall_box", "-", "乙", None]],
        },
    )
    sig = CS.extract_cell_signals(rec)
    pick = AP.pick_char(sig, mode="engine")
    assert pick.char == "乙"
    dec = AP.decide_admit(sig, mode="engine", pick=pick)
    assert dec.admit is False
    assert dec.char == "乙"
    assert dec.channel is None
    assert dec.reason_code == "hold:tall_box"


def test_compat_and_shadow_zero_diff_vs_final_gate():
    """compat 与 shadow 对 admit_score.final_gate 100% 零差异，且按需写入紧凑 decision_trace。"""
    r_normal = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="日", channel="match_ref", provenance="align")
    r_trail = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=True,
        char="為",
        channel="match_ref",
        provenance="align",
        evidence={
            "trail_base": [False, None, None],
            "trail": [["review_lanes", "+", "為", "match_ref"], ["pair_form", "c", "為", "match_ref"]],
        },
    )
    r_dem = AdmitRec(
        id="b:1:1:3",
        slot=3,
        admit=False,
        char="乙",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "乙", "match_ref"],
            "trail": [["iron_near_pair", "-", "乙", None]],
        },
    )
    r_unk = AdmitRec(
        id="b:1:1:4",
        slot=4,
        admit=False,
        char="丙",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "丙", "match_ref"],
            "trail": [["brand_new_unknown_gate", "-", "丙", None]],
        },
    )
    r_probe = AdmitRec(
        id="b:1:1:5",
        slot=5,
        admit=True,
        char="丁",
        channel="human",
        provenance="human",
        evidence={"pin_level": "ai", "probe_ai_pin": ["pair_check"]},
    )

    def _run(mode: str):
        recs = [r.model_copy(deep=True) for r in (r_normal, r_trail, r_dem, r_unk, r_probe)]
        page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
        rules = AR.rules_for()
        n = AS.final_gate(recs, rules, identity=AS.all_hold(rules))
        assert n["untracked"] == 0
        expected = [(r.admit, r.char, r.channel) for r in recs]
        cnt = AP.apply_policy_page(page, mode=mode, untracked=int(n.get("untracked", 0)))
        actual = [(r.admit, r.char, r.channel) for r in recs]
        return expected, actual, recs, cnt

    for mode in ("compat", "shadow"):
        exp, act, recs, cnt = _run(mode)
        assert act == exp
        # 正常无 trail/risk/probe/分歧 的 match_ref 格不写 decision_trace（避免产物膨胀）
        assert "decision_trace" not in recs[0].evidence
        # 有 trail / 未放行 / probe 的格写入紧凑 decision_trace
        for idx in (1, 2, 3, 4):
            dt = recs[idx].evidence["decision_trace"]
            expected_keys = {"mode", "compat", "shadow", "agree", "ind", "ind_n", "hits", "pick"}
            if not dt["shadow"] or not dt["compat"]:
                expected_keys.add("reason")
            assert set(dt) == expected_keys
            assert dt["mode"] == mode
            assert dt["compat"] is recs[idx].admit
            assert dt["ind_n"] == len(dt["ind"])
        assert cnt["policy_traced"] == 4


def test_engine_four_layer_evaluation():
    """engine 4 层求值正反用例：HARD_VETO 只豁免 user；COMBO_RULE 需真 2 路独立证据；SOFT_RISK 可被双独立豁免。"""
    # 1. HARD_VETO geom: ai 钉不豁免，user 钉豁免
    ai_tall = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=True,
        char="日",
        channel="human",
        provenance="human",
        doubts=["tall_box"],
        evidence={"pin_level": "ai"},
    )
    user_tall = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=True,
        char="日",
        channel="human",
        provenance="human",
        doubts=["tall_box"],
        evidence={"pin_level": "human"},
    )
    assert AP.decide_admit(CS.extract_cell_signals(ai_tall), mode="engine", current_char="日").admit is False
    u_res = AP.decide_admit(CS.extract_cell_signals(user_tall), mode="engine", current_char="日")
    assert u_res.admit is True and "tall_box" in u_res.overridden_risks

    # 2. COMBO_RULE ref_only_form: auto_exemplar 折叠成 1 组仍拦截；human 独立刻例凑 2 组放行
    r_auto = AdmitRec(
        id="b:1:1:3",
        slot=3,
        admit=True,
        char="為",
        channel="match_ref",
        provenance="align",
        evidence={
            "ref_only_form": {"why": "auto_exemplar"},
            "ledger": {"v": 2, "lib": ["為", 0.95, "auto"], "ref": ["為", "equal"]},
        },
    )
    r_ind = AdmitRec(
        id="b:1:1:4",
        slot=4,
        admit=True,
        char="為",
        channel="match_ref",
        provenance="align",
        evidence={
            "ref_only_form": {"why": "lib_tie"},
            "ledger": {"v": 2, "lib": ["為", 0.95, "human"], "ref": ["為", "equal"]},
        },
    )
    assert AP.decide_admit(CS.extract_cell_signals(r_auto), mode="engine", current_char="為").admit is False
    res_ind = AP.decide_admit(CS.extract_cell_signals(r_ind), mode="engine", current_char="為")
    assert res_ind.admit is True and "ref_only_form" in res_ind.overridden_risks

    # 3. SOFT_RISK: 无双独立支持拦截，有双独立支持豁免
    r_soft_1 = AdmitRec(
        id="b:1:1:5",
        slot=5,
        admit=True,
        char="甲",
        channel="match_ref",
        provenance="align",
        doubts=["iron_near_pair"],
        evidence={"ledger": {"v": 2, "ref": ["甲", "equal"]}},
    )
    r_soft_2 = AdmitRec(
        id="b:1:1:6",
        slot=6,
        admit=True,
        char="甲",
        channel="match_ref",
        provenance="align",
        doubts=["iron_near_pair"],
        evidence={"ledger": {"v": 2, "lib": ["甲", 0.95, "human"], "ref": ["甲", "equal"]}},
    )
    assert AP.decide_admit(CS.extract_cell_signals(r_soft_1), mode="engine", current_char="甲").admit is False
    res_s2 = AP.decide_admit(CS.extract_cell_signals(r_soft_2), mode="engine", current_char="甲")
    assert res_s2.admit is True and "iron_near_pair" in res_s2.overridden_risks


def test_ai_pin_probes_do_not_change_admit():
    """PLANNED ai_pin_pair_check / ai_pin_second_evidence 为 PROBE_ONLY，不改放行。"""
    rec = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=True,
        char="子",
        channel="human",
        provenance="human",
        evidence={"pin_level": "ai", "probe_ai_pin": ["pair_check", "second_evidence_missing"]},
    )
    sig = CS.extract_cell_signals(rec)
    res = AP.decide_admit(sig, mode="engine", current_admit=True, current_char="子", current_channel="human")
    assert res.admit is True
    assert "ai_pin_pair_check" in res.triggered_rules
    assert "ai_pin_second_evidence" in res.triggered_rules


def test_policy_mode_env_and_off(monkeypatch):
    monkeypatch.delenv("GUJI_ADMIT_POLICY_MODE", raising=False)
    assert AP.policy_mode() == "engine"
    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "off")
    assert AP.policy_mode() == "off"
    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "shadow")
    assert AP.policy_mode() == "shadow"
    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "compat")
    assert AP.policy_mode() == "compat"
    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "engine_tight")
    assert AP.policy_mode() == "engine_tight"
    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "engine")
    assert AP.policy_mode() == "engine"
    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "bogus")
    assert AP.policy_mode() == "engine"

    rec = AdmitRec(id="b:1:1:1", slot=1, admit=False, char=None, channel=None)
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])
    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "off")
    assert AP.apply_policy_page(page) == {}
    assert "decision_trace" not in rec.evidence


@pytest.mark.parametrize("gate", ["symbol_ref_blank", "symbol_shape"])
def test_symbol_review_restored_by_symbol_channel(gate):
    """○ 先被 symbol_review 降、再被空位／判形通道接回：engine 也放行（康熙 05 册 30 格，2027-01-01）。"""
    def _rec(trail):
        return AdmitRec(id="b:13:5:20b", slot=20, admit=False, char="○", channel=None, provenance="match",
                        evidence={"trail_base": [True, "○", "context"], "trail": trail})

    down, up = ["symbol_review", "-", "○", None], [gate, "+", "○", gate]
    res = AP.decide_admit(CS.extract_cell_signals(_rec([down, up])), mode="engine", current_admit=True,
                          current_char="○", current_channel=gate)
    assert res.admit is True and "symbol_review" in res.overridden_risks
    # 没接回的照旧拦；接回之后又被别的闸降的也照旧拦
    held = AP.decide_admit(CS.extract_cell_signals(_rec([down])), mode="engine", current_admit=False, current_char="○")
    assert held.admit is False and held.reason_code == "hold:symbol_review"
    again = AP.decide_admit(CS.extract_cell_signals(_rec([down, up, ["tall_box", "-", "○", None]])), mode="engine",
                            current_admit=False, current_char="○")
    assert again.admit is False


def test_real_data_polish_rules():
    """W5-REAL-STATS 实测暴露的 5 项精确修复回归测试。"""
    # 1. group_flow "-" 步 emit risk:group_flow，由 group_flow_demote(SOFT_RISK) 拦截，不被 ind=1 放过
    gf_dem = AdmitRec(
        id="b:26:6:4",
        slot=4,
        admit=False,
        char="入",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "入", "match_ref"],
            "trail": [["group_flow", "-", "入", None]],
            "ledger": {"v": 2, "ref": ["入", "equal"]},
        },
    )
    gf_sig = CS.extract_cell_signals(gf_dem)
    assert "risk:group_flow" in gf_sig.risks
    gf_res = AP.decide_admit(gf_sig, mode="engine", current_admit=False, current_char="入")
    assert gf_res.admit is False
    assert gf_res.reason_code == "hold:group_flow_demote"

    # 2. symbol_ref_blank / symbol_shape "+" 步 emit sup:* 并保持放行；"-" 步仍为 HARD_VETO
    for sym_gate in ("symbol_ref_blank", "symbol_shape"):
        sym_pos = AdmitRec(
            id="b:9:3:1a",
            slot=1,
            admit=True,
            char="○",
            channel=sym_gate,
            provenance="align",
            evidence={"trail_base": [False, None, None], "trail": [[sym_gate, "+", "○", sym_gate]]},
        )
        sym_sig = CS.extract_cell_signals(sym_pos)
        assert f"sup:{sym_gate}" in sym_sig.supports
        sym_res = AP.decide_admit(sym_sig, mode="engine", current_admit=True, current_char="○", current_channel=sym_gate)
        assert sym_res.admit is True, sym_gate

        sym_neg = AdmitRec(
            id="b:9:3:2a",
            slot=2,
            admit=False,
            char="○",
            channel=None,
            provenance="align",
            evidence={"trail_base": [True, "○", "match_ref"], "trail": [[sym_gate, "-", "○", None]]},
        )
        neg_res = AP.decide_admit(CS.extract_cell_signals(sym_neg), mode="engine", current_admit=False, current_char="○")
        assert neg_res.admit is False and neg_res.reason_code == f"hold:{sym_gate}"

    # 3. 旧无 trail 且 current_admit=False 的格，即使 ind=1 且无 risks 也不自动翻正
    legacy_pending = AdmitRec(
        id="b:10:1:1",
        slot=1,
        admit=False,
        char="甲",
        channel=None,
        provenance="align",
        evidence={"ledger": {"v": 2, "ref": ["甲", "equal"]}},
    )
    lp_sig = CS.extract_cell_signals(legacy_pending)
    assert not lp_sig.legacy_trail and not lp_sig.risks
    lp_res = AP.decide_admit(lp_sig, mode="engine", current_admit=False, current_char="甲")
    assert lp_res.admit is False and lp_res.reason_code == "hold:no_support"

    # 4. near_agree 为 HARD_VETO：PAIR_CLF + TEXT_REF (ind=2) 不可覆写，仅 user pin 可豁免
    na_machine = AdmitRec(
        id="b:11:4:5b",
        slot=5,
        admit=False,
        char="土",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [True, "土", "match_ref"],
            "trail": [["near_agree", "-", "土", None]],
            "ledger": {"v": 2, "ref": ["土", "equal"], "pair": [{"pair": "士土", "lean": "土", "char": "土", "tier": 3}]},
        },
    )
    na_res = AP.decide_admit(CS.extract_cell_signals(na_machine), mode="engine", current_admit=False, current_char="土")
    assert na_res.admit is False and na_res.reason_code == "hold:near_agree"

    na_user = na_machine.model_copy(
        deep=True,
        update={"provenance": "human", "evidence": {**na_machine.evidence, "pin_level": "human"}},
    )
    na_user_res = AP.decide_admit(CS.extract_cell_signals(na_user), mode="engine", current_admit=False, current_char="土")
    assert na_user_res.admit is True and "near_agree" in na_user_res.overridden_risks

    # 5. geom.flat_bar 仅在目标字属「一二三丁」时才产 risk:flat_bar
    from types import SimpleNamespace

    cs_flat = SimpleNamespace(state="char", evidence={"geom_flags": ["flat_bar"]}, flags=(), occluded=False, seal_blank=False)
    normal_rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="日", channel="match_ref", provenance="align")
    bar_rec = AdmitRec(id="b:1:1:2", slot=2, admit=True, char="一", channel="match_ref", provenance="align")
    assert "risk:flat_bar" not in CS.extract_cell_signals(normal_rec, cstate_rec=cs_flat).risks
    assert "risk:flat_bar" in CS.extract_cell_signals(bar_rec, cstate_rec=cs_flat).risks


def test_decision_trace_skips_low_signal_probe():
    """仅含低信号 probe:lib_origin_no_origin 且无分歧/risk/trail 的放行格不写 decision_trace；高信号 probe 仍写。"""
    rec_low = AdmitRec(
        id="mj6:1:1:1",
        slot=1,
        admit=True,
        char="脉",
        channel="match_ref",
        provenance="align",
        evidence={"ledger": {"v": 2, "lib": ["脉", 0.95], "ref": ["脉", "equal"]}},
    )
    rec_high = AdmitRec(
        id="mj6:1:1:2",
        slot=2,
        admit=True,
        char="经",
        channel="human",
        provenance="human",
        evidence={"pin_level": "ai", "probe_ai_pin": ["pair_check"]},
    )
    sig_low = CS.extract_cell_signals(rec_low)
    sig_high = CS.extract_cell_signals(rec_high)
    assert sig_low.probes == frozenset({"probe:lib_origin_no_origin"})
    assert AP._should_write_trace(sig_low, True, True) is False
    assert AP._should_write_trace(sig_low, True, False) is True
    assert "probe:ai_pin_pair_check" in sig_high.probes
    assert AP._should_write_trace(sig_high, True, True) is True

    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec_low, rec_high])])
    cnt = AP.apply_policy_page(page, mode="compat")
    assert "decision_trace" not in rec_low.evidence
    assert "decision_trace" in rec_high.evidence
    assert cnt["policy_traced"] == 1


def test_w9_skzm_p0_lib_human_same_never_promotes_pending_with_coord_conflict():
    """W9 SKZM 金标 P0 (18:62:8:12): pending + GLYPH_LIB_IND/lib_human_same 不得在无双独立时放行。"""
    base_kwargs = dict(
        id="96mid1ogzk:18:62:8:12",
        slot=12,
        admit=False,
        char="木",
        channel=None,
        provenance="align",
    )
    gm_rec = {
        "candidates": [["木", 0.901], ["本", 0.898]],
        "verdict": "same",
    }
    align_rec = {"coord_char": "本"}

    # 1. 带 [iron_vs_coord, near_form] 风险：被 SOFT_RISK iron_vs_coord_risk 拦住
    rec_with_risks = AdmitRec(
        **base_kwargs,
        doubts=["iron_vs_coord", "near_form"],
        evidence={"ledger": {"v": 2, "lib": ["木", 0.901, "human"]}},
    )
    sig_r = CS.extract_cell_signals(rec_with_risks, gm_rec=gm_rec, align_rec=align_rec)
    assert "sup:lib_human_same" in sig_r.supports
    assert "risk:iron_vs_coord" in sig_r.risks
    assert "risk:near_form" in sig_r.risks
    assert sig_r.groups_for("木") == frozenset({"GLYPH_LIB_IND"})
    res_r = AP.decide_admit(sig_r, mode="engine", current_admit=False, current_char="木")
    assert res_r.admit is False
    assert res_r.reason_code == "hold:iron_vs_coord_risk"

    # 仅带 near_form 风险：被 SOFT_RISK near_form_risk 拦住
    rec_nf = AdmitRec(
        **base_kwargs,
        doubts=["near_form"],
        evidence={"ledger": {"v": 2, "lib": ["木", 0.901, "human"]}},
    )
    sig_nf = CS.extract_cell_signals(rec_nf, gm_rec=gm_rec, align_rec=align_rec)
    res_nf = AP.decide_admit(sig_nf, mode="engine", current_admit=False, current_char="木")
    assert res_nf.admit is False
    assert res_nf.reason_code == "hold:near_form_risk"

    # 2. 不带 risks：单源 lib_human_same 也不得在 base_admit=False 时 0→1 翻正
    rec_no_risks = AdmitRec(
        **base_kwargs,
        doubts=[],
        evidence={"ledger": {"v": 2, "lib": ["木", 0.901, "human"]}},
    )
    sig_n = CS.extract_cell_signals(rec_no_risks, gm_rec=gm_rec, align_rec=align_rec)
    assert "sup:lib_human_same" in sig_n.supports
    assert not sig_n.risks
    assert sig_n.groups_for("木") == frozenset({"GLYPH_LIB_IND"})
    res_n = AP.decide_admit(sig_n, mode="engine", current_admit=False, current_char="木")
    assert res_n.admit is False
    assert res_n.reason_code == "hold:no_support"

    # 3. 达成双独立（ind_n >= 2，如 ref 与 lib 同指「木」）：可正常豁免软风险放行
    rec_dual = AdmitRec(
        **base_kwargs,
        doubts=["iron_vs_coord", "near_form"],
        evidence={"ledger": {"v": 2, "lib": ["木", 0.901, "human"], "ref": ["木", "equal"]}},
    )
    sig_d = CS.extract_cell_signals(rec_dual, gm_rec=gm_rec, align_rec=align_rec)
    assert sig_d.independent_count("木") >= 2
    res_d = AP.decide_admit(sig_d, mode="engine", current_admit=False, current_char="木")
    assert res_d.admit is True
    assert "iron_vs_coord_risk" in res_d.overridden_risks
    assert "near_form_risk" in res_d.overridden_risks


def test_bug_d_pair_clf_admit_no_unilateral_promotion():
    """Bug #D (P0): 被动 sup:pair_clf_agree 在 ind=1 且未进 plus_gates 时绝不单方面 0→1 翻正。"""
    # 1. ref 反对 (傅 vs 傳)、coord 反对 (几 vs 凡)、或无 ref (宋) -> ind=1 必拦截，且 pair_clf_admit 仍在 triggered_rules
    cases = [
        ("qtw071:1:1:1", "傳", {"pair": "傅傳", "lean": "傳", "char": "傳", "tier": 3, "p": 0.99}, {"align_char": "傅"}, None),
        ("hhs22:1:1:2", "凡", {"pair": "几凡", "lean": "凡", "char": "凡", "tier": 3, "p": 0.99}, None, "几"),
        ("hs40:1:1:3", "宋", {"pair": "宋宗", "lean": "宋", "char": "宋", "tier": 3, "p": 0.99}, None, None),
    ]
    for cid, ch, pair_row, align_rec, coord in cases:
        rec = AdmitRec(id=cid, slot=1, admit=False, char=ch, channel=None, provenance="align")
        opp = "宗" if ch == "宋" else "乙"
        gm = {"candidates": [[ch, 0.91], [opp, 0.90]], "verdict": "unsure", "stage": {"pair": [pair_row]}}
        sig = CS.extract_cell_signals(rec, gm_rec=gm, align_rec=align_rec, coord_char=coord)
        assert "sup:pair_clf_agree" in sig.supports
        assert sig.groups_for(ch) == frozenset({"PAIR_CLF"})
        res = AP.decide_admit(sig, mode="engine", current_admit=False, current_char=ch)
        assert res.admit is False, f"{cid} {ch} should not promote at ind=1"
        assert res.reason_code == "hold:no_support"
        assert "pair_clf_admit" in res.triggered_rules

    # Unrelated pair (宋宗 when only rival is 乙) must not grant PAIR_CLF or sup:pair_clf_agree
    rec_irrel = AdmitRec(id="hs40:1:1:3b", slot=3, admit=False, char="宋", channel=None, provenance="align")
    gm_irrel = {"candidates": [["宋", 0.91], ["乙", 0.90]], "verdict": "unsure", "stage": {"pair": [{"pair": "宋宗", "lean": "宋", "char": "宋", "tier": 3, "p": 0.99}]}}
    sig_irrel = CS.extract_cell_signals(rec_irrel, gm_rec=gm_irrel)
    assert "sup:pair_clf_agree" not in sig_irrel.supports
    assert "PAIR_CLF" not in sig_irrel.groups_for("宋")

    # 2. PAIR_CLF + TEXT_REF (ind=2) 或 PAIR_CLF + GLYPH_LIB_IND (ind=2) -> 正常双独立放行
    rec_ref_pair = AdmitRec(id="qtw071:1:1:4", slot=4, admit=False, char="傳", channel=None, provenance="align")
    gm_pair = {"stage": {"pair": [{"pair": "傅傳", "lean": "傳", "char": "傳", "tier": 3, "p": 0.99}]}}
    sig_dual_ref = CS.extract_cell_signals(rec_ref_pair, gm_rec=gm_pair, align_rec={"align_char": "傳"})
    assert sig_dual_ref.groups_for("傳") == frozenset({"PAIR_CLF", "TEXT_REF"})
    res_dual_ref = AP.decide_admit(sig_dual_ref, mode="engine", current_admit=False, current_char="傳")
    assert res_dual_ref.admit is True
    assert res_dual_ref.reason_code == "admit:dual_independent"

    gm_dual_lib = {
        "candidates": [["傳", 0.95], ["傅", 0.90]],
        "verdict": "same",
        "cand_id": "h1",
        "stage": {"pair": [{"pair": "傅傳", "lean": "傳", "char": "傳", "tier": 3, "p": 0.99}]},
    }
    sig_dual_lib = CS.extract_cell_signals(rec_ref_pair, gm_rec=gm_dual_lib, origins={"h1": "human"})
    assert sig_dual_lib.groups_for("傳") == frozenset({"PAIR_CLF", "GLYPH_LIB_IND"})
    res_dual_lib = AP.decide_admit(sig_dual_lib, mode="engine", current_admit=False, current_char="傳")
    assert res_dual_lib.admit is True
    assert res_dual_lib.reason_code == "admit:dual_independent"

    # 3. 显式 trail "+" pair_clf_admit -> 允许放行
    rec_plus = AdmitRec(
        id="qtw071:1:1:5",
        slot=5,
        admit=False,
        char="傳",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [False, None, None],
            "trail": [["pair_clf_admit", "+", "傳", "pair_clf"]],
        },
    )
    res_plus = AP.decide_admit(CS.extract_cell_signals(rec_plus, gm_rec=gm_pair), mode="engine", current_admit=False, current_char="傳")
    assert res_plus.admit is True
    assert res_plus.reason_code == "admit:support"

    # 4. 非 "+" trail（如 pair_form "c"）在 base_admit=False 且 ind=1 时亦不得 0→1 翻正
    rec_c_only = AdmitRec(
        id="qtw071:1:1:6",
        slot=6,
        admit=False,
        char="傳",
        channel=None,
        provenance="align",
        evidence={
            "trail_base": [False, None, None],
            "trail": [["pair_form", "c", "傳", "match_ref"]],
        },
    )
    res_c = AP.decide_admit(CS.extract_cell_signals(rec_c_only, gm_rec=gm_pair), mode="engine", current_admit=False, current_char="傳")
    assert res_c.admit is False
    assert res_c.reason_code == "hold:no_support"


def test_bug_a_seal_blank_admitted_in_engine():
    """Bug #A: 已定空章格 (channel=='seal', char=None, admit=True) 在 engine 中保持放行 admit:seal_blank。"""
    from open_guji_cv.products.kinds.cell_state import CellStateRec

    cs_seal = CellStateRec(id="b:1:1:1", col=1, slot=1, state="seal", evidence={"seal_blank": {"seal_score": 0.8}})
    gm_noisy = {"candidates": [["一", 0.72]], "verdict": "unsure"}

    # 1. base_admit=True resolved seal blank
    rec_ok = AdmitRec(id="b:1:1:1", slot=1, admit=True, char=None, channel="seal", provenance="seal")
    sig_ok = CS.extract_cell_signals(rec_ok, cstate_rec=cs_seal, gm_rec=gm_noisy)
    assert "risk:seal_blank_flip" not in sig_ok.risks
    res_ok = AP.decide_admit(sig_ok, mode="engine", current_admit=True, current_char=None, current_channel="seal")
    assert res_ok.admit is True
    assert res_ok.char is None
    assert res_ok.channel == "seal"
    assert res_ok.reason_code == "admit:seal_blank"

    # Even without explicit current_channel, pick_char preserves blank-under-seal
    res_no_kw = AP.decide_admit(sig_ok, mode="engine", current_admit=True)
    assert res_no_kw.admit is True
    assert res_no_kw.char is None
    assert res_no_kw.channel == "seal"
    assert res_no_kw.reason_code == "admit:seal_blank"

    # 2. Resolved via review_lanes "+" trail
    rec_lane = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=True,
        char=None,
        channel="seal",
        provenance="seal",
        evidence={"trail_base": [False, None, None], "trail": [["review_lanes", "+", None, "seal"]]},
    )
    res_lane = AP.decide_admit(
        CS.extract_cell_signals(rec_lane, cstate_rec=cs_seal),
        mode="engine",
        current_admit=True,
        current_char=None,
        current_channel="seal",
    )
    assert res_lane.admit is True
    assert res_lane.char is None
    assert res_lane.channel == "seal"
    assert res_lane.reason_code == "admit:seal_blank"

    # 3. Explicit seal_blank_flip doubt or trail "-" still holds as HARD_VETO
    rec_flip = AdmitRec(
        id="b:1:1:3",
        slot=3,
        admit=False,
        char=None,
        channel="seal",
        doubts=["seal_blank_flip"],
    )
    res_flip = AP.decide_admit(CS.extract_cell_signals(rec_flip, cstate_rec=cs_seal), mode="engine", current_admit=False)
    assert res_flip.admit is False
    assert res_flip.reason_code == "hold:seal_blank_flip"

    # 4. Unresolved pending seal cell (base_admit=False, no trail "+") stays held
    rec_pend = AdmitRec(id="b:1:1:4", slot=4, admit=False, char=None, channel="seal")
    res_pend = AP.decide_admit(
        CS.extract_cell_signals(rec_pend, cstate_rec=cs_seal),
        mode="engine",
        current_admit=False,
        current_char=None,
        current_channel="seal",
    )
    assert res_pend.admit is False
    assert res_pend.reason_code == "hold:no_support"


def test_text_only_ind2_does_not_override_near_form_when_lib_opposes():
    """W14 实测：待审 hard_pair 格仅靠纯文本 AI_JUDGMENT+TEXT_REF 且视觉 lib_top 反对时，不得覆写 near_form_risk 翻正。"""
    rec = AdmitRec(id="40:55:2:10a", slot=10, sub="a", admit=False, char="曰", channel=None, doubts=["near_form"])
    gm_opp = {"candidates": [["日", 0.96], ["曰", 0.94]], "verdict": "unsure"}
    gm_ok = {"candidates": [["曰", 0.96], ["日", 0.94]], "verdict": "unsure"}
    align = {"align_char": "曰", "align_op": "equal"}
    ctx = {"char": "曰", "source": "context", "margin": 0.85}

    sig_opp = CS.extract_cell_signals(rec, gm_rec=gm_opp, align_rec=align, ctx_rec=ctx)
    assert sig_opp.groups_for("曰") == frozenset({"AI_JUDGMENT", "TEXT_REF"})
    res_opp = AP.decide_admit(sig_opp, mode="engine", current_admit=False, current_char="曰")
    assert res_opp.admit is False
    assert res_opp.reason_code == "hold:near_form_risk"

    # When visual lib_top agrees with pick.char, AI_JUDGMENT+TEXT_REF may still proceed
    sig_ok = CS.extract_cell_signals(rec, gm_rec=gm_ok, align_rec=align, ctx_rec=ctx)
    res_ok = AP.decide_admit(sig_ok, mode="engine", current_admit=False, current_char="曰")
    assert res_ok.admit is True


def test_w15_probes_are_probe_only_zero_admit_impact():
    """W15：ai_lib_in_lib_channel 与 split_ref_lib_oppose 为 PROBE_ONLY，在所有模式下均不改变放行结果。"""
    by_id = AP.rules_by_id()
    assert by_id["ai_lib_in_lib_channel"].action == AP.PolicyAction.PROBE_ONLY
    assert by_id["ai_lib_in_lib_channel"].priority == 513
    assert by_id["split_ref_lib_oppose"].action == AP.PolicyAction.PROBE_ONLY
    assert by_id["split_ref_lib_oppose"].priority == 514

    r_ai_lib = AdmitRec(id="hs40:1:1:1", slot=1, admit=True, char="日", channel="ref_lib", provenance="match")
    r_split = AdmitRec(id="04:97:1:7", slot=7, admit=True, char="已", channel="split_ref", provenance="align")
    gm = {
        "columns": [
            {
                "col": 1,
                "chars": [
                    {"id": "hs40:1:1:1", "candidates": [["日", 0.95]], "cand_id": "ai1"},
                    {"id": "04:97:1:7", "candidates": [["己", 0.94], ["已", 0.91]]},
                ],
            }
        ]
    }
    origins = {"ai1": "ai"}

    for mode in ("compat", "shadow", "engine"):
        recs = [r_ai_lib.model_copy(deep=True), r_split.model_copy(deep=True)]
        page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
        AP.apply_policy_page(page, mode=mode, gm=gm, origins=origins)
        assert [(r.admit, r.char, r.channel) for r in recs] == [
            (True, "日", "ref_lib"),
            (True, "已", "split_ref"),
        ]
        assert "ai_lib_in_lib_channel" in recs[0].evidence["decision_trace"]["hits"]
        assert "split_ref_lib_oppose" in recs[1].evidence["decision_trace"]["hits"]


def test_w15_shadow_scorecard_env_and_readonly_hook(tmp_path, monkeypatch):
    """W15：GUJI_ADMIT_SCORER_PATH 缺省零开销；启用时只读打分、传递 Layer1/2 rail_block、高危放行强制写 trace。"""
    from open_guji_cv.steps.admit_scorer import CalibratedScorecard

    monkeypatch.delenv("GUJI_ADMIT_SCORER_PATH", raising=False)
    assert AP.load_default_shadow_scorecard() is None
    monkeypatch.setenv("GUJI_ADMIT_SCORER_PATH", "   ")
    assert AP.load_default_shadow_scorecard() is None

    # Build a scorecard where ind_count >= 2 => p_err=0.0005 <= 0.002 (admit),
    # while ind_count == 0 => p_err=0.20 > 0.002 (high risk / hold).
    card = CalibratedScorecard(
        bias=-2.0,
        weights=(("ind_count", 3.0),),
        calib_x=(-2.0, 1.0, 4.0),
        calib_y=(0.80, 0.95, 0.9995),
        threshold_p_error=0.002,
    )
    card_path = tmp_path / "shadow_card.json"
    card.save_json(card_path)

    monkeypatch.setenv("GUJI_ADMIT_SCORER_PATH", str(card_path))
    loaded1 = AP.load_default_shadow_scorecard()
    loaded2 = AP.load_default_shadow_scorecard()
    assert loaded1 == card
    assert loaded1 is loaded2  # cached by path

    # 1. Clean high-support admit (ind=2): scorer agrees (admit=True) -> no trace bloat
    r_clean = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=True,
        char="天",
        channel="match_ref",
        provenance="align",
        evidence={"ledger": {"v": 2, "lib": ["天", 0.96, "human"], "ref": ["天", "equal"]}},
    )
    # 2. Clean-looking compat admit with ind=0: scorer flags high-risk admit -> forces trace with "scorer", never mutates admit!
    r_high_risk = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=True,
        char="夫",
        channel="match_ref",
        provenance="align",
        evidence={},
    )
    # 3. HARD_VETO tall_box hold (even with ind=2): rail_block="hold:tall_box" forces scorer admit=False
    r_rail = AdmitRec(
        id="b:1:1:3",
        slot=3,
        admit=False,
        char="日",
        channel=None,
        provenance="align",
        doubts=["tall_box"],
        evidence={
            "trail_base": [True, "日", "match_ref"],
            "trail": [["tall_box", "-", "日", None]],
            "ledger": {"v": 2, "lib": ["日", 0.98, "human"], "ref": ["日", "equal"]},
        },
    )
    # 4. SOFT_RISK hold (ind=0): NOT a rail_block (rail is None)
    r_soft = AdmitRec(
        id="b:1:1:4",
        slot=4,
        admit=False,
        char="木",
        channel=None,
        provenance="align",
        doubts=["near_form"],
        evidence={"trail_base": [True, "木", "match_ref"], "trail": [["near_form", "-", "木", None]]},
    )

    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_clean, r_high_risk, r_rail, r_soft])])
    before = [(r.admit, r.char, r.channel) for r in page.columns[0].chars]
    cnt = AP.apply_policy_page(page, mode="compat")
    after = [(r.admit, r.char, r.channel) for r in page.columns[0].chars]
    assert after == before  # strictly read-only in compat!

    assert cnt["scorer_agree"] == 3      # r_clean (T==T), r_rail (F==F), r_soft (F==F)
    assert cnt["scorer_disagree"] == 1   # r_high_risk (T vs F)
    assert cnt["scorer_high_risk_admit"] == 1

    # r_clean stays untraced (no bloat when scorer agrees on clean cell)
    assert "decision_trace" not in r_clean.evidence
    # r_high_risk got forced trace with compact scorer dict
    dt_hr = r_high_risk.evidence["decision_trace"]
    assert "scorer" in dt_hr
    assert dt_hr["scorer"]["p_err"] > dt_hr["scorer"]["thr"]
    assert dt_hr["scorer"]["rail"] is None
    # r_rail got Layer-2 HARD_VETO rail_block propagated despite ind=2
    dt_rail = r_rail.evidence["decision_trace"]
    assert dt_rail["scorer"]["rail"] == "hold:tall_box"
    # r_soft is SOFT_RISK so rail is None
    assert r_soft.evidence["decision_trace"]["scorer"]["rail"] is None

    # When env unset and scorecard=None: zero scorer counters, zero "scorer" key
    monkeypatch.delenv("GUJI_ADMIT_SCORER_PATH", raising=False)
    r_hr_plain = r_high_risk.model_copy(deep=True, update={"evidence": {}})
    page_plain = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_hr_plain])])
    cnt_plain = AP.apply_policy_page(page_plain, mode="compat")
    assert "scorer_agree" not in cnt_plain
    assert "scorer_disagree" not in cnt_plain
    assert "scorer_high_risk_admit" not in cnt_plain
    assert "decision_trace" not in r_hr_plain.evidence


def test_bundled_shadow_scorecard_env_aliases_and_compat_invariance(monkeypatch):
    """GUJI_ADMIT_SCORER_PATH='bundled' (及 default/v2/v2_char) 加载随包 v2-char 卡并在 compat 下保持 0/0/0 不变。"""
    AP._load_scorecard_cached.cache_clear()
    bundled_path = AP.bundled_shadow_scorecard_path()
    assert bundled_path.is_file()
    assert bundled_path.name == "admit_scorer_v2_char.json"

    loaded_cards = []
    for alias in ("bundled", "default", "v2", "v2_char", " BUNDLED "):
        monkeypatch.setenv("GUJI_ADMIT_SCORER_PATH", alias)
        c = AP.load_default_shadow_scorecard()
        assert c is not None
        assert c.threshold_p_error == 0.005
        loaded_cards.append(c)
    # All aliases resolve to the exact same cached CalibratedScorecard object
    assert all(c is loaded_cards[0] for c in loaded_cards[1:])

    # Shadow scoring via GUJI_ADMIT_SCORER_PATH='bundled' in compat mode is strictly 0/0/0 invariant
    monkeypatch.setenv("GUJI_ADMIT_SCORER_PATH", "bundled")
    r_clean = AdmitRec(
        id="96mid1ogzk:1:1:1",
        slot=1,
        admit=True,
        char="天",
        channel="match_ref",
        provenance="align",
        evidence={
            "ledger": {"v": 2, "lib": ["天", 0.96, "human", 0.08], "ref": ["天", "equal"]},
        },
    )
    r_risky = AdmitRec(
        id="96mid1ogzk:1:1:2",
        slot=2,
        admit=True,
        char="夫",
        channel="match_solo",
        provenance="match",
        doubts=["near_form"],
        evidence={"lib_origin": "missing"},
    )
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_clean, r_risky])])
    before = [(r.admit, r.char, r.channel) for r in page.columns[0].chars]

    cnt = AP.apply_policy_page(page, mode="compat")
    after = [(r.admit, r.char, r.channel) for r in page.columns[0].chars]
    assert after == before  # 0/0/0 compat invariance
    assert cnt["scorer_agree"] + cnt["scorer_disagree"] == 2
    assert cnt["scorer_high_risk_admit"] >= 1
    dt_risky = r_risky.evidence["decision_trace"]
    assert dt_risky["scorer"]["thr"] == 0.005
    assert dt_risky["scorer"]["p_err"] > 0.005


def test_shadow_scorer_reverse_disagreement_writes_trace(monkeypatch):
    """反向分歧（target_admit=False 且 sc_trace.admit=True）必须写入 decision_trace.scorer 并计入 scorer_disagree；干净一致格仍不写。"""
    from open_guji_cv.steps.admit_scorer import CalibratedScorecard

    # Scorecard: ind_count >= 2 => p_err=0.0005 <= 0.002 (admit=True), ind_count == 0 => p_err=0.20 (admit=False)
    card = CalibratedScorecard(
        bias=-2.0,
        weights=(("ind_count", 3.0),),
        calib_x=(-2.0, 1.0, 4.0),
        calib_y=(0.80, 0.95, 0.9995),
        threshold_p_error=0.002,
    )

    # Clean agreed cell (admit=True, ind=2 -> sc_admit=True): remains untraced
    r_clean_agree = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=True,
        char="天",
        channel="match_ref",
        provenance="align",
        evidence={"ledger": {"v": 2, "lib": ["天", 0.96, "human"], "ref": ["天", "equal"]}},
    )
    # Reverse disagreement cell (target_admit=False in compat, ind=2 -> sc_admit=True, no rail_block)
    r_reverse_disagree = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=False,
        char="地",
        channel=None,
        provenance="align",
        evidence={"ledger": {"v": 2, "lib": ["地", 0.96, "human"], "ref": ["地", "equal"]}},
    )

    # Even if _should_write_trace returns False for all cells, scorer_disagree alone guarantees trace write
    monkeypatch.setattr(AP, "_should_write_trace", lambda *_a, **_kw: False)
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_clean_agree, r_reverse_disagree])])
    cnt = AP.apply_policy_page(page, mode="compat", scorecard=card)

    assert cnt["scorer_agree"] == 1
    assert cnt["scorer_disagree"] == 1
    assert cnt["scorer_high_risk_admit"] == 0
    assert cnt["policy_traced"] == 1
    assert "decision_trace" not in r_clean_agree.evidence
    assert "decision_trace" in r_reverse_disagree.evidence
    sc = r_reverse_disagree.evidence["decision_trace"]["scorer"]
    assert sc["rail"] is None
    assert sc["p_err"] <= sc["thr"]


def test_policy_rules_align_with_doubt_to_risk_and_scorer_partitions():
    """契约锁死：_DOUBT_TO_RISK 全量标签以及 admit_scorer 硬护栏/组合集合与 POLICY_RULES 零漂移。"""
    from open_guji_cv.steps import admit_scorer as SC

    pol_tags = {r.signal_tag for r in AP.POLICY_RULES if r.signal_tag}
    doubt_tags = set(CS._DOUBT_TO_RISK.values())
    assert not (doubt_tags - pol_tags), f"_DOUBT_TO_RISK 漏登 POLICY_RULES: {sorted(doubt_tags - pol_tags)}"

    pol_hard = {
        r.signal_tag
        for r in AP.POLICY_RULES
        if r.action in (AP.PolicyAction.LOCKED_HOLD, AP.PolicyAction.HARD_VETO) and r.signal_tag
    }
    pol_combo = {
        r.signal_tag
        for r in AP.POLICY_RULES
        if r.action == AP.PolicyAction.COMBO_RULE and r.signal_tag
    }
    assert SC._HARD_OR_LOCKED_RISK_TAGS == pol_hard
    assert SC._COMBO_RISK_TAGS == pol_combo


def test_soft_variant_tie_not_hard_vetoed_while_guard_variant_tie_is():
    """P0 后 variant_tie 与 guard_variant_tie 均已归为 SOFT_RISK，不再触发硬护栏 rail_block。"""
    card = AP.load_shadow_scorecard("bundled")

    r_soft = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=False,
        char="㣲",
        doubts=["variant_tie"],
        evidence={"variant_tie": {"char": "㣲", "lib_top": "微", "gap": 0.0023, "channel": "match_replace"}},
    )
    r_guard = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=False,
        char="㣲",
        doubts=["variant_tie"],
        evidence={"variant_tie": {"side": "guard", "char": "㣲", "lib_top": "微"}},
    )
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_soft, r_guard])])
    AP.apply_policy_page(page, mode="compat", scorecard=card)

    assert r_soft.evidence["decision_trace"]["scorer"]["rail"] is None
    assert r_guard.evidence["decision_trace"]["scorer"]["rail"] is None


def test_default_variant_and_jp_callbacks_and_final_gate_ctx_wiring(monkeypatch):
    """default_pair_kind / default_jp_new_forms 正常加载，且 SeedAdmitStep._final_gate 透传 context_decision 与 context_layered。"""
    pk_fn = AP.default_pair_kind()
    jp_set = AP.default_jp_new_forms()
    assert pk_fn is not None and pk_fn("㣲", "微") == "V"
    assert jp_set is not None and "関" in jp_set

    from types import SimpleNamespace
    from open_guji_cv.steps.seed_admit import SeedAdmitStep
    from open_guji_cv.steps import char_decide_reasons as CDR

    captured: dict = {}
    monkeypatch.setattr(AP, "policy_mode", lambda: "compat")
    monkeypatch.setattr(AP, "apply_policy_page", lambda res, **kw: captured.update(kw) or {})
    monkeypatch.setattr(
        CDR,
        "_dump",
        lambda _ctx, kind, _page: (
            {"context_decision": {"columns": []}}
            if kind == "context_decision"
            else ({"columns": [{"col": 1, "chars": []}]} if kind == "context_layered" else None)
        ),
    )
    monkeypatch.setattr(
        SeedAdmitStep,
        "_score_risks",
        lambda self, *a, **kw: {"align": {}, "gm": {}, "origins": {}, "counts": None, "ctx_layered": None},
    )
    dummy_ctx = SimpleNamespace(params_for=lambda _s: SimpleNamespace(admit_rules={}), log=lambda _m: None)
    dummy_res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[])])
    SeedAdmitStep()._final_gate(dummy_ctx, 1, dummy_res)

    assert captured["ctx"] == {"columns": [{"col": 1, "chars": []}]}
    assert captured["ctx_decide"] == {"columns": []}


def test_engine_honors_non_locked_overrides_and_blocks_locked_overrides():
    """engine 模式必须尊重书级非锁定 pass 覆写，同时绝对拒绝 LOCKED_HOLD 覆写并统计 1->0 / 0->1。"""
    # 1. SOFT_RISK can be overridden by book legacy_overrides={"near_pair_noref": "pass"}
    r_soft = AdmitRec(id="1:1:1", slot=1,
        admit=True,
        char="問",
        channel="match_ref",
        doubts=["near_pair_noref"],
    )
    page_soft = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_soft])])
    cnt_hold = AP.apply_policy_page(page_soft, mode="engine")
    assert r_soft.admit is False
    assert cnt_hold["policy_1_to_0"] == 1
    assert cnt_hold["policy_changed"] == 1
    assert r_soft.evidence["decision_trace"]["agree"] is False

    r_pass = AdmitRec(id="1:1:2", slot=1,
        admit=True,
        char="問",
        channel="match_ref",
        doubts=["near_pair_noref"],
    )
    page_pass = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_pass])])
    cnt_pass = AP.apply_policy_page(page_pass, mode="engine", legacy_overrides={"near_pair_noref": "pass"})
    assert r_pass.admit is True
    assert cnt_pass["policy_disagree"] == 0

    # 2. LOCKED_HOLD (e.g. ai_veto, vis_ruling) must NEVER be overridden even if pass is passed
    r_locked = AdmitRec(id="1:1:3", slot=1,
        admit=True,
        char="字",
        channel="match_ref",
        doubts=["ai_veto"],
    )
    page_locked = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_locked])])
    cnt_locked = AP.apply_policy_page(page_locked, mode="engine", legacy_overrides={"ai_veto": "pass"})
    assert r_locked.admit is False
    assert cnt_locked["policy_1_to_0"] == 1
    assert r_locked.evidence["decision_trace"]["shadow"] is False
    assert r_locked.evidence["decision_trace"]["compat"] is True


def test_engine_tight_blocks_1_to_0_and_suppresses_0_to_1():
    """阶段 1 缺省 engine_tight：必落 1->0 收紧、绝不放行 0->1 翻转，并保留 decision_trace 供复核；compat 可一键回退。"""
    r_hold = AdmitRec(id="1:1:1", slot=1, admit=True, char="問", channel="match_ref", doubts=["near_pair_noref"])
    r_prom = AdmitRec(id="1:1:2", slot=1, admit=False, char="天", channel="match_ref", doubts=[])
    gm = {"columns": [{"col": 1, "chars": [{"id": "1:1:2", "verdict": "same", "char": "天", "cov": 0.99, "gap": 0.05, "candidates": [["天", 0.99]], "matched_id": "lib:1"}]}]}
    align = {"chars": [{"id": "1:1:2", "ref_char": "天"}]}
    origins = {"lib:1": "human"}

    page_tight = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_hold, r_prom])])
    cnt_t = AP.apply_policy_page(page_tight, mode="engine_tight", gm=gm, align=align, origins=origins)
    assert r_hold.admit is False
    assert r_prom.admit is False
    assert cnt_t["policy_1_to_0"] == 1
    assert cnt_t["policy_0_to_1"] == 1
    assert cnt_t["policy_suppressed_0_to_1"] == 1
    assert cnt_t["policy_changed"] == 1
    assert r_prom.evidence["decision_trace"]["mode"] == "engine_tight"
    assert r_prom.evidence["decision_trace"]["compat"] is False
    assert r_prom.evidence["decision_trace"]["shadow"] is True
    assert r_prom.evidence["decision_trace"]["agree"] is False

    # Same 0->1 cell IS promoted in full mode="engine"
    r_prom_full = AdmitRec(id="1:1:2", slot=1, admit=False, char="天", channel="match_ref", doubts=[])
    page_full = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_prom_full])])
    cnt_f = AP.apply_policy_page(page_full, mode="engine", gm=gm, align=align, origins=origins)
    assert r_prom_full.admit is True
    assert cnt_f["policy_0_to_1"] == 1
    assert cnt_f["policy_changed"] == 1

    # Instant rollback with mode="compat" leaves both untouched
    r_hold_c = AdmitRec(id="1:1:1", slot=1, admit=True, char="問", channel="match_ref", doubts=["near_pair_noref"])
    r_prom_c = AdmitRec(id="1:1:2", slot=1, admit=False, char="天", channel="match_ref", doubts=[])
    page_compat = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_hold_c, r_prom_c])])
    cnt_c = AP.apply_policy_page(page_compat, mode="compat", gm=gm, align=align, origins=origins)
    assert r_hold_c.admit is True
    assert r_prom_c.admit is False
    assert cnt_c["policy_changed"] == 0


def test_engine_tight_preserves_resolved_nonchar_rare_sparse_and_shift_ok():
    """CI 回归：engine_tight 下已定 blank_ink / occluded+seal 非字、rare_ref_sparse "+"、human_unbound shift_ok 均保持放行。"""
    from types import SimpleNamespace
    from open_guji_cv.products.kinds.cell_state import CellStateRec

    r_bi = AdmitRec(
        id="tbook:1:1:3",
        slot=3,
        admit=True,
        char=None,
        channel="blank_ink",
        provenance="blank_ink",
        doubts=["blank_ink"],
        evidence={
            "trail_base": [True, "木", "match_solo"],
            "trail": [["ink_mark", "c", None, "blank_ink"]],
        },
    )
    r_bi_pend = AdmitRec(
        id="tbook:1:1:5",
        slot=5,
        admit=True,
        char=None,
        channel="blank_ink",
        provenance="blank_ink",
        doubts=["blank_ink"],
        evidence={
            "trail_base": [False, None, None],
            "trail": [["blank_ink", "+", None, "blank_ink"]],
        },
    )
    r_seal = AdmitRec(
        id="tbook:1:3:3",
        slot=3,
        admit=True,
        char=None,
        channel="seal",
        provenance="seal",
        doubts=["lane_seal"],
    )
    r_rrs = AdmitRec(
        id="tbook:1:1:1",
        slot=1,
        admit=True,
        char="奴",
        channel="rare_ref",
        provenance="rare_ref",
        evidence={
            "trail_base": [False, None, None],
            "trail": [["rare_ref_sparse", "+", "奴", "rare_ref"]],
        },
    )
    r_hu = AdmitRec(
        id="tbook:1:1:2",
        slot=2,
        admit=True,
        char="水",
        channel="match_ref",
        provenance="match",
        evidence={"human_unbound": {"char": "山", "status": "unanchored", "event": "e1", "shift_ok": -1}},
    )
    cstate = SimpleNamespace(
        cells=[CellStateRec(id="tbook:1:3:3", col=3, slot=3, state="occluded", evidence={"occluded": {"density": 9.0}})],
        occluded={},
    )
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[r_bi, r_bi_pend, r_rrs, r_hu]), ColumnAdmit(col=3, chars=[r_seal])])
    AP.apply_policy_page(page, mode="engine_tight", cstate=cstate, same_semantic_variant=lambda a, b: False)
    assert r_bi.admit is True and r_bi.char is None and r_bi.channel == "blank_ink"
    assert r_bi_pend.admit is True and r_bi_pend.char is None and r_bi_pend.channel == "blank_ink"
    assert r_seal.admit is True and r_seal.char is None and r_seal.channel == "seal"
    assert r_rrs.admit is True and r_rrs.char == "奴" and r_rrs.channel == "rare_ref"
    assert r_hu.admit is True and r_hu.char == "水"

    # Negative check: rare_ref_sparse "-" demotion still holds
    r_rrs_neg = AdmitRec(
        id="tbook:1:1:4",
        slot=4,
        admit=False,
        char="奴",
        evidence={"trail_base": [True, "奴", "rare_ref"], "trail": [["rare_ref_sparse", "-", "奴", None]]},
    )
    assert AP.decide_admit(CS.extract_cell_signals(r_rrs_neg), mode="engine_tight").admit is False


def test_engine_preserves_held_char_and_blocks_text_only_guard_overrides():
    """Phase 2 回归：mode=engine 不覆写待审格 char=None；护栏:variant_tie 必走 HARD_VETO；纯文本+AI 不得覆写 variant_tie/ref_ctx_variant_form/match_ref_nm_gap。"""
    # 1. Held cell with char=None must stay None even when gm has lib_top
    r_occ = AdmitRec(id="tbook:1:3:2", slot=2, admit=False, char=None, channel=None, doubts=["occluded"])
    gm_occ = {"columns": [{"col": 3, "chars": [{"id": "tbook:1:3:2", "candidates": [["衡", 0.92]], "verdict": "unsure"}]}]}
    page_occ = PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[r_occ])])
    AP.apply_policy_page(page_occ, mode="engine", gm=gm_occ, same_semantic_variant=lambda a, b: False)
    assert r_occ.admit is False
    assert r_occ.char is None

    # 2. 护栏:variant_tie 已降为 SOFT_RISK，但在纯文本+AI 或无关/无 char PAIR_CLF 下仍拦截；
    #    仅在命中活跃混淆对且过门槛（char 非空）的 PAIR_CLF + TEXT_REF 等非纯文本双独立下可解锁。
    r_gvt = AdmitRec(
        id="tbook:1:1:1",
        slot=1,
        admit=False,
        char="真",
        channel=None,
        doubts=["护栏:variant_tie", "库 unsure(cov=0.999)", "variant_tie"],
    )
    gm_gvt = {"candidates": [["眞", 0.9985], ["真", 0.9982]], "verdict": "same"}
    align_gvt = {"align_char": "真", "align_op": "equal"}
    ctx_gvt = {"char": "真", "source": "context", "margin": 0.9}
    sig_gvt = CS.extract_cell_signals(r_gvt, gm_rec=gm_gvt, align_rec=align_gvt, ctx_rec=ctx_gvt, origins={})
    assert "risk:guard_variant_tie" in sig_gvt.risks
    res_gvt = AP.decide_admit(sig_gvt, mode="engine", current_admit=False, current_char="真")
    assert res_gvt.admit is False
    assert res_gvt.reason_code == "hold:guard_variant_tie"

    gm_gvt_bad_pc = {
        **gm_gvt,
        "stage": {"pair": [{"pair": "真直", "lean": "真", "char": "真", "tier": 3, "p": 0.99}]},
    }
    res_gvt_bad_pc = AP.decide_admit(
        CS.extract_cell_signals(r_gvt, gm_rec=gm_gvt_bad_pc, align_rec=align_gvt, origins={}),
        mode="engine", current_admit=False, current_char="真",
    )
    assert res_gvt_bad_pc.admit is False
    assert res_gvt_bad_pc.reason_code == "hold:guard_variant_tie"

    gm_gvt_ok_pc = {
        **gm_gvt,
        "stage": {"pair": [{"pair": "真眞", "lean": "真", "char": "真", "tier": 3, "p": 0.99}]},
    }
    res_gvt_ok_pc = AP.decide_admit(
        CS.extract_cell_signals(r_gvt, gm_rec=gm_gvt_ok_pc, align_rec=align_gvt, origins={}),
        mode="engine", current_admit=False, current_char="真",
    )
    assert res_gvt_ok_pc.admit is True
    assert "guard_variant_tie" in res_gvt_ok_pc.overridden_risks

    # 3. Pure text+AI (ind_groups == {AI_JUDGMENT, TEXT_REF}) cannot override variant_tie/ref_ctx_variant_form/match_ref_nm_gap
    for doubt, top, alt, c1, c2 in (
        ("match_ref_nm_gap", "干", "千", 0.9983, 0.9905),
        ("ref_ctx_variant_form", "昵", "眤", 0.9646, 0.9614),
        ("variant_tie", "奥", "奧", 0.9532, 0.9516),
    ):
        rec = AdmitRec(id="tbook:1:1:15", slot=15, admit=False, char=alt, channel=None, doubts=[doubt])
        gm = {"candidates": [[top, c1], [alt, c2]], "verdict": "unsure"}
        align = {"align_char": alt, "align_op": "equal"}
        ctx = {"char": alt, "source": "context", "margin": 0.77}
        sig = CS.extract_cell_signals(rec, gm_rec=gm, align_rec=align, ctx_rec=ctx)
        assert sig.groups_for(alt) == frozenset({"AI_JUDGMENT", "TEXT_REF"})
        res = AP.decide_admit(sig, mode="engine", current_admit=False, current_char=alt)
        assert res.admit is False, (doubt, res)
        assert res.reason_code == f"hold:{doubt}", (doubt, res)

    # 4. Post-pass variant_tie demotion (base_admit=True before trail "-") also cannot be overridden by text+AI alone
    r_vt_demote = AdmitRec(
        id="tbook:1:1:1",
        slot=1,
        admit=False,
        char="嵗",
        channel=None,
        doubts=["variant_tie"],
        evidence={"trail_base": [True, "嵗", "match_replace"], "trail": [["variant_tie", "-", "嵗", None]]},
    )
    sig_vt_d = CS.extract_cell_signals(
        r_vt_demote,
        gm_rec={"candidates": [["歲", 0.9637], ["嵗", 0.9622]], "verdict": "unsure"},
        align_rec={"align_char": "嵗", "align_op": "equal"},
        ctx_rec={"char": "嵗", "source": "context", "margin": 0.9},
    )
    assert sig_vt_d.groups_for("嵗") == frozenset({"AI_JUDGMENT", "TEXT_REF"})
    res_vt_d = AP.decide_admit(sig_vt_d, mode="engine", current_admit=False, current_char="嵗")
    assert res_vt_d.admit is False
    assert res_vt_d.reason_code == "hold:variant_tie"





@pytest.mark.parametrize("cell_id", ["keben:2:1:1", "wenben:61:3:9"])
def test_default_mode_is_engine_with_compat_rollback(monkeypatch, cell_id):
    """缺省（不设环境变量）已切至 engine：带实质风险（如 variant_tie）的格拦截并写 reason/doubts；设 compat 可一键回退。"""
    monkeypatch.delenv("GUJI_ADMIT_POLICY_MODE", raising=False)

    def page():
        rec = AdmitRec(id=cell_id, slot=1, admit=True, char="千", channel="match_ref",
                       doubts=["variant_tie"])
        return PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])]), rec

    res, rec = page()
    AP.apply_policy_page(res)
    assert rec.admit is False
    assert rec.evidence["decision_trace"]["reason"] == "hold:variant_tie"

    monkeypatch.setenv("GUJI_ADMIT_POLICY_MODE", "compat")
    res_c, rec_c = page()
    AP.apply_policy_page(res_c)
    assert (rec_c.admit, rec_c.char, rec_c.channel) == (True, "千", "match_ref")


def test_replace_align_and_early_doubts_do_not_overhold_admitted_cells():
    """replace_align 降为 probe；早期通道拒绝/来历疑问不回溯打回已放行格，但待审格仍保留 risk 标签。"""
    for d in ("replace_align", "match_ref_diff", "ref_lib_variant", "context_page_end", "iron_vs_ref"):
        rec = AdmitRec(id="keben:2:1:5", slot=5, admit=True, char="甲", channel="rare_ref", doubts=[d])
        sig = CS.extract_cell_signals(rec)
        if d == "replace_align":
            assert "probe:replace_align" in sig.probes
            assert "risk:replace_align" not in sig.risks
        else:
            assert f"risk:{d}" not in sig.risks
        res = AP.decide_admit(sig, mode="engine", current_admit=True, current_char="甲", current_channel="rare_ref")
        assert res.admit is True, (d, res)

    # 待审格（admit=False）仍保留早期疑问 risk 标签（replace_align 始终只作 probe）
    rec_p = AdmitRec(id="keben:2:1:6", slot=6, admit=False, char="甲", channel=None, doubts=["replace_align", "ref_lib_variant"])
    sig_p = CS.extract_cell_signals(rec_p)
    assert "probe:replace_align" in sig_p.probes
    assert "risk:ref_lib_variant" in sig_p.risks


def test_engine_hold_sets_trace_reason_doubt_and_pending_reason(monkeypatch):
    """engine/engine_tight 把 compat=True 拦成 False 时必须写入 decision_trace.reason、rec.doubts，且 classify 不落 unknown。"""
    from open_guji_cv.steps import char_decide_reasons as CDR

    rec = AdmitRec(id="keben:1:1:2", slot=1, admit=True, char="甲", channel="match_solo", doubts=[])
    align = {"chars": [], "coord": [], "coord_conflict_ids": ["keben:1:1:2"]}
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])
    AP.apply_policy_page(page, mode="engine", align=align, same_semantic_variant=lambda a, b: False)
    assert rec.admit is False
    dt = rec.evidence["decision_trace"]
    assert dt["reason"] == "hold:coord_conflict"
    assert "coord_conflict" in rec.doubts

    c = CDR.Cell(id=rec.id, char=rec.char, ref=None, doubts=list(rec.doubts), evidence=dict(rec.evidence))
    ctx = CDR.build_context([c])
    assert CDR.classify(c, ctx) in CDR.final_reasons_set()
    # 即使没有任何 RULES 命中，也必须回退到 near_form_guard 而非 unknown
    monkeypatch.setattr(CDR, "RULES", {})
    assert CDR.classify(c, ctx) == "near_form_guard"

    # compat shadow 模式下也应记 reason 供 1->0 原因统计，且不改 doubts
    rec2 = AdmitRec(id="keben:1:1:3", slot=1, admit=True, char="甲", channel="match_solo", doubts=[])
    page2 = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec2])])
    AP.apply_policy_page(
        page2,
        mode="compat",
        align={"chars": [], "coord": [], "coord_conflict_ids": ["keben:1:1:3"]},
        same_semantic_variant=lambda a, b: False,
    )
    assert rec2.admit is True
    assert rec2.evidence["decision_trace"]["reason"] == "hold:coord_conflict"
    assert "coord_conflict" not in rec2.doubts


def test_superseded_non_locked_minus_gate_cleared_while_locked_stays():
    """同一非锁定门先 '-' 后 '+' 时应不再作为活跃 minus_gates 拦截；LOCKED_HOLD 仍永久拦截。"""
    import dataclasses

    r_sup = AdmitRec(
        id="tbook:1:2:1",
        slot=1,
        admit=True,
        char="甲",
        channel="rare_ref",
        evidence={
            "trail_base": [True, "甲", "rare_ref"],
            "trail": [["rare_ref_sparse", "-", "甲", None], ["rare_ref_sparse", "+", "甲", "rare_ref"]],
        },
    )
    sig_sup = CS.extract_cell_signals(r_sup, gm_rec={"candidates": [["甲", 0.99]], "verdict": "same"}, align_rec={"align_char": "甲", "align_op": "equal"})
    assert "risk:rare_ref_sparse" not in sig_sup.risks
    assert AP.decide_admit(sig_sup, mode="engine", current_admit=True).admit is True

    r_lock = AdmitRec(
        id="tbook:1:2:2",
        slot=2,
        admit=True,
        char="甲",
        channel="match_ref",
        evidence={
            "trail_base": [True, "甲", "match_ref"],
            "trail": [["ai_veto", "-", "甲", None], ["ai_veto", "+", "甲", "match_ref"]],
        },
    )
    sig_lock = CS.extract_cell_signals(r_lock, gm_rec={"candidates": [["甲", 0.99]], "verdict": "same"}, align_rec={"align_char": "甲", "align_op": "equal"})
    assert "risk:ai_veto" in sig_lock.risks
    res_lock = AP.decide_admit(sig_lock, mode="engine", current_admit=True)
    assert res_lock.admit is False
    assert res_lock.reason_code == "hold:ai_veto"


def test_ref_lib_diff_early_doubt_and_policy_section():
    """ref_lib_diff 在已被后续通道放行时不回溯误拦，待审时仍保留；_policy_section 正确汇总查准矩阵。"""
    from open_guji_cv.eval.benches.decide import _policy_section

    r_adm = AdmitRec(
        id="tbook:1:3:1",
        slot=1,
        admit=True,
        char="甲",
        channel="rare_ref",
        doubts=["ref_lib_diff"],
    )
    sig_adm = CS.extract_cell_signals(r_adm, gm_rec={"candidates": [["甲", 0.95]], "verdict": "diff"}, align_rec={"align_char": "甲", "align_op": "equal"})
    assert "risk:ref_lib_diff" not in sig_adm.risks
    assert AP.decide_admit(sig_adm, mode="engine", current_admit=True).admit is True

    r_hold = AdmitRec(
        id="tbook:1:3:2",
        slot=2,
        admit=False,
        char="甲",
        channel=None,
        doubts=["ref_lib_diff"],
    )
    sig_hold = CS.extract_cell_signals(r_hold, gm_rec={"candidates": [["甲", 0.95]], "verdict": "diff"}, align_rec={"align_char": "甲", "align_op": "equal"})
    assert "risk:ref_lib_diff" in sig_hold.risks

    m, extra = _policy_section([
        {"pol_mode": "engine", "pol_compat": True, "pol_shadow": True, "pol_reason": None, "outcome": "放对"},
        {"pol_mode": "engine", "pol_compat": True, "pol_shadow": False, "pol_reason": "hold:variant_tie", "outcome": "拦住·首选对"},
        {"pol_mode": "engine", "pol_compat": False, "pol_shadow": True, "pol_reason": "admit:dual_independent", "outcome": "放对"},
    ])
    assert m["policy_traced"] == 3
    assert m["policy_agree"] == 1
    assert m["policy_1_to_0"] == 1
    assert m["policy_0_to_1"] == 1
    assert m["policy_1_to_0_reason"] == {"hold:variant_tie": 1}
    assert m["policy_0_to_1_reason"] == {"admit:dual_independent": 1}
    assert extra["policy_audit"]["1_to_0_by_reason_outcome"] == {"hold:variant_tie": {"拦住·首选对": 1}}
    assert extra["policy_audit"]["0_to_1_by_reason_outcome"] == {"admit:dual_independent": {"放对": 1}}


def test_mixed_admit_gates_and_ref_lib_coord_conflict():
    """near_knn 等混合通道 '+' 放行不再落 hold:no_support；coord_conflict 仅在强 ref_lib 一致时豁免。"""
    # 1. near_knn '+' admits; later '-' re-holds
    r_knn_ok = AdmitRec(
        id="tbook:1:4:1",
        slot=1,
        admit=True,
        char="荷",
        channel="near_knn",
        evidence={"trail_base": [False, "荷", None], "trail": [["near_knn", "+", "荷", "near_knn"]]},
    )
    sig_knn_ok = CS.extract_cell_signals(r_knn_ok)
    res_knn_ok = AP.decide_admit(sig_knn_ok, mode="engine", current_admit=True)
    assert res_knn_ok.admit is True

    r_knn_rev = AdmitRec(
        id="tbook:1:4:2",
        slot=2,
        admit=False,
        char="荷",
        channel=None,
        evidence={
            "trail_base": [False, "荷", None],
            "trail": [["near_knn", "+", "荷", "near_knn"], ["near_knn", "-", "荷", None]],
        },
    )
    sig_knn_rev = CS.extract_cell_signals(r_knn_rev)
    res_knn_rev = AP.decide_admit(sig_knn_rev, mode="engine", current_admit=False)
    assert res_knn_rev.admit is False

    # 2. coord_conflict overridden ONLY for strong ref_lib (same, gap >= 0.03, base_admit=True)
    r_rl_strong = AdmitRec(
        id="tbook:1:4:3",
        slot=3,
        admit=True,
        char="棘",
        channel="ref_lib",
        doubts=["coord_conflict"],
    )
    sig_rl_strong = CS.extract_cell_signals(
        r_rl_strong,
        gm_rec={"candidates": [["棘", 0.96], ["刺", 0.90]], "verdict": "same"},
        align_rec={"align_char": "棘", "align_op": "equal"},
        coord_conflict=True,
    )
    assert AP.decide_admit(sig_rl_strong, mode="engine", current_admit=True).admit is True

    # 3. coord_conflict MUST still hold when verdict != same, gap < 0.03, channel != ref_lib, or base_admit=False
    sig_rl_tiny = CS.extract_cell_signals(
        r_rl_strong,
        gm_rec={"candidates": [["棘", 0.96], ["刺", 0.955]], "verdict": "same"},
        align_rec={"align_char": "棘", "align_op": "equal"},
        coord_conflict=True,
    )
    assert AP.decide_admit(sig_rl_tiny, mode="engine", current_admit=True).admit is False

    sig_rl_diff = CS.extract_cell_signals(
        r_rl_strong,
        gm_rec={"candidates": [["棘", 0.96], ["刺", 0.80]], "verdict": "diff"},
        align_rec={"align_char": "棘", "align_op": "equal"},
        coord_conflict=True,
    )
    assert AP.decide_admit(sig_rl_diff, mode="engine", current_admit=True).admit is False

    assert AP.decide_admit(sig_rl_strong, mode="engine", current_admit=False).admit is False

    r_mr = AdmitRec(
        id="tbook:1:4:4",
        slot=4,
        admit=True,
        char="棘",
        channel="match_ref",
        doubts=["coord_conflict"],
    )
    sig_mr = CS.extract_cell_signals(
        r_mr,
        gm_rec={"candidates": [["棘", 0.96], ["刺", 0.80]], "verdict": "same"},
        align_rec={"align_char": "棘", "align_op": "equal"},
        coord_conflict=True,
    )
    assert AP.decide_admit(sig_mr, mode="engine", current_admit=True).admit is False

