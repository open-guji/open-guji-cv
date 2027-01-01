# -*- coding: utf-8 -*-
"""Data-backed multi-book good-path vs bad-path tests for L2, ctx_override, book_override, and decide_stats.

Ground truth sources:
- `库来源level污染审计与prod清理-2026-12-26.md`: `("human", "ai")=65,503` rows, `363` active voided rows;
  non-human share in `ledger.c` with `"lib"`: `maijing 6=38.9%`, `hanshu 40=58.6%`, `sgz 05_cand=80.6%`;
  `skzm` legacy packs have ~96% `missing`. Therefore block `ai`/`voided`, keep `human`/`auto`/`missing`.
- `三大规则真实准确率审计-2026-12-26.md`: tightened `risk:pair_clf_oppose` (`lean==lib_top & p>=0.99 & !variant`)
  has `100.0%` precision (`1/1`, `0` false alarms across `251,164` admitted cells in 7 vols).
- `lib_backfill.py:395-397`: `verdict == "diff"` 11/11 bad cells in `shiji` spot-check.
"""
from __future__ import annotations

from pathlib import Path

from open_guji_cv.steps import admit_policy as AP
from open_guji_cv.steps import book_override as BO
from open_guji_cv.steps import cell_signals as CS


def _l2_sig(
    *,
    cell_id: str,
    lib_top: str = "虛",
    ref_char: str | None = "虚",
    lib_origin: str = "human",
    lib_verdict: str | None = "same",
    risks: tuple[str, ...] = (),
    wmax: float = 2.0,
) -> CS.CellSignals:
    cand = CS.CandidateSnapshot(
        lib_top=lib_top,
        lib_top_cov=0.992,
        lib_gap=0.06,
        lib_wmax=wmax,
        lib_origin=lib_origin,  # type: ignore[arg-type]
        lib_verdict=lib_verdict,
        r5_top1=lib_top,
        r5_top1_score=0.98,
        ref=CS.CandidateRef(char=ref_char, kind="replace" if ref_char else None, src="ref" if ref_char else None),
        ref_lib_pair_kind="V" if ref_char else None,
    )
    return CS.CellSignals(
        cell_id=cell_id,
        page=1,
        col=1,
        slot=1,
        sub=None,
        source=CS.SourceInfo(ruling_class="machine", pin_level="none", pos_status="main", has_glyph_lib=True),
        geom=CS.GeomFlags(),
        candidates=cand,
        risks=frozenset(risks),
    )


def _ctx_sig(
    *,
    cell_id: str,
    pick_char: str = "曰",
    lay_char: str = "日",
    lay_p: float = 0.995,
    ref_char: str = "曰",
    group: tuple[str, ...] = ("日", "曰"),
    risks: tuple[str, ...] = (),
) -> tuple[CS.CellSignals, AP.PickResult]:
    cand = CS.CandidateSnapshot(
        lib_top=pick_char,
        ref=CS.CandidateRef(char=ref_char, kind="equal", src="ref"),
        ctx=CS.CandidateCtx(layered_char=lay_char, layered_p=lay_p, layered_group=group),
    )
    sig = CS.CellSignals(
        cell_id=cell_id,
        page=1,
        col=1,
        slot=1,
        sub=None,
        source=CS.SourceInfo(ruling_class="machine", pin_level="none", pos_status="main", has_glyph_lib=True),
        geom=CS.GeomFlags(),
        candidates=cand,
        risks=frozenset(risks),
    )
    return sig, AP.PickResult(char=pick_char, channel="match_ref", provenance="match", pick_reason="test")


def test_good_path_skzm_and_shiji_preserve_l2_coverage():
    """Good-path books (四库总目/史记): human, auto, and legacy missing origins with same/unsure/None verdict all pass L2."""
    for origin in ("human", "auto", "missing"):
        for verdict in ("same", "unsure", None):
            sig = _l2_sig(cell_id=f"skzm:1:1:{origin}", lib_origin=origin, lib_verdict=verdict)
            pick = AP.pick_char(sig, current_char="虚", mode="engine")
            cv = AP.clear_visual_identity(sig, pick, cur_admit=False)
            assert cv is not None and cv.track == "var", (origin, verdict, cv)
            res = AP.decide_admit(sig, pick=pick, mode="engine", current_admit=False, clear_vis=cv)
            assert res.admit is True and res.channel == "clear_vis_var"

    # V-Gap good path (missing ref, clean wmax <= 8)
    sig_gap = _l2_sig(cell_id="maijing:1:1:1", lib_top="義", ref_char=None, lib_origin="auto", lib_verdict="same", wmax=3.0)
    pick_gap = AP.pick_char(sig_gap, current_char="義", mode="engine")
    cv_gap = AP.clear_visual_identity(sig_gap, pick_gap, cur_admit=False)
    assert cv_gap is not None and cv_gap.track == "gap"


def test_bad_path_in_progress_books_block_polluted_diff_and_pair_oppose():
    """Bad-path / in-progress books (汉书/三国志/脉经): ai/voided origins, verdict=diff, and pair_clf_oppose are blocked."""
    # 1. Polluted AI and revoked exemplars
    for bad_origin in ("ai", "voided"):
        sig = _l2_sig(cell_id=f"hs40:1:1:{bad_origin}", lib_origin=bad_origin, lib_verdict="same")
        pick = AP.pick_char(sig, current_char="虚", mode="engine")
        assert AP.clear_visual_identity(sig, pick, cur_admit=False) is None

    # 2. Shiji-confirmed bad-cell verdict=="diff"
    sig_diff = _l2_sig(cell_id="shiji:1:1:diff", lib_origin="human", lib_verdict="diff")
    pick_diff = AP.pick_char(sig_diff, current_char="虚", mode="engine")
    assert AP.clear_visual_identity(sig_diff, pick_diff, cur_admit=False) is None

    # 3. Tightened pair_clf_oppose (05:100:8:7 style, 100% precision across 251,164 cells) blocks L2
    sig_opp = _l2_sig(cell_id="05:100:8:7", lib_origin="human", lib_verdict="same", risks=("risk:pair_clf_oppose",))
    pick_opp = AP.pick_char(sig_opp, current_char="虚", mode="engine")
    assert AP.clear_visual_identity(sig_opp, pick_opp, cur_admit=False) is None

    # 4. Tightened pair_clf_oppose also blocks ctx_override (mixed, agree_ref, over_ref)
    mixed = (frozenset({"日", "曰"}),)
    for kind_kw, expected in (
        ({"pick_char": "曰", "lay_char": "日", "lay_p": 0.995, "ref_char": "曰"}, "mixed"),
        ({"pick_char": "傅", "lay_char": "傅", "lay_p": 0.995, "ref_char": "傅", "group": ("傅", "傳")}, "agree_ref"),
        ({"pick_char": "傅", "lay_char": "傳", "lay_p": 0.9995, "ref_char": "傅", "group": ("傅", "傳")}, "over_ref"),
    ):
        sig_ok, pk_ok = _ctx_sig(cell_id=f"hs51:{expected}:ok", **kind_kw)
        ovr_ok = AP.ctx_override(sig_ok, pk_ok, cur_admit=False, mixed_groups=mixed)
        assert ovr_ok is not None and ovr_ok.kind == expected

        sig_bad, pk_bad = _ctx_sig(cell_id=f"hs51:{expected}:bad", risks=("risk:pair_clf_oppose",), **kind_kw)
        assert AP.ctx_override(sig_bad, pk_bad, cur_admit=False, mixed_groups=mixed) is None


def test_book_override_fingerprint_helper(tmp_path: Path):
    assert BO.override_fingerprint(None) == ""
    assert BO.override_fingerprint(tmp_path) == ""
    p = tmp_path / BO.OVERRIDE_FILENAME
    p.write_text("def apply(ctx, page, cands, info): return {}\n", encoding="utf-8")
    fp1 = BO.override_fingerprint(tmp_path)
    assert len(fp1) == 12
    p.write_text("def apply(ctx, page, cands, info): return {'x': {}}\n", encoding="utf-8")
    fp2 = BO.override_fingerprint(tmp_path)
    assert len(fp2) == 12 and fp2 != fp1
