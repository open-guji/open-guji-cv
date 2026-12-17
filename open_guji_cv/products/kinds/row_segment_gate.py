"""row_segment_gate：Step3 → Step4 交接闸的裁决（numeric，页级 + 列级）。

与 `gate.py`（闸2，Step2→3）是两道独立的闸、各自的产物类型——闸2记的是列图
几何量（content_x/border_top…），闸3记的是切分结果本身够不够格，字段不同、
不该共用一个 schema。

`admitted` 只由 **block 级**判据决定（L1：DP 无解 / 格数偏离版式过多）；
**flag 级**判据（L2：R2 可改善格线、R2s 真粘连格线）写进 `flags`，不影响
`admitted`——`GateSpec.on_fail` 是整道闸单一的处置策略，分不出「同一道闸
里这条 block 那条 flag」，这道闸自己在 `run_page` 里按判据分别决定写
`reject`（block）还是 `flags`（flag），下游（Step4）读 `admitted` 决定收不收，
读 `flags` 决定要不要额外注意。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind


class CellForeign(BaseModel):
    """cut_gate 字框外来墨（`gates/cell_foreign.py`）过了任一阈值的一格；只记、不拦。"""
    slot: int
    sub: str | None = None
    char_id: str | None = None
    """`char_index` 里该字的 id（册:页:列:pos）。"""
    bbox_page: list[float] | None = None
    """该字紧框（raw_page_px@top-right），离线清单与金标按它配对。"""
    nb: float
    """框内墨里邻字笔画的比例。"""
    out: float
    """框内墨里版框／界行／污渍的比例。"""
    hl_rows: int
    """框上下沿里横线穿框的连续行数。"""
    own_h: float | None = None
    """扣掉外来墨后本字墨的行跨度÷框高（CV0 11-30）；「一二三」这类扁字的框被撑高、罩进邻字末笔时很小。旧产物没有。"""
    hits: list[str] = Field(default_factory=list)
    """过了阈值的旗名（cell_foreign_ink／cell_frame_ink／cell_frame_line／cell_nonchar_ink／cell_side_clip／cell_end_frame）。"""
    thick: float | None = None
    """框里粗笔占比（`cell_foreign.thick_ratio`）；只在报了 cell_nonchar_ink 的格上记。None 不落盘。"""
    side: float | None = None
    """框左／右沿外侧与压沿笔画连着的墨÷框内墨，取大的一侧（`cell_foreign.side_clip`）；只在报了 cell_side_clip 的格上记。None 不落盘。"""
    ring: float | None = None
    """框外一圈（宽 `aspect_ring_pct`% 页宽）墨点占环面积的比例（`cell_foreign.ring_ink`）；只在报了 cell_ring_high 的格上记。None 不落盘。"""
    nb_blob: float | None = None
    """按字块归属量的邻字墨比例（`cell_foreign.blob_foreign`，`CutGateParams.foreign_blob` 开时才有；影子量，不进拦截）。
    hits 里只有 cell_foreign_blob 的格＝矩形量没过阈值、按字块量过了。None 不落盘。"""
    nb_rect: float | None = None
    """照矩形框量的邻字墨比例（`CutGateParams.seam_mask` 开、且这格带折线时才有；这时 `nb` 是按折线抹墨后的值）。None 不落盘。"""
    end_hold: bool = False
    """拦截档是列端带框（`CutGateParams.end_frame_hold_rows`）促成的（`hold` 同时为 True；邻字墨档已拦的不记）：定字收尾细分写 frame_residue。False 不落盘。"""
    wide_hold: bool = False
    """拦截档是并格（`CutGateParams.wide_pair_hold`，报了 cell_wide_pair）促成的（`hold` 同时为 True）：定字收尾细分写 merged。False 不落盘。"""
    end_rows: int | None = None
    """列首／尾字框里从列端边连进来的版框线行数（`CutGateParams.end_frame_rows`，报了 cell_end_frame 的格才有）。None 不落盘。"""
    hold: bool = False
    """高置信拦截（`CutGateParams.foreign_hold_nb`）：定字收尾把这格降回待审（seg_defect／bleed）。False 时不落盘。"""

    @model_serializer(mode="wrap")
    def _drop_no_hold(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            if not d.get("hold"):
                d.pop("hold", None)
            if d.get("nb_blob") is None:
                d.pop("nb_blob", None)
            if not d.get("end_hold"):
                d.pop("end_hold", None)
            if not d.get("wide_hold"):
                d.pop("wide_hold", None)
            if d.get("end_rows") is None:
                d.pop("end_rows", None)
            if d.get("nb_rect") is None:
                d.pop("nb_rect", None)
            if d.get("thick") is None:
                d.pop("thick", None)
            if d.get("side") is None:
                d.pop("side", None)
            if d.get("ring") is None:
                d.pop("ring", None)
        return d


class CellRef(BaseModel):
    """一格的键（槽号＋小注子位）。"""
    slot: int
    sub: str | None = None


class CellQuality(BaseModel):
    """cut_gate 字框质量模型（`gates/cell_quality.py`）四个分里最大的 ≥ 0.3 的一格。"""
    slot: int
    sub: str | None = None
    char_id: str | None = None
    bbox_page: list[float] | None = None
    """该字紧框（raw_page_px@top-right）。"""
    foreign: float
    """越框带进的墨（邻字、版框线、界行）。"""
    trunc: float
    """本字笔画被框切在外面。"""
    merge: float
    """整块吞了邻字，或两字并在一格。"""
    split: float
    """只是半个字。"""
    hold: bool = False
    """过了拦截档（`CutGateParams.quality_hold_*`）；同时记进 `cells_foreign` 的 `hold`。False 时不落盘。"""

    @model_serializer(mode="wrap")
    def _drop_no_hold(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("hold"):
            d.pop("hold", None)
        return d


class AltQualityCol(BaseModel):
    """备选切法列（`PageChars.alt_columns`）的字框质量拦截记录（`CutGateParams.quality_hold_alt`，CV2 2026-12-09）。
    主切法的 `cells_quality`／`cells_foreign` 是在主切法的框上量的，列改用备选切法后框不同、格号虽同，不能压过去；
    所以备选列另量一遍，只记过了拦截档（`hold`）的格。定字收尾在备选那一遍按 (col, alt_id) 读它。"""
    col: int
    alt_id: str | None = None
    cells_quality: list[CellQuality] = Field(default_factory=list)
    cells_foreign: list[CellForeign] = Field(default_factory=list)


class RowSegmentGateColumn(BaseModel):
    col: int
    admitted: bool
    reject: list[str] = Field(default_factory=list)
    """block 级判据命中的原因；非空则 `admitted=False`。"""
    flags: list[str] = Field(default_factory=list)
    """flag 级判据命中的原因；不影响 `admitted`，下游按需读取。"""
    n_body_slots: int | None = None
    n_r2: int = 0
    """本列 R2（可改善）格线数。"""
    n_r2s: int = 0
    """本列 R2s（真粘连）格线数。"""
    n_r2x: int = 0
    """本列 R2x（错切）格线数。"""
    sliver_slots: list[int] = Field(default_factory=list)
    """L4（2026-09-18）：本列里**高度远小于一格**的碎格的 slot 号。

    DP 在凑格数时会造出十几像素的碎格（`row_boundaries.BLANK_MIN_RATIO` 注释
    记过这个病：碎格让后面每一格往上挤，累积成相位错位，而**列格数是对的，
    字数对账查不出来**）。这是**格子级**判据，闸3 此前只有页级/列级两层。

    实测 bxgb 全书 20446 格只命中 16 个、集中在 8 列（全在 p53），出卡量可控。
    判据是几何上确定可见的那一类（档 A）——不碰已证否的格高比值与切点局部墨量，
    那两条对「腰斩」两个方向都不可靠，见《计划书》§3.1 的三条负结果。"""
    cells_foreign: list[CellForeign] = Field(default_factory=list)
    """cut_gate 字框外来墨：过了任一阈值的格（按格读，别解析 `flags` 文字）。空时不落盘，产物与加字段前相同。"""

    cells_quality: list[CellQuality] = Field(default_factory=list)
    """cut_gate 字框质量模型：最大分 ≥ 0.3 的格。开关关着（缺省）或没有这样的格时不落盘。"""
    cells_ring: list[list] = Field(default_factory=list)
    """每格框外环墨 `[[slot, sub|None, ring_ink], …]`（页图，`CutGateParams.ring_flag_min`>0 时每个量过的格一条，GUJI-787）；没开为空、不落盘。"""
    quality_sum: float | None = None
    """本列 `cells_quality` 各格最大分之和；没算（开关关着）为 None、不落盘。"""
    quality_model: str | None = None
    """打分用的字框质量模型 `<models 目录名>:<权重 sha 前 8 位>`（如 `cellq_v2:ab12cd34`）；开关关着为 None、不落盘。
    有它而 `cells_quality` 没有某格＝该格四头分都低于 `CutGateParams.quality_keep`（缺省 0.05），除非它在 `quality_skipped` 里。"""
    quality_keep: float | None = None
    """打分时 `cut_gate.quality_keep`（进 `cells_quality` 的最低分）：有 `quality_model` 才有；下游（3d）读它，不必另配一份。"""
    quality_skipped: list[CellRef] = Field(default_factory=list)
    """没打分的格：人钉的格（整列人定框或带 `manual` 旗）。下游按「未评」处理；空时不落盘。"""
    col_score: float | None = None
    """cut_gate 列级判官估的「本列切对」的概率（0–1，按组校准；只用第二步内的特征）。影子键：下游先只读不用。
    没算（字框质量模型关着、或没有这组的系数表、或本列没有字）为 None、不落盘。"""

    @model_serializer(mode="wrap")
    def _drop_empty_foreign(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            if not d.get("cells_foreign"):
                d.pop("cells_foreign", None)
            if not d.get("cells_quality"):
                d.pop("cells_quality", None)
            if not d.get("cells_ring"):
                d.pop("cells_ring", None)
            if d.get("quality_model") is None:
                d.pop("quality_model", None)
            if d.get("quality_keep") is None:
                d.pop("quality_keep", None)
            if not d.get("quality_skipped"):
                d.pop("quality_skipped", None)
            if d.get("quality_sum") is None:
                d.pop("quality_sum", None)
            if d.get("col_score") is None:
                d.pop("col_score", None)
        return d


class RowSegmentGateManifest(BaseModel):
    page: int
    admitted: bool
    reject: list[str] = Field(default_factory=list)
    columns: list[RowSegmentGateColumn] = Field(default_factory=list)
    unsupported_layout: bool = False
    """这页是否「版式未支持」（职名/目录类：每列字数非版式格数且逐列不同）。

    **判定落盘、不在前端算**——前端从 `reject` 文本里 startswith 前缀分桶只是
    显示层的事，谁要复核判据得能直接读这个字段与 `n_unsupported_columns`，
    不必去解析中文句子。判据见 `clustering/page_type.py`。
    """
    n_unsupported_columns: int = 0
    """本页「弹性 DP 无解」的列数（判据的原始计数，供复核）。"""
    alt_quality: list[AltQualityCol] = Field(default_factory=list)
    """备选切法列上过了质量分拦截档的格（`CutGateParams.quality_hold_alt` 开才有）。空时不落盘，产物与加字段前相同。"""

    @model_serializer(mode="wrap")
    def _drop_empty_alt_quality(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("alt_quality"):
            d.pop("alt_quality", None)
        return d

    def admitted_columns(self) -> list[RowSegmentGateColumn]:
        return [c for c in self.columns if c.admitted] if self.admitted else []


ROW_SEGMENT_GATE_MANIFEST = register_kind(ProductKindSpec(
    id="row_segment_gate_manifest", title="Step3→4 交接闸裁决",
    storage="numeric", unit="column",
    schema=RowSegmentGateManifest, coord_space=COLUMN_PX))
