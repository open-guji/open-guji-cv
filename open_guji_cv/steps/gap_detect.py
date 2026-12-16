"""Step1（版式 plain，无框无界行抄本）列缝探测：一页图 → 正文框、页码、列缝（三段折线虚拟界行）。

顶替刻本链的 `border_detect`、现代链的 `line_detect`。产出**同一种** `borders`（虚拟界行用 VLine 三段折线）
和 `line_index`（列位 body/empty，页码记 `margin`），下游 2a `column_crop` 起一行不改。
算法在 `impl/plain/gap_layout.py`（2026-12-15，HLM 己卯本复原本第 1 册 78 页逐页确认过的两步做法）。
"""

from __future__ import annotations

from pydantic import BaseModel

from ..core.anchor import bbox_tl_to_tr
from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..products.kinds.borders import Borders, HLineRec
from ..products.kinds.line_index import LineIndex, LineRec
from ..impl.plain.gap_layout import GapParams, detect_gaps, layout_to_borders


class GapDetectParams(BaseModel):
    ink_threshold: int = 128     # 灰度低于它算墨
    unit_frac: float = 55 / 827  # 估计列距 u ＝ 页宽 × 本值（只用来缩放下面各阈值）
    speck_px: int = 12           # 去噪：连通域墨点数下限（按 (u/55)² 缩放）
    pageno_max_w: float = 0.58   # 页码团最大宽 × u
    pageno_max_h: float = 1.45   # 页码团最大高 × u
    pageno_min_y: float = 0.73   # 页码团中心须在页高 × 本值以下
    tall_frac: float = 1.45      # 高于 × u 的墨团算正文列
    refine_frac: float = 13 / 55  # 列缝分段细调半宽 × u
    segments: int = 3            # 细调分段数（3＝三段折线）
    min_col_ink: float = 0.1     # 列位墨点数 < × 列距² 记空列位
    pad_frac: float = 0.3        # 上下框在正文框外的余量 × 列距


@register_step
class GapDetectStep(Step):
    spec = StepSpec(
        id="gap_detect", title="1b 列缝探测（无框抄本）", version="1.0", unit="page",
        consumes=("raw_page",), produces=("borders", "line_index"), params=GapDetectParams,
        code_deps=("open_guji_cv.impl.plain.gap_layout",),
        parallel_safe=True,      # 纯函数：只读本页原图
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: GapDetectParams = ctx.params_for(self)  # type: ignore[assignment]
        gray = ctx.raw_page(page)
        H, W = gray.shape[:2]
        gp = GapParams(**{k: v for k, v in p.model_dump().items() if k in GapParams.__dataclass_fields__})
        lay = detect_gaps(gray, expected_cols=ctx.book.expected_cols, p=gp)
        res = layout_to_borders(lay, pad_frac=p.pad_frac)
        if res is None:
            borders = Borders(width=W, height=H, expected_cols=0,
                              top=HLineRec(y_at_right=0.0, slope=0.0, kind="top"),
                              bottom=HLineRec(y_at_right=float(H - 1), slope=0.0, kind="bottom"),
                              verticals=[])
        else:
            borders = Borders.from_result(res, len(lay.col_kinds))

        def tr(x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
            return bbox_tl_to_tr((float(x0), float(y0), float(x1), float(y1)), W)

        lines: list[LineRec] = []
        if not lay.blank:
            bx0, by0, bx1, by1 = lay.body
            for k, (kind, r, l) in enumerate(zip(lay.col_kinds, lay.gaps[:-1], lay.gaps[1:]), 1):
                xl, xr = min(l), max(r)
                lines.append(LineRec(col=k, kind=kind, width=float(xr - xl),
                                     **dict(zip(("x0", "y0", "x1", "y1"), tr(xl, by0, xr, by1)))))
        if lay.pageno is not None:
            x0, y0, x1, y1 = lay.pageno
            lines.append(LineRec(col=None, kind="margin", width=float(x1 - x0), flags=["page_number"],
                                 **dict(zip(("x0", "y0", "x1", "y1"), tr(x0, y0, x1, y1)))))
        for (x0, y0, x1, y1) in lay.others:
            lines.append(LineRec(col=None, kind="noise", width=float(x1 - x0),
                                 **dict(zip(("x0", "y0", "x1", "y1"), tr(x0, y0, x1, y1)))))
        block = None if lay.blank else tr(*lay.body)
        n_body = sum(1 for k in lay.col_kinds if k == "body")
        return {"borders": borders,
                "line_index": LineIndex(page=page, width=W, height=H, em=None, pitch=lay.pitch,
                                        n_body=n_body, block=block, lines=lines)}
