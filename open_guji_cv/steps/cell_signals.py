# -*- coding: utf-8 -*-
"""统一不可变格信号表（CellSignals，CV4 阶段 2B）。

严格按《CellSignals 与声明式策略引擎设计》§1 实现：
- 纯标准库 + `core.ruling_class`（零 numpy/torch/网络/中心库依赖）；
- 所有数据结构 `frozen=True, slots=True`，深层不可变、可哈希；
- 只描述「观测到什么事实」，不含放行结论、不修改任何输入对象；
- `independent_groups(cand, supports, risks)` 严格执行 5 条同源去重铁律：
  1. `ref` / `coord` / `note_lexicon` 同源折叠进 `TEXT_REF`；`coord_conflict=True` 时 `coord` 剔除不计票；
  2. `lib_origin in ("auto", "ai", "voided", "unknown")`（含 `auto_exemplar`）折叠进 `TEXT_REF`，不与整理本双计；
  3. `lib_top_cand_id` 或 `lib_matched_id` 命中 `lib_img_self`（或 `risk:solo_self_exemplar`）摘除，不计入 `GLYPH_LIB_IND`；
  4. `OCR_HINT` 永不计入独立组数；
  5. `pair_clf` 仅 `isinstance(tier, int) and not isinstance(tier, bool) and tier >= 3` 入 `PAIR_CLF`。
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Callable, Literal, Optional

from ..core.ruling_class import ruling_class_of_rec
from ..core.table_cols import is_table_col

RulingClass = Literal["user", "member", "ai", "seed", "machine"]
PinLevel = Literal["human", "member", "ai", "seed", "library", "unknown", "none"]
PosStatus = Literal["main", "jiazhu_a", "jiazhu_b", "table", "alt_cut", "excluded", "damaged"]
LibOrigin = Literal["human", "auto", "ai", "voided", "unknown", "missing"]
EvidenceGroup = Literal[
    "HUMAN_DIRECT",   # 用户亲裁直接看图（ruling_class == "user" 且 pin_level == "human"）
    "MEMBER_VOTE",    # 成员/读者票（ruling_class == "member"）
    "AI_JUDGMENT",    # AI 钉 / vis_ruling / llm_majority / context_layered
    "TEXT_REF",       # 整理本 align_ref / ref2 / conv / note_lexicon / coord / auto_exemplar（同源折叠）
    "GLYPH_LIB_IND",  # 独立人裁刻例支持的字形库（lib_origin == "human" 且非同图自证）
    "PAIR_CLF",       # 3b 异体/形近字对分类器（stage.pair, int tier >= 3）
    "GROUP_SOLVE",    # 字组统一求解（group_flow / book_knn / near_knn / p_ref）
    "OCR_HINT",       # OCR top1（永不计入独立放行票，仅作辅助/探测）
]

COUNTABLE_GROUPS: frozenset[str] = frozenset({
    "HUMAN_DIRECT",
    "MEMBER_VOTE",
    "AI_JUDGMENT",
    "TEXT_REF",
    "GLYPH_LIB_IND",
    "PAIR_CLF",
    "GROUP_SOLVE",
})

_NON_IND_LIB_ORIGINS: frozenset[str] = frozenset({"auto", "ai", "voided", "unknown"})
_VALID_PIN_LEVELS: frozenset[str] = frozenset({"human", "member", "ai", "seed", "library", "unknown", "none"})
_VALID_CELL_STATES: frozenset[str] = frozenset({"char", "blank", "occluded", "seal", "seg_bad", "non_char"})
_GEOM_FLAG_KEYS: tuple[str, ...] = (
    "flat_bar",
    "tall_box",
    "small_box",
    "noref_bar",
    "scratch_suspect",
    "foreign_hold",
    "quality_hold_only",
    "quality_hold_normal_h",
)
_LIB_STRONG_GAP = 0.03
_CTX_LAYERED_STRONG_P = 0.90
_PAIR_CLF_OPPOSE_MIN_P = 0.99
_BAR_CHARS: frozenset[str] = frozenset("一二三")
_FLAT_BAR_CHARS: frozenset[str] = frozenset("一二三丁")
_SEG_BOX_BAR_EXEMPT: frozenset[str] = frozenset({"frame_line", "split_pair", "sliver"})
_LIB_RELIANT_CHANNELS: frozenset[str] = frozenset({"ref_lib", "match_solo", "match_replace"})
_AI_AUTO_LIB_ORIGINS: frozenset[str] = frozenset({"ai", "auto", "voided"})

_REF_ONLY_PROBE_MAP: dict[str, str] = {
    "lib_alone": "probe:lib_alone",
    "lib_replaces_ref": "probe:lib_replaces_ref_src",
    "lib_over_ref": "probe:lib_over_ref_gap",
    "lib_other_near": "probe:lib_other_near",
    "near_pair_gap": "probe:near_pair_gap",
    "nonpair_gap": "probe:nonpair_gap",
    "auto_exemplar": "probe:ref_only_source",
    "no_level": "probe:lib_origin_no_level",
    "no_origin": "probe:lib_origin_no_origin",
    "lib_tie": "probe:ref_only_source",
}

_DOUBT_TO_RISK: dict[str, str] = {
    "excluded": "risk:excluded",
    "near_form": "risk:near_form",
    "solo_ctx_veto": "risk:solo_ctx_veto",
    "solo_coord_dissent": "risk:solo_coord_dissent",
    "solo_self_exemplar": "risk:solo_self_exemplar",
    "variant_indirect": "risk:variant_indirect",
    "coord_conflict": "risk:coord_conflict",
    "match_ref_diff": "risk:match_ref_diff",
    "match_ref_nm_gap": "risk:match_ref_nm_gap",
    "form_open": "risk:form_open",
    "replace_form": "risk:replace_form",
    "context_vs_ref": "risk:context_vs_ref",
    "context_blank_cell": "risk:context_blank_cell",
    "context_tall_cell": "risk:context_tall_cell",
    "context_garble_guard": "risk:context_garble_guard",
    "context_guard": "risk:context_guard",
    "context_variant_form": "risk:context_variant_tie",
    "context_page_end": "risk:context_page_end",
    "context_lib_dissent": "risk:context_lib_dissent",
    "ref_lib_diff": "risk:ref_lib_diff",
    "ref_lib_coord_dissent": "risk:ref_lib_coord_dissent",
    "ref_lib_variant": "risk:ref_lib_variant",
    "ref_lib_variant_indirect": "risk:ref_lib_variant_indirect",
    "ref_lib_variant_unsure": "risk:ref_lib_variant_unsure",
    "ref_ctx_lib_dissent": "risk:ref_ctx_lib_dissent",
    "ref_ctx_variant_form": "risk:ref_ctx_variant_form",
    "ref_hint_dissent": "risk:ref_hint_dissent",
    "ref_unsure_cov": "risk:ref_unsure_cov",
    "pure_meaning_pair": "risk:pure_meaning_pair",
    "iron_ex_missing": "risk:iron_ex_missing",
    "iron_vs_ref": "risk:iron_vs_ref",
    "iron_confusable_ref": "risk:iron_confusable_ref",
    "iron_vs_coord": "risk:iron_vs_coord",
    "iron_vs_ctx": "risk:iron_vs_ctx",
    "witness3_near_pair": "risk:witness3_near_pair",
    "witness3_top_oppose": "risk:witness3_top_oppose",
    "coord_fallback_top_oppose": "risk:coord_fallback_top_oppose",
    "ref_only_form": "risk:ref_only_form",
    "lib_tie_pair": "risk:lib_tie_pair",
    "pair_clf_opposite": "risk:pair_clf_opposite",
    "pair_clf_oppose": "risk:pair_clf_oppose",
    "no_exemplar": "risk:no_exemplar",
    "ctx_oppose": "risk:ctx_oppose",
    "human_unbound": "risk:human_unbound",
    "human_skip": "risk:human_skip",
    "evict_review": "risk:evict_review",
    "ai_veto": "risk:ai_veto",
    "ai_not_a_char": "risk:ai_veto",
    "ref_error_table": "risk:ref_error",
    "jiazhu_uneven": "risk:jiazhu_uneven",
    "seg_box": "risk:seg_box",
    "flat_bar": "risk:flat_bar",
    "tall_box": "risk:tall_box",
    "small_box": "risk:small_box",
    "noref_bar": "risk:noref_bar",
    "scratch_suspect": "risk:scratch_suspect",
    "foreign_hold": "risk:foreign_hold",
    "table_hold": "risk:table_hold",
    "glyph_timeout": "risk:glyph_timeout",
    "shadow_veto": "risk:shadow_veto",
    "seal_blank_flip": "risk:seal_blank_flip",
    "seal_channel_guard": "risk:seal_channel_guard",
    "blank_ink": "risk:blank_ink",
    "ref_lib_5b_veto": "risk:ref_lib_5b_veto",
    "symbol_review": "risk:symbol_review",
    "symbol_ref_blank": "risk:symbol_ref_blank",
    "symbol_shape": "risk:symbol_shape",
    "ring_guard": "risk:ring_guard",
    "stroke_veto": "risk:stroke_veto",
    "ref_error": "risk:ref_error",
    "ref_simplified": "risk:ref_simplified",
    "ink_mark": "risk:ink_mark",
    "open_set": "risk:open_set",
    "alt_hold": "risk:alt_hold",
    "alt_noref": "risk:alt_noref",
    "model_marks": "risk:model_marks",
    "merged_cell": "risk:merged_cell",
    "ref_conv": "risk:ref_conv",
    "model_ref_only": "risk:model_ref_only",
    "variant_direction": "risk:variant_direction",
    "rr_shape": "risk:rr_shape",
    "wu_shape": "risk:wu_shape",
    "hou_shape": "risk:hou_shape",
    "part_shape": "risk:part_shape",
    "pair_shape": "risk:pair_shape",
    "book_knn": "risk:book_knn",
    "near_knn": "risk:near_knn",
    "p_ref": "risk:p_ref",
    "fold": "risk:fold",
    "edge_pair": "risk:edge_pair",
    "rare_ref_sparse": "risk:rare_ref_sparse",
    "char_track": "risk:char_track",
    "pua_code": "risk:pua_code",
    "wenyi_cache": "risk:wenyi_cache",
    "seed_wenyi": "risk:seed_wenyi",
    "simp_tie": "risk:simp_tie",
    "ref_diff_hold": "risk:ref_diff_hold",
    "iron_near_pair": "risk:iron_near_pair",
    "near_pair_noref": "risk:near_pair_noref",
    "iron_noref": "risk:iron_noref",
    "group_flow_variant_weak": "risk:group_flow_variant_weak",
    "near_agree": "risk:near_agree",
    "rare_ref_wenyi": "risk:rare_ref_wenyi",
    "rare_ref_variant": "risk:rare_ref_variant",
    "follow_ref_skip_simplified": "risk:follow_ref_skip_simplified",
    "thin_side_hold": "risk:thin_side_hold",
}

_TRAIL_DEMOTE_ALIASES: dict[str, str] = {
    "ai_not_a_char": "ai_veto",
    "ref_error_table": "ref_error",
}

#: 不可被后续 trail "+" 覆盖的锁定闸门（与 admit_rules.LOCKED 保持一致）。
_LOCKED_TRAIL_GATES: frozenset[str] = frozenset({
    "vis_ruling",
    "human_unbound",
    "human_skip",
    "evict_review",
    "ai_veto",
    "table_hold",
})

#: 早期通道尝试或纯来历说明留下的疑问码：若格已被后续通道正式放行（admit=True）且未落 trail "-"，
#: engine 不得把这些历史标签当成拦截型 SOFT_RISK 回溯打回待审；待审格（admit=False）仍保留全量 risk 标签。
_EARLY_CHANNEL_DOUBTS: frozenset[str] = frozenset({
    "match_ref_diff",
    "ref_lib_diff",
    "variant_indirect",
    "ref_lib_variant",
    "ref_lib_variant_indirect",
    "ref_lib_variant_unsure",
    "ref_ctx_lib_dissent",
    "ref_hint_dissent",
    "ref_unsure_cov",
    "ref_lib_coord_dissent",
    "context_page_end",
    "context_lib_dissent",
    "context_vs_ref",
    "context_garble_guard",
    "context_guard",
    "context_blank_cell",
    "context_tall_cell",
    "iron_vs_ref",
    "iron_vs_ctx",
    "iron_confusable_ref",
    "iron_ex_missing",
    "solo_ctx_veto",
    "solo_coord_dissent",
    "replace_form",
    "pure_meaning_pair",
})


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _is_real_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _parse_cell_id(cell_id: str) -> tuple[int, int, int, Optional[str]]:
    """从 `book:page:col:slot[a|b]` 安全解析 `(page, col, slot, sub)`。"""
    parts = (cell_id or "").split(":")
    page = col = slot = 0
    sub: Optional[str] = None
    if len(parts) >= 4:
        try:
            page = int(parts[1])
        except ValueError:
            page = 0
        try:
            col = int(parts[2])
        except ValueError:
            col = 0
        raw_slot = parts[3]
        if raw_slot and raw_slot[-1] in ("a", "b") and raw_slot[:-1].isdigit():
            slot = int(raw_slot[:-1])
            sub = raw_slot[-1]
        else:
            try:
                slot = int(raw_slot)
            except ValueError:
                slot = 0
    return page, col, slot, sub


def _norm_pin_level(val: Any) -> PinLevel:
    s = str(val).strip().lower() if val is not None else "none"
    return s if s in _VALID_PIN_LEVELS else "unknown"  # type: ignore[return-value]


def _norm_origin(val: Any) -> LibOrigin:
    if val is None or val == "":
        return "missing"
    s = str(val).strip().lower()
    if s in ("human", "auto", "ai", "voided", "unknown", "missing"):
        return s  # type: ignore[return-value]
    if s in ("align", "match", "context"):
        return "auto"
    if s in ("model", "machine"):
        return "ai"
    return "unknown"


def _has_field(obj: Any, key: str) -> bool:
    if obj is None:
        return False
    if isinstance(obj, dict):
        return key in obj
    return hasattr(obj, key)


def strip_borrow_prefix(key_id: str) -> Optional[str]:
    """若 `key_id` 带借库工作区前缀 `<ws>:<bare_id>`（如 `988g3f0wsu:v2:1:2:3:4`），返回去前缀后的裸 ID，否则返回 None。"""
    if ":" not in key_id:
        return None
    prefix, rest = key_id.split(":", 1)
    if not prefix or not rest:
        return None
    if (
        rest.startswith(("v1:", "v2:"))
        or (rest.startswith("r") and len(rest) >= 2 and (rest[1].isdigit() or rest[1] == ":"))
        or rest.count(":") >= 3
    ):
        return rest
    return None


def lookup_origin(origins: dict[str, str] | None, key_id: Optional[str]) -> Optional[str]:
    """在 `origins` 中查刻例来源：精确命中优先，未中时安全剥离借库 `<ws>:` 前缀回退一次。"""
    if not origins or not key_id:
        return None
    val = origins.get(key_id)
    if val is not None:
        return val
    bare = strip_borrow_prefix(key_id)
    if bare is not None:
        return origins.get(bare)
    return None


@dataclass(frozen=True, slots=True)
class SourceInfo:
    """格子来源与位置语义（唯一真源：core.ruling_class）。"""

    ruling_class: RulingClass
    pin_level: PinLevel = "none"
    pos_status: PosStatus = "main"
    channel: Optional[str] = None
    provenance: str = ""
    has_glyph_lib: bool = True
    seed_event: Optional[str] = None
    alt_id: Optional[str] = None
    is_page_last: bool = False


@dataclass(frozen=True, slots=True)
class GeomFlags:
    """来自独立 4c `cell_state` 产品（PageCellState/CellStateRec）与几何检测的只读格况。"""

    state: Literal["char", "blank", "occluded", "seal", "seg_bad", "non_char"] = "char"
    occluded: bool = False
    occluded_density: Optional[float] = None
    occluded_via: Optional[str] = None
    seal_blank: bool = False
    seal_score: Optional[float] = None
    seg_box_reasons: tuple[str, ...] = ()
    ink_flags: tuple[str, ...] = ()
    speck_half: bool = False
    jiazhu_uneven: bool = False
    ref_blank: bool = False
    header_line: Optional[str] = None
    flat_bar: bool = False
    tall_box: bool = False
    small_box: bool = False
    noref_bar: bool = False
    scratch_suspect: bool = False
    foreign_ink: bool = False
    quality_hold_only: bool = False
    quality_hold_normal_h: bool = False


@dataclass(frozen=True, slots=True)
class CandidateRef:
    """整理本/对位候选快照。"""

    char: Optional[str] = None
    kind: Optional[str] = None
    src: Optional[str] = None
    conv: bool = False
    hint: Optional[str] = None
    note_lexicon: Optional[str] = None


@dataclass(frozen=True, slots=True)
class CandidateCtx:
    """Step6 / context_layered 上下文信号。"""

    char: Optional[str] = None
    source: Optional[str] = None
    margin: Optional[float] = None
    layered_char: Optional[str] = None
    layered_p: Optional[float] = None
    layered_group: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CandidatePairClf:
    """3b 字对分类器（glyph_match.stage.pair）终判记录。"""

    pair: str
    lean: Optional[str] = None
    tier: Optional[int] = None
    p: Optional[float] = None
    raw_tier: Optional[str] = None
    char: Optional[str] = None
    pair_kind: Optional[Literal["diff", "same"]] = None
    p_min: Optional[float] = None
    clf: Optional[str] = None
    contract_eligible: Optional[bool] = None
    contract_reason: Optional[str] = None


@dataclass(frozen=True, slots=True)
class CandidateGroup:
    """字组统一求解与近形登记信息。"""

    group_id: Optional[str] = None
    group_type: Optional[Literal["variant", "near", "wenyi", "jys"]] = None
    solve_char: Optional[str] = None
    solve_margin: Optional[float] = None
    in_never_match_family: bool = False
    pure_meaning_pair: bool = False
    registered_tie_pair: bool = False


@dataclass(frozen=True, slots=True)
class CandidateSnapshot:
    """全渠道候选字与原始置信度（只读快照，不带判决）。"""

    lib_top: Optional[str] = None
    lib_top_cov: Optional[float] = None
    lib_top2: Optional[str] = None
    lib_top2_cov: Optional[float] = None
    lib_gap: Optional[float] = None
    lib_verdict: Optional[str] = None
    lib_wmax: Optional[float] = None
    lib_guard: Optional[str] = None
    lib_matched_id: Optional[str] = None
    lib_top_cand_id: Optional[str] = None
    lib_origin: LibOrigin = "missing"
    lib_img_self: tuple[str, ...] = ()
    lib_img_self_checked: bool = False
    lib_near_shape_pair: tuple[str, ...] = ()
    lib_top_in_cands_chars: tuple[str, ...] = ()
    lib_cand_count_self: Optional[int] = None
    lib_cand_count_opp_min: Optional[int] = None
    ref: CandidateRef = field(default_factory=CandidateRef)
    coord: Optional[str] = None
    coord_conflict: bool = False
    ctx: CandidateCtx = field(default_factory=CandidateCtx)
    pair_clf: tuple[CandidatePairClf, ...] = ()
    group: CandidateGroup = field(default_factory=CandidateGroup)
    ocr_top1: Optional[str] = None
    ocr_top1_prob: Optional[float] = None
    lib_is_borrowed: bool = False
    r5_top1: Optional[str] = None
    r5_top1_score: Optional[float] = None
    ref_lib_count: Optional[int] = None
    shadow_veto_pick: Optional[str] = None
    lib_top_pair_kind: Optional[Literal["V", "C"]] = None
    lib_top_same_variant: Optional[bool] = None
    ref_lib_pair_kind: Optional[Literal["V", "C"]] = None
    form_policy: Optional[str] = None
    jp_new_form_conflict: bool = False


@dataclass(frozen=True, slots=True)
class CellSignals:
    """单格不可变信号快照：CellSignals → PolicyEngine 的唯一输入契约。"""

    cell_id: str
    page: int
    col: int
    slot: int
    sub: Optional[str]
    source: SourceInfo
    geom: GeomFlags
    candidates: CandidateSnapshot
    supports: frozenset[str] = frozenset()
    risks: frozenset[str] = frozenset()
    probes: frozenset[str] = frozenset()
    support_groups_for: tuple[tuple[str, frozenset[str]], ...] = ()
    legacy_doubts: tuple[str, ...] = ()
    legacy_trail_base: Optional[tuple[bool, Optional[str], Optional[str]]] = None
    legacy_trail: tuple[tuple[str, str, Optional[str], Optional[str]], ...] = ()

    def groups_for(self, ch: str) -> frozenset[str]:
        for c, gs in self.support_groups_for:
            if c == ch:
                return gs
        return frozenset()

    def independent_count(self, ch: str) -> int:
        return independent_count(self.groups_for(ch))


def independent_count(groups: frozenset[str]) -> int:
    """真正独立的证据源组数（严格排除 OCR_HINT）。"""
    return len(groups & COUNTABLE_GROUPS)


def _is_lib_self_exemplar(cand: CandidateSnapshot, risks: frozenset[str]) -> bool:
    if "risk:solo_self_exemplar" in risks:
        return True
    if not cand.lib_img_self:
        return False
    self_set = frozenset(cand.lib_img_self)
    return bool(
        (cand.lib_top_cand_id and cand.lib_top_cand_id in self_set)
        or (cand.lib_matched_id and cand.lib_matched_id in self_set)
    )


def _pair_clf_active_rivals(cand: CandidateSnapshot, target_char: str) -> frozenset[str]:
    """Return competing characters distinct from `target_char` surfaced by this cell's channels."""
    rivals: set[str] = set()
    for ch in (
        cand.lib_top,
        cand.lib_top2,
        cand.ref.char,
        None if cand.coord_conflict else cand.coord,
        cand.ctx.char,
        cand.ctx.layered_char,
        cand.group.solve_char,
    ):
        if ch and ch != target_char:
            rivals.add(ch)
    for ch in cand.lib_near_shape_pair:
        if ch and ch != target_char:
            rivals.add(ch)
    return frozenset(rivals)


def _pair_clf_qualifies(
    pc: CandidatePairClf,
    cand: CandidateSnapshot,
    target_char: Optional[str],
) -> bool:
    """True iff `pc` is a tier>=3 non-context decision that passed p_min (`char`) and matches this cell's active pair."""
    if not target_char or not _is_real_int(pc.tier) or pc.tier < 3:
        return False
    if len(pc.pair) != 2 or pc.pair[0] == pc.pair[1]:
        return False
    # `lean` is emitted even below p_min / NO_GIVE; only `char` confirms the threshold passed.
    if not pc.char or pc.char != target_char or pc.char not in pc.pair:
        return False
    other = pc.pair[0] if target_char == pc.pair[1] else pc.pair[1]
    rivals = _pair_clf_active_rivals(cand, target_char)
    for other_pc in cand.pair_clf:
        if other_pc.raw_tier == "context" and len(other_pc.pair) == 2 and target_char in other_pc.pair:
            ctx_other = other_pc.pair[0] if target_char == other_pc.pair[1] else other_pc.pair[1]
            if not rivals or ctx_other in rivals:
                return False
    if rivals and other not in rivals:
        return False
    return True


def independent_groups(
    cand: CandidateSnapshot,
    supports: frozenset[str] = frozenset(),
    risks: frozenset[str] = frozenset(),
    *,
    char: Optional[str] = None,
) -> frozenset[str]:
    """按 §1.2 同源去重铁律返回独立证据组集合（永不包含 `OCR_HINT`）。

    传入 `char` 时只计算支持该候选字的独立证据组；未传时汇总本快照中所有有效证据组。
    """
    groups: set[str] = set()

    def _match(val: Optional[str]) -> bool:
        return bool(val) and (char is None or val == char)

    # 1. 人工直裁 / 成员票
    if "sup:user_pin" in supports:
        groups.add("HUMAN_DIRECT")
    if "sup:member_pin" in supports:
        groups.add("MEMBER_VOTE")

    # 2. AI 判断（AI 钉 / vis_ruling / context_layered / dmap.context / pair_clf tier="context" 同组折叠）
    if "sup:ai_pin" in supports or "sup:ctx_agree" in supports:
        groups.add("AI_JUDGMENT")
    elif _match(cand.ctx.char) and cand.ctx.source == "context":
        groups.add("AI_JUDGMENT")
    elif _match(cand.ctx.layered_char) and cand.ctx.layered_p is not None and cand.ctx.layered_p >= _CTX_LAYERED_STRONG_P:
        groups.add("AI_JUDGMENT")
    elif any(pc.raw_tier == "context" and _match(pc.lean) for pc in cand.pair_clf):
        groups.add("AI_JUDGMENT")

    # 3. 文本参照层（ref / coord / note_lexicon 同源折叠；coord_conflict 剔除）
    if _match(cand.ref.char):
        groups.add("TEXT_REF")
    if not cand.coord_conflict and _match(cand.coord):
        groups.add("TEXT_REF")
    if _match(cand.ref.note_lexicon):
        groups.add("TEXT_REF")

    # 4. 字形库（摘自证；auto/ai/voided/unknown 不独立、且不得冒充 TEXT_REF；missing 不计入任何组；
    #    verdict 为 unsure/diff 且 gap 缺失或 < 0.03 不得授予 GLYPH_LIB_IND）
    if _match(cand.lib_top) and not _is_lib_self_exemplar(cand, risks):
        if cand.lib_origin == "human" and not (
            cand.lib_verdict in ("unsure", "diff")
            and (cand.lib_gap is None or cand.lib_gap < _LIB_STRONG_GAP)
        ):
            groups.add("GLYPH_LIB_IND")

    # 5. 3b 字对分类器（仅 int tier >= 3、已过 p_min（char 非空）且命中本格混淆对入 PAIR_CLF）
    if any(_pair_clf_qualifies(pc, cand, pc.char if char is None else char) for pc in cand.pair_clf):
        groups.add("PAIR_CLF")

    # 6. 字组统一求解
    if _match(cand.group.solve_char) and (cand.group.solve_margin is None or cand.group.solve_margin > 0):
        groups.add("GROUP_SOLVE")

    # 7. OCR_HINT 永不计入独立组数
    groups.discard("OCR_HINT")
    return frozenset(groups & COUNTABLE_GROUPS)


def _extract_geom(
    cell_id: str,
    col: int,
    slot: int,
    sub: Optional[str],
    cstate_rec: Any,
    cstate_page: Any,
    doubts: tuple[str, ...],
) -> GeomFlags:
    cs_ev = _get(cstate_rec, "evidence") or {}
    if not isinstance(cs_ev, dict):
        cs_ev = {}

    raw_state = str(_get(cstate_rec, "state") or "char")
    state = raw_state if raw_state in _VALID_CELL_STATES else "char"

    occ_ev = cs_ev.get("occluded") if isinstance(cs_ev.get("occluded"), dict) else None
    occ_page = (_get(cstate_page, "occluded") or {}).get(cell_id) if cstate_page is not None else None
    occluded = bool(occ_ev) or bool(occ_page) or state == "occluded"
    occ_density: Optional[float] = None
    occ_via: Optional[str] = None
    if occ_ev:
        if occ_ev.get("density") is not None:
            occ_density = float(occ_ev["density"])
        occ_via = occ_ev.get("src")
    elif isinstance(occ_page, (list, tuple)) and occ_page:
        if occ_page[0] is not None:
            occ_density = float(occ_page[0])
        if len(occ_page) >= 3 and occ_page[2] is not None:
            occ_via = str(occ_page[2])

    sb_ev = cs_ev.get("seal_blank") if isinstance(cs_ev.get("seal_blank"), dict) else None
    seal_score: Optional[float] = None
    seal_blank = bool(sb_ev) or state == "seal"
    if sb_ev and sb_ev.get("seal_score") is not None:
        seal_score = float(sb_ev["seal_score"])
    elif cstate_page is not None:
        sub_s = sub or ""
        for item in _get(cstate_page, "seal_blank") or ():
            if isinstance(item, dict) and item.get("col") == col and item.get("slot") == slot and (item.get("sub") or "") == sub_s:
                seal_blank = True
                if item.get("seal_score") is not None:
                    seal_score = float(item["seal_score"])
                break

    seg_reasons: list[str] = []
    if isinstance(cs_ev.get("seg_box"), (list, tuple)):
        seg_reasons.extend(str(x) for x in cs_ev["seg_box"])
    if cstate_page is not None:
        pg_seg = (_get(cstate_page, "seg_box") or {}).get(cell_id)
        if isinstance(pg_seg, (list, tuple)):
            for x in pg_seg:
                sx = str(x)
                if sx not in seg_reasons:
                    seg_reasons.append(sx)

    ink_list: list[str] = []
    if isinstance(cs_ev.get("ink"), (list, tuple, set)):
        ink_list.extend(str(x) for x in cs_ev["ink"])
    if cstate_page is not None:
        pg_ink = (_get(cstate_page, "ink_flags") or {}).get(cell_id)
        if isinstance(pg_ink, (list, tuple, set)):
            for x in pg_ink:
                sx = str(x)
                if sx not in ink_list:
                    ink_list.append(sx)

    speck_half = bool(cs_ev.get("speck_half"))
    if not speck_half and cstate_page is not None:
        speck_half = cell_id in (_get(cstate_page, "speck_half") or ())

    jiazhu_uneven = "jiazhu_uneven" in doubts
    if not jiazhu_uneven and cstate_page is not None:
        spans = (_get(cstate_page, "jiazhu_uneven") or {}).get(str(col)) or ()
        for sp in spans:
            if isinstance(sp, (list, tuple)) and len(sp) == 2 and sp[0] <= slot <= sp[1]:
                jiazhu_uneven = True
                break

    header_line: Optional[str] = None
    if cstate_page is not None:
        hl_map = _get(cstate_page, "header_lines") or {}
        raw_hl = hl_map.get(str(col)) if isinstance(hl_map, dict) else None
        if raw_hl is not None:
            header_line = str(raw_hl)

    gflags: set[str] = set()
    if isinstance(cs_ev.get("geom_flags"), (list, tuple, set)):
        gflags.update(str(x) for x in cs_ev["geom_flags"])
    if cstate_page is not None:
        pg_gf = (_get(cstate_page, "geom_flags") or {}).get(cell_id)
        if isinstance(pg_gf, (list, tuple, set)):
            gflags.update(str(x) for x in pg_gf)

    return GeomFlags(
        state=state,  # type: ignore[arg-type]
        occluded=occluded,
        occluded_density=occ_density,
        occluded_via=occ_via,
        seal_blank=seal_blank,
        seal_score=seal_score,
        seg_box_reasons=tuple(seg_reasons),
        ink_flags=tuple(sorted(set(ink_list))),
        speck_half=speck_half,
        jiazhu_uneven=jiazhu_uneven,
        ref_blank=bool(cs_ev.get("ref_blank")),
        header_line=header_line,
        flat_bar=("flat_bar" in gflags) or ("flat_bar" in doubts),
        tall_box=("tall_box" in gflags) or ("tall_box" in doubts),
        small_box=("small_box" in gflags) or ("small_box" in doubts),
        noref_bar=("noref_bar" in gflags) or ("noref_bar" in doubts),
        scratch_suspect=("scratch_suspect" in gflags) or ("scratch_suspect" in doubts),
        foreign_ink=("foreign_hold" in gflags) or ("foreign_hold" in doubts),
        quality_hold_only=("quality_hold_only" in gflags),
        quality_hold_normal_h=("quality_hold_normal_h" in gflags),
    )


def _extract_candidates(
    ev: dict[str, Any],
    *,
    gm_rec: Any,
    align_rec: Any,
    ctx_rec: Any,
    ledger_rec: Any,
    origins: dict[str, str] | None,
    coord_char: Optional[str],
    coord_conflict: bool,
    layered_rec: Any,
    ocr_rec: Any,
    keben_counts: dict[str, int] | None,
    pair_contracts: dict[str, Any] | None = None,
    rare_rec: Any = None,
) -> CandidateSnapshot:
    cands = _get(gm_rec, "candidates") or ()
    lib_top: Optional[str] = None
    lib_top_cov: Optional[float] = None
    lib_top2: Optional[str] = None
    lib_top2_cov: Optional[float] = None
    lib_gap: Optional[float] = None
    cand_chars: list[str] = []
    if isinstance(cands, (list, tuple)) and cands:
        c0 = cands[0]
        if isinstance(c0, (list, tuple)) and len(c0) >= 2:
            lib_top = c0[0]
            lib_top_cov = float(c0[1])
        if len(cands) > 1 and isinstance(cands[1], (list, tuple)) and len(cands[1]) >= 2:
            lib_top2 = cands[1][0]
            lib_top2_cov = float(cands[1][1])
            if lib_top_cov is not None:
                lib_gap = round(lib_top_cov - lib_top2_cov, 4)
        for c in cands[:10]:
            if isinstance(c, (list, tuple)) and c and c[0]:
                cand_chars.append(str(c[0]))

    led = ledger_rec if isinstance(ledger_rec, dict) else (ev.get("ledger") if isinstance(ev.get("ledger"), dict) else None)
    led_lib = led.get("lib") if isinstance(led, dict) and isinstance(led.get("lib"), (list, tuple)) else None
    if lib_top is None and led_lib and len(led_lib) >= 2:
        lib_top = led_lib[0]
        lib_top_cov = float(led_lib[1]) if led_lib[1] is not None else None

    lib_matched_id = _get(gm_rec, "matched_id")
    lib_top_cand_id = _get(gm_rec, "cand_id")
    if not lib_top_cand_id:
        ci = _get(gm_rec, "cand_ids") or ()
        if isinstance(ci, (list, tuple)) and ci and cands and len(ci) == len(cands) and ci[0]:
            lib_top_cand_id = str(ci[0])

    raw_origin: Any = None
    key_id = lib_top_cand_id or lib_matched_id
    if origins and key_id:
        raw_origin = lookup_origin(origins, str(key_id))
    if raw_origin is None and led_lib and len(led_lib) >= 3:
        raw_origin = led_lib[2]
    if raw_origin is None and isinstance(ev.get("lib_origin"), str):
        raw_origin = ev["lib_origin"]
    lib_origin = _norm_origin(raw_origin)

    raw_img_self = ev.get("lib_img_self")
    if raw_img_self is None and gm_rec is not None:
        raw_img_self = _get(gm_rec, "img_self")
    lib_img_self_checked = raw_img_self is not None or bool(ev.get("lib_img_self_checked"))
    if isinstance(raw_img_self, (list, tuple, set)):
        lib_img_self = tuple(str(x) for x in raw_img_self)
    elif isinstance(raw_img_self, str) and raw_img_self:
        lib_img_self = (raw_img_self,)
    else:
        lib_img_self = ()

    ns = _get(gm_rec, "near_shape") or {}
    ns_pair_raw = _get(ns, "pair") if isinstance(ns, dict) else None
    if isinstance(ns_pair_raw, (list, tuple)):
        lib_near_shape_pair = tuple(str(x) for x in ns_pair_raw if x)
    elif isinstance(ns_pair_raw, str) and ns_pair_raw:
        lib_near_shape_pair = tuple(ns_pair_raw)
    else:
        lib_near_shape_pair = ()

    # ref
    ref_char = _get(align_rec, "align_char")
    if ref_char is None and isinstance(led, dict) and isinstance(led.get("ref"), (list, tuple)) and led["ref"]:
        ref_char = led["ref"][0]
    ref_kind = _get(align_rec, "align_op")
    if ref_kind is None and isinstance(led, dict) and isinstance(led.get("ref"), (list, tuple)) and len(led["ref"]) >= 2:
        ref_kind = led["ref"][1]
    ref_src = _get(align_rec, "src") or ("ref" if ref_char else None)
    ref_conv = bool(_get(align_rec, "conv"))
    ref_hint = _get(align_rec, "ref_hint")
    note_lexicon = ev.get("note_lexicon") or _get(align_rec, "note_lexicon")

    ref_snap = CandidateRef(
        char=ref_char,
        kind=ref_kind,
        src=ref_src,
        conv=ref_conv,
        hint=ref_hint,
        note_lexicon=note_lexicon,
    )

    eff_coord = coord_char
    if eff_coord is None and align_rec is not None:
        eff_coord = _get(align_rec, "coord_char") or _get(align_rec, "ref_char")
    eff_coord_conflict = bool(coord_conflict or _get(align_rec, "coord_conflict") or ev.get("coord_conflict"))

    # ctx / context_layered
    ctx_char = _get(ctx_rec, "char")
    ctx_source = _get(ctx_rec, "source")
    raw_ctx_margin = _get(ctx_rec, "margin")
    ctx_margin = float(raw_ctx_margin) if raw_ctx_margin is not None else None
    lay_char = _get(layered_rec, "char")
    raw_lay_p = _get(layered_rec, "p")
    lay_p = float(raw_lay_p) if raw_lay_p is not None else None
    raw_lay_group = _get(layered_rec, "group") or ()
    if isinstance(raw_lay_group, (list, tuple)):
        lay_group = tuple(str(x) for x in raw_lay_group)
    elif isinstance(raw_lay_group, str):
        # context_layered 写的是字组串（如 "日曰"），按字拆开；此前被当成非序列丢成 ()
        lay_group = tuple(raw_lay_group)
    else:
        lay_group = ()
    ctx_snap = CandidateCtx(
        char=ctx_char,
        source=ctx_source,
        margin=ctx_margin,
        layered_char=lay_char,
        layered_p=lay_p,
        layered_group=lay_group,
    )

    # pair_clf (stage.pair)
    stage = _get(gm_rec, "stage") or {}
    raw_pairs = _get(stage, "pair") if isinstance(stage, dict) else ()
    pair_rows: list[CandidatePairClf] = []
    for row in raw_pairs or ():
        if not isinstance(row, dict):
            continue
        p_str = str(row.get("pair") or "")
        if not p_str:
            continue
        rt = row.get("tier")
        tier_int: Optional[int] = rt if _is_real_int(rt) else None
        raw_tier_s = None if rt is None else str(rt)
        rp = row.get("p")
        raw_kind = row.get("kind")
        pair_kind: Optional[Literal["diff", "same"]] = raw_kind if raw_kind in ("diff", "same") else None
        raw_ch = row.get("char")
        ch_val = str(raw_ch) if isinstance(raw_ch, str) and raw_ch else None
        p_min_val = float(row["p_min"]) if row.get("p_min") is not None else None
        clf_val = str(row["clf"]) if row.get("clf") else None
        c_elig: Optional[bool] = None
        c_reason: Optional[str] = None
        pk_norm = "".join(sorted((p_str[0], p_str[1:]))) if len(p_str) >= 2 else p_str
        c_obj = pair_contracts.get(pk_norm) if (pair_contracts and pk_norm in pair_contracts) else None
        if c_obj is None and isinstance(row.get("th"), dict):
            try:
                from ..groups.pair_clf_contract import evaluate_pair_contract
                c_obj = evaluate_pair_contract(pk_norm, {"tier": rt, "p_min": p_min_val, "kind": raw_kind, "th": row["th"]}, clf_val or "")
            except Exception:
                c_obj = None
        if c_obj is not None:
            ck = _get(c_obj, "kind")
            if ck in ("diff", "same"):
                pair_kind = ck  # type: ignore[assignment]
            cp_min = _get(c_obj, "p_min")
            if cp_min is not None:
                p_min_val = float(cp_min)
            c_clf = _get(c_obj, "clf")
            if c_clf:
                clf_val = str(c_clf)
            raw_el = _get(c_obj, "eligible_standalone")
            if raw_el is not None:
                c_elig = bool(raw_el)
            raw_rs = _get(c_obj, "reason")
            if raw_rs:
                c_reason = str(raw_rs)
        pair_rows.append(
            CandidatePairClf(
                pair=p_str,
                lean=row.get("lean"),
                tier=tier_int,
                p=float(rp) if rp is not None else None,
                raw_tier=raw_tier_s,
                char=ch_val,
                pair_kind=pair_kind,
                p_min=p_min_val,
                clf=clf_val,
                contract_eligible=c_elig,
                contract_reason=c_reason,
            )
        )

    # group
    gf = ev.get("group_flow") if isinstance(ev.get("group_flow"), dict) else {}
    raw_gt = gf.get("type")
    gt = raw_gt if raw_gt in ("variant", "near", "wenyi", "jys") else None
    raw_gm = gf.get("margin")
    group_snap = CandidateGroup(
        group_id=gf.get("group"),
        group_type=gt,  # type: ignore[arg-type]
        solve_char=gf.get("char"),
        solve_margin=float(raw_gm) if raw_gm is not None else None,
        in_never_match_family=bool(ev.get("near_form")) or bool(lib_near_shape_pair),
        pure_meaning_pair=bool(ev.get("pure_meaning_pair")),
        registered_tie_pair=isinstance(ev.get("lib_tie_pair"), dict),
    )

    # ocr
    ocr_top1: Optional[str] = None
    ocr_top1_prob: Optional[float] = None
    topk = _get(ocr_rec, "topk") or _get(ocr_rec, "cands") or ()
    if isinstance(topk, (list, tuple)) and topk and isinstance(topk[0], (list, tuple)) and len(topk[0]) >= 2:
        ocr_top1 = topk[0][0]
        ocr_top1_prob = float(topk[0][1])

    # 5b rare_candidates (second visual channel across books without glyph_ocr)
    r5_top1: Optional[str] = None
    r5_top1_score: Optional[float] = None
    r5_cands = _get(rare_rec, "candidates") or _get(rare_rec, "cands") or ()
    if isinstance(r5_cands, (list, tuple)) and r5_cands:
        rc0 = r5_cands[0]
        if isinstance(rc0, dict):
            r5_top1 = rc0.get("char") or None
            raw_s = rc0.get("score") if rc0.get("score") is not None else rc0.get("prob")
            if raw_s is not None:
                r5_top1_score = float(raw_s)
        elif isinstance(rc0, (list, tuple)) and len(rc0) >= 2:
            r5_top1 = rc0[0] or None
            if rc0[1] is not None:
                r5_top1_score = float(rc0[1])

    lib_via = str(_get(gm_rec, "via") or "")
    lib_is_borrowed = lib_via.startswith("borrowed:")
    sv_ev = ev.get("shadow_veto") if isinstance(ev.get("shadow_veto"), dict) else None
    shadow_veto_pick = str(sv_ev["pick"]) if (sv_ev and sv_ev.get("pick")) else None

    eff_ref_for_cnt = ref_snap.char or (None if eff_coord_conflict else eff_coord)
    ref_lib_count: Optional[int] = (
        int(keben_counts.get(eff_ref_for_cnt, 0))
        if (keben_counts is not None and eff_ref_for_cnt)
        else None
    )

    raw_wmax = _get(gm_rec, "wmax")
    count_self = int(keben_counts.get(lib_top, 0)) if (keben_counts is not None and lib_top) else None
    count_opp_min: Optional[int] = None
    if keben_counts is not None and cand_chars:
        opp_chars = [ch for ch in cand_chars if ch != lib_top]
        if opp_chars:
            count_opp_min = min(int(keben_counts.get(ch, 0)) for ch in opp_chars)

    return CandidateSnapshot(
        lib_top=lib_top,
        lib_top_cov=lib_top_cov,
        lib_top2=lib_top2,
        lib_top2_cov=lib_top2_cov,
        lib_gap=lib_gap,
        lib_verdict=_get(gm_rec, "verdict"),
        lib_wmax=float(raw_wmax) if raw_wmax is not None else None,
        lib_guard=_get(gm_rec, "guard"),
        lib_matched_id=str(lib_matched_id) if lib_matched_id else None,
        lib_top_cand_id=str(lib_top_cand_id) if lib_top_cand_id else None,
        lib_origin=lib_origin,
        lib_img_self=lib_img_self,
        lib_img_self_checked=lib_img_self_checked,
        lib_near_shape_pair=lib_near_shape_pair,
        lib_top_in_cands_chars=tuple(cand_chars),
        lib_cand_count_self=count_self,
        lib_cand_count_opp_min=count_opp_min,
        ref=ref_snap,
        coord=eff_coord,
        coord_conflict=eff_coord_conflict,
        ctx=ctx_snap,
        pair_clf=tuple(pair_rows),
        group=group_snap,
        ocr_top1=ocr_top1,
        ocr_top1_prob=ocr_top1_prob,
        lib_is_borrowed=lib_is_borrowed,
        r5_top1=r5_top1,
        r5_top1_score=r5_top1_score,
        ref_lib_count=ref_lib_count,
        shadow_veto_pick=shadow_veto_pick,
    )


def _pair_clf_p_lean(pc: CandidatePairClf) -> Optional[float]:
    """Orient pair classifier probability toward `pc.lean`."""
    if pc.p is None:
        return None
    if len(pc.pair) == 2 and pc.lean == pc.pair[0]:
        return 1.0 - pc.p
    return pc.p


def _extract_tags(
    source: SourceInfo,
    geom: GeomFlags,
    cand: CandidateSnapshot,
    ev: dict[str, Any],
    doubts: tuple[str, ...],
    trail: tuple[tuple[str, str, Optional[str], Optional[str]], ...],
    target_char: Optional[str],
    *,
    admit: bool = False,
    same_semantic_variant: Optional[Callable[[str, str], bool]] = None,
) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    supports: set[str] = set()
    risks: set[str] = set()
    probes: set[str] = set()

    # risks from trail "-" steps (consistent with admit_policy._evaluate_engine:
    # non-locked gates later overridden by "+" do not emit stale risk tags;
    # LOCKED_HOLD gates remain permanently locked).
    last_gate_act: dict[str, str] = {}
    locked_minus: set[str] = set()
    for name, act, _ch, _chan in trail:
        if act in ("-", "+"):
            canon_name = _TRAIL_DEMOTE_ALIASES.get(name, name)
            last_gate_act[canon_name] = act
            if act == "-" and canon_name in _LOCKED_TRAIL_GATES:
                locked_minus.add(canon_name)
    for canon_name, act in last_gate_act.items():
        if act == "-":
            risks.add(f"risk:{canon_name}")
    for canon_name in locked_minus:
        risks.add(f"risk:{canon_name}")

    # risks from doubts
    resolved_blank_ink = source.channel == "blank_ink" and target_char is None
    resolved_nonchar = source.channel in ("seal", "blank_ink") and target_char is None
    for d in doubts:
        if d == "blank_ink" and resolved_blank_ink:
            continue
        if d == "replace_align":
            probes.add("probe:replace_align")
            continue
        if admit and d in _EARLY_CHANNEL_DOUBTS:
            continue
        tag = _DOUBT_TO_RISK.get(d)
        if tag:
            risks.add(tag)

    # Split overloaded "variant_tie" doubt by actual source so soft/combo demotions
    # are not silently escalated to Layer-1 HARD_VETO guard_variant_tie.
    if "护栏:variant_tie" in doubts:
        risks.add("risk:guard_variant_tie")
    if "variant_tie" in doubts:
        ev_vt = ev.get("variant_tie")
        if cand.lib_guard == "variant_tie" or "护栏:variant_tie" in doubts or (isinstance(ev_vt, dict) and ev_vt.get("side") == "guard"):
            risks.add("risk:guard_variant_tie")
        elif isinstance(ev_vt, dict) and ev_vt.get("kind") == "simp":
            risks.add("risk:simp_tie")
        elif isinstance(ev_vt, dict) and ev_vt.get("via") == "ref2":
            risks.add("risk:ref_conv")
        else:
            risks.add("risk:variant_tie")

    # risks from pos_status & geom
    if source.pos_status in ("excluded", "damaged"):
        risks.add("risk:excluded")
    if source.pos_status == "table":
        risks.add("risk:table_hold")
    if geom.occluded and not resolved_nonchar:
        risks.add("risk:occluded")
    if geom.seal_blank and not (source.channel == "seal" and target_char is None):
        risks.add("risk:seal_blank_flip")
    if geom.seg_box_reasons:
        seg_set = set(geom.seg_box_reasons)
        ref_or_coord_backed = bool(
            target_char
            and (cand.ref.char == target_char or (not cand.coord_conflict and cand.coord == target_char))
        )
        seg_bar_exempt = bool(
            seg_set <= _SEG_BOX_BAR_EXEMPT
            and target_char in _BAR_CHARS
            and ref_or_coord_backed
        )
        seg_split_pair_3way = bool(
            seg_set == {"split_pair"}
            and ref_or_coord_backed
            and cand.lib_top == target_char
            and cand.lib_verdict == "same"
        )
        if not (seg_bar_exempt or seg_split_pair_3way):
            risks.add("risk:seg_box")
    if geom.jiazhu_uneven:
        risks.add("risk:jiazhu_uneven")
    if geom.flat_bar and target_char in _FLAT_BAR_CHARS:
        risks.add("risk:flat_bar")
    if geom.tall_box:
        risks.add("risk:tall_box")
    if geom.small_box:
        risks.add("risk:small_box")
    if geom.noref_bar:
        risks.add("risk:noref_bar")
    if geom.scratch_suspect:
        risks.add("risk:scratch_suspect")
    is_ai_pin = source.ruling_class == "ai" and (source.channel == "human" or source.pin_level == "ai")
    quality_low_backed = bool(
        geom.quality_hold_only
        and geom.quality_hold_normal_h
        and not geom.tall_box
        and "foreign_hold" not in doubts
        and target_char
        and (cand.ref.char == target_char or (is_ai_pin and cand.lib_top == target_char))
    )
    if geom.foreign_ink and not quality_low_backed:
        risks.add("risk:foreign_hold")

    # risks from candidate state & evidence
    if cand.coord_conflict:
        risks.add("risk:coord_conflict")
    if cand.lib_guard == "variant_tie":
        risks.add("risk:guard_variant_tie")
    elif cand.lib_guard == "timeout":
        risks.add("risk:glyph_timeout")
    if _is_lib_self_exemplar(cand, frozenset(risks)):
        risks.add("risk:solo_self_exemplar")
    for k in (
        "human_unbound",
        "human_skip",
        "evict_review",
        "ai_veto",
        "ai_not_a_char",
        "ref_error_table",
        "ref_only_form",
        "lib_tie_pair",
        "pair_clf_opposite",
        "pair_clf_oppose",
        "no_exemplar",
        "ctx_oppose",
    ):
        val = ev.get(k)
        if not val:
            continue
        if k == "human_unbound" and isinstance(val, dict) and (
            val.get("status") == "void" or val.get("shift_ok") is not None
        ):
            continue
        canon_k = _TRAIL_DEMOTE_ALIASES.get(k, k)
        risks.add(f"risk:{canon_k}")
    if target_char and any(
        _is_real_int(pc.tier)
        and pc.tier >= 3
        and pc.lean
        and pc.lean != target_char
        and target_char in pc.pair
        and pc.lean in pc.pair
        and cand.lib_top == pc.lean
        and (p_lean := _pair_clf_p_lean(pc)) is not None
        and p_lean >= _PAIR_CLF_OPPOSE_MIN_P
        and not (same_semantic_variant is not None and same_semantic_variant(target_char, pc.lean))
        for pc in cand.pair_clf
    ):
        risks.add("risk:pair_clf_oppose")

    # supports
    if source.ruling_class == "user":
        supports.add("sup:user_pin")
    elif source.ruling_class == "member":
        supports.add("sup:member_pin")
    elif source.ruling_class == "ai" and (source.channel == "human" or source.pin_level == "ai"):
        supports.add("sup:ai_pin")

    self_ex = _is_lib_self_exemplar(cand, frozenset(risks))
    if target_char:
        if cand.lib_top == target_char and cand.lib_origin == "human" and not self_ex:
            if cand.lib_verdict == "same":
                supports.add("sup:lib_human_same")
            if cand.lib_gap is None or cand.lib_gap >= _LIB_STRONG_GAP:
                supports.add("sup:lib_strong_gap")
        if cand.ref.char == target_char and not cand.ref.conv and cand.ref.src != "ref2" and not cand.coord_conflict:
            supports.add("sup:ref_exact")
        if cand.ref.char == target_char and cand.coord == target_char and not cand.coord_conflict:
            supports.add("sup:ref_coord_agree")
        if any(_pair_clf_qualifies(pc, cand, target_char) for pc in cand.pair_clf):
            supports.add("sup:pair_clf_agree")
        if (
            not geom.occluded
            and "occluded" not in doubts
            and not ev.get("occluded")
            and not any(("专名" in d or "proper" in d) for d in doubts)
            and source.pos_status not in ("jiazhu_a", "jiazhu_b", "excluded", "damaged", "table")
        ):
            all_elig = [
                pc for pc in cand.pair_clf
                if pc.contract_eligible is True
                and pc.pair_kind in ("diff", "same")
                and _pair_clf_qualifies(pc, cand, pc.char)
            ]
            # Require unanimous agreed char across all qualifying eligible contract rows
            if all_elig and {pc.char for pc in all_elig} == {target_char}:
                def _has_contract_conflict(pc: CandidatePairClf) -> bool:
                    other = pc.pair[0] if pc.char == pc.pair[1] else pc.pair[1]
                    if cand.lib_top == other:
                        return True
                    if cand.ref.char and cand.ref.char not in pc.pair:
                        return True
                    if not cand.coord_conflict and cand.coord and cand.coord not in pc.pair:
                        return True
                    return False

                if all(not _has_contract_conflict(pc) for pc in all_elig):
                    if any(pc.pair_kind == "diff" for pc in all_elig):
                        supports.add("sup:pair_clf_contract_diff")
                    elif all(pc.pair_kind == "same" for pc in all_elig):
                        supports.add("sup:pair_clf_contract_same")
        if (cand.ctx.char == target_char and cand.ctx.source == "context" and cand.ctx.margin is not None) or (
            cand.ctx.layered_char == target_char and cand.ctx.layered_p is not None and cand.ctx.layered_p >= _CTX_LAYERED_STRONG_P
        ):
            supports.add("sup:ctx_agree")
        if source.pos_status in ("jiazhu_a", "jiazhu_b") and cand.lib_top == target_char and (cand.ref.char or cand.coord) == target_char:
            supports.add("sup:jiazhu_three_agree")
        if target_char in _BAR_CHARS and cand.ref.char == target_char:
            supports.add("sup:bar_ref_same")
    if source.channel == "iron" and not any(d.startswith("iron_") for d in doubts):
        supports.add("sup:iron_match")
    if source.channel == "lone_yi" or any(name == "lone_yi_juan" and act == "+" for name, act, _c, _ch in trail):
        supports.add("sup:lone_yi_juan")
    if source.channel == "symbol_ref_blank" or any(name == "symbol_ref_blank" and act == "+" for name, act, _c, _ch in trail):
        supports.add("sup:symbol_ref_blank")
    if source.channel == "symbol_shape" or any(name == "symbol_shape" and act == "+" for name, act, _c, _ch in trail):
        supports.add("sup:symbol_shape")
    ev_lane = ev.get("lane")
    if (
        admit
        and target_char
        and source.channel == "seal"
        and isinstance(ev_lane, dict)
        and ev_lane.get("lane") == "seal"
        and not ev.get("lane_skip")
        and source.pos_status not in ("excluded", "damaged", "table")
        and not geom.seg_box_reasons
        and not geom.tall_box
        and (ev_lane.get("title_formula") is True or ev_lane.get("via") in ("coord", "align"))
    ):
        supports.add("sup:seal_lane_verified")

    # probes (strictly record-only)
    for item in ev.get("probe_ai_pin") or ():
        if item == "pair_check":
            probes.add("probe:ai_pin_pair_check")
        elif item == "second_evidence_missing":
            probes.add("probe:ai_pin_second_evidence_missing")
    if ev.get("probe_edge_clip"):
        probes.add("probe:edge_clip_suspect")
    rop = ev.get("ref_only_probe")
    if isinstance(rop, dict):
        why = str(rop.get("why") or "")
        ptag = _REF_ONLY_PROBE_MAP.get(why)
        if ptag:
            probes.add(ptag)
    if ev.get("lib_rival_absent"):
        probes.add("probe:lib_rival_absent")
    if cand.lib_origin == "missing" and cand.lib_top is not None:
        probes.add("probe:lib_origin_no_origin")
    elif cand.lib_origin == "unknown" and cand.lib_top is not None:
        probes.add("probe:lib_origin_no_level")
    if "iron_cp_tie" in doubts:
        probes.add("probe:iron_cp_tie")
    if source.channel in _LIB_RELIANT_CHANNELS and cand.lib_origin in _AI_AUTO_LIB_ORIGINS:
        probes.add("probe:ai_lib_in_lib_channel")
    if source.channel == "split_ref" and target_char and cand.lib_top and cand.lib_top != target_char:
        probes.add("probe:split_ref_lib_oppose")

    # dual independent check (computed after dedup!)
    if target_char and independent_count(independent_groups(cand, frozenset(supports), frozenset(risks), char=target_char)) >= 2:
        supports.add("sup:dual_independent")

    return frozenset(supports), frozenset(risks), frozenset(probes)


def _infer_form_policy(ev: dict[str, Any], channel: Optional[str]) -> Optional[str]:
    fr = ev.get("follow_ref")
    if isinstance(fr, dict):
        return "follow_ref_variants" if fr.get("via") == "variants" else "follow_ref"
    ep = ev.get("edge_pair")
    if isinstance(ep, dict):
        return "follow_ref_variants" if ep.get("via") == "follow_ref_variants" else "edge_pair"
    lane = ev.get("lane")
    if isinstance(lane, dict) and lane.get("lane") == "follow_ref":
        return "follow_ref_variants" if lane.get("via") == "variants" else "follow_ref"
    rf = ev.get("replaced_form")
    if isinstance(rf, dict) and rf.get("src") in ("ref_carved_pairs", "ref_ctx_carved"):
        return str(rf["src"])
    if channel == "follow_ref":
        return "follow_ref"
    if channel == "edge_pair":
        return "edge_pair"
    return None


def _enrich_variant_form_snapshot(
    cand: CandidateSnapshot,
    ev: dict[str, Any],
    target_char: Optional[str],
    channel: Optional[str],
    *,
    same_semantic_variant: Optional[Callable[[str, str], bool]] = None,
    pair_kind_fn: Optional[Callable[[str, str], Optional[str]]] = None,
    jp_new_forms: Optional[frozenset[str]] = None,
) -> CandidateSnapshot:
    lib_top_pk: Optional[Literal["V", "C"]] = cand.lib_top_pair_kind
    lib_top_same_var: Optional[bool] = cand.lib_top_same_variant
    ref_lib_pk: Optional[Literal["V", "C"]] = cand.ref_lib_pair_kind

    if pair_kind_fn is not None:
        if target_char and cand.lib_top and target_char != cand.lib_top:
            raw_pk = pair_kind_fn(target_char, cand.lib_top)
            if raw_pk in ("V", "C"):
                lib_top_pk = raw_pk  # type: ignore[assignment]
        if cand.ref.char and cand.lib_top and cand.ref.char != cand.lib_top:
            raw_rpk = pair_kind_fn(cand.ref.char, cand.lib_top)
            if raw_rpk in ("V", "C"):
                ref_lib_pk = raw_rpk  # type: ignore[assignment]

    if same_semantic_variant is not None and target_char and cand.lib_top:
        if target_char == cand.lib_top:
            lib_top_same_var = False
        else:
            lib_top_same_var = bool(same_semantic_variant(target_char, cand.lib_top))
    elif lib_top_pk == "V":
        lib_top_same_var = True
    elif lib_top_pk == "C":
        lib_top_same_var = False

    form_policy = cand.form_policy or _infer_form_policy(ev, channel)
    jp_conflict = bool(cand.jp_new_form_conflict)
    if not jp_conflict and jp_new_forms:
        jp_conflict = bool(
            (cand.ref.char and cand.lib_top and cand.ref.char != cand.lib_top and (cand.ref.char in jp_new_forms or cand.lib_top in jp_new_forms))
            or (target_char and cand.lib_top and target_char != cand.lib_top and (target_char in jp_new_forms or cand.lib_top in jp_new_forms))
        )

    if (
        lib_top_pk == cand.lib_top_pair_kind
        and lib_top_same_var == cand.lib_top_same_variant
        and ref_lib_pk == cand.ref_lib_pair_kind
        and form_policy == cand.form_policy
        and jp_conflict == cand.jp_new_form_conflict
    ):
        return cand
    return replace(
        cand,
        lib_top_pair_kind=lib_top_pk,
        lib_top_same_variant=lib_top_same_var,
        ref_lib_pair_kind=ref_lib_pk,
        form_policy=form_policy,
        jp_new_form_conflict=jp_conflict,
    )


def extract_cell_signals(
    rec: Any,
    *,
    cstate_rec: Any = None,
    gm_rec: Any = None,
    align_rec: Any = None,
    ctx_rec: Any = None,
    ledger_rec: Any = None,
    origins: dict[str, str] | None = None,
    cstate_page: Any = None,
    coord_char: Optional[str] = None,
    coord_conflict: bool = False,
    layered_rec: Any = None,
    ocr_rec: Any = None,
    rare_rec: Any = None,
    keben_counts: dict[str, int] | None = None,
    same_semantic_variant: Optional[Callable[[str, str], bool]] = None,
    pair_kind_fn: Optional[Callable[[str, str], Optional[str]]] = None,
    jp_new_forms: Optional[frozenset[str]] = None,
    pair_contracts: dict[str, Any] | None = None,
    alt_id: Optional[str] = None,
    is_page_last: bool = False,
) -> CellSignals:
    """从现有 `AdmitRec`（或 dict）及上游可选产物一次只读抽取 `CellSignals`，绝不修改任何输入对象。"""
    cell_id = str(_get(rec, "id") or "")
    parsed_page, parsed_col, parsed_slot, parsed_sub = _parse_cell_id(cell_id)
    slot = _get(rec, "slot")
    slot = int(slot) if slot is not None else parsed_slot
    sub = _get(rec, "sub")
    if sub is None:
        sub = parsed_sub
    col = _get(cstate_rec, "col")
    col = int(col) if col is not None else parsed_col
    page = parsed_page

    ev_raw = _get(rec, "evidence")
    ev = ev_raw if isinstance(ev_raw, dict) else {}
    doubts_raw = _get(rec, "doubts") or ()
    doubts = tuple(str(d) for d in doubts_raw)

    trail_raw = ev.get("trail") or ()
    trail_list: list[tuple[str, str, Optional[str], Optional[str]]] = []
    for step in trail_raw:
        if isinstance(step, (list, tuple)) and len(step) >= 4:
            trail_list.append((str(step[0]), str(step[1]), step[2], step[3]))
    trail = tuple(trail_list)

    tb_raw = ev.get("trail_base")
    trail_base: Optional[tuple[bool, Optional[str], Optional[str]]] = None
    if isinstance(tb_raw, (list, tuple)) and len(tb_raw) >= 3:
        trail_base = (bool(tb_raw[0]), tb_raw[1], tb_raw[2])

    rc = ruling_class_of_rec(rec)
    pin_level = _norm_pin_level(ev.get("pin_level"))
    if "excluded" in doubts or ev.get("excluded"):
        pos_status: PosStatus = "excluded"
    elif "damaged" in doubts:
        pos_status = "damaged"
    elif is_table_col(col):
        pos_status = "table"
    elif alt_id:
        pos_status = "alt_cut"
    elif sub == "a":
        pos_status = "jiazhu_a"
    elif sub == "b":
        pos_status = "jiazhu_b"
    else:
        pos_status = "main"

    provenance = str(_get(rec, "provenance") or "")
    seed_event = str(ev["seed_event"]) if provenance == "seed" and ev.get("seed_event") is not None else None
    source = SourceInfo(
        ruling_class=rc,  # type: ignore[arg-type]
        pin_level=pin_level,
        pos_status=pos_status,
        channel=_get(rec, "channel"),
        provenance=provenance,
        has_glyph_lib=not bool(ev.get("no_glyph_lib")),
        seed_event=seed_event,
        alt_id=alt_id,
        is_page_last=bool(is_page_last or "context_page_end" in doubts),
    )

    geom = _extract_geom(cell_id, col, slot, sub, cstate_rec, cstate_page, doubts)
    cand = _extract_candidates(
        ev,
        gm_rec=gm_rec,
        align_rec=align_rec,
        ctx_rec=ctx_rec,
        ledger_rec=ledger_rec,
        origins=origins,
        coord_char=coord_char,
        coord_conflict=coord_conflict,
        layered_rec=layered_rec,
        ocr_rec=ocr_rec,
        rare_rec=rare_rec,
        keben_counts=keben_counts,
        pair_contracts=pair_contracts,
    )

    rec_char = _get(rec, "char")
    target_char = None if (source.channel in ("seal", "blank_ink") and rec_char is None) else (rec_char or cand.ref.char or cand.lib_top)
    cand = _enrich_variant_form_snapshot(
        cand,
        ev,
        target_char,
        source.channel,
        same_semantic_variant=same_semantic_variant,
        pair_kind_fn=pair_kind_fn,
        jp_new_forms=jp_new_forms,
    )
    supports, risks, probes = _extract_tags(
        source, geom, cand, ev, doubts, trail, target_char,
        admit=bool(_get(rec, "admit")),
        same_semantic_variant=same_semantic_variant,
    )

    cand_chars: set[str] = set()
    for ch in (
        target_char,
        cand.ref.char,
        cand.coord,
        cand.ref.note_lexicon,
        cand.lib_top,
        cand.ctx.char,
        cand.ctx.layered_char,
        cand.group.solve_char,
    ):
        if ch:
            cand_chars.add(ch)
    for pc in cand.pair_clf:
        if pc.char:
            cand_chars.add(pc.char)
        if pc.lean:
            cand_chars.add(pc.lean)

    support_groups = tuple(
        (ch, independent_groups(cand, supports, risks, char=ch))
        for ch in sorted(cand_chars)
    )

    return CellSignals(
        cell_id=cell_id,
        page=page,
        col=col,
        slot=slot,
        sub=sub,
        source=source,
        geom=geom,
        candidates=cand,
        supports=supports,
        risks=risks,
        probes=probes,
        support_groups_for=support_groups,
        legacy_doubts=doubts,
        legacy_trail_base=trail_base,
        legacy_trail=trail,
    )


def _index_align(align: Any) -> tuple[dict[str, Any], dict[str, str], frozenset[str]]:
    align_map: dict[str, Any] = {}
    coord_map: dict[str, str] = {}
    conflict: set[str] = set()
    if align is None:
        return align_map, coord_map, frozenset()
    for c in _get(align, "chars") or ():
        cid = _get(c, "id")
        if cid:
            align_map[str(cid)] = c
    for c in _get(align, "coord") or ():
        cid = _get(c, "id")
        rc = _get(c, "ref_char")
        if cid and rc:
            coord_map[str(cid)] = str(rc)
    for cid in _get(align, "coord_conflict_ids") or ():
        if cid:
            conflict.add(str(cid))
    return align_map, coord_map, frozenset(conflict)


def _index_col_chars(obj: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if obj is None:
        return out
    for col in _get(obj, "columns") or ():
        for c in _get(col, "chars") or ():
            cid = _get(c, "id")
            if cid:
                out[str(cid)] = c
    return out


def _alt_cols_map(alt_cols: Any) -> dict[int, str]:
    if not alt_cols:
        return {}
    if isinstance(alt_cols, dict):
        return {int(k): str(v or "a1") for k, v in alt_cols.items()}
    if isinstance(alt_cols, (list, tuple)):
        return {int(c): "a1" for c in alt_cols}
    return {}


def _split_ctx_rec(rec: Any) -> tuple[Any, Any]:
    """按记录字段自动区分 `context_decide`（含 `source`/`margin` 且不含 `p`）与 `context_layered`（含 `p`/`group`）。"""
    if rec is None:
        return None, None
    has_p = _has_field(rec, "p")
    if (_has_field(rec, "source") or _has_field(rec, "margin")) and not has_p:
        return rec, None
    if has_p or _has_field(rec, "group"):
        return None, rec
    return None, rec


def build_page_signals(
    page_admit: Any,
    *,
    cstate: Any = None,
    gm: Any = None,
    align: Any = None,
    ctx: Any = None,
    ctx_decide: Any = None,
    origins: dict[str, str] | None = None,
    ocr: Any = None,
    rare: Any = None,
    keben_counts: dict[str, int] | None = None,
    same_semantic_variant: Optional[Callable[[str, str], bool]] = None,
    pair_kind_fn: Optional[Callable[[str, str], Optional[str]]] = None,
    jp_new_forms: Optional[frozenset[str]] = None,
    pair_contracts: dict[str, Any] | None = None,
) -> list[CellSignals]:
    """只读构建一整页的 `list[CellSignals]`（按列/格顺序），绝不修改任何输入对象。"""
    cstate_map: dict[str, Any] = {}
    if cstate is not None:
        for cr in _get(cstate, "cells") or ():
            cid = _get(cr, "id")
            if cid:
                cstate_map[str(cid)] = cr
    gm_map = _index_col_chars(gm)
    align_map, coord_map, coord_conflict = _index_align(align)
    ctx_map = _index_col_chars(ctx)
    ctx_decide_map = _index_col_chars(ctx_decide)
    ocr_map = _index_col_chars(ocr)
    rare_map = _index_col_chars(rare)
    alt_map = _alt_cols_map(_get(page_admit, "alt_cols"))

    out: list[CellSignals] = []
    cols = _get(page_admit, "columns") or ()
    for col in cols:
        col_no = int(_get(col, "col") or 0)
        aid = alt_map.get(col_no)
        chars = _get(col, "chars") or ()
        last_idx = len(chars) - 1
        for i, rec in enumerate(chars):
            cid = str(_get(rec, "id") or "")
            ev = _get(rec, "evidence")
            led = ev.get("ledger") if isinstance(ev, dict) and isinstance(ev.get("ledger"), dict) else None
            auto_ctx_rec, auto_layered_rec = _split_ctx_rec(ctx_map.get(cid))
            eff_ctx_rec = ctx_decide_map[cid] if cid in ctx_decide_map else auto_ctx_rec
            out.append(
                extract_cell_signals(
                    rec,
                    cstate_rec=cstate_map.get(cid),
                    gm_rec=gm_map.get(cid),
                    align_rec=align_map.get(cid),
                    ctx_rec=eff_ctx_rec,
                    ledger_rec=led,
                    origins=origins,
                    cstate_page=cstate,
                    coord_char=coord_map.get(cid),
                    coord_conflict=(cid in coord_conflict),
                    layered_rec=auto_layered_rec,
                    ocr_rec=ocr_map.get(cid),
                    rare_rec=rare_map.get(cid),
                    keben_counts=keben_counts,
                    same_semantic_variant=same_semantic_variant,
                    pair_kind_fn=pair_kind_fn,
                    jp_new_forms=jp_new_forms,
                    pair_contracts=pair_contracts,
                    alt_id=aid,
                    is_page_last=(i == last_idx),
                )
            )
    return out
