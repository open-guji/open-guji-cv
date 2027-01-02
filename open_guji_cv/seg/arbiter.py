"""统一裁判：同一列的几套格网，用一把尺子打分（2026-12-31，CV2；设计见 `doc/design/切分结构评估-2026-12-31.md`）。

只看列图的墨和格的上下沿，量每套格网的毛病，加权成一个代价，越小越好。**没有「某种列怎么办」的分支**——
要治一类新的错，是补一种候选或补一项量，不是在选完之后加改判。

一列里两套各有好坏的，按段拼一套出来一起比（`stitch`）。2027-01-01 起缺省开；`GUJI_ROW_TRACE` 记影子（见 `steps/row_segment._ColumnCut._arbitrate`）（关着时不改产物）。"""
from __future__ import annotations

import numpy as np

#: 判据或权重一改就加一（影子记录里带着，对不上的记录别混着比）
ARBITER_REV = 8

#: 各项毛病的权重（手定，2027-01-01：看三史金标 120 页后定下）。切穿按深浅算（0–0.5 个字高），其余按格数算。
WEIGHTS = {"split": 6.0, "merge": 2.0, "empty": 1.0, "dev": 3.0, "short": 1.0, "tall": 1.5, "lost": 2.0, "miss": 0.5, "count": 3.0, "notes": 1.0}

#: 除现行选的外，粗分最好的几套才带折线与判官重切再比（重切要跑字主网，贵）
FINALISTS = 2
GOOD_ENOUGH = 1.0     # 现行选的代价不到这么多：不用再比
MARGIN = 1.0          # 至少便宜这么多才换：差一点点的多半只是格线挪了挪，换了下游要重算、人裁要解绑（漢書 02:47:2、26:97:4 白挪）
STAIN_K = 6           # 大印下的列：去印泥用的开运算核（像素，同史記题署列的 `roster_seal_despeckle`）
FLAG = "arbiter"
#: 字间判官（`impl/keben/boundary_net`）：正文字｜正文字的线由它看上下两格的图说「是不是两字之间」。墨的连通块分不出
#: 「撇捺伸过线」（曲线缝救得回）和「线落在字中间」（救不回）：漢書 13:53:7 前者 0.5、后者「讓」0.44，判官分 0.8 对 0.00。
#: 网是文淵閣写本上训的，各书共用、不按版式换：殿本總目（刻本）40 页上用它换掉的列都对，不用判官、只看连通块反而把「二」切成两格（第八节）。
JUDGE_NET = "boundary_net_wyg_v2"
JUDGE_OK = 0.5        # 判官分到这里就算线没毛病；低于它，差多少记多少（0–0.5，同 `cut_at` 的尺度）
JOINT_TOL = 0.06      # 两套格网同一条格线相差不到这么多（倍 period）：接头，两边可以各取一套
STITCH_GAIN = 0.05    # 换一段至少便宜这么多

CC_MIN, CC_MAX = 0.12, 1.6        # 参与量的连通块高（倍 period）：更矮是碎点，更高是界行
SPLIT_MIN, SPLIT_FULL = 0.06, 0.3 # 一个连通块被线分出去的墨（占它自己）：不到前者算擦边；到了后者算劈成两半
SPLIT_MAX_H = 1.2                 # 更高的连通块是上下两字粘连，线从中间过是对的
MERGE_H, MERGE_PART = 1.25, 0.4   # 一格墨高过前者、且中间白缝两侧都高过后者：挤着两个字
EMPTY_INK = 0.012                 # 字格里的墨不到这么多（倍 period²）：空字格
DEV_TOL, SHORT_H, TALL_H = 0.15, 0.55, 1.45
HALF_LOST = 0.25           # 夹注空着的那半格里，墨块长宽都过这么多格高：是字
FLAT_H, FLAT_W = 0.3, 0.45        # 格里的墨不到这么高、却横跨这么宽：「一」
BAR_W, BAR_H, BAR_FILL = 0.98, 0.5, 0.6   # 横贯全列、不高、几乎涂满的连通块：版框横线（三國志 05:81:5 被当成末字）
LOST_H, LOST_INK = 0.3, 0.02      # 格外的连通块高过前者、墨多过后者：丢了字


class Ink:
    """一列的墨：只算一次，各候选共用。"""

    def __init__(self, img: np.ndarray, period: float, ink_threshold: int = 128, judge=None) -> None:
        import cv2
        self.judge, self._p = judge, {}                       # judge(ys) → 每条线是两字之间的概率；None＝只看连通块
        g = img if img.ndim == 2 else img.mean(axis=2)
        w = g.shape[1]
        self.period = float(period)
        self.ink = g[:, int(w * 0.1):int(w * 0.9)] < ink_threshold
        _n, lab, st, _c = cv2.connectedComponentsWithStats(self.ink.astype(np.uint8), connectivity=8)
        bars = [i for i, s in enumerate(st) if i and s[2] >= BAR_W * self.ink.shape[1] and s[3] < BAR_H * period
                and s[4] >= BAR_FILL * s[2] * s[3]]
        if bars:                                               # 版框横线不是字：既不算丢了字，也不能拿来充一格
            self.ink = self.ink & ~np.isin(lab, bars)
            st[bars, 3] = 0
        self.rows = self.ink.sum(axis=1)
        #: (上, 下, 墨, 自上往下逐行累计的墨)
        self.blobs = [(int(s[1]), int(s[1] + s[3]), int(s[4]),
                       np.cumsum((lab[s[1]:s[1] + s[3], s[0]:s[0] + s[2]] == i).sum(axis=1)))
                      for i, s in enumerate(st) if i and CC_MIN * period < s[3] < CC_MAX * period]
        #: 同序：(左沿（列图坐标）, 自左往右逐列累计的墨)
        x0 = int(w * 0.1)
        self.cols = [(int(s[0]) + x0, np.cumsum((lab[s[1]:s[1] + s[3], s[0]:s[0] + s[2]] == i).sum(axis=0)))
                     for i, s in enumerate(st) if i and CC_MIN * period < s[3] < CC_MAX * period]

    def halved(self, y0: float, y1: float, x: float) -> float:
        """夹注中缝 `x` 在 `y0`–`y1` 里把一个字竖着劈得多狠（0–0.5）：夹注的格号错一格时，正文大字会被当成一对夹注。"""
        worst = 0.0
        for (t, e, a, _cum), (x0, cols) in zip(self.blobs, self.cols):
            if y0 <= (t + e) / 2 < y1 and e - t >= 0.5 * self.period:
                left = float(cols[min(len(cols) - 1, max(0, int(round(x)) - x0 - 1))]) / a if x > x0 else 0.0
                share = min(left, 1 - left)
                if share > SPLIT_FULL / 2:
                    worst = max(worst, 0.5 * min(1.0, share / SPLIT_FULL))
        return worst

    def beside(self, y0: float, y1: float, x: float, left: bool, taken=()) -> bool:
        """夹注只认了一半的格，另一半（`x` 左边／右边）其实有字：那个字丢了。`taken`＝那一侧别的格（左右两行错开时，字在那边）。"""
        for (t, e, a, _cum), (x0, cols) in zip(self.blobs, self.cols):
            mid = x0 + len(cols) / 2
            if (y0 <= (t + e) / 2 < y1 and not any(a0 <= (t + e) / 2 < a1 for a0, a1 in taken) and (mid < x if left else mid >= x) and a > LOST_INK / 2 * self.period ** 2
                    and min(e - t, len(cols)) > HALF_LOST * self.period):
                return True
        return False

    def between(self, ys: list[float]) -> float:
        """正文字之间的几条线落错得多狠（合计；每条 0–0.5）：有判官听判官的，没有就看连通块。"""
        if self.judge is None:
            return sum(self.cut_at(y) for y in ys)
        new = sorted({round(y) for y in ys} - self._p.keys())
        if new:
            self._p.update(zip(new, map(float, self.judge(new))))
        return sum(max(0.0, JUDGE_OK - self._p[round(y)]) * 0.5 / JUDGE_OK for y in ys)

    def cut_at(self, y: float) -> float:
        """横线落在 `y` 把字劈得多狠：0＝没劈，0.5＝把一整个字高的块劈成两半。比的是墨分到两边的比例，不是伸过去多长——
        撇捺伸进邻格一截不算劈（出切线时归属网会绕开）。"""
        worst = 0.0
        for t, e, a, cum in self.blobs:
            if t < y < e and e - t <= SPLIT_MAX_H * self.period:
                above = float(cum[min(len(cum) - 1, max(0, int(round(y)) - t - 1))]) / a
                share = min(above, 1 - above)
                if share > SPLIT_MIN:
                    worst = max(worst, 0.5 * min(1.0, share / SPLIT_FULL) * min(1.0, (e - t) / (0.5 * self.period)))
        return worst


def measure(ink: Ink, cells) -> dict[str, float]:
    """一套格网的各项毛病（键同 `WEIGHTS`，不含要靠整理本的 `miss`、`count`、`notes`）。"""
    per, h = ink.period, len(ink.rows)
    cs = sorted(cells, key=lambda c: c.y0)
    f = dict.fromkeys(("split", "merge", "empty", "dev", "short", "tall", "lost"), 0.0)
    inner: list[float] = []
    for a, b in zip(cs, cs[1:]):
        if (a.kind == "blank" and b.kind == "blank") or (a.sub and b.sub and a.slot == b.slot):
            continue
        if a.kind == b.kind == "char":
            inner.append(b.y0)
        else:
            f["split"] += ink.cut_at(b.y0)
    f["split"] += ink.between(inner)
    for end, y in (((cs[0], cs[0].y0), (cs[-1], cs[-1].y1)) if cs else ()):       # 列首列尾：字伸出最外一格，一样是切穿
        if end.kind != "blank":
            f["split"] += ink.cut_at(y)
    pairs: dict[int, list] = {}
    for c in cs:
        if c.sub:
            pairs.setdefault(c.slot, []).append(c)
    for pr in pairs.values():
        r, l = ([c for c in pr if c.sub[0] == k] for k in "ab")
        if r and l:
            f["split"] += ink.halved(min(c.y0 for c in pr), max(c.y1 for c in pr), (min(c.x0 for c in r) + max(c.x1 for c in l)) / 2)
        elif r or l:
            other = [(c.y0, c.y1) for c in cs if c.sub and c.sub[0] == ("b" if r else "a")]
            f["lost"] += ink.beside(pr[0].y0, pr[0].y1, min(c.x0 for c in r) if r else max(c.x1 for c in l), bool(r), other)
    covered = np.zeros(h, dtype=bool)
    for c in cs:
        if c.kind == "blank":
            continue
        y0, y1 = max(0, int(c.y0)), min(h, int(round(c.y1)))
        covered[y0:y1] = True
        if c.sub:
            f["short"] += 0.5 * (c.y1 - c.y0 < SHORT_H * per)
            continue
        ys = np.nonzero(ink.rows[y0:y1] > 0)[0]
        if len(ys) == 0:
            f["empty"] += 1
            continue
        if ys[-1] - ys[0] > MERGE_H * per:
            runs = np.split(ys, np.nonzero(np.diff(ys) > 1)[0] + 1)
            f["merge"] += any(runs[i - 1][-1] - ys[0] >= MERGE_PART * per and ys[-1] - runs[i][0] >= MERGE_PART * per
                              for i in range(1, len(runs)))
        f["empty"] += float(ink.ink[y0:y1].sum()) < EMPTY_INK * per * per
        hh = (c.y1 - c.y0) / per
        flat = hh < 1 and ys[-1] - ys[0] < FLAT_H * per and ink.ink[y0:y1].any(axis=0).mean() > FLAT_W
        if not flat:                                           # 「一」本来就矮：不算矮格，不然会逼着它和邻字并成一格
            f["dev"] += max(0.0, abs(hh - 1) - DEV_TOL)
            f["short"] += hh < SHORT_H
        f["tall"] += hh > TALL_H
    for t, e, a, _cum in ink.blobs:
        if e - t > LOST_H * per and a > LOST_INK * per * per and covered[t:e].mean() < 0.5:
            f["lost"] += 1
    return {k: round(float(v), 3) for k, v in f.items()}


def cost(ink: Ink, cells, occ: set | None, notes: int | None = None) -> tuple[float, dict[str, float]]:
    """(代价, 各项)。`occ` 是整理本说有字的格位；None＝没有整理本可对。`notes`：整理本说夹注占几格，None＝不比。"""
    f = measure(ink, cells)
    if occ is not None:
        got = {c.slot for c in cells if c.kind != "blank"}
        f["miss"], f["count"] = float(len(got ^ set(occ))), float(abs(len(got) - len(occ)))
        got_n = {c.slot for c in cells if c.kind not in ("char", "blank")}
        f["notes"] = 0.0 if notes is None else float(abs(len(got_n) - notes))      # 比几格、不比第几格：整列错一格的由 `miss`、`split` 管
        if not occ:                       # 整理本说整列空：列里的墨是印、是框，不算丢字
            f["lost"] = 0.0
    return round(sum(WEIGHTS[k] * v for k, v in f.items()), 3), f


def stitch(ink: Ink, a, b, occ: set | None, notes: int | None = None) -> list[float] | None:
    """两套格数、格号都相同的格网按段拼：格线重合处是接头，两个接头之间哪套便宜用哪套 → 拼出来的格线；没得拼返回 None。

    `a`、`b`＝(格线, 格)。整列二选一时，几处小毛病减少会盖过一处大错（漢書 13:53:7）；分段各算各的就盖不住。"""
    (la, ca), (lb, cb) = a, b
    n = len(la)
    if n != len(lb) or n < 3:
        return None
    sa, sb = ({c.slot: [d for d in cs if d.slot == c.slot] for c in cs} for cs in (ca, cb))
    order = sorted(sa, key=lambda s: sa[s][0].y0)
    if len(order) != n - 1 or order != sorted(sb, key=lambda s: sb[s][0].y0):
        return None
    joints = [0, *(i for i in range(1, n - 1) if abs(la[i] - lb[i]) <= JOINT_TOL * ink.period), n - 1]
    segs = [(i, j) for i, j in zip(joints, joints[1:]) if any(abs(la[k] - lb[k]) > 1 for k in range(i, j + 1))]
    if len(segs) < 2:
        return None

    def cells(use):
        return [c for k, s in enumerate(order) for c in (sb if use[k] else sa)[s]]
    use = [False] * (n - 1)
    now = cost(ink, cells(use), occ, notes)[0]
    for i, j in segs:
        t = use[:i] + [True] * (j - i) + use[j:]
        c = cost(ink, cells(t), occ, notes)[0]
        if now - c >= STITCH_GAIN:
            use, now = t, c
    if all(use[i] for i, _ in segs) or not any(use):
        return None
    return [float(lb[0] if use[0] else la[0]), *(float(lb[k] if use[k - 1] and use[k] else la[k]) for k in range(1, n - 1)),
            float(lb[-1] if use[-1] else la[-1])]


def write_trace(root: str, book: str, page: int, rows: list[dict]) -> None:
    """影子记录：`<root>/<册>/p0001.jsonl`，一列一行；重跑整页覆盖。"""
    import json
    from pathlib import Path
    d = Path(root) / str(book)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"p{int(page):04d}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
