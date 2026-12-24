"""2e 字格背景污点去噪（`cell_shrink.speck_clean`）的 bench `cut-2e-denoise`（CV2，2026-11-30）。

只拿冻结的字块图跑 `steps.cell_shrink.speck_clean_mask`（去噪的判法本体），不要整页产物，几秒跑完。

金标：dataset `char-segmentation/denoise/items.jsonl`（六书难例，Sheldon 在 glyph_quality 页上逐格看「原块＋红色擦掉的墨」与擦后字块点
干净／切笔／污渍／看不清）。每行：
- `anchor`：原图页号＋页图 sha256＋原图框（`raw_page_px@top-right`），不随切分变；
- `input.file`：按 anchor 从原图裁的字块（char_patch 口径，冻结）；
- `reviewed`：人看的那一版——当时的参数、擦掉的像素（`erased_file`，白底黑点＝擦掉）、`label`；
  `stroke_file`（可选）：`label=cut` 的格里人／看图确认是笔画的那几块，有就只按它判切笔，没有就把整份擦掉的像素都当可能是笔画（偏严）。

逐格判（被测参数擦掉的像素记 M，人看过的擦掉像素记 E）：
- 切笔：`label=cut` 且 M 碰到笔画（`stroke_file`，或没有时的 E）；
- 擦全：`label` 是 clean／stain 且 E ⊆ M（人认可的污点都擦了）；
- 新擦未审：M 里有 E 以外的像素（这一版没人看过，进翻转清单要看图，不自动算对错）。
`ok`＝不切笔 且（`label=clean` 时擦全）且 没有新擦未审。主指标 `擦净率`＝clean 格里擦全且无新擦的比例；护栏 `切笔格`=0、`flip_worse`=0。

参数：`--params '{"cell_shrink": {"speck_clean": {...}}}'`（或直接给 `{"speck_clean": {...}}`）；不给＝按这册书的真实配置（书层＋册层的 `cell_shrink.speck_clean`；书没开就什么都不擦）。
"""
from __future__ import annotations

import json
from pathlib import Path

from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register, gold_rows

SHARD = "char-segmentation/denoise"
BOOKS = ("988g3f0wsu", "96mid1ogzk", "988g89tszv", "995ejelvk0", "98y6h42f41")   # 脉经未收（没有金标行，不登记，报 no_gold）


def _params(ctx: BenchCtx, vol: str | None = None):
    """这册的 `cell_shrink.speck_clean`：按书的真实配置（`ctx.real_params`：Step 默认＜套书缺省＜册配置＜`--params`），
    不在 bench 里写死（CV0 2026-11-30）。书没开就是 None（什么都不擦）。`--params` 可只给 `{"speck_clean": {...}}`。"""
    p = dict(ctx.params or {})
    if "speck_clean" in p and "cell_shrink" not in p:      # 简写 → 标准写法（real_params 按 Step 分层）
        p = {"cell_shrink": {"speck_clean": p.pop("speck_clean")}, **p}
    bad = (set(p) - {"cell_shrink"}) | (set(p.get("cell_shrink") or {}) - {"speck_clean"})
    if bad:
        raise ValueError(f"cut-2e-denoise 只认 cell_shrink.speck_clean，不认 {sorted(bad)}")
    ctx.params = p or None
    return ctx.real_params("cell_shrink", vol).speck_clean


def _rows(ctx: BenchCtx) -> tuple[Path, list[dict]]:
    root = Path(ctx.res.get("dataset") or Path(ctx.res["gold"]).parents[1]) / SHARD
    if not (root / "items.jsonl").is_file():
        root = Path(ctx.res["gold"])
    rows = [json.loads(l) for l in (root / "items.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r.get("book") == ctx.book and r.get("status", "active") == "active"
            and (r.get("reviewed") or {}).get("label") in ("clean", "stain", "cut")]
    if ctx.vols:
        rows = gold_rows(ctx, rows)                         # 册名经 vol_of_gold 归一（殿本 vol01→01 后金标不改写）
    return root, rows


def judge(M, E, label: str, S=None) -> dict:
    """被测擦除 M、人看过的擦除 E、标签、（可选）笔画块 S → 逐格判（都是 bool 数组，同形状）。"""
    stroke = S if S is not None else E
    cut = label == "cut" and bool((M & stroke).any())
    full = label in ("clean", "stain") and bool((E & ~M).sum() == 0)
    new = int((M & ~E).sum())
    ok = (not cut) and (label != "clean" or full) and new == 0
    return {"cut": cut, "full": full, "new_px": new, "ok": ok}


def denoise_run(ctx: BenchCtx) -> Path:
    import cv2
    import numpy as np

    from ...steps.cell_shrink import speck_clean_mask
    from ...utils.image_io import imread
    root, rows = _rows(ctx)
    from ..bench import vol_fn
    vf, by_vol = vol_fn(ctx), {}

    def params_of(r):                                       # 逐册取（册配置可各不相同）；册名经 vol_of_gold 归一
        v = vf(r.get("vol")) or str(r.get("vol"))
        if v not in by_vol:
            by_vol[v] = _params(ctx, v)
        return by_vol[v]
    out = Path(ctx.work) / "denoise.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fo:
        for r in rows:
            g = imread(str(root / r["input"]["file"]), cv2.IMREAD_GRAYSCALE)
            rv = r["reviewed"]
            E = imread(str(root / rv["erased_file"]), cv2.IMREAD_GRAYSCALE) < 128
            S = (imread(str(root / rv["stroke_file"]), cv2.IMREAD_GRAYSCALE) < 128) if rv.get("stroke_file") else None
            p = params_of(r)
            M = speck_clean_mask(g, p) if p is not None else np.zeros(g.shape, bool)
            j = judge(M, E, rv["label"], S)
            fo.write(json.dumps({"id": r["id"], "label": rv["label"], "stratum": r.get("stratum"),
                                 "erased_px": int(M.sum()), "reviewed_px": int(E.sum()), **j}, ensure_ascii=False) + "\n")
    return out


def denoise_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    items = [json.loads(l) for l in Path(pred).read_text(encoding="utf-8").splitlines() if l.strip()]
    clean = [x for x in items if x["label"] == "clean" and x["reviewed_px"]]
    m = {"格数": len(items),
         "擦净率": round(sum(1 for x in clean if x["full"] and not x["new_px"]) / len(clean), 4) if clean else None,
         "切笔格": sum(1 for x in items if x["cut"]),
         "新擦未审格": sum(1 for x in items if x["new_px"]),
         "动的格": sum(1 for x in items if x["erased_px"]),
         "按标签": {k: sum(1 for x in items if x["label"] == k) for k in ("clean", "stain", "cut")}}
    return BenchResult("cut-2e-denoise", ctx.book, list(ctx.vols), m, "擦净率", items=items, n=len(items))


register(BenchSpec(
    id="cut-2e-denoise", params=("cell_shrink.speck_clean", "speck_clean"), title="2e 字格背景污点去噪 speck_clean（冻结字块＋人看过的擦除：擦净率，切笔格为 0）",
    steps=("cell_shrink",), owner="CV2", gold={b: SHARD for b in BOOKS}, needs=("gold", "config"), primary="擦净率",
    run=denoise_run, score=denoise_score, mode="run",
    guards=(Guard("切笔格", "max", 0), Guard("flip_worse", "max", 0)), suites=("cut",), item_key="id", item_ok="ok"))
