"""认出字以后再定一格的读序（2026-12-29，设计 doc/design/表格处理-CV1到4步.md 第 5.8 节）。

同一格上下两排字数一样、左右又对得齐，横着读还是竖着读，光看位置分不出（史記 12 冊「七年恭侯／應元年」）。字认出来就好办：
读对了是话，读错了不是。这里把 `cell_layout.arrange` 排出来的一种和另外几种摆法都列出来，按「前后字连着写」的常见程度挑。

只在差得够多（`KEEP`）时才改掉看位置定的那种；没见过的字对只记到 `LOW` 为止，认错一两个字不至于翻盘。
注从哪个字起也在这里看（`note_from`）：表里的注都是「集解」「索隱」「師古曰」起头，比照字的大小分准得多——两边是小字、中间一个大年数的格，
小字也是正文。
计数模型：`models/<名>/pairs.npz`，史記、漢書不含表格的各冊全文＋备选页金标表格，建法见 `scripts/table_order/`。
"""
from __future__ import annotations

import functools
import math
import re

import numpy as np

from ...cv_root import cv_root
from .cell_layout import Box, Row, _bands, _columns, _cx, _middle_boxes, _side, _stacks, put_big

KEEP = 8.0            # 别的摆法要比看位置定的高出这么多（自然对数）才换
KEEP_NUM = 1.0        # 只是把居中的年数从句子里拿出来的，高出这么多就换
LOW = -1.0            # 一个字对最多扣这么多
MAX_BANDS = 5         # 分成更多排的，只试「都算一段」和「各排一段」
NEAR = 0.6            # 离竖栏中线不超过这么多字身的，试着当居中的字
NAME_BY = 1.12        # 夹在注中间的侯名，比注大这么多倍以上
BOS, EOS = "^", "$"    # 一段话的头、尾
END = 0.03            # 随便一处正好是尾的机会


class Pairs:
    """二字、三字连写的计数。字先归到同一个字（异体归一）再查。"""

    def __init__(self, chars: str, uni: np.ndarray, bi: tuple[np.ndarray, np.ndarray], tri: tuple[np.ndarray, np.ndarray]):
        self.ix = {c: i for i, c in enumerate(chars)}
        self.uni, self.total, self.bi, self.tri = uni.astype(float), float(uni.sum()), bi, tri

    @staticmethod
    def _get(table: tuple[np.ndarray, np.ndarray], key: int) -> float:
        k = int(np.searchsorted(table[0], key))
        return float(table[1][k]) if k < len(table[0]) and table[0][k] == key else 0.0

    def chance(self, prev: str | None, c: str) -> float:
        """`prev` 后面接 `c` 的机会；`c` 没见过是 0，`prev` 没有或没见过就只看 `c` 自己有多常见。"""
        x, y = self.ix.get(prev, -1), self.ix.get(c, -1)
        if y < 0:
            return 0.0
        p1 = (self.uni[y] + 0.5) / (self.total * 1.2)
        return p1 if x < 0 else 0.8 * (self._get(self.bi, x * len(self.ix) + y) + 3 * p1) / (self.uni[x] + 3) + 0.2 * p1

    def gain(self, chars: list[str]) -> float:
        """这一串字连着写，比随便凑在一起常见多少（对数和）。`chars` 已归一。"""
        n = len(self.ix)
        ids = [self.ix[BOS], *(self.ix.get(c, -1) for c in chars), self.ix[EOS]]
        out, prev = 0.0, -1
        for x, y in zip(ids, ids[1:]):
            if x >= 0 and y >= 0:
                p1 = END if y == ids[-1] else (self.uni[y] + 0.5) / (self.total * 1.2)
                p = 0.8 * (self._get(self.bi, x * n + y) + 3 * p1) / (self.uni[x] + 3) + 0.2 * p1
                if prev >= 0:
                    p = (self._get(self.tri, (prev * n + x) * n + y) + 2 * p) / (self._get(self.bi, prev * n + x) + 2)
                out += max(LOW, math.log(p / p1))
            else:
                out += LOW
            prev = x
        return out


@functools.lru_cache(maxsize=1)
def load(name: str) -> Pairs:
    z = np.load(cv_root() / "models" / name / "pairs.npz")
    return Pairs(str(z["chars"]), z["uni"], (z["bi_key"], z["bi_n"]), (z["tri_key"], z["tri_n"]))


@functools.lru_cache(maxsize=1)
def _variants():
    from ...clustering.variants import VariantMap
    return VariantMap.load()


@functools.lru_cache(maxsize=65536)
def norm(c: str) -> str:
    return _variants().semantic(c)


def layouts(boxes: list[Box], width: float, em: float) -> list[list[Row]]:
    """一格的别种读法。换的是两样：哪些算居中的大字、上下几排怎么分段。"""
    out: list[list[Row]] = []
    side = [_side(b) for b in boxes]
    near = [b for b in boxes if abs(_cx(b) - width / 2) <= NEAR * em]
    large = [b for b, s in zip(boxes, side, strict=True) if s >= 1.2 * float(np.percentile(side, 40))]
    mids: list[list[Box]] = []
    tight = large and max(b[2] for b in large) - min(b[0] for b in large) < 3 * em
    for m in (_middle_boxes(boxes, width, em), [], near, [b for b in near if b in large], large if tight else []):
        if m not in mids and len(m) < len(boxes):
            mids.append(m)
    for mid in mids:
        out += _around(mid, boxes, width, em)
    return out


def _around(mid: list[Box], boxes: list[Box], width: float, em: float) -> list[list[Row]]:
    """`mid` 当居中的大字，别的字的各种分段。大字得两边都有字，不然没有这种读法。"""
    rest = [b for b in boxes if b not in mid]
    if mid and not (any(_cx(b) < width / 2 for b in rest) and any(_cx(b) > width / 2 for b in rest)):
        return []
    out: list[list[Row]] = []
    stacks, bands = _stacks(mid, em), _bands(rest, em)
    for blocks in _splits(bands):
        rows: list[Row] = []
        for q in blocks:
            if len(_bands(q, em)) == 1:
                rows.append(Row(sorted(q, key=lambda b: -_cx(b)), "h" if len(q) > 1 else "v"))
            else:
                rows += [Row(c) for c in _columns(q)]
        out.append(put_big(rows, stacks, em))
    return out


def _splits(bands: list[list[Box]]):
    """上下几排：相邻两排并不并成一段，各种并法。"""
    n = len(bands)
    marks = range(1 << max(0, n - 1)) if n <= MAX_BANDS else (0, (1 << (n - 1)) - 1)
    for z in marks:
        out = [list(bands[0])]
        for i in range(1, n):
            if z >> (i - 1) & 1:
                out.append(list(bands[i]))
            else:
                out[-1] = out[-1] + list(bands[i])
        yield out


def reorder(rows: list[Row], said: dict[Box, str], width: float, em: float, pairs: Pairs) -> tuple[list[Row], float]:
    """看位置排好的一格（`cell_layout.arrange`）＋每个框认出来的字 → 读序、比原来高出多少（0＝没换）。居中的大字和小字各算各的。"""
    boxes = sorted(b for r in rows for b in r.boxes)
    if len(set(boxes)) < len(boxes) or len(boxes) < 2:
        return rows, 0.0
    said = {b: norm(c) for b, c in said.items()}
    seen: dict[tuple[str, ...], float] = {}
    ways = [rows, *layouts(boxes, width, em)]

    def part(way: list[Row], big: bool) -> float:
        s = tuple(said[b] for r in way if r.big == big for b in r.boxes)
        if s and s not in seen:
            seen[s] = pairs.gain(list(s))
        return seen.get(s, 0.0)

    def score(way: list[Row]) -> float:
        return part(way, False) + part(way, True)
    val = [score(way) for way in ways]
    k = int(np.argmax(val))
    now, at = (ways[k], val[k]) if val[k] - val[0] > KEEP else (rows, val[0])
    # 居中的年数排在小字中间，没当成大字（或者碰巧落在中线上的小字跟着当了大字）：只留年数居中，句子连着更通就换
    had = {b for r in now if r.big for b in r.boxes}
    num = [b for b in boxes if said[b] in DIGITS and abs(_cx(b) - width / 2) <= NEAR * em]
    best, text = (at + KEEP_NUM, now), part(now, False)
    for mid in ([*{*had, *num}], num):
        if mid and set(mid) != had:
            best = max([best, *((score(way), way) for way in _around(sorted(mid), boxes, width, em) if part(way, False) >= text)], key=lambda t: t[0])
    if best[1] is not now:
        at, now = best
    return now, at - val[0]


# 起头的字：书名，或「某某曰」。「曰」常认成「日」，一并认
_WHO = ("師古|如淳|孟康|晉灼|臣瓚|應劭|服[虔䖍]|蘇林|韋昭|張晏|李奇|文穎|鄧展|鄭氏|徐廣|裴駰|劉攽|劉敞|宋祁")
NOTE = re.compile(f"集[解觧]|索[隱隠隐𨼆]|正義曰|一[云作]|(?:{_WHO})[曰日]")


DIGITS = set("一二三四五六七八九十")
LABEL = re.compile("[一二三四五六七八九十]+世|[^一二三四五六七八九十廿卅元年]{2,3}")


def labels_first(rows: list[Row], said: dict[Box, str]) -> list[Row]:
    """居中的「六世」「濟北」标的是这一格是第几世、哪一国，先读它，再读两边的字；居中的年数（史記）还照高低排。"""
    first = [r for r in rows if r.big and LABEL.fullmatch("".join(said[b] for b in r.boxes))]
    return rows if rows[:len(first)] == first else [*first, *(r for r in rows if r not in first)]


def names_first(rows: list[Row], said: dict[Box, str]) -> list[Row]:
    """大字的侯名在中间、注从右边起头绕到左边的格：先读侯名，再读注（切字时照高低把右边那条注排在前面）。
    切字时没认出中间是大字的，这里既然知道最右边一条是注，就按「中间几条比两边大」再找一次。"""
    if rows[0].big or not NOTE.match("".join(said[b] for r in rows if not r.big for b in r.boxes)):
        return rows
    if any(r.big for r in rows):
        return [r for r in rows if r.big] + [r for r in rows if not r.big]
    size = [[_side(b) for b in r.boxes] for r in rows]
    best, at = 0.0, None
    for i in range(1, len(rows) - 1):
        for j in range(i + 1, len(rows)):
            inn, out = sum(size[i:j], []), sum(size[:i] + size[j:], [])
            r = float(np.median(inn) / np.median(out))
            v = math.log(r) * math.sqrt(len(inn) * len(out)) if r >= NAME_BY else 0.0     # 差得多、两边字数又都够的
            if v > best and min(np.median(x) for x in size[i:j]) > np.median(out):
                best, at = v, (i, j)
    if at is None:
        return rows
    i, j = at
    return [Row(r.boxes, r.dir, True, r.p) for r in rows[i:j]] + rows[:i] + rows[j:]


def notes(rows: list[Row], said: dict[Box, str]) -> dict[Box, bool] | None:
    """每个框是不是注；整格没有起头的字是 None。注从起头的字起，到格尾或下一个居中大字为止（大字后面另起一年，又是正文）。"""
    order = [(b, r.big) for r in rows for b in r.boxes]
    starts = {m.start() for m in NOTE.finditer("".join(c if len(c) == 1 else "□" for c in (said[b] for b, _ in order)))}
    if not starts:
        return None
    out, on = {}, False
    for i, (b, big) in enumerate(order):
        on = (on and not big) or i in starts
        out[b] = on
    return out
