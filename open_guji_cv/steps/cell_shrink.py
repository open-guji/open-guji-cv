"""2e 字框压缩（原 Step4 字框收缩）：Step3 粗格 → 贴合字身墨迹的紧框 + 自检 flags + 字块（缓存）。

沿用生产 `clustering/extractor.CharExtractor.extract_page`（用户裁定可直接复用）。它吃的是
「整页图 + phase3 网格字典」，这里用**一列当一页**喂它：列图已经射影矫正、逐列去斜
（文档要求「逐列单独去斜」），网格字典只有一列，格子来自 Step3。

P0 的已知简化：Step3 已拆好的夹注 a/b 半格在这里合成一个满宽格交给 extract_page，
由它内部的夹注逻辑再拆一次（网格字典表达不了半宽格）。**拆哪几格、每格发哪几半照 Step3**
（`jiazhu_from_step3`，2026-10-06，overview#436）：extractor 只在 Step3 拆了的格上拆、只发 Step3 发过的半，
两步格位一致；缝位两边都认的格仍取 extractor 自己量的。
"""

from __future__ import annotations

import dataclasses

import os
import numpy as np
from pydantic import Field, field_validator, BaseModel, model_serializer

from ..core.spec import StepSpec, alt_cell_key, cell_key, column_key, parse_alt_key, parse_key
from ..core.step import RunContext, Step, register_step
from ..products.alt_id import alt_col
from ..products.kinds.cells import ColumnCells, CutPointCandidates, PageCells
from ..products.kinds.chars import CandidatePatch, CharRec, ColumnChars, PageChars
from ..products.kinds.columns import PageWindows
from ._colview import merged_windows
from ._warpmap import ColumnMapper
from ..seg.end_rule import EndRuleTrimParams
from ..seg.frame_detect import FrameDetectParams, detect_column, erase_patch, wide_gray_column
from ..seg.frame_strip import FrameStripParams, frame_strip
from ..seg.patch_line import PatchLineEraseParams, patch_line_erase
from ..seg.ring_read import read_ring


MANUAL_INK_FIT_REV = 3
"""`manual_ink_fit` 裁法修订号（进开了的书的参数 dump）。改 `_manual_fit_crop` 的产物就加 1。"""


class InkMarkParams(BaseModel):
    """`CellShrinkParams.ink_marks` 的判据（朱楓林集 01 册 13,668 字框实测，中位字宽 103px：印 6 格、墨点 16 格，见 `ink_mark_flags`）。"""
    char_w: float | None = None
    """参考字宽（px）；None＝本页正文字框宽中位数（本页正文字框不足 5 个时不判印的宽度一支）。大字序页中位数偏大，按书写定值更稳。"""
    seal_w: float = 1.6
    seal_ink: float = 0.45
    frag_px: int = 60
    frag_n: int = 15
    speck_ink: float = 0.085
    speck_aspect: float = 3.0


def ink_mark_flags(ink: np.ndarray, width: float, height: float, char_w: float | None,
                   p: InkMarkParams) -> list[str]:
    """一个字框的墨迹记号：`ink` 是原图上字框内的二值墨（1＝墨）。→ [`ink_seal`] / [`ink_speck`] / []。

    印：宽 ≥ `seal_w`×`char_w` 且墨比 ≥ `seal_ink`（实心印），或面积 ≤ `frag_px` 的连通块 ≥ `frag_n` 个（框线印，印文碎）；
    墨点：墨量 < `speck_ink`×`char_w`² 且宽高比 < `speck_aspect`。朱楓林集 01 册：印中 9:5:7/8/10/11（序末两方实心印各占两格）、
    37:1:19/20（卷端框线印），墨点 16 格（12 格非字墨点、4 格切坏半字），无误报。"""
    import cv2
    if ink.size == 0:
        return []
    out: list[str] = []
    n, _lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    frags = int((st[1:, 4] <= p.frag_px).sum())
    if (char_w and width >= p.seal_w * char_w and float(ink.mean()) >= p.seal_ink) or frags >= p.frag_n:
        out.append("ink_seal")
    elif char_w and int(ink.sum()) < p.speck_ink * char_w * char_w \
            and max(width, height) / max(1.0, min(width, height)) < p.speck_aspect:
        out.append("ink_speck")
    return out


def _mark_ink(ctx: RunContext, page: int, cols: list, p: InkMarkParams) -> None:
    """`ink_marks`：逐个字格按原图量墨，旗加到 `CharRec.flags`（就地改）。"""
    gray = ctx.raw_page(page)
    H, W = gray.shape[:2]
    char_w = p.char_w
    if char_w is None:
        ws = sorted(r.width for c in cols for r in c.chars if r.cell_type == "char" and not r.sub)
        char_w = float(np.median(ws)) if len(ws) >= 5 else None
    for c in cols:
        for r in c.chars:
            if r.cell_type != "char" or not r.bbox_page:
                continue
            x0, y0, x1, y1 = r.bbox_page               # 右上原点
            lx0, lx1 = max(0, int(W - 1 - x1)), min(W, int(W - 1 - x0) + 1)
            ya, yb = max(0, int(y0)), min(H, int(y1) + 1)
            ink = (gray[ya:yb, lx0:lx1] < INNER_INK_THRESHOLD).astype(np.uint8)
            for f in ink_mark_flags(ink, r.width, r.height, char_w, p):
                if f not in r.flags:
                    r.flags.append(f)


STAIN_BIG_AREA = 300        # 大印（stain）里「成块的墨」＝连通块面积 ≥ 此（px，按册页分辨率，殿本／三史／全唐文页同量级）
STAIN_FLAG_BLANK = "seal_blank"
STAIN_FLAG_REVIEW = "seal_share_low"


def _mark_stain_share(ctx: RunContext, page: int, cells: PageCells, cols: list, p: "CellShrinkParams") -> None:
    """大印（`seals` 产物 kind=stain 的印框）压着的字格，按原图量「成块墨占比」（CV2 2026-12-25，CV0／CV1 定线）：
    格内墨落在面积 ≥ STAIN_BIG_AREA 的连通块里的比例 `share`——真字笔画连成大块（≥0.4，史記／后汉书／汉书／三国志 7,119 格真字压印最低 0.148），
    印的网点是碎点（三史 6 页大印网点格 <0.12）。
    `share` < `stain_blank_share`（0.12）：格记空（cell_type=empty、不出字块），打 `seal_blank` 旗；
    `stain_blank_share` ≤ `share` < `stain_review_share`（0.4）：只打 `seal_share_low` 旗（挂待审），格不动；≥0.4 不动。
    只管 `kind=stain` 的大印（人工框、模板印、小印都不管）；只量主切法（备选不动）。
    「整理本在该处有对应字就不记空」cv 读不到书文，由下游（定字）按旗处理。"""
    blank_t, review_t = float(p.stain_blank_share), float(p.stain_review_share)
    if blank_t <= 0:
        return
    has = getattr(ctx, "has_product", None)
    if has is None or not has("seals", page):
        return
    from .occlusion import OCC_SEAL_OVERLAP, seal_overlap_cells
    hit = seal_overlap_cells(cells, ctx.product("seals", page).seals, "stain", OCC_SEAL_OVERLAP)
    if not hit:
        return
    import cv2
    gray = ctx.raw_page(page)
    H, W = gray.shape[:2]
    bw = (gray < INNER_INK_THRESHOLD).astype(np.uint8)
    _n, lab, st, _c = cv2.connectedComponentsWithStats(bw, connectivity=8)
    big = st[:, cv2.CC_STAT_AREA] >= STAIN_BIG_AREA
    big[0] = False
    for c in cols:
        for r in c.chars:
            if r.cell_type != "char" or not r.bbox_page or (c.col, r.slot, r.sub or "") not in hit:
                continue
            x0, y0, x1, y1 = r.bbox_page                      # 右上原点
            lx0, lx1 = max(0, int(W - 1 - x1)), min(W, int(W - 1 - x0) + 1)
            ya, yb = max(0, int(y0)), min(H, int(y1) + 1)
            ink = bw[ya:yb, lx0:lx1] > 0
            tot = int(ink.sum())
            if tot == 0:
                continue
            share = float(big[lab[ya:yb, lx0:lx1]][ink].sum()) / tot
            if share < blank_t:
                r.cell_type, r.patch_key = "empty", None
                r.flags = [f for f in r.flags if f != "lost_patch"] + [STAIN_FLAG_BLANK]
            elif share < review_t:
                r.flags.append(STAIN_FLAG_REVIEW)



class InkTrimParams(BaseModel):
    """`CellShrinkParams.ink_trim` 的判据（CV2 2026-11-30，shrink-ink 人看金标上量的，见 `ink_trim_box`）。"""
    max_px: int = 2
    """每边最多收这么多像素（＝extractor TIGHT_MARGIN：紧框本来四周各留 2px）。"""
    keep_px: int = 0
    """收到离本边最外的墨还留这么多像素。缺省 0＝框贴着墨（Sheldon 11-29 定字框不留 2px 边；字块不受影响，仍留 TIGHT_MARGIN）。"""
    speck_px: int = 30
    """面积小于此的连通块，若整块落在字身（其余连通块）外接框之外，当框边墨点不算字（同 shrink-ink 金标 MIN_AREA）；0＝不去墨点。
    去掉墨点后露出的空白整段收掉，不受 `max_px` 限。按书的分辨率定：史記格高约 90px。"""
    stroke_len: int = 8
    stroke_aspect: float = 2.0
    """长轴（像素二阶矩 4σ）≥ `stroke_len` 像素、长短轴比 ≥ `stroke_aspect` 的小块是断开的笔画尖（汉书细笔二值化后断成段：「人」撇尾、「音」长横头、「與」左短横），
    不当墨点。墨点是圆的、短的。字身之上、横向居中（中间 60%）的点也不当墨点（白、主、言的頭點）。"""
    flat_ratio: float = 0.25
    """扁条字不收短边：墨的高宽比 < 此值（「一」）上下不收、宽高比 < 此值（「丨」）左右不收，照旧留 TIGHT_MARGIN。
    贴墨后「一」高只剩 12px 左右，低于 4c 字框几何闸 `seg_box_check` frame_line 的 0.12 格高，被当成框线残段退回待审
    （朱楓林集 1 册 5 格，MBJ 11-30 报）。0＝不护。"""


def ink_trim_box(ink: np.ndarray, p: InkTrimParams) -> tuple[int, int, int, int]:
    """字框内原图二值墨（1＝墨，左上原点）→ 四边各往里收多少像素 (左, 上, 右, 下)。

    按字形条件收（不是四边一刀切）：某一边最外一条有墨（笔画贴边）就一像素不收；最外几条没墨才收，收到离墨 `keep_px`、
    最多 `max_px`。框边孤立的小墨点（面积 < `speck_px`、不细长、整块在字身外接框外）先抹掉再量，墨点那一截空白整段收掉。
    11-29 试过四边各收 1–2px：IoU@0.9 升了，但切笔 1→5——原图上贴边的笔画也一起收了；这里贴边的边不动。"""
    import cv2
    h, w = ink.shape[:2]
    if ink.size == 0 or not ink.any():
        return 0, 0, 0, 0

    def gaps(m):
        rows, cols = np.nonzero(m.any(axis=1))[0], np.nonzero(m.any(axis=0))[0]
        return (int(cols[0]), int(rows[0]), w - 1 - int(cols[-1]), h - 1 - int(rows[-1]))
    g0 = gap = gaps(ink)
    if p.speck_px > 0:
        n, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
        big = [i for i in range(1, n) if st[i, 4] >= p.speck_px]
        if big:
            bx0, by0 = min(st[i, 0] for i in big), min(st[i, 1] for i in big)
            bx1 = max(st[i, 0] + st[i, 2] for i in big)
            by1 = max(st[i, 1] + st[i, 3] for i in big)
            def stroke(i):
                # 按像素二阶矩量细长（斜笔的外接框是方的，不能用框的宽高比）：长轴 ≈ 4σ₁，长短轴比 σ₁/σ₂
                ys_, xs_ = np.nonzero(lab == i)
                if ys_.size < 3:
                    return False
                ev = np.linalg.eigvalsh(np.cov(np.vstack([xs_, ys_]).astype(float)))
                s1, s2 = float(np.sqrt(max(ev[-1], 0.0))), float(np.sqrt(max(ev[0], 0.0)))
                return 4 * s1 >= p.stroke_len and s1 >= p.stroke_aspect * max(s2, 0.5)
            def top_dot(i):
                # 字头上居中的点（白、主、言、文的頭點，写本常与字身断开）：在字身之上、横向落在字身中间 60% 里，留着
                cx = st[i, 0] + st[i, 2] / 2
                return st[i, 1] + st[i, 3] <= by0 and bx0 + 0.2 * (bx1 - bx0) <= cx <= bx1 - 0.2 * (bx1 - bx0)
            drop = [i for i in range(1, n) if st[i, 4] < p.speck_px and not stroke(i) and not top_dot(i) and (
                st[i, 0] >= bx1 or st[i, 0] + st[i, 2] <= bx0 or st[i, 1] >= by1 or st[i, 1] + st[i, 3] <= by0)]
            if drop:
                keep = np.isin(lab, [i for i in range(1, n) if i not in drop])
                gap = gaps(keep)
    # 墨点原是最外的墨的那几边（去掉后空白变宽）整段收；其余边最多 max_px
    lim = [gap[i] if gap[i] > g0[i] else p.max_px for i in range(4)]
    out = [max(0, min(lim[i], gap[i] - p.keep_px)) for i in range(4)]
    if p.flat_ratio > 0:
        ih, iw = h - gap[1] - gap[3], w - gap[0] - gap[2]   # 去墨点后的墨外接框
        if ih < p.flat_ratio * iw:
            out[1] = out[3] = 0
        if iw < p.flat_ratio * ih:
            out[0] = out[2] = 0
    return tuple(out)  # type: ignore[return-value]


class SpeckCleanParams(BaseModel):
    """`CellShrinkParams.speck_clean` 的判据（CV2 2026-11-30，字格背景污点去噪；识别给分归 CV3 3d `stain`）。

    尺寸都按字块短边 `s`（高宽取小）或面积 `h×w` 的比例给，各书分辨率不同不用另调。"""
    ink: int = 128
    """灰度低于此算墨（同 extractor 二值口径）。"""
    area: float = 0.004
    """连通块面积 ≤ 此比例×字块面积才可能是污点（史記 90×90 字块约 32px）。"""
    gap: float = 0.06
    """离字身（最近的字身像素）≥ 此比例×s 才擦：灬、氵、心的点贴着字身，留着。"""
    body: float = 0.12
    """面积 ≥ 此比例×最大连通块的算字身。"""
    stroke_len: float = 0.12
    stroke_aspect: float = 2.5
    """长轴（4σ）≥ stroke_len×s 且长短轴比 ≥ stroke_aspect 的细长块是断开的笔画尖，不擦（同 `InkTrimParams.stroke_*` 的道理）。"""
    top_dot: bool = True
    """字身之上、横向落在字身中间 60% 的块（白、主、言、文的頭點）不擦。"""
    thin: float = 0.8
    """块的最大内切半径 ≥ 此比例×字身笔画半径（字身墨像素到白底距离的 75 分位）就不擦：灬、氵、丶这类点和笔画一样粗，
    纸面污点、印泥碎点多比笔画细。汉书小字（雙行小注、两字并在一格）的点离字身远、面积又小，只靠距离和面积会擦掉（人审 v1 前 CV2 看图筛出，汉书 19 格）。0＝不看粗细。"""


def speck_clean_mask(gray: np.ndarray, p: SpeckCleanParams) -> np.ndarray:
    """字块（灰度，白底）→ 要抹白的污点像素（bool）。只擦与字身不连通、离字身够远、小而不细长的墨块；字身不碰。"""
    import cv2
    out = np.zeros(gray.shape[:2], bool)
    if gray is None or gray.size == 0:
        return out
    ink = (gray < p.ink).astype(np.uint8)
    h, w = ink.shape
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if n <= 2:
        return out
    amax = int(st[1:, 4].max())
    body = [i for i in range(1, n) if st[i, 4] >= p.body * amax]
    bm = np.isin(lab, body)
    dist = cv2.distanceTransform((~bm).astype(np.uint8), cv2.DIST_L2, 3)
    s = float(min(h, w))
    bx0, by0 = min(st[i, 0] for i in body), min(st[i, 1] for i in body)
    bx1 = max(st[i, 0] + st[i, 2] for i in body)
    rad = cv2.distanceTransform(ink, cv2.DIST_L2, 3) if p.thin > 0 else None
    r_body = float(np.percentile(rad[bm], 75)) if rad is not None else 0.0
    for i in range(1, n):
        if i in body or st[i, 4] > p.area * h * w:
            continue
        m = lab[st[i, 1]:st[i, 1] + st[i, 3], st[i, 0]:st[i, 0] + st[i, 2]] == i
        if float(dist[st[i, 1]:st[i, 1] + st[i, 3], st[i, 0]:st[i, 0] + st[i, 2]][m].min()) < p.gap * s:
            continue
        if rad is not None and float(rad[st[i, 1]:st[i, 1] + st[i, 3], st[i, 0]:st[i, 0] + st[i, 2]][m].max()) >= p.thin * r_body:
            continue
        if p.top_dot:
            cx = st[i, 0] + st[i, 2] / 2
            if st[i, 1] + st[i, 3] <= by0 and bx0 + 0.2 * (bx1 - bx0) <= cx <= bx1 - 0.2 * (bx1 - bx0):
                continue
        ys, xs = np.nonzero(m)
        if ys.size >= 3:
            ev = np.linalg.eigvalsh(np.cov(np.vstack([xs, ys]).astype(float)))
            s1, s2 = float(np.sqrt(max(ev[-1], 0.0))), float(np.sqrt(max(ev[0], 0.0)))
            if 4 * s1 >= p.stroke_len * s and s1 >= p.stroke_aspect * max(s2, 0.5):
                continue
        out[st[i, 1]:st[i, 1] + st[i, 3], st[i, 0]:st[i, 0] + st[i, 2]] |= m
    return out


def speck_clean(gray: np.ndarray, p: SpeckCleanParams) -> np.ndarray:
    """`speck_clean_mask` 的像素抹白（255）；没有要擦的原样返回（同一对象）。"""
    if gray is None or getattr(gray, "size", 0) == 0:
        return gray
    m = speck_clean_mask(gray, p)
    if not m.any():
        return gray
    out = gray.copy()
    out[m] = 255
    return out


def _trim_ink(ctx: RunContext, page: int, cols: list, p: InkTrimParams) -> None:
    """`ink_trim`：逐个字格按原图量墨收字框（就地改 `CharRec.bbox_page`／宽高）。字块不动（仍留 TIGHT_MARGIN 的边）。

    `bbox_page` 右上原点，原图左上 x ＝ W−1−x：框在原图上是 [W−1−x1, W−1−x0) × [y0, y1)。骑线字（整字字块另裁）不收。"""
    gray = ctx.raw_page(page)
    H, W = gray.shape[:2]
    for c in cols:
        for r in c.chars:
            if r.cell_type != "char" or not r.bbox_page or any(f.startswith(STRADDLE_FLAG) for f in r.flags):
                continue
            x0, y0, x1, y1 = r.bbox_page
            lx0, lx1 = max(0, int(round(W - 1 - x1))), min(W, int(round(W - 1 - x0)))
            ya, yb = max(0, int(round(y0))), min(H, int(round(y1)))
            if lx1 - lx0 < 3 or yb - ya < 3:
                continue
            dl, dt, dr, db = ink_trim_box(gray[ya:yb, lx0:lx1] < INNER_INK_THRESHOLD, p)
            if not (dl or dt or dr or db):
                continue
            nb = (x0 + dr, y0 + dt, x1 - dl, y1 - db)          # 原图左边收 dl ＝ 右上坐标 x1 减 dl
            r.bbox_page = tuple(round(float(v), 2) for v in nb)
            # 宽高是列图口径（拉直后），不等于页上外接框的差；按收掉的像素减，免得斜列的格被算高（seg_box_check tall）
            r.width, r.height = max(1.0, float(r.width) - dl - dr), max(1.0, float(r.height) - dt - db)


class SideRuleTrimParams(BaseModel):
    """`CellShrinkParams.side_rule_trim` 的判据（CV2 2026-12-02，cut-lr-frame 人判金标上定的，见 `side_rule_trim_box`）。"""
    zone: float = 0.3
    """只认落在字框左／右外缘这么宽（占框宽）以内的竖线。"""
    ext_min: float = 0.25
    """竖线是页上一整块墨（8 连通），要伸出字框上或下至少这么多倍框高——界行、版框竖线是长的，字的竖画不出框。"""
    col_min: float = 0.4
    """该墨块在某像素列上占框高这么多才算线列（量线的内沿）。"""
    # 下面像素量一律按页图宽（＝半页宽，各书页图都是半页）的比例记，换分辨率不用改（Sheldon 12-02 定）。
    # 括号里是 1900px 宽（朱楓林集、汉书、殿本、史記约 1750–1950）时的像素值。
    max_w: float = 0.0074
    """线列最宽占页宽这么多（≈14px）；更宽的不是线（粗笔、污块），不动。"""
    mean_w: float = 0.0063
    """长墨块的平均线宽（面积／高）上限，占页宽（≈12px）：界行、版框 4–7px；字的长竖钩连到邻字（史記 42:59:6 尾「刺」的立刀）、
    网点底子连成的大块都更粗。"""
    inset: float = 0.0005
    """收到线内沿再往里这么多（占页宽，≈1px，至少 1px），再贴墨。"""
    keep_lost: float = 1.1e-5
    """保护：收框后框外多出来的「非长线」墨（字的笔画）面积超过页宽²×此值（≈40px²）就不收（史記 42:2:7:6 会丢 493 像素）。"""
    speck: float = 8.3e-6
    """贴墨时面积小于页宽²×此值（≈30px²）的连通块不撑框。"""
    lost_bar: float = 2.0
    """保护里数「框外多出的非长线墨」时，忽略宽度 ≥ 此值×框宽的墨块（缺省 2.0＝开，12-21 用户令修复开关不许缺省关；写 0 关，逐位同旧行为）。起因：脉经 1:47:4:head:1（MJ 12-21），
    列窗外扩（`column_warp.edge_expand`）后字框上沿咬进版框上横条的几行，横条（远宽于字框）被算成「框外丢墨」把保护触发，右边的界行就没收。
    2.0＝横条宽 ≥ 2 倍框宽（字的笔画不会这么宽）。缺省值不进 dump／参数哈希。MJ 12-21 验证：脉经 cut-2e-frame 0.9167→0.9444，cut-lr-frame 六书变坏 0。"""
    max_comp_w: float = 0.0
    """长墨块的外接框宽超过页宽×此值就不算界行（缺省 0＝关，逐位同旧行为）。界行／版框竖线连着邻字笔画时墨块会变宽，但字的偏旁
    （亻、彳）连着邻字时更宽：脉经 2:54:11:7「何」的亻与右邻字相连成 74×208 的一块（页宽 2584 时 0.029 页宽），平均线宽 16.1 贴着
    `mean_w` 上限 16.3，被当左界行，框被收到 378 丢了整个亻（MJ 12-21）。建议 0.02。关时不进参数哈希。"""


def rule_cols_extend(lab: np.ndarray, st: np.ndarray, l: int, cx0: int, cx1: int, y0: int, y1: int, need: float) -> bool:
    """墨块 `l` 在像素列 [cx0, cx1) 上从框上沿往上、或从框下沿往下**连续**伸出 ≥ `need` 行：真是穿出框的那条线，
    不是贴线字笔画的列（汉书 2:159:7 列首「以」左竖碰界行、下面又连着下一字，整块连成长墨块，
    框里占高够的列其实是字的竖：它在框边外一行都没有；cv2/side-rule-trim 12-03）。"""
    _, y, _, h, _ = st[l]
    band = (lab[y:y + h, cx0:cx1] == l).any(1)          # 行 y..y+h-1
    up = 0
    r = y0 - 1 - y
    while 0 <= r < h and band[r]:
        up, r = up + 1, r - 1
    down = 0
    r = y1 - y
    while 0 <= r < h and band[r]:
        down, r = down + 1, r + 1
    return max(up, down) >= need


def _is_frame_bar_in_box(mask: np.ndarray, bh: int, bw: int) -> bool:
    """块在框**内**的部分是不是版框横条咬进来的几行：框内只占贴着上沿或下沿的连续几行（跨度 ≤ 0.3 框高）。
    只看框内形状——横条常与旁边竖线连成一大块（外接框又宽又高）、页有倾斜时框内只咬到一小段，都不影响；
    邻字的长撇捺在框里贯穿大半框高，不贴沿成带（脉经 1:47:4:head:1、全上古 010 p170:10:3）。"""
    rows = np.nonzero(mask.any(1))[0]
    if rows.size == 0:
        return False
    r0, r1 = int(rows[0]), int(rows[-1])
    return (r0 == 0 or r1 == bh - 1) and (r1 - r0 + 1) <= 0.3 * bh


def side_rule_trim_box(ink: np.ndarray, lab: np.ndarray, st: np.ndarray, box: tuple[int, int, int, int],
                       p: SideRuleTrimParams) -> tuple[int, int] | None:
    """字框左右边带进的界行／版框竖线：收到线的内沿再贴墨。

    `ink` 页图二值墨、`lab`/`st` 其 8 连通标号与统计；`box`＝原图左上坐标 (x0, y0, x1, y1)，右开。
    → 新的 (x0, x1)（原图左上坐标，右开），不改或不该改时 None。上下不动。
    判据：框内的墨块若伸出框上／下 ≥ `ext_min`×框高、平均线宽 ≤ `mean_w`（长线），且它占框高 ≥ `col_min` 的像素列整段落在左／右外缘 `zone` 里、
    宽不超 `max_w`，就把框的这一侧收到线内沿＋`inset`，再按剩下的墨（面积 ≥ `speck`×页宽²）贴墨。
    收完框外多出的非长线墨 > `keep_lost`×页宽² 不收（线是字的笔画连出去的那种）。像素量都按页宽（半页宽）比例换算。"""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    if bw < 8 or bh < 8:
        return None
    W = ink.shape[1]
    max_w, mean_w = p.max_w * W, p.mean_w * W
    inset = max(1, int(round(p.inset * W)))
    keep_lost, speck = p.keep_lost * W * W, p.speck * W * W
    sub = lab[y0:y1, x0:x1]
    z = int(p.zone * bw)
    nx0, nx1 = x0, x1
    long_ids = []
    rule_x: list = []                                    # 认出的长线在原图上的 x 区间（lost_bar 断段判据用）
    for l in np.unique(sub):
        if l == 0:
            continue
        _, y, _, h, a = st[l]
        if max(y0 - y, y + h - y1, 0) < p.ext_min * bh or a / max(1, h) > mean_w:
            continue
        if p.max_comp_w > 0 and st[l][2] > p.max_comp_w * W:
            continue                                     # 连着邻字的偏旁，不是线
        long_ids.append(l)
        colf = (sub == l).sum(0) / bh
        cols = np.nonzero(colf >= p.col_min)[0]
        if cols.size == 0:
            continue
        c0, c1 = int(cols[0]), int(cols[-1]) + 1
        if c1 - c0 > max_w or not rule_cols_extend(lab, st, l, x0 + c0, x0 + c1, y0, y1, p.ext_min * bh):
            continue
        rule_x.append((x0 + c0, x0 + c1))
        if c1 <= z:
            nx0 = max(nx0, x0 + c1 + inset)
        elif c0 >= bw - z:
            nx1 = min(nx1, x0 + c0 - inset)
    if (nx0, nx1) == (x0, x1) or nx1 - nx0 < 8:
        return None
    import cv2
    m = ink[y0:y1, nx0:nx1].astype(np.uint8)
    wide_ids: list = []
    if p.lost_bar > 0:                                   # 宽横条（版框上下横条）咬进框沿的几行：不撑框、不算丢墨
        wide_ids = [int(l) for l in np.unique(sub) if l and st[l][2] >= p.lost_bar * bw and _is_frame_bar_in_box(sub == l, bh, bw)]
        if wide_ids:
            m = (m.astype(bool) & ~np.isin(lab[y0:y1, nx0:nx1], wide_ids)).astype(np.uint8)
    n, _, cst, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    keep = [cst[i] for i in range(1, n) if cst[i, 4] >= speck]
    if not keep:
        return None
    gx0 = nx0 + int(min(k[0] for k in keep))
    gx1 = nx0 + int(max(k[0] + k[2] for k in keep))
    if (gx0, gx1) == (x0, x1):
        return None
    # 保护：框外多出来的非长线墨
    lost = sub.copy()
    lost[:, gx0 - x0:gx1 - x0] = 0
    skip_ids = list(long_ids) + wide_ids
    if p.lost_bar > 0 and rule_x:
        # 同一条界行上端／中段断开的细竖段（没伸出框、不算长线）：x 与已认出的长线重叠（±1px）、细（宽≤max_w、平均线宽≤mean_w）、
        # 高≥2 倍宽——贴着线的真笔画会连在线上成一块，不会与线 x 重叠成独立细段（脉经 1:47:4:head:1 的 id121，MJ 12-21）
        for l in np.unique(lost):
            if not l or int(l) in skip_ids:
                continue
            fx, _, fw, fh, fa = st[l]
            if fw <= max_w and fa / max(1, fh) <= mean_w and fh >= 2 * fw and any(fx < rx1 + 1 and fx + fw > rx0 - 1 for rx0, rx1 in rule_x):
                skip_ids.append(int(l))
    lost_px = int(((lost > 0) & ~np.isin(lost, skip_ids)).sum())
    if lost_px > keep_lost:
        return None
    return gx0, gx1


def _trim_side_rules(ctx: RunContext, page: int, cols: list, p: SideRuleTrimParams) -> None:
    """`side_rule_trim`：逐个字格去掉左右边带进的界行／版框竖线（就地改 `CharRec.bbox_page`／宽）。字块不动。

    `bbox_page` 右上原点：原图左上 x ＝ W−1−x，框在原图上是 [W−1−x1, W−1−x0] 闭区间。骑线字不收。"""
    import cv2
    gray = ctx.raw_page(page)
    H, W = gray.shape[:2]
    ink = gray < INNER_INK_THRESHOLD
    _, lab, st, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    for c in cols:
        for r in c.chars:
            if r.cell_type != "char" or not r.bbox_page or any(f.startswith(STRADDLE_FLAG) for f in r.flags):
                continue
            x0, y0, x1, y1 = r.bbox_page
            lx0, lx1 = max(0, int(W - 1 - x1)), min(W, int(W - 1 - x0) + 1)
            ya, yb = max(0, int(y0)), min(H, int(y1) + 1)
            got = side_rule_trim_box(ink, lab, st, (lx0, ya, lx1, yb), p)
            if got is None:
                continue
            gx0, gx1 = got
            dl, dr = gx0 - lx0, lx1 - gx1                     # 原图左边收 dl ＝ 右上坐标 x1 减 dl
            nb = (x0 + dr, y0, x1 - dl, y1)
            r.bbox_page = tuple(round(float(v), 2) for v in nb)
            r.width = max(1.0, float(r.width) - dl - dr)
            if SIDE_RULE_FLAG not in r.flags:
                r.flags = list(r.flags) + [SIDE_RULE_FLAG]


#: `side_rule_trim` 收过的格打的旗。
SIDE_RULE_FLAG = "side_rule_trim"
def _trim_end_rule(ctx: RunContext, page: int, cols: list, p: EndRuleTrimParams) -> None:
    """`end_rule_trim`：每列首格（最小格号，夹注 a/b 都算）收上边、尾格（最大格号）收下边，剥掉框里的版框横线行
    （`seg.end_rule.end_rule_trim_box`）。就地改 `CharRec.bbox_page`／高；字块不动。印章压着的格、骑线字不收。"""
    from ..seg.end_rule import INK, end_rule_trim_box, tl_box
    gray = None
    for c in cols:
        chs = [r for r in c.chars if r.cell_type == "char" and r.bbox_page]
        if not chs:
            continue
        if gray is None:
            gray = ctx.raw_page(page)
            if gray.ndim == 3:
                gray = np.asarray(gray.mean(axis=2), dtype=gray.dtype)
            ink = (gray < INK).astype(np.uint8)
            W = ink.shape[1]
            ws = sorted(r.bbox_page[2] - r.bbox_page[0] for cc in cols for r in cc.chars
                        if r.cell_type == "char" and r.bbox_page and not r.sub)
            ref_w = ws[len(ws) // 2] if ws else None
        tl = [tl_box(r.bbox_page, W) for r in chs]
        col_x = (min(t[0] for t in tl), max(t[2] for t in tl))
        smin, smax = min(r.slot for r in chs), max(r.slot for r in chs)
        for r in chs:
            if "seal_region" in r.flags or any(f.startswith(STRADDLE_FLAG) or f.startswith(STRADDLE_INTO_FLAG) for f in r.flags):
                continue
            for end in (("head",) if r.slot == smin else ()) + (("tail",) if r.slot == smax else ()):
                ny, _ = end_rule_trim_box(ink, r.bbox_page, end, col_x, ref_w, p)
                if ny is None:
                    continue
                x0, y0, x1, y1 = r.bbox_page
                d = (ny - round(y0)) if end == "head" else (round(y1) - ny)
                if d <= 0:
                    continue
                # 紧框原先贴着框线收（线比字宽，左右边被线撑开）：线剥掉后左右边也收回到余下的字墨，只收不放
                lx0, ya, lx1, yb = tl_box(r.bbox_page, W)
                ya, yb, iy = max(0, ya), min(ink.shape[0], yb), int(round(ny))
                keep = ink[iy:yb, lx0:lx1] if end == "head" else ink[ya:iy, lx0:lx1]
                cut = ink[ya:iy, lx0:lx1] if end == "head" else ink[iy:yb, lx0:lx1]
                dl = dr = 0
                kc = np.nonzero(keep.any(axis=0))[0]
                cc = np.nonzero(cut.any(axis=0))[0]
                if kc.size and cc.size:
                    if cc[0] < kc[0]:                       # 这边原是线撑着的：收到余下字墨
                        dl = int(kc[0])
                    if cc[-1] > kc[-1]:
                        dr = int(keep.shape[1] - 1 - kc[-1])
                # 原图左收 dl ＝ 右上坐标 x1 减 dl
                x0n, x1n = x0 + dr, x1 - dl
                r.bbox_page = ((round(float(x0n), 2), round(float(ny), 2), round(float(x1n), 2), y1) if end == "head"
                               else (round(float(x0n), 2), y0, round(float(x1n), 2), round(float(ny), 2)))
                r.height = max(1.0, float(r.height) - d)
                r.width = max(1.0, float(r.width) - dl - dr)


#: 骑线字（row_segment `straddle_merge` 打的格旗）：`straddle:<左列>:<左格>` 记在右列（先读的那列）那一格上，
#: `straddle_into:<右列>:<右格>` 记在左列被并掉的那一格上。
STRADDLE_FLAG, STRADDLE_INTO_FLAG = "straddle:", "straddle_into:"


def _straddle_partner(cell) -> tuple[int, int] | None:
    for f in cell.flags or []:
        if f.startswith(STRADDLE_FLAG):
            c_, s_ = f[len(STRADDLE_FLAG):].split(":")
            return int(c_), int(s_)
    return None


def straddle_patch(ctx: RunContext, page: int, cells: PageCells, col: int, slot: int, padding_ratio: float):
    """骑线字的整字字块：右列 (col, slot) 与它旗上记的左列格两格合起来，在原图上取墨裁。→ (字块, bbox_tr) 或 None。

    两格外接框内的连通块，质心落在框里、又不是长线（高 >1.5 格高或宽 >1.5 列宽：界行、框线）的留下，其余抹白；
    按留下的墨收紧框、外扩 `padding_ratio`×格高。坐标：`bbox_tr` 右上原点（同 `CharRec.bbox_page`）。"""
    import cv2
    cc = cells.column(col)
    cell = next((c for c in (cc.cells if cc else []) if c.slot == slot and not c.sub), None)
    part = _straddle_partner(cell) if cell is not None else None
    if part is None:
        return None
    oc = cells.column(part[0])
    other = next((c for c in (oc.cells if oc else []) if c.slot == part[1] and not c.sub), None)
    if other is None or not cell.quad_page or not other.quad_page:
        return None
    gray = ctx.raw_page(page)
    H, W = gray.shape[:2]
    pts = [*cell.quad_page, *other.quad_page]
    bx0, bx1 = W - 1 - max(q[0] for q in pts), W - 1 - min(q[0] for q in pts)
    by0, by1 = min(q[1] for q in pts), max(q[1] for q in pts)
    per = float(cc.period or cells.period or (by1 - by0))
    rw = float(cells.ref_w or (bx1 - bx0) / 2)
    m = int(round(per * 0.5))
    X0, Y0 = max(0, int(bx0) - m), max(0, int(by0) - m)
    X1, Y1 = min(W, int(bx1) + m + 1), min(H, int(by1) + m + 1)
    ink = (gray[Y0:Y1, X0:X1] < INNER_INK_THRESHOLD).astype(np.uint8)
    n, lab, st, cen = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = np.zeros(n, bool)
    part_ids = []
    ix0, iy0, ix1, iy1 = int(bx0) - X0, int(by0) - Y0, int(bx1) - X0 + 1, int(by1) - Y0 + 1
    for i in range(1, n):
        cx, cy = cen[i][0] + X0, cen[i][1] + Y0
        if st[i, 2] > 1.5 * rw:
            continue
        if bx0 <= cx <= bx1 and by0 <= cy <= by1 and st[i, 3] <= 1.5 * per:
            keep[i] = True
        elif st[i, 3] <= 2.5 * per:
            part_ids.append(i)
    mask = keep[lab]
    if part_ids:
        # 跨格粘连的墨（朱楓林集 37 页「裔」「孫」连成一块）：本格框里占 ≥30% 的那块，只取框内那截
        inner = np.zeros_like(mask)
        inner[max(0, iy0):iy1, max(0, ix0):ix1] = True
        for i in part_ids:
            m_i = lab == i
            got = m_i & inner
            if got.sum() >= 0.3 * st[i, 4]:
                mask |= got
    if not mask.any():
        return None
    ys, xs = np.nonzero(mask)
    pad = int(round(per * padding_ratio))
    tx0, tx1 = max(0, int(xs.min()) - pad), min(X1 - X0, int(xs.max()) + pad + 1)
    ty0, ty1 = max(0, int(ys.min()) - pad), min(Y1 - Y0, int(ys.max()) + pad + 1)
    patch = gray[Y0:Y1, X0:X1].copy()
    patch[~mask] = 255
    patch = np.ascontiguousarray(patch[ty0:ty1, tx0:tx1])
    lx0, lx1, ly0, ly1 = X0 + tx0, X0 + tx1 - 1, Y0 + ty0, Y0 + ty1 - 1
    return patch, (float(W - 1 - lx1), float(ly0), float(W - 1 - lx0), float(ly1))


def _open_segments(pairs: list) -> dict:
    """`detect_column` 补找开口片用：把本列夹注格按 a／b 行（a＝右行＝半行 1，b＝左行＝半行 0）分行段（被字头大字隔开的各段各算一段），
    给每段首格顶、尾格底和段内格间界 y（列图坐标）。"""
    out: dict = {0: [], 1: []}
    for sub, half in (("a", 1), ("b", 0)):
        cs = sorted((i.bbox for i, _ in pairs if getattr(i, "sub", None) == sub), key=lambda b: b[1])
        if len(cs) < 1:
            continue
        hs = sorted(b[3] - b[1] for b in cs)
        h = max(8.0, hs[len(hs) // 2])
        seg = [cs[0]]
        for b in cs[1:]:
            if b[1] - seg[-1][3] > 0.8 * h:
                out[half].append(_seg_of(seg, h))
                seg = [b]
            else:
                seg.append(b)
        out[half].append(_seg_of(seg, h))
    return out


def _seg_of(seg: list, h: float) -> dict:
    return {"y0": float(seg[0][1]) - 0.1 * h, "y1": float(seg[-1][3]) + 0.1 * h, "c0": float(seg[0][1]), "c1": float(seg[-1][3]), "h": float(h),
            "cuts": [(seg[j][3] + seg[j + 1][1]) / 2.0 for j in range(len(seg) - 1)]}


def _reading_lines(out: list) -> list[tuple[int, int, str, list]]:
    """一页逐列字格按阅读序排成「行」：每列先右行 a 后左行 b；列内被大字格（无 a／b、不在书名框里）隔开的各段各自一对。
    返回 [(列号, 段号, 'a'|'b', [CharRec…按格位序])]。框里的阔格（无 a／b 但在书名框内，如 禮春官 的「禮」）算后面那段 a 行的头。"""
    lines: list[tuple[int, int, str, list]] = []
    for cc in out:
        if not cc.ok:
            continue
        recs = sorted(cc.chars, key=lambda r: (r.slot, r.sub or ""))
        seg, cur = 0, {"a": [], "b": []}
        segs: list[tuple[int, dict]] = []
        for r in recs:
            if not r.sub:
                f = r.in_frame
                if f and f.get("kind") == "shuming":
                    cur["a"].append(r)
                    continue
                segs.append((seg, cur))
                seg, cur = seg + 1, {"a": [], "b": []}
            else:
                cur["a" if r.sub == "a" else "b"].append(r)
        segs.append((seg, cur))
        for sg, d in segs:
            if d["a"]:
                lines.append((cc.col, sg, "a", d["a"]))
            if d["b"]:
                lines.append((cc.col, sg, "b", d["b"]))
    return lines


def link_frames(out: list) -> None:
    """跨小行续框的页级链接（`frame_detect.seam_open`，CV2 2026-12-21）：殿本康熙字典的书名框跨一行时（a 行尾接同列 b 行头，b 行尾接下一列 a 行头）
    被拆在两行里，每行各认成一个框（`group` 按列编、互不相识）。这里按阅读序把「下口开着」的行尾片和紧接着的「上口开着」的下一行行首片接起来：
    给书名框每个片补 `fid`（本页第几个框，续框的各片同号）、`part`（本框第几片，0 起）、`parts`（本框共几片）；只有一头、另一头没找到的片补 `cont`（'next'／'prev'，
    框口开着但没接上，下游可挂待审）。`pos`／`n`／`group` 仍是片内的，不动。"""
    lines = _reading_lines(out)
    pieces: list[list] = []                # 按阅读序的片：[该片各格 CharRec]
    for li, (_c, _s, _sub, recs) in enumerate(lines):
        cur: list = []
        for r in recs:
            f = r.in_frame
            if f and f.get("kind") == "shuming":
                if cur and cur[-1].in_frame.get("group") == f.get("group") and cur[-1].in_frame is not None:
                    cur.append(r)
                    continue
                if cur:
                    pieces.append(cur)
                cur = [r]
            else:
                if cur:
                    pieces.append(cur)
                cur = []
        if cur:
            pieces.append(cur)
    if not pieces:
        return
    # 每个片所在的行号 → 行首片、行尾片
    line_of: dict[int, int] = {}
    for li, (_c, _s, _sub, recs) in enumerate(lines):
        for r in recs:
            line_of[id(r)] = li
    first_piece: dict[int, int] = {}
    last_piece: dict[int, int] = {}
    for pi, pc in enumerate(pieces):
        li = line_of[id(pc[0])]
        recs = lines[li][3]
        if pc[0] is recs[0]:
            first_piece[li] = pi
        if pc[-1] is recs[-1]:
            last_piece[li] = pi
    nxt: dict[int, int] = {}
    for li in range(len(lines) - 1):
        a, b = lines[li], lines[li + 1]
        wrap = (a[0] == b[0] and a[1] == b[1] and a[2] == "a" and b[2] == "b") or (a[0] != b[0] and a[2] == "b" and b[2] == "a")
        if not wrap:
            continue
        pi, qi = last_piece.get(li), first_piece.get(li + 1)
        if pi is None or qi is None:
            continue
        if pieces[pi][-1].in_frame.get("bottom_open") and pieces[qi][0].in_frame.get("top_open"):
            nxt[pi] = qi
    has_prev = set(nxt.values())
    fid = 0
    chain_of: dict[int, tuple[int, int]] = {}
    for pi in range(len(pieces)):
        if pi in has_prev:
            continue
        chain = [pi]
        while chain[-1] in nxt:
            chain.append(nxt[chain[-1]])
        for part, pj in enumerate(chain):
            chain_of[pj] = (fid, part, len(chain))
        fid += 1
    for pi, pc in enumerate(pieces):
        # 框口开合只对行首片的上端、行尾片的下端有意义；片在行中间时量出来的开合是巧合，不留
        li0, li1 = line_of[id(pc[0])], line_of[id(pc[-1])]
        if pc[0] is not lines[li0][3][0]:
            pc[0].in_frame.pop("top_open", None)
            for r in pc:
                r.in_frame.pop("top_open", None)
        if pc[-1] is not lines[li1][3][-1]:
            for r in pc:
                r.in_frame.pop("bottom_open", None)
        f_id, part, parts = chain_of[pi]
        for r in pc:
            r.in_frame["fid"] = f_id
            r.in_frame["part"] = part
            r.in_frame["parts"] = parts
        if parts == 1:
            ends = []
            if pc[0].in_frame.get("top_open") and pc[0] is lines[line_of[id(pc[0])]][3][0]:
                ends.append("prev")
            if pc[-1].in_frame.get("bottom_open") and pc[-1] is lines[line_of[id(pc[-1])]][3][-1]:
                ends.append("next")
            if ends:
                for r in pc:
                    r.in_frame["cont"] = ends if len(ends) > 1 else ends[0]
                # 开口片在本页第一行的头（prev）／最后一行的尾（next）：框接着上一页／下一页，页内接不上；由 manager 按相邻页的 pgedge 跨页合框（cv 不读邻页，产物不依赖邻页）
                edge = [e for e in ends if (e == "prev" and li0 == 0) or (e == "next" and li1 == len(lines) - 1)]
                if edge:
                    for r in pc:
                        r.in_frame["pgedge"] = edge if len(edge) > 1 else edge[0]


def _apply_straddle(ctx: RunContext, page: int, cells: PageCells, out: list, padding_ratio: float) -> None:
    """骑线字（Step3 `straddle_merge` 的格旗）：右列那格换成整字字块、外接框；左列那格记空、不出字块（就地改 `out`）。"""
    recs = {(c.col, r.slot): r for c in out for r in c.chars if not r.sub}
    for cc in cells.columns:
        for cell in cc.cells:
            part = _straddle_partner(cell)
            if part is None or cell.sub:
                continue
            r, lr = recs.get((cc.col, cell.slot)), recs.get(part)
            got = straddle_patch(ctx, page, cells, cc.col, cell.slot, padding_ratio)
            if r is None or got is None:          # 左列那格 Step3 记空了，Step4 多半不发记录（lr 为 None），无需再记
                continue
            patch, box = got
            key = r.patch_key or (cell_key(page, cc.col, cell.slot))
            ctx.cache.put(ctx.book.id, "char_patch", key, _upright(ctx, patch))
            r.patch_key, r.cell_type, r.bbox_page = key, "char", tuple(round(v, 2) for v in box)
            r.width, r.height = float(box[2] - box[0]), float(box[3] - box[1])
            r.cand_variants = []
            r.flags = [f for f in r.flags if f != "lost_patch"] + [f"{STRADDLE_FLAG}{part[0]}:{part[1]}"]
            if lr is not None:
                lr.cell_type, lr.patch_key, lr.cand_variants = "empty", None, []
                lr.flags = [f for f in lr.flags if f != "lost_patch"] + [f"{STRADDLE_INTO_FLAG}{cc.col}:{cell.slot}"]


#: `CellShrinkParams` 序列化去键表（缺省关的开关不进 dump，没开的书 `params_hash` 与加字段之前逐位相同）。
#: 值是 None 才去键（对象开关：开了是个参数对象，`{}` 也算开）。
_DROP_IF_NONE = ("ink_marks", "speck_clean", "frame_strip", "frame_detect")
#: 值为假就去键。
_DROP_IF_OFF = ("frame_line_max_off", "bracket_vline_cut", "inner_frame_only", "inner_frame_local", "inner_frame_keep_cross", "end_frame_refit", "inner_frame_cut", "inner_frame_cross_stop", "inner_frame_clip_pad", "inner_frame_profile", "rebinarize")
#: 2026-12-21 改缺省开的几项：**开着**不进 dump／指纹（指纹随之变，不登 code_equiv）；写 false 才进 dump，重建参数时不会落回缺省开。
_DROP_IF_ON = ("frame_line_grow", "jiazhu_end_halves", "jiazhu_strip_rules",
               "inner_frame_fit2", "inner_frame_snap", "jiazhu_keep_residue", "jiazhu_tail_whole",
               "jiazhu_empty_half", "scratch_empty", "partition_head_keep")
#: 11-30 改缺省开的几项：关着只在算指纹时去键（书层写关＝与改缺省前逐位相同）；普通 dump 留着关的值，重建参数时才不会落回缺省开。
_DROP_IF_OFF_HASHING = ("ink_blob_empty", "end_dash_row", "manual_ink_fit",
                        "frame_band_dense", "frame_line_tail_all", "blank_frame_keep")


def frame_band_placeholder(cells) -> tuple[list, set[int]]:
    """版框带格（row_segment 记空：kind=blank、旗 frame_line、非夹注半格）换回「占位格」，返回 (新格表, 带格 pos 集合)。见 `CellShrinkParams.blank_frame_keep`。

    占位格照 frame_edge_rules 之前那一格的样子：单格→char；夹注列里同一 pos 的左右两半（row_segment 把带格也按 a／b 两半记空）→ 右 jiazhu_a、左 jiazhu_b；
    都带 layout_char（当年表认这一格有字，列端渣格闸不判它空，邻字不被连带判渣）。没有带格时原样返回。"""
    band = {c.pos for c in cells if c.kind == "blank" and "frame_line" in (c.flags or ()) and c.sub is None}
    if not band:
        return list(cells), set()
    out = []
    for pos in sorted({c.pos for c in cells}):
        row = [c for c in cells if c.pos == pos]
        if pos not in band or not all(c.kind == "blank" for c in row):
            out.extend(row)
            continue
        flags = [f for f in (row[0].flags or []) if f != "frame_line"] + ["layout_char"]
        if len(row) == 2:
            right, left = sorted(row, key=lambda c: -c.x0)
            out.append(right.model_copy(update={"kind": "jiazhu_a", "sub": "a", "flags": flags}))
            out.append(left.model_copy(update={"kind": "jiazhu_b", "sub": "b", "flags": flags}))
        else:
            out.extend(c.model_copy(update={"kind": "char", "flags": flags}) for c in row)
    return out, band


#: 开关清理 12-23（CV2）：下面这些原是 `CellShrinkParams` 字段，全库没有一册改过，收成代码常量；退役键登记在 `core/retired_params.py`（写了同值的配置照读不报错、指纹逐位不变）。
MIN_INK_RATIO = 0.01   # 格内墨占比低于此当空格，不出紧框
TAIL_ONE_ABS = True
JIAZHU_FROM_STEP3 = True
LONG_RULE_OUTER_ONLY = True
OWN_INK_TRIM = True


class CellShrinkParams(BaseModel):
    strategy: str = "component_owner"     # | padding_box
    padding_ratio: float = 0.08          # 紧框收好后四周外扩 这个比例×格高（字块留边）
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：改 2e 读到的 char_patch 像素（二值化），下游识别读这个像素；CV0 read-3a 对比有进有退，不是纯修复，不缺省开。**
    rebinarize: bool = False
    """（2026-12-09，缺省关）2e 读列图时先二值化（<128 记 0、其余 255，已两值的不变）：字块 `char_patch` 全是 0／255，
    没有灰边。只动 2e 读到的图，2d 之前仍读灰度（boundary_net 等按灰度训练，整条链二值会让个别格的折线缝丢，见 NOTES）。
    关着不进 dump。"""
    """（2026-12-03，缺省开）框只留本格自己的墨：紧框里的连通墨按**整块**判归属——高≥0.12 格高、质心落在本格行区间之外、整块大半（>70%）在框外的，
    算邻字拖进来的，抹白；框只收被抹的墨探出的那几边、
    各边收缩都不到 0.03 格高的不动；抹后剩余墨不到原来 0.8 的不动。只收不放。
    A/B（cut-2e-frame，本版）：史記 42、汉书 02/26、朱楓林集 1、全唐文 053、脉经 1 变坏 0。"""
    seal_flag: bool = True
    """印章／大片污损遮挡格打 `seal_region` 旗（2026-09-30 L2，overview#318）：判据就是
    `steps/occlusion.page_occluded`（与 seed_admit 入库闸同一入口、同一组默认阈值），**只打标不改几何**——
    框、char/blank、字块一概不动，非遮挡格产物逐字节不变。此前切分完全不知道印章：字块裁得过宽、
    吞进半幅印泥，下游（定字裁决、人审卡）拿不到任何标记。"""
    stain_blank_share: float = 0.12
    """大印（stain）压着的字格，格内成块墨占比 < 此值记空（印的网点，不是字）；0＝关。见 `_mark_stain_share`（CV2 2026-12-25，CV0／CV1 定线：
    殿本／三史／全唐文／史記／后汉书／汉书／三国志 7,119 格真字压印最低 0.148、6 页大印 72 个网点格 <0.12）。"""
    stain_review_share: float = 0.4
    """大印压着的字格，成块墨占比在 [stain_blank_share, 此值) 的只打 `seal_share_low` 旗挂待审，格不动。"""
    frame_guard: bool = True
    """首/末格端区抹「版框横条行」（extractor.mask_frame_bars_outside）。刻本开；现代排印本
    （modern_body.yaml）关——没有版框，列末字的底横会被当框线抹掉（2026-09-15 北行日錄）。"""
    """雙行小注拆哪几格、每格发哪几半，**一律照 Step3**（2026-10-06，overview#436）。此前 extractor 在
    清理后的图块上把 v1 判据（段端收编、桥接）再跑一遍，两步各留一套格位：Step3 记整格、这里拆 a/b
    （#434 vol04 p218c2:13/21），下游用的是这里那套，Step3 的产物就成了错的。关掉 = 旧行为（两套判据
    取并集）。缝位不受影响：两边都认的格仍用这里自己量的缝。"""
    frame_line_max_off: float = 0.0
    """全页框线线位（`extractor.page_frame_line_offsets`）只认离版框这么多格高以内的；0＝不限（缺省，刻本）。
    写本（史記文淵閣本）列尾几列的字脚、列首几列的字头常落在差不多同一高度，线位统计把它们当成第二、三道框线
    （02 册 67 页：离下框 66、88 行各认出一道），列尾「為」的四点、「集」的木字底被当框线抹掉。
    这本书真框线都贴着版框（离框 2 行），设 0.3 就只留真线。列端格剥框线（`strip_frame_line`）也只认这么近的线。"""
    jiazhu_end_halves: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。列首／列尾的雙行小注格剥框渣、曲线切边时左右两半各算（extractor 同名开关）。缺省关＝整格算（刻本旧行为）。
    写本列尾小注两个小字各有字身，整格只认最大连通体，另一半字与之分离的下半截被当框渣抹掉。"""
    jiazhu_strip_rules: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。12-23：按半格线位认出的横条先问共用判据 `bar_rules`，是字自己的横画就不剥（全上古文 020 剥 51 处、47 处是「三」「不」「百」的横）。以下是旧说明，「缺省关」指 12-21 之前。列首／列尾的雙行小注格也剥版框横线（extractor `jiazhu_rules`）。缺省关＝旧行为（刻本）：量得出两行之间缝的
    夹注格不剥横框线（两行小字横画并排连成满宽，会被当线）。开（写本）：照剥，但只认离版框 0.12 格高以内的线
    （`FRAME_LINE_JZ_REACH`；并排的横画离框总有一段）；侧边竖条挪到剥完横框之后剥，列首拐角的竖框才剥得掉
    （史記列首半格顶上框线、外侧竖框留着，SJ r5）。"""

    jiazhu_keep_residue: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。列中（非首尾）的雙行小注格不跑「界行残条」剥离（extractor `strip_rule_residue`；缺省关＝旧行为）。列首尾小注格仍剥
    （汉书 02:159:7、26:57:5 列首 a 半格，不剥会带框渣）。起因：史記 28:38:8:15a「則」，
    右偏旁「刂」是离「貝」8px 的一道短竖（高 0.23 格高、墨 139px），在半格里是最外侧窄跨段，被当磨损界行残条整段抹白，
    字框只剩左半「貝」。夹注格的字本来就小，偏旁常与字身分离；界行残条另有 `strip_side_rule` 等管。"""
    jiazhu_tail_whole: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。段尾单字的雙行小注格（左行是空的）拆 a/b 时，跨中缝的连通体整块归右行，不论少的一侧占多少、伸多深（extractor `jiazhu_tail_whole`）。
    缺省关＝旧行为：少的一侧伸过缝深时照缝切。起因：史記 15:105:4:14a「色」是写在右行的段尾单字、字身宽出右行半格，
    左边 20% 伸过缝被切在框外；左行本来就空，没有「另一行的字被吞进来」的风险。"""
    jiazhu_empty_half: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。Step3 认下的雙行夹注格（`jiazhu_subs`），所发的半边墨都不够（<30 像素）时，照 Step3 的半边号发空格（cell_type=empty），
    不再留整格实例。缺省关＝旧行为：两半都没墨→整格实例原样留着，号是不带 a/b 的「13」，而 Step3 的格叫「13a」，
    字格身份账按 Step3 入账，land 按「13」查就报 UidMissing（后汉书册31 p9 c4 slot13，12-13）。"""
    frame_line_grow: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。列端格剥版框横线时，线行段往上下连着长：覆盖够、跨度不够满宽的毛边行也算线（extractor.strip_frame_line
    `grow`）。缺省关＝旧行为。开（全唐文嘉慶本）：版框粗到 20 行，只有中间几行跨度满宽，毛边当「线外有墨」，
    第 1 列、列首、列尾格的字块整条带着框线，库首选认歪（功→可、明→所；Sheldon 11-03 标 9 格）。"""

    """剥界行／版框竖线（extractor.strip_long_rule）只认贴着图块外沿 LONG_RULE_OUTER 宽以内的一段。缺省关＝旧行为。
    开（全唐文）：单字成列（「制」「敕」）时字缘就是这个字自己，刂 落在字缘外、列首又是列尾，长竖钩连到格底，
    被当拐角框线整条抹掉（009:33:7:5、009:40:4:5，台账 R038）。"""

    inner_frame_cut: bool = True
    """整页拟合双边版框的内框细线，线上和线外的像素在列图上统一抹白，再切字块（seg.frame_line；Sheldon 11-04 定）。
    **2026-11-06 起缺省开**（三套书盘点，Sheldon 定：殿本新图源 vol20–99、史記、全唐文全都开着）；没有双边版框的书写 false
    （北行现代本已在套书缺省里关）。关＝旧行为。开（殿本新图源）：内框细线磨成虚线、紧贴列首列尾的字脚，逐格判「像不像线」认不出碰着字的那一截，
    字块挂着一小截框线（所、祖、八、父的撇脚）。整页外粗框拟得稳，内线与它平行，几十段虚线一起投票定线位和线厚。
    抬头列不抹上框（字本来就写在框外）。本页拟不出可信的线就不动。"""

    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文 053 单开该项：首格 146:7 框下沿多伸 19px 把一粒墨点带进字框（逐格 1 倍原图核过，真变坏，见 ai-team CV2.tsv 备注）；殿本（刻本）、写本文渊阁组层已开且有益，别的书按书层。**
    inner_frame_only: bool = False
    """（跟 inner_frame_cut 一起开）整页拟出内框细线的那一边，列端格不再逐格找框线行剥（extractor strip_frame_line），
    框渣剥离（strip_frame_debris）只剥贴着线（字侧边沿 DEBRIS_LINE_REACH 格高以内）的碎块：线已经抹掉了，
    再按「与字身分离」猜框渣，猜中的多是字的部件。殿本列端评测集 frame-end-crop 切笔 41 格里一半是这类
    （列尾「無」的灬、「李」「本」「講」的脚，列首「三」的上横；开 inner_frame_cut 前后都有）。
    缺省关＝旧行为。A22，2026-11-05。"""

    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文 cut-2e-frame（053）单开该项对同代码全关基线变坏 2 格（053:28:1、053:94:1 列尾，原因未细查）；写本（史記、汉书）有益，文渊阁组层已开，刻本全唐文不适用。**
    inner_frame_keep_cross: bool = False
    """（跟 inner_frame_cut 一起开）抹内框细线时，从字那边连下来、穿过线的笔画留着：线带里某一列上方
    INNER_CROSS_RUN 行起就是成段的墨（笔画压线而来），这一列的墨一直留到这段墨断开为止，不抹。写本字脚常压在内框细线上，
    整条抹掉会切掉字脚一两像素（史記 05:23:7:21「義」、05:35:2:21「軍」、05:83:6:21「何」、05:83:8:21「將」，SJ 11-05）。
    缺省关＝旧行为。"""
    inner_frame_cross_max_w: float = 0.12
    """（inner_frame_keep_cross 开时才用、才进 dump）连成一段的压线列最宽占列宽这么多才留。竖画、点、钩压线是窄的；
    字底一横（「曰」「門」）平躺在线上，整段都连着墨，留下来就是字宽一截线，字块往下伸到线底、读错
    （史記 03:215:8:21「曰」→「里」，SJ 第 13 轮）。0 或负＝不限宽（#1139 的旧行为）。"""
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：与 `inner_frame_clip_pad` 同类的裁外扩：会把压线笔画连墨一起裁掉（史記 42 iou90 0.9706→0.9412）；两个都有反例，不通用。**
    inner_frame_cross_stop: bool = False
    """（跟 inner_frame_keep_cross 一起开）压线笔画只留到**本处线的字侧上沿**，线带里那一截不留（`_local_line_edge`：
    取压线段两侧不压线的像素列上量出的线沿）。旧行为是笔画连同它压着的那一截线一起留到墨断开，紧框就往下伸到线底、框里带进内细框线
    （汉书 02:121:4:21「罰」、02:146:7:21「軍」、02:82:7:21b「師」，Sheldon 11-28 第四版 2e 审页判错；CV2）。
    缺省关＝旧行为，不进 dump。"""
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：A/B 殿本 cut-2e-frame 变坏（iou90 0.8→0.72，01:32:2:tail:21 变成碎块）；对写本（史記、汉书）有益——所以放在文渊阁组层（已开），刻本（殿本）不适用：刻本内框线细而紧贴字脚，裁 padding 会裁到字。**
    inner_frame_clip_pad: bool = False
    """（跟 inner_frame_cut 一起开）紧框外扩（padding）不越过内框线，但**只裁 padding、不裁墨**：下框线抹白起点以下、上框线抹白终点以上的
    部分裁掉，裁到字块自己最外一行墨为止（压线笔画留着的墨不裁）。inner_frame_cross_stop 的「裁外扩」一半会把压线笔画脚连墨一起裁掉
    （史記 42 11 格列首尾笔画脚被裁 6–14px，iou90 0.9706→0.9412），汉书那 2 格好转（02:118:4、02:157:8 列尾）本来只是 padding 伸进线带。
    缺省关＝旧行为，不进 dump。"""
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文 cut-2e-frame（053）单开该项变坏 2 格（053:75:2 列首、053:99:4 列尾）；它本为全唐文 006:121:1 内线波浪起伏而设（S4），该 bench 只覆盖 053；原因未细查，文渊阁组层已开，别的书按书层开。**
    inner_frame_local: bool = False
    """（跟 inner_frame_cut 一起开）整页拟出的内线再逐小段贴到本段的真线上（seg.frame_line.localize_inner_line）：
    外框在页边拐弯、内线波浪起伏时二次曲线跟不上，线心落到外框上沿、内线整段漏抹（全唐文 006:121:1:22「上」挂线，S4）。
    同时内线厚上限随格高放大（seg.frame_line.inner_thick_limit）：高分辨率图源（全唐文格高约 205）内线厚 5–12 行，
    按殿本定的 7 行一半认不出，整页拟不出内线（012:58:1:1「固」、010:166:9:22「歲」）。"""
    inner_frame_profile: bool = True
    """（跟 inner_frame_cut 一起开才有用）小段投票拟不出内线的页，按外框拉直的整宽行墨再找一次
    （seg.frame_line._profile_inner；A22-2，2026-11-05）。殿本新图 10 册下框约两成页（1710 页里 362 页）内线
    磨成点线拟不出，列尾字块整页挂着框线（列端评测集 frame-end-crop 剩下 16 格列尾带框里 10 格是这类）。
    2026-11-06 起与 inner_frame_cut 一起缺省开；关＝旧行为；小段法拟得出的页不变。"""
    inner_frame_fit2: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。（跟 inner_frame_profile 一起开才有用；只下框）整宽法也拟不出内线的页再试一次：线厚上限放到 0.11 格高、
    线位以上几乎整段是墨的像素列（界行、竖画）先剔掉再量（seg.frame_line `profile_fit2`）。殿本新图有的页内线
    印得粗（8–12 行，超过细线上限 7 行），有的磨成点线（峰只有 0.1–0.2，界行和字脚垫的底子就有 0.1），整页拟不出、
    列尾字块挂框线（vol95 下框 220 页里 38 页，补回 16 页；A22，Sheldon 11-08 定修）。缺省关＝旧行为。"""
    inner_frame_snap: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。（跟 inner_frame_cut 一起开）抹内线时沿线的形状往字那边再找线的残边行（在线有墨的像素列上 ≥0.6 也有墨，
    最多 SNAP_REACH 格高；虚线按线自己的虚段比），连着的一起抹（`_snap_rows`）。整页拟的线到单列差几行、线又比中位数厚时，抹白起点
    落在线中间，上半截贴着字脚留下（vol95 p108「前」、p202「著」，vol88 p171、p118）。字脚只占线的一小段；字底一横压线时连着的墨超过补抹上限，一行不补。
    缺省关＝旧行为。"""

    blank_frame_keep: bool = True
    """（2026-12-16，缺省开，GUJI-792 后续）row_segment 记空的版框带格（`kind=blank`＋旗 `frame_line`，`frame_edge_rules`）
    仍作为一格交给 extractor 占位，取完块把这一格的实例丢掉（带格本来就不该出字）。
    记空后若把它整格从格表里拿掉，extractor 的分区会缺一格：① 列首真字的地盘上伸，整条黑带被收进字框
    （新唐书12 110:2「相」框顶 123→56px，被识成「百」，整列丢放行）；② 夹注列的末对按自己的行界从相邻格图块拼成的画布上取半边，
    带格不在了画布少一截，末对 a/b 发不出、只剩一个整宽空壳（新唐书12 105:8「疾」）。占位后两者与记空前逐位一致。
    关着只在算指纹时去键。"""

    """列端渣格闸的孤「一」逃生口加一道不看格高的绝对量判据（extractor `is_end_cell_junk(one_abs=True)`，
    见 `TAIL_ONE_ABS_*`）。缺省关＝旧行为。开（全唐文嘉慶本）：列端格高 205–240px，列尾、列首的「一」只高
    25–32px，过不了按格高算的两道逃生口，被当框渣记空，整列少一字（切分线，2026-11-05）。"""

    ink_blob_empty: bool = True
    """一整团实心墨（墨点、污渍）的格记空，旗 `ink_blob`（extractor `is_ink_blob`，见 `INK_BLOB_*`）。缺省关＝旧行为。
    开（全唐文 S6）：011:68:1:14 是夹在空格里的一团墨，列端渣格闸够不着，被当字（2026-11-05）。"""

    partition_head_keep: bool = True
    """**2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。单字高的连通体只有头上一小截（≤0.25 格高）被格线切进上格、八成以上在下格时，整块归下格（extractor `HEAD_KEEP_*`）。
    缺省关（关着不进 dump）；康熙字典殿本书层写 `partition_head_keep: true` 开（2026-12-09 第3册 37:2「唐」头被切进书名框上沿格）。"""

    scratch_empty: bool = True
    """**2026-12-24 起 scratch／title_bar 都不再记空**（CV0 定）：整格／夹注半格里只剩细长竖条的、或單行小注整格只剩书名框上沿（title_bar）的，一律留框（char）、打旗 `scratch_suspect` 进待审（title_bar 路径 12-24 也改了，真字「三」末笔 024:108:6:2 曾因此丢字）；旗 `scratch_only` 不再产出（旧产物里仍可能有）。开关只管打旗，写 `false` 则两路都按普通字格走、不打旗。
    **2026-12-21 起缺省开**（CV2 扫描：单开关 A/B 与全开对比变坏 0；写 `false` 关，开着不进 dump／指纹）。以下是旧说明，「缺省关」指 12-21 之前。夹注半格里只剩一道细长竖条（划痕、书名框竖线：墨最粗处<0.055 格高且高宽比≥3），或單行小注整格里只有书名框上沿（细、扁、
    撑满整格）的，记空、旗 `scratch_only`（extractor `SCRATCH_*`／`BAR_*`；「一」「二」「○」不算，第3册 KX A/B 校准）。
    缺省关（关着不进 dump，各书产物不过期）；康熙字典殿本书层写 `scratch_empty: true` 开（2026-12-09 第3册 74:2 格4a：
    纸面刮痕斜穿半格，被当字进待审、认成「卜」）。"""

    end_dash_row: bool = True
    """列首／列尾格端区里成排的虚线短划（写本内框细线印成一串短划、整页拟不出内线的页）整排抹白
    （extractor `strip_dash_row`）。缺省关＝旧行为。开（史記）：短划两三段连成一截过不了框渣剥离的面积闸、或字的勾
    越过虚线往下伸，短划整排留下，紧框横着拉宽去圈它（cut-frame 42:43:5「宗」、42:27:5「事」；CV2 11-27）。"""

    frame_band_dense: bool = True
    """列尾／列首按版框提示定框带内缘时，往字那边只延密行（行墨 ≥ grid_segment.FRAME_ROW_T）
    （extractor `frame_band_inner(dense_walk=True)`）。缺省开（2026-12-03 起；书层写 false＝旧行为）：旧行为是行墨过第二档、又有一段长横的行也延，
    字脚粘在粗版框上（四周單邊、墨重的刻本）时字脚几行被当框带，条带在字里截断、底笔切掉
    （朱楓林集 cut-frame 71:3:20「愈」、72:6:20「地」；CV2 11-30）。"""

    frame_line_tail_all: bool = True
    """列端格剥框线（extractor `strip_frame_line`）判「线外有墨」时数到图块端、不只数到下一段线行
    （`tail_all=True`）。缺省开（2026-12-03 起；书层写 false＝旧行为）：旧行为是字里挨着的两三行宽横（「德」心的卧钩与点）被认成两段线，前一段线外只数到后一段、
    几乎没墨，连同下面整个部件抹掉（朱楓林集 cut-frame 85:9:20「德」切掉 29 行；CV2 11-30）。"""

    manual_ink_fit: bool = True
    """人工定框列（Step3 `manual_cells`，格级钉子）每格先在框内收到墨迹、再外扩 padding，框外的像素抹白
    （`_manual_fit_crop`）。缺省关＝旧行为（按框外扩 padding 直接裁）。开（史記）：正文定框多是满宽、上下相接的
    网格框，外扩的 padding 带进上下邻字，图块认错（08:124:5 连续 7 字、04:122:1、10:2:6；SJ 11-10 报）。
    2026-12-03 起缺省开（只作用于人钉定框列，其它列不动；史記、全唐文、脉经、朱楓林集、汉书 A/B 变坏 0）；书层写 `manual_ink_fit: false` 关，关时不进参数哈希。"""

    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文 cut-2e-frame（053）变坏 1 格（053:146:4 列首，好转 1）、史記有 3 格吞墨点的反例；只对殿本（刻本，字脚被 2a 削框连带削掉）有益，留殿本／朱楓林集书层。**
    end_frame_refit: bool = False
    """列首／列尾字框在原图上贴内框线重收（`_apply_end_refit`→`refit_end_box`，CV2 11-30）。缺省关＝旧行为。
    开（殿本）：从字那一端往外找内框线，字脚被 2a 削框连带削掉的补回（「儲」「幾」「尾」「書」）、字与线之间有空行而外扩框压过线的
    收到空行（「傳」「瑢」）、列窗外字头的点补进框（「主」）；改了的格旗 `end_refit:<feet|clip|head>`、字块换成原图上裁的那块。
    找不到线或没什么要改的格不动（cut-frame 0.4.1 殿本 25 格只动人判坏的 7 格，脉经 36 格不动）。"""
    ink_trim: InkTrimParams | None = Field(default_factory=InkTrimParams)
    """按字形条件浅修字框（CV2 2026-11-30，shrink-ink 新金标）：框边孤立小墨点（`speck_px`，不细长、不是字头居中的點）不算字，
    墨点那一截空白收掉；原图上最外一条没墨的边才往里收（收到离墨 `keep_px`、最多 `max_px`），笔画贴边的边不动。
    缺省框贴着墨（keep_px 0，Sheldon 11-29 定不留 2px 边）。只改 `bbox_page`／宽高，字块不动（仍留 TIGHT_MARGIN）。
    2026-11-30 起缺省开（CV2 切字开关盘点，六书按版式 A/B）；书层写 `ink_trim: false` 关（全唐文；**不能写 null**：册配置 params 里的 null 是「删键、回落缺省」，会落回缺省开），关时不进参数哈希。判据见 `InkTrimParams`、`ink_trim_box`。"""
    side_rule_trim: SideRuleTrimParams | None = Field(default_factory=SideRuleTrimParams)
    """字框左右边带进的界行／版框竖线：收到线内沿再贴墨（CV2 2026-12-02，Sheldon 定「2b 之后的字框不应带左右边框，1px 也算」；
    金标 dataset `char-segmentation/cut-lr-frame`，bench `cut-lr-frame`）。只改 `bbox_page`／宽，字块不动，改了的格打旗 `side_rule_trim`。
    缺省开；书层写 `side_rule_trim: false` 关（不能写 null，同 `ink_trim`），关时不进参数哈希。判据见 `SideRuleTrimParams`、`side_rule_trim_box`。"""
    end_rule_trim: EndRuleTrimParams | None = Field(default_factory=EndRuleTrimParams)
    """列首／列尾字框剥上下版框线（CV2 2026-12-02，Sheldon 定「带框」1px 也算）：在列端那条边附近认出版框横线所在的行
    （整列宽开窗、去竖笔、连虚线断口、只认长横段且伸出本列两侧），框里从列端那条边连进来的线行收掉、再贴墨；
    穿线的笔画（越过内框的勾）连着字的就不收。只改列端那一边的 `bbox_page`／宽高，字块不动；印章压着的格、骑线字不收。
    在 `ink_trim` 之前跑。缺省开；书层写 `end_rule_trim: false` 关（**不能写 null**，同 `ink_trim`），关时不进参数哈希。
    判据见 `seg.end_rule`。"""
    speck_clean: SpeckCleanParams | None = None
    """字格背景污点去噪（CV2 2026-11-30）：出字块前把与字身不连通、离字身够远的小墨点（纸面污点、大印印泥碎点）抹白，
    只改 `char_patch`（3a 读的图），格框、`bbox_page`、`ink_ratio` 都不动。判据见 `SpeckCleanParams`、`speck_clean_mask`。
    走 `_extract_column`（逐列抽字与 `render` 再生两条路一致）；骑线字、列端重收、职名列、试切候选字块不擦。
    缺省 None＝关，不进 dump；按书开。"""
    patch_line_erase: PatchLineEraseParams | None = Field(default_factory=PatchLineEraseParams)
    """字块里版框线残渣擦除（CV2 2026-12-17，T3 带框线，用户 12-16 定「在 char_patch 层切掉框线」；2026-12-21 起缺省开）：与字身不连通、贴在字块上／下边的扁平细条
    抹白，只改 `char_patch`，格框、`bbox_page` 不动；连着字笔画的、整块只有一条横的（「一」）一概不动。走 `_extract_column`（逐列抽字与 `render` 再生两条路一致），
    在 `speck_clean` 之后、`frame_detect`／`frame_strip` 之前。量法与数字见 `seg.patch_line`。书层写 `patch_line_erase: false` 关。"""
    frame_strip: FrameStripParams | None = None
    """字块里圈框／方框剥除（CV2 2026-12-08，KX 康熙字典殿本）：圆圈包大字、八角／圆角方框包小字，把框的像素抹白，只改 `char_patch`，
    格框、`bbox_page` 不动；与字连成一块的框不动。走 `_extract_column`（逐列抽字与 `render` 再生两条路一致）。判据见 `seg.frame_strip`。
    缺省 None＝关，不进 dump；按书开（版式差异大，康熙字典殿本书层写 `frame_strip: {}` 开）。"""
    frame_detect: FrameDetectParams | None = None
    """整列图上先找整个框再按轮廓抹线（CV2 2026-12-10，接 KX 康熙字典殿本带框字研究）：八角书名框（跨 2–5 小行格）、字头圈；
    抹框线自己的像素，只改 `char_patch`，格框、`bbox_page` 不动；框内格写 `CharRec.in_frame`（kind／group／pos／n）并**跳过逐格 `frame_strip`**
    （避免重复剥伤字），框外格仍走 `frame_strip` 兜底。框内须全是夹注格（字头大字、版框边空框不收）。判据见 `seg.frame_detect`。
    走 `_extract_column`（逐列抽字与 `render` 再生两条路一致）。缺省 None＝关，不进 dump、产物无 `in_frame` 键，逐字节不变；按书开（殿本书层写 `frame_detect: {}`）。"""
    manual_fit_clamp: bool = False
    """`manual_ink_fit` 开着时，人钉框上下与同行邻钉框紧贴（间隙 ≤1.5px）的那一侧，跨框笔画不许伸出（`_manual_fit_crop_ex(clamp_v)`）。缺省关＝旧行为，
    不进参数哈希。起因：脉经 2:35:2 钉框首尾相接（切缝人定），跨框块带着邻字的上下笔，产物框压进邻格 11–27px（MJ 12-21，格 2/3/5/14 与邻格重叠）；
    开后该页该列重叠 0。紧贴的邻钉框就是人定的字间切缝，伸过去的是邻字的笔画。"""
    manual_ink_fit_foreign: bool = True
    """`manual_ink_fit` 开着时再把**框内的邻字残笔**抹白（`_manual_fit_crop(drop_foreign=True)`）：框外扩 0.3 倍框高宽的窗口里，
    一块连通墨在框内的不到三成（`_FOREIGN_IN_MAX`），就算邻字的笔画，它落在框内的那截抹白、不撑墨框（框内墨被抹得只剩不到两成时整格不抹）。
    缺省关＝旧行为（只抹框外，框内的邻字残笔留在图块里）。开（脉经，CV2 2026-11-29）：钉子切缝贴着邻字，
    邻字出锋伸进本框，44:4「上」头上带着「羮」的撇捺读成「主」、13:3「平」底下带「夏」的首横、7:8「外」顶上带「在」的竖尾。
    只管人钉的格；YOLO 备选表整列（`alt_cells` 旗）不抹：备选格界贴字，13:2「曰」底横连着下字「善」被当残笔抹掉读成「目」。"""

    ink_marks: InkMarkParams | None = None
    """格级墨迹记号（CV2 2026-11-28，朱楓林集 MBJ 报）：按原图上字框里的墨给字格打旗，下游 seed_admit `ink_marks` 据旗判非字。
    `ink_seal`（藏书印：宽 ≥ seal_w×参考字宽且墨比 ≥ seal_ink，或面积 ≤ frag_px 的碎块 ≥ frag_n 个——框线印的印文碎）、
    `ink_speck`（墨点：墨量 < speck_ink×参考字宽²且宽高比 < speck_aspect，扁的「一」不中）。参考字宽 `char_w`（px）不写就取本页正文字框宽中位数。
    只打旗、不改框与字块。缺省 None＝关，不进 dump。判据与阈值见 `InkMarkParams`、`ink_mark_flags`。"""

    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只康熙字典（殿本）有〔〕书名框；别的书没有这种长竖边，开了也无用，反而让每页 `_extract_column` 多读一次 column_windows（free／现代套书没有这个产物）。放康熙字典书层（已开）。**
    bracket_vline_cut: bool = False
    """书名框长竖边切格前抹白（extractor `bracket_vline_mask`，KX 12-08）。缺省关＝旧行为。开（殿本康熙字典）：
    引书名〔廣韻〕〔宋史高宗紀〕套细线框，竖边跨 2–4 字、夹在两行小注之间，切完落在 a 格左缘／b 格右缘
    （第 3 册字块外缘带竖线 4318／23051 格）。只认 ≥1.3 格高、线宽 ≤ 半页宽 0.26%（≈5px）的细竖线；单格框、拐角钩子、圆圈不管。"""

    @field_validator("ink_trim", "end_rule_trim", "side_rule_trim", "patch_line_erase", mode="before")
    @classmethod
    def _ink_trim_false_is_off(cls, v):
        """书层写 `ink_trim: false`／`end_rule_trim: false`／`patch_line_erase: false` 关（缺省开）。"""
        return None if v is False else v

    @model_serializer(mode="wrap")
    def _drop_off_switches(self, handler, info):
        """缺省关的开关不进 dump：没开的书 `params_hash` 与加字段之前逐位相同。
        `DEFAULT_ON` 里 2026-11-30 改缺省开的几项：关着时只在算指纹时去键（书层写关＝与改缺省前逐位相同）；
        普通 dump 留着关的值，重建参数时才不会落回缺省开。"""
        d = handler(self)
        hashing = bool((info.context or {}).get("hash"))
        if not isinstance(d, dict):
            return d
        for k in _DROP_IF_NONE:
            if getattr(self, k) is None:
                d.pop(k, None)
        for k in ("ink_trim", "end_rule_trim", "side_rule_trim", "patch_line_erase"):
            if getattr(self, k) is None:
                if hashing:
                    d.pop(k, None)
                else:
                    d[k] = False               # 普通 dump 写 false 不写 null：null 叠配置时是删键、会落回缺省开
        for k in _DROP_IF_OFF:
            if not getattr(self, k):
                d.pop(k, None)
        for k in _DROP_IF_ON:
            if getattr(self, k):
                d.pop(k, None)
        if hashing:
            for k in _DROP_IF_OFF_HASHING:
                if not getattr(self, k):
                    d.pop(k, None)
        sr_ = d.get("side_rule_trim")
        if isinstance(sr_, dict) and sr_.get("lost_bar") == 2.0:
            sr_.pop("lost_bar", None)       # 缺省（开）不进 dump／哈希；写 0 关时进
        if isinstance(sr_, dict) and not sr_.get("max_comp_w"):
            sr_.pop("max_comp_w", None)
        er_ = d.get("end_rule_trim")
        if isinstance(er_, dict) and not er_.get("ext_top"):
            er_.pop("ext_top", None)       # 缺省关，关时不进 dump／哈希（逐位同加字段之前）
            er_.pop("ext_gap", None)
        if not self.inner_frame_keep_cross:
            d.pop("inner_frame_cross_max_w", None)
        if not self.manual_ink_fit or (not self.manual_ink_fit_foreign and hashing):
            d.pop("manual_ink_fit_foreign", None)   # 只在 manual_ink_fit 开着时起作用
        if not (self.manual_ink_fit and self.manual_fit_clamp):
            d.pop("manual_fit_clamp", None)         # 缺省关，关时不进 dump／哈希（逐位同加字段之前）
        if self.manual_ink_fit:
            # 开了的书改裁法要重切：算法修订号进 dump，只让开了的书判过期（关着的书 dump 不变，代码改动登 code_equiv）。
            # 2：跨框笔画大半在框内的整块留下（_manual_fit_crop，SJ cv #1410）
            # 3：产物 bbox_page 贴墨（不含 padding 外扩；12-07 脉经 6:31:2:20 外扩框压版框黑带），字块仍带 padding
            d["manual_ink_fit_rev"] = MANUAL_INK_FIT_REV
        return d


def _upright(ctx: RunContext, patch):
    """字块转回正。

    横排书在 `RunContext.raw_page` 入口整页顺时针转了 90°（三模式方案 §三），
    列图与格坐标都在读序空间——**但字块必须是正的**：Step5 之后（库匹配、
    OCR、字形库、人裁审查页）全都假设 `char_patch` 是端正的字。
    方案 §三 的落地表第三行写的就是这件事，2026-09-15 补上。

    没有它的后果不是难看：OCR 把躺着的「曹」读成「量」「聯」「海」，
    字形库存进去的也是躺着的字，跨书永远配不上。
    """
    if patch is None or getattr(patch, "size", 0) == 0:
        return patch
    if getattr(ctx.book, "writing_mode", "vertical-rl") != "horizontal-tb":
        return patch
    return np.rot90(patch, 1).copy()      # 入口转了 -1（顺时针），这里转回来


#: 抬头位（slot < 1）里「矮而满宽」的紧框是版框线，不是字（2026-09-25）。
#: 雙邊版框的外框线落在列窗里，Step3 给它开了一个抬头格，Step4 就把那条线当字框收了进来，
#: 一路送进识别。vol02 全书 29 个抬头位字框里 12 个是这种线（高 12–35px、宽 0.6 列以上），
#: 真抬头字（御/聖/易/厚…）高全在 97px 以上。门槛取 0.4 格高：抬头位出现「一」这类扁字
#: 在这套书里不存在（抬头是给御/聖/皇/天这些字的）。
FRAME_BAR_MAX_H = 0.4
FRAME_BAR_MIN_W = 0.6


FRAME_BAR_TOP = 0.15
"""首格（slot 1）也收框线（2026-09-26，用户定）：上边框线落在列首第一格里（vol02 p58c4、p113c9），
同样是矮而满宽，但首格可能真有扁字，所以多一条——紧框贴着格顶（≤ 这么多格高）。「一」作首字时
居中，不贴顶。四册全书按这三条筛只中 vol02 这 2 格，全是框线。"""


INNER_INK_THRESHOLD = 128
"""拟内框线用的墨阈值（同 extractor.BINARY_THRESHOLD_PATCH）。"""
INNER_CUT_MARGIN = 1
"""内框线朝字那边的边沿再往里多抹这么多行（线心、线厚是整页中位数，单列差一两像素）。"""


def _col_y_for_page_y(mapper: ColumnMapper, x: float, y_guess: float, line) -> float:
    """列图第 x 列上，原图 y 正好落在内框线字侧边沿的那个列图 y（射影近似线性，牛顿三步）。"""
    y = float(y_guess)
    for _ in range(3):
        xt, yp = mapper.to_page_tl(x, y)          # 原图左上原点
        _xt2, yp2 = mapper.to_page_tl(x, y + 1.0)
        dy = yp2 - yp
        if abs(dy) < 1e-6:
            break
        target = float(line.text_edge(xt))
        y += (target - yp) / dy
    return y


INNER_CROSS_RUN = 3
"""inner_frame_keep_cross：线带字侧边沿外（字那边）连着这么多行都是墨，才算笔画压线而来。线本身的毛边在拟合边沿外至多一两行。"""


INNER_CROSS_TALL = 10
"""inner_frame_cross_max_w 开（>0）时，压线列还要往字那边连着这么多行墨（≥ INNER_MAX_THICK＋INNER_CROSS_RUN）才算笔画：
整页拟合的线位落到单列上会偏几行，偏高时线本身就有几行在字侧边沿外，3 行判据在线的断段上也成立，
留下一截与字不相连的线头，字块往下伸到线（史記 06:61:5:21「旅」、07:8:1:21「令」、10:106:4:21「一」，SJ 第 13 轮）。"""


def _cross_cols(ink: np.ndarray, yc: np.ndarray, side: str, max_w_frac: float) -> np.ndarray:
    """keep_cross 要留墨的列：字侧边沿外连 INNER_CROSS_RUN 行墨。`max_w_frac` > 0 时再要连 INNER_CROSS_TALL 行
    （笔画，不是线的毛边），且连成的段不宽于 `max_w_frac` 列宽（竖画、点、钩，不是平躺在线上的字底一横）；≤0 是 #1139 的旧判据。"""
    h, w = ink.shape[:2]
    run = INNER_CROSS_RUN if max_w_frac <= 0 else INNER_CROSS_TALL
    hit = np.zeros(w, dtype=bool)
    for x in range(w):
        if side == "bottom":
            y0 = max(0, int(np.ceil(yc[x])) - INNER_CUT_MARGIN)
            hit[x] = run <= y0 < h and bool(ink[y0 - run:y0, x].all())
        else:
            y1 = min(h, int(np.floor(yc[x])) + INNER_CUT_MARGIN + 1)
            hit[x] = 0 < y1 and y1 + run <= h and bool(ink[y1:y1 + run, x].all())
    if max_w_frac <= 0:
        return hit
    max_w = max(1, int(round(max_w_frac * w)))
    x = 0
    while x < w:
        if not hit[x]:
            x += 1
            continue
        e = x
        while e < w and hit[e]:
            e += 1
        if e - x > max_w:
            hit[x:e] = False
        x = e
    return hit


LINE_EDGE_SPAN = 12
"""inner_frame_cross_stop：压线段两侧各往外看这么多个不压线的像素列量线沿。"""


def _local_line_edge(ink: np.ndarray, yc: np.ndarray, cross: np.ndarray, x0: int, x1: int, side: str) -> int | None:
    """压线段 [x0, x1) 处内框线的字侧沿（side＝bottom 时是线顶行、top 时是线底行）：在段两侧 LINE_EDGE_SPAN 列内
    不压线的像素列上，从拟合线位附近（±INNER_MAX_THICK）找到线的墨，再往字那边走到墨断开；取中位数。量到的不足 3 列返回 None。"""
    from ..seg.frame_line import INNER_MAX_THICK
    h, w = ink.shape[:2]
    edges = []
    for x in list(range(max(0, x0 - LINE_EDGE_SPAN), x0)) + list(range(x1, min(w, x1 + LINE_EDGE_SPAN))):
        if cross[x]:
            continue
        yf = int(round(float(yc[x])))
        hits = [y for y in range(yf - INNER_MAX_THICK, yf + INNER_MAX_THICK + 1) if 0 <= y < h and ink[y, x]]
        if not hits:
            continue
        if side == "bottom":
            y = min(hits)
            while y - 1 >= 0 and ink[y - 1, x] and yf - y < 2 * INNER_MAX_THICK:
                y -= 1
        else:
            y = max(hits)
            while y + 1 < h and ink[y + 1, x] and y - yf < 2 * INNER_MAX_THICK:
                y += 1
        edges.append(y)
    if len(edges) < 3:
        return None
    return int(np.median(edges))


def _snap_rows(ink: np.ndarray, start: np.ndarray, step: int, reach: int) -> int:
    """`cut_inner_frame` 的 inner_frame_snap：从各像素列的抹白起点 `start` 往字那边（`step`＝-1 往上、+1 往下）
    逐行看（沿拟合线的形状）。线本身的像素列 L＝起点往线外 SNAP_LINE_ROWS 行里有墨的列（虚线只有一段段）；
    这一行在 L 上有墨的占 L 的 SNAP_COV 以上、L 自己至少占列宽 SNAP_L_MIN，就算线的残边，连着几行返回几（最多 `reach`）。
    字脚压线只占 L 的一小段，字底一横不在线的虚段之间，挡在外面。"""
    h, w = ink.shape
    xs = np.arange(w)

    def _row(ys):
        ok = (ys >= 0) & (ys < h)
        row = np.zeros(w, bool)
        row[ok] = ink[ys[ok], xs[ok]]
        return row, ok
    line = np.zeros(w, bool)
    for j in range(SNAP_LINE_ROWS):
        line |= _row(start - step * j)[0]
    if line.sum() < SNAP_L_MIN * w:
        return 0
    n = 0
    for k in range(1, reach + 2):
        row, ok = _row(start + step * k)
        if ok.sum() < 0.8 * w or (row & line).sum() < SNAP_COV * line.sum():
            break
        n = k
    # 过了 reach 还没断：是压在线上的一道粗横画（字底一横），不是线的残边，一行不补
    return 0 if n > reach else n


SNAP_COV, SNAP_L_MIN, SNAP_LINE_ROWS = 0.6, 0.3, 3
"""inner_frame_snap：线的像素列 L（起点往线外 SNAP_LINE_ROWS 行有墨的列）至少占列宽 SNAP_L_MIN；残边行在 L 上有墨的占 L 至少 SNAP_COV。"""
SNAP_REACH = 0.035       # inner_frame_snap 最多往字那边多抹这么多格高（殿本 4 行；字底一横 5 行起就整段不补，vol95 p82「盛」）


def _snap_reach(p, period) -> int:
    """inner_frame_snap 开时最多补抹几行（SNAP_REACH 格高，至少 2）；关着 0。"""
    if not getattr(p, "inner_frame_snap", False) or not period:
        return 0
    return max(2, int(np.ceil(SNAP_REACH * float(period))))


def cut_inner_frame(img: np.ndarray, mapper: ColumnMapper, inner: dict, raised: bool = False,
                    keep_cross: bool = False, cross_max_w: float = 0.0, snap: int = 0,
                    cross_stop: bool = False, edges_out: dict | None = None) -> np.ndarray:
    """列图上把内框细线（`inner` 里的整页拟合）连同线外抹白：下框线字侧边沿往下、上框线字侧边沿往上。
    抬头列（`raised`）不动上框：抬头字本来就写在框外。
    `keep_cross`（inner_frame_keep_cross）：穿过线的笔画留着——字侧边沿外连着 INNER_CROSS_RUN 行墨的那一列，
    从抹白起点往线外留到这段墨断开为止（笔画连同它压着的那一截线）；连成的段宽过 `cross_max_w` 列宽的不留（字底一横）。
    `cross_stop`（inner_frame_cross_stop）：压线列改成只留到本处线的字侧沿（`_local_line_edge`），线带里那一截照抹。
    `edges_out`：给了就按边写进抹白起点的中位数（bottom＝抹白第一行，top＝抹白最后一行＋1），供紧框裁外扩用。"""
    h, w = img.shape[:2]
    out = None
    xs = np.array([0.0, (w - 1) / 2.0, w - 1.0])
    for side, line in inner.items():
        if side == "top" and raised:
            continue
        guess = h - 1.0 if side == "bottom" else 0.0
        ys = np.array([_col_y_for_page_y(mapper, float(x), guess, line) for x in xs])
        yc = np.interp(np.arange(w), xs, ys)
        if out is None:
            out = img.copy()
        ink = img < INNER_INK_THRESHOLD
        cross = _cross_cols(ink, yc, side, cross_max_w) if keep_cross else None
        if snap > 0:
            # 整页拟的线到这一列差几行、线又比中位数厚时，抹白起点落在线中间，上半截贴着字脚留下（vol95 p108「前」、p202「著」）：
            # 沿线的形状往字那边再找满宽的残边行，连着的一起抹
            st = (np.ceil(yc).astype(int) - INNER_CUT_MARGIN) if side == "bottom" else \
                (np.floor(yc).astype(int) + INNER_CUT_MARGIN)
            k = _snap_rows(ink, st, -1 if side == "bottom" else 1, snap)
            yc = yc - k if side == "bottom" else yc + k
        stop = {}
        if cross is not None and cross_stop:
            x = 0
            while x < w:
                if not cross[x]:
                    x += 1
                    continue
                e = x
                while e < w and cross[e]:
                    e += 1
                edge = _local_line_edge(ink, yc, cross, x, e, side)
                if edge is not None:
                    for xx in range(x, e):
                        stop[xx] = edge
                x = e
        starts = []
        for x in range(w):
            if side == "bottom":
                y0 = int(np.ceil(yc[x])) - INNER_CUT_MARGIN
                if y0 < h:
                    y0 = max(0, y0)
                    if x in stop:
                        y0 = max(0, stop[x])
                    elif cross is not None and cross[x]:
                        while y0 < h and ink[y0, x]:
                            y0 += 1
                    out[y0:, x] = 255
                    starts.append(y0)
            else:
                y1 = int(np.floor(yc[x])) + INNER_CUT_MARGIN + 1
                if y1 > 0:
                    y1 = min(h, y1)
                    if x in stop:
                        y1 = min(h, stop[x] + 1)
                    elif cross is not None and cross[x]:
                        while y1 > 0 and ink[y1 - 1, x]:
                            y1 -= 1
                    out[:y1, x] = 255
                    starts.append(y1)
        if edges_out is not None and starts:
            edges_out[side] = int(np.median(starts))
    return img if out is None else out


def clip_box_to_inner(bbox: tuple, patch, edges: dict, pad_only: bool = False):
    """inner_frame_cross_stop：紧框外扩（padding）不越过内框线——下框线抹白起点以下、上框线抹白终点以上的部分裁掉，
    字块同步裁掉那几行（那几行在列图上本来就抹白了）。坐标是列图坐标 (x0, y0, x1, y1)。"""
    x0, y0, x1, y1 = bbox
    top, bot = edges.get("top"), edges.get("bottom")
    if pad_only and patch is not None and getattr(patch, "size", 0) > 0:
        # 只裁 padding：不越过字块自己最外一行墨（压线笔画留着的墨不裁）
        rows = np.where((patch < INNER_INK_THRESHOLD).reshape(patch.shape[0], -1).any(axis=1))[0]
        if rows.size:
            ink_top, ink_bot = y0 + int(rows[0]), y0 + int(rows[-1]) + 1
            if top is not None:
                top = min(top, ink_top)
            if bot is not None:
                bot = max(bot, ink_bot)
    cut_top = int(round(top - y0)) if top is not None and y0 < top < y1 else 0
    cut_bot = int(round(y1 - bot)) if bot is not None and y0 < bot < y1 else 0
    if not (cut_top or cut_bot):
        return bbox, patch
    if patch is not None and getattr(patch, "size", 0) > 0:
        hgt = patch.shape[0]
        patch = patch[min(cut_top, hgt - 1):max(min(cut_top, hgt - 1) + 1, hgt - cut_bot)]
    return (x0, y0 + cut_top, x1, y1 - cut_bot), patch


RESTORE_LINE_COV = 0.7
"""restore_trimmed_ends：补回前在拟合线位附近（±INNER_MAX_THICK）找本列的线——行墨占文字带这么多以上的行算线，
补回只从它之下开始。整页拟合的线位落到单列上会差几行（vol95 p170 c8 线比拟合低 5 行），不重找就把线补回来。
字顶横画的行墨占文字带 ≤0.5（「考」「言」）。"""


def restore_trimmed_ends(img: np.ndarray, raw: np.ndarray, wrec, inner: dict, mapper: ColumnMapper) -> np.ndarray:
    """inner_frame_only：Step2 削掉的列首／列尾行（`trim_top`/`trim_bottom`）在文字带里从去噪列图 `column_raw` 补回来。

    整页拟出了内框细线，线和线外随后由 `cut_inner_frame` 抹白；Step2 按单列投影削框，把贴着框的字顶横画
    当成框条整段削掉（e 档「薄高墨 → 低平底」：「考」「言」「素」的顶横后面是几笔细竖）。
    d 档（空白后一条薄线）削的是干净的线，不补：磨损成虚线的线行墨不到 RESTORE_LINE_COV，补回来就是一串框渣（vol18 p24 c8）。
    补的范围从本列的线（`RESTORE_LINE_COV`）之下起。抬头列不补上端（不抹上框）。文字带外照旧白（Step2 抹界行的口径）。"""
    from ..seg.frame_line import INNER_MAX_THICK
    if raw is None or raw.shape != img.shape or not wrec.band:
        return img
    b0, b1 = (int(v) for v in wrec.band)
    if b1 - b0 < 4:
        return img
    raised = bool(wrec.raised or wrec.head_raise_inner_y)
    h, w = img.shape[:2]
    out = img
    for side, trim in (("top", wrec.trim_top), ("bottom", wrec.trim_bottom)):
        px = int(trim.px) if trim is not None else 0
        if side not in inner or px <= 0 or (side == "top" and raised) or str(trim.case)[:1] == "d":
            continue
        guess = h - 1.0 if side == "bottom" else 0.0
        ys = [_col_y_for_page_y(mapper, float(x), guess, inner[side]) for x in (0.0, (w - 1) / 2.0, w - 1.0)]
        r_img = raw if side == "top" else raw[::-1]
        edge = max(ys) if side == "top" else (h - 1.0) - min(ys)       # 离这一端的行数
        px = min(px, h)
        cov = (r_img[:px, b0:b1] < INNER_INK_THRESHOLD).mean(axis=1)
        win = min(px, int(np.ceil(edge)) + INNER_MAX_THICK + 2)
        hit = np.nonzero(cov[:max(0, win)] >= RESTORE_LINE_COV)[0]
        start = int(hit[-1]) + 2 if hit.size else 0
        if start >= px:
            continue
        if out is img:
            out = img.copy()
        rows = slice(start, px) if side == "top" else slice(h - px, h - start)
        out[rows, b0:b1] = np.minimum(out[rows, b0:b1], raw[rows, b0:b1])
    return out


# ── 列首／列尾字框贴内框线重收（end_frame_refit）──────────────────────────
#: 列首／列尾字框按原图贴内框线重收（cell_shrink `end_frame_refit`，CV2 2026-11-30）。
#:
#: 殿本列端字的三种框错（cut-frame 0.4.1，Sheldon 11-29 人审坏 7 格、重画框确认）：
#:
#: 1. **字脚被 2a 削框连带削掉**（10:8「儲」、25:6「幾」、25:8「尾」、32:4「書」）：字脚贴着内框细线，column_warp 按单列投影削框
#:    （`trim_bottom`）把字脚和线一起削了，列图上字底少一截，紧框切笔。
#: 2. **外扩留白压过内框线**（87:4「瑢」、129:2「傳」）：字底离线只有几像素，紧框外扩 `padding_ratio`×格高，框底伸进线里。
#: 3. **列窗顶切掉字头的点**（85:8「主」）：整页没拟出上内框线，列窗从「主」的长横起，上面的点落在列窗外。
#:
#: 做法都在原图（读序空间，`ctx.raw_page`）上：在本格四边形（`quad_page`）的列宽里，从字的那一端往外找内框线
#: （整行墨占列宽 ≥ `END_LINE_COV`、连着 ≥ `END_LINE_MIN_ROWS` 行）；字身到线之间的墨，连着字身的（字脚）或离线有空、
#: 落在字宽里的小块（点）补进来；框外扩后不越过线。找不到线、或没什么可补也不越线，就不动这一格。
#: 纯函数，不读产物；坐标：入参出参的框都是 `[x0, y0, x1, y1]`，x 右上原点（同 `CharRec.bbox_page`）。
END_INK_T = 128
END_LINE_COV = 0.85        # 线行：墨占本格列宽的比例（字底长横占 0.6–0.8，殿本内框细线 0.9 以上）
END_DOT_LINE_COV = 0.25   # 虚线行：墨占列宽下限（另要两头有墨、断成几段）
END_EDGE_FRAC = 0.08      # 「列宽两头」各取这么宽
END_DOT_RUNS = 3          # 虚线行至少断成这么多段
END_FRINGE_COV = 0.5      # 线行往字那边连着的毛边行（墨占列宽 ≥ 这个）算线
END_BLANK_COV = 0.02      # 字与线之间的空行
END_TOUCH_EXT = 2         # 字脚压到线上：框下沿到线沿再进这么多行（人画框的口径）
END_CLIP_MIN = 3          # 框越过字与线之间的空行这么多像素以上才收（1–2px 是贴线框，不动）
END_CLIP_LOOSE = 0.001    # 要收掉的那截（空行到线之间、原框宽里）墨像素 ≥ 格高² 的这个比例就不收：框里罩着离群的墨（史記 42:99:2「年」头上那一点，金标算进框）
END_LINE_MIN_ROWS = 3      # 线至少这么多行连着（≥0.5 列宽的行算连着）
END_REACH = 0.45           # 从字身端往外找线，最远这么多格高（列尾）
END_REACH_HEAD = 0.6       # 列首：上内框线磨没了的页，要找到外框（殿本 85:8 内线只剩几点）
END_GROW_MIN = 6           # 字身往线那边多出这么多像素才算有字脚／点要补（脉经列首 5px 的是自己的笔画毛边）
END_DOT_MAX_AREA = 0.03    # 离开字身的小块（点）面积上限：格高² 的这个比例
END_DOT_MIN_AREA = 0.003   # 点的面积下限（格高² 的比例）：再小的是磨剩的框线碎点
END_DOT_NEAR = 0.25        # 点离字身最远这么多格高
END_DOT_ASPECT = 1.5      # 点的宽不超过高的这么多倍
END_DOT_LINE_GAP = 3       # 点离线至少这么多行（贴线的是框渣）
END_SIDE_MARGIN = 0.1      # 补进来的墨，x 只认字身左右再外扩这么多格高以内


def _end_line_rows(ink: np.ndarray) -> np.ndarray:
    """每行像不像框线：墨占列宽 ≥ `END_LINE_COV`（实线），或 ≥ `END_DOT_LINE_COV` 且列宽两头（各 `END_EDGE_FRAC`）都有墨、
    墨断成 ≥ `END_DOT_RUNS` 段（磨成虚线的内框细线；字的横画到不了列宽两头）。"""
    h, w = ink.shape
    cov = ink.mean(axis=1)
    e = max(1, int(round(w * END_EDGE_FRAC)))
    both = ink[:, :e].any(axis=1) & ink[:, w - e:].any(axis=1)
    runs = (np.diff(ink.astype(np.int8), axis=1) == 1).sum(axis=1) + ink[:, 0]
    return (cov >= END_LINE_COV) | ((cov >= END_DOT_LINE_COV) & both & (runs >= END_DOT_RUNS))


def _end_line_edge(ink: np.ndarray, start: int, stop: int, step: int) -> int | None:
    """从 `start` 行往 `step` 方向扫到 `stop`（不含），第一条线（实线或虚线）的字侧边沿行号；没有返回 None。"""
    h = ink.shape[0]
    cov = ink.mean(axis=1)
    like = _end_line_rows(ink)
    y = start
    while (y < stop if step > 0 else y > stop):
        if 0 <= y < h and like[y]:
            run, k = 0, y
            while 0 <= k < h and (like[k] or cov[k] >= END_FRINGE_COV):
                run, k = run + 1, k + step
            if run >= END_LINE_MIN_ROWS:
                while 0 <= y - step < h and (like[y - step] or cov[y - step] >= END_FRINGE_COV):   # 线的毛边（半行墨）也算线
                    y -= step
                return y
        y += step
    return None


def _end_grow_x(mask, ry0: int, rx0: int, y_from, y_to, bx0: float, bx1: float, grew: bool) -> tuple[float, float]:
    """补进来的那一截（字脚、点）伸出原框左右的，框跟着放宽（「尾」的末钩）。"""
    if not grew:
        return bx0, bx1
    a = 0 if y_from is None else max(0, y_from - ry0)
    b = mask.shape[0] if y_to is None else max(0, y_to - ry0 + 1)
    xs = np.nonzero(mask[a:b].any(axis=0))[0]
    if xs.size == 0:
        return bx0, bx1
    return min(bx0, float(rx0 + xs.min())), max(bx1, float(rx0 + xs.max()))


def _end_loose_ink(ink_cols: np.ndarray, y0: int, y1: int, x0: float, x1: float, cx0: int, line: int, tail: bool) -> int:
    """`ink_cols` 第 y0..y1-1 行、原图 x0..x1 那段（空行与线之间要收掉的那截）里离群的墨像素数：
    碰到这截靠线那一沿、或离线沿 `END_DOT_LINE_GAP` 行以内的连通块是线的毛边／框渣，不算。"""
    import cv2
    if y1 <= y0:
        return 0
    lo, hi = max(0, int(x0) - cx0), max(0, int(x1) - cx0 + 1)
    band = ink_cols[max(0, y0):y1, lo:hi].astype(np.uint8)
    if not band.any():
        return 0
    n, _, st, _ = cv2.connectedComponentsWithStats(band, connectivity=8)
    by, h = max(0, y0), band.shape[0]
    near = (lambda y, bh: y + bh >= h or by + y + bh - 1 >= line - 1 - END_DOT_LINE_GAP) if tail else \
        (lambda y, bh: y <= 0 or by + y <= line + 1 + END_DOT_LINE_GAP)
    return int(sum(a for _, y, _, bh, a in st[1:] if not near(y, bh)))


def refit_end_box(gray: np.ndarray, quad_tr, box_tr, end: str, period: float, pad: int):
    """→ (新框 tr, 新字块, 原因) 或 None（不动）。`end`：head／tail。"""
    import cv2
    H, W = gray.shape[:2]
    qx = [W - 1 - float(p[0]) for p in quad_tr]
    qy = [float(p[1]) for p in quad_tr]
    cx0, cx1 = int(np.ceil(min(qx))) + 2, int(np.floor(max(qx))) - 2
    if cx1 - cx0 < 8:
        return None
    bx0, by0, bx1, by1 = W - 1 - float(box_tr[2]), float(box_tr[1]), W - 1 - float(box_tr[0]), float(box_tr[3])
    # 字身（去掉外扩）：外扩比框还大时就用原框
    kx0, kx1 = (bx0 + pad, bx1 - pad) if bx1 - bx0 > 2 * pad + 4 else (bx0, bx1)
    ky0, ky1 = (by0 + pad, by1 - pad) if by1 - by0 > 2 * pad + 4 else (by0, by1)
    reach = int(round((END_REACH if end == "tail" else END_REACH_HEAD) * period))
    tail = end == "tail"
    ink_cols = gray[:, cx0:cx1 + 1] < END_INK_T
    if tail:
        line = _end_line_edge(ink_cols, int(ky1) - 3, min(H, int(ky1) + reach), 1)
    else:
        line = _end_line_edge(ink_cols, int(ky0) + 3, max(-1, int(ky0) - reach), -1)
    if line is None:
        return None
    # 区域：本格四边形的列宽 × 字身对侧（格的那一端）到线
    ry0 = max(0, int(min(qy)) if tail else line + 1)
    ry1 = min(H, line if tail else int(max(qy)) + 1)
    if ry1 - ry0 < 8:
        return None
    sm = END_SIDE_MARGIN * period
    rx0, rx1 = max(cx0, int(kx0 - sm)), min(cx1 + 1, int(kx1 + sm) + 1)
    ink = (gray[ry0:ry1, rx0:rx1] < END_INK_T).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    core = np.zeros_like(ink, bool)
    core[max(0, int(ky0) - ry0):max(0, int(ky1) - ry0 + 1), max(0, int(kx0) - rx0):max(0, int(kx1) - rx0 + 1)] = True
    keep = np.zeros(n, bool)
    hit = np.unique(lab[core & (ink > 0)])
    keep[hit[hit > 0]] = True
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a > END_DOT_MAX_AREA * period * period:
            keep[i] = keep[i] and h <= 1.3 * period
            continue
        if keep[i]:
            continue
        # 字身与线之间、落在字宽里、不贴线的小块（「主」的点）
        gy0, gy1 = ry0 + y, ry0 + y + h - 1
        between = (gy0 > ky1 and gy1 < line - END_DOT_LINE_GAP) if tail else (gy1 < ky0 and gy0 > line + END_DOT_LINE_GAP)
        near = (gy0 - ky1 if tail else ky0 - gy1) <= END_DOT_NEAR * period
        xc = rx0 + x + w / 2.0
        if not (between and near and a >= END_DOT_MIN_AREA * period * period and kx0 <= xc <= kx1):
            continue
        if w > END_DOT_ASPECT * h:          # 横的短划：磨成虚线的框线
            continue
        # 同一高度、字宽以外还有墨：是一排虚线／框渣里的一段，不是字的点
        band = ink_cols[gy0:gy1 + 1]
        lo, hi = max(0, int(kx0) - cx0), min(band.shape[1], int(kx1) - cx0 + 1)
        if band[:, :lo].any() or band[:, hi:].any():
            continue
        keep[i] = True
    mask = keep[lab]
    if not mask.any():
        return None
    ys, xs = np.nonzero(mask)
    iy0, iy1 = ry0 + int(ys.min()), ry0 + int(ys.max())
    # 原框里的墨（同一批连通块）到哪：原框自己的留白照旧留，只把字脚／点那一截补上
    inb = mask[max(0, int(by0) - ry0):max(0, int(by1) - ry0 + 1), max(0, int(bx0) - rx0):max(0, int(bx1) - rx0 + 1)]
    oys = np.nonzero(inb.any(axis=1))[0]
    if oys.size == 0:
        return None
    oy0, oy1 = max(ry0, int(by0)) + int(oys.min()), max(ry0, int(by0)) + int(oys.max())
    why = []
    cov = ink_cols.mean(axis=1)
    if tail:
        grew = iy1 - oy1 >= END_GROW_MIN
        if grew:
            ny1 = line - 1 + END_TOUCH_EXT if iy1 >= line - 2 else min(iy1 + max(0.0, by1 - oy1), line - 1)
            why.append("feet")
        else:
            gap = next((y for y in range(oy1 + 1, line) if cov[y] <= END_BLANK_COV), None)
            near = gap is None or _end_loose_ink(ink_cols, gap + 1, min(int(by1), line - 1) + 1, bx0, bx1, cx0, line, True) < END_CLIP_LOOSE * period * period
            ny1 = gap if near and gap is not None and by1 - gap >= END_CLIP_MIN else by1
            if ny1 < by1:
                why.append("clip")
        new = (*_end_grow_x(mask, ry0, rx0, oy1 + 1, None, bx0, bx1, grew), ny1)
        new = (new[0], by0, new[1], new[2])
    else:
        grew = oy0 - iy0 >= END_GROW_MIN
        if grew:
            ny0 = line + 1 - END_TOUCH_EXT if iy0 <= line + 2 else max(iy0 - max(0.0, oy0 - by0), line + 1)
            why.append("head")
        else:
            gap = next((y for y in range(oy0 - 1, line, -1) if cov[y] <= END_BLANK_COV), None)
            near = gap is None or _end_loose_ink(ink_cols, max(int(by0), line + 1), gap, bx0, bx1, cx0, line, False) < END_CLIP_LOOSE * period * period
            ny0 = gap if near and gap is not None and gap - by0 >= END_CLIP_MIN else by0
            if ny0 > by0:
                why.append("clip")
        x0n, x1n = _end_grow_x(mask, ry0, rx0, None, oy0 - 1, bx0, bx1, grew)
        new = (x0n, ny0, x1n, by1)
    if not why:
        return None
    nx0, ny0, nx1, ny1 = (int(round(v)) for v in new)
    nx0, ny0, nx1, ny1 = max(0, nx0), max(0, ny0), min(W - 1, nx1), min(H - 1, ny1)
    patch = np.full((ny1 - ny0 + 1, nx1 - nx0 + 1), 255, np.uint8)
    full = np.zeros((H, W), bool)
    full[ry0:ry1, rx0:rx1] = mask
    sub = full[ny0:ny1 + 1, nx0:nx1 + 1]
    patch[sub] = gray[ny0:ny1 + 1, nx0:nx1 + 1][sub]
    box = (float(W - 1 - nx1), float(ny0), float(W - 1 - nx0), float(ny1))
    return box, patch, "+".join(why)


END_REFIT_FLAG = "end_refit:"


def _apply_end_refit(ctx: RunContext, page: int, cells: PageCells, out: list, padding_ratio: float) -> None:
    """每列首、尾那个字（不含夹注半格、抬头格）按 `refit_end_box` 重收框，就地改 `out`。职名列也收（殿本 87:4、129:2 都是职名列）。"""
    gray = None
    for cc_out in out:
        cc = cells.column(cc_out.col)
        if cc is None or not cc_out.ok:
            continue
        chars = [r for r in cc_out.chars if r.cell_type == "char" and not r.sub and r.patch_key and r.bbox_page]
        if not chars:
            continue
        ends = [("head", chars[0]), ("tail", chars[-1])] if len(chars) > 1 else [("head", chars[0]), ("tail", chars[0])]
        per = float(cc.period or cells.period or 0)
        if per <= 0:
            continue
        pad = int(round(per * padding_ratio))
        for end, r in ends:
            cell = next((c for c in cc.cells if c.slot == r.slot and not c.sub), None)
            if cell is None or not cell.quad_page or cell.raised or (end == "head" and (r.slot or 0) < 1):
                continue
            if "seal_region" in r.flags:     # 印章压着的格：印文碎点会被当成字头的点（史記 42:2:6「唐」）
                continue
            if gray is None:
                gray = ctx.raw_page(page)
            got = refit_end_box(gray, cell.quad_page, r.bbox_page, end, per, pad)
            if got is None:
                continue
            box, patch, why = got
            ctx.cache.put(ctx.book.id, "char_patch", r.patch_key, _upright(ctx, patch))
            r.bbox_page = tuple(round(v, 2) for v in box)
            r.width, r.height = float(box[2] - box[0]), float(box[3] - box[1])
            r.flags = list(r.flags) + [f"{END_REFIT_FLAG}{why}"]


def _check_box_order(bbox, where: str) -> None:
    """字框反框（x1<x0 或 y1<y0）一律报错，不往下游交（汉书 01 p61：人钉格换算后落到列图外，产物出 [200,271,195,400]）。"""
    if bbox[2] < bbox[0] or bbox[3] < bbox[1]:
        raise ValueError(f"cell_shrink：{where} 字框反框 bbox_col={list(bbox)}（x1<x0 或 y1<y0）；"
                         f"多半是整列钉与现行列窗对不上，先查册配置列线／钉子列号")


def _is_raised_frame_bar(slot, cell_type: str, bbox, cc) -> bool:
    if cell_type != "char" or slot is None or slot > 1 or not cc.period or not cc.content_x:
        return False
    h, w = bbox[3] - bbox[1], bbox[2] - bbox[0]
    col_w = cc.content_x[1] - cc.content_x[0]
    if not (h < FRAME_BAR_MAX_H * cc.period and w >= FRAME_BAR_MIN_W * col_w):
        return False
    if slot < 1:
        return True
    cell = next((c for c in cc.cells if c.slot == 1 and not c.sub), None)
    return cell is not None and bbox[1] - cell.y0 <= FRAME_BAR_TOP * cc.period


@register_step
class CellShrinkStep(Step):
    spec = StepSpec(
        id="cell_shrink", title="2e 字框压缩", version="1.26", unit="cell",   # 1.26（含 12-25 大印 stain 压着的字格按成块墨占比：<0.12 记空打 seal_blank、0.12–0.4 打 seal_share_low 旗，stain_blank_share／stain_review_share，CV0／CV1 定线；不升版本号，升号要连带删 retired_params 里登记在 1.26 的 5 项）：inner_frame_cut、inner_frame_profile 缺省开（三套书都开着，Sheldon 11-06 定；写 false 的书参数 dump 与以前相同）；1.25：书级开关 inner_frame_cut——整页拟双边版框内框细线（seg.frame_line），列图上线和线外统一抹白再切字块（殿本新图源列首列尾挂着的一截框线，Sheldon 11-04）；1.24：夹注拆 a/b 跨中缝的连通体，少的一侧伸过中缝超过那侧半宽 1/4 的不整块归边、照中缝切（两行字笔画相碰连成一块，整块归边把另一行整个小字吞进对侧；史記 02:5:3:13a「魏人」，SJ 报，extractor.JIAZHU_SIDE_DEPTH）；1.23：图块最外侧落在本列字缘以外的窄段，在整列条带里上下贯穿 1.6 格以上、或在列端格里连到格外沿（版框拐角）的，是界行／版框竖线，抹白；夹注格不剥（extractor.strip_long_rule；第 9 列列尾「取」「錄」「也」，A23 送审 26 格）；1.22：列端剥框线越过写本框线的毛边判字与线之间的白行，并连毛边一起剥（史記列首格顶线残留，SJ 经 #805 检查器报）；1.21：列端条带按版框提示找框线，容差按格高算、提示以内连着上面笔画的横不当下框（新图 0.69 倍，死 40 行够到半格，「士」「王」「二」底横被当框截掉）；夹注拆 a/b 跨中缝的连通体墨大半在一侧就整块归那侧（右行字越线被切半）（GUJI-748）；1.20：全页框线线位找到版框往内 0.8 格并记线厚，跨度不满 0.85 的实线位置、厚度对上线位也剥（双边框内框贴字脚，vol06 p112「而」）；1.19：列端剥框线认双边框之间的连墨与又厚又满的粗版框（「乾」「者」「尚」）；1.18：归属图里跨格界、不算小部件的连通体整块归墨多的那格（原按伸得深的那格，「上」的底横左段被分给「下」）；1.17：整列先分好每个墨像素归哪格（extractor.partition_strip），图块只留本格的墨，替掉 pad 裁块后的逐块清理；1.16：两字粘成一块、跨格界两边都伸得深的连通体按格界切开（extractor.clip_unions_at_line）；1.15：跨格界部件伸进本格超过 0.1 格就不挪（NEIGHBOR_PART_DEPTH）；1.14：小印压着的字也打 seal_region 旗（occlusion.page_occluded 第 4 期）；1.13：跨格界、墨大半在格界外的邻字部件从本格抹掉（extractor.drop_neighbor_parts）；1.12：seal_region 旗改按印章定位 `seals` 的大印框（occlusion.page_occluded）；1.11：全页框线线位上认淡框线（page_frame_line_offsets）；1.10：列首／列尾格里横贯内容窗口的版框细线（双边框内框）连同线外抹白（extractor.strip_frame_line）；1.9：逐列格位表认下的字格（Step3 layout_char）不进列端渣格闸，列尾「一」不再判渣；1.8：职名列按 Step3 字框各自裁（overview#450）；1.7：夹注拆法一律照 Step3（jiazhu_from_step3，overview#436）
        consumes=("cells", "column_windows", "column_image"), optional_consumes=("seals", "raw_page", "column_raw", "column_bands", "column_ends"),
        optional_consumes_when=(("raw_page", "inner_frame_cut"), ("raw_page", "frame_detect"), ("column_raw", "inner_frame_only")),
        produces=("char_index", "char_patch"),
        params=CellShrinkParams,
        # ⚠️ 读了 `ctx.book.frame_bar_strategy` 就必须在这里声明，否则换了策略
        # 产物还报「新鲜、跳过」，改了等于没改（feedback_fingerprint_book_deps）。
        book_deps=("frame_bar_strategy",),
        code_deps=("open_guji_cv.clustering.extractor", "open_guji_cv.clustering.bar_rules", "open_guji_cv.clustering.crop_quality",
                   "open_guji_cv.clustering.frame_bar_strategy", "open_guji_cv.seg.seam", "open_guji_cv.seg.frame_line", "open_guji_cv.seg.end_rule", "open_guji_cv.seg.frame_strip", "open_guji_cv.seg.frame_detect", "open_guji_cv.seg.patch_line", "open_guji_cv.seg.ring_read",
                   "open_guji_cv.steps.occlusion", "open_guji_cv.steps.seal_detect",
                   "open_guji_cv.impl.keben.patch_clean", "open_guji_cv.steps._colview"),
    )

    # ── 一列 ──────────────────────────────────────────────────────────
    def _inner_frame_lines(self, ctx: RunContext, page: int, cells: PageCells, wins: PageWindows) -> dict:
        """整页拟上下两道内框细线（原图坐标，seg.frame_line）：{"bottom": InnerFrameLine, "top": …}，拟不出的那边不给。"""
        from ..seg.frame_line import fit_inner_frame_line, inner_thick_limit, localize_inner_line
        cols = [w for w in wins.columns if not (w.raised or w.head_raise_inner_y)]
        periods = [cc.period for cc in cells.columns if cc.ok and cc.period]
        if len(cols) < 3 or not periods:
            return {}
        gray = ctx.raw_page(page)
        if gray.ndim == 3:
            gray = gray[..., 0] if gray.shape[2] == 1 else np.asarray(gray.mean(axis=2), dtype=gray.dtype)
        page_w = gray.shape[1]
        ink = gray < INNER_INK_THRESHOLD
        xs = [page_w - 1 - v for w in wins.columns for v in (w.left_line.x_at_top, w.right_line.x_at_top)]   # 右上原点 → 左上
        x0, x1 = int(max(0, min(xs))), int(min(page_w, max(xs)))
        cell_h = float(np.median(periods))
        out = {}
        for side, key in (("bottom", "border_bottom_y"), ("top", "border_top_y")):
            hint = float(np.median([getattr(w, key) for w in cols]))
            local = bool(ctx.params_for(self).inner_frame_local)  # type: ignore[attr-defined]
            kw = {"max_thick": inner_thick_limit(cell_h)} if local else {}
            line = fit_inner_frame_line(ink, x0, x1, hint, cell_h, side=side,
                                        profile_fallback=bool(ctx.params_for(self).inner_frame_profile),  # type: ignore[attr-defined]
                                        profile_fit2=bool(ctx.params_for(self).inner_frame_fit2),  # type: ignore[attr-defined]
                                        **({**kw, "seed_fallback": True} if local else {}))
            if line is not None and local:
                line = localize_inner_line(ink, line, cell_h, **kw)
                if line.via == "seed":      # 种子线没贴上真线，不用
                    line = None
            if line is not None:
                out[side] = line
        return out

    def _page_frame_lines(self, ctx: RunContext, page: int, cells: PageCells) -> dict:
        """全页的框线线位（列图坐标）和线厚：各列框线离版框一样远，拿全页的实线定线位，淡线按线位认
        （extractor.page_frame_line_offsets）。"""
        from ..clustering.extractor import page_frame_line_offsets
        cols = [cc for cc in cells.columns if cc.ok and "roster" not in cc.flags and cc.content_x]
        if not cols:
            return {}
        cell_h = float(np.median([cc.period for cc in cols]))
        imgs = {cc.col: _col_image(ctx, column_key(page, cc.col), ctx.params_for(self)) for cc in cols}
        out = {}
        for key, bottom in (("frame_lines_bottom", True), ("frame_lines_top", False)):
            edge = {cc.col: cc.border_bottom if bottom else cc.border_top for cc in cols}
            offs = page_frame_line_offsets(
                [(imgs[cc.col], *cc.content_x, edge[cc.col]) for cc in cols if edge[cc.col] is not None],
                cell_h, bottom=bottom)
            lim = ctx.params_for(self).frame_line_max_off * cell_h  # type: ignore[attr-defined]
            if lim > 0:
                # 列首：border_top=0 是列裁切已把上框排除，列图里没有框线，认出来的全是字头
                offs = [(d, th) for d, th in offs if d <= lim and (bottom or any(edge[cc.col] > 0.5 for cc in cols))]
            out[key] = {cc.col: [(edge[cc.col] - d if bottom else edge[cc.col] + d, th) for d, th in offs]
                        for cc in cols if edge[cc.col] is not None}
            if ctx.params_for(self).jiazhu_strip_rules:  # type: ignore[attr-defined]
                # 夹注半格的框线线位（`extractor.strip_jiazhu_half_line`）：写本内框细线在两行之间断开，按半格宽认；
                # 列图不含上框（border_top=0）也认——只收离版框 JZ_HALF_LINE_REACH 格高以内的，字头不会全页对齐在那么近
                from ..clustering.extractor import JZ_HALF_LINE_PAGE_MIN, JZ_HALF_LINE_REACH, JZ_HALF_LINE_SPAN
                half = [(d, th) for d, th in page_frame_line_offsets(
                    [(imgs[cc.col], *cc.content_x, edge[cc.col]) for cc in cols if edge[cc.col] is not None],
                    cell_h, bottom=bottom, span_frac=JZ_HALF_LINE_SPAN, min_cols=JZ_HALF_LINE_PAGE_MIN)
                    if d <= JZ_HALF_LINE_REACH * cell_h]
                out[key.replace("frame_lines", "frame_half_lines")] = {
                    cc.col: [(edge[cc.col] - d if bottom else edge[cc.col] + d, th) for d, th in half]
                    for cc in cols if edge[cc.col] is not None}
        p = ctx.params_for(self)
        only = bool(p.inner_frame_cut and p.inner_frame_only)  # type: ignore[attr-defined]
        if p.inner_frame_cut and (p.inner_frame_only or p.inner_frame_local):  # type: ignore[attr-defined]
            # 整页拟出内框细线的边（cut_inner_frame 已抹白）：extractor 列端不再逐格剥框线行；抬头列不抹上框，上框照旧
            wins: PageWindows = merged_windows(ctx, page)
            inner = self._inner_frame_lines(ctx, page, cells, wins)
            if only:
                out["debris_thin_only"] = {cc.col: True for cc in cells.columns}    # 没拟出内线的一端：框渣也只剥薄片
            # inner_frame_local（不开 inner_frame_only）：列端照旧逐格剥框线，但只认贴着整页内线的线行（inner_reach_edges）
            ekey = "inner_edges" if only else "inner_reach_edges"
            if inner:
                out[ekey] = {}
                if only:
                    out["inner_sides"] = {}
                for cc in cells.columns:
                    wrec = wins.column(cc.col)
                    if wrec is None:        # 没有列窗就没抹线（_column_chars 同条件）
                        continue
                    raised = bool(wrec.raised or wrec.head_raise_inner_y)
                    sides = [s for s in inner if not (s == "top" and raised)]
                    if only:
                        out["inner_sides"][cc.col] = sides
                    # 线字侧边沿在列图里的 y（列宽上取最靠字的那端）：extractor 列端剥框渣只剥贴着它的
                    img = imgs.get(cc.col)
                    if img is None:
                        img = _col_image(ctx, column_key(page, cc.col), ctx.params_for(self))
                    mapper = ColumnMapper.of(wins.page_size[0], wrec)
                    w = img.shape[1]
                    edges = {}
                    for side in sides:
                        guess = img.shape[0] - 1.0 if side == "bottom" else 0.0
                        ys = [_col_y_for_page_y(mapper, float(x), guess, inner[side]) for x in (0.0, (w - 1) / 2.0, w - 1.0)]
                        edges[side] = float(min(ys) if side == "bottom" else max(ys))
                    out[ekey][cc.col] = edges
        return out

    def _extract_column(self, ctx: RunContext, page: int, cc: ColumnCells,
                        img: np.ndarray, frame_lines: dict | None = None
                        ) -> list[tuple[object, np.ndarray | None]]:
        from ..clustering.extractor import CharExtractor
        p: CellShrinkParams = ctx.params_for(self)  # type: ignore[assignment]
        cells_in, band_pos = frame_band_placeholder(cc.cells) if p.blank_frame_keep and "roster" not in cc.flags else (cc.cells, set())
        if "roster" in cc.flags:
            rp = _roster_crops(ctx.book.id, page, cc, img, p.padding_ratio,
                               ink_fit=p.manual_ink_fit and "manual_cells" in cc.flags,
                               drop_foreign=p.manual_ink_fit_foreign
                               and not any(f.startswith("alt_cells") for f in cc.flags),
                               fit_clamp=p.manual_fit_clamp)
            if p.frame_detect is not None and p.frame_detect.manual_cols and "manual_cells" in cc.flags:
                # 人钉列（manual_cells）以前绕开整列找框：书名框残留、框线伤字（康熙 04 约 35 列）；`frame_detect.manual_cols` 开了才过（缺省关，逐字节同旧）
                rp = self._frame_stage(ctx, page, img, cc, rp, p, strip_outside=False)
            return rp
        h, w = img.shape[:2]
        if any(len(c.sub or "") > 1 for c in cc.cells):
            # 嵌套小注（两字母子列）只该出在人钉列（走上面 roster 分支逐格按框裁）；正文链按 pos 并 a/b 会静默并错格
            raise ValueError(f"第 {page} 页第 {cc.col} 列有两字母子列（嵌套小注）却不是人钉／职名列，正文链不认（doc/design/夹注嵌套小注坐标.md）")
        # Step3 每个物理位置一格；夹注 a/b 合成一格（满宽），空白格给 empty
        pos_count: dict[int, int] = {}
        for c in cells_in:
            pos_count[c.pos] = pos_count.get(c.pos, 0) + 1
        by_pos: dict[int, dict] = {}
        for c in cells_in:
            d = by_pos.setdefault(c.pos, {"index": c.pos - 1, "y_top": c.y0, "y_bottom": c.y1,
                                          "type": "empty", "kinds": set(), "is_punct": False,
                                          "seam_top": None, "seam_bottom": None, "layout_char": False})
            d["kinds"].add(c.kind)
            if c.kind == "punct":
                d["is_punct"] = True
            d["y_top"], d["y_bottom"] = min(d["y_top"], c.y0), max(d["y_bottom"], c.y1)
            if c.kind != "blank":
                d["type"] = "char"
            if "layout_char" in c.flags:
                d["layout_char"] = True
            # 夹注 a/b 合成一格时不传折线——折线是给单一整格算的，半宽格各自
            # 的 seam 语义对不上合成后的满宽格，宁可退回矩形边界也不要凑错。
            if pos_count[c.pos] == 1:
                d["seam_top"] = c.seam_top
                d["seam_bottom"] = c.seam_bottom
            if c.kind in ("jiazhu_a", "jiazhu_b") and c.gap_center is not None:
                d["jiazhu_cx"] = float(c.gap_center)
                d.setdefault("jiazhu_subs", []).append(c.sub or ("a" if c.kind == "jiazhu_a" else "b"))
                d.setdefault("jiazhu_y", {})[c.sub or ("a" if c.kind == "jiazhu_a" else "b")] = (c.y0, c.y1)
        # 雙行小注两行各切（Step3 `jiazhu_rows`）：a、b 的 y 不同时，合成的满宽格取本格位的共用格线，
        # 两半各自的 y 另传给 extractor 按半格裁（取并集会和邻格重叠）
        for pos, d in by_pos.items():
            jy = d.get("jiazhu_y") or {}
            grid_y = ((float(cc.boundaries[pos - 1]), float(cc.boundaries[pos]))
                      if 0 < pos < len(cc.boundaries) else None)
            if grid_y is not None and any((float(a), float(b)) != grid_y for a, b in jy.values()):
                d["y_top"], d["y_bottom"] = grid_y
            else:
                d.pop("jiazhu_y", None)
        # `is_punct` 透传给 extractor：格框高宽比（bad_seg）对标点格不成立，见下。
        # 类型仍记 "char"——extractor 只认这一种，标点也要出图块。
        # Step3 认下的雙行夹注：缝中心（列图坐标）+ 是否只有 a 半（段尾单字）。extractor 自己那套
        # 旧判据漏掉的格按它补拆（overview#266，见 extractor「Step3 补拆」一段）
        cells = [{"type": d["type"], "index": d["index"], "y_top": float(d["y_top"]),
                  "y_bottom": float(d["y_bottom"]), "is_punct": d["is_punct"],
                  "seam_top": d["seam_top"], "seam_bottom": d["seam_bottom"],
                  **({"layout_char": True} if d["layout_char"] else {}),
                  **({"jiazhu_cx": d["jiazhu_cx"], "jiazhu_tail_a": "jiazhu_b" not in d["kinds"],
                      "jiazhu_subs": sorted(d["jiazhu_subs"])}
                     if "jiazhu_cx" in d else {}),
                  **({"jiazhu_y": {k: [float(v[0]), float(v[1])] for k, v in d["jiazhu_y"].items()}}
                     if d.get("jiazhu_y") else {})}
                 for _, d in sorted(by_pos.items())]
        x0, x1 = cc.content_x or (0.0, float(w))
        grid = {
            "image_size": [int(w), int(h)],
            "chars_per_line": cc.n_body_slots,
            "grid": {"shear": 0.0, "period": cc.ref_w or float(x1 - x0),
                     "cell_h": cc.period, "head_raise_rows": 0,
                     # Step 2 量好的版框 y（列图坐标）：extractor 只在它附近认框线行，
                     # 并把条带开到下框（见 extractor.frame_band_inner 的 hint 说明）
                     "frame_top": cc.border_top, "frame_bottom": cc.border_bottom,
                     # 册级判据（见 BookSpec.frame_bar_strategy）。`border_line`
                     # 用下面这两条线定位版框，它们是**列图坐标**：border_top=0 表示
                     # 「列图顶端就是版框内缘」（列裁切已把框排除），所以真正的框残留
                     # 落在 y≈0 与 y≈border_bottom 附近。
                     "frame_bar_strategy": getattr(ctx.book, "frame_bar_strategy", "side_gap"),
                     **{k: v.get(cc.col, []) for k, v in (frame_lines or {}).items()},
                     **({"jiazhu_authority": "step3"} if JIAZHU_FROM_STEP3 else {}),
                     **({"jiazhu_end_halves": True} if p.jiazhu_end_halves else {}),
                     **({"jiazhu_rules": True} if p.jiazhu_strip_rules else {}),
                     **({"bracket_vline": float(merged_windows(ctx, page).page_size[0])} if p.bracket_vline_cut else {}),
                     **({"jiazhu_keep_residue": True} if p.jiazhu_keep_residue else {}),
                     **({"jiazhu_tail_whole": True} if p.jiazhu_tail_whole else {}),
                     **({"jiazhu_empty_half": True} if p.jiazhu_empty_half else {}),
                     **({"frame_line_reach": p.frame_line_max_off} if p.frame_line_max_off else {}),
                     **({"frame_line_grow": True} if p.frame_line_grow else {}),
                     **({"long_rule_outer": True} if LONG_RULE_OUTER_ONLY else {}),
                     **({"tail_one_abs": True} if TAIL_ONE_ABS else {}),
                     **({"ink_blob_empty": True} if p.ink_blob_empty else {}),
                     **({"scratch_empty": True} if p.scratch_empty else {}),
                     **({"partition_head_keep": True} if p.partition_head_keep else {}),
                     **({"end_dash_row": True} if p.end_dash_row else {}),
                     **({"frame_band_dense": True} if p.frame_band_dense else {}),
                     **({"frame_line_tail_all": True} if p.frame_line_tail_all else {})},
            "columns": [{"index": cc.col, "left_x": float(x0), "right_x": float(x1),
                         "cell_left_x": float(x0), "cell_right_x": float(x1), "cells": cells}],
        }
        ex = CharExtractor(padding_ratio=p.padding_ratio, min_ink_ratio=MIN_INK_RATIO,
                           strategy=p.strategy, frame_guard=p.frame_guard)
        pairs = ex.extract_page(img, grid, ctx.book.id, str(page))
        if band_pos:
            pairs = [(inst, pt) for inst, pt in pairs if inst.idx + 1 not in band_pos]
        # 发前清格（书级钩子 `impl/keben/patch_clean`，2026-11-10 SJ）：格框格号不动，字块里不属于本格的墨抹白。
        # 缺省不清；`render` 再生字块也走这里，两条路一致。
        clean = _patch_clean_hook(ctx)
        if clean is not None:
            pairs = clean(img, pairs, ink_threshold=128)
        if p.speck_clean is not None:
            pairs = [(inst, None if pt is None else speck_clean(pt, p.speck_clean)) for inst, pt in pairs]
        if p.patch_line_erase is not None:
            _pl: list = []
            for inst, pt in pairs:
                new_pt = None if pt is None else patch_line_erase(pt, p.patch_line_erase)
                if pt is not None and new_pt is not pt:      # 真擦了像素（没擦原样返回同一对象）：记旗，只记不拦
                    inst.patch_line_erased = True
                _pl.append((inst, new_pt))
            pairs = _pl
        pairs = self._frame_stage(ctx, page, img, cc, pairs, p)
        return pairs

    def _frame_stage(self, ctx: RunContext, page: int, img: np.ndarray, cc: ColumnCells, pairs: list, p: "CellShrinkParams",
                     strip_outside: bool = True) -> list:
        """整列找框抹线＋逐格 frame_strip 兜底（正文链与人钉列共用）。`strip_outside=False`（人钉列）：框外格不跑逐格 frame_strip，
        只对框内的框首框尾格跑兜底——人钉列以前完全不过这一段，不能顺带改别格的墨。"""
        in_frame_idx: set[int] = set()
        if p.frame_detect is not None:
            in_frame_idx = self._apply_frame_detect(ctx, page, img, cc, pairs, p.frame_detect)
        if p.frame_strip is not None:
            # 框内格已按轮廓抹线，跳过逐格 frame_strip（避免伤字）；只框首、框尾那格（框帽、框底常落在字中、没进轮廓掩膜）再跑一遍兜底
            def _end_cell(inst):
                f = getattr(inst, "in_frame", None)
                return p.frame_detect.end_fallback and bool(f) and f["kind"] == "shuming" and f["pos"] in (0, f["n"] - 1)
            def _strip(inst, pt):
                if pt is None or (id(inst) in in_frame_idx and not _end_cell(inst)):
                    return pt
                if not strip_outside and id(inst) not in in_frame_idx:
                    return pt
                out = frame_strip(pt, p.frame_strip)
                if id(inst) in in_frame_idx and p.frame_detect.fallback_keep_center > 0 and out is not pt:
                    # 框首框尾兜底只管字块边缘一圈（框帽、框底、斜角）：中间区域兜底抹掉的是字笔画（方、其、官、魚…），按轮廓抹完的样子还回去
                    h, w = pt.shape[:2]
                    c = p.frame_detect.fallback_keep_center
                    box = np.zeros(pt.shape[:2], bool)
                    box[int(c * h):int(round((1 - c) * h)), int(c * w):int(round((1 - c) * w))] = True
                    back = box & (pt < 128) & (out >= 128)
                    if back.any():
                        out = out.copy()
                        out[back] = pt[back]
                return out
            pairs = [(inst, _strip(inst, pt)) for inst, pt in pairs]
        return pairs

    @staticmethod
    def _apply_frame_detect(ctx: RunContext, page: int, img: np.ndarray, cc: ColumnCells, pairs: list, fp: FrameDetectParams) -> set[int]:
        """整列找框：框内格的字块按轮廓抹框线并给 `inst.in_frame` 记标记；返回已处理格（`id(inst)`）的集合，供跳过逐格 frame_strip。"""
        h, w = img.shape[:2]
        jiazhu_pos = {c.pos for c in cc.cells if c.kind.startswith("jiazhu")}   # a／b／solo（單行小注）
        live = [(inst, pt) for inst, pt in pairs if pt is not None and getattr(pt, "size", 0) > 0]
        y_lo = float(cc.border_top or 0.0)
        y_hi = float(cc.border_bottom if cc.border_bottom is not None else h - 1)
        # 在整页灰度原图按列拉直映射重建的灰度列图（左右各多 pad，带上界行）上找框；列图本身是二值、没有界行，浅灰细框线成虚线
        wide = None
        mapper = None            # 列图坐标 → 页面（右上原点），给框几何 `poly`／`circ` 用
        pad = int(round(0.12 * w))
        try:
            wins = merged_windows(ctx, page)
            wrec = wins.column(cc.col)
            if wrec is not None:
                mapper = ColumnMapper.of(wins.page_size[0], wrec)
                wide = wide_gray_column(ctx.luma_page(page), mapper, w, h, pad)
        except Exception:  # noqa: BLE001 —— 原图／映射取不到就退回列图
            wide = None
        open_segs = _open_segments(pairs) if (fp.seam_open and fp.open_recall) else None
        if wide is not None:
            det = detect_column(wide, float(pad), float(pad + w), y_lo, y_hi, fp, open_segs)
            pad_cut = pad
            if det.kill is not None:
                det.kill = det.kill[:, pad:pad + w]
                det.frames = [dataclasses.replace(f, x0=f.x0 - pad, x1=f.x1 - pad) for f in det.frames]
                det.circles = [dataclasses.replace(c, cx=c.cx - pad) for c in det.circles]
        else:
            pad_cut = None
            det = detect_column(img, 0.0, float(w), y_lo, y_hi, fp, open_segs)
        if det.kill is None:
            return set()

        def center(inst):
            b = inst.bbox
            return (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0

        # 框内须全是夹注格（字头大字、版框边空框不收）
        groups: list[tuple[str, int, list, np.ndarray, dict]] = []

        def _geom(pts: list[tuple[float, float]]) -> list[list[float]] | None:
            if mapper is None:
                return None
            try:
                return [[round(float(a), 1), round(float(b), 1)] for a, b in (mapper.to_page_tr(x, y) for x, y in pts)]
            except Exception:  # noqa: BLE001 —— 映射不到就不带几何，只丢校对页抹框线这一项
                return None

        # group＝列内第几框：首遍＋二遍的老框先按（y0,x0）排、号不变（seam_open／recall_dash 关时同号）；补找开口片与虚线框（新增的）接在后面用新号，不挤老号
        for gi, fi in enumerate(sorted(range(len(det.frames)), key=lambda i: (bool(det.frames[i].open_rec or det.frames[i].dash), det.frames[i].y0, det.frames[i].x0))):
            f = det.frames[fi]
            members = [inst for inst, _ in pairs if f.contains(*center(inst))]
            if f.dash and len(members) < 2:
                continue      # 虚线放宽找出的单格框，目视约七成是假框（字笔画拼的），不收
            if members and all((int(i.idx) + 1) in jiazhu_pos for i in members):
                extra: dict = {}
                poly = _geom([(float(x), float(y)) for x, y in f.outline()]) if fp.geometry else None
                if poly:
                    extra["poly"] = poly
                if f.weak:
                    extra["weak"] = True
                if f.dash:
                    extra["dash"] = True
                if f.open_rec:
                    extra["orec"] = f.open_rec
                if fp.seam_open and f.ends is not None:
                    if f.ends[0]:
                        extra["top_open"] = True
                    if f.ends[1]:
                        extra["bottom_open"] = True
                groups.append(("shuming", gi, sorted(members, key=lambda i: (center(i)[1], center(i)[0])), det.frame_kills[fi][:, pad_cut:pad_cut + w] if pad_cut is not None else det.frame_kills[fi], extra))
        for gi, ci in enumerate(sorted(range(len(det.circles)), key=lambda i: (det.circles[i].cy, det.circles[i].cx))):
            c = det.circles[ci]
            members = [inst for inst, _ in pairs if c.contains(*center(inst))]
            if c.rec and (len(members) != 1 or (int(members[0].idx) + 1) in jiazhu_pos):
                members = []                  # circle_recall 找到的圈只收「框住恰一个大字格」的（夹注小字、多格上的多是噪点）
            if members:
                cg = _geom([(float(c.cx), float(c.cy)), (float(c.cx) + float(c.r), float(c.cy))]) if fp.geometry else None
                groups.append(("circle", gi, sorted(members, key=lambda i: center(i)[1]), det.circle_kills[ci][:, pad_cut:pad_cut + w] if pad_cut is not None else det.circle_kills[ci],
                               {"circ": [cg[0][0], cg[0][1], round(float(c.r), 1)]} if cg else {}))
        if not groups:
            return set()
        done: set[int] = set()
        by_inst = {id(inst): k for k, (inst, _) in enumerate(pairs)}
        for kind, gi, members, gkill, extra in groups:
            for pos, inst in enumerate(members):
                if id(inst) in done:
                    continue
                inst.in_frame = {"kind": kind, "group": gi, "pos": pos, "n": len(members), **extra}      # type: ignore[attr-defined]
                done.add(id(inst))
                k = by_inst[id(inst)]
                pt = pairs[k][1]
                if pt is not None and getattr(pt, "size", 0) > 0:
                    x0, y0, x1, y1 = (int(round(v)) for v in inst.bbox)
                    pairs[k] = (inst, erase_patch(pt, gkill, (x0, y0), fp.fringe_grow))
                    if fp.ring_read and kind == "circle" and len(members) == 1:
                        rr = read_ring(pairs[k][1], fp.ring_min_score, fp.ring_allow_tens)       # 圈内读字：封闭词表，含十＋个位数叠写
                        if rr is not None:
                            inst.in_frame["ring"] = {"text": rr.text, "value": rr.value, "score": rr.score, "margin": rr.margin, "alts": [list(a) for a in rr.alts]}   # type: ignore[attr-defined]
                            if rr.split is not None:
                                inst.in_frame["ring"]["split"] = rr.split       # type: ignore[attr-defined]
        return done

    # ── 多候选试切（Step7「切分裁决」板块要看的数据）────────────────────
    def _cand_variants(self, ctx: RunContext, page: int, cc: ColumnCells,
                       img: np.ndarray, inst, slot: int, chosen_seam: tuple | None,
                       cp_above: CutPointCandidates | None,
                       cp_below: CutPointCandidates | None) -> list["CandidatePatch"]:
        """本格邻接的多候选切点，每个候选各切一次字块（对侧固定用 chosen）。

        `chosen_seam` = `seams.get(pos)`，即 `(seam_top, seam_bottom, x0)`
        用 chosen 候选组装出来的三元组（`row_segment.py` 里 `up[0].seam_bottom
        = dn[0].seam_top = cands[chosen].y` 那条赋值，本函数换成别的候选重放
        同一条路径）；本格不邻接任何 seam 时为 None（两侧都是 straight）。
        `straight` 候选的 `y` 恒为 None，与 chosen 恰好是 straight 时的
        `seam_top`/`seam_bottom` 同义，交给 `_apply_seam` 原样处理即可。
        """
        variants: list[CandidatePatch] = []
        bbox0 = tuple(float(v) for v in inst.bbox)
        chosen_top, chosen_bottom, cell_x0 = chosen_seam or (None, None, bbox0[0])
        # cp_above：本格与上一格之间那条切点——它的候选决定本格的**上边界**
        # （seam_top）；cp_below：本格与下一格之间那条——决定**下边界**
        # （seam_bottom）。见 row_segment.py `up[0].seam_bottom = dn[0].seam_top
        # = cands[chosen].y`：本格若是那条切点的"上格"（up），被写的是它的
        # seam_bottom；若是"下格"（dn），被写的是它的 seam_top——因此
        # `cp_above`（本格是下格）→ seam_top，`cp_below`（本格是上格）→
        # seam_bottom，与切点名字直觉相反的地方就在这里，别写反。
        for cp, side, which in ((cp_above, "above", "top"), (cp_below, "below", "bottom")):
            if cp is None:
                continue
            for i, cand in enumerate(cp.candidates):
                if i == cp.chosen:
                    continue    # chosen 已经是主 patch，不重复切一遍
                x0, y0, x1, y1 = (int(round(v)) for v in bbox0)
                patch = img[y0:y1, x0:x1]
                if patch.size == 0:
                    continue
                seam_top = cand.y if which == "top" else chosen_top
                seam_bottom = cand.y if which == "bottom" else chosen_bottom
                masked_patch, masked_bbox = _apply_seam(
                    img, patch, bbox0, seam_top, seam_bottom, cell_x0)
                if masked_patch is None or masked_patch.size == 0:
                    continue
                # 下划线不是 `_KEY_RE` 认得的分隔符——这批候选字块是给 Step7
                # 人工裁决的临时试算，不必能被 `parse_key`/`render()` 反解重
                # 生成（不像 chosen 那份要长期支撑训练/进库），缓存被 LRU
                # 清掉就重算一遍即可，成本是一次 kNN 匹配，不值得为它们扩
                # `_KEY_RE` 的语法。side 入 key：同一格两侧可能各有一个
                # cand_idx=0（都是 straight），不带 side 会互相覆盖缓存文件。
                key = cell_key(page, cc.col, slot) + f"_{side}{i}"
                ctx.cache.put(ctx.book.id, "char_patch", key, _upright(ctx, masked_patch))
                variants.append(CandidatePatch(
                    side=side, cand_idx=i, kind=cand.kind, patch_key=key,
                    bbox_col=tuple(float(v) for v in masked_bbox)))
        return variants

    # ── Step 接口 ─────────────────────────────────────────────────────
    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        cells: PageCells = ctx.product("cells", page)
        wins: PageWindows = merged_windows(ctx, page)
        page_w = wins.page_size[0]
        seal: dict = {}
        if ctx.params_for(self).seal_flag:  # type: ignore[attr-defined]
            from .occlusion import page_occluded
            from .seed_admit import SeedAdmitParams
            seal = page_occluded(ctx, page, SeedAdmitParams())
        frame_lines = self._page_frame_lines(ctx, page, cells)
        inner = self._inner_frame_lines(ctx, page, cells, wins) if ctx.params_for(self).inner_frame_cut else {}  # type: ignore[attr-defined]
        out: list[ColumnChars] = [self._column_chars(ctx, page, cc, wins, page_w, frame_lines, seal, inner=inner)
                                  for cc in cells.columns]
        # 多备选（row_segment `alt_k`）：每份备选都出字块。a1（与没有 alt_id 的单份备选）的键、产物同旧；a2 起字块键接序号
        # （`alt_cell_key(…, alt_id)`→ …alt2）、ColumnChars 带 alt_id，第三步按 alt_id 分组各跑一遍（cv #2376）。
        alt = [self._column_chars(ctx, page, cc, wins, page_w, frame_lines, seal, alt=True, inner=inner, alt_id=_extra_alt_id(cc))
               for cc in cells.alt_columns]
        if any(_straddle_partner(c) for cc in cells.columns for c in cc.cells):
            _apply_straddle(ctx, page, cells, out, ctx.params_for(self).padding_ratio)  # type: ignore[attr-defined]
        _fd = ctx.params_for(self).frame_detect  # type: ignore[attr-defined]
        if _fd is not None and _fd.seam_open:
            link_frames(out)
        if ctx.params_for(self).end_frame_refit:  # type: ignore[attr-defined]
            _apply_end_refit(ctx, page, cells, out, ctx.params_for(self).padding_ratio)  # type: ignore[attr-defined]
        if ctx.params_for(self).end_rule_trim is not None:  # type: ignore[attr-defined]
            _trim_end_rule(ctx, page, out, ctx.params_for(self).end_rule_trim)  # type: ignore[attr-defined]
        if ctx.params_for(self).side_rule_trim is not None:  # type: ignore[attr-defined]
            _trim_side_rules(ctx, page, out, ctx.params_for(self).side_rule_trim)  # type: ignore[attr-defined]
        if ctx.params_for(self).ink_trim is not None:  # type: ignore[attr-defined]
            _trim_ink(ctx, page, out, ctx.params_for(self).ink_trim)  # type: ignore[attr-defined]
        if ctx.params_for(self).ink_marks is not None:  # type: ignore[attr-defined]
            _mark_ink(ctx, page, out, ctx.params_for(self).ink_marks)  # type: ignore[attr-defined]
        _mark_stain_share(ctx, page, cells, out, ctx.params_for(self))  # 大印网点格记空、碎占比待审
        if alt:
            return {"char_index": PageChars(page=page, columns=out, alt_columns=alt)}
        return {"char_index": PageChars(page=page, columns=out)}

    def _column_chars(self, ctx: RunContext, page: int, cc: ColumnCells, wins: PageWindows, page_w,
                      frame_lines: dict, seal: dict, alt: bool = False, inner: dict | None = None,
                      alt_id: str | None = None) -> ColumnChars:
        """一列字格 → ColumnChars。`alt`：row_segment `alt_cut` 的备选切法，字块键用 `alt_cell_key`、不做试切候选。
        `alt_id`：一列多份备选里第二份起的号（a2…），字块键接序号、产出列带 alt_id；a1 与单份备选传 None（同旧）。"""
        if not cc.ok:
            return ColumnChars(col=cc.col, ok=False, error=cc.error, alt_id=alt_id)
        img = _col_image(ctx, column_key(page, cc.col), ctx.params_for(self))
        wrec = wins.column(cc.col)
        mapper = (ColumnMapper.of(page_w, wrec) if wrec else None)
        inner_edges: dict | None = {} if (ctx.params_for(self).inner_frame_cross_stop or ctx.params_for(self).inner_frame_clip_pad) else None  # type: ignore[attr-defined]
        if inner and mapper is not None:
            if ctx.params_for(self).inner_frame_only:  # type: ignore[attr-defined]
                img = restore_trimmed_ends(img, ctx.image("column_raw", column_key(page, cc.col)), wrec, inner, mapper)
            img = cut_inner_frame(img, mapper, inner, raised=bool(wrec.raised or wrec.head_raise_inner_y),
                                  keep_cross=bool(ctx.params_for(self).inner_frame_keep_cross),  # type: ignore[attr-defined]
                                  cross_max_w=float(ctx.params_for(self).inner_frame_cross_max_w),  # type: ignore[attr-defined]
                                  snap=_snap_reach(ctx.params_for(self), cc.period),
                                  cross_stop=bool(ctx.params_for(self).inner_frame_cross_stop),  # type: ignore[attr-defined]
                                  edges_out=inner_edges)
        step3_kind = {c.pos: ("jiazhu" if c.kind.startswith("jiazhu") else c.kind) for c in cc.cells}
        big_head_pos = {c.pos for c in cc.cells if "big_head" in c.flags}
        pos_to_slot = {c.pos: c.slot for c in cc.cells}
        slot_to_pos = {c.slot: c.pos for c in cc.cells}
        seams = {c.pos: (c.seam_top, c.seam_bottom, c.x0) for c in cc.cells
                 if c.kind == "char" and (c.seam_top or c.seam_bottom)}
        # 多候选切点，只收 candidates ≥2 的（单一候选＝算法有把握，见
        # review/cards.py::blocking_cutline_cases 同一判据，两处必须
        # 一致，否则 Step7 展示的候选跟这里切出来的对不上）。
        # 命名是**格位视角**：`multi_above[pos]` = pos 这一格**往上方向**
        # 的那条切点——它就是 `cp.slot_below == pos` 的那条切点（这一格
        # 是切点的"下格"，切点在它上面）；`multi_below[pos]` 反之，是
        # `cp.slot_above == pos` 的切点。别与切点自身的 slot_above/
        # slot_below（**切点视角**：那一格是这个切点的上/下格）弄混——
        # 两套命名视角相反，是这块代码唯一容易踩的坑。
        multi_above: dict[int, CutPointCandidates] = {}   # 这一格往上那条切点
        multi_below: dict[int, CutPointCandidates] = {}   # 这一格往下那条切点
        for cp in cc.cut_candidates:
            if len(cp.candidates) < 2:
                continue
            pa, pb = slot_to_pos.get(cp.slot_above), slot_to_pos.get(cp.slot_below)
            if pa is not None:
                multi_below[pa] = cp    # pa 是切点的上格 → 切点在 pa 下方
            if pb is not None:
                multi_above[pb] = cp    # pb 是切点的下格 → 切点在 pb 上方
        own_trim = OWN_INK_TRIM
        cell_by_pos = {c.pos: c for c in cc.cells if c.kind == "char"}
        cell_any = {c.pos: c for c in cc.cells}
        own_comps = _column_comps(img) if own_trim else None
        recs: list[CharRec] = []
        for inst, patch in self._extract_column(ctx, page, cc, img, frame_lines):
            pos = int(inst.idx) + 1
            slot = pos_to_slot.get(pos, pos)
            key = (alt_cell_key(page, cc.col, slot, alt_id) if alt else cell_key(page, cc.col, slot)) + (inst.sub or "")
            patch_key = None
            bbox = tuple(float(v) for v in inst.bbox)
            tight = getattr(inst, "tight_box", None)     # 人钉收墨格：产物框取墨框（见 _roster_crops）
            has_patch = patch is not None and getattr(patch, "size", 0) > 0
            if pos in seams and not inst.sub and has_patch:
                patch, bbox = _apply_seam(img, patch, bbox, *seams[pos])
            elif has_patch and not inst.sub and own_trim and pos in cell_by_pos:
                patch, bbox = _own_ink_trim(img, patch, bbox, cell_by_pos[pos], own_comps)
            if inner_edges:
                pad_only = bool(ctx.params_for(self).inner_frame_clip_pad) and not ctx.params_for(self).inner_frame_cross_stop  # type: ignore[attr-defined]
                if has_patch:
                    bbox, patch = clip_box_to_inner(bbox, patch, inner_edges, pad_only=pad_only)
                elif not pad_only:
                    bbox, _ = clip_box_to_inner(bbox, None, inner_edges)
            _check_box_order(bbox, f"{ctx.book.id}:{page}:{cc.col}:{slot}{inst.sub or ''}")
            tight_bbox = None
            if tight is not None and has_patch:
                tight_bbox = (max(tight[0], bbox[0]), max(tight[1], bbox[1]), min(tight[2], bbox[2]), min(tight[3], bbox[3]))
                if tight_bbox[2] <= tight_bbox[0] or tight_bbox[3] <= tight_bbox[1]:
                    tight_bbox = None
            cell_type = inst.cell_type
            # 职名列的框屑 Step3 已剥掉（impl/keben/roster_segment._denoise），首格就是字，不再猜框条
            frame_bar = "roster" not in cc.flags and _is_raised_frame_bar(slot, cell_type, bbox, cc)
            if frame_bar:
                cell_type, has_patch = "empty", False
            # 單行小注整格里只有书名框上沿（细、扁、撑满整格）：scratch_empty 开时记空（殿本第3册 37:2 格2）
            title_bar = False
            if (not frame_bar and has_patch and not inst.sub and cell_type == "char" and pos in cell_any
                    and step3_kind.get(pos) == "jiazhu" and ctx.params_for(self).scratch_empty):  # type: ignore[attr-defined]
                from ..clustering.extractor import is_title_bar
                _c = cell_any[pos]
                title_bar = is_title_bar(patch, float(cc.period), float(_c.x1 - _c.x0))
                # 2026-12-24（CV0 定 B）：不再置空——留框、仍记 char，打 scratch_suspect 进待审（真字「三」末笔 024:108:6:2
                # 曾因此丢字；真书名框上沿有整理本对位与人裁兜着，不在此步猜）
            cand_variants: list[CandidatePatch] = []
            if not alt and not inst.sub and has_patch and cell_type == "char":
                cand_variants = self._cand_variants(
                    ctx, page, cc, img, inst, slot, seams.get(pos),
                    multi_above.get(pos), multi_below.get(pos))
            if has_patch and cell_type == "char":
                ctx.cache.put(ctx.book.id, "char_patch", key, _upright(ctx, patch))
                patch_key = key
            flags = list(inst.flags) + (["frame_bar"] if frame_bar else []) + (["scratch_suspect"] if title_bar else [])
            if getattr(inst, "patch_line_erased", False):    # patch_line_erase 擦过字块上下缘的线渣（只记旗，下游 char_decide／seed_admit 不读）
                flags.append("patch_line_erased")
            if pos in big_head_pos:                  # Step3 并出来的字头大字（row_segment `big_head`）：旗带到字块，下游质检按它豁免「格高离群／并格」
                flags.append("big_head")
            if (cc.col, slot, inst.sub or "") in seal:
                flags.append("seal_region")
            s3_kind = step3_kind.get(pos, "char")
            # 静默丢字兜底（2026-09-16）：Step3 判定这一格有内容（char /
            # jiazhu，不是 blank），但走到这里 patch_key 仍是 None——
            # 无论是列端渣格闸误杀（tail_junk）、`patch.size == 0`
            # 的极端情况，还是以后任何新引入的路径——下游（Step5-c
            # OCR、glyph_match、人裁审查页）一律按 pos 遍历 char_index，
            # patch_key=None 会被默默跳过，字就凭空消失在产物里、
            # 不报错也不留痕（旧行为——本卡起点的那 63 个丢字就是
            # 这样被发现的）。这里补一个确定性 flag：只要满足
            # 「Step3 说有字」+「Step4 没给出可用图块」，就打
            # `lost_patch`，下游/人审能靠这个 flag 筛出「Step4 认为
            # 这里没有可交付的图块，但 Step3 认为这里应该有字」的
            # 格位，而不是永远无声无息。
            if (patch_key is None and s3_kind in ("char", "jiazhu") and "lost_patch" not in flags
                    and not frame_bar and "scratch_only" not in flags):
                flags.append("lost_patch")
            recs.append(CharRec(
                id=f"{ctx.book.id}:{page}:{cc.col}:{slot}{inst.sub or ''}",
                slot=slot, pos=pos, idx=int(inst.idx), sub=inst.sub,
                cell_type=cell_type, step3_kind=s3_kind,
                bbox_col=bbox,
                bbox_page=(None if mapper is None else
                           tuple(round(v, 2) for v in mapper.bbox_tr(*(tight_bbox or bbox)))),
                ink_ratio=float(inst.ink_ratio), height=float((tight_bbox or bbox)[3] - (tight_bbox or bbox)[1]),
                width=float((tight_bbox or bbox)[2] - (tight_bbox or bbox)[0]),
                flags=flags, patch_key=patch_key,
                cand_variants=cand_variants,
                in_frame=getattr(inst, "in_frame", None),
            ))
        return ColumnChars(col=cc.col, ok=True, n_instances=len(recs), chars=recs, alt_id=alt_id)


    @staticmethod
    def _inner_memo_stamp(ctx: RunContext, page: int) -> tuple:
        """`_INNER_MEMO` 的产物戳（2026-11-25，CV4 报同进程换配置会串）：整页内框线读 cells、column_windows
        两份产物和原图，按这两份产物这一页的 sha 记；取不到的记 None（与老行为同，只按书页）。"""
        out = []
        for kind in ("cells", "column_windows"):
            try:
                ent = ctx.store.manifest(ctx.book.id, ctx.producer(kind).spec.id).get(f"p{page:04d}")
                out.append(ent.sha256 if ent is not None and ent.status == "ok" else None)
            except Exception:  # noqa: BLE001 —— 取不到戳就按 None 记
                out.append(None)
        return tuple(out)

    def _page_memo(self, ctx: RunContext, page: int, col: int) -> dict | None:
        """`render` 的按页记忆（键：cells 产物 sha、列图页戳、本步参数）；戳取不到返回 None（不记）。"""
        stamp_img = ctx.cache_stamp("column_image", column_key(page, col))
        try:
            ent = ctx.store.manifest(ctx.book.id, ctx.producer("cells").spec.id).get(f"p{page:04d}")
            stamp_cells = ent.sha256 if ent is not None and ent.status == "ok" else None
        except Exception:  # noqa: BLE001 —— 取不到戳就不记忆
            stamp_cells = None
        if not stamp_img and stamp_cells:
            # 列图的产出步在快照里没有这一页的产物（11-25 切字拆步前的冻结包、decide-bench 冷缓存）：戳取不到。
            # 现算图本来就不验戳（`ImageCache.get` 没戳放行），记忆照样按「cells 与列窗产物 sha＋参数」记一份，
            # 否则每个字块都把整页框线线位和整列抽字重算一遍（史記 03 冷缓存一页 224 格≈60 秒，decide-groups 的主要耗时）。
            # 结果逐字节不变（记忆命中返回的与重算同一份，字块给副本）。
            ims = self._inner_memo_stamp(ctx, page)
            if all(ims):                    # cells、column_windows 两份产物戳都在才记；缺一份就不记（列窗变了而 cells 没变会命中旧记忆）
                stamp_img = "nostamp:" + repr(ims)
        if not stamp_img or not stamp_cells:
            return None
        pkey = (ctx.book.id, page, stamp_img, stamp_cells, repr(ctx.params_for(self)))
        memo = _RENDER_MEMO.get(pkey)
        if memo is None:
            while len(_RENDER_MEMO) >= _RENDER_MEMO_MAX:
                _RENDER_MEMO.pop(next(iter(_RENDER_MEMO)))
            memo = _RENDER_MEMO[pkey] = {"cols": {}, "imgs": {}}
        return memo

    def _extracted(self, ctx: RunContext, page: int, col: int, cc: ColumnCells, img: np.ndarray, cells: PageCells,
                   alt: "bool | str" = False):
        """`render` 用：整列抽字的结果按列记忆（2026-11-03，全唐文 CPU 提速）。

        缓存丢了、下游（glyph_match 等）逐格再生字块时，每一格都要把全页框线线位（读 9 列列图）和整列抽字
        重算一遍——全唐文册06 p27 冷缓存 glyph_match 78 s，其中 59 s 在这里（一页 209 格再生 149 次整列抽字、
        1788 次读列图）。抽字只依赖本页的 cells、列图、本步参数：按 cells 产物 sha、列图页戳、参数记忆，
        戳取不到就不记。返回的字块是副本，调用方改了也不污染缓存。结果逐字节不变。"""
        memo = self._page_memo(ctx, page, col)
        if memo is None:
            return self._extract_column(ctx, page, cc, img, self._page_frame_lines(ctx, page, cells))
        if "frame" not in memo:
            memo["frame"] = self._page_frame_lines(ctx, page, cells)
        got = memo["cols"].get((col, alt))
        if got is None:
            got = memo["cols"][(col, alt)] = self._extract_column(ctx, page, cc, img, memo["frame"])
        return [(inst, None if patch is None else patch.copy()) for inst, patch in got]

    def render(self, ctx: RunContext, kind_id: str, key: str) -> np.ndarray:
        full_key = key
        key, alt_id, sub = parse_alt_key(key)
        alt = alt_id or False            # 记忆键：主切法 False、备选按号（a1、a2…）分开记
        page, col, slot = parse_key(key)
        if col is None or slot is None:
            raise ValueError(f"char_patch 的键必须带列号与 slot: {key}")
        # 本页 cells 产物与列图按页记忆（2026-11-05，A20）：执行机缓存是空的时候下游逐格再生字块，原先每一格都
        # 重读一遍 cells 产物（JSON）、重解一遍整列列图（PNG），一页两百格就是两百遍；史記冷缓存每格 12–20 ms。
        # 记忆键同 `_extracted`（cells 产物 sha、列图页戳、本步参数），戳取不到就不记；列图给副本。结果逐字节不变。
        memo = self._page_memo(ctx, page, col)
        cells: PageCells = memo.get("cells") if memo is not None else None
        if cells is None:
            cells = ctx.product("cells", page)
            if memo is not None:
                memo["cells"] = cells
        cc = (alt_col(cells.alt_columns, col, alt_id) if alt else cells.column(col))
        if cc is None or not cc.ok:
            raise KeyError(f"第 {page} 页第 {col} 列没有可用的字格")
        if not alt and not sub and any(c.slot == slot and _straddle_partner(c) for c in cc.cells):
            got = straddle_patch(ctx, page, cells, col, slot, ctx.params_for(self).padding_ratio)  # type: ignore[attr-defined]
            if got is not None:
                return got[0]
        cimg = memo["imgs"].get(col) if memo is not None else None
        if cimg is None:
            cimg = _col_image(ctx, column_key(page, col), ctx.params_for(self))
            if memo is not None:
                memo["imgs"][col] = cimg
        img = cimg.copy()
        if ctx.params_for(self).inner_frame_cut:  # type: ignore[attr-defined]
            wins: PageWindows = merged_windows(ctx, page)
            wrec = wins.column(col)
            mkey = (ctx.book.id, page, self._inner_memo_stamp(ctx, page), repr(ctx.params_for(self)))
            if mkey not in _INNER_MEMO:
                while len(_INNER_MEMO) >= _RENDER_MEMO_MAX:
                    _INNER_MEMO.pop(next(iter(_INNER_MEMO)))
                _INNER_MEMO[mkey] = self._inner_frame_lines(ctx, page, cells, wins)
            inner = _INNER_MEMO[mkey]
            if inner and wrec is not None:
                mapper = ColumnMapper.of(wins.page_size[0], wrec)
                if ctx.params_for(self).inner_frame_only:  # type: ignore[attr-defined]
                    img = restore_trimmed_ends(img, ctx.image("column_raw", column_key(page, col)), wrec, inner, mapper)
                img = cut_inner_frame(img, mapper, inner,
                                      raised=bool(wrec.raised or wrec.head_raise_inner_y),
                                      keep_cross=bool(ctx.params_for(self).inner_frame_keep_cross),  # type: ignore[attr-defined]
                                      cross_max_w=float(ctx.params_for(self).inner_frame_cross_max_w),  # type: ignore[attr-defined]
                                      snap=_snap_reach(ctx.params_for(self), cc.period),
                                      cross_stop=bool(ctx.params_for(self).inner_frame_cross_stop))  # type: ignore[attr-defined]
        pos_to_slot = {c.pos: c.slot for c in cc.cells}
        seams = {c.pos: (c.seam_top, c.seam_bottom, c.x0) for c in cc.cells
                 if c.kind == "char" and (c.seam_top or c.seam_bottom)}
        own_trim = OWN_INK_TRIM
        cell_by_pos = {c.pos: c for c in cc.cells if c.kind == "char"}
        own_comps = None
        for inst, patch in self._extracted(ctx, page, col, cc, img, cells, alt):
            pos = int(inst.idx) + 1
            if pos_to_slot.get(pos) == slot and (inst.sub or "") == sub and patch is not None:
                if pos in seams and not sub:
                    patch, _ = _apply_seam(img, patch, tuple(float(v) for v in inst.bbox), *seams[pos])
                elif own_trim and not sub and not inst.sub and getattr(patch, "size", 0) > 0 and pos in cell_by_pos:
                    # 与 _column_chars 同口径（再生字块要与当初写进缓存的逐像素相同）
                    own_comps = _column_comps(img)
                    patch, _ = _own_ink_trim(img, patch, tuple(float(v) for v in inst.bbox), cell_by_pos[pos], own_comps)
                return patch
        raise KeyError(f"再生不出字块: {full_key}")


def _extra_alt_id(cc: ColumnCells) -> str | None:
    """备选列在字块键、ColumnChars 上用的号：a2 起原样给；a1 与没有 alt_id 的（单份备选）给 None——键仍是 …alt、
    产出列不带 alt_id，和只有一份备选时逐字节相同。"""
    return cc.alt_id if cc.alt_id not in (None, "a1") else None


def _patch_clean_hook(ctx: RunContext):
    """这册书的发前清格实现（`impl/keben/patch_clean.clean_column`；缺省 None＝不清）。"""
    import importlib
    from ..core.seg_set import resolve
    return getattr(importlib.import_module(resolve(ctx.book, _PATCH_CLEAN)), "clean_column", None)


_PATCH_CLEAN = "open_guji_cv.impl.keben.patch_clean"
_RENDER_MEMO: dict = {}
_INNER_MEMO: dict = {}     # (书, 页) → 整页内框线（render 逐格再生时不必每格重拟）
_RENDER_MEMO_MAX = 4      # 页数；一页 9 列字块合计几 MB，再生基本按页顺序来


def _apply_seam(img: np.ndarray, patch: np.ndarray, bbox: tuple, seam_top, seam_bottom, cell_x0: float):
    """按折线缝把紧框裁片里属于邻格的像素抹白，再把紧框收到剩余墨迹上。

    缝在列图坐标（每 x 一个 y，x 从格的内容窗口 x0 起）；紧框 bbox = (x0, y0, x1, y1) 也是列图
    坐标。抹白后若有整行/整列空了，紧框相应收缩——邻字拖过格线的那截笔画正是要去掉的。
    """
    from ..seg.seam import mask_outside
    x0, y0, x1, y1 = (int(round(v)) for v in bbox)
    if patch.shape[0] != y1 - y0 or patch.shape[1] != x1 - x0:
        # 裁片与 bbox 不对应（extractor 可能加了 padding），直接从列图重裁
        patch = img[y0:y1, x0:x1]
    masked = mask_outside(patch, seam_top, seam_bottom, y0=y0, x0=x0 - int(round(cell_x0)))
    ink = masked < 128
    rows = np.nonzero(ink.any(axis=1))[0]
    cols = np.nonzero(ink.any(axis=0))[0]
    if rows.size == 0 or cols.size == 0:
        return masked, bbox
    r0, r1, c0, c1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
    return masked[r0:r1, c0:c1], (float(x0 + c0), float(y0 + r0), float(x0 + c1), float(y0 + r1))


_OWN_MIN_H = 0.12      # own_ink_trim：整块连通墨高占格高不到这么多的是污点碎屑，不动（金标把背景污点算在框内）
_OWN_IN_MAX = 0.30     # 整块连通墨落在本框内的不超过这么多、且质心在本格行区间外，才算邻字探进来的残笔
_OWN_MIN_GAIN = 0.03   # 各边收缩都不到格高这么多的不动（脉经 1:40:7:1 两边各收 2px，金标把边缘墨算在框内）
_OWN_KEEP = 0.8        # 抹完框内墨不到原来这么多就不动（两字笔画相连的别抹掉本字：汉书 02:2:8:18「會」下半「日」连着下字，占框内墨 0.33）


def _col_image(ctx, key, p):
    """列图；`rebinarize` 开时二值化（见参数说明）。"""
    img = ctx.image("column_image", key)
    if getattr(p, "rebinarize", False) and img is not None and img.ndim == 2:
        img = np.where(img < 128, 0, 255).astype(np.uint8)
    return img


def _column_comps(img: np.ndarray):
    """整列图的 8 连通墨块（own_ink_trim 用；整块算质心与面积，不被字框切片截断）。"""
    import cv2
    if img.ndim != 2:
        return None
    return cv2.connectedComponentsWithStats((img < 128).astype(np.uint8), connectivity=8)


def _own_ink_trim(img: np.ndarray, patch: np.ndarray, bbox: tuple, cell, comps):
    """框内墨块按**整块**判归属：质心落在本格 [y0,y1] 之外、且整块大半在框外的（邻字探进框的笔画，含被框截成薄片的）抹白，
    框收到剩余墨（只收不放）。"""
    if comps is None:
        return patch, bbox
    x0, y0, x1, y1 = (int(round(v)) for v in bbox)
    if y1 <= y0 or x1 <= x0:
        return patch, bbox
    if patch.shape[:2] != (y1 - y0, x1 - x0):
        return patch, bbox          # 字块带外扩留白、与框不对应：不动
    n, lab, st, cen = comps
    sub = lab[y0:y1, x0:x1]
    ids, inside = np.unique(sub[sub > 0], return_counts=True)
    if ids.size < 2:
        return patch, bbox
    cell_h = float(cell.y1 - cell.y0)
    drop = []
    for i, k in zip(ids, inside):
        tot = float(st[i, 4])
        if st[i, 3] < _OWN_MIN_H * cell_h:
            continue
        if cell.y0 <= cen[i][1] <= cell.y1:
            continue
        if k / tot <= _OWN_IN_MAX:
            drop.append(i)
    if not drop:
        return patch, bbox
    gone = np.isin(sub, drop)
    keep_mask = (patch < 128 if patch.ndim == 2 else patch.min(axis=2) < 128) & ~gone
    if keep_mask.sum() < _OWN_KEEP * float(((patch < 128) if patch.ndim == 2 else (patch.min(axis=2) < 128)).sum()):
        return patch, bbox
    if not keep_mask.any():
        return patch, bbox
    rows = np.nonzero(keep_mask.any(axis=1))[0]
    cols = np.nonzero(keep_mask.any(axis=0))[0]
    r0, r1, c0, c1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
    # 只收被抹的墨确实探出的那几边：抹掉的墨没越过剩余墨的边，这条边留原位（框本来比墨宽的留白、金标算在框内的边缘碎墨不动；史記 42:2:6:4）
    grows = np.nonzero(gone.any(axis=1))[0]
    gcols = np.nonzero(gone.any(axis=0))[0]
    h, w = gone.shape
    if not grows[0] < r0:
        r0 = 0
    if not grows[-1] + 1 > r1:
        r1 = h
    if not gcols[0] < c0:
        c0 = 0
    if not gcols[-1] + 1 > c1:
        c1 = w
    if max(c0, (x1 - x0) - c1, r0, (y1 - y0) - r1) < _OWN_MIN_GAIN * cell_h:
        return patch, bbox
    masked = patch.copy()
    masked[gone] = 255
    return masked[r0:r1, c0:c1], (float(x0 + c0), float(y0 + r0), float(x0 + c1), float(y0 + r1))


_SPARE_IN, _SPARE_OUT, _SPARE_EXT = 0.5, 0.35, 0.3   # 跨框笔画留下的门槛（_manual_fit_crop）
_FOREIGN_KEEP = 0.2    # drop_foreign：抹完框内墨不到原来这么多就不抹
_FOREIGN_IN_MAX = 0.3  # drop_foreign：连通墨在框内的不超过这么多才算邻字残笔（两字笔画相连、切缝从中间过的常在 0.35–0.45，
                       # 13:6「薏」心的卧钩连着下字「苡」0.37，抹了丢本字笔画；脉经 44:4「上」头上「羮」撇捺 0.23）


def _manual_fit_crop(img: np.ndarray, box: tuple[float, float, float, float],
                     padding_ratio: float, drop_foreign: bool = False
                     ) -> tuple[tuple[int, int, int, int], np.ndarray, float, float]:
    """`_manual_fit_crop_ex` 去掉墨框的四元组版（旧调用点）。"""
    r = _manual_fit_crop_ex(img, box, padding_ratio, drop_foreign)
    return r[0], r[1], r[2], r[3]


def _manual_fit_crop_ex(img: np.ndarray, box: tuple[float, float, float, float],
                        padding_ratio: float, drop_foreign: bool = False,
                        clamp_v: tuple[bool, bool] = (False, False)
                        ) -> tuple[tuple[int, int, int, int], np.ndarray, float, float, tuple[int, int, int, int]]:
    """人工定框格（`manual_ink_fit`）：框内收到墨迹 → 外扩 padding → 框外抹白。

    返回 (裁块 x0,y0,x1,y1, 图块, 墨宽, 墨高, 墨框 ix0,iy0,ix1,iy1——外扩 padding 之前，产物 bbox 取它)。框内没有够大的墨就按框本身当墨框。小于框面积 0.2%（至少 4 像素）
    的碎墨不撑墨框（纸屑、邻字飞白），但仍留在图块里。

    跨框笔画（2026-11-11 SJ）：人画的框常比字紧一点，本格字的笔画伸出框外一截（田的左竖、正的末横）。
    一块连通墨大半（≥`_SPARE_IN`）在框内、框外部分不超过 `_SPARE_OUT` 且伸出不超过框高／宽的 `_SPARE_EXT`，
    算本格的字：整块留下、撑墨框，不抹白。邻字伸进来的笔画大半在框外，照旧抹。

    `drop_foreign`（`manual_ink_fit_foreign`）：邻字伸进来的笔画落在框内的那截也抹白、不撑墨框——外扩窗口里框内部分不到三成的
    连通墨算邻字的；抹完框内墨不到原来两成就整格不抹（切缝整个错位时宁可留着）。

    `clamp_v`（上、下）：该侧框边与相邻钉框紧贴（间隙 ≤1.5px）时，跨框笔画不许从这一侧伸出——紧贴的邻钉框就是人定的字间切缝，
    伸出的是邻字的笔画（脉经 2:35:2 钉框首尾相接，跨框块带着邻字上下笔，产物框压进邻格 11–27px，CV2 12-21）。"""
    import cv2
    h, w = img.shape[:2]
    bx0, by0 = max(0, int(round(box[0]))), max(0, int(round(box[1])))
    bx1, by1 = min(w, int(round(box[2]))), min(h, int(round(box[3])))
    ix0, iy0, ix1, iy1 = bx0, by0, bx1, by1
    spare = None                                   # (rx0, ry0, 掩码)：框外要留的本格笔画
    foreign = None                                 # 框内要抹白的邻字墨；退化框（宽或高为 0）不进下面的分支，也得有值
    if bx1 > bx0 and by1 > by0:
        mx = int(round(_SPARE_EXT * (bx1 - bx0))) + 1
        my = int(round(_SPARE_EXT * (by1 - by0))) + 1
        rx0, ry0 = max(0, bx0 - mx), max(0, by0 - my)
        rx1, ry1 = min(w, bx1 + mx), min(h, by1 + my)
        big = (img[ry0:ry1, rx0:rx1] < 128).astype(np.uint8)
        _, lab, st, _ = cv2.connectedComponentsWithStats(big, connectivity=8)
        inner = lab[by0 - ry0:by1 - ry0, bx0 - rx0:bx1 - rx0]
        ids, cnt = np.unique(inner[inner > 0], return_counts=True)
        keep_ids = []
        for i, k in zip(ids, cnt):
            a = int(st[i, cv2.CC_STAT_AREA])
            if k < a and k >= _SPARE_IN * a and a - k <= _SPARE_OUT * a:
                cx, cy = st[i, cv2.CC_STAT_LEFT] + rx0, st[i, cv2.CC_STAT_TOP] + ry0
                cx1, cy1 = cx + st[i, cv2.CC_STAT_WIDTH], cy + st[i, cv2.CC_STAT_HEIGHT]
                # 碰到外扩区边沿＝块还没看全，不算
                if cx > rx0 or rx0 == 0:
                    if cy > ry0 or ry0 == 0:
                        if cx1 < rx1 or rx1 == w:
                            if cy1 < ry1 or ry1 == h:
                                keep_ids.append(i)
        ink = (img[by0:by1, bx0:bx1] < 128).astype(np.uint8)
        if drop_foreign and ids.size:
            areas = st[ids, cv2.CC_STAT_AREA]
            fids = ids[cnt <= _FOREIGN_IN_MAX * areas]
            if fids.size:
                fm = np.isin(inner, fids)
                n_ink = int(ink.sum())
                if n_ink and int(ink[~fm].sum()) >= _FOREIGN_KEEP * n_ink:
                    ink = ink * (~fm).astype(np.uint8)
                    # 抹白时外扩 2px 去掉笔画边上的灰边（< 128 才算墨，边上 128–254 的灰像素不在连通体里），不碰本格的墨
                    foreign = cv2.dilate(fm.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2).astype(bool) & (ink == 0)
        n, _, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
        keep = stats[1:][stats[1:, cv2.CC_STAT_AREA] >= max(4, 0.002 * ink.size)]
        if len(keep):
            ix0 = bx0 + int(keep[:, cv2.CC_STAT_LEFT].min())
            iy0 = by0 + int(keep[:, cv2.CC_STAT_TOP].min())
            ix1 = bx0 + int((keep[:, cv2.CC_STAT_LEFT] + keep[:, cv2.CC_STAT_WIDTH]).max())
            iy1 = by0 + int((keep[:, cv2.CC_STAT_TOP] + keep[:, cv2.CC_STAT_HEIGHT]).max())
            if keep_ids:
                m = np.isin(lab, keep_ids)
                if clamp_v[0]:
                    m[:max(0, by0 - ry0), :] = False
                if clamp_v[1]:
                    m[max(0, by1 - ry0):, :] = False
                ys, xs = np.nonzero(m)
                if ys.size:
                    ix0, iy0 = min(ix0, rx0 + int(xs.min())), min(iy0, ry0 + int(ys.min()))
                    ix1, iy1 = max(ix1, rx0 + int(xs.max()) + 1), max(iy1, ry0 + int(ys.max()) + 1)
                    spare = (rx0, ry0, m)
    iw, ih = ix1 - ix0, iy1 - iy0
    pad = padding_ratio * max(iw, ih)
    x0, y0 = max(0, int(round(ix0 - pad))), max(0, int(round(iy0 - pad)))
    x1, y1 = min(w, int(round(ix1 + pad))), min(h, int(round(iy1 + pad)))
    patch = img[y0:y1, x0:x1].copy()
    if patch.size:
        outside = np.ones(patch.shape[:2], dtype=bool)
        outside[max(0, by0 - y0):max(0, by1 - y0), max(0, bx0 - x0):max(0, bx1 - x0)] = False
        if spare is not None:
            rx0, ry0, m = spare
            full = np.zeros((h, w), dtype=bool)
            full[ry0:ry0 + m.shape[0], rx0:rx0 + m.shape[1]] = m
            outside &= ~full[y0:y1, x0:x1]
        if foreign is not None:
            fz = np.zeros((h, w), dtype=bool)
            fz[by0:by1, bx0:bx1] = foreign
            outside |= fz[y0:y1, x0:x1]
        patch[outside] = 255
    return (x0, y0, x1, y1), patch, float(iw), float(ih), (ix0, iy0, ix1, iy1)


def _roster_crops(book: str, page: int, cc: ColumnCells, img: np.ndarray,
                  padding_ratio: float, ink_fit: bool = False,
                  drop_foreign: bool = False, fit_clamp: bool = False) -> list[tuple[object, np.ndarray | None]]:
    """职名列（Step3 `roster_pages` 分支切的列，overview#450）：每格按它自己的字框裁。

    正文链按 pos 满宽裁、雙行 a/b 合成一格再从缝拆——前提是两行逐格对齐、一格一字
    满宽。职名列两条都不成立：雙行两行相位不齐（按 pos 并 y 会一格裹进上下两字），
    「臣」偏右小字可能与官衔末字 y 重叠。Step3 已给了逐字紧框（x0..x1, y0..y1），
    这里外扩 padding 直接裁，不再过 CharExtractor 的网格收缩。

    `ink_fit`（人工定框列且开了 `manual_ink_fit`）：人画的框常是满宽网格框，先收到框内墨迹再外扩、框外抹白
    （`_manual_fit_crop`），不把上下邻字带进图块。"""
    from ..clustering.extractor import CharInstance
    h, w = img.shape[:2]
    out: list[tuple[object, np.ndarray | None]] = []
    for c in sorted(cc.cells, key=lambda c: (c.pos, c.sub or "")):
        bw, bh = c.x1 - c.x0, c.y1 - c.y0
        if c.kind == "blank":
            # Step3 判（或人钉）成空位的格：不裁图块、记 empty——和正文链一致（`type` 默认 empty）。以前一律记 char 并裁图，
            # 版框／印迹被下游认成字（全唐文 040:86:9:1 钉 blank 的首格出「卜」，054:84:9、057:90:9、060:195:9 同；GM2 12-03）
            out.append((CharInstance(
                id=f"{book}:{page}:{cc.col}:{c.slot}{c.sub or ''}", book=book, page=str(page),
                col=cc.col, idx=c.pos - 1, bbox=(float(c.x0), float(c.y0), float(c.x1), float(c.y1)),
                cell_type="empty", ocr_text=None, ocr_confidence=0.0, patch_path="",
                ink_ratio=0.0, height=float(bh), width=float(bw), flags=[], sub=c.sub), None))
            continue
        if ink_fit:
            # 同行（同 sub）上下紧贴的钉框：跨框笔画不许往紧贴那侧伸（_manual_fit_crop_ex clamp_v）
            cv_ = (False, False) if not fit_clamp else (any(o is not c and o.kind != "blank" and (o.sub or "") == (c.sub or "") and abs(o.y1 - c.y0) <= 1.5
                       and min(o.x1, c.x1) - max(o.x0, c.x0) > 0.5 * min(o.x1 - o.x0, bw) for o in cc.cells),
                   any(o is not c and o.kind != "blank" and (o.sub or "") == (c.sub or "") and abs(o.y0 - c.y1) <= 1.5
                       and min(o.x1, c.x1) - max(o.x0, c.x0) > 0.5 * min(o.x1 - o.x0, bw) for o in cc.cells))
            (x0, y0, x1, y1), patch, bw, bh, tight = _manual_fit_crop_ex(
                img, (c.x0, c.y0, c.x1, c.y1), padding_ratio, drop_foreign=drop_foreign, clamp_v=cv_)
        else:
            pad = padding_ratio * max(bw, bh)
            x0, y0 = max(0, int(round(c.x0 - pad))), max(0, int(round(c.y0 - pad)))
            x1, y1 = min(w, int(round(c.x1 + pad))), min(h, int(round(c.y1 + pad)))
            patch = img[y0:y1, x0:x1]
        ink = float((patch < 128).mean()) if patch.size else 0.0
        inst = CharInstance(
            id=f"{book}:{page}:{cc.col}:{c.slot}{c.sub or ''}", book=book, page=str(page),
            col=cc.col, idx=c.pos - 1, bbox=(float(x0), float(y0), float(x1), float(y1)),
            cell_type="char", ocr_text=None, ocr_confidence=0.0, patch_path="",
            ink_ratio=ink, height=float(bh), width=float(bw), flags=[], sub=c.sub)
        if ink_fit:
            inst.tight_box = tuple(float(v) for v in tight)   # 产物 bbox 贴墨：padding 外扩会把钉框外的版框黑带框进来
        out.append((inst, patch))
    return out
