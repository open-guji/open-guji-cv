"""第四步定字的新产物（2026-11-27，候选字线）：4b `context_rank` 的按上下文排序结果。

单独放一个文件（不写进 `recog.py`）：`recog.py` 是现役几步的产物定义，动它会牵连那几步。numeric。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind


class CtxRec(BaseModel):
    """4b 一格的结果。`ranked`：[[字, 融合分, 图像分, 填空 logp]…]，按融合分降序；
    `ran` 为假＝没排（池里不足 2 个字、或这格 3a 已判 same 不用排、或填空模型读不出）。"""
    #: 字位 id，格式 `book:page:col:slot[a|b]`（夹注半格带 a／b）。
    id: str
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    #: 是否真排了；假＝池里不足 2 字、3a 已判 same 或填空模型读不出。
    ran: bool = True
    #: 没排时的原因。
    why: str = ""
    #: `[[字, 融合分, 图像分, 填空 logp]…]`，按融合分降序。
    ranked: list[list] = Field(default_factory=list)


class ColumnCtx(BaseModel):
    #: 列号。
    col: int
    #: 本列各格的排序结果。
    chars: list[CtxRec] = Field(default_factory=list)


class PageCtx(BaseModel):
    #: 页号。
    page: int
    #: 填空模型与融合权重，如 "siku@bb25260d/w0.005"；换了本步与下游就过期
    model: str = ""
    #: 各列排序结果。
    columns: list[ColumnCtx] = Field(default_factory=list)

    def by_id(self) -> dict[str, CtxRec]:
        return {r.id: r for c in self.columns for r in c.chars}


CONTEXT_RANK = register_kind(ProductKindSpec(
    id="context_rank", title="按上下文排序（候选）", storage="numeric", unit="cell",
    schema=PageCtx, coord_space=COLUMN_PX))


class LayeredRec(BaseModel):
    """一格在一个形近字组里的语料上下文意见；一格落在几组就有几条。"""
    #: 字位 id，格式 `book:page:col:slot[a|b]`（夹注半格带 a／b）。
    id: str
    #: 列内字格序号。
    slot: int
    #: 夹注（雙行小注）半格标记 `a`／`b`；`None`＝正文整格。
    sub: str | None = None
    #: 形近字组各字，如「己已巳」。
    group: str
    #: 上下文选的字。
    char: str
    #: 对它的把握（组内归一，0～1）。
    p: float
    #: 组内各字的把握，与 `group` 同序。
    probs: list[float] = Field(default_factory=list)
    #: 出处：`ctx` 这个上下文在别的书里，组内各字各出现几次（约数），与 `group` 同序。
    seen: list[int] = Field(default_factory=list)
    #: 有计数的最长上下文，`？`＝本格，如「如？山」；空＝全都没见过。
    ctx: str = ""


class ColumnLayered(BaseModel):
    #: 列号。
    col: int
    #: 本列有意见的格。
    chars: list[LayeredRec] = Field(default_factory=list)


class PageLayered(BaseModel):
    #: 页号。
    page: int
    #: 计数索引的内容摘要。
    model: str = ""
    #: 索引里是否剔除了本书同一作品的各种版本；假＝把握里可能含同作品别本。
    self_excluded: bool = False
    #: 各列意见。
    columns: list[ColumnLayered] = Field(default_factory=list)


CONTEXT_LAYERED = register_kind(ProductKindSpec(
    id="context_layered", title="语料上下文意见", storage="numeric", unit="cell",
    schema=PageLayered, coord_space=COLUMN_PX))
