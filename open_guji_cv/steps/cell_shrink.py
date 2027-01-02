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



from .cell_shrink_params import (
    MANUAL_INK_FIT_REV,
    InkMarkParams,
    InkTrimParams,
    SpeckCleanParams,
    SideRuleTrimParams,
    _DROP_IF_NONE,
    _DROP_IF_OFF,
    _DROP_IF_ON,
    _DROP_IF_OFF_HASHING,
    MIN_INK_RATIO,
    TAIL_ONE_ABS,
    JIAZHU_FROM_STEP3,
    LONG_RULE_OUTER_ONLY,
    OWN_INK_TRIM,
    STRATEGY,
    PADDING_RATIO,
    CellShrinkParams,
)
from .cell_shrink_frame import (
    rule_cols_extend,
    _is_frame_bar_in_box,
    side_rule_trim_box,
    _trim_side_rules,
    SIDE_RULE_FLAG,
    _trim_end_rule,
    STRADDLE_FLAG,
    STRADDLE_INTO_FLAG,
    _straddle_partner,
    straddle_patch,
    _open_segments,
    _seg_of,
    _reading_lines,
    link_frames,
    _apply_straddle,
    frame_band_placeholder,
    _upright,
    FRAME_BAR_MAX_H,
    FRAME_BAR_MIN_W,
    FRAME_BAR_TOP,
    INNER_INK_THRESHOLD,
    INNER_CUT_MARGIN,
    _col_y_for_page_y,
    INNER_CROSS_RUN,
    INNER_CROSS_TALL,
    _cross_cols,
    LINE_EDGE_SPAN,
    _local_line_edge,
    _snap_rows,
    SNAP_COV,
    SNAP_L_MIN,
    SNAP_LINE_ROWS,
    SNAP_REACH,
    _snap_reach,
    cut_inner_frame,
    clip_box_to_inner,
    RESTORE_LINE_COV,
    restore_trimmed_ends,
    END_INK_T,
    END_LINE_COV,
    END_DOT_LINE_COV,
    END_EDGE_FRAC,
    END_DOT_RUNS,
    END_FRINGE_COV,
    END_BLANK_COV,
    END_TOUCH_EXT,
    END_CLIP_MIN,
    END_CLIP_LOOSE,
    END_LINE_MIN_ROWS,
    END_REACH,
    END_REACH_HEAD,
    END_GROW_MIN,
    END_DOT_MAX_AREA,
    END_DOT_MIN_AREA,
    END_DOT_NEAR,
    END_DOT_ASPECT,
    END_DOT_LINE_GAP,
    END_SIDE_MARGIN,
    _end_line_rows,
    _end_line_edge,
    _end_grow_x,
    _end_loose_ink,
    refit_end_box,
    END_REFIT_FLAG,
    _apply_end_refit,
    _is_raised_frame_bar,
    apply_frame_detect,
    frame_stage,
    inner_frame_lines,
    page_frame_lines,
)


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
            out[1] = min(out[1], max(0, gap[1] - p.max_px)) if gap[1] > g0[1] else 0
            out[3] = min(out[3], max(0, gap[3] - p.max_px)) if gap[3] > g0[3] else 0
        if iw < p.flat_ratio * ih:
            out[0] = min(out[0], max(0, gap[0] - p.max_px)) if gap[0] > g0[0] else 0
            out[2] = min(out[2], max(0, gap[2] - p.max_px)) if gap[2] > g0[2] else 0
    return tuple(out)  # type: ignore[return-value]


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


def _check_box_order(bbox, where: str) -> None:
    """字框反框（x1<x0 或 y1<y0）一律报错，不往下游交（汉书 01 p61：人钉格换算后落到列图外，产物出 [200,271,195,400]）。"""
    if bbox[2] < bbox[0] or bbox[3] < bbox[1]:
        raise ValueError(f"cell_shrink：{where} 字框反框 bbox_col={list(bbox)}（x1<x0 或 y1<y0）；"
                         f"多半是整列钉与现行列窗对不上，先查册配置列线／钉子列号")



@register_step
class CellShrinkStep(Step):
    spec = StepSpec(
        id="cell_shrink", title="2e 字框压缩", version="1.26", unit="cell",   # 1.26：inner_frame_cut、inner_frame_profile 缺省开（三套书都开着，Sheldon 11-06 定；写 false 的书参数 dump 与以前相同）；1.25：书级开关 inner_frame_cut——整页拟双边版框内框细线（seg.frame_line），列图上线和线外统一抹白再切字块（殿本新图源列首列尾挂着的一截框线，Sheldon 11-04）；1.24：夹注拆 a/b 跨中缝的连通体，少的一侧伸过中缝超过那侧半宽 1/4 的不整块归边、照中缝切（两行字笔画相碰连成一块，整块归边把另一行整个小字吞进对侧；史記 02:5:3:13a「魏人」，SJ 报，extractor.JIAZHU_SIDE_DEPTH）；1.23：图块最外侧落在本列字缘以外的窄段，在整列条带里上下贯穿 1.6 格以上、或在列端格里连到格外沿（版框拐角）的，是界行／版框竖线，抹白；夹注格不剥（extractor.strip_long_rule；第 9 列列尾「取」「錄」「也」，A23 送审 26 格）；1.22：列端剥框线越过写本框线的毛边判字与线之间的白行，并连毛边一起剥（史記列首格顶线残留，SJ 经 #805 检查器报）；1.21：列端条带按版框提示找框线，容差按格高算、提示以内连着上面笔画的横不当下框（新图 0.69 倍，死 40 行够到半格，「士」「王」「二」底横被当框截掉）；夹注拆 a/b 跨中缝的连通体墨大半在一侧就整块归那侧（右行字越线被切半）（GUJI-748）；1.20：全页框线线位找到版框往内 0.8 格并记线厚，跨度不满 0.85 的实线位置、厚度对上线位也剥（双边框内框贴字脚，vol06 p112「而」）；1.19：列端剥框线认双边框之间的连墨与又厚又满的粗版框（「乾」「者」「尚」）；1.18：归属图里跨格界、不算小部件的连通体整块归墨多的那格（原按伸得深的那格，「上」的底横左段被分给「下」）；1.17：整列先分好每个墨像素归哪格（extractor.partition_strip），图块只留本格的墨，替掉 pad 裁块后的逐块清理；1.16：两字粘成一块、跨格界两边都伸得深的连通体按格界切开（extractor.clip_unions_at_line）；1.15：跨格界部件伸进本格超过 0.1 格就不挪（NEIGHBOR_PART_DEPTH）；1.14：小印压着的字也打 seal_region 旗（occlusion.page_occluded 第 4 期）；1.13：跨格界、墨大半在格界外的邻字部件从本格抹掉（extractor.drop_neighbor_parts）；1.12：seal_region 旗改按印章定位 `seals` 的大印框（occlusion.page_occluded）；1.11：全页框线线位上认淡框线（page_frame_line_offsets）；1.10：列首／列尾格里横贯内容窗口的版框细线（双边框内框）连同线外抹白（extractor.strip_frame_line）；1.9：逐列格位表认下的字格（Step3 layout_char）不进列端渣格闸，列尾「一」不再判渣；1.8：职名列按 Step3 字框各自裁（overview#450）；1.7：夹注拆法一律照 Step3（jiazhu_from_step3，overview#436）
        consumes=("cells", "column_windows", "column_image"), optional_consumes=("seals", "raw_page", "column_raw", "column_bands", "column_ends"),
        optional_consumes_when=(("raw_page", "inner_frame_cut"), ("raw_page", "frame_detect"), ("column_raw", "inner_frame_only")),
        produces=("char_index", "char_patch"),
        params=CellShrinkParams,
        # ⚠️ 读了 `ctx.book.frame_bar_strategy` 就必须在这里声明，否则换了策略
        # 产物还报「新鲜、跳过」，改了等于没改（feedback_fingerprint_book_deps）。
        book_deps=("frame_bar_strategy",),
        code_deps=("open_guji_cv.clustering.extractor", "open_guji_cv.clustering.bar_rules", "open_guji_cv.clustering.crop_quality",
                   "open_guji_cv.clustering.frame_bar_strategy", "open_guji_cv.seg.seam", "open_guji_cv.seg.frame_line", "open_guji_cv.seg.end_rule", "open_guji_cv.seg.frame_strip", "open_guji_cv.seg.frame_detect", "open_guji_cv.seg.patch_line", "open_guji_cv.seg.ring_read", "open_guji_cv.seg.stroke_owner",
                   "open_guji_cv.steps.occlusion", "open_guji_cv.steps.seal_detect",
                   "open_guji_cv.impl.keben.patch_clean", "open_guji_cv.steps._colview",
                   "open_guji_cv.steps.cell_shrink_params", "open_guji_cv.steps.cell_shrink_frame"),
    )

    # ── 一列 ──────────────────────────────────────────────────────────
    def _inner_frame_lines(self, ctx: RunContext, page: int, cells: PageCells, wins: PageWindows) -> dict:
        """整页拟上下两道内框细线（委托 `cell_shrink_frame.inner_frame_lines`）。"""
        return inner_frame_lines(ctx, page, cells, wins, ctx.params_for(self))  # type: ignore[arg-type]

    def _page_frame_lines(self, ctx: RunContext, page: int, cells: PageCells) -> dict:
        """全页框线线位与线厚（委托 `cell_shrink_frame.page_frame_lines`）。"""
        return page_frame_lines(ctx, page, cells, ctx.params_for(self), _col_image)  # type: ignore[arg-type]

    def _extract_column(self, ctx: RunContext, page: int, cc: ColumnCells,
                        img: np.ndarray, frame_lines: dict | None = None,
                        *, raw_page: np.ndarray | None = None,
                        mapper: ColumnMapper | None = None
                        ) -> list[tuple[object, np.ndarray | None]]:
        from ..clustering.extractor import CharExtractor
        p: CellShrinkParams = ctx.params_for(self)  # type: ignore[assignment]
        # blank_frame_keep 已收成固定开
        cells_in, band_pos = frame_band_placeholder(cc.cells) if "roster" not in cc.flags else (cc.cells, set())
        if "roster" in cc.flags:
            rp = _roster_crops(ctx.book.id, page, cc, img, PADDING_RATIO,
                               ink_fit=p.manual_ink_fit and "manual_cells" in cc.flags,
                               # manual_ink_fit_foreign 已收成固定开；manual_fit_clamp 已收成固定关
                               drop_foreign=not any(f.startswith("alt_cells") for f in cc.flags),
                               fit_clamp=False)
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
                     # frame_band_dense／frame_line_tail_all 已收成固定开
                     "frame_band_dense": True,
                     "frame_line_tail_all": True},
            "columns": [{"index": cc.col, "left_x": float(x0), "right_x": float(x1),
                         "cell_left_x": float(x0), "cell_right_x": float(x1), "cells": cells}],
        }
        ex = CharExtractor(padding_ratio=PADDING_RATIO, min_ink_ratio=MIN_INK_RATIO,
                           strategy=STRATEGY, frame_guard=p.frame_guard)
        if raw_page is None and callable(getattr(ctx, "raw_page", None)):
            if callable(getattr(ctx, "has_product", None)) and ctx.has_product("column_windows", page):
                raw_page = ctx.raw_page(page)
        if raw_page is not None and raw_page.ndim == 3:
            raw_page = raw_page[..., 0] if raw_page.shape[2] == 1 else np.asarray(raw_page.mean(axis=2), dtype=raw_page.dtype)
        if mapper is None and raw_page is not None and callable(getattr(ctx, "has_product", None)) and ctx.has_product("column_windows", page):
            wins_c: PageWindows = merged_windows(ctx, page)
            wrec_c = wins_c.column(cc.col)
            if wrec_c is not None:
                mapper = ColumnMapper.of(wins_c.page_size[0], wrec_c)
        cont_map = mapper.to_page_tl if (raw_page is not None and mapper is not None) else None
        pairs = ex.extract_page(img, grid, ctx.book.id, str(page),
                                cont_img=raw_page if cont_map is not None else None,
                                cont_map=cont_map)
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


    def _frame_stage(self, ctx: RunContext, page: int, img: np.ndarray, cc: ColumnCells, pairs: list, p: CellShrinkParams,
                     strip_outside: bool = True) -> list:
        """整列找框抹线＋逐格 frame_strip 兜底（委托 `cell_shrink_frame.frame_stage`）。"""
        return frame_stage(ctx, page, img, cc, pairs, p, strip_outside=strip_outside)

    @staticmethod
    def _apply_frame_detect(ctx: RunContext, page: int, img: np.ndarray, cc: ColumnCells, pairs: list, fp: FrameDetectParams) -> set[int]:
        """整列找框（委托 `cell_shrink_frame.apply_frame_detect`）。"""
        return apply_frame_detect(ctx, page, img, cc, pairs, fp)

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
            _apply_straddle(ctx, page, cells, out, PADDING_RATIO)
        _fd = ctx.params_for(self).frame_detect  # type: ignore[attr-defined]
        if _fd is not None and _fd.seam_open:
            link_frames(out)
        if ctx.params_for(self).end_rule_trim is not None:  # type: ignore[attr-defined]
            _trim_end_rule(ctx, page, out, ctx.params_for(self).end_rule_trim)  # type: ignore[attr-defined]
        if ctx.params_for(self).side_rule_trim is not None:  # type: ignore[attr-defined]
            _trim_side_rules(ctx, page, out, ctx.params_for(self).side_rule_trim)  # type: ignore[attr-defined]
        if ctx.params_for(self).ink_trim is not None:  # type: ignore[attr-defined]
            _trim_ink(ctx, page, out, ctx.params_for(self).ink_trim)  # type: ignore[attr-defined]
        if ctx.params_for(self).ink_marks is not None:  # type: ignore[attr-defined]
            _mark_ink(ctx, page, out, ctx.params_for(self).ink_marks)  # type: ignore[attr-defined]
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
        for inst, patch in self._extract_column(ctx, page, cc, img, frame_lines, mapper=mapper):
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
            # 人钉列（格网链 manual_cells 旗、free 链按列钉子）里的格是人定的，任何情况下不按框条记空
            frame_bar = ("roster" not in cc.flags and "manual_cells" not in cc.flags
                         and _is_raised_frame_bar(slot, cell_type, bbox, cc, img)
                         and not ("free" in cc.flags and _free_pinned(ctx.book.id, page, cc.col)))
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
            got = straddle_patch(ctx, page, cells, col, slot, PADDING_RATIO)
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
    """列图（原 `rebinarize` 开关已收成固定关）。"""
    return ctx.image("column_image", key)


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


def _free_pinned(book: str, page: int, col: int) -> bool:
    """free 链这一列有没有按列钉子（只在要按框条记空时才读裁决库）。"""
    from ..feedback.free_pins import resolved_free_pins
    return (page, col) in resolved_free_pins(book)
