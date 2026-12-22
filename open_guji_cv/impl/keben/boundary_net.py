"""字间界线判官（2026-11-26，CV2）：小 CNN 看切线上下各一格的图，判「这里是不是两个字之间」，只用来**重排正文列内部切线**。

缘起：写本（史記文淵閣本）大小字不匀，上下结构的高字字内有白缝（⺮｜官、宀｜寸），DP 在等距先验下把格线放进字内白缝；
这种线不劈连通块、两格 U-Net 一致率也高，纯几何分不出来（ai-team `domain/CV/A22/cut-bench/实验-三书修复-1124.md`）。
判官是「看字」的第二意见：用本书别的册的生产产物（含人钉列）当银标训的二分类，正样本＝相邻两字格的界线（及同一条干净白缝里的
别处），负样本＝离界线 ≥0.2 格距的行墨谷。

用法（`refine_bounds`）：格数不变；只动「上下两格都是正文字」的内部线；每条线在 ±`WIN`×period 内取行墨谷作候选
（要与现线隔着墨——同一条白缝里挪动没有意义），现线判官分 < `p_old` 的才许挪；一列一个小 DP 选线：
代价＝(1−判官分) ＋ 格高偏离 period 的平方×`PITCH_W` ＋ 挪动罚 `MOVE_PEN`。没挪返回 None。

模型：`models/<名>/model.pt`（state_dict，结构见 `_net`），窗口 2×period 高、内容窗口宽，缩到 64×96，灰度反相。
训练与评测脚本：ai-team `domain/CV/A22/cut-bench/boundary-net/`。
"""
from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import functools
from pathlib import Path

import cv2
import numpy as np

PW, PH = 64, 96          # 判官输入（宽 × 高）
WIN = 0.6                # 候选窗口半宽（× period）
MIN_CELL = 0.35          # 重排后格高下限（× period）
GAP_INK = 0.06           # 候选与现线之间行墨（5 行平滑、占内容宽比例）最大值要超过它，才算换了一条缝
PITCH_W = 0.5            # 格高偏离代价权重
MOVE_PEN = 0.05          # 挪动罚
INK_THRESHOLD = 128
#: 换格（`swap`，2026-11-30）：一列里「多切一格、旁边少切一格」——去掉一条判官分低的线（它劈开的两格并起来不高于
#: `SWAP_MERGE_MAX`×period）、在一个高格（≥ `SWAP_SPLIT_MIN`×period）里判官分 ≥ `SWAP_P_ADD` 的行墨谷补一条，格数不变；
#: 两线之间的线不动，只是格号整体挪一位。总代价（1−判官分 ＋ 格高偏离）要降 ≥ `SWAP_GAIN` 才换。
P_NEW_MIN = 0.0          # 目标候选线判官分下限的缺省（0＝6d788f3 之前的旧规则）；row_segment.boundary_net_pmin 传入；写本组层用 0.5
SWAP_MERGE_MAX = 1.5
SWAP_SPLIT_MIN = 1.2
SWAP_P_ADD = 0.3         # 换格补线判官分下限缺省（6d788f3 之前）；row_segment.boundary_net_swap_padd 传入
SWAP_GAIN = 0.3


#: 跨线连通块提示通道（2026-12-22，CV2，`boundary_net_wyg_v2` 起）：窗口里墨的 8 连通块，凡横跨这条线（线上下 ±`HINT_BAND`×period 内
#: 都有笔画、且线附近那一圈有墨）的整块标 1，其余 0。线是白缝时全 0；线劈在笔画上或穿过相触的两字时，被劈的笔画整块亮着——
#: 灰度图里「细白缝」和「相触的字」看着差不多，连通块提示把「这条线切断了一块连着的墨」直接告诉网络。
HINT_BAND = 0.04
HINT_MIN_SIDE = 0.04     # 连通块在线上、下各至少伸出这么多（× period）才算「横跨」


def _net(in_ch: int = 1):
    import torch.nn as nn
    return nn.Sequential(
        nn.Conv2d(in_ch, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d((3, 2)),
        nn.Flatten(), nn.Linear(384, 64), nn.ReLU(), nn.Linear(64, 1))


def model_path(name: str) -> Path:
    return cv_root() / "models" / name / "model.pt"


@functools.lru_cache(maxsize=4)
def load(name: str):
    import torch
    torch.set_num_threads(1)
    sd = torch.load(model_path(name), map_location="cpu", weights_only=True)
    m = _net(int(sd["0.weight"].shape[1]))       # 第一层卷积的输入通道数：1＝灰度（v1），2＝灰度＋跨线连通块提示
    m.load_state_dict(sd)
    m.eval()
    return m


def channels(name: str) -> int:
    return int(load(name)[0].weight.shape[1])


def _window(gcol: np.ndarray, y: float, period: float, value: int) -> np.ndarray:
    h = gcol.shape[0]
    y0, y1 = int(round(y - period)), int(round(y + period))
    win = gcol[max(0, y0):min(h, y1)]
    return cv2.copyMakeBorder(win, max(0, -y0), max(0, y1 - h), 0, 0, cv2.BORDER_CONSTANT, value=value)


def _patch(gcol: np.ndarray, y: float, period: float) -> np.ndarray:
    return cv2.resize(_window(gcol, y, period, 255), (PW, PH), interpolation=cv2.INTER_AREA)


def cross_hint(win: np.ndarray, period: float) -> np.ndarray:
    """`win`＝以线为中心、上下各一格的灰度窗口 → 同尺寸 uint8（0／255）：横跨中线的连通块（见 `HINT_BAND`）。"""
    ink = (win < INK_THRESHOLD).astype(np.uint8)
    h = ink.shape[0]
    mid = h // 2
    band = max(1, int(round(HINT_BAND * period)))
    side = max(1, int(round(HINT_MIN_SIDE * period)))
    if not ink[max(0, mid - band):mid + band + 1].any():
        return np.zeros_like(ink)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    top, bot = st[:, cv2.CC_STAT_TOP], st[:, cv2.CC_STAT_TOP] + st[:, cv2.CC_STAT_HEIGHT]
    ids = [i for i in range(1, n) if top[i] <= mid - side and bot[i] >= mid + side
           and (lab[max(0, mid - band):mid + band + 1] == i).any()]
    return (np.isin(lab, ids).astype(np.uint8) * 255) if ids else np.zeros_like(ink)


def patch2(gcol: np.ndarray, y: float, period: float) -> np.ndarray:
    """两通道窗口 (2, PH, PW) uint8：0＝灰度（同 `_patch`），1＝跨线连通块提示。"""
    win = _window(gcol, y, period, 255)
    g = cv2.resize(win, (PW, PH), interpolation=cv2.INTER_AREA)
    h = cv2.resize(cross_hint(win, period), (PW, PH), interpolation=cv2.INTER_AREA)
    return np.stack([g, h])


def tensor(patches: np.ndarray, ch: int):
    """窗口 uint8 → 网络输入 float：灰度反相、提示通道原样（0–1）。"""
    import torch
    x = torch.from_numpy(patches.astype(np.float32) / 255.0)
    if ch == 1:
        return (1.0 - x).unsqueeze(1)
    x = x.clone()
    x[:, 0] = 1.0 - x[:, 0]
    return x


def score(name: str, gcol: np.ndarray, ys, period: float) -> np.ndarray:
    import torch
    if not len(ys):
        return np.zeros(0)
    m = load(name)
    ch = int(m[0].weight.shape[1])
    pa = np.stack([_patch(gcol, y, period) if ch == 1 else patch2(gcol, y, period) for y in ys])
    with torch.no_grad():
        return torch.sigmoid(m(tensor(pa, ch)).squeeze(1)).numpy()


def _valleys(curve: np.ndarray, min_sep: int = 6) -> list[int]:
    c = np.convolve(curve, np.ones(5) / 5, mode="same")
    out: list[int] = []
    for i in range(2, len(c) - 2):
        if c[i] <= c[i - 1] and c[i] <= c[i + 1] and (c[i] < c[i - 2] or c[i] < c[i + 2] or c[i] == 0):
            if out and i - out[-1] < min_sep:
                if c[i] < c[out[-1]]:
                    out[-1] = i
                continue
            out.append(i)
    return out


def _swap(name, gcol, curve, lines: list[float], pm: dict, period: float, p_drop: float, n_max: int,
          p_add: float = SWAP_P_ADD) -> list[float]:
    """换格：见 `SWAP_*`。`lines` 含首尾（不动），返回新的线（同样条数）。"""
    def cost(ls):
        c = sum(1.0 - pm[y] for y in ls[1:-1])
        return c + sum(PITCH_W * (((b - a) - period) / period) ** 2 for a, b in zip(ls, ls[1:]))

    ls = list(lines)
    for _ in range(n_max):
        drops = [k for k in range(1, len(ls) - 1)
                 if pm[ls[k]] < p_drop and ls[k + 1] - ls[k - 1] <= SWAP_MERGE_MAX * period]
        if not drops:
            break
        adds: list[int] = []
        for m in range(len(ls) - 1):
            a, b = ls[m], ls[m + 1]
            if b - a < SWAP_SPLIT_MIN * period:
                continue
            lo, hi = int(a + MIN_CELL * period), int(b - MIN_CELL * period)
            if hi <= lo:
                continue
            adds += [v + lo for v in _valleys(curve[lo:hi])]
        new = sorted(set(adds) - set(pm))
        if new:
            pm.update(zip(new, score(name, gcol, new, period)))
        adds = [v for v in adds if pm[v] >= p_add]
        if not adds:
            break
        base = cost(ls)
        best = (SWAP_GAIN, None)
        for k in drops:
            for v in adds:
                t = sorted(ls[:k] + ls[k + 1:] + [v])
                g = base - cost(t)
                if g > best[0]:
                    best = (g, t)
        if best[1] is None:
            break
        ls = best[1]
    return ls


def refine_bounds(name: str, col_gray: np.ndarray, content_x, cells, period: float,
                  p_old: float, swap: int = 0,
                  mixed: bool = False, pmin: float = P_NEW_MIN, swap_padd: float = SWAP_P_ADD) -> tuple[list[tuple[int, float]], list[tuple[int, int, float, float]]] | None:
    """返回 (要改的线 [(k, 新 y)], 记录 [(k, 旧 y, 新 y, 旧分, 新分)])；不改返回 None。
    k：按 y 排序的非空格里第 k 格的下沿那条线（上下两格都是正文字）。
    `swap`＞0：挪线之后再做至多这么多次换格（`_swap`）。
    `mixed`：有雙行小注等非正文格的列也做，只动连着 ≥3 个正文字那几段的内部线（段的首尾线不动）；关时整列全是正文字才做。"""
    body = sorted((c for c in cells if c.kind != "blank"), key=lambda c: c.y0)
    if not mixed:
        if len(body) < 4 or any(c.kind != "char" for c in body):
            return None
        runs = [(0, body)]
    else:
        runs, i = [], 0
        while i < len(body):
            j = i
            while j < len(body) and body[j].kind == "char":
                j += 1
            if j - i >= 3:
                runs.append((i, body[i:j]))
            i = max(j, i + 1)
        if not runs:
            return None
    x_lo, x_hi = (int(round(content_x[0])), int(round(content_x[1]))) if content_x else (0, col_gray.shape[1])
    gcol = col_gray[:, max(0, x_lo):max(x_lo + 1, x_hi)]
    curve = (gcol < INK_THRESHOLD).mean(axis=1)
    cs = np.convolve(curve, np.ones(5) / 5, mode="same")
    moves: list[tuple[int, float]] = []
    log: list[tuple[int, int, int, float, float]] = []
    for off, run in runs:
        r = _refine_run(name, gcol, curve, cs, run, period, p_old, swap, pmin, swap_padd)
        if r is not None:
            moves += [(off + j, y) for j, y in r[0]]
            log += [(off + j, *rest) for j, *rest in r[1]]
    return (moves, log) if moves else None


def _refine_run(name, gcol, curve, cs, body, period: float, p_old: float, swap: int,
                pmin: float = P_NEW_MIN, swap_padd: float = SWAP_P_ADD):
    """一段连着的正文字格（`body`，按 y 排）：首尾线不动，重排内部线；返回 (moves, log)（k 从段内算）或 None。"""
    lines = [body[0].y0] + [(body[i - 1].y1 + body[i].y0) / 2 for i in range(1, len(body))] + [body[-1].y1]
    inner = list(range(1, len(lines) - 1))
    cur = [int(round(lines[i])) for i in inner]
    p_cur = score(name, gcol, cur, period)
    cands: list[list[int]] = []
    for j, i in enumerate(inner):
        y0 = cur[j]
        cc = [y0]
        if p_cur[j] < p_old and abs(body[i - 1].y1 - body[i].y0) < 3:
            lo = int(max(lines[i - 1] + MIN_CELL * period, y0 - WIN * period))
            hi = int(min(lines[i + 1] - MIN_CELL * period, y0 + WIN * period))
            for v in _valleys(curve[max(0, lo):max(0, hi)]):
                v += max(0, lo)
                a, b = sorted((v, y0))
                if cs[a:b + 1].max() > GAP_INK:
                    cc.append(v)
        cands.append(sorted(set(cc)))
    if all(len(c) == 1 for c in cands) and not swap:
        return None
    extra = sorted({y for c in cands for y in c} - set(cur))
    pm = dict(zip(cur, p_cur))
    if extra:
        pm.update(zip(extra, score(name, gcol, extra, period)))
        cands = [[y for y in c if y == cur[j] or pm[y] >= pmin] for j, c in enumerate(cands)]
    if all(len(c) == 1 for c in cands) and not swap:
        return None

    def unit(j, y):
        return (1.0 - pm[y]) + (MOVE_PEN if y != cur[j] else 0.0)

    def pitch(h):
        return PITCH_W * ((h - period) / period) ** 2

    INF = float("inf")
    n = len(cands)
    cost = [{y: INF for y in c} for c in cands]
    back: list[dict] = [{} for _ in cands]
    for y in cands[0]:
        cost[0][y] = unit(0, y) + pitch(y - lines[0])
    for j in range(1, n):
        for y in cands[j]:
            best = (INF, None)
            for py, v in cost[j - 1].items():
                if v == INF or y - py < MIN_CELL * period:
                    continue
                t = v + pitch(y - py)
                if t < best[0]:
                    best = (t, py)
            if best[1] is not None:
                cost[j][y] = best[0] + unit(j, y)
                back[j][y] = best[1]
    end = min(((v + pitch(lines[-1] - y), y) for y, v in cost[-1].items() if v < INF), default=None)
    if end is None:
        return None
    path = [end[1]]
    for j in range(n - 1, 0, -1):
        path.append(back[j][path[-1]])
    path.reverse()
    if swap:
        ends = [int(round(lines[0])), int(round(lines[-1]))]
        path = _swap(name, gcol, curve, [ends[0]] + path + [ends[1]], pm, period, p_old, swap, swap_padd)[1:-1]
    moves = [(j, float(y)) for j, y in enumerate(path) if y != cur[j]]
    if not moves:
        return None
    log = [(j, cur[j], int(path[j]), round(float(pm[cur[j]]), 3), round(float(pm[path[j]]), 3)) for j, _ in moves]
    return moves, log
