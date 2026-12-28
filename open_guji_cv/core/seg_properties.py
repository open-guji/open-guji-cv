"""性质驱动切分配置层 `seg_properties`（纯数据与纯函数）。

目标：让册／书／组配置只声明书级正交性质（原有 7 项：版本、版本档位、版式节奏、
版框层数、底图墨源、有无抬头、字头是否带框；Stage 1-A 扩展 11 项：内框拟合、
射影二值化、界行保护、夹注规则族、格位表模式、放行闸策略、补纸线、职名页档位、
切界网络、备选格尺度、周期先验适用页型），由代码统一展开成各步的基线参数；
**显式 `params` 永远优先**。

同时导出 `SHARED_LAYOUT_*` 纯常量块（`column_geometry`／`cut_gate` 共享的 4 项布局字段）
与 `FIELD_GROUPS`（CV2 7 步全部 182 个存活字段的互斥分类）。

设计约束：
- 仅依赖 `core` 内部纯数据模块（`page_kinds`、`seg_profile`、懒加载 `retired_params`），
  **不** import `steps` / `impl`，不进入任何 Step 的 `code_deps`（零 `code_hash` 变化）。
- 1,340 册普查来源：`ai-team/domain/CV/A22/开关清理-1223/属性映射表.md` 与 `底表-全字段.tsv`。
- 缺省／空 `seg_properties` 时对现有册配置与指纹零影响。
"""
from __future__ import annotations

import copy
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .page_kinds import COL_KINDS, KIND_PARAM
from .seg_profile import SEG_PROFILE_NAMES

#: 自由版式（字貫／幼學 25 册）在 `cell_shrink` 上需要显式关闭的 12 项缺省开开关。
#: 注：`impl/free/defaults.yaml` 另列 `end_frame_refit: false`，该项本身缺省即 `False`；
#: `char_decide.occluded_gate: false` 属识字放行闸，不在此切分属性内。
_FREE_CELL_SHRINK_OFF: dict[str, bool] = {
    "seal_flag": False,
    "frame_guard": False,
    "jiazhu_end_halves": False,
    "jiazhu_strip_rules": False,
    "jiazhu_keep_residue": False,
    "jiazhu_tail_whole": False,
    "jiazhu_empty_half": False,
    "frame_line_grow": False,
    "inner_frame_cut": False,
    "inner_frame_profile": False,
    "partition_head_keep": False,
    "scratch_empty": False,
}


@dataclass(frozen=True)
class PropertyDef:
    """单个书级声明式切分性质的定义。"""

    name: str
    default: Any
    allowed: tuple[Any, ...]
    description: str
    bundles: dict[Any, dict[str, dict[str, Any]]]


#: 6 项正交性质（含 `edition` 附带的 `edition_tier` 档位）的权威定义与展开顺序。
#: 顺序保证：`edition` → `edition_tier` → `rhythm` → `frame_layers` → `ink_source`
#: → `has_raised_head` → `headed_frame`（后者覆盖前者同字段，如 `rhythm: regular` 可覆写
#: `edition: manuscript` 带出的 `row_pitch: free`）。
BOOK_PROPERTIES: dict[str, PropertyDef] = {
    "edition": PropertyDef(
        name="edition",
        default="keben",
        allowed=("keben", "manuscript", "modern"),
        description="版本类型：刻本（keben，缺省）／抄本写本（manuscript，文渊阁 840 册）／现代排印（modern）",
        bundles={
            "keben": {},
            "manuscript": {
                "row_segment": {
                    "row_pitch": "free",
                    "layout_slots_grow": True,
                    "layout_gap_cols_empty": True,
                    "snap_cut": 0.4,
                    "cut_gap_guard": 0.08,
                    "cut_free_seam": 0.35,
                    "cut_gap_keep_glyph": True,
                    "cut_white_row": 0.35,
                    "cut_glyph_line": 0.35,
                    "alt_cut": True,
                },
                "cell_shrink": {
                    "frame_line_max_off": 0.35,
                    "inner_frame_keep_cross": True,
                },
                "column_band": {
                    "tight_rule_band": True,
                },
            },
            "modern": {},
        },
    ),
    "edition_tier": PropertyDef(
        name="edition_tier",
        default="base",
        allowed=("base", "strict"),
        description="版本规则档位：base（840 册 @11 基线，缺省）／strict（@26 103 册追加项）",
        bundles={
            "base": {},
            "strict": {
                "row_segment": {
                    "cover_tpl_dp": True,
                    "jiazhu_pair_wide_aspect": 1.5,
                },
                "cell_shrink": {
                    "inner_frame_clip_pad": True,
                },
                "cut_gate": {
                    "quality_hold_ring_min": 1.0,
                    "seal_no_hold": True,
                },
            },
        },
    ),
    "rhythm": PropertyDef(
        name="rhythm",
        default="regular",
        allowed=("regular", "irregular", "free"),
        description="行内字排列节奏：regular（均匀刻本）／irregular（不均匀刻本，如脉经）／free（自由版式，字貫/幼學 25 册）",
        bundles={
            "regular": {
                "row_segment": {"row_pitch": "uniform"},
            },
            "irregular": {
                "row_segment": {"alt_nojz": True},
            },
            "free": {
                "cell_shrink": dict(_FREE_CELL_SHRINK_OFF),
            },
        },
    ),
    "frame_layers": PropertyDef(
        name="frame_layers",
        default=1,
        allowed=(1, 2),
        description="版框层数：1（单层，缺省）／2（双层版框殿本 99 册）",
        bundles={
            1: {},
            2: {
                "row_segment": {
                    "jiazhu_net": "",
                    "grid_end_regrow": 0,
                    "layout_title_fit": True,
                },
                "cell_shrink": {
                    "ink_blob_empty": False,
                },
                "cut_gate": {
                    "end_ink_rows": 0,
                },
                "column_warp": {
                    "ruled_warp": True,
                },
            },
        },
    ),
    "ink_source": PropertyDef(
        name="ink_source",
        default="clean",
        allowed=("clean", "halftone"),
        description="图源底图：clean（干净底图，缺省）／halftone（网点底图全唐文 188 册）",
        bundles={
            "clean": {},
            "halftone": {
                # 注：CellShrinkParams 把 False 与 None 都校验成 None（关），
                # 但 book_config.merge() 会把 params 里的 null 当作「删键回落缺省（开）」，
                # 因此这里必须展开为 False，保证合层与 Pydantic 校验两边都正确关闭。
                "cell_shrink": {
                    "ink_trim": False,
                    "speck_clean": {},
                },
                "cut_gate": {
                    "foreign_hold_nb": 0.3,
                },
            },
        },
    ),
    "has_raised_head": PropertyDef(
        name="has_raised_head",
        default=True,
        allowed=(True, False),
        description="是否有抬头字：True（缺省）／False（无抬头 354 册：全唐文 248、全上古 100、脉经 6）",
        bundles={
            True: {},
            False: {
                "column_geometry": {
                    "max_raised_hint": 0,
                },
            },
        },
    ),
    "headed_frame": PropertyDef(
        name="headed_frame",
        default=False,
        allowed=(False, True),
        description="字头是否带框：False（缺省）／True（字典类如康熙字典 40 册）",
        bundles={
            False: {},
            True: {
                "row_segment": {
                    "big_head": True,
                },
                "cell_shrink": {
                    "bracket_vline_cut": True,
                    "frame_strip": {},
                },
                "column_band": {
                    "first_valley": True,
                },
            },
        },
    ),
    # ── Stage 1-A：以下 11 项均为严格基于底表/group/book_defaults 实测簇的正交性质 ──
    # 所有取值组合彼此零键重叠、且与上方 7 项零键重叠，默认取值展开均为空 dict（100% 向后兼容）。
    "frame_style": PropertyDef(
        name="frame_style",
        default="standard",
        allowed=("standard", "inner_only", "inner_cross_stop", "inner_local", "dianben_legacy"),
        description="内框拟合模式（底表-全字段.tsv）：standard（缺省）／inner_only（文渊阁 840+殿本 94=934 册）／inner_cross_stop（文渊阁七史 237 册）／inner_local（全唐文 248 册）／dianben_legacy（殿本早期 5 册，含 cut_judge=unet）",
        bundles={
            "standard": {},
            "inner_only": {
                "cell_shrink": {
                    "inner_frame_only": True,
                },
            },
            "inner_cross_stop": {
                "cell_shrink": {
                    "inner_frame_only": True,
                    "inner_frame_cross_stop": True,
                },
            },
            "inner_local": {
                "cell_shrink": {
                    "inner_frame_local": True,
                },
            },
            "dianben_legacy": {
                "cell_shrink": {
                    "inner_frame_fit2": False,
                    "inner_frame_snap": False,
                },
                "row_segment": {
                    "cut_judge": "unet",
                },
            },
        },
    ),
    "warp_style": PropertyDef(
        name="warp_style",
        default="default",
        allowed=("default", "wyg_top1", "maijing_expand", "kangxi_rebin", "dianben_nodet"),
        description="列图射影与二值化（底表-全字段.tsv & v28.yaml）：default（缺省）／wyg_top1（三史+史記 145 册）／maijing_expand（脈經 6 册）／kangxi_rebin（康熙字典 40 册）／dianben_nodet（殿本早期 5 册）",
        bundles={
            "default": {},
            "wyg_top1": {
                "column_warp": {
                    "top_layers": 1,
                },
            },
            "maijing_expand": {
                "column_warp": {
                    "edge_expand": 0.03,
                    "edge_expand_min": 0.012,
                },
            },
            "kangxi_rebin": {
                "column_warp": {
                    "rebinarize": True,
                },
            },
            "dianben_nodet": {
                "column_warp": {
                    "det_warp": False,
                },
            },
        },
    ),
    "band_guard": PropertyDef(
        name="band_guard",
        default="default",
        allowed=("default", "dianben_solid", "quanshanggu_inner"),
        description="界行笔画保护（底表-全字段.tsv）：default（缺省）／dianben_solid（殿本总目 99 册 stroke_guard_rows=0.5）／quanshanggu_inner（全上古 24 册 stroke_guard_inner_ink=0.1）",
        bundles={
            "default": {},
            "dianben_solid": {
                "column_band": {
                    "stroke_guard_rows": 0.5,
                },
            },
            "quanshanggu_inner": {
                "column_band": {
                    "stroke_guard_inner_ink": 0.1,
                },
            },
        },
    ),
    "jiazhu_style": PropertyDef(
        name="jiazhu_style",
        default="standard",
        allowed=("standard", "qtw", "qtw_halftone", "maijing_dense", "no_pair_check"),
        description="夹注规则族（底表-全字段.tsv & 属性映射表.md）：standard（缺省）／qtw（全唐文 248 册）／qtw_halftone（全唐文 188 册 001–060、121–248）／maijing_dense（脈經 5–6 册密排小注）／no_pair_check（史記 42+全上古 24=66 册）",
        bundles={
            "standard": {},
            "qtw": {
                "row_segment": {
                    "jiazhu_single_head": True,
                    "jiazhu_half_a": True,
                },
            },
            "qtw_halftone": {
                "row_segment": {
                    "jiazhu_single_head": True,
                    "jiazhu_half_a": True,
                    "jiazhu_edge_trim": 0.15,
                },
            },
            "maijing_dense": {
                "row_segment": {
                    "jiazhu_single_head": True,
                    "jiazhu_span_t": 0.82,
                    "jiazhu_dense_rows": True,
                    "nested_pair_gate": 0.5,
                    "nested_note_split": True,
                },
            },
            "no_pair_check": {
                "row_segment": {
                    "jiazhu_pair_check": False,
                },
            },
        },
    ),
    "layout_prior_mode": PropertyDef(
        name="layout_prior_mode",
        default="standard",
        allowed=(
            "standard",
            "pins",
            "strict",
            "qtw_lenient",
            "quanshanggu_loose",
            "dianben_body",
            "wyg_runs_spec",
        ),
        description="格位表与页级映射模式（底表-全字段.tsv & v28.yaml）：standard（缺省）／pins（三史+史記 135 册）／strict（全唐文 105+殿本 49=154 册）／qtw_lenient（全唐文 188–248 册）／quanshanggu_loose（全上古 24–100 册）／dianben_body（殿本 99 册）／wyg_runs_spec（wenyuange@28）",
        bundles={
            "standard": {},
            "pins": {
                "row_segment": {
                    "page_map": "pins",
                    "page_map_pins": "page_pins.jsonl",
                },
            },
            "strict": {
                "row_segment": {
                    "page_map": "strict",
                },
            },
            "qtw_lenient": {
                "row_segment": {
                    "layout_tail_empty": False,
                    "page_map_expect": False,
                    "layout_off_always": True,
                    "layout_off_tol": 1,
                    "body_slots_tol": 1.0,
                    "frame_edge_near": 0.3,
                },
            },
            "quanshanggu_loose": {
                "row_segment": {
                    "frame_edge_near": 0.35,
                    "body_slots_tol": -100,
                    "head_frag_fold": 0.3,
                },
            },
            "dianben_body": {
                "row_segment": {
                    "cut_blob_settle": 0,
                },
            },
            "wyg_runs_spec": {
                "row_segment": {
                    "use_dzg_runs_spec": True,
                },
            },
        },
    ),
    "gate_profile": PropertyDef(
        name="gate_profile",
        default="default",
        allowed=("default", "score_only", "hold_08", "dianben", "qtw_batch"),
        description="切分放行闸策略（底表-全字段.tsv & v28.yaml）：default（缺省 0.9）／score_only（759 册只打分）／hold_08（三史+史記 145 册 0.8）／dianben（殿本 99 册关内收豁免）／qtw_batch（全唐文 061–120 批 60 册）",
        bundles={
            "default": {},
            "score_only": {
                "cut_gate": {
                    "quality_hold_cell": 0,
                    "seam_mask": True,
                    "cell_quality": "cellq_v2",
                },
            },
            "hold_08": {
                "cut_gate": {
                    "quality_hold_cell": 0.8,
                    "seam_mask": True,
                    "seam_band_erase": True,
                    "cell_quality": "cellq_v2",
                },
            },
            "dianben": {
                "cut_gate": {
                    "cut_inward_gap_exempt": False,
                    "cut_inward_gap_blob": False,
                },
            },
            "qtw_batch": {
                "cut_gate": {
                    "tall_cell_ratio": 1.25,
                    "split_pair_ratio": 0.6,
                    "side_clip_min": 0.3,
                },
            },
        },
    ),
    "has_patch_line": PropertyDef(
        name="has_patch_line",
        default=False,
        allowed=(False, True),
        description="是否开启补纸线擦除 patch_line_erase（v28.yaml 三史 103 册：前漢書 53、後漢書 32、三國志 18）",
        bundles={
            False: {},
            True: {
                "cell_shrink": {
                    "patch_line_erase": {},
                },
            },
        },
    ),
    "roster_profile": PropertyDef(
        name="roster_profile",
        default="default",
        allowed=("default", "shiji", "maijing_refine", "hanshu_em", "sanguozhi_em"),
        description="职名页参数档（底表-全字段.tsv & 988g3f0wsu/config/book_defaults.yaml）：default（缺省）／shiji（史記 42 册）／maijing_refine（脈經 6+全唐文/殿本/史記各 1=9 册）／hanshu_em（前漢書 41 册）／sanguozhi_em（三國志 14 册）",
        bundles={
            "default": {},
            "shiji": {
                "row_segment": {
                    "roster_seal_despeckle": 6,
                    "roster_seal_trim_extra": 4,
                    "roster_top_dash": True,
                    "roster_title_dp": True,
                },
            },
            "maijing_refine": {
                "row_segment": {
                    "roster_glyph_refine": True,
                },
            },
            "hanshu_em": {
                "row_segment": {
                    "roster_em": 135,
                },
            },
            "sanguozhi_em": {
                "row_segment": {
                    "roster_em": 118,
                },
            },
        },
    ),
    "boundary_net_profile": PropertyDef(
        name="boundary_net_profile",
        default="none",
        allowed=("none", "shiji_v1", "maijing_v1"),
        description="切界网络档位（底表-全字段.tsv & 988g3f0wsu/config/book_defaults.yaml）：none（缺省）／shiji_v1（史記 42 册）／maijing_v1（脈經 5 册）",
        bundles={
            "none": {},
            "shiji_v1": {
                "row_segment": {
                    "boundary_net": "boundary_net_shiji_v1",
                    "boundary_net_p": 0.05,
                    "boundary_net_swap": 2,
                },
            },
            "maijing_v1": {
                "row_segment": {
                    "boundary_net": "boundary_net_shiji_v1",
                },
            },
        },
    ),
    "alt_cells_mode": PropertyDef(
        name="alt_cells_mode",
        default="default",
        allowed=("default", "maijing"),
        description="备选格与判官尺度（底表-全字段.tsv）：default（缺省）／maijing（脈經 6 册基础配置：cut_judge_scale=0.7、adopt_rel=0.15、alt_cells_first=True）",
        bundles={
            "default": {},
            "maijing": {
                "row_segment": {
                    "cut_judge_scale": 0.7,
                    "adopt_rel": 0.15,
                    "alt_cells_first": True,
                },
            },
        },
    ),
    "period_policy": PropertyDef(
        name="period_policy",
        default="all",
        allowed=("all", "body_only"),
        description="周期先验回拉适用页型（底表-全字段.tsv）：all（缺省全页）／body_only（前漢書 53 册基础配置：period_prior_tol_kinds=['body']）",
        bundles={
            "all": {},
            "body_only": {
                "column_geometry": {
                    "period_prior_tol_kinds": ["body"],
                },
            },
        },
    ),
}

#: 权威属性名元组（原有 6 项正交性质 + `edition_tier` + Stage 1-A 新增 11 项正交性质）
PROPERTY_NAMES: tuple[str, ...] = tuple(BOOK_PROPERTIES)

#: 逻辑上的原有 6 组正交属性（供文档与报表向后兼容核对）
CORE_PROPERTY_GROUPS: tuple[str, ...] = (
    "edition",
    "rhythm",
    "frame_layers",
    "ink_source",
    "has_raised_head",
    "headed_frame",
)

#: `column_geometry` 与 `cut_gate` 共享的 4 项版式布局字段（纯元数据常量，不改任何 Step）。
SHARED_LAYOUT_STEPS: tuple[str, ...] = ("column_geometry", "cut_gate")
SHARED_LAYOUT_FIELDS: tuple[str, ...] = (
    "expected_cols",
    "expected_cols_pages",
    "count_mode",
    "table_cols",
)
SHARED_LAYOUT_PARAM_PAIRS: tuple[tuple[str, str], ...] = tuple(
    sorted((sid, name) for name in SHARED_LAYOUT_FIELDS for sid in SHARED_LAYOUT_STEPS)
)

#: 由 `BOOK_PROPERTIES` 展开覆盖的全部 `(step_id, param_name)`（去重排序，100/182）
_PROPERTY_COVERED_PAIRS: tuple[tuple[str, str], ...] = tuple(
    sorted(
        {
            (sid, k)
            for pdef in BOOK_PROPERTIES.values()
            for bundle in pdef.bundles.values()
            for sid, kv in bundle.items()
            for k in kv
        }
    )
)

#: CV2 7 步全部 182 个存活字段的互斥分类（用于覆盖率审计与收敛追踪，零 steps 导入）。
FIELD_GROUPS: dict[str, tuple[tuple[str, str], ...]] = {
    "properties": _PROPERTY_COVERED_PAIRS,
    "shared_layout": SHARED_LAYOUT_PARAM_PAIRS,
    "page_declarations": (
        ("column_end", "strip_layers"),
        ("column_geometry", "chars_per_line"),
        ("column_geometry", "juanshou_pages"),
        ("column_geometry", "period_hold"),
        ("column_geometry", "period_hold_tol"),
        ("column_geometry", "period_prior_pages"),
        ("row_segment", "layout_off_pages"),
        ("row_segment", "n_body_slots"),
        ("row_segment", "n_raised"),
        ("row_segment", "roster_cols"),
        ("row_segment", "roster_pages"),
        ("row_segment", "roster_title_anchor"),
    ),
    "plumbing": (
        ("row_segment", "alt_cuts"),
        ("row_segment", "alt_cuts_fingerprint"),
        ("row_segment", "col_slots"),
        ("row_segment", "col_slots_fingerprint"),
        ("row_segment", "col_slots_version"),
        ("row_segment", "judge_fingerprint"),
        ("row_segment", "layout_fingerprint"),
        ("row_segment", "layout_prior"),
        ("row_segment", "manual_cells_fingerprint"),
        ("row_segment", "manual_nogeom"),
        ("row_segment", "manual_repage"),
        ("row_segment", "mem_gb"),
        ("row_segment", "page_map_fingerprint"),
        ("row_segment", "page_map_overrides"),
        ("row_segment", "page_map_ref"),
        ("row_segment", "page_map_ref_file"),
        ("row_segment", "roster_glyph_db"),
        ("row_segment", "roster_glyph_fingerprint"),
        ("row_segment", "roster_ref_corpus"),
        ("row_segment", "roster_ref_fingerprint"),
        ("row_segment", "roster_ref_pins"),
    ),
    "core_knobs": (
        ("cell_shrink", "end_dash_row"),
        ("cell_shrink", "end_rule_trim"),
        ("cell_shrink", "frame_detect"),
        ("cell_shrink", "ink_marks"),
        ("cell_shrink", "inner_frame_cross_max_w"),
        ("cell_shrink", "manual_ink_fit"),
        ("cell_shrink", "side_rule_trim"),
        ("column_band", "inner_bar_span"),
        ("column_band", "side_cut"),
        ("column_band", "side_cut_keep_blobs"),
        ("column_band", "stroke_guard"),
        ("column_band", "stroke_guard_narrow"),
        ("column_band", "stroke_guard_narrow_reach"),
        ("column_geometry", "col_kind_relax"),
        ("column_geometry", "fishtail_relative"),
        ("column_warp", "edge_expand_flat_bar"),
        ("cut_gate", "cut_inward_max_px"),
        ("cut_gate", "foreign_ink"),
        ("cut_gate", "height_dev_hi"),
        ("cut_gate", "height_dev_lo"),
        ("cut_gate", "ink_threshold"),
        ("cut_gate", "quality_calib"),
        ("cut_gate", "quality_col_flag"),
        ("cut_gate", "quality_flag_min"),
        ("cut_gate", "quality_hold_col_min"),
        ("cut_gate", "quality_hold_col_n"),
        ("cut_gate", "side_clip_cells"),
        ("cut_gate", "tier"),
        ("row_segment", "blank_column_grid"),
        ("row_segment", "col_varpitch"),
        ("row_segment", "cut_repair"),
        ("row_segment", "end_cell_fix"),
        ("row_segment", "jiazhu_cut_cost"),
        ("row_segment", "no_table_raise_guard"),
        ("row_segment", "period_frame_check"),
        ("row_segment", "roster_grid_slots"),
        ("row_segment", "roster_seal_despeckle_near"),
        ("row_segment", "short_cell_veto"),
        ("row_segment", "straddle_merge"),
        ("row_segment", "stroke_moves"),
        ("row_segment", "tall_cell_veto"),
    ),
}


@dataclass(frozen=True)
class PageKindBehavior:
    """单个 `page_kinds` 键（整页型或按列型）的单一真相行为描述。"""

    kind: str
    scope: str                   # "page" | "col"
    target: tuple[str, str]      # (step_id, param_name)，与 core/page_kinds.py 一致
    role: str
    layout_assumption: str
    behavior: tuple[str, ...]
    exempt_period_prior: bool = False
    auto_roster_anchor: bool = False


#: `PAGE_KIND_BEHAVIORS` — 覆盖 `core/page_kinds.py` 的全部 13 个键（10 个整页型 + 3 个按列型）。
PAGE_KIND_BEHAVIORS: dict[str, PageKindBehavior] = {
    "body": PageKindBehavior(
        kind="body",
        scope="page",
        target=KIND_PARAM["body"],
        role="强制正文页",
        layout_assumption="页型自动判定误伤的正文页，具备正文版框与字列",
        behavior=("覆盖 border_detect_gate 判型为正文", "按书级正文切分链处理"),
    ),
    "table": PageKindBehavior(
        kind="table",
        scope="page",
        target=KIND_PARAM["table"],
        role="表格页",
        layout_assumption="整页为多栏表格，不满足正文等距列假设",
        behavior=("整页跳过正文切字与对位", "页型记 table"),
    ),
    "cover": PageKindBehavior(
        kind="cover",
        scope="page",
        target=KIND_PARAM["cover"],
        role="书衣／封面页",
        layout_assumption="封面或题签页，无正文版框与字列",
        behavior=("整页跳过正文切字与对位", "页型记 cover，网站出占位"),
    ),
    "roster": PageKindBehavior(
        kind="roster",
        scope="page",
        target=KIND_PARAM["roster"],
        role="职名页",
        layout_assumption="官衔／校勘职名页，字数与字距不规则，不强制正文格网",
        behavior=(
            "走独立职名页分支（row_segment.roster_pages）",
            "不强制正文等距格网",
            "可由书名自动派生 row_segment.roster_title_anchor",
            "豁免 period_prior 回拉",
        ),
        exempt_period_prior=True,
        auto_roster_anchor=True,
    ),
    "no_ref": PageKindBehavior(
        kind="no_ref",
        scope="page",
        target=KIND_PARAM["no_ref"],
        role="无参校本页",
        layout_assumption="参校本缺失本页内容（如序、牒文）",
        behavior=("照常切字与对位", "放行参数切换为 char_decide.no_ref_params"),
    ),
    "layout_off": PageKindBehavior(
        kind="layout_off",
        scope="page",
        target=KIND_PARAM["layout_off"],
        role="无格位表页",
        layout_assumption="本页实际版式与逐页格位表不符",
        behavior=("关闭格位表先验", "仅按纯几何切分（展开为升序整数列表）"),
    ),
    "juanshou": PageKindBehavior(
        kind="juanshou",
        scope="page",
        target=KIND_PARAM["juanshou"],
        role="卷首题名页",
        layout_assumption="含大字卷题、撰人官衔与正文混排，字格周期偏离正文",
        behavior=("切法同正文", "period_prior_tol_kinds 开启时豁免 period_prior 回拉"),
        exempt_period_prior=True,
    ),
    "column_grid": PageKindBehavior(
        kind="column_grid",
        scope="page",
        target=KIND_PARAM["column_grid"],
        role="列网格页",
        layout_assumption="本页存在等距细界行（如殿本个别页）",
        behavior=("第一步启用列网格模式逐槽验线", "列距先验仍取 border_detect.grid_col_pitch"),
    ),
    "juanti": PageKindBehavior(
        kind="juanti",
        scope="page",
        target=KIND_PARAM["juanti"],
        role="卷题页",
        layout_assumption="有版框但仅 1–2 列有字",
        behavior=("按正文出字，不被空页闸跳过", "可与 roster 同页，与 cover/table/body/guanxian 互斥"),
    ),
    "guanxian": PageKindBehavior(
        kind="guanxian",
        scope="page",
        target=KIND_PARAM["guanxian"],
        role="官衔页",
        layout_assumption="欽定四庫全書及校官衔名页，无版框",
        behavior=("按正文出字，列窗按墨带定位", "可与 roster 同页，与 cover/table/body/juanti 互斥"),
    ),
    "table_cols": PageKindBehavior(
        kind="table_cols",
        scope="col",
        target=COL_KINDS["table_cols"],
        role="半文半表列",
        layout_assumption="同一页内部分列为表格，其余列为正文",
        behavior=("点名列按表跳过", "其余列照正文切字与对位"),
    ),
    "roster_cols": PageKindBehavior(
        kind="roster_cols",
        scope="col",
        target=COL_KINDS["roster_cols"],
        role="页内职名列",
        layout_assumption="正文页内夹杂不定字数的职名／官衔列",
        behavior=(
            "点名列走职名分支（不定字数）",
            "其余列照正文切字",
            "可由书名自动派生 row_segment.roster_title_anchor",
        ),
        auto_roster_anchor=True,
    ),
    "banxin_cols": PageKindBehavior(
        kind="banxin_cols",
        scope="col",
        target=COL_KINDS["banxin_cols"],
        role="页缘版心列",
        layout_assumption="第一步未能识别的半版心或卷尾题列",
        behavior=("点名列标为 banxin 不切", "映射为 border_detect.col_kind_pages"),
    ),
}

_CN_NUM = "一二三四五六七八九十百千零〇两"
_TRAILING_JUANSHOU_RE = re.compile(r"[\s·\-_]*·\s*卷首.*$")
_TRAILING_PAREN_RE = re.compile(r"[\s·\-_]*(?:（[^（）]*）|\([^()]*\))\s*$")
_TRAILING_VOL_RE = re.compile(
    rf"(?:"
    rf"[\s·\-_]*[（(]\s*(?:第\s*[\d{_CN_NUM}]+\s*[卷冊册部篇]|卷\s*[\d{_CN_NUM}]+|vol\.?\s*\d+|v\d+)\s*[）)]"
    rf"|(?:[\s·\-_]+|[》〉」』]\s*)第\s*[\d{_CN_NUM}]+\s*[卷冊册部篇]"
    rf"|[\s·\-_》〉」』]*卷\s*[\d{_CN_NUM}]+"
    rf"|(?:[\s·\-_]+|[》〉」』]\s*)(?:vol\.?\s*\d+|v\d+)"
    rf"|[\s·\-_]+\d{{1,4}}"
    rf")\s*$",
    re.IGNORECASE,
)


def _format_allowed(allowed: tuple[Any, ...]) -> str:
    return "、".join(repr(x) for x in allowed)


def _matches_exact(value: Any, candidate: Any) -> bool:
    """严格区分 `bool` 与 `int`（避免 `True == 1`、`False == 0`）。"""
    if isinstance(value, bool) != isinstance(candidate, bool):
        return False
    return value == candidate


def _same_param_value(a: Any, b: Any) -> bool:
    """比较两个参数值是否严格一致（区分 `bool`/`int`，允许 `list`/`tuple` 互比）。"""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same_param_value(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same_param_value(a[k], b[k]) for k in a)
    return a == b


def _validate_property(name: str, value: Any) -> Any:
    pdef = BOOK_PROPERTIES[name]
    for opt in pdef.allowed:
        if _matches_exact(value, opt):
            return opt
    raise ValueError(
        f"seg_properties.{name}: 不支持的值 {value!r}；可选值为 {_format_allowed(pdef.allowed)}"
        f"（{pdef.description}）"
    )


def load_seg_properties(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """校验并规范化 `seg_properties` 字典；丢弃 `None` 与空字符串，按权威顺序输出。

    严格校验属性名与取值类型（拒绝 `bool` 混充 `int`、`int` 混充 `bool`）。
    """
    if not raw:
        return {}
    if not isinstance(raw, Mapping):
        raise ValueError(
            f"seg_properties: 必须是映射（dict），允许的键为 {'、'.join(PROPERTY_NAMES)}"
        )
    unknown = [str(k) for k in raw if str(k) not in BOOK_PROPERTIES]
    if unknown:
        raise ValueError(
            f"seg_properties: 未知属性 {'、'.join(sorted(unknown))}；"
            f"只认 {'、'.join(PROPERTY_NAMES)}"
        )
    cleaned: dict[str, Any] = {}
    for name in PROPERTY_NAMES:
        if name not in raw:
            continue
        val = raw[name]
        if val is None or (isinstance(val, str) and not val.strip()):
            continue
        if isinstance(val, str):
            val = val.strip()
        cleaned[name] = _validate_property(name, val)
    return cleaned


def derive_roster_anchor(title: str | None) -> str:
    """从书名安全派生 `row_segment.roster_title_anchor`：去书名号、空白、尾部卷册号／括号注／`·卷首`。"""
    if not title:
        return ""
    s = str(title).strip()
    if not s:
        return ""
    s = s.strip("《》〈〉「」『』").strip()
    # 连续剥离尾部 `·卷首...`、括号附注及卷册后缀，如「康熙字典 第03冊（哈佛燕京藏 v.3）」
    while s:
        nxt = _TRAILING_JUANSHOU_RE.sub("", s)
        nxt = _TRAILING_PAREN_RE.sub("", nxt)
        nxt = _TRAILING_VOL_RE.sub("", nxt).strip().strip("·-_")
        if nxt == s:
            break
        s = nxt
    return s.strip("《》〈〉「」『』").strip()


def _filter_retired_params(params: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """懒加载 `core.retired_params.RETIRED`，剔除已退役参数以免触发 `RetiredParamError`。"""
    from .retired_params import RETIRED

    if not RETIRED or not params:
        return params
    out: dict[str, dict[str, Any]] = {}
    for sid, kv in params.items():
        kept = {k: v for k, v in kv.items() if f"{sid}.{k}" not in RETIRED}
        if kept:
            out[sid] = kept
    return out


def expand_seg_properties(
    props: Mapping[str, Any] | None,
    *,
    book_title: str = "",
    has_roster: bool = False,
    auto_roster_anchor: bool = False,
    filter_retired: bool = True,
) -> dict[str, dict[str, Any]]:
    """将 `seg_properties` 展开为 `{step_id: {param: value}}` 基线参数层。

    - 若 `auto_roster_anchor=True` 且 `has_roster=True` 且 `book_title` 非空，自动填入
      `row_segment.roster_title_anchor = derive_roster_anchor(book_title)`。
      缺省 `auto_roster_anchor=False`，避免存量书迁移时平白多出 `property_only` 指纹差。
    - 若 `filter_retired=True`（缺省），懒检查 `retired_params.RETIRED` 并剔除已退役键。
    """
    norm = load_seg_properties(props)
    out: dict[str, dict[str, Any]] = {}
    for name in PROPERTY_NAMES:
        if name not in norm:
            continue
        bundle = BOOK_PROPERTIES[name].bundles[norm[name]]
        for sid, kv in bundle.items():
            dst = out.setdefault(sid, {})
            for k, v in kv.items():
                dst[k] = copy.deepcopy(v)
    if auto_roster_anchor and has_roster and book_title:
        anchor = derive_roster_anchor(book_title)
        if anchor:
            out.setdefault("row_segment", {})["roster_title_anchor"] = anchor
    if filter_retired:
        out = _filter_retired_params(out)
    return out


def merge_into_params(
    params: Mapping[str, Mapping[str, Any]] | None,
    props: Mapping[str, Any] | None,
    *,
    book_title: str = "",
    has_roster: bool = False,
    auto_roster_anchor: bool = False,
    filter_retired: bool = True,
) -> dict[str, dict[str, Any]]:
    """将 `seg_properties` 展开结果垫在显式 `params` 之下（显式 `params` 永远优先）。

    返回新字典，不修改入参；展开结果为空时原样返回 `params` 的字典拷贝（或原值）。
    """
    expanded = expand_seg_properties(
        props,
        book_title=book_title,
        has_roster=has_roster,
        auto_roster_anchor=auto_roster_anchor,
        filter_retired=filter_retired,
    )
    if not expanded:
        return dict(params) if params is not None else {}
    out: dict[str, dict[str, Any]] = {sid: copy.deepcopy(kv) for sid, kv in expanded.items()}
    for sid, kv in (params or {}).items():
        if not isinstance(kv, Mapping):
            out[sid] = copy.deepcopy(kv)  # type: ignore[assignment]
            continue
        dst = out.setdefault(sid, {})
        for k, v in kv.items():
            dst[k] = copy.deepcopy(v)
    return out


def infer_seg_profile_name(
    props: Mapping[str, Any] | None,
    *,
    has_ref: bool = True,
) -> str:
    """根据 `seg_properties` 与是否有参校本推断 `core/seg_profile.py` 原型名。"""
    if not has_ref:
        name = "no_ref_book"
    else:
        norm = load_seg_properties(props)
        if norm.get("edition") == "manuscript":
            name = "wenyuange_ms"
        elif norm.get("rhythm") in ("irregular", "free"):
            name = "irregular_keben"
        else:
            name = "regular_keben"
    if name not in SEG_PROFILE_NAMES:  # pragma: no cover - 静态防漂移
        raise RuntimeError(f"推断原型 {name!r} 不在 SEG_PROFILE_NAMES 中")
    return name


def diff_explicit_vs_properties(
    props: Mapping[str, Any] | None,
    explicit_params: Mapping[str, Mapping[str, Any]] | None,
    *,
    book_title: str = "",
    has_roster: bool = False,
    auto_roster_anchor: bool = False,
    filter_retired: bool = True,
) -> dict[str, dict[str, Any]]:
    """比较显式 `params` 与 `seg_properties` 展开值，用于零差迁移审计。

    返回：
    - `redundant`: `{ "step.param": value }`（显式值与属性展开值完全相同，可删除）
    - `overridden`: `{ "step.param": {"property": pv, "explicit": ev} }`（显式值覆盖了属性值）
    - `property_only`: `{ "step.param": pv }`（仅属性带出、显式未写）
    """
    expanded = expand_seg_properties(
        props,
        book_title=book_title,
        has_roster=has_roster,
        auto_roster_anchor=auto_roster_anchor,
        filter_retired=filter_retired,
    )
    redundant: dict[str, Any] = {}
    overridden: dict[str, dict[str, Any]] = {}
    property_only: dict[str, Any] = {}
    explicit = explicit_params or {}
    for sid, kv in expanded.items():
        ekv = explicit.get(sid) if isinstance(explicit.get(sid), Mapping) else {}
        for k, pv in kv.items():
            key = f"{sid}.{k}"
            if k not in ekv:
                property_only[key] = copy.deepcopy(pv)
            elif _same_param_value(ekv[k], pv):
                redundant[key] = copy.deepcopy(pv)
            else:
                overridden[key] = {
                    "property": copy.deepcopy(pv),
                    "explicit": copy.deepcopy(ekv[k]),
                }
    return {
        "redundant": dict(sorted(redundant.items())),
        "overridden": dict(sorted(overridden.items())),
        "property_only": dict(sorted(property_only.items())),
    }
