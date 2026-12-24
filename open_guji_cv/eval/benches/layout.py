"""第一步版面三个 bench 接统一接口（CV1，2026-11-28，P1）。

| id | 小步 | 量什么 | 金标（dataset） |
|---|---|---|---|
| `layout` | 1b 版框界行（`border_detect`＋闸） | 界行偏差（≤5px 算准）、漏线多线、框、列数、页型 | `layout/items.jsonl`（79 页，按册别名分书） |
| `page-survey` | 1a 页面预检（尺寸异常页） | 异常页召回／精确率、形态；正常页判异常必须为 0 | `page-survey/items.jsonl`（种子，rule 快照） |
| `seal-box` | 1c 印章定位 | 印章框 IoU 召回／精确率；漏认必须为 0 | `seal-box/items.jsonl`（只有待核底稿＝no_gold） |
| `page-type-special` | 写本特殊版式页探测（表页／目录职名页，`detectors/special_page`，不进 Step） | 表页／目录页召回；未点名页判成特殊的页数 | `page-type-silver/<书>/items.jsonl`（银标，先汉书） |

金标按「册别名」存页（`vol01`、`sj05`、`qtw005`、`mj01`），一份文件覆盖四套书；这里按书 id（工作区 id）取各自的
别名并换回真册号（`vol01`→`vol01`，`sj05`→`05`，`qtw005`→`005`，`mj01`→`1`）。三个 bench 的 `plan` 只给金标涉及的页，
manager 只取这些原图。`layout`、`seal-box` 在书仓里按册 yaml 现跑第一大步（`--from layout --to layout`），产物写进
工作目录，不动正式产物；`page-survey` 的输入冻结在金标里（尺寸），不需要图。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .. import layout_bench as lb
from .. import layout_metrics as lm
from .. import seal_bench as sb
from .. import survey_bench as vb
from ...detectors.special_page import classify_special, page_features
from ..bench import LAYOUT_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register, vol_fn
from .cut_gate_cell import raw_path

#: 书 id（工作区 id）→ 金标册别名前缀
PREFIX = {"siku-zongmu": "vol", "988g3f0wsu": "sj", "995ejelvk0": "qtw", "99k3i35yww": "mj", "988g89tszv": "hs"}


def vol_of(alias: str) -> str:
    """金标册别名 → 真册号。"""
    if alias.startswith("vol"):
        return alias
    for pre in ("sj", "qtw", "mj", "hs"):
        if alias.startswith(pre):
            n = alias[len(pre):]
            return str(int(n)) if pre == "mj" and n.isdigit() and int(n) < 2 else n
    return alias


def _read(gold: Path) -> list[dict]:
    return [json.loads(l) for l in Path(gold).read_text(encoding="utf-8").splitlines() if l.strip()]


def _items(gold, book: str, vols=None, human_only: bool = False, vmap=None) -> list[dict]:
    """金标条目。`vmap`（`BenchCtx.vol_of_gold`）给了就按它认册，册名换成 ctx.vols 的写法（返回副本）；不给按 `vols` 字面过滤（plan 用）。"""
    pre = PREFIX.get(book)
    out = []
    for it in _read(gold):
        a = it["anchor"]
        if pre is None or not a["book"].startswith(pre) or it.get("status", "active") != "active":
            continue
        if human_only and it.get("label_origin", "human") != "human":
            continue
        if vmap is not None:
            v0 = vol_of(a["book"])
            nv = vmap(v0)
            if nv is None:
                continue
            if nv != v0:                                   # 册改过名（殿本 vol01→01）：金标不改，这里换成现行册名
                it = {**it, "anchor": {**a, "book": nv}}
        elif vols and vol_of(a["book"]) not in vols:
            continue
        out.append(it)
    return out


def _plan(gold: Path, book: str, vols: list, human_only: bool = False, vmap=None) -> dict:
    out: dict[str, set] = {}
    for it in _items(gold, book, vols, human_only, vmap):
        out.setdefault(vol_of(it["anchor"]["book"]), set()).add(int(it["anchor"]["page"]))
    return {v: sorted(p) for v, p in out.items()}


def plan_layout(gold: Path, book: str, vols: list) -> dict:
    return _plan(gold, book, vols)


def plan_seal(gold: Path, book: str, vols: list) -> dict:
    return _plan(gold, book, vols, human_only=True)       # 只有待核底稿＝没金标，manager 报 no_gold


def _run_layout(ctx: BenchCtx, plan: dict, params: dict | None = None) -> Path:
    """在书仓里对金标页现跑第一大步，产物写到 `<work>/pred/products`（`GUJI_PRODUCTS_DIR`），不动正式产物。"""
    pred = ctx.work / "pred"
    (pred / "products").mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ("GUJI_ANTHROPIC_API_KEY", "GUJI_LLM_ONLINE")}
    env.update(GUJI_WORKSPACE=str(ctx.res["ws"]), GUJI_PRODUCTS_DIR=str(pred / "products"),
               GUJI_CODE_DRIFT="warn", PYTHONIOENCODING="utf-8")
    if ctx.res.get("data_home"):
        env["GUJI_DATA_HOME"] = str(ctx.res["data_home"])
    for vol, pages in plan.items():
        cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", ctx.args.get("pipeline", "guji_default"), vol,
               "-w", str(ctx.res["ws"]), "--from", "layout", "--to", "layout", "--pages", ",".join(map(str, pages)),
               "--force", "--no-pack", "--allow-cv-mismatch", "--why", "bench layout", "--allow-missing-deps"]
        pr = ctx.params if params is None else params
        if pr:
            cmd += ["--params", json.dumps(pr, ensure_ascii=False)]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        (ctx.work / f"run-{vol}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(f"{vol} 版面跑失败（日志 {ctx.work}/run-{vol}.log）：{r.stderr[-500:]}")
    if ctx.args.get("keep"):                                 # 排查用：把现跑产物留一份（`--arg keep=<目录>`）
        import shutil
        shutil.copytree(pred / "products", ctx.args["keep"], dirs_exist_ok=True)
    return pred


# ───────────────────────── layout（1b）─────────────────────────

def run_layout(ctx: BenchCtx) -> Path:
    return _run_layout(ctx, _plan(Path(ctx.res["gold"]), ctx.book, ctx.vols, vmap=vol_fn(ctx)))


def score_layout(ctx: BenchCtx, pred: Path) -> BenchResult:
    products = pred / "products"
    per, items, missing = [], [], []
    blank_skips, real_wrong_skips = [], []
    for it in _items(ctx.res["gold"], ctx.book, ctx.vols, vmap=vol_fn(ctx)):
        a = it["anchor"]
        key = f"{a['book']}:{a['page']}"
        d = lb.pred_doc(products, vol_of(a["book"]), int(a["page"]))
        if d is None:
            missing.append(key)
            items.append({"id": key, "ok": False, "missing": True})
            continue
        r = lm.page_metrics(dict(it["expected"], book=a["book"], stratum=it.get("stratum")), d)
        per.append((key, r))
        v = r.get("vlines") or {}
        p95 = v.get("line_p95", [])
        miss = v.get("n_gold", 0) - v.get("n_matched", 0)
        pol = r.get("policy") or {}
        blank_skip = bool(pol.get("wrong_skip")) and (it["expected"].get("page_type") == "blank")
        if blank_skip:                                       # 金标空白页被闸按封面跳过：没有字可丢，不算「该切却跳过」
            blank_skips.append(key)
        elif pol.get("wrong_skip"):
            real_wrong_skips.append(key)
        items.append({"id": key, "ok": miss == 0 and not any(x > 5 for x in p95) and not (pol.get("wrong_skip") and not blank_skip),
                      "lines_missed": miss, "lines_gt5": sum(x > 5 for x in p95),
                      "p95_max": round(max(p95), 1) if p95 else None, "wrong_skip": bool(pol.get("wrong_skip")) and not blank_skip, "blank_skipped": blank_skip})
    if not per:
        return BenchResult("layout", ctx.book, ctx.vols, {}, "line_ok_rate", items=items, status="failed",
                           reason=f"金标页都没有产物：{missing[:5]}")
    a = lb.summarize_recs(per)
    gold_lines = a["lines_gold"]
    gt5 = a["line_gt_px"][">5"]
    ok_lines = a["lines_matched"] - gt5
    pol = a.get("policy") or {}
    fr = a.get("frame") or {}
    m = {"line_ok_rate": round(ok_lines / gold_lines, 4) if gold_lines else None,
         "recall@0.05": a.get("recall@0.05"), "lines_gold": gold_lines,
         "lines_missed": gold_lines - a["lines_matched"], "lines_extra": a["lines_pred"] - a["lines_matched"],
         "lines_gt5px": gt5, "lines_gt10px": a["line_gt_px"][">10"], "lines_gt20px": a["line_gt_px"][">20"],
         "top_frame_p95_px": (a.get("top_frame_px") or {}).get("p95"),
         "bottom_frame_p95_px": (a.get("bottom_frame_px") or {}).get("p95"),
         "frame_kind_acc": fr.get("kind_acc"), "n_cols_acc": a.get("n_cols_acc"),
         "policy_acc": pol.get("acc"), "wrong_skip": len(real_wrong_skips), "blank_skipped": len(blank_skips), "wrong_keep": pol.get("wrong_keep", 0),
         "pages": a["pages"], "pages_missing": len(missing), "worst": a["worst"]}
    return BenchResult("layout", ctx.book, ctx.vols, m, "line_ok_rate", items=items, n=len(items))


# ───────────────────────── page-survey（1a）─────────────────────────

def run_survey(ctx: BenchCtx) -> Path:
    return ctx.work                                         # 输入冻结在金标里，没有要跑的


def score_survey(ctx: BenchCtx, pred: Path) -> BenchResult:
    its = _items(ctx.res["gold"], ctx.book, ctx.vols, vmap=vol_fn(ctx))
    rep = vb.run(its)
    flips = set(rep["flips"])
    items = [{"id": r["key"], "ok": r["gold_odd"] == r["pred_odd"] and r["gold_kind"] == r["pred_kind"],
              "origin": r["origin"], "gold_odd": r["gold_odd"], "pred_odd": r["pred_odd"]} for r in rep["rows"]]
    rows = rep["rows"]
    tp = sum(r["gold_odd"] and r["pred_odd"] for r in rows)
    fn = sum(r["gold_odd"] and not r["pred_odd"] for r in rows)
    fp = sum((not r["gold_odd"]) and r["pred_odd"] for r in rows)
    m = {"agree": round(1 - len(flips) / len(rows), 4) if rows else None, "pages": len(rows),
         "gold_odd": tp + fn, "recall": tp / (tp + fn) if tp + fn else None,
         "precision": tp / (tp + fp) if tp + fp else None, "false_alarm": fp, "missed_odd": fn,
         "human_labels": sum(r["origin"] == "human" for r in rows), "skipped_books": rep["skipped_books"]}
    reason = "" if m["human_labels"] else "金标全是 rule 快照（无人核），只能当回归"
    return BenchResult("page-survey", ctx.book, ctx.vols, m, "agree", items=items, n=len(items), reason=reason)


# ───────────────────────── seal-box（1c）─────────────────────────

def seal_run_params(params: dict | None) -> dict:
    """seal-box 现跑的运行覆盖：在调用方给的参数上清空 `seal_detect.overrides`。
    书级 overrides 是人核结果（人核框直接当产物），不是算法配置；不清的话 bench 量的是人核框自己（qtw090:152 的 overreach 就是这么来的，
    CV0 11-30 定）。书的其余真实配置（如殿本 `stain_fit: false`）照常生效；运行覆盖按字段合并，`overrides: {}` 整个换掉书级那份。"""
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in (params or {}).items()}
    sd = dict(out.get("seal_detect") or {})
    sd["overrides"] = {}
    out["seal_detect"] = sd
    return out


def run_seal(ctx: BenchCtx) -> Path:
    return _run_layout(ctx, _plan(Path(ctx.res["gold"]), ctx.book, ctx.vols, human_only=True, vmap=vol_fn(ctx)),
                       params=seal_run_params(ctx.params))


def score_seal(ctx: BenchCtx, pred: Path) -> BenchResult:
    thr = float(ctx.args.get("iou", 0.5))
    its = _items(ctx.res["gold"], ctx.book, ctx.vols, human_only=True, vmap=vol_fn(ctx))
    rep = sb.run(pred / "products", [dict(i, anchor={"book": vol_of(i["anchor"]["book"]), "page": i["anchor"]["page"]})
                                     for i in its], thr)
    s = rep["summary"].get("全部") or {}
    m = {f"recall@iou{thr}": s.get(f"recall@iou{thr}"), f"precision@iou{thr}": s.get(f"precision@iou{thr}"),
         "iou_median": s.get("iou_median"), "kind_acc": s.get("kind_acc"), "gold_seals": s.get("gold_seals", 0),
         "missed_seals": len(s.get("missed_seals", [])), "extra_seals": len(s.get("extra_seals", [])),
         "overreach_seals": len(s.get("overreach_seals", [])),
         "pred_seals": s.get("pred_seals", 0),
         "pages": s.get("pages", 0)}
    # 比例口径（CV0 12-01 定）：overreach 率＝压出去的框数 ÷ 预测框数，金标分母变了也可比；无预测框记 0.0
    m["overreach_rate"] = round(m["overreach_seals"] / m["pred_seals"], 4) if m["pred_seals"] else 0.0
    missed = set(x.rsplit("#", 1)[0] for x in s.get("missed_seals", []))
    over = set(x.rsplit("#", 1)[0] for x in s.get("overreach_seals", []))
    items = [{"id": f"{i['anchor']['book']}:{i['anchor']['page']}",
              "ok": (f"{vol_of(i['anchor']['book'])}:{i['anchor']['page']}" not in missed
                     and f"{vol_of(i['anchor']['book'])}:{i['anchor']['page']}" not in over)} for i in its]
    return BenchResult("seal-box", ctx.book, ctx.vols, m, f"recall@iou{thr}", items=items, n=len(items))


# ───────────────────────── page-type-special（写本特殊版式页）─────────────────────────
# CV1 cv #2616 的探测器（表页／目录职名页），GM2 12-05 代接统一接口；口径同 `eval/special_page_bench.py`：
# 银标只有点名页（table／roster）是正向；`unnamed_default` 的 body 不是核过的正文，只数「被判成特殊」的页（不算错、待看图）；
# cover 不计分、不跑。第一步现跑（同 layout），读 border_detect 的 borders＋原图。

SPECIAL_KINDS = ("table", "roster")


def _special_items(gold, book: str, vols=None, vmap=None) -> list[dict]:
    return [it for it in _items(gold, book, vols, vmap=vmap)
            if it["expected"].get("page_type") in SPECIAL_KINDS or "unnamed_default" in it.get("tags", [])]


def plan_special(gold: Path, book: str, vols: list) -> dict:
    out: dict[str, set] = {}
    for it in _special_items(gold, book, vols):
        out.setdefault(vol_of(it["anchor"]["book"]), set()).add(int(it["anchor"]["page"]))
    return {v: sorted(p) for v, p in out.items()}


def run_special(ctx: BenchCtx) -> Path:
    vm = vol_fn(ctx)
    plan: dict[str, set] = {}
    for it in _special_items(ctx.res["gold"], ctx.book, ctx.vols, vmap=vm):
        plan.setdefault(vol_of(it["anchor"]["book"]), set()).add(int(it["anchor"]["page"]))
    return _run_layout(ctx, {v: sorted(p) for v, p in plan.items()})


def special_pred(products: Path, img: Path, vol: str, page: int) -> str | None:
    """一页的探测结果；缺 border_detect 产物或原图返回 None。"""
    bj = products / vol / "border_detect" / f"p{page:04d}.json"
    if not bj.exists() or img is None or not Path(img).exists():
        return None
    import numpy as np
    from PIL import Image
    b = json.loads(bj.read_text(encoding="utf-8"))["borders"]
    gray = np.array(Image.open(img).convert("L"))
    W = gray.shape[1]
    xs = [W - v["x_at_top"] for v in b.get("verticals") or []]   # x_at_top 右上原点 → 左原点
    try:
        top, bot = b["top"]["y_at_right"], b["bottom"]["y_at_right"]
    except (KeyError, TypeError):
        return "body"                                            # 没框：探测器同样给不出特殊
    return classify_special(page_features(gray, top, bot, xs))


def score_special(ctx: BenchCtx, pred: Path) -> BenchResult:
    products = pred / "products"
    items, missing, flagged = [], [], []
    hit = {k: 0 for k in SPECIAL_KINDS}
    tot = {k: 0 for k in SPECIAL_KINDS}
    for it in _special_items(ctx.res["gold"], ctx.book, ctx.vols, vmap=vol_fn(ctx)):
        a = it["anchor"]
        vol, page = vol_of(a["book"]), int(a["page"])
        key = f"{vol}:{page}"
        truth = it["expected"]["page_type"]
        named = truth in SPECIAL_KINDS
        p = special_pred(products, raw_path(ctx, vol, page), vol, page)
        if named:
            tot[truth] += 1
        if p is None:
            missing.append(key)
            items.append({"id": key, "ok": False, "missing": True, "truth": truth})
            continue
        if named:
            hit[truth] += p == truth
            items.append({"id": key, "ok": p == truth, "truth": truth, "pred": p})
        else:
            if p != "body":
                flagged.append(key)
            items.append({"id": key, "ok": p == "body", "truth": "unnamed", "pred": p})
    n_named = sum(tot.values())
    m = {"special_recall": round(sum(hit.values()) / n_named, 4) if n_named else None,
         "table_recall": round(hit["table"] / tot["table"], 4) if tot["table"] else None,
         "roster_recall": round(hit["roster"] / tot["roster"], 4) if tot["roster"] else None,
         "table_pages": tot["table"], "roster_pages": tot["roster"],
         "unnamed_pages": len(items) - n_named, "unnamed_flagged": len(flagged), "unnamed_flagged_list": flagged[:50],
         "missing": len(missing), "missing_list": missing[:20]}
    return BenchResult("page-type-special", ctx.book, ctx.vols, m, "special_recall", items=items, n=len(items),
                       reason="银标（册配置 page_kinds 点名页，非逐页人核）；未点名页判特殊＝待看图，不一定是错")


_G = {ws: "layout/items.jsonl" for ws in PREFIX}
register(BenchSpec(
    id="layout", params=LAYOUT_STEPS, title="1b 版框界行（界行偏差、框、列数、页型）", steps=("border_detect", "border_detect_gate"),
    owner="CV1", gold=_G, needs=("gold", "config", "code", "raw"), primary="line_ok_rate", primary_dir="min",
    run=run_layout, score=score_layout, guards=(Guard("wrong_skip", "max", 0), Guard("flip_worse", "max", 0)),
    score_rev=2,  # 2：金标框型 none 的边不计框线位置偏差，只计框型（CV1 12-22，脈經 mj01:4／全唐文 qtw060:93 封面空白页；top/bottom_frame_p95 不可与旧值直比，旧基线按新算法重标）
    suites=("layout", "layout-change"), args={"pipeline": "管线（缺省 guji_default）", "keep": "排查用：把现跑产物拷到这个目录"}, plan=plan_layout))

register(BenchSpec(
    id="page-survey", params=LAYOUT_STEPS, title="1a 页面预检（尺寸异常页）", steps=("page_survey",),
    owner="CV1", gold={ws: "page-survey/items.jsonl" for ws in PREFIX}, needs=("gold",), primary="agree", primary_dir="min",
    run=run_survey, score=score_survey, guards=(Guard("false_alarm", "max", 0), Guard("flip_worse", "max", 0)),
    suites=("layout", "layout-change"), plan=lambda gold, book, vols: _plan(gold, book, vols)))

register(BenchSpec(
    id="seal-box", params=LAYOUT_STEPS, title="1c 印章定位（框 IoU）", steps=("seal_detect",),
    owner="CV1", gold={ws: "seal-box/items.jsonl" for ws in PREFIX if ws != "99k3i35yww"},
    # 脈經整项移出护栏（CV0 11-30，印章不再追；bench登记表）
    needs=("gold", "config", "code", "raw"),
    primary="recall@iou0.5", run=run_seal, score=score_seal,
    # recall@iou0.5 / overreach_rate / extra_seals 缺省不设限（min 0／max 1／max 1e9），只给按书登记门槛的书用；其余书仍按个数门槛
    guards=(Guard("missed_seals", "max", 0), Guard("overreach_seals", "max", 0),
            Guard("recall@iou0.5", "min", 0.0), Guard("overreach_rate", "max", 1.0),
            Guard("extra_seals", "max", 10**9), Guard("flip_worse", "max", 0)),
    # 按书门槛（CV0 12-01 定；GM2 三本实测 dev acd9695，含 #2372）：
    #   殿本 vol20:282 本来就漏，missed≤1（CV1 11-30）；
    #   史記／汉书改比例：金标分母会变，个数不可比。个数门槛放开，改守 recall 下限与 overreach_rate（压出去的框÷预测框）上限，
    #   各留一档余量（recall 让 1 个印、overreach 多 1 个框）：
    #   史記 80 印金标（dataset #286）实测 recall 0.9875（missed 1）、79 框压 30 → recall≥0.975（78/80，再漏 1 印）、rate≤0.3925（31/79＝0.3924，指标取 4 位小数，故写 0.3925；多 1 个框）；
    #   汉书 实测 recall 1.0、7 框压 3 → recall≥0.857（6/7）、rate≤0.572（4/7）。
    #   全唐文：检出器认不出卷末淡印（清 overrides 后 0/92，真漏，已知缺陷「卷末淡印检测」，修好再标门槛）→ recall 只记录不设限，
    #   但 extra_seals＝0、overreach_seals＝0 是实门。
    guard_overrides={"siku-zongmu": {"missed_seals": 1},
                     "988g3f0wsu": {"missed_seals": 10**9, "overreach_seals": 10**9, "recall@iou0.5": 0.975, "overreach_rate": 0.3925},
                     "988g89tszv": {"missed_seals": 10**9, "overreach_seals": 10**9, "recall@iou0.5": 0.857, "overreach_rate": 0.572},
                     "995ejelvk0": {"missed_seals": 10**9, "extra_seals": 0}},
    suites=("layout", "layout-change"), args={"iou": "IoU 门限（缺省 0.5）", "pipeline": "管线（缺省 guji_default）"}, plan=plan_seal))

register(BenchSpec(
    id="page-type-special", params=LAYOUT_STEPS, title="写本特殊版式页探测（表页／目录职名页召回）", steps=("border_detect",),
    owner="CV1", gold={"988g89tszv": "page-type-silver/hanshu/items.jsonl"},
    needs=("gold", "config", "code", "raw"), primary="special_recall", run=run_special, score=score_special,
    # 汉书 694 页实测（CV1 #2616）：表页 117/117、目录页 58/58、未点名 515 页 0 判特殊
    guards=(Guard("unnamed_flagged", "max", 0), Guard("flip_worse", "max", 0)),
    suites=("layout", "layout-change"), args={"pipeline": "管线（缺省 guji_default）", "keep": "排查用：把现跑产物拷到这个目录"},
    plan=plan_special))


# ───────────────────────── layout-dianben-sha（第一步产物变更护栏）─────────────────────────
#: 殿本不再改（用户 11-26）：第一步改动不应让殿本 border_detect 产物变。现跑金标页，逐页比与 main 产物包同页文件的 sha
#: （产物序列化确定、键排序，见 ProductStore.write）。ok＝与 main 包逐字节同；flip_worse 护栏＝相对基线新变的页。
#: 变了不一定错：PR 正文写「指纹变更：border_detect 起过期（原因）」并请用户点头（CV1 版面线验收与复现手册第 3 节）。
SHA_STEPS = ("border_detect",)


def score_dianben_sha(ctx: BenchCtx, pred: Path) -> BenchResult:
    import hashlib
    main = Path(ctx.res["products"])
    items, same, changed, missing = [], 0, [], []
    for it in _items(ctx.res["gold"], ctx.book, ctx.vols, vmap=vol_fn(ctx)):
        a = it["anchor"]
        vol, pg = vol_of(a["book"]), int(a["page"])
        for step in SHA_STEPS:
            key = f"{a['book']}:{pg}:{step}"
            f_new = pred / "products" / vol / step / f"p{pg:04d}.json"
            f_old = main / vol / step / f"p{pg:04d}.json"
            if not f_new.exists() or not f_old.exists():
                missing.append(key)
                items.append({"id": key, "ok": False, "missing": True,
                              "why": "现跑没产物" if not f_new.exists() else "main 包没这页"})
                continue
            ok = hashlib.sha256(f_new.read_bytes()).hexdigest() == hashlib.sha256(f_old.read_bytes()).hexdigest()
            same += ok
            if not ok:
                changed.append(key)
            items.append({"id": key, "ok": ok})
    n = len(items)
    if not n:
        return BenchResult("layout-dianben-sha", ctx.book, ctx.vols, {}, "same_rate", items=items, status="no_gold",
                           reason="没有殿本金标页")
    m = {"same_rate": round(same / n, 4), "same": same, "changed": len(changed), "changed_list": changed[:50],
         "missing": len(missing), "missing_list": missing[:20]}
    return BenchResult("layout-dianben-sha", ctx.book, ctx.vols, m, "same_rate", items=items, n=n)


register(BenchSpec(
    id="layout-dianben-sha", params=LAYOUT_STEPS, title="殿本 border_detect 产物与 main 包逐字节同（第一步产物变更护栏）",
    steps=("border_detect",), owner="CV1", gold={"siku-zongmu": "layout/items.jsonl"},
    needs=("gold", "config", "code", "raw", "products"), primary="same_rate", run=run_layout, score=score_dianben_sha,
    guards=(Guard("flip_worse", "max", 0),), suites=("layout", "layout-change"),
    args={"pipeline": "管线（缺省 guji_default）", "keep": "排查用：把现跑产物拷到这个目录"}, plan=plan_layout))
