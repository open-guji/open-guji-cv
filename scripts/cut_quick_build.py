#!/usr/bin/env python3
"""给 `scripts/cut_quick.py` 打样本包：从各书工作区挑页，跑一遍第一、二大步，只留真读过的文件（CV2 2027-01-02）。

    python scripts/cut_quick_build.py <清单.yaml> --gold <open-guji-dataset>/char-segmentation/cut-bench --out <目录>

清单（现行一份在 `config/cut-quick-pages.yaml`，`ws` 按本机改）：

    books:
      shiji: {title: 史記（文淵閣寫本）, why: 有金标, ws: /路径/书仓, vols: {"42": [2, 7, 18]}}

工作区要已 `guji source pull` 过这些册。文件清单靠审计钩子（`sys.addaudithook`）记 `open`，所以整理本只带这几页用到的片段文件；
**不带人裁**（`feedback/` 不进包）。第一步产物用打包时的代码跑好冻住。
出 `<out>/pack/`（先 `GUJI_CUT_QUICK_PACK=<out>/pack python scripts/cut_quick.py run …` 试）和 `pack.tar.gz`、`cut-quick.json`。
上传包体后把 `cut-quick.json` 拷到 `config/`。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ("books", "config", "corpus", "code", "layout_profile.yaml", "workspace.yaml")
#: 读配置时顺带打开、只有识字才用的大文件：不带
SKIP = ("config/groups/book_knn", "config/groups/ids", "config/groups/near_knn.json")
PART = 30 << 20          # R2 经 Worker 传，单个文件不能太大
HOOK = '''import os, runpy, sys
f = open(os.environ["AUDIT_OUT"], "a")
seen = set()
def hook(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.path.abspath(os.fsdecode(args[0]))
        if p not in seen:
            seen.add(p); f.write(p + "\\n"); f.flush()
sys.addaudithook(hook)
runpy.run_module("open_guji_cv", run_name="__main__")
'''


def run_vol(work: Path, name: str, vol: str, pages: list[int], home: str) -> str | None:
    ws, log = work / "full" / name, work / "log" / f"{name}-{vol}.txt"
    env = {**os.environ, "PYTHONPATH": str(ROOT), "GUJI_CV_ROOT": str(ROOT), "GUJI_WORKSPACE": str(ws), "GUJI_DATA_HOME": home,
           "GUJI_PRODUCTS_DIR": str(work / "prod" / name), "GUJI_CACHE_DIR": str(work / "cache" / name),
           "GUJI_SCRATCH_RUN": "1", "GUJI_NO_RUN_LOCK": "1", "GUJI_CORPUS_DRIFT": "warn", "GUJI_CODE_DRIFT": "warn", "GUJI_MODEL_DRIFT": "warn",
           "OMP_NUM_THREADS": "1", "PYTHONIOENCODING": "utf-8", "AUDIT_OUT": str(log.with_suffix(".opens"))}
    for stage in ("layout", "cut"):
        rc = subprocess.run([sys.executable, str(work / "audit.py"), "pipeline", "guji_default", vol, "-w", str(ws),
                             "--from", stage, "--to", stage, "--pages", ",".join(map(str, pages)), "--force", "--no-pack", "--no-prep",
                             "--no-isolate-steps", "--allow-cv-mismatch", "--why", "打切分快速回归样本包", "--jobs", "1"],
                            cwd=ws, env=env, stdout=open(log, "a"), stderr=subprocess.STDOUT).returncode
        if rc:
            return f"{name} {vol}（{stage}）看 {log}"
        if stage == "layout":                               # 第一步的产物在切字之前冻
            dst = work / "pack" / "layout" / name / vol
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(work / "prod" / name / vol, dst, ignore=shutil.ignore_patterns("perf", "*.bak"))
    print("✓", name, vol, flush=True)
    return None


def gold_of(gold: Path, name: str, vols: dict, size_of) -> dict:
    """{书:册:页: {列: {n, kinds, cells[{quad, kind}], chars[{char, box}]}}}；框一律页图右上原点（同产物）。"""
    out: dict = {}
    d = gold / name
    if not d.is_dir():
        return out
    for v, pages in vols.items():
        for p in pages:
            f = d / f"{v}-{p:04d}.jsonl"
            for line in f.read_text(encoding="utf-8").splitlines() if f.is_file() else ():
                g = json.loads(line)
                if g.get("status") in ("retired", "needs_fix") or g.get("label_origin") not in ("human", "checked"):
                    continue
                out.setdefault(f"{name}:{v}:{p}", {})[str(g["col"])] = {
                    "n": g["n"], "kinds": g["kinds"], "cells": [{"quad": c["quad"], "kind": c.get("kind")} for c in g["cells"]]}
    f = d / "chars.jsonl"
    want = {(v, p) for v, ps in vols.items() for p in ps}
    for line in f.read_text(encoding="utf-8").splitlines() if f.is_file() else ():
        r = json.loads(line)
        if "_meta" in r or not r.get("char") or (r["vol"], r["page"]) not in want:
            continue
        x, y, w, h = r["bbox_xywh"]
        W = size_of(name, r["vol"], r["page"])
        out.setdefault(f"{name}:{r['vol']}:{r['page']}", {}).setdefault(str(r["col"]), {}).setdefault("chars", []).append(
            {"char": r["char"], "box": [round(W - 1 - x - w, 1), y, round(W - 1 - x, 1), round(y + h, 1)]})
    return out


def main(argv: list[str] | None = None) -> int:
    import cv2
    import yaml
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages")
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--redo", nargs="+", help="上次没跑成的只补跑这几册（<书>:<册>），其余用 --out 里现成的")
    a = ap.parse_args(argv)
    work = a.out.resolve()
    home = os.environ.get("GUJI_DATA_HOME") or sys.exit("✗ 先设 GUJI_DATA_HOME（组配置、共用语料在那里）")
    books = yaml.safe_load(Path(a.pages).read_text(encoding="utf-8"))["books"]
    (work / "log").mkdir(parents=True, exist_ok=True)
    (work / "audit.py").write_text(HOOK)
    for name, b in books.items():
        full = work / "full" / name
        full.mkdir(parents=True, exist_ok=True)
        for d in CONFIG:
            if (Path(b["ws"]) / d).exists() and not (full / d).exists():
                subprocess.run(["cp", "-r", "--reflink=auto", str(Path(b["ws"]) / d), str(full / d)], check=True)
        for y in [*(full / "books").glob("*.yaml"), full / "config" / "book_defaults.yaml"]:      # 切字不用刻例库、识字模型包，钉着它本机没有就拒跑
            if y.is_file():
                t = re.sub(r"(?m)^(glyph_pin|model):.*\n", "", y.read_text(encoding="utf-8"))
                # 严格档按整册平均分拦，只挑几页时平均没有意义：改成配不准的页不带先验照切
                y.write_text(re.sub(r"(?m)^(\s*page_map:\s*)strict\b", r"\1loose", t), encoding="utf-8")
        if not (full / "data_full").is_symlink():
            (full / "data_full").symlink_to(Path(b["ws"]) / "data_full")
    with ThreadPoolExecutor(a.jobs) as ex:
        bad = [x for x in ex.map(lambda t: run_vol(work, *t, home),
                                 [(n, v, p) for n, b in books.items() for v, p in b["vols"].items()
                                  if not a.redo or f"{n}:{v}" in a.redo]) if x]
    if bad:
        print("✗ 没跑成：\n  " + "\n  ".join(bad))
        return 1
    return finish(work, books, a.gold, home, cv2, yaml)


def finish(work: Path, books: dict, gold_dir: Path, home: str, cv2, yaml) -> int:
    pack, sizes = work / "pack", {}
    for name, b in books.items():
        full, ws = work / "full" / name, pack / "ws" / name
        opens = {Path(x) for v in b["vols"] for x in (work / "log" / f"{name}-{v}.opens").read_text().splitlines()}
        keep = [p for p in opens if p.is_file()]
        for p in keep:
            for root, dst in ((full, ws), (Path(home), pack / "datahome")):
                if p.is_relative_to(root) and "data_full" not in p.relative_to(root).parts:
                    q = dst / p.relative_to(root)
                    q.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(p, q)
        for d in SKIP:
            shutil.rmtree(ws / d, ignore_errors=True)
            (ws / d).unlink(missing_ok=True) if (ws / d).is_file() else None
        shutil.copyfile(full / "workspace.yaml", ws / "workspace.yaml")
        for v, pages in b["vols"].items():
            cfg = yaml.safe_load((full / "books" / f"{v}.yaml").read_text(encoding="utf-8"))
            raw = Path(cfg.get("raw_dir") or f"data_full/{v}")
            (ws / raw).mkdir(parents=True, exist_ok=True)
            for p in pages:
                f = str(cfg.get("raw_pattern") or "{page}.png").format(page=p)
                shutil.copyfile(full / raw / f, ws / raw / f)
                sizes[name, v, p] = cv2.imread(str(ws / raw / f), cv2.IMREAD_GRAYSCALE).shape[1]
    for d in (Path(home) / "main" / ".borrowed").glob("*"):        # 组配置、共用语料各版都带（几 MB）：别的版本的代码可能读别的版号
        shutil.copytree(d, pack / "datahome" / "main" / ".borrowed" / d.name, dirs_exist_ok=True)
    gold: dict = {}
    for name, b in books.items():
        gold |= gold_of(gold_dir, name, b["vols"], lambda n, v, p: sizes[n, v, p])
    (pack / "gold.json").write_text(json.dumps(gold, ensure_ascii=False), encoding="utf-8")
    cv = subprocess.run(["git", "-C", str(ROOT), "describe", "--tags", "--always"], capture_output=True, text=True).stdout.strip()
    meta = {"layout_by_cv": cv, "books": {n: {"title": b["title"], "why": b["why"], "vols": b["vols"]} for n, b in books.items()}}
    (pack / "pack.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    tar = work / "pack.tar.gz"
    with tarfile.open(tar, "w:gz", compresslevel=6) as t:
        for f in sorted(pack.rglob("*")):
            if f.is_file() and f.suffix != ".lock":
                i = t.gettarinfo(f, str(f.relative_to(pack)))
                i.mtime, i.uid, i.gid, i.uname, i.gname = 0, 0, 0, "", ""
                with open(f, "rb") as fh:
                    t.addfile(i, fh)
    data, parts = tar.read_bytes(), []
    for k in range(0, len(data), PART):
        blob = data[k:k + PART]
        s = hashlib.sha256(blob).hexdigest()
        (work / f"{s}.txt").write_bytes(blob)
        parts.append({"sha256": s, "bytes": len(blob)})
    idx = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "layout_by_cv": cv, "parts": parts}
    (work / "cut-quick.json").write_text(json.dumps(idx, indent=1) + "\n", encoding="utf-8")
    print(f"包 {len(data) / 1e6:.1f} MB，{len(parts)} 段；金标 {sum(len(x) for x in gold.values())} 列")
    return 0


if __name__ == "__main__":
    sys.exit(main())
