"""表格页格内切字（CV2，2026-12-22；缺省不接任何步骤，产物与指纹不受影响）。

输入：原图灰度 + CV1 的 `table_grid`（doc/formats/table_grid.md，右上原点，strips[].cells[].quad）。
输出：每格切出的字框（原图右上原点）、读序、字号（下游用全整数 col_id／slot_id，t带.行-列.序 只作展示）、位置指纹 fp（整页归一化、右上原点）。

做法（逐页量过汉书 05–11、史記 12 的叠图，见 ai-team domain/CV/A22/表册页格内切字-2026-12-22/）：
1. 墨 = free_blocks.ink_mask（局部背景中值，同自由版式）。
2. 格边带（quad 边内外各 band px）里去细长线残段；整格内再去长 ≥ rule_len、厚 < rule_thick、斜 ≤ ±2% 的直线（横、竖）。
   **不依赖 CV1 的线是否齐**：漏检的横线、点线、短虚线都在这里被抹；字的粗笔画保留。
3. 格 quad 内缩 inset，去碎点。
4. 递归 XY 空白切（横向空档 ≥ link_x、纵向 ≥ link_y 即切）；叶子 = 一个字块。
5. 叶子再处理：过高块按谷底切开；同列上下相邻、间隙小、合起来近方的并成一字（譽＝與＋言）；
   空白切不开的大块（密排小注）按字身 em 沿墨量谷底切（cut_line，且切点须有真谷底）。
6. 丢杂物（细长贴边条、框线残段、碎点）；页级：被格线劈成两块、都贴格边的字并回（cross）。
7. 读序：列（右→左）、列内自上而下。

长度阈值一律写成「半页宽（W/2）的百分比」、面积阈值写成「半页宽平方的万分比」（Sheldon 12-02：不写死 px）；页宽 1788 时 1% 半页宽 = 8.94px，与改写前的 px 版结果逐字节相同。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from ..free.free_blocks import drop_specks, ink_mask
from ..free.free_cells import cut_line

Box = tuple[int, int, int, int]      # x0, y0, x1, y1（左上原点，半开）


from ...core.table_cols import TABLE_COL_BASE      # 表格字的整数列号起点；正文列号远小于此（共用常量在 core）


def table_col_id(strip: int, row: int, col: int) -> int:
    """（带，行，格内列）→ 下游整数列号；行、列超 99 或带超 8 会撞号，直接报错而不是静默错号。"""
    if not (0 <= strip <= 8 and 1 <= row <= 99 and 1 <= col <= 99):
        raise ValueError(f"表格字号溢出：带{strip} 行{row} 列{col}")
    return TABLE_COL_BASE + strip * 10000 + row * 100 + col


@dataclass
class TableCutParams:
    # 长度类参数一律是「半页宽（W/2）的百分比」，面积类是「半页宽平方的万分比」（Sheldon 12-02：不写死 px）。
    # 括号里的 px 只是页宽 1788（汉书文渊阁扫描，半页宽 894）下的折算，供对照。
    touch_dist: float = 0.3356   # 笔画离格边 ≤ 此算贴边（3px）
    small_touch: float = 1.5660  # 贴边且短边 ≤ 此丢（14px）
    tiny_thick: float = 0.8949   # 短边 ≤ 此且长 < tiny_len 丢（8px）
    tiny_len: float = 5.0336     # （45px）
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
    tall_ratio: float = 1.3      # 块高/宽超过此值才试按谷底切
    part_gap: float = 0.12       # 上下部件并字：间隙 ≤ 此 × 字宽
    part_hw: float = 1.35        # 并字后高/宽上限
    part_ov: float = 0.6         # 并字：横向重叠占窄者比例下限
    em_min: float = 2.7964  # 估字身用的叶子最小边 （25px）
    em_max: float = 11.1857  # 估字身用的叶子最大边 （100px）
    em_n: int = 3                # 至少这么多叶子才估字身
    big_k: float = 1.5           # 块比字身大过此倍数才试按谷底再切
    valley: float = 0.3          # 切点处墨量须 ≤ 此 × 非零墨量 75 分位
    lr_gap: float = 0.15         # 左右并字：间隙 ≤ 此 × 字身
    lr_ov: float = 0.6           # 左右并字：竖向重叠占矮者比例下限
    lr_w: float = 1.2            # 左右并字：并后宽 ≤ 此 × 字身
    lr_h: float = 1.3            # 左右并字：并后高 ≤ 此 × 字身
    deep_k: float = 2.4          # 借整页字身再切时，块边长须大过此倍数字身才试
    piece_min: float = 0.8       # 借整页字身再切时，切出每一段至少这么多个字身
    valley_deep: float = 0.15    # 本格没有自己的字身、借整页字身切大块时，切点处墨量须 ≤ 此 × 75 分位
    junk_thin: float = 1.1186  # 细长杂物：短边 ≤ 此、长宽比 ≥ 3、中心离格边 ≤ edge_near （10px）
    edge_near: float = 1.5660  # （14px）
    junk_flat_len: float = 10.0671  # 贴边的宽扁条（框线残段）：长 ≥ 此、短边 ≤ junk_flat_thick、长宽比 ≥ 2.5 （90px）
    junk_flat_thick: float = 4.4743  # （40px）
    vedge_w: float = 1.6779      # 贴格边的竖向细条（竖线残段）：宽 ≤ 此、高 ≥ 1.8 × 宽、中心离格边 ≤ edge_near 丢（15px）
    vline_dx: float = 0.6711     # 竖线残段：细竖条（宽 ≤ vedge_w、高 ≥ 1.8×宽）中心 x 相差 ≤ 此的 ≥ vline_n 条算同一条竖线（6px）
    vline_n: int = 3
    dash_h: float = 0.8949  # 虚线段：横向、厚 ≤ 此、长 ≥ dash_w、长宽比 ≥ 5（带窗里横向虚线一段一段被当字）。年数「一二三」的横画厚 10–12，不能删（12-22 抽 90 个被删框，厚 9–12 的都是真笔画） （8px）
    bar_min: float = 0.6711  # 叠横画并字：每条厚 ≥ 此、≤ bar_hw × 宽 （6px）
    bar_hw: float = 0.35
    bar_ov: float = 0.7          # 叠横画并字：横向重叠占窄者比例下限
    bar_wr: float = 3.5          # 叠横画并字：宽度比上限
    bar_gap: float = 0.5         # 叠横画并字：上下间隙 ≤ 此 × 宽
    bar_total: float = 1.15      # 叠横画并字：并后高 ≤ 此 × 宽
    dash_w: float = 5.0336  # （45px）
    junk_dot: float = 1.7897  # 长边 < 此是点 （16px）
    junk_area: float = 0.7507  # （60px²）
    cross_gap: float = 2.4609  # 跨格线并回：上下间隙上限 （22px）
    cross_gap_lr: float = 1.5660  # 左右间隙上限 （14px）
    cross_big: float = 1.8  # 跨线并回时，碎块任一边超过页内字框边长中位数的这个倍数就不并（碎块自己已是多字并块）
    cross_ov: float = 0.5        # 另一轴重叠占窄者比例下限
    signals: bool = True         # 每个字框附「可能切半」信号（sig）；只读，不改框
    halves: bool = False         # 大字被劈成左右偏旁／上下部件的并回（琅＝王＋良、新＝亲＋斤、邑＝口＋巴、侯＝亻＋厂＋身；12-22 CV4 六例）
    hv_ov: float = 0.85          # 左右偏旁：竖向重叠占矮者比例下限
    hv_hdiff: float = 0.3        # 左右偏旁：两块高差 ≤ 此 × 高者
    hv_thin: float = 0.7         # 左右偏旁：至少一块宽/高 ≤ 此（偏旁是窄长块）
    hv_thick: float = 1.3        # 左右偏旁：另一块宽/高 ≤ 此
    hv_both: float = 0.85        # 左右偏旁：两块宽/高都 ≤ 此就并（不要求重叠）
    hv_xov: float = 0.02         # 一窄一宽时要求的横向重叠 ≥ 此 × 矮者高（相对量，不写死 px）
    hv_gap: float = 0.12         # 左右偏旁：间隙 ≤ 此 × 高
    hv_aspect: tuple = (0.7, 1.75)   # 并后宽/高范围
    tp_ov: float = 0.9           # 上下部件：横向重叠占窄者比例下限
    tp_gap: float = 0.08         # 上下部件：间隙 ≤ 此 × 并后宽
    tp_narrow: float = 0.65      # 上下部件：上块宽 ≤ 此 × 下块宽（顶上的小部件落在大块宽度之内）
    tp_aspect: tuple = (0.55, 1.35)  # 并后高/宽范围（大字常扁，侯＝0.73）
    nest: float = 0.8            # 小框有 ≥ 此比例面积落在同格另一个更大的框里＝同一字的残片（三／二的横画重复出框），并进大框；0＝关
    stack: bool = True           # 上下两个扁环并字（呂＝口＋口、昌）：须两块都有大封闭孔；与 halves（缺省关）分开开关
    st_flat: float = 0.8         # 两块高/宽都 ≤ 此（扁）
    st_ov: float = 0.8           # 横向重叠占窄者比例下限
    st_wr: float = 0.75          # 窄者宽 ≥ 此 × 宽者宽
    st_gap: float = 0.16         # 间隙 ≤ 此 × 并后宽
    st_aspect: tuple = (1.05, 1.5)   # 并后高/宽
    st_ring: float = 0.14        # 两块各自最大封闭孔 ≥ 此 × 框面积（口＋口；B1 60 页：呂 4/4 过，建昭、世樂、魚日、丑端 等 4 例误并全挡掉，孔比 ≤0.12）
    edge_band: float = 0.2237    # 框边信号：框内四边各取这么宽的带看有没有墨（半页宽 %，2px）
    out_pad: float = 0.35        # 框外连通墨信号：取窗时框四周各放大这么多倍框边长


@dataclass
class TableChar:
    box: Box                     # 原图右上原点 (x0,y0,x1,y1)
    touch: bool = False          # 笔画贴着格边（可能是线劈开的字）
    cross: bool = False          # 由跨格线两块并回
    order: int = 0               # 格内读序（从 1）
    col: int = 0                 # 格内右起第几条短列（从 1）
    seq: int = 0                 # 列内自上而下第几字（从 1）
    key: str = ""                # tkey 展示用 t带.行-列.序（行＝本带内有字的格序），不进下游字号
    col_id: int = 0              # 下游字号「页:列:序」的整数列＝TABLE_COL_BASE+带×10000+行×100+格内列序（正文列号 <TABLE_COL_BASE，不撞）
    slot_id: int = 0             # 下游字号的整数序＝列内自上而下序
    fp: tuple[float, float] = (0.0, 0.0)   # 字块中心相对整页的归一化坐标，整页归一化、右上原点（迁 u 用）
    sig: dict | None = None      # 「可能切半」信号（_half_signals）：gap_h／gap_v／hr_row／hr_col／edge／out，见 doc/formats/table_cells.md §2b


@dataclass
class TableCellCut:
    strip: int
    r: int | None                # CV1 格的 r（原始行号，只对账）
    kind: str                    # cell | band
    quad: list                   # 原图右上原点四角
    weak: bool
    row: int = 0                 # 本带内有字的格序（从 1）；没字为 0
    chars: list[TableChar] = field(default_factory=list)
    dropped: list = field(default_factory=list)     # [(原因, 框)]，只记被虚线规则单独删掉的框（原图右上原点），审计「一」误删用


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


def _split_tall(ink: np.ndarray, box: Box, ratio: float) -> list[Box]:
    """块比宽高很多（字挤在一起没空隙）：按行墨量谷底切开。"""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if h < ratio * w:
        return [box]
    prof = np.convolve(ink[y0:y1, x0:x1].sum(1).astype(float), np.ones(3) / 3, "same")
    cuts, ya = [], 0
    while h - ya > ratio * w:
        lo, hi = int(ya + 0.55 * w), min(h - int(0.25 * w), int(ya + 1.45 * w))
        if hi <= lo:
            break
        k = lo + int(np.argmin(prof[lo:hi]))
        if prof[k] > 0.5 * prof[ya:k + 1].max():
            break
        cuts.append((ya, k))
        ya = k
    if not cuts:
        return [box]
    cuts.append((ya, h))
    return [t for a, b in cuts if (t := _tight(ink, x0, y0 + a, x1, y0 + b))]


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


def _merge_lr(boxes: list[Box], em: float, p: TableCutParams) -> list[Box]:
    """左右结构字被白缝劈成左右两块（護＝言＋蒦、鄘、時）：左右相邻、竖向基本重叠、间隙小、合起来不超过一个字身，并回一字。"""
    boxes = list(boxes)
    while True:
        for i, a in enumerate(boxes):
            for j, b in enumerate(boxes):
                if i >= j:
                    continue
                gap = max(a[0], b[0]) - min(a[2], b[2])
                if gap > p.lr_gap * em:
                    continue
                ha, hb = a[3] - a[1], b[3] - b[1]
                if min(a[3], b[3]) - max(a[1], b[1]) < p.lr_ov * min(ha, hb):
                    continue
                u = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                if u[2] - u[0] > p.lr_w * em or u[3] - u[1] > p.lr_h * em:
                    continue
                boxes[i] = u
                boxes.pop(j)
                break
            else:
                continue
            break
        else:
            return boxes



_HALVES_LOG: list | None = None   # 调试：给列表就记每次并回的特征（评估用）


def _ring_frac(sub, b) -> float:
    """框内最大封闭孔占框面积的比例（口、日、田一类的环；呂＝口＋口两块都有大环，四／十、世／樂等没有）。"""
    x0, y0, x1, y1 = b
    reg = np.ascontiguousarray(sub[y0:y1, x0:x1] > 0).astype(np.uint8)
    if reg.size == 0 or not reg.any():
        return 0.0
    cnt, hi = cv2.findContours(reg, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hi is None:
        return 0.0
    return max([cv2.contourArea(c) for i, c in enumerate(cnt) if hi[0][i][3] >= 0] or [0.0]) / reg.size


def _merge_nested(boxes: list[Box], frac: float) -> list[Box]:
    """面积 ≥ frac 落在另一个更大框内的小框，是同一字的残片（汉书10 抽样：三／二的横画被重复出了一框），丢掉小框（大框已含其墨）。"""
    if frac <= 0 or len(boxes) < 2:
        return boxes
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])   # noqa: E731
    out = []
    for i, a in enumerate(boxes):
        aa = area(a)
        inside = False
        for j, b in enumerate(boxes):
            if i == j or area(b) <= aa:
                continue
            ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
            if aa > 0 and ix * iy >= frac * aa:
                inside = True
                break
        if not inside:
            out.append(a)
    return out


def _merge_halves(boxes: list[Box], p: TableCutParams, sub=None) -> list[Box]:
    """大字被白缝劈成左右偏旁（琅＝王＋良、新＝亲＋斤）或顶上的小部件脱离字身（邑＝口＋巴、侯＝亻＋厂＋身）：
    只并「窄长偏旁＋高度相当」的左右对、「落在大块宽度之内的小块压在大块上」的上下对，并后须近方（不并相邻的两个整字）。"""
    boxes = list(boxes)
    while True:
        hit = None
        for i, a in enumerate(boxes):
            for j, b in enumerate(boxes):
                if i >= j:
                    continue
                wa, ha, wb, hb = a[2] - a[0], a[3] - a[1], b[2] - b[0], b[3] - b[1]
                u = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                uw, uh = u[2] - u[0], u[3] - u[1]
                # 左右偏旁
                gap_x = max(a[0], b[0]) - min(a[2], b[2])
                ovy = min(a[3], b[3]) - max(a[1], b[1])
                if (p.halves and gap_x <= p.hv_gap * max(ha, hb) and ovy >= p.hv_ov * min(ha, hb)
                        and abs(ha - hb) <= p.hv_hdiff * max(ha, hb)
                        and ((max(wa / ha, wb / hb) <= p.hv_both)                              # 两块都是窄长偏旁（亲＋斤、牙＋阝）
                             or (min(wa / ha, wb / hb) <= p.hv_thin and max(wa / ha, wb / hb) <= p.hv_thick
                                 and -gap_x >= p.hv_xov * min(ha, hb)))        # 一窄一宽（王＋良）：须横向有重叠，邻字不会重叠
                        and p.hv_aspect[0] <= uw / uh <= p.hv_aspect[1]):
                    hit = (i, j, u, 'LR')
                    break
                # 上下部件：小块在上，落在大块宽度之内
                top, bot = (a, b) if a[1] <= b[1] else (b, a)
                wt, wbm = top[2] - top[0], bot[2] - bot[0]
                gap_y = bot[1] - top[3]
                ovx = min(top[2], bot[2]) - max(top[0], bot[0])
                if (p.halves and wt <= p.tp_narrow * wbm and ovx >= p.tp_ov * wt and gap_y <= p.tp_gap * uw
                        and top[3] <= bot[3]
                        and p.tp_aspect[0] <= uh / uw <= p.tp_aspect[1]):
                    hit = (i, j, u, 'TB')
                    break
                if (p.stack and sub is not None and wt > 0 and wbm > 0 and ovx >= p.st_ov * min(wt, wbm)
                        and min(wt, wbm) >= p.st_wr * max(wt, wbm)
                        and (top[3] - top[1]) / wt <= p.st_flat and (bot[3] - bot[1]) / wbm <= p.st_flat
                        and gap_y <= p.st_gap * uw and p.st_aspect[0] <= uh / uw <= p.st_aspect[1]
                        and min(_ring_frac(sub, top), _ring_frac(sub, bot)) >= p.st_ring):
                    hit = (i, j, u, 'ST')
                    break
            if hit:
                break
        if not hit:
            return boxes
        i, j, u, kind = hit
        if _HALVES_LOG is not None:
            a, b = boxes[i], boxes[j]
            _HALVES_LOG.append({"kind": kind, "u": u, "a": a, "b": b})
        boxes[i] = u
        boxes.pop(j)


def _merge_bars(boxes: list[Box], p: TableCutParams, W: int) -> list[Box]:
    """叠在一起的横画（二、三、年数大字）空白切会切成一条条：同列、宽相近、间隙小、合起来近方的并成一字。"""
    bmin = _px(p.bar_min, W)
    flat = lambda b: (b[3] - b[1]) >= bmin and (b[3] - b[1]) <= p.bar_hw * (b[2] - b[0])   # noqa: E731
    boxes = sorted(boxes, key=lambda b: (b[0], b[1]))
    changed = True
    while changed:
        changed = False
        for i, a in enumerate(boxes):
            if not (flat(a) or (bmin <= a[3] - a[1] <= 0.6 * (a[2] - a[0]))):      # a 可以是已并的一叠横画
                continue
            for j, b in enumerate(boxes):
                if i == j or not flat(b) or b[1] < a[3] - 1:
                    continue                                              # 要 b 在 a 下方
                wa, wb = a[2] - a[0], b[2] - b[0]
                if max(wa, wb) > p.bar_wr * min(wa, wb):
                    continue
                if min(a[2], b[2]) - max(a[0], b[0]) < p.bar_ov * min(wa, wb):
                    continue
                if b[1] - a[3] > p.bar_gap * max(wa, wb):
                    continue
                M = (min(a[0], b[0]), a[1], max(a[2], b[2]), b[3])
                if (M[3] - M[1]) > p.bar_total * (M[2] - M[0]):
                    continue
                boxes[i] = M
                boxes.pop(j)
                changed = True
                break
            if changed:
                break
    return boxes


def _refine_big(ink: np.ndarray, boxes: list[Box], em: float, p: TableCutParams, gx: int, gy: int,
                depth: int = 0, valley: float | None = None, piece_min: float = 0.0) -> list[Box]:
    """字与字粘连、空白切不开的大块（密排小注）：按字身 em 沿墨量谷底再切；没有真谷底的不切。"""
    out: list[Box] = []
    valley = p.valley if valley is None else valley
    for b in boxes:
        x0, y0, x1, y1 = b
        w, h = x1 - x0, y1 - y0
        big_k = p.deep_k if piece_min else p.big_k                 # 借整页字身时要求块大得多：一个大字的左右偏旁也有深谷底
        if depth >= 3 or (w <= big_k * em and h <= big_k * em):
            out.append(b)
            continue
        merged, axis = [], 0
        for axis in ((0, 1) if w >= h else (1, 0)):                  # 先试长边方向；该方向没有真谷底再试另一方向（3 列×6 行的块 w<h 但要先切列）
            if (w if axis == 0 else h) <= big_k * em:
                continue
            prof = ink[y0:y1, x0:x1].sum(0 if axis == 0 else 1).astype(np.float64)
            pieces = cut_line(prof, em)
            p75 = float(np.percentile(prof[prof > 0], 75)) if (prof > 0).any() else 0.0
            merged = [list(pieces[0])] if pieces else []
            for a, c in pieces[1:]:
                lo, hi = merged[-1][1] - 2, a + 2
                seg = prof[max(0, lo):min(len(prof), max(hi, lo) + 1)]
                if len(seg) and float(seg.min()) <= valley * p75:
                    merged.append([a, c])
                else:
                    merged[-1][1] = c
            if piece_min and any(c - a < piece_min * em for a, c in merged):
                merged = []                                          # 借整页字身再切时，切出的一段不足一个字身＝大字的左右偏旁，不切
            if len(merged) > 1:
                break
        if len(merged) <= 1:
            out.append(b)
            continue
        res: list[Box] = []
        for a, c in (merged[::-1] if axis == 0 else merged):         # 横向右先
            t = _tight(ink, x0 + a, y0, x0 + c, y1) if axis == 0 else _tight(ink, x0, y0 + a, x1, y0 + c)
            if t:
                _xy(ink, *t, gx, gy, res)
        out += _refine_big(ink, res, em, p, gx, gy, depth + 1, valley, piece_min)
    return out


# ───────── 去线 ─────────

def _line_kernel(length: int, k: float, vertical: bool) -> np.ndarray:
    t = int(np.ceil(length * abs(k))) + 1
    ker = np.zeros((length, 2 * t + 1) if vertical else (2 * t + 1, length), np.uint8)
    d = int(round(k * length / 2))
    if vertical:
        cv2.line(ker, (t - d, 0), (t + d, length - 1), 1, 1)
    else:
        cv2.line(ker, (0, t - d), (length - 1, t + d), 1, 1)
    return ker


def _strip_band(ink: np.ndarray, poly: np.ndarray, band: int, length: int, thick: int) -> np.ndarray:
    """格边带里去细长线残段：长 ≥ length、垂直方向厚 ≤ thick 的横、竖线。"""
    inner = cv2.erode(poly, np.ones((2 * band + 1, 2 * band + 1), np.uint8))
    b = np.ascontiguousarray(ink & (poly > 0) & (inner == 0)).astype(np.uint8)
    out = ink.copy()
    for lng_k, fat_k in (((1, length), (thick, 1)), ((length, 1), (1, thick))):
        lng = cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones(lng_k, np.uint8))
        fat = cv2.dilate(cv2.morphologyEx(b, cv2.MORPH_OPEN, np.ones(fat_k, np.uint8)), np.ones((3, 3), np.uint8))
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

def cut_cell_chars(ink: np.ndarray, poly: np.ndarray, p: TableCutParams, wpage: int = 1788,
                   dropped: list | None = None) -> list[tuple[Box, bool]]:
    """窗内一格的字：返回 [(框（窗坐标，左上原点）, 贴格边)]。ink 为窗内墨，poly 为窗内格掩膜（0/1）。"""
    return _cut_cell(ink, poly, p, wpage, dropped, None)[0]


def _cut_cell(ink, poly, p, wpage, dropped, em_fb):
    """cut_cell_chars 的内部版：多返回本格估到的字身 em（不足 em_n 个叶子时为 None，用 em_fb 兜底）。"""
    S = lambda v: _px(v, wpage)                               # noqa: E731
    sub = _strip_band(ink, poly, S(p.band), S(p.band_len), S(p.band_thick))
    sub = _strip_rules(sub, S(p.rule_len), S(p.rule_thick), p.rule_slopes)
    k = S(p.inset) | 1
    m2 = cv2.erode(poly, np.ones((k, k), np.uint8))
    sub = np.ascontiguousarray(sub & (m2 > 0))
    if sub.size == 0 or not sub.any():
        return [], None
    sub = drop_specks(sub, _area_px(p.min_area, wpage))
    if not sub.any():
        return [], None
    gx, gy = S(p.link_x), S(p.link_y)
    raw: list[Box] = []
    _xy(sub, 0, 0, sub.shape[1], sub.shape[0], gx, gy, raw)
    boxes: list[Box] = []
    for b in raw:
        boxes += _split_tall(sub, b, p.tall_ratio)
    boxes = _merge_parts(boxes, p)
    boxes = _merge_bars(boxes, p, wpage)
    sm = [max(x1 - x0, y1 - y0) for x0, y0, x1, y1 in boxes if S(p.em_min) <= max(x1 - x0, y1 - y0) <= S(p.em_max)]
    em = float(np.median(sm)) if len(sm) >= p.em_n else None
    em_use = em if em is not None else (em_fb if len(sm) >= 2 else None)   # 本格有 ≥2 个小字叶子却估不出字身：用整页字身兜底（只有大字的格不兜底，否则龍、栢被劈）
    if em_use is not None:
        boxes = _refine_big(sub, boxes, em_use, p, gx, gy)
    if em_fb is not None and (em_use is None or em_fb < em_use):   # 本格没有字身、或格里夹着比本格字身小的密排小注块：借整页字身，只按很深的谷底再切
        boxes = _refine_big(sub, boxes, em_fb, p, gx, gy, valley=p.valley_deep, piece_min=p.piece_min)
    em_lr = em if em is not None else em_fb
    if em_lr is not None:
        boxes = _merge_lr(boxes, em_lr, p)
    if p.halves or p.stack:
        boxes = _merge_halves(boxes, p, sub)
    boxes = _merge_nested(boxes, p.nest)
    dt = cv2.distanceTransform(m2, cv2.DIST_L2, 3)
    out = []
    for x0, y0, x1, y1 in boxes:
        w, h = x1 - x0, y1 - y0
        reg = sub[y0:y1, x0:x1]
        touch = bool((dt[y0:y1, x0:x1][reg] <= S(p.touch_dist)).any())
        area = int(reg.sum())
        cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
        near = bool(dt[min(cy, dt.shape[0] - 1), min(cx, dt.shape[1] - 1)] <= S(p.edge_near))
        long_, short_ = max(w, h), min(w, h)
        linish = short_ <= S(p.junk_thin) and long_ >= 3 * short_ and near
        flat = touch and long_ >= 2.5 * short_ and short_ <= S(p.junk_flat_thick) and long_ >= S(p.junk_flat_len)
        dash = w > h and short_ <= S(p.dash_h) and long_ >= S(p.dash_w) and long_ >= 5 * short_
        vstub = h > w and short_ <= S(p.vedge_w) and h >= 1.8 * w and near
        junk = dash or vstub or linish or (touch and short_ <= S(p.small_touch)) or flat or long_ < S(p.junk_dot) or area < _area_px(p.junk_area, wpage) \
            or (short_ <= S(p.tiny_thick) and long_ < S(p.tiny_len))
        if not junk:
            out.append(((x0, y0, x1, y1), touch))
        elif dash and dropped is not None and not (linish or flat or vstub):
            dropped.append(("dash", (x0, y0, x1, y1)))          # 只被虚线规则删掉的框（审计用）
    return out, em


# ───────── 整页 ─────────

def _merge_cross(cells: list[TableCellCut], p: TableCutParams, W: int) -> None:
    """字压在格线上被线切成两块（两格各一块、都贴格边）：并回一个字（放进较大那块所在的格）。"""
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
            if (vert and h > 1.4 * w) or ((not vert) and w > 1.2 * h):
                continue
            area = lambda t: (t[2] - t[0]) * (t[3] - t[1])       # noqa: E731
            home = ca if area(A) >= area(B) else cb
            used |= {(ca, ba), (cb, bb)}
            adds.append((home, TableChar(box=M, touch=True, cross=True)))
            break
    for ci, c in enumerate(cells):
        c.chars = [ch for bi, ch in enumerate(c.chars) if (ci, bi) not in used]
    for ci, ch in adds:
        cells[ci].chars.append(ch)


def reading_order(boxes: list[Box]) -> list[list[int]]:
    """字框 → 列（右→左）的下标表；列内自上而下。列＝横向重叠 ≥ 40% 窄者的传递闭包。"""
    order = sorted(range(len(boxes)), key=lambda i: -(boxes[i][0] + boxes[i][2]))
    cols: list[dict] = []
    for i in order:
        x0, _, x1, _ = boxes[i]
        for c in cols:
            if min(x1, c["x1"]) - max(x0, c["x0"]) >= 0.4 * min(x1 - x0, c["x1"] - c["x0"]):
                c["ids"].append(i)
                c["x0"], c["x1"] = min(x0, c["x0"]), max(x1, c["x1"])
                break
        else:
            cols.append({"x0": x0, "x1": x1, "ids": [i]})
    cols.sort(key=lambda c: -(c["x0"] + c["x1"]))
    return [sorted(c["ids"], key=lambda i: boxes[i][1]) for c in cols]


def _hl_dense(strip: dict, W: int, p: "TableCutParams") -> bool:
    """band 带的 hl 是不是密排字列里的假线：真行线（史記年表虚线等）相邻间距≥一个字身（92–164px），
    列式表（新唐書）字列里检出的假横线每 15–25px 一条、一带四五十条，抹它会把笔画抹断、字被劈成两三框
    （12-22 新唐書24册 105 个切坏页、103 页是 band，关掉抹线后 182 坏格里 140 个框变了）。"""
    if p.hl_min_gap <= 0:
        return False
    ys = sorted(h["a"] for h in strip.get("hl", []) if not h.get("interp"))
    if len(ys) < 4:
        return False
    return float(np.median(np.diff(ys))) < _px(p.hl_min_gap, W)


def _erase_hl(ink: np.ndarray, strip: dict, W: int, p: "TableCutParams") -> int:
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


def _fill(rec: "TableCellCut", res: list, drop: list, X0: int, Y0: int, W: int) -> None:
    for (bx0, by0, bx1, by1), touch in res:
        rec.chars.append(TableChar(box=(X0 + bx0, Y0 + by0, X0 + bx1, Y0 + by1), touch=touch))
    for why, (bx0, by0, bx1, by1) in drop:
        rec.dropped.append((why, (W - (X0 + bx1), Y0 + by0, W - (X0 + bx0), Y0 + by1)))


def _drop_vline_stubs(cells: list["TableCellCut"], p: TableCutParams, W: int) -> None:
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


def cut_table_page(gray: np.ndarray, grid: dict, p: TableCutParams | None = None, ink: np.ndarray | None = None
                   ) -> list[TableCellCut]:
    """整页：按 table_grid 各格切字。grid 为 table_grid 字典（右上原点）；返回各格（含空格）。"""
    p = p or TableCutParams()
    H, W = gray.shape[:2]
    if ink is None:
        ink = ink_mask(gray)
    cells: list[TableCellCut] = []
    work: list = []
    pad = _px(p.win_pad, W)
    if any(st.get("kind") == "band" and st.get("hl") for st in grid.get("strips", [])):
        ink = ink.copy()
        for st in grid["strips"]:
            if st.get("kind") == "band" and st.get("hl") and not _hl_dense(st, W, p):
                _erase_hl(ink, st, W, p)                             # band 带里的虚横线按 CV1 的位置抹，不靠形状猜
    for st in grid.get("strips", []):
        if st.get("kind") == "body":
            continue
        for c in st.get("cells", []):
            q = np.array([[W - 1 - x, y] for x, y in c["quad"]], np.int32)
            rec = TableCellCut(strip=int(st["i"]), r=c.get("r"), kind=c.get("kind", "cell"),
                               quad=[[float(x), float(y)] for x, y in c["quad"]], weak=bool(c.get("weak")))
            cells.append(rec)
            x0, y0, bw, bh = cv2.boundingRect(q)
            X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x0 + bw + pad), min(H, y0 + bh + pad)
            if X1 <= X0 or Y1 <= Y0:
                continue
            win = np.ascontiguousarray(ink[Y0:Y1, X0:X1])
            m = np.zeros(win.shape, np.uint8)
            cv2.fillPoly(m, [q - np.array([X0, Y0], np.int32)], 1)
            drop: list = []
            res, em = _cut_cell(win, m, p, W, drop, None)
            _fill(rec, res, drop, X0, Y0, W)
            work.append((rec, win, m, X0, Y0, em, res))
    # 整页字身兜底：本格叶子太少估不出字身、或本格字身比整页大（夹着密排小注块）：用整页各格字身的中位数再切一遍有超大块的格
    ems = [w[5] for w in work if w[5] is not None]
    if len(ems) >= 3:
        em_page = float(np.median(ems))
        for rec, win, m, X0, Y0, em, res in work:
            if not res or (em is not None and em <= em_page):
                continue
            if not any(max(b[2] - b[0], b[3] - b[1]) > p.deep_k * em_page for b, _ in res):
                continue
            rec.chars, rec.dropped = [], []
            drop = []
            res2, _ = _cut_cell(win, m, p, W, drop, em_page)
            _fill(rec, res2, drop, X0, Y0, W)
    _merge_cross(cells, p, W)
    _drop_vline_stubs(cells, p, W)
    # 读序、字号、指纹（框在 _merge_cross 里是左上原点，这里统一换右上原点）
    row_of: dict[int, int] = {}
    for rec in cells:
        if not rec.chars:
            continue
        row_of[rec.strip] = row_of.get(rec.strip, 0) + 1
        rec.row = row_of[rec.strip]
        boxes = [ch.box for ch in rec.chars]
        cols = reading_order(boxes)
        new: list[TableChar] = []
        n = 0
        for ci, ids in enumerate(cols, 1):
            for si, i in enumerate(ids, 1):
                n += 1
                ch = rec.chars[i]
                x0, y0, x1, y1 = ch.box
                ch.order, ch.col, ch.seq = n, ci, si
                ch.key = f"t{rec.strip}.{rec.row}-{ci}.{si}"
                ch.col_id, ch.slot_id = table_col_id(rec.strip, rec.row, ci), si
                ch.box = (W - x1, y0, W - x0, y1)                 # 左上原点 [x0,x1) → 右上原点 [W-x1, W-x0)
                bx0, by0, bx1, by1 = ch.box
                ch.fp = (round(((bx0 + bx1) / 2) / W, 4), round(((by0 + by1) / 2) / H, 4))   # 整页归一化、右上原点（与 quad_page 同）
                new.append(ch)
        rec.chars = new
    if p.signals:
        _half_signals(cells, ink, W, p)
    return cells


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
            {"strip": c.strip, "r": c.r, "kind": c.kind, "quad": c.quad, "weak": c.weak, "row": c.row,
             "chars": [{"key": ch.key, "col_id": ch.col_id, "slot_id": ch.slot_id, "box": [int(v) for v in ch.box],
                        "order": ch.order, "col": ch.col, "seq": ch.seq, "touch": ch.touch, "cross": ch.cross,
                        "fp": list(ch.fp), **({"sig": ch.sig} if ch.sig is not None else {})} for ch in c.chars]}
            for c in cells
        ],
    }
