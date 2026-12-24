"""cut-2d：第二步切字整步（CV2 cut-bench，`eval/cut_bench.py`）接统一接口（CV0 2026-11-28 样板）。

资源（manager 备好，键见 `ctx.res`）：
- `gold`：dataset `char-segmentation/cut-bench/<短名>/`（bench.json＋每页 jsonl）；
- `ws`：书仓检出（`code/`，原图按册 yaml 的 `raw_dir` 放好金标涉及的页）；
- `data`：中心库数据目录（`books/`、`config/`、`corpus/`、`feedback/verdicts/char-segmentation/`）；
- `products`：产物包根（`<册>/border_detect/…`，第一步产物）；
- `data_home`（可选）：带 `.borrowed/group-*` 组配置的数据目录，跑时整份拷进工作目录。
- `frozen_root`（可选）：按步冻结包 after-layout 解开的根（`products/<册>/<step>/`，manager ≥0.7.55）。给了就从它取
  第一步产物；包里没有 `border_detect` 的页记跳过（不计分、不记 0）：`metrics.skipped_pages`＋`skipped_pages_list`。
跑法同 `cut_bench run`：冻结 → 只跑切字大步（不带人裁）→ `score_dir`。
"""
from __future__ import annotations

import json
import os
import shutil
from ..linkcopy import CUT_READONLY_SUFFIXES, copytree_readonly, copytree_ws
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

from ..bench import CUT_STEPS
from ..bench import BenchCtx, BenchResult, BenchSpec, Guard, register

#: dataset 里 cut-bench 的子目录名（短名）→ 书 id
GOLD = {"988g3f0wsu": "char-segmentation/cut-bench/shiji",
        "995ejelvk0": "char-segmentation/cut-bench/qtw",
        "96mid1ogzk": "char-segmentation/cut-bench/dianben",
        "99k3i35yww": "char-segmentation/cut-bench/maijing",
        "988g89tszv": "char-segmentation/cut-bench/hanshu",
        "98y6h42f41": "char-segmentation/cut-bench/mbj",
        "988g44mdch": "char-segmentation/cut-bench/sanguozhi",   # 12-11 用户整列人核（level=human），冻结包待登记
        "988g25ri0x": "char-segmentation/cut-bench/houhanshu"}


def plan(gold: Path, book: str, vols: list) -> dict:
    meta = json.loads((Path(gold) / "bench.json").read_text(encoding="utf-8"))["vols"]
    return {v: [int(p) for p in x["pages"]] for v, x in meta.items() if not vols or v in vols}


def parse_pages_arg(txt) -> set | None:
    """`--arg pages=1-60,70` → {1..60, 70}；空／没写＝None（不限）。用于把整册单拆成页段、定位失联（GM2 12-21）。"""
    if not txt:
        return None
    out: set = set()
    for part in str(txt).split(","):
        part = part.strip()
        if not part:
            continue
        lo, _, hi = part.partition("-")
        out |= set(range(int(lo), int(hi or lo) + 1))
    return out


def _vols(ctx: BenchCtx) -> dict:
    return {v: {"pages": p} for v, p in plan(Path(ctx.res["gold"]), ctx.book, ctx.vols).items()}


#: 冻结包里一页起跑切字必须有的第一步产物（其余第一步产物缺了与读产物包时一样：有就拷）
FROZEN_MUST = ("border_detect",)


def frozen_layout(ctx: BenchCtx) -> Path | None:
    """按步冻结包（after-layout）解开后的 `products/` 目录；manager 没给或不是目录返回 None（照旧读产物包）。"""
    fr = (ctx.res or {}).get("frozen_root")
    d = Path(fr) / "products" if fr else None
    return d if d is not None and d.is_dir() else None


def split_frozen(ctx: BenchCtx, vol: str, pages: list) -> list:
    """从冻结包起跑时，把冻结包里缺第一步产物的页摘出来记进 `ctx.env["skipped_pages"]`，返回留下的页。
    缺页来源两处：包里真没有这页的 `FROZEN_MUST` 产物；manager 给的 `res["frozen_skip"]`（索引 partial_steps）点了它。"""
    fl = frozen_layout(ctx)
    if fl is None:
        return list(pages)
    part = ((ctx.res or {}).get("frozen_skip") or {}).get(str(vol)) or {}
    part = {int(k): set(v) for k, v in part.items()}
    keep, skip = [], []
    for p in pages:
        lack = [st for st in FROZEN_MUST if not (fl / str(vol) / st / f"p{int(p):04d}.json").exists() or st in part.get(int(p), ())]
        (skip if lack else keep).append(int(p))
    if skip:
        ctx.env.setdefault("skipped_pages", {})[str(vol)] = sorted(set(ctx.env.get("skipped_pages", {}).get(str(vol), [])) | set(skip))
    return keep


def is_skipped(ctx: BenchCtx, vol, page) -> bool:
    return int(page) in ((ctx.env or {}).get("skipped_pages") or {}).get(str(vol), ())


def run_env(pred: Path) -> dict:
    """在冻结出的工作区里跑 cv 的环境（切字大步、事后读产物的体检都用）：不在线问大模型，代码漂移只警告。"""
    env = {k: v for k, v in os.environ.items() if k not in ("GUJI_ANTHROPIC_API_KEY", "GUJI_LLM_ONLINE")}
    # 列图等图片缓存也钉在冻结工作区里：执行机给每张单设了共用的 GUJI_CACHE_DIR（manager jobs runner，12-09），
    # 不钉的话管线把列图写进那里，事后读 pred/ws/cache 的打分（cut-lattice-cover）找不到列图，还会串用别的单的旧缓存（CV0 12-14）
    env.update(GUJI_WORKSPACE=str(pred / "ws"), GUJI_PRODUCTS_DIR=str(pred / "ws" / "products"),
               GUJI_CACHE_DIR=str(pred / "ws" / "cache"),
               GUJI_CODE_DRIFT="warn", GUJI_DATA_HOME=str(pred / "datahome"), PYTHONIOENCODING="utf-8")
    return env


def run(ctx: BenchCtx) -> Path:
    from .. import cut_bench as CB
    gold = Path(ctx.res["gold"])
    short = gold.name
    bench_root = ctx.work / "bench"
    fl = frozen_layout(ctx)
    if fl is not None:
        ctx.env["layout_from"] = "frozen"
    todo: dict = {}
    for vol, v in _vols(ctx).items():
        pages = (ctx.pages or {}).get(vol) or v["pages"]
        sel = parse_pages_arg(ctx.args.get("pages"))
        if sel is not None:                       # --arg pages=起-止：只跑这些页的金标列（页段结果不发布、不当基线）
            pages = [p for p in pages if int(p) in sel]
            ctx.env["pages_arg"] = str(ctx.args.get("pages"))
        pages = split_frozen(ctx, vol, pages)
        if not pages:
            continue
        todo[vol] = pages
        CB.freeze(Namespace(ws=ctx.res["ws"], data=ctx.res["data"], pack=ctx.res["products"], book=short, vol=vol,
                            pages=",".join(map(str, pages)), out=str(bench_root), gold_from=str(gold), overwrite=False,
                            layout_from=str(fl) if fl is not None else None))
    if not todo:
        raise RuntimeError(f"冻结包里没有一页可跑（全部缺 {FROZEN_MUST}）：{ctx.env.get('skipped_pages')}")
    print(f"[进度] 冻结完 {sum(len(p) for p in todo.values())} 页，开始拷贝工作区", flush=True)
    pred = ctx.work / "pred"
    if pred.exists():
        shutil.rmtree(pred)
    copytree_ws(bench_root / short, pred / "ws", ignore=shutil.ignore_patterns("gold", "ref_products"), link_suffixes=CUT_READONLY_SUFFIXES)
    dh = pred / "datahome"
    if ctx.res.get("data_home") and (Path(ctx.res["data_home"]) / "main" / ".borrowed").exists():
        copytree_readonly(Path(ctx.res["data_home"]) / "main" / ".borrowed", dh / "main" / ".borrowed")
    print("[进度] 拷贝完，开始分批切字", flush=True)
    env = run_env(pred)
    jobs = CB._safe_jobs()
    batch = int(os.environ.get("GUJI_CUTBENCH_BATCH", "30") or 30)
    for vol, pages in todo.items():
        # 一册页分批交 pipeline（每批做完落盘再下一批）、进程数封顶、输出写文件不留内存（12-22 整册大书 bench 断机；页间独立，产物不变）
        logs = []
        for i in range(0, len(pages), batch):
            part = pages[i:i + batch]
            cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", ctx.args.get("pipeline", "guji_default"), vol,
                   "-w", str(pred / "ws"), "--from", "cut", "--to", "cut", "--pages", ",".join(map(str, part)), "--force",
                   "--no-pack", "--no-prep", "--allow-cv-mismatch", "--why", "bench cut-2d", "--jobs", str(jobs)]
            if ctx.params:
                cmd += ["--params", json.dumps(ctx.params, ensure_ascii=False)]
            lf = ctx.work / f"run-{vol}-{i // batch:03d}.log"
            print(f"[进度] 册 {vol} 第 {i // batch + 1}/{(len(pages) + batch - 1) // batch} 批开始（{len(part)} 页）", flush=True)
            with open(lf, "w", encoding="utf-8") as fh:
                r = subprocess.run(cmd, env=env, stdout=fh, stderr=subprocess.STDOUT, check=False)
            text = lf.read_text(encoding="utf-8", errors="replace")
            logs.append("\n".join(l for l in text.splitlines() if ": 失败 " in l))
            if r.returncode:
                raise RuntimeError(f"{vol} 切字跑失败（日志 {lf}）：{text[-500:]}")
        (ctx.work / f"run-{vol}.log").write_text("\n".join(logs), encoding="utf-8")
        check_products(ctx, pred, vol, pages, "\n".join(logs))
    return pred


#: 切字跑完每页必须有的产物（缺了＝这页切字失败）
MUST_STEPS = ("row_segment", "cell_shrink")


def missing_products(pred: Path, vol: str, pages: list, steps=MUST_STEPS) -> dict:
    """{步: [缺产物的页…]}，只列有缺的步。"""
    root = Path(pred) / "ws" / "products" / str(vol)
    out = {st: [int(p) for p in pages if not (root / st / f"p{int(p):04d}.json").exists()] for st in steps}
    return {st: ps for st, ps in out.items() if ps}


def check_products(ctx: BenchCtx, pred: Path, vol: str, pages: list, log: str = "") -> None:
    """切字跑完记下缺页缺步：缺哪步、哪些页、日志里头几条失败原因，写进 `ctx.env["cut_missing"]`（进结果，查因用）。
    只记不判：判 failed 归框架可信门（`bench.trust_check`，各 bench 报 `metrics.missing`）。
    起因是 v0.10.9 护栏：汉书书仓旧 `code/` 与新 cv 接口不合，row_segment 每页 TypeError，结果里只见全缺、不见原因。"""
    miss = missing_products(pred, vol, pages)
    if miss:
        fails = [l.strip()[:300] for l in log.splitlines() if ": 失败 " in l]
        ctx.env.setdefault("cut_missing", {})[str(vol)] = {**miss, "errors": fails[:3]}


def pinned(ctx: BenchCtx) -> dict:
    """生产里有人定切分的列（`cut_bench.pinned_cols`，读 `res["data"]` 的裁决表，册名归一到金标的写法）。"""
    from .. import cut_bench as CB
    from ..bench import vol_fn
    return CB.pinned_cols(ctx.res.get("data"), vol_fn(ctx))


def by_vol(cols: dict, lost_list: list) -> dict:
    """按册出分（CV0 2026-12-03 定：两册书层配置不同〔如脉经 1 老钉不开判官、2 开〕，总分不能代表任何一册）：
    `cols` 是 `score_dir` 的逐列结果（键 `册:页:列`），`lost_list` 是它的跟丢列清单。每册报 n、col_exact、lost_cols、lost_list（n 与 col_exact 同总分口径只数算法自己切的列，人定切分的列另报 pinned_columns）；
    总分照出，册序按名字排。"""
    out: dict = {}
    for k, v in cols.items():
        d = out.setdefault(str(k).split(":", 1)[0], {"n": 0, "_ok": 0, "pinned_columns": 0})
        if v.get("pinned"):                      # 生产里人定切分的列只报不判（同总分口径：分母只数算法自己切的列）
            d["pinned_columns"] += 1
            continue
        d["n"] += 1
        d["_ok"] += 1 if v.get("exact") else 0
    for k in lost_list:
        out.setdefault(str(k).split(":", 1)[0], {"n": 0, "_ok": 0, "pinned_columns": 0})
    res = {}
    for vol in sorted(out):
        ll = sorted(k for k in lost_list if str(k).split(":", 1)[0] == vol)
        n = out[vol]["n"]
        res[vol] = {"n": n, "col_exact": round(out[vol]["_ok"] / n, 4) if n else None, "lost_cols": len(ll), "lost_list": ll,
                    "pinned_columns": out[vol]["pinned_columns"]}
    return res


def by_pinned(bp: dict) -> dict:
    """`score_dir` 的分层计数 → 比率：free＝算法自己切的列（＝主指标的分母），pinned＝生产里人定切分的列（只报不判）。"""
    return {k: {"columns": v["columns"],
                "col_exact": round(v["L2_col_exact"] / v["columns"], 4) if v["columns"] else None,
                "count_ok": round(v["L1_count_ok"] / v["columns"], 4) if v["columns"] else None} for k, v in bp.items()}


#: 打分口径版本（结果 metrics.scoring）。v2（CV0 2026-11-29）：col_exact 只比 y（左右重叠过半才配对，x 偏差另报
#: x_iou_mean，不进主指标与护栏）；雙行小注半宽格上下沿离金标 ≤0.25×本列中位字高算对。旧口径（整框 IoU ≥0.75）留作
#: col_exact_strict。v1 的基线已作废。
SCORING = "v2"


#: 页段结果合并要的原始计数（写进 `metrics.parts`）；逐列明细在 result 的 items 里
PARTS_KEYS = ("columns", "L1_count_ok", "L1_kinds_ok", "L2_col_exact", "L2_col_exact_strict", "gold_cells", "pred_cells", "tp", "split",
              "lost_cols", "lost_list", "coarse_cols", "coarse_edges_ok", "edges", "ink_cut_pred", "ink_cut_gold", "pages_missing",
              "missing_cols", "by_origin", "by_set", "by_pinned", "by_actor", "x_iou_raw", "edge_dy_raw")


def _metrics(r: dict) -> dict:
    n = r["columns"] or 1
    m = {"col_exact": round(r["L2_col_exact"] / n, 4), "col_exact_strict": round(r["L2_col_exact_strict"] / n, 4),
         "x_iou_mean": r["x_iou_mean"], "scoring": SCORING, "count_ok": round(r["L1_count_ok"] / n, 4),
         "kinds_ok": round(r["L1_kinds_ok"] / n, 4), "cell_F1": r["cell_F1"], "cell_P": r["cell_P"], "cell_R": r["cell_R"],
         "split": r["split"], "lost_cols": r["lost_cols"], "lost_list": r["lost_list"], "coarse_col_ok": round(r["coarse_cols"] / n, 4), "edge_dy_px": r["edge_dy_px"],
         "columns": r["columns"], "by_vol": by_vol(r["cols"], r["lost_list"]), "by_set": r["by_set"], "by_pinned": by_pinned(r["by_pinned"]),
         "pinned_columns": r["by_pinned"]["pinned"]["columns"],
         "missing": r["missing_cols"], "pages_missing": len(r["pages_missing"]), "pages_missing_list": r["pages_missing"][:20],
         "parts": {k: r[k] for k in PARTS_KEYS if k in r}}
    return m


def score(ctx: BenchCtx, pred: Path) -> BenchResult:
    from .. import cut_bench as CB
    short = Path(ctx.res["gold"]).name
    r = CB.score_dir(ctx.work / "bench" / short, pred / "ws" / "products", pinned=pinned(ctx))
    m = _metrics(r)
    items = [{"id": k, "ok": bool(v["exact"]), **{a: v[a] for a in ("exact_strict", "set", "origin", "n_gold", "n_pred", "count_ok", "split", "missing")},
              **({"pinned": v["pinned"], "cmp_skip": True} if v.get("pinned") else {})}       # 人定切分的列不进翻转清单
             for k, v in sorted(r["cols"].items())]
    return BenchResult("cut-2d", ctx.book, list(_vols(ctx)), m, "col_exact", items=items, n=r["columns"])


register(BenchSpec(
    id="cut-2d", params=CUT_STEPS, title="第二步切字整步（列全对〔只比 y，小注粗档〕、字数全对、格 F1）", steps=("column_warp", "column_band", "column_end",
                                                                    "row_segment", "cell_shrink"),
    owner="CV2", gold=GOLD, needs=("gold", "config", "code", "raw", "products", "models"), primary="col_exact", primary_dir="min",
    run=run, score=score, guards=(Guard("flip_worse", "max", 0), Guard("lost_cols", "max", 0)), suites=("cut", "layout-change"),
    # 整列跟丢列数的上限＝当前基线（CV0 2026-12-01）：缺省 0；有基线的书写在这里（全唐文 4：046:87:2 名下小字卷次、053:28:5、053:128:3、058:115:1，
    # 后三列是格位表与书影不合；其余书待基线 GM2 跑后补）
    # 脉经 4（册 1，出处 #21853 cv v0.10.25，负责 CV2，12-02 CV2 看图确认都是真跟丢；≤现值，修好一列降一）：
    #   1:18:6 双行小注当大字（已修好：dev 缺省开 col_kind／jiazhu_net 后 bench 列全对，12-03 起丢列名单里换成 1:18:12，见下）；1:37:2 密列漏 6 格（回收：Q2 col_slots）；
    #   1:52:10 「合三焦」处线下偏、并格后错位，1:56:3 「苦」被劈后错位（回收：扁字／粘字的字间切分另一路改法）。
    #   12-04 CV2 复核（册 1 整册 59 页，真实配置＋下列修法，本机 A/B：丢列 4→2、列全对 0.931→0.939、好转 5 变坏 0）：
    #     1:18:12 有修法＝row_segment.jiazhu_dense_rows（人钉 1:18:12，钉子盖过算法）；1:56:3 有修法＝套逐列字数表 col_slots（ai-team 脉经逐列字数-2026-11-30 册 1 表）；
    #     两项都要改册 1 配置，CV0 定册 1 钉 0.9.11 先不动，等册 1 下次升钉时一起写，写了就把本门降到 2。
    #     1:37:2 职名列：生产里读字形库细切是对的（带 glyph.db 本机 25/25），bench 没带字形库（needs 无 glyph_lib）所以记丢，CV0 定暂不带；
    #     1:52:10 短列「合三焦」：扁字「三」被格线切进笔画间，暂无修法（回收：扁字／粘字的字间切分另一路改法）。
    #   史記、殿本、汉书、朱楓林集同次为 0（#21851／#21852／#21854／#21855），用缺省 0。
    # 按册写：`{"by_vol": {"册": {"lost_cols": N}}}`（`bench.apply_guards`）：总门＝各册门之和，各册的门写进 `metrics.by_vol[册].guards`；没写的册用缺省 0
    guard_overrides={"995ejelvk0": {"lost_cols": 4}, "99k3i35yww": {"by_vol": {"1": {"lost_cols": 4}}}},
    args={"pipeline": "管线（缺省 guji_default）", "pages": "只跑这些页，如 1-60,70（页段单，定位失联用；不当基线）"}, plan=plan))


def merge_results(result_dirs: list, out: Path | None = None) -> BenchResult:
    """把 cut-2d 页段结果（`--arg pages=…` 各段的 result 目录）合成一条整册结果（GM2 12-21：脉經册 1 整册单撑不住）。
    只吃带 `metrics.parts`（本版起写）的结果；各段页不许重叠（同一列出现两次＝报错）。
    合并后重算 col_exact、cell_F1、x_iou_mean、edge_dy_px、by_vol 等；逐列明细取各段 items。
    基线仍应整册一次过后再标：合并结果的 env 记 `merged_from`，发布时由 manager 决定是否标基线。"""
    from .. import cut_bench as CB
    from ..bench import write_result
    docs = []
    for d in result_dirs:
        d = Path(d)
        res = json.loads((d / "result.json").read_text(encoding="utf-8"))
        items = [json.loads(l) for l in (d / "items.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        parts = (res.get("metrics") or {}).get("parts")
        if not parts:
            raise ValueError(f"{d} 的 result.json 没有 metrics.parts（要本版起跑的页段结果）")
        docs.append((res, items, parts))
    books = {x[0]["book"] for x in docs}
    if len(books) != 1:
        raise ValueError(f"各段不是同一本书：{sorted(books)}")
    seen: set = set()
    for _, items, _ in docs:
        for it in items:
            if it["id"] in seen:
                raise ValueError(f"列 {it['id']} 在多段结果里重复（页段重叠）")
            seen.add(it["id"])
    r: dict = {"x_iou": [], "edge_dy": [], "by_origin": {}, "by_set": {}, "cols": {}, "lost_list": [], "pages_missing": [],
               "by_pinned": {k: {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0} for k in ("free", "pinned")},
               "by_actor": {"ai": {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0}}}
    for k in ("columns", "L1_count_ok", "L1_kinds_ok", "L2_col_exact", "L2_col_exact_strict", "gold_cells", "pred_cells", "tp", "split",
              "lost_cols", "coarse_cols", "coarse_edges_ok", "edges", "ink_cut_pred", "ink_cut_gold", "missing_cols"):
        r[k] = 0

    def add(dst: dict, src: dict):
        for kk, vv in src.items():
            if isinstance(vv, dict):
                add(dst.setdefault(kk, {}), vv)
            elif isinstance(vv, (int, float)) and not isinstance(vv, bool):
                dst[kk] = dst.get(kk, 0) + vv

    for _, items, p in docs:
        for k in ("columns", "L1_count_ok", "L1_kinds_ok", "L2_col_exact", "L2_col_exact_strict", "gold_cells", "pred_cells", "tp", "split",
                  "lost_cols", "coarse_cols", "coarse_edges_ok", "edges", "ink_cut_pred", "ink_cut_gold", "missing_cols"):
            r[k] += p.get(k, 0)
        r["lost_list"] += p.get("lost_list", [])
        r["pages_missing"] += p.get("pages_missing", [])
        r["x_iou"] += p.get("x_iou_raw", [])
        r["edge_dy"] += p.get("edge_dy_raw", [])
        for k in ("by_origin", "by_set", "by_pinned", "by_actor"):
            add(r[k], p.get(k, {}))
        for it in items:
            r["cols"][it["id"]] = {"exact": it["ok"], **({"pinned": it["pinned"]} if it.get("pinned") else {})}
    CB.finalize_score(r)
    m = _metrics(r)
    items = sorted((it for _, its, _ in docs for it in its), key=lambda x: x["id"])
    res = BenchResult("cut-2d", docs[0][0]["book"], sorted({v for d in docs for v in d[0].get("vols", [])}), m, "col_exact",
                      items=items, n=r["columns"], env={"merged_from": [str(d) for d in result_dirs], "score_rev": docs[0][0].get("env", {}).get("score_rev")})
    if out is not None:
        write_result(Path(out), res)
    return res


if __name__ == "__main__":                       # python -m open_guji_cv.eval.benches.cut merge <段结果目录…> --out <目录>
    import argparse
    ap = argparse.ArgumentParser(description="cut-2d 页段结果合并")
    ap.add_argument("cmd", choices=["merge"])
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rr = merge_results(a.dirs, Path(a.out))
    print(json.dumps({"col_exact": rr.metrics["col_exact"], "n": rr.n, "cell_F1": rr.metrics["cell_F1"], "out": a.out}, ensure_ascii=False))
