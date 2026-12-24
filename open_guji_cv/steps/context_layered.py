"""语料上下文意见 `context_layered`（4b 上下文的计数一路，2026-12-24；方案见 `doc/4-定字/上下文意见.md`）。

对每个可能是形近字组成员的格，记下「同样的左右邻字，全库里写的是组内哪一个字、把握多大」。
**只记录，不改字、不放行**；`char_decide` 的风险遍 `ctx_oppose`（`steps/admit_risks`）读它，只把放行降成待审。

- 判哪几组：整理本对位字和 3a 前 `topk` 个候选各自所在的组。
- 邻字：整理本对位字（页锚定时）→ 3a 首位候选 → 缺字（用到它的上下文不算）。不读定字结果，否则同一格的意见会随放行变化。
- 只用本页：页首、页末缺的邻字按缺字算；没切好的列也按缺字隔开。
- 模型见 `clustering/ctx_ngram`：只数别的作品，本册旧稿和同一作品的别本不算。
"""
from __future__ import annotations

from pydantic import BaseModel

from ..clustering import ctx_ngram
from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..errors import MissingDependency
from ..products.kinds.decide import ColumnLayered, LayeredRec, PageLayered
from ..utils.jiazhu_order import sort_by_reading


class ContextLayeredParams(BaseModel):
    enabled: bool = True
    """跑不跑本步。关掉后 `char_decide` 的 `ctx_oppose` 没有东西可读，也就不拦。"""
    topk: int = 5
    """3a 前几个候选参与定字组。"""
    model: str = ""
    """索引内容摘要，**自动填**（`ctx_ngram.model_version`），进参数指纹。"""

    def model_post_init(self, _ctx) -> None:
        if self.enabled and not self.model:
            object.__setattr__(self, "model", ctx_ngram.model_version())


def ref_chars(align) -> dict[str, str]:
    """`{格 id: 整理本对位字}`；没有产物或页没锚定为空。"""
    if align is None or not align.anchored:
        return {}
    return {c.id: c.align_char for c in align.chars if c.align_char}


def page_text(match, refs: dict[str, str]) -> list[tuple[int, object, str]]:
    """本页读序 `[(列号, 3a 记录, 邻格字)]`；没切好的列占一个缺字位，记录为 None。"""
    seq: list = []
    for col in sorted(match.columns, key=lambda c: c.col):
        if not col.ok:
            seq.append((col.col, None, ctx_ngram.MISSING))
            continue
        for r in sort_by_reading(col.chars):
            top = r.candidates[0][0] if r.candidates else None
            seq.append((col.col, r, refs.get(r.id) or top or ctx_ngram.MISSING))
    return seq


@register_step
class ContextLayeredStep(Step):
    spec = StepSpec(
        id="context_layered", title="4b 语料上下文意见", version="0.1", unit="cell",
        consumes=("glyph_match",), optional_consumes=("align_ref",),
        produces=("context_layered",),
        params=ContextLayeredParams,
        needs=("model",),
        code_deps=("open_guji_cv.clustering.ctx_ngram", "open_guji_cv.utils.jiazhu_order"),
        enabled_by="enabled",
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: ContextLayeredParams = ctx.params_for(self)  # type: ignore[assignment]
        lm = ctx_ngram.shared()
        if lm is None:
            raise MissingDependency(f"4b 语料计数索引没取回（{ctx_ngram.REL_PATH}）：先 `guji model fetch`；"
                                    "本书不要这一步就把 context_layered.enabled 关掉")
        match = ctx.product("glyph_match", page)
        try:
            align = ctx.product("align_ref", page)
        except Exception:  # noqa: BLE001 —— 可选上游，缺了只用 3a 首位
            align = None
        refs = ref_chars(align)
        seq = page_text(match, refs)
        text = [t for _, _, t in seq]
        cols: dict[int, list[LayeredRec]] = {}
        for i, (col, r, _t) in enumerate(seq):
            if r is None:
                continue
            chars = [c for c in (refs.get(r.id), *(c for c, _ in r.candidates[:p.topk])) if c]
            left, right = "".join(text[max(0, i - 2):i]), "".join(text[i + 1:i + 3])
            for g in lm.groups_of(chars):
                o = lm.judge(g, left, right)
                cols.setdefault(col, []).append(LayeredRec(
                    id=r.id, slot=r.slot, sub=r.sub, group=o.group, char=o.char, p=round(o.p, 4),
                    probs=[round(x, 4) for x in o.probs], seen=list(o.seen), ctx=o.ctx))
        return {"context_layered": PageLayered(
            page=page, model=p.model, self_excluded=str(ctx.book.id) in lm.works,
            columns=[ColumnLayered(col=c, chars=v) for c, v in cols.items()])}
