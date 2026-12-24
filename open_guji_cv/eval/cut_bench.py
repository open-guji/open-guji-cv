"""cut-bench：第二步「切字」整步的固定样本集（CV2，2026-11-23 起；2026-11-28 从 ai-team 搬进 cv，四大步验收 L4／L5）。

一页一个样本，冻结第二步的全部输入：原图＋第一步产物（border_detect、border_detect_gate、seal_detect）
＋册配置（册 yaml、book_defaults、corpus、书仓 code/）。金标一律存原图坐标（规范空间 raw_page_px@top-right，
与产物 quad_page／bbox_page 同一空间），拉直、缩放怎么改都不失效。金标住 open-guji-dataset
`char-segmentation/cut-bench/<书>/`（bench.json＋每页一个 jsonl）。

    # 冻结（要工作区与产物包；--gold-from 给了就拷现成金标，不再从包起草稿）
    python -m open_guji_cv.eval.cut_bench freeze --ws <工作区> --data <数据目录> --pack <产物包根> --book shiji --vol 42 \
        --pages 2,3,7 --out <bench 根> [--gold-from <dataset>/char-segmentation/cut-bench/shiji]
    # 只跑切字大步（--from cut --to cut，不带人裁）
    python -m open_guji_cv.eval.cut_bench run   --bench <bench 根> --book shiji --out <结果目录> [--params JSON]
    # 2d 字间切分：字数全对、列全对、格 F1、劈字、粗／细档切线；--against 出翻转列
    python -m open_guji_cv.eval.cut_bench score --bench <bench 根> --book shiji --pred <结果目录> [--against <另一结果目录>] [--json out.json]
    # 出口闸 cut_gate：以 score 的「列全对」为真值，量检出率、误报率（L5）
    python -m open_guji_cv.eval.cut_bench gate  --bench <bench 根> --book shiji --pred <结果目录> [--json out.json]

冻结的书目录是一个「旧布局」工作区（没有 .central.json）：books/、config/、corpus/、code/、data_full/、
products/ 都在目录里，**不带 feedback/**——人裁（manual-cells 等）不生效，量的是算法本身。
打分只计人核过的列（label_origin human／checked；silver 是没抽查的草稿、needs_fix 是金标待修，都不计）。
主指标：列全对（L2，格数、类型、每格 IoU≥0.75 全对上）、字数全对（L1）；护栏：好列改坏（`--against` 的「对→错」翻转，必须为 0 或逐列点名）。
测试集按 bench.json `splits` 分报：random＝随机整页（真实准确率）、hard＝难例（偏低，针对性测）。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
from .linkcopy import copy_shared, copytree_ws
import subprocess
import sys
from pathlib import Path

LAYOUT_STEPS = ("border_detect", "border_detect_gate", "seal_detect", "page_survey", "invert_detect")
CUT_STEPS = ("column_warp", "column_gate", "row_segment", "row_segment_gate", "cell_shrink")


def _pages(s: str) -> list[int]:
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def _pj(page: int) -> str:
    return f"p{page:04d}.json"


# ---------------------------------------------------------------- 金标草稿
def gold_from_pack(pack_vol: Path, page: int, pins: dict) -> list[dict]:
    """一页每列一行。来源（label_origin）：
    - `human`：这一列有 manual-cells 钉子，产物包里这一列就是钉子格（旗 manual_cells），取它的 quad_page；
    - `silver`：没有钉子，取产物包（已过人审出 v0.1 的版本）的格——待人抽查确认后改 human。
    L1（字数字序）＝ cells 里 kind 不是 blank 的格的序列；L2 ＝ 每格原图四边形。"""
    cells = json.loads((pack_vol / "row_segment" / _pj(page)).read_text())["cells"]
    chars = json.loads((pack_vol / "cell_shrink" / _pj(page)).read_text())["char_index"]
    tight = {c["col"]: {(ch.get("slot"), ch.get("sub")): ch for ch in c.get("chars", [])} for c in chars["columns"]}
    rows = []
    for col in cells["columns"]:
        c = col["col"]
        pinned = (page, c) in pins
        items = []
        for cell in col.get("cells", []):
            if cell.get("kind") in ("blank", None):
                continue
            t = tight.get(c, {}).get((cell.get("slot"), cell.get("sub")))
            items.append({
                "slot": cell.get("slot"), "sub": cell.get("sub"), "kind": cell.get("kind"),
                "quad": cell.get("quad_page"),
                "tight": t.get("bbox_page") if t else None,
            })
        rows.append({
            "id": f"{page}:{c}", "page": page, "col": c,
            "label_origin": "human" if pinned else "silver",
            "status": "active" if pinned else "draft",
            "tags": [],
            "n": len(items),
            "kinds": [i["kind"] for i in items],
            "cells": items,
        })
    return rows


#: 冻结时把产物包的配页结果钉进 bench 的累计文件名（每册冻结都会重拷 corpus，靠它把前面各册的钉位补回去）
PAGE_MAP_FROZEN = "page_map_frozen.jsonl"


def _freeze_page_map(out: Path, pv: Path, vol: str, pages: list[int]) -> int:
    """逐列参照配页（`page_map_ref: column_text`）的册：把产物包里**整册**配出来的页→半叶钉进 bench。

    配页是拿全册的页去对参照做序列对位；bench 只冻结几页（新增册常只有 1 页），自己重配要么配不上、
    要么配错，`page_map: strict` 的整册检查还会直接报错（2026-12-01 rc/v0.10.10 全唐文 039 册 1 页）。
    生产里这几页用的是整册配页的结果，所以冻结时照抄：包的 `row_segment/_page_map.json` 里配上且有把握的页钉到
    那个半叶，没配上或没把握的页钉成 null（与生产一样不带先验）；册 yaml 的 `page_map: strict` 改成 `loose`
    （只是不做整册检查，配法、格位表不变）。包里没有配页结果、不是逐列参照、册 yaml 没写钉位表的，原样不动。
    返回新钉的页数。"""
    import yaml
    f, vy = pv / "row_segment" / "_page_map.json", out / "books" / f"{vol}.yaml"
    if not f.exists() or not vy.exists():
        return 0
    d = json.loads(f.read_text(encoding="utf-8"))
    rs = ((yaml.safe_load(vy.read_text(encoding="utf-8")) or {}).get("params") or {}).get("row_segment") or {}
    acc = out / PAGE_MAP_FROZEN
    old = [json.loads(l) for l in acc.read_text(encoding="utf-8").splitlines() if l.strip()] if acc.exists() else []
    new = []
    if d.get("how") == "column_text" and rs.get("page_map_pins"):
        by = {int(r["page"]): r for r in d.get("rows") or []}
        new = [{"book": vol, "page": p, "head": by[p]["head"] if by[p].get("confident") else None,
                "pins": rs["page_map_pins"]} for p in pages if p in by]
    keep = [r for r in old if not (r["book"] == vol and r["page"] in {x["page"] for x in new})] + new
    # 每冻结一册都会把 books/ 整目录重拷一遍，先前改成 loose 的册会被拷回 strict：凡钉过页的册每次都重改
    import re
    for v in sorted({r["book"] for r in keep}):
        y = out / "books" / f"{v}.yaml"
        if y.exists():
            txt = y.read_text(encoding="utf-8")
            fixed = re.sub(r"(?m)^(\s*page_map:\s*)strict\b", r"\1loose", txt)
            if fixed != txt:
                y.write_text(fixed, encoding="utf-8")
    if keep:
        acc.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")
    for name in sorted({r["pins"] for r in keep}):
        pf = out / "corpus" / name
        rows = [json.loads(l) for l in pf.read_text(encoding="utf-8").splitlines() if l.strip()] if pf.exists() else []
        have = {(r.get("book"), int(r["page"])) for r in rows if "page" in r}          # 人钉的位置优先，不覆盖
        add = [{k: r[k] for k in ("book", "page", "head")} for r in keep if r["pins"] == name and (r["book"], r["page"]) not in have]
        if add:
            pf.parent.mkdir(parents=True, exist_ok=True)
            pf.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows + add), encoding="utf-8")
    return len(new)


def freeze(a) -> None:
    ws, data, pack = Path(a.ws), Path(a.data), Path(a.pack)
    out = Path(a.out) / a.book
    vol = a.vol
    pages = _pages(a.pages)
    out.mkdir(parents=True, exist_ok=True)
    # 配置：册 yaml、基础配置、语料、书仓 code（实拷，不留软链）
    for sub in ("books", "config", "corpus"):
        if (data / sub).exists():
            shutil.copytree(data / sub, out / sub, dirs_exist_ok=True)
    code = (ws / "code").resolve()
    if code.exists():
        shutil.copytree(code, out / "code", dirs_exist_ok=True, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    wy = (ws / "workspace.yaml").read_text()
    (out / "workspace.yaml").write_text(f"id: cutbench-{a.book}\n# 原工作区：\n" + "".join("# " + l + "\n" for l in wy.splitlines()))
    # 册钉了字形库（殿本 glyph_pin）时 row_segment 读 g<N> 库（roster_glyph_refine），一并冻结
    for db in (ws / "output").glob("glyph-g*.db"):
        (out / "output").mkdir(exist_ok=True)
        shutil.copy2(db, out / "output" / db.name)
    # 原图与第一步产物
    # 原图目录按册 yaml 的 raw_dir（殿本是 data_full/qiefen/<册>），缺省 data_full/<册>
    raw_rel = f"data_full/{vol}"
    vy = data / "books" / f"{vol}.yaml"
    if vy.exists():
        import yaml
        raw_rel = (yaml.safe_load(vy.read_text()) or {}).get("raw_dir") or raw_rel
    raw_dir = out / raw_rel
    raw_dir.mkdir(parents=True, exist_ok=True)
    pv = pack / vol
    # 第一步产物的来源：给了按步冻结包（`layout_from`＝解开根下的 products/，`eval/frozen_pack.py`）就从那里取，
    # 其余（参照用的第二步产物、整册配页、包来源）仍读产物包
    lv = Path(a.layout_from) / vol if getattr(a, "layout_from", None) else pv
    pins = set()
    pin_file = data / "feedback/verdicts/char-segmentation/manual-cells/items.jsonl"
    if pin_file.exists():
        for line in pin_file.read_text().splitlines():
            d = json.loads(line)
            an = d.get("anchor", {})
            if d.get("status", "active") == "active" and str(an.get("book")) == vol:
                pins.add((int(an["page"]), int(an["col"])))
    gold_dir = out / "gold"
    gold_dir.mkdir(exist_ok=True)
    gold_from = Path(a.gold_from) if getattr(a, "gold_from", None) else None
    old = [p for p in pages if (gold_dir / f"{vol}-{p:04d}.jsonl").exists()]
    if old and not gold_from and not getattr(a, "overwrite", False):
        raise SystemExit(f"这些页已有金标，冻结会覆盖人标结果：{old}（确要重冻加 --overwrite）")
    for p in pages:
        src = ws / raw_rel / f"{p}.png"
        copy_shared(src, raw_dir / src.name)
        for st in LAYOUT_STEPS:
            f = lv / st / _pj(p)
            if f.exists():
                (out / "products" / vol / st).mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, out / "products" / vol / st / f.name)
        # 原始包里的第二步产物留作「冻结时的参照」（不参与跑分，只给出草稿、做回归核对）
        for st in CUT_STEPS:
            f = pv / st / _pj(p)
            if f.exists():
                (out / "ref_products" / vol / st).mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, out / "ref_products" / vol / st / f.name)
        if gold_from:                  # 现成金标（dataset char-segmentation/cut-bench/<书>/）：原样拷，不起草稿
            shutil.copy2(gold_from / f"{vol}-{p:04d}.jsonl", gold_dir / f"{vol}-{p:04d}.jsonl")
            continue
        rows = gold_from_pack(pv, p, pins)
        with open(gold_dir / f"{vol}-{p:04d}.jsonl", "w") as fh:
            for r in rows:
                r["vol"] = vol
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    _freeze_page_map(out, pv, vol, pages)
    src_meta = json.loads((pv / "_source.json").read_text()) if (pv / "_source.json").exists() else {}
    meta_f = out / "bench.json"
    meta = json.loads(meta_f.read_text()) if meta_f.exists() else {"book": a.book, "vols": {}}
    meta["vols"].setdefault(vol, {"pages": [], "pack": str(pack), "source": src_meta})
    meta["vols"][vol]["pages"] = sorted(set(meta["vols"][vol]["pages"]) | set(pages))
    if gold_from and (gold_from / "bench.json").exists():   # 测试集划分（random／hard）跟金标走
        gm = json.loads((gold_from / "bench.json").read_text())
        for k in ("splits", "splits_note"):
            if k in gm:
                meta[k] = gm[k]
    meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print(f"冻结 {a.book} {vol} {pages} → {out}")


# ---------------------------------------------------------------- 跑第二步
def _safe_jobs(per_proc_gb: float = 1.5, cap: int = 4) -> int:
    """切字 bench 的并行进程数：核数、`cap`、可用内存／`per_proc_gb` 三者取小，至少 1（GUJI_CUTBENCH_JOBS 可强指定）。"""
    env = os.environ.get("GUJI_CUTBENCH_JOBS")
    if env:
        return max(1, int(env))
    n = min(cap, os.cpu_count() or 1)
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                n = min(n, int(int(line.split()[1]) / 1024 / 1024 / per_proc_gb))
                break
    except OSError:
        pass
    return max(1, n)


def run(a) -> None:
    bench = Path(a.bench) / a.book
    meta = json.loads((bench / "bench.json").read_text())
    work = Path(a.out)
    if work.exists():
        shutil.rmtree(work)
    copytree_ws(bench, work / "ws", ignore=shutil.ignore_patterns("gold", "ref_products"))
    env = {**os.environ, "GUJI_WORKSPACE": str(work / "ws"), "GUJI_PRODUCTS_DIR": str(work / "ws" / "products"),
           "GUJI_CODE_DRIFT": "warn", "GUJI_DATA_HOME": str(work / "datahome")}
    jobs = _safe_jobs()
    batch = int(os.environ.get("GUJI_CUTBENCH_BATCH", "30") or 30)
    logs = work / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    for vol, v in meta["vols"].items():
        pages = list(v["pages"])
        # 整册页一次交给一个 pipeline 并行跑，进程数＝核数、每个 0.6–0.8GB，大机器会把内存吃满重启（12-22 脉经/后汉书 bench 断机）；
        # 改成分批（每批 batch 页，做完落盘再下一批）、进程数按核数与可用内存封顶、子进程输出写文件不留内存。页间互相独立，分批不改产物。
        for i in range(0, len(pages), batch):
            part = pages[i:i + batch]
            cmd = [sys.executable, "-m", "open_guji_cv", "pipeline", a.pipeline, vol, "-w", str(work / "ws"),
                   "--from", "cut", "--to", "cut", "--pages", ",".join(map(str, part)), "--force",
                   "--no-pack", "--no-prep", "--allow-cv-mismatch", "--why", "cut-bench", "--jobs", str(jobs)]
            if a.params:
                cmd += ["--params", a.params]
            lf = logs / f"{vol}-{i // batch:03d}.log"
            with open(lf, "w", encoding="utf-8") as fh:
                r = subprocess.run(cmd, env=env, stdout=fh, stderr=subprocess.STDOUT, check=False)
            if r.returncode:
                print(lf.read_text(encoding="utf-8", errors="replace")[-6000:])
                raise SystemExit(f"{vol} 跑失败（第 {i // batch + 1} 批，日志 {lf}）")
    print(f"跑完 → {work}/ws/products")


# ---------------------------------------------------------------- 打分
def _poly_box(q):
    xs = [p[0] for p in q]
    ys = [p[1] for p in q]
    return min(xs), min(ys), max(xs), max(ys)


def _iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def _final_empty(pred_vol: Path, page: int) -> dict | None:
    """一页里 `cell_shrink` 判成空格（`cell_type: empty`，多是列尾框线、污点、上一字伸下来的笔脚）的格：
    {列号: {(slot, sub)…}}；没有 cell_shrink 产物返回 None。"""
    f = pred_vol / "cell_shrink" / _pj(page)
    if not f.exists():
        return None
    out: dict = {}
    for col in json.loads(f.read_text()).get("char_index", {}).get("columns", []):
        for ch in col.get("chars", []):
            if ch.get("cell_type") == "empty":
                try:
                    c = int(str(ch["id"]).split(":")[2])
                except (KeyError, IndexError, ValueError):
                    continue
                out.setdefault(c, set()).add((ch.get("slot"), ch.get("sub")))
    return out


def _pred_cols(pred_vol: Path, page: int, final: bool = False) -> dict | None:
    """一页预测的列 → {列号: [非空白格…]}；没有 row_segment 产物返回 None（缺页，调用方记缺、不崩）。
    `final`：按最终产物算——`cell_shrink` 判成空格的格不算字（没有 cell_shrink 产物的页照 row_segment 算）。"""
    f = pred_vol / "row_segment" / _pj(page)
    if not f.exists():
        return None
    d = json.loads(f.read_text())["cells"]
    empty = (_final_empty(pred_vol, page) or {}) if final else {}
    out = {}
    for col in d["columns"]:
        drop = empty.get(col["col"], ())
        out[col["col"]] = [c for c in col.get("cells", []) if c.get("kind") not in ("blank", None)
                           and (c.get("slot"), c.get("sub")) not in drop]
    return out


def _match(gold_cells, pred_cells, thr=0.75):
    gb = [_poly_box(g["quad"]) for g in gold_cells]
    pb = [_poly_box(p["quad_page"]) for p in pred_cells]
    pairs = sorted(((_iou(g, p), i, j) for i, g in enumerate(gb) for j, p in enumerate(pb)), reverse=True)
    ug, up, tp = set(), set(), 0
    for v, i, j in pairs:
        if v < thr:
            break
        if i in ug or j in up:
            continue
        ug.add(i); up.add(j); tp += 1
    return tp


#: 半宽格（雙行小注 a／b）：格线落在金标上下 ≤ COARSE_TOL×本列金标中位字高就算对（CV0 2026-11-29 定：两行各写各的，
#: 字缝宽，线在同一白缝里挪 10–25px 半宽格 IoU 就掉到 0.75 下，不算切错）
HALF_KINDS = ("jiazhu_a", "jiazhu_b")


def _xover(a, b) -> float:
    """两框左右重叠占窄的那个的比例（只用来配对：雙行小注 a／b 两行并排，只比 y 会配错边）。"""
    w = min(a[2] - a[0], b[2] - b[0])
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) / w if w > 0 else 0.0


def _yiou(a, b) -> float:
    i = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    u = (a[3] - a[1]) + (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def _match_y(gold_cells, pred_cells, thr=0.75, half_tol: float | None = None):
    """列全对新口径（CV0 2026-11-29）：只比 y——左右重叠过半、同为整格或同为半格的才配对，配上的按上下 IoU ≥ thr 算对；
    半宽格（`HALF_KINDS`）上下沿都离金标 ≤ `half_tol` 像素也算对。返回 (对上的格数, 对上那些格的左右 IoU 列表)。"""
    gb = [_poly_box(g["quad"]) for g in gold_cells]
    pb = [_poly_box(p["quad_page"]) for p in pred_cells]
    pairs = []
    for i, g in enumerate(gb):
        half = half_tol is not None and gold_cells[i].get("kind") in HALF_KINDS
        for j, p in enumerate(pb):
            if _xover(g, p) < 0.5 or (gold_cells[i].get("kind") in HALF_KINDS) != (pred_cells[j].get("kind") in HALF_KINDS):
                continue                  # 整格与半格不互配（只比 y 时整格会把并排的半格吞下，kind 判反要算错）
            v = _yiou(g, p)
            if v >= thr or (half and max(abs(p[1] - g[1]), abs(p[3] - g[3])) <= half_tol):
                pairs.append((v, i, j))
    pairs.sort(reverse=True)
    ug, up, xs = set(), set(), []
    for v, i, j in pairs:
        if i in ug or j in up:
            continue
        ug.add(i); up.add(j)
        g, p = gb[i], pb[j]
        xi = max(0.0, min(g[2], p[2]) - max(g[0], p[0]))
        xu = (g[2] - g[0]) + (p[2] - p[0]) - xi
        xs.append(xi / xu if xu > 0 else 0.0)
    return len(ug), xs


def _split_through(gold_cells, pred_cells, frac=0.15) -> int:
    """劈字：预测格的上下边界落在某个金标字（同一道）中间，离字的上下沿都超过字高 frac。"""
    n = 0
    for g in gold_cells:
        x0, y0, x1, y1 = _poly_box(g["quad"])
        h = y1 - y0
        for p in pred_cells:
            px0, py0, px1, py1 = _poly_box(p["quad_page"])
            if min(x1, px1) - max(x0, px0) < 0.5 * min(x1 - x0, px1 - px0):
                continue
            for y in (py0, py1):
                if y0 + frac * h < y < y1 - frac * h:
                    n += 1
                    break
    return n


#: 粗档（Sheldon 11-25「实际切线在金标上下不远就算对」）：格的上下沿离金标 ≤ COARSE_TOL × 本列金标中位字高
COARSE_TOL = 0.25
#: 整列跟丢（`lost_cols`，CV0 2026-12-01 定、CV2 定口径）：一列里「劈字格」或「错切格」占该列金标格数的一半以上，或劈字 ≥ LOST_SPLIT_ABS，
#: 取先到者。劈字格＝`_split_through`（预测格线落在金标字中间）；错切格＝金标格里 y 没配上预测格的（`n_gold − ty`，同列全对的判法）。
#: 平均数盖不住 046:79:1 这类灾难列（开竖线跟踪后整列格线逐格切进字里，劈字 0→37，列全对只差 1 列）。
LOST_FRAC = 0.5
LOST_SPLIT_ABS = 10


def is_lost(n_gold: int, matched: int, split: int) -> bool:
    """一列是否「整列跟丢」：max(劈字格, 错切格) ≥ ceil(0.5×金标格数)，或劈字 ≥ 10。"""
    if n_gold <= 0:
        return False
    return split >= LOST_SPLIT_ABS or max(split, n_gold - matched) >= LOST_FRAC * n_gold
#: 细档穿墨：切线所在 ±1 行、本格左右 15% 内收的范围里墨占比 > INK_CUT 算穿墨
INK_CUT = 0.08


def _raw_dir(bench: Path, vol: str) -> Path:
    vy = bench / "books" / f"{vol}.yaml"
    raw = f"data_full/{vol}"
    if vy.exists():
        import yaml
        raw = (yaml.safe_load(vy.read_text()) or {}).get("raw_dir") or raw
    return bench / raw


def _ink_page(bench: Path, vol: str, page: int):
    """原图二值墨（True＝墨），读不到返回 None（细档穿墨就不算）。"""
    try:
        import cv2

        from ..utils.image_io import imread as cv_imread
    except ImportError:
        return None
    f = _raw_dir(bench, vol) / f"{page}.png"
    im = cv_imread(str(f), cv2.IMREAD_GRAYSCALE) if f.exists() else None
    return None if im is None else im < 128


def _line_ink(ink, W: int, box, y: float) -> float:
    x0, _, x1, _ = box
    w = x1 - x0
    X0, X1 = int(W - x1 + 0.15 * w), int(W - x0 - 0.15 * w)
    yi = round(y)
    if X1 <= X0 or yi < 1 or yi >= ink.shape[0] - 1:
        return 0.0
    return float(ink[yi - 1:yi + 2, X0:X1].max(axis=0).mean())


def _edges(gold_cells, pred_cells, ink, W):
    """字数、类型都对上的列：逐格上下沿对比。返回 [(|dy| 像素, |dy|/字高, 预测线穿墨, 金标线穿墨)]。"""
    import statistics
    hs = [_poly_box(g["quad"])[3] - _poly_box(g["quad"])[1] for g in gold_cells]
    m = statistics.median(hs) if hs else 1.0
    out = []
    seen = set()
    for g, p in zip(gold_cells, pred_cells):
        gb, pb = _poly_box(g["quad"]), _poly_box(p["quad_page"])
        for gy, py in ((gb[1], pb[1]), (gb[3], pb[3])):
            key = round(gy)
            if key in seen:          # 相邻两格共用的切线只算一次
                continue
            seen.add(key)
            pi = _line_ink(ink, W, gb, py) if ink is not None else None
            gi = _line_ink(ink, W, gb, gy) if ink is not None else None
            out.append((abs(py - gy), abs(py - gy) / m, pi, gi))
    return out


def _split_of(meta: dict) -> dict:
    """(册, 页) → 测试集名（bench.json `splits`：random／hard）；没划分的页不在表里。"""
    out = {}
    for name, vols in (meta.get("splits") or {}).items():
        for vol, pages in vols.items():
            for p in pages:
                out[(str(vol), int(p))] = name
    return out


def is_ai_level(g: dict) -> bool:
    """这一列是否只有 AI 看过（金标行 `review[]` 里有 `actor_level: ai`，且没有人看过）。
    ai 级列常是体检包自己的切分回收成金标（col_exact 必然≈1，循环），sheldon 12-06 定：分层计分，
    主分只算非 ai 级，ai 级单独报 `by_actor["ai"]` 当回归集；`include_ai=True`（CLI `--include-ai`）才并回主分。"""
    lv = [str(r.get("actor_level") or "") for r in g.get("review") or []]
    return "ai" in lv and "human" not in lv


def iter_gold(bench: Path, only=("human", "checked")):
    """逐列金标（跳过 retired、needs_fix 与不在 `only` 里的来源）：yield (册, 页, 金标行)。"""
    meta = json.loads((bench / "bench.json").read_text())
    for vol, v in meta["vols"].items():
        for page in v["pages"]:
            f = bench / "gold" / f"{vol}-{page:04d}.jsonl"
            if not f.exists():
                continue
            for line in f.read_text().splitlines():
                if not line.strip():
                    continue
                g = json.loads(line)
                if g["label_origin"] not in only or g.get("status") in ("retired", "needs_fix"):
                    continue
                yield vol, page, g


#: 生产里「人定切分」的列级／格级裁决（`doc/2-切字/切分覆盖.md` 第 7、8、10–13 条），都按 册:页:列 记
PIN_KINDS = ("manual-cells", "column-slots", "touching-cuts", "solo-notes", "head-raise-columns")


def pinned_cols(data: Path | None, vol_of=None) -> dict:
    """中心库数据目录 → {"册:页:列": [裁决种类…]}：生产里有人定切分的列（status 不是 active 的不算）。
    bench 量算法、不带人裁（跑时不读这些裁决），但这些列在生产里听人的，算法切得对不对不代表生产效果，
    所以打分时单独分层（`by_pinned`），不进主指标与翻转护栏（CV0 2026-11-30 定）。`vol_of`：裁决里的册名 → 金标册名。"""
    out: dict = {}
    root = Path(data) / "feedback" / "verdicts" / "char-segmentation" if data else None
    if root is None or not root.is_dir():
        return out
    for kind in PIN_KINDS:
        f = root / kind / "items.jsonl"
        if not f.is_file():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            an = d.get("anchor") or {}
            if d.get("status", "active") != "active" or an.get("page") is None or an.get("col") is None:
                continue
            vol = vol_of(an.get("book")) if vol_of else str(an.get("book"))
            if vol is None:
                continue
            ks = out.setdefault(f"{vol}:{int(an['page'])}:{int(an['col'])}", [])
            if kind not in ks:
                ks.append(kind)
    return out


def pinned_exact(bench: Path, products_root: Path, data: Path | None, vol_of=None, include_ai: bool = False) -> dict:
    """出 v0.1 硬闸②的「钉列 pinned_exact」：对**生产产物包（带人钉）**逐列比金标（GM2 口径，CV0 12-05 定）。
    与 cut-2d 的 `by_pinned.pinned` 不是一回事：cut-2d 不读人裁、量的是算法裸切在钉列（难列）上的准确率（史記常见 0.4 上下），
    不能拿来过硬闸；硬闸要的是「钉进去之后」的产物。`products_root`＝`<ws>/products`（`pack fetch --to` 解出的根，含各册 row_segment）。
    返回 {pinned: {n, exact, bad:[键…]}, free: {…}, whole: {…}}；`bad` 逐列要查清（钉错重钉、金标错改金标）。"""
    pins = pinned_cols(data, vol_of)
    r = score_dir(Path(bench), Path(products_root), pinned=pins, include_ai=include_ai)
    out = {"pinned": {"n": 0, "exact": 0, "bad": []}, "free": {"n": 0, "exact": 0, "bad": []}}
    for k, v in sorted(r["cols"].items()):
        d = out["pinned" if v.get("pinned") else "free"]
        d["n"] += 1
        d["exact"] += 1 if v["exact"] else 0
        if not v["exact"]:
            d["bad"].append(k)
    out["whole"] = {"n": out["pinned"]["n"] + out["free"]["n"], "exact": out["pinned"]["exact"] + out["free"]["exact"]}
    out["pages_missing"] = r["pages_missing"]
    return out


def score_dir(bench: Path, pred_root: Path, only=("human", "checked"), pinned=None, final: bool = False,
              include_ai: bool = False) -> dict:
    """`pinned`（`pinned_cols` 的结果）里的列只进 `by_pinned`／`cols`（带 `pinned`），不进任何主计数。
    `final`：预测格按最终产物取（见 `_pred_cols`）；只有出口闸的真值用，cut-2d 量的是 row_segment 本身，不开。"""
    pinned = pinned or {}
    meta = json.loads((bench / "bench.json").read_text())
    split_of = _split_of(meta)
    res = {"columns": 0, "L1_count_ok": 0, "L1_kinds_ok": 0, "L2_col_exact": 0, "L2_col_exact_strict": 0, "x_iou": [],
           "gold_cells": 0, "pred_cells": 0,
           "tp": 0, "split": 0, "lost_cols": 0, "lost_list": [], "by_origin": {}, "by_set": {}, "cols": {},
           "coarse_cols": 0, "coarse_edges_ok": 0, "edges": 0, "edge_dy": [], "ink_cut_pred": 0, "ink_cut_gold": 0,
           "pages_missing": [], "missing_cols": 0,
           "by_pinned": {k: {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0} for k in ("free", "pinned")},
           "by_actor": {"ai": {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0}}, "include_ai": include_ai}
    from .testset import scored
    for vol, v in meta["vols"].items():
        for page in v["pages"]:
            if not scored(meta, vol, page):                  # 只冻结、不计分的页（frozen_only，cut_split: none）
                continue
            pred = _pred_cols(pred_root / vol, page, final=final)
            page_missing = pred is None                      # 缺页：该页金标列照样进分母、记错、记缺（CV0 11-30）
            if page_missing:
                res["pages_missing"].append(f"{vol}:{page}")
                pred = {}
            ink = _ink_page(bench, vol, page)
            W = ink.shape[1] if ink is not None else 0
            for line in (bench / "gold" / f"{vol}-{page:04d}.jsonl").read_text().splitlines():
                g = json.loads(line)
                if g["label_origin"] not in only or g.get("status") in ("retired", "needs_fix"):
                    continue
                pc = pred.get(g["col"], [])
                k_ok = len(pc) == g["n"]
                kinds_ok = [c["kind"] for c in pc] == g["kinds"]
                tp = _match(g["cells"], pc)
                strict = tp == g["n"] == len(pc)
                cells_k = [dict(c, kind=c.get("kind") or k) for c, k in zip(g["cells"], g["kinds"])]
                hs = sorted(_poly_box(c["quad"])[3] - _poly_box(c["quad"])[1] for c in cells_k if c["kind"] == "char") \
                    or sorted(_poly_box(c["quad"])[3] - _poly_box(c["quad"])[1] for c in cells_k)
                half_tol = COARSE_TOL * hs[len(hs) // 2] if hs else None
                ty, xs = _match_y(cells_k, pc, half_tol=half_tol)
                exact = ty == g["n"] == len(pc)
                sp = _split_through(g["cells"], pc)
                ckey = f"{vol}:{page}:{g['col']}"
                if is_ai_level(g) and not include_ai:         # ai 级：单独报，不进主指标（sheldon 12-06）
                    ba = res["by_actor"]["ai"]
                    ba["columns"] += 1; ba["L1_count_ok"] += k_ok; ba["L2_col_exact"] += exact
                    continue
                bp = res["by_pinned"]["pinned" if ckey in pinned else "free"]
                bp["columns"] += 1; bp["L1_count_ok"] += k_ok; bp["L2_col_exact"] += exact
                if ckey in pinned:                           # 生产里人定切分的列：单独分层，不进主指标（CV0 11-30）
                    res["cols"][ckey] = {"origin": g["label_origin"], "set": split_of.get((str(vol), int(page)), "-"),
                                         "n_gold": g["n"], "n_pred": len(pc), "count_ok": k_ok, "exact": exact,
                                         "exact_strict": strict, "split": sp, "coarse": False, "missing": page_missing,
                                         "pinned": pinned[ckey]}
                    continue
                res["x_iou"] += xs
                lost = (not page_missing) and is_lost(g["n"], ty, sp)   # 缺页归可信门，不当跟丢
                if lost:
                    res["lost_cols"] += 1
                    res["lost_list"].append(ckey)
                res["columns"] += 1
                res["L1_count_ok"] += k_ok
                res["L1_kinds_ok"] += kinds_ok
                res["L2_col_exact"] += exact
                res["L2_col_exact_strict"] += strict
                res["gold_cells"] += g["n"]
                res["pred_cells"] += len(pc)
                res["tp"] += tp
                res["split"] += sp
                coarse = False
                if kinds_ok and k_ok:
                    ed = _edges(g["cells"], pc, ink, W)
                    ok_e = sum(e[1] <= COARSE_TOL for e in ed)
                    coarse = ok_e == len(ed)
                    res["edges"] += len(ed); res["coarse_edges_ok"] += ok_e
                    res["edge_dy"] += [e[0] for e in ed]
                    res["ink_cut_pred"] += sum(1 for e in ed if e[2] is not None and e[2] > INK_CUT)
                    res["ink_cut_gold"] += sum(1 for e in ed if e[3] is not None and e[3] > INK_CUT)
                res["coarse_cols"] += coarse
                o = res["by_origin"].setdefault(g["label_origin"], {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0, "coarse": 0})
                o["columns"] += 1; o["L1_count_ok"] += k_ok; o["L2_col_exact"] += exact; o["coarse"] += coarse
                ts = split_of.get((str(vol), int(page)), "-")
                t = res["by_set"].setdefault(ts, {"columns": 0, "L1_count_ok": 0, "L2_col_exact": 0})
                t["columns"] += 1; t["L1_count_ok"] += k_ok; t["L2_col_exact"] += exact
                res["cols"][f"{vol}:{page}:{g['col']}"] = {"origin": g["label_origin"], "set": ts, "n_gold": g["n"], "n_pred": len(pc),
                                                         "count_ok": k_ok, "exact": exact, "exact_strict": strict,
                                                         "split": sp, "coarse": coarse, "missing": page_missing, "lost": lost}
                res["missing_cols"] += page_missing
    return finalize_score(res)


def finalize_score(res: dict) -> dict:
    """由原始计数算 P／R／F1、x_iou_mean、edge_dy_px；`x_iou_raw`／`edge_dy_raw` 留着，供页段结果合并（`merge_parts`）重算。"""
    P = res["tp"] / res["pred_cells"] if res["pred_cells"] else 0
    R = res["tp"] / res["gold_cells"] if res["gold_cells"] else 0
    res["cell_P"], res["cell_R"] = round(P, 4), round(R, 4)
    res["cell_F1"] = round(2 * P * R / (P + R), 4) if P + R else 0
    xs = res.pop("x_iou")
    res["x_iou_raw"] = list(xs)
    res["x_iou_mean"] = round(sum(xs) / len(xs), 4) if xs else None
    dy = sorted(res.pop("edge_dy"))
    res["edge_dy_raw"] = list(dy)
    q = lambda f: round(dy[min(len(dy) - 1, int(f * len(dy)))], 1) if dy else None
    res["edge_dy_px"] = {"median": q(0.5), "p90": q(0.9), "p99": q(0.99), "mean": round(sum(dy) / len(dy), 1) if dy else None}
    return res


def col_exact(g: dict, pc: list) -> bool:
    """一列预测格（非空白）与金标行是否「列全对」（口径同 `score_dir` 的 L2_col_exact：只比 y、小注半格粗档）。"""
    cells_k = [dict(c, kind=c.get("kind") or k) for c, k in zip(g["cells"], g["kinds"])]
    hs = sorted(_poly_box(c["quad"])[3] - _poly_box(c["quad"])[1] for c in cells_k if c["kind"] == "char") \
        or sorted(_poly_box(c["quad"])[3] - _poly_box(c["quad"])[1] for c in cells_k)
    half_tol = COARSE_TOL * hs[len(hs) // 2] if hs else None
    ty, _ = _match_y(cells_k, pc, half_tol=half_tol)
    return ty == g["n"] == len(pc)


def _alt_origin(col: dict) -> str:
    """一份备选列的来源：有 `origin` 字段用它（多备选 `alt_k`），旧产物从列旗的前缀认（alt_cut／alt_nojz／alt_cuts／alt_cells）。"""
    if col.get("origin"):
        return str(col["origin"])
    for f in col.get("flags") or []:
        for k in ("alt_cells", "alt_cuts", "alt_nojz", "alt_cut"):
            if str(f).startswith(k):
                return k
    return "?"


def _pred_alts(pred_vol: Path, page: int) -> dict:
    """一页的备选列 → {列号: [(来源, [非空白格…]), …]}（`PageCells.alt_columns`，一列可有多份）。"""
    f = pred_vol / "row_segment" / _pj(page)
    if not f.exists():
        return {}
    out: dict = {}
    for col in json.loads(f.read_text())["cells"].get("alt_columns") or []:
        out.setdefault(col["col"], []).append(
            (_alt_origin(col), [c for c in col.get("cells", []) if c.get("kind") not in ("blank", None)]))
    return out


def alt_cover(bench: Path, pred_root: Path, only=("human", "checked")) -> dict:
    """A 层候选覆盖（跨板块接口第二节，CV2）：主切法切错的列里，备选（`alt_columns`）含一份「列全对」切法的比例。
    同时报：有备选的错列数、好列上多出的备选数（下游误换的风险面）、好列的备选里也全对的份数、每份来源的命中数、
    候选倍数（(列数＋备选份数)／列数）、主切法＋备选里挑最好的那份时的列全对上限（oracle）。"""
    meta = json.loads((bench / "bench.json").read_text())
    split_of = _split_of(meta)
    from .testset import scored
    res = {"columns": 0, "wrong": 0, "wrong_with_alt": 0, "covered": 0, "good": 0, "good_with_alt": 0, "alts": 0,
           "alts_on_good": 0, "alts_on_good_exact": 0, "by_origin": {}, "by_set": {}, "cols": {}, "missing_cols": 0}
    for vol, v in meta["vols"].items():
        for page in v["pages"]:
            if not scored(meta, vol, page):
                continue
            pred = _pred_cols(pred_root / vol, page)
            missing = pred is None
            alts = _pred_alts(pred_root / vol, page)
            for line in (bench / "gold" / f"{vol}-{page:04d}.jsonl").read_text().splitlines():
                g = json.loads(line)
                if g["label_origin"] not in only or g.get("status") in ("retired", "needs_fix"):
                    continue
                main_ok = col_exact(g, (pred or {}).get(g["col"], []))
                al = alts.get(g["col"], [])
                hit = [o for o, cells in al if col_exact(g, cells)]
                ts = split_of.get((str(vol), int(page)), "-")
                t = res["by_set"].setdefault(ts, {"wrong": 0, "wrong_with_alt": 0, "covered": 0, "good": 0, "good_with_alt": 0})
                res["columns"] += 1
                res["alts"] += len(al)
                res["missing_cols"] += missing
                for o, _c in al:
                    b = res["by_origin"].setdefault(o, {"alts": 0, "on_wrong": 0, "hit_wrong": 0, "on_good": 0})
                    b["alts"] += 1
                    b["on_good" if main_ok else "on_wrong"] += 1
                for o in set(hit):
                    if not main_ok:
                        res["by_origin"][o]["hit_wrong"] += 1
                if main_ok:
                    res["good"] += 1; t["good"] += 1
                    res["good_with_alt"] += bool(al); t["good_with_alt"] += bool(al)
                    res["alts_on_good"] += len(al)
                    res["alts_on_good_exact"] += len(hit)
                else:
                    res["wrong"] += 1; t["wrong"] += 1
                    res["wrong_with_alt"] += bool(al); t["wrong_with_alt"] += bool(al)
                    res["covered"] += bool(hit); t["covered"] += bool(hit)
                res["cols"][f"{vol}:{page}:{g['col']}"] = {
                    "main_ok": main_ok, "n_alt": len(al), "covered": bool(hit), "hit": sorted(set(hit)),
                    "origins": [o for o, _c in al], "set": ts, "origin": g["label_origin"], "n_gold": g["n"],
                    "n_alt_cells": [len(c) for _o, c in al], "missing": missing}
    n = res["columns"] or 1
    res["cover"] = round(res["covered"] / res["wrong"], 4) if res["wrong"] else None
    res["oracle_col_exact"] = round((res["good"] + res["covered"]) / n, 4)
    res["cand_ratio"] = round((res["columns"] + res["alts"]) / n, 3)
    return res


def score(a) -> None:
    bench = Path(a.bench) / a.book
    r = score_dir(bench, Path(a.pred) / "ws" / "products", include_ai=getattr(a, "include_ai", False))
    n = r["columns"]
    print(f"{a.book}：{n} 列")
    print(f"  L1 字数全对 {r['L1_count_ok']}/{n}  类型序列全对 {r['L1_kinds_ok']}/{n}")
    print(f"  L2 列全对 {r['L2_col_exact']}/{n}  格 P {r['cell_P']} R {r['cell_R']} F1 {r['cell_F1']}  劈字 {r['split']}")
    print(f"  粗档（格沿离金标 ≤{COARSE_TOL} 字高）列对 {r['coarse_cols']}/{n}  切线对 {r['coarse_edges_ok']}/{r['edges']}")
    print(f"  细档 切线偏移 px 中位 {r['edge_dy_px']['median']} 均值 {r['edge_dy_px']['mean']} p90 {r['edge_dy_px']['p90']} p99 {r['edge_dy_px']['p99']}"
          f"  穿墨线 预测 {r['ink_cut_pred']} / 金标 {r['ink_cut_gold']}（共 {r['edges']} 条）")
    for o, v in r["by_origin"].items():
        print(f"  [{o}] {v['columns']} 列：字数全对 {v['L1_count_ok']}  列全对 {v['L2_col_exact']}  粗档列对 {v['coarse']}")
    ba = r["by_actor"]["ai"]
    if ba["columns"]:
        print(f"  [ai 级，不进主分，当回归集] {ba['columns']} 列：字数全对 {ba['L1_count_ok']}  列全对 {ba['L2_col_exact']}（循环金标，不能证明达标）")
    for o, v in sorted(r["by_set"].items()):
        print(f"  测试集 {o}：{v['columns']} 列  字数全对 {v['L1_count_ok']}  列全对 {v['L2_col_exact']}")
    if a.against:
        b = score_dir(bench, Path(a.against) / "ws" / "products", include_ai=getattr(a, "include_ai", False))
        flips = [(k, b["cols"][k]["exact"], v["exact"]) for k, v in r["cols"].items() if k in b["cols"] and b["cols"][k]["exact"] != v["exact"]]
        print(f"  对照 {a.against}：列全对 {b['L2_col_exact']} → {r['L2_col_exact']}；粗档列对 {b['coarse_cols']} → {r['coarse_cols']}；翻转 {len(flips)} 列")
        for k, x, y in flips:
            print(f"    {k}: {'对' if x else '错'} → {'对' if y else '错'}")
    if a.json:
        Path(a.json).write_text(json.dumps(r, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- 出口闸 cut_gate 的检出率、误报率（L5）
def _gate_cols(pred_vol: Path, page: int) -> dict | None:
    """一页的出口闸裁决 → {列号: {"block": [...], "flag": [...]}}。读 `cut_gate/pNNNN.json`（两种产物同一文件）；
    没有闸产物返回 None（那页不计）。block＝admitted 为假的原因（页级不收也算到每列），flag＝flags／碎格。"""
    f = pred_vol / "cut_gate" / _pj(page)
    if not f.exists():
        return None
    d = json.loads(f.read_text())
    out: dict = {}

    def add(col, kind, why):
        out.setdefault(col, {"block": [], "flag": []})[kind].append(why)

    for key, tag in (("gate_manifest", "2列"), ("row_segment_gate_manifest", "2格")):
        m = d.get(key)
        if not m:
            continue
        cols = [c["col"] for c in m.get("columns", [])]
        if not m.get("admitted", True):
            for c in cols:
                add(c, "block", f"{tag}页:" + "；".join(m.get("reject", []))[:60])
        for c in m.get("columns", []):
            out.setdefault(c["col"], {"block": [], "flag": []})
            if not c.get("admitted", True):
                add(c["col"], "block", f"{tag}:" + "；".join(c.get("reject", []))[:60])
            for x in c.get("flags", []):
                add(c["col"], "flag", f"{tag}:" + x[:60])
            if c.get("sliver_slots"):
                add(c["col"], "flag", f"{tag}:L4 碎格 {c['sliver_slots']}")
    return out


def _reason(why: str) -> str:
    """闸原因句 → 判据名（「2格:cut_touching：3 条…」→「2格:cut_touching」）。"""
    head = why.split("：")[0]
    return head.split(" ")[0] if not head.startswith(("2列:", "2格:")) else head.split(" ")[0][:40]


#: 只说明图像状况、本身不表示「这列可疑」的列旗（闸的旗文自己写着「图像极限，flag 不算错」）。
#: 2026-12-03 CV2 实测：脉经 695 列、史記 275 列上，带这两条旗的列的坏列率与全体持平
#: （脉经粘连 ≥1 条 5.8% 对全体 5.6%，≥5 条 7.9%；条数门槛怎么取都分不开好坏列），
#: 九成好列带着它，把「拦或旗」这一档冲得没有分辨力。量闸时另报一档 suspect，不计这两条。
INFO_FLAGS = ("cut_touching", "cut_improvable")


def _is_info(why: str) -> bool:
    return _reason(why).split(":", 1)[-1] in INFO_FLAGS


def gate_metrics(bench: Path, pred_root: Path, truth: str = "exact", only=("human", "checked"), pinned=None,
                 final: bool = True) -> dict:
    """出口闸量法（四大步验收 L5，CV2 2026-11-28）：以 cut-bench 金标对现役切分的打分当真值
    （`truth`＝exact：列全对；count：字数全对），闸的裁决分三档——
    block（admitted 为假，下游不收）、suspect（block，或带「说明性旗」`INFO_FLAGS` 以外的任一旗）、
    any（block 或 flag）。每档报
    检出率＝闸命中的坏列／坏列，误报率＝闸命中的好列／好列，精确率＝坏列／闸命中列。
    只算有闸产物的页；闸产物与切分产物须是同一次 run（同一份产物根）。

    `final`（2026-12-03 起缺省，CV0 定）：真值按**最终产物**算——`row_segment` 的格里 `cell_shrink` 判成空格的不算字，
    剩下的格再对金标。金标仍是裁判：金标没有的格被清掉＝对（列尾框线、污点不再把好列算坏）；金标是字而产物清空＝
    丢字，字数对不上记坏、不从分母拿掉（`dropped`）。旧口径（只看 row_segment）的数留在 `rs` 里当副指标。
    字框长进邻字、被切这类框级错不在这里判：cut-bench 的紧框没跟着线位订正、直线格线也表达不了字间交错
    （史記越线 0.3 格高以上的 5 格全是金标线从字中间过），框级真值在 `cut-gate-cell` 的人标格上。"""
    sc = score_dir(bench, pred_root, only, pinned=pinned, final=final)
    res = {"truth": truth, "scoring": "final" if final else "row_segment", "pages_no_gate": [], "columns": 0, "bad": 0, "good": 0,
           "tiers": {t: {"hit_bad": 0, "hit_good": 0} for t in ("block", "suspect", "any")}, "by_set": {}, "by_reason": {},
           "missed": [], "false_alarm": [], "cols": {},
           "by_pinned": {"columns": 0, "bad": 0, "any_hit_bad": 0, "any_hit_good": 0}}
    cache: dict = {}
    res["missing"] = sum(1 for c in sc["cols"].values() if c.get("missing"))
    for key, c in sc["cols"].items():
        if c.get("missing"):                                 # 缺切分产物的页不算好坏（另报 missing，交可信门判）
            continue
        vol, page, col = key.rsplit(":", 2)
        pk = (vol, int(page))
        if pk not in cache:
            cache[pk] = _gate_cols(pred_root / vol, int(page))
            if cache[pk] is None:
                res["pages_no_gate"].append(f"{vol}:{page}")
        g = cache[pk]
        if g is None:
            continue
        v = g.get(int(col), {"block": [], "flag": []})
        bad = not c["exact_strict" if truth == "exact" else "count_ok"]     # 格的比法仍是旧严口径（整框 IoU）
        if c.get("pinned"):                                  # 人定切分的列：单独分层，不进检出率／误报率（CV0 11-30）
            hit = bool(v["block"] or v["flag"])
            bp = res["by_pinned"]
            bp["columns"] += 1; bp["bad"] += bad; bp["any_hit_bad"] += hit and bad; bp["any_hit_good"] += hit and not bad
            res["cols"][key] = {"bad": bad, "block": bool(v["block"]), "any": hit, "set": c.get("set", "-"), "pinned": c["pinned"]}
            continue
        res["columns"] += 1
        res["bad" if bad else "good"] += 1
        sus = bool(v["block"] or any(not _is_info(w) for w in v["flag"]))
        res["cols"][key] = {"bad": bad, "block": bool(v["block"]), "suspect": sus, "any": bool(v["block"] or v["flag"]),
                            "set": c.get("set", "-")}
        s = res["by_set"].setdefault(c.get("set", "-"), {"columns": 0, "bad": 0, "block_hit_bad": 0, "block_hit_good": 0,
                                                       "any_hit_bad": 0, "any_hit_good": 0})
        s["columns"] += 1; s["bad"] += bad
        for t, hit in (("block", bool(v["block"])), ("suspect", sus), ("any", bool(v["block"] or v["flag"]))):
            if hit:
                res["tiers"][t]["hit_bad" if bad else "hit_good"] += 1
                if t != "suspect":
                    s[f"{t}_hit_{'bad' if bad else 'good'}"] += 1
        for why in {_reason(w) for w in v["block"] + v["flag"]}:     # 按判据分报：哪条判据在抓坏列、哪条在误报
            br = res["by_reason"].setdefault(why, {"hit_bad": 0, "hit_good": 0})
            br["hit_bad" if bad else "hit_good"] += 1
        if bad and not (v["block"] or v["flag"]):
            res["missed"].append({"col": key, "n_gold": c["n_gold"], "n_pred": c["n_pred"]})
        if not bad and (v["block"] or v["flag"]):
            res["false_alarm"].append({"col": key, "why": (v["block"] + v["flag"])[:3]})
    for x in res["by_reason"].values():
        x["recall"] = round(x["hit_bad"] / res["bad"], 4) if res["bad"] else None
        x["false_alarm_rate"] = round(x["hit_good"] / res["good"], 4) if res["good"] else None
    for t, x in res["tiers"].items():
        hit = x["hit_bad"] + x["hit_good"]
        x["recall"] = round(x["hit_bad"] / res["bad"], 4) if res["bad"] else None
        x["false_alarm_rate"] = round(x["hit_good"] / res["good"], 4) if res["good"] else None
        x["precision"] = round(x["hit_bad"] / hit, 4) if hit else None
    if final:                                                # 副指标：旧口径（row_segment 的格对金标）
        old = gate_metrics(bench, pred_root, truth, only, pinned=pinned, final=False)
        res["rs"] = {"bad": old["bad"], "good": old["good"], "tiers": old["tiers"]}
        free = [k for k, v in res["cols"].items() if not v.get("pinned") and k in old["cols"]]
        res["dropped"] = sorted(k for k in free if res["cols"][k]["bad"] and not old["cols"][k]["bad"])     # 金标是字、产物清空
        res["junk_ok"] = sorted(k for k in free if not res["cols"][k]["bad"] and old["cols"][k]["bad"])     # 清掉的不是字
    return res


def gate(a) -> None:
    bench = Path(a.bench) / a.book
    r = gate_metrics(bench, Path(a.pred) / "ws" / "products", truth=a.truth)
    print(f"{a.book} 出口闸 cut_gate（真值＝{'列全对' if a.truth == 'exact' else '字数全对'}，按最终产物）：{r['columns']} 列，坏 {r['bad']}、好 {r['good']}")
    if r.get("rs"):
        o = r["rs"]
        print(f"  旧口径（只看 row_segment）：坏 {o['bad']}、好 {o['good']}，拦或旗检出 {o['tiers']['any']['recall']}、误报 {o['tiers']['any']['false_alarm_rate']}")
        print(f"  两口径差：丢字（金标是字、产物清空）{len(r['dropped'])} 列 {r['dropped'][:20]}；清掉的不是字 {len(r['junk_ok'])} 列 {r['junk_ok'][:20]}")
    for t, x in r["tiers"].items():
        name = {"block": "拦（admitted 假）", "suspect": "拦或可疑旗（不计 " + "、".join(INFO_FLAGS) + "）"}.get(t, "拦或旗（block＋flag）")
        print(f"  {name}：检出率 {x['hit_bad']}/{r['bad']}＝{x['recall']}  误报率 {x['hit_good']}/{r['good']}＝{x['false_alarm_rate']}  精确率 {x['precision']}")
    for k, v in sorted(r["by_set"].items()):
        print(f"  测试集 {k}：{v['columns']} 列 坏 {v['bad']}  拦或旗命中 坏 {v['any_hit_bad']}／好 {v['any_hit_good']}")
    for k, v in sorted(r["by_reason"].items(), key=lambda kv: -kv[1]["hit_bad"] - kv[1]["hit_good"]):
        print(f"  判据 {k}：命中坏 {v['hit_bad']}（检出 {v['recall']}）  命中好 {v['hit_good']}（误报 {v['false_alarm_rate']}）")
    if r["pages_no_gate"]:
        print(f"  没有闸产物、不计的页：{r['pages_no_gate']}")
    print(f"  漏检 {len(r['missed'])} 列：" + "、".join(m["col"] for m in r["missed"][:30]))
    print(f"  误报 {len(r['false_alarm'])} 列：" + "、".join(m["col"] for m in r["false_alarm"][:30]))
    if a.json:
        Path(a.json).write_text(json.dumps(r, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- 抽查页 items
def review_items(a) -> None:
    """金标草稿（默认只出 silver 列）→ guji-manager `review-pages build col_check` 的 items：
    每列从原图按格四边形外包裁出（左右各留 pad、上下留 pad），缩到高 ≤ max_h，格框换成图像素。"""
    import cv2

    from ..utils.image_io import imread as cv_imread
    from ..utils.image_io import imwrite as cv_imwrite
    bench = Path(a.bench) / a.book
    out = Path(a.out)
    (out / "img").mkdir(parents=True, exist_ok=True)
    origins = set(a.origins.split(","))
    rows_out = []
    for f in sorted((bench / "gold").glob("*.jsonl")):
        rows = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        if not rows:
            continue
        vol, page = rows[0]["vol"], rows[0]["page"]
        raw_rel = f"data_full/{vol}"
        vy = bench / "books" / f"{vol}.yaml"
        if vy.exists():
            import yaml
            raw_rel = (yaml.safe_load(vy.read_text()) or {}).get("raw_dir") or raw_rel
        im = cv_imread(str(bench / raw_rel / f"{page}.png"), cv2.IMREAD_GRAYSCALE)
        H, W = im.shape
        # 页坐标 raw_page_px@top-right：x 从右往左量，画到图上要 x_img = W - x
        def ibox(q, W=W):
            b = _poly_box(q)
            return W - b[2], b[1], W - b[0], b[3]
        allb = [ibox(c["quad"]) for r in rows for c in r["cells"]]
        if not allb:
            continue
        # 一页所有列用同一上下范围、同一比例：上下各多留 4% 页高，抬头、列端都看得全
        y0 = max(0, int(min(b[1] for b in allb) - 0.04 * H)); y1 = min(H, int(max(b[3] for b in allb) + 0.04 * H))
        k = min(1.0, a.max_h / (y1 - y0))
        for r in rows:
            if r["label_origin"] not in origins or not r["cells"] or (a.pages and page not in a.pages):
                continue
            bs = [ibox(c["quad"]) for c in r["cells"]]
            # --box tight：画字的紧框（cell_shrink／人钉的 tight，页坐标 x0,y0,x1,y1），没有紧框的格退回格四边形
            show = [(W - c["tight"][2], c["tight"][1], W - c["tight"][0], c["tight"][3]) if a.box == "tight" and c.get("tight") else b
                    for c, b in zip(r["cells"], bs)]
            x0 = max(0, int(min(b[0] for b in bs)) - a.pad); x1 = min(W, int(max(b[2] for b in bs)) + a.pad)
            crop = im[y0:y1, x0:x1]
            if k < 1.0:
                crop = cv2.resize(crop, (max(1, round(crop.shape[1] * k)), round(crop.shape[0] * k)), interpolation=cv2.INTER_AREA)
            cid = f"{a.book}:{vol}:{page}:{r['col']}"
            fn = out / "img" / (cid.replace(":", "_") + ".png")
            cv_imwrite(str(fn), crop)
            cells = [{"key": f"{cid}:{c['slot']}" + (f":{c['sub']}" if c.get("sub") is not None else ""), "kind": c["kind"],
                      "box": [round((b[0] - x0) * k, 1), round((b[1] - y0) * k, 1), round((b[2] - x0) * k, 1), round((b[3] - y0) * k, 1)]}
                     for c, b in zip(r["cells"], show)]
            rows_out.append({"id": cid, "vol": f"{a.book}·{vol}", "page": page, "col": r["col"], "img": str(fn),
                             "cells": cells, "note": {"silver": None, "human": "人工钉过"}.get(r["label_origin"], r["label_origin"])})
    with open(out / "items.jsonl", "w") as fh:
        for r in rows_out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows_out)} 列 → {out / 'items.jsonl'}")


# ---------------------------------------------------------------- 收抽查结果
def apply_review(a) -> None:
    """`guji review-pages colcheck-apply` 的结果 → 改金标：全对的 silver 列改 checked（人抽查过的算法格，当金标用），
    有错的列 status=needs_fix、tags 记错格（打分先跳过，等人裁修好再改 human）。列号形如 书:册:页:列。
    `--level`：这轮人看到什么程度。count＝只确认字数与大致位置（Sheldon 11-22：连接处切点、与边框分离都没核，
    checked 列只能当 L1 金标）；cut＝切点也核过。"""
    bench = Path(a.bench)
    res = {}
    for line in Path(a.results).read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            res[r["id"]] = r
    n = {"checked": 0, "needs_fix": 0}
    for book_dir in [d for d in bench.iterdir() if (d / "gold").is_dir()]:
        for f in sorted((book_dir / "gold").glob("*.jsonl")):
            rows = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
            ch = False
            for g in rows:
                r = res.get(f"{book_dir.name}:{g['vol']}:{g['page']}:{g['col']}")
                if not r or g["label_origin"] not in ("silver", "human") or any(x.get("round") == a.round for x in g.get("review", [])):
                    continue
                if r["label"] == "ok":
                    if g["label_origin"] == "silver":
                        g.update(label_origin="checked", checked_level=a.level)
                    g.update(status="active"); n["checked"] += 1
                elif r["label"] == "bad":
                    g.update(status="needs_fix", tags=sorted(set(g.get("tags", [])) | {"bad:" + b for b in r["bad"]})); n["needs_fix"] += 1
                g.setdefault("review", []).append({"round": a.round, "label": r["label"], "bad": r.get("bad", []), "level": a.level})
                ch = True
            if ch:
                f.write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in rows))
    print(n)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    for k in ("ws", "data", "pack", "book", "vol", "pages", "out"):
        f.add_argument("--" + k, required=True)
    f.add_argument("--overwrite", action="store_true")
    f.add_argument("--gold-from", dest="gold_from", help="现成金标目录（dataset char-segmentation/cut-bench/<书>），给了就拷它、不从包起草稿")
    r = sub.add_parser("run")
    r.add_argument("--bench", required=True); r.add_argument("--book", required=True); r.add_argument("--out", required=True)
    r.add_argument("--pipeline", default="keben_body_v2"); r.add_argument("--params")
    s = sub.add_parser("score")
    s.add_argument("--bench", required=True); s.add_argument("--book", required=True); s.add_argument("--pred", required=True)
    s.add_argument("--against"); s.add_argument("--json")
    s.add_argument("--include-ai", dest="include_ai", action="store_true", help="ai 级列并回主分（缺省不并，单独报 by_actor.ai）")
    gt = sub.add_parser("gate")
    gt.add_argument("--bench", required=True); gt.add_argument("--book", required=True); gt.add_argument("--pred", required=True)
    gt.add_argument("--truth", default="exact", choices=["exact", "count"], help="坏列的口径：列全对／字数全对")
    gt.add_argument("--json")
    v = sub.add_parser("review-items")
    v.add_argument("--bench", required=True); v.add_argument("--book", required=True); v.add_argument("--out", required=True)
    v.add_argument("--origins", default="silver"); v.add_argument("--pad", type=int, default=20)
    v.add_argument("--max-h", dest="max_h", type=int, default=1100)
    v.add_argument("--box", default="quad", choices=["quad", "tight"], help="画格四边形（切点）还是字紧框（切点＋框线分离）")
    v.add_argument("--pages", type=lambda x: set(_pages(x)), default=None, help="只出这些页")
    w = sub.add_parser("apply-review")
    w.add_argument("--bench", required=True); w.add_argument("--results", required=True); w.add_argument("--round", required=True)
    w.add_argument("--level", default="cut", choices=["count", "cut"])
    a = ap.parse_args(argv)
    {"apply-review": apply_review, "freeze": freeze, "run": run, "score": score, "gate": gate,
     "review-items": review_items}[a.cmd](a)


if __name__ == "__main__":
    main()
