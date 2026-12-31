"""Unit tests for glyph_ocr 'cands' schema parsing and admit:lib_ocr_high_agree."""
from __future__ import annotations

from open_guji_cv.steps import cell_signals as CS
from open_guji_cv.steps.admit_policy import decide_admit


def _mk_sig(
    *,
    char: str = "佐",
    lib_top: str = "佐",
    lib_cov: float = 0.9959,
    lib_gap: float = 0.0612,
    ocr_top1: str = "佐",
    ocr_prob: float = 0.9977,
    ref_char: str | None = "左",
    ref_lib_pair_kind: str | None = None,
    risks: tuple[str, ...] = (),
    jp_new_form_conflict: bool = False,
    in_never_match_family: bool = False,
    pure_meaning_pair: bool = False,
    registered_tie_pair: bool = False,
) -> CS.CellSignals:
    cand = CS.CandidateSnapshot(
        lib_top=lib_top,
        lib_top_cov=lib_cov,
        lib_gap=lib_gap,
        ocr_top1=ocr_top1,
        ocr_top1_prob=ocr_prob,
        ref=CS.CandidateRef(char=ref_char, kind="replace" if ref_char else None, src="ref" if ref_char else None),
        ref_lib_pair_kind=ref_lib_pair_kind,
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
        source=CS.SourceInfo(ruling_class="machine", pin_level="none", pos_status="jiazhu_b", has_glyph_lib=True),
        geom=CS.GeomFlags(),
        candidates=cand,
        risks=frozenset(risks),
        supports=frozenset(),
        probes=frozenset(),
        legacy_trail=(),
    )


def test_admit_zuo_04_40_6_12b():
    """Real case 04:40:6:12b 佐 (lib=0.9959, gap=0.0612, ocr=0.9977, ref=左, 0 risks)."""
    sig = _mk_sig(char="佐", lib_top="佐", lib_cov=0.9959, lib_gap=0.0612, ocr_top1="佐", ocr_prob=0.9977, ref_char="左")
    res = decide_admit(sig, mode="engine", current_admit=False, current_char="佐")
    assert res.admit is True
    assert res.char == "佐"
    assert res.channel == "lib_ocr"
    assert res.reason_code == "admit:lib_ocr_high_agree"


def test_admit_ang_04_41_7_15b():
    """Real case 04:41:7:15b 卬 (lib=0.9735, gap=0.0536, ocr=0.9879, ref=卭, V pair, 0 risks)."""
    sig = _mk_sig(
        char="卬",
        lib_top="卬",
        lib_cov=0.9735,
        lib_gap=0.0536,
        ocr_top1="卬",
        ocr_prob=0.9879,
        ref_char="卭",
        ref_lib_pair_kind="V",
    )
    res = decide_admit(sig, mode="engine", current_admit=False, current_char="卬")
    assert res.admit is True
    assert res.char == "卬"
    assert res.channel == "lib_ocr"
    assert res.reason_code == "admit:lib_ocr_high_agree"


def test_block_zhi_zheng_05_11_6_7a():
    """Real false-positive guard 05:11:6:7a 止/正 (frame-erased bar): blocked by pairkind=C and/or risk:iron_vs_ref."""
    s_c = _mk_sig(char="止", lib_top="止", lib_cov=0.994, lib_gap=0.062, ocr_top1="止", ocr_prob=0.988, ref_char="正", ref_lib_pair_kind="C")
    assert decide_admit(s_c, mode="engine", current_admit=False, current_char="止").admit is False

    s_r = _mk_sig(char="止", lib_top="止", lib_cov=0.994, lib_gap=0.062, ocr_top1="止", ocr_prob=0.988, ref_char="正", risks=("risk:iron_vs_ref",))
    assert decide_admit(s_r, mode="engine", current_admit=False, current_char="止").admit is False


def test_block_boundaries_and_guards():
    assert decide_admit(_mk_sig(lib_cov=0.969), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(lib_gap=0.029), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(ocr_prob=0.979), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(ocr_top1="左"), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(jp_new_form_conflict=True), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(in_never_match_family=True), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(pure_meaning_pair=True), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(registered_tie_pair=True), mode="engine", current_admit=False, current_char="佐").admit is False
    assert decide_admit(_mk_sig(risks=("risk:tall_box",)), mode="engine", current_admit=False, current_char="佐").admit is False


def test_cell_signals_parses_glyph_ocr_cands_schema():
    """glyph_ocr products store candidates under 'cands' (not 'topk'); cell_signals must parse both."""
    cd = {"columns": [{"col": 1, "chars": [{"id": "04:40:6:12b", "char": "佐", "admit": False, "slot": 12, "sub": "b", "doubts": [], "evidence": {}}]}]}
    gm = {"columns": [{"col": 1, "chars": [{"id": "04:40:6:12b", "candidates": [["佐", 0.9959], ["位", 0.9347]], "verdict": "unsure", "wmax": 1.96}]}]}
    ocr = {"columns": [{"col": 1, "chars": [{"id": "04:40:6:12b", "cands": [["佐", 0.9977], ["𠆽", 0.0006]]}]}]}
    sigs = CS.build_page_signals(cd, gm=gm, ocr=ocr)
    assert sigs[0].candidates.ocr_top1 == "佐"
    assert sigs[0].candidates.ocr_top1_prob == 0.9977
    assert "OCR_HINT" not in CS.independent_groups(sigs[0].candidates, sigs[0].supports, sigs[0].risks, char="佐")
