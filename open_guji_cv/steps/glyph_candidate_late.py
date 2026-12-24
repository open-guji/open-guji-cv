"""3c 按需候选 `glyph_candidate_late`（2026-12-21，CV3；Sheldon 12-21 定「候选只在 3a／3b 没放行、需要它的时候才跑」，
CV0 定触发集合与产物约定，CV4 审了步骤划分；约定全文见 ai-team `domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md` 第九、十节）。

放在定字 `char_decide` **之后**：只给 `post_decide_v2`（定字没放行＋放行通道不在强通道名单（match_ref 等整理本一致）里的格，见 `glyph_candidate_trigger`）里的格算 3c
（算法与全格的 3c `glyph_candidate` 逐格相同：同一个 `GlyphCandidateStep._cands`），其余格不算。
放行不读它（上游清单里没有它，`char_decide` 产物逐字节不受影响）；它给待审卡的候选按钮、收尾的候选合并用。

## 转正（2026-12-23，CV0 同意；路由规则 CV4 定）
走哪条路由 `glyph_candidate.route_3c` 推出，不另设书层开关，按顺序判：①`glyph_analyzer` 关着→不跑按需（全格照书配置，现状不变）；
②任一读口 `read_3c` 开着（脉经 2–6）→全格，不跑按需；③其余→按需，书配置里旧的 `glyph_candidate.enabled` 当退役键。
`font_rerank`、`ocr_fuse` 等算法键由本步从 `glyph_candidate` 参数原样沿用。`read_3c` 暂不删：MJ 按原尺寸图核完脉经 283 格 rare_ref 放行只错 1 格。

## 产物
每页都写文件；触发 0 格的页 `columns: []`、`trigger.ids: []`。页头 `trigger`＝`{rule, ids, alt_ids, n_cells}`，判缺走 `PageCand.expects`。
**页文件不存在仍是缺页**。
备选切法列（2026-12-23 起支持）：定字（`alt_select="admit"`）挑了改用备选的列（`PageAdmit.alt_cols`），那些列的放行裁决在 `PageAdmit.columns` 里就是备选格的；
其中同一规则触发的格进 `trigger.alt_ids`，用备选版字块（`PageChars.with_alt`）算 3c，写进 `PageCand.alt_columns`（`alt_ran` 真）。没被挑中的备选列不进任何下游，也不算。

## 指纹
上游含 `char_decide`：任何定字开关一变，本步就过期（预期，CHANGELOG 写了）。缺省开：转正后第三步产物（glyph_candidate／glyph_analyzer／glyph_final）从识字起过期重算，第四步各步产物逐字节不变。
"""
from __future__ import annotations

import importlib
from typing import ClassVar

from pydantic import BaseModel

from ..core.decide_names import ADMIT_STEP_ACTIVE
from ..core.spec import StepSpec
from ..core.step import STEPS, RunContext, register_step
from ..products.kinds.read import PageCand
from .glyph_candidate_trigger import DEFAULT_RULE, RULES, build_trigger, triggered


# 与全格 3c 共用同一份算法与参数类：经注册表／importlib 取（不新增 Step 模块之间的 import，`test_step_cross_imports` 只许减不许增），
# 依赖已写进 `spec.code_deps`（`open_guji_cv.steps.glyph_candidate`），它一改本步指纹跟着过期。
_FULL = STEPS["glyph_candidate"]
GlyphCandidateParams = _FULL.spec.params
GlyphCandidateStep = type(_FULL)
model_version = importlib.import_module("open_guji_cv.steps.glyph_candidate").model_version


class GlyphCandidateLateParams(GlyphCandidateParams):
    enabled: bool = True
    """开不开按需 3c（书级）。**缺省开**（2026-12-23 转正）；与全格的 `glyph_candidate.enabled` 二选一，预检拦。"""
    rule: str = DEFAULT_RULE
    """触发规则名带版本（`glyph_candidate_trigger.RULES`），进参数指纹。"""
    _DROP_IF_TRUE: ClassVar[tuple[str, ...]] = ("alt_columns",)   # 缺省真不进指纹（原先靠全格 3c 的同名字段，批 2 退役后自带）
    alt_columns: bool = True
    """备选切法列（定字挑中的）里的触发格也算 3c（与全格 3c 的 `alt_columns` 同名同义）。"""

    def model_post_init(self, ctx) -> None:
        if self.rule not in RULES:
            raise ValueError(f"glyph_candidate_late.rule {self.rule!r} 不在 {RULES}")
        super().model_post_init(ctx)


#: 算法参数（候选个数、异体族展开、字体重排、OCR 并入）的真源是书配置里的 `glyph_candidate:`（manager 的现算
#: `ctx.params_for(GlyphCandidateStep())` 也读它，键名不变，QTW 的配置不用改）。本步从那里取这些键，进本步的参数指纹。
_SHARED = ("topk", "fam_top", "fam_after", "ocr_fuse", "font_rerank", "font_rerank_k", "font_rerank_fonts",
           "font_rerank_keep_top1")


@register_step
class GlyphCandidateLateStep(GlyphCandidateStep):
    spec = StepSpec(
        id="glyph_candidate_late", title="3c 按需候选（定字后）", version="0.1", unit="cell",
        consumes=("char_index", "char_patch", ADMIT_STEP_ACTIVE), produces=("glyph_candidate_late",),
        optional_consumes=("glyph_ocr",),
        params=GlyphCandidateLateParams,
        needs=("model",),
        code_deps=("open_guji_cv.steps.glyph_candidate", "open_guji_cv.steps.glyph_candidate_trigger",
                   "open_guji_cv.clustering.cnn_candidates", "open_guji_cv.clustering.emb_pack",
                   "open_guji_cv.clustering.normalize", "open_guji_cv.clustering.bar_rules", "open_guji_cv.hanzi.db", "open_guji_cv.clustering.uni_ocr",
                   "open_guji_cv.clustering.font_candidates", "open_guji_cv.clustering.synth", "open_guji_cv.hanzi.slices"),
        enabled_by="enabled",
    )

    def book_params(self, p, ctx):
        """从 `glyph_candidate` 的参数取算法键（单一真源），并自动填向量模型与异体族库版本（进指纹）。"""
        base = ctx.params_for(_FULL)
        upd = {k: getattr(base, k) for k in _SHARED}
        route = _FULL.route(ctx)
        if route != "late":    # analyzer 关着（keep）或 read_3c 开着（full）：不跑按需
            upd["enabled"] = False
        if p.enabled and route == "late":
            from ..hanzi.slices import family_digest
            upd["model"] = model_version()
            if base.fam_top > 0:
                upd["hanzi"] = family_digest()
        return p.model_copy(update=upd)

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: GlyphCandidateLateParams = ctx.params_for(self)  # type: ignore[assignment]
        chars = ctx.product("char_index", page)
        admit = ctx.product(ADMIT_STEP_ACTIVE, page)
        from ..products.alt_id import alt_cols_map, alt_groups, carry_alt_id
        amap = alt_cols_map(getattr(admit, "alt_cols", None)) if p.alt_columns else {}
        rows = [r for c in admit.columns if c.col not in amap for r in c.chars]
        alt_rows = [r for c in admit.columns if c.col in amap for r in c.chars]
        ids = triggered(rows, p.rule)
        alt_ids = triggered(alt_rows, p.rule)
        n_cells = sum(1 for cc in chars.columns if cc.ok and cc.col not in amap for r in cc.chars if r.cell_type == "char")
        ocr_by: dict = {}
        if p.ocr_fuse > 0:
            try:
                ocr_by = ctx.product("glyph_ocr", page).by_id()
            except Exception:  # noqa: BLE001 —— 可选上游：3f 没开或没跑就不并
                ocr_by = {}
        # 只留触发格的列拷贝，再走同一个 `_cands`（与全格 3c 逐格同算法）；没有触发格的列不进产物
        sub = [cc.model_copy(update={"chars": [r for r in cc.chars if r.id in ids]}) for cc in chars.columns
               if cc.ok and cc.col not in amap]
        sub = [cc for cc in sub if cc.chars]
        cols = self._cands(ctx, p, sub, ocr_by) if sub else []
        alt: list = []
        if amap and alt_ids:
            for aid, grp in alt_groups(chars.alt_columns):
                grp = [g for g in grp if amap.get(g.col) == aid and g.ok]
                asub = [g.model_copy(update={"chars": [r for r in g.chars if r.id in alt_ids]}) for g in grp]
                asub = [g for g in asub if g.chars]
                if asub:
                    alt += carry_alt_id(self._cands(ctx, p, asub, ocr_by), asub)
        n_cells += sum(1 for g in chars.alt_columns if g.ok and amap.get(g.col) == (getattr(g, "alt_id", None) or "a1")
                       for r in g.chars if r.cell_type == "char")
        trig = build_trigger(rows, n_cells, p.rule, alt_rows=alt_rows if amap else None)
        return {"glyph_candidate_late": PageCand(page=page, model=p.model or model_version(), columns=cols,
                                                 alt_columns=alt, alt_ran=bool(amap), trigger=trig)}
