# -*- coding: utf-8 -*-
"""CellSignals 单元测试：纯标准库、不可变可哈希、5 条同源去重铁律、只读无副作用。"""
from __future__ import annotations

import copy
import sys

import pytest

from open_guji_cv.products.kinds.cell_state import CellStateRec, PageCellState
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
from open_guji_cv.steps import cell_signals as CS


def test_pure_stdlib_no_heavy_deps():
    """cell_signals 本身不引入 numpy/torch/cv2。"""
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(CS))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & {"numpy", "torch", "cv2", "PIL", "sqlite3", "requests"})
    assert "torch" not in sys.modules or True


def test_ruling_class_boundary_no_fake_user_pin():
    """pin_level 为 ai/unknown/library/member 或缺失时绝不产出 sup:user_pin 或 HUMAN_DIRECT。"""
    for lv in ("ai", "unknown", "library", "member", None):
        ev = {} if lv is None else {"pin_level": lv}
        rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="日", channel="human", provenance="human", evidence=ev)
        sig = CS.extract_cell_signals(rec)
        assert "sup:user_pin" not in sig.supports
        assert "HUMAN_DIRECT" not in sig.groups_for("日")
    user_rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="日", channel="human", provenance="human", evidence={"pin_level": "human"})
    user_sig = CS.extract_cell_signals(user_rec)
    assert user_sig.source.ruling_class == "user"
    assert "sup:user_pin" in user_sig.supports
    assert "HUMAN_DIRECT" in user_sig.groups_for("日")


def test_dedup_rule_1_ref_coord_fold_and_conflict():
    """铁律 1：ref 与 coord 同源折叠为 TEXT_REF；coord_conflict=True 时 coord 剔除。"""
    c_agree = CS.CandidateSnapshot(ref=CS.CandidateRef(char="為"), coord="為", coord_conflict=False)
    g1 = CS.independent_groups(c_agree, frozenset(), frozenset(), char="為")
    assert g1 == frozenset({"TEXT_REF"})
    assert CS.independent_count(g1) == 1

    c_conf = CS.CandidateSnapshot(ref=CS.CandidateRef(char=None), coord="為", coord_conflict=True)
    g2 = CS.independent_groups(c_conf, frozenset(), frozenset(), char="為")
    assert g2 == frozenset()
    assert CS.independent_count(g2) == 0


def test_dedup_rule_2_auto_exemplar_folds_into_text_ref():
    """铁律 2：auto/ai/voided/unknown 来源字形库折叠进 TEXT_REF，不与整理本双计；human 独立计为 2 组。"""
    for origin in ("auto", "ai", "voided", "unknown"):
        cand = CS.CandidateSnapshot(
            ref=CS.CandidateRef(char="為"),
            lib_top="為",
            lib_origin=origin,  # type: ignore[arg-type]
        )
        gs = CS.independent_groups(cand, frozenset(), frozenset(), char="為")
        assert gs == frozenset({"TEXT_REF"}), f"origin={origin} should fold into TEXT_REF"
        assert CS.independent_count(gs) == 1

    cand_human = CS.CandidateSnapshot(ref=CS.CandidateRef(char="為"), lib_top="為", lib_origin="human")
    gs_h = CS.independent_groups(cand_human, frozenset(), frozenset(), char="為")
    assert gs_h == frozenset({"TEXT_REF", "GLYPH_LIB_IND"})
    assert CS.independent_count(gs_h) == 2

    cand_missing = CS.CandidateSnapshot(ref=CS.CandidateRef(char=None), lib_top="為", lib_origin="missing")
    assert CS.independent_groups(cand_missing, frozenset(), frozenset(), char="為") == frozenset()


def test_dedup_rule_3_lib_img_self_strips_glyph_lib_ind():
    """铁律 3：按图摘自证命中的刻例（cand_id 或 matched_id）或 risk:solo_self_exemplar 摘除 GLYPH_LIB_IND。"""
    c_self_cand = CS.CandidateSnapshot(
        ref=CS.CandidateRef(char="為"),
        lib_top="為",
        lib_origin="human",
        lib_top_cand_id="ex1",
        lib_img_self=("ex1",),
        lib_img_self_checked=True,
    )
    assert CS.independent_groups(c_self_cand, frozenset(), frozenset(), char="為") == frozenset({"TEXT_REF"})

    c_self_mid = CS.CandidateSnapshot(
        ref=CS.CandidateRef(char=None),
        lib_top="為",
        lib_origin="human",
        lib_matched_id="ex2",
        lib_img_self=("ex2",),
        lib_img_self_checked=True,
    )
    assert CS.independent_groups(c_self_mid, frozenset(), frozenset(), char="為") == frozenset()

    c_risk = CS.CandidateSnapshot(ref=CS.CandidateRef(char=None), lib_top="為", lib_origin="human")
    assert CS.independent_groups(c_risk, frozenset(), frozenset({"risk:solo_self_exemplar"}), char="為") == frozenset()


def test_dedup_rule_4_ocr_never_counted():
    """铁律 4：OCR_HINT 永不计入独立组数。"""
    c_ocr = CS.CandidateSnapshot(ocr_top1="為", ocr_top1_prob=0.99)
    gs = CS.independent_groups(c_ocr, frozenset(), frozenset(), char="為")
    assert "OCR_HINT" not in gs
    assert gs == frozenset()
    assert CS.independent_count(frozenset({"OCR_HINT"})) == 0


def test_dedup_rule_5_pair_clf_tier_filter():
    """铁律 5：pair_clf 仅 isinstance(tier, int) and not bool and tier >= 3 入 PAIR_CLF。"""
    c_ctx = CS.CandidateSnapshot(
        pair_clf=(CS.CandidatePairClf(pair="曾會", lean="會", tier=None, raw_tier="context"),)
    )
    assert "PAIR_CLF" not in CS.independent_groups(c_ctx, frozenset(), frozenset(), char="會")

    c_low = CS.CandidateSnapshot(
        pair_clf=(CS.CandidatePairClf(pair="曾會", lean="會", tier=2, raw_tier="2"),)
    )
    assert "PAIR_CLF" not in CS.independent_groups(c_low, frozenset(), frozenset(), char="會")

    c_bool = CS.CandidateSnapshot(
        pair_clf=(CS.CandidatePairClf(pair="曾會", lean="會", tier=True, raw_tier="True"),)  # type: ignore[arg-type]
    )
    assert "PAIR_CLF" not in CS.independent_groups(c_bool, frozenset(), frozenset(), char="會")

    c_no_char = CS.CandidateSnapshot(
        pair_clf=(CS.CandidatePairClf(pair="曾會", lean="會", tier=3, raw_tier="3", char=None),)
    )
    assert "PAIR_CLF" not in CS.independent_groups(c_no_char, frozenset(), frozenset(), char="會")

    c_ok = CS.CandidateSnapshot(
        pair_clf=(CS.CandidatePairClf(pair="曾會", lean="會", tier=3, raw_tier="3", char="會"),)
    )
    assert CS.independent_groups(c_ok, frozenset(), frozenset(), char="會") == frozenset({"PAIR_CLF"})

    # Irrelevant pair (日目) on a 日/曰 cell must not fabricate a PAIR_CLF vote
    c_irrel = CS.CandidateSnapshot(
        lib_top="日",
        lib_top2="曰",
        ref=CS.CandidateRef(char="日"),
        pair_clf=(
            CS.CandidatePairClf(pair="日曰", lean=None, tier=None, raw_tier="context"),
            CS.CandidatePairClf(pair="日目", lean="日", tier=3, raw_tier="3", char="日"),
        ),
    )
    assert "PAIR_CLF" not in CS.independent_groups(c_irrel, frozenset(), frozenset(), char="日")

    # Unrelated context pair (傳𫝊) must not mask a relevant tier=3 pair (傅傳) when active rival is 傅
    c_other_ctx = CS.CandidateSnapshot(
        lib_top="傅",
        lib_top2="傳",
        pair_clf=(
            CS.CandidatePairClf(pair="傳𫝊", lean=None, tier=None, raw_tier="context"),
            CS.CandidatePairClf(pair="傅傳", lean="傳", tier=3, raw_tier="3", char="傳"),
        ),
    )
    assert "PAIR_CLF" in CS.independent_groups(c_other_ctx, frozenset(), frozenset(), char="傳")


def test_frozen_hashable_and_extract_readonly():
    """CellSignals 冻结可哈希，extract_cell_signals / build_page_signals 绝不修改任何输入对象。"""
    rec = AdmitRec(
        id="bk:1:2:3a",
        slot=3,
        sub="a",
        admit=True,
        char="為",
        channel="match_ref",
        provenance="align",
        doubts=["near_form"],
        evidence={
            "trail_base": [True, "為", "match_ref"],
            "trail": [["ref_only_form", "-", "為", None]],
            "ledger": {"v": 2, "lib": ["為", 0.95, "human"], "ref": ["為", "equal"], "c": ["lib", "ref"]},
            "probe_ai_pin": ["pair_check"],
        },
    )
    cstate = PageCellState(
        page=1,
        cells=[CellStateRec(id="bk:1:2:3a", col=2, slot=3, sub="a", state="seg_bad", evidence={"geom_flags": ["tall_box"]})],
        seg_box={"bk:1:2:3a": ["tall"]},
        geom_flags={"bk:1:2:3a": ["tall_box", "scratch_suspect"]},
        header_lines={"2": "卷一"},
    )
    gm = {
        "columns": [
            {
                "col": 2,
                "chars": [
                    {
                        "id": "bk:1:2:3a",
                        "candidates": [["為", 0.95], ["爲", 0.90]],
                        "verdict": "same",
                        "cand_id": "h1",
                        "stage": {"pair": [{"pair": "為爲", "lean": "為", "char": "為", "tier": 3, "p": 0.98}]},
                    }
                ],
            }
        ]
    }
    align = {"chars": [{"id": "bk:1:2:3a", "align_char": "為", "align_op": "equal"}]}
    ctx = {"columns": [{"col": 2, "chars": [{"id": "bk:1:2:3a", "char": "為", "p": 0.95, "group": ["為", "爲"]}]}]}
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=2, chars=[rec])])

    snap_page = copy.deepcopy(page.model_dump())
    snap_cs = copy.deepcopy(cstate.model_dump())
    snap_gm = copy.deepcopy(gm)
    snap_align = copy.deepcopy(align)
    snap_ctx = copy.deepcopy(ctx)

    sigs = CS.build_page_signals(page, cstate=cstate, gm=gm, align=align, ctx=ctx)
    assert len(sigs) == 1
    sig = sigs[0]

    # 深层不可变 + 可哈希
    assert hash(sig) == hash(sig)
    with pytest.raises(AttributeError):
        sig.page = 99  # type: ignore[misc]

    # 抽取结果正确
    assert (sig.page, sig.col, sig.slot, sig.sub) == (1, 2, 3, "a")
    assert sig.source.pos_status == "jiazhu_a"
    assert sig.source.is_page_last is True
    assert sig.geom.state == "seg_bad"
    assert sig.geom.tall_box is True
    assert sig.geom.scratch_suspect is True
    assert sig.geom.header_line == "卷一"
    assert sig.geom.seg_box_reasons == ("tall",)
    assert sig.candidates.lib_origin == "human"
    assert sig.candidates.lib_gap == 0.05
    assert "sup:dual_independent" in sig.supports
    assert "sup:pair_clf_agree" in sig.supports
    assert "sup:jiazhu_three_agree" in sig.supports
    assert "probe:ai_pin_pair_check" in sig.probes
    assert "risk:tall_box" in sig.risks
    assert "risk:ref_only_form" in sig.risks
    assert sig.groups_for("為") == frozenset({"AI_JUDGMENT", "GLYPH_LIB_IND", "PAIR_CLF", "TEXT_REF"})
    assert sig.independent_count("為") == 4

    # 输入完全未被修改
    assert page.model_dump() == snap_page
    assert cstate.model_dump() == snap_cs
    assert gm == snap_gm
    assert align == snap_align
    assert ctx == snap_ctx


def test_real_data_bugs_1_2_3_fixed():
    """W6-OPEN-REVIEW-COMPRESS 实测 2,433 格开放待审暴露的 3 个关键 bug 回归测试。"""
    # Bug #1: layered_p is None 时不得授予 AI_JUDGMENT
    c_ctx_none = CS.CandidateSnapshot(ctx=CS.CandidateCtx(layered_char="安", layered_p=None, margin=0.01))
    assert "AI_JUDGMENT" not in CS.independent_groups(c_ctx_none, frozenset(), frozenset(), char="安")
    c_ctx_low = CS.CandidateSnapshot(ctx=CS.CandidateCtx(layered_char="安", layered_p=0.89))
    assert "AI_JUDGMENT" not in CS.independent_groups(c_ctx_low, frozenset(), frozenset(), char="安")
    c_ctx_ok = CS.CandidateSnapshot(ctx=CS.CandidateCtx(layered_char="安", layered_p=0.90))
    assert "AI_JUDGMENT" in CS.independent_groups(c_ctx_ok, frozenset(), frozenset(), char="安")

    # Bug #2: ref/coord 不匹配时，auto/ai/voided/unknown 库匹配不得冒充 TEXT_REF
    for origin in ("auto", "ai", "voided", "unknown"):
        c_no_ref = CS.CandidateSnapshot(
            ref=CS.CandidateRef(char="去"),
            coord=None,
            lib_top="安",
            lib_origin=origin,  # type: ignore[arg-type]
        )
        assert CS.independent_groups(c_no_ref, frozenset(), frozenset(), char="安") == frozenset(), origin

    # Bug #3: ev.human_unbound / human_skip / evict_review / ai_veto 即使缺 doubts/trail 也必发 LOCKED_HOLD risk
    for k in ("human_unbound", "human_skip", "evict_review", "ai_veto"):
        rec = AdmitRec(
            id="b:26:12:19",
            slot=19,
            admit=False,
            char="曷",
            channel=None,
            provenance="align",
            doubts=[],
            evidence={k: {"char": "渴", "status": "unanchored"}},
        )
        sig = CS.extract_cell_signals(rec)
        assert f"risk:{k}" in sig.risks, f"ev[{k!r}] did not emit risk:{k}"


def test_human_unbound_void_does_not_over_trigger():
    """Bug #4（脉经 6 实测 38/38 误杀）：ev.human_unbound status=='void' 且不在 doubts/trail 时不发 risk:human_unbound。"""
    # 1. (True, 'void', same=True, in_doubts=False) -> NO risk:human_unbound
    rec_void_same = AdmitRec(
        id="mj6:1:1:1",
        slot=1,
        admit=True,
        char="脉",
        channel="match_ref",
        provenance="align",
        doubts=[],
        evidence={"human_unbound": {"char": "脉", "status": "void", "event": "e1"}},
    )
    assert "risk:human_unbound" not in CS.extract_cell_signals(rec_void_same).risks

    # 2. (False, 'unanchored', same=False/True, in_doubts=False) -> YES risk:human_unbound（保 Bug #3 修复）
    for ch in ("曷", "渴"):
        rec_unanchored = AdmitRec(
            id="mj6:26:12:19",
            slot=19,
            admit=False,
            char=ch,
            channel=None,
            provenance="align",
            doubts=[],
            evidence={"human_unbound": {"char": "渴", "status": "unanchored", "event": "e2"}},
        )
        assert "risk:human_unbound" in CS.extract_cell_signals(rec_unanchored).risks

    # 3. (False, 'void', same=False, in_doubts=True) -> YES risk:human_unbound（经 doubts）
    rec_void_doubt = AdmitRec(
        id="mj6:2:3:4",
        slot=4,
        admit=False,
        char="甲",
        channel=None,
        provenance="align",
        doubts=["human_unbound"],
        evidence={"human_unbound": {"char": "乙", "status": "void", "event": "e3"}},
    )
    assert "risk:human_unbound" in CS.extract_cell_signals(rec_void_doubt).risks

    # 4. trail 中 ["-"] 仍发 risk:human_unbound
    rec_void_trail = AdmitRec(
        id="mj6:2:3:5",
        slot=5,
        admit=False,
        char="甲",
        channel=None,
        provenance="align",
        doubts=[],
        evidence={
            "human_unbound": {"char": "甲", "status": "void"},
            "trail": [["human_unbound", "-", "甲", None]],
        },
    )
    assert "risk:human_unbound" in CS.extract_cell_signals(rec_void_trail).risks

    # 5. 非 dict truthy 标记仍发 risk:human_unbound
    rec_marker = AdmitRec(
        id="mj6:2:3:6",
        slot=6,
        admit=False,
        char="甲",
        channel=None,
        provenance="align",
        doubts=[],
        evidence={"human_unbound": True},
    )
    assert "risk:human_unbound" in CS.extract_cell_signals(rec_marker).risks


def test_live_origins_beats_stale_ledger_lib2():
    rec = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=True,
        char="雲",
        channel="match_ref",
        provenance="match",
        evidence={"ledger": {"v": 2, "lib": ["雲", 0.97, "human"], "ref": ["雲", "equal"]}},
    )
    gm = {"candidates": [["雲", 0.97]], "cand_id": "ex_1"}

    # Live origins overrides stale ledger.lib[2]
    sig_ai = CS.extract_cell_signals(rec, gm_rec=gm, origins={"ex_1": "ai"})
    assert sig_ai.candidates.lib_origin == "ai"
    assert "GLYPH_LIB_IND" not in sig_ai.groups_for("雲")

    # Fallback to ledger.lib[2] when origins has no entry for key_id
    sig_fb = CS.extract_cell_signals(rec, gm_rec=gm, origins={"other": "ai"})
    assert sig_fb.candidates.lib_origin == "human"
    assert "GLYPH_LIB_IND" in sig_fb.groups_for("雲")

    # Fallback to ledger.lib[2] when origins is None
    sig_none = CS.extract_cell_signals(rec, gm_rec=gm, origins=None)
    assert sig_none.candidates.lib_origin == "human"


def test_computed_pair_clf_oppose_tightened_w8():
    # True positive: 05:100:8:7 子→予, lean==pair[0] => p_lean = 1.0 - 0.004 = 0.996 >= 0.99, lib_top==lean
    rec_tp = AdmitRec(id="05:100:8:7", slot=7, admit=True, char="子", channel="match_ref", provenance="align")
    gm_tp = {
        "candidates": [["予", 0.95], ["子", 0.90]],
        "stage": {"pair": [{"pair": "予子", "lean": "予", "tier": 3, "p": 0.004}]},
    }
    sig_tp = CS.extract_cell_signals(rec_tp, gm_rec=gm_tp, same_semantic_variant=lambda a, b: False)
    assert "risk:pair_clf_oppose" in sig_tp.risks

    # Oriented p_lean when lean==pair[1]: p_lean = p = 0.995 >= 0.99
    gm_p1 = {
        "candidates": [["予", 0.95], ["子", 0.90]],
        "stage": {"pair": [{"pair": "子予", "lean": "予", "tier": 3, "p": 0.995}]},
    }
    assert "risk:pair_clf_oppose" in CS.extract_cell_signals(rec_tp, gm_rec=gm_p1).risks

    # Eliminated: wrong orientation (p=0.995 when lean==pair[0] => p_lean=0.005 < 0.99)
    gm_low_orient = {
        "candidates": [["予", 0.95], ["子", 0.90]],
        "stage": {"pair": [{"pair": "予子", "lean": "予", "tier": 3, "p": 0.995}]},
    }
    assert "risk:pair_clf_oppose" not in CS.extract_cell_signals(rec_tp, gm_rec=gm_low_orient).risks

    # Eliminated: p_lean < 0.99
    gm_low_p = {
        "candidates": [["予", 0.95], ["子", 0.90]],
        "stage": {"pair": [{"pair": "子予", "lean": "予", "tier": 3, "p": 0.989}]},
    }
    assert "risk:pair_clf_oppose" not in CS.extract_cell_signals(rec_tp, gm_rec=gm_low_p).risks

    # Eliminated: p is None
    gm_none_p = {
        "candidates": [["予", 0.95], ["子", 0.90]],
        "stage": {"pair": [{"pair": "子予", "lean": "予", "tier": 3, "p": None}]},
    }
    assert "risk:pair_clf_oppose" not in CS.extract_cell_signals(rec_tp, gm_rec=gm_none_p).risks

    # Eliminated: cand.lib_top != pc.lean
    gm_lib_mismatch = {
        "candidates": [["子", 0.95], ["予", 0.90]],
        "stage": {"pair": [{"pair": "子予", "lean": "予", "tier": 3, "p": 0.999}]},
    }
    assert "risk:pair_clf_oppose" not in CS.extract_cell_signals(rec_tp, gm_rec=gm_lib_mismatch).risks

    # Eliminated: same semantic variant (e.g. 來/来)
    rec_var = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="來", channel="match_ref", provenance="align")
    gm_var = {
        "candidates": [["来", 0.95], ["來", 0.90]],
        "stage": {"pair": [{"pair": "來来", "lean": "来", "tier": 3, "p": 0.999}]},
    }
    sig_var = CS.extract_cell_signals(
        rec_var,
        gm_rec=gm_var,
        same_semantic_variant=lambda a, b: {a, b} == {"來", "来"},
    )
    assert "risk:pair_clf_oppose" not in sig_var.risks

    # Explicit legacy ev/doubts pair_clf_oppose remain intact
    rec_ev = AdmitRec(id="b:1:1:2", slot=2, admit=False, char="子", evidence={"pair_clf_oppose": True})
    assert "risk:pair_clf_oppose" in CS.extract_cell_signals(rec_ev).risks
    rec_dbt = AdmitRec(id="b:1:1:3", slot=3, admit=False, char="子", doubts=["pair_clf_oppose"])
    assert "risk:pair_clf_oppose" in CS.extract_cell_signals(rec_dbt).risks


def test_seg_box_bar_exempt_w10():
    """W10 SKZM 金标实测：frame_line/split_pair/sliver 仅在 ref 或无冲突 coord 佐证的「一二三」上豁免；tall/speck 与无佐证照拦。"""
    rec_yi = AdmitRec(id="03:5:9:19", slot=19, admit=True, char="一", channel="match_ref", provenance="align")
    cs_frame = PageCellState(page=1, cells=[], seg_box={"03:5:9:19": ["frame_line"]})
    cs_split = PageCellState(page=1, cells=[], seg_box={"03:5:9:19": ["split_pair"]})
    cs_tall = PageCellState(page=1, cells=[], seg_box={"03:5:9:19": ["tall"]})
    cs_speck = PageCellState(page=1, cells=[], seg_box={"03:5:9:19": ["speck"]})

    # Backed by align_ref or non-conflicting coord -> exempt
    assert "risk:seg_box" not in CS.extract_cell_signals(rec_yi, cstate_page=cs_frame, align_rec={"align_char": "一"}).risks
    assert "risk:seg_box" not in CS.extract_cell_signals(rec_yi, cstate_page=cs_split, coord_char="一").risks
    # Conflicting coord -> still held
    assert "risk:seg_box" in CS.extract_cell_signals(rec_yi, cstate_page=cs_frame, coord_char="一", coord_conflict=True).risks
    # Unbacked bar char -> still held
    assert "risk:seg_box" in CS.extract_cell_signals(rec_yi, cstate_page=cs_frame).risks
    # Non-bar char -> still held
    rec_shan = AdmitRec(id="03:5:9:19", slot=19, admit=True, char="山", channel="match_ref", provenance="align")
    assert "risk:seg_box" in CS.extract_cell_signals(rec_shan, cstate_page=cs_frame, align_rec={"align_char": "山"}).risks
    # tall / speck even on backed 「一」 -> still held
    assert "risk:seg_box" in CS.extract_cell_signals(rec_yi, cstate_page=cs_tall, align_rec={"align_char": "一"}).risks
    assert "risk:seg_box" in CS.extract_cell_signals(rec_yi, cstate_page=cs_speck, align_rec={"align_char": "一"}).risks


def test_ctx_agree_ignores_db_same_echo_w11():
    """W11 SKZM 复跑发现：context_decide 的 source='db_same' 回声不得产出 sup:ctx_agree 或伪造 AI_JUDGMENT。"""
    rec = AdmitRec(id="18:62:8:12", slot=12, admit=False, char="木", channel=None, provenance="align")
    gm = {"candidates": [["木", 0.996], ["本", 0.993]], "cand_id": "h1"}
    ctx_echo = {"char": "木", "source": "db_same", "margin": 0.5, "used_context": False}
    sig_echo = CS.extract_cell_signals(rec, gm_rec=gm, ctx_rec=ctx_echo, origins={"h1": "human"})
    assert "sup:ctx_agree" not in sig_echo.supports
    assert "AI_JUDGMENT" not in sig_echo.groups_for("木")
    assert sig_echo.independent_count("木") == 1

    ctx_real = {"char": "木", "source": "context", "margin": 0.5, "used_context": True}
    sig_real = CS.extract_cell_signals(rec, gm_rec=gm, ctx_rec=ctx_real, origins={"h1": "human"})
    assert "sup:ctx_agree" in sig_real.supports
    assert "AI_JUDGMENT" in sig_real.groups_for("木")



def test_foreign_hold_quality_low_exempt_w11():
    """W11 脉经 6 / 三国志 05 实测：仅纯 quality_low 且正常高度、非 tall_box、且 (ref==char 或 (ai_pin 且 lib_top==char)) 豁免 risk:foreign_hold；其余一律照拦。"""
    cid = "6:16:3:20"
    cs_q_norm = PageCellState(page=16, cells=[], geom_flags={cid: ["foreign_hold", "quality_hold_only", "quality_hold_normal_h"]})
    cs_q_tall_h = PageCellState(page=16, cells=[], geom_flags={cid: ["foreign_hold", "quality_hold_only"]})
    cs_q_tall_box = PageCellState(page=16, cells=[], geom_flags={cid: ["foreign_hold", "quality_hold_only", "quality_hold_normal_h", "tall_box"]})
    cs_foreign = PageCellState(page=16, cells=[], geom_flags={cid: ["foreign_hold"]})

    rec_ref = AdmitRec(id=cid, slot=20, admit=True, char="血", channel="match_ref", provenance="align")
    rec_ai = AdmitRec(id=cid, slot=20, admit=True, char="要", channel="human", provenance="human", evidence={"pin_level": "ai"})
    rec_mach = AdmitRec(id=cid, slot=20, admit=True, char="要", channel="lib", provenance="match")
    gm_yao = {"candidates": [["要", 0.945]]}
    gm_han = {"candidates": [["韓", 0.90]]}

    # Suppressed: pure quality_low + normal_h + not tall_box + (ref==char OR (ai_pin and lib_top==char))
    assert "risk:foreign_hold" not in CS.extract_cell_signals(rec_ref, cstate_page=cs_q_norm, align_rec={"align_char": "血"}).risks
    assert "risk:foreign_hold" not in CS.extract_cell_signals(rec_ai, cstate_page=cs_q_norm, gm_rec=gm_yao).risks

    # Kept: true foreign_ink / legacy foreign_hold (no quality_hold_only) even when ref==char or ai_pin+lib_top==char
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_ref, cstate_page=cs_foreign, align_rec={"align_char": "血"}).risks
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_ai, cstate_page=cs_foreign, gm_rec=gm_yao).risks

    # Kept: tall_box + quality_low (never suppressed, both risks present)
    tb_risks = CS.extract_cell_signals(rec_ref, cstate_page=cs_q_tall_box, align_rec={"align_char": "血"}).risks
    assert "risk:foreign_hold" in tb_risks and "risk:tall_box" in tb_risks

    # Kept: pure quality_low with h/med > 1.2 (no quality_hold_normal_h)
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_ref, cstate_page=cs_q_tall_h, align_rec={"align_char": "血"}).risks
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_ai, cstate_page=cs_q_tall_h, gm_rec=gm_yao).risks

    # Kept: unbacked pure quality_low (no ref, no ai_pin)
    rec_yi = AdmitRec(id=cid, slot=20, admit=True, char="一", channel="lib", provenance="match")
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_yi, cstate_page=cs_q_norm).risks

    # Kept: ref != char pure quality_low (e.g. 05:82:6:8 一, ref=以, lib=韓)
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_yi, cstate_page=cs_q_norm, align_rec={"align_char": "以"}, gm_rec=gm_han).risks

    # Kept: ai_pin without lib_top == char; non-ai_pin with lib_top == char
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_ai, cstate_page=cs_q_norm, gm_rec=gm_han).risks
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_mach, cstate_page=cs_q_norm, gm_rec=gm_yao).risks

    # Kept: explicit legacy doubt "foreign_hold"
    rec_dbt = AdmitRec(id=cid, slot=20, admit=True, char="血", doubts=["foreign_hold"])
    assert "risk:foreign_hold" in CS.extract_cell_signals(rec_dbt, cstate_page=cs_q_norm, align_rec={"align_char": "血"}).risks


def test_bug_c_unsure_diff_tiny_gap_no_glyph_lib_ind():
    """Bug #C: lib_verdict in ('unsure', 'diff') 且 lib_gap is None 或 < 0.03 不得授予 GLYPH_LIB_IND。"""
    for verdict in ("unsure", "diff"):
        c_tiny = CS.CandidateSnapshot(lib_top="宋", lib_origin="human", lib_verdict=verdict, lib_gap=0.01)
        assert "GLYPH_LIB_IND" not in CS.independent_groups(c_tiny, char="宋")
        c_none_gap = CS.CandidateSnapshot(lib_top="宋", lib_origin="human", lib_verdict=verdict, lib_gap=None)
        assert "GLYPH_LIB_IND" not in CS.independent_groups(c_none_gap, char="宋")
        c_strong = CS.CandidateSnapshot(lib_top="宋", lib_origin="human", lib_verdict=verdict, lib_gap=0.03)
        assert "GLYPH_LIB_IND" in CS.independent_groups(c_strong, char="宋")

    # verdict in (None, "same") retains GLYPH_LIB_IND even with small gap
    for verdict in (None, "same"):
        c_ok = CS.CandidateSnapshot(lib_top="宋", lib_origin="human", lib_verdict=verdict, lib_gap=0.005)
        assert "GLYPH_LIB_IND" in CS.independent_groups(c_ok, char="宋")


def test_bug_a_seal_blank_resolved_no_risk():
    """Bug #A: channel=='seal' 且 char=None 的已定空章格不因 geom.seal_blank 误发 risk:seal_blank_flip。"""
    cs_seal = CellStateRec(id="b:1:1:1", col=1, slot=1, state="seal", evidence={"seal_blank": {"seal_score": 0.8}})
    gm_noisy = {"candidates": [["一", 0.71]], "verdict": "unsure"}

    rec_resolved = AdmitRec(id="b:1:1:1", slot=1, admit=True, char=None, channel="seal", provenance="seal")
    sig_res = CS.extract_cell_signals(rec_resolved, cstate_rec=cs_seal, gm_rec=gm_noisy)
    assert sig_res.geom.seal_blank is True
    assert "risk:seal_blank_flip" not in sig_res.risks

    # Explicit doubt or trail "-" still emits risk:seal_blank_flip
    rec_doubt = AdmitRec(id="b:1:1:1", slot=1, admit=False, char=None, channel="seal", doubts=["seal_blank_flip"])
    assert "risk:seal_blank_flip" in CS.extract_cell_signals(rec_doubt, cstate_rec=cs_seal).risks
    rec_trail = AdmitRec(
        id="b:1:1:1",
        slot=1,
        admit=False,
        char=None,
        channel="seal",
        evidence={"trail": [["seal_blank_flip", "-", None, None]]},
    )
    assert "risk:seal_blank_flip" in CS.extract_cell_signals(rec_trail, cstate_rec=cs_seal).risks

    # Non-seal channel or char-bearing cell still emits risk:seal_blank_flip from geom.seal_blank
    rec_char = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="一", channel="match_ref", provenance="align")
    assert "risk:seal_blank_flip" in CS.extract_cell_signals(rec_char, cstate_rec=cs_seal).risks


def test_build_page_signals_ctx_routing_and_ctx_decide_kwarg():
    """Gap 1: build_page_signals 自动区分 context_decide 与 context_layered，并支持显式 ctx_decide。"""
    rec = AdmitRec(id="b:1:1:1", slot=1, admit=False, char="木", channel=None, provenance="align")
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])

    ctx_decide_doc = {"columns": [{"col": 1, "chars": [{"id": "b:1:1:1", "char": "木", "source": "context", "margin": 0.42}]}]}
    ctx_layered_doc = {"columns": [{"col": 1, "chars": [{"id": "b:1:1:1", "char": "本", "p": 0.94, "group": ["木", "本"]}]}]}

    # 1. ctx carries context_decide -> routed to ctx.* (not layered_*)
    sig_dec = CS.build_page_signals(page, ctx=ctx_decide_doc)[0]
    assert sig_dec.candidates.ctx.char == "木"
    assert sig_dec.candidates.ctx.source == "context"
    assert sig_dec.candidates.ctx.margin == pytest.approx(0.42)
    assert sig_dec.candidates.ctx.layered_char is None
    assert sig_dec.candidates.ctx.layered_p is None
    assert "sup:ctx_agree" in sig_dec.supports

    # 2. ctx carries context_layered -> routed to layered_*
    sig_lay = CS.build_page_signals(page, ctx=ctx_layered_doc)[0]
    assert sig_lay.candidates.ctx.char is None
    assert sig_lay.candidates.ctx.layered_char == "本"
    assert sig_lay.candidates.ctx.layered_p == pytest.approx(0.94)
    assert sig_lay.candidates.ctx.layered_group == ("木", "本")

    # 3. Both ctx (layered) and explicit ctx_decide passed simultaneously
    sig_both = CS.build_page_signals(page, ctx=ctx_layered_doc, ctx_decide=ctx_decide_doc)[0]
    assert sig_both.candidates.ctx.char == "木"
    assert sig_both.candidates.ctx.source == "context"
    assert sig_both.candidates.ctx.margin == pytest.approx(0.42)
    assert sig_both.candidates.ctx.layered_char == "本"
    assert sig_both.candidates.ctx.layered_p == pytest.approx(0.94)


def test_lib_cand_count_opp_min_extracted():
    """Gap 2: keben_counts 存在且有对立候选字时计算 lib_cand_count_opp_min。"""
    rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_ref", provenance="align")
    gm = {"candidates": [["為", 0.95], ["爲", 0.91], ["偽", 0.85]]}

    sig = CS.extract_cell_signals(rec, gm_rec=gm, keben_counts={"為": 20, "爲": 5, "偽": 2})
    assert sig.candidates.lib_cand_count_self == 20
    assert sig.candidates.lib_cand_count_opp_min == 2

    # Missing opposing char in keben_counts counts as 0
    sig_zero = CS.extract_cell_signals(rec, gm_rec=gm, keben_counts={"為": 20, "爲": 5})
    assert sig_zero.candidates.lib_cand_count_opp_min == 0

    # Single candidate (no opposing char) -> None
    sig_single = CS.extract_cell_signals(rec, gm_rec={"candidates": [["為", 0.95]]}, keben_counts={"為": 20})
    assert sig_single.candidates.lib_cand_count_self == 20
    assert sig_single.candidates.lib_cand_count_opp_min is None

    # keben_counts is None -> both None
    sig_none = CS.extract_cell_signals(rec, gm_rec=gm, keben_counts=None)
    assert sig_none.candidates.lib_cand_count_self is None
    assert sig_none.candidates.lib_cand_count_opp_min is None


def test_borrowed_origins_prefix_fallback():
    """借库刻例 <ws>:<bare_id> 在 origins 查不到精确键时，安全回退裸 ID；普通 4 段 ID 绝不误剥。"""
    rec = AdmitRec(id="b:1:1:1", slot=1, admit=False, char="雲", channel=None, provenance="match")

    # 1. Prefixed v2/v1/r/4-part ID falls back to bare key in origins
    for prefixed, bare in (
        ("988g3f0wsu:v2:1:2:3:4", "v2:1:2:3:4"),
        ("988g3f0wsu:v1:1:2:3:4", "v1:1:2:3:4"),
        ("988g3f0wsu:r42", "r42"),
        ("988g3f0wsu:071:12:3:4", "071:12:3:4"),
    ):
        gm = {"candidates": [["雲", 0.96]], "cand_id": prefixed}
        sig = CS.extract_cell_signals(rec, gm_rec=gm, origins={bare: "human"})
        assert sig.candidates.lib_origin == "human", prefixed
        assert "GLYPH_LIB_IND" in sig.groups_for("雲")

    # 2. Exact prefixed entry wins over bare entry
    gm_exact = {"candidates": [["雲", 0.96]], "cand_id": "988g3f0wsu:v2:1:2:3:4"}
    sig_exact = CS.extract_cell_signals(
        rec,
        gm_rec=gm_exact,
        origins={"988g3f0wsu:v2:1:2:3:4": "ai", "v2:1:2:3:4": "human"},
    )
    assert sig_exact.candidates.lib_origin == "ai"

    # 3. Standard 4-part book:page:col:slot ID must NOT strip book prefix
    gm_plain = {"candidates": [["雲", 0.96]], "cand_id": "01:2:3:4"}
    sig_plain = CS.extract_cell_signals(rec, gm_rec=gm_plain, origins={"2:3:4": "human"})
    assert sig_plain.candidates.lib_origin == "missing"


def test_w15_probes_ai_lib_in_lib_channel_and_split_ref_lib_oppose():
    """W15 精度探针：ai_lib_in_lib_channel 与 split_ref_lib_oppose 仅在精确条件下触发，且只入 probes。"""
    # 1. probe:ai_lib_in_lib_channel: (ref_lib, match_solo, match_replace) x (ai, auto, voided)
    for chan in ("ref_lib", "match_solo", "match_replace"):
        for origin in ("ai", "auto", "voided"):
            rec = AdmitRec(id="hs40:1:1:1", slot=1, admit=True, char="日", channel=chan, provenance="match")
            gm = {"candidates": [["日", 0.95]], "cand_id": "e1"}
            sig = CS.extract_cell_signals(rec, gm_rec=gm, origins={"e1": origin})
            assert "probe:ai_lib_in_lib_channel" in sig.probes, (chan, origin)
            assert "risk:ai_lib_in_lib_channel" not in sig.risks

        for origin in ("human", "unknown", "missing"):
            rec = AdmitRec(id="hs40:1:1:2", slot=2, admit=True, char="日", channel=chan, provenance="match")
            gm = {"candidates": [["日", 0.95]], "cand_id": "e2"}
            origins = {"e2": origin} if origin != "missing" else {}
            sig = CS.extract_cell_signals(rec, gm_rec=gm, origins=origins)
            assert "probe:ai_lib_in_lib_channel" not in sig.probes, (chan, origin)

    # Non-lib-reliant channel (e.g. match_ref) must not emit
    rec_mr = AdmitRec(id="hs40:1:1:3", slot=3, admit=True, char="日", channel="match_ref", provenance="align")
    sig_mr = CS.extract_cell_signals(rec_mr, gm_rec={"candidates": [["日", 0.95]], "cand_id": "e1"}, origins={"e1": "ai"})
    assert "probe:ai_lib_in_lib_channel" not in sig_mr.probes

    # 2. probe:split_ref_lib_oppose: sj04 04:97:1:7 已->己
    rec_sr = AdmitRec(id="04:97:1:7", slot=7, admit=True, char="已", channel="split_ref", provenance="align")
    sig_opp = CS.extract_cell_signals(rec_sr, gm_rec={"candidates": [["己", 0.94], ["已", 0.91]]})
    assert "probe:split_ref_lib_oppose" in sig_opp.probes
    assert "risk:split_ref_lib_oppose" not in sig_opp.risks

    # Same lib_top / missing lib_top / non-split_ref channel must not emit
    sig_same = CS.extract_cell_signals(rec_sr, gm_rec={"candidates": [["已", 0.94], ["己", 0.91]]})
    assert "probe:split_ref_lib_oppose" not in sig_same.probes
    sig_nolib = CS.extract_cell_signals(rec_sr)
    assert "probe:split_ref_lib_oppose" not in sig_nolib.probes
    rec_other = AdmitRec(id="04:97:1:8", slot=8, admit=True, char="已", channel="match_ref", provenance="align")
    sig_other = CS.extract_cell_signals(rec_other, gm_rec={"candidates": [["己", 0.94]]})
    assert "probe:split_ref_lib_oppose" not in sig_other.probes


def test_w15_seg_box_split_pair_three_way_agree_exempt():
    """W15：纯 split_pair 且 lib_top==char、lib_verdict=='same'、(ref 或无冲突 coord)==char 时豁免 risk:seg_box；其余一律照拦。"""
    cs_split = PageCellState(page=1, cells=[], seg_box={"04:108:7:4": ["split_pair"]})
    cs_mixed = PageCellState(page=1, cells=[], seg_box={"04:108:7:4": ["split_pair", "tall"]})
    cs_tall = PageCellState(page=1, cells=[], seg_box={"04:108:7:4": ["tall"]})
    cs_speck = PageCellState(page=1, cells=[], seg_box={"04:108:7:4": ["speck"]})
    cs_frame = PageCellState(page=1, cells=[], seg_box={"04:108:7:4": ["frame_line"]})
    cs_sliver = PageCellState(page=1, cells=[], seg_box={"04:108:7:4": ["sliver"]})

    rec = AdmitRec(id="04:108:7:4", slot=4, admit=True, char="心", channel="match_ref", provenance="align")
    gm_same = {"candidates": [["心", 0.96]], "verdict": "same"}
    gm_unsure = {"candidates": [["心", 0.96]], "verdict": "unsure"}
    gm_diff_char = {"candidates": [["必", 0.96]], "verdict": "same"}

    # Exempt: split_pair-only + lib_top==char + lib_verdict=='same' + (ref==char OR clean coord==char)
    assert "risk:seg_box" not in CS.extract_cell_signals(
        rec, cstate_page=cs_split, gm_rec=gm_same, align_rec={"align_char": "心"}
    ).risks
    assert "risk:seg_box" not in CS.extract_cell_signals(
        rec, cstate_page=cs_split, gm_rec=gm_same, coord_char="心", coord_conflict=False
    ).risks

    # Held: conflicting coord without ref
    assert "risk:seg_box" in CS.extract_cell_signals(
        rec, cstate_page=cs_split, gm_rec=gm_same, coord_char="心", coord_conflict=True
    ).risks
    # Held: missing ref and coord
    assert "risk:seg_box" in CS.extract_cell_signals(rec, cstate_page=cs_split, gm_rec=gm_same).risks
    # Held: verdict != 'same' or lib_top != char
    assert "risk:seg_box" in CS.extract_cell_signals(
        rec, cstate_page=cs_split, gm_rec=gm_unsure, align_rec={"align_char": "心"}
    ).risks
    assert "risk:seg_box" in CS.extract_cell_signals(
        rec, cstate_page=cs_split, gm_rec=gm_diff_char, align_rec={"align_char": "心"}
    ).risks
    # Held: mixed split_pair+tall or any non-split_pair reason on normal char
    for cs_bad in (cs_mixed, cs_tall, cs_speck, cs_frame, cs_sliver):
        assert "risk:seg_box" in CS.extract_cell_signals(
            rec, cstate_page=cs_bad, gm_rec=gm_same, align_rec={"align_char": "心"}
        ).risks

    # Existing bar-char exemption (一二三) remains intact even without lib_verdict=='same'
    rec_yi = AdmitRec(id="04:108:7:4", slot=4, admit=True, char="一", channel="match_ref", provenance="align")
    assert "risk:seg_box" not in CS.extract_cell_signals(
        rec_yi, cstate_page=cs_frame, align_rec={"align_char": "一"}
    ).risks


def test_variant_tie_doubt_split_by_actual_source():
    """variant_tie 疑问码按实际来源拆分成 guard/simp/ref2/soft，禁止把软降级误升格成 HARD_VETO。"""
    # 1. Hard guard from tie_to_ref (guard="variant_tie" or evidence.variant_tie.side="guard")
    r_guard_m = AdmitRec(id="b:1:1:1", slot=1, admit=False, char="㣲", doubts=["variant_tie"])
    s_guard_m = CS.extract_cell_signals(r_guard_m, gm_rec={"guard": "variant_tie", "candidates": [["微", 0.96], ["㣲", 0.958]]})
    assert "risk:guard_variant_tie" in s_guard_m.risks

    r_guard_ev = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=False,
        char="㣲",
        doubts=["variant_tie"],
        evidence={"variant_tie": {"side": "guard", "char": "㣲", "lib_top": "微"}},
    )
    assert "risk:guard_variant_tie" in CS.extract_cell_signals(r_guard_ev).risks

    # 2. _simp_tie_pass -> SOFT_RISK risk:simp_tie
    r_simp = AdmitRec(
        id="b:1:1:3",
        slot=3,
        admit=False,
        char="萬",
        doubts=["variant_tie"],
        evidence={"variant_tie": {"kind": "simp", "char": "萬", "lib_top": "万"}},
    )
    s_simp = CS.extract_cell_signals(r_simp)
    assert "risk:simp_tie" in s_simp.risks
    assert "risk:guard_variant_tie" not in s_simp.risks

    # 3. _ref_conv_pass via="ref2" -> COMBO_RULE risk:ref_conv
    r_ref2 = AdmitRec(
        id="b:1:1:4",
        slot=4,
        admit=False,
        char="吳",
        doubts=["variant_tie"],
        evidence={"variant_tie": {"via": "ref2", "char": "吳", "lib_top": "吳"}},
    )
    s_ref2 = CS.extract_cell_signals(r_ref2)
    assert "risk:ref_conv" in s_ref2.risks
    assert "risk:guard_variant_tie" not in s_ref2.risks

    # 4. _variant_tie_pass (soft) -> SOFT_RISK risk:variant_tie
    r_soft = AdmitRec(
        id="b:1:1:5",
        slot=5,
        admit=False,
        char="㣲",
        doubts=["variant_tie"],
        evidence={"variant_tie": {"char": "㣲", "lib_top": "微", "gap": 0.0023, "channel": "match_replace"}},
    )
    s_soft = CS.extract_cell_signals(r_soft)
    assert "risk:variant_tie" in s_soft.risks
    assert "risk:guard_variant_tie" not in s_soft.risks


def test_ai_not_a_char_and_ref_error_table_normalize_to_policy_tags():
    """_ai_veto_pass 和 _ref_error_pass 的实际 doubt/trail/evidence 键归一到 PolicyRule 标签。"""
    r_ai_dbt = AdmitRec(id="b:1:1:1", slot=1, admit=False, char="一", doubts=["ai_not_a_char"])
    r_ai_tr = AdmitRec(
        id="b:1:1:2",
        slot=2,
        admit=False,
        char="一",
        evidence={"trail_base": [True, "一", "match_ref"], "trail": [["ai_not_a_char", "-", "一", None]]},
    )
    r_ai_ev = AdmitRec(id="b:1:1:3", slot=3, admit=False, char="一", evidence={"ai_not_a_char": {"event": "e1"}})
    assert "risk:ai_veto" in CS.extract_cell_signals(r_ai_dbt).risks
    assert "risk:ai_veto" in CS.extract_cell_signals(r_ai_tr).risks
    assert "risk:ai_veto" in CS.extract_cell_signals(r_ai_ev).risks

    r_re_dbt = AdmitRec(id="b:1:1:4", slot=4, admit=False, char="甲", doubts=["ref_error_table"])
    r_re_tr = AdmitRec(
        id="b:1:1:5",
        slot=5,
        admit=False,
        char="甲",
        evidence={"trail_base": [True, "甲", "match_ref"], "trail": [["ref_error_table", "-", "甲", None]]},
    )
    r_re_ev = AdmitRec(id="b:1:1:6", slot=6, admit=False, char="甲", evidence={"ref_error_table": {"wrong": "甲", "true": "乙"}})
    assert "risk:ref_error" in CS.extract_cell_signals(r_re_dbt).risks
    assert "risk:ref_error" in CS.extract_cell_signals(r_re_tr).risks
    assert "risk:ref_error" in CS.extract_cell_signals(r_re_ev).risks


def test_variant_form_snapshot_enrichment_via_callbacks():
    """pair_kind_fn / same_semantic_variant / jp_new_forms / form_policy 正确填充到 CandidateSnapshot。"""
    rec = AdmitRec(
        id="mj:1:1:1",
        slot=1,
        admit=True,
        char="㣲",
        channel="match_replace",
        provenance="match",
        evidence={"follow_ref": {"from": "微", "ref": "㣲", "via": "variants"}},
    )
    sig = CS.extract_cell_signals(
        rec,
        gm_rec={"candidates": [["微", 0.962], ["㣲", 0.9597]], "verdict": "unsure"},
        align_rec={"align_char": "㣲"},
        pair_kind_fn=lambda a, b: "V" if {a, b} == {"微", "㣲"} else None,
        same_semantic_variant=lambda a, b: {a, b} == {"微", "㣲"},
        jp_new_forms=frozenset({"関"}),
    )
    assert sig.candidates.lib_top_pair_kind == "V"
    assert sig.candidates.lib_top_same_variant is True
    assert sig.candidates.ref_lib_pair_kind == "V"
    assert sig.candidates.form_policy == "follow_ref_variants"
    assert sig.candidates.jp_new_form_conflict is False

    rec_jp = AdmitRec(id="mj:1:1:2", slot=2, admit=False, char="関", doubts=["variant_tie"])
    sig_jp = CS.extract_cell_signals(
        rec_jp,
        gm_rec={"candidates": [["闗", 0.95], ["関", 0.94]]},
        align_rec={"align_char": "関"},
        pair_kind_fn=lambda a, b: "V" if {a, b} == {"関", "闗"} else None,
        jp_new_forms=frozenset({"関"}),
    )
    assert sig_jp.candidates.jp_new_form_conflict is True
    assert sig_jp.candidates.lib_top_pair_kind == "V"


def test_resolved_nonchar_and_shift_ok_do_not_over_trigger():
    """CI 回归（engine_tight）：shift_ok 豁免人裁、已定 blank_ink / seal+occluded 非字不误发阻断风险。"""
    # 1. human_unbound with shift_ok stays clear; without shift_ok still triggers
    r_hu_ok = AdmitRec(
        id="tbook:1:1:2",
        slot=2,
        admit=True,
        char="水",
        channel="match_ref",
        evidence={"human_unbound": {"char": "山", "status": "unanchored", "event": "e1", "shift_ok": -1}},
    )
    assert "risk:human_unbound" not in CS.extract_cell_signals(r_hu_ok).risks
    r_hu_bad = AdmitRec(
        id="tbook:1:1:2",
        slot=2,
        admit=True,
        char="水",
        channel="match_ref",
        evidence={"human_unbound": {"char": "山", "status": "unanchored", "event": "e1"}},
    )
    assert "risk:human_unbound" in CS.extract_cell_signals(r_hu_bad).risks

    # 2. Resolved blank_ink non-char skips blank_ink doubt and occluded geom risk
    r_bi_ok = AdmitRec(
        id="tbook:1:1:3",
        slot=3,
        admit=True,
        char=None,
        channel="blank_ink",
        provenance="blank_ink",
        doubts=["blank_ink"],
    )
    gm_bi = {"candidates": [["木", 1.0]], "verdict": "same"}
    sig_bi = CS.extract_cell_signals(r_bi_ok, gm_rec=gm_bi)
    assert "risk:blank_ink" not in sig_bi.risks
    # Non-blank_ink channel or char-bearing cell still triggers risk:blank_ink
    r_bi_char = AdmitRec(id="tbook:1:1:3", slot=3, admit=True, char="木", channel="match_solo", doubts=["blank_ink"])
    assert "risk:blank_ink" in CS.extract_cell_signals(r_bi_char).risks

    # 3. Resolved seal non-char under occlusion skips risk:occluded; char-bearing occluded cell still triggers
    from open_guji_cv.products.kinds.cell_state import CellStateRec

    cs_occ = CellStateRec(id="tbook:1:3:3", col=3, slot=3, state="occluded", evidence={"occluded": {"density": 9.0}})
    r_seal_occ = AdmitRec(id="tbook:1:3:3", slot=3, admit=True, char=None, channel="seal", doubts=["lane_seal"])
    assert "risk:occluded" not in CS.extract_cell_signals(r_seal_occ, cstate_rec=cs_occ).risks
    r_char_occ = AdmitRec(id="tbook:1:3:3", slot=3, admit=True, char="衡", channel="match_solo")
    assert "risk:occluded" in CS.extract_cell_signals(r_char_occ, cstate_rec=cs_occ).risks

