"""按上下文排序 `context_rank`（候选字线所说的 4b）（2026-11-27，候选字线；CV3；规格见 Claude Doc「候选字线：待审格格式、3c／4b 接口与 benchmark」第四节）。

给每个**还没定的格**（3a 不是 same）把候选按「图像分＋w·填空语义分」重排，记进产物 `context_rank`。
**只排序、不放行、不改任何别的步骤的产物**——`context_decide` 的门槛化定字、`seed_admit` 的准入都不读它；
它给审阅卡片排按钮、给人看「上下文觉得是哪个」。

## 池与分

- 池：收尾 `glyph_analyzer` 的 `cands`（3a ∪ 3b ∪ 3c 前 10；每个字的图像分取 `evidence.a.sim`、`evidence.c.sim` 的大者）；
  没开收尾就用 3a 的候选。
- 前后文：本页按阅读顺序（列序 col 升序，列内 `sort_by_reading`），左右各 24 字，**本格不放进去**。邻格的字取
  `context_decide` 的定字，没定就取它的第一候选，再没有取 3a 第一候选，都没有记 `□`（填空模型当 [UNK]）。
  只用本页，不接前后页。
- 融合与语义分口径见 `clustering/ctx_fill`；w 缺省 0.005。

## 量法与已知口径差

测试集 `char-candidates`（`guji eval run @cands`）里前后文来自现行主版**最终文本**，比这里机器猜的邻格字干净，数字偏乐观；
`--ctx-noise` 在评测里给邻字加噪（11-27 实测，甲层全部首位／前 3，原序 56.3／82.4）：
冻结前后文 76.5／89.0，邻字错 10% 76.0／89.0，错 20% 74.9／88.5；乙层卡片新前 3 命中 90.7→90.4→89.7（旧按钮 80.4）。
伤害率 3.3%→3.7%→4.5%。邻字错 20% 增益也只掉约 2 个点，产线邻格错率远低于这个数。
**伤害率**（图像首位已对、重排后被换掉）在测试集上约 3–5%，难格约 11%。所以消费方（卡片、manager `cands/1`）
不要把本步首位当定字，只在图像分接近时拿它排前几个按钮。

缺省关（`enabled`）。**填空模型缺失（没装 torch／transformers、权重拉不到）→ 整页失败（`MissingDependency`），不再悄悄记 `ran=False, why=no_lm`**
（2026-12-21 CV4：此前只打一条 warning，云端缺 transformers 时汉书／后汉书等 4.4 万条待审候选无上下文排序而无人察觉）。
起跑前由 `preflight.check_hard` 拦住（`--allow-missing-deps` 也不放行）；书层把 `enabled` 关掉不算缺依赖，本步不跑。
"""
from __future__ import annotations

from pydantic import BaseModel, model_serializer

from ..clustering import ctx_fill
from ..core.spec import StepSpec
from ..errors import MissingDependency
from ..core.step import RunContext, Step, register_step
from ..hanzi.slices import BASELINE_FAMILY, family_digest
from ..products.kinds.decide import ColumnCtx, CtxRec, PageCtx
from ..utils.jiazhu_order import sort_by_reading


class ContextRankParams(BaseModel):
    enabled: bool = False
    """开不开 4b 排序（书级）。缺省关。"""
    w: float = ctx_fill.DEFAULT_W
    """融合权重：融合分＝图像分＋w·填空语义分。"""
    topk: int = 10
    """每格留几个候选。"""
    ref_guard: bool = True
    """参校本字＝图像首位时不让填空改首位（缺省开，书层可写 false 关；CV4 11-30，CV0 同意；`context_rank` 本身缺省关，只排序不放行）：这一格照样记 `ranked`，但按纯图像分排（w=0），`why=ref_agrees`。
    起因：decide-rank 对照层伤害 18/600 全是「金标＝参校本字＝3a 首位＝图像首位」被填空 logp 翻掉；离线重放伤害 18→0，救回率不变。
    依赖 `align_ref`（可选上游）；缺产物、没有参校字的格不受影响。只在参校本可靠的书开。"""
    model: str = ""
    """填空模型与权重版本，**自动填**（`ctx_fill.model_version`），进参数指纹。"""
    hanzi: str = ""
    """语义分取「字及其异体族成员」最大值，族读的那一片库内容的摘要（`hanzi.slices.family_digest`），**自动填**，yaml 里不用写；
    与接入时的基线相同就不进参数指纹（已有产物逐位不变），库的这一片变了才进、产物才过期。"""

    @model_serializer(mode="wrap")
    def _drop_ref_guard_old(self, handler, info):
        d = handler(self)
        if isinstance(d, dict) and d.get("hanzi", "") in ("", BASELINE_FAMILY):
            d.pop("hanzi", None)
        # 同 #2260 口径：普通 dump 保留 true／false，重建参数不会落回新缺省；只在算指纹时去掉旧值 false，
        # 显式写 `ref_guard: false` 的册与加开关前逐位相同；没写的（新缺省 true）才进哈希、起过期。
        if isinstance(d, dict) and bool((info.context or {}).get("hash")) and not d.get("ref_guard"):
            d.pop("ref_guard", None)
        return d

    def model_post_init(self, _ctx) -> None:
        if self.enabled and not self.model:
            object.__setattr__(self, "model", ctx_fill.model_version(self.w))
        if self.enabled and not self.hanzi:
            object.__setattr__(self, "hanzi", family_digest())


def _opt(ctx: RunContext, kind: str, page: int):
    try:
        return ctx.product(kind, page)
    except Exception:  # noqa: BLE001 —— 可选上游缺了就当没有
        return None


def _late_on(ctx: RunContext) -> bool:
    from ..core.step import STEPS
    st = STEPS.get("glyph_candidate_late")
    return st is not None and bool(getattr(ctx.params_for(st), "enabled", False))


def pool_of(match_rec, final_rec) -> list[tuple[str, float]]:
    """一格的候选池：[(字, 图像分)]，保序、去重。有收尾产物用收尾，否则用 3a 候选。"""
    out: dict[str, float] = {}
    if final_rec is not None and final_rec.cands:
        for fc in final_rec.cands:
            ev = fc.evidence or {}
            sims = [float(ev[k]["sim"]) for k in ("a", "c") if k in ev and ev[k].get("sim") is not None]
            if sims:
                out[fc.char] = max(sims)
    else:
        for c, s in match_rec.candidates:
            out[c] = float(s)
        if match_rec.char and match_rec.char not in out:
            out[match_rec.char] = float(match_rec.cov or 0.0)
    return list(out.items())


def _ref_chars(ref) -> dict[str, str]:
    """`align_ref` → {字位: 整理本字}：文本对位（只认锚定了的页）优先，其次坐标对位；没有产物 → 空表。
    不 import `steps.decide`（不进 code_deps），只读这两处字段。"""
    out: dict[str, str] = {}
    if ref is None:
        return out
    for c in (ref.coord or []):
        if c.ref_char:
            out[c.id] = c.ref_char
    if ref.anchored:
        for c in ref.chars:
            if c.align_char:
                out[c.id] = c.align_char
    return out


def best_char(match_rec, dec_rec) -> str:
    """邻格的字：context_decide 定字 → 它的第一候选 → 3a 定字／第一候选 → □。"""
    if dec_rec is not None:
        if dec_rec.char:
            return dec_rec.char
        if dec_rec.ranked:
            return dec_rec.ranked[0][0]
    if match_rec.char:
        return match_rec.char
    if match_rec.candidates:
        return match_rec.candidates[0][0]
    return ctx_fill.MISSING


def page_seq(match, dec_by: dict) -> list[tuple[int, object, str]]:
    """本页读序：[(列号, 3a 记录, 邻格字)]。列序 col 升序，列内 `sort_by_reading`。"""
    seq: list = []
    for cm in sorted((c for c in match.columns if c.ok), key=lambda c: c.col):
        for r in sort_by_reading(cm.chars):
            seq.append((cm.col, r, best_char(r, dec_by.get(r.id))))
    return seq


def neighbor_texts(match, dec=None) -> dict[str, tuple[str, str]]:
    """本页每格的 {格 id: (左文, 右文)}，本格不在里面；窗口截取交给填空模型（`ctx_fill.WINDOW`）。
    manager 给已发册的待审卡现算候选时用（`guji audit cands`），与本步同一份读序和邻格取字规则。"""
    dec_by = {r.id: r for c in dec.columns for r in c.chars} if dec is not None else {}
    seq = page_seq(match, dec_by)
    text = [t for _, _, t in seq]
    return {r.id: ("".join(text[:i]), "".join(text[i + 1:])) for i, (_c, r, _t) in enumerate(seq)}


def rank_cell(pool: list[tuple[str, float]], sem: dict[str, float] | None, w: float, topk: int) -> list[list]:
    fused = ctx_fill.fuse(pool, sem or {}, w)[:topk]
    return [[c, round(f, 4), round(dict(pool)[c], 4), None if lp is None else round(lp, 3)] for c, f, lp in fused]


@register_step
class ContextRankStep(Step):
    spec = StepSpec(
        id="context_rank", title="4b 按上下文排序（候选）", version="0.1", unit="cell",
        consumes=("glyph_match",), optional_consumes=("glyph_analyzer", "context_decision", "align_ref", "glyph_final", "glyph_candidate_late"),
        optional_consumes_when=(("align_ref", "ref_guard"),),      # 只在 ref_guard 开着时读、进指纹；显式写 false 的册与加开关前逐位相同
        produces=("context_rank",),
        params=ContextRankParams,
        needs=("model",),
        code_deps=("open_guji_cv.clustering.ctx_fill", "open_guji_cv.utils.jiazhu_order"),
        enabled_by="enabled",
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: ContextRankParams = ctx.params_for(self)  # type: ignore[assignment]
        match = ctx.product("glyph_match", page)
        # 按需 3c 的书（2026-12-22）：池读合并后的 glyph_final（它与 glyph_analyzer 同形），没触发 3c 的格不排、记 not_triggered
        late = _opt(ctx, "glyph_candidate_late", page) if _late_on(ctx) else None     # 没开就不读：免得读到残留旧产物，把格误记成 not_triggered
        fin = _opt(ctx, "glyph_final", page) if late is not None else None
        if fin is None:
            fin = _opt(ctx, "glyph_analyzer", page)
        dec = _opt(ctx, "context_decision", page)
        fin_by = fin.by_id() if fin is not None else {}
        dec_by = ({r.id: r for c in dec.columns for r in c.chars} if dec is not None else {})
        lm = ctx_fill.shared()
        if lm is None:            # 缺依赖不许悄悄降级成全页 ran=False（CV4 12-21）
            raise MissingDependency(
                f"4b 填空模型没加载（{ctx_fill.LM_NAME}）：缺 torch／transformers 或权重拉不到；"
                "装 `.[torch]`（含 transformers）并 `guji model fetch` 后重跑；书层不想要 4b 就把 context_rank.enabled 关掉")
        refs = _ref_chars(_opt(ctx, "align_ref", page)) if p.ref_guard else {}

        seq = page_seq(match, dec_by)
        text = [t for _, _, t in seq]
        if lm is not None and hasattr(lm, "prefetch"):     # 先把本页要问的前后文成批算好（同长拼批，逐位不变；CV0 12-08）
            lm.prefetch([("".join(text[:i]), "".join(text[i + 1:])) for i, (_c, r, _t) in enumerate(seq)
                         if not (r.verdict == "same" and r.char) and len(pool_of(r, fin_by.get(r.id))) >= 2
                         and (late is None or late.expects(r.id, alt=False))])
        recs: dict[int, list[CtxRec]] = {}
        for i, (col, r, _t) in enumerate(seq):
            rec = CtxRec(id=r.id, slot=r.slot, sub=r.sub, ran=False)
            if r.verdict == "same" and r.char:
                rec.why = "same"
            else:
                pool = pool_of(r, fin_by.get(r.id))
                if late is not None and not late.expects(r.id, alt=False):
                    rec.why = "not_triggered"           # 按需 3c 没给这格算候选：不是池不够，别与 pool<2 混
                elif len(pool) < 2:
                    rec.why = "pool<2"
                else:
                    sem = lm.sem("".join(text[:i]), "".join(text[i + 1:]), [c for c, _ in pool])
                    if sem is None:
                        rec.why = "no_mask"
                    else:
                        rec.ran = True
                        ref = refs.get(r.id)
                        img_top = max(pool, key=lambda x: x[1])[0]
                        if p.ref_guard and ref and ref == img_top:
                            rec.ranked = rank_cell(pool, sem, 0.0, p.topk)      # 参校本与图像首位一致：纯图像序，不让填空翻
                            rec.why = "ref_agrees"
                        else:
                            rec.ranked = rank_cell(pool, sem, p.w, p.topk)
            recs.setdefault(col, []).append(rec)
        cols = [ColumnCtx(col=c, chars=v) for c, v in sorted(recs.items())]
        return {"context_rank": PageCtx(page=page, model=p.model, columns=cols)}
