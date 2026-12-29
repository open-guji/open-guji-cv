"""decide：第四步定字（CV4 decide-bench，`eval/decide_bench/`）接统一接口（CV0 2026-11-28 样板，CV4 审）。

资源：`dataset`＝测试集仓根（`decide-bench/<集>/` bench.yaml＋items.jsonl，按 `ws` 分书）；`ws`＝已 `guji db pull` 的
工作区（册配置、书仓 `code/`、钉版字形库、模型、语料齐）。冻结快照（产物包）由 decide_bench.run 按 bench.yaml
的 label 取回并核 digest。参数：`--arg set=small|large`、`--arg layer=frozen|dyn`（dyn：取各册现行 main 包、按原图框重绑，
金标取 small＋large 两个集，`set` 不起作用）。

结果里除收尾口径外按子步分节：a4（对位）、b4（上下文）、c4（格况）、d4（字组），键前缀即节名；错因位置计数在 `errloc`。
`--arg d4=trace|compare`（只对 frozen small／large）加「d4 证据一致」一节，键前缀 `d4_ev_`：现役（读 3b）与参照（本地现算）的逐格一致率、
本地现算占比（按方法，再按没触发／备选列／版本不符／没有 3b 产物细分）、证据缺失率；口径见 `decide_bench/d4_evidence.py`。
`--arg set=rough`：并入原 rough_bench（粗校基准，dataset rough-bench，只有殿本 vol04–10），评分口径仍是 manager `exp.rough_bench`；
`wrong_admit` 在这个集里指**新增错放**（比冻结基线或 A/B 的 A 多出的有标签错放），送审率比基线高 0.2 个百分点以上算回归；旧入口
`scripts/eval_rough_bench.py` 留作别名。同模块还登记 `decide-gate`（decide_gate 的检出率与误报率）。

`--arg from=<步骤>`（只 frozen；缺省空＝分片自带起点 align_ref，行为不变）：把分片的起跑步提前到这一步，其后各小步都在本次代码上重算
（冻结包里该步之前的产物照用）。用来评第三步识字里缺省关的新信号，如 `from=glyph_ocr`（3f 外部单字 OCR）：B 臂 `--params` 打开
`glyph_ocr.enabled`、`glyph_candidate.enabled/ocr_fuse`、`glyph_analyzer.enabled`。`--arg from_b=<步骤>` 同上但**只作用于带 `--params` 的
B 臂**（`guji bench ab` 的 A 臂不带 params，仍从 align_ref 起，省掉 A 臂白跑 OCR）；`from` 与 `from_b` 不同给，也不与 `lib=heldout` 同给。
exp 对 `from…to` 里没打开的可选步骤也点名跑（如 glyph_vis 缺 glyph_near 全页失败），`decide_bench/env_check.optional_off_steps` 对这类「上游缺失」放行。
"""
from __future__ import annotations

import collections
import json
import re
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

from ..bench import DECIDE_STEPS
from ..bench import BenchCtx, BenchResult, BenchSkip, BenchSpec, Guard, register

SETS = ("small", "large")
NEW_SETS = ("qtw-new", "maijing")    # --set qtw-new：全唐文新册 031、046（金标稀疏，只跑有金标的页；不进 dyn／decide-groups 的 SETS）；maijing：脉经第 1 册测试集
#: 不在 small 里的书，缺省集按书取（护栏不带 --arg set，按这里落到本书的集；CV0 12-02：脉经接进 decide／decide-gate／decide-groups）
BOOK_SET = {"99k3i35yww": "maijing"}
GOLD = {b: f"decide-bench/{BOOK_SET.get(b, 'small')}" for b in ("988g3f0wsu", "995ejelvk0", "96mid1ogzk", "99k3i35yww")}
ROUGH = "rough"                       # --set rough：粗校基准（dataset rough-bench，只有殿本 vol04–10），并进 decide 的第三个集
ROUGH_BOOK = "96mid1ogzk"
REVIEW_TOL = 0.002                    # 粗校：正文送审率比冻结基线高出这么多算回归（同旧入口）
BOOKS = ("988g3f0wsu", "995ejelvk0", "96mid1ogzk", "99k3i35yww")
#: 书 id → dataset 分片里 anchor／bench.yaml 用的 ws 写法（殿本在 dataset 里是旧名 siku-zongmu，真 id 是 96mid1ogzk，11-28 CV2 指出）。
#: 分片的 ws 字段不改（历史金标、翻转清单、报告都按它），只在这里认。
DATASET_WS = {"96mid1ogzk": "siku-zongmu"}


def dws(book: str) -> str:
    return DATASET_WS.get(book, book)
OK = ("放对", "拦住·首选对")
_FOLD = [set("己已巳"), set("日曰")]          # 同 score.py：组内任一字算对


def _same(x, y) -> bool:
    return x == y or any(x in g and y in g for g in _FOLD)


def default_set(book: str) -> str:
    return BOOK_SET.get(book, "small")


def _shard(ctx: BenchCtx) -> Path:
    s = ctx.args.get("set", default_set(ctx.book))
    if s == ROUGH:
        return Path(ctx.res["dataset"]) / "rough-bench"
    if s not in SETS + NEW_SETS:
        raise ValueError(f"decide 的 set 只有 {SETS + NEW_SETS + (ROUGH,)}")
    return Path(ctx.res["dataset"]) / "decide-bench" / s


def _book_vols(shard: Path, book: str, vols: list) -> list[str]:
    b = yaml.safe_load((Path(shard) / "bench.yaml").read_text(encoding="utf-8"))
    if Path(shard).name == "rough-bench":        # 册是裸字符串、没有 ws，整个分片都是殿本
        return [str(v) for v in b["books"] if book == ROUGH_BOOK and (not vols or str(v) in vols)]
    return [str(x["vol"]) for x in b["books"] if x["ws"] == dws(book) and (not vols or str(x["vol"]) in vols)]


def plan(gold: Path, book: str, vols: list) -> dict:
    """册清单（small＋large 都算，manager 按它建钉版字形库）；不用原图，页是 None。"""
    out: dict = {}
    for s in SETS + NEW_SETS:
        p = Path(gold).parent / s
        if (p / "bench.yaml").exists():
            out.update({v: None for v in _book_vols(p, book, vols)})
    rp = Path(gold).parent.parent / "rough-bench"
    if (rp / "bench.yaml").exists():
        out.update({v: None for v in _book_vols(rp, book, vols)})
    return out


def _vols(ctx: BenchCtx) -> list[str]:
    return _book_vols(_shard(ctx), ctx.book, ctx.vols)


def _env(extra: dict | None = None) -> dict:
    # 文意 L2 编码器缺（没装 transformers／权重拉不到）时评测要报错，不能悄悄弃权量不出收益；GUJI_CV_L2_STRICT=0 可显式关
    return {"GUJI_CV_L2_STRICT": "1", **{k: v for k, v in os.environ.items() if k not in ("GUJI_ANTHROPIC_API_KEY", "GUJI_LLM_ONLINE")}, **(extra or {})}


D4_REF_PARAMS = {"char_decide": {"group_flow_near_from_3b": []}}      # d4=compare 的参照 A：看图方法判法结果全部本地现算


def _d4(ctx: BenchCtx) -> str:
    """`--arg d4=` ：空＝不做；`trace`＝只追踪判法结果来源（本地现算占比、证据缺失）；`compare`＝再跑一遍参照（全本地现算）做逐格一致。"""
    v = ctx.args.get("d4", "")
    if v not in ("", "trace", "compare"):
        raise ValueError("decide 的 d4 只有 trace｜compare")
    return v


def _d4_env(ctx: BenchCtx) -> dict:
    """追踪垫片（`decide_bench/d4_trace/sitecustomize.py`）进子进程的 PYTHONPATH，追踪文件写 work/d4-trace.jsonl。"""
    shim = Path(__file__).resolve().parents[1] / "decide_bench" / "d4_trace"
    py = os.environ.get("PYTHONPATH")
    return {"GUJI_D4_TRACE": str(ctx.work / "d4-trace.jsonl"), "PYTHONPATH": f"{shim}{os.pathsep}{py}" if py else str(shim)}


def _guji() -> str:
    return str(Path(sys.executable).with_name("guji"))


def _call(cmd: list, ctx: BenchCtx, log: str, env: dict | None = None) -> None:
    env = {**({"GUJI_DATASET_ROOT": str(ctx.res["dataset"])} if ctx.res.get("dataset") else {}), **(env or {})}   # 金标排除登记（gold-exclude）：分片被拷走时也找得到
    r = subprocess.run(cmd, env=_env(env), capture_output=True, text=True, check=False)
    (ctx.work / log).write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
    if r.returncode:
        tail = (r.stdout[-300:] + r.stderr[-300:]).strip()
        raise RuntimeError(f"decide-bench 跑失败（日志 {ctx.work}/{log}，退出码 {r.returncode}）：{tail}")


def _heldout(ctx: BenchCtx, shard: Path, ws: Path) -> tuple[Path, Path, dict]:
    """`--arg lib=heldout`：字形库副本里删掉 splits/testset.yaml 的测试册／页上的本书刻例，分片的起跑步改成 `glyph_match`
    （冻结包里的 3a 是用含测试页刻例的库出的，要在留出库上重跑才干净；3a 之前的产物照用冻结包）。只接 frozen 层、不带 d4 对照；
    副本放 `<work>/ws-heldout`，删掉的实例号写 `<work>/lib_holdout.json`，原工作区与中心库不动。Q9 12-04：脉经测试页本书刻例 2,679 例。"""
    from ..lib_holdout import heldout_glyph_db, test_scope
    if _d4(ctx) or ctx.args.get("set") == ROUGH:
        raise NotImplementedError("lib=heldout 只接 frozen 层的 small／large／maijing／qtw-new（不含 d4 对照、rough）")
    ts = Path(ctx.res["dataset"]) / "splits" / "testset.yaml"
    if not ts.is_file():       # 稀疏检出没带 splits/ 等：不是跑崩，按 skipped 报（manager #1767 修取数）
        raise BenchSkip(f"lib=heldout 要 dataset 的 splits/testset.yaml，没取到（{ts}）")
    whole, pages = test_scope(ts, ctx.book)
    if not whole and not pages:
        raise BenchSkip(f"testset.yaml 里没有 {ctx.book} 的 test 册页，留出无从谈起")
    from ...core import workspace as W
    old = os.environ.get("GUJI_WORKSPACE")
    os.environ["GUJI_WORKSPACE"] = str(ws)         # 库在哪由 workspace.glyph_db_path() 按分支／布局解析：main 在工作区里、实验分支在数据目录里
    try:
        src = W.glyph_db_path()
    finally:
        if old is None:
            os.environ.pop("GUJI_WORKSPACE", None)
        else:
            os.environ["GUJI_WORKSPACE"] = old
    dst = ctx.work / "glyph-heldout" / "glyph.db"
    n = heldout_glyph_db(src, dst, whole, pages)
    if not n:
        raise RuntimeError(f"留出没删到一条刻例（库 {src}，测试册 {sorted(whole)} 页 {len(pages)}）：结果不可信，不出分")
    env, removed = {"GUJI_GLYPH_DB": str(dst)}, {"glyph.db": n, "src": str(src)}
    hws = Path(ws)
    sh = ctx.work / "shard-heldout"
    if sh.exists():
        shutil.rmtree(sh)
    shutil.copytree(shard, sh)
    y = yaml.safe_load((sh / "bench.yaml").read_text(encoding="utf-8"))
    y["from"] = "glyph_match"
    (sh / "bench.yaml").write_text(yaml.safe_dump(y, allow_unicode=True), encoding="utf-8")
    (ctx.work / "lib_holdout.json").write_text(json.dumps(
        {"whole_vols": sorted(whole), "pages": len(pages), "removed": removed}, ensure_ascii=False), encoding="utf-8")
    return sh, hws, env


def _from_step(ctx: BenchCtx) -> str:
    """`--arg from=` 或 `from_b=`（后者只在带 params 的 B 臂生效）；空＝不改分片起点。"""
    a, b = ctx.args.get("from", ""), ctx.args.get("from_b", "")
    if a and b:
        raise ValueError("decide 的 from 与 from_b 不同给")
    step = a or (b if ctx.params else "")
    if not step:
        return ""
    from ...core.step import STEPS
    if step not in STEPS or STEPS[step].spec.id == "char_decide":
        raise ValueError(f"decide 的 from 要是 char_decide 之前的步骤 id：{step!r}")
    return step


def _with_from(ctx: BenchCtx, shard: Path, step: str) -> Path:
    """分片拷到 `<work>/shard-from`，bench.yaml 的 `from` 改成 `step`（原分片不动）。"""
    sh = ctx.work / "shard-from"
    if sh.exists():
        shutil.rmtree(sh)
    shutil.copytree(shard, sh)
    y = yaml.safe_load((sh / "bench.yaml").read_text(encoding="utf-8"))
    y["from"] = step
    (sh / "bench.yaml").write_text(yaml.safe_dump(y, allow_unicode=True), encoding="utf-8")
    return sh


def _params_upstream_of_start(params: dict, start: str) -> list[str]:
    """`--params` 里点名、但在起跑步 `start` **之前**的步骤（B7 12-05，Book）。

    decide bench 从分片起点（缺省 align_ref，`from`／`from_b`／`lib=heldout` 可提前）起只重跑其后各步，起点之前
    读冻结包里的产物：给 `glyph_match` 等上游步骤的参数不生效，旧行为是静默忽略、分数与不加参数一样。
    判「在起点之前」＝起点沿 consumes／optional_consumes 能反推到它（起点是它的后代）；只报确定无效的，不判不了的放行。"""
    from ...core.step import STEPS
    if start not in STEPS:
        return []
    prod: dict[str, set] = {sid: set(st.spec.produces) for sid, st in STEPS.items()}
    def ups(sid: str) -> set[str]:
        wants = {*STEPS[sid].spec.consumes, *STEPS[sid].spec.optional_consumes}
        return {o for o, k in prod.items() if o != sid and k & wants}
    seen, stack = set(), [start]
    while stack:
        for u in ups(stack.pop()):
            if u not in seen:
                seen.add(u)
                stack.append(u)
    seen.discard(start)
    return sorted(k for k in (params or {}) if k in seen)


def _check_params_reach(ctx: BenchCtx, shard: Path, start: str) -> None:
    """`--params` 点名了起跑步之前的步骤就报错，不静默忽略。"""
    if not ctx.params:
        return
    start = start or str(yaml.safe_load((Path(shard) / "bench.yaml").read_text(encoding="utf-8")).get("from") or "")
    bad = _params_upstream_of_start(ctx.params, start)
    if bad:
        raise ValueError(
            f"--params 里的 {'、'.join(bad)} 在起跑步 {start} 之前，decide bench 读冻结包里的上游产物，这些参数不会生效。"
            f"要评它们：加 --arg from_b={bad[0]}（B 臂从该步重算）；或改用整册体检 read-3a-vol（glyph_match）")


def run(ctx: BenchCtx) -> Path:
    here = Path(__file__).resolve().parents[1] / "decide_bench"
    layer = ctx.args.get("layer", "frozen")
    if ctx.args.get("set") == ROUGH:
        return _run_rough(ctx)
    if ctx.params and (layer != "frozen" or d4_on(ctx)):
        raise NotImplementedError("params 只接 frozen 层的 small／large（不含 d4 对照）；dyn 层与 d4 对照 run 只跑现行")
    if layer == "dyn":
        ds = Path(ctx.res["dataset"]) / "decide-bench"
        shards = [ds / s for s in SETS if (ds / s / "bench.yaml").exists()]
        vols = sorted({v for s in shards for v in _book_vols(s, ctx.book, ctx.vols)})
        if not vols:
            raise LookupError("no_gold")
        cmd = [sys.executable, str(here / "dyn.py")] + sum([["--shard", str(s)] for s in shards], []) + [
            "--ws", f"{dws(ctx.book)}={ctx.res['ws']}", "--work", str(ctx.work), "--name", "dyn", "--books", ",".join(vols),
            "--guji", _guji()]
        _call(cmd, ctx, "dyn.log")
        return ctx.work / "dyn.jsonl"
    if layer != "frozen":
        raise ValueError("decide 的 layer 只有 frozen｜dyn")
    vols = _vols(ctx)
    if not vols:
        raise LookupError("no_gold")
    shard, ws = _shard(ctx), Path(ctx.res["ws"])
    ho_env: dict = {}
    if ctx.args.get("lib", "current") == "heldout":
        if ctx.args.get("from") or ctx.args.get("from_b"):
            raise NotImplementedError("lib=heldout 已把起跑步固定在 glyph_match，不能再给 from／from_b")
        shard, ws, ho_env = _heldout(ctx, shard, ws)
    elif _from_step(ctx):
        if _d4(ctx):
            raise NotImplementedError("from／from_b 不接 d4 对照（d4 对照两臂都按分片起点跑）")
        shard = _with_from(ctx, shard, _from_step(ctx))
    _check_params_reach(ctx, shard, "glyph_match" if ho_env else "")
    cmd = [sys.executable, str(here / "run.py"), "--shard", str(shard), "--ws", f"{dws(ctx.book)}={ws}",
           "--work", str(ctx.work), "--name", "bench", "--books", ",".join(vols), "--no-warm-check", "--guji", _guji()]
    if ctx.args.get("group_pages"):          # decide-groups：只跑组内格最多的 N 页（抽样，压耗时）
        cmd += ["--group-pages", str(int(ctx.args["group_pages"]))]
    # strict_uid 不再传给 run.py（12-03 GM2 实跑：run.py 一见缺口就退出码 2，bench 整跑崩、出不了 uid_gap_pages）：
    # run.py 缺省只提醒并写 uid_gaps-*.json，score 把缺口页数记进 metrics.uid_gap_pages，strict_uid 只决定可信门判不判 failed。
    if ctx.args.get("set", default_set(ctx.book)) == "qtw-new":      # 金标稀疏：只跑有金标的页，score 也只对这些页打分
        cmd += ["--gold-pages"]
    if ctx.params:     # ab 的 B 臂：只跑加了参数的变体（A 臂是另一次不带 params 的 run），产物当 A 打分
        _call(cmd + ["--params", json.dumps(ctx.params), "--b-only"], ctx, "run.log")
        _group_check(ctx, vols)
        return ctx.work / "bench-A.jsonl"
    d4 = _d4(ctx)
    if d4 == "compare":     # P＝参照（全本地现算），Q＝现役（缺省读 3b）；打分、人裁核对都按现役 Q
        pa, pb = D4_REF_PARAMS, {}
        cfg = _shard(ctx) / "d4_3b_config.json"     # 分片自带 3b 方法配法（册配置里没挂 3b 方法的书，如全唐文新册，现役也是全本地现算，对照无意义）
        if cfg.exists():
            c = json.loads(cfg.read_text(encoding="utf-8"))
            base = {"glyph_near": c["glyph_near"], "char_decide": dict(c["char_decide"])}
            pa = {**base, "char_decide": {**base["char_decide"], "group_flow_near_from_3b": []}}
            pb = {**base, "char_decide": {**base["char_decide"], "group_flow_near_from_3b": c["from3b"]}}
        _call(cmd + ["--params-a", json.dumps(pa), "--params", json.dumps(pb)], ctx, "run.log", _d4_env(ctx))
        _group_check(ctx, vols, "Q")
        return ctx.work / "bench-B.jsonl"
    _call(cmd, ctx, "run.log", {**(_d4_env(ctx) if d4 else {}), **ho_env} or None)
    _group_check(ctx, vols)
    return ctx.work / "bench-A.jsonl"


def d4_on(ctx: BenchCtx) -> bool:
    return bool(_d4(ctx))


def _group_check(ctx: BenchCtx, vols: list[str], variant: str = "A") -> None:
    """d4 的「人裁核对」一节（原 manager `guji groups status` 的口径）：放行、非人裁通道、`char-groups/labels/unified.jsonl` 里有人裁字的格，
    放行字与人裁字不同记 mismatch，人裁字不在本组里记 drift（格号漂移，不算放错）。读本次产物，写 `group-check.json`；
    缺数据（没有 unified.jsonl、manager 不在环境里）就不写，score 里这几个键为 None，不假装通过。"""
    labels = Path(ctx.res["dataset"]) / "char-groups" / "labels" / "unified.jsonl"
    if not labels.exists():
        return
    try:
        from guji_manager.eval import group_status as GS     # noqa: PLC0415 —— 口径在 manager，不复制
    except ImportError:
        return
    prods = [ctx.work / "exp" / f"bench-{dws(ctx.book)}-{v}" / variant for v in vols]
    d = GS.collect([p for p in prods if p.exists()], labels, None)
    tot: dict = {}
    mism: list = []
    for g in d["groups"].values():
        for k in ("checked", "mismatch", "drift"):
            tot[k] = tot.get(k, 0) + g["total"].get(k, 0)
        mism += g["mismatch"]
    (ctx.work / "group-check.json").write_text(json.dumps({**tot, "mismatch_cells": mism}, ensure_ascii=False, indent=1), encoding="utf-8")


def group_check_metrics(path: Path) -> dict:
    """`group-check.json` → d4_human_*；文件不在＝None（缺数据）。同一格可属多组，计数是「组×格」。"""
    if not Path(path).exists():
        return {"d4_human_checked": None, "d4_human_mismatch": None, "d4_human_drift": None, "d4_human_mismatch_real": None}
    g = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"d4_human_checked": g["checked"], "d4_human_mismatch": g["mismatch"], "d4_human_drift": g["drift"],
            "d4_human_mismatch_real": g["mismatch"] - g["drift"]}


def _run_rough(ctx: BenchCtx) -> Path:
    """粗校基准：借 manager 的 `exp.rough_bench.run`（`guji bench` 在 manager 环境里跑，必能 import）。

    有 `ctx.params`（A/B）时基线 A＋变体 B 都跑，B 的新增错放是回归；没有就只跑现行，和冻结基线 report.json 比。"""
    if ctx.book != ROUGH_BOOK:
        raise LookupError("no_gold")
    if ctx.args.get("layer", "frozen") != "frozen":
        raise ValueError("粗校基准只有 frozen 层")
    from guji_manager.exp import rough_bench as RB     # noqa: PLC0415 —— 评分口径在 manager 里，不复制
    shard = _shard(ctx)
    variants = {"B": {"params": ctx.params}} if ctx.params else None
    _fetch_rough_snapshots(RB.load_bench(shard), ctx.work / "snap", str(ctx.res["ws"]))
    res = RB.run(shard, ctx.work / "snap", ws=str(ctx.res["ws"]), variants=variants, root=ctx.work / "exp",
                 jobs=int(ctx.args.get("jobs", 2)), name="rough", log=print)
    base = shard / "report.json"
    res["frozen_baseline"] = json.loads(base.read_text(encoding="utf-8")) if base.exists() else None
    out = ctx.work / "rough.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _fetch_rough_snapshots(bench: dict, snap: Path, ws: str) -> None:
    """冻结包缺哪册就按 bench.yaml 的标签取哪册。manager 的 `rough_bench.ensure_snapshot` 还在调已搬走的 `python -m open_guji_cv products`，
    所以这里先取好（同 decide_bench/run.py 的取法），`RB.run` 里的 ensure_snapshot 见到就跳过。"""
    for vol, label in bench["snapshot_packs"].items():
        if any((Path(snap) / vol / s).is_dir() for s in ("char_decide", "seed_admit")):
            continue
        r = subprocess.run([_guji(), "products", "pack", "fetch", vol, "-w", ws, "--label", label, "--to", str(snap)],
                           env=_env(), capture_output=True, text=True, check=False, cwd=ws)
        if r.returncode:
            raise RuntimeError(f"取粗校快照 {vol}←{label} 失败：{(r.stdout + r.stderr)[-300:]}")


def rough_metrics(res: dict) -> tuple[dict, list[str]]:
    """粗校结果 → decide 口径的指标。`wrong_admit`＝**新增**错放（现行比冻结基线／变体比 A 多出来的有标签错放，必须 0）；
    基线本来就错的格另报 `known_wrong`。返回（指标，回归原因）。"""
    vs = res["variants"]
    names = list(vs)
    cur = vs[names[-1]]
    if len(names) > 1:                                    # A/B：B 对 A
        ref = vs[names[0]]
        new = list(cur.get("new_wrong") or [])
        diff = cur.get("review_rate_diff")
    else:                                                 # 现行对冻结基线
        fb = (res.get("frozen_baseline") or {}).get("variants", {}).get("A") or {}
        ref = fb
        # 没有冻结基线（report.json 还没建）：这次就是建基线，错放全算「已知」，不报新增
        new = sorted(set(cur["wrong_cells"]) - set(fb.get("wrong_cells") or [])) if fb else []
        diff = None if not fb or fb.get("review_rate_body") is None or cur["review_rate_body"] is None \
            else round(cur["review_rate_body"] - fb["review_rate_body"], 6)
    labels = res.get("labels") or 0
    m = {"wrong_admit": len(new), "new_wrong_cells": new, "known_wrong": cur["wrong_admits"] - len(new),
         "review_rate_body": cur["review_rate_body"], "review_rate_diff": diff, "cells_body": cur["cells_body"],
         "labelled_judged": cur["labelled_judged"], "label_drift": cur["label_drift"], "label_missing": cur["label_missing"],
         "missing": cur["label_missing"], "missing_rate": round(cur["label_missing"] / labels, 4) if labels else 1.0,
         "baseline_found": bool(ref)}
    why = []
    if new:
        why.append(f"新增错放 {len(new)} 格")
    if diff is not None and diff > REVIEW_TOL:
        why.append(f"正文送审率 +{diff:.4%}（上限 {REVIEW_TOL:.2%}）")
    return m, why


def _score_rough(ctx: BenchCtx, pred: Path) -> BenchResult:
    res = json.loads(pred.read_text(encoding="utf-8"))
    m, why = rough_metrics(res)
    items = [{"id": k, "ok": False, "outcome": "放错字", "known": k not in m["new_wrong_cells"]} for k in
             res["variants"][list(res["variants"])[-1]]["wrong_cells"]]
    r = BenchResult("decide", ctx.book, _vols(ctx), m, "wrong_admit", items=items, n=res.get("labels", 0),
                    reason="；".join(why))
    if why:
        r.status = "regressed"      # 送审率回归不在 guards 里（对别的集没有这个键，会判 unverified），这里直接定
    return r


def _gold_key(it: dict) -> str:
    a = it.get("anchor") or {}
    return a.get("key_at_freeze") or f"{a.get('book')}:{a.get('page')}:{a.get('col')}:{a.get('slot')}"


def cell_state_metrics(work: Path, gold_path: Path) -> dict | None:
    """4c 格况精确率／召回：本次 `cell_state` 产物对 decide-bench/cell-state 金标（char／non_char）。
    产物状态 char 之外（occluded／seal 等）都算「判无字」。char 召回必须为 1（有字判无字＝漏字）。
    `c4_state_char_recall_covered`：同口径但「occluded 且证据带对位默认字」（字在印下面）也算字；殿本 vol01 卷首页「欽定四庫全書總目卷一」整列即此类。
    金标格不在本次产物里记 `c4_state_missing`，不进分母。没有金标或没有产物 → None。"""
    gold_path = Path(gold_path)
    if not gold_path.exists():
        return None
    gold = {}
    boxed: list[dict] = []                                          # 0.2.0 起的人标格：只有原图框（页号＋bbox），无槽号，下面按框 IoU 绑格
    for ln in gold_path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            it = json.loads(ln)
            a = it.get("anchor") or {}
            if a.get("bbox") and not a.get("key_at_freeze") and a.get("slot") is None:
                boxed.append(it)
                continue
            gold[_gold_key(it)] = (it.get("expected") or {}).get("state")
    pred: dict[str, str] = {}
    covered: set[str] = set()                                       # 被印压（occluded）但证据里带对位默认字的格：字在印下面
    for f in Path(work).glob("exp/*/A/*/cell_state/p*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8")).get("cell_state") or {}
        except Exception:                                                                       # noqa: BLE001
            continue
        for c in d.get("cells") or []:
            pred[c["id"]] = c.get("state")
            if c.get("state") == "occluded" and ((c.get("evidence") or {}).get("occluded") or {}).get("default"):
                covered.add(c["id"])
    if not pred:
        return None
    rate = lambda a, b: round(a / b, 4) if b else None                                          # noqa: E731
    ch = [k for k, s in gold.items() if s == "char" and k in pred]
    nc = [k for k, s in gold.items() if s == "non_char" and k in pred]
    ch_ok = sum(1 for k in ch if pred[k] == "char")
    ch_cov = sum(1 for k in ch if pred[k] == "char" or k in covered)
    nc_hit = sum(1 for k in nc if pred[k] != "char")
    called_nc = [k for k in gold if k in pred and pred[k] != "char"]                            # 判无字且有金标的格
    return {**_boxed_state_metrics(work, boxed, pred, covered),
            "c4_state_char_n": len(ch), "c4_state_char_recall": rate(ch_ok, len(ch)),
            "c4_state_char_recall_covered": rate(ch_cov, len(ch)),          # occluded 且带对位默认字的也算字（印压字；11-29 CV0 定，只改口径不动算法）
            "c4_state_covered_char_n": sum(1 for k in ch if pred[k] != "char" and k in covered),
            "c4_state_nonchar_n": len(nc), "c4_state_nonchar_recall": rate(nc_hit, len(nc)),
            "c4_state_nonchar_precision": rate(sum(1 for k in called_nc if gold[k] == "non_char"), len(called_nc)),
            "c4_state_missing": sum(1 for k in gold if k not in pred),
            "c4_state_missed_char_ids": [k for k in ch if pred[k] != "char"][:20]}


def _box_iou(p, q) -> float:
    ix = max(0.0, min(p[2], q[2]) - max(p[0], q[0]))
    iy = max(0.0, min(p[3], q[3]) - max(p[1], q[1]))
    u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - ix * iy
    return ix * iy / u if u > 0 else 0.0


def _boxed_state_metrics(work: Path, boxed: list[dict], pred: dict[str, str], covered: set[str]) -> dict:
    """4c 人标格（金标 0.2.0，按页号＋原图框锚定）的分层召回；框用现行 `row_segment` 的 `quad_page` 以 IoU≥0.5（次优 <0.2）绑格。

    金标 `expected.state`：`seal`（人认印章）、`occluded_char`（人认被印／墨压但字可辨，算字）、`char`（人认干净有字）。
    取值只看机器的判法，不改任何判定：
    - `c4_h_seal_recall`：人认印章的格机器也判 seal；
    - `c4_h_press_flagged`：人认「压」的格里，机器判 occluded／seal（有标记）的比例，按层分（`_occ`＝机器判过 occluded 的层，`_rand`＝随机有字层）；
      随机层按 `stratum_weight` 加权出全册估计（`c4_h_rand_press_rate_w`：人认压的格占随机有字格的加权比例）；
    - `c4_h_press_missed_ids`：人认「压」但机器判 char 的漏检格（不致漏字）。
    绑不上的格记 `c4_h_unbound`，不进分母。没有人标格返回空字典。"""
    if not boxed:
        return {}
    cells: dict[tuple[str, int], list[tuple[str, list[float]]]] = {}
    for f in Path(work).glob("exp/*/A/*/row_segment/p*.json"):
        vol, page = f.parent.parent.name, int(f.stem[1:])
        try:
            cols = json.loads(f.read_text(encoding="utf-8"))["cells"]["columns"]
        except Exception:                                                                       # noqa: BLE001
            continue
        out = []
        for col in cols:
            for cl in col.get("cells") or []:
                q = cl.get("quad_page")
                if q and cl.get("kind") not in ("blank", None):
                    xs, ys = [x[0] for x in q], [x[1] for x in q]
                    out.append((f"{vol}:{page}:{col['col']}:{cl['slot']}{cl.get('sub') or ''}", [min(xs), min(ys), max(xs), max(ys)]))
        cells[(vol, page)] = out
    layers: dict[str, list[tuple[str, str, float]]] = {}          # 层 → [(格 id, 机器状态, 权重)]
    unbound = 0
    for it in boxed:
        a, ex = it.get("anchor") or {}, it.get("expected") or {}
        verdict = ex.get("human_verdict") or ex.get("state")
        vn = lambda v: re.sub(r"\D", "", str(v)).lstrip("0")                                   # noqa: E731  册名 vol01／01 → 1
        vols = [v for (v, pg) in cells if pg == int(a["page"]) and vn(v) == vn(a.get("book"))]
        cand = sorted(((_box_iou(a["bbox"], b), k) for v in vols for k, b in cells[(v, int(a["page"]))]), reverse=True)
        if not cand or cand[0][0] < 0.5 or (len(cand) > 1 and cand[1][0] >= 0.2) or cand[0][1] not in pred:
            unbound += 1
            continue
        st = pred[cand[0][1]]
        layer = str(it.get("stratum") or "").rsplit("-", 1)[-1]
        layers.setdefault(f"{layer}:{verdict}", []).append((cand[0][1], st, float(it.get("stratum_weight") or 1.0)))
    rate = lambda a, b: round(a / b, 4) if b else None                                          # noqa: E731
    seal = layers.get("seal:seal", [])
    occ_press = layers.get("occluded:pressed", [])
    rnd_press = layers.get("char_rand:pressed", [])
    rnd_ok = layers.get("char_rand:ok", [])
    w = lambda xs: sum(x[2] for x in xs)                                                        # noqa: E731
    return {
        "c4_h_seal_n": len(seal), "c4_h_seal_recall": rate(sum(1 for x in seal if x[1] == "seal"), len(seal)),
        "c4_h_occ_n": len(occ_press), "c4_h_occ_flagged": rate(sum(1 for x in occ_press if x[1] != "char"), len(occ_press)),
        "c4_h_rand_ok_n": len(rnd_ok), "c4_h_rand_ok_flagged": sum(1 for x in rnd_ok if x[1] != "char"),
        "c4_h_rand_press_n": len(rnd_press), "c4_h_rand_press_flagged": sum(1 for x in rnd_press if x[1] != "char"),
        "c4_h_rand_press_rate_w": rate(w(rnd_press), w(rnd_press) + w(rnd_ok)),
        "c4_h_press_missed_ids": [x[0] for x in rnd_press + occ_press if x[1] == "char"],
        "c4_h_unbound": unbound,
    }


def lm_coverage(work: Path) -> dict | None:
    """4b 填空模型（context_rank）有没有真跑：数本次产物里各格的 `ran`／`why`，只作信息，**不影响 b4_context_precision**
    （它读 context_decide 的 gated_ngram＋裁定缓存，不用 SIKU-BERT；context_rank 缺省关、无下游读它，2026-11-28 GM2 查实）。
    要量模型本身得另加按 context_rank 首选对金标的指标。没有 context_rank 产物（步没开）→ None。"""
    n_ran = n_nolm = n_nomask = 0
    seen = False
    for f in Path(work).glob("exp/*/A/*/context_rank/p*.json"):
        seen = True
        try:
            d = json.loads(f.read_text(encoding="utf-8")).get("context_rank") or {}
        except Exception:                                                                       # noqa: BLE001
            continue
        for c in d.get("columns") or []:
            for r in c.get("chars") or []:
                if r.get("ran"):
                    n_ran += 1
                elif r.get("why") == "no_lm":
                    n_nolm += 1
                elif r.get("why") == "no_mask":
                    n_nomask += 1
    if not seen:
        return None
    need = n_ran + n_nolm + n_nomask                                       # 需要模型而没有 `same`／`pool<2` 的格
    return {"b4_lm_ran_cells": n_ran, "b4_lm_missing_cells": n_nolm, "b4_lm_no_mask_cells": n_nomask,
            "b4_lm_ran_rate": round(n_ran / need, 4) if need else None}


def _sections(rows: list[dict]) -> dict:
    """子步分节指标（读 score.py 写进每格的子步属性；没有子步属性的旧结果这些键为 None）。"""
    if not rows or "a4" not in rows[0]:
        return {}
    n = len(rows)
    rate = lambda a, b: round(a / b, 4) if b else None
    cx = [r for r in rows if r.get("ctx_char") and r.get("ctx_src") == "context"]
    cx_ok = sum(1 for r in cx if _same(r["ctx_char"], r["truth"]))
    grp = [r for r in rows if r.get("group_mode")]
    return {
        "a4_misaligned": sum(1 for r in rows if r["a4"] == "错位"), "a4_misaligned_rate": rate(sum(1 for r in rows if r["a4"] == "错位"), n),
        "b4_context_n": len(cx), "b4_context_precision": rate(cx_ok, len(cx)),
        "c4_missed_char": sum(1 for r in rows if r.get("c4_flag")),
        "c4_marked_admitted": sum(1 for r in rows if r.get("c4_mark") and not r.get("c4_flag")),
        "c4_excluded_in": sum(1 for r in rows if r.get("c4_excl")),
        "d4_group_n": len(grp), "d4_group_wrong_admit": sum(1 for r in grp if r["outcome"] == "放错字"),
        "d4_group_wrong": sum(1 for r in grp if r["outcome"] in ("放错字", "拦住·首选错")),
        "final_top1_ok": rate(sum(1 for r in rows if r["outcome"] in ("放对", "放成异体", "拦住·首选对")), n),
        "errloc": dict(collections.Counter(r["errloc"] for r in rows if r.get("errloc") not in (None, "—"))),
    }


def _d4_section(ctx: BenchCtx) -> dict:
    """d4 证据一致一节（`--arg d4=trace|compare`，CV4 11-28；口径与做法见 `decide_bench/d4_evidence.py`）。没开＝不出这些键。"""
    d4 = _d4(ctx)
    if not d4:
        return {}
    from ..decide_bench import d4_evidence as E
    vols = _vols(ctx)
    root = lambda v: ctx.work / "exp" / f"bench-{dws(ctx.book)}-{v}"       # noqa: E731
    act = [root(v) / ("Q" if d4 == "compare" else "A") / v for v in vols]
    ref = [root(v) / "P" / v for v in vols] if d4 == "compare" else []
    return E.d4_metrics(ref, act, ctx.work / "d4-trace.jsonl")


def _l2_section(ctx: BenchCtx) -> dict:
    """文意 L2 编码器缺失计数（`l2_unavailable` 必须 0）；只读 A 层产物，没产物＝不出键。"""
    from ..decide_bench import d4_evidence as E
    roots = [r for r in (ctx.work / "exp" / f"bench-{dws(ctx.book)}-{v}" / "A" / v for v in _vols(ctx)) if r.exists()]
    return E.l2_metrics(roots) if roots else {}


def _uid_gap_metrics(ctx: BenchCtx, pred: Path) -> dict:
    """run.py 写的 `uid_gaps-<名字>.json`（{ws/册/变体: [缺口页…]}）→ metrics.uid_gap_pages（缺口页数，应 0）、uid_gap_strict（本次是否带 strict_uid，
    可信门只在 strict 时判 failed，避免没打开检查的旧基线一夜全红）。没写文件＝没缺口。"""
    n = 0
    try:
        base = Path(pred).parent
        for f in sorted([*base.glob("uid_gaps-*.json"), *base.glob("*/uid_gaps-*.json")]):   # decide-groups 在各金标集子目录
            n += sum(len(v) for v in json.loads(f.read_text(encoding="utf-8")).values())
    except (OSError, ValueError):
        pass
    return {"uid_gap_pages": n, "uid_gap_strict": bool(ctx.args.get("strict_uid"))}


def uid_gone_metrics(work: Path) -> dict:
    """run.py 两段走（bench 副本 advance，GUJI_BENCH_UID_ADVANCE=1）写的 `uid_gone-<名字>.json` → metrics：
    `uid_gone_ruled`（advance 后旧 u 接不上、且挂了人裁／AI 裁定／钉子的格数，应 0；>0 可信门判 failed、promote 拒升）、
    `uid_gone_ruled_cells`（前 50 个：u、页、引用它的裁定文件）、`uid_gone_cells`／`uid_new_cells`（只给人看）。
    没两段走（没这个文件）返回空，不出这几个键。decide-gate、decide-groups 也用（groups 的文件在各金标集子目录）。"""
    files = sorted([*Path(work).glob("uid_gone-*.json"), *Path(work).glob("*/uid_gone-*.json")])
    if not files:
        return {}
    gone = new = 0
    ruled: list = []
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for key, rec in d.items():
            gone += int(rec.get("gone") or 0)
            new += int(rec.get("new") or 0)
            ruled += [{**x, "vol": key} for x in rec.get("ruled") or []]
    return {"uid_gone_ruled": len(ruled), "uid_gone_ruled_cells": ruled[:50], "uid_gone_cells": gone, "uid_new_cells": new}


def _wrong_cells_metrics(rows: list, cap: int = 100, origin_info: dict | None = None) -> tuple[dict, dict]:
    """（metrics 数值键, result.extra 明细）——放错字格的格键（≤cap，超出截断，总数在 metrics.wrong_admit_list_total）＋
    按金标来源 label_origin／层分档的各 outcome 计数（12-22 CV4；放法按 CV0 10:16Z：列表和嵌套分档放 extra，metrics 只放数值）。
    目的：以后不必重放就能对账错放格，并把真人点（label_origin=human）与 AI 看图／模型判分开报。
    `wrong_admit_detail`：{格键: [金标字, 放行字, 规则, errloc, 来源, 备选列换号前的产物原号（没换＝None）, 该格产物证据摘要（JSON 串，≤900 字）]}，不放图和上下文；`by_stratum` 层名只留前 60 字。
    12-22 CV0 10:45Z：再按「写入者」(`gold_origin.classify`：model／human／unknown／unresolved) 分开——有些模型写的裁定标成 level=human，
    原数据不改，读口分开。metrics：gold_{model,human,unknown,unresolved}_total、wrong_admit_nomodel_total（去掉模型写的格后的放错字数，
    unknown 与 unresolved 仍在内、另有个数）；11:08Z 起再加「待查」档（pending：提交人像模型、书线未确认，不能当真人）：gold_pending_total、
    wrong_admit_nomodelpending_total（去掉模型＋待查）。三个数并列：全部＝wrong_admit，去掉模型＝wrong_admit_nomodel_total，去掉模型＋待查＝
    wrong_admit_nomodelpending_total。extra：by_src、wrong_admit_model_list、wrong_admit_pending_list、gold_origin（名单文件／sha／错误）。
    名单没读到时 gold_unresolved_total＝全部格数、两个去掉口径都＝None（未区分，不是 0）。"""
    wrong = [r for r in rows if r.get("outcome") == "放错字"]

    def tab(key):
        out: dict = {}
        for r in rows:
            k = str(key(r) or "未标")[:60]
            out.setdefault(k, collections.Counter())[r["outcome"]] += 1
        return {k: dict(v) for k, v in sorted(out.items())}
    srcs = collections.Counter(r.get("src") or "unknown" for r in rows)
    unresolved = srcs.get("unresolved", 0) > 0
    extra = {"wrong_admit_list": [r["id"] for r in wrong[:cap]],
             "wrong_admit_detail": {r["id"]: [r.get("truth"), r.get("algo"), r.get("rule"), r.get("errloc"), r.get("origin"), r.get("alt_from"), r.get("ev_note")] for r in wrong[:cap]},
             "by_origin": tab(lambda r: r.get("origin")), "by_stratum": tab(lambda r: r.get("stratum")),
             "by_src": tab(lambda r: r.get("src")), "by_src_sub": tab(lambda r: r.get("src_sub")),
             "wrong_admit_model_list": [r["id"] for r in wrong if r.get("src") == "model"][:cap],
             "wrong_admit_pending_list": [r["id"] for r in wrong if r.get("src") == "pending"][:cap],
             "gold_origin": origin_info or {"error": "没有 gold_origin.json（score 没写）：金标来源未区分"}}
    m = {"wrong_admit_list_total": len(wrong),
         "gold_model_total": srcs.get("model", 0), "gold_human_total": srcs.get("human", 0),
         "gold_pending_total": srcs.get("pending", 0), "gold_unknown_claimed_total": sum(1 for r in rows if r.get("src_sub") == "claimed"),   # unknown 里「自称人裁、未证实」（GM2 11:19Z；四档口径下并进不明，明细单数）
         "gold_unknown_total": srcs.get("unknown", 0), "gold_unresolved_total": srcs.get("unresolved", 0),
         "wrong_admit_nomodel_total": None if (unresolved or origin_info is None) else sum(1 for r in wrong if r.get("src") != "model"),
         "wrong_admit_nomodelpending_total": None if (unresolved or origin_info is None) else sum(1 for r in wrong if r.get("src") not in ("model", "pending"))}
    return m, extra


def _policy_section(rows: list) -> tuple[dict, dict]:
    """从 gold 行里的 `pol_*` 字段（来自 `char_decide` 的 `evidence.decision_trace`）汇总策略引擎统计。

    `metrics` 只放扁平数值／单层计数（`policy_traced`、`policy_agree`、`policy_1_to_0`、`policy_0_to_1`、
    `policy_1_to_0_reason`、`policy_0_to_1_reason`）；逐原因 × outcome 查准矩阵放 `result.extra['policy_audit']`。
    无 `decision_trace` 时返回空 dict，不改变旧版产出。
    """
    traced = [r for r in rows if r.get("pol_mode")]
    if not traced:
        return {}, {}
    modes = collections.Counter(str(r["pol_mode"]) for r in traced)
    agree = sum(1 for r in traced if r.get("pol_compat") == r.get("pol_shadow"))
    r_1to0: collections.Counter = collections.Counter()
    r_0to1: collections.Counter = collections.Counter()
    out_1to0: dict[str, collections.Counter] = {}
    out_0to1: dict[str, collections.Counter] = {}
    for r in traced:
        comp, shad = r.get("pol_compat"), r.get("pol_shadow")
        reason = str(r.get("pol_reason") or "unknown")
        oc = str(r.get("outcome") or "unknown")
        if comp is True and shad is False:
            r_1to0[reason] += 1
            out_1to0.setdefault(reason, collections.Counter())[oc] += 1
        elif comp is False and shad is True:
            r_0to1[reason] += 1
            out_0to1.setdefault(reason, collections.Counter())[oc] += 1
    metrics = {
        "policy_traced": len(traced),
        "policy_agree": agree,
        "policy_1_to_0": sum(r_1to0.values()),
        "policy_0_to_1": sum(r_0to1.values()),
        "policy_1_to_0_reason": dict(sorted(r_1to0.items())),
        "policy_0_to_1_reason": dict(sorted(r_0to1.items())),
    }
    extra = {
        "policy_audit": {
            "modes": dict(sorted(modes.items())),
            "1_to_0_by_reason_outcome": {k: dict(sorted(v.items())) for k, v in sorted(out_1to0.items())},
            "0_to_1_by_reason_outcome": {k: dict(sorted(v.items())) for k, v in sorted(out_0to1.items())},
        }
    }
    return metrics, extra


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    if ctx.args.get("set") == ROUGH:
        return _score_rough(ctx, pred)
    all_rows = [json.loads(l) for l in pred.read_text(encoding="utf-8").splitlines() if l.strip()]
    from ..decide_bench.ruling_cover import split_rows
    rows, cover = split_rows(all_rows)         # 主分只算没被裁定覆盖的格；覆盖档单报（CV0 12-01）
    c = collections.Counter(r["outcome"] for r in rows)
    n = len(rows) or 1
    adm = c["放对"] + c["放成异体"] + c["放错字"]
    rv = c["拦住·首选对"] + c["拦住·首选错"]
    _go = Path(pred).parent / "gold_origin.json"
    _wc = _wrong_cells_metrics(rows, origin_info=json.loads(_go.read_text(encoding="utf-8")) if _go.is_file() else None)
    _pol_m, _pol_e = _policy_section(rows)
    m = {"human_leak": None if (all_rows and "leak" not in all_rows[0]) else sum(1 for r in all_rows if r.get("leak")),     # 金标格上被评产物走人裁来源的格数（评测应 0；CV0 的可信门读它；按人判来源计，不分档）
         "human_leak_cells": [{"id": r["id"], "why": r["leak"]} for r in all_rows if r.get("leak")][:50],
         "by_covered": cover,
         **_uid_gap_metrics(ctx, pred), **uid_gone_metrics(Path(pred).parent),
         "fallback_cells": sum(1 for r in all_rows if r.get("fallback")),     # 读的是旧 seed_admit 而非 char_decide 的格数（应 0；>0 不是现行收尾的分）
         "wrong_admit": c["放错字"], "variant_admit": c["放成异体"], "wrong_admit_loose_variant": sum(1 for r in rows if r.get("loose_variant")), "canon_flip_cells": [{"id": r["id"], "flip": r["canon_flip"]} for r in rows if r.get("canon_flip")][:100], "admit_rate": round(adm / n, 4),
         "review_top1_ok": round(c["拦住·首选对"] / rv, 4) if rv else None, "missing": c["缺格"],
         "missing_rate": round(c["缺格"] / n, 4),
         "outcomes": dict(c), **_sections(rows), **group_check_metrics(pred.parent / "group-check.json"), **_d4_section(ctx), **_l2_section(ctx),
         **_wc[0], **_pol_m}
    items = [{"id": r["id"], "ok": r["outcome"] in OK, "outcome": r["outcome"], "algo": r.get("algo"),
              "truth": r.get("truth"), "rule": r.get("rule"), "errloc": r.get("errloc"),
              **({"canon_flip": r["canon_flip"]} if r.get("canon_flip") else {}),
              **({"covered": r["covered"]} if r.get("covered") in ("human", "model") else {}),
              **({"cmp_skip": True} if (r["outcome"] == "缺格" or r.get("covered") in ("human", "model")) else {})} for r in all_rows]
    ds = (ctx.res or {}).get("dataset")
    cs = cell_state_metrics(ctx.work, Path(ds) / "decide-bench" / "cell-state" / dws(ctx.book) / "items.jsonl") if ds else None
    if cs:
        m.update(cs)
    lh = ctx.work / "lib_holdout.json"
    if lh.is_file():       # 留出臂：删掉的本书测试页刻例数写进指标，看得出留出有没有生效
        d = json.loads(lh.read_text(encoding="utf-8"))
        m["lib_holdout"] = {"removed": (d.get("removed") or {}).get("glyph.db"), "pages": d.get("pages"), "whole_vols": d.get("whole_vols")}
    lm = lm_coverage(ctx.work)
    if lm:
        m.update(lm)           # 只作信息：b4_context_precision 读 context_decide（gated_ngram＋裁定缓存），不用 SIKU-BERT；context_rank 缺省关、无下游
    why = ""
    return BenchResult("decide", ctx.book, _vols(ctx), m, "wrong_admit", items=items, n=len(rows), reason=why, extra={**_wc[1], **_pol_e})


register(BenchSpec(
    score_rev=6,  # 6：评测前金标字与产物字都按本书码位表（书仓 config/codepoints.yaml）规范化，行里记 canon_flip；全唐文 變/𬽠、迥/𮞉 不再记放错字（CV4 12-14，不可与旧值直比）；5：char_decide 缺／空不再退读快照 seed_admit（目录在页空报错、缺页格记缺格进缺样本率、fallback 单标；CV0 12-02，不可与旧值直比）；2：#2449 主分只算人裁快照未覆盖格；3：#2461 改 skip_human 判据（CV0 12-01）；4：异体只认生产图，edges.tsv 宽松异体记放错字并单列 wrong_admit_loose_variant（12-02）
    id="decide", params=DECIDE_STEPS, title="第四步定字收尾（放错字必须 0、放行率、人审首选对率）",
    steps=("align_ref", "context_decide", "cell_state", "group_decision", "char_decide"), owner="CV4",
    gold=dict(GOLD), gold_extra=("decide-bench/large", "decide-bench/qtw-new", "decide-bench/maijing", "gold-exclude"), needs=("gold", "config", "code", "raw", "glyph_lib", "models", "corpus"),
    primary="wrong_admit", run=run, score=score, cost="heavy",
    # missing_rate：收尾没跑出来的格（缺原图、上游失败）也是 0 放错字，不拦就成了假通过
    guards=(Guard("wrong_admit", "max", 0), Guard("missing_rate", "max", 0.01), Guard("l2_unavailable", "max", 0), Guard("flip_worse", "max", 0)),
    suites=("decide",),
    item_key="id", item_ok="ok", plan=plan,
    args={"set": "small｜large｜qtw-new｜maijing｜rough（缺省 small，脉经缺省 maijing＝第 1 册测试集；qtw-new＝全唐文新册 031、046，只跑有金标的页；rough＝粗校基准，只有殿本，wrong_admit＝新增错放）", "layer": "frozen｜dyn（缺省 frozen；dyn 取现行 main 包，金标 small＋large）",
          "d4": "trace｜compare（只对 frozen 的 small／large：trace＝追踪看图判法结果的来源，出本地现算占比与证据缺失；compare＝再跑参照"
                "（group_flow_near_from_3b 清空，全本地现算）出逐格一致率；键前缀 d4_ev_）"}))
