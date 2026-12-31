"""C1 进库准入：库判决 + OCR + 上下文定字 → 自动进库 / 落回人审。

包的是 `clustering/seeding.admission_decision`（十条通道，2600+ 条真实裁决
逐轮定型），**算法一行没改**。这一步只负责：把 v2 三步的产物摊成它要的入参、
把裁决落成 numeric 产物，供审查页与 `glyphdb_admit` 消费。

## 通道与证据强度（抄自 glyph_db_first_design §7.2/§7.3）

| 信号 | 难例准确率 | 说明 |
|---|---|---|
| 库 verify same | **100%**（27/27） | 形状证据，cov 0.99 是实测拐点 |
| 整理本·过闸对齐 | 95.8% | 文本证据 |
| OCR | **45.0%** | **置信度也不可信**（「人/入」给了 0.95 仍错） |

**四条原则**（背下来）：整理本在场时它有一票否决权；OCR 只供候选、置信度
不参与任何自动判断；库匹配按 cov 分档采信，0.99 是拐点；凑双信号要挑**误差
独立**的两路——文本 × 形状可以，OCR × 形状不行（那 4 条错例正是两者同错）。

## 通道一览（2026-11-06 重写；旧版只写了 match_solo 两条，早已过时）

主循环里有 match_ref／match_replace／context／iron 等；主循环之后是后处理各遍（升＝补放，降＝挪回待审），
次序写在 `_run_page` 的「后处理遍的次序」注释里，**改次序＝改产物**。一格放不放，看三件事：
①库匹配（`glyph_match`）给的 verdict／候选／guard；②整理本对位（`align_ref`，现役 chars 与坐标 coord 两路）；
③疑问码 `doubts`（`near_form`、`护栏:*`、`iron_*`、`ctx_guard_*` 等，会拦一批通道，见 `_hard_blocked`）。

各通道的条件、缺省参数、哪本书开了哪个，对形近格（待审原因 N01）已整理成表：
guji-manager `doc/01-粗校/待审原因/near_form_guard/流程.md` 第二节；逐书生效值用 `guji book show --effective`。
常规与 match_ref／match_replace 的设计依据见 `clustering/seeding.admission_decision`（v1 十条通道的原始实现，v2 沿用其裁决）。

## 进库不在这一步做

这一步只产出**裁决**。真正写库要走 Event → 路由 → `glyphdb_admit` 消费者，
理由是设计 §3 纪律 1：逐实例证据、可重放。自动通道的裁决由
`review/batches` 转成 `confirm` 事件，人审的进审查页。
"""

from __future__ import annotations

import functools


from pydantic import BaseModel

from ..core.decide_names import ADMIT_STEP_ACTIVE
from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..products.kinds.recog import (AdmitRec, ColumnAdmit, PageAdmit,
                                    PageAlignRef, PageDecision, PageMatch,
                                    PageOcr)
from ..utils.image_io import imread as cv_imread  # noqa: F401  留着：manager test_code_deps_coverage 的 NOT_IN_FP 登记了这条依赖
from ..utils.gap import GAP_CHARS
from ..utils.ji_yi_si import FAMILY as _JYS
from .seed_admit_params import (  # noqa: F401  参数与参数表搬到 seed_admit_params（2026-11-23），这里 re-export
    REFERENCE_TRUST_SHAPE_GROUPS, REFERENCE_TRUST_ABSTAIN_GROUPS, REFERENCE_TRUST_LIFT_SHAPE_GROUPS,
    FOLLOW_REF_VARIANTS_REV, _RARE_REF_COORD_MIN_COV, _flow_groups, _default_flow_groups, _SAME_WRITING_KEEP,
    _RETIRED, _RETIRED_IN_DUMP, _SEAL_LIB_COV, _ALWAYS_ON, _ALWAYS_ON_IN_DUMP, _DUMP_DROP, SeedAdmitParams,
)


from .seed_admit_common import (  # noqa: F401  CV4 整理 PR3c（2026-11-26）搬出去的，这里 re-export
    PatchUnavailable,
    REFERENCE_TRUST_COV,
    REFERENCE_TRUST_GAP,
    REFERENCE_TRUST_TOPK_GAP,
    _ALT_SCOPE,
    _HOU,
    _IRREGULAR_SOURCES,
    _LANE_CLS_CODES,
    _LANE_GARBLE,
    _LANE_HARD,
    _LANE_R1_CLASSES,
    _LANE_REF_REVIEW,
    _NEAR_CODES,
    _PairFacts,
    _RARE_REF_HARD,
    _REF_LIB_COORD_DOUBTS,
    _REF_LIB_COORD_SKIP,
    _RR,
    _RR_SHAPE_HARD,
    _RivalFacts,
    _SEEN_HARD,
    _VIS_RULING_HARD,
    _WU,
    _blind_ref_behind,
    _coord_codepoint_norm,
    _demote,
    _direct_variant_edge,
    _fold_hold,
    _group_img_dissent,
    _hard_blocked,
    unknown_guard,
    _irregular_ref_gap,
    _is_consensus_same,
    _is_han,
    _is_hanzi,
    _lane_class,
    _lane_variant_rank,
    _log,
    _never_pairs,
    _pair_facts,
    _parse_carved_pairs,
    _parse_follow_ref,
    _parse_follow_ref_seen,
    _parse_pua_rules,
    _rare_ref_coord_ok,
    _rare_ref_nf_ok,
    _raw_same_char,
    _ref_regulars,
    _seal_lib_same,
    _seal_page_shifted,
    _seal_variant_norm,
    _shape_first_lib,
    _shape_first_ok,
    _shape_variant_pairs,
    _unbound_shifted,
)
from .seed_admit_lanes import (  # noqa: F401  CV4 整理 PR3c（2026-11-26）搬出去的，这里 re-export
    _agree_admit_pass,
    _consensus_lib_pass,
    _edge_pair_pass,
    _evict_review_pass,
    ref_agree_keep_ids,
    _ai_veto_pass,
    _human_skip_pass,
    _follow_ref_pass,
    _human_unbound_pass,
    _p_ref_pass,
    _pair_form_pass,
    _pua_rule_pass,
    _rare_ref_pass,
    _rare_ref_sparse_pass,
    _ref_error_pass,
    _ref_simplified_pass,
    _variant_tie_pass,
    _ref_diff_hold_pass,
    _ref_lib_5b_veto_pass,
    _ref_lib_coord_pass,
    _ref_topk_pass,
    _review_lanes_pass,
    _solo_5b_pass,
    consensus_lib_decide,
    follow_ref_decide,
    rare_ref_decide,
    rare_sparse_decide,
    ref_lib_5b_veto_decide,
    ref_lib_coord_decide,
    ref_topk_decide,
    seen_pair_decide,
    solo_5b_decide,
)
from .seed_admit_shapes import (  # noqa: F401  CV4 整理 PR3c（2026-11-26）搬出去的，这里 re-export
    _book_knn_pass,
    _hou_shape_pass,
    _near_knn_pass,
    _pair_shape_pass,
    _part_shape_pass,
    _rr_shape_pass,
    _stroke_veto_pass,
    _wu_shape_pass,
)
from .seed_admit_cell_state import (  # noqa: F401  CV4 整理 P1a（2026-11-28）搬出去的，这里 re-export
    SEG_BOX_CRITERIA,
    SEG_BOX_FRAME_H,
    SEG_BOX_FRAME_W,
    SEG_BOX_KIND,
    SEG_BOX_SLIVER,
    SEG_BOX_SPECK,
    SEG_BOX_SPLIT_H,
    SEG_BOX_SPLIT_NB,
    SEG_BOX_SPLIT_SUM,
    SEG_BOX_SPLIT_W,
    SEG_BOX_TALL,
    SPECK_HALF_GAP,
    _JIAZHU_UNEVEN_RE,
    _LIB_CHANNELS,
    _SEAL_STRONG,
    _SRB_FROM_MAX_GAP,
    _blank_ink_pass,
    _g,
    _header_formula_pass,
    _ink_mark_pass,
    _jiazhu_three_agree,
    _jiazhu_uneven_pass,
    _lib_reads_char,
    _manual_seal_cells,
    _occluded,
    _seal_blank_flip,
    _flat_bar_pass,
    _lone_yi_juan_pass,
    _seg_box_pass,
    _foreign_hold_pass,
    foreign_holds,
    quality_hold_heads,
    ALT_HOLD_DEFER,
    alt_hold_pass,
    alt_noref_pass,
    table_hold_pass,
    _speck_halves,
    _coord_dup_as_blank,
    _symbol_ref_blank_pass,
    _symbol_review_pass,
    _symbol_shape_pass,
    seg_box_defects,
)
from .seed_admit_groups import (  # noqa: F401  CV4 整理 P1a（2026-11-28）搬出去的，这里 re-export
    HandlingGate,
    gated_shape_pass,
    _FLOW_MOUNT_LOGGED,
    _FOLD_ASPECT_PAIRS,
    _GROUP_FLOW_HARD,
    _GROUP_FLOW_OWN_DOUBTS,
    _GROUP_FLOW_OWN_GUARDS,
    _L3_ONLINE,
    _RULING_SPECS,
    _VIS_CACHE,
    _VIS_HALF_BAD,
    _VIS_RULING_GROUP,
    _VIS_RULING_SPECS,
    _VIS_RULING_SUBCLASSES,
    _VIS_RULING_VER,
    _anchor_cand_ok,
    _anchor_cells_sha,
    _cell_book,
    _clf_ctx,
    _fold_pass,
    _group_flow_pass,
    _group_members,
    _group_variant,
    _human_relabeled_at,
    _human_shapes,
    _l3_fingerprint,
    _l3_groups,
    _l3_online,
    _near_p_map,
    _override_ok,
    _provisional_forms,
    _resolve_data_path,
    _resolve_group_flow_paths,
    _ruling_han,
    _uid_map,
    _vis_cache,
    _vis_ruling_pass,
    set_vis_skip_human as _set_vis_skip_human,
    _warn_u_miss,
    _seed_wenyi_pass,
    _wenyi_cache_pass,
    _wenyi_stable,
    _wenyi_umap,
)
from .seed_admit_pick import (
    _pure_pair_cell,  # noqa: F401  CV4 整理 P1a（2026-11-28）搬出去的，这里 re-export
    _AdmitFacts,
    _CORPUS_CHANNELS,
    _CodepointMap,
    _ExtraSemanticMap,
    _JUAN_DOUBTS,
    _JUAN_FORMS,
    _PairAwareMap,
    _SOLO_CHANNELS,
    _admit_lanes_hook,
    _after_number,
    _approx_fingerprint,  # noqa: F401  再导出：seed_admit_params 用时再取、manager（_cv.py）按 steps.seed_admit 取
    _approx_hit,
    _approx_index,
    _codepoint_exempt,
    _consensus_fallback,
    _context_lib_dissent,
    _ref_ctx_carved,
    _nm_runner_gap,
    _context_variant_tie,
    _follow_ref_rival_hook,
    _image_ranks,
    _iron_confusable_witness,
    _iron_context,
    _iron_coord_dissent,
    _iron_ctx_dissent,
    _iron_decide,
    _iron_page_scale,
    _keben_counts,
    _lane_variant_hook,
    _lane_witnesses,
    _parse_semantic_extra,
    _pick_char,
    _pua_code_admit_pass,
    _pua_code_pass,
    _pua_pin,
    _resolve_book_lanes_data,  # noqa: F401  再导出：seed_admit_params 用时再取
    _same_column_exemplar,
    _solo_coord_dissented,
    _solo_ctx_vetoed,
    _trusted_keben_counts,
    _trusted_variant_edge,
    _variant_indirect,
)
from .seed_admit_veto import (  # noqa: F401  CV4 整理 P1a（2026-11-28）搬出去的，这里 re-export
    _SHADOW_GATES,
    _follow_ref_veto,
    _shadow_gate,
    _shadow_model_path,
    _shadow_veto_pass,
    _witness3_knn_veto_fn,
)
from .seed_admit_altcut import (  # noqa: F401  CV4 整理 P1a（2026-11-28）搬出去的，这里 re-export
    ALT_ADMIT_MIN_GAIN,
    ALT_CV_MAX,
    ALT_CV_MIN_CELLS,
    ALT_CV_RATIO,
    ALT_FIRST_CELL_MAX,
    ALT_REQUIRE_BACKED,
    ALT_TEXT_EQ_GAIN,
    ALT_TEXT_RATE_SLACK,
    _BACKED,
    _LIFT_UNADOPTABLE,
    _NO_P_REF,
    _admit_rate,
    _big_region_ok,
    _col_stats,
    _eq_count,
    _first_cell_tall,
    _ink_cv,
    _merge_admit,
    _note_region_ok,
    _note_spans,
    _opt_product,
    _outside_not_worse,
    _pick_alt_cols,
    _unmatched,
)
from .seed_admit_reasons import (  # noqa: F401  CV4 整理 P1a（2026-11-28）搬出去的，这里 re-export
    _context_guard,
    _doubts,
    _garble_guard,
    _rare_cp,
)
from .seed_admit_page_params import (  # noqa: F401  CV4 整理 P1a（2026-11-28）搬出去的，这里 re-export
    _no_ref_page,
    accuracy_page_params,
    book_trust_params,
    derive_trust,
    no_ref_page_params,
    ref_accuracy_summary,
)
from .decide import _opt, _ref_placeholder_norm, open_set_claims, open_set_pass, open_set_unsure, coord_refs as _coord_refs_of, text_refs as _text_refs_of  # noqa: F401  `_opt` 等搬到 decide；本模块的 _align／_coord_refs 仍经本模块的 `_opt` 取产物（测试换它）
from . import seed_admit_common as _C
from .seed_admit_cell import CellEnv, admit_cell
from .seed_admit_prep import _align, exclusion_page_pass, prepare_tables, prepare_verdicts
from .seed_admit_post import _coord_refs, checks_phase, group_flow_phase, holds_phase, lanes_phase
from . import admit_score as _score
alt_hold_pass = _score.traced("alt_hold", alt_hold_pass)        # 证据计分一期：收尾三道闸也记 trail
alt_noref_pass = _score.traced("alt_noref", alt_noref_pass)
table_hold_pass = _score.traced("table_hold", table_hold_pass)
from .seed_admit_altcut import model_marks_pass as _model_marks_pass  # noqa: E402
model_marks_pass = _score.traced("model_marks", _model_marks_pass)            # 备选切法列切坏／排除标记
from .seed_admit_altcut import model_ref_only_pass as _model_ref_only_pass  # noqa: E402
model_ref_only_pass = _score.traced("model_ref_only", _model_ref_only_pass)   # CV2 54a768c9 模型切法列
from .seed_admit_common import _edge_pair_excluded, _page_patch  # noqa: F401  只供 import；本模块经 _C 调用，测试换它要 setattr(seed_admit_common, …)


@register_step
class SeedAdmitStep(Step):
    spec = StepSpec(
        id=ADMIT_STEP_ACTIVE, title="收尾 char_decide 定字（旧名 seed_admit）", version="1.82", unit="cell",   # 1.82：规则 A（rare_ref／rare_ref_sparse）不在折叠组待文意格（evidence.fold_pending）里拿整理本字定组内字（殿本 vol41:55:4:19「六日僧道」被放成日，r7 殿本影响 2 格，A24 11-08）；（#1277 的 1.82 撤回为 1.81：group_flow_llm_half_groups 缺省空时逐字节不变，改用 code_equiv 登记，免得各书 seed_admit 全量过期；A31 11-08）（solo_5b 刻例门槛改读可信刻例数 trusted_keben_counts、放行格带 evidence.no_glyph_lib、solo_5b_borrow_db 同族借库：同样不升版本号，缺省关、逐字节不变、code_equiv 登记，A24 11-08）1.82：group_flow_llm_half_groups 这几组的夹注半格不受 llm_skip_half 限制、照样记 L3 问（书级，缺省空、不进参数 dump；SJ 史記 H01 半格写不了裁定键，A24 11-08）；（solo_5b 不升版本号：缺省关、逐字节不变、code_equiv 登记，免得各书 seed_admit 全量过期）solo_5b_cov 无参照格「库首位＋5-b 作证」放行通道 match_solo_5b（书级，缺省关、关时不进参数 dump；全唐文 001–003 总目／韵编，形近字线 11-08，A24 定口径）；1.81：fold_aspect_ctx_veto 的组内文意一支不认 L1 规则、带概率的要到阈值（SJ 史記 06:46「李奇曰」被 ry-ext-r1 误否决，A24 11-08）；1.80：fold_aspect_ink 折叠宽高改量墨迹主体（字组 ry_shape ratio），书级缺省关、不进参数 dump（SJ 史記看图框比字宽，A24 11-08）；1.79：alt_select="admit" 开 p_ref 时选列另跑两遍不带 p_ref 的准入来比（撤 1.77 的「p_ref 格按待审算」：那些格不开 p_ref 时多由后面的通道放，按待审算多换了列；史記 r19 06:26 回放，SJ 11-08）；1.78：fold_aspect_ctx_veto 也认字组文意解法给的另一个字（开着时；SJ 史記 01:45「日講官」宽高比 1.15 判曰没挡住，A24 11-08）；1.77：alt_select="admit" 换列比较时 p_ref 放的格按待审算（开 p_ref 后主切法错位列不再换备选、坏格被整理本字盖住；史記 r19 06:26:1、03:88:4，SJ 11-08）；1.76：p_ref_min_cov（缺省 0.8 开，缺省值不进参数 dump；p_ref 不取库里认不出［diff 档、cov<0.8］的格，挡住切分坏格被整理本字盖住；史記 r19 离线重跑 7 格，SJ 11-08，A24）；1.75：follow_ref_seen_conflict follow_ref_seen 也接「护栏 conflict」格（候选前两名恰是 ref 与 seen 对里另一形；书级，缺省关、关时不进参数 dump；A24 N01 第 7 轮复查 11-08，殿本 七／𠤎 字形相同 28 格按整理本）；1.74：lane_group_img_veto 补放三通道不放字组图像判官（rr_img）反对的字（书级，缺省关、关时不进参数 dump；A23 Z02 r7 人入 2 格，11-08）；1.73：group_flow_ref_pair／ref_pair_coord 不把共字组搭档的码位解法（`组:codepoint`，只回报码位归一目标、无图像证据）当反对票（只对开了这两项的书生效；A24 Z02 r7，殿本 sy 山由出 4 格看图全是山）；1.72：fold_occluded_lib_max_cov 遮挡格库首位无把握（cov<阈值）时仍按整理本字归组（书级，缺省关、关时不进参数 dump；殿本 r7 D01 己已巳 19 格，A24 11-08）；1.71：p_ref_irregular_gap（书级，缺省关、关时不进参数 dump；整理本字是异体写法［槪寳囘竒厯］且字族 cov 贴近机器字时取整理本字、不受 p_ref_max_cov 约束；殿本 r7 P01 异体被库认成形近字 83 格＋同类，A24 11-08）；1.70：暂归一兜底放宽 group_flow_pv_ref_gap（缺省 0.01 开、缺省值不进参数 dump；整理本与库首位都是某组暂归一写法、首位 cov≥0.95、领先组外最好候选≥0.01 时，分差内有组外形近字也进组兜底；A24 V01 第 7 轮 11-08，殿本 𨽻→𨽾 被 諫據綠裁 紧咬拦下 20 格）；1.69：group_flow_dissent_keep_form（dissent_keep 认 ids 弃权票刻形＝放行字，缺省开；A24 Z03 11-08，r7 殿本一二 19 格）；1.68：fold_ctx_vias／fold_ctx_strong 折叠组认字组文意路已给的字（书级，缺省空、不进参数 dump；A24 H01 第 7 轮复盘 11-08，殿本 L3 strong 68 格盲读全同）；1.67：pua_code_admit 族里是别的码表字的字不算互证（F1001 族 乖垂埀 是形近异字合码，乖是 EA36 的表字；第 7 轮 3 格垂放成乖；A24 11-08）；1.66：私用码表的殆知阁码本身也登记（pua_v2_codes），格→码事件可写殆知阁码（新图源文本层对不上、按整理本窗口回查的格；A24 R01 第 7 轮 38 格）；1.65：pair_shape 整理本／坐标对位是两字以外的第三个字时不补放（全唐文 r16 三→王，库首位王、整理本三，QTW 11-07）；1.64：alt_require_matched 备选格网比主切法多出没有坐标字的格就不换列（书级，缺省关、关时不进参数 dump；史記 r18 02:106:7，A24）；1.63：group_flow_lift_shape_ratio(_jiazhu) 给 lift_shape_ref 加宽高门、reference_trust_skip 让 reference_trust 自动并入的各项可单独关（书级，缺省空、不进参数 dump；SJ 史記 r18 日曰 71 格，A24 11-07）；1.62：lane_coord_blind_guard 坐标对位兜底「靠证人同意参校字」一支，参校字在库里刻例≥N却不在库候选、库首位 cov≥0.98 → 留审（书级，缺省关、关时不进参数 dump；Z04 殿本错放 餘／三，A23 建议，A24）；1.61：group_flow_same_writing_keep／group_flow_review_fix_agree（A24 Z03 11-07，见 1.59）；1.60：group_flow_ctx_agree 书级（缺省关）dissent_keep／ref_pair 的组还要本组文意同意放行字；1.59：坐标对位的缅甸字母占位（整理本以图代字，史記）当〓看，机器字不再取占位符（A24 R01 深挖 11-07，sheldon 同意）；1.58：字组入口认暂归一的另一写法作整理本字（li 𨽻、sui 𡻕：第 6 轮 align_ref 对上整理本后入口不接，殿本 V01 多 219 格；第 5 轮这些格按坐标对位进组暂归一放行，A24 V01 按新码重统计 11-07）；1.57：group_flow_pair_shapes 多对两字刻形模型（pair_shape/2 墨量图＋组外判别）与 group_flow_pair_shape_veto 刻形强烈反对已放行字降审（书级，缺省空／关、关时不进参数 dump；全唐文 大太／王玉／還遺，sheldon 11-07）；1.56：pua_code_admit 未放行格按私用码表＋库首位互证放行（书级，缺省关、关时不进参数 dump；A24 R01 深挖 11-07，殿本 r6 R01 668 格中 408 格，人裁留出 416/422 同字、6 格录法）；1.55：group_flow_ref_pair_coord 联合判搭档没表态时认坐标对位字（书级，缺省关、关时不进参数 dump；A24 Z07 11-07）；1.54：卿𨜊 组暂归一兜底认整理本〓（registry PROVISIONAL qing gap，A24 Z 类梳理 11-07，sheldon 同意；殿本 Z04 里 235 格坐标对位〓被当组外字拦下，抽 30 格看图全是卿）；1.53：共识升档 same 退回原档 consensus_fallback（书级，缺省关、关时不进参数 dump；库字≠对位整理本字的共识 same 按 unsure 走原通道，A23，全唐文 r15 回退 46 格，QTW 看图 11-06）；1.52：整理本空格位上有墨、库认不出的格判非字放行 blank_ink_nonchar（书级，缺省关、关时不进参数 dump；配 align_ref coord_blank_ink；A22 S02 深挖 11-06，Sheldon 定）；1.51：group_flow_form_open 字组流程接写法待定（form_open，Z06）格（缺省开，缺省值不进参数 dump；A24 Z06 深挖 11-06，sheldon 11-07 定）；1.50：p_ref_coord_max_cov／p_ref_coord_adjacent P02 坐标对位格自己的 cov 上限和相邻开关，不再与 P01 共用（书级，缺省 None／关、关时不进参数 dump；A24 P02，殿本 P01 开相邻会放进 P02 的切分错位格）；1.49：p_ref_skip_variant 机器字与整理本字有直接异体边的格不取整理本字（书级，缺省关、关时不进参数 dump；A24 P01 深挖 11-06，殿本 L01 抽 30 格 14 格是异体对）；1.48：p_ref_coord P02 取坐标对位的整理本字（书级，缺省关、关时不进参数 dump；A24 P02 深挖 11-06）；1.47：字组复核／补放两个书级旋钮 group_flow_dissent_keep（整理本＝放行字、只有弱图像票反对不降审）、group_flow_ref_pair（整理本字＝本组解法给的字、反对只有图像路则取它），缺省全关、关时不进参数 dump；同批收窄 7 条 L1 规则 zh-曾經 yh-遺文 yh-還朝 yt-圓 yt-圖 rm-日 js-申-l1（全册审计冲突 1187→1119，A24 Z02 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.46：p_ref_max_cov／p_ref_adjacent／p_ref_jiazhu P 类取整理本字的三个书级旋钮（缺省全关、关时不进参数 dump；A24 P01 深挖 11-06，殿本只开 p_ref_admit 放 126 格看图 13 格机器字对，加 cov<0.93 放 31 零错）；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸；1.58：字组入口认暂归一的另一写法作整理本字（li 𨽻、sui 𡻕：第 6 轮 align_ref 对上整理本后入口不接，殿本 V01 多 219 格；第 5 轮这些格按坐标对位进组暂归一放行，A24 V01 按新码重统计 11-07）；1.57：group_flow_pair_shapes 多对两字刻形模型（pair_shape/2 墨量图＋组外判别）与 group_flow_pair_shape_veto 刻形强烈反对已放行字降审（书级，缺省空／关、关时不进参数 dump；全唐文 大太／王玉／還遺，sheldon 11-07）；1.56：pua_code_admit 未放行格按私用码表＋库首位互证放行（书级，缺省关、关时不进参数 dump；A24 R01 深挖 11-07，殿本 r6 R01 668 格中 408 格，人裁留出 416/422 同字、6 格录法）；1.55：group_flow_ref_pair_coord 联合判搭档没表态时认坐标对位字（书级，缺省关、关时不进参数 dump；A24 Z07 11-07）；1.54：卿𨜊 组暂归一兜底认整理本〓（registry PROVISIONAL qing gap，A24 Z 类梳理 11-07，sheldon 同意；殿本 Z04 里 235 格坐标对位〓被当组外字拦下，抽 30 格看图全是卿）；1.53：共识升档 same 退回原档 consensus_fallback（书级，缺省关、关时不进参数 dump；库字≠对位整理本字的共识 same 按 unsure 走原通道，A23，全唐文 r15 回退 46 格，QTW 看图 11-06）；1.52：整理本空格位上有墨、库认不出的格判非字放行 blank_ink_nonchar（书级，缺省关、关时不进参数 dump；配 align_ref coord_blank_ink；A22 S02 深挖 11-06，Sheldon 定）；1.51：group_flow_form_open 字组流程接写法待定（form_open，Z06）格（缺省开，缺省值不进参数 dump；A24 Z06 深挖 11-06，sheldon 11-07 定）；1.50：p_ref_coord_max_cov／p_ref_coord_adjacent P02 坐标对位格自己的 cov 上限和相邻开关，不再与 P01 共用（书级，缺省 None／关、关时不进参数 dump；A24 P02，殿本 P01 开相邻会放进 P02 的切分错位格）；1.49：p_ref_skip_variant 机器字与整理本字有直接异体边的格不取整理本字（书级，缺省关、关时不进参数 dump；A24 P01 深挖 11-06，殿本 L01 抽 30 格 14 格是异体对）；1.48：p_ref_coord P02 取坐标对位的整理本字（书级，缺省关、关时不进参数 dump；A24 P02 深挖 11-06）；1.47：字组复核／补放两个书级旋钮 group_flow_dissent_keep（整理本＝放行字、只有弱图像票反对不降审）、group_flow_ref_pair（整理本字＝本组解法给的字、反对只有图像路则取它），缺省全关、关时不进参数 dump；同批收窄 7 条 L1 规则 zh-曾經 yh-遺文 yh-還朝 yt-圓 yt-圖 rm-日 js-申-l1（全册审计冲突 1187→1119，A24 Z02 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.46：p_ref_max_cov／p_ref_adjacent／p_ref_jiazhu P 类取整理本字的三个书级旋钮（缺省全关、关时不进参数 dump；A24 P01 深挖 11-06，殿本只开 p_ref_admit 放 126 格看图 13 格机器字对，加 cov<0.93 放 31 零错）；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸；1.57：group_flow_dissent_l1 书级（缺省关）复核时 L1 规则孤证＋整理本×ids 同意放行字不降审（A24 Z02 11-07）；1.56：pua_code_admit 未放行格按私用码表＋库首位互证放行（书级，缺省关、关时不进参数 dump；A24 R01 深挖 11-07，殿本 r6 R01 668 格中 408 格，人裁留出 416/422 同字、6 格录法）；1.55：group_flow_ref_pair_coord 联合判搭档没表态时认坐标对位字（书级，缺省关、关时不进参数 dump；A24 Z07 11-07）；1.54：卿𨜊 组暂归一兜底认整理本〓（registry PROVISIONAL qing gap，A24 Z 类梳理 11-07，sheldon 同意；殿本 Z04 里 235 格坐标对位〓被当组外字拦下，抽 30 格看图全是卿）；1.53：共识升档 same 退回原档 consensus_fallback（书级，缺省关、关时不进参数 dump；库字≠对位整理本字的共识 same 按 unsure 走原通道，A23，全唐文 r15 回退 46 格，QTW 看图 11-06）；1.52：整理本空格位上有墨、库认不出的格判非字放行 blank_ink_nonchar（书级，缺省关、关时不进参数 dump；配 align_ref coord_blank_ink；A22 S02 深挖 11-06，Sheldon 定）；1.51：group_flow_form_open 字组流程接写法待定（form_open，Z06）格（缺省开，缺省值不进参数 dump；A24 Z06 深挖 11-06，sheldon 11-07 定）；1.50：p_ref_coord_max_cov／p_ref_coord_adjacent P02 坐标对位格自己的 cov 上限和相邻开关，不再与 P01 共用（书级，缺省 None／关、关时不进参数 dump；A24 P02，殿本 P01 开相邻会放进 P02 的切分错位格）；1.49：p_ref_skip_variant 机器字与整理本字有直接异体边的格不取整理本字（书级，缺省关、关时不进参数 dump；A24 P01 深挖 11-06，殿本 L01 抽 30 格 14 格是异体对）；1.48：p_ref_coord P02 取坐标对位的整理本字（书级，缺省关、关时不进参数 dump；A24 P02 深挖 11-06）；1.47：字组复核／补放两个书级旋钮 group_flow_dissent_keep（整理本＝放行字、只有弱图像票反对不降审）、group_flow_ref_pair（整理本字＝本组解法给的字、反对只有图像路则取它），缺省全关、关时不进参数 dump；同批收窄 7 条 L1 规则 zh-曾經 yh-遺文 yh-還朝 yt-圓 yt-圖 rm-日 js-申-l1（全册审计冲突 1187→1119，A24 Z02 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.46：p_ref_max_cov／p_ref_adjacent／p_ref_jiazhu P 类取整理本字的三个书级旋钮（缺省全关、关时不进参数 dump；A24 P01 深挖 11-06，殿本只开 p_ref_admit 放 126 格看图 13 格机器字对，加 cov<0.93 放 31 零错）；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸；1.55：group_flow_ref_pair_coord 联合判搭档没表态时认坐标对位字（书级，缺省关、关时不进参数 dump；A24 Z07 11-07）；1.54：卿𨜊 组暂归一兜底认整理本〓（registry PROVISIONAL qing gap，A24 Z 类梳理 11-07，sheldon 同意；殿本 Z04 里 235 格坐标对位〓被当组外字拦下，抽 30 格看图全是卿）；1.53：共识升档 same 退回原档 consensus_fallback（书级，缺省关、关时不进参数 dump；库字≠对位整理本字的共识 same 按 unsure 走原通道，A23，全唐文 r15 回退 46 格，QTW 看图 11-06）；1.52：整理本空格位上有墨、库认不出的格判非字放行 blank_ink_nonchar（书级，缺省关、关时不进参数 dump；配 align_ref coord_blank_ink；A22 S02 深挖 11-06，Sheldon 定）；1.51：group_flow_form_open 字组流程接写法待定（form_open，Z06）格（缺省开，缺省值不进参数 dump；A24 Z06 深挖 11-06，sheldon 11-07 定）；1.50：p_ref_coord_max_cov／p_ref_coord_adjacent P02 坐标对位格自己的 cov 上限和相邻开关，不再与 P01 共用（书级，缺省 None／关、关时不进参数 dump；A24 P02，殿本 P01 开相邻会放进 P02 的切分错位格）；1.49：p_ref_skip_variant 机器字与整理本字有直接异体边的格不取整理本字（书级，缺省关、关时不进参数 dump；A24 P01 深挖 11-06，殿本 L01 抽 30 格 14 格是异体对）；1.48：p_ref_coord P02 取坐标对位的整理本字（书级，缺省关、关时不进参数 dump；A24 P02 深挖 11-06）；1.47：字组复核／补放两个书级旋钮 group_flow_dissent_keep（整理本＝放行字、只有弱图像票反对不降审）、group_flow_ref_pair（整理本字＝本组解法给的字、反对只有图像路则取它），缺省全关、关时不进参数 dump；同批收窄 7 条 L1 规则 zh-曾經 yh-遺文 yh-還朝 yt-圓 yt-圖 rm-日 js-申-l1（全册审计冲突 1187→1119，A24 Z02 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸 ；1.46：p_ref_max_cov／p_ref_adjacent／p_ref_jiazhu P 类取整理本字的三个书级旋钮（缺省全关、关时不进参数 dump；A24 P01 深挖 11-06，殿本只开 p_ref_admit 放 126 格看图 13 格机器字对，加 cov<0.93 放 31 零错）；1.45：rare_ref_coord_group_top 坐标支放宽库首位在字组里（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）；1.44：follow_ref_variants_gap／follow_ref_variants_cov 按参校本取异体单独放宽领先（书级，缺省 None 不变、不进 dump；A24 V01 深挖 11-06，史記夹注半格 10 格看图都对）；1.43：edge_pair 补字组缝 edge_pair_group_seam（缺省开，A24 V01 深挖 11-06，第 7 轮：纯异体强边但有一字是字组成员、字组又没接的格；涉及形近组领先≥0.03）；1.42：pua_code_table 书级旋钮 pua_code_keep_channels／pua_code_family_demote、多字码族（缺省行为不变、不进 dump；A24 11-06 X01 参数化）；1.41：折叠组书级参数化 fold_aspect_pairs／fold_jiazhu／fold_aspect_jiazhu／fold_aspect_ctx_veto（缺省全关、关时不进参数 dump；A24 H01 深挖 11-06，框架见 doc/字组/折叠组.md）；1.40：规则 A 少刻例支 rare_ref_sparse（书级，缺省关、关时不进参数 dump；5-b 参校字组居首且领先同来源组外最好候选 ≥0.02、参校字刻例 ≤2 时放，A23 L02 深挖，sheldon 11-06 同意）；1.39：match_ref 不放库判 diff 的格 match_ref_diff_guard（书级，缺省关、关时不进参数 dump；A24 11-06，vol05:66:9:15）；1.38：字组入口不拉坐标对位说是组外字的格 group_flow_coord_outside_skip（缺省开，A24 Z01 深挖 11-06，殿本 r5 Z01 −106）；1.37：pua_code_table 按私用码表改放字、族豁免、每页 n_code_fix／n_code_mismatch（缺省关，殿本开，A24 11-06，A31 X01）；1.36：R5 题列套语容错 lane_seal_title_tolerance（书级，缺省关；前 8 字差 ≤N 字仍放、不一致的字位留审，A32 D01 深挖 11-06，vol77 p119）；1.35：src_code_conflict 降审计入页头 n_auto/n_review（v0.6.2 漏减，pending_list 校验格数不符，A32 11-04 vol35 vol48）；1.34：R4 坐标对位兜底放过本书 codepoints 已归一的异体对 lane_coord_codepoint_variant（缺省关，全唐文码位线 11-04，r8 114 格）；1.33：src-1 裁定加子类 GB（乱码闸/影子闸拦下的格，新图源文本层与整理本同字，A24 11-04，r3 62 格）；1.32：已放行格命中 src-1 code_conflict 裁定（私用码唯一字≠现字，非人裁）→ 降审 doubt src_code_conflict（A24 11-03，25 格）；1.31：R5 库否决只在默认字库里刻例 ≥2 时才算 lane_seal_lib_veto_min_n（A32 11-02，r1 遮挡格）；1.30：context 通道不放高宽比＞2.5 的字块 context_max_aspect（A24 11-01，A32 报错放 vol39:176:3:1 印文碎块）；1.29：遮挡格所在列过了整理本半叶末行 → 默认字来源 coord_blank occluded_past_leaf_blank（A32 11-01，r1 卷末印页）；1.28：异体边表自动暂归一 edge_pair（A24 10-31，r5 V 类单格长尾）；1.27：R5 库否决放过默认字＝库第二名 lane_seal_lib_veto_second、异体护栏放过本书已定归一的异体对 lane_seal_codepoint_variant（A32，vol20–99 r3 遮挡格）；1.26：印框内背景干净的格不算遮挡 occluded_seal_min_noise（A31 sheldon 10-28 定）；1.25：异体形近规则先于印章遮挡 occluded_variant_first（R5 默认字＝库首位不受异体护栏、follow_ref 与 group_flow 不再把遮挡当硬护栏；A31 sheldon 10-28 定）；1.24：R5 印章区题列套语放行、via 加 align、库否决 lane_seal_lib_veto、整页错位护栏 lane_seal_shift_guard（A32 印章格研究，sheldon 10-26 定）；1.23：铁证与坐标对位字互证 iron_coord_guard（缺省开）、ref_lib_diff 进 _LANE_HARD；同批 #528 的 ref_lib_diff_guard 与 ref_prefer／rare_ref／symbol_review／shadow_veto 缺省开（A31 v0.5.12 错放样例）；1.22：删准入三闸 runt_cell_review、oversplit_gate、nonchar_gate（现行切分上 0 格，doc/exp/准入三闸-vol05-vol09-报告.md）；1.21：seal_blank_page、lane_seal 缺省开；1.20：遮挡格加小印压着的字（与小印框重叠 ≥ 0.3、不是盖章空栏），默认整理本字、不进字形库；1.19：遮挡格与盖章空栏候选改读印章定位 `seals`（大印框、小印框＋笔画覆盖区），修正旧判据格框与原图左右镜像；1.18：人裁绑丢闸 human_unbound_review（缺省开，绑定后不采信的人裁不许被新放行悄悄顶掉，GUJI-697）；1.17：字组统一流程 group_flow 覆盖全部字组，旧字组开关 ji_yi_si_*／ry_group／rr_clf／m7_*／variant_tie* 与 _resolve_ji_yi_si 删除（2026-10-18 S6）；1.16：矮格转人审 runt_cell_review（任意 slot，缺省关，overview#554）；1.15：入人八字形分类器 rr_clf／罕用码位×context 落审 rare_cp_ctx_review（缺省关，overview#437）；日曰 v2 答案表 ry_group（缺省关，overview#441）；1.14：己已巳词组分类器 ji_yi_si_clf／ji_yi_si_clf_llm（缺省关，overview#443）；1.13：待审补放三通道 lane_witness3/lane_coord/lane_seal（缺省关，overview#433）；1.12：己已巳上下文表规则 ji_yi_si_ctx_rule（缺省关，overview#428）；1.11：排除名单格人已给字挂 evidence.human_char（overview#403 缺口 B）；1.10：异体等价放行拦间接路径（variant_indirect_guard）；1.6：context 通道加整理本互证；1.7：事件侧人裁定字（不入库也算）；1.8：context 通道加空白字块弃权闸；1.9：己已巳 resolve() 改 use_ref=all + 三方一致闸
        consumes=("glyph_match", "context_decision", "align_ref", "char_index", "cell_state", "group_decision"),   # 4c／4d 是收尾必需上游（2026-11-28 Sheldon 定缺省开，不再 optional）
        optional_consumes=("rare_candidates", "glyph_ocr", "glyph_candidate", "seals", "glyph_analyzer", "glyph_near",
                           "context_layered",              # 语料上下文意见（`ctx_oppose` 风险遍）
                           "row_segment_gate_manifest"),   # 出口闸字框外来墨高置信档（CV0 11-30，`_foreign_hold_pass`）
        optional_consumes_when=(("rare_candidates", "rare_ref_5b"), ("rare_candidates", "symbol_review_5b"), ("glyph_candidate", "cand_3c_on"), ("rare_candidates", "rare_ref_sparse"),
                                ("rare_candidates", "solo_5b_5b"), ("rare_candidates", "book_lanes"),
                                ("rare_candidates", "ref_lib_5b_veto"), ("glyph_analyzer", "group_flow_near_p"),
                                ("glyph_near", "group_flow_near_from_3b"), ("glyph_near", "group_flow_solver_from_3b"), ("glyph_analyzer", "vis3_shadow"),
                                ("context_layered", "ctx_oppose")),
        produces=(ADMIT_STEP_ACTIVE,),
        params=SeedAdmitParams,
        needs=("db",),
        code_deps=("open_guji_cv.steps.seed_admit_prep",   # 页准备（人裁／排除名单／各读表；2026-12-15 从本模块搬出，SPLITS 合回）
                   "open_guji_cv.clustering.col_order",    # 读序排列（表格页列号 ≥1000000；2026-12-22 CV4，SPLITS 合回 seed_admit_prep）
                   "open_guji_cv.steps.seed_admit_cell",   # 逐格准入（主循环体；2026-12-15 从本模块搬出，SPLITS 合回）
                   "open_guji_cv.steps.seed_admit_post",   # 主循环之后的四个后处理阶段（2026-12-15 从本模块搬出，SPLITS 合回）
                   "open_guji_cv.steps.seed_admit_params",   # 参数类与参数表（2026-11-23 从本模块搬出，SPLITS 合回）
                   "open_guji_cv.steps.seed_admit_params_tables",   # 参数表（退役键／恒开／常量／去键规则；2026-12-15 从 params 搬出，SPLITS 合回）
                   "open_guji_cv.steps.seed_admit_common",   # 共用工具／放行通道与护栏／字形判官（2026-11-26 CV4 PR3c 从本模块搬出，SPLITS 合回）
                   "open_guji_cv.steps.seed_admit_lanes",
                   "open_guji_cv.steps.seed_admit_shapes",
                   # 2026-11-28 CV4 P1a：本模块与 lanes 再拆出下面八块（纯搬家），SPLITS 合回原来的 seed_admit／seed_admit_lanes 两项
                   "open_guji_cv.steps.seed_admit_vis3",         # 影子读口 vis3（缺省关；2026-11-28 P1）
                   "open_guji_cv.steps.seed_admit_cell_state",   # 4c 格况（收尾各闸；纯探测器已迁入 cell_detectors/ 并在此 re-export）
                   "open_guji_cv.steps.cell_detectors.geom",
                   "open_guji_cv.steps.cell_detectors.marks",
                   "open_guji_cv.steps.cell_detectors.symbols",
                   "open_guji_cv.steps.cell_detectors.col_flags",
                   "open_guji_cv.steps.seed_admit_groups",       # 4d 字组流程（2026-11-28 P3c 起另有 steps/group_decision 出原料，收尾读它）
                   "open_guji_cv.steps.seed_admit_pick",         # 定字：选刻形／铁证／独证／钩子取数
                   "open_guji_cv.steps.seed_admit_veto",         # 否决
                   "open_guji_cv.steps.seed_admit_altcut",       # 备选切法挑列
                   "open_guji_cv.steps.seed_admit_reasons",      # 疑问码与护栏
                   "open_guji_cv.steps.seed_admit_page_params",  # 按页换参数
                   "open_guji_cv.steps.admit_gate",              # 放行后置闸收敛（PATCH C，只搬不改；见模块头）
                   "open_guji_cv.steps.admit_score",             # 证据计分：各遍变化记 trail、收尾一次按表定（CV0 12-23）
                   "open_guji_cv.steps.admit_rules",             # 证据计分规则表（风险标记→动作；放在代码里，改表即过期）
                   "open_guji_cv.steps.admit_risks",             # 证据计分二期风险标记（ref_only_form：整理本不能单独证明字形）
                   "open_guji_cv.steps.cell_signals",            # 统一不可变格信号表（CellSignals，CV4 阶段 2B）
                   "open_guji_cv.steps.admit_policy",            # 声明式定字放行策略引擎（CV4 阶段 3）
                   "open_guji_cv.steps.char_decide_reasons",     # 收尾直接写送审原因（P3a-2，判法搬自 manager reasons.py）
                   "open_guji_cv.steps.glyph_signals",           # 放行账 lib 来源／字对类（char_decide_reasons.stamp_ledger 延迟引用；CV3 12-23 查出漏登）
                   "open_guji_cv.steps.decide",                  # 第四步公共读口（ref_of、_opt）
                   "open_guji_cv.clustering.seeding",
                   "open_guji_cv.clustering.variants",
                   "open_guji_cv.clustering.variant_form",
                   "open_guji_cv.variant_ledger",
                   "open_guji_cv.clustering.note_lexicon",
                   "open_guji_cv.utils.jiazhu_order",
                   "open_guji_cv.steps.align_ref_coord",      # COORD_PAST_LEAF（occluded_past_leaf_blank）
                   # 字组统一流程（group_flow，缺省关）及其解法：文意 L1 规则（jys 的 legacy 规则在 utils.ji_yi_si_clf）、
                   # L2 答案表、量横、入人八字形分类器、字频
                   "open_guji_cv.groups.flow", "open_guji_cv.groups.flow_solver", "open_guji_cv.groups.freq", "open_guji_cv.groups.registry", "open_guji_cv.groups.edge_pairs",
                   "open_guji_cv.groups.methods",
                   "open_guji_cv.groups.ctx_l1", "open_guji_cv.groups.ctx_l2", "open_guji_cv.groups.rr_shape",
                   # 候𠋫 书级刻形判法（group_flow_hou_shape，#1729）：补进指纹；经 code_equiv.SPLITS 合回 rr_shape 一项，现有产物不过期（A31 11-20）
                   "open_guji_cv.groups.hou_shape", "open_guji_cv.groups.pair_shape", "open_guji_cv.groups.book_knn", "open_guji_cv.groups.near_knn", "open_guji_cv.groups.pair_attr", "open_guji_cv.groups.ctx_l3", "open_guji_cv.groups.ctx_llm", "open_guji_cv.groups.vis_llm", "open_guji_cv.groups.release_gate",
                   "open_guji_cv.groups.prompt_template", "open_guji_cv.feedback.rulings",
                   "open_guji_cv.feedback.wenyi",                # 文意缓存读口算键（stable_maps／context；wenyi_read 缺省关，SPLITS 合回 seed_admit_groups 一项）
                   # 人裁取字与撤下标记、绑定重挂（human_chars／stale_human_rules／rebind_library_shapes）：
                   # 这两处改了，有作废记录或重绑的格输出就变，要让第 7 步判过期（#1673、#1676 之后补，A31 11-18）。
                   # 裁决数据本身照旧不进指纹，靠显式重跑。
                   "open_guji_cv.feedback.lookup", "open_guji_cv.feedback.bindings",
                   "open_guji_cv.groups.context", "open_guji_cv.groups.textlayer_ref",
                   "open_guji_cv.groups.bars", "open_guji_cv.groups.aspect", "open_guji_cv.utils.ji_yi_si_clf", "open_guji_cv.utils.rr_clf",
                   "open_guji_cv.utils.gap",                   # 整理本缺字占位 〓／▣（is_gap，2026-11-16）
                   "open_guji_cv.utils.symbol_guard",          # 圈形守卫判圈（_ring_guard_pass，2026-12-23 CV3 判别＋CV4 接线）
                   # 其 `ids` 解法（方案 S7）：在线判别＋它用到的 IDS 路模块
                   "open_guji_cv.groups.ids_online", "open_guji_cv.groups.ids", "open_guji_cv.groups.ids_two",
                   "open_guji_cv.groups.ids_parts", "open_guji_cv.groups.ids_segment", "open_guji_cv.groups.ids_solver",
                   "open_guji_cv.groups.ids_whole", "open_guji_cv.groups.ids_generic", "open_guji_cv.groups.ids_plan",
                   "open_guji_cv.groups.ids_unet",
                   "open_guji_cv.clustering.iron_evidence",
                   # 字形证据（variant_form.image_ranks_for）查字体模板走它；2026-10-20 修了它按 id
                   # 缓存行模长、拿错矩阵模长的 bug，结果可能变，此前漏登记，补上
                   "open_guji_cv.clustering.font_candidates",
                   "open_guji_cv.variants",
                   # 印章遮挡检测（overview#195）；它读的 Step3 `cells` 已经经 `char_index`
                   # 间接进了指纹，原图不变，所以不必加进 consumes。2026-10-22 起读印章定位 `seals`。
                   "open_guji_cv.steps.occlusion", "open_guji_cv.steps.seal_detect",
                   # 待审补放三通道（overview#433）的证人逐格读法
                   "open_guji_cv.clustering.witness_cells", "open_guji_cv.report.witness",
                   # 2026-11-06 补登记（1.37 pua_code_table 起 import，当时漏列）：私用码表读法。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.utils.pua_v2_codes",
                   # 2026-11-13 书级钩子（follow_ref 领先差不当对手的字，缺省 None；史記书仓覆盖）。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.impl.keben.follow_ref_hooks",
                   # 2026-11-24 书级放行通道钩子（缺省 None；全唐文书仓覆盖）。指纹靠 code_equiv.SPLITS 不变
                   "open_guji_cv.impl.keben.admit_lanes",
                   # 2026-12-30 #3075 P1 接线／旧放行不退审：缺省关（参数空）时逐字节同，但 import 了就得进指纹
                   "open_guji_cv.groups.pair_clf_contract", "open_guji_cv.steps.seed_admit_prior",
                   # 12-30 别的线 edddbe05d 新加的 import（book_override），测试要求进指纹
                   "open_guji_cv.steps.book_override"),
        # 册配置 `iron_gate:` 开不开进指纹——同 glyph_match 的 norm_stroke 那条口子，
        # 不然开关翻了、产物没过期（书级布尔量，不是 Params 字段，走这条路）。
        # `codepoints:` 同理（2026-09-27 加，`ref_lib_variant_guard` 的可信边判据读它）。
        book_deps=("iron_gate", "codepoints"),
        # 路径不进指纹（2026-09-29 K238）：db_path 留空填本机绝对路径；其余三个是「显式
        # 给才有值」的文件路径。内容各有指纹把关：human_fingerprint / variants_fingerprint /
        # note_fingerprint / exclusions_fingerprint（都只认文件名 + 内容哈希）。
        path_params=("db_path", "variants", "note_lexicon", "exclusions", "shadow_model",
                     "group_flow_freq", "group_flow_tables", "group_flow_models", "group_flow_rr_shape", "group_flow_wu_shape", "group_flow_hou_shape", "group_flow_part_shape", "group_flow_pair_shape", "group_flow_pair_shapes", "group_flow_book_knn", "group_flow_near_knn",
                     "stroke_veto", "pair_form", "lane_shape_first", "pair_clf_admit", "pair_clf_contract", "prior_admit"),
    )

    def book_params(self, p: "SeedAdmitParams", ctx: RunContext) -> "SeedAdmitParams":
        """参校本四维 → 信任字段（`reference_trust` 等，册里写的旧键不采用）；段上压低准确度的摘要进 `ref_accuracy`。"""
        return book_trust_params(p, ctx.book)

    def parallel_warm(self, ctx: RunContext) -> None:
        """页级并行 fork 前在主进程预建两份大缓存（`core/parallel.warm`）：三份证人的 8-gram 索引
        （复核通道才用，懒加载，第一页常碰不到）与铁证人裁匹配器。键与 run_page 里一致。只管提速。"""
        p: SeedAdmitParams = ctx.params_for(self)  # type: ignore[assignment]
        if p.lane_witness3 or p.lane_coord or p.lane_seal:
            _lane_witnesses(ctx.book, p)
        if ctx.book.iron_gate:
            _iron_context(p.db_path, getattr(ctx.book, "norm_stroke", None))

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        out = self._run_page_alt(ctx, page)
        self._alt_noref(ctx, page, out[ADMIT_STEP_ACTIVE])
        table_hold_pass(ctx, page, out[ADMIT_STEP_ACTIVE])         # 表格格（col≥1000000）一律不放行；正文页无此列号，逐字节不变
        self._final_gate(ctx, page, out[ADMIT_STEP_ACTIVE])
        self._prior_admit(ctx, page, out[ADMIT_STEP_ACTIVE])
        _xp: SeedAdmitParams = ctx.params_for(self)  # type: ignore[assignment]
        exclusion_page_pass(ctx, page, out[ADMIT_STEP_ACTIVE], _xp.exclusions)
        _recount(ctx, page, out[ADMIT_STEP_ACTIVE])
        # P3a-2（2026-11-28）收尾直接写送审原因与选形来源：只读本页产物、不改放行（见 char_decide_reasons 模块头）
        from .char_decide_reasons import stamp_page
        try:
            stamp_page(ctx, page, out[ADMIT_STEP_ACTIVE], glyph_db=str(ctx.params_for(self).db_path))   # 与放行用同一个字形库
        except Exception as e:      # noqa: BLE001 —— 写不出原因不拦放行；留 None，manager 回退反推
            ctx.log(f"seed_admit p{page}: pending_reason 没写出（{type(e).__name__}: {e}）")
        # 书仓可选覆写钩子（零开关）：须排在 table_hold／exclusion／final_gate／stamp_page 之后，
        # 才能看见最终 pending_reason 且绝对绕不开表格／排除／人裁／AI 否决锁定
        from .book_override import apply_book_override
        if apply_book_override(ctx, page, out[ADMIT_STEP_ACTIVE].columns):
            _recount(ctx, page, out[ADMIT_STEP_ACTIVE])
        return out

    def _prior_admit(self, ctx: RunContext, page: int, res) -> None:
        """旧放行同格同字不退审（`prior_admit`，缺省关）；见 `seed_admit_prior.py`。"""
        p = ctx.params_for(self)
        if not getattr(p, "prior_admit", ""):
            return
        from .decide import _opt
        from .seed_admit_prior import prior_admit_pass, prior_rows
        rows = prior_rows(p.prior_admit, str(ctx.book.id)).get(page)
        if not rows:
            return
        ci = _opt(ctx, "char_index", page)
        boxes = {r.id: list(r.bbox_page) for c in (getattr(ci, "columns", None) or []) for r in (c.chars or [])
                 if getattr(r, "bbox_page", None)}
        n = prior_admit_pass(res, rows, boxes, p.prior_admit_tag)
        if n:
            ctx.log(f"seed_admit p{page}: 旧放行同格同字不退审（prior_admit）放回 {n} 格")

    def _final_gate(self, ctx: RunContext, page: int, res) -> None:
        """证据计分（CV0 12-23，用户 12-22 定）：所有后处理遍之后按规则表 `admit_rules` 一次定放不放。
        一期表里全是 hold＝与现行逐格相同；`untracked` 应为 0（有就是有改动没进 trail，结果仍以实际为准）。"""
        from .admit_policy import apply_policy_page, policy_mode
        from .admit_rules import rules_for
        from .char_decide_reasons import _dump
        p = ctx.params_for(self)
        ar = dict(p.admit_rules or {})
        rules = rules_for(ar)
        sig_ctx = self._score_risks(ctx, page, res, p)
        recs = [r for col in (res.columns or []) for r in (col.chars or [])]
        n = _score.final_gate(recs, rules, identity=_score.all_hold(rules))
        untracked = int(n.get("untracked", 0))
        res.trail_untracked = untracked
        if n:
            ctx.log(f"seed_admit p{page}: 证据计分 {dict(sorted(n.items()))}")
        mode = policy_mode()
        if mode != "off":
            cstate = _dump(ctx, "cell_state", page)
            ctx_layered = sig_ctx.get("ctx_layered")
            if ctx_layered is None:
                ctx_layered = _dump(ctx, "context_layered", page)
            ctx_decide = _dump(ctx, "context_decision", page)
            if isinstance(ctx_decide, dict) and isinstance(ctx_decide.get("context_decision"), dict):
                ctx_decide = ctx_decide["context_decision"]
            pn = apply_policy_page(
                res,
                legacy_overrides=ar,
                mode=mode,
                cstate=cstate,
                gm=sig_ctx.get("gm"),
                align=sig_ctx.get("align"),
                ctx=ctx_layered,
                ctx_decide=ctx_decide,
                origins=sig_ctx.get("origins"),
                ocr=_dump(ctx, "glyph_ocr", page),
                rare=_dump(ctx, "rare_candidates", page),
                keben_counts=sig_ctx.get("counts"),
                untracked=untracked,
                pair_contracts=_pair_contracts(getattr(p, "pair_clf_contract", "")),
            )
            if pn.get("policy_untracked"):
                ctx.log(f"seed_admit p{page}: ⚠ compat 模式发现 untracked={pn['policy_untracked']}")
            if pn.get("policy_disagree") or pn.get("policy_changed"):
                ctx.log(f"seed_admit p{page}: 策略引擎({mode}) {dict(sorted(pn.items()))}")

    def _score_risks(self, ctx: RunContext, page: int, res, p) -> dict:
        """证据计分二期的风险标记（`admit_risks`）：在收尾一次定之前跑，降级记进 trail，规则表管放不放。"""
        from .admit_risks import ref_only_form_pass
        from .char_decide_reasons import _align_for_seed, _dump, _origins_for
        align = _align_for_seed(getattr(res, "alt_cols", None), _dump(ctx, "align_ref", page)) or {}
        gm = _dump(ctx, "glyph_match", page) or {}
        mids = {i for col in gm.get("columns", []) for c in col.get("chars", [])
                for i in (c.get("matched_id"), c.get("cand_id"), (c.get("cand_ids") or [None])[0]) if i}
        origins = _origins_for(str(p.db_path), mids) if mids else {}
        ar = dict(p.admit_rules or {})
        from .seed_admit_pick import _keben_counts, _trusted_keben_counts
        counts = _keben_counts(str(p.db_path)) if p.db_path else None
        kw = {"no_level": str(ar.get("ref_only_form.no_level", "hold")),
              "source": str(ar.get("ref_only_form.source", "probe")),
              "counts": counts,
              "counts_trusted": _trusted_keben_counts(str(p.db_path)) if p.db_path else None}
        if ar.get("ref_only_form.gap_weights") is not None:
            kw["weights"] = tuple((float(a), float(b)) for a, b in ar["ref_only_form.gap_weights"])
        if ar.get("ref_only_form.min_weight") is not None:
            kw["min_weight"] = float(ar["ref_only_form.min_weight"])
        n = _score.traced("ref_only_form", ref_only_form_pass)(res, align, gm, origins, **kw)
        if n:
            ctx.log(f"seed_admit p{page}: 整理本不能单独证明字形（ref_only_form）{n} 格送审")
        from .admit_risks import pair_opposite_pass
        k = _score.traced("pair_clf_opposite", pair_opposite_pass)(res, align, gm)
        if k:
            ctx.log(f"seed_admit p{page}: 3b 与整理本同指一形、放行字相反（pair_clf_opposite）{k} 格送审")
        if p.pair_clf_oppose:
            from .admit_risks import pair_clf_oppose_pass
            q = _score.traced("pair_clf_oppose", pair_clf_oppose_pass)(res, gm)
            if q:
                ctx.log(f"seed_admit p{page}: 3b 终判档反对放行字（pair_clf_oppose）{q} 格送审")
        if p.no_exemplar or p.no_exemplar_absent_cov:
            from .admit_risks import no_exemplar_pass
            e = _score.traced("no_exemplar", no_exemplar_pass)(
                res, gm, counts if p.no_exemplar else None,
                absent_cov=p.no_exemplar_absent_cov)
            if e:
                ctx.log(f"seed_admit p{page}: 放行字本书无刻例、库首位是另一字（no_exemplar）{e} 格送审")
        ctx_layered = None
        if p.ctx_oppose:
            from .admit_risks import ctx_oppose_pass
            ctx_layered = _dump(ctx, "context_layered", page)
            o = _score.traced("ctx_oppose", ctx_oppose_pass)(res, gm, ctx_layered)
            if o:
                ctx.log(f"seed_admit p{page}: 上下文强烈反对放行字、字形打平（ctx_oppose）{o} 格送审")
        if p.tie_pairs:
            from .admit_risks import tie_pair_pass
            m = _score.traced("lib_tie_pair", tie_pair_pass)(res, align, gm, p.tie_pairs)
            if m:
                ctx.log(f"seed_admit p{page}: 本书异体对两形平局（lib_tie_pair）{m} 格送审")
        # 纯 probe（只记不拦）：AI 钉入口检查 C4 与第二证据缺失，仅写 evidence.probe_ai_pin，不改放行/字/通道/doubts
        from .admit_risks import probe_ai_pin
        ap = probe_ai_pin(res, align, gm)
        if ap:
            ctx.log(f"seed_admit p{page}: ai_pin probe 命中 {ap} 格（只记不拦）")
        return {"align": align, "gm": gm, "origins": origins, "counts": counts, "ctx_layered": ctx_layered}

    def _alt_noref(self, ctx: RunContext, page: int, res) -> None:
        """备选列无对位字闸（`alt_noref_hold`，缺省开）：选定备选列里不看整理本的通道放的、备选对位在这一格没有字的格退回待审。"""
        if not ctx.params_for(self).alt_noref_hold:
            return
        from ..products.alt_id import alt_cols_map
        amap = alt_cols_map(getattr(res, "alt_cols", None))
        if not amap:
            return
        from ..products.alt_view import AltView, alt_override
        try:
            with alt_override(ctx.book.id, page, frozenset(amap), amap):
                ref = AltView(ctx).product("align_ref", page)
        except Exception:            # noqa: BLE001 — 读不到备选对位当没有，不挡收尾
            return
        alt_noref_pass(ctx, page, res, ref)

    def _run_page_alt(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        # row_segment `alt_cut`：align_ref 挑中备选切法的列，这一页读 Step3/4/5a 一律读备选那份、
        # 字块换备选键，5b/6 丢掉这些列（见 `products.alt_view`）。没换列就原样，产物逐字节不变。
        from ..products.alt_view import AltView, alt_override
        try:
            cand = list(getattr(ctx.product("align_ref", page), "alt_cand", None) or ())
        except Exception:                      # noqa: BLE001 —— 没有 align_ref 就没有候选
            cand = []
        pk = ctx.params_for(self).alt_pick_k
        more_cand: dict[str, list[int]] = {}        # a2 起每份的候选列（`alt_pick_k` 开着才读，`align_ref.alt_more`）
        if pk > 0:
            try:
                for aid, mo in (getattr(ctx.product("align_ref", page), "alt_more", None) or {}).items():
                    if aid[1:].isdigit() and 2 <= int(aid[1:]) <= pk and mo.cand:
                        more_cand[aid] = list(mo.cand)
            except Exception:                  # noqa: BLE001
                more_cand = {}
        from .seed_admit_altcut import stroke_more_cols
        # 笔画归属的备选排在本列别的备选后面（a2 起）时，不用另开 `alt_pick_k`／`alt_pick_swap`：只看它那几列，挑中就真换
        stroke_more = stroke_more_cols(_opt_product(ctx, "cells", page), _opt_product(ctx, "align_ref", page),
                                       more_cand if pk > 0 and ctx.params_for(self).alt_pick_swap else {})
        for aid, cs in stroke_more.items():
            more_cand[aid] = sorted({*more_cand.get(aid, ()), *cs})
        if cand or more_cand:
            # alt_slot_guard：备选列格号与主切法同一物理位置错位的列不挑（整列 id 会错一格）。一列多份备选按 (列, alt_id) 分开认
            from .seed_admit_altcut import shifted_alt_cols
            try:
                pcells = ctx.product("cells", page)
            except Exception:                  # noqa: BLE001
                pcells = None
            for aid in ["a1", *more_cand]:
                cur = cand if aid == "a1" else more_cand[aid]
                try:
                    bad = shifted_alt_cols(pcells, set(cur), alt_id=aid) if cur else set()
                except Exception:              # noqa: BLE001
                    bad = set()
                if bad:
                    ctx.log(f"seed_admit p{page}: alt_slot_guard 备选格号错位的列不挑 {sorted(bad)}" + ("" if aid == "a1" else f"（{aid}）"))
                    cur = [c for c in cur if c not in bad]
                if aid == "a1":
                    cand = cur
                else:
                    more_cand[aid] = cur
            more_cand = {a: c for a, c in more_cand.items() if c}
        if not cand and not more_cand:
            av = AltView(ctx)
            token = _ALT_SCOPE.set((ctx.book.id, av))
            try:
                # 这一页本步用哪几列备选（align_ref 已定的列；没有就空）钉住，让步内读人裁绑定（feedback.bindings.page_state →
                # alt_cols_of）按**这个**算 cells_sha，不去读磁盘上一轮 char_decide／align_ref 的 alt_cols（CV3 12-02，脉经 2:37:1:3：
                # 上一轮留下的备选列让步内 sha 与账不一致，同一事件步内步外绑定不同；见 doc/参考/跨板块接口.md）。
                # 没有旧产物或旧产物的列与 align_ref 一致时（主流情形）结果不变。
                cols = av.alt_cols(page)
                with alt_override(ctx.book.id, page, cols):
                    return self._run_page(av if cols else ctx, page)
            finally:
                _ALT_SCOPE.reset(token)
        # align_ref `alt_select="admit"`：准入两遍——主切法一遍、候选列全换成备选一遍，逐列比后定列
        # （A22 11-04 评审：只跑两遍，不一列一遍；别的列一律主切法，定列后不重算）。
        p_ref = ctx.params_for(self).p_ref_admit
        _pp = ctx.params_for(self)
        inh = _pp.alt_inherit_iou if _pp.alt_inherit_rare else None

        unadoptable: set[int] = set()      # 排除失效名单对不上的备选列：试算不停页，但这些列不换

        def _run_cols(cols, no_p_ref: bool, inherit=None, alt_id=None):
            av = AltView(ctx, inherit_rare=inherit)
            token = _ALT_SCOPE.set((ctx.book.id, av))
            tok_p = _NO_P_REF.set(no_p_ref)
            tok_d = ALT_HOLD_DEFER.set(bool(cols))
            tok_u = _LIFT_UNADOPTABLE.set(unadoptable if cols else None)
            try:
                with alt_override(ctx.book.id, page, cols, alt_id):
                    return self._run_page(av if cols else ctx, page)[ADMIT_STEP_ACTIVE]
            finally:
                _LIFT_UNADOPTABLE.reset(tok_u)
                ALT_HOLD_DEFER.reset(tok_d)
                _NO_P_REF.reset(tok_p)
                _ALT_SCOPE.reset(token)

        def _two_runs(no_p_ref: bool):
            return [_run_cols(cols, no_p_ref) for cols in (frozenset(), frozenset(cand))]
        main, alt = _two_runs(False)
        # 开 p_ref 时选列用不跑 p_ref 的两遍（见 `_NO_P_REF`），结果仍取跑了 p_ref 的两遍
        sel_main, sel_alt = _two_runs(True) if p_ref else (main, alt)
        with alt_override(ctx.book.id, page, frozenset(cand)):
            ref_alt = AltView(ctx).product("align_ref", page)
            chars_alt = AltView(ctx).product("char_index", page)
            gm_main, gm_alt = _opt_product(ctx, "glyph_match", page), _opt_product(AltView(ctx), "glyph_match", page)
        pick_kw = dict(require_matched=ctx.params_for(self).alt_require_matched,
                       backed_gain=ctx.params_for(self).alt_backed_gain,
                       note_region=ctx.params_for(self).alt_note_region,
                       skip_held=True)
        from .seed_admit_altcut import keep_unmoved, model_alt_cols, stroke_alt_cols, stroke_ref_cols
        _cells = _opt_product(ctx, "cells", page)
        _trace: list = []
        chosen = _pick_alt_cols(cand, sel_main, sel_alt, ctx.product("align_ref", page), ref_alt,
                                _opt_product(ctx, "char_index", page), chars_alt, trace=_trace,
                                model_cols=model_alt_cols(_cells), stroke_cols=stroke_alt_cols(_cells), stroke_refs=stroke_ref_cols(_cells), libs=(gm_main, gm_alt), **pick_kw)
        # 只写日志、不进产物：每个候选列的结局与主遍／备选遍待审数（同代码同输入两遍结果不同时，先看这一行）
        ctx.log(f"seed_admit p{page}: alt_cut 选列明细（列,结局,主遍待审,备选遍待审） {_trace}")
        extra: list[int] = []
        alt_i = None
        if inh is not None:
            # alt_inherit_rare：第三遍＝备选那遍读主切法同号格的 5-b。只**加**换列，不动原来会换的列；
            # 加的列要求框重合的同号格两遍放行字一致（切在邻字笔画上的备选不换，如 18:1:14 在→任）
            from ..products.alt_inherit import inherited_ids
            try:
                same_ids = inherited_ids(ctx.product("cells", page), ctx.product("glyph_match", page), inh)
            except Exception:                  # noqa: BLE001
                same_ids = set()
            alt_i = _run_cols(frozenset(cand), False, inh)
            sel_alt_i = _run_cols(frozenset(cand), True, inh) if p_ref else alt_i
            chosen_i = _pick_alt_cols(cand, sel_main, sel_alt_i, ctx.product("align_ref", page), ref_alt,
                                      _opt_product(ctx, "char_index", page), chars_alt,
                                      same_ids=same_ids or None, model_cols=model_alt_cols(_cells), stroke_cols=stroke_alt_cols(_cells), stroke_refs=stroke_ref_cols(_cells), libs=(gm_main, gm_alt), **pick_kw)
            extra = [c for c in chosen_i if c not in chosen]
            if extra and not same_ids:
                extra = []                     # 算不出框重合就不加（护栏要有同号格框才成立）
        # 一列多份备选（`alt_pick_k`）：a2 起每份各跑一遍（选列用的不跑 p_ref 那遍与结果那遍），过 `_pick_alt_cols` 同一套门槛，
        # 每列在 a1 与过门槛的各份里取待审最少者。`alt_pick_swap` 关＝影子：只记 `alt_shadow`，换列仍按 a1（与只有一份备选逐字节相同）。
        final_map: dict[int, str] = {c: "a1" for c in chosen}
        shadow: dict[int, str] = {}
        alts_by_id = {"a1": alt}
        if more_cand:
            ref_main = ctx.product("align_ref", page)
            cm = _opt_product(ctx, "char_index", page)
            options: dict[int, list] = {c: [("a1", sel_alt, ref_alt)] for c in chosen}
            libs_by_id: dict[str, object] = {"a1": gm_alt}
            for aid, cand_x in sorted(more_cand.items()):
                alt_x = _run_cols(frozenset(cand_x), False, alt_id=aid)
                sel_x = _run_cols(frozenset(cand_x), True, alt_id=aid) if p_ref else alt_x
                with alt_override(ctx.book.id, page, frozenset(cand_x), aid):
                    ref_x = AltView(ctx).product("align_ref", page)
                    chars_x = AltView(ctx).product("char_index", page)
                    gm_x = _opt_product(AltView(ctx), "glyph_match", page)
                _trace_x: list = []
                got = _pick_alt_cols(cand_x, sel_main, sel_x, ref_main, ref_x, cm, chars_x, trace=_trace_x,
                                     model_cols=model_alt_cols(_cells, aid), stroke_cols=stroke_alt_cols(_cells, aid), stroke_refs=stroke_ref_cols(_cells, aid), libs=(gm_main, gm_x), **pick_kw)
                ctx.log(f"seed_admit p{page}: alt_cut 选列明细 {aid}（列,结局,主遍待审,备选遍待审） {_trace_x}")
                alts_by_id[aid] = alt_x
                libs_by_id[aid] = gm_x
                for c in got:
                    options.setdefault(c, []).append((aid, sel_x, ref_x))
            from .seed_admit_altcut import best_alt_per_col
            best = best_alt_per_col(
                options, main, ref_main, skip_held=True,
                libs_by_id=libs_by_id,
                cells=_cells,
                col_ref_lens=getattr(ref_main, "col_ref_len", None) or None,
            )
            if _pp.alt_pick_swap:
                final_map = best
            else:
                final_map.update({c: a for c, a in best.items() if c in stroke_more.get(a, ())})
                shadow = {c: a for c, a in best.items() if final_map.get(c) != a}
        if unadoptable & (set(chosen) | set(extra) | set(final_map)):
            ctx.log(f"seed_admit p{page}: 排除失效名单在备选切法里对不上 u 的列不换 {sorted(unadoptable)}，留主切法")
            chosen = [c for c in chosen if c not in unadoptable]
            extra = [c for c in extra if c not in unadoptable]
            final_map = {c: a for c, a in final_map.items() if c not in unadoptable}
        if chosen or extra or final_map:
            ctx.log(f"seed_admit p{page}: alt_cut 候选 {cand} → 换 {chosen}" + (f"，继承 5-b 加换 {extra}" if extra else "")
                    + (f"；多份备选{'挑中' if _pp.alt_pick_swap or stroke_more else '影子'} { {c: a for c, a in sorted(best.items())} }" if more_cand else ""))
        if more_cand and (_pp.alt_pick_swap or any(a != "a1" for a in final_map.values())):
            res = _merge_admit(main, alts_by_id, final_map)
        else:
            res = _merge_admit(main, alt, chosen)
        if extra := [c for c in extra if final_map.get(c, "a1") == "a1"]:
            others = {c: a for c, a in final_map.items() if a != "a1"}
            res = _merge_admit(res, alt_i, extra)
            res.alt_cols = {**{c: "a1" for c in sorted({*chosen, *extra})}, **others} if others else sorted(set(chosen) | set(extra))
        if shadow:
            res.alt_shadow = shadow
        if res.alt_cols:
            # 选定备选列后再按备选框的质量拦截降审（选列时没压，见 ALT_HOLD_DEFER）；没开 cut_gate.quality_hold_alt 就没有 alt_quality，此处 0
            from ..products.alt_id import alt_cols_map
            s_cols = {c: m[c] for c, a in alt_cols_map(res.alt_cols).items() if c in (m := stroke_alt_cols(_cells, a))}
            s_refs = {c: m[c] for c, a in alt_cols_map(res.alt_cols).items() if c in s_cols and c in (m := stroke_ref_cols(_cells, a))}
            d_ku = keep_unmoved(res, main, s_cols, s_refs)
            res.n_auto += d_ku
            res.n_review -= d_ku
            d_ah = alt_hold_pass(ctx, page, res, alt_cols_map(res.alt_cols), True)
            res.n_auto -= d_ah
            res.n_review += d_ah
            if m_cols := {c for c, a in alt_cols_map(res.alt_cols).items() if c in model_alt_cols(_cells, a)}:
                from .seed_admit_altcut import swap_alt_cols
                with alt_override(ctx.book.id, page, frozenset(m_cols), {c: alt_cols_map(res.alt_cols)[c] for c in m_cols}):
                    gm_sel, ci_alt = (_opt_product(AltView(ctx), k, page) for k in ("glyph_match", "char_index"))
                d_mr = model_ref_only_pass(ctx, page, res, m_cols, gm_sel, main, _opt_product(ctx, "char_index", page), ci_alt,
                                           str(ctx.params_for(self).db_path), stroke_cols=s_cols,
                                           inherit_cols={c for c, a in alt_cols_map(res.alt_cols).items() if c in swap_alt_cols(_cells, a)})
                res.n_auto -= d_mr
                res.n_review += d_mr
                d_mk, n_back = model_marks_pass(ctx, page, res, m_cols, main, _opt_product(ctx, "char_index", page), ci_alt)
                res.n_auto -= d_mk
                res.n_review += d_mk + n_back
                res.n_excluded -= n_back
        return {ADMIT_STEP_ACTIVE: res}

    def _run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        from ..clustering.note_lexicon import load_lexicon, match_segment
        from ..utils.jiazhu_order import segments as jz_segments
        from ..utils.jiazhu_order import sort_by_reading
        (_ex_records, ai_veto, evict_rv, excluded, excluded_note, human_lost,
         human_nochar, human_shapes, human_skip, human_texts, ledger,
         p, seed_cells, vmap) = prepare_verdicts(ctx, page, self=self)
        (_aref, always, amap, apx_ids, apx_only,
         coord_cache, coord_conflict, cstate, dmap, imap,
         iron_cp_tie, iron_ctx, iron_ex_missing, iron_ns, iron_scale,
         match, mmap, mmap_raw, n_auto, n_excluded,
         n_review, n_seed, occ, omap, os_claims,
         out, page_last_id, patch_missing, rtop, soft_patch) = prepare_tables(ctx, page, p)
        env = CellEnv(
            _aref=_aref,
            _ex_records=_ex_records,
            always=always,
            amap=amap,
            apx_ids=apx_ids,
            apx_only=apx_only,
            coord_cache=coord_cache,
            coord_conflict=coord_conflict,
            ctx=ctx,
            dmap=dmap,
            excluded=excluded,
            excluded_note=excluded_note,
            human_nochar=human_nochar,
            human_shapes=human_shapes,
            human_texts=human_texts,
            imap=imap,
            iron_cp_tie=iron_cp_tie,
            iron_ctx=iron_ctx,
            iron_ex_missing=iron_ex_missing,
            iron_ns=iron_ns,
            iron_scale=iron_scale,
            ledger=ledger,
            mmap=mmap,
            occ=occ,
            omap=omap,
            os_claims=os_claims,
            p=p,
            page=page,
            page_last_id=page_last_id,
            patch_missing=patch_missing,
            seed_cells=seed_cells,
            soft_patch=soft_patch,
            vmap=vmap,
        )
        for cc in match.columns:
            if not cc.ok:
                out.append(ColumnAdmit(col=cc.col, ok=False, error=cc.error))
                continue
            recs: list[AdmitRec] = []
            # ── 版本注闭集通道（段级预扫，2026-09-06）─────────────────
            # 夹注小字库里样本极少（16,019 例里 59 个），逐字认必然卡在
            # cov 0.93~0.99 的灰带上落人审。但版本注是闭集（78 个短语），
            # 整段一起认反而稳。段级判据见 clustering/note_lexicon 模块头，
            # 三条硬约束（格数相等 / 相似度 / 唯一最佳）缺一不可。
            # 这里只产出「这一格该读什么」的建议，**写不写库仍走下面的
            # 逐格通道**——短语给的是读法，字形还要过账本的组内定形。
            note_char: dict[str, str] = {}
            note_sim: dict[str, float] = {}
            jz = [r for r in cc.chars if r.sub]
            if jz:
                lex = load_lexicon(p.note_lexicon or None)
                for seg in jz_segments((r.slot, r.sub) for r in jz):
                    sset = set(seg)
                    rs = sort_by_reading([r for r in jz if r.slot in sset])
                    cands: list[set[str]] = []
                    for r in rs:
                        cs = {c for c, _v in r.candidates[:5]}
                        oo = omap.get(r.id)
                        if oo:
                            cs |= {c for c, _v in oo.topk[:5]}
                        dd0 = dmap.get(r.id)
                        if dd0 and dd0.char:
                            cs.add(dd0.char)
                        cands.append(cs)
                    hit = match_segment(cands, lex, min_sim=p.note_min_sim,
                                        semantic=vmap.semantic)
                    if hit:
                        phrase, sim = hit
                        for r, ch in zip(rs, phrase):
                            note_char[r.id] = ch
                            note_sim[r.id] = sim
            for r in cc.chars:
                n_auto, n_review, n_excluded, n_seed = admit_cell(env, cc, r, recs, note_char, n_auto, n_review, n_excluded, n_seed)
            out.append(ColumnAdmit(col=cc.col, ok=True, chars=recs))
        # —— 后处理遍的次序（W5，GUJI-49；改次序＝改产物，别动）——
        #   0 group_flow（字组统一流程，升／降，缺省关）→ 1 rare_ref（升）→ 3 shadow_veto（降）→
        #   4 seal_blank_flip（降）→ 5 _review_lanes_pass（升）→ 5b rare_ref_coord（升）→ （6 rare_cp_ctx_review 已于 2026-10-18 删除）→
        #   （8 oversplit hint、9 runt_cell_review 已于 2026-10-23 删除）→ 9b symbol_review（降）→ 10 human_unbound（降，人裁绑丢闸，放最后）。（shadow_promote 已于 W2 删除；_resolve_ji_yi_si、
        #   ry_group、rr_clf、m7 各遍已于 2026-10-18 并进 group_flow 删除，编号留空不改）
        #   「降」的遍在置空 channel 前调 `_demote()`，把放行时的 channel 与遍名写进 `evidence.demoted_from`；
        #   主循环内就地置空（放行记录生成之前）的不记。
        # 字组统一流程（group_flow）紧接主循环：组内格先按组判，免得 rare_ref 等补放遍把整理本字
        # 放进来（vol04 A/B：rare_ref 把刻作 𫎇 的格放成整理本的 蒙）
        # `handling_read`（B1 后半，缺省关）：按 4d 产物里的 handling 快照选证据（`HandlingGate`）；关＝不建、各遍原样调
        gate = HandlingGate.read(ctx, page)
        _score.mark_base(out)          # 证据计分：主循环给的状态是起点，之后各遍的变化记进 evidence.trail
        n_auto, n_review = group_flow_phase(ctx, page, p,
                                            amap=amap, coord_cache=coord_cache, dmap=dmap,
                                            gate=gate, mmap=mmap, n_auto=n_auto,
                                            n_review=n_review, out=out, patch_missing=patch_missing)
        n_auto, n_review = lanes_phase(ctx, page, p,
                                       amap=amap, coord_cache=coord_cache, cstate=cstate,
                                       dmap=dmap, mmap=mmap, mmap_raw=mmap_raw,
                                       n_auto=n_auto, n_review=n_review, out=out,
                                       rtop=rtop, vmap=vmap)
        n_auto, n_code_fix, n_code_mismatch, n_review = checks_phase(ctx, page, p,
                                                                     _aref=_aref, amap=amap, coord_cache=coord_cache,
                                                                     gate=gate, human_lost=human_lost, human_shapes=human_shapes,
                                                                     mmap=mmap, mmap_raw=mmap_raw, n_auto=n_auto,
                                                                     n_review=n_review, out=out, patch_missing=patch_missing,
                                                                     vmap=vmap)
        return holds_phase(ctx, page, p,
                           amap=amap, coord_cache=coord_cache, cstate=cstate,
                           evict_rv=evict_rv, human_skip=human_skip, ai_veto=ai_veto, dmap=dmap, mmap=mmap,
                           mmap_raw=mmap_raw, n_auto=n_auto, n_code_fix=n_code_fix,
                           n_code_mismatch=n_code_mismatch, n_excluded=n_excluded, n_review=n_review,
                           os_claims=os_claims, out=out, patch_missing=patch_missing)


@functools.lru_cache(maxsize=4)
def _pair_contracts_cached(path: str, mtime: float) -> dict:
    from ..groups.pair_clf_contract import load_contract
    return dict(load_contract(path))


def _pair_contracts(path: str):
    """`pair_clf_contract` 开着时：读分类器模型里的契约（`th.nested`），→ {对键: PairContract}（含不合格的对，原因进证据）；关着→None。"""
    if not path:
        return None
    import os
    return _pair_contracts_cached(path, os.stat(path).st_mtime)


def _recount(ctx: RunContext, page: int, res: "PageAdmit") -> None:
    """页头 n_auto／n_review 按本页各格最终放行结果重算（CV0 12-13）。

    各后处理遍各自返回净增数、页头逐遍加减，有一遍多报就会错位（汉书 28 p56、29 p36／p43：
    3a 裁定放行 vis_ruling 的页 n_review 少 1、n_auto 多 1，总数不变）。格的 admit 才是真值：
    n_auto＝放行格数，n_review＝未放行且不在排除名单（doubts 含 excluded）的格数。n_excluded 不动。"""
    recs = [r for col in (res.columns or []) for r in (col.chars or [])]
    auto = sum(1 for r in recs if r.admit)
    review = sum(1 for r in recs if not r.admit and "excluded" not in (r.doubts or []))
    res.n_seed = sum(1 for r in recs if r.admit and r.provenance == "seed")
    if (auto, review) != (res.n_auto, res.n_review):
        ctx.log(f"seed_admit p{page}: 页头计数按各格重算 n_auto {res.n_auto}→{auto}、n_review {res.n_review}→{review}")
        res.n_auto, res.n_review = auto, review
