"""表格页格内切字（CV2；2026-12-22 起，12-27 改为整竖栏一起定短行）。由步骤 `table_chars` 调，缺省关。

输入：原图灰度 + CV1 的 `table_grid`（doc/formats/table_grid.md，右上原点，strips[].cells[].quad）。
输出：每格的短行（含空行、正文／注）和字框（原图右上原点）、读序、字号（下游用全整数 col_id／slot_id，key 只作展示）、位置指纹 fp（整页归一化、右上原点）。

做法（逐页量过汉书 05–11、史記 12 的叠图，见 ai-team domain/CV/A22/表册页格内切字-2026-12-22/）：
1. 墨 = free_blocks.ink_mask（局部背景中值，同自由版式）。
2. 格边带（quad 边内外各 band px）里去细长线残段；整格内再去长 ≥ rule_len、厚 < rule_thick、斜 ≤ ±2% 的直线（横、竖）。
   **不依赖 CV1 的线是否齐**：漏检的横线、点线、短虚线都在这里被抹；字的粗笔画保留。
3. 格 quad 内缩 inset，去碎点。
4. 估字身 em：先用空白切出的近方块的边长中位数，切完再按正文字框重估，最多 EM_ROUNDS 轮。
5. 定短行（`lanes.find_lines`）：表头横栏各格一组，其余按竖栏分组，同组各格一起定大字首行和行的位置。
6. 一条短行切成字：`impl/seg_block.segment_block`，与版式无关，只要墨图、短行和字身。
7. 丢杂物（细长贴边条、竖线残段）；页级：被格线劈成两块、都贴格边的字并回（cross）。
8. 分正文和注（`lanes.note_lines`），再按整栏行距编短行号、认空行（`lanes.number_lines`）。
9. 读序：短行（右→左）、行内自上而下。

长度阈值一律写成「半页宽（W/2）的百分比」、面积阈值写成「半页宽平方的万分比」（Sheldon 12-02：不写死 px），页宽 1788 时 1% 半页宽 = 8.94px；短行、切字的阈值一律是行距、字身的倍数。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import cv2
import numpy as np

from ...core.table_cols import strip_at, table_col_id
from ..free.free_blocks import drop_specks, ink_mask
from ..seg_block import Lane, segment_block
from . import one_char
from .cell_layout import arrange, candidates, drop_bars, pick, restack, unsure
from .lanes import (
    CellInk,
    Line,
    drop_remnants,
    find_lines,
    main_size,
    note_lines,
    number_lines,
)
from .reader import read as read_chars, recut_cells

Box = tuple[int, int, int, int]      # x0, y0, x1, y1（左上原点，半开）


@dataclass
class TableCutParams:
    # 长度类参数一律是「半页宽（W/2）的百分比」，面积类是「半页宽平方的万分比」（Sheldon 12-02：不写死 px）。
    # 括号里的 px 只是页宽 1788（汉书文渊阁扫描，半页宽 894）下的折算，供对照。
    touch_dist: float = 0.3356   # 笔画离格边 ≤ 此算贴边（3px）
    hl_pad: float = 0.2237       # 按 strip.hl 抹线：线宽外再各加（2px）
    hl_occ_only: bool = False    # 抹线只抹 hl[].occ 区间
    hl_occ_pad: float = 0.2237   # occ 区间两端各放宽（2px）
    hl_gap: float = 0.3356       # 抹线上下检查有无笔画的距离（3px）
    hl_min_gap: float = 6.0      # band 带里 hl 的相邻间距中位数小于它（半页宽 %，≈54px，小于一个字身）＝密排字列里的假横线，整带不抹；0＝不判（旧行为）
    link_x: float = 0.5593  # 横向空档 ≥ 此值才算字间 （5px）
    link_y: float = 0.2237  # 纵向空档 ≥ 此值才算字间 （2px）
    min_area: float = 0.3128  # 碎点面积下限 （25px²）
    win_pad: float = 1.3423  # 取窗：quad 外接框外多取几 px（去线残段要看见格外一点） （12px）
    band: float = 1.5660  # 格边带宽（去贴边细长线残段） （14px）
    band_len: float = 2.3490  # 带内水平／竖直细长线最短长度 （21px）
    band_thick: float = 1.0067  # 带内细线最大厚度 （9px）
    rule_len: float = 16.7785  # 整格内长直线最短长度（半页宽的 17%） （150px）
    rule_thick: float = 1.2304  # 厚度 ≥ 此值的是字的粗笔画，不当线 （11px）
    rule_slopes: tuple = (-0.02, -0.01, 0.0, 0.01, 0.02)
    inset: float = 0.7830  # quad 内缩（内缩核边长） （7px）
    part_gap: float = 0.12       # 上下部件并字：间隙 ≤ 此 × 字宽
    part_hw: float = 1.35        # 并字后高/宽上限
    part_ov: float = 0.6         # 并字：横向重叠占窄者比例下限
    em_min: float = 2.7964  # 估字身用的叶子最小边 （25px）
    vedge_w: float = 1.6779      # 贴格边的竖向细条（竖线残段）：宽 ≤ 此、高 ≥ 1.8 × 宽、整页对齐成 ≥ vline_n 条的丢（15px）
    vline_dx: float = 0.6711     # 竖线残段：细竖条（宽 ≤ vedge_w、高 ≥ 1.8×宽）中心 x 相差 ≤ 此的 ≥ vline_n 条算同一条竖线（6px）
    vline_n: int = 3
    dash_h: float = 0.8949  # 虚线段：横向、厚 ≤ 此、长 ≥ dash_w、长宽比 ≥ 5（带窗里横向虚线一段一段被当字）。年数「一二三」的横画厚 10–12，不能删（12-22 抽 90 个被删框，厚 9–12 的都是真笔画） （8px）
    dash_w: float = 5.0336  # （45px）
    rim_h: float = 1.2304  # 紧贴版框的内框线段（离头栏上边、末栏下边 `rim_near` 以内）可以厚到这么多；年数的横画离得远些 （11px）
    rim_near: float = 3.1320  # （28px）
    dash_rim: float = 4.4743  # 头栏上边、末栏下边这么近的虚线段是内框线，直接去；别处要排成一行才去 （40px）
    cross_gap: float = 2.4609  # 跨格线并回：上下间隙上限 （22px）
    cross_gap_lr: float = 1.5660  # 左右间隙上限 （14px）
    cross_big: float = 1.8  # 跨线并回时，碎块任一边超过页内字框边长中位数的这个倍数就不并（碎块自己已是多字并块）
    cross_max: float = 1.2       # 并起来的长边 ≤ 此 × 正文字身才并
    cross_ov: float = 0.5        # 另一轴重叠占窄者比例下限
    signals: bool = True         # 每个字框附「可能切半」信号（sig）；只读，不改框
    edge_band: float = 0.2237    # 框边信号：框内四边各取这么宽的带看有没有墨（半页宽 %，2px）
    judge: str = ""              # 判官模型名（`one_char`）：给了就先出候选框、由判官挑，再定读序（`cell_layout`）；空＝先定短行再切字（`lanes`）
    reader: str = ""             # 小字形库名（`reader`）：判官切完，认不出是什么字的换切点再认；空＝不认。只跟着 `judge` 用
    pairs: str = "table_read_order_v1"     # 上一条用的连写计数（`read_order`）
    out_pad: float = 0.35        # 框外连通墨信号：取窗时框四周各放大这么多倍框边长


@dataclass
class TableChar:
    box: Box                     # 原图右上原点 (x0,y0,x1,y1)
    touch: bool = False          # 笔画贴着格边（可能是线劈开的字）
    cross: bool = False          # 由跨格线两块并回
    order: int = 0               # 格内读序（从 1）
    col: int = 0                 # 格内右起第几条短列（从 1）
    seq: int = 0                 # 列内自上而下第几字（从 1）
    key: str = ""                # tkey 展示用 t块.表格行.表格列-短行.序，不进下游字号
    col_id: int = 0              # 下游字号「页:列:序」的整数列（`core.table_cols.table_col_id`：块、表格行、表格列、短行；正文列号小于起点，不撞）
    slot_id: int = 0             # 下游字号的整数序＝列内自上而下序
    fp: tuple[float, float] = (0.0, 0.0)   # 字块中心相对整页的归一化坐标，整页归一化、右上原点（迁 u 用）
    note: bool = False           # 小注（注行，或正文转注那一行的后半）
    seg: int = 1                 # 格内第几段：竖栏正中间的大字（年数、侯名）和两边小字不连读，记 2（guji-format 12-表格 §3.1）
    sig: dict | None = None      # 「可能切半」信号（_half_signals）：gap_h／gap_v／hr_row／hr_col／edge／out，见 doc/formats/table_cells.md §2b


@dataclass
class TableCellCut:
    strip: int
    r: int | None                # CV1 格的 r（原始行号，只对账）
    kind: str                    # cell | band
    quad: list                   # 原图右上原点四角
    weak: bool
    tab: int = 1                 # 第几块表（右→左，从 1）
    row: int = 1                 # 表格行＝块内第几竖栏（右→左，从 1）
    tier: int = 1                # 表格列＝第几横栏（上→下，从 1）；空格也占号
    chars: list[TableChar] = field(default_factory=list)
    lines: list[dict] = field(default_factory=list)  # 短行（含空行）：{line, n 字数, kind: main|note|mixed|blank, note_from?}
    gap_solo: int = 0            # 有几处像空行、同栏没有别的格作证，没给空行号
    dropped: list = field(default_factory=list)     # [(原因, 框)]，只记被虚线规则单独删掉的框（原图右上原点），审计「一」误删用
    pin: str = ""                # 这格被人裁钉住时的事件号（`impl/table/pinned`）；钉住的格切分和字都听钉的，不记算法的结果


SMALL = (6, 0.5, 0.87)   # 一格至少这么多字、字身在全页的这两个倍数之间，照自己的字身重切
WORSE = 0.03             # 重切以后平均像字的程度掉过这么多，还用原来的
EM_ROUNDS, EM_OK = 3, 0.08   # 字身最多重估几轮；差不到这么多就不再重切


# ───────── 一维／二维小工具 ─────────

def _px(pct: float, W: int) -> int:
    """半页宽百分比 → 像素（至少 1）。"""
    return max(1, int(round(pct / 100.0 * W / 2.0)))


def _area_px(pct2: float, W: int) -> int:
    """半页宽平方的万分比 → 像素面积（至少 1）。"""
    return max(1, int(round(pct2 / 1e4 * (W / 2.0) ** 2)))


def _runs(v: np.ndarray, gap: int) -> list[tuple[int, int]]:
    idx = np.flatnonzero(v)
    if len(idx) == 0:
        return []
    out, a, p = [], int(idx[0]), int(idx[0])
    for i in idx[1:]:
        if i - p > gap:
            out.append((a, p + 1))
            a = int(i)
        p = int(i)
    out.append((a, p + 1))
    return out


def _tight(ink: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> Box | None:
    s = ink[y0:y1, x0:x1]
    if s.size == 0:
        return None
    xs, ys = np.flatnonzero(s.any(0)), np.flatnonzero(s.any(1))
    if len(xs) == 0:
        return None
    return (x0 + int(xs[0]), y0 + int(ys[0]), x0 + int(xs[-1]) + 1, y0 + int(ys[-1]) + 1)


def _xy(ink, x0, y0, x1, y1, gx, gy, out) -> None:
    """递归 XY 空白切；横向切右先、纵向切上先。"""
    t = _tight(ink, x0, y0, x1, y1)
    if t is None:
        return
    x0, y0, x1, y1 = t
    sub = ink[y0:y1, x0:x1]
    xr = _runs(sub.any(0), gx)
    if len(xr) > 1:
        for a, b in xr[::-1]:
            _xy(ink, x0 + a, y0, x0 + b, y1, gx, gy, out)
        return
    yr = _runs(sub.any(1), gy)
    if len(yr) > 1:
        for a, b in yr:
            _xy(ink, x0, y0 + a, x1, y0 + b, gx, gy, out)
        return
    out.append(t)


def _merge_parts(boxes: list[Box], p: TableCutParams) -> list[Box]:
    """同列上下相邻、间隙小、合起来仍近方的块并成一字（譽＝與＋言、益＝八＋皿）。"""
    boxes = sorted(boxes, key=lambda b: (b[0], b[1]))
    while True:
        for i, a in enumerate(boxes):
            for j, b in enumerate(boxes):
                if i == j or a[3] > b[1] + 2 or b[1] < a[3]:
                    continue                                   # 要 a 在 b 上方
                wa, wb = a[2] - a[0], b[2] - b[0]
                if min(a[2], b[2]) - max(a[0], b[0]) < p.part_ov * min(wa, wb):
                    continue
                w = max(wa, wb)
                if b[1] - a[3] > p.part_gap * w:
                    continue
                if (b[3] - a[1]) > p.part_hw * (max(a[2], b[2]) - min(a[0], b[0])):
                    continue
                boxes[i] = (min(a[0], b[0]), a[1], max(a[2], b[2]), b[3])
                boxes.pop(j)
                break
            else:
                continue
            break
        else:
            return boxes


# ───────── 去线 ─────────

STROKE_K = 0.6       # 横画平均至少这么多倍 `band_thick` 厚，才不当线
JOIN_K, OFF_K = 0.3, 0.35    # 连着字的横画（「王」「五」的末横）：平均厚过前一个倍数，又离格边远过后一个倍数，也不当线
LINE_OFF, LINE_SEEN = 0.5, 0.5        # 末横比左右露出来的格线靠里这么多倍厚；露出来的加起来至少有这一横的几成长
GO_ON = 0.4     # 断口两头高低差不到这么多倍厚，是同一条线
THIN_K, OVER_W, ALONE_K = 0.5, 0.3, 0.58      # 线平均不到这么多倍厚；外侧的线盖住这一横的几成；附近没有线的，这一横至少这么厚
NEAR_K, NEAR_OFF, NEAR_W = 3.0, 0.6, 0.5     # 没连着、隔开不到这么多倍厚处有字的（「三」「二」的末横）：离格边要更远，头上有字的要占这么宽

def _line_kernel(length: int, k: float, vertical: bool) -> np.ndarray:
    t = int(np.ceil(length * abs(k))) + 1
    ker = np.zeros((length, 2 * t + 1) if vertical else (2 * t + 1, length), np.uint8)
    d = int(round(k * length / 2))
    if vertical:
        cv2.line(ker, (t - d, 0), (t + d, length - 1), 1, 1)
    else:
        cv2.line(ker, (0, t - d), (length - 1, t + d), 1, 1)
    return ker


def _joined(b: np.ndarray, reg: np.ndarray, x: int, w: int, inside: np.ndarray, thick: int) -> bool:
    """这一横里侧连着别的笔画（或者紧挨着，像「三」的末横），又离格子的上边或下边有一段距离：是字的末横（头横）。线就在格边上。"""
    cols = np.flatnonzero(reg.any(0))
    first, last = reg.argmax(0)[cols], reg.shape[0] - 1 - reg[::-1].argmax(0)[cols]
    top, bot = inside.argmax(0)[cols], reg.shape[0] - 1 - inside[::-1].argmax(0)[cols]
    low = np.median(bot - last) < np.median(first - top)
    away, n = min(np.median(bot - last), np.median(first - top)), reg.shape[0]
    if away < thick * OFF_K:
        return False
    if b[np.clip(first - 3, 0, None) if low else np.clip(last + 3, None, n - 1), cols + x].any():
        return True
    d = int(NEAR_K * thick)
    beside = [b[max(0, f - d):max(0, f - 2), c].any() if low else b[t + 3:t + 1 + d, c].any() for f, t, c in zip(first, last, cols + x, strict=True)]
    return away >= NEAR_OFF * thick and float(np.mean(beside)) >= NEAR_W


def _goes_on(a: np.ndarray, ax: tuple[int, int], b: np.ndarray, bx: tuple[int, int], thick: int) -> bool:
    """两段横的断口挨着、高低也对得上：是同一条线断开的两截。"""
    left, right = ((a, ax), (b, bx)) if ax[0] < bx[0] else ((b, bx), (a, ax))
    end, start = left[1][0] + left[1][1], right[1][0]
    if not -thick < start - end <= NEAR_K * thick:
        return False
    ya, yb = (np.nonzero(m)[0].mean() for m in (left[0][:, max(0, end - thick):end], right[0][:, start:start + thick]))
    return abs(ya - yb) <= GO_ON * thick


def _last_strokes(ink: np.ndarray, poly: np.ndarray, length: int, longest: int, thick: int) -> np.ndarray:
    """贴着格子上下边、其实是字的末横（头横）的墨。同一条格线在它左右还露出几段，都比它更靠外：线在那儿，这一横就是字。
    格边定得偏里几个像素时，这一横有一部分在格外，也一并给回来。"""
    out = np.zeros(ink.shape, bool)
    b = np.ascontiguousarray(ink).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((1, length), np.uint8)), connectivity=8)
    parts = cv2.connectedComponentsWithStats(b, connectivity=8)[2][1:, :4]
    parts = parts[(parts[:, 3] <= 1.2 * thick) & (parts[:, 2] >= 1.5 * parts[:, 3])]
    mid = parts[:, 1] + parts[:, 3] / 2
    for i in range(1, n):
        x, y, w, h, area = st[i]
        rows = np.flatnonzero(poly[:, min(x + w // 2, poly.shape[1] - 1)]) if w <= longest and area >= JOIN_K * thick * w else ()
        if not len(rows):
            continue
        c = y + h / 2
        edge, inward = (rows[-1], -1) if rows[-1] - c < c - rows[0] else (rows[0], 1)
        if abs(c - edge) > 2 * thick:
            continue
        if any(_goes_on(lab == i, (x, w), lab == j, (st[j, 0], st[j, 2]), thick) for j in range(1, n) if j != i):
            continue
        side = parts[(np.maximum(parts[:, 0] - x - w, x - parts[:, 0] - parts[:, 2]) > 0) & (np.abs(mid - edge) <= 1.6 * thick)]
        if side[:, 2].sum() < LINE_SEEN * w:                # 左右看不见线：线整段在这一横外侧，或者这儿根本没印出线来
            over = np.minimum(st[:, 0] + st[:, 2], x + w) - np.maximum(st[:, 0], x)
            off = (c - st[:, 1] - st[:, 3] / 2) * inward / thick
            thin = (st[:, 4] <= THIN_K * thick * st[:, 2]) & (over > 0)
            beyond, within = (over[thin & (np.abs(d - 1.65) <= 0.85)].sum() >= OVER_W * w for d in (off, -off))
            wide = np.ptp(np.flatnonzero(poly[rows[len(rows) // 2]])) + 1
            alone = side[:, 2].sum() < 0.1 * w and area >= ALONE_K * thick * w and w <= 0.9 * wide
            if inward > 0 or within or not (beyond or alone):
                continue
            side = None
        near = b[max(0, y - int(NEAR_K * thick)):max(0, y - 2), x:x + w] if inward < 0 else b[y + h + 2:y + h + int(NEAR_K * thick), x:x + w]
        if near.any(0).mean() < LINE_SEEN / 2:              # 里侧紧挨着没有字
            continue
        if side is None or (c - np.median(np.repeat(side[:, 1] + side[:, 3] / 2, side[:, 2]))) * inward >= LINE_OFF * thick:
            out |= cv2.dilate((lab == i).astype(np.uint8), np.ones((5, 3), np.uint8)) > 0
    return out & ink


def _strokes(b: np.ndarray, length: int, longest: int, thick: int, inside: np.ndarray | None = None) -> np.ndarray:
    """横画：一横长 `length`–`longest`、平均厚过 `STROKE_K` × `thick`。粗细不匀的（「五」的末笔）只有几截够粗，按整横的平均量。
    `inside`：格子里面；给了，连着字又不在格边上的细横也算（`_joined`）。"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones((1, length), np.uint8)), connectivity=8)
    keep = (st[:, 2] <= longest) & (st[:, 4] >= STROKE_K * thick * st[:, 2])
    keep[0] = False
    if inside is not None:
        for i in np.flatnonzero(~keep & (st[:, 2] <= longest) & (st[:, 4] >= JOIN_K * thick * st[:, 2])):
            if not i:                                       # 底
                continue
            x, _, w, _ = st[i, :4]
            keep[i] = _joined(b, lab[:, x:x + w] == i, x, w, inside[:, x:x + w], thick)
    if keep.any():                                          # 同一高度左右不远还有扁的一段：是虚线、断线
        x, y, w, h = (cv2.connectedComponentsWithStats(b, connectivity=8)[2][1:, k] for k in range(4))
        flat = (h <= 1.2 * thick) & (w >= h) & (w >= 0.3 * length)
        for i in np.flatnonzero(keep):
            a, c, d, e = st[i, :4]
            gap = np.maximum(x - a - d, a - x - w)
            keep[i] = not (flat & (gap > 0) & (gap <= 2 * length) & (np.abs(y + h / 2 - c - e / 2) <= 0.6 * thick)).any()
    return keep[lab]


def _strip_band(ink: np.ndarray, poly: np.ndarray, band: int, length: int, thick: int, longest: int = 0) -> np.ndarray:
    """格边带里去细长线残段：长 ≥ length、垂直方向厚 ≤ thick 的横、竖线。粗细在整格的墨上量：「五」的末笔有一截在带里，只量那一截会当成线；
    格外的不算，不然粗版框探进格里的一点边也成了笔画。"""
    inner = cv2.erode(poly, np.ones((2 * band + 1, 2 * band + 1), np.uint8))
    b = np.ascontiguousarray(ink & (poly > 0) & (inner == 0)).astype(np.uint8)
    whole, out = np.ascontiguousarray(ink & (poly > 0)).astype(np.uint8), ink.copy()
    for lng_k, fat_k in (((1, length), (thick, 1)), ((length, 1), (1, thick))):
        lng = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones(lng_k, np.uint8))
        fat = cv2.dilate(cv2.morphologyEx(whole, cv2.MORPH_OPEN, np.ones(fat_k, np.uint8)), np.ones((3, 3), np.uint8))
        if longest and lng_k[0] == 1:
            fat |= cv2.dilate(_strokes(whole, length, longest, thick, poly > 0).astype(np.uint8), np.ones((3, 3), np.uint8))
        lines = cv2.dilate(((lng > 0) & (fat == 0)).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        out &= ~lines
    return out


def _strip_rules(ink: np.ndarray, length: int, thick: int, slopes: tuple) -> np.ndarray:
    """整格内去细而长的直线（横、竖，斜 ±2% 内）：长 ≥ length、厚 < thick。字的粗笔画保留。"""
    b = np.ascontiguousarray(ink).astype(np.uint8)
    if b.shape[0] < 3 or b.shape[1] < 3 or not b.any():
        return ink
    fat = cv2.dilate(cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (thick, thick))),
                     np.ones((5, 5), np.uint8))
    rules = np.zeros_like(b)
    for vert in (False, True):
        if (b.shape[1] if not vert else b.shape[0]) < length:
            continue
        for k in slopes:
            ker = _line_kernel(length, k, vert)
            if ker.shape[0] > b.shape[0] or ker.shape[1] > b.shape[1]:
                continue
            rules |= cv2.morphologyEx(b, cv2.MORPH_OPEN, ker)
    rules = cv2.dilate(rules, np.ones((3, 3), np.uint8))
    rules &= (1 - fat)
    return ink & ~(rules > 0)


# ───────── 一格 ─────────

def _clean_cell(ink: np.ndarray, poly: np.ndarray, p: TableCutParams, W: int) -> np.ndarray:
    """窗内一格的墨：去格边带里的细线残段、格内长直线，按 quad 内缩，去碎点。`poly`＝窗内格掩膜（0/1）。"""
    S = lambda v: _px(v, W)
    sub = _strip_band(ink, poly, S(p.band), S(p.band_len), S(p.band_thick), S(p.rule_len))
    sub = _strip_rules(sub, S(p.rule_len), S(p.rule_thick), p.rule_slopes)
    sub = np.ascontiguousarray(sub & (_inset(poly, p, W) > 0) | _last_strokes(ink, poly, S(p.band_len), S(p.rule_len), S(p.band_thick)))
    return drop_specks(sub, _area_px(p.min_area, W)) if sub.any() else sub


def _inset(poly: np.ndarray, p: TableCutParams, W: int) -> np.ndarray:
    k = _px(p.inset, W) | 1
    return cv2.erode(poly, np.ones((k, k), np.uint8))


def _drop_dashes(sub: np.ndarray, p: TableCutParams, W: int, frame: tuple[np.ndarray | None, np.ndarray | None] | None = None
                 ) -> tuple[np.ndarray, list[Box]]:
    """格里横向虚线的一段一段（薄、长）：去掉并返回各段的框。「一」厚过 `dash_h`，不会当虚线；「三」的末笔有时薄得和虚线一样，
    所以分地方：`frame`＝(头一栏的上边, 末一栏的下边) 在窗里逐列的 y（不是头尾栏的给 None），离它们 `dash_rim` 以内的是内框线；
    别处要好几段排成一行（漏检的横栏线）才算。`frame` 不给（没定出横栏的带）时不分地方，都去。"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(sub.astype(np.uint8), connectivity=8)
    x, y, w, h = (st[:, k] for k in range(4))
    long = (w >= _px(p.dash_w, W)) & (w >= 5 * h)
    long[0] = False
    bad = long & (h <= _px(p.dash_h, W))
    if frame is not None and long.any():
        cx, cy = x + w // 2, y + h / 2
        off = np.min([np.full(n, np.inf), *(np.abs(cy - e[np.clip(cx, 0, len(e) - 1)]) for e in frame if e is not None)], axis=0)
        rim = bad & (off <= _px(p.dash_rim, W)) | long & (h <= _px(p.rim_h, W)) & (off <= _px(p.rim_near, W))
        bad |= rim
        for i in np.flatnonzero(bad & ~rim):
            row = bad & (np.abs(cy - cy[i]) <= _px(p.dash_h, W) + 0.02 * np.abs(cx - cx[i]))
            if row.sum() >= 3 and w[row].sum() >= 0.15 * sub.shape[1]:
                rim[row] = True
        bad &= rim
    return (sub & ~bad[lab] if bad.any() else sub), [(int(x[i]), int(y[i]), int(x[i] + w[i]), int(y[i] + h[i])) for i in np.flatnonzero(bad)]


def _leaf_sizes(sub: np.ndarray, p: TableCutParams, W: int, square: bool = True) -> list[int]:
    """一格里空白切得开的块的边长：估字身的初值用。`square`：只要近方的（像一个字的）。"""
    raw: list[Box] = []
    _xy(sub, 0, 0, sub.shape[1], sub.shape[0], _px(p.link_x, W), _px(p.link_y, W), raw)
    return [max(x1 - x0, y1 - y0) for x0, y0, x1, y1 in _merge_parts(raw, p)
            if (not square or 0.7 <= (x1 - x0) / (y1 - y0) <= 1.4) and max(x1 - x0, y1 - y0) >= _px(p.em_min, W)]


@dataclass
class _Work:
    """切一格要用的窗和中间结果。"""
    rec: TableCellCut
    sub: np.ndarray              # 窗内去线后的墨
    mask: np.ndarray             # 窗内格掩膜（内缩后）
    X0: int
    Y0: int
    xr: np.ndarray               # 逐行：竖栏右线的 x（窗坐标）
    top: int                     # 格上下边（窗坐标）、格宽
    bot: int
    width: int
    ci: CellInk | None = None

    def flat(self, sub: np.ndarray) -> np.ndarray:
        """拉直成 高 × 离右线的距离 u。"""
        h, w = sub.shape
        u = np.arange(w)
        xx = self.xr[:, None] - u[None, :]
        ok = (xx >= 0) & (xx < w)
        return sub[np.arange(h)[:, None], np.clip(xx, 0, w - 1)] & ok


def _cut_lines(work: list[_Work], em: float, p: TableCutParams, W: int) -> None:
    """一块表：定短行、切字，写进各格的 `rec.chars`（框仍是原图左上原点；`TableChar.col` 先记第几条 `Line`）。"""
    for w in work:
        U = drop_remnants(w.flat(w.sub), em, w.top, w.bot, w.width, _px(p.band, W), _px(p.band_thick, W))
        w.ci = CellInk(w.rec.tab, w.rec.row, w.rec.tier, U, w.Y0, w.xr + w.X0, width=w.width)
    if p.judge:
        _cut_judged(work, em, p, W)
        return
    find_lines([w.ci for w in work], em)
    for w in work:
        w.rec.chars = []
        if not w.ci.lines:
            continue
        lanes = [Lane(np.full(len(w.xr), ln.u0), np.full(len(w.xr), ln.u1 - 1), i, ln.em, ln.rows) for i, ln in enumerate(w.ci.lines, 1)]
        dt = cv2.distanceTransform(w.mask, cv2.DIST_L2, 3)
        over = [] if w.ci.mid is None else lanes[-1:]              # 压在小字短行上的大字，墨另放一张，分开切
        got = [(w.ci.U, c) for c in segment_block(w.ci.U, lanes[:len(lanes) - len(over)], em=em)]
        got += [(w.ci.mid, c) for c in segment_block(w.ci.mid, over, em=em)] if over else []
        for U, c in got:
            u0, y0, u1, y1 = c.box
            yy, uu = np.nonzero(U[y0:y1, u0:u1])
            xx = w.xr[yy + y0] - (uu + u0)                          # 回到窗坐标
            touch = bool((dt[yy + y0, xx] <= _px(p.touch_dist, W)).any())
            box = (w.X0 + int(xx.min()), w.Y0 + y0, w.X0 + int(xx.max()) + 1, w.Y0 + y1)
            w.rec.chars.append(TableChar(box=box, touch=touch, col=c.line, seq=c.seq))


def _cut_judged(work: list[_Work], em: float, p: TableCutParams, W: int) -> None:
    """同 `_cut_lines`，换一种做法：每格先出一池候选框，判官打分挑出互不相压的一组，再看这些框怎么排（`cell_layout`）。"""
    ms = [drop_bars(np.ascontiguousarray(w.ci.U[:, ::-1]), em, w.bot - w.top) for w in work]          # 拉直后的格图，x 从左往右
    pool = [candidates(m, em) for m in ms]
    prob, k, res = one_char.score(p.judge, [one_char.view(m, b, em) for m, boxes in zip(ms, pool, strict=True) for b in boxes]), 0, []
    for m, boxes in zip(ms, pool, strict=True):
        pr, k = prob[k:k + len(boxes)], k + len(boxes)
        idx = pick(m, boxes, pr)
        doubt = unsure(m, boxes, pr, idx)
        if doubt is not None:
            more, q = restack(m, em, lambda bs, m=m: one_char.score(p.judge, [one_char.view(m, b, em) for b in bs]), doubt)
            boxes, pr = boxes + more, np.concatenate([pr, q])
            idx = pick(m, boxes, pr)
        res.append([boxes[i] for i in idx])
    if p.reader:
        res = recut_cells(p.reader, p.pairs, em, list(zip(ms, res, strict=True)), [(w.top, w.bot) for w in work],
                          [(w.rec.tab, w.rec.row, w.rec.tier) for w in work])
    for w, m, got in zip(work, ms, res, strict=True):
        w.rec.chars, w.ci.lines = [], []
        if not got:
            continue
        dt = cv2.distanceTransform(w.mask, cv2.DIST_L2, 3)
        n = m.shape[1]
        for i, row in enumerate(arrange(got, w.width, em, n - w.width), 1):
            us = [n - x for b in row.boxes for x in (b[0], b[2])]
            size = float(np.median([max(b[2] - b[0], b[3] - b[1]) for b in row.boxes])) if row.big else em
            w.ci.lines.append(Line(min(us), max(us), size, row.big, i, seg=2 if row.big else 1, dir=row.dir, free=row.big or row.dir == "h"))
            for j, (x0, y0, x1, y1) in enumerate(row.boxes, 1):
                yy, xx = np.nonzero(m[y0:y1, x0:x1])
                xw = w.xr[yy + y0] - (n - 1 - (xx + x0))                 # 回到窗坐标
                touch = bool((dt[yy + y0, np.clip(xw, 0, w.mask.shape[1] - 1)] <= _px(p.touch_dist, W)).any())
                w.rec.chars.append(TableChar(box=(w.X0 + int(xw.min()), w.Y0 + y0, w.X0 + int(xw.max()) + 1, w.Y0 + y1), touch=touch, col=i, seq=j))


# ───────── 整页 ─────────

def _one_across(name: str, work: list[_Work], pair: tuple[tuple[int, Box], tuple[int, Box]]) -> bool:
    """格线两边两块墨是不是一个字：合起来认，比分开各认更像一个字才是。两格各写各的字（上格「八」挨着下格「十」）分开都认得出，不并。"""
    x0, y0 = min(b[0] for _, b in pair), min(b[1] for _, b in pair)
    m = np.zeros((max(b[3] for _, b in pair) - y0, max(b[2] for _, b in pair) - x0), bool)
    views = []
    for ci, b in pair:
        w = work[ci]
        ink = w.sub[b[1] - w.Y0:b[3] - w.Y0, b[0] - w.X0:b[2] - w.X0] > 0
        m[b[1] - y0:b[1] - y0 + ink.shape[0], b[0] - x0:b[0] - x0 + ink.shape[1]] |= ink
        views.append((np.ascontiguousarray(ink), (0, 0, ink.shape[1], ink.shape[0])))
    whole, *parts = (r[0][1] if r else 0.0 for r in read_chars(name, [(m, (0, 0, m.shape[1], m.shape[0])), *views]))
    return whole > sum(parts) / len(parts)


def _merge_cross(cells: list[TableCellCut], p: TableCutParams, W: int, ems: list[dict[int, float]], work: list[_Work] | None = None) -> None:
    """字压在格线上被线切成两块（两格各一块、都贴格边）：并回一个字（放进较大那块所在的格）。`ems`：各格第几条短行 → 字身。
    `work`：给了、又开着 `reader`，再认一认是不是一个字（`_one_across`）。"""
    items = [(ci, bi) for ci, c in enumerate(cells) for bi, ch in enumerate(c.chars) if ch.touch]
    used: set = set()
    adds: list[tuple[int, TableChar]] = []
    sides = [max(ch.box[2] - ch.box[0], ch.box[3] - ch.box[1]) for c in cells for ch in c.chars]
    side_med = float(np.median(sides)) if sides else 0.0
    for ii, (ca, ba) in enumerate(items):
        if (ca, ba) in used:
            continue
        a = cells[ca].chars[ba]
        for cb, bb in items[ii + 1:]:
            if (cb, bb) in used or cb == ca:
                continue
            b = cells[cb].chars[bb]
            A, B = a.box, b.box
            if A[3] <= B[1] or B[3] <= A[1]:
                top, bot = (A, B) if A[3] <= B[1] else (B, A)
                gap = bot[1] - top[3]
                ov = min(A[2], B[2]) - max(A[0], B[0])
                ok = gap <= _px(p.cross_gap, W) and ov >= p.cross_ov * min(A[2] - A[0], B[2] - B[0])
                vert = True
            elif A[2] <= B[0] or B[2] <= A[0]:
                l, r = (A, B) if A[2] <= B[0] else (B, A)
                gap = r[0] - l[2]
                ov = min(A[3], B[3]) - max(A[1], B[1])
                ok = gap <= _px(p.cross_gap_lr, W) and ov >= p.cross_ov * min(A[3] - A[1], B[3] - B[1])
                vert = False
            else:
                continue
            if not ok:
                continue
            # 碎块本身已是多字并块（密排小注块没切开）：不再往上并（史記 09:90、09:76 并成 3×3 字大框）
            if side_med and max(A[2] - A[0], A[3] - A[1], B[2] - B[0], B[3] - B[1]) > p.cross_big * side_med:
                continue
            M = (min(A[0], B[0]), min(A[1], B[1]), max(A[2], B[2]), max(A[3], B[3]))
            w, h = M[2] - M[0], M[3] - M[1]
            if max(w, h) > p.cross_max * min(ems[ca][a.col], ems[cb][b.col]):                         # 并起来比一个字还大：本来就是上下两格各一个字
                continue
            if (vert and h > 1.4 * w) or ((not vert) and w > 1.2 * h):
                continue
            if work and p.reader and not _one_across(p.reader, work, ((ca, A), (cb, B))):
                continue
            area = lambda t: (t[2] - t[0]) * (t[3] - t[1])
            home, col = (ca, a.col) if area(A) >= area(B) else (cb, b.col)
            used |= {(ca, ba), (cb, bb)}
            adds.append((home, TableChar(box=M, touch=True, cross=True, col=col)))
            break
    for ci, c in enumerate(cells):
        c.chars = [ch for bi, ch in enumerate(c.chars) if (ci, bi) not in used]
    for ci, ch in adds:
        cells[ci].chars.append(ch)


def _hl_dense(strip: dict, W: int, p: TableCutParams) -> bool:
    """band 带的 hl 是不是密排字列里的假线：真行线（史記年表虚线等）相邻间距≥一个字身（92–164px），
    列式表（新唐書）字列里检出的假横线每 15–25px 一条、一带四五十条，抹它会把笔画抹断、字被劈成两三框
    （12-22 新唐書24册 105 个切坏页、103 页是 band，关掉抹线后 182 坏格里 140 个框变了）。"""
    if p.hl_min_gap <= 0:
        return False
    ys = sorted(h["a"] for h in strip.get("hl", []) if not h.get("interp"))
    if len(ys) < 4:
        return False
    return float(np.median(np.diff(ys))) < _px(p.hl_min_gap, W)


def _erase_hl(ink: np.ndarray, strip: dict, W: int, p: TableCutParams) -> int:
    """按 CV1 给的 strip.hl（带里检出的虚横线，y＝a＋b·(x_tr−xc)）抹线：只抹「线上下各 3px 外都没墨」的纯细线，
    线上压着的笔画（上或下延伸出去的）保留。返回抹掉的线条数。"""
    H = ink.shape[0]
    n = 0
    for h in strip.get("hl", []):
        if h.get("interp") or h.get("weak"):
            continue                                                 # 按行距补的线没有墨证据；弱线（CV1 降级的、可能就是贴字的笔画）也不抹
        a, b, xc = h["a"], h.get("b", 0.0), h.get("xc", 0.0)
        lo, hi = h.get("xr", [0, W - 1])
        half = int(round(float(h.get("w") or 5) / 2)) + _px(p.hl_pad, W)
        gap = _px(p.hl_gap, W)
        xt = np.arange(int(lo), int(hi) + 1)
        yy = np.round(a + b * (xt - xc)).astype(int)
        xx = W - 1 - xt
        okx = (xx >= 0) & (xx < W)
        if p.hl_occ_only and h.get("occ"):                           # 只抹 CV1 量到「线真有墨」的区间（区间外是线断了或被字压住）
            m = np.zeros(len(xt), bool)
            for o0, o1 in h["occ"]:
                m |= (xt >= o0 - _px(p.hl_occ_pad, W)) & (xt <= o1 + _px(p.hl_occ_pad, W))
            okx &= m
        xt, yy, xx = xt[okx], yy[okx], xx[okx]
        top = np.clip(yy - half - gap, 0, H - 1)
        bot = np.clip(yy + half + gap, 0, H - 1)
        clear = ~(ink[top, xx] | ink[np.clip(yy - half - 1, 0, H - 1), xx] | ink[bot, xx] | ink[np.clip(yy + half + 1, 0, H - 1), xx])
        for d in range(-half, half + 1):
            ys = np.clip(yy + d, 0, H - 1)
            ink[ys[clear], xx[clear]] = False
        n += 1
    return n


def _drop_vline_stubs(cells: list[TableCellCut], p: TableCutParams, W: int) -> None:
    """CV1 漏检的竖线（贴在格内、断断续续）会被切成一串细竖条：整页里细竖条中心 x 对齐成 ≥ vline_n 条的，一并丢掉。"""
    wmax, dx = _px(p.vedge_w, W), _px(p.vline_dx, W)
    items = []
    for ci, c in enumerate(cells):
        for bi, ch in enumerate(c.chars):
            x0, y0, x1, y1 = ch.box
            if (x1 - x0) <= wmax and (y1 - y0) >= 1.8 * (x1 - x0):
                items.append(((x0 + x1) / 2.0, ci, bi, ch.box))
    items.sort()
    drop = set()
    i = 0
    while i < len(items):
        j = i
        while j + 1 < len(items) and items[j + 1][0] - items[i][0] <= dx:
            j += 1
        if j - i + 1 >= p.vline_n:
            for k in range(i, j + 1):
                drop.add((items[k][1], items[k][2]))
        i = j + 1
    if not drop:
        return
    for ci, c in enumerate(cells):
        keep = []
        for bi, ch in enumerate(c.chars):
            if (ci, bi) in drop:
                x0, y0, x1, y1 = ch.box
                c.dropped.append(("vline", (W - x1, y0, W - x0, y1)))
            else:
                keep.append(ch)
        c.chars = keep


def _half_signals(cells: list[TableCellCut], ink: np.ndarray, W: int, p: TableCutParams) -> None:
    """每个字框的「可能切半」信号（CV4 12-22 需求；只读、不改框）：
    gap_h／gap_v  同格同行（竖向重叠≥40% 较矮者）／同列（横向重叠≥40% 较窄者）最近邻框的间距，**半页宽的 %**，负＝重叠；没有邻框为 None。
    hr_row／hr_col 本框高与同格同行／同列各框中位高之比（只有自己为 None）。
    edge          [左,上,右,下] 框内各边 edge_band 宽的带里有墨的比例（0–1）；整字被框住时四边应多半为 0。
    out           与框内墨连通、却落在框外的墨像素 ÷ 框内墨像素（上限 9.99）；>0 说明框边切在了笔画当中。
    mh            [上邻,下邻]：本框与同列上／下紧邻框（横向重叠≥40% 较窄者，取纵向最近的那个）合起来的外接高 ÷ 同列各框中位高；无该邻居为 null。
                  合并后接近 1（0.8–1.3）而单框 hr_col 小，说明相邻两框很可能是同一个字的上下两半（12-23 CV4 要求，对所有字生效）。
    mw            [右邻,左邻]：同理，同行（竖向重叠≥40% 较矮者）左右紧邻框合并外接宽 ÷ 同行各框中位宽。
    框都是右上原点，墨是左上原点（x → W-1-x）。"""
    H = ink.shape[0]
    unit = W / 2 / 100.0                                       # 半页宽 1%
    band = max(1, int(round(p.edge_band * unit)))
    for rec in cells:
        ch = rec.chars
        for c in ch:
            x0, y0, x1, y1 = c.box
            w, h = x1 - x0, y1 - y0
            gh = gv = None
            rows_h, cols_w = [h], [w]
            for o in ch:
                if o is c:
                    continue
                a0, b0, a1, b1 = o.box
                oh, ow = b1 - b0, a1 - a0
                if min(y1, b1) - max(y0, b0) >= 0.4 * min(h, oh):
                    g = (max(x0, a0) - min(x1, a1)) / unit
                    gh = g if gh is None or g < gh else gh
                    rows_h.append(oh)
                if min(x1, a1) - max(x0, a0) >= 0.4 * min(w, ow):
                    g = (max(y0, b0) - min(y1, b1)) / unit
                    gv = g if gv is None or g < gv else gv
                    cols_w.append(ow)
            hr_row = round(h / float(np.median(rows_h)), 2) if len(rows_h) > 1 else None
            hr_col = round(h / float(np.median([ (o.box[3] - o.box[1]) for o in ch if o is c or min(x1, o.box[2]) - max(x0, o.box[0]) >= 0.4 * min(w, o.box[2] - o.box[0]) ])), 2) if len(cols_w) > 1 else None
            mh, mw = [None, None], [None, None]
            colmed = float(np.median([o.box[3] - o.box[1] for o in ch if o is c or min(x1, o.box[2]) - max(x0, o.box[0]) >= 0.4 * min(w, o.box[2] - o.box[0])]))
            rowmed = float(np.median([o.box[2] - o.box[0] for o in ch if o is c or min(y1, o.box[3]) - max(y0, o.box[1]) >= 0.4 * min(h, o.box[3] - o.box[1])]))
            nb = {}                                            # 0 上、1 下、2 右（x_tr 小）、3 左
            for o in ch:
                if o is c:
                    continue
                a0, b0, a1, b1 = o.box
                if min(x1, a1) - max(x0, a0) >= 0.4 * min(w, a1 - a0):
                    k, d = (0, y0 - b1) if b1 <= y0 + 0.5 * h else ((1, b0 - y1) if b0 >= y1 - 0.5 * h else (None, 0))
                    if k is not None and (k not in nb or d < nb[k][0]):
                        nb[k] = (d, o.box)
                if min(y1, b1) - max(y0, b0) >= 0.4 * min(h, b1 - b0):
                    k, d = (2, x0 - a1) if a1 <= x0 + 0.5 * w else ((3, a0 - x1) if a0 >= x1 - 0.5 * w else (None, 0))
                    if k is not None and (k not in nb or d < nb[k][0]):
                        nb[k] = (d, o.box)
            for k in (0, 1):
                if k in nb and colmed > 0:
                    o = nb[k][1]; mh[k] = round((max(y1, o[3]) - min(y0, o[1])) / colmed, 2)
            for k in (2, 3):
                if k in nb and rowmed > 0:
                    o = nb[k][1]; mw[k - 2] = round((max(x1, o[2]) - min(x0, o[0])) / rowmed, 2)
            # 墨在左上原点
            L, R = W - x1, W - x0
            L, R, T, B = max(0, L), min(ink.shape[1], R), max(0, y0), min(H, y1)
            if R <= L or B <= T:
                c.sig = {"gap_h": None, "gap_v": None, "hr_row": hr_row, "hr_col": hr_col, "edge": [0, 0, 0, 0], "out": 0.0, "mh": mh, "mw": mw}
                continue
            reg = ink[T:B, L:R]
            bb = min(band, max(1, (R - L) // 3), max(1, (B - T) // 3))
            edge = [round(float(reg[:, :bb].any(1).mean()), 2), round(float(reg[:bb, :].any(0).mean()), 2),
                    round(float(reg[:, -bb:].any(1).mean()), 2), round(float(reg[-bb:, :].any(0).mean()), 2)]
            pad = int(round(p.out_pad * max(R - L, B - T)))
            WL, WR, WT, WB = max(0, L - pad), min(ink.shape[1], R + pad), max(0, T - pad), min(H, B + pad)
            win = np.ascontiguousarray(ink[WT:WB, WL:WR] > 0).astype(np.uint8)
            n, lab = cv2.connectedComponents(win, connectivity=8)
            inner = lab[T - WT:B - WT, L - WL:R - WL]
            ids = np.unique(inner[inner > 0])
            inside = int((inner > 0).sum())
            outside = 0
            if len(ids) and inside:
                m = np.isin(lab, ids)
                outside = int(m.sum()) - int(m[T - WT:B - WT, L - WL:R - WL].sum())
            out = round(min(9.99, outside / inside), 2) if inside else 0.0
            c.sig = {"gap_h": None if gh is None else round(gh, 2), "gap_v": None if gv is None else round(gv, 2),
                     "hr_row": hr_row, "hr_col": hr_col, "edge": edge, "out": out, "mh": mh, "mw": mw}


@dataclass
class TableCut:
    """一页切字的结果。`strips`：`(块, 表格行)` → 行距、空行后重新起头的短行号；`em`：块 → 正文字身。"""
    cells: list[TableCellCut]
    strips: dict[tuple[int, int], dict] = field(default_factory=dict)
    em: dict[int, float] = field(default_factory=dict)
    unbound: list[dict] = field(default_factory=list)
    """有钉但没绑上现格的（格框对不上、或这格现在没有）：`{event, at, why, iou}`；这些格回到算法结果、不采信旧钉（记进日志待查）。"""


def cut_table_page(gray: np.ndarray, grid: dict, p: TableCutParams | None = None, ink: np.ndarray | None = None
                   ) -> list[TableCellCut]:
    """`cut_table` 只要各格的字时用这个。"""
    return cut_table(gray, grid, p, ink).cells


def cut_table(gray: np.ndarray, grid: dict, p: TableCutParams | None = None, ink: np.ndarray | None = None) -> TableCut:
    """整页：按 table_grid 各格切字。grid 为 table_grid 字典（右上原点）；各格都返回（含空格）。

    短行按整竖栏一起定（`lanes`），每条短行再切成字（`seg_block`）；空行占短行号，正文和注按短行分。"""
    p = p or TableCutParams()
    H, W = gray.shape[:2]
    if ink is None:
        ink = ink_mask(gray)
    full = ink
    cells: list[TableCellCut] = []
    work: list[_Work] = []
    pad = _px(p.win_pad, W)
    if any(st.get("kind") == "band" and st.get("hl") for st in grid.get("strips", [])):
        ink = ink.copy()
        for st in grid["strips"]:
            if st.get("kind") == "band" and st.get("hl") and not _hl_dense(st, W, p):
                _erase_hl(ink, st, W, p)                             # band 带里的虚横线按 CV1 的位置抹，不靠形状猜
    for st in grid.get("strips", []):
        if st.get("kind") == "body":
            continue
        tab, row = strip_at(st)
        for c in st.get("cells", []):
            q = np.array([[W - 1 - x, y] for x, y in c["quad"]], np.int32)      # 右上、左上、左下、右下
            rec = TableCellCut(strip=int(st["i"]), tab=tab, row=row, tier=int(c.get("r") or 0) + 1, r=c.get("r"), kind=c.get("kind", "cell"),
                               quad=[[float(x), float(y)] for x, y in c["quad"]], weak=bool(c.get("weak")))
            cells.append(rec)
            x0, y0, bw, bh = cv2.boundingRect(q)
            X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x0 + bw + pad), min(H, y0 + bh + pad)
            if X1 <= X0 or Y1 <= Y0:
                continue
            win = np.ascontiguousarray(ink[Y0:Y1, X0:X1])
            m = np.zeros(win.shape, np.uint8)
            cv2.fillPoly(m, [q - np.array([X0, Y0], np.int32)], 1)
            at = np.arange(X1 - X0)
            up, dn = (np.interp(at, *(e[np.argsort(e[:, 0])] - np.array([X0, Y0])).T) for e in (q[:2], q[2:]))
            frame = None if st.get("kind") == "band" else (up if c is st["cells"][0] else None, dn if c is st["cells"][-1] else None)
            sub, dash = _drop_dashes(_clean_cell(win, m, p, W), p, W, frame)
            rec.dropped += [("dash", (W - (X0 + b[2]), Y0 + b[1], W - (X0 + b[0]), Y0 + b[3])) for b in dash]
            right = q[np.argsort(q[:, 0])[2:]]                          # 右边两个角
            right = right[np.argsort(right[:, 1])]
            xr = np.round(np.interp(np.arange(Y0, Y1), right[:, 1], right[:, 0])).astype(int) - X0
            work.append(_Work(rec, sub, _inset(m, p, W), X0, Y0, xr, y0 - Y0, y0 + bh - Y0, bw))
    out = TableCut(cells)
    for tab in sorted({w.rec.tab for w in work}):
        ws = [w for w in work if w.rec.tab == tab]
        inked = [w.sub for w in ws if w.sub.any()]
        sizes = [v for m in inked for v in _leaf_sizes(m, p, W)] or [v for m in inked for v in _leaf_sizes(m, p, W, square=False)]
        if not sizes:
            continue
        em = float(np.median(sizes))
        for _ in range(EM_ROUNDS):                                   # 初值粗，用切出来的正文字再量，差得多就重切
            _cut_lines(ws, em, p, W)
            main = main_size([w.ci for w in ws], _line_sizes(ws))
            if not main or abs(main / em - 1) <= EM_OK:
                break
            em = main
        if p.judge and (low := _smaller(ws, em)):                    # 有的格字比全页小一截（写得挤），照自己的字身重切
            _recut_small(low, float(np.median([_own_size(w) for w in low])), p, W)
        _merge_cross([w.rec for w in ws], p, W, [{i: max(em, ln.em) for i, ln in enumerate(w.ci.lines, 1)} for w in ws], ws)
        _drop_vline_stubs([w.rec for w in ws], p, W)
        for w in ws:                                                 # 字被并到别格、当竖线丢掉以后空出来的短行，不占号
            have = {ch.col for ch in w.rec.chars}
            w.ci.lines = [replace(ln, idx=i) for i, ln in enumerate(w.ci.lines, 1) if i in have]
        info = number_lines([w.ci for w in ws], em)
        note_lines([w.ci for w in ws], _line_sizes(ws))
        out.strips.update({(tab, r): v for (_, r), v in info.items()})
        out.em[tab] = round(em, 1)
        for w in ws:
            _finish(w, W, H)
    if p.signals:
        _half_signals(cells, full, W, p)
    return out


def _own_size(w: _Work) -> float:
    """一格里字的大小：各字框长边的中位数。"""
    return float(np.median([max(ch.box[2] - ch.box[0], ch.box[3] - ch.box[1]) for ch in w.rec.chars]))


def _smaller(ws: list[_Work], em: float) -> list[_Work]:
    """字比全页的字身小一截的格（字数够多才算得准）。"""
    return [w for w in ws if len(w.rec.chars) >= SMALL[0] and SMALL[1] * em < _own_size(w) < SMALL[2] * em]


def _looks(ws: list[_Work], name: str) -> list[float]:
    """各格切出来的框平均多像一个字。"""
    views = [(w.sub > 0, (ch.box[0] - w.X0, ch.box[1] - w.Y0, ch.box[2] - w.X0, ch.box[3] - w.Y0)) for w in ws for ch in w.rec.chars]
    got, k, out = [r[0][1] if r else 0.0 for r in read_chars(name, views)], 0, []
    for w in ws:
        n = len(w.rec.chars)
        out.append(sum(got[k:k + n]) / n if n else 0.0)
        k += n
    return out


def _recut_small(ws: list[_Work], em: float, p: TableCutParams, W: int) -> None:
    """照 `em` 重切这几格；切出来的框明显更不像字的，那一格还用原来的。"""
    old, was = [(w.rec.chars, w.ci) for w in ws], _looks(ws, p.reader) if p.reader else None
    _cut_lines(ws, em, p, W)
    if was is None:
        return
    for w, (chars, ci), a, b in zip(ws, old, was, _looks(ws, p.reader), strict=True):
        if b < a - WORSE:
            w.rec.chars, w.ci = chars, ci


def _line_sizes(ws: list[_Work]) -> list[dict[int, list[tuple[float, float]]]]:
    """各格：`Line.idx` → 行内各字的（宽, 高），自上而下。"""
    out = []
    for w in ws:
        d: dict[int, list[tuple[float, float]]] = {}
        across = {ln.idx for ln in w.ci.lines if ln.dir == "h"}
        for ch in sorted(w.rec.chars, key=lambda ch: -ch.box[0] if ch.col in across else ch.box[1]):
            d.setdefault(ch.col, []).append((float(ch.box[2] - ch.box[0]), float(ch.box[3] - ch.box[1])))
        out.append(d)
    return out


def _finish(w: _Work, W: int, H: int) -> None:
    """定读序、字号、指纹、大小字；框从左上原点换成右上原点。短行（含空行）写进 `rec.lines`。"""
    rec = w.rec
    chars: list[TableChar] = []
    rec.gap_solo = w.ci.gap_solo
    for ln in w.ci.lines:
        here = sorted((ch for ch in rec.chars if ch.col == ln.idx), key=lambda ch: ch.box[1] if ln.dir == "v" else -ch.box[0])
        while len(rec.lines) + 1 < ln.line:
            rec.lines.append({"line": len(rec.lines) + 1, "n": 0, "kind": "blank"})
        rec.lines.append({"line": ln.line, "n": len(here), "kind": ln.kind, **({"note_from": ln.note_from} if ln.kind == "mixed" else {}),
                          **({"dir": ln.dir} if ln.dir != "v" else {}),
                          **({"seg": ln.seg} if ln.seg > 1 else {})})
        for si, ch in enumerate(here, 1):
            ch.note = ln.kind == "note" or (ln.kind == "mixed" and si >= ln.note_from)
            ch.seg = ln.seg
            ch.order = len(chars) + 1
            chars.append(ch)
    for ch in chars:
        ch.col = next(ln.line for ln in w.ci.lines if ln.idx == ch.col)
    seq: dict[int, int] = {}
    for ch in chars:
        ch.seq = seq[ch.col] = seq.get(ch.col, 0) + 1
        ch.key = f"t{rec.tab}.{rec.row}.{rec.tier}-{ch.col}.{ch.seq}"
        ch.col_id, ch.slot_id = table_col_id(rec.tab, rec.row, rec.tier, ch.col), ch.seq
        x0, y0, x1, y1 = ch.box
        ch.box = (W - x1, y0, W - x0, y1)                         # 左上原点 [x0,x1) → 右上原点 [W-x1, W-x0)
        bx0, by0, bx1, by1 = ch.box
        ch.fp = (round(((bx0 + bx1) / 2) / W, 4), round(((by0 + by1) / 2) / H, 4))   # 整页归一化、右上原点（与 quad_page 同）
    rec.chars = chars


def table_cells_of(gray: np.ndarray, grid: dict | None, p: TableCutParams | None = None) -> dict | None:
    """整页 → 页级产物 `table_cells`（doc/formats/table_cells.md §2，右上原点）。

    `grid` 是 border_detect_gate 产物里的 `table_grid`（`border_detect_gate.table_grid` 开着、且本页被
    `page_kinds.table` 点名才有）；为 None（没开、没点名、线检失败）返回 None——这页照旧整页跳过，一个字也不出。
    本函数只做读取与切字，不接步骤；关着开关时没人调它，产物与指纹不变。"""
    if not grid or grid.get("error") or not grid.get("strips"):
        return None
    H, W = gray.shape[:2]
    cells = cut_table_page(gray, grid, p)
    return {
        "v": 1,
        "image_size": [int(W), int(H)],
        "cells": [
            {"strip": c.strip, "r": c.r, "kind": c.kind, "quad": c.quad, "weak": c.weak, "tab": c.tab, "at": [c.row, c.tier],
             "chars": [{"key": ch.key, "col_id": ch.col_id, "slot_id": ch.slot_id, "box": [int(v) for v in ch.box],
                        "order": ch.order, "col": ch.col, "seq": ch.seq, "touch": ch.touch, "cross": ch.cross,
                        "note": ch.note, **({"seg": ch.seg} if ch.seg > 1 else {}), "fp": list(ch.fp), **({"sig": ch.sig} if ch.sig is not None else {})} for ch in c.chars],
             "lines": c.lines, "gap_solo": c.gap_solo}
            for c in cells
        ],
    }
