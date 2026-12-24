"""border_detect_gate：Step1 → Step2 交接闸的裁决（numeric，页级）。

与闸2（`gate.py`）、闸3（`row_segment_gate.py`）是各自独立的产物类型——
这道闸记的是 Step1 探测本身够不够格，不是给下游传参数（闸2的 `GateColumn`
带 `content_x`/`border_top` 这类要喂给 Step3 的量，这里没有），字段不同、
不该共用一个 schema。

`admitted` 由 **block 级**判据决定：L0（页型判定为 skip 类——封面/书签/
牌记，没有正文栏格，套列窗口是无中生有）与 L1（列数不对——整页性的
问题，`column_warp` 拿不到正确的列窗口就没法往下走）；**flag 级**判据
（L2 界行 w80、L3 版框墨、L4 抬头框）写进 `flags`，不影响 `admitted`——
这几条现在都没有已验证的"超了就该整页作废"的判准，只适合先标出来供人
复核（同 `row_segment_gate.py` 的分法：block 与 flag 是这道闸自己在
`run_page` 里按判据决定的，`GateSpec.on_fail` 只是整道闸的默认处置）。

`page_type`/`policy` 来自 `clustering.page_type.classify_page_type`——只判
三种结构上分得干净的 skip 类页型（blank/cover/label），判不准时兜底
`("body", "standard")`（误跳过一页正文的代价远大于多切一页废页，见
`page_type.py` 模块头）。`custom`（edict：上諭/表文类，列数少于正文）与
`uncertain` 现在都不 block，只记录供人复核——custom 类还没有专门的窄列
处理逻辑，硬拦会把这些页堵死在 Step1 出不去；uncertain 本来就是"判不准"，
不该被当成"判定为异常"来拦。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import ProductKindSpec, RAW_TR
from ...core.step import register_kind


class BorderDetectGateManifest(BaseModel):
    page: int
    admitted: bool
    reject: list[str] = Field(default_factory=list)
    """block 级判据命中的原因；非空则 `admitted=False`。"""
    flags: list[str] = Field(default_factory=list)
    """flag 级判据命中的原因；不影响 `admitted`，下游/人按需读取。"""
    n_cols: int
    expected_cols: int
    bend_w80_max: float | None = None
    top_outer_offset: float | None = None
    bottom_outer_offset: float | None = None
    top_frame_kind: str | None = None
    """"double" / "single"（單邊框）/ "none"，透传自 borders；旧产物 None。"""
    bottom_frame_kind: str | None = None
    n_head_raise: int = 0
    page_type: str = "body"
    """`clustering.page_type.PAGE_TYPES` 之一；判不准兜底 "body"。"""
    page_type_policy: str = "standard"
    """"skip" / "custom" / "standard"——见 `clustering.page_type.policy_of`。"""
    pagetype_model: dict | None = None
    """页型模型闸（`pagetype_model` 开着才有）的证据：reason / scores / model。None 时不进 dump，
    旧产物与关着时的新产物逐字节相同。"""
    table_grid: dict | None = None
    """表格页格窗口（`border_detect_gate.table_grid` 开着、且本页被 `page_kinds.table` 点名才有；格式见
    doc/formats/table_grid.md，右上原点）。None 时不进 dump，旧产物与关着时的新产物逐字节相同。"""

    lines_use: str | None = None
    """**选线**（2026-12-24，CV1）：borders 带 `orig`（界行被重定／离群护栏改过）的页才有。`"new"`＝用现行线，`"orig"`＝用原线
    （`gates/line_trial`：新线、原线各跑一遍到切行，新线放行列／夹注格变少或首末正文列丢了就退回原线）。下游读 borders／line_index
    经 `RunContext.product` 取数钩子按它换线。None 时不进 dump，没改过线的页 manifest 与加字段前逐字节相同。"""
    lines_trial: dict | None = None
    """两臂试算指标 `{new: {...}, orig: {...}, why: str}`，只在 `lines_use` 有值时有；追溯用。"""

    @model_serializer(mode="wrap")
    def _drop_none_pagetype(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("lines_use") is None:
            d.pop("lines_use", None)
            d.pop("lines_trial", None)
        if isinstance(d, dict) and d.get("pagetype_model") is None:
            d.pop("pagetype_model", None)
        if isinstance(d, dict) and d.get("table_grid") is None:
            d.pop("table_grid", None)
        return d


BORDER_DETECT_GATE_MANIFEST = register_kind(ProductKindSpec(
    id="border_detect_gate_manifest", title="Step1→2 交接闸裁决",
    storage="numeric", unit="page",
    schema=BorderDetectGateManifest, coord_space=RAW_TR))
