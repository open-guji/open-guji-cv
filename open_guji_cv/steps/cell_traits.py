"""3d 字块图的其他特征 `cell_traits`（2026-11-28，CV3 第三步重构 W3；Sheldon 11-27 定的方向）。

切的动作留在第二步，「这格图有没有毛病」的判断都收到这里：每格每个键出一个**原始分**（不是概率）——
`cut`（字被切断）、`border`（混入边框）、`residue`（混入上下字残留）、`stain`（背景污染／印章遮挡）、
`merged`（两字并一格）、`blank`（空格有墨／非字），可加键。**不定字、不判放行、不改上游产物**；
收尾 `glyph_analyzer` 把分原样放进每格 `traits`，以后有人裁标注标定成 p 再进 `p_map`。

判法与各子判据的来源（cell_shrink 的 flags、guji-manager `review/seg_defect` 的同字对照／端区框线／并格低谷、
`steps/occlusion` 的背景墨点与印章重叠、seed_admit `_blank_ink_pass` 的图像部分）见 `clustering/cell_traits.py` 模块头。
那几处现役代码一行没动，这里是另算一份。

## 读什么

- `char_index`（每格字框、flags）＋ `char_patch`（最终字块，形状量都在它上面量，与 seg_defect、extractor 同口径）；
- 原图 `ctx.raw_page`：格四周的中等墨点密度、列端字块框边上的压墨（要看字块框以外）。`bbox_page` 原点在右上角，
  一律经 `core.anchor`（`to_cv`／`crop_patch`）换算，不自己镜像；
- 可选 `glyph_match`：3a 首位字做本页同字对照、3a 置信给 `blank`；没跑就没有这两路；
- 可选 `cells`（Step3）：格高 `period`、版框位置（判列首／列尾格）、选中切线的 `seam_ink`；
- 可选 `seals`：大印（stain）／小印（crisp）外框重叠。

## 同字参照只取本页

一页一页跑，参照取本页 3a 判 same、离本列首末各 `same_margin` 格以外的格，同字（整字、夹注分开）≥ `same_min_ref` 个才比；
跨页取参照会让一页的产物依赖别的页，指纹管不住。

`enabled: false`（缺省）＝不跑（`StepSpec.enabled_by`），各书产物不受影响。
"""
from __future__ import annotations

import statistics

from pydantic import BaseModel, Field, model_serializer

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..products.alt_id import alt_by_col
from ..products.kinds.read import ColumnTraits, PageTraits, TraitRec

MODEL = "cell-traits/0"
#: 开 `residue_touch` 时产物里的判法口径（residue 只认贴边块、孤立墨点进 stain 证据 speck）
MODEL_TOUCH = "cell-traits/0+touch"


#: 分带校准表 v1（dataset `cell-traits/gold-random` v1，592 格随机分层金标；ai-team `domain/CV/CV3/3d-calib-random-1209/`）。
#: 带＝max(cellq 四头分) 的 <0.05／0.05–0.3／0.3–0.7／≥0.7；值＝带内坏格率（defect＝任一类字框坏，foreign＝带入邻字＋框线）。
P_BANDS_V1 = {"edges": [0.05, 0.3, 0.7], "defect": [0.006, 0.033, 0.071, 0.39], "foreign": [0.006, 0.025, 0.026, 0.19],
              "src": "gold-random/v1"}


class CellTraitsParams(BaseModel):
    enabled: bool = True
    """开不开 3d（书级）。**2026-12-09 起缺省开**（Sheldon 12-09：后面的书 process 时格子尽量多带 cell-traits）；关＝`enabled: false`。"""
    same_min_ref: int = 3
    """本页同字参照至少几个才做同字对照（seg_defect 全册取 5；本页取 3）。"""
    same_margin: int = 2
    """同字参照只取离本列首末各这么多格以外的格（列中格，seg_defect 同）。"""
    alt_columns: bool = True
    """备选切法列（`char_index.alt_columns`）也出特征（2026-11-29）：按备选字块图、备选 cells 量；同字参照与墨量中位沿用主切法那页的。
    2026-12-21 起缺省开（没有备选列的书产物逐位不变）；**缺省不进参数指纹，写 false 才进**。"""
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：CV4 的 3d 特征口径（降 residue 旗到 0.3），影响放行侧误报／漏报的权衡，须过 CV4 的 cell-traits 金标复核，不由 CV2 单方面缺省开；已交 CV4。**
    residue_touch: bool = False
    """residue 只认贴着字块上／下边的块，不贴边的孤立墨点记进 stain 证据 `speck`，edge_blob 旗降到 0.3（2026-11-29，
    dataset `cell-traits/gold` v1：Sheldon 人裁 residue 误报多是背景污点）。缺省关，**只在开时进参数指纹**。"""

    cellq: bool = True
    """cut／merged／split 三键改取第二步出口闸字框质量模型 cellq 的头分（trunc／merge／split，2026-12-08，Sheldon 12-07 定、CV2 同意）：
    读 `row_segment_gate_manifest.columns[].cells_quality[]`。列有 `quality_model` 且格不在 `quality_skipped`＝已评；已评而不在
    `cells_quality`＝四头都低于 `cellq_keep`；列没有 `quality_model`、或格在 `quality_skipped`＝未评，该格三键仍用 3d 自己的分
    （`cut`、`merged`；`split` 不出）。缺省关，**只在开时进参数指纹**。"""
    cellq_keep: float = 0.3
    """cellq 的 `cut_gate.quality_keep` 兜底值：manifest 列里有 `quality_keep`（CV2 起，非缺省才落）就读它，否则用这里：已评而不在清单的格，三头分记「<它」。须与那本书 cut_gate 的值一致。"""
    p_map: bool = True
    """每格 `evidence.p_map`＝{键: 分}（CV4 4c 影子读者读它，2026-12-08）。**p 未校准前同键写原始分**，并写 `evidence.calibrated=False`；
    有校准表之后同口径换成概率、`calibrated=True`。缺省关，**只在开时进参数指纹**。"""

    p_bands: dict | None = Field(default_factory=lambda: dict(P_BANDS_V1))
    """分带校准表（2026-12-09，gold-random v1）：{"edges": [0.05, 0.3, 0.7], "defect": [p0,p1,p2,p3], "foreign": [p0,p1,p2,p3], "src": "…"}。
    开 `p_map` 且 `cellq` 且 `cellq_keep` ≤ edges[0] 时，已评格（scored／below_keep）按 max(cellq 四头分) 落带，`evidence.p_map` 里
    `defect`（任一类字框坏）、`foreign`（带入邻字＋框线）写带内坏格率，`evidence.calibrated_keys` 记这两个键、`evidence.p_src` 记来源；
    其余键仍是原始分、`calibrated=False`。未评格或 `cellq_keep` 太大分不出 s0／s1 时不写这两个键。缺省空，**只在开时进参数指纹**。"""

    @model_serializer(mode="wrap")
    def _drop_alt_off(self, handler):
        d = handler(self)
        if isinstance(d, dict):
            if d.get("alt_columns"):
                d.pop("alt_columns", None)
            if not d.get("residue_touch"):
                d.pop("residue_touch", None)
        return d


def _opt(ctx: RunContext, kind: str, page: int):
    """可选上游：没跑、没开就当没有这一路。"""
    try:
        return ctx.product(kind, page)
    except Exception:  # noqa: BLE001
        return None


def _conf3a(m) -> float | None:
    if m is None:
        return None
    if m.verdict == "same":
        return 1.0
    if m.candidates:
        return max(0.0, min(1.0, float(m.candidates[0][1])))
    return max(0.0, min(1.0, float(m.cov or 0.0)))


def _top_char(m) -> str | None:
    if m is None:
        return None
    if m.verdict == "same" and m.char:
        return m.char
    return str(m.candidates[0][0]) if m.candidates else m.char


def _cellq_by_col(gm) -> dict[int, dict]:
    """出口闸 manifest → {列号: {"model", "skipped": {(slot, sub)}, "cells": {(slot, sub): CellQuality}}}；只含有 `quality_model` 的列。"""
    out: dict[int, dict] = {}
    for c in (gm.columns if gm is not None else []):
        if not c.quality_model:
            continue
        out[c.col] = {"model": c.quality_model, "keep": getattr(c, "quality_keep", None),
                      "skipped": {(r.slot, r.sub) for r in c.quality_skipped},
                      "cells": {(q.slot, q.sub): q for q in c.cells_quality}}
    return out


def apply_cellq(scores: dict, ev: dict, qcol: dict | None, slot: int, sub, keep: float) -> None:
    """cut／merged／split 取 cellq 头分（trunc／merge／split）。未评的格不动（仍是 3d 自己的 cut／merged），证据记 `src=own`。"""
    if not qcol or (slot, sub) in qcol["skipped"]:
        ev["cellq"] = {"src": "own", "state": "unrated"}
        return
    q = qcol["cells"].get((slot, sub))
    own = {"cut": scores.get("cut"), "merged": scores.get("merged")}
    if q is None:      # 四头都 < keep：具体值不知道，记上界
        ev["cellq"] = {"src": "cellq", "model": qcol["model"], "state": "below_keep", "keep": keep, "own": own}
        scores["cut"] = scores["merged"] = scores["split"] = scores["foreign"] = 0.0     # 记 0 表示「<keep」，精确值见 evidence.cellq.keep
        return
    ev["cellq"] = {"src": "cellq", "model": qcol["model"], "state": "scored", "own": own,
                   "foreign": q.foreign, "trunc": q.trunc, "merge": q.merge, "split": q.split, "hold": bool(q.hold)}
    scores["cut"], scores["merged"], scores["split"] = float(q.trunc), float(q.merge), float(q.split)
    scores["foreign"] = float(q.foreign)      # 带进邻字／版框线／界行的墨（border、residue 的合并口径，3d 自己的两键照旧）


def band_p(ev: dict, bands: dict | None, keep: float) -> dict[str, float]:
    """cellq 已评格按 max(四头分) 落带，给 {defect, foreign} 的带内坏格率；未评、keep 太大分不出 s0／s1、没表时给 {}。"""
    q = ev.get("cellq") if bands else None
    if not q or q.get("src") != "cellq":
        return {}
    edges = list(bands["edges"])
    if q["state"] == "below_keep":
        if keep > edges[0]:
            return {}
        m = 0.0
    else:
        m = max(q["foreign"], q["trunc"], q["merge"], q["split"])
    i = sum(1 for e in edges if m >= e)
    return {k: float(bands[k][i]) for k in ("defect", "foreign") if k in bands}


def _seam_by_slot(cc_cells) -> dict[int, int]:
    """Step3 选中切线的穿墨，按格号（切线上下两格都记，取大）。"""
    out: dict[int, int] = {}
    for cut in (getattr(cc_cells, "cut_candidates", None) or []):
        if cut.chosen is None or not cut.candidates or cut.chosen >= len(cut.candidates):
            continue
        si = int(cut.candidates[cut.chosen].seam_ink or 0)
        for s in (cut.slot_above, cut.slot_below):
            if s is not None:
                out[int(s)] = max(out.get(int(s), 0), si)
    return out


def column_end(r, lo: int, hi: int, cc_cells, period: float) -> str | None:
    """列首格（本列第一个字格、贴上版框一格高以内）给 "top"，列尾格给 "bottom"（seg_defect `_at_frame_end`）。
    没有 Step3 版框位置时只按本列首末格认。"""
    top_b = getattr(cc_cells, "border_top", None) if cc_cells is not None else None
    bot_b = getattr(cc_cells, "border_bottom", None) if cc_cells is not None else None
    if r.slot == lo and (top_b is None or not period or r.bbox_col[1] <= top_b + period):
        return "top"
    if r.slot == hi and (bot_b is None or not period or r.bbox_col[3] >= bot_b - period):
        return "bottom"
    return None


@register_step
class CellTraitsStep(Step):
    spec = StepSpec(
        id="cell_traits", title="3d 字块图其他特征", version="0.1", unit="cell",
        consumes=("char_index", "char_patch", "raw_page"),
        optional_consumes=("glyph_match", "cells", "seals", "row_segment_gate_manifest"),
        produces=("cell_traits",),
        params=CellTraitsParams,
        code_deps=("open_guji_cv.clustering.cell_traits", "open_guji_cv.clustering.extractor"),
        enabled_by="enabled",
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        from ..clustering import cell_traits as T

        p: CellTraitsParams = ctx.params_for(self)  # type: ignore[assignment]
        chars = ctx.product("char_index", page)
        match = _opt(ctx, "glyph_match", page)
        cells = _opt(ctx, "cells", page)
        seals = _opt(ctx, "seals", page)
        qcols = _cellq_by_col(_opt(ctx, "row_segment_gate_manifest", page)) if p.cellq else {}
        seal_list = list(seals.seals) if seals is not None else []
        stain_page = any(s.kind == "stain" for s in seal_list)
        gray = ctx.raw_page(page)
        dots = T.medium_dots(gray)

        def measure(columns, mrec, ccells, shared=None):
            """一套列（主切法 `columns` 或备选 `alt_columns`）逐格量。`shared`＝(本页同字参照, 字块墨量中位)：
            主切法那遍自己算并返回，备选那遍沿用（同一页同一批字，备选格网只换框，不换参照）。"""
            # 第一遍：读字块、量形状
            body: dict[int, list] = {}
            patches: dict[str, object] = {}
            shapes: dict[str, dict] = {}
            errs: dict[str, str] = {}
            for cc in columns:
                rs = [r for r in cc.chars if r.patch_key and r.cell_type != "empty"]
                if not rs:
                    continue
                body[cc.col] = rs
                for r in rs:
                    try:
                        patches[r.id] = ctx.image("char_patch", r.patch_key)
                    except Exception as e:  # noqa: BLE001 —— 一格读不出不拖累整页，记进证据
                        patches[r.id] = None
                        errs[r.id] = f"{type(e).__name__}: {str(e)[:80]}"
                    shapes[r.id] = T.patch_shape(patches[r.id], p.residue_touch)

            if shared is None:
                # 本页同字参照（列中格、3a 判 same）与本页字块墨量中位（整字、夹注分开）
                items = []
                for col, rs in body.items():
                    lo, hi = min(r.slot for r in rs), max(r.slot for r in rs)
                    for r in rs:
                        m = mrec.get(r.id)
                        if m is not None and m.verdict == "same" and m.char and lo + p.same_margin <= r.slot <= hi - p.same_margin:
                            pt = patches.get(r.id)
                            sh = shapes[r.id]
                            items.append((m.char, bool(r.sub), sh["h"], int(pt.shape[1]) if pt is not None else 0, sh["w"]))
                refs = T.same_char_refs(items, p.same_min_ref)
                ink_med: dict[bool, float] = {}
                for sub in (False, True):
                    v = [shapes[r.id]["ink"] for rs in body.values() for r in rs if bool(r.sub) == sub and shapes[r.id]["ink"]]
                    ink_med[sub] = float(statistics.median(v)) if v else 0.0
                shared = (refs, ink_med)
            refs, ink_med = shared

            cols = []
            for cc in columns:
                rs = body.get(cc.col)
                if not rs:
                    continue
                c_cells = ccells.get(cc.col)
                period = float((c_cells.period if c_cells is not None else None) or (cells.period if cells else None)
                               or T.slot_period(rs))
                jz = [r.height for r in rs if r.sub and r.height]
                jz_med = float(statistics.median(jz)) if jz else 0.0
                seam = _seam_by_slot(c_cells) if c_cells is not None else {}
                lo, hi = min(r.slot for r in rs), max(r.slot for r in rs)
                out = []
                for r in rs:
                    m = mrec.get(r.id)
                    end = column_end(r, lo, hi, c_cells, period)
                    tc = _top_char(m)
                    ref = refs.get((tc, bool(r.sub))) if tc else None
                    bp = r.bbox_page
                    scores, ev = T.score_cell(
                        patches.get(r.id), shapes[r.id], flags=r.flags, end=end, height=float(r.height or 0.0),
                        sub=bool(r.sub), period=period, merge_base=(jz_med if r.sub else period), ref=ref,
                        seam_ink=(seam.get(r.slot) if c_cells is not None else None), stain_page=stain_page,
                        edge=(T.edge_ink(gray, bp, end == "bottom") if end and bp is not None else None),
                        density=(T.dot_density(dots, bp, gray.shape[:2]) if bp is not None else None),
                        seal_ov=(T.seal_overlap(bp, seal_list) if bp is not None and seal_list else None),
                        page_ink_med=ink_med[bool(r.sub)], conf3a=_conf3a(m), residue_touch=p.residue_touch)
                    ev["cut"]["ref_char"] = tc if ref is not None else None
                    qc = qcols.get(cc.col)
                    keep = (qc or {}).get("keep") or p.cellq_keep    # manifest 记了该列的 quality_keep 就用它
                    if p.cellq:
                        apply_cellq(scores, ev, qc, r.slot, r.sub, keep)
                    if p.p_map:
                        ev["p_map"] = {k: round(float(v), 4) for k, v in scores.items()}
                        ev["calibrated"] = False
                        bp = band_p(ev, p.p_bands, keep) if p.cellq else {}
                        if bp:
                            ev["p_map"].update(bp)
                            ev["calibrated_keys"] = sorted(bp)
                            ev["p_src"] = p.p_bands.get("src", "")
                    if r.id in errs:
                        ev["patch_err"] = errs[r.id]
                    out.append(TraitRec(id=r.id, slot=r.slot, sub=r.sub, scores=scores, evidence=ev))
                cols.append(ColumnTraits(col=cc.col, chars=out))
            return cols, shared

        mrec = {r.id: r for c in (match.columns if match else []) for r in c.chars}
        ccells = {c.col: c for c in (cells.columns if cells else [])}
        cols, shared = measure(chars.columns, mrec, ccells)
        alt: list = []
        ran = bool(p.alt_columns and chars.alt_columns)
        if ran:
            # 备选列：同号同 id，所以 3a／cells 都换成备选那份（`glyph_match.alt_columns`、`cells.alt_columns`），不读主切法的
            from ..products.alt_id import alt_groups, carry_alt_id
            mgrp = dict(alt_groups(match.alt_columns if match else []))
            for aid, grp in alt_groups(chars.alt_columns):          # 一列多份备选（`alt_k`）：每份各一遍，3a／cells 取同一份
                amrec = {r.id: r for c in mgrp.get(aid, []) for r in c.chars}
                accells = alt_by_col(cells.alt_columns if cells else [], aid)
                got, _ = measure(grp, amrec, accells, shared)
                alt += carry_alt_id(got, grp)
        return {"cell_traits": PageTraits(page=page, model=(MODEL_TOUCH if p.residue_touch else MODEL), columns=cols, alt_columns=alt, alt_ran=ran)}
