"""格类型分类器（2026-11-30，CV2，Q3 雙行小注段判定）：小 CNN 看一格（上下各带半格）的图，判「一个大字／並排两小字（雙行小注）／
只有右半有小字」，给 `row_boundaries.segment_column` 的雙行小注段判据当第二意见（`row_segment.jiazhu_net`，缺省空＝关）。

缘起：小注段靠几何阈值判（`jiazhu_split.gap_center` 的墨跨度、中缝宽，`link_runs` 的连段 `MIN_RUN`、缝对齐）。左右结构的正文
大字（肺、脉、神）中缝干净就被收进段、劈成 a/b；孤格小注、段里缝被字脚填死的行、列尾短段量不出缝，被当成一个正文字。
两类错都是「要看字」：小字比大字小一号、两半各是一个完整的字；大字的两半是偏旁。几何量（墨高、白带、笔画宽）余量只有 0.02。

用法（`segment_column` 里，开了才调）：
- **补**：判据没认出、分类器判「並排两小字」≥ `P_ADD` 的格并进段（缝取单格判据量到的，没有就取中段墨最少的竖线）；
- **摘**：判据认下的段里，分类器判「大字」≥ `P_VETO` 的格从段里摘掉，段端收编也不许收它；
- **半格**：分类器判「只有右半」≥ `P_ADD` 的格收成右半单字（段尾下一格、段里被当成並排两小字的格、小注跨列落在列首／列尾的孤格，
  如全唐文「闕 N 字」跨列剩下的「字」）。
人指认的（forced_jiazhu／forced_main）照旧赢。

模型：`models/<名>/model.pt`（state_dict，结构见 `_net`）。输入＝内容窗口宽 × 本格上下各带半格，缩 48×96，灰度反相。
训练：`scripts/train_jiazhu_net.py`（各书生产 row_segment 产物里已放行的格当银标，不用人标）。
"""
from __future__ import annotations

import functools
from pathlib import Path

import cv2
import numpy as np

from open_guji_cv.cv_root import cv_root

PW, PH = 48, 96          # 输入（宽 × 高）；中间 48 行是本格，上下各 24 行是邻格的一半
BIG, PAIR, HALF = 0, 1, 2
P_ADD = 0.9              # 判「並排两小字／只有右半」到这么多才往段里补
P_VETO = 0.9             # 判「大字」到这么多才从段里摘
P_HALF_LONE = 0.98      # 不挨着段的孤格判「只有右半」要到这么多才收（脉经 1 册 16:5 列尾正文「之」0.94）
MIN_HALF_INK = 0.03     # 孤格半格要有的最少墨占比（真半格 0.04–0.13，空格带框线 0.017）

# 「整宽格中间有空缝、两侧各有墨」规则门（`row_segment.nested_pair_gate`，2026-12-04 CV2）：分类器只判到中等把握（≥ 门槛，缺省 0.5）、
# 单格判据又量不出缝（一侧只有「一」之类的稀疏小字）的格，几何上过得了下面几条才补。比例一律按格宽／本页整字宽，不写死像素
NP_SPAN = 0.8           # 墨跨度 ≥ 本页整字宽（`ruler`）这么多＝整宽格（72:7:9 0.97；窄字、半格不进）
NP_BAND = (0.25, 0.75)  # 空缝要落在墨跨度的这段之内
NP_GAP = 0.03           # 空缝（整列无墨）宽 ≥ 格宽这么多（72:7:9 缝 11px／格宽 203＝0.054）
NP_SIDE = 0.08          # 缝两侧的墨各 ≥ 总墨这么多（72:7:9 右侧只有「一」一横，0.11；简报写 15%，实测不够）


def _net():
    from torch import nn

    def blk(i, o):
        return [nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2)]
    return nn.Sequential(*blk(1, 24), *blk(24, 48), *blk(48, 64), *blk(64, 96),
                         nn.AdaptiveAvgPool2d((3, 2)), nn.Flatten(), nn.Dropout(0.2),
                         nn.Linear(96 * 6, 96), nn.ReLU(), nn.Linear(96, 3))


def model_path(name: str) -> Path:
    return cv_root() / "models" / name / "model.pt"


@functools.lru_cache(maxsize=4)
def load(name: str):
    import torch
    torch.set_num_threads(1)
    m = _net()
    m.load_state_dict(torch.load(model_path(name), map_location="cpu", weights_only=True))
    m.eval()
    return m


def cell_patch(gcol: np.ndarray, y0: float, y1: float) -> np.ndarray | None:
    """`gcol`＝内容窗口内的列图（灰度）；取 [y0, y1] 上下各带半格，越界补白，缩到 PW×PH。太小返回 None。"""
    h, w = gcol.shape[:2]
    ch = y1 - y0
    if ch < 16 or w < 16:
        return None
    ya, yb = int(round(y0 - 0.5 * ch)), int(round(y1 + 0.5 * ch))
    win = gcol[max(0, ya):min(h, yb)]
    if win.size == 0:
        return None
    win = cv2.copyMakeBorder(win, max(0, -ya), max(0, yb - h), 0, 0, cv2.BORDER_CONSTANT, value=255)
    return cv2.resize(win, (PW, PH), interpolation=cv2.INTER_AREA)


def to_ink(patches: np.ndarray) -> np.ndarray:
    """uint8 灰度图块 [B, PH, PW] → 墨量 float32（0 白、1 墨），逐块按自身的底色与墨色拉伸。

    训练样本从原图裁（灰底、墨不全黑），管线里的列图是清洗过的（白底、黑墨）；不拉伸的话同一个字两边判得不一样
    （2026-12-01 脉经 1 册：左右结构大字在管线里被判成並排两小字）。底色取 90 分位、墨色取 2 分位；对比太小的块（空格）不放大。"""
    x = patches.reshape(len(patches), -1).astype(np.float32)
    hi = np.percentile(x, 90, axis=1, keepdims=True)
    lo = np.percentile(x, 2, axis=1, keepdims=True)
    ink = np.clip((hi - x) / np.maximum(hi - lo, 60.0), 0.0, 1.0)      # 从底色往下量：空格全 0
    return ink.reshape(patches.shape)


def classify(name: str, gcol: np.ndarray, spans: dict[int, tuple[float, float]]) -> dict[int, np.ndarray]:
    """`spans`＝{格号: (y0, y1)} → {格号: [p大字, p並排两小字, p只有右半]}；量不了的格不在返回里。"""
    import torch
    if gcol.ndim == 3:
        gcol = cv2.cvtColor(gcol, cv2.COLOR_BGR2GRAY)
    keys, xs = [], []
    for k, (y0, y1) in sorted(spans.items()):
        p = cell_patch(gcol, y0, y1)
        if p is not None:
            keys.append(k)
            xs.append(p)
    if not keys:
        return {}
    x = torch.from_numpy(to_ink(np.stack(xs))).unsqueeze(1)
    with torch.no_grad():
        pr = torch.softmax(load(name)(x), 1).numpy()
    return {k: pr[i] for i, k in enumerate(keys)}


def second_opinion(probs: dict[int, np.ndarray], runs: dict[int, float], *, measured: dict[int, float],
                   keep: set[int], split_center) -> set[int]:
    """按分类器改段（原地改 `runs`＝{格号: 缝中心}），返回判成大字的格号（调用方不许段端收编收它们）。

    `measured`＝单格判据量到缝的格的缝中心（没连成段的也在）；`keep`＝人指认为雙行小注的格（不摘）；
    `split_center(格号)`＝量不出缝时取的缝中心（None＝取不了，不补）。"""
    big: set[int] = set()
    for pos in sorted(probs):
        pr = probs[pos]
        if pr[PAIR] >= P_ADD:
            if pos not in runs:
                cx = measured.get(pos)
                if cx is None:
                    cx = split_center(pos)
                if cx is not None:
                    runs[pos] = float(cx)
        elif pr[BIG] >= P_VETO and pos not in keep:
            big.add(pos)
            runs.pop(pos, None)
    return big


def adopt_half_tails(probs: dict[int, np.ndarray], runs: dict[int, float], tail_a: set[int], *,
                     keep: set[int] = frozenset(), split_center=None, ink_frac=None,
                     lone_veto: set[int] = frozenset()) -> None:
    """分类器判「只有右半有字」≥ `P_ADD` 的格收成右半单字（原地改 `runs`、`tail_a`）：

    - 段尾（不是右半单字的格）下一格：缝跟段尾；
    - 段里的格（判据当成並排两小字的，如列尾「闕一／字」的「一」）：改成右半单字，缝不动；
    - 不挨着段的孤格（小注跨列，列首只剩一个「字」、列尾只有一个「闕」）：缝取 `split_center(格号)`，取不了就不收；
      墨太少（`ink_frac(格号)` < `MIN_HALF_INK`，近乎空格带一道框线，脉经 2:54:12）也不收；
      `lone_veto`＝不许当孤格收的格号（單行小注 `jiazhu_solo` 的上下邻格：殿本 solo 旁夹的居中小字被误判成右半，01:161:6／162:7／182:1）。
    `keep`＝不许动的格（人指认的、已认成單行小注或表定半格的）。"""
    for e in [q for q in sorted(runs) if q not in tail_a and q not in keep and q + 1 not in runs]:
        t = e + 1
        if t in probs and t not in keep and probs[t][HALF] >= P_ADD:
            runs[t] = float(runs[e])
            tail_a.add(t)
    for pos in sorted(probs):
        if probs[pos][HALF] < P_ADD or pos in tail_a or pos in keep:
            continue
        if pos not in runs:
            if probs[pos][HALF] < P_HALF_LONE or pos in lone_veto:
                continue
            cx = split_center(pos) if split_center is not None else None
            if cx is None:
                continue
            if ink_frac is not None and ink_frac(pos) < MIN_HALF_INK:
                continue
            runs[pos] = float(cx)
        tail_a.add(pos)


def nested_pair_gate(probs: dict[int, np.ndarray], runs: dict[int, float], patches: dict[int, np.ndarray], *,
                     p_min: float, ink_threshold: int, ruler: float, skip: set[int] = frozenset()) -> dict[int, float]:
    """`row_segment.nested_pair_gate`：分类器判「並排两小字」≥ `p_min`（低于 `P_ADD`）、没进 `runs` 的整宽格，墨的竖向投影在
    墨跨度中段（`NP_BAND`）有一条 ≥ `NP_GAP`×格宽 的整列空缝、缝两侧各有 ≥ `NP_SIDE` 的墨，就补进段（缝＝空缝中心）。
    返回 {格号: 缝中心}（不改 `runs`，调用方并进去）。`skip`＝不许补的格（分类器判大字被摘的、人指认的整宽正文）。

    起因：脉经 2 册 72:7:9「寄｜一」——右边的小字是一横，单格判据（要两侧都有成形的连通体）量不出缝，分类器 0.62（< `P_ADD`）。
    两条件同时过才补：分类器单看不放（19:7:17 0.53、36:5:2 0.80 都是整字，无空缝），几何单看也不放（整册 24 格有这种空缝，
    分类器全在 0.0＝大字，脉、肺一类）。"""
    out: dict[int, float] = {}
    for pos in sorted(probs):
        if pos in runs or pos in skip or pos not in patches:
            continue
        pr = probs[pos]
        if not (p_min <= pr[PAIR] < P_ADD):
            continue
        b = patches[pos] < ink_threshold
        w = b.shape[1]
        xp = b.sum(axis=0)
        ink = np.flatnonzero(xp > 0)
        if len(ink) < 10 or b.sum() < 80:
            continue
        x0, x1 = int(ink[0]), int(ink[-1])
        span = x1 - x0 + 1
        if span < NP_SPAN * ruler:
            continue
        lo, hi = x0 + int(span * NP_BAND[0]), x0 + int(np.ceil(span * NP_BAND[1]))
        best, cur, best_end = 0, 0, -1
        for x in range(lo, hi + 1):
            cur = cur + 1 if xp[x] == 0 else 0
            if cur > best:
                best, best_end = cur, x
        if best < max(3.0, NP_GAP * w):
            continue
        cx = best_end - best / 2.0 + 0.5            # 空缝 [best_end-best+1, best_end] 的中心
        left = float(b[:, :int(cx)].sum()) / float(b.sum())
        if min(left, 1.0 - left) < NP_SIDE:
            continue
        out[pos] = float(cx)
    return out
