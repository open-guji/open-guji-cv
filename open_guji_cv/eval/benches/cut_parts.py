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
from ..bench import CUT_STEPS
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
         "suspect_recall": t["suspect"]["recall"], "suspect_false_alarm": t["suspect"]["false_alarm_rate"],
         "suspect_precision": t["suspect"]["precision"],
         "block_recall": t["block"]["recall"], "block_false_alarm": t["block"]["false_alarm_rate"],
         "bad": r["bad"], "good": r["good"], "columns": r["columns"], "pages_no_gate": len(r["pages_no_gate"]),
         "missing": r["missing"], "missing_rate": round(r["missing"] / (r["columns"] + r["missing"]), 4) if r["columns"] + r["missing"] else None,
         "by_reason": r["by_reason"], "by_set": r["by_set"], "by_pinned": r["by_pinned"],
         "pinned_columns": r["by_pinned"]["columns"], "scoring": r["scoring"]}
    if r.get("rs"):                                          # 旧口径（只看 row_segment 的格）留作副指标，供和旧基线对
        o = r["rs"]["tiers"]
        m.update(bad_rs=r["rs"]["bad"], good_rs=r["rs"]["good"], any_recall_rs=o["any"]["recall"],
                 any_false_alarm_rs=o["any"]["false_alarm_rate"], suspect_recall_rs=o["suspect"]["recall"],
                 suspect_false_alarm_rs=o["suspect"]["false_alarm_rate"],
                 dropped_cols=len(r["dropped"]), dropped=r["dropped"][:50], junk_ok_cols=len(r["junk_ok"]))
    items = [{"id": k, "ok": v["bad"] == v["any"], "bad": v["bad"], "block": v["block"], "any": v["any"], "set": v["set"],
              **({"suspect": v["suspect"]} if "suspect" in v else {}),
              **({"pinned": v["pinned"], "cmp_skip": True} if v.get("pinned") else {})}       # 人定切分的列不进翻转清单
             for k, v in sorted(r["cols"].items())]
    return BenchResult("cut-gate", ctx.book, list(ctx.vols), m, "any_recall", items=items, n=r["columns"])


register(BenchSpec(
    id="cut-gate", params=CUT_STEPS, title="2 切字出口闸 cut_gate：坏列检出率、好列误报率（真值＝最终产物的格对金标列全对）", steps=("cut_gate",),
    owner="CV2", gold=C.GOLD, needs=("gold", "config", "code", "raw", "products", "models"), primary="any_recall", primary_dir="min",
    run=C.run, score=_gate_score, guards=(Guard("flip_worse", "max", 0),), suites=("cut", "layout-change"), plan=C.plan,
    score_rev=2,  # 2：真值按最终产物（cell_shrink 判空的格不算字；金标是字而产物清空记丢字坏列），旧口径留 *_rs（CV0 12-03，不可与旧值直比）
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
    id="cut-alt-cover", params=CUT_STEPS, title="2d 备选够不够好（A 层候选覆盖）：主切法切错的列里，备选 alt_columns 含一份全对切法的比例（目标 ≥0.9）",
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
    id="cut-2e-frame", params=CUT_STEPS, title="2e 字框压缩·列首列尾紧框（不带框线、不切笔；2c 的结果）", steps=("column_end", "cell_shrink"),
    owner="CV2", gold=_GOLD_F, needs=("gold", "config", "code", "raw", "products", "models"), primary="iou90", primary_dir="min",
    run=_run_pages(_P_FRAME), gold_extra=("char-segmentation/cut-frame",), score=_frame_score("cut-2e-frame", "cut-frame", None),
    guards=(Guard("iou90", "min", IOU_FLOOR["cut-2e-frame"]), Guard("flip_worse", "max", 0)), suites=("cut",), plan=_P_FRAME))

def _tb_frame_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    """列首／列尾格带没带上下版框线（按像素量预测框，1px 也算；`eval/cut_tb_frame`）。页＝cut-frame 分片的页。"""
    from .. import cut_tb_frame as TB
    pages = {v: {p for p in ps if not C.is_skipped(ctx, v, p)}
             for v, ps in (ctx.pages or _P_FRAME(Path(ctx.res["gold"]), ctx.book, ctx.vols)).items()}
    m = TB.measure(pred / "ws", pages)
    s = TB.summarize(m)
    items = [{"id": k, "ok": v["rows"] == 0, "rows": v["rows"], "end": v["end"],
              **({"seal": True, "cmp_skip": True} if v["seal"] else {})} for k, v in sorted(m.items())]
    return BenchResult("cut-tb-frame", ctx.book, list(ctx.vols), s, "framed", items=items, n=s["cells"])


register(BenchSpec(
    id="cut-tb-frame", params=CUT_STEPS, title="2e 列首列尾字框带没带上下版框线（按像素量，1px 也算；cut-frame 分片的页、全部列端格）",
    steps=("column_end", "cell_shrink"), owner="CV2", gold=_GOLD_F, needs=("gold", "config", "code", "raw", "products", "models"),
    primary="framed", run=_run_pages(_P_FRAME), gold_extra=("char-segmentation/cut-frame",), score=_tb_frame_score,
    guards=(Guard("flip_worse", "max", 0),), suites=("cut",), plan=_P_FRAME))

register(BenchSpec(
    id="cut-2e-ink", params=CUT_STEPS, title="2e 字框压缩·列中干净字紧框（切笔／带渣，金标 v0.1 由人核格界＋连通域推出）", steps=("cell_shrink",),
    owner="CV2", gold=_GOLD2, needs=("gold", "config", "code", "raw", "products", "models"), primary="iou90", primary_dir="min",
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
    id="cut-2b-band", params=CUT_STEPS, title="2b 字带左右边：列中干净字的字身墨有没有被抹（金标 v0.1）", steps=("column_band",),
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
    id="cut-rulers", params=CUT_STEPS, title="切字体检四把尺子 R1–R4（R2 格线穿字、R3 首格上残墨、R4 紧框切字；无金标）", steps=STEPS,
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
    id="cut-lattice", params=CUT_STEPS, title="2d 字间逐线：cut-lattice 金标切线对上几条（错列修回／好列保住；--arg split=tune|blind|all）",
    steps=("row_segment",), owner="CV2", gold=_GOLD_L, needs=("gold", "config", "code", "raw", "products", "models"),
    primary="lines_ok", run=_run_pages(_plan_lattice), score=_lattice_score,
    guards=(Guard("flip_worse", "max", 0),), suites=("cut",), plan=_plan_lattice,       # good 组是 11-25 冻结时的现役，现役已变，不设绝对护栏
    args={"split": "tune（缺省，调参集）／blind（盲测，只在定稿、上线前跑）／all"}, gold_extra=(LATTICE,)))


# ---------------------------------------------------------------- cut-lattice-cover：逐线候选够不够（A 层，lattice 影子键）
#: A 层目标（跨板块接口第二节）：现役切错的列里，每条金标切线附近都有候选线的列占比 ≥ 这个数。
LATTICE_COVER_TARGET = 0.9
#: 成本上限（CV0／CV3／CV4 12-01）：一轨候选总数（含现役线）≤ 现役线数的这么多倍。
LATTICE_MAX_MULT = 4.0


def lattice_cover(S, items: list[dict], prod: Path, cache: Path, *, tol: float = 0.15, opts: dict | None = None) -> dict:
    """逐线候选覆盖。`S`＝dataset `cut-lattice/score.py`（判现役列对错用它的口径），`items`＝cut-lattice 的列。

    候选取产物里的 `ColumnCells.lattice`；产物没有（书没开 `row_segment.lattice`）就拿现役格＋列图现算（同一个函数
    `seg.lattice.column_lattice`，缺省参数或 `opts`），`source` 记 offline。
    覆盖：金标线（原图 y 经本列格角点插值到列图）±`tol`×金标线间距中位内有候选，或与某条候选之间行墨都 <0.02（同一条白缝）。
    有雙行小注的列按金标的两轨各量一遍（正文线两轨都要有）；现役没切出小注的列用整列那一轨量。"""
    import statistics
    from types import SimpleNamespace as NS

    import cv2
    import numpy as np

    from ...seg import lattice as L
    from ...utils.image_io import imread
    res = {"cols": {}, "wrong": 0, "good": 0, "w_lines": 0, "w_cov": 0, "w_cols_cov": 0, "g_lines": 0, "g_cov": 0,
           "g_cols_cov": 0, "w_cand": 0, "w_cur": 0, "g_cand": 0, "g_cur": 0, "by_origin": {}, "source": {}, "missing": 0}
    pages: dict = {}
    for it in items:
        vol, page, col = str(it["vol"]), int(it["page"]), int(it["col"])
        if (vol, page) not in pages:
            f = prod / vol / "row_segment" / f"p{page:04d}.json"
            pages[(vol, page)] = json.loads(f.read_text(encoding="utf-8"))["cells"] if f.exists() else None
        d = pages[(vol, page)]
        mc = next((c for c in (d or {}).get("columns", []) if c["col"] == col), None)
        pc = [c for c in (mc or {}).get("cells", []) if c.get("kind") not in ("blank", None)]
        if not pc or any(c.get("quad_page") is None for c in pc):
            res["missing"] += 1
            continue
        wrong = not S.score_col(it, pc)["line_exact"]
        cells = [NS(**{k: c.get(k) for k in ("y0", "y1", "x0", "x1", "kind", "sub", "slot")}) for c in mc["cells"]]
        img = imread(str(cache / vol / "column_image" / f"p{page:04d}c{col:02d}.png"), cv2.IMREAD_GRAYSCALE)
        lat, src = (L.unpack(mc["lattice"]) if mc.get("lattice") else None), "product"
        if lat is None:
            if img is None:
                res["missing"] += 1
                continue
            lat, src = L.column_lattice(img, mc.get("content_x"), cells, mc.get("period"), **(opts or {})), "offline"
        res["source"][src] = res["source"].get(src, 0) + 1
        cy, py = [], []
        for c in pc:
            ys = [q[1] for q in c["quad_page"]]
            cy += [c["y0"], c["y1"]]
            py += [min(ys), max(ys)]
        o = np.argsort(py)
        pys, cys = np.array(py)[o], np.array(cy)[o]
        sl = (cys[-1] - cys[0]) / max(pys[-1] - pys[0], 1.0)

        def to_col(y: float) -> float:
            if y < pys[0]:
                return float(cys[0] + (y - pys[0]) * sl)
            if y > pys[-1]:
                return float(cys[-1] + (y - pys[-1]) * sl)
            return float(np.interp(y, pys, cys))

        ptracks = sorted({r["track"] for r in lat})
        seqs = L.tracks_of(cells)
        ink = (img < 128).astype(np.float32) if img is not None else None
        gjz = sorted({l["track"] for l in it["lines"]} & {"a", "b"})
        okmap: dict = {}
        for t in (gjz or ["main"]):
            gl = sorted((to_col(sum(p[1] for p in l["page_ends"]) / 2), l["track"], l["k"]) for l in it["lines"]
                        if l["track"] in (t, "main"))
            gaps = [b[0] - a[0] for a, b in zip(gl, gl[1:])]
            tl = tol * (statistics.median(gaps) if gaps else 100.0)
            pt = "main" if "main" in ptracks else f"jiazhu_{'a' if t == 'main' else t}"
            if pt not in ptracks:
                pt = ptracks[0] if ptracks else None
            cand = [r for r in lat if r["track"] == pt]
            cs = None
            if ink is not None and pt in seqs:
                cs = np.convolve(L._row_ink(ink, seqs[pt], mc.get("content_x")), np.ones(5) / 5, mode="same")
            for y, tt, k in gl:
                best = min(cand, key=lambda r: abs(r["y"] - y), default=None)
                ok = best is not None and abs(best["y"] - y) <= tl
                if not ok and cs is not None:
                    for r in cand:
                        if abs(r["y"] - y) < 4 * tl:
                            a0, b0 = sorted((int(round(r["y"])), int(round(y))))
                            a0, b0 = max(0, a0), min(len(cs) - 1, b0)
                            if b0 >= a0 and cs[a0:b0 + 1].max() < L.GAP_INK:
                                ok, best = True, r
                                break
                prev = okmap.get((tt, k))
                okmap[(tt, k)] = (ok if prev is None else (prev[0] and ok), best["origin"] if ok else None, round(y, 1))
        n, n_ok = len(okmap), sum(v[0] for v in okmap.values())
        n_cur = sum(1 for r in lat if "cur" in r["origin"].split("+"))
        g = "w" if wrong else "g"
        res["wrong" if wrong else "good"] += 1
        res[g + "_lines"] += n
        res[g + "_cov"] += n_ok
        res[g + "_cols_cov"] += n_ok == n
        res[g + "_cand"] += len(lat)
        res[g + "_cur"] += n_cur
        if wrong:
            for v in okmap.values():
                if v[0] and "cur" not in v[1].split("+"):
                    for oo in v[1].split("+"):
                        res["by_origin"][oo] = res["by_origin"].get(oo, 0) + 1
        res["cols"][it["key"]] = {"wrong": wrong, "group": it.get("group"), "split": it.get("split"), "lines": n, "covered": n_ok,
                                  "cand": len(lat), "cur": n_cur, "jiazhu_gold": bool(gjz), "jiazhu_pred": "main" not in ptracks,
                                  "miss": [[tt, k, v[2]] for (tt, k), v in sorted(okmap.items()) if not v[0]]}
    return res


def _lattice_cover_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    ds = Path(ctx.res.get("dataset") or Path(ctx.res["gold"]).parents[2])
    short = Path(ctx.res["gold"]).name
    split = _lattice_split(ctx)
    S = _lattice_mod(ds)
    items = gold_rows(ctx, _lattice_items(ds, short, split))
    r = lattice_cover(S, items, _products(pred), pred / "ws" / "cache")

    def rate(a, b):
        return round(a / b, 4) if b else None

    m = {"cover": rate(r["w_cols_cov"], r["wrong"]), "target": LATTICE_COVER_TARGET,
         "line_cover": rate(r["w_cov"], r["w_lines"]), "wrong": r["wrong"], "wrong_covered": r["w_cols_cov"],
         "wrong_lines": r["w_lines"], "wrong_lines_covered": r["w_cov"],
         "cand_mult": rate(r["w_cand"] + r["g_cand"], r["w_cur"] + r["g_cur"]), "cand_mult_max": LATTICE_MAX_MULT,
         "good": r["good"], "good_covered": r["g_cols_cov"], "good_line_cover": rate(r["g_cov"], r["g_lines"]),
         "good_cand_mult": rate(r["g_cand"], r["g_cur"]), "good_cand_per_col": rate(r["g_cand"], r["good"]),
         "by_origin": r["by_origin"], "source": r["source"], "missing": r["missing"],
         "missing_rate": rate(r["missing"], len(items)), "split": split, "cols": len(r["cols"])}
    # 逐列 ok＝这列每条金标线附近都有候选；翻转＝原来够得着的列现在够不着
    out = [{"id": k, "ok": v["covered"] == v["lines"], **v} for k, v in sorted(r["cols"].items())]
    return BenchResult("cut-lattice-cover", ctx.book, list(ctx.vols), m, "cover", items=out, n=len(r["cols"]))


register(BenchSpec(
    id="cut-lattice-cover", params=CUT_STEPS,
    title="2d 逐线候选够不够（A 层）：现役切错的列里，每条金标线附近都有 lattice 候选线的列占比（目标 ≥0.9，候选 ≤4×现役线；--arg split）",
    steps=("row_segment",), owner="CV2", gold=_GOLD_L, needs=("gold", "config", "code", "raw", "products", "models"),
    primary="cover", run=_run_pages(_plan_lattice), score=_lattice_cover_score,
    guards=(Guard("flip_worse", "max", 0), Guard("cand_mult", "max", LATTICE_MAX_MULT)), suites=("cut",), plan=_plan_lattice,
    args={"split": "tune（缺省）／blind／all"}, gold_extra=(LATTICE,),
    primary_none_ok="现役没有切错的列时覆盖率无定义"))

