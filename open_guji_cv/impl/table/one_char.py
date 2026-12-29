"""判官：一个框里是不是恰好一个字（2026-12-28）。`cell_layout` 用它从几种切法里挑。

输入是以框为中心、边长 1.6 倍框长边的方窗，缩到 48×48，两个通道：框里的墨、框外的墨。看得见邻近的墨，才分得清「二」和
半个「三」、「日」和半个「明」。不看字身多大，所以大字小字用同一个模型。
训练：dataset `table/` 备选页的金标框（好样本）＋并邻字、切半、现行算法切错的框（坏样本），调参页和验收页都不进训练；
脚本 `scripts/table_judge/`。模型 `models/<名>/model.pt`。
"""
from __future__ import annotations

import functools

import cv2
import numpy as np

from ...cv_root import cv_root

SIDE, FIELD = 48, 1.6
BATCH = 512


def patch(ink: np.ndarray, box) -> np.ndarray:
    """`ink`：格里去线后的墨（bool）；`box`：(x0, y0, x1, y1)，半开。返回 (2, 48, 48) uint8。"""
    x0, y0, x1, y1 = box
    n = int(np.ceil(max(x1 - x0, y1 - y0) * FIELD))
    a, c = int(round((x0 + x1) / 2 - n / 2)), int(round((y0 + y1) / 2 - n / 2))
    h, w = ink.shape
    win = np.zeros((n, n), np.uint8)
    xa, ya, xb, yb = max(0, a), max(0, c), min(w, a + n), min(h, c + n)
    win[ya - c:yb - c, xa - a:xb - a] = ink[ya:yb, xa:xb].astype(np.uint8) * 255
    own = np.zeros_like(win)
    s = slice(y0 - c, y1 - c), slice(x0 - a, x1 - a)
    own[s] = win[s]
    return np.stack([cv2.resize(own, (SIDE, SIDE), interpolation=cv2.INTER_AREA),
                     cv2.resize(win - own, (SIDE, SIDE), interpolation=cv2.INTER_AREA)])


def build():
    """网络结构（训练脚本也用它）。"""
    import torch.nn as nn

    def block(a, b):
        return [nn.Conv2d(a, b, 3, padding=1), nn.BatchNorm2d(b), nn.ReLU()]
    return nn.Sequential(*block(2, 16), nn.MaxPool2d(2), *block(16, 32), nn.MaxPool2d(2), *block(32, 48), nn.MaxPool2d(2), *block(48, 64),
                         nn.AdaptiveAvgPool2d((3, 3)), nn.Flatten(), nn.Dropout(0.2), nn.Linear(576, 64), nn.ReLU(), nn.Linear(64, 1))


@functools.lru_cache(maxsize=2)
def load(name: str):
    import torch
    m = build()
    m.load_state_dict(torch.load(cv_root() / "models" / name / "model.pt", map_location="cpu", weights_only=True))
    return m.eval()


def score(name: str, patches: list[np.ndarray]) -> np.ndarray:
    """每个窗是「恰好一个字」的把握 0–1。"""
    import torch
    if not patches:
        return np.zeros(0)
    m = load(name)
    with torch.no_grad():
        return np.concatenate([torch.sigmoid(m(torch.from_numpy(np.stack(patches[i:i + BATCH]).astype(np.float32) / 255)).squeeze(1)).numpy()
                               for i in range(0, len(patches), BATCH)])
