"""页级产物 `table_layout`：一页里有几块表、各多少行列、线和单元格在哪（`impl/table/layout`，步骤 `table_chars` 产）。

坐标右上原点（x_tr）。表格行＝竖栏，右→左；表格列＝横栏，上→下；都从 1 数，空格也占号。字段说明见 doc/formats/table_layout.md。"""
from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import RAW_TR, ProductKindSpec
from ...core.step import register_kind


class TableSide(BaseModel):
    a: float      # 竖线在 y=yc 处的 x_tr；x_tr = a + b·(y − yc)
    b: float      # 斜率
    yc: float     # 参考 y
    seen: bool    # 图上有线；false＝按版框或点名范围补的


class TableHLine(BaseModel):
    a: float      # 横线在 x_tr=xc 处的 y；y = a + b·(x_tr − xc)
    b: float      # 斜率
    xc: float     # 参考 x_tr
    xr: list[float]              # 本竖栏内的 [x_tr 小, x_tr 大]
    score: float | None = None   # 本竖栏内沿线有墨的比例 0–1
    interp: bool = False         # 本竖栏里没看清，按整页的线推的


class TableStrip(BaseModel):
    row: int      # 表格行（第几竖栏）
    kind: str     # table＝有横线；band＝整条没分格（一格）
    tiers: int    # 本竖栏分成几格
    sides: list[TableSide] = Field(default_factory=list)     # 右、左两条边线
    hlines: list[TableHLine] = Field(default_factory=list)   # 内部横线，自上而下，不含上下版框
    pitch: float | None = None   # 短行行距（相邻两行中心距的中位数，像素）
    stops: list[int] | None = None   # 空行以后重新起头的短行号；标点层照它插制表符。没有空行是 []


class TableLine(BaseModel):
    line: int                    # 短行号，右→左，从 1；空行也占号
    n: int                       # 字数；0＝空行（不进 table_char_index）
    kind: str                    # main 正文 | note 注 | mixed 一行里正文转注 | blank 空行
    note_from: int | None = None  # mixed：从第几个字起是注（从 1）
    seg: int | None = None       # 格内第几段，1 不写；2＝竖栏正中间的大字（年数、侯名），和两边小字不连读
    dir: str | None = None       # h＝这一行横写，从右到左；竖写不写

    @model_serializer(mode="wrap")
    def _drop_none(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            for k in ("note_from", "seg", "dir"):
                if d.get(k) is None:
                    d.pop(k, None)
        return d


class TableCell(BaseModel):
    at: list[int]                # [表格行, 表格列]
    quad: list[list[float]]      # 四角：右上、左上、左下、右下
    kind: str = "cell"           # cell；band＝整条竖栏当一格
    weak: bool = False           # 上沿或下沿的线看得不清
    lines: list[TableLine] = Field(default_factory=list)     # 格内短行，含空行；空格是 []
    gap_solo: int = 0            # 有几处隔得像空行、同栏没有别的格作证，没当空行，待看
    pin: str = ""                # 这格被人裁钉住时的事件号（`feedback/table_pins`）；钉住的格字框、短行都是钉的；没钉不写

    @model_serializer(mode="wrap")
    def _drop_pin(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("pin"):
            d.pop("pin", None)
        return d


class TableBlock(BaseModel):
    tab: int                     # 本页第几块表，右→左
    box: list[float]             # 外接框 [x0, y0, x1, y1]
    size: list[int]              # [表格行数, 表格列数]
    em: float | None = None      # 正文字身（像素）
    strips: list[TableStrip] = Field(default_factory=list)
    cells: list[TableCell] = Field(default_factory=list)


class PageTableLayout(BaseModel):
    page: int
    image_size: list[int] | None = None      # 原图 [宽, 高]
    tables: list[TableBlock] = Field(default_factory=list)
    unbound_pins: list[dict] = Field(default_factory=list)
    """人裁钉了、但没绑上现格的（`{event, at, why}`；格框对不上现在的线、或这格现在没有）。这些格照算法结果、不采信旧钉，
    下游放行要把它们退回待审：线（格）本身和人认定的对不上，只有人能判。"""

    @model_serializer(mode="wrap")
    def _drop_empty(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("unbound_pins"):
            d.pop("unbound_pins", None)
        if isinstance(d, dict) and not d.get("tables"):
            d.pop("tables", None)
            d.pop("image_size", None)
        return d


TABLE_LAYOUT = register_kind(ProductKindSpec(
    id="table_layout", title="表格页的表、线与单元格", storage="numeric", unit="page",
    schema=PageTableLayout, coord_space=RAW_TR))
