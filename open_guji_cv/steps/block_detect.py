"""自由版式 Step1：原图 → 版框、长线、文字块（`layout_blocks`）。

坊刻本（yxat 起）没有固定格网、多半没有界行、一页可能分上下栏或好几格。这一步只回答
「页上有哪几块文字、按什么顺序读」，块内分列交给 Step2 `column_trace`。
人标的 `layout_hints` 优先：整页 skip、人圈的块、每块列数／列距提示都在这里落进产物。
找到框后先按框线把页面拉正（impl/free/free_rectify.py`，产物 `warp`），后面都在拉正后的图上做；
1.8 起人标 splits 处的分栏线也一起拉成水平。
1.10 起人标块格式 `fmt`（plain／mixed）落进产物，Step3 按它选切字流程；块有块号 `label`（版面树按层编 1a、1b，见 `tree_label`）。
自动分出的块再按版心裁一刀（`banxin` 参数说版心在哪侧；yxat 是奇数页在左）。
算法在 impl/free/free_blocks.py`，提示的写法在 `utils/layout_hints.py`。
"""

from __future__ import annotations

import cv2
import numpy as np
from pydantic import BaseModel, model_serializer

from ..core.anchor import bbox_tl_to_tr, x_tl_to_tr
from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..products.kinds.free_layout import BlockRec, LayoutBlocks, RuleRec
from ..impl.free.free_blocks import (SPINE_MODES, Block, Frame, SplitParams, block_vrules, cut_pieces, find_banxin, find_banxin_gap, find_banxin_grid,
                                 find_frame, find_rules, ink_mask, line_maps, snap_cut, snap_frame_edges, spine_sides,
                                 split_region, thin_vlines, tree_blocks)
from ..impl.free.free_rectify import fit_frame_curves, make_warp, rectify_gray, trace_hline
from ..utils.layout_hints import parse_layout_hints


class BlockDetectParams(BaseModel):
    bg_win: int = 51               # 背景中值窗（px）
    ink_ratio: float = 0.72        # 比背景暗过这个比例算墨
    n_strips: int = 8              # 找长线的条带数
    fill: float = 0.8              # 条带里一行墨占比 ≥ 此值、
    run: float = 0.65              # 且最长连续墨段 ≥ 此 × 条带宽，算「这一行是线」
    min_votes: int = 3             # 成线最少条带票数
    frame_votes: int = 4           # 当版框的线最少条带票数
    div_reach: float = 0.95        # 分栏线要首尾贯穿当前区（版心以内）的比例（1.3 起；原 div_span 0.6 会把混排页的半截线当分栏）
    div_cov: float = 0.4           # 细线像素至少盖住区宽的比例，才当一条线
    div_gap: int = 150             # 量贯穿时容许的断口（px；木版磨损、字贴线）
    auto_vsplit: bool = False      # 没人标时也试左右切（混排页）；缺省关：混排页由人标 tree
    split_depth: int = 3           # auto_vsplit 时递归切的层数（上下 → 左右 → 上下）
    banxin: str = "auto"           # 版心在哪侧：auto | left | right | odd_left | odd_right | none
    banxin_min: int = 20           # 版心线离框边的距离范围（px）
    banxin_max: int = 120   # 版心线搜索的最大宽度 px
    banxin_line: float = 0.04      # 细竖线强度（框内列均值）够这个才算版心线
    banxin_pick: str = "strongest"   # strongest｜grid：窗内取最强线（旧）｜册里给了 cols 和 pitch 时，只在使块宽≈cols×pitch 的窗内找版心（缺省关）
    banxin_grid_tol: float = 0.25    # grid：窗宽（块宽容差）＝这个 × 列距；窗内无线取最空竖缝
    banxin_pad: int = 1            # 块裁到版心线里面再让几 px（1.9 起 4→1：字常贴着版心线，让多了切字，Sheldon 10-28 p32）
    banxin_gap: float = 0.35       # 线探不到时，书脊侧最空竖缝的墨 ≤ 此 × 框内中位才算版心分界
    banxin_gap_max: int = 100      # 退路只在框边往里这么远内找缝（再远就是正文列缝了）
    rectify: bool = True           # 1.7 起：按框线把页面拉正（倾斜、透视、弯框），之后各步都在拉正后的图上做
    rectify_splits: bool = True    # 1.8 起：人标 splits 处的分栏线也拉成水平（分段 Coons）
    frame_snap: bool = True        # 1.6 起：框线位置吸到框线墨带的内沿（双线框、粗框线）
    frame_pad: int = 2             # 块边离框线内沿（1.6 起 12→2：本书「边框就是起点」）
    split_pad: int = 0             # 分栏线两边块边离线中心（1.5 起 0：上下两块在分隔线处相接，Sheldon 10-27「两块之间只有一条横线」）
    split_snap: int = 80           # 人标 splits 吸附的范围（px）：范围内有线（不论贯穿与否）吸到盖得最满的线，没有吸到最空的行

    @model_serializer(mode="wrap")
    def _drop_off_switches(self, handler):
        """缺省关的开关不进 dump：没开的册 `params_hash` 与加字段之前逐位相同。"""
        d = handler(self)
        if isinstance(d, dict) and self.banxin_pick == "strongest":
            d.pop("banxin_pick", None)
            d.pop("banxin_grid_tol", None)
        return d


@register_step
class BlockDetectStep(Step):
    spec = StepSpec(
        id="block_detect", title="1b 分块（自由版式）", version="1.10", unit="page",
        consumes=("raw_page",), produces=("layout_blocks",), params=BlockDetectParams,
        code_deps=("open_guji_cv.impl.free.free_blocks", "open_guji_cv.impl.free.free_rectify", "open_guji_cv.utils.layout_hints"),
        book_deps=("layout_hints",),
        parallel_safe=True,
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: BlockDetectParams = ctx.params_for(self)  # type: ignore[assignment]
        hint = parse_layout_hints(getattr(ctx.book, "layout_hints", None)).get(page)
        gray = ctx.raw_page(page)
        H, W = gray.shape[:2]
        out = LayoutBlocks(page=page, width=W, height=H, hinted=hint is not None)
        if hint is not None and hint.type == "skip":
            out.page_type = "skip"
            return {"layout_blocks": out}

        ink = ink_mask(gray, p.bg_win, p.ink_ratio)
        hs, vs = find_rules(ink, p.n_strips, p.fill, p.run, min_votes=p.min_votes)
        frame = find_frame(ink, hs, vs, min_votes=p.frame_votes)
        if p.frame_snap:
            frame = snap_frame_edges(ink, frame)
        if p.rectify:
            # 拉正：框的四条内沿曲线变成矩形 warp["rect"]（就在原框的平均位置，人标坐标照样吸附），
            # 框就取这个矩形，不再重找（书脊一侧的「框」常是纸边，拉正后重找会认成版心线）；长线在新图上重找
            curves = fit_frame_curves(ink, frame, frame.found or {})
            if curves is not None:
                mids = None
                if p.rectify_splits and hint is not None and hint.splits and not hint.tree:
                    # 人标的分栏线也拉成水平（它常和框不平行，Sheldon 10-28 p12）；量不出（没线、空白分栏）就不管
                    m = 0.03 * (frame.right - frame.left)
                    hmap = (thin_vlines(gray.T, p.bg_win, length=11, bridge=41).T > 0.05).astype(np.float32)
                    mids = [c for c in (trace_hline(hmap, y, frame.left + m, frame.right - m) for y in hint.splits)
                            if c is not None]
                out.warp = make_warp(curves, frame, (W, H), mids)
                gray = rectify_gray(gray, out.warp)
                ink = ink_mask(gray, p.bg_win, p.ink_ratio)
                hs, vs = find_rules(ink, p.n_strips, p.fill, p.run, min_votes=p.min_votes)
                left, top, right, bottom = out.warp["rect"]
                frame = Frame(top=top, bottom=bottom, left=left, right=right, found=frame.found)
        # 先认版心：分栏线「贯穿」是对版心以内的版面说的（版心线把栏线截在那里）
        if p.banxin not in SPINE_MODES:
            raise ValueError(f"block_detect.banxin 只能是 {SPINE_MODES}，写的是 {p.banxin!r}")
        sides = spine_sides(p.banxin, page)
        spine, bx = None, None
        if sides:
            prof = thin_vlines(gray, p.bg_win)[int(frame.top):int(frame.bottom)].mean(0)
            band = ink[int(frame.top):int(frame.bottom)].mean(0).astype(np.float32)
            band = cv2.GaussianBlur(band.reshape(1, -1), (9, 1), 2).ravel()
            cp = None if p.banxin_pick != "grid" or hint is None or hint.manual_blocks else (hint.cols_for(0), hint.pitch_for(0))
            got = (find_banxin_grid(prof, band, frame.left, frame.right, sides, cp[0] * cp[1], cp[1], tol=p.banxin_grid_tol)
                   if cp and cp[0] and cp[1] else None)
            spine, bx = got if got is not None else find_banxin(prof, frame.left, frame.right, sides, lo=p.banxin_min,
                                                                hi=p.banxin_max, min_line=p.banxin_line)
            if got is None and spine is not None and bx is None:     # 线太浅：退到书脊一侧最空的竖缝
                bx = find_banxin_gap(band, frame.left, frame.right, spine, lo=p.banxin_min,
                                     hi=p.banxin_gap_max, max_frac=p.banxin_gap)
        pad = p.frame_pad
        x0, x1 = int(frame.left + pad), int(frame.right - pad)
        if bx is not None:
            if spine == "left":
                x0 = max(x0, int(bx) + p.banxin_pad)
            else:
                x1 = min(x1, int(bx) - p.banxin_pad)
        y0, y1 = int(frame.top + pad), int(frame.bottom - pad)

        leaves: list[dict] | None = None             # 版面树的叶子提示（与 blocks 一一对应）
        if hint is not None and hint.manual_blocks:
            blocks = [Block(*b.box, vrules=block_vrules(vs, *b.box), source="hint")  # type: ignore[misc]
                      for b in hint.blocks]
        else:
            hl, vl = line_maps(gray, ink, p.bg_win)
            prm = SplitParams(reach=p.div_reach, min_cov=p.div_cov, gap=p.div_gap, auto_v=p.auto_vsplit,
                              max_depth=p.split_depth, pad=p.split_pad)
            if hint is not None and hint.tree:
                pairs = tree_blocks(hint.tree, hl, vl, ink, x0, y0, x1, y1, prm)
                blocks, leaves = [b for b, _ in pairs], [n for _, n in pairs]
            elif hint is not None and hint.splits:
                # 人标说了切几刀就切几刀：每刀吸到附近盖得最满的线，没线吸到最空的行；不再自动加线
                ys = [snap_cut("h", y, p.split_snap, hl, vl, ink, x0, y0, x1, y1, prm) for y in hint.splits]
                blocks = [Block(x0, a, x1, b, source="hint") for a, b in cut_pieces(y0, y1, ys, prm)]
            else:
                blocks = split_region(hl, vl, x0, y0, x1, y1, prm=prm)
            for b in blocks:
                b.vrules = block_vrules(vs, b.x0, b.y0, b.x1, b.y1)

        def rule_rec(r) -> RuleRec:
            if r.orient == "h":      # y = a + s·x_tl → x_tl = W−1−x_tr
                return RuleRec(orient="h", a=r.a + r.slope * (W - 1), slope=-r.slope,
                               lo=x_tl_to_tr(r.hi, W), hi=x_tl_to_tr(r.lo, W), n_strips=r.n_strips)
            return RuleRec(orient="v", a=x_tl_to_tr(r.a, W), slope=-r.slope,
                           lo=float(r.lo), hi=float(r.hi), n_strips=r.n_strips)

        out.frame = bbox_tl_to_tr((frame.left, frame.top, frame.right, frame.bottom), W)
        out.frame_found = frame.found
        out.spine = spine
        out.banxin = None if bx is None else x_tl_to_tr(bx, W)
        out.rules = [rule_rec(r) for r in (*hs, *vs)]
        def leaf(i: int, k: str, fallback):
            v = leaves[i].get(k) if leaves else None
            return v if v is not None else fallback(i) if hint else None

        out.blocks = [BlockRec(index=i + 1, box=bbox_tl_to_tr((b.x0, b.y0, b.x1, b.y1), W),
                               kind=leaf(i, "kind", hint.kind_for) if hint else "text", source=b.source,
                               cols_hint=leaf(i, "cols", hint.cols_for) if hint else None,
                               pitch_hint=leaf(i, "pitch", hint.pitch_for) if hint else None,
                               ruled=bool(leaf(i, "ruled", hint.ruled_for)) if hint else False,
                               align=hint.align_for(i) if hint else None,
                               fmt=leaf(i, "fmt", hint.fmt_for) if hint else None,
                               label=leaves[i]["_label"] if leaves else str(i + 1),
                               vrules=sorted(x_tl_to_tr(x, W) for x in b.vrules))
                      for i, b in enumerate(blocks)]
        return {"layout_blocks": out}
