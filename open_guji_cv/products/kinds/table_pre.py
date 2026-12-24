"""表格格放行前筛证据 `table_pre`（`steps/table_pre`、`impl/table/table_pre`）：每个表格格一行，只出证据、不放行、状态由第四步另判（一律待审）。"""
from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind


class TablePreRec(BaseModel):
    id: str
    #: 格框（右上原点页坐标 `bbox_page`）。身份不用它当键：表格格身份走字格身份账的整数 u，格号→u 由 `match_page`（IoU）配对，
    #: 框只当配对位置串，金标存档另存物理坐标（GM2 12-22 核对 表格格身份-核对-1222.md）
    bbox_page: list[float] | None = None
    #: 候选字（收尾首位）、分、领先第二名的差；来源通道（读哪一步的首位）
    cand: str | None = None
    sim: float | None = None
    lead: float | None = None
    src: str = "glyph_analyzer"
    #: 是否过 v3 全部条件（C1…C10）。**仅供参考，不放行**
    pass_v3: bool = False
    #: v4 候选：过 v3 且无 C11 半字门（`impl/table/table_pre.C11`）。**仅供参考，不放行**；v4 未定前不当通道用
    pass_v4: bool = False
    #: 全部弃权原因码（C1 低分、C2 3a≠3c、C3 一两笔字、C4 形近文意组、C5 线残、C6 规律不过、C7 框外墨、C8 邻框、C10 合并识别、C11 半字门——C11 不计入 pass_v3），按码序
    abstain: list[str] = Field(default_factory=list)
    #: 附加量：frame_ink、c8、merge{nb,char,cov}、no_image／no_matcher
    evidence: dict = Field(default_factory=dict)


class PageTablePre(BaseModel):
    page: int
    #: 原图文件 sha256（金标存档用：u＋页号＋原图 sha＋物理坐标；换原图要先配准，不靠 sha 当身份）
    img_sha256: str | None = None
    cells: list[TablePreRec] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _drop_empty(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("cells"):
            d.pop("cells", None)
        return d


TABLE_PRE = register_kind(ProductKindSpec(
    id="table_pre", title="表格格放行前筛证据（只出证据，不放行）", storage="numeric", unit="cell",
    schema=PageTablePre, coord_space=COLUMN_PX))
