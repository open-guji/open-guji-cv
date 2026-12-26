"""第四步 4c「格况」`cell_state`（2026-11-28，CV4 P3b）：这一格有没有字、被印章／墨点／切坏占了没有。

**只出证据、不判放行**（子步纪律）。下面六个探测器**不读放行状态**（`r.admit`／通道／`provenance`），原来夹在 `seed_admit`
的各 pass 里边判边改格，现在先算成本步产物，收尾 `seed_admit` 读它、再按放行状态决定升降：

| 探测器 | 读什么 | 收尾里用它的 pass |
|---|---|---|
| `occluded` | Step3 字格、印章定位、原图、对位、库判决 | `occluded_gate` 遮挡闸 |
| `seal_blank` | 同上（盖章空栏候选） | `_seal_blank_flip` |
| `seg_box` | char_index、gate_manifest、cells | `_seg_box_pass` |
| `ink` | char_index 格旗 ink_seal／ink_speck | `_ink_mark_pass` |
| `jiazhu_uneven` | Step3 列旗 | `_jiazhu_uneven_pass` |
| `header_formula` | Step3 列旗＋套语正则 | `_header_formula_pass` |

读放行状态的 `symbol_review`／`symbol_ref_blank`／`blank_ink` 三个 pass 不搬（见 ai-team P3b 依赖清单）。
各探测器只在收尾对应的开关开着时才算，开关关了就不进 `ran`、收尾也不读。**缺省开（`enabled`，2026-11-28 Sheldon 定）**：收尾 `char_decide` 的必需上游，探测原值只读本产物、缺了报错，不再现算。
"""
from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ..core.decide_names import ADMIT_STEP_ACTIVE
from ..core.spec import StepSpec
from ..core.step import STEPS, RunContext, Step, register_step
from ..products.kinds.cell_state import CellStateRec, PageCellState
from .decide import _opt, coord_refs, text_refs
from .cell_detectors.col_flags import header_formula_lines, jiazhu_uneven_spans
from .cell_detectors.geom import page_geom_flags, seg_box_bad
from .cell_detectors.marks import _ink_kept, _occluded, ink_mark_facts
from .seed_admit_page_params import accuracy_page_params, no_ref_page_params
from .seed_admit_pick import _consensus_fallback

#: 探测器读的 `SeedAdmitParams` **字段**（进本步指纹；`tests/decide/test_cell_state.py` 静态扫探测器源码守着，漏一个就红）。
#: 门槛类常量（`seed_admit_params._CONSTANTS`：occluded_min_*、seal_blank_*、occluded_seal_keep_cov 等）不是字段，值在代码里，
#: 靠 code_deps 的 seed_admit_params 进指纹。
SEED_FIELDS = (
    "occluded_gate", "occluded_ref_empty_blank", "occluded_manual_seal_blank", "occluded_seal_align_yield", "occluded_seal_noise_off",
    "seal_blank_page", "lane_seal",
    "seg_box_check", "ink_marks", "lane_header_formula", "lane_header_formula_re", "consensus_fallback", "agree_as_unsure",
    "no_ref_params", "no_ref_pages", "ref_accuracy",
)

#: 确定为切坏的纯物理／几何旗标（`flat_bar`／`vbar` 依赖放行字类别，仅写入 `evidence["geom_flags"]`，不单独升为 seg_bad）。
_SEG_BAD_GEOM_FLAGS = frozenset({"scratch_suspect", "tall_box", "small_box", "foreign_hold"})


class CellStateParams(BaseModel):
    enabled: bool = True
    """开不开 4c（书级）。缺省开（2026-11-28）；收尾必需读它，关了收尾拒跑。"""
    seed: dict = Field(default_factory=dict)
    """探测器读的 seed_admit 参数摘要，**自动填**（`SEED_FIELDS`），进参数指纹。"""
    alt_columns: bool = True
    """备选切法列（row_segment `alt_cut`）也出格况（2026-11-29，CV4；2026-12-26 改为缺省开，对齐 context_decide／group_decision）。
    缺省开时不进参数指纹，显式写 `false` 才进指纹。"""

    @model_serializer(mode="wrap")
    def _drop_alt_off(self, handler):
        d = handler(self)
        if isinstance(d, dict) and d.get("alt_columns"):
            d.pop("alt_columns", None)
        return d


def classify(*, occ, seal_blank: bool, seg: list[str], ink: set[str], half: bool, ref_blank: bool,
             geom_flags: list[str] | set[str] = ()) -> tuple[str, dict]:
    """一格的格况与证据。优先级 seal > occluded > seg_bad > non_char > char。

    - 印：格旗 ink_seal、盖章空栏候选、遮挡默认字来源 coord_blank（整理本说此处没字）→ seal；其余遮挡 → occluded；
    - 字框几何判据命中（含 sliver）或确定切坏的纯几何旗标（`scratch_suspect`／`tall_box`／`foreign_hold`／非孤立墨点的 `small_box`）→ seg_bad；
    - 墨点 ink_speck：贴着同列别字（`speck_half`）或对位有字 → seg_bad；对位无字且不贴字 → non_char。
    - `flat_bar`／`vbar` 只记录在 `evidence["geom_flags"]`，不单独判定为 seg_bad（依赖放行字类别）。"""
    ev: dict = {}
    if occ is not None:
        ev["occluded"] = {"density": round(float(occ[0]), 4), "default": occ[1], "src": occ[2]}
    if seal_blank:
        ev["seal_blank"] = True
    if seg:
        ev["seg_box"] = list(seg)
    gf = sorted(set(geom_flags))
    if gf:
        ev["geom_flags"] = gf
    if ink:
        ev["ink"] = sorted(ink)
    if half:
        ev["speck_half"] = True
    if ref_blank:
        ev["ref_blank"] = True
    if "ink_seal" in ink or seal_blank or (occ is not None and occ[2] == "coord_blank"):
        return "seal", ev
    if occ is not None:
        return "occluded", ev
    if seg:
        return "seg_bad", ev
    gf_bad = set(gf) & _SEG_BAD_GEOM_FLAGS
    if gf_bad:
        # 孤立墨点（ink_speck + 对位无字 + 不贴字）在未开 seg_box_check 时保持 non_char 契约
        if gf_bad == {"small_box"} and "ink_speck" in ink and ref_blank and not half:
            return "non_char", ev
        return "seg_bad", ev
    if "ink_speck" in ink:
        return ("non_char" if (ref_blank and not half) else "seg_bad"), ev
    return "char", ev


def page_params(ctx: RunContext, page: int):
    """本页收尾用的 seed_admit 参数（含按页叠加：无参照页、准确度档），探测器必须与收尾同一份。"""
    p = ctx.params_for(STEPS[ADMIT_STEP_ACTIVE])
    p = no_ref_page_params(p, page, ctx.book)
    return accuracy_page_params(p, page, ctx.book)


def detect_page(ctx: RunContext, page: int, p) -> PageCellState:
    """按收尾各开关算各探测器、合成逐格格况。读不到上游的探测器给空结果。"""
    from .occlusion import page_seal_blank
    match = ctx.product("glyph_match", page)
    ref = _opt(ctx, "align_ref", page)
    amap = text_refs(ref)
    if p.consensus_fallback or p.agree_as_unsure:
        match = _consensus_fallback(match, amap, consensus=p.consensus_fallback, agree=p.agree_as_unsure)
    ran: list[str] = []
    kept = _ink_kept(ctx, page, match)
    occ: dict = {}
    if p.occluded_gate:
        occ = _occluded(ctx, page, match, p, amap, kept=kept)
        ran.append("occluded")
    sb: dict = {}
    if p.seal_blank_page and p.lane_seal:
        sb = page_seal_blank(ctx, page, p)
        ran.append("seal_blank")
    seg: dict = {}
    if p.seg_box_check:
        seg = seg_box_bad(ctx, page, p.seg_box_check)
        ran.append("seg_box")
    gflags = page_geom_flags(ctx, page, match=match, ref=ref)
    facts = None
    if p.ink_marks:
        facts = ink_mark_facts(ctx, page)
        ran.append("ink")
    spans = jiazhu_uneven_spans(ctx, page)
    ran.append("jiazhu_uneven")
    lines = {}
    if p.lane_header_formula:
        lines = header_formula_lines(ctx, page, p)
        ran.append("header_formula")
    flags, half = facts if facts is not None else ({}, set())
    coord = coord_refs(ref)
    cells: list[CellStateRec] = []
    for cc in match.columns:
        if not cc.ok:
            continue
        for r in cc.chars:
            key = (cc.col, r.slot, r.sub or "")
            fl = {f for f in flags.get(r.id, set()) if f in ("ink_seal", "ink_speck")}
            ref_blank = not (amap.get(r.id) or (None,))[0]
            st, ev = classify(occ=occ.get(r.id), seal_blank=key in sb, seg=seg.get(r.id, []), ink=fl,
                              half=r.id in half, ref_blank=ref_blank and (coord.get(r.id) in ("", None)),
                              geom_flags=gflags.get(r.id, ()))
            cells.append(CellStateRec(id=r.id, col=cc.col, slot=r.slot, sub=r.sub, state=st, evidence=ev))
    return PageCellState(
        page=page, cells=cells, ran=ran,
        occluded={k: [v[0], v[1], v[2]] for k, v in occ.items()},
        seal_blank=[{"col": k[0], "slot": k[1], "sub": k[2], "seal_score": v["seal_score"], "overlap": v["overlap"]}
                    for k, v in sb.items()],
        seg_box=seg,
        geom_flags=gflags,
        ink_flags={k: sorted(v) for k, v in flags.items() if v & {"ink_seal", "ink_speck"}},
        speck_half=sorted(half),
        ink_kept=sorted(kept),
        jiazhu_uneven={str(c): [[a, b] for a, b in v] for c, v in spans.items()},
        header_lines={str(c): v for c, v in lines.items()},
    )


def alt_page(ctx: RunContext, page: int, detect, p):
    """备选切法列（`alt_columns` 开着）另跑一遍探测：`AltView` 按 `(col, alt_id)` 钉住这页「有备选格网的列」，
    探测器读到的 glyph_match／char_index／cells 就是对应备选那份（字块键换成备选键），结果只留备选列。
    - 仅存在 `a1` 时保持原有返回结构；
    - 存在 `a2+` 时逐份运行：对支持 `alt_more` 的产物（`PageCellState`）挂进 `alt_more[aid]`，不支持的记录日志并只保留 `a1`（不静默错读主切法）。
    没有备选列（页上没 alt_cut）→ None。"""
    from ..products.alt_id import DEFAULT_ALT_ID, alt_id_of
    from ..products.alt_view import AltView, alt_override
    match = ctx.product("glyph_match", page)
    cells = _opt(ctx, "cells", page)
    if cells is None or not match.alt_columns or not cells.alt_columns:
        return None
    m_keys = {(c.col, alt_id_of(c)) for c in match.alt_columns}
    c_keys = {(c.col, alt_id_of(c)) for c in cells.alt_columns}
    pairs = m_keys & c_keys
    if not pairs:
        return None
    by_aid: dict[str, list[int]] = {}
    for col, aid in sorted(pairs):
        by_aid.setdefault(aid, []).append(col)
    ordered = sorted(by_aid, key=lambda k: (k != DEFAULT_ALT_ID, int(k[1:]) if k[1:].isdigit() else 9999, k))
    got = None
    if DEFAULT_ALT_ID in by_aid:
        cols = sorted(by_aid[DEFAULT_ALT_ID])
        with alt_override(ctx.book.id, page, cols):
            got = detect(AltView(ctx), page, p).pick_cols(cols, keep=True)
    extra = [aid for aid in ordered if aid != DEFAULT_ALT_ID]
    if not extra:
        return got
    more: dict = {}
    for aid in extra:
        cols = sorted(by_aid[aid])
        with alt_override(ctx.book.id, page, cols, aid):
            sub = detect(AltView(ctx), page, p).pick_cols(cols, keep=True)
        more[aid] = sub
    if got is None:
        sample = next(iter(more.values()))
        if hasattr(sample, "alt_more"):
            return sample.model_copy(update={"ran": [], "alt_more": more}).pick_cols([], keep=True).model_copy(update={"alt_more": more})
        if hasattr(ctx, "log"):
            ctx.log(f"{type(sample).__name__} p{page}: 仅存在备选切法 {extra}（当前产物未存 alt_more）")
        return None
    if hasattr(got, "alt_more"):
        return got.model_copy(update={"alt_more": more})
    if hasattr(ctx, "log"):
        ctx.log(f"{type(got).__name__} p{page}: 检测到额外备选切法 {extra}（当前产物未存 alt_more，仅保留 a1）")
    return got


@register_step
class CellStateStep(Step):
    spec = StepSpec(
        id="cell_state", title="4c 格况（印章／遮挡／切坏／墨点）", version="0.3", unit="cell",
        consumes=("glyph_match", "align_ref", "char_index"),
        optional_consumes=("seals", "cells", "row_segment_gate_manifest"),
        produces=("cell_state",),
        params=CellStateParams,
        code_deps=(
            "open_guji_cv.steps.cell_detectors.geom",
            "open_guji_cv.steps.cell_detectors.marks",
            "open_guji_cv.steps.cell_detectors.col_flags",
            "open_guji_cv.steps.decide",
            "open_guji_cv.steps.occlusion",
            "open_guji_cv.steps.seal_detect",
            "open_guji_cv.steps.seed_admit_page_params",
            "open_guji_cv.steps.seed_admit_params",
            "open_guji_cv.steps.seed_admit_pick",
            "open_guji_cv.steps.align_ref_coord",
            "open_guji_cv.utils.gap",
            "open_guji_cv.products.kinds.cell_state",
        ),
        enabled_by="enabled",
    )

    def book_params(self, p: CellStateParams, ctx: RunContext) -> CellStateParams:
        if not p.enabled:
            return p
        sp = ctx.params_for(STEPS[ADMIT_STEP_ACTIVE])
        seed = {k: getattr(sp, k) for k in SEED_FIELDS if k != "agree_as_unsure"}
        if not sp.agree_as_unsure:        # 缺省 true 不进指纹（#2260 口径）
            seed["agree_as_unsure"] = False
        return p if p.seed == seed else p.model_copy(update={"seed": seed})

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p = page_params(ctx, page)
        out = detect_page(ctx, page, p)
        if ctx.params_for(self).alt_columns:
            got_alt = alt_page(ctx, page, detect_page, p)
            if got_alt is not None:
                if getattr(got_alt, "alt_more", None):
                    out.alt_more = dict(got_alt.alt_more)
                    has_a1 = bool(got_alt.ran)
                    out.alt = got_alt.model_copy(update={"alt_more": {}}) if has_a1 else None
                else:
                    out.alt = got_alt
                out.alt_ran = True
        return {"cell_state": out}
