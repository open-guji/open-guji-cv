"""decide-groups：形近字组 benchmark（CV4，接统一接口，2026-11-28）：每个字组在每本书上的组内首选对率、弃权率、放错字。

做法：先按 decide 的冻结层跑一遍收尾（关人裁，`--arg set=small|large|all`，缺省 small＝殿本 vol01），再拿产物逐格对
decide 金标行（按原图框锚定的人裁，不新增金标；定向金标标注 11-28 暂停）分组打分；unified.jsonl 按格号对不上重切后的格（殿本 vol01 98% 漂移），
只出 `unified_*` 体检键。口径与组×格计数见 `decide_bench/group_score.py`。书同 decide（殿本、史記、全唐文、脉经各有锚定金标；册里没有某组的金标格，该组就是 `no_data`）。unified.jsonl 只有殿本册。
主指标 `wrong_admit`（放行字也在本组里、却与人裁字不同＝组内混淆，**必须 0**）；逐组明细在 `by_group`，没数据与不足 30 格的组单列。
"""
from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import dataclasses
import json
from pathlib import Path

from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from . import decide as D

LABELS = "char-groups/labels/unified.jsonl"


def plan(gold: Path, book: str, vols: list) -> dict:
    """册清单同 decide（small＋large 都算，manager 按它备原图、产物包）；金标分片同 decide（decide-bench/small，另读 large）。"""
    return D.plan(gold, book, vols)


def _sets(ctx: BenchCtx) -> list[str]:
    s = ctx.args.get("set", D.default_set(D.dws(ctx.book)))
    if s == "all":
        return ["small", "large"]
    if s not in D.SETS + ("maijing",):
        raise ValueError("decide-groups 的 set 只有 small｜large｜maijing｜all")
    return [s]


DEFAULT_GROUP_PAGES = 25      # 脉经 30 页约 11 分钟（含取包），25 页≈9 分钟；`--arg pages=all` 跑全部页
#: 按书缺省页数（单书测试集要 ≤10 分钟，P2）：史記 03 冷缓存实测约 40 秒固定＋每页 40～55 秒（cell_shrink 记忆修复 cv#2181 后，
#: 25 页远端 1374 秒），取 8 页≈8 分钟；全唐文每页更慢（004 全页 6956 秒），同取 8 页待实测。别的书用 DEFAULT_GROUP_PAGES。
BOOK_GROUP_PAGES = {"988g3f0wsu": 8, "995ejelvk0": 8}


def _group_pages(ctx: BenchCtx) -> int:
    v = str(ctx.args.get("pages", BOOK_GROUP_PAGES.get(D.dws(ctx.book), DEFAULT_GROUP_PAGES)))
    return 0 if v == "all" else int(v)


def run(ctx: BenchCtx) -> Path:
    if ctx.args.get("layer", "frozen") != "frozen":
        raise ValueError("decide-groups 只跑 frozen 层")
    roots, anchored = [], []
    for s in _sets(ctx):
        sub = dataclasses.replace(ctx, work=ctx.work / s, args={**ctx.args, "set": s, "group_pages": _group_pages(ctx)})
        sub.work.mkdir(parents=True, exist_ok=True)
        vols = D._vols(sub)
        if not vols:
            continue
        pa = D.run(sub)
        anchored += [str(pa)]
        roots += [str(sub.work / "exp" / f"bench-{D.dws(ctx.book)}-{v}" / "A" / v) for v in vols]
    if not roots:
        raise LookupError("no_gold")
    out = ctx.work / "runs.json"
    out.write_text(json.dumps({"roots": roots, "anchored": anchored}, ensure_ascii=False), encoding="utf-8")
    return out


def _cells(roots: list[str]) -> list[dict]:
    from ..decide_bench import d4_evidence as E
    out = []
    for r in roots:
        for f in E._pages(Path(r)).values():
            out += list(E._cells(f)[0].values())
    return out


def _is_var():
    """异体判定同 decide 的 score.py：cv variants 图 ∪ config/hanzi/core/edges.tsv 里 relation=variant 的对（變／𬽠、策／䇿 不在 variants 图里）。"""
    try:
        from open_guji_cv.variants import are_variants
    except Exception:       # noqa: BLE001
        are_variants = lambda a, b: False       # noqa: E731
    edges = set()
    ef = cv_root() / "config/hanzi/core/edges.tsv"
    if ef.exists():
        for l in ef.read_text(encoding="utf-8").splitlines():
            t = l.split("\t")
            if len(t) > 2 and t[2] == "variant":
                edges |= {(t[0], t[1]), (t[1], t[0])}
    return lambda a, b: bool(a and b) and (are_variants(a, b) or (a, b) in edges)


def E_l2(roots):
    from ..decide_bench import d4_evidence as E
    return E.l2_metrics([r for r in roots if r.exists()])


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from ..decide_bench import group_score as G
    from ...groups.registry import FLOW_GROUPS
    rj = json.loads(Path(pred).read_text(encoding="utf-8"))
    roots = rj["roots"]
    vols = [Path(r).name for r in roots]
    groups = {gid: {"name": g.name, "kind": g.kind, "members": g.members} for gid, g in FLOW_GROUPS.items()}
    all_rows = [json.loads(l) for f in rj["anchored"] for l in Path(f).read_text(encoding="utf-8").splitlines() if l.strip()]
    from ..decide_bench.ruling_cover import split_rows
    rows, cover = split_rows(all_rows)           # 主分只算没被裁定覆盖的格；覆盖档单报（CV0 12-01）
    cells, lab = G.anchored_inputs(rows)
    res = G.score_groups(cells, lab, groups, _is_var(), drift_filter=False)
    labels = G.load_labels(Path(ctx.res["dataset"]) / LABELS, vols)
    un = G.totals(G.score_groups(_cells(roots), labels, groups, _is_var())["by_group"])
    m = {"human_leak": None if (all_rows and "leak" not in all_rows[0]) else sum(1 for r in all_rows if r.get("leak")),   # 金标格上被评产物走人裁来源的格数（应 0；按人判来源计，不分档）
         "by_covered": cover,
         **G.totals(res["by_group"]), "gold_cells": len(lab), "by_group": res["by_group"],
         "groups_no_data": res["no_data"], "groups_small_n": res["small_n"], "groups_total": len(groups),
         "unified_labelled": len(labels), "unified_judged": un["group_cells"], "unified_drift": un["drift"], "unified_absent": un["absent"],
         **E_l2([Path(r) for r in roots])}
    tm: dict = {}
    for f in sorted(Path(ctx.work).glob("*/timing.json")):          # run.py 写的分段耗时（秒）：pack_fetch、exp_run
        for k, v in json.loads(f.read_text(encoding="utf-8")).items():
            tm[k] = round(tm.get(k, 0.0) + float(v), 1)
    for f in sorted(Path(ctx.work).glob("*/exp/*/perf/*/*.jsonl")):  # exp 的逐步耗时（wall_s）：看哪一步占时间
        for l in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(l) if l.strip() else {}
            if r.get("t") == "step" and r.get("step"):
                k = "step:" + r["step"]
                tm[k] = round(tm.get(k, 0.0) + float(r.get("wall_s") or 0), 1)
    if tm:
        m["timing_s"] = tm
    return BenchResult("decide-groups", ctx.book, vols, m, "wrong_admit", items=res["rows"], n=len(res["rows"]))


register(BenchSpec(
    score_rev=3,  # 2：#2449 主分只算人裁快照未覆盖格；3：#2461 改 skip_human 判据（CV0 12-01）
    id="decide-groups", title="形近字组 benchmark（组内首选对率、弃权率、放错字必须 0；按书按组）",
    steps=("group_decision", "char_decide"), owner="CV4", gold=dict(D.GOLD), gold_extra=("decide-bench/large",),
    needs=("gold", "config", "code", "raw", "glyph_lib", "models", "corpus"), primary="wrong_admit", run=run, score=score,
    cost="heavy", guards=(Guard("wrong_admit", "max", 0), Guard("l2_unavailable", "max", 0), Guard("flip_worse", "max", 0)),
    item_key="id", item_ok="ok", plan=plan,
    args={"set": "small｜large｜maijing｜all（缺省 small＝殿本 vol01；large＝vol02、vol04；脉经缺省 maijing＝第 1 册测试集；all＝small＋large）",
          "pages": "N｜all：只跑组内格最多的 N 页（缺省 25；史記、全唐文缺省 8，各约 8～10 分钟，抽样）；all＝全部页（史記、全唐文 2 小时级，发版前用）"}))
