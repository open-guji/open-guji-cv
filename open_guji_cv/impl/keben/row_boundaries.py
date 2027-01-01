"""列内字格纵向边界 — 给定一列的行投影，切出 N 个字格(含空白格)的边界。

跟 `grid_segment.py` 里生产用的 `dp_boundaries`/`elastic_recut` 是同一条思路
（弹性 DP：位置代价看墨量、步长容许伸缩），但这里是从 `char-segmentation/
row-boundaries` 数据集上的单页（vol02/135）逐轮试出来的独立实现，重点解决的
是"整列往错误的相邻字缝滑一格"这一类失败——过程详见
`doc/design/row_boundaries_design.md`。

**已是生产实现**（`steps/row_segment.py` 直接调 `segment_column`）；下面
"已知局限"里"只在 vol02/135 一页验证过"那几条是**当初的**情况，现已跨册
跑过（四庫 vol01-03 + 北行日錄刻本/现代排印本），参数几经标定。要看当下
实测状态用 `guji status`，别信这段文字的年份。

## 核心设计

1. **候选只从波谷来**：局部最小值 + 凸出度过滤，不直接对每个像素算代价——
   笔画间的小凹陷会制造大量噪声候选，之前踩过（见设计文档"波谷候选"节）。
   后来补了三类定向候选：极低墨行（浅而干净的缝）、空白区合成点（撑可行性）、
   **周期锚定点**（v±period，2026-09-19：粘连缝没有波谷时 DP 会整段错相位）。
2. **空白区间单独探测**、其中补一批等间隔的"合成候选"（墨量给个统一的低值），
   保证没有真实波谷的空白段也有地方可选，不会因为没候选就整列判"无解"。
3. **周期(gap)不是常数，也不是本列自己算的**——单列自己拟合的周期可能有
   系统性偏差（本列信号有歧义时尤其明显），改用同页多列共享的周期先验
   `p_shared`（页面级，调用方传入或用 `estimate_period` 逐列估完取中位数）。
4. **弹性 DP，三层约束缺一不可**：
   - 相邻两点间距必须落在 `[lo_ratio, hi_ratio] × p_shared` 内（硬约束，
     超出直接不可行——不是软惩罚，惩罚拦不住"多走几步换更低墨量"的诱惑）；
   - 首尾锚点各自的 padding 分开限制：上 padding < `y1_max_frac × p_shared`，
     下 padding < `y2_max_frac × p_shared`（下限更紧——上下留白的物理量级本来
     就不对称，且"过渡点算错"这类失败的症状正是下 padding 异常大，见设计
     文档"根源"节）；
   - 在硬约束范围内，再用二次惩罚 `lam×((gap-p_shared)/p_shared)²` 拉着实际
     间距靠近先验，不是"只要在范围内怎样都一样"。

默认参数（`lo_ratio=0.7, hi_ratio=1.35, y1_max_frac=0.5, y2_max_frac=0.3,
lam=0.3`）是在 vol02/135 九列上网格搜出来的，九列全部收敛到均值误差
2.5~4.2px（对照人工核校金标）。样本只有一页，参数大概率需要随更多页数据
微调，但整体设计（候选=波谷、周期用页面先验、三层约束）在这一页上是稳的。

## 已知局限

- 参数在 vol02/135（正文中段普通列）+ vol01/33（含抬头列）两页上验证过，
  仍未跨更多页/跨册验证。
- `p_shared` 需要调用方自己算（每列跑 `estimate_period` 取中位数），本模块
  不负责"这一页有几列"这类版面判断。
- 空白区间内部的分割点位置本质上没有真实信号支撑（纯合成候选撑住可行性），
  精度不如落在真实字缝上的点。
- **抬头列**：`top_slack` 把首锚点窗口往上放宽，**直接开到列图顶端**
  （`top_slack=border_top`）即可——vol01/33 四个抬头列均值误差 0.6/12.3/
  0.6/0.0px（对照人工金标）。别按 period 的倍数抠：早先用 1×period 时
  列2 误差 88px，根因不是"窗口里不干净"，是金标首点就落在窗口外面 3px，
  开大就进来了（1.2× 到 2.5× 逐档实测完全一样，见设计文档「修正」节）。
  开错代价也很小：把普通列全开也只从 0px 退化到 0.9~1.2px。
  **仍然没解决的是"这一列到底几个字"**（抬头列可能 21 也可能 22）——纯
  信号判据不可靠（试过的"上探测墨量占比"把普通列的角框装饰也误判成抬头
  字），`n_slots` 仍要调用方按版式先验/人工核校给。

详见 `doc/design/row_boundaries_design.md`（完整实验记录：从硬分等分到
DP 到有序匹配到最终版弹性 DP，中间十几版尝试及各自的失败模式）。
"""

from __future__ import annotations

import functools
import itertools
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np

from open_guji_cv.impl.keben import jiazhu_net as _jznet   # 绝对导入：书仓分叉本模块时不必带上它

from . import jiazhu_split
from ...seg import seam as _seam

#: 空白格的**下界**（× period）。空白格代表「这里本该有个字、但它是空的」，
#: 所以它的高度应当接近一格；此前只给了上界 1.25·period，没有下界，于是 DP 可以
#: 造出 8~20px 的「碎空白格」来凑够 `n_slots`——代价只有 `blank_cost`=0.05 加
#: 十分之一的间距惩罚（`blank_lam_frac`），比把两个字并成一格更划算。
#:
#: 后果是**相位错位**：北行日錄 p8c1 slot2 被塞成 13.5px 的空白格，后面每一格
#: 往上挤，累积到 slot12~14 变成 90/98.5/96px 的超大格，一格装两个字（人裁标
#: 「季+鷹」「鷹+陳」各半）。这类列格数是对的（21），所以字数对账查不出来。
#:
#: 0.6 的依据：全书 1842 个 blank 格的高/period 分布 p5=0.82、p50=1.07、p99=1.20，
#: 而 <0.5 的只有 43 个（正是凑数的那批）——0.6 落在两堆中间的空档里，两边都有余量。
BLANK_MIN_RATIO = 0.6
HALF_NOTE_SEAM_LO, HALF_NOTE_SEAM_HI = 0.30, 0.70   # 并格缝在格宽的这个区间里才算真并排（偏心缝是半格尾／分类器残留）
HALF_NOTE_MIN_LEFT = 0.35  # `jiazhu_pair_wide_aspect` 开着时，表说「半格」的格墨左缘在格宽这个比例以左就不当半格（表错位；半格字左缘 ≥0.40）


# ── 波谷 / 空白区间探测 ──────────────────────────────────────────


def smooth_curve(curve: np.ndarray, win: int = 5) -> np.ndarray:
    kernel = np.ones(win) / win
    return np.convolve(curve, kernel, mode="same")


def _prominence(curve: np.ndarray, i: int) -> float:
    """i 点的凸出度：往左/右走到"比 i 更低的点"之前，各自见过的最高点，
    取较小的那个减去 i 自己的值——两侧都要有一堵"墙"才算数的局部最小值。"""
    v = curve[i]
    n = len(curve)
    left_max = v
    j = i
    while j > 0:
        j -= 1
        if curve[j] < v:
            break
        left_max = max(left_max, curve[j])
    right_max = v
    j = i
    while j < n - 1:
        j += 1
        if curve[j] < v:
            break
        right_max = max(right_max, curve[j])
    return min(left_max, right_max) - v


def find_valleys(curve: np.ndarray, dst_w: int, min_sep: int = 20,
                  prom_frac: float = 0.10) -> list[int]:
    """局部最小值 + 凸出度过滤，只留"字缝级"波谷，不要笔画间的小凹陷。

    `prom_frac` 是凸出度阈值相对列宽的比例——列宽即墨量的理论上限（整行黑），
    用它归一化比用绝对像素数更能跨列宽度不同的列复用。
    """
    # 同一列挑格网要切十几遍、曲线不变（2026-11-03）：按曲线内容记忆，返回副本。纯函数，结果逐位不变。
    import hashlib
    arr = np.ascontiguousarray(curve)
    key = (hashlib.blake2b(arr.tobytes(), digest_size=16).digest(), arr.shape, str(arr.dtype), dst_w, min_sep, prom_frac)
    hit = _VALLEY_MEMO.get(key)
    if hit is None:
        if len(_VALLEY_MEMO) >= _PAIR_MEMO_MAX:
            _VALLEY_MEMO.pop(next(iter(_VALLEY_MEMO)))
        hit = _VALLEY_MEMO[key] = _find_valleys(curve, dst_w, min_sep, prom_frac)
    return list(hit)


_VALLEY_MEMO: "dict[tuple, list[int]]" = {}


def _find_valleys(curve: np.ndarray, dst_w: int, min_sep: int, prom_frac: float) -> list[int]:
    n = len(curve)
    prom_thresh = prom_frac * dst_w
    raw: list[int] = []
    i = 1
    while i < n - 1:
        if curve[i] <= curve[i - 1] and curve[i] <= curve[i + 1]:
            j = i
            while j + 1 < n and curve[j + 1] == curve[i]:
                j += 1
            mid = (i + j) // 2
            if _prominence(curve, mid) >= prom_thresh:
                raw.append(mid)
            i = j + 1
        else:
            i += 1
    raw = sorted(set(raw))
    merged: list[int] = []
    for y in raw:
        if merged and y - merged[-1] < min_sep:
            if curve[y] < curve[merged[-1]]:
                merged[-1] = y
        else:
            merged.append(y)
    return merged


def find_blank_intervals(curve: np.ndarray, thresh: float,
                          min_width: int = 25) -> list[tuple[int, int]]:
    """连续一段投影值 < thresh 的区间标"空白"；太窄的（笔画间噪声）不算。"""
    n = len(curve)
    intervals: list[tuple[int, int]] = []
    start: int | None = None
    for y in range(n):
        if curve[y] < thresh:
            if start is None:
                start = y
        elif start is not None:
            if y - start >= min_width:
                intervals.append((start, y - 1))
            start = None
    if start is not None and n - start >= min_width:
        intervals.append((start, n - 1))
    return intervals


def in_any_interval(y: float, intervals: list[tuple[int, int]]) -> bool:
    return any(lo <= y <= hi for lo, hi in intervals)


def trim_content_span(curve: np.ndarray, x1: float, x2: float, thresh: float,
                       border_margin: int = 15) -> tuple[int, int]:
    """从 x1 往下走到第一个 >= thresh 的点（内容起点），从 x2 往上走到最后一个
    >= thresh 的点（内容终点）——只剔除头尾连续空白，中间不动。

    `border_margin`：版框线自己那几像素墨量很高，紧贴 x1/x2 出发会立刻判成
    "非空白"、trim 直接失效（第一版真实踩过的 bug：不跳过这几像素，算出来
    content_start 恒等于 x1 本身）。
    """
    n = len(curve)
    y = min(int(round(x1)) + border_margin, n - 1)
    while y < n and curve[y] < thresh:
        y += 1
    content_start = min(y, n - 1)
    y = min(max(int(round(x2)) - border_margin, 0), n - 1)   # 下框越出列图底（新图版框贴图底）
    while y > 0 and curve[y] < thresh:
        y -= 1
    content_end = max(y, 0)
    return content_start, content_end


def estimate_period(curve: np.ndarray, lag_lo: int = 70, lag_hi: int = 160) -> int:
    """自相关估计字符高度周期：曲线自身在"位移=真实字高"处有明显峰值，
    不依赖版框跨度这个可能带偏差的外部假设（版框到网格起点通常还有一段
    不属于任何格子的偏移，直接拿 (border_bottom-border_top)/n_slots 当典型
    格高会系统性偏大，见设计文档）。

    `lag_lo/lag_hi`：只在合理的单字高度量级里找峰，避开"半个字"和"两个字"
    这类谐波峰——范围本身不依赖任何一列的版框位置。

    ⚠️ **窗口必须含真周期、且把 2x 谐波关在外面**，两个条件缺一不可。
    缺省的 70–160 是给《四庫全書總目》标的（真值 113~115，稳稳落在窗口中间）。
    **真值顶在 `lag_lo` 上就会出事**：北行日錄刻本真值 70.6，窗口勉强表示得了它，
    却对 2x 谐波 141 敞开——自相关在 70 和 141 两处都有峰，逐列各自锁哪个看运气，
    全书 30.4% 的列锁到谐波。而 `estimate_shared_period` 取逐列中位数，两堆各半时
    中位落进中间的空档，给出一个**物理上不存在**的 106.5，DP 拿它当先验必然无解。
    所以窗口要由册的 `period_prior` 派生（见 `estimate_shared_period`），别写死。

    ⚠️ 另一条死路：**别换成另一组固定窄窗**。试过 [55,100]，北行日錄是好了，
    四庫總目当场全毁（115 被上界截成 99，抽 12 页里 10 页中位都变）。
    """
    seg = curve - curve.mean()
    n = len(seg)
    best_lag, best_val = lag_lo, -np.inf
    for lag in range(lag_lo, min(lag_hi, n - 1)):
        v = float(np.dot(seg[: n - lag], seg[lag:]))
        if v > best_val:
            best_val, best_lag = v, lag
    return best_lag


#: `period_prior` 派生自相关窗口的系数。真周期的逐页波动远小于 ±30%
#: （四庫總目 vol01 正文 108 页 115.0±1.67px），取这么宽是留足标定误差的余量；
#: 上界 1.4 < 2.0 保证 2x 谐波一定被关在窗外，这是这组数唯一的硬约束。
PERIOD_WINDOW_LO, PERIOD_WINDOW_HI = 0.7, 1.4


PERIOD_FILTER_MIN_DIFF = 0.05
"""`estimate_shared_period` 短列过滤生效的最小偏差（相对旧口径中位数）；不超过它就沿用旧口径。"""


def estimate_shared_period(row_projs: list[np.ndarray], borders: list[tuple[float, float]],
                            dst_ws: list[int], blank_thresh_frac: float = 0.08,
                            period_prior: float | None = None) -> float:
    """页面级共享周期：每列自己 trim+估计一次，取中位数。

    单列自己的估计可能有系统性偏差（本列字距天生不齐时尤其明显），中位数
    对个别列的偏差不敏感，比直接用某一列自己的估计更适合当所有列共享的
    先验（vol02/135 九列实测：中位数 108.4px，个别列自己的估计低至 104px、
    高至 115px）。

    `period_prior`（册的 `BookSpec.period_prior`）：给了就用它派生自相关窗口
    `[0.7×prior, 1.4×prior]`，把 2x 谐波关在窗外；不给就沿用 `estimate_period`
    的缺省 70–160，**行为逐位不变**。为什么必须跟着书走、以及固定窄窗为什么
    是死路，见 `estimate_period` 的 docstring。

    实测（北行日錄刻本 prior=70.6 → 窗口 [49, 98]）：884 列锁 2x 谐波 30.4% → 0%，
    页级中位偏离真值 >10px 的页 3 → 0；四庫總目三册 501 页页级 period 逐页不变。
    """
    kw = {}
    if period_prior:
        kw = {"lag_lo": max(2, int(period_prior * PERIOD_WINDOW_LO)),
              "lag_hi": max(4, int(period_prior * PERIOD_WINDOW_HI))}
    lag_lo = kw.get("lag_lo", 70)
    lag_hi = kw.get("lag_hi", 160)
    full_span = max(2 * lag_lo, lag_hi + 20)
    min_span = lag_lo + 20
    periods: list[float] = []
    short_periods: list[float] = []
    tiny_periods: list[float] = []
    for row_proj, (x1, x2), dst_w in zip(row_projs, borders, dst_ws):
        curve = smooth_curve(np.asarray(row_proj, dtype=np.float64))
        thresh = blank_thresh_frac * dst_w
        cs, ce = trim_content_span(curve, x1, x2, thresh)
        span = ce - cs
        if span >= full_span:
            periods.append(float(estimate_period(curve[cs:ce], **kw)))
        elif span >= min_span:
            short_periods.append(float(estimate_period(curve[cs:ce], **kw)))
        elif span >= 20:
            tiny_periods.append(float(estimate_period(curve[cs:ce], **kw)))
    use = periods or short_periods
    if not use:
        raise ValueError("no column produced a usable period estimate")
    new_med = float(np.median(use))
    # 短列过滤只用来挡「短列把中位数拉崩」（史記 42:2 估 96.5、汉书 13:89 估 70，偏差 >20%）；
    # 与旧口径（所有 ≥20px 的列取中位数）差不到 PERIOD_FILTER_MIN_DIFF 的页沿用旧口径、逐位不变
    # （后汉书 05 p176：旧 121.0、只留长列得 123.0，版框 2512÷123＝20.4 行落在 effective_body_slots 的边上，
    # 整页 8 列都少一格——2026-12-22 CV2 二分到这里）。
    all_p = periods + short_periods + tiny_periods
    old_med = float(np.median(all_p))
    if old_med > 0 and abs(new_med - old_med) / old_med <= PERIOD_FILTER_MIN_DIFF:
        return old_med
    return new_med


# ── 弹性 DP ──────────────────────────────────────────────────


# ── Step 3 对外输出格式（→ Step 4）──────────────────────────
# 只有切分点是不够的：下游要知道每一格**是什么**（正文字/空白/双行小注的
# 哪一半），才谈得上装配文本与隔离字形。类型口径见 `CELL_KINDS`。

# 极低墨候选（见 fit_row_boundaries 里的说明）：墨量低于此比例×列宽的行直接进候选，
# 不问凸出度。0.02 是金标标定——4 条漏网的人裁切点墨量为 0.006~0.116×列宽，取 0.02
# 能捞回墨量最低的那两条（另两条靠「矮格墨满」代价 + 已有候选解决）。
def _runs_of(mask: np.ndarray) -> list[tuple[int, int]]:
    """布尔序列里连续 True 的段 [(起, 止含), ...]。"""
    out: list[tuple[int, int]] = []
    start: int | None = None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i - 1)); start = None
    if start is not None:
        out.append((start, len(mask) - 1))
    return out


# 极低墨候选（见 fit_row_boundaries 里的说明）：墨量低于此比例×列宽的行直接进候选，
# 不问凸出度——`find_valleys` 的凸出度过滤会把「浅而干净」的谷滤掉（vol01/68 c8 的
# 理想切点墨量只有 1px 却落选），而**代价项选不了一个不在候选集里的点**。
# 0.12 是 47 条人裁切线金标扫出来的：0.02/0.05/0.08/0.12 四档里 0.12 命中最多
# （moved 14/19）且不弄坏任何 ok（25/25 仍 0px）；0.05、0.08 反而各弄坏 1 条
# ——**不是单调的，别顺手往中间调**。
LOW_INK_FRAC = 0.12
LOW_INK_SEP = 12          # 与已有候选的最小间距（px），免得同一条缝挤进两个点

#: 周期锚定候选（2026-09-19）：每个候选 v 在 v±period 处、±这么多像素内没有候选就补一个
#: （取那一小段里曲线最低的行）。0 = 关。为什么要有它见 `fit_row_boundaries` 里的注释。
PERIOD_CAND_GUARD = 6.0
#: 只在首/末锚点窗口之外补（True）——首锚点窗口有自己的一套（顶格/抬头补窗顶候选）。
PERIOD_CAND_INTERIOR_ONLY = True
#: 落点是低墨行、且 ±这么多像素内已有一个**同样干净**的候选时不补（那条缝早有代表点，
#: 再补只是把同一条缝挤成两个点，DP 在零墨段里按间距挑，本来切在缝中心的格线会挪几
#: 像素）。附近的候选不干净（切在墨上的波谷）就照补——干净的锚定点正是要替掉它。
#: 0 = 关。
PERIOD_CAND_LOWINK_SEP = 0.0

#: 切点墨量项的权重（`ink_lam`）。DP 每一步都加一份「切在这里要穿多少墨」，
#: 原先权重恒为 1，与间距项 `lam·dev²` **量级差两个数量级**——北行日錄全书实测
#: λ·dev² 中位 0.0005、p95 0.0120，而一条**真字缝**的墨量是 0.02~0.06。于是
#: 「一条真字缝」抵得上四十到一百多个格子的间距偏差，间距先验形同虚设。
#:
#: 后果是 DP **专挑绝对干净的位置切，哪怕那是字肚子里**：刻本里「三」「二」
#: 「一」这类横画分离的字，字内空隙比真字缝还干净（字缝下方常挂着下一个字的
#: 起笔）。bxgb p33c16「三節」实测：切在「三」第二、三横之间墨量 0.0000、
#: 切在「三」「節」之间墨量 0.0364，于是「三」被腰斩、上两横独占一格、第三横
#: 跟「節」挤一格。**格高统计查不出来**（64/95 px 对 period=70.5，两格都在
#: 正常波动内），只有对着图叠线才看得见。
#:
#: 0.8 是全书 970 列 A/B 扫出来的：修好 10 列切字（含上述 p33c16），另 35 列是
#: 空白格区内部的等价平移（新旧切点墨量皆 0，不碰字），**0 列变差**，还顺带
#: 把 2 列无解救回。**别再往下调**：0.5 时修好的涨到 36 列，但 p33c18/p48c02
#: 两列整列下移、切线从零墨位置挪到墨量 6~20 的字身上沿（逐列叠图确认），
#: 墨量项被压得太轻就不再拦「切在字上」了。0.8 与 0.5 之间没有再细扫。
INK_LAM = 0.8

#: 末格「墨跨够不够半个字」的判定里，`_ink_end` 之后再沿**笔画级**墨往下延伸（行墨 ≥ 这么多倍的
#: `blank_thresh`）（2026-09-25）。`blank_thresh` 是 0.08×列宽（vol02 ≈14.6px），「十」「千」下半
#: 只剩一根竖（行墨 10–12px）整截看不见——vol02 p148c6「莊公二十」的正确切法（2144/2254）两个切点
#: 都在候选里，却因末格「十」墨跨只算到 53px < 0.5 格被判不可行，DP 改走切进「二」横画间隙的路。
#:
#: **只用于下界判定，代价仍按旧墨跨算**。三版全书 A/B（逐列看图，overview 进度 Step3/13 §四）：
#: 代价也改用延伸值 → 修 2 坏 ≥3（可/義/本 的上沿被划给上一字）；仅在旧墨跨 <0.5 格时改用 → 修 2
#: 坏 1（p56c4「戶」首横被划给「門」——「一截宽横 + 细竖」与「十」形态一样，这个量分不开）；
#: 只判下界 → 修 1（p148c6）坏 0。0 = 关。
TAIL_STROKE_FRAC = 0.3

#: 人裁标了「这一列非均匀」时用的间距先验强度（2026-09-20，用户定）。
#:
#: 默认 `lam=0.3` 的二次方惩罚假设「一列里各字等距」，绝大多数列成立。但刻工
#: 遇到长衔名/长句时会**前疏后密**：bxgb p33c19 前 2 字占 155px（平均 77.5）、
#: 后 20 字占 1326px（平均 66.3），DP 为了把首格拉回 67px 把「尉」（实测墨跨
#: 24..119，95px）从中间劈成 57+62 两格，整列随之错位一格，末尾「白琮」反而
#: 各占 88/90px。
#:
#: 代价账（p_shared=67.3）：正解给「尉」95px 要吃 λ·dev² = 0.3×0.41² = 0.0507，
#: 劈成两格只要 0.0070+0.0019 = 0.0089，而劈开处的墨只有 0.098——**间距先验比
#: 墨量判据贵五倍**，DP 必然选劈。降到 0.08 后正解代价 0.0135，劈开不再划算。
#:
#: 只对人裁标过 `uniform=false` 的列生效。全书 967 列实测把它全局铺开也只动
#: 2 列（都变好、0 变差），但那是**这本书**的结论：等距是版式常识，没有证据
#: 就整体放宽，等于拿一列的收益赌其余列的先验，所以仍限定在勾选列。
NONUNIFORM_LAM = 0.08

SLOT_MASK_PEN = 0.5
"""逐格结构先验（`slot_mask`，2026-10-19）的罚分：先验说这一格有字、切出来却是空格，罚这么多；
先验说空、切出来有字，按「像字的墨行」占比罚（见 `SLOT_MASK_ROWS`）。

来历：殿本 vol01–10 离线实测（`research/dzg_struct_prior/`，daizhige 逐列本当先验），普通正文页
逐格全对 95.76% → 98.51%，劈字（三→一+二）19 → 0；PEN 只试了这一档，没有扫。
**只给字数不够**：DP 的格数是物理格（空格也占一格），「三」被劈开时吃掉的是列尾一个空格，
字数先验表达不了「哪一格该空」；掩码保住 21 格网格，格号不漂。"""

SLOT_MASK_ROWS = 0.3
"""「该空」格的罚分在像字的墨行（≥ 空白阈值、< 0.5 列宽的行，与 `drop_lam` 同口径）占 period 的
这个比例时罚满。版框横线是满宽密行、不计——列首/列尾的框线墨不管怎么切都在那一格里，
按总墨量罚会逼 DP 把上面的字并格来躲框线（离线首版实测，vol04「萬一」「等恪」被并）。"""

CELL_KINDS = ("char", "blank", "jiazhu_a", "jiazhu_b", "jiazhu_solo")
"""`jiazhu_solo`（2026-09-20 加）＝**單行小注**：小字只占列宽右半、左半空着
（bxgb 给人名作注的版式，`jiazhu_split.solo_notes`）。它**不是** `jiazhu_a`
——此前借 `jiazhu_a` 的壳存（当成"只有 a 半的段"），三处下游都因此对不上：
`Cell.sub` 给 `"a"`，而 Step4 起的记录（`CharRec`→`AdmitRec`）一律 `sub=None`
（`cell_shrink` 把半宽格合成满宽格再交 extractor 重判，extractor 没有單行判据），
于是 9.1 的 join 78 格查空报"产物过期"、字流证人对齐的 OCR 锚按 `(slot, sub)`
配不上（bxgb 全书 78 个單行格没有一条 witness 标签）。單行注本来就是一个字、
照 slot 顺序**就地读**，`sub=None` 才是对的记法。
所以它自成一类：`sub` 为 None（不进 a/b 配对与段读序），`x0/x1` 记右半那截，
`gap_center` 记小注左缘。**只有 a 半的雙行段尾（`adopt_run_tails` 的
`tail_a`）仍是 `jiazhu_a`**——那是段的一部分，读序要跟段走，与單行注是两回事。

**不含 `"raised"`**（2026-09-01 改，用户定：「不需要区分抬头和普通字。
它们都是字，按坐标来区分位置」）。「抬头」不是一种跟"字/空白/夹注"并列的
内容类型——它是同一个字的**位置**信息（顶边有没有伸到版框线以上），跟
"这一格里是什么"是两个维度，硬塞进同一个 `kind` 枚举会让分类互相打架
（`Cell.raised` 见下）。

试标 5 列 39 格金标时踩出来的：`kind` 还叫 `"raised"` 那版，标注页给了
单格裁紧图，人只能看见格子本身，看不见它相对版框线的位置——两格真正
「顶边伸到版框线以上」的格子（vol01/33 col2 的"天""而"）人都标成了"字"，
不是标错，是那道题问的就是坐标问题、裁紧图里根本看不出坐标。改成
`Cell.raised` 之后，这两格重新算是 `kind="char", raised=True`，跟人标的
"字"完全对上——不用重标，是分类口径本来就问岔了。
"""


@dataclass
class Cell:
    """一个字格。坐标一律在 **Step 2 输出的列图** 里（标准图像坐标系：
    左上角原点、x 向右、y 向下），不是页面坐标——列图矫正之后已经不是页面
    的一部分了（Step 2 的约定，这里沿用）。

    - `slot`：格号，从上到下递增，**正文格从 1 开始，抬头多出来的格用负数**
      （倒数第一个抬头格是 -1，再往上 -2、-3……），**跳过 0**——这样"同一个
      slot 数字"跨列指的是同一条物理网格线：正文列的 slot 1 和抬头列
      （不管抬头挤没挤出额外格）的 slot 1 永远是版框下同一条起始线，抬头
      多占的格另算在负数区，不会把正文格往后挤。一格夹注会发出两个 `Cell`，
      `slot` 相同、`kind` 分别是 `jiazhu_a`/`jiazhu_b`。
    - `x0/x1`：正常格是整个内容窗口（界行已剥掉）；夹注半格是各自那半边——
      `jiazhu_a` = 缝右（`[gap_center, x_hi]`），`jiazhu_b` = 缝左。
      **a 是右子列、先读**（双行小注先右行后左行）。單行小注 `jiazhu_solo`
      也只占右半（`[小注左缘, x_hi]`），但**独立成格、不配对**，`sub` 为 None。
    - `order`：本列的阅读序，从 1 开始。正文格按 slot 升序；连续夹注段整体
      插在段位上，段内先 a 全部、再 b 全部（见 `reading_order`）。
    - `gap_center`：夹注格的缝中心 x（a/b 两半共用同一个值），非夹注为 None。
    - `ink_ratio`：格内墨占比（在裁紧前的格框上算，`< min_ink_ratio` 判空白）。
    - `raised`：这一格顶边有没有伸到 `border_top` 以上，纯几何量（`y0` 跟
      `border_top` 比大小），不进 `kind`——见上面 `CELL_KINDS` 的说明。跟
      `slot` 是不是负数是两件事：`n_raised=0` 的「抬头但格数不变」列，
      slot 1 本身也会是 `raised=True`；`slot` 负数只说明"这一格是多出来
      的格"，不代表它一定伸到版框线以上（理论上不会不伸，但这两个字段各自
      独立计算，不互相推导）。
    """

    slot: int
    y0: float
    y1: float
    x0: float
    x1: float
    kind: str
    order: int = 0
    gap_center: float | None = None
    ink_ratio: float = 0.0
    raised: bool = False
    suspect_jiazhu_body: bool = False  # 这一格可能是被缝位骗过的整宽正文字
                                        # （型 1），见
                                        # jiazhu_split.suspect_full_width_cells；
                                        # 只标记不改切分，人工审查用
    seam_top: list[int] | None = None
    seam_bottom: list[int] | None = None
    """折线切分（2026-09-05，见 `seg/seam.py`）：与上/下邻格之间的缝，列图坐标下每个 x
    （从内容窗口 `x0` 起）一个 y。None = 直线切点处没墨，格线就是直线。上缝：行 < y 的
    像素属上一格；下缝：行 ≥ y 的像素属下一格。只在 char–char 相邻且直线穿墨时才算。"""

    @property
    def sub(self) -> str | None:
        """夹注半格的 `"a"`/`"b"`，非夹注为 None（对齐生产 CharInstance.sub）。
        `jiazhu_solo` 也是 None——它不参与 a/b 配对，读序按 slot 就地排。"""
        if self.kind == "jiazhu_a":
            return "a"
        if self.kind == "jiazhu_b":
            return "b"
        return None


@dataclass
class SeamCandidate:
    """切点的一条可选切线（列图坐标）。见 `products/kinds/cells.py` 同名模型。"""
    kind: str                      # straight | seam_narrow | seam_wide | unet_seam | period_up | period_dn（后三种是 L3 扩池加的）
    y: list[int] | None = None     # 折线逐列 y（从 content_x[0] 起）；straight 为 None
    seam_ink: int = 0
    dev_max: int = 0
    agree: float | None = None     # U-Net 裁判给的一致率 [0,1]（seg/cut_select.py）；没过裁判为 None
    dis_unet: int | None = None    # 与 U-Net 归属分歧的最大连通块面积 px（L2′ 升级门槛看它）


@dataclass
class CutPointCandidates:
    """第 k 个切点（slot k 与 slot k+1 之间）的全部候选。见 `products/kinds/cells.py`。"""
    k: int
    y: float                       # 直线位置（= boundaries[k]）
    slot_above: int
    slot_below: int
    candidates: list[SeamCandidate] = field(default_factory=list)
    chosen: int | None = None
    chosen_by: str | None = None   # rule（现役规则）| unet（裁判改选）| human（裁决表收敛）
    escalate: bool = False         # L2′：所选切法与 U-Net 分歧块 ≥ ESCALATE_BLOB，本层拿不准，交下游再审（不改选法）
    escalate_reason: str | None = None
    origin: str = "touching"       # touching（直线穿墨的粘连切点）| split_suspect（L0′：直线干净但一矮一高且矮格墨满）


@dataclass
class RowBoundaryResult:
    boundaries: list[float]  # n_slots+1 个点，boundaries[k]..boundaries[k+1] 是第 k 格
    blank_intervals: list[tuple[int, int]]
    valleys: list[int]
    period: float
    cells: list[Cell] = field(default_factory=list)
    """格子列表（Step 3 的正式产物）。`fit_row_boundaries` 只有行投影、拿不到
    图像，判不了类型，所以留空；走 `segment_column`（Step 3 的正门，输入是
    Step 2 的列图）才会填。"""
    content_x: tuple[float, float] | None = None
    """内容窗口 `[x_lo, x_hi)`：列图两侧的界行/版框竖线剥掉之后剩下的范围。"""
    cut_candidates: list[CutPointCandidates] = field(default_factory=list)
    """直线格线穿墨的 char–char 相邻处的全部候选切线；下游可据此选切分方案。"""
    bottom_bar_y: float | None = None
    """列图里 `border_bottom` 之上认出的下版框线上沿（`find_bottom_frame_bar`）；
    认出来了 DP 的下界就是它，没认出来为 None（下界照旧用 `border_bottom`）。"""
    row_split_extra: int = 0
    """书级 `row_split`（雙行小注按小字分行）让本列比大字格网多出的格数；0＝没切过（`boundaries` 就是物理格线）。"""


#: 列旗：书级 `jiazhu_step.row_split` 切过的列（后接 +N＝多出的格号数）。Step3 写、闸3 认，见 `row_split_extra`。
ROW_SPLIT_FLAG = "jiazhu_row_split"


def row_split_extra(flags) -> int:
    """列旗里 `row_split` 多出的格号数（没切过为 0）。"""
    for f in flags or ():
        if f.startswith(ROW_SPLIT_FLAG):
            num = f[len(ROW_SPLIT_FLAG):].split("：", 1)[0]
            return int(num) if num.lstrip("+-").isdigit() else 0
    return 0


_PAIR_MEMO: "dict[tuple, dict]" = {}
_PAIR_MEMO_MAX = 32
"""跨调用的内部转移代价记忆（2026-11-03，全唐文 CPU 提速）。row_segment 挑格网时同一列要切十几遍，
每遍都重算一张 (m×m) 的 `step_cost` 矩阵——全唐文册06 p27 一页 113 万次调用、占 DP 时间大半。
内部转移 `step_cost(ya, yb)`（interior=True、last=False）只依赖曲线与下面 key 里的这些标量，
与格数、首末锚点、top_slack、逐格先验都无关，所以按「曲线内容 + 标量」存逐对结果。
存的就是同一个函数的返回值，DP 逐位不变。只留最近 `_PAIR_MEMO_MAX` 条曲线（一列一条）。"""
_MISS = object()


def _pair_memo(cmax: np.ndarray, scalars: tuple) -> dict:
    import hashlib
    key = (hashlib.blake2b(np.ascontiguousarray(cmax).tobytes(), digest_size=16).digest(), cmax.shape, scalars)
    d = _PAIR_MEMO.get(key)
    if d is None:
        if len(_PAIR_MEMO) >= _PAIR_MEMO_MAX:
            _PAIR_MEMO.pop(next(iter(_PAIR_MEMO)))
        d = _PAIR_MEMO[key] = {}
    return d


def _bounded_elastic_dp(x1: float, x2: float, valleys: np.ndarray, valley_ink: np.ndarray,
                         period: float, eps: float, lo_ratio: float, hi_ratio: float,
                         y1_max_frac: float, y2_max_frac: float, lam: float,
                         n_slots: int, top_slack: float = 0.0,
                         curve: np.ndarray | None = None, blank_thresh: float = 0.0,
                         blank_cost: float = 0.05, blank_min_gap: float = 2.0,
                         tail_trim: bool = True,
                         blank_full_ratio: float = 0.8,
                         blank_cost_full: float = 0.01,
                         blank_lam_frac: float = 0.1,
                         blank_min_ratio: float = BLANK_MIN_RATIO,
                         drop_lam: float = 0.3,
                         lam4: float = 0.0,
                         mass_lam: float = 1.0,
                         mass_h: float = 0.79,
                         mass_min: float = 0.100,
                         cell_w: float = 0.0,
                         ink_lam: float = INK_LAM,
                         slot_mask: Sequence[bool | None] | None = None,
                         slot_mask_pen: float = SLOT_MASK_PEN,
                         slot_mask_rows: float = SLOT_MASK_ROWS,
                         slot_scale: Sequence[float] | None = None) -> list[float] | None:
    """弹性 DP。三层约束见模块头；2026-09-05 按切线金标（250 条）加了两条规则：

    **空白格不吃间距下界。** 列里少一个字（段末、抬头留白、脱字）时，原来每格硬性
    ≥ 0.7·period，缺的那一格只能摊到邻近 2–4 个字上，每条格线偏 30–58px——金标里
    21 条大幅错切有 19 条是这个（`doc/design/step3_touching_and_jiazhu.md` §1.2）。
    现在两候选之间**没有墨**（`curve` 在区间内最大值 < `blank_thresh`）就算空白格：
    高度只需 ≥ `blank_min_gap`，不吃 λ 的间距惩罚，但每个收固定代价 `blank_cost`
    ——不收的话 DP 会在宽缝里白造空白格、把两个矮字并成一格（实测最大偏差 243px）；
    0.05 与"切在墨上"的典型代价同量级，只有确实缺字时才划算。

    **列尾格按墨算高。** 列尾常有留白/版框残渣，最后一格若把它们全算进去就超过
    上界，DP 只好把倒数第二条格线往上挪进末字（金标里列尾格线占大幅错切 6/21）。
    `tail_trim` 时，到末锚点这一步的高度只算到最后一行有墨处。

    **整格空白便宜，碎空白贵（2026-09-08）。** `blank_cost` 一律 0.05 时，DP 宁可把
    首字劈成两格也不认那个空格位：vol01/17 c7「示」——首格空白 100px 后是「示」，
    顶横与「小」之间那道字内空隙墨量为 0，切在那里两格 127/85 的间距代价只有 0.025，
    而认空白格要 0.05，于是空格位被「示」的两半吃掉、整列格位错一位（两册前 50 页
    同型 6 列）。反过来 vol01/5 整页每列把 120px 的首格空白劈成两个 60px 空白格
    （21 格硬凑）。空白段高度 ≥ `blank_full_ratio`·period 的是**一个字位**，只收
    `blank_cost_full`；短的仍收 `blank_cost`——0.05 挡的是「宽缝里白造空白格、
    两个矮字并成一格」，那种缝远不到 0.8 格。

    **锚点之外的墨要计价（2026-09-08）。** 首锚点之上、末锚点之下的墨行不属于任何
    格，等于被丢掉，原来一分钱不收。于是 vol01/48 c5「五朝聖訓」抬头列：首锚点落
    在「五」的字内空隙（y=54），上半个「五」扔在格外，「五」的下半与「朝」并成一格
    （1.33 格高，代价只有 0.033），再用一个空白格凑满格数；vol01/60 c7「畜」、
    vol02/71 c7「殆」的末锚点落在字内，字的下沿留在格外被截断。现在两端各按
    `drop_lam × 丢掉的墨行数 / period` 计价——只数「有墨但不是框线级密行」的行
    （行墨 ≥ blank_thresh 且 < 0.5 列宽）：版框横线是密行，不该逼着锚点往框外跑。

    `curve` 为 None 时退回旧行为（无空白格规则、无尾裁）。

    **逐格结构先验 `slot_mask`（2026-10-19，缺省 None = 关，关时逐位不变）。** 长度等于 `n_slots`，
    第 k 项说物理第 k+1 格（从上往下）：True 该空、False 该有字、None 不管。每一格按自己的
    k 加罚分——该有字却空罚 `slot_mask_pen`，该空却有字按像字墨行占比罚（上限同一个值，
    口径见 `SLOT_MASK_ROWS`）。罚分是软的：先验与图像不一致（版本异文、转写错）时 DP 仍有解。
    长度对不上（比如调用方给的是正文格数、这一列又补了抬头格）就当没给。
    """
    y1_max = y1_max_frac * period
    y2_max = y2_max_frac * period
    x1_eff = x1 - top_slack
    cand0 = [(v, ink) for v, ink in zip(valleys, valley_ink) if x1_eff <= v <= x1 + y1_max]
    candN = [(v, ink) for v, ink in zip(valleys, valley_ink) if x2 - y2_max <= v <= x2]
    if top_slack > 0:
        # **顶格 / 抬头列要显式补一个「窗口最上端」候选**（2026-09-03 加）。
        # 这类列的首字顶边贴着列图边缘，它**上面没有字缝**——`find_valleys`
        # 在那一带只挑得到首字**内部**的笔画间隙。实测：
        #   vol01/141 c7「諭」顶边 y=0，窗口 [-58,58] 内唯一候选 y=52（字内部）；
        #   vol01/33 c8 真墨起 y=33，窗口 [0,206] 内候选 72/150，全在墨之后。
        # DP 只能在这些点里挑，首字的头必然被切掉。把窗口往上开（`top_slack`）
        # 解决不了：开出去的区间里根本没有候选点。
        # 所以补一个 `max(0, x1 - top_slack)`（窗口最上端，夹到图内），墨量给 0
        # ——那一行要么是版框、要么是列图边缘，都不是字。DP 于是能在「切在字
        # 内」和「从窗口顶端起」之间按代价选，后者间距更接近 period、代价更低。
        # `top_slack > 0` 是 column_gate 给的「这一列可能顶格/抬头」信号。
        head = max(0.0, x1 - top_slack)
        if not any(abs(v - head) < 1e-6 for v, _ in cand0):
            cand0.append((head, 0.0))
    if not cand0:
        cand0 = [(x1 + y1_max * 0.4, 0.05)]
    if not candN:
        candN = [(x2 - y2_max * 0.4, 0.05)]

    n_interior = n_slots - 1
    mid = sorted(
        [(v, ink) for v, ink in zip(valleys, valley_ink) if x1_eff < v < x2], key=lambda t: t[0]
    )
    m_count = len(mid)
    if m_count < n_interior:
        return None

    cmax = None if curve is None else np.asarray(curve, dtype=np.float64)
    # 曲线本身就是「每行的墨像素数」，前缀和一取就是任意区间的墨像素总数——
    # 「矮格墨满」判据要的绝对墨量正是它，不必另喂图（2026-09-08）。
    csum = None if cmax is None else np.concatenate(([0.0], np.cumsum(cmax)))

    # 性能（2026-09-10）：这几个内部函数在一列的 DP 里要调 3~8 万次，每次都是
    # 几十元素的小数组——numpy 的调用开销（连续几次 dtype 检查/ufunc 分派）比
    # 数据本身的计算量还大。数值上完全等价的前提下，改用 Python list + 前缀和，
    # 把「跨语言边界」的次数从 O(调用数×4) 降到 O(1)（这里，一次性转换）。
    cmax_list: list[float] = [] if cmax is None else cmax.tolist()
    csum_list: list[float] = [] if csum is None else csum.tolist()
    n_cmax = len(cmax_list)

    # 记忆化（2026-09-10）：DP 表填充时同一个候选点会在不同 (k, mp) 组合里反复
    # 当 y_prev/y 用——实测同一列里 round() 的实参重复率 99.8%（128 万次调用只有
    # 1948 个不同取值）。这几个函数只依赖取整后的 (a, b) 整数区间，缓存住就把
    # 「同一区间是否空白/墨量多少」的重复计算免掉，不改变任何返回值。

    @functools.lru_cache(maxsize=None)
    def _ink_mass_i(a: int, b: int) -> float:
        if not csum_list or cell_w <= 0:
            return 0.0
        a = min(max(a, 0), n_cmax)
        b = min(max(b, 0), n_cmax)
        return (csum_list[b] - csum_list[a]) / (period * cell_w)

    def _ink_mass(ya: float, yb: float) -> float:
        """[ya, yb) 的绝对墨量 = 墨像素 ÷（一格标准面积 period × 格宽）。

        分母用 **period** 而不是本格高：要问的正是「这一格里的墨够不够一个整字」，
        拿本格高归一化会把矮格自动抹平，恰恰抹掉信号（判据来源见
        `eval/touching.split_char_boundaries`，47 条人裁金标标定）。
        """
        return _ink_mass_i(round(min(ya, yb)), round(max(ya, yb)))

    @functools.lru_cache(maxsize=None)
    def _is_blank_i(a: int, b: int) -> bool:
        if not cmax_list:
            return False
        if b <= a:
            return True
        lo, hi = max(0, a), min(n_cmax, b + 1)
        if lo >= hi:
            return True
        # 前缀计数（2026-11-03）：「是否空白」=「区间里有没有一行墨 ≥ 阈值」，O(1)。
        # 原先逐行短路循环，全唐文 4296×6065 图上一页 76 万个不同区间、占 row_segment 5%。
        return inked_cnt[hi] == inked_cnt[lo]

    def _is_blank(ya: float, yb: float) -> bool:
        return _is_blank_i(round(min(ya, yb)), round(max(ya, yb)))

    dense_thresh = blank_thresh * (0.5 / 0.08)   # blank_thresh = 0.08·列宽 → 0.5·列宽
    # 前缀计数：cnt[i] = 前 i 行里满足条件的行数（与逐行判同一组比较，结果逐位相同）
    inked_cnt = list(itertools.accumulate((v >= blank_thresh for v in cmax_list), initial=0))
    dropped_cnt = list(itertools.accumulate(
        (blank_thresh <= v < dense_thresh for v in cmax_list), initial=0))

    @functools.lru_cache(maxsize=None)
    def _dropped_rows_i(a: int, b: int) -> int:
        if not cmax_list or drop_lam <= 0:
            return 0
        lo, hi = max(0, a), min(n_cmax, b)
        if lo >= hi:
            return 0
        return dropped_cnt[hi] - dropped_cnt[lo]

    def _dropped_rows(ya: float, yb: float) -> int:
        """[ya, yb) 里会被丢掉的字墨行数：有墨、且不是框线级密行。"""
        return _dropped_rows_i(round(min(ya, yb)), round(max(ya, yb)))

    @functools.lru_cache(maxsize=None)
    def _ink_end_i(a: int, b: int) -> int | None:
        """返回最后一行有墨的下标；没有就 None（由外层退回原始 ya）。"""
        lo, hi = max(0, a), min(n_cmax, b + 1)
        for i in range(hi - 1, lo - 1, -1):
            if cmax_list[i] >= blank_thresh:
                return i
        return None

    def _ink_end(ya: float, yb: float) -> float:
        """[ya, yb] 内最后一行有墨的位置；没有就返回 ya。"""
        if not cmax_list:
            return yb
        i = _ink_end_i(round(ya), round(yb))
        return ya if i is None else float(i)

    stroke_thresh = blank_thresh * TAIL_STROKE_FRAC

    @functools.lru_cache(maxsize=None)
    def _stroke_end_i(a: int, b: int) -> int | None:
        i = _ink_end_i(a, b)
        if i is None or stroke_thresh <= 0:
            return i
        hi = min(n_cmax, b + 1)
        while i + 1 < hi and cmax_list[i + 1] >= stroke_thresh:
            i += 1
        return i

    def _stroke_end(ya: float, yb: float) -> float:
        """`_ink_end` 之后沿**笔画级**的墨（≥ stroke_thresh）连续往下延伸到的位置。"""
        if not cmax_list:
            return yb
        i = _stroke_end_i(round(ya), round(yb))
        return ya if i is None else float(i)

    @functools.lru_cache(maxsize=None)
    def _near_blank_i(a: int, b: int) -> bool:
        lo, hi = max(0, a), min(n_cmax, b)
        if lo >= hi:
            return True
        # 本步里最长的零墨段 ≥0.45 格高 → 这一格多半是「留白 + 字」，不是纯字距
        need = 0.45 * period
        blank_run = 0
        for i in range(lo, hi):
            if cmax_list[i] < blank_thresh:
                blank_run += 1
                if blank_run >= need:
                    return True
            else:
                blank_run = 0
        return False

    def _near_blank(ya: float, yb: float) -> bool:
        """这一步的上下邻区间里有没有空白——有就别用四次方（见 step_cost）。

        邻区间按**一格 period** 量，不按本步高度：本步被留白撑大时，用本步高度去量
        会越过空白段、量到再上面的字，漏判（vol02/29 c6「不」、47 c3「言」两列的
        首字就这么被四次方切掉顶横）。再加一条：本步区间自身若含大段零墨（首字前的
        留白），也算挨着空白。"""
        if not cmax_list:
            return False
        if _is_blank(ya - period, ya) or _is_blank(yb, yb + period):
            return True
        return _near_blank_i(round(ya), round(yb))

    def step_cost(y_prev: float, y: float, last: bool = False,
                  interior: bool = True, lo_scale: float = 1.0) -> float | None:
        gap = y - y_prev
        if gap < blank_min_gap:
            return None
        if _is_blank(y_prev, y):
            # 空白格：固定代价 + 很轻的间距项（λ 的 1/10）——只用来在等价切法之间
            # 偏向"接近一格高"，不然 DP 在整段空白里随便放，落点看候选顺序碰运气。
            # 上界收到 1.25·period：空白格是"一个字位"，1.7 格高的留白该是两个空白格
            # （vol01/141 c3：单个 160px 空白格让整列格位比人裁时少 1，裁决键全错位）。
            if gap > 1.25 * period:
                return None
            # 下界（2026-09-17）：空白格是「一个空着的字位」，不该只有十几像素。
            # 没有下界时 DP 会造碎空白格凑格数，害得后面整列相位错位——理由与
            # 实测分布见 BLANK_MIN_RATIO。首尾锚点那两段不走这里（它们由
            # y1_max/y2_max 管），所以这条只约束**列内**的空白格。
            if gap < blank_min_ratio * period:
                return None
            base = blank_cost_full if gap >= blank_full_ratio * period else blank_cost
            return base + blank_lam_frac * lam * ((gap - period) / period) ** 2
        g = gap
        g_lo = gap
        lo_eff = lo_ratio * lo_scale * period
        if last and tail_trim:
            # 末格只算到最后一行有墨处；**墨的跨度本身仍要够半个字**——不能用下界去
            # 兜（vol01/141 c3：24px 的版框残渣被兜成"末格"，当成字送进识别），但也不能
            # 用整格下界 0.7 卡（vol01/140 c1：末字墨跨 75px = 0.67·period 是真字）。
            # 字的墨跨通常是 0.75–0.85 格，残渣 0.1–0.3 格，取 0.5 分界。
            g = _ink_end(y_prev, y) - y_prev
            g_lo = g
            # 判「够不够半个字」时墨跨沿笔画级的墨往下延伸（TAIL_STROKE_FRAC）：「十」「千」下半只剩
            # 一根竖，行墨低于 blank_thresh，旧量法看不见，末格被判不可行。代价仍按 g 算，见常量注释。
            # 末格上沿自己切在墨上（切进下一个字的上半）时不延伸：那是「上一格吞了本字上半、
            # 本格只剩细笔尾巴」的形状（vol01 p95c5「庭」），延伸会给它开绿灯
            if 0 <= round(y_prev) < n_cmax and cmax_list[round(y_prev)] < stroke_thresh:
                g_lo = _stroke_end(y_prev, y) - y_prev
            lo_eff = 0.5 * period
        if not (lo_eff <= max(g, g_lo) and g <= hi_ratio * period):
            return None
        dev = (g - period) / period
        if not interior:
            return lam * dev ** 2
        # 紧挨空白格的那一步也不吃四次方：空白格的高度本来就被留白撑得不规则，
        # 加四次方会逼 DP 少认一个空白格、把首字劈成两格（实测 vol02/37 c3「京」
        # 0.076+0.196、41 c8「事」0.037+0.174 两列）。
        # lam4：极端偏离的四次方项（2026-09-08，vol01/36 c9「辩」、vol02/107 c8「書」）。
        # 上字与本字粘连、本字内部又有一道零墨空隙时，DP 把格线放进字内：一格 1.3P
        # + 一格 0.73P 的二次方代价只有 0.049，而切在粘连处要穿 0.15~0.3 的墨。四次方
        # 项在 ±15% 内几乎为零（0.0076×lam4/15），到 ±30% 才起作用，专治这种劈法。
        # **默认关（lam4=0）**：它确实能治 vol01/36 c9「辩」、vol02/107 c8「書」这类
        # 「上字粘连 + 本字内有零墨空隙」的劈字，但两册 p1–50 全量 A/B 显示它同时会把
        # 首字的顶横切掉——不设边界时误伤 6 列（京/注/事/言/割/不），限定「不挨锚点」
        # 后仍误伤 2 列，再补「不挨空白格」后 vol02/29 c6「不」仍救不回来。收益与代价
        # 纠缠在同一个量（格高偏离）上，靠加条件分不开；**要分开得有切线金标说话**
        # ——现有金标 243 条里没有这类样本。参数与实测留着，等金标扩到这类样本再定。
        # 打开前必读：`doc/segmentation_v2_pipeline.md`「切分缺陷逐类清账」。
        cost = lam * dev ** 2
        # 「矮格墨满」代价（2026-09-08，47 条人裁金标标定）：这一格既比正常字矮
        # （≤mass_h×period），墨量却够一个整字（≥mass_min）——那是被劈开的半个字，
        # 不是「一」「二」那样的扁字。金标实测扁字 0.034~0.066、半个字 0.105~0.195。
        # 只罚不禁：真有连续两个矮字时 DP 仍走得通，只是代价高一点。
        if mass_lam > 0 and g <= mass_h * period:
            m = _ink_mass(y_prev, y)
            if m >= mass_min:
                cost += mass_lam * (m - mass_min) / mass_min
        if _near_blank(y_prev, y):
            return cost
        return cost + lam4 * dev ** 4

    best: tuple[float, float, list[float], float] | None = None
    drop_cost_N = {vN: drop_lam * _dropped_rows(vN, x2) / period for vN, _ in candN}
    # 性能（2026-09-14）：内部转移代价 step_cost(mid[mp], mid[m]) 只依赖 (mp, m)，与格序 k、
    # 首锚点 v0 都无关，原来却在 k × v0 的循环里反复算（一列 150 万次调用，占 Step3 94% 时间）。
    # 先算一张 (m_count × m_count) 的代价矩阵 C（mp ≥ m 置 inf，等价于原来只遍历 mp < m），
    # 再按 k 向量化填表。**数值逐位相同**：total 的加法顺序保持 ((prev + c) + ink) + eps，
    # argmin 取首个最小值 = 原来「严格小于才更新」的取法（最小的 mp 胜出）。
    mid_y = [y for y, _ in mid]
    mid_ink = ink_lam * np.array([ink for _, ink in mid], dtype=np.float64)
    C = np.full((m_count, m_count), np.inf)
    memo = ({} if cmax is None else
            _pair_memo(cmax, (period, blank_min_gap, blank_thresh, blank_cost, blank_full_ratio, blank_cost_full,
                              blank_lam_frac, blank_min_ratio, lam, lo_ratio, hi_ratio, mass_lam, mass_h, mass_min,
                              cell_w, lam4, drop_lam, slot_mask_pen, slot_mask_rows)))
    for m in range(m_count):
        y = mid_y[m]
        for mp in range(m):
            k_ = (mid_y[mp], y)
            c = memo.get(k_, _MISS)
            if c is _MISS:
                c = memo[k_] = step_cost(mid_y[mp], y)
            if c is not None:
                C[mp, m] = c
    col_idx = np.arange(m_count)
    mask = list(slot_mask) if slot_mask is not None and len(slot_mask) == n_slots else None

    def _charlike(ya: float, yb: float) -> float:
        return min(1.0, _dropped_rows(ya, yb) / period / slot_mask_rows) if drop_lam > 0 else 0.0

    def _mask_pen(k: int, ya: float, yb: float) -> float:
        if mask is None or mask[k] is None:
            return 0.0
        if mask[k]:
            return slot_mask_pen * _charlike(ya, yb)
        return slot_mask_pen * float(_is_blank(ya, yb))

    # 中间格（第 k 步 = 物理第 k+1 格）的罚分只依赖 (mp, m) 与该格的先验，先按两种先验各算一张表
    PK: list[np.ndarray | None] | None = None
    if mask is not None:
        pen_blank = np.zeros((m_count, m_count))     # 先验「该空」
        pen_char = np.zeros((m_count, m_count))      # 先验「该有字」
        for m in range(m_count):
            for mp in range(m):
                if np.isfinite(C[mp, m]):
                    k_ = ("pen", mid_y[mp], mid_y[m])
                    pp = memo.get(k_)
                    if pp is None:
                        pp = memo[k_] = (slot_mask_pen * _charlike(mid_y[mp], mid_y[m]),
                                         slot_mask_pen * float(_is_blank(mid_y[mp], mid_y[m])))
                    pen_blank[mp, m], pen_char[mp, m] = pp
        PK = [None if k == 0 or mask[k] is None else (pen_blank if mask[k] else pen_char)
              for k in range(n_interior)]
    # 逐格目标高度（slot_scale，2026-12-15，全上古文题署列「一、二」等扁字比别字矮）：
    # 第 k 格的间距项由 lam·(g/P-1)² 换成 lam·(g/P-w_k)²，加性修正，不动 memo 里的原代价
    scl = [float(x) for x in slot_scale] if slot_scale is not None and len(slot_scale) == n_slots else None
    SK: dict[int, np.ndarray] = {}
    CK: dict[int, np.ndarray] = {}
    if scl is not None:
        gm = np.array(mid_y)[None, :] - np.array(mid_y)[:, None]
        for k in range(1, n_interior):
            w = scl[k]
            if abs(w - 1.0) > 1e-9:
                SK[k] = lam * (((gm / period - w) ** 2) - ((gm / period - 1.0) ** 2))
            if w < 1.0 - 1e-9:
                # 扁字格（「一」只剩一横，格高可到 0.5 格）：下界随目标高度降到 0.6×倍数×period
                ls = min(1.0, 0.6 * w / lo_ratio)
                Ck = np.full((m_count, m_count), np.inf)
                for m in range(m_count):
                    for mp in range(m):
                        k_ = ("lo", ls, mid_y[mp], mid_y[m])
                        c = memo.get(k_, _MISS)
                        if c is _MISS:
                            c = memo[k_] = step_cost(mid_y[mp], mid_y[m], lo_scale=ls)
                        if c is not None:
                            Ck[mp, m] = c
                CK[k] = Ck
    def _sc(k: int, ya: float, yb: float) -> float:
        w = scl[k] if scl is not None else 1.0
        if abs(w - 1.0) < 1e-9:
            return 0.0
        g_ = (yb - ya) / period
        return lam * ((g_ - w) ** 2 - (g_ - 1.0) ** 2)
    for v0, _ink0 in cand0:
        drop_cost_0 = drop_lam * _dropped_rows(x1_eff, v0) / period
        dp_cost = np.full((n_interior, m_count), np.inf)
        dp_prev = np.full((n_interior, m_count), -1, dtype=int)
        for m in range(m_count):
            y, ink = mid[m]
            c = step_cost(v0, y, interior=False)
            if c is not None:
                dp_cost[0, m] = c + ink_lam * ink + eps + drop_cost_0 + _mask_pen(0, v0, y) + _sc(0, v0, y)
        for k in range(1, n_interior):
            tot = dp_cost[k - 1][:, None] + (CK[k] if k in CK else C)
            if PK is not None and PK[k] is not None:
                tot = tot + PK[k]
            if k in SK:
                tot = tot + SK[k]
            tot = tot + mid_ink[None, :]
            tot = tot + eps
            arg = np.argmin(tot, axis=0)
            mn = tot[arg, col_idx]
            fin = np.isfinite(mn)
            dp_cost[k, fin] = mn[fin]
            dp_prev[k, fin] = arg[fin]
        k_last = n_interior - 1
        for m in range(m_count):
            if not np.isfinite(dp_cost[k_last, m]):
                continue
            y, _ = mid[m]
            for vN, _inkN in candN:
                c = step_cost(y, vN, last=True, interior=False)
                if c is None:
                    continue
                total = dp_cost[k_last, m] + c + drop_cost_N[vN] + _mask_pen(n_slots - 1, y, vN) + _sc(n_slots - 1, y, vN)
                if best is None or total < best[0]:
                    path = [0.0] * n_interior
                    idx = m
                    for kk in range(k_last, -1, -1):
                        path[kk] = mid[idx][0]
                        idx = dp_prev[kk, idx]
                        if idx == -1:
                            break
                    best = (total, v0, path, vN)
    if best is None:
        return None
    _, v0, path, vN = best
    return [v0] + path + [vN]


def fit_row_boundaries(row_proj: np.ndarray, dst_w: int, border_top: float, border_bottom: float,
                        period: float, n_slots: int = 21, eps: float = 0.01, lam: float = 0.3,
                        lo_ratio: float = 0.7, hi_ratio: float = 1.5,
                        y1_max_frac: float = 0.5, y2_max_frac: float = 0.3,
                        blank_thresh_frac: float = 0.08, synth_step: int = 20,
                        top_slack: float = 0.0, snap_raw: int = 3,
                        blank_cost: float = 0.05, tail_trim: bool = True,
                        blank_full_ratio: float = 0.8,
                        blank_cost_full: float = 0.01,
                        blank_lam_frac: float = 0.1,
                        blank_min_ratio: float = BLANK_MIN_RATIO,
                        drop_lam: float = 0.3,
                        lam4: float = 0.0,
                        mass_lam: float = 1.0,
                        mass_h: float = 0.79,
                        mass_min: float = 0.100,
                        ink_lam: float = INK_LAM,
                        slot_mask: Sequence[bool | None] | None = None,
                        slot_mask_pen: float = SLOT_MASK_PEN,
                        slot_mask_rows: float = SLOT_MASK_ROWS,
                        slot_scale: Sequence[float] | None = None) -> RowBoundaryResult | None:
    """一列的行投影 → n_slots 个字格的 n_slots+1 条边界。

    `period` 是这一页的共享周期先验（调用方用 `estimate_shared_period` 算，
    不要传本列自己的 `estimate_period` 结果——单列自估可能有系统偏差，正是
    共享先验要解决的问题）。返回 None 表示在给定约束下找不到可行解（约束
    卡太紧，或这一列的候选点确实撑不出 n_slots 个格子）。

    `top_slack`：**抬头列专用**，默认 0 不影响普通列。首锚点(cand0)的候选
    窗口从 `[border_top, border_top+y1_max]` 放宽成
    `[border_top-top_slack, border_top+y1_max]`，允许首字顶边界落在版框线
    以上——抬头惯例会把首字整体抬高、甚至顶到版框线以上表达尊重。
    **抬头列直接给 `top_slack=border_top`（开到列图顶端）**，不要按 period
    的倍数抠：vol01/33 实测 1×period 时列2 误差 88px（金标首点就在窗口外
    3px），开到顶端后降到 12.3px，且 1.2×~2.5× 逐档结果完全一样；开错的
    代价也只有 0.9~1.2px。
    **这只解决"首字在哪"，不解决"这一列到底该有几个字格"**：抬头列的实际
    字数可能比普通列多一个（腾出的抬头空间够塞一个字），也可能不多（只是
    整体往上挪），`n_slots` 仍需调用方按页面版式常识/人工核校提供，本模块
    不负责判断——vol01/33 的实测（4 个抬头列里 3 个多一字、1 个不多）表明
    这件事没有可靠的纯信号判据（装饰性花边墨量与真字墨量在这一页上分不
    开），见 `doc/design/row_boundaries_design.md`「抬头列」节。
    """
    curve = smooth_curve(np.asarray(row_proj, dtype=np.float64))
    valleys_all = find_valleys(curve, dst_w)
    thresh = blank_thresh_frac * dst_w
    intervals = find_blank_intervals(curve, thresh)
    # **空白区间里的真波谷要留下**（2026-09-03 改）。原先这里无条件剔除
    # `in_any_interval` 的真波谷、只留合成候选，于是 DP 在一堆假墨 0.03 的
    # 等间隔点里挑，挑中的点真实墨量可能远高于 0.03 —— 实测 vol01/24c1 格13：
    # 真波谷 y=1357 墨 0.000 被扔掉，换成合成点 y=1345（假墨 0.03、真墨 0.039），
    # DP 选了后者，格线穿字。按代价函数算干净点优 25 倍（0.0016 vs 0.0410），
    # 不是权重问题，是那个点**根本没进候选集**。
    # dev_set 实测：穿字格线 693 条里 318 条（46%）附近就有这样被扔掉的干净波谷。
    valid = list(valleys_all)
    valley_ink = [curve[v] / dst_w for v in valid]

    # **极低墨的行一律进候选**（2026-09-08，47 条人裁金标）：`find_valleys` 的凸出度
    # 过滤（prom_frac=0.10）会把「浅而干净」的谷滤掉——vol01/68 c8 人裁切点 y=698 墨量
    # 只有 1px（几乎全白，理想切点），却因为两侧抬升不够而落选，DP 只好切在 716（切进
    # 字里）。19 条 moved 里有 4 条是这个原因，加「矮格墨满」代价也救不回来：**代价项
    # 选不了一个不在候选集里的点**。
    # 只补墨量 < LOW_INK_FRAC×列宽 的行，且离已有候选 ≥`synth_guard`，不放宽凸出度
    # ——后者会让每列的候选点暴涨、把真字缝淹掉。
    # 连成一段的低墨行**只取一个代表点**（段中心）：整段逐行进候选时，DP 会在这一段
    # 里随便挑一个，把本来已经对的切点挤掉——实测 vol02/127 c1 人裁点 1520 自己就是
    # 波谷，却因为 1516~1533 同样零墨、全部进了候选而被挤到 1532（差 12px）。
    lowmask = np.asarray(curve) < LOW_INK_FRAC * dst_w
    for a, b in _runs_of(lowmask):
        y = (a + b) // 2
        if in_any_interval(y, intervals):
            continue          # 空白区间自有合成候选（synth），别在整段留白里再撒点
        if all(abs(y - v) >= LOW_INK_SEP for v in valid):
            valid.append(float(y))
            valley_ink.append(float(curve[y]) / dst_w)

    # 空白区间里若没有真波谷，仍补一批合成候选撑住可行性——**墨量必须用真值**
    # （2026-09-03 二改）。原先一律给固定 0.03，而空白区间的判据是
    # `< blank_thresh_frac`（默认 0.08），所以合成点的真实墨量最高可以到 0.08，
    # 给 0.03 等于**系统性低报**，DP 拿它跟真波谷比就被骗了：
    # 实测 vol01/26c2 格3 选中的合成点真墨 0.231（该处在"空白区间"里是因为
    # 区间按 8% 门槛切、这一小段冲高没把区间断开），旁边 23px 处有真波谷墨 0.000，
    # 代价 0.2554 vs 0.0524 干净点优 5 倍却没选上。
    # 一改（只保留区间内真波谷）之后仍有 90/462 条穿字是这个原因，全部
    # `选中点 ∉ find_valleys`——即全是合成点。用真墨之后它们不再有虚假优势；
    # 空白区真正空的地方墨本来就是 0，撑可行性的作用一点没丢。
    # 只在**离真波谷足够远**的位置补，免得同一条字缝既有真点又有假点。
    synth_guard = max(6, synth_step // 3)
    synth: list[float] = []
    synth_ink: list[float] = []
    for lo, hi in intervals:
        y = lo
        while y <= hi:
            if all(abs(y - v) >= synth_guard for v in valid):
                synth.append(float(y))
                synth_ink.append(float(curve[int(y)]) / dst_w if 0 <= int(y) < len(curve) else 0.03)
            y += synth_step

    # **周期锚定候选**（2026-09-19，bxgb 切线金标 234 条）。候选只来自波谷 + 低墨行 +
    # 空白区合成点，可两字**粘连**时那一条真缝既不是局部极小（凸出度够不着 0.10·W，
    # 旁边几像素就有更低的点）、也不是孤立的低墨行——它就不在候选集里。DP 面对
    # 「缺一个候选」的段只能错相位，而且一错就是一整段：bxgb p15c16 实测，868 之后
    # 候选 883/913/955，真缝 937 缺席；955→1004 只有 49px < 0.7·71 不可行，DP 从 955
    # 起一路偏 20~34px 切了 7 格，每条都切在墨 0.12~0.19 上（真缝墨 0~0.03）。代价
    # 函数没错——真缝路径总代价 0.28 对现役 1.14——是**选不了一个不在候选集里的点**，
    # 与上面低墨候选那条同一根因。
    # 给每个候选 v 在 v±period 处补一个候选（±PERIOD_CAND_GUARD 内没有候选才补，取那
    # 一小段里曲线最低的一行，墨量用真值）：只是把「按周期该有一条缝」的位置放进候选
    # 集，选不选仍由墨量 + 间距代价定。实测（scripts/seg_harness.py，内存里新旧对比）：
    #   bxgb 切线金标（最近格线口径）≤10px 80.4% → 92.8%，p90 21 → 7.8px，mean 6.1 → 3.4；
    #   R2x 42 → 21、R2 28 → 24（切在墨上的格线少了一半），折线金标 10 条好转 / 1 条变差
    #   （那 1 条是 p33c18，台子没套人裁的 n_slots=22，不作数）；
    #   「切在墨上且离最近零墨缝 ≥10px」探针全书 439 → 410 条，p15c16 从 8 条降到 0；
    #   vol01 522 条金标 ≤10px 97.1% → 97.7%，折线金标逐条无变差，R2 49 → 44。
    # **vol02 的「净负」是金标口径的假象**（2026-09-19 查实，别再照着它调参）。
    # 台子上 vol02 切线金标 ≤10px 94.8%（关）对 90.9%（开），看着是锚定弄坏了 9 条。
    # 逐条到图上看现役切点的墨：**9 条里 8 条切在零墨上、一个字都没伤**——它们落在
    # 首部 blank 格带来的宽零墨缝里（这 9 列全部首部有 blank 格），gold 只是标了同一条
    # 缝里的另一个位置，两个都干净。剩下 1 条（106:2:11）是真粘连：±25px 内行墨从没
    # 低于 0.11，gold 0.134 对现役 0.140，差 0.006，谈不上谁对。
    # 真正量「伤没伤字」的尺子上锚定是**更好**的：R2 46→43、R2x 69→59、clean 82.02%→82.23%。
    # 三条判别方向都试过且证伪（宽零墨缝守卫只救回 2/10；相邻格距偏离周期 BAD 中位 0.22
    # 对其它 0.09、但其它里 19.4% 也超；首部 blank 格 9 条里中 7 条、但全书 80% 的列都有）
    # ——本来就没有真缺陷可分，所以分不开。
    # 候选多了一到两成，DP 代价矩阵是 m² 的，单列耗时相应上去一点，可接受。
    # 两条边界，都是为了**只在需要的地方补**、不改动已经切对的列：
    # - 只补列**内部**（首/末锚点窗口之外）。首锚点窗口有自己的一套（顶格/抬头补窗顶
    #   候选、top_slack），往那里撒点会改抬头列的首格；
    # - 落点是低墨行（< LOW_INK_FRAC·W）、且 ±PERIOD_CAND_LOWINK_SEP 内已有一个同样干净的
    #   候选时不补——那条缝早已由波谷/低墨行代表，再补只是把同一条缝挤成两个点，DP 在
    #   零墨段里按间距挑一个，本来切在缝中心的格线会挪几像素（单测里 8px）。附近候选
    #   不干净时照补：bxgb 实测把这条守卫写成「附近有任何候选就不补」会把收益吐回去
    #   一小半（≤10px 92.8% → 91.5%，R2 24 → 30），因为要替掉的正是那些切在墨上的波谷。
    if PERIOD_CAND_GUARD > 0 and period > 0:
        if PERIOD_CAND_INTERIOR_ONLY:
            lo_in, hi_in = border_top + y1_max_frac * period, border_bottom - y2_max_frac * period
        else:
            lo_in, hi_in = border_top - 1, border_bottom + 1
        low_ink = LOW_INK_FRAC * dst_w
        base = sorted(set(valid + synth))
        have = list(base)
        extra: list[float] = []
        for v in base:
            for cand in (v - period, v + period):
                if not (lo_in <= cand <= hi_in):
                    continue
                if any(abs(cand - u) < PERIOD_CAND_GUARD for u in have):
                    continue
                a = max(0, int(round(cand - PERIOD_CAND_GUARD)))
                b = min(len(curve) - 1, int(round(cand + PERIOD_CAND_GUARD)))
                if b <= a:
                    continue
                y = float(a + int(np.argmin(curve[a:b + 1])))
                if any(abs(y - u) < PERIOD_CAND_GUARD for u in have):
                    continue
                if (PERIOD_CAND_LOWINK_SEP > 0 and curve[int(y)] < low_ink
                        and any(abs(y - u) < PERIOD_CAND_LOWINK_SEP and curve[int(u)] < low_ink
                                for u in have)):
                    continue          # 这条干净缝已有干净的代表点，不挤第二个
                have.append(y)
                extra.append(y)
        synth.extend(extra)
        synth_ink.extend(float(curve[int(y)]) / dst_w for y in extra)

    all_valleys = np.array(valid + synth, dtype=np.float64)
    all_ink = np.array(valley_ink + synth_ink, dtype=np.float64)
    order = np.argsort(all_valleys)
    all_valleys, all_ink = all_valleys[order], all_ink[order]

    # hi_ratio 默认 1.35 → 1.5（2026-09-05）：高字 + 矮字相邻时 1.35 卡死在真缝外 2px
    # （vol01/46 c7：真缝 2274 到底 2432 是 158px = 1.36×period），DP 被迫把线挪进末字；
    # 1.45 / 1.5 / 1.6 在 250 条金标上结果相同，取 1.5。并字的风险由 blank_cost 与
    # 墨量代价挡住（实测 R2 未增）。
    boundaries = _bounded_elastic_dp(
        border_top, border_bottom, all_valleys, all_ink, period, eps,
        lo_ratio, hi_ratio, y1_max_frac, y2_max_frac, lam, n_slots, top_slack,
        curve=curve, blank_thresh=thresh, blank_cost=blank_cost, tail_trim=tail_trim,
        blank_full_ratio=blank_full_ratio, blank_cost_full=blank_cost_full,
        blank_lam_frac=blank_lam_frac, blank_min_ratio=blank_min_ratio,
        drop_lam=drop_lam, lam4=lam4,
        mass_lam=mass_lam, mass_h=mass_h, mass_min=mass_min, cell_w=float(dst_w),
        ink_lam=ink_lam, slot_mask=slot_mask, slot_mask_pen=slot_mask_pen,
        slot_mask_rows=slot_mask_rows, slot_scale=slot_scale,
    )
    if boundaries is None and blank_min_ratio > 0.0:
        # 空白格下界是**偏好**不是硬约束：它挡的是「造碎空白格凑格数」，可有些列
        # （版式本身就有半格留白、或列尾残段）加了下界就整列无解——无解比相位错位
        # 更糟（这一列一个字都切不出来）。北行日錄全书 952 列实测：不回退时 7 列
        # 由有解变无解，回退后 0 列。所以先按下界解，解不出来再放开重来。
        boundaries = _bounded_elastic_dp(
            border_top, border_bottom, all_valleys, all_ink, period, eps,
            lo_ratio, hi_ratio, y1_max_frac, y2_max_frac, lam, n_slots, top_slack,
            curve=curve, blank_thresh=thresh, blank_cost=blank_cost, tail_trim=tail_trim,
            blank_full_ratio=blank_full_ratio, blank_cost_full=blank_cost_full,
            blank_lam_frac=blank_lam_frac, blank_min_ratio=0.0,
            drop_lam=drop_lam, lam4=lam4,
            mass_lam=mass_lam, mass_h=mass_h, mass_min=mass_min, cell_w=float(dst_w),
            ink_lam=ink_lam, slot_mask=slot_mask, slot_mask_pen=slot_mask_pen,
            slot_mask_rows=slot_mask_rows, slot_scale=slot_scale,
        )
    if boundaries is None:
        return None
    raw_proj = np.asarray(row_proj, dtype=np.float64)
    boundaries = _snap_to_raw_minimum(boundaries, raw_proj, snap_raw)
    boundaries = _snap_thin_stem_to_gap(boundaries, raw_proj, period, float(dst_w), lo_ratio, hi_ratio)
    return RowBoundaryResult(
        boundaries=boundaries, blank_intervals=intervals, valleys=valleys_all, period=period,
    )


def _snap_to_raw_minimum(bounds: list[float], raw: np.ndarray, radius: int) -> list[float]:
    """DP 定完位后，把每条边界在**原始**投影上微调到最近的更低点（±radius）。

    DP 全程跑在 `smooth_curve`（5 点均值）上——平滑是必须的，否则笔画间的小
    凹陷会制造大量噪声候选（模块头「候选只从波谷来」那条）。代价是**只有一
    两行宽的真字缝会被抹平**：实测 vol01/70c1，原始投影 y=1495 是 0.0000 的
    真缝，平滑后变成 0.0365，反而高于 y=1494 的 0.0343，DP 于是选了 1494，
    格线压在笔画上。这类窄缝正是刻本字距紧时的常态。

    微调只在 ±`radius` 内找原始投影的更低点，**不改变格位归属**（radius 远
    小于半个字距），也不影响 DP 的可行性判断——间距变化至多 2·radius。
    平局取离 DP 原选最近的，保持确定性。radius=0 关掉。
    """
    if radius <= 0 or raw.size == 0:
        return bounds
    n = raw.size
    out: list[float] = []
    for b in bounds:
        i = int(round(b))
        if not (0 <= i < n):
            out.append(b)
            continue
        lo, hi = max(0, i - radius), min(n, i + radius + 1)
        seg = raw[lo:hi]
        best_v = float(seg.min())
        if best_v < raw[i]:
            ties = [j for j in range(lo, hi) if raw[j] == best_v]
            out.append(float(min(ties, key=lambda j: (abs(j - i), j))))
        else:
            out.append(b)
    return out


def _snap_thin_stem_to_gap(bounds: list[float], raw: np.ndarray, period: float,
                           col_w: float, lo_ratio: float, hi_ratio: float) -> list[float]:
    """内部边界落在细竖笔／笔锋上（≤6% 列宽）、紧邻宽纯白缝（≥max(10, 0.08·P) 行、距离 ≤0.25·P）时，
    沿该细笔走到最近一侧白缝里侧（至多进 2px），避免把垂笔切进邻格（尤其夹注／空白格边界，后续
    `cut_candidates` 只看单字对单字会直接跳过；如全唐文 001:152:c8「鱗」／「八」）。
    只移相邻两格仍满足 `[lo_ratio·P, hi_ratio·P]` 的情形，且路径上每行必须都 ≤6% 列宽，绝不越过横画。"""
    n = raw.size
    if len(bounds) < 3 or n == 0 or period <= 0 or col_w <= 0:
        return bounds
    thin_max = 0.06 * col_w
    min_z = max(10, int(0.08 * period))
    max_d = int(0.25 * period)
    lo_h, hi_h = lo_ratio * period, hi_ratio * period
    out = list(bounds)
    for k in range(1, len(out) - 1):
        yb = int(round(out[k]))
        if not (0 <= yb < n) or raw[yb] <= 0 or raw[yb] > thin_max:
            continue
        cands: list[tuple[int, float]] = []
        for direction in (-1, 1):
            y = yb
            steps = 0
            while 0 <= y + direction < n and steps < max_d:
                y += direction
                steps += 1
                if raw[y] == 0:
                    z = 1
                    yy = y
                    while 0 <= yy + direction < n and raw[yy + direction] == 0:
                        yy += direction
                        z += 1
                    if z >= min_z:
                        ny = float(y + direction * min(2, z // 2))
                        h_up, h_dn = ny - out[k - 1], out[k + 1] - ny
                        if lo_h <= h_up <= hi_h and lo_h <= h_dn <= hi_h:
                            cands.append((steps, ny))
                    break
                if raw[y] > thin_max:
                    break
        if cands:
            cands.sort()
            out[k] = cands[0][1]
    return out



# ── Step 3 正门：列图 → 带类型的字格 ──────────────────────────


def find_content_window(col_gray: np.ndarray, ink_threshold: int = 128,
                         wall_ink_frac: float = 0.25, wall_pad: int = 3,
                         max_inset_frac: float = 0.15) -> tuple[int, int]:
    """列图两侧的界行/版框竖线占了几列像素 → 内容窗口 `[x_lo, x_hi)`。

    Step 2 的 `warp_column` 是**贴着两条界行**矫正的，列图最左最右两条就是
    界行本身。界行贯穿整列高度，不剥掉会连坐两处：
    - 行投影每一行凭空多出两坨常量墨（抬高空白判据的基线）；
    - 更要命的是夹注判据——`jiazhu_split.gap_center` 量的是"墨迹跨度占列距
      的比例"，界行让**每一格**的跨度都顶满列宽，`SPAN_T` 直接失效、所有格
      都像夹注。

    判据只用"贯穿性"：某个 x 上的墨占该列全高的比例 ≥ `wall_ink_frac` 才算
    墙。只从两侧往里啃，最多啃掉 `max_inset_frac` 的宽度——真字里也有又长又
    直的竖笔，限死啃食范围才不会把窗口啃穿。取窗口内**最靠内的那堵墙**
    （不是"第一个不是墙的 x"）：矫正后的界行常常是断续的，遇断口就停会把
    半条界行留在窗口里。

    两个阈值都是量出来的（vol02/171 九列）：
    - `wall_ink_frac=0.25`——真实界行**不是**贯穿到底的实线，这批页上量到的
      整列墨占比只有 0.30~1.00（刻版磨损 + 矫正错位），0.5 会漏掉一多半；
      正文字在边缘 28px 内的整列墨占比是 0.0x 量级，两者之间空得很。
    - `wall_pad=3`——界行的墨是**渐弱**的（实测某列 x=0..3 的单格墨量
      87/51/19/3），只按阈值切会把尾巴留在窗口里。留一格没关系（版式本来
      就有 20 多像素的 inset，生产量到 `inset_l=26/inset_r=22`），留半条
      界行则会让**每一格**的墨迹跨度都顶满列宽、夹注的 `SPAN_T` 判据直接
      失效——vol02/171 col4 的「出」「於」就是这么被误判成夹注的。
    """
    if col_gray.ndim == 3:
        col_gray = col_gray[:, :, 0]
    h, w = col_gray.shape[:2]
    ink = (col_gray < ink_threshold)
    frac = ink.sum(axis=0) / float(max(h, 1))
    max_inset = max(1, int(round(max_inset_frac * w)))
    x_lo = 0
    walls = np.flatnonzero(frac[:max_inset] >= wall_ink_frac)
    if walls.size:
        x_lo = int(walls[-1]) + 1 + wall_pad
    x_hi = w
    walls = np.flatnonzero(frac[w - max_inset:] >= wall_ink_frac)
    if walls.size:
        x_hi = w - max_inset + int(walls[0]) - wall_pad
    if x_hi - x_lo < w // 2:      # 啃过头了，宁可不剥
        return 0, w
    return x_lo, x_hi


#: 等距格线就近落进字缝：每条格线只在 ±SNAP_FRAC 格高内挪，挪到行墨最少的那一行（平手取离原位近的）
SNAP_FRAC = 0.2
#: 格线挪满 SNAP_FRAC 格的代价，以满行墨（列内行墨的 90 分位）计（1.44）
SNAP_DIST_W = 1.0


def snap_to_gaps(row_proj: np.ndarray, bounds: Sequence[float], period: float) -> list[float]:
    """等距格网（`impl/keben/row_grid`）的格线各自就近挪进字缝，格数、格号不变。刻本字常伸出名义格，
    直线格线会擦掉字头字脚；挪的范围 ±0.2 格，相邻两条之间至少还隔 0.6 格，不会交叉。
    就近优先（1.44）：每行的代价＝行墨／满行墨＋SNAP_DIST_W×挪的距离／窗口半宽，殿本格高一致要强制（用户 2026-11-01）。"""
    h = len(row_proj)
    sm = np.convolve(row_proj, np.ones(5) / 5.0, mode="same")
    r = max(1, int(round(SNAP_FRAC * period)))
    full = max(1.0, float(np.percentile(sm, 90))) if len(sm) else 1.0
    out = []
    for y in bounds:
        yi = int(round(min(max(y, 0.0), h - 1)))
        a, b = max(0, yi - r), min(h, yi + r + 1)
        win = sm[a:b]
        # 不求最白：离原位越远越贵（挪满 SNAP_FRAC 格的代价＝满行墨的 SNAP_DIST_W 倍）。只取最白的一行会把格线拉进
        # 字内部的空当（「字」的点与横之间），一列格高忽大忽小（vol98 p100 c3）；格线擦着笔尖不要紧，Step4 归属图按墨归格。
        best = min(range(len(win)), key=lambda i: (float(win[i]) / full + SNAP_DIST_W * abs(a + i - yi) / r, abs(a + i - yi)))
        out.append(float(a + best))
    return out


#: 按切割量补挪（`snap_cut`）：落缝后的格线切割量 ≥ 这么多（格高² 的倍数；格高 110 时约 300 像素，SJ「中档」下限）才补挪
SNAP_CUT_TRIG = 0.025
#: 补挪的去处切割量要 ≤ 原位的这个比例才挪（SJ 强档 1/10 偏严，中档也要修）
SNAP_CUT_KEEP = 0.25
#: 去处的「近最小」：切割量 ≤ 窗口最小值 + 原位的这个比例都算同样好，再按行墨、距离挑
SNAP_CUT_TOL = 0.05
#: 纵向跨度超过这么多格高的连通块不算切割量（贯穿的界行残段、墨渍不是字）。试过 1.2（把上下两字粘成一块的也排除）：
#: 史記 vol42 14 页强档劈字只剩 11 条没修，其中 9 条本来修得对（伸出名义格的高字、粘着笔尖的字），只救回 1 条（42:36:5「思｜其」）
SNAP_CUT_MAX_H = 1.6
#: 被劈下的小截一边的墨 ≥ 另一边的这么多倍，就只许往这一边挪
SNAP_CUT_SIDE = 2.0
#: 补挪后相邻两条格线至少隔这么多格高（窗口放到 ±0.4 后两条线可能挤到一起）
SNAP_CUT_MIN_SEP = 0.45


def snap_by_cut(cut: np.ndarray, row_proj: np.ndarray, bounds: Sequence[float], snapped: Sequence[float],
                period: float, frac: float, gap_ok=None, sides: "tuple[np.ndarray, np.ndarray] | None" = None) -> list[float]:
    """**按墨块切割量补挪格线**（`snap_cut`，2026-11-13，史記 r54 少见字页劈字；SJ 报、A22 做）。

    `snap_to_gaps` 只在 ±0.2 格里按行墨找最白的行；写本字距不匀，真字缝离名义格线 0.2–0.45 格，又常没有干净的白行，
    格线就停在字中间（SJ 全书强档劈字 1,170 条，87% 要挪超过 0.2 格）；DP 格网（按行投影谷底走）也一样会停在粘连的字中间。
    这里在格线定下后补一遍：
    落缝后的格线切割量（`seg.seam.cut_cost_profile`）≥ `SNAP_CUT_TRIG`×格高² 的，在名义格线 ±`frac` 格内找切割量
    最小的行；去处切割量 ≤ 原位的 `SNAP_CUT_KEEP` 才挪。切割量差不多的几行（≤ 最小值 + `SNAP_CUT_TOL`×原位）里
    照 `snap_to_gaps` 的口径挑（行墨／满行墨＋离名义格线的距离）。补挪后相邻格线至少隔 `SNAP_CUT_MIN_SEP` 格。

    只挪劈字的线：原位切割量小的线（落在缝里、只擦笔尖）一律不动，所以不会把本来对的线挪进字内的白缝。
    **只往小截那边挪**（`sides`＝`seg.seam.cut_cost_sides`，给了才管）：被劈下的小截多在线下（`down` ≥ `SNAP_CUT_SIDE`×`up`）
    说明线切在上字的字脚，只许往下挪；多在线上就只许往上挪；差不多两边都许。往反方向挪等于把字的大半截推给邻格，
    上下结构的字就落进字内白缝（史記 42:31:8「實」切在貝腿上、往上挪进宀｜貫）。
    已知不足：上下两字粘成一个连通块时（42:36:5「思」心底粘着「其」顶横），小截那一边其实是上字的一部分，照样会挪错。
    但被挪的线可能落进别的字上下两部件之间的白缝（覀｜復、亠｜子：切割量也是 0），护栏 `gap_ok(cut, row_proj, y_from, y_to,
    period, prev, next) -> bool`（prev／next＝上下相邻格线现在的位置） 给了就逐个去处问一次，不许的去处跳过（segment_column 缺省接 U-Net 整字护栏 `seg.cut_select.move_keeps_glyphs`）。

    `bounds` 找缝窗口的中心（等距格网的名义格线；DP 格网就是它自己）、`snapped` 现在的格线；格数、格号不变，
    首末线不动（列端由框线管）。"""
    out = [float(y) for y in snapped]
    n = len(out)
    h = len(cut) - 1
    if n < 3 or h <= 0 or frac <= 0:
        return out
    r = max(1, int(round(frac * period)))
    trig = SNAP_CUT_TRIG * period * period
    sep = SNAP_CUT_MIN_SEP * period
    sm = np.convolve(row_proj, np.ones(5) / 5.0, mode="same")
    full = max(1.0, float(np.percentile(sm, 90))) if len(sm) else 1.0
    for k in range(1, n - 1):
        yb = int(round(min(max(out[k], 0.0), h)))
        c0 = float(cut[yb])
        if c0 < trig:
            continue
        y0 = int(round(min(max(float(bounds[k]), 0.0), h)))
        lo = max(0, y0 - r, int(np.ceil(out[k - 1] + sep)))
        hi = min(h, y0 + r, int(np.floor(out[k + 1] - sep)))
        if hi < lo:
            continue
        win = cut[lo:hi + 1]
        cmin = float(win.min())
        if cmin > SNAP_CUT_KEEP * c0:
            continue
        if sides is not None:
            up_, dn_ = float(sides[0][yb]), float(sides[1][yb])
            if dn_ >= SNAP_CUT_SIDE * up_:
                lo = max(lo, yb + 1)
            elif up_ >= SNAP_CUT_SIDE * dn_:
                hi = min(hi, yb - 1)
            if hi < lo:
                continue
            win = cut[lo:hi + 1]
            cmin = float(win.min())
            if cmin > SNAP_CUT_KEEP * c0:
                continue
        ok = [lo + i for i in np.flatnonzero(win <= cmin + SNAP_CUT_TOL * c0)]
        if gap_ok is not None:
            ok = [y for y in ok if gap_ok(cut, row_proj, yb, y, period, out[k - 1], out[k + 1])]
        if not ok:
            continue
        best = min(ok, key=lambda y: (float(sm[min(y, len(sm) - 1)]) / full + SNAP_DIST_W * abs(y - y0) / r, abs(y - y0)))
        out[k] = float(best)
    return out


def row_ink_projection(col_gray: np.ndarray, x_lo: int = 0, x_hi: int | None = None,
                        ink_threshold: int = 128) -> np.ndarray:
    """列图的行投影：每一行在内容窗口内的墨像素个数（喂给弹性 DP 的曲线）。"""
    if col_gray.ndim == 3:
        col_gray = col_gray[:, :, 0]
    if x_hi is None:
        x_hi = col_gray.shape[1]
    return (col_gray[:, x_lo:x_hi] < ink_threshold).sum(axis=1).astype(np.float64)


def reading_order(cells: list[Cell]) -> list[Cell]:
    """一列格子的**阅读顺序**（夹注读序的唯一权威，下游装文本用它，别自己按
    slot 排）。

    正文格按 slot 升序；**连续夹注段**（slot 连续的夹注格）作为整体插在段位
    上，段内先读右子列 a 全部（slot 升序）、再读左子列 b 全部——双行小注先
    右行后左行。逐条对应生产 `extractor.jiazhu_reading_order`，输入乱序也行。

    `slot` 在抬头/正文交界处跳过 0（`-1` 后面直接是 `1`），"连续"的判断
    要把这一格也算相邻——物理上它们本来就是相邻两格，只是显示编号跳了一格。
    """
    by_slot: dict[int, list[Cell]] = {}
    for c in cells:
        by_slot.setdefault(c.slot, []).append(c)
    out: list[Cell] = []
    slots = sorted(by_slot)

    def _adjacent(a: int, b: int) -> bool:
        return b == a + 1 or (a == -1 and b == 1)

    k = 0
    while k < len(slots):
        s = slots[k]
        if any(c.sub for c in by_slot[s]):
            run = [s]
            while (k + 1 < len(slots) and _adjacent(slots[k], slots[k + 1])
                   and any(c.sub for c in by_slot[slots[k + 1]])):
                k += 1
                run.append(slots[k])
            for sub in ("a", "b"):
                for j in run:
                    out.extend(c for c in by_slot[j] if c.sub == sub)
        else:
            out.extend(by_slot[s])
        k += 1
    return out


def _ink_ratio(patch: np.ndarray, ink_threshold: int) -> float:
    if patch.size == 0:
        return 0.0
    return float((patch < ink_threshold).sum()) / float(patch.size)


def _pos_to_slot(pos: int, n_raised: int) -> int:
    """物理位置(1..n_body_slots+n_raised，从上到下连续)→ 对外的 slot 号。

    `pos` 是内部处理（DP、夹注相邻性判断）用的连续编号，物理上永远
    `pos+1 == pos的下一格`；`slot` 是对外的显示编号，抬头多出来的
    `n_raised` 格排在最前面、编成 `-n_raised..-1`，正文接着从 `1` 编到
    `n_body_slots`，**跳过 0**。两者只在这一处转换，其余内部逻辑（DP、
    `jiazhu_split.link_runs` 的"相邻"判断）一律用 `pos`，不用 `slot`——
    `slot` 在抬头/正文交界处不连续（-1 后面直接是 1），拿它判断"是否相邻"
    会在这一格上出错。
    """
    return pos - n_raised - 1 if pos <= n_raised else pos - n_raised


def slot_mask_from_occupied(occupied: "set[int] | frozenset[int]", n_body_slots: int,
                            n_raised: int = 0) -> list[bool]:
    """「这一列哪几个 slot 有字」→ `fit_row_boundaries(slot_mask=...)` 要的逐物理格掩码（True = 该空）。

    `occupied` 用对外的 slot 号（正文 1..n_body_slots，抬头 -n_raised..-1；夹注 a/b 共用一个 slot）。
    物理格与 slot 的换算只走 `_pos_to_slot`，不另写一遍。"""
    return [_pos_to_slot(pos, n_raised) not in occupied
            for pos in range(1, n_body_slots + n_raised + 1)]


def effective_body_slots(n_body: int, border_top: float | None, border_bottom: float | None,
                         period: float | None, tol: float = 0.55) -> int:
    """这一列的版框装得下几格正文：装不下 `n_body` 就少一格。

    2026-09-08 两册前 50 页普查：vol01/5、vol02/26、vol02/47 的版框高只有 20.0~20.4
    个 period（书的版式常量是 21 行），硬切 21 格时 DP 只能造一格假空白——vol01/5
    整页每列把 120px 的首格空白劈成两个 60px 空白格，vol02/26、47 劈成三个
    60/80/80，整列格位错一位，人裁标注的键也跟着漂。

    只往下调**一格**：版框高比 `n_body - tol` 个 period 还矮就按实际行数；矮得更多
    的（版框探测本身失败）不动，让 DP 照旧无解报错，别把探测失败静默成少切几格。
    """
    if border_bottom is None or not period or period <= 0:
        return n_body
    rows = (float(border_bottom) - max(0.0, float(border_top or 0.0))) / float(period)
    if n_body - 1 - tol <= rows < n_body - tol:
        return n_body - 1
    return n_body


RESOLVED_CHOSEN = "chosen"
"""`ResolvedCut.kind` 的特殊值：人说「现役那条折线就对」（`seam_ok`），收敛到
`cands[chosen]`——前提是现役选中的确实是折线，现役走直线时这条裁决对不上，不动。"""

RESOLVED_Y_TOL = 3.0
"""裁决带参考 y 时，现役直线切点与它差超过这个像素数就不套用：裁决是对着**当时**
的切点做的（touching-cuts README「坐标系」节），切点挪了就不是同一条格线了。
touching-cuts 评测口径 ≤3 / ≤5 / ≤10 px，取最严一档。"""


RESOLVED_SEAM_TOL = 4.0

PIN_MARGIN = 8.0
PIN_NEAR = 0.4     # 钉子按位置认格线：离它 ≤ 这么多格
PIN_FAR = 1.5      # 位置认不上时按格号认：离 DP 那条 ≤ 这么多格
"""人钉的格线离上下相邻格线至少这么多像素，否则不钉（见 segment_column 的 pinned_cuts）。"""

SPLIT_SHORT, SPLIT_TALL, SPLIT_MASS_MIN = 0.79, 1.05, 0.10
"""L0′「切进字里」嫌疑（2026-09-15，10 卡）：直线格线不穿墨、看着干净，但相邻两格一个 ≤0.79·中位格高、
一个 ≥1.05·中位格高，且**矮格的绝对墨量**（墨像素 ÷ 中位格高×格宽）≥0.10——矮格里装的不是「一」「二」那种扁字
而是被劈开的半个字。判据与门槛照搬 `eval/touching.split_char_boundaries`（47 条人裁金标标定：ok 0.034~0.066、
moved 0.105~0.195）。vol02 全书 23089 条干净 char–char 格线里一高一矮的 109 条（0.6/页），再经墨量过滤更少。
这类格线以前根本不建切点（文言 vol02:163:1:6：DP 把言的顶横切给文，直线落在言字内部的空隙上，全链路视而不见）；
现在建一个只有直线的切点并过 U-Net 探针，分歧大就 `escalate`，选法不改。"""
"""`seam_ok` 收敛的折线护栏：候选折线与人当时看到的折线（裁决里的 polyline）逐 x 最大偏差
超过这个像素数就不是同一条缝。2026-09-14 vol02 p33 c9 s18 实锤：人确认的是窄走廊（偏 12px），
重跑后规则改选了宽走廊（偏 21px、直线 y 没变），`RESOLVED_CHOSEN` 按「现役选中」收敛就把宽走廊
当成了人裁（金标误差 8→198px）。有 polyline 就按折线找，池里没有一致的就**不收敛**（留给裁判/人）。"""


def _polyline_to_seam(points: list, x0: int, x1: int) -> list[int]:
    """人标折线（列图坐标 [[x, y], …]）→ 每个 x∈[x0, x1) 一个 y（线性插值，两端水平延伸）。
    与 `eval/touching.polyline_to_seam` 同口径（utils 不 import eval，抄一份）。"""
    pts = sorted((float(x), float(y)) for x, y in points)
    if not pts:
        return []
    xs = [x for x, _ in pts]
    ys = [y for _, y in pts]
    out = []
    for x in range(int(x0), int(x1)):
        if x <= xs[0]:
            out.append(int(round(ys[0])))
            continue
        if x >= xs[-1]:
            out.append(int(round(ys[-1])))
            continue
        j = 1
        while xs[j] < x:
            j += 1
        xa, ya, xb, yb = xs[j - 1], ys[j - 1], xs[j], ys[j]
        t = (x - xa) / (xb - xa) if xb > xa else 0.0
        out.append(int(round(ya + t * (yb - ya))))
    return out


@dataclass
class ResolvedCut:
    """一条切点的人裁结论（来自 workspace 裁决表，见 `feedback/lookup.py`）。"""
    kind: str                      # straight / seam_narrow / seam_wide / RESOLVED_CHOSEN
    y_ref: float | None = None     # 裁决时的直线切点 y（列图坐标）；None = 不设护栏
    seam_ref: list | None = None   # `seam_ok` 时人看到的折线 [[x, y], …]（列图坐标）；None = 老裁决，按现役选中收敛


def _apply_resolved_cut(cands: list[SeamCandidate], chosen: int,
                         resolved: "str | ResolvedCut | None",
                         y_line: float | None = None,
                         x_lo: int | None = None) -> tuple[list[SeamCandidate], int]:
    """人裁回流（2026-09-13）：`resolved` 是裁决表对这条切点的结论，命中候选池里
    同 kind 的那条就把候选收敛成它一个——顺序闸按 `len(candidates)>=2` 判阻塞
    （`review/cards.py::cut_pending`），收敛后自动放行，不用改闸的代码。

    三种不动的情况（静默套错误的收敛比继续挡人更危险）：
    - `resolved` 为 None（未裁决）；
    - 候选池里没有这个 kind（几何变了、这次没算出裁决认定的那种切法）；
    - 裁决带 `y_ref` 而现役直线 `y_line` 与它差 > `RESOLVED_Y_TOL`（切点已不是当时那条）。
    `kind == RESOLVED_CHOSEN`（`seam_ok`）：裁决带 `seam_ref`（人看到的折线）且给了 `x_lo` 时，
    在池里找逐 x 最大偏差 ≤ `RESOLVED_SEAM_TOL` 的折线候选（现役选中优先）收敛，找不到就不动
    ——规则这次选的缝可能已不是人看到的那条；没有 `seam_ref`（老裁决）沿用旧口径：收敛到现役选中的折线，
    现役是直线时不动。"""
    if resolved is None:
        return cands, chosen
    if isinstance(resolved, str):
        resolved = ResolvedCut(resolved)
    if (resolved.y_ref is not None and y_line is not None
            and abs(float(y_line) - float(resolved.y_ref)) > RESOLVED_Y_TOL):
        return cands, chosen
    if resolved.kind == RESOLVED_CHOSEN:
        if resolved.seam_ref and x_lo is not None and cands:
            for i in [chosen] + [j for j in range(len(cands)) if j != chosen]:
                c = cands[i]
                if c.y is None:
                    continue
                ref = _polyline_to_seam(resolved.seam_ref, x_lo, x_lo + len(c.y))
                if len(ref) == len(c.y) and max(abs(int(a) - int(b)) for a, b in zip(c.y, ref)) <= RESOLVED_SEAM_TOL:
                    return [c], 0
            return cands, chosen
        if not cands or cands[chosen].kind == "straight":
            return cands, chosen
        return [cands[chosen]], 0
    match_idx = next((i for i, c in enumerate(cands) if c.kind == resolved.kind), None)
    if match_idx is None:
        # 人裁说「直线就对」，但第 3 步的收缩规则（窄走廊零墨且贴线 → 直线不算真候选）把直线删了：
        # 卡片上仍画着直线、人也能选它，收敛却落空（2026-09-15 实锤 23 条）。直线不依赖几何搜索，
        # 按切点位置补回一条即可；其余 kind 找不到仍原样不动（那是几何真的变了）。
        if resolved.kind == "straight":
            return [SeamCandidate(kind="straight", y=None, seam_ink=0, dev_max=0)], 0
        return cands, chosen
    return [cands[match_idx]], 0


FRAME_V_RUN = 1.2      # 框线竖边：连续墨 ≥ 这么多个 period（字的笔画不会跨出一格）
FRAME_V_EDGE = 0.35    # 框线竖边只认列宽两侧这么多比例以内——居中的长竖是字：bxgb「十」「上」「于」
                       # 的竖与下一个字的起笔连成一线就超过 1.2 格，不设这条会把它们整格判空（A/B 实测 41 格）
FRAME_THIN_H = 0.2     # 去掉框线后剩下的墨，高度都 < 这么多 period（只剩细横）……
FRAME_THIN_W = 0.5     # ……且每一块宽度 < 这么多格宽（「一」是一整块宽横，≥0.55，留着）


def _frame_mask(col_ink: np.ndarray, period: float) -> np.ndarray:
    """列图里「跨格的长竖」：竖向闭合补小断口后，连续墨 ≥ FRAME_V_RUN·period 的像素。"""
    import cv2
    k = max(3, int(FRAME_V_RUN * period))
    # 闭合只补 ≤5px 的断口：放到 9 会把「日」「言」「二」的边竖与上下字的笔画连成跨格长竖（bxgb A/B 误判 3 格）
    closed = cv2.morphologyEx(col_ink, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 5)))
    m = cv2.morphologyEx(closed, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, k))) & col_ink
    w = m.shape[1]
    xs = np.arange(w)
    m[:, (xs > FRAME_V_EDGE * w) & (xs < (1 - FRAME_V_EDGE) * w)] = 0
    return m


def _dash_only(ink: np.ndarray, period: float, band_w: float, h_frac: float, w_frac: float) -> bool:
    """这一格的墨是不是只有一小撮残段：墨的外接框竖向 ≤ h_frac×period 且横向 ≤ w_frac×列宽。
    虚线残段（竖向短、横向窄）命中；一横（「一」）横向宽、整字横向更宽，都不命中。"""
    ys, xs = np.nonzero(ink)
    if ys.size == 0:
        return False
    return (ys.max() - ys.min() + 1) <= h_frac * period and (xs.max() - xs.min() + 1) <= w_frac * band_w


def _closed_box_glyph(ink: np.ndarray, frame: np.ndarray) -> bool:
    """「曰」「日」「口」「目」这类闭口方框字（2026-11-16）：左右两侧各有一条长竖，
    两竖之间 ≥2 道横贯的横画——框角只有一侧的竖，不会同时两侧都有又夹着横档。"""
    h, w = ink.shape[:2]
    cs = frame.sum(axis=0) >= 0.4 * h
    xs = np.nonzero(cs)[0]
    left = xs[xs < 0.5 * w]
    right = xs[xs >= 0.5 * w]
    if left.size == 0 or right.size == 0:
        return False
    xa, xb = int(left.max()) + 1, int(right.min())
    if xb - xa < 0.2 * w:
        return False
    cov = ink[:, xa:xb].mean(axis=1) >= 0.7
    runs, prev = 0, -99
    for y in np.nonzero(cov)[0]:
        if y - prev > 3:
            runs += 1
        prev = y
    return runs >= 2


STACK_BAR_W = (0.3, 0.85)   # 数字「二」「三」的横画：宽占 period 的这个范围（末列窗口比字宽得多，不能按格宽比；版框的上下边宽过窗口，不在内）


def _stacked_bars(ink: np.ndarray, frame: np.ndarray, period: float) -> bool:
    """「二」「三」：去掉长竖后剩 ≥2 道又薄又不满宽的分离横画（2026-11-17）。框角只有一道边，双边框的两道边是满宽的；
    这类格贴着版框竖线时（末列），横画端点落进框线邻域，被 `_frame_only` 当框角整格判空（殿本 vol68 230:9 的「二」、
    vol63 116:9 的「三」，格数少于整理本字数）。"""
    import cv2
    h, w = ink.shape[:2]
    rest = ink & (1 - cv2.dilate(frame, np.ones((5, 5), np.uint8)))
    n, _lab, st, _ = cv2.connectedComponentsWithStats(rest.astype(np.uint8), connectivity=8)
    bars = [i for i in range(1, n)
            if st[i, cv2.CC_STAT_AREA] >= 20 and st[i, cv2.CC_STAT_HEIGHT] < FRAME_THIN_H * period
            and STACK_BAR_W[0] * period <= st[i, cv2.CC_STAT_WIDTH] <= STACK_BAR_W[1] * period]
    return len(bars) >= 2


THIN_YI_MIN_INK = 0.004   # 「一」救回：格内墨占比至少这么多（再低是纸上污点）
THIN_YI_W = 0.35          # ……且有一块「横向补 0.12 period 断口后」宽 ≥ 这么多 period、高 ≤ 0.25 period 的横条
THIN_YI_CENTER = 0.25     # ……条的中心离格窗中线不超过窗宽的这个比例（版框边在窗边，不居中）
#: 列端「一」：横画宽度上限（占列宽比例；再宽就是版框线），纵向中心须落在格高的这个区间（贴格上下沿的是版框线）
YI_LISTEND_MAX_W = 0.85
YI_LISTEND_MID = (0.2, 0.8)


def _thin_bar(ink: np.ndarray, period: float, max_w: float | None = None, mid_band: tuple[float, float] | None = None) -> bool:
    """这一格的墨是不是一道居中的细横（「一」）。笔画又细又断，连通域只剩碎段，改看墨的整体外包：
    横向跨度 ≥ THIN_YI_W·period、纵向跨度 ≤ 0.25·period、中心居中。"""
    h, w = ink.shape[:2]
    if h < 10 or w < 10:
        return False
    ys, xs = np.nonzero(ink)
    if len(xs) == 0:
        return False
    # 去掉离群的零星点：按行/列至少 2 个墨点的范围算外包
    rows = np.nonzero(ink.sum(1) >= 2)[0]
    cols = np.nonzero(ink.sum(0) >= 1)[0]
    if len(rows) == 0:
        return False
    bh = rows[-1] - rows[0] + 1
    bw = cols[-1] - cols[0] + 1
    cx = (cols[0] + cols[-1]) / 2.0
    if max_w is not None and bw > max_w * w:       # 满宽的横是框线，不是字
        return False
    if mid_band is not None:                       # 贴格上下沿的横是版框线（列尾格顶上那一道），「一」居格中
        cy = (rows[0] + rows[-1]) / 2.0 / h
        if not (mid_band[0] <= cy <= mid_band[1]):
            return False
    return bool(bw >= THIN_YI_W * period and bh <= 0.25 * period and abs(cx - w / 2.0) <= THIN_YI_CENTER * w)


def _frame_only(ink: np.ndarray, frame: np.ndarray, period: float, min_ink_ratio: float,
                strict: bool = False) -> bool:
    """这一格的墨是不是只有框线（2026-09-26）：必须有跨格长竖穿过；去掉它（连同贴着它的几像素）
    后剩下的要么够不上 `min_ink_ratio`，要么只剩又矮又不宽的细横（框的上下边）。

    `strict`（格位表说这格有字，A22 U1 2026-11-18）：只认第一条——去掉长竖后几乎没墨。
    「剩下的细横贴着框角」那条把曰、二、三、一当框角判空过四回（1.51–1.54），表说有字时不再采信。"""
    import cv2
    h, w = ink.shape[:2]
    if h < 10 or w < 10 or not frame.any():
        return False
    if _closed_box_glyph(ink, frame) or _stacked_bars(ink, frame, period):
        return False
    rest = ink & (1 - cv2.dilate(frame, np.ones((5, 5), np.uint8)))
    if float(rest.mean()) < min_ink_ratio:
        return True
    if strict:
        return False
    # 贴着长竖（框角：框的上/下边接在竖边上）的那几块也算框：「┬」「┌」去掉竖以后剩一截横
    zone = cv2.dilate(frame, np.ones((13, 13), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(rest.astype(np.uint8), connectivity=8)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < 20:
            continue
        thin = st[i, cv2.CC_STAT_HEIGHT] < FRAME_THIN_H * period
        near = zone[lab == i].any()
        if thin and (st[i, cv2.CC_STAT_WIDTH] < FRAME_THIN_W * w or near):
            continue
        if near and st[i, cv2.CC_STAT_WIDTH] <= 0.1 * w:    # 框线竖边毛糙、没被开运算收进来的边角
            continue
        return False
    return True


# ── 列里还躺着的下版框线（2026-09-28，overview#266）────────────────────────
# vol03 实测：Step1 的下版框有两类落点不在内框线上——双边框落在**外框**（内框在其上
# 20~30px，同 vol02 未配 `frame_layers` 之前，cv-segmentation §17），以及 p25/p43/p47/p48
# 这类落在**框下白纸**上（内框在其上 45~77px）。Step2 按一层框只剥掉 border_bottom 那一道，
# 真内框就留在列图里、落进 DP 的末格：末格被撑到 130~200px 把框线包进去（人裁
# 「contaminated」），DP 把多出来的高度摊给末两三格、第 20/21 格切线错相位吃进下一字的首笔；
# Step4 把条带开到 border_bottom 再在它 ±40 行里找框，找不到这条线，框墨就进了图块。
# 这里只认**又满又宽、下面干净**的线（宁可漏认，不可把末字的底横当框吃掉）：
BOTTOM_BAR_SEARCH = 1.0    # 只在 border_bottom 以上这么多 period 内找
BOTTOM_BAR_ROW_ON = 0.5    # 框线的行：行墨 ≥ 此（占内容窗口宽）
BOTTOM_BAR_PEAK = 0.85     # 且至少有一行 ≥ 此——「一」「上」的底横 ≤0.8，满宽的只有框
BOTTOM_BAR_THICK = (3, 30)  # 线厚（行）
BOTTOM_BAR_CLEAN = 0.1     # 线下（到 border_bottom）行墨都 < 此：线下没有字
BOTTOM_BAR_PAIR_GAP = 35   # 双边框：再往上 ≤ 这么多行、中间干净的一道也算框（内框）。vol03 实测内外框距 14~30……
BOTTOM_BAR_PAIR_PEAK = 0.6  # ……内框常印得细、断，峰值门槛放到这里，但须两头顶到墙
BOTTOM_BAR_PAIR_SPAN = 0.83  # 墨的横向跨度 ≥ 此×内容窗口宽（框线贴墙：p42c4 内框 0.85~0.86；同列末字「一」0.78）
BOTTOM_BAR_MIN_CELL = 0.3  # 框线上沿离倒数第二条格线至少这么多 period，否则不认（末格会被压扁）
BOTTOM_BAR_MIN_SHIFT = 20  # 框线上沿比 border_bottom 高出不到这么多行就不挪下界。border_bottom
                           # 本来就放了 16 行余量（column_gate.bottom_slack），框在余量里是常态


SHORT_TAIL_CELL = 0.7   # 退回原解后末格矮于此倍 period 才考虑换新解（见 segment_column）
MID_RULE_PEAK = 0.5     # 列内容窗口中段（30%~70% 宽）列投影峰值 ≥ 此……
MID_RULE_HALF_W = 16    # ……且半高宽 ≤ 此（px）：一条贯穿整列的细竖线。vol03 全书实测只有 49:3（0.69/6px）
                        # 与 107:4（0.66/14px）两列；正文字身的中竖峰值 ≤0.57、半高宽 ≥41px


def _mid_rule_line(col_ink: np.ndarray) -> bool:
    """列图中段有没有一条贯穿整列的细竖线（界行墨）。`col_ink` 是内容窗口内的 0/1 墨图。"""
    h, w = col_ink.shape[:2]
    if w < 20 or h < 10:
        return False
    mid = col_ink[:, int(0.3 * w):int(0.7 * w)].mean(axis=0)
    pk = float(mid.max()) if mid.size else 0.0
    return pk >= MID_RULE_PEAK and int(np.sum(mid >= pk / 2)) <= MID_RULE_HALF_W


def _cut_ink(row_proj: np.ndarray, mine: list[float], other: list[float], radius: int = 2) -> float:
    """`mine` 这组格线里、跟 `other` 不同（差 >2 行）的那几条（末条除外）压着的行墨之和。
    每条取 ±`radius` 行里的最小值：格线落在缝里就是 0，压在笔画上才有数。"""
    n = len(row_proj)
    tot = 0.0
    for a, b in zip(mine[1:-1], other[1:-1]):
        if abs(a - b) <= 2:
            continue
        y = int(round(a))
        lo, hi = max(0, y - radius), min(n, y + radius + 1)
        if hi > lo:
            tot += float(np.min(row_proj[lo:hi]))
    return tot


def find_bottom_frame_bar(col_gray: np.ndarray, x_lo: int, x_hi: int,
                          border_bottom: float, period: float,
                          ink_threshold: int = 128) -> float | None:
    """`border_bottom` 之上还躺着的下版框线（内框）的上沿 y；没有返回 None。

    自下而上：最下一道「满宽」线（`BOTTOM_BAR_PEAK`）须线下到 `border_bottom` 干净；
    它上方 `BOTTOM_BAR_PAIR_GAP` 行内若还有一道贴墙的线、中间干净，就是双边框的内框，
    取内框。判据门槛与失败案例见上方常量。"""
    ink = col_gray[:, x_lo:x_hi] < ink_threshold
    if ink.shape[1] < 10:
        return None
    r = ink.mean(axis=1)
    h = len(r)
    lo = int(max(0, border_bottom - BOTTOM_BAR_SEARCH * period))
    hi = min(h, int(border_bottom) + 1)
    # 统一成半开区间 [a, b)（_runs_of 给的是止含）
    runs = [(a + lo, b + lo + 1) for a, b in _runs_of(r[lo:hi] >= BOTTOM_BAR_ROW_ON)]

    def thick_ok(a: int, b: int) -> bool:
        return BOTTOM_BAR_THICK[0] <= b - a <= BOTTOM_BAR_THICK[1]

    def clean(a: int, b: int) -> bool:
        return b <= a or float(r[a:b].max()) < BOTTOM_BAR_CLEAN

    def span(a: int, b: int) -> float:
        xs = np.flatnonzero(ink[a:b].any(axis=0))
        return 0.0 if xs.size == 0 else (xs[-1] - xs[0] + 1) / ink.shape[1]

    main = [i for i, (a, b) in enumerate(runs) if thick_ok(a, b) and r[a:b].max() >= BOTTOM_BAR_PEAK]
    if not main:
        return None
    k = main[-1]
    a, b = runs[k]
    if not clean(b + 3, hi):                        # 线心之下还有字：不是框（或框下还压着字）
        return None
    top = a
    for j in range(k - 1, -1, -1):
        pa, pb = runs[j]
        if top - pb > BOTTOM_BAR_PAIR_GAP:
            break
        if not (2 <= pb - pa <= BOTTOM_BAR_THICK[1] and r[pa:pb].max() >= BOTTOM_BAR_PAIR_PEAK
                and span(pa, pb) >= BOTTOM_BAR_PAIR_SPAN and clean(pb + 3, top - 2)):
            break
        top = pa
    return float(top)


HEAD_FOLD_GAP = 3
"""`head_frag_fold` 抬线后离字头顶端留的像素。"""


def segment_column(col_gray: np.ndarray, period: float, n_body_slots: int = 21,
                    n_raised: int = 0, *,
                    border_top: float = 0.0, border_bottom: float | None = None,
                    ref_w: float | None = None, top_slack: float = 0.0,
                    content_x: tuple[float, float] | None = None,
                    ink_threshold: int = 128, min_ink_ratio: float = 0.01,
                    raise_tol: float = 2.0, detect_jiazhu: bool = True,
                    seam_band: int = 20,
                    resolved_cuts: "dict[int, str | ResolvedCut] | None" = None,
                    cut_judge=None,
                    pinned_cuts: "dict[int, float] | None" = None,
                    forced_solo: "set[int] | None" = None,
                    forced_jiazhu: "set[int] | None" = None,
                    forced_main: "set[int] | None" = None,
                    half_notes: "set[int] | None" = None,
                    dash_blank: "tuple[float, float] | None" = None,
                    detect_bottom_bar: bool = True,
                    grid_bounds: "Sequence[float] | None" = None,
                    jiazhu_rows: bool = False,
                    free_split=None,
                    row_split=None,
                    dense_rows=None,
                    snap_cut: float = 0.0,
                    head_frag_fold: float = 0.0,
                    snap_gap_ok=None,
                    cut_gap_guard: float = 0.0,
                    cut_free_seam: float = 0.0,
                    cut_gap_keep_glyph: bool = False,
                    cut_white_row: float = 0.0,
                    cut_glyph_line: float = 0.0,
                    cut_blob_settle: float = 0.0,
                    straight_seam_ink: bool = False,
                    adopt_rel: float = 0.0,
                    adopt_rel_min: float = 0.0,
                    jiazhu_cc_min: float = jiazhu_split.CC_MIN,
                    jiazhu_span_t: float = jiazhu_split.SPAN_T,
                    jiazhu_edge_trim: float = 0.0,
                    jiazhu_seam_prior: float = 0.0,
                    jiazhu_tail_widen: float = 0.0,
                    jiazhu_pair_check: bool = False,
                    jiazhu_pair_wide_aspect: float = 0.0,
                    jiazhu_left_solo: bool = False,
                    jiazhu_wide_guard: bool = False,
                    jiazhu_net: str = "",
                    nested_pair_gate: float = 0.0,
                    nested_note: bool = False,
                    forced_jz_net_veto: bool = False,
                    jiazhu_seam_snap: float = 0.0,
                    jiazhu_forced_settle: bool = False,
                    jiazhu_cut_w: float = 0.25,
                    grid_adjust=None,
                    jiazhu_heads=None,
                    half_a_left=None,
                    jiazhu_pair_ok=None,
                    trim_tail: bool = True,
                    half_a_notes: "set[int] | None" = None,
                    half_b_notes: "set[int] | None" = None,
                    note_run_counts: "list[dict] | None" = None,
                    **dp_kwargs) -> RowBoundaryResult | None:
    """**Step 3 的正门**：Step 2 的单列矩形图 → 带类型的字格列表。

    输入是 `column_projection.warp_column`（+`denoise_column`）的输出，输出是
    填好 `cells` 的 `RowBoundaryResult`；返回 None 表示弹性 DP 在给定约束下
    无解（同 `fit_row_boundaries`）。

    参数：
    - `period`：**纵向**字距先验，页级共享（`estimate_shared_period`）。
    - `n_body_slots`：正文格数，版式常量（这两册都是 21）。
    - `n_raised`：抬头额外多出来的格数，默认 0（普通列，或"抬头但格数不变"
      的列——那种只需要 `top_slack`，不需要 `n_raised`）。**本模块不判断
      这两个数该给多少**——纯信号判据不可靠（见
      `doc/design/row_boundaries_design.md`「抬头列」节），由调用方按版式
      先验/人工核校给。给对了，`n_body_slots+n_raised` 就是这一列实际要切
      的总格数，DP 侧的行为跟改之前用一个 `n_slots` 完全一样；只是对外
      编号从"1..n_slots 连续"变成"负数区(抬头) + 正数区(正文)"，见 `Cell.slot`。
    - `border_top`/`border_bottom`：上下版框在**列图坐标**里的 y。抬头列要
      让 Step 2 多矫正一截页顶（`warp_column(top_y=版框y-抬头余量)`），再把
      版框自己的 y 从这里告诉 Step 3，配合 `top_slack` 才能让首格落到版框
      线以上——列图裁在版框上就没有抬头字可切了。抬头列的 `top_slack`
      **直接给 `border_top`（开到列图顶端）**，别按 period 的倍数抠，
      理由见 `fit_row_boundaries` 的 `top_slack` 说明。
    - `ref_w`：夹注跨度判据的尺子，应传**页级列距中位数**；不传退回本列内容
      窗口宽度（会随列宽漂移，生产为此栽过，见 `jiazhu_split` 模块头）。
    - `content_x`：内容窗口 `(x_lo, x_hi)`，给了就直接用、跳过内部的
      `find_content_window`。**Step 2 的产物如果已经先"抹白"了界行/版框
      （`column_projection.clean_column` 那条链路，`scripts/
      export_step3_input.py` 交出的 manifest 里带这个字段），这里必须传**
      ——`find_content_window` 靠"墨量贯穿"找墙，墙的墨被抹白之后它在图上
      一堵墙都找不到，会整幅宽度都当内容窗口（实测 24 列全部如此，宽
      9.6%~17%）。已经量过这条口径差的下游影响很小（24 列只 1 列的格类型
      判断不同），但既然 Step 2 已经把这条带定出来了，没道理让 Step 3 自己
      重猜一遍，猜错了还会悄悄退化不报错。**不传（默认 None）** 走的还是
      原来的路——只在图上自己找墙，适配的是"界行墨还在、没被抹白"的输入
      （比如 `denoise_column` 而非 `clean_column` 的产物），旧调用方零影响。
    - `min_ink_ratio`：格内墨占比低于此判空白格（口径同生产 `MIN_INK_RATIO`）。
    - `raise_tol`：格顶高出 `border_top` 超过此像素数就把 `Cell.raised` 置
      True。这是纯几何量，不影响 `kind`（见 `CELL_KINDS` 的说明），跟 `slot`
      是不是负数也是两回事——`n_raised=0` 的「抬头但格数不变」列，slot 1
      本身也会是 `raised=True`；只说"这一格伸到版框线以上了"，不代表它占了
      额外的格。
    - `detect_jiazhu`：关掉就只出 char/blank 两类（`raised` 仍照算，它跟
      夹注判定完全独立）。
    - `resolved_cuts`：`{slot_above: 候选 kind 或 ResolvedCut}`，人裁回流用（2026-09-13）。
      `ResolvedCut` 可带 `y_ref`（裁决时的直线 y）做护栏，`kind=RESOLVED_CHOSEN`
      表示「现役折线就对」；细节见 `_apply_resolved_cut`。
      命中的切点直接把 `cut_candidates` 收敛成那一条候选（`chosen=0`），
      不再是"多候选"——顺序闸（`review/cards.py::cut_pending`）按
      `len(candidates)>=2` 判阻塞，收敛之后这条切点自动放行，不用改闸的代码。
      **数据来源是 workspace 里的裁决表**（`feedback/lookup.py::resolved_cuts`），
      不是 `open-guji-dataset` 的金标——生产管线运行时不读测试集仓（用户裁定；
      第一版从 dataset 取、已撤）。取的时候只收人从候选池里选中了某一 kind 的
      裁决（`overlap`/`idk` 是真难例，仍要留给人，见
      `doc/design/row_boundaries_design.md`「5 条都不对」节）。裁决认定的 kind
      不在候选池里（比如几何变了，候选池不再产出 `seam_narrow`）时
      **原样不收敛**——按旧逻辑走多候选，静默套错误的收敛比继续挡人更危险。
    - `cut_judge`：候选池裁判（`seg/cut_select.get_judge()` 的 U-Net），None = 只用现役规则。
      候选池经现役规则、收缩、**人裁回流**之后仍 ≥2 条（人没裁过）时，用它给每条候选打一致率、
      改选高出门槛的最优者。人裁在前：`seam_ok` 收敛的是人当时看到的现役折线。见 `seg/cut_select.py` 模块头。
    - `forced_solo`：人裁指认为單行小注的格（对外 `slot` 编号，来自
      `feedback/lookup.resolved_solo_notes`）。只管判据落空的那一型（左半有碎墨把
      跨度撑满），已被雙行段收走的格不动；缝取右半墨迹左缘。
    - `forced_jiazhu`：人裁指认为雙行小注的格（对外 `slot` 编号，来自
      `feedback/lookup.resolved_forced_jiazhu`，2026-09-30）。判据没认出的短版本小注
      （缝 2px / 缝偏出窗口 / 搭档量不出缝凑不成段）由人指出来，**不看判据直接从中间拆开**
      （`jiazhu_split.forced_split_center`）。已被雙行段收走的格不动；紧随其后的右半单字照常被段端收编。
      空白格、墨太少量不出缝的格忽略。
    - `forced_main`：`forced_jiazhu` 的反向——人裁指认为**整宽正文、别拆**的格（对外 `slot` 编号，
      来自 `feedback/lookup.resolved_forced_main`，2026-10-06，overview#415/#436）。夹注段多延一格、
      把紧随其后的整宽正文字劈成 a/b（vol02 p100c4:17「此」）这一型，几何量不开（见
      `jiazhu_split` 的「段尾疑似闸」：自动裁段 18 处命中 16 处假阳性），只能人指出来。这些格在
      连段、强制拆、段端收编**之后**从段里摘掉，按整格出（char）；也不再参与單行小注判定。
      同一格两条强制都在时它赢（人后来又说「这是正文」）。
    - `half_notes`：只有一半有字的夹注格（对外 `slot` 编号，来自逐列格位表的 `half`）。列里有雙行段时，
      这一格按段的缝（各段格缝的中位数）拆，**只发墨多的那一半**——行内空格、段尾奇数字，另一半
      只有邻字残墨。列里没有雙行段就不管（交给單行小注判据）。
    - `pinned_cuts`：人拖过的切线，`slot_above → 列图 y`（`feedback/lookup.resolved_pins`），
      把 DP 的那条格线钉到人给的位置（2026-09-26）。缝照常在新位置附近找。
    - `detect_bottom_bar`：`border_bottom` 之上若还躺着一道下版框线（`find_bottom_frame_bar`），
      DP 的下界改用它的上沿，结果记在 `bottom_bar_y`（2026-09-28，overview#266）。
    - `grid_bounds`：等距格网（`impl/keben/row_grid`）给的 n_slots+1 条格线。给了就不跑 DP，格线各自
      就近挪进字缝（`snap_to_gaps`），也不找下版框线；之后的格类型、夹注、折线切分照旧。
    - `free_split`（要 `jiazhu_rows`；书级代码 `jiazhu_step.free_split`，史記写本）：段尾一格表说只有一半有字（字数为奇数）时
      调它，签名 `(ink_col, n, long_sub, cxi, top, bot, anchor) -> {sub: 格线} | None`：多出的那个字归段尾格墨多的那行，
      短的那行在自己墨的范围里少切一格，格号照「本行第几字」从段首数，段尾那格只发长的那行；返回 None 照旧两行都切 n 格。
      缺省 None＝不调（2026-11-10 起实现在史記书仓 `code/jiazhu_step.py`，原 `_free_split`）。
    - `row_split`（要 `jiazhu_rows`；书级代码 `jiazhu_step.row_split`，脉经写本小字比大字矮，2026-11-19 GUJI-774）：
      雙行小注段每行调一次，签名 `(ink, top, bot, n_grid, period) -> [格线…] | None`，`ink` 是这一行（a＝缝右、b＝缝左）
      的二值墨（整列高），返回从 top 到 bot 的 k+1 条格线＝这一行切 k 个字，**k 可以多于段占的大字格数 n_grid**。
      两行都返回 None 就照旧；只一行返回时另一行照旧切 n_grid 格。段内格号照「本行第几字」从段首数，段占
      max(a 行字数, b 行字数) 个格号，段后各格格号整体顺延；`boundaries` 也换成逻辑格线（段内 m 格均分段高），
      `pos`／`slot`／`boundaries` 三者对得上，下游照常按格号认。缺省 None＝不调，别的书逐字节不变。
    - `dense_rows`（要 `jiazhu_rows`；`row_segment.jiazhu_dense_rows`，2026-12-03 CV2）：共用代码里的密排分行
      （`jiazhu_split.dense_rows`），雙行小注段**两行一起**调一次，签名 `(inks, top, bot, n_grid, period) -> {行: [格线…]} | None`，
      `inks`＝{"a": 缝右这一行的二值墨, "b": 缝左}。先判与大字同距（照旧），不同距才另切；给了就不再调书级 `row_split`，
      发格、格号顺延、逻辑格线、列旗都照 `row_split` 那一套。缺省 None＝不调，别的书逐字节不变。
    - `snap_cut`（书级，2026-11-13，史記写本字距不匀）：格线定下后（等距格网落缝、DP 格网、下版框之后，人钉切线之前），
      还劈着字的格线按墨块切割量在 ±`snap_cut` 格内补挪（`snap_by_cut`；等距格网以名义格线为中心，DP 格网以 DP 格线为中心）；
      0＝关（缺省）。`cut_gap_guard`（格高倍数，0＝关）：切点选定后（规则、U-Net 改选、扩池自动改选之后，人裁不动），
      选中那条不在白缝里（白走廊 < 这么多格高）而池里另有一条在白缝里（≥ 这么多格高）的，改用白走廊最宽的那条，
      `chosen_by="gap"`（`_gap_corridor`；史記 r76 扁字收边坏，2026-11-17）。`snap_gap_ok` 是它的去处护栏（字内白缝不当字缝）；缺省 None 时有 `cut_judge` 就用 U-Net 整字护栏
      （`seg.cut_select.move_keeps_glyphs`，2026-11-13），没有裁判就不拦。
    - `cut_free_seam`（格高倍数，0＝关；2026-11-17，史記 r77 切分清零）：切点选定后（含 `cut_gap_guard`；人裁不动），选中那条
      仍劈开一个单字大小的连通块（两边各 ≥20% 面积、各伸出 ≥0.25 格）时，在 ±这么多格内找逐列 |dy|≤1 的最省墨折线
      （`_free_seam_path`，不越过上下两格各 1/4 格高）：不穿墨，或穿墨 ≤ 原线一半且不再劈那块的，加进候选池（kind
      `free_seam`）并改选，`chosen_by="free"`。护栏 `_free_seam_keeps_sides`：只修墨大半在上格的块（上字笔画伸进下格），
      换线后整块归上格，别的块不换边（U-Net 一致率只记不拦：写本戈钩它判给下字）。
      管上字戈钩／长捺伸进下格、两字不相碰的切坏（伐/曰、成/曰、城/范）：零墨折线在 seam_wide 走廊外，池里没有。
    - 史記 r78 三个开关（2026-11-17，缺省都关，关时逐字节不变）：
      `cut_gap_keep_glyph`：`cut_gap_guard` 换过去的线不许劈开原线没劈的单字大小连通块（白走廊宽的那条常贴着戈钩内侧走，
      代/黃、或/欲、之/實）。`cut_white_row`（格高倍数）：切点选定后（含 gap、free）仍劈开单字大小的连通块、±这么多格内
      有整行白（压墨 ≤`FREE_SEAM_ZERO`）的，挪到最近那段整行白的正中（kind `white_row`，`chosen_by="white"`）；
      护栏 `_white_row_ok`：被劈的块整块归它墨多的那边，别的单字大小的块不换边（挡字内白缝：二、三、言的亠下）；
      换边的墨上下跨 ≥`GAP_DOWN_SPAN` 格也不挪。
      `straight_seam_ink`：直线候选的 `seam_ink` 记真墨（原来写死 0，只是记录，选线不看它；史記核查工具拿它当「池里有零墨线」）。
    - `grid_adjust`／`jiazhu_heads`／`half_a_left`／`jiazhu_pair_ok`（书级钩子 `impl/keben/row_hooks`，2026-11-12／13）：
      缺省 None＝不调。`grid_adjust` 在 `grid_bounds` 落缝前改格线；`jiazhu_heads` 在段端收编前补认段头；`half_a_left` 给只有
      一半有字的夹注格定右半左缘；`jiazhu_pair_ok` 判一格是不是真并排两字。签名与用法见 `row_hooks` 模块头。
    - `cut_glyph_line`（格高倍数，0＝关；2026-11-17，史記 r79 ①类上下字交错）：最后一道（`cut_white_row` 之后；人裁不动）。
      选中那条仍劈开单字大小的连通块时，被劈的块按 `_settle_side` 整块归离它近的那边（看两边别的墨离它多远），别的块按
      墨多的那边；逐列取「上格墨最低行之下、下格墨最高行之上」离原线最近的 y（±这么多格高内、不越过上格顶下格底往里
      `FREE_SEAM_MARGIN`，不限坡度），kind `glyph_line`，`chosen_by="glyph"`。离两边一样近时按墨多的那边（少的那边
      ≤`GLYPH_LINE_MAJ`）；仍拿不准、被劈块高过 `GLYPH_LINE_TALL` 格（两字粘成一块）、某列上下墨重叠，都不动。
    - `cut_blob_settle`（格高倍数，0＝关；2026-11-30 CV2，字框微小带入上下邻字）：切点修整串的最后一道（`cut_glyph_line` 之后；人裁不动）。
      直线格线定字的归属，折线只负责把被线劈开的小截整块还给本字，不许把整块墨搬到另一格（`_blob_settle`）：以直线为准，
      被直线劈开、少的那截又小又浅又窄（面积 ≤`SETTLE_MINOR`、上下跨 ≤`SETTLE_SHALLOW`、左右宽 ≤`SETTLE_NARROW` 格高）的连通块
      整块归多的那边；整块在直线一侧的块留在那侧（小部件要明显离本侧的墨近才定）；现选整体偏离直线时按现选中位行再定一遍、
      两遍一致才算定。现选切线与这些归属不符的列，逐列挪到「上格墨之下、下格墨之上」离现选最近的 y（±这么多格高内），
      kind `blob_line`，`chosen_by="blob"`。治切线穿过上字戈钩、捺尾、竖尾的一小截（或下字顶上伸进上格的一小截）、
      折线局部钻进上字字内空隙。某列上下墨重叠、两字粘成一块（块高 >`GLYPH_LINE_TALL` 格、两截都大、少的那截很宽）都不动。
    - `jiazhu_cc_min`（px，缺省 `jiazhu_split.CC_MIN`；2026-11-18 A22 U3）：雙行小注段噪点否决门槛，书级 `row_segment.jiazhu_cc_min`。
    - `jiazhu_span_t`（缺省 `jiazhu_split.SPAN_T`；2026-11-19 MJ）：雙行小注单格判据的墨跨度/列距下限，书级 `row_segment.jiazhu_span_t`。
    - `nested_pair_gate`（0＝关；2026-12-04 CV2）：配合 `jiazhu_net`，分类器判並排两小字只到这么多（< 放行线 0.9）的整宽格，
      墨竖向投影中段有空缝、两侧各有墨时也补进段（脉经 72:7:9「寄｜一」，右边只有一横，单格判据量不出缝）。见 `jiazhu_net.nested_pair_gate`。
    - `jiazhu_net`（模型目录名，空＝关；2026-11-30 CV2）：格类型分类器（`jiazhu_net`）当雙行小注段判据的第二意见——判据没认出、
      分类器认定並排两小字的格并进段（孤格小注、缝被字脚填死的行）；判据认下、分类器认定是大字的格从段里摘掉（左右结构大字），
      段端收编也不收它；段尾下一格分类器认定只有右半有字的收成段尾单字。人指认的照旧赢。书级 `row_segment.jiazhu_net`。
    - `jiazhu_edge_trim`（×格高，0＝关；2026-11-28 CV2，全唐文）：单格判据落空时，上下各去掉这么多格高再量一次——
      格线相位偏几像素、上一字的字脚伸进本格顶上时，整宽的字脚把中缝填死（053 75:3「學」脚压住「字闕」）。书级 `row_segment.jiazhu_edge_trim`。
    - `adopt_rel_min`（字格面积倍数＝像素÷period²，0＝用 `ADOPT_REL_MIN`＝1500px；12-09 史記 42:43）：`adopt_rel` 起作用的现选分歧下限，
      换分辨率不用改；脉经标定 1500px≈0.06 period²（period≈156），史記 period≈120 时 1000px≈0.07。
    - `adopt_rel`（倍数，0＝关；2026-11-18，脉经）：L3 扩池后绝对门槛没有可选候选、现选分歧 ≥ `ADOPT_REL_MIN` 时，
      取分歧 ≤ min(`ADOPT_REL_CAP`, adopt_rel×现选分歧) 的扩池候选（干净格线仍只换不穿墨的），见 `_adopt_expanded`。
    - `dp_kwargs`：透传给 `fit_row_boundaries`（`lam`/`lo_ratio`/`hi_ratio`/
      `y1_max_frac`/`y2_max_frac`/`blank_thresh_frac`/`synth_step`/`eps`）。

    `kind` 判定的优先级：空白 > 雙行夹注段（含段尾）> 單行小注 > 正文字。
    空白格不参与夹注判据（生产同口径：只在 char 格上量缝），夹注段的段端收编
    也只收非空白格；單行小注只在不属于雙行段的格上找。`raised` 在这条优先级
    之外单独算，任何 `kind` 的格都可能是 `raised=True`。
    """
    if col_gray.ndim == 3:
        col_gray = col_gray[:, :, 0]
    h, w = col_gray.shape[:2]
    if border_bottom is None:
        border_bottom = float(h - 1)
    n_slots = n_body_slots + n_raised

    if content_x is not None:
        x_lo, x_hi = int(round(content_x[0])), int(round(content_x[1]))
    else:
        x_lo, x_hi = find_content_window(col_gray, ink_threshold=ink_threshold)
    dst_w = x_hi - x_lo
    row_proj = row_ink_projection(col_gray, x_lo, x_hi, ink_threshold)

    bar_y = (find_bottom_frame_bar(col_gray, x_lo, x_hi, border_bottom, period, ink_threshold)
             if detect_bottom_bar and grid_bounds is None else None)
    # 框线已在 border_bottom 上（或贴着它）就不必挪：只有真高出一截才换下界
    if bar_y is not None and bar_y > border_bottom - BOTTOM_BAR_MIN_SHIFT:
        bar_y = None
    if grid_bounds is not None:
        if len(grid_bounds) != n_slots + 1:
            raise ValueError(f"grid_bounds 要 {n_slots + 1} 条格线，给了 {len(grid_bounds)}")
        gb = grid_bounds if grid_adjust is None else grid_adjust(row_proj, grid_bounds, period, dst_w)
        snapped = snap_to_gaps(row_proj, gb, period)
        result = RowBoundaryResult(boundaries=snapped, blank_intervals=[], valleys=[], period=period)
    else:
        result = fit_row_boundaries(row_proj, dst_w, border_top, border_bottom, period,
                                    n_slots=n_slots, top_slack=top_slack, **dp_kwargs)
    if bar_y is not None:
        barred = fit_row_boundaries(row_proj, dst_w, border_top, bar_y, period,
                                    n_slots=n_slots, top_slack=top_slack, **dp_kwargs)
        # 下界收上来之后，只许列尾那几条格线动。再往上也动了，说明这列的字数装不进框线以内的高度、
        # DP 是在列中间硬挤出一格（tests/fixtures 真页 c3：框线占着第 21 格，收上来后第 10~12 格
        # 切进字里）——这种列退回原下界的解，只把末格下沿收到框线上沿。
        tail_only = barred is not None and (result is None or len(barred.boundaries) != len(result.boundaries) or all(
            abs(a - b) <= 2 for a, b in zip(barred.boundaries[:-3], result.boundaries[:-3])))
        # 例外（2026-09-29，用户实审「最下方一个格子空间太小」）：退回原解后末格被框线截成不到 0.7 格的
        # 薄片——抬头列 25:3/25:5/43:1/67:9，原解里框线假字占着第 21 格、全列错一格，截掉框线只剩
        # 48~58px。这种列新解整列落在字缝里，拿「两解不同的格线各压多少墨」比：新解不多压墨就用新解；
        # 硬挤进字里的（c3）新解压墨多，照旧退回。42:4、43:3/43:4/43:7 走的是上面「只动列尾」那条，不受影响。
        squeezed_tail = (result is not None and barred is not None and not tail_only
                         and bar_y - result.boundaries[-2] < SHORT_TAIL_CELL * period
                         and _cut_ink(row_proj, barred.boundaries, result.boundaries)
                         <= _cut_ink(row_proj, result.boundaries, barred.boundaries))
        if tail_only or squeezed_tail:
            result = barred
    if result is None:
        return None
    result.content_x = (float(x_lo), float(x_hi))
    bounds = result.boundaries
    if bar_y is not None and bar_y - bounds[-2] < BOTTOM_BAR_MIN_CELL * period:
        bar_y = None                                # 框线离倒数第二条格线太近，末格装不下一个字：不认
    result.bottom_bar_y = bar_y
    if bar_y is not None:
        # 末格下沿对齐框线上沿（上下都对齐）：往下补——DP 的尾裁（`_ink_end`）会停在末字细尾
        # （「甲」的竖、「存」的钩，行墨 0.06~0.1）里的低墨行上，p5c2 / p47c1 实测差 23~31 行；
        # 往上收——退回原下界解的列，末格本来包着框线
        bounds[-1] = bar_y
    if snap_cut > 0 and len(bounds) >= 3:
        # 还劈着字的格线按墨块切割量补挪（等距格网以名义格线、DP 格网以 DP 格线为中心 ±snap_cut 格）；在人钉切线之前，钉子照旧赢
        from ...seg.seam import cut_cost_sides
        sides = cut_cost_sides(col_gray[:, x_lo:x_hi] < ink_threshold, max_h=SNAP_CUT_MAX_H * period)
        center = gb if grid_bounds is not None else bounds
        gap_ok = snap_gap_ok
        if gap_ok is None and cut_judge is not None:
            # 整字护栏（2026-11-13）：U-Net 归属裁判看上下两格整个窗口，挪后不比原位更不像两个整字才许挪（字内白缝不当字缝）
            from ...seg.cut_select import move_keeps_glyphs

            def gap_ok(_cut, _rp, y_from, y_to, _period, prev, nxt):
                return move_keeps_glyphs(cut_judge, col_gray, x_lo, x_hi, y_from, y_to, prev, nxt,
                                         ink_threshold=ink_threshold)
        bounds[:] = snap_by_cut(sides[0] + sides[1], row_proj, center, bounds, period, snap_cut, gap_ok=gap_ok, sides=sides)
    if head_frag_fold > 0 and grid_bounds is None and len(bounds) >= 4:
        # 首格只有一小截字头（2026-12-14，全上古文 005:86:7）：列首是空首格（首字低一格）时，DP 的首条内线落在字头内部的
        # 空档里（亠｜罒 之间的白缝，行墨为零），把「襄」顶上 28px 切进上面的空格，第 1 格因此有墨、被当成字（blind 数 24 字、
        # 产物 25 格）。判据：首格的墨全部挤在它下沿 `head_frag_fold`×period 之内，且下沿以下紧接着有墨（字继续）；
        # 满足就把这条线抬到那截墨的顶端之上（留 FOLD_GAP 行），首格于是空了。抬后首格不得矮过 0.6 个 period。
        ink_b = col_gray[:, x_lo:x_hi] < ink_threshold
        y0_, y1_ = int(round(bounds[0])), int(round(bounds[1]))
        rows_ = np.nonzero(ink_b[max(0, y0_):max(0, y1_)].any(axis=1))[0]
        if len(rows_):
            first_ = y0_ + int(rows_[0])
            below_ = ink_b[y1_:y1_ + max(3, int(0.1 * period))].any()
            if (y1_ - first_) <= head_frag_fold * period and below_ and first_ - HEAD_FOLD_GAP - bounds[0] >= 0.6 * period:
                bounds[1] = float(first_ - HEAD_FOLD_GAP)
    # 人拖过的切线钉住（2026-09-26，feedback/lookup.resolved_pins）：slot_above 下沿那条格线换成人给的 y。
    # 只在夹在上下两条格线之间（各留 PIN_MARGIN）且离 DP 那条不超过一格时才钉，否则人裁对的
    # 已不是同一条格线（格数/相位变了），不套。
    #
    # 先按**格号**认（离 DP 那条 ≤ PIN_FAR 格；p100c4「淳乙」DP 把两字并成一格，人钉的线离 DP 1.1 格），
    # 格号那条夹不进相邻格线之间时再按**位置**认（离它 ≤ PIN_NEAR 格的那条）：上游几何一变格号会整体
    # 错一位（vol02 p187c9 双线框剥干净后列首少了一个假格），钉子记的是页面坐标，位置才是人裁本意。
    # 不能反过来先按位置：两根钉子挨着时，前一根会就近抢走后一根的格线（p28c8 实测丢了一根）。
    # 按 y 从上往下钉，一条格线只钉一次。
    used: set[int] = set()
    for slot_above, y_pin in sorted((pinned_cuts or {}).items(), key=lambda kv: kv[1]):
        y_pin = float(y_pin)
        cands: list[int] = []
        p_slot = _slot_to_pos_local(slot_above, n_raised)
        if 1 <= p_slot < n_slots and abs(y_pin - bounds[p_slot]) <= PIN_FAR * period:
            cands.append(p_slot)
        near = min(range(1, n_slots), key=lambda i: abs(bounds[i] - y_pin)) if n_slots > 1 else None
        if near is not None and abs(bounds[near] - y_pin) <= PIN_NEAR * period and near not in cands:
            cands.append(near)
        for p_ in cands:
            if p_ in used:
                continue
            if bounds[p_ - 1] + PIN_MARGIN < y_pin < bounds[p_ + 1] - PIN_MARGIN:
                bounds[p_] = y_pin
                used.add(p_)
                break

    # 下面全程用 pos（1..n_slots，物理上连续）做字典键和相邻性判断；slot
    # （对外编号，抬头/正文交界处跳过 0）只在生成 Cell 的最后一步换算。
    patches: dict[int, np.ndarray] = {}
    inks: dict[int, float] = {}
    for k in range(n_slots):
        pos = k + 1
        y0i = max(0, min(h, int(round(bounds[k]))))
        y1i = max(0, min(h, int(round(bounds[k + 1]))))
        patch = col_gray[y0i:y1i, x_lo:x_hi]
        patches[pos] = patch
        inks[pos] = _ink_ratio(patch, ink_threshold)
    nonblank = {p for p in patches if inks[p] >= min_ink_ratio}
    # 只有框线的格算空白（2026-09-26）：版面装饰框/版框的边落进格里（vol02 p188 c7 首两格是
    # 「御製」框的左上角「┌」），墨量够不上空白，被当成字、甚至当成單行小注。
    # 格位表（`slot_mask`，True = 该空）说有字的格（A22 U1 2026-11-18）：判空只认「墨全在版框线上」，
    # 不认框角细横；墨不到 `min_ink_ratio` 的照「一」救回（列端也救，按列端口径排除版框横线）。
    _mask = dp_kwargs.get("slot_mask")
    table_char = ({k + 1 for k, m in enumerate(_mask) if m is False}
                  if _mask is not None and len(_mask) == n_slots else set())
    col_ink = (col_gray[:, x_lo:x_hi] < ink_threshold).astype(np.uint8)
    frame = _frame_mask(col_ink, period)
    if frame.any():
        for k in range(n_slots):
            pos = k + 1
            if pos not in nonblank:
                continue
            y0i = max(0, min(h, int(round(bounds[k]))))
            y1i = max(0, min(h, int(round(bounds[k + 1]))))
            if _frame_only(col_ink[y0i:y1i], frame[y0i:y1i], period, min_ink_ratio, strict=pos in table_char):
                nonblank.discard(pos)

    # 列端的虚线残段（overview#376 后续）：首格/末格/抬头格里只剩一小撮又矮又窄的墨，是版框外虚线或污点，
    # 不是字——记空白，别让它当一格没字的 char 混进下游。只看列端：中间格的细小墨可能是真字（丶）。
    if dash_blank is not None:
        h_frac, w_frac = dash_blank
        for k in range(n_slots):
            pos = k + 1
            if pos not in nonblank or not (pos == 1 or pos == n_slots or _pos_to_slot(pos, n_raised) <= 0):
                continue
            y0i = max(0, min(h, int(round(bounds[k]))))
            y1i = max(0, min(h, int(round(bounds[k + 1]))))
            if _dash_only(col_ink[y0i:y1i], period, float(x_hi - x_lo), h_frac, w_frac):
                nonblank.discard(pos)

    # 列中间两个有字格夹着的空白格里，墨量虽不到 `min_ink_ratio`、却是一道居中的细横——「一」字
    # （笔画又细又断，墨比 0.006–0.011，殿本 10 列因此格数少一，用户 2026-11-18 格高异常根因）。
    # 格位表说有字的格不要求两邻有字（列端、空格旁的「一」），但按列端口径：不满宽、居格中。
    for k in range(n_slots):
        pos = k + 1
        if pos in nonblank or inks[pos] < THIN_YI_MIN_INK:
            continue
        inner = 0 < k < n_slots - 1 and (pos - 1) in nonblank and (pos + 1) in nonblank
        if not inner and pos not in table_char:
            continue
        y0i = max(0, min(h, int(round(bounds[k]))))
        y1i = max(0, min(h, int(round(bounds[k + 1]))))
        if (_thin_bar(col_ink[y0i:y1i], period) if inner else
                _thin_bar(col_ink[y0i:y1i], period, max_w=YI_LISTEND_MAX_W, mid_band=YI_LISTEND_MID)):
            nonblank.add(pos)

    runs: dict[int, float] = {}
    nested: dict[int, tuple[int, list[float], list[float]]] = {}   # nested_note：pos → (缝, a 行界, b 行界)，行界为列图 y
    tail_a: set[int] = set()
    solo: dict[int, float] = {}
    suspect: set[int] = set()
    one_half: set[int] = set()
    if detect_jiazhu:
        ruler = float(ref_w) if ref_w else float(dst_w)
        # `jiazhu_edge_trim`：单格判据落空、去掉上下边再量量得出的格，段判据与书级钩子都看去边后的图块（`jzp`），发格仍照原格
        jzp = dict(patches)

        def _gc(p_):
            pt = patches[p_]
            r = jiazhu_split.gap_center(pt, ruler, ink_threshold, span_t=jiazhu_span_t)
            if r is None and jiazhu_edge_trim > 0:
                t = int(round(jiazhu_edge_trim * (period or 0)))
                if t > 0 and pt.shape[0] > 3 * t:
                    r = jiazhu_split.gap_center(pt[t:pt.shape[0] - t], ruler, ink_threshold, span_t=jiazhu_span_t)
                    if r is not None:
                        jzp[p_] = pt[t:pt.shape[0] - t]
            return r
        entries = [(p, _gc(p) if p in nonblank else None) for p in sorted(patches)]
        runs = jiazhu_split.link_runs(entries, cc_min=jiazhu_cc_min)
        # `forced_jz_net_veto`（书级）：表（layout_prior）说是夹注、单格判据量不出缝、分类器又以 ≥P_VETO 判「大字」的格，不当强制夹注——
        # 表错位时（页缘半列没认出、表整体错一列，汉书 23 p5 c3 的 10–21 格＝12 个正文大字被表按夹注拆成 a/b 半格）几何比表可信。
        # 要 `jiazhu_net` 开着；分类器要先于强制并段跑，所以在这里提前算。
        jz_p: dict[int, np.ndarray] = {}
        veto_forced: set[int] = set()
        if jiazhu_net:
            jz_p = _jznet.classify(jiazhu_net, col_gray[:, x_lo:x_hi],
                                   {k + 1: (bounds[k], bounds[k + 1]) for k in range(n_slots) if k + 1 in nonblank})
            if forced_jz_net_veto and forced_jiazhu:
                meas_ = {p_ for p_, r_ in entries if r_ is not None}
                veto_forced = {pos for pos in nonblank
                               if _pos_to_slot(pos, n_raised) in forced_jiazhu and pos not in meas_
                               and pos in jz_p and float(jz_p[pos][_jznet.BIG]) >= _jznet.P_VETO}
                if veto_forced:
                    # 列尾最后一格是并排两个小字（墨框扁、中缝白，汉书 22:5:1、24:37:6「劉｜○」，12-15 WYG）：分类器常判大字，
                    # 但表说夹注、形状也是并排两小字，不否决。只管列尾一格；墨高／墨宽放宽（列尾小字对不占满格）。
                    last_ = max(nonblank)
                    if last_ in veto_forced and last_ in jzp and jiazhu_split.wide_pair_like(
                            jzp[last_], ink_threshold, jiazhu_split.PAIR_END_ASPECT, min_h=0.0, min_fill=0.0,
                            max_waist=jiazhu_split.PAIR_END_WAIST):
                        veto_forced.discard(last_)

        def _forced(pos) -> bool:
            return bool(forced_jiazhu) and _pos_to_slot(pos, n_raised) in forced_jiazhu and pos not in veto_forced
        def _fc(pos):
            c_ = jiazhu_split.forced_split_center(jzp[pos], ink_threshold)
            return jiazhu_split.settle_forced_center(jzp[pos], c_, ink_threshold) if jiazhu_forced_settle and c_ is not None else c_
        # 人指认的雙行小注：不看判据，从中间拆（见 `forced_jiazhu` 说明）。**必须在 `adopt_run_tails`
        # 之前并进 runs**：紧随其后的奇数字末行（右半单字）才会被当段尾收成 `jiazhu_a`，而不是自成單行小注。
        for pos in sorted(nonblank):
            if _forced(pos) and pos not in runs:
                cx_forced = _fc(pos)
                if cx_forced is not None and (jiazhu_pair_ok is None
                                              or jiazhu_pair_ok(jzp[pos], ink_threshold, forced=True)):
                    runs[pos] = cx_forced
        # 格类型分类器（`jiazhu_net`，书级开关）：补判据没认出的並排两小字格、摘判据认下的大字格（见 `jiazhu_net` 模块头）。
        # 在书级 `jiazhu_heads`、段端收编之前：补进来的格也能当段端往下收编；判成大字的格不许被收编。
        jz_big: set[int] = set()
        if jiazhu_net:
            jz_big = _jznet.second_opinion(
                jz_p, runs, measured={p_: r_[0] for p_, r_ in entries if r_ is not None},
                keep={pos for pos in nonblank if _forced(pos)},
                split_center=_fc)
        if jiazhu_pair_wide_aspect > 0 and jz_big:
            # 分类器判大字、墨框却扁到不像一个字（宽高比 ≥ 阈值）的格不听它的：两个小字并排（全唐文 115:5:1「賀｜桓」末行）
            jz_big -= {q for q in jz_big if q in jzp
                       and jiazhu_split.wide_pair_like(jzp[q], ink_threshold, jiazhu_pair_wide_aspect)}
        # 列中间立着一条细竖线（界行墨）= 两列正文被当成了一列（Step1 列切错，vol03 p49c3 / p107c4），
        # 不是夹注列：段端收编不做，免得把两列正文的一行行收成「小注」（用户 09-29 实审点出 49:3:15–16）。
        # 只是护栏，不改 link_runs 自己认下的段；Step1 切对之后这道闸自然不触发。
        if jiazhu_heads is not None and not _mid_rule_line(col_ink):
            runs.update(jiazhu_heads(entries, runs, jzp, eligible=nonblank, ink_threshold=ink_threshold,
                                     ruler=ruler))
            for pos in jz_big:                  # 书级段头钩子补进来的格里，分类器判成大字的不要
                runs.pop(pos, None)
        if not _mid_rule_line(col_ink):
            runs, tail_a = jiazhu_split.adopt_run_tails(
                runs, jzp, eligible=nonblank - jz_big, ink_threshold=ink_threshold,
                strip_rules=jiazhu_pair_wide_aspect > 0)
        # 人指认的整宽正文：从段里摘掉（见 `forced_main` 说明）。放在段端收编之后——收编是从段端往下
        # 一格看，先摘的话被摘格的下一格不会再被收；它被收进来正是要摘掉的那一型（段多延一格）。
        main_pos = {pos for pos in patches if forced_main and _pos_to_slot(pos, n_raised) in forced_main}
        for pos in main_pos:
            # `jiazhu_pair_wide_aspect`：格位表（参校文本）说是正文、墨框却扁到不像一个字（宽高比 ≥ 阈值）的段格不摘——
            # 两个小字并排，表把「四其」「字闕」记成一字（全唐文 098:14:6:22）。人指认的整宽正文走 `lay is None` 一路，不在这里。
            # 略矮的并排小字（汉书 22:121:7「不｜綜」hfrac=0.546、asp=2.43、waist=0）若同时被单格判据量出缝且
            # `jiazhu_net` 以 ≥ P_ADD 判並排两小字，按 `min_h=0.45` 同样保留，避免框线错位导致表误摘。
            if (jiazhu_pair_wide_aspect > 0 and pos in runs and pos not in tail_a and pos in jzp
                    and (jiazhu_split.wide_pair_like(jzp[pos], ink_threshold, jiazhu_pair_wide_aspect)
                         or (pos in jz_p and float(jz_p[pos][_jznet.PAIR]) >= _jznet.P_ADD
                             and any(p_ == pos and r_ is not None for p_, r_ in entries)
                             and jiazhu_split.wide_pair_like(
                                 jzp[pos], ink_threshold, jiazhu_pair_wide_aspect, min_h=0.45)))):
                continue
            runs.pop(pos, None)
            tail_a.discard(pos)
        if jiazhu_pair_check:               # 左右结构大字当成并排两小字的格从段里摘掉（书级开关，缺省关）
            for pos in jiazhu_split.whole_char_cells(runs, tail_a, jzp, ink_threshold,
                                                          body=nonblank - set(runs) - tail_a,
                                                          wide_aspect=jiazhu_pair_wide_aspect):
                # 格位表（layout_prior）与分类器（jiazhu_net ≥ P_ADD）都判成並排两小字时不摘（四库总目 10:25:1:12 等 6 格）。
                if _forced(pos) and pos in jz_p and float(jz_p[pos][_jznet.PAIR]) >= _jznet.P_ADD:
                    continue
                runs.pop(pos, None)
        if jiazhu_pair_ok is not None:      # 书级：不是并排两字的格从段里摘掉（段尾收编的右半单字不查）
            for pos in [q for q in runs if q not in tail_a]:
                if not jiazhu_pair_ok(jzp[pos], ink_threshold, forced=False):
                    runs.pop(pos, None)
        if jiazhu_seam_prior > 0 and runs:   # 缝的列先验（书级开关，缺省关）：缝离本列中位缝太远、中位缝旁有更干净的缝 → 挪过去
            runs = jiazhu_split.seam_prior_snap(runs, tail_a, jzp, ruler, jiazhu_seam_prior, ink_threshold)
        # 表说只有一半有字的夹注格：并进段（缝取段的中位数），发格时只发墨多的一半
        _ref_half = (half_a_notes or set()) | (half_b_notes or set())
        if (half_notes or _ref_half) and (runs or _ref_half):
            cx_mid = float(np.median(list(runs.values()))) if runs else None
            for pos in sorted(nonblank):
                slot_p = _pos_to_slot(pos, n_raised)
                in_hn = bool(half_notes) and slot_p in half_notes
                in_ref_h = slot_p in _ref_half
                if ((in_hn and runs) or in_ref_h) and pos not in main_pos:
                    ref_b = bool(half_b_notes) and slot_p in half_b_notes
                    # `jiazhu_pair_wide_aspect` 开着时：墨左缘在 0.35 格宽以左的格不是「只有右半有字」（表错一格，蘿被当成半格）
                    if (jiazhu_pair_wide_aspect > 0 and pos in jzp and jiazhu_split._ink_left(jzp[pos], ink_threshold) < HALF_NOTE_MIN_LEFT
                            and not ((jiazhu_left_solo or ref_b) and jiazhu_split.left_line_only(jzp[pos], ink_threshold))):
                        # 判成整宽字了，别的判据（半格尾收编、分类器）残留的偏心缝要一并撤掉，否则整宽字被按偏心缝劈成窄条
                        # （后汉书 10:3:6 slot 20：墨从 2% 起、缝在 19%，劈出 43px 与 163px 两格）
                        if not jiazhu_wide_guard:
                            continue                # 无护栏（缺省，老行为）
                        if pos in runs and pos not in tail_a and not jiazhu_split.split_balanced(jzp[pos], runs[pos], ink_threshold):
                            pass            # 缝一侧只有杂墨：单字落一侧，仍按半格（下面并进 one_half，只发有墨的一半）
                        else:
                            if pos in runs and pos not in tail_a and not (HALF_NOTE_SEAM_LO <= runs[pos] / jzp[pos].shape[1] <= HALF_NOTE_SEAM_HI):
                                runs.pop(pos, None)
                            continue
                    cx_use = cx_mid if cx_mid is not None else float(patches[pos].shape[1]) / 2.0
                    runs.setdefault(pos, cx_use)
                    one_half.add(pos)
        suspect = jiazhu_split.suspect_full_width_cells(runs, jzp, ink_threshold)
        # 單行小注（小字只占右半、左半空着）：zongmu 两册没有这种版式，原判据
        # 测不到（跨度比正文还窄，方向相反），bxgb 大量用它给人名作注。
        # 只在非空白、且不属于双行段的格上找。**不并进 `runs`/`tail_a`**——
        # 2026-09-20 前是并进去当"只有 a 半的段"发 `jiazhu_a`，下游三处因此
        # 对不上（见 `CELL_KINDS` 的说明），现在自成 `jiazhu_solo` 一类。
        # 顺序上 `adopt_run_tails` 在前：雙行段下一格若是右半小字，一律是段的
        # 奇数字末行（7a+6b 必然一体）——用户 2026-09-20 定：不会有两段"独立"
        # 的注紧挨着，所以这里不存在"單行注被当段尾收走"的歧义。
        solo = jiazhu_split.solo_notes(
            {p: jzp[p] for p in nonblank if p not in main_pos}, runs, ruler, ink_threshold)
        for pos in sorted(nonblank):
            if forced_solo and _pos_to_slot(pos, n_raised) in forced_solo \
                    and pos not in runs and pos not in solo:
                solo[pos] = jiazhu_split.right_half_left_edge(jzp[pos], ink_threshold)
        # 表说只有一半有字、判据又认成單行小注的格（列里没有雙行段时，如小写靠右的「臣」）：表说它是夹注的一半，
        # 按半格发（缝取小注左缘，只发墨多的那半），不发 jiazhu_solo
        if half_notes or _ref_half:
            for pos in sorted(solo):
                slot_p = _pos_to_slot(pos, n_raised)
                if (half_notes and slot_p in half_notes) or slot_p in _ref_half:
                    runs[pos] = solo.pop(pos)
                    one_half.add(pos)
        # 分类器认定只有右半有字的格（段尾下一格、段里、孤格）收成右半单字。放在單行小注、表定半格之后：
        # 它们已经认下的格（`solo`、`one_half`）、人指认的整宽正文不碰——写本的段尾半格走 `one_half`＋`free_split`，
        # 抢在前面收会关掉两行各切（汉书 02:14:1、02:97:4），單行小注被抢成半格会发错半边（02:164:5）
        if jz_p and not _mid_rule_line(col_ink):
            _jznet.adopt_half_tails(
                jz_p, runs, tail_a,
                keep={pos for pos in nonblank if _forced(pos)}
                | set(solo) | one_half | main_pos,
                lone_veto={q for p_ in solo for q in (p_ - 1, p_ + 1)},
                split_center=lambda pos: jiazhu_split.half_left_edge(jzp[pos], ink_threshold),
                ink_frac=lambda pos: float((jzp[pos] < ink_threshold).mean()))
        # 夹注缝吸附（`row_segment.jiazhu_seam_snap`）：量不出缝、补进段的格（分类器 second_opinion／段端收编取 `forced_split_center`），
        # 缝离上下 ±3 格量到的缝中位数超过容差的吸过去（康熙字典 v03：右行已空、左行一个字的格，中点缝把字劈成两半）。
        if jiazhu_seam_snap > 0 and runs:
            runs.update(jiazhu_split.snap_seams(runs, {p_: r_[0] for p_, r_ in entries if r_ is not None},
                                                tol=jiazhu_seam_snap * ruler))
            runs.update(jiazhu_split.rule_split_cells(
                runs, {p_: r_[0] for p_, r_ in entries if r_ is not None}, jzp,
                cands=nonblank - set(solo) - one_half - main_pos - jz_big - tail_a, ink_threshold=ink_threshold))
        # `nested_pair_gate`：分类器中等把握＋整宽格中间有空缝、两侧有墨的並排两小字格（72:7:9「寄｜一」），见 `jiazhu_net.nested_pair_gate`。
        # 放在所有判据之后、只补还没被任何判据认下的格：不抢段端收编、半格、單行小注已经认下的格（关时整段不进，逐字节不变）
        if nested_pair_gate > 0 and jz_p and not _mid_rule_line(col_ink):
            taken = set(runs) | tail_a | set(solo) | one_half | main_pos | jz_big
            runs.update(_jznet.nested_pair_gate(
                jz_p, runs, jzp, p_min=nested_pair_gate, ink_threshold=ink_threshold, ruler=ruler,
                skip=taken))
        # 嵌套小注并格（`nested_note`，书级，要 `jiazhu_net`）：整宽 char 格里装了 ≥3 个半尺寸小字（2×2，或一侧一个、另一侧上下叠两个），
        # 拆成 jiazhu_a／jiazhu_b 半格、各侧各自分行（见 `jiazhu_split` 里「嵌套小注并格」一节）。只看没被前面任何一段认下的格，分类器判大字的不收。
        if nested_note and jz_p:
            taken = set(runs) | set(solo) | one_half | main_pos | jz_big
            for pos in sorted(nonblank - taken):
                pr_ = jz_p.get(pos)
                if pr_ is None or float(pr_[_jznet.BIG]) > jiazhu_split.NN_P_BIG_MAX:
                    continue
                if _forced(pos):
                    continue
                got = jiazhu_split.nested_find(jzp[pos] < ink_threshold)
                if got is not None:
                    y0n = float(max(0, min(h, int(round(bounds[pos - 1])))))
                    nested[pos] = (got[0], [y0n + y for y in got[1]], [y0n + y for y in got[2]])

    # 雙行小注两行各切（`jiazhu_rows`，写本开）：连着的夹注段里，a、b 两行各在自己的墨投影上挑格线
    # （seg/seam.fit_row_cuts），段两端仍用共用格线。写本两行各写各的、会错开半格，共用格线时一行切准、
    # 另一行被拦腰切（史記 02:12:6「州上洛縣」）。格号不变，只是 a、b 的 y0/y1 可以不同。
    side_y: dict[tuple[int, str], tuple[float, float]] = {}
    half_side: dict[int, str] = {}       # free_split：段尾单半格发哪一半
    split_groups: dict[int, tuple[list[int], int, dict[str, list[float]]]] = {}   # row_split：段首 pos → (段, 缝, {sub: 格线})

    def _ref_half_side(pos_: int) -> str | None:
        if not half_a_notes and not half_b_notes:
            return None
        sl_ = _pos_to_slot(pos_, n_raised)
        in_a = bool(half_a_notes) and sl_ in half_a_notes
        in_b = bool(half_b_notes) and sl_ in half_b_notes
        if in_a and not in_b:
            return "a"
        if in_b and not in_a:
            return "b"
        return None

    def _match_note_run(g_: list[int]) -> dict | None:
        if not note_run_counts:
            return None
        s0_, s1_ = _pos_to_slot(g_[0], n_raised), _pos_to_slot(g_[-1], n_raised)
        for rc_ in note_run_counts:
            if rc_.get("start") == s0_ and rc_.get("end") == s1_:
                if int(rc_.get("n_a", 0)) > len(g_) or int(rc_.get("n_b", 0)) > len(g_):
                    return rc_
        return None

    if jiazhu_rows and runs:
        from ...seg.seam import cut_cost_profile, find_vertical_seam, fit_row_cuts
        ink_col = col_gray[:, x_lo:x_hi] < ink_threshold
        run_ps = sorted(runs)
        groups: list[list[int]] = []
        for p_ in run_ps:
            if groups and p_ == groups[-1][-1] + 1:
                groups[-1].append(p_)
            else:
                groups.append([p_])
        for g in groups:
            rc = _match_note_run(g)
            if rc is not None:
                cxi = int(round(float(np.median([runs[p_] for p_ in g]))))
                if cxi >= 4 and x_hi - x_lo - cxi >= 4:
                    top_f, bot_f = float(bounds[g[0] - 1]), float(bounds[g[-1]])
                    k_a, k_b = int(rc.get("n_a", 0)), int(rc.get("n_b", 0))
                    got = jiazhu_split.fit_note_counts(
                        {"a": ink_col[:, cxi:x_hi - x_lo], "b": ink_col[:, :cxi]},
                        top_f, bot_f, k_a, k_b)
                    by_sub = {sub: [float(y) for y in cuts] for sub, cuts in (got or {}).items() if len(cuts) >= 2}
                    if by_sub:
                        split_groups[g[0]] = (g, cxi, by_sub)
                        continue
            if (row_split is not None or dense_rows is not None) and not (tail_a & set(g)) and not (one_half & set(g)):
                cxi = int(round(float(np.median([runs[p_] for p_ in g]))))
                if cxi >= 4 and x_hi - x_lo - cxi >= 4:
                    top_f, bot_f = float(bounds[g[0] - 1]), float(bounds[g[-1]])
                    by_sub: dict[str, list[float]] = {}
                    if dense_rows is not None:
                        got = dense_rows({"a": ink_col[:, cxi:x_hi - x_lo], "b": ink_col[:, :cxi]},
                                         top_f, bot_f, len(g), period)
                        by_sub = {sub: [float(y) for y in cuts] for sub, cuts in (got or {}).items() if len(cuts) >= 2}
                    else:
                        for sub, xs, xe in (("a", cxi, x_hi - x_lo), ("b", 0, cxi)):
                            cuts = row_split(ink_col[:, xs:xe], top_f, bot_f, len(g), period)
                            if cuts is not None and len(cuts) >= 2:
                                by_sub[sub] = [float(y) for y in cuts]
                    if by_sub:
                        for sub, xs, xe in (("a", cxi, x_hi - x_lo), ("b", 0, cxi)):
                            if sub in by_sub:
                                continue
                            rows = ink_col[:, xs:xe].sum(axis=1) / float(xe - xs)
                            cuts = fit_row_cuts(rows, int(round(top_f)), int(round(bot_f)), len(g),
                                                anchor=[float(bounds[p_ - 1]) for p_ in g] + [bot_f])
                            by_sub[sub] = ([float(y) for y in cuts] if cuts is not None
                                           else [float(bounds[p_ - 1]) for p_ in g] + [bot_f])
                        split_groups[g[0]] = (g, cxi, by_sub)
                        continue
            if len(g) < 2:
                continue
            cxi = int(round(float(np.median([runs[p_] for p_ in g]))))
            top, bot = int(round(bounds[g[0] - 1])), int(round(bounds[g[-1]]))
            anchor = [float(bounds[p_ - 1]) for p_ in g] + [float(bounds[g[-1]])]
            if free_split is not None and g[-1] in one_half and not (one_half & set(g[:-1])) \
                    and not (tail_a & set(g)) and cxi >= 4 and x_hi - x_lo - cxi >= 4:
                tail = patches[g[-1]]
                pref_t = _ref_half_side(g[-1])
                if pref_t == "b" and int((tail[:, :cxi] < ink_threshold).sum()) >= jiazhu_split.HALF_MIN_INK:
                    long_sub = "b"
                elif pref_t == "a" and int((tail[:, cxi:] < ink_threshold).sum()) >= jiazhu_split.HALF_MIN_INK:
                    long_sub = "a"
                else:
                    long_sub = "a" if int((tail[:, cxi:] < ink_threshold).sum()) >= int((tail[:, :cxi] < ink_threshold).sum()) else "b"
                cuts_by = free_split(ink_col, len(g), long_sub, cxi, top, bot, anchor)
                if cuts_by is not None:
                    half_side[g[-1]] = long_sub
                    for sub, cuts in cuts_by.items():
                        for i_ in range(len(cuts) - 1):
                            side_y[(g[i_], sub)] = (cuts[i_], cuts[i_ + 1])
                    continue
            # 2D 竖缝分左右 + 连通块切割代价（2026-12-21）：两行小字笔锋互探时用竖向折缝隔离左右墨，
            # 再叠加归一化连通块切割代价（`jiazhu_cut_w`>0 才叠；2026-12-22 起 row_segment 缺省 0＝关：后汉书09:50:2:20b「滅」、康熙03 59:3:17a 被它把切线挪进字里）。
            seg_h = max(0, min(ink_col.shape[0], bot) - max(0, top))
            seg_w = ink_col.shape[1]
            vseam = None
            if seg_h >= 4 and 4 <= cxi <= seg_w - 4:
                y0_s, y1_s = max(0, top), min(ink_col.shape[0], bot)
                band_v = min(12, max(4, seg_w // 8))
                vseam = find_vertical_seam(ink_col[y0_s:y1_s], cxi, band=band_v, step=1, turn=0.05)
                xx = np.arange(seg_w)[None, :]
                mask_a = xx >= vseam[:, None]
            for sub, xs, xe in (("a", cxi, x_hi - x_lo), ("b", 0, cxi)):
                if xe - xs < 4:
                    continue
                if vseam is not None and 0 <= top and bot <= ink_col.shape[0]:
                    side_mask = mask_a if sub == "a" else ~mask_a
                    side_ink = ink_col[top:bot] & side_mask
                    widths_row = np.maximum(1.0, side_mask.sum(axis=1).astype(np.float64))
                    rows = np.zeros(ink_col.shape[0], dtype=np.float64)
                    rows[top:bot] = side_ink.sum(axis=1) / widths_row
                    seg_p = max(1.0, (bot - top) / float(len(g)))
                    if jiazhu_cut_w > 0:
                        cc = cut_cost_profile(side_ink, max_h=1.5 * seg_p)
                        cc_full = np.zeros(ink_col.shape[0], dtype=np.float64)
                        norm_cc = max(1.0, float(xe - xs) * seg_p * 0.15)
                        cc_full[top:bot] = np.minimum(1.0, cc[:-1] / norm_cc)
                        cuts = fit_row_cuts(rows, top, bot, len(g), anchor=anchor, cut_cost=cc_full, cut_w=jiazhu_cut_w)
                    else:
                        cuts = fit_row_cuts(rows, top, bot, len(g), anchor=anchor)
                else:
                    rows = ink_col[:, xs:xe].sum(axis=1) / float(xe - xs)
                    cuts = fit_row_cuts(rows, top, bot, len(g), anchor=anchor)
                if cuts is None:
                    continue
                for i_, p_ in enumerate(g):
                    side_y[(p_, sub)] = (cuts[i_], cuts[i_ + 1])

    for pos_n, (cxi_n, cuts_a_n, cuts_b_n) in nested.items():
        # 嵌套小注并格：一格一组，走 row_split 同一套发格（split_groups），段首＝本格
        split_groups[pos_n] = ([pos_n], cxi_n, {"a": cuts_a_n, "b": cuts_b_n})

    cells: list[Cell] = []
    in_split = {p_ for g_, _c, _s in split_groups.values() for p_ in g_}
    shift = 0                            # row_split：段后格号顺延量
    new_bounds = [float(bounds[0])]      # row_split：逻辑格线（段内 m 格均分）
    for k in range(n_slots):
        pos = k + 1
        if pos in split_groups:
            g, cxi, by_sub = split_groups[pos]
            m = max(len(c_) - 1 for c_ in by_sub.values())
            top_f, bot_f = float(bounds[g[0] - 1]), float(bounds[g[-1]])
            raised = top_f < border_top - raise_tol
            cx = float(x_lo + cxi)
            for i_ in range(m):
                slot_i = _pos_to_slot(pos + shift + i_, n_raised)
                for sub, kind, xs, xe in (("a", "jiazhu_a", cxi, x_hi - x_lo), ("b", "jiazhu_b", 0, cxi)):
                    cuts = by_sub.get(sub)
                    if not cuts or i_ >= len(cuts) - 1:
                        continue
                    hy0, hy1 = cuts[i_], cuts[i_ + 1]
                    half = col_gray[int(round(hy0)):int(round(hy1)), x_lo + xs:x_lo + xe]
                    if int((half < ink_threshold).sum()) < jiazhu_split.HALF_MIN_INK:
                        continue
                    cells.append(Cell(slot=slot_i, y0=hy0, y1=hy1, x0=float(x_lo + xs), x1=float(x_lo + xe),
                                      kind=kind, gap_center=cx, raised=raised,
                                      ink_ratio=round(_ink_ratio(half, ink_threshold), 4)))
                new_bounds.append(top_f + (bot_f - top_f) * (i_ + 1) / m)
            shift += m - len(g)
            continue
        if pos in in_split:
            continue
        slot = _pos_to_slot(pos + shift, n_raised)
        y0, y1 = float(bounds[k]), float(bounds[k + 1])
        new_bounds.append(y1)
        raised = y0 < border_top - raise_tol   # 纯几何量，跟 kind 判定分开算
        if pos in solo:
            # 單行小注：一格只发一个 Cell，占 [小注左缘, x_hi]，sub 为 None。
            # `solo_notes` 的 SOLO_MIN_INK(600) 远高于 HALF_MIN_INK，这道闸
            # 理论上不触发；真触发就退回正文格，别像段尾那样整格不发。
            cx_local = solo[pos]
            cxi = int(round(cx_local))
            half = patches[pos][:, cxi:]
            if int((half < ink_threshold).sum()) >= jiazhu_split.HALF_MIN_INK:
                cells.append(Cell(slot=slot, y0=y0, y1=y1,
                                  x0=float(x_lo + cxi), x1=float(x_hi),
                                  kind="jiazhu_solo", gap_center=float(x_lo) + cx_local,
                                  raised=raised,
                                  ink_ratio=round(_ink_ratio(half, ink_threshold), 4)))
                continue
        if pos in runs:
            cx_local = runs[pos]
            cx = float(x_lo) + cx_local
            cxi = int(round(cx_local))
            # 半边无墨（段末单半）不发格子——生产同口径（`ty.size < 30`）。
            # a=右子列先读、b=左子列；单字尾（tail_a）的 b 侧只有邻字残渣。
            sides = (("jiazhu_a", cxi, x_hi - x_lo), ("jiazhu_b", 0, cxi))
            if pos in half_side:
                sides = tuple(t for t in sides if t[0] == "jiazhu_" + half_side[pos])
            elif pos in one_half:
                pref = _ref_half_side(pos)
                if pref == "b":
                    if int((patches[pos][:, 0:cxi] < ink_threshold).sum()) >= jiazhu_split.HALF_MIN_INK:
                        sides = (("jiazhu_b", 0, cxi),)
                    else:
                        sides = (max(sides, key=lambda t: int((patches[pos][:, t[1]:t[2]] < ink_threshold).sum())),)
                elif pref == "a":
                    x0a = half_a_left(patches[pos], cxi, ink_threshold) if half_a_left is not None else None
                    if x0a is not None:
                        sides, cx = (("jiazhu_a", x0a, x_hi - x_lo),), float(x_lo + x0a)
                    elif int((patches[pos][:, cxi:x_hi - x_lo] < ink_threshold).sum()) >= jiazhu_split.HALF_MIN_INK:
                        sides = (("jiazhu_a", cxi, x_hi - x_lo),)
                    else:
                        sides = (max(sides, key=lambda t: int((patches[pos][:, t[1]:t[2]] < ink_threshold).sum())),)
                else:
                    x0a = half_a_left(patches[pos], cxi, ink_threshold) if half_a_left is not None else None
                    if x0a is not None:
                        # 缝也挪到放宽后的左缘：下游（cell_shrink 的 jiazhu_cx）按缝裁右半
                        sides, cx = (("jiazhu_a", x0a, x_hi - x_lo),), float(x_lo + x0a)
                    else:
                        sides = (max(sides, key=lambda t: int((patches[pos][:, t[1]:t[2]] < ink_threshold).sum())),)
            elif jiazhu_tail_widen > 0 and pos in tail_a:
                # 单字尾的 a 格框按邻格的缝切，字越过缝伸出的那截留在框外（丢笔）：左缘放宽到连着的墨边，缝也跟着挪（同 one_half）
                x0a = jiazhu_split.tail_left_edge(patches[pos], cxi, ink_threshold, strip_rules=jiazhu_pair_wide_aspect > 0,
                                                  max_back=jiazhu_tail_widen * ruler)
                if x0a is not None and x0a < cxi:
                    sides, cx = (("jiazhu_a", x0a, x_hi - x_lo),), float(x_lo + x0a)
            for kind, xs, xe in sides:
                if kind == "jiazhu_b" and pos in tail_a and pos not in one_half:
                    continue
                hy0, hy1 = side_y.get((pos, "a" if kind == "jiazhu_a" else "b"), (y0, y1))
                if (hy0, hy1) == (y0, y1):
                    half = patches[pos][:, xs:xe]
                else:
                    half = col_gray[int(round(hy0)):int(round(hy1)), x_lo + xs:x_lo + xe]
                if int((half < ink_threshold).sum()) < jiazhu_split.HALF_MIN_INK:
                    continue
                cells.append(Cell(slot=slot, y0=hy0, y1=hy1,
                                  x0=float(x_lo + xs), x1=float(x_lo + xe),
                                  kind=kind, gap_center=cx, raised=raised,
                                  ink_ratio=round(_ink_ratio(half, ink_threshold), 4),
                                  suspect_jiazhu_body=(pos in suspect)))
            continue
        kind = "blank" if pos not in nonblank else "char"
        cells.append(Cell(slot=slot, y0=y0, y1=y1, x0=float(x_lo), x1=float(x_hi),
                          kind=kind, raised=raised, ink_ratio=round(inks[pos], 4)))
    if split_groups:
        # row_split 改了格数：格线换成逻辑格线，后面的折线切分、下游按格号认都照它
        bounds = new_bounds
        result.boundaries = new_bounds
        result.row_split_extra = shift
        n_slots = len(new_bounds) - 1
    if trim_tail and bar_y is None and cells and cells[-1].kind == "char" and not cells[-1].raised:
        # 列尾纯白边裁剪（2026-12-21；2026-12-26 改为仅终选裁 trim_tail=final）：
        # 试切候选打分前若按 >1.30×period 裁白边，会抹掉 row_segment._uneven() 罚分，令波动弹性 DP 反超 uniform_grid
        # （汉书 26:95:6/7 lost_cols=2、史記 42:78:7 split 0→6）。因此试切传 trim_tail=False，终选定案后才收边。
        # 末格（仅正文整字 char；不动夹注，避免改 jiazhu_rows 底部基准）会被拉长到 1.3–1.5 格。仅当末格 >1.30×period
        # 且末字笔画以下为纯白时，收回到 max(y0 + period, y_end + max(6, 0.08×period))。
        lc = cells[-1]
        if lc.y1 - lc.y0 > 1.30 * period:
            curve_t = smooth_curve(np.asarray(row_proj, dtype=np.float64))
            y0i = max(0, int(round(lc.y0)))
            y1i = min(len(curve_t) - 1, int(round(lc.y1)))
            b_thr = 0.08 * max(1, x_hi - x_lo)
            s_thr = b_thr * TAIL_STROKE_FRAC
            y_end = None
            for yy in range(y1i, y0i - 1, -1):
                if curve_t[yy] >= b_thr:
                    y_end = yy
                    break
            if y_end is not None:
                while y_end + 1 <= y1i and curve_t[y_end + 1] >= s_thr:
                    y_end += 1
                trim_to = max(lc.y0 + period, float(y_end) + max(6.0, 0.08 * period))
                if trim_to < lc.y1 - 8.0:
                    lc.y1 = trim_to
                    if bounds:
                        bounds[-1] = trim_to
                        result.boundaries[-1] = trim_to

    for i, c in enumerate(reading_order(cells), start=1):
        c.order = i

    # ── 折线切分：直线格线穿墨的 char–char 相邻处，在 ±seam_band 走廊里找最小墨量缝 ──
    # 用户 2026-09-05 观察 + 实验（doc §1.4）：人标"重叠"的 205 条里 183 条存在无墨折线。
    # 缝只在走廊里走，"哪两个字之间"仍由上面的 DP 决定。
    #
    # 2026-09-10：候选不再丢弃。每个切点把「直线／窄走廊／宽走廊」记进
    # `cut_candidates`，`chosen` 标出现役规则选中的那条——**选择规则一字未改**，
    # 下游（Step5）可据此对每个候选各认一次上下两字再挑。留着的候选是攒给
    # 打分函数的样本（用户 2026-09-10：样本多了就容易设计新的）。
    # 当日查「多候选但差异极小」：结论是**池子已经是最小的**——全册 2798 条入池折线
    # 候选里，0 条不省墨（即每一条都既偏了又真绕开了墨）。下面第 2 步的过滤是把这个
    # 不变量**显式写出来**，现在恒不触发，是留给将来放宽 append 条件时的守卫。
    if seam_band > 0:
        from ...seg import seam as _seam
        ink_bin = (col_gray[:, x_lo:x_hi] < ink_threshold)
        by_pos: dict[int, list[Cell]] = {}
        for c in cells:
            by_pos.setdefault(_slot_to_pos_local(c.slot, n_raised), []).append(c)
        cut_cands: list[CutPointCandidates] = []
        char_hs = sorted(c.y1 - c.y0 for c in cells if c.kind == "char" and c.sub is None)
        med_h = float(char_hs[len(char_hs) // 2]) if char_hs else 0.0
        content_w = max(1, x_hi - x_lo)
        # 走廊半宽按字高约 110px 的刻本标定；格距更小的图照格距缩，否则缝会走进邻字的身子（格距 48px 时 ±40px 是大半格）
        fit = min(1.0, period / _seam.SEAM_REF_PITCH) if period > 0 else 1.0
        band_n, band_w, band_g = (int(round(b * fit)) for b in (seam_band, _seam.SEAM_BAND_WIDE, _seam.SEAM_BAND_GUIDED))
        band_p = int(round(_seam.SEAM_BAND * fit))
        _cc_memo: list = []

        def _cc():
            """整列连通块（`cut_free_seam` 用，懒算一次）。先 3×3 开运算去毛刺霉点：写本两字间常有一两点墨把它们连成一块。"""
            if not _cc_memo:
                import cv2
                op = cv2.morphologyEx(ink_bin.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
                _cc_memo.append(cv2.connectedComponentsWithStats(op, connectivity=8)[1:3])
            return _cc_memo[0]

        def _splits_fn():
            """`cut_gap_keep_glyph` 用：(原线, 新线) → 新线会不会坏字（`_gap_move_hurts`）。"""
            lab_, st_ = _cc()
            return lambda cur_, new_: _gap_move_hurts(lab_, st_, cur_, new_, period)

        def _split_suspect(u: Cell, d: Cell) -> bool:
            """L0′ 嫌疑：一矮一高，且矮格墨满（见 SPLIT_* 常量）。"""
            if med_h <= 0:
                return False
            hu, hd = u.y1 - u.y0, d.y1 - d.y0
            if hu <= SPLIT_SHORT * med_h and hd >= SPLIT_TALL * med_h:
                short = u
            elif hd <= SPLIT_SHORT * med_h and hu >= SPLIT_TALL * med_h:
                short = d
            else:
                return False
            a, b = max(0, int(round(short.y0))), min(h, int(round(short.y1)))
            if b <= a:
                return False
            mass = float(ink_bin[a:b].sum()) / (med_h * content_w)
            return mass >= SPLIT_MASS_MIN

        def _height_off(u: Cell, d: Cell) -> bool:
            """干净格线两侧有一格高偏离 period 超过 `CLEAN_PROBE_DEV`：格线可能落在字内空隙里，过一次 U-Net。"""
            from ...seg.cut_select import CLEAN_PROBE_DEV
            return period > 0 and max(abs((u.y1 - u.y0) / period - 1),
                                      abs((d.y1 - d.y0) / period - 1)) > CLEAN_PROBE_DEV

        def _resolve_and_probe(cands, chosen, up_c, dn_c, k_, clean=False):
            """第 4 步人裁回流 + 第 5 步 U-Net 探针/裁判；两类切点（粘连 / L0′ 嫌疑）共用。"""
            chosen_by = "rule"
            resolved = (resolved_cuts or {}).get(up_c.slot)
            n_before = len(cands)
            cands, chosen = _apply_resolved_cut(cands, chosen, resolved,
                                                y_line=float(bounds[k_]), x_lo=int(x_lo))
            if len(cands) < n_before:
                chosen_by = "human"
            escalate, escalate_reason = False, None
            if cut_judge is not None and len(cands) == 1 and period > 0 and resolved is None:
                # 单候选：裁判无可改选，只剩探针；两侧格高都正常就不探（见 cut_select.PROBE_DEV）。
                # 有人裁的不跳：人裁可能指向扩池才生成的候选（unet_seam / period_*），要走完下面的扩池才收敛得上
                from ...seg.cut_select import PROBE_DEV
                if max(abs((up_c.y1 - up_c.y0) / period - 1),
                       abs((dn_c.y1 - dn_c.y0) / period - 1)) <= PROBE_DEV:
                    return cands, chosen, chosen_by, escalate, escalate_reason
            if cut_judge is not None and cands:
                res = cut_judge.assess(col_gray, x_lo, x_hi, int(round(up_c.y0)), int(round(dn_c.y1)),
                                       float(bounds[k_]), [c.y for c in cands], ink_threshold=ink_threshold)
                if res is not None and len(res[0]) == len(cands):
                    from ...seg.cut_select import ADOPT_INK, ESCALATE_BLOB, JUDGE_MARGIN, PENDING_BLOB
                    sc, dis = res
                    for c, s_, d_ in zip(cands, sc, dis):
                        c.agree = s_
                        c.dis_unet = int(d_)
                    if len(cands) >= 2:
                        best = max(range(len(cands)), key=lambda i: (sc[i], i == chosen))
                        if best != chosen and sc[best] - sc[chosen] >= JUDGE_MARGIN and chosen_by != "human":
                            chosen = best
                            chosen_by = "unet"          # 只有真改选了才记 unet
                    if chosen_by != "human" and dis[chosen] >= PENDING_BLOB:
                        # L3 扩池的触发点与**顺序闸**同门槛（2026-09-15 夜改）：原来只在 ≥ESCALATE_BLOB(100)
                        # 时扩池，于是 60–100 这一档（顺序闸要挡、人要裁的那 82 条）卡片上根本没有 U-Net 缝
                        # 可选——用户实裁时发现「这些 U-Net 都能找到更好结果」。凡是要交给人或下游的切点，
                        # 都该先把候选补齐（原则 ①：给人最好的选项）。
                        n_old = len(cands)
                        cands = _expand_pool(cands, up_c, dn_c, k_)
                        adopt = _adopt_expanded(cands, n_old, dis[chosen], 0 if clean else ADOPT_INK)
                        if clean and adopt is not None and _bar_swells(ink_bin, up_c.y0, dn_c.y1, float(bounds[k_]), cands[adopt].y, period):
                            adopt = None
                        if adopt is not None:
                            chosen, chosen_by = adopt, "unet"
                        elif dis[chosen] >= ESCALATE_BLOB:
                            escalate = True
                            escalate_reason = f"dis_unet={dis[chosen]}>={ESCALATE_BLOB} n_cand={len(cands)}"
                        # 人裁**指向 L3 才生成的候选**（unet_seam / period_*）时，第 4 步收敛必然落空
                        # ——那时池里还没有这个 kind。扩池之后再试一次（2026-09-15 实锤：147 条人裁里
                        # 119 条因此没生效）。收敛成功就不再是「升级」，人是终审。
                        if resolved is not None and chosen_by != "human":   # 扩池后人裁可能才匹配得上
                            n2_ = len(cands)
                            cands, chosen = _apply_resolved_cut(cands, chosen, resolved,
                                                               y_line=float(bounds[k_]), x_lo=int(x_lo))
                            if len(cands) < n2_:
                                chosen_by = "human"
                                escalate, escalate_reason = False, None
            return cands, chosen, chosen_by, escalate, escalate_reason

        def _adopt_expanded(cands, n_old, dis_chosen, ink_cap):
            """L3 扩池后**自动改选**（2026-10-22）：现选与 U-Net 分歧 ≥ `ESCALATE_BLOB`、扩池来的候选里有一条
            几乎与 U-Net 一致（分歧 ≤ `ADOPT_DIS`）且穿墨少（≤ `ADOPT_INK`）的，就用它，不再交人。
            人审截断（vol02 seg_defect）里「良」的点、「晉」的头被格线留在上一格这类，U-Net 引导缝都把它们
            划回本字、穿墨 2–10px；原来只记候选、打 escalate，产物里照旧是截断的字。

            `ink_cap`：干净格线（直线一点墨不穿）只许换成同样不穿墨的缝（0）——换成穿笔画的缝，等于把上字
            底横的一截切给下格；下格是「一」时就成了「二」（Sheldon 10-22 看图，vol05「聖/一」「其/一」等 7 处）。"""
            from ...seg.cut_select import ADOPT_DIS, ESCALATE_BLOB
            if dis_chosen < ESCALATE_BLOB:
                return None
            ok = [i for i in range(n_old, len(cands))
                  if cands[i].dis_unet is not None and cands[i].dis_unet <= ADOPT_DIS
                  and cands[i].seam_ink <= ink_cap]
            if not ok and adopt_rel > 0:
                return _adopt_rel_pick(cands, n_old, dis_chosen, ink_cap, adopt_rel,
                                       adopt_rel_min * period * period if adopt_rel_min > 0 and period > 0 else None)
            if not ok:
                return None
            return max(ok, key=lambda i: (cands[i].agree or 0.0, -cands[i].seam_ink))

        def _expand_pool(cands, up_c, dn_c, k_):
            """L3 扩池（2026-09-15，10 卡）：只对升级的切点，**只加候选不改选法**。
            新候选：`unet_seam`（U-Net 引导缝，见 cut_select.guided_seam_from_owner）、`period_up`/`period_dn`
            （以「上格顶 + 中位格高」「下格底 − 中位格高」为中心搜的最小墨缝——DP 把格线放偏时正确缝常在这里）。
            与池里已有的逐 x 相同就不重复加；每条都补 agree / dis_unet 供下游（L4 / 人）比较。
            实验十（vol02 152 条升级点）：有金标的 3 条正确缝全部由 unet_seam 进池；扩池后仍与 U-Net 分歧 ≥100 的 33 条
            是整字翻边 / 两字并一格这类结构性错，留给人。"""
            y_line = float(bounds[k_])
            n = ink_bin.shape[1]   # x_hi 越出列图宽（column_grid 外扩列）时切片变窄，不能用 x_hi - x_lo
            extra: list[tuple[str, np.ndarray]] = []
            gs = getattr(cut_judge, "guided_seam", None)
            if gs is not None:
                sm = gs(col_gray, x_lo, x_hi, int(round(up_c.y0)), int(round(dn_c.y1)), y_line, ink_threshold=ink_threshold,
                        band=band_g)
                if sm is not None and len(sm) == n:
                    extra.append(("unet_seam", np.asarray(sm, dtype=int)))
            if med_h > 0:
                from ...seg import seam as _seam2
                for kind, center in (("period_up", int(round(up_c.y0 + med_h))), ("period_dn", int(round(dn_c.y1 - med_h)))):
                    if 0 < center < h and abs(center - y_line) >= 4:
                        sm = _seam2.find_seam(ink_bin, center, band=band_p)
                        extra.append((kind, np.asarray(sm, dtype=int)))
            have = [tuple(int(v) for v in (c.y if c.y is not None else np.full(n, int(round(y_line))))) for c in cands]
            new_c: list[SeamCandidate] = []
            for kind, sm in extra:
                key = tuple(int(v) for v in sm)
                if key in have:
                    continue
                have.append(key)
                new_c.append(SeamCandidate(kind=kind, y=[int(v) for v in sm],
                                           seam_ink=int(ink_bin[np.clip(sm, 0, h - 1), np.arange(n)].sum()),
                                           dev_max=int(np.abs(sm - y_line).max())))
            if not new_c:
                return cands
            res = cut_judge.assess(col_gray, x_lo, x_hi, int(round(up_c.y0)), int(round(dn_c.y1)), y_line,
                                   [c.y for c in new_c], ink_threshold=ink_threshold)
            if res is not None and len(res[0]) == len(new_c):
                for c, s_, d_ in zip(new_c, res[0], res[1]):
                    c.agree = s_
                    c.dis_unet = int(d_)
            return list(cands) + new_c

        for k in range(1, n_slots):
            up, dn = by_pos.get(k, []), by_pos.get(k + 1, [])
            if len(up) != 1 or len(dn) != 1 or up[0].kind != "char" or dn[0].kind != "char":
                continue
            y = int(round(bounds[k]))
            if not (0 <= y < h):
                continue
            if not ink_bin[y].any():
                # L0′（2026-09-15）：干净格线里的「切进字里」嫌疑也建切点（只有直线一条）并过探针，
                # 其余干净格线仍旧不建切点。见 SPLIT_* 常量的说明。
                suspect = _split_suspect(up[0], dn[0])
                if not suspect and not _height_off(up[0], dn[0]):
                    continue
                cands = [SeamCandidate(kind="straight", y=None, seam_ink=0, dev_max=0)]
                cands, chosen, chosen_by, escalate, escalate_reason = _resolve_and_probe(cands, 0, up[0], dn[0], k, clean=True)
                chosen, chosen_by = _gap_guard(cands, chosen, chosen_by, ink_bin, float(bounds[k]), period, cut_gap_guard,
                                               splits=_splits_fn() if cut_gap_keep_glyph else None)
                origin = "split_suspect" if suspect else "clean_probe"
                if escalate_reason:
                    escalate_reason = origin + " " + escalate_reason
                cut_cands.append(CutPointCandidates(k=k, y=float(bounds[k]),
                                                    slot_above=up[0].slot, slot_below=dn[0].slot,
                                                    candidates=cands, chosen=chosen, chosen_by=chosen_by,
                                                    escalate=escalate, escalate_reason=escalate_reason,
                                                    origin=origin))
                if cands[chosen].kind != "straight":   # 人裁收敛到折线时照写 seam_*
                    up[0].seam_bottom = cands[chosen].y
                    dn[0].seam_top = cands[chosen].y
                continue
            # 1) 直线永远是候选（dev_max=0，也是不切时的兜底）
            straight_ink = int(ink_bin[y].sum())
            s_ink = straight_ink if straight_seam_ink else 0
            cands = [SeamCandidate(kind="straight", y=None, seam_ink=s_ink, dev_max=0)]
            sm = _seam.find_seam(ink_bin, y, band=band_n)
            if int(np.abs(sm - y).max()) > 0:
                cands.append(SeamCandidate(kind="seam_narrow", y=sm.tolist(),
                                           seam_ink=int(_seam.seam_ink(ink_bin, sm)),
                                           dev_max=int(np.abs(sm - y).max())))
            if _seam.seam_ink(ink_bin, sm) > _seam.SEAM_MAX_INK and seam_band < _seam.SEAM_BAND_WIDE:
                # 分级走廊：窄走廊绕不开就到宽走廊再找一次（只对"本来要放弃"的格线放宽）
                sm = _seam.find_seam(ink_bin, y, band=band_w)
                if int(np.abs(sm - y).max()) > 0:
                    cands.append(SeamCandidate(kind="seam_wide", y=sm.tolist(),
                                               seam_ink=int(_seam.seam_ink(ink_bin, sm)),
                                               dev_max=int(np.abs(sm - y).max())))
            # 2) 现役选择规则 + 候选池过滤，**两件事分开算**。
            #
            # `chosen` 是「现役本来走直线还是折线」的开关（决定要不要写 `seam_*`），
            # 规则一字未改：走完上面两步后的 `sm` 若绕不开墨就保持直线。
            # `chosen` 用**旧池**下标算完再随过滤重指，不跟过滤后的列表长度互相推
            # （两者耦合过：过滤一旦真的删掉东西，`len(cands)-1` 就指错了）。
            #
            # `candidates` 是**攒给下游打分函数的样本池**（见 products/kinds/cells.py
            # 的 `CutPointCandidates`），它的职责不是被现役的选法裁剪。过滤判据按
            # 「这条缝值不值得记为一条**不同的**切线」定，而**不能按偏离量**：
            # 实测（vol01 全册 2651 条有墨格线）偏离量与「直线穿墨量」单调正相关
            # （dev 0–2px 时直线平均 2.8 墨，dev 20px+ 时 15.0 墨）——偏离大是直线
            # 本身更差的结果，拿它当尺度会优先砍掉干活最多的候选。用户 2026-09-10：
            # 「一个字上面少 5px 有时还是很明显」——偏得小但绕开了墨，是真的切得好些。
            #
            # 所以判据用**省墨量**：`seam_ink >= straight_ink` 的缝与直线是同一把刀。
            # 但注意这条**现在恒不成立**：上面两处 append 都要求 `dev > 0`，而实测
            # 每条 `dev > 0` 的缝都省墨（`find_seam` 的代价函数本身在最小化路径墨量）。
            # 也就是说过滤现在一条都删不掉，全册 A/B 与不设过滤逐位相同。
            # 留着它是因为它把「入池的必须真的绕开了墨」这条不变量写在代码里——
            # 将来若放宽 append 条件（如允许记 `dev == 0` 的缝），它就会开始起作用。
            #
            # 上面第 1057 行的 `ink_bin[y].any()` 保证走到这里直线一定有墨，
            # 所以 `straight_ink >= 1`，判据不会因直线本来无墨而空转。
            chosen = 0 if (int(np.abs(sm - y).max()) == 0
                           or _seam.seam_ink(ink_bin, sm) > _seam.SEAM_MAX_INK) else len(cands) - 1
            # 过滤：剔掉一点墨都不省的折线候选（与直线是同一把刀），直线恒在池首。
            # 现在恒删不掉任何一条，理由见上面长注释；`chosen` 仍按旧池下标定位、
            # 随过滤重指，这样将来过滤真的生效时它不会指错。
            chosen_seam = None if chosen == 0 else cands[chosen].y
            kept = [SeamCandidate(kind="straight", y=None, seam_ink=s_ink, dev_max=0)]
            chosen = 0
            for c in cands[1:]:
                if c.seam_ink >= straight_ink:
                    continue
                if chosen_seam is not None and np.array_equal(np.asarray(c.y),
                                                              np.asarray(chosen_seam)):
                    chosen = len(kept)
                kept.append(c)
            cands = kept
            # 3) 窄走廊「零墨且贴着直线」、且现役本就选中了它时，直线不算真
            # 候选——用户 2026-09-11 实测：Step7 待裁里 72%（vol02 181/250）
            # 是「直线穿墨、窄走廊完全绕开且偏移 <10px」这类，窄走廊明显
            # 更好，不该占用人力去比。判据三个都要：**现役已选中这条折线**
            # （`chosen == 1`，不改变现役切分行为，只是不再挡人）+ **零墨**
            # （不是"省墨"，是绕得干干净净）+ **偏移小**（用户原话「一个字
            # 上面少 5px 有时还是很明显」——偏移大时仍是真候选，留给人判）。
            # 只在「唯一折线候选就是它」时收，别处（如还有 seam_wide）留给
            # 下游打分，不在这里拍。
            #
            # ⚠️ 收缩后 `chosen` 恒为 0，但那是「候选池第 0 项」不是「选中了
            # 直线」——下面第 1183 行判断改用 `cands[chosen].kind != "straight"`，
            # 不能再用 `chosen != 0`（候选池不再保证 straight 恒在池首）。
            if (chosen == 1 and len(cands) == 2 and cands[1].kind == "seam_narrow"
                    and cands[1].seam_ink == 0 and cands[1].dev_max < 10):
                cands = [cands[1]]
                chosen = 0
            # 4) 人裁回流（必须在裁判之前——`seam_ok` 收敛的是人当时看到的现役折线；2026-09-14 vol02 p33 实锤）
            # 5) L2 裁判 + L2′ 分歧探针（2026-09-15，10 卡）：所有粘连切点（含单候选、含人裁收敛后的）都过一次
            #    U-Net，记一致率与分歧块；池 ≥2 时按门槛改选；所选分歧块 ≥ ESCALATE_BLOB 标 `escalate`（人裁过的
            #    不标）。只记录不改选法：拿不准的交下游再审。两步都在 `_resolve_and_probe` 里，与 L0′ 嫌疑切点共用。
            cands, chosen, chosen_by, escalate, escalate_reason = _resolve_and_probe(cands, chosen, up[0], dn[0], k)
            chosen, chosen_by = _gap_guard(cands, chosen, chosen_by, ink_bin, float(bounds[k]), period, cut_gap_guard,
                                               splits=_splits_fn() if cut_gap_keep_glyph else None)
            if cut_free_seam > 0:
                cands, chosen, chosen_by = _free_seam(cands, chosen, chosen_by, ink_bin, _cc(), float(bounds[k]), period,
                                                      cut_free_seam, up[0], dn[0], cut_judge, col_gray, x_lo, x_hi,
                                                      ink_threshold)
            if cut_white_row > 0:
                cands, chosen, chosen_by = _white_row(cands, chosen, chosen_by, ink_bin, _cc(), float(bounds[k]), period,
                                                      cut_white_row, up[0], dn[0])
            if cut_glyph_line > 0:
                cands, chosen, chosen_by = _glyph_line(cands, chosen, chosen_by, ink_bin, _cc(), float(bounds[k]), period,
                                                       cut_glyph_line, up[0], dn[0])
            if cut_blob_settle > 0:
                cands, chosen, chosen_by = _blob_settle(cands, chosen, chosen_by, ink_bin, _cc(), float(bounds[k]), period,
                                                        cut_blob_settle, up[0], dn[0])
            cp = CutPointCandidates(k=k, y=float(bounds[k]),
                                    slot_above=up[0].slot, slot_below=dn[0].slot,
                                    candidates=cands, chosen=chosen, chosen_by=chosen_by,
                                    escalate=escalate, escalate_reason=escalate_reason)
            cut_cands.append(cp)
            if cands[chosen].kind != "straight":   # 现役行为：选中折线才写 seam_*
                up[0].seam_bottom = cands[chosen].y
                dn[0].seam_top = cands[chosen].y
        result.cut_candidates = cut_cands
    result.cells = cells
    return result


BAR_CELL_H = 0.3      # 格里的墨高不超过这么多格高就当「一」这类矮横。U-Net 常把上字的点脚分给下面的「一」（北行日錄 27:8「寒／一」，
                      # 2026-12-24）；列首列尾的版框残线也是一道矮横，但折线把残线划走后白缝变宽，靠白缝宽窄分开（三国志 05 三列）
GAP_CORRIDOR_Q = 10   # 白走廊取逐列白段长的这个百分位（容几个霉点、毛边列）
GAP_INK_COLS = 0.02   # 切线压墨的列数 > max(2, 内容宽 × 这么多) 就不算在白缝里


def _adopt_rel_pick(cands, n_old: int, dis_chosen: int, ink_cap: int, adopt_rel: float, min_px: float | None = None) -> int | None:
    """`adopt_rel` 相对改选（segment_column 文档；2026-11-18 脉经）：现选分歧 ≥ `ADOPT_REL_MIN` 时，扩池候选（下标 ≥ `n_old`）里
    分歧 ≤ min(`ADOPT_REL_CAP`, adopt_rel×现选分歧) 的取分歧最小的那条（同分取穿墨少的）；`ink_cap` 为 0（干净格线）时只认不穿墨的。
    没有返回 None。"""
    from ...seg.cut_select import ADOPT_REL_CAP, ADOPT_REL_MIN
    if adopt_rel <= 0 or dis_chosen < (ADOPT_REL_MIN if min_px is None else min_px):
        return None
    cap = min(ADOPT_REL_CAP, adopt_rel * dis_chosen)
    ok = [i for i in range(n_old, len(cands))
          if cands[i].dis_unet is not None and cands[i].dis_unet <= cap
          and (ink_cap > 0 or cands[i].seam_ink <= 0)]
    return min(ok, key=lambda i: (cands[i].dis_unet, cands[i].seam_ink)) if ok else None


def _gap_corridor(ink_bin: np.ndarray, ys, y_line: float, cap: int, clean: bool = False) -> float:
    """一条切线（`ys`：逐列 y，None＝直线 `y_line`）的白走廊宽：每列从切线那一行往上下数连续白像素（各至多 `cap` 行），
    取逐列白段长的 `GAP_CORRIDOR_Q` 百分位。直线落在整行白的字缝里≈字缝宽；贴着笔画绕的折线、字内两笔之间的窄缝都小。
    `clean`：切线压墨的列超过 `GAP_INK_COLS`（容几点霉点）就记 0——换过去的那条要干净（细竖笔只占几列，百分位看不出来）；
    现选那条不加这条（压着几列细笔画、两边是宽字缝的直线，本来就对）。"""
    h, w = ink_bin.shape
    if w == 0:
        return 0.0
    yv = np.full(w, int(round(y_line)), dtype=np.int64) if ys is None else np.asarray(ys, dtype=np.int64)[:w]
    if len(yv) < w:
        yv = np.concatenate([yv, np.full(w - len(yv), yv[-1] if len(yv) else int(round(y_line)))])
    yv = np.clip(yv, 0, h - 1)
    if clean and int(ink_bin[yv, np.arange(w)].sum()) > max(2, GAP_INK_COLS * w):
        return 0.0
    runs = np.zeros(w)
    for x in range(w):
        col = ink_bin[:, x]
        y = int(yv[x])
        if col[y]:
            continue
        a = y
        while a > 0 and y - a < cap and not col[a - 1]:
            a -= 1
        b = y
        while b < h - 1 and b - y < cap and not col[b + 1]:
            b += 1
        runs[x] = b - a + 1
    return float(np.percentile(runs, GAP_CORRIDOR_Q))


def _bar_swells(ink_bin: np.ndarray, top: float, bottom: float, y_line: float, ys, period: float) -> bool:
    """干净直线 `y_line` 上下两格（`top`–`bottom`）有一格只有一道矮横（「一」，见 `BAR_CELL_H`），换成折线 `ys` 就不再是矮横，
    而且折线所在的白缝比直线的窄：邻字的点脚被划给了「一」，这条折线不该换。"""
    h, w = ink_bin.shape
    a, b = max(0, int(round(top))), min(h, int(round(bottom)))
    if b <= a or w == 0:
        return False
    win, rows_y = ink_bin[a:b], np.arange(a, b)[:, None]
    need = max(2, GAP_INK_COLS * w)

    def is_bar(m: np.ndarray) -> bool:
        rows = np.nonzero(m.sum(axis=1) > need)[0]
        return len(rows) > 0 and rows[-1] - rows[0] + 1 <= BAR_CELL_H * period

    up0, up1 = rows_y < int(round(y_line)), rows_y < _line_ys(ys, y_line, w)[None, :]
    if not any(is_bar(win & m0) and not is_bar(win & m1) for m0, m1 in ((up0, up1), (~up0, ~up1))):
        return False
    cap = int(np.ceil(period))
    return _gap_corridor(ink_bin, ys, y_line, cap) < _gap_corridor(ink_bin, None, y_line, cap)


def _gap_guard(cands, chosen: int, chosen_by: str, ink_bin: np.ndarray, y_line: float, period: float,
               guard: float, splits=None) -> tuple[int, str]:
    """`cut_gap_guard`：选中的切线不在白缝里（白走廊 < 门槛），池里另有干净地落在白缝里的，改用白走廊最宽的那条（同宽取池里靠前的）。
    选中那条已在白缝里的不动，哪怕别的更宽：试过「窄缝换宽缝」（走廊宽 2 倍就换），史記 09／26 册把「多」的撇、「之」的捺劈开
    （32:117:2、01:64:8），宽的那条常是字内大白（A22 11-17）。"""
    if guard <= 0 or period <= 0 or chosen_by == "human" or len(cands) < 2:
        return chosen, chosen_by
    need = guard * period
    cap = int(np.ceil(period))
    cor = [_gap_corridor(ink_bin, c.y, y_line, cap, clean=i != chosen) for i, c in enumerate(cands)]
    if cor[chosen] >= need:
        return chosen, chosen_by
    if splits is not None:
        # `cut_gap_keep_glyph`（史記 r78，A22 11-17）：换过去的线不许劈开原线没劈的单字大小连通块，也不许往上抬、把上字一大段
        # 划给下格（`_gap_move_hurts`）。白走廊宽的那条常贴着戈钩内侧走（13:131:6 代、28:61:5 實：钩里那片白也算走廊，压墨
        # ≤2 像素过了 clean），或是 seam_wide 探进上字字内大白（42:71:5 彬的彡、42:100:1 為的钩）。
        w = ink_bin.shape[1]
        cur = _line_ys(cands[chosen].y, y_line, w)
        cor = [v if i == chosen or v < need or not splits(cur, _line_ys(cands[i].y, y_line, w)) else 0.0
               for i, v in enumerate(cor)]
    best = max(range(len(cands)), key=lambda i: (cor[i], -i))
    if cor[best] < need or best == chosen:
        return chosen, chosen_by
    return best, "gap"


# 劈字判据与换线护栏在 `seg/seam`（split_blobs／blobs_keep_sides，2026-11-18 A22 U2 抽出，常数原值）
FREE_SEAM_FRAC = _seam.SPLIT_FRAC
FREE_SEAM_EXT = _seam.SPLIT_EXT
FREE_SEAM_HMAX = _seam.SPLIT_HMAX
FREE_SEAM_MIN_AREA = _seam.SPLIT_MIN_AREA
FREE_SEAM_ZERO = 2          # 折线穿墨 ≤ 这么多像素算不穿墨（容毛边、霉点）
FREE_SEAM_KEEP = 0.5        # 找不到零墨路时：穿墨 ≤ 原线这么多倍、且不再劈原来那块，才换
FREE_SEAM_MARGIN = 0.25     # 折线不越过上格顶、下格底往里这么多格高
FREE_SEAM_SIDE = _seam.SIDE_TOL  # 被劈的块换线后另一边至多留这么多（面积比）


def _line_ys(ys, y_line: float, w: int) -> np.ndarray:
    yv = np.full(w, int(round(y_line)), dtype=np.int64) if ys is None else np.asarray(ys, dtype=np.int64)[:w]
    if len(yv) < w:
        yv = np.concatenate([yv, np.full(w - len(yv), yv[-1] if len(yv) else int(round(y_line)))])
    return yv


def _split_glyphs(lab: np.ndarray, stats: np.ndarray, yv: np.ndarray, period: float) -> set[int]:
    """切线 `yv` 劈开的单字大小连通块（`seg.seam.split_blobs`）。"""
    return _seam.split_blobs(lab, stats, yv, period)


def _free_seam_path(ink_bin: np.ndarray, lo: int, hi: int, y_line: float) -> tuple[int, np.ndarray] | None:
    """`[lo, hi)` 行带内逐列 |dy|≤1 的最省墨折线（列图坐标）：(穿墨像素数, 逐列 y)。同价先走平、终点取离 `y_line` 近的。"""
    sub = ink_bin[lo:hi].astype(np.int64)
    r, w = sub.shape
    if r < 3 or w < 1:
        return None
    big = 1 << 40
    cost = sub[:, 0].copy()
    back = np.zeros((r, w), np.int8)
    for x in range(1, w):
        c = np.stack([cost, np.r_[cost[1:], big], np.r_[big, cost[:-1]]])   # 从 r、r+1、r−1 来
        kk = c.argmin(0)
        cost = c[kk, np.arange(r)] + sub[:, x]
        back[:, x] = kk
    row = int(np.lexsort((np.abs(np.arange(r) + lo - y_line), cost))[0])
    best = int(cost[row])
    ys = [row]
    for x in range(w - 1, 0, -1):
        b = back[row, x]
        row += 1 if b == 1 else (-1 if b == 2 else 0)
        ys.append(row)
    return best, np.asarray(ys[::-1], dtype=np.int64) + lo


def _free_seam(cands, chosen: int, chosen_by: str, ink_bin: np.ndarray, cc, y_line: float, period: float,
               band: float, up_c, dn_c, judge, col_gray, x_lo: int, x_hi: int, ink_threshold: int):
    """`cut_free_seam`：选中那条还劈着单字大小的连通块，就在 ±`band` 格内找最省墨折线，够干净就加进池并改选（见 segment_column 文档）。
    返回 (cands, chosen, chosen_by)。"""
    if band <= 0 or period <= 0 or chosen_by == "human":
        return cands, chosen, chosen_by
    lab, stats = cc
    h, w = ink_bin.shape
    if w < 2:
        return cands, chosen, chosen_by
    cur = _line_ys(cands[chosen].y, y_line, w)
    split = _split_glyphs(lab, stats, cur, period)
    if not split:
        return cands, chosen, chosen_by
    m = FREE_SEAM_MARGIN * period
    lo = int(max(0, np.ceil(y_line - band * period), np.ceil(up_c.y0 + m)))
    hi = int(min(h, np.floor(y_line + band * period) + 1, np.floor(dn_c.y1 - m) + 1))
    found = _free_seam_path(ink_bin, lo, hi, y_line)
    if found is None:
        return cands, chosen, chosen_by
    ink_new, ys = found
    ink_cur = int(ink_bin[np.clip(cur, 0, h - 1), np.arange(w)].sum())
    if ink_new > FREE_SEAM_ZERO and not (ink_new <= FREE_SEAM_KEEP * ink_cur
                                         and not (split & _split_glyphs(lab, stats, ys, period))):
        return cands, chosen, chosen_by
    if np.array_equal(ys, cur):
        return cands, chosen, chosen_by
    if not _free_seam_keeps_sides(lab, stats, cur, ys, split, period):
        return cands, chosen, chosen_by
    new = SeamCandidate(kind="free_seam", y=[int(v) for v in ys], seam_ink=int(ink_new),
                        dev_max=int(np.abs(ys - y_line).max()))
    if judge is not None:                 # 只记一致率供下游看，不拿它拦（U-Net 正是把戈钩判给下字的那个，见 FREE_SEAM_SIDE）
        res = judge.assess(col_gray, int(x_lo), int(x_hi), int(round(up_c.y0)), int(round(dn_c.y1)), y_line,
                           [new.y], ink_threshold=ink_threshold)
        if res is not None and len(res[0]) == 1:
            new.agree = res[0][0]
            new.dis_unet = int(res[1][0])
    return list(cands) + [new], len(cands), "free"


def _free_seam_keeps_sides(lab: np.ndarray, stats: np.ndarray, cur: np.ndarray, new: np.ndarray, split: set[int],
                           period: float) -> bool:
    """换线护栏：只修「上字的笔画伸进下格」——被原线劈开的块墨大半在上格（≥ 一半），换线后要整块（≥ 1−`FREE_SEAM_SIDE`）
    归上格；别的单字大小的块不许换边（墨大半从一边挪到另一边）。
    史記 42 册 14 处看图：墨大半在上格的 6 处（或/在、滅/詩、城/范 戈钩，子/峻 钩，十/篇 竖尾，無/字）全对；墨大半在下格的
    8 处对错各半（通/共 零墨路走进甬与辶之间、整个辶给了下字，急/政 心给了下字，穆/清、以/次），分不开，不做。
    U-Net 一致率也分不开（两类换线后都掉 0.07–0.15），只记不拦。"""
    return _seam.blobs_keep_sides(lab, stats, cur, new, split, period, split_to="up")


GAP_DOWN_SPAN = 0.35   # `cut_gap_keep_glyph`：换线后从上格划给下格的墨，上下跨这么多格高就不换


def _gap_move_hurts(lab: np.ndarray, stats: np.ndarray, cur: np.ndarray, new: np.ndarray, period: float) -> bool:
    """`cut_gap_keep_glyph`：线从 `cur` 换到 `new` 会不会坏字——劈开原线没劈的单字大小连通块，或新线往上抬、把上格一段
    上下跨 ≥`GAP_DOWN_SPAN` 格高的墨划给下格（几块小墨合起来算：彬的彡、為的钩连着大块）。
    往下挪（把下格的墨划给上格）不拦：史記 79 处 gap 改选看图，跨 0.3–0.53 格的下挪（雲、醫、蓋、農）都对；
    上抬跨 ≥0.38 格的 7 处（代、彬、為、學、武、城、農）全错，≤0.31 格的（多/稱、以/東）对。"""
    if _split_glyphs(lab, stats, new, period) - _split_glyphs(lab, stats, cur, period):
        return True
    rows = np.arange(lab.shape[0])[:, None]
    moved = (lab > 0) & (rows >= new[None, :]) & (rows < cur[None, :])
    r = np.nonzero(moved.any(1))[0]
    return bool(len(r)) and (r[-1] - r[0] + 1) >= GAP_DOWN_SPAN * period


WHITE_ROW_INK = FREE_SEAM_ZERO   # 一行压墨 ≤ 这么多像素算整行白（容毛边、霉点）


def _white_row(cands, chosen: int, chosen_by: str, ink_bin: np.ndarray, cc, y_line: float, period: float,
               band: float, up_c, dn_c):
    """`cut_white_row`：选中那条还劈着单字大小的连通块、±`band` 格内有整行白的，挪到离原线最近那段整行白的正中
    （kind `white_row`，逐列同一 y）。不越过上格顶、下格底往里 `FREE_SEAM_MARGIN` 格高；过 `_white_row_ok` 才换，
    近的那段不过就试下一段。人裁不动。返回 (cands, chosen, chosen_by)。"""
    if band <= 0 or period <= 0 or chosen_by == "human":
        return cands, chosen, chosen_by
    lab, stats = cc
    h, w = ink_bin.shape
    if w < 2:
        return cands, chosen, chosen_by
    cur = _line_ys(cands[chosen].y, y_line, w)
    split = _split_glyphs(lab, stats, cur, period)
    if not split:
        return cands, chosen, chosen_by
    m = FREE_SEAM_MARGIN * period
    lo = int(max(1, np.ceil(y_line - band * period), np.ceil(up_c.y0 + m)))
    hi = int(min(h - 1, np.floor(y_line + band * period) + 1, np.floor(dn_c.y1 - m) + 1))
    if hi - lo < 1:
        return cands, chosen, chosen_by
    white = ink_bin[lo:hi].sum(1) <= WHITE_ROW_INK
    runs: list[tuple[int, int]] = []
    i = 0
    while i < len(white):
        if white[i]:
            j = i
            while j + 1 < len(white) and white[j + 1]:
                j += 1
            runs.append((lo + i, lo + j))
            i = j + 1
        else:
            i += 1
    runs.sort(key=lambda r: (0 if r[0] <= y_line <= r[1] else min(abs(r[0] - y_line), abs(r[1] - y_line)), r[0]))
    for a, b in runs:
        yy = (a + b + 1) // 2
        ys = np.full(w, yy, dtype=np.int64)
        if np.array_equal(ys, cur) or not _white_row_ok(lab, stats, cur, ys, split, period):
            continue
        rows = np.arange(h)[:, None]
        moved = (lab > 0) & (rows >= np.minimum(cur, ys)[None, :]) & (rows < np.maximum(cur, ys)[None, :])
        r = np.nonzero(moved.any(1))[0]
        if len(r) and r[-1] - r[0] + 1 >= GAP_DOWN_SPAN * period:
            continue      # 换边的墨上下跨太多：言/救 线挪进言的亠下，整个口划给下格（史記 23:181:5，A22 11-17）
        new = SeamCandidate(kind="white_row", y=[int(yy)] * w, seam_ink=int(ink_bin[yy].sum()),
                            dev_max=int(np.abs(ys - y_line).max()))
        return list(cands) + [new], len(cands), "white"
    return cands, chosen, chosen_by


def _white_row_ok(lab: np.ndarray, stats: np.ndarray, cur: np.ndarray, new: np.ndarray, split: set[int],
                  period: float) -> bool:
    """`cut_white_row` 护栏：被原线劈开的块整块（≥ 1−`FREE_SEAM_SIDE`）归它原来墨多的那边；别的单字大小的块不换边
    （墨大半从一边挪到另一边）。挡字内白缝：线挪进「二」两横之间、「言」亠下面，上横／亠会整块换到上格。"""
    return _seam.blobs_keep_sides(lab, stats, cur, new, split, period, split_to="major")


SETTLE_NEAR = 0.05      # `cut_glyph_line`：被劈块离两边别的墨的距离差不到这么多格高，拿不准归哪边，不动
SETTLE_XPAD = 0.3       # 量「别的墨」时左右各放宽这么多格高
GLYPH_LINE_TALL = 1.15  # 被劈块高过这么多格高（多半是两字粘成一块），不动
GLYPH_LINE_MAJ = 0.35   # 离两边一样近时，小的那边面积比不到这么多才按墨多的那边归


def _settle_side(lab: np.ndarray, stats: np.ndarray, i: int, cur: np.ndarray, top: int, bot: int, period: float) -> int:
    """被原线劈开的块 `i` 该归哪边：1 上、0 下、-1 拿不准。看它离哪边**别的墨**近（同一字的笔画挨着字身）：
    上格（`top`..原线）里除它以外的墨的最低行到它顶的距离，比下格（原线..`bot`）里别的墨的最高行到它底的距离；
    一边没有别的墨（它自己就是那一格的字）就归那边。差不到 `SETTLE_NEAR` 格高拿不准。"""
    x, y, cw, ch, a = (int(v) for v in stats[i])
    h, w = lab.shape
    xa, xb = max(0, x - int(SETTLE_XPAD * period)), min(w, x + cw + int(SETTLE_XPAD * period))
    sub = lab[:, xa:xb]
    other = (sub > 0) & (sub != i)
    cy = cur[xa:xb][None, :]
    rows = np.arange(h)[:, None]
    ru = np.nonzero((other & (rows < cy) & (rows >= top)).any(1))[0]
    rd = np.nonzero((other & (rows >= cy) & (rows < bot)).any(1))[0]
    if not len(ru) and not len(rd):
        return -1
    if not len(ru) or not len(rd):
        return 1 if not len(ru) else 0
    d_up = max(0, y - int(ru[-1]))
    d_dn = max(0, int(rd[0]) - (y + ch - 1))
    if abs(d_up - d_dn) < SETTLE_NEAR * period:
        return -1
    return 1 if d_up < d_dn else 0


def _glyph_line(cands, chosen: int, chosen_by: str, ink_bin: np.ndarray, cc, y_line: float, period: float,
                band: float, up_c, dn_c):
    """`cut_glyph_line`（见 segment_column 文档）：按连通块归属逐列画线。返回 (cands, chosen, chosen_by)。"""
    if band <= 0 or period <= 0 or chosen_by == "human":
        return cands, chosen, chosen_by
    lab, stats = cc
    h, w = ink_bin.shape
    if w < 2:
        return cands, chosen, chosen_by
    cur = _line_ys(cands[chosen].y, y_line, w)
    split = _split_glyphs(lab, stats, cur, period)
    if not split:
        return cands, chosen, chosen_by
    m = FREE_SEAM_MARGIN * period
    top, bot = int(max(0, up_c.y0)), int(min(h, dn_c.y1))
    lo = int(max(1, np.ceil(y_line - band * period), np.ceil(up_c.y0 + m)))
    hi = int(min(h - 1, np.floor(y_line + band * period), np.floor(dn_c.y1 - m)))
    if hi <= lo:
        return cands, chosen, chosen_by
    side: dict[int, int] = {}
    for i in split:
        if stats[i][3] > GLYPH_LINE_TALL * period:
            return cands, chosen, chosen_by
        s = _settle_side(lab, stats, i, cur, top, bot, period)
        if s < 0:      # 离两边一样近（多半两边都挨着）：墨明显偏一边（≥ 1−`GLYPH_LINE_MAJ`）就归那边
            x, y, cw, ch, a = (int(v) for v in stats[i])
            comp = lab[y:y + ch, x:x + cw] == i
            fu = int((comp & (np.arange(y, y + ch)[:, None] < cur[x:x + cw][None, :])).sum()) / a
            if min(fu, 1 - fu) > GLYPH_LINE_MAJ:
                return cands, chosen, chosen_by
            s = 1 if fu >= 0.5 else 0
        side[i] = s
    # 带内（再上下各放一格高，块伸出带外也要算）每个块归哪边：被劈的按 side，别的按墨多的那边
    r0, r1 = max(0, lo - int(period)), min(h, hi + int(period) + 1)
    sub = lab[r0:r1]
    ids = set(np.unique(sub).tolist()) - {0}
    up_mask = np.zeros_like(sub, dtype=bool)
    dn_mask = np.zeros_like(sub, dtype=bool)
    for i in ids:
        if i in side:
            is_up = side[i] == 1
        else:
            x, y, cw, ch, a = (int(v) for v in stats[i])
            comp = lab[y:y + ch, x:x + cw] == i
            is_up = int((comp & (np.arange(y, y + ch)[:, None] < cur[x:x + cw][None, :])).sum()) * 2 >= a
        (up_mask if is_up else dn_mask)[sub == i] = True
    rows = np.arange(r0, r1)[:, None]
    up_low = np.where(up_mask, rows, -1).max(0) + 1          # 上格墨最低行之下
    dn_high = np.where(dn_mask, rows, h).min(0)              # 下格墨最高行
    a_ = np.maximum(up_low, lo)
    b_ = np.minimum(dn_high, hi)
    if np.any(a_ > b_):
        return cands, chosen, chosen_by
    ys = np.clip(cur, a_, b_).astype(np.int64)
    if np.array_equal(ys, cur) or _split_glyphs(lab, stats, ys, period):
        return cands, chosen, chosen_by
    ink = int(ink_bin[np.clip(ys, 0, h - 1), np.arange(w)].sum())
    new = SeamCandidate(kind="glyph_line", y=[int(v) for v in ys], seam_ink=ink,
                        dev_max=int(np.abs(ys - y_line).max()))
    return list(cands) + [new], len(cands), "glyph"

SETTLE_MINOR = 0.35     # `cut_blob_settle`：被直线劈开的块，少的那截面积比不过这么多才整块归多的那边
SETTLE_SHALLOW = 0.3    # 同上：少的那截上下跨不过这么多格高
SETTLE_NARROW = 0.4    # 同上：少的那截左右宽不过这么多格高（钩尾、竖尾是窄的；宽的多半是粘上来的邻字横画，脉经 小｜腸）
SETTLE_PART = 0.25      # 同上：整块在直线一侧、高不过这么多格高的是小部件（点、钩），按离哪边的墨近再核一次
SETTLE_TALL_MAX = 1.3   # 同上：高字（驚、輩、歸，1.15～1.3 格高）也算单字，但少的那截面积比不过 SETTLE_TALL_MINOR 才动
SETTLE_TALL_MINOR = 0.15   # （高过 GLYPH_LINE_TALL 又不到 SETTLE_TALL_MAX 的块，只认脚、竖尾这种很小的一截；史記 25:114:8:20 驚｜曰）
SETTLE_MOVED = ("period_up", "period_dn", "white_row")   # 现选是整条挪了位置的线：以它的中位行为准，不以原直线


def _blob_sides(lab: np.ndarray, stats: np.ndarray, base: np.ndarray, r0: int, r1: int, top: int, bot: int,
                period: float) -> dict[int, int]:
    """`[r0, r1)` 行带里每个连通块该归哪边（1 上、0 下；拿不准的不在返回里），以直线 `base` 为准。"""
    out: dict[int, int] = {}
    min_a = FREE_SEAM_MIN_AREA * period * period
    for i in set(np.unique(lab[r0:r1]).tolist()) - {0}:
        x, y, cw, ch, a = (int(v) for v in stats[i])
        if ch > SETTLE_TALL_MAX * period:
            continue                      # 两字粘成一块（或界行残段）：不定
        comp = lab[y:y + ch, x:x + cw] == i
        up = comp & (np.arange(y, y + ch)[:, None] < base[x:x + cw][None, :])
        nu = int(up.sum())
        nd = a - nu
        if ch > GLYPH_LINE_TALL * period and not 0 < min(nu, nd) <= SETTLE_TALL_MINOR * a:
            continue                      # 高字：只认被劈开的小截（脚、竖尾），大截的拿不准是不是两字粘连
        if nu == 0 or nd == 0:
            side = 1 if nd == 0 else 0
            if ch <= SETTLE_PART * period and a < min_a * 4:
                if _part_nearer(lab, i, x, y, cw, ch, top, bot, period) != side:
                    continue              # 小部件要明显离本侧的墨近才定；拿不准或离另一侧近（直线可能偏了）照现选
            out[i] = side
            continue
        minor = (up if nu < nd else comp & ~up)
        rr = np.nonzero(minor.any(1))[0]
        cc_ = np.nonzero(minor.any(0))[0]
        if (min(nu, nd) <= SETTLE_MINOR * a and rr[-1] - rr[0] + 1 <= SETTLE_SHALLOW * period
                and cc_[-1] - cc_[0] + 1 <= SETTLE_NARROW * period):
            out[i] = 1 if nu >= nd else 0
    return out


def _part_nearer(lab: np.ndarray, i: int, x: int, y: int, cw: int, ch: int, top: int, bot: int, period: float) -> int:
    """小部件 `i` 离哪边别的墨近：1 上（它顶上方最近的墨）、0 下（它底下方最近的墨）、-1 差不到 `SETTLE_NEAR` 格高或两边都没墨。
    与 `_settle_side` 不同：只看它正上方、正下方（左右各放宽 `SETTLE_XPAD` 格高）的墨，不看切线。"""
    w = lab.shape[1]
    xa, xb = max(0, x - int(SETTLE_XPAD * period)), min(w, x + cw + int(SETTLE_XPAD * period))
    sub = lab[:, xa:xb]
    other = ((sub > 0) & (sub != i)).any(1)
    ru = np.nonzero(other[max(0, top):y])[0]
    rd = np.nonzero(other[y + ch:bot])[0]
    if not len(ru) and not len(rd):
        return -1
    d_up = y - (max(0, top) + int(ru[-1])) - 1 if len(ru) else 10 ** 9
    d_dn = int(rd[0]) if len(rd) else 10 ** 9
    if abs(d_up - d_dn) < SETTLE_NEAR * period:
        return -1
    return 1 if d_up < d_dn else 0


def _blob_settle(cands, chosen: int, chosen_by: str, ink_bin: np.ndarray, cc, y_line: float, period: float,
                 band: float, up_c, dn_c):
    """`cut_blob_settle`（见 segment_column 文档）：直线定归属，折线只把被劈开的小截整块归回去、不搬整块墨。
    返回 (cands, chosen, chosen_by)。"""
    if band <= 0 or period <= 0 or chosen_by == "human":
        return cands, chosen, chosen_by
    lab, stats = cc
    h, w = ink_bin.shape
    if w < 2:
        return cands, chosen, chosen_by
    cur = _line_ys(cands[chosen].y, y_line, w)
    yb = int(round(float(np.median(cur)))) if cands[chosen].kind in SETTLE_MOVED else int(round(y_line))
    base = np.full(w, yb, dtype=np.int64)
    m = FREE_SEAM_MARGIN * period
    top, bot = int(max(0, up_c.y0)), int(min(h, dn_c.y1))
    lo = int(max(1, np.ceil(yb - band * period), np.ceil(up_c.y0 + m)))
    hi = int(min(h - 1, np.floor(yb + band * period), np.floor(dn_c.y1 - m)))
    if hi <= lo:
        return cands, chosen, chosen_by
    r0 = int(max(0, min(lo, cur.min()) - 1))
    r1 = int(min(h, max(hi, cur.max()) + 2))
    side = _blob_sides(lab, stats, base, r0, r1, top, bot, period)
    ym = int(round(float(np.median(cur))))
    if side and abs(ym - yb) >= 2:
        # 现选整体偏离直线（直线偏了、扩池改选挪过）：按现选的中位行再定一遍，两遍说法一致的块才算定了
        #（脉经 實｜也：直线压在「貝」脚上面，现选绕到脚下面，不能再把脚拉给下字）
        s2 = _blob_sides(lab, stats, np.full(w, ym, dtype=np.int64), r0, r1, top, bot, period)
        side = {i: v for i, v in side.items() if s2.get(i) == v}
    if not side:
        return cands, chosen, chosen_by
    sub = lab[r0:r1]
    ids = np.zeros(int(lab.max()) + 1, dtype=np.int8)      # 0 不定、1 上、2 下
    for i, s_ in side.items():
        ids[i] = 1 if s_ == 1 else 2
    sd = ids[sub]
    rows = np.arange(r0, r1)[:, None]
    up_low = np.where(sd == 1, rows, -1).max(0) + 1          # 归上的墨最低行之下
    dn_high = np.where(sd == 2, rows, h).min(0)              # 归下的墨最高行
    ys = np.clip(cur, up_low, np.maximum(up_low, dn_high)).astype(np.int64)
    # 某列上下墨重叠，或要挪到 ±band 之外（长笔画）：这些列照现选，其余列照挪
    ys = np.where((up_low > dn_high) | (ys < lo) | (ys > hi), cur, ys)
    if np.array_equal(ys, cur):
        return cands, chosen, chosen_by
    ink = int(ink_bin[np.clip(ys, 0, h - 1), np.arange(w)].sum())
    new = SeamCandidate(kind="blob_line", y=[int(v) for v in ys], seam_ink=ink,
                        dev_max=int(np.abs(ys - y_line).max()))
    return list(cands) + [new], len(cands), "blob"


def _slot_to_pos_local(slot: int, n_raised: int) -> int:
    return slot + n_raised + 1 if slot < 0 else slot + n_raised


def measure_book_period(store, book_id: str, pages=None,
                        body_pages=None) -> float | None:
    """整册正文页 `period` 的中位数，给 `Book.period_prior` 当标定值。

    **不需要金标**：正文页的字格高是版式常量，实测 vol01 正文 108 页
    115.0±1.67px、vol02 186 页 113.0±2.37px——std 不到 2.5px，比逐页当场估
    稳得多（与 `border_geometry.measure_book_bottom_gap` 那条跨页一致性先验
    同一个套路）。

    ⚠️ **只能用正文页**。职名/目录页的字距本来就不同（vol01 roster 中位 70、
    std 15.6，toc std 13.2），混进来会把中位数拉偏十几个 px。`body_pages`
    不给时用一个粗筛兜底：取全书 period 的中位数并剔掉偏离超过 15% 的页
    ——那批偏得远的正是职名/目录页。**能拿到 page_type 金标时应当直接传
    `body_pages`**，粗筛只是没有金标时的退路。

    读现成的闸2产物，不重跑管线；返回 None 表示可用样本不足。
    """
    import statistics

    from ...core.spec import page_key

    vals: list[float] = []
    for pg in (pages if pages is not None else []):
        if body_pages is not None and pg not in body_pages:
            continue
        g = store.read(book_id, "column_gate", page_key(pg), "gate_manifest")
        # 兜底来的 period 不能再参与标定——那是循环论证（拿先验算先验）。
        if g is None or not g.period or getattr(g, "period_from_prior", False):
            continue
        vals.append(float(g.period))
    if len(vals) < 5:
        return None
    if body_pages is None:
        med = statistics.median(vals)
        vals = [v for v in vals if abs(v - med) <= 0.15 * med]
        if len(vals) < 5:
            return None
    return round(statistics.median(vals), 2)
