"""切好的框认不出是什么字的，连同上下叠着的一起，换切点再认（2026-12-29，设计 doc/design/表格处理-CV1到4步.md 第 5.9 节）。

「汝南」「膠東」「二十五」笔画连成一块，光看形状像是一个字，判官（`one_char`）分不出。拿两部书自己的字形库认一认就清楚：
整块哪个字都不像，拆开各自像一个字，连起来又是常见的话，就拆（`recut`）。认过以后顺手再修三样：空格子里的格线残段清掉（`is_scrap`），
左右并成一个框的分开（`beside`），清清楚楚没框的字补上（`missed`）。

模型在 R2：`models/<reader>/net.pt`（相似度网络）、`bank.npz`（每字几个代表），训练见 `scripts/table_judge/build_reader.py`；
字的连写计数用 `read_order` 那一份。
"""
from __future__ import annotations

import functools
import math

import cv2
import numpy as np

from ...cv_root import cv_root
from . import count
from .cell_layout import Box, _tight, arrange
from .one_char import quick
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
PAIR = (0.85, 1.05, 0.5, 0.03, 0.6)    # 两个字粘成一块的：高过宽、高过字身的这么多倍，拆开后各至少这么像，好这么多就换；整块看着已经这么像一个字的不算
HALF = 0.3           # 粘成一块的两个字，矮的那个至少占这么多
SAY = 0.02           # 「连得成话」的分量：一个字的对数机会乘这个数，再和「像不像」相加
USUAL, CAP = 4.0, 4.0        # 对数机会加上 `USUAL`，截在正负 `CAP` 之间
EDGE, NONE, THIN = 0.9, 0.6, 0.2      # 整格的框都挤在离格边这么多字身里、都不到这么像一个字（或窄过这么多字身），是格线残段
WIDE, SIDE = 1.25, 0.35      # 宽过这么多字身的才试左右分；分开后每块至少这么宽
PLAIN = 0.8          # 左右分开的两边，都要像到这个程度
CLEAR = 0.88         # 补漏的，要像到这个程度
DIGIT, MID = 0.8, 0.5        # 居中的大数字（中心离格子中线不到 `MID` 个字身）和「一」，像到这个程度就补
DIM, ALONE = ((0.78, 0.08), (0.74, 0.12)), (0.5, 1.25)     # 一个字大小（长宽都在这几个字身之间）的，像到这么多、又比第二像的高出这么多，就补
LARGE = 2.2          # 补的框最大几个字身（居中的「一」「八」很宽）
BARE = 0.5           # 一块墨有这么多没被框住，算漏了
JOIN = (0.1, 0.4)    # 隔开不到这么多字身的墨算一块；「八」两笔离得远，松紧各试一次
RIM = 0.3            # 离格子上下边不到这么多字身的一横，多半是格线残段；远过它的才可能是「一」
FLOOR = 0.5          # 整格的墨都挤在离下边这么多字身里，是格线残段
DUST = 0.05          # 整格的墨不到这么多个字身见方，是残点
STUB = (0.4, 0.15, 0.6)      # 矮过第一个、伸出格边第二个这么多字身的，不是字；矮过第三个、离格边不到第二个，又认成 `FLATS` 的，也不是
LOW, HIGH, FINE = 0.2, 0.4, 0.13     # 有字的格里认成「一」的一横：离下边不到 `LOW`，或离上边不到 `HIGH`、又薄过 `FINE`（字身的倍数），是格线残段
SPAN, BOLD = 0.45, 0.1      # 「一」至少这么多字身宽、这么多字身厚
NUM_OK, NUM_EACH, NUM_ONE, NUM_GAIN = 0.72, 0.58, 0.75, 0.05      # 一叠数字整体断开：平均、每块、「一」至少这么像；原来也读得通的，好这么多才换
NUM_MOST, NUM_STEP = 0.6, 0.75      # 一叠里这么多块像数字才试；切点比别处密，隔 `NUM_STEP` × `STEP` 个字身一刀
NUM_SURE, NUM_LOSS = 0.85, 0.1       # 这么像一个数字、「年」「月」的块不再拆；原来读不通的，也不能比原来差过 `NUM_LOSS`
NUM_LONE, NUM_TALL = 0.85, 5.0       # 单独一块至少多高才当两个数字叠着断；「二十五月」一叠最高多少字身
LAY = (0.78, 0.86, 0.03)     # 整格重排：框里的字按墨摊下来不到第一个这么像才试；各字平均已有第二个这么像的不试；重排后要好第三个这么多
LAY_STEP, LAY_WIDE, LAY_TALL, LAY_ROWS = 0.15, (0.35, 1.35), (0.28, 1.35), 4     # 隔这么多字身试一条行界；一行多宽、一个字多高（字身的倍数）；一行最多几个字
LAY_SAY, LAY_EACH = 0.5, 0.01      # 常见的两字连着，加分打这个折；每多一个字扣这么多
TOP = 3              # 每块留几个最像的字
KEEP = 8             # 连的时候每个切点留几种读法

ONE, BARS = norm("一"), norm("川")
DIGITS = {norm(c) for c in "一二三四五六七八九十"}
SCRAP = {ONE, BARS, norm("卜"), norm("丨")}
FLATS = SCRAP | {norm("二"), norm("三")}

UNITS = {norm(c) for c in "一二三四五六七八九"}
TENS, MONTH, FIRST = {norm("十"), norm("廿"), norm("卅")}, {norm("月"), norm("年")}, norm("正")
NUMERAL = UNITS | TENS | MONTH
TAIL_K = 0.2    # 上一横垂下来的零碎，矮过这么多字身
GLUED = frozenset(map(norm, "青旨目日旦育胃肯有"))      # 数后面读成这些的，多半是末一横和「月」粘成一块

Read = list[tuple[str, float]]        # 最像的几个字（异体归一）和像的程度（余弦）


@functools.lru_cache(maxsize=1)
def _load(name: str):
    import torch

    from ...clustering.sim_cnn import SimNet
    d = cv_root() / "models" / name
    sd = torch.load(d / "net.pt", map_location="cpu", weights_only=True)
    net = SimNet()
    net.load_state_dict({k: v for k, v in sd.items() if k != "W"})
    net = quick(net.eval())
    z = np.load(d / "bank.npz")
    chars = np.array(list(str(z["chars"])))
    start = np.flatnonzero(np.concatenate([[True], chars[1:] != chars[:-1]]))
    vec = z["vec"].astype(np.float32)
    vec /= np.linalg.norm(vec, axis=1, keepdims=True)
    return net, vec, start, [str(c) for c in chars[start]]


def _patch(m: np.ndarray, b: Box) -> np.ndarray | None:
    from ...clustering.normalize import normalize_patch
    q = _tight(m, *b)
    if q is None:
        return None
    k = normalize_patch(np.pad(np.where(m[q[1]:q[3], q[0]:q[2]], 0, 255).astype(np.uint8), 3, constant_values=255))
    return None if k is None or k.shape != (64, 64) else (k > 0).astype(np.uint8)


_SEEN: dict[tuple[str, bytes], np.ndarray] = {}      # 认过的字块 → 特征：同一块墨在几步里反复认，占三成多


def _embed(name: str, net, ks: list[np.ndarray]) -> np.ndarray:
    from ...clustering.sim_cnn import embed
    keys = [(name, k.tobytes()) for k in ks]
    new = {q: i for i, q in enumerate(keys) if q not in _SEEN}
    if len(_SEEN) + len(new) > 20000:
        _SEEN.clear()
        new = {q: i for i, q in enumerate(keys)}
    if new:
        _SEEN.update(zip(new, embed(net, [ks[i] for i in new.values()], 64), strict=True))
    return np.stack([_SEEN[q] for q in keys])


def read(name: str, views: list[tuple[np.ndarray, Box]], raw: bool = False) -> list[Read]:
    """`(格图, 框)` 一批 → 每框最像的 `TOP` 个字（异体归一；`raw`：写原来的字形）。空框、认不了的给空表。"""
    out: list[Read] = [[] for _ in views]
    ks = [_patch(m, b) for m, b in views]
    ix = [i for i, k in enumerate(ks) if k is not None]
    if not ix:
        return out
    net, vec, start, chars = _load(name)
    e = _embed(name, net, [ks[i] for i in ix])
    for a in range(0, len(ix), 256):
        s = np.maximum.reduceat(e[a:a + 256] @ vec.T, start, axis=1)
        few = np.argpartition(-s, 8, axis=1)[:, :8]
        for i, row, js in zip(ix[a:a + 256], s, few, strict=True):
            got: dict[str, tuple[str, float]] = {}
            for j in sorted(js, key=lambda j: -row[j]):
                got.setdefault(norm(chars[j]), (chars[j], float(row[j])))
            out[i] = [(c if raw else k, s) for k, (c, s) in got.items()][:TOP]
    return out


def like(name: str, views: list[tuple[np.ndarray, Box]], chars: list[str]) -> np.ndarray:
    """每框像 `chars` 里每个字（异体归一）各多少。认不了的给 0。"""
    ks = [_patch(m, b) for m, b in views]
    ix = [i for i, k in enumerate(ks) if k is not None]
    out = np.zeros((len(views), len(chars)), np.float32)
    if ix:
        net, vec, start, known = _load(name)
        ends = [*start[1:], len(vec)]
        e = _embed(name, net, [ks[i] for i in ix])
        for j, c in enumerate(chars):
            own = [e @ vec[a:b].T for a, b, k in zip(start, ends, known, strict=True) if norm(k) == c]
            if own:
                out[ix, j] = np.concatenate(own, axis=1).max(1)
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


def _stack(boxes: list[Box], i: int, em: float, high: float = STACK) -> list[int]:
    """和第 `i` 框上下叠着的一串，从上到下。"""
    g, more = [i], True
    while more:
        more = False
        x0, y0, x1, y1 = _hull([boxes[k] for k in g])
        for k, q in enumerate(boxes):
            if k in g or min(q[2], x1) - max(q[0], x0) < OVER * min(q[2] - q[0], x1 - x0):
                continue
            if max(q[1] - y1, y0 - q[3]) <= NEXT * em and max(q[3], y1) - min(q[1], y0) <= high * em:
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


def _halves(r: np.ndarray, em: float, b: Box, had: Read, look) -> list[Box]:
    """一叠里高过一个字、又认不出的那一块 `b`，拆成上下两块各像一个字的 → 两个框；拆不成给空。"""
    x0, y0, x1, y1 = b
    was = had[0][1] if had else 0.0
    if was >= PAIR[4] or y1 - y0 <= max(PAIR[0] * (x1 - x0), PAIR[1] * em):
        return []
    q = r[y0:y1, x0:x1]
    cuts = [c for c in _cuts(q, em) if min(c, y1 - y0 - c) >= HALF * (y1 - y0)]
    two = [(u, d) for c in cuts if (u := _tight(q, 0, 0, x1 - x0, c)) and (d := _tight(q, 0, c, x1 - x0, y1 - y0))]
    if not two:
        return []
    got = look(q, [b for t in two for b in t])
    best = max(range(len(two)), key=lambda i: (s := [x[0][1] if x else 0.0 for x in got[2 * i:2 * i + 2]]) and (min(s) >= PAIR[2], sum(s)))
    s = [x[0][1] if x else 0.0 for x in got[2 * best:2 * best + 2]]
    if min(s) < PAIR[2] or sum(s) / 2 <= was + PAIR[3]:
        return []
    return [(a[0] + x0, a[1] + y0, a[2] + x0, a[3] + y0) for a in two[best]]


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
        # 一整块高得像两个字、拆成两块又各像一个字的（「膠東」「來朝」），好一点就换
        two = len(g) == 1 and len(ks) == 2 and y1 - y0 > max(PAIR[0] * (x1 - x0), PAIR[1] * em) and min(got[k][0][1] if got[k] else 0.0 for k in ks) >= PAIR[2] and old[0][0] < PAIR[4]
        if not (ks and v > max(w[0] for w in old) + (PAIR[3] if two else GAIN) and _sound([got[k] for k in ks], len(g), (y1 - y0) / em)):
            for k in g:                                         # 整叠换不成，单看粘成一块的那两个字
                if half := _halves(r, em, (boxes[k][0] - x0, boxes[k][1] - y0, boxes[k][2] - x0, boxes[k][3] - y0), reads[k], look):
                    j = out.index(boxes[k])
                    out[j:j + 1] = [(q[0] + x0, q[1] + y0, q[2] + x0, q[3] + y0) for q in half]
        else:
            gone = {boxes[k] for k in g}
            out = [q for q in out if q not in gone] + [(new[k][0] + x0, new[k][1] + y0, new[k][2] + x0, new[k][3] + y0) for k in ks]
    return out


def _next(state: str, c: str) -> str | None:
    """年月数的读法：几、十、十几、几十、几十几，后面可以跟「月」「年」。"" → d（几）→ t（十）→ u（几）→ m（月）。接不上的给 None。"""
    if c in UNITS:
        return {"": "D" if c == ONE else "d", "t": "u"}.get(state)
    if c in TENS:
        return "t" if state == "" or state == "d" and c == norm("十") else None
    if c in MONTH:
        return "m" if state and state != "m" else None
    return "f" if c == FIRST and state == "" else None


def numbers(m: np.ndarray, em: float, boxes: list[Box], reads: list[Read], look, bot: int | None = None) -> list[Box]:
    """竖着叠紧的年月数（「三十五月」）：笔画上下挨着，一刀一刀看都像别的字。整叠照数的读法断一遍，断得通、又比原来像，就换。
    只有一块的从严：够两个字高才断；末了断出的「一」贴着格子下边 `bot` 的，是格线（「十」和格线连成了「士」）。"""
    out, done = list(boxes), set()
    for i in range(len(boxes)):
        if i in done:
            continue
        g = _stack(boxes, i, em, NUM_TALL)
        done |= set(g)
        state: str | None = ""
        for k in g:
            state = None if state is None or not reads[k] else _next(state, reads[k][0][0])
        like = sum(any(c in NUMERAL for c, _ in reads[k]) for k in g)
        x0, y0, x1, y1 = _hull([boxes[k] for k in g])
        if state and (len(g) == 1 or min(reads[k][0][1] for k in g) >= DIGIT) or like < NUM_MOST * len(g) or y1 - y0 < (NUM_LONE if len(g) == 1 else FLAT) * em:
            continue
        r = m[y0:y1, x0:x1].copy()
        for k, q in enumerate(boxes):
            if k not in g:
                r[max(0, q[1] - y0):max(0, q[3] - y0), max(0, q[0] - x0):max(0, q[2] - x0)] = False
        ink, cuts, seg, new = float(r.sum()), _cuts(r, NUM_STEP * em), {}, []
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
        top = reads[min(g, key=lambda k: boxes[k][1])]
        first = bool(top) and top[0][0] == ONE                    # 头上新拆出一个「一」：多半是格线残段、「月」「年」的头一横，不要
        ways: list[dict[str, tuple[float, tuple]]] = [{"": (0.0, ())}] + [{} for _ in cuts[1:]]
        for (a, b), k in sorted(seg.items(), key=lambda t: t[0][1]):
            w = float(r[new[k][1]:new[k][3], new[k][0]:new[k][2]].sum()) / ink
            for st, (v, way) in ways[a].items():
                for c, s in got[k]:
                    to = _next(st, c) if a or c != ONE or first else None
                    if to and s >= (NUM_ONE if c == ONE else NUM_EACH) and v + w * s > ways[b].get(to, (0.0,))[0]:
                        ways[b][to] = (v + w * s, (*way, k))
        if not ways[-1]:
            continue
        v, ks = max(ways[-1].values())
        old = sum(float(m[boxes[k][1]:boxes[k][3], boxes[k][0]:boxes[k][2]].sum()) / ink * (reads[k][0][1] if reads[k] else 0.0) for k in g)
        # 清清楚楚的一个「年」「月」，不能把头上一横拆出去
        apart = any(reads[k] and reads[k][0][0] in NUMERAL and reads[k][0][1] >= NUM_SURE and sum(boxes[k][1] < (new[j][1] + new[j][3]) / 2 + y0 < boxes[k][3] for j in ks) > 1 for k in g)
        low = len(g) == 1 and new[ks[-1]][3] - new[ks[-1]][1] < SHORT * 2 * em and (m.shape[0] if bot is None else bot) - y1 < LOW * em
        if not apart and not low and v >= NUM_OK and v > old + (NUM_GAIN if state else -NUM_LOSS):
            gone = {boxes[k] for k in g}
            out = [q for q in out if q not in gone] + [(new[k][0] + x0, new[k][1] + y0, new[k][2] + x0, new[k][3] + y0) for k in ks]
    return out


def _untail(low: float, r: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> Box | None:
    """收紧，不算贴着上刀口、矮过 `low` 的零碎：上头那一横两端垂下来的一点，会把底下的「月」撑宽。"""
    q = _tight(r, x0, y0, x1, y1)
    if not q or not y0:
        return q
    n, _, st, _ = cv2.connectedComponentsWithStats(r[y0:y1, x0:x1].astype(np.uint8), connectivity=8)
    keep = [i for i in range(1, n) if st[i, 1] or st[i, 3] > low]
    if not keep or len(keep) == n - 1:
        return q
    x, y, w, h = st[keep, :4].T
    return x0 + int(x.min()), y0 + int(y.min()), x0 + int((x + w).max()), y0 + int((y + h).max())


def _first_stack(bs: list[Box], ks, em: float) -> list[int]:
    """`ks` 里最右边一行最上头那块，和它底下叠着的。"""
    ks = list(ks)
    if not ks:
        return []
    right = max(bs[k][0] + bs[k][2] for k in ks)
    i = min(ks, key=lambda i: (bs[i][0] + bs[i][2] < right - 0.8 * em, bs[i][1]))
    return [ks[k] for k in _stack([bs[k] for k in ks], ks.index(i), em, NUM_TALL)]


def by_count(name: str, em: float, cells: list[tuple], at: list[tuple]) -> dict[int, list[Box]]:
    """年数、月数一格比一格多一：自己认不通的，把几种数各照着断一遍，挑和左右邻格接得上的（`count`）。
    `cells`：`(格图, 框, 读出来的, 上边, 下边)`。换了的才给。"""
    heads, ways = [], []
    for _, bs, rs, _, _ in cells:
        g = _first_stack(bs, range(len(bs)), em)
        got = count.parse([rs[k][0][0] if rs[k] else "" for k in g])
        if g and not got and not any(c in NUMERAL for k in g for c, _ in rs[k][:2]):         # 右边先写国名（「代」「西魏」），数在它左边一行
            x0 = min(bs[k][0] for k in g)
            if left := _first_stack(bs, [k for k in range(len(bs)) if k not in g and bs[k][2] <= x0 + SHORT * em], em):
                g, got = left, count.parse([rs[k][0][0] if rs[k] else "" for k in left])
        sure = got and min(rs[k][0][1] for k in g[:got[2]]) >= count.TRUST and (
            got[2] == len(g) or bool(rs[g[got[2]]]) and rs[g[got[2]]][0][1] >= count.CLEAR and rs[g[got[2]]][0][0] not in NUMERAL | GLUED)
        heads.append((g, got, sure))
        ways.append({got[:2]: float(np.mean([rs[k][0][1] for k in g[:got[2]]]))} if sure else {})
    cuts: dict[int, dict] = {}
    for i in count.doubtful(at, ways, [any(c in NUMERAL for k in g[:2] for c, _ in cells[i][2][k]) for i, (g, *_) in enumerate(heads)]):
        g, got, sure = heads[i]
        if not g:
            continue
        m, bs, rs, top, bot = cells[i]
        x0, _, x1, _ = _hull([bs[k] for k in g])
        far = min(len(g), 4 + count.MORE)
        y0, y1 = max(0, top), bs[g[far]][1] if far < len(g) else bot
        r = m[y0:y1, x0:x1].copy()
        for k, q in enumerate(bs):
            if k not in g:
                r[max(0, q[1] - y0):max(0, q[3] - y0), max(0, q[0] - x0):max(0, q[2] - x0)] = False
        lines = sorted({*_cuts(r, em), *(bs[k][1] - y0 for k in g[1:far])})
        segs = count.segments(r, lines, _tight, SHORT * em, TALL * em)
        sim = like(name, [(r, q) for *_, q in segs], count.ALL)
        cuts[i] = {}
        for n in range(1, far + 1):
            old = float(np.mean([rs[k][0][1] if rs[k] else 0.0 for k in g[:n]]))
            need = max(count.MEAN, old + (count.GAIN if got and got[2] == n and not sure else -count.LOSS))
            rest = [q for k, q in enumerate(bs) if k not in g[:n]]
            after = rs[g[n]] if n < len(g) else None                    # 数断完了，底下那块得是个认得清的别的字
            cost = 0.0 if after is None or after and after[0][1] >= count.CLEAR and after[0][0] not in NUMERAL | GLUED else count.LEFT
            for w, (v, way) in count.fits(r, lines, segs, sim, min(bs[g[n]][1] - y0 if n < len(g) else y1 - y0, len(r)), n).items():      # 斜着叠的，下一块可能比 `r` 还低
                v -= cost
                if w[1]:
                    way = [*way[:-1], _untail(TAIL_K * em, r, *way[-1])]
                if v >= need and v > cuts[i].get(w, (0.0,))[0]:
                    cuts[i][w] = (v, rest + [(a + x0, b + y0, c + x0, d + y0) for a, b, c, d in way])
        ways[i] |= {w: v for w, (v, _) in cuts[i].items()}
    return {i: cuts[i][w][1] for i, w in count.agree(at, ways).items() if w in cuts.get(i, {})}


def beside(m: np.ndarray, em: float, boxes: list[Box], reads: list[Read], look) -> list[Box]:
    """左右两个字挨着、并成了一个框（「子王」）：框太宽、整块认不出，从中间断开两边都清清楚楚是一个字，就分开。"""
    out = []
    for q, r in zip(boxes, reads, strict=True):
        w = q[2] - q[0]
        if w < WIDE * em or (r and r[0][1] >= LO):
            out.append(q)
            continue
        ink, step = m[q[1]:q[3], q[0]:q[2]].sum(0), max(2, round(STEP * em / 2))
        cuts = {a + int(ink[a:a + step].argmin()) for a in range(int(SIDE * em), w - int(SIDE * em), step)}
        pairs = [(_tight(m, q[0], q[1], q[0] + x, q[3]), _tight(m, q[0] + x, q[1], q[2], q[3])) for x in sorted(cuts)]
        pairs = [p for p in pairs if p[0] and p[1]]
        got = look(m, [b for p in pairs for b in p])
        both = [min(a[0][1] if a else 0.0, b[0][1] if b else 0.0) for a, b in zip(got[::2], got[1::2], strict=True)]
        k = int(np.argmax(both)) if both else -1
        out += list(pairs[k]) if both and both[k] >= PLAIN else [q]
    return out


def missed(m: np.ndarray, em: float, boxes: list[Box], look, top: int = 0, bot: int | None = None) -> list[Box]:
    """没框进来的墨里，单独一块清清楚楚是一个字的（「八」「口」），补一个框。认成「卜」「川」的多是格线残段，不补；认成「一」的，
    离格子上下边（`top`、`bot`）够远才补。"""
    bot = m.shape[0] if bot is None else bot
    left = m.copy()
    for x0, y0, x1, y1 in boxes:
        left[y0:y1, x0:x1] = False
    if left.sum() < 30:
        return []
    tries: list[tuple[bool, float, Box]] = []                    # 认成「一」的排最后：「二」的一画不能抢在整个「二」前头
    n, whole = cv2.connectedComponents(m.astype(np.uint8), connectivity=8)
    size, held = np.bincount(whole.ravel(), minlength=n), np.zeros(n, int)
    for x0, y0, x1, y1 in boxes:
        held = np.maximum(held, np.bincount(whole[y0:y1, x0:x1].ravel(), minlength=n))
    loose = held < BARE * size                                  # 哪个框都没框住一半的笔画，整笔都算：大字「八」的笔尖常伸进旁边小字的框，
    loose[0] = False                                            # 「二十三」的「十」上下两头各在别人的框里
    free = loose[whole]
    for ink, r in ((m, 0.0), *((m, r) for r in JOIN), *((left, r) for r in JOIN), *((free, r) for r in JOIN)):      # 整块墨、只看没框住的墨，各按松紧连成块
        near = ink.astype(np.uint8)
        if r:
            near = cv2.dilate(near, np.ones((round(r * em) | 1,) * 2, np.uint8))
        n, lab = cv2.connectedComponents(near, connectivity=8)
        lab = np.where(ink, lab, 0)
        al, un = np.bincount(lab.ravel(), minlength=n), np.bincount(lab[left], minlength=n)
        new = []
        for i in range(1, n):
            if un[i] < max(30, BARE * al[i]):
                continue
            ys, xs = np.nonzero(lab == i)
            q = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
            if q[2] - q[0] >= 2 * (q[3] - q[1]) and len(ys) < 0.9 * size[np.unique(whole[ys, xs])].sum():
                continue                                        # 别的字露在框外的一横
            if 0.35 * em <= max(q[2] - q[0], q[3] - q[1]) <= LARGE * em:
                new.append(q)
        said = look(ink, new)
        two = [b for q, got in zip(new, said, strict=True) for b in beside(ink, em, [q], [got], look) if b != q]      # 漏的是左右挨着的两个字
        tries += [(got[0][0] != ONE, got[0][1], q) for q, got in zip(new + two, said + look(ink, two), strict=True)
                  if got and _worth(q, got, m.shape[1], em, top, bot, alone=not boxes)]
    out: list[Box] = []
    for *_, q in sorted(tries, reverse=True):
        if all(min(q[2], o[2]) <= max(q[0], o[0]) or min(q[3], o[3]) <= max(q[1], o[1]) for o in out):
            out.append(q)
    return out


def _lay_value(m: np.ndarray, ink: float, bs: list[Box], said: dict[Box, Read], pairs: Pairs) -> float:
    """一行字 `bs`（自上而下）的好坏：各字「像的程度 × 墨占整格的份」之和，两字连着常见的加一点，每个字扣一点。"""
    way = [(0.0, "")]
    for b in bs:
        w = float(m[b[1]:b[3], b[0]:b[2]].sum()) / ink
        way = [(max(v + (LAY_SAY * max(0.0, _say(pairs, p, c)) if p else 0.0) for v, p in way) + w * s - LAY_EACH, c) for c, s in said.get(b) or [("", 0.0)]]
    return max(v for v, _ in way)


def _poor(m: np.ndarray, boxes: list[Box], said: dict[Box, Read]) -> bool:
    """这一格切得不像话：框里的字按墨摊下来不够像，各字平均也不高。"""
    had = [said[b][0][1] if said.get(b) else 0.0 for b in boxes]
    return len(boxes) > 1 and sum(had) < LAY[1] * len(had) and sum(s * float(m[b[1]:b[3], b[0]:b[2]].sum()) for s, b in zip(had, boxes, strict=True)) < LAY[0] * float(m.sum())


def lay_out(m: np.ndarray, em: float, boxes: list[Box], said: dict[Box, Read], look, pairs: Pairs) -> list[Box]:
    """一格挤了几行、每行两三个压扁的字，左右上下全粘着的（「六月乙亥淮陽王徙魯」），一块一块换切点理不清，就不管原来的框重排。
    先只排有字认不出的那几行；还是不像话，再整格排。"""
    num = count.parse([said[b][0][0] if said.get(b) else "" for b in sorted(boxes, key=lambda b: b[1])])
    if not _poor(m, boxes, said) or num and num[2] == len(boxes):      # 整格正好念成一个数的不动
        return boxes
    parts: list[list] = []                                       # 有认不出的字的那几行，左右挨着的算一片
    for x0, x1, bad, bs in sorted((min(b[0] for b in r.boxes), max(b[2] for b in r.boxes), any(not said.get(b) or said[b][0][1] < LO for b in r.boxes), r.boxes) for r in arrange(boxes, m.shape[1], em, 0)):
        if parts and (x0 < parts[-1][1] - SIDE * em or bad and parts[-1][2]):      # 横里压着的，拆不开
            parts[-1] = [parts[-1][0], max(x1, parts[-1][1]), bad or parts[-1][2], parts[-1][3] + bs]
        else:
            parts.append([x0, x1, bad, list(bs)])
    out = []
    for x0, x1, bad, bs in parts:
        if not bad or len(parts) == 1:
            out += bs
            continue
        r = m.copy()
        r[:, :max(0, x0 - int(LAY_STEP * em))] = r[:, x1 + int(LAY_STEP * em):] = False
        for q in boxes:
            if q not in bs:
                r[q[1]:q[3], q[0]:q[2]] = False
        out += _lay_part(r, em, bs, said, look, pairs)
    return _lay_part(m, em, out, said, look, pairs) if _poor(m, out, said) else out


def _lay_part(m: np.ndarray, em: float, boxes: list[Box], said: dict[Box, Read], look, pairs: Pairs) -> list[Box]:
    """`lay_out` 的一片（`m` 只留这一片的墨）：从左到右挑行界，每行试均分成 1–4 个字（刀口挪到近旁墨最少处），认一认，挑整片最像的一种。
    字数变少的、好得不多的，原样还回。"""
    ink = float(m.sum())
    prof = m.sum(0)
    on = np.flatnonzero(prof)
    lo, hi, step = int(on[0]), int(on[-1]) + 1, max(2, round(LAY_STEP * em))
    xs = sorted({lo, hi, *((a := max(lo + 1, x - step // 2)) + int(prof[a:min(hi, x + step // 2 + 1)].argmin()) for x in range(lo + step, hi - step // 2, step))})
    lines: dict[tuple[int, int], list[list[Box]]] = {}
    for i, j in ((i, j) for i in range(len(xs)) for j in range(i + 1, len(xs)) if LAY_WIDE[0] * em <= xs[j] - xs[i] <= LAY_WIDE[1] * em):
        q = _tight(m, xs[i], 0, xs[j], m.shape[0])
        if not q:
            continue
        x0, y0, x1, y1 = q
        row = m[y0:y1, x0:x1].sum(1)
        for n in range(1, LAY_ROWS + 1):
            u = (y1 - y0) / n
            if u > LAY_TALL[1] * em or n > 1 and u < LAY_TALL[0] * em:
                continue
            at = [0, *((a := max(1, int((k - 0.22) * u))) + int(row[a:int((k + 0.22) * u) + 1].argmin()) for k in range(1, n)), y1 - y0]
            bs = [_tight(m, x0, y0 + a, x1, y0 + b) for a, b in zip(at[:-1], at[1:], strict=True)]
            if all(bs):
                lines.setdefault((i, j), []).append(bs)
    new = list({b for v in lines.values() for bs in v for b in bs} - said.keys())
    said.update(zip(new, look(m, new), strict=True))
    val = {k: max(((_lay_value(m, ink, bs, said, pairs), bs) for bs in v), key=lambda t: t[0]) for k, v in lines.items()}
    best: list[tuple[float, list[Box]]] = [(0.0, [])]
    for j in range(1, len(xs)):
        best.append(max([best[-1], *((best[i][0] + val[i, j][0], best[i][1] + val[i, j][1]) for i in range(j) if (i, j) in val)], key=lambda t: t[0]))
    was = sum(_lay_value(m, ink, row.boxes, said, pairs) for row in arrange(boxes, m.shape[1], em, 0))
    v, got = best[-1]
    return got if len(got) >= len(boxes) and v > was + LAY[2] else boxes


def _is_rule(b: Box, r: Read, others: list[Box], em: float, top: int, bot: int) -> bool:
    """框住的是格子上下边的格线残段，或者邻格伸进来的一笔：
    - 矮，又伸出格边一截的；
    - 认成「一」，紧挨下边，或紧挨上边又很薄；认成「一」「二」「三」「卜」这些、矮、紧挨格边的。上下近旁还有字的不算（窄格里「十一」的「一」就贴着下边）。"""
    h, up, down = (b[3] - b[1]) / em, (b[1] - top) / em, (bot - b[3]) / em
    if h < STUB[0] and min(up, down) < -STUB[1]:
        return True
    c = r[0][0] if r else ""
    if not (c == ONE and (down < LOW or up < HIGH and h < FINE) or c in FLATS and h < STUB[2] and min(up, down) < STUB[1]):
        return False
    return not any(o != b and min(b[2], o[2]) > max(b[0], o[0]) and max(b[1] - o[3], o[1] - b[3]) < em for o in others)


def _worth(b: Box, r: Read, width: int, em: float, top: int, bot: int, alone: bool) -> bool:
    """漏掉的这一块认成 `r`，该不该补。一个字大小、比第二像的明显更像的，要求低一点。认成「一」的要够宽、够厚，离格子上下边够远，不然多半是格线残段；整格没有别的字
    （`alone`），还得是居中的大字。"""
    c, s = r[0]
    w, h = (b[2] - b[0]) / em, (b[3] - b[1]) / em
    big = abs((b[0] + b[2]) / 2 - width / 2) <= MID * em and max(w, h) >= 1
    if c != ONE:
        lead = s - (r[1][1] if len(r) > 1 else 0)
        lone = ALONE[0] <= min(w, h) and max(w, h) <= ALONE[1] and any(s >= a and lead >= b for a, b in DIM)
        return c not in SCRAP and (lone or s >= (DIGIT if big and c in DIGITS else CLEAR))
    return s >= DIGIT and (big or not alone) and b[2] - b[0] >= max(SPAN * em, 2 * (b[3] - b[1])) and b[3] - b[1] >= max(BOLD * em, 0.1 * (b[2] - b[0])) and b[1] - top >= RIM * em and bot - b[3] >= RIM * em


def _turn(m: np.ndarray, boxes: list[Box]) -> tuple[np.ndarray, list[Box]]:
    """整格转 180 度（史記 14 冊有倒着写的格）。"""
    h, w = m.shape
    return np.ascontiguousarray(m[::-1, ::-1]), [(w - b[2], h - b[3], w - b[0], h - b[1]) for b in boxes]


def is_scrap(boxes: list[Box], reads: list[Read], width: int, em: float, bot: int | None = None) -> bool:
    """空格子里的格线残段被切成了框：全挤在左边或右边，没有一个像字。细长的一竖会认成「卜」「川」，不算像字。
    全压在下边（`bot`）上、认不出或认成一横的也是。"""
    x0, y0, x1, _ = _hull(boxes)
    if bot is not None and y0 >= bot - FLOOR * em and all(not r or r[0][1] < NONE or r[0][0] in SCRAP for r in reads):
        return True
    if x1 > EDGE * em and x0 < width - EDGE * em:
        return False
    return all(not r or r[0][1] < NONE or b[2] - b[0] < THIN * em or r[0][0] == BARS for b, r in zip(boxes, reads, strict=True))


def _mean(rs: list[Read]) -> float:
    return sum(r[0][1] if r else 0.0 for r in rs) / max(1, len(rs))


def recut_cells(name: str, pairs: str, em: float, cells: list[tuple[np.ndarray, list[Box]]], edges: list[tuple[int, int]] | None = None,
                at: list[tuple] | None = None) -> list[list[Box]]:
    """一页各格 `(格图, 切好的框)` → 换过切点的框。`edges`：各格上下边在格图里的行号；`at`：各格 `(…, 第几竖栏, 第几横栏)`，给了就借邻格的数（`by_count`）。"""
    kept: list = []
    first, k, out = read(name, [(m, b) for m, bs in cells for b in bs]), 0, []

    def look(r, bs):
        return read(name, [(r, b) for b in bs])
    for (m, bs), (top, bot) in zip(cells, edges or [(0, m.shape[0]) for m, _ in cells], strict=True):
        rs, k = first[k:k + len(bs)], k + len(bs)
        if bs and (is_scrap(bs, rs, m.shape[1], em, bot) or m.sum() < DUST * em * em):
            out.append([])
            continue
        real = [i for i, (b, r) in enumerate(zip(bs, rs, strict=True)) if not _is_rule(b, r, bs, em, top, bot)]
        bs, rs = [bs[i] for i in real], [rs[i] for i in real]
        turned = bool(rs) and _mean(rs) < LO
        if turned:                                              # 多数认不出：倒过来认认看
            m2, b2 = _turn(m, bs)
            r2 = look(m2, b2)
            if _mean(r2) > _mean(rs) + 0.1:                     # 两字粘成一块的，正着拆开就认得出：正倒都拆了再比
                up, down = (_mean(look(q, recut(q, em, b, r, look, load_pairs(pairs)))) for q, b, r in ((m, bs, rs), (m2, b2, r2)))
                turned = down > up
            else:
                turned = False
            if turned:
                m, bs, rs, top, bot = m2, b2, r2, m.shape[0] - bot, m.shape[0] - top
        got = recut(m, em, bs, rs, look, load_pairs(pairs))
        said = dict(zip(bs, rs, strict=True))
        fresh = [b for b in got if b not in said]
        said.update(zip(fresh, look(m, fresh), strict=True))
        got = beside(m, em, got, [said[b] for b in got], look)
        fresh = [b for b in got if b not in said]
        said.update(zip(fresh, look(m, fresh), strict=True))
        got = numbers(m, em, got, [said[b] for b in got], look, bot)
        got += missed(m, em, got, look, top, bot)
        fresh = [b for b in got if b not in said]
        said.update(zip(fresh, look(m, fresh), strict=True))
        got = lay_out(m, em, got, said, look, load_pairs(pairs))
        kept.append((len(out), m, got, top, bot, turned, said))
        out.append(_turn(m, got)[1] if turned else got)
    if at:
        new = [(m, b, said) for _, m, got, *_, said in kept for b in got if b not in said]
        for (_, b, said), r in zip(new, read(name, [(m, b) for m, b, _ in new]), strict=True):
            said[b] = r
        cells = [(m, got, [said[b] for b in got], top, bot) for _, m, got, top, bot, _, said in kept]
        for j, got in by_count(name, em, cells, [at[i] for i, *_ in kept]).items():
            i, m, *_, turned, _ = kept[j]
            out[i] = _turn(m, got)[1] if turned else got
    return out
