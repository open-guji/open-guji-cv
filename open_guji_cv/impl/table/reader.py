"""切好的框认不出是什么字的，连同上下叠着的一起，换切点再认（2026-12-29，设计 doc/design/表格处理-CV1到4步.md 第 5.9 节）。

「汝南」「膠東」「二十五」笔画连成一块，光看形状像是一个字，判官（`one_char`）分不出。拿两部书自己的字形库认一认就清楚：
整块哪个字都不像，拆开各自像一个字，连起来又是常见的话，就拆。

模型在 R2：`models/<reader>/net.pt`（相似度网络）、`bank.npz`（每字几个代表），训练见 `scripts/table_judge/build_reader.py`；
字的连写计数用 `read_order` 那一份。
"""
from __future__ import annotations

import functools
import math

import numpy as np

from ...cv_root import cv_root
from .cell_layout import Box, _tight
from .read_order import Pairs, load as load_pairs, norm

LO = 0.72            # 最像的字也不到这么像，算认不出
STEP = 0.12          # 每隔这么多字身试一刀，再挪到近旁墨最少的一行
SHORT, TALL = 0.14, 1.25     # 一个字最矮、最高多少字身
FLAT = 0.55          # 不到这么高的一叠不试
OVER = 0.6           # 上下两框横向重叠占窄者这么多，算叠着
NEXT = 0.25          # 上下隔开不到这么多字身，算叠着
STACK = 4.0          # 一叠最高多少字身
MEAN = 0.27          # 拆开以后平均每块至少这么多字身高，再碎就是把一个字拆成了笔画
FAIR = 0.5           # 拆多了的，每块至少这么像一个字
GAIN = 0.15          # 新切法要比原来好这么多才换
SAY = 0.02           # 「连得成话」的分量：一个字的对数机会乘这个数，再和「像不像」相加
USUAL, CAP = 4.0, 4.0        # 对数机会加上 `USUAL`，截在正负 `CAP` 之间
TOP = 3              # 每块留几个最像的字
KEEP = 8             # 连的时候每个切点留几种读法

ONE = norm("一")

Read = list[tuple[str, float]]        # 最像的几个字（异体归一）和像的程度（余弦）


@functools.lru_cache(maxsize=1)
def _load(name: str):
    import torch

    from ...clustering.sim_cnn import SimNet
    d = cv_root() / "models" / name
    sd = torch.load(d / "net.pt", map_location="cpu", weights_only=True)
    net = SimNet()
    net.load_state_dict({k: v for k, v in sd.items() if k != "W"})
    net.eval().to(memory_format=torch.channels_last)            # 快六成，结果不变
    z = np.load(d / "bank.npz")
    chars = np.array(list(str(z["chars"])))
    start = np.flatnonzero(np.concatenate([[True], chars[1:] != chars[:-1]]))
    vec = z["vec"].astype(np.float32)
    vec /= np.linalg.norm(vec, axis=1, keepdims=True)
    return net, vec, start, [norm(str(c)) for c in chars[start]]


def _patch(m: np.ndarray, b: Box) -> np.ndarray | None:
    from ...clustering.normalize import normalize_patch
    q = _tight(m, *b)
    if q is None:
        return None
    k = normalize_patch(np.pad(np.where(m[q[1]:q[3], q[0]:q[2]], 0, 255).astype(np.uint8), 3, constant_values=255))
    return None if k is None or k.shape != (64, 64) else (k > 0).astype(np.uint8)


def read(name: str, views: list[tuple[np.ndarray, Box]]) -> list[Read]:
    """`(格图, 框)` 一批 → 每框最像的 `TOP` 个字。空框、认不了的给空表。"""
    from ...clustering.sim_cnn import embed
    out: list[Read] = [[] for _ in views]
    ks = [_patch(m, b) for m, b in views]
    ix = [i for i, k in enumerate(ks) if k is not None]
    if not ix:
        return out
    net, vec, start, chars = _load(name)
    e = embed(net, [ks[i] for i in ix], 64)
    for a in range(0, len(ix), 256):
        s = np.maximum.reduceat(e[a:a + 256] @ vec.T, start, axis=1)
        few = np.argpartition(-s, 8, axis=1)[:, :8]
        for i, row, js in zip(ix[a:a + 256], s, few, strict=True):
            got: dict[str, float] = {}
            for j in sorted(js, key=lambda j: -row[j]):
                got.setdefault(chars[j], float(row[j]))
            out[i] = list(got.items())[:TOP]
    return out


def _say(pairs: Pairs, prev: str | None, c: str) -> float:
    """`prev` 后面接 `c` 有多平常：常见的话是正数，凑不成话的是负数。"""
    p = pairs.chance(prev, c)
    return -CAP * SAY if p <= 0 else SAY * max(-CAP, min(CAP, math.log(p) + USUAL))


def _extend(ways: list[tuple], pairs: Pairs, got: Read, share: float, k: int) -> list[tuple]:
    """在每种读法 `(分, 末字, 用了哪几块)` 后面接上第 `k` 块。"""
    out = []
    for c, s in got:
        v, way = max(((w[0] + _say(pairs, w[1], c), w) for w in ways), key=lambda t: t[0])
        out.append((v + share * s, c, (*way[2], k)))
    return out


def _best(ways: list[tuple]) -> list[tuple]:
    got: dict = {}
    for w in sorted(ways, key=lambda w: -w[0]):
        got.setdefault(w[1], w)
    return list(got.values())[:KEEP]


def _stack(boxes: list[Box], i: int, em: float) -> list[int]:
    """和第 `i` 框上下叠着的一串，从上到下。"""
    g, more = [i], True
    while more:
        more = False
        x0, y0, x1, y1 = _hull([boxes[k] for k in g])
        for k, q in enumerate(boxes):
            if k in g or min(q[2], x1) - max(q[0], x0) < OVER * min(q[2] - q[0], x1 - x0):
                continue
            if max(q[1] - y1, y0 - q[3]) <= NEXT * em and max(q[3], y1) - min(q[1], y0) <= STACK * em:
                g.append(k)
                more = True
                break
    return sorted(g, key=lambda k: boxes[k][1])


def _hull(bs: list[Box]) -> Box:
    return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)


def _cuts(r: np.ndarray, em: float) -> list[int]:
    n, step = r.shape[0], max(2, round(STEP * em))
    ink = r.sum(1)
    out = {0, n}
    for y in range(step, n - step // 2, step):
        a = max(1, y - step // 2)
        out.add(a + int(ink[a:min(n, y + step // 2 + 1)].argmin()))
    return sorted(out)


def _sound(new: list[Read], n: int, high: float) -> bool:
    """换出来的切法站不站得住。`n`：原来几块；`high`：这一叠几个字身高。"""
    if high < MEAN * len(new):
        return False
    if len(new) > n and min(r[0][1] if r else 0.0 for r in new) < FAIR:
        return False
    # 只是从头上或尾上多分出一个「一」：十有八九是贴着字的格线残段（真的「十一」连成一块时像「士」，判官那一步也难分）
    return not (len(new) == n + 1 and any(r and r[0][0] == ONE for r in (new[0], new[-1])))


def recut(m: np.ndarray, em: float, boxes: list[Box], reads: list[Read], look, pairs: Pairs) -> list[Box]:
    """一格切好的框 `boxes`（各框认字 `reads`）→ 换过切点的框。没有认不出的、或者换了不更好的，原样还回。

    `look(格图, 框)` → 各框认字。好坏＝各块「像的程度 × 墨占这一叠的份」之和，加上从上到下连得成不成话。"""
    out, done = list(boxes), set()
    for i in sorted(range(len(boxes)), key=lambda i: reads[i][0][1] if reads[i] else 0.0):
        if i in done or (reads[i] and reads[i][0][1] >= LO):
            continue
        g = [k for k in _stack(boxes, i, em) if k not in done]
        done |= set(g)
        x0, y0, x1, y1 = _hull([boxes[k] for k in g])
        if y1 - y0 < FLAT * em:
            continue
        r = m[y0:y1, x0:x1].copy()
        for k, q in enumerate(boxes):                           # 别的框里的墨不算
            if k not in g:
                r[max(0, q[1] - y0):max(0, q[3] - y0), max(0, q[0] - x0):max(0, q[2] - x0)] = False
        ink = float(r.sum())
        cuts, seg, new = _cuts(r, em), {}, []
        for a in range(len(cuts)):
            for b in range(a + 1, len(cuts)):
                if SHORT * em <= cuts[b] - cuts[a] <= TALL * em:
                    q = _tight(r, 0, cuts[a], x1 - x0, cuts[b])
                    if q and r[q[1]:q[3], q[0]:q[2]].sum() > 25:
                        seg[a, b] = len(new)
                        new.append(q)
        if not new or not ink:
            continue
        got = look(r, new)
        share = [float(r[q[1]:q[3], q[0]:q[2]].sum()) / ink for q in new]
        ways: list[list[tuple]] = [[(0.0, None, ())]]
        for b in range(1, len(cuts)):
            at = list(ways[b - 1])                              # 这一小段的墨不要
            for a in range(b):
                k = seg.get((a, b))
                if k is not None and ways[a]:
                    at += _extend(ways[a], pairs, got[k], share[k], k)
            ways.append(_best(at))
        old = [(0.0, None, ())]
        for k in g:
            a = boxes[k]
            w = float(r[max(0, a[1] - y0):a[3] - y0, max(0, a[0] - x0):a[2] - x0].sum()) / ink
            old = _extend(old, pairs, reads[k][:TOP] or [("", 0.0)], w, k)
        v, _, ks = ways[-1][0]
        if ks and v > max(w[0] for w in old) + GAIN and _sound([got[k] for k in ks], len(g), (y1 - y0) / em):
            gone = {boxes[k] for k in g}
            out = [q for q in out if q not in gone] + [(new[k][0] + x0, new[k][1] + y0, new[k][2] + x0, new[k][3] + y0) for k in ks]
    return out


def _turn(m: np.ndarray, boxes: list[Box]) -> tuple[np.ndarray, list[Box]]:
    """整格转 180 度（史記 14 冊有倒着写的格）。"""
    h, w = m.shape
    return np.ascontiguousarray(m[::-1, ::-1]), [(w - b[2], h - b[3], w - b[0], h - b[1]) for b in boxes]


def _mean(rs: list[Read]) -> float:
    return sum(r[0][1] if r else 0.0 for r in rs) / max(1, len(rs))


def recut_cells(name: str, pairs: str, em: float, cells: list[tuple[np.ndarray, list[Box]]]) -> list[list[Box]]:
    """一页各格 `(格图, 切好的框)` → 换过切点的框。"""
    first, k, out = read(name, [(m, b) for m, bs in cells for b in bs]), 0, []

    def look(r, bs):
        return read(name, [(r, b) for b in bs])
    for m, bs in cells:
        rs, k = first[k:k + len(bs)], k + len(bs)
        if all(r and r[0][1] >= LO for r in rs):
            out.append(bs)
            continue
        turned = _mean(rs) < LO
        if turned:                                              # 多数认不出：倒过来认认看
            m2, b2 = _turn(m, bs)
            r2 = look(m2, b2)
            turned = _mean(r2) > _mean(rs) + 0.1
        got = recut(m2, em, b2, r2, look, load_pairs(pairs)) if turned else recut(m, em, bs, rs, look, load_pairs(pairs))
        out.append(_turn(m, got)[1] if turned else got)
    return out
