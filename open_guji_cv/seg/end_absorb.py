"""列首／列尾格被截字：框外紧邻的连续墨并进首末格（row_segment `end_ink_absorb`，WYG 汉书02线 P0-B，2026-12-21）。

问题：row_segment 切出的列首／列尾格有时比字矮（末格框短、首格框贴着字头），字的一截落在框外，识字拿到的是半个字。
汉书 539 候选、三书约 200 列在阶段 B 才被几何扫描发现，靠手钉 `seg pin --move N.y1=…` 延框（书仓 `tools/tail_overrun_scan.py`＋`tail_pin.py`）。
本模块把那把尺子做进 row_segment 出格之后：对每列首格上边外、尾格下边外量「框外紧邻连续墨」的长度 e，

- e ≥ `MIN_RATIO`×格高（0.4；汉书 ≥0.4 的 30 列全部看过图，0.18–0.4 的 500 多候选多是版框带残边、污渍，不碰）
  且延框后格高 ≤ `MAX_PERIOD`×列字距（1.25，防首格 TALL 被 premain 挡）→ **吸收**：框边外延 e+`PAD`；
- e ≥ `MIN_RATIO`×格高但延框会超过 1.25 个字距 → 框外是**整字**（漏格）：不延框，打列旗 `end_overrun:head|tail`（交 cut_gate／人审／补格，不在这里硬补）；
- e 连到查不动（> `REACH`×格高）不是一截字（大块墨），不动不打旗。

量法（与扫描脚本一致）：框边外逐行取格宽中间 70% 的墨占比 c；c ≥ `BAND_FRAC`（0.6）当版框带停；c > 0.01 记 e、空行连续超 `GAP` 行停。
首末格外不够 0.4 格高的墨，若是「二」「三」的一横（`seg.char_bar`：孤零零、居中，格里紧接着又是一横）也吸收（2026-12-29；三國志 07:6:7「三」的顶横、
漢書 49:58:7「三」的底横），延框后格高 ≤ `BAR_MAX_PERIOD`×列字距。
夹注末格（a／b 两半）各自量各自延；夹注首格、抬头格不动。人钉列由 `_apply_manual_cells` 整列替换，不经此处。
坐标：列图（拉直后）坐标；墨用列图 Otsu 二值。
"""
from __future__ import annotations

import numpy as np

from .char_bar import char_bar_kept

#: 判据一改就加一：只让开了 `end_ink_absorb` 的书判过期（模块不进 code_deps，同 thin_strip_rev）。
END_ABSORB_REV = 3
MIN_RATIO = 0.4
REACH = 1.3
BAND_FRAC = 0.6
GAP = 5
X_MARGIN = 0.15
PAD = 3
MAX_PERIOD = 1.25
MIN_CELLS = 4
BAR_MAX_PERIOD = 1.45

#: Rule A（`row_segment.end_cell_fix`，缺省关）判据修订号与阈值（WYG `sim.py` 12-28）。
#: 改判据须升此号，只让开了 `end_cell_fix` 的书判过期；不影响缺省关的基线 `END_ABSORB_REV`。
END_CELL_FIX_REV = 1
CELL_FIX_MIN_RATIO = 0.25
CELL_FIX_INSERT_RATIO = 0.5
CELL_FIX_MAX_PERIOD = 1.45


def ink_mask(gray: np.ndarray) -> np.ndarray:
    """灰度→墨（Otsu）。"""
    import cv2
    g = np.asarray(gray, dtype=np.uint8)
    t, _ = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return (g <= t).astype(np.uint8)


def overrun_len(ink: np.ndarray, x0: float, y0: float, x1: float, y1: float, end: str) -> int:
    """框外紧邻连续墨的长度 e（行）。框＝列图坐标；end＝'head'（向上）或 'tail'（向下）。
    连到查不动（长到不是一截字）返回 REACH×格高+1。"""
    H, W = ink.shape
    h, w = y1 - y0, x1 - x0
    if h < 20 or w < 20:
        return 0
    xa, xb = max(0, int(x0 + X_MARGIN * w)), min(W, int(x1 - X_MARGIN * w))
    if xb <= xa:
        return 0
    lim = int(REACH * h) + 6
    step = 1 if end == "tail" else -1
    y = int(round(y1)) if end == "tail" else int(round(y0)) - 1
    e = gap = 0
    for k in range(lim):
        yy = y + step * k
        if yy < 0 or yy >= H:
            break
        r = float(ink[yy, xa:xb].mean())
        if r >= BAND_FRAC:
            break
        if r > 0.01:
            e, gap = k + 1, 0
        else:
            gap += 1
            if gap > GAP:
                break
    return e if e < lim - 6 else int(REACH * h) + 1


def decide(h: float, e: int, period: float) -> str | None:
    """'absorb' | 'overrun' | None。"""
    if e < MIN_RATIO * h or e > REACH * h:
        return None
    if h + e + PAD > MAX_PERIOD * period:
        return "overrun"
    return "absorb"


def decide_cell_fix(
    h: float,
    e: int,
    period: float,
    *,
    min_ratio: float = CELL_FIX_MIN_RATIO,
    insert_ratio: float = CELL_FIX_INSERT_RATIO,
    max_period: float = CELL_FIX_MAX_PERIOD,
) -> str | None:
    """Rule A（`end_cell_fix`）判据：'absorb' | 'insert' | None（对应 WYG `sim.py`）。"""
    if e < min_ratio * h or e > REACH * h:
        return None
    if h + e + PAD > max_period * period:
        return "insert" if e >= insert_ratio * period else None
    return "absorb"


def is_end_cell_fix_eligible(cells, period: float) -> bool:
    """Rule A 适用列：无抬头格、非空全为整宽正文 char 格、至少 MIN_CELLS 格且字距为正。"""
    if not period or period <= 0 or any(c.raised for c in cells):
        return False
    body = [c for c in cells if c.kind == "char" and not c.sub]
    non_blank = [c for c in cells if c.kind != "blank"]
    return len(body) >= MIN_CELLS and len(body) == len(non_blank)


def plan_end_cell_fix(
    img: np.ndarray,
    cells,
    period: float,
    *,
    min_ratio: float = CELL_FIX_MIN_RATIO,
    insert_ratio: float = CELL_FIX_INSERT_RATIO,
    max_period: float = CELL_FIX_MAX_PERIOD,
) -> list[tuple[int, str, str, int]]:
    """Rule A 首尾处理清单 [(格下标, 'head'|'tail', 'absorb'|'insert', e)]。
    仅用于纯正文整宽列（`is_end_cell_fix_eligible`）；复用 `ink_mask` 与 `overrun_len`。
    结果按 head→tail 顺序返回，供调用方按序吸收／插格。"""
    if not is_end_cell_fix_eligible(cells, period):
        return []
    body = sorted((i for i, c in enumerate(cells) if c.kind == "char" and not c.sub), key=lambda i: cells[i].y0)
    ink = ink_mask(img)
    out: list[tuple[int, str, str, int]] = []
    for idx, end in ((body[0], "head"), (body[-1], "tail")):
        c = cells[idx]
        e = overrun_len(ink, c.x0, c.y0, c.x1, c.y1, end)
        act = decide_cell_fix(
            c.y1 - c.y0, e, period,
            min_ratio=min_ratio, insert_ratio=insert_ratio, max_period=max_period,
        )
        if act:
            out.append((idx, end, act, e))
    return out


def bar_outside(ink: np.ndarray, y0: float, y1: float, end: str, period: float) -> int:
    """首末格外紧挨着的那道横（字的一横）离格边多远（行）；没有或延框会超过 `BAR_MAX_PERIOD`×字距回 0。`ink`＝文字带内的墨。"""
    px = int(round(y0)) if end == "head" else ink.shape[0] - int(round(y1))
    e = px - char_bar_kept((ink if end == "head" else ink[::-1]).astype(bool), px)
    return e if 0 < e and y1 - y0 + e + PAD <= BAR_MAX_PERIOD * period else 0


def plan_column(img: np.ndarray, cells, period: float) -> list[tuple[int, str, str, int]]:
    """一列的首尾处理清单 [(格下标, 'head'|'tail', 'absorb'|'overrun', e)]。`cells`＝CellRec 列表（有 kind、sub、slot、raised、y0/y1/x0/x1）。
    首：最小 y0 的非抬头、非夹注 char 格；尾：y1 最大的格（char 或夹注 a／b，a／b 各自量）。人钉格、骑线格不动（调用方筛）。"""
    body = [i for i, c in enumerate(cells) if c.kind == "char" and not c.sub and not c.raised]
    if len(body) < MIN_CELLS or period <= 0:
        return []
    ink = ink_mask(img)
    out: list[tuple[int, str, str, int]] = []
    live = [i for i, c in enumerate(cells) if c.kind in ("char", "jiazhu_a", "jiazhu_b", "jiazhu_solo") and not c.raised]
    top = min(live, key=lambda i: cells[i].y0)
    has_raised = any(c.raised for c in cells)                 # 抬头格在首格之上：框外的墨是抬头字（已是格），不是被截的字
    if not has_raised and cells[top].kind == "char" and not cells[top].sub and top in body:
        c = cells[top]
        e = overrun_len(ink, c.x0, c.y0, c.x1, c.y1, "head")
        act = decide(c.y1 - c.y0, e, period)
        if act is None:
            e = bar_outside(ink[:, max(0, int(c.x0)):int(c.x1)], c.y0, c.y1, "head", period)
            act = "absorb" if e else None
        if act:
            out.append((top, "head", act, e))
    ymax = max(cells[i].y1 for i in live)
    jz = sorted(c.y1 - c.y0 for c in cells if c.kind in ("jiazhu_a", "jiazhu_b") and c.y1 > c.y0)
    jz_period = jz[len(jz) // 2] if len(jz) >= 3 else 0.5 * period       # 夹注格高约半个字距
    for i in live:
        c = cells[i]
        if c.y1 < ymax - 1:
            continue
        e = overrun_len(ink, c.x0, c.y0, c.x1, c.y1, "tail")
        act = decide(c.y1 - c.y0, e, period if c.kind == "char" else jz_period)
        if act is None and c.kind == "char" and not c.sub:
            e = bar_outside(ink[:, max(0, int(c.x0)):int(c.x1)], c.y0, c.y1, "tail", period)
            act = "absorb" if e else None
        if act:
            out.append((i, "tail", act, e))
    return out
