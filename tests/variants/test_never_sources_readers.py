"""4 处自检/计分/信号侧读口排除仅含 NEVER_SOURCES 的风险边（不改全局 are_variants）。"""
from __future__ import annotations

from open_guji_cv.clustering import lib_selfcheck as LS
from open_guji_cv.eval.decide_bench import variant_judge as VJ
from open_guji_cv.shadow import signals as S
from open_guji_cv.steps import char_decide_reasons as CDR
from open_guji_cv.variants import are_variants, variant_edge

BORROWED_ONLY = [("侯", "候"), ("揚", "楊"), ("嘗", "當"), ("問", "聞"), ("侍", "待")]
SPOOFING_ONLY = [("㐊", "㐋"), ("㒨", "𠑗")]
REAL_VARIANTS = [("爲", "為"), ("裡", "裏"), ("晩", "晚")]


class _DummyVM:
    def semantic(self, ch: str) -> str:
        return ch


def _sctx() -> S.SignalContext:
    return S.SignalContext(vm=_DummyVM(), partners={}, human_ids={}, lib_ids=frozenset())


def test_global_are_variants_unchanged_and_fixtures_accurate():
    for a, b in BORROWED_ONLY:
        ve = variant_edge(a, b)
        assert are_variants(a, b) is True
        assert ve.never_only is True and set(ve.sources) == {"hydzd-borrowed"}
    for a, b in SPOOFING_ONLY:
        ve = variant_edge(a, b)
        assert are_variants(a, b) is True
        assert ve.never_only is True and set(ve.sources) == {"unihan:kSpoofingVariant"}
    for a, b in REAL_VARIANTS:
        ve = variant_edge(a, b)
        assert are_variants(a, b) is True
        assert ve.never_only is False and ve.is_variant is True


def test_strict_var_excludes_never_sources_only():
    for a, b in BORROWED_ONLY + SPOOFING_ONLY:
        assert VJ.strict_var(a, b) is False, (a, b)
        assert VJ.strict_var(b, a) is False, (b, a)
    for a, b in REAL_VARIANTS:
        assert VJ.strict_var(a, b) is True, (a, b)
        assert VJ.strict_var(b, a) is True, (b, a)


def test_shadow_lib_ref_var_excludes_never_sources_only():
    for a, b in BORROWED_ONLY + SPOOFING_ONLY:
        ev = S.CellEvidence("v:1:1:1", lib=[(b, 0.95)], ref=a, cur=b)
        rows = S.build_rows(ev, _sctx())
        assert rows and all(r["lib_ref_var"] == 0 for r in rows), (a, b)
    for a, b in REAL_VARIANTS:
        ev = S.CellEvidence("v:1:1:1", lib=[(b, 0.95)], ref=a, cur=b)
        rows = S.build_rows(ev, _sctx())
        assert rows and all(r["lib_ref_var"] == 1 for r in rows), (a, b)


def test_char_decide_reasons_excludes_never_sources_only():
    fn = CDR._are_variants()
    assert fn is not None
    for a, b in BORROWED_ONLY + SPOOFING_ONLY:
        assert fn(a, b) is False, (a, b)
    for a, b in REAL_VARIANTS:
        assert fn(a, b) is True, (a, b)

    # ref_ocr_kind: 侯/候 不再被误判为 codepoint
    c_risk = CDR.Cell(id="1:1:1:1", char="候", ref="侯", cands=[("候", 0.98)])
    assert CDR.ref_ocr_kind(c_risk, CDR.Context(are_variants=fn)) == "other"
    assert CDR.ref_ocr_kind(c_risk, CDR.Context(are_variants=fn, near_pairs=frozenset({("侯", "候")}))) == "near"
    c_real = CDR.Cell(id="1:1:1:2", char="為", ref="爲", cands=[("為", 0.98)])
    assert CDR.ref_ocr_kind(c_real, CDR.Context(are_variants=fn)) == "codepoint"

    # lib_unrecognized_kind: 侯 的紧邻对手 候 不再被当成异体跳过而标成 clear
    c_unrec_risk = CDR.Cell(id="1:1:1:3", char="侯", ref="侯", cands=[("侯", 0.98), ("候", 0.975)])
    assert CDR.lib_unrecognized_kind(c_unrec_risk, CDR.Context(are_variants=fn)) == "near_rival"
    c_unrec_real = CDR.Cell(id="1:1:1:4", char="爲", ref="爲", cands=[("爲", 0.98), ("為", 0.975)])
    assert CDR.lib_unrecognized_kind(c_unrec_real, CDR.Context(are_variants=fn)) == "clear"

    # _variant_with_ref 与 _equiv_in_lib（即使未传 edge_tier 也不放过仅 NEVER_SOURCES）
    c_var_risk = CDR.Cell(id="1:1:1:5", char="候", ref="侯", cands=[("候", 0.98)])
    assert CDR._variant_with_ref(c_var_risk, CDR.Context(are_variants=fn)) is False
    assert CDR._equiv_in_lib(c_var_risk, CDR.Context(are_variants=fn, lib_own=lambda ch: 10 if ch == "候" else 0)) is None
    c_var_real = CDR.Cell(id="1:1:1:6", char="為", ref="爲", cands=[("為", 0.98)])
    assert CDR._variant_with_ref(c_var_real, CDR.Context(are_variants=fn)) is True
    assert CDR._equiv_in_lib(c_var_real, CDR.Context(are_variants=fn, lib_own=lambda ch: 10 if ch == "為" else 0)) == "為"


def test_lib_selfcheck_relation_excludes_never_sources_only():
    part = LS.partners()
    assert LS.relation("侯", "候", part) == "near"
    assert LS.relation("揚", "楊", part) == "near"
    for a, b in SPOOFING_ONLY:
        assert LS.relation(a, b, part) == "other", (a, b)
    for a, b in REAL_VARIANTS:
        assert LS.relation(a, b, part) == "variant", (a, b)
