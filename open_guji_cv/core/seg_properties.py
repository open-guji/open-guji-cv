"""性质驱动切分配置层 `seg_properties`（纯数据与纯函数）。

目标：让册／书／组配置只声明书级正交性质（版本、版式节奏、版框层数、底图墨源、
有无抬头、字头是否带框），由代码统一展开成各步的基线参数；**显式 `params` 永远优先**。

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
}

#: 权威属性名元组（6 项正交性质 + `edition_tier` 档位）
PROPERTY_NAMES: tuple[str, ...] = tuple(BOOK_PROPERTIES)

#: 逻辑上的 6 组正交属性（供文档与报表核对）
CORE_PROPERTY_GROUPS: tuple[str, ...] = (
    "edition",
    "rhythm",
    "frame_layers",
    "ink_source",
    "has_raised_head",
    "headed_frame",
)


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
