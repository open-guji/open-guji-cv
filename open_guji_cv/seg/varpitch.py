"""列内变距格线候选（`row_segment.col_varpitch`，缺省关）。

针对写本／刻本正文列「中段偏移」（基线格线整体比实际字距短、累积到列尾漂出约一格，
或字距在列内 ±20% 变化导致等距格网和无约束墨投影 DP 都易偏）：

- 在 `row_segment` 候选池里**多加一个候选**「变距格网」，不替换现有流程；
- 格数 `N` 沿用现选候选的连续正文字格数（列端空白格保留原界）；
- 首末由墨行定（复用 `seg.end_absorb` 的 Otsu 墨图、`overrun_len` 与版框带门槛）；
- DP 格高用「本列中位字距」的软约束：每格高落在 `[0.8, 1.25] × hm`，相邻两格高比
  `≤ 1.25`，超出重罚；
- 线代价＝行墨密度（平滑后）＋穿过连通笔画块的惩罚（复用 `seg.seam.cut_cost_profile`）；
- 选用规则（`should_replace`）：现选必须有坏格（`k_split + k_miss > 0`）或穿字
  （`_cut_rows > 0`），且新候选在现成四项打分 `(坏格, 劈字, 格高不匀, 穿字)` 上
  **四项都不比现选差**且至少一项严格更好时才替换，好列不动。

不进 `row_segment.code_deps`（同 `seg.end_absorb`／`seg.big_head`）：
开关缺省 `False` 时不进参数 dump、零指纹影响；开着时 dump 带 `varpitch_rev`。
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from . import end_absorb as ea
from . import seam as _seam

#: 判据一改就加一：只让开了 `col_varpitch` 的书判过期（不进 code_deps，同 END_ABSORB_REV）。
VARPITCH_REV = 1

#: 变距格网最少连续正文字格数（太短的列中位字距不稳，不试变距 DP）。
MIN_CELLS = 6

#: 格高相对本列中位字距 `hm` 的软约束范围与搜索硬范围。
H_MIN_RATIO = 0.80
H_MAX_RATIO = 1.25
HARD_MIN_RATIO = 0.65
HARD_MAX_RATIO = 1.45

#: 相邻两格高比 `max(h_k/h_{k-1}, h_{k-1}/h_k)` 的软上限。
ADJ_MAX_RATIO = 1.25

#: 代价权重。
PITCH_QUAD_W = 3.0
ADJ_QUAD_W = 1.5
OUT_RANGE_PENALTY = 12.0
ADJ_OUT_PENALTY = 12.0
INK_LINE_W = 6.0
CUT_CROSS_W = 4.0
EMPTY_CELL_PENALTY = 8.0
EMPTY_INK_TH = 0.03

#: 首末锚定行墨判定阈值。
HEAD_TAIL_INK_LO = 0.02
HEAD_TAIL_RUN = 2
HEAD_EXT_MAX_RATIO = 1.0
TAIL_EXT_MAX_RATIO = 1.0
HEAD_SHRINK_MAX_RATIO = 0.5
TAIL_SHRINK_MAX_RATIO = 0.5

#: 锚定后平均格高相对 `hm` 的合理范围（超出则放弃，避免锁到污渍／版框带）。
ANCHOR_PITCH_MIN = 0.72
ANCHOR_PITCH_MAX = 1.38

#: 连通块切割量归一化系数（占 `hm * W_body` 的比例）。
CUT_NORM_SCALE = 0.08

#: 最小有效位移门槛（相对 `period`）：所有内部线变动都小于此值视为未移动。
MIN_MOVE_RATIO = 0.04


def _cell_attr(cell, name: str, default=None):
    if isinstance(cell, dict):
        return cell.get(name, default)
    return getattr(cell, name, default)


def _body_slice(cells: Sequence) -> tuple[int, int] | None:
    """检查列是否适合变距格网，并返回连续正文字格在排序后的下标区间 `[s, e)`。

    排除：含夹注（`jiazhu_*` / `sub`）、含抬头格（`raised`）、非连续正文块（中间夹空格）、
    正文字格数少于 `MIN_CELLS`。
    """
    cs = sorted(cells, key=lambda c: float(_cell_attr(c, "y0", 0.0)))
    if not cs:
        return None
    char_idx: list[int] = []
    for i, c in enumerate(cs):
        kind = _cell_attr(c, "kind", "char")
        sub = _cell_attr(c, "sub", None)
        raised = bool(_cell_attr(c, "raised", False))
        if sub or raised:
            return None
        if kind == "char":
            char_idx.append(i)
        elif kind != "blank":
            return None
    if len(char_idx) < MIN_CELLS:
        return None
    s, e = char_idx[0], char_idx[-1] + 1
    if e - s != len(char_idx):
        return None
    return s, e


def is_eligible_column(cells: Sequence, flags: Sequence[str] = ()) -> bool:
    """该列是否符合变距格网候选的前提（纯正文连续字块、无夹注/抬头/职名/人钉）。"""
    if any(str(f).startswith(("roster", "header_ref", "jiazhu", "manual", "straddle")) for f in flags):
        return False
    return _body_slice(cells) is not None


def _content_window(w: int, content_x: tuple[float, float] | None) -> tuple[int, int]:
    """内容窗口 `[xa, xb)`（复用 `end_absorb.X_MARGIN`）。"""
    if content_x is not None and len(content_x) == 2:
        x0, x1 = float(content_x[0]), float(content_x[1])
        span = x1 - x0
        if span >= 16:
            xa = max(0, int(x0 + ea.X_MARGIN * span))
            xb = min(w, int(x1 - ea.X_MARGIN * span))
            if xb > xa:
                return xa, xb
    xa = max(0, int(w * ea.X_MARGIN))
    xb = min(w, int(w * (1.0 - ea.X_MARGIN)))
    if xb <= xa:
        return 0, w
    return xa, xb


def _find_ink_edge(prof_raw: np.ndarray, lo: int, hi: int, *, from_top: bool) -> int | None:
    """在 `[lo, hi)` 内找首／末非版框带（`< BAND_FRAC`）的字墨行。"""
    h = len(prof_raw)
    lo = max(0, int(lo))
    hi = min(h, int(hi))
    if hi <= lo:
        return None
    seq = range(lo, hi) if from_top else range(hi - 1, lo - 1, -1)
    run = 0
    first_y: int | None = None
    for y in seq:
        v = float(prof_raw[y])
        if HEAD_TAIL_INK_LO < v < ea.BAND_FRAC:
            if run == 0:
                first_y = y
            run += 1
            if run >= HEAD_TAIL_RUN:
                return first_y
        elif v >= ea.BAND_FRAC:
            run = 0
            first_y = None
        else:
            run = 0
            first_y = None
    return first_y


def anchor_span(
    ink: np.ndarray,
    head_cell,
    tail_cell,
    hm: float,
    prof_raw: np.ndarray,
    *,
    n_cells: int,
) -> tuple[int, int] | None:
    """复用 `end_absorb.overrun_len` 与行墨锚定连续正文段的首末 `y`。

    - 框外紧邻有连续字墨（非版框带、且长度 `<= 1.0 * hm`）时向外延框吸收；
    - 框内端头全空时向内收到首个字墨行（最多收 `0.5 * hm`）；
    - 若锚定后平均格高超出 `[ANCHOR_PITCH_MIN, ANCHOR_PITCH_MAX] * hm`，返回 `None`。
    """
    h, _w = ink.shape
    y0_cur = float(_cell_attr(head_cell, "y0"))
    y1_head = float(_cell_attr(head_cell, "y1"))
    x0_head = float(_cell_attr(head_cell, "x0"))
    x1_head = float(_cell_attr(head_cell, "x1"))

    y0_tail = float(_cell_attr(tail_cell, "y0"))
    y1_cur = float(_cell_attr(tail_cell, "y1"))
    x0_tail = float(_cell_attr(tail_cell, "x0"))
    x1_tail = float(_cell_attr(tail_cell, "x1"))

    # 首端：先看框外紧邻连续墨
    e_head = ea.overrun_len(ink, x0_head, y0_cur, x1_head, y1_head, "head")
    if 0 < e_head <= HEAD_EXT_MAX_RATIO * hm:
        y_top = max(0, int(round(y0_cur)) - e_head - ea.PAD)
    else:
        edge = _find_ink_edge(
            prof_raw,
            int(round(y0_cur)),
            int(round(min(y1_head, y0_cur + HEAD_SHRINK_MAX_RATIO * hm))),
            from_top=True,
        )
        y_top = max(0, edge - ea.PAD) if edge is not None else max(0, int(round(y0_cur)))

    # 尾端：先看框外紧邻连续墨
    e_tail = ea.overrun_len(ink, x0_tail, y0_tail, x1_tail, y1_cur, "tail")
    if 0 < e_tail <= TAIL_EXT_MAX_RATIO * hm:
        y_bot = min(h, int(round(y1_cur)) + e_tail + ea.PAD)
    else:
        # 漂出整格时末格下沿可能恰好落在倒数第二字与末字之间的白缝里（gap > ea.GAP）：
        # 在 [y1_cur, y1_cur + 1.3*hm] 内找首个成字高度的连续墨块（隔着版框带就不跨）
        y_ext = _find_detached_tail_glyph(prof_raw, int(round(y1_cur)), hm)
        if y_ext is not None:
            y_bot = min(h, y_ext + ea.PAD + 1)
        else:
            edge = _find_ink_edge(
                prof_raw,
                int(round(max(y0_tail, y1_cur - TAIL_SHRINK_MAX_RATIO * hm))),
                int(round(y1_cur)),
                from_top=False,
            )
            y_bot = min(h, edge + ea.PAD + 1) if edge is not None else min(h, int(round(y1_cur)))

    if y_bot <= y_top + n_cells * 2:
        return None
    avg_h = (y_bot - y_top) / float(n_cells)
    if not (ANCHOR_PITCH_MIN * hm <= avg_h <= ANCHOR_PITCH_MAX * hm):
        return None
    return y_top, y_bot


def _find_detached_tail_glyph(prof_raw: np.ndarray, y1_cur: int, hm: float) -> int | None:
    """在 `y1_cur` 下方白缝后寻找单个完整漂出的末字下沿（遇到版框带即停）。

    条件：
    - 白缝宽度 `<= 0.5 * hm`；
    - 墨块高度落在 `[0.4 * hm, 1.25 * hm]`（排除墨点碎屑和大片污渍）；
    - 总外延 `<= 1.3 * hm`（只补「漂出约一格」）。
    """
    h = len(prof_raw)
    if y1_cur < 0 or y1_cur >= h or hm <= 0:
        return None
    gap_lim = int(round(0.5 * hm))
    ext_lim = min(h, y1_cur + int(round(1.3 * hm)))
    # 跳过开头白缝，遇版框带立即放弃
    y = y1_cur
    while y < min(ext_lim, y1_cur + gap_lim + 1):
        v = float(prof_raw[y])
        if v >= ea.BAND_FRAC:
            return None
        if v > HEAD_TAIL_INK_LO:
            break
        y += 1
    else:
        return None
    if y >= ext_lim:
        return None
    g_start = y
    g_end = y
    blank_run = 0
    while y < ext_lim:
        v = float(prof_raw[y])
        if v >= ea.BAND_FRAC:
            break
        if v > HEAD_TAIL_INK_LO:
            g_end = y
            blank_run = 0
        else:
            blank_run += 1
            if blank_run > ea.GAP:
                break
        y += 1
    gh = g_end - g_start + 1
    if 0.4 * hm <= gh <= 1.25 * hm:
        return g_end
    return None


def boundary_cost_profile(ink_body: np.ndarray, hm: float) -> tuple[np.ndarray, np.ndarray]:
    """计算逐行平滑墨密度与边界总代价（行墨密度 + `seg.seam.cut_cost_profile` 穿笔代价）。"""
    h, w = ink_body.shape
    prof_raw = ink_body.mean(axis=1).astype(np.float64)
    if h >= 5:
        prof = np.convolve(prof_raw, np.ones(5, dtype=np.float64) / 5.0, mode="same")
    else:
        prof = prof_raw.copy()
    min_area = max(6, int(0.002 * max(1, w) * max(1.0, hm)))
    cut_raw = _seam.cut_cost_profile(ink_body.astype(bool), max_h=1.5 * hm, min_area=min_area)
    scale = max(1.0, CUT_NORM_SCALE * max(1.0, hm) * max(1, w))
    cut_norm = cut_raw[:h] / scale
    bnd_cost = INK_LINE_W * prof + CUT_CROSS_W * cut_norm
    return prof_raw, bnd_cost


def solve_varpitch_dp(
    prof_raw: np.ndarray,
    bnd_cost: np.ndarray,
    y_top: int,
    y_bot: int,
    n_cells: int,
    hm: float,
    *,
    step: int | None = None,
) -> list[float] | None:
    """带相邻格高比软约束的列内变距 DP，返回升序 `n_cells + 1` 条格界 y。

    状态为 `(n, j, d_idx)`：第 `n` 格终点落在网格点 `ys[j]` 且本格高度步长为 `ds[d_idx]`。
    """
    if n_cells < 1 or hm <= 0 or y_bot <= y_top + n_cells * 2:
        return None
    if step is None:
        step = max(2, min(4, int(round(hm / 30.0))))
    step = max(1, int(step))
    ys = np.arange(int(y_top), int(y_bot) + 1, step, dtype=np.int64)
    m = len(ys)
    if m < n_cells + 1:
        return None

    h_len = len(prof_raw)
    d_lo = max(1, int(np.floor(HARD_MIN_RATIO * hm / step)))
    d_hi = max(d_lo, int(np.ceil(HARD_MAX_RATIO * hm / step)))
    ds = np.arange(d_lo, d_hi + 1, dtype=np.int64)
    nd = len(ds)
    hs = (ds * step).astype(np.float64)
    ratios = hs / float(hm)

    # 单格高代价：软约束 [H_MIN_RATIO, H_MAX_RATIO] 内轻二次惩罚，超出重罚
    excess = np.maximum(0.0, H_MIN_RATIO - ratios) + np.maximum(0.0, ratios - H_MAX_RATIO)
    h_cost = PITCH_QUAD_W * (ratios - 1.0) ** 2 + np.where(
        excess > 0.0,
        OUT_RANGE_PENALTY * (1.0 + (excess / 0.15) ** 2),
        0.0,
    )

    # 相邻格高比代价：max(h_k/h_{k-1}, h_{k-1}/h_k) <= ADJ_MAX_RATIO，超出重罚
    adj_r = np.maximum(hs[:, None] / hs[None, :], hs[None, :] / hs[:, None])
    adj_excess = np.maximum(0.0, adj_r - ADJ_MAX_RATIO)
    adj_pen = ADJ_QUAD_W * (np.log(adj_r) ** 2) + np.where(
        adj_excess > 0.0,
        ADJ_OUT_PENALTY * (1.0 + (adj_excess / 0.15) ** 2),
        0.0,
    )

    ys_clip = np.clip(ys, 0, h_len - 1)
    bc = bnd_cost[ys_clip]
    cum_ink = np.concatenate([[0.0], np.cumsum(prof_raw, dtype=np.float64)])
    ys_cum = np.clip(ys, 0, h_len)
    ci = cum_ink[ys_cum]

    INF = 1e18
    dp_prev = np.full((m, nd), INF, dtype=np.float64)
    back = np.full((n_cells + 1, m, nd), -1, dtype=np.int16)

    # n = 1：从网格起点 j = 0 出发
    for k, d in enumerate(ds):
        if d >= m:
            continue
        mean_ink = (ci[d] - ci[0]) / max(1.0, float(ys[d] - ys[0]))
        emp = EMPTY_CELL_PENALTY if mean_ink < EMPTY_INK_TH else 0.0
        b_pen = bc[d] if n_cells > 1 else 0.0
        dp_prev[d, k] = h_cost[k] + b_pen + emp

    # n = 2..n_cells
    for n in range(2, n_cells + 1):
        dp_curr = np.full((m, nd), INF, dtype=np.float64)
        is_last = n == n_cells
        for k, d in enumerate(ds):
            if d >= m:
                continue
            # 对每个前驱位置 i，找最佳前驱高度下标 p
            combined = dp_prev[: m - d, :] + adj_pen[:, k][None, :]
            best_p = np.argmin(combined, axis=1)
            best_val = combined[np.arange(m - d), best_p]
            mean_ink = (ci[d:] - ci[: m - d]) / max(1.0, float(d * step))
            emp = np.where(mean_ink < EMPTY_INK_TH, EMPTY_CELL_PENALTY, 0.0)
            b_pen = 0.0 if is_last else bc[d:]
            vals = best_val + h_cost[k] + b_pen + emp
            valid = best_val < INF * 0.5
            dp_curr[d:, k] = np.where(valid, vals, INF)
            back[n, d:, k] = np.where(valid, best_p, -1)
        dp_prev = dp_curr

    # 回溯终点：取最后一个网格点 ys[m - 1]
    j_end = m - 1
    k_end = int(np.argmin(dp_prev[j_end, :]))
    if not np.isfinite(dp_prev[j_end, k_end]) or dp_prev[j_end, k_end] >= INF * 0.5:
        return None

    pts = [float(y_bot)]
    j = j_end
    k = k_end
    for n in range(n_cells, 1, -1):
        p = int(back[n, j, k])
        if p < 0:
            return None
        j -= int(ds[k])
        if j <= 0:
            return None
        pts.append(float(ys[j]))
        k = p
    if j != int(ds[k]):
        return None
    pts.append(float(y_top))
    pts.reverse()
    if any(b <= a for a, b in zip(pts, pts[1:])):
        return None
    return pts


def propose_varpitch_bounds(
    img: np.ndarray,
    cells: Sequence,
    period: float,
    *,
    content_x: tuple[float, float] | None = None,
    flags: Sequence[str] = (),
    step: int | None = None,
) -> list[float] | None:
    """为符合条件的列生成变距格网候选边界（含原空白格界，总长 `len(cells) + 1`）。

    不可用或未显著移动时返回 `None`。
    """
    if period <= 0 or img is None or not is_eligible_column(cells, flags):
        return None
    cs = sorted(cells, key=lambda c: float(_cell_attr(c, "y0", 0.0)))
    sl = _body_slice(cs)
    if sl is None:
        return None
    s, e = sl
    body = cs[s:e]
    n_body = len(body)

    gray = img if img.ndim == 2 else img.mean(axis=2)
    h, w = gray.shape[:2]
    if h < n_body * 4 or w < 10:
        return None

    hs = [float(_cell_attr(c, "y1")) - float(_cell_attr(c, "y0")) for c in body]
    hm = float(np.median(hs))
    if not (0.6 * period <= hm <= 1.4 * period):
        hm = float(period)

    ink = ea.ink_mask(gray)
    xa, xb = _content_window(w, content_x)
    ink_body = ink[:, xa:xb]
    prof_raw, bnd_cost = boundary_cost_profile(ink_body, hm)

    span = anchor_span(ink, body[0], body[-1], hm, prof_raw, n_cells=n_body)
    if span is None:
        return None
    y_top, y_bot = span
    body_bounds = solve_varpitch_dp(prof_raw, bnd_cost, y_top, y_bot, n_body, hm, step=step)
    if body_bounds is None or len(body_bounds) != n_body + 1:
        return None

    # 若新边界相对现选几乎没动，无需白跑重切
    old_bounds = [float(_cell_attr(body[0], "y0"))] + [float(_cell_attr(c, "y1")) for c in body]
    max_move = max(abs(a - b) for a, b in zip(old_bounds, body_bounds))
    if max_move < MIN_MOVE_RATIO * period:
        return None

    # 拼回列端空白格的原界，保证新界严格递增
    head_bounds = [float(_cell_attr(c, "y0")) for c in cs[:s]]
    tail_bounds = [float(_cell_attr(c, "y1")) for c in cs[e:]]
    if head_bounds and body_bounds[0] <= head_bounds[-1]:
        return None
    if tail_bounds and tail_bounds[0] <= body_bounds[-1]:
        return None
    full = head_bounds + body_bounds + tail_bounds
    if len(full) != len(cs) + 1:
        return None
    if any(b <= a for a, b in zip(full, full[1:])):
        return None
    return full


def should_replace(
    cur_score: tuple[int, int, int, int],
    new_score: tuple[int, int, int, int],
) -> bool:
    """变距格网选用规则（严格守卫好列）：

    `score = (坏格=劈字+违表, 劈字, 格高不匀, 穿字)`。
    只有当**现选自己有坏格或穿字**，且**新候选四项都不比现选差**（并至少一项严格更好）时才返回 `True`。
    """
    if cur_score[0] <= 0 and cur_score[3] <= 0:
        return False
    return all(n <= c for n, c in zip(new_score, cur_score)) and new_score < cur_score
