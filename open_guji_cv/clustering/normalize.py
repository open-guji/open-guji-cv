"""M2 图块归一化：灰度图块 → 标准 S×S 二值字形图。

流程（设计文档 6.1）：
1. Sauvola 局部二值化（与 s6 预处理解耦，参数独立）
2. 去边缘毛刺：删除贴边且面积过小的连通域（界行/相邻字残留）
3. 墨迹外接框等比缩放 + 质心居中，四周留白
4. 输出 uint8 {0,1} 二值图（1=墨迹）

**笔宽归一（stroke_normalize）2026-08-24 起默认不做**，理由见该函数的
文档字符串——一句话：它是为刚性 F1 判据抗着墨浓淡而加的，现在的
elastic 软覆盖判据本来就不吃这一套，它反而把 已/巳 那类开口糊死。
"""

from __future__ import annotations

import cv2
import os

import numpy as np

NORM_SIZE = 64          # 归一化边长 S
MARGIN_RATIO = 0.12     # 四周留白比例
NOISE_AREA = 6          # 贴边小连通域面积阈值（像素）
#: 细线判据（`remove_edge_specks` 规则 2）的相对笔宽上限：候选线的粗细（垂直于走向的墨段长
#: 中位数）≤ 本图块笔宽（全部墨像素的横、纵墨段长取小者的中位数）× 这个比例才当界行／版框删。
#: 2026-11-17 加，证据见该函数文档。`None` 关掉
#: 这道护栏（退回只看绝对上限的旧行为，只给对照实验用）。
LINE_STROKE_RATIO: float | None = 0.6
#: padding 带碎屑（规则 3）的面积上限，相对最大连通体。2026-11-17 抽成常数，**值没动**：
#: 收到 0.05 能再救回全唐文少量贴边的点（忄 的左点），但殿本的真实字块上换来更多邻字残片
#: （vol40 抽 4108 格：变好 10、变坏 14），所以留在 0.25。
PAD_DEBRIS_AREA_RATIO = 0.25
#: 规则 3 对**不贴图块边**的小块另设的面积上限（缺省 `None`＝不另设，与贴边的同用上面那个）。
#: 紧框图块里本字的点（忄 的左点）不贴边，邻字探进来的残片多半贴边。全唐文名单 569 例上
#: 设 0.05 再多恢复 7 例、设 0.10 多 4 例；殿本两册真实字块上 0.05 是变好 6、变坏 4，
#: 0.10 是变好 4、变坏 0。证据还薄，先留旋钮不开。
PAD_DEBRIS_INNER_AREA_RATIO: float | None = None
# 「像笔画的小块不删」护栏（2026-11-17 第二轮）：规则 3（padding 带碎屑）和
# `_drop_stray_components`（字身框外的小块）要删的连通体，若同时满足下面四条就留着：
# 粗细 ≥ 0.7×本图块笔宽、面积 ≥ 2×笔宽²、外接框长宽比 ≥ 2、离其余墨不超过 3 个笔宽。
# 这是 忄／帝／常 的侧点、而／百 的顶横一类贴在字身外缘的真笔画；邻字残片和噪点多半细、
# 小、近方或离得远。设 `None` 关掉（回到之前的行为，只给对照实验用）。
STROKE_KEEP: tuple[float, float, float, float] | None = (0.7, 2.0, 2.0, 3.0)
#: 护栏四「靠身横线保留」（2026-12-22，CV3，缺省关＝None）：规则 2 要删的横线，若与最大连通体
#: 的 x 范围重叠 ≥ x_overlap×较短者宽、竖向间距 ≤ gap_k×笔宽、长度 ≤ len_k×主体宽，当作本字的
#: 顶横保留。(x_overlap, gap_k, len_k) 实测参数 (0.7, 1.2, 2.0)。
#:
#: **适用哪类书**：康熙字典式的宋体刻本——横细竖粗，细顶横的 线粗÷笔宽 落在 0.3–0.5，与界行同区间，
#: 护栏三（相对笔宽 0.6）分不开，细顶横被当界行删（康熙 03 约 0.6%、04 约 0.8% 的字块；正/止、氐/氏
#: 近乎打平的根）。**别的书为什么不开**：殿本、全唐文、史記共约 1.75 万块实测护栏四一块都不改
#: （它们的横笔不细于界行，规则 2 本来就删不到靠身的横线），开了没有收益，却会白白让该书的
#: glyph_match 起过期；开关也没在那些书上验过精度。康熙之外的宋体书要开，先在该书上量被保块数并看图。
#: 缺省只保顶横：贴字底的八角框底边（两端带斜角）与真底横分不开，康熙 04 保下的底横约一半是框线。
#:
#: **生产里怎么开**：书配置 `params.glyph_match.edge_body_keep: [0.7, 1.2, 2.0]`（缺省 null＝关，关着不进指纹）；
#: glyph_match／glyph_near／glyph_candidate 的 `run_page` 开头调 `set_body_line_keep` 落到本进程。
#: 入库（`to_canonical`）与匹配前（`normalize_patch`）共用本函数，**两边必须同开同关**；库里既有刻例
#: 要从字块重算 canonical 才一致（见 ai-team domain/CV/CV3/清边护栏四-康熙顶横-2026-12-22）。
BODY_LINE_KEEP: tuple[float, float, float] | None = None
#: 底横是否也保（缺省否）：康熙04 实测，贴字底的八角框底边（两端带斜角）和真底横分不开，
#: 保下的底横 8 例里约一半是框线；顶横保下 106 例里约 97% 是真笔画。所以缺省只保顶横。
BODY_LINE_KEEP_BOTTOM = False
_ENV_BODY_LINE_KEEP = None      # 已无环境变量入口（CV0 12-22：不进指纹，开了看不出来）；只认书配置参数


def set_body_line_keep(v) -> None:
    """把本进程的护栏四开关设成 `v`（`[o, g, l]`／None＝关）。每页开头调一次，免得上一本书的值漏到这本。"""
    global BODY_LINE_KEEP
    BODY_LINE_KEEP = tuple(float(x) for x in v) if v else _ENV_BODY_LINE_KEEP   # type: ignore[assignment]
_UNSET = object()       # 「没传」哨兵（None 另有含义：关掉该护栏）
SAUVOLA_WINDOW = 31
#: 2026-09-16 由 0.2 降到 0.10（用户裁定）。北行日錄刻本这类**淡墨细笔**的扫描上，
#: 0.2 太保守：细笔画大量落在灰度 140–180 这条中灰带，而 0.2 只召回其中 10.5%，
#: 笔画因此残缺到难以辨认（病例 `bxgb:4:5:4` 嚴，该字块 9.3% 的像素在这条带上）。
#:
#: 360 个真实字块（6 页）实测：
#:
#: | k    | 中灰 140–180 召回 | 纸面误判 | 连通域中位 |
#: |------|------------------|---------|-----------|
#: | 0.20 | 10.5%            | 0.000%  | 4         |
#: | 0.15 | 16.8%            | 0.000%  | 4         |
#: | 0.10 | **24.4%**        | 0.000%  | 5         |
#: | 0.05 | 32.7%            | 0.000%  | 5         |
#: | 0.00 | 41.5%            | 2.089%  | 10（塌）  |
#:
#: ⚠️ **不要改成固定阈值**：`<170` 召回 60.3% 看着最好，但全书 56 页里 p1（封面）
#: 纸峰只有 166（其余 55 页 193–209），固定阈在那一页把 68.7% 的纸判成墨、整页糊死。
#: Sauvola 是局部阈值，同一组 k 在 p1 上纸面误判仍是 0.000%。
#:
#: ⚠️ **降 k 与 `stroke_normalize` 是相反的失效方向**，别混为一谈：后者膨胀笔宽、
#: 会把 已/巳 的开口糊死（所以退役）；降 k 是把**断掉的笔画接回来**。实测 日/四/自/
#: 申/甲/回 的洞数随 k 下降**只升不降**（四 1→2、自 0→1）。到 0.05 才开始出问题
#: （吅 类开口填实、下 的左下撇尖被纸纹粘掉），所以止步 0.10。
#:
#: 这个常数是 `normalize_patch` / `to_canonical` / `seeding` / `binarize_page` 四处
#: 共用的——**播种与匹配必须同一把尺子**（见 font_template 那次教训）。改它会连字体
#: 模板一起改，但实测 22 个字 k0.2 与 k0.1 在字体渲染图上平均只差 0.18% 像素：
#: 字体本就是干净黑白，k 对它几乎不起作用。改动是单向的，只修扫描侧。
SAUVOLA_K = 0.10


def sauvola_binarize(gray: np.ndarray, window: int = SAUVOLA_WINDOW,
                     k: float = SAUVOLA_K) -> np.ndarray:
    """Sauvola 局部阈值二值化。返回 uint8 {0,1}，1=墨迹（暗像素）。"""
    g = gray.astype(np.float64)
    mean = cv2.boxFilter(g, ddepth=-1, ksize=(window, window),
                         borderType=cv2.BORDER_REPLICATE)
    sq_mean = cv2.boxFilter(g * g, ddepth=-1, ksize=(window, window),
                            borderType=cv2.BORDER_REPLICATE)
    std = np.sqrt(np.maximum(sq_mean - mean * mean, 0.0))
    R = 128.0
    thresh = mean * (1.0 + k * (std / R - 1.0))
    return (g < thresh).astype(np.uint8)


def remove_edge_specks(binary: np.ndarray, noise_area: int = NOISE_AREA,
                       margins: tuple[int, int] | None = None,
                       strip_lines: bool = True,
                       line_stroke_ratio: float | None = _UNSET,  # type: ignore[assignment]
                       pad_debris_area_ratio: float | None = None) -> np.ndarray:
    """删除切分/裁切残留（P3 重写，2026-08-23）。

    **2026-11-17 修：细线规则不再删本字的细笔画**（全唐文字形库 569 例残图的根因）。
    规则 2 的绝对上限 `0.045×min(h,w)` 是按「图块 100～140px、笔画 8～14px、界行 2～5px」
    定的。全唐文的紧框图块约 200px，上限涨到 8～9px，而它的横笔和偏旁竖笔只有 6～9px 粗：
    懷 的忄竖、宣／望 的底横、裏／稟／平 的顶横、順 的左撇、陵 的阝竖，凡是自成一个连通体、
    落在外带的，都被当界行删了。入库时 `to_canonical` 删一遍（库图存的就是残的），匹配前
    `normalize_patch` 在 256 画布上再删一遍（上限 11.5px，伽 成 加、便 成 更、州 成 川）。
    全库 3.9 万例现格原裁图里规则 2 删掉 715 个连通体，逐个量「留着」比「去掉」是否更像
    库标的字体模板：517 个明显是真笔画，明显是杂线的只有 22 个。真界行与真笔画按
    **相对笔宽**分得开：候选线粗细 ÷ 本图块笔宽 < 0.6 的 26 个里没有一个真笔画（13 个明显
    是杂线），≥ 0.6 的 689 个里 517 个是真笔画。所以加护栏三。殿本、史記的图块小、绝对
    上限本来就在笔宽的六成以下，护栏在这两套书上几乎不起作用（真实字块抽 1 万格，只 1 格变，
    是 等 的底横回来了）。
    全套数字与复现脚本见 guji-manager `doc/参考/字形图清边与归一.md`。

    `strip_lines=False` 关掉规则 2（2026-09-15 加）。规则 2 的前提是「版框/界行 2～5px、
    本书笔画 8～14px，两个分布不重叠」——这是刻本切分块的经验，对**字体渲染**不成立：
    256px 画布上宋体的横笔只有 7px（thin_cap 11.5），旦 的底横、宣 的宝盖和底横、二 的
    上横、亘/立/高/齊……都被当版框删了（I.Ming 全字表 2091 字里 84 个中招；书上的字块
    抽 3000 个一个没中）。后果：库里的字体模板 旦 是个「日」、宣 是个「亘」，播种闸拿它
    们当形状证人，书上每个 旦/宣 都被判成 且/直、整批拒进库，Step5-a 只剩形近字可配。
    字体渲染本就干净，走 `strip_lines=False`；刻本/书块默认不变。

    旧判据（贴边 + shallow_tb/lr + 贴边细线）被废除：它既**漏**（不贴边的
    版框线/界行线一条都够不着——golden 集三轮切分版本下 4 个缺陷同根因），
    又**误杀**（「二」贴底边的底横被 shallow_tb 当残留删掉，实锤实例
    vol02:157:2:4 直接毒化字形匹配）。

    新判据只删**无歧义的非笔画**，厚组件的格位归属是切分层（F 步
    component_owner）的职责，不在这里重复判断：

    1. **贴边小噪点**：贴边且面积 < noise_area（原规则保留）；
    2. **细线（带位置守卫）**：平均厚度 ≤ max(3, 0.045×min(h,w)) 且细长
       （长边 ≥ 0.5×对应边长）的组件——版框/界行线厚 2~5px，本书笔画厚
       8~14px，两个分布不重叠（分布重叠就别调阈值，这里不重叠才敢用）。
       护栏一：非最大组件，且最大组件面积 ≥ 1.2× 它——保护「一」（自己就
       是主体）与 二/三（笔画厚，根本进不了细线档）。
       护栏二（2026-08-25 加）：**质心必须落在对应轴的外带**（横线在
       上下 25% 带、竖线在左右 25% 带）才删。版框/界行是版面结构，只会
       出现在图块边缘；字身**中部**的细长横是磨损后印细、又恰好断开的
       真笔画——实锤 vol01:26:3:5「壽」中横（3~4px 细、跨半宽）被当界行
       删掉，用户在库页面上看出「短笔画被消掉」。位置无关的老判据全库
       扫描：1371 处字身框内删除里，深入核心区的仅 3 处、其一为真笔画
       ——错杀率低但错杀的是字本身，必须守。
       护栏三（2026-11-17 加）：**相对笔宽**。线的粗细（垂直于走向的墨段长
       中位数）≤ `line_stroke_ratio` × 本图块笔宽（`stroke_width_px`）才删。
       界行／版框比字的笔画细得多（实测比值 0.3～0.55），本字的细横、偏旁竖
       与字的其余笔画同一个量级（≥ 0.6）。缺省取 `LINE_STROKE_RATIO`，
       传 `None` 关掉。
    3. **padding 带碎屑**：墨 ≥80% 落在 padding 带（核心区 = bbox，
       margins 给出带宽，缺省按 7.5% 估）且面积 < `pad_debris_area_ratio`
       （缺省 `PAD_DEBRIS_AREA_RATIO`＝0.25）× 最大组件——
       邻字探进来的小残片。大块残片**不删**（可能是被切的本字笔画，
       归属该由切分层判）。
    """
    if line_stroke_ratio is _UNSET:
        line_stroke_ratio = LINE_STROKE_RATIO
    if pad_debris_area_ratio is None:
        pad_debris_area_ratio = PAD_DEBRIS_AREA_RATIO
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if n <= 1:
        return binary
    h, w = binary.shape
    if margins is None:
        my, mx = int(round(h * 0.075)), int(round(w * 0.075))
    else:
        my, mx = margins
    my = min(max(my, 0), max(h // 2 - 1, 0))
    mx = min(max(mx, 0), max(w // 2 - 1, 0))

    areas = stats[1:, cv2.CC_STAT_AREA]
    largest = int(areas.max())
    thin_cap = max(3.0, 0.045 * min(h, w))

    core = np.zeros((h, w), dtype=bool)
    core[my:h - my, mx:w - mx] = True

    runs = None            # (横向墨段长, 纵向墨段长, 本图块笔宽)，用到才算
    out = binary.copy()
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        touches = (x == 0 or y == 0 or x + bw >= w or y + bh >= h)
        if touches and area < noise_area:                      # 规则 1
            out[labels == i] = 0
            continue
        if area == largest:
            continue
        if not strip_lines:
            continue
        long_side = max(bw, bh)
        thickness = area / max(1, long_side)
        cy = y + bh / 2.0
        cx = x + bw / 2.0
        vline = bh >= 0.5 * h and bw < bh
        hline = bw >= 0.5 * w and bh < bw
        # 位置守卫：竖线要贴左右外带、横线要贴上下外带，字身中部的
        # 细长笔画（壽的中横）不删
        in_band = ((vline and (cx < 0.25 * w or cx > 0.75 * w))
                   or (hline and (cy < 0.25 * h or cy > 0.75 * h)))
        comp = labels == i
        if thickness <= thin_cap and in_band and largest >= 1.2 * area:    # 规则 2
            thin = True
            if line_stroke_ratio is not None:                 # 护栏三：相对笔宽
                if runs is None:
                    hr, vr = _run_lengths(binary)
                    runs = (hr, vr, _stroke_width(binary, hr, vr))
                across = runs[0] if vline else runs[1]
                thin = float(np.median(across[comp])) <= line_stroke_ratio * runs[2]
            if thin and hline and BODY_LINE_KEEP is not None:      # 护栏四：靠身横线保留
                if runs is None:
                    hr, vr = _run_lengths(binary)
                    runs = (hr, vr, _stroke_width(binary, hr, vr))
                if _body_line(labels == int(np.argmax(areas)) + 1, x, y, bw, bh, runs[2], h):
                    thin = False
            if thin:
                out[comp] = 0
                continue
        in_core = int(np.count_nonzero(comp & core))
        cap3 = pad_debris_area_ratio
        if not touches and PAD_DEBRIS_INNER_AREA_RATIO is not None:
            cap3 = min(cap3, PAD_DEBRIS_INNER_AREA_RATIO)
        if area - in_core >= 0.8 * area and area < cap3 * largest:     # 规则 3
            if STROKE_KEEP is not None:                       # 像笔画的小块不删
                if runs is None:
                    hr, vr = _run_lengths(binary)
                    runs = (hr, vr, _stroke_width(binary, hr, vr))
                if _stroke_like(binary, comp, int(bw), int(bh), int(area), runs):
                    continue
            out[comp] = 0
    return out


def _body_line(body: np.ndarray, x: int, y: int, bw: int, bh: int, sw: float, h: int) -> bool:
    """横线（bbox x,y,bw,bh）是否靠在最大连通体 `body` 上（见 `BODY_LINE_KEEP`）。"""
    xo, gk, lk = BODY_LINE_KEEP
    if y + bh / 2.0 > h / 2.0 and not BODY_LINE_KEEP_BOTTOM:
        return False
    ys, xs = np.nonzero(body)
    bx0, bx1, by0, by1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    ov = min(x + bw, bx1) - max(x, bx0)
    if ov < xo * min(bw, bx1 - bx0) or bw > lk * (bx1 - bx0):
        return False
    gap = max(by0 - (y + bh), y - by1, 0)
    return gap <= gk * max(sw, 1.0)


def _stroke_like(binary: np.ndarray, comp: np.ndarray, bw: int, bh: int, area: int,
                 runs: tuple[np.ndarray, np.ndarray, float]) -> bool:
    """这个小连通体像不像本字的一笔（见 `STROKE_KEEP`）。`runs` 是整块图的
    (横向墨段长, 纵向墨段长, 笔宽)。"""
    if STROKE_KEEP is None:
        return False
    thick_r, area_r, elong_r, gap_r = STROKE_KEEP
    hr, vr, sw = runs
    if sw <= 0 or area < area_r * sw * sw:
        return False
    if max(bw, bh) < elong_r * max(1, min(bw, bh)):
        return False
    if float(np.median(np.minimum(hr, vr)[comp])) < thick_r * sw:
        return False
    k = 2 * int(np.ceil(gap_r * sw)) + 1
    near = cv2.dilate(comp.astype(np.uint8),
                      cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    return bool(np.any((near > 0) & (binary > 0) & ~comp))


def _run_lengths(binary: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """每个墨像素所在的横向、纵向连续墨段长度（非墨像素为 0）。"""
    def horiz(b: np.ndarray) -> np.ndarray:
        ink = b > 0
        prev = np.zeros_like(ink)
        prev[:, 1:] = ink[:, :-1]
        rid = np.cumsum((ink & ~prev).ravel()).reshape(ink.shape)   # 行首起新段，段不跨行
        rid[~ink] = 0
        length = np.bincount(rid.ravel())
        length[0] = 0
        return length[rid]
    return horiz(binary), horiz(np.ascontiguousarray(binary.T)).T


def _stroke_width(binary: np.ndarray, hr: np.ndarray, vr: np.ndarray) -> float:
    """图块笔宽：全部墨像素上「横、纵墨段长取小者」的中位数。按像素取中位数等于按面积
    加权，粗笔画说了算；细长的界行占的面积小，拉不动它。"""
    ink = binary > 0
    if not ink.any():
        return 0.0
    return float(np.median(np.minimum(hr, vr)[ink]))


def stroke_width_px(binary: np.ndarray) -> float:
    """二值图块（1=墨）的笔宽（像素）。`remove_edge_specks` 规则 2 的相对笔宽护栏用的那把尺子。"""
    hr, vr = _run_lengths(binary)
    return _stroke_width(binary, hr, vr)


def _drop_stray_components(binary: np.ndarray,
                           keep_ink_ratio: float = 0.98) -> np.ndarray:
    """稳健化墨迹：删掉**落在字身之外**的小残片（邻字一角、界行线、噪点），
    防止外接框被残片撑大。

    两步，缺一不可：

    1. 先按面积从大到小累计到 `keep_ink_ratio`，得到「字身」；
    2. **再把质心落在字身外接框内的小块收回来**——它们是本字自己的
       点、短横、断开的笔画，不是残片。

    第 2 步是 2026-08-25 补的。此前只有第 1 步，是个纯质量判据：笔画密的
    字里一个「丶」占不到总墨的 2%，于是被当残片删掉。拿出库裁决台那
    152 块扫，53 个被删的连通体里 **40 个的质心落在字身框内**——按/削/資/
    量/罔/勝/臨/隨/明 的点和短横，全是真笔画。用户在裁决台上就是这么发现的
    （「把一些特别短的笔画，比方说短横和点都给变没了」）。剩下 13 个落在
    框外（舜左边那条界行线之类），正是这条判据本来要删的东西。

    质心在框内不等于一定是本字的笔画——bbox 过高吃进下一字的头、且那截
    墨恰好落在框内，仍然收不回来也删不掉（`crop_quality` 模块头里记的同一个
    已知盲区）。但「框内的小块一律留着」比「小块一律删掉」错得轻：多留一个
    残点只让外接框稍胖，删掉一个「丶」是把字改了。
    """
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(
        binary, connectivity=8)
    if n <= 2:
        return binary
    areas = stats[1:, cv2.CC_STAT_AREA]
    order = np.argsort(-areas)
    total = areas.sum()
    keep: set[int] = set()
    acc = 0
    for k in order:
        keep.add(k + 1)
        acc += areas[k]
        if acc >= total * keep_ink_ratio:
            break
    # 字身外接框（只由第 1 步留下的块决定）
    body = np.isin(labels, list(keep))
    ys, xs = np.nonzero(body)
    runs = None
    if len(xs):
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        for i in range(1, n):
            if i in keep:
                continue
            cx, cy = centroids[i]
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                keep.add(i)
            elif STROKE_KEEP is not None:             # 框外但像笔画的小块（忄 的侧点）也留
                if runs is None:
                    hr, vr = _run_lengths(binary)
                    runs = (hr, vr, _stroke_width(binary, hr, vr))
                if _stroke_like(binary, labels == i, int(stats[i, cv2.CC_STAT_WIDTH]),
                                int(stats[i, cv2.CC_STAT_HEIGHT]),
                                int(stats[i, cv2.CC_STAT_AREA]), runs):
                    keep.add(i)
    out = binary.copy()
    drop_mask = ~np.isin(labels, list(keep)) & (binary > 0)
    out[drop_mask] = 0
    return out


def ink_bbox(binary: np.ndarray) -> tuple[int, int, int, int] | None:
    """墨迹外接框 (x0, y0, x1, y1)，无墨迹返回 None。x1/y1 为开区间。"""
    ys, xs = np.nonzero(binary)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def normalize_patch(gray: np.ndarray, size: int = NORM_SIZE,
                    margin_ratio: float = MARGIN_RATIO,
                    noise_area: int = NOISE_AREA,
                    stroke_width: int | None = None,
                    margins: tuple[int, int] | None = None,
                    strip_lines: bool = True,
                    isotropic: bool = False) -> np.ndarray:
    """灰度图块 → S×S uint8 {0,1} 归一二值图。

    `strip_lines=False`：不删「贴边细线」（字体渲染用，见 `remove_edge_specks`）。

    `isotropic=True`：**纯等比缩放，不做下面那 ±20% 的各向异性拉伸**。给标点用
    （2026-09-15）：±20% 是为「字身撑满格子、bbox 有切分抖动」的汉字设计的，标点是
    格子里的一个小记号，它的**宽高比本身就是判据**——`，` 0.65、`、` 1.04、`。` 1.00、
    `：` 0.48，方差只有 ±0.02。拉伸把这个判据抹平：北行日錄实测 `，`/`、` 的间隔
    （同符号自比最低 − 异符号互比最高）从 +0.336 掉到 +0.044，`，` 自比最低也从
    0.936 掉到 0.837。汉字保持默认 False，行为逐位不变。

    墨迹外接框等比缩放到内容区（size × (1 - 2*margin)），
    再平移使墨迹质心对准图心（clamp 保证不出界）。
    空图块（无墨迹）返回全零。
    """
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    binary = sauvola_binarize(gray)
    binary = remove_edge_specks(binary, noise_area, margins=margins, strip_lines=strip_lines)

    binary = _drop_stray_components(binary)
    bbox = ink_bbox(binary)
    out = np.zeros((size, size), dtype=np.uint8)
    if bbox is None:
        return out
    x0, y0, x1, y1 = bbox
    crop = binary[y0:y1, x0:x1]

    content = max(1, int(round(size * (1.0 - 2.0 * margin_ratio))))
    ch, cw = crop.shape
    # 受限各向异性缩放：以等比为基准，每轴允许 ±20% 拉伸把外接框
    # 撑满内容区 —— 抵消切分抖动造成的 bbox 纵横比噪声，
    # 又不至于把「一/亅」这类极端纵横比的字拉成一样。
    scale = content / max(ch, cw)
    if isotropic:
        sy = sx = scale
    else:
        sy = min(max(content / ch, scale * 0.8), scale * 1.25)
        sx = min(max(content / cw, scale * 0.8), scale * 1.25)
    nh = max(1, min(size, int(round(ch * sy))))
    nw = max(1, min(size, int(round(cw * sx))))
    resized = cv2.resize(crop.astype(np.uint8) * 255, (nw, nh),
                         interpolation=cv2.INTER_AREA)
    resized = (resized > 127).astype(np.uint8)

    # 先按几何中心摆放，再按质心微调
    ys, xs = np.nonzero(resized)
    if len(xs) == 0:
        return out
    cy, cx = float(ys.mean()), float(xs.mean())
    top = int(round(size / 2.0 - cy))
    left = int(round(size / 2.0 - cx))
    top = min(max(top, 0), size - nh)
    left = min(max(left, 0), size - nw)
    out[top:top + nh, left:left + nw] = resized
    if stroke_width:
        out = stroke_normalize(out, stroke_width)
    return out


def _thin_once(img: np.ndarray, step: int) -> np.ndarray:
    """Zhang-Suen 细化的一个子迭代（向量化）。img: uint8 {0,1}。"""
    p = np.pad(img, 1)
    p2 = p[:-2, 1:-1]; p3 = p[:-2, 2:]; p4 = p[1:-1, 2:]
    p5 = p[2:, 2:];   p6 = p[2:, 1:-1]; p7 = p[2:, :-2]
    p8 = p[1:-1, :-2]; p9 = p[:-2, :-2]
    neigh = [p2, p3, p4, p5, p6, p7, p8, p9]
    B = sum(n.astype(np.int32) for n in neigh)
    ring = neigh + [p2]
    A = sum(((ring[i] == 0) & (ring[i + 1] == 1)).astype(np.int32)
            for i in range(8))
    if step == 0:
        cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
    else:
        cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
    remove = (img == 1) & (B >= 2) & (B <= 6) & (A == 1) & cond
    out = img.copy()
    out[remove] = 0
    return out


def skeletonize(binary: np.ndarray, max_iter: int = 20) -> np.ndarray:
    """Zhang-Suen 骨架化。输入/输出 uint8 {0,1}。"""
    img = binary.astype(np.uint8)
    for _ in range(max_iter):
        nxt = _thin_once(_thin_once(img, 0), 1)
        if np.array_equal(nxt, img):
            break
        img = nxt
    return img


def stroke_normalize(binary: np.ndarray, stroke_width: int = 3) -> np.ndarray:
    """笔宽归一：骨架化 + 统一膨胀到固定笔宽。**默认不再调用**（2026-08-24）。

    当初的理由：刻本不同印次着墨浓淡不同（同字笔画可差 2 倍宽），而当时的
    判据是**刚性墨迹 F1**，对笔宽极敏感；归一到统一笔宽后，同字 F1 主要
    反映骨架形状差异。

    为什么撤掉：判据早已换成 elastic（软覆盖 + 分块弹性对齐，verify.py），
    它按「到对方墨迹的距离」给分——粗笔多出来的墨就贴在细笔旁边，本来就
    几乎不扣分。也就是说它抗着墨浓淡的那份功劳现在是白拿的，代价却实打实：

    - 膨胀到 3px 会把 已/巳、日/曰 这类**开口/缝隙直接糊死**，那正是
      glyph-match/triplets hard 子集的主要失败形态；
    - 它的「副作用」——桥接 1~2px 笔画断裂——是**把断口盖住而不是修好**
      （实测 37 张 golden 里 4 张如此）。断是上游二值化留下的，该在上游修。

    撤掉后实测（参数一个没动，tau1.5/blk16/loc1）：
      triplets hard 排序      0.6842 → 0.7632（control 1.000 不动）
      glyph-match/pairs 主指标 recall 0.0807 → 0.1130，precision 仍 ≥0.999
      其中笔画最密的一档 recall 0.0101 → 0.0155

    函数保留：`stroke_width=3` 仍可显式传入（旧判据对照、单测用）。
    """
    skel = skeletonize(binary)
    if not skel.any():
        return skel
    k = max(1, stroke_width)
    kernel = np.ones((k, k), dtype=np.uint8)
    return cv2.dilate(skel, kernel)


def soft_patch(binary: np.ndarray, sigma: float = 1.0) -> np.ndarray:
    """归一二值图 → 轻度模糊的 float32 图（特征提取用，抗锯齿/微形变）。"""
    f = binary.astype(np.float32)
    return cv2.GaussianBlur(f, ksize=(0, 0), sigmaX=sigma)
