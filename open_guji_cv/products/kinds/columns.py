"""Step2 的产物：column_windows（numeric）+ column_raw / column_image（image_cache）。

numeric 里存的是复现列图所需的全部量（边线含折点、窗口上下界、版框在列图里的 y、
文字带、版框修剪档、side_floor）；列图本身只进缓存，缺了由 Step2 现算。
对齐 scripts/regen_step2_columns.py 的 windows.json + export_step3_input 的列级字段。
"""

from __future__ import annotations

from pydantic import BaseModel, model_serializer, Field

from ...core.spec import COLUMN_PX, RAW_TR, ProductKindSpec
from ...core.step import register_kind
from .borders import VLineRec


class BorderTrim(BaseModel):
    px: int  # 这一端削掉的行数（列图像素，0＝没削）
    case: str          # a / b / c / d / e；带数字后缀（a2/d2/e3…）＝双线版框连第二、三道一起剥（见 column_projection.column_border_trim）


class ColumnTriage(BaseModel):
    """这一列清得「拿得准还是拿不准」（2026-09-17，见 impl/keben/column_triage.py）。

    Step2 此前只输出「削了几行」，把**拿得准与拿不准的区别**丢掉了：两种列在
    产物里长得一模一样，人不知道该复核哪些。这里显式记下来，供审阅台按类抽样、
    供闸按类决定拦不拦。

    `side_class`：clean / mixed（没零区，人也标不出唯一坐标）/ eat（已吃进字身）
    `top_class` / `bot_class`：none / clean / glued（框粘字，切不出界）/ idk
    `pad_top` / `pad_bottom`：走峰法给的「该削几行」，**只在 clean 时有意义**；
      其余为 0——拿不准时宁可留残墨也不切字。
    """
    side_class: str  # 两侧清得准不准：clean / mixed / eat（见类说明）
    top_class: str  # 上端：none / clean / glued / idk
    bot_class: str  # 下端：同 top_class
    pad_top: int = 0  # 走峰法给的上端该削行数，只在 clean 时有意义，其余 0
    pad_bottom: int = 0  # 下端同 pad_top


class ColumnWindowRec(BaseModel):
    col: int                       # 右→左，从 1
    left_line: VLineRec  # 列左边界竖线（原图规范空间，可含折点）
    right_line: VLineRec  # 列右边界竖线
    top_y: float                   # 矫正窗口上界（规范空间 y）
    bottom_y: float  # 矫正窗口下界（规范空间 y）
    border_top_y: float            # 主上版框在该列的 y
    border_bottom_y: float  # 主下版框在该列的 y
    border_top_in_column: float    # = border_top_y - top_y（列图坐标）
    border_bottom_in_column: float  # = border_bottom_y - top_y（列图坐标）
    raised: bool = False  # 抬头列（版框在这一列往上抬）
    head_raise_inner_y: float | None = None  # 抬头框内沿 y（列图坐标）；不是抬头列为 None
    warped_size: tuple[int, int]   # (w, h) —— 以实际列图 shape 为准（三段页可能差 1~2px）
    band: tuple[int, int] | None = None   # 文字带 [x_lo, x_hi)，列图坐标；刻本链由 2b `column_bands` 产，这里空
    trim_top: BorderTrim | None = None    # 刻本链由 2c `column_ends` 产，这里空
    trim_bottom: BorderTrim | None = None  # 刻本链由 2c `column_ends` 产，这里空
    triage: ColumnTriage | None = None   # 老产物没有这一项
    side_floor: float              # 两侧外 25% 最低墨占比（原始矫正图上量）
    stamp_noise: float = 0.0       # 中等面积孤立墨点密度（原始矫正图上量，抓整列噪点污染）
    # 清理**之后**上/下端残留的满宽连续段行数，0 = 削干净了。闸2 `frame_residue`
    # 判据用；见 `steps/column_warp.FRAME_RESIDUE_*` 的标定记录。老产物没有这两项。
    frame_residue_top: int = 0  # 清理后上端残留的满宽连续段行数，0＝削干净（闸 frame_residue 判据用）
    frame_residue_bottom: int = 0  # 下端同 frame_residue_top
    # 列图怎么矫正的（column_warp `ruled_warp`）：True＝竖向线性、横向逐行插值，False＝射影。下游 `ColumnMapper.of` 按它反算。
    # 只在 True 时进产物（老产物、没开的书逐字节不变）。
    ruled: bool = False  # True＝竖向线性、横向逐行插值矫正，False＝射影（ColumnMapper.of 按它反算）
    # 列图拉直后重新二值了（column_warp `rebinarize`，CV2 12-08）：列图像素在缓存里、不进产物 sha，开关一拨产物不变、下游判「新鲜」跳过重算
    # （KX 实测）。把它记进产物，开／关产物 sha 就变，下游自然过期。只在 True 时进产物（没开的书逐字节不变）。
    rebinarized: bool = False
    # 自由版式列（2d `free_to_cells` 产，2026-11-28）：列图是弯缝之间逐行平移拉直的，不是两条直线之间的射影，
    # 逆映射照这里：{"xa": 列图左沿在拉正后的页上的 x（左上原点）, "y0": 列图顶行在页上的 y, "h": 行数,
    # "rows": 逐行起点相对 xa 的游程 [[行, 值], …], "warp": `layout_blocks.warp`（None＝页没拉正）}。
    # `left_line`／`right_line` 这时只是列图外接的两条竖线（给只看大致位置的下游）。只在非空时进产物（刻本链逐字节不变）。
    free_map: dict | None = None  # 自由版式列的逐行逆映射（见上方注释）；刻本链为空不落盘

    @model_serializer(mode="wrap")
    def _drop_default_ruled(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not self.ruled:
            d.pop("ruled", None)
        if isinstance(d, dict) and not self.rebinarized:
            d.pop("rebinarized", None)
        for k in ("band", "trim_top", "trim_bottom", "free_map"):   # 刻本链 2a 不写这三项
            if isinstance(d, dict) and d.get(k) is None:
                d.pop(k, None)
        return d


class PageWindows(BaseModel):
    page: int  # 页号
    page_size: tuple[int, int]     # (w, h)
    vline_segments: int = 1  # 这页竖线的段数（1＝直线，3＝三段折线页）
    denoised: bool = True  # 列图是否已去噪
    seal_cleaned: str = ""  # 拉直前去过印泥：用的模型名（`seg/seal_clean.py`）；没去为空、不落盘（没有大印的页逐字节不变）
    seal_kept: list[int] = Field(default_factory=list)  # 去过印的页里，人点名用原图的列（`column_warp.seal_keep`）；没有不落盘
    columns: list[ColumnWindowRec] = Field(default_factory=list)  # 逐列窗口，右→左

    @model_serializer(mode="wrap")
    def _drop_default_cleaned(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not self.seal_cleaned:
            d.pop("seal_cleaned", None)
        if isinstance(d, dict) and not self.seal_kept:
            d.pop("seal_kept", None)
        return d

    def cleaned(self, col: int) -> bool:
        """这一列的列图去没去过印泥。"""
        return bool(self.seal_cleaned) and col not in self.seal_kept

    def column(self, col: int) -> ColumnWindowRec | None:
        return next((c for c in self.columns if c.col == col), None)


COLUMN_WINDOWS = register_kind(ProductKindSpec(
    id="column_windows", title="2a 逐列窗口 / warp 参数 / 文字带", storage="numeric",
    unit="column", schema=PageWindows, coord_space=RAW_TR))

COLUMN_RAW = register_kind(ProductKindSpec(
    id="column_raw", title="矫正 + 去噪列图（缓存）", storage="image_cache", unit="column",
    coord_space=COLUMN_PX))

COLUMN_IMAGE = register_kind(ProductKindSpec(
    id="column_image", title="清理后列图（缓存）", storage="image_cache", unit="column",
    coord_space=COLUMN_PX))


# ── 2b 定字带左右边：`column_bands` + 缓存列图 `column_banded`（2026-11-25 切字五小步拆分）──
class ColumnBandRec(BaseModel):
    col: int  # 列号，右→左从 1
    band: tuple[int, int]          # 文字带 [x_lo, x_hi)，列图坐标；带外已抹白（`column_banded`）


class PageBands(BaseModel):
    page: int  # 页号
    columns: list[ColumnBandRec] = Field(default_factory=list)  # 逐列文字带

    def column(self, col: int) -> ColumnBandRec | None:
        return next((c for c in self.columns if c.col == col), None)


COLUMN_BANDS = register_kind(ProductKindSpec(
    id="column_bands", title="2b 逐列文字带左右边", storage="numeric",
    unit="column", schema=PageBands, coord_space=COLUMN_PX))

COLUMN_BANDED = register_kind(ProductKindSpec(
    id="column_banded", title="两侧界行抹白后的列图（缓存）", storage="image_cache", unit="column",
    coord_space=COLUMN_PX))


# ── 2c 列端字：`column_ends`（上下端抹框）──
class ColumnEndRec(BaseModel):
    col: int  # 列号，右→左从 1
    trim_top: BorderTrim  # 上端版框削除档（行数＋情形）
    trim_bottom: BorderTrim  # 下端版框削除档
    triage: ColumnTriage | None = None  # 这一列两端清得拿得准还是拿不准
    frame_residue_top: int = 0  # 削后上端残留的满宽连续段行数，0＝削干净
    frame_residue_bottom: int = 0  # 下端同 frame_residue_top


class PageEnds(BaseModel):
    page: int  # 页号
    columns: list[ColumnEndRec] = Field(default_factory=list)  # 逐列上下端削除结果

    def column(self, col: int) -> ColumnEndRec | None:
        return next((c for c in self.columns if c.col == col), None)


COLUMN_ENDS = register_kind(ProductKindSpec(
    id="column_ends", title="2c 逐列上下端版框削除", storage="numeric",
    unit="column", schema=PageEnds, coord_space=COLUMN_PX))
