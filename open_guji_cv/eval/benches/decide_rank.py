"""decide-rank：4b `context_rank` 首选对金标（`b4_rank_top1`，CV4，2026-11-30，接统一接口）。

金标＝dataset `decide-bench/context-rank/`（史記三册人裁抽样，1,639 格；做法与分层见分片 README、建集脚本 `decide_bench/build_context_rank.py`）。
做法：按分片 bench.yaml 取回冻结快照（核 digest）→ `guji exp run` 只重跑 align_ref→context_decide→context_rank（context_rank 缺省关，这里打开，
要 SIKU-BERT 权重：HF_HUB_OFFLINE=0 或本机已有缓存；只跑金标所在页）→ `decide_bench/rank_score.py` 打分。
资源：`dataset`＝测试集仓根，`ws`＝已 `guji db pull` 的工作区。主指标 `b4_rank_top1`；护栏：`b4_rank_harm`≤5%（基线 3.0%）、`b4_rank_missing`≤10（基线 4）。
注意：评分用 stratum_weight 还原成全册人裁格估计；这些格是人裁过的格（易格偏多），不是全册随机样本。
"""
from __future__ import annotations

import collections
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register
from ..decide_bench.rank_score import score_rank

BOOK = "988g3f0wsu"


def _shard(ctx: BenchCtx) -> Path:
    return Path(ctx.res["dataset"]) / "decide-bench" / "context-rank"


def plan(gold: Path, book: str, vols: list) -> dict:
    """册清单（manager 按它建钉版字形库、取语料；不给就取不到语料而崩，GM2 12-14）。
    只有史記有金标；别的书给空清单（run 里报 no_gold，不崩）。读不到 bench.yaml 也给空。"""
    if book != BOOK:
        return {}
    f = Path(gold) / "bench.yaml"
    if not f.exists():
        f = Path(gold).parent / "context-rank" / "bench.yaml"
    if not f.exists():
        return {}
    b = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    return {str(x["vol"]): None for x in b.get("books", []) if not vols or str(x["vol"]) in vols}


def run(ctx: BenchCtx) -> Path:
    shard = _shard(ctx)
    if ctx.book != BOOK:
        raise LookupError("no_gold")
    if ctx.params:
        raise NotImplementedError("decide-rank 还没接 A/B 参数；要换 w／topk 用 --params 之外的办法（见 decide_bench/rank_score.py）")
    bench = yaml.safe_load((shard / "bench.yaml").read_text(encoding="utf-8"))
    items = [json.loads(l) for l in (shard / BOOK / "items.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    pages: dict[str, set] = collections.defaultdict(set)
    for it in items:
        pages[str(it["anchor"]["book"])].add(it["anchor"]["page"])
    ws = Path(ctx.res["ws"]).resolve()
    guji = str(Path(sys.executable).with_name("guji"))
    env = {k: v for k, v in os.environ.items() if k not in ("GUJI_ANTHROPIC_API_KEY", "GUJI_LLM_ONLINE")}
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env["GUJI_WORKSPACE"] = str(ws)
    env["GUJI_CACHE_DIR"] = str(ctx.work / "cache" / BOOK)
    runs = {}
    for b in bench["books"]:
        vol = str(b["vol"])
        if ctx.vols and vol not in ctx.vols:
            continue
        snap = ctx.work / "snap" / BOOK
        pj = snap / vol / ".pack.json"
        if not pj.exists():
            subprocess.run([guji, "products", "pack", "fetch", vol, "-w", str(ws), "--label", b["pack"], "--to", str(snap)],
                           check=True, env=env, cwd=ws)
        got = json.loads(pj.read_text(encoding="utf-8")).get("digest")
        if got != b["digest"]:
            raise RuntimeError(f"{vol} 快照 digest 不符：{got} ≠ {b['digest']}")
        pg = sorted(pages[vol])
        if ctx.args.get("limit"):
            pg = pg[: int(ctx.args["limit"])]
        # context_rank 在一个 exp 进程里是单线程串行（约 20 秒/页），所以按页分片开多个 exp 进程并行（每进程 1 线程），再把产物拼成一个根
        n = max(1, min(int(ctx.args.get("jobs", "4")), len(pg) or 1))
        procs = []
        for k in range(n):
            name = f"rank-{BOOK}-{vol}-s{k}"
            cfg = {"name": name, "books": [vol], "snapshot": str(snap), "from": bench["from"], "to": bench["to"], "pages": pg[k::n],
                   "book_params": "keep", "match": "exact", "eval": bench["eval"], "variants": {"B": {"params": bench["params"]}}}
            y = ctx.work / f"{name}.yaml"
            y.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
            e = {**env, "GUJI_CACHE_DIR": str(ctx.work / "cache" / f"{BOOK}-s{k}"), "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
            log = open(ctx.work / f"run-{vol}-s{k}.log", "w", encoding="utf-8")
            procs.append((k, name, subprocess.Popen([guji, "exp", "run", str(y), "-w", str(ws), "--root", str(ctx.work / "exp"), "--jobs", "1",
                                                     "--no-mlflow", "--no-report", "--only", "B"], env=e, cwd=ws, stdout=log, stderr=subprocess.STDOUT)))
        bad = [k for k, _, pr in procs if pr.wait() != 0]
        if bad:
            raise RuntimeError(f"{vol} 分片 {bad} 跑失败（日志 {ctx.work}/run-{vol}-s*.log）")
        root = ctx.work / "exp" / f"rank-{BOOK}-{vol}" / "B" / vol            # 拼成一个根：context_rank 逐页链接，cell_shrink 用快照的
        (root / "context_rank").mkdir(parents=True, exist_ok=True)
        if not (root / "cell_shrink").exists():
            (root / "cell_shrink").symlink_to(snap / vol / "cell_shrink")
        for k, name, _ in procs:
            for f in (ctx.work / "exp" / name / "B" / vol / "context_rank").glob("p*.json"):
                (root / "context_rank" / f.name).unlink(missing_ok=True)
                (root / "context_rank" / f.name).symlink_to(f)
        runs[vol] = str(root)
    out = ctx.work / "rank-runs.json"
    out.write_text(json.dumps(runs, ensure_ascii=False), encoding="utf-8")
    return out


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    runs = json.loads(pred.read_text(encoding="utf-8"))
    items = [json.loads(l) for l in (_shard(ctx) / BOOK / "items.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    items = [it for it in items if str(it["anchor"]["book"]) in runs]
    m, rows = score_rank(items, {v: Path(p) for v, p in runs.items()})
    res = [{"id": r["id"], "ok": bool(r.get("rank_ok")), "layer": r["layer"], "rank_top": r.get("rank_top"), "img_top": r.get("img_top"),
            "truth": r["gold"], **({"cmp_skip": True} if r.get("missing") else {})} for r in rows]
    return BenchResult("decide-rank", ctx.book, sorted(runs), m, "b4_rank_top1", items=res, n=len(rows))


register(BenchSpec(
    id="decide-rank", title="第四步 4b context_rank 首选对金标（b4_rank_top1、伤害率、救回率）",
    steps=("context_rank",), owner="CV4", gold={BOOK: "decide-bench/context-rank"},
    needs=("gold", "config", "code", "raw", "glyph_lib", "models", "corpus", "torch"), primary="b4_rank_top1", run=run, score=score, cost="heavy",
    guards=(Guard("b4_rank_missing", "max", 10), Guard("b4_rank_harm", "max", 0.05),), suites=("decide",),
    item_key="id", item_ok="ok", plan=plan,
    args={"limit": "每册只跑前 N 页（冒烟；其余页的金标格记 missing）", "jobs": "并行 exp 进程数（缺省 4；每进程单线程，约 20 秒/页，史記三册 480 页 4 路约 40 分钟）"}))
