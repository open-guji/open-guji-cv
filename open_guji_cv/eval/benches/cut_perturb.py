"""cut-2a-perturb：切字对第一步线位的敏感度体检（CV2 Q8，2026-12-01）。

第一步给的列线、版框挪 1–2px，2d 的切线就成片变（史記 42 册：16–25% 的列切线挪动超过 5px，列全对掉 1.6 个点），
版面与切字两边的改动互相卡。本 bench 把这件事量成数：在 cut-2d 冻结的页上，把 `border_detect` 产物里的线位人为挪一点，
只重跑切字（到 `row_segment`），和不扰动的那一遍逐列比。

扰动臂（`--arg arms=v1,v2,hs2`，逗号分隔；每条线的位移由 `seed:臂:册:页` 定，可复现）：
- `v<d>`：每条竖线（`verticals`、`verticals_straight` 的 `x_at_top`）各自独立加 U{-d..d} 的整数位移；
- `vs<d>`：所有竖线同向整体平移 +d；
- `h<d>`：上下版框 `y_at_right` 各自独立加 U{-d..d}；
- `hs<d>`：上框 +d、下框 −d（版框整体缩 d）。

量的是「线挪一点，切字结果变多少」，不是谁对谁错：主指标 `keep`＝不扰动时列全对的列，扰动后仍全对的比例（各臂合计）；
另报各臂的对→错、错→对、切线挪动超过 5px 的列数、格数变了的列数，和页级 period 变了的页数。人定切分的列不计（同 cut-2d）。
臂名后加 `@hold`（如 `v1@hold`）：这一臂带页级 period 记账（`column_geometry.period_hold`，值取不扰动那一遍的 period），
量记账后还剩多少；带记账的臂不进 `keep`，另报 `keep_hold`。同一种子下 `v1` 与 `v1@hold` 的线位位移相同。
逐样本键 `臂|册:页:列`，`ok`＝这一臂下列全对——拿两次结果比，翻转清单就是「同样的扰动下哪些列由对变错」。

一本书要把切字跑 1＋臂数 遍（史記 40 页一遍约 15 分钟），算 heavy。做法来自 Q1 的 `perturb_2a.py`（ai-team
`domain/CV/A22/Q1-金标缺口-2026-11-30/`）。
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
from ..linkcopy import CUT_READONLY_SUFFIXES, copytree_readonly, copytree_ws
import subprocess
import sys
from pathlib import Path

from ..bench import CUT_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, register
from . import cut as C

DEFAULT_ARMS = "v1,v2,hs2"
DEFAULT_SEED = 1130
#: 切线挪动超过这么多像素（原图坐标）算「动了」
MOVE_PX = 5.0


HOLD = "@hold"


def parse_arm(arm: str) -> tuple[str, int]:
    arm = arm.removesuffix(HOLD)
    kind = arm.rstrip("0123456789")
    if kind not in ("v", "vs", "h", "hs") or kind == arm:
        raise ValueError(f"扰动臂写法不对：{arm!r}（v<d>／vs<d>／h<d>／hs<d>）")
    return kind, int(arm[len(kind):])


def perturb_borders(j: dict, arm: str, rnd: random.Random) -> dict:
    """一页 `border_detect` 产物（已解析的 JSON）按扰动臂改线位，原地改并返回。`line_index` 是派生索引，切字不读，不动。"""
    kind, d = parse_arm(arm)
    b = j.get("borders") or {}
    if kind in ("v", "vs"):
        n = len(b.get("verticals") or [])
        sh = [d if kind == "vs" else rnd.randint(-d, d) for _ in range(n)]
        for key in ("verticals", "verticals_straight"):
            for i, v in enumerate(b.get(key) or []):
                if isinstance(v, dict) and v.get("x_at_top") is not None and i < len(sh):
                    v["x_at_top"] += sh[i]
    else:
        st = d if kind == "hs" else rnd.randint(-d, d)
        sb = -d if kind == "hs" else rnd.randint(-d, d)
        if isinstance(b.get("top"), dict):
            b["top"]["y_at_right"] += st
        if isinstance(b.get("bottom"), dict):
            b["bottom"]["y_at_right"] += sb
    return j


def perturb_products(products: Path, arm: str, seed: int) -> int:
    """`products/<册>/border_detect/p*.json` 全部按臂扰动，返回改了几页。"""
    n = 0
    for f in sorted(Path(products).glob("*/border_detect/p*.json")):
        key = f"{seed}:{arm}:{f.parent.parent.name}:{f.name}"
        rnd = random.Random(int(hashlib.sha1(key.encode()).hexdigest()[:8], 16))
        j = perturb_borders(json.loads(f.read_text(encoding="utf-8")), arm, rnd)
        f.write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")
        n += 1
    return n


def _arms(ctx: BenchCtx) -> list[str]:
    arms = [a for a in str(ctx.args.get("arms", DEFAULT_ARMS)).split(",") if a]
    for a in arms:
        parse_arm(a)
    return arms


def hold_table(products: Path, vol: str) -> dict:
    """一册 `column_geometry` 产物 → `column_geometry.period_hold` 的 `{页: period}`（没估出 period 的页不记）。"""
    out = {}
    for f in sorted((Path(products) / str(vol) / "column_geometry").glob("p*.json")):
        try:
            per = (json.loads(f.read_text(encoding="utf-8")).get("column_geometry") or {}).get("period")
        except (OSError, ValueError):
            continue
        if per:
            out[int(f.stem[1:])] = float(per)
    return out


def _cut(ctx: BenchCtx, pred: Path, tag: str, hold_from: Path | None = None) -> None:
    """在 `pred/ws` 上只跑切字到 2d（同 `cut.run` 的命令，止于 `row_segment`：体检只看格线）。
    `hold_from`：不扰动那一遍的产物根；给了就把它的页级 period 当记账值传给本臂（`--arg hold=1`）。"""
    env = C.run_env(pred)
    for vol, v in C._vols(ctx).items():
        pages = (ctx.pages or {}).get(vol) or v["pages"]
        cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", ctx.args.get("pipeline", "guji_default"), vol,
               "-w", str(pred / "ws"), "--from", "cut", "--to", "row_segment", "--pages", ",".join(map(str, pages)),
               "--force", "--no-pack", "--no-prep", "--allow-cv-mismatch", "--why", f"bench cut-2a-perturb {tag}"]
        params = {k: dict(v) for k, v in (ctx.params or {}).items()}
        if hold_from is not None:
            params.setdefault("column_geometry", {})["period_hold"] = hold_table(hold_from, vol)
        if params:
            cmd += ["--params", json.dumps(params, ensure_ascii=False)]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        (ctx.work / f"run-{tag}-{vol}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(f"{tag} {vol} 切字跑失败（日志 {ctx.work}/run-{tag}-{vol}.log）：{r.stderr[-500:]}")
        miss = C.missing_products(pred, vol, pages, steps=("row_segment",))
        if miss:
            ctx.env.setdefault("cut_missing", {})[f"{tag}:{vol}"] = miss


def run(ctx: BenchCtx) -> Path:
    from argparse import Namespace
    from .. import cut_bench as CB
    gold = Path(ctx.res["gold"])
    short = gold.name
    bench_root = ctx.work / "bench"
    for vol, v in C._vols(ctx).items():
        pages = (ctx.pages or {}).get(vol) or v["pages"]
        CB.freeze(Namespace(ws=ctx.res["ws"], data=ctx.res["data"], pack=ctx.res["products"], book=short, vol=vol,
                            pages=",".join(map(str, pages)), out=str(bench_root), gold_from=str(gold), overwrite=False))
    seed = int(ctx.args.get("seed", DEFAULT_SEED))
    borrowed = Path(ctx.res["data_home"]) / "main" / ".borrowed" if ctx.res.get("data_home") else None
    for arm in ["base", *_arms(ctx)]:
        pred = ctx.work / "arms" / arm
        if pred.exists():
            shutil.rmtree(pred)
        copytree_ws(bench_root / short, pred / "ws", ignore=shutil.ignore_patterns("gold", "ref_products"), link_suffixes=CUT_READONLY_SUFFIXES)
        if borrowed is not None and borrowed.exists():
            copytree_readonly(borrowed, pred / "datahome" / "main" / ".borrowed")
        if arm != "base":
            perturb_products(pred / "ws" / "products", arm.removesuffix(HOLD), seed)
        _cut(ctx, pred, arm, hold_from=ctx.work / "arms" / "base" / "ws" / "products" if arm.endswith(HOLD) else None)
        shutil.rmtree(pred / "ws" / "cache", ignore_errors=True)      # 列图缓存一臂几百 MB，量完格线就不要了
    ctx.env["perturb"] = {"arms": _arms(ctx), "seed": seed}
    return ctx.work / "arms"


def _lines(CB, products: Path, key: str) -> list[float]:
    vol, page, col = key.rsplit(":", 2)
    pc = CB._pred_cols(Path(products) / vol, int(page)).get(int(col)) or []
    return [round(CB._poly_box(c["quad_page"])[1], 1) for c in pc if c.get("kind") not in ("blank", None)]


def _periods(products: Path) -> dict:
    out = {}
    for f in sorted(Path(products).glob("*/column_geometry/p*.json")):
        try:
            g = json.loads(f.read_text(encoding="utf-8")).get("column_geometry") or {}
        except (OSError, ValueError):
            continue
        out[f"{f.parent.parent.name}:{int(f.stem[1:])}"] = g.get("period")
    return out


def compare(CB, bench: Path, base_products: Path, arm_products: Path, pinned=None) -> dict:
    """一臂对不扰动那一遍：逐列列全对的翻转、切线挪动、格数变化；页级 period 变了几页。"""
    b = CB.score_dir(bench, base_products, pinned=pinned)
    a = CB.score_dir(bench, arm_products, pinned=pinned)
    cols = {}
    for k, v in b["cols"].items():
        if v.get("pinned"):
            continue
        w = a["cols"].get(k) or {}
        la, lb = _lines(CB, base_products, k), _lines(CB, arm_products, k)
        cnt = len(la) != len(lb)
        dy = None if cnt else max((abs(x - y) for x, y in zip(la, lb)), default=0.0)
        cols[k] = {"base_ok": bool(v["exact"]), "ok": bool(w.get("exact")), "count_changed": cnt,
                   "max_dy": dy, "moved": bool(cnt or (dy or 0) > MOVE_PX), "set": v.get("set")}
    pb, pa = _periods(base_products), _periods(arm_products)
    return {"cols": cols, "missing": a.get("missing_cols", 0),
            "period_pages": len(pb), "period_changed": sum(1 for k in pb if pa.get(k) != pb[k]),
            "period_max_d": max((abs(pa[k] - pb[k]) for k in pb if pa.get(k) is not None and pb[k] is not None), default=0.0)}


def summarize(per_arm: dict) -> dict:
    """各臂 `compare` 的结果 → 指标。`keep`＝基线全对的列在扰动下仍全对的比例（各臂合计）。"""
    arms = {}
    good = kept = n = moved = 0
    hgood = hkept = 0
    for arm, r in per_arm.items():
        c = r["cols"]
        worse = sorted(k for k, v in c.items() if v["base_ok"] and not v["ok"])
        better = sorted(k for k, v in c.items() if not v["base_ok"] and v["ok"])
        mv = sum(1 for v in c.values() if v["moved"])
        arms[arm] = {"col_exact": round(sum(1 for v in c.values() if v["ok"]) / len(c), 4) if c else None,
                     "worse": len(worse), "better": len(better), "worse_list": worse, "better_list": better,
                     "moved": mv, "moved_rate": round(mv / len(c), 4) if c else None,
                     "count_changed": sum(1 for v in c.values() if v["count_changed"]),
                     "period_changed": r["period_changed"], "period_pages": r["period_pages"],
                     "period_max_d": round(r["period_max_d"], 2)}
        g = sum(1 for v in c.values() if v["base_ok"])
        if arm.endswith(HOLD):
            hgood += g
            hkept += g - len(worse)
            continue
        good += g
        kept += g - len(worse)
        n += len(c)
        moved += mv
    plain = {k: a_ for k, a_ in arms.items() if not k.endswith(HOLD)}
    seen: dict = {}
    for a_ in plain.values():
        for k in a_["worse_list"]:
            seen[k] = seen.get(k, 0) + 1
    return {"keep": round(kept / good, 4) if good else None, "worse": good - kept,
            "better": sum(a_["better"] for a_ in plain.values()),
            "moved": moved, "moved_rate": round(moved / n, 4) if n else None,
            "period_changed": sum(a_["period_changed"] for a_ in plain.values()),
            "worse_repeat": sorted(k for k, c_ in seen.items() if c_ >= 2),
            **({"keep_hold": round(hkept / hgood, 4), "worse_hold": hgood - hkept,
                "moved_hold": sum(a_["moved"] for k, a_ in arms.items() if k.endswith(HOLD))} if hgood else {}),
            "arms": arms}


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from .. import cut_bench as CB
    short = Path(ctx.res["gold"]).name
    bench = ctx.work / "bench" / short
    pinned = C.pinned(ctx)
    base_products = pred / "base" / "ws" / "products"
    b = CB.score_dir(bench, base_products, pinned=pinned)
    free = [v for v in b["cols"].values() if not v.get("pinned")]
    per_arm = {arm: compare(CB, bench, base_products, pred / arm / "ws" / "products", pinned=pinned) for arm in _arms(ctx)}
    m = summarize(per_arm)
    m.update(columns=len(free), base_col_exact=round(sum(1 for v in free if v["exact"]) / len(free), 4) if free else None,
             move_px=MOVE_PX, seed=int(ctx.args.get("seed", DEFAULT_SEED)),
             missing=b.get("missing_cols", 0) + sum(r["missing"] for r in per_arm.values()))
    n = len(free) * (1 + len(per_arm))
    m["missing_rate"] = round(m["missing"] / n, 4) if n else None
    items = [{"id": f"{arm}|{k}", "ok": v["ok"], "base_ok": v["base_ok"], "moved": v["moved"], "max_dy": v["max_dy"],
              "count_changed": v["count_changed"], "set": v["set"]}
             for arm, r in per_arm.items() for k, v in sorted(r["cols"].items())]
    return BenchResult("cut-2a-perturb", ctx.book, list(C._vols(ctx)), m, "keep", items=items, n=len(items))


register(BenchSpec(
    id="cut-2a-perturb", params=CUT_STEPS, title="切字对第一步线位的敏感度：竖线、版框挪 1–2px 后，原本列全对的列仍全对的比例",
    steps=("column_warp", "column_band", "column_end", "column_geometry", "row_segment"),
    owner="CV2", gold=C.GOLD, needs=("gold", "config", "code", "raw", "products", "models"), primary="keep",
    run=run, score=score, cost="heavy", suites=(),
    args={"arms": f"扰动臂，逗号分隔（缺省 {DEFAULT_ARMS}）；臂名后加 @hold＝这一臂带页级 period 记账", "seed": f"随机种子（缺省 {DEFAULT_SEED}）",
          "pipeline": "管线（缺省 guji_default）"}, plan=C.plan))
