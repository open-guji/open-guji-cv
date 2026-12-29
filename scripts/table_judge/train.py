"""训判官。用法见本目录 README。每轮在留出的十二分之一样本上按种类报准确率。"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

from open_guji_cv.impl.table.one_char import build

BATCH, LR = 256, 4e-3


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    torch.manual_seed(0)
    parts = [np.load(f) for f in sorted(a.samples.glob("*.npz"))]
    X, y, k = (np.concatenate([z[q] for z in parts]) for q in "Xyk")
    held = np.arange(len(y)) % 12 == 0
    train, val = np.flatnonzero(~held), np.flatnonzero(held)
    m = build()
    opt = torch.optim.AdamW(m.parameters(), LR / 2, weight_decay=1e-3)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, LR, total_steps=a.epochs * (len(train) // BATCH) + 1)

    def to(i):
        return torch.from_numpy(X[i].astype(np.float32) / 255)
    for e in range(a.epochs):
        m.train()
        order = np.random.default_rng(e).permutation(train)
        for i in range(0, len(order) - BATCH + 1, BATCH):
            j = order[i:i + BATCH]
            loss = nn.functional.binary_cross_entropy_with_logits(m(to(j)).squeeze(1), torch.from_numpy(y[j].astype(np.float32) * 0.96 + 0.02))
            opt.zero_grad()
            loss.backward()
            opt.step()
            sch.step()
        m.eval()
        with torch.no_grad():
            hit = np.concatenate([(m(to(q)).squeeze(1).numpy() > 0) for q in np.array_split(val, max(1, len(val) // 1024))]) == y[val]
        print(e, f"{hit.mean():.4f}", {int(q): round(float(hit[k[val] == q].mean()), 4) for q in np.unique(k[val])}, flush=True)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        torch.save(m.state_dict(), a.out)


if __name__ == "__main__":
    main()
