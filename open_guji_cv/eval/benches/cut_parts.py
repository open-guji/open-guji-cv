"""切字各小步的 bench（CV2，bench 统一接口 P1，2026-11-28）：都借 cut-2d 的跑法（冻结 cut-bench 页 → 只跑切字大步），
再用各自的打分器量同一份产物。

| bench | 量哪步 | 打分器 | 逐样本 |
|---|---|---|---|
| `cut-gate` | cut_gate 出口闸 | `cut_bench.gate_metrics`（以 2d 列全对为真值） | 列：闸的裁决对不对（坏列拦或旗、好列放行） |
| `cut-2e-frame` | 2e cell_shrink 列首列尾（2c 的结果） | `cut_frame`，分片 cut-frame | 格：IoU≥0.9 且不切笔不带渣 |
| `cut-2e-ink` | 2e cell_shrink 列中干净字 | `cut_frame --junk-tol 6`，分片 shrink-ink | 同上 |
| `cut-2b-band` | 2b column_band | `cut_ink.band_score`，分片 band-ink | 格：字身墨没被字带抹掉 |
| `cut-rulers` | 2d／2e 体检（R1–R4，无金标） | `eval/rulers.measure` | 无（只报数） |
| `cut-lattice` | 2d 字间逐线（cut-lattice 金标切线，含折线） | dataset `cut-lattice/score.py` | 列：金标切线全对上且不多线 |

金标目录 `ctx.res["gold"]` 都是 cut-bench 的这本书（`char-segmentation/cut-bench/<短名>/`，冻结与跑要用）；
各分片 items 在同一个测试集仓的兄弟目录 `char-segmentation/<分片>/items.jsonl`，按 `book`＝短名挑这本书。
分片的页都在 cut-bench 里（11-28 核过），只跑分片涉及的页。各分片登记在 `gold_extra`，干净会话里 manager 一并检出。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from .. import cut_frame as CF
from .. import cut_ink as CI
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from ..bench import gold_rows as _gold_rows
from . import cut as C


def gold_rows(ctx, rows, key: str = "vol") -> list[dict]:
    """`bench.gold_rows`，再去掉从冻结包起跑时跳过的页上的样本（`C.split_frozen`；这些页没跑，不能算缺样本）。"""
    return [r for r in _gold_rows(ctx, rows, key) if "page" not in r or not C.is_skipped(ctx, r[key], r["page"])]

STEPS = ("column_warp", "column_band", "column_end", "row_segment", "cell_shrink")


def _shard(gold: Path, name: str) -> list[dict]:
    """cut-bench 金标目录 → 兄弟分片里这本书的 items（status ok／fixed）。"""
    f = Path(gold).parents[1] / name / "items.jsonl"
    short = Path(gold).name
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if r.get("book") == short and r.get("status", "ok") in ("ok", "fixed")]


def _plan_from(name: str):
    def plan(gold: Path, book: str, vols: list) -> dict:
        out: dict = {}
        for r in _shard(gold, name):
            v = str(r["vol"])
            if not vols or v in vols:
                out.setdefault(v, set()).add(int(r["page"]))
        return {v: sorted(p) for v, p in out.items()}
    return plan


def _run_pages(plan):
    """cut-2d 的跑法，页只取本分片涉及的。"""
    def run(ctx: BenchCtx) -> Path:
        if ctx.pages is None:
            ctx.pages = plan(Path(ctx.res["gold"]), ctx.book, ctx.vols)
        return C.run(ctx)
    return run


def _products(pred: Path) -> Path:
    return pred / "ws" / "products"


# ---------------------------------------------------------------- cut-gate
def _gate_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from .. import cut_bench as CB
    short = Path(ctx.res["gold"]).name
    r = CB.gate_metrics(ctx.work / "bench" / short, _products(pred), pinned=C.pinned(ctx))
    t = r["tiers"]
    m = {"any_recall": t["any"]["recall"], "any_false_alarm": t["any"]["false_alarm_rate"], "any_precision": t["any"]["precision"],
         "block_recall": t["block"]["recall"], "block_false_alarm": t["block"]["false_alarm_rate"],
         "bad": r["bad"], "good": r["good"], "columns": r["columns"], "pages_no_gate": len(r["pages_no_gate"]),
         "missing": r["missing"], "missing_rate": round(r["missing"] / (r["columns"] + r["missing"]), 4) if r["columns"] + r["missing"] else None,
         "by_reason": r["by_reason"], "by_set": r["by_set"], "by_pinned": r["by_pinned"],
         "pinned_columns": r["by_pinned"]["columns"]}
    items = [{"id": k, "ok": v["bad"] == v["any"], "bad": v["bad"], "block": v["block"], "any": v["any"], "set": v["set"],
              **({"pinned": v["pinned"], "cmp_skip": True} if v.get("pinned") else {})}       # 人定切分的列不进翻转清单
             for k, v in sorted(r["cols"].items())]
    return BenchResult("cut-gate", ctx.book, list(ctx.vols), m, "any_recall", items=items, n=r["columns"])


register(BenchSpec(
    id="cut-gate", title="2 切字出口闸 cut_gate：坏列检出率、好列误报率（真值＝2d 列全对）", steps=("cut_gate",),
    owner="CV2", gold=C.GOLD, needs=("gold", "config", "code", "raw", "products", "models"), primary="any_recall",
    run=C.run, score=_gate_score, guards=(Guard("flip_worse", "max", 0),), suites=("cut",), plan=C.plan,
    primary_none_ok="金标里没有坏列时检出率无定义（如朱楓林集 2d 列全对）"))


# ---------------------------------------------------------------- cut-alt-cover：备选够不够好（A 层候选覆盖）
#: A 层目标（跨板块接口第二节）：主切法切错的列里，备选含一份全对切法的比例 ≥ 这个数。现状远低于它，先只报数、不设护栏。
ALT_COVER_TARGET = 0.9


def _alt_cover_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from .. import cut_bench as CB
    short = Path(ctx.res["gold"]).name
    r = CB.alt_cover(ctx.work / "bench" / short, _products(pred))
    m = {"cover": r["cover"], "target": ALT_COVER_TARGET, "wrong": r["wrong"], "wrong_with_alt": r["wrong_with_alt"],
         "covered": r["covered"], "good": r["good"], "good_with_alt": r["good_with_alt"], "alts": r["alts"],
         "alts_on_good": r["alts_on_good"], "alts_on_good_exact": r["alts_on_good_exact"],
         "oracle_col_exact": r["oracle_col_exact"], "cand_ratio": r["cand_ratio"], "columns": r["columns"],
         "by_origin": r["by_origin"], "by_set": r["by_set"], "missing": r["missing_cols"]}
    # 逐列 ok＝这列有一份切法（主切法或备选）全对；翻转＝原来够得着的列现在够不着
    items = [{"id": k, "ok": bool(v["main_ok"] or v["covered"]), **v} for k, v in sorted(r["cols"].items())]
    return BenchResult("cut-alt-cover", ctx.book, list(ctx.vols), m, "cover", items=items, n=r["columns"])


register(BenchSpec(
    id="cut-alt-cover", title="2d 备选够不够好（A 层候选覆盖）：主切法切错的列里，备选 alt_columns 含一份全对切法的比例（目标 ≥0.9）",
    steps=("row_segment",), owner="CV2", gold=C.GOLD, needs=("gold", "config", "code", "raw", "products", "models"),
    primary="cover", run=C.run, score=_alt_cover_score, guards=(Guard("flip_worse", "max", 0),), suites=("cut",),
    plan=C.plan, primary_none_ok="主切法没有切错的列时覆盖率无定义（如朱楓林集 2d 列全对）"))


# ---------------------------------------------------------------- 2e 紧框（cut-frame、shrink-ink）
def _frame_score(bench_id: str, shard: str, junk_tol: float | None):
    def score(ctx: BenchCtx, pred: Path) -> BenchResult:
        root = _products(pred)
        rows = gold_rows(ctx, [r for r in _shard(Path(ctx.res["gold"]), shard) if r.get("tight")])
        r = CF.score(rows, CF.load_pred(root), 2.0, junk_tol, CF.load_cells(root))
        a = r["groups"].get("all") or {"cells": 0, "iou_ok": 0, "cut": 0, "junk": 0, "missing": 0, "misaligned": 0, "iou_sum": 0.0}
        n = a["cells"] or 1
        m = {"iou90": round(a["iou_ok"] / n, 4), "cut": a["cut"], "junk": a["junk"], "missing": a["missing"],
             "misaligned": a["misaligned"], "mean_iou": round(a["iou_sum"] / n, 4), "cells": a["cells"],
             "tol_px": r["tol"], "junk_tol_px": r["junk_tol"],
             "groups": {k: v for k, v in r["groups"].items() if k != "all"}}
        items = [{"id": k, "ok": bool(j["iou_ok"] and not j["cut"] and not j["junk"]),
                  **{x: j[x] for x in ("iou_ok", "cut", "junk", "missing", "misaligned", "iou")}}
                 for k, j in sorted(r["cells"].items())]
        return BenchResult(bench_id, ctx.book, list(ctx.vols), m, "iou90", items=items, n=a["cells"])
    return score


_P_FRAME, _P_INK, _P_BAND = _plan_from("cut-frame"), _plan_from("shrink-ink"), _plan_from("band-ink")
_GOLD2 = {k: v for k, v in C.GOLD.items() if v.endswith(("/shiji", "/qtw", "/mbj", "/hanshu"))}
# band-ink／shrink-ink 小分片：史記、全唐文、朱楓林集（11-29）、汉书（dataset #165：band-ink 0.3.0、shrink-ink 0.3.0，11-30 接入）

#: iou 类 bench 的最低门槛（CV0 2026-11-30：v0.10.9 护栏汉书 iou90 0.0 没门槛仍判 ok）。绝对下限，只挡「明显坏了」，
#: 细的回退仍靠 `--against` 翻转清单。取法：11-30 各书基线里最低的再让一档（cut-2e-frame 殿本 0.72、朱楓林集 0.81；
#: cut-2e-ink 史記 0.90）。
IOU_FLOOR = {"cut-2e-frame": 0.6, "cut-2e-ink": 0.8}

_GOLD_F = dict(C.GOLD)   # cut-frame 六书全有：另有汉书、脉经、殿本（11-29，0.4.1）

register(BenchSpec(
    id="cut-2e-frame", title="2e 字框压缩·列首列尾紧框（不带框线、不切笔；2c 的结果）", steps=("column_end", "cell_shrink"),
    owner="CV2", gold=_GOLD_F, needs=("gold", "config", "code", "raw", "products", "models"), primary="iou90",
    run=_run_pages(_P_FRAME), gold_extra=("char-segmentation/cut-frame",), score=_frame_score("cut-2e-frame", "cut-frame", None),
    guards=(Guard("iou90", "min", IOU_FLOOR["cut-2e-frame"]), Guard("flip_worse", "max", 0)), suites=("cut",), plan=_P_FRAME))

register(BenchSpec(
    id="cut-2e-ink", title="2e 字框压缩·列中干净字紧框（切笔／带渣，金标 v0.1 由人核格界＋连通域推出）", steps=("cell_shrink",),
    owner="CV2", gold=_GOLD2, needs=("gold", "config", "code", "raw", "products", "models"), primary="iou90",
    run=_run_pages(_P_INK), gold_extra=("char-segmentation/shrink-ink",), score=_frame_score("cut-2e-ink", "shrink-ink", 6.0),
    guards=(Guard("iou90", "min", IOU_FLOOR["cut-2e-ink"]), Guard("flip_worse", "max", 0)), suites=("cut",), plan=_P_INK))


# ---------------------------------------------------------------- 2b 字带
def _band_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    rows = gold_rows(ctx, _shard(Path(ctx.res["gold"]), "band-ink"))
    r = CI.band_score(rows, _products(pred))
    a = r["groups"].get("all") or {"cols": 0, "cells": 0, "erase": 0, "erase_cols": 0, "missing": 0, "margin_px": {}}
    m = {"erase": a["erase"], "erase_cols": a["erase_cols"], "missing": a["missing"], "cells": a["cells"], "cols": a["cols"],
         "margin_median_px": a["margin_px"].get("median"), "margin_p10_px": a["margin_px"].get("p10"), "tol_px": r["tol"]}
    items = [{"id": k, "ok": not j["erase"] and not j["missing"], **j} for k, j in sorted(r["cells"].items())]
    return BenchResult("cut-2b-band", ctx.book, list(ctx.vols), m, "erase", items=items, n=a["cells"])


register(BenchSpec(
    id="cut-2b-band", title="2b 字带左右边：列中干净字的字身墨有没有被抹（金标 v0.1）", steps=("column_band",),
    owner="CV2", gold=_GOLD2, needs=("gold", "config", "code", "raw", "products", "models"), primary="erase",
    run=_run_pages(_P_BAND), gold_extra=("char-segmentation/band-ink",), score=_band_score,
    guards=(Guard("erase", "max", 0), Guard("flip_worse", "max", 0)), suites=("cut",), plan=_P_BAND))


# ---------------------------------------------------------------- 体检：四把尺子（无金标）
_RULERS = """
import json, sys
from open_guji_cv.eval.rulers import measure
out = {}
for vol, pages in json.loads(sys.argv[1]).items():
    out[vol] = measure(vol, pages, full=True)
print(json.dumps(out, ensure_ascii=False, default=str))
"""


def _rulers_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    pages = {v: [p for p in sorted(ps) if not C.is_skipped(ctx, v, p)]
             for v, ps in (ctx.pages or C.plan(Path(ctx.res["gold"]), ctx.book, ctx.vols)).items()}
    pages = {v: ps for v, ps in pages.items() if ps}
    r = subprocess.run([sys.executable, "-c", _RULERS, json.dumps(pages)], env=C.run_env(pred), capture_output=True,
                       text=True, check=False)
    if r.returncode:
        raise RuntimeError(f"rulers 失败：{r.stderr[-800:]}")
    res = json.loads(r.stdout.strip().splitlines()[-1])
    num: dict = {}
    hits: dict = {}                                  # 页 → {尺子: 命中数}
    for vol, x in res.items():
        for ru in x.get("rulers", []):
            a = num.setdefault(ru["key"], [0, 0])
            a[0] += ru["num"] or 0
            a[1] += ru["den"] or 0
            for d in ru.get("detail", []):
                h = hits.setdefault(f"{vol}:{d.get('page')}", {})
                h[ru["key"]] = h.get(ru["key"], 0) + 1
    m: dict = {k: (round(100.0 * a / b, 2) if b else None) for k, (a, b) in num.items()}
    m.update({f"{k}_num": a for k, (a, b) in num.items()})
    m.update({f"{k}_den": b for k, (a, b) in num.items()})
    lost = {f"{v}:{p}" for v, ps in pages.items() for p in C.missing_products(pred, v, ps, ("row_segment",)).get("row_segment", [])}
    m["missing"] = len(lost)                         # 没有切字产物的页（与 n 同口径：页），可信门按它判
    items = [{"id": f"{v}:{p}", "ok": not hits.get(f"{v}:{p}") and f"{v}:{p}" not in lost, **hits.get(f"{v}:{p}", {}),
              **({"missing": True} if f"{v}:{p}" in lost else {})}
             for v, ps in sorted(pages.items()) for p in ps]       # 逐页：哪把尺子命中几处（翻转＝页从干净变脏）
    return BenchResult("cut-rulers", ctx.book, list(ctx.vols), m, "R2", items=items, n=len(items))


register(BenchSpec(
    id="cut-rulers", title="切字体检四把尺子 R1–R4（R2 格线穿字、R3 首格上残墨、R4 紧框切字；无金标）", steps=STEPS,
    owner="CV2", gold=C.GOLD, needs=("gold", "config", "code", "raw", "products", "models"), primary="R2",
    run=C.run, score=_rulers_score, guards=(Guard("flip_worse", "max", 0),), suites=("cut",), plan=C.plan))


# ---------------------------------------------------------------- 2d 字间逐线：cut-lattice（dataset 根下，CV2 维护）
LATTICE = "cut-lattice"


def _lattice_mod(ds: Path):
    """打分器就是 dataset `cut-lattice/score.py`（只依赖本目录；评测集与口径同版本走，不在 cv 里抄一份）。"""
    import importlib.util
    f = Path(ds) / LATTICE / "score.py"
    spec = importlib.util.spec_from_file_location("_cut_lattice_score", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _lattice_items(ds: Path, short: str, split: str) -> list[dict]:
    f = Path(ds) / LATTICE / "items.jsonl"
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if r["book"] == short and (split == "all" or r["split"] == split)]


def _lattice_split(ctx: BenchCtx) -> str:
    sp = (ctx.args or {}).get("split", "tune")
    if sp not in ("tune", "blind", "all"):
        raise ValueError(f"cut-lattice --arg split 只认 tune／blind／all，给的是 {sp}")
    return sp


def _plan_lattice(gold: Path, book: str, vols: list) -> dict:
    ds = Path(gold).parents[2]                    # <dataset>/char-segmentation/cut-bench/<短名>
    out: dict = {}
    for r in _lattice_items(ds, Path(gold).name, "all"):    # 冻结、取原图按全部列的页（tune／blind 共用一份产物）
        if not vols or str(r["vol"]) in vols:
            out.setdefault(str(r["vol"]), set()).add(int(r["page"]))
    return {v: sorted(p) for v, p in out.items()}


def _lattice_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    ds = Path(ctx.res.get("dataset") or Path(ctx.res["gold"]).parents[2])
    short = Path(ctx.res["gold"]).name
    split = _lattice_split(ctx)
    S = _lattice_mod(ds)
    items = gold_rows(ctx, _lattice_items(ds, short, split))
    miss = sorted({f'{r["vol"]}:{r["page"]}' for r in items
                   if not (_products(pred) / str(r["vol"]) / "row_segment" / f'p{int(r["page"]):04d}.json').exists()})
    if miss:          # 切字整页失败（如缺 torch）时少打的列不能当没这些列，否则出个 n=2 的「ok」（2026-11-29 实遇）
        raise RuntimeError(f"cut-lattice：{len(miss)} 页没有 row_segment 产物（{', '.join(miss[:5])}…），切字没跑全，见 run 日志")
    res = S.run(items, _products(pred), [short], "all", S._polys())
    a = S.summary(res).get("all") or {}
    n = a.get("cols", 0)
    m = {"line_exact": round(a["line_exact"] / n, 4) if n else None,
         "lines_ok": round(a["lines_ok"] / a["lines"], 4) if a.get("lines") else None,
         "count_ok": round(a["count_ok"] / n, 4) if n else None,
         "wrong_fixed": a.get("wrong_fixed", 0), "wrong_cols": a.get("wrong_cols", 0),
         "good_kept": a.get("good_kept", 0), "good_cols": a.get("good_cols", 0),
         "good_lost": a.get("good_cols", 0) - a.get("good_kept", 0),
         "lines": a.get("lines", 0), "lines_ok_n": a.get("lines_ok", 0), "cols": n, "split": split,
         "act_cols": a.get("act_cols", 0), "act_exact": a.get("act_exact", 0),
         "act_lines_ok": round(a["act_ok"] / a["act_lines"], 4) if a.get("act_lines") else None}
    out = [{"id": k, "ok": bool(r["line_exact"]), "group": r["group"], "split": r["split"], "lines": r["lines"],
            "lines_ok": r["ok"], "extra": r["extra"], "count_ok": r["count_ok"], "n_pred": r["n_pred"],
            "act_exact": (r.get("actual") or {}).get("exact")} for k, r in sorted(res.items())]
    return BenchResult("cut-lattice", ctx.book, list(ctx.vols), m, "lines_ok", items=out, n=n)


_GOLD_L = {k: v for k, v in C.GOLD.items()}       # cut-lattice 四书都有（史記、全唐文、殿本、脉经）

register(BenchSpec(
    id="cut-lattice", title="2d 字间逐线：cut-lattice 金标切线对上几条（错列修回／好列保住；--arg split=tune|blind|all）",
    steps=("row_segment",), owner="CV2", gold=_GOLD_L, needs=("gold", "config", "code", "raw", "products", "models"),
    primary="lines_ok", run=_run_pages(_plan_lattice), score=_lattice_score,
    guards=(Guard("flip_worse", "max", 0),), suites=("cut",), plan=_plan_lattice,       # good 组是 11-25 冻结时的现役，现役已变，不设绝对护栏
    args={"split": "tune（缺省，调参集）／blind（盲测，只在定稿、上线前跑）／all"}, gold_extra=(LATTICE,)))
