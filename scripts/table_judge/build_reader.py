"""建「认不出就拆开再认」用的小字形库（`impl/table/reader.py`）→ `models/table_reader_vN/{net.pt,bank.npz}`。

字例是同两部书已入库的字（书文 char.json＋cord.json，表格页不算），每字至多几十个，归一成 64×64 再过相似度网络；一个字的字例聚成几个代表。

    python scripts/table_judge/build_reader.py --glyphs <字例.npz> --gold <dataset> --net models/glyph_sim_wyg/model.pt --out models/table_reader_vN

字例.npz：`X`（归一图按位打包）、`y`（字）、`m`（`书id:冊:頁:…`）。金标页（计分页和备选页）上的字例一律不用，免得考题混进教材。
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import numpy as np

from open_guji_cv.clustering.sim_cnn import embed, load_net

PER = 5            # 平均几个字例出一个代表
MOST = 8           # 一个字至多几个代表


def centers(e: np.ndarray, k: int, rnd: np.random.Generator) -> np.ndarray:
    """球面 k 均值；代表取最靠近中心的那个字例和中心各半，既稳又不糊。"""
    if len(e) <= k:
        return e
    c = e[rnd.choice(len(e), k, replace=False)]
    for _ in range(15):
        at = (e @ c.T).argmax(1)
        c = np.stack([e[at == j].mean(0) if (at == j).any() else c[j] for j in range(k)])
        c /= np.linalg.norm(c, axis=1, keepdims=True)
    near = e[(c @ e.T).argmax(1)]
    c = c + near
    return c / np.linalg.norm(c, axis=1, keepdims=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--glyphs", type=Path, required=True)
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--net", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    gold = set()
    for f in [*(a.gold / "table").glob("*/items.jsonl"), *(a.gold / "table").glob("*/pool/*.jsonl")]:
        for s in f.read_text(encoding="utf-8").splitlines():
            _, book, vol, page = json.loads(s)["id"].split(":")
            gold.add(f"{book}:{vol}:{int(page)}")
    z = np.load(a.glyphs)
    y, m = z["y"], z["m"]
    keep = np.array([":".join(s.split(":")[:3]) not in gold for s in m])
    X = np.unpackbits(z["X"][keep], axis=1).reshape(-1, 64, 64)
    y = y[keep]
    print("字例", len(keep), "用", len(y), flush=True)
    E = embed(load_net(a.net), X)
    rnd, chars, vec = np.random.default_rng(0), [], []
    for c in np.unique(y):
        e = E[y == c]
        v = centers(e, min(MOST, -(-len(e) // PER)), rnd)
        chars += [str(c)] * len(v)
        vec.append(v)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "bank.npz", chars="".join(chars), vec=(np.concatenate(vec) * 127).round().astype(np.int8))
    shutil.copyfile(a.net, a.out / "net.pt")
    print("字", len(set(chars)), "代表", len(chars), flush=True)


if __name__ == "__main__":
    main()
