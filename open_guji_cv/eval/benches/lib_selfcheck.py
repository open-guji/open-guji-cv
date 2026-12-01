"""lib-selfcheck：字形库自检算法的注入集 benchmark（CV3，2026-11-30；离线模块 `3-lib-selfcheck`）。

往本书字形库注入四类已知错（`clustering/lib_selfcheck.py::inject`），量各检测算法在「送审数＝注入数」时查出多少。
不用金标（`nogold`），不写库。资源：`glyph_lib`（框架备好的本书字形库，或 `--arg db=`）、`models`、`torch`。
参数：`det`（主指标取哪个算法，缺省 pair，没字体模板时 combo）、`seeds`（缺省 0,1，逐粒注入取平均）、`rate`（每类注入比例，缺省 0.004）、
`refs`（跨书库参照：别的书 glyph.db，逗号分开）、`font=0` 不用字体模板、`cache`（向量缓存目录，缺省工作目录）。
指标：`recall`（主算法）、`recall_<算法>`、`by_type`／`by_count`（主算法，按错类／按本字例数）、`spread`（种子间极差）。
"""
from __future__ import annotations

import json
from pathlib import Path

from ..bench import BenchCtx, BenchResult, BenchSpec, register, skipped
from .read import _glyph_db

ID = "lib-selfcheck"


def _embedder():
    from ...clustering.cnn_candidates import shared
    return shared().embed


def _font():
    from ...clustering.emb_pack import load_current
    p = load_current(download=False)
    return p.mat, p.index


def run(ctx: BenchCtx) -> Path:
    from ...clustering import lib_selfcheck as L
    out = ctx.work / "result.json"
    db = _glyph_db(ctx)
    if not db:
        out.write_text(json.dumps({"skip": "没有本书字形库（要 glyph_lib，或 --arg db=<glyph.db>）"}, ensure_ascii=False), encoding="utf-8")
        return out
    cache = Path(ctx.args.get("cache") or ctx.work / "emb")
    embed = _embedder()
    lib = L.load_lib(db, embed, cache)
    refs = [L.load_lib(p, embed, cache) for p in (ctx.args.get("refs") or "").split(",") if p]
    font = _font() if ctx.args.get("font", "1") != "0" else None
    part = L.partners()
    seeds = [int(s) for s in (ctx.args.get("seeds") or "0,1").split(",")]
    rate = float(ctx.args.get("rate") or 0.004)
    adj = _adjudicated(ctx, lib, db, font, refs, part)
    runs = []
    for sd in seeds:
        inj = L.inject(lib, sd, rate, part, embed)
        ft = L.features(inj.lib, font, refs, partner=part)
        dets = {}
        for name in L.available(ft):
            r = L.score_injection(inj, L.DETECTORS[name][0](ft))
            hit = r.pop("hit")
            r["items"] = [{"id": f"{sd}:{inj.items[i]['type']}:{lib.ids[i]}", "ok": hit[i], **inj.items[i],
                           "n_true": inj.n_true[i], "suggest": ft.suggest[i]} for i in sorted(inj.items)]
            dets[name] = r
        runs.append({"seed": sd, "injected": len(inj.items), "dets": dets})
    out.write_text(json.dumps({"db": str(db), "n": len(lib), "refs": [len(r) for r in refs], "font": font is not None,
                               "rate": rate, "adjudicated": adj, "runs": runs}, ensure_ascii=False), encoding="utf-8")
    return out


#: 书 id → dataset 目录名（殿本真 id 是 96mid1ogzk，dataset 里沿用旧名）
DATASET_WS = {"96mid1ogzk": "siku-zongmu"}


def _adjudicated(ctx: BenchCtx, lib, db, font, refs, part) -> dict | None:
    """已裁集（dataset `lib-selfcheck/<书>/adjudicated.tsv`，或 `--arg adj=<tsv>`）在没注入的原库上的查全；没有就 None。"""
    from ...clustering import lib_selfcheck as L
    f = ctx.args.get("adj")
    if not f and ctx.res.get("dataset"):
        f = Path(ctx.res["dataset"]) / "lib-selfcheck" / DATASET_WS.get(ctx.book, ctx.book) / "adjudicated.tsv"
    if not f or not Path(f).is_file():
        return None
    rows = L.read_adjudicated(f)
    ft = L.features(lib, font, refs, partner=part)
    shas = L.png_shas(db)
    return {name: L.score_adjudicated(lib, shas, L.DETECTORS[name][0](ft), rows) for name in L.available(ft)}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    d = json.loads(pred.read_text(encoding="utf-8"))
    if d.get("skip"):
        return skipped(SPEC, ctx, d["skip"])
    names = list(d["runs"][0]["dets"])
    det = ctx.args.get("det") or next(n for n in ("pair", "combo", *names) if n in names)
    if det not in names:
        raise ValueError(f"det 只有 {names}")
    rs = [r["dets"] for r in d["runs"]]
    main = [x[det] for x in rs]
    metrics = {"det": det, "recall": _mean([m["recall"] for m in main]),
               "spread": round(max(m["recall"] for m in main) - min(m["recall"] for m in main), 4),
               "lib_n": d["n"], "injected": d["runs"][0]["injected"], "seeds": [r["seed"] for r in d["runs"]],
               "refs": d["refs"], "font": d["font"],
               "by_type": {t: _mean([m["by_type"].get(t, {}).get("recall") for m in main]) for t in main[0]["by_type"]},
               "by_count": {b: _mean([m["by_count"][b]["recall"] for m in main]) for b in main[0]["by_count"]},
               "at_budget": {b: _mean([m["at_budget"][b] for m in main]) for b in main[0]["at_budget"]},
               **{f"recall_{n}": _mean([x[n]["recall"] for x in rs]) for n in names}}
    adj = (d.get("adjudicated") or {}).get(det)
    if adj:
        metrics["adjudicated"] = {"det": det, **adj}
        metrics["adj_recall_20"] = adj.get("recall@20")
    items = [{k: v for k, v in it.items()} for m in main for it in m["items"]]
    return BenchResult(ID, ctx.book, ctx.vols, metrics, "recall", items=items, n=len(items))


SPEC = BenchSpec(
    id=ID, title="字形库自检：注入四类已知错（邻格换标、形近字、异体码、半字图），送审数＝注入数时查出的比例",
    steps=("glyph_match",), owner="CV3", gold={}, needs=("glyph_lib", "models", "torch"), primary="recall",
    run=run, score=score, mode="run", cost="heavy", nogold=True, suites=("lib",), max_missing=None,
    args={"det": "主指标取哪个检测算法（loo／vote／font／combo／pair，缺省 pair，没字体模板时 combo）", "seeds": "注入种子，逗号分开（缺省 0,1）",
          "rate": "每类注入比例（缺省 0.004）", "refs": "跨书库参照：别的书的 glyph.db，逗号分开",
          "adj": "已裁集 tsv（缺省读 dataset lib-selfcheck/<书>/adjudicated.tsv）", "font": "0＝不用字体模板", "db": "字形库路径（缺省框架备好的本书库）", "cache": "向量缓存目录"})
register(SPEC)
