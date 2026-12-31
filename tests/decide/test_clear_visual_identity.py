"""Unit and regression tests for L2 Clear Visual Identity (V-Var / V-Gap / V-Diff probe) and new cell_signals fields."""
from __future__ import annotations

from open_guji_cv.steps import admit_policy as AP
from open_guji_cv.steps import cell_signals as CS


def _mk_sig(
    *,
    char: str = "佐",
    lib_top: str = "佐",
    lib_cov: float = 0.9959,
    lib_gap: float = 0.0612,
    lib_wmax: float = 1.96,
    lib_is_borrowed: bool = False,
    lib_guard: str | None = None,
    lib_img_self: bool = False,
    ocr_top1: str | None = "佐",
    ocr_prob: float | None = 0.9977,
    r5_top1: str | None = None,
    r5_score: float | None = None,
    ref_char: str | None = "左",
    ref_lib_count: int | None = 20,
    ref_lib_pair_kind: str | None = None,
    shadow_veto_pick: str | None = None,
    ctx_char: str | None = None,
    ctx_margin: float | None = None,
    layered_char: str | None = None,
    layered_p: float | None = None,
    risks: tuple[str, ...] = (),
    ruling_class: str = "machine",
    pos_status: str = "jiazhu_b",
    jp_new_form_conflict: bool = False,
    in_never_match_family: bool = False,
    pure_meaning_pair: bool = False,
    registered_tie_pair: bool = False,
) -> CS.CellSignals:
    cand = CS.CandidateSnapshot(
        lib_top=lib_top,
        lib_top_cov=lib_cov,
        lib_gap=lib_gap,
        lib_wmax=lib_wmax,
        lib_is_borrowed=lib_is_borrowed,
        lib_guard=lib_guard,
        lib_img_self=frozenset({"cand_1"}) if lib_img_self else frozenset(),
        lib_top_cand_id="cand_1" if lib_img_self else None,
        ocr_top1=ocr_top1,
        ocr_top1_prob=ocr_prob,
        r5_top1=r5_top1,
        r5_top1_score=r5_score,
        ref=CS.CandidateRef(char=ref_char, kind="replace" if ref_char else None, src="ref" if ref_char else None),
        ref_lib_count=ref_lib_count,
        ref_lib_pair_kind=ref_lib_pair_kind,
        shadow_veto_pick=shadow_veto_pick,
        ctx=CS.CandidateCtx(char=ctx_char, margin=ctx_margin, layered_char=layered_char, layered_p=layered_p),
        jp_new_form_conflict=jp_new_form_conflict,
        group=CS.CandidateGroup(
            in_never_match_family=in_never_match_family,
            pure_meaning_pair=pure_meaning_pair,
            registered_tie_pair=registered_tie_pair,
        ),
    )
    return CS.CellSignals(
        cell_id=f"04:test:{char}",
        page=40,
        col=6,
        slot=12,
        sub="b",
        source=CS.SourceInfo(ruling_class=ruling_class, pin_level="none", pos_status=pos_status, has_glyph_lib=True),
        geom=CS.GeomFlags(),
        candidates=cand,
        risks=frozenset(risks),
        supports=frozenset(),
        probes=frozenset(),
        legacy_trail=(),
    )


def _eval(sig: CS.CellSignals, *, cur_char: str | None = None, cur_admit: bool = False, **kw):
    pick = AP.pick_char(sig, current_char=cur_char, current_channel=None, mode="engine")
    cv = AP.clear_visual_identity(sig, pick, cur_admit=cur_admit, **kw)
    res = AP.decide_admit(sig, pick=pick, mode="engine", current_admit=cur_admit, clear_vis=cv)
    return cv, res


def test_v_var_zuo_04_40_6_12b():
    """Real case 04:40:6:12b 佐 (lib=0.9959, gap=0.0612, wmax=1.96, ocr=0.9977, ref=左, weak variant edge)."""
    sig = _mk_sig(char="佐", lib_top="佐", lib_cov=0.9959, lib_gap=0.0612, lib_wmax=1.96, ocr_top1="佐", ocr_prob=0.9977, ref_char="左")
    cv, res = _eval(sig, cur_char="左", are_variants_fn=lambda a, b: {a, b} == {"佐", "左"})
    assert cv is not None and cv.track == "var" and cv.vis2_src == "ocr" and cv.ref_char == "左"
    assert res.admit is True
    assert res.char == "佐"
    assert res.channel == "clear_vis_var"
    assert res.reason_code == "admit:clear_vis_var"


def test_v_var_ang_04_41_7_15b_wmax_14():
    """Real case 04:41:7:15b 卬 (lib=0.9735, gap=0.0536, wmax=14.11<=16, ocr=0.9879, ref=卭, V pair)."""
    sig = _mk_sig(
        char="卬", lib_top="卬", lib_cov=0.9735, lib_gap=0.0536, lib_wmax=14.11,
        ocr_top1="卬", ocr_prob=0.9879, ref_char="卭", ref_lib_pair_kind="V",
    )
    cv, res = _eval(sig, cur_char="卭")
    assert cv is not None and cv.track == "var"
    assert res.admit is True
    assert res.char == "卬"
    assert res.reason_code == "admit:clear_vis_var"

    # wmax > 16.0 must still block
    sig_hi = _mk_sig(
        char="卬", lib_top="卬", lib_cov=0.9735, lib_gap=0.0536, lib_wmax=16.01,
        ocr_top1="卬", ocr_prob=0.9879, ref_char="卭", ref_lib_pair_kind="V",
    )
    cv_hi, res_hi = _eval(sig_hi, cur_char="卭")
    assert cv_hi is None and res_hi.admit is False


def test_v_var_r5_only_without_ocr():
    """Books without glyph_ocr qualify via 5b rare_candidates top1 >= 0.95."""
    sig = _mk_sig(
        char="佐", lib_top="佐", ocr_top1=None, ocr_prob=None,
        r5_top1="佐", r5_score=0.96, ref_char="左", ref_lib_pair_kind="V",
    )
    cv, res = _eval(sig, cur_char="左")
    assert cv is not None and cv.track == "var" and cv.vis2_src == "5b"
    assert res.admit is True and res.reason_code == "admit:clear_vis_var"


def test_jp_new_forms_directional_guard():
    """Traditional carved 黃 vs JP new-form ref 黄 is allowed; JP new-form lib_top 黄 vs traditional 黃/None is blocked."""
    jp = frozenset({"黄"})
    sig_trad = _mk_sig(
        char="黃", lib_top="黃", ref_char="黄", ocr_top1="黃", ocr_prob=0.999,
        jp_new_form_conflict=True, ref_lib_pair_kind="V",
    )
    cv_t, res_t = _eval(sig_trad, cur_char="黄", jp_new_forms=jp)
    assert cv_t is not None and cv_t.track == "var" and res_t.admit is True and res_t.char == "黃"

    sig_new = _mk_sig(
        char="黄", lib_top="黄", ref_char="黃", ocr_top1="黄", ocr_prob=0.999,
        jp_new_form_conflict=True, ref_lib_pair_kind="V",
    )
    cv_n, res_n = _eval(sig_new, cur_char="黃", jp_new_forms=jp)
    assert cv_n is None and res_n.admit is False

    sig_new_gap = _mk_sig(
        char="黄", lib_top="黄", ref_char=None, ocr_top1="黄", ocr_prob=0.999,
        jp_new_form_conflict=True,
    )
    cv_g, res_g = _eval(sig_new_gap, cur_char="黄", jp_new_forms=jp)
    assert cv_g is None and res_g.admit is False

    # Fallback when jp_new_forms set is not supplied: honor boolean flag conservatively
    cv_fb, res_fb = _eval(sig_trad, cur_char="黄", jp_new_forms=None)
    assert cv_fb is None and res_fb.admit is False


def test_v_gap_track():
    """Missing/lacuna ref with wmax<=8 admits via clear_vis_gap; wmax>8 blocks."""
    for ref in (None, "□", "〓"):
        sig = _mk_sig(char="佐", lib_top="佐", ref_char=ref, lib_wmax=7.9, ocr_top1="佐", ocr_prob=0.99)
        cv, res = _eval(sig, cur_char="佐")
        assert cv is not None and cv.track == "gap"
        assert res.admit is True and res.channel == "clear_vis_gap" and res.reason_code == "admit:clear_vis_gap"

    sig_wide = _mk_sig(char="佐", lib_top="佐", ref_char=None, lib_wmax=8.1, ocr_top1="佐", ocr_prob=0.99)
    cv_w, res_w = _eval(sig_wide, cur_char="佐")
    assert cv_w is None and res_w.admit is False


def test_v_diff_is_probe_only_with_oov_and_ids_guards():
    """Unrelated ref!=lib passes guards only as PROBE_ONLY (never auto-admits until >=30 zero-err samples)."""
    ids_sub = AP.default_ids_subset_fn()
    # Clean unrelated pair with abundant ref in lib (not an IDS subset)
    sig_ok = _mk_sig(char="甲", lib_top="甲", ref_char="乙", ref_lib_count=10, lib_wmax=4.0, ocr_top1="甲", ocr_prob=0.999)
    cv_ok, res_ok = _eval(sig_ok, cur_char="乙", ids_subset_fn=ids_sub)
    assert cv_ok is not None and cv_ok.track == "diff"
    assert res_ok.admit is False
    assert "probe:clear_vis_diff" in res_ok.probes

    # OOV rare ref (< 3 exemplars, e.g., 伏 vs 㐲, 匈 vs 匃) must be blocked
    sig_oov = _mk_sig(char="伏", lib_top="伏", ref_char="㐲", ref_lib_count=1, lib_wmax=3.0, ocr_top1="伏", ocr_prob=1.0)
    cv_oov, res_oov = _eval(sig_oov, cur_char="㐲", ids_subset_fn=ids_sub)
    assert cv_oov is None and res_oov.admit is False

    # IDS subset pairs (cropped/missing stroke) must be blocked even when cov=1.0 and ref is frequent
    for lib_c, ref_c in (("一", "二"), ("大", "天"), ("止", "正"), ("去", "法"), ("貫", "實"), ("早", "章")):
        assert ids_sub(lib_c, ref_c) is True, f"expected IDS subset guard for {lib_c}⊂{ref_c}"
        sig_sub = _mk_sig(char=lib_c, lib_top=lib_c, ref_char=ref_c, ref_lib_count=50, lib_wmax=2.0, ocr_top1=lib_c, ocr_prob=1.0)
        cv_s, res_s = _eval(sig_sub, cur_char=ref_c, ids_subset_fn=ids_sub)
        assert cv_s is None and res_s.admit is False, f"{lib_c}/{ref_c} must be blocked"

    for lib_c, ref_c in (("佐", "左"), ("卬", "卭"), ("黃", "黄")):
        assert ids_sub(lib_c, ref_c) is False, f"unexpected IDS subset block for {lib_c}/{ref_c}"


def test_shadow_veto_direction_and_l0_l1_guards():
    # Opposing shadow_veto must block; agreeing shadow_veto (e.g., 𡘋 overriding wrong 𠀤) may pass
    sig_sv_opp = _mk_sig(
        char="𡘋", lib_top="𡘋", ref_char="𠀤", ref_lib_pair_kind="V",
        risks=("risk:shadow_veto",), shadow_veto_pick="夶", ocr_top1="𡘋", ocr_prob=0.99,
    )
    assert _eval(sig_sv_opp, cur_char="𠀤")[1].admit is False

    sig_sv_ok = _mk_sig(
        char="𡘋", lib_top="𡘋", ref_char="𠀤", ref_lib_pair_kind="V",
        risks=("risk:shadow_veto",), shadow_veto_pick="𡘋", ocr_top1="𡘋", ocr_prob=0.99,
    )
    assert _eval(sig_sv_ok, cur_char="𠀤")[1].admit is True

    # L0 / L1 / group / boundary / context opposition guards
    assert _eval(_mk_sig(ruling_class="user"), cur_char="佐")[0] is None
    assert _eval(_mk_sig(pos_status="table"), cur_char="佐")[0] is None
    assert _eval(_mk_sig(lib_is_borrowed=True), cur_char="佐")[0] is None
    assert _eval(_mk_sig(lib_guard="rare_guard"), cur_char="佐")[0] is None
    assert _eval(_mk_sig(lib_img_self=True), cur_char="佐")[0] is None
    assert _eval(_mk_sig(lib_cov=0.969), cur_char="佐")[0] is None
    assert _eval(_mk_sig(lib_gap=0.029), cur_char="佐")[0] is None
    assert _eval(_mk_sig(ocr_prob=0.979, r5_top1="佐", r5_score=0.949), cur_char="佐")[0] is None
    assert _eval(_mk_sig(ref_lib_pair_kind="C"), cur_char="佐")[0] is None
    assert _eval(_mk_sig(in_never_match_family=True), cur_char="佐")[0] is None
    assert _eval(_mk_sig(pure_meaning_pair=True), cur_char="佐")[0] is None
    assert _eval(_mk_sig(registered_tie_pair=True), cur_char="佐")[0] is None
    assert _eval(_mk_sig(risks=("risk:iron_vs_ref",)), cur_char="佐")[0] is None
    assert _eval(_mk_sig(risks=("risk:seg_box",)), cur_char="佐")[0] is None
    assert _eval(_mk_sig(risks=("risk:tall_box",)), cur_char="佐")[0] is None
    assert _eval(_mk_sig(risks=("risk:coord_conflict",)), cur_char="佐")[0] is None
    assert _eval(_mk_sig(char="卽", lib_top="卽", ref_char="即", ocr_top1="卽", ocr_prob=0.99), cur_char="即", family_chars=frozenset({"卽"}))[0] is None
    assert _eval(_mk_sig(ctx_char="右", ctx_margin=0.35), cur_char="左")[0] is None
    assert _eval(_mk_sig(layered_char="右", layered_p=0.75), cur_char="左")[0] is None
    # Same-semantic context does NOT block
    assert _eval(_mk_sig(ctx_char="左", ctx_margin=0.90), cur_char="左", same_semantic_variant=lambda a, b: {a, b} == {"佐", "左"})[1].admit is True


def test_cell_signals_extracts_ocr_cands_rare_and_readonly_fields():
    """Verify glyph_ocr 'cands', rare_candidates dict schema, borrowed/shadow_veto/ref_lib_count, and non-counting invariant."""
    cd = {"columns": [{"col": 1, "chars": [{
        "id": "04:40:6:12b", "char": "左", "admit": False, "slot": 12, "sub": "b", "doubts": [],
        "evidence": {"shadow_veto": {"pick": "佐"}},
    }]}]}
    gm = {"columns": [{"col": 1, "chars": [{
        "id": "04:40:6:12b", "candidates": [["佐", 0.9959], ["位", 0.9347]],
        "verdict": "unsure", "wmax": 1.96, "via": "borrowed:foo",
    }]}]}
    ar = {"chars": [{"id": "04:40:6:12b", "align_char": "左", "align_op": "replace"}]}
    ocr = {"columns": [{"col": 1, "chars": [{"id": "04:40:6:12b", "cands": [["佐", 0.9977], ["𠆽", 0.0006]]}]}]}
    rare = {"columns": [{"col": 1, "chars": [{"id": "04:40:6:12b", "candidates": [{"char": "佐", "score": 0.985}]}]}]}
    sigs = CS.build_page_signals(cd, gm=gm, align=ar, ocr=ocr, rare=rare, keben_counts={"佐": 12, "左": 40})
    s = sigs[0]
    assert s.candidates.ocr_top1 == "佐"
    assert s.candidates.ocr_top1_prob == 0.9977
    assert s.candidates.r5_top1 == "佐"
    assert s.candidates.r5_top1_score == 0.985
    assert s.candidates.lib_is_borrowed is True
    assert s.candidates.shadow_veto_pick == "佐"
    assert s.candidates.ref_lib_count == 40
    assert "OCR_HINT" not in CS.independent_groups(s.candidates, s.supports, s.risks, char="佐")


def test_apply_policy_page_writes_clear_visual_evidence_and_keeps_diff_probe():
    """End-to-end check on apply_policy_page(mode='engine') for V-Var admit and V-Diff probe-only."""
    from types import SimpleNamespace

    c_var = SimpleNamespace(
        id="04:40:6:12b", char="左", admit=False, slot=12, sub="b",
        channel="align_ref", provenance="align", doubts=[], evidence={},
        origin=None, ruling=None, pos_status="jiazhu_b", trace=None,
    )
    c_diff = SimpleNamespace(
        id="04:40:6:13b", char="乙", admit=False, slot=13, sub="b",
        channel="align_ref", provenance="align", doubts=[], evidence={},
        origin=None, ruling=None, pos_status="jiazhu_b", trace=None,
    )
    page_res = SimpleNamespace(columns=[SimpleNamespace(col=6, chars=[c_var, c_diff])])
    gm = {"columns": [{"col": 6, "chars": [
        {"id": "04:40:6:12b", "candidates": [["佐", 0.9959], ["位", 0.9347]], "verdict": "unsure", "wmax": 1.96},
        {"id": "04:40:6:13b", "candidates": [["甲", 0.9950], ["由", 0.9200]], "verdict": "unsure", "wmax": 3.0},
    ]}]}
    ar = {"chars": [
        {"id": "04:40:6:12b", "align_char": "左", "align_op": "replace"},
        {"id": "04:40:6:13b", "align_char": "乙", "align_op": "replace"},
    ]}
    ocr = {"columns": [{"col": 6, "chars": [
        {"id": "04:40:6:12b", "cands": [["佐", 0.9977]]},
        {"id": "04:40:6:13b", "cands": [["甲", 0.9990]]},
    ]}]}
    cnt = AP.apply_policy_page(
        page_res, mode="engine", gm=gm, align=ar, ocr=ocr,
        keben_counts={"左": 20, "乙": 20, "佐": 20, "甲": 20},
        are_variants_fn=lambda a, b: {a, b} == {"佐", "左"},
        same_semantic_variant=lambda a, b: False,
        pair_kind_fn=lambda a, b: None,
        family_chars=frozenset(),
        mixed_groups=(),
        jp_new_forms=frozenset(),
    )
    assert c_var.admit is True and c_var.char == "佐" and c_var.provenance == "auto"
    assert c_var.evidence["clear_visual"]["track"] == "var"
    assert c_var.evidence["clear_visual"]["ref_diff"] == "左"
    assert c_var.evidence["clear_visual"]["vis2"] == "ocr"
    assert c_diff.admit is False
    assert cnt["policy_clear_vis_var"] == 1
    assert cnt["policy_probe_clear_vis_diff"] == 1
