"""笔画归属：上下两字之间那块与字身隔白的横画、点（「一二三户音高畫」的头、「旦皿」的底）归上字还是归下字。

**为什么几何判不了**：「二」两横之间的白，常比「二」与上下字之间的白还宽；等距先验、白缝宽窄、离谁近都会把顶横划给上一格，
两格各成一个「像字又不是那个字」的块，也没有一道检查会报。能分开的只有「归过去以后两边还是不是字」。

**做法**（格数不变，只挪界线）：
1. 每格的墨按连通块拆成「截」、行上叠着的并作一截（`strokes`）——一截是这一步的最小单位，不切断、不删除，总有且只有一格要它；
2. 只有「一横」「一点一横」（亠）能换主（`bar_shape`、`_cuts`），且只能换到紧挨着的那格：草头、竹头、宀、句读圈点归过去以后
   认字照样给高分（「自｜箠」→「息｜垂」），四书评测里改坏的多是它们，所以按形状先挡住；
3. 上下两格各拼成候选字认一遍，首位概率的对数当「像字分」（`read` 由调用方注入，本模块不依赖第三步）；
4. 在格数不变的前提下取总分最高的分法（`reassign`）。改动一格扣 `MOVE_COST`，扣完不比现状高就不动。

`seam_line` 把归属图变成逐 x 的折线（整字列用）；夹注行只能写直线格界，`straight_lines` 找切错墨最少的 y，仍切掉一块笔画的列不该出备选。

「旦｜二」与「一百｜三」这类两边都成字的，像字分也可能分不清，所以本模块**只出备选，不改主切法**；挑哪份由第四步按整理本裁
（`steps/seed_admit_altcut._model_col_wins`），没有整理本的列不换。出表在 `ops/stroke_moves_gen.py`，管线自动跑。

`page_frame_offsets`／`resolve_frame_bands` 是另一件事：同页几列在同一位置都有的满宽薄横是版框线，给收框（`steps/cell_shrink_frame`）认框线残段用。

常量都按格距的倍数写，不写死像素。纯函数、没有开关。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Sequence

import numpy as np
from scipy import ndimage

SAME_ROW = 0.5       # 两块墨行上叠过矮的那块这么多，算同一截（「心」的点、「三」一横断成的两段）
MIN_AREA = 0.005     # 截的墨不到这么多 × 格距² 是墨点，并进同格相邻的截，不单独挪（格距 110px 时约 60px）
MAX_H = 1.35         # 候选字高不过这么多格距（现行那份不受限）
MAX_BARS = 2         # 一条界线至多挪过这么多道横（「二」整个划错）
BAR_W = 0.3          # 横至少这么宽、
BAR_H = 0.45         # 连点带横至多这么高（格距倍数，下同）
BAR_FILL = 0.85      # 左右断开的不到 15%；下沿也至少这么大比例落在一条直线上
BAR_WAVE = 0.05      # 下沿离那条直线不过这么多
BAR_SLOPE = 0.35     # 直线的斜率上限
BAR_THICK = 0.17     # 厚过这么多的地方算「鼓出来」
KNOB = (0.3, 0.25)   # 横的右端顿笔：至多占横宽、高这么多，不算鼓出来
DOT_W = 0.5          # 鼓出来的那处至多占横宽的这么多（亠 的点）
DOT_MAX = (0.3, 0.35, 0.03)   # 与横断开的点：宽、高、墨量（× 格距²）都不到这些
P_FLOOR = 1e-3       # 像字分的下限：再不像也只记到这里，免得一格的糊字压过全段
MOVE_COST = 0.5      # 候选字与现行不同，每格扣这么多（自然对数）
P_FLOOR_REF = 1e-4   # 知道该是什么字时，「像那个字」的概率下限（那个字常排在首位之后，留低一档才看得出涨跌）
REF_OK_P = 0.3       # 换过以后，每一格像该有的字的概率都到这么多、且都比原来高，才算「整理本支持这么换」（`by_ref`）
REF_GAIN = 0.25      # 至少有一格的概率涨这么多；两格都只涨一点，多半是把捺脚这类笔画挪错了（三国志 06:126:8「遷轉」，涨 0.16、0.21）
REF_ONE_OLD, REF_ONE_NEW = 0.5, 0.6     # 只有一侧有整理本字可比时，那一侧要从不像变成很像（2026-12-25 用户标注 128 张定的，见 doc/2-切字/笔画归属.md）
BAR_COUNT = {"一": 1, "二": 2, "三": 3}
BAR_WORDS = frozenset(BAR_COUNT)
#: 该是「一二三」的格不看认字模型，直接数横（`bar_count`）：数对了、数错了各记这个概率（同「像该有的字」的概率放在一起比）
COUNT_P = (0.95, 0.01)
BAR_W_123 = 0.18     # 「一二三」的格和它上下邻格里，横放宽到这么宽就算（「三」的顶横常只有 0.2 格距；别的字仍用 `BAR_W`）
FRAME_W, FRAME_FLAT = 0.85, 0.11    # 段首、段尾那一截这么宽（占格距、行宽中小的那个）又这么平（高／宽）是没抹净的版框线，不是字的横（字的横略斜，高／宽实测 0.13 以上）
REF_COST = 0.15      # 知道该是什么字时改动一格扣的：两边都像该有的字这一条本身就严，不用扣 MOVE_COST 那么多

FRAME_MIN_COLS = 3      # 页级跨列内框带共识最少列数（少于此数不形成共识，防止单/双列真顶横误当版框）
FRAME_MIN_FRAC = 0.50   # 页级共识最低列占比（至少 max(FRAME_MIN_COLS, ceil(FRAME_MIN_FRAC * n)) 列）
FRAME_ROW_COV = 0.78    # 单列一行墨占文字带宽达到此值视为候选框线行（实测 colend 版框行中位覆盖 0.96，字横通常 ≤0.75）
FRAME_SPAN_MIN = 0.85   # 候选框线横段横向外接跨度至少占文字带宽此比例（实测 colend 版框中位跨度 0.997）
FRAME_MAX_BAR_H = 0.25  # 单条版框线厚度上限（× 格距，无 period 时 28px）
FRAME_PROBE = 0.80      # 列端探测深度（× 格距，无 period 时 90px；不超过列高 1/4）
FRAME_Y_TOL = 6.0       # 跨列共识 y 对齐容差（px）
FRAME_BAND_PAD = 3.0    # 共识版框带上下外扩容差（px）
FRAME_EDGE_SNAP = 0.25  # 距列端不超过此（× 格距）的共识框带，外沿贴齐列端 0 / H（盖住双框外侧残渣）
FRAME_DOUBLE_GAP = 0.35 # 同端两条共识框带间距不超过此（× 格距）时合并为完整双框带

#: 认字：候选字布尔图列表 → 每个的（首位字，概率）
Read = Callable[[list[np.ndarray]], Sequence[tuple[str, float]]]
#: 像不像：（候选字布尔图列表，要问的字）→ 每个图的 {字: 概率}
Like = Callable[[list[np.ndarray], list[str]], Sequence[dict[str, float]]]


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


def _lone_bar(small: np.ndarray, big: tuple[int, int], y0: int, y1: int, period: float) -> bool:
    """`small`（行 [y0, y1)）是不是压在高块 `big`（行起止）下沿或上沿的一道独立横：「人｜三」的「三」顶横伸进了「人」两脚之间。"""
    if big[1] - big[0] < 0.35 * period or bar_shape(small, period, BAR_W_123) != "bar":
        return False
    c = (y0 + y1) / 2
    return c > big[0] + 0.75 * (big[1] - big[0]) or c < big[0] + 0.25 * (big[1] - big[0])


def strokes(owner: np.ndarray, n: int, period: float, loose: frozenset[int] | set[int] = frozenset()) -> list[Stroke]:
    """归属图（墨像素＝格下标 0..n-1，其余 <0）→ 各格的截，按格、自上而下。墨点并进同格相邻的截。

    先按连通块分，行上叠着的（叠过矮的那块的 `SAME_ROW`）并成一截：上字的捺脚比下字的头低几行时，行上没有白缝，
    按白行切会把两个字的笔画连成一截。

    `loose`：挨着「一二三」的格。这些格里压在高块上下沿的独立横（`_lone_bar`）不并，单独算一截。"""
    small = MIN_AREA * period * period
    out: list[Stroke] = []
    for i in range(n):
        mine = owner == i
        lab, _ = ndimage.label(mine, np.ones((3, 3), int))
        rows = sorted((sl[0].start, sl[0].stop, [k]) for k, sl in enumerate(ndimage.find_objects(lab), 1))
        lone: set[int] = set()
        if i in loose and len(rows) > 1:
            for a, ra in enumerate(rows):
                part = lab[ra[0]:ra[1]] == ra[2][0]
                over = [rb for b, rb in enumerate(rows) if b != a and min(ra[1], rb[1]) - max(ra[0], rb[0]) >= SAME_ROW * (ra[1] - ra[0])]
                if over and all(_lone_bar(part, rb[:2], ra[0], ra[1], period) for rb in over):
                    lone.add(ra[2][0])
        merged = True
        while merged:                                  # 并到没有可并的为止
            merged = False
            for a in range(len(rows)):
                for b in range(a + 1, len(rows)):
                    ra, rb = rows[a], rows[b]
                    if lone & {ra[2][0], rb[2][0]}:
                        continue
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


def bar_shape(mask, period, min_w=BAR_W):
    """一截是不是「一横」或「一点一横」（亠）→ "bar"／"dot_bar"／None。
    看各 x 的墨的下沿：横的下沿是一条（可斜的）直线，左右不断；往上最多鼓出一处、窄的（点）。
    草头、竹头鼓出两处，宀、八、灬的下沿不直或中间断开，都不算。"""
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return None
    m = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = m.shape
    on = m.any(axis=0)
    if w < min_w * period or h > BAR_H * period or on.mean() < BAR_FILL:
        return None
    x = np.nonzero(on)[0]
    low = h - 1 - m[::-1, x].argmax(axis=0)
    keep = np.ones(len(x), bool)
    for _ in range(3):                                   # 去掉笔端的顿笔再拟合
        k, b = np.polyfit(x[keep], low[keep], 1)
        off = np.abs(low - (k * x + b))
        keep = off <= max(BAR_WAVE * period, 2)
        if keep.sum() < 2:
            return None
    if keep.mean() < BAR_FILL or abs(k) > BAR_SLOPE:
        return None
    rise = low - m[:, x].argmax(axis=0)
    tall = rise > BAR_THICK * period
    edge = np.flatnonzero(np.diff(np.concatenate([[0], tall.astype(int), [0]])))
    humps = [(a, b) for a, b in zip(edge[::2], edge[1::2]) if b - a > 0.03 * period
             and not (b == len(x) and b - a <= KNOB[0] * w and rise[a:b].max() <= KNOB[1] * period)]
    if not humps:
        return "bar"
    return "dot_bar" if len(humps) == 1 and humps[0][1] - humps[0][0] <= DOT_W * w else None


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
    """改动后的分法。`owner` 是新的归属图（没成截的零星墨行照旧）；`moved` 是挪了的界线（i＝第 i、i+1 格之间）；
    `changed` 是墨变了的格 [(下标, 原来认作, 现在认作)]，认作＝(字, 概率)；`gain` 是扣完改动代价后净赢的分。"""
    owner: np.ndarray
    moved: list[int]
    changed: list[tuple[int, tuple[str, float], tuple[str, float]]]
    gain: float
    fits: dict[int, tuple[float, float]] = field(default_factory=dict)      # 按「像不像该有的字」比的格 → 那个字的概率（原来, 现在）


def ref_supports(changed, moved, fits: dict, words: dict | None = None) -> bool:
    """整理本支不支持这么换。`changed` 墨变了的格，`moved` 挪过的格界（i＝第 i、i+1 格之间），`fits` 按该有的字比过的格 → 概率（原来, 现在），
    `words` 格 → 该有的字。

    - 知道该是什么字的格，都要更像那个字、且到 `REF_OK_P`。只要有一格没更像就不算：「闕三」的顶横划给「闕」，「三」成了整理本的「二」，
      涨得很多，「闕」却没有更像（那是压着下版框的「二」）。
    - 其中至少一格要涨 `REF_GAIN`。
    - 有的格没有整理本字可比（对不上位、异体太远）时，挪过的每一条格界都要有一侧「原来不像（< `REF_ONE_OLD`）、现在很像（≥ `REF_ONE_NEW`）」。
      一二三不能单独作证：多一横少一横总能凑成另一个。"""
    known = {i: fits[i] for i in changed if i in fits}
    if not known or any(new <= old or new < REF_OK_P for old, new in known.values()):
        return False
    if max(new - old for old, new in known.values()) < REF_GAIN:
        return False
    if len(known) == len(set(changed)):
        return True
    strong = {i for i, (old, new) in known.items() if old < REF_ONE_OLD and new >= REF_ONE_NEW and (words or {}).get(i) not in BAR_WORDS}
    return all({i, i + 1} & strong for i in moved)


def by_ref(mv: Move, words: dict | None = None) -> bool:
    return ref_supports([i for i, _a, _b in mv.changed], mv.moved, mv.fits, words)


def _is_dot(s: Stroke, period: float) -> bool:
    m = _tight(s.mask)
    return m.shape[1] < DOT_MAX[0] * period and m.shape[0] < DOT_MAX[1] * period and s.area < DOT_MAX[2] * period * period


def _cuts(ss: list[Stroke], shapes: list[str | None], old: list[int], i: int, period: float) -> set[int]:
    """第 i 条界线（第 i-1、i 格之间，现行在 `old[i]` 截之前）还可以落在哪几截之前：往下、往上各挪过至多 `MAX_BARS` 道横，
    带点的横（连着的亠，或断开的点＋横）挪过就停。两边都至少留一截。"""
    here, lo, hi = old[i], old[i - 1], old[i + 1]
    out, k = {here}, here
    while k < hi - 1 and k - here < MAX_BARS and shapes[k]:
        k += 1
        out.add(k)
        if shapes[k - 1] == "dot_bar":
            break
    if here < hi - 2 and shapes[here + 1] == "bar" and _is_dot(ss[here], period):
        out.add(here + 2)
    k = here
    while k > lo + 1 and here - k < MAX_BARS and shapes[k - 1]:
        k -= 1
        out.add(k)
        if shapes[k] == "dot_bar":
            break
        if k > lo + 1 and _is_dot(ss[k - 1], period):
            out.add(k - 1)
            break
    return out


def _frame_line(ss: list[Stroke], j: int, width: float) -> bool:
    """第 j 截是不是没抹净的版框线：在段首或段尾，又宽（`width` 的 `FRAME_W`）又平，而且本格不止它一截。"""
    if j not in (0, len(ss) - 1) or sum(s.cell == ss[j].cell for s in ss) < 2:
        return False
    w = np.ptp(np.flatnonzero(ss[j].mask.any(axis=0))) + 1
    return bool(w >= FRAME_W * width and ss[j].y1 - ss[j].y0 <= FRAME_FLAT * w)


def bar_words(want: Sequence[set[str]] | None) -> dict[int, int]:
    """各格该有的字 → {格下标: 该有几道横}，只收「一二三」（异体「弌弍」之类不影响：看的是本字）。"""
    return {i: BAR_COUNT[next(iter(w & BAR_WORDS))] for i, w in enumerate(want or []) if len(w & BAR_WORDS) == 1}


def bar_count(parts: Sequence[Stroke], shapes: Sequence[str | None], frame: Sequence[bool]) -> int | None:
    """几截里有几道横；版框线不数。夹着别的笔画（点横、竖、字身）→ None。"""
    n = 0
    for s, shape, fr in zip(parts, shapes, frame):
        if fr:
            continue
        if shape != "bar":
            return None
        n += 1
    return n


def reassign(owner: np.ndarray, n: int, period: float, read: Read, want: Sequence[set[str]] | None = None,
             like: Like | None = None, width: float | None = None) -> Move | None:
    """一段连着的 n 格重新分截（只挪横，见 `_cuts`）。没有更好的分法返回 None。

    `want`：各格按整理本该是什么字（连同它的异体；不知道的给空集），配 `like` 用。知道的格不看「像不像某个字」，改看「像不像该有的那个字」：
    「二」少一横仍是个像样的「一」，只有这样才分得出对错。该有的字在哪种分法下都认不出来的格，仍按首位概率算。

    该是「一二三」的格连「像不像」也不看，直接数横（`bar_count`）：几道横就是几，不受笔画淡、字形扁、列端留着版框线（`_frame_line`，`width`＝这一段的行宽，夹注是半行宽）的影响。"""
    bars = bar_words(want)
    near = {j for i in bars for j in (i - 1, i, i + 1)}
    ss = strokes(owner, n, period, near)
    first = [next((j for j, s in enumerate(ss) if s.cell == i), None) for i in range(n)]
    if n < 2 or None in first or len(ss) == n:      # 有格没墨，或每格都只有一截：没有可挪的
        return None
    old = [*first, len(ss)]
    frame = [_frame_line(ss, j, min(period, width or period)) for j in range(len(ss))]
    shapes = [None if fr else bar_shape(s.mask, period, BAR_W_123 if s.cell in near else BAR_W) for s, fr in zip(ss, frame)]
    cuts = [{0}, *(_cuts(ss, shapes, old, i, period) for i in range(1, n)), {len(ss)}]
    if all(len(c) == 1 for c in cuts):
        return None
    now = set(zip(old, old[1:]))
    spans = sorted(now | {(a, b) for i in range(n) for a in cuts[i] for b in cuts[i + 1]
                          if a < b and ss[b - 1].y1 - ss[a].y0 <= MAX_H * period})
    glyphs = [glyph(ss[a:b]) for a, b in spans]
    seen = dict(zip(spans, read(glyphs)))
    was = list(zip(old, old[1:]))
    score = {(i, k): _score(p) - (0.0 if k == was[i] else MOVE_COST) for i in range(n) for k, (_ch, p) in seen.items()}
    known: dict[int, dict] = {}
    if want is not None and like is not None and any(want):
        probs = like(glyphs, sorted(set().union(*want)))
        for i, w in enumerate(want):
            fit = {k: max((d.get(c, 0.0) for c in w), default=0.0) for k, d in zip(spans, probs) if k[0] in cuts[i] and k[1] in cuts[i + 1]}
            if i in bars:
                count = {(a, b): bar_count(ss[a:b], shapes[a:b], frame[a:b]) for a, b in fit}
                if bars[i] in count.values():            # 怎么分都凑不出这个数（横丢在别处）：仍看认字模型；夹着别的墨、数不清的那种分法也看模型
                    fit = {k: fit[k] if c is None else COUNT_P[c != bars[i]] for k, c in count.items()}
            if max(fit.values(), default=0.0) > P_FLOOR_REF:
                known[i] = fit
                score.update({(i, k): math.log(max(p, P_FLOOR_REF)) - (0.0 if k == was[i] else REF_COST) for k, p in fit.items()})
    best: dict[int, tuple[float, list[int]]] = {0: (0.0, [0])}
    for i in range(1, n + 1):
        step: dict[int, tuple[float, list[int]]] = {}
        for a, (v, path) in best.items():
            for b in cuts[i]:
                if (a, b) in seen and (b not in step or v + score[i - 1, (a, b)] > step[b][0]):
                    step[b] = (v + score[i - 1, (a, b)], [*path, b])
        best = step
    total, path = best[len(ss)]                     # 现行分法总在候选里，一定走得到
    gain = total - sum(score[i, k] for i, k in enumerate(was))
    if path == old or gain <= 0:
        return None
    new = list(zip(path, path[1:]))
    out = owner.copy()
    for i, (a, b) in enumerate(new):
        for s in ss[a:b]:
            out[s.y0:s.y1][s.mask] = i
    moved = [i for i, b in enumerate(path[1:-1]) if b != old[i + 1]]
    return Move(out, moved, [(i, seen[o], seen[k]) for i, (o, k) in enumerate(zip(was, new)) if o != k],
                round(gain, 2), {i: (fit[was[i]], fit[new[i]]) for i, fit in known.items()})


def straight_lines(owner: np.ndarray, n: int) -> list[tuple[float, int]]:
    """归属图 → 相邻两格之间切错墨最少的直线格界：[(y, 切到对面的墨像素数)]，一样少的取中间那条。"""
    rows = np.stack([(owner == i).sum(axis=1) for i in range(n)])
    out = []
    for up, down in zip(rows, rows[1:]):
        # 界线在第 y 行之前：上格 y 行起的墨、下格 y 行前的墨都切错
        wrong = np.concatenate([np.cumsum(up[::-1])[::-1], [0]]) + np.concatenate([[0], np.cumsum(down)])
        at = np.flatnonzero(wrong == wrong.min())
        out.append((float(at[0] + at[-1]) / 2, int(wrong.min())))
    return out


def seam_line(owner: np.ndarray, i: int, x0: int, x1: int, y: float) -> tuple[list[int], int]:
    """第 i、i+1 格之间的折线：x0..x1 每个 x 取切错墨最少的行，一样少的取离直线 `y` 最近的。返回 (逐 x 的 y, 切到对面的墨像素数)。
    折线行号的意思同 `CellRec.seam_*`：该行起归下格。"""
    up, down = owner[:, x0:x1] == i, owner[:, x0:x1] == i + 1
    pad = np.zeros((1, x1 - x0), int)
    wrong = (np.concatenate([np.cumsum(up[::-1], axis=0)[::-1], pad])
             + np.concatenate([pad, np.cumsum(down, axis=0)]))
    least = wrong.min(axis=0)
    off = np.abs(np.arange(len(wrong)) - round(y))[:, None]
    at = np.where(wrong == least, off, len(wrong) + 1).argmin(axis=0)
    return [int(v) for v in at], int(least.sum())


def _as_ink(img: np.ndarray, ink_threshold: int = 128) -> np.ndarray:
    """灰度图或布尔图 → 二值墨掩码（True＝有墨）。"""
    if img.dtype == bool:
        return img
    g = img if img.ndim == 2 else img[..., 0]
    return g < ink_threshold


def _end_bar_segments(sub_ink: np.ndarray, row_cov: float, max_h: int) -> list[tuple[int, int, float]]:
    """单列一端探测区（[0..depth) × 文字带宽）内的候选满宽薄横段：[(r0, r1, cy), ...]。"""
    depth, cw = sub_ink.shape
    if depth <= 0 or cw < 4:
        return []
    on = sub_ink.mean(axis=1) >= row_cov
    edge = np.flatnonzero(np.diff(np.concatenate([[0], on.astype(int), [0]])))
    out: list[tuple[int, int, float]] = []
    for r0, r1 in zip(edge[::2], edge[1::2]):
        r0_i, r1_i = int(r0), int(r1)
        h = r1_i - r0_i
        if h <= 0 or h > max_h:
            continue
        cols_on = np.flatnonzero(sub_ink[r0_i:r1_i].any(axis=0))
        if not len(cols_on):
            continue
        span = int(cols_on[-1] - cols_on[0] + 1)
        if span < FRAME_SPAN_MIN * cw:
            continue
        out.append((r0_i, r1_i, 0.5 * (r0_i + r1_i)))
    return out


def _consensus_end_bands(
    segs: list[tuple[float, int, int, int]],
    need: int,
    y_tol: float,
    pad: float,
    edge_snap: float,
    double_gap: float,
) -> list[tuple[float, float]]:
    """同端跨列候选横段 [(cy, r0, r1, col_idx), ...] → 达到跨列共识票数 `need` 的版框带 [(d0, d1), ...]。"""
    if not segs:
        return []
    segs = sorted(segs, key=lambda t: t[0])
    clusters: list[list[tuple[float, int, int, int]]] = []
    for seg in segs:
        if clusters:
            med = float(np.median([s[0] for s in clusters[-1]]))
            if abs(seg[0] - med) <= y_tol:
                clusters[-1].append(seg)
                continue
        clusters.append([seg])

    bands: list[tuple[float, float]] = []
    for cl in clusters:
        if len({s[3] for s in cl}) < need:
            continue
        lo = max(0.0, float(min(s[1] for s in cl)) - pad)
        hi = float(max(s[2] for s in cl)) + pad
        bands.append((lo, hi))
    if not bands:
        return []
    bands.sort()
    merged: list[tuple[float, float]] = [bands[0]]
    for lo, hi in bands[1:]:
        if lo - merged[-1][1] <= double_gap:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    if merged[0][0] <= edge_snap:
        merged[0] = (0.0, merged[0][1])
    return merged


def page_frame_offsets(
    col_imgs: Sequence[np.ndarray],
    period: float | None = None,
    content_xs: Sequence[tuple[float, float] | None] | None = None,
    *,
    ink_threshold: int = 128,
    min_cols: int = FRAME_MIN_COLS,
    min_frac: float = FRAME_MIN_FRAC,
    row_cov: float = FRAME_ROW_COV,
    y_tol: float = FRAME_Y_TOL,
    pad: float = FRAME_BAND_PAD,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """同页多列（≥ `min_cols` 列）跨列共识版框带，返回 `(top_bands, bottom_offsets)`。

    - `top_bands`：距顶端偏移 [(y0, y1), ...]；
    - `bottom_offsets`：距底端偏移 [(d0, d1), ...]（d=0 为列底，向上增大）；配合 `resolve_frame_bands` 映射到任意列高。
    少于 `min_cols` 列不形成共识，返回 `([], [])`（避免单/双列真顶底横被误当版框）。"""
    n = len(col_imgs)
    if n < min_cols:
        return [], []
    need = max(min_cols, int(math.ceil(min_frac * n)))
    max_h = max(12, int(round(FRAME_MAX_BAR_H * period))) if period else 28
    edge_snap = FRAME_EDGE_SNAP * period if period else 25.0
    double_gap = FRAME_DOUBLE_GAP * period if period else 35.0
    top_segs: list[tuple[float, int, int, int]] = []
    bot_segs: list[tuple[float, int, int, int]] = []

    for idx, im in enumerate(col_imgs):
        ink = _as_ink(im, ink_threshold)
        if ink.ndim != 2:
            continue
        H, W = ink.shape
        if H < 8 or W < 4:
            continue
        cx = content_xs[idx] if content_xs is not None and idx < len(content_xs) else None
        lo = max(0, int(math.floor(cx[0]))) if cx is not None else 0
        hi = min(W, int(math.ceil(cx[1]))) if cx is not None else W
        if hi - lo < 4:
            continue
        depth = min(H // 4, int(round(FRAME_PROBE * period)) if period else 90)
        for r0, r1, cy in _end_bar_segments(ink[:depth, lo:hi], row_cov, max_h):
            top_segs.append((cy, r0, r1, idx))
        for d0, d1, dcy in _end_bar_segments(ink[H - depth:H, lo:hi][::-1], row_cov, max_h):
            bot_segs.append((dcy, d0, d1, idx))

    top_bands = _consensus_end_bands(top_segs, need, y_tol, pad, edge_snap, double_gap)
    bot_offsets = _consensus_end_bands(bot_segs, need, y_tol, pad, edge_snap, double_gap)
    return top_bands, bot_offsets


def resolve_frame_bands(
    top_bands: Sequence[tuple[float, float]],
    bottom_offsets: Sequence[tuple[float, float]],
    col_h: int,
) -> list[tuple[float, float]]:
    """将 `page_frame_offsets` 的顶/底偏移带映射到具体列高 `col_h` 的列图 y 坐标带 `[(y0, y1), ...]`。"""
    bands: list[tuple[float, float]] = [
        (max(0.0, float(a)), min(float(col_h), float(b))) for a, b in top_bands if b > a
    ]
    for d0, d1 in bottom_offsets:
        if d1 > d0:
            bands.append((max(0.0, float(col_h) - float(d1)), min(float(col_h), float(col_h) - float(d0))))
    if not bands:
        return []
    bands.sort()
    merged: list[tuple[float, float]] = [bands[0]]
    for a, b in bands[1:]:
        if a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged
