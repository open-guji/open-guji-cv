"""第一步原先走老评测器的四个 bench 接成原生（CV1，2026-11-28，P2）。

| id | 小步 | 量什么 | 金标（dataset） | 输入 |
|---|---|---|---|---|
| `page-type` | 1a 页型闸门 | 该切却跳过（lost）必须 0；策略准确率；跳过召回 | `page-type/expected.json`（460 页，殿本） | 原图，现跑 `classify_page_type` |
| `bottom-border` | 1b 下版框位置 | 单侧口径（宁下勿上，≤30px 过）；对称两端点误差。**金标口径（2026-11-29，CV0 确认）：内框细线；无细线落粗框条上沿白缝**（与 `pull_inner_line` 一致），金标 11-29 已按此重配（`scripts/regold_bottom_border.py`） | `border-detection/bottom-offset/frozen_current.jsonl`（187 页，冻结绝对坐标，殿本） | 原图，现跑 `find_horizontal_border` |
| `unsupported-layout` | 1a/2 版式未支持闸 | 正文页被判「版式未支持」必须 0 | 同 page-type | 第二步 `row_segment` 产物 `cells`（read） |
| `page-geometry` | 1b 版面几何 | 界行落进列带、列带内界行偏差 | `page-geometry/samples`（39 页，殿本） | 第二步 `column_warp` 产物 `column_windows`（read） |

都只有殿本金标。前两个只要原图、不要产物，单书几十秒；后两个读第二步产物，要有产物包（`needs` 含 products）。
金标册别名即殿本真册号（`vol01`…），页是字符串或整数。老脚本留着当对照（`scripts/eval_pagetype.py`、`scripts/eval_geometry.py`、
`research/scripts_oneoff/eval_bottom_offset_*.py`、`eval_unsupported_layout.py`）。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from ..bench import LAYOUT_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register, vol_fn

BOOK = "siku-zongmu"
INK_THRESHOLD = 128
NEW_BOOKS = ("988g3f0wsu", "995ejelvk0", "99k3i35yww", "988g89tszv")   # 史記、全唐文、脈經、汉书：金标 page-type/items.jsonl
ONESIDE_TOL = 30.0          # 下版框单侧容差（用户 2026-09-13 定）
REG_SLACK = 10.0            # 旧金标逐页配准到现行图的误差余量（配准后端点误差中位约 6px）


@contextlib.contextmanager
def _ws(ctx: BenchCtx):
    old = os.environ.get("GUJI_WORKSPACE")
    os.environ["GUJI_WORKSPACE"] = str(ctx.res["ws"])
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("GUJI_WORKSPACE", None)
        else:
            os.environ["GUJI_WORKSPACE"] = old


def _pagemap(gold: Path) -> dict:
    """页型金标用换图源前的页号；同目录 `pagemap_old_to_new.json` 给出旧页号→现行页表页号（取自格级对照表）。
    旧页在现行图里没有的（封面、书签等）不在表里，直接略去。"""
    f = Path(gold).parent / "pagemap_old_to_new.json"
    return json.loads(f.read_text(encoding="utf-8")).get("map", {}) if f.exists() else {}


def _gold_pt(gold: Path, vols=None, vmap=None) -> list[dict]:
    """页型金标（页号已换成现行页号；没有对照表时原样返回，由 manager 取图时按页表报缺）。
    `vmap`（`BenchCtx.vol_of_gold`）给了就按它认册、册名换成 ctx.vols 的写法；不给按 `vols` 字面过滤（plan 用）。"""
    g = json.loads(Path(gold).read_text(encoding="utf-8"))
    mp = _pagemap(gold)
    out = []
    for x in g:
        b = x["book"]
        if vmap is not None:
            nb = vmap(b)
            if nb is None:
                continue
        elif vols and b not in vols:
            continue
        else:
            nb = b
        if mp:
            n = mp.get(b, {}).get(str(x["page"]))          # 对照表按金标册名写
            if n is None:
                continue
            x = dict(x, page=str(n), old_page=x["page"])
        if nb != b:
            x = dict(x, book=nb)
        out.append(x)
    return out


def _gold_jsonl(gold: Path, vols=None, vmap=None) -> list[dict]:
    out = [json.loads(l) for l in Path(gold).read_text(encoding="utf-8").splitlines() if l.strip()]
    if vmap is not None:
        return [x if vmap(x["book"]) == x["book"] else dict(x, book=vmap(x["book"])) for x in out if vmap(x["book"]) is not None]
    return [x for x in out if (not vols or x["book"] in vols)]


def _plan_of(rows: list[dict]) -> dict:
    out: dict[str, set] = {}
    for r in rows:
        out.setdefault(r["book"], set()).add(int(r["page"]))
    return {v: sorted(p) for v, p in out.items()}


def _gold_pt_items(gold: Path, book: str, vols=None, vmap=None) -> list[dict]:
    """非殿本页型金标（`page-type/items.jsonl`，dataset #164 起）：册别名→真册号，按书取；带原图 sha256 的行留着 sha 备核。"""
    from .layout import PREFIX, vol_of
    pre = PREFIX.get(book)
    out = []
    for l in Path(gold).read_text(encoding="utf-8").splitlines():
        if not l.strip():
            continue
        it = json.loads(l)
        a = it["anchor"]
        if pre is None or not a["book"].startswith(pre) or it.get("status", "active") != "active":
            continue
        vol = vol_of(a["book"])
        if vmap is not None:
            vol = vmap(vol)
            if vol is None:
                continue
        elif vols and vol not in vols:
            continue
        out.append({"book": vol, "page": str(a["page"]), "page_type": it["expected"]["page_type"],
                    "label_origin": it.get("label_origin", "human"), "note": (it.get("input") or {}).get("note"),
                    "sha256": a.get("sha256"), "human_type": it["expected"].get("human_type")})
    return out


def _gold_pt_any(gold: Path, book: str, vols=None, vmap=None) -> list[dict]:
    if Path(gold).suffix == ".json":                 # 旧格式 expected.json 只有殿本金标
        return _gold_pt(gold, vols, vmap) if book == BOOK else []
    return _gold_pt_items(gold, book, vols, vmap)


def plan_pt(gold, book, vols):
    return _plan_of(_gold_pt_any(gold, book, vols))


def plan_bb(gold, book, vols):
    return _plan_of(_gold_jsonl(gold, vols)) if book == BOOK else {}


def plan_geo(gold, book, vols):
    if book != BOOK:
        return {}
    rows = []
    for f in sorted(Path(gold).glob("samples_current/*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if not vols or d["book"] in vols:
            rows.append({"book": d["book"], "page": d["page"]})
    return _plan_of(rows)


def _no_run(ctx: BenchCtx) -> Path:
    return ctx.work                      # 都是读原图或产物直接量，没有要先跑的


def _fail(bid: str, ctx: BenchCtx, why: str) -> BenchResult:
    return BenchResult(bid, ctx.book, ctx.vols, {}, "", status="failed", reason=why)


def _no_rows(bid: str, ctx: BenchCtx) -> BenchResult:
    """金标里一行点名册都没取到（不是缺图）：报 no_gold。manager 护栏对「有金标却没跑成」照样按不过算，不会悄悄放过。"""
    return BenchResult(bid, ctx.book, ctx.vols, {}, "", status="no_gold",
                       reason=f"金标里没有册 {list(ctx.vols)} 的行（册名对不上？见 BenchCtx.vol_of_gold）")


# ───────────────────────── page-type ─────────────────────────

def run_pagetype(ctx: BenchCtx) -> Path:
    """殿本：读原图现跑 `classify_page_type`，没有要先跑的；其余书：在书仓里对金标页现跑第一大步（border_detect＋闸，
    正式管线的页型来自闸，不是 `classify_page_type`），产物写进工作目录。"""
    if ctx.book == BOOK:
        return ctx.work
    from .layout import _run_layout
    return _run_layout(ctx, plan_pt(Path(ctx.res["gold"]), ctx.book, ctx.vols))


def _flat_page(p: Path) -> bool:
    """整页近乎纯色、没有字也没有界行（亮度标准差低于出口闸的 `NO_FRAME_FLAT_STD`）＝空白页。"""
    import cv2
    from ...gates.border_detect_gate import _no_frame
    from ...utils.image_io import imread as cv_imread
    g = cv_imread(str(p), cv2.IMREAD_GRAYSCALE)
    return g is not None and _no_frame(g)


def score_pagetype_prod(ctx: BenchCtx, pred: Path) -> BenchResult:
    """非殿本：读现跑的闸产物里的页型／策略，对金标 `items.jsonl`。原图 sha256 与金标不符的页不评（标的不是这张图）。"""
    from .. import layout_bench as lb
    from ...clustering.page_type import PageTypeLabel
    from ...clustering.pagetype_eval import evaluate
    from ...core.book import load_book
    rows = _gold_pt_items(ctx.res["gold"], ctx.book, ctx.vols, vol_fn(ctx))
    if not rows:
        return _no_rows("page-type", ctx)
    gold, got, missing, sha_bad, books, blank_skipped = [], {}, [], [], {}, []
    with _ws(ctx):
        for r in rows:
            g = PageTypeLabel(book=r["book"], page=r["page"], page_type=r["page_type"],
                              label_origin=r["label_origin"], note=r["note"])
            if r["book"] not in books:
                books[r["book"]] = load_book(r["book"])
            if r.get("sha256"):
                p = books[r["book"]].raw_path(int(r["page"]))
                if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != r["sha256"]:
                    sha_bad.append(g.key)
                    continue
            d = lb.pred_doc(pred / "products", r["book"], int(r["page"]))
            if d is None or not d.get("policy"):
                gold.append(g)
                missing.append(g.key)
                continue
            if r.get("human_type") == "blank" and d["policy"] == "skip" and _flat_page(books[r["book"]].raw_path(int(r["page"]))):
                blank_skipped.append(g.key)        # 整页纯白、无界行＝空白页（Sheldon 11-29 口径），闸按无框封里跳过：没有字可丢，不算该切却跳过
                continue
            gold.append(g)
            got[g.key] = (d.get("page_type") or "body", d["policy"])
    if not got:
        return _fail("page-type", ctx, f"金标页都没有闸产物：{missing[:5]}")
    rep = evaluate(gold, got)
    ws, wk = set(rep["wrong_skip"]), set(rep["wrong_keep"])
    items = [{"id": g.key, "ok": g.key in got and g.key not in ws and g.key not in wk, "gold": g.page_type,
              "pred": (got.get(g.key) or (None,))[0]} for g in gold]
    m = {"policy_accuracy": rep["policy_accuracy"], "lost_pages": rep["lost_pages"], "lost_rate": rep["lost_rate"],
         "junk_pages": rep["junk_pages"], "skip_recall": rep["skip_recall"], "pages": rep["n_pages"],
         "pages_no_image": len(missing), "pages_sha_mismatch": len(sha_bad), "blank_skipped": len(blank_skipped),
         # 缺样本率＝(缺闸产物＋原图 sha 对不上)／金标页数（分母是金标行数，不是 n：sha 对不上的页不进 gold／n）。
         # 超 spec.max_missing（缺省 0.05）由 `bench.trust_check` 判 failed（脈經 12-20：金标 32 页只量 2 页仍 ok）。
         # 只覆盖「非殿本读闸产物」这条路；殿本 score_pagetype（nosrc／sha_bad）与下版框 bench 的 pages_no_image 没接。
         "missing_rate": round((len(missing) + len(sha_bad)) / len(rows), 4),
         "wrong_skip": rep["wrong_skip"], "wrong_keep": rep["wrong_keep"]}
    return BenchResult("page-type", ctx.book, ctx.vols, m, "policy_accuracy", items=items, n=len(items))


def score_pagetype(ctx: BenchCtx, pred: Path) -> BenchResult:
    if ctx.book != BOOK:
        return score_pagetype_prod(ctx, pred)
    import cv2
    from ...utils.image_io import imread as cv_imread
    from ...clustering.page_type import PageTypeLabel, classify_page_type
    from ...clustering.pagetype_eval import evaluate
    from ...core.book import load_book
    import dataclasses
    known = {f.name for f in dataclasses.fields(PageTypeLabel)} - {"schema_version"}
    rows = _gold_pt_any(ctx.res["gold"], ctx.book, ctx.vols, vol_fn(ctx))
    if not rows:
        return _no_rows("page-type", ctx)
    sha = {f'{r["book"]}/{r["page"]}': r.get("sha256") for r in rows}
    gold = [PageTypeLabel(**{k: v for k, v in r.items() if k in known}) for r in rows]
    got, books, nosrc, sha_bad = {}, {}, [], []
    with _ws(ctx):
        for g in gold:
            if g.book not in books:
                books[g.book] = load_book(g.book)
            p = books[g.book].raw_path(int(g.page))
            img = cv_imread(str(p), cv2.IMREAD_GRAYSCALE) if p.exists() else None
            if img is None:
                nosrc.append(g.key)
                continue
            if sha.get(g.key) and hashlib.sha256(p.read_bytes()).hexdigest() != sha[g.key]:
                sha_bad.append(g.key)                      # 原图与金标标注时不是同一张：不评，免得拿错图算错
                continue
            got[g.key] = classify_page_type(img)
    if not got:
        return _fail("page-type", ctx, f"金标页都没有原图：{nosrc[:5]}")
    rep = evaluate(gold, got)
    ws, wk = set(rep["wrong_skip"]), set(rep["wrong_keep"])
    items = [{"id": g.key, "ok": g.key in got and g.key not in ws and g.key not in wk,
              "gold": g.page_type, "policy": g.policy} for g in gold if g.policy is not None]
    m = {"policy_accuracy": rep["policy_accuracy"], "lost_pages": rep["lost_pages"], "lost_rate": rep["lost_rate"],
         "junk_pages": rep["junk_pages"], "skip_recall": rep["skip_recall"], "pages": rep["n_pages"],
         "pages_no_image": len(nosrc), "pages_sha_mismatch": len(sha_bad), "wrong_skip": rep["wrong_skip"], "wrong_keep": rep["wrong_keep"]}
    return BenchResult("page-type", ctx.book, ctx.vols, m, "policy_accuracy", items=items, n=len(items))


# ───────────────────────── bottom-border ─────────────────────────

def score_bottom(ctx: BenchCtx, pred: Path) -> BenchResult:
    import cv2
    from ...utils.image_io import imread as cv_imread
    import numpy as np
    from ...core.book import load_book
    from ...seg.lines import find_horizontal_border, find_vertical_lines
    tol = float(ctx.args.get("tol", ONESIDE_TOL))
    slack = float(ctx.args.get("slack", REG_SLACK))     # 旧金标是配准过来的，容 slack px 的配准误差再判「高于金标」
    rescue = str(ctx.args.get("rescue", "1")) not in ("0", "false")
    hard_only = str(ctx.args.get("hard_only", "0")) in ("1", "true")
    rows, items, nosrc, badframe = [], [], [], []
    books: dict = {}
    with _ws(ctx):
        gold_rows = _gold_jsonl(ctx.res["gold"], ctx.vols, vol_fn(ctx))
        if not gold_rows:
            return _no_rows("bottom-border", ctx)
        for it in gold_rows:
            b = books.setdefault(it["book"], load_book(it["book"]))
            if hard_only and it["page"] not in set((getattr(b, "sets", None) or {}).get("bottom_border_hard", [])):
                continue
            p = b.raw_path(it["page"])
            gray = cv_imread(str(p), cv2.IMREAD_GRAYSCALE) if p.exists() else None
            if gray is None:
                nosrc.append(f"{it['book']}:{it['page']}")
                continue
            h, w = gray.shape
            if max(it["y_left_abs"], it["y_right_abs"]) > h:      # 金标线落在图外＝金标帧与现行原图不是一回事
                badframe.append(f"{it['book']}:{it['page']}")
                continue
            mask = (gray < INK_THRESHOLD).astype(np.float64)
            vl = find_vertical_lines(mask, expected_count=b.expected_cols + 1)
            r = find_horizontal_border(mask, "bottom", verticals=vl, book_gap=b.bottom_gap if rescue else None)
            dl = (r.position + r.slope * (0 - w / 2.0)) - it["y_left_abs"]
            dr = (r.position + r.slope * ((w - 1) - w / 2.0)) - it["y_right_abs"]
            worst = min(dl, dr)            # 正＝落在金标下方（安全侧）；负＝落在上方（切字侧）
            rows.append({"key": f"{it['book']}:{it['page']}", "dl": dl, "dr": dr, "worst": worst})
            items.append({"id": f"{it['book']}:{it['page']}", "ok": -slack <= worst <= tol, "worst": round(worst, 1)})
    if len(badframe) > len(rows):
        return _fail("bottom-border", ctx, f"金标帧与现行原图不符：{len(badframe)}/{len(badframe) + len(rows)} 页的金标线落在图外"
                     "（金标冻结在旧分辨率原图上，缺图高；需按现行原图重标或迁移，见 S12）")
    if not rows:
        return _fail("bottom-border", ctx, f"金标页都没有原图：{nosrc[:5]}")
    worst = np.array([r["worst"] for r in rows])
    ok = (worst >= -slack) & (worst <= tol)
    errs = np.abs(np.array([[r["dl"], r["dr"]] for r in rows])).ravel()
    m = {"oneside_ok_rate": round(float(ok.mean()), 4), "above_pages": int((worst < -slack).sum()), "above_pages_strict": int((worst < 0).sum()), "above_pages_30": int((worst < -30).sum()), "slack": slack,
         "too_low_pages": int((worst > tol).sum()),
         "above_depth_max_px": round(float(-worst.min()), 1) if (worst < 0).any() else 0.0, "worst_median_px": round(float(np.median(worst)), 1),
         "endpoint_err_mean_px": round(float(errs.mean()), 1), "endpoint_err_p90_px": round(float(np.percentile(errs, 90)), 1),
         "endpoint_gt20px": int((errs > 20).sum()), "pages": len(rows), "pages_no_image": len(nosrc), "pages_bad_frame": len(badframe), "tol": tol,
         "worst_keys": [r["key"] for r in sorted(rows, key=lambda r: r["worst"])[:10]]}
    return BenchResult("bottom-border", ctx.book, ctx.vols, m, "oneside_ok_rate", items=items, n=len(items))


# ───────────────────────── unsupported-layout ─────────────────────────

def score_unsupported(ctx: BenchCtx, pred: Path) -> BenchResult:
    from ...clustering.page_type import unsupported_layout_columns
    from ...core.spec import page_key
    from ...products.store import ProductStore
    import open_guji_cv.steps  # noqa: F401  注册产物种类
    store = ProductStore(Path(ctx.res["products"]))
    by_type: dict[str, Counter] = {}
    misfires, missed, items = [], [], []
    gold_rows = _gold_pt(ctx.res["gold"], ctx.vols, vol_fn(ctx))
    if not gold_rows:
        return _no_rows("unsupported-layout", ctx)
    for g in gold_rows:
        book, pg, pt = g["book"], int(g["page"]), g["page_type"]
        cells = store.read(book, "row_segment", page_key(pg), "cells")
        c = by_type.setdefault(pt, Counter())
        if cells is None:
            c["无产物"] += 1
            continue
        cols = [x.model_dump() for x in cells.columns]
        n_uns = unsupported_layout_columns(cols)
        n_ok = sum(1 for x in cols if x["ok"])
        flagged = bool(cols) and n_ok == 0 and n_uns == len(cols)
        c["判版式未支持" if flagged else "未判"] += 1
        bad = flagged and pt == "body"
        if bad:
            misfires.append(f"{book}:{pg}")
        if not flagged and pt in ("roster", "toc") and n_uns:
            missed.append(f"{book}:{pg}")
        items.append({"id": f"{book}:{pg}", "ok": not bad, "gold": pt, "flagged": flagged})
    n = len(items)
    if not n:
        return _fail("unsupported-layout", ctx, "金标页都没有 row_segment 产物（要有产物包）")
    flagged_all = sum(c["判版式未支持"] for c in by_type.values())
    m = {"body_misfire": len(misfires), "flagged_pages": flagged_all, "missed_roster_toc": len(missed),
         "pages": n, "pages_no_product": sum(c["无产物"] for c in by_type.values()),
         "misfire_keys": misfires[:20], "by_type": {k: dict(v) for k, v in by_type.items()}}
    return BenchResult("unsupported-layout", ctx.book, ctx.vols, m, "body_misfire", items=items, n=n)


# ───────────────────────── page-geometry ─────────────────────────

def score_geometry(ctx: BenchCtx, pred: Path) -> BenchResult:
    import cv2
    from ...utils.image_io import imread as cv_imread
    from ...clustering.geometry_eval import _column_interval_fn, evaluate_v2
    from ...clustering.page_geometry import PageGeometry
    from ...core.book import load_book
    from ...core.spec import page_key
    from ...products.store import ProductStore
    from ...steps._warpmap import ColumnMapper
    import dataclasses
    import open_guji_cv.steps  # noqa: F401
    store = ProductStore(Path(ctx.res["products"]))
    pairs, skipped = [], []
    with _ws(ctx):
        for f in sorted(Path(ctx.res["gold"]).glob("samples_current/*.json")):
            g = PageGeometry.load(f)
            nb = vol_fn(ctx)(g.book)
            if nb is None:
                continue
            if nb != g.book:
                g = dataclasses.replace(g, book=nb)
            if g.coordinate_frame != "raw_page_px@top-left":
                skipped.append(f"{g.book}:{g.page} 金标不在原图帧")
                continue
            wins = store.read(g.book, "column_warp", page_key(int(g.page)), "column_windows")
            if wins is None:
                skipped.append(f"{g.book}:{g.page} 缺 column_windows")
                continue
            p = load_book(g.book).raw_path(int(g.page))
            gray = cv_imread(str(p), cv2.IMREAD_GRAYSCALE) if p.exists() else None
            if gray is None:
                skipped.append(f"{g.book}:{g.page} 原图缺失")
                continue
            if gray.shape[1] != g.image_size["width"] or gray.shape[0] != g.image_size["height"]:
                skipped.append(f"{g.book}:{g.page} 原图尺寸与金标不符")
                continue
            # 刻本链五小步拆分（11-25）后字带在 2b `column_bands`，column_windows 里 band 是空的
            bands = store.read(g.book, "column_band", page_key(int(g.page)), "column_bands")
            band_of = {c.col: c.band for c in wins.columns if c.band is not None}
            if bands is not None:
                band_of.update({b.col: b.band for b in bands.columns})
            if any(c.col not in band_of for c in wins.columns):
                skipped.append(f"{g.book}:{g.page} 缺 column_bands")
                continue
            fns = [_column_interval_fn(ColumnMapper(wins.page_size[0], c.left_line.to_vline(), c.right_line.to_vline(),
                                                    c.top_y, c.bottom_y), band_of[c.col], wins.page_size[0])
                   for c in wins.columns]
            pairs.append((g, fns, gray))
    if not pairs:
        return _fail("page-geometry", ctx, f"0 页可评（产物／原图缺）：{skipped[:5]}")
    rep = evaluate_v2(pairs)
    o = rep["overall"]
    m = {k: v for k, v in o.items() if isinstance(v, (int, float))}
    m["clean_rate"] = round(o["pages_clean"] / o["n_pages"], 4) if o.get("n_pages") else None
    m["pages_skipped"] = len(skipped)
    items = [{"id": f"{g.book}:{g.page}", "ok": r["n_in_col"] == 0}
             for (g, _, _), r in zip(pairs, rep["pages"])]
    primary = "clean_rate"
    return BenchResult("page-geometry", ctx.book, ctx.vols, m, primary, items=items, n=len(items),
                       reason="；".join(skipped[:5]))


_ONLY = lambda path: {BOOK: path}                                    # noqa: E731

register(BenchSpec(
    id="page-type", params=LAYOUT_STEPS, title="1a 页型闸门（该切却跳过必须 0）", steps=("page_survey",),
    owner="CV1", gold={**_ONLY("page-type/expected.json"), **{ws: "page-type/items.jsonl" for ws in NEW_BOOKS}},
    needs=("gold", "config", "code", "raw"), primary="policy_accuracy", run=run_pagetype, score=score_pagetype,
    guards=(Guard("lost_pages", "max", 0), Guard("flip_worse", "max", 0)), suites=("layout", "layout-change"), plan=plan_pt,
    # 殿本 vol01/59、vol07/89：裸分类器丢、管线出口闸 grid_overrides_skip 救回，金标没错（CV1 11-30，CV0 定基线 2）
    guard_overrides={BOOK: {"lost_pages": 2}}))

register(BenchSpec(
    id="bottom-border", title="1b 下版框位置（单侧口径，宁下勿上）", steps=("border_detect",),
    owner="CV1", gold=_ONLY("border-detection/bottom-offset/frozen_current.jsonl"), needs=("gold", "config", "raw"),
    primary="oneside_ok_rate", run=_no_run, score=score_bottom,
    # 只量偏上 >30px（真切字；≤30px 属金标口径差），殿本基线 6（CV1 11-30，CV0 定）；above_pages（>slack）仍记在指标里不当护栏
    guards=(Guard("above_pages_30", "max", 6), Guard("flip_worse", "max", 0)), suites=("layout", "layout-change"),
    args={"tol": "下方容差 px（缺省 30）", "slack": "配准误差余量 px（缺省 10）", "rescue": "0＝关跨页先验救援对照", "hard_only": "1＝只跑 bottom_border_hard 子集"},
    plan=plan_bb))

register(BenchSpec(
    id="unsupported-layout", title="1a/2 版式未支持闸（正文误判必须 0）", steps=("row_segment_gate",),
    owner="CV1", gold=_ONLY("page-type/expected.json"), needs=("gold", "config", "products"),
    primary="body_misfire", run=_no_run, score=score_unsupported, mode="read",
    guards=(Guard("body_misfire", "max", 0), Guard("flip_worse", "max", 0)), suites=("layout", "layout-change"), plan=plan_pt))

register(BenchSpec(
    id="page-geometry", title="1b 版面几何（界行不进列带）", steps=("border_detect", "column_warp"),
    owner="CV1", gold=_ONLY("page-geometry"), needs=("gold", "config", "raw", "products"),
    primary="clean_rate", run=_no_run, score=score_geometry, mode="read", suites=("layout", "layout-change"), plan=plan_geo))
