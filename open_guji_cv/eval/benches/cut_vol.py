"""cut-vol：切字整册体检（CV2，四期计划 P3，2026-11-28）。没有金标也能跑，量整册。

跑法同 cut-2d（只跑切字大步、不带人裁、不在线问大模型），但冻结的是**整册**（产物包里第一步有产物的页全取），
不要金标，必须 `--vol`。报的是体检数，不是准确率：
- 出口闸：列放行率（admitted）、旗率（flags 或碎格）、按判据分报；
- 与产物包里现役第二步的一致率（列字数相同、每格框差 ≤ `tol` px）——量「bench 复现得了生产」和改动波及面；
- 四把尺子 R1–R4（`eval/rulers.measure`）。

逐样本＝列：`ok`＝闸既没拦也没旗；`--against` 出「列从干净变被旗／拦」的翻转清单。
"""
from __future__ import annotations

import json
import os
import shutil
from ..linkcopy import copy_shared, copytree_readonly
import subprocess
import sys
from pathlib import Path

from ..bench import CUT_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from . import cut as C

LAYOUT_STEPS = ("border_detect", "border_detect_gate", "seal_detect", "page_survey", "invert_detect")
TOL_PX = 4.0


def _plan(gold, book: str, vols: list) -> dict:
    return {str(v): None for v in vols}                   # 整册：原图、产物包都取整册


def _vol_pages(pv: Path) -> list[int]:
    d = pv / "border_detect"
    return sorted(int(f.stem[1:]) for f in d.glob("p*.json")) if d.is_dir() else []


def _raw_rel(data: Path, vol: str) -> str:
    vy = data / "books" / f"{vol}.yaml"
    if vy.exists():
        import yaml
        return (yaml.safe_load(vy.read_text(encoding="utf-8")) or {}).get("raw_dir") or f"data_full/{vol}"
    return f"data_full/{vol}"


def _freeze(ctx: BenchCtx, out: Path) -> dict[str, list[int]]:
    """册配置、书仓 code、字形库钉版、原图与第一步产物拷进 out（同 cut_bench.freeze，不要金标）；返回 {册: 页}。"""
    ws, data, pack = Path(ctx.res["ws"]), Path(ctx.res["data"]), Path(ctx.res["products"])
    out.mkdir(parents=True, exist_ok=True)
    for sub in ("books", "config", "corpus"):
        if (data / sub).exists():
            shutil.copytree(data / sub, out / sub, dirs_exist_ok=True)
    if (ws / "code").exists():
        shutil.copytree((ws / "code").resolve(), out / "code", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (out / "workspace.yaml").write_text(f"id: cutvol-{ctx.book}\n", encoding="utf-8")
    for db in (ws / "output").glob("glyph-g*.db"):
        (out / "output").mkdir(exist_ok=True)
        shutil.copy2(db, out / "output" / db.name)
    plan: dict[str, list[int]] = {}
    for vol in ctx.vols:
        pv = pack / vol
        raw_rel = _raw_rel(data, vol)
        (out / raw_rel).mkdir(parents=True, exist_ok=True)
        pages = []
        for p in _vol_pages(pv):
            src = ws / raw_rel / f"{p}.png"
            if not src.exists():
                continue
            copy_shared(src, out / raw_rel / src.name)
            for st in LAYOUT_STEPS:
                f = pv / st / f"p{p:04d}.json"
                if f.exists():
                    (out / "products" / vol / st).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, out / "products" / vol / st / f.name)
            pages.append(p)
        if not pages:
            raise RuntimeError(f"{vol}：产物包里没有第一步产物或原图（{pv}）")
        plan[vol] = pages
    return plan


def run(ctx: BenchCtx) -> Path:
    pred = ctx.work / "pred"
    if pred.exists():
        shutil.rmtree(pred)
    plan = _freeze(ctx, pred / "ws")
    ctx.pages = plan
    if ctx.res.get("data_home") and (Path(ctx.res["data_home"]) / "main" / ".borrowed").exists():
        copytree_readonly(Path(ctx.res["data_home"]) / "main" / ".borrowed", pred / "datahome" / "main" / ".borrowed")
    env = C.run_env(pred)
    jobs = str(max(1, min(4, (os.cpu_count() or 2))))
    for vol, pages in plan.items():
        cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", ctx.args.get("pipeline", "guji_default"), vol,
               "-w", str(pred / "ws"), "--from", "cut", "--to", "cut", "--pages", ",".join(map(str, pages)), "--force",
               "--no-pack", "--no-prep", "--allow-cv-mismatch", "--why", "bench cut-vol",
               "--jobs", jobs]
        if ctx.params:
            cmd += ["--params", json.dumps(ctx.params, ensure_ascii=False)]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        (ctx.work / f"run-{vol}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(f"{vol} 切字跑失败（日志 {ctx.work}/run-{vol}.log）：{r.stderr[-500:]}")
    return pred


def _box(q):
    xs = [p[0] for p in q]
    ys = [p[1] for p in q]
    return min(xs), min(ys), max(xs), max(ys)


def _cols(f: Path) -> dict[int, list]:
    if not f.exists():
        return {}
    d = json.loads(f.read_text(encoding="utf-8"))["cells"]
    return {c["col"]: [_box(x["quad_page"]) for x in c.get("cells", []) if x.get("kind") not in ("blank", None)
                       and x.get("quad_page")] for c in d.get("columns", [])}


def col_agree(a: list, b: list, tol: float = TOL_PX) -> bool:
    """两份切分同一列一致：格数相同、逐格四边差都 ≤ tol。"""
    return len(a) == len(b) and all(max(abs(x - y) for x, y in zip(p, q)) <= tol for p, q in zip(sorted(a, key=lambda t: t[1]),
                                                                                                 sorted(b, key=lambda t: t[1])))


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from .. import cut_bench as CB
    root = pred / "ws" / "products"
    pack = Path(ctx.res["products"])
    plan = ctx.pages or {}
    items, by_reason = [], {}
    n_cols = n_cells = adm = flag = agree = n_ref = 0
    for vol, pages in sorted(plan.items()):
        for p in pages:
            g = CB._gate_cols(root / vol, p) or {}
            now = _cols(root / vol / "row_segment" / f"p{p:04d}.json")
            ref = _cols(pack / vol / "row_segment" / f"p{p:04d}.json")
            for c, boxes in sorted(now.items()):
                v = g.get(c, {"block": [], "flag": []})
                n_cols += 1
                n_cells += len(boxes)
                adm += not v["block"]
                flag += bool(v["flag"])
                for why in v["block"] + v["flag"]:
                    k = (why.split(":", 1)[1] if ":" in why else why).split("：")[0].split("（")[0][:24]   # 只留判据名
                    by_reason[k] = by_reason.get(k, 0) + 1
                same = None
                if c in ref:
                    n_ref += 1
                    same = col_agree(boxes, ref[c])
                    agree += same
                items.append({"id": f"{vol}:{p}:{c}", "ok": not (v["block"] or v["flag"]), "n": len(boxes),
                              "block": bool(v["block"]), "flag": bool(v["flag"]), "ref_agree": same})
    rul = _rulers(pred, plan)
    m = {"pages": sum(len(v) for v in plan.values()), "cols": n_cols, "cells": n_cells,
         "admitted": round(adm / n_cols, 4) if n_cols else None, "flagged": round(flag / n_cols, 4) if n_cols else None,
         "clean": round(sum(x["ok"] for x in items) / n_cols, 4) if n_cols else None,
         "ref_agree": round(agree / n_ref, 4) if n_ref else None, "ref_cols": n_ref, "tol_px": TOL_PX,
         "by_reason": dict(sorted(by_reason.items(), key=lambda kv: -kv[1])[:20]), **rul}
    return BenchResult("cut-vol", ctx.book, list(plan), m, "clean", items=items, n=n_cols)


_RULERS = """
import json, sys
from open_guji_cv.eval.rulers import measure
out = {}
for vol, pages in json.loads(sys.argv[1]).items():
    out[vol] = measure(vol, pages, full=False)
print(json.dumps(out, ensure_ascii=False, default=str))
"""


def _rulers(pred: Path, plan: dict) -> dict:
    r = subprocess.run([sys.executable, "-c", _RULERS, json.dumps(plan)], env=C.run_env(pred), capture_output=True,
                       text=True, check=False)
    if r.returncode:
        return {"rulers_error": r.stderr[-300:]}
    num: dict = {}
    for x in json.loads(r.stdout.strip().splitlines()[-1]).values():
        for ru in x.get("rulers", []):
            a = num.setdefault(ru["key"], [0, 0])
            a[0] += ru["num"] or 0
            a[1] += ru["den"] or 0
    return {k: (round(100.0 * a / b, 2) if b else None) for k, (a, b) in num.items()}


register(BenchSpec(
    id="cut-vol", params=CUT_STEPS, title="切字整册体检（无金标）：闸放行率、旗率、与产物包现役一致率、R1–R4；要 --vol",
    steps=("column_warp", "column_band", "column_end", "row_segment", "cell_shrink", "cut_gate"), owner="CV2",
    gold={}, needs=("config", "code", "raw", "products", "models"), primary="clean", run=run, score=score,
    cost="heavy", nogold=True, guards=(Guard("flip_worse", "max", 0),), suites=("cut",), plan=_plan,
    args={"pipeline": "管线（缺省 guji_default）"}))
