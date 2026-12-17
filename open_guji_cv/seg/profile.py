"""列图投影、去噪、找文字带（2026-10-30 切分模块化第 3 步，从 `utils/column_projection` 原样拆出）。

`denoise_column` 去孤立小连通体，`stamp_noise_density` 量噪点密度，`column_profile`／`column_row_profile`
是矫正后列图的横向／纵向墨投影，`column_text_band` 找文字所在的横向带。都只吃一张列图，与书无关。
"""

from __future__ import annotations

import cv2
import numpy as np


def denoise_column(warped_gray: np.ndarray, ink_threshold: int = 128,
                    min_blob_area: int = 6) -> np.ndarray:
    """清掉矫正后列图里的孤立小连通体噪点（书斑/墨渍/扫描灰尘）。

    只处理二值化后面积 < `min_blob_area` 的连通体——笔画的连通体面积
    通常远大于这个量级，真正的噪点是几像素大小的孤立小点。噪点区域抹成
    背景色（白），其余像素原样保留（不是整体去噪滤波，只删孤立小块）。
    """
    mask = (warped_gray < ink_threshold).astype(np.uint8)
    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    out = warped_gray.copy()
    for i in range(1, n_labels):
        if stats[i, cv2.CC_STAT_AREA] < min_blob_area:
            out[labels == i] = 255
    return out


def stamp_noise_density(raw_gray: np.ndarray, ink_threshold: int = 128,
                         lo_area: int = 3, hi_area: int = 60) -> float:
    """整列（未去噪原图）里「中等面积孤立墨点」占全列像素的比例——
    专门抓**背景印章导致的整列散布噪点**，`side_floor`（只看两侧外 25%）天生
    看不见这种不贴边的污染（见 `column-warp` 金标 `vol02/3` 一页，字缝间到处
    是印章残墨的麻点）。

    面积下限 `lo_area=3` 避开单像素级扫描灰尘（`denoise_column` 已经按
    `min_blob_area=6` 清掉更小的，这里在**未去噪的原图**上量、下限故意比它低，
    连最细小的麻点也计入密度）；上限 `hi_area=60` 排除掉字身笔画本体的连通体
    （单个笔画随便也有上百像素）。

    115 列金标实测（`open-guji-dataset/char-segmentation/column-warp`）：
    clean 组 p95=0.0045、max=0.0060；人判 `mixed` 的印章列（`vol02/3` c9）
    单独一条 0.0201，**3.4 倍间隙、零重叠**——注意这条判据只对「印章」这一种
    机制有效，`column-warp` 里另外 3 条 `mixed`（夹注列 `vol01/146` c8、
    局部弯界行 `vol02/188` c3/c4）在这个量上跟 clean 完全混在一起，
    读它们的值仍然落在 0.0017~0.0028，说明这条判据设计范围本来就只覆盖
    「整列噪点」这一族，不是万能判据（延续 `SIDE_FLOOR_MAX` 那次的教训：
    这类池子做不到单指标覆盖四种机制，只能按机制分别做判据、任一命中就拦）。

    全语料验证（vol01+vol02 已生成产物 76 页 684 列）：门槛取 0.007~0.012
    区间内结果完全一致——只拦下 `vol02/3` 整页 9 列里的 8 列（该页目录页
    大面积印章覆盖，人只标了 c9 但其余列同样脏，命中符合预期），
    没有一列 clean 金标被误伤；门槛低到 0.006 会连带误杀 `vol02/151` c2
    （候选·弯界行、人判 clean），故取 **0.007** 留出安全边际。
    """
    mask = (raw_gray < ink_threshold).astype(np.uint8)
    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    noise_px = sum(int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, n_labels)
                   if lo_area <= stats[i, cv2.CC_STAT_AREA] <= hi_area)
    return float(noise_px / mask.size)


def column_profile(warped_gray: np.ndarray, ink_threshold: int = 128) -> np.ndarray:
    """矫正图**沿竖直方向的投影**：长度 = 图宽，每个 x 上的墨占比（0~1）。

    这是 `char-segmentation/column-warp` 金标的核心量——矫正对了的话，这条
    曲线两端应该是空白（界行已清除），中间是字身墨；矫正歪了的话，界行
    残留会从"又窄又高的尖峰"摊成"又宽又矮的鼓包"（一条直线歪了 δ px 就在
    投影上抹开 δ px），所以曲线的形状本身也是残余倾斜的读数。
    """
    return (warped_gray < ink_threshold).astype(np.float64).mean(axis=0)


#: 行墨 ≥ 此值的行当横贯版框行，不进列投影（见 column_text_band）；剩下的行少于 ROWS_KEEP_MIN 就不剔
FRAME_ROW_COV = 0.6
ROWS_KEEP_MIN = 0.5


#: 贴边档找「内侧孤立竖线」（`bar_after`）用的峰值门槛，比内缩档 `bar_min_peak`
#: 低——贴边档已经先证明了边缘真有一条外框线衰减到谷底，这个前提把「误认成字身」
#: 的风险摘掉了大半，可以比内缩档更敢信一条更淡的窄条。vol02 p81c9/p79c1/p159c1/
#: p181c1/p182c9/p57c4 六个页边列实测：内侧那条真线峰值只有 0.118~0.232，远够不上
#: 0.40（当时是按 p73c1 峰 1.00 的样本标定的，没覆盖这么淡的）；全书按 0.10 扫，
#: 命中的都还是页边列（col 1/9），没有一条落在正文腹地列（2026-09-27）。
BAR_AFTER_MIN_PEAK = 0.10
#: `first_valley`：界行衰减到这一格以后，墨又回升超过这么多，这一格就是界行与字之间的谷
FIRST_VALLEY_RISE = 0.02
#: `inner_bar_span`（column_warp 书级开关，全唐文）：贴边档的「内侧孤立竖线」离边超过列宽这么多、
#: 且这条在本横条里有墨的行占比不到 INNER_BAR_MIN_ROWS，就是字的竖笔，不是第二道线。
#: 全唐文 001/009/014 三册 107 列实测（2026-11-18，R038）：真双线（页边列内框）离边 ≤ 0.11 列宽、
#: 行占比多为 0.95~1.0（淡的 0.14~0.47）；被误抹的字笔（十 的竖、忄、贴右的竖）离边 0.15~0.27、行占比 0.11~0.37。
INNER_BAR_FAR_FRAC = 0.13
INNER_BAR_MIN_ROWS = 0.5
#: `stroke_guard`（column_band 书级开关，脉经）：上下文峰不够高时，窄条（投影过 `edge_ink_eps` 的那段）宽不超过这么多 px
#: 仍当界行——脉经点线界行断口多、略弯，三条横条的峰只有 0.14–0.30，跟字笔一样低，分得开的是宽：界行段 4–11px，
#: 被抹的字笔段（亻、月、口、門 的左竖连带出锋）13–23px（第 2 册 cv0.10.2，2026-11-30）
INNER_BAR_NARROW = 11
#: `guard_inner_ink`（column_band.stroke_guard_inner_ink）：窄条内侧看多宽（列宽比例）的墨密度，与「上下文投影峰低于多少才可能是字笔」。
#: 引的丨、阝这类与字身隔一条白缝的竖笔，窄、孤立、离边 5~10%，与界行碎段同形；分得开的是内侧紧挨字身（密度高）且不是一路贯通的线（峰 <0.65）。
#: 条宽 ≤ `guard_narrow`（11px，贴边档近处 12px）的窄条本来就按界行抹（点线、断口残段），不在护笔之列：后汉书25 bench 页列尾残段宽 4–12px、被护后多留 8/714 列；
#: 被护的真笔画宽 13–22px（SGW 抹笔重损 9 列）。
GUARD_INNER_FRAC = 0.25
GUARD_INNER_CTX = 0.65
#: 贴边档内侧那条窄条离边不远（内侧端 ≤ `INNER_BAR_FAR_FRAC` 列宽）时放宽 1px：列端横条里点线界行的一截 12px 宽
#: （2:67:7 末条，留下就多出一格待审），离边远的 12px 是字笔（2:68:10「膿」的月旁）
INNER_BAR_NARROW_NEAR = 12
#: `stroke_guard`：贴边那段墨往里的峰比边上那格高这么多倍，才可能是「字笔碰边」（界行、邻列伸来的墨都是边上最浓）
EDGE_STROKE_RISE = 2.0
#: 边上那格墨占比超过这么多就不算「笔尖碰边」：笔尖碰边只有零星几行（实测 0.02–0.04），边上有一截界行、邻列墨的到 0.07 以上
EDGE_STROKE_MAX = 0.05


def column_text_band(warped_gray: np.ndarray, ink_threshold: int = 128,
                      edge_ink_eps: float = 0.01, plateau_tol: float = 0.005,
                      max_rule_frac: float = 0.15, bar_min_peak: float = 0.40,
                      bar_max_width: int = 22, inset_look_frac: float = 0.28,
                      bar_after_min_peak: float = BAR_AFTER_MIN_PEAK,
                      first_valley: bool = False,
                      inner_bar_span: bool = False,
                      stroke_guard: float = 0.0,
                      guard_narrow: int = INNER_BAR_NARROW,
                      guard_rows: float = 0.0,
                      guard_narrow_reach: float = 0.0,
                      guard_inner_ink: float = 0.0,
                      bar_context: np.ndarray | None = None,
                      ) -> tuple[int, int]:
    """找矫正图里**文字带的左右边界** `(x_left, x_right)`（半开区间，右端不含）。

    边界外侧就是残余界行。判据：界行是一条贯穿的竖直墨线，在 `column_profile`
    上表现为紧贴边缘、由高到低衰减的一段；界行和字身之间有一道墨量的**谷**。
    从两端各自往里扫，分两档——

    * **贴边档**：边缘那一格墨占比 > `edge_ink_eps` —— 在
      `max_rule_frac * 宽度` 的窗口里找**最低点**，边界取第一个降到
      「最低点 + `plateau_tol`」的位置，也就是界行衰减到谷底的那一格。
    * **内缩档**：边缘那一格是空的，但里面藏着一条**孤立的窄墨条**
      （峰 ≥ `bar_min_peak`、宽 ≤ `bar_max_width`、两侧都归零）—— 那是探进
      带里的界行，边界取它的内侧末端。真实界行是**弯的**而 `VLine` 是直的，
      所以界行常常只在列的一端探进来（vol01/47 那几列尤其明显）。
      这一档用**单独的、更宽的**搜索窗口 `inset_look_frac`（默认 28% 宽度）
      —— 实测那些条落在离边 24~35px，贴边档的 15% 窗口（约 28px）够不着；
      放宽是安全的，因为只有真找到"孤立窄条"才动手。
    * 两档都不满足就收手，一个像素也不啃。

    `first_valley=True`（写本书级，`column_warp.tight_rule_band`）：贴边档的边界取界行衰减后的**第一个谷**
    （之后墨回升超过 `FIRST_VALLEY_RISE`），不取窗口最低点——写本字贴着界行写，「以」的左竖落在窗口里、
    跟右半「人」之间那道缝比界行与字之间的缝还白，取最低点就连这一竖一起抹掉（史記 02:27:1:4b）。

    `inner_bar_span=True`（全唐文书级，`column_warp.inner_bar_span`）：贴边档的内侧孤立竖线离边超过
    `INNER_BAR_FAR_FRAC` 列宽、又只在本横条不到 `INNER_BAR_MIN_ROWS` 的行里有墨，就当字的竖笔不抹——
    「十」的竖贴着右界行、在 240 行横条里只占上半截，按窄条判成内框，带外一抹就剩「亠」（001:121:1:6a、R033/R038）。

    `stroke_guard>0`（脉经书级，`column_band.stroke_guard`）：「孤立窄条」（贴边档内侧那条、内缩档挑的那条）要像界行才抹——
    在上下文（`bar_context`：本横条连同上下各一条的竖直投影，`strip_column_rules` 给）里峰 ≥ `stroke_guard`，或者够窄
    （≤ `INNER_BAR_NARROW`）；都不是就是字的竖笔，不抹。内缩档只在像界行的段里挑峰最高的。贴边档另加一条：边上那格
    只是笔尖（≤ `EDGE_STROKE_MAX`）、往里的峰高一倍以上、这段又不像界行，就是字笔碰边，不走贴边档（贴边档在窗口里取最低点，
    正落在这一笔内侧，连根抹掉），改走内缩档。起因：脉经无界行／点线界行的页，左邻列伸来一点墨或笔尖碰边让贴边档成立，
    「何」的亻、「間」「胃」「脉」「腸」的左竖被当内框抹了（第 2 册 cv0.10.2 seg check 清界行抹笔 8 列真丢笔）。

    "扫到窗口最低点"这个写法是拿人裁金标标定出来的
    （`char-segmentation/column-warp`）。**上一版是"先吃墨占比 >= 0.35 的界行
    本体、再吃 >= 阈值的裙边"，两头都会翻车，已撤销**：界行被残余倾斜抹糊时
    （整段墨占比只有 0.10~0.12）够不到 0.35，第一步就判成"这侧没界行"、整条
    留在带里；带内有贯穿全高的淡竖痕时（界行降到 0.01 之后**永远停在 0.01**）
    裙边判据一路吃到上限，切进字身 21px。

    **内缩档不能只看峰值**（负结果）：126 列实测"文字腹地"（两侧各去掉 25%，
    那里绝无界行）的列投影峰值均值 0.377、**最高 0.533**，而实测到的内缩界行
    峰值最低 0.40 —— 完全重叠。分得开的是**形状**：界行是零→窄条→零的
    **孤立**结构，字身峰是宽鼓包的一部分、两侧不归零。所以判据是"孤立且窄"，
    `bar_min_peak` 只当辅助门槛。

    两个主阈值的默认值是在金标上**扫曲线**定的，不是挑的单点：
    `plateau_tol` 取 0.002 时命中 57/64、但会切进字身 23px；取 0.005 时命中
    56/64、**切字 0px**。按"宁可留残墨也不切字"取 0.005。
    """
    prof = column_profile(warped_gray, ink_threshold)
    ink = warped_gray < ink_threshold
    rows = ink.mean(axis=1) < FRAME_ROW_COV
    # 判「孤立窄条」用的投影剔掉横贯的版框行（2026-09-26）：条里压着一截上/下版框时整条投影被垫高
    # 0.02~0.1，界行两侧不再归零，孤立判不出来（vol02 p81c9、p181c1 列端那一条里的竖线）。
    # 只给窄条判据用；贴边档找谷底仍用原投影（换投影会让两百来列的带宽抖 1px，没有收益）
    prof_bar = (ink[rows] if rows.sum() >= ROWS_KEEP_MIN * len(rows) else ink).astype(np.float64).mean(axis=0)
    n = len(prof)
    limit = max(1, min(int(round(max_rule_frac * n)), n // 2))
    wide_n = max(1, min(int(round(inset_look_frac * n)), n // 2))
    inner_n = max(1, int(round(GUARD_INNER_FRAC * n)))

    ctx_prof = prof if bar_context is None else bar_context

    def spans_strip(xs: np.ndarray, near: bool = False, inward: np.ndarray | None = None) -> bool:
        """`stroke_guard` 开着时：这几列 x 在上下文（本横条连同上下各一条，`bar_context`）的竖直投影峰够不够高——
        界行（含点线、断口线）在同一 x 上一路下来，峰高；字的竖笔只占一个字高，峰低。关着恒真。"""
        if stroke_guard <= 0:
            return True
        if guard_inner_ink > 0 and inward is not None and len(inward) and float(ctx_prof[xs].max()) < GUARD_INNER_CTX \
                and len(xs) > (guard_narrow + (INNER_BAR_NARROW_NEAR - INNER_BAR_NARROW) if near and guard_narrow else guard_narrow) \
                and float(ink[:, inward].mean()) >= guard_inner_ink:
            return False                   # 窄条内侧紧挨着字身（≥ guard_inner_ink 的墨）、又不是一路贯通的线：是字的竖笔（引的丨、阝），不是界行
        if float(ctx_prof[xs].max()) >= stroke_guard:
            return True
        if guard_rows > 0 and float(ink[:, xs].any(axis=1).mean()) >= guard_rows:
            return True                    # 本横条里这几列几乎每行都有墨＝贯通的线（斜线在横条里糊成宽条、峰低），不是字笔
        if guard_narrow_reach > 0 and int(np.minimum(xs, n - 1 - xs).max()) + 1 > guard_narrow_reach * n:
            return False                   # 窄条内侧端离边超过这么多列宽：只凭窄不算界行（界行贴边，离边远的窄条是字的竖笔）
        return len(xs) <= (guard_narrow + (INNER_BAR_NARROW_NEAR - INNER_BAR_NARROW) if near and guard_narrow else guard_narrow)    # 窄（点线、淡界行，宽 ≤ 11px）＝界行；字的竖笔连带出锋、斜势，宽 13px 以上

    def bar_after(order: np.ndarray, start: int) -> int | None:
        """`start` 之后（先要有空白）紧接着的一段墨若是孤立窄条，返回它的内侧末端。"""
        wide = prof_bar[order[:wide_n]]
        k = start
        if k >= len(wide) or wide[k] > edge_ink_eps:
            return None
        while k < len(wide) and wide[k] <= edge_ink_eps:
            k += 1
        a = k
        while k < len(wide) and wide[k] > edge_ink_eps:
            k += 1
        if a >= len(wide) or k >= len(wide):
            return None
        if k - a <= bar_max_width and float(wide[a:k].max()) >= bar_after_min_peak:
            if inner_bar_span and k > INNER_BAR_FAR_FRAC * n \
                    and float(ink[:, order[a:k]].any(axis=1).mean()) < INNER_BAR_MIN_ROWS:
                return None                           # 离边远又不贯通 = 字的竖笔
            if not spans_strip(order[a:k], near=k <= INNER_BAR_FAR_FRAC * n, inward=order[k:k + inner_n]):
                return None                           # 不像界行 = 字的竖笔
            return k
        return None

    def edge_is_stroke(order: np.ndarray) -> bool:
        """`stroke_guard` 开着时：贴边那段墨是不是字的竖笔碰到了列图边——边上那格只是笔尖（墨往里反而更多），
        这段墨又不贯穿横条。是就不走贴边档（贴边档会在窗口里取最低点，正好落在这一笔的内侧，把笔连根抹掉）。"""
        if stroke_guard <= 0:
            return False
        wide = prof_bar[order[:wide_n]]               # 剔了横贯版框行：列端横条里框行把每个 x 都垫高，找不到段尾
        e = int(np.argmax(wide <= edge_ink_eps)) if (wide <= edge_ink_eps).any() else len(wide)
        window = prof[order[:limit]]
        e = min(e, int(np.argmax(window <= float(window.min()) + plateau_tol)))   # 不超过贴边档要抹到的地方
        if e == 0 or wide[0] > EDGE_STROKE_MAX:
            return False
        return float(wide[:e].max()) >= EDGE_STROKE_RISE * float(wide[0]) and not spans_strip(order[:e])

    def scan(order: np.ndarray) -> int:
        window = prof[order[:limit]]
        if window[0] > edge_ink_eps and not edge_is_stroke(order):   # 贴边档
            floor = float(window.min())
            b = int(np.argmax(window <= floor + plateau_tol))
            if first_valley:      # 顺着界行的衰减往里走，墨一回升就停：停下那格是第一个谷
                v = int(np.argmax(window[:max(2, len(window) // 3)])) + 1     # 从界行的墨峰起走
                while v < len(window) and window[v] > floor + plateau_tol \
                        and window[v] <= window[v - 1] + FIRST_VALLEY_RISE:
                    v += 1
                if v < len(window) and window[v] > floor + plateau_tol:
                    b = min(b, v - 1)
            # 贴边的界行之内还有一条孤立窄竖线（页边列的双线：外框贴边、内框探进来，
            # vol02 p73c1 实测 x=189~195、峰 1.00、两侧 0.00）：一并算在带外
            inner = bar_after(order, b)
            return b if inner is None else inner
        # 内缩档：在自己的宽窗口里找**峰值最高的那一段**墨，看它是不是孤立窄条。
        # 不能取"第一段"——去噪之后仍有零星 1~2% 的麻点，一段麻点就把前导空白
        # 截断了（vol01/47 c4 实测踩过：真正的界行条在 x=22~30、峰 0.98，却被
        # x=9 处一个 0.013 的麻点挡住，判成"没有条"）。
        wide = prof_bar[order[:wide_n]]
        best = None
        k = 0
        while k < len(wide):
            if wide[k] <= edge_ink_eps:
                k += 1
                continue
            a = k
            while k < len(wide) and wide[k] > edge_ink_eps:
                k += 1
            peak = float(wide[a:k].max())
            if stroke_guard > 0:                     # 只在像界行的段里挑：字笔那段不算，也不挡后面更淡的点线
                if k >= len(wide) or k - a > bar_max_width or not spans_strip(order[a:k], inward=order[k:k + inner_n]) \
                        or peak < (bar_min_peak if k - a > guard_narrow else bar_after_min_peak):
                    continue
            if best is None or peak > best[2]:
                best = (a, k, peak)
        if best is None:
            return 0
        a, b_, peak = best
        if b_ >= len(wide):
            return 0                                  # 条没在窗口里收口，多半是字身
        if b_ - a <= bar_max_width and peak >= bar_min_peak and spans_strip(order[a:b_], inward=order[b_:b_ + inner_n]):
            return b_
        return 0                                      # 又宽又矮 = 字身，不是界行

    idx = np.arange(n)
    left = scan(idx)
    right = n - scan(idx[::-1])
    if left >= right:                        # 判据失效，原样返回，绝不返回空带
        return 0, n
    return left, right


def column_row_profile(warped_gray: np.ndarray, band: tuple[int, int] | None = None,
                        ink_threshold: int = 128) -> np.ndarray:
    """矫正图**沿水平方向的投影**：长度 = 图高，每个 y 上的墨占比（0~1）。

    `band` 是 `column_text_band` 给的文字带 —— **必须先把两侧界行排除掉再算**，
    否则界行贯穿整列、每一行都带着 0.03~0.06 的底噪，"归不归零"这个判据就废了。
    默认按整幅算，只在调用方已经把界行抹白之后才应该这么用。
    """
    lo, hi = band if band is not None else (0, warped_gray.shape[1])
    return (warped_gray[:, lo:hi] < ink_threshold).astype(np.float64).mean(axis=1)


#: 列端格「只有版框线」（`frame_only_edge_cells`）：墨宽 < 列宽这么多的行当霉点；墨全落在离版框线这么多格高以内、
#: 且至少一行墨宽 ≥ FRAME_EDGE_ROW 列宽，才算框条。只看墨宽会把「一」「二」的长横当框线（殿本 vol28 量出 4 例），
#: 所以要贴着框线。2026-11-10 量：史記 04 13 格、殿本 vol28 7 格，看图全是真例。
FRAME_EDGE_SPECK = 0.08
FRAME_EDGE_NEAR = 0.2
FRAME_EDGE_ROW = 0.5


#: 列端格「只有版框带」（`frame_only_edge_cells(rules=True)`，GUJI-792）：多道粗条＋细线叠成的版框带（三国志文渊阁本
#: 下版框：虚线内框＋两道粗条＋外细线，离 `border_bottom` 远达 1 个 period）整块被切成末格时，「墨全贴着版框线」
#: （FRAME_EDGE_NEAR）这条够不着。改看形状：
#:   · 锚＝**粗条**：行墨 ≥ FRAME_BAR_DENS（近乎实心）、横向跨度 ≥ FRAME_BAR_SPAN 的行连成的段，厚 ≥ FRAME_BAR_THICK 个 period
#:     ——字的横画到不了这么厚，印章斑驳到不了这么实。粗条可以在格里，也可以紧贴在格外（格只剩内框细线时），往版框外多看
#:     FRAME_RULE_EXT 个 period 找；
#:   · 条起往版框外的行都算框（条外面不会有字）；
#:   · 条里侧只认紧贴粗条（≤ FRAME_INNER_GAP 个 period）的**薄线段**（连续线行厚 ≤ FRAME_INNER_THICK 个 period）：粗条行、细线行
#:     （跨度 ≥ FRAME_RULE_SPAN_THIN）、虚线行（跨度 ≥ FRAME_DASH_SPAN、行内墨段 ≥ FRAME_DASH_RUNS）。雙行小注两行字合起来
#:     行行跨整个窗口，但连续成片、厚度远超薄线，不会被当线；
#:   · 线行上下各放 FRAME_RULE_PAD 行毛边后，格里剩下的墨（逐行墨宽之和÷格高）≤ FRAME_RULE_REST、且没有行墨 ≥
#:     FRAME_RULE_STRONG 的行（三国志13 白缝里的灰点／断虚线残段 ≤ 0.03；字（含「一」）有 ≥ 0.5 的横画行或 ≥ 0.06 的墨量）。
FRAME_BAR_DENS = 0.7
FRAME_BAR_SPAN = 0.7
FRAME_BAR_THICK = 0.1
FRAME_END_KEEP = 0.5                  # 夹端格线时，粗条前至少留这么多 period 给字
FRAME_BAR_MAX = 0.6                   # 粗条厚度上限（period 倍）：再厚是实心大块（污块／合成块），不是版框条
FRAME_RULE_DENS = 0.5
FRAME_RULE_SPAN = 0.85
FRAME_RULE_DENS_THIN = 0.15
FRAME_RULE_SPAN_THIN = 0.9
FRAME_DASH_SPAN = 0.6
FRAME_DASH_RUNS = 4
FRAME_DASH_DENS = 0.2
FRAME_INNER_GAP = 0.35
FRAME_INNER_THICK = 0.12
FRAME_RULE_PAD = 2
FRAME_RULE_REST = 0.035
FRAME_RULE_STRONG = 0.4
FRAME_RULE_EXT = 1.0
FRAME_RULE_MAX_CELLS = 2     # 末（首）端连续最多往里认几格


def _row_runs(mask: np.ndarray, join: int = 1) -> list[tuple[int, int]]:
    """布尔行掩码里的连续段 [a, b]（止含），相隔 ≤ join 行的并成一段。"""
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return []
    out = []
    a = b = int(idx[0])
    for y in idx[1:]:
        y = int(y)
        if y - b - 1 <= join:
            b = y
        else:
            out.append((a, b))
            a = b = y
    out.append((a, b))
    return out


def _rules_only(sub_ink: np.ndarray, period: float, n_cell: int | None = None) -> bool:
    """`sub_ink`：一格（内容窗口内）连同它往版框外多看的 FRAME_RULE_EXT 个 period 的 0/1 墨图，行序＝从内向版框外
    （末格原样，首格先上下翻转），前 `n_cell` 行是格本身（缺省全是）。粗条锚在整段里找，判「剩下的墨」只算格本身的行。
    格里（或紧贴格外）有粗条、且格里有墨的行全是版框带（粗条／紧贴粗条的薄线段）→ True。"""
    h, w = sub_ink.shape
    n_cell = h if n_cell is None else min(n_cell, h)
    if n_cell < 3 or w < 10:
        return False
    dens = sub_ink.mean(axis=1)
    has = sub_ink.any(axis=1)
    if not has.any():
        return False
    first = np.argmax(sub_ink, axis=1)
    last = w - 1 - np.argmax(sub_ink[:, ::-1], axis=1)
    span = np.where(has, (last - first + 1) / float(w), 0.0)
    thick = max(3, int(round(FRAME_BAR_THICK * period)))
    y_b = None
    for a, b in _row_runs((dens >= FRAME_BAR_DENS) & (span >= FRAME_BAR_SPAN), 1):
        if thick <= b - a + 1 <= FRAME_BAR_MAX * period:
            y_b = a
            break
    if y_b is None:
        return False
    rule = np.zeros(h, dtype=bool)
    rule[y_b:] = True                      # 粗条起往版框外的行：条外面不会有字
    runs = (np.diff(sub_ink.astype(np.int8), axis=1) == 1).sum(axis=1) + sub_ink[:, 0]
    thin = ((dens >= FRAME_RULE_DENS) & (span >= FRAME_RULE_SPAN)) | \
           ((dens >= FRAME_RULE_DENS_THIN) & (span >= FRAME_RULE_SPAN_THIN)) | \
           ((dens >= FRAME_DASH_DENS) & (span >= FRAME_DASH_SPAN) & (runs >= FRAME_DASH_RUNS))
    thin[y_b:] = False
    gap = FRAME_INNER_GAP * period
    tmax = FRAME_INNER_THICK * period
    for a, b in _row_runs(thin, 2):        # 紧贴粗条的薄线段才算框（内框虚线／细线）
        if b - a + 1 <= tmax and y_b - b - 1 <= gap:
            rule[a:b + 1] = True
    pad = np.zeros(h, dtype=bool)
    for k in range(-FRAME_RULE_PAD, FRAME_RULE_PAD + 1):
        if k > 0:
            pad[k:] |= rule[:h - k]
        elif k < 0:
            pad[:k] |= rule[-k:]
        else:
            pad |= rule
    rest = dens[:n_cell][~pad[:n_cell]]
    if rest.size and float(rest.max()) >= FRAME_RULE_STRONG:
        return False
    return float(rest.sum()) / n_cell <= FRAME_RULE_REST


def end_band_edge(gray: np.ndarray, span: tuple[float, float], content_x: tuple[float, float] | None,
                  period: float, ink_threshold: int = 128, end: str = "bottom") -> float | None:
    """列端有字的那格，格线若越进版框粗条里 → 返回粗条的内缘 y（列图坐标）；否则 None（GUJI-792，只改行线不改字框）。

    `end="bottom"`：末格（y 大的一端），从格顶往下找第一段粗条（行墨 ≥ FRAME_BAR_DENS、跨度 ≥ FRAME_BAR_SPAN、厚 FRAME_BAR_THICK～FRAME_BAR_MAX
    个 period，厚度往格外多看 FRAME_RULE_EXT 个 period 量），条起于格内、格下沿越过条起点、且条前至少留 0.5 个 period 给字；
    `end="top"`：首格，镜像（返回粗条的内缘＝条下沿）。粗条锚与 `_rules_only` 同口径，不动细线（细横画贴着条的字不会被削）。"""
    h, w = gray.shape[:2]
    x0, x1 = (int(content_x[0]), int(content_x[1])) if content_x else (0, w)
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    a, b = max(0, int(span[0])), min(h, int(span[1]))
    ext = int(round(FRAME_RULE_EXT * period))
    if b - a < 3 or x1 - x0 < 10:
        return None
    if end == "bottom":
        ink = gray[a:min(h, b + ext), x0:x1] < ink_threshold
        n_cell = b - a
    else:
        ink = (gray[max(0, a - ext):b, x0:x1] < ink_threshold)[::-1]
        n_cell = b - a
    dens = ink.mean(axis=1)
    has = ink.any(axis=1)
    first = np.argmax(ink, axis=1)
    last = ink.shape[1] - 1 - np.argmax(ink[:, ::-1], axis=1)
    span_ = np.where(has, (last - first + 1) / float(ink.shape[1]), 0.0)
    thick = max(3, int(round(FRAME_BAR_THICK * period)))
    for r0, r1 in _row_runs((dens >= FRAME_BAR_DENS) & (span_ >= FRAME_BAR_SPAN), 1):
        if not thick <= r1 - r0 + 1 <= FRAME_BAR_MAX * period:
            continue
        if r0 >= n_cell - 2 or r0 < FRAME_END_KEEP * period:      # 条不在格里 / 条前没留够字的位置
            continue
        return float(a + r0) if end == "bottom" else float(b - r0)
    return None


def frame_only_edge_cells(gray: np.ndarray, spans: list[tuple[float, float]], content_x: tuple[float, float] | None,
                          border_top: float | None, border_bottom: float | None, period: float,
                          ink_threshold: int = 128, near_frac: float = FRAME_EDGE_NEAR,
                          rules: bool = False) -> list[int]:
    """列图上物理首、末格（`spans`：一列全部格按 y 排好的 (y0, y1)）里的墨只是上／下版框线 → 返回下标（0 或末位）。
    已经是空格的由调用方跳过。

    首格对 `border_top`、末格对 `border_bottom`（列图坐标）；那条框线没给（None）就不查那一端。
    `near_frac`：墨离框线最远多少格高（缺省 FRAME_EDGE_NEAR；row_segment 书级参数 `frame_edge_near`）。"""
    if not spans:
        return []
    h, w = gray.shape[:2]
    x0, x1 = (int(content_x[0]), int(content_x[1])) if content_x else (0, w)
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    row = (gray[:, x0:x1] < ink_threshold).sum(axis=1) / float(x1 - x0)
    near = near_frac * (period or 1.0)
    out: list[int] = []
    for i, border in ((0, border_top), (len(spans) - 1, border_bottom)):
        if border is None or i in out:
            continue
        a, b = max(0, int(spans[i][0])), min(h, int(spans[i][1]))
        ys = np.nonzero(row[a:b] >= FRAME_EDGE_SPECK)[0] + a
        if len(ys) and np.abs(ys - border).max() <= near and row[ys].max() >= FRAME_EDGE_ROW:
            out.append(i)
    if rules:
        # 形状判据（GUJI-792）：端格不在版框线附近也认「只有线行」的版框带；认下后再往里看一格（版框带可跨两格）
        ink = gray[:, x0:x1] < ink_threshold
        n = len(spans)
        for start, step, border in ((0, 1, border_top), (n - 1, -1, border_bottom)):
            if border is None:
                continue
            for k in range(min(FRAME_RULE_MAX_CELLS, n - 1)):
                i = start + step * k
                if i in out:
                    continue
                a, b = max(0, int(spans[i][0])), min(h, int(spans[i][1]))
                ext = int(round(FRAME_RULE_EXT * (period or 1.0)))
                if step < 0:       # 末格：行序内→外＝y 增大，往下多看 ext 行
                    sub = ink[a:min(h, b + ext)]
                else:              # 首格：行序内→外＝y 减小，翻转，往上多看 ext 行
                    sub = ink[max(0, a - ext):b][::-1]
                if b - a < 3 or not _rules_only(sub, period or 1.0, b - a):
                    break
                out.append(i)
    return sorted(out)

def trim_dash_ends(mask: np.ndarray, period: float, run_max_frac: float,
                   gap_min_frac: float, merge_frac: float) -> tuple[int, int] | None:
    """行有墨掩码的首尾各剥掉「孤立的虚线残段」，返回剩下的 (首行, 末行)；全无墨 → None。

    列图两端偶尔留着版框内侧那条**虚线**的残段：几行厚的细墨、常成簇（相隔十几行的
    两三小段），跟正文之间隔着一两格以上的空白。`n_raised_hint` 量的是「首末墨行之间
    装得下几格」，这簇薄墨把跨度撑大 2 格左右，凭空多出一格抬头（vol03 p28c2：残段在
    第 19~23 行，首字要到 272 行才起，跨度/period 21.68 → hint=1；剥掉后 19.4）。

    做法：相隔 < `merge_frac×period` 的墨段并成一簇；从端部起，簇的纵向跨度
    ≤ `run_max_frac×period` **且**到下一簇的空隙 ≥ `gap_min_frac×period` 的簇整簇剥掉，
    直到碰上第一簇「不像虚线」的墨为止；只剩一簇时不再剥。
    判据靠**尺寸与孤立度**、不靠墨浓度——实测 vol03 90 个兜底 hint 列：虚线簇跨度
    ≤29 行、后接空隙 ≥185 行（1.7 格）；真首字簇跨度 ≥147 行或紧贴下一字（空隙 ≤41），
    两头都有大余量，而残段的峰值墨占比 0.05~0.84 都有（混着满宽版框条残渣），分不开。
    """
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return None
    breaks = np.flatnonzero(np.diff(idx) > 1)
    starts = np.concatenate(([idx[0]], idx[breaks + 1]))
    ends = np.concatenate((idx[breaks], [idx[-1]]))
    merge = merge_frac * period
    cs, ce = [int(starts[0])], [int(ends[0])]
    for a, b in zip(starts[1:], ends[1:]):
        if a - ce[-1] - 1 < merge:
            ce[-1] = int(b)
        else:
            cs.append(int(a))
            ce.append(int(b))
    thin_max = run_max_frac * period
    gap_min = gap_min_frac * period
    lo, hi = 0, len(cs) - 1
    while lo < hi and (ce[lo] - cs[lo] + 1) <= thin_max and (cs[lo + 1] - ce[lo] - 1) >= gap_min:
        lo += 1
    while hi > lo and (ce[hi] - cs[hi] + 1) <= thin_max and (cs[hi] - ce[hi - 1] - 1) >= gap_min:
        hi -= 1
    return cs[lo], ce[hi]
