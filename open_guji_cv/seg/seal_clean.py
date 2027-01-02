"""去印章底色（2027-01-02，CV2，用户点名）：把压在字上的印泥从页图上抹掉，字的笔画留下。

页图是黑白二值的，没有颜色可分：印泥在图上是一片麻点（「文淵閣寶」）或断续的印文笔画（「乾隆御覽之寶」），
和字的笔画粘在一起，开运算（书级 `seal_ink.inkcut`）去麻点时会连细笔画一起磨掉。
这里用一个小 U-Net 逐像素判「这点墨是字还是印泥」，**只删墨、不添墨**：输出永远是原图墨的子集，不会凭空长出笔画。

- 没有开关：页上有压着字的大印（`seals` 里 `kind=stain`）、页图是两值的就做；只动印框（外放 `PAD`），框外逐位不变，没有印的页不加载模型。
  `crisp`（盖在空处的小印、人给的非字墨框）不动。
- 接在 `column_warp`：列图 `column_raw` 起，切分、裁字、识字吃的都是去过印的图；Step1 版框、`seal_detect`、列窗几何仍读原图。
  做过的页在 `column_windows.seal_cleaned` 记模型名，换模型或改算法要换名（`seal_clean_v2`），老产物再生列图才对得上。
- 模型 `models/<名>/model.pt`（state_dict）。训练：`scripts/train_seal_clean.py`——从真页取出纯印泥，叠到没印的正文页上，
  二值化后当输入，原正文当答案，不用人标。
- 印泥把笔画整个糊死的地方原图就没有信息，去完会缺笔。"""
from __future__ import annotations

import functools
from pathlib import Path

import numpy as np

from open_guji_cv.cv_root import cv_root

MODEL = "seal_clean_v1"
PAD = 40             # 印框外放（像素）：框按版框推，和真印差几十像素
TILE, OVERLAP = 512, 64
KEEP_P = 0.5         # 判成字的概率到这么多才留
WIDTHS = (12, 24, 48, 72, 96)


def build_net():
    import torch
    from torch import nn
    import torch.nn.functional as F

    def block(i, o):
        return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(),
                             nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU())

    class SealCleanNet(nn.Module):
        def __init__(self, w=WIDTHS):
            super().__init__()
            self.d = nn.ModuleList([block(1, w[0])] + [block(w[i], w[i + 1]) for i in range(4)])
            self.u = nn.ModuleList([block(w[i + 1] + w[i], w[i]) for i in range(4)])
            self.o = nn.Conv2d(w[0], 1, 1)

        def forward(self, x):
            skips = []
            for i, d in enumerate(self.d):
                x = d(x if i == 0 else F.max_pool2d(x, 2))
                skips.append(x)
            for i in (3, 2, 1, 0):
                x = self.u[i](torch.cat([F.interpolate(x, scale_factor=2.0, mode="nearest"), skips[i]], 1))
            return self.o(x)
    return SealCleanNet()


def model_path(name: str) -> Path:
    return cv_root() / "models" / name / "model.pt"


@functools.lru_cache(maxsize=2)
def load(name: str):
    import torch
    torch.set_num_threads(1)
    m = build_net()
    m.load_state_dict(torch.load(model_path(name), map_location="cpu", weights_only=True))
    return m.eval()


def keep_prob(net, ink: np.ndarray) -> np.ndarray:
    """`ink`（0/1 墨）→ 每个像素是字的概率，同尺寸。分块推理，块间重叠，只取块心。"""
    import torch
    h, w = ink.shape
    step = TILE - 2 * OVERLAP
    p = np.pad(ink, ((OVERLAP, TILE), (OVERLAP, TILE))).astype(np.float32)
    out = np.zeros((h + TILE, w + TILE), np.float32)
    with torch.inference_mode():
        for y in range(0, h, step):
            for x in range(0, w, step):
                t = p[y:y + TILE, x:x + TILE]
                if t[OVERLAP:OVERLAP + step, OVERLAP:OVERLAP + step].any():
                    o = torch.sigmoid(net(torch.from_numpy(t[None, None].copy())))[0, 0].numpy()
                    out[y:y + step, x:x + step] = o[OVERLAP:OVERLAP + step, OVERLAP:OVERLAP + step]
    return out[:h, :w]


def clean_page(gray: np.ndarray, boxes, net, ink_threshold: int = 128) -> np.ndarray:
    """`boxes`：印框 [(x0, y0, x1, y1)]，左上原点。返回新图：框里判成印泥的墨抹白，别处不变。"""
    out = gray.copy()
    h, w = gray.shape[:2]
    for x0, y0, x1, y1 in boxes:
        a, b = max(0, int(x0) - PAD), max(0, int(y0) - PAD)
        c, d = min(w, int(x1) + PAD), min(h, int(y1) + PAD)
        if c <= a or d <= b:
            continue
        # 连框外一圈一起看，框边上的字才有上下文
        a2, b2, c2, d2 = max(0, a - OVERLAP), max(0, b - OVERLAP), min(w, c + OVERLAP), min(h, d + OVERLAP)
        ink = gray[b2:d2, a2:c2] < ink_threshold
        drop = ink & (keep_prob(net, ink.astype(np.uint8)) < KEEP_P)
        out[b:d, a:c][drop[b - b2:d - b2, a - a2:c - a2]] = 255
    return out
