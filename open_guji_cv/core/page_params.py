"""按页参数（页级配置按页进指纹，CV0 2026-12-22）。

册配置里「点名某几页」的参数（`page_kinds` 翻来的 `table_pages`／`cover_pages`…、`vline_overrides`、
`expected_cols_pages`、`table_cols`…）原先整张表进本步 `params_hash`：改一页，这一步全册指纹都变、整册过期
（史記 10:96、10:97 补 page_kinds，三国志卷题叶，SJ／CV2 12-22）。

这里登记「`run_page(p)` 只读第 p 页那一项」的字段。登记了的字段：

- **指纹里的参数哈希**（`fp_params_hash`）按「这些字段都是空」算——字段值重置成缺省，再照常 dump
  （缺省时 dump 不出键的照样不出、出空值的照样出空值），所以**没写这些字段的册，指纹逐位不变**；
- **按页加键 `pages`**（`page_token`）：只放本页命中的值（页号表 → `true`，`{页: 值}` → 本页的值）；
  本页一个都没命中就不写键。于是改了某几页，只有这几页（进出名单的页）过期。
- `params_hash`（记进 manifest、`stale_reason` 点名字段、manager 核对用）**不变**，仍是整表；
  `self_hash`（格级复用、冻结包）也不变：整表一变，格级复用照旧全册关掉——保守，不会把错的格复用过来。

**过渡**（旧产物不因口径切换整册过期）：旧条目的指纹是「整表进参数哈希、没有 `pages` 键」算的。
`Engine` 判新鲜时两种口径都认（`legacy_fingerprint`），旧口径相符的照算新鲜，跑批遇到时就地改写成新口径
（`guji-cv fp migrate` 一次改全册）。旧口径要求「整表和当时一样」，配置已经改过的，cv 自己判不了
（不知道当时的表）——`migrate` 报出来，由 manager 按条目的 `db_rev` 取回当时配置再判（`legacy_params`）。

**拿不准的不登记**（照旧整表进指纹）。逐项结论见 `doc/参考/按页参数.md`；守卫 `tests/core/test_page_params.py`。

本模块在 core，只放数据与纯函数，不 import steps。不在任何 Step 的 `code_deps` 里（改这里的登记表会变指纹，
要按改指纹的规矩发版）。
"""
from __future__ import annotations

import json

from pydantic import BaseModel

#: Step id → {字段: 形状}。形状 `pages`＝页号表（整数或 "3-9" 区间串），`by_page`＝`{页: 值}`。
#: 只登 `run_page(p)` 只读本页那一项、且值为空时与没写一样的字段（审查表见 doc/参考/按页参数.md）。
PAGE_PARAMS: dict[str, dict[str, str]] = {
    "border_detect": {"col_kind_pages": "by_page", "vline_overrides": "by_page",
                      "expected_cols_pages": "by_page", "column_grid_pages": "pages"},
    "border_detect_gate": {"body_pages": "pages", "table_pages": "pages", "cover_pages": "pages",
                           "juanti_pages": "pages", "guanxian_pages": "pages",
                           "table_grid_cross_band_pages": "pages", "table_cols": "by_page",
                           "expected_cols_pages": "by_page"},
    "column_geometry": {"expected_cols_pages": "by_page", "table_cols": "by_page",
                        "period_prior_pages": "pages"},
    "column_gate": {"expected_cols_pages": "by_page", "table_cols": "by_page",
                    "period_prior_pages": "pages"},
    "column_warp": {"seal_keep": "by_page"},
    "cut_gate": {"expected_cols_pages": "by_page", "table_cols": "by_page"},
    "row_segment": {"roster_pages": "pages", "roster_cols": "by_page", "layout_off_pages": "pages"},
    "seal_detect": {"overrides": "by_page"},
}


def fields_of(step_id: str) -> dict[str, str]:
    return PAGE_PARAMS.get(step_id) or {}


def _nonempty(v) -> bool:
    return bool(v)


def has_page_values(step_id: str, params: BaseModel | None) -> bool:
    """本步登记的按页字段里有没有非空的（都空＝新旧口径逐位相同，不用算旧口径）。"""
    if params is None:
        return False
    return any(_nonempty(getattr(params, f, None)) for f in fields_of(step_id))


def core_params(step_id: str, params: BaseModel) -> BaseModel:
    """按页字段重置成缺省值的副本（不校验；dump 时各参数类自己的「空就不出键」照常生效）。"""
    fs = fields_of(step_id)
    upd = {}
    for f in fs:
        if f in type(params).model_fields and _nonempty(getattr(params, f, None)):
            fi = type(params).model_fields[f]
            upd[f] = fi.get_default(call_default_factory=True)
    return params.model_copy(update=upd) if upd else params


def _page_in(raw, page: int) -> bool:
    from .book import _expand_pages
    try:
        return page in set(_expand_pages(list(raw)))
    except Exception:  # noqa: BLE001 —— 写坏的页号表：交给 run_page 报错，这里当命中（宁可过期）
        return True


def _by_page(raw: dict, page: int):
    for k, v in (raw or {}).items():
        try:
            if int(k) == page:
                return v
        except (TypeError, ValueError):
            continue
    return None


def page_values(step_id: str, params: BaseModel | None, page: int) -> dict:
    """本页命中的按页字段值 `{字段: 值}`（页号表命中记 True）；没命中的不列。"""
    out: dict = {}
    if params is None:
        return out
    for f, shape in fields_of(step_id).items():
        v = getattr(params, f, None)
        if not _nonempty(v):
            continue
        if shape == "pages":
            if _page_in(v, page):
                out[f] = True
        else:
            pv = _by_page(v, page)
            if pv is not None:
                out[f] = pv
    return out


def page_token(step_id: str, params: BaseModel | None, page: int, extra: dict | None = None) -> str | None:
    """进指纹的按页键 `pages` 的值（稳定 JSON）；本页一个都没命中返回 None（不写键）。"""
    vals = page_values(step_id, params, page)
    if extra:
        vals.update(extra)
    if not vals:
        return None
    return json.dumps(vals, sort_keys=True, ensure_ascii=False, default=str)
