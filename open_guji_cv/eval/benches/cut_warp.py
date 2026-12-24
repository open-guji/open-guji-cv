"""cut-2a-warp：2a 单列拉直的直接指标（CV2，2026-12-05；不需要新标注）。

2a 以前没有自己的尺子，拉直坏了只能从 2d 列全对掉了才看出。这里直接量 `column_warp` 产出的列窗（`column_windows` 的左右线、
上下界）对不对得上这一列真实的字：

- **字轴漂移 `drift`**：金标里每个字格（`kind=char`）的 y 范围固定（原图坐标、不随 2a 变）；在这个 y 范围内取窗口左右线之间的墨，
  算墨质心相对窗口中线的位置（占当时窗宽的比例）。一列字基本沿一条竖轴排，拉直对了，这些相对位置应当近似常数；窗口斜了、
  折线拐错了、射影拉歪了，相对位置会沿 y 单调漂移。`drift`＝相对位置对 y 做直线拟合后的总漂移量（斜率 × 列字格 y 跨度，占窗宽比例）。
- **窗宽渐变 `taper`**：窗口在上下两端的宽度差占平均宽度的比例。同一列的两条界行本应近似平行（射影只修透视），
  渐变大说明某条线认歪（殿本 Commons 新图版面真有弯，见 `ruled_warp`）。
- **字轴偏移 `off`**：相对位置的中位数（占窗宽比例），看窗口是否整体偏向一侧。

量的是几何自洽，不是人标的对错：不依赖金标的左右线（金标左右沿用列宽），只用金标字格的 y 范围当「这里是字」的取样位置。
阈值都按窗宽的比例记（Sheldon 12-02 定：不写死 px）。`ok`＝`drift ≤ DRIFT_OK` 且 `|off| ≤ OFF_OK` 且 `taper ≤ TAPER_OK`；主指标 `track`＝`ok` 的列占比。
只跑到 `column_warp`（秒级到分钟级），人定切分的列照样计（拉直与人钉无关）。
"""
from __future__ import annotations

import json
import shutil
from ..linkcopy import CUT_READONLY_SUFFIXES, copytree_readonly, copytree_ws
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import numpy as np

from ..bench import BenchCtx, BenchResult, BenchSpec, register
from . import cut as C

#: 占窗宽的比例（见模块头）。取值依据：脉经册 2、史記 42 实跑分布（ai-team domain/CV/A22/2a拉直指标-2026-12-05/）
DRIFT_OK = 0.06
OFF_OK = 0.12
TAPER_OK = 0.10
MIN_CELLS = 4        # 一列至少有这么多个有墨字格才算
MIN_INK = 30         # 一个字格里至少这么多墨像素才取它的质心
INK = 128


def _win_of(products: Path, vol: str, page: int, col: int):
    from ...products.kinds.borders import VLineRec
    f = Path(products) / str(vol) / "column_warp" / f"p{int(page):04d}.json"
    if not f.exists():
        return None
    try:
        cw = json.loads(f.read_text(encoding="utf-8")).get("column_windows") or {}
    except (OSError, ValueError):
        return None
    for c in cw.get("columns") or []:
        if int(c.get("col", -1)) == int(col):
            return {"left": VLineRec(**c["left_line"]).to_vline(), "right": VLineRec(**c["right_line"]).to_vline(),
                    "top": float(c["top_y"]), "bottom": float(c["bottom_y"])}
    return None


def col_metrics(ink: np.ndarray, win: dict, cells: list[dict]) -> dict | None:
    """一列：窗口 `win`（左右线、上下界）＋金标字格 → `drift`／`off`／`taper`（占窗宽比例）；有墨字格不足 MIN_CELLS 返回 None。"""
    H, W = ink.shape
    rel, ys = [], []
    for c in cells:
        if c.get("kind") != "char":
            continue
        q = c["quad"]
        y0 = max(int(round(min(p[1] for p in q))), 0)
        y1 = min(int(round(max(p[1] for p in q))), H)
        if y1 - y0 < 8:
            continue
        yy = np.arange(y0, y1)
        xl = W - 1 - win["left"].x_at(yy.astype(float))            # 页左线，图像 x
        xr = W - 1 - win["right"].x_at(yy.astype(float))
        sx = sm = 0.0
        mids = []
        for y, a, b in zip(yy, xl, xr):
            a, b = int(round(a)), int(round(b))
            if b - a < 6 or a < 0 or b >= W:
                continue
            row = ink[y, a:b + 1]
            n = int(row.sum())
            mids.append(((a + b) / 2, b - a))
            if n:
                sx += float((np.nonzero(row)[0] + a).sum())
                sm += n
        if sm < MIN_INK or not mids:
            continue
        mx = float(np.mean([m[0] for m in mids]))
        mw = float(np.mean([m[1] for m in mids]))
        rel.append((sx / sm - mx) / mw)
        ys.append((y0 + y1) / 2)
    if len(rel) < MIN_CELLS:
        return None
    rel_a, ys_a = np.asarray(rel), np.asarray(ys)
    sl, _ = np.polyfit(ys_a, rel_a, 1)
    drift = abs(float(sl)) * float(ys_a.max() - ys_a.min())
    yt, yb = float(win["top"]), float(win["bottom"])
    wt = float(win["left"].x_at(yt) - win["right"].x_at(yt))
    wb = float(win["left"].x_at(yb) - win["right"].x_at(yb))
    taper = abs(wb - wt) / max((wb + wt) / 2, 1e-6)
    return {"n": len(rel), "drift": round(drift, 4), "off": round(float(np.median(rel_a)), 4), "taper": round(taper, 4),
            "ok": bool(drift <= DRIFT_OK and abs(float(np.median(rel_a))) <= OFF_OK and taper <= TAPER_OK)}


def score_dir(CB, bench: Path, products: Path) -> dict:
    """逐金标列量；`products` 是产物根（`<册>/column_warp/p*.json`）。"""
    cols, missing = {}, 0
    ink_cache: dict = {}
    for vol, page, g in CB.iter_gold(bench, only=("human", "checked")):
        k = f"{vol}:{page}:{g['col']}"
        win = _win_of(products, vol, page, g["col"])
        if (vol, page) not in ink_cache:
            ink_cache.clear()
            ink_cache[(vol, page)] = CB._ink_page(bench, vol, page)
        ink = ink_cache[(vol, page)]
        if win is None or ink is None:
            missing += 1
            continue
        m = col_metrics(ink, win, g["cells"])
        if m is not None:
            cols[k] = m
    return {"cols": cols, "missing": missing}


def summarize(cols: dict) -> dict:
    n = len(cols)
    if not n:
        return {"track": None, "cols": 0}
    arr = lambda key: np.asarray([c[key] for c in cols.values()], dtype=float)   # noqa: E731
    q = lambda a, p: round(float(np.percentile(a, p)), 4)                         # noqa: E731
    d, t, o = arr("drift"), arr("taper"), np.abs(arr("off"))
    return {"track": round(sum(1 for c in cols.values() if c["ok"]) / n, 4), "cols": n,
            "bad": sum(1 for c in cols.values() if not c["ok"]),
            "drift_p50": q(d, 50), "drift_p90": q(d, 90), "drift_max": round(float(d.max()), 4),
            "taper_p50": q(t, 50), "taper_p90": q(t, 90), "taper_max": round(float(t.max()), 4),
            "off_abs_p90": q(o, 90)}


def run(ctx: BenchCtx) -> Path:
    """冻结 → 只跑到 `column_warp`（同 cut-2d 的命令，止于 2a）。"""
    from .. import cut_bench as CB
    gold = Path(ctx.res["gold"])
    short = gold.name
    bench_root = ctx.work / "bench"
    fl = C.frozen_layout(ctx)
    if fl is not None:
        ctx.env["layout_from"] = "frozen"
    todo: dict = {}
    for vol, v in C._vols(ctx).items():
        pages = C.split_frozen(ctx, vol, (ctx.pages or {}).get(vol) or v["pages"])
        if not pages:
            continue
        todo[vol] = pages
        CB.freeze(Namespace(ws=ctx.res["ws"], data=ctx.res["data"], pack=ctx.res["products"], book=short, vol=vol,
                            pages=",".join(map(str, pages)), out=str(bench_root), gold_from=str(gold), overwrite=False,
                            layout_from=str(fl) if fl is not None else None))
    if not todo:
        raise RuntimeError(f"没有一页可跑：{ctx.env.get('skipped_pages')}")
    pred = ctx.work / "pred"
    if pred.exists():
        shutil.rmtree(pred)
    copytree_ws(bench_root / short, pred / "ws", ignore=shutil.ignore_patterns("gold", "ref_products"), link_suffixes=CUT_READONLY_SUFFIXES)
    dh = pred / "datahome"
    if ctx.res.get("data_home") and (Path(ctx.res["data_home"]) / "main" / ".borrowed").exists():
        copytree_readonly(Path(ctx.res["data_home"]) / "main" / ".borrowed", dh / "main" / ".borrowed")
    env = C.run_env(pred)
    for vol, pages in todo.items():
        cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", ctx.args.get("pipeline", "guji_default"), vol,
               "-w", str(pred / "ws"), "--from", "cut", "--to", "column_warp", "--pages", ",".join(map(str, pages)),
               "--force", "--no-pack", "--no-prep", "--allow-cv-mismatch", "--why", "bench cut-2a-warp"]
        if ctx.params:
            cmd += ["--params", json.dumps(ctx.params, ensure_ascii=False)]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        (ctx.work / f"run-{vol}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(f"{vol} 拉直跑失败（日志 {ctx.work}/run-{vol}.log）：{r.stderr[-500:]}")
        miss = C.missing_products(pred, vol, pages, steps=("column_warp",))
        if miss:
            ctx.env.setdefault("cut_missing", {})[str(vol)] = miss
    return pred


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from .. import cut_bench as CB
    short = Path(ctx.res["gold"]).name
    bench = ctx.work / "bench" / short
    r = score_dir(CB, bench, pred / "ws" / "products")
    m = summarize(r["cols"])
    m["missing"] = r["missing"]
    m["missing_rate"] = round(r["missing"] / max(1, r["missing"] + len(r["cols"])), 4)
    m.update(drift_ok=DRIFT_OK, off_ok=OFF_OK, taper_ok=TAPER_OK)
    items = [{"id": k, "ok": v["ok"], **{a: v[a] for a in ("n", "drift", "off", "taper")}} for k, v in sorted(r["cols"].items())]
    return BenchResult("cut-2a-warp", ctx.book, list(C._vols(ctx)), m, "track", items=items, n=len(items))


register(BenchSpec(
    id="cut-2a-warp", params=("column_warp",), title="2a 单列拉直：列窗对字轴的追踪（字轴漂移、窗宽渐变、偏移，占窗宽比例；无新标注）",
    steps=("column_warp",), owner="CV2", gold=C.GOLD, needs=("gold", "config", "code", "raw", "products", "models"),
    primary="track", run=run, score=score, suites=(),
    args={"pipeline": "管线（缺省 guji_default）"}, plan=C.plan))
