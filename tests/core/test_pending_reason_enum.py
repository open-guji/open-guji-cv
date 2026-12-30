"""收尾直接写的送审原因（P3a-2，2026-11-28）：enum 副本与 manager 一致，判法与 manager `classify` 的单格行为一致。

真源是 guji-manager `review/pending_reasons.yaml`；cv 存精简副本 `open_guji_cv/ops/pending_reasons.json`。
manager 没装就跳过对账那条（其余不依赖 manager）。副本由 `python -m guji_manager.review.pending_reason --json` 精简得来，
改了 manager 的 yaml 后重新导出并更新副本。
"""
from __future__ import annotations


import pytest

from open_guji_cv.core.decide_names import FINAL_PENDING_REASONS
from open_guji_cv.products.kinds.recog import AdmitRec
from open_guji_cv.steps import char_decide_reasons as R

_KEYS = ("code", "category", "route", "owner", "reviewer", "priority")


def test_copy_matches_manager_export():
    pr = pytest.importorskip("guji_manager.review.pending_reason")
    exp = pr.export()
    mine = R.spec()
    assert mine["version"] == exp["version"]
    assert mine["renamed"] == exp["renamed"]
    assert list(mine["reasons"]) == list(exp["reasons"]), "原因名或顺序与 manager 不同：重新导出副本"
    for k, v in exp["reasons"].items():
        assert {f: v[f] for f in _KEYS} == mine["reasons"][k], k


def test_final_set_is_owner_cv4():
    assert set(FINAL_PENDING_REASONS) == R.final_reasons_set()
    assert len(set(FINAL_PENDING_REASONS)) == len(FINAL_PENDING_REASONS)


def test_rules_only_name_known_reasons():
    assert set(R.RULES) <= set(R.reason_names())


def test_admit_rec_none_not_serialized_and_roundtrip():
    d = AdmitRec(id="b:1:1:1", slot=1).model_dump(mode="json")
    assert not ({"pending_reason", "pending_reason_detail", "form_src"} & set(d))
    d = AdmitRec(id="b:1:1:1", slot=1, pending_reason="hard_pair", pending_reason_detail="日/曰", form_src="lib").model_dump(mode="json")
    assert (d["pending_reason"], d["pending_reason_detail"], d["form_src"]) == ("hard_pair", "日/曰", "lib")
    assert AdmitRec.model_validate(d).pending_reason == "hard_pair"


def _ctx(**kw):
    return R.build_context([], **kw)


def _cell(**kw):
    return R.Cell(id=kw.pop("id", "b:1:1:1"), **kw)


@pytest.mark.parametrize("cell,want", [
    # 极难形近（己已巳日曰全在内）
    (dict(char="日", ref="曰", cands=[["日", 0.9]]), "hard_pair"),
    # 参校本缺字
    (dict(char="x", ref="〓", cands=[["x", 0.9]]), "ref_lacuna"),
    # 整理本没字、不是设计
    (dict(char="x", ref=None, cands=[["x", 0.9]]), "ref_gap"),
    # 库里没有（需要库计数：没给库＝不知道刻例数，不能说库缺字，落库认不出 lib_diff；12-10 全唐文 99/100 格误标）
    (dict(char="x", ref="y", cands=[["z", 0.5]], doubts=["库里没有这个字"]), "stage_missing"),
    # 文本对位 replace 段
    (dict(char="x", ref="y", ref_op="replace", cands=[["x", 0.99]]), "ref_ocr_diff"),
    # 机器字≠整理本字，别的都不中
    (dict(char="x", ref="y", ref_op="equal", cands=[["x", 0.99]]), "ref_final_diff"),
    # 机器字＝整理本字：库认不出（L04，不归第四步）
    (dict(char="y", ref="y", ref_op="equal", cands=[["y", 0.9]]), "lib_unrecognized"),
    # 乱码闸
    (dict(char="x", ref="y", cands=[["x", 0.5]], doubts=["ctx_garble_shape"]), "garble_gate"),
    # 裁定冲突优先于一切
    (dict(char="x", ref="y", doubts=["src_code_conflict", "occluded"]), "ruling_conflict"),
    # 形近护栏
    (dict(char="x", ref="y", cands=[["x", 0.9]], evidence={"guard": "conflict"}), "near_form_guard"),
])
def test_classify_basic(cell, want):
    assert R.classify(_cell(**cell), _ctx()) == want


def test_classify_variant_and_sparse():
    av = lambda a, b: {a, b} == {"體", "体"}   # noqa: E731
    x = _ctx(are_variants=av)
    assert R.classify(_cell(char="体", ref="體", cands=[["体", 0.9]]), x) == "variant_pair"
    # 通假／形近来源的 T3 边不算异体：落到后面的 ref_final_diff
    x = _ctx(are_variants=av, edge_tier=lambda a, b: "T3")
    assert R.classify(_cell(char="体", ref="體", cands=[["体", 0.9]]), x) == "ref_final_diff"
    x = _ctx(lib_own=lambda ch: 1)
    assert R.classify(_cell(char="x", ref="y", cands=[["x", 0.9]], doubts=["库里没有这个字"]), x) == "lib_sparse_dissent"
    x = _ctx(lib_own=lambda ch: 0)
    assert R.classify(_cell(char="x", ref="y", cands=[["x", 0.9]]), x) == "lib_missing"   # 刻例 0：第一次进库


def test_classify_group_kinds():
    g = lambda **k: {"group": {"id": "wu", **k}}   # noqa: E731
    base = dict(char="x", ref="y", cands=[["x", 0.9]])
    assert R.classify(_cell(**base, evidence=g(why="abstain", solvers=[])), _ctx()) == "group_abstain"
    two = [{"char": "a"}, {"char": "b"}]
    assert R.classify(_cell(**base, evidence=g(why="conflict", solvers=two)), _ctx()) == "group_conflict"
    assert R.classify(_cell(**base, evidence=g(why="x", decision="demote", solvers=[{"char": "a"}])), _ctx()) == "group_demoted"
    assert R.classify(_cell(**base, evidence=g(why="weak", solvers=[{"char": "a"}])), _ctx()) == "group_unconfirmed"
    assert R.classify(_cell(**base, evidence=g(why="ref_dissent", solvers=[{"char": "a"}])), _ctx()) == "group_ref_dissent"


def test_other_owners_win_by_priority():
    # 遮挡（D01，GM4）先于 P02：归别人，cv 不写
    r = R.classify(_cell(char="x", ref="y", cands=[["x", 0.9]], doubts=["occluded"]), _ctx())
    assert r == "occluded_with_ref" and r not in R.final_reasons_set()
    # 切坏碎片
    assert R.classify(_cell(char="x", ref=None, frag=True), _ctx()) == "seg_defect"


def test_detail_formats():
    c = _cell(char="日", ref="曰", cands=[["己", 0.9]])
    assert R.detail_of("hard_pair", c) == "己/日/曰"
    assert R.detail_of("ref_final_diff", c) == "曰>日"
    gc = _cell(char="x", ref="y", evidence={"group": {"id": "wu", "mode": "lift"}})
    assert R.detail_of("group_abstain", gc) == "wu:lift"


def test_wide_box_is_seg_defect_not_lib_missing():
    # 并格（宽高比>1.6）：机器读成怪字、库判 diff、整理本是「闕」——原先被标 lib_missing／ref_gap（QTW 12-10）
    c = _cell(char="翔", ref="闕", cands=[["翔", 0.8]], doubts=["库里没有这个字"], wide=True)
    assert R.classify(c, _ctx(lib_own=lambda ch: 60)) == "seg_defect"
    assert R.classify(_cell(char="姻", ref=None, cands=[["姻", 0.8]], wide=True), _ctx()) == "seg_defect"
    # 不并格的同类格不受影响
    assert R.classify(_cell(char="x", ref="y", cands=[["x", 0.8]], doubts=["库里没有这个字"]), _ctx(lib_own=lambda ch: 0)) == "lib_missing"


def test_lib_missing_needs_known_zero_count():
    c = _cell(char="x", ref="闕", cands=[["x", 0.8]], doubts=["库里没有这个字"])
    assert R.classify(c, _ctx()) == "stage_missing"                          # 库读不到：管线缺件（12-11 C01），detail glyph_db
    assert R.classify(c, _ctx(lib_own=lambda ch: 60)) == "lib_unrecognized"  # 库里有 60 例
    assert R.classify(c, _ctx(lib_own=lambda ch: 0)) == "lib_missing"        # 真 0 例才是库缺字
    assert R.detail_of("lib_unrecognized", c, _ctx()) == "lib_diff:闕"
    assert R.detail_of("stage_missing", c, _ctx()) == "glyph_db:闕"
    # 读坏格（机器读成别的字，带 replace_align）归 P01，不归库
    c2 = _cell(char="x", ref="闕", cands=[["x", 0.8]], doubts=["库里没有这个字", "replace_align"])
    assert R.classify(c2, _ctx(lib_own=lambda ch: 60)) == "ref_ocr_diff"


def test_strong_agree_not_seg_defect_and_evict_recheck():
    strong = dict(char="八", ref="八", cands=[["八", 0.97]])
    assert R.classify(_cell(**strong, wide=True), _ctx()) != "seg_defect"
    assert R.classify(_cell(**strong, doubts=["seg_defect"]), _ctx()) != "seg_defect"
    assert R.classify(_cell(char="八", ref="八", cands=[["八", 0.9]], wide=True), _ctx()) == "seg_defect"
    r = R.classify(_cell(**strong, doubts=["evict_review"]), _ctx())
    assert r == "evict_recheck" and r not in R.final_reasons_set()


def test_symbol_cell_before_frag():
    c = _cell(char="口", ref=None, frag=True)
    assert R.classify(c, _ctx()) == "symbol_cell"


def test_no_ref_solo_not_lib_unrecognized():
    # 12-10 Sheldon 同意新增 R04：本页／列没配参校本的单证据格不再叫「库认不出」
    c = _cell(char="甲", ref=None, ref_by_design=True, cands=[["甲", 0.99]])
    assert R.classify(c, _ctx()) == "ref_none_solo" and "ref_none_solo" in R.final_reasons_set()
    assert R.detail_of("ref_none_solo", c, _ctx()) == "甲"
    hu = _cell(char="甲", ref=None, ref_by_design=True, doubts=["human_unbound"], evidence={"human_unbound": {"char": "乙"}})
    assert R.classify(hu, _ctx()) == "ruling_conflict"


def test_ref_ocr_kind_field():
    a = _cell(id="v:1:2:3", char="入", ref="人", ref_op="replace", cands=[["入", 0.8]])
    b = _cell(id="v:1:2:4", char="大", ref="天", ref_op="replace", cands=[["大", 0.8]])
    x = R.build_context([a, b])
    assert R.detail_of("ref_ocr_diff", a, x) == "人>入"
    assert R.kind_of("ref_ocr_diff", a, x) == "shift" and R.kind_of("ref_final_diff", a, x) == ""


def test_lib_missing_folds_codepoint_variant():
    own = {"黄": 0, "黃": 160, "闕": 0}
    x = R.build_context([], lib_own=lambda ch: own.get(ch, 0), are_variants=lambda a, b: {a, b} == {"黄", "黃"})
    c = _cell(char="黃", ref="黄", ref_op="replace", cands=[["黃", 0.8]], doubts=["lib_miss"])
    assert R.classify(c, x) not in ("lib_missing", "lib_sparse_dissent")
    assert R.kind_of("ref_ocr_diff", c, x) == "codepoint"
    z = _cell(char="闕", ref="闕", cands=[["闕", 0.8]], doubts=["lib_miss"])
    assert R.classify(z, x) == "lib_missing"


def test_square_placeholder_is_missing_ref():
    """□（Kanripo 阙字占位）同 〓：归 ref_lacuna，不落 lib_missing／near_form_guard／ref_final_diff（QTW 12-11 抽审，同 manager）。"""
    assert R.ref_missing("□")
    c = R.Cell(id="995ejelvk0:69:52:6:22", char="倐", ref="□", cands=[["倐", 0.967]], doubts=["lib_miss"])
    assert not c.has_ref
    assert R.classify(c, R.Context(lib_own=lambda ch: 0)) == "ref_lacuna"


def test_pending_reasons_v2_cv():
    c_agree = _cell(id="v:1:1:1", char=None, ref=None, ref_hint="𡘋", ocr_top="𡘋", ocr_prob=0.97)
    c_diff = _cell(id="v:2:1:2", char=None, ref=None, ref_hint="刊", ocr_top="刋", ocr_prob=0.91)
    c_noref_hi = _cell(id="v:3:1:3", char=None, ref=None, ocr_top="𠓆", ocr_prob=0.98)
    c_tall = _cell(id="v:4:1:4", char=None, ref=None, ocr_top="𠨶", ocr_prob=0.88, evidence={"decision_trace": {"reason": "hold:tall_box"}})
    c_seal = _cell(id="v:5:1:5", char="甲", ref="甲", evidence={"decision_trace": {"reason": "hold:seal_channel_guard"}})
    c_sym = _cell(id="v:6:1:6", char=None, ref=None, evidence={"decision_trace": {"reason": "hold:symbol_review"}})
    c_nf = _cell(id="v:7:1:7", char="甲", ref="甲", evidence={"decision_trace": {"reason": "hold:near_form_risk"}})
    c_ctx = _cell(id="v:8:1:8", char="甲", ref="甲", evidence={"decision_trace": {"reason": "hold:context_vs_ref"}})
    c_lm = _cell(id="v:9:1:9", char="甲", ref="乙", doubts=["lib_miss"], ocr_top="乙", ocr_prob=0.96)
    x = R.build_context([c_agree, c_diff, c_noref_hi, c_tall, c_seal, c_sym, c_nf, c_ctx, c_lm])
    assert [R.classify(c, x) for c in (c_agree, c_diff, c_noref_hi, c_tall, c_seal, c_sym, c_nf, c_ctx)] == [
        "ref_hint_ocr_agree", "ref_hint_ocr_diff", "no_ref_high_ocr", "hold_tall_box",
        "hold_seal_guard", "symbol_cell", "near_form_guard", "ref_final_diff",
    ]
    assert R.kind_of("ref_hint_ocr_agree", c_agree, x) == "ocr_high"
    assert R.kind_of("ref_hint_ocr_diff", c_diff, x) == "diff"
    assert R.kind_of("no_ref_high_ocr", c_noref_hi, x) == "ext_b"
    assert R.kind_of("hold_tall_box", c_tall, x) == "ext_b"
    assert R.kind_of("ref_final_diff", c_ctx, x) == "ctx_vs_ref"
    assert R.kind_of("lib_missing", c_lm, x) == "ocr_high"
    assert {"ref_hint_ocr_agree", "ref_hint_ocr_diff", "no_ref_high_ocr", "hold_tall_box", "hold_seal_guard", "hold_no_support"} <= R.final_reasons_set()

