"""把表格金标里的字块并进小字形库（`build_reader.py` 建的那份）→ `models/table_reader_vN/{net.pt,bank.npz}`。

    python scripts/table_judge/grow_reader.py --gold <dataset> --images <原图缓存> --base table_reader_v1 --cache <特征.pkl> --out models/table_reader_v2

- 验收页（`split: test`）的字一律不收。备选页、调参页的字收了，所以拿它们量分会偏高：量某一册时用 `--skip 988g3f0wsu:11` 另建一份不含这册的。
- 字块最像的是别的字（留一法，和底库、别的字块比），多半是书文录错或框切歪，不收（约 0.8%）；`--suspect` 把它们存出来，拿去查金标。
- 每个字最多收 `MOST` 个。
"""
from __future__ import annotations

import argparse
import json
import os
import pickle
import shutil
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

from open_guji_cv.impl.table import reader
from open_guji_cv.impl.table.read_order import norm

MOST = 150


def pages(gold: Path) -> list[tuple[str, dict]]:
    """金标各页（计分页在前；备选页里重的不要）。"""
    out, seen = [], set()
    for f in [*sorted((gold / "table").glob("*/items.jsonl")), *sorted((gold / "table").glob("*/pool/*.jsonl"))]:
        for s in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(s)
            key = (r["anchor"]["book"], r["anchor"]["page"])
            if key not in seen:
                seen.add(key)
                out.append((f.relative_to(gold / "table").parts[0], r))
    return out


def feats(job: tuple[str, dict, Path, str]) -> tuple:
    """一页：(书号, 冊, 页, split, 各字, 各字特征)。"""
    from open_guji_cv.clustering.sim_cnn import embed
    book, r, images, base = job
    s = r["input"]["image_sha256"]
    m = cv2.imread(str(images / "sha256" / s[:2] / f"{s}.png"), 0) < 128
    k, ks, cs = r["input"]["width"] / m.shape[1], [], []
    for c in r["expected"]["cells"]:
        for ln in [] if "skip" in c else c["lines"]:
            for u in [] if ln.get("rot") else ln["chars"]:
                if not u[1] or u[0] in "□":
                    continue
                x, y, w, h = (t / k for t in u[1])
                p = reader._patch(m, (int(x), int(y), int(x + w), int(y + h)))
                if p is not None:
                    ks.append(p)
                    cs.append(u[0])
    e = embed(reader._load(base)[0], ks, 64).astype(np.float16) if ks else None
    return book, r["anchor"]["book"][2:], r["anchor"]["page"], r.get("split", "pool"), cs, e


def odd(vec: np.ndarray, lab: list[str], new: np.ndarray, mine: list[str]) -> tuple[np.ndarray, list[str], np.ndarray, np.ndarray]:
    """留一法：每个新字例最像自己这个字的分、最像的别的字、那个分。"""
    X, L = np.concatenate([vec, new]), np.array(lab + mine)
    o = np.argsort(L, kind="stable")
    X, L = X[o], L[o]
    start = np.flatnonzero(np.concatenate([[True], L[1:] != L[:-1]]))
    pos = np.empty(len(o), int)
    pos[o] = np.arange(len(o))
    at = pos[len(vec):]
    cls = np.searchsorted(start, at, side="right") - 1
    own, best, who = np.zeros(len(new)), np.zeros(len(new)), []
    for a in range(0, len(new), 512):
        r = np.arange(len(at[a:a + 512]))
        s = new[a:a + 512] @ X.T
        s[r, at[a:a + 512]] = -1
        s = np.maximum.reduceat(s, start, axis=1)
        own[a:a + 512] = s[r, cls[a:a + 512]]
        s[r, cls[a:a + 512]] = -1
        j = s.argmax(1)
        best[a:a + 512] = s[r, j]
        who += [str(L[start[q]]) for q in j]
    return own, who, best, own >= best


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--base", default="table_reader_v1")
    ap.add_argument("--cache", type=Path, required=True, help="各字特征；没有就算了存下来")
    ap.add_argument("--skip", default="", help="不收的冊，书号:冊，逗号分开")
    ap.add_argument("--suspect", type=Path)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if not a.cache.exists():
        os.environ["OMP_NUM_THREADS"] = "1"
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(a.jobs) as q:
            a.cache.write_bytes(pickle.dumps(q.map(feats, [(b, r, a.images, a.base) for b, r in pages(a.gold)], chunksize=4)))
    skip = {tuple(s.split(":")) for s in a.skip.split(",") if s}
    got = [p for p in pickle.loads(a.cache.read_bytes()) if p[5] is not None and len(p[4])]
    root = reader.cv_root() / "models" / a.base
    z = np.load(root / "bank.npz")
    chars, vec = list(str(z["chars"])), z["vec"].astype(np.float32)
    new = np.concatenate([p[5] for p in got]).astype(np.float32)
    own, who, best, ok = odd(vec / np.linalg.norm(vec, axis=1, keepdims=True), [norm(c) for c in chars],
                             new / np.linalg.norm(new, axis=1, keepdims=True), [norm(c) for p in got for c in p[4]])
    more, k, bad = defaultdict(list), 0, []
    for book, vol, page, split, cs, _ in got:
        for i, c in enumerate(cs):
            if not ok[k]:
                bad.append((book, vol, page, split, i, c, who[k], round(float(own[k]), 3), round(float(best[k]), 3)))
            elif split != "test" and (book, vol) not in skip and len(c) == 1:
                more[c].append(new[k])
            k += 1
    if a.suspect:
        a.suspect.write_text(json.dumps(sorted(bad, key=lambda t: t[7] - t[8]), ensure_ascii=False), encoding="utf-8")
    rnd, out = np.random.default_rng(0), [z["vec"]]
    for c, e in more.items():
        e = np.array(e)[rnd.permutation(len(e))[:MOST]]
        out.append((e * 127).round().astype(np.int8))
        chars += [c] * len(e)
    o = np.argsort(np.array(chars), kind="stable")
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "bank.npz", chars="".join(chars[i] for i in o), vec=np.concatenate(out)[o])
    shutil.copyfile(root / "net.pt", a.out / "net.pt")
    print("字块", len(new), "不收的", len(bad), "字例", len(z["vec"]), "→", len(o), flush=True)


if __name__ == "__main__":
    main()
