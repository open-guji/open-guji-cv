"""表格格放行前筛证据 Step（缺省关，不在任何缺省管线里；CV4 2026-12-22，汉书表格页试点）。

**只出证据、不放行**：每个表格格（列号≥100000）一行 `table_pre`——候选字（收尾首位）、分、领先差、来源通道、是否过 v3 全部条件（仅供参考）、
全部弃权原因码（C1…C10，见 `impl/table/table_pre.py` 模块头）。不写 `char_decide`、不改任何已有产物；表格格的放行仍由
`seed_admit_cell_state.table_hold_pass` 一律退回待审。`enabled=false`（缺省）＝每页产出空表、不进参数 dump。

读：`char_index`（读口已并表格合成列，旗 `table_touch`／`table_cross`、`sig`）、`glyph_match`（3a 候选）、`glyph_candidate`（3c）、
`glyph_analyzer`（收尾：候选、分、traits）、原图 `raw_page`；C10 的合并识别用 `glyph_match` 步同一个字形库匹配器（没有就记 `no_matcher`）。
"""
from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..core.table_cols import is_table_col, table_col_parts
from ..impl.table import table_pre as TP
from ..products.kinds.table_pre import PageTablePre, TablePreRec


class TablePreParams(BaseModel):
    enabled: bool = False
    """缺省关：关着时每页产出空 `PageTablePre`，且不进参数 dump。"""

    @model_serializer(mode="wrap")
    def _drop_default(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not self.enabled:
            d.pop("enabled", None)
        return d


def _opt(ctx: RunContext, kind: str, page: int):
    try:
        return ctx.product(kind, page)
    except Exception:  # noqa: BLE001 —— 可选上游没跑就当没有
        return None


def _cells(ctx: RunContext, page: int) -> list[dict]:
    """本页表格格 → 离线脚本同字段的 dict（`scripts/table_acc_export.py`）。"""
    ci = ctx.product("char_index", page)
    ga = _opt(ctx, "glyph_analyzer", page)
    gm = _opt(ctx, "glyph_match", page)
    gc = _opt(ctx, "glyph_candidate", page)
    A = {r.id: r for c in (ga.columns if ga else []) for r in c.chars}
    M = {r.id: r for c in (gm.columns if gm else []) for r in c.chars}
    C = {r.id: r for c in (gc.columns if gc else []) for r in c.chars}
    out = []
    for col in ci.columns:
        if not is_table_col(col.col):
            continue
        sb, rw, ic = table_col_parts(col.col)
        for r in col.chars:
            a, m, c = A.get(r.id), M.get(r.id), C.get(r.id)
            cands = list(a.cands) if a is not None else []
            sim = lambda x: ((x.evidence or {}).get("a") or {}).get("sim")   # noqa: E731
            s0 = sim(cands[0]) if cands else None
            s1 = sim(cands[1]) if len(cands) > 1 else None
            out.append({
                "id": r.id, "strip": sb, "row": rw, "incol": ic, "slot": r.slot, "bbox_page": list(r.bbox_page),
                "a3": [[x[0], x[1]] for x in ((m.candidates if m is not None else None) or [])[:3]],
                "c3": ({"ch": c.cands[0][0], "sim": c.cands[0][1]} if c is not None and c.cands else None),
                "fin": ({"ch": cands[0].char, "sim": s0, "lead": (None if s0 is None or s1 is None else round(s0 - s1, 4))}
                        if cands else None),
                "traits": (a.traits if a is not None else None) or {},
                "touch": "table_touch" in r.flags, "cross": "table_cross" in r.flags, "sig": getattr(r, "sig", None),
            })
    return out


def _matcher_fn(ctx: RunContext):
    """C10 用的匹配回调：`glyph_match` 步同一个字形库匹配器；取不到（没配库等）→ None。"""
    try:
        from ..clustering.normalize import normalize_patch
        from ..core.step import STEPS
        gm = STEPS["glyph_match"]
        matcher = gm._matcher(ctx.params_for(gm))   # type: ignore[attr-defined]
    except Exception as e:  # noqa: BLE001
        ctx.log(f"table_pre: 取不到字形库匹配器（{type(e).__name__}: {e}），C10 记 no_matcher")
        return None

    def match(img):
        r = matcher.match(normalize_patch(img))
        c = (r.candidates or [(None, 0.0)])[0]
        return c[0], float(c[1])
    return match


@register_step
class TablePreStep(Step):
    spec = StepSpec(
        id="table_pre", title="表格格放行前筛证据（只出证据，不放行）", version="1.0", unit="page",
        consumes=("raw_page", "char_index"), optional_consumes=("glyph_match", "glyph_candidate", "glyph_analyzer"),
        produces=("table_pre",),
        params=TablePreParams,
        code_deps=("open_guji_cv.impl.table.table_pre", "open_guji_cv.core.table_cols", "open_guji_cv.clustering.normalize"),
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        if not ctx.params_for(self).enabled:   # type: ignore[attr-defined]
            return {"table_pre": PageTablePre(page=page)}
        cells = _cells(ctx, page)
        if not cells:
            return {"table_pre": PageTablePre(page=page)}
        gray = ctx.raw_page(page)
        if gray is not None and getattr(gray, "ndim", 2) == 3:
            import cv2
            gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
        res = TP.evaluate_page(cells, gray, TP.load_groups(), _matcher_fn(ctx))
        recs = []
        for c in cells:
            x = res[c["id"]]
            recs.append(TablePreRec(
                id=c["id"], bbox_page=[float(v) for v in c["bbox_page"]], cand=x["cand"], sim=x["sim"], lead=x["lead"], src=x["src"], pass_v3=x["pass_v3"], pass_v4=x["pass_v4"],
                abstain=x["abstain"], evidence={k: v for k, v in x.items() if k not in ("cand", "sim", "lead", "src", "pass_v3", "pass_v4", "abstain")}))
        try:
            import hashlib
            sha = hashlib.sha256(ctx.book.raw_path(page).read_bytes()).hexdigest()
        except OSError:
            sha = None
        return {"table_pre": PageTablePre(page=page, img_sha256=sha, cells=recs)}
