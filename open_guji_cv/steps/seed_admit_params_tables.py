"""`SeedAdmitParams` 的参数表（退役键、书级迁出键、恒开护栏、收成常量、参数指纹去键规则）。

2026-12-15 CV4 整理第一步：从 `seed_admit_params.py` 原样搬出（纯搬家，表内容一字未改；`seed_admit_params`
照旧 re-export 这里的名字，`tests` 里 `monkeypatch.setitem(_CONSTANTS, …)` 换的是同一个 dict）。
本模块与 `seed_admit_params` 同属 `code_equiv.SPLITS` 的一组，都在 `code_deps` 里。
"""

from __future__ import annotations

from ..hanzi.slices import BASELINE_SIMP



_RARE_REF_COORD_MIN_COV = 0.90
"""坐标对位那支的库首位覆盖度下限：殿本 vol04–10 回放里库首位 cov < 0.90 的格多落在页末（9:21）、版心外（-1），
库判 diff、字块本身可疑，坐标对位在这些位置也最容易错位，一律留人审。"""




#: `group_flow_same_writing_keep` 缺省名单（A24 Z03 深挖 2026-11-07：三书 Z03 里实有同写法格的组；旨㫖 等按刻形复核的组不在内）
_SAME_WRITING_KEEP = ("xu", "feng", "yi_560", "guan", "guang", "jiao", "jue")


#: 已退役的参数（CV4 2026-11-23 整理，方案见 ai-team `domain/CV/A24/seed_admit整理/`）：没有任何书开过、缺省关／空＝整条分支不走，
#: 代码已删。值是退役前的缺省值。书配置里还写着、且值＝这里的值 → 照旧忽略；写了别的值 → 报错（说明那本书真在用，不能悄悄失效）。
_RETIRED: dict = {
    "context_verdicts": "", "context_single_stroke_review": False,
    "group_flow_llm_need_l2_agree": False, "group_flow_llm_half_groups": [],
    "group_flow_lift_shape_ratio": {}, "group_flow_lift_shape_ratio_jiazhu": None,
    "witness3_no_diff": False,
    "textlayer_ref_gap": "", "textlayer_ref_area_min": 0.8, "textlayer_ref_page_min": 0.8, "textlayer_ref_min_pairs": 20,
    "textlayer_ref_near_guard": True, "textlayer_ref_allow_pua": False, "textlayer_ref_gap_fingerprint": "",
    "p_ref_coord": False, "p_ref_coord_max_cov": None, "p_ref_coord_adjacent": False,
    "fold_aspect_pairs": None, "fold_jiazhu": False, "fold_aspect_jiazhu": None, "fold_aspect_ink": False,
    "pua_code_keep_channels": "", "off_channels": "",
    "match_tie_guard": False, "match_tie_gap": 0.003,
    "solo_5b_borrow_db": None, "solo_5b_char_ok": None, "solo_5b_human_min": 1,
    "occluded_rescue_ink": 0.0, "approx_gate": False, "context_garble_run": 0,
    "lane_coord_codepoint_skip": "", "seal_lib_agree": False, "seal_lib_cov": 0.9, "lane_witnesses": "",
    "reference_trust_skip": [], "lane_coord_few_stroke": [],
    "follow_ref_variants_gap": None, "follow_ref_variants_cov": 0.93,
    # 2026-12-26 CV4 W3-CV-S2A (Batch B1, in_dump=never)
    "ref_error_table_autofix": False,
    # 2026-12-26 CV4 Batch B1-2 (in_dump=never, pure retired)
    "group_flow_vis3_agree": False,
    "stale_follow_rename": False,
    "wenyi_read": False,
}
#: 搬进书仓的通道参数（2026-11-24 CV4，Sheldon 定「搬进全唐文书仓」）：只有全唐文 001–003 用的四条无参照补放通道
#: solo_adapt／num_run／solo_cal／lead_5b 搬进全唐文书仓 `code/admit_lanes.py`（k13），取值改写进 `book_lanes`。
#: 值是搬家前的缺省值：书配置写的＝这里的值 → 忽略；写了别的值 → 报错，提示改写进 `book_lanes`。
_MOVED_TO_BOOK: dict = {
    "solo_adapt_pct": None, "solo_adapt_floor": 0.94, "solo_adapt_gap": 0.01, "solo_adapt_min_n": 5,
    "solo_adapt_window": 0.05, "solo_adapt_profile": "", "solo_adapt_fingerprint": "", "solo_adapt_risk_gap": None,
    "solo_adapt_abstain_ok": False, "solo_adapt_abstain_skip": "", "solo_adapt_near_slack": None,
    "solo_adapt_near_gap": 0.03, "solo_adapt_nf_ok": False,
    "num_run_cov": None, "num_run_gap": 0.01, "num_run_juan_cov": None, "num_run_cov_5b": None, "num_run_gap_5b": 0.02,
    "solo_cal": False, "solo_cal_tiers": "0.98:0.03,0.95:0.05", "solo_cal_skip": "己已巳于干曰日代伐遣遺真",
    "solo_cal_5b_cov": None, "solo_cal_allow": "", "solo_cal_5b_canon": False,
    "lead_5b": False, "lead_5b_gap_out": 0.023, "lead_5b_gap_in": 0.015, "lead_5b_lib_min": 0.935,
}
#: 退役参数里原先**缺省就进 dump** 的几个：dump 里照旧补上退役前的值，`params_hash` 与退役前逐位相同、各书产物不过期。
#: 补在 `_drop_off_rare` 最前面，后面按条件去掉的规则（group_flow 全关去 `group_flow_*`、三通道全关去 `lane_*`）照常生效。
_RETIRED_IN_DUMP: dict = {k: _RETIRED[k] for k in
                          ("context_verdicts", "group_flow_llm_need_l2_agree", "off_channels", "context_garble_run", "lane_witnesses",
                           "lane_coord_codepoint_skip")}
#: R5 印章格「异体形近规则先行」（`occluded_variant_first`）认库首位＝默认字的 cov 下限（原 `seal_lib_cov` 参数，无书改过）
_SEAL_LIB_COV = 0.9

#: 恒开的护栏／通道（2026-11-23 CV4 整理 PR2：缺省开、397 册没有一册关过）：不再是参数，代码里无条件执行。
#: 老配置写 `true` 照读（同 `_RETIRED`），写 `false` 报错。原先进参数指纹的照原值补回 dump（有的随别的开关条件
#: 再被 `_drop_off_rare` 去掉，口径与退役前一样），各册 params_hash 不变。
_ALWAYS_ON: tuple[str, ...] = (
    "use_exclusions", "use_note_lexicon", "human_unbound_review", "evict_review", "iron_ref_guard",
    "iron_confusable_guard", "iron_coord_guard", "iron_ex_missing_guard", "iron_ex_from_store", "context_blank_gate",
    "relax_split_ref", "group_flow_dissent_keep_form", "group_flow_joint", "group_flow_form_open",
    "group_flow_coord_outside_skip", "group_flow_lift_ref_guard", "vis_rulings", "pua_code_family_demote",
    "relax_ref_agree", "ref_lib_diff_guard", "ref_lib_variant_guard", "variant_indirect_guard",
    "context_variant_form_guard", "iron_ctx_guard", "rare_ref_coord", "rare_ref_nf",
    "rare_ref_sparse_variant", "occluded_past_leaf_blank", "lane_seal_lib_veto_second",
    "lane_seal_codepoint_variant", "lane_seal_shift_guard", "occluded_variant_first", "lane_variant_keep_rare",
    "lane_keep_ref_review", "edge_pair", "codepoint_semantic",
    "symbol_coord_dup",       # 2026-12-23 CV4：汉书「○」圈错配（B10）的坐标兜底，改成所有书固定行为（CV0 同意）
    # 2026-12-26 CV4 W3-CV-S2A (Batch B1, in_dump=never)
    "group_flow_pair_shape_veto", "ruling_release_gate", "witness3_knn_veto",
    "context_hint_dissent", "group_flow_hou_shape_late", "group_flow_pair_same_skip",
    "group_flow_ref_pair_coord", "group_flow_vis3_agree_support",
    "replace_form_edge_exclude", "solo_self_exemplar", "edge_pair_follow_ref",
    "ref_hint_dissent", "alt_slot_guard", "fold_ctx_strong",
    # 2026-12-26 CV4 Batch B1-2 (in_dump=never)
    "fold_lib_top_in_group", "handling_read", "lane_coord_blind_guard",
    "alt_select_skip_held", "iron_cp_tie", "cut_quality_detail",
    "ctx_release_gate", "fold_ruling_first", "agree_as_unsure",
    # 2026-12-26 CV4 Batch B1-2 (in_dump=always)
    "human_lib_cell_check", "lane_variant_guard", "note_lexicon_lib_form",
    "symbol_shape_broken", "gd_alt_ids_guard", "match_ref_diff_guard",
    "solo_coord_dissent", "context_garble_guard", "context_page_end_review",
    "human_by_u", "human_u_prefer",
)
_ALWAYS_ON_IN_DUMP: dict = {k: True for k in _ALWAYS_ON if k not in (
    "vis_rulings", "pua_code_family_demote", "group_flow_form_open", "codepoint_semantic",
    "group_flow_dissent_keep_form", "edge_pair", "occluded_variant_first", "symbol_coord_dup",
    "group_flow_pair_shape_veto", "ruling_release_gate", "witness3_knn_veto",
    "context_hint_dissent", "group_flow_hou_shape_late", "group_flow_pair_same_skip",
    "group_flow_ref_pair_coord", "group_flow_vis3_agree_support",
    "replace_form_edge_exclude", "solo_self_exemplar", "edge_pair_follow_ref",
    "ref_hint_dissent", "alt_slot_guard", "fold_ctx_strong",
    # Batch B1-2 (in_dump=never)
    "fold_lib_top_in_group", "handling_read", "lane_coord_blind_guard",
    "alt_select_skip_held", "iron_cp_tie", "cut_quality_detail",
    "ctx_release_gate", "fold_ruling_first", "agree_as_unsure",
)}
_RETIRED.update({k: True for k in _ALWAYS_ON})

#: 收成常量的门槛（2026-11-24 CV4 整理 PR4，Sheldon 11-24 定）：397 册没有一册改过，不再是参数，代码照旧读 `p.<名>`
#: （`SeedAdmitParams` 上的只读属性）。老配置写这个值照读（同 `_RETIRED`），写别的值报错。原先进参数指纹的照原值补回 dump
#: （再按 `_DUMP_DROP` 去键，口径不变），各册 params_hash 不变。各项含义见类里同名注释。测试要换值用 `monkeypatch.setitem(_CONSTANTS, …)`。
_CONSTANTS: dict = {
    'solo_cov': 0.99,
    'context_margin': 0.7,
    'always_review': '己已巳',
    'exclusion_origins': 'human,gate,pipeline',
    'note_min_sim': 0.7,
    'context_min_ink': 0.05,
    'context_max_aspect': 2.5,
    'group_flow_freq_major': 10,
    'group_flow_freq_min_vols': 2,
    'group_flow_llm_effort': 'low',
    'group_flow_llm_panel': ('claude-opus-5-5:high', 'claude-fable-5-1:high'),
    'group_flow_delta': 0.03,
    'group_flow_min_cov': 0.85,
    'group_flow_top1_cov': 0.97,
    'group_flow_same_writing_keep': ['xu', 'feng', 'yi_560', 'guan', 'guang', 'jiao', 'jue'],
    'group_flow_review_fix_agree': ['yr'],
    'group_flow_dissent_margin': 1.0,
    'group_flow_ref_pair_margin': 1.5,
    'group_flow_pv_ref_gap': 0.01,
    'group_flow_pv_ref_cov': 0.95,
    'group_flow_l2_drift': 2,
    'symbol_ref_gap_cov': 0.97,
    'symbol_ref_gap_min_col': 3,
    'p_ref_min_cov': 0.8,
    'blank_ink_max_cov': 0.9,
    'blank_ink_col_min_agree': 3,
    'blank_ink_col_min_frac': 0.5,
    'pua_code_admit_cov': 0.85,
    'context_variant_ratio': 0.25,
    'context_variant_lib_gap': 0.02,
    'context_lib_dissent_gap': 0.03,
    'context_lib_dissent_cov': 0.93,
    'iron_ctx_prob': 0.5,
    'iron_ctx_gap': 0.005,
    'rare_ref_nf_max_n': 2,
    'rare_ref_nf_cov': 0.96,
    'rare_ref_sparse_max_n': 2,
    'rare_ref_sparse_lead': 0.02,
    'solo_5b_gap': 0.01,
    'occluded_min_density': 4.0,
    'occluded_min_cells': 12,
    'occluded_min_cols': 3,
    'occluded_min_peak': 8.0,
    'occluded_min_contrast': 2.5,
    'occluded_seal_min_noise': 4.0,
    'occluded_seal_keep_cov': 0.93,
    'seal_blank_thr': 0.35,
    'seal_blank_overlap': 0.5,
    'seal_blank_ink_out': 0.005,
    'context_guard_cov': 0.8,
    'context_garble_cov': 0.9,
    'context_garble_rare_cov': 0.95,
    'lane_coord_codepoint_gap': 0.005,
    'lane_seal_via': 'coord,align',
    'lane_seal_title_norm': '巻卷',
    'lane_seal_lib_veto': 0.95,
    'lane_seal_lib_veto_min_n': 2,
    'pua_rule_cov': 0.85,
    'lane_coord_blind_min_n': 3,
    'lane_coord_blind_lib_cov': 0.98,
    'lane_coord_blind_gap': 0.05,
    'ref_lib_coord_cov': 0.96,
    'ref_lib_coord_gap': 0.01,
    'follow_ref_cov': 0.92,
    'follow_ref_gap': 0.005,
    'edge_pair_cov': 0.92,
    'edge_pair_gap': 0.005,
    'edge_pair_group_seam_nf_gap': 0.03,
    # 2026-12-26 CV4 W7-ENV-AND-B2 (Batch B2, 28/29 char_decide; solo_5b_min_n kept for no_ref_params)
    'alt_inherit_iou': 0.85,
    'alt_pick_k': 0,
    'char_track_cov': 0.95,
    'char_track_min': 5,
    'evict_keep_ref_agree': 0.0,
    'group_flow_variant_weak_margin': 0.10,
    'human_lib_cell_sim': 0.9,
    'iron_near_pair_ctx_margin': 0.10,
    'iron_near_pair_gap': 0.005,
    'iron_pair_gap': 0.0,
    'lane_variant_topk': 3,
    'lane_witness3_carved_gap': 0.0,
    'match_ref_nm_gap': 0.0,
    'rare_ref_variant_margin': 0.003,
    'ref_ctx_carved_cov': 0.97,
    'ref_ctx_carved_gap': 0.0,
    'ref_ctx_carved_review_gap': 0.02,
    'ref_lib_5b_veto_lead': 0.02,
    'ref_unsure_min_cov': 0.0,
    'solo_ctx_veto': 0.5,
    'symbol_min_human': 3,
    'symbol_shape_broken_cov': 0.72,
    'symbol_shape_center_max': 0.05,
    'symbol_shape_in_band': 0.85,
    'symbol_shape_ring_cov': 0.97,
    'symbol_shape_round_max': 1.26,
    'variant_tie_gap_witness3': 1.0,
    'witness3_near_pair_cov': 0.97,
}
_RETIRED.update(_CONSTANTS)


#: 参数指纹的去键规则（`SeedAdmitParams._drop_off_rare`，2026-11-23 CV4 整理 PR3 由一百多段 if 改成表，规则逐条不变）：
#: 每行（条件, 键）：条件为真就把这些键从 dump 里去掉。通用口径是「书级开关关着时、或参数取缺省值时不进 dump」，
#: 这样没开某开关的书 `params_hash` 与加字段前逐位相同、产物不过期。新加书级参数照这个口径加一行。
#: 缺省开的开关（symbol_review、rare_ref、shadow_veto、context_guard_*）关着时开关本身留在 dump 里（显式 False），
#: 只去附属字段——否则 dump 再读回来会变回缺省的开。条件只看参数本身，行与行之间没有先后依赖。
#: 2026-11-30 起再加 `solo_ctx_veto`（0.0→0.5）、`match_ref_diff_guard`（False→True）同口径；
#: 2026-11-25 CV4 改了缺省的 5 个参数（Sheldon 11-24 定：缺省改成三本主力书都设的值）：参数指纹仍按**旧缺省**去键，
#: 写了旧缺省值的册（殿本、全唐文写死照旧）与没改缺省前逐位相同。只在算指纹时去（`params_hash`／`param_parts` 传
#: `context={"hash": True}`）；普通 dump 保留这几个键——`step.py` 等处用 `type(p)(**p.model_dump(), …)` 重建参数，
#: 去了键会落回新缺省，写死的旧值就丢了。
_DUMP_DROP_HASH: tuple = (
    (lambda p: True, ("revgate_strict",)),                 # 只拦不改产物，开关都不进指纹
    (lambda p: not p.consensus_fallback, ("consensus_fallback",)),
    (lambda p: not p.ref_lib_coord_dissent, ("ref_lib_coord_dissent",)),
    (lambda p: p.near_agree_veto, ("near_agree_veto",)),
    (lambda p: p.near_agree_groups == ("ts",), ("near_agree_groups",)),
    (lambda p: p.near_agree_solvers == ("bars",), ("near_agree_solvers",)),   # 缺省开（2026-12-22 CV4）：没写或写 true 的册指纹不变
    (lambda p: not p.human_unbound_shift_ok, ("human_unbound_shift_ok",)),
    (lambda p: not p.group_flow_ctx_agree, ("group_flow_ctx_agree",)),
    (lambda p: p.edge_pair_group_seam, ("edge_pair_group_seam",)),
    (lambda p: not p.solo_ctx_veto, ("solo_ctx_veto",)),
)

_DUMP_DROP: tuple = (
    (lambda p: not p.revgate_strict, ("revgate_strict",)),
    (lambda p: not p.read_3c, ("read_3c",)),
    (lambda p: not p.seg_box_check, ("seg_box_check",)),
    (lambda p: not p.ink_marks, ("ink_marks",)),
    (lambda p: not p.book_lanes, ("book_lanes", "book_lanes_fingerprint")),
    (lambda p: not p.symbol_review, ("symbol_min_human",)),
    (lambda p: p.rare_ref_coord_min_cov == _RARE_REF_COORD_MIN_COV, ("rare_ref_coord_min_cov",)),
    (lambda p: not p.occluded_ref_empty_blank, ("occluded_ref_empty_blank",)),
    (lambda p: not p.occluded_manual_seal_blank, ("occluded_manual_seal_blank",)),
    (lambda p: not p.occluded_seal_align_yield, ("occluded_seal_align_yield",)),
    (lambda p: not p.occluded_seal_noise_off, ("occluded_seal_noise_off",)),
    (lambda p: not (p.occluded_manual_seal_blank or p.occluded_seal_align_yield), ("occluded_seal_keep_cov",)),
    (lambda p: not p.pua_code_table, ("pua_code_table",)),
    (lambda p: not p.pua_table_digest, ("pua_table_digest",)),
    (lambda p: not p.pua_code_admit, ("pua_code_admit", "pua_code_admit_cov")),
    (lambda p: p.group_flow_llm_skip_half, ("group_flow_llm_skip_half",)),    # 缺省开（12-21）：缺省不进 dump／指纹，写 false 才进
    (lambda p: not p.vis_ruling_half, ("vis_ruling_half",)),
    (lambda p: not p.vis_ruling_ctx_subclasses, ("vis_ruling_ctx_subclasses",)),
    (lambda p: not p.vis_o1_release_batches, ("vis_o1_release_batches",)),
    (lambda p: not p.ruling_anchor_loose, ("ruling_anchor_loose",)),
    (lambda p: not p.ruling_by_u, ("ruling_by_u",)),
    (lambda p: not p.vis_ruling_stable_ctx, ("vis_ruling_stable_ctx",)),
    (lambda p: not p.vis_ruling_skip_human, ("vis_ruling_skip_human",)),
    (lambda p: not p.vis_ruling_mark_human, ("vis_ruling_mark_human",)),
    (lambda p: p.ref_diff_blind_hold, ("ref_diff_blind_hold",)),
    (lambda p: p.ref_quality_tier == "very_high", ("ref_quality_tier",)),
    (lambda p: not p.ref_diff_hold_channels, ("ref_diff_hold_channels",)),
    (lambda p: not p.ruling_carve_pairs, ("ruling_carve_pairs",)),
    (lambda p: not p.codepoint_no_exempt, ("codepoint_no_exempt",)),
    (lambda p: not p.group_flow_ruling_first, ("group_flow_ruling_first",)),
    (lambda p: not p.p_ref_admit, ("p_ref_admit",)),
    (lambda p: (not p.p_ref_admit or p.p_ref_max_cov is None), ("p_ref_max_cov",)),
    (lambda p: (not p.p_ref_admit or not p.p_ref_adjacent), ("p_ref_adjacent",)),
    (lambda p: (not p.p_ref_admit or not p.p_ref_jiazhu), ("p_ref_jiazhu",)),
    (lambda p: (not p.p_ref_admit or not p.p_ref_skip_variant), ("p_ref_skip_variant",)),
    (lambda p: (not p.p_ref_admit or p.p_ref_min_cov == 0.8), ("p_ref_min_cov",)),
    (lambda p: (not p.p_ref_admit or p.p_ref_irregular_gap is None), ("p_ref_irregular_gap",)),
    (lambda p: not p.alt_require_matched, ("alt_require_matched",)),
    (lambda p: not p.alt_note_region, ("alt_note_region",)),
    (lambda p: not p.alt_backed_gain, ("alt_backed_gain",)),
    (lambda p: not p.hold_keep_ref_agree, ("hold_keep_ref_agree",)),
    (lambda p: not p.evict_keep_ref_agree, ("evict_keep_ref_agree",)),
    (lambda p: not p.alt_inherit_rare, ("alt_inherit_rare", "alt_inherit_iou")),
    (lambda p: not p.alt_pick_k, ("alt_pick_k", "alt_pick_swap")),
    (lambda p: not p.blank_ink_nonchar,
     ("blank_ink_nonchar", "blank_ink_max_cov", "blank_ink_col_min_agree", "blank_ink_col_min_frac")),
    (lambda p: not p.fold_groups,
     ("fold_groups", "fold_coord_ref", "fold_ref_char", "fold_aspect", "fold_occluded", "fold_occluded_lib_max_cov", "fold_aspect_ctx_veto", "fold_ctx_vias")),
    (lambda p: not p.fold_coord_ref, ("fold_coord_ref",)),
    (lambda p: not p.fold_occluded, ("fold_occluded",)),
    (lambda p: p.fold_occluded_lib_max_cov is None or not p.fold_occluded, ("fold_occluded_lib_max_cov",)),
    (lambda p: p.fold_ref_char, ("fold_ref_char",)),
    (lambda p: p.fold_aspect is None, ("fold_aspect",)),
    (lambda p: p.fold_aspect_ctx_veto is None, ("fold_aspect_ctx_veto",)),
    (lambda p: not p.fold_ctx_vias, ("fold_ctx_vias",)),
    (lambda p: p.ruling_override_groups is None, ("ruling_override_groups",)),
    (lambda p: p.ruling_ref_lead_min_unseen is None, ("ruling_ref_lead_min_unseen",)),
    (lambda p: p.ruling_ref_lead_min_oov is None, ("ruling_ref_lead_min_oov",)),
    (lambda p: p.ruling_glyph_min_score is None and p.ruling_glyph_min_margin is None,
     ("ruling_glyph_min_score", "ruling_glyph_min_margin")),
    (lambda p: not p.symbol_ref_blank, ("symbol_ref_blank", "symbol_ref_blank_cov")),
    (lambda p: not (p.symbol_ref_blank and p.symbol_ref_blank_from), ("symbol_ref_blank_from",)),
    (lambda p: not (p.symbol_ref_blank and p.symbol_ref_gap),
     ("symbol_ref_gap", "symbol_ref_gap_cov", "symbol_ref_gap_min_col")),
    (lambda p: not p.symbol_shape,
     ("symbol_shape", "symbol_shape_broken", "symbol_shape_from", "symbol_shape_in_band", "symbol_shape_center_max",
      "symbol_shape_ring_cov", "symbol_shape_broken_cov")),
    (lambda p: not (p.symbol_shape and p.symbol_shape_round_max > 0), ("symbol_shape_round_max",)),
    (lambda p: not (p.symbol_shape and p.symbol_shape_gap), ("symbol_shape_gap",)),
    (lambda p: not p.shadow_veto, ("shadow_conf", "shadow_veto_variant_abstain")),
    (lambda p: p.lane_group_img_veto is None, ("lane_group_img_veto",)),
    (lambda p: p.witness3_near_pair_hold, ("witness3_near_pair_hold",)),    # 缺省开（12-22）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.witness3_near_pair_cov == 0.97, ("witness3_near_pair_cov",)),    # 缺省开（12-21）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.witness3_top_oppose_hold, ("witness3_top_oppose_hold",)),    # 缺省开（12-25）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.witness3_top_oppose_cov == 0.97, ("witness3_top_oppose_cov",)),
    (lambda p: p.witness3_top_oppose_gap == 0.02, ("witness3_top_oppose_gap",)),
    (lambda p: p.coord_fallback_top_oppose_hold, ("coord_fallback_top_oppose_hold",)),   # 缺省开（12-25）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.rare_ref_wenyi_hold, ("rare_ref_wenyi_hold",)),    # 缺省开（12-22）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.rare_ref_variant_hold, ("rare_ref_variant_hold",)),    # 缺省开（12-22）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.rare_ref_top_oppose_hold, ("rare_ref_top_oppose_hold",)),    # 缺省开（12-28）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.rare_ref_variant_margin == 0.003, ("rare_ref_variant_margin",)),
    (lambda p: not p.near_knn_gap, ("near_knn_gap",)),
    (lambda p: not p.rare_ref_sparse,
     ("rare_ref_sparse", "rare_ref_sparse_max_n", "rare_ref_sparse_lead", "rare_ref_sparse_variant")),
    (lambda p: p.solo_5b_cov is None, ("solo_5b_cov", "solo_5b_gap", "solo_5b_min_n")),
    (lambda p: p.char_track_min == 5, ("char_track_min",)),
    (lambda p: p.char_track_cov == 0.95, ("char_track_cov",)),
    (lambda p: not p.no_ref_pages, ("no_ref_pages",)),
    (lambda p: not p.no_ref_params, ("no_ref_params",)),
    (lambda p: not p.ref_accuracy, ("ref_accuracy",)),
    (lambda p: p.consensus_lib_cov is None, ("consensus_lib_cov",)),
    (lambda p: not p.agree_admit, ("agree_admit",)),
    (lambda p: p.ref_lib_5b_veto is None, ("ref_lib_5b_veto", "ref_lib_5b_veto_lead")),
    (lambda p: p.solo_5b_same_cov is None, ("solo_5b_same_cov",)),
    (lambda p: p.solo_5b_scope == "any", ("solo_5b_scope",)),
    (lambda p: not p.ref_simplified_lib, ("ref_simplified_lib",)),
    (lambda p: not p.ref_simplified_veto_chars, ("ref_simplified_veto_chars",)),    # 缺省空：不进 dump／指纹
    (lambda p: p.ref_simplified_veto, ("ref_simplified_veto",)),
    (lambda p: p.ref_conv_hold, ("ref_conv_hold",)),    # 缺省 true（2026-12-23 起）：写 false 才进 dump／指纹
    (lambda p: p.lone_yi_juan, ("lone_yi_juan",)),      # 缺省 true（2026-12-25 起）：写 false 才进 dump／指纹
    (lambda p: p.flat_bar_veto, ("flat_bar_veto",)),    # 缺省 true（2026-12-21 起）：写 false 才进 dump／指纹    # 缺省 true（2026-12-17 起）：写 false 才进 dump／指纹
    (lambda p: not p.admit_rules, ("admit_rules",)),    # 缺省空：不进 dump／指纹
    (lambda p: not p.tie_pairs, ("tie_pairs",)),    # 缺省空：不进 dump／指纹
    (lambda p: p.alt_noref_hold, ("alt_noref_hold",)),    # 缺省 true（2026-12-22 起）：写 false 才进 dump／指纹
    (lambda p: p.iron_near_pair_gate, ("iron_near_pair_gate",)),    # 缺省 true（2026-12-22 起）：写 false 才进 dump／指纹
    (lambda p: p.iron_noref_hold, ("iron_noref_hold",)),    # 缺省 true（12-29 起）：写 false 才进 dump／指纹
    (lambda p: p.near_pair_noref_hold, ("near_pair_noref_hold",)),    # 缺省 true（2026-12-22 起）：写 false 才进 dump／指纹
    (lambda p: p.iron_near_pair_gap == 0.005, ("iron_near_pair_gap",)),
    (lambda p: p.iron_near_pair_pairs == ("氏氐", "木本", "正止", "末未"), ("iron_near_pair_pairs",)),
    (lambda p: p.iron_near_pair_ctx_margin == 0.10, ("iron_near_pair_ctx_margin",)),
    (lambda p: p.iron_pair_gap == 0.0, ("iron_pair_gap",)),                   # 缺省 0（关）
    (lambda p: p.iron_ordinal_hold, ("iron_ordinal_hold",)),                  # 缺省 true（开）
    (lambda p: p.group_flow_variant_weak_margin == 0.10, ("group_flow_variant_weak_margin",)),   # 缺省 0.10（开）
    (lambda p: not p.ref_error_table, ("ref_error_table",)),
    (lambda p: True,
     ("lane_coord_blind_min_n", "lane_coord_blind_lib_cov", "lane_coord_blind_gap")),
    (lambda p: not p.rare_ref, ("rare_ref_coord", "rare_ref_coord_min_cov")),
    (lambda p: not (p.rare_ref and p.rare_ref_coord_group_top), ("rare_ref_coord_group_top",)),
    (lambda p: not p.rare_ref, ("rare_ref_nf", "rare_ref_nf_max_n", "rare_ref_nf_cov")),
    (lambda p: not p.shadow_veto, ("shadow_model", "shadow_model_fingerprint")),
    (lambda p: not p.approx_fingerprint, ("approx_fingerprint",)),
    (lambda p: not p.seal_blank_page, ("seal_blank_page", "seal_blank_thr", "seal_blank_overlap", "seal_blank_ink_out")),
    (lambda p: not p.lane_coord_codepoint_variant,
     ("lane_coord_codepoint_variant", "lane_coord_codepoint_gap", "lane_coord_codepoint_skip")),
    (lambda p: not p.group_flow_lift_ref_veto, ("group_flow_lift_ref_veto",)),
    (lambda p: not p.group_flow_lift_shape_ref, ("group_flow_lift_shape_ref",)),
    (lambda p: not p.group_flow_near_p, ("group_flow_near_p",)),
    (lambda p: list(p.group_flow_near_from_3b) == list(NEAR_FROM_3B_DEFAULT), ("group_flow_near_from_3b",)),
    (lambda p: list(p.group_flow_solver_from_3b) == list(SOLVER_FROM_3B_DEFAULT), ("group_flow_solver_from_3b",)),
    (lambda p: not p.vis3_shadow, ("vis3_shadow",)),
    (lambda p: True, ("group_flow_vis3_agree_conf",)),
    (lambda p: True, ("wenyi_groups", "wenyi_models", "wenyi_prompt_shas", "wenyi_cache_pin")),
    (lambda p: p.reference_trust == 'none', ("reference_trust",)),
    (lambda p: not p.ref_topk_follow, ("ref_topk_follow",)),
    (lambda p: not p.ref_lib_coord, ("ref_lib_coord", "ref_lib_coord_cov", "ref_lib_coord_gap")),
    (lambda p: not p.group_flow_abstain_ref_ok, ("group_flow_abstain_ref_ok",)),
    (lambda p: not p.group_flow_ref_free, ("group_flow_ref_free",)),
    (lambda p: not p.group_flow_exclude, ("group_flow_exclude",)),
    (lambda p: p.group_flow_same_writing_keep == list(_SAME_WRITING_KEEP), ("group_flow_same_writing_keep",)),
    (lambda p: p.group_flow_review_fix_agree == ['yr'], ("group_flow_review_fix_agree",)),
    (lambda p: not p.group_flow_dissent_keep, ("group_flow_dissent_keep", "group_flow_dissent_margin")),
    (lambda p: not (p.group_flow_dissent_keep and p.group_flow_dissent_l1), ("group_flow_dissent_l1",)),
    (lambda p: not p.group_flow_ref_pair, ("group_flow_ref_pair", "group_flow_ref_pair_margin")),
    (lambda p: not p.group_flow_review_img_need, ("group_flow_review_img_need", "group_flow_review_img_channels", "group_flow_review_img_abstain")),
    (lambda p: not p.group_flow_tolerate_extra, ("group_flow_tolerate_extra",)),
    (lambda p: not p.group_flow_provisional_skip, ("group_flow_provisional_skip",)),
    (lambda p: not p.group_flow_provisional_to, ("group_flow_provisional_to",)),
    (lambda p: p.group_flow_pv_ref_gap == 0.01 and p.group_flow_pv_ref_cov == 0.95,
     ("group_flow_pv_ref_gap", "group_flow_pv_ref_cov")),
    (lambda p: not p.group_flow_pair_shape, ("group_flow_pair_shape",)),
    (lambda p: not p.group_flow_pair_shapes, ("group_flow_pair_shapes",)),
    (lambda p: not p.group_flow_pair_shape_nm_5b, ("group_flow_pair_shape_nm_5b",)),
    (lambda p: not p.group_flow_near_knn, ("group_flow_near_knn",)),
    (lambda p: not p.pair_form, ("pair_form", "pair_form_fingerprint")),
    (lambda p: not p.pair_clf_admit, ("pair_clf_admit", "pair_clf_admit_fingerprint")),
    (lambda p: not p.prior_admit, ("prior_admit", "prior_admit_tag")),
    (lambda p: not p.pair_clf_contract, ("pair_clf_contract", "pair_clf_contract_fingerprint")),
    (lambda p: not p.lane_shape_first, ("lane_shape_first", "lane_shape_first_fingerprint")),
    (lambda p: not p.stroke_veto, ("stroke_veto", "stroke_veto_fingerprint")),
    (lambda p: not p.lane_seal_title_tolerance, ("lane_seal_title_tolerance", "lane_seal_title_prefix")),
    (lambda p: not p.juan_rule, ("juan_rule", "juan_cov")),
    (lambda p: p.patch_missing == 'error', ("patch_missing",)),
    (lambda p: not (p.lane_witness3 or p.lane_coord or p.lane_seal),
     ("lane_witness3", "lane_coord", "lane_seal", "lane_witnesses", "lane_seal_via", "lane_seal_title_marks", "lane_seal_title_formula", "lane_seal_title_norm", "lane_seal_lib_veto", "lane_seal_shift_guard", "lane_seal_lib_veto_second", "lane_seal_lib_veto_min_n", "lane_seal_codepoint_variant", "lane_witness_fingerprint", "lane_variant_guard", "lane_variant_topk", "lane_variant_keep_rare")),
    (lambda p: not p.lane_lib_veto, ("lane_lib_veto",)),
    (lambda p: not (p.lane_lib_veto and p.lane_lib_veto_pairs), ("lane_lib_veto_pairs",)),
    (lambda p: not (p.lane_witness3 or p.lane_coord or p.lane_seal or p.rare_ref), ("lane_keep_ref_review",)),
    (lambda p: not p.lane_header_formula, ("lane_header_formula", "lane_header_formula_re")),
    (lambda p: not p.pua_rules, ("pua_rules", "pua_rule_cov")),
    (lambda p: not p.semantic_extra, ("semantic_extra",)),
    (lambda p: not p.follow_ref_variants, ("follow_ref_variants",)),
    (lambda p: p.follow_ref_skip_simplified, ("follow_ref_skip_simplified",)),
    (lambda p: not p.follow_ref_skip_simplified or p.simp_hanzi in ("", BASELINE_SIMP), ("simp_hanzi",)),
    (lambda p: not p.follow_ref_seen, ("follow_ref_seen",)),
    (lambda p: not (p.follow_ref_seen and p.follow_ref_seen_conflict), ("follow_ref_seen_conflict",)),
    (lambda p: not p.follow_ref and not p.follow_ref_variants and not p.follow_ref_seen,
     ("follow_ref", "follow_ref_cov", "follow_ref_gap")),
    (lambda p: not p.context_lib_dissent_gap, ("context_lib_dissent_gap", "context_lib_dissent_cov")),
    (lambda p: not p.match_ref_nm_gap, ("match_ref_nm_gap",)),
    (lambda p: not p.ref_unsure_min_cov, ("ref_unsure_min_cov",)),
    (lambda p: not p.match_ref_tie_gap, ("match_ref_tie_gap",)),
    (lambda p: p.variant_tie_gap == 1.0, ("variant_tie_gap",)),
    (lambda p: p.variant_tie_gap_witness3 == 1.0, ("variant_tie_gap_witness3",)),
    (lambda p: p.variant_lane_weak_hold, ("variant_lane_weak_hold",)),    # 缺省开（12-22）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.ref_simp_tie_hold, ("ref_simp_tie_hold",)),    # 缺省开（12-22）：缺省不进 dump／指纹，写 false 才进
    (lambda p: p.variant_tie_top_gap == 0.0, ("variant_tie_top_gap",)),    # 缺省开（12-22）：缺省值不进 dump／指纹，改值才进
    (lambda p: not p.hold_cols, ("hold_cols",)),
    (lambda p: not p.context_lib_dissent_gap_book, ("context_lib_dissent_gap_book",)),
    (lambda p: p.ref_ctx_lib_dissent, ("ref_ctx_lib_dissent",)),    # 缺省开（12-21）：缺省不进 dump／指纹，写 false 才进
    (lambda p: not p.lane_witness3_carved_gap, ("lane_witness3_carved_gap",)),
    (lambda p: not p.ref_carved_pairs, ("ref_carved_pairs",)),
    (lambda p: not p.ref_ctx_carved_gap and not p.lane_witness3_carved_gap, ("ref_ctx_carved_gap", "ref_ctx_carved_review_gap", "ref_ctx_carved_cov")),
    (lambda p: not p.pure_meaning_pairs, ("pure_meaning_pairs",)),
    (lambda p: not p._context_guard_on(), ("context_guard_cov",)),
    (lambda p: p.edge_pair_to == "freq", ("edge_pair_to",)),
    (lambda p: p.edge_pair_cov == 0.92, ("edge_pair_cov",)),
    (lambda p: p.edge_pair_gap == 0.005, ("edge_pair_gap",)),
    (lambda p: p.edge_pair_group_seam_nf_gap == 0.03 or not p.edge_pair_group_seam, ("edge_pair_group_seam_nf_gap",)),
)

#: `group_flow_near_from_3b` 缺省值：8 个看图方法全读 3b（等于它时不进参数 dump）。
NEAR_FROM_3B_DEFAULT: tuple[str, ...] = ("rr_shape", "wu_shape", "hou_shape", "part_shape", "pair_shape",
                                         "book_knn", "near_knn", "stroke_veto")

#: `group_flow_solver_from_3b` 缺省值：flow 里 7 个只看图的解法（`flow.IMG_SOLVERS`，含 hog／Crop／Composite 在 trail 里的名字）全读 3b `flow_solver`（等于它时不进参数 dump）。
SOLVER_FROM_3B_DEFAULT: tuple[str, ...] = ("bars", "ids", "rr_img", "ry_shape", "ss_bars", "yr_bars", "zy_strokes")
