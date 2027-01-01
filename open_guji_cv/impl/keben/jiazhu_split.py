"""Step 3 附属：双行小注（夹注）的检出与 a/b 子列拆分。

**这是从生产 `clustering/extractor.py` 迁移过来的**，不是新设计——生产那版
是在两册实审里逐条踩出来的（尺子选错、门槛标定、桥接、噪点段否决、段端
归属五个坑各自付过代价，见 `doc/design/char_clustering_design.md`
「双行夹注 a/b 子列拆分 + 读序」「异常宽列缝」两节）。迁移时**逐条保留了
原判据与阈值**，只做了两处必要的适配（见下）；改动任何一个常量之前请先
读原文档里那一节记的失败案例。

对应关系：

| 生产（`extractor.py`）        | 这里                    |
|---|---|
| `_jiazhu_gap_center`          | `gap_center`            |
| `flag_jiazhu_runs`            | `link_runs`             |
| `extract_page` 里的「段端收编」 | `adopt_run_tails`       |
| `extract_page` 里的「a/b 拆分」 | 调用方（`row_boundaries.segment_column`）|
| `jiazhu_reading_order`        | `row_boundaries.reading_order` |

## 新链路上的两处适配

1. **尺子（`ref_w`）**：生产用的是页级「列距」（`grid.period`，书级刚性
   常量 174~186px）。新链路里 Step 2 的列图宽度就是相邻两条界行的间距，
   物理上即列距，所以直接拿列图内容窗口宽度当尺子；**但仍应传页级中位数
   而不是本列自己的宽度**——生产踩过的坑正是"尺子随窗口宽窄漂移"
   （vol02/171 补宽缝之后 span 比从 0.88 掉到 0.83，整段夹注反而判不出来）。
2. **界行必须先剥掉**：生产的格框图块经过连通体归属清理，界行残墨已被
   抹掉；新链路的列图是 Step 2 直接矫正出来的，**两侧边缘就压着界行**，
   贯穿全高的竖线会让每一格的墨迹跨度都顶满列宽、`SPAN_T` 判据直接失效
   （所有格都"像夹注"）。所以调用方必须先用
   `row_boundaries.find_content_window` 把两侧的墙剥掉，只把内容窗口内的
   图块喂进来。这一条是新链路独有的，生产那边不存在。

其余口径一律不动：判据仍在**裁紧前的格框图块**上量（裁紧是 Step 4 的事，
裁紧后谁都是满宽、判据必然失效），同一列所有格共用同一个 x 原点（缝中心
才能直接跨格比较）。
"""

from __future__ import annotations

import cv2
import numpy as np

# ── 常量：逐条对应 extractor.py 的 JIAZHU_* / JZ_* ──────────────
# 迁移时值全部照搬。**不要凭感觉调**——每个值后面都跟着一个实测案例。
INK_THRESHOLD = 128        # = extractor.BINARY_THRESHOLD_PATCH
SPAN_T = 0.75              # 两子列合起来占**列距**的比例下限。两册抽样 4023
                           # 格：普通字跨度/列距中位 0.592、95 分位 0.676，
                           # 夹注 0.78~0.97。0.85 会漏掉写得略窄的夹注
                           # （vol01/184 col9「陰陽五行／相宅相墓」量到 0.785）
GAP_MIN = 3                # 子列间缝宽下限（px）。部首缝只有 2~3px
MASS_W = 0.6               # 单个子列宽度上限（× 墨迹跨度）
ALIGN = 8                  # 相邻格缝中心相差不超过此才算同一条夹注（px）
ALIGN_PAIR = 16            # 结成头两格（还没有第三格可比）时的更松容差。
                           # **2026-09-27 vol02/vol03 实测新增**：全书"提要末尾
                           # 版本双行小注"（「內府藏本」「山東巡撫採進本」……只
                           # 2~3 行、每行仅 1~2 字）比长段夹注的缝位漂移大得多——
                           # 7 处真实命中（vol03 p6c6/p8c2/p42c3/p69c5/p86c7、
                           # vol02 p176c6/p178c7，均已看图核实、单侧连通体强度
                           # 2000+ 远高于 `CC_MIN`）里最大相邻漂移 15.5px，超过
                           # 原 `ALIGN`=8 达 1.9 倍，导致这两格从未被 `link_runs`
                           # 收编、退化成正文字送去识别（认出的是"部""精"这类
                           # 乱码，不是版本小注）。**全书扫描过 vol02+vol03 全部
                           # 页面**，除这 7 处外只找到 2 处漂移更大的候选，两处
                           # 单侧连通体强度均 <500（`CC_MIN`），已被强度闸挡下、
                           # 与 `ALIGN` 取值无关——**扩大到 16 没有引入任何新的
                           # 假阳性**。只放宽"刚起头结成两格"这一步（下方
                           # `link_runs` 用 `len(run) < 2` 判断），run 长到 3 格
                           # 及以上仍用原 `ALIGN`=8，不动长段夹注已验证过的行为。
MIN_RUN = 2                # 至少连续这么多格才判夹注
CC_MIN = 500               # 段中位「两侧较小 maxCC」低于此 → 噪点段否决
                           # （真小字 ≥1242px，纸面碎点 ≤327px，实测）
# 段端收编（奇数字末行只剩一个字 / 末行两字量不出缝）
TAIL_MIN_INK = 100         # 收编候选的总墨下限（px）
TAIL_A_FRAC = 0.8          # 单字尾：缝右（a 侧）墨占比下限
TAIL_GAP_BAND = 3          # 缝带半宽（px）
TAIL_GAP_FRAC = 0.02       # 缝带内墨占比上限（正文字的中竖会露馅）
HALF_MIN_INK = 30          # 拆出来的半格墨少于此不发格子（段末单半）
ROW_B_CC = 250             # 分型看 b 侧最大连通体：≥此是真笔画（「一」实测
                           # ~700+）→ 整行拆分；<此只是邻字残渣 → 单字尾。
                           # **分型不能拿墨占比**——vol02/4:5:20 末行「一|璉」
                           # 的「一」只占 18% 墨，被比例判据划成残渣、整个字
                           # 被丢掉，是红线事故。
# 段尾疑似闸（型 1：夹注段多延一格，把整宽正文字劈成两半）
# 判据见 `doc/design/jiazhu_defects_for_segmentation.md` 的原始报告（2 处
# 案例：vol02:57:4「子」、vol02:100:4:17「此」）。**2026-09-10 用生产真实
# 数据全书核实过一版"缝跨墨行占比 + b 墨量"的自动裁剪判据，18 处命中里
# 16 处是假阳性**（「內府藏本」「吳玉搢家藏本」一类真夹注小字，笔画粗、
# 缝窄，墨量特征和整宽字骗过缝检测的案例高度重叠，纯几何/墨量测不开）。
# 结论与正文粘连切分同构（文档 §三：图像信号到头，要识别引导）——这道闸
# 只能做**疑似标记**、绝不能自动裁段，裁段的假阳性会把真夹注小字错误地
# 当正文丢弃，是比漏检更贵的错误。
# 现在的判据（跨缝连通体面积占比）比旧版（行占比+b墨量）更贴近真实区分
# 特征，但仍不完美（vol02:57:4:21「能」这类真阳性也测不到，见上述复核
# 记录）——**宁可漏检也不误标**，标记的用途是把段尾送进人工审查队列，
# 不是自动改切分。
TAIL_SUSPECT_STRADDLE_FRAC = 0.8  # 缝 ±2px 内被同一连通体跨越，且该连通体
                                   # 面积占本格总墨量的比例下限


def _binary(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> np.ndarray:
    if patch.ndim == 3:
        patch = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    return (patch < ink_threshold).astype(np.uint8)


def gap_center(patch: np.ndarray, ref_w: float | None = None,
               ink_threshold: int = INK_THRESHOLD, span_t: float = SPAN_T) -> tuple[float, float] | None:
    """单格判据：图块若呈「双列小字」形态，返回 `(缝中心 x, strength)`。

    `patch` 是**内容窗口内的格框图块**（界行已剥掉、未裁紧），返回的 x 是
    patch 局部坐标。`ref_w` 是量跨度用的尺子，应传页级列距；不给退回图块
    宽度（只在没有页级量时用，判据会随列宽漂移，见模块头）。

    判据（逐条来自生产实测）：
    - 墨的总跨度占满列距（`span/ref_w ≥ SPAN_T`）——夹注两子列合起来跟正文
      一样宽，单字只占 0.6~0.7，这是唯一不重叠的量；
    - 中缝 ≥ `GAP_MIN` px（部首缝只有 2~3px），且缝要落在**墨迹跨度**的
      中段 30%~70%——不是图块的中段，图块两侧留白多少由窗口宽窄决定；
    - 两侧墨量均衡（各 ≥40px、比值 ≥0.25），单侧宽度 ≤ `MASS_W × span`；
    - `strength` = 两侧较小的最大连通体面积，交给 `link_runs` 按段中位数
      否决噪点段（单格不卡，薄字「一/三」会误伤）。

    单格判据会被个别左右结构字骗到，**必须配合 `link_runs` 的列上下文使用**。
    """
    binary = _binary(patch, ink_threshold)
    h, w = binary.shape
    if binary.sum() < 80:
        return None
    xp = binary.sum(axis=0)
    ink = np.flatnonzero(xp > 0)
    if len(ink) < 10:
        return None
    x0, x1 = int(ink[0]), int(ink[-1])
    span = x1 - x0 + 1
    if span / float(ref_w or w) < span_t:
        return None
    runs: list[tuple[int, int]] = []
    start = None
    for i, v in enumerate(xp[x0:x1 + 1]):
        if v == 0 and start is None:
            start = i
        elif v > 0 and start is not None:
            runs.append((start, i))
            start = None
    gaps = [(a, b) for a, b in runs
            if a > span * 0.30 and b < span * 0.70 and b - a >= GAP_MIN]
    if not gaps:
        return None
    ga, gb = max(gaps, key=lambda r: r[1] - r[0])
    left = binary[:, x0:x0 + ga]
    right = binary[:, x0 + gb:x1 + 1]
    if min(int(left.sum()), int(right.sum())) < 40:
        return None
    if min(left.sum(), right.sum()) / max(left.sum(), right.sum()) < 0.25:
        return None
    if max(left.shape[1], right.shape[1]) > MASS_W * span:
        return None
    strength = float(w * h)
    for side in (left, right):
        n, _lab, stats, _c = cv2.connectedComponentsWithStats(
            np.ascontiguousarray(side))
        strength = min(strength, float(stats[1:, 4].max()) if n > 1 else 0.0)
    return float(x0 + (ga + gb) / 2), strength


# ── 單行小注（小字只占半列、另半列空着） ────────────────────────
# **这是 zongmu 两册没有的版式**（vol02 全书 317 个 a 半格，43 个是段尾单半、
# 其余全是成对双行，**没有一个是孤立的半宽小注**），所以原判据完全没覆盖它：
# `gap_center` 要求「两子列合起来占满列距」，而單行小注只有一个子列有字，
# 跨度只有 0.49，**比正文字（0.70）还窄**，判据方向正好相反，怎么调
# `SPAN_T` 都测不到。bxgb（樓鑰《北行日録》知不足齋刻本）大量用这种版式给
# 人名作注（校對本里用【】标出：「梁監門【叔玠】」「沈尉【德潤】」）。
#
# 判据三条（bxgb 全书 18,220 个正文格实测标定）：
#   跨度  span/ref_w < SOLO_SPAN_MAX —— 正文字 p05 0.554、中位 0.703；
#         命中的 74 格 0.39~0.56。**这条单独用不行**，窄正文字（下/十/上）
#         也只有 0.62~0.69，所以必须配下一条；
#   偏置  右半墨占比 > SOLO_RIGHT_FRAC —— 正文字 p99 0.782、最近的落选
#         0.903；命中的 74 格 0.960~1.000。中间空着 0.06 的档；
#   墨量  >= SOLO_MIN_INK —— 低于此的 12 格实测全是纸缘残墨与污点
#         （p10c17 那一列的边缘残渣，肉眼看不是字），真小注最低 690。
# 三条都过才判，实测 74 格全部落在 42 列里，`p6c13` 的「瀛」「楫」正是其中两格。
#
# ⚠️ **只认右半（a 子列）**：74 格无一例外全在右半，左半一个都没有——這是
# 版式决定的（小注接在正文字之后、顶右侧起写）。不要"顺手"把左半也加上，
# 那等于放开一倍的假阳性面，而实测根本没有左半的样本支撑。
SOLO_SPAN_MAX = 0.62       # 跨度/列距上限
SOLO_RIGHT_FRAC = 0.93     # 墨落在右半的比例下限
SOLO_MIN_INK = 600         # 总墨下限（px），滤掉纸缘残墨/污点
# ⚠️ **已知漏检一例，三条路都试过，别再走**（2026-09-17，bxgb p3c4s5「覿」）：
# 那一格右半是真小注「覿」（右半最大连通体 934px），左半散布着**一整片碎墨渍**
# （7 个碎块、总面积 194、最大 62px，肉眼可见是印污不是字）。碎渍把跨度撑到
# 1.000、右半墨占比压到 0.887，两条判据同时落空。试过的三条补救都不划算：
#   1. 量跨度前剔掉小连通体（<80~250px）：「覿」能捞回，但同一门槛下
#      「上/十/下/寸」这类窄正文字也跟着通过——1 个真阳性换 4~5 个假阳性；
#   2. 改量「右半自身的跨度」：真小注 rspan p05=0.391、最小 0.270，与那批窄
#      正文字（0.336~0.378）**分布重叠**，卡它必然误伤真小注；
#   3. 改量「右半字高/格高」：真小注 0.867(中位)~1.000，窄正文字 0.881~0.906，
#      同样重叠，分不开。
# 根子在于干扰恰好落在左半，与「左半空着」这个核心信号正面冲突——纯几何量
# 到头了（与正文粘连切分、夹注型1 同构：图像信号到头，要识别引导）。
# **宁可漏这一格，不可放开假阳性面**；留给人审兜底。
SOLO_COL_INK_MIN = 2       # 量跨度时，每列墨量低于此的**不算有墨**。
                           # 跨度取「最外侧有墨的列」，拿绝对最外点的话
                           # **一个孤立像素就能毁掉判据**：p8c2s5「袤」在 x=0
                           # 处有 1px 纸缘残渣，跨度从 ~0.5 被撑到 1.009，
                           # 右半墨占比 0.995 完全正确却因此落选。
                           # 全书实测：门槛 1（即不过滤）76 格、2 和 3 都是
                           # 79 格（多捞回「袤」「茂」「子」，均已看图确认是
                           # 真小注），2 与 3 结果相同说明不是卡在临界值上。

COLUMN_FRAC_T = 0.25       # 整列判据：非空白格里有这个比例以上量得出缝，就认这是
                           # 一条**夹注列**（交接闸据此豁免 L1c/L2，见
                           # `gates/column_gate.jiazhu_column_frac`）。
                           # bxgb 全书 931 列实测：普通列中位 0.000、p95 0.000、
                           # p99 0.048；三条真夹注列 0.44 / 0.76 / 1.00。
                           # 两个分布之间有 0.05~0.44 的空档，阈值取在空档中段。


# ── 人裁强制：这一格就是雙行小注，从中间拆开（2026-09-30）──────────────────────
# 判据（`gap_center`：缝宽≥3px、缝在墨迹跨度 30~70%、搭档格凑段）对提要末尾 2~3 行的短版本小注会
# 落空：缝只有 2px、缝偏出窗口、或搭档量不出缝凑不成段（vol02 12:7:9 / 97:9:19 / 180:8:8 等）。
# 人看图一眼就知道是小注，所以给一条**不看判据**的通道：人指认的格直接拆。
# 缝不求准——取墨迹跨度中段 35~65% 里**墨量最少的那条谷**（并列取最靠中心的一段的中点），
# 没有空谷就是笔画最少的那一列；两半墨量不够 `HALF_MIN_INK` 的半边由调用方照旧不发格子。
FORCED_BAND = (0.35, 0.65)


def forced_split_center(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> float | None:
    """人指认「这一格是雙行小注」时的缝中心 x（patch 局部坐标）；墨太少量不出就返回 None。"""
    binary = _binary(patch, ink_threshold)
    if binary.sum() < 80:
        return None
    xp = binary.sum(axis=0)
    ink = np.flatnonzero(xp > 0)
    if len(ink) < 10:
        return None
    x0, x1 = int(ink[0]), int(ink[-1])
    span = x1 - x0 + 1
    lo = x0 + int(span * FORCED_BAND[0])
    hi = x0 + int(np.ceil(span * FORCED_BAND[1]))
    seg = xp[lo:hi + 1]
    idx = np.flatnonzero(seg == seg.min()) + lo
    groups = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
    mid = (x0 + x1) / 2.0
    best = min(groups, key=lambda g: abs((g[0] + g[-1]) / 2.0 - mid))
    return float(best[0] + best[-1] + 1) / 2.0


#: `settle_forced_center` 改判据就加一（书层显式开着的书随它过期）
FORCED_SETTLE_REV = 1
FORCED_SETTLE_PULL = 2.4     # 离正中 d 倍墨宽，代价加 2.4·d²（偏到 0.15 倍＝多压 5% 墨高的墨）
FORCED_SETTLE_MOVE = 0.05    # 新旧缝差不到这么多（倍格宽）不动
FORCED_SETTLE_GAIN = 0.04    # 代价至少便宜这么多才挪
FORCED_SETTLE_GAIN_CLEAN = 0.02   # 新缝落在空缝里、原缝压着墨：便宜这么多就挪
FORCED_SETTLE_WIDER = 3           # 两条都是空缝、新缝宽出这么多倍：不更贵就挪（漢書 39:84:4:21「師」的部首缝 4 像素，字间 17 像素）


def _char_ink(binary: np.ndarray) -> np.ndarray:
    """去掉竖界行、版框横线和它的断段后的字墨（只给量中缝用）。"""
    h, w = binary.shape
    n, lab, st, _c = cv2.connectedComponentsWithStats(np.ascontiguousarray(binary.astype(np.uint8)), connectivity=8)
    keep = np.zeros(n, bool)
    for i in range(1, n):
        x, y, cw, ch, a = (int(v) for v in st[i])
        keep[i] = not (a < 12
                       or (ch >= 0.9 * h and cw < 0.16 * w)                                      # 竖界行
                       or (cw >= 0.55 * w and ch < 0.16 * h)                                     # 版框横线
                       or (ch < 0.14 * h and (y <= 1 or y + ch >= h - 1) and cw > 0.12 * w)      # 横线断段贴格边
                       or (cw < 0.06 * w and ch > 0.35 * h and (x < 0.08 * w or x + cw > 0.92 * w)))  # 界行残段
    return keep[lab]


def settle_forced_center(patch: np.ndarray, cx: float, ink_threshold: int = INK_THRESHOLD) -> float:
    """`forced_split_center` 给的缝 `cx` 再核一遍（`row_segment.jiazhu_forced_settle`，2027-01-01 三史 SCADA「夹注半格宽」）。

    那边只挑墨最少的一条线、不管离正中多远，两行小字笔锋互探时常落进左右结构字的部首缝（「師」「故」「根」被劈成两半）；
    格里带着版框横线时量得更偏。这里去掉框线再量，每条线的代价＝压着的墨高占比＋离正中远近，明显更便宜才挪，否则原样返回。"""
    m = _char_ink(_binary(patch, ink_threshold) > 0)
    w = m.shape[1]
    xs = np.flatnonzero(m.any(axis=0))
    if len(xs) < 10:
        return cx
    x0, x1 = int(xs[0]), int(xs[-1]) + 1
    span = x1 - x0
    col = m.sum(axis=0)
    ys = np.flatnonzero(m.any(axis=1))
    cost = col / float(ys[-1] - ys[0] + 1) + FORCED_SETTLE_PULL * ((np.arange(w) + 0.5 - (x0 + x1) / 2.0) / span) ** 2
    lo, hi = int(x0 + span * FORCED_BAND[0]), int(np.ceil(x0 + span * FORCED_BAND[1]))
    k = lo + int(cost[lo:hi].argmin())

    def gap(x: int) -> tuple[int, int]:      # x 所在空缝的 [左, 右)；压着墨的就是它自己，宽记 0
        a = b = x
        if col[x]:
            return x, x
        while a - 1 >= lo and col[a - 1] == 0:
            a -= 1
        while b < hi and col[b] == 0:
            b += 1
        return a, b
    a, b = gap(k)
    new = (a + b) / 2.0 if b > a else k + 0.5          # 落在空缝里取空缝正中
    i = int(min(max(cx, 0), w - 1))
    ga, gb = gap(i)
    gain = FORCED_SETTLE_GAIN
    if b > a and gb == ga:
        gain = FORCED_SETTLE_GAIN_CLEAN
    elif b - a >= FORCED_SETTLE_WIDER * (gb - ga) > 0:
        gain = 0.0
    worse = not lo <= i < hi or cost[i] - cost[k] > gain
    return new if worse and abs(new - cx) > FORCED_SETTLE_MOVE * w else cx


SPLIT_MIN_MASS = 0.20   # `split_balanced`：缝两侧各自的墨量至少占总墨这个比例


def split_balanced(patch: np.ndarray, cx: float, ink_threshold: int = INK_THRESHOLD, min_frac: float = SPLIT_MIN_MASS) -> bool:
    """在 `cx` 处拆成 a/b 两半，两侧墨量是否都不少于总墨的 `min_frac`。
    只有一侧有字（另一侧只有零星杂墨）的格拆 a/b 会多出一个空半格，或把整宽字在偏心缝处劈开；真并排两字两侧墨量都近一半。"""
    cols = _binary(patch, ink_threshold).sum(axis=0).astype(float)
    tot = cols.sum()
    if tot <= 0:
        return False
    left = cols[:int(round(cx))].sum()
    return min(left, tot - left) >= min_frac * tot


def column_frac(patches: dict[int, np.ndarray], ref_w: float | None = None,
                ink_threshold: int = INK_THRESHOLD) -> float:
    """整列判据：这一列有多大比例的非空白格**看起来是双列小字**。

    `patches` 是本列逐格的内容窗口图块（同 `gap_center` 的输入口径）。返回
    「量得出缝的格数 / 非空白格数」，全空列返回 0。

    **这是给交接闸用的列级量，不是切分判据**——切分仍由 `link_runs` 按
    连段/对齐/连通体决定，这里只回答"这一列整体上像不像夹注列"。
    单格判据会被个别左右结构字骗到（模块头有记载），但骗不出整列的高比例：
    普通正文列偶有 1~2 格命中（p99 0.048），大段夹注列则是半列以上。
    """
    nonblank = [p for p in patches.values()
                if _binary(p, ink_threshold).mean() >= 0.01]
    if not nonblank:
        return 0.0
    hit = sum(1 for p in nonblank if gap_center(p, ref_w, ink_threshold) is not None)
    return hit / len(nonblank)


def solo_notes(patches: dict[int, np.ndarray], runs: dict[int, float],
               ref_w: float | None = None,
               ink_threshold: int = INK_THRESHOLD) -> dict[int, float]:
    """單行小注：小字只占右半列、左半空着的格 → `{格号: 缝中心}`。

    `patches` 同 `gap_center` 的口径（内容窗口内、未裁紧、同一 x 原点），
    `runs` 是 `link_runs`/`adopt_run_tails` 已经认下的雙行夹注格——**这些格
    不再参与**（双行段里的半格本来就偏在一侧，重判会把 b 半抢走）。

    返回的缝中心取墨迹左缘（小注的左边界），调用方据此切出 a 半格；左半无墨，
    不发 b 格。判据与标定见模块头 `SOLO_*` 那一段。

    **与 `link_runs` 的关键差别：不要求连段。** 單行小注大量是孤立一格
    （bxgb 实测 74 格里 34 格是孤立的，「瀛」「楫」都是），MIN_RUN 那条
    保护在这里不成立——它防的是"左右结构字被缝骗过"，而这里的判据是
    "墨整块偏在右半且明显窄"，正文字不会长成这样（最近的落选差 0.06）。
    """
    out: dict[int, float] = {}
    for pos, patch in patches.items():
        if pos in runs:
            continue
        binary = _binary(patch, ink_threshold)
        total = int(binary.sum())
        if total < SOLO_MIN_INK:
            continue
        w = binary.shape[1]
        xp = binary.sum(axis=0)
        # 跨度按「墨量够厚的列」量，不取绝对最外点——见 SOLO_COL_INK_MIN。
        solid = np.flatnonzero(xp >= SOLO_COL_INK_MIN)
        if solid.size < 5:
            continue
        x0, x1 = int(solid[0]), int(solid[-1])
        if (x1 - x0 + 1) / float(ref_w or w) >= SOLO_SPAN_MAX:
            continue
        if int(binary[:, w // 2:].sum()) / total <= SOLO_RIGHT_FRAC:
            continue
        out[pos] = float(x0)
    return out


SNAP_REACH = 3             # 缝吸附看上下几格
SNAP_MIN_NB = 2            # 至少这么多格量到缝才吸


def snap_seams(runs: dict[int, float], measured: dict[int, float], tol: float) -> dict[int, float]:
    """夹注缝吸附（`row_segment.jiazhu_seam_snap`）：返回要改的 {格号: 新缝中心}，不改 `runs`。

    `runs` 里没在 `measured`（单格判据量到的缝）里的格，缝是别处补的（`forced_split_center` 取墨跨度中点、段尾跟段）；
    取它上下 `SNAP_REACH` 格里同在段中、量到缝的格的缝中位数，有 ≥`SNAP_MIN_NB` 个可比、且离得超过 `tol`（px）才改。"""
    out: dict[int, float] = {}
    for pos in sorted(runs):
        if pos in measured:
            continue
        nb = [measured[q] for q in range(pos - SNAP_REACH, pos + SNAP_REACH + 1)
              if q != pos and q in measured and q in runs]
        if len(nb) < SNAP_MIN_NB:
            continue
        med = float(np.median(nb))
        if abs(runs[pos] - med) > tol:
            out[pos] = med
    return out


RULE_ADJ_REACH = 15        # 段端邻格：在段缝 ± 这么多 px 里找竖线和空缝
RULE_LINE_H = 0.7          # 竖线：墨占格高这么多以上的列
RULE_GAP_TOL = 0.03        # 空缝：每列墨 ≤ 格高这么多算白
RULE_SIDE_INK = 150        # 两侧各至少这么多墨（px）


def rule_split_cells(runs: dict[int, float], measured: dict[int, float], patches: dict[int, np.ndarray],
                     cands: set[int], ink_threshold: int = INK_THRESHOLD) -> dict[int, float]:
    """夹注缝吸附的第二半：段端紧挨着、量不出缝的格，若段缝附近立着一道书名框竖线（墨高 ≥ `RULE_LINE_H` 格高、挨着就是空缝），
    抹掉竖线后段缝 ± `RULE_ADJ_REACH` 里有 ≥`GAP_MIN` 列的空缝、两侧墨都够，就并进段（缝＝段缝中位数）。
    康熙字典 v03 13:5:1「丁｜子」：两小字中间夹着〔〕括线的竖边，单格判据量不出缝，整格当成一个字。返回 {格号: 缝}。"""
    out: dict[int, float] = {}
    for pos in sorted(cands):
        if pos in runs or pos not in patches or not ((pos - 1) in runs or (pos + 1) in runs):
            continue
        nb = [measured[q] for q in range(pos - SNAP_REACH, pos + SNAP_REACH + 1) if q in measured and q in runs]
        if len(nb) < SNAP_MIN_NB:
            continue
        med = float(np.median(nb))
        b = _binary(patches[pos], ink_threshold).astype(bool)
        h, w = b.shape
        lo, hi = max(0, int(med) - RULE_ADJ_REACH), min(w, int(med) + RULE_ADJ_REACH + 1)
        xp = b.sum(axis=0)
        line = [x for x in range(lo, hi) if xp[x] >= RULE_LINE_H * h]
        if not line or max(line) - min(line) > 6:
            continue
        xp = xp.copy()
        xp[min(line):max(line) + 1] = 0
        white = xp[lo:hi] <= RULE_GAP_TOL * h
        best = run = 0
        for v in white:
            run = run + 1 if v else 0
            best = max(best, run)
        if best < GAP_MIN + 2 * (max(line) - min(line) + 1):
            continue
        ci = int(round(med))
        if int(b[:, :ci].sum()) < RULE_SIDE_INK or int(b[:, ci:].sum()) < RULE_SIDE_INK:
            continue
        out[pos] = med
    return out


def right_half_left_edge(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> float:
    """人裁指认的單行小注格的缝：右半里墨够厚的最左一列（口径同 `solo_notes`
    取 `x0`）。只在右半找——左半的碎墨正是判据落空的原因，不能让它把缝拉过去。
    右半找不到够厚的列就退回正中。"""
    binary = _binary(patch, ink_threshold)
    w = binary.shape[1]
    solid = np.flatnonzero(binary[:, w // 2:].sum(axis=0) >= SOLO_COL_INK_MIN)
    return float(w // 2 + (int(solid[0]) if solid.size else 0))


def half_left_edge(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> float:
    """右半单字（`jiazhu_net.adopt_half_tails` 孤格）的缝：从 `right_half_left_edge` 起
    沿连着的笔画（列间空隙 ≤3px）向左退到字左缘，避免「照」这类左缘略过中线的单字被
    `forced_split_center` 从字中劈开；左半隔着空缝的碎墨不会被收进来。"""
    cx = right_half_left_edge(patch, ink_threshold)
    x0 = tail_left_edge(patch, cx, ink_threshold, strip_rules=True, max_gap=3, min_ink=40)
    return float(x0) if x0 is not None else cx


def link_runs(entries: list[tuple[int, tuple[float, float] | None]],
              cc_min: float = CC_MIN) -> dict[int, float]:
    """列上下文：连续、缝对齐的夹注格 → `{格号: 缝中心}`。

    `entries` 是本列每一格的 `(格号, gap_center()结果|None)`，格号必须同序
    可比（相邻格号差 1 表示物理相邻）。

    两条保护逐条来自实测：
    - **桥接**：段里个别行单侧墨太少（vol02/5「一／辨」），单格判据因均衡
      不足落空、把连段拦腰截断。两侧紧邻格都有**实测**且对齐的缝中心时，
      中间这格按邻格均值补上（一次只桥 1 格、邻居必须实测，防自我扩散）。
    - **噪点段否决**：纸面碎点列（vol01/3 col2）span/缝/均衡全能骗过、还能
      连成 7 格长段。唯一分得开的是连通体结构，按**段中位** strength <
      `CC_MIN` 整段否决（单格不卡，薄字由段里其他字撑住中位数）。

    `cc_min`：噪点段否决门槛，缺省 `CC_MIN`（殿本小字标定）；书级 `row_segment.jiazhu_cc_min` 改（2026-11-18 A22 U3：
    脉经刻本小字笔画细，单字最大连通体 200–600px，取 200；原先书仓整段抄 `link_runs` 只为换这个数）。
    """
    ents = sorted(entries)
    measured = {i: c for i, c in ents if c is not None}
    cmap: dict[int, float] = {i: c[0] for i, c in measured.items()}
    smap: dict[int, float] = {i: c[1] for i, c in measured.items()}
    for i, c in ents:
        if c is not None:
            continue
        a, b = measured.get(i - 1), measured.get(i + 1)
        if a is not None and b is not None and abs(a[0] - b[0]) <= ALIGN:
            cmap[i] = (a[0] + b[0]) / 2
    out: dict[int, float] = {}

    def _commit(run: list[int]) -> None:
        if len(run) < MIN_RUN:
            return
        strengths = sorted(smap[j] for j in run if j in smap)
        if not strengths or strengths[len(strengths) // 2] < cc_min:
            return
        out.update({j: cmap[j] for j in run})

    run: list[int] = []
    prev_i = None
    for i in sorted(cmap):
        align = ALIGN if len(run) >= 2 else ALIGN_PAIR
        ok = (prev_i is not None and i == prev_i + 1
              and abs(cmap[i] - cmap[prev_i]) <= align)
        if ok:
            run.append(i)
        else:
            _commit(run)
            run = [i]
        prev_i = i
    _commit(run)
    return out


def _straddles_seam(patch: np.ndarray, cx: int, ink_threshold: int = INK_THRESHOLD) -> bool:
    """单格判据：这一格是不是被缝位骗过的整宽字（型 1）。

    判据：缝 ±2px 内若有连通体贯穿（左右都有该连通体的像素），且这个连通
    体的面积占本格总墨量 ≥ `TAIL_SUSPECT_STRADDLE_FRAC`——一个字被劈成两
    半时，两半本是同一路笔画，贯穿缝位的连通体会占掉这个字的大部分墨；
    两个独立夹注小字即便笔画粗到不小心碰缝，各自的连通体仍以本字为主，
    跨缝那一小段占比低。
    """
    h, w = patch.shape[:2]
    if cx <= 0 or cx >= w:
        return False
    binary = _binary(patch, ink_threshold)
    total_ink = int(binary.sum())
    if total_ink == 0:
        return False
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    straddle_area = 0
    for lbl in range(1, n):
        xs = np.flatnonzero((labels == lbl).any(axis=0))
        if xs.size == 0:
            continue
        if xs.min() <= cx - 2 and xs.max() >= cx + 2:
            straddle_area = max(straddle_area, int(stats[lbl, 4]))
    return straddle_area / total_ink >= TAIL_SUSPECT_STRADDLE_FRAC


def suspect_full_width_cells(runs: dict[int, float], patches: dict[int, np.ndarray],
                             ink_threshold: int = INK_THRESHOLD) -> set[int]:
    """段内疑似标记：段里**可能**被缝位骗过的整宽正文字格号集合。
    **只标记，不裁剪**——见模块头「2026-09-10 用生产数据核实」那段记录：
    最初只用几何判据自动裁剪时，18 处命中里 16 处是假阳性（真夹注小字
    笔画粗、缝窄，与整宽字骗过缝检测的墨量特征重叠），裁段的代价（把真
    夹注小字错判成正文丢弃）比漏检贵得多，所以这道闸不改 `runs`，只把
    可疑格标出来送人工审查。

    `link_runs` 只看缝中心是否对齐、段的连通体中位数是否够——不看**每一
    格本身像不像夹注**。整宽字（子/此/府……）若恰好在缝位附近有竖笔，
    `gap_center` 量得出一条「缝」，缝对齐、连通体也够，就被收进段——见证
    过的案例横跨段中间（`vol02:57:4:20`「子」，段尾另有一格「能」）和段尾
    （`vol02:100:4:17`「此」、`vol02:97:9:21`「府」），**不能只查段尾**。

    每格独立跑 `_straddles_seam`，2026-09-10 全书 417 个夹注格实测 3 处
    命中、0 假阳性（`vol02:57:4:21`「能」这类真阳性未测到——字形结构本身
    分左右两半时缝可能不落在贯穿笔画上，漏检留给人工审查兜底，宁可漏不
    可错杀，仍是启发式，不保证测开所有案例）。
    """
    return {i for i, cx in runs.items()
            if (patch := patches.get(i)) is not None
            and _straddles_seam(patch, int(round(cx)), ink_threshold)}


RULE_MAX_THICK = 0.04   # `strip_edge_rules`：框线行最厚占格高的比例（框线 4–8px，字的粗横画 ≥10px）


def strip_edge_rules(binary: np.ndarray) -> np.ndarray:
    """去掉格上下各 20% 里横贯大半墨宽的框线行（连同上下各 2 行）；返回副本。列末下版框线常断成几截、略斜，
    会把中缝盖住（全唐文 115:112:9「永｜歛」、115:5:1「賀｜桓」末行并排两字量不出缝）。口径同书级 `has_mid_gap`。"""
    b = binary.copy()
    xs = np.flatnonzero(b.sum(axis=0) > 0)
    if xs.size < 10:
        return b
    span = int(xs[-1]) - int(xs[0]) + 1
    k = max(9, int(0.08 * span))
    horiz = cv2.morphologyEx(b, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1)))
    h = b.shape[0]
    rows = np.flatnonzero(horiz.sum(axis=1) >= 0.5 * span)
    rows = rows[(rows < 0.2 * h) | (rows >= 0.8 * h)]
    if rows.size == 0:
        return b
    # 只去薄的：连续的长横行厚度 ≤ `RULE_MAX_THICK`×格高才是框线；更厚的是字的粗横画（工、土、之的横）
    groups = np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1)
    for g in groups:
        if g.size <= max(6, RULE_MAX_THICK * h):
            for y in g:
                b[max(0, y - 2):y + 3] = 0
    return b


def adopt_run_tails(runs: dict[int, float], patches: dict[int, np.ndarray],
                    eligible: set[int] | None = None,
                    ink_threshold: int = INK_THRESHOLD,
                    strip_rules: bool = False
                    ) -> tuple[dict[int, float], set[int]]:
    """段端收编：夹注段**下一格**是不是这段的末行。

    返回 `(补齐后的 runs, 只发 a 半的格号集合)`；输入的 `runs` 不被修改。
    `patches` 是每格内容窗口内的格框图块（同一 x 原点），`eligible` 限制
    哪些格可以被收编（调用方一般传"非空白格"）。

    单格判据**永远量不出末行**：奇数字的末行只有右半一个字（跨度只有半列，
    过不了 `SPAN_T`）；偶数字的末行两个小字合起来也常不够跨度。桥接也救不了
    段端——只有一侧邻格。收编改拿**邻格的缝中心**当尺子分两型：

    - **漏拆行**：缝两侧各有实墨、b 侧有真笔画级连通体、缝带内几乎无墨、
      两半各自够窄 → 正常拆 a/b；
    - **单字尾**：墨 ≥`TAIL_A_FRAC` 落在缝右（a 侧）、a 侧够窄、b 侧只有
      碎渣 → 只发 a 半。

    全尺寸正文窄字（大/督/撫）居中、缝带上有墨，两条都过不了。
    """
    runs = dict(runs)
    tail_a: set[int] = set()
    if not runs:
        return runs, tail_a
    # 收编成「漏拆行」的格本身又是段端，接着看它的下一格（2026-09-29，overview#266：vol03 p69c5
    # 「山東巡撫／採進本」四行，第三行「巡本」量不出缝被收编成行，末行單字「撫」原先不再看、
    # 当正文大字切）。收成單字尾的格不接着收——單字尾就是段的最后一行。
    ends = [i for i in sorted(runs) if i + 1 not in runs]
    while ends:
        e = ends.pop(0)
        t = e + 1
        if t in runs or t not in patches:
            continue
        if eligible is not None and t not in eligible:
            continue
        pre_t = patches[t]
        cx = int(round(runs[e]))
        if cx <= 0 or cx >= pre_t.shape[1]:
            continue
        bin_t = _binary(pre_t, ink_threshold)
        if strip_rules:
            bin_t = strip_edge_rules(bin_t)
        ys_t, xs_t = np.nonzero(bin_t)
        if xs_t.size < TAIL_MIN_INK:
            continue
        frac_a = float((xs_t >= cx).mean())
        in_band = int(((xs_t >= cx - TAIL_GAP_BAND)
                       & (xs_t <= cx + TAIL_GAP_BAND)).sum())
        a_xs = xs_t[xs_t >= cx]
        b_xs = xs_t[xs_t < cx]
        w_full = pre_t.shape[1]
        a_narrow = bool(a_xs.size) and (
            a_xs.max() - a_xs.min() + 1 <= MASS_W * w_full)
        b_cc = 0
        if b_xs.size:
            nb, _lb, stb, _cb = cv2.connectedComponentsWithStats(
                np.ascontiguousarray(bin_t[:, :max(1, cx)]), 8)
            if nb > 1:
                b_cc = int(stb[1:, 4].max())
        row_ok = (a_xs.size >= TAIL_MIN_INK
                  and b_xs.size >= TAIL_MIN_INK
                  and b_cc >= ROW_B_CC
                  and in_band <= TAIL_GAP_FRAC * xs_t.size
                  and a_narrow
                  and b_xs.max() - b_xs.min() + 1 <= MASS_W * w_full)
        if row_ok:
            runs[t] = float(runs[e])
            ends.append(t)
        elif frac_a >= TAIL_A_FRAC and a_narrow and b_cc < ROW_B_CC:
            runs[t] = float(runs[e])
            tail_a.add(t)
    return runs, tail_a


# ── 左右结构大字被当成并排两小字（`row_segment.jiazhu_pair_check`，2026-11-30 CV2，脉经第 2 册）──
# 左右结构的正文大字（鹹、指、刺、脉＝月＋永）中缝干净，`gap_center` 量得出缝、`link_runs`／段端收编把它收进雙行小注段，
# 一个大字被劈成 a/b 两个半字。并排两小字和左右结构大字的分别：小字两半各是一个**独立的字**，上下有字距白带或不满格高；
# 大字的两半是同一个字的偏旁，各自从格顶通到格底、中段没有横向白带。只看格图块分不开的（小字「脉｜明」左窄、
# 每半上下两字粘连）由调用方再按段上下文挑（见 `whole_char_cells`）。书级开关，缺省关。
PAIR_FULL_H = 0.92     # 两半自家墨高都≥格高这么多＝整字（鹹、指、刺）
PAIR_TALL_H = 0.82     # 两半都≥这么多、且左半窄（缝在墨宽 PAIR_NARROW_L 以左）＝窄偏旁整字（脉＝月＋永）
PAIR_NARROW_L = 0.38
PAIR_BAND = 0.05       # 半内中段（格高 20%–80%）横向白带≥格高这么多＝上下两个小字
PAIR_EDGE_CC_H = 0.25  # 碰格顶／格底、高不到格高这么多的连通块＝邻格探进来的笔画，不算
PAIR_SEAM_LO, PAIR_SEAM_HI = 0.30, 0.70
PAIR_WIDE_SEAM = (0.38, 0.62)
PAIR_WIDE_SEAM_LO = 0.28   # 两半都通高时缝的下限
PAIR_WIDE_FULL_H = 0.80
PAIR_WIDE_BAND = 0.05   # `wide_aspect`：扁格的缝要在墨宽这个区间里才不当整字


def _own_rows(b: np.ndarray, h: int) -> np.ndarray:
    n, lab, st, _ = cv2.connectedComponentsWithStats(b.astype(np.uint8), connectivity=8)
    keep = np.zeros(n, bool)
    for i in range(1, n):
        y, hh = st[i, cv2.CC_STAT_TOP], st[i, cv2.CC_STAT_HEIGHT]
        if st[i, cv2.CC_STAT_AREA] < 4:
            continue
        if (y == 0 or y + hh >= h) and hh < PAIR_EDGE_CC_H * h:
            continue
        keep[i] = True
    return np.flatnonzero(keep[lab].any(1))


def pair_geometry(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> dict | None:
    """格图块按墨最少的竖线分两半，量两半各自的「自家墨」高（÷格高）、中段最宽横白带（÷格高）、缝在墨宽里的位置。
    量不出（太矮、没墨、有一半没自家墨）返回 None。"""
    b = patch < ink_threshold
    h, w = b.shape
    xp = b.sum(0)
    ink = np.flatnonzero(xp > 1)
    if h < 10 or ink.size < 5:
        return None
    L, R = int(ink[0]), int(ink[-1])
    lo, hi = L + int(PAIR_SEAM_LO * (R - L)), L + int(PAIR_SEAM_HI * (R - L)) + 1
    s = lo + int(np.argmin(xp[lo:hi]))
    hs, bands = [], []
    for half in (b[:, :max(1, s - 2)], b[:, s + 2:]):
        r = _own_rows(half, h)
        if r.size == 0:
            return None
        mid = r[(r >= 0.2 * h) & (r <= 0.8 * h)]
        rr = np.concatenate([[max(r[0], int(0.2 * h))], mid, [min(r[-1], int(0.8 * h))]])
        bands.append(float(max(0, np.diff(rr).max() - 1)) / h)
        hs.append(float(r[-1] - r[0]) / h)
    return {"h_min": min(hs), "band_max": max(bands), "seam": (s - L) / max(1, R - L)}


def _ink_aspect(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> float:
    """墨框宽÷墨框高（≥2px 的行列才算，滤掉散点）；没墨返回 0。不去框线（去框线会把「往」「土」这类带长横的整字量扁，
    2026-12-10 090 册回归抽样踩过）；列末斜框线压着的末行宽高比因此偏低，阈值取 1.4 留余量。"""
    b = strip_edge_rules((patch < ink_threshold).astype(np.uint8))     # 去薄的横贯框线（上下 20% 内、厚 ≤0.04 格高）
    xs = np.flatnonzero(b.sum(0) >= 2)
    ys = np.flatnonzero(b.sum(1) >= 2)
    if xs.size < 5 or ys.size < 5:
        return 0.0
    return float(xs[-1] - xs[0] + 1) / float(ys[-1] - ys[0] + 1)


PAIR_WIDE_H = 0.60      # 并排两小字墨高占格高 ≥0.8，「二」之类扁字只占 0.3–0.5
PAIR_WIDE_FILL = 0.80   # 并排两小字几乎占满格宽（实测 0.87–1.0）；单个扁字（冥、八、之、昭）只占 0.45–0.75


def _ink_wfrac(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> float:
    """格高 20%–80% 中段的墨框宽÷格图块宽（≥2px 的列才算）；没墨返回 0。"""
    h = patch.shape[0]
    mid = strip_edge_rules((patch < ink_threshold).astype(np.uint8))[int(0.2 * h):int(np.ceil(0.8 * h))]   # 只看中段：上下的框线不算宽
    xs = np.flatnonzero(mid.sum(0) >= 2)
    return float(xs[-1] - xs[0] + 1) / patch.shape[1] if xs.size >= 5 else 0.0


def wide_pair_like(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD, aspect: float = 1.4,
                   min_h: float = PAIR_WIDE_H, min_fill: float = PAIR_WIDE_FILL,
                   max_waist: float | None = None) -> bool:
    """扁（墨框宽高比 ≥ `aspect`）且几乎占满格宽（≥ `min_fill`，缺省 `PAIR_WIDE_FILL`）：并排两个小字的形状。
    `min_h`/`min_fill` 缺省是整格并排两小字的口径；列尾那一格的小字对（汉书「劉｜○」）墨高、墨宽都不到满格，
    调用方放宽这两项和 `max_waist`（中缝仍要白，缺省 `PAIR_WIDE_WAIST`）。"""
    ys = np.flatnonzero(strip_edge_rules((patch < ink_threshold).astype(np.uint8)).sum(1) >= 2)
    if ys.size < 5 or (ys[-1] - ys[0] + 1) < min_h * patch.shape[0]:      # 「一」「二」「三」扁而矮，不是并排两字
        return False
    if not (_ink_aspect(patch, ink_threshold) >= aspect and _ink_wfrac(patch, ink_threshold) >= min_fill):
        return False
    return _waist_ratio(patch, ink_threshold) <= (PAIR_WIDE_WAIST if max_waist is None else max_waist)


PAIR_END_ASPECT = 1.2   # 列尾格小字对（汉书「劉｜○」）：墨框宽高比（比整格并排的 `jiazhu_pair_wide_aspect` 松：小字对不占满格、常带下版框残墨）
PAIR_END_WAIST = 0.03   # 同上，中缝白度（实测 0–0.026；相连单字「洛」0.037）
PAIR_WIDE_WAIST = 0.02   # 并排两字中缝要几乎是白的：中段（墨宽 28–72%）最细处墨÷墨高 ≤ 此值。笔画相连的单字「洛」0.037（115:62:7，QTW 12-10 抽看），
                         # 真并排 355 个并格里除相连的「水歛」0.033 外都 ≤0.010


def _waist_ratio(patch: np.ndarray, ink_threshold: int) -> float:
    b = strip_edge_rules((patch < ink_threshold).astype(np.uint8))
    xs = np.flatnonzero(b.sum(axis=0) >= 2)
    ys = np.flatnonzero(b.sum(axis=1) >= 2)
    if xs.size < 10 or ys.size < 10:
        return 1.0
    x0, x1 = int(xs[0]), int(xs[-1])
    span = x1 - x0 + 1
    ih = int(ys[-1]) - int(ys[0]) + 1
    h = b.shape[0]
    xp = b[int(0.12 * h):int(np.ceil(0.88 * h))].sum(axis=0).astype(float)
    sm = np.convolve(xp, np.ones(5) / 5.0, mode="same")
    lo, hi = x0 + int(span * 0.28), x0 + int(np.ceil(span * 0.72))
    return float(sm[lo:hi + 1].min()) / max(ih, 1)


def _ink_left(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> float:
    """墨框左缘÷格图块宽（≥2px 的列才算）；没墨返回 1（当作最靠右）。"""
    xs = np.flatnonzero((patch < ink_threshold).sum(0) >= 2)
    return float(xs[0]) / patch.shape[1] if xs.size >= 5 else 1.0


LEFT_LINE_MAX_RIGHT = 0.6   # 左行单行小注：墨右缘不过格宽这个比例（整宽字、并排两小字都远过它）


def left_line_only(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> bool:
    """墨全在格的左侧（右缘 ≤ `LEFT_LINE_MAX_RIGHT`×格宽）：左行单行小注的一格，不是整宽字。"""
    xs = np.flatnonzero((patch < ink_threshold).sum(0) >= 2)
    return bool(xs.size >= 5 and (xs[-1] + 1) / patch.shape[1] <= LEFT_LINE_MAX_RIGHT)


def pair_is_whole_char(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD, wide_aspect: float = 0.0) -> bool:
    """这一格的「两半」是不是一个左右结构的整字（True＝整字，不该拆）。
    `wide_aspect`>0：墨框宽高比不小于它的不是整字（左右结构整字近方，宽高比 ≤1.33；全唐文「字｜闕」「一｜其」
    两个小字并排，墨框宽高比 1.5–2.5，两半各自通格高，几何上像整字，069:20:1:6）。"""
    g = pair_geometry(patch, ink_threshold)
    if g is None or g["band_max"] >= PAIR_BAND:
        return False
    # 扁且缝居中（墨宽 0.38–0.62）才是并排两字；缝偏左的是「往」「佳」这类左窄右宽的扁整字（090 册回归抽样踩过）
    # 两半都通格高（h_min ≥0.80）、中段无横白带（band_max ≤0.05）的，缝可以偏到 0.28（「謝｜叔」左字宽，缝 0.31–0.36，115 册）
    if wide_aspect > 0 and (PAIR_WIDE_SEAM[0] <= g["seam"] <= PAIR_WIDE_SEAM[1]
                            or (g["h_min"] >= PAIR_WIDE_FULL_H and g["band_max"] <= PAIR_WIDE_BAND
                                and PAIR_WIDE_SEAM_LO <= g["seam"] <= PAIR_WIDE_SEAM[1])) \
            and wide_pair_like(patch, ink_threshold, wide_aspect):
        return False
    if g["h_min"] >= PAIR_FULL_H:
        return True
    return g["h_min"] >= PAIR_TALL_H and g["seam"] <= PAIR_NARROW_L


PAIR_SW_MIN = 0.81     # 候选格笔画宽÷本列正文大字笔画宽中位 低于这么多＝小字（脉经第 2 册：小字「脉｜明」0.58、「別｜撰」0.49、
                       # 每半上下两字粘连 0.57–0.79；大字 0.83–1.14）
PAIR_SW_MIN_N = 3      # 本列可比的正文大字格少于这么多就不摘（量不准宁可不动）
PAIR_SW_MIN_INK = 300  # 拿来比的正文格总墨下限（px），滤掉碎点、小「一」


def stroke_width(patch: np.ndarray, ink_threshold: int = INK_THRESHOLD) -> float | None:
    """笔画平均宽（px）≈ 2×墨面积÷轮廓周长（细长笔画周长≈两倍笔画长）。墨太少返回 None。"""
    b = (patch < ink_threshold).astype(np.uint8)
    a = int(b.sum())
    if a < 50:
        return None
    cs, _ = cv2.findContours(b, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    per = sum(cv2.arcLength(c, True) for c in cs)
    return 2.0 * a / max(per, 1.0)


THIN_STROKE = 0.055   # 笔画宽÷格高：康熙 05 册小字 99% ≤0.047，字头大字 95% ≥0.044、中位 0.075


def thin_pair_seam(patch: np.ndarray, period: float, ink_threshold: int = INK_THRESHOLD) -> float | None:
    """字典类（字头大字占两格）里没量出缝的整宽格：形状是并排两小字（`wide_pair_like`）、笔画又细 → 返回缝中心，否则 None。

    这类书里占一格高的整宽字只有居中的单行小字（古文），宽度不到半列；几乎占满列宽的细笔格只能是两个小字
    （康熙 05 册 74:7:1「江｜曰」、117:5:24「玉｜之」：字外的书名框线让单格判据量不出缝）。"""
    if period <= 0 or not wide_pair_like(patch, ink_threshold):
        return None
    w = stroke_width(patch, ink_threshold)
    if w is None or w > THIN_STROKE * period:
        return None
    cx = forced_split_center(patch, ink_threshold)
    return cx if cx is not None and split_balanced(patch, cx, ink_threshold) else None


def whole_char_cells(runs: dict[int, float], tail_a: set[int], patches: dict[int, np.ndarray],
                     ink_threshold: int = INK_THRESHOLD, body: set[int] | None = None,
                     wide_aspect: float = 0.0) -> set[int]:
    """段里判成左右结构整字的格号（段尾收编的右半单字不查）。

    两道：①格图块几何（`pair_is_whole_char`：两半都通格高、中段无横白带）；②段上下文——笔画宽要接近本列正文大字
    （`body`＝本列不在段里的有字格）。小字刻得细，「脉｜明」左窄、每半上下两字粘连的小字格几何上像整字，笔画宽只有大字的
    0.49–0.79（大字 0.83 起）。本列可比的正文格不到 `PAIR_SW_MIN_N` 格时不摘。"""
    cand = [p for p in runs if p not in tail_a and p in patches and pair_is_whole_char(patches[p], ink_threshold, wide_aspect)]
    if not cand:
        return set()
    ref = []
    for q in (body or ()):
        pt = patches.get(q)
        if q in runs or pt is None or int((pt < ink_threshold).sum()) < PAIR_SW_MIN_INK:
            continue
        w = stroke_width(pt, ink_threshold)
        if w is not None:
            ref.append(w)
    if len(ref) < PAIR_SW_MIN_N:
        return set()
    big = float(np.median(ref))
    out = set()
    for p in cand:
        w = stroke_width(patches[p], ink_threshold)
        if w is not None and w >= PAIR_SW_MIN * big:
            out.add(p)
    return out


# ── 雙行小注密排分行（2026-12-03，CV2；脉经册 1 p13 c5／c8／c11、p15 c5）──────────────────────
# 多数雙行小注小字与大字同距：一段每行字数＝段占的大字格数。少数密排小注小字只有大字格距的 0.5–0.9，
# 一段每行字数多于大字格数，照大字格数切必然并字、劈字。`row_segment.jiazhu_dense_rows` 开了才走。
#
# 先判「与大字同距」再谈另切（原脉经书仓钩子 `row_split` 只在另切的字数里挑，自相关一失手就没有
# 「照旧」这个选项：册 1 人核过的 8 列错 7 列，p18 c12、p54 c6、p12 c12 都是正常小注被多切）：
#
# 1. 同距：这一行按大字格数自由切（`seg/seam.fit_row_cuts`，不带锚），切线不压墨、各格高都在均高
#    ±`DENSE_NORMAL_H` 以内——刻本格网很规整，正常小注行 130 行里 126 行满足，密排行（大字格数 ≥2）一行都不满足。
# 2. 不同距的行才在密排字距 `DENSE_PITCH`（大字格距的倍数）对应的字数里挑代价最小的：
#    代价 = `DENSE_INK_W`·Σ切线处墨占比 + Σ(格高/均高 − 1)²；比照大字格数切的代价低才算这一行「密排」。
# 3. 一段两行一起定：只要有一行密排，另一行也按密排切，字数取那一行的 ±1 里代价最小的
#    （另一行常因「一曰」这类扁字并进邻字而看着同距；行尾空着的那截切成空格，不发格）。
# 两行都同距，或只占 1 个大字格（看不出字距）→ None，照旧。
# 量都按格距、格高的比例记，不写像素。
DENSE_NORMAL_H = 0.12          # 各格高离均高不超过这么多＝同距
DENSE_NORMAL_INK = 0.01        # 切线处墨占比之和不超过这么多＝切线不压墨
DENSE_PITCH = (0.5, 0.9)       # 密排小字字距（大字格距的倍数）
DENSE_INK_W = 5.0              # 切线压墨的罚分权重
DENSE_MIN_GRID = 2             # 段至少占这么多个大字格


def _dense_fit(rows: np.ndarray, t: int, b: int, k: int) -> dict | None:
    from ...seg.seam import fit_row_cuts
    cuts = fit_row_cuts(rows, t, b, k)
    if cuts is None:
        return None
    hs = np.diff(cuts) / ((b - t) / k)
    ink = float(sum(rows[int(round(y))] for y in cuts[1:-1]))
    return {"cuts": [float(y) for y in cuts], "ink": ink, "lo": float(hs.min()), "hi": float(hs.max()),
            "cost": DENSE_INK_W * ink + float(((hs - 1.0) ** 2).sum())}


def dense_rows(inks: dict[str, np.ndarray], top: float, bot: float, n_grid: int,
               period: float) -> dict[str, list[float]] | None:
    """一段雙行小注两行（`inks`＝{"a": 右行布尔墨图, "b": 左行}，整列高）是不是密排；是就返回 {行: 切线}
    （含段两端，升序），不是返回 None（照大字格数切）。没墨的行不在返回里。"""
    t, b = int(round(top)), int(round(bot))
    L = b - t
    if n_grid < DENSE_MIN_GRID or period <= 0 or L < n_grid * 2:
        return None
    ks = [k for k in range(n_grid + 1, int(L / (DENSE_PITCH[0] * period)) + 1) if L / k <= DENSE_PITCH[1] * period]
    if not ks:
        return None
    rows_of: dict[str, np.ndarray] = {}
    vote: dict[str, dict] = {}
    for sub, ink in inks.items():
        if ink.shape[1] < 1 or not ink[t:b].any():
            continue
        rows = ink.sum(axis=1) / float(ink.shape[1])
        rows_of[sub] = rows
        f0 = _dense_fit(rows, t, b, n_grid)
        if f0 is None or (f0["ink"] <= DENSE_NORMAL_INK and f0["lo"] >= 1 - DENSE_NORMAL_H
                          and f0["hi"] <= 1 + DENSE_NORMAL_H):
            continue
        fits = [(k, f) for k in ks if (f := _dense_fit(rows, t, b, k)) is not None]
        if not fits:
            continue
        k_best, f_best = min(fits, key=lambda kf: kf[1]["cost"])
        if f_best["cost"] < f0["cost"]:
            vote[sub] = {"k": k_best, "cuts": f_best["cuts"]}
    if not vote:
        return None
    out: dict[str, list[float]] = {}
    k_ref = next(iter(vote.values()))["k"]
    for sub, rows in rows_of.items():
        if sub in vote:
            out[sub] = vote[sub]["cuts"]
            continue
        fits = [f for k in ks if abs(k - k_ref) <= 1 and (f := _dense_fit(rows, t, b, k)) is not None]
        if fits:
            out[sub] = min(fits, key=lambda f: f["cost"])["cuts"]
    return out or None


def fit_note_counts(inks: dict[str, np.ndarray], top: float, bot: float,
                    k_a: int, k_b: int) -> dict[str, list[float]] | None:
    """按参校本给出的精确字数 `(k_a, k_b)` 切一段雙行小注的左右两行。

    复用 `_dense_fit`（即 `seg/seam.fit_row_cuts`）：
    - 字数为 0 的一侧直接跳过，不发空半格；
    - 字数为 1 的一侧直接返回 `[float(t), float(b)]`；
    - 某侧无图、无墨或段高不足 `2 * k` 时跳过该侧。
    返回 `{行: 切线}`（含段两端，升序），两侧都没切出时返回 None。
    """
    t, b = int(round(top)), int(round(bot))
    if t < 0 or t >= b or k_a < 0 or k_b < 0 or k_a + k_b <= 0:
        return None
    out: dict[str, list[float]] = {}
    for sub, k in (("a", k_a), ("b", k_b)):
        if k == 0 or sub not in inks:
            continue
        ink = inks[sub]
        if ink.ndim != 2 or ink.shape[1] < 1 or b > ink.shape[0] or b - t < 2 * k or not ink[t:b].any():
            continue
        if k == 1:
            out[sub] = [float(t), float(b)]
            continue
        rows = ink.sum(axis=1) / float(ink.shape[1])
        fit = _dense_fit(rows, t, b, k)
        if fit is not None and len(fit["cuts"]) == k + 1:
            out[sub] = [float(y) for y in fit["cuts"]]
    return out or None


# ---- 嵌套小注并格（2026-12-04，CV2，脉经第 2 册；`row_segment.nested_note_split`；原独立模块 nested_note，并进本模块免得加 code_dep）----
# 嵌套小注并格（2026-12-04，CV2，脉经第 2 册）：一个整宽 char 格里装了 ≥3 个半尺寸小字，基线没拆。
# 
# 两种长相（同一族）：
# - 2×2：右列「一／本」、左列「玄／不」（脉经 2 册 69:5 第 13 格）；
# - 1×2：左列一个小字（占大半格高）、右列两个小字上下叠（「一／作」，段尾「一作某」，74:10、75:3），或左右互换。
# 
# 判据（`find`，只看一格的墨图，阈值一律按格高／格宽的百分比）：
# 1. 格中段（33%–67% 宽）有一条竖向白缝（每列墨 ≤ `V_TOL`×格高，宽 ≥ `V_GAP`×格宽）；
# 2. 缝两侧各按行投影切成被横向白带（≥ `R_GAP`×格高）隔开的块，每侧 1–2 块，全格共 3–4 块；
# 3. 每块高度 ≤ `H_MAX`×格高（半尺寸小字；整字偏旁几乎总有一块通高）。
# 
# 只靠几何会把「病、六、二、一」之类整字误认（左右结构的整字、扁的字，全册 46 格）。调用方再用格类型分类器
# `jiazhu_net` 的「大字」概率把关：真嵌套格是 0.16／0.36／0.87，所有整字误报都 ≥ 0.97（`P_BIG_MAX` 取 0.95），故本功能要求 `jiazhu_net` 开着。
# 
# 发格复用 `row_boundaries` 的 `split_groups`（row_split 同一机制）：一格拆成 jiazhu_a（右）／jiazhu_b（左）半格，每侧各自的行界，
# 格数 +1（2×2 与 1×2 都是两行），后面格号顺延。切线取两块之间白带里最靠近格中点的位置（每个小字占半格），留 `CUT_MARGIN`×格高（1%）。

NN_V_TOL = 0.035        # 竖缝：每列墨 ≤ 此比例×格高 算白（缝里常有「一」横画探进来，2% 会漏 75:3）
NN_V_GAP = 0.015        # 竖缝最小宽度（×格宽）
NN_R_TOL = 0.012        # 行投影：每行墨 ≤ 此比例×半格宽 算白
NN_R_GAP = 0.06         # 块间横向白带最小高度（×格高）
NN_H_MAX = 0.74         # 每块最大高度（×格高）
NN_CUT_MARGIN = 0.01    # 切线离下一块墨的余量（×格高）
NN_P_BIG_MAX = 0.95     # 调用方用：分类器判「大字」概率高于此不收
NN_MIN_INK = 400        # 整格墨点数下限（排除空格）


def _nn_longest_run(mask: np.ndarray, lo: int, hi: int):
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


def _nn_pieces(rp: np.ndarray, tol: int, gmin: int) -> list[tuple[int, int]]:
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


def nested_find(ink: np.ndarray):
    """一格墨图（bool，高×宽）→ `(cx, cuts_a, cuts_b)` 或 None。cx 是竖缝中心（格内 x），cuts_a／cuts_b 是右列／左列的行界
    （格内 y，含 0 与格高；一块＝`[0, h]`，两块＝`[0, 切线, h]`）。"""
    h, w = ink.shape
    if h < 8 or w < 8 or int(ink.sum()) < NN_MIN_INK:
        return None
    cp = ink.sum(axis=0)
    g = _nn_longest_run(cp <= max(1, int(round(NN_V_TOL * h))), int(0.33 * w), int(0.67 * w))
    if g is None or g[1] - g[0] < max(2, NN_V_GAP * w):
        return None
    cx = (g[0] + g[1]) // 2
    tol_r = max(1, int(round(NN_R_TOL * w)))
    gmin = max(2, int(NN_R_GAP * h))
    sides = {"b": _nn_pieces(ink[:, :cx].sum(axis=1), tol_r, gmin), "a": _nn_pieces(ink[:, cx:].sum(axis=1), tol_r, gmin)}
    na, nb = len(sides["a"]), len(sides["b"])
    if not na or not nb or not (3 <= na + nb <= 4) or max(na, nb) > 2:
        return None
    if any(b - t > NN_H_MAX * h for ps in sides.values() for t, b in ps):
        return None
    cuts = {}
    for sub, ps in sides.items():
        if len(ps) == 1:
            cuts[sub] = [0.0, float(h)]
        else:
            lo, hi = ps[0][1], ps[1][0]
            c = min(max(h / 2.0, lo), hi - NN_CUT_MARGIN * h)
            cuts[sub] = [0.0, float(max(c, lo)), float(h)]
    return cx, cuts["a"], cuts["b"]


def seam_prior_snap(runs: dict[int, float], tail_a: set[int], patches: dict[int, np.ndarray],
                    ref_w: float, tol: float, ink_threshold: int = INK_THRESHOLD,
                    max_ink_frac: float = 0.12, min_cur: float = 0.08, gain: float = 0.6) -> dict[int, float]:
    """缝的列先验（`row_segment.jiazhu_seam_prior`，缺省关；2026-12-22 CV2，三史 JZN 清单）：同一列夹注的缝应落在差不多的位置。
    某格的缝离本列其余格的缝中位数超过 `tol`×列距、而中位缝附近（±`tol`/2）有一条更干净的缝（墨行占比 ≤ `max_ink_frac`、不到原缝的 `gain` 倍，且原缝本身墨行占比 ≥ `min_cur`〔原缝是干净的就不动：窄字﹣宽字并排的正常宽比〕，
    两侧墨量不失衡）时，把这格的缝挪过去。典型错：缝落在左右结构字的部首缝里（「於」「應」），字被劈成一宽一窄两格（a/b 宽比 ≈0.4）。
    只改 `runs` 里 a/b 都发的格（`tail_a` 不动）；本列不足 4 格有缝时不动。返回新的 `{格号: 缝中心}`，没改的格原样。"""
    cand = [p for p in runs if p not in tail_a and p in patches]
    if len(cand) < 4 or tol <= 0 or not ref_w:
        return runs
    xm = float(np.median([runs[p] for p in cand]))
    out = dict(runs)
    for pos in cand:
        cx = runs[pos]
        if abs(cx - xm) <= tol * ref_w:
            continue
        b = _binary(patches[pos], ink_threshold)
        h, w = b.shape
        if h < 10:
            continue
        lo = max(1, int(round(xm - tol * ref_w / 2)))
        hi = min(w - 1, int(round(xm + tol * ref_w / 2)))
        if hi <= lo:
            continue
        rows_ink = lambda x: float(b[:, max(0, x - 1):x + 2].any(axis=1).mean())  # noqa: E731
        fr = [(rows_ink(x), abs(x - xm), x) for x in range(lo, hi + 1)]
        best_f, _d, best_x = min(fr)
        cur_f = rows_ink(int(round(cx)))
        if cur_f < min_cur or best_f > max_ink_frac or best_f > gain * cur_f:
            continue
        if not split_balanced(patches[pos], float(best_x), ink_threshold):
            continue
        out[pos] = float(best_x)
    return out


def tail_left_edge(patch: np.ndarray, cx: float, ink_threshold: int = INK_THRESHOLD, strip_rules: bool = True,
                   max_back: float = 0.0, max_gap: int = 3, min_ink: int = 40) -> int | None:
    """单字尾（`adopt_run_tails` 收成只发 a 半的格）的 a 半左缘：字的墨可以越过邻格量到的缝往左伸一截
    （收编只要求 ≥`TAIL_A_FRAC` 的墨在缝右），a 格框按缝切就把左边那截留在框外（丢笔）。
    从缝起向左数连续有墨的列（列间空 ≤`max_gap` 算连着），最多退 `max_back` px；返回 a 格左缘（格内 x），没有越过的墨返回 None。"""
    b = _binary(patch, ink_threshold)
    if strip_rules:
        b = strip_edge_rules(b)
    b = b.copy()
    b[b.mean(axis=1) > 0.55] = 0              # 通宽的横线（版框下沿，几乎每列都有 6–8px 墨）不算字的墨，否则「连着的墨」一路连到格边
    cols = b.sum(axis=0)
    c0 = int(round(cx))
    if c0 <= 0 or c0 >= len(cols) or not cols[c0:].any():
        return None
    left = c0
    gap = 0
    x = c0 - 1
    lim = max(0, c0 - int(max_back)) if max_back > 0 else 0
    while x >= lim:
        if cols[x] > 0:
            left, gap = x, 0
        else:
            gap += 1
            if gap > max_gap:
                break
        x -= 1
    if left >= c0 or int(cols[left:c0].sum()) < min_ink:       # 越过缝的墨不到 min_ink px＝点子／污点，不放宽
        return None
    return max(0, left - 1)
