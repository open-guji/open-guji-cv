"""嵌套小注并格（2026-12-04，CV2，脉经第 2 册）：一个整宽 char 格里装了 ≥3 个半尺寸小字，基线没拆。

两种长相（同一族）：
- 2×2：右列「一／本」、左列「玄／不」（脉经 2 册 69:5 第 13 格）；
- 1×2：左列一个小字（占大半格高）、右列两个小字上下叠（「一／作」，段尾「一作某」，74:10、75:3），或左右互换。

判据（`find`，只看一格的墨图，阈值一律按格高／格宽的百分比）：
1. 格中段（33%–67% 宽）有一条竖向白缝（每列墨 ≤ `V_TOL`×格高，宽 ≥ `V_GAP`×格宽）；
2. 缝两侧各按行投影切成被横向白带（≥ `R_GAP`×格高）隔开的块，每侧 1–2 块，全格共 3–4 块；
3. 每块高度 ≤ `H_MAX`×格高（半尺寸小字；整字偏旁几乎总有一块通高）。

只靠几何会把「病、六、二、一」之类整字误认（左右结构的整字、扁的字，全册 46 格）。调用方再用格类型分类器
`jiazhu_net` 的「大字」概率把关：真嵌套格是 0.16／0.36／0.87，所有整字误报都 ≥ 0.97（`P_BIG_MAX` 取 0.95），故本功能要求 `jiazhu_net` 开着。

发格复用 `row_boundaries` 的 `split_groups`（row_split 同一机制）：一格拆成 jiazhu_a（右）／jiazhu_b（左）半格，每侧各自的行界，
格数 +1（2×2 与 1×2 都是两行），后面格号顺延。切线取两块之间白带里最靠近格中点的位置（每个小字占半格），留 `CUT_MARGIN`×格高（1%）。
"""
from __future__ import annotations

import numpy as np

V_TOL = 0.035        # 竖缝：每列墨 ≤ 此比例×格高 算白（缝里常有「一」横画探进来，2% 会漏 75:3）
V_GAP = 0.015        # 竖缝最小宽度（×格宽）
R_TOL = 0.012        # 行投影：每行墨 ≤ 此比例×半格宽 算白
R_GAP = 0.06         # 块间横向白带最小高度（×格高）
H_MAX = 0.74         # 每块最大高度（×格高）
CUT_MARGIN = 0.01    # 切线离下一块墨的余量（×格高）
P_BIG_MAX = 0.95     # 调用方用：分类器判「大字」概率高于此不收
MIN_INK = 400        # 整格墨点数下限（排除空格）


def _longest_run(mask: np.ndarray, lo: int, hi: int):
    best = None
    i = lo
    while i < hi:
        if mask[i]:
            j = i
            while j < hi and mask[j]:
                j += 1
            if best is None or j - i > best[1] - best[0]:
                best = (i, j)
            i = j
        else:
            i += 1
    return best


def _pieces(rp: np.ndarray, tol: int, gmin: int) -> list[tuple[int, int]]:
    ys = np.where(rp > tol)[0]
    if len(ys) == 0:
        return []
    out, t, last = [], int(ys[0]), int(ys[0])
    for y in ys[1:]:
        if y - last - 1 >= gmin:
            out.append((t, last + 1))
            t = int(y)
        last = int(y)
    out.append((t, last + 1))
    return out


def find(ink: np.ndarray):
    """一格墨图（bool，高×宽）→ `(cx, cuts_a, cuts_b)` 或 None。cx 是竖缝中心（格内 x），cuts_a／cuts_b 是右列／左列的行界
    （格内 y，含 0 与格高；一块＝`[0, h]`，两块＝`[0, 切线, h]`）。"""
    h, w = ink.shape
    if h < 8 or w < 8 or int(ink.sum()) < MIN_INK:
        return None
    cp = ink.sum(axis=0)
    g = _longest_run(cp <= max(1, int(round(V_TOL * h))), int(0.33 * w), int(0.67 * w))
    if g is None or g[1] - g[0] < max(2, V_GAP * w):
        return None
    cx = (g[0] + g[1]) // 2
    tol_r = max(1, int(round(R_TOL * w)))
    gmin = max(2, int(R_GAP * h))
    sides = {"b": _pieces(ink[:, :cx].sum(axis=1), tol_r, gmin), "a": _pieces(ink[:, cx:].sum(axis=1), tol_r, gmin)}
    na, nb = len(sides["a"]), len(sides["b"])
    if not na or not nb or not (3 <= na + nb <= 4) or max(na, nb) > 2:
        return None
    if any(b - t > H_MAX * h for ps in sides.values() for t, b in ps):
        return None
    cuts = {}
    for sub, ps in sides.items():
        if len(ps) == 1:
            cuts[sub] = [0.0, float(h)]
        else:
            lo, hi = ps[0][1], ps[1][0]
            c = min(max(h / 2.0, lo), hi - CUT_MARGIN * h)
            cuts[sub] = [0.0, float(max(c, lo)), float(h)]
    return cx, cuts["a"], cuts["b"]
