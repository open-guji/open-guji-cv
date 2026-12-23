"""候选合并 `glyph_final`（2026-12-21，CV3；CV4 审定的步骤划分）：定字之后把按需 3c 并进收尾，产出带 `evidence.c`／`cand_src` 的最终 cands。

用与收尾 `glyph_analyzer` **同一个 `merge_cell`**、同一组参数（取 `glyph_analyzer` 的参数：topk、oog_norm、cand_src、carve、fuse），
带上 3c 重合一遍——不是把 3c 追加到已出的 cands 后面（那样次序会变：现在的插入序是 3a、3c、3b）。
只给「按需 3c 有记录的格」重合；3c 没触发的格取收尾的原 `FinalRec`，次序与证据不变。

## 与收尾的分工
- `glyph_analyzer`（第三步收尾，位置不动）：书层关掉全格 3c 时不带 3c；放行读的 `near[组].p`、`vis` 都在这里，与 3c 无关。
- 本步（缺省关，定字之后）：只在书层开了按需 3c（`glyph_candidate_late`）时才有产物；全格 3c 的书不开它，收尾里仍带 3c，行为不变。
读 `glyph_final` 的地方（出卡的候选合并、`context_rank`）先看本产物，没有再读 `glyph_analyzer`（`final_or_analyzer`）。

## 备选切法列
<<<<<<< HEAD
2026-12-23 起备选列的触发格也带按需 3c：按需 3c 对备选格有记录的用同一 `merge_cell` 重合，其余取收尾的备选记录；按需 3c 没跑备选就原样取收尾的。
=======
`alt_columns`／`alt_ran` 原样取收尾的（CV4 12-22 审）：备选格不带按需 3c（按需 3c 这一版不给备选列算候选），
与全格 3c 的备选版不同；书层开了 `row_segment.alt_cut` 又开按需 3c 时预检给警告。
>>>>>>> 78591c2b7bb75f9df594f7942e98dc378769f1a9
"""
from __future__ import annotations

import importlib

from pydantic import BaseModel

from ..core.spec import StepSpec
from ..core.step import STEPS, RunContext, register_step, Step
from ..products.kinds.read import ColumnFinal, PageFinal

# 与收尾共用同一个 `merge_cell` 等：经 importlib 取（不新增 Step 模块之间的 import，`test_step_cross_imports` 只许减不许增），
# 依赖写在 `spec.code_deps`（`open_guji_cv.steps.glyph_analyzer`），它一改本步指纹跟着过期。
_GA = importlib.import_module("open_guji_cv.steps.glyph_analyzer")
MODEL, _lib_counts, match_algo, merge_cell = _GA.MODEL, _GA._lib_counts, _GA.match_algo, _GA.merge_cell


class GlyphFinalParams(BaseModel):
<<<<<<< HEAD
    enabled: bool = True
    """开不开候选合并（书级）。缺省开（2026-12-23 转正），随按需 3c；关 glyph_analyzer 的书要把本步与 glyph_candidate_late 一并写 enabled: false。"""
=======
    enabled: bool = False
    """开不开候选合并（书级）。缺省关；开按需 3c 的书要同开。"""
>>>>>>> 78591c2b7bb75f9df594f7942e98dc378769f1a9


@register_step
class GlyphFinalStep(Step):
    spec = StepSpec(
        id="glyph_final", title="3 识字最终候选（合并按需 3c）", version="0.1", unit="cell",
        consumes=("glyph_analyzer", "glyph_match", "glyph_candidate_late"), produces=("glyph_final",),
        optional_consumes=("glyph_near", "cell_traits", "glyph_vis", "glyph_ocr"),
        params=GlyphFinalParams,
        code_deps=("open_guji_cv.steps.glyph_analyzer", "open_guji_cv.groups.near_methods", "open_guji_cv.groups.near_methods._base", "open_guji_cv.groups.near_methods.cnn_small", "open_guji_cv.groups.near_methods.rr_shape", "open_guji_cv.groups.near_methods.wu_shape", "open_guji_cv.groups.near_methods.hou_shape", "open_guji_cv.groups.near_methods.part_shape", "open_guji_cv.groups.near_methods.pair_shape", "open_guji_cv.groups.near_methods.book_knn", "open_guji_cv.groups.near_methods.near_knn", "open_guji_cv.groups.near_methods.stroke_veto", "open_guji_cv.groups.near_methods.flow_shape", "open_guji_cv.groups.near_methods.pair_clf", "open_guji_cv.groups.near_methods.group_disc", "open_guji_cv.groups.near_methods.family_clf", "open_guji_cv.groups.near_methods.flow_solver", "open_guji_cv.clustering.sim_cnn", "open_guji_cv.clustering.fuse_score", "open_guji_cv.groups.release_gate"),
        enabled_by="enabled",
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        ap = ctx.params_for(STEPS["glyph_analyzer"])
        match = ctx.product("glyph_match", page)
        base = ctx.product("glyph_analyzer", page)
        cand = ctx.product("glyph_candidate_late", page)
        cand_by = cand.by_id()                        # 没触发的格不在表里：取收尾的原记录
        base_by = {r.id: r for c in base.columns for r in c.chars}

        def opt(kind):
            try:
                return ctx.product(kind, page)
            except Exception:  # noqa: BLE001 —— 可选上游：没开或没跑就当没有这一路
                return None
        near, traits, vis, ocr = opt("glyph_near"), opt("cell_traits"), opt("glyph_vis"), opt("glyph_ocr")
        near_by = near.by_id_all() if near is not None else {}
        traits_by = traits.by_id() if traits is not None else {}
        vis_by = vis.by_id() if vis is not None else {}
        ocr_by = ocr.by_id() if ocr is not None else {}
        calibrators: dict[str, object] = {}
        if near_by:
            from ..groups.near_methods import load_method
            for gid, spec in (getattr(ctx.params_for(STEPS["glyph_near"]), "groups", None) or {}).items():
                for name, mdir in ((spec or {}).get("methods") or {}).items():
                    calibrators[f"{name}:{gid}"] = load_method(name, mdir)
        algo = match_algo(ctx.params_for(STEPS["glyph_match"]))
        ftab = None
        if ap.fuse:
            from ..clustering.fuse_score import load_table
            from ..groups.near_methods._base import resolve_dir
            ftab = load_table(resolve_dir(ap.fuse))
        carve_map = lib_counts = None
        if ap.cand_src:
            from ..groups.release_gate import carve_pairs
            carve_map = carve_pairs(ap.carve)
            lib_counts = _lib_counts(ctx.params_for(STEPS["glyph_match"]))
        cols = []
        for cm in match.columns:
            chars = []
            for r in cm.chars:
                if r.id in cand_by:
                    chars.append(merge_cell(r, near_by.get(r.id), calibrators, ap.topk, algo, cand_by[r.id],
                                            cand_src=ap.cand_src, carve_map=carve_map, lib_counts=lib_counts,
                                            traits_rec=traits_by.get(r.id),
                                            near_models=near.models if near is not None else None,
                                            vis_rec=vis_by.get(r.id), oog=ap.oog_norm, fuse_table=ftab,
                                            ocr_rec=ocr_by.get(r.id)))
                elif r.id in base_by:
                    chars.append(base_by[r.id])
            cols.append(ColumnFinal(col=cm.col, chars=chars))
<<<<<<< HEAD
        # 备选切法列（alt_cut，定字挑中的列）：按需 3c 对备选触发格有记录的，用同一 `merge_cell` 带 3c 重合；
        # 没记录的格取收尾的备选记录（次序与证据不变）。按需 3c 没跑备选（`alt_ran` 假）时原样取收尾的。
        alt_out = list(base.alt_columns)
        if cand.alt_ran and cand.alt_columns and base.alt_columns:
            from ..products.alt_id import alt_by_col, alt_groups, carry_alt_id
            alt_out = []
            for aid, grp in alt_groups(match.alt_columns):
                acols = {c.col for c in grp}
                m_a = match.with_alt(acols, aid)
                near_a = near.with_alt(acols, aid).by_id_all() if near is not None else {}
                traits_a = traits.with_alt(acols, aid).by_id() if traits is not None else {}
                cand_a = {r.id: r for c in alt_by_col(cand.alt_columns, aid).values() for r in c.chars}
                base_a = {r.id: r for c in alt_by_col(base.alt_columns, aid).values() for r in c.chars}
                got = []
                for cm in m_a.columns:
                    if cm.col not in acols:
                        continue
                    got.append(ColumnFinal(col=cm.col, chars=[
                        merge_cell(r, near_a.get(r.id), calibrators, ap.topk, algo, cand_a[r.id], traits_rec=traits_a.get(r.id),
                                   near_models=near.models if near is not None else None, vis_rec=None, oog=ap.oog_norm,
                                   fuse_table=ftab) if r.id in cand_a else base_a.get(r.id)
                        for r in cm.chars if r.id in cand_a or r.id in base_a]))
                alt_out += carry_alt_id(got, grp)
        return {"glyph_final": PageFinal(page=page, model=MODEL, columns=cols,
                                          alt_columns=alt_out, alt_ran=base.alt_ran)}
=======
        # 备选切法列（alt_cut）：原样取收尾的（备选格不带按需 3c，与全格 3c 的备选版不同；late 与 alt_cut 同开时预检警告）
        return {"glyph_final": PageFinal(page=page, model=MODEL, columns=cols,
                                          alt_columns=list(base.alt_columns), alt_ran=base.alt_ran)}
>>>>>>> 78591c2b7bb75f9df594f7942e98dc378769f1a9
