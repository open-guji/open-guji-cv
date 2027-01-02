#!/usr/bin/env python3
"""切分快速回归：改了切分代码，几分钟内在十几部书的样页上比「改前、改后」，看有没有哪本书切坏、认坏（CV2 2027-01-02，
用户「让这些改动很快地在不同的书上都测一下，验证没有切分、识字的回退」）。

    python scripts/cut_quick.py run                          # 现在的工作树 对 最新正式版 tag
    python scripts/cut_quick.py run --base origin/dev        # 对 dev
    python scripts/cut_quick.py run --books shiji qtw        # 只跑这几部
    python scripts/cut_quick.py run --from layout            # 改了第一步（版框、印章）也要带上
    python scripts/cut_quick.py list                         # 看样本包里有什么

不用工作区、不连中心库：样页原图、册配置、整理本片段、第一步产物都在一个冻结的样本包里（索引 `config/cut-quick.json`，
包体在 R2，第一次跑自动取回）。不带人裁，量的是算法自己切得怎样。改前那版的结果按代码存着，下次直接用。

怎么判：
1. 两版逐列比格框，一样的列不用看；挪动不超过 `MOVE_PX` 像素的只计数。
2. 变了的列，有切字金标的判「列全对」变没变（口径同 cut-bench 的 `col_exact`）。
3. 变了的列里，每一格裁出来的字块过单字 OCR（`clustering/uni_ocr`）：有字金标的数认对几个，没有的看平均把握。
退步＝金标列由对变错，或认对的字变少，或没金标的列 OCR 把握明显变低，或某页跑不出来。有退步退出码 1。
没有金标的列只是线索，都画进 `变了的列.png`（红旧、蓝新），看一眼再定。

改样本（加书、换页）：`build` 从各书工作区重打包，见 `doc/2-切字/切分快速回归.md`。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
INDEX = ROOT / "config" / "cut-quick.json"
HOME = Path(os.environ.get("GUJI_CUT_QUICK_HOME") or Path.home() / ".cache" / "guji-cut-quick")
MOVE_PX = 8          # 格框挪动不超过这么多像素，不算换了切法
CONF_DROP = 0.1      # 没有字金标的列：OCR 平均把握掉这么多才算可疑
PIPELINE = "guji_default"


# ── 样本包 ────────────────────────────────────────────────
def pack_dir() -> Path:
    """样本包解开的目录；没有就按索引从 R2 取（核 sha256）。`GUJI_CUT_QUICK_PACK` 可直接指一个目录（试新样本用）。"""
    if os.environ.get("GUJI_CUT_QUICK_PACK"):
        return Path(os.environ["GUJI_CUT_QUICK_PACK"])
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    d = HOME / "pack" / idx["sha256"][:12]
    if (d / "pack.json").is_file():
        return d
    from open_guji_cv.ops.model_blobs import _place
    if not os.environ.get("GUJI_DATA_TOKEN") and os.environ.get("GUJI_DATA_TOKEN_READ"):
        os.environ["GUJI_DATA_TOKEN"] = os.environ["GUJI_DATA_TOKEN_READ"]
    tmp = d.with_name(d.name + f".tmp{os.getpid()}")
    tmp.mkdir(parents=True)
    _, absent = _place([(x["sha256"], tmp / f"part{i}") for i, x in enumerate(idx["parts"])])
    if absent:
        sys.exit(f"✗ 样本包取不到：{absent}（要 GUJI_DATA_TOKEN 或 GUJI_DATA_TOKEN_READ）")
    whole = tmp / "pack.tar.gz"
    with open(whole, "wb") as out:
        for i in range(len(idx["parts"])):
            out.write((tmp / f"part{i}").read_bytes())
            (tmp / f"part{i}").unlink()
    if hashlib.sha256(whole.read_bytes()).hexdigest() != idx["sha256"]:
        sys.exit("✗ 样本包拼回来 sha256 不符")
    with tarfile.open(whole) as t:
        t.extractall(tmp, filter="data")
    whole.unlink()
    try:
        tmp.rename(d)
    except OSError:                      # 别的进程先解好了
        shutil.rmtree(tmp, ignore_errors=True)
    return d


def jobs_of(pack: Path, books: list[str] | None) -> list[dict]:
    meta = json.loads((pack / "pack.json").read_text(encoding="utf-8"))
    bad = set(books or ()) - set(meta["books"])
    if bad:
        sys.exit(f"✗ 样本包里没有：{'、'.join(sorted(bad))}；有 {'、'.join(meta['books'])}")
    out = [{"book": b, "vol": v, "pages": p} for b, x in meta["books"].items() if not books or b in books
           for v, p in x["vols"].items()]
    return sorted(out, key=lambda j: -len(j["pages"]))        # 大的先跑，末尾不干等


# ── 跑一臂 ────────────────────────────────────────────────
def _git(*a: str, cwd: Path = ROOT) -> str:
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True).stdout.strip()


def latest_tag() -> str:
    tags = [t for t in _git("tag", "--list", "v*", "--sort=-v:refname").splitlines() if "-" not in t]
    if not tags:
        sys.exit("✗ 本地没有正式版 tag：先 git fetch --tags，或用 --base 给改前那版")
    return tags[0]


def code_key(tree: Path) -> str:
    """这棵代码树的内容（`open_guji_cv/`、`config/`、`pipelines/` 下的文件），没提交的改动也算。"""
    h = hashlib.sha256()
    files = _git("ls-files", "-co", "--exclude-standard", "--", "open_guji_cv", "config", "pipelines", cwd=tree).splitlines()
    for f in sorted(set(files)):
        p = tree / f
        if p.is_file() and p != INDEX:
            h.update(f.encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()[:12]


def link_blobs(tree: Path) -> None:
    """改前那版检出里没有模型、字体（不进 git）：链到本仓的。"""
    for top in ("models", "fonts"):
        for f in (ROOT / top).rglob("*"):
            g = tree / f.relative_to(ROOT)
            if f.is_file() and not g.exists():
                g.parent.mkdir(parents=True, exist_ok=True)
                g.symlink_to(f.resolve())


def run_arm(tree: Path, pack: Path, jobs: list[dict], out: Path, first: str, procs: int, params: str | None) -> list[str]:
    """一版代码跑完样页，产物在 `<out>/<书>/prod/<册>/`。跑完的册有 `.done`，同一份代码不重跑。返回失败的册。"""
    def one(j: dict) -> str | None:
        b, v = j["book"], j["vol"]
        d, pages = out / b, ",".join(map(str, j["pages"]))
        done = d / f"{v}.done"
        if done.is_file():
            return None
        for s in ("prod", "cache"):
            shutil.rmtree(d / s / v, ignore_errors=True)
        shutil.copytree(pack / "layout" / b / v, d / "prod" / v)
        ws = pack / "ws" / b
        env = {**os.environ, "PYTHONPATH": str(tree), "GUJI_CV_ROOT": str(tree), "GUJI_WORKSPACE": str(ws),
               "GUJI_PRODUCTS_DIR": str(d / "prod"), "GUJI_CACHE_DIR": str(d / "cache"), "GUJI_DATA_HOME": str(pack / "datahome"),
               "GUJI_SCRATCH_RUN": "1", "GUJI_NO_RUN_LOCK": "1", "GUJI_ALLOW_OLD_PAGE_SYNTAX": "1",   # 冻住的样本包还是旧页级写法 "GUJI_CORPUS_DRIFT": "warn", "GUJI_CODE_DRIFT": "warn",
               "GUJI_MODEL_DRIFT": "warn",
               "OMP_NUM_THREADS": "1", "PYTHONIOENCODING": "utf-8"}
        argv = [sys.executable, "-m", "open_guji_cv", "pipeline", PIPELINE, v, "-w", str(ws), "--from", first, "--to", "cut",
                "--pages", pages, "--force", "--no-pack", "--no-prep", "--no-isolate-steps", "--allow-cv-mismatch",
                "--why", "切分快速回归", "--jobs", "1", *(["--params", params] if params else [])]
        t0 = time.time()
        with open(d / f"{v}.log", "w", encoding="utf-8") as fh:
            rc = subprocess.run(argv, cwd=ws, env=env, stdout=fh, stderr=subprocess.STDOUT).returncode
        miss = [p for p in j["pages"] if not (d / "prod" / v / "cell_shrink" / f"p{p:04d}.json").is_file()]
        print(f"  {b} {v}（{len(j['pages'])} 页）{time.time() - t0:.0f} 秒" + (f" ✗ 返回码 {rc}，缺页 {miss}" if rc or miss else ""),
              flush=True)
        if rc or miss:
            return f"{b} {v}"
        done.write_text("")
        return None
    with ThreadPoolExecutor(procs) as ex:
        return [x for x in ex.map(one, jobs) if x]


# ── 比 ────────────────────────────────────────────────
def page_cols(arm: Path, b: str, v: str, p: int) -> tuple[dict, dict]:
    """({列: [非空白格]}, {列: [字块 {键, 框, 小格}]})"""
    d = arm / b / "prod" / v
    seg = json.loads((d / "row_segment" / f"p{p:04d}.json").read_text())["cells"]["columns"]
    chars = json.loads((d / "cell_shrink" / f"p{p:04d}.json").read_text())["char_index"]["columns"]
    return ({c["col"]: [x for x in c.get("cells", []) if x.get("kind") not in ("blank", None)] for c in seg},
            {c["col"]: [x for x in c.get("chars", []) if x.get("cell_type") == "char" and x.get("patch_key")] for c in chars})


def moved(a: list, b: list) -> float:
    """两版同一列最多挪了几个像素；格数或种类不同＝无穷大。字框（收墨后）也算。"""
    if [(x["kind"], x.get("sub")) for x in a] != [(x["kind"], x.get("sub")) for x in b]:
        return float("inf")
    return max((abs(x[k] - y[k]) for x, y in zip(a, b) for k in ("x0", "y0", "x1", "y1")), default=0.0)


def box_moved(a: list, b: list) -> float:
    if [(x["slot"], x["sub"]) for x in a] != [(x["slot"], x["sub"]) for x in b]:
        return float("inf")
    return max((abs(s - t) for x, y in zip(a, b) for s, t in zip(x["bbox_col"], y["bbox_col"])), default=0.0)


def read_right(chars: list, tops: dict, gold: list) -> int:
    """字金标里有几个被认对：金标框和哪个字块上下左右重得最多，就看那块的首位（一块只用一次）。"""
    left, n = list(chars), 0
    for g in gold:
        gx0, gy0, gx1, gy1 = g["box"]

        def ov(c):
            x0, y0, x1, y1 = c["bbox_page"]
            return max(0, min(gx1, x1) - max(gx0, x0)) * max(0, min(gy1, y1) - max(gy0, y0))
        best = max(left, key=ov, default=None)
        if best is None or ov(best) <= 0:
            continue
        left.remove(best)
        n += bool(tops[best["patch_key"]]) and tops[best["patch_key"]][0][0] == g["char"]
    return n


def compare(pack: Path, jobs: list[dict], A: Path, B: Path, ocr: bool) -> dict:
    import cv2
    from open_guji_cv.eval.cut_bench import col_exact
    gold = json.loads((pack / "gold.json").read_text(encoding="utf-8"))
    rows, books = [], {}
    for j in jobs:
        b, v = j["book"], j["vol"]
        T = books.setdefault(b, {"页": 0, "列": 0, "没变": 0, "只挪几像素": 0, "换了": 0, "金标列": 0, "对_旧": 0, "对_新": 0})
        for p in j["pages"]:
            T["页"] += 1
            (sa, ca), (sb, cb) = page_cols(A, b, v, p), page_cols(B, b, v, p)
            g = gold.get(f"{b}:{v}:{p}", {})
            for c in sorted(set(sa) | set(sb)):
                x, y, cx, cy = sa.get(c, []), sb.get(c, []), ca.get(c, []), cb.get(c, [])
                if not x and not y:
                    continue
                T["列"] += 1
                gc = g.get(str(c)) or {}
                ok = [None, None]
                if gc.get("cells"):
                    ok = [bool(col_exact(gc, z)) for z in (x, y)]
                    T["金标列"] += 1
                    T["对_旧"] += ok[0]
                    T["对_新"] += ok[1]
                m = max(moved(x, y), box_moved(cx, cy))
                if m == 0:
                    T["没变"] += 1
                    continue
                small = m <= MOVE_PX and ok[0] == ok[1]
                T["只挪几像素" if small else "换了"] += 1
                if not small:
                    rows.append({"book": b, "vol": v, "page": p, "col": c, "n": [len(x), len(y)],
                                 "move": None if m == float("inf") else round(m), "exact": ok,
                                 "chars": gc.get("chars") or [], "_": (cx, cy)})
    if ocr and rows:
        from open_guji_cv.clustering.uni_ocr import recognize
        todo = []
        for r in rows:
            same = {(c["slot"], c["sub"]): c["bbox_col"] for c in r["_"][0]}
            for i, arm in enumerate((A, B)):
                for c in r["_"][i]:
                    if i and same.get((c["slot"], c["sub"])) == c["bbox_col"]:
                        continue                                # 这格没动，沿用旧臂的读数
                    todo.append((id(r), i, c["patch_key"], arm / r["book"] / "cache" / r["vol"] / "char_patch" / f"{c['patch_key']}.png"))
        imgs = [cv2.imread(str(t[3]), cv2.IMREAD_GRAYSCALE) for t in todo]
        keep = [k for k, im in enumerate(imgs) if im is not None]
        got = dict(zip(keep, recognize([imgs[k] for k in keep], 1)))
        tops: dict = {}
        for k, t in enumerate(todo):
            tops[t[:3]] = got.get(k) or []
        for r in rows:
            old = {(c["slot"], c["sub"]): c for c in r["_"][0]}
            read = []
            for i in (0, 1):
                d = {}
                for c in r["_"][i]:
                    o = old.get((c["slot"], c["sub"]))
                    d[c["patch_key"]] = tops[(id(r), i, c["patch_key"])] if (id(r), i, c["patch_key"]) in tops \
                        else tops.get((id(r), 0, o["patch_key"]), []) if o else []
                read.append(d)
            r["conf"] = [round(sum((t[0][1] if t else 0.0) for t in d.values()) / max(1, len(d)), 3) for d in read]
            if r["chars"]:
                r["right"] = [read_right(r["_"][i], read[i], r["chars"]) for i in (0, 1)]
    for r in rows:
        r["verdict"] = verdict(r)
        r.pop("_")
    return {"books": books, "rows": rows}


def verdict(r: dict) -> str:
    """一列的判语：切字金标、认对的字数说了算，两样相反时记「要看」；都没有才看 OCR 把握。"""
    s = []
    if r["exact"][0] is not None and r["exact"][0] != r["exact"][1]:
        s.append(1 if r["exact"][1] else -1)
    if r.get("right") and r["right"][0] != r["right"][1]:
        s.append(1 if r["right"][1] > r["right"][0] else -1)
    if s:
        return "要看" if len(set(s)) > 1 else "变好" if s[0] > 0 else "退步"
    if r["exact"][0] is not None or r.get("right"):
        return "持平"
    if r.get("conf"):
        d = r["conf"][1] - r["conf"][0]
        return "可疑" if d <= -CONF_DROP else "像变好" if d >= CONF_DROP else "持平"
    return "要看"


ORDER = ("退步", "可疑", "要看", "变好", "像变好", "持平")


def draw(rows: list[dict], A: Path, B: Path, out: Path, per: int = 14) -> list[Path]:
    """变了的列画成图：同一列两条，左旧（红）右新（蓝）。"""
    import cv2
    import numpy as np
    tiles, files = [], []
    for r in rows:
        for arm, color, name in ((A, (0, 0, 230), "old"), (B, (230, 80, 0), "new")):
            im = cv2.imread(str(arm / r["book"] / "cache" / r["vol"] / "column_image" / f"p{r['page']:04d}c{r['col']:02d}.png"))
            if im is None:
                continue
            seg, _ = page_cols(arm, r["book"], r["vol"], r["page"])
            for c in seg.get(r["col"], []):
                cv2.rectangle(im, (int(c["x0"]) + 2, int(c["y0"])), (int(c["x1"]) - 2, int(c["y1"])), color, 3)
            k = 1150 / max(1, im.shape[0])
            im = cv2.resize(im, (max(1, int(im.shape[1] * k)), 1150), interpolation=cv2.INTER_AREA)
            im = cv2.copyMakeBorder(im, 34, 0, 0, 8 if name == "old" else 22, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            cv2.putText(im, r["book"][:9], (0, 13), 0, 0.4, (0, 0, 0), 1)
            cv2.putText(im, f"{r['vol']}:{r['page']}:{r['col']}", (0, 28), 0, 0.4, (0, 0, 0), 1)
            tiles.append(im)
    for i in range(0, len(tiles), 2 * per):
        f = out / f"变了的列{i // (2 * per) + 1}.png"
        cv2.imencode(".png", np.hstack(tiles[i:i + 2 * per]))[1].tofile(str(f))
        files.append(f)
    return files


def report(res: dict, head: str, secs: float) -> str:
    L = [f"# 切分快速回归：{head}", ""]
    n = {k: sum(r["verdict"] == k for r in res["rows"]) for k in ORDER}
    tot = {k: sum(b[k] for b in res["books"].values()) for k in next(iter(res["books"].values()))}
    rr = [r["right"] for r in res["rows"] if r.get("right")]
    bad = n["退步"] + len(res["failed"])
    L += [("**有退步**" if bad else "**没有退步**") + (f"，{n['可疑'] + n['要看']} 列要看图" if n["可疑"] + n["要看"] else "")
          + f"。{len(res['books'])} 部书 {tot['页']} 页 {tot['列']} 列：{tot['没变']} 列没变，{tot['只挪几像素']} 列只挪几像素，{tot['换了']} 列换了切法"
          + f"（{'、'.join(f'{k} {v}' for k, v in n.items() if v) or '无'}）。用时 {secs / 60:.1f} 分钟。",
          f"金标列全对 {tot['对_旧']} → {tot['对_新']}（共 {tot['金标列']} 列）"
          + (f"；换了的列里认对的字 {sum(x[0] for x in rr)} → {sum(x[1] for x in rr)}。" if rr else "。"), ""]
    if res["failed"]:
        L += ["跑不出来的册：" + "、".join(res["failed"]), ""]
    L += ["| 书 | 页 | 列 | 没变 | 只挪几像素 | 换了 | 金标列全对 |", "|---|---|---|---|---|---|---|"]
    for b, x in res["books"].items():
        L.append(f"| {b} | {x['页']} | {x['列']} | {x['没变']} | {x['只挪几像素']} | {x['换了']} | "
                 + (f"{x['对_旧']} → {x['对_新']}／{x['金标列']}" if x["金标列"] else "没有金标") + " |")
    if res["rows"]:
        L += ["", "| 判语 | 列 | 格数 | 最大挪动 | 金标列全对 | 认对的字 | OCR 把握 |", "|---|---|---|---|---|---|---|"]
        yn = {True: "对", False: "错", None: "—"}
        for r in res["rows"]:
            L.append(f"| {r['verdict']} | {r['book']} {r['vol']}:{r['page']}:{r['col']} | {r['n'][0]} → {r['n'][1]} | "
                     f"{'格数或种类变了' if r['move'] is None else str(r['move']) + ' px'} | {yn[r['exact'][0]]} → {yn[r['exact'][1]]} | "
                     + (f"{r['right'][0]} → {r['right'][1]}／{len(r['chars'])}" if r.get("right") else "—") + " | "
                     + (f"{r['conf'][0]} → {r['conf'][1]}" if r.get("conf") else "—") + " |")
    return "\n".join(L) + "\n"


def checkout(ref: str) -> Path:
    """把一版代码检出到缓存目录（git worktree），模型、字体链好。"""
    sha = _git("rev-parse", ref + "^{commit}")
    tree = HOME / "code" / sha[:12]
    if not (tree / "open_guji_cv").is_dir():
        tree.parent.mkdir(parents=True, exist_ok=True)
        _git("worktree", "prune")
        _git("worktree", "add", "--detach", "--force", str(tree), sha)
    link_blobs(tree)
    return tree


def cmd_run(a) -> int:
    t0 = time.time()
    pack = pack_dir()
    jobs = jobs_of(pack, a.books)
    base = a.base or latest_tag()
    head = ROOT if a.head is None else checkout(a.head)
    tree = checkout(base)
    tag = hashlib.sha256((pack / "pack.json").read_bytes()).hexdigest()[:8]
    arms = {}
    for name, t, par in (("旧", tree, a.base_params), ("新", head, a.params)):
        key = f"{code_key(t)}-{tag}-{a.first}" + (f"-{hashlib.sha256(par.encode()).hexdigest()[:8]}" if par else "")
        arms[name] = (t, HOME / "arms" / key, par)
    if arms["旧"][1] == arms["新"][1]:
        print("两版代码一样（也没给不同的 --params），没有要比的")
        return 0
    failed = []
    for name, (t, out, par) in arms.items():
        print(f"== {name}：{base if name == '旧' else a.head or '现在的工作树'} → {out}", flush=True)
        (out).mkdir(parents=True, exist_ok=True)
        for j in jobs:
            (out / j["book"]).mkdir(exist_ok=True)
        failed += [f"{name} {x}" for x in run_arm(t, pack, jobs, out, a.first, a.jobs, par)]
    bad = {x.split(" ", 1)[1] for x in failed}
    good = [j for j in jobs if f"{j['book']} {j['vol']}" not in bad]
    res = compare(pack, good, arms["旧"][1], arms["新"][1], not a.no_ocr) if good else {"books": {}, "rows": []}
    if not good:
        print("✗ 一册都没跑成，看日志：" + str(arms["新"][1]))
        return 2
    res["failed"] = failed
    res["rows"].sort(key=lambda r: (ORDER.index(r["verdict"]), r["book"], r["vol"], r["page"], r["col"]))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("变了的列*.png"):
        f.unlink()
    md = report(res, f"{base} → {a.head or '现在的工作树'}（{_git('rev-parse', '--short', 'HEAD', cwd=head)}）", time.time() - t0)
    figs = draw(res["rows"], arms["旧"][1], arms["新"][1], out)
    (out / "报告.md").write_text(md, encoding="utf-8")
    (out / "结果.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + md + f"\n报告在 {out}/报告.md" + (f"，图 {len(figs)} 张（红旧、蓝新）" if figs else ""))
    return 1 if failed or any(r["verdict"] == "退步" for r in res["rows"]) else 0


def cmd_list(a) -> int:
    meta = json.loads((pack_dir() / "pack.json").read_text(encoding="utf-8"))
    for b, x in meta["books"].items():
        print(f"{b}（{x['title']}，{x['why']}）：" + "；".join(f"{v} 册 p{','.join(map(str, p))}" for v, p in x["vols"].items()))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="改前、改后各切一遍再比")
    p.add_argument("--base", help="改前那版（tag／分支／提交），缺省最新正式版 tag")
    p.add_argument("--head", help="改后那版（tag／分支／提交），缺省现在的工作树，没提交的改动也算")
    p.add_argument("--books", nargs="+", help="只跑这几部（名字见 list）")
    p.add_argument("--from", dest="first", choices=("cut", "layout"), default="cut", help="从哪一大步跑起，缺省 cut（第一步用包里冻住的产物）")
    p.add_argument("--params", help="改后那版的参数覆盖 JSON，如 '{\"row_segment\":{\"arbiter\":false}}'")
    p.add_argument("--base-params", help="改前那版的参数覆盖")
    p.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="同时跑几册（每个约 2 GB 内存），缺省最多 4")
    p.add_argument("--no-ocr", action="store_true", help="不认字（没装 onnxruntime 时）")
    p.add_argument("--out", default="cut-quick-out")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("list", help="看样本包里有哪些书、哪些页")
    p.set_defaults(fn=cmd_list)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
