# -*- coding: utf-8 -*-
"""Monotonic calibrated CV4 admit decision scorer (pure-stdlib runtime).

Pure stdlib + `open_guji_cv.steps.cell_signals` only:
- Zero `numpy`, `scipy`, `sklearn`, `pandas`, `torch`, `cv2`, or `PIL` imports at runtime.
- Follows the pure-JSON + SHA-256 fingerprint + piecewise-linear isotonic calibration pattern
  used by `clustering/fuse_score.py` and `groups/pair_clf.py`.
- Enforces strict monotonicity signs on every feature weight at construction/load time:
  - `sign == +1` (evidence / support) => `weight >= 0.0` (never increases `p_error`)
  - `sign == -1` (risk / conflict)    => `weight <= 0.0` (never decreases `p_error`)
  - `sign == 0`  (neutral context)    => any finite weight
- Layer-1 hard rails (`rail_block`) unconditionally force `admit=False` regardless of score.

Note on layering (`tests/guards/test_architecture.py`):
`steps` is Layer 3 and `eval` is Layer 4, so the canonical feature schema and extractor live
here in Layer 3 and are re-exported by `open_guji_cv.eval.policy_features` (Layer 4).
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Optional

from .cell_signals import (
    COUNTABLE_GROUPS,
    CandidatePairClf,
    CandidateSnapshot,
    CellSignals,
    independent_count,
    independent_groups,
)

FEATURE_SCHEMA_VERSION = "v1"
FEATURE_SCHEMA_VERSION_V2 = "v2"
FEATURE_SCHEMA_VERSION_V3 = "v3"
SUPPORTED_SCHEMA_VERSIONS: frozenset[str] = frozenset(
    {FEATURE_SCHEMA_VERSION, FEATURE_SCHEMA_VERSION_V2, FEATURE_SCHEMA_VERSION_V3}
)
SCORECARD_FORMAT = "admit-scorer/1"

_LIB_STRONG_GAP = 0.03
_LIB_TINY_GAP = 0.01
_OPP_THIN_COUNT = 3
_CTX_LAYERED_STRONG_P = 0.90
_BAR_CHARS: frozenset[str] = frozenset("一二三")
_BACKED_FORM_POLICIES: frozenset[str] = frozenset({
    "follow_ref",
    "follow_ref_variants",
    "edge_pair",
    "ref_carved_pairs",
    "ref_ctx_carved",
})

# Risk tag partitions mirrored from declarative policy layers (read-only constants so
# admit_scorer stays strictly stdlib + cell_signals without coupling to mutable policy code).
_HARD_OR_LOCKED_RISK_TAGS: frozenset[str] = frozenset({
    # LOCKED_HOLD
    "risk:vis_ruling",
    "risk:human_unbound",
    "risk:human_skip",
    "risk:evict_review",
    "risk:ai_veto",
    "risk:table_hold",
    "risk:excluded",
    "risk:glyph_timeout",
    # HARD_VETO
    "risk:shadow_veto",
    "risk:seal_blank_flip",
    "risk:blank_ink",
    "risk:ref_lib_5b_veto",
    "risk:symbol_review",
    "risk:symbol_ref_blank",
    "risk:symbol_shape",
    "risk:ring_guard",
    "risk:stroke_veto",
    "risk:ref_error",
    "risk:ref_simplified",
    "risk:jiazhu_uneven",
    "risk:seg_box",
    "risk:flat_bar",
    "risk:tall_box",
    "risk:small_box",
    "risk:noref_bar",
    "risk:seal_channel_guard",
    "risk:ghost_u_jump",
    "risk:scratch_suspect",
    "risk:foreign_hold",
    "risk:ink_mark",
    "risk:open_set",
    "risk:alt_hold",
    "risk:alt_noref",
    "risk:model_marks",
    "risk:near_agree",
    "risk:merged_cell",
    "risk:solo_self_exemplar",
    "risk:coord_conflict",
    "risk:occluded",
})

_COMBO_RISK_TAGS: frozenset[str] = frozenset({
    "risk:ref_conv",
    "risk:model_ref_only",
    "risk:pair_clf_opposite",
    "risk:no_exemplar",
    "risk:ctx_oppose",
    "risk:ref_only_form",
    "risk:variant_direction",
})


@dataclass(frozen=True, slots=True)
class FeatureSpec:
    """Declarative feature specification with exact monotonicity sign."""

    name: str
    sign: int
    group: str
    description: str

    def __post_init__(self) -> None:
        if not self.name or not isinstance(self.name, str):
            raise ValueError(f"FeatureSpec.name must be a non-empty str, got {self.name!r}")
        if self.sign not in (-1, 0, 1) or isinstance(self.sign, bool):
            raise ValueError(f"FeatureSpec.sign must be -1, 0, or 1, got {self.sign!r}")
        if not self.group or not isinstance(self.group, str):
            raise ValueError(f"FeatureSpec.group must be a non-empty str, got {self.group!r}")


FEATURE_SPECS: tuple[FeatureSpec, ...] = (
    # --- Positive evidence (sign = +1: stronger evidence => lower p_error) ---
    FeatureSpec("ind_count", +1, "evidence", "Count of independent evidence groups supporting target char"),
    FeatureSpec("has_human_direct", +1, "evidence", "Direct human ruling group (HUMAN_DIRECT)"),
    FeatureSpec("has_member_vote", +1, "evidence", "Member/reader vote group (MEMBER_VOTE)"),
    FeatureSpec("has_glyph_lib_ind", +1, "evidence", "Independent human-origin glyph library match (GLYPH_LIB_IND)"),
    FeatureSpec("has_text_ref", +1, "evidence", "Text reference alignment/coord group (TEXT_REF)"),
    FeatureSpec("has_pair_clf", +1, "evidence", "Tier>=3 pair classifier group (PAIR_CLF)"),
    FeatureSpec("has_ai_judgment", +1, "evidence", "AI pin or strong context judgment group (AI_JUDGMENT)"),
    FeatureSpec("has_group_solve", +1, "evidence", "Group-flow unified solve group (GROUP_SOLVE)"),
    FeatureSpec("lib_human_same", +1, "glyph_lib", "Human-origin non-self glyph lib top matches target with verdict='same'"),
    FeatureSpec("lib_strong_gap", +1, "glyph_lib", "Human-origin non-self glyph lib top has strong top1-top2 gap (>=0.03)"),
    FeatureSpec("lib_top_cov", +1, "glyph_lib", "Glyph lib top1 coverage score clamped to [0, 1]"),
    FeatureSpec("lib_gap_clamped", +1, "glyph_lib", "Glyph lib top1-top2 gap clamped to [0, 0.2]"),
    FeatureSpec("ref_exact", +1, "text_ref", "Exact non-converted primary reference match without coord conflict"),
    FeatureSpec("ref_coord_agree", +1, "text_ref", "Reference and coordinate alignment agree on target without conflict"),
    FeatureSpec("pair_clf_agree_t3", +1, "pair_clf", "Pair classifier tier>=3 leans toward target char"),
    FeatureSpec("pair_clf_p_for_target", +1, "pair_clf", "Max pair classifier oriented probability favoring target in [0, 1]"),
    FeatureSpec("ctx_agree", +1, "context", "Context or layered context agrees with target char"),
    FeatureSpec("ctx_layered_p", +1, "context", "Layered context probability for target char clamped to [0, 1]"),
    FeatureSpec("jiazhu_three_agree", +1, "support", "Jiazhu cell with glyph lib and ref/coord agreeing on target"),
    FeatureSpec("bar_ref_same", +1, "support", "Bar char (一/二/三) matches alignment reference"),
    FeatureSpec("iron_match", +1, "support", "Iron channel match without iron_* doubts"),
    FeatureSpec("lib_cand_count_self_log", +1, "glyph_lib", "log1p(lib_cand_count_self) / 5 for target char"),
    # --- Negative risk / conflict (sign = -1: stronger risk => higher p_error) ---
    FeatureSpec("ref_oppose", -1, "conflict", "Alignment reference points to a different character than target"),
    FeatureSpec("coord_oppose", -1, "conflict", "Non-conflicting coordinate reference points to a different character"),
    FeatureSpec("lib_oppose", -1, "conflict", "Glyph lib top1 points to a different character than target"),
    FeatureSpec("lib_origin_nonhuman", -1, "glyph_lib_risk", "Glyph lib top exemplar origin is auto/ai/voided/unknown"),
    FeatureSpec("lib_origin_missing", -1, "glyph_lib_risk", "Glyph lib top exemplar origin is missing"),
    FeatureSpec("lib_verdict_unsure", -1, "glyph_lib_risk", "Glyph lib verdict is 'unsure'"),
    FeatureSpec("lib_verdict_diff", -1, "glyph_lib_risk", "Glyph lib verdict is 'diff'"),
    FeatureSpec("lib_gap_tiny", -1, "glyph_lib_risk", "Glyph lib top1-top2 gap is strictly below 0.01"),
    FeatureSpec("pair_clf_oppose_t3", -1, "pair_clf_risk", "Tier>=3 pair classifier opposes target char"),
    FeatureSpec("pair_clf_p_oppose", -1, "pair_clf_risk", "Max pair classifier oriented probability opposing target in [0, 1]"),
    FeatureSpec("n_soft_risks", -1, "risk_count", "Count of active soft risk tags"),
    FeatureSpec("n_combo_risks", -1, "risk_count", "Count of active combo-rule risk tags"),
    FeatureSpec("has_near_form", -1, "risk_flag", "Near-form risk tag or never-match family membership"),
    FeatureSpec("has_variant_tie", -1, "risk_flag", "Variant tie risk or guard flag"),
    FeatureSpec("has_iron_vs_coord", -1, "risk_flag", "Iron match conflicts with coordinate alignment"),
    FeatureSpec("has_ref_only_form", -1, "risk_flag", "Reference-only form risk tag"),
    FeatureSpec("has_group_flow_demote", -1, "risk_flag", "Group-flow demotion or weak variant risk"),
    FeatureSpec("is_jiazhu", -1, "position_risk", "Cell is in double-column jiazhu annotation (jiazhu_a / jiazhu_b)"),
    FeatureSpec("is_page_last", -1, "position_risk", "Cell is at the end of a column/page"),
    FeatureSpec("is_alt_cut", -1, "position_risk", "Cell comes from alternate cut column"),
    FeatureSpec("has_quality_hold_only", -1, "geom_risk", "Geometry quality_hold_only flag active"),
    FeatureSpec("has_trail_minus", -1, "trail_risk", "Legacy decision trail contains a demotion ('-') step"),
    # --- Neutral context indicator (sign = 0, minimal) ---
    FeatureSpec("book_has_glyph_lib", 0, "context_meta", "Neutral indicator: book has a glyph library available"),
)

FEATURE_SPECS_V2_EXTRA: tuple[FeatureSpec, ...] = (
    # --- Dual-dimension v2: identity correctness vs same-semantic variant form choice ---
    FeatureSpec("target_lib_same_variant_v", +1, "variant_form", "Target and lib_top are a V / same-semantic variant pair"),
    FeatureSpec("variant_lib_top_cov", +1, "variant_form", "Glyph lib top1 coverage when lib_top matches target or its V variant"),
    FeatureSpec("variant_lib_human_same", +1, "variant_form", "Human-origin non-self lib verdict='same' matching target or its V variant"),
    FeatureSpec("variant_form_policy_backed", +1, "variant_form", "Target backed by explicit book form policy (follow_ref/edge_pair/carved)"),
    FeatureSpec("identity_lib_oppose", -1, "identity_conflict", "lib_top differs from target and is NOT a V / same-semantic variant"),
    FeatureSpec("identity_lib_gap_tiny", -1, "identity_conflict", "lib_gap < 0.01 outside a V / same-semantic variant tie"),
    FeatureSpec("pair_kind_is_c", -1, "variant_form_risk", "(target, lib_top) or (ref, lib_top) explicitly marked C in pairkind"),
    FeatureSpec("is_jp_new_form_conflict", -1, "variant_form_risk", "Reference or lib_top hits Japanese shinjitai conflict"),
    FeatureSpec("ref_is_conv_or_ref2", -1, "text_ref_risk", "Primary reference came from s2t conversion or ref2 fallback"),
    FeatureSpec("has_variant_tie_soft", -1, "variant_form_risk", "Soft variant/simp/lib tie risk (distinct from HARD_VETO guard)"),
    FeatureSpec("lib_cand_count_opp_thin", -1, "variant_form_risk", "Rival form has < 3 exemplars in book glyph library"),
)

FEATURE_SPECS_V2: tuple[FeatureSpec, ...] = FEATURE_SPECS + FEATURE_SPECS_V2_EXTRA

FEATURE_SPECS_V3_EXTRA: tuple[FeatureSpec, ...] = (
    # --- v3（2026-12-31）：文意对「别的字」的把握也是特征，形近字／混用字这一路由它和整理本、字形库一起定 ---
    FeatureSpec("ctx_layered_p_oppose", -1, "context_risk",
                "Layered context probability of the chosen group char when it is NOT the target char (opposes target), [0, 1]"),
)
FEATURE_SPECS_V3: tuple[FeatureSpec, ...] = FEATURE_SPECS_V2 + FEATURE_SPECS_V3_EXTRA

_SCHEMA_SPECS: dict[str, tuple[FeatureSpec, ...]] = {
    FEATURE_SCHEMA_VERSION: FEATURE_SPECS,
    FEATURE_SCHEMA_VERSION_V2: FEATURE_SPECS_V2,
    FEATURE_SCHEMA_VERSION_V3: FEATURE_SPECS_V3,
}
_FEATURE_SIGNS: dict[str, int] = {spec.name: spec.sign for spec in FEATURE_SPECS}
_FEATURE_SIGNS_V2: dict[str, int] = {spec.name: spec.sign for spec in FEATURE_SPECS_V2}
_FEATURE_NAMES: tuple[str, ...] = tuple(spec.name for spec in FEATURE_SPECS)

if len(_FEATURE_SIGNS) != len(FEATURE_SPECS):
    raise RuntimeError("Duplicate feature name detected in FEATURE_SPECS")
if len(_FEATURE_SIGNS_V2) != len(FEATURE_SPECS_V2):
    raise RuntimeError("Duplicate feature name detected in FEATURE_SPECS_V2")


def schema_specs(schema_version: str = FEATURE_SCHEMA_VERSION) -> tuple[FeatureSpec, ...]:
    """Return canonical `FeatureSpec` tuple for `schema_version` (`'v1'` or `'v2'`)."""
    specs = _SCHEMA_SPECS.get(schema_version)
    if specs is None:
        raise ValueError(f"Unsupported schema_version {schema_version!r}; expected one of {sorted(SUPPORTED_SCHEMA_VERSIONS)}")
    return specs


def feature_signs_for(schema_version: str = FEATURE_SCHEMA_VERSION) -> dict[str, int]:
    """Return `{feature_name: monotonicity_sign}` for `schema_version` (`'v1'` or `'v2'`)."""
    return {spec.name: spec.sign for spec in schema_specs(schema_version)}


def feature_signs() -> dict[str, int]:
    """Return a fresh mapping `{feature_name: monotonicity_sign}` for `FEATURE_SPECS` (v1)."""
    return dict(_FEATURE_SIGNS)


def _is_real_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _finite_clamp(val: Optional[float], lo: float, hi: float, default: float = 0.0) -> float:
    if val is None or isinstance(val, bool):
        return default
    f = float(val)
    if not math.isfinite(f):
        return default
    if f < lo:
        return lo
    if f > hi:
        return hi
    return f


def _is_self_exemplar(cand: CandidateSnapshot, risks: frozenset[str]) -> bool:
    if "risk:solo_self_exemplar" in risks:
        return True
    if not cand.lib_img_self:
        return False
    self_set = frozenset(cand.lib_img_self)
    return bool(
        (cand.lib_top_cand_id and cand.lib_top_cand_id in self_set)
        or (cand.lib_matched_id and cand.lib_matched_id in self_set)
    )


def _pair_clf_oriented_p(pc: CandidatePairClf) -> Optional[float]:
    if pc.p is None or isinstance(pc.p, bool):
        return None
    p = float(pc.p)
    if not math.isfinite(p):
        return None
    if len(pc.pair) == 2 and pc.lean == pc.pair[0]:
        p = 1.0 - p
    return max(0.0, min(1.0, p))


def _resolve_target_char(sig: CellSignals, char: Optional[str]) -> Optional[str]:
    if char:
        return char
    if sig.legacy_trail_base and sig.legacy_trail_base[1]:
        return sig.legacy_trail_base[1]
    cand = sig.candidates
    for ch in (
        cand.ref.char,
        cand.lib_top,
        cand.coord,
        cand.ctx.char,
        cand.ctx.layered_char,
        cand.group.solve_char,
    ):
        if ch:
            return ch
    if sig.support_groups_for:
        return sig.support_groups_for[0][0]
    return None


def extract_feature_vector(
    sig: CellSignals,
    *,
    char: Optional[str] = None,
) -> dict[str, float]:
    """Pure extractor: `CellSignals` -> flat `dict[str, float]` matching `FEATURE_SPECS`.

    Every value is guaranteed to be a finite Python `float` (never `NaN`, `Inf`, or `None`).
    """
    cand = sig.candidates
    target = _resolve_target_char(sig, char)
    self_ex = _is_self_exemplar(cand, sig.risks)

    groups = independent_groups(cand, sig.supports, sig.risks, char=target)
    if not groups and target and sig.support_groups_for:
        groups = sig.groups_for(target) & COUNTABLE_GROUPS

    lib_matches = bool(target and cand.lib_top == target)
    lib_usable = (lib_matches or (target is None and cand.lib_top is not None)) and not self_ex
    lib_valid_human = lib_matches and cand.lib_origin == "human" and not self_ex

    lib_human_same = bool(
        not self_ex
        and (
            ("sup:lib_human_same" in sig.supports and (char is None or lib_matches))
            or (lib_valid_human and cand.lib_verdict == "same")
        )
    )
    lib_strong_gap = bool(
        not self_ex
        and (
            ("sup:lib_strong_gap" in sig.supports and (char is None or lib_matches))
            or (
                lib_valid_human
                and (cand.lib_gap is None or (math.isfinite(cand.lib_gap) and cand.lib_gap >= _LIB_STRONG_GAP))
            )
        )
    )
    lib_top_cov = _finite_clamp(cand.lib_top_cov, 0.0, 1.0) if lib_usable else 0.0
    lib_gap_clamped = _finite_clamp(cand.lib_gap, 0.0, 0.2) if lib_usable else 0.0

    if (
        lib_usable
        and cand.lib_cand_count_self is not None
        and not isinstance(cand.lib_cand_count_self, bool)
        and cand.lib_cand_count_self > 0
    ):
        lib_cand_count_self_log = math.log1p(float(cand.lib_cand_count_self)) / 5.0
    else:
        lib_cand_count_self_log = 0.0

    ref_matches = bool(target and cand.ref.char == target)
    coord_matches = bool(target and cand.coord == target and not cand.coord_conflict)
    ref_exact = bool(
        ("sup:ref_exact" in sig.supports and (char is None or ref_matches))
        or (ref_matches and not cand.ref.conv and cand.ref.src != "ref2" and not cand.coord_conflict)
    )
    ref_coord_agree = bool(
        ("sup:ref_coord_agree" in sig.supports and (char is None or (ref_matches and coord_matches)))
        or (ref_matches and coord_matches)
    )

    pair_clf_agree_t3 = bool("sup:pair_clf_agree" in sig.supports and char is None)
    pair_clf_oppose_t3 = bool("risk:pair_clf_oppose" in sig.risks and char is None)
    pair_clf_p_for_target = 0.0
    pair_clf_p_oppose = 0.0
    for pc in cand.pair_clf:
        p_lean = _pair_clf_oriented_p(pc)
        is_t3 = _is_real_int(pc.tier) and pc.tier >= 3
        if target and pc.lean == target:
            if is_t3:
                pair_clf_agree_t3 = True
            if p_lean is not None and p_lean > pair_clf_p_for_target:
                pair_clf_p_for_target = p_lean
        elif target and pc.lean and pc.lean != target and target in pc.pair:
            if is_t3:
                pair_clf_oppose_t3 = True
            if p_lean is not None and p_lean > pair_clf_p_oppose:
                pair_clf_p_oppose = p_lean

    ctx_layered_match = bool(target and cand.ctx.layered_char == target)
    ctx_layered_p = _finite_clamp(cand.ctx.layered_p, 0.0, 1.0) if ctx_layered_match else 0.0
    ctx_agree = bool(
        ("sup:ctx_agree" in sig.supports and (char is None or cand.ctx.char == target or ctx_layered_match))
        or (bool(target) and cand.ctx.char == target and cand.ctx.source == "context")
        or (ctx_layered_match and ctx_layered_p >= _CTX_LAYERED_STRONG_P)
    )

    jiazhu_three_agree = bool(
        ("sup:jiazhu_three_agree" in sig.supports and (char is None or lib_matches))
        or (
            sig.source.pos_status in ("jiazhu_a", "jiazhu_b")
            and lib_matches
            and (cand.ref.char or cand.coord) == target
        )
    )
    bar_ref_same = bool(
        ("sup:bar_ref_same" in sig.supports and (char is None or ref_matches))
        or (bool(target) and target in _BAR_CHARS and ref_matches)
    )
    iron_match = bool(
        "sup:iron_match" in sig.supports
        or (sig.source.channel == "iron" and not any(d.startswith("iron_") for d in sig.legacy_doubts))
    )

    ref_oppose = bool(target and cand.ref.char and cand.ref.char != target)
    coord_oppose = bool(target and cand.coord and not cand.coord_conflict and cand.coord != target)
    lib_oppose = bool(target and cand.lib_top and cand.lib_top != target)

    lib_gap_tiny = bool(
        cand.lib_gap is not None
        and not isinstance(cand.lib_gap, bool)
        and math.isfinite(float(cand.lib_gap))
        and float(cand.lib_gap) < _LIB_TINY_GAP
    )

    n_combo_risks = float(len(sig.risks & _COMBO_RISK_TAGS))
    n_soft_risks = float(len(sig.risks - _HARD_OR_LOCKED_RISK_TAGS - _COMBO_RISK_TAGS))

    has_near_form = bool("risk:near_form" in sig.risks or cand.group.in_never_match_family)
    has_variant_tie = bool(
        "risk:variant_tie" in sig.risks
        or "risk:guard_variant_tie" in sig.risks
        or "risk:context_variant_tie" in sig.risks
        or cand.lib_guard == "variant_tie"
    )
    has_iron_vs_coord = bool("risk:iron_vs_coord" in sig.risks)
    has_ref_only_form = bool("risk:ref_only_form" in sig.risks)
    has_group_flow_demote = bool(
        "risk:group_flow" in sig.risks or "risk:group_flow_variant_weak" in sig.risks
    )

    is_jiazhu = sig.source.pos_status in ("jiazhu_a", "jiazhu_b")
    is_page_last = bool(sig.source.is_page_last)
    is_alt_cut = sig.source.pos_status == "alt_cut"
    has_quality_hold_only = bool(sig.geom.quality_hold_only)
    has_trail_minus = any(act == "-" for _name, act, _ch, _chan in sig.legacy_trail)

    vec: dict[str, float] = {
        # Positive evidence
        "ind_count": float(independent_count(groups)),
        "has_human_direct": 1.0 if "HUMAN_DIRECT" in groups else 0.0,
        "has_member_vote": 1.0 if "MEMBER_VOTE" in groups else 0.0,
        "has_glyph_lib_ind": 1.0 if "GLYPH_LIB_IND" in groups else 0.0,
        "has_text_ref": 1.0 if "TEXT_REF" in groups else 0.0,
        "has_pair_clf": 1.0 if "PAIR_CLF" in groups else 0.0,
        "has_ai_judgment": 1.0 if "AI_JUDGMENT" in groups else 0.0,
        "has_group_solve": 1.0 if "GROUP_SOLVE" in groups else 0.0,
        "lib_human_same": 1.0 if lib_human_same else 0.0,
        "lib_strong_gap": 1.0 if lib_strong_gap else 0.0,
        "lib_top_cov": float(lib_top_cov),
        "lib_gap_clamped": float(lib_gap_clamped),
        "ref_exact": 1.0 if ref_exact else 0.0,
        "ref_coord_agree": 1.0 if ref_coord_agree else 0.0,
        "pair_clf_agree_t3": 1.0 if pair_clf_agree_t3 else 0.0,
        "pair_clf_p_for_target": float(pair_clf_p_for_target),
        "ctx_agree": 1.0 if ctx_agree else 0.0,
        "ctx_layered_p": float(ctx_layered_p),
        "jiazhu_three_agree": 1.0 if jiazhu_three_agree else 0.0,
        "bar_ref_same": 1.0 if bar_ref_same else 0.0,
        "iron_match": 1.0 if iron_match else 0.0,
        "lib_cand_count_self_log": float(lib_cand_count_self_log),
        # Negative risk / conflict
        "ref_oppose": 1.0 if ref_oppose else 0.0,
        "coord_oppose": 1.0 if coord_oppose else 0.0,
        "lib_oppose": 1.0 if lib_oppose else 0.0,
        "lib_origin_nonhuman": 1.0 if cand.lib_origin in ("auto", "ai", "voided", "unknown") else 0.0,
        "lib_origin_missing": 1.0 if cand.lib_origin == "missing" else 0.0,
        "lib_verdict_unsure": 1.0 if cand.lib_verdict == "unsure" else 0.0,
        "lib_verdict_diff": 1.0 if cand.lib_verdict == "diff" else 0.0,
        "lib_gap_tiny": 1.0 if lib_gap_tiny else 0.0,
        "pair_clf_oppose_t3": 1.0 if pair_clf_oppose_t3 else 0.0,
        "pair_clf_p_oppose": float(pair_clf_p_oppose),
        "n_soft_risks": float(n_soft_risks),
        "n_combo_risks": float(n_combo_risks),
        "has_near_form": 1.0 if has_near_form else 0.0,
        "has_variant_tie": 1.0 if has_variant_tie else 0.0,
        "has_iron_vs_coord": 1.0 if has_iron_vs_coord else 0.0,
        "has_ref_only_form": 1.0 if has_ref_only_form else 0.0,
        "has_group_flow_demote": 1.0 if has_group_flow_demote else 0.0,
        "is_jiazhu": 1.0 if is_jiazhu else 0.0,
        "is_page_last": 1.0 if is_page_last else 0.0,
        "is_alt_cut": 1.0 if is_alt_cut else 0.0,
        "has_quality_hold_only": 1.0 if has_quality_hold_only else 0.0,
        "has_trail_minus": 1.0 if has_trail_minus else 0.0,
        # Neutral context
        "book_has_glyph_lib": 1.0 if sig.source.has_glyph_lib else 0.0,
    }
    return vec


def extract_feature_vector_v2(
    sig: CellSignals,
    *,
    char: Optional[str] = None,
) -> dict[str, float]:
    """Dual-dimension v2 extractor: all v1 features + identity-vs-variant-form features."""
    vec = extract_feature_vector(sig, char=char)
    cand = sig.candidates
    target = _resolve_target_char(sig, char)
    self_ex = _is_self_exemplar(cand, sig.risks)

    lib_differs = bool(target and cand.lib_top and cand.lib_top != target)
    is_same_var_v = bool(
        lib_differs
        and (
            cand.lib_top_pair_kind == "V"
            or (cand.lib_top_same_variant is True and cand.lib_top_pair_kind != "C")
        )
    )
    lib_matches_or_v = bool(target and cand.lib_top and (cand.lib_top == target or is_same_var_v))
    variant_lib_usable = lib_matches_or_v and not self_ex
    variant_lib_top_cov = _finite_clamp(cand.lib_top_cov, 0.0, 1.0) if variant_lib_usable else 0.0
    variant_lib_human_same = bool(
        variant_lib_usable and cand.lib_origin == "human" and cand.lib_verdict == "same"
    )
    variant_form_policy_backed = bool(cand.form_policy and cand.form_policy in _BACKED_FORM_POLICIES)

    identity_lib_oppose = bool(lib_differs and not is_same_var_v)
    lib_gap_is_tiny = bool(
        cand.lib_gap is not None
        and not isinstance(cand.lib_gap, bool)
        and math.isfinite(float(cand.lib_gap))
        and float(cand.lib_gap) < _LIB_TINY_GAP
    )
    identity_lib_gap_tiny = bool(lib_gap_is_tiny and not is_same_var_v)

    pair_kind_is_c = bool(cand.lib_top_pair_kind == "C" or cand.ref_lib_pair_kind == "C")
    is_jp_new_form_conflict = bool(cand.jp_new_form_conflict)
    ref_is_conv_or_ref2 = bool(cand.ref.conv or cand.ref.src == "ref2")
    has_variant_tie_soft = bool(
        "risk:variant_tie" in sig.risks
        or "risk:simp_tie" in sig.risks
        or "risk:lib_tie_pair" in sig.risks
    )
    lib_cand_count_opp_thin = bool(
        cand.lib_cand_count_opp_min is not None
        and not isinstance(cand.lib_cand_count_opp_min, bool)
        and cand.lib_cand_count_opp_min < _OPP_THIN_COUNT
    )

    vec.update({
        "target_lib_same_variant_v": 1.0 if is_same_var_v else 0.0,
        "variant_lib_top_cov": float(variant_lib_top_cov),
        "variant_lib_human_same": 1.0 if variant_lib_human_same else 0.0,
        "variant_form_policy_backed": 1.0 if variant_form_policy_backed else 0.0,
        "identity_lib_oppose": 1.0 if identity_lib_oppose else 0.0,
        "identity_lib_gap_tiny": 1.0 if identity_lib_gap_tiny else 0.0,
        "pair_kind_is_c": 1.0 if pair_kind_is_c else 0.0,
        "is_jp_new_form_conflict": 1.0 if is_jp_new_form_conflict else 0.0,
        "ref_is_conv_or_ref2": 1.0 if ref_is_conv_or_ref2 else 0.0,
        "has_variant_tie_soft": 1.0 if has_variant_tie_soft else 0.0,
        "lib_cand_count_opp_thin": 1.0 if lib_cand_count_opp_thin else 0.0,
    })
    return vec


def extract_feature_vector_v3(
    sig: CellSignals,
    *,
    char: Optional[str] = None,
) -> dict[str, float]:
    """v3 extractor: all v2 features + 文意对别的字的把握（`ctx_layered_p_oppose`）。"""
    vec = extract_feature_vector_v2(sig, char=char)
    cand = sig.candidates
    target = _resolve_target_char(sig, char)
    lay, p = cand.ctx.layered_char, cand.ctx.layered_p
    oppose = 0.0
    if target and lay and p is not None and lay != target:
        grp = cand.ctx.layered_group
        if not grp or target in grp:
            oppose = _finite_clamp(p, 0.0, 1.0)
    vec["ctx_layered_p_oppose"] = float(oppose)
    return vec


def extract_feature_vector_for(
    sig: CellSignals,
    schema_version: str = FEATURE_SCHEMA_VERSION,
    *,
    char: Optional[str] = None,
) -> dict[str, float]:
    """Dispatch feature extraction for `schema_version` (`'v1'` or `'v2'`)."""
    if schema_version == FEATURE_SCHEMA_VERSION:
        return extract_feature_vector(sig, char=char)
    if schema_version == FEATURE_SCHEMA_VERSION_V2:
        return extract_feature_vector_v2(sig, char=char)
    if schema_version == FEATURE_SCHEMA_VERSION_V3:
        return extract_feature_vector_v3(sig, char=char)
    raise ValueError(
        f"Unsupported schema_version {schema_version!r}; expected one of {sorted(SUPPORTED_SCHEMA_VERSIONS)}"
    )


def _sigmoid(z: float) -> float:
    zc = max(-40.0, min(40.0, z))
    return 1.0 / (1.0 + math.exp(-zc))


def _interp_monotone(xs: tuple[float, ...], ys: tuple[float, ...], x: float) -> float:
    """Piecewise-linear monotone interpolation for non-decreasing `(xs, ys)`."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    # Binary search for rightmost index i with xs[i] <= x
    lo = 0
    hi = len(xs) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid
    x0, x1 = xs[lo], xs[hi]
    y0, y1 = ys[lo], ys[hi]
    if x1 <= x0:
        return y1
    t = (x - x0) / (x1 - x0)
    return y0 + t * (y1 - y0)


@dataclass(frozen=True, slots=True)
class CalibratedScorecard:
    """Pure-JSON monotonic linear scorecard + isotonic calibration."""

    schema_version: str = FEATURE_SCHEMA_VERSION
    bias: float = 0.0
    weights: tuple[tuple[str, float], ...] = ()
    calib_x: tuple[float, ...] = ()
    calib_y: tuple[float, ...] = ()
    threshold_p_error: float = 0.002
    metadata: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.schema_version not in SUPPORTED_SCHEMA_VERSIONS:
            raise ValueError(
                f"Unsupported schema_version {self.schema_version!r}; expected one of {sorted(SUPPORTED_SCHEMA_VERSIONS)}"
            )
        signs_map = feature_signs_for(self.schema_version)
        if isinstance(self.bias, bool) or not math.isfinite(float(self.bias)):
            raise ValueError(f"bias must be finite, got {self.bias!r}")
        if (
            isinstance(self.threshold_p_error, bool)
            or not math.isfinite(float(self.threshold_p_error))
            or not (0.0 <= float(self.threshold_p_error) <= 1.0)
        ):
            raise ValueError(f"threshold_p_error must be in [0, 1], got {self.threshold_p_error!r}")

        prev_name: Optional[str] = None
        for name, weight in self.weights:
            if name not in signs_map:
                raise ValueError(f"Unknown feature in scorecard weights: {name!r}")
            if prev_name is not None and name <= prev_name:
                raise ValueError(
                    f"Scorecard weights must be strictly sorted with unique feature names; "
                    f"got {name!r} after {prev_name!r}"
                )
            prev_name = name
            if isinstance(weight, bool) or not math.isfinite(float(weight)):
                raise ValueError(f"Weight for {name!r} must be finite, got {weight!r}")
            w = float(weight)
            sign = signs_map[name]
            if sign == 1 and w < 0.0:
                raise ValueError(
                    f"Monotonicity violation for {name!r} (sign=+1): weight must be >= 0, got {w}"
                )
            if sign == -1 and w > 0.0:
                raise ValueError(
                    f"Monotonicity violation for {name!r} (sign=-1): weight must be <= 0, got {w}"
                )

        if len(self.calib_x) != len(self.calib_y):
            raise ValueError(
                f"calib_x and calib_y must have equal length, got {len(self.calib_x)} vs {len(self.calib_y)}"
            )
        if self.calib_x:
            if len(self.calib_x) < 2:
                raise ValueError("Calibration curve must have at least 2 points when provided")
            for i, (xv, yv) in enumerate(zip(self.calib_x, self.calib_y)):
                if isinstance(xv, bool) or not math.isfinite(float(xv)):
                    raise ValueError(f"calib_x[{i}] must be finite, got {xv!r}")
                if isinstance(yv, bool) or not math.isfinite(float(yv)) or not (0.0 <= float(yv) <= 1.0):
                    raise ValueError(f"calib_y[{i}] must be in [0, 1], got {yv!r}")
                if i > 0:
                    if float(xv) < float(self.calib_x[i - 1]):
                        raise ValueError(
                            f"calib_x must be non-decreasing: calib_x[{i}]={xv} < calib_x[{i - 1}]={self.calib_x[i - 1]}"
                        )
                    if float(yv) < float(self.calib_y[i - 1]):
                        raise ValueError(
                            f"calib_y must be non-decreasing: calib_y[{i}]={yv} < calib_y[{i - 1}]={self.calib_y[i - 1]}"
                        )

        for k, v in self.metadata:
            if not isinstance(k, str) or not isinstance(v, str):
                raise ValueError(f"metadata entries must be (str, str), got ({k!r}, {v!r})")

    def calibrate_logit(self, logit: float) -> float:
        """Map raw linear logit to calibrated `P(correct | signals)` in `[0, 1]`."""
        if self.calib_x:
            p = _interp_monotone(self.calib_x, self.calib_y, logit)
            return max(0.0, min(1.0, p))
        return _sigmoid(logit)

    def to_dict(self) -> dict[str, Any]:
        """Serialize scorecard to canonical JSON-compatible dict."""
        return {
            "format": SCORECARD_FORMAT,
            "schema_version": self.schema_version,
            "bias": float(self.bias),
            "weights": {name: float(w) for name, w in self.weights},
            "calib": {
                "x": [float(v) for v in self.calib_x],
                "y": [float(v) for v in self.calib_y],
            },
            "threshold_p_error": float(self.threshold_p_error),
            "metadata": {k: v for k, v in sorted(self.metadata)},
        }

    def fingerprint(self) -> str:
        """Deterministic SHA-256 hex digest of canonical JSON representation."""
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CalibratedScorecard:
        """Deserialize and validate a `CalibratedScorecard` from a mapping."""
        fmt = data.get("format")
        if fmt is not None and fmt != SCORECARD_FORMAT:
            raise ValueError(f"Unsupported scorecard format {fmt!r}; expected {SCORECARD_FORMAT!r}")

        raw_weights = data.get("weights") or {}
        if isinstance(raw_weights, Mapping):
            weights = tuple((str(k), float(v)) for k, v in sorted(raw_weights.items()))
        else:
            weights = tuple(sorted((str(k), float(v)) for k, v in raw_weights))

        raw_calib = data.get("calib")
        if isinstance(raw_calib, Mapping):
            cx = tuple(float(v) for v in (raw_calib.get("x") or ()))
            cy = tuple(float(v) for v in (raw_calib.get("y") or ()))
        else:
            cx = tuple(float(v) for v in (data.get("calib_x") or ()))
            cy = tuple(float(v) for v in (data.get("calib_y") or ()))

        raw_meta = data.get("metadata") or {}
        if isinstance(raw_meta, Mapping):
            meta = tuple((str(k), str(v)) for k, v in sorted(raw_meta.items()))
        else:
            meta = tuple(sorted((str(k), str(v)) for k, v in raw_meta))

        return cls(
            schema_version=str(data.get("schema_version") or FEATURE_SCHEMA_VERSION),
            bias=float(data.get("bias", 0.0)),
            weights=weights,
            calib_x=cx,
            calib_y=cy,
            threshold_p_error=float(data.get("threshold_p_error", 0.002)),
            metadata=meta,
        )

    def save_json(self, path: str | Path) -> Path:
        """Write canonical formatted JSON to `path` and return the resolved Path."""
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return out

    @classmethod
    def load_json(cls, path: str | Path) -> CalibratedScorecard:
        """Load and validate a `CalibratedScorecard` from a JSON file."""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, Mapping):
            raise ValueError(f"Expected JSON object in {path}")
        return cls.from_dict(raw)


@dataclass(frozen=True, slots=True)
class ScoreContribution:
    """Single feature contribution (`delta = weight * value`) to the linear logit."""

    feature: str
    value: float
    weight: float
    delta: float


@dataclass(frozen=True, slots=True)
class ScoreTrace:
    """Interpretable per-cell scoring trace for `evidence.decision_trace`."""

    admit: bool
    p_error: float
    p_correct: float
    logit: float
    threshold_p_error: float
    top_positive: tuple[ScoreContribution, ...]
    top_negative: tuple[ScoreContribution, ...]
    blocked_by_rail: Optional[str] = None

    def to_compact_dict(self) -> dict[str, Any]:
        """Compact debug payload suitable for `evidence.decision_trace`."""
        return {
            "p_err": round(self.p_error, 6),
            "thr": self.threshold_p_error,
            "logit": round(self.logit, 3),
            "top_pos": [
                [c.feature, round(c.value, 4), round(c.delta, 4)]
                for c in self.top_positive
            ],
            "top_neg": [
                [c.feature, round(c.value, 4), round(c.delta, 4)]
                for c in self.top_negative
            ],
            "rail": self.blocked_by_rail,
        }


def score_features(
    features: Mapping[str, float],
    scorecard: CalibratedScorecard,
    *,
    rail_block: Optional[str] = None,
    top_k: int = 3,
) -> ScoreTrace:
    """Score an already-extracted feature dict with `scorecard` and optional Layer-1 `rail_block`."""
    logit = float(scorecard.bias)
    pos_contribs: list[ScoreContribution] = []
    neg_contribs: list[ScoreContribution] = []

    for feat, weight in scorecard.weights:
        raw_val = features.get(feat, 0.0)
        val = float(raw_val) if (raw_val is not None and math.isfinite(float(raw_val))) else 0.0
        delta = weight * val
        logit += delta
        if delta > 0.0:
            pos_contribs.append(ScoreContribution(feature=feat, value=val, weight=weight, delta=delta))
        elif delta < 0.0:
            neg_contribs.append(ScoreContribution(feature=feat, value=val, weight=weight, delta=delta))

    pos_contribs.sort(key=lambda c: (-c.delta, c.feature))
    neg_contribs.sort(key=lambda c: (c.delta, c.feature))

    p_correct = scorecard.calibrate_logit(logit)
    p_error = max(0.0, min(1.0, 1.0 - p_correct))
    admit = False if rail_block else (p_error <= scorecard.threshold_p_error)

    return ScoreTrace(
        admit=admit,
        p_error=p_error,
        p_correct=p_correct,
        logit=logit,
        threshold_p_error=scorecard.threshold_p_error,
        top_positive=tuple(pos_contribs[:top_k]),
        top_negative=tuple(neg_contribs[:top_k]),
        blocked_by_rail=rail_block,
    )


def score_cell(
    sig: CellSignals,
    scorecard: CalibratedScorecard,
    *,
    char: Optional[str] = None,
    rail_block: Optional[str] = None,
) -> ScoreTrace:
    """Score a `CellSignals` snapshot with `scorecard`.

    If `rail_block` is provided (from Layer-1 `LOCKED_HOLD` / `HARD_VETO`),
    `admit` is unconditionally `False`.
    """
    feats = extract_feature_vector_for(sig, scorecard.schema_version, char=char)
    return score_features(feats, scorecard, rail_block=rail_block)


__all__ = [
    "FEATURE_SCHEMA_VERSION",
    "FEATURE_SCHEMA_VERSION_V2",
    "SUPPORTED_SCHEMA_VERSIONS",
    "SCORECARD_FORMAT",
    "FeatureSpec",
    "FEATURE_SPECS",
    "FEATURE_SPECS_V2_EXTRA",
    "FEATURE_SPECS_V2",
    "schema_specs",
    "feature_signs",
    "feature_signs_for",
    "extract_feature_vector",
    "extract_feature_vector_v2",
    "extract_feature_vector_for",
    "CalibratedScorecard",
    "ScoreContribution",
    "ScoreTrace",
    "score_features",
    "score_cell",
]
