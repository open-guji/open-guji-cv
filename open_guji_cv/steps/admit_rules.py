# -*- coding: utf-8 -*-
"""证据计分规则表（CV0 2026-12-23；用户 12-22 17:41 PST 定「定字放行十六道检查并成一次计分」）。

放在代码里而不是 config/：本步指纹认代码模块，改表＝改产物，必须让各书过期重算。

`RISKS`：后处理遍名（`admit_score.gate_name`）→ 动作。只管这一遍造成的「放行→待审」（`-` 步）：
- `hold`：照降（现行为）。一期全部是 hold，结果与现行逐格相同。
- `pass`：这道风险不降、保留降之前的字与通道（二期按证据组合放开时用；每改一行都要几本书回放、翻转格人点零错）。
升级（`+`）与放行中改字（`c`）一律照做，不看表。表里没有的遍按 hold，并在日志里报 `unknown:<遍名>`。

`LOCKED`：人裁自身与排除类，表里永远是 hold，`pass` 写了也不认（人裁格一格都不能被计分改动）。

`CHANNEL_HOLDS`：写在放行通道里面的闸，它们让通道不放行、不产生 `-` 步，一期只登记位置与疑问码；
二期拆通道（CV4 长期计划 PATCH D）时改成风险标记进 `RISKS`。

`PLANNED`：CV4 放行闸现状清单 B 表（只有设计、没代码）。用户 12-23 前定：直接写成本表条目，不另加开关、不另做闸。

对照：ai-team domain/CV/CV4/放行闸现状清单-证据计分用-1223.md（A 表每行在下面都有条目，见各行注）。
"""
from __future__ import annotations

HOLD = "hold"
PASS = "pass"

#: 遍名 → 动作。注释：方向（降／升／混）＋对应现状清单 A 表哪一行。
RISKS: dict[str, str] = {
    # —— group_flow 阶段 ——
    "group_flow": HOLD,            # 混；字组统一流程
    "rr_shape": HOLD,              # 混
    "wu_shape": HOLD,              # 混
    "hou_shape": HOLD,             # 混（group_flow 与 checks 各一次）
    "part_shape": HOLD,            # 混
    "pair_shape": HOLD,            # 混
    "book_knn": HOLD,              # 混
    "near_knn": HOLD,              # 混
    "p_ref": HOLD,                 # 混
    "pair_clf_admit": HOLD,        # 升（CV4 12-24）：异体字对分类器按字对×书放行待审格；升级照做不看表，登记只为表覆盖全部遍
    "fold": HOLD,                  # 混
    # —— lanes 阶段 ——
    "rare_ref": HOLD,              # 升为主；通道内 rare_ref_wenyi_hold／rare_ref_variant_hold／rare_ref_top_oppose_hold 见 CHANNEL_HOLDS（A 表「收紧批」「rare_ref_variant_hold」）
    "shadow_veto": HOLD,           # 降
    "seal_blank_flip": HOLD,       # 降
    "review_lanes": HOLD,          # 升为主；通道内 witness3_near_pair_hold 见 CHANNEL_HOLDS（A 表「收紧批」）
    "blank_ink": HOLD,
    "header_formula": HOLD,
    "pua_rule": HOLD,
    "lone_yi_juan": HOLD,          # 升（CV4 12-25）：孤立「一」下接「卷」放行（目录页印刷一）；升级照做不看表，登记只为表覆盖全部遍
    "follow_ref": HOLD,            # A 表「四条旧简繁」follow_ref_skip_simplified 在通道内（不放，不产生 - 步）
    "edge_pair": HOLD,
    "ref_lib_coord": HOLD,
    "ref_topk": HOLD,
    "rare_ref_sparse": HOLD,
    "solo_5b": HOLD,
    "char_track": HOLD,
    "ref_lib_5b_veto": HOLD,       # 降；5b 否决
    # —— checks 阶段 ——
    "pua_code": HOLD,
    "pua_code_admit": HOLD,
    "vis_ruling": HOLD,            # 人裁（LOCKED）
    "wenyi_cache": HOLD,
    "seed_wenyi": HOLD,
    "symbol_review": HOLD,
    "symbol_ref_blank": HOLD,
    "symbol_shape": HOLD,
    "ring_guard": HOLD,            # 圈形守卫（CV4 12-23）：图判圈的已放行非符号字格→改放 ○（c）或退待审（-）
    "consensus_lib": HOLD,
    "agree_admit": HOLD,
    #   C-1 块（A 表「C-1 checks 后置块」）
    "stroke_veto": HOLD,
    "pair_form": HOLD,             # 改字不降
    "ref_error": HOLD,
    "ref_simplified": HOLD,        # A 表「四条旧简繁」ref_simplified_veto
    "ref_conv": HOLD,              # A 表 ref_conv_hold
    "variant_tie": HOLD,           # A 表 variant_tie（含 variant_tie_gap）
    "simp_tie": HOLD,              # A 表「四条旧简繁」ref_simp_tie_hold
    "ref_diff_hold": HOLD,
    "human_unbound": HOLD,         # 人裁绑丢（LOCKED）
    # —— holds 阶段 ——
    "evict_review": HOLD,          # A 表「撤库闸 X06」（来源被撤的库刻例）＋书级 hold_cols
    "human_skip": HOLD,            # 人裁（LOCKED）
    "ai_veto": HOLD,               # A 表 ai_veto（AI 判不对→退审）
    #   C-2 块（A 表「C-2 holds 块」「iron_near_pair／near_pair_noref」）
    "iron_near_pair": HOLD,
    "near_pair_noref": HOLD,
    "iron_noref": HOLD,
    "group_flow_variant_weak": HOLD,
    "jiazhu_uneven": HOLD,
    "seg_box": HOLD,
    "flat_bar": HOLD,
    "tall_box": HOLD,              # 一框吞两字闸（CV4 12-24）：框高≥本列中位1.5倍、整理本字空、cell_type=char 的已放行格（用户裁定人裁钉除外）→退待审
    "small_box": HOLD,             # 过小框闸（CV4 12-24，CV2 盘点转来）：本列相对口径下的扁长条／墨点／碎框已放行格（一二三＋整理本同字、用户裁定人裁钉除外）→退待审
    "noref_bar": HOLD,             # 无整理本字的一二三闸（CV4 12-25，CV0 定）：放行字是一二三而整理本这一位没有字的已放行格（lone_yi、用户裁定人裁钉除外）→退待审
    "seal_channel_guard": HOLD,    # U6: seal 通道自动放行护栏（连续重复片段／缺独立高置信非印章证据）→退待审
    "ghost_u_jump": HOLD,          # U7: 同列同车道 u 跳号幽灵格闸（|next.u-prev.u|<=2 且 |cur.u-prev.u|>100）→退待审
    "scratch_suspect": HOLD,       # 细长竖条旗闸（CV4 12-24，CV0 定）：cell_shrink 打 scratch_suspect 的已放行格（用户裁定人裁钉除外）→退待审
    "near_agree": HOLD,
    "foreign_hold": HOLD,          # 字框外来墨／质量模型
    "ink_mark": HOLD,              # 混
    "open_set": HOLD,
    "codepoint": HOLD,             # 改字（码位归一）
    # —— 收尾（seed_admit.run_page）——
    "alt_hold": HOLD,              # 备选切法列
    "alt_noref": HOLD,             # 备选列无对位字
    "table_hold": HOLD,            # 表格格不放行
    "model_marks": HOLD,           # 模型切法列：切坏／排除标记接到新格送审
    "model_ref_only": HOLD,        # 模型切法列：框变了又没有人裁刻例作证（CV2 54a768c9）
    # —— 二期风险标记（steps/admit_risks.py）——
    "pair_clf_opposite": HOLD,     # 降；库首位替换了整理本字，而 3b 终判档与整理本同指另一形（归类表 B14）
    "pair_clf_oppose": HOLD,       # 降；3b 终判档反对放行字（任何非人裁通道，CV4 12-25，全唐文误字成因）
    "no_exemplar": HOLD,           # 降；放行字本书无刻例、库首位高把握是另一字（CV4 12-25，CV0 定）
    "ctx_oppose": HOLD,            # 降；语料上下文（context_layered）强烈反对放行字、字形分又几乎打平（2026-12-24 用户定）
    "lib_tie_pair": HOLD,          # 降；本书登记异体对两形平局（书层表 char_decide.tie_pairs 的 active 字对；CV4 12-23），表空＝不动
    "ref_only_form": HOLD,         # 整理本不能单独证明字形：U1（库首位是同对另一形）＋自动刻例不独立＋match_ref 只差字形，合成一条
}

#: 人裁自身、排除名单、表格格：计分永远不放开
LOCKED: frozenset[str] = frozenset({"vis_ruling", "human_unbound", "human_skip", "evict_review", "ai_veto", "table_hold"})

#: 通道内的闸（不产生 - 步）：名 → (位置, 疑问码或说明)
CHANNEL_HOLDS: dict[str, tuple[str, str]] = {
    "witness3_near_pair_hold": ("seed_admit_lanes witness3 通道", "doubts: witness3_near_pair"),
    "witness3_top_oppose_hold": ("seed_admit_lanes witness3 通道", "doubts: witness3_top_oppose"),
    "coord_fallback_top_oppose_hold": ("seed_admit_lanes coord_fallback 通道", "doubts: coord_fallback_top_oppose"),
    "rare_ref_wenyi_hold": ("seed_admit_lanes._rare_ref_ok", "通道返回 None，无疑问码"),
    "rare_ref_variant_hold": ("seed_admit_lanes._rare_ref_ok", "通道返回 None，无疑问码"),
    "rare_ref_top_oppose_hold": ("seed_admit_lanes._rare_ref_top_oppose", "evidence.lane_skip，无疑问码"),
    "guard_variant_tie": ("seed_admit_cell 收尾（guard==variant_tie）", "doubts: variant_tie"),
    "context_variant_tie": ("seed_admit_cell 文意通道", "doubts: context_variant_form"),
    "follow_ref_skip_simplified": ("seed_admit_lanes follow_ref 通道", "不放，无疑问码"),
}

#: 只有设计、没代码（CV4 现状清单 B 表）：直接以本表条目落地，不另加开关
PLANNED: dict[str, str] = {
    "ai_pin_pair_check": "AI 钉入口检查 C4：glyph_match.near_shape.pair 非空且钉不在 pair 内→待审",
    "ai_pin_second_evidence": "AI 钉无第二证据→待审（指标 AI_PIN_NO_SECOND_EVIDENCE_CELLS）",
    "variant_direction": "登记异体对「书×字对×方向」没有证据记录→待审（证据表 config/variant_dir_evidence.tsv）",
    "merged_cell": "真并格仍放行的格→待审（定义待形近字组线程给）",
    "ref_pair_not_alone": "U1：已并进 RISKS['ref_only_form']（二期第一条）",
    "thin_side_hold": "U2：设计在形近字组线程方法文",
}


def rules_for(overrides: dict[str, str] | None = None) -> dict:
    """`admit_score.final_gate` 用的规则：RISKS 加覆盖，LOCKED 强制 hold。"""
    risks = {**RISKS, **(overrides or {})}
    for k in LOCKED:
        risks[k] = HOLD
    return {"risks": risks}
