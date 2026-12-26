"""声明式切分原型画像 `seg_profile`（Phase 2，纯数据与纯函数）。

把四类古籍书型的切分编排（主切器、校验器、备选提供者顺序、备选上限、二遍精修器）声明化，
供候选池（`CandidatePool`）与后续编排器查询；**不**向 `RowSegmentParams` 增加开关，
**不** import `steps` / `impl`（不进任何 Step 的 `code_deps`，改它不动指纹）。
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

#: 四类声明式书型原型的默认每列备选上限（a1..a3）
DEFAULT_MAX_ALTS: int = 3

#: 四类原型名（顺序即展示顺序）
SEG_PROFILE_NAMES: tuple[str, ...] = (
    "wenyuange_ms",
    "irregular_keben",
    "regular_keben",
    "no_ref_book",
)


@dataclass(frozen=True)
class SegProfile:
    """单个书型原型的声明式切分画像。"""

    name: str
    primary: str
    checkers: tuple[str, ...]
    providers: tuple[str, ...]
    max_alts: int = DEFAULT_MAX_ALTS
    pass2_refiner: str | None = None
    description: str = ""


#: 四类原型定义
SEG_PROFILES: dict[str, SegProfile] = {
    "wenyuange_ms": SegProfile(
        name="wenyuange_ms",
        primary="row_segment_prior",
        checkers=("row_segment_gate", "cut_gate", "align_ref"),
        providers=("model", "dzg_runs", "noprior", "nojz", "stroke_moves"),
        max_alts=DEFAULT_MAX_ALTS,
        pass2_refiner="stroke_moves",
        description="文渊阁写本：字距随手、多夹注，有逐列参校与版式先验",
    ),
    "irregular_keben": SegProfile(
        name="irregular_keben",
        primary="row_segment_free",
        checkers=("row_segment_gate", "cut_gate", "align_ref"),
        providers=("model", "dzg_runs", "nojz", "noprior", "table", "stroke_moves"),
        max_alts=DEFAULT_MAX_ALTS,
        pass2_refiner="stroke_moves",
        description="不规则刻本／夹注密集／自由版式或抄本",
    ),
    "regular_keben": SegProfile(
        name="regular_keben",
        primary="row_segment_grid",
        checkers=("row_segment_gate", "cut_gate", "align_ref"),
        providers=("model", "noprior", "table", "stroke_moves"),
        max_alts=DEFAULT_MAX_ALTS,
        pass2_refiner=None,
        description="规则刻本／殿本／现代排印：等距格网优先",
    ),
    "no_ref_book": SegProfile(
        name="no_ref_book",
        primary="row_segment_geometry",
        checkers=("row_segment_gate", "cut_gate"),
        providers=("model", "nojz", "table", "stroke_moves"),
        max_alts=DEFAULT_MAX_ALTS,
        pass2_refiner=None,
        description="无参校本／无逐列参照的古籍：纯几何主切，无参校先验",
    ),
}

#: 模型与备选提供者的能力参考常量（只读参考表，不触发模型加载）
MODEL_CAPABILITIES: dict[str, dict[str, Any]] = {
    "model": {
        "kind": "column_model",
        "supports_jiazhu": True,
        "needs_ref": False,
        "outputs": "cells",
        "priority": 100,
    },
    "col_net": {
        "kind": "column_model",
        "supports_jiazhu": True,
        "needs_ref": False,
        "outputs": "cells",
        "priority": 100,
    },
    "yolo_alt_cells": {
        "kind": "box_detector",
        "supports_jiazhu": True,
        "needs_ref": False,
        "outputs": "cells",
        "priority": 90,
    },
    "unet_cut_judge": {
        "kind": "cut_judge",
        "supports_jiazhu": False,
        "needs_ref": False,
        "outputs": "cut_score",
        "priority": 30,
    },
    "dzg_runs": {
        "kind": "algo_provider",
        "supports_jiazhu": True,
        "needs_ref": True,
        "outputs": "cells",
        "priority": 70,
    },
    "noprior": {
        "kind": "algo_provider",
        "supports_jiazhu": True,
        "needs_ref": False,
        "outputs": "cells",
        "priority": 60,
    },
    "nojz": {
        "kind": "algo_provider",
        "supports_jiazhu": False,
        "needs_ref": False,
        "outputs": "cells",
        "priority": 50,
    },
    "table": {
        "kind": "table_provider",
        "supports_jiazhu": True,
        "needs_ref": False,
        "outputs": "cuts_or_cells",
        "priority": 40,
    },
    "stroke_moves": {
        "kind": "pass2_refiner",
        "supports_jiazhu": True,
        "needs_ref": False,
        "outputs": "boundary_moves",
        "priority": 10,
    },
}

#: 小写别名，便于与文档字段名保持一致
model_capabilities = MODEL_CAPABILITIES

_NO_REF_TOKENS = ("no_ref", "noref", "no-ref", "无参校", "无参照", "no_ref_book")
_WYG_TOKENS = ("wyg", "wenyuange", "shiji_wyg", "siku_ms", "文渊阁", "文淵閣")
_IRREGULAR_TOKENS = ("irregular", "irregular_keben", "free", "plain", "chaoben", "maijing", "yilin", "zengguang")


def _extract_attr(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _is_no_ref_profile(ref_profile: Any) -> bool:
    if ref_profile is None:
        return False
    if isinstance(ref_profile, str):
        return ref_profile.strip().lower() == "none"
    if isinstance(ref_profile, Mapping):
        return str(ref_profile.get("default") or "").strip().lower() == "none"
    declared = getattr(ref_profile, "declared", False)
    default = getattr(ref_profile, "default", None)
    return bool(declared and str(default or "").strip().lower() == "none")


def _collect_tokens(book_cfg_or_groups: Any) -> list[str]:
    tokens: list[str] = []
    if isinstance(book_cfg_or_groups, str):
        tokens.append(book_cfg_or_groups)
    elif isinstance(book_cfg_or_groups, Sequence) and not isinstance(book_cfg_or_groups, (bytes, bytearray)):
        tokens.extend(str(x) for x in book_cfg_or_groups if x)
    elif book_cfg_or_groups is not None:
        for key in ("group", "groups", "seg_impl", "seg_set", "layout", "edition", "pipeline", "id"):
            val = _extract_attr(book_cfg_or_groups, key)
            if isinstance(val, str) and val:
                tokens.append(val)
            elif isinstance(val, Sequence) and not isinstance(val, (bytes, bytearray)):
                tokens.extend(str(x) for x in val if x)
    return [t.strip().lower() for t in tokens if t and str(t).strip()]


def _has_token(tokens: Sequence[str], needles: Sequence[str]) -> bool:
    return any(n in t for t in tokens for n in needles)


def resolve_seg_profile(book_cfg_or_groups: Any) -> SegProfile:
    """将册配置对象、配置字典、原型/组名字符串或组名列表解析为四类 `SegProfile` 之一。

    解析优先级：
    1. 显式 `seg_profile`（字段值或直接传入的原型名）；
    2. 无参校声明（`reference_profile` 为 `none` 或组名含 `no_ref`）；
    3. 文渊阁写本特征（`seg_impl` / 组名 / `edition` 命中）；
    4. 不规则刻本／自由版式／抄本特征（`layout` in `free`/`plain` 或 `seg_set` / 组名命中）；
    5. 其余回退为 `regular_keben`。
    """
    if isinstance(book_cfg_or_groups, SegProfile):
        return book_cfg_or_groups

    if isinstance(book_cfg_or_groups, str):
        key = book_cfg_or_groups.strip()
        if key in SEG_PROFILES:
            return SEG_PROFILES[key]

    explicit = _extract_attr(book_cfg_or_groups, "seg_profile")
    if isinstance(explicit, SegProfile):
        return explicit
    if isinstance(explicit, str) and explicit.strip():
        key = explicit.strip()
        if key not in SEG_PROFILES:
            raise ValueError(
                f"seg_profile {key!r} 不认识，可选 {list(SEG_PROFILE_NAMES)}"
            )
        return SEG_PROFILES[key]

    ref_profile = _extract_attr(book_cfg_or_groups, "reference_profile")
    tokens = _collect_tokens(book_cfg_or_groups)

    if _is_no_ref_profile(ref_profile) or _has_token(tokens, _NO_REF_TOKENS):
        return SEG_PROFILES["no_ref_book"]

    edition = str(_extract_attr(book_cfg_or_groups, "edition") or "").strip().lower()
    if _has_token(tokens, _WYG_TOKENS) or edition in ("manuscript", "ms", "写本", "抄本_文渊阁"):
        return SEG_PROFILES["wenyuange_ms"]

    layout = str(_extract_attr(book_cfg_or_groups, "layout") or "").strip().lower()
    seg_set = str(_extract_attr(book_cfg_or_groups, "seg_set") or "").strip().lower()
    if (
        layout in ("free", "plain")
        or seg_set in ("zengguang_youxue", "chaoben")
        or _has_token(tokens, _IRREGULAR_TOKENS)
    ):
        return SEG_PROFILES["irregular_keben"]

    return SEG_PROFILES["regular_keben"]
