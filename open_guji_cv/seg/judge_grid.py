"""判官排线：给统一裁判（`seg/arbiter`）多出一套候选格网（2027-01-01，CV2）。

已有的候选都先摆等距格网、再各自挪线；大字（實、皇、熟、萬）比一格高时，线落在字内白缝里，旁边几条跟着错半格，
单条线就近挪（`impl/keben/boundary_net.refine_bounds`，只动判官分 <0.05 的线、±0.6 格）救不回来。这里格数不变，
把一列里的线一起重排：候选是行墨谷，代价＝线落得多坏（两个正文字之间听字间判官，别处看切没切穿连通块）
＋格高偏离一个字距，一遍动态规划取全局最小。空格之间的线不动。

只提候选，要不要由裁判比过代价再定。"""
from __future__ import annotations

import numpy as np

REACH = 1.3          # 每条线最多挪这么远（倍 period）
MIN_CELL = 0.35      # 格高下限
PITCH_W = 0.5        # 格高偏离一个字距的代价（平方）
MOVE_PEN = 0.02      # 一样好就不动
MIN_MOVE = 0.06      # 挪不到这么多的线照旧：白缝里挪一两个像素没有意义


def _valleys(rows: np.ndarray, sep: int) -> list[int]:
    """行墨的局部低谷；平底取正中。"""
    c = np.convolve(rows, np.ones(5) / 5, mode="same")
    out: list[int] = []
    i, n = 0, len(c)
    while i < n:
        j = i
        while j + 1 < n and abs(c[j + 1] - c[i]) < 1e-9:
            j += 1
        if (i == 0 or c[i - 1] > c[i]) and (j == n - 1 or c[j + 1] > c[i]):
            m = (i + j) // 2
            if out and m - out[-1] < sep:
                if c[m] < c[out[-1]]:
                    out[-1] = m
            else:
                out.append(m)
        i = j + 1
    return out


def propose(ink, lines: list[float], cells, judge=None, reach: float = REACH) -> list[float] | None:
    """`ink`：`arbiter.Ink`；`lines`、`cells`：一套切好的格网 → 重排后的格线（条数不变）；没得挪返回 None。

    `judge(ys)` → 每条线是两字之间的概率；None＝全看连通块。"""
    per, n = ink.period, len(lines)
    kinds: list[str | None] = []
    for a, b in zip(lines, lines[1:]):
        m = (a + b) / 2
        c = next((c for c in cells if c.y0 <= m < c.y1), None)
        kinds.append(None if c is None or c.kind == "blank" else "jz" if c.sub else "char")
    move = [0 < k < n - 1 and (kinds[k - 1] is not None or kinds[k] is not None) for k in range(n)]
    if n < 3 or not any(move):
        return None
    vall = _valleys(ink.rows.astype(float), max(3, int(0.05 * per)))
    cand = [[float(y)] + ([float(v) for v in vall if MIN_MOVE * per < abs(v - y) <= reach * per] if mv else [])
            for y, mv in zip(lines, move)]
    inner = {k for k in range(n) if move[k] and kinds[k - 1] == kinds[k] == "char"}
    ys = sorted({round(y) for k in inner for y in cand[k]})
    prob = dict(zip(ys, map(float, judge(ys)))) if judge is not None and ys else None

    def bad(k: int, y: float) -> float:
        if not move[k]:
            return 0.0
        b = 1.0 - prob[round(y)] if prob is not None and k in inner else 2.0 * ink.cut_at(y)
        return b + (MOVE_PEN if y != lines[k] else 0.0)

    def pitch(k: int, h: float) -> float:             # 第 k 格
        return 0.0 if kinds[k] is None else PITCH_W * ((h - per) / per) ** 2
    best: list[dict[float, tuple[float, float | None]]] = [{cand[0][0]: (0.0, None)}]
    for k in range(1, n):
        row: dict[float, tuple[float, float | None]] = {}
        floor = MIN_CELL * per if kinds[k - 1] else 1.0
        for y in cand[k]:
            # 原来就比下限矮的格照旧放行，不然整列无解
            ok = [(v + pitch(k - 1, y - q), q) for q, (v, _) in best[-1].items()
                  if y - q >= floor or (y == lines[k] and q == lines[k - 1] and y > q)]
            if ok:
                v, q = min(ok)
                row[y] = (v + bad(k, y), q)
        if not row:
            return None
        best.append(row)
    y: float | None = min(best[-1], key=lambda t: best[-1][t][0])
    out = []
    for k in range(n - 1, -1, -1):
        out.append(y)
        y = best[k][y][1]
    out.reverse()
    return out if any(a != b for a, b in zip(out, lines)) else None


RUN_GAP = 0.75       # 题署列两框之间空出这么多（倍框高中位）就是真空位：两边的字各排各的


def reline_items(items, img, judge_of, xr: tuple[float, float] | None = None) -> bool:
    """题署列（字数不定、没有格线，每字一个贴墨框）：字数不变，用同一套办法把字间的线重排，好过现在的才改 `items`（就地改上下左右界）。

    整列都是单行正文字才做；隔着空位的字不一起排（職名列「臣　某某」中间空好几格：一起排会拿两三个字距当一格，
    把一个字劈开去填，殿本總目 01:129 整页切坏），一段连着的字各算各的字距、线取相邻两框的正中。
    `judge_of(字距)` → 那个字距下的判官；`xr`：列里内容的左右界。"""
    its = sorted(items, key=lambda i: i.y0)
    if len(its) < 3 or any(i.kind != "char" for i in its):
        return False
    gap = RUN_GAP * float(np.median([i.y1 - i.y0 for i in its]))
    runs = [[its[0]]]
    for a, b in zip(its, its[1:]):
        if b.y0 - a.y1 > gap:
            runs.append([])
        runs[-1].append(b)
    return any([_reline_run(r, img, judge_of, xr) for r in runs if len(r) >= 3])


def _reline_run(its, img, judge_of, xr) -> bool:
    """一段连着的字（见 `reline_items`）。"""
    from types import SimpleNamespace

    from . import arbiter as arb
    mid = [(a.y1 + b.y0) / 2 for a, b in zip(its, its[1:])]
    per = float(np.median(np.diff(mid))) if len(mid) > 1 else float(its[0].y1 - its[0].y0)
    if per <= 8:
        return False
    lines = [float(max(0, its[0].y0 - 0.25 * per)), *mid, float(min(img.shape[0], its[-1].y1 + 0.25 * per))]

    def cells(ls):
        return [SimpleNamespace(slot=k + 1, kind="char", sub=None, y0=a, y1=b) for k, (a, b) in enumerate(zip(ls, ls[1:]))]
    judge = judge_of(per)
    ink = arb.Ink(img, per, judge=judge)

    def worth(ls):       # 段外的字不归这一段管，不算丢字
        total, part = arb.cost(ink, cells(ls), None)
        return total - arb.WEIGHTS["lost"] * part["lost"]
    now = worth(lines)
    # 题署列字距疏密不一，一处多切、隔几字一处并格时，中间的线都要挪一整格，所以放得更远
    new = propose(ink, lines, cells(lines), judge, reach=2.0) if now > arb.GOOD_ENOUGH else None
    if new is None or now - worth(new) < arb.MARGIN:
        return False
    import cv2
    g = img if img.ndim == 2 else img.mean(axis=2)
    x0, x1 = (0, g.shape[1]) if xr is None else (max(0, int(xr[0])), min(g.shape[1], int(round(xr[1]))))
    _n, lab, st, _c = cv2.connectedComponentsWithStats((g[:, x0:x1] < 128).astype(np.uint8), connectivity=8)
    solid = (st[:, cv2.CC_STAT_AREA] > 0.002 * per * per) & (np.arange(len(st)) > 0)
    m = solid[lab]
    boxes = []
    for a, b in zip(new, new[1:]):
        ys, xs = np.nonzero(m[int(round(a)):int(round(b))])
        if not len(ys):
            return False
        boxes.append((int(round(a)) + int(ys.min()), x0 + int(xs.min()), int(round(a)) + int(ys.max()) + 1, x0 + int(xs.max()) + 1))
    for it, (a, l, b, r) in zip(its, boxes):
        it.y0, it.x0, it.y1, it.x1 = a, l, b, r
    return True
