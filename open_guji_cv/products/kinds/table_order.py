"""表格格内读序和注的改动 `table_order`（`steps/table_order`、`impl/table/read_order`）：认出字以后重定，只记和切字时不一样的格。"""
from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import RAW_TR, ProductKindSpec
from ...core.step import register_kind


class OrderLine(BaseModel):
    ids: list[str]               # 这一短行的字位号，按读序。号还是切字时给的，不改
    dir: str | None = None       # h＝横写，从右到左；竖写不写
    seg: int | None = None       # 2＝居中的大字；小字不写
    note: int | None = None      # 这一行从第几个字起是注（从 1）；整行是注写 1，没有注不写

    @model_serializer(mode="wrap")
    def _drop_none(self, handler):
        return {k: v for k, v in handler(self).items() if v is not None}


class OrderCell(BaseModel):
    tab: int
    at: list[int]                # [表格行, 表格列]
    gain: float                  # 比切字时排的读序高出多少（自然对数）；0＝不是凭连写改的（只改了注，或把侯名挪到注前面）
    lines: list[OrderLine]


class PageTableOrder(BaseModel):
    page: int
    cells: list[OrderCell] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _drop_empty(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("cells"):
            d.pop("cells", None)
        return d


TABLE_ORDER = register_kind(ProductKindSpec(
    id="table_order", title="表格格内读序和注的改动（认出字以后重定）", storage="numeric", unit="page",
    schema=PageTableOrder, coord_space=RAW_TR))
