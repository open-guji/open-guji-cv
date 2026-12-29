"""3f 外部单字 OCR `glyph_ocr`（2026-12-04，CV3；Sheldon 12-03「放到 3c 候选里、作为新信号进收尾」）。

只看字块图：每格字块过 Unicode 出字模型（`clustering/uni_ocr.py`，fang718 PP-OCRv6 微调，覆盖 Unicode 17 全部表意字），
留前 `topk` 个 [[字, 分]]（分＝该字在各时间步的最大概率，未校准）。**不判放行、不改别的小步的结果**。
用它的地方都是可选的：3c `glyph_candidate.ocr_fuse`（并进候选重排）、收尾 `glyph_analyzer`（候选的 `evidence.glyph_ocr`）。

排在 3c 之前跑（3c 要读它）。产物 kind 与 3c 同形（`PageCand`，`fam_of` 恒空）。

## 缺省关

`enabled: false`（缺省）＝不跑（`StepSpec.enabled_by`），各书产物不受影响。开要装 extra `onnx`（`onnxruntime`）、
`guji model fetch` 取回 `models/glyph_ocr_unicode_v1/`。
"""
from __future__ import annotations

from pydantic import BaseModel

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..products.kinds.chars import CharRec
from ..products.kinds.read import CandRec, ColumnCand, PageCand


#: 开关清理 12-27（CV3 批 6）：全库零覆写，收成模块常量。
OCR_TOPK = 50


class GlyphOcrParams(BaseModel):
    enabled: bool = False
    """开不开 3f（书级）。**缺省关，不是疏忽**（2026-12-21 开关缺省开扫描）：要外部 OCR 模型（`uni-ocr@…`）、约 1 秒/格，
    Sheldon 12-04 定全唐文 061 起暂停；只在「生僻字多、旧 3b 覆盖不到」的书开（康熙字典：03 册 395 个人裁格单用 OCR 首位 79.2%，旧 3b 66.8%）。
    适用该类书的写在书层。"""
    model: str = ""
    """模型版本 `uni-ocr@<sha 前 12 位>`，**自动填**，yaml 里不用写；进参数指纹（换模型本步与下游过期）。"""

    def model_post_init(self, _ctx) -> None:
        if self.enabled and not self.model:
            from ..clustering.uni_ocr import model_version
            object.__setattr__(self, "model", model_version())


@register_step
class GlyphOcrStep(Step):
    spec = StepSpec(
        id="glyph_ocr", title="3f 外部单字 OCR", version="0.1", unit="cell",
        consumes=("char_index", "char_patch"), produces=("glyph_ocr",),
        params=GlyphOcrParams,
        needs=("model",),
        code_deps=("open_guji_cv.clustering.uni_ocr",),
        enabled_by="enabled",
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: GlyphOcrParams = ctx.params_for(self)  # type: ignore[assignment]
        chars = ctx.product("char_index", page)
        return {"glyph_ocr": PageCand(page=page, model=p.model, columns=self._cols(ctx, p, chars.columns))}

    def _cols(self, ctx: RunContext, p: GlyphOcrParams, columns) -> list[ColumnCand]:
        from ..clustering.uni_ocr import recognize
        queue: list[tuple[int, CharRec]] = []
        imgs: list = []
        col_recs: dict[int, list[CandRec]] = {}
        for cc in columns:
            if not cc.ok:
                continue
            col_recs[cc.col] = []
            for r in cc.chars:
                if r.cell_type != "char" or not r.patch_key:
                    continue
                try:
                    imgs.append(ctx.image("char_patch", r.patch_key))
                except Exception:  # noqa: BLE001 —— 单格图读不出：留一条 ran=False，不拖累整页
                    col_recs[cc.col].append(CandRec(id=r.id, slot=r.slot, sub=r.sub, ran=False))
                    continue
                queue.append((cc.col, r))
        if imgs:
            for (col, r), cands in zip(queue, recognize(imgs, OCR_TOPK)):
                col_recs[col].append(CandRec(id=r.id, slot=r.slot, sub=r.sub, cands=cands))
        return [ColumnCand(col=cc.col, chars=col_recs.get(cc.col, [])) for cc in columns if cc.ok]
