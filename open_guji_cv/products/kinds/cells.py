"""cells：Step3 单列文字切分的产物（numeric）。

坐标在**列图坐标**（COLUMN_PX，左上原点）；`quad_page` 是同一格四角经 Step2
逆映射回原图、再换算到规范空间 raw_page_px@top-right 的结果（没有映射时为 None）。
slot 编号：正文 1..n_body_slots，抬头格 -n_raised..-1，跳过 0；pos 是 1 起的物理位置（书级 `jiazhu_step.row_split` 切过的列例外：雙行小注段按小字分行，pos／slot／boundaries 都是逻辑编号，段内本行第几字、段后顺延，列旗 `jiazhu_row_split+N`，见 `row_boundaries.segment_column`）。
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_serializer, field_validator, model_serializer

from ...core.spec import COLUMN_PX, ProductKindSpec
from ...core.step import register_kind
from ..alt_id import alt_by_col

Point = tuple[float, float]


# ── 折线落盘压缩（2026-11-27，CV2，Sheldon 定「折线只存拐点」）────────────────
# 折线（格的 seam_top／seam_bottom、切点候选的 y）在内存里是「每个 x 一个 y」的整数表（长约一列宽，二百来个）；
# 落盘（model_dump(mode="json")，产物 store 就是这么写的）改存游程 {"n": 长度, "runs": [[x, y], …]}：
# 每段从 x 起、到下一段的 x 之前 y 都是这个值。**无损**：载入时（field_validator）展开回原表，旧产物的逐 x 表照读，
# 所以经本模型读写的代码一行不用改、第四步逐字节不变。史記 42 册 40 页 row_segment 产物 13.9MB → 7.0MB。
# 直接读产物 JSON 的脚本用 `seam_ys()` 展开。本模块不在任何 Step 的 code_deps 里，改它不让产物过期。

def seam_runs(ys: list[int] | None) -> dict | None:
    """逐 x 的 y 表 → 游程 {"n", "runs"}；None／空表原样返回。"""
    if not ys:
        return ys
    runs = [[0, int(ys[0])]]
    for x in range(1, len(ys)):
        if ys[x] != ys[x - 1]:
            runs.append([x, int(ys[x])])
    return {"n": len(ys), "runs": runs}


def seam_ys(v) -> list[int] | None:
    """折线落盘的两种写法（游程 dict，或旧的逐 x 表）→ 逐 x 的 y 表。直接读产物 JSON 的代码用它。"""
    if v is None or isinstance(v, list):
        return v
    n, runs = int(v["n"]), v["runs"]
    out: list[int] = []
    for i, (x, y) in enumerate(runs):
        end = runs[i + 1][0] if i + 1 < len(runs) else n
        out.extend([int(y)] * (int(end) - int(x)))
    return out


class CellRec(BaseModel):
    slot: int  # 格位号（版式上的第几格，从 1；抬头格可为 0 或负）
    pos: int  # 列内第几个字位（从 1，不含抬头偏移）
    y0: float  # 格上界（列图坐标）
    y1: float  # 格下界（列图坐标）
    x0: float  # 格左界（列图坐标）
    x1: float  # 格右界（列图坐标）
    kind: str                      # char | blank | jiazhu_a | jiazhu_b | jiazhu_solo | punct（现代链）
    sub: str | None = None         # a / b / None（jiazhu_solo 也是 None：單行小注不配对，见 row_boundaries.CELL_KINDS）
    order: int  # 列内读序（从 1；雙行小注先右后左）
    gap_center: float | None = None  # 雙行小注两行之间的分界 x（列图坐标）；非小注为 None
    ink_ratio: float = 0.0  # 格内墨占比
    raised: bool = False  # 格顶高出 border_top 超过 raise_tol（抬头格）
    suspect_jiazhu_body: bool = False      # 疑似被缝位骗过的整宽正文字（jiazhu_split.suspect_full_width_cells）
    quad_page: list[Point] | None = None   # 原图规范空间四角 [(x,y)…]，右上原点
    seam_top: list[int] | None = None      # 折线缝（列图坐标，每 x 一个 y，从 x0 起）；见 seg/seam.py。落盘存游程（见 seam_runs）
    seam_bottom: list[int] | None = None  # 下边的折线缝（同 seam_top）
    flags: list[str] = Field(default_factory=list)   # 现代链 row_segment_runs 的项级标记（small / tall / punct_absorbed）

    @field_validator("seam_top", "seam_bottom", mode="before")
    @classmethod
    def _seam_in(cls, v):
        return seam_ys(v)

    @field_serializer("seam_top", "seam_bottom", when_used="json")
    def _seam_out(self, v):
        return seam_runs(v)


class SeamCandidate(BaseModel):
    """一个「切点候选」在某个 char–char 相邻处的一条可选切线（列图坐标）。

    候选的单位是**切点**不是格位：一个切点同时决定 slot k 的下边界与 slot k+1 的上边界。
    所以候选挂在 `ColumnCells` 上，与 `boundaries` 对齐，而不是挂在 `CellRec` 上
    （那样同一组数据要存两份，且表达不了「同时动上下两格」）。
    """
    kind: str                      # straight | seam_narrow | seam_wide | unet_seam | period_up | period_dn（后三种 = L3 扩池，只在升级切点上出现）
    y: list[int] | None = None     # 折线逐列 y（从 content_x[0] 起）；straight 为 None
    seam_ink: int = 0              # 这条线穿过的墨量（下游打分可用，也便于审计）
    dev_max: int = 0               # 相对直线的最大偏移 px（0 = 与直线重合）
    agree: float | None = None     # U-Net 裁判的置信加权一致率 [0,1]（seg/cut_select.py）；没过裁判为 None
    dis_unet: int | None = None    # 与 U-Net 归属分歧的最大连通块 px（2026-09-15 L2′ 升级门槛看它）

    @field_validator("y", mode="before")
    @classmethod
    def _y_in(cls, v):
        return seam_ys(v)

    @field_serializer("y", when_used="json")
    def _y_out(self, v):
        return seam_runs(v)


class CutPointCandidates(BaseModel):
    """第 k 个切点（slot k 与 slot k+1 之间）的全部候选。

    `chosen` 是现役算法选中的下标；其余候选**留着不删**——它们是攒给下游打分函数的样本。
    """
    k: int                         # 切点序号，与 boundaries 对齐
    y: float                       # 直线位置（= boundaries[k]），便于下游不查表
    slot_above: int  # 切点上方那格的 slot
    slot_below: int  # 切点下方那格的 slot
    candidates: list[SeamCandidate] = Field(default_factory=list)  # 这个切点的全部候选切线
    chosen: int | None = None      # 现役选中的候选下标；None = 这个切点没有候选
    chosen_by: str | None = None   # 谁选的：rule（现役规则）| unet（裁判改选，2026-09-14 起）| human（裁决表收敛）
    escalate: bool = False         # L2′（2026-09-15）：所选切法与 U-Net 分歧块 ≥100px，本层拿不准，交下游再审；顺序闸按它出卡
    escalate_reason: str | None = None  # escalate 为真时的原因
    origin: str = "touching"       # touching（直线穿墨）| split_suspect（L0′：直线干净但一矮一高且矮格墨满，只为探针而建）


class ColumnCells(BaseModel):
    col: int  # 列号，右→左从 1
    ok: bool                       # segment_column 有解
    error: str | None = None  # 无解时的原因
    n_body_slots: int  # 版式正文格数（每列字数）
    n_raised: int = 0  # 本列抬头多出的格数
    period: float | None = None  # 本列格高（px）
    ref_w: float | None = None  # 本列参考字宽（px）
    content_x: tuple[float, float] | None = None  # 文字带 [x_lo, x_hi)（列图坐标）
    border_top: float | None = None  # 上版框在列图里的 y
    border_bottom: float | None = None  # 下版框在列图里的 y
    top_slack: float = 0.0  # 首格可往上越过 border_top 的像素数（来自闸）
    boundaries: list[float] = Field(default_factory=list)  # 直线格线 y 表（列图坐标，自上而下）
    cells: list[CellRec] = Field(default_factory=list)  # 逐格，按读序
    cut_candidates: list[CutPointCandidates] = Field(default_factory=list)
    """直线格线穿墨的 char–char 相邻处的全部候选切线；不下传候选时为空。"""
    em: float | None = None            # 现代链：本列字身高估计
    pitch: float | None = None         # 现代链：本列字–字中心距
    flags: list[str] = Field(default_factory=list)   # 现代链列级标记（suspect_jiazhu / empty）
    # ── 多备选（row_segment `alt_k`，跨板块接口第二节，2026-12-01）。三项都是 None 时**不落盘**（见下），没开 `alt_k` 的产物逐字节不变。
    alt_id: str | None = None          # 备选列的号：a1、a2…（同一列的备选按出的先后排；主切法那份为 None）
    origin: str | None = None          # 备选的来源：noprior｜nojz｜table｜col_slots｜n-1｜n+1｜lattice｜judge｜model（见 row_segment.ALT_ORIGINS）
    cut_score: dict | None = None      # 切法分（三项并存）：{judge_min, judge_mean, split}；开 `alt_k` 时有备选的列主切法那份也带
    # ── 逐线候选（row_segment `lattice`，影子键，2026-12-01）。None 时**不落盘**，没开的产物逐字节不变。主链不读（tests/cut/test_lattice.py）。
    lattice: list[dict] | None = None  # 候选切线，落盘是按轨的平行数组（seg/lattice.py `pack`）；逐条读用 `lattice_rows()`
    lattice_n_hint: int | None = None  # 期望格数提示（＝本列 n_body_slots；逐列字数表开着时就是表里的格数），挑路约束段数用
    # ── 人钉整列格（manual_cells）：钉子内容指纹（换算前的钉子，`row_segment_pins.pin_sha`），过期判据按它比，换算位移再小的钉子改动也认得出。None 时不落盘。
    pin_sha: str | None = None

    def lattice_rows(self) -> list[dict]:
        """逐线候选逐条：[{lid, track, y, origin, feat: {ink, cross, judge?, seam_ink?}, near_k, removable?}]（没出候选为空表）。"""
        from ...seg.lattice import unpack
        return unpack(self.lattice)

    @model_serializer(mode="wrap")
    def _drop_none_alt(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            for k in ("alt_id", "origin", "cut_score", "lattice", "lattice_n_hint", "pin_sha"):
                if d.get(k) is None:
                    d.pop(k, None)
        return d


class PageCells(BaseModel):
    page: int  # 页号
    period: float | None  # 页级格高（正文列共识，px）
    ref_w: float | None  # 页级参考字宽（px）
    columns: list[ColumnCells]  # 逐列切分结果

    alt_columns: list[ColumnCells] = Field(default_factory=list)
    """备选切法（row_segment `alt_cut`，2026-11-03）：格位表与图不合的列另切一份不带先验的格网，Step4/5 照样裁、认，
    由 align_ref 坐标对位挑和整理本吻合多的那份（`PageAlignRef.alt_cols`）。不和 `columns` 混放——`.column(col)`
    只取第一个同号列。空表**不落盘**（见下），没开 `alt_cut` 的产物逐字节不变。"""

    @model_serializer(mode="wrap")
    def _drop_empty_alt(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not d.get("alt_columns"):
            d.pop("alt_columns", None)
        return d

    def with_alt(self, cols, alt_id=None):
        """把 `cols` 里列号的列换成备选那份的副本（align_ref 试算、seed_admit 取选中份共用）；`cols` 空就原样返回。"""
        cols = set(cols or ())
        if not cols:
            return self
        alt = alt_by_col(self.alt_columns, alt_id)
        return self.model_copy(update={"columns": [alt.get(c.col, c) if c.col in cols else c for c in self.columns],
                                        "alt_columns": []})

    def column(self, col: int) -> ColumnCells | None:
        return next((c for c in self.columns if c.col == col), None)

    def alt_of(self, col: int, alt_id: str | None = None) -> ColumnCells | None:
        """第 `col` 列的备选：给 `alt_id` 取那一份；不给取第一份（旧产物没有 alt_id 的那份读作 a1）。"""
        for c in self.alt_columns:
            if c.col == col and (alt_id is None or (c.alt_id or "a1") == alt_id):
                return c
        return None


CELLS = register_kind(ProductKindSpec(
    id="cells", title="2d 字格", storage="numeric", unit="column",
    schema=PageCells, coord_space=COLUMN_PX))
