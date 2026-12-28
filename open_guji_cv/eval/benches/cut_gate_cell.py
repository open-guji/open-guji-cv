"""cut-gate-cell：出口闸**格级**检测的检出率、误报率、查准（CV2，2026-12-02，Sheldon 定「gate 的准确率、召回率做 benchmark 和标注集」）。

量什么：`cut_gate` 的两条格级检测——字框外来墨规则（`foreign_ink`：旗 `cell_foreign_ink`／`cell_frame_ink`／`cell_frame_line`，
拦截档 `hold`）和字框质量模型（`cell_quality`：四个头，旗 `cell_quality_low`，拦截档）——在**人判过对错的字框**上报不报。
列级闸（`cut_too_inward`、`cell_tall` 等）看 `cut-gate`（真值＝2d 列全对）。

为什么不重跑切分：标签标的是「这个框切错了／没错」。切分一改，框就变了，旧标签对不上（cut-errors 的教训）。所以金标把标注时
那一页的切分结果一起冻住（各列各格的框、格距、折线、人钉标记），bench 拿原图＋冻结的切分结果直接调 `cut_gate.foreign_flags`／
`quality_flags`（生产的函数，不另写一套）。切分怎么改，这份数都只反映检测本身。

金标：dataset `char-segmentation/cut-gate-cells/<短名>/`：
- `bench.json`：`{"vols": {册: {"pages": […]}}}`；
- `pages/<册>.jsonl`：一行一页 `{"vol", "page", "page_sha256", "img_wh", "columns": [{"col", "period", "manual_cells"?,
  "cells": [{"slot", "sub", "bbox_page"（产物坐标，右上原点）, "manual"?, "bbox_col"／"x0"／"seam_top"／"seam_bottom"（有折线的格，
  折线同产物落盘写法：游程 `{"n", "runs"}`）}]}]}`；
- `labels.jsonl`：一行一格 `{"key", "vol", "page", "col", "slot", "sub", "box", "label": "bad"|"ok", "tier", "split", "kinds"?}`。
  `tier`：`human`＝人在审阅页上逐格点的；`pin`＝人钉列去钉重切、对人钉框逐格比墨量得到的（真值来自人定的框）。
  `split`：`eval` 进主指标；`train`＝字框质量模型训练时见过这些册，只在 `by_split` 里另报（规则旗没有训练，两份都可看）。

逐格判：`flag`＝规则旗或模型旗任一条报了；`hold`＝拦截档。`ok`＝坏格被旗 或 好格没被旗（翻转清单按它）。
「像单字」的坏格（`kinds` 带 `char_like`：并或劈之后只看框内像一个写得正常的字，如「一止」像「正」）图上看不出错，靠字层兜底
（CV0 2026-12-03 定）：`by_kind.char_like` 单列，另报不含这类的 `recall_visible`（`visible`：坏格数、报对数）；主指标仍数全部坏格。
这一类要人逐格看图标，金标 `bench.json` 的 `char_like` 记着这本书看过没有（`char_like_reviewed`，没看过的书没有这一类不等于 0）。
主指标 `recall`＝评测份坏格里被旗的比例；同时报 `false_alarm`（好格被旗的比例）、`precision`（被旗的格里坏格的比例，
注意它跟着样本里坏格的占比走：human 是难例挖掘、pin 是人钉列里的全部格，都不是整册随机样本）。

参数：按这册书的真实配置（`ctx.real_params("cut_gate", 册)`）；A/B 用 `--params '{"cut_gate": {"seam_mask": true}}'`、
`{"cut_gate": {"cell_quality": "cellq_v1"}}` 等。原图缺页或页图 sha 与冻结时不同的页记 `missing`，不计分。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace as NS

from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register

SHARD = "char-segmentation/cut-gate-cells"
GOLD = {"988g3f0wsu": f"{SHARD}/shiji", "995ejelvk0": f"{SHARD}/qtw", "99k3i35yww": f"{SHARD}/maijing",
        # 2026-12-05 补：汉书（文渊阁组，与史記同组汇总看）、朱楓林集、殿本
        "988g89tszv": f"{SHARD}/hanshu", "98y6h42f41": f"{SHARD}/mbj", "96mid1ogzk": f"{SHARD}/dianben"}
#: 「并或劈后像单字」的坏格（labels 的 kinds）：图上看不出错，不算格级检测的漏检，另报
CHAR_LIKE = "char_like"
RULE_FLAGS = ("cell_foreign_ink", "cell_frame_ink", "cell_frame_line", "cell_nonchar_ink", "cell_side_clip")
HEADS = ("foreign", "trunc", "merge", "split")


def plan(gold: Path, book: str, vols: list) -> dict:
    meta = json.loads((Path(gold) / "bench.json").read_text(encoding="utf-8"))["vols"]
    return {v: [int(p) for p in x["pages"]] for v, x in meta.items() if not vols or v in vols}


def _jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def raw_path(ctx: BenchCtx, vol: str, page: int) -> Path | None:
    """这册这页的原图：书仓里按册 yaml 的 `raw_dir`（缺省 `data_full/<册>`）。找不到返回 None。"""
    rel = f"data_full/{vol}"
    for root in (ctx.res.get("data"), ctx.res.get("ws")):
        vy = Path(root) / "books" / f"{vol}.yaml" if root else None
        if vy is not None and vy.exists():
            import yaml
            rel = (yaml.safe_load(vy.read_text(encoding="utf-8")) or {}).get("raw_dir") or rel
            break
    for root in (ctx.res.get("ws"), ctx.res.get("raw")):
        f = Path(root) / rel / f"{page}.png" if root else None
        if f is not None and f.exists():
            return f
    return None


class _Ctx:
    """给 `foreign_flags`／`quality_flags` 用的最小上下文：一页冻结的字格表＋原图。"""

    def __init__(self, chars, gray):
        self._chars, self._gray = chars, gray

    def product(self, name, page):
        if name != "char_index":
            raise KeyError(name)
        return self._chars

    def raw_page(self, page):
        return self._gray

    def image(self, *a, **k):                        # 列图／字块图没有冻结：`foreign_blob`（影子量）在这里不给分
        raise FileNotFoundError("cut-gate-cell 不冻结列图")


def page_objects(rec: dict):
    """一页冻结记录 → (`char_index` 样子的字格表, `cells` 样子的格表, 格级闸清单)，字段只带检测函数读的那些。"""
    from ...products.kinds.cells import seam_ys
    ccols, rcols, mcols = [], [], []
    for c in rec["columns"]:
        chs, rcs = [], []
        for x in c["cells"]:
            chs.append(NS(cell_type="char", bbox_page=list(x["bbox_page"]), slot=x["slot"], sub=x.get("sub"), id=None,
                          bbox_col=x.get("bbox_col"), patch_key=None))
            rcs.append(NS(slot=x["slot"], sub=x.get("sub"), x0=x.get("x0"), seam_top=seam_ys(x.get("seam_top")),
                          seam_bottom=seam_ys(x.get("seam_bottom")), flags=["manual"] if x.get("manual") else []))
        ccols.append(NS(col=c["col"], chars=chs))
        rcols.append(NS(col=c["col"], period=c.get("period"), flags=["manual_cells"] if c.get("manual_cells") else [], cells=rcs))
        mcols.append(NS(col=c["col"], flags=[], cells_foreign=[], cells_quality=[], quality_sum=0.0, col_score=None))
    return NS(columns=ccols), NS(columns=rcols), NS(columns=mcols)


def score_page(rec: dict, gray, p) -> dict:
    """一页冻结记录＋原图 → `{(列, 格, sub): {"rule", "nb", "out", "hl_rows", "rule_hold", "q", "q_flag", "q_hold"}}`（只有报了的格）。"""
    from ...gates import cut_gate as G
    chars, cells, man = page_objects(rec)
    ctx = _Ctx(chars, gray)
    if G.FOREIGN_INK:
        G.foreign_flags(ctx, rec["page"], man, cells, p)
    rule_hold = {(rc.col, f.slot, f.sub or None) for rc in man.columns for f in rc.cells_foreign if f.hold}
    if p.cell_quality:
        G.quality_flags(ctx, rec["page"], man, cells, p)
    out: dict[tuple, dict] = {}
    for rc in man.columns:
        for f in rc.cells_foreign:
            k = (rc.col, f.slot, f.sub or None)
            hits = [h for h in f.hits if h in RULE_FLAGS]
            if hits or k in rule_hold:
                out.setdefault(k, {}).update(rule=hits, nb=f.nb, out=f.out, hl_rows=f.hl_rows, rule_hold=k in rule_hold)
        for q in rc.cells_quality:
            k = (rc.col, q.slot, q.sub or None)
            s = {h: getattr(q, h) for h in HEADS}
            out.setdefault(k, {}).update(q=s, q_flag=max(s.values()) >= p.quality_flag_min, q_hold=bool(q.hold))
    return out


def gate_cell_run(ctx: BenchCtx) -> Path:
    import cv2

    from ...utils.image_io import imread
    gold = Path(ctx.res["gold"])
    from ..bench import vol_fn
    vf = vol_fn(ctx)
    labels: dict[tuple, list[dict]] = {}
    for l in _jsonl(gold / "labels.jsonl"):
        labels.setdefault((str(l["vol"]), int(l["page"])), []).append(l)
    out = ctx.work / "pred" / "cells.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    params, missing = {}, []
    with out.open("w", encoding="utf-8") as fo:
        for gv, pages in plan(gold, ctx.book, []).items():
            vol = vf(gv)
            if ctx.vols and vol is None:
                continue
            vol = vol or gv
            if vol not in params:
                params[vol] = ctx.real_params("cut_gate", vol)
            p = params[vol]
            recs = {int(r["page"]): r for r in _jsonl(gold / "pages" / f"{gv}.jsonl")}
            for page in pages:
                labs = labels.get((gv, page)) or []
                rec, f = recs.get(page), raw_path(ctx, vol, page)
                why = None
                if rec is None:
                    why = "金标里没有这页的冻结切分"
                elif f is None:
                    why = "缺原图"
                elif hashlib.sha256(f.read_bytes()).hexdigest() != rec["page_sha256"]:
                    why = "页图 sha 与冻结时不同"
                if why:
                    missing.append({"vol": gv, "page": page, "why": why, "cells": len(labs)})
                    for l in labs:
                        fo.write(json.dumps({"id": l["key"], "missing": why}, ensure_ascii=False) + "\n")
                    continue
                got = score_page(rec, imread(str(f), cv2.IMREAD_GRAYSCALE), p)
                for l in labs:
                    g = got.get((int(l["col"]), int(l["slot"]), l.get("sub") or None)) or {}
                    rule, q = g.get("rule") or [], g.get("q")
                    flag = bool(rule) or bool(g.get("q_flag"))
                    hold = bool(g.get("rule_hold")) or bool(g.get("q_hold"))
                    bad = l["label"] == "bad"
                    fo.write(json.dumps({
                        "id": l["key"], "label": l["label"], "tier": l.get("tier"), "split": l.get("split", "eval"),
                        "kinds": l.get("kinds") or [], "rule": rule, "nb": g.get("nb"), "out": g.get("out"),
                        "hl_rows": g.get("hl_rows"), "q": q, "q_flag": bool(g.get("q_flag")), "flag": flag, "hold": hold,
                        "ok": flag if bad else not flag}, ensure_ascii=False) + "\n")
    from ...gates import cut_gate as G
    ctx.env["gate_cell"] = {"model": {v: p.cell_quality or None for v, p in params.items()},
                            "seam_mask": {v: bool(G.SEAM_MASK) for v, p in params.items()},
                            "config": {v: ctx.config_src(v) for v in params}, "missing_pages": missing[:50],
                            "char_like": json.loads((gold / "bench.json").read_text(encoding="utf-8")).get("char_like")}
    return out


def prf(items: list[dict], key: str = "flag") -> dict:
    """一组格 → 坏格数、好格数、报对、报错、检出率、误报率、查准（分母为 0 的给 None）。`key` 可是字段名或取值函数。"""
    get = key if callable(key) else (lambda x: bool(x.get(key)))
    bad = [x for x in items if x["label"] == "bad"]
    ok = [x for x in items if x["label"] == "ok"]
    tp, fp = sum(1 for x in bad if get(x)), sum(1 for x in ok if get(x))
    return {"bad": len(bad), "ok": len(ok), "hit": tp, "false": fp,
            "recall": round(tp / len(bad), 4) if bad else None,
            "false_alarm": round(fp / len(ok), 4) if ok else None,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None}


def gate_cell_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    rows = _jsonl(Path(pred))
    items = [x for x in rows if "missing" not in x]
    ev = [x for x in items if x["split"] == "eval"]
    views = {"flag": "flag", "hold": "hold", "rule": lambda x: bool(x["rule"]), "model": "q_flag"}
    main = prf(ev)
    vis = prf([x for x in ev if CHAR_LIKE not in x["kinds"]])
    m = {"recall": main["recall"], "false_alarm": main["false_alarm"], "precision": main["precision"],
         "bad": main["bad"], "ok": main["ok"], "hit": main["hit"], "false": main["false"],
         "recall_visible": vis["recall"], "visible": {"bad": vis["bad"], "hit": vis["hit"]},
         "char_like_reviewed": bool((ctx.env.get("gate_cell") or {}).get("char_like")),
         "hold": prf(ev, "hold"),
         "by_tier": {t: {n: prf([x for x in ev if x["tier"] == t], k) for n, k in views.items()}
                     for t in sorted({x["tier"] for x in ev if x["tier"]})},
         "by_split": {s: {n: prf([x for x in items if x["split"] == s], k) for n, k in views.items()}
                      for s in sorted({x["split"] for x in items})},
         "by_signal": {n: prf(ev, (lambda x, n=n: n in x["rule"])) for n in RULE_FLAGS},
         "by_kind": {k: prf([x for x in ev if k in x["kinds"]]) for k in sorted({k for x in ev for k in x["kinds"]})},
         "by_head": {h: prf(ev, (lambda x, h=h: bool(x["q"]) and x["q"][h] >= 0.5)) for h in HEADS}
         if any(x.get("q") for x in ev) else None,
         "missing": len(rows) - len(items), "格数": len(rows), **(ctx.env.get("gate_cell") or {})}
    return BenchResult("cut-gate-cell", ctx.book, list(ctx.vols), m, "recall", items=ev, n=len(rows))


register(BenchSpec(
    id="cut-gate-cell", params=("cut_gate",),
    title="2 切字出口闸·格级检测（字框外来墨规则＋字框质量模型）：人判过的字框上的检出率、误报率、查准（冻结切分结果，不重跑切分）",
    steps=("cut_gate",), owner="CV2", gold=GOLD, needs=("gold", "config", "raw", "models"), primary="recall",
    run=gate_cell_run, score=gate_cell_score, mode="run", plan=plan,
    guards=(Guard("flip_worse", "max", 0),), suites=("cut",), item_key="id", item_ok="ok",
    primary_none_ok="评测份里没有坏格时检出率无定义"))
