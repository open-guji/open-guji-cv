"""第四步 4d「字组」`group_decision` 的产物（2026-11-28，CV4 P3c；设计见 ai-team domain/CV/A24「第四步定字-子步重构设计」4d 一节与 P3c 依赖清单）。

**只出原料，不出决定**：字组入口归属、3b 看图判法的原样结论（`glyph_near` 搬来的快照）、按组的字框宽高比证据。
不含补放／改字／降审，也不含文意各层、裁定缓存、`vis_ruling`——这些读邻格放行状态（窗口键），只能在收尾做。
收尾 `seed_admit`（`char_decide`）可选读它：有且 `ran` 里有就用，没有照旧现算（逐格相同）。numeric，一页一份。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind

#: 3b 方法里键是「(格 id, 对里两字)」的（一个模型挂多对）与键是「(格 id, 方法指纹)」的；其余键是格 id。
PAIR_KEYED = frozenset({"part_shape"})
MODEL_KEYED = frozenset({"pair_shape", "book_knn", "near_knn", "stroke_veto"})


class GroupDecisionRec(BaseModel):
    #: 字位 id，格式 `book:page:col:slot[a|b]`（夹注半格带 a／b）。
    id: str
    #: 列号。
    col: int
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    lift: list[str] | None = None
    """字组入口归属（**待审口径**：假定这格没放行、不是人裁）：`[组 id, "lift"|"joint"]`；落不进任何组 → None。
    已放行格的复核入口（`review`）读最终放行字，不在这里。本版只出不读，收尾仍自己算。"""
    aspect: dict[str, float] = Field(default_factory=dict)
    """按组的字框宽高比证据 `{组 id: 宽/高}`（只给有宽高比判法的组，现 ry 日曰，且在书的 `fold_groups` 里）。只是证据，窄宽判与门槛在收尾。"""


class PageGroupDecision(BaseModel):
    #: 页号。
    page: int
    #: 每格一条字组原料。
    cells: list[GroupDecisionRec] = Field(default_factory=list)
    ran: list[str] = Field(default_factory=list)
    """本页真算了的原料：`entry`（入口归属）、`wh`（字框宽高，fold 宽高比用）、`near:<方法>`（3b 看图判法快照，每个方法一项）。
    不在表里＝参数没开，收尾自己现算。"""
    wh: dict[str, list[float]] = Field(default_factory=dict)
    """{格 id: [宽, 高]}（`char_index`，收尾 `fold_aspect` 直接读；逐格同 `_fold_pass(wh=…)`）。"""
    near: dict[str, list[dict]] = Field(default_factory=dict)
    """3b 看图判法的原样结论快照 `{方法: [{k: 键, ev: 证据}…]}`，键与 `seed_admit_shapes._near_from_3b／_near_by_model_from_3b` 同形：
    普通方法 `[格 id]`；part_shape `[格 id, [字, 字]]`；pair_shape／book_knn／near_knn／stroke_veto `[格 id, 模型指纹]`。"""
    solver: list[dict] = Field(default_factory=list)
    """3b `flow_solver` 的原样结论快照 `[{k: [格 id, 组 id, 解法], ev: 证据}…]`（收尾 `flow._solve_3b` 读它；`ran` 里有 `solver` 才表示这页取过）。"""
    handling: dict[str, dict] = Field(default_factory=dict)
    """按组的处理方式（登记表 `handling`：看图方法、文意、门槛、放行或只出证据）。本页所在书的定稿快照（`GroupDecisionParams.resolved`，登记表缺省＋书级覆盖）。**本版只记、收尾不读**。"""

    alt: "PageGroupDecision | None" = None
    """备选切法（row_segment `alt_cut`）的列的字组原料（步参数 `alt_columns` 开着才有；2026-11-29，CV4）：按备选字块／字框算，**只含备选列**，
    格 id 与主切法同号同 id。读备选先 `with_alt`；没开的书不落盘，产物逐字节不变。"""
    alt_ran: bool = False
    """步开了 `alt_columns` 且这页真跑了备选那遍。`alt_view.view` 靠它认「备选列有自己的产物」，没有记录也丢掉主切法同号 id 的条目。没跑不落盘。"""

    @model_serializer(mode="wrap")
    def _drop_empty_solver(self, handler):
        """`solver` 为空（3b 没有 flow_solver 的书）不落盘：产物与加这个字段之前逐字节相同，旧书的 4d 产物不因此过期。"""
        d = handler(self)
        if not d.get("solver"):
            d.pop("solver", None)
        for k in ("alt", "alt_ran"):
            if not d.get(k):
                d.pop(k, None)
        return d

    def pick_cols(self, cols, keep: bool = True) -> "PageGroupDecision":
        """只留（`keep`）或去掉 `cols` 这几列的条目（id 键取第三段列号；near／solver 的键首项是格 id）。"""
        cols = set(cols)

        def cid(k):
            try:
                return int(str(k).split(":")[2])
            except (IndexError, ValueError):
                return None
        ok = (lambda c: c in cols) if keep else (lambda c: c not in cols)
        return self.model_copy(update={
            "cells": [r for r in self.cells if ok(r.col)],
            "wh": {k: v for k, v in self.wh.items() if ok(cid(k))},
            "near": {m: [it for it in lst if ok(cid(it["k"][0]))] for m, lst in self.near.items()},
            "solver": [it for it in self.solver if ok(cid(it["k"][0]))],
            "alt": None, "alt_ran": False})

    def with_alt(self, cols, alt_id=None) -> "PageGroupDecision":
        """`cols` 里的列换成备选那份；没有备选条目的列也丢掉主切法的。`cols` 空原样返回。"""
        cols = set(cols or ())
        if not cols:
            return self
        base = self.pick_cols(cols, keep=False)
        # 备选那份只有 a1（一列多份备选 `alt_k` 时 a2 起这一步还没出）：用 a2 起的列只丢主切法的、不借 a1 的记录
        from ..alt_id import want_alt_id
        a1 = {c for c in cols if want_alt_id(alt_id, c) == "a1"}
        a = self.alt.pick_cols(a1, keep=True) if self.alt is not None and a1 else None
        if a is None:
            return base
        near = {m: base.near.get(m, []) + a.near.get(m, []) for m in dict.fromkeys([*base.near, *a.near])}
        return base.model_copy(update={
            "cells": sorted(base.cells + a.cells, key=lambda r: (r.col, r.slot, r.sub or "")),
            "wh": {**base.wh, **a.wh}, "near": near, "solver": base.solver + a.solver})

    def by_id(self) -> dict[str, GroupDecisionRec]:
        return {r.id: r for r in self.cells}

    def wh_map(self) -> dict[str, tuple]:
        return {k: (v[0], v[1]) for k, v in self.wh.items()}

    def solver_map(self) -> dict:
        """还原成 `seed_admit_groups._solver_3b_map` 返回的字典形状 {(格 id, 组, 解法): 证据}。"""
        return {tuple(it["k"]): it["ev"] for it in self.solver}

    def near_map(self, method: str) -> dict:
        """还原成 `_near_from_3b`／`_near_by_model_from_3b` 返回的字典形状。"""
        out: dict = {}
        for it in self.near.get(method, []):
            k = it["k"]
            if method in PAIR_KEYED:
                key = (k[0], tuple(k[1]))
            elif method in MODEL_KEYED:
                key = (k[0], k[1])
            else:
                key = k[0]
            out[key] = it["ev"]
        return out


def pack_near(method: str, got: dict) -> list[dict]:
    """`near_map` 的反向：把读 3b 得到的字典存成 JSON 友好的列表（保持原字典顺序）。"""
    out = []
    for key, ev in got.items():
        if method in PAIR_KEYED:
            k = [key[0], list(key[1])]
        elif method in MODEL_KEYED:
            k = [key[0], key[1]]
        else:
            k = [key]
        out.append({"k": k, "ev": ev})
    return out


GROUP_DECISION = register_kind(ProductKindSpec(
    id="group_decision", title="第四步 4d 字组原料", storage="numeric", unit="cell",
    schema=PageGroupDecision, coord_space=COLUMN_PX))
