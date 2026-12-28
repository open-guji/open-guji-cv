"""性质驱动识字配置层 `read_properties`（CV3，纯数据与纯函数）。

镜像 `core/seg_properties.py` 的契约：让书／组配置声明书级正交识字性质（载体形态、
有无避讳缺笔字形、是否字典类），由代码统一展开成第三步基线参数；**显式 `params` 永远优先**。

设计约束：
- 仅依赖 `core` 内部纯数据模块（懒加载 `retired_params`），**不** import `steps` / `impl`，
  不进入任何 Step 的 `code_deps`（零 `code_hash` 变化）。
- 现阶段不自动改变现有各书产物（等待重放确认与书层回填）；供审计脚本与新配置接入使用。
- 映射依据：`doc/3-识字/开关性质化方案.md` 与 `ai-team/domain/CV/CV3/开关清理-1223/书属性与页属性-识字要用的.md`。
"""
from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PropertyDef:
    """单个书级声明式识字性质的定义。"""

    name: str
    default: Any
    allowed: tuple[Any, ...]
    description: str
    bundles: dict[Any, dict[str, dict[str, Any]]]


#: 3 项正交识字书属性的权威定义与展开顺序。
#: 顺序保证：`carrier` → `taboo_strokes` → `is_dictionary`。
BOOK_PROPERTIES: dict[str, PropertyDef] = {
    "carrier": PropertyDef(
        name="carrier",
        default="keben",
        allowed=("keben", "manuscript"),
        description="载体形态：刻本（keben，缺省）／抄本写本（manuscript，如文渊阁抄本）",
        bundles={
            "keben": {},
            "manuscript": {
                "glyph_match": {
                    "guard_pairs": ["司可", "奔弃", "市帀", "睢雎"],
                },
            },
        },
    ),
    "taboo_strokes": PropertyDef(
        name="taboo_strokes",
        default=False,
        allowed=(False, True),
        description="库内是否有避讳缺笔字形：False（缺省）／True（开 open_set 库外反证）",
        bundles={
            False: {},
            True: {
                "glyph_match": {
                    "open_set": {"enforce": True, "lead": 0.03},
                },
            },
        },
    ),
    "is_dictionary": PropertyDef(
        name="is_dictionary",
        default=False,
        allowed=(False, True),
        description="是否字典类书籍（生僻字多、整理本仅 text 级精度，如康熙字典）：True 开 3f glyph_ocr 与 ocr_fuse",
        bundles={
            False: {},
            True: {
                "glyph_ocr": {"enabled": True},
                "glyph_candidate": {"ocr_fuse": 0.01},
            },
        },
    ),
}

PROPERTY_NAMES: tuple[str, ...] = tuple(BOOK_PROPERTIES.keys())


def _matches_exact(value: Any, allowed: tuple[Any, ...]) -> bool:
    """严格区分 `bool` 与 `int`（避免 `True == 1`、`False == 0` 误匹配）。"""
    return any(type(value) is type(a) and value == a for a in allowed)


def load_read_properties(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """校验并规范化配置里的 `read_properties` 字典；空／None 返回 `{}`。"""
    if not raw:
        return {}
    if not isinstance(raw, Mapping):
        raise ValueError(f"read_properties 须为映射，拿到 {type(raw).__name__}")
    out: dict[str, Any] = {}
    for k, v in raw.items():
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        pdef = BOOK_PROPERTIES.get(k)
        if pdef is None:
            raise ValueError(f"未知 read_properties 键：{k!r}（合法：{list(PROPERTY_NAMES)}）")
        if not _matches_exact(v, pdef.allowed):
            raise ValueError(f"read_properties.{k} 非法取值 {v!r}（合法：{list(pdef.allowed)}）")
        out[k] = v
    return out


def _filter_retired_params(params: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """剔除已退役键，保持与 `core/retired_params.py` 同步。"""
    from .retired_params import RETIRED
    out: dict[str, dict[str, Any]] = {}
    for sid, kv in params.items():
        kept = {k: v for k, v in kv.items() if f"{sid}.{k}" not in RETIRED}
        if kept:
            out[sid] = kept
    return out


def expand_read_properties(props: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    """按 `PROPERTY_NAMES` 顺序将书级识字性质展开成 `{step_id: {param: value}}`。"""
    norm = load_read_properties(props)
    out: dict[str, dict[str, Any]] = {}
    for name in PROPERTY_NAMES:
        val = norm.get(name, BOOK_PROPERTIES[name].default)
        bundle = BOOK_PROPERTIES[name].bundles.get(val) or {}
        for sid, kv in bundle.items():
            dst = out.setdefault(sid, {})
            for pk, pv in kv.items():
                dst[pk] = copy.deepcopy(pv)
    return _filter_retired_params(out)


def merge_into_params(
    params: Mapping[str, Any] | None,
    props: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """将性质展开的基线垫在显式 `params` 底下；显式 `params` 永远优先。"""
    base = expand_read_properties(props)
    if not base:
        return dict(params or {})
    merged: dict[str, Any] = {sid: dict(kv) for sid, kv in base.items()}
    for sid, kv in (params or {}).items():
        if isinstance(kv, Mapping) and isinstance(merged.get(sid), dict):
            merged[sid] = {**merged[sid], **dict(kv)}
        else:
            merged[sid] = copy.deepcopy(kv)
    return merged


def diff_explicit_vs_properties(
    explicit: Mapping[str, Any] | None,
    props: Mapping[str, Any] | None,
) -> dict[str, list[tuple[str, str, Any]]]:
    """比较显式 `params` 与性质展开值，供迁移审计使用。"""
    base = expand_read_properties(props)
    redundant: list[tuple[str, str, Any]] = []
    overridden: list[tuple[str, str, Any]] = []
    property_only: list[tuple[str, str, Any]] = []
    exp = explicit or {}
    for sid, kv in base.items():
        ekv = exp.get(sid) if isinstance(exp.get(sid), Mapping) else {}
        for pk, pv in kv.items():
            if pk not in ekv:
                property_only.append((sid, pk, pv))
            elif ekv[pk] == pv:
                redundant.append((sid, pk, pv))
            else:
                overridden.append((sid, pk, ekv[pk]))
    return {"redundant": redundant, "overridden": overridden, "property_only": property_only}
