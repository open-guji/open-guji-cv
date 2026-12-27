"""char_index（numeric）+ char_patch（image_cache）：Step4 字框收缩的产物。

`bbox_col` 在列图坐标；`bbox_page` 是同一框回到原图、换到规范空间 raw_page_px@top-right
的外接框。图块 PNG 走缓存，key = p{page}c{col}s{slot}[a|b]。

⚠️ **`bbox_page` 原点在页面右上角，x 从右往左量**（`core/anchor.py` 的 `RAW_TR`）；
`cv2`/`numpy` 读出来的原图是左上原点。**直接拿 `bbox_page` 当左上原点 bbox 去裁会
静默裁到另一个字**——y 完全对，x 却差一截，看着像"图没对齐"（任务卡 #54 第12条，
`console/routers/products.py` 那次实审真栽过：p3c11s11「鳳」按 bbox_page 的 x=1467
去裁，真身在 x=1243）。**别自己写镜像公式，用 `core.anchor.crop_patch(img, ch.bbox_page)`**
——它把坐标换算与切片一起包了。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind
from ..alt_id import alt_by_col


class CandidatePatch(BaseModel):
    """多候选切点旁字位的**一个候选**试切字块（Step4）。

    只在这个格位邻接的切点是**多候选**（`CutPointCandidates.candidates` ≥2）
    时才生成——单一候选（算法有把握）不多切、不多存，成本只落在真正
    要下游判断的地方。

    一个格位最多邻接两条候选切点（`side="above"` 是它跟上一格之间那条，
    `side="below"` 是它跟下一格之间那条），两侧各自独立试、不做笛卡尔积
    （两个切点是独立决策，没有"上邻选A且下邻选B"这种耦合判据）——所以
    `(side, cand_idx)` 才是这一组变体里的唯一键，`cand_idx` 单独并不唯一
    （同一格两侧都可能各有一个 `cand_idx=0` 的 straight 候选）。`cand_idx`
    对应该侧那条 `CutPointCandidates.candidates` 的下标，与
    `glyph_match.MatchRec.cand_variants` 按 `(side, cand_idx)` 配对。
    """
    side: str                              # above | below：这个候选来自哪一侧的切点
    cand_idx: int                          # 对应那一侧 CutPointCandidates.candidates 下标
    kind: str                              # straight | seam_narrow | seam_wide
    patch_key: str                         # 缓存里的键，见 core.spec.cell_key 变体
    bbox_col: tuple[float, float, float, float]  # 试切字块框（列图坐标 x0,y0,x1,y1）


class CharRec(BaseModel):
    id: str                                # book:page:col:idx[a|b]（沿用 CharInstance.id 口径）
    slot: int  # 格位号（同 row_segment CellRec.slot）
    pos: int  # 列内第几个字位（从 1）
    idx: int                               # 喂给 CharExtractor 的 0 起格号（= pos - 1）
    sub: str | None = None  # 雙行小注的 a（右行）／b（左行）；其余 None
    cell_type: str                         # char | empty（CharExtractor 的判定）
    step3_kind: str = "char"               # Step3 的判定：char | jiazhu | blank
    bbox_col: tuple[float, float, float, float]  # 紧框（列图坐标 x0,y0,x1,y1）
    bbox_page: tuple[float, float, float, float] | None = None  # 紧框（原图坐标 raw_page_px@top-right）
    ink_ratio: float = 0.0  # 紧框内墨占比
    height: float = 0.0  # 紧框高（px）
    width: float = 0.0  # 紧框宽（px）
    flags: list[str] = Field(default_factory=list)  # 缩框时打的标记（切笔、带渣等，见 cell_shrink）
    patch_key: str | None = None           # 缓存里的键；empty 格没有图块
    in_frame: dict | None = None
    """框内格标记（2e `frame_detect` 开时，CV2 2026-12-10）：`{kind: shuming|circle, group: 本列第几个框, pos: 框内第几格（0 起、自上而下）, n: 框内共几格}`。
    `geometry` 开时另带 `poly`（书名框八角 8 点 [x,y]，页面右上原点）／`circ`（圈 [cx,cy,r]），`recall` 二遍找到的框带 `weak: true`。
    `seam_open` 开时（书名框）另带：`top_open`／`bottom_open`（本片上／下口开着，直通版框线、无帽无底，只在行首片的上端、行尾片的下端留）、`orec`（'top'｜'bottom'：按行段首尾补找出的开口片）、
    页级链接 `fid`（本页第几个框，跨小行续框的各片同号）／`part`（本框第几片，0 起）／`parts`（本框共几片）、`cont`（'next'｜'prev'｜['prev','next']：框口开着但没接上）、`pgedge`（'prev'｜'next'：开口片在本页第一行头／最后一行尾，框接着上一页／下一页，由下游按相邻页的 `pgedge` 跨页合框）。`pos`／`n`／`group` 仍是片内的。供 3d／判定字按「框内应是书名」校验。没开 `frame_detect` 或不在框内为 None，**不落盘**（产物逐字节不变）。"""
    cand_variants: list[CandidatePatch] = Field(default_factory=list)
    """这个格位邻接的多候选切点，每候选一份试切字块；空列表 = 两侧都是单一
    候选（不需要人裁决），`bbox_col`/`patch_key` 就是唯一答案，下游忽略此
    字段完全不受影响（向后兼容）。"""

    sig: dict | None = None
    """表格页适配器带的「可能切半」信号（table_cut 字框的 sig，doc/formats/table_cells.md §2b），只读提示；
    只有 `table_chars` 写，None 不落盘（正文页产物逐字节不变）。"""

    @model_serializer(mode="wrap")
    def _drop_none_in_frame(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("in_frame") is None:
            d.pop("in_frame", None)
        if isinstance(d, dict) and d.get("sig") is None:
            d.pop("sig", None)
        return d


class ColumnChars(BaseModel):
    col: int  # 列号，右→左从 1
    ok: bool  # 这一列缩框成功
    error: str | None = None  # 失败原因
    n_instances: int = 0  # 出了字块的格数
    chars: list[CharRec] = Field(default_factory=list)  # 逐字，按读序
    #: 备选列的号（a1、a2…；row_segment `alt_k` 一列多份备选时由第二步给，逐步原样带下来）。主切法的列、只有一份备选的旧产物为 None，**不落盘**。
    alt_id: str | None = None

    @model_serializer(mode="wrap")
    def _drop_none_alt_id(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("alt_id") is None:
            d.pop("alt_id", None)
        return d


class PageChars(BaseModel):
    page: int  # 页号
    columns: list[ColumnChars]  # 逐列字框

    alt_columns: list[ColumnChars] = Field(default_factory=list)
    """备选切法（row_segment `alt_cut`，2026-11-03）：格位表与图不合的列另切一份不带先验的格网，Step4/5 照样裁、认，
    由 align_ref 坐标对位挑和整理本吻合多的那份（`PageAlignRef.alt_cols`）。不和 `columns` 混放——`.column(col)`
    只取第一个同号列。空表**不落盘**（见下），没开 `alt_cut` 的产物逐字节不变。"""

    col_x: dict[str, float] = Field(default_factory=dict)
    table_src: dict | None = None
    """表格页适配器的出处（CV0 12-22：补丁包不带表格字块、要用时重画，须能重画出一样的）：`{img_sha256: 原图文件 sha256,
    code: table_chars 步的代码指纹, version: 步版本, params: {step: 步参数, cut: 切格参数}}`。只有 `table_chars` 写，
    None 不落盘（正文页产物逐字节不变）。"""
    strip_x: dict[str, float] = Field(default_factory=dict)
    """半文半表页的列位置（doc/formats/table_cells.md 5a）：`col_x`＝正文列框右沿、`strip_x`＝表带右沿，右上原点页坐标
    x_tr（小＝靠右＝先读），键是列号／竖栏键（块×100＋表格行，`core.table_cols.table_band_key`）的字符串；传给 `clustering.ids.page_col_rank`。只在页上有表格列时由适配器写，
    空表**不落盘**，正文页产物逐字节不变。"""

    @model_serializer(mode="wrap")
    def _drop_empty_alt(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            for k in ("alt_columns", "col_x", "strip_x", "table_src"):
                if not d.get(k):
                    d.pop(k, None)
        return d

    def with_alt(self, cols, alt_id=None):
        """把 `cols` 里列号的列换成备选那份的副本（align_ref 试算、seed_admit 取选中份共用）；`cols` 空就原样返回。"""
        cols = set(cols or ())
        if not cols:
            return self
        alt = alt_by_col(self.alt_columns, alt_id)
        return self.model_copy(update={"columns": [alt.get(c.col, c) if c.col in cols else c for c in self.columns],
                                        "alt_columns": []})

    def column(self, col: int) -> ColumnChars | None:
        return next((c for c in self.columns if c.col == col), None)


CHAR_INDEX = register_kind(ProductKindSpec(
    id="char_index", title="2e 字框（紧框 + flags）", storage="numeric", unit="cell",
    schema=PageChars, coord_space=COLUMN_PX))

CHAR_PATCH = register_kind(ProductKindSpec(
    id="char_patch", title="字块图（缓存）", storage="image_cache", unit="cell",
    coord_space=COLUMN_PX, ext="png"))


# 表格页适配器（impl/table/table_chars；doc/formats/table_cells.md 5、5a）：自己的产物，字段同 char_index／char_patch。
# 下游不直接读，统一走 RunContext.product("char_index")／image("char_patch") 的读口合并（core/step.py）。
TABLE_CHAR_INDEX = register_kind(ProductKindSpec(
    id="table_char_index", title="表格页字框（合成列，同 char_index 字段）", storage="numeric", unit="cell",
    schema=PageChars, coord_space=COLUMN_PX))

TABLE_CHAR_PATCH = register_kind(ProductKindSpec(
    id="table_char_patch", title="表格页字块图（缓存，键同 char_patch）", storage="image_cache", unit="cell",
    coord_space=COLUMN_PX, ext="png"))
