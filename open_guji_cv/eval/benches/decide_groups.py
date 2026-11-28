"""decide-groups：形近字组 benchmark（CV4，接统一接口，2026-11-28）：每个字组在每本书上的组内首选对率、弃权率、放错字。

做法：先按 decide 的冻结层跑一遍收尾（关人裁，`--arg set=small|large|all`，缺省 small＝殿本 vol01），再拿产物逐格对
dataset `char-groups/labels/unified.jsonl` 现成的人裁（不新增金标；定向金标标注 11-28 暂停）。口径与组×格计数见
`decide_bench/group_score.py`。unified.jsonl 目前只有殿本的册（vol01–vol50），史記、全唐文没有同格式人裁：这两本书报 `no_gold`，
它们的字组数据在 dataset `glyph-near/bench3b`（CV3 的 3b 整体 bench）和 `char-groups/<组>/`，不在本 bench 里。
主指标 `wrong_admit`（放行字也在本组里、却与人裁字不同＝组内混淆，**必须 0**）；逐组明细在 `by_group`，没数据与不足 30 格的组单列。
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from . import decide as D

LABELS_DIR = "char-groups/labels"
LABELS = f"{LABELS_DIR}/unified.jsonl"
#: unified.jsonl 里的册（`book` 字段）属于哪本书：目前只有殿本（册号 volNN）
LABEL_BOOKS = ("96mid1ogzk",)


def plan(gold: Path, book: str, vols: list) -> dict:
    """册清单同 decide（small＋large 都算，manager 按它备原图、产物包）；金标是 `<dataset>/char-groups/labels`。"""
    if book not in LABEL_BOOKS:
        return {}
    return D.plan(Path(gold).parents[1] / "decide-bench" / "small", book, vols)


def _sets(ctx: BenchCtx) -> list[str]:
    s = ctx.args.get("set", "small")
    if s == "all":
        return ["small", "large"]
    if s not in D.SETS:
        raise ValueError("decide-groups 的 set 只有 small｜large｜all")
    return [s]


def run(ctx: BenchCtx) -> Path:
    if ctx.book not in LABEL_BOOKS:
        raise LookupError("no_gold")
    if ctx.args.get("layer", "frozen") != "frozen":
        raise ValueError("decide-groups 只跑 frozen 层")
    roots = []
    for s in _sets(ctx):
        sub = dataclasses.replace(ctx, work=ctx.work / s, args={**ctx.args, "set": s})
        sub.work.mkdir(parents=True, exist_ok=True)
        vols = D._vols(sub)
        if not vols:
            continue
        D.run(sub)
        roots += [str(sub.work / "exp" / f"bench-{D.dws(ctx.book)}-{v}" / "A" / v) for v in vols]
    if not roots:
        raise LookupError("no_gold")
    out = ctx.work / "runs.json"
    out.write_text(json.dumps({"roots": roots}, ensure_ascii=False), encoding="utf-8")
    return out


def _cells(roots: list[str]) -> list[dict]:
    from ..decide_bench import d4_evidence as E
    out = []
    for r in roots:
        for f in E._pages(Path(r)).values():
            out += list(E._cells(f)[0].values())
    return out


def _is_var():
    try:
        from open_guji_cv.variants import are_variants
    except Exception:       # noqa: BLE001
        return lambda a, b: False
    return lambda a, b: bool(a and b) and are_variants(a, b)


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from ..decide_bench import group_score as G
    from ...groups.registry import FLOW_GROUPS
    roots = json.loads(Path(pred).read_text(encoding="utf-8"))["roots"]
    vols = [Path(r).name for r in roots]
    groups = {gid: {"name": g.name, "kind": g.kind, "members": g.members} for gid, g in FLOW_GROUPS.items()}
    labels = G.load_labels(Path(ctx.res["dataset"]) / LABELS, vols)
    res = G.score_groups(_cells(roots), labels, groups, _is_var())
    m = {**G.totals(res["by_group"]), "labelled_cells": len(labels), "by_group": res["by_group"],
         "groups_no_data": res["no_data"], "groups_small_n": res["small_n"], "groups_total": len(groups)}
    return BenchResult("decide-groups", ctx.book, vols, m, "wrong_admit", items=res["rows"], n=len(res["rows"]))


register(BenchSpec(
    id="decide-groups", title="形近字组 benchmark（组内首选对率、弃权率、放错字必须 0；按书按组）",
    steps=("group_decision", "char_decide"), owner="CV4", gold={b: LABELS_DIR for b in LABEL_BOOKS},
    needs=("gold", "config", "code", "raw", "glyph_lib", "models", "corpus"), primary="wrong_admit", run=run, score=score,
    cost="heavy", guards=(Guard("wrong_admit", "max", 0), Guard("flip_worse", "max", 0)),
    item_key="id", item_ok="ok", plan=plan,
    args={"set": "small｜large｜all（缺省 small＝殿本 vol01；large＝vol02、vol04；all 两个都跑）"}))
