#!/usr/bin/env python3
"""把 build_index 的输出拟权重、压成 `models/ctx_ngram_v1/index.npz`。

用法: python scripts/ctx_ngram/pack.py <build_index 输出目录> <docs.tsv> <fold.tsv> <groups.txt> <训练题.tsv> <版本名> [输出]
训练题每行: 书id  字组序号  左文  右文  正确字（取自已定稿的自整理书）。
打印留一书的正确率，最后用全部题拟一份权重写进索引。
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from open_guji_cv.clustering.ctx_ngram import MAX_CHARS, N_CTX, CtxNgram, features, quantize  # noqa: E402


def fit(f, mask, y, steps=200, l2=1e-3):
    """条件逻辑回归，Adam。`f`：[题, 候选, 特征]。"""
    i, d = np.arange(len(y)), f.shape[2]
    w, m, v = np.full(d, 0.2), np.zeros(d), np.zeros(d)
    for t in range(1, steps + 1):
        p = prob(f, mask, w)
        p[i, y] -= 1
        g = np.einsum("nc,ncd->d", p, f) / len(y) + l2 * w
        m, v = 0.9 * m + 0.1 * g, 0.99 * v + 0.01 * g * g
        w = w - 0.05 * (m / (1 - 0.9 ** t)) / (np.sqrt(v / (1 - 0.99 ** t)) + 1e-8)
    return w


def prob(f, mask, w):
    z = np.where(mask, f @ w, -1e9)
    p = np.exp(z - z.max(1, keepdims=True))
    return p / p.sum(1, keepdims=True)


def save(out, src, docs, fold, groups, version, weights):
    keys = np.fromfile(src / "keys.bin", "<u8")
    counts = np.fromfile(src / "counts.bin", "<u4").reshape(-1, MAX_CHARS)
    delta = np.diff(keys, prepend=np.uint64(0)).astype("<u8").view(np.uint8).reshape(-1, 8).T
    works = sorted({Path(r[0]).name for r in (x.split("\t") for x in docs.read_text(encoding="utf-8").splitlines()) if r[3] == "1"})
    meta = {"version": version, "groups": groups, "works": works, "weights": [round(float(x), 5) for x in weights]}
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, delta=delta, counts=quantize(counts).T, fold=np.loadtxt(fold, dtype=np.int32, ndmin=2),
                        meta=np.frombuffer(json.dumps(meta, ensure_ascii=False).encode("utf-8"), np.uint8))


def main():
    src, docs, fold, gfile, train = (Path(x) for x in sys.argv[1:6])
    version = sys.argv[6]
    out = Path(sys.argv[7] if len(sys.argv) > 7 else "models/ctx_ngram_v1/index.npz")
    groups = [x.strip() for x in gfile.read_text(encoding="utf-8").splitlines() if x.strip()]
    save(out, src, docs, fold, groups, version, np.zeros(N_CTX))
    lm = CtxNgram(out)
    rows = [x.split("\t") for x in train.read_text(encoding="utf-8").splitlines()]
    f, mask = np.zeros((len(rows), MAX_CHARS, N_CTX)), np.zeros((len(rows), MAX_CHARS), bool)
    y, book = np.zeros(len(rows), int), np.array([r[0] for r in rows])
    for i, (_, g, left, right, ch) in enumerate(rows):
        name = groups[int(g)]
        f[i, :len(name)] = features(lm.counts(int(g), left, right), len(name))
        mask[i, :len(name)], y[i] = True, name.index(ch)
    for b in np.unique(book):
        te = book == b
        print(b, int(te.sum()), "留一书正确率", round(float((prob(f[te], mask[te], fit(f[~te], mask[~te], y[~te])).argmax(1) == y[te]).mean()), 4))
    w = fit(f, mask, y)
    print("权重", w.round(3))
    save(out, src, docs, fold, groups, version, w)


if __name__ == "__main__":
    main()
