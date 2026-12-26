"""decide-groups：形近字组 benchmark（CV4，接统一接口，2026-11-28）：每个字组在每本书上的组内首选对率、弃权率、放错字。

做法：先按 decide 的冻结层跑一遍收尾（关人裁，`--arg set=small|large|all`，缺省 small＝殿本 vol01），再拿产物逐格对
decide 金标行（按原图框锚定的人裁，不新增金标；定向金标标注 11-28 暂停）分组打分；unified.jsonl 按格号对不上重切后的格（殿本 vol01 98% 漂移），
只出 `unified_*` 体检键。口径与组×格计数见 `decide_bench/group_score.py`。书同 decide（殿本、史記、全唐文、脉经各有锚定金标；册里没有某组的金标格，该组就是 `no_data`）。unified.jsonl 只有殿本册。
主指标 `wrong_admit`（放行字也在本组里、却与人裁字不同＝组内混淆，**必须 0**）；逐组明细在 `by_group`，没数据与不足 30 格的组单列。
"""
from __future__ import annotations

import dataclasses
import collections
import json
from pathlib import Path

from ..bench import DECIDE_STEPS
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
    """异体判定同 decide 的 score.py：严格码位只认生产异体图（edges.tsv 的宽松异体不算，score_rev 4）。"""
    from ..decide_bench.variant_judge import strict_var
    return strict_var


def E_l2(roots):
    from ..decide_bench import d4_evidence as E
    return E.l2_metrics([r for r in roots if r.exists()])


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from ..decide_bench import group_score as G
    from ...groups import near_registry as NR
    rj = json.loads(Path(pred).read_text(encoding="utf-8"))
    roots = rj["roots"]
    vols = [Path(r).name for r in roots]
    groups = {gid: {"name": g.raw.get("name"), "kind": g.raw["registry"]["kind"], "members": frozenset(g.chars)}
              for gid, g in NR.load().groups.items() if g.registered}
    all_rows = [json.loads(l) for f in rj["anchored"] for l in Path(f).read_text(encoding="utf-8").splitlines() if l.strip()]
    from ..decide_bench.ruling_cover import split_rows
    rows, cover = split_rows(all_rows)           # 主分只算没被裁定覆盖的格；覆盖档单报（CV0 12-01）
    cells, lab = G.anchored_inputs(rows)
    res = G.score_groups(cells, lab, groups, _is_var(), drift_filter=False)
    labels = G.load_labels(Path(ctx.res["dataset"]) / LABELS, vols)
    un = G.totals(G.score_groups(_cells(roots), labels, groups, _is_var())["by_group"])
    m = {"human_leak": None if (all_rows and "leak" not in all_rows[0]) else sum(1 for r in all_rows if r.get("leak")),   # 金标格上被评产物走人裁来源的格数（应 0；按人判来源计，不分档）
         "by_covered": cover,
         # 缺页缺格（CV0 12-02）：本次 char_decide 没出这页／这格的金标格记 missing，trust_check 按 max_missing 判 failed
         "missing": sum(1 for r in rows if r["outcome"] == "缺格"), "missing_rate": round(sum(1 for r in rows if r["outcome"] == "缺格") / len(rows), 4) if rows else 1.0,
         **G.totals(res["by_group"]), "gold_cells": len(lab), "by_group": res["by_group"],
         "groups_no_data": res["no_data"], "groups_small_n": res["small_n"],
         # A 项（形近字组 bench，CV4 12-06）：无金标的组 no_gold 不算过；<30 格 thin；逐组 gold_n／status 在 by_group
         "no_gold_groups": res["no_gold"], "thin_groups": res["thin"],
         "group_gold": [{"group": g, "type": v.get("kind"), "gold_n": v["gold_n"], "status": v["status"]} for g, v in sorted(res["by_group"].items())],
         "gold_headline": f"{len(res['no_gold'])} 组 no_gold，{len(res['thin'])} 组 thin",
         "gold_status_counts": {k: sum(1 for v in res["by_group"].values() if v["status"] == k) for k in ("no_gold", "thin", "lt50", "ok")}, "groups_total": len(groups),
         "unified_labelled": len(labels), "unified_judged": un["group_cells"], "unified_drift": un["drift"], "unified_absent": un["absent"],
         **E_l2([Path(r) for r in roots]),
         **D._uid_gap_metrics(ctx, ctx.work / "x"), **D.uid_gone_metrics(ctx.work)}   # 身份账缺口（各金标集子目录，CV0 12-03）
    lib = ctx.args.get("lib", "current")           # 严格口径 `--arg lib=heldout`：同 decide，字形库副本删测试页上的本书刻例（decide._heldout），各金标集各一份
    m["lib"] = lib
    hs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(Path(ctx.work).glob("*/lib_holdout.json"))]
    if hs:
        m["lib_holdout"] = {"removed": sum(int((d.get("removed") or {}).get("glyph.db") or 0) for d in hs),
                            "pages": sum(len(d.get("pages") or []) if not isinstance(d.get("pages"), int) else d["pages"] for d in hs),
                            "whole_vols": sorted({str(v) for d in hs for v in (d.get("whole_vols") or [])})}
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
    # 12-22 CV0 10:45Z：金标写入者（gold_origin：model／human／unknown／unresolved）；去掉模型写的格后的组内放错字数以 wrong_admit_nomodel_total 为准
    srcm = {r["id"]: r.get("src") for r in rows if r.get("id")}
    sc = collections.Counter(r.get("src") or "unknown" for r in rows)
    _wr = [x for x in res["rows"] if x.get("outcome") == "放错字" and not x.get("outside")]
    _go = next((Path(f).parent / "gold_origin.json" for f in rj["anchored"] if (Path(f).parent / "gold_origin.json").is_file()), None)
    _info = json.loads(_go.read_text(encoding="utf-8")) if _go else None
    _bad = sc.get("unresolved", 0) > 0 or _info is None
    m.update({"gold_model_total": sc.get("model", 0), "gold_human_total": sc.get("human", 0), "gold_unknown_total": sc.get("unknown", 0),
              "gold_unresolved_total": sc.get("unresolved", 0), "gold_pending_total": sc.get("pending", 0), "gold_unknown_claimed_total": sum(1 for r in rows if r.get("src_sub") == "claimed"),
              "wrong_admit_nomodel_total": None if _bad else sum(1 for x in _wr if srcm.get(x["cell"]) != "model"),
              "wrong_admit_nomodelpending_total": None if _bad else sum(1 for x in _wr if srcm.get(x["cell"]) not in ("model", "pending"))})
    extra = {"wrong_admit_model_list": [x["id"] for x in _wr if srcm.get(x["cell"]) == "model"][:100],
             "gold_origin": _info or {"error": "没有 gold_origin.json（score 没写）：金标来源未区分"}}
    return BenchResult("decide-groups", ctx.book, vols, m, "wrong_admit", items=res["rows"], n=len(res["rows"]), extra=extra)


register(BenchSpec(
    score_rev=6,  # 6：anchored_inputs 按 canon_flip 把本书码位表同字的算同字（殿本 策→䇿，12-22，decide-groups 放错字 1→0）；5：缺页缺格记 missing 进缺样本率，收尾缺／空不再退读快照 seed_admit（CV0 12-02，不可与旧值直比）；2：#2449 主分只算人裁快照未覆盖格；3：#2461 改 skip_human 判据（CV0 12-01）；4：异体只认生产图（12-02）
    id="decide-groups", params=DECIDE_STEPS, title="形近字组 benchmark（组内首选对率、弃权率、放错字必须 0；按书按组）",
    steps=("group_decision", "char_decide"), owner="CV4", gold=dict(D.GOLD), gold_extra=("decide-bench/large",),
    needs=("gold", "config", "code", "raw", "glyph_lib", "models", "corpus"), primary="wrong_admit", run=run, score=score,
    cost="heavy", guards=(Guard("wrong_admit", "max", 0), Guard("l2_unavailable", "max", 0), Guard("flip_worse", "max", 0)),
    item_key="id", item_ok="ok", plan=plan,
    args={"set": "small｜large｜maijing｜all（缺省 small＝殿本 vol01；large＝vol02、vol04；脉经缺省 maijing＝第 1 册测试集；all＝small＋large）",
          "lib": "current｜heldout：heldout＝严格口径，字形库副本删掉测试页上的本书刻例后从 glyph_match 起重跑（同 decide；起跑步固定，metrics.lib_holdout 记删了多少）",
          "pages": "N｜all：只跑组内格最多的 N 页（缺省 25；史記、全唐文缺省 8，各约 8～10 分钟，抽样）；all＝全部页（史記、全唐文 2 小时级，发版前用）"}))
