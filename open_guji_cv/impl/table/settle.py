"""表格里的字，两路认法合起来再定（2026-12-29，设计 doc/design/表格处理-CV1到4步.md 第 5.10 节）。

第三步的字形库匹配（3a）拿字块逐个刻例比，形近字的分常差不到一分（「侯」0.965、「候」0.959）；切字用的小字形库
（`reader`）拿同两部书每个字的几个代表比，偏的地方不一样。两路的分相加，错字少掉三分之二；分差很小的再看前后字连写有多平常。

只合分、只排候选，不判放行。
"""
from __future__ import annotations

import math

from .read_order import BOS, Pairs, norm
from .reader import CAP, USUAL, Read

BANK = 1.5           # 小字形库的分乘这个数再加
MISS = 0.05          # 只有一路提到的字，另一路按它自己最低的分再减这么多算
SAY = 0.01           # 前后字连写的分量：小，只在分差不大时起作用。书影上印错的字不能照常见的话改掉


def merge(a: Read, b: Read) -> dict[str, float]:
    """3a 的候选和小字形库的候选 → 各字（异体归一）的合分。"""
    pa, pb = {}, {}
    for got, src in ((pa, a), (pb, b)):
        for c, s in src:
            got[norm(c)] = max(s, got.get(norm(c), 0.0))
    la, lb = min(pa.values(), default=0.9) - MISS, min(pb.values(), default=0.5) - MISS
    return {c: pa.get(c, la) + BANK * pb.get(c, lb) for c in [*pa, *(c for c in pb if c not in pa)]}


def _next(pairs: Pairs, prev: str, c: str) -> float:
    p = pairs.chance(prev, c)
    return SAY * (-CAP if p <= 0 else max(-CAP, min(CAP, math.log(p) + USUAL)))


def settle(seq: list[dict[str, float]], pairs: Pairs) -> list[str]:
    """按读序排好的各字合分 → 每处定哪个字：合分加连写，整串最高的一种。空的（没有候选）给空串，前后各算各的。"""
    ways: dict[str, tuple[float, list[str]]] = {BOS: (0.0, [])}
    for one in seq:
        if not one:
            v, way = max(ways.values(), key=lambda w: w[0])
            ways = {BOS: (v, [*way, ""])}
            continue
        new = {}
        for c, s in one.items():
            v, way = max(((w[0] + _next(pairs, prev, c), w[1]) for prev, w in ways.items()), key=lambda t: t[0])
            new[c] = (v + s, [*way, c])
        ways = new
    return max(ways.values(), key=lambda w: w[0])[1]


def form(c: str, a: Read, b: Read) -> str:
    """归一以后的字 `c` 写成哪个形：3a 的候选里有就用它的，再用小字形库的。"""
    return next((x for x, _ in [*a, *b] if norm(x) == c), c)
