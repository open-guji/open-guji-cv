"""年表、月表同一横栏的数一格比一格多一（二十一、二十二、二十三……）。一格自己认不通、左右邻格认得通时，
邻格就说出这格该是几：照那几个字断一遍，每个字都真像，才换。

只拿来定「在哪儿下刀」。邻格说的数和书影不像（换了王、改了元、书上本来就数错），就不动。"""
from __future__ import annotations

import collections
from collections.abc import Callable, Hashable, Sequence

import numpy as np

from .read_order import norm

Box = tuple[int, int, int, int]
Read = list[tuple[str, float]]

NUMS = [norm(c) for c in "一二三四五六七八九"]
TEN, MONTH = norm("十"), norm("月")
ALL = [*NUMS, TEN, MONTH]

TRUST = 0.6     # 邻格每个字都要像到这个程度，才拿它来数
EACH = 0.5      # 照邻格断出来的每个字，至少这么像
EACH_MONTH = 0.4    # 「月」多半连着上头那一横，断下来总带点别的墨，放宽些
MEAN = 0.62     # 平均至少这么像
GAIN = 0.03     # 换掉的几块原来也读得成一个数的，要比原来平均好这么多才换
LEFT = 0.3      # 数底下剩的那块认不清、或者又是个数字的，扣这么多分
LOSS = 0.2      # 原来读不成数的，差不过这么多就换
NEAR = 0.5      # 左右邻格接得上的，那格的分乘这个数加进来（隔一格的再减半）
CLEAR = 0.75    # 数后面跟着字的，那个字要像到这个程度，前面的数才算认通（「二士」多半是「二十一」）
SKIP = 1.0      # 没用上的墨占一叠的比例，乘这个数从分里扣
DROP = 0.45     # 定字读出来不成数的（「三一二月」「干七」），换成念得通的数，合分平均不差过这么多
NUDGE = 0.15    # 定字时，邻格说的那个字加这么多分
MORE = 2        # 原来多切出几块，也试着并回来
FEWER = 3       # 粘成一块的，最多拆出多少块来


def parse(cs: list[str]) -> tuple[int, bool, int] | None:
    """打头的数：`(几, 后面跟不跟「月」, 占几个字)`；不是数打头给 None。只认到九十九。"""
    i = v = 0
    if i < len(cs) and cs[i] in NUMS[1:] and i + 1 < len(cs) and cs[i + 1] == TEN:
        v, i = 10 * (NUMS.index(cs[i]) + 1), i + 2
    elif i < len(cs) and cs[i] == TEN:
        v, i = 10, 1
    if i < len(cs) and cs[i] in NUMS:
        v, i = v + NUMS.index(cs[i]) + 1, i + 1
    if not v:
        return None
    month = i < len(cs) and cs[i] == MONTH
    return v, month, i + month


def spell(v: int, month: bool) -> list[str]:
    t, u = divmod(v, 10)
    return ([NUMS[t - 1]] if t > 1 else []) + ([TEN] if t else []) + ([NUMS[u - 1]] if u else []) + ([MONTH] if month else [])


def expect(at: list[Hashable], said: list[tuple[int, bool] | None]) -> list[list[tuple[int, bool]]]:
    """各格 `(…, 第几竖栏, 第几横栏)` 和读通的数 → 左右两格各说这格该是几，说的多的在前。"""
    by = {a: s for a, s in zip(at, said, strict=True) if s}
    out = []
    for *t, r, c in at:
        n: collections.Counter = collections.Counter()
        for d in (-1, 1, -2, 2):
            if (s := by.get((*t, r + d, c))) and 0 < s[0] - d < 100:
                n[s[0] - d, s[1]] += 3 - abs(d)
        out.append([k for k, _ in n.most_common(2)])
    return out


def segments(r: np.ndarray, cuts: list[int], tight: Callable, lo: float, hi: float) -> list[tuple[int, int, Box]]:
    """一叠墨 `r` 上任两刀之间、高度像一个字的：`(第几刀, 第几刀, 收紧的框)`。"""
    out = []
    for a in range(len(cuts)):
        for b in range(a + 1, len(cuts)):
            if lo <= cuts[b] - cuts[a] <= hi and (q := tight(r, 0, cuts[a], r.shape[1], cuts[b])) and r[q[1]:q[3], q[0]:q[2]].sum() > 25:
                out.append((a, b, q))
    return out


def fits(r: np.ndarray, cuts: list[int], segs: list[tuple[int, int, Box]], sim: np.ndarray, end: int, n: int) -> dict[tuple[int, bool], tuple[float, list[Box]]]:
    """`end` 行以上的墨照数的读法从上到下断开，头尾可以丢下一点墨（格线残段）→ 每个数 `(几, 有没有「月」)` 的最好断法。
    `sim[k, j]`：第 `k` 段像 `ALL[j]` 的程度；`n`：这截墨原来切成几块。"""
    above = np.concatenate([[0], np.cumsum(r.sum(1))])
    ink = float(above[end])
    if not ink:
        return {}
    go: dict[int, list[tuple[int, int]]] = {}
    for k, (a, _, q) in enumerate(segs):
        if q[3] <= end:
            go.setdefault(a, []).append((k, segs[k][1]))
    # 每个状态：(读到哪儿, 十位, 个位, 有没有「月」) → {到第几刀: (分的和, 用了哪几段)}
    ways: dict[tuple, dict[int, tuple[float, tuple]]] = {(0, 0, 0, False): {a: (0.0, (), a) for a in range(len(cuts))}}
    out: dict[tuple[int, bool], tuple[float, list[Box]]] = {}
    while ways:
        new: dict[tuple, dict] = {}
        for (st, t, u, mo), by in ways.items():
            for to, j in _steps(st, t, u, mo):
                got = new.setdefault(to, {})
                for a, (v, ks, a0) in by.items():
                    for k, b in go.get(a, ()):
                        if sim[k, j] >= (EACH_MONTH if to[3] else EACH) and v + sim[k, j] > got.get(b, (0.0,))[0]:
                            got[b] = (v + float(sim[k, j]), (*ks, k), a0)
        ways = {s: g for s, g in new.items() if g}
        for (_, t, u, mo), by in ways.items():
            if (w := (10 * t + u, mo))[0] and by and n - MORE <= len(spell(*w)) <= n + FEWER:
                v, ks = max((v / len(ks) - SKIP * float(ink - above[min(end, cuts[b])] + above[cuts[a0]]) / ink, ks) for b, (v, ks, a0) in by.items())
                if len(ks) == len(spell(*w)) and v > out.get(w, (0.0,))[0]:
                    out[w] = (v, [segs[k][2] for k in ks])
    return out


def _steps(st: int, t: int, u: int, mo: bool) -> list[tuple[tuple, int]]:
    """读到 `(哪儿, 十位, 个位, 月)`，下一个字可以是什么：`(新状态, ALL 里第几个字)`。0 开头、1 念了一个数、2 念了「十」、3 念完个位、4 念了「月」。"""
    ten, month = len(NUMS), len(NUMS) + 1
    if st == 0:
        return [((1, 0, k + 1, False), k) for k in range(9)] + [((2, 1, 0, False), ten)]
    out = [((4, t, u, True), month)] if st < 4 else []
    if st == 1 and u > 1:
        out.append(((2, u, 0, False), ten))
    if st == 2:
        out += [((3, t, k + 1, False), k) for k in range(9)]
    return out


def doubtful(at: list[tuple], ways: list[dict], numeral: list[bool]) -> list[int]:
    """哪几格要照数断一遍：自己没认通，打头像个数，或者左右有一格是认通的数；自己认通了，可是和左右都接不上、左右却接得上的，也断一遍。"""
    known = {a: next(iter(w)) for a, w in zip(at, ways, strict=True) if w}
    out = []
    for i, (a, w, num) in enumerate(zip(at, ways, numeral, strict=True)):
        v, u = (known.get((*a[:-2], a[-2] + d, a[-1])) for d in (-1, 1))
        if not w:
            if num or v or u:
                out.append(i)
        elif v and u and u[0] - v[0] == 2 and u[1] == v[1] and known[a] != (v[0] + 1, v[1]):
            out.append(i)
    return out


def agree(at: list[tuple], ways: list[dict[tuple[int, bool], float]]) -> dict[int, tuple[int, bool]]:
    """各格可能的数和分 → 和左右两格接得上、加起来分最高的那个。左右都接不上的不给。"""
    by, out = dict(zip(at, ways, strict=True)), {}
    for i, (a, w) in enumerate(zip(at, ways, strict=True)):
        best = None
        for (v, mo), s in w.items():
            near = [NEAR / abs(d) * by.get((*a[:-2], a[-2] + d, a[-1]), {}).get((v + d, mo), 0.0) for d in (-2, -1, 1, 2)]
            if any(near) and (best is None or s + sum(near) > best[0]):
                best = (s + sum(near), (v, mo))
        if best:
            out[i] = best[1]
    return out


def nudge(marks: list[dict[str, float]], want: tuple[int, bool]) -> list[dict[str, float]]:
    """定字：打头几个字里，邻格说的那个字本来就在候选里的，加一点分。有一个不在候选里，就整格不动。"""
    cs = spell(*want)
    if len(marks) < len(cs) or any(c not in m for c, m in zip(cs, marks, strict=False)):
        return marks
    return [{**m, cs[i]: m[cs[i]] + NUDGE} if i < len(cs) else m for i, m in enumerate(marks)]


def spoken(marks: list[dict[str, float]], cs: list[str], want: Sequence[tuple[int, bool]] = ()) -> tuple[int, bool] | None:
    """定字：打头几个字像数又念不通（「三一二月」「士二」），在候选里找念得通、最像的数。本来就念得通的给 None。

    打头看不出是数的（「二士七」「二十公月」），要一格从头到尾正好念成一个数才换。`want`：左右邻格说的数，先挑。
    """
    got = parse(cs)
    k = got[2] if got else 0
    run = next((i for i, c in enumerate(cs) if c not in ALL), len(cs))
    if k == len(cs) or got and cs[run:run + 1] == ["年"]:                           # 「一二年侯敖……」：先一个数，另起一句「二年」
        return None
    whole = not (cs[k] in ALL if got else len(cs) > 1 and cs[1] in ALL)
    best = None
    for v in range(1, 100):
        for month in (False, True):
            w = spell(v, month)
            n = len(w)
            if n < 2 or n > len(cs) or n < len(cs) and (whole or cs[n] in ALL) or any(c not in m for c, m in zip(w, marks, strict=False)):
                continue
            drop = float(np.mean([marks[i].get(cs[i], 0.0) - marks[i][c] for i, c in enumerate(w)]))
            drop -= NUDGE * ((v, month) in want)
            if drop <= DROP and (best is None or drop < best[0]):
                best = (drop, (v, month))
    return best and best[1]
