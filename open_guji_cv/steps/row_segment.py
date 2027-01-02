"""2d 字间切分（原 Step3 单列文字切分）：清理后列图 → 带类型的字格 + 读序。

包的是 `impl/keben/row_boundaries.segment_column`。输入参数全部来自交接闸（页级 period / ref_w，
列级 content_x / border_top / border_bottom / top_slack）；n_body_slots 来自 Book / 参数。
产物坐标是列图坐标，另带经 Step2 逆映射回原图的 quad_page（规范空间）。
"""

from __future__ import annotations

import importlib.util  # noqa: F401  下面函数里 `import importlib` 后用 importlib.util.find_spec，靠这里先载入子模块
import inspect
import os
import numpy as np
from types import SimpleNamespace
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_serializer, model_validator

from ..core.book import _expand_pages
from ..core import stroke_moves as _stroke_moves
from ..core.spec import page_key, StepSpec, column_key
from ..core.step import RunContext, Step, register_step
from ..products.kinds.cells import CellRec, ColumnCells, CutPointCandidates, PageCells, SeamCandidate, seam_ys
from ..products.kinds.columns import PageWindows
from ..products.kinds.gate import GateManifest
from ..seg.cut_select import ckpt_fingerprint, get_judge, scale_suffix
from ..seg.profile import frame_only_edge_cells as _frame_only_edge_cells, end_band_edge as _end_band_edge
from ..impl.keben.row_grid import fit_page_grids
from ..seg.end_ink import END_FRAME_MARGIN, end_ink_rows
from ..impl.keben import boundary_net as _bnet
from ..seg import judge_grid as _jgrid
from ..seg import seal_fit as _sfit
from ..seg import arbiter as _arb    # 不进 code_deps：只在 `arbiter` 开着或记影子时调，改判据升 ARBITER_REV 让开了的书判过期
from ..seg import big_head as _big_head    # 不进 code_deps：只在 `big_head` 开着时调，改它由 big_head_rev 让开了的书判过期
from ..impl.keben.row_boundaries import slot_mask_from_occupied, _thin_bar, ROW_SPLIT_FLAG, YI_LISTEND_MAX_W, YI_LISTEND_MID
from .row_segment_params import (  # noqa: E402,F401  —— 向后兼容 re-export
    ALT_CUT_REV, BIG_HEAD_MAX_ROWS, BIG_HEAD_MIN_W, COL_SLOTS_SOURCE_KEYS,
    CUT_REPAIR, DEFAULT_LAYOUT, DETECT_BOTTOM_BAR, DETECT_JIAZHU,
    INK_THRESHOLD, JIAZHU_SEAM_PRIOR, JIAZHU_SEAM_SNAP, JIAZHU_TAIL_WIDEN,
    MIN_INK_RATIO, PERIOD_FRAME_CHECK, RAISE_TOL, SEAM_BAND, SHORT_CELL_VETO, TALL_CELL_VETO,
    RowSegmentParams, StraddleMergeParams,
    _COVER_TPL_DEFAULTS, _DROP_IF_DEFAULT, _DROP_IF_OFF, _DROP_IF_ON,
    _FP_CACHE, _JZ_STEP, _RETIRED, _SEAL_INK, _colgold_path, _layout_path, _sig, col_slots_header,
)
from .row_segment_seal import (  # noqa: E402,F401  —— 向后兼容 re-export
    EDGE_BAND, EDGE_ROWS, FRAME_JUNK_CHARLIKE, FRAME_JUNK_RESID,
    SEAL_OVERLAP, SEAL_STROKE, STAIN_GRID_MARGIN, STROKE_AREA, STROKE_FRAC,
    TITLE_FIT_FRAME, TITLE_FIT_INK, TITLE_FIT_LEN_W, TITLE_FIT_PITCH, VLINE_COLS,
    _blank_frame_junk, _blank_page_manual_seals, _clear_seal_top_residue,
    _despeckle, _despeckled_ok, _edge_rows, _in_seal, _is_halftone_seal,
    _page_manual_seals, _page_seals, _ref_count, _restore_layout_body_slots,
    _seal_rim_residue, _seal_rows, _sealed_title_trial, _stroke_mask,
    _title_fit_bounds, _title_gap_cuts, _title_run, _trim_low_ink, _under_stain,
)
from .row_segment_manual import (  # noqa: E402,F401  —— 向后兼容 re-export
    MANUAL_REMAP_FLAG_PX, MANUAL_SHIFT_MAX_COLS, _GEOM_KEYS,
    ManualPinNoGeom, ManualPinOffWindow, ManualPinRepaged,
    _apply_end_absorb, _apply_manual_cells, _apply_thin_strip, _box_ink_ratio,
    _geom_of, _geom_vline, _manual_follow_window, _mid_xs,
    _page_manual_geom, _page_to_col, _pin_sha, _pm_pins, _pm_ref,
    _ref_declared, _ref_has_column, _remap_manual, _remap_manual_spec, pin_sha,
)


#: 行切分正门（`segment_column` 等）所在的缺省模块。套书可复制一份到 books/<套书>/ 并在 `core/seg_set.OVERRIDES`
#: 登记覆盖（全唐文 books/quantangwen，2026-11-04）；`run_page` 按册取（`_row_boundaries`）。
_RB_DEFAULT = "open_guji_cv.impl.keben.row_boundaries"


def _row_boundaries(book):
    """这册书的行切分模块：套书有自己的 row_boundaries 用它的，否则用殿本的（同一个模块对象，行为不变）。"""
    import importlib
    from ..core.seg_set import resolve
    return importlib.import_module(resolve(book, _RB_DEFAULT))
from ._warpmap import ColumnMapper

_LAYOUT_CACHE: dict[tuple, dict[tuple[int, int], dict]] = {}



def load_layout(rel: str, book: str) -> dict[tuple[int, int], dict]:
    """逐列格位表（`scripts/dzg_layout.py` 产出）→ 本册 {(页, 列): 行}。缓存按文件签名失效。
    表行的 `vol` 只认本册名（2026-12-13 GUJI-789 起不再认旧名：殿本、脉经的表已把 `vol` 改成新名）。"""
    import json
    p = _layout_path(rel)
    if not p.exists():
        raise FileNotFoundError(f"layout_prior 指的表不存在：{p}（先跑 scripts/dzg_layout.py）")
    names = {book}
    key = (_sig(p), book, tuple(sorted(names)))
    if key not in _LAYOUT_CACHE:
        out: dict[tuple[int, int], dict] = {}
        for ln in p.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                if r.get("vol") in names:
                    out[(int(r["page"]), int(r["col"]))] = r
        _LAYOUT_CACHE[key] = out
    return _LAYOUT_CACHE[key]




def _layout_row(layout: dict, page: int, col: int, gap_empty: bool = False, tail_empty: bool = True) -> dict | None:
    """本列的格位表行。表里有这一页、但列号在这一页最后一列表行之后的，是卷末整列空的列（表只记有字的列），
    给一行「整列空」——印章、墨污落在这种列里也按表空格记空（殿本 vol04 p220、vol05 p188、vol06 p149）。
    `gap_empty`（书级 `layout_gap_cols_empty`）：夹在本页两列表行之间、表里没有的列也当整列空——史記文淵閣本
    卷末叶的卷尾题「史記卷七」另占末列、表里有，正文与卷尾题之间的空列（大印压着）表里没有，不开就当「无表」切，
    印泥被切成字（vol05 p85 第 4–7 列、vol08 p119 第 5–7 列，整理本这些格全无字）。"""
    row = layout.get((page, col))
    if row is not None:
        return row
    cols = [c for (pg, c) in layout if pg == page]
    if cols and ((tail_empty and col > max(cols)) or (gap_empty and min(cols) < col)):
        return {"slots": [], "notes": [], "half": [], "raised": 0}
    return None


#: 格位表 `cuts`（人定格线）要求列图高与表里记的 `col_h` 相差不超过这么多像素，否则当作上游几何变了、不套
LAYOUT_CUTS_H_TOL = 4


#: 页坐标锚：表行带 `cuts_page`（格线在页上的 y）时，格线按现在的列窗换回列图坐标；这个换算与表里的列图坐标相差超过这么多 px 才算「跟了」
LAYOUT_CUTS_ANCHOR_SAME = 1.0


def page_cuts_to_column(mapper, x_mid: float, ys_page: "list[float]", out_h: float) -> "list[float] | None":
    """页 y（规范空间）→ 现在这一列的列图 y：`ColumnMapper.to_page_tl` 在列中线 `x_mid` 处对 y 单调，二分求逆。
    落在列图之外太多（顶之上、底之下 >`LAYOUT_CUTS_H_TOL`）的线返回 None（整列不套）。"""
    lo_lim, hi_lim = -float(LAYOUT_CUTS_H_TOL), float(out_h) + LAYOUT_CUTS_H_TOL
    f = lambda y: mapper.to_page_tl(x_mid, y)[1]          # noqa: E731
    f_lo, f_hi = f(lo_lim), f(hi_lim)
    out = []
    for t in ys_page:
        if not (f_lo - 1e-6 <= t <= f_hi + 1e-6):
            return None
        a, b = lo_lim, hi_lim
        for _ in range(40):
            m = (a + b) / 2
            if f(m) < t:
                a = m
            else:
                b = m
        out.append(round((a + b) / 2, 1))
    return out



def _bnet_bounds_fit(nb: "list[float]", n_body: int, n_raised: int) -> bool:
    """字间判官挪线后的格线能不能直接当 `segment_column(grid_bounds=…)` 重切：单调，且条数＝正文格＋抬头格＋1。
    判官改的是试切结果 `res.boundaries`，试切时 DP 之外再拆出的格（夹注拆格、尾格并拆等）会让它比 `n_body+n_raised+1` 多，
    原先照搬进重切，`segment_column` 抛 `grid_bounds 要 N 条格线，给了 M`，整页失败（脉经 2:69、3:18；v0.12.17 起，
    `boundary_net_mixed` 缺省开之后）。条数对不上的列这一遍不挪线，维持试切的格线（＝v0.12.16 缺省关时的结果）。"""
    return len(nb) == n_body + n_raised + 1 and all(b2 > b1 for b1, b2 in zip(nb, nb[1:]))

def _layout_cuts(lay: dict, col_h: int, n_raised: int, mapper=None, x_mid: "float | None" = None) -> "list[float] | None":
    """格位表行里人定的整列格线（`cuts`：列图 y，自上而下，格数＋1 条），校验不过返回 None。

    全唐文切分线 2026-11-05：几列细笔字（「導」的寸、「一甲」、列首「大」）DP 与等距格网都切错、slots／pitch 钉不住，
    看图定好每条格线写进表。格数就是 `len(cuts)-1`（含抬头格），盖过闸给的正文格数（表说 22 字、闸只给 21 格的列）。
    格线记的是列图坐标，表里同时记 `col_h`（定线时的列图高）：列图高变了（上游界行、上下框改了）就不套——旧线套在
    新列图上会切进字里。线要严格自上而下，表的格号要装得下。

    **页坐标锚**（2026-12-22，CV2；长期计划第五节）：表行带 `cuts_page`（同一批格线在页上的 y，列中线处、出表时那遍
    column_warp 的几何换出来，`scripts/layout_table_anchor.py` 回填）、调用方又给了现在的 `mapper`（`ColumnMapper`）与列中线
    `x_mid` 时，不再看列图高：把页 y 用现在的列窗换回列图 y。列窗顶变了（head_extend 上提、上框改）、底变了、左右线斜率变了
    （射影矫正按左右线，列图 y 与页 y 的关系随之改变，纯平移差 20–70px）都在这一步里吸收。换算与表里的列图 y 相差都不到
    `LAYOUT_CUTS_ANCHOR_SAME` 时直接用表里的原值（几何没变＝逐字节同旧产物）。线跑出列图（顶之上／底之下 `LAYOUT_CUTS_H_TOL`
    以外）、不再严格自上而下、格号装不下都不套。没有 `cuts_page` 的旧行为不变（列图高相差 ≤`LAYOUT_CUTS_H_TOL` 才套）。"""
    cuts = lay.get("cuts")
    if not isinstance(cuts, (list, tuple)) or len(cuts) < 2:
        return None
    try:
        ys = [float(y) for y in cuts]
        h0 = int(lay["col_h"])
    except (KeyError, TypeError, ValueError):
        return None
    n_body = len(ys) - 1 - n_raised
    if any(b <= a for a, b in zip(ys, ys[1:])) or n_body < max([s for s in lay.get("slots") or [] if s > 0] or [0]):
        return None
    cp = lay.get("cuts_page")
    if cp is not None and mapper is not None and x_mid is not None:
        try:
            cp = [float(y) for y in cp]
        except (TypeError, ValueError):
            return None
        if len(cp) != len(ys):
            return None
        new = page_cuts_to_column(mapper, float(x_mid), cp, float(col_h))
        if new is None or any(b <= a for a, b in zip(new, new[1:])):
            return None
        if max(abs(a - b) for a, b in zip(new, ys)) < LAYOUT_CUTS_ANCHOR_SAME:
            return ys
        return new
    if abs(h0 - int(col_h)) > LAYOUT_CUTS_H_TOL:
        return None
    return ys


def _alt_row_follow(row: dict, col_h: int, border_bottom: "float | None") -> "dict | None":
    """备选表行（`alt_cuts`，行里 `cuts` 或 `cells` 的 y 都是列图坐标）对上本列列图，必要时跟着版框平移。

    旧规矩：列图高与表里 `col_h` 差不超过 `LAYOUT_CUTS_H_TOL` 才套，否则整列不套。上游改了上框（脉经第 2 册 `top_snap_bar`：
    把第一格字顶的横墨带当成上框的错判改正，上框上移 20–60px、列窗变高）后，列图只在顶端多出一截，字相对下框的位置没动，
    可高度一变整册备选表就大面积失效。
    表行若带 `border_bottom`（出表时本列下版框在列图里的 y，`yolo_alt_cells.py`／`yolo_alt_cuts.py` 新出的表自带，
    `scripts/alt_table_anchor.py` 给老表补），就按下框比：下框到列图底边的距离没变（差 ≤ TOL）才认「只是顶端变了」，
    所有 y 平移两次下框 y 之差（＝列图增高量）；下框这头也变了就不平移，按旧规矩办（列图高差 ≤ TOL 照旧套，否则不套）。没带锚点的行行为与加这条之前逐位相同。
    返回 `{"dy": 平移量, "row": 平移后的行（y 与 col_h 已换成本列的）}`；对不上返回 None。"""
    h0 = int(row.get("col_h") or -99)
    bb0 = row.get("border_bottom")
    same_h = {"dy": 0.0, "row": row} if abs(h0 - int(col_h)) <= LAYOUT_CUTS_H_TOL else None
    if bb0 is None or border_bottom is None:
        return same_h
    if abs((col_h - float(border_bottom)) - (h0 - float(bb0))) > LAYOUT_CUTS_H_TOL:
        return same_h            # 下框那头也变了：不平移，列图高仍对得上就照旧套
    dy = round(float(border_bottom) - float(bb0), 1)
    if dy == 0.0 and h0 == int(col_h):
        return {"dy": 0.0, "row": row}
    out = {**row, "col_h": int(col_h), "border_bottom": float(border_bottom)}
    if row.get("cells"):
        out["cells"] = [{**c, "y0": round(float(c["y0"]) + dy, 1), "y1": round(float(c["y1"]) + dy, 1)}
                        for c in row["cells"]]
    cuts = row.get("cuts")
    if isinstance(cuts, (list, tuple)) and len(cuts) >= 2:
        ys = [float(y) + dy for y in cuts]
        if float(cuts[0]) == 0.0:
            ys[0] = 0.0
        if float(cuts[-1]) == float(h0):
            ys[-1] = float(col_h)
        out["cuts"] = ys
    return {"dy": dy, "row": out}




def _layout_kw(lay: dict, occ: set, n_body: int, n_raised: int,
               *, use_runs_spec: bool = False, seg_params=None):
    """逐列格位表的一行 → (segment_column 参数, forced_jiazhu, forced_main)。两半都有字的夹注格强制拆、正文格强制整，
    只有一半有字的夹注格（half）只发墨多的一半。`use_runs_spec=True` 且 `lay` 含无损细节键时另附
    `half_a_notes`、`half_b_notes`、`note_run_counts`（按 `seg_params` 检查套书 `segment_column` 签名）。"""
    notes = set(lay.get("notes", ())) & occ
    half = set(lay.get("half", ())) & occ
    kw: dict = {"slot_mask": slot_mask_from_occupied(occ, n_body, n_raised), "half_notes": half or None}
    if use_runs_spec:
        if "half_a" in lay and (seg_params is None or "half_a_notes" in seg_params):
            ha = set(lay.get("half_a") or ()) & occ
            if ha:
                kw["half_a_notes"] = ha
        if "half_b" in lay and (seg_params is None or "half_b_notes" in seg_params):
            hb = set(lay.get("half_b") or ()) & occ
            if hb:
                kw["half_b_notes"] = hb
        if "runs_spec" in lay and (seg_params is None or "note_run_counts" in seg_params):
            nr = [
                {"start": r["start"], "end": r["end"], "n_a": r["n_a"], "n_b": r["n_b"],
                 "dense": bool(r.get("dense", False))}
                for r in (lay.get("runs_spec") or ())
                if r.get("t") == "note" and r.get("start") in occ and r.get("end") in occ
            ]
            if nr:
                kw["note_run_counts"] = nr
    return (kw, notes or None, (occ - notes - set(lay.get("half", ()))) or None)


#: 格线穿字判据：格线上下 ±2 行、列宽中间 80% 的墨占比都 ≥ 这个值，算这条线横穿了字
CUT_ROW_INK = 0.06


def _cut_rows(img, cells, ink_threshold: int = 128) -> int:
    """一列里横穿字的格线条数（字格与相邻格的分界；空格之间、夹注 a/b 之间不算）。只用来比两种格网谁劈字少。"""
    import numpy as np
    h, w = img.shape[:2]
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = (g[:, int(w * 0.1):int(w * 0.9)] < ink_threshold).mean(axis=1)
    cs = sorted(cells, key=lambda c: c.y0)
    n = 0
    for a, b in zip(cs, cs[1:]):
        if (a.kind == "blank" and b.kind == "blank") or (a.sub and b.sub and a.slot == b.slot):
            continue
        y = int(round(b.y0))
        if 2 <= y < h - 2 and float(np.min(ink[y - 2:y + 3])) >= CUT_ROW_INK:
            n += 1
    return n



#: 劈字判据：一个连通体高在 [SPLIT_CC_MIN, SPLIT_CC_MAX] 个 period 之间（像一个字，不是碎点、不是界行），
#: 格线从中间穿过、上下两段都占它高的 SPLIT_SIDE 以上，算这条格线把字劈了
SPLIT_CC_MIN, SPLIT_CC_MAX, SPLIT_SIDE = 0.3, 1.5, 0.3


#: 无表列抬头余量自检（`no_table_raise_guard`）认作矮碎格的高度（个周期）
RAISE_GUARD_FRAG = 0.6
#: 不抬头版第一格上方允许的墨行数（个周期）：版框线／斑点；超过算首字被丢到格外，不取不抬头版
RAISE_GUARD_ABOVE = 0.3


def _split_chars(img, cells, period: float, ink_threshold: int = 128) -> int:
    """一列里把单个连通体（一个字）从中间劈开的格线条数。比 _cut_rows 稳：只看行墨的判据会被
    稀疏笔画骗过（「疏」「僅」被劈也只穿过一两笔），看连通体则一个字被劈就是被劈。"""
    import cv2
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    h, w = g.shape[:2]
    binary = (g[:, int(w * 0.1):int(w * 0.9)] < ink_threshold).astype(np.uint8)
    n, _lab, st, _c = cv2.connectedComponentsWithStats(binary, 8)
    ccs = [(int(st[k, 1]), int(st[k, 1] + st[k, 3])) for k in range(1, n)
           if SPLIT_CC_MIN * period <= st[k, 3] <= SPLIT_CC_MAX * period]
    cs = sorted(cells, key=lambda c: c.y0)
    k = 0
    for a, b in zip(cs, cs[1:]):
        if (a.kind == "blank" and b.kind == "blank") or (a.sub and b.sub and a.slot == b.slot):
            continue
        y = b.y0
        k += any(y - t >= SPLIT_SIDE * (e - t) and e - y >= SPLIT_SIDE * (e - t) for t, e in ccs)
    return k


#: 挤格判据：一个字格的墨高超过 MERGE_INK_H 个 period，且中间有一整行白缝把墨分成上下两段、
#: 两段都高过 MERGE_PART_H 个 period——两个字挤进了一格（不是列端字带进的框线：框线那段矮）。
#: 一列最多补 MERGE_MAX_FIX 次
MERGE_INK_H, MERGE_PART_H, MERGE_MAX_FIX = 1.25, 0.4, 3


def _merged_cuts(img, cells, period: float, ink_threshold: int = 128) -> list[float]:
    """一列里挤着两个字的字格，各给一条该补的格线（列图 y，取离墨中点最近的那道白缝的中线）。殿本个别列字排得比
    整页格网密（挖改处多刻一字等），照格网切会把两个字塞进一格，_split_chars 看不见（没有劈开哪个连通体）。"""
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    w = g.shape[1]
    out = []
    for c in cells:
        if c.kind == "blank" or c.sub:
            continue
        y0, y1 = max(0, int(c.y0)), min(g.shape[0], int(round(c.y1)))
        rows = (g[y0:y1, int(w * 0.1):int(w * 0.9)] < ink_threshold).any(axis=1)
        ys = np.nonzero(rows)[0]
        if len(ys) == 0 or ys[-1] - ys[0] < MERGE_INK_H * period:
            continue
        mid = (ys[0] + ys[-1]) / 2
        runs = np.split(ys, np.nonzero(np.diff(ys) > 1)[0] + 1)
        gaps = [(runs[i - 1][-1] + runs[i][0]) / 2 for i in range(1, len(runs))
                if runs[i - 1][-1] - ys[0] >= MERGE_PART_H * period and ys[-1] - runs[i][0] >= MERGE_PART_H * period]
        if gaps:
            out.append(y0 + min(gaps, key=lambda y: abs(y - mid)))
    return out


#: `layout_unmerge` 去端线时，被丢掉的列端格里墨占比达到它就算有字、不许丢（只许丢空白／碎屑格）
UNMERGE_END_INK = 0.04


def _end_cell_inked(img, lines, i: int, ink_threshold: int = 128) -> bool:
    """去掉第 i 条端线（0＝首线，最后一条＝尾线）会丢掉的那一端格，里面有没有字的墨（列图中间 80% 宽，墨占比 ≥ UNMERGE_END_INK）。"""
    g = img if img.ndim == 2 else img.mean(axis=2)
    h, w = g.shape[:2]
    a, b = (lines[0], lines[1]) if i == 0 else (lines[-2], lines[-1])
    y0, y1 = max(0, int(round(a))), min(h, int(round(b)))
    if y1 <= y0:
        return False
    patch = g[y0:y1, int(w * 0.1):int(w * 0.9)]
    return patch.size > 0 and float((patch < ink_threshold).sum()) / patch.size >= UNMERGE_END_INK


def _unmerge_trial_ok(best_score: tuple, trial_score: tuple, best_max_h: float, trial_max_h: float) -> bool:
    """`layout_unmerge` 候选是否可取：坏格／劈字／格高不匀三项不许变差；
    坏格与劈字没变少时，也不许把列里最高非空格撑得更高（如劈开「是」把「日」并进邻格夹注 150px）。"""
    if trial_score[:3] > best_score[:3]:
        return False
    if trial_score[:2] == best_score[:2] and trial_max_h > best_max_h:
        return False
    return True


#: 格高不匀：字格（缩框前）的高偏离 period 超过这个比例。殿本格高均匀，「一」「二」这类矮字在 Step3 也占满一格，
#: 到 Step4 缩框才变矮；一格明显偏高或偏矮，多半是格线落错了缝（用户 2026-10-25）
UNEVEN_TOL = 0.3


def _uneven(cells, period: float) -> int:
    """格高不匀的格数：正文整格高偏离 period 超过 UNEVEN_TOL 的，加上空白段里多切出来的格。

    空白也占格、格高跟字格一样（用户 2026-11-01）：一段连着的空白格有几格，看它总高合几个 period；
    切得比这多就是空白被压矮、多占了格号（列首两格空白切成三个 0.7 格高的矮格，下面的字整列挤错一格，
    vol98 p100 c3、vol21 p68 c7、vol94 p83 c1、vol64 p122 c3）。夹注半格不算。"""
    n = sum(1 for c in cells if c.kind == "char" and abs((c.y1 - c.y0) / period - 1) > UNEVEN_TOL)
    run: list = []
    for c in list(cells) + [None]:
        if c is not None and c.kind == "blank" and not getattr(c, "sub", None):
            run.append(c)
            continue
        if run:
            n += max(0, len(run) - max(1, round((run[-1].y1 - run[0].y0) / period)))
            run = []
    return n


def _mask_misses(cells, occ: set) -> int:
    """一种格网违表的格数：表说有字却切成空、表说该空却切出字。掩码是软约束，DP 为躲穿字会违表。"""
    got = {c.slot for c in cells if c.kind != "blank"}
    return len(got ^ set(occ))


def _n_chars(cells) -> int:
    return sum(1 for c in cells if c.kind != "blank")


#: `forced_jz_net_veto` 开着时，逐步切（`jiazhu_step.apply`）切出的格高不到这么多格（period 倍数）就当碎条：
#: 夹注行格高实测 0.83–1.16 格（汉书 12/13/15/32/35 册 26902 个 a 半格，≥0.5 格者 99.9%），碎条是整理本说有夹注、图上却是大字时把 5 格压进不到 2 格高里
STEP_SLIVER = 0.55


def _step_guard(r0, r1, fl, period):
    """逐步切结果核一道：出现碎条格（高不到 STEP_SLIVER 格、原来没有）就退回切前的 r0，旗里记下。"""
    if r1 is r0 or not period:
        return r1, fl
    lim = STEP_SLIVER * float(period)
    had = {(c.slot, c.kind) for c in r0.cells if c.kind != "blank" and (c.y1 - c.y0) < lim}
    bad = [c for c in r1.cells if c.kind != "blank" and (c.y1 - c.y0) < lim and (c.slot, c.kind) not in had]
    if bad:
        return r0, [f"jiazhu_step_sliver：逐步切切出 {len(bad)} 个格高不到 {STEP_SLIVER} 格的碎条（slot {bad[0].slot} 起），"
                    "图上不是夹注行（格位表错位），退回切前"]
    return r1, fl


_ROW_HOOKS = "open_guji_cv.impl.keben.row_hooks"
#: 已搬进书级代码的旧书级开关 → 接手它的缺省模块（2026-11-10，Sheldon 定「先搬自成一块的」）。缺省模块什么都不做，
#: 书仓 `code/` 覆盖它才生效（史記：`code/jiazhu_step.py`、`code/seal_ink.py`）。书配置里还写着 true、而本工作区
#: `code/` 没覆盖那个模块（比如还钉着搬家前的 k1）就拒跑——悄悄当关，这本书的切法变了没人知道。写 false 或删掉照常。
"""`alt_cut` 备选出法修订号（进开了的书的参数 dump）。改备选格网或「出不出备选」的判据就加 1。"""


ALT_NOJZ_FLAG = "alt_nojz：不认雙行小注的备选（列里认出的小注段按大字格切），下游按列挑"
#: `short_cell_retry`：框高比格数少这么多个字高以上才重试；重试后不许出比这个字高数更高的格（防并字）
SHORT_RETRY_ROWS_SLACK = 0.2
SHORT_RETRY_TALL = 1.45
#: 满列比整理本多切一格、按少一格重切成功的列旗（汉书 37:97:7「莽」、15:16:1「傷」）
FULL_MINUS_ONE_FLAG = "full_minus_one"
COL_SLOTS_FLAG = "col_slots：正文格数按逐列字数表"
COL_SLOTS_UNFIT_FLAG = "col_slots_unfit：逐列字数表的格数切不出来，照册的格数切"
COL_SLOTS_REJECT_FLAG = "col_slots_rejected：逐列字数表说多一格，图上没有叠着两个字的格，没套"
#: `col_slots` 图像复核：并格那格（或上下邻格）的墨高 ≥ 本列正文格墨高中位数的这么多倍，才认「叠着两个字」。
#: 脉经第 2 册 11 列真并格 1.11–1.50，列末并排小字（73:11「千金」）0.80。
COL_SLOTS_STACK_INK = 1.05
#: 套表后新格线要落在叠字格去掉上下各这么多（占格高）后的中段，才算切开了那两个字
COL_SLOTS_LAND = 0.2
#: 补刀：叠字格中段行墨最少处要低于本格平均行墨的这么多倍，才认是两个字之间的缝
COL_SLOTS_VALLEY = 0.45
COL_SLOTS_SPLIT_FLAG = "col_slots：逐列字数表多一格，保留册格数的格线、在叠字格的缝上补一刀"
COL_SLOTS_MISS_FLAG = "col_slots_rejected：逐列字数表多出的一刀没切在叠字格里，没套"
#: 量墨高时一行要有这么多（占字带宽）的墨才算有墨——界行残段一行只有两三个像素，不算
COL_SLOTS_ROW_INK = 0.04


def _stacked_cell(img, cells, at: int, content_x, ink_threshold: int = 128):
    """正文格里第 `at` 格（1 起，按自上而下的字格数）和它的上下邻格里，墨高明显高过本列一般的字的那一格（取最高的）；
    都不高返回 None。"""
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    x0, x1 = (int(content_x[0]), int(round(content_x[1]))) if content_x else (0, g.shape[1])
    ch = sorted((c for c in cells if c.kind == "char"), key=lambda c: c.y0)
    hs = []
    for c in ch:
        rows = np.nonzero((g[max(0, int(c.y0)):int(round(c.y1)), x0:x1] < ink_threshold).sum(axis=1)
                          >= COL_SLOTS_ROW_INK * max(1, x1 - x0))[0]
        hs.append(float(rows[-1] - rows[0] + 1) if len(rows) else 0.0)
    if not hs:
        return None
    med = float(np.median(hs))
    lo = max(0, at - 2)
    near = hs[lo:at + 1]
    if not near or med <= 0 or max(near) < COL_SLOTS_STACK_INK * med:
        return None
    return ch[lo + int(np.argmax(near))]


def _stacked_near(img, cells, at: int, content_x, ink_threshold: int = 128) -> bool:
    """正文格里第 `at` 格或它的上下邻格，墨高是否明显高过本列一般的字。"""
    return _stacked_cell(img, cells, at, content_x, ink_threshold) is not None


def _stack_valley(img, tall, content_x, ink_threshold: int = 128) -> "float | None":
    """叠字格里两个字之间的缝（列图 y）：墨行范围去掉上下各 `COL_SLOTS_LAND` 后的中段里行墨最少的那一带的中线。
    那一带的行墨要低到本格平均行墨的 `COL_SLOTS_VALLEY` 以下才认——两字笔画粘死、找不到缝的不补刀。"""
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    x0, x1 = (int(content_x[0]), int(round(content_x[1]))) if content_x else (0, g.shape[1])
    y0, y1 = max(0, int(tall.y0)), int(round(tall.y1))
    prof = (g[y0:y1, x0:x1] < ink_threshold).sum(axis=1).astype(float)
    rows = np.nonzero(prof >= COL_SLOTS_ROW_INK * max(1, x1 - x0))[0]
    if len(rows) < 8:
        return None
    a, b = int(rows[0]), int(rows[-1]) + 1
    lo, hi = a + int((b - a) * COL_SLOTS_LAND), b - int((b - a) * COL_SLOTS_LAND)
    if hi - lo < 3:
        return None
    k = 3                                               # 三行平滑，不让单行噪点定缝
    sm = np.convolve(prof, np.ones(k) / k, mode="same")
    i = lo + int(np.argmin(sm[lo:hi]))
    if sm[i] > COL_SLOTS_VALLEY * float(prof[a:b].mean()):
        return None
    j0 = j1 = i                                         # 缝的整带（同样低的连续行）取中线
    while j0 - 1 >= lo and sm[j0 - 1] <= sm[i] + 1e-6:
        j0 -= 1
    while j1 + 1 < hi and sm[j1 + 1] <= sm[i] + 1e-6:
        j1 += 1
    return float(y0 + (j0 + j1 + 1) / 2.0)


def _cut_lands_in(cells, tall) -> bool:
    """按表的格数切出来的格线，有没有一条落在叠字格 `tall`（按册格数切时的那一格）的中段。没有，说明多出来的那一刀
    切在了别处（劈了别的字）、叠着的两个字还并着——比不套更坏。"""
    h = tall.y1 - tall.y0
    lo, hi = tall.y0 + COL_SLOTS_LAND * h, tall.y1 - COL_SLOTS_LAND * h
    return any(lo <= c.y0 <= hi for c in cells if c.kind == "char")


ALT_CUTS_FLAG = "alt_cuts：按备选格线表切的备选（如 YOLO 字框定的格线），下游按列挑"
#: 备选列旗：照抄主切法、只换几条格界（笔画归属表的 `lines` 行，`ops/stroke_moves_gen.py`）。第四步按它认（`seed_admit_altcut.stroke_alt_cols`）
ALT_STROKE_FLAG = "stroke_move：主切法只挪了几条格界的备选（横画改归邻格），下游按列挑"
#: 后面接「格号=整理本字」，逗号分隔：挪过的每一格都按整理本那个字比过，改后更像。第四步对位出同样的字才认这条依据（`stroke_ref_cols`）
ALT_STROKE_REF = "stroke_ref："
ALT_CELLS_FLAG = "alt_cells：备选格线表里整列写定的格（YOLO 框字＋小注分类器），下游按列挑"
#: 备选格表的整列格**顶掉了**本列已有的算法备选（`alt_cells_first` 起作用的那种）：下游 `model_ref_only_pass` 只在这种列沿用主切法的放行。
ALT_CELLS_SWAP_FLAG = "alt_cells_swap：本列的算法备选被备选格表的整列格顶掉（alt_cells_first）"


#: 多备选（`alt_k`）每份备选的来源名（`ColumnCells.origin`）。前四个是原有的备选出法（`alt_cut`／`alt_nojz`／备选表／逐列字数表
#: 与册格数不同的那一种格数），其余是 `alt_k` 新加的：判官挪线换格（主切法没开判官时）、判官挪线之前的那份（主切法开了判官、
#: 这列被判官挪过线时）、格数少一／多一、放宽等距先验让线落墨谷。
#: 备选格来自整列切分模型（备选表行 `src: model:<版本>`）；不属 `alt_origins` 可选项，只由表行带出
ALT_ORIGIN_MODEL = "model"
ALT_ORIGIN_DZG_RUNS = "dzg_runs"
ALT_ORIGINS = ("table", "noprior", "nojz", "col_slots", "judge", "nojudge", "n-1", "n+1", "lattice")
#: `alt_trigger: suspect` 的触发：正文字格有高过本列中位字高这么多倍的 → 出 n+1；有矮过这么多倍的 → 出 n-1
ALT_TALL, ALT_SHORT = 1.3, 0.72
#: 格号一致性自检：备选列首（尾）多出来的字格（主切法那一段没有字格）里，去掉满宽横墨（版框线）后的墨行不到这么多个 period → 幻影格
ALT_PHANTOM_ROWS = 0.22
#: 满宽横墨：一行的墨占文字带宽超过这个比例算框线行，不算字的墨行
ALT_FRAME_ROW = 0.8
ALT_PHANTOM_WIDE = 0.08    # 矮首尾格里满宽墨行（≥ALT_WIDE_ROW）达到这个比例的格距 → 版框墨块
ALT_WIDE_ROW = 0.6
ALT_HALF_SHORT = 0.6       # 小注同一行相邻两格都矮过这个比例的格距、合起来正好是主切法的一格 → 多劈了一格
ALT_REJECT_FLAG = "alt_rejected"


def _apply_stroke_lines(cc: ColumnCells, lines: list[dict], img, wrec, page_w, ink_threshold: int = 128) -> ColumnCells | None:
    """笔画归属表的 `lines` 行（`ops/stroke_moves_gen.py`）→ 主切法的副本，只换写到的格界：格数、格号、别的格原样，
    没挪界线的格不受影响。`seam` 是折线（从文字带左沿起逐 x，列图坐标），没有就是直线。

    表是照着出表那时的主切法写的：哪条界线在主切法里找不到、或位置已不是 `was`（差过 1px），整行不用（返回 None）。
    格界另一侧的字格只认同一行（整字／a／b）里紧挨着的那格。"""
    cells = list(cc.cells)
    bounds = list(cc.boundaries)
    moved: set[int] = set()
    x_lo, x_hi = cc.content_x or (0.0, float(img.shape[1]))
    for ln in lines:
        sub, was, y = ln.get("sub"), float(ln["was"]), float(ln["y"])
        seam = seam_ys(ln.get("seam"))
        i = next((i for i, c in enumerate(cells) if c.slot == ln["slot"] and c.sub == sub and c.kind != "blank"), None)
        j = next((j for j, c in enumerate(cells) if c.sub == sub and c.kind != "blank" and i is not None and j != i
                  and abs(c.y0 - cells[i].y1) <= 2 and c.slot != cells[i].slot), None)
        if j is None or abs(cells[i].y1 - was) > 1 or not cells[i].y0 < y < cells[j].y1:
            return None
        if seam is not None and len(seam) != int(round(x_hi)) - int(round(x_lo)):
            return None
        if sub is None and 0 < cells[i].pos < len(bounds) and abs(bounds[cells[i].pos] - was) <= 1:
            bounds[cells[i].pos] = y
        cells[i] = cells[i].model_copy(update={"y1": y, "seam_bottom": seam})
        cells[j] = cells[j].model_copy(update={"y0": y, "seam_top": seam})
        moved |= {i, j}
    mapper = ColumnMapper.of(page_w, wrec) if wrec is not None else None
    for i in moved:
        c = cells[i]
        cells[i] = c.model_copy(update={
            "ink_ratio": _box_ink_ratio(img, c.x0, c.y0, c.x1, c.y1, ink_threshold),
            "quad_page": None if mapper is None else [(round(x, 2), round(v, 2)) for x, v in mapper.quad_tr(c.x0, c.y0, c.x1, c.y1)]})
    cuts = {cells[i].slot for i in moved}
    return cc.model_copy(update={
        "cells": cells, "boundaries": bounds, "origin": ALT_ORIGIN_MODEL, "flags": [*cc.flags, ALT_STROKE_FLAG],
        # 挪过的切点，原来那几条候选切线不再是它的候选
        "cut_candidates": [k for k in cc.cut_candidates if not {k.slot_above, k.slot_below} <= cuts]})


def _alt_origin_of(flags) -> str:
    """原有备选出法的列旗 → 来源名。"""
    for f in flags or []:
        f = str(f)
        if f.startswith(("alt_cells", "alt_cuts")):
            return "table"
        if f.startswith("alt_nojz"):
            return "nojz"
        if f.startswith("alt_cut"):
            return "noprior"
    return "noprior"


def _alt_phantom_edge(img, main_cells, alt_cells, period: float, content_x, ink_threshold: int = 128) -> str | None:
    """格号一致性自检之一：备选在列首或列尾比主切法多出字格（那一段主切法没有字格），而格里去掉版框横线后几乎没墨
    → 幻影格，整列格号会错一位（脉经第 2 册 23:10 顶格是版框上沿的墨，备选表多切一格，定字挑上后 39 格静默错放）。
    真字的顶格（48:12、51:4）墨行够，不拦。返回原因；没问题返回 None。"""
    mc = sorted((c for c in main_cells if c.kind != "blank"), key=lambda c: c.y0)
    ac = sorted((c for c in alt_cells if c.kind != "blank"), key=lambda c: c.y0)
    if not mc or not ac:
        return None
    g = img if img.ndim == 2 else img.mean(axis=2)
    x_lo, x_hi = (int(round(content_x[0])), int(round(content_x[1]))) if content_x else (0, g.shape[1])
    top, bot = mc[0].y0, mc[-1].y1

    def rows(c) -> float:
        y0, y1 = max(0, int(round(c.y0))), min(g.shape[0], int(round(c.y1)))
        xa, xb = max(x_lo, int(round(c.x0))), min(x_hi, int(round(c.x1)))
        if y1 <= y0 or xb <= xa:
            return 0.0
        ink = g[y0:y1, xa:xb] < ink_threshold
        frac = ink.mean(axis=1)
        return float(((frac > 0.02) & (frac < ALT_FRAME_ROW)).sum())

    def wide(c) -> float:
        y0, y1 = max(0, int(round(c.y0))), min(g.shape[0], int(round(c.y1)))
        xa, xb = max(x_lo, int(round(c.x0))), min(x_hi, int(round(c.x1)))
        if y1 <= y0 or xb <= xa:
            return 0.0
        return float(((g[y0:y1, xa:xb] < ink_threshold).mean(axis=1) >= ALT_WIDE_ROW).sum())

    for c, side in ((ac[0], "列首"), (ac[-1], "列尾")):
        h = c.y1 - c.y0
        out = (max(0.0, min(c.y1, top) - c.y0) if side == "列首" else max(0.0, c.y1 - max(c.y0, bot)))
        if h > 0 and out / h >= 0.7 and rows(c) < ALT_PHANTOM_ROWS * period:
            return f"{side}多出的格（{c.slot}{c.sub or ''}）里只有框线或碎墨"
        # 矮的首尾格里满宽墨行成片（版框上下沿的墨块），主切法又没有同样的格：也是幻影格（23:6、23:10、24:3）。
        # 真字的矮顶格满宽墨行至多两三行。
        if (0 < h < ALT_SHORT * period and wide(c) >= ALT_PHANTOM_WIDE * period
                and not any(min(c.y1, m.y1) - max(c.y0, m.y0) >= 0.75 * max(h, m.y1 - m.y0) for m in mc)):
            return f"{side}的矮格（{c.slot}{c.sub or ''}）里是版框的墨块"
    return None


def _alt_half_split(img, main_cells, alt_cells, period: float, ink_threshold: int = 128) -> str | None:
    """格号一致性自检之二：备选的雙行小注同一行（同为 a 或同为 b）相邻两格之间那条线把一个连通体从中间劈开，而主切法
    在这一行没有劈开它 → 这一行多切了一格，段后格号错一位（脉经第 2 册 10:6 左行把「盛」劈成两格）。"""
    import cv2
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    binary = (g < ink_threshold).astype(np.uint8)

    def splits(cells) -> list[tuple]:
        out = []
        hs = sorted((c for c in cells if c.kind in ("jiazhu_a", "jiazhu_b")), key=lambda c: (c.sub or "", c.y0))
        for a, b in zip(hs, hs[1:]):
            if a.sub != b.sub or abs(b.y0 - a.y1) > 2:
                continue
            xa, xb = int(round(max(0, min(a.x0, b.x0)))), int(round(min(g.shape[1], max(a.x1, b.x1))))
            y0, y1 = int(round(max(0, a.y0))), int(round(min(g.shape[0], b.y1)))
            if xb - xa < 4 or y1 - y0 < 4:
                continue
            n, _lab, st, _c = cv2.connectedComponentsWithStats(binary[y0:y1, xa:xb], 8)
            y = b.y0 - y0
            for k in range(1, n):
                t, hgt, wid = int(st[k, 1]), int(st[k, 3]), int(st[k, 2])
                e = t + hgt
                # 小字的连通体：高 0.2–0.9 格距、宽过半个半格；线上下各占它高的 SPLIT_SIDE 以上
                if (0.2 * period <= hgt <= 0.9 * period and wid >= 0.5 * (xb - xa)
                        and y - t >= SPLIT_SIDE * hgt and e - y >= SPLIT_SIDE * hgt):
                    out.append((a.sub, round((y0 + t + y0 + e) / 2.0)))
                    break
        return out
    # 连通体没连着的字（「盛」上下两部件）：备选同一行相邻两格都只有半格高、中间没有空行，合起来正好是主切法的一格
    mh = [c for c in main_cells if c.kind in ("jiazhu_a", "jiazhu_b")]
    hs = sorted((c for c in alt_cells if c.kind in ("jiazhu_a", "jiazhu_b")), key=lambda c: (c.sub or "", c.y0))
    for a, b in zip(hs, hs[1:]):
        if a.sub != b.sub or abs(b.y0 - a.y1) > 2:
            continue
        if max(a.y1 - a.y0, b.y1 - b.y0) > ALT_HALF_SHORT * period:
            continue
        for m in mh:
            if (m.sub == a.sub and 0.75 * period <= m.y1 - m.y0 <= ALT_TALL * period
                    and min(b.y1, m.y1) - max(a.y0, m.y0) >= 0.85 * (b.y1 - a.y0)):
                xa, xb = int(round(max(0, min(a.x0, b.x0)))), int(round(min(g.shape[1], max(a.x1, b.x1))))
                y = int(round(b.y0))
                band = binary[max(0, y - 2):y + 3, xa:xb]
                if band.size and (band.mean(axis=1) > 0.02).all():
                    return f"小注 {a.sub} 行把主切法的一格劈成两个半格（y≈{y}）"
    ms = splits(main_cells)
    for sub, yc in splits(alt_cells):
        if not any(s_ == sub and abs(y_ - yc) <= 0.25 * period for s_, y_ in ms):
            return f"小注 {sub} 行的格线把一个字劈开（y≈{yc}）"
    return None


def _alt_same_ink_cells(main_cells, alt_cells) -> bool:
    """`alt_cut` 的备选格网和主切法「有字格」是否一模一样（框、种类、半边全同；格号、空格不比）。

    一样就不出备选：备选只差在空格的框（多为列尾）和格号上——格号是主切法按格位表定的抬头级数排的，
    备选听闸、没有表，换过去只会把整列格号挪一格，切出的字块一个不变（史記 r43 09:194:5，闸判抬头一格、
    表是 0，备选格号 -1..14，主切法 1..15；SJ 11-12 报）。
    """
    def ink(cells):
        return [(c.y0, c.y1, c.x0, c.x1, c.kind, c.sub) for c in cells if c.kind != "blank"]
    return ink(main_cells) == ink(alt_cells)




#: `straddle_pairs` 量「两列本来的字位」的那两条：离界行这么多 ×ref_w
OUTER_BAND = (0.45, 0.85)


def straddle_pairs(gray: np.ndarray, pc: PageCells, p: StraddleMergeParams) -> list[tuple[int, int, int, int]]:
    """骑线字：写在两列之间界行上（界行在此断开）、被两列各劈一半的字。→ [(右列, 右格, 左列, 左格)]。

    相邻两列（列号 c 在右、c+1 在左，文字带都 ≥ `min_col_w`×列宽）里纵向重叠过半、至少一格有字的一对格：界行（两格之间、墨最多的那条像素列）
    左右各 `band_w`×列宽的两条里墨比都 ≥ `band_min`（横贯的框线行先剔掉），而离界行 `OUTER_BAND` 的两条（两列各自的字身位置）
    墨比都 ≤ `outer_max`。正常的字离界行有空白，骑线字压在线上、两列本来的字位空着。
    `gray` 是 `RunContext.raw_page`（左上原点），格的 `quad_page` 右上原点。只看正文整格（不看雙行小注 a/b 半格）。"""
    H, W = gray.shape[:2]
    rw = float(pc.ref_w or 0)
    if rw <= 0:
        return []
    ink = gray < 128
    w = max(2, int(p.band_w * rw))

    def box(c):
        xs = [W - 1 - q[0] for q in c.quad_page]
        ys = [q[1] for q in c.quad_page]
        return min(xs), min(ys), max(xs), max(ys)

    def _band_w(c) -> float:
        return float(c.content_x[1] - c.content_x[0]) if c.content_x else 0.0

    cols = {c.col: c for c in pc.columns if c.ok}
    out = []
    for col, cc in sorted(cols.items()):
        lc = cols.get(col + 1)
        if lc is None or not (_band_w(cc) >= p.min_col_w * rw and _band_w(lc) >= p.min_col_w * rw):
            continue                       # 列窗没认对（一列劈成两窄列，朱楓林集 04 册 23 页）：「界行」穿过字中间，不算
        right = [(c, box(c)) for c in cc.cells if not c.sub and c.quad_page]
        left = [(c, box(c)) for c in lc.cells if not c.sub and c.quad_page]
        used: set[int] = set()
        for a, ba in right:
            for b, bb in left:
                if b.slot in used or (a.kind == "blank" and b.kind == "blank"):
                    continue
                ov = min(ba[3], bb[3]) - max(ba[1], bb[1])
                if ov < 0.5 * min(ba[3] - ba[1], bb[3] - bb[1]):
                    continue
                bx = int(round((ba[0] + bb[2]) / 2))
                y0, y1 = max(0, int(max(ba[1], bb[1]))), min(H, int(min(ba[3], bb[3])))
                lo = max(0, bx - 14)
                prof = ink[:, lo:bx + 15].sum(0)
                if y1 <= y0 or prof.size == 0:
                    continue
                rx = lo + int(prof.argmax())
                if rx - w < 0 or rx + w >= W:
                    continue
                seg = ink[y0:y1]
                keep = seg[:, rx - w:rx + w + 1].mean(1) < 0.85      # 横贯的框线行
                if keep.sum() >= 0.5 * len(keep):
                    seg = seg[keep]
                lft, rgt = float(seg[:, rx - w:rx - 4].mean()), float(seg[:, rx + 5:rx + w].mean())
                o0, o1 = int(OUTER_BAND[0] * rw), int(OUTER_BAND[1] * rw)
                outer = max(float(seg[:, max(0, rx - o1):rx - o0].mean()) if rx - o0 > 0 else 0.0,
                            float(seg[:, rx + o0:min(W, rx + o1)].mean()) if rx + o0 < W else 0.0)
                if min(lft, rgt) >= p.band_min and outer <= p.outer_max:
                    out.append((col, a.slot, col + 1, b.slot))
                    used.add(b.slot)
                    break
    return out


def _apply_straddle(pc: PageCells, pairs) -> PageCells:
    """骑线字合成一格放进右列（先读的那列，用户 2026-11-27 定）：右列那格记字（`kind=char`）、旗 `straddle:<左列>:<左格>`；
    左列那格记空（`kind=blank`）、旗 `straddle_into:<右列>:<右格>`。格线、格号不动；Step4 按旗在原图上裁整字字块。"""
    if not pairs:
        return pc
    upd: dict[tuple[int, int], tuple[str, str]] = {}
    for rc, rs, lc, ls in pairs:
        upd[(rc, rs)] = ("char", f"straddle:{lc}:{ls}")
        upd[(lc, ls)] = ("blank", f"straddle_into:{rc}:{rs}")
    cols = []
    for cc in pc.columns:
        if not any((cc.col, c.slot) in upd for c in cc.cells):
            cols.append(cc)
            continue
        cells = []
        for c in cc.cells:
            u = upd.get((cc.col, c.slot)) if not c.sub else None
            cells.append(c if u is None else c.model_copy(update={"kind": u[0], "flags": [*c.flags, u[1]]}))
        cols.append(cc.model_copy(update={"cells": cells}))
    return pc.model_copy(update={"columns": cols})


#: `blank_column_grid`：列旗；判空栏的两个门槛（×ref_w²）。p8 空栏列最大连通墨 18–495px、总墨 18–649px（ref_w 183），
#: 最小的字「一」也在 1500px 以上
BLANK_COLUMN_FLAG = "blank_column"
BLANK_COL_MAX_CC = 0.03
BLANK_COL_MAX_INK = 0.06
#: `blank_column_bars`：细长竖条（界行残段、虚线框边）：宽 ≤ MAX_W×ref_w 且高 ≥ MIN_H×ref_w；或高 ≥ TALL×ref_w（一个字装不下）且笔画填充（面积/外接框）< FILL
BLANK_BAR_MAX_W, BLANK_BAR_MIN_H, BLANK_BAR_TALL, BLANK_BAR_FILL = 0.16, 0.6, 1.2, 0.3
#: 「高且空心」那一支也只收窄条：宽 ≤ TALL_W×ref_w。史記 01 p110/p126 第 3 列「犀首」「灌夫」两字笔画连成一块（宽 0.58–0.86 字宽、高 1.2–1.4 字宽、填充 0.18–0.28）
#: 曾被当虚线框边删掉、整列判空（CV0 rc 对 v0.12.12 丢真字）；框边残段宽 ≤0.36 字宽（汉书 27:119 实测 0.13/0.36）。
BLANK_BAR_TALL_W = 0.45


def _blank_column(img, gc, ref_w, ink_threshold: int, skip_bars: bool = False) -> bool:
    """列图内容窗（版框上下之间）里没有字墨：最大连通墨、墨总量都在门槛下（`blank_column_grid`）。
    `skip_bars`（`blank_column_bars`）：先去掉细长竖条连通墨（界行／虚线框边，不是字）再判。"""
    import cv2
    if not ref_w:
        return False
    x0, x1 = (int(v) for v in (gc.content_x or (0, img.shape[1])))
    y0, y1 = int(max(0, gc.border_top)), int(min(img.shape[0], gc.border_bottom))
    ink = (img[y0:y1, x0:x1] < ink_threshold).astype(np.uint8)
    if ink.size == 0:
        return False
    area = float(ref_w) ** 2
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if skip_bars and n > 1:
        for i in range(1, n):
            w, h, a = int(st[i, cv2.CC_STAT_WIDTH]), int(st[i, cv2.CC_STAT_HEIGHT]), int(st[i, cv2.CC_STAT_AREA])
            if ((w <= BLANK_BAR_MAX_W * ref_w and h >= BLANK_BAR_MIN_H * ref_w)
                    or (h >= BLANK_BAR_TALL * ref_w and w <= BLANK_BAR_TALL_W * ref_w and a < BLANK_BAR_FILL * w * h)):
                ink[lab == i] = 0
        n, _l, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    total = int(ink.sum())
    if total >= BLANK_COL_MAX_INK * area:
        return False
    return n <= 1 or int(st[1:, cv2.CC_STAT_AREA].max()) < BLANK_COL_MAX_CC * area


def _dp_cells_on_blank_column(r, img, gc, ref_w, ink_threshold: int) -> bool:
    """DP 有解但整列内容窗里本无字墨（`_blank_column`）、DP 却出了非空格：多半是版框上下沿残墨被当成一格。
    原先页周期估错时 DP 无解、自然走空栏格网；页周期对了（`period_frame_check`、卷题叶页不再整页跳过）后 DP 有解，残墨就成了格（后汉书 02:70:5/6、04:48:5/6）。"""
    return any(c.kind != "blank" for c in r.cells) and _blank_column(img, gc, ref_w, ink_threshold)


INK_CUT_MAX_SPAN, INK_CUT_MAX_RUNS, INK_CUT_JOIN, INK_CUT_MIN_RUN = 0.6, 8, 0.35, 0.25


def _ink_run_grid(RB, img, gc, period: float, ink_threshold: int):
    """`dp_fail_ink_cut`：短列按墨段出格（见参数说明）。不满足条件返回 None。"""
    if not period or period <= 0:
        return None
    h, w = img.shape[:2]
    g = img if img.ndim == 2 else img.mean(axis=2)
    cx = tuple(float(v) for v in (gc.content_x or (0, w)))
    x0, x1 = max(0, int(cx[0])), min(w, max(int(cx[1]), int(cx[0]) + 1))
    top = max(0.0, float(gc.border_top or 0.0))
    bot = min(float(h), float(gc.border_bottom or h))
    if bot - top < 2 * period:
        return None
    ink = g[int(top):int(bot), x0:x1] < ink_threshold
    cw = max(1, x1 - x0)
    prof = ink.sum(axis=1)
    act = (prof >= max(2, 0.04 * cw)) & (prof < 0.5 * cw)          # 满宽行是版框线，不算字墨
    runs, i, n = [], 0, len(act)
    while i < n:
        if act[i]:
            j = i
            while j < n and act[j]:
                j += 1
            runs.append([i, j])
            i = j
        else:
            i += 1
    merged: list = []
    for r_ in runs:
        if merged and r_[0] - merged[-1][1] < INK_CUT_JOIN * period:
            merged[-1][1] = r_[1]
        else:
            merged.append(r_)
    merged = [r_ for r_ in merged if r_[1] - r_[0] >= INK_CUT_MIN_RUN * period]
    if not merged or len(merged) > INK_CUT_MAX_RUNS:
        return None
    if (merged[-1][1] - merged[0][0]) > INK_CUT_MAX_SPAN * (bot - top):
        return None
    from ..impl.keben import row_boundaries as _rb0
    Cell_, Res_ = getattr(RB, "Cell", _rb0.Cell), getattr(RB, "RowBoundaryResult", _rb0.RowBoundaryResult)
    cells, bounds = [], []
    sm = np.convolve(prof.astype(float), np.ones(5) / 5.0, mode="same") / cw          # 平滑后的行墨占比
    for a, b in merged:
        ya, yb = top + a, top + b
        L = b - a
        best = None
        for k in range(max(1, int(L / (1.7 * period))), int(L / (0.55 * period)) + 2):
            cuts, cost = [], 0.0
            for q in range(1, k):
                c0 = a + L * q / k
                lo, hi = int(max(a + 1, c0 - 0.18 * period)), int(min(b - 1, c0 + 0.18 * period))
                if hi <= lo:
                    cuts.append(c0)
                    continue
                j = lo + int(np.argmin(sm[lo:hi + 1]))
                cuts.append(float(j))
                cost += float(sm[j])
            sizes = np.diff([a] + cuts + [b])
            cost = cost / max(1, k - 1) * 4.0 + float(np.mean(np.abs(sizes / period - 1.15))) * 0.5   # 字高常略大于页级字距（题名／子目）
            if best is None or cost < best[0] - 1e-9:
                best = (cost, k, cuts)
        _c, k, cuts = best
        edges = [ya] + [top + c for c in cuts] + [yb]
        slot0 = int(round(ya / period)) + 1
        for q in range(k):
            cells.append(Cell_(slot=slot0 + q, y0=edges[q], y1=edges[q + 1], x0=cx[0], x1=cx[1], kind="char", order=len(cells) + 1))
            bounds.extend([edges[q], edges[q + 1]])
    return Res_(boundaries=sorted(set(bounds)), blank_intervals=[], valleys=[], period=period,
                cells=cells, content_x=cx)


def _blank_grid(RB, gc, n_slots: int, width: int):
    """空栏列：版框上下等分 `n_slots` 格、全记空（`blank_column_grid`）。"""
    top, bot = float(gc.border_top), float(gc.border_bottom)
    n = max(1, int(n_slots))
    bounds = [top + (bot - top) * k / n for k in range(n + 1)]
    cx = tuple(float(v) for v in (gc.content_x or (0, width)))
    from ..impl.keben import row_boundaries as _rb0
    Cell_, Res_ = getattr(RB, "Cell", _rb0.Cell), getattr(RB, "RowBoundaryResult", _rb0.RowBoundaryResult)
    cells = [Cell_(slot=k + 1, y0=bounds[k], y1=bounds[k + 1], x0=cx[0], x1=cx[1], kind="blank", order=k + 1)
             for k in range(n)]
    return Res_(boundaries=bounds, blank_intervals=[], valleys=[], period=(bot - top) / n,
                                cells=cells, content_x=cx)


def _apply_ruled_blank(pc: PageCells, ctx, page: int, skip: set[int]) -> PageCells:
    """空表格页（`ruled_blank`，判据见 `seg/ruled_blank`）：只有横格线的列整列记空。人钉的列（`skip`）与职名列不动。

    先看各列墨占比，疑似列不够就返回，不读原图——绝大多数页到此为止。"""
    from ..seg import ruled_blank as _ruled

    cols = []
    for c in pc.columns:
        inks = [float(z.ink_ratio) for z in c.cells if z.kind != "blank"]
        if not c.ok or c.col in skip or "roster" in c.flags or not inks or any(not z.quad_page for z in c.cells):
            continue
        cols.append((c, inks))
    if sum(max(i) <= _ruled.INK_MAX for _, i in cols) < _ruled.MIN_COLS:
        return pc
    gray = ctx.raw_page(page)
    if gray.ndim == 3:
        gray = gray.mean(axis=2)
    width = gray.shape[1]
    spec = []
    for c, inks in cols:
        xs = [width - 1 - q[0] for z in c.cells for q in z.quad_page]      # quad_page 是右上原点
        ys = [q[1] for z in c.cells for q in z.quad_page]
        spec.append({"col": c.col, "box": (min(xs), min(ys), max(xs), max(ys)), "ink": inks})
    hit = set(_ruled.ruled_blank_cols(gray, spec, float(pc.ref_w or 0), float(pc.period or 0), INK_THRESHOLD))
    if not hit:
        return pc
    out = []
    for c in pc.columns:
        if c.col not in hit:
            out.append(c)
            continue
        cells, seen = [], set()
        for z in c.cells:
            if z.slot in seen:                # 夹注 a/b 两半并成一个空格
                continue
            seen.add(z.slot)
            x0, x1 = c.content_x or (z.x0, z.x1)
            cells.append(z.model_copy(update={"kind": "blank", "sub": None, "gap_center": None, "x0": float(x0), "x1": float(x1),
                                              "order": len(cells) + 1, "flags": [], "suspect_jiazhu_body": False}))
        out.append(c.model_copy(update={"cells": cells, "flags": [*c.flags, f"{_ruled.FLAG}：整列只有横格线（空表格页），记空"]}))
    return pc.model_copy(update={"columns": out})


def _check_col_shift(layout: dict, ctx, p, page: int, gate, n: int) -> tuple[dict, str]:
    """整页错一列的格位表挪回来（`layout_col_check`，判据见 `seg/col_shift`）。返回（这一页用的表，说明）；不用挪时原样返回。"""
    from ..seg import col_shift as cs
    from .row_segment_pagemap import page_shifts
    got = page_shifts(ctx.book.id, page, layout, _pm_pins(p) if p.page_map == "pins" else "",
                      include_detail=p.use_dzg_runs_spec)
    if got is None:
        return layout, ""
    k0, at = got
    rows = {k: at(k) for k in sorted({-1, 0, 1, k0})}
    if not any(cs.differs(rows[k], rows[k0]) for k in rows if k != k0):
        return layout, ""                     # 挪不挪都一样（整页满行正文），不读图
    mks = {}
    for gc in gate.columns:
        if gc.admitted and gc.border_bottom:
            img = ctx.image("column_image", column_key(page, gc.col))
            x0, x1 = gc.content_x or (0, img.shape[1])
            mk = cs.marks(img, x0, x1, gc.border_top or 0, gc.border_bottom, n, INK_THRESHOLD)
            if mk is not None:
                mks[gc.col] = mk
    k, why = cs.pick(mks, rows, k0)
    if k == k0:
        return layout, ""
    return ({**{key: r for key, r in layout.items() if key[0] != page}, **{(page, c): r for c, r in rows[k].items()}},
            f"{cs.FLAG}：格位表列号 {k0:+d}→{k:+d}（{why}）")


LEFT_SOLO_MIN_RUN = 4        # 连续这么多格号只有 b 半有字才算左行单行段
LEFT_SOLO_B_CC = 250         # b 半最大连通体下限（同 jiazhu_split.ROW_B_CC：真笔画）
LEFT_SOLO_A_CC = 120         # a 半最大连通体上限：再大就是真有字
LEFT_SOLO_A_INK = 0.08       # a 半墨占格比下限：假 a 格宽（≈1.6×半格宽）、墨只有污点，占比 0.03–0.06；真字 ≥0.1


def _max_cc(img: np.ndarray, x0: float, y0: float, x1: float, y1: float, thr: int) -> int:
    """列图 [x0,x1)×[y0,y1) 里墨的最大 8 连通体面积（没有墨为 0）。"""
    import cv2
    h, w = img.shape[:2]
    xa, xb, ya, yb = max(0, int(round(x0))), min(w, int(round(x1))), max(0, int(round(y0))), min(h, int(round(y1)))
    if xb <= xa or yb <= ya:
        return 0
    b = (img[ya:yb, xa:xb] < thr).astype(np.uint8)
    if b.ndim == 3:
        b = b.max(axis=2)
    if not b.any():
        return 0
    n, _lab, st, _c = cv2.connectedComponentsWithStats(np.ascontiguousarray(b), connectivity=8)
    return int(st[1:, 4].max()) if n > 1 else 0


def _left_solo_runs(r, img, thr: int) -> list[tuple[int, int]]:
    """只有左行（b 半）有字的连续格号段，每段 (首格, 末格)；同时改写 `r.cells`：段内假 a 格摘掉，
    字在左行却被发成宽 a 格的（唯一的半格是 a、墨在缝左，`half_notes`／`one_half` 按墨多的半边发）改成 b 格。
    缝取本列实测缝的中位数（没有就取列内容窗口正中）。"""
    by: dict[int, dict[str, object]] = {}
    for c in r.cells:
        if c.sub in ("a", "b") and str(c.kind).startswith("jiazhu"):
            by.setdefault(int(c.slot), {})[c.sub] = c
    if not by:
        return []
    seams = sorted(float(c.gap_center) for c in r.cells if c.sub == "a" and c.gap_center is not None
                   and "b" in by.get(int(c.slot), {}))
    if seams:
        xm = seams[len(seams) // 2]
    else:
        xs = [(float(c.x0), float(c.x1)) for c in r.cells if c.sub in ("a", "b")]
        xm = (min(x[0] for x in xs) + max(x[1] for x in xs)) / 2.0
    only: list[int] = []
    for sl, d in sorted(by.items()):
        cs = list(d.values())
        x0 = min(float(c.x0) for c in cs)
        x1 = max(float(c.x1) for c in cs)
        y0 = min(float(c.y0) for c in cs)
        y1 = max(float(c.y1) for c in cs)
        if _max_cc(img, x0, y0, xm, y1, thr) < LEFT_SOLO_B_CC:
            continue
        right = _max_cc(img, xm, y0, x1, y1, thr)
        a = d.get("a")
        if right < LEFT_SOLO_A_CC or (a is not None and "b" in d and float(a.ink_ratio) < LEFT_SOLO_A_INK):
            only.append(sl)
    runs: list[tuple[int, int]] = []
    i = 0
    while i < len(only):
        j = i
        while j + 1 < len(only) and only[j + 1] == only[j] + 1:
            j += 1
        if j - i + 1 >= LEFT_SOLO_MIN_RUN:
            runs.append((only[i], only[j]))
        i = j + 1
    if not runs:
        return []
    inrun = {sl for lo, hi in runs for sl in range(lo, hi + 1)}
    bs = [c for c in r.cells if c.sub == "b" and int(c.slot) in inrun]
    bx0 = sorted(float(c.x0) for c in bs)[len(bs) // 2] if bs else None
    bx1 = max(float(c.x1) for c in r.cells)                # 右半没有字：b 格放宽到内容窗口右缘（缝按右缘记），字的右半不被邻格的缝削掉
    keep = []
    for c in r.cells:
        if c.sub == "a" and str(c.kind).startswith("jiazhu") and int(c.slot) in inrun:
            if "b" in by[int(c.slot)]:
                continue                                   # 假 a 格：摘掉
            if bx0 is not None:                            # 唯一的半格是 a、字在左行：改成 b 格
                c.kind = "jiazhu_b"
                c.x0, c.x1, c.gap_center = bx0, bx1, float(bx1)
        elif c.sub == "b" and int(c.slot) in inrun:
            c.x1, c.gap_center = bx1, float(bx1)
        keep.append(c)
    r.cells = keep
    return runs


def _minus_one_better(img, old: list, new: list, period: float) -> tuple[bool, tuple[int, int, int], tuple[int, int, int]]:
    """满列按少一格重切（`new`）是不是真比原来（`old`）好：劈字不多、穿字严格变少、没有一格挤着两字、没有过高的格。
    另返回两边的（劈字, 穿字, 挤字）。"""
    def m(cells):
        return (_split_chars(img, cells, period, INK_THRESHOLD), _cut_rows(img, cells, INK_THRESHOLD),
                len(_merged_cuts(img, cells, period, INK_THRESHOLD)))
    was, now = m(old), m(new)
    tall = max(c.y1 - c.y0 for c in new) > SHORT_RETRY_TALL * period
    return now[0] <= was[0] and now[1] < was[1] and not now[2] and not tall, was, now


#: 格里（不算从上下邻格探进来的笔画）的墨不到 DOT_INK × period²、且都聚在边长 DOT_SIDE × period 的小方块里：只是个黑点，不是字（字里最少墨的「丶」也有 0.03 以上）
DOT_INK, DOT_SIDE = 0.012, 0.12
#: 首格上沿外、同一块笔画伸出去多少才外延（倍 period）：下限 0.3 只管真丢了一截的（差十几 px 的取字块那一步自己会补，抽 96 列有 3 列是这种），上限免得并进上面别的东西
TOP_GROW_MIN, TOP_GROW_MAX = 0.3, 0.7
TOP_GROW_GAP = 0.08          # 笔画断开不超过这么多（倍 period）还算同一个字


def _tidy_ends(r, gray, period: float):
    """选定格网后的两处小修（2027-01-01，CV2）：

    - 整宽 char 格里只有一个小黑点（表说该有字、图上是字间空格里的污点，汉书 20:76:8）→ 记空；
    - 列里第一个字的笔画伸出它那格的上沿（整列只有一个字、格网没有别的字可对，汉书 13:19:4「度」只框住下半）→ 上沿外延到墨顶。
      只在上面没有别的格、伸出去的是同一块连着的笔画、且墨顶没贴着列图上端（版框残段）时动。

    没有要改的原样返回同一个对象。"""
    import cv2
    import dataclasses

    live = sorted((c for c in r.cells if c.kind != "blank"), key=lambda c: c.y0)
    if not live:
        return r
    h, w = gray.shape[:2]
    upd: dict[int, object] = {}
    for c in live:
        if c.kind != "char" or c.sub is not None or c.ink_ratio > 0.05:
            continue
        y0, y1, x0, x1 = max(0, int(c.y0)), min(h, int(c.y1)), max(0, int(c.x0)), min(w, int(c.x1))
        ink = gray[y0:y1, x0:x1] < INK_THRESHOLD
        if not ink.any():
            continue
        n, _lab, st, _c = cv2.connectedComponentsWithStats(ink.astype("uint8"), connectivity=8)
        inner = [st[i] for i in range(1, n) if st[i, 1] > 0 and st[i, 1] + st[i, 3] < ink.shape[0]]      # 贴着格上下沿的是邻字探进来的笔画
        if not inner or sum(int(b[4]) for b in inner) > DOT_INK * period * period or max(st[1:, 3]) > 0.3 * (y1 - y0):
            continue
        if (max(b[0] + b[2] for b in inner) - min(b[0] for b in inner) <= DOT_SIDE * period
                and max(b[1] + b[3] for b in inner) - min(b[1] for b in inner) <= DOT_SIDE * period):
            upd[id(c)] = dataclasses.replace(c, kind="blank")
    first = live[0]
    if first.kind == "char" and first.sub is None and id(first) not in upd and not any(c.y0 < first.y0 for c in r.cells):
        y0, y1, x0, x1 = int(first.y0), min(h, int(first.y1)), max(0, int(first.x0)), min(w, int(first.x1))
        lo = max(0, int(y0 - TOP_GROW_MAX * period))
        if y0 > lo and y1 > y0:
            _n, lab, st, _c = cv2.connectedComponentsWithStats((gray[lo:y1, x0:x1] < INK_THRESHOLD).astype("uint8"), connectivity=8)
            cut = y0 - lo
            cross = [i for i in np.intersect1d(lab[max(0, cut - 1)], lab[cut]) if i and st[i, 1] < cut and st[i, 3] >= 0.3 * period]
            if cross:
                top = lo + int(min(st[i, 1] for i in cross))
                rows = (gray[lo:top, x0:x1] < INK_THRESHOLD).any(axis=1)      # 紧挨着的散笔（「度」头上那一点）一起收进来
                while top > lo and rows[max(0, top - lo - int(TOP_GROW_GAP * period)):top - lo].any():
                    top = lo + int(np.nonzero(rows[:top - lo])[0][-1])
                if y0 - top >= TOP_GROW_MIN * period and top > lo and top >= 0.05 * period:
                    upd[id(first)] = dataclasses.replace(first, y0=float(max(0, top - 2)))
    if not upd:
        return r
    return dataclasses.replace(r, cells=[upd.get(id(c), c) for c in r.cells])


def _tidy_big_head(r, gray, period: float, head_slots=()):
    """字头大字并完之后，剩下的整宽 char 格里形状是并排两小字、笔画又细的（`jiazhu_split.thin_pair_seam`）拆成夹注 a/b 两半。

    放在并大字之后：圈注「六」的下半截也扁、也两块，但它先被大字收走了。再去掉空半格、把字头框与邻格之间没人要的墨分掉
    （`seg/big_head.tidy_halves`／`claim_head_gaps`）。没有要改的原样返回；改了的列按格号重排读序（连续的夹注格先右行、后左行）。"""
    import dataclasses

    from ..impl.keben import jiazhu_split

    w_full = max((c.x1 - c.x0 for c in r.cells if c.kind != "blank"), default=0)
    seams: dict[int, float] = {}
    for c in r.cells:
        if c.kind == "char" and c.sub is None and c.y1 - c.y0 <= 1.3 * period and c.x1 - c.x0 >= 0.9 * w_full:
            cx = jiazhu_split.thin_pair_seam(gray[int(c.y0):int(c.y1), int(c.x0):int(c.x1)], period)
            if cx is not None:
                seams[id(c)] = float(int(c.x0)) + cx
    by: dict[int, list] = {}
    for c in r.cells:
        if id(c) in seams:
            g = seams[id(c)]
            halves = [("jiazhu_a", g, c.x1), ("jiazhu_b", c.x0, g)]
            by.setdefault(int(c.slot), []).extend(
                dataclasses.replace(c, kind=k, x0=float(a), x1=float(b), gap_center=g,
                                    ink_ratio=round(_box_ink_ratio(gray, a, c.y0, b, c.y1, INK_THRESHOLD), 4)) for k, a, b in halves)
        else:
            by.setdefault(int(c.slot), []).append(c)
    cells = [c for s in sorted(by) for c in by[s]]
    live = [c for c in cells if c.kind != "blank"]
    if not live:
        return r
    ink = gray < INK_THRESHOLD
    x_lo, x_hi = float(min(c.x0 for c in live)), float(max(c.x1 for c in live))
    new = _big_head.tidy_halves(cells, ink, x_lo, x_hi)
    heads = {id(c) for c in new if c.kind == "char" and c.x1 - c.x0 >= 0.9 * w_full
             and (int(c.slot) in head_slots      # 圈注的圈线细，量粗细不过关，但已经并成大字了
                  or c.y1 - c.y0 >= 1.3 * period and _big_head.is_thick(ink[int(c.y0):int(c.y1), int(c.x0) + 6:int(c.x1) - 6], period,
                                                                       jiazhu_split.strip_edge_rules, jiazhu_split.stroke_width))}
    new = _big_head.claim_head_gaps(new, heads, ink, period)
    if not seams and new is cells:
        return r
    by = {}
    for c in new:
        by.setdefault(int(c.slot), []).append(c)
    out, run, prev = [], [], None

    def _flush():
        out.extend([c for c in run if c.sub != "b"] + [c for c in run if c.sub == "b"])
        run.clear()
    for s in sorted(by):
        pair = any(c.sub in ("a", "b") for c in by[s])
        if run and not (pair and s == (1 if prev == -1 else prev + 1)):      # 格号没有 0；并进大字的格号是缺的，段到此断开
            _flush()
        (run if pair else out).extend(by[s])
        prev = s
    _flush()
    return dataclasses.replace(r, cells=[dataclasses.replace(c, order=k + 1) for k, c in enumerate(out)])


def _merge_big_heads(r, img, p, period: float):
    """字头大字并格（`seg/big_head`）：先在整列找大字（笔画横跨中缝、去括线、去居中小字），再把它覆盖的整宽 char 格并成一格。

    返回 (新结果, 并格后的格号表)。新格：kind=char、slot／seam_top 取最上一格，seam_bottom 取最下一格，y 取这些格的并集
    （墨伸出去的一头外延到墨边，被压到的邻格让出：邻格的这一边挪到新边，折线缝作废），order 取最上一格，后面的格读序顺延；
    被并掉的格的切点候选一并去掉。没有可并的格原样返回（同一个对象）。
    """
    import dataclasses

    from ..impl.keben import jiazhu_split

    gray = img if img.ndim == 2 else img.mean(axis=2)
    live = sorted((c for c in r.cells if c.kind != "blank"), key=lambda c: (c.y0, c.x0))
    if len(live) < 2:
        return r, []
    w_full = max(c.x1 - c.x0 for c in live)
    x_lo, x_hi = int(min(c.x0 for c in live)) + 6, int(max(c.x1 for c in live)) - 6
    y_lo, y_hi = int(live[0].y0) + 25, int(live[-1].y1) - 25
    ink = gray < INK_THRESHOLD
    heads = _big_head.detect_heads(ink, x_lo, x_hi, y_lo, y_hi, period, min_w_frac=BIG_HEAD_MIN_W,
                                   max_cc_rows=BIG_HEAD_MAX_ROWS)
    # 并的候选：整宽 char 格；同一格位的夹注 a/b 半格各占一行 live，不可并（False）
    # v6（KX 12-09，殿本 v03 p21 第 1 列「丏」）：大字最下一笔（长竖钩）伸进下一格、被认成單行小注 jiazhu_solo（只占半宽）时，
    # 这一格也算可并——它与大字区间重叠，是大字的尾巴，不是小注
    spans = [(c.y0, c.y1, True if (c.kind == "char" and c.x1 - c.x0 >= 0.9 * w_full or c.kind == "jiazhu_solo")
              else (None if c.kind in ("jiazhu_a", "jiazhu_b") else False)) for c in live]
    # v9：夹注 a/b 半格看中缝有没有被大字笔画横穿（见 big_head.assign_heads）
    _xm, _hw = (x_lo + x_hi) / 2.0, max(2.0, 0.05 * (x_hi - x_lo))
    _band = ink[:, int(_xm - _hw):int(_xm + _hw) + 1]
    # 细竖线（书名框竖边、界行残线）不算横穿：横向开运算抹掉宽 < k 的竖细线，只留横笔与粗笔画
    _k = max(3, int(round(0.03 * (x_hi - x_lo))))
    if _band.shape[1] >= _k:
        _er = np.ones((_band.shape[0], _band.shape[1] - _k + 1), bool)
        for _j in range(_k):
            _er &= _band[:, _j:_j + _er.shape[1]]
        _op = np.zeros_like(_band, dtype=bool)
        for _j in range(_k):
            _op[:, _j:_j + _er.shape[1]] |= _er
        _band = _op
    def _seam_ink(y0, y1):
        y0, y1 = int(max(0, y0)), int(min(_band.shape[0], y1))
        return float(_band[y0:y1].any(axis=1).mean()) if y1 > y0 else 0.0
    groups = [([live[i] for i in idx], y0, y1) for idx, y0, y1 in _big_head.assign_heads(heads, spans, period, seam_ink=_seam_ink)]
    used_ids = {id(c) for g in groups for c in g[0]}
    # 探测漏的：连着的整宽格两两配对。v5：整宽空白格也排进来（字整个落在一格里、另一格空，如「一」「二」），只能和有字的格配
    full_blank = [c for c in r.cells if c.kind == "blank" and c.x1 - c.x0 >= 0.9 * w_full and live[0].y0 <= c.y0 <= live[-1].y1]
    live2 = sorted(live + full_blank, key=lambda c: (c.y0, c.x0))
    spans2 = [(c.y0, c.y1, c.x1 - c.x0 >= 0.9 * w_full and c.kind in ("char", "blank")) for c in live2]
    blank_idx = frozenset(i for i, c in enumerate(live2) if c.kind == "blank")
    used2 = {i for i, c in enumerate(live2) if id(c) in used_ids}
    groups += [([live2[i] for i in idx], y0, y1)
               for idx, y0, y1 in _big_head.pair_runs(ink, spans2, used2, x_lo, x_hi, period, blank=blank_idx)]
    # v10：按笔画粗细再兜一道，以格位为单位（一格位里的夹注半格一起算）
    taken = {id(c) for g in groups for c in g[0]}
    by_slot: dict[int, list] = {}
    for c in live2:
        by_slot.setdefault(int(c.slot), []).append(c)
    slot_cells = sorted(by_slot.values(), key=lambda cs: min(c.y0 for c in cs))
    rows = [(min(c.y0 for c in cs), max(c.y1 for c in cs),
             "used" if any(id(c) in taken for c in cs) else "blank" if all(c.kind == "blank" for c in cs) else "ink") for cs in slot_cells]
    groups += [([c for i in idx for c in slot_cells[i]], y0, y1)
               for idx, y0, y1 in _big_head.thick_pairs(ink, rows, x_lo, x_hi, period,
                                                       jiazhu_split.strip_edge_rules, jiazhu_split.stroke_width)]
    groups.sort(key=lambda g: g[0][0].y0)
    if not groups:
        return r, []
    swap: dict[int, object] = {}                     # id(旧格) → 新格（None＝被并掉）
    heads_slots: list[int] = []
    drop_slots: set[int] = set()
    for cs, y0, y1 in groups:
        top, bot = cs[0], cs[-1]
        # 并出的格沿用有字的那一格（v5 起可能一头是空白格）的格号、读序、kind；v9 起组里可能有夹注 a/b 半格，优先取整宽字格
        base = (next((c for c in cs if c.kind == "char"), None) or next((c for c in cs if c.kind == "jiazhu_solo"), None)
                or next(c for c in cs if c.kind != "blank"))
        shape = {} if base.kind == "char" else {"kind": "char", "gap_center": None, "x0": float(min(c.x0 for c in live)),
                                                "x1": float(max(c.x1 for c in live))}
        merged = dataclasses.replace(base, **shape, y0=float(y0), y1=float(y1), seam_top=top.seam_top, seam_bottom=bot.seam_bottom,
                                     ink_ratio=round(max(c.ink_ratio for c in cs), 4))
        swap[id(base)] = merged
        for c in cs:
            if c is not base:
                swap[id(c)] = None
                drop_slots.add(c.slot)
        heads_slots.append(base.slot)
    cells = []
    for c in r.cells:
        if id(c) in swap:
            if swap[id(c)] is not None:
                cells.append(swap[id(c)])
            continue
        cells.append(c)
    # 墨外延压到的邻格让位（只挪紧挨着的那条边，折线缝作废；剩不到 0.3 格高就不挪）
    merged_ids = {id(v) for v in swap.values() if v is not None}
    boxes = [(g[1], g[2]) for g in groups]
    out_cells = []
    for c in cells:
        if id(c) not in merged_ids:
            for b0, b1 in boxes:
                if c.y0 < b0 < c.y1 and b0 - c.y0 >= 0.3 * period:
                    c = dataclasses.replace(c, y1=float(b0), seam_bottom=None)
                elif c.y0 < b1 < c.y1 and c.y1 - b1 >= 0.3 * period:
                    c = dataclasses.replace(c, y0=float(b1), seam_top=None)
        out_cells.append(c)
    gone = sorted(c.order for c in r.cells if id(c) in swap and swap[id(c)] is None and c.order is not None)
    out_cells = [dataclasses.replace(c, order=c.order - sum(1 for g in gone if g < c.order)) for c in out_cells]
    cuts = [cp for cp in r.cut_candidates if cp.slot_below not in drop_slots]
    return dataclasses.replace(r, cells=out_cells, cut_candidates=cuts), sorted(heads_slots)




class _ColumnCut:
    """一列的字间切分（`RowSegmentStep.run_page` 逐列建一个，2026-12-31 从那里的循环体拆出来，做法与产物不变）。

    `pg` 是这一页各列共用的东西（参数、闸、整理本格位表、人裁、印章、等距格网…），列里只读，结果追加进 `pg.out`／`pg.alt_out`；
    `self` 上的是这一列走到当前的状态：`r` 现行格网、`lay`／`occ` 整理本格位、`cands`／`scores` 候选与分数、`prior_flags` 旗。"""

    def __init__(self, pg, gc) -> None:
        self.pg, self.gc = pg, gc

    def run(self) -> None:
        if not self._prepare():
            return
        self._first_grid()
        if self.lay is not None and self.r is not None and self.lay_cuts is None:
            self._propose()
            self._weigh()
            self._pick_under_seal()
            if self.best is None:
                self._pick()
                self._mend()
                self._veto_tall()
            if self.pg.p.arbiter or self.pg.trace is not None:
                self._arbitrate()
            self._adopt()
        if not self._fallback():
            return
        self._varpitch()
        self._refine()
        self._retry_fewer()
        self._retry_full()
        self._jiazhu()
        self.pg.out.append(self._emit(self.r, self.base, self.prior_flags, self.lay, self.occ, self.n_raised_col))
        self._alternates()

    def _prepare(self) -> bool:
        """这一列的格数、抬头级数、整理本格位、列图。不切的列（未过闸、缺页级字距）记好结果并返回 False。"""
        pg = self.pg
        _seal_impl, _sig, book_forced_jz, book_forced_main, book_head_raise = pg._seal_impl, pg._sig, pg.book_forced_jz, pg.book_forced_main, pg.book_head_raise
        book_resolved, book_slots, col_slots_tab, ctx, effective_body_slots = pg.book_resolved, pg.book_slots, pg.col_slots_tab, pg.ctx, pg.effective_body_slots
        gate, layout, n_body, out, ov = pg.gate, pg.layout, pg.n_body, pg.out, pg.ov
        p, page, page_w, seals, wins = pg.p, pg.page, pg.page_w, pg.seals, pg.wins
        # 逐列格数：页级参数与闸给的 hint 取大者。hint 是「这一列墨跨度
        # 装得下几个字」（见 GateColumn.n_raised_hint）——同一页上有的抬头列
        # 多一格、有的不多，页级参数给不出这个差别，DP 只能丢掉首字。
        self.n_raised_col = max(p.n_raised, getattr(self.gc, "n_raised_hint", 0) or 0)
        self.hr_verdict = book_head_raise.get((page, self.gc.col))
        if self.hr_verdict is not None:
            self.n_raised_col = self.hr_verdict
        # 版框装不下 n_body 格的页（vol01/5 只有 20 行）按实际行数切，见
        # row_boundaries.effective_body_slots
        self.n_body_col = effective_body_slots(n_body, self.gc.border_top, self.gc.border_bottom, gate.period, tol=p.body_slots_tol)
        # 人裁逐列字数覆盖优先于上面两条自动判据——人是终审，跟
        # `_apply_resolved_cut` 里"人裁收敛成功就不再是升级"同一条纪律。
        self.slot_override = book_slots.get((page, self.gc.col))
        if self.slot_override is not None:
            self.n_body_col = self.slot_override.n_slots
        # 逐列字数表（`col_slots`）：没有人裁逐列字数的列按表的格数切；本列带别的人裁（钉线、强制正文／小注等）也不套
        self.auto_slots = None
        self.n_body_plain = self.n_body_col
        if self.slot_override is None and col_slots_tab:
            row_cs = col_slots_tab.get((page, self.gc.col))
            n_cs = row_cs.get("n") if row_cs else None
            if isinstance(n_cs, int) and n_cs > 0 and not ov.column(page, self.gc.col).blocks_layout:
                self.auto_slots = row_cs
                self.n_body_col = n_cs
        self.col_resolved = {slot: kind for (pg, col, slot), kind in book_resolved.items()
                        if pg == page and col == self.gc.col}
        # 带任何人裁（逐列字数、切点、钉线、强制正文/小注）的列：人裁都按格号记，下面三个结构先验
        # 一改格数或抬头级数，格号就对不上，所以一律不动（人裁为终裁）
        self.human_col = ov.column(page, self.gc.col).blocks_layout
        # 逐列格位先验（layout_prior）：抬头级数按表定（不只往上补——闸给书名列多加的那格
        # 抬头余量会让书名首字编成 -1、整列格号差一格），DP 加逐格掩码，夹注 / 正文格强制
        self.lay = _layout_row(layout, page, self.gc.col, p.layout_gap_cols_empty, p.layout_tail_empty) if not self.human_col else None
        self.in_table = self.lay is not None
        self.occ_tab = set(self.lay["slots"]) if self.in_table and not self.lay.get("raised") else set()      # 表原说的占位（后面可能改取无先验格网、lay 清掉）
        self.top_slack = self.gc.top_slack
        self.lay_kw: dict = {}
        self.forced_jz = book_forced_jz.get((page, self.gc.col))
        self.forced_main = book_forced_main.get((page, self.gc.col))
        self.fake_raise = False
        self.lay_alt = None     # 闸版格网（抬头级数听闸、表只管格的有无），见下
        self.gate_raised = self.n_raised_col
        self.occ: set = set()   # 版式先验占了的格位（lay 为 None 时不用）
        self.lay_cuts: "list[float] | None" = None
        self.lay_cuts_dy = 0.0
        if self.lay is not None:
            if self.hr_verdict is not None:
                self.lay = _reraise(self.lay, self.hr_verdict)
            self.occ = set(self.lay["slots"])
            want = int(self.lay.get("raised", 0))
            self.fake_raise = _gate_raise_conflicts(want, self.n_raised_col, self.occ, _raise_box_real(wins, self.gc.col, gate.period))
            if want != self.n_raised_col:
                self.lay_alt = (self.n_raised_col, self.gc.top_slack, {s for s in self.occ if s > 0 or s >= -self.n_raised_col})
            self.n_raised_col = want
            self.n_body_col = _restore_layout_body_slots(
                self.n_body_col, n_body, self.occ,
                grow=bool(p.layout_slots_grow),
                locked=(self.slot_override is not None or self.auto_slots is not None),
            )
            # 格位表人定格线（`cuts`，见 `_layout_cuts`）：格数照线；表里没写这个键的列产物不变
            if self.lay.get("cuts") is not None:
                img_l = ctx.image("column_image", column_key(page, self.gc.col))
                col_h_now = int(img_l.shape[0])
                wrec_l = wins.column(self.gc.col)
                mapper_l = None if wrec_l is None else ColumnMapper.of(page_w, wrec_l)
                self.lay_cuts = _layout_cuts(self.lay, col_h_now, want, mapper_l, img_l.shape[1] / 2.0)
                if self.lay_cuts is not None:
                    self.n_body_col = len(self.lay_cuts) - 1 - want
                    if self.lay_cuts != [float(y) for y in self.lay["cuts"]]:
                        self.lay_cuts_dy = round(max(abs(a - float(b)) for a, b in zip(self.lay_cuts, self.lay["cuts"])), 1)
            self.top_slack = self.gc.border_top if want else self.gc.top_slack
            def _lkw(lay_, occ_, nb_, nr_):
                return _layout_kw(lay_, occ_, nb_, nr_, use_runs_spec=p.use_dzg_runs_spec, seg_params=_sig)
            self._lkw = _lkw
            self.lay_kw, self.forced_jz, self.forced_main = self._lkw(self.lay, self.occ, self.n_body_col, self.n_raised_col)
        self.base = dict(col=self.gc.col, n_body_slots=self.n_body_col, n_raised=self.n_raised_col,
                    period=gate.period, ref_w=gate.ref_w, content_x=self.gc.content_x,
                    border_top=self.gc.border_top, border_bottom=self.gc.border_bottom,
                    top_slack=self.top_slack)
        if not self.gc.admitted:
            out.append(ColumnCells(ok=False, error="未过交接闸: " + "; ".join(self.gc.reject), **self.base))
            return False
        if gate.period is None:
            out.append(ColumnCells(ok=False, error="页级 period 缺失", **self.base))
            return False
        self.img = ctx.image("column_image", column_key(page, self.gc.col))
        self.inkcut = False
        if _seal_impl.inkcut is not None and seals and self.lay is not None:
            wrec0 = wins.column(self.gc.col)
            if wrec0 is not None:
                mapper0 = ColumnMapper.of(page_w, wrec0)
                if _under_stain(seals, mapper0, self.gc.content_x or (0, self.img.shape[1]), self.gc.border_top, gate.period):
                    rows_ = _seal_rows(seals, mapper0, self.gc.content_x or (0, self.img.shape[1]), self.img.shape[0])
                    if rows_ is not None:
                        self.img = _seal_impl.inkcut(self.img, rows_, INK_THRESHOLD, notes=bool(self.lay.get("notes")))
                        self.inkcut = True
        # 先粗后精（2026-11-03，全唐文 CPU 提速）：下面挑格网要把一列切十几遍（表／闸抬头／挪一格／等距格网／挤格逐条去线），
        # 每遍都跑折线候选（find_seam）和 U-Net 判官——全唐文册06 p27 一页 339 次前向，落进产物的切点只有 15 个。
        # 挑格网的打分（_split_chars／_mask_misses／_uneven／_cut_rows／_merged_cuts／_blank_frame_junk）和
        # C/D 字数先验只看格的 y0/y1/kind/slot；折线与判官只写 seam_top/seam_bottom 和 cut_candidates，不动格的 y0/y1/kind。
        # 所以试切一律 seam_band=0、不叫判官，挑定之后对中选的那一遍按原参数重切一次，再补上列端记空（_blank_frame_junk
        # 原地改 kind，重切出来的是新对象）。产物逐字节不变（code_equiv 验证）。
        self.nojz = [False]                  # alt_nojz 的备选那一遍：不认雙行小注
        self.bnet_flags: list[str] = []
        return True

    def _try(self, n_body: int, alt: tuple | None = None, grid: bool = False, bounds: list[float] | None = None,
             final: bool = False, lam: float | None = None):
        pg = self.pg
        NONUNIFORM_LAM, _dense_rows, _forced_jz_net_veto, _jiazhu_seam_snap, _legacy_qtw = pg.NONUNIFORM_LAM, pg._dense_rows, pg._forced_jz_net_veto, pg._jiazhu_seam_snap, pg._legacy_qtw
        _straight_seam_ink, book_pins, book_solo, free_split, gate = pg._straight_seam_ink, pg.book_pins, pg.book_solo, pg.free_split, pg.gate
        grids, hook_kw, jiazhu_pair_check, judge, p = pg.grids, pg.hook_kw, pg.jiazhu_pair_check, pg.judge, pg.p
        page, row_split, segment_column = pg.page, pg.row_split, pg.segment_column
        n_r, t_s, l_kw, f_jz, f_main = (alt if alt is not None else
                                        (self.n_raised_col, self.top_slack, self.lay_kw, self.forced_jz, self.forced_main))
        _per = gate.period
        if (self.gc.border_bottom
                and ((self.slot_override is not None and not self.slot_override.uniform)
                     or (self.auto_slots is not None and self.auto_slots.get("uniform") is False))):
            # 题署小字列（34 字挤进 25 格的版框）：周期取版框高÷格数，不用页周期（原 slots_frame_period 已收成固定开）
            _per = (float(self.gc.border_bottom) - max(0.0, float(self.gc.border_top or 0.0))) / (n_body + n_r)
        res = segment_column(
            self.img, period=_per, n_body_slots=n_body, n_raised=n_r,
            border_top=self.gc.border_top, border_bottom=self.gc.border_bottom, ref_w=gate.ref_w,
            top_slack=t_s, content_x=self.gc.content_x,
            ink_threshold=INK_THRESHOLD, min_ink_ratio=MIN_INK_RATIO,
            raise_tol=RAISE_TOL, detect_jiazhu=DETECT_JIAZHU and not self.nojz[0], seam_band=SEAM_BAND if final else 0,
            resolved_cuts=self.col_resolved or None, cut_judge=judge if final else None,
            pinned_cuts={s_: y_ for (pg_, c_, s_), y_ in book_pins.items()
                         if pg_ == page and c_ == self.gc.col} or None,
            forced_solo=book_solo.get((page, self.gc.col)),
            forced_jiazhu=f_jz,
            forced_main=f_main,
            detect_bottom_bar=DETECT_BOTTOM_BAR,
            grid_bounds=bounds if bounds is not None else grids[self.gc.col].bounds(n_body, n_r) if grid else None, **l_kw,
            **({"jiazhu_rows": True} if final else {}),
            **({"free_split": free_split} if free_split is not None and final else {}),
            **({"row_split": row_split} if row_split is not None and final else {}),
            **({"dense_rows": _dense_rows} if _dense_rows is not None and final else {}),
            **({"jiazhu_single_head": True} if p.jiazhu_single_head and _legacy_qtw else {}),
            **({"jiazhu_half_a": True} if p.jiazhu_half_a and _legacy_qtw else {}),
            **hook_kw,
            **({"snap_cut": p.snap_cut} if p.snap_cut and final else {}),
            **({"head_frag_fold": p.head_frag_fold} if p.head_frag_fold and final else {}),
            **({"cut_gap_guard": p.cut_gap_guard} if p.cut_gap_guard and final else {}),
            **({"cut_free_seam": p.cut_free_seam} if p.cut_free_seam and final else {}),
            **{k_: getattr(p, k_) for k_ in ("cut_gap_keep_glyph", "cut_white_row", "cut_glyph_line", "adopt_rel", "cut_blob_settle")
               if getattr(p, k_) and final},
            **({"straight_seam_ink": True} if _straight_seam_ink and final else {}),
            **({"jiazhu_span_t": p.jiazhu_span_t} if p.jiazhu_span_t != 0.75 else {}),
            **({"jiazhu_edge_trim": p.jiazhu_edge_trim} if p.jiazhu_edge_trim else {}),
            **({"jiazhu_pair_check": True} if jiazhu_pair_check else {}),
            **({"jiazhu_pair_wide_aspect": p.jiazhu_pair_wide_aspect} if p.jiazhu_pair_wide_aspect and jiazhu_pair_check else {}),
            **({"jiazhu_wide_guard": True} if p.jiazhu_pair_wide_aspect and jiazhu_pair_check else {}),
            **({"jiazhu_net": p.jiazhu_net} if p.jiazhu_net else {}),
            **({"nested_pair_gate": p.nested_pair_gate} if p.nested_pair_gate and p.jiazhu_net else {}),
            **({"nested_note": True} if p.nested_note_split and p.jiazhu_net else {}),
            **({"forced_jz_net_veto": True} if _forced_jz_net_veto else {}),
            **({"jiazhu_seam_snap": _jiazhu_seam_snap} if _jiazhu_seam_snap else {}),
            **({"jiazhu_forced_settle": True} if p.jiazhu_forced_settle and "jiazhu_forced_settle" in pg._sig else {}),
            **({"jiazhu_seam_prior": p.jiazhu_seam_median} if p.jiazhu_seam_median else {}),
            **({"jiazhu_cut_w": p.jiazhu_cut_cost} if "jiazhu_cut_w" in inspect.signature(segment_column).parameters else {}),
            **({"trim_tail": bool(final)} if "trim_tail" in inspect.signature(segment_column).parameters else {}),
            **({"lam": lam} if lam is not None else
               {"lam": NONUNIFORM_LAM} if (self.slot_override is not None and not self.slot_override.uniform)
               or (self.auto_slots is not None and self.auto_slots.get("uniform") is False) else {}))
        if res is not None and not final:
            res._explore = (n_body, alt, grid, bounds)     # 试切的参数，_finalize 照着重切
        return res

    def _junk(self, res, *args) -> int:
        res._junk = args                                    # 列端记空的参数，重切后照样补
        return _blank_frame_junk(self.img, res.cells, *args)

    def _finalize(self, res):
        """试切结果 → 按同样参数带折线与判官重切（再补列端记空）；不是试切出来的原样返回。"""
        pg = self.pg
        gate, p = pg.gate, pg.p
        a = getattr(res, "_explore", None)
        if a is None:
            return res
        n_body, alt, grid, bounds = a
        if p.boundary_net and self.lay_cuts is None and not self.human_col:
            # 字间界线判官：只重排正文字｜正文字的内部线，格数不变（见参数说明）
            rb_ = _bnet.refine_bounds(p.boundary_net, self.img, res.content_x or self.gc.content_x, res.cells, gate.period,
                                      p.boundary_net_p, swap=p.boundary_net_swap, mixed=True)
            if rb_ is not None:
                moves, log_ = rb_
                body_ = sorted((c for c in res.cells if c.kind != "blank"), key=lambda c: c.y0)
                ob_ = list(res.boundaries)
                nb = list(ob_)
                for j_, y_ in moves:
                    # 按改之前的线找下标（换格会让新线落在旁边那条旧线上，不能就着改过的表找）
                    old_ = body_[j_].y1
                    k_ = min(range(len(ob_)), key=lambda k: abs(ob_[k] - old_))
                    nb[k_] = y_
                if _bnet_bounds_fit(nb, n_body, alt[0] if alt is not None else self.n_raised_col):
                    bounds, grid = nb, False
                    self.bnet_flags.append("boundary_net：" + "；".join(f"{o}→{n_}（{po}→{pn}）" for _, o, n_, po, pn in log_))
        out_ = self._try(n_body, alt, grid=grid, bounds=bounds, final=True)
        j = getattr(res, "_junk", None)
        if j is not None:
            _blank_frame_junk(self.img, out_.cells, *j)
        return out_

    def _first_grid(self) -> None:
        """第一套格网：人定格线照线切，否则弹性 DP；逐列字数表、无表抬头列在这里自检。"""
        pg = self.pg
        _seal_impl, gate, p, page_w, seals = pg._seal_impl, pg.gate, pg.p, pg.page_w, pg.seals
        wins = pg.wins
        # 人定格线：照线切，不跑 DP、不比候选格网（下面整段候选挑选跳过）
        self.r = self._try(self.n_body_col) if self.lay_cuts is None else self._try(self.n_body_col, bounds=self.lay_cuts)
        self.prior_flags: list[str] = []
        if self.auto_slots is not None and self.r is None and self.lay_cuts is None:
            # 表的格数 DP 切不出来（格数与列高配不上）：退回册的格数，不让表把一列切丢
            self.prior_flags.append(f"{COL_SLOTS_UNFIT_FLAG}（表 {self.n_body_col} 格）")
            self.r, self.n_body_col, self.auto_slots = self._try(self.n_body_plain), self.n_body_plain, None
            self.base = dict(self.base, n_body_slots=self.n_body_col)
        if self.auto_slots is not None:
            # 图像复核：表只是提议。表说比册多一格（有一格并了两字）时，按册的格数切出来，表点名的那格（`at`）或上下邻格
            # 的墨高应当明显高过本列一般的字（两个字叠在一格里）；都不高，多半是列末并排的两个小字（小注「千金」之类，
            # 参校本数成两个字，横着切不开）——不套，照册的格数切，打旗留痕
            r_plain = (self._try(self.n_body_plain) if self.lay_cuts is None and self.r is not None and self.n_body_col > self.n_body_plain
                       and isinstance(self.auto_slots.get("at"), int) else None)
            tall = (_stacked_cell(self.img, r_plain.cells, self.auto_slots["at"], self.gc.content_x, INK_THRESHOLD)
                    if r_plain is not None else None)
            r_split = None
            if r_plain is not None and tall is not None and not _cut_lands_in(self.r.cells, tall):
                # 第二道：按表切出来，多的那一刀要真切在叠字格里。弹性 DP 只管总格数，可能把刀下在别的字上
                # （脉经 2 册 73:10：「一止」仍并着，「手」被劈开）。这时不重排整列：留着册格数切出的格线，
                # 只在叠字格两字之间的缝上补一刀；找不到缝才不套
                vy = _stack_valley(self.img, tall, self.gc.content_x, INK_THRESHOLD)
                if vy is not None:
                    cuts = sorted([float(b) for b in r_plain.boundaries] + [vy])
                    r_split = self._try(self.n_body_col, bounds=cuts) if len(cuts) == len(self.r.boundaries) else None
            if r_split is not None and _cut_lands_in(r_split.cells, tall):
                self.r, self.lay_cuts = r_split, cuts
                self.prior_flags.append(f"{COL_SLOTS_SPLIT_FLAG}（{self.n_body_col} 格）")
            elif r_plain is not None and (tall is None or not _cut_lands_in(self.r.cells, tall)):
                self.prior_flags.append(f"{COL_SLOTS_REJECT_FLAG if tall is None else COL_SLOTS_MISS_FLAG}（表 {self.n_body_col} 格）")
                self.r, self.n_body_col, self.auto_slots = r_plain, self.n_body_plain, None
                self.base = dict(self.base, n_body_slots=self.n_body_col)
            else:
                self.prior_flags.append(f"{COL_SLOTS_FLAG}（{self.n_body_col} 格）")
        if self.lay is not None and self.lay.get("cuts") is not None:
            self.prior_flags.append(("layout_cuts：格线按表" + (f"（页坐标锚换算，格线最多动 {self.lay_cuts_dy:g}px）" if self.lay_cuts_dy else ""))
                               if self.lay_cuts is not None
                               else "layout_cuts_stale：表的格线与列图高或格号对不上，没套")
        if self.lay_cuts is not None and self.r is not None:
            # 列端记空照旧（表空格里的框线、碎墨、透背墨）：同下面候选格网的 `_junk`
            wrec_c = wins.column(self.gc.col)
            mapper_c = None if wrec_c is None else ColumnMapper.of(page_w, wrec_c)
            nj = self._junk(self.r, self.occ, self.gc.content_x, INK_THRESHOLD, gate.period,
                       _in_seal(seals, mapper_c, self.img, INK_THRESHOLD, stain_ink=not self.occ), _seal_impl.GAP_SLOTS_EMPTY)
            if nj:
                self.prior_flags.append(f"layout_frame_junk：列端 {nj} 格的墨不像字（框线／碎墨／越界墨／印框），记空")
        # 逐列格位先验命中的列，候选格网按图挑：
        #   表格网（抬头级数、格的有无都按表）；
        #   闸抬头格网（表与闸的抬头级数不一致时：抬头听闸，表只管格的有无）；
        #   上面每一种抬头级数各再出一张等距格网（impl/keben/row_grid：格号按整列等距排，格线就近落缝，不跑 DP）；
        #   无先验格网（以上都劈了字、且不看表切出的字比表少时才用：表的字图上装不下，比如整理本分行和刻本不同）；
        #   挤格补线格网（选中的格网有一格挤着两个字时：在字缝补一条格线、按打分去掉一条，见 _merged_cuts）。
        # 每张格网先把列端表空格里不像字的墨记空（_blank_frame_junk），再打分：坏格数 = 劈开的字 + 违表的格，取最少；
        # 一样多时宁可违表也不劈字，再比格高不匀（_uneven：殿本格高均匀，缩框前「一」「二」也占满一格），再比穿字格线，
        # 再打平按上面的顺序（DP 格网在等距格网前）。
        # - 闸抬头：表管「有没有抬头字」，图上有几个物理格位要看列图。殿本 vol04 产物包：①表说抬头、列图却从
        #   版框顶起截（p84 c5、p65 c8「御」「欽」没截到）；②表说不抬头、闸给了余量的低起列（p127 c1–2）。
        #   但闸多给的那格在书名列上会把首字吸进 -1，一律听闸也不行（vol04 新坏 10 列），所以按图二选一。
        # - 违表格数算进坏格数、排在穿字格线前：掩码是软约束，「二」这类上下两横中间有空的字，格线落在两横之间不穿墨，
        #   只比穿字会选中违表劈「二」的那种（vol06 p94 c6，「二」上横被单切一格后丢掉）。
        # - 等距格网（1.24，用户 2026-10-21：殿本正文每列严格 21 格、格高相近，空白也占格）：DP 在列端印章、墨损、
        #   版框残墨处会把格挤歪，首字前多出一格、整列格号错位（vol04 p6 c2、p8 c2/c4/c8，vol06 p33 c4）。
        #   等距格网不看这些墨排格号，只在它坏格更少时才选上；格线落缝后穿字格线反比 DP 少。
        # - 先记空再打分：印章、墨污占着表空格时，DP 格网和等距格网都「违表」，比不出谁对；记空之后只剩真差别。
        # - 无先验：表说 6 字、图上只有 5 字的短列（vol07 p44 c8「臨御六十一年」，「臨」不在这一列），
        #   硬按表切只能劈字（坏格 1／1），无先验少一字（坏格 1／0）→ 取无先验。这时这一列当作没有表（不记空框线、
        #   不标 layout_char）。不看表切出的字不比表少时不换：那是图上多了东西（版框线、斑驳底纸），不是表多了字
        #   （vol04 p6 c9 版框线进了列图、vol09 p164 c1 卷端页，换了反而整列格号错位或多切碎格）。
        # - 大印下的列（1.34，印章系统化第 3 期）：卷首叶、卷端页的大印压着的列（列首格一半以上在 `seals` 的大印框里，
        #   `_under_stain`），印泥斑点连着字，劈字、穿字都量不准——闸会把列首斑点当抬头字（vol04 p3 c2/c3、vol05 p3 c3、
        #   vol10 p88 c1，表 0 格、闸 1 格），DP 会为躲斑点把格挤歪（vol07 p2 c1「定四」并一格、vol09 p70 c1）。格号集合照样
        #   对得上，只有 structcmp 的对位口径看得见。殿本格网严格，这些列直接取表的等距格网（抬头听表，格线就近落缝），不打分。
        # 列端记空（_blank_frame_junk）：表说该空、在表的首字之前或末字之后（整列空的列就是整列）的字格，墨不像字就
        # 记空：只有框线那种满宽横墨或碎点，或者墨越过界行（印章、墨污）。掩码故意不罚满宽密行（不然 DP 为躲框线
        # 去并上面的字，见 row_boundaries.SLOT_MASK_ROWS），所以版框横线落进列端那一格时会被切成「字」（殿本 vol04
        # p6 c2、p8 c2，vol05 p147 c1）。列中段的碎墨（卷端页、整页破损页上印断的字，vol09 p164「經部十七」）不碰——
        # 人审率分析的教训：破损页的空位不能批量判非字。1.21 实测改空 647 格（逐格看图都是框线、竖线、碎点）；
        # 1.23 从物理首／末格放宽到表空格这一段；1.24 加越界墨（列首大印 vol09 p68/p70/p164、vol10 p175，
        # 卷末印章 vol09 p162）与整列空的列。
        if (p.no_table_raise_guard and self.lay is None and self.r is not None and self.lay_cuts is None and self.n_raised_col > p.n_raised
                and self.hr_verdict is None and self.slot_override is None and self.auto_slots is None and not self.human_col):
            r0 = self._try(self.n_body_col, (p.n_raised, self.top_slack, self.lay_kw, self.forced_jz, self.forced_main))
            if r0 is not None:
                def _bad(rr_):
                    """（矮碎格数, 劈字数）——抬头版比不抬头版多才算抬头版坏。"""
                    return (sum(1 for c_ in rr_.cells if c_.kind == "char" and not c_.sub
                                and (c_.y1 - c_.y0) < RAISE_GUARD_FRAG * gate.period),
                            _split_chars(self.img, rr_.cells, gate.period, INK_THRESHOLD))
                b1, b0 = _bad(self.r), _bad(r0)
                # 不抬头版不能把首字丢到格外：第一格上方没有成片的墨（真抬头列，DP 不抬头只能丢首字）
                y_first = max(0, int(min(c_.y0 for c_ in r0.cells)))
                _g = self.img if self.img.ndim == 2 else self.img.mean(axis=2)
                ink_above = int((_g[:y_first, int(_g.shape[1] * 0.1):int(_g.shape[1] * 0.9)] < INK_THRESHOLD).any(axis=1).sum())
                def _cink(rr_):
                    cs_ = sorted(rr_.cells, key=lambda c_: c_.y0)
                    x0_, x1_ = int(self.gc.content_x[0]), max(int(self.gc.content_x[0]) + 1, int(self.gc.content_x[1]))
                    return sum(float((_g[max(0, min(_g.shape[0] - 1, int(round(c_.y0)))), x0_:x1_] < INK_THRESHOLD).mean())
                               for c_ in cs_[1:])
                better = (b0[0] < b1[0] or b0[1] < b1[1]) and b0[0] <= b1[0] and b0[1] <= b1[1]
                tie_cleaner = (b0 == b1 and not self.gc.raised and float(self.gc.border_top or 0.0) <= 1.0
                               and _cink(r0) <= _cink(self.r) - 0.08)
                if ((better or tie_cleaner)
                        and len(_merged_cuts(self.img, r0.cells, gate.period, INK_THRESHOLD)) <= len(
                            _merged_cuts(self.img, self.r.cells, gate.period, INK_THRESHOLD))
                        and ink_above <= RAISE_GUARD_ABOVE * gate.period):
                    self.prior_flags.append(f"no_table_raise_off：无表列闸给抬头 {self.n_raised_col} 格，抬头版（矮碎格,劈字）{b1}、不抬头版 {b0}，取不抬头版")
                    self.r, self.n_raised_col = r0, p.n_raised
                    self.base = dict(self.base, n_raised=self.n_raised_col)

    def _propose(self) -> None:
        """出候选格网：原表、按闸抬头、按抬头框重编、表挪一格、等距格网、书名列等分。"""
        pg = self.pg
        gate, grids, p, wins = pg.gate, pg.grids, pg.p, pg.wins
        lay_rr = None    # `layout_raise_box` 那张候选用的重编表
        def _lay_of(why: str, _base=self.lay):
            """候选格网配的表：重编过抬头的候选（及它挪一格、等距格网的派生）配重编表，其余配原表。"""
            return lay_rr if lay_rr is not None and "layout_reraise_box" in why else _base
        self._lay_of = _lay_of
        self.cands = [(self.r, self.n_raised_col, self.top_slack, self.occ, "")]
        if self.lay_alt is not None:
            n_r2, t_s2, occ2 = self.lay_alt
            r2 = self._try(self.n_body_col, (n_r2, t_s2) + self._lkw(self.lay, occ2, self.n_body_col, n_r2))
            # 抬头格是空的（表首字本来就低一格，闸版只在上头多留一格空白）照旧参选
            if r2 is not None and not (self.fake_raise and any(c_.slot < 0 and c_.kind != "blank" for c_ in r2.cells)):
                self.cands.append((r2, n_r2, t_s2, occ2, f"layout_raise_gate：抬头按闸 {n_r2} 格（表 {int(self.lay.get('raised', 0))} 格）"))
        # 闸认出了抬头框、表记得更低：表的字整体挪到闸的级数再切一张（见 `layout_raise_box`）
        # 只认表的首字顶格（1 号格）的列：抬头列的首字一定在抬头格上，表首字前还空着格的是低起列，重编只会把空格挪进抬头位
        # （vol82 p217 c5–c7：上版框认错、本页框判反了，表首字在 3 号格）
        if (self.hr_verdict is None and self.gate_raised > int(self.lay.get("raised", 0))
                and min(self.lay.get("slots") or [0]) == 1 and _raise_box_real(wins, self.gc.col, gate.period)):
            lay_rr = _reraise(self.lay, self.gate_raised)
            occ_rr = set(lay_rr["slots"])
            r_rr = self._try(self.n_body_col, (self.gate_raised, self.gc.top_slack) + self._lkw(lay_rr, occ_rr, self.n_body_col, self.gate_raised))
            if r_rr is not None:
                self.cands.append((r_rr, self.gate_raised, self.gc.top_slack, occ_rr,
                              f"layout_reraise_box：表按闸抬头框重编到 {self.gate_raised} 格（表 {int(self.lay.get('raised', 0))} 格）"))
        # 表整列挪一格（表的字按先后不动、格号整体 ±1）：整理本的起格偶有差一格的（vol68 p31 c7–c9「右釋家類」
        # 首字在 2 号格、表记 3 号起；vol45 p17 c2、p24 c4 列末多一个空字格），格线不变、只是列端一头多一字一头少一字。照样打分，
        # 违表格数严格更少才选上（同分按原表）。
        for c_ in list(self.cands):
            for d_ in (-1, 1):
                occ_s = _shift_occ(c_[3], d_, self.n_body_col)
                if occ_s is None:
                    continue
                lay_s = _shift_lay(self._lay_of(c_[4]), d_)
                rs_ = self._try(self.n_body_col, (c_[1], c_[2]) + self._lkw(lay_s, occ_s, self.n_body_col, c_[1]))
                if rs_ is not None:
                    self.cands.append((rs_, c_[1], c_[2], occ_s, f"layout_shift{d_:+d}" + (f"（{c_[4]}）" if c_[4] else "")))
        if self.gc.col in grids:
            for c_ in list(self.cands):
                # 挪一格的候选要配挪过的表（夹注、半格按表的格号认，1.45 前等距格网配的是没挪的表）
                lay_g = _shift_lay(self._lay_of(c_[4]), int(c_[4][12:14])) if c_[4].startswith("layout_shift") else self._lay_of(c_[4])
                rg = self._try(self.n_body_col, (c_[1], c_[2]) + self._lkw(lay_g, c_[3], self.n_body_col, c_[1]), grid=True)
                if rg is not None:
                    self.cands.append((rg, c_[1], c_[2], c_[3], "uniform_grid" + (f"（{c_[4]}）" if c_[4] else "")))
        if p.layout_title_fit:
            for c_ in list(self.cands):
                if c_[4] and not c_[4].startswith("layout_shift"):
                    continue
                lay_t = _shift_lay(self._lay_of(c_[4]), int(c_[4][12:14])) if c_[4].startswith("layout_shift") else self._lay_of(c_[4])
                tb = _title_fit_bounds(self.img, lay_t, c_[3], self.n_body_col, c_[1], self.gc.content_x, self.gc.border_top,
                                       self.gc.border_bottom, gate.period, INK_THRESHOLD)
                if tb is None:
                    continue
                rt = self._try(self.n_body_col, (c_[1], c_[2]) + self._lkw(lay_t, c_[3], self.n_body_col, c_[1]), bounds=tb)
                if rt is not None:
                    self.cands.append((rt, c_[1], c_[2], c_[3], "layout_title_fit" + (f"（{c_[4]}）" if c_[4] else "")))

    def _score(self, c):
        pg = self.pg
        gate = pg.gate
        k_split = _split_chars(self.img, c[0].cells, gate.period, INK_THRESHOLD)
        k_miss = _mask_misses(c[0].cells, c[3])
        return (k_split + k_miss, k_split, _uneven(c[0].cells, gate.period),
                _cut_rows(self.img, c[0].cells, INK_THRESHOLD))

    def _weigh(self) -> None:
        """给每个候选把列端杂墨记空、打分（坏格、劈字、格高不匀、穿字）。"""
        pg = self.pg
        _seal_impl, gate, page_w, seals, wins = pg._seal_impl, pg.gate, pg.page_w, pg.seals, pg.wins
        wrec = wins.column(self.gc.col)
        mapper = None if wrec is None else ColumnMapper.of(page_w, wrec)
        self.in_seal = _in_seal(seals, mapper, self.img, INK_THRESHOLD)
        self.in_seal_j = _in_seal(seals, mapper, self.img, INK_THRESHOLD, stain_ink=True)   # 表说整列空的列另认印边墨
        self.junk = [self._junk(c[0], c[3], self.gc.content_x, INK_THRESHOLD, gate.period, self.in_seal if c[3] else self.in_seal_j,
                      _seal_impl.GAP_SLOTS_EMPTY)
                for c in self.cands]
        self.scores = [self._score(c) for c in self.cands]
        # 大印压着列首：格网直接取表的等距格网，不比坏格（见上「大印下的列」）
        # 剔过印泥（书级 `seal_ink.inkcut`）：印泥已从列图里抹掉，照常按打分挑格网（不再硬取等距格网）；但带小注的列不认「表挪一格」——
        # 抹过的印下空白让挪一格的格网少劈一个字就胜出，大字整列错一格、印上多出空格（01:54 c3）
        if self.inkcut and self.lay.get("notes"):
            big = (1 << 30,) * 4
            self.scores = [big if "layout_shift" in c[4] else self.scores[i_] for i_, c in enumerate(self.cands)]
        self.stained = not self.inkcut and self.in_seal is not None and _under_stain(
            seals, mapper, self.gc.content_x or (0, self.img.shape[1]), self.gc.border_top, gate.period)
        self.sealed = self.stained                       # `stained` 后面会因「按印外的字挑」改回 False，裁判要的是有没有印

    def _pick_under_seal(self) -> None:
        """大印压着列首的列：取等距格网（印外劈字太多时 `self.best` 留 None，交给 `_pick`）。"""
        pg = self.pg
        gate = pg.gate
        self.best = next((i for i, c in enumerate(self.cands) if c[4] == "uniform_grid"), None) if self.stained else None
        if self.best is not None:
            # 大印下也认表挪一格的等距格网，但只比违表格数（劈字、穿字在印泥里量不准），严格更少才换
            sh = [i for i, c in enumerate(self.cands) if c[4].startswith("uniform_grid（layout_shift")]
            # 重编过抬头的等距格网（`layout_raise_box`）同分优先：抬头框是图上量出来的（`_raise_box_real`），表的起格是抄来的
            rr_u = [i for i, c in enumerate(self.cands) if c[4].startswith("uniform_grid（layout_reraise_box")]
            self.best = min([self.best] + sh + rr_u, key=lambda i: (self.scores[i][0] - self.scores[i][1], i not in rr_u, i))
            # 挤格列（字比 21 格多、字距不匀）在大印下也有：等距格网在印外劈了一串字时，不再硬取等距格网（vol48 p34 c2、
            # vol46 p106 c9）。印泥只让印框里的格量不准，所以只数印外的劈字：比按打分挑出的格网多 STAIN_GRID_MARGIN 条
            # 以上就按打分挑。卷首叶题列字都在印里，印外没字可劈，照旧取等距格网（vol28 p1 c1）。
            def _split_out(i):
                return _split_chars(self.img, [c for c in self.cands[i][0].cells if not self.in_seal(c)], gate.period, INK_THRESHOLD)
            plain_ = min((i for i, c in enumerate(self.cands) if "layout_shift" not in c[4]), key=lambda i: (self.scores[i], i))
            if _split_out(self.best) - _split_out(plain_) >= STAIN_GRID_MARGIN:
                self.best, self.stained = None, False

    def _pick(self) -> None:
        """按分挑：等距优先、重编过抬头的同分优先、挪一格要严格更好、无先验格网有容差。"""
        pg = self.pg
        gate, p = pg.gate, pg.p
        # 缺省只在现有候选个个都劈字时才请无先验格网出场；`layout_off_always`（书级）开时不看这一条——劈字只数像一个字的大连通体，
        # 多块拼成的字（碑、百、於）被按表多切一格也数不出来（全唐文开竖线跟踪后 039 31:9、055 49:1、067 64:6）
        if p.layout_off_always or min(s_[1] for s_ in self.scores) > 0:
            r3 = self._try(self.n_body_col, (self.gate_raised, self.gc.top_slack, {}, None, None))
            # 无先验格网格高不能比现有候选更不匀：少的那个字若是空白被压矮、两字并进一格挤出来的，不是表多了字
            if (r3 is not None and _n_chars(r3.cells) < len(self.occ)
                    and _uneven(r3.cells, gate.period) <= min(s_[2] for s_ in self.scores)):
                self.cands.append((r3, self.gate_raised, self.gc.top_slack, self.occ, "layout_off"))
                self.junk.append(0)
                self.scores.append(self._score(self.cands[-1]))
        # 表挪一格的候选只在坏格数严格更少时才选（格高不匀、穿字打平不算数：格线一样，只是列端的字／空换了位）
        key_ = lambda i: (self.scores[i], i)
        plain = [i for i, c in enumerate(self.cands) if "layout_shift" not in c[4]]
        shifted = [i for i, c in enumerate(self.cands) if "layout_shift" in c[4]]
        self.best = min(plain, key=key_)
        # 等距格网优先（用户 2026-11-01：殿本格高一致要强制）：别的格网坏格数严格更少才不用它。
        # 劈字、格高、穿字打平或更好都不算——DP 格网能为躲一个劈字把格线挪出半格、把两格空白切成三格。
        # 写本（`row_pitch: free`，史記文淵閣本）：字距随手写、大字小字高矮不一，等距格网不优先，只按打分跟别的格网比
        # （等距格线会切进高字的下半截、把它的笔画送给下一格）。
        # 表里单列可写 `"pitch": "free"`（2026-11-04 全唐文切分线）：卷首题下的帝名列（「中宗 二」「元宗 十」）
        # 字距比正文大、不落正文格网，等距格网把「宗」「二」切偏；这一列照写本那样只按打分挑，
        # 表的格有无、列端记空（印章、框线）照旧。表里没写这个键的列产物不变。
        ug = ([i for i in plain if self.cands[i][4].startswith("uniform_grid")]
              if p.row_pitch == "uniform" and self.lay.get("pitch") != "free" else [])
        if ug and self.scores[min(ug, key=key_)][0] <= self.scores[self.best][0]:
            self.best = min(ug, key=key_)
        # 重编过抬头的候选（`layout_raise_box`）四项打分打平（或更好）就取它：同分时原表在前、总被原表拿走，抬头字照旧落在
        # 列窗外（vol39 p158 c6「聖」、vol56 p146 c5「特」）。比全四项（不只比坏格），只在同一族格网里比（等距优先时只比等距的）。
        # 整页上版框认错的页（vol69 p42）闸会给每列报假抬头框，靠 Step1 的弱上框护栏先把框认对，不在这里兜。
        rr = [i for i in (ug or plain) if "layout_reraise_box" in self.cands[i][4]]
        if rr and "layout_reraise_box" not in self.cands[self.best][4] and self.scores[min(rr, key=key_)] <= self.scores[self.best]:
            self.best = min(rr, key=key_)
        # 挪一格也只在等距格网之间比（1.45）：DP 格网挪一格时能把列首两格空白压成一格、字整列提前一格，
        # 再把多出来的高摊给几个字（vol64 p211 c1 b80 c107 c114、vol43 p41 c9、vol71 p77 c1）——违表少了，格位全错。
        shifted_u = [i for i in shifted if self.cands[i][4].startswith(("uniform_grid", "layout_title_fit"))]
        if ug and self.best in ug and shifted_u:
            shifted = shifted_u
        if shifted and self.scores[min(shifted, key=key_)][0] < self.scores[self.best][0]:
            self.best = min(shifted, key=key_)
        # 无先验格网的违表容差（`layout_off_tol`，见参数说明）：违表多出几格以内、其余三项严格更好就取它
        if p.layout_off_tol and self.cands[self.best][4] != "layout_off":
            lo_ = [i for i, c in enumerate(self.cands) if c[4] == "layout_off"]
            if lo_ and self.scores[lo_[0]][0] <= self.scores[self.best][0] + p.layout_off_tol \
                    and self.scores[lo_[0]][1:] < self.scores[self.best][1:]:
                self.best = lo_[0]

    def _mend(self) -> None:
        """中选格网的两处补救：列端漏字接一格、两字挤一格补一条线。"""
        pg = self.pg
        _seal_impl, gate, grids, p = pg._seal_impl, pg.gate, pg.grids, pg.p
        # 等距格网列端漏字（`grid_end_regrow`）：见参数说明。多一格的格网沿原格距在漏字那端接一格，其余格线不动
        if p.grid_end_regrow and self.cands[self.best][4].startswith("uniform_grid") and self.gc.col in grids and not self.human_col:
            self.best, grown = _regrow_grid_end(
                self.cands, self.best, self.scores, self.junk, self.img, self.gc, grids[self.gc.col], self.n_body_col, gate, p, self.lay, self._lay_of, self._try, self._score, self._junk,
                self.in_seal if self.cands[self.best][3] else self.in_seal_j, _seal_impl, lkw=self._lkw)
            if grown:
                self.n_body_col = grown
                self.base = dict(self.base, n_body_slots=grown)
        # 挤格：选中的格网里有一格挤着两个字（殿本个别列字排得比整页格网密，如挖改处多刻一字）→ 在两字的缝里
        # 补一条格线、再去掉一条，格数不变；去哪条按 _score 挑，坏格、劈字不多才换
        for _ in range(MERGE_MAX_FIX):
            cuts = _merged_cuts(self.img, self.cands[self.best][0].cells, gate.period, INK_THRESHOLD)
            if not cuts or self.cands[self.best][4] == "layout_off":
                break
            rb, n_rb, t_sb, occ_b, why_b = self.cands[self.best]
            lines = sorted(rb.boundaries + cuts[:1])
            alt = (n_rb, t_sb) + self._lkw(self._lay_of(why_b), occ_b, self.n_body_col, n_rb)
            max_h_b = max((c_.y1 - c_.y0 for c_ in rb.cells if c_.kind != "blank"), default=0.0)
            trial = []
            for i in range(len(lines)):            # 去掉第 i 条；去端线 = 丢掉列端那一格
                if i in (0, len(lines) - 1) and _end_cell_inked(self.img, lines, i, INK_THRESHOLD):
                    continue                   # 端上那格有字（墨），不许当多余线丢掉（汉书 37:64:7「官」、52:88:3「責」被吞）
                ri = self._try(self.n_body_col, alt, bounds=lines[:i] + lines[i + 1:])
                if ri is None:
                    continue
                ji = self._junk(ri, occ_b, self.gc.content_x, INK_THRESHOLD, gate.period, self.in_seal if occ_b else self.in_seal_j,
                          _seal_impl.GAP_SLOTS_EMPTY)
                if len(_merged_cuts(self.img, ri.cells, gate.period, INK_THRESHOLD)) < len(cuts):
                    ci = (ri, n_rb, t_sb, occ_b, "layout_unmerge" + (f"（{why_b}）" if why_b else ""))
                    si = self._score(ci)
                    max_h_i = max((c_.y1 - c_.y0 for c_ in ri.cells if c_.kind != "blank"), default=0.0)
                    if not _unmerge_trial_ok(self.scores[self.best], si, max_h_b, max_h_i):
                        continue
                    trial.append((si, i, ci, ji))
            if not trial:
                break
            s_, _i, ci, ji = min(trial)
            self.cands.append(ci)
            self.junk.append(ji)
            self.scores.append(s_)
            self.best = len(self.cands) - 1

    def _veto_tall(self) -> None:
        """中选格网有过高或过矮的格时，改取无先验格网（不能更坏）。"""
        pg = self.pg
        gate = pg.gate
        # 高格硬否决（`TALL_CELL_VETO`，批 B 格高均匀）：中选格网里有正文大字格高过 veto×格距（表只写了 12 字而图上有 14 字，
        # 末格吞三字，汉书 13:33:2 第 12 格高 345＝2.8 格距），且无先验格网没有这样的高格 → 改取无先验格网
        if self.cands[self.best][4] != "layout_off":
            def _tall(cells_):
                return sum(1 for c_ in cells_ if c_.kind == "char" and not c_.sub and not c_.raised
                           and (c_.y1 - c_.y0) > TALL_CELL_VETO * gate.period)

            def _short(cells_):
                # 矮格（`SHORT_CELL_VETO`）：列首尾格不算（扁字、列端被版框截短）
                ch_ = [c_ for c_ in cells_ if c_.kind == "char" and not c_.sub and not c_.raised]
                return sum(1 for c_ in ch_[1:-1] if (c_.y1 - c_.y0) < SHORT_CELL_VETO * gate.period)
            bad_ = lambda cells_: (_tall(cells_), _short(cells_))
            if any(bad_(self.cands[self.best][0].cells)):
                lo_ = [i for i, c in enumerate(self.cands) if c[4] == "layout_off"]
                if lo_:
                    i_off = lo_[0]
                else:
                    r4 = self._try(self.n_body_col, (self.gate_raised, self.gc.top_slack, {}, None, None))
                    i_off = None
                    if r4 is not None:
                        self.cands.append((r4, self.gate_raised, self.gc.top_slack, self.occ, "layout_off"))
                        self.junk.append(0)
                        self.scores.append(self._score(self.cands[-1]))
                        i_off = len(self.cands) - 1
                # 无先验格网不能更坏：中选格网最高格不到 2 格距（疑似只是末格多吞了下版框黑条、不是吞了整字，
                # 三国志 11:46:7 末格 1.56 格距，无先验格网却多切出 2 格劈字、3 处穿字；GUJI-792 批 D 轮检）时，
                # 劈字＋坏格、穿字不多于中选格网才换；≥2 格距（汉书13:33:2 末格 2.8）照旧直接换
                tall_max_ = max([(c_.y1 - c_.y0) / gate.period for c_ in self.cands[self.best][0].cells
                                 if c_.kind == "char" and not c_.sub and not c_.raised] or [0.0])
                if i_off is not None and sum(bad_(self.cands[i_off][0].cells)) < sum(bad_(self.cands[self.best][0].cells)) \
                        and not _tall(self.cands[i_off][0].cells) \
                        and (tall_max_ >= 2.0 or (self.scores[i_off][0] <= self.scores[self.best][0]
                                                  and self.scores[i_off][3] <= self.scores[self.best][3])):
                    self.best = i_off

    def _more_grids(self) -> list[tuple]:
        """统一裁判另要的候选：不用整理本的两种、按闸抬头、少一格、多一格 → [(结果, 抬头级数, 顶部余量, 有字格位, 来历, 格数)]。"""
        pg = self.pg
        n, gc, occ = self.n_body_col, self.gc, self.cands[0][3]
        have = {c[4] for c in self.cands}
        out = []
        if "layout_off" not in have:
            out.append((self._try(n, (self.gate_raised, gc.top_slack, {}, None, None)), self.gate_raised, gc.top_slack, occ, "layout_off", n))
        if self.gate_raised:
            out.append((self._try(n, (0, gc.top_slack, {}, None, None)), 0, gc.top_slack, occ, "layout_off（不抬头）", n))
        if self.n_raised_col == 0 and n > 2 and max(occ, default=0) <= n:
            occ_f = {s for s in occ if s < n}
            if len(occ) - len(occ_f) <= 1:
                out.append((self._try(n - 1, (0, self.top_slack) + self._lkw(self.lay, occ_f, n - 1, 0)), 0, self.top_slack, occ_f, "minus_one", n - 1))
            occ_m = {s - 1 for s in occ if s > 1}             # 同样少一格，少的是前面的：后面的字、夹注都往上挪一格
            if self.lay.get("notes") and min(occ, default=0) == 1:
                out.append((self._try(n - 1, (0, self.top_slack) + self._lkw(_shift_lay(self.lay, -1), occ_m, n - 1, 0)), 0, self.top_slack, occ_m, "minus_one（表前移）", n - 1))
        if n < (pg.n_body or 0) + 1:
            out.append((self._try(n + 1, (0, gc.top_slack, {}, None, None)), 0, gc.top_slack, occ, "layout_off（多一格）", n + 1))
        out = [c for c in out if c[0] is not None]
        for c in out:                                       # 列端的框线、碎墨记空，同现有候选（见 `_weigh`）
            self._junk(c[0], c[3], gc.content_x, INK_THRESHOLD, pg.gate.period, self.in_seal if c[3] else self.in_seal_j, pg._seal_impl.GAP_SLOTS_EMPTY)
        return out

    def _arbitrate(self) -> None:
        """统一裁判（`seg/arbiter`）：现有候选加 `_more_grids`，一个代价挑。先精修再打分：粗分最好的几套带折线与判官重切后再比。

        `arbiter` 关着只记影子（`pg.trace`），不动任何会进产物的东西。大印压着列首的列去了印泥再量（不然印泥会当成墨）。"""
        pg = self.pg
        legacy = self.best
        base_occ = self.cands[0][3]
        notes = len({*self.lay.get("notes", ()), *self.lay.get("half", ())} & base_occ) if self.lay else None
        pool = [(*c[:5], self.n_body_col) for c in self.cands] + self._more_grids()
        look = _despeckle(self.img, _arb.STAIN_K, INK_THRESHOLD) if self.sealed else self.img      # 大印下的列先去印泥再打分
        ink = _arb.Ink(look, pg.gate.period, INK_THRESHOLD,
                       judge=lambda ys: _bnet.score(_arb.JUDGE_NET, look, ys, pg.gate.period))
        kept = list(self.bnet_flags)
        rough: list[float] = []
        done, fine, seen = {}, {}, set()

        def refine(i: int) -> bool:
            key = tuple((c_.slot, c_.kind, c_.sub, round(c_.y0), round(c_.y1)) for c_ in pool[i][0].cells)
            if key in seen:
                return False
            seen.add(key)
            done[i] = self._finalize(pool[i][0])
            fine[i] = _arb.cost(ink, done[i].cells, base_occ, notes)
            return True

        def add(c: tuple) -> int:
            pool.append(c)
            rough.append(_arb.cost(ink, c[0].cells, base_occ, notes)[0])
            return len(pool) - 1
        rough[:] = [_arb.cost(ink, c[0].cells, base_occ, notes)[0] for c in pool]
        refine(legacy)                                   # 现行选的先精修；它已经够好就不比了（精修要跑字主网，贵）
        if fine[legacy][0] > _arb.GOOD_ENOUGH:
            heat = {}
            for i, c in enumerate(list(pool)):           # 每套再让判官整列重排一遍线（`seg/judge_grid`）；同一套的排前排后只进一个，决赛才有不同的切法
                new = self._relined(ink, c)
                j = None if new is None else add(new)
                heat[i if j is None or rough[i] <= rough[j] else j] = True
            for i in sorted(heat, key=lambda i: (rough[i], i)):
                if len(done) > _arb.FINALISTS or min(v[0] for v in fine.values()) <= _arb.GOOD_ENOUGH:
                    break
                refine(i)
            top = min(fine, key=lambda i: (fine[i][0], i))
            if top != legacy and fine[top][0] > _arb.GOOD_ENOUGH:       # 各有好坏的按段拼，拼出来的照样精修、照样比
                mix = self._stitched(ink, pool[legacy], done[legacy], pool[top], done[top], base_occ, notes)
                if mix is not None:
                    refine(add(mix))
        self.bnet_flags[:] = kept
        pick = min(fine, key=lambda i: (fine[i][0], i))
        if fine[legacy][0] - fine[pick][0] < _arb.MARGIN:
            pick = legacy
        if pg.trace is not None:
            pg.trace.append({"col": self.gc.col, "rev": _arb.ARBITER_REV, "legacy": legacy, "pick": pick, "stained": bool(self.stained),
                             "occ": sorted(base_occ), "period": pg.gate.period,
                             "cands": [{"why": c[4], "n": c[5], "raised": c[1], "rough": rough[i], "score": list(self.scores[i]) if i < len(self.scores) else None,
                                        **({"cost": fine[i][0], "parts": {k: v for k, v in fine[i][1].items() if v},
                                            "cells": [[c_.slot, c_.kind, c_.y0, c_.y1, c_.sub] for c_ in done[i].cells]} if i in fine else {})}
                                       for i, c in enumerate(pool)]})
        if not pg.p.arbiter or pick == legacy:
            return
        res, n_r, t_s, occ, why, n = pool[pick]
        if pick >= len(self.cands):
            self.cands.append((res, n_r, t_s, occ, "layout_off" if why.startswith("layout_off") else why))
            self.junk.append(0)
            self.scores.append(self._score(self.cands[-1]))
            pick = len(self.cands) - 1
        self.best = pick
        if n != self.n_body_col:
            self.n_body_col = n
            self.base = dict(self.base, n_body_slots=n)
        self.prior_flags.append(f"{_arb.FLAG}：{pool[legacy][4] or '原表'} {fine[legacy][0]} → {why or '原表'} {min(v[0] for v in fine.values())}")

    def _stitched(self, ink, a: tuple, fa, b: tuple, fb, occ: set, notes: int | None) -> tuple | None:
        """候选 `a`、`b`（精修后 `fa`、`fb`）按段拼成一套新候选；格数或抬头不同、没得拼、切不出来都返回 None。"""
        ex = getattr(a[0], "_explore", None)
        if ex is None or a[5] != b[5] or a[1] != b[1]:
            return None
        lines = _arb.stitch(ink, (fa.boundaries, fa.cells), (fb.boundaries, fb.cells), occ, notes)
        res = self._try(ex[0], ex[1], bounds=lines) if lines is not None else None
        if res is None:
            return None
        j = getattr(a[0], "_junk", None)
        if j is not None:
            self._junk(res, *j)
        return (res, *a[1:4], f"{a[4]}＋分段", a[5])

    def _relined(self, ink, c: tuple) -> tuple | None:
        """候选 `c` 格数不变、整列重排格线，成一套新候选；没得挪、切不出来返回 None。"""
        src = getattr(c[0], "_explore", None)
        if src is None:
            return None
        lines = _jgrid.propose(ink, list(c[0].boundaries), c[0].cells, ink.judge)
        res = self._try(*src[:2], bounds=lines) if lines is not None else None
        if res is None:
            return None
        j = getattr(c[0], "_junk", None)
        if j is not None:
            self._junk(res, *j)
        return (res, *c[1:4], f"{c[4]}＋判官排线", c[5])

    def _adopt(self) -> None:
        """采用中选的候选，记旗。"""
        if self.best:
            self.r, self.n_raised_col, self.top_slack, self.occ, why = self.cands[self.best]
            self.base = dict(self.base, n_raised=self.n_raised_col, top_slack=self.top_slack)
            self.prior_flags.append(f"{why}{'（大印下）' if self.stained else ''}：坏格／劈字／格高不匀／穿字 "
                               + "→".join("/".join(map(str, self.scores[i])) for i in (0, self.best)))
            if why == "layout_off":
                self.lay = None
            elif "layout_reraise_box" in why:
                self.lay = self._lay_of(why)
        if self.junk[self.best]:
            self.prior_flags.append(f"layout_frame_junk：列端 {self.junk[self.best]} 格的墨不像字（框线／碎墨／越界墨／印框），记空")

    def _fallback(self) -> bool:
        """一套格网都没有：空栏列按等距出空格，短列按墨迹分格；仍没有就记无解并返回 False。"""
        pg = self.pg
        RB, gate, out, p = pg.RB, pg.gate, pg.out, pg.p
        if self.r is None and p.blank_column_grid and _blank_column(self.img, self.gc, gate.ref_w, INK_THRESHOLD, skip_bars=False):
            self.r = _blank_grid(RB, self.gc, self.n_body_col, self.img.shape[1])
            self.prior_flags = list(self.prior_flags) + [BLANK_COLUMN_FLAG]
            self.base = dict(self.base, n_raised=0)
            self.n_raised_col = 0
        if self.r is None:
            self.r = _ink_run_grid(RB, self.img, self.gc, gate.period, INK_THRESHOLD)
            if self.r is not None:
                self.prior_flags = list(self.prior_flags) + [
                    f"dp_fail_ink_cut：弹性 DP 无解（短列），按墨迹分 {len(self.r.cells)} 格，需人核（不要直接放行）"]
        if self.r is None:
            out.append(ColumnCells(ok=False, error="弹性 DP 无解", **self.base))
            return False
        return True

    def _varpitch(self) -> None:
        """变格距候选（`col_varpitch`，缺省关）。"""
        pg = self.pg
        gate, p = pg.gate, pg.p
        if (p.col_varpitch and self.lay_cuts is None and not self.human_col and self.auto_slots is None
                and getattr(self.r, "_explore", None) is not None):
            from ..seg import varpitch as _vp
            if _vp.is_eligible_column(self.r.cells, self.prior_flags):
                _occ_vp = self.occ if self.lay is not None else {c_.slot for c_ in self.r.cells if c_.kind != "blank"}

                def _vp_score(cells_):
                    _ks = _split_chars(self.img, cells_, gate.period, INK_THRESHOLD)
                    _km = _mask_misses(cells_, _occ_vp)
                    return (_ks + _km, _ks, _uneven(cells_, gate.period), _cut_rows(self.img, cells_, INK_THRESHOLD))

                _s_cur = _vp_score(self.r.cells)
                if _s_cur[0] > 0 or _s_cur[3] > 0:
                    _nb_vp = _vp.propose_varpitch_bounds(
                        self.img, self.r.cells, gate.period, content_x=self.gc.content_x, flags=self.prior_flags)
                    if _nb_vp is not None:
                        _n_vp, _alt_vp, _grid_vp, _bnd_vp = self.r._explore
                        _rv = self._try(_n_vp, _alt_vp, bounds=_nb_vp)
                        if _rv is not None:
                            _j_vp = getattr(self.r, "_junk", None)
                            if _j_vp is not None:
                                self._junk(_rv, *_j_vp)
                            _s_new = _vp_score(_rv.cells)
                            if _vp.should_replace(_s_cur, _s_new):
                                self.r = _rv
                                self.prior_flags = list(self.prior_flags) + [
                                    f"col_varpitch：坏格／劈字／格高不匀／穿字 "
                                    f"{'/'.join(map(str, _s_cur))}→{'/'.join(map(str, _s_new))}"]

    def _refine(self) -> None:
        """带折线与判官重切；末格只框住版框线的满列按首末墨重排。"""
        pg = self.pg
        gate, p = pg.gate, pg.p
        self.r_explore = getattr(self.r, "_explore", None)       # 主切法试切时的参数（`alt_k` 的 judge／nojudge 备选照着重切）
        self.r = self._finalize(self.r)
        if p.tail_frame_regrid and self.occ_tab and self.lay_cuts is None and not self.human_col and self.auto_slots is None \
                and self.slot_override is None and self.hr_verdict is None and self.r_explore is not None:
            from ..seg import tail_frame as _tf
            g_tf = self.img if self.img.ndim == 2 else self.img.mean(axis=2)
            cs_tf = sorted(self.r.cells, key=lambda c_: c_.y0)
            bot_tf = self.r.bottom_bar_y if self.r.bottom_bar_y is not None else self.gc.border_bottom
            tail_hit = lambda ys_: max(_frame_only_edge_cells(g_tf, ys_, self.gc.content_x, self.gc.border_top, bot_tf, gate.period, INK_THRESHOLD,
                                                              near_frac=p.frame_edge_near, rules=True), default=-1) == len(ys_) - 1 \
                or _tf.bar_only(g_tf, ys_[-1], self.gc.content_x, gate.period, INK_THRESHOLD)
            if tail_hit([(c_.y0, c_.y1) for c_ in cs_tf]) and _tf.eligible(self.r.cells, len(cs_tf) - 1, self.occ_tab, self.n_body_col):
                b_tf = _tf.propose(g_tf, self.r.cells, gate.period, self.gc.content_x)
                if b_tf is not None and tail_hit(list(zip(b_tf, b_tf[1:]))):      # 末格还是框线：末字墨止于这格上沿，再排一次
                    b_tf = _tf.propose(g_tf, self.r.cells, gate.period, self.gc.content_x, bottom=b_tf[-2])
                    if b_tf is not None and tail_hit(list(zip(b_tf, b_tf[1:]))):
                        b_tf = None
                alt_tf = self.r_explore[1] if not self.n_raised_col else (0, self.gc.top_slack, {}, None, None)
                r_tf = None if b_tf is None else self._try(self.n_body_col, alt_tf, bounds=b_tf)
                bad_tf = lambda cells_: (_split_chars(self.img, cells_, gate.period, INK_THRESHOLD), _uneven(cells_, gate.period))
                if r_tf is not None and sum(bad_tf(r_tf.cells)) <= sum(bad_tf(self.r.cells)) \
                        and not any(c_.kind == "blank" for c_ in r_tf.cells):
                    was_ = bad_tf(self.r.cells)
                    self.r_explore = getattr(r_tf, "_explore", None)
                    self.r = self._finalize(r_tf)
                    self.n_raised_col = 0
                    self.base = dict(self.base, n_raised=0)
                    self.prior_flags = list(self.prior_flags) + [
                        f"{_tf.FLAG}：末格只框住版框线、其余全满，按首末墨重排 {self.n_body_col} 格（劈字／格高不匀 "
                        f"{'/'.join(map(str, was_))}→{'/'.join(map(str, bad_tf(self.r.cells)))}）"]
                else:
                    self.prior_flags = list(self.prior_flags) + [f"{_tf.FLAG_LEFT}：末格只框住版框线、其余全满而整理本说末格有字，少分了一格，没排出更好的，需人核"]
        self.judged = bool(self.bnet_flags)                      # 这列被字间判官挪过线
        if self.bnet_flags:
            self.prior_flags = list(self.prior_flags) + self.bnet_flags
            self.bnet_flags.clear()

    def _retry_fewer(self) -> None:
        """无表正文列终切后仍有矮格、版框又装不下这么多格：少一两格再切。"""
        pg = self.pg
        book_pins, book_solo, gate, n_body, p = pg.book_pins, pg.book_solo, pg.gate, pg.n_body, pg.p
        page = pg.page
        # 短格重试：终切（判官／字间判官挪线）之后仍有矮格，且版框装不下 n 格的无表正文列，改按 n−1 格再切一遍（原 short_cell_retry 已固定开）
        if (self.lay is None and self.lay_cuts is None and self.slot_override is None and self.auto_slots is None
                and not self.human_col and self.hr_verdict is None and not self.col_resolved and self.n_body_col > 2 and self.n_raised_col == p.n_raised
                and self.forced_jz is None and self.forced_main is None and book_solo.get((page, self.gc.col)) is None
                and not any(pg_ == page and c_ == self.gc.col for (pg_, c_, _s) in book_pins)
                and all(c_.kind in ("char", "blank") for c_ in self.r.cells) and self.gc.border_bottom
                and 2 * sum(1 for c_ in self.r.cells if c_.kind == "char") >= len(self.r.cells)   # 空白列（几乎全 blank）不动
                and (float(self.gc.border_bottom) - max(0.0, float(self.gc.border_top or 0.0))) / gate.period < self.n_body_col - SHORT_RETRY_ROWS_SLACK):
            def _frag(rr_):
                return sum(1 for c_ in rr_.cells if c_.kind == "char" and not c_.sub and not c_.raised
                           and (c_.y1 - c_.y0) < RAISE_GUARD_FRAG * gate.period)
            f1 = _frag(self.r)
            _rows_k = (float(self.gc.border_bottom) - max(0.0, float(self.gc.border_top or 0.0))) / gate.period
            best_k = None                # (矮格数, 少几格, 结果, 试切参数, 判官挪线旗)
            for dk in (1, 2):
                if not f1 or len(self.r.cells) != self.n_body_col or self.n_body_col - dk < 2 or self.n_body_col != n_body \
                        or _rows_k >= self.n_body_col - dk + 1 - SHORT_RETRY_ROWS_SLACK:
                    continue
                r_k = self._try(self.n_body_col - dk)
                if r_k is None:
                    continue
                r_k_explore = getattr(r_k, "_explore", None)
                r_k = self._finalize(r_k)
                bf_k = list(self.bnet_flags)
                self.bnet_flags.clear()
                if (len(r_k.cells) == self.n_body_col - dk and all(c_.kind in ("char", "blank") for c_ in r_k.cells)
                        and not any(c_.kind == "char" and (c_.y1 - c_.y0) > SHORT_RETRY_TALL * gate.period for c_ in r_k.cells)
                        and _frag(r_k) < f1
                        and _split_chars(self.img, r_k.cells, gate.period, INK_THRESHOLD)
                        <= _split_chars(self.img, self.r.cells, gate.period, INK_THRESHOLD)
                        and (best_k is None or _frag(r_k) < best_k[0])):
                    best_k = (_frag(r_k), dk, r_k, r_k_explore, bf_k)
            if best_k is not None:
                f2, dk, r_k, r_k_explore, bf_k = best_k
                self.prior_flags = list(self.prior_flags) + bf_k + [
                    f"short_cell_retry：框高 {_rows_k:.2f} 个字高装不下 {self.n_body_col} 格，矮格 {f1}→{f2}，改按 {self.n_body_col - dk} 格切"]
                self.r, self.r_explore, self.n_body_col = r_k, r_k_explore, self.n_body_col - dk
                self.judged = bool(bf_k)
                self.base = dict(self.base, n_body_slots=self.n_body_col)

    def _retry_full(self) -> None:
        """满列多切了一格：按少一格重切，更好才换。"""
        pg = self.pg
        book_pins, gate, n_body, page = pg.book_pins, pg.gate, pg.n_body, pg.page
        # 满列却比整理本多切一格：一个字被上下劈成两格，别的格全有字，打分看不出（「莽」「傷」「不」「之」上下不相连，不算劈连通体）。
        # 整理本常漏录校语（○宋祁曰…），少一格未必真，所以按少一格重切后逐项看图：不多劈字、穿字严格变少、没有挤着两字的高格才换
        if (self.lay is not None and self.occ_tab and self.lay_cuts is None and self.slot_override is None and self.auto_slots is None and not self.human_col
                and self.hr_verdict is None and not self.col_resolved and self.n_raised_col == 0 and self.r_explore is not None
                and (self.occ_tab == set(range(1, self.n_body_col))
                     or (self.n_body_col > n_body and self.occ_tab == set(range(1, self.n_body_col + 1))))      # 照表加出来的一格
                and len({c_.slot for c_ in self.r.cells}) == self.n_body_col and all(c_.kind != "blank" for c_ in self.r.cells)
                and not any(pg_ == page and c_ == self.gc.col for (pg_, c_, _s) in book_pins)):
            occ_f = self.occ_tab - {self.n_body_col}
            r_f = self._try(self.n_body_col - 1, (0, self.top_slack) + self._lkw(self.lay, occ_f, self.n_body_col - 1, 0))
            f_explore = getattr(r_f, "_explore", None)
            r_f = None if r_f is None else self._finalize(r_f)
            bf_f = list(self.bnet_flags)
            self.bnet_flags.clear()
            if r_f is not None:
                better_, was_, now_ = _minus_one_better(self.img, self.r.cells, r_f.cells, gate.period)
                if better_:
                    self.prior_flags = list(self.prior_flags) + bf_f + [
                        f"{FULL_MINUS_ONE_FLAG}：整理本说 {len(self.occ_tab)} 格、图上切满 {self.n_body_col} 格，劈字／穿字 "
                        f"{was_[0]}/{was_[1]}→{now_[0]}/{now_[1]}，改按 {self.n_body_col - 1} 格切"]
                    self.r, self.r_explore, self.n_body_col, self.judged = r_f, f_explore, self.n_body_col - 1, bool(bf_f)
                    self.base = dict(self.base, n_body_slots=self.n_body_col)

    def _jiazhu(self) -> None:
        """雙行小注按整理本分法逐步切（书级钩子）。"""
        pg = self.pg
        _forced_jz_net_veto, _step_impl, gate, reading_order, step_notes = pg._forced_jz_net_veto, pg._step_impl, pg.gate, pg.reading_order, pg.step_notes
        if step_notes is not None and self.lay is not None and not self.human_col and step_notes.get(self.gc.col):
            r_pre = self.r
            self.r, fl_ = _step_impl.apply(self.r, self.img, self.gc.content_x or (0.0, float(self.img.shape[1])), gate.period,
                                      step_notes[self.gc.col], INK_THRESHOLD, reading_order=reading_order)
            if _forced_jz_net_veto:
                self.r, fl_ = _step_guard(r_pre, self.r, fl_, gate.period)
            self.prior_flags = list(self.prior_flags) + fl_

    def _emit(self, r, base, prior_flags, lay, occ, n_raised_col):
        """挑定的格网 → ColumnCells（主切法和 `alt_cut` 的备选切法共用）。"""
        pg = self.pg
        _edge_fo_hook, gate, p, page_w, wins = pg._edge_fo_hook, pg.gate, pg.p, pg.page_w, pg.wins
        wrec = wins.column(self.gc.col)
        mapper = None
        if wrec is not None:
            mapper = ColumnMapper.of(page_w, wrec)
        # 雙行小注按小字分行（书级 `jiazhu_step.row_split`）会让一列的格数多于大字格网，按逻辑格线数算
        n_total = max(self.n_body_col + n_raised_col, len(r.boundaries) - 1)
        # 列端格只有版框线（P5，2026-11-10，各书一律）：物理首／末格里的墨全贴着上／下版框线 → 记空。
        # 表说那格有字也照记（表在该格是错的），人裁整列（manual_cells）不走这里。
        edge_fo = []
        if not self.human_col:
            byy = sorted(r.cells, key=lambda c: c.y0)
            hit = _frame_only_edge_cells(self.img if self.img.ndim == 2 else self.img.mean(axis=2), [(c.y0, c.y1) for c in byy],
                                         self.gc.content_x, base.get("border_top"),
                                         r.bottom_bar_y if r.bottom_bar_y is not None else base.get("border_bottom"),
                                         gate.period, INK_THRESHOLD, near_frac=p.frame_edge_near,
                                         rules=True)
            if _edge_fo_hook is not None:      # 书级补认（row_hooks.edge_frame_only），与缺省判据取并集
                hit = sorted(set(hit) | set(_edge_fo_hook(
                    self.img if self.img.ndim == 2 else self.img.mean(axis=2), [(c.y0, c.y1) for c in byy],
                    self.gc.content_x, base.get("border_top"),
                    r.bottom_bar_y if r.bottom_bar_y is not None else base.get("border_bottom"),
                    gate.period, INK_THRESHOLD)))
            for i in hit:                      # 雙行小注两半同格号、同上下沿，一起记空
                same = [c for c in byy if c.slot == byy[i].slot and c.kind != "blank"]
                for c in same:
                    c.kind = "blank"
                if same:
                    edge_fo.append(byy[i].slot)
        if not self.human_col and r.cells:
            byy_ = sorted(r.cells, key=lambda c: c.y0)
            g_ = self.img if self.img.ndim == 2 else self.img.mean(axis=2)
            for end_, i_ in (("top", 0), ("bottom", len(byy_) - 1)):
                c_ = byy_[i_]
                if c_.kind == "blank":
                    continue
                e_ = _end_band_edge(g_, (c_.y0, c_.y1), self.gc.content_x, gate.period, INK_THRESHOLD, end_)
                if e_ is None:
                    continue
                for c2 in byy_:                  # 雙行小注两半同格号、同上下沿，一起夹
                    if c2.slot == c_.slot and c2.kind != "blank":
                        old_ = c2.y1 if end_ == "bottom" else c2.y0
                        if end_ == "bottom":
                            c2.y1 = min(c2.y1, e_)
                        else:
                            c2.y0 = max(c2.y0, e_)
                bd_ = list(r.boundaries)
                if bd_:
                    k_ = max(range(len(bd_)), key=lambda j: bd_[j]) if end_ == "bottom" else min(range(len(bd_)), key=lambda j: bd_[j])
                    if abs(bd_[k_] - old_) < 1.0:
                        bd_[k_] = e_
                        r.boundaries = bd_
        big_heads: list[int] = []            # 并格后的字头大字格号（`big_head`）
        if p.big_head and not self.human_col:
            r, big_heads = _merge_big_heads(r, self.img, p, gate.period)
            r = _tidy_big_head(r, self.img if self.img.ndim == 2 else self.img.mean(axis=2), gate.period, set(big_heads))
        if not self.human_col:
            r = _tidy_ends(r, self.img if self.img.ndim == 2 else self.img.mean(axis=2), gate.period)
        cells = []
        for c in r.cells:
            pos = _slot_to_pos(c.slot, n_raised_col)
            if not 1 <= pos <= n_total:
                raise ValueError(f"slot {c.slot} 换算出的物理位置 {pos} 越界（总格数 {n_total}）")
            cells.append(CellRec(
                slot=c.slot, pos=pos, y0=float(c.y0), y1=float(c.y1),
                x0=float(c.x0), x1=float(c.x1), kind=c.kind, sub=c.sub, order=int(c.order),
                gap_center=None if c.gap_center is None else float(c.gap_center),
                ink_ratio=float(c.ink_ratio), raised=bool(c.raised),
                suspect_jiazhu_body=bool(getattr(c, "suspect_jiazhu_body", False)),
                seam_top=c.seam_top, seam_bottom=c.seam_bottom,
                quad_page=(None if mapper is None else
                           [(round(x, 2), round(y, 2)) for x, y in mapper.quad_tr(c.x0, c.y0, c.x1, c.y1)]),
                # 表认下的字格：Step4 的列端渣格闸不再拿图像判据把它判空（「一」「二」在列端形同框线）
                flags=(["layout_char"] if lay is not None and c.kind != "blank" and c.slot in occ else [])
                + (["frame_line"] if c.slot in edge_fo and c.kind == "blank" else [])
                + (["big_head"] if c.slot in big_heads and c.kind == "char" else []),
            ))
        flags: list[str] = list(prior_flags)
        if edge_fo:
            flags.append(f"edge_frame_only：列端第 {'、'.join(map(str, edge_fo))} 格只有版框线，记空")
        if big_heads:
            flags.append(f"big_head+{len(big_heads)}：字头大字占 2 个小字格，第 {'、'.join(map(str, big_heads))} 格是并起来的大字")
        extra = int(getattr(r, "row_split_extra", 0) or 0)
        if extra:
            # 书级 `jiazhu_step.row_split`：n_body_slots 写逻辑格数（下游「排满」等按格号比），闸3 用 `row_split_extra` 还原物理格数
            flags.append(f"{ROW_SPLIT_FLAG}{extra:+d}：雙行小注按小字分行，本列比大字格网多 {extra} 个格号，段后格号顺延")
            base = dict(base, n_body_slots=int(base["n_body_slots"]) + extra)
        if r.bottom_bar_y is not None:
            # 下界换成了列里认出的下版框线（2026-09-28，overview#266）。border_bottom
            # 一并改写：Step4 拿它当 frame_bottom 提示，把条带开到这里、在它附近找框——
            # 还给 Step2 的值，Step4 就在框下白纸上找框，找不到，框墨进图块。
            flags.append(f"bottom_bar：下版框线在列图 y={r.bottom_bar_y:.0f}，"
                         f"高出 border_bottom {base['border_bottom'] - r.bottom_bar_y:.0f} 行")
            base = dict(base, border_bottom=float(r.bottom_bar_y))
        return (ColumnCells(ok=True, boundaries=[float(b) for b in r.boundaries], flags=flags,
                               cells=cells, cut_candidates=[
                                   CutPointCandidates(
                                       k=cp.k, y=cp.y, slot_above=cp.slot_above,
                                       slot_below=cp.slot_below, chosen=cp.chosen,
                                       chosen_by=cp.chosen_by,
                                       escalate=cp.escalate, escalate_reason=cp.escalate_reason,
                                       origin=cp.origin,
                                       candidates=[SeamCandidate(
                                           kind=c.kind, y=c.y, seam_ink=c.seam_ink,
                                           dev_max=c.dev_max, agree=c.agree, dis_unet=c.dis_unet)
                                           for c in cp.candidates],
                                   ) for cp in r.cut_candidates],
                               **base))

    def _alternates(self) -> None:
        """整列备选（无先验、不认夹注、备选表），进备选池。"""
        pg = self.pg
        _forced_jz_net_veto, _sig, _step_impl, alt_cuts_tab, alt_out = pg._forced_jz_net_veto, pg._sig, pg._step_impl, pg.alt_cuts_tab, pg.alt_out
        gate, out, p, page, reading_order = pg.gate, pg.out, pg.p, pg.page, pg.reading_order
        step_notes, wins = pg.step_notes, pg.wins
        from ..seg.candidate_pool import (DEFAULT_MAX_ALTS, DEFAULT_ORIGIN_PRIORITY,
                                          CandidatePool)
        pool = CandidatePool(out[-1].cells, same_ink=_alt_same_ink_cells,
                             max_k=DEFAULT_MAX_ALTS, swap_flag=ALT_CELLS_SWAP_FLAG)
        if (p.use_dzg_runs_spec and self.lay is not None and not self.human_col and self.r is not None and self.lay_cuts is None
                and any(k in self.lay for k in ("runs_spec", "half_a", "half_b"))
                and any(str(f).startswith("layout_off") for f in self.prior_flags)):
            dzg_kw, dzg_fjz, dzg_fmain = _layout_kw(self.lay, self.occ, self.n_body_col, self.n_raised_col,
                                                    use_runs_spec=True, seg_params=_sig)
            if any(k in dzg_kw for k in ("half_a_notes", "half_b_notes", "note_run_counts")):
                rd = self._try(self.n_body_col, (self.n_raised_col, self.top_slack, dzg_kw, dzg_fjz, dzg_fmain), final=True)
                if rd is not None:
                    cd = self._emit(rd, self.base, [*self.prior_flags, "dzg_runs：逐段小注字数（runs_spec）备选，下游按列挑"],
                               self.lay, self.occ, self.n_raised_col)
                    pool.add(cd, origin=ALT_ORIGIN_DZG_RUNS, set_origin=True)
        if p.alt_cut and self.in_table and self.lay is not None:
            ra = self._try(self.n_body_col, (self.gate_raised, self.gc.top_slack, {}, None, None))
            if ra is not None:
                ra = self._finalize(ra)
                self.bnet_flags.clear()
                alt_fl = ["alt_cut：不带先验的备选格网（align_ref 坐标对位按吻合数挑）"]
                # 有意不要求 lay：备选格网本就不带版式先验，夹注段分法取自整理本页钉，与先验无关，照样逐步切
                if step_notes is not None and not self.human_col and step_notes.get(self.gc.col):
                    ra_pre = ra
                    ra, fl_ = _step_impl.apply(ra, self.img, self.gc.content_x or (0.0, float(self.img.shape[1])), gate.period,
                                               step_notes[self.gc.col], INK_THRESHOLD, reading_order=reading_order)
                    if _forced_jz_net_veto:
                        ra, fl_ = _step_guard(ra_pre, ra, fl_, gate.period)
                    alt_fl += fl_
                ca = self._emit(ra, dict(self.base, n_raised=self.gate_raised, top_slack=self.gc.top_slack),
                           alt_fl, None, self.occ, self.gate_raised)
                pool.add(ca, origin="noprior")
        if (p.alt_nojz and not self.human_col and self.r is not None
                and any(c_.kind in ("jiazhu_a", "jiazhu_b") for c_ in out[-1].cells)):
            self.nojz[0] = True
            try:
                rn = self._try(self.n_body_col, final=True) if self.lay_cuts is None else self._try(self.n_body_col, bounds=self.lay_cuts, final=True)
            finally:
                self.nojz[0] = False
            if rn is not None:
                cn = self._emit(rn, self.base, [*self.prior_flags, ALT_NOJZ_FLAG], self.lay, self.occ, self.n_raised_col)
                pool.add(cn, origin="nojz")
        row_ac = alt_cuts_tab.get((page, self.gc.col)) if alt_cuts_tab else None
        ac_dy = 0.0
        if row_ac is not None and not self.human_col and self.r is not None and self.lay_cuts is None:
            fol = _alt_row_follow(row_ac, self.img.shape[0], self.gc.border_bottom)
            if fol is None:
                row_ac = row_ac if not row_ac.get("cells") else None  # 有 cells 的行高度对不上：不套；cuts 行交给下面 _layout_cuts 去拒
            else:
                row_ac, ac_dy = fol["row"], fol["dy"]
        if (row_ac is not None and row_ac.get("cells") and not self.human_col and self.r is not None and self.lay_cuts is None
                and abs(int(row_ac.get("col_h") or -99) - self.img.shape[0]) <= LAYOUT_CUTS_H_TOL
                and (p.alt_cells_first or len(pool) == 0)):
            # 整列写定的备选格（`scripts/yolo_alt_cells.py`：YOLO 框字＋小注分类器，夹注分 a/b 逐字切）
            one = PageCells(page=page, period=gate.period, ref_w=gate.ref_w, columns=[out[-1]])
            cc_ = _apply_manual_cells(one, {self.gc.col: row_ac["cells"]}, gate, wins).columns[0]
            if cc_ is not out[-1]:
                is_model = str(row_ac.get("src") or "").startswith("model")
                cc_ = cc_.model_copy(update={"flags": [*cc_.flags, ALT_CELLS_FLAG,
                                                       *([f"alt_follow：备选表按版框平移 {ac_dy:+g}px"] if ac_dy else [])],
                                             # 表行写了 `src: model:…`（整列切分模型出的格）→ 记来源，定字按「和整理本相合」挑列；别的表照旧不写
                                             **({"origin": ALT_ORIGIN_MODEL} if is_model else {})})
                orig_ = ALT_ORIGIN_MODEL if is_model else "table"
                prio_ = DEFAULT_ORIGIN_PRIORITY["model"] if is_model else DEFAULT_ORIGIN_PRIORITY["table"]
                pool.add(cc_, origin=orig_, priority=prio_, is_cells_first=bool(p.alt_cells_first))
        elif (row_ac is not None and not row_ac.get("cells") and not self.human_col and self.r is not None and self.lay_cuts is None):
            ac = _layout_cuts(row_ac, self.img.shape[0], self.n_raised_col)
            if ac is not None:
                n_ac = len(ac) - 1 - self.n_raised_col
                ry = self._try(n_ac, bounds=ac, final=True)
                if ry is not None:
                    cy = self._emit(ry, dict(self.base, n_body_slots=n_ac), [*self.prior_flags, ALT_CUTS_FLAG,
                                                            *([f"alt_follow：备选表按版框平移 {ac_dy:+g}px"] if ac_dy else [])],
                               self.lay, self.occ, self.n_raised_col)
                    pool.add(cy, origin="table", priority=DEFAULT_ORIGIN_PRIORITY["table_cuts"])
        alt_out.extend(pool.finalize())


@register_step
class RowSegmentStep(Step):
    spec = StepSpec(
        id="row_segment", title="2d 字间切分", version="1.59", unit="column",   # （1.60 短格重试 short_cell_retry 缺省关不升号，指纹同 1.59；）旧注：1.60：短格重试 short_cell_retry（缺省开，框高装不下 n 格而被硬切 n 格劈字的无表正文列按 n−1 格重切，批 B T4，全上古文 10 页 38 列，CV2 2026-12-17）；1.59：列端有字格的格线夹出版框粗条 end_band_clamp（缺省开，seg/profile.end_band_edge；全上古文 T8 末界落黑边带 14 列，只改行线，GUJI-792，CV2 2026-12-16）；1.58：列端版框带按形状认 frame_edge_rules（缺省开，seg/profile.frame_only_edge_cells(rules=True)；多道粗条＋细线叠成的版框带整块被切成末/首格当字，三国志13 去表页，GUJI-792，CV2 2026-12-15）；1.57：人钉整列格的产物列记钉子内容指纹 pin_sha，钉子过期判据按它比（此前框位差 ≤3px、或列被换算过时，改钉后重跑被判新鲜而跳过，MJ 12-03）；1.56：人钉整列格（manual_cells）与职名列的格补算 ink_ratio（此前钉后格框不重算、一律 0.0，QTW 030 b9 p92，GM4 2026-12-03）；1.55：格位表说有字的格（slot_mask）判空收口（A22 U1 2026-11-18）——segment_column 的框线判空只认「去掉长竖后几乎没墨」，不认框角细横（1.51–1.54 四回把曰、二三、一判空少一格都栽在这条上）；墨不到 min_ink_ratio 的「一」不要求两邻有字，按列端口径（不满宽、居格中）救回；没有格位表的册不变；1.54：列端表空格里居中（纵向居格中、横向没满宽）的粗横（「一」）不当框线记空（_blank_frame_junk，殿本 vol21 186:7 列首「一」被记空，格数少一，用户 2026-11-18 格高异常）；1.53：列中间两个有字格夹着的空白格里有居中细横（「一」，墨比 0.004–0.011 不到 min_ink_ratio）救回成字格（殿本 vol45 46:8、vol46 76:8 等 10 列格数少一，用户 2026-11-18 格高异常根因）；1.52：框线判空认叠横画数字（「二」「三」去掉长竖后剩 ≥2 道薄而不满宽的横画，不当框角，殿本 vol68 230:9、vol63 116:9，用户 2026-11-17 格高异常根因）；1.51：框线判空认闭口方框字——格内左右两侧各有长竖、夹 ≥2 道横档的（曰日口目）不再当框角记空（殿本 vol14 32 葉 7 列「曰」被判空并进邻格，用户 2026-11-16）；1.50：表说整列空的列记空认大印印边墨——格与大印框重叠不到一半、但格里 ≥70% 的墨（按连通块）落在印框里也记空（印边压着相邻空列切出碎格，史記 r53，SJ 2026-11-13）；有字的列、丢字、挑格网仍按框重叠；1.49：卷端题列（_header_columns）起格把 1.48 记空的框线格（frame_line）照旧算上，格号回到 1.47（史記 01 p119 c2 1–6 被挪成 2–7，SJ r27）；1.48：列端格只有版框线记空（seg/profile.frame_only_edge_cells，各书一律，A22 P5 2026-11-10）：物理首／末格里的墨（宽 ≥8% 列宽）全贴着上／下版框线（≤0.2 格高）、且有一行 ≥ 半列宽 → 记空、打 edge_frame_only 旗（列级）、格上打 frame_line（「不是字」的标记，manager resolve 的 new_not_char 认它），表说有字也照记，人裁整列不走（史記 04 p125/p141、殿本 vol28 p102 卷末空列末格切出框线「字」）；加软参数 manual_cells_fingerprint（本册格级钉子内容指纹，推钉子只报漂移不判过期）；1.47：殿本职名页大字雙行整段分栏（相邻左右各一字的矮带连成一段整段分栏、分栏后按两侧墨心修正归边）＋偏右小字「臣」上限 0.8→0.9em（殿本 vol01 新图 001-r6 切坏格，一律生效；只有职名页分支走，史記写本用自己的实现不变）；参校本属性 reference_profile（B 块 2026-11-08，未声明的册逐字节不变、不升号）：写了 reference_profile 的册 layout_prior 缺表不拦（缺表的页纯几何切）；自动配页不配 none／text 页、整册没有逐列页就不配页；离线格位表有行照用（表是几何先验，与有无参校本无关，全唐文 001 姓氏韵编）；1.46：layout_raise_box 缺省开（闸认出真抬头框、表记不抬头时按闸级数重编表），重编的候选四项打分不比原表差就取（同分不再让给原表）；1.45：等距格网中选时，表挪一格也只比挪一格的等距格网（DP 挪一格会压空白、字整列错一格，vol64 p211 c1 等）；挪一格的等距格网改配挪过的表（夹注、半格按表认）；1.44：等距格网优先，别的格网坏格数严格更少才换；等距格线落缝改就近（挪远要付代价，不再挪进字内空当）——格高一致强制执行（用户 2026-11-01，vol21/64/98 格高偏差 >20% 的列 2054→219，劈字 314→278）；1.43：格高不匀把空白段也算上（一段空白切出的格数多过它总高合的 period 数，多出的算不匀；列首两格空白切成三个矮格、字整列挤错一格），无先验格网格高比现有候选更不匀时不取（vol98 p100 c3 等 4 列）；1.42：职名页分支认写本（史記文淵閣本）——斜贴邻字的偏右小「臣」按全页臣行拆出、列端扁框线残段不当字、落在印里的字丢掉（读 seals）；1.41：大印下的列等距格网在印外比按打分的格网多劈 ≥2 个字时按打分挑（挤格列，vol48 p34、vol46 p106）；1.40：layout_prior 候选格网加「表整列挪一格」（格号 ±1，违表严格更少才选；大印下只在等距格网间比违表），整理本起格差一格的列（vol68 p31 c7–c9）不再丢首字、列末多空字格；1.39：自动配页 page_map（off/loose/strict，书级；开着时 Step3 开跑前按全册列窗口与 daizhige 对齐、边跑边生成本册格位表，见 row_segment_pagemap.py），缺省 off 逐字节不变；1.38：候选格网打分加格高不匀（_uneven，排在劈字后、穿字前）；选中的格网有一格挤两字时在字缝补一条格线、按打分去掉一条（_merged_cuts，殿本个别列字排得比整页格网密）；1.37：layout_prior 开着而表里没有本册就报错（不再悄悄当关）；1.36：干净格线两侧格高偏 >15% 也过 U-Net 探针；扩池候选与 U-Net 几乎一致、穿墨少就自动改选（字内空隙里的格线把字头/点切给上一格）；1.35：layout_prior 缺省开（缺省表不在当关）；1.34：大印压着列首的列（_under_stain）直接取表的等距格网，不再按坏格挑（印泥斑点让闸抬头、DP 挤格，字整列错一格而格号集合不变）；1.33：列端表空格的印改读印章定位 `seals` 产物——大印按框、小印按笔画覆盖区量（_in_seal），去掉模板窗口找印与表空段墨团（_empty_zone_seal），并纠正印框与格坐标空间不一致（印框原是左上原点）；1.32：模板没认出的印（空心印）和模板框没盖住的印边：相邻列的表空段同高都有像字的墨，就当印框（_empty_zone_seal）；1.31：列端表空格里被切成雙行小注半格的印章墨也记空；1.30：表说半格、判据认成單行小注的格按半格发（jiazhu_a/b）；1.29：列端表空格里墨只是一两道竖线的格记空（印框边、界行残段）；1.28：印框记空挪进候选格网打分之前（同框线碎墨，先记空再打分），單行小注格也记；1.27：印框记空门槛 0.35 → 0.30；1.26：印框里的列端表空格记空（印章模板命中，同 seed_admit 盖章判空）；layout_prior 表说只有一半有字的夹注格（half），列里有雙行段就按段缝拆、只发墨多的一半；1.25：列端表空格的墨大多连不成笔画（印章斑点）也记空；1.24：layout_prior 候选格网加等距格网（impl/keben/row_grid，格线就近落缝），各候选先把列端表空格里不像字的墨记空再打分，不像字加「越过界行」（印章、墨污），卷末整列空的列按表空列处理；1.23：layout_prior 候选格网（表／闸抬头／无先验）按（劈字、违表、穿字）挑，列端表空格段的框线碎墨记空，表认下的字格标 layout_char 给 Step4；1.22：发 v0.4.8 时并入 main 的人工指定整列格 manual_cells（main 上记作 1.20：lookup.resolved_manual_cells，职名页／卷题切不对的列由人框定，没有指定的列逐字节不变），与本线 1.20／1.21 合一；1.21：layout_prior 列端框线残渣记空（表说该空的物理首／末格只有框线）；1.20：layout_prior 抬头级数与闸不一致时两种格网都切、取穿字少的（殿本 vol04 产物包 p84/p65/p127）；1.19：逐列格位先验 layout_prior（daizhige 逐列本，默认关；命中的列不跑 colgold_prior／yolo_merge）；1.18：逐列字数先验 colgold_prior、原生 YOLO 并格闸 yolo_merge（doc/design/19，都默认关）；1.17：职名页密排段按字形库重切 roster_glyph_refine（overview#450，默认关）；1.16：列端虚线残段记空白 dash_blank（overview#376，默认关）；1.15：职名页分支 roster_pages（overview#450，默认关）；1.14：人裁「正文当小注」的格从夹注段里摘掉、按整格出（forced_main，overview#415/#436）；1.13：人裁「小注当正文」的格强制按雙行小注从中间拆（forced_jiazhu，2026-09-30）；1.12：列里残留的下版框线当下界（overview#266）；1.11：單行小注自成 kind=jiazhu_solo（此前借 jiazhu_a 的壳）
        consumes=("column_geometry", "column_windows", "column_image"), optional_consumes=("seals",), produces=("cells",),
        params=RowSegmentParams,
        code_deps=("open_guji_cv.impl.keben.row_boundaries", "open_guji_cv.impl.keben.row_grid", "open_guji_cv.seg.end_ink", "open_guji_cv.impl.keben.jiazhu_split",
                   "open_guji_cv.seg.warp", "open_guji_cv.seg.profile", "open_guji_cv.impl.keben.column", "open_guji_cv.seg.seam",
                   "open_guji_cv.seg.cut_select", "open_guji_cv.impl.keben.roster_segment",
                   "open_guji_cv.impl.keben.roster_glyph", "open_guji_cv.impl.keben.yolo_tool_infer", "open_guji_cv.steps.occlusion",
                   "open_guji_cv.steps.seal_detect", "open_guji_cv.steps.row_segment_pagemap",
                   "open_guji_cv.utils.page_align", "open_guji_cv.utils.daizhige",
                   "open_guji_cv.impl.keben.jiazhu_step", "open_guji_cv.impl.keben.seal_ink",
                   "open_guji_cv.impl.keben.row_hooks", "open_guji_cv.feedback.seg_overrides",
                   "open_guji_cv.impl.keben.boundary_net", "open_guji_cv.impl.keben.jiazhu_net", "open_guji_cv.seg.guanxian_cut",
                   "open_guji_cv.seg.candidate_pool",
                   "open_guji_cv.steps.row_segment_params", "open_guji_cv.steps.row_segment_seal",
                   "open_guji_cv.steps.row_segment_manual"),
        soft_params=("roster_glyph_fingerprint", "manual_cells_fingerprint"),
        path_params=("mem_gb", "roster_glyph_db", "layout_prior", "roster_ref_corpus", "roster_ref_pins", "page_map_pins",
                     "page_map_ref_file", "page_map_overrides"),
        # 参校本属性（册配置 reference_profile，B 块 2026-11-08）只影响自动配页（不配哪些页），已并进
        # `page_map_fingerprint`（书级）；离线表照用，所以不按页进指纹（不标 ref_profile_aware）
    )

    def book_params(self, p: "RowSegmentParams", ctx: RunContext) -> "RowSegmentParams":
        """本册派生参数：格级钉子的软指纹（`manual_cells_fingerprint`）；自动配页开着时格位表那一项指纹按本册算
        （`row_segment_pagemap.fingerprint`）。"""
        upd = {}
        if not p.manual_cells_fingerprint:
            from ..feedback.lookup import resolved_manual_cells
            pins = resolved_manual_cells(ctx.book.id)
            if pins:
                import hashlib
                import json
                blob = json.dumps(sorted((f"{pg}:{c}", v) for (pg, c), v in pins.items()), sort_keys=True,
                                  ensure_ascii=False)
                upd["manual_cells_fingerprint"] = hashlib.sha256(blob.encode()).hexdigest()[:16]
        if p.roster_ref_corpus and p.roster_ref_pins:
            # 夹注参照指纹按本册钉位点名的源文件算（2026-11-12）：往 daizhige 目录加别的册用的 0244.jsonl 不让已有册过期；
            # 本册没有钉位行时退回目录里全部源文件（与校验器填的值相同）
            from ..core.workspace import corpus_path
            from .context_decide import corpus_fingerprint
            from .row_segment_pagemap import book_source_files
            files = book_source_files(ctx.book.id, p.roster_ref_pins) if corpus_path(p.roster_ref_corpus).is_dir() else []
            if files:
                fp = corpus_fingerprint([*map(str, files), str(corpus_path(p.roster_ref_pins))])
                if fp != p.roster_ref_fingerprint:
                    upd["roster_ref_fingerprint"] = fp
        if p.page_map != "off" and not p.page_map_fingerprint:
            from .row_segment_pagemap import fingerprint, skip_pages
            upd["page_map_fingerprint"] = fingerprint(ctx.book.id, _pm_pins(p), _pm_ref(p), skip=skip_pages(ctx.book))
        return type(p)(**{**p.model_dump(), **upd}) if upd else p

    def prepare(self, ctx: RunContext, pages: list[int]) -> None:
        """整步开跑前：自动配页开着就先把本册配页算好（或确认缓存还新），strict 配不上在这里拦下。"""
        p: RowSegmentParams = ctx.params_for(self)  # type: ignore[assignment]
        if p.page_map != "off" and not _ref_has_column(ctx.book):
            ctx.log(f"{ctx.book.id}：reference_profile 没有逐列参照的页，不自动配页（纯几何切）")
            return
        if p.page_map != "off":
            from .row_segment_pagemap import ensure
            ensure(ctx, p.page_map, _pm_pins(p), _pm_ref(p))
        elif p.layout_prior and _ref_declared(ctx.book) and not load_layout(p.layout_prior, ctx.book.id):
            ctx.log(f"{ctx.book.id}：layout_prior 表 {_layout_path(p.layout_prior)} 里没有本册，"
                    "册配置写了 reference_profile，不拦，各页按纯几何切")

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p: RowSegmentParams = ctx.params_for(self)  # type: ignore[assignment]
        n_body = p.n_body_slots or ctx.book.chars_per_line
        RB = _row_boundaries(ctx.book)
        segment_column, effective_body_slots = RB.segment_column, RB.effective_body_slots
        reading_order, NONUNIFORM_LAM = RB.reading_order, RB.NONUNIFORM_LAM
        # Step3 行切分书级钩子（impl/keben/row_hooks，2026-11-12）。全唐文 k4 及以前整份复制了 row_boundaries、开关是它的
        # segment_column 自己的参数（legacy）；搬成钩子之后开关开着而本书没给钩子就拒跑。
        import importlib
        from ..core.seg_set import resolve as _resolve_mod
        _sig = inspect.signature(segment_column).parameters
        _legacy_qtw = "jiazhu_single_head" in _sig
        _hooks = None if _legacy_qtw else importlib.import_module(_resolve_mod(ctx.book, _ROW_HOOKS))
        hook_kw: dict = {}
        if not _legacy_qtw:
            for flag, name in (("jiazhu_single_head", "jiazhu_heads"), ("jiazhu_half_a", "half_a_left")):
                if getattr(p, flag) and getattr(_hooks, name, None) is None:
                    raise ValueError(f"row_segment.{flag} 要本书书仓 code/ 覆盖 keben.row_hooks 给出 {name}"
                                     "（全唐文：seg_set: quantangwen）")
                if getattr(p, flag):
                    hook_kw[name] = getattr(_hooks, name)
            for name in ("grid_adjust", "jiazhu_pair_ok"):     # 不挂开关：本书给了就调
                if getattr(_hooks, name, None) is not None:
                    hook_kw[name] = getattr(_hooks, name)
        _edge_fo_hook = None if _hooks is None else getattr(_hooks, "edge_frame_only", None)
        if p.snap_cut and "snap_cut" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.snap_cut：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        # 缺省开的 cut_repair（11-30）展开的项：套书 segment_column 没这个参数、书层也没显式写（cut_repair 或该项本身）时当关，不报错
        _sig = inspect.signature(segment_column).parameters
        _lax = {k_ for k_ in CUT_REPAIR if k_ not in _sig and "cut_repair" not in p.model_fields_set
                and k_ not in p.model_fields_set}
        if _lax:
            p = p.model_copy(update={k_: type(getattr(p, k_))() for k_ in _lax})
        # 2026-12-21 缺省开的几项：套书 segment_column 没有对应参数、书层又没显式写时当关，不报错（同 cut_repair 的做法；显式写 true 的仍报错）
        _lax2 = {k_ for k_, kw_ in (("jiazhu_dense_rows", "dense_rows"),)
                 if getattr(p, k_) and k_ not in p.model_fields_set and kw_ not in _sig}
        if _lax2:
            p = p.model_copy(update={k_: False for k_ in _lax2})
        if p.manual_repage not in ("refuse", "allow"):
            raise ValueError(f"row_segment.manual_repage 只能是 refuse／allow（收到 {p.manual_repage!r}）")
        if p.manual_nogeom not in ("refuse", "allow"):
            raise ValueError(f"row_segment.manual_nogeom 只能是 refuse／allow（收到 {p.manual_nogeom!r}）")
        if p.jiazhu_dense_rows and "dense_rows" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_dense_rows：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.cut_gap_guard and "cut_gap_guard" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.cut_gap_guard：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.cut_free_seam and "cut_free_seam" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.cut_free_seam：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_span_t != 0.75 and "jiazhu_span_t" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_span_t：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_edge_trim and "jiazhu_edge_trim" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_edge_trim：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        jiazhu_pair_check = p.jiazhu_pair_check and "jiazhu_pair_check" in inspect.signature(segment_column).parameters
        if p.jiazhu_pair_check and not jiazhu_pair_check and "jiazhu_pair_check" in p.model_fields_set:
            raise ValueError(f"row_segment.jiazhu_pair_check：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_net and "jiazhu_net" not in p.model_fields_set and importlib.util.find_spec("torch") is None:
            p = p.model_copy(update={"jiazhu_net": ""})      # 缺省开、本机没装 torch（只有写了键才要求 torch）：当关
        _jiazhu_seam_snap = JIAZHU_SEAM_SNAP if "jiazhu_seam_snap" in _sig else 0.0
        if p.jiazhu_cut_cost and "jiazhu_cut_w" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_cut_cost：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.nested_pair_gate and "nested_pair_gate" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.nested_pair_gate：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_net and "jiazhu_net" not in inspect.signature(segment_column).parameters:
            if "jiazhu_net" not in p.model_fields_set:
                p = p.model_copy(update={"jiazhu_net": ""})      # 缺省开、本册套书不支持：当关
            else:
                raise ValueError(f"row_segment.jiazhu_net：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.nested_note_split:
            if not p.jiazhu_net:
                raise ValueError("row_segment.nested_note_split：要 jiazhu_net 开着（用分类器的「大字」概率排除整字误报）")
            if "nested_note" not in inspect.signature(segment_column).parameters:
                raise ValueError(f"row_segment.nested_note_split：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        _straight_seam_ink = "straight_seam_ink" in _sig
        _forced_jz_net_veto = bool(p.jiazhu_net) and "forced_jz_net_veto" in _sig
        for k_ in ("cut_gap_keep_glyph", "cut_white_row", "cut_glyph_line", "adopt_rel", "cut_blob_settle"):
            if getattr(p, k_) and k_ not in inspect.signature(segment_column).parameters:
                raise ValueError(f"row_segment.{k_}：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        gate: GateManifest = ctx.product("column_geometry", page)
        wins: PageWindows = ctx.product("column_windows", page)
        page_w = wins.page_size[0]
        if gate.period:
            # 页周期×格数对账（批 B 格高①）：稀疏页周期被锁在 70（汉书13 p89 实 121）时，各列版框高÷格数的中位数与页周期
            # 向下偏离超过 `PERIOD_FRAME_CHECK` 就改用它（只改向下崩塌；短框页不缩周期）
            _fp = sorted((float(c_.border_bottom) - max(0.0, float(c_.border_top or 0.0))) / n_body
                         for c_ in gate.columns if c_.border_bottom and c_.admitted)
            if len(_fp) >= 3:
                _med = _fp[len(_fp) // 2]
                if _med > 0 and (_med - gate.period) / _med > PERIOD_FRAME_CHECK and abs(_fp[0] - _fp[-1]) / _med < 0.1:
                    gate = gate.model_copy(update={"period": round(_med, 1)})
        # 列级／格级人定切分一处读（feedback/seg_overrides.py；总表与优先级见 doc/切分覆盖.md）。按需读：职名页只读整列钉子。
        # 裁决不进指纹，该页下次重跑才生效（见 lookup 注）。
        from ..feedback.seg_overrides import SegOverrides
        ov = SegOverrides(ctx.book.id, store=ctx.store)
        manual = ov.page_manual(page)
        if p.roster_pages and page in set(_expand_pages(p.roster_pages)):
            pc = self._run_roster(ctx, p, page, gate, wins)
            pc = _apply_thin_strip(pc, ctx, p, page, wins)
            # 开了 `roster_grid_slots`：人裁整列格的号也是格网号（可跳号），格数按格网算
            grid_n = (p.n_body_slots or ctx.book.chars_per_line or 0) if p.roster_grid_slots else 0
            return {"cells": _apply_manual_cells(pc, manual, gate, wins, grid_n=grid_n, geoms=_page_manual_geom(ctx.book.id, page),
                                                 img_of=lambda c_: ctx.image("column_image", column_key(page, c_)), ink_threshold=INK_THRESHOLD,
                                                 nogeom=p.manual_nogeom, book=ctx.book.id, follow_window=False,
                                 repage=p.manual_repage)}
        book_resolved = ov.cuts          # 人裁回流的切点：slot_above → kind，给 segment_column 收敛候选
        book_slots = ov.slots            # 逐列字数＋字距匀不匀（`review/slot_count_cards.py`；p33c19 22 字 vs 常量 21）
        book_solo = ov.solo              # 人指认的單行小注格
        book_forced_jz = ov.forced_jiazhu    # 「小注当正文」：从中间拆
        book_forced_main = ov.forced_main    # 「正文当小注」：别拆
        book_head_raise = ov.head_raise      # 逐列抬头级数（Step1 按同一张表补框；表级数不同时 _reraise）
        # 候选池裁判（U-Net，进程内单例）；权重/torch 不可用时为 None → segment_column 按旧规则走
        judge = (get_judge(f64=p.cut_judge == "unet_f64", scale=p.cut_judge_scale)
                 if p.cut_judge in ("unet", "unet_f64") else None)
        book_pins = ov.pins              # 人拖过的切线钉住（只收带页面坐标的裁决）
        if p.page_map != "off" and not _ref_has_column(ctx.book):
            layout = {}                      # 册配置说整册没有逐列参照：没东西可配页
        elif p.page_map != "off":
            from .row_segment_pagemap import layout_for
            layout = (layout_for(ctx, p.page_map, _pm_pins(p), _pm_ref(p), include_detail=True)
                      if p.use_dzg_runs_spec else layout_for(ctx, p.page_map, _pm_pins(p), _pm_ref(p)))
        else:
            layout = load_layout(p.layout_prior, ctx.book.id) if p.layout_prior else {}
        if p.layout_off_pages and layout:
            _off = {int(x) for x in p.layout_off_pages}
            layout = {k: v for k, v in layout.items() if k[0] not in _off}
        alt_cuts_tab = load_layout(p.alt_cuts, ctx.book.id) if p.alt_cuts else {}
        col_slots_tab = load_layout(p.col_slots, ctx.book.id) if p.col_slots else {}
        if p.layout_prior and not layout and not _ref_declared(ctx.book):
            # 表在、开关开着，表里却一行本册都没有：多半是新册没生成表（殿本 vol11–20 首跑就这样悄悄当关，
            # 逐格全对 94.7% vs 带表 100%）。宁可拦下，不悄悄退回无先验。
            # 册配置写了 reference_profile 的册不拦（参校本属性 B 块）：参照形态是人写定的，缺表的页按纯几何切，
            # `prepare` 里记一行日志（全唐文 003 首跑整册 0 页即此）。
            raise ValueError(f"layout_prior 表 {_layout_path(p.layout_prior)} 里没有 {ctx.book.id}："
                             "先跑 scripts/dzg_import.py map 与 scripts/dzg_layout.py 补这一册；"
                             "确实不要先验的书在书 yaml 写 params.row_segment.layout_prior: \"\"")
        col_shift_note = ""
        if p.layout_col_check and p.page_map != "off" and layout:
            layout, col_shift_note = _check_col_shift(layout, ctx, p, page, gate, n_body)
        # 书级钩子（2026-11-10 搬出共用 Step）：雙行小注（`impl/keben/jiazhu_step`）、大印下剔印泥（`impl/keben/seal_ink`）。
        # 缺省实现什么都不做；史記书仓 code/ 覆盖。
        import importlib
        from ..core.seg_set import resolve
        _step_impl = importlib.import_module(resolve(ctx.book, _JZ_STEP))
        _seal_impl = importlib.import_module(resolve(ctx.book, _SEAL_INK))
        free_split = getattr(_step_impl, "free_split", None)
        row_split = getattr(_step_impl, "row_split", None)
        _dense_rows = None
        if p.jiazhu_dense_rows:
            from ..impl.keben.jiazhu_split import dense_rows as _dense_rows
        # 雙行小注逐步切（史記）：本页各列整理本的夹注段分法；缺省实现返回 None（不切）
        step_notes = None
        if p.roster_ref_corpus and p.roster_ref_pins:
            from ..core.workspace import corpus_path
            step_notes = _step_impl.page_note_runs(corpus_path(p.roster_ref_corpus), corpus_path(p.roster_ref_pins),
                                                   ctx.book.id, page)
        # 等距格网（impl/keben/row_grid）：只给逐列格位先验命中的页算，是那里的候选格网之一
        grids = {}
        # 印框：格位先验命中的页读全部印；无格位表的页只读人定印框（seal_detect.overrides），供空白印页记空用
        has_layout_page = any(pg_ == page for (pg_, _c) in layout)
        seals = _page_seals(ctx, page) if has_layout_page else _page_manual_seals(ctx, page)
        if gate.period is not None and has_layout_page:
            grid_cols = []
            for gc in gate.columns:
                if not gc.admitted:
                    continue
                gimg = ctx.image("column_image", column_key(page, gc.col))
                grid_cols.append(dict(col=gc.col, img=gimg, content_x=gc.content_x or (0, gimg.shape[1]),
                                      border_top=gc.border_top, border_bottom=gc.border_bottom,
                                      n_raised=max(p.n_raised, getattr(gc, "n_raised_hint", 0) or 0)))
            grids = fit_page_grids(grid_cols, gate.period, INK_THRESHOLD)
        out: list[ColumnCells] = []
        alt_out: list[ColumnCells] = []
        trace = [] if os.environ.get("GUJI_ROW_TRACE") else None      # 统一裁判的影子记录：只写旁车，不进产物
        pg = SimpleNamespace(
            trace=trace,
            NONUNIFORM_LAM=NONUNIFORM_LAM, RB=RB, _dense_rows=_dense_rows, _edge_fo_hook=_edge_fo_hook,
            _forced_jz_net_veto=_forced_jz_net_veto, _jiazhu_seam_snap=_jiazhu_seam_snap, _legacy_qtw=_legacy_qtw,
            _seal_impl=_seal_impl, _sig=_sig, _step_impl=_step_impl, _straight_seam_ink=_straight_seam_ink,
            alt_cuts_tab=alt_cuts_tab, alt_out=alt_out, book_forced_jz=book_forced_jz,
            book_forced_main=book_forced_main, book_head_raise=book_head_raise, book_pins=book_pins,
            book_resolved=book_resolved, book_slots=book_slots, book_solo=book_solo, col_slots_tab=col_slots_tab,
            ctx=ctx, effective_body_slots=effective_body_slots, free_split=free_split, gate=gate, grids=grids,
            hook_kw=hook_kw, jiazhu_pair_check=jiazhu_pair_check, judge=judge, layout=layout, n_body=n_body, out=out,
            ov=ov, p=p, page=page, page_w=page_w, reading_order=reading_order, row_split=row_split, seals=seals,
            segment_column=segment_column, step_notes=step_notes, wins=wins)
        for gc in gate.columns:
            _ColumnCut(pg, gc).run()
        if trace:
            _arb.write_trace(os.environ["GUJI_ROW_TRACE"], ctx.book.id, page, trace)
        if col_shift_note:
            out = [c.model_copy(update={"flags": [*c.flags, col_shift_note]}) for c in out]
        pc = PageCells(page=page, period=gate.period, ref_w=gate.ref_w, columns=out)
        replaced: set[int] = set()

        def _replace(new_pc: PageCells) -> PageCells:
            if new_pc is not pc:
                prev = {c.col: c.cells for c in pc.columns}
                replaced.update(c.col for c in new_pc.columns if c.cells is not prev.get(c.col))
            return new_pc

        pc = _replace(self._header_columns(ctx, p, page, gate, wins, pc))
        pc = _replace(self._cover_tpl(ctx, p, page, gate, wins, pc))
        pc = self._header_ref_flags(ctx, p, page, pc)
        pc = _replace(self._roster_cols(ctx, p, page, gate, wins, pc))
        pc = _apply_thin_strip(pc, ctx, p, page, wins)
        if p.straddle_merge is not None:
            pairs = straddle_pairs(ctx.raw_page(page), pc, p.straddle_merge)
            if manual:
                pairs = [t for t in pairs if t[0] not in manual and t[2] not in manual]
            pc = _apply_straddle(pc, pairs)
        pc = _apply_end_absorb(pc, ctx, p, page, wins, set(manual))
        if p.ruled_blank:
            pc = _replace(_apply_ruled_blank(pc, ctx, page, set(manual)))
        pc = _replace(_apply_manual_cells(pc, manual, gate, wins, geoms=_page_manual_geom(ctx.book.id, page) if manual else None,
                                          img_of=lambda c_: ctx.image("column_image", column_key(page, c_)), ink_threshold=INK_THRESHOLD,
                                          nogeom=p.manual_nogeom, book=ctx.book.id, follow_window=False,
                                          repage=p.manual_repage))
        if not has_layout_page and seals:
            _blank_page_manual_seals(pc.columns, seals, wins, page_w,
                                     lambda c_: ctx.image("column_image", column_key(page, c_)), INK_THRESHOLD)
        if alt_out:
            # 卷端标题／封面／职名／人钉列已换掉主切法，备选不再有意义；薄条挪线／骑线并格／端墨吸收与列旗只修补主切法，须保留备选
            keep = {c.col for c in pc.columns} - replaced
            alt_out = [c for c in alt_out if c.col in keep]
            if alt_out:
                pc = pc.model_copy(update={"alt_columns": alt_out})
        if p.stroke_moves:      # 上一版读过表、这次没有本页记录：报错停下，别静默丢掉挪界
            _stroke_moves.check_not_lost(ctx.book.id, page, ctx.store.read_raw(ctx.book.id, self.spec.id, page_key(page)),
                                         {c for pg, c in alt_cuts_tab if pg == page})
        moves = {(page, c): r for c, r in _stroke_moves.page_rows(ctx.book.id, page).items()} if p.stroke_moves else {}
        if alt_cuts_tab or moves:
            pc = self._stroke_alts(ctx, p, page, pc, {**alt_cuts_tab, **moves}, wins, ov)
        return {"cells": pc}

    @staticmethod
    def _stroke_alts(ctx, p, page: int, pc: PageCells, table: dict, wins: PageWindows, ov) -> PageCells:
        """备选表里的 `lines` 行：只挪几条格界的备选（横画改归邻格）。表照本步最后的主切法写，所以放在最后套；列图高变了、
        人裁过或人钉的列不套。本列已有别的备选时排在后面另给一个号（a2…，第四步 `stroke_more_cols`
        会自动读），不挤掉它。没有这种行时 `pc` 原样返回。"""
        alts = list(pc.alt_columns)
        for c in pc.columns:
            row = table.get((page, c.col)) or {}
            if not row.get("lines") or not c.ok or "roster" in c.flags or ov.column(page, c.col).blocks_layout:
                continue
            img = ctx.image("column_image", column_key(page, c.col))
            if row.get("lines_h") != img.shape[0]:
                continue
            base_alt_id = row.get("base_alt_id")
            if base_alt_id is not None:
                base = pc.alt_of(c.col, base_alt_id)
                if base is None or not base.ok or "roster" in base.flags:
                    continue
            else:
                base = c
            got = _apply_stroke_lines(base, row["lines"], img, wins.column(c.col), wins.page_size[0], INK_THRESHOLD)
            if got is not None:
                read = row.get("read") or []
                if row.get("by_ref") and read:
                    got.flags.append(ALT_STROKE_REF + ",".join(f"{r['slot']}{r.get('sub') or ''}={r['ref']}" for r in read))
                from ..seg.candidate_pool import next_stroke_alt_id
                next_id = next_stroke_alt_id(alts, c.col)
                alts.append(got.model_copy(update={"alt_id": next_id}) if next_id else got)
        return pc.model_copy(update={"alt_columns": alts}) if len(alts) > len(pc.alt_columns) else pc

    def _cover_tpl(self, ctx: RunContext, p: RowSegmentParams, page: int, gate: GateManifest, wins: PageWindows,
                   pc: PageCells) -> PageCells:
        """`cover_tpl_dp`：卷首叶前 `cover_tpl_cols` 列（大字题名／撰注者列）按参校字串做字形模板 DP 改切（见 `impl/wenben/tpl_dp`）。

        **页型自动认**：参校本该页某列整列以 `cover_tpl_head`（「欽定四庫全書」，参校本半叶头）开头＝卷首叶，前 N 列就是题列
        （不靠书名正则，「呉志」「吳志」异写都认；参校本这几列有「<」小注标记的不动）。
        **按列守卫**：①格网切（含职名分支）的格在同一把尺子上（`tpl_dp.windows_cost`）代价不比 DP 高 `cover_tpl_gain` 以上就不动，
        格数≠字数视为更差（不用印框相交判，13:99 这类印泥斑没被印章产物认出的页也能触发；`cover_tpl_always` 试验性免比）；②DP 窗内墨跨度/字数 > `cover_tpl_clean_pitch` em 的稀疏列不用；③对位代价闸（平均代价、单字代价）＋错列闸（邻列字串在本列墨上对得更好＝整页错一列，不用）＋空窗闸（任一窗里没有字的笔画块＝参校字比真字多，整列不用，后汉书 20:63:3）＋两端残字闸（≥8 字的列：首窗之上、末窗之下的笔画块墨量 >25%＝窗漏掉列首／列尾真字，后汉书 21:159:4）；
        ④首尾格高夹到 `cover_tpl_head_cap` em（`windows_to_cells`）。不过的列保持原样。
        结果按人钉同一套 `_apply_manual_cells` 落成整列格，列旗 `cover_tpl`（不冒充人裁）；人钉照旧优先（随后的 `_apply_manual_cells` 覆盖）。"""
        if not (p.cover_tpl_dp and p.roster_ref_corpus and p.roster_ref_pins):
            return pc
        import importlib
        import os as _os
        import re as _re
        import sys as _sys
        from ..core.seg_set import resolve
        from ..core.workspace import corpus_path
        tpl_dp = importlib.import_module("open_guji_cv.impl.wenben.tpl_dp")
        mod = importlib.import_module(resolve(ctx.book, "open_guji_cv.impl.keben.roster_segment"))
        refs = getattr(mod, "page_ref_lines", lambda *a: None)(
            corpus_path(p.roster_ref_corpus), corpus_path(p.roster_ref_pins), ctx.book.id, page)
        if not refs:
            return pc
        if not any(_re.sub(r"\s", "", v or "").startswith(_COVER_TPL_DEFAULTS["head"]) for v in refs.values()):
            return pc                                              # 页型：不是卷首叶
        dbg = bool(_os.environ.get("COVER_TPL_DEBUG"))
        cols_by = {cc.col: cc for cc in pc.columns}
        gcs = {g.col: g for g in gate.columns}
        tpl_cols = int(_COVER_TPL_DEFAULTS["cols"])
        # 全页字身 em：正文列（题列之外）字格高的中位数，回退 period
        hs = [x.y1 - x.y0 for cc in pc.columns if cc.col > tpl_cols and cc.ok for x in cc.cells if x.kind == "char"]
        em = float(np.median(hs)) if hs else float(gate.period)
        todo: list[tuple[int, str]] = []
        for c in range(1, tpl_cols + 1):
            cc, gc = cols_by.get(c), gcs.get(c)
            line = mod._norm(refs.get(c))
            if cc is None or gc is None or not gc.admitted or "<" in (refs.get(c) or "") or len(line) < tpl_dp.MIN_N:
                continue
            todo.append((c, line))
        if not todo:
            return pc
        bank = tpl_dp.load_bank(p.roster_glyph_db, p.roster_glyph_fingerprint, {ch for _, ln in todo for ch in ln})
        prep = getattr(mod, "prepare", None)
        despk = getattr(mod, "drop_stain_specks", None)
        spec: dict[int, list[dict]] = {}
        for c, line in todo:
            gc = gcs[c]
            img = ctx.image("column_image", column_key(page, c))
            if prep is not None:
                ink, width = prep(img, gc.content_x, INK_THRESHOLD)
                if despk is not None:
                    ink = despk(ink, width)
            else:
                ink = img < INK_THRESHOLD
            got = tpl_dp.dp_column(ink, line, em, bank)
            if got is None:
                continue
            cuts, avg, cell_cost = got
            pitch = tpl_dp.windows_pitch(ink, cuts) / em
            # 守卫（对位不错移）：邻列的参校字串在本列墨上对得更好（平均代价低 shift_margin 以上）＝本页这列参校本错了一列
            # （整页错一列页，如三国志 18:29，经验/整页错一列页清单），按这列字串切会错位，不用
            nb_better = ""
            for nb in (c - 1, c + 1):
                nl_ = mod._norm(refs.get(nb))
                if nb < 1 or nl_ == line or "<" in (refs.get(nb) or "") or len(nl_) < tpl_dp.MIN_N:
                    continue
                bank.update(tpl_dp.load_bank(p.roster_glyph_db, p.roster_glyph_fingerprint, set(nl_)))
                got_nb = tpl_dp.dp_column(ink, nl_, em, bank)
                if got_nb is not None and got_nb[1] < avg - _COVER_TPL_DEFAULTS["shift_margin"]:
                    nb_better = f"邻列{nb}更像({got_nb[1]:.2f})"
            empties = tpl_dp.empty_windows(ink, cuts, em)          # 守卫：参校字比真字多（任一窗里没有字的笔画块）整列不用
            out_s = tpl_dp.outside_frac(ink, cuts, em)             # 守卫：窗外还有字的笔画块（窗没盖住真字）不用
            bar = tpl_dp.thin_bar(ink, em)                         # 守卫：列里有版框黑条（又细又高的连通块），窗会压在条上，不用
            max_bar = float(_COVER_TPL_DEFAULTS["max_bar"])
            ok = (not nb_better and not empties and not (max_bar and bar > max_bar) and (len(line) < 8 or out_s <= _COVER_TPL_DEFAULTS["max_out"]) and tpl_dp.accept(avg, cell_cost, _COVER_TPL_DEFAULTS["max_cost"], _COVER_TPL_DEFAULTS["max_cell_cost"])   # 守卫③
                  and pitch <= _COVER_TPL_DEFAULTS["clean_pitch"])                                            # 守卫②
            g_cost = None
            if ok:
                # 守卫①：格网切（含职名分支）的格在同一把尺子上不比 DP 差就不动（格网切错数＝更差）
                g_cost = tpl_dp.windows_cost(ink, line, [(x.y0, x.y1) for x in cols_by[c].cells if x.kind != "blank"], em, bank)
                if g_cost is not None and g_cost - avg < _COVER_TPL_DEFAULTS["gain"]:
                    ok = False
            if dbg:
                print(f"[cover_tpl] {ctx.book.id}:{page}:{c} dp={avg:.3f} grid={'-' if g_cost is None else f'{g_cost:.3f}'} "
                      f"max_cell={max(cell_cost):.2f} pitch/em={pitch:.2f} bar={bar:.2f} {nb_better} {'空窗'+str(empties) if empties else ''} out={out_s:.2f} {'用' if ok else '不用'}", file=_sys.stderr)
                _s = tpl_dp.strong_ink(ink, em)
                print(f"[cover_tpl.dbg] {ctx.book.id}:{page}:{c} n={len(line)} em={em:.0f} H={ink.shape[0]} W={ink.shape[1]} cuts={[(int(a), int(b)) for a, b in cuts]} "
                      f"strong_tot/em2={float(_s.sum()) / em / em:.2f} win_strong/em2={[round(float(_s[a:b].sum()) / em / em, 3) for a, b in cuts]} "
                      f"win_dens={[round(float(ink[a:b].mean()), 3) for a, b in cuts]} ink/em2={float(ink.sum()) / em / em:.2f} "
                      f"raw/em2={float((img < INK_THRESHOLD).sum()) / em / em:.2f} content_x={gc.content_x} img={img.shape} "
                      f"ink_rows={(lambda r: (int(r[0]), int(r[-1])) if len(r) else None)(np.flatnonzero(ink.sum(1) > 0))} "
                      f"win_maxcc={[round(tpl_dp.max_cc(ink[a:b]) / em / em, 3) for a, b in cuts]} "
                      f"grid_n={sum(1 for x in cols_by[c].cells if x.kind != 'blank')} "
                      f"grid_out={sum(1 for x in cols_by[c].cells if x.kind != 'blank' and (x.y0 > cuts[-1][1] + 0.3 * em or x.y1 < cuts[0][0] - 0.3 * em))}", file=_sys.stderr)
            if not ok:
                continue
            ys = tpl_dp.windows_to_cells(ink, cuts, em, img.shape[0], head_cap=_COVER_TPL_DEFAULTS["head_cap"])     # 守卫⑤
            x0, x1 = float(gc.content_x[0]), float(gc.content_x[1])
            spec[c] = [{"kind": "char", "slot": i + 1, "sub": None, "x0": x0, "x1": x1, "y0": float(a), "y1": float(b)}
                       for i, (a, b) in enumerate(ys)]
        if not spec:
            return pc
        new = _apply_manual_cells(pc, spec, gate, wins, geoms=None,
                                  img_of=lambda c_: ctx.image("column_image", column_key(page, c_)),
                                  ink_threshold=INK_THRESHOLD, book=ctx.book.id)
        out = []
        for cc in new.columns:
            if cc.col in spec:        # 人钉出的列带 manual_cells；算法出的换成 cover_tpl，不冒充人裁
                cc = cc.model_copy(update={"flags": [f for f in cc.flags if f != "manual_cells"] + ["cover_tpl"], "pin_sha": None})
            out.append(cc)
        return PageCells(page=pc.page, period=pc.period, ref_w=pc.ref_w, columns=out)

    def _header_columns(self, ctx: RunContext, p: RowSegmentParams, page: int,
                        gate: GateManifest, wins: PageWindows, pc: PageCells) -> PageCells:
        """套书认得出的卷端标题列（卷题、撰者行、篇题；`header_cols`，只史記有）改走职名页分支按整理本字数切。
        写本这些行字距不跟格网（小数字「第二十二」挤、撰者行疏），格网切会劈字、把字脚分给下一格。
        没开整理本重切（roster_ref_corpus）或套书没有 `header_cols` 时原样返回。"""
        if not (p.roster_ref_corpus and p.roster_ref_pins):
            return pc
        import importlib
        from ..core.seg_set import resolve
        mod = importlib.import_module(resolve(ctx.book, "open_guji_cv.impl.keben.roster_segment"))
        header_cols = getattr(mod, "header_cols", None)
        if header_cols is None:
            return pc
        from ..core.workspace import corpus_path
        refs = mod.page_ref_lines(corpus_path(p.roster_ref_corpus), corpus_path(p.roster_ref_pins), ctx.book.id, page)
        hkw: dict = {"anchor": p.roster_title_anchor} if p.roster_title_anchor else {}
        if p.roster_title_dp:
            import inspect
            if "loose" in inspect.signature(header_cols).parameters:     # 题名列按列认全（卷末考證、志第N题材、单独篇名行）
                hkw["loose"] = True
        cols = header_cols(refs or {}, **hkw)
        # 大印压着的列不改：印泥斑点和印文笔画在几何切里成串成块，按字数重切会把印切成字（卷首页的大印）
        seals = _page_seals(ctx, page)
        sealed: set[int] = set()
        for cc in pc.columns:
            qs = [xy for c in cc.cells if c.quad_page for xy in c.quad_page]
            if cc.col in cols and qs and any(
                    s[0] < max(x for x, _ in qs) and min(x for x, _ in qs) < s[2] for s in seals):
                sealed.add(cc.col)
        pr = p
        fit_only: set[int] = set()
        if not p.roster_seal_despeckle:
            trial: set[int] = set()
            if p.roster_title_dp and sealed:
                # 题名 DP 开着、没写去印点：压在印泥区里的题名列不一刀切地不管——整理本字数已知，格网切出的格数≠字数的列（汉书 p2
                # 20 字「唐正議大夫行…顔師古注」注行切成 18／19 格、错相，13/11/21/02 册；印泥区 stain 框盖满整页，每列都算「压印」）
                # 按去印点（k=3）试切一次；去印点后切出残点格、格数≠字数、列端是印边残点的由 `_run_roster` 退回格网（原有的闸）。
                # 格网切格数本来＝字数的列不动（几何本就没毛病，免得动了人裁过的格）。
                trial = _sealed_title_trial(pc, sealed, refs or {})
                if p.arbiter:       # 格数碰巧对的也可能切在字里（漢書 02:2:3「臺」）：能按字数摆出字框的才换，见下
                    fit_only = {c for c in sealed - trial if _ref_count((refs or {}).get(c)) >= 2}
                    trial = trial | fit_only
            cols -= sealed
            sealed = trial
            cols |= trial
            if trial:
                pr = p.model_copy(update={"roster_seal_despeckle": 3})
        if not cols:
            return pc
        got = {cc.col: cc for cc in self._run_roster(ctx, pr, page, gate, wins, only=cols,
                                                     despeckle=sealed).columns if cc.ok}
        for c in fit_only & set(got):
            if "roster_seal_fit" not in got[c].flags:
                del got[c]
        if p.roster_title_dp:
            got = self._title_col_guard(ctx, p, page, gate, wins, pc, got, refs or {}, sealed, header_cols, hkw)
        for c in sealed & set(got):
            # 去印点后仍切不像字的列（格高超出 0.4–1.6 字身：印文粗笔留下来被并进字，02 册 p2「史記卷一」）退回原样
            em, hs = got[c].em, [x.y1 - x.y0 for x in got[c].cells if x.kind != "blank"]
            if p.roster_title_dp and hs and 6 <= len(hs) <= 9:
                # 题名列字比全页职名字身大（汉书 12 册 p2 题名列格高 200–270、全页 em 123），改按本列格高中位量
                import statistics
                em = statistics.median(hs)
            if not em or not hs or not all(0.4 * em <= h <= 1.6 * em for h in hs):
                del got[c]
        out = []
        for cc in pc.columns:
            new = got.get(cc.col)
            if new is None:
                out.append(cc)
                continue
            # 格号沿用格网切出的起格（标题行在格网里的起始格，与格位表、整理本格位一致），
            # 职名分支自己从 1 数，下游按格号对整理本会错位
            # 列端只有版框线、1.48 才记空的格（frame_line）照旧算起格：1.47 时它是 char，起格按它数；不算的话卷端题列
            # 整列格号后移一位、旧人裁与标点锚点对不上（史記 01 p119 c2「列傳第三十二」1–6 → 2–7，SJ r27）
            first = [c.slot for c in cc.cells if (c.kind != "blank" or "frame_line" in c.flags) and c.slot >= 1]
            off = min(first) - 1 if cc.ok and first else 0
            if cc.col in sealed and cc.ok and new.cells:
                # 大印下格网的有墨格可能整格落在首字之上（印泥残块，04 册 p2 c4），不算起格
                y = (new.cells[0].y0 + new.cells[0].y1) / 2.0
                first = [c.slot for c in cc.cells
                         if (c.kind != "blank" or "frame_line" in c.flags) and c.slot >= 1 and c.y1 > y]
                off = min(first) - 1 if first else off
            if off:
                new = new.model_copy(update=dict(
                    n_body_slots=new.n_body_slots + off,
                    cells=[c.model_copy(update=dict(slot=c.slot + off, pos=c.pos + off)) for c in new.cells]))
            out.append(new)
        return PageCells(page=pc.page, period=pc.period, ref_w=pc.ref_w, columns=out)

    def _title_col_guard(self, ctx: RunContext, p: RowSegmentParams, page: int, gate: GateManifest, wins: PageWindows,
                         pc: PageCells, got: dict[int, ColumnCells], refs: dict[int, str], sealed: set[int], header_cols, hkw: dict) -> dict[int, ColumnCells]:
        """`roster_title_dp` 开着时题名列按列生效的两道守卫（CV2 2026-12-15，后汉书）：

        ①切出的格数（不含空格）≠整理本字数的列，重切一次不丢「落在印里的块」——印章定位的框有时过大（03:127 的 stain 印框 1628×1628
        盖满题名区），按框丢块会把整列题名丢光（册 03/08/09/13 的卷首题名页约 25 列 0 格、字没了）；重切后恰好＝整理本字数才采用，
        否则保持原样。去印点（`roster_seal_despeckle`）处理的印压列不在此列。
        ②按列认全才多认出来的列（卷末考證题、志第N题材篇名、单独篇名行，`header_cols(loose)`）：只在格网切的格数≠整理本字数时才换成
        职名分支的切法，且换后格数要＝整理本字数（8 册 111 列里格网切格数对的 109 列几何本就没毛病，不动；锚点认出的题名列沿用旧行为，一律采用）。"""
        import re as _re

        def n_ref(c: int) -> int:
            line = refs.get(c)
            return -1 if not line or "<" in line else len(_re.sub(r"[\s\u3000]", "", line))

        def n_blank_free(cc: ColumnCells) -> int:
            return sum(1 for x in cc.cells if x.kind != "blank")

        bad = {c for c, cc in got.items() if c not in sealed and n_ref(c) > 0 and n_blank_free(cc) != n_ref(c)}
        if bad:
            again = {cc.col: cc for cc in self._run_roster(ctx, p, page, gate, wins, only=bad, keep_seal=True).columns if cc.ok}
            for c in bad:
                if c in again and n_blank_free(again[c]) == n_ref(c):
                    got[c] = again[c]
        strict = {k: v for k, v in hkw.items() if k != "loose"}
        loose_only = header_cols(refs, **hkw) - header_cols(refs, **strict) if hkw.get("loose") else set()
        grid = {cc.col: n_blank_free(cc) for cc in pc.columns}
        for c in list(got):
            if c in loose_only and (n_ref(c) <= 0 or grid.get(c) == n_ref(c) or n_blank_free(got[c]) != n_ref(c)):
                del got[c]
        return got

    def _roster_cols(self, ctx: RunContext, p: RowSegmentParams, page: int,
                     gate: GateManifest, wins: PageWindows, pc: PageCells) -> PageCells:
        """`roster_cols` 点名的列换成职名页分支切出的（不定字数）；没点名本页原样返回。

        格号从 1 数（职名列不跟格网；开了 `roster_grid_slots` 按格网位置编）。只切点名的列，全页 em 也只按这几列量。职名分支切失败（ok=False）的列留格网切的。"""
        spec = p.roster_cols.get(page) if p.roster_cols else None
        cols = set(_expand_pages(list(spec))) if spec else set()
        cols &= {cc.col for cc in pc.columns}
        if not cols:
            return pc
        got = {cc.col: cc for cc in self._run_roster(ctx, p, page, gate, wins, only=cols, chen_fallback=True).columns
               if cc.ok}
        return pc.model_copy(update={"columns": [got.get(cc.col, cc) for cc in pc.columns]})

    @staticmethod
    def _header_ref_flags(ctx: RunContext, p: RowSegmentParams, page: int, pc: PageCells) -> PageCells:
        """`header_ref_flag`（已收成固定开）：整理本这一列是题列套语（`史記卷N`、`X第N[篇名]`）的列，列旗追加 `header_ref:<整理本行>`
        （不论这一列走格网切还是职名分支）。只套书实现了 `page_ref_lines` 的书（史記）有效，别的书原样返回。"""
        if not (p.roster_ref_corpus and p.roster_ref_pins):
            return pc
        import importlib
        from ..core.seg_set import resolve
        mod = importlib.import_module(resolve(ctx.book, "open_guji_cv.impl.keben.roster_segment"))
        page_ref_lines = getattr(mod, "page_ref_lines", None)
        if page_ref_lines is None:
            return pc
        from ..core.workspace import corpus_path
        refs = page_ref_lines(corpus_path(p.roster_ref_corpus), corpus_path(p.roster_ref_pins), ctx.book.id, page) or {}
        import re as _re
        book_title = rf"(?:{p.roster_title_anchor})[卷巻]" if p.roster_title_anchor else "史記卷"
        title = _re.compile(book_title + r"[一二三四五六七八九十百]+(上|中|下)?|(本紀|世家|列傳|表|書)第[一二三四五六七八九十百]+(上|中|下)?\S{0,6}")
        cols = [cc.model_copy(update=dict(flags=list(cc.flags) + [f"header_ref:{refs[cc.col]}"]))
                if cc.ok and refs.get(cc.col) and title.fullmatch(refs[cc.col]) else cc for cc in pc.columns]
        return PageCells(page=pc.page, period=pc.period, ref_w=pc.ref_w, columns=cols)


    # ── 官衔页名单列 ──────────────────────────────────────────────────
    @staticmethod
    def _guanxian_cut(impl, admitted, imgs, results, thr: int) -> None:
        """官衔页（`column_geometry` 给页打了 `page_kind_guanxian` 旗）的名单列按 `seg/guanxian_cut` 重切（官衔段字数固定＋人名 2/3 字模板）。
        只动名单列（墨宽不超过本页各列中位的 1.8 倍；书名框那一列比名单列宽得多，不碰）；挑得准的列换成新切的格，
        挑不准的列保持职名分支切的、列旗打 `guanxian_cut_uncertain:<原因>` 送人核。本页只有一列时不动。"""
        from ..seg.guanxian_cut import cut_column, ink_width
        if len(admitted) < 2:
            return
        widths = [ink_width(im, thr) for im, _cx in imgs]
        med = sorted(widths)[len(widths) // 2]
        for gc, (im, _cx), w in zip(admitted, imgs, widths):
            rc = results.get(gc.col)
            if rc is None or w == 0 or w > 1.8 * med:
                continue
            got = cut_column(im, thr)
            if got.ok:
                rc.items = [impl.RosterItem(y0=y0, x0=x0, y1=y1, x1=x1) for y0, x0, y1, x1 in got.items]
                rc.flags = [*(f for f in rc.flags if f not in ("roster_overlap", "roster_ref_refit")), "guanxian_cut"]
            else:
                rc.flags = [*rc.flags, f"guanxian_cut_uncertain:{got.why}"]

    # ── 职名页分支 ────────────────────────────────────────────────────
    @staticmethod
    def _seal_fit_col(ctx: RunContext, p: RowSegmentParams, page: int, gate: GateManifest, mapper, img, n: int, cleaned: bool):
        """大印压着的题署列按整理本字数 `n` 摆字框；不归它管（没开 arbiter、字数不明、没压大印）或摆不出时返回 None。"""
        if not p.arbiter or n < 2 or mapper is None or img is None:
            return None
        per = float(gate.period or 0)
        x0, y0, x1, y1 = mapper.bbox_tr(0, 0, img.shape[1], img.shape[0])
        over = [b for *b, mask in _page_seals(ctx, page, halftone=False)
                if mask is None and min(x1, b[2]) - max(x0, b[0]) > 0.5 * (x1 - x0)]
        if not over:
            return None
        # 印的下边在列图上的位置：列图是竖直拉正过的，按页坐标的比例换过来
        bottom = (max(b[3] for b in over) - y0) / max(1.0, y1 - y0) * img.shape[0]
        return _sfit.fit(img, n, per, lambda im: lambda ys: _bnet.score(_arb.JUDGE_NET, im, ys, per), bottom + 0.1 * per, cleaned)

    def _run_roster(self, ctx: RunContext, p: RowSegmentParams, page: int,
                    gate: GateManifest, wins: PageWindows, only: set[int] | None = None,
                    despeckle: set[int] | None = None, chen_fallback: bool = False,
                    keep_seal: bool = False) -> PageCells:
        """职名页：每列字数不定，`n_body_slots` = 本列实际位数（开了 `roster_grid_slots` 是格数与最大格号的大者），
        `boundaries` 为空（没有格线）。

        雙行小字配对成同一物理位：右行第 i 字（jiazhu_a）与左行第 i 字（jiazhu_b）共用 pos，
        `gap_center` = 两行之间的缝——Step4 按 pos 合成满宽格再从缝拆开，与正文雙行同一条路。
        列级 flags 一律带 `roster`（闸3 据此不按版式格数拦）；字数是推出来的列另带
        `roster_dense_guess`，相邻字 y 重叠的带 `roster_overlap`（见 impl/keben/roster_segment）。"""
        # 职名页的实现按册的套书选（core/seg_set.OVERRIDES）：史記写本用 books/shiji_wyg 自己的，别的书用殿本的
        import importlib
        from ..core.seg_set import resolve
        _impl = lambda name: importlib.import_module(resolve(ctx.book, f"open_guji_cv.impl.keben.{name}"))  # noqa: E731
        load_scorer = _impl("roster_glyph").load_scorer
        segment_roster_page = _impl("roster_segment").segment_roster_page
        grid_slots = getattr(_impl("roster_segment"), "grid_slots", None)
        page_w = wins.page_size[0]
        admitted = [gc for gc in gate.columns if gc.admitted
                    and (only is None or gc.col in only)]
        imgs = [(ctx.image("column_image", column_key(page, gc.col)), gc.content_x) for gc in admitted]
        raw_img = {gc.col: im for gc, (im, _cx) in zip(admitted, imgs)}
        despeckle = despeckle or set()
        if despeckle:
            seals_d = _page_seals(ctx, page)
            for i, gc in enumerate(admitted):
                if gc.col not in despeckle:
                    continue
                wrec = wins.column(gc.col)
                mp = ColumnMapper.of(page_w, wrec) if wrec is not None else None
                near = p.roster_seal_despeckle_near.get(page, {}).get(gc.col, 0.15)
                im_d = _despeckle(imgs[i][0], p.roster_seal_despeckle, INK_THRESHOLD, near, mapper=mp, seals=seals_d)
                if mp is not None:
                    im_d = _clear_seal_top_residue(im_d, mp, seals_d, INK_THRESHOLD)
                imgs[i] = (im_d, imgs[i][1])
        scorer = None
        if p.roster_glyph_refine:
            # 库缺失/为空时 scorer 为 None → 只走几何切分，不报错（职名页本来就有人核兜底）
            scorer = load_scorer(p.roster_glyph_db, p.roster_glyph_fingerprint)
        kw = {}
        if p.roster_em and only is not None and chen_fallback:
            import inspect
            if "em_fixed" in inspect.signature(segment_roster_page).parameters:
                kw["em_fixed"] = float(p.roster_em)
            if "stain_clean" in inspect.signature(segment_roster_page).parameters:
                kw["stain_clean"] = True
        ref_of: dict[int, str | None] = {}
        ref_lines_of = getattr(_impl("roster_segment"), "page_ref_lines", None)
        if p.roster_ref_corpus and p.roster_ref_pins and ref_lines_of is not None:
            from ..core.workspace import corpus_path
            refs = ref_lines_of(corpus_path(p.roster_ref_corpus), corpus_path(p.roster_ref_pins), ctx.book.id, page)
            if refs is not None:
                kw["refs"] = [refs.get(gc.col) for gc in admitted]
                ref_of = {gc.col: refs.get(gc.col) for gc in admitted}
                # 按整理本重切前先丢印里的块（同下面切完后的印过滤）：印文笔画会被数成字，字数就对不上
                seals_pre = ([] if (p.roster_em and chen_fallback) else _page_seals(ctx, page, halftone=False))
                drops = []
                for gc, (im, _cx) in zip(admitted, imgs):
                    wrec = wins.column(gc.col)
                    mp = (None if wrec is None else
                          ColumnMapper.of(page_w, wrec))
                    drops.append(None if gc.col in despeckle else _in_seal(seals_pre, mp, im, INK_THRESHOLD))
                kw["drops"] = None if keep_seal else drops
        if p.roster_top_dash:
            kw["top_dash"] = True
        import inspect
        if "frag_fix" in inspect.signature(segment_roster_page).parameters:
            kw["frag_fix"] = True
        if "dense_refit" in inspect.signature(segment_roster_page).parameters:
            kw["dense_refit"] = True
        if p.roster_title_dp:
            import inspect
            if "title_dp" in inspect.signature(segment_roster_page).parameters:
                kw["title_dp"] = True
            if "title_dp_guard" in inspect.signature(segment_roster_page).parameters:
                kw["title_dp_guard"] = True
        if chen_fallback and scorer is not None:
            import inspect
            if "chen_fallback" in inspect.signature(segment_roster_page).parameters:   # 书仓自己的职名实现可以没有
                kw["chen_fallback"] = True
        results = dict(zip((gc.col for gc in admitted),
                           segment_roster_page(imgs, ink_threshold=INK_THRESHOLD, scorer=scorer, **kw)))
        if any(str(f).startswith("page_kind_guanxian") for f in gate.flags) and only is None:
            self._guanxian_cut(_impl("roster_segment"), admitted, imgs, results, INK_THRESHOLD)
        col_img = {gc.col: im for gc, (im, _cx) in zip(admitted, imgs)}
        seals = ([] if (p.roster_em and chen_fallback) else _page_seals(ctx, page, halftone=False))
        out: list[ColumnCells] = []
        for gc in gate.columns:
            if only is not None and gc.col not in only:
                continue
            base = dict(col=gc.col, n_raised=0, period=gate.period, ref_w=gate.ref_w,
                        content_x=gc.content_x, border_top=gc.border_top,
                        border_bottom=gc.border_bottom, top_slack=0.0)
            if gc.col not in results:
                out.append(ColumnCells(ok=False, n_body_slots=0,
                                       error="未过交接闸: " + "; ".join(gc.reject), **base))
                continue
            rc = results[gc.col]
            wrec = wins.column(gc.col)
            mapper = None
            if wrec is not None:
                mapper = ColumnMapper.of(page_w, wrec)
            # 落在印里的字丢掉（同正文列端表空格认印，读 seals 产物）：印文笔画会被当成一串字
            in_seal = None if (gc.col in despeckle or keep_seal) else _in_seal(seals, mapper, col_img[gc.col], INK_THRESHOLD)
            if in_seal is not None:
                rc.items = [it for it in rc.items if not in_seal(it)]
            # 大印压着、整理本字数已知的题署列：按字数一次摆齐所有字框（`seg/seal_fit`），摆不出才走下面原来的去印点
            fitted = self._seal_fit_col(ctx, p, page, gate, mapper, raw_img[gc.col], _ref_count(ref_of.get(gc.col)),
                                        bool(wins.seal_cleaned))
            if fitted:
                rc.items = [_impl("roster_segment").RosterItem(y0=a, x0=l, y1=b, x1=r) for a, l, b, r in fitted]
                rc.flags = ["roster_seal_fit"]            # 原来那些旗说的是被换掉的切法
            if gc.col in despeckle and p.roster_seal_trim_extra and not fitted:
                # 去印点后多切出的残点格（墨不到全列中位一半）先去掉，凑到整理本字数再过下面的闸
                # （02/04/06 册 p2「漢太史令司馬遷撰」8 字切成 9–12 格，多的都是印泥残点）
                extra = len(rc.items) - _ref_count(ref_of.get(gc.col))
                if 0 < extra <= p.roster_seal_trim_extra and _ref_count(ref_of.get(gc.col)) > 0:
                    rc.items = _trim_low_ink(rc.items, col_img[gc.col], extra, INK_THRESHOLD) or rc.items
            if gc.col in despeckle and not fitted and not (_despeckled_ok(rc.items, col_img[gc.col], INK_THRESHOLD)
                                             and len(rc.items) == _ref_count(ref_of.get(gc.col))
                                             and not _seal_rim_residue(rc.items, col_img[gc.col], mapper, seals,
                                                                       INK_THRESHOLD)):
                # 去印点后有格只框到印泥残点（`_despeckled_ok`）、列端有格是印上下边的残点（`_seal_rim_residue`），
                # 或格数与整理本字数不等：这列不改，退回格网切
                # （02 册 p2「宋」上一格是印上边的残点，整列配字错一位；「漢太史…」切成 12 格把「史」配给了「庫」）
                out.append(ColumnCells(ok=False, n_body_slots=0, error="去印点后切出残点格", **base))
                continue
            if p.arbiter and not fitted and _jgrid.reline_items(                # 题署列的字间线也听判官的（字数不变）
                    rc.items, col_img[gc.col],
                    lambda per, im=col_img[gc.col]: lambda ys: _bnet.score(_arb.JUDGE_NET, im, ys, per), gc.content_x):
                rc.flags = [*rc.flags, "roster_relined"]
            # 物理位：正文字各占一位；雙行按「右行第 i 字 ↔ 左行第 i 字」配对共占一位
            pos_of: list[int] = []
            gap_of: list[float | None] = []
            pos, i, items = 0, 0, rc.items
            while i < len(items):
                if items[i].kind != "jiazhu_a":
                    pos += 1
                    pos_of.append(pos)
                    gap_of.append(None)
                    i += 1
                    continue
                j = i
                while j < len(items) and items[j].kind == "jiazhu_a":
                    j += 1
                k = j
                while k < len(items) and items[k].kind == "jiazhu_b":
                    k += 1
                a_run, b_run = items[i:j], items[j:k]
                gap = (min(it.x0 for it in a_run) + max((it.x1 for it in b_run),
                                                        default=min(it.x0 for it in a_run))) / 2.0
                n_pair = max(len(a_run), len(b_run))
                for n in range(len(a_run)):
                    pos_of.append(pos + 1 + n)
                    gap_of.append(gap)
                for n in range(len(b_run)):
                    pos_of.append(pos + 1 + n)
                    gap_of.append(gap)
                pos += n_pair
                i = k
            # 按格网位置编号（`grid_slots`，空格占号；套书的职名实现没有这个函数就照旧按字连续编号，如史記写本）
            overflow = False
            if p.roster_grid_slots and grid_slots is not None and items:
                n_grid = p.n_body_slots or ctx.book.chars_per_line or (
                    max(1, int(round((gc.border_bottom - gc.border_top) / gate.period))) if gate.period else 0)
                if n_grid:
                    pos_of, overflow = grid_slots(items, gc.border_top, gc.border_bottom, n_grid)
                    pos = max(n_grid, max(pos_of))
            cells: list[CellRec] = []
            for order, (it, ps, gp) in enumerate(zip(items, pos_of, gap_of)):
                cells.append(CellRec(
                    slot=ps, pos=ps, y0=float(it.y0), y1=float(it.y1),
                    x0=float(it.x0), x1=float(it.x1), kind=it.kind,
                    sub={"jiazhu_a": "a", "jiazhu_b": "b"}.get(it.kind), order=order,
                    gap_center=gp, raised=False,
                    ink_ratio=_box_ink_ratio(col_img.get(gc.col), it.x0, it.y0, it.x1, it.y1, INK_THRESHOLD),
                    flags=["dense_guess"] if it.dense_guess else [],
                    quad_page=(None if mapper is None else
                               [(round(x, 2), round(y, 2))
                                for x, y in mapper.quad_tr(it.x0, it.y0, it.x1, it.y1)]),
                ))
            out.append(ColumnCells(ok=True, n_body_slots=pos, cells=cells, boundaries=[],
                                   em=float(rc.em),
                                   flags=["roster", *rc.flags, *(["roster_slot_overflow"] if overflow else [])],
                                   **base))
        return PageCells(page=page, period=gate.period, ref_w=gate.ref_w, columns=out)




def _regrow_grid_end(cands, best, scores, junk, img, gc, grid, n_body_col, gate, p, lay, lay_of, seg, score, junkf, in_seal, seal_impl, lkw=None):
    """选中等距格网时看列端：格网之外还有整字的墨就在那端接一格重切（见 `RowSegmentParams.grid_end_regrow`）。
    返回 (best, 新正文格数或 0)；成功时把新候选追加进 cands／junk／scores。"""
    rb, n_rb, t_sb, occ_b, why_b = cands[best]
    bds = sorted(rb.boundaries)
    if len(bds) < 3 or gc.border_bottom is None:
        return best, 0
    top_lim = (gc.border_top or 0.0) + END_FRAME_MARGIN
    bot_lim = gc.border_bottom - END_FRAME_MARGIN
    head = end_ink_rows(img, gc.content_x, top_lim, bds[0], INK_THRESHOLD) if n_rb == 0 else 0
    tail = end_ink_rows(img, gc.content_x, bds[-1], bot_lim, INK_THRESHOLD)
    if max(head, tail) < p.grid_end_regrow:
        return best, 0
    gb = grid.bounds(n_body_col, n_rb)
    lay_b = lay_of(why_b)
    if tail >= head:
        n2, lines, occ2, lay2 = n_body_col + 1, gb + [gb[-1] + grid.pitch], set(occ_b) | {n_body_col + 1}, lay_b
    else:
        occ2 = _shift_occ(occ_b, 1, n_body_col + 1)
        if occ2 is None:
            return best, 0
        n2, lines, occ2, lay2 = n_body_col + 1, [gb[0] - grid.pitch] + gb, occ2 | {1}, _shift_lay(lay_b, 1)
    r2 = seg(n2, (n_rb, t_sb) + (lkw if lkw is not None else _layout_kw)(lay2, occ2, n2, n_rb), bounds=lines)
    if r2 is None:
        return best, 0
    c2 = (r2, n_rb, t_sb, occ2, "grid_end_regrow（" + why_b + "）" if why_b else "grid_end_regrow")
    s2 = score(c2)
    if s2[0] > scores[best][0] or s2[1] > scores[best][1]:
        return best, 0
    cands.append(c2)
    junk.append(junkf(r2, occ2, gc.content_x, INK_THRESHOLD, gate.period, in_seal, seal_impl.GAP_SLOTS_EMPTY))
    scores.append(s2)
    return len(cands) - 1, n2


def _shift_occ(occ: set, d: int, n_body: int) -> set | None:
    """表的字格整体挪 d 格（只挪正文格号；抬头格、挪出 1..n_body 的不挪，返回 None）。"""
    body = {s for s in occ if s > 0}
    if not body or any(s < 0 for s in occ) or not all(1 <= s + d <= n_body for s in body):
        return None
    return {s + d for s in body}


def _shift_lay(lay: dict, d: int) -> dict:
    out = dict(lay, **{k: [s + d for s in lay.get(k, ())] for k in ("slots", "notes", "half")})
    for k in ("half_a", "half_b"):
        if k in lay:
            out[k] = [s + d for s in lay[k] if s > 0 and s + d > 0]
    if "runs_spec" in lay:
        shifted = []
        for r in lay["runs_spec"]:
            if r.get("t") == "note":
                a_sl = [s + d for s in r.get("a_slots", ()) if s > 0 and s + d > 0]
                b_sl = [s + d for s in r.get("b_slots", ()) if s > 0 and s + d > 0]
                all_sl = a_sl + b_sl
                if all_sl:
                    shifted.append(dict(r, start=min(all_sl), end=max(all_sl), a_slots=a_sl, b_slots=b_sl))
                elif r.get("start", 0) > 0 and r.get("end", 0) > 0 and r["start"] + d > 0:
                    shifted.append(dict(r, start=r["start"] + d, end=r["end"] + d))
            else:
                s0, s1 = r.get("start", 0), r.get("end", 0)
                if s0 > 0 and s1 > 0 and s0 + d > 0:
                    shifted.append(dict(r, start=s0 + d, end=s1 + d))
        out["runs_spec"] = shifted
    return out


def _raise_box_real(wins, col: int, period: float) -> bool:
    """这一列 Step1 认的抬头框是不是真高出版框：列窗上沿比本页不抬头各列的列窗上沿（中位）高出半格以上。

    `layout_raise_box` 用。上版框没认准的页（框线断续、`top_frame_kind` none），Step1 会把里层的线当上框、真上框当成
    「抬头框」，一页每列都带框（vol56 p43、vol88 p69），或只有一两列不带框、而那几列的列窗上沿和「抬头框」一样高
    （vol73 p73）——这些列并没有抬头，表按抬头重编格号会把首字错编成 -1。本页没有不抬头的列也不算。"""
    rec = wins.column(col) if wins is not None else None
    if rec is None or not rec.raised:
        return False
    tops = sorted(w.top_y for w in wins.columns if not w.raised)
    if not tops:
        return False
    return tops[len(tops) // 2] - rec.top_y >= 0.5 * float(period)


def _gate_raise_conflicts(table_raised: int, gate_raised: int, occ: set, box_real: bool) -> bool:
    """闸说抬头、表说不抬头、表首字又在 1 号格，而列窗并没有真高出版框（`_raise_box_real`）：抬头格里若有字就跟表冲突。
    不拦的话首字被当抬头，后面凭空多一格，总有一个字被劈开（汉书 22:133:2「篇」、31:10:8「奪」、12:33:1「緯」、12:55:8「變」、53:4:4「曹」）。"""
    return table_raised == 0 and gate_raised > 0 and min(occ or {0}) == 1 and not box_real


def _reraise(lay: dict, n_raised: int) -> dict:
    """格位表一行按人裁抬头级数重编格号：表的字按列内先后不动，整体挪到 `n_raised` 级抬头的格号上。

    表的抬头级数来自整理本，有的列整理本没标抬头（殿本换图源 vol35 p59 c5、vol36 p51 c4、vol28 p28 c7：
    表记不抬头、首字在 1 号格），人裁说抬一格时首字其实在 -1 号格。只把抬头位记成有字、其余格号照表，
    整列就多出一个字格，落在列末空白上（切出空格或噪点，2026-10-27 A31 报）。"""
    r = int(lay.get("raised", 0))
    if r == n_raised:
        return lay

    def mv(s: int) -> int:
        pos = _slot_to_pos(s, r)
        return pos - n_raised - 1 if pos <= n_raised else pos - n_raised

    out = dict(lay, raised=n_raised, **{k: [mv(s) for s in lay.get(k, ())] for k in ("slots", "notes", "half")})
    for k in ("half_a", "half_b"):
        if k in lay:
            out[k] = [mv(s) for s in lay[k]]
    if "runs_spec" in lay:
        reraised = []
        for item in lay["runs_spec"]:
            if item.get("t") == "note":
                a_sl = [mv(s) for s in item.get("a_slots", ())]
                b_sl = [mv(s) for s in item.get("b_slots", ())]
                all_sl = a_sl + b_sl
                if all_sl:
                    reraised.append(dict(item, start=min(all_sl), end=max(all_sl), a_slots=a_sl, b_slots=b_sl))
                else:
                    reraised.append(dict(item, start=mv(item["start"]), end=mv(item["end"])))
            else:
                reraised.append(dict(item, start=mv(item["start"]), end=mv(item["end"])))
        out["runs_spec"] = reraised
    return out


def _slot_to_pos(slot: int, n_raised: int) -> int:
    """对外 slot（正文 1..n，抬头 -n_raised..-1，跳 0）→ 1 起的物理位置。"""
    return slot + n_raised + 1 if slot < 0 else slot + n_raised
