# -*- coding: utf-8 -*-
"""页图裁偏时的列线修正（Q12，2026-12-01；汉书册 1/26 实测）：书级开关 `border_detect.crop_fix`，缺省关。

**病因**：写本页图裁偏——一侧的版框线落在页图外、或版心（书口条）落进版框——版框探测按 `expected_cols`
凑线，凑出两类错：

- **A 假竖线劈列**：真线只有 `expected_cols` 条（最外一列被裁在页图外），凑数的那条落在字身上，把某一列劈成
  两条窄列（01:52、01:54；宽 0.36–0.57 倍列距、和≈1 倍）。修法：劈出的两窄列并回一列，被裁掉的那一列
  用页图边当它的外线补上（宽不满一列，旗 `crop_edge`）。
- **B 版心并进外列**：版心一侧的版框线定在页图边，版心（书口：欽定四庫全書、书名、叶次）并进第 1 列
  （01:53、01:61；1.7 倍列距，`classify_columns` 的 `edge` 判据要 >1.8 倍）。修法：在外列里离内邻线一个列距
  处找真版框线，把外列劈成「版心 + 正文列」，版心那段 `kind=banxin`。

两类都先看形态再动：线要**不连续**（假线沿线墨连续度低；真界行 ≥0.9）、要刚好差一列。不符一律原样返回，
其余页逐位不变。坐标：`res.verticals` 右上原点，图上 x = W-1-x。
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np

#: A：劈出的两条窄列各 < 此 × 中位列距、两列和在 SUM_LO..SUM_HI 倍内；劈线的连续度 < 此值才认假线
NARROW_FRAC, SUM_LO, SUM_HI, FAKE_CONT = 0.65, 0.8, 1.25, 0.5
#: A：被裁的一列在页图外，页图边到最外线至少还有这么多倍列距，才补边线
EDGE_ROOM_MIN = 0.4
#: B：外列宽是内列中位的 [WIDE_LO, WIDE_HI] 倍；真版框线在内邻线外 [FRAME_LO, FRAME_HI] 倍列距里找
WIDE_LO, WIDE_HI, FRAME_LO, FRAME_HI = 1.55, 2.2, 0.8, 1.2
#: 余列须整齐：都在中位的 [UNI_LO, UNI_HI] 倍内，否则是表格页之类（汉书 06 册表页列宽本来参差），不动
UNI_LO, UNI_HI = 0.78, 1.25
#: B：劈出的版心段至少这么多倍列距宽（01:179 版框线外的白边只有 0.33）
BANXIN_MIN = 0.45
#: C：并列宽是余列上中位的 [DOUBLE_LO, DOUBLE_HI] 倍，中点 ±DOUBLE_TOL 倍里找线；另一端的版心窄边列宽 [NARROW_EDGE_LO, HI] 倍
DOUBLE_LO, DOUBLE_HI, DOUBLE_TOL, NARROW_EDGE_LO, NARROW_EDGE_HI = 1.8, 2.3, 0.25, 0.45, 0.85
#: B：找到的版框线沿线墨连续度须 ≥ 此值，且线宽 ≤ FRAME_WIDTH_MAX px
FRAME_CONT_MIN, FRAME_WIDTH_MAX = 0.45, 14.0


def _continuity(line, ink: np.ndarray, y0: float, y1: float, r: int = 3) -> float:
    """沿线（按线形 x_at(y)）±r px 里有墨的行占比；y 取 [y0, y1] 抽样。"""
    H, W = ink.shape
    ys = np.arange(int(y0), int(y1), 3)
    if len(ys) == 0:
        return 0.0
    xs = np.round((W - 1) - np.asarray(line.x_at(ys.astype(float)), dtype=float)).astype(int)
    hit = [bool(ink[y, max(x - r, 0):x + r + 1].any()) for y, x in zip(ys, xs) if 0 <= x < W]
    return float(np.mean(hit)) if hit else 0.0


def _shift(line, x_new_mid: float, y_mid: float):
    """同线形平移到 y_mid 处 x=x_new_mid。折线整条平移。"""
    dx = x_new_mid - float(line.x_at(y_mid))
    return replace(line, x_at_top=line.x_at_top + dx)


def _uniform(ws: list[float]) -> bool:
    if not ws:
        return False
    m = float(np.median(ws))
    return m > 0 and all(UNI_LO * m <= w <= UNI_HI * m for w in ws)


def fix_cropped(res, gray, *, n_cols: int, ink_threshold: int = 128, outer_side: str | None = None) -> dict:
    """返回 {} 不动；否则 {"merged": 并掉的线序, "edge": "left|right", "banxin": 版心列号(1 起)} 的子集。
    `outer_side`：本页粗外框在哪侧（`side_frame`，left／right）；给了，版心只可能在**另一侧**。
    只改 `res.verticals`／`verticals_straight`／`vline_filled`／`head_raise` 的列号；列数必须恰为 `n_cols`。"""
    v = list(res.verticals)
    if len(v) != n_cols + 1 or n_cols < 4:
        return {}
    H, W = gray.shape[:2]
    top_y = float(res.top.y_at(0.0)) if res.top is not None else 0.0
    bot_y = float(res.bottom.y_at(0.0)) if res.bottom is not None else float(H - 1)
    y_mid = (top_y + bot_y) / 2.0
    xs = [float(line.x_at(y_mid)) for line in v]
    if xs != sorted(xs):
        return {}
    widths = [xs[i + 1] - xs[i] for i in range(n_cols)]
    ink = gray < ink_threshold
    cy0, cy1 = top_y + 0.1 * (bot_y - top_y), bot_y - 0.1 * (bot_y - top_y)
    cont = [_continuity(line, ink, cy0, cy1) for line in v]

    # ── A：假竖线劈列 ──────────────────────────────────────────
    for i in range(n_cols - 1):                  # 列 i、i+1（0 起）夹着线 i+1
        rest = widths[:i] + widths[i + 2:]
        med = float(np.median(rest))
        if med <= 0 or not _uniform(rest):
            continue
        a, b = widths[i], widths[i + 1]
        if not (a < NARROW_FRAC * med and b < NARROW_FRAC * med and SUM_LO * med <= a + b <= SUM_HI * med):
            continue
        real = [c for j, c in enumerate(cont) if j != i + 1]
        if cont[i + 1] >= FAKE_CONT or cont[i + 1] >= 0.6 * float(np.median(real)):
            continue
        room_hi, room_lo = (W - 1) - xs[-1], xs[0]        # 左缘 / 右缘页图边到最外线
        side = "left" if room_hi >= room_lo else "right"
        room = max(room_hi, room_lo)
        if room < EDGE_ROOM_MIN * med:
            continue
        new_v = v[:i + 1] + v[i + 2:]
        straight = list(res.verticals_straight) if len(res.verticals_straight) == len(v) else None
        filled = list(res.vline_filled) if len(res.vline_filled) == len(v) else [False] * len(v)
        new_s = straight[:i + 1] + straight[i + 2:] if straight else None
        new_f = filled[:i + 1] + filled[i + 2:]
        if side == "left":
            edge_x = float(W - 1)
            new_v.append(_shift(v[-1], edge_x, y_mid))
            if new_s: new_s.append(_shift(straight[-1], edge_x, y_mid))
            new_f.append(True)
        else:
            new_v.insert(0, _shift(v[0], 0.0, y_mid))
            if new_s: new_s.insert(0, _shift(straight[0], 0.0, y_mid))
            new_f.insert(0, True)
        res.verticals, res.vline_filled = new_v, new_f
        if new_s: res.verticals_straight = new_s
        _renumber_head_raise(res, removed_line=i + 1, added_front=(side == "right"))
        return {"merged": i + 1, "edge": side}

    # ── B：版心并进外列 ────────────────────────────────────────
    for out_i, inn_i in ((0, 1), (n_cols, n_cols - 1)):          # 线序：最右线 0 / 最左线 n_cols
        col = 0 if out_i == 0 else n_cols - 1                    # 外列（0 起）
        # 新坐标 x 小＝页图右侧；out_i==0 是右端
        if outer_side == ("right" if out_i == 0 else "left"):
            continue
        rest = widths[1:] if col == 0 else widths[:-1]
        med = float(np.median(rest))
        if med <= 0 or not (WIDE_LO * med <= widths[col] <= WIDE_HI * med) or not _uniform(rest):
            continue
        sign = 1.0 if out_i == 0 else -1.0                        # 从内邻线往外：右侧向 x 减小
        sign = -1.0 if out_i == 0 else 1.0
        a, b = xs[inn_i] + sign * FRAME_HI * med, xs[inn_i] + sign * FRAME_LO * med
        lo, hi = sorted((int(round((W - 1) - a)), int(round((W - 1) - b))))
        lo, hi = max(lo, 0), min(hi, W - 1)
        if hi - lo < 0.1 * med:
            continue
        from ..keben.border import _vline_to_new
        from ...seg.lines import joint_search_coarse_to_fine
        m = joint_search_coarse_to_fine(ink.astype(np.float64), "v", lo, hi)
        if m.score <= 0 or m.width > FRAME_WIDTH_MAX:
            continue
        found = _vline_to_new(m, W, H)
        if not (xs[out_i] < float(found.x_at(y_mid)) < xs[inn_i] if out_i == 0 else xs[inn_i] < float(found.x_at(y_mid)) < xs[out_i]):
            continue
        if _continuity(found, ink, cy0, cy1) < FRAME_CONT_MIN:
            continue
        if abs(float(found.x_at(y_mid)) - xs[out_i]) < BANXIN_MIN * med:
            continue
        straight = list(res.verticals_straight) if len(res.verticals_straight) == len(v) else None
        filled = list(res.vline_filled) if len(res.vline_filled) == len(v) else [False] * len(v)
        pos = 1 if out_i == 0 else n_cols
        new_v = v[:pos] + [found] + v[pos:]
        new_f = filled[:pos] + [False] + filled[pos:]
        res.verticals, res.vline_filled = new_v, new_f
        if straight: res.verticals_straight = straight[:pos] + [found] + straight[pos:]
        _renumber_head_raise(res, removed_line=None, inserted_col=pos)
        return {"banxin": 1 if out_i == 0 else n_cols + 1}

    # ── C：版心占了一格、某处两列并一列（汉书 26:10：版心落进版框成第 8 列、第 5 列是两列并一列）──────
    for k in range(n_cols):
        rest = widths[:k] + widths[k + 1:]
        # 版心窄边列不进中位（它自己就窄）：去掉两端各一个最窄的候选再取中位会过度，改成取全部余列的上中位
        med = float(np.percentile(rest, 65))
        if med <= 0 or not (DOUBLE_LO * med <= widths[k] <= DOUBLE_HI * med) or k in (0, n_cols - 1):
            continue
        edges = [c for c in (0, n_cols - 1) if outer_side != ("right" if c == 0 else "left")
                 and NARROW_EDGE_LO * med <= widths[c] <= NARROW_EDGE_HI * med]
        if len(edges) != 1 or not _uniform([w for c, w in enumerate(widths) if c not in (k, edges[0])]):
            continue
        mid = (xs[k] + xs[k + 1]) / 2.0
        lo, hi = sorted((int(round((W - 1) - (mid + DOUBLE_TOL * med))), int(round((W - 1) - (mid - DOUBLE_TOL * med)))))
        lo, hi = max(lo, 0), min(hi, W - 1)
        from ..keben.border import _vline_to_new
        from ...seg.lines import joint_search_coarse_to_fine
        m = joint_search_coarse_to_fine(ink.astype(np.float64), "v", lo, hi)
        if m.score <= 0 or m.width > FRAME_WIDTH_MAX:
            continue
        found = _vline_to_new(m, W, H)
        if _continuity(found, ink, cy0, cy1) < FRAME_CONT_MIN:
            continue
        straight = list(res.verticals_straight) if len(res.verticals_straight) == len(v) else None
        filled = list(res.vline_filled) if len(res.vline_filled) == len(v) else [False] * len(v)
        pos = k + 1
        res.verticals, res.vline_filled = v[:pos] + [found] + v[pos:], filled[:pos] + [False] + filled[pos:]
        if straight: res.verticals_straight = straight[:pos] + [found] + straight[pos:]
        _renumber_head_raise(res, removed_line=None, inserted_col=pos)
        return {"banxin": 1 if edges[0] == 0 else n_cols + 1, "split": k + 1}
    return {}


#: D：页缘半列。末线（页图左缘一侧）沿线墨连续度 < EH_FAKE_CONT 才认假线；末列宽 ≤ EH_LAST_MAX 倍列距；
#: 「末列宽＋末线到页图边」落在 [EH_SUM_LO, EH_SUM_HI] 倍列距（被裁的整列，不是版心：版心窄边 0.35–0.5）；
#: HI 12-21 由 1.05 收到 0.9（layout 金标：汉书 hs02:71、hs26:21 的真末线被挪到页图边、偏 91px，二者 末列＋余白＝0.98／0.91 倍；原动因页 12:20/22/28/36 为 0.77–0.88）；页图边到末线至少 EH_GAP_MIN 倍列距
EH_FAKE_CONT, EH_LAST_MAX, EH_SUM_LO, EH_SUM_HI, EH_GAP_MIN = 0.6, 0.8, 0.7, 0.9, 0.1


def fix_edge_half(res, gray, *, n_cols: int, ink_threshold: int = 128) -> dict:
    """D 页缘半列（v0.12 ⑥，汉书 12:20/22/28/36）：最左列被页图裁成半列，列距救援按 `expected_cols` 凑线，
    末线落在这列字身中间（沿线墨不连续）、真边线是页图边。只把末线挪到页图边，其余线不动；
    形态不符（末线墨连续＝真框线、末列＋余白不到 0.7 倍列距＝版心窄边）一律原样返回 {}。
    返回 {"edge_half": 页图边到原末线的 px}。坐标同 `fix_cropped`。"""
    v = list(res.verticals)
    if len(v) != n_cols + 1 or n_cols < 4:
        return {}
    H, W = gray.shape[:2]
    top_y = float(res.top.y_at(0.0)) if res.top is not None else 0.0
    bot_y = float(res.bottom.y_at(0.0)) if res.bottom is not None else float(H - 1)
    y_mid = (top_y + bot_y) / 2.0
    xs = [float(line.x_at(y_mid)) for line in v]
    if xs != sorted(xs):
        return {}
    widths = [xs[i + 1] - xs[i] for i in range(n_cols)]
    med = float(np.median(widths[:-1]))
    if med <= 0:
        return {}
    last, gap = widths[-1], (W - 1) - xs[-1]
    if gap < EH_GAP_MIN * med or last > EH_LAST_MAX * med or not (EH_SUM_LO * med <= last + gap <= EH_SUM_HI * med):
        return {}
    ink = gray < ink_threshold
    cy0, cy1 = top_y + 0.1 * (bot_y - top_y), bot_y - 0.1 * (bot_y - top_y)
    if _continuity(v[-1], ink, cy0, cy1) >= EH_FAKE_CONT:
        return {}
    edge_x = float(W - 1)
    straight = list(res.verticals_straight) if len(res.verticals_straight) == len(v) else None
    filled = list(res.vline_filled) if len(res.vline_filled) == len(v) else [False] * len(v)
    v[-1] = _shift(v[-1], edge_x, y_mid)
    if straight:
        straight[-1] = _shift(straight[-1], edge_x, y_mid)
        res.verticals_straight = straight
    filled[-1] = True
    res.verticals, res.vline_filled = v, filled
    return {"edge_half": round(gap)}


#: 右缘半列：首列（页图右侧）被页图裁成半列；首线到页图右边的余白、版心侧末列宽各占 [LO, HI] 倍列距，余白条里要有字墨
EF1_GAP_LO, EF1_GAP_HI, EF1_LAST_LO, EF1_LAST_HI, EF1_INK, EF1_FRAME = 0.55, 1.0, 0.7, 1.35, 0.03, 0.45


def fix_edge_half_first(res, gray, *, n_cols: int, ink_threshold: int = 128) -> dict:
    """E 右缘半列（12-19，三国志 12:47、13:179 等「整页错一列」页，T5）：页图右缘把首列（读序第一列）裁成半列，
    探到的 `n_cols` 列实际是「7 个整列＋版心侧一条（版心或邻叶残列）」，首列没有格网、版心被当成末列正文，
    下游整页的列与整理本行错开一位。形态符合时在页图右边补一条线（x=0，新坐标 x 小＝页图右侧）、
    末列标版心：返回 {"edge_half_first": 页图右边到原首线的 px, "banxin": 末列号(1 起)}；
    不符（余白条没墨＝真页边距、末列宽不在带内、其余列宽不匀）一律原样返回 {}。线数必须恰为 `n_cols`+1。
    坐标同 `fix_cropped`；改 `verticals`／`verticals_straight`／`vline_filled`／`head_raise` 的列号。"""
    v = list(res.verticals)
    if len(v) != n_cols + 1 or n_cols < 4:
        return {}
    H, W = gray.shape[:2]
    top_y = float(res.top.y_at(0.0)) if res.top is not None else 0.0
    bot_y = float(res.bottom.y_at(0.0)) if res.bottom is not None else float(H - 1)
    y_mid = (top_y + bot_y) / 2.0
    xs = [float(line.x_at(y_mid)) for line in v]
    if xs != sorted(xs):
        return {}
    widths = [xs[i + 1] - xs[i] for i in range(n_cols)]
    rest = widths[:-1]
    med = float(np.median(rest))
    if med <= 0 or not _uniform(rest):
        return {}
    gap, last = xs[0], widths[-1]
    if not (EF1_GAP_LO * med <= gap <= EF1_GAP_HI * med and EF1_LAST_LO * med <= last <= EF1_LAST_HI * med):
        return {}
    # 余白条（页图右侧，离图边 6px 与首线之间、版框内 10%–90% 高）要有字墨
    c1, c0 = (W - 1) - 6, int(round((W - 1) - gap)) + 6
    r0, r1 = int(top_y + 0.1 * (bot_y - top_y)), int(bot_y - 0.1 * (bot_y - top_y))
    if c1 - c0 < 0.3 * med or r1 <= r0:
        return {}
    strip = gray[r0:r1, max(c0, 0):max(c1, 0)] < ink_threshold
    if strip.size == 0:
        return {}
    colf = strip.mean(axis=0)                              # 去掉粗外框竖线（占条高 ≥0.45 的像素列，外扩 4px 去毛边），余下才算字墨
    bad = colf >= EF1_FRAME
    if bad.any():
        k = np.ones(9, dtype=bool)
        bad = np.convolve(bad.astype(np.uint8), k.astype(np.uint8), mode="same") > 0
    strip = strip[:, ~bad]
    if strip.size == 0 or float(strip.mean()) < EF1_INK:
        return {}
    straight = list(res.verticals_straight) if len(res.verticals_straight) == len(v) else None
    filled = list(res.vline_filled) if len(res.vline_filled) == len(v) else [False] * len(v)
    v.insert(0, _shift(v[0], 0.0, y_mid))
    if straight:
        straight.insert(0, _shift(straight[0], 0.0, y_mid))
        res.verticals_straight = straight
    filled.insert(0, True)
    res.verticals, res.vline_filled = v, filled
    _renumber_head_raise(res, added_front=True)
    return {"edge_half_first": round(gap), "banxin": n_cols + 1}


def _renumber_head_raise(res, *, removed_line=None, added_front=False, inserted_col=None) -> None:
    """抬头框按列号记（col 1 起）。并掉第 removed_line 条线 = 列 removed_line、removed_line+1 并成一列；
    最右补列 = 全体 +1；在 inserted_col 处劈列 = 之后的列号 +1（劈出的新列不带抬头框）。"""
    hr = list(res.head_raise)
    if not hr:
        return
    out = []
    for h in hr:
        c = h.col
        if removed_line is not None:
            if c > removed_line:
                c -= 1
            elif c == removed_line:
                pass                      # 并入左邻列（列 removed_line 保留）
        if added_front:
            c += 1
        if inserted_col is not None and c >= inserted_col:
            c += 1
        out.append(replace(h, col=c))
    seen, res.head_raise = set(), []
    for h in sorted(out, key=lambda h: h.col):
        if h.col not in seen:
            seen.add(h.col); res.head_raise.append(h)
