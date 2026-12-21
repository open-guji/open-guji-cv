"""自由版式管线 `keben_free` 的三种产物（numeric，页级）。坐标一律规范空间 raw_page_px@top-right，
在按版框拉正后的图上（`layout_blocks.warp`，没拉就是原图）。

- `layout_blocks`（Step1 `block_detect`）：版框、长线、文字块（自动或人标）；
- `free_columns`（Step2 `column_trace`）：每块的列，左右缝是逐行 x 的折线（按 `step` 行采样）；
- `free_cells`（Step3 `cell_cut`）：字框（页面坐标）＋种类＋读序。
- `free_ocr_lines`（Step2-b `line_ocr`，可选）：逐列送识别软件读出的文本行（框＋文字＋置信度），给 Step3 定区、定字数。

与刻本链 `borders / column_windows / cells` 分开立种类：这里的块可以有好几块、列界是弯缝、
列里大字和双行小注交替，硬塞进那几种会把它们的含义撑坏。要接 Step4 以后的步骤时再写转换。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ...core.spec import RAW_TR, ProductKindSpec
from ...core.step import register_kind

Box = tuple[float, float, float, float]          # x0, y0, x1, y1


class RuleRec(BaseModel):
    orient: str                     # h | v
    a: float                        # 横线：右端（x_tr=0）处 y；竖线：顶端（y=0）处 x_tr
    slope: float                    # 横线 dy/dx_tr；竖线 dx_tr/dy
    lo: float                       # 沿线方向覆盖范围（横线是 x_tr，竖线是 y）
    hi: float   # 沿线覆盖范围上端
    n_strips: int   # 支撑这条线的条带数


class BlockRec(BaseModel):
    index: int                      # 读序，从 1 起
    box: Box   # 块外框，页面坐标
    kind: str = "text"              # text | skip
    source: str = "auto"            # auto | hint
    cols_hint: int | None = None   # 人标的列数先验；没有为空
    pitch_hint: float | None = None  # 人标的列距先验（px）
    vrules: list[float] = Field(default_factory=list)   # 块内竖线 x_tr（块中线高度处）
    ruled: bool = False             # 人标：有界栏但列宽不齐的正文（列宽放宽、列里按横界栏断开）
    align: int | None = None        # 人标：列线对齐组号（同组的块共用一套列线）
    label: str = ""                 # 块号：没有版面树就是 index；版面树按层编（1a、1b、2…），字号「页-块-行-字」用它
    fmt: str | None = None          # 人标：块格式 plain（每列一行字）| mixed（大字夹双行小注）；None 自动判


class LayoutBlocks(BaseModel):
    page: int   # 页号
    width: int   # 原图宽 px
    height: int   # 原图高 px
    page_type: str = "body"         # body | skip（人标整页不切）
    hinted: bool = False            # 这页有人标提示
    frame: Box | None = None        # 版框内沿
    frame_found: dict[str, bool] = Field(default_factory=dict)   # 版框四边（top/bottom/left/right）各自是否探到
    spine: str | None = None        # 版心在图的哪一侧：left | right | None（不知道）
    banxin: float | None = None     # 版心线 x_tr（探到了才有；块已裁到它里面）
    rules: list[RuleRec] = Field(default_factory=list)   # 页上探到的长横竖线
    blocks: list[BlockRec] = Field(default_factory=list)   # 文字块，按读序
    # 拉正参数（block_detect 1.7 起；None = 没拉）：本产物和下游两种产物的坐标都在拉正后的图上。
    # 字段见 impl/free/free_rectify.make_warp`（原图左上原点像素）；取拉正后的图用 `rectify_gray(raw, warp)`。
    warp: dict | None = None   # 拉正参数；None＝没拉


class ColumnRec(BaseModel):
    col: int                        # 页内列号（跨块连续，读序），从 1 起
    block: int                      # 属于第几块
    y0: float                       # 列的上下（块的上下）
    y1: float  # 列下沿（块的下沿）
    step: int                       # 缝的采样行距
    right: list[float]              # 右缝 x_tr，第 i 个是 y0 + i·step 行（最后一个是 y1−1 行）
    left: list[float]               # 左缝 x_tr
    breaks: list[float] = Field(default_factory=list)   # ruled 块列里的横界栏 y（自上而下）；其余为空


class BlockColumnsRec(BaseModel):
    block: int  # 块号（从 1）
    n: int  # 块内列数
    n_source: str                   # hint | auto | rule | grid（按列距先验等宽拟合）| ruled（有界栏、列宽不齐）
    alt_n: list[int] = Field(default_factory=list)  # 其他可能的列数（找列时次优的几个）
    pitch: float | None = None  # 列距（px）；估不出为 None
    shear: float = 0.0  # 列缝的倾斜量（每行 x 偏移）


class FreeColumns(BaseModel):
    page: int  # 页号
    width: int  # 页宽（px）
    height: int  # 页高（px）
    blocks: list[BlockColumnsRec] = Field(default_factory=list)  # 逐块的找列结果
    columns: list[ColumnRec] = Field(default_factory=list)  # 逐列，跨块连续读序


class OcrLineRec(BaseModel):
    col: int                        # 属于第几列
    box: Box                        # 页面坐标外接框
    text: str  # 识别出的文字
    score: float  # 识别置信度


class FreeOcrLines(BaseModel):
    page: int  # 页号
    width: int  # 页宽（px）
    height: int  # 页高（px）
    engine: str = ""                # 识别引擎与模型，如 paddleocr-3.7
    lines: list[OcrLineRec] = Field(default_factory=list)  # 逐行识别结果


class FreeCellRec(BaseModel):
    col: int  # 页内列号（读序，从 1）
    order: int                      # 列内读序，从 1 起
    kind: str                       # char | jiazhu_a（右线）| jiazhu_b（左线）| jiazhu_solo
    zone: int                       # 列内第几区（大字/双行注/单行注交替），从 1 起
    rule_seg: int = 0               # ruled 块：列里被横界栏断开的第几段（从 1 起）；其余为 0；-1＝cell_cut.flat_fix／end_line_w 标出的框线（free_to_cells 配格位后丢，或 flat_blank 记空位）；-2＝人定仍当线（cell_cut.flat_keep drop，flat_blank 开着也配好再丢）
    block: str = ""                 # 块号（`BlockRec.label`）
    line: int = 0                   # 块内第几行（竖排的一列，自右而左从 1 起）
    cid: str = ""                   # 字号「页-块-行-字」，字是行内读序 order（小注右行先、左行后）
    box: Box                        # 页面坐标外接框
    ink: int  # 格内墨像素数


class FreeCells(BaseModel):
    page: int  # 页号
    width: int  # 页宽（px）
    height: int  # 页高（px）
    n_cells: int = 0  # 格数
    cells: list[FreeCellRec] = Field(default_factory=list)  # 逐格，按读序


LAYOUT_BLOCKS = register_kind(ProductKindSpec(
    id="layout_blocks", title="自由版式 Step1 文字块", storage="numeric", unit="page",
    schema=LayoutBlocks, coord_space=RAW_TR))
FREE_COLUMNS = register_kind(ProductKindSpec(
    id="free_columns", title="自由版式 Step2 列（弯缝）", storage="numeric", unit="page",
    schema=FreeColumns, coord_space=RAW_TR))
FREE_CELLS = register_kind(ProductKindSpec(
    id="free_cells", title="自由版式 Step3 字框", storage="numeric", unit="page",
    schema=FreeCells, coord_space=RAW_TR))
FREE_OCR_LINES = register_kind(ProductKindSpec(
    id="free_ocr_lines", title="自由版式 2a 列内识别行", storage="numeric", unit="page",
    schema=FreeOcrLines, coord_space=RAW_TR))
