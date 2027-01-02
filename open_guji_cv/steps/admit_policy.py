# -*- coding: utf-8 -*-
"""声明式定字放行策略引擎（CV4 阶段 3）。

严格按《CellSignals 与声明式策略引擎设计》§2/§3 实现：
- `PolicyAction` 枚举：`LOCKED_HOLD` / `HARD_VETO` / `SOFT_RISK` / `SUPPORT` / `COMBO_RULE` / `PROBE_ONLY`（别称 `RuleAction`）；
- `RuleLayer` 枚举：`ENTRY_LOCK` / `GEOM` / `CHANNEL` / `FORM_PAIR` / `CONTEXT` / `GROUP` / `RECODE` / `SPECIAL`；
- `POLICY_RULES`：100% 覆盖 `admit_rules.RISKS`（76 条，含 6 条 `LOCKED`）、`CHANNEL_HOLDS`（8 条）、`PLANNED`（6 条）；
  模块导入时断言 `LOCKED_HOLD` 不可覆盖且无豁免源，id 唯一；
- 选字（`pick_char`）与放行（`decide_admit`）彻底解耦；
- 模式开关 `policy_mode()` 读取 `GUJI_ADMIT_POLICY_MODE`（`off|shadow|compat|engine_tight|engine`，缺省 `"engine"`）：
  - `"off"`：完全跳过，产物不写 `decision_trace`；
  - `"shadow"` / `"compat"`：与 `admit_score.final_gate` 100% 逐格等价，仅在有 trail / probes / risks / 分歧 / 未放行的格写紧凑 `evidence.decision_trace`；
  - `"engine_tight"`：启用 5 层正交策略裁决，仅落 `1→0` 收紧，`0→1` 候选记 `policy_suppressed_0_to_1` 与 `decision_trace` 备审；
  - `"engine"`（缺省）：启用完整 5 层正交策略裁决（`L0 LOCKED_HOLD` → `L1 HARD_VETO` → `L2 clear_visual_identity` → `L3 COMBO_RULE / SOFT_RISK vs SUPPORT` → `L4 输出与附注`，含 `0→1` 放宽）；已完成 `replace_align` 降为探针、早期通道疑问不误拦已放行格与 `engine` 拦截原因/兜底 `pending_reason` 修复；设 `GUJI_ADMIT_POLICY_MODE=compat` 或 `engine_tight` 可一键回退。
"""
from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Literal, Optional

from . import admit_rules as _ar
from . import admit_score as _score
from .admit_scorer import CalibratedScorecard, ScoreTrace, score_cell
from .cell_signals import CellSignals, RulingClass, build_page_signals, independent_count, independent_groups

VALID_MODES: frozenset[str] = frozenset({"off", "shadow", "compat", "engine_tight", "engine"})
DEFAULT_MODE = "engine"
DECISION_TRACE_KEY = "decision_trace"

_U: frozenset[RulingClass] = frozenset({"user"})
_US: frozenset[RulingClass] = frozenset({"user", "seed"})
_NONE: frozenset[RulingClass] = frozenset()

#: `PLANNED` 别名表（已有条目合并，不重复立规则）
PLANNED_ALIASES: dict[str, str] = {
    "ref_pair_not_alone": "ref_only_form",
}

#: 特殊支持豁免表（蓝图 §1.3 / 表 A）
_GEOM_SUPPORT_EXEMPT: dict[str, str] = {
    "jiazhu_uneven": "sup:jiazhu_three_agree",
    "small_box": "sup:bar_ref_same",
    "noref_bar": "sup:lone_yi_juan",
    "occluded": "sup:seal_lane_verified",
}


class PolicyAction(str, Enum):
    LOCKED_HOLD = "LOCKED_HOLD"
    HARD_VETO = "HARD_VETO"
    SOFT_RISK = "SOFT_RISK"
    SUPPORT = "SUPPORT"
    COMBO_RULE = "COMBO_RULE"
    PROBE_ONLY = "PROBE_ONLY"


#: 与蓝图命名对齐的别名
RuleAction = PolicyAction


class RuleLayer(str, Enum):
    ENTRY_LOCK = "entry_lock"
    GEOM = "geom"
    CHANNEL = "channel"
    FORM_PAIR = "form_pair"
    CONTEXT = "context"
    GROUP = "group"
    RECODE = "recode"
    SPECIAL = "special"


@dataclass(frozen=True, slots=True)
class PolicyRule:
    id: str
    action: PolicyAction
    layer: RuleLayer
    priority: int
    legacy_gate: Optional[str] = None
    signal_tag: Optional[str] = None
    exempt_sources: frozenset[RulingClass] = frozenset()
    mutates_char: bool = False
    overridable: bool = True
    note: str = ""

    def __post_init__(self) -> None:
        if self.action == PolicyAction.LOCKED_HOLD and (self.overridable or self.exempt_sources):
            raise ValueError(f"LOCKED_HOLD rule {self.id!r} must have overridable=False and exempt_sources=frozenset()")


def _r(
    rid: str,
    action: PolicyAction,
    layer: RuleLayer,
    priority: int,
    *,
    legacy_gate: Optional[str] = None,
    signal_tag: Optional[str] = None,
    exempt: frozenset[RulingClass] = _NONE,
    mutates_char: bool = False,
    overridable: Optional[bool] = None,
    note: str = "",
) -> PolicyRule:
    ov = False if action == PolicyAction.LOCKED_HOLD else (True if overridable is None else overridable)
    ex = _NONE if action == PolicyAction.LOCKED_HOLD else exempt
    lg = rid if legacy_gate is None else legacy_gate
    return PolicyRule(
        id=rid,
        action=action,
        layer=layer,
        priority=priority,
        legacy_gate=lg,
        signal_tag=signal_tag,
        exempt_sources=ex,
        mutates_char=mutates_char,
        overridable=ov,
        note=note,
    )


#: 全量声明式策略表：100% 覆盖 admit_rules.{RISKS(76), LOCKED(6), CHANNEL_HOLDS(8), PLANNED(6)}
POLICY_RULES: tuple[PolicyRule, ...] = (
    # ── 0-99: LOCKED_HOLD（硬铁律，永不可覆盖）──────────────────────────
    _r("vis_ruling", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 10, signal_tag="risk:vis_ruling", note="LOCKED：视觉人裁"),
    _r("human_unbound", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 11, signal_tag="risk:human_unbound", note="LOCKED：人裁绑丢"),
    _r("human_skip", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 12, signal_tag="risk:human_skip", note="LOCKED：人裁跳过"),
    _r("evict_review", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 13, signal_tag="risk:evict_review", note="LOCKED：撤库闸 X06 + hold_cols"),
    _r("ai_veto", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 14, signal_tag="risk:ai_veto", note="LOCKED：AI 判不对退审"),
    _r("table_hold", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 15, signal_tag="risk:table_hold", note="LOCKED：表格格一律不放"),
    _r("excluded", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 16, legacy_gate="", signal_tag="risk:excluded", note="排除名单/损坏格"),
    _r("glyph_timeout", PolicyAction.LOCKED_HOLD, RuleLayer.ENTRY_LOCK, 17, legacy_gate="", signal_tag="risk:glyph_timeout", note="字形匹配超时"),

    # ── 100-199: HARD_VETO（单条即可否决，除非显式 exempt_sources）──────
    _r("shadow_veto", PolicyAction.HARD_VETO, RuleLayer.CHANNEL, 110, signal_tag="risk:shadow_veto", exempt=_U),
    _r("seal_blank_flip", PolicyAction.HARD_VETO, RuleLayer.GEOM, 111, signal_tag="risk:seal_blank_flip", exempt=_U),
    _r("blank_ink", PolicyAction.HARD_VETO, RuleLayer.GEOM, 112, signal_tag="risk:blank_ink", exempt=_U),
    _r("ref_lib_5b_veto", PolicyAction.HARD_VETO, RuleLayer.CHANNEL, 113, signal_tag="risk:ref_lib_5b_veto", exempt=_U),
    _r("symbol_review", PolicyAction.HARD_VETO, RuleLayer.SPECIAL, 114, signal_tag="risk:symbol_review", exempt=_U),
    _r("symbol_ref_blank", PolicyAction.HARD_VETO, RuleLayer.SPECIAL, 115, signal_tag="risk:symbol_ref_blank", exempt=_U),
    _r("symbol_shape", PolicyAction.HARD_VETO, RuleLayer.SPECIAL, 116, signal_tag="risk:symbol_shape", exempt=_U),
    _r("ring_guard", PolicyAction.HARD_VETO, RuleLayer.SPECIAL, 117, signal_tag="risk:ring_guard", exempt=_U, mutates_char=True),
    _r("stroke_veto", PolicyAction.HARD_VETO, RuleLayer.FORM_PAIR, 120, signal_tag="risk:stroke_veto", exempt=_U),
    _r("ref_error", PolicyAction.HARD_VETO, RuleLayer.FORM_PAIR, 121, signal_tag="risk:ref_error", exempt=_U, mutates_char=True),
    _r("ref_simplified", PolicyAction.HARD_VETO, RuleLayer.FORM_PAIR, 122, signal_tag="risk:ref_simplified", exempt=_U, mutates_char=True),
    _r("jiazhu_uneven", PolicyAction.HARD_VETO, RuleLayer.GEOM, 130, signal_tag="risk:jiazhu_uneven", exempt=_U),
    _r("seg_box", PolicyAction.HARD_VETO, RuleLayer.GEOM, 131, signal_tag="risk:seg_box", exempt=_U),
    _r("flat_bar", PolicyAction.HARD_VETO, RuleLayer.GEOM, 132, signal_tag="risk:flat_bar", exempt=_U),
    _r("tall_box", PolicyAction.HARD_VETO, RuleLayer.GEOM, 133, signal_tag="risk:tall_box", exempt=_U),
    _r("small_box", PolicyAction.HARD_VETO, RuleLayer.GEOM, 134, signal_tag="risk:small_box", exempt=_U),
    _r("noref_bar", PolicyAction.HARD_VETO, RuleLayer.GEOM, 135, signal_tag="risk:noref_bar", exempt=_U),
    _r("seal_channel_guard", PolicyAction.HARD_VETO, RuleLayer.GEOM, 139, signal_tag="risk:seal_channel_guard", exempt=_U),
    _r("ghost_u_jump", PolicyAction.HARD_VETO, RuleLayer.GEOM, 145, signal_tag="risk:ghost_u_jump", exempt=_U),
    _r("scratch_suspect", PolicyAction.HARD_VETO, RuleLayer.GEOM, 136, signal_tag="risk:scratch_suspect", exempt=_U),
    _r("foreign_hold", PolicyAction.HARD_VETO, RuleLayer.GEOM, 137, signal_tag="risk:foreign_hold", exempt=_U),
    _r("ink_mark", PolicyAction.HARD_VETO, RuleLayer.GEOM, 138, signal_tag="risk:ink_mark", exempt=_U),
    _r("open_set", PolicyAction.HARD_VETO, RuleLayer.SPECIAL, 140, signal_tag="risk:open_set", exempt=_U),
    _r("alt_hold", PolicyAction.HARD_VETO, RuleLayer.SPECIAL, 141, signal_tag="risk:alt_hold", exempt=_U),
    _r("alt_noref", PolicyAction.HARD_VETO, RuleLayer.SPECIAL, 142, signal_tag="risk:alt_noref", exempt=_U),
    _r("model_marks", PolicyAction.HARD_VETO, RuleLayer.GEOM, 143, signal_tag="risk:model_marks", exempt=_U),
    _r("near_agree", PolicyAction.HARD_VETO, RuleLayer.FORM_PAIR, 144, signal_tag="risk:near_agree", exempt=_U, note="未验收分类器前禁止 PAIR_CLF 覆写近形一致拦截"),
    _r("merged_cell", PolicyAction.HARD_VETO, RuleLayer.GEOM, 146, signal_tag="risk:merged_cell", exempt=_U, note="PLANNED：真并格"),
    _r("solo_self_exemplar", PolicyAction.HARD_VETO, RuleLayer.CHANNEL, 147, legacy_gate="", signal_tag="risk:solo_self_exemplar", exempt=_U),
    _r("coord_conflict", PolicyAction.HARD_VETO, RuleLayer.CHANNEL, 148, legacy_gate="", signal_tag="risk:coord_conflict", exempt=_U),
    _r("occluded", PolicyAction.HARD_VETO, RuleLayer.GEOM, 149, legacy_gate="", signal_tag="risk:occluded", exempt=_U, note="印章或污损遮挡（对齐 admit_scorer._HARD_OR_LOCKED_RISK_TAGS）"),

    # ── 200-299: COMBO_RULE（多信号组合规则）───────────────────────────
    _r("ref_conv", PolicyAction.COMBO_RULE, RuleLayer.FORM_PAIR, 210, signal_tag="risk:ref_conv", exempt=_U),
    _r("model_ref_only", PolicyAction.COMBO_RULE, RuleLayer.FORM_PAIR, 211, signal_tag="risk:model_ref_only", exempt=_U),
    _r("pair_clf_opposite", PolicyAction.COMBO_RULE, RuleLayer.FORM_PAIR, 212, signal_tag="risk:pair_clf_opposite", exempt=_U),
    _r("no_exemplar", PolicyAction.COMBO_RULE, RuleLayer.FORM_PAIR, 213, signal_tag="risk:no_exemplar", exempt=_US),
    _r("ctx_oppose", PolicyAction.COMBO_RULE, RuleLayer.CONTEXT, 214, signal_tag="risk:ctx_oppose", exempt=_US),
    _r("ref_only_form", PolicyAction.COMBO_RULE, RuleLayer.FORM_PAIR, 215, signal_tag="risk:ref_only_form", exempt=_U, note="含 PLANNED alias: ref_pair_not_alone"),
    _r("variant_direction", PolicyAction.COMBO_RULE, RuleLayer.FORM_PAIR, 220, signal_tag="risk:variant_direction", exempt=_U, note="PLANNED：异体方向证据表"),

    # ── 300-399: SOFT_RISK（软风险：engine 模式可被强独立支持/组合规则抵消）──
    _r("rr_shape", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 310, signal_tag="risk:rr_shape", exempt=_U),
    _r("wu_shape", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 311, signal_tag="risk:wu_shape", exempt=_U),
    _r("hou_shape", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 312, signal_tag="risk:hou_shape", exempt=_U),
    _r("part_shape", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 313, signal_tag="risk:part_shape", exempt=_U),
    _r("pair_shape", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 314, signal_tag="risk:pair_shape", exempt=_U),
    _r("book_knn", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 315, signal_tag="risk:book_knn", exempt=_U),
    _r("near_knn", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 316, signal_tag="risk:near_knn", exempt=_U),
    _r("p_ref", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 317, signal_tag="risk:p_ref", exempt=_U),
    _r("fold", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 318, signal_tag="risk:fold", exempt=_U),
    _r("group_flow_demote", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 319, legacy_gate="", signal_tag="risk:group_flow", exempt=_U, note="group_flow 降级（- 步）"),
    _r("edge_pair", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 320, signal_tag="risk:edge_pair", exempt=_U),
    _r("rare_ref_sparse", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 321, signal_tag="risk:rare_ref_sparse", exempt=_U),
    _r("char_track", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 322, signal_tag="risk:char_track", exempt=_U),
    _r("pua_code", PolicyAction.SOFT_RISK, RuleLayer.SPECIAL, 323, signal_tag="risk:pua_code", exempt=_U),
    _r("wenyi_cache", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 324, signal_tag="risk:wenyi_cache", exempt=_U),
    _r("seed_wenyi", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 325, signal_tag="risk:seed_wenyi", exempt=_U),
    _r("variant_tie", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 330, signal_tag="risk:variant_tie", exempt=_U),
    _r("guard_variant_tie", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 336, signal_tag="risk:guard_variant_tie", exempt=_U, note="CHANNEL_HOLDS：降为软风险（须配非纯文本双独立与 PAIR_CLF 相关性门禁）"),
    _r("simp_tie", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 331, signal_tag="risk:simp_tie", exempt=_U),
    _r("ref_diff_hold", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 332, signal_tag="risk:ref_diff_hold", exempt=_U),
    _r("iron_near_pair", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 333, signal_tag="risk:iron_near_pair", exempt=_U),
    _r("near_pair_noref", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 334, signal_tag="risk:near_pair_noref", exempt=_U),
    _r("iron_noref", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 372, signal_tag="risk:iron_noref", exempt=_U,
       note="CV0 12-29 铁证无整理本、无第二证据"),
    _r("group_flow_variant_weak", PolicyAction.SOFT_RISK, RuleLayer.GROUP, 335, signal_tag="risk:group_flow_variant_weak", exempt=_U),
    _r("iron_vs_coord_risk", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 337, legacy_gate="", signal_tag="risk:iron_vs_coord", exempt=_U, note="W9 SKZM 金标 P0：铁律与坐标冲突（未达双独立不得放）"),
    _r("near_form_risk", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 338, legacy_gate="", signal_tag="risk:near_form", exempt=_U, note="W9 SKZM 金标 P0：形近疑问（未达双独立不得放）"),
    _r("pair_clf_oppose", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 340, signal_tag="risk:pair_clf_oppose", exempt=_US),
    _r("lib_tie_pair", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 341, signal_tag="risk:lib_tie_pair", exempt=_US),
    # CHANNEL_HOLDS (8 SOFT_RISK including guard_variant_tie above)
    _r("witness3_near_pair_hold", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 350, signal_tag="risk:witness3_near_pair", exempt=_U, note="CHANNEL_HOLDS"),
    _r("witness3_top_oppose_hold", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 351, signal_tag="risk:witness3_top_oppose", exempt=_U, note="CHANNEL_HOLDS"),
    _r("coord_fallback_top_oppose_hold", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 352, signal_tag="risk:coord_fallback_top_oppose", exempt=_U, note="CHANNEL_HOLDS"),
    _r("rare_ref_wenyi_hold", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 353, signal_tag="risk:rare_ref_wenyi", exempt=_U, note="CHANNEL_HOLDS"),
    _r("rare_ref_variant_hold", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 354, signal_tag="risk:rare_ref_variant", exempt=_U, note="CHANNEL_HOLDS"),
    _r("rare_ref_top_oppose_hold", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 357, signal_tag="risk:rare_ref_top_oppose", exempt=_U, note="CHANNEL_HOLDS"),
    _r("context_variant_tie", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 355, signal_tag="risk:context_variant_tie", exempt=_U, note="CHANNEL_HOLDS"),
    _r("follow_ref_skip_simplified", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 356, signal_tag="risk:follow_ref_skip_simplified", exempt=_U, note="CHANNEL_HOLDS"),
    # PLANNED SOFT_RISK
    _r("thin_side_hold", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 360, signal_tag="risk:thin_side_hold", exempt=_U, note="PLANNED：U2 预留"),
    # 疑问码直映 SOFT_RISK（与 cell_signals._DOUBT_TO_RISK 对齐，避免 engine 模式静默漏检）
    _r("context_blank_cell", PolicyAction.SOFT_RISK, RuleLayer.GEOM, 361, legacy_gate="", signal_tag="risk:context_blank_cell", exempt=_U, note="DOUBT_TO_RISK"),
    _r("context_tall_cell", PolicyAction.SOFT_RISK, RuleLayer.GEOM, 362, legacy_gate="", signal_tag="risk:context_tall_cell", exempt=_U, note="DOUBT_TO_RISK"),
    _r("context_garble_guard", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 363, legacy_gate="", signal_tag="risk:context_garble_guard", exempt=_U, note="DOUBT_TO_RISK"),
    _r("context_guard", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 364, legacy_gate="", signal_tag="risk:context_guard", exempt=_U, note="DOUBT_TO_RISK"),
    _r("context_lib_dissent", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 365, legacy_gate="", signal_tag="risk:context_lib_dissent", exempt=_U, note="DOUBT_TO_RISK"),
    _r("context_page_end", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 366, legacy_gate="", signal_tag="risk:context_page_end", exempt=_U, note="DOUBT_TO_RISK"),
    _r("context_vs_ref", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 367, legacy_gate="", signal_tag="risk:context_vs_ref", exempt=_U, note="DOUBT_TO_RISK"),
    _r("iron_vs_ctx", PolicyAction.SOFT_RISK, RuleLayer.CONTEXT, 368, legacy_gate="", signal_tag="risk:iron_vs_ctx", exempt=_U, note="DOUBT_TO_RISK"),
    _r("solo_ctx_veto", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 369, legacy_gate="", signal_tag="risk:solo_ctx_veto", exempt=_U, note="DOUBT_TO_RISK"),
    _r("solo_coord_dissent", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 370, legacy_gate="", signal_tag="risk:solo_coord_dissent", exempt=_U, note="DOUBT_TO_RISK"),
    _r("iron_ex_missing", PolicyAction.SOFT_RISK, RuleLayer.CHANNEL, 371, legacy_gate="", signal_tag="risk:iron_ex_missing", exempt=_U, note="DOUBT_TO_RISK"),
    _r("form_open", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 372, legacy_gate="", signal_tag="risk:form_open", exempt=_U, note="DOUBT_TO_RISK"),
    _r("iron_confusable_ref", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 373, legacy_gate="", signal_tag="risk:iron_confusable_ref", exempt=_U, note="DOUBT_TO_RISK"),
    _r("iron_vs_ref", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 374, legacy_gate="", signal_tag="risk:iron_vs_ref", exempt=_U, note="DOUBT_TO_RISK"),
    _r("match_ref_diff", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 375, legacy_gate="", signal_tag="risk:match_ref_diff", exempt=_U, note="DOUBT_TO_RISK"),
    _r("match_ref_nm_gap", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 376, legacy_gate="", signal_tag="risk:match_ref_nm_gap", exempt=_U, note="DOUBT_TO_RISK"),
    _r("pure_meaning_pair", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 377, legacy_gate="", signal_tag="risk:pure_meaning_pair", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_ctx_lib_dissent", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 378, legacy_gate="", signal_tag="risk:ref_ctx_lib_dissent", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_ctx_variant_form", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 379, legacy_gate="", signal_tag="risk:ref_ctx_variant_form", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_hint_dissent", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 380, legacy_gate="", signal_tag="risk:ref_hint_dissent", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_lib_coord_dissent", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 381, legacy_gate="", signal_tag="risk:ref_lib_coord_dissent", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_lib_diff", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 382, legacy_gate="", signal_tag="risk:ref_lib_diff", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_lib_variant", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 383, legacy_gate="", signal_tag="risk:ref_lib_variant", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_lib_variant_indirect", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 384, legacy_gate="", signal_tag="risk:ref_lib_variant_indirect", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_lib_variant_unsure", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 385, legacy_gate="", signal_tag="risk:ref_lib_variant_unsure", exempt=_U, note="DOUBT_TO_RISK"),
    _r("ref_unsure_cov", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 386, legacy_gate="", signal_tag="risk:ref_unsure_cov", exempt=_U, note="DOUBT_TO_RISK"),
    _r("replace_form", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 388, legacy_gate="", signal_tag="risk:replace_form", exempt=_U, note="DOUBT_TO_RISK"),
    _r("variant_indirect", PolicyAction.SOFT_RISK, RuleLayer.FORM_PAIR, 389, legacy_gate="", signal_tag="risk:variant_indirect", exempt=_U, note="DOUBT_TO_RISK"),

    # ── 400-499: SUPPORT（正证据/升级/改字，不产生拦截）──────────────────
    _r("group_flow", PolicyAction.SUPPORT, RuleLayer.GROUP, 410, exempt=_U),
    _r("pair_clf_admit", PolicyAction.SUPPORT, RuleLayer.GROUP, 411, signal_tag="sup:pair_clf_agree"),
    _r("rare_ref", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 412),
    _r("review_lanes", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 413),
    _r("header_formula", PolicyAction.SUPPORT, RuleLayer.SPECIAL, 414, mutates_char=True),
    _r("pua_rule", PolicyAction.SUPPORT, RuleLayer.SPECIAL, 415),
    _r("lone_yi_juan", PolicyAction.SUPPORT, RuleLayer.SPECIAL, 416, signal_tag="sup:lone_yi_juan"),
    _r("follow_ref", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 417),
    _r("ref_lib_coord", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 418),
    _r("ref_topk", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 419),
    _r("solo_5b", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 420),
    _r("pua_code_admit", PolicyAction.SUPPORT, RuleLayer.SPECIAL, 421),
    _r("consensus_lib", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 422),
    _r("agree_admit", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 423),
    _r("symbol_ref_blank_admit", PolicyAction.SUPPORT, RuleLayer.SPECIAL, 424, legacy_gate="", signal_tag="sup:symbol_ref_blank", note="○ 符号放行（+ 步）"),
    _r("symbol_shape_admit", PolicyAction.SUPPORT, RuleLayer.SPECIAL, 425, legacy_gate="", signal_tag="sup:symbol_shape", note="○ 符号放行（+ 步）"),
    _r("clear_vis_var", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 426, legacy_gate="", signal_tag="sup:clear_vis_var", note="L2 视觉身份轨 A（异体清晰双视，7书67万金标747/747零语义错）"),
    _r("clear_vis_gap", PolicyAction.SUPPORT, RuleLayer.CHANNEL, 427, legacy_gate="", signal_tag="sup:clear_vis_gap", note="L2 视觉身份轨 B（缺参校清晰双视，7书67万金标93/93零语义错）"),
    _r("pair_form", PolicyAction.SUPPORT, RuleLayer.RECODE, 430, exempt=_U, mutates_char=True),
    _r("codepoint", PolicyAction.SUPPORT, RuleLayer.RECODE, 431, exempt=_U, mutates_char=True),

    # ── 500+: PROBE_ONLY（只记不拦）────────────────────────────────────
    _r("ai_pin_pair_check", PolicyAction.PROBE_ONLY, RuleLayer.ENTRY_LOCK, 510, signal_tag="probe:ai_pin_pair_check", note="PLANNED：阶段 2-3 只记不拦"),
    _r("ai_pin_second_evidence", PolicyAction.PROBE_ONLY, RuleLayer.ENTRY_LOCK, 511, signal_tag="probe:ai_pin_second_evidence_missing", note="PLANNED：阶段 2-3 只记不拦"),
    _r("edge_clip_suspect", PolicyAction.PROBE_ONLY, RuleLayer.GEOM, 512, legacy_gate="", signal_tag="probe:edge_clip_suspect", note="W12：尾行/首行裁边断画且存在分歧，只记不拦"),
    _r("ai_lib_in_lib_channel", PolicyAction.PROBE_ONLY, RuleLayer.CHANNEL, 513, legacy_gate="", signal_tag="probe:ai_lib_in_lib_channel", note="W15：依赖字形库通道由 ai/auto/voided 刻例支撑，只记不拦"),
    _r("split_ref_lib_oppose", PolicyAction.PROBE_ONLY, RuleLayer.CHANNEL, 514, legacy_gate="", signal_tag="probe:split_ref_lib_oppose", note="W15：split_ref 放行字与字形库首位相反，只记不拦"),
    _r("replace_align", PolicyAction.PROBE_ONLY, RuleLayer.FORM_PAIR, 515, legacy_gate="", signal_tag="probe:replace_align", note="参校 replace 来历标记，只记不拦"),
    _r("clear_vis_diff", PolicyAction.PROBE_ONLY, RuleLayer.CHANNEL, 516, legacy_gate="", signal_tag="probe:clear_vis_diff", note="L2 视觉身份轨 C 探针（无关不同字+OOV/IDS双守卫；扩样满>=30零错前只记不放）"),
)


def _validate_policy_rules(rules: tuple[PolicyRule, ...]) -> None:
    seen: set[str] = set()
    for rule in rules:
        if rule.id in seen:
            raise ValueError(f"Duplicate PolicyRule id: {rule.id!r}")
        seen.add(rule.id)


_validate_policy_rules(POLICY_RULES)


def rules_by_id(rules: tuple[PolicyRule, ...] = POLICY_RULES) -> dict[str, PolicyRule]:
    return {r.id: r for r in rules}


def rules_by_legacy_gate(rules: tuple[PolicyRule, ...] = POLICY_RULES) -> dict[str, PolicyRule]:
    return {r.legacy_gate: r for r in rules if r.legacy_gate}


def covered_legacy_gates(rules: tuple[PolicyRule, ...] = POLICY_RULES) -> frozenset[str]:
    base = {r.legacy_gate for r in rules if r.legacy_gate}
    for alias, target in PLANNED_ALIASES.items():
        if target in base:
            base.add(alias)
    return frozenset(base)


def policy_mode() -> str:
    """读取 `GUJI_ADMIT_POLICY_MODE`（合法值 `off|shadow|compat|engine_tight|engine`，缺省 `"engine"`）。"""
    raw = (os.environ.get("GUJI_ADMIT_POLICY_MODE") or "").strip().lower()
    if not raw:
        return DEFAULT_MODE
    if raw not in VALID_MODES:
        return DEFAULT_MODE
    return raw


@dataclass(frozen=True, slots=True)
class PickResult:
    """只回答「如果放行，应该输出哪个字符」，不决定是否放行。"""

    char: Optional[str]
    channel: Optional[str]
    provenance: str
    form_replaced: Optional[dict[str, str]] = None
    pick_reason: str = ""


@dataclass(frozen=True, slots=True)
class DecisionResult:
    """只回答「放不放、为什么」，不篡改选字规则本身。"""

    admit: bool
    char: Optional[str]
    channel: Optional[str]
    reason_code: str
    triggered_rules: tuple[str, ...]
    overridden_risks: tuple[str, ...]
    probes: tuple[str, ...]


def pick_char(
    sig: CellSignals,
    *,
    current_char: Optional[str] = None,
    current_channel: Optional[str] = None,
    current_provenance: Optional[str] = None,
    mode: str = "compat",
) -> PickResult:
    """选字接口：与放行判定彻底解耦。

    优先使用显式传入的 `current_char`/`current_channel`/`current_provenance`；
    未传时从 `sig.legacy_trail`（末次带字步骤）→ `sig.legacy_trail_base` → `sig.candidates` 只读推断。
    """
    prov = sig.source.provenance if current_provenance is None else current_provenance

    if current_char is not None or current_channel is not None:
        reason = "human_pin" if sig.source.ruling_class == "user" else "current"
        return PickResult(char=current_char, channel=current_channel, provenance=prov, pick_reason=reason)

    if mode in ("compat", "compat_trail", "shadow") and sig.legacy_trail:
        last_ch: Optional[str] = sig.legacy_trail_base[1] if sig.legacy_trail_base else None
        last_chan: Optional[str] = sig.legacy_trail_base[2] if sig.legacy_trail_base else sig.source.channel
        for _name, _act, ch, chan in sig.legacy_trail:
            last_ch, last_chan = ch, chan
        return PickResult(char=last_ch, channel=last_chan, provenance=prov, pick_reason="trail_last")

    # engine / 无 trail 推断候选字
    if sig.source.ruling_class == "user" and sig.legacy_trail_base and sig.legacy_trail_base[1]:
        return PickResult(char=sig.legacy_trail_base[1], channel=sig.source.channel, provenance=prov, pick_reason="human_pin")
    if sig.legacy_trail:
        for _name, _act, ch, chan in reversed(sig.legacy_trail):
            if ch:
                return PickResult(char=ch, channel=chan or sig.source.channel, provenance=prov, pick_reason="trail_char")
    if sig.legacy_trail_base and sig.legacy_trail_base[1]:
        return PickResult(
            char=sig.legacy_trail_base[1],
            channel=sig.legacy_trail_base[2] or sig.source.channel,
            provenance=prov,
            pick_reason="trail_base",
        )
    if sig.source.channel in ("seal", "blank_ink"):
        return PickResult(
            char=None,
            channel=sig.source.channel,
            provenance=prov,
            pick_reason="seal_blank" if sig.source.channel == "seal" else "blank_ink",
        )
    cand = sig.candidates
    if cand.group.solve_char:
        return PickResult(char=cand.group.solve_char, channel=sig.source.channel or "group_flow", provenance=prov, pick_reason="group_solve")
    if cand.lib_top and cand.lib_origin == "human" and cand.lib_verdict == "same":
        return PickResult(char=cand.lib_top, channel=sig.source.channel or "match_ref", provenance=prov, pick_reason="lib_human_same")
    if cand.ref.char:
        return PickResult(char=cand.ref.char, channel=sig.source.channel or "match_ref", provenance=prov, pick_reason="ref_char")
    if cand.lib_top:
        return PickResult(char=cand.lib_top, channel=sig.source.channel or "match_solo", provenance=prov, pick_reason="lib_top")
    if cand.ctx.layered_char:
        return PickResult(char=cand.ctx.layered_char, channel=sig.source.channel or "context", provenance=prov, pick_reason="ctx_layered")
    if cand.ctx.char:
        return PickResult(char=cand.ctx.char, channel=sig.source.channel or "context", provenance=prov, pick_reason="ctx_char")
    return PickResult(char=None, channel=None, provenance=prov, pick_reason="none")


#: 文意（context_layered）越过参校本／机器首选的门槛（2026-12-31 用户定「文意置信够高可越过参校本」）。
#: 依据：汉书 51 册人裁格校准（2,744 格，真字在字组内 1,573 格）——p≥0.999 文意字 411/411 对；
#: 文意与整理本同字且 p≥0.99 为 99%（含字形库不同意者 97.6%）；文意独自越过整理本在 p≥0.995 只有 86%，故定 0.999。
CTX_OVERRIDE_P = 0.999
CTX_AGREE_REF_P = 0.99
#: 混用字（日曰、己已巳…）不看参校本，只按文意：文意字 p≥此值即放（汉书人裁格校准：混用组 p≥0.99 为 396/397 对，
#: 其中与整理本不同字者 7/7；2026-12-31 用户定「混用字不看参校本，至少殆知阁是错的」）。
CTX_MIXED_P = 0.99


@lru_cache(maxsize=1)
def default_mixed_groups() -> tuple[frozenset[str], ...]:
    """混用字组（`config/near_groups/wenyi.json` 里 wenyi_kind=mixed、global 层）的成员字集合；读不到＝空。"""
    try:
        from ..groups.wenyi import active_mixed_groups
        return tuple(active_mixed_groups().values())
    except Exception:
        return ()


def mixed_group_of(sig: "CellSignals", char: Optional[str], mixed_groups) -> Optional[frozenset[str]]:
    """这格若是混用字格（选字落在混用组里，且文意／整理本／字形库里还出现了同组另一字），返回那个组，否则 None。"""
    if not char or not mixed_groups:
        return None
    cand = sig.candidates
    seen = {c for c in (cand.ctx.layered_char, cand.ref.char, cand.lib_top) if c}
    seen |= set(cand.ctx.layered_group or ())
    for g in mixed_groups:
        if char in g and (seen & g) - {char}:
            return g
    return None


@dataclass(frozen=True, slots=True)
class CtxOverride:
    """文意高置信越过的记录：`agree_ref`＝文意与整理本同字；`over_ref`＝文意独自越过整理本。"""

    kind: str
    char: str
    from_char: Optional[str]
    p: float


def ctx_override(
    sig: CellSignals,
    pick: PickResult,
    *,
    pair_kind_fn: Optional[Callable[[str, str], Optional[str]]] = None,
    cur_admit: bool = False,
    mixed_groups=None,
) -> Optional[CtxOverride]:
    """形近字格上，文意模型把握够高时可越过整理本／机器首选。

    只在以下全部成立时返回：非人裁／成员票；文意字 L 与当前选字同在文意字组内（模型确实比较过这两个字）；
    两字不是异体对（异体对文意判不了哪个刻形）；已放行的格不改字（只救待审，已放行字与文意相反的由 `ctx_oppose` 管）；有整理本，且 L 与整理本同字并 p≥`CTX_AGREE_REF_P`，
    或 L 与整理本不同字并 p≥`CTX_OVERRIDE_P`。
    只改「选哪个字」与「软风险能否被抵消」，LOCKED／HARD_VETO／COMBO 照常拦。
    """
    if sig.source.ruling_class in ("user", "member"):
        return None
    # 251,164 格审计（三大规则真实准确率审计-2026-12-26）：收紧后的 pair_clf_oppose 查准率 100% (1/1, 0 误报)
    if "risk:pair_clf_oppose" in sig.risks:
        return None
    cand = sig.candidates
    lay, p = cand.ctx.layered_char, cand.ctx.layered_p
    if not lay or p is None or not pick.char:
        return None
    if cur_admit and lay != pick.char:
        return None
    grp = cand.ctx.layered_group
    if not grp or lay not in grp or pick.char not in grp:
        return None
    mg = mixed_group_of(sig, pick.char, mixed_groups)
    if mg is not None and lay in mg:
        # 混用字：不看参校本，只按文意
        if p >= CTX_MIXED_P:
            return CtxOverride("mixed", lay, pick.char if lay != pick.char else None, float(p))
        return None
    ref = cand.ref.char
    if not ref or (ref != lay and ref not in grp):
        return None
    if lay != pick.char and pair_kind_fn is not None:
        try:
            if pair_kind_fn(pick.char, lay) == "V":
                return None
        except Exception:
            return None
    frm = pick.char if lay != pick.char else None
    if ref == lay and p >= CTX_AGREE_REF_P:
        return CtxOverride("agree_ref", lay, frm, float(p))
    if ref != lay and p >= CTX_OVERRIDE_P:
        return CtxOverride("over_ref", lay, frm, float(p))
    return None


# ── L2 清晰视觉身份（Clear Visual Identity）──────────────────────────────
#: 基于 7 部书 22 册 670,458 格全书定本金标（含 15,982 HARD_GOLD）去泄漏实测：
#: - 轨 A（V-Var，清晰异体双视，wmax≤16）：789/789 零语义错（W95≤0.48%，纯待审 0 语义错）
#: - 轨 B（V-Gap，缺参校清晰双视，wmax≤8）：93/93 零语义错（W95≤3.97%，纯待审 31/31 100% 精确）
#: - 轨 C（V-Diff，参校无关不同字 + OOV/IDS 双守卫）：13/13 零语义错（<30 格，保持 PROBE_ONLY 扩样）
CLEAR_VIS_COV_MIN = 0.97
CLEAR_VIS_GAP_MIN = 0.03
CLEAR_VIS_WMAX_VAR = 16.0
CLEAR_VIS_WMAX_STRICT = 8.0
CLEAR_VIS_OCR_PROB_MIN = 0.98
CLEAR_VIS_R5_SCORE_MIN = 0.95
CLEAR_VIS_REF_LIB_MIN = 3
CLEAR_VIS_CTX_MARGIN_OPP = 0.30
CLEAR_VIS_CTX_LAYERED_OPP = 0.70

_CLEAR_VIS_L1_RISK_BLOCKS: frozenset[str] = frozenset({
    "risk:iron_vs_ref",
    "risk:seg_box",
    "risk:seg_defect",
    "risk:tall_box",
    "risk:small_box",
    "risk:flat_bar",
    "risk:noref_bar",
    "risk:jiazhu_uneven",
    "risk:scratch_suspect",
    "risk:foreign_hold",
    "risk:ink_mark",
    "risk:occluded",
    "risk:seal_blank_flip",
    "risk:seal_channel_guard",
    "risk:blank_ink",
    "risk:merged_cell",
    "risk:model_marks",
    "risk:excluded",
    "risk:table_hold",
    "risk:solo_self_exemplar",
    "risk:coord_conflict",
})

_ONE_STROKE_DROPS: frozenset[tuple[str, str]] = frozenset({
    ("一", "二"), ("一", "三"), ("二", "三"),
    ("大", "天"), ("大", "夫"), ("大", "太"),
    ("止", "正"), ("木", "本"), ("木", "未"), ("木", "末"),
    ("日", "目"), ("日", "白"), ("口", "日"),
    ("土", "王"), ("王", "玉"), ("干", "于"), ("千", "干"), ("十", "千"),
    ("小", "少"), ("厂", "广"),
})

#: 是否启用轨 C（无关不同字）直接放行；样本未满 >=30 零错前保持 False（PROBE_ONLY）。
CLEAR_VIS_ENABLE_VAR = True
CLEAR_VIS_ENABLE_GAP = True
CLEAR_VIS_ENABLE_DIFF = False


@dataclass(frozen=True, slots=True)
class ClearVisualHit:
    track: Literal["var", "gap", "diff"]
    char: str
    from_char: Optional[str]
    vis2_src: str
    ref_char: Optional[str] = None
    ref_lib_count: Optional[int] = None


def _ids_leaves_pure(seq: str) -> set[str]:
    out: set[str] = set()
    i = 0
    n = len(seq)
    while i < n:
        c = seq[i]
        if c == "#" and i + 1 < n and seq[i + 1] == "(":
            j = seq.find(")", i)
            i = n if j < 0 else j + 1
            continue
        if c in "{[(":
            close = "}" if c == "{" else ("]" if c == "[" else ")")
            j = seq.find(close, i)
            i = n if j < 0 else j + 1
            continue
        o = ord(c)
        if not (0x2FF0 <= o <= 0x2FFF or c == "\u31EF" or c.isspace() or c.isascii() or c in ".^$?*㇀㇁㇂㇃㇄㇅㇆㇇㇈㇉㇊㇋㇌㇍㇎〾↔↷⊖"):
            out.add(c)
        i += 1
    return out


@lru_cache(maxsize=1)
def default_are_variants() -> Optional[Callable[[str, str], bool]]:
    """懒加载 L0 `variants.are_variants`（含弱异体边，如 佐/左、卬/卭）。"""
    try:
        from ..variants import are_variants
        return are_variants
    except (ImportError, OSError):
        return None


@lru_cache(maxsize=1)
def default_family_chars() -> frozenset[str]:
    """懒加载受管字组与形近护栏字集合（避免 L2 越过字组/形近专用仲裁）。"""
    try:
        from ..clustering.match import _PARTNER
        from ..groups.registry import GROUPS
        fam = set().union(*(g.members for g in GROUPS.values()))
        fam.update(c for c, v in _PARTNER.items() if v)
        return frozenset(fam)
    except (ImportError, OSError):
        return frozenset()


@lru_cache(maxsize=1)
def default_ids_subset_fn() -> Callable[[str, str], bool]:
    """懒加载 `config/ids/ids_lv1.txt` 构造 `lib ⊂ ref` 部件真子集守卫（防断画/缺偏旁误放）。"""
    ids_path = Path(__file__).resolve().parents[2] / "config" / "ids" / "ids_lv1.txt"
    direct: dict[str, set[str]] = {}
    if ids_path.is_file():
        try:
            for ln in ids_path.read_text(encoding="utf-8").splitlines():
                if not ln or ln.startswith("#"):
                    continue
                cols = ln.split("\t")
                if len(cols) >= 2 and len(cols[0]) == 1:
                    parts: set[str] = set()
                    for expr in cols[1:]:
                        for alt in expr.split(";"):
                            alt = alt.strip()
                            if alt.endswith(")") and "(" in alt:
                                idx = alt.rindex("(")
                                body = alt[idx + 1:-1]
                                if body and all(ch.isascii() or ch == "." for ch in body):
                                    alt = alt[:idx]
                            parts.update(_ids_leaves_pure(alt))
                    parts.discard(cols[0])
                    if parts:
                        direct[cols[0]] = parts
        except OSError:
            pass

    cache: dict[str, frozenset[str]] = {}

    def _subnodes(ch: str, depth: int = 3) -> frozenset[str]:
        if depth == 3 and ch in cache:
            return cache[ch]
        out: set[str] = set()
        d = direct.get(ch)
        if not d or depth <= 0:
            return frozenset()
        out.update(d)
        if depth > 1:
            for p in d:
                out.update(_subnodes(p, depth - 1))
        res = frozenset(out)
        if depth == 3:
            cache[ch] = res
        return res

    def _is_subset(lib_c: str, ref_c: str) -> bool:
        if not lib_c or not ref_c or lib_c == ref_c:
            return False
        if (lib_c, ref_c) in _ONE_STROKE_DROPS:
            return True
        ref_sub = _subnodes(ref_c, 3)
        if lib_c in ref_sub:
            return True
        lib_sub = _subnodes(lib_c, 2)
        ref_sub2 = _subnodes(ref_c, 2)
        return bool(lib_sub and ref_sub2 and lib_sub < ref_sub2 and len(lib_sub) >= 2)

    return _is_subset


def clear_visual_identity(
    sig: CellSignals,
    pick: PickResult,
    *,
    cur_admit: bool = False,
    same_semantic_variant: Optional[Callable[[str, str], bool]] = None,
    are_variants_fn: Optional[Callable[[str, str], bool]] = None,
    pair_kind_fn: Optional[Callable[[str, str], Optional[str]]] = None,
    ids_subset_fn: Optional[Callable[[str, str], bool]] = None,
    family_chars: Optional[frozenset[str]] = None,
    mixed_groups: Optional[tuple] = None,
    jp_new_forms: Optional[frozenset[str]] = None,
) -> Optional[ClearVisualHit]:
    """L2 清晰视觉身份判定（仅回答「刻本原图是什么字」，不受字典弱异体边/match_replace 干扰）。

    严格保留 L0 锁定、L1 图像/切分/去框风险、self-exemplar、借库、形近字组、
    混用字组、文意强烈反对、shadow_veto 反对 lib_top 等全部防线；
    同时必须具备第二视觉一致证据（`5b >= 0.95` 或 `ocr >= 0.98`）。
    """
    if cur_admit or sig.source.ruling_class in ("user", "member"):
        return None
    if sig.source.pos_status in ("table", "excluded", "damaged"):
        return None
    # L0 / L1 几何与物理安全硬闸（永不越过）
    g = sig.geom
    if (
        g.occluded or g.seal_blank or g.tall_box or g.small_box or g.flat_bar
        or g.noref_bar or g.jiazhu_uneven or g.scratch_suspect or g.foreign_ink
        or g.seg_box_reasons
    ):
        return None
    if sig.risks & _CLEAR_VIS_L1_RISK_BLOCKS:
        return None
    if any(r in sig.risks for r in (
        "risk:vis_ruling", "risk:human_unbound", "risk:human_skip",
        "risk:evict_review", "risk:ai_veto", "risk:table_hold",
        "risk:excluded", "risk:glyph_timeout",
    )):
        return None

    c = sig.candidates
    lib_top = c.lib_top
    if not lib_top or c.lib_is_borrowed or c.lib_guard is not None:
        return None
    # 多书审计（库来源level污染审计-2026-12-26）：("human","ai")=65,503 行、active 撤回=363 行；
    # 但 maijing/hanshu/sgz 中 auto 占 39%~81%、skzm 旧包 missing 占 96%，故只拦 ai/voided，不误杀 auto/missing。
    if c.lib_origin in ("ai", "voided"):
        return None
    # 史记 11-19 抽查 verdict=="diff" 11/11 为坏格（与 lib_backfill.select 口径一致）
    if c.lib_verdict == "diff":
        return None
    if c.lib_img_self and ((c.lib_top_cand_id and c.lib_top_cand_id in c.lib_img_self)
                           or (c.lib_matched_id and c.lib_matched_id in c.lib_img_self)):
        return None
    if (c.lib_top_cov or 0.0) < CLEAR_VIS_COV_MIN:
        return None
    if c.lib_gap is None or c.lib_gap < CLEAR_VIS_GAP_MIN:
        return None
    if c.lib_wmax is None or c.lib_wmax > CLEAR_VIS_WMAX_VAR:
        return None

    # 收紧后的 pair_clf_oppose（251,164 格查准率 100%, 1/1, 0 误报）不得被 L2 短路绕过
    if "risk:pair_clf_oppose" in sig.risks:
        return None

    # shadow_veto 反对 lib_top 时严禁绕过；仅当 shadow_veto 反对旧错字、赞成 lib_top 时放行
    if "risk:shadow_veto" in sig.risks and c.shadow_veto_pick != lib_top:
        return None

    # 第二视觉一致（跨无 OCR 书籍通用）
    ocr_ok = (c.ocr_top1 == lib_top and (c.ocr_top1_prob or 0.0) >= CLEAR_VIS_OCR_PROB_MIN)
    r5_ok = (c.r5_top1 == lib_top and (c.r5_top1_score or 0.0) >= CLEAR_VIS_R5_SCORE_MIN)
    if not (ocr_ok or r5_ok):
        return None
    vis2_src = "ocr+5b" if (ocr_ok and r5_ok) else ("ocr" if ocr_ok else "5b")

    # 受管字组 / 混用 / C 类混用对排除（JP 新字体方向判定在 eff_ref 解析后执行）
    if (
        (jp_new_forms is None and c.jp_new_form_conflict)
        or c.group.in_never_match_family
        or c.group.pure_meaning_pair
        or c.group.registered_tie_pair
        or c.ref_lib_pair_kind == "C"
    ):
        return None
    if family_chars and lib_top in family_chars:
        return None
    if mixed_groups and any(lib_top in mg for mg in mixed_groups):
        return None

    def _same_sem(a: str, b: str) -> bool:
        if a == b:
            return True
        if same_semantic_variant is not None:
            try:
                if same_semantic_variant(a, b):
                    return True
            except Exception:
                pass
        return False

    # 文意强烈反对 lib_top 时退回 L3
    if c.ctx.char and c.ctx.char != lib_top and not _same_sem(c.ctx.char, lib_top):
        if (c.ctx.margin or 0.0) >= CLEAR_VIS_CTX_MARGIN_OPP:
            return None
    if c.ctx.layered_char and c.ctx.layered_char != lib_top and not _same_sem(c.ctx.layered_char, lib_top):
        if (c.ctx.layered_p or 0.0) >= CLEAR_VIS_CTX_LAYERED_OPP:
            return None

    eff_ref = c.ref.char or (None if c.coord_conflict else c.coord)
    if eff_ref in ("", "□", "〓"):
        eff_ref = None
    # JP 新字体定向守卫：仅当视觉首选 lib_top 本身是日本新字体而参校非新字体时拦阻；
    # 传统刻本字形（如 黃）遇日本底本新字体（如 黄）允许放行。
    if jp_new_forms is not None and lib_top in jp_new_forms and (eff_ref is None or eff_ref not in jp_new_forms):
        return None
    from_char = pick.char if (pick.char and pick.char != lib_top) else None

    if eff_ref is None:
        if c.lib_wmax <= CLEAR_VIS_WMAX_STRICT:
            return ClearVisualHit("gap", lib_top, from_char, vis2_src, None, None)
        return None

    if eff_ref == lib_top:
        return None

    pk: Optional[str] = c.ref_lib_pair_kind
    if pk is None and pair_kind_fn is not None:
        try:
            pk = pair_kind_fn(lib_top, eff_ref)
        except Exception:
            pk = None
    if pk == "C":
        return None

    is_var = pk == "V" or _same_sem(lib_top, eff_ref)
    if not is_var and are_variants_fn is not None:
        try:
            is_var = bool(are_variants_fn(lib_top, eff_ref))
        except Exception:
            is_var = False

    if is_var:
        return ClearVisualHit("var", lib_top, from_char, vis2_src, eff_ref, c.ref_lib_count)

    # 轨 C（无关不同字）：必须过 wmax<=8 + ref 在库>=3 + 非 IDS 部件真子集双守卫
    if c.lib_wmax > CLEAR_VIS_WMAX_STRICT:
        return None
    if c.ref_lib_count is None or c.ref_lib_count < CLEAR_VIS_REF_LIB_MIN:
        return None
    if ids_subset_fn is not None:
        try:
            if ids_subset_fn(lib_top, eff_ref):
                return None
        except Exception:
            return None
    return ClearVisualHit("diff", lib_top, from_char, vis2_src, eff_ref, c.ref_lib_count)


def _replay_trail_from_signals(
    sig: CellSignals,
    legacy_rules: dict[str, Any],
    *,
    fallback_admit: bool = False,
    fallback_char: Optional[str] = None,
    fallback_channel: Optional[str] = None,
) -> Optional[tuple[bool, Optional[str], Optional[str]]]:
    if not sig.legacy_trail:
        return None
    admit, char, channel = sig.legacy_trail_base or (fallback_admit, fallback_char, fallback_channel)
    risks_map = legacy_rules["risks"]
    for name, act, ch, chan in sig.legacy_trail:
        if act == "-":
            action = risks_map.get(name, "hold")
            if action == "pass":
                continue
            admit, char, channel = False, ch, chan
        elif act == "+":
            admit, char, channel = True, ch, chan
        else:
            char, channel = ch, chan
    return bool(admit), char, channel


#: 排在 `symbol_review` 之后、把它降下去的圈号 ○ 接回放行的两个通道（见 `seed_admit_cell_state`）。
_SYMBOL_RESTORE_GATES: frozenset[str] = frozenset({"symbol_ref_blank", "symbol_shape"})


def _rule_hit(rule: PolicyRule, sig: CellSignals, minus_gates: frozenset[str], plus_gates: frozenset[str]) -> bool:
    if rule.action == PolicyAction.PROBE_ONLY:
        return bool(rule.signal_tag and rule.signal_tag in sig.probes)
    if rule.action == PolicyAction.SUPPORT:
        return bool(
            (rule.signal_tag and rule.signal_tag in sig.supports)
            or (rule.legacy_gate and rule.legacy_gate in plus_gates)
        )
    # LOCKED_HOLD / HARD_VETO / COMBO_RULE / SOFT_RISK
    if rule.signal_tag and rule.signal_tag in sig.risks:
        return True
    if rule.legacy_gate and rule.legacy_gate in minus_gates:
        return True
    if rule.id == "table_hold" and sig.source.pos_status == "table":
        return True
    if rule.id == "excluded" and sig.source.pos_status in ("excluded", "damaged"):
        return True
    return False


def _evaluate_engine(
    sig: CellSignals,
    pick: PickResult,
    rules: tuple[PolicyRule, ...],
    *,
    current_admit: bool = False,
    legacy_overrides: Optional[dict[str, str]] = None,
    ctx_ovr: Optional[CtxOverride] = None,
    mixed: bool = False,
    clear_vis: Optional[ClearVisualHit] = None,
) -> DecisionResult:
    """严格 5 层正交求值：L0 LOCKED_HOLD → L1 HARD_VETO → L2 clear_visual_identity → L3 COMBO_RULE / SOFT_RISK vs SUPPORT → L4 输出。"""
    _locked_gates = frozenset(
        r.legacy_gate for r in rules if r.action == PolicyAction.LOCKED_HOLD and r.legacy_gate
    ) | frozenset(r.id for r in rules if r.action == PolicyAction.LOCKED_HOLD)
    _last_gate_act: dict[str, str] = {}
    _locked_minus: set[str] = set()
    for _name, _act, _c, _ch in sig.legacy_trail:
        if _act in ("-", "+"):
            _last_gate_act[_name] = _act
            if _act == "-" and _name in _locked_gates:
                _locked_minus.add(_name)
    minus_gates = frozenset(name for name, act in _last_gate_act.items() if act == "-") | _locked_minus
    plus_gates = frozenset(name for name, act in _last_gate_act.items() if act == "+")
    base_admit = bool(sig.legacy_trail_base[0]) if sig.legacy_trail_base is not None else bool(current_admit)
    ordered = sorted(rules, key=lambda r: (r.priority, r.id))
    pass_overrides: frozenset[str] = frozenset(
        k for k, v in (legacy_overrides or {}).items()
        if str(v).strip().lower() == _ar.PASS and k not in _ar.LOCKED
    )

    def _is_book_passed(rule: PolicyRule) -> bool:
        if not rule.overridable or rule.action == PolicyAction.LOCKED_HOLD or not pass_overrides:
            return False
        if rule.id in pass_overrides:
            return True
        return bool(rule.legacy_gate and rule.legacy_gate in pass_overrides)

    _sup = sig.supports
    if ctx_ovr is not None and ctx_ovr.from_char:
        # 改选了字：原选字上的 AI／人钉标签不属于新字，只认新字自己的文意与整理本
        _sup = _sup - {"sup:ai_pin", "sup:ctx_agree", "sup:user_pin", "sup:member_pin"}
    ind_groups = independent_groups(sig.candidates, _sup, sig.risks, char=pick.char)
    if mixed:
        # 混用字不看参校本：整理本（含 coord、注疏词表）不算独立证据
        ind_groups = ind_groups - {"TEXT_REF"}
    ind_n = independent_count(ind_groups)
    # 文意高置信（越过参校本）在软风险层与放行层按「两路独立」算；LOCKED／HARD_VETO／COMBO 仍看真实独立数
    ind_soft = max(ind_n, 2) if ctx_ovr is not None else ind_n
    rc = sig.source.ruling_class
    probes = tuple(sorted(sig.probes))

    triggered: list[str] = []
    overridden: list[str] = []

    locked_rules = [r for r in ordered if r.action == PolicyAction.LOCKED_HOLD]
    hard_rules = [r for r in ordered if r.action == PolicyAction.HARD_VETO]
    combo_rules = [r for r in ordered if r.action == PolicyAction.COMBO_RULE]
    soft_rules = [r for r in ordered if r.action == PolicyAction.SOFT_RISK]
    support_rules = [r for r in ordered if r.action == PolicyAction.SUPPORT]
    probe_rules = [r for r in ordered if r.action == PolicyAction.PROBE_ONLY]

    for pr in probe_rules:
        if _rule_hit(pr, sig, minus_gates, plus_gates):
            triggered.append(pr.id)

    # Layer 1: LOCKED_HOLD（强制不可覆盖，无视任何 support / exempt / legacy_overrides）
    for rule in locked_rules:
        if _rule_hit(rule, sig, minus_gates, plus_gates):
            triggered.append(rule.id)
            return DecisionResult(
                admit=False,
                char=pick.char,
                channel=None,
                reason_code=f"hold:{rule.id}",
                triggered_rules=tuple(triggered),
                overridden_risks=tuple(overridden),
                probes=probes,
            )

    # Layer 2: HARD_VETO（仅显式 exempt_sources、特定几何 support 或书级非锁定 pass 覆写可豁免）
    # 数据驱动修复（QTW 004 5/5 放对 + SKZM 01 1/1 误拦）：
    # seed_admit_cell.py 规定 coord_conflict 只拦 match_ref；若后续 ref_lib 以强字形库一致
    # （verdict=same、gap>=0.03、lib_top==ref==pick、base_admit=True）正当放行，不回溯误拦。
    ref_lib_strong_coord_exempt = bool(
        base_admit
        and sig.source.channel == "ref_lib"
        and pick.char
        and sig.candidates.lib_top == pick.char
        and sig.candidates.ref.char == pick.char
        and sig.candidates.lib_verdict == "same"
        and (sig.candidates.lib_gap is None or sig.candidates.lib_gap >= 0.03)
    )
    clear_vis_admit = bool(
        clear_vis is not None
        and (
            (clear_vis.track == "var" and CLEAR_VIS_ENABLE_VAR)
            or (clear_vis.track == "gap" and CLEAR_VIS_ENABLE_GAP)
            or (clear_vis.track == "diff" and CLEAR_VIS_ENABLE_DIFF)
        )
    )
    if clear_vis is not None and not clear_vis_admit:
        _cv_pr = f"probe:clear_vis_{clear_vis.track}"
        if _cv_pr not in probes:
            probes = tuple(sorted((*probes, _cv_pr)))
        _cv_rid = f"clear_vis_{clear_vis.track}"
        if _cv_rid not in triggered:
            triggered.append(_cv_rid)
    for rule in hard_rules:
        if _rule_hit(rule, sig, minus_gates, plus_gates):
            triggered.append(rule.id)
            sup_exempt = _GEOM_SUPPORT_EXEMPT.get(rule.id)
            if (
                rc in rule.exempt_sources
                or (sup_exempt and sup_exempt in sig.supports)
                or (rule.id == "coord_conflict" and ref_lib_strong_coord_exempt)
                # 圈号先被 symbol_review 一律降待审，再由这两个通道按空位／判形接回来：最后一步是接回的就不再拦
                or (rule.id == "symbol_review" and bool(plus_gates & _SYMBOL_RESTORE_GATES))
                or (
                    rule.id == "shadow_veto"
                    and clear_vis_admit
                    and clear_vis is not None
                    and sig.candidates.shadow_veto_pick == clear_vis.char
                )
                or _is_book_passed(rule)
            ):
                overridden.append(rule.id)
                continue
            return DecisionResult(
                admit=False,
                char=pick.char,
                channel=None,
                reason_code=f"hold:{rule.id}",
                triggered_rules=tuple(triggered),
                overridden_risks=tuple(overridden),
                probes=probes,
            )

    # L2 清晰视觉身份（已通过 L0 锁定 + L1 几何/去框/物理安全 + 双视觉一致）：
    # 不再被旧瀑布遗留的 variant_tie / replace_align / ref_lib_variant 等 L3 软风险误拦。
    if clear_vis_admit and clear_vis is not None:
        _cv_rid = f"clear_vis_{clear_vis.track}"
        if _cv_rid not in triggered:
            triggered.append(_cv_rid)
        return DecisionResult(
            admit=True,
            char=clear_vis.char,
            channel=_cv_rid,
            reason_code=f"admit:{_cv_rid}",
            triggered_rules=tuple(triggered),
            overridden_risks=tuple(overridden),
            probes=probes,
        )

    # Layer 3: COMBO_RULE（经同源去重后真正达到 >=2 路独立证据或书级非锁定 pass 覆写方可解锁）
    for rule in combo_rules:
        if _rule_hit(rule, sig, minus_gates, plus_gates):
            triggered.append(rule.id)
            if rc in rule.exempt_sources or ind_n >= 2 or _is_book_passed(rule):
                overridden.append(rule.id)
                continue
            return DecisionResult(
                admit=False,
                char=pick.char,
                channel=None,
                reason_code=f"hold:{rule.id}",
                triggered_rules=tuple(triggered),
                overridden_risks=tuple(overridden),
                probes=probes,
            )

    # Layer 4: SOFT_RISK vs SUPPORT
    _special_support_gates: dict[str, str] = {
        "symbol_ref_blank_admit": "symbol_ref_blank",
        "symbol_shape_admit": "symbol_shape",
    }
    _mixed_admit_gates: tuple[str, ...] = (
        "rare_ref_sparse",
        "rr_shape",
        "wu_shape",
        "hou_shape",
        "part_shape",
        "pair_shape",
        "book_knn",
        "near_knn",
        "p_ref",
        "fold",
    )
    trail_plus_supports: list[str] = []
    for sr in support_rules:
        if _rule_hit(sr, sig, minus_gates, plus_gates):
            triggered.append(sr.id)
            gate = sr.legacy_gate or _special_support_gates.get(sr.id)
            if gate and gate in plus_gates:
                trail_plus_supports.append(sr.id)

    for mg in _mixed_admit_gates:
        if mg in plus_gates:
            trail_plus_supports.append(mg)

    lib_opposes_pick = bool(sig.candidates.lib_top and pick.char and sig.candidates.lib_top != pick.char)
    text_only_ind = bool(ind_groups) and (ind_groups <= frozenset({"AI_JUDGMENT", "TEXT_REF"}))

    _text_only_guard_soft = frozenset({"variant_tie", "guard_variant_tie", "ref_ctx_variant_form", "match_ref_nm_gap"})
    blocking_soft: Optional[PolicyRule] = None
    for rule in soft_rules:
        if _rule_hit(rule, sig, minus_gates, plus_gates):
            triggered.append(rule.id)
            can_ind_override = ind_soft >= 2 and not (
                text_only_ind and (
                    (rule.id == "near_form_risk" and not base_admit and lib_opposes_pick and ctx_ovr is None)
                    or rule.id in _text_only_guard_soft
                )
            )
            if rc in rule.exempt_sources or can_ind_override or _is_book_passed(rule):
                overridden.append(rule.id)
            elif blocking_soft is None:
                blocking_soft = rule

    if blocking_soft is not None:
        return DecisionResult(
            admit=False,
            char=pick.char,
            channel=None,
            reason_code=f"hold:{blocking_soft.id}",
            triggered_rules=tuple(triggered),
            overridden_risks=tuple(overridden),
            probes=probes,
        )

    # Resolved blank-under-seal / blank-ink non-char cell (admit=True, char=None, channel in ("seal", "blank_ink"))
    if pick.char is None and sig.source.channel in ("seal", "blank_ink") and (
        base_admit
        or bool(trail_plus_supports)
        or any(act == "+" and chan == sig.source.channel for _n, act, _c, chan in sig.legacy_trail)
    ):
        return DecisionResult(
            admit=True,
            char=None,
            channel=sig.source.channel,
            reason_code="admit:seal_blank" if sig.source.channel == "seal" else "admit:blank_ink",
            triggered_rules=tuple(triggered),
            overridden_risks=tuple(overridden),
            probes=probes,
        )

    contract_pc_reason: Optional[str] = None
    if pick.char and not base_admit and rc not in ("user", "member"):
        if "sup:pair_clf_contract_diff" in sig.supports and any(
            pc.contract_eligible is True and pc.pair_kind == "diff" and pc.char == pick.char
            for pc in sig.candidates.pair_clf
        ):
            contract_pc_reason = "admit:pair_clf_contract_diff"
        elif "sup:pair_clf_contract_same" in sig.supports and any(
            pc.contract_eligible is True and pc.pair_kind == "same" and pc.char == pick.char
            for pc in sig.candidates.pair_clf
        ):
            contract_pc_reason = "admit:pair_clf_contract_same"

    if not base_admit and rc not in ("user", "member") and not trail_plus_supports and contract_pc_reason is None:
        # Strict 0->1 promotion guard: passive signal-tag supports (e.g. sup:pair_clf_agree)
        # cannot unilaterally promote a pending cell at ind_n < 2.
        has_positive = ind_soft >= 2
    else:
        has_positive = bool(
            trail_plus_supports
            or contract_pc_reason is not None
            or ind_soft >= 2
            or "sup:user_pin" in sig.supports
            or "sup:member_pin" in sig.supports
            or (base_admit and "sup:lib_human_same" in sig.supports)
            or (base_admit and "sup:iron_match" in sig.supports)
            or (base_admit and "sup:lone_yi_juan" in sig.supports)
            or (base_admit and "sup:symbol_ref_blank" in sig.supports)
            or (base_admit and "sup:symbol_shape" in sig.supports)
            or base_admit
        )
    if pick.char and has_positive:
        if rc == "user":
            reason, out_ch = "admit:user_pin", (pick.channel or sig.source.channel)
        elif ind_n >= 2:
            reason, out_ch = "admit:dual_independent", (pick.channel or sig.source.channel)
        elif ctx_ovr is not None:
            reason, out_ch = "admit:ctx_override", (pick.channel or sig.source.channel)
        elif contract_pc_reason is not None and not trail_plus_supports and not base_admit:
            reason, out_ch = contract_pc_reason, "pair_clf"
        else:
            reason, out_ch = "admit:support", (pick.channel or sig.source.channel)
        return DecisionResult(
            admit=True,
            char=pick.char,
            channel=out_ch,
            reason_code=reason,
            triggered_rules=tuple(triggered),
            overridden_risks=tuple(overridden),
            probes=probes,
        )
    return DecisionResult(
        admit=False,
        char=pick.char,
        channel=None,
        reason_code="hold:no_support",
        triggered_rules=tuple(triggered),
        overridden_risks=tuple(overridden),
        probes=probes,
    )


def decide_admit(
    sig: CellSignals,
    rules: tuple[PolicyRule, ...] = POLICY_RULES,
    *,
    pick: Optional[PickResult] = None,
    legacy_overrides: Optional[dict[str, str]] = None,
    mode: str = "compat",
    current_admit: bool = False,
    current_char: Optional[str] = None,
    current_channel: Optional[str] = None,
    ctx_ovr: Optional[CtxOverride] = None,
    mixed: bool = False,
    clear_vis: Optional[ClearVisualHit] = None,
) -> DecisionResult:
    """放行接口：`mode="compat"|"compat_trail"|"shadow"` 严格重放 trail；`mode="engine_tight"` 只落 `1→0` 收紧；`mode="engine"` 启用完整 5 层正交求值。"""
    eff_pick = pick or pick_char(
        sig,
        current_char=current_char,
        current_channel=current_channel,
        mode=mode,
    )
    if mode == "engine":
        return _evaluate_engine(
            sig,
            eff_pick,
            rules,
            current_admit=current_admit,
            legacy_overrides=legacy_overrides,
            ctx_ovr=ctx_ovr,
            mixed=mixed,
            clear_vis=clear_vis,
        )

    # compat / compat_trail / shadow / engine_tight base replay: 100% 等价 admit_score.replay
    legacy_rules = _ar.rules_for(legacy_overrides)
    replayed = _replay_trail_from_signals(
        sig,
        legacy_rules,
        fallback_admit=current_admit,
        fallback_char=current_char,
        fallback_channel=current_channel,
    )
    if replayed is not None:
        c_admit, c_char, c_chan = replayed
    else:
        c_admit, c_char, c_chan = bool(current_admit), current_char, current_channel

    if mode == "engine_tight":
        eng_res = _evaluate_engine(
            sig,
            eff_pick,
            rules,
            current_admit=current_admit,
            legacy_overrides=legacy_overrides,
        )
        if not c_admit and eng_res.admit:
            return DecisionResult(
                admit=False,
                char=c_char,
                channel=c_chan,
                reason_code="hold:engine_tight_no_promote",
                triggered_rules=eng_res.triggered_rules,
                overridden_risks=eng_res.overridden_risks,
                probes=eng_res.probes,
            )
        return eng_res

    minus_gates = frozenset(name for name, act, _c, _ch in sig.legacy_trail if act == "-")
    plus_gates = frozenset(name for name, act, _c, _ch in sig.legacy_trail if act == "+")
    hits = tuple(
        r.id
        for r in sorted(rules, key=lambda x: (x.priority, x.id))
        if _rule_hit(r, sig, minus_gates, plus_gates)
    )
    return DecisionResult(
        admit=c_admit,
        char=c_char,
        channel=c_chan,
        reason_code="compat_trail" if replayed is not None else "compat_base",
        triggered_rules=hits,
        overridden_risks=(),
        probes=tuple(sorted(sig.probes)),
    )


_LOW_SIGNAL_PROBES: frozenset[str] = frozenset({"probe:lib_origin_no_origin", "probe:replace_align"})


def _should_write_trace(sig: CellSignals, compat_admit: bool, shadow_admit: bool) -> bool:
    return bool(
        sig.legacy_trail
        or (sig.probes - _LOW_SIGNAL_PROBES)
        or sig.risks
        or (compat_admit != shadow_admit)
        or (not compat_admit)
    )


SCORER_PATH_ENV = "GUJI_ADMIT_SCORER_PATH"
BUNDLED_SCORER_ALIASES: frozenset[str] = frozenset({"bundled", "default", "v2", "v2_char"})


def bundled_shadow_scorecard_path() -> Path:
    """返回仓内随包发布的只读 v2-char 单调校准打分卡路径（`<repo_root>/config/admit_scorer_v2_char.json`）。"""
    return Path(__file__).resolve().parents[2] / "config" / "admit_scorer_v2_char.json"


@lru_cache(maxsize=8)
def _load_scorecard_cached(path_str: str) -> CalibratedScorecard:
    return CalibratedScorecard.load_json(path_str)


def load_shadow_scorecard(spec: str | Path) -> CalibratedScorecard:
    """按别名（`bundled|default|v2|v2_char`）或文件路径加载并按解析后路径缓存只读 `CalibratedScorecard`。"""
    raw = str(spec).strip()
    if raw.lower() in BUNDLED_SCORER_ALIASES:
        target = bundled_shadow_scorecard_path().resolve()
    else:
        target = Path(raw).resolve()
    return _load_scorecard_cached(str(target))


def load_default_shadow_scorecard() -> Optional[CalibratedScorecard]:
    """按需读取 `GUJI_ADMIT_SCORER_PATH` 并按路径缓存只读 `CalibratedScorecard`（未设/空串返回 None，零开销）。

    支持特殊别名 `bundled` / `default` / `v2` / `v2_char` 解析至 `bundled_shadow_scorecard_path()`。
    """
    raw = (os.environ.get(SCORER_PATH_ENV) or "").strip()
    if not raw:
        return None
    return load_shadow_scorecard(raw)


@lru_cache(maxsize=1)
def default_same_semantic_variant() -> Optional[Callable[[str, str], bool]]:
    """懒加载 `VariantMap.semantic` 判同义异体（供 `cell_signals` 计算 `risk:pair_clf_oppose` 与异体/形差信号）。"""
    try:
        from ..clustering.variants import VariantMap
        vm = VariantMap.load()
        return lambda a, b: vm.semantic(a) == vm.semantic(b)
    except (ImportError, OSError):
        return None


@lru_cache(maxsize=1)
def default_pair_kind() -> Optional[Callable[[str, str], Optional[str]]]:
    """懒加载 L0 `pair_kind.pair_kind` 查 `variants.pairkind.tsv`（返回 `"V"|"C"|None`）。"""
    try:
        from ..pair_kind import pair_kind
        return pair_kind
    except (ImportError, OSError):
        return None


@lru_cache(maxsize=1)
def default_jp_new_forms() -> Optional[frozenset[str]]:
    """懒加载 `config/dicts/jp_shinjitai.tsv` 新字体集合（供 `cell_signals` 标注 `jp_new_form_conflict`）。"""
    try:
        jp_path = Path(__file__).resolve().parents[2] / "config" / "dicts" / "jp_shinjitai.tsv"
        if not jp_path.is_file():
            return None
        out: set[str] = set()
        for line in jp_path.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            fields = line.split("\t")
            if len(fields) >= 2 and fields[1] and fields[0] != fields[1]:
                out.add(fields[1])
        return frozenset(out) if out else None
    except OSError:
        return None


def apply_policy_page(
    res: Any,
    *,
    rules: tuple[PolicyRule, ...] = POLICY_RULES,
    legacy_overrides: Optional[dict[str, str]] = None,
    mode: Optional[str] = None,
    cstate: Any = None,
    gm: Any = None,
    align: Any = None,
    ctx: Any = None,
    ctx_decide: Any = None,
    origins: Optional[dict[str, str]] = None,
    ocr: Any = None,
    rare: Any = None,
    keben_counts: Optional[dict[str, int]] = None,
    same_semantic_variant: Optional[Callable[[str, str], bool]] = None,
    pair_kind_fn: Optional[Callable[[str, str], Optional[str]]] = None,
    jp_new_forms: Optional[frozenset[str]] = None,
    pair_contracts: Optional[dict[str, Any]] = None,
    scorecard: Optional[CalibratedScorecard] = None,
    untracked: int = 0,
    mixed_groups: Optional[tuple] = None,
    are_variants_fn: Optional[Callable[[str, str], bool]] = None,
    ids_subset_fn: Optional[Callable[[str, str], bool]] = None,
    family_chars: Optional[frozenset[str]] = None,
) -> Counter:
    """在 `_final_gate` 末尾按 `mode` 跑策略引擎并按需写入紧凑 `evidence.decision_trace`。

    - `off`：立即返回空 Counter，不碰产物；
    - `shadow` / `compat`：绝不改变 `rec.admit`/`rec.char`/`rec.channel`（100% 与 `admit_score.final_gate` 等价）；
    - `engine_tight`：仅落 `1→0` 收紧（`compat=True → engine=False`），抑制 `0→1` 放宽并计入 `policy_suppressed_0_to_1`；
    - `engine`：按 5 层正交策略结果完整写回 `rec.admit`/`rec.char`/`rec.channel`；
    - 可选 shadow `CalibratedScorecard`（显式传 `scorecard` 或设置 `GUJI_ADMIT_SCORER_PATH`）：只读打分，绝不改放行结果；
    - 仅在 `trail` / `probes` / `risks` 非空、`compat != shadow`、`not admit` 或 shadow scorer 与当前决策存在分歧时写 `evidence.decision_trace`。
    """
    eff_mode = (mode or policy_mode()).strip().lower()
    cnt: Counter = Counter()
    if eff_mode == "off":
        return cnt
    if eff_mode not in VALID_MODES:
        eff_mode = DEFAULT_MODE

    if eff_mode == "compat" and untracked:
        cnt["policy_untracked"] += int(untracked)

    eff_card = scorecard if scorecard is not None else load_default_shadow_scorecard()
    rail_rule_ids: frozenset[str] = (
        frozenset(r.id for r in rules if r.action in (PolicyAction.LOCKED_HOLD, PolicyAction.HARD_VETO))
        if eff_card is not None
        else frozenset()
    )

    eff_same_sem = default_same_semantic_variant() if same_semantic_variant is None else same_semantic_variant
    eff_pair_kind = default_pair_kind() if pair_kind_fn is None else pair_kind_fn
    eff_jp_new = default_jp_new_forms() if jp_new_forms is None else jp_new_forms
    eff_mixed = default_mixed_groups() if mixed_groups is None else mixed_groups
    eff_are_var = default_are_variants() if are_variants_fn is None else are_variants_fn
    eff_ids_sub = default_ids_subset_fn() if ids_subset_fn is None else ids_subset_fn
    eff_fam = default_family_chars() if family_chars is None else family_chars
    signals = build_page_signals(
        res,
        cstate=cstate,
        gm=gm,
        align=align,
        ctx=ctx,
        ctx_decide=ctx_decide,
        origins=origins,
        ocr=ocr,
        rare=rare,
        keben_counts=keben_counts,
        same_semantic_variant=eff_same_sem,
        pair_kind_fn=eff_pair_kind,
        jp_new_forms=eff_jp_new,
        pair_contracts=pair_contracts,
    )
    recs = [r for col in (res.columns or []) for r in (col.chars or [])]

    for rec, sig in zip(recs, signals):
        pick = pick_char(
            sig,
            current_char=rec.char,
            current_channel=rec.channel,
            current_provenance=rec.provenance,
            mode=eff_mode,
        )
        compat_res = decide_admit(
            sig,
            rules,
            pick=pick,
            legacy_overrides=legacy_overrides,
            mode="compat",
            current_admit=bool(rec.admit),
            current_char=rec.char,
            current_channel=rec.channel,
        )
        clear_vis = (
            clear_visual_identity(
                sig,
                pick,
                cur_admit=bool(rec.admit),
                same_semantic_variant=eff_same_sem,
                are_variants_fn=eff_are_var,
                pair_kind_fn=eff_pair_kind,
                ids_subset_fn=eff_ids_sub,
                family_chars=eff_fam,
                mixed_groups=eff_mixed,
                jp_new_forms=eff_jp_new,
            )
            if eff_mode == "engine" else None
        )
        ctx_ovr = (
            ctx_override(sig, pick, pair_kind_fn=eff_pair_kind, cur_admit=bool(rec.admit), mixed_groups=eff_mixed)
            if eff_mode == "engine" else None
        )
        engine_pick = pick
        if ctx_ovr is not None and ctx_ovr.from_char:
            engine_pick = PickResult(
                char=ctx_ovr.char, channel="context", provenance="context",
                pick_reason="ctx_override_" + ctx_ovr.kind,
            )
        engine_res = decide_admit(
            sig,
            rules,
            pick=engine_pick,
            legacy_overrides=legacy_overrides,
            mode="engine",
            current_admit=bool(rec.admit),
            ctx_ovr=ctx_ovr,
            mixed=(eff_mode == "engine" and mixed_group_of(sig, engine_pick.char, eff_mixed) is not None),
            clear_vis=clear_vis,
        )
        agree = compat_res.admit == engine_res.admit
        if agree:
            cnt["policy_agree"] += 1
        else:
            cnt["policy_disagree"] += 1
            if compat_res.admit and not engine_res.admit:
                cnt["policy_1_to_0"] += 1
            elif not compat_res.admit and engine_res.admit:
                cnt["policy_0_to_1"] += 1

        if eff_mode == "engine":
            before = (bool(rec.admit), rec.char, rec.channel)
            prev_char = rec.char
            new_char = engine_res.char if engine_res.admit else rec.char
            after = (bool(engine_res.admit), new_char, engine_res.channel)
            if after != before:
                rec.admit, rec.char, rec.channel = after
                cnt["policy_changed"] += 1
            if (
                engine_res.admit
                and engine_res.reason_code in ("admit:pair_clf_contract_diff", "admit:pair_clf_contract_same")
                and new_char
            ):
                match_pc = next(
                    (
                        pc for pc in sig.candidates.pair_clf
                        if pc.contract_eligible is True and pc.char == new_char
                        and (
                            (engine_res.reason_code == "admit:pair_clf_contract_diff" and pc.pair_kind == "diff")
                            or (engine_res.reason_code == "admit:pair_clf_contract_same" and pc.pair_kind == "same")
                        )
                    ),
                    None,
                )
                if match_pc is not None:
                    ev_pc = dict(rec.evidence or {})
                    ev_pc["pair_clf_admit"] = {
                        "clf": match_pc.clf or "",
                        "pair": match_pc.pair,
                        "tier": match_pc.tier,
                        "p": match_pc.p,
                        "char": new_char,
                        "kind": match_pc.pair_kind,
                        "contract": match_pc.contract_reason or "",
                        **({"variant_policy": True} if match_pc.pair_kind == "same" else {}),
                    }
                    # 防自我复制：lib_backfill.select 认 evidence.pair_form，不把分类器放行格回灌字形库
                    ev_pc["pair_form"] = {
                        "from": prev_char,
                        "to": new_char,
                        "pair": match_pc.pair,
                        "tier": match_pc.tier,
                        "p": match_pc.p,
                        "rank": None,
                        "via": "pair_clf_contract",
                    }
                    rec.evidence = ev_pc
                    cnt[f"policy_{engine_res.reason_code[6:]}"] += 1
            if compat_res.admit and not engine_res.admit and engine_res.reason_code.startswith("hold:"):
                _hid = engine_res.reason_code[5:]
                _cur_d = list(rec.doubts or ())
                if _hid and _hid not in _cur_d:
                    _cur_d.append(_hid)
                    rec.doubts = _cur_d
            if clear_vis is not None and engine_res.admit and engine_res.reason_code == f"admit:clear_vis_{clear_vis.track}":
                ev_cv = dict(rec.evidence or {})
                cv_meta: dict[str, Any] = {
                    "track": clear_vis.track,
                    "char": clear_vis.char,
                    "from": clear_vis.from_char,
                    "vis2": clear_vis.vis2_src,
                }
                if clear_vis.ref_char and clear_vis.ref_char != clear_vis.char:
                    cv_meta["ref_diff"] = clear_vis.ref_char
                if clear_vis.ref_lib_count is not None:
                    cv_meta["ref_lib_count"] = clear_vis.ref_lib_count
                ev_cv["clear_visual"] = cv_meta
                rec.evidence = ev_cv
                rec.provenance = "auto"
                cnt[f"policy_clear_vis_{clear_vis.track}"] += 1
            elif clear_vis is not None and not engine_res.admit:
                cnt[f"policy_probe_clear_vis_{clear_vis.track}"] += 1
            if ctx_ovr is not None and engine_res.admit and engine_res.reason_code != "admit:user_pin":
                ev_co = dict(rec.evidence or {})
                ev_co["ctx_override"] = {
                    "kind": ctx_ovr.kind, "char": ctx_ovr.char, "from": ctx_ovr.from_char,
                    "p": round(ctx_ovr.p, 5), "reason": engine_res.reason_code,
                }
                rec.evidence = ev_co
                cnt[f"policy_ctx_override_{ctx_ovr.kind}"] += 1
                if ctx_ovr.from_char and new_char == ctx_ovr.char:
                    rec.provenance = "context"
            target_admit = bool(engine_res.admit)
        elif eff_mode == "engine_tight":
            if compat_res.admit and not engine_res.admit:
                before = (bool(rec.admit), rec.char, rec.channel)
                after = (False, rec.char, engine_res.channel)
                if after != before:
                    rec.admit, rec.char, rec.channel = after
                    cnt["policy_changed"] += 1
                if engine_res.reason_code.startswith("hold:"):
                    _hid = engine_res.reason_code[5:]
                    _cur_d = list(rec.doubts or ())
                    if _hid and _hid not in _cur_d:
                        _cur_d.append(_hid)
                        rec.doubts = _cur_d
            elif not compat_res.admit and engine_res.admit:
                cnt["policy_suppressed_0_to_1"] += 1
            target_admit = bool(compat_res.admit and engine_res.admit)
        else:
            target_admit = bool(compat_res.admit)

        sc_trace: Optional[ScoreTrace] = None
        if eff_card is not None:
            rail_block: Optional[str] = None
            if (
                not engine_res.admit
                and engine_res.reason_code.startswith("hold:")
                and engine_res.reason_code[5:] in rail_rule_ids
            ):
                rail_block = engine_res.reason_code
            sc_trace = score_cell(sig, eff_card, char=pick.char, rail_block=rail_block)
            if sc_trace.admit == target_admit:
                cnt["scorer_agree"] += 1
            else:
                cnt["scorer_disagree"] += 1
            if target_admit and not sc_trace.admit:
                cnt["scorer_high_risk_admit"] += 1
        scorer_disagree = sc_trace is not None and (sc_trace.admit != target_admit)

        if _should_write_trace(sig, bool(compat_res.admit), bool(engine_res.admit)) or scorer_disagree or clear_vis is not None:
            ind_groups = independent_groups(sig.candidates, sig.supports, sig.risks, char=engine_pick.char)
            hits = list(
                engine_res.triggered_rules
                if eff_mode in ("engine", "engine_tight")
                else compat_res.triggered_rules
            )
            trace: dict[str, Any] = {
                "mode": eff_mode,
                "compat": bool(compat_res.admit),
                "shadow": bool(engine_res.admit),
                "agree": bool(agree),
                "ind": sorted(ind_groups),
                "ind_n": independent_count(ind_groups),
                "hits": hits,
                "pick": engine_res.char if (clear_vis is not None and engine_res.admit and engine_res.reason_code.startswith("admit:clear_vis_")) else engine_pick.char,
            }
            if clear_vis is not None:
                _cv_key = "clear_vis" if (engine_res.admit and engine_res.reason_code.startswith("admit:clear_vis_")) else "clear_vis_probe"
                trace[_cv_key] = {
                    "track": clear_vis.track,
                    "char": clear_vis.char,
                    "vis2": clear_vis.vis2_src,
                    **({"ref_diff": clear_vis.ref_char} if clear_vis.ref_char else {}),
                }
            if ctx_ovr is not None:
                trace["ctx_override"] = {"kind": ctx_ovr.kind, "from": ctx_ovr.from_char, "p": round(ctx_ovr.p, 5)}
            if (not engine_res.admit or not compat_res.admit) and engine_res.reason_code:
                trace["reason"] = engine_res.reason_code
            if sc_trace is not None:
                trace["scorer"] = sc_trace.to_compact_dict()
            ev = dict(rec.evidence or {})
            ev[DECISION_TRACE_KEY] = trace
            rec.evidence = ev
            cnt["policy_traced"] += 1

    return cnt
