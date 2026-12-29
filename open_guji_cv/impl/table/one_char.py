"""判官：一个框里是不是恰好一个字（2026-12-28）。`cell_layout` 用它从几种切法里挑。

输入有两样：

- 以框为中心、边长 1.5 倍框长边的方窗，缩到 64×64，两个通道：框里的墨、框外的墨。看得见邻近的墨，才分得清「二」和
  半个「三」、「日」和半个「明」；
- 框的长边是本表字身的几倍（取对数）。「一河」连着看像一个字，比旁边的字高出一半就不是了。

训练：dataset `table/` 备选页的金标框（好样本）＋并邻字、切半、现行算法切错的框（坏样本），调参页和验收页都不进训练；
脚本 `scripts/table_judge/`。模型 `models/<名>/model.pt`，结构随代码走，旧版本的模型文件装不进来。
"""
from __future__ import annotations

import functools

import cv2
import numpy as np

from ...cv_root import cv_root

SIDE, FIELD = 64, 1.5
BATCH = 64            # 一批多了反而慢：中间结果装不进缓存


View = tuple[np.ndarray, float]          # 一个框给判官看的：窗、框长边对字身的倍数（对数）


def view(ink: np.ndarray, box, em: float) -> View:
    """`ink`：格里去线后的墨（bool）；`box`：(x0, y0, x1, y1)，半开；`em`：本表字身。"""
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
    win = np.stack([cv2.resize(own, (SIDE, SIDE), interpolation=cv2.INTER_AREA),
                    cv2.resize(win - own, (SIDE, SIDE), interpolation=cv2.INTER_AREA)])
    return win, float(np.clip(np.log2(max(x1 - x0, y1 - y0) / em), -2.5, 2.5))


def build():
    """网络结构（训练脚本也用它）。"""
    import torch
    import torch.nn as nn

    def block(a, b, k=3, stride=1):
        return [nn.Conv2d(a, b, k, padding=k // 2, stride=stride, bias=False), nn.BatchNorm2d(b), nn.ReLU()]

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.f = nn.Sequential(*block(2, 16, 5, 2), *block(16, 32), nn.MaxPool2d(2), *block(32, 48), nn.MaxPool2d(2),
                                   *block(48, 64), *block(64, 96), nn.MaxPool2d(2), nn.Flatten())
            self.h = nn.Sequential(nn.Dropout(0.2), nn.Linear(96 * 16 + 1, 96), nn.ReLU(), nn.Linear(96, 1))

        def forward(self, win, size):
            return self.h(torch.cat([self.f(win), size[:, None]], 1)).squeeze(1)
    return Net()


def tensors(wins, sizes):
    """一批窗、一批倍数 → 网络吃的两个张量。"""
    import torch
    return torch.from_numpy(np.asarray(wins).astype(np.float32) / 255), torch.from_numpy(np.asarray(sizes, np.float32))


@functools.lru_cache(maxsize=2)
def load(name: str):
    import torch
    m = build()
    m.load_state_dict(torch.load(cv_root() / "models" / name / "model.pt", map_location="cpu", weights_only=True))
    return quick(m.eval())


def quick(m):
    """卷积和后面的归一并成一层、换内存排法：单核快到两三倍，分数只差百万分之几。`m` 就地改。"""
    import torch
    from torch.nn.utils.fusion import fuse_conv_bn_eval
    for part in [x for x in m.modules() if isinstance(x, torch.nn.Sequential)]:
        for i in range(1, len(part)):
            if isinstance(part[i], torch.nn.BatchNorm2d):
                part[i - 1], part[i] = fuse_conv_bn_eval(part[i - 1], part[i]), torch.nn.Identity()
    return m.to(memory_format=torch.channels_last)


def score(name: str, views: list[View]) -> np.ndarray:
    """每个框是「恰好一个字」的把握 0–1。"""
    import torch
    if not views:
        return np.zeros(0)
    m, out = load(name), []
    with torch.no_grad():
        for i in range(0, len(views), BATCH):
            win, size = tensors(*zip(*views[i:i + BATCH], strict=True))
            out.append(torch.sigmoid(m(win.to(memory_format=torch.channels_last), size)).numpy())
    return np.concatenate(out)
