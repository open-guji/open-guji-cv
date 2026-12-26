"""第三步识字整册体检（CV3，四期计划 P3，2026-11-30）：没金标也能跑，量整册。

两个 bench，跑法同 `cut-vol`（冻结整册：册配置、书仓 code、钉版字形库、原图、产物包里各步产物都拷进沙箱工作区，
只重跑这一步，不带人裁、不在线问大模型，不碰正式 products／中心库）：

| bench id | 重跑 | 报什么 |
|---|---|---|
| `read-3a-vol` | `glyph_match`（本册钉的字形库） | 三档分布（same／unsure／diff）、升档通道、与参校字（产物包 `align_ref` 坐标对位字）一致率、与产物包现役 3a 的一致率 |
| `read-3d-vol` | `cell_traits`（bench 强制 `enabled: true`） | 各键原始分 ≥0.5 的亮格率（每万格）与分位数、列端／列中分报、放行格（产物包 `seed_admit` admit）与未放行格分报 |

都是体检数，不是准确率：
- 「参校不符」＝3a 判 same 而字≠参校字（只按码位比，不折叠异体），是**疑似错**的上界——参校本与刻本本就有异文、异体；
  它的用处是 A/B 时看「新多出来的不符格」（翻转清单）。
- 3d 没有整册金标：亮格率高低本身不说明对错；放行格（机器已放行、多半是好字）上的亮格率近似误报率的上界。
- 产物包是当时的 cv 与字形库出的，「与现役一致」量的是本机 cv＋钉版库能不能复现生产、改动波及多大。

逐样本＝格（`册:页:列:格`）：3a `ok`＝不是「same 且≠参校字」；3d `ok`＝没有键 ≥0.5。`--against` 出翻转清单。
要 `--vol`；`--arg pages=10,11` 或 `--arg max_pages=N` 只跑部分页（冒烟）。
"""
from __future__ import annotations

import json
import os
import shutil
from ..linkcopy import copy_shared, copytree_readonly
import subprocess
import sys
from collections import Counter
from pathlib import Path

from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register

#: 3d 原始分门槛（同 read-3d-traits：0.5≈现行判法门槛，不是概率）
THR = 0.5
#: 拷进沙箱的产物步（产物包里有什么拷什么；重跑的那步不拷，免得复用旧产物）
SKIP_COPY = {"_manifest.jsonl"}


def _plan(gold, book: str, vols: list) -> dict:
    return {str(v): None for v in vols}                   # 整册：原图、产物包都取整册


def _raw_rel(data: Path, vol: str) -> str:
    vy = data / "books" / f"{vol}.yaml"
    if vy.exists():
        import yaml
        return (yaml.safe_load(vy.read_text(encoding="utf-8")) or {}).get("raw_dir") or f"data_full/{vol}"
    return f"data_full/{vol}"


def _pages_arg(ctx: BenchCtx, pages: list[int]) -> list[int]:
    if ctx.args.get("pages"):
        want = {int(x) for x in str(ctx.args["pages"]).split(",") if x.strip()}
        pages = [p for p in pages if p in want]
    if ctx.args.get("max_pages"):
        pages = pages[: int(ctx.args["max_pages"])]
    return pages


def _vol_pages(pv: Path, step: str) -> list[int]:
    d = pv / step
    return sorted(int(f.stem[1:]) for f in d.glob("p*.json")) if d.is_dir() else []


def _freeze(ctx: BenchCtx, out: Path, rerun: str, need: str) -> dict[str, list[int]]:
    """沙箱工作区：册配置、书仓 code、钉版字形库、原图、产物包各步产物（除 `rerun`）。页＝产物包里 `need` 有产物的页。"""
    ws, data, pack = Path(ctx.res["ws"]), Path(ctx.res["data"]), Path(ctx.res["products"])
    out.mkdir(parents=True, exist_ok=True)
    for sub in ("books", "config", "corpus"):
        if (data / sub).exists():
            shutil.copytree(data / sub, out / sub, dirs_exist_ok=True)
    # 语料清单：沙箱工作区没有中心库标记，引擎在 `<工作区>/corpus-pack/` 找（只为过钉子检查，3a／3d 不读语料）
    if (data / "config" / "corpus-pack").exists():
        shutil.copytree(data / "config" / "corpus-pack", out / "corpus-pack", dirs_exist_ok=True)
    if (ws / "code").exists():
        shutil.copytree((ws / "code").resolve(), out / "code", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("tests", "__pycache__"))
    (out / "workspace.yaml").write_text(f"id: readvol-{ctx.book}\n", encoding="utf-8")
    for db in list((ws / "output").glob("glyph-g*.db")) + list((ws / "output").glob("glyph.db")):
        (out / "output").mkdir(exist_ok=True)
        shutil.copy2(db, out / "output" / db.name)
    plan: dict[str, list[int]] = {}
    for vol in ctx.vols:
        pv = pack / vol
        raw_rel = _raw_rel(data, vol)
        (out / raw_rel).mkdir(parents=True, exist_ok=True)
        pages = []
        for p in _pages_arg(ctx, _vol_pages(pv, need)):
            src = ws / raw_rel / f"{p}.png"
            if not src.exists():
                continue
            copy_shared(src, out / raw_rel / src.name)
            pages.append(p)
        if not pages:
            raise RuntimeError(f"{vol}：产物包里没有 {need} 产物或原图（{pv}）")
        keep = {f"p{p:04d}.json" for p in pages}
        for st in sorted(x.name for x in pv.iterdir() if x.is_dir()):
            if st == rerun or st in SKIP_COPY:
                continue
            dst = out / "products" / vol / st
            dst.mkdir(parents=True, exist_ok=True)
            for f in (pv / st).glob("p*.json"):
                if f.name in keep:
                    shutil.copy2(f, dst / f.name)
        _corpus_dev(out / "books" / f"{vol}.yaml")
        plan[vol] = pages
    return plan


def _corpus_dev(vy: Path) -> None:
    """沙箱册配置加 `corpus_dev: true`：3a 属钉子检查的 CORPUS_STEPS，但不读语料；沙箱没有中心库标记、取不到底库，
    钉子硬校验过不去。只改沙箱里的拷贝，指纹只在沙箱里用。"""
    if vy.exists():
        t = vy.read_text(encoding="utf-8")
        if "\ncorpus_dev:" not in t:
            vy.write_text(t.rstrip("\n") + "\ncorpus_dev: true   # bench 沙箱（read-3a-vol）\n", encoding="utf-8")


def _env(pred: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("GUJI_ANTHROPIC_API_KEY", "GUJI_LLM_ONLINE")}
    env.update(GUJI_WORKSPACE=str(pred / "ws"), GUJI_PRODUCTS_DIR=str(pred / "ws" / "products"),
               GUJI_CACHE_DIR=str(pred / "cache"), GUJI_CODE_DRIFT="warn", GUJI_DATA_HOME=str(pred / "datahome"),
               PYTHONIOENCODING="utf-8", HF_HUB_OFFLINE="1")
    return env


def _exclude_cells(out_dir: Path, lst: Path) -> None:
    """`--arg exclude_cells=<文件>`（12-25，机首依据「是不是自证」代查）：文件每行一个格号 `册:页:列:格[ab]`（可再跟制表符 u），
    沙箱字形库里删掉与这些格同一物理格（册号按数值、页列格相同、夹注只认同半）的刻例，再删掉与它们图字节相同的别号副本，然后 3a 才重放。
    只改沙箱里的库拷贝。"""
    import hashlib
    import re
    import sqlite3
    from ..physical_cell import PhysicalCellIndex
    cells = [ln.split("\t")[0].strip() for ln in lst.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    for db in sorted(out_dir.glob("glyph*.db")):
        c = sqlite3.connect(db)
        rows = c.execute("select instance_id, patch_png from instances").fetchall()
        idx = PhysicalCellIndex([r[0] for r in rows])
        rm: set[str] = set()
        for cell in cells:
            sub = re.search(r"([ab])$", cell)
            for i in idx.same(cell):
                if (i.endswith(sub.group(1)) if sub else not re.search(r"[ab]$", i)):
                    rm.add(i)
        shas = {hashlib.sha1(p).hexdigest() for i, p in rows if i in rm}
        rm |= {i for i, p in rows if hashlib.sha1(p).hexdigest() in shas}
        try:  # 被删刻例的来历（标签、状态、入库依据），供「本格刻例怎么进库」核查
            ev = {r[0]: r[1:] for r in c.execute("select instance_id, provenance, evidence, admitted_at from admissions")}
        except sqlite3.Error:
            ev = {}
        lab = {r[0]: r[1:] for r in c.execute("select instance_id, label, label_status from instances")}
        with (out_dir.parent / "exclude_removed.jsonl").open("a", encoding="utf-8") as fo:
            for i in sorted(rm):
                fo.write(json.dumps({"db": db.name, "id": i, "label": lab.get(i, (None, None))[0],
                                     "status": lab.get(i, (None, None))[1], "adm": ev.get(i)}, ensure_ascii=False) + "\n")
        c.execute("create temp table _rm(i text primary key)")
        c.executemany("insert or ignore into _rm values(?)", [(i,) for i in rm])
        for (t,) in c.execute("select name from sqlite_master where type='table'").fetchall():
            if t != "_rm" and "instance_id" in [r[1] for r in c.execute(f"pragma table_info({t})")]:
                c.execute(f"delete from {t} where instance_id in (select i from _rm)")
        c.commit()
        c.execute("vacuum")
        c.close()
        (out_dir.parent / "exclude_cells.log").open("a", encoding="utf-8").write(f"{db.name}\t删 {len(rm)}\n")


def _run_step(ctx: BenchCtx, step: str, need: str, params: dict | None) -> Path:
    pred = ctx.work / "pred"
    if pred.exists():
        shutil.rmtree(pred)
    plan = _freeze(ctx, pred / "ws", step, need)
    ctx.pages = plan
    if ctx.args.get("exclude_cells"):
        _exclude_cells(pred / "ws" / "output", Path(str(ctx.args["exclude_cells"])))
    if ctx.res.get("data_home") and (Path(ctx.res["data_home"]) / "main" / ".borrowed").exists():
        copytree_readonly(Path(ctx.res["data_home"]) / "main" / ".borrowed", pred / "datahome" / "main" / ".borrowed")
    env = _env(pred)
    jobs = str(max(1, min(4, (os.cpu_count() or 2))))
    for vol, pages in plan.items():
        cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", ctx.args.get("pipeline", "guji_default"), vol,
               "-w", str(pred / "ws"), "--from", step, "--to", step, "--pages", ",".join(map(str, pages)), "--force",
               "--no-pack", "--no-prep", "--allow-cv-mismatch", "--allow-missing-deps", "--why", f"bench {step} 整册体检",
               "--jobs", jobs]
        if params:
            cmd += ["--params", json.dumps(params, ensure_ascii=False)]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        (ctx.work / f"run-{vol}.log").write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(f"{vol} {step} 跑失败（日志 {ctx.work}/run-{vol}.log）：{(r.stdout[-300:] + r.stderr[-500:])}")
    (pred / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return pred


def _plan_of(ctx: BenchCtx, pred: Path) -> dict:
    return ctx.pages or json.loads((pred / "plan.json").read_text(encoding="utf-8"))


def _load(f: Path, key: str) -> dict | None:
    if not f.is_file():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    return d.get(key, d)


def _main_chars(prod: dict | None) -> list[dict]:
    """主切法每格记录（不含 `alt_columns` 备选列）。"""
    if not prod:
        return []
    return [c for col in prod.get("columns", []) for c in col.get("chars", [])]


def _pct(a, b, nd=2):
    return round(100.0 * a / b, nd) if b else None


# ------------------------------------------------------------------ 3a 整册
def m3a_run(ctx: BenchCtx) -> Path:
    return _run_step(ctx, "glyph_match", "cell_shrink", ctx.params)


def _ref_chars(pv: Path, p: int) -> dict[str, str]:
    d = _load(pv / "align_ref" / f"p{p:04d}.json", "align_ref") or {}
    return {x["id"]: x["ref_char"] for x in d.get("coord") or [] if x.get("ref_char")}


def m3a_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    plan = _plan_of(ctx, pred)
    root = pred / "ws" / "products"
    pack = Path(ctx.res["products"])
    verd, via = Counter(), Counter()
    items = []
    n = n_ref = same_ref = same_ok = n_pack = agree = top1_ref = top1_ok = 0
    for vol, pages in sorted(plan.items()):
        for p in pages:
            now = _main_chars(_load(root / vol / "glyph_match" / f"p{p:04d}.json", "glyph_match"))
            old = {c["id"]: c for c in _main_chars(_load(pack / vol / "glyph_match" / f"p{p:04d}.json", "glyph_match"))}
            ref = _ref_chars(pack / vol, p)
            for c in now:
                n += 1
                v = c.get("verdict") or "none"
                verd[v] += 1
                if c.get("via"):
                    via[str(c["via"]).split(":", 1)[0]] += 1
                top = c.get("char") if v == "same" else (c["candidates"][0][0] if c.get("candidates") else None)
                r = ref.get(c["id"])
                bad = False
                if r:
                    n_ref += 1
                    if top:
                        top1_ref += 1
                        top1_ok += top == r
                    if v == "same":
                        same_ref += 1
                        same_ok += c.get("char") == r
                        bad = c.get("char") != r
                o = old.get(c["id"])
                if o is not None:
                    n_pack += 1
                    agree += (o.get("verdict") == v and o.get("char") == c.get("char"))
                items.append({"id": c["id"], "ok": not bad, "verdict": v, "char": c.get("char"), "top": top, "ref": r})
    same = verd.get("same", 0)
    m = {"pages": sum(len(v) for v in plan.values()), "cells": n,
         "same 率": _pct(same, n), "unsure 率": _pct(verd.get("unsure", 0), n), "diff 率": _pct(verd.get("diff", 0), n),
         "verdicts": dict(verd), "via": dict(via.most_common(10)),
         "有参校字格": n_ref, "same·参校一致": _pct(same_ok, same_ref), "same·参校不符": same_ref - same_ok,
         "same·参校不符率": _pct(same_ref - same_ok, same_ref), "首位·参校一致": _pct(top1_ok, top1_ref),
         "与现役一致": _pct(agree, n_pack), "现役可比格": n_pack}
    no_ref = n > 0 and n_ref == 0
    m["无参校字"] = no_ref        # B7 12-05：脉经等书没有参校字，主指标无定义，不是跑崩；只看三档分布与「与现役一致」，items 可用
    return BenchResult("read-3a-vol", ctx.book, list(plan), m, "same·参校不符率", items=items, n=n,
                       reason="无参校字：这批格对位没给参校字，same·参校不符率无定义（不判失败）；看三档分布、与现役一致，items 可用" if no_ref else "")


register(BenchSpec(
    id="read-3a-vol", params=("glyph_match",), title="3a 库匹配整册体检（无金标）：三档分布、same 与参校字一致率、与产物包现役一致率；要 --vol",
    steps=("glyph_match",), owner="CV3", gold={}, needs=("config", "code", "raw", "products", "glyph_lib", "models", "torch"),
    primary="same·参校不符率", run=m3a_run, score=m3a_score, mode="run", cost="heavy", nogold=True,
    primary_none_ok="书没有参校字（脉经）时 same·参校不符率无定义；结果 metrics.无参校字＝True、reason 说明",
    guards=(Guard("flip_worse", "max", 0),), suites=("read-vol",), plan=_plan, item_key="id", item_ok="ok",
    args={"pages": "只跑这些页（逗号分隔，冒烟）", "max_pages": "只跑前 N 页（冒烟）", "pipeline": "管线（缺省 guji_default）"}))


# ------------------------------------------------------------------ 3d 整册
def m3d_run(ctx: BenchCtx) -> Path:
    params = json.loads(json.dumps(ctx.params or {}))
    params.setdefault("cell_traits", {})["enabled"] = True        # 3d 缺省关；体检要强制开
    return _run_step(ctx, "cell_traits", "glyph_match", params)


def _admits(pv: Path, p: int) -> dict[str, bool]:
    d = _load(pv / "seed_admit" / f"p{p:04d}.json", "seed_admit") or {}
    return {c["id"]: bool(c.get("admit")) for c in _main_chars(d)}


def _q(xs: list[float], q: float):
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 3)


def m3d_score(ctx: BenchCtx, pred: Path) -> BenchResult:
    plan = _plan_of(ctx, pred)
    root = pred / "ws" / "products"
    pack = Path(ctx.res["products"])
    keys: set[str] = set()
    rows = []
    for vol, pages in sorted(plan.items()):
        for p in pages:
            d = _load(root / vol / "cell_traits" / f"p{p:04d}.json", "cell_traits")
            adm = _admits(pack / vol, p)
            for col in (d or {}).get("columns", []):
                cs = col.get("chars", [])
                for i, c in enumerate(cs):
                    s = {k: float(v) for k, v in (c.get("scores") or {}).items() if v is not None}
                    keys |= set(s)
                    rows.append({"id": c["id"], "s": s, "end": i in (0, len(cs) - 1), "admit": adm.get(c["id"])})
    n = len(rows)
    m: dict = {"pages": sum(len(v) for v in plan.values()), "cells": n, "门槛": THR}

    def lit(xs, k=None):
        return sum(1 for x in xs if (x["s"].get(k, 0) >= THR if k else max(x["s"].values(), default=0) >= THR))
    m["亮格率"] = _pct(lit(rows), n)
    groups = {"列端": [x for x in rows if x["end"]], "列中": [x for x in rows if not x["end"]],
              "放行格": [x for x in rows if x["admit"] is True], "未放行格": [x for x in rows if x["admit"] is False]}
    for g, xs in groups.items():
        m[f"{g} n"] = len(xs)
        m[f"{g} 亮格率"] = _pct(lit(xs), len(xs))
    for k in sorted(keys):
        vals = [x["s"][k] for x in rows if k in x["s"]]
        m[f"{k} 每万格"] = round(1e4 * lit(rows, k) / n, 1) if n else None
        m[f"{k} 放行格每万格"] = round(1e4 * lit(groups["放行格"], k) / len(groups["放行格"]), 1) if groups["放行格"] else None
        m[f"{k} p50/p90/p99"] = [_q(vals, .5), _q(vals, .9), _q(vals, .99)]
    items = [{"id": x["id"], "ok": max(x["s"].values(), default=0) < THR,
              "lit": sorted(k for k, v in x["s"].items() if v >= THR)} for x in rows]
    return BenchResult("read-3d-vol", ctx.book, list(plan), m, "放行格 亮格率", items=items, n=n)


register(BenchSpec(
    id="read-3d-vol", params=("cell_traits",), title="3d cell_traits 整册体检（无金标）：各键亮格率（≥0.5）与分位数，列端（本列首末格）／列中、放行／未放行分报；要 --vol",
    steps=("cell_traits",), owner="CV3", gold={}, needs=("config", "code", "raw", "products", "glyph_lib", "models"),
    primary="放行格 亮格率", run=m3d_run, score=m3d_score, mode="run", cost="heavy", nogold=True,
    guards=(Guard("flip_worse", "max", 0),), suites=("read-vol",), plan=_plan, item_key="id", item_ok="ok",
    args={"pages": "只跑这些页（逗号分隔，冒烟）", "max_pages": "只跑前 N 页（冒烟）", "pipeline": "管线（缺省 guji_default）"}))
