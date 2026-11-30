"""字框质量模型（cellq）：看一个字框连同上下文，估「框里带进了别的墨／本字被切掉／吞了邻字／只是半个字」。

出口闸 `cut_gate.cell_quality`（缺省关）与离线扫描 `scripts/cellq_scan.py` 调它。规则判据 `cell_foreign.py` 管得住「邻字整笔越框」
与框线，但刻本字排得密时分不清「擦到一点」与「带进一截」，整块切错（并字、劈字）也看不出；这里用小 CNN 补。

- 输入（每格）：原图灰度里以字框为中心的一块，**分段线性**归一到 112×64——框内映到 64×40，框外上下各 0.5 格距映到 24 行、
  左右各 0.35 列宽映到 12 列；通道 0＝墨（0 纸 1 墨，按页级纸色／墨色拉伸），通道 1＝本列别的字框的掩码。另 6 个标量：
  格高÷格距、框宽÷列内正文框宽中位、是否夹注半格、是否列首、是否列尾、笔画宽÷本页正文笔画宽中位。
  进模型前页面先抹掉面积 < 30px 的墨点（网点底、污渍页）。
- 输出四个分（0–1）：`foreign` 越框带进的墨（邻字、版框线、界行）；`trunc` 本字笔画被框切在外面；`merge` 整块吞了邻字或
  两字并一格；`split` 只是半个字。训练目标＝sqrt(外来墨或缺失墨占框内墨的比例 ÷ 0.25)：0.5 约等于占 6%，0.8 约 16%。
- 训练：四书 cut-2e-frame bench 现行切法里「与金标格对得上、规则无旗」的干净格上合成扰动（把框扩进邻字／框线、切掉本字一截、
  在字内空白带劈开、吞邻字一块、并字、小注并格、画框线、把框放宽到空白里），加第一轮 186 张人标的单边约束。
  做法、数字与局限见 ai-team `domain/CV/A22/字框怀疑分-2026-11-30/字框质量模型.md`。
- 权重 `models/<名>/model.pt`（目录名带版本，重训出 `_v2`，不动 `_v1`），走模型表按 sha 钉。要 torch；开关开着而缺 torch
  或缺权重时**报错**，不悄悄不算（同一册在两台机器上产物要一样）。
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from open_guji_cv.cv_root import cv_root

from .cell_foreign import page_threshold

H_IN, H_M, W_IN, W_M = 64, 24, 40, 12
OUT_H, OUT_W = H_IN + 2 * H_M, W_IN + 2 * W_M
HEADS = ("foreign", "trunc", "merge", "split")
#: 页级去噪点：小于这么多像素的连通域抹成纸色（同 `cell_foreign.MIN_CC` 的口径）
SPECK_AREA = 30
_NETS: dict[str, object] = {}


def model_path(name: str) -> Path:
    return cv_root() / "models" / name / "model.pt"


def weight_sha(name: str) -> str:
    """模型表里这份权重的 sha256（没登记返回空串）。进 cut_gate 参数，权重一换产物就判过期。"""
    from ..core import model_pack
    rel = f"models/{name}/model.pt"
    for i in model_pack.load_registry():
        if i.get("path") == rel:
            return i.get("sha256") or ""
    return ""


def unusable(name: str) -> str | None:
    """这台机器算不了的原因（一句人话）；能算返回 None。"""
    import importlib.util
    if importlib.util.find_spec("torch") is None:
        return "没装 torch"
    if not model_path(name).is_file():
        return f"缺权重 {model_path(name)}（guji model fetch）"
    return None


def _net(n_scalar: int = 6, n_out: int = 4, c: int = 16):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    def blk(i, o):
        return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                             nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU())

    class Net(nn.Module):
        def __init__(s):
            super().__init__()
            s.b1, s.b2, s.b3, s.b4 = blk(2, c), blk(c, 2 * c), blk(2 * c, 4 * c), blk(4 * c, 4 * c)
            s.fc = nn.Sequential(nn.Linear(4 * c * 2 + n_scalar, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, n_out))

        def forward(s, x, sc):
            x = F.max_pool2d(s.b1(x), 2)
            x = F.max_pool2d(s.b2(x), 2)
            x = F.max_pool2d(s.b3(x), 2)
            x = s.b4(x)
            return s.fc(torch.cat([x.mean((2, 3)), x.amax((2, 3)), sc], 1))

    return Net()


def load(name: str):
    if name not in _NETS:
        why = unusable(name)
        if why:
            raise RuntimeError(f"cut_gate.cell_quality={name} 开着，但{why}：字框质量分算不了（关掉开关或装齐）")
        import torch
        torch.set_num_threads(1)
        m = _net()
        m.load_state_dict(torch.load(model_path(name), map_location="cpu", weights_only=True))
        m.eval()
        _NETS[name] = m
    return _NETS[name]


def page_levels(gray: np.ndarray) -> tuple[float, float]:
    """(纸色, 墨色)：页级分位数。黑白图就是 255／0。"""
    s = gray[::6, ::6]
    paper = float(np.percentile(s, 75))
    ink = float(np.percentile(s, 1))
    if paper - ink < 40:
        ink = max(0.0, paper - 120)
    return paper, ink


def clean_page(gray: np.ndarray, thr: int, paper: float, min_area: int = SPECK_AREA) -> np.ndarray:
    """二值后面积 < `min_area` 的连通域（连一圈浅灰边）抹成纸色。没有小墨点时原样返回。"""
    from scipy import ndimage
    b = gray < thr
    lab, n = ndimage.label(b, np.ones((3, 3), bool))
    if n == 0:
        return gray
    areas = np.bincount(lab.ravel(), minlength=n + 1)
    small = areas < min_area
    small[0] = False
    m = small[lab]
    if not m.any():
        return gray
    m = ndimage.binary_dilation(m, iterations=1) & ~(b & ~m)
    out = gray.copy()
    out[m] = int(paper)
    return out


def _axis_map(a0: float, a1: float, m: float, n_in: int, n_m: int) -> np.ndarray:
    """输出下标 → 原图坐标（分段线性）：[a0-m,a0)→n_m 格，[a0,a1)→n_in 格，[a1,a1+m)→n_m 格。取像素中心。"""
    o = np.empty(n_in + 2 * n_m, np.float32)
    k = (np.arange(n_m) + 0.5) / n_m
    o[:n_m] = a0 - m + k * m
    o[n_m:n_m + n_in] = a0 + (np.arange(n_in) + 0.5) / n_in * (a1 - a0)
    o[n_m + n_in:] = a1 + k * m
    return o - 0.5


def norm_crop(gray: np.ndarray, levels, box, others, period: float, wref: float) -> np.ndarray:
    """→ uint8 [2, OUT_H, OUT_W]。`box`、`others` 为左上原点整数框 [x0,y0,x1,y1)。"""
    x0, y0, x1, y1 = box
    mv, mh = 0.5 * period, 0.35 * wref
    ys = _axis_map(y0, y1, mv, H_IN, H_M)
    xs = _axis_map(x0, x1, mh, W_IN, W_M)
    H, W = gray.shape
    cy0, cy1 = int(np.floor(y0 - mv)) - 2, int(np.ceil(y1 + mv)) + 2
    cx0, cx1 = int(np.floor(x0 - mh)) - 2, int(np.ceil(x1 + mh)) + 2
    py0, px0 = max(0, -cy0), max(0, -cx0)
    py1, px1 = max(0, cy1 - H), max(0, cx1 - W)
    sub = gray[max(0, cy0):min(H, cy1), max(0, cx0):min(W, cx1)]
    paper, ink = levels
    if py0 or py1 or px0 or px1:
        sub = cv2.copyMakeBorder(sub, py0, py1, px0, px1, cv2.BORDER_CONSTANT, value=int(paper))
    sy = max(1.0, (y1 - y0) / H_IN)
    sx = max(1.0, (x1 - x0) / W_IN)
    if sy > 1.3 or sx > 1.3:          # 缩小前先模糊，近似面积平均
        sub = cv2.GaussianBlur(sub, (0, 0), sigmaX=max(0.01, 0.4 * sx), sigmaY=max(0.01, 0.4 * sy))
    mx, my = np.meshgrid(xs - cx0, ys - cy0)
    g = cv2.remap(sub, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR,
                  borderMode=cv2.BORDER_CONSTANT, borderValue=int(paper))
    v = np.clip((paper - g.astype(np.float32)) / max(1.0, paper - ink), 0, 1)
    out = np.zeros((2, OUT_H, OUT_W), np.uint8)
    out[0] = (v * 255).astype(np.uint8)
    yy, xx = ys + 0.5, xs + 0.5
    m = np.zeros((OUT_H, OUT_W), bool)
    for (a0, b0, a1, b1) in others:
        ry = (yy >= b0) & (yy < b1)
        rx = (xx >= a0) & (xx < a1)
        if ry.any() and rx.any():
            m |= ry[:, None] & rx[None, :]
    out[1] = m.astype(np.uint8) * 255
    return out


def stroke_w(binimg: np.ndarray, box) -> float:
    """框内墨的平均笔画宽（≈2·面积÷边界像素数）。没墨返回 0。"""
    x0, y0, x1, y1 = box
    s = binimg[max(0, y0):y1, max(0, x0):x1]
    a = int(s.sum())
    if a < 20:
        return 0.0
    p = np.pad(s, 1)
    inner = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return 2.0 * a / max(1, a - int(inner.sum()))


def page_inputs(gray: np.ndarray, cols: list[dict]) -> tuple[np.ndarray, np.ndarray, list[tuple[int, int]]]:
    """一页 → (X uint8 [n,2,112,64], S float32 [n,6], [(列下标, 列内下标)…])。

    `cols`：每列 `{"boxes": [左上原点整数框…], "subs": [夹注半格标记…], "period": 格距或 None}`，列内顺序任意。
    宽或高 < 6px 的框不进模型（分数记 0）。"""
    thr = page_threshold(gray)
    lev = page_levels(gray)
    gray = clean_page(gray, thr, lev[0])
    binimg = gray < thr
    sws = [stroke_w(binimg, b) for c in cols for b, s in zip(c["boxes"], c["subs"]) if not s]
    sws = [v for v in sws if v > 0]
    swref = float(np.median(sws)) if sws else 0.0
    X, S, idx = [], [], []
    for ci, c in enumerate(cols):
        boxes, subs = [tuple(int(v) for v in b) for b in c["boxes"]], list(c["subs"])
        if not boxes:
            continue
        order = sorted(range(len(boxes)), key=lambda i: (boxes[i][1], boxes[i][0]))
        ws = [boxes[i][2] - boxes[i][0] for i in order if not subs[i]] or [b[2] - b[0] for b in boxes]
        wref = float(np.median(ws))
        period = float(c.get("period") or 0) or float(np.median([b[3] - b[1] for b in boxes]))
        for k, i in enumerate(order):
            box = boxes[i]
            if box[3] - box[1] < 6 or box[2] - box[0] < 6:
                continue
            others = [boxes[j] for j in order if j != i]
            sw = stroke_w(binimg, box)
            X.append(norm_crop(gray, lev, box, others, period, wref))
            S.append([(box[3] - box[1]) / max(1.0, period), (box[2] - box[0]) / max(1.0, wref), 1.0 if subs[i] else 0.0,
                      1.0 if k == 0 else 0.0, 1.0 if k == len(order) - 1 else 0.0,
                      min(3.0, sw / swref) if swref > 0 and sw > 0 else 1.0])
            idx.append((ci, i))
    if not X:
        return np.zeros((0, 2, OUT_H, OUT_W), np.uint8), np.zeros((0, 6), np.float32), []
    return np.stack(X), np.asarray(S, np.float32), idx


def score_page(name: str, gray: np.ndarray, cols: list[dict], batch: int = 256) -> list[np.ndarray]:
    """一页所有列一批进模型 → 每列一个 [格数, 4] 的分数数组（列序、格序同 `cols`；头的顺序见 `HEADS`）。"""
    import torch
    net = load(name)
    X, S, idx = page_inputs(gray, cols)
    out = [np.zeros((len(c["boxes"]), len(HEADS)), np.float32) for c in cols]
    if not idx:
        return out
    ps = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            ps.append(torch.sigmoid(net(torch.from_numpy(X[i:i + batch]).float() / 255, torch.from_numpy(S[i:i + batch]))).numpy())
    P = np.concatenate(ps)
    for (ci, i), p in zip(idx, P):
        out[ci][i] = p
    return out
