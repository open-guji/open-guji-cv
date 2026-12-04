"""align-ref：4a 参照对位的覆盖与参照字对错（CV0，2026-12-04；起因全唐文 031–060 空参照 2504 格）。

从冻结产物包重跑 `align_ref`（只这一步，按书的真实配置＋本次 `--params`），量两件事：

- **空参照**：识字有字（glyph_match 里的字格）、对位没给参照字的格数 `empty` 与比例 `empty_rate`（越低越好）；
- **种子格参照字对错**：金标 `align-ref/<书>/seeds.tsv`（格号、看图读字、来源、level）里，参照字有没有（`seed_cov`）、
  等不等于看图读字（`seed_ref_ok`／`seed_ref_wrong`）。参照字只是一路证据，放不放行归收尾，这里不管。

资源：`gold`、`products`（各册产物包根，`<册>/<步>/p*.json`）、`config`、`corpus`。
参数：`vols` 不给就按金标里出现的册。护栏 `flip_worse`：同一份金标上原来参照字对的格不许变成空或错。
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register

ID = "align-ref"
BOOKS = ("995ejelvk0",)
GOLD = {b: f"align-ref/{b}" for b in BOOKS}
UPSTREAM = ("glyph_match", "cell_shrink", "rare_candidates", "glyph_analyzer", "glyph_near")


def _seeds(gold: Path) -> list[dict]:
    p = Path(gold) / "seeds.tsv"
    return list(csv.DictReader(open(p, encoding="utf-8"), delimiter="\t")) if p.exists() else []


def plan(gold: Path, book: str, vols: list) -> dict:
    vs = sorted({r["格号"].split(":")[0] for r in _seeds(gold)})
    return {v: None for v in vs if not vols or v in vols}


def _pages(pv: Path) -> list[int]:
    d = pv / "glyph_match"
    return sorted({int(f.stem[1:]) for f in d.glob("p*.json")}) if d.is_dir() else []


def run(ctx: BenchCtx) -> Path:
    pack = Path(ctx.res["products"])
    vols = ctx.vols or sorted(plan(ctx.res["gold"], ctx.book, []))
    pred = ctx.work / "products"
    if pred.exists():
        shutil.rmtree(pred)
    env = dict(os.environ, GUJI_PRODUCTS_DIR=str(pred), GUJI_CORPUS_DRIFT=os.environ.get("GUJI_CORPUS_DRIFT", "warn"))
    for vol in vols:
        pv = pack / vol
        pages = _pages(pv)
        if not pages:
            raise RuntimeError(f"{vol}：产物包里没有 glyph_match（{pv}）")
        (pred / vol).mkdir(parents=True)
        for st in pv.iterdir():                 # 上游只读：链接；align_ref 本身不带进来，重算
            if st.name != "align_ref":
                (pred / vol / st.name).symlink_to(st.resolve())
        cmd = [sys.executable, "-m", "open_guji_cv", "step", "align_ref", vol, "-w", str(ctx.res["ws"]),
               "--pages", ",".join(map(str, pages)), "--force", "--no-prep", "--allow-cv-mismatch",
               "--allow-missing-deps", "--why", "bench align-ref", "--jobs", str(max(1, min(4, os.cpu_count() or 2)))]
        if ctx.params:
            cmd += ["--params", json.dumps(ctx.params, ensure_ascii=False)]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        (ctx.work / f"run-{vol}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(f"{vol} align_ref 跑失败（日志 {ctx.work}/run-{vol}.log）：{r.stderr[-500:]}")
    return pred


def _vol_cells(pv: Path) -> tuple[set[str], dict[str, str]]:
    """→（识字有字的格，对位给的参照字 {格: 字}）。"""
    cells: set[str] = set()
    for f in sorted((pv / "glyph_match").glob("p*.json")):
        gm = json.loads(f.read_text(encoding="utf-8"))["glyph_match"]
        cells |= {c["id"] for col in gm.get("columns", []) for c in col.get("chars", []) if c.get("char")}
    ref: dict[str, str] = {}
    for f in sorted((pv / "align_ref").glob("p*.json")):
        ar = json.loads(f.read_text(encoding="utf-8"))["align_ref"]
        ref.update({c["id"]: c["align_char"] for c in ar.get("chars", []) if c.get("align_char")})
    return cells, ref


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    seeds = _seeds(ctx.res["gold"])
    vols = sorted({p.name for p in Path(pred).iterdir() if p.is_dir()})
    n_cells = empty = 0
    refs: dict[str, str] = {}
    by_vol = {}
    for vol in vols:
        cells, ref = _vol_cells(Path(pred) / vol)
        e = len(cells - set(ref))
        n_cells += len(cells)
        empty += e
        by_vol[vol] = {"cells": len(cells), "empty": e}
        refs.update(ref)
    items = []
    for r in seeds:
        cid = r["格号"]
        if cid.split(":")[0] not in vols:
            continue
        got = refs.get(cid)
        truth = r["看图读字"]
        items.append({"id": cid, "ref": got, "truth": truth, "ok": got == truth, "src": r.get("来源", "")})
    have = [x for x in items if x["ref"]]
    wrong = [x for x in have if x["ref"] != x["truth"]]
    metrics = {"cells": n_cells, "empty": empty, "empty_rate": round(empty / n_cells, 5) if n_cells else None,
               "seed_n": len(items), "seed_cov": len(have), "seed_ref_ok": len(have) - len(wrong),
               "seed_ref_wrong": len(wrong), "seed_ref_wrong_rate": round(len(wrong) / len(have), 4) if have else None,
               "by_vol": by_vol, "missing": 0}
    return BenchResult(ID, ctx.book, vols, metrics, "empty_rate", items=items, n=max(n_cells, 1))


register(BenchSpec(
    id=ID, title="4a 参照对位：空参照格比例、种子格参照字对错",
    steps=("align_ref",), owner="CV0", gold=GOLD, needs=("gold", "products", "config", "corpus"),
    primary="empty_rate", run=run, score=score, mode="run", cost="light",
    guards=(Guard("flip_worse", "max", 0),), suites=("decide",), item_key="id", item_ok="ok", plan=plan,
    args={"vols": "册（逗号分开）；缺省按金标里出现的册"}))
