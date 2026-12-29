"""表格页两个 bench（设计 `doc/design/表格处理-CV1到4步.md` 第九节，2026-12-27）。

| id | 小步 | 量什么 | 主指标 |
|---|---|---|---|
| `table-grid` | 1b 定横竖线、定单元格（`impl/table/grid`，由 `border_detect_gate.table_grid` 带出） | 漏线、多线、格框 IoU、行列号 | `lines_ok_rate`＝横竖线不漏不多的页比例 |
| `table-cut` | 2d 单元格内切字（`impl/table/table_cut`，由 `table_chars` 带出） | 短行字数、格内空行、字框、多余框 | `cell_lines_ok`＝喂**标准格框**时，各短行（含空行）字数全对的格比例 |

金标 dataset `table/<书id>/items.jsonl`（书文转出，与维基文库逐格对过，没核上的格标 `skip` 不计分）。指标口径在 `eval/table_metrics.py`。

- 金标页都是人点名的表格页，这里直接当「已点名」跑，**不看册配置里 `table_grid`、`table_chars` 开没开**：量的是算法，
  不是开关。点名横线跨带降级的页（`table_grid_cross_band_pages`）照册配置来。
- `table-cut` 跑两遍：标准格框（只量切字）、实际线检的格框（两步连着，指标带 `e2e_` 前缀）。
- 金标分两组：`tune` 调参页、`test` 验收页。缺省两组都跑，主指标算全部，另报 `test_` 前缀的主指标；`--arg split=test` 只跑一组。
  `--arg judge=` 换判官模型，写空的走旧法（先定短行再切字）；`--arg reader=` 换小字形库，写空的切完不认字。
- 半文半表页只比表框以内；正文列不归这里管。
- 原图与金标不是同一张（`input.image_sha256` 不同）时照跑，但在 `img_mismatch` 报页数、在 `reason` 写明：
  尺寸不同的先按页宽比例换到金标画布。
- 认字（`table-read`）没登记：要字形库和模型，等第 3 期接上识字再加，指标函数 `table_metrics.read_page` 已备好。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ...steps.table_chars import JUDGE, READER
from .. import table_metrics as tm
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register, vol_fn
from .cut_gate_cell import raw_path
from .layout import _items, _plan, vol_of

GOLD = {b: f"table/{b}/items.jsonl" for b in ("988g3f0wsu", "988g89tszv")}
ARMS = {"gold": "", "auto": "e2e_"}               # 哪种格框 → 指标前缀


def plan_table(gold: Path, book: str, vols: list) -> dict:
    return _plan(gold, book, vols)


def _gray(path: Path):
    import numpy as np

    from ...utils.image_io import imread
    a = np.asarray(imread(str(path)))
    return a if a.ndim == 2 else a.mean(axis=2).astype(np.uint8)


def _cross_pages(ctx: BenchCtx, vol: str) -> set[int]:
    from ...gates.border_detect_gate import _expand_pages
    try:
        kv = ctx.real_kv("border_detect_gate", vol)
    except (AttributeError, FileNotFoundError, KeyError):
        return set()
    return set(_expand_pages(kv.get("table_grid_cross_band_pages") or []))


def split_of(it: dict) -> str:
    """tune＝调参页，test＝验收页（只用来报分，不看着它改规则）。早先四页没写，都是调参页。"""
    return it.get("split") or "tune"


def predict(gray, it: dict, cross_band: bool = False, cut: bool = True, judge: str = JUDGE, reader: str = READER) -> dict:
    """一页现跑：线检、切字两遍，都换成 `table_metrics` 的写法。"""
    from ...gates.border_detect_gate import _table_grid_of
    from ...impl.table.table_cut import TableCutParams, cut_table_page
    p = TableCutParams(judge=judge, reader=reader if judge else "")
    W, gw = gray.shape[1], it["input"]["width"]
    k, exp = gw / W, it["expected"]
    flags: list[str] = []
    tg = _table_grid_of(gray, flags, cross_band)
    out = {"flags": flags, "tables": {}}
    for t in exp["tables"]:
        tab, box = t["tab"], t["box"]
        o = out["tables"][str(tab)] = {"grid": tm.pred_grid(tg, box, W, k)}
        if cut:
            sub = {"cells": [c for c in exp["cells"] if c["tab"] == tab]}
            o["gold"] = tm.pred_cells(cut_table_page(gray, tm.gold_grid(sub, W, 1 / k), p), W, k)
            o["auto"] = tm.pred_cells(cut_table_page(gray, tg, p), W, k, box) if tg else []
    return out


def _want(ctx: BenchCtx):
    """本次要跑的金标页（`--arg split=tune|test`，缺省都跑）。"""
    sp = ctx.args.get("split")
    return [it for it in _items(ctx.res["gold"], ctx.book, ctx.vols, vmap=vol_fn(ctx)) if sp in (None, "", split_of(it))]


def _run(ctx: BenchCtx, cut: bool) -> Path:
    pred = ctx.work / "pred"
    pred.mkdir(parents=True, exist_ok=True)
    cross: dict[str, set] = {}
    for it in _want(ctx):
        vol, page = vol_of(it["anchor"]["book"]), int(it["anchor"]["page"])
        img = raw_path(ctx, vol, page)
        if img is None:
            continue                                                    # 打分时记 missing
        if vol not in cross:
            cross[vol] = _cross_pages(ctx, vol)
        o = predict(_gray(img), it, page in cross[vol], cut, ctx.args.get("judge", JUDGE), ctx.args.get("reader", READER))
        o["sha_ok"] = hashlib.sha256(Path(img).read_bytes()).hexdigest() == it["input"].get("image_sha256")
        (pred / f"{vol}-{page:04d}.json").write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
    return pred


def run_grid(ctx: BenchCtx) -> Path:
    return _run(ctx, cut=False)


def run_cut(ctx: BenchCtx) -> Path:
    return _run(ctx, cut=True)


def _pages(ctx: BenchCtx, pred: Path):
    """逐页给 `(键, 金标 expected 只留这一块, 块号, 预测或 None, 图对不对, 调参页还是验收页)`。"""
    for it in _want(ctx):
        vol, page = vol_of(it["anchor"]["book"]), int(it["anchor"]["page"])
        f = pred / f"{vol}-{page:04d}.json"
        o = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        for t in it["expected"]["tables"]:
            tab = t["tab"]
            exp = {"tables": [t], "cells": [c for c in it["expected"]["cells"] if c["tab"] == tab]}
            key = f"{vol}:{page}" + (f":{tab}" if len(it["expected"]["tables"]) > 1 else "")
            yield key, exp, tab, (o["tables"][str(tab)] if o else None), bool(o and o["sha_ok"]), split_of(it)


def _finish(ctx, bench: str, primary: str, m: dict, items: list, n_pages: int, missing: list, mism: list) -> BenchResult:
    m.update({"pages": n_pages, "missing_rate": tm.ratio(len(missing), n_pages) or 0.0, "missing_list": missing[:20],
              "img_mismatch": len(mism)})
    why = "金标由书文转出、与维基文库逐格对过，没核上的格不计分；调参页是改算法时看过的，好坏看验收页（test_ 前缀）"
    if mism:
        why += f"；{len(mism)} 页的图不是金标那张（指纹不同），已按页宽换算：{'、'.join(mism[:10])}"
    return BenchResult(bench, ctx.book, ctx.vols, m, primary, items=items, n=len(items), reason=why)


def score_grid(ctx: BenchCtx, pred: Path) -> BenchResult:
    pages, items, missing, mism = [], [], [], []
    for key, exp, tab, o, same, sp in _pages(ctx, pred):
        if o is None:                                                   # 缺页按全漏算，另记缺样本率
            missing.append(key)
        elif not same:
            mism.append(key)
        r = tm.grid_page(exp, o["grid"] if o else {"v": [], "strips": []}, tab)
        pages.append((sp, r))
        items.append({"id": key, "ok": r["ok"], **({"missing": True} if o is None else {}),
                      **{k: r[k] for k in ("v_gold", "v_hit", "v_miss", "v_extra", "h_gold", "h_hit", "h_miss", "h_extra")}})
    m = tm.grid_total([r for _, r in pages])
    test = [r for sp, r in pages if sp == "test"]
    if test:
        m["test_lines_ok_rate"] = tm.grid_total(test)["lines_ok_rate"]
    return _finish(ctx, "table-grid", "lines_ok_rate", m, items, len(pages), missing, mism)


def score_cut(ctx: BenchCtx, pred: Path) -> BenchResult:
    arms: dict[str, list] = {a: [] for a in ARMS}
    items, missing, mism = [], [], []
    n = 0
    for key, exp, _tab, o, same, sp in _pages(ctx, pred):
        n += 1
        if o is None:
            missing.append(key)
        elif not same:
            mism.append(key)
        r = {a: tm.cut_page(exp, o[a] if o else []) for a in ARMS}
        for a in ARMS:
            arms[a].append((sp, r[a]))
        for g, e in zip(r["gold"]["cells"], r["auto"]["cells"], strict=True):
            if g["want"]:
                items.append({"id": f"{key}:{g['at'][0]}.{g['at'][1]}", "ok": g["ok"], "e2e_ok": e["ok"], "head": g["head"],
                              "want": g["want"], "got": g["got"], **({"missing": True} if o is None else {})})
    m = {pre + k: v for a, pre in ARMS.items() for k, v in tm.cut_total([r for _, r in arms[a]]).items()
         if not (pre and k in ("text_cells", "text_cells_body", "blank_gold", "empty_cells", "chars_gold"))}
    for a, pre in ARMS.items():
        test = [r for sp, r in arms[a] if sp == "test"]
        if test:
            t = tm.cut_total(test)
            m.update({f"test_{pre}{k}": t[k] for k in ("cell_lines_ok", "cell_read_ok", "cell_boxes_ok")})
    return _finish(ctx, "table-cut", "cell_lines_ok", m, items, n, missing, mism)


_COMMON = dict(owner="CV1、CV2（12-27 起草，待认领）", gold=GOLD, needs=("gold", "config", "code", "raw"), primary_dir="min",
               guards=(Guard("flip_worse", "max", 0),), suites=("table",), plan=plan_table)

register(BenchSpec(id="table-grid", title="1b 表格页横竖线与单元格", steps=("border_detect_gate",),
                   primary="lines_ok_rate", run=run_grid, score=score_grid, **_COMMON))
register(BenchSpec(id="table-cut", title="2d 表格单元格内切字（短行、空行、字框）", steps=("table_chars",),
                   primary="cell_lines_ok", run=run_cut, score=score_cut, **_COMMON))
