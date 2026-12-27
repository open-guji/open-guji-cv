"""表格格放行前筛证据 Step（缺省关，不在任何缺省管线里；CV4 2026-12-22，汉书表格页试点）。

**只出证据、不放行**：每个表格格（列号≥1000000）一行 `table_pre`——候选字（收尾首位）、分、领先差、来源通道、是否过 v3 全部条件（仅供参考）、
全部弃权原因码（C1…C10，见 `impl/table/table_pre.py` 模块头）。不写 `char_decide`、不改任何已有产物；表格格的放行仍由
`seed_admit_cell_state.table_hold_pass` 一律退回待审。`enabled=false`（缺省）＝每页产出空表、不进参数 dump。

读：`char_index`（读口已并表格合成列，旗 `table_touch`／`table_cross`、`sig`）、`glyph_match`（3a 候选）、`glyph_candidate`（3c）、
`glyph_analyzer`（收尾：候选、分、traits）、原图 `raw_page`；C10 的合并识别用 `glyph_match` 步同一个字形库匹配器（没有就记 `no_matcher`）。

**按需 3c 的书**（`glyph_candidate_late.enabled`，CV4 2026-12-23，CV0 定转正条件）：3c 与收尾的合并结果在 `glyph_final`，3c 候选在
`glyph_candidate_late`，不再有 `glyph_candidate`。此时 `c3` 读 `glyph_candidate_late`、候选与分读 `glyph_final`；**缺任一产物直接报错**，
不退回 `glyph_analyzer`、也不静默打 C2（旧行为：读不到 `glyph_candidate` 就当「3c 首位与收尾不一致」，每个表格格都弃权）。
`glyph_candidate_late.trigger` 里没触发的格没有 3c 记录：`c3` 记 `not_triggered`，不打 C2，`pass_v3`／`pass_v4` 一律 False（没有 3c 这一路证据，
不能说通过）。全格 3c 的书（`glyph_candidate` 开着）缺 `glyph_candidate` 产物同样报错。
"""
from __future__ import annotations

from pydantic import BaseModel, Field, model_serializer

from ..core.spec import StepSpec
from ..core.step import STEPS, RunContext, Step, register_step
from ..core.table_cols import is_table_col, table_band_key, table_col_parts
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


def _late_on(ctx: RunContext) -> bool:
    """本书开了按需 3c（`glyph_candidate_late.enabled`）；同 `context_rank._late_on`。"""
    st = STEPS.get("glyph_candidate_late")
    return st is not None and bool(getattr(ctx.params_for(st), "enabled", False))


def _need(ctx: RunContext, kind: str, page: int, why: str):
    """必需上游：读不到就报错（不当没有）。"""
    got = _opt(ctx, kind, page)
    if got is None:
        raise ValueError(f"table_pre p{page}：{why}，但 {kind} 产物读不到；先跑上游步，或关掉 table_pre"
                         "（不许静默当没有：旧行为会让每个表格格都带 C2 弃权）")
    return got


def _cells(ctx: RunContext, page: int) -> list[dict]:
    """本页表格格 → 离线脚本同字段的 dict（`scripts/table_acc_export.py`）。"""
    ci = ctx.product("char_index", page)
    late_on = _late_on(ctx)
    if late_on:
        gl = _need(ctx, "glyph_candidate_late", page, "本书开了按需 3c（glyph_candidate_late）")
        ga = _need(ctx, "glyph_final", page, "本书开了按需 3c，收尾与 3c 的合并结果读 glyph_final")
        gc = None
    else:
        gl = None
        ga = _opt(ctx, "glyph_analyzer", page)
        gc = _need(ctx, "glyph_candidate", page, "table_pre 的 C2 要 3c 首位（全格 3c）")
    gm = _opt(ctx, "glyph_match", page)
    A = {r.id: r for c in (ga.columns if ga else []) for r in c.chars}
    M = {r.id: r for c in (gm.columns if gm else []) for r in c.chars}
    C = {r.id: r for c in ((gl or gc).columns if (gl or gc) else []) for r in c.chars}
    out = []
    for col in ci.columns:
        if not is_table_col(col.col):
            continue
        sb = table_band_key(col.col)                       # 竖栏键：块×100＋表格行
        _, _, rw, ic = table_col_parts(col.col)            # rw＝表格列（第几横栏），ic＝短行
        for r in col.chars:
            a, m, c = A.get(r.id), M.get(r.id), C.get(r.id)
            cands = list(a.cands) if a is not None else []
            sim = lambda x: ((x.evidence or {}).get("a") or {}).get("sim")   # noqa: E731
            s0 = sim(cands[0]) if cands else None
            s1 = sim(cands[1]) if len(cands) > 1 else None
            out.append({
                "id": r.id, "strip": sb, "row": rw, "incol": ic, "slot": r.slot, "bbox_page": list(r.bbox_page),
                "a3": [[x[0], x[1]] for x in ((m.candidates if m is not None else None) or [])[:3]],
                "c3": _c3(gl, r.id, c),
                "fin": ({"ch": cands[0].char, "sim": s0, "lead": (None if s0 is None or s1 is None else round(s0 - s1, 4))}
                        if cands else None),
                "traits": (a.traits if a is not None else None) or {},
                "touch": "table_touch" in r.flags, "cross": "table_cross" in r.flags, "sig": getattr(r, "sig", None),
            })
    return out


def _c3(gl, cell_id: str, c) -> dict | None:
    """一格的 3c 首位。按需 3c（`gl` 不为 None）：触发格必须有记录（没有就报错），没触发的格 `{"ch": None, "not_triggered": True}`。"""
    if gl is not None and not gl.expects(cell_id):
        return {"ch": None, "not_triggered": True}
    if gl is not None and c is None:
        raise ValueError(f"table_pre：{cell_id} 在 glyph_candidate_late 的触发集合里却没有 3c 记录（产物不完整）")
    return {"ch": c.cands[0][0], "sim": c.cands[0][1]} if c is not None and c.cands else None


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
        consumes=("raw_page", "char_index"), optional_consumes=("glyph_match", "glyph_candidate", "glyph_analyzer", "glyph_candidate_late", "glyph_final"),
        produces=("table_pre",),
        params=TablePreParams,
        code_deps=("open_guji_cv.impl.table.table_pre", "open_guji_cv.core.table_cols", "open_guji_cv.clustering.normalize", "open_guji_cv.clustering.bar_rules"),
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
