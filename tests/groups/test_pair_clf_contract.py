# -*- coding: utf-8 -*-
"""Tests for model-embedded nested-OOF pair_clf contract (P1) and anti-self-copy writeback."""
from __future__ import annotations

import json
from types import SimpleNamespace

from open_guji_cv.groups import pair_clf_admit as pca
from open_guji_cv.groups import pair_clf_contract as pcc
from open_guji_cv.steps import admit_policy as ap
from open_guji_cv.steps import cell_signals as cs


def _entry(kind="diff", tier=3, p_min=0.95, n=100, give=40, give_err=0, **extra_th):
    th = {"kind": kind, "nested": {"n": n, "give": give, "give_err": give_err}, **extra_th}
    return {"a": "傅", "b": "傳", "tier": tier, "p_min": p_min, "th": th}


def test_contract_diff_and_same_rules():
    # diff: zero OOF error + give >= 30 -> eligible
    c_diff = pcc.evaluate_pair_contract("傅傳", _entry("diff", give=30, give_err=0), "fp1")
    assert c_diff.eligible_standalone is True and c_diff.reason == "ok:diff_zero_err"

    # diff: any OOF error -> denied
    c_diff_err = pcc.evaluate_pair_contract("傅傳", _entry("diff", give=50, give_err=1), "fp1")
    assert c_diff_err.eligible_standalone is False and c_diff_err.reason == "deny:diff_nonzero_err"

    # same: 1/100 = 1.0% <= 1.5% -> eligible with variant_policy reason
    c_same = pcc.evaluate_pair_contract("微㣲", _entry("same", give=100, give_err=1), "fp1")
    assert c_same.eligible_standalone is True and c_same.reason == "ok:same_variant_policy"

    # same: 2/100 = 2.0% > 1.5% -> denied
    c_same_over = pcc.evaluate_pair_contract("微㣲", _entry("same", give=100, give_err=2), "fp1")
    assert c_same_over.eligible_standalone is False and c_same_over.reason == "deny:same_over_rate"

    # same: 4/100 = 4.0% > STOP_SAME(3%) even if custom rate_same tries to loosen it -> denied
    c_same_stop = pcc.evaluate_pair_contract(
        "微㣲",
        _entry("same", give=100, give_err=4, params={"rate_same": 0.05, "stop_same": 0.05}),
        "fp1",
    )
    assert c_same_stop.eligible_standalone is False and c_same_stop.reason == "deny:same_stop"

    # context pair -> always denied
    c_ctx = pcc.evaluate_pair_contract("日曰", _entry("diff"), "fp1", context_set=frozenset({pcc.pair_key("日", "曰")}))
    assert c_ctx.eligible_standalone is False and c_ctx.reason == "deny:context"

    # missing th / insufficient give / tier < 3 / NO_GIVE / off
    assert pcc.evaluate_pair_contract("傅傳", {"tier": 3, "p_min": 0.95}, "fp1").reason == "deny:missing_th"
    assert pcc.evaluate_pair_contract("傅傳", _entry("diff", give=29, give_err=0), "fp1").reason == "deny:insufficient_give"
    assert pcc.evaluate_pair_contract("傅傳", _entry("diff", tier=2), "fp1").reason == "deny:tier"
    assert pcc.evaluate_pair_contract("傅傳", _entry("diff", p_min=pcc.NO_GIVE), "fp1").reason == "deny:no_give"
    assert pcc.evaluate_pair_contract("傅傳", _entry("diff", params={"off": True}), "fp1").reason == "deny:off"


def test_load_from_model_and_policy_anti_self_copy(tmp_path):
    model = {
        "version": 3,
        "sim_model": "test12345678",
        "context": ["日曰"],
        "pairs": {
            pcc.pair_key("傅", "傳"): _entry("diff", give=40, give_err=0),
            pcc.pair_key("微", "㣲"): {"a": "微", "b": "㣲", "tier": 3, "p_min": 0.92, "th": {"kind": "same", "nested": {"n": 100, "give": 100, "give_err": 1}}},
            pcc.pair_key("干", "千"): {"a": "干", "b": "千", "tier": 3, "p_min": 0.95, "th": {"kind": "diff", "nested": {"n": 100, "give": 50, "give_err": 1}}},
        },
    }
    mp = tmp_path / "pair_clf.json"
    mp.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")

    tab = pca.load_from_model(mp)
    assert tab["combined_ok"] is True
    assert pcc.pair_key("傅", "傳") in tab["pairs"]
    assert pcc.pair_key("微", "㣲") in tab["pairs"]
    assert pcc.pair_key("干", "千") not in tab["pairs"]
    assert pcc.pair_key("日", "曰") not in tab["pairs"]

    contracts = tab["contracts"]

    # 1. Clean pending cell promoted via diff contract -> mandatory pair_form + pair_clf_admit
    r_diff = SimpleNamespace(id="bk:1:1:1", slot=1, sub=None, admit=False, char="傳", channel=None, provenance="align", doubts=[], evidence={})
    gm_diff = {"columns": [{"col": 1, "chars": [{"id": "bk:1:1:1", "candidates": [["傳", 0.91], ["傅", 0.90]], "verdict": "unsure", "stage": {"pair": [{"pair": "傅傳", "lean": "傳", "char": "傳", "tier": 3, "p": 0.99}]}}]}]}
    page_diff = SimpleNamespace(page=1, alt_cols=[], columns=[SimpleNamespace(col=1, chars=[r_diff])])
    cnt_diff = ap.apply_policy_page(page_diff, mode="engine", gm=gm_diff, pair_contracts=contracts, same_semantic_variant=lambda a, b: False)
    assert r_diff.admit is True and r_diff.channel == "pair_clf"
    assert r_diff.evidence["pair_form"]["via"] == "pair_clf_contract"
    assert r_diff.evidence["pair_clf_admit"]["kind"] == "diff"
    assert "variant_policy" not in r_diff.evidence["pair_clf_admit"]
    assert cnt_diff["policy_pair_clf_contract_diff"] == 1

    # 2. Clean pending cell promoted via same contract -> variant_policy=True audit tag + pair_form
    r_same = SimpleNamespace(id="bk:1:1:2", slot=2, sub=None, admit=False, char="㣲", channel=None, provenance="align", doubts=[], evidence={})
    gm_same = {"columns": [{"col": 1, "chars": [{"id": "bk:1:1:2", "candidates": [["㣲", 0.91], ["微", 0.90]], "verdict": "unsure", "stage": {"pair": [{"pair": "微㣲", "lean": "㣲", "char": "㣲", "tier": 3, "p": 0.96}]}}]}]}
    page_same = SimpleNamespace(page=1, alt_cols=[], columns=[SimpleNamespace(col=1, chars=[r_same])])
    cnt_same = ap.apply_policy_page(page_same, mode="engine", gm=gm_same, pair_contracts=contracts, same_semantic_variant=lambda a, b: {a, b} == {"微", "㣲"})
    assert r_same.admit is True and r_same.channel == "pair_clf"
    assert r_same.evidence["pair_clf_admit"]["variant_policy"] is True
    assert r_same.evidence["pair_form"]["via"] == "pair_clf_contract"
    assert cnt_same["policy_pair_clf_contract_same"] == 1

    # 3. Conflict guards block standalone promotion: ref_third, lib_top_other, jiazhu_a, occluded
    r_third = SimpleNamespace(id="bk:1:1:3", slot=3, sub=None, admit=False, char="傳", channel=None, provenance="align", doubts=[], evidence={})
    sig_third = cs.extract_cell_signals(r_third, gm_rec=gm_diff["columns"][0]["chars"][0], align_rec={"align_char": "博"}, pair_contracts=contracts)
    assert "sup:pair_clf_contract_diff" not in sig_third.supports

    r_ltop = SimpleNamespace(id="bk:1:1:4", slot=4, sub=None, admit=False, char="傳", channel=None, provenance="align", doubts=[], evidence={})
    gm_ltop = {"candidates": [["傅", 0.91], ["傳", 0.90]], "verdict": "unsure", "stage": {"pair": [{"pair": "傅傳", "lean": "傳", "char": "傳", "tier": 3, "p": 0.99}]}}
    sig_ltop = cs.extract_cell_signals(r_ltop, gm_rec=gm_ltop, pair_contracts=contracts)
    assert "sup:pair_clf_contract_diff" not in sig_ltop.supports

    r_jz = SimpleNamespace(id="bk:1:1:5a", slot=5, sub="a", admit=False, char="傳", channel=None, provenance="align", doubts=[], evidence={})
    sig_jz = cs.extract_cell_signals(r_jz, gm_rec=gm_diff["columns"][0]["chars"][0], pair_contracts=contracts)
    assert "sup:pair_clf_contract_diff" not in sig_jz.supports

    r_occ = SimpleNamespace(id="bk:1:1:6", slot=6, sub=None, admit=False, char="傳", channel=None, provenance="align", doubts=["occluded"], evidence={})
    sig_occ = cs.extract_cell_signals(r_occ, gm_rec=gm_diff["columns"][0]["chars"][0], pair_contracts=contracts)
    assert "sup:pair_clf_contract_diff" not in sig_occ.supports


def test_seed_admit_pair_clf_contract_wiring(tmp_path):
    """#3075 P1 接线：`seed_admit.pair_clf_contract` 指到模型文件 → 校验器填指纹、`_pair_contracts` 读出契约；空＝关、不进参数 dump。"""
    from open_guji_cv.steps.seed_admit import _pair_contracts
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    model = {"version": 3, "sim_model": "test12345678", "context": ["日曰"],
             "pairs": {pcc.pair_key("傅", "傳"): _entry("diff", give=40, give_err=0)}}
    mp = tmp_path / "pair_clf.json"
    mp.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
    assert _pair_contracts("") is None
    cs = _pair_contracts(str(mp))
    assert cs[pcc.pair_key("傅", "傳")].eligible_standalone is True
    assert cs[pcc.pair_key("日", "曰")].eligible_standalone is False
    p_off = SeedAdmitParams(db_path="x")
    assert p_off.pair_clf_contract == "" and "pair_clf_contract" not in p_off.model_dump()
    p_on = SeedAdmitParams(db_path="x", pair_clf_contract=str(mp))
    assert p_on.pair_clf_contract_fingerprint and p_on.pair_clf_contract_fingerprint != "none"
    assert "pair_clf_contract_fingerprint" in p_on.model_dump()
    import pytest
    with pytest.raises(ValueError):
        SeedAdmitParams(db_path="x", pair_clf_contract=str(tmp_path / "nope.json"))
