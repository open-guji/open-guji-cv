"""笔画归属：上下两字之间那块与字身隔白的横画、点（「一二三户音高畫」的头、「旦皿」的底）归上字还是归下字。

**为什么几何判不了**：「二」两横之间的白，常比「二」与上下字之间的白还宽；等距先验、白缝宽窄、离谁近都会把顶横划给上一格，
两格各成一个「像字又不是那个字」的块，也没有一道检查会报。能分开的只有「归过去以后两边还是不是字」。

**做法**（格数不变，只挪界线）：
1. 每格的墨按连通块拆成「截」、行上叠着的并作一截（`strokes`）——一截是这一步的最小单位，不切断、不删除，总有且只有一格要它；
2. 相邻几截拼成一个候选字，认一遍，首位概率的对数当「像字分」（`read` 由调用方注入，本模块不依赖第三步）；
3. 在格数不变的前提下取总分最高的分法（`reassign`）。改动一格扣 `MOVE_COST`，扣完不比现状高就不动。

「旦｜二」与「一百｜三」这类两边都成字的，像字分也可能分不清，所以本模块**只出备选，不改主切法**；挑哪份由第四步按整理本裁
（`steps/seed_admit_altcut._model_col_wins`），没有整理本的列入待审。出表工具 `scripts/read_alt_cells.py`。

**收框丢掉的横画**（`lost_strokes`）也用同一条证据：不在任何字框里的横条，拼回邻格后更像字，或变成另一个同样像样的字
（二→三），才算字的一笔；版框残段拼回去只会更不像字。只点出来给人看，不改框。

常量都按格距的倍数写，不写死像素。纯函数、没有开关。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Sequence

import numpy as np
from scipy import ndimage

SAME_ROW = 0.5       # 两块墨行上叠过矮的那块这么多，算同一截（「心」的点、「三」一横断成的两段）
MIN_AREA = 0.005     # 截的墨不到这么多 × 格距² 是墨点，并进同格相邻的截，不单独挪（格距 110px 时约 60px）
MAX_H = 1.35         # 候选字高不过这么多格距（现行那份不受限）
MAX_STROKES = 7      # 候选字至多由这么多截拼成（「三」3 截、「言」5 截、印得断的字更多）
P_FLOOR = 1e-3       # 像字分的下限：再不像也只记到这里，免得一格的糊字压过全段
MOVE_COST = 0.5      # 候选字与现行不同，每格扣这么多（自然对数）
LOST_NEAR = 0.6      # 丢了的横画离它的字不过这么多格距（「二」两横之间约 0.5）
LOST_GAIN = 0.5      # 拼回去像字分涨这么多 → 是字的一笔
LOST_OTHER_P = 0.5   # 或者变成另一个字，首位概率 ≥ 这个、
LOST_OTHER_DROP = 0.1   # 且像字分没跌过这么多（「二」「三」、「日」「旦」两边都像）

#: 认字：候选字布尔图列表 → 每个的（首位字，概率）
Read = Callable[[list[np.ndarray]], Sequence[tuple[str, float]]]


def _score(p: float) -> float:
    return math.log(max(p, P_FLOOR))


@dataclass(frozen=True)
class Stroke:
    """一截：某一格的墨里，与上下别的截不相连的一段。`mask` 是 [y0, y1) 行、满列宽的布尔图。"""
    cell: int
    y0: int
    y1: int
    mask: np.ndarray

    @property
    def area(self) -> int:
        return int(self.mask.sum())


def _join(a: Stroke, b: Stroke) -> Stroke:
    y0, y1 = min(a.y0, b.y0), max(a.y1, b.y1)
    m = np.zeros((y1 - y0, a.mask.shape[1]), bool)
    for s in (a, b):
        m[s.y0 - y0:s.y1 - y0] |= s.mask
    return Stroke(a.cell, y0, y1, m)


def strokes(owner: np.ndarray, n: int, period: float) -> list[Stroke]:
    """归属图（墨像素＝格下标 0..n-1，其余 <0）→ 各格的截，按格、自上而下。墨点并进同格相邻的截。

    先按连通块分，行上叠着的（叠过矮的那块的 `SAME_ROW`）并成一截：上字的捺脚比下字的头低几行时，行上没有白缝，
    按白行切会把两个字的笔画连成一截。"""
    small = MIN_AREA * period * period
    out: list[Stroke] = []
    for i in range(n):
        mine = owner == i
        lab, _ = ndimage.label(mine, np.ones((3, 3), int))
        rows = sorted((sl[0].start, sl[0].stop, [k]) for k, sl in enumerate(ndimage.find_objects(lab), 1))
        merged = True
        while merged:                                  # 并到没有可并的为止
            merged = False
            for a in range(len(rows)):
                for b in range(a + 1, len(rows)):
                    ra, rb = rows[a], rows[b]
                    lap = min(ra[1], rb[1]) - max(ra[0], rb[0])
                    if lap >= SAME_ROW * min(ra[1] - ra[0], rb[1] - rb[0]):
                        rows[a] = (min(ra[0], rb[0]), max(ra[1], rb[1]), ra[2] + rb[2])
                        del rows[b]
                        merged = True
                        break
                if merged:
                    break
        cur: list[Stroke] = []
        for y0, y1, ks in sorted(rows, key=lambda r: r[0] + r[1]):
            s = Stroke(i, y0, y1, np.isin(lab[y0:y1], ks))
            if cur and (s.area < small or cur[-1].area < small):
                cur[-1] = _join(cur[-1], s)
            else:
                cur.append(s)
        out += cur
    return out


def _tight(m: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(m)
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(ys) else m[:1, :1]


def glyph(parts: Sequence[Stroke]) -> np.ndarray:
    """几截拼成的候选字：紧框内的布尔图。"""
    y0, w = min(s.y0 for s in parts), parts[0].mask.shape[1]      # 上下字笔画交错时，后一截可能起得更高
    m = np.zeros((max(s.y1 for s in parts) - y0, w), bool)
    for s in parts:
        m[s.y0 - y0:s.y1 - y0] |= s.mask
    return _tight(m)


@dataclass(frozen=True)
class Move:
    """改动后的分法。`owner` 是新的归属图（没成截的零星墨行照旧）；`lines` 是挪了的界线 {i: 第 i、i+1 格之间的新 y}（取上格末截与下格首截的
    中点）；`changed` 是墨变了的格 [(下标, 原来认作, 现在认作)]，认作＝(字, 概率)；`gain` 是扣完改动代价后净赢的分。"""
    owner: np.ndarray
    lines: dict[int, float]
    changed: list[tuple[int, tuple[str, float], tuple[str, float]]]
    gain: float


def reassign(owner: np.ndarray, n: int, period: float, read: Read) -> Move | None:
    """一段连着的 n 格重新分截。没有更好的分法返回 None。"""
    ss = strokes(owner, n, period)
    first = [next((j for j, s in enumerate(ss) if s.cell == i), None) for i in range(n)]
    if n < 2 or None in first or len(ss) == n:      # 有格没墨，或每格都只有一截：没有可挪的
        return None
    old = [*first, len(ss)]
    now = set(zip(old, old[1:]))
    spans = sorted(now | {(a, b) for a in range(len(ss)) for b in range(a + 1, min(len(ss), a + MAX_STROKES) + 1)
                          if ss[b - 1].y1 - ss[a].y0 <= MAX_H * period})
    seen = dict(zip(spans, read([glyph(ss[a:b]) for a, b in spans])))
    score = {k: _score(p) - (0.0 if k in now else MOVE_COST) for k, (_ch, p) in seen.items()}
    nxt: dict[int, list[int]] = {}
    for a, b in spans:
        nxt.setdefault(a, []).append(b)
    best: dict[int, tuple[float, list[int]]] = {0: (0.0, [0])}
    for _ in range(n):
        step: dict[int, tuple[float, list[int]]] = {}
        for a, (v, path) in best.items():
            for b in nxt.get(a, ()):
                t = v + score[a, b]
                if b not in step or t > step[b][0]:
                    step[b] = (t, [*path, b])
        best = step
    total, path = best[len(ss)]                     # 现行分法总在候选里，一定走得到
    gain = total - sum(score[k] for k in now)
    if path == old or gain <= 0:
        return None
    new = list(zip(path, path[1:]))
    out = owner.copy()
    for i, (a, b) in enumerate(new):
        for s in ss[a:b]:
            out[s.y0:s.y1][s.mask] = i
    lines = {i: (max(s.y1 for s in ss[new[i][0]:b]) + min(s.y0 for s in ss[b:new[i + 1][1]])) / 2
             for i, b in enumerate(path[1:-1]) if b != old[i + 1]}
    was = list(zip(old, old[1:]))
    return Move(out, lines, [(i, seen[o], seen[k]) for i, (o, k) in enumerate(zip(was, new)) if o != k], round(gain, 2))


def orphan_strokes(ink: np.ndarray, boxes: Sequence[tuple[float, float, float, float]], period: float,
                   content_x: tuple[float, float] | None = None) -> list[tuple[int, int, int, int]]:
    """没有主的横画：列图里像一道横（宽 ≥0.3、高 0.03–0.3 格距、宽过高 1.8 倍）的连通块，墨有一半以上不在任何字框里。

    `boxes` 是本列各字的紧框（列图坐标 x0,y0,x1,y1，`char_index.bbox_col`）。左右都碰到文字带边的是框线、界栏，不算。
    里头多数是版框残段，是不是字的一笔由 `lost_strokes` 判。返回连通块的 (x0, y0, x1, y1)。"""
    lab, _ = ndimage.label(ink, np.ones((3, 3), int))
    lo, hi = content_x or (0, ink.shape[1])
    covered = np.zeros(ink.shape, bool)
    for x0, y0, x1, y1 in boxes:
        covered[max(0, int(np.floor(y0))):int(np.ceil(y1)), max(0, int(np.floor(x0))):int(np.ceil(x1))] = True
    out = []
    for k, sl in enumerate(ndimage.find_objects(lab), 1):
        ys, xs = sl
        h, w = ys.stop - ys.start, xs.stop - xs.start
        if not (0.3 * period <= w and 0.03 * period <= h <= 0.3 * period and w >= 1.8 * h):
            continue
        if xs.stop <= lo or xs.start >= hi or (xs.start <= lo + 1 and xs.stop >= hi - 1):
            continue
        m = lab[sl] == k
        if 2 * int((m & covered[sl]).sum()) < int(m.sum()):
            out.append((xs.start, ys.start, xs.stop, ys.stop))
    return out


def lost_strokes(ink: np.ndarray, boxes: Sequence[tuple[float, float, float, float]], period: float, read: Read,
                 content_x: tuple[float, float] | None = None) -> list[dict]:
    """没有主的横画里，哪些是某个字丢掉的一笔。上下邻格各拼一遍，返回 [{"box", "cell", "old", "new"}]（`cell` 是 `boxes` 下标）。"""
    pairs, glyphs = [], []
    for o in orphan_strokes(ink, boxes, period, content_x):
        for i, b in enumerate(boxes):
            if min(b[2], o[2]) <= max(b[0], o[0]) or max(b[1] - o[3], o[1] - b[3]) > LOST_NEAR * period:
                continue
            was = np.zeros(ink.shape, bool)
            at = np.s_[max(0, int(np.floor(b[1]))):int(np.ceil(b[3])), max(0, int(np.floor(b[0]))):int(np.ceil(b[2]))]
            was[at] = ink[at]
            if not was.any():
                continue
            now = was.copy()
            now[o[1]:o[3], o[0]:o[2]] |= ink[o[1]:o[3], o[0]:o[2]]
            pairs.append((o, i))
            glyphs += [_tight(was), _tight(now)]
    if not pairs:
        return []
    got = read(glyphs)
    out = []
    for (o, i), old, new in zip(pairs, got[::2], got[1::2]):
        gain = _score(new[1]) - _score(old[1])
        if gain > LOST_GAIN or (new[0] != old[0] and new[1] >= LOST_OTHER_P and gain > -LOST_OTHER_DROP):
            out.append({"box": o, "cell": i, "old": old, "new": new})
    return out
