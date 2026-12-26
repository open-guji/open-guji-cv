"""2d 字间切分（原 Step3 单列文字切分）：清理后列图 → 带类型的字格 + 读序。

包的是 `impl/keben/row_boundaries.segment_column`。输入参数全部来自交接闸（页级 period / ref_w，
列级 content_x / border_top / border_bottom / top_slack）；n_body_slots 来自 Book / 参数。
产物坐标是列图坐标，另带经 Step2 逆映射回原图的 quad_page（规范空间）。
"""

from __future__ import annotations

import importlib.util  # noqa: F401  下面函数里 `import importlib` 后用 importlib.util.find_spec，靠这里先载入子模块
import inspect
import numpy as np
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_serializer, model_validator

from ..core.book import _expand_pages
from ..core.spec import StepSpec, column_key
from ..core.step import RunContext, Step, register_step
from ..products.kinds.cells import CellRec, ColumnCells, CutPointCandidates, PageCells, SeamCandidate, seam_ys
from ..products.kinds.columns import PageWindows
from ..products.kinds.gate import GateManifest
from ..seg.cut_select import ckpt_fingerprint, get_judge, scale_suffix
from ..seg.profile import frame_only_edge_cells as _frame_only_edge_cells, end_band_edge as _end_band_edge
from ..impl.keben.row_grid import fit_page_grids
from ..seg.end_ink import END_FRAME_MARGIN, end_ink_rows
from ..impl.keben import boundary_net as _bnet
from ..seg import big_head as _big_head    # 不进 code_deps：只在 `big_head` 开着时调，改它由 big_head_rev 让开了的书判过期
from ..seg import lattice as _lattice    # 不进 code_deps：只在 `lattice` 开着时调，改它由 lattice_rev 让开了的书判过期
from ..impl.keben.row_boundaries import slot_mask_from_occupied, _thin_bar, ROW_SPLIT_FLAG, YI_LISTEND_MAX_W, YI_LISTEND_MID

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

#: layout_prior 的缺省表（中心库 corpus/daizhige/，`scripts/dzg_layout.py` 产出）；工作区里没有就当关。
DEFAULT_LAYOUT = "corpus/daizhige/layout_slots.jsonl"


def _layout_path(rel: str):
    """同 `_colgold_path`：``corpus/…`` 走数据目录（#198 起整理本进中心库）。"""
    return _colgold_path(rel)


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


#: 逐列字数表（`col_slots`）表头必须有的来源字段（跨板块接口 2026-11-30：离线表要带版本号、记来源，换来源出新版本）
COL_SLOTS_SOURCE_KEYS = ("pack_label", "cv_version", "ref_sha256")


def col_slots_header(rel: str) -> dict:
    """逐列字数表的表头（首行 `{"_table": "col_slots", "version": …, "source": {…}}`）。没有表头、缺版本号或缺来源
    的表不收——表是离线从上一遍识字产物出的，不记来源就没法判它过没过期。"""
    import json
    p = _layout_path(rel)
    first = next((ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()), "")
    try:
        h = json.loads(first) if first else {}
    except ValueError:
        h = {}
    src = h.get("source") if isinstance(h, dict) else None
    if (not isinstance(h, dict) or h.get("_table") != "col_slots" or not str(h.get("version") or "").strip()
            or not isinstance(src, dict) or any(not str(src.get(k) or "").strip() for k in COL_SLOTS_SOURCE_KEYS)):
        raise ValueError(f"col_slots 表缺表头（首行要有 _table=col_slots、version、source.{'/'.join(COL_SLOTS_SOURCE_KEYS)}）："
                         f"{p}（用 scripts/ref_col_slots.py --table-version 重出）")
    return dict(h, version=str(h["version"]).strip())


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


_FP_CACHE: dict[tuple, str] = {}


def _sig(*paths) -> tuple:
    """文件签名（路径、mtime、大小）：进程内缓存按它失效——表或模型换了，长驻进程（控制台）也读新的。"""
    out = []
    for q in paths:
        st = q.stat()
        out.append((str(q), st.st_mtime_ns, st.st_size))
    return tuple(out)


def _colgold_path(rel: str):
    """相对路径按工作区解释；``corpus/…`` 走 ``corpus_path``（迁过中心库的工作区在数据目录）。"""
    from pathlib import Path
    from ..core.workspace import corpus_path, workspace_root
    p = Path(rel)
    if p.is_absolute():
        return p
    if len(p.parts) > 1 and p.parts[0] == "corpus":
        return corpus_path(str(Path(*p.parts[1:])))
    root = workspace_root()
    return (root / p) if root is not None else p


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


#: 列端框线残渣判据：像字的墨行（行墨 ≥ 0.08 列宽且 < 0.5 列宽，同 row_boundaries 的空白格口径）
#: 合起来不到这么多个 period，且满宽横线（±3 行）以外的墨占格面积不到 FRAME_JUNK_RESID，就当这一格没有字
FRAME_JUNK_CHARLIKE = 0.15
FRAME_JUNK_RESID = 0.03


#: 越界墨判据：格里有墨的行中，墨伸到内容窗口左右两侧 EDGE_BAND 列宽以内的行占到 EDGE_ROWS 以上，算越过了界行。
#: 字守在本列界行之内（殿本 vol05/vol09 七千多个字格：95% 分位 0.01、99.9% 分位 0.3）；跨好几列的印章、
#: 整片墨污才伸到列边上（表空格里的这类墨中位 0.39）
EDGE_BAND = 0.06
EDGE_ROWS = 0.35

#: 碎墨判据：格里的墨落在大连通块（面积 > STROKE_AREA 像素，同 occlusion.OCC_AREA_MAX，字的笔画主体）里的比例
#: 不到 STROKE_FRAC，算不像字。字的墨几乎都连成笔画（殿本 vol04/vol09 七万三千个表认下的字格：0.1% 分位 0.75，
#: 中位 1.0）；印章的印泥斑点、篆文残笔是成片的小墨点（vol04 p3 印章压着的表空格 0~0.69）
STROKE_AREA = 150
STROKE_FRAC = 0.75
#: 竖线判据：格里有墨的像素列（一列至少 2 个墨点）不到内容宽的 VLINE_COLS，墨只是一两道竖线（印框的边、界行残段），
#: 不是字——再窄的字也横跨大半格宽（殿本 vol04 p127 c7、vol05 p188 c7：印框左右边落在列端表空格里）
VLINE_COLS = 0.2


def _edge_rows(ink) -> float:
    """格内（二值）墨伸到左右侧边的行数 ÷ 有墨的行数。"""
    w = ink.shape[1]
    e = max(2, int(w * EDGE_BAND))
    rows = int(ink.any(axis=1).sum())
    if rows == 0:
        return 0.0
    return float((ink[:, :e].any(axis=1) | ink[:, -e:].any(axis=1)).sum()) / rows


def _stroke_mask(ink):
    """（二值）墨里属于大连通块（笔画）的像素。"""
    import cv2
    _n, lab, st, _c = cv2.connectedComponentsWithStats(ink.astype("uint8"), connectivity=8)
    big = st[:, cv2.CC_STAT_AREA] > STROKE_AREA
    big[0] = False
    return big[lab]




def _blank_frame_junk(img, cells, occ: set, content_x, ink_threshold: int, period: float, in_seal=None,
                      seal_gaps: bool = False) -> int:
    """表说该空、又在表的首字之前或末字之后（列端那一段表空格；表说整列空就是整列）的非空格（字、單行小注、雙行小注的半格都算），
    里面的墨不像字就改成 blank，返回改了几格。不像字 = 只有框线／零星碎点，或者墨越过了界行（印章、墨污，见
    EDGE_ROWS），或者墨大多是碎点、连不成笔画（印章，见 STROKE_FRAC），或者墨只是一两道竖线（见 VLINE_COLS），或者格一半以上落在印框里（`in_seal(cell)`，
    印来自印章定位 `seals`，见 `_in_seal`）。

    `seal_gaps`（书级代码 `seal_ink.GAP_SLOTS_EMPTY`）：表首字与末字之间、表说空的格位（字距拉开的题署行）落在印框里的也记空，
    只认 `in_seal`，不跑上面那些墨像不像字的判据。"""
    body = sorted(occ)
    lo, hi = (body[0], body[-1]) if body else (1, 0)
    h, w = img.shape[:2]
    g = img if img.ndim == 2 else img.mean(axis=2)
    x0, x1 = (int(content_x[0]), int(content_x[1])) if content_x else (0, w)
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    cw = x1 - x0
    ink = g[:, x0:x1] < ink_threshold
    stroke = _stroke_mask(ink)
    row = ink.sum(axis=1)
    charlike = (row >= 0.08 * cw) & (row < 0.5 * cw)
    frame = row >= 0.5 * cw
    near = frame.copy()
    for d in (1, 2, 3):
        near[d:] |= frame[:-d]
        near[:-d] |= frame[d:]
    order = sorted(cells, key=lambda c: c.y0)
    n = 0
    for c in order:
        if c.kind == "blank" or c.slot in occ:
            continue
        if lo <= c.slot <= hi:
            if seal_gaps and in_seal is not None and in_seal(c):
                c.kind = "blank"
                n += 1
            continue
        a, b = max(0, int(c.y0)), min(h, int(c.y1))
        if b <= a:
            continue
        if in_seal is not None and in_seal(c):
            c.kind = "blank"
            n += 1
            continue
        resid = float(ink[a:b][~near[a:b]].sum()) / ((b - a) * cw)
        frame_only = charlike[a:b].sum() < FRAME_JUNK_CHARLIKE * period and resid < FRAME_JUNK_RESID
        n_ink = int(ink[a:b].sum())
        speckle = n_ink > 0 and stroke[a:b].sum() < STROKE_FRAC * n_ink
        vline = n_ink > 0 and int((ink[a:b].sum(axis=0) >= 2).sum()) < VLINE_COLS * cw
        if frame_only and _thin_bar(ink[a:b].astype('uint8'), period, max_w=YI_LISTEND_MAX_W, mid_band=YI_LISTEND_MID):
            continue          # 居中的一道横（「一」）：宽得够、又没满宽，是字不是框线（殿本 vol21 186:7 列首「一」被记空，格数少一）
        if frame_only or speckle or vline or _edge_rows(ink[a:b]) >= EDGE_ROWS:
            c.kind = "blank"
            n += 1
    return n


#: 书名列候选（`layout_title_fit`）：本列字距 ÷ 页级格高 的合理范围（出了就不出这张候选：多半墨的起止量错了）
TITLE_FIT_PITCH = (0.78, 1.12)
#: 量墨的起止：一行墨 ≥ 这么多列宽算有字；满宽（≥ TITLE_FIT_FRAME 列宽）且薄的行是框线，不算
TITLE_FIT_INK, TITLE_FIT_FRAME = 0.06, 0.5
#: 挑字缝时格高偏离本列字距的权重（偏一成格高 ≈ 0.04×权重，对比缝窄一档的代价 ≤1）
TITLE_FIT_LEN_W = 4.0


def _title_run(lay: dict, occ: set) -> "tuple[int, int] | None":
    """表的这一列是不是「书名＋双行小注」：格连成一段 s0..s1，小注／半格是段尾那几格（中间不夹正文），
    书名至少 2 格。是就返回 (s0, s1)，不是 None。"""
    if not occ or int(lay.get("raised", 0)):
        return None
    notes = set(lay.get("notes") or ()) | set(lay.get("half") or ())
    s0, s1 = min(occ), max(occ)
    if not notes or s0 < 1 or set(range(s0, s1 + 1)) != set(occ):
        return None
    n0 = min(notes)
    if notes != set(range(n0, s1 + 1)) or n0 - s0 < 2:
        return None
    return s0, s1


def _title_gap_cuts(has, k: int, pitch: float) -> "list[float] | None":
    """在一段墨（`has`：逐行有没有墨）里挑 k-1 条格线，都落在白行段（字缝）的正中：DP 让每格高接近 `pitch`、
    缝越宽越好（字内的小白缝 2–4 行，字间缝 8–20 行）。白行段不够 k-1 个返回 None。"""
    import numpy as np
    n = len(has)
    gaps = []
    i = 0
    while i < n:
        if not has[i]:
            j = i
            while j < n and not has[j]:
                j += 1
            if i > 0 and j < n:
                gaps.append(((i + j) / 2.0, j - i))
            i = j
        else:
            i += 1
    m = len(gaps)
    if m < k - 1:
        return None
    if k == 1:
        return []
    wide = max(2.0, 0.1 * pitch)

    def seg(a: float, b: float) -> float:
        return ((b - a - pitch) / pitch) ** 2 * TITLE_FIT_LEN_W

    def gap(w: float) -> float:
        return 1.0 - min(1.0, w / wide)
    INF = float("inf")
    # D[j][g]：第 j 条线（1..k-1）落在缝 g 上的最小代价
    D = np.full((k, m), INF)
    B = np.zeros((k, m), dtype=int)
    for g in range(m):
        D[1][g] = seg(0.0, gaps[g][0]) + gap(gaps[g][1])
    for j in range(2, k):
        for g in range(j - 1, m):
            best, arg = INF, -1
            for q in range(j - 2, g):
                v = D[j - 1][q] + seg(gaps[q][0], gaps[g][0])
                if v < best:
                    best, arg = v, q
            D[j][g] = best + gap(gaps[g][1])
            B[j][g] = arg
    last = min(range(k - 2, m), key=lambda g: D[k - 1][g] + seg(gaps[g][0], float(n)))
    if D[k - 1][last] == INF:
        return None
    out = [last]
    for j in range(k - 1, 1, -1):
        out.append(int(B[j][out[-1]]))
    return [gaps[g][0] for g in reversed(out)]


def _title_fit_bounds(img, lay: dict, occ: set, n_body: int, n_raised: int, content_x, border_top: float,
                      border_bottom: float, period: float, ink_threshold: int) -> "list[float] | None":
    """书名列（`_title_run`）的候选格线：表的 s0..s1 这一段按本列墨的起止等分（本列字距），段前的空格往上、
    段后的空格往下照页级格高排；n_body+1 条（不认抬头列）。格线由 `segment_column` 再就近落缝。
    墨的起止：从 border_top 往下第一段连着有墨（≥ 0.25 格）的行起，到这一段该有的高（×1.15）以内最后一行墨止；
    满宽薄行（框线）不算墨。量不出、或字距出了 TITLE_FIT_PITCH 就返回 None。"""
    import numpy as np
    run = _title_run(lay, occ)
    if run is None or n_raised:
        return None
    s0, s1 = run
    k = s1 - s0 + 1
    h, w = img.shape[:2]
    g = img if img.ndim == 2 else img.mean(axis=2)
    x0, x1 = (int(content_x[0]), int(content_x[1])) if content_x else (0, w)
    x0, x1 = max(0, x0), min(w, max(x1, x0 + 1))
    cw = x1 - x0
    row = (g[:, x0:x1] < ink_threshold).sum(axis=1).astype(float)
    has = row >= TITLE_FIT_INK * cw
    frame = row >= TITLE_FIT_FRAME * cw
    # 满宽的行只有成段很薄（≤ 0.08 格）时才当框线去掉；字里的满宽横画上下连着字墨，不碰
    thin = max(2, int(0.08 * period))
    i = 0
    while i < h:
        if frame[i]:
            j = i
            while j < h and frame[j]:
                j += 1
            above = i > 0 and has[i - 1] and not frame[i - 1]
            below = j < h and has[j] and not frame[j]
            if j - i <= thin and not (above and below):
                has[i:j] = False
            i = j
        else:
            i += 1
    lo = max(0, int(border_top - 0.3 * period))
    need = max(2, int(0.25 * period))
    top = None
    for y in range(lo, h - need):
        if has[y:y + need].all():
            top = y
            break
    if top is None:
        return None
    # 起点往上补到这段墨真正开头（need 窗口前面可能还有一两行墨）
    while top > lo and has[top - 1]:
        top -= 1
    lim = min(h, int(top + k * period * 1.15))
    ys = np.nonzero(has[top:lim])[0]
    if not len(ys):
        return None
    end = top + int(ys[-1]) + 1
    pitch = (end - top) / k
    if not (TITLE_FIT_PITCH[0] * period <= pitch <= TITLE_FIT_PITCH[1] * period):
        return None
    cuts = _title_gap_cuts(has[top:end], k, pitch)
    if cuts is None:
        return None
    lines = [float(top)] + [top + c for c in cuts] + [float(end)]          # s0 上沿 .. s1 下沿
    above = [top - (s0 - 1 - i) * period for i in range(s0 - 1)]          # 格 1..s0-1 的上沿
    below = [end + (i + 1) * period for i in range(n_body - s1)]          # 格 s1+1..n_body 的下沿
    out = above + lines + below
    if len(out) != n_body + 1:
        return None
    # 列图装不下的格（段后格太多）压到列图里：均分剩下的高，不让格线越界交叉
    if out[-1] > h - 1 and n_body > s1:
        room = (h - 1 - end) / (n_body - s1)
        if room < 0.3 * period:
            return None
        out = above + lines + [end + (i + 1) * room for i in range(n_body - s1)]
    if out[0] < 0:
        out[0] = 0.0
    # 段前的空格装不下（表说书名从第 s0 格起，图上书名顶到了版框）：这张表的起格不对，交给挪一格的那张
    if s0 > 1 and out[1] - out[0] < 0.5 * period:
        return None
    if any(b <= a for a, b in zip(out, out[1:])):
        return None
    return out


#: 格落在印里的两种量法（印来自印章定位 `seals` 产物，见 `_page_seals`）：大印——格与印框重叠 ≥ SEAL_OVERLAP；
#: 小印——格里 ≥ SEAL_STROKE 的墨属于压着印笔画覆盖区（`seal_detect.stroke_mask`）的连通块。小印按笔画量而不按框：
#: 印边只盖住一列的一小半时，那一列表空格里的墨仍是印（殿本 vol06 p149 c7）。
#: 表说整列空的列记空时（`_in_seal(stain_ink=True)`，只给 `_blank_frame_junk` 用）大印另认墨：格与印框重叠不到一半，但格里
#: ≥ SEAL_STROKE 的墨属于有墨点落在印框里的连通块，也算印——印边压着相邻空列的一窄条，碎墨切成格（史記 r53，SJ 2026-11-13）。
#: 有字的列不开：印压着题列时，字的下半截落在印框里，会被当印泥记空、格网挑错（史記 26 p166 c6「四」）。
SEAL_OVERLAP, SEAL_STROKE = 0.5, 0.7
#: 大印下的列：等距格网在印外比按打分挑出的格网多劈这么多个字，就不硬取等距格网（1.41）
STAIN_GRID_MARGIN = 2


def _is_halftone_seal(s) -> bool:
    """网点斑块印（seal_detect.halftone，v0.12.15 起缺省开）：kind=crisp、source=density、无模板。框由网格密度拉出，边界不准。"""
    return s.kind == "crisp" and s.source == "density" and not s.template


def _page_seals(ctx, page: int, halftone: bool = True) -> list[tuple]:
    """本页的印 [(规范空间印框 x0, y0, x1, y1, 小印笔画掩码或 None)]，掩码是左上原点整页的；读不到产物就是空表。
    `halftone=False` 不要网点斑块印：职名列路径按框重叠丢「落在印里的字」，网点印框会盖住压在印上的整列职名字
    （脉经 6:5:2 丢「聞檢院上護」5 字，v0.12.15–v0.12.30）；职名页本就不靠网点印（≤v0.12.14 没有这路印）。"""
    from .seal_detect import stroke_mask
    if not ctx.has_product("seals", page):
        return []
    ps = ctx.product("seals", page)
    return [(*s.bbox, stroke_mask(s, ps.height, ps.width)) for s in ps.seals if halftone or not _is_halftone_seal(s)]


def _seal_rim_residue(items, img, mapper, seals, ink_threshold: int = 128,
                      rim: float = 0.08, min_ink: float = 0.5) -> bool:
    """列首格或列尾格的中心落在某方印上下边的边带里（离印的上边或下边不到 `rim`×印高），且墨少于全列格墨中位的
    `min_ink`：这是印框残点切出的格。印框横贯各列，开运算留得下成团的残点；跨印边的真字墨足（02 册 p2 实测
    残点格 0.27–0.45，真字 ≥0.58）。不认墨宽（残点格横向散满一列）。没有印或列图映射时 False。"""
    import numpy as np
    if mapper is None or not seals or not items:
        return False
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = [int((g[int(it.y0):int(it.y1), int(it.x0):int(it.x1)] < ink_threshold).sum()) for it in items]
    mi = float(np.median(ink))
    for k in {0, len(items) - 1}:
        it = items[k]
        x, y = mapper.to_page_tr((it.x0 + it.x1) / 2.0, (it.y0 + it.y1) / 2.0)
        for s in seals:
            x0, y0, x1, y1 = s[:4]
            if x0 <= x <= x1 and y0 <= y <= y1 and min(y - y0, y1 - y) < rim * (y1 - y0) \
                    and ink[k] < min_ink * mi:
                return True
    return False


def _trim_low_ink(items, img, n_drop: int, ink_threshold: int = 128, max_ratio: float = 0.5):
    """去掉墨最少的 `n_drop` 格，且这几格的墨都不到全列格墨中位的 `max_ratio`；墨足的格不够数 → None（不动）。"""
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = [int((g[int(it.y0):int(it.y1), int(it.x0):int(it.x1)] < ink_threshold).sum()) for it in items]
    mi = float(np.median(ink))
    order = sorted(range(len(items)), key=lambda i: ink[i])[:n_drop]
    if mi <= 0 or any(ink[i] >= max_ratio * mi for i in order):
        return None
    drop = set(order)
    return [it for i, it in enumerate(items) if i not in drop]


def _ref_count(line: str | None) -> int:
    """整理本一列的字数（只认整列普通字：去空白、不带标记的行）；认不出 → -1（不会与格数相等）。"""
    import re
    if not line or "<" in line:
        return -1
    return len(re.sub(r"[\s　]", "", line))


def _despeckled_ok(items, img, ink_threshold: int = 128) -> bool:
    """去印点列切出的每格都像字：墨不少于全列格墨中位的 0.3，或墨横跨不窄于全列中位的 0.6（「一」墨少但宽）。
    只框到印泥残点、印边残段的格两样都不够。"""
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink, wid = [], []
    for it in items:
        m = g[int(it.y0):int(it.y1), int(it.x0):int(it.x1)] < ink_threshold
        xs = np.nonzero(m.any(axis=0))[0]
        ink.append(int(m.sum()))
        wid.append(int(xs[-1] - xs[0] + 1) if len(xs) else 0)
    if not ink:
        return False
    mi, mw = float(np.median(ink)), float(np.median(wid))
    return mi > 0 and all(a >= 0.3 * mi or w >= 0.6 * mw for a, w in zip(ink, wid))


def _despeckle(img, k: int, ink_threshold: int = 128, near: float = 0.15):
    """去印泥斑点（`roster_seal_despeckle`）：墨做 k×k 开运算；开剩的块里，面积 ≥10k² 的算字的主干，
    离主干不到 `near`（缺省 0.15）列宽的块（字的零碎笔画）一并留，其余（印泥残点、印边残段）丢；再膨胀 k+2 回到笔画边，
    盖住的墨照原图留，其余抹白（史記 07 册 p2 列图宽约 200 px，k＝6 字形完好、印泥与印边只剩极少细点）。"""
    import cv2
    import numpy as np
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = (g < ink_threshold).astype(np.uint8)
    o = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(o, connectivity=8)
    seed = np.isin(lab, [i for i in range(1, n) if st[i, 4] >= 10 * k * k]).astype(np.uint8)
    r = max(1, int(round(near * g.shape[1])))
    close = cv2.dilate(seed, np.ones((2 * r + 1, 2 * r + 1), np.uint8)) > 0
    hit = set(np.unique(lab[close & (o > 0)]).tolist()) - {0}
    body = np.isin(lab, sorted(hit)).astype(np.uint8)
    keep = (cv2.dilate(body, np.ones((k + 2, k + 2), np.uint8)) > 0) & (ink > 0)
    out = img.copy()
    out[~keep] = 255
    return out


def _clear_seal_top_residue(img, mapper, seals, ink_threshold: int = 128, rim: float = 0.08,
                            gap_w: float = 0.3, narrow_w: float = 0.25, narrow_frac: float = 0.85):
    """去印点后列顶的印边残块抹白（`roster_seal_despeckle` 的列）。列图墨按行分段（空白 ≥ 8 行算断），
    第一段的上端落在某方印上边的边带里（离印上边不到 `rim`×印高）、且它不像字：
    高不过一列宽、与下一段隔开 ≥ `gap_w`×列宽空白（印上边框的印泥块，02 册 p2 c4–c6、04 册 p2 c4），
    或 `narrow_frac` 以上的墨挤在 `narrow_w`×列宽的一条竖带里（贴列边的界行残线，10 册 p2 c6；
    字的墨横向散开，01–10 册卷首页列首段实测 ≤0.67）。开运算去不掉这些成团、成线的墨，
    职名分支按整理本字数切会把它算成首字，整列错一格、末两字并成一格。题列首字（「欽」「史」）贴着下一字、墨宽，不动。"""
    import numpy as np
    if mapper is None or not seals:
        return img
    g = img if img.ndim == 2 else img.mean(axis=2)
    ink = g < ink_threshold
    h, w = ink.shape
    rows = np.flatnonzero(ink.sum(axis=1) >= 2)
    if not len(rows):
        return img
    cut = np.flatnonzero(np.diff(rows) > 8)
    starts = np.r_[rows[0], rows[cut + 1]]
    ends = np.r_[rows[cut], rows[-1]] + 1
    y0, y1 = int(starts[0]), int(ends[0])
    px, py = mapper.to_page_tr(w / 2.0, float(y0))
    if not any(s[0] <= px <= s[2] and abs(py - s[1]) < rim * (s[3] - s[1]) for s in seals):
        return img
    colsum = ink[y0:y1].sum(axis=0).astype(float)
    k = max(1, int(narrow_w * w))
    strip = float(np.convolve(colsum, np.ones(k), "valid").max()) / max(1.0, float(colsum.sum()))
    gap = float(starts[1] - y1) if len(starts) > 1 else float(h)
    if not ((y1 - y0 <= w and gap >= gap_w * w) or strip >= narrow_frac):
        return img
    out = img.copy()
    out[y0:y1] = 255
    return out


def _in_seal(seals, mapper, img=None, ink_threshold: int = 128, stain_ink: bool = False):
    """格（列图坐标）落在某方印里的判定函数（量法见 SEAL_OVERLAP／SEAL_STROKE）；没有印或列图映射时为 None。
    `img` 是这一列的列图（界行、版框已清掉），量小印笔画时取格里的墨点映回原图去对掩码；不给就只按框量。
    `stain_ink`：大印（无掩码）框重叠不到 SEAL_OVERLAP 时再按墨量——格里 ≥ SEAL_STROKE 的墨（按连通块）落在印框里也算。
    只给表说整列空的列记空用，丢字、挑格网、有字的列不开。"""
    import numpy as np
    if not seals or mapper is None:
        return None
    g = None if img is None else (img if img.ndim == 2 else img.mean(axis=2))

    def on_strokes(c, mask) -> bool:
        """格里的墨按连通块算：块里有墨点映回原图落在笔画覆盖区上，整块都算印（每次钤盖跟模板对不严，
        印边的一笔常只有一半压在覆盖区里，vol06 p149 c7）。`mask` 是元组 (x0, y0, x1, y1) 时按印框量（大印 stain_ink）。"""
        import cv2
        a = int(c.y0)
        ink = (g[a:int(c.y1)] < ink_threshold).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
        total = int(st[1:, 4].sum()) if n > 1 else 0
        if total == 0:
            return False
        box = mask if isinstance(mask, tuple) else None
        if box is None:
            H, W = mask.shape
        seal = 0
        for i in range(1, n):
            ys, xs = np.nonzero(lab == i)
            k = max(1, len(ys) // 50)               # 每块最多量 50 个墨点
            for x, y in zip(xs[::k], ys[::k]):
                if box is not None:
                    X, Y = mapper.to_page_tr(float(x), float(y) + a)
                    if box[0] <= X <= box[2] and box[1] <= Y <= box[3]:
                        seal += int(st[i, 4])
                        break
                    continue
                X, Y = mapper.to_page_tl(float(x), float(y) + a)
                if 0 <= int(Y) < H and 0 <= int(X) < W and mask[int(Y), int(X)] > 0:
                    seal += int(st[i, 4])
                    break
        return seal >= SEAL_STROKE * total

    def f(c) -> bool:
        q = mapper.quad_tr(c.x0, c.y0, c.x1, c.y1)
        xs, ys = [x for x, _ in q], [y for _, y in q]
        gx0, gx1, gy0, gy1 = min(xs), max(xs), min(ys), max(ys)
        area = (gx1 - gx0) * (gy1 - gy0)
        if area <= 0:
            return False
        for bx0, by0, bx1, by1, mask in seals:
            ix = max(0.0, min(gx1, bx1) - max(gx0, bx0))
            iy = max(0.0, min(gy1, by1) - max(gy0, by0))
            if ix * iy <= 0:
                continue
            if mask is None or g is None:
                if ix * iy / area >= SEAL_OVERLAP:
                    return True
                if stain_ink and mask is None and g is not None and on_strokes(c, (bx0, by0, bx1, by1)):
                    return True
            elif on_strokes(c, mask):
                return True
        return False
    return f



def _seal_rows(seals, mapper, content_x, h: int) -> tuple[int, int] | None:
    """大印（无笔画掩码的印）在这一列列图里压着的行段 [y0, y1)；不压着就是 None。"""
    if mapper is None or not seals:
        return None
    cx = (float(content_x[0]) + float(content_x[1])) / 2.0
    ys = []
    for y in range(0, h, 4):
        x, yy = mapper.to_page_tr(cx, float(y))
        if any(m is None and bx0 <= x <= bx1 and by0 <= yy <= by1 for bx0, by0, bx1, by1, m in seals):
            ys.append(y)
    return (ys[0], min(h, ys[-1] + 4)) if ys else None


def _under_stain(seals, mapper, content_x, border_top: float, period: float) -> bool:
    """这一列的首格（版框顶下一格）一半以上压在大印（`seals` 里没有笔画掩码的那种）下。"""
    q = mapper.quad_tr(float(content_x[0]), float(border_top), float(content_x[1]), float(border_top) + period)
    xs, ys = [x for x, _ in q], [y for _, y in q]
    gx0, gx1, gy0, gy1 = min(xs), max(xs), min(ys), max(ys)
    area = (gx1 - gx0) * (gy1 - gy0)
    for bx0, by0, bx1, by1, mask in seals:
        if mask is None and area > 0:
            ix = max(0.0, min(gx1, bx1) - max(gx0, bx0))
            iy = max(0.0, min(gy1, by1) - max(gy0, by0))
            if ix * iy / area >= SEAL_OVERLAP:
                return True
    return False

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


_JZ_STEP = "open_guji_cv.impl.keben.jiazhu_step"
_SEAL_INK = "open_guji_cv.impl.keben.seal_ink"
_ROW_HOOKS = "open_guji_cv.impl.keben.row_hooks"
#: 已搬进书级代码的旧书级开关 → 接手它的缺省模块（2026-11-10，Sheldon 定「先搬自成一块的」）。缺省模块什么都不做，
#: 书仓 `code/` 覆盖它才生效（史記：`code/jiazhu_step.py`、`code/seal_ink.py`）。书配置里还写着 true、而本工作区
#: `code/` 没覆盖那个模块（比如还钉着搬家前的 k1）就拒跑——悄悄当关，这本书的切法变了没人知道。写 false 或删掉照常。
_RETIRED: dict[str, str] = {
    "jiazhu_free_split": _JZ_STEP,
    "jiazhu_step_split": _JZ_STEP,
    "seal_gap_slots_empty": _SEAL_INK,
    "seal_inkcut": _SEAL_INK,
}


ALT_CUT_REV = 2
"""`alt_cut` 备选出法修订号（进开了的书的参数 dump）。改备选格网或「出不出备选」的判据就加 1。"""


ALT_NOJZ_FLAG = "alt_nojz：不认雙行小注的备选（列里认出的小注段按大字格切），下游按列挑"
#: `short_cell_retry`：框高比格数少这么多个字高以上才重试；重试后不许出比这个字高数更高的格（防并字）
SHORT_RETRY_ROWS_SLACK = 0.2
SHORT_RETRY_TALL = 1.45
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
#: 备选列旗：照抄主切法、只换几条格界（`scripts/read_alt_cells.py` 的 `lines` 行）。第四步按它认（`seed_admit_altcut.stroke_alt_cols`）
ALT_STROKE_FLAG = "stroke_move：主切法只挪了几条格界的备选（横画改归邻格），下游按列挑"
#: 后面接「格号=整理本字」，逗号分隔：挪过的每一格都按整理本那个字比过，改后更像。第四步对位出同样的字才认这条依据（`stroke_ref_cols`）
ALT_STROKE_REF = "stroke_ref："
ALT_CELLS_FLAG = "alt_cells：备选格线表里整列写定的格（YOLO 框字＋小注分类器），下游按列挑"


#: 多备选（`alt_k`）每份备选的来源名（`ColumnCells.origin`）。前四个是原有的备选出法（`alt_cut`／`alt_nojz`／备选表／逐列字数表
#: 与册格数不同的那一种格数），其余是 `alt_k` 新加的：判官挪线换格（主切法没开判官时）、判官挪线之前的那份（主切法开了判官、
#: 这列被判官挪过线时）、格数少一／多一、放宽等距先验让线落墨谷。
#: 备选格来自整列切分模型（备选表行 `src: model:<版本>`）；不属 `alt_origins` 可选项，只由表行带出
ALT_ORIGIN_MODEL = "model"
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
    """备选表 `lines` 行（`scripts/read_alt_cells.py`）→ 主切法的副本，只换写到的格界：格数、格号、别的格原样，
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


#: `cut_repair: true` 展开的切点修整串（史記 k24–k26 书配置原值；脉经同值）：零墨缝护栏 → 零墨折线 → 换线不劈新字 →
#: 整行白 → 按连通块归属画线 → 折线贴块（`cut_blob_settle`，2026-12-01 并入，CV0 同意缺省开）。见各参数注。
CUT_REPAIR = {"cut_gap_guard": 0.08, "cut_free_seam": 0.35, "cut_gap_keep_glyph": True,
              "cut_white_row": 0.35, "cut_glyph_line": 0.35, "cut_blob_settle": 0.35}


class StraddleMergeParams(BaseModel):
    """`RowSegmentParams.straddle_merge` 的判据（朱楓林集 01 册实测，见 `straddle_pairs`）。"""
    band_w: float = 0.2
    """界行两侧各量多宽（×列宽 ref_w）。"""
    band_min: float = 0.28
    outer_max: float = 0.08
    """离界行 0.45–0.85 列宽那两条（两列各自的字身位置）的墨比都 ≤ 它。骑线字只占界行两侧，两列本来的字位是空的（朱楓林集 5 册
    卷端 38 格全是 0.00–0.01）；界行上一团墨污、两旁是正常字时（05 册 47 页「于」「剥」之间）这两条有字身（0.44／0.18）。"""
    min_col_w: float = 0.8
    """两列的文字带（`content_x`）都至少这么宽（×ref_w）才看。列窗认错、一列劈成两窄列时（朱楓林集 04 册 23 页 93、69px，ref_w 147），
    劈线穿过字中间，两条都满墨，整列误认骑线；正常列 ≥0.9。"""
    """界行左右两条的墨比都 ≥ 它才算骑线。朱楓林集 01 册：骑线字 8 格 0.33–0.50，其余有字格对最高 0.23（列首／列尾格框线行已剔）。"""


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


def _merge_big_heads(r, img, p, period: float):
    """字头大字并格（`seg/big_head`）：先在整列找大字（笔画横跨中缝、去括线、去居中小字），再把它覆盖的整宽 char 格并成一格。

    返回 (新结果, 并格后的格号表)。新格：kind=char、slot／seam_top 取最上一格，seam_bottom 取最下一格，y 取这些格的并集
    （墨伸出去的一头外延到墨边，被压到的邻格让出：邻格的这一边挪到新边，折线缝作废），order 取最上一格，后面的格读序顺延；
    被并掉的格的切点候选一并去掉。没有可并的格原样返回（同一个对象）。
    """
    import dataclasses

    gray = img if img.ndim == 2 else img.mean(axis=2)
    live = sorted((c for c in r.cells if c.kind != "blank"), key=lambda c: (c.y0, c.x0))
    if len(live) < 2:
        return r, []
    w_full = max(c.x1 - c.x0 for c in live)
    x_lo, x_hi = int(min(c.x0 for c in live)) + 6, int(max(c.x1 for c in live)) - 6
    y_lo, y_hi = int(live[0].y0) + 25, int(live[-1].y1) - 25
    ink = gray < p.ink_threshold
    heads = _big_head.detect_heads(ink, x_lo, x_hi, y_lo, y_hi, period, min_w_frac=p.big_head_min_w,
                                   max_cc_rows=p.big_head_max_rows)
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
    groups.sort(key=lambda g: g[0][0].y0)
    if not groups:
        return r, []
    swap: dict[int, object] = {}                     # id(旧格) → 新格（None＝被并掉）
    heads_slots: list[int] = []
    drop_slots: set[int] = set()
    for cs, y0, y1 in groups:
        top, bot = cs[0], cs[-1]
        # 并出的格沿用有字的那一格（v5 起可能一头是空白格）的格号、读序、kind；v9 起组里可能有夹注 a/b 半格，优先取整宽字格
        base = next((c for c in cs if c.kind not in ("blank", "jiazhu_a", "jiazhu_b")), None) or next(c for c in cs if c.kind != "blank")
        merged = dataclasses.replace(base, y0=float(y0), y1=float(y1), seam_top=top.seam_top, seam_bottom=bot.seam_bottom,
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


#: `RowSegmentParams` 序列化去键表（缺省关的开关不进 dump，没开的书 `params_hash` 与加这些字段之前（v0.4.5）逐位相同，
#: 冻结册升 cv 版本不会被判成「参数变了」报警（D 10-19）；开着时照常进指纹）。
#: 值为假就去键，值是连带一起去掉的键（指纹、版本号一类只在开关开着时才有的）。
_DROP_IF_OFF: dict[str, tuple[str, ...]] = {
    "roster_seal_despeckle": (), "roster_seal_despeckle_near": (), "roster_seal_trim_extra": (), "roster_top_dash": (), "roster_em": (),
    "roster_title_anchor": (), "cover_tpl_dp": ("cover_tpl_cols", "cover_tpl_clean_pitch", "cover_tpl_max_cost", "cover_tpl_max_cell_cost", "cover_tpl_head_cap", "cover_tpl_max_out", "cover_tpl_max_bar", "cover_tpl_shift_margin", "cover_tpl_gain", "cover_tpl_always", "cover_tpl_head"), "layout_prior": ("layout_fingerprint",), "layout_slots_grow": (), "layout_gap_cols_empty": (),
    "layout_title_fit": (), "jiazhu_dense_rows": (), "roster_cols": (), "roster_grid_slots": (), "jiazhu_single_head": (),
    "jiazhu_half_a": (), "nested_note_split": (), "layout_off_pages": (), "big_head": ("big_head_max_rows", "big_head_min_w"), "alt_nojz": (), "alt_cuts": ("alt_cuts_fingerprint",),
    "col_slots": ("col_slots_fingerprint", "col_slots_version"), "alt_cells_first": (), "slots_scale": (), "head_frag_fold": (),
    "alt_k": ("alt_origins", "alt_trigger", "alt_judge"), "layout_off_tol": (), "layout_off_always": (),
    "boundary_net": ("boundary_net_p", "boundary_net_pmin", "boundary_net_swap_padd"), "boundary_net_swap": (), "snap_cut": (),
    "cut_gap_guard": (), "cut_free_seam": (), "cut_gap_keep_glyph": (), "cut_white_row": (),
    "manual_follow_window": (), "cut_glyph_line": (), "adopt_rel": (), "adopt_rel_min": (), "cut_blob_settle": (), "jiazhu_edge_trim": (), "jiazhu_seam_prior": (), "jiazhu_tail_widen": (), "jiazhu_left_solo": (), "page_map_overrides": (),
    "blank_column_bars": (),   # 2026-12-24 改回缺省关（CV0 定）：缺省关不进 dump，同原缺省开的哈希
    "use_dzg_runs_spec": (),
}
#: 缺省开的开关：开着不进 dump。
_DROP_IF_ON = ("layout_raise_box", "layout_tail_empty", "page_map_expect", "frame_edge_rules", "end_band_clamp",
               # 2026-12-21 改缺省开：开着不进 dump／指纹（指纹随之变，不登 code_equiv）；写 false 才进 dump，重建参数不落回缺省开
               "no_table_raise_guard", "thin_strip_fix", "end_ink_absorb", "short_cell_retry", "boundary_net_mixed",
               "jiazhu_wide_guard", "slots_frame_period", "header_ref_flag", "roster_title_dp", "roster_title_dp_guard",
               "forced_jz_net_veto", "straight_seam_ink", "dp_fail_ink_cut")
#: 等于缺省值就去键。
_DROP_IF_DEFAULT: dict[str, object] = {
    "jiazhu_pair_wide_aspect": 0.0, "nested_pair_gate": 0.0, "jiazhu_seam_snap": 0.10, "jiazhu_cut_cost": 0.0, "row_pitch": "uniform",
    "frame_edge_near": 0.2, "cut_judge_scale": 1.0, "jiazhu_cc_min": 500, "jiazhu_span_t": 0.75,
    "body_slots_tol": 0.55, "grid_end_regrow": 60, "manual_nogeom": "refuse", "manual_repage": "refuse",
    "period_frame_check": 0.12, "tall_cell_veto": 1.55, "short_cell_veto": 0.55,
}


class RowSegmentParams(BaseModel):
    n_body_slots: int | None = None      # None = Book.chars_per_line
    n_raised: int = 0                    # 抬头多出的格数；版式先验，raised 不自动推
    ink_threshold: int = 128             # 二值门槛：灰度 < 此值算墨
    min_ink_ratio: float = 0.01          # 格内墨占比（裁紧前的格框上算）低于此判空白格
    raise_tol: float = 2.0               # 格顶高出 border_top 超过这么多像素记 Cell.raised（抬头格）
    detect_jiazhu: bool = True           # 认雙行小注段并拆 a/b（关了整列按正文切）
    only_admitted: bool = True           # 只切过闸的列
    seam_band: int = 20                  # 折线切分走廊半宽；0 = 关（seg/seam.py）
    cut_judge: str = "unet_f64"          # 候选池裁判：unet_f64（双精度、跨 CPU 逐位一致；2026-11-18 起缺省，A22 开关收敛 11-13 定）| unet（单精度，seg/cut_select.py，2026-09-14 起现役）| rule（只用旧规则）
    #                                      | unet_f64：同一判官双精度前向＋双精度缩放，跨 CPU 逐位一致（S9，慢约 4 倍，改产物）
    judge_fingerprint: str = ""          # 裁判权重指纹，自动填（进 Step 指纹：换权重 → Step3 产物自动 stale）
    #: **判官画布缩放上限**（2026-11-18，《脉经》MJ，`seg/cut_select.scale_suffix`）：判官窗口缩到不超过这么多倍才进 U-Net。
    #: 字比判官训练集（字高≈110px）大的书判官会失灵（脉经字高≈156px，escalate 76%），脉经取 0.7。只改判官看到的画布。
    #: 书级参数；1.0＝关（缺省，不进参数哈希；seg check 的 cut_through 同用）。白底靠册配置 ink（cv #1650）。
    cut_judge_scale: float = 1.0
    detect_bottom_bar: bool = True       # 列里还躺着下版框线时下界改用它（row_boundaries.find_bottom_frame_bar）
    #: **职名页分支**（overview#450，S4，2026-10-06）：列在这里的页不走固定格数 DP，改走
    #: `impl/keben/roster_segment`（不定字数、二维递归切）。默认空 = 关，别的书别的页产物逐字节不变。
    #: 只在册配置里点名开（`params: {row_segment: {roster_pages: ["89-132"]}}`），不自动判页型——
    #: 闸1 判不出职名页（见 row_segment_gate 模块头 L0u 一节），点名是人定的。
    roster_pages: list[int | str] = []
    #: **按列的职名列**（2026-11-19，《脉经》）：`{页: [列号…]}`，点名的列走职名页分支（不定字数、不定字高），
    #: 本页其余列照正文切。正文页里夹一两列职名（《脉经》各卷卷端「朝散大夫……臣林億等類次」25 字挤在 20 格的列里）时用；
    #: 整页都是职名用 `roster_pages`。册配置里写 `page_kinds: {roster_cols: {11: [2]}}`（`core/page_kinds.py` 翻成本参数）。
    #: 只有一两列量不出全页「臣」行，字形库细切（`roster_glyph_refine`）改把整列当官衔区。缺省空，空时不进参数 dump。
    roster_cols: dict[int, list[int | str]] = {}
    #: **职名列按格网位置编号**（Sheldon 2026-11-19，ZM 转；殿本 vol01 职名页 87–130）：职名分支切出的字不再按字连续编号，
    #: 改按格网位置编——列首、字间空着的格都占号（`impl/keben/roster_segment.grid_slots`）：大字按版框内 `chars_per_line`
    #: 等分的格；雙行小字一格一字的按格网，比格密的（vol01 p88）按本段字距，左行比右行低一字就从下一号起。号严格递增、
    #: 尽量不超过格数；字比格多收不回的列打 `roster_slot_overflow`。只套书职名实现有 `grid_slots` 的书生效（史記写本没有）。
    #: False（缺省）＝照旧按字连续编号，产物逐字节不变、不进参数 dump。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只对套书职名实现有 `grid_slots` 的书生效（殿本 keben roster；史記写本 wenben 没有），按殿本职名页的格网号编；放殿本（keben 套书）书层，别的套书开了无效。**
    roster_grid_slots: bool = False
    #: **列端虚线残段记空白**（overview#376 后续，2026-10-07）：缺省关，关时产物逐字节不变。开了以后，
    #: 首格/末格/抬头格里墨的外接框竖向 ≤ `dash_h_frac`×period 且横向 ≤ `dash_w_frac`×列宽的，kind 记 `blank`
    #: 而不是没字的 `char`。阈值未经真图标定（云端没有原图），先按 S2 实测「虚线跨度 ≤29 行 ≈ 0.25 period」取。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：殿本 cut-2d A/B 有反例：01:179:6 把真列尾字当虚线残段记空（col_exact 0.9938→0.9907）；阈值未经真图标定，不能开。**
    dash_blank: bool = False
    dash_h_frac: float = 0.3             # dash_blank：墨外接框竖向 ≤ 此值×period 才算虚线残段
    dash_w_frac: float = 0.25            # dash_blank：墨外接框横向 ≤ 此值×列宽才算虚线残段
    #: 职名页密排段**按本书字形库重切**（overview#450，2026-10-07，`impl/keben/roster_glyph`）：
    #: 压扁粘连字几何上数不准字数，拿库里刻例比相似度定切法。默认关；开了才读库、才填指纹。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要读本书字形库（glyph.db），开了才读库、才填指纹；字形库因书而异，未建库的书开了无意义，按书层开（殿本职名页）。**
    roster_glyph_refine: bool = False
    roster_glyph_db: str = ""            # 空 = 工作区 output/glyph.db（core.workspace.glyph_db_path）
    roster_glyph_fingerprint: str = ""   # 库内容指纹，开关开着时自动填；soft：库变只记漂移不判过期（同 glyph_match）
    #: 本册格级钉子（manual-cells）的内容指纹，有钉子时 `book_params` 自动填；soft：钉子推了只报漂移（`guji status` 的 drift），
    #: 不判过期——钉子生效要交单从 row_segment 重跑涉及页（A22 F1 方案 A，2026-11-10）
    manual_cells_fingerprint: str = ""
    #: 并行时单 worker 的内存预算（GB，只管开几个进程；`core/parallel.effective_jobs`）。None＝按 parallel 登记值（缺省 1.5）／环境变量。
    #: 大页书（全唐文约 4 GB）在书层 `params.row_segment.mem_gb: 4` 保住；执行机多书混跑，所以不靠环境变量。path_params：不进指纹。
    #: 只调大不调小，除非实测单 worker 峰值（perf 的 peak_rss_mb）：填太小会并行过多 OOM（CV4 12-08）。
    mem_gb: float | None = None
    straddle_merge: StraddleMergeParams | None = None
    """骑线字合一格（CV2 2026-11-28，朱楓林集 MBJ 报）：卷端「新安」「裔孫」写在两列之间的界行上（界行在此断开），
    照界行切每字劈成左右两半。开了（写 `{}` 用缺省判据）就按 `straddle_pairs` 认出这种格对，合成一格放进右列（先读的那列）
    对应格位、左列那格记空（`_apply_straddle`，用户 11-27 定）；Step4 在原图上裁整字字块。人定的列不动。缺省 None＝关，不进 dump。"""
    #: 职名页按整理本字数重切（史記文淵閣本，`books/shiji_wyg/roster_segment.refit_column`）：殆知阁源记录目录
    #: （放 0243.jsonl 等，如 `daizhige`）与页钉位表（语料目录下的名字，同 align_ref.page_pins）。两个都给才开；只有实现了 `page_ref_lines` 的套书用得上，
    #: 殿本的职名页实现不认，关时产物逐字节不变。
    roster_ref_corpus: str = ""
    roster_ref_pins: str = ""            # 职名页按整理本重切的页钉位表（语料目录下的名字），与 roster_ref_corpus 都给才开
    roster_ref_fingerprint: str = ""     # 两个文件的内容指纹，开着时自动填
    #: **大印下的卷端标题列去印点后照样按整理本字数切**（史記文淵閣本 2026-11-02）：卷首页大印压着卷题、撰者行，
    #: 原先这些列整列不改（印泥斑点按字数重切会被切成字），格网乱切、机器给不出字，01–10 册约 220 格送审。
    #: 印泥在二值图上是细碎墨点，字是成片笔画：列图墨先做 k×k 开运算（k＝本值，像素），留下的墨就是字，
    #: 再走职名分支按整理本字数切，印里的块不再丢。0＝关（原样不改，产物逐字节不变）。只对 `header_cols` 认得的列生效。
    roster_seal_despeckle: int = 0
    #: 去印点时字的零碎笔画「离主干多近算字」的半径（占列宽比例），按页按列点名：`{页: {列: 比例}}`，没点名的列照旧 0.15。
    #: 字右半的细笔画离左边主干超过 0.15 列宽就被当印泥抹掉（史記 19／23／25／29 册 p2 第 3 列「撰」右半「巽」被削，
    #: 框只剩左半）；点名放到 0.3 能留住。**不做成整书统一值**：印泥重的列放大半径会把印泥点并进字框（02 册 p2 c4、19 册 p2 c2 实测框被噪点撑大）。
    #: 空（缺省）＝不改，不进参数 dump、产物逐字节不变。只在 `roster_seal_despeckle` 开着时有用。
    roster_seal_despeckle_near: dict[int, dict[int, float]] = {}
    #: **去印点列多切的残点格先去掉**（史記文淵閣本 2026-11-03）：格数比整理本字数多、多出不超过本值时，去掉墨最少的
    #: 那几格（须都不到全列格墨中位的一半，否则不动）再过闸；02/04/06 册 p2「漢太史令司馬遷撰」8 字切成 9–12 格。
    #: 0（缺省）＝不去，产物逐字节不变、不进参数 dump。只在 `roster_seal_despeckle` 开着时有用。
    roster_seal_trim_extra: int = 0
    #: **题列顶上的断续版框残渣抹掉**（史記文淵閣本 2026-11-02，目錄页题列）：目錄页的上版框是双线、内线断续，
    #: 列图顶端（y≈15–21）留一小截（实测 13×6），与首字隔 20 行空白，`header_cols` 走职名分支时被并进首字，
    #: 整列格位上移（p87 c2「史記卷十一」首格 y0 落在残渣上，5 格全偏，机器读成「中禽蜚全一」）。
    #: True＝职名分支准备墨时多抹列图上端 5% 内、高 ≤ 8 行、与下块墨隔 ≥ 12 行的第一块墨。只套书实现了 `top_dash` 的
    #: 书（史記 books/shiji_wyg）用得上；False（缺省）＝不抹，产物逐字节不变，也不进参数 dump。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只有 wenben 套书职名实现（史記文渊阁写本）有 `top_dash` 参数；keben 套书的 segment_roster_page 没有，开了直接 TypeError（殿本职名页实测）。放文渊阁组层（已开）。**
    roster_top_dash: bool = False
    #: **题署列碎块并字修复**（汉书文淵閣本 01 册，CV2 2026-12-03）：整理本这一列字数已知，几何块数碰巧等于字数、
    #: 实则碎块并字（65:2「列傳第二十二」：「二」上横单成一块、下一块拿了「二」下横＋「十」）时，
    #: 按整理本这一位的字估块高下限，低于下限的块并进邻块再劈最高块补回块数（`roster_segment._fix_fragments`）。
    #: 只对走职名分支且给了整理本的列生效、只套书实现了 `frag_fix` 的书（写本组 `impl/wenben`），没配 `roster_pages` 的书不走这条路。
    #: 缺省开（12-03 CV2，CV0／总管定）：没写键的书、写 true 的书指纹与关着时相同（算指纹时去键）；写 false 关掉的书普通 dump 留着，重建参数时不落回缺省开。
    roster_frag_fix: bool = True
    #: **题名列粘连带按整理本字数重切**（后汉书文淵閣本，CV2 2026-12-12，WYG 旗列 AI 全看）：整理本这一列是单段普通字（「後漢書卷三」），
    #: 几何块数碰巧等于字数，但块里有「密排粘连带匀切」猜出来的（dense_guess）：後、漢、書上半聿粘成一带被匀切成两块、書下半「日」自成一块——
    #: 五块对五字，其实是 後漢｜聿｜日｜卷｜三 错位（「書」被劈成上下两框，至少 15 册）。开着时这类列按整理本字数全列一次 DP 重切
    #: （`roster_segment.refit_column` dense_refit，段长近匀、切点落白缝）。只套书实现了 `dense_refit` 的书（写本组 `impl/wenben`）、
    #: 只对给了整理本的列生效。缺省开：没写键的书、写 true 的书指纹与关着时相同（算指纹时去键）；写 false 关掉的书普通 dump 留着。
    roster_dense_refit: bool = True
    #: **题名列按字形期望高 DP 重切**（后汉书文淵閣本册09 卷首「後漢書卷三十六」，CV2 2026-12-15，WYG 第2批点检：「書」被劈成「聿｜日」，
    #: 块数对字数但切线落在字内）：整理本这一列是单段普通字、块数＝字数（又不是 dense_guess）时，按整理本字数全列 DP 重切
    #: （切线处行墨低＋块高偏离字形期望的平方罚，「一二三十」期望矮），新切法代价比现切法低 15% 才采用。只对走职名分支且给了整理本的列生效。
    #: **题名列按列生效**（2026-12-15 起，同一开关）：开着时，卷端题名列的认法放宽（`header_cols(loose)`）——卷末「卷N考證」题、
    #: 「志第一律歴上」「列傳第六十六循吏」这类篇名后接题材的行、不跟在卷题后的单独篇名行也按列走职名分支（不用写 `page_kinds.roster`，
    #: 后者会整页只切题名、丢正文）；新认的列只在格网切的格数≠整理本字数时才换。题名列切出的格数≠整理本字数时，重切一次不丢
    #: 「落在印里的块」（印章定位框过大会把整列题名当印文丢光），恰好＝字数才采用。要整理本（`roster_ref_corpus`＋`roster_ref_pins`），
    #: 书层 `roster_title_anchor` 写书名正则（后汉书「後漢書」，汉书「前漢書」）。
    #: 缺省关，关时不进参数 dump、产物逐字节不变。
    roster_title_dp: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: `roster_title_dp` 的护栏（2026-12-17 CV2）：DP 新切线处行墨比现切法同序号切线高 0.05 以上就不换（史記 42:82:1「欽定四庫全書」
    #: 「四」本来就矮，等高先验把线拉进字身）。缺省关、不进参数 dump，已开 roster_title_dp 的册行为不变；要护栏的页按页开（page_switches）。
    roster_title_dp_guard: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: 职名分支的字身 em 固定值（px，0＝按本页孤立大字量）。版首混合页（汉书每册 p2：右 5 列题名、左边正文）只点名几列走职名分支时，
    #: 全页量 em 会量错（列 1、2、5 切出 0 格），题名字号＝格高，写 period 近似值。只在 `roster_cols` 点名的列用。缺省 0 不进参数 dump。
    roster_em: float = 0.0
    #: **题列把整理本整行记进列旗**（史記文淵閣本 2026-11-02，目錄页题列）：整理本这一列是题列套语（`史記卷N`、`X第N[篇名]`）的列（不论走格网切还是职名分支），
    #: 列级 flags 追加 `header_ref:<整理本这一行>`，供 `seed_admit.lane_header_formula` 按整行套语放行。
    #: False（缺省）＝不加，产物逐字节不变，也不进参数 dump。
    header_ref_flag: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: **卷题锚点的书名一段**（写本组共用实现 `impl/wenben`，CV2 2026-11-29）：正则片段，卷端标题列按参校本整列为
    #: 「<书名>卷N」认（`roster_segment.header_cols`），`header_ref_flag` 的题列套语也按它认「<书名>卷N」。
    #: 如汉书写 `前漢書`。空（缺省）＝史記的写法（锚点 `史[記訖紀][卷巻]N`、套语 `史記卷N`），产物逐字节不变、不进参数 dump。
    #: 书独有的数据，组配置里不许写（`core/book_config.FORBIDDEN_GROUP_PARAMS`）。
    roster_title_anchor: str = ""
    #: **卷首页题列字形模板 DP**（WYG P0-D，2026-12，`impl/wenben/tpl_dp`、`_cover_tpl`）：卷首叶（参校本有「欽定四庫全書」题列）前 `cover_tpl_cols` 列
    #: 若压着印泥（与印章产物的框相交）、参校本字串已知，格网切会把印泥当字、字切碎并格；开了就按参校字在字形库里的模板
    #: 在列 y 轴上做 DP（窗数＝字数）改切这些列。守卫：字距疏的干净列不动、首尾格夹到 1.4em、对位代价闸不过退回原切法。
    #: 要整理本（`roster_ref_corpus`／`roster_ref_pins`）与字形库（`roster_glyph_db`，空＝工作区库；指纹自动填）。缺省关、不进参数 dump。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：卷首题列 DP：要参校本（整理本）与字形库做模板，没有参校本的书开了无输入；放文渊阁组层（已开），别的书没有参校本。**
    cover_tpl_dp: bool = False
    cover_tpl_cols: int = 5                # 只做卷首叶前几列（大字题名／撰注者列）
    cover_tpl_head: str = "欽定四庫全書"      # 卷首叶页型：参校本该页某列整列以此开头（参校本半叶头）
    cover_tpl_clean_pitch: float = 1.45    # 列内墨跨度/字数 > 此 × em ＝ 干净稀疏列，不用
    cover_tpl_max_cost: float = 0.85       # 平均窗代价上限，超了退回原切法
    cover_tpl_max_cell_cost: float = 0.95  # 单字窗代价上限
    cover_tpl_head_cap: float = 1.4        # 首尾格高上限 / em
    cover_tpl_max_out: float = 0.25        # 首窗之上／末窗之下「字的笔画块」墨量占比上限（印泥碎点不算），超了＝窗漏掉列首／列尾真字；只对 ≥8 字的列用（大字短题名列印泥大斑块会把它拉到 0.2–0.6）
    cover_tpl_max_bar: float = 8.0         # 列里有高于 此×em 的细长竖条连通块（好列也有 3 字身高的窄印泥条，汉书 40:2:1 3.12，三国志 08:9:1 的版框黑条 16）（宽 <0.5em，版框／界行残条，`tpl_dp.thin_bar`）＝窗会落在竖条上、不是字，不用；0＝不查
    cover_tpl_shift_margin: float = 0.03   # 邻列参校字串的平均代价比本列低这么多＝参校本错了一列，不用
    cover_tpl_gain: float = 0.05           # DP 的平均窗代价比格网切的低这么多才换（格网切格数≠字数视为更差）；谁更解释本列的墨谁赢
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：试验开关（DP 过守卫就换、不比格网代价），无金标，不开。**
    cover_tpl_always: bool = False         # True＝DP 过了其余守卫就换，不比格网切的代价（试验）
    @model_validator(mode="before")
    @classmethod
    def _retired_switches(cls, data):
        """搬进书级代码的旧开关（`_RETIRED`）：读进来就丢掉；写着 true 而本工作区书级代码没接手就报错。"""
        if not isinstance(data, dict) or not any(k in data for k in _RETIRED):
            return data
        on = [k for k in _RETIRED if data.get(k)]
        if on:
            from ..core.seg_set import _book_code
            bc = _book_code()
            have = bc.overrides if bc is not None else {}
            miss = [k for k in on if _RETIRED[k] not in have]
            if miss:
                mods = sorted({_RETIRED[k].rsplit(".", 1)[1] for k in miss})
                raise ValueError(f"row_segment 开关 {miss} 已搬进书级代码（cv 2026-11-10）：本工作区 code/ 要覆盖 "
                                 f"{['keben.' + m for m in mods]}（史記升到书仓 k2 起），或者从书配置删掉这几行")
        return {k: v for k, v in data.items() if k not in _RETIRED}

    #: **逐列格位先验**（2026-10-19，`doc/research/切分现状梳理与新方向-2026-10-19.md` §六）：逐列格位表的路径
    #: （`scripts/dzg_layout.py` 由 daizhige 逐列本生成；相对工作区根或绝对路径）。空 = 关，关时产物逐字节不变。
    #: 开了以后，表里有的列（带任何人裁的列不碰——人裁按格号记，抬头级数一改格号就错位）：①抬头级数按表定
    #: （覆盖闸的 hint）；②DP 逐格软罚分——表说有字的格切成空、表说空的格切出字都付代价（`row_boundaries.slot_mask`）；
    #: ③两半都有字的夹注格走 `forced_jiazhu`、正文格走 `forced_main`；只有一半有字的
    #: 夹注格（段尾奇数字、行内空格）不强制，交给现有判据与段端收编。殿本十册离线：普通正文页逐格全对 95.76% → 98.51%，劈字 19 → 0，
    #: 改坏 4 列。只对有逐列本的书有意义。2026-10-22 起缺省开（Sheldon：开关默认开、不再每册设）：缺省路径
    #: `DEFAULT_LAYOUT` 在本工作区不存在（没有逐列本的书）就当关；书 yaml 写了别的路径而表不存在照旧报错。
    #: 要关：书 yaml `params: {row_segment: {layout_prior: ""}}`。
    #: **按页关格位表**（2026-12-15 CV2，汉书 13/11/06：整册去表有的页变好、有的页变差〔06 整册去表 419→832〕）：列在这里的页码不套逐列格位表
    #: （该页纯几何切、不带 slot_mask／forced_jiazhu，与表里没有这一页同），别的页照旧。册层 yaml 写，页码是本册页号。空＝关（缺省，不进参数哈希，关时逐字节不变）。
    layout_off_pages: list[int] = []
    #: **无表列的抬头余量自检**（2026-12-16 CV2，三国志14 p72/136 等去表页，GUJI-792）：没有格位表的列，抬头级数取闸的 `n_raised_hint`（墨跨度装得下几个字），
    #: 版面字距比页周期略大的整页（21 字列量成 22）会多给一个抬头格，DP 把中间某个字劈成两格（首格编 -1、「作」被劈成 60px＋95px）。
    #: 开着：这种列再按 `n_raised`（页级参数）切一遍，抬头版切出的「矮碎格」（高 < 0.6 个周期）比不抬头版多、且不抬头版没有劈字／挤字更多时取不抬头版，打旗
    #: `no_table_raise_off`。只动无表列；真抬头列（抬头版没有矮碎格）不动。缺省关，不进参数哈希。
    no_table_raise_guard: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    layout_prior: str = DEFAULT_LAYOUT
    layout_fingerprint: str = ""         # 表内容 sha，开关开着时自动填（表一改 → Step3 判过期）
    #: **启用殆知阁无损格位细节（`half_a`/`half_b`/`runs_spec`）**（Stage 2，缺省关）：
    #: 保留小注半格左右侧别（`half_a_notes`/`half_b_notes`），密排小注按精确 `(n_a, n_b)` 切分（`note_run_counts`）。
    #: False（缺省）＝不进参数 dump、缓存与产物逐字节不变。
    use_dzg_runs_spec: bool = False
    #: **格位表的格数大于版式行数时按表放宽**（2026-11-02，史記文淵閣本）：`n_body_slots` 取自 `chars_per_line`（21），
    #: 但雙行小注的列常排 22–24 行（小字行距比大字小），逐列格位表（daizhige）按实际行数记 22–24 个格位；
    #: 切分被卡在 21 格，最末几格被并成一个超高格，字整列少读（史記 01–10 册正文待审里约 140 格因此没有整理本字）。
    #: 开着时命中表的列 `n_body_slots` 取 max(原值, 表里最大格位)。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要逐列格位表（daizhige 整理本字数表）才起作用，表是文渊阁（史記、汉书）才有；放文渊阁组层（已开）。**
    layout_slots_grow: bool = False
    #: **表里本页两列之间缺的列当整列空**（2026-11-03，史記文淵閣本）：表只记有字的列；缺省只把本页最后一列表行
    #: 之后的列当整列空（卷末空列）。史記卷末叶的卷尾题另占末列、表里有，正文与卷尾题之间的空列就成了「夹在中间、
    #: 表里没有」，被当「无表」照墨切，压在上面的大印印泥切成一串字（vol05 p85、vol08 p119，整理本全无字，
    #: 第 3 轮待审 34 格）。开着时这种列给「整列空」表行，列端记空（`_blank_frame_junk`）按越界墨／印框记空。
    #: 只在表确是逐页按整理本全列生成（缺列＝整理本这列没字）的书开。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：同 layout_slots_grow：要逐列格位表；放文渊阁组层（已开）。**
    layout_gap_cols_empty: bool = False
    #: **闸认出抬头框而表记得更低时，加一张「表按闸级数重编格号」的候选格网**（2026-11-05，殿本 A22）：daizhige 逐列本有的抬头列
    #: 首字记在 0 号起格（不抬头），border_detect 却在版框上沿认出了这一列的抬头框（`head_raise_inner_y`）。原有的「闸抬头」候选
    #: 只改抬头级数、表的格号不动，抬头字落在表说空的 -1 号格、列末表说有字的格是空的，违表 2 格，输给不抬头的表格网——首字整个
    #: 落在列窗上沿外丢掉（vol45 p18 c4「聖」、vol56 p146 c5「特」），或格网整体上移一格（vol28 p14 c4、vol40 p48 c7）。
    #: 开着时再出一张候选：表的字按先后不动、整体挪到闸的级数（同人裁抬头 `_reraise`），照样打分；四项打分不比原表差就选它
    #: （抬头框是图上量的，表的起格是抄的）。只认真抬头框（`_raise_box_real`）、表首字顶格的列。
    #: 1.46 起缺省开（用户 11-05：抬头很常见，各书都要认到）；True＝开（缺省，不进参数哈希），书级可关。
    layout_raise_box: bool = True
    #: **表外的末几列不当整列空**（2026-11-03，全唐文）：缺省把本页最后一列表行之后的列当卷末整列空。全唐文的表
    #: （guji-manager make_qtw_layout.py）由现切分＋参照字数生成，空列已明写 `slots: []`；字数配不上的列只是不出行，
    #: 落在页末就被当整列空，满列 22 字全按「违表」打分、DP 被掩码推着走，格高忽高忽矮（15p123 c8 一格 314、
    #: 上下两格 143/139；r6 全书 143 列、2,283 字）。关掉时这种列照「无表」切。只在表明写空列的书关。
    #: 书级开关；True＝开（缺省，不进参数哈希）。
    layout_tail_empty: bool = True
    #: **书名列按本列字距排格网**（2026-11-08，殿本 A22，Sheldon 定书名列专修）：格位表说这一列是「书名＋双行小注」
    #: （表的格连成一段、小注／半格在段尾，`_title_run`），书名大字与小注行常不落整页格网——vol88 p129 c9 十二行只占
    #: 10.5 格（行距 ≈0.87 格），DP 与等距格网都劈字、小注首行没拆。开着时多出一张候选：按本列墨的起止把表的那一段
    #: 等分（本列字距），段前段后照页级格高排，格线就近落缝（`_title_fit_bounds`）；照常打分，只在坏格数严格更少时胜出。
    #: 书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：针对殿本小注书名大字（表的格连成一段），只在坏格数严格更少时胜出，别的书未量；放殿本（keben）书层，不缺省开。**
    layout_title_fit: bool = False
    #: **雙行小注两行各切**（2026-11-03，史記文淵閣本写本）：连着的夹注段里 a、b 两行各在自己的墨投影上挑格线
    #: （`seg/seam.fit_row_cuts`），段两端仍是共用格线。写本两行各写各的、会错开半格，共用格线时一行被拦腰切
    #: （02:12:6「州上洛縣」、08:11:8「邑侯」）。格号不变，a、b 的 y0/y1 可以不同；只在挑定格网后的最终那遍切用，
    #: 不影响挑格网。**2026-12-06 改缺省开**（CV0 开关审计，CV2 A/B）：殿本 01 册 cut-2d（323 列）、全唐文 12 册 cut-2d（445 列）开／关 好转 0 变坏 0；
    #: 关着（书层写 false）只在算指纹时去键，普通 dump 留关值；没写键的书指纹与改前相同，书层显式写 true 的书指纹仍带键。
    jiazhu_rows: bool = True
    #: **雙行小注密排分行**（2026-12-03 CV2，脉经；要 `jiazhu_rows`）：少数密排小注小字只有大字格距的 0.5–0.9，一段每行字数
    #: 多于段占的大字格数（脉经册 1 p13 c5／c8／c11、p15 c5）。开了就对每个雙行小注段两行一起判（`jiazhu_split.dense_rows`）：
    #: 按大字格数切得规整（切线不压墨、格高都在均高 ±12% 内）＝与大字同距，照旧；不同距才在密排字距对应的字数里挑代价
    #: 最小的，另一行跟着按密排切（字数 ±1）。切过的列照旧挂列旗 `jiazhu_row_split+N`、段后格号顺延。开着时不再调书级
    #: `jiazhu_step.row_split`（脉经书仓原钩子没有「照旧」这个候选，人核过的 8 列错 7 列）。书级开关；False＝关（缺省，不进参数哈希）。
    jiazhu_dense_rows: bool = False  # 缺省关（12-21 曾缺省开，12-22 退回：史記 42:93:4「神農」、朱楓林集 01:9:6 正常小注被多切一行）；密排小注的书在书层写 true
    #: **笔画分离字被切成细条**（2026-12-09 CV2，汉书 01 p53:5「二」、p58:3「三」）：几道横画之间的空隙比字间空隙还宽，格线落在笔画间隙，
    #: 一格只有前一两笔（高不到半个字高）。开了就在整页切完后（人钉之前）逐列看相邻两个正文字格：有一格矮于列内字格高中位数的 0.43 倍，
    #: 且换到范围内别的「整行无墨」空隙后两格高都 ≥0.4 倍中位数、与中位数的偏差和降到原来的 0.85 倍以内，就把格线挪过去。
    #: 只挪格线、不增减格（职名列的格号照旧）；两格 x 取并集，打列旗 `thin_strip_fix`。人钉格不动。书级开关；False＝关（缺省，不进参数哈希）。
    thin_strip_fix: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: 列首／列尾格被截字吸收（2026-12-21，WYG 汉书02线 P0-B；2026-12-21 起缺省开）：首格上边外／尾格下边外紧邻的连续墨 e ≥ 0.4×格高、
    #: 延框后格高 ≤ 1.25 个字距 → 框边外延 e+3；延框会超 1.25 个字距（框外是整字，漏格）→ 只打列旗 `end_overrun:head|tail`。
    #: 判据与数字见 `seg.end_absorb`（汉书 30 列、后汉书 68 列、三国志 52 列手钉上量的）。人钉列不经此处。书级／组级开关。
    end_ink_absorb: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: 整列人钉没记列图几何底（`column_basis.geom`）时重切怎么办：refuse（缺省）＝拒切本页并列出（书／页／列）清单；allow＝照原坐标套（旧行为，列图变了钉框会在页面上漂）。
    #: 起因：史記 19／23／25／29 册 p2 的 7 条老钉重切后漂 6–35px（2026-12-06）。补 geom 用 `scripts/pins_geom_backfill.py`（不自动补）。
    manual_nogeom: str = "refuse"
    #: 整列人钉写入时的页图宽（`geom.page_w`）与现行页图宽不一样＝这页的页图重裁过（拆页中缝／外侧框扩边，2026-12-22 汉书 23、13 的 57 个半叶）：
    #: 钉子的页坐标和现行页图不在同一个坐标系，裁掉的那一侧差多少列宽从钉子里看不出来，换算会把钉子平移约一列宽、换算后常常还落在同号窗内
    #: （汉书 23 p6、13 p33 漏拦）。refuse（缺省）＝拒切本页并列出 书:页:列，须按新页图迁钉（geom 平移到新图、列号改过去）；
    #: allow＝照旧换算（只在确认钉子仍准、或临时重放对照时用）。缺省等于旧代码时不进参数哈希。
    manual_repage: str = "refuse"
    #: 钉子换算到新列窗后，贴着旧列窗边的格跟着新窗边走（CV2 2026-12-21，脉经 2:18:2:8b，MJ 报）。钉子画在旧列窗里，最外侧的格（夹注左行 b 的左沿、
    #: 右行 a 的右沿、整宽格两沿）x 贴着旧窗边；后来 `column_warp.edge_expand` 把窗放宽，钉子经原图换算后仍停在旧窗边，越过界行的偏旁（「以」左半）
    #: 不在任何钉格里、被钉格拦腰截掉。开了：贴窗边（容差 5% 钉子总宽）的格外沿放到新窗内容边（只外放、不收）。缺省关＝旧行为，不进参数哈希；
    #: 只影响打了 `manual_cells_remapped` 的列。
    manual_follow_window: bool = False
    #: 原 `jiazhu_free_split`（雙行小注两行字数可不等）、`jiazhu_step_split`（雙行小注逐步切）两个书级开关 2026-11-10
    #: 搬进书级代码：缺省实现 `impl/keben/jiazhu_step`（什么都不做），史記书仓 `code/jiazhu_step.py` 覆盖。见 `_RETIRED`。
    #: **一行就完的雙行小注**（2026-11-04，全唐文）：「闕一字」这类小注头一行「字｜闕」并排、第二行只有右半「一」，
    #: 夹注判据要连着两行量得出缝，整段落空，两字挤进一个整宽正文格（r9b 字形线退回 8 格）。开了就补认这种段
    #: （`jiazhu_split.single_row_heads`）。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要本书书仓 code/ 覆盖 keben.row_hooks 给出 jiazhu_heads，只全唐文（seg_set: quantangwen）有；放全唐文书层。**
    jiazhu_single_head: bool = False
    #: **只有右半的夹注格整字发右半**（2026-11-05，全唐文 S3）：格位表 `half`（只有右半有字）的格一律发 `jiazhu_a`，
    #: 左缘放宽到压着右半的连通块最左；段尾奇数字居中跨缝时不再被缝劈开、也不再按墨多发成左半（012:186:9:11「篇」、
    #: 013:147:8:21「二」）。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：要本书书仓 code/ 覆盖 keben.row_hooks 给出 half_a_left，只全唐文有；放全唐文书层。**
    jiazhu_half_a: bool = False
    #: **行距是否按等距格网强制**（2026-11-03，史記文淵閣本）：`uniform`（缺省，殿本：格高一致强制，等距格网坏格不多于
    #: 别的格网就取它，1.44 #852）／`free`（写本：字距随手写，等距格网只作候选之一、与表格网／闸格网／无先验格网按
    #: 坏格、劈字、格高不匀、穿字一起比，不优先）。史記开 uniform 时，高字（「者」「陽」）下半截被等距格线切给下一格，
    #: 下一格的字块带着上字的笔画碎片（用户 2026-11-03 人审表）。大印下的列仍取等距格网（`_under_stain`，与本开关无关）。
    #: 书级；`uniform`＝缺省，不进参数哈希。
    row_pitch: Literal["uniform", "free"] = "uniform"
    #: **无先验格网（`layout_off`）的违表容差**（2026-11-26，CV2；全唐文 060:3:3）：格位表与图对不上时（表 22 格、列里 14 字加空白），
    #: 无先验格网的违表格数天然多，原先要「违表＋劈字」严格不多于按表的格网才选得上——刀刃：版面换三段竖线后 period 206→205，
    #: 按表格网少违一格（7 对 8），无先验格网落选，下半格线错位多出空格。开着时：无先验格网违表＋劈字不多于中选格网 `layout_off_tol`
    #: 格以内、且劈字、格高不匀、穿字（逐项按序比）严格更好，就改取它。书级；0＝关（缺省，不进参数哈希）。
    layout_off_tol: int = 0
    #: **高格硬否决**（2026-12-17，CV2，批 B 格高均匀；汉书 13:33:2）：>0（格距倍数，建议 1.5）时，表格先验选出的格网里有正文大字格
    #: （非夹注、非抬头）高过它×格距、而无先验格网没有这样的高格 → 改取无先验格网（表漏字，末格吞几个字）。0＝关、不进参数 dump、产物逐字节不变。
    tall_cell_veto: float = 1.55
    #: **矮格硬否决**（同上，批 B 格高；2026-12-21 起缺省开 0.55，0＝关）：>0（格距倍数）时，中选格网里有列内（非首尾）正文大字格矮过它×格距（并格、劈格），而无先验格网矮格更少、没有高格 → 改取无先验格网。
    short_cell_veto: float = 0.55
    #: **页周期×格数对账**（2026-12-17，CV2，批 B 格高①；汉书13 p89 页周期锁在 70、各列版框高 2542/21＝121；2026-12-21 起缺省开 0.12，0＝关）：
    #: 本页各列「版框高÷n_body_slots」的中位数与页周期差超过它、且各列这个值彼此一致（极差 <10%）→ 页周期改用中位数。
    period_frame_check: float = 0.12
    #: **无先验格网总出场**（2026-11-27，CV2；全唐文开 `border_detect.vline_track` 后）：缺省只有现有候选格网个个都劈字
    #: （`_split_chars` ≥1）时才试无先验格网（`layout_off`）。劈字只数高 0.3–1.5 格的连通体，多块拼成的字（碑、百、於）被按表
    #: 多切一格数不出来，竖线跟踪让 period 动 1–3px 后按表格网劈字数掉到 0，无先验格网连出场都没有（039 31:9、055 49:1、
    #: 067 64:6）。开时总试，出场后仍按原条件（字数比表少、格高不更不匀）入候选，选不选照旧按打分（配 `layout_off_tol`）。
    #: 书级；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：全唐文竖线跟踪后 period 动 1–3px 才需要，针对全唐文版式，别的书未量；放全唐文书层。**
    layout_off_always: bool = False
    #: **列端框线格的贴框距离**（2026-11-27，CV2；全唐文开 `border_detect.vline_track` 后）：列端格「只有版框线」
    #: （`seg/profile.frame_only_edge_cells`）要求格里的墨全落在离上／下版框线这么多格高以内。全唐文上框粗条下隔 25–40px
    #: 一道细线，列图上细线离 border_top 正在 0.2 格高（约 40px）的刀刃上：竖线跟踪让 period 动 1–3px，046 47:4、55:7、
    #: 57:2、80:1 等首格细线就从「记空」翻成「字」（frame_line 字进 char_index）。书级；0.2＝缺省（不进参数哈希）。
    frame_edge_near: float = 0.2
    #: **列端版框带按形状认**（GUJI-792，2026-12-15，CV2）：列端格里每个有墨的行都是贯穿内容窗口的线行（粗条／细线／虚线），
    #: 不管离版框线多远都记空（`seg/profile.frame_only_edge_cells(rules=True)`）。三国志文渊阁本下版框是虚线内框＋两道粗条＋外细线，
    #: 没配格位表的页（`layout_off_pages` 去表页）border_bottom 落在最外，整块框带被切成第 22 格当字（册 13 末格 seg_defect 61 列）。
    #: 与 `frame_edge_near` 判据取并集，只会多记空。缺省开（不进参数 dump）；False＝关（回旧判据）。
    frame_edge_rules: bool = True
    #: **列端有字格的格线夹出版框粗条**（GUJI-792，2026-12-16，CV2；全上古文 T8「末界落黑边带」14 列）：末（首）格里有字、但格下（上）沿
    #: 越进了版框粗条里（border_bottom 落在最外），行切线画在黑边带中。把那条线夹到粗条内缘（`seg/profile.end_band_edge`）：只改行线，
    #: 字框本来就被 cell_shrink 削在条外。缺省开（不进参数 dump）；False＝关。
    end_band_clamp: bool = True
    #: **短格重试**（批 B T4，2026-12-17，CV2；全上古文 10 页约 38 列；2026-12-21 起缺省开）：版框装不下 n 个字高（框高 < n−0.2 个字高）、列又是按 n 格硬切的
    #: （册配置 `body_slots_tol` 写得很负、或表给了 n 格）时，DP 会为凑格数把一个字劈成两个矮格（<RAISE_GUARD_FRAG 个字高）。
    #: 这种列改按 n−1 格再切一次，只在「矮格更少、劈字不增、没有并出整格以上的高格」时采用。只管正文大字列（无雙行小注、无人裁、无表）。
    short_cell_retry: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: **字间界线判官**（2026-11-26，CV2；`impl/keben/boundary_net`）：`models/<名>/model.pt` 的小 CNN 看切线上下各一格，判是不是两字之间；
    #: 挑定格网后、终切前，只重排「上下都是正文字」的内部线（格数不变，现线判官分 < `boundary_net_p` 才许挪到隔着墨的另一条缝）。
    #: 治写本高字字内白缝当字缝（史記 42:66:4「而｜佗」等）。书级（模型按书训，名字带版本号）；空＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-22）：只给文渊阁写本（史記等，模型按它们训）用，缺省关。** 6d788f3 曾把它改成全局缺省开：朱楓林集（刻本）
    #: cut-2d 不开 0.9664、缺省开 0.9597（变坏 1、好转 0），脉经册 1（原本没开）变坏 3 格；写本组层写 `boundary_net: boundary_net_shiji_v1` 开。
    boundary_net: str = ""
    boundary_net_p: float = 0.05         # boundary_net：现线判官分低于此才许挪到另一条缝
    #: 挪线目标线的判官分下限（2026-12-22 CV2；6d788f3 引入 0.5）：>0 时目标点本身须像真字缝（≥它）才许挪。缺省 0＝6d788f3 之前的旧规则（不设下限；脉经册 2–6 靠 0.23–0.43
    #: 的低分挪线救回 39 处，下限 0.5 会丢掉）。文渊阁写本组层写 0.5（＝6d788f3 现行）。
    boundary_net_pmin: float = 0.0
    #: 换格补线的判官分下限（缺省 0.3＝6d788f3 之前；6d788f3 改 0.5，写本组层写 0.5）。
    boundary_net_swap_padd: float = 0.3
    #: **判官换格**（2026-11-30，CV2；写本「一段多切一格、旁边少切一格」，史記 cut-2d 43:4 等）：开了 `boundary_net` 时，
    #: 挪线之后至多做这么多次换格——去掉一条判官分 < `boundary_net_p` 的线（并起来的格不高于 1.45 格距）、在一个高格（≥1.2 格距）里
    #: 判官分 ≥`boundary_net_swap_padd` 的行墨谷补一条，格数不变，两线之间的格号整体挪一位（`boundary_net._swap`）。0＝关（缺省）。
    boundary_net_swap: int = 0
    #: **判官管带小注的列**（2026-11-30，CV2；2026-12-21 起缺省开）：开了 `boundary_net` 时，有雙行小注等非正文格的列
    #: 也重排，只动连着 ≥3 个正文字那几段的内部线（段首尾线、小注格不动）。关＝只做整列全是正文字的列（原样）。
    boundary_net_mixed: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: **按墨块切割量补挪格线**（2026-11-13，史記 r54 少见字页劈字，`row_boundaries.snap_by_cut`）：等距格网的格线只在 ±0.2 格内
    #: 按行墨落缝（`snap_to_gaps`），写本字距不匀、真字缝离名义格线 0.2–0.45 格又常没有干净白行，格线停在字中间（DP 格网同样）。
    #: 给个格高倍数（史記 0.4）就在格线定下后把仍劈着字（切割量 ≥0.025 格高²）的格线在 ±这么多格内挪到切割量最小处（≤原位 1/4 才挪），
    #: 格数、格号不变，首末线不动。只在挑定格网后的最终那遍切用（不影响挑格网）。书级参数；0＝关（缺省，不进参数哈希）。
    snap_cut: float = 0.0
    #: **切点白缝护栏**（2026-11-17，史記 r76 扁字收边坏，`row_boundaries._gap_guard`）：切点选定后（规则、U-Net 改选、扩池自动改选），
    #: 选中的那条不在白缝里（逐列白段 10 百分位 < 这么多格高）、候选池里另有一条在白缝里的，改用白走廊最宽的那条。
    #: 写本 U-Net 把上字底横、下字头当邻字的（「畫/一」改选到畫底横上面的 1px 缝、「靈/七」放着 20px 字缝不用走直线劈底横），
    #: Step4 跟着折线分墨，扁字一→二。只在最终那遍切用。书级参数；0＝关（缺省，不进参数哈希）。
    cut_gap_guard: float = 0.0
    #: **零墨折线候选**（2026-11-17，史記 r77 切分清零，`row_boundaries._free_seam`）：切点选定后选中那条仍劈开单字大小的连通块，
    #: 在 ±这么多格内找最省墨折线（不穿墨，或穿墨 ≤ 原线一半且不再劈那块），加进候选池并改选；只修墨大半在上格的块（上字笔画伸进下格），换线后整块归上格、别的块不换边才换。
    #: 管上字戈钩／长捺伸进下格、两字不相碰（伐/曰、城/范）。只在最终那遍切用。书级参数；0＝关（缺省，不进参数哈希）。
    cut_free_seam: float = 0.0
    #: **史記 r78 三个切点开关**（2026-11-17，`row_boundaries` 文档）：`cut_gap_keep_glyph` cut_gap_guard 换过去的线不许劈开原线没劈的字
    #: （戈钩内侧白走廊，代/或/實）；`cut_white_row`（格高倍数，史記 0.35）仍劈字时挪到 ± 这么多格内最近的整行白，护字内白缝；
    #: `straight_seam_ink` 直线候选的 seam_ink 记真墨（原来写死 0，只是记录）。都只在最终那遍切用。书级参数；关（缺省）不进参数哈希。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：已随 `cut_repair`（缺省开）展开为 True，实际等效缺省开，本字段不再单独改。**
    cut_gap_keep_glyph: bool = False
    cut_white_row: float = 0.0           # 仍劈字时挪到 ± 这么多格高内最近的整行白（史記 0.35）；0＝关
    straight_seam_ink: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump      # 直线候选的 seam_ink 记真墨（原来写死 0）
    #: **按连通块归属画线**（2026-11-17，史記 r79 ①类，`row_boundaries._glyph_line`）：`cut_white_row` 之后选中那条仍劈开单字大小的连通块，
    #: 被劈的块按离哪边别的墨近整块归那边，逐列取上格墨之下、下格墨之上离原线最近的 y（± 这么多格高内，不限坡度）。
    #: 上下字交错（上字捺尾伸进下格、下字点画顶进上格）。拿不准归哪边、某列上下墨重叠就不动。书级参数；0＝关（缺省，不进参数哈希）。
    cut_glyph_line: float = 0.0
    #: **切线贴块**（2026-11-30 CV2，`row_boundaries._blob_settle`）：字框微小带入上下邻字。切点修整串最后一道：直线格线定归属，
    #: 被直线劈开的小截（面积 ≤35%、上下跨 ≤0.3 格高）整块归多的那边，整块在直线一侧的墨留在那侧；现选切线不符的列逐列挪到
    #: 上格墨之下、下格墨之上（± 这么多格高内）。治折线钻进上字字内空隙（廣｜大）、切线穿过戈钩捺尾一小截。0＝关（不进参数哈希）。
    cut_blob_settle: float = 0.0
    #: **大分歧扩池候选相对门槛改选**（2026-11-18，脉经，`row_boundaries._adopt_expanded`）：现选与 U-Net 分歧 ≥ `ADOPT_REL_MIN`（1500px）、
    #: 绝对门槛（`ADOPT_DIS`/`ADOPT_INK`）没有可选的扩池候选时，取分歧 ≤ min(`ADOPT_REL_CAP`, 这么多倍×现选分歧) 的那条（不限穿墨；干净格线仍只换不穿墨的）。
    #: 字大（脉经 ≈156px）、笔画粗时，正确的 U-Net 引导缝常穿墨 20–55px、分歧几十到两百，绝对门槛全挡在外，格线切进下字头（善、黄、痛）。
    #: 只在最终那遍切用。书级参数；0＝关（缺省，不进参数哈希）。
    adopt_rel: float = 0.0
    #: `adopt_rel` 起作用的现选分歧下限，字格面积（period²）的倍数；0＝用常量 `ADOPT_REL_MIN`（1500px，脉经标定）。2026-12-09 史記 42:43
    #: 现选分歧 1217px 被挡在 1500 外（U-Net 缝分歧 59、正确）。书级参数；0＝缺省（不进参数哈希），要配 `adopt_rel` 才有用。
    adopt_rel_min: float = 0.0
    #: **雙行小注噪点段否决门槛**（2026-11-18 A22 U3，`jiazhu_split.link_runs` 的 `cc_min`）：段中位「两侧较小最大连通体」低于这么多 px
    #: 整段当纸面碎点否决。缺省 500 是殿本小字标定；脉经小字笔画细（单字最大连通体 200–600px）取 200。书级参数；500＝缺省（不进参数哈希）。
    jiazhu_cc_min: int = 500
    #: **雙行小注单格判据的跨度下限**（2026-11-19 MJ，`jiazhu_split.gap_center` 的 `span_t`）：墨跨度/列距不到这么多的格不当双行小注。
    #: 缺省 0.75 是殿本标定（正文字跨度中位 0.59）；脉经字宽，正文字跨度中位 0.79、73% 过 0.75，左右结构的字（肺、脉、謂、師）
    #: 中缝一宽就被劈成 a/b，取 0.82。只影响切分（`segment_column`），交接闸的 `column_frac` 不变。书级参数；0.75＝缺省（不进参数哈希）。
    jiazhu_span_t: float = 0.75
    #: **雙行小注单格判据去边重量**（2026-11-28，CV2；全唐文开 `border_detect.vline_track` 后）：单格判据落空时上下各去掉这么多
    #: ×格高再量一次。格线相位偏几像素、上一字的字脚伸进本格顶上，整宽的字脚把中缝填死，这一格量不出缝（053 75:3「學」脚压住
    #: 「字闕」，整段小注少一格）。书级；0＝关（缺省，不进参数哈希）。
    jiazhu_edge_trim: float = 0.0
    #: **缝的列先验**（2026-12-22 CV2，三史夹注 JZN 清单 GUJI-793）：同一列夹注的缝应落在差不多的位置。某格的缝离本列中位缝超过这么多×列距、
    #: 而中位缝附近有更干净的缝时，把缝挪过去（缝落在左右结构字的部首缝里，「隆於」「敕應」，字被劈成一宽一窄）。0＝关（缺省，不进参数哈希）。建议 0.1。
    jiazhu_seam_prior: float = 0.0
    #: **单字尾 a 格左缘放宽**（2026-12-22 CV2，三史夹注 JZN 清单「字框外丢墨」类）：夹注段尾只剩右行一个字（`adopt_run_tails` 收成只发 a 半的格）时，
    #: a 格按邻格量到的缝切，字越过缝往左伸的那截留在框外（「恭」「南」「餘」半个字丢笔）。开了以后 a 格左缘放宽到连着的墨边（最多退这么多×列距），缝跟着挪。0＝关（缺省，不进参数哈希）。建议 0.3。
    jiazhu_tail_widen: float = 0.0
    #: **左行单行小注**（2026-12-22 CV2，三史夹注「半格宽」清单；方案征求 CV0/CV3/CV4 同意，GM2/GM4 读侧 manager ≥0.8.70）：夹注只写左行、右半空的列
    #: （「王列侯始封貴人公主薨」一整句写在左行）。右半没有字、只有印污／邻字笔画时，a 半会多发一个很宽的假 a 格（宽≈1.6×半格宽，读成怪字或空格）。
    #: 开了以后：本列连续 ≥4 个格号只有 b 半有字（最大连通体 ≥250px）、a 半没有字（无墨、或最大连通体 <120px、或墨占格比 <0.08）时，这一段不发假 a 格，
    #: 并在 `cells.columns[i].flags` 写 `jiazhu_left_solo:<首格>-<末格>`（格号＝slot，闭区间；一段一条）。b 格的 slot/sub 不变。人钉的列不动。缺省 false（不进参数哈希）。
    jiazhu_left_solo: bool = False
    #: **雙行小注段摘左右结构大字**（2026-11-30 CV2，脉经第 2 册，`jiazhu_split.whole_char_cells`）：段里两半各自从格顶通到格底、
    #: 中段没有横向白带的格是左右结构的正文大字（鹹、指、刺、脉），不是并排两小字，从段里摘掉按整格切。2026-11-30 起缺省开（CV2 切字开关盘点）；
    #: 书层写 false 关（关时不进参数哈希）；套书 `segment_column` 没这个参数时缺省开当关，书层显式写 true 才报错。
    jiazhu_pair_check: bool = True
    #: **「摘左右结构大字」不摘扁格**（2026-12-10 CV2，全唐文 069:20:1:6「字｜闕」等并排两小字被当整字摘出段、挤成一格）：
    #: 格内墨框宽高比不小于它的，`jiazhu_pair_check` 不当左右结构整字（整字近方，宽高比 ≤1.33；并排两小字 ≥1.5）。
    #: 书级；0＝关（缺省，不进参数哈希），建议 1.5。
    jiazhu_pair_wide_aspect: float = 0.0
    #: `jiazhu_pair_wide_aspect` 的护栏（2026-12-17 CV2）：整宽字判定后撤偏心缝、缝一侧只有杂墨的单字仍按半格（后汉书 10:3:5/6 碎格）。
    #: 缺省关、不进参数 dump，已开 wide 的册行为不变；要护栏的页按页开（page_switches）。
    jiazhu_wide_guard: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: **格类型分类器当雙行小注段判据的第二意见**（2026-11-30 CV2，Q3；`impl/keben/jiazhu_net`）：`models/<名>/model.pt` 的小 CNN 看一格
    #: （上下各带半格），判「大字／並排两小字／只有右半有字」。判据没认出、分类器认定並排两小字的格并进段（孤格小注、缝被字脚填死的行）；
    #: 判据认下、分类器认定大字的格从段里摘掉（左右结构大字肺、脉、神），段端收编也不收；段尾下一格认定只有右半的收成段尾单字。
    #: 书级；空＝关（缺省，不进参数哈希、不调模型）。
    jiazhu_net: str = "jiazhu_net_v3"
    #: **整宽并格的规则门**（2026-12-04 CV2，脉经第 2 册 72:7:9「寄｜一」；`jiazhu_net.nested_pair_gate`）：分类器判「並排两小字」到了这个把握
    #: （缺省 0＝关；建议 0.5，低于放行线 0.9）、且整宽格里墨的竖向投影中段有 ≥3% 格宽的整列空缝、缝两侧各有 ≥8% 的墨时，也把它并进
    #: 雙行小注段（单格判据量不出缝：一侧只有一横之类的稀疏小字）。要同时开着 `jiazhu_net`。书级；0＝关（缺省，不进参数哈希，关时逐字节不变）。
    nested_pair_gate: float = 0.0
    #: **夹注缝吸附**（2026-12-09 KX，康熙字典殿本 v03 速审「单字被劈半」；2026-12-21 起缺省开 0.10，0＝关）：夹注段里量不出缝、由分类器或段端收编补进来的格，缝取的是
    #: 该格墨跨度中点（`forced_split_center`）；右行已空、只剩左行一个字的格墨全在左半，中点落进字里，字被劈成两半。开了（值＝容差，
    #: × 页级列距，建议 0.1）就把这类格的缝吸到上下 ±3 格量到的缝中位数（要有 ≥2 格可比），离得超过容差才改；段端紧挨着、两小字中间夹着书名框竖边量不出缝的格（13:5:1「丁｜子」）也并进段（`jiazhu_split.rule_split_cells`）。
    jiazhu_seam_snap: float = 0.10
    #: **夹注连通块切割代价权重**（2026-12-21 随 6d788f3 带进、无开关；2026-12-22 CV2 补键并缺省关）：>0（建议 0.25）时，雙行夹注沿 2D 竖缝分左右后，
    #: 每侧选横切线再叠「切线劈开的连通墨块量」代价，防切线落进字身内白缝。**缺省 0＝关**：后汉书09:50:2:20b「滅」（切线 2178→2251 落进字中白缝、框顶被削）、
    #: 康熙03 59:3:17a「韻」（1464→1482）两处真退步；后汉书09（1488 列）、三国志03（1734 列）只此一处边内收≥6px、无可见好处。竖缝本身（find_vertical_seam）保留。0＝关、不进参数 dump。
    jiazhu_cut_cost: float = 0.0
    #: **嵌套小注并格**（2026-12-04 CV2，脉经第 2 册 69:5、74:10、75:3；`impl/keben/jiazhu_split.nested_find`）：整宽 char 格里装了 ≥3 个半尺寸小字
    #: （2×2，或一侧一个、另一侧上下叠两个，常见「一作某」「一本某」段尾），基线当一个整字没拆。开了就拆成 jiazhu_a（右）／jiazhu_b（左）半格、
    #: 两侧各自分行（复用 row_split 的发格，格数 +1，后面格号顺延）。几何判据（竖缝＋每侧横缝＋每块都小）再要分类器判「大字」≤0.95 才收，
    #: 所以要 `jiazhu_net` 开着（空则报错）。书级开关；False＝关（缺省，不进参数哈希，关时产物逐字节不变）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只脉经第 2 册这类「一作某」「一本某」段尾嵌套小注的书开（书层）。
    #: 全唐文 cut-2d 页级复测有反例：053:104:7 本来 13 格全对，开后被拆成 14 格（真大字被当嵌套小注），col_exact 0.9787→0.9681；
    #: 别的书（汉书、史記）未量。要 jiazhu_net 开着。**
    nested_note_split: bool = False
    #: **表说夹注、分类器判大字的格不强制拆**（2026-12-14 CV2，汉书 23 p5–7：格位表整体错一列〔页缘半列没认出〕，c3 的 10–21 格是 12 个正文大字，
    #: 被表按夹注拆成 a/b 半格）。开了，格位表（layout_prior）给的夹注格里「单格判据量不出缝、`jiazhu_net` 判大字 ≥0.9」的不走强制拆，
    #: 按几何判（与没有表时同）。人指认的夹注（forced_jiazhu 无表时）不受影响。要 `jiazhu_net` 开着。书级开关；False＝关（缺省，不进参数哈希，关时逐字节不变）。
    forced_jz_net_veto: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: **字头大字并格**（2026-12-07 CV/GM1，康熙字典殿本；`seg/big_head`）：字典类刻本字头大字（及圈注的「增」、笔画数圈字）占 2 个小字行×整列宽，
    #: 不落在小字格网上，按小字格网切被劈成上下两半。开了就先在整列找大字（笔画连通块横跨中缝、去书名括线、去居中小字，原型 KX `head_detect_cc`），
    #: 再把它压住的 2–3 个整宽 char 格并成一格：kind=char、格号取最上一格、读序顺延、格旗 `big_head`，列旗 `big_head+N`（N＝并出的大字数）；
    #: 新格上下沿按墨定（不锁小字格网），被压到的邻格让位；`n_body_slots` 不变。
    #: 书级开关；False＝关（缺省，不进参数哈希，关时产物逐字节不变）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：只康熙字典（大字头并格）用；别的书没有大字头，开了会把正常大字并格；放康熙字典书层。**
    big_head: bool = False
    big_head_max_rows: float = 2.2
    #: 并起来的墨外接框宽 ≥ 此×窗宽才算大字（占满整列宽）。
    big_head_min_w: float = 0.55
    #: **空栏列出空格网**（2026-11-30 CV2，CV0 定做通用修法；脉经第 1 册 p8 空栏页）：弹性 DP 无解、而列图内容窗里没有字墨
    #: （最大连通墨 < `BLANK_COL_MAX_CC`×ref_w²、墨总量 < `BLANK_COL_MAX_INK`×ref_w²）的列，不报「弹性 DP 无解」，按版框上下
    #: 等分 n 格、全记空，列旗 `blank_column`。空栏页（只有界行、无字）页级字距是瞎估的（p8 估 70，真值≈158），DP 必然无解。
    #: 只改原本报错的列，其余列逐字节不变。2026-11-30 起缺省开（CV0 定；四书 cut-2d A/B 指标全同）。没写的书与写 false 的书
    #: 不进参数哈希（不过期）；书层显式写 true 才进哈希——有空栏列要重切的册写 true 让它过期。
    blank_column_grid: bool = True
    #: **空栏列里的界行／虚线框边不算字墨**（2026-12-22 CV2，汉书 27:119:6：整列无字、只有「彊社稷」虚线框的左边线，列旗 layout_frame_junk 只管列端 2 格，
    #: 列中间的格被表认成字，cell_shrink 把竖线切成字块、出待审卡）：`_blank_column` 判空时先去掉「细长竖条」连通墨（宽 ≤ `BLANK_BAR_MAX_W`×ref_w 且高 ≥ `BLANK_BAR_MIN_H`×ref_w，
    #: 或高 ≥ `BLANK_BAR_TALL`×ref_w 且宽 ≤ `BLANK_BAR_TALL_W`×ref_w 且填充 < `BLANK_BAR_FILL`）；只在「带竖条才不判空、去竖条后判空」的列上，DP 有解时也改出空格网（列旗 blank_column，去掉 layout_frame_junk 旗）。
    #: **2026-12-24 起缺省关（CV0 定）**：新唐书12 164:5「數」、133:3「燄」、脉经5 58:11「不」、汉书 38:59:2「谷」、全唐文 009「戶」共 5 处孤字／近空白列被判整列空而丢字；
    #: 关掉多出的假框（后汉书02、三国志13、新唐书12、脉经5 共 16 个，列线／版框残墨）在旧包里都被 cell_shrink／定字拦下，没进书文。缺省关不进 dump／指纹（同原缺省开的哈希）；写 true 开。
    blank_column_bars: bool = False
    #: **弹性 DP 无解的短列按墨迹分格**（2026-12-22 CV2，后汉书 09:36:4「廣衍」、09:37:7「故屬鴈門」、26:103:6「劉虞傳」、29:5:6「張升傳」整列 0 格、线上缺字）：
    #: DP 无解、列也不是空栏时，若有墨的行只占列高 ≤ `INK_CUT_MAX_SPAN`、墨段 ≤ `INK_CUT_MAX_RUNS` 段（短列：列传子目、人名、卷题），
    #: 按墨段出格：段间空白 < `INK_CUT_JOIN`×字距的并成一段，每段按段高÷字距取整等分成 n 格（至少 1 格），格号按距版框上沿的字距数定；
    #: 列旗 `dp_fail_ink_cut` 点明「DP 无解、按墨迹分格，需核」。墨占满全列（印泥斑、大片污）的不做，仍报无解。缺省开：开着不进 dump／指纹，写 false 关。
    dp_fail_ink_cut: bool = True
    #: **切点修整串一键开**（2026-11-18 A22 统一优化 U2）：史記 r76–r80 定下、脉经照抄的五个切点开关一组开，
    #: 没单写的项取 `CUT_REPAIR` 里的值（单写了的照单写的）。2026-11-30 起缺省开（CV2 切字开关盘点）；书层写 false 关，开关本身不进参数哈希（展开的各项进）。
    cut_repair: bool = True
    #: 原 `seal_gap_slots_empty`、`seal_inkcut`（大印下表中间空格位记空、剔印泥再切）两个书级开关 2026-11-10 搬进书级代码：
    #: 缺省实现 `impl/keben/seal_ink`（不做），史記书仓 `code/seal_ink.py` 覆盖。见 `_RETIRED`。
    #: **备选切法**（2026-11-03，史記文淵閣本第 7 轮，设计稿 https://claude.ai/artifact/NVqgK8BS2GietVShFnoqUU）：
    #: 按格位表切的列，另切一份不带先验的格网，和主切法不同时放进产物 `alt_columns`；Step4/5 照样裁、认，
    #: align_ref 坐标对位挑和整理本吻合多的那份（写本有些列字不在格网上：题署、篇题大字、夹注行数与表不合）。
    #: 书级开关；False＝关（缺省，不进参数哈希，产物逐字节不变）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：新通道（备选切法列，经 align_ref alt_select: admit 才进下游）；放行类，门槛不放宽；文渊阁组层已开，别的书未量。**
    alt_cut: bool = False
    #: **不认小注的备选**（2026-11-19 脉经，GUJI-774）：主切法认出雙行小注（有 jiazhu_a/b 格）的列，另按同样格网、
    #: 不认雙行小注再切一份放进 `alt_columns`，下游照 `alt_cut` 的路按列挑。起因：脉经左右结构的大字（則何肺脉眩瞤）
    #: 中间有白缝，被认成雙行小注劈成 a/b（第 1 册 4 段、2–6 册数十段）；几何量（墨高、缝宽、连通体）和真小注重叠分不开，
    #: 要靠库匹配与参照文字按列挑（align_ref `alt_select: admit`）。书级开关；False＝关（缺省，不进参数哈希）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：同 alt_cut：备选切法列的夹注处理，随 alt_cut 在同层开。**
    alt_nojz: bool = False
    #: **备选格线表**（2026-11-20 脉经，GUJI-774）：逐列格线表（jsonl，行 `{vol, page, col, cuts, col_h}`，格式同格位表的人定格线
    #: `cuts`，见 `_layout_cuts`）的路径（相对工作区，或 `corpus/…`）。表里有的列另按表的格线切一份放进 `alt_columns`，下游照
    #: `alt_cut` 的路按列挑（align_ref `alt_select: admit`）。起因：脉经序页、正文字有高有低，等距 20 格累积错位、把 4 个字切成 5 格
    #: （01 7:7「景之書并」）；`scripts/yolo_alt_cuts.py` 用 yolo_tool 单字模型在列图上框字、格线放在相邻字框之间。直接替换主切法时
    #: 上下结构高字常被劈成两框（聾→龍耳），所以只作备选。空＝关（缺省，不进参数 dump）；表内容 sha 自动填进 `alt_cuts_fingerprint`。
    #: 行里带 `cells`（整列写定，`scripts/yolo_alt_cells.py`：YOLO 框字＋小注分类器，夹注分 a/b）时按格出备选（旗 `alt_cells`，
    #: 裁图走职名列逐格裁法，配 `cell_shrink.manual_ink_fit`），列图高与表的 `col_h` 差过 `LAYOUT_CUTS_H_TOL` 不套。
    alt_cuts: str = ""
    alt_cuts_fingerprint: str = ""       # alt_cuts 表内容 sha，开着时自动填
    #: **逐列字数表**（2026-11-30 脉经 Q2，CV2）：逐列格数表（jsonl，行 `{vol, page, col, n}`，可带 `uniform: false`）的路径
    #: （相对工作区，或 `corpus/…`）。表里有的列，主切法的正文格数取表的 `n`，不取册的 `chars_per_line`（同人裁逐列字数
    #: `n_body_slots` 一条路；本列有任何人裁的不套）。起因：脉经每列实际 19–22 字，按 20 格硬切，21 字列后半列每格错半字、
    #: 末格并两字，19 字列劈字，第 2 册 39 列要人钉。表由 `scripts/ref_col_slots.py` 出：拿上一遍产物的识字候选与参校本
    #: 逐页对位，数每列落了几个参校字；只收「格数与字数不等、列里有读不上的格、两头列首都对上」的纯正文列。
    #: 套表前过图像复核：表说比册多一格、行里带 `at`（并了两字的是第几格）时，按册的格数切出来那格或上下邻格的墨高要
    #: 明显高过本列一般的字（`COL_SLOTS_STACK_INK`），否则不套（列末并排两个小字的小注，参校本数成两个字），
    #: 打旗 `col_slots_rejected`。`uniform: false` 的行 DP 等距先验放宽（同人裁 `uniform`）。
    #: 套了的列打旗 `col_slots`。
    #: 空＝关（缺省，不进参数 dump）；表内容 sha 自动填进 `col_slots_fingerprint`，表头版本号填进 `col_slots_version`。
    #: 表是离线出的书级输入（同 `layout_prior`、`alt_cuts`）：本步运行时只读这张表，不读第三、四步产物；表头必须记
    #: 版本号与来源（产物包 label、cv 版本、参校本 sha），缺了拒跑。
    col_slots: str = ""
    col_slots_fingerprint: str = ""      # col_slots 表内容 sha，开着时自动填
    col_slots_version: str = ""          # col_slots 表头的版本号，开着时自动从表头读（手写的值会被表头盖掉）
    #: **多备选**（2026-12-01，CV2 Q5；cv `doc/参考/跨板块接口.md` 第二节）：`alt_columns` 一列至多出这么多份备选，每份带
    #: `alt_id`（a1…）、`origin`（来源，`ALT_ORIGINS`）、`cut_score`（判官逐线分最小值、均值、劈字数三项并存）；有备选的列主切法那份
    #: 也带 `cut_score`。来源：原有的 `alt_cut`（noprior）、`alt_nojz`（nojz）、备选表（table）照旧各自的开关；另按 `alt_origins`
    #: 加：逐列字数表与册格数不同的那一种格数（col_slots）、判官挪线换格（judge，要 `alt_judge`）、格数少一／多一（n-1／n+1）、
    #: 放宽等距先验让线落墨谷（lattice）。和主切法或前一份「有字格」全同的不出；每份出之前过格号一致性自检（列首尾幻影格、
    #: 小注行劈字），不过的不出、主切法那列记旗 `alt_rejected`。超过 k 份按 `ALT_ORIGINS` 的先后留前 k 份。
    #: 第二步只出、不挑（挑在第四步）。0＝关（缺省，不进参数 dump，产物逐字节不变）。
    #: **下游还没按 `alt_id` 分键之前（CV3、CV4 待接），cell_shrink 只给每列第一份（a1）出字块**，所以开它不影响现有挑列，只是产物里多几份。
    alt_k: int = 0
    #: `alt_k` 新加的来源里出哪几种（`ALT_ORIGINS` 后四个加 col_slots 的子集）。
    alt_origins: list[str] = Field(default_factory=lambda: ["col_slots"])
    #: `alt_k`：n-1／n+1／lattice 给哪些列出。`suspect`（缺省）＝本列正文字格有明显高格（≥ALT_TALL×中位）出 n+1 与 lattice、
    #: 有明显矮格（≤ALT_SHORT×中位）出 n-1 与 lattice；`all`＝每列都出（量覆盖上限用，产物大）。
    alt_trigger: str = "suspect"
    #: `alt_k`：算 `cut_score` 判官分、出 judge 来源备选用的字间界线判官模型名（同 `boundary_net`）。空＝不算判官分、不出 judge 备选。
    alt_judge: str = ""
    #: **逐线候选**（影子键，2026-12-01 CV2 Q5 续；schema 见 `doc/2-切字/切分多备选.md`，约定见 `doc/参考/跨板块接口.md` 第二节）：
    #: 每列在 `ColumnCells.lattice` 里出候选切线（现役线＋每条现役线 ±`lattice_win` 格距内的白缝、粘连谷、格距推线，高格里的谷），
    #: 每条带 `lid`、`track`、`origin`、`near_k`、`feat`（行墨、直线穿墨、折线穿墨、判官分）；列另带 `lattice_n_hint`（期望格数）。
    #: 落盘是按轨的平行数组，读用 `ColumnCells.lattice_rows()`。
    #: 第二步只出候选与自己的分，不挑（挑在第四步，段分在第三步）；主链任何 Step 都不读它（`tests/cut/test_lattice.py` 守着）。
    #: False＝关（缺省，不进参数 dump，产物逐字节不变）。**挑路证明有效之前任何书、组的配置都不开，只在 bench 与实验分支开**（CV0 12-01）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：CV0 定：路径选择证明可用前，任何书层／组层配置都不许开（见 doc 里 lattice 约定）。**
    lattice: bool = False
    #: `lattice`：窗口半宽（格距的倍数）、每条现役线窗内至多几条非现役候选、一轨候选总数上限（现役线数的倍数）。
    lattice_win: float = 0.6
    lattice_per_win: int = 4
    lattice_max_mult: float = 4.0
    #: `lattice`：非现役候选的留舍分上限（`seg.lattice.column_lattice` 的 `keep`）：候选自身穿墨比例减所归现役线的可疑度 ≤ 它才留。
    #: 0（缺省）＝现役线干净、格高匀的地方只留白缝；调小更省（−0.05 约少两成候选），调大更全（0.03 接近上限）。覆盖与倍数见 doc。
    lattice_keep: float = 0.0
    #: `lattice`：算 `feat.judge` 用的字间界线判官模型名（同 `boundary_net`）。空＝用 `boundary_net`／`alt_judge` 配的那个，都没有就不出判官分。
    lattice_judge: str = ""
    #: `lattice`：连着的正文字段另出「少一格／多一格」均分的格位（`slot-1`／`slot+1`）。缺省关（候选多一倍，见 doc 的覆盖表）。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：同 lattice：CV0 定不许开。**
    lattice_n_alt: bool = False
    #: 表里带 `cells`（整列写定，格式同 manual-cells 的 `expected.cells`）的行出的备选，**顶掉** `alt_nojz` 那份（一列只有一份备选）。
    #: False（缺省，不进参数 dump）＝本列已有 alt_nojz 备选就不出。
    #: **适用范围（CV2 2026-12-21，用户令「要么通用缺省开，要么放套书层并写清适用哪类书」）：同 alt_cut：备选格先于主切法的顺序试验，无金标，不开。**
    alt_cells_first: bool = False
    #: **自动配页**（2026-10-25，`steps/row_segment_pagemap.py`）：不读离线表，Step3 开跑前按全册列窗口与原图
    #: 和 daizhige 逐列本对齐、边跑边生成本册格位表（存 Step3 产物目录复用）。书级设置，三档：
    #: `off`（缺省，用上面 `layout_prior` 的离线表）／`loose`（配不准的页不带先验照切）／
    #: `strict`（整册配不上就报错拦下；有一份准确率很高的逐列本的书用，殿本 vol51 起）。开着时 `layout_prior` 不用。
    #: 第四档 `pins`（2026-10-31）：书有逐页钉位表（`page_map_pins`，corpus 下相对路径），按钉位直接出本册
    #: 格位表、不做墨量配页（史記文淵閣本；见 row_segment_pagemap 模块头）。
    page_map: Literal["off", "loose", "strict", "pins"] = "off"
    #: 版框装不下册格数时少切一格的门槛（`effective_body_slots` 的 `tol`，2026-12-01 CV2 Q9）：版框高折合的格数落在
    #: [n−1−tol, n−tol) 就按 n−1 格切。缺省 0.55（殿本个别页版框只有 20.0–20.4 格高）。页格距估大的页（全唐文
    #: 「闕N字」小注密集页格距估到 207–212、实际约 202）版框高只合 21.1–21.45 格，被当成装不下、整列少切一格；
    #: 每页格数固定的书写 1.0（版框高不到 n−1 格才减）。书级参数，缺省值不进参数 dump。
    body_slots_tol: float = 0.55
    #: **非等距列按版框高÷格数当周期**（2026-12-14，CV2，全上古文题署小字列）：人裁／表给了格数且 `uniform: false`
    #: 的列，DP 的格高先验原本用页周期（正文约 188px）；题署列把 34 个小字（字距约 140px）挤进同一版框，按 188 当一格会
    #: 逼 DP 出近零宽格加两字并格（13 列里 11 列格高畸形：中位 150、最小 3–6px、最大 280px）。开着时这类列的周期改为
    #: （版框下沿−上沿）÷（正文格数＋抬头格数）。只作用于 `uniform: false` 的列，其余列不变。书级，缺省关、不进参数 dump。
    slots_frame_period: bool = True  # 2026-12-21 起缺省开（CV2 扫描）；写 false 关，开着不进 dump
    #: **非等距列逐格目标高度（按字形分配格高）**（2026-12-15，CV2，全上古文题署／职名长列）：键＝列格数 n（字符串），值＝n 个倍数
    #: （第 i 格目标格高＝周期×倍数[i]，周期＝版框高÷格数，平均≈1）。题署列「一、二、士」等扁字格比别字矮（盲标 17 列平均：
    #: 第 6 格「二」0.73、第 3 格 0.84），等距先验放不准这几格；DP 间距项 lam·(g/P−1)² 换成 lam·(g/P−倍数)²。只作用于
    #: `uniform: false` 且格数在表里的列，长度对不上则忽略。书级，缺省空表，不进参数 dump。
    slots_scale: dict = {}
    #: **首格只有一小截字头时把首条内线抬到字头之上**（2026-12-14，CV2，全上古文 005:86:7「首部错相」）：列首空首格（首字低一格）、
    #: 首字头里有白缝（亠｜罒）时，DP 首条内线落进白缝，把首字顶上约 0.15 个 period 切进上面的空格，首格有墨被当成字
    #: （24 字列出 25 个字格）。开着时：首格的墨全在它下沿 `head_frag_fold`×period 之内、下沿以下紧接着有墨，就把这条线抬到
    #: 那截墨顶之上，首格变空。取值是比例（建议 0.3）；0＝关（缺省，不进参数 dump）。书级。
    head_frag_fold: float = 0.0
    page_map_pins: str = ""              # 自动配页的逐页钉位表（corpus 下相对路径），pins 档必填
    #: 自动配页的**参照类型**（2026-11-06，Sheldon 定按文本类型、不按书）：`column_slots`（缺省，逐列带格位：
    #: daizhige 逐列本，表全由参照定）／`column_text`（逐列无格位：`#@ 半叶头`＋一行一列的逐列文本，corpus 下
    #: `page_map_ref_file`；配页比各列字数、格位用本页图像量，见 `row_segment_coltext.py`）。column_text 的钉位表
    #: （`page_map_pins`，一行 `{"book","page","head"}`）在 strict/loose 档当硬约束、`pins` 档只按它出表；
    #: 人核改格写 `page_map_overrides`（corpus 下 jsonl，`{"vol","page","col",字段…}`，`"drop": true` 删列）。
    page_map_ref: Literal["column_slots", "column_text"] = "column_slots"
    page_map_ref_file: str = ""          # column_text 参照的逐列文本文件（corpus 下）
    page_map_overrides: str = ""         # 自动配页人核改格表（corpus 下 jsonl，`drop: true` 删列）
    #: `column_text` 定格位时用参照各字位的墨量预期（2026-12-01，CV2 Q9）：①印框盖住一半以上的格不算有墨
    #: （卷末藏书印压着的空格不去配参照的字）；②几段连续格有墨格数打平时，先比「墨该少的字位（只有右半的小注、
    #: 一二三）落在墨少的格、其余字位落在有墨格」的个数，再比墨量和。作者名下的小字卷次（参照写「崔融<一>」）、
    #: 列首低一格的短列不再被挑到偏上一格或印章上。缺省关（不进参数 dump，指纹不变）。
    page_map_expect: bool = True
    #: 等距格网列端漏字补一格（2026-12-01，CV2 Q9；缺省 0＝关，不进参数 dump，指纹不变）：版框高 21.0~21.45 个格距的列被
    #: `effective_body_slots` 判成少一格，真刻 22 字时等距格网只给 21 格，末（首）字落在格网外、整字没切、不报待审
    #: （全唐文 031–060 共 29 列，037 p166 c4）。选中的是等距格网、且最末格下沿以下（或最首格上沿以上，去掉离框线 25 行以内）
    #: 有墨行 ≥ 此值时，试按「同一格距多一格」重切；坏格／劈字不比原来多才换。取值 60（好列最多 30，漏字列 ≥ 120）。
    grid_end_regrow: int = 60
    page_map_fingerprint: str = ""       # daizhige＋本册钉页、改格＋算法版本，`RowSegmentStep.book_params` 填

    @model_validator(mode="after")
    def _fill_layout_fingerprint(self):
        if self.page_map == "pins" and not self.page_map_pins:
            raise ValueError("page_map: pins 要配 page_map_pins（corpus 下的逐页钉位表）")
        if self.page_map_ref == "column_text" and not self.page_map_ref_file:
            raise ValueError("page_map_ref: column_text 要配 page_map_ref_file（corpus 下的逐列文本）")
        if self.page_map != "off":
            object.__setattr__(self, "layout_prior", "")
            return self
        if self.layout_prior and not self.layout_fingerprint:
            p = _layout_path(self.layout_prior)
            if not p.exists() and self.layout_prior == DEFAULT_LAYOUT:
                object.__setattr__(self, "layout_prior", "")
                return self
            if not p.exists():
                raise ValueError(f"layout_prior 开着但表不存在：{p}（先跑 scripts/dzg_layout.py）")
            key = ("layout",) + _sig(p)
            if key not in _FP_CACHE:
                import hashlib
                _FP_CACHE[key] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            object.__setattr__(self, "layout_fingerprint", _FP_CACHE[key])
        return self

    @model_validator(mode="after")
    def _fill_col_slots_fingerprint(self):
        if self.col_slots and not self.col_slots_fingerprint:
            p = _layout_path(self.col_slots)
            if not p.exists():
                raise ValueError(f"col_slots 开着但表不存在：{p}（先跑 scripts/ref_col_slots.py）")
            key = ("col_slots",) + _sig(p)
            if key not in _FP_CACHE:
                import hashlib
                _FP_CACHE[key] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            object.__setattr__(self, "col_slots_fingerprint", _FP_CACHE[key])
        if self.col_slots:
            object.__setattr__(self, "col_slots_version", col_slots_header(self.col_slots)["version"])
        return self

    @model_validator(mode="after")
    def _fill_alt_cuts_fingerprint(self):
        if self.alt_cuts and not self.alt_cuts_fingerprint:
            p = _layout_path(self.alt_cuts)
            if not p.exists():
                raise ValueError(f"alt_cuts 开着但表不存在：{p}（先跑 scripts/yolo_alt_cuts.py）")
            key = ("alt_cuts",) + _sig(p)
            if key not in _FP_CACHE:
                import hashlib
                _FP_CACHE[key] = hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            object.__setattr__(self, "alt_cuts_fingerprint", _FP_CACHE[key])
        return self

    @model_validator(mode="after")
    def _apply_cut_repair(self):
        if self.cut_repair:
            for k_, v_ in CUT_REPAIR.items():
                if not getattr(self, k_):
                    object.__setattr__(self, k_, v_)
        return self

    @model_validator(mode="after")
    def _fill_roster_ref_fingerprint(self):
        if self.roster_ref_corpus and self.roster_ref_pins and not self.roster_ref_fingerprint:
            from ..core.workspace import corpus_path
            from .context_decide import corpus_fingerprint
            dz = corpus_path(self.roster_ref_corpus)
            files = sorted(dz.glob("[0-9][0-9][0-9][0-9].jsonl")) if dz.is_dir() else [dz]
            object.__setattr__(self, "roster_ref_fingerprint", corpus_fingerprint(
                [*map(str, files), str(corpus_path(self.roster_ref_pins))]))
        return self

    @model_serializer(mode="wrap")
    def _drop_off_switches(self, handler, info):
        """缺省关的开关不进 dump（同 `border_detect`）：没开的书 `params_hash` 与加这些字段之前（v0.4.5）逐位相同，
        冻结册升 cv 版本不会被判成「参数变了」报警（D 10-19）。开着时照常进指纹。"""
        d = handler(self)
        hashing = bool((info.context or {}).get("hash"))
        if not isinstance(d, dict):
            return d
        if self.straddle_merge is None:
            d.pop("straddle_merge", None)
        if not (self.roster_ref_corpus and self.roster_ref_pins):
            for k in ("roster_ref_corpus", "roster_ref_pins", "roster_ref_fingerprint"):
                d.pop(k, None)
        for k, extra in _DROP_IF_OFF.items():
            if not getattr(self, k):
                d.pop(k, None)
                for k_ in extra:
                    d.pop(k_, None)
        for k in _DROP_IF_ON:
            if getattr(self, k):
                d.pop(k, None)
        for k, v in _DROP_IF_DEFAULT.items():
            if getattr(self, k) == v:
                d.pop(k, None)
        if not self.lattice:
            for k_ in ("lattice", "lattice_win", "lattice_per_win", "lattice_max_mult", "lattice_keep", "lattice_judge",
                       "lattice_n_alt"):
                d.pop(k_, None)
        else:
            d["lattice_rev"] = _lattice.LATTICE_REV      # 候选出法一改，只让开了的书判过期
        if self.thin_strip_fix:
            from ..impl.keben.thin_strip import THIN_STRIP_REV   # 不进 code_deps：开着时才把修订号记进 dump
            d["thin_strip_rev"] = THIN_STRIP_REV
        if self.end_ink_absorb:
            from ..seg.end_absorb import END_ABSORB_REV   # 不进 code_deps：开着时才把修订号记进 dump
            d["end_ink_absorb_rev"] = END_ABSORB_REV
        if self.cover_tpl_dp:
            # 不进 code_deps（keben 步的 code_deps 不许含 impl.wenben，test_wenben_impl）：开着时才把修订号记进 dump，DP 出法一改只让开了的书判过期
            import importlib
            d["cover_tpl_rev"] = importlib.import_module("open_guji_cv.impl.wenben.tpl_dp").REV
        if self.big_head:
            d["big_head_rev"] = _big_head.BIG_HEAD_REV   # 并格判据一改，只让开了的书判过期
        if not self.alt_cut:
            d.pop("alt_cut", None)
        else:
            # 开了的书改备选出法要重切：修订号进 dump，只让开了的书判过期（关着的书 dump 不变，代码改动登 code_equiv）。
            # 2：有字格全同（只差空格框、格号）不出备选（`_alt_same_ink_cells`，史記 r43 09:194:5）
            d["alt_cut_rev"] = ALT_CUT_REV
        if not self.jiazhu_pair_check and hashing:
            d.pop("jiazhu_pair_check", None)
        if "jiazhu_rows" not in self.model_fields_set or not self.jiazhu_rows:
            # 缺省开（12-06 CV0 开关审计）：没写键的书指纹同缺省关时；书层写 false 的只在算指纹时去键（普通 dump 留关值，重建参数不落回缺省开）；
            # 书层显式写 true 的书（史記、汉书、文淵閣、脉经）仍带键，指纹不变。
            if self.jiazhu_rows or hashing:
                d.pop("jiazhu_rows", None)
        if "blank_column_grid" not in self.model_fields_set or not self.blank_column_grid:
            # 缺省开（11-30 CV0）只在弹性 DP 无解的空栏列起作用：没写这个键的书、书层写 false 的书，指纹都与缺省关时相同，
            # 不判过期；书层显式写 true 的书（真有空栏列要重切的，如朱楓林集 1 册 p113）进指纹、照常过期。
            # 写 false 的只在算指纹时去键：普通 dump 留着，重建参数时才不会落回缺省开。
            if self.blank_column_grid or hashing:
                d.pop("blank_column_grid", None)
        if self.roster_frag_fix or hashing:
            d.pop("roster_frag_fix", None)
        if self.roster_dense_refit or hashing:
            d.pop("roster_dense_refit", None)
        if self.jiazhu_net == "jiazhu_net_v3" or hashing:
            # 缺省开（12-02 CV2，CV0 定）：没写键／写缺省值的书指纹与缺省关时相同、不判过期（出过 v0.1 的册只标过期不重跑）；
            # 写空串关掉的书普通 dump 留着 ""，重建参数时才不会落回缺省开，算指纹时去键
            d.pop("jiazhu_net", None)
        if self.cut_repair or hashing:
            d.pop("cut_repair", None)      # 展开后的各项照常进 dump，开关本身不进（同值的老写法指纹一致）；写 false 的普通 dump 留着，重建时不落回缺省开
        if self.page_map == "off":
            d.pop("page_map", None)
            d.pop("page_map_fingerprint", None)
        if self.page_map != "pins" and self.page_map_ref != "column_text":
            d.pop("page_map_pins", None)
        if self.page_map_ref == "column_slots":
            d.pop("page_map_ref", None)
            d.pop("page_map_ref_file", None)
        return d

    @field_validator("cut_judge_scale")
    @classmethod
    def _check_judge_scale(cls, v: float) -> float:
        # 0.4 判官已崩（字太小），再小没有意义；大于 1 等于放大，画布装不下
        if not (0.3 < v <= 1.0):
            raise ValueError(f"row_segment.cut_judge_scale 要在 (0.3, 1.0] 内，给了 {v}")
        return v

    @model_validator(mode="after")
    def _fill_judge_fingerprint(self):
        # 与 glyph_match.GlyphMatchParams.db_fingerprint 同一套路：模型是外部可变状态，
        # 不进指纹的话换了权重产物还显示 fresh。权重缺失时为空串 → 与裁判可用时指纹不同。
        if self.cut_judge in ("unet", "unet_f64") and not self.judge_fingerprint:
            fp = ckpt_fingerprint()
            object.__setattr__(self, "judge_fingerprint", fp + (":f64" if fp and self.cut_judge == "unet_f64" else "")
                               + (scale_suffix(self.cut_judge_scale) if fp else ""))
        # 字形库精修：只在开关开着时解析库路径、填指纹——关着时参数逐字段不变（同 seed_admit.human_fingerprint）
        if self.roster_glyph_refine or self.cover_tpl_dp:
            if not self.roster_glyph_db:
                from ..core.workspace import glyph_db_path
                object.__setattr__(self, "roster_glyph_db", str(glyph_db_path()))
            if not self.roster_glyph_fingerprint:
                from .glyph_match import db_fingerprint
                object.__setattr__(self, "roster_glyph_fingerprint", db_fingerprint(self.roster_glyph_db))
        return self


def _sealed_title_trial(pc: PageCells, sealed: set[int], refs: dict) -> set[int]:
    """压印的题名列里该试去印点重切的：有整理本行（单一纯文本、字数已知），且格网切出的非空白格数≠字数。"""
    import re

    def n_ref(c: int) -> int:
        line = refs.get(c)
        return -1 if not line or "<" in line else len(re.sub(r"[\s\u3000]", "", line))
    return {cc.col for cc in pc.columns if cc.col in sealed and n_ref(cc.col) > 0
            and sum(1 for x in cc.cells if x.kind != "blank") != n_ref(cc.col)}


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
                   "open_guji_cv.impl.keben.boundary_net", "open_guji_cv.impl.keben.jiazhu_net", "open_guji_cv.seg.guanxian_cut"),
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
        _lax2 = {k_ for k_, kw_ in (("jiazhu_dense_rows", "dense_rows"), ("straight_seam_ink", "straight_seam_ink"),
                                    ("forced_jz_net_veto", "forced_jz_net_veto"))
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
        if p.jiazhu_cc_min != 500 and "jiazhu_cc_min" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_cc_min：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_span_t != 0.75 and "jiazhu_span_t" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_span_t：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_edge_trim and "jiazhu_edge_trim" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_edge_trim：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_tail_widen and "jiazhu_tail_widen" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_tail_widen：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_seam_prior and "jiazhu_seam_prior" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_seam_prior：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        jiazhu_pair_check = p.jiazhu_pair_check and "jiazhu_pair_check" in inspect.signature(segment_column).parameters
        if p.jiazhu_pair_check and not jiazhu_pair_check and "jiazhu_pair_check" in p.model_fields_set:
            raise ValueError(f"row_segment.jiazhu_pair_check：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_net and "jiazhu_net" not in p.model_fields_set and importlib.util.find_spec("torch") is None:
            p = p.model_copy(update={"jiazhu_net": ""})      # 缺省开、本机没装 torch（只有写了键才要求 torch）：当关
        if p.jiazhu_seam_snap and "jiazhu_seam_snap" not in inspect.signature(segment_column).parameters:
            if "jiazhu_seam_snap" not in p.model_fields_set:
                p = p.model_copy(update={"jiazhu_seam_snap": 0.0})
            else:
                raise ValueError(f"row_segment.jiazhu_seam_snap：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_cut_cost and "jiazhu_cut_w" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.jiazhu_cut_cost：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.nested_pair_gate and "nested_pair_gate" not in inspect.signature(segment_column).parameters:
            raise ValueError(f"row_segment.nested_pair_gate：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.jiazhu_net and "jiazhu_net" not in inspect.signature(segment_column).parameters:
            if "jiazhu_net" not in p.model_fields_set:
                p = p.model_copy(update={"jiazhu_net": ""})      # 缺省开、本册套书不支持：当关
            else:
                raise ValueError(f"row_segment.jiazhu_net：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if not p.jiazhu_net and p.forced_jz_net_veto and "forced_jz_net_veto" not in p.model_fields_set:
            p = p.model_copy(update={"forced_jz_net_veto": False})      # 缺省开的 forced_jz_net_veto 要 jiazhu_net：书层没显式写、本册没有 jiazhu_net 时当关
        if p.nested_note_split:
            if not p.jiazhu_net:
                raise ValueError("row_segment.nested_note_split：要 jiazhu_net 开着（用分类器的「大字」概率排除整字误报）")
            if "nested_note" not in inspect.signature(segment_column).parameters:
                raise ValueError(f"row_segment.nested_note_split：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        if p.forced_jz_net_veto:
            if not p.jiazhu_net or "forced_jz_net_veto" not in inspect.signature(segment_column).parameters:
                if "forced_jz_net_veto" not in p.model_fields_set:
                    p = p.model_copy(update={"forced_jz_net_veto": False})
                elif not p.jiazhu_net:
                    raise ValueError("row_segment.forced_jz_net_veto：要 jiazhu_net 开着（用分类器的「大字」概率）")
                else:
                    raise ValueError(f"row_segment.forced_jz_net_veto：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        for k_ in ("cut_gap_keep_glyph", "cut_white_row", "straight_seam_ink", "cut_glyph_line", "adopt_rel", "adopt_rel_min", "cut_blob_settle"):
            if getattr(p, k_) and k_ not in inspect.signature(segment_column).parameters:
                raise ValueError(f"row_segment.{k_}：本册套书的 {RB.__name__}.segment_column 没有这个参数")
        gate: GateManifest = ctx.product("column_geometry", page)
        wins: PageWindows = ctx.product("column_windows", page)
        page_w = wins.page_size[0]
        if p.period_frame_check > 0 and gate.period:
            # 页周期×格数对账（批 B 格高①）：稀疏页周期被锁在 70（汉书13 p89 实 121）时，各列版框高÷格数的中位数与页周期
            # 向下偏离超过 `period_frame_check` 就改用它（只改向下崩塌；短框页不缩周期）
            _fp = sorted((float(c_.border_bottom) - max(0.0, float(c_.border_top or 0.0))) / n_body
                         for c_ in gate.columns if c_.border_bottom and (not p.only_admitted or c_.admitted))
            if len(_fp) >= 3:
                _med = _fp[len(_fp) // 2]
                if _med > 0 and (_med - gate.period) / _med > p.period_frame_check and abs(_fp[0] - _fp[-1]) / _med < 0.1:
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
                                                 img_of=lambda c_: ctx.image("column_image", column_key(page, c_)), ink_threshold=p.ink_threshold,
                                                 nogeom=p.manual_nogeom, book=ctx.book.id, follow_window=p.manual_follow_window,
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
        # 书级钩子（2026-11-10 搬出共用 Step）：雙行小注（`impl/keben/jiazhu_step`）、大印下剔印泥（`impl/keben/seal_ink`）。
        # 缺省实现什么都不做；史記书仓 code/ 覆盖。
        import importlib
        from ..core.seg_set import resolve
        _step_impl = importlib.import_module(resolve(ctx.book, _JZ_STEP))
        _seal_impl = importlib.import_module(resolve(ctx.book, _SEAL_INK))
        free_split = getattr(_step_impl, "free_split", None)
        row_split = getattr(_step_impl, "row_split", None)
        _dense_rows = None
        if p.jiazhu_dense_rows and p.jiazhu_rows:
            from ..impl.keben.jiazhu_split import dense_rows as _dense_rows
        # 雙行小注逐步切（史記）：本页各列整理本的夹注段分法；缺省实现返回 None（不切）
        step_notes = None
        if p.jiazhu_rows and p.roster_ref_corpus and p.roster_ref_pins:
            from ..core.workspace import corpus_path
            step_notes = _step_impl.page_note_runs(corpus_path(p.roster_ref_corpus), corpus_path(p.roster_ref_pins),
                                                   ctx.book.id, page)
        # 等距格网（impl/keben/row_grid）：只给逐列格位先验命中的页算，是那里的候选格网之一
        grids = {}
        # 印框（列端表空格记空的判据之一）：同样只给格位先验命中的页用
        seals = _page_seals(ctx, page) if any(pg_ == page for (pg_, _c) in layout) else []
        if gate.period is not None and any(pg_ == page for (pg_, _c) in layout):
            grid_cols = []
            for gc in gate.columns:
                if p.only_admitted and not gc.admitted:
                    continue
                gimg = ctx.image("column_image", column_key(page, gc.col))
                grid_cols.append(dict(col=gc.col, img=gimg, content_x=gc.content_x or (0, gimg.shape[1]),
                                      border_top=gc.border_top, border_bottom=gc.border_bottom,
                                      n_raised=max(p.n_raised, getattr(gc, "n_raised_hint", 0) or 0)))
            grids = fit_page_grids(grid_cols, gate.period, p.ink_threshold)
        out: list[ColumnCells] = []
        alt_out: list[ColumnCells] = []
        for gc in gate.columns:
            # 逐列格数：页级参数与闸给的 hint 取大者。hint 是「这一列墨跨度
            # 装得下几个字」（见 GateColumn.n_raised_hint）——同一页上有的抬头列
            # 多一格、有的不多，页级参数给不出这个差别，DP 只能丢掉首字。
            n_raised_col = max(p.n_raised, getattr(gc, "n_raised_hint", 0) or 0)
            hr_verdict = book_head_raise.get((page, gc.col))
            if hr_verdict is not None:
                n_raised_col = hr_verdict
            # 版框装不下 n_body 格的页（vol01/5 只有 20 行）按实际行数切，见
            # row_boundaries.effective_body_slots
            n_body_col = effective_body_slots(n_body, gc.border_top, gc.border_bottom, gate.period, tol=p.body_slots_tol)
            # 人裁逐列字数覆盖优先于上面两条自动判据——人是终审，跟
            # `_apply_resolved_cut` 里"人裁收敛成功就不再是升级"同一条纪律。
            slot_override = book_slots.get((page, gc.col))
            if slot_override is not None:
                n_body_col = slot_override.n_slots
            # 逐列字数表（`col_slots`）：没有人裁逐列字数的列按表的格数切；本列带别的人裁（钉线、强制正文／小注等）也不套
            auto_slots = None
            n_body_plain = n_body_col
            if slot_override is None and col_slots_tab:
                row_cs = col_slots_tab.get((page, gc.col))
                n_cs = row_cs.get("n") if row_cs else None
                if isinstance(n_cs, int) and n_cs > 0 and not ov.column(page, gc.col).blocks_layout:
                    auto_slots = row_cs
                    n_body_col = n_cs
            col_resolved = {slot: kind for (pg, col, slot), kind in book_resolved.items()
                            if pg == page and col == gc.col}
            # 带任何人裁（逐列字数、切点、钉线、强制正文/小注）的列：人裁都按格号记，下面三个结构先验
            # 一改格数或抬头级数，格号就对不上，所以一律不动（人裁为终裁）
            human_col = ov.column(page, gc.col).blocks_layout
            # 逐列格位先验（layout_prior）：抬头级数按表定（不只往上补——闸给书名列多加的那格
            # 抬头余量会让书名首字编成 -1、整列格号差一格），DP 加逐格掩码，夹注 / 正文格强制
            lay = _layout_row(layout, page, gc.col, p.layout_gap_cols_empty, p.layout_tail_empty) if not human_col else None
            in_table = lay is not None
            top_slack = gc.top_slack
            lay_kw: dict = {}
            forced_jz = book_forced_jz.get((page, gc.col))
            forced_main = book_forced_main.get((page, gc.col))
            lay_alt = None     # 闸版格网（抬头级数听闸、表只管格的有无），见下
            gate_raised = n_raised_col
            occ: set = set()   # 版式先验占了的格位（lay 为 None 时不用）
            lay_cuts: "list[float] | None" = None
            lay_cuts_dy = 0.0
            if lay is not None:
                if hr_verdict is not None:
                    lay = _reraise(lay, hr_verdict)
                occ = set(lay["slots"])
                want = int(lay.get("raised", 0))
                if want != n_raised_col:
                    lay_alt = (n_raised_col, gc.top_slack, {s for s in occ if s > 0 or s >= -n_raised_col})
                n_raised_col = want
                if p.layout_slots_grow and occ and max(occ) > n_body_col:
                    n_body_col = max(occ)
                # 格位表人定格线（`cuts`，见 `_layout_cuts`）：格数照线；表里没写这个键的列产物不变
                if lay.get("cuts") is not None:
                    img_l = ctx.image("column_image", column_key(page, gc.col))
                    col_h_now = int(img_l.shape[0])
                    wrec_l = wins.column(gc.col)
                    mapper_l = None if wrec_l is None else ColumnMapper.of(page_w, wrec_l)
                    lay_cuts = _layout_cuts(lay, col_h_now, want, mapper_l, img_l.shape[1] / 2.0)
                    if lay_cuts is not None:
                        n_body_col = len(lay_cuts) - 1 - want
                        if lay_cuts != [float(y) for y in lay["cuts"]]:
                            lay_cuts_dy = round(max(abs(a - float(b)) for a, b in zip(lay_cuts, lay["cuts"])), 1)
                top_slack = gc.border_top if want else gc.top_slack
                def _lkw(lay_, occ_, nb_, nr_):
                    return _layout_kw(lay_, occ_, nb_, nr_, use_runs_spec=p.use_dzg_runs_spec, seg_params=_sig)
                lay_kw, forced_jz, forced_main = _lkw(lay, occ, n_body_col, n_raised_col)
            base = dict(col=gc.col, n_body_slots=n_body_col, n_raised=n_raised_col,
                        period=gate.period, ref_w=gate.ref_w, content_x=gc.content_x,
                        border_top=gc.border_top, border_bottom=gc.border_bottom,
                        top_slack=top_slack)
            if p.only_admitted and not gc.admitted:
                out.append(ColumnCells(ok=False, error="未过交接闸: " + "; ".join(gc.reject), **base))
                continue
            if gate.period is None:
                out.append(ColumnCells(ok=False, error="页级 period 缺失", **base))
                continue
            img = ctx.image("column_image", column_key(page, gc.col))
            inkcut = False
            if _seal_impl.inkcut is not None and seals and lay is not None:
                wrec0 = wins.column(gc.col)
                if wrec0 is not None:
                    mapper0 = ColumnMapper.of(page_w, wrec0)
                    if _under_stain(seals, mapper0, gc.content_x or (0, img.shape[1]), gc.border_top, gate.period):
                        rows_ = _seal_rows(seals, mapper0, gc.content_x or (0, img.shape[1]), img.shape[0])
                        if rows_ is not None:
                            img = _seal_impl.inkcut(img, rows_, p.ink_threshold, notes=bool(lay.get("notes")))
                            inkcut = True
            # 先粗后精（2026-11-03，全唐文 CPU 提速）：下面挑格网要把一列切十几遍（表／闸抬头／挪一格／等距格网／挤格逐条去线），
            # 每遍都跑折线候选（find_seam）和 U-Net 判官——全唐文册06 p27 一页 339 次前向，落进产物的切点只有 15 个。
            # 挑格网的打分（_split_chars／_mask_misses／_uneven／_cut_rows／_merged_cuts／_blank_frame_junk）和
            # C/D 字数先验只看格的 y0/y1/kind/slot；折线与判官只写 seam_top/seam_bottom 和 cut_candidates，不动格的 y0/y1/kind。
            # 所以试切一律 seam_band=0、不叫判官，挑定之后对中选的那一遍按原参数重切一次，再补上列端记空（_blank_frame_junk
            # 原地改 kind，重切出来的是新对象）。产物逐字节不变（code_equiv 验证）。
            nojz = [False]                  # alt_nojz 的备选那一遍：不认雙行小注

            def _seg(n_body: int, alt: tuple | None = None, grid: bool = False, bounds: list[float] | None = None,
                     final: bool = False, lam: float | None = None):
                n_r, t_s, l_kw, f_jz, f_main = (alt if alt is not None else
                                                (n_raised_col, top_slack, lay_kw, forced_jz, forced_main))
                _per = gate.period
                _sc_tab = (p.slots_scale.get(str(n_body + n_r)) if p.slots_scale and (
                    (slot_override is not None and not slot_override.uniform)
                    or (auto_slots is not None and auto_slots.get("uniform") is False)) else None)
                if (p.slots_frame_period and gc.border_bottom
                        and ((slot_override is not None and not slot_override.uniform)
                             or (auto_slots is not None and auto_slots.get("uniform") is False))):
                    # 题署小字列（34 字挤进 25 格的版框）：周期取版框高÷格数，不用页周期（见参数说明）
                    _per = (float(gc.border_bottom) - max(0.0, float(gc.border_top or 0.0))) / (n_body + n_r)
                res = segment_column(
                    img, period=_per, n_body_slots=n_body, n_raised=n_r,
                    border_top=gc.border_top, border_bottom=gc.border_bottom, ref_w=gate.ref_w,
                    top_slack=t_s, content_x=gc.content_x,
                    ink_threshold=p.ink_threshold, min_ink_ratio=p.min_ink_ratio,
                    raise_tol=p.raise_tol, detect_jiazhu=p.detect_jiazhu and not nojz[0], seam_band=p.seam_band if final else 0,
                    resolved_cuts=col_resolved or None, cut_judge=judge if final else None,
                    pinned_cuts={s_: y_ for (pg_, c_, s_), y_ in book_pins.items()
                                 if pg_ == page and c_ == gc.col} or None,
                    forced_solo=book_solo.get((page, gc.col)),
                    forced_jiazhu=f_jz,
                    forced_main=f_main,
                    detect_bottom_bar=p.detect_bottom_bar,
                    grid_bounds=bounds if bounds is not None else grids[gc.col].bounds(n_body, n_r) if grid else None, **l_kw,
                    **({"dash_blank": (p.dash_h_frac, p.dash_w_frac)} if p.dash_blank else {}),
                    **({"jiazhu_rows": True} if p.jiazhu_rows and final else {}),
                    **({"free_split": free_split} if p.jiazhu_rows and free_split is not None and final else {}),
                    **({"row_split": row_split} if p.jiazhu_rows and row_split is not None and final else {}),
                    **({"dense_rows": _dense_rows} if _dense_rows is not None and final else {}),
                    **({"jiazhu_single_head": True} if p.jiazhu_single_head and _legacy_qtw else {}),
                    **({"jiazhu_half_a": True} if p.jiazhu_half_a and _legacy_qtw else {}),
                    **hook_kw,
                    **({"snap_cut": p.snap_cut} if p.snap_cut and final else {}),
                    **({"head_frag_fold": p.head_frag_fold} if p.head_frag_fold and final else {}),
                    **({"slot_scale": _sc_tab} if _sc_tab else {}),
                    **({"cut_gap_guard": p.cut_gap_guard} if p.cut_gap_guard and final else {}),
                    **({"cut_free_seam": p.cut_free_seam} if p.cut_free_seam and final else {}),
                    **{k_: getattr(p, k_) for k_ in ("cut_gap_keep_glyph", "cut_white_row", "straight_seam_ink", "cut_glyph_line", "adopt_rel", "adopt_rel_min", "cut_blob_settle")
                       if getattr(p, k_) and final},
                    **({"jiazhu_cc_min": p.jiazhu_cc_min} if p.jiazhu_cc_min != 500 else {}),
                    **({"jiazhu_span_t": p.jiazhu_span_t} if p.jiazhu_span_t != 0.75 else {}),
                    **({"jiazhu_edge_trim": p.jiazhu_edge_trim} if p.jiazhu_edge_trim else {}),
                    **({"jiazhu_seam_prior": p.jiazhu_seam_prior} if p.jiazhu_seam_prior else {}),
                    **({"jiazhu_tail_widen": p.jiazhu_tail_widen} if p.jiazhu_tail_widen else {}),
                    **({"jiazhu_pair_check": True} if jiazhu_pair_check else {}),
                    **({"jiazhu_pair_wide_aspect": p.jiazhu_pair_wide_aspect} if p.jiazhu_pair_wide_aspect and jiazhu_pair_check else {}),
                    **({"jiazhu_wide_guard": True} if p.jiazhu_wide_guard and p.jiazhu_pair_wide_aspect and jiazhu_pair_check else {}),
                    **({"jiazhu_left_solo": True} if p.jiazhu_left_solo and p.jiazhu_pair_wide_aspect and jiazhu_pair_check else {}),
                    **({"jiazhu_net": p.jiazhu_net} if p.jiazhu_net else {}),
                    **({"nested_pair_gate": p.nested_pair_gate} if p.nested_pair_gate and p.jiazhu_net else {}),
                    **({"nested_note": True} if p.nested_note_split and p.jiazhu_net else {}),
                    **({"forced_jz_net_veto": True} if p.forced_jz_net_veto and p.jiazhu_net else {}),
                    **({"jiazhu_seam_snap": p.jiazhu_seam_snap} if p.jiazhu_seam_snap else {}),
                    **({"jiazhu_cut_w": p.jiazhu_cut_cost} if "jiazhu_cut_w" in inspect.signature(segment_column).parameters else {}),
                    **({"lam": lam} if lam is not None else
                       {"lam": NONUNIFORM_LAM} if (slot_override is not None and not slot_override.uniform)
                       or (auto_slots is not None and auto_slots.get("uniform") is False) else {}))
                if res is not None and not final:
                    res._explore = (n_body, alt, grid, bounds)     # 试切的参数，_finalize 照着重切
                return res

            def _junk(res, *args) -> int:
                res._junk = args                                    # 列端记空的参数，重切后照样补
                return _blank_frame_junk(img, res.cells, *args)

            bnet_flags: list[str] = []

            def _finalize(res):
                """试切结果 → 按同样参数带折线与判官重切（再补列端记空）；不是试切出来的原样返回。"""
                a = getattr(res, "_explore", None)
                if a is None:
                    return res
                n_body, alt, grid, bounds = a
                if p.boundary_net and lay_cuts is None and not human_col:
                    # 字间界线判官：只重排正文字｜正文字的内部线，格数不变（见参数说明）
                    rb_ = _bnet.refine_bounds(p.boundary_net, img, res.content_x or gc.content_x, res.cells, gate.period,
                                              p.boundary_net_p, swap=p.boundary_net_swap,
                                              mixed=p.boundary_net_mixed, pmin=p.boundary_net_pmin,
                                              swap_padd=p.boundary_net_swap_padd)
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
                        if _bnet_bounds_fit(nb, n_body, alt[0] if alt is not None else n_raised_col):
                            bounds, grid = nb, False
                            bnet_flags.append("boundary_net：" + "；".join(f"{o}→{n_}（{po}→{pn}）" for _, o, n_, po, pn in log_))
                out_ = _seg(n_body, alt, grid=grid, bounds=bounds, final=True)
                j = getattr(res, "_junk", None)
                if j is not None:
                    _blank_frame_junk(img, out_.cells, *j)
                return out_
            # 人定格线：照线切，不跑 DP、不比候选格网（下面整段候选挑选跳过）
            r = _seg(n_body_col) if lay_cuts is None else _seg(n_body_col, bounds=lay_cuts)
            prior_flags: list[str] = []
            if auto_slots is not None and r is None and lay_cuts is None:
                # 表的格数 DP 切不出来（格数与列高配不上）：退回册的格数，不让表把一列切丢
                prior_flags.append(f"{COL_SLOTS_UNFIT_FLAG}（表 {n_body_col} 格）")
                r, n_body_col, auto_slots = _seg(n_body_plain), n_body_plain, None
                base = dict(base, n_body_slots=n_body_col)
            if auto_slots is not None:
                # 图像复核：表只是提议。表说比册多一格（有一格并了两字）时，按册的格数切出来，表点名的那格（`at`）或上下邻格
                # 的墨高应当明显高过本列一般的字（两个字叠在一格里）；都不高，多半是列末并排的两个小字（小注「千金」之类，
                # 参校本数成两个字，横着切不开）——不套，照册的格数切，打旗留痕
                r_plain = (_seg(n_body_plain) if lay_cuts is None and r is not None and n_body_col > n_body_plain
                           and isinstance(auto_slots.get("at"), int) else None)
                tall = (_stacked_cell(img, r_plain.cells, auto_slots["at"], gc.content_x, p.ink_threshold)
                        if r_plain is not None else None)
                r_split = None
                if r_plain is not None and tall is not None and not _cut_lands_in(r.cells, tall):
                    # 第二道：按表切出来，多的那一刀要真切在叠字格里。弹性 DP 只管总格数，可能把刀下在别的字上
                    # （脉经 2 册 73:10：「一止」仍并着，「手」被劈开）。这时不重排整列：留着册格数切出的格线，
                    # 只在叠字格两字之间的缝上补一刀；找不到缝才不套
                    vy = _stack_valley(img, tall, gc.content_x, p.ink_threshold)
                    if vy is not None:
                        cuts = sorted([float(b) for b in r_plain.boundaries] + [vy])
                        r_split = _seg(n_body_col, bounds=cuts) if len(cuts) == len(r.boundaries) else None
                if r_split is not None and _cut_lands_in(r_split.cells, tall):
                    r, lay_cuts = r_split, cuts
                    prior_flags.append(f"{COL_SLOTS_SPLIT_FLAG}（{n_body_col} 格）")
                elif r_plain is not None and (tall is None or not _cut_lands_in(r.cells, tall)):
                    prior_flags.append(f"{COL_SLOTS_REJECT_FLAG if tall is None else COL_SLOTS_MISS_FLAG}（表 {n_body_col} 格）")
                    r, n_body_col, auto_slots = r_plain, n_body_plain, None
                    base = dict(base, n_body_slots=n_body_col)
                else:
                    prior_flags.append(f"{COL_SLOTS_FLAG}（{n_body_col} 格）")
            if lay is not None and lay.get("cuts") is not None:
                prior_flags.append(("layout_cuts：格线按表" + (f"（页坐标锚换算，格线最多动 {lay_cuts_dy:g}px）" if lay_cuts_dy else ""))
                                   if lay_cuts is not None
                                   else "layout_cuts_stale：表的格线与列图高或格号对不上，没套")
            if lay_cuts is not None and r is not None:
                # 列端记空照旧（表空格里的框线、碎墨、透背墨）：同下面候选格网的 `_junk`
                wrec_c = wins.column(gc.col)
                mapper_c = None if wrec_c is None else ColumnMapper.of(page_w, wrec_c)
                nj = _junk(r, occ, gc.content_x, p.ink_threshold, gate.period,
                           _in_seal(seals, mapper_c, img, p.ink_threshold, stain_ink=not occ), _seal_impl.GAP_SLOTS_EMPTY)
                if nj:
                    prior_flags.append(f"layout_frame_junk：列端 {nj} 格的墨不像字（框线／碎墨／越界墨／印框），记空")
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
            if (p.no_table_raise_guard and lay is None and r is not None and lay_cuts is None and n_raised_col > p.n_raised
                    and hr_verdict is None and slot_override is None and auto_slots is None and not human_col):
                r0 = _seg(n_body_col, (p.n_raised, top_slack, lay_kw, forced_jz, forced_main))
                if r0 is not None:
                    def _bad(rr_):
                        """（矮碎格数, 劈字数）——抬头版比不抬头版多才算抬头版坏。"""
                        return (sum(1 for c_ in rr_.cells if c_.kind == "char" and not c_.sub
                                    and (c_.y1 - c_.y0) < RAISE_GUARD_FRAG * gate.period),
                                _split_chars(img, rr_.cells, gate.period, p.ink_threshold))
                    b1, b0 = _bad(r), _bad(r0)
                    # 不抬头版不能把首字丢到格外：第一格上方没有成片的墨（真抬头列，DP 不抬头只能丢首字）
                    y_first = max(0, int(min(c_.y0 for c_ in r0.cells)))
                    _g = img if img.ndim == 2 else img.mean(axis=2)
                    ink_above = int((_g[:y_first, int(_g.shape[1] * 0.1):int(_g.shape[1] * 0.9)] < p.ink_threshold).any(axis=1).sum())
                    def _cink(rr_):
                        cs_ = sorted(rr_.cells, key=lambda c_: c_.y0)
                        x0_, x1_ = int(gc.content_x[0]), max(int(gc.content_x[0]) + 1, int(gc.content_x[1]))
                        return sum(float((_g[max(0, min(_g.shape[0] - 1, int(round(c_.y0)))), x0_:x1_] < p.ink_threshold).mean())
                                   for c_ in cs_[1:])
                    better = (b0[0] < b1[0] or b0[1] < b1[1]) and b0[0] <= b1[0] and b0[1] <= b1[1]
                    tie_cleaner = (b0 == b1 and not gc.raised and float(gc.border_top or 0.0) <= 1.0
                                   and _cink(r0) <= _cink(r) - 0.08)
                    if ((better or tie_cleaner)
                            and len(_merged_cuts(img, r0.cells, gate.period, p.ink_threshold)) <= len(
                                _merged_cuts(img, r.cells, gate.period, p.ink_threshold))
                            and ink_above <= RAISE_GUARD_ABOVE * gate.period):
                        prior_flags.append(f"no_table_raise_off：无表列闸给抬头 {n_raised_col} 格，抬头版（矮碎格,劈字）{b1}、不抬头版 {b0}，取不抬头版")
                        r, n_raised_col = r0, p.n_raised
                        base = dict(base, n_raised=n_raised_col)
            if lay is not None and r is not None and lay_cuts is None:
                lay_rr = None    # `layout_raise_box` 那张候选用的重编表

                def _lay_of(why: str, _base=lay):
                    """候选格网配的表：重编过抬头的候选（及它挪一格、等距格网的派生）配重编表，其余配原表。"""
                    return lay_rr if lay_rr is not None and "layout_reraise_box" in why else _base
                cands = [(r, n_raised_col, top_slack, occ, "")]
                if lay_alt is not None:
                    n_r2, t_s2, occ2 = lay_alt
                    r2 = _seg(n_body_col, (n_r2, t_s2) + _lkw(lay, occ2, n_body_col, n_r2))
                    if r2 is not None:
                        cands.append((r2, n_r2, t_s2, occ2, f"layout_raise_gate：抬头按闸 {n_r2} 格（表 {int(lay.get('raised', 0))} 格）"))
                # 闸认出了抬头框、表记得更低：表的字整体挪到闸的级数再切一张（见 `layout_raise_box`）
                # 只认表的首字顶格（1 号格）的列：抬头列的首字一定在抬头格上，表首字前还空着格的是低起列，重编只会把空格挪进抬头位
                # （vol82 p217 c5–c7：上版框认错、本页框判反了，表首字在 3 号格）
                if (p.layout_raise_box and hr_verdict is None and gate_raised > int(lay.get("raised", 0))
                        and min(lay.get("slots") or [0]) == 1 and _raise_box_real(wins, gc.col, gate.period)):
                    lay_rr = _reraise(lay, gate_raised)
                    occ_rr = set(lay_rr["slots"])
                    r_rr = _seg(n_body_col, (gate_raised, gc.top_slack) + _lkw(lay_rr, occ_rr, n_body_col, gate_raised))
                    if r_rr is not None:
                        cands.append((r_rr, gate_raised, gc.top_slack, occ_rr,
                                      f"layout_reraise_box：表按闸抬头框重编到 {gate_raised} 格（表 {int(lay.get('raised', 0))} 格）"))
                # 表整列挪一格（表的字按先后不动、格号整体 ±1）：整理本的起格偶有差一格的（vol68 p31 c7–c9「右釋家類」
                # 首字在 2 号格、表记 3 号起；vol45 p17 c2、p24 c4 列末多一个空字格），格线不变、只是列端一头多一字一头少一字。照样打分，
                # 违表格数严格更少才选上（同分按原表）。
                for c_ in list(cands):
                    for d_ in (-1, 1):
                        occ_s = _shift_occ(c_[3], d_, n_body_col)
                        if occ_s is None:
                            continue
                        lay_s = _shift_lay(_lay_of(c_[4]), d_)
                        rs_ = _seg(n_body_col, (c_[1], c_[2]) + _lkw(lay_s, occ_s, n_body_col, c_[1]))
                        if rs_ is not None:
                            cands.append((rs_, c_[1], c_[2], occ_s, f"layout_shift{d_:+d}" + (f"（{c_[4]}）" if c_[4] else "")))
                if gc.col in grids:
                    for c_ in list(cands):
                        # 挪一格的候选要配挪过的表（夹注、半格按表的格号认，1.45 前等距格网配的是没挪的表）
                        lay_g = _shift_lay(_lay_of(c_[4]), int(c_[4][12:14])) if c_[4].startswith("layout_shift") else _lay_of(c_[4])
                        rg = _seg(n_body_col, (c_[1], c_[2]) + _lkw(lay_g, c_[3], n_body_col, c_[1]), grid=True)
                        if rg is not None:
                            cands.append((rg, c_[1], c_[2], c_[3], "uniform_grid" + (f"（{c_[4]}）" if c_[4] else "")))

                if p.layout_title_fit:
                    for c_ in list(cands):
                        if c_[4] and not c_[4].startswith("layout_shift"):
                            continue
                        lay_t = _shift_lay(_lay_of(c_[4]), int(c_[4][12:14])) if c_[4].startswith("layout_shift") else _lay_of(c_[4])
                        tb = _title_fit_bounds(img, lay_t, c_[3], n_body_col, c_[1], gc.content_x, gc.border_top,
                                               gc.border_bottom, gate.period, p.ink_threshold)
                        if tb is None:
                            continue
                        rt = _seg(n_body_col, (c_[1], c_[2]) + _lkw(lay_t, c_[3], n_body_col, c_[1]), bounds=tb)
                        if rt is not None:
                            cands.append((rt, c_[1], c_[2], c_[3], "layout_title_fit" + (f"（{c_[4]}）" if c_[4] else "")))

                def _score(c):
                    k_split = _split_chars(img, c[0].cells, gate.period, p.ink_threshold)
                    k_miss = _mask_misses(c[0].cells, c[3])
                    return (k_split + k_miss, k_split, _uneven(c[0].cells, gate.period),
                            _cut_rows(img, c[0].cells, p.ink_threshold))
                wrec = wins.column(gc.col)
                mapper = None if wrec is None else ColumnMapper.of(page_w, wrec)
                in_seal = _in_seal(seals, mapper, img, p.ink_threshold)
                in_seal_j = _in_seal(seals, mapper, img, p.ink_threshold, stain_ink=True)   # 表说整列空的列另认印边墨
                junk = [_junk(c[0], c[3], gc.content_x, p.ink_threshold, gate.period, in_seal if c[3] else in_seal_j,
                              _seal_impl.GAP_SLOTS_EMPTY)
                        for c in cands]
                scores = [_score(c) for c in cands]
                # 大印压着列首：格网直接取表的等距格网，不比坏格（见上「大印下的列」）
                # 剔过印泥（书级 `seal_ink.inkcut`）：印泥已从列图里抹掉，照常按打分挑格网（不再硬取等距格网）；但带小注的列不认「表挪一格」——
                # 抹过的印下空白让挪一格的格网少劈一个字就胜出，大字整列错一格、印上多出空格（01:54 c3）
                if inkcut and lay.get("notes"):
                    big = (1 << 30,) * 4
                    scores = [big if "layout_shift" in c[4] else scores[i_] for i_, c in enumerate(cands)]
                stained = not inkcut and in_seal is not None and _under_stain(
                    seals, mapper, gc.content_x or (0, img.shape[1]), gc.border_top, gate.period)
                best = next((i for i, c in enumerate(cands) if c[4] == "uniform_grid"), None) if stained else None
                if best is not None:
                    # 大印下也认表挪一格的等距格网，但只比违表格数（劈字、穿字在印泥里量不准），严格更少才换
                    sh = [i for i, c in enumerate(cands) if c[4].startswith("uniform_grid（layout_shift")]
                    # 重编过抬头的等距格网（`layout_raise_box`）同分优先：抬头框是图上量出来的（`_raise_box_real`），表的起格是抄来的
                    rr_u = [i for i, c in enumerate(cands) if c[4].startswith("uniform_grid（layout_reraise_box")]
                    best = min([best] + sh + rr_u, key=lambda i: (scores[i][0] - scores[i][1], i not in rr_u, i))
                    # 挤格列（字比 21 格多、字距不匀）在大印下也有：等距格网在印外劈了一串字时，不再硬取等距格网（vol48 p34 c2、
                    # vol46 p106 c9）。印泥只让印框里的格量不准，所以只数印外的劈字：比按打分挑出的格网多 STAIN_GRID_MARGIN 条
                    # 以上就按打分挑。卷首叶题列字都在印里，印外没字可劈，照旧取等距格网（vol28 p1 c1）。
                    def _split_out(i):
                        return _split_chars(img, [c for c in cands[i][0].cells if not in_seal(c)], gate.period, p.ink_threshold)
                    plain_ = min((i for i, c in enumerate(cands) if "layout_shift" not in c[4]), key=lambda i: (scores[i], i))
                    if _split_out(best) - _split_out(plain_) >= STAIN_GRID_MARGIN:
                        best, stained = None, False
                if best is None:
                    # 缺省只在现有候选个个都劈字时才请无先验格网出场；`layout_off_always`（书级）开时不看这一条——劈字只数像一个字的大连通体，
                    # 多块拼成的字（碑、百、於）被按表多切一格也数不出来（全唐文开竖线跟踪后 039 31:9、055 49:1、067 64:6）
                    if p.layout_off_always or min(s_[1] for s_ in scores) > 0:
                        r3 = _seg(n_body_col, (gate_raised, gc.top_slack, {}, None, None))
                        # 无先验格网格高不能比现有候选更不匀：少的那个字若是空白被压矮、两字并进一格挤出来的，不是表多了字
                        if (r3 is not None and _n_chars(r3.cells) < len(occ)
                                and _uneven(r3.cells, gate.period) <= min(s_[2] for s_ in scores)):
                            cands.append((r3, gate_raised, gc.top_slack, occ, "layout_off"))
                            junk.append(0)
                            scores.append(_score(cands[-1]))
                    # 表挪一格的候选只在坏格数严格更少时才选（格高不匀、穿字打平不算数：格线一样，只是列端的字／空换了位）
                    key_ = lambda i: (scores[i], i)
                    plain = [i for i, c in enumerate(cands) if "layout_shift" not in c[4]]
                    shifted = [i for i, c in enumerate(cands) if "layout_shift" in c[4]]
                    best = min(plain, key=key_)
                    # 等距格网优先（用户 2026-11-01：殿本格高一致要强制）：别的格网坏格数严格更少才不用它。
                    # 劈字、格高、穿字打平或更好都不算——DP 格网能为躲一个劈字把格线挪出半格、把两格空白切成三格。
                    # 写本（`row_pitch: free`，史記文淵閣本）：字距随手写、大字小字高矮不一，等距格网不优先，只按打分跟别的格网比
                    # （等距格线会切进高字的下半截、把它的笔画送给下一格）。
                    # 表里单列可写 `"pitch": "free"`（2026-11-04 全唐文切分线）：卷首题下的帝名列（「中宗 二」「元宗 十」）
                    # 字距比正文大、不落正文格网，等距格网把「宗」「二」切偏；这一列照写本那样只按打分挑，
                    # 表的格有无、列端记空（印章、框线）照旧。表里没写这个键的列产物不变。
                    ug = ([i for i in plain if cands[i][4].startswith("uniform_grid")]
                          if p.row_pitch == "uniform" and lay.get("pitch") != "free" else [])
                    if ug and scores[min(ug, key=key_)][0] <= scores[best][0]:
                        best = min(ug, key=key_)
                    # 重编过抬头的候选（`layout_raise_box`）四项打分打平（或更好）就取它：同分时原表在前、总被原表拿走，抬头字照旧落在
                    # 列窗外（vol39 p158 c6「聖」、vol56 p146 c5「特」）。比全四项（不只比坏格），只在同一族格网里比（等距优先时只比等距的）。
                    # 整页上版框认错的页（vol69 p42）闸会给每列报假抬头框，靠 Step1 的弱上框护栏先把框认对，不在这里兜。
                    rr = [i for i in (ug or plain) if "layout_reraise_box" in cands[i][4]]
                    if rr and "layout_reraise_box" not in cands[best][4] and scores[min(rr, key=key_)] <= scores[best]:
                        best = min(rr, key=key_)
                    # 挪一格也只在等距格网之间比（1.45）：DP 格网挪一格时能把列首两格空白压成一格、字整列提前一格，
                    # 再把多出来的高摊给几个字（vol64 p211 c1 b80 c107 c114、vol43 p41 c9、vol71 p77 c1）——违表少了，格位全错。
                    shifted_u = [i for i in shifted if cands[i][4].startswith(("uniform_grid", "layout_title_fit"))]
                    if ug and best in ug and shifted_u:
                        shifted = shifted_u
                    if shifted and scores[min(shifted, key=key_)][0] < scores[best][0]:
                        best = min(shifted, key=key_)
                    # 无先验格网的违表容差（`layout_off_tol`，见参数说明）：违表多出几格以内、其余三项严格更好就取它
                    if p.layout_off_tol and cands[best][4] != "layout_off":
                        lo_ = [i for i, c in enumerate(cands) if c[4] == "layout_off"]
                        if lo_ and scores[lo_[0]][0] <= scores[best][0] + p.layout_off_tol \
                                and scores[lo_[0]][1:] < scores[best][1:]:
                            best = lo_[0]
                    # 等距格网列端漏字（`grid_end_regrow`）：见参数说明。多一格的格网沿原格距在漏字那端接一格，其余格线不动
                    if p.grid_end_regrow and cands[best][4].startswith("uniform_grid") and gc.col in grids and not human_col:
                        best, grown = _regrow_grid_end(
                            cands, best, scores, junk, img, gc, grids[gc.col], n_body_col, gate, p, lay, _lay_of, _seg, _score, _junk,
                            in_seal if cands[best][3] else in_seal_j, _seal_impl, lkw=_lkw)
                        if grown:
                            n_body_col = grown
                            base = dict(base, n_body_slots=grown)
                    # 挤格：选中的格网里有一格挤着两个字（殿本个别列字排得比整页格网密，如挖改处多刻一字）→ 在两字的缝里
                    # 补一条格线、再去掉一条，格数不变；去哪条按 _score 挑，坏格、劈字不多才换
                    for _ in range(MERGE_MAX_FIX):
                        cuts = _merged_cuts(img, cands[best][0].cells, gate.period, p.ink_threshold)
                        if not cuts or cands[best][4] == "layout_off":
                            break
                        rb, n_rb, t_sb, occ_b, why_b = cands[best]
                        lines = sorted(rb.boundaries + cuts[:1])
                        alt = (n_rb, t_sb) + _lkw(_lay_of(why_b), occ_b, n_body_col, n_rb)
                        trial = []
                        for i in range(len(lines)):            # 去掉第 i 条；去端线 = 丢掉列端那一格
                            ri = _seg(n_body_col, alt, bounds=lines[:i] + lines[i + 1:])
                            if ri is None:
                                continue
                            ji = _junk(ri, occ_b, gc.content_x, p.ink_threshold, gate.period, in_seal if occ_b else in_seal_j,
                                      _seal_impl.GAP_SLOTS_EMPTY)
                            if len(_merged_cuts(img, ri.cells, gate.period, p.ink_threshold)) < len(cuts):
                                ci = (ri, n_rb, t_sb, occ_b, "layout_unmerge" + (f"（{why_b}）" if why_b else ""))
                                trial.append((_score(ci), i, ci, ji))
                        if not trial or min(trial)[0][:2] > scores[best][:2]:
                            break
                        s_, _i, ci, ji = min(trial)
                        cands.append(ci)
                        junk.append(ji)
                        scores.append(s_)
                        best = len(cands) - 1
                    # 高格硬否决（`tall_cell_veto`，批 B 格高均匀）：中选格网里有正文大字格高过 veto×格距（表只写了 12 字而图上有 14 字，
                    # 末格吞三字，汉书 13:33:2 第 12 格高 345＝2.8 格距），且无先验格网没有这样的高格 → 改取无先验格网
                    if (p.tall_cell_veto > 0 or p.short_cell_veto > 0) and cands[best][4] != "layout_off":
                        def _tall(cells_):
                            return sum(1 for c_ in cells_ if c_.kind == "char" and not c_.sub and not c_.raised
                                       and p.tall_cell_veto > 0 and (c_.y1 - c_.y0) > p.tall_cell_veto * gate.period)

                        def _short(cells_):
                            # 矮格（`short_cell_veto`）：列首尾格不算（扁字、列端被版框截短）
                            ch_ = [c_ for c_ in cells_ if c_.kind == "char" and not c_.sub and not c_.raised]
                            return sum(1 for c_ in ch_[1:-1] if p.short_cell_veto > 0 and (c_.y1 - c_.y0) < p.short_cell_veto * gate.period)
                        bad_ = lambda cells_: (_tall(cells_), _short(cells_))
                        if any(bad_(cands[best][0].cells)):
                            lo_ = [i for i, c in enumerate(cands) if c[4] == "layout_off"]
                            if lo_:
                                i_off = lo_[0]
                            else:
                                r4 = _seg(n_body_col, (gate_raised, gc.top_slack, {}, None, None))
                                i_off = None
                                if r4 is not None:
                                    cands.append((r4, gate_raised, gc.top_slack, occ, "layout_off"))
                                    junk.append(0)
                                    scores.append(_score(cands[-1]))
                                    i_off = len(cands) - 1
                            # 无先验格网不能更坏：中选格网最高格不到 2 格距（疑似只是末格多吞了下版框黑条、不是吞了整字，
                            # 三国志 11:46:7 末格 1.56 格距，无先验格网却多切出 2 格劈字、3 处穿字；GUJI-792 批 D 轮检）时，
                            # 劈字＋坏格、穿字不多于中选格网才换；≥2 格距（汉书13:33:2 末格 2.8）照旧直接换
                            tall_max_ = max([(c_.y1 - c_.y0) / gate.period for c_ in cands[best][0].cells
                                             if c_.kind == "char" and not c_.sub and not c_.raised] or [0.0])
                            if i_off is not None and sum(bad_(cands[i_off][0].cells)) < sum(bad_(cands[best][0].cells)) \
                                    and not _tall(cands[i_off][0].cells) \
                                    and (tall_max_ >= 2.0 or (scores[i_off][0] <= scores[best][0]
                                                              and scores[i_off][3] <= scores[best][3])):
                                best = i_off
                if best:
                    r, n_raised_col, top_slack, occ, why = cands[best]
                    base = dict(base, n_raised=n_raised_col, top_slack=top_slack)
                    prior_flags.append(f"{why}{'（大印下）' if stained else ''}：坏格／劈字／格高不匀／穿字 "
                                       + "→".join("/".join(map(str, scores[i])) for i in (0, best)))
                    if why == "layout_off":
                        lay = None
                    elif "layout_reraise_box" in why:
                        lay = _lay_of(why)
                if junk[best]:
                    prior_flags.append(f"layout_frame_junk：列端 {junk[best]} 格的墨不像字（框线／碎墨／越界墨／印框），记空")
            if (r is not None and p.blank_column_grid and p.blank_column_bars
                    and not _blank_column(img, gc, gate.ref_w, p.ink_threshold)
                    and _blank_column(img, gc, gate.ref_w, p.ink_threshold, skip_bars=True)):
                r = None          # 只有界行／虚线框边的空栏列：DP 有解也按空栏出空格网（汉书 27:119:6）
                prior_flags = [f for f in prior_flags if not str(f).startswith("layout_frame_junk")]
            elif r is not None and p.blank_column_grid and p.blank_column_bars and _dp_cells_on_blank_column(r, img, gc, gate.ref_w, p.ink_threshold):
                r = None          # 内容窗里本来没有字墨（空栏列）、DP 却因页周期对了而有解，把版框下沿残墨出成一格（后汉书 02:70:5/6、04:48:5/6）
                prior_flags = [f for f in prior_flags if not str(f).startswith("layout_frame_junk")]
            if r is None and p.blank_column_grid and _blank_column(img, gc, gate.ref_w, p.ink_threshold, skip_bars=bool(p.blank_column_bars)):
                r = _blank_grid(RB, gc, n_body_col, img.shape[1])
                prior_flags = list(prior_flags) + [BLANK_COLUMN_FLAG]
                base = dict(base, n_raised=0)
                n_raised_col = 0
            if r is None and p.dp_fail_ink_cut:
                r = _ink_run_grid(RB, img, gc, gate.period, p.ink_threshold)
                if r is not None:
                    prior_flags = list(prior_flags) + [
                        f"dp_fail_ink_cut：弹性 DP 无解（短列），按墨迹分 {len(r.cells)} 格，需人核（不要直接放行）"]
            if r is None:
                out.append(ColumnCells(ok=False, error="弹性 DP 无解", **base))
                continue
            r_explore = getattr(r, "_explore", None)       # 主切法试切时的参数（`alt_k` 的 judge／nojudge 备选照着重切）
            r = _finalize(r)
            judged = bool(bnet_flags)                      # 这列被字间判官挪过线
            if bnet_flags:
                prior_flags = list(prior_flags) + bnet_flags
                bnet_flags.clear()
            # 短格重试：终切（判官／字间判官挪线）之后仍有矮格，且版框装不下 n 格的无表正文列，改按 n−1 格再切一遍（见参数 short_cell_retry）
            if (p.short_cell_retry and lay is None and lay_cuts is None and slot_override is None and auto_slots is None
                    and not human_col and hr_verdict is None and not col_resolved and n_body_col > 2 and n_raised_col == p.n_raised
                    and forced_jz is None and forced_main is None and book_solo.get((page, gc.col)) is None
                    and not any(pg_ == page and c_ == gc.col for (pg_, c_, _s) in book_pins)
                    and all(c_.kind in ("char", "blank") for c_ in r.cells) and gc.border_bottom
                    and 2 * sum(1 for c_ in r.cells if c_.kind == "char") >= len(r.cells)   # 空白列（几乎全 blank）不动
                    and (float(gc.border_bottom) - max(0.0, float(gc.border_top or 0.0))) / gate.period < n_body_col - SHORT_RETRY_ROWS_SLACK):
                def _frag(rr_):
                    return sum(1 for c_ in rr_.cells if c_.kind == "char" and not c_.sub and not c_.raised
                               and (c_.y1 - c_.y0) < RAISE_GUARD_FRAG * gate.period)
                f1 = _frag(r)
                _rows_k = (float(gc.border_bottom) - max(0.0, float(gc.border_top or 0.0))) / gate.period
                best_k = None                # (矮格数, 少几格, 结果, 试切参数, 判官挪线旗)
                for dk in (1, 2):
                    if not f1 or len(r.cells) != n_body_col or n_body_col - dk < 2 or n_body_col != n_body \
                            or _rows_k >= n_body_col - dk + 1 - SHORT_RETRY_ROWS_SLACK:
                        continue
                    r_k = _seg(n_body_col - dk)
                    if r_k is None:
                        continue
                    r_k_explore = getattr(r_k, "_explore", None)
                    r_k = _finalize(r_k)
                    bf_k = list(bnet_flags)
                    bnet_flags.clear()
                    if (len(r_k.cells) == n_body_col - dk and all(c_.kind in ("char", "blank") for c_ in r_k.cells)
                            and not any(c_.kind == "char" and (c_.y1 - c_.y0) > SHORT_RETRY_TALL * gate.period for c_ in r_k.cells)
                            and _frag(r_k) < f1
                            and _split_chars(img, r_k.cells, gate.period, p.ink_threshold)
                            <= _split_chars(img, r.cells, gate.period, p.ink_threshold)
                            and (best_k is None or _frag(r_k) < best_k[0])):
                        best_k = (_frag(r_k), dk, r_k, r_k_explore, bf_k)
                if best_k is not None:
                    f2, dk, r_k, r_k_explore, bf_k = best_k
                    prior_flags = list(prior_flags) + bf_k + [
                        f"short_cell_retry：框高 {_rows_k:.2f} 个字高装不下 {n_body_col} 格，矮格 {f1}→{f2}，改按 {n_body_col - dk} 格切"]
                    r, r_explore, n_body_col = r_k, r_k_explore, n_body_col - dk
                    judged = bool(bf_k)
                    base = dict(base, n_body_slots=n_body_col)
            if step_notes is not None and lay is not None and not human_col and step_notes.get(gc.col):
                r_pre = r
                r, fl_ = _step_impl.apply(r, img, gc.content_x or (0.0, float(img.shape[1])), gate.period,
                                          step_notes[gc.col], p.ink_threshold, reading_order=reading_order)
                if p.forced_jz_net_veto:
                    r, fl_ = _step_guard(r_pre, r, fl_, gate.period)
                prior_flags = list(prior_flags) + fl_

            def _emit(r, base, prior_flags, lay, occ, n_raised_col):
                """挑定的格网 → ColumnCells（主切法和 `alt_cut` 的备选切法共用）。"""
                wrec = wins.column(gc.col)
                mapper = None
                if wrec is not None:
                    mapper = ColumnMapper.of(page_w, wrec)
                # 雙行小注按小字分行（书级 `jiazhu_step.row_split`）会让一列的格数多于大字格网，按逻辑格线数算
                n_total = max(n_body_col + n_raised_col, len(r.boundaries) - 1)
                # 列端格只有版框线（P5，2026-11-10，各书一律）：物理首／末格里的墨全贴着上／下版框线 → 记空。
                # 表说那格有字也照记（表在该格是错的），人裁整列（manual_cells）不走这里。
                edge_fo = []
                if not human_col:
                    byy = sorted(r.cells, key=lambda c: c.y0)
                    hit = _frame_only_edge_cells(img if img.ndim == 2 else img.mean(axis=2), [(c.y0, c.y1) for c in byy],
                                                 gc.content_x, base.get("border_top"),
                                                 r.bottom_bar_y if r.bottom_bar_y is not None else base.get("border_bottom"),
                                                 gate.period, p.ink_threshold, near_frac=p.frame_edge_near,
                                                 rules=p.frame_edge_rules)
                    if _edge_fo_hook is not None:      # 书级补认（row_hooks.edge_frame_only），与缺省判据取并集
                        hit = sorted(set(hit) | set(_edge_fo_hook(
                            img if img.ndim == 2 else img.mean(axis=2), [(c.y0, c.y1) for c in byy],
                            gc.content_x, base.get("border_top"),
                            r.bottom_bar_y if r.bottom_bar_y is not None else base.get("border_bottom"),
                            gate.period, p.ink_threshold)))
                    for i in hit:                      # 雙行小注两半同格号、同上下沿，一起记空
                        same = [c for c in byy if c.slot == byy[i].slot and c.kind != "blank"]
                        for c in same:
                            c.kind = "blank"
                        if same:
                            edge_fo.append(byy[i].slot)
                if p.end_band_clamp and not human_col and r.cells:
                    byy_ = sorted(r.cells, key=lambda c: c.y0)
                    g_ = img if img.ndim == 2 else img.mean(axis=2)
                    for end_, i_ in (("top", 0), ("bottom", len(byy_) - 1)):
                        c_ = byy_[i_]
                        if c_.kind == "blank":
                            continue
                        e_ = _end_band_edge(g_, (c_.y0, c_.y1), gc.content_x, gate.period, p.ink_threshold, end_)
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
                left_solo: list[tuple[int, int]] = []
                if p.jiazhu_left_solo and not human_col:
                    left_solo = _left_solo_runs(r, img, p.ink_threshold)      # 只有左行有字的段：摘假 a 格，记列旗
                big_heads: list[int] = []            # 并格后的字头大字格号（`big_head`）
                if p.big_head and not human_col:
                    r, big_heads = _merge_big_heads(r, img, p, gate.period)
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
                flags.extend(f"jiazhu_left_solo:{lo}-{hi}" for lo, hi in left_solo)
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
            out.append(_emit(r, base, prior_flags, lay, occ, n_raised_col))
            if p.alt_cut and in_table and lay is not None:
                ra = _seg(n_body_col, (gate_raised, gc.top_slack, {}, None, None))
                if ra is not None:
                    ra = _finalize(ra)
                    bnet_flags.clear()
                    alt_fl = ["alt_cut：不带先验的备选格网（align_ref 坐标对位按吻合数挑）"]
                    # 有意不要求 lay：备选格网本就不带版式先验，夹注段分法取自整理本页钉，与先验无关，照样逐步切
                    if step_notes is not None and not human_col and step_notes.get(gc.col):
                        ra_pre = ra
                        ra, fl_ = _step_impl.apply(ra, img, gc.content_x or (0.0, float(img.shape[1])), gate.period,
                                                   step_notes[gc.col], p.ink_threshold, reading_order=reading_order)
                        if p.forced_jz_net_veto:
                            ra, fl_ = _step_guard(ra_pre, ra, fl_, gate.period)
                        alt_fl += fl_
                    ca = _emit(ra, dict(base, n_raised=gate_raised, top_slack=gc.top_slack),
                               alt_fl, None, occ, gate_raised)
                    if not _alt_same_ink_cells(out[-1].cells, ca.cells):
                        alt_out.append(ca)
            if (p.alt_nojz and not human_col and r is not None and all(a_.col != gc.col for a_ in alt_out)
                    and any(c_.kind in ("jiazhu_a", "jiazhu_b") for c_ in out[-1].cells)):
                nojz[0] = True
                try:
                    rn = _seg(n_body_col, final=True) if lay_cuts is None else _seg(n_body_col, bounds=lay_cuts, final=True)
                finally:
                    nojz[0] = False
                if rn is not None:
                    cn = _emit(rn, base, [*prior_flags, ALT_NOJZ_FLAG], lay, occ, n_raised_col)
                    if not _alt_same_ink_cells(out[-1].cells, cn.cells):
                        alt_out.append(cn)
            row_ac = alt_cuts_tab.get((page, gc.col)) if alt_cuts_tab else None
            ac_dy = 0.0
            if row_ac is not None and not human_col and r is not None and lay_cuts is None:
                fol = _alt_row_follow(row_ac, img.shape[0], gc.border_bottom)
                if fol is None:
                    row_ac = row_ac if not row_ac.get("cells") else None  # 有 cells 的行高度对不上：不套；cuts 行交给下面 _layout_cuts 去拒
                else:
                    row_ac, ac_dy = fol["row"], fol["dy"]
            if (row_ac is not None and row_ac.get("cells") and not human_col and r is not None and lay_cuts is None
                    and abs(int(row_ac.get("col_h") or -99) - img.shape[0]) <= LAYOUT_CUTS_H_TOL
                    and (p.alt_cells_first or all(a_.col != gc.col for a_ in alt_out))):
                # 整列写定的备选格（`scripts/yolo_alt_cells.py`：YOLO 框字＋小注分类器，夹注分 a/b 逐字切）
                one = PageCells(page=page, period=gate.period, ref_w=gate.ref_w, columns=[out[-1]])
                cc_ = _apply_manual_cells(one, {gc.col: row_ac["cells"]}, gate, wins).columns[0]
                if cc_ is not out[-1] and not _alt_same_ink_cells(out[-1].cells, cc_.cells):
                    cc_ = cc_.model_copy(update={"flags": [*cc_.flags, ALT_CELLS_FLAG,
                                                           *([f"alt_follow：备选表按版框平移 {ac_dy:+g}px"] if ac_dy else [])],
                                                 # 表行写了 `src: model:…`（整列切分模型出的格）→ 记来源，定字按「和整理本相合」挑列；别的表照旧不写
                                                 **({"origin": ALT_ORIGIN_MODEL} if str(row_ac.get("src") or "").startswith("model") else {})})
                    alt_out = [a_ for a_ in alt_out if a_.col != gc.col] + [cc_]
            elif (row_ac is not None and not row_ac.get("cells") and not human_col and r is not None and lay_cuts is None
                    and all(a_.col != gc.col for a_ in alt_out)):
                ac = _layout_cuts(row_ac, img.shape[0], n_raised_col)
                if ac is not None:
                    n_ac = len(ac) - 1 - n_raised_col
                    ry = _seg(n_ac, bounds=ac, final=True)
                    if ry is not None:
                        cy = _emit(ry, dict(base, n_body_slots=n_ac), [*prior_flags, ALT_CUTS_FLAG,
                                                                *([f"alt_follow：备选表按版框平移 {ac_dy:+g}px"] if ac_dy else [])],
                                   lay, occ, n_raised_col)
                        if not _alt_same_ink_cells(out[-1].cells, cy.cells):
                            alt_out.append(cy)
            if p.alt_k > 0 and r is not None and not human_col and lay_cuts is None and out[-1].ok:
                self._alt_k(p, gate, gc, img, out, alt_out, _seg, _emit, base, prior_flags, occ,
                            n_body_col, n_body_plain, n_raised_col, top_slack, forced_jz if lay is None else None,
                            forced_main if lay is None else None, r_explore if not judged or r_explore is None else (*r_explore, "judged"),
                            col_slots_tab.get((page, gc.col)) if col_slots_tab else None, NONUNIFORM_LAM)
        pc = PageCells(page=page, period=gate.period, ref_w=gate.ref_w, columns=out)
        pc = self._header_columns(ctx, p, page, gate, wins, pc)
        pc = self._cover_tpl(ctx, p, page, gate, wins, pc)
        pc = self._header_ref_flags(ctx, p, page, pc)
        pc = self._roster_cols(ctx, p, page, gate, wins, pc)
        pc = _apply_thin_strip(pc, ctx, p, page, wins)
        if p.straddle_merge is not None:
            pairs = straddle_pairs(ctx.raw_page(page), pc, p.straddle_merge)
            if manual:
                pairs = [t for t in pairs if t[0] not in manual and t[2] not in manual]
            pc = _apply_straddle(pc, pairs)
        pc = _apply_end_absorb(pc, ctx, p, page, wins, set(manual))
        pc = _apply_manual_cells(pc, manual, gate, wins, geoms=_page_manual_geom(ctx.book.id, page) if manual else None,
                                 img_of=lambda c_: ctx.image("column_image", column_key(page, c_)), ink_threshold=p.ink_threshold,
                                 nogeom=p.manual_nogeom, book=ctx.book.id, follow_window=p.manual_follow_window,
                                 repage=p.manual_repage)
        if alt_out:
            # 卷端标题列、人工指定的列已换掉主切法，备选不再有意义：只留主切法仍是本步切出来那份的列
            mains = {id(c.cells) for c in out}
            keep = {c.col for c in pc.columns if id(c.cells) in mains}
            alt_out = [c for c in alt_out if c.col in keep]
            if alt_out:
                pc = pc.model_copy(update={"alt_columns": alt_out})
        if alt_cuts_tab:
            pc = self._stroke_alts(ctx, p, page, pc, alt_cuts_tab, wins, ov)
        if p.lattice:
            pc = self._lattice(ctx, p, page, pc)
        return {"cells": pc}

    @staticmethod
    def _stroke_alts(ctx, p, page: int, pc: PageCells, table: dict, wins: PageWindows, ov) -> PageCells:
        """备选表里的 `lines` 行：只挪几条格界的备选（横画改归邻格）。表照本步最后的主切法写，所以放在最后套；列图高变了、
        人裁过或人钉的列不套。本列已有别的备选时排在后面另给一个号（a2…，第四步要开 `seed_admit.alt_pick_k`、`alt_pick_swap`
        才读得到），不挤掉它。没有这种行时 `pc` 原样返回。"""
        alts = list(pc.alt_columns)
        for c in pc.columns:
            row = table.get((page, c.col)) or {}
            if not row.get("lines") or not c.ok or "roster" in c.flags or ov.column(page, c.col).blocks_layout:
                continue
            img = ctx.image("column_image", column_key(page, c.col))
            if row.get("lines_h") != img.shape[0]:
                continue
            got = _apply_stroke_lines(c, row["lines"], img, wins.column(c.col), wins.page_size[0], p.ink_threshold)
            if got is not None:
                read = row.get("read") or []
                if row.get("by_ref") and read:
                    got.flags.append(ALT_STROKE_REF + ",".join(f"{r['slot']}{r.get('sub') or ''}={r['ref']}" for r in read))
                n = sum(a.col == c.col for a in alts)
                alts.append(got.model_copy(update={"alt_id": f"a{n + 1}"}) if n else got)
        return pc.model_copy(update={"alt_columns": alts}) if len(alts) > len(pc.alt_columns) else pc

    @staticmethod
    def _lattice(ctx, p, page: int, pc: PageCells) -> PageCells:
        """逐线候选（`lattice`，影子键）：主切法每列出候选切线，挂 `ColumnCells.lattice`；不动格、不动备选列。"""
        name = p.lattice_judge or p.boundary_net or p.alt_judge or None
        judge = (lambda g, ys, per: _bnet.score(name, g, ys, per)) if name else None
        cols = []
        for c in pc.columns:
            if not c.ok or not c.cells:
                cols.append(c)
                continue
            img = ctx.image("column_image", column_key(page, c.col))
            lat = _lattice.column_lattice(img, c.content_x, c.cells, c.period or pc.period, ink_threshold=p.ink_threshold,
                                          win=p.lattice_win, per_win=p.lattice_per_win, max_mult=p.lattice_max_mult,
                                          keep=p.lattice_keep,
                                          judge=judge, n_alt=p.lattice_n_alt)
            cols.append(c.model_copy(update={"lattice": _lattice.pack(lat), "lattice_n_hint": c.n_body_slots}) if lat else c)
        return pc.model_copy(update={"columns": cols})

    @staticmethod
    def _alt_k(p, gate, gc, img, out, alt_out, _seg, _emit, base, prior_flags, occ, n_body_col, n_body_plain,
               n_raised_col, top_slack, forced_jz, forced_main, r_explore, row_cs, lam_free) -> None:
        """多备选（`alt_k`）：本列在原有备选之外按 `alt_origins` 再出几份，过自检、去重、留前 k 份，写 alt_id／origin／cut_score。
        就地改 `out[-1]`（主切法那份，加 cut_score 与自检旗）和 `alt_out`（本列的备选）。"""
        main = out[-1]
        col = gc.col
        want = set(p.alt_origins)
        cands: list[tuple[str, ColumnCells]] = [(a_.origin or _alt_origin_of(a_.flags), a_) for a_ in alt_out if a_.col == col]
        free = (n_raised_col, top_slack, {}, forced_jz, forced_main)     # 不带格位表掩码（格数一变表的格号就不对应）

        def _try(origin: str, n: int, why: str, **kw):
            try:
                ra = _seg(n, kw.pop("alt", free), final=True, **kw)
            except ValueError:
                return
            if ra is None:
                return
            try:
                ca = _emit(ra, dict(base, n_body_slots=n), [f"alt_k:{origin}：{why}"], None, occ, n_raised_col)
            except ValueError:
                return
            cands.append((origin, ca))

        body = sorted((c for c in main.cells if c.kind == "char"), key=lambda c: c.y0)
        hs = sorted(c.y1 - c.y0 for c in body)
        med = hs[len(hs) // 2] if hs else 0.0
        tall = bool(hs) and hs[-1] >= ALT_TALL * med
        short = bool(hs) and hs[0] <= ALT_SHORT * med
        every = p.alt_trigger == "all"
        n_cs = row_cs.get("n") if row_cs else None
        if "col_slots" in want and isinstance(n_cs, int) and n_cs > 0 and n_cs != n_body_plain:
            other = n_body_plain if n_body_col == n_cs else n_cs        # 主切法没用的那一种格数
            _try("col_slots", other, f"逐列字数表 {n_cs} 格、册 {n_body_plain} 格，主切法 {n_body_col} 格，这份 {other} 格")
        if "nojudge" in want and r_explore is not None and len(r_explore) == 5:
            n0, alt0, grid0, b0, _ = r_explore
            _try("nojudge", n0, "字间判官挪线之前的那份", alt=alt0, grid=grid0, bounds=b0)
        if "judge" in want and p.alt_judge and not p.boundary_net and r_explore is not None:
            n0, alt0, _grid0, _b0 = r_explore[:4]
            rb_ = _bnet.refine_bounds(p.alt_judge, img, main.content_x or gc.content_x, main.cells, gate.period,
                                      p.boundary_net_p, swap=max(2, p.boundary_net_swap), mixed=True)
            if rb_ is not None and main.boundaries:
                moves, _log = rb_
                bd = sorted((c for c in main.cells if c.kind != "blank"), key=lambda c: c.y0)
                ob_ = list(main.boundaries)
                nb = list(ob_)
                for j_, y_ in moves:
                    k_ = min(range(len(ob_)), key=lambda k: abs(ob_[k] - bd[j_].y1))
                    nb[k_] = y_
                if all(b2 > b1 for b1, b2 in zip(nb, nb[1:])):
                    _try("judge", n0, f"判官 {p.alt_judge} 挪线换格 {len(moves)} 条", alt=alt0, bounds=nb)
        if "n-1" in want and (every or short) and n_body_col > 1:
            _try("n-1", n_body_col - 1, f"正文 {n_body_col - 1} 格")
        if "n+1" in want and (every or tall):
            _try("n+1", n_body_col + 1, f"正文 {n_body_col + 1} 格")
        if "lattice" in want and (every or tall or short):
            _try("lattice", n_body_col, "放宽等距先验，格线落墨谷", lam=lam_free)
        if not cands:
            return
        rank = {o: i for i, o in enumerate(ALT_ORIGINS)}
        cands.sort(key=lambda t: rank.get(t[0], len(rank)))           # 稳定排序：同来源保持出的先后
        keep: list[tuple[str, ColumnCells]] = []
        rejected: list[str] = []
        for origin, ca in cands:
            if _alt_same_ink_cells(main.cells, ca.cells) or any(_alt_same_ink_cells(k_.cells, ca.cells) for _o, k_ in keep):
                continue
            why = (_alt_phantom_edge(img, main.cells, ca.cells, gate.period, gc.content_x, p.ink_threshold)
                   or _alt_half_split(img, main.cells, ca.cells, gate.period, p.ink_threshold))
            if why:
                rejected.append(f"{origin}：{why}")
                continue
            if len(keep) < p.alt_k:
                keep.append((origin, ca))

        def _cs(cc: ColumnCells) -> dict:
            d: dict = {"judge_min": None, "judge_mean": None,
                       "split": int(_split_chars(img, cc.cells, gate.period, p.ink_threshold))}
            if p.alt_judge:
                bd = sorted((c for c in cc.cells if c.kind != "blank"), key=lambda c: c.y0)
                ys = [a.y1 for a, b in zip(bd, bd[1:]) if a.kind == "char" and b.kind == "char"]
                if ys:
                    g = img if img.ndim == 2 else img.mean(axis=2)
                    cx = cc.content_x or gc.content_x
                    x_lo, x_hi = (int(round(cx[0])), int(round(cx[1]))) if cx else (0, g.shape[1])
                    ps = _bnet.score(p.alt_judge, g[:, max(0, x_lo):max(x_lo + 1, x_hi)], ys, gate.period)
                    d["judge_min"], d["judge_mean"] = round(float(ps.min()), 3), round(float(ps.mean()), 3)
            return d
        alt_out[:] = [a_ for a_ in alt_out if a_.col != col] + [
            ca.model_copy(update={"alt_id": f"a{i}", "origin": origin, "cut_score": _cs(ca)})
            for i, (origin, ca) in enumerate(keep, 1)]
        upd: dict = {}
        if keep:
            upd["cut_score"] = _cs(main)
        if rejected:
            upd["flags"] = [*main.flags, f"{ALT_REJECT_FLAG}：备选没过格号一致性自检，不出（" + "；".join(rejected) + "）"]
        if upd:
            out[-1] = main.model_copy(update=upd)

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
        if not any(_re.sub(r"\s", "", v or "").startswith(p.cover_tpl_head) for v in refs.values()):
            return pc                                              # 页型：不是卷首叶
        dbg = bool(_os.environ.get("COVER_TPL_DEBUG"))
        cols_by = {cc.col: cc for cc in pc.columns}
        gcs = {g.col: g for g in gate.columns}
        # 全页字身 em：正文列（题列之外）字格高的中位数，回退 period
        hs = [x.y1 - x.y0 for cc in pc.columns if cc.col > p.cover_tpl_cols and cc.ok for x in cc.cells if x.kind == "char"]
        em = float(np.median(hs)) if hs else float(gate.period)
        todo: list[tuple[int, str]] = []
        for c in range(1, p.cover_tpl_cols + 1):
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
                ink, width = prep(img, gc.content_x, p.ink_threshold)
                if despk is not None:
                    ink = despk(ink, width)
            else:
                ink = img < p.ink_threshold
            got = tpl_dp.dp_column(ink, line, em, bank)
            if got is None:
                continue
            cuts, avg, cell_cost = got
            pitch = tpl_dp.windows_pitch(ink, cuts) / em
            # 守卫（对位不错移）：邻列的参校字串在本列墨上对得更好（平均代价低 `cover_tpl_shift_margin` 以上）＝本页这列参校本错了一列
            # （整页错一列页，如三国志 18:29，经验/整页错一列页清单），按这列字串切会错位，不用
            nb_better = ""
            for nb in (c - 1, c + 1):
                nl_ = mod._norm(refs.get(nb))
                if nb < 1 or nl_ == line or "<" in (refs.get(nb) or "") or len(nl_) < tpl_dp.MIN_N:
                    continue
                bank.update(tpl_dp.load_bank(p.roster_glyph_db, p.roster_glyph_fingerprint, set(nl_)))
                got_nb = tpl_dp.dp_column(ink, nl_, em, bank)
                if got_nb is not None and got_nb[1] < avg - p.cover_tpl_shift_margin:
                    nb_better = f"邻列{nb}更像({got_nb[1]:.2f})"
            empties = tpl_dp.empty_windows(ink, cuts, em)          # 守卫：参校字比真字多（任一窗里没有字的笔画块）整列不用
            out_s = tpl_dp.outside_frac(ink, cuts, em)             # 守卫：窗外还有字的笔画块（窗没盖住真字）不用
            bar = tpl_dp.thin_bar(ink, em)                         # 守卫：列里有版框黑条（又细又高的连通块），窗会压在条上，不用
            ok = (not nb_better and not empties and not (p.cover_tpl_max_bar and bar > p.cover_tpl_max_bar) and (len(line) < 8 or out_s <= p.cover_tpl_max_out) and tpl_dp.accept(avg, cell_cost, p.cover_tpl_max_cost, p.cover_tpl_max_cell_cost)   # 守卫③
                  and pitch <= p.cover_tpl_clean_pitch)                                            # 守卫②
            g_cost = None
            if ok and not p.cover_tpl_always:
                # 守卫①：格网切（含职名分支）的格在同一把尺子上不比 DP 差就不动（格网切错数＝更差）
                g_cost = tpl_dp.windows_cost(ink, line, [(x.y0, x.y1) for x in cols_by[c].cells if x.kind != "blank"], em, bank)
                if g_cost is not None and g_cost - avg < p.cover_tpl_gain:
                    ok = False
            if dbg:
                print(f"[cover_tpl] {ctx.book.id}:{page}:{c} dp={avg:.3f} grid={'-' if g_cost is None else f'{g_cost:.3f}'} "
                      f"max_cell={max(cell_cost):.2f} pitch/em={pitch:.2f} bar={bar:.2f} {nb_better} {'空窗'+str(empties) if empties else ''} out={out_s:.2f} {'用' if ok else '不用'}", file=_sys.stderr)
                _s = tpl_dp.strong_ink(ink, em)
                print(f"[cover_tpl.dbg] {ctx.book.id}:{page}:{c} n={len(line)} em={em:.0f} H={ink.shape[0]} W={ink.shape[1]} cuts={[(int(a), int(b)) for a, b in cuts]} "
                      f"strong_tot/em2={float(_s.sum()) / em / em:.2f} win_strong/em2={[round(float(_s[a:b].sum()) / em / em, 3) for a, b in cuts]} "
                      f"win_dens={[round(float(ink[a:b].mean()), 3) for a, b in cuts]} ink/em2={float(ink.sum()) / em / em:.2f} "
                      f"raw/em2={float((img < p.ink_threshold).sum()) / em / em:.2f} content_x={gc.content_x} img={img.shape} "
                      f"ink_rows={(lambda r: (int(r[0]), int(r[-1])) if len(r) else None)(np.flatnonzero(ink.sum(1) > 0))} "
                      f"win_maxcc={[round(tpl_dp.max_cc(ink[a:b]) / em / em, 3) for a, b in cuts]} "
                      f"grid_n={sum(1 for x in cols_by[c].cells if x.kind != 'blank')} "
                      f"grid_out={sum(1 for x in cols_by[c].cells if x.kind != 'blank' and (x.y0 > cuts[-1][1] + 0.3 * em or x.y1 < cuts[0][0] - 0.3 * em))}", file=_sys.stderr)
            if not ok:
                continue
            ys = tpl_dp.windows_to_cells(ink, cuts, em, img.shape[0], head_cap=p.cover_tpl_head_cap)     # 守卫⑤
            x0, x1 = float(gc.content_x[0]), float(gc.content_x[1])
            spec[c] = [{"kind": "char", "slot": i + 1, "sub": None, "x0": x0, "x1": x1, "y0": float(a), "y1": float(b)}
                       for i, (a, b) in enumerate(ys)]
        if not spec:
            return pc
        new = _apply_manual_cells(pc, spec, gate, wins, geoms=None,
                                  img_of=lambda c_: ctx.image("column_image", column_key(page, c_)),
                                  ink_threshold=p.ink_threshold, book=ctx.book.id)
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
        if not p.roster_seal_despeckle:
            trial: set[int] = set()
            if p.roster_title_dp and sealed:
                # 题名 DP 开着、没写去印点：压在印泥区里的题名列不一刀切地不管——整理本字数已知，格网切出的格数≠字数的列（汉书 p2
                # 20 字「唐正議大夫行…顔師古注」注行切成 18／19 格、错相，13/11/21/02 册；印泥区 stain 框盖满整页，每列都算「压印」）
                # 按去印点（k=3）试切一次；去印点后切出残点格、格数≠字数、列端是印边残点的由 `_run_roster` 退回格网（原有的闸）。
                # 格网切格数本来＝字数的列不动（几何本就没毛病，免得动了人裁过的格）。
                trial = _sealed_title_trial(pc, sealed, refs or {})
            cols -= sealed
            sealed = trial
            cols |= trial
            if trial:
                pr = p.model_copy(update={"roster_seal_despeckle": 3})
        if not cols:
            return pc
        got = {cc.col: cc for cc in self._run_roster(ctx, pr, page, gate, wins, only=cols,
                                                     despeckle=sealed).columns if cc.ok}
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
        """`header_ref_flag`：整理本这一列是题列套语（`史記卷N`、`X第N[篇名]`）的列，列旗追加 `header_ref:<整理本行>`
        （不论这一列走格网切还是职名分支）。只套书实现了 `page_ref_lines` 的书（史記）有效，别的书原样返回。"""
        if not (p.header_ref_flag and p.roster_ref_corpus and p.roster_ref_pins):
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
        admitted = [gc for gc in gate.columns if (gc.admitted or not p.only_admitted)
                    and (only is None or gc.col in only)]
        imgs = [(ctx.image("column_image", column_key(page, gc.col)), gc.content_x) for gc in admitted]
        despeckle = despeckle or set()
        if despeckle:
            imgs = [(_despeckle(im, p.roster_seal_despeckle, p.ink_threshold, p.roster_seal_despeckle_near.get(page, {}).get(gc.col, 0.15)) if gc.col in despeckle else im, cx)
                    for gc, (im, cx) in zip(admitted, imgs)]
            seals_d = _page_seals(ctx, page)
            for i, gc in enumerate(admitted):
                wrec = wins.column(gc.col)
                if gc.col in despeckle and wrec is not None:
                    mp = ColumnMapper.of(page_w, wrec)
                    imgs[i] = (_clear_seal_top_residue(imgs[i][0], mp, seals_d, p.ink_threshold), imgs[i][1])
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
                    drops.append(None if gc.col in despeckle else _in_seal(seals_pre, mp, im, p.ink_threshold))
                kw["drops"] = None if keep_seal else drops
        if p.roster_top_dash:
            kw["top_dash"] = True
        if p.roster_frag_fix:
            import inspect
            if "frag_fix" in inspect.signature(segment_roster_page).parameters:
                kw["frag_fix"] = True
        if p.roster_dense_refit:
            import inspect
            if "dense_refit" in inspect.signature(segment_roster_page).parameters:
                kw["dense_refit"] = True
        if p.roster_title_dp:
            import inspect
            if "title_dp" in inspect.signature(segment_roster_page).parameters:
                kw["title_dp"] = True
            if p.roster_title_dp_guard and "title_dp_guard" in inspect.signature(segment_roster_page).parameters:
                kw["title_dp_guard"] = True
        if chen_fallback and scorer is not None:
            import inspect
            if "chen_fallback" in inspect.signature(segment_roster_page).parameters:   # 书仓自己的职名实现可以没有
                kw["chen_fallback"] = True
        results = dict(zip((gc.col for gc in admitted),
                           segment_roster_page(imgs, ink_threshold=p.ink_threshold, scorer=scorer, **kw)))
        if any(str(f).startswith("page_kind_guanxian") for f in gate.flags) and only is None:
            self._guanxian_cut(_impl("roster_segment"), admitted, imgs, results, p.ink_threshold)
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
            in_seal = None if (gc.col in despeckle or keep_seal) else _in_seal(seals, mapper, col_img[gc.col], p.ink_threshold)
            if in_seal is not None:
                rc.items = [it for it in rc.items if not in_seal(it)]
            if gc.col in despeckle and p.roster_seal_trim_extra:
                # 去印点后多切出的残点格（墨不到全列中位一半）先去掉，凑到整理本字数再过下面的闸
                # （02/04/06 册 p2「漢太史令司馬遷撰」8 字切成 9–12 格，多的都是印泥残点）
                extra = len(rc.items) - _ref_count(ref_of.get(gc.col))
                if 0 < extra <= p.roster_seal_trim_extra and _ref_count(ref_of.get(gc.col)) > 0:
                    rc.items = _trim_low_ink(rc.items, col_img[gc.col], extra, p.ink_threshold) or rc.items
            if gc.col in despeckle and not (_despeckled_ok(rc.items, col_img[gc.col], p.ink_threshold)
                                             and len(rc.items) == _ref_count(ref_of.get(gc.col))
                                             and not _seal_rim_residue(rc.items, col_img[gc.col], mapper, seals,
                                                                       p.ink_threshold)):
                # 去印点后有格只框到印泥残点（`_despeckled_ok`）、列端有格是印上下边的残点（`_seal_rim_residue`），
                # 或格数与整理本字数不等：这列不改，退回格网切
                # （02 册 p2「宋」上一格是印上边的残点，整列配字错一位；「漢太史…」切成 12 格把「史」配给了「庫」）
                out.append(ColumnCells(ok=False, n_body_slots=0, error="去印点后切出残点格", **base))
                continue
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
                    ink_ratio=_box_ink_ratio(col_img.get(gc.col), it.x0, it.y0, it.x1, it.y1, p.ink_threshold),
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


#: 钉子按列图几何变化换算后，格框角点最大位移超过这么多 px 的列打 `manual_cells_remapped`、出口闸送人核（CV0 11-26）。
MANUAL_REMAP_FLAG_PX = 3.0
#: 钉子写入时的列窗与现行同号列窗，在页坐标里列中线横向差超过这么多个列宽（取 1/4、1/2、3/4 高处最大）就拒切（汉书 23 CV0 12-22 建议：位移超半列）。
MANUAL_SHIFT_MAX_COLS = 0.5


def _page_manual_geom(book: str, page: int) -> dict[int, dict]:
    """本页整列钉子写入时的列图几何底：`col → geom`（manager v0.6.35 `seg_pin.column_geom` 写进
    `input.column_basis.geom`；格式见 manager doc/参考/钉子上游底.md）。没记的钉子不在表里。"""
    from ..feedback.lookup import MANUAL_CELLS_SHARD, _manual_items_lenient
    from ..gold.store import verdict_store
    store = verdict_store()
    try:
        items = store.list(MANUAL_CELLS_SHARD, legacy=False)
    except Exception:  # noqa: BLE001
        items = _manual_items_lenient(store.items_path(MANUAL_CELLS_SHARD))
    out: dict[int, dict] = {}
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book or it.anchor.page != page or it.anchor.col is None:
            continue
        g = ((it.input or {}).get("column_basis") or {}).get("geom")
        if isinstance(g, dict):
            out[int(it.anchor.col)] = g
    return out


def _geom_vline(v: list):
    from ..seg.frame_types import VLine
    return VLine(x_at_top=float(v[0]), slope=float(v[1]), k2=v[2], k3=v[3], y1=v[4], y2=v[5])


def _geom_of(wrec, page_w: int) -> dict:
    """现行列窗的几何底，口径同 manager `seg_pin.column_geom`（取整位数一致，才能逐项比）。"""
    def line(ln):
        d = ln.model_dump(mode="json")
        r = lambda x, n: None if x is None else round(float(x), n)  # noqa: E731
        return [r(d["x_at_top"], 3), r(d["slope"], 6), r(d.get("k2"), 6), r(d.get("k3"), 6),
                r(d.get("y1"), 3), r(d.get("y2"), 3)]
    return {"page_w": int(page_w), "left": line(wrec.left_line), "right": line(wrec.right_line),
            "top_y": round(float(wrec.top_y), 3), "bottom_y": round(float(wrec.bottom_y), 3),
            "ruled": bool(getattr(wrec, "ruled", False))}


_GEOM_KEYS = ("page_w", "left", "right", "top_y", "bottom_y", "ruled")


def _page_to_col(mapper: ColumnMapper, X: float, Y: float, guess: tuple[float, float]) -> tuple[float, float]:
    """原图左上原点 (X, Y) → 这个映射的列图坐标：牛顿迭代解 `to_page_tl(x, y) = (X, Y)`（三段、ruled 都适用；
    列图与原图近似等比，几步就收敛）。"""
    import numpy as np
    x, y = guess
    for _ in range(30):
        fx, fy = mapper.to_page_tl(x, y)
        ex, ey = fx - X, fy - Y
        if abs(ex) < 1e-3 and abs(ey) < 1e-3:
            break
        h = 0.5
        ax, ay = mapper.to_page_tl(x + h, y)
        bx, by = mapper.to_page_tl(x, y + h)
        j = np.array([[(ax - fx) / h, (bx - fx) / h], [(ay - fy) / h, (by - fy) / h]])
        try:
            dx, dy = np.linalg.solve(j, [ex, ey])
        except np.linalg.LinAlgError:
            break
        x, y = x - float(dx), y - float(dy)
    return x, y


def _remap_manual_spec(spec: list[dict], old: ColumnMapper, new: ColumnMapper) -> tuple[list[dict], float]:
    """钉子格框（旧列图坐标）经原图换到新列图坐标：四角各换、取外接框。→ (新格表, 角点最大位移 px)。"""
    out, worst = [], 0.0
    for c in spec:
        xs, ys = [], []
        for x, y in ((c["x0"], c["y0"]), (c["x1"], c["y0"]), (c["x1"], c["y1"]), (c["x0"], c["y1"])):
            X, Y = old.to_page_tl(float(x), float(y))
            nx, ny = _page_to_col(new, X, Y, (float(x), float(y)))
            worst = max(worst, abs(nx - x), abs(ny - y))
            xs.append(nx)
            ys.append(ny)
        out.append({**c, "x0": round(min(xs), 1), "x1": round(max(xs), 1),
                    "y0": round(min(ys), 1), "y1": round(max(ys), 1)})
    return out, worst


class ManualPinOffWindow(ValueError):
    """整列人钉按列图几何换算到现行列窗后，格框中心落在列图之外（列线改了、列号错位：钉子还是旧的第 N 列，现行第 N 列已是别的那一列）。"""


class ManualPinRepaged(ManualPinOffWindow):
    """整列人钉写入时的页图宽与现行页图宽不同（页图重裁过），或钉子所在列窗的页坐标位置与现行同号列窗差超半个列宽：
    钉子仍是旧页图／旧列号上的，换算不可信，拒切（`row_segment.manual_repage: refuse`）。"""


class ManualPinNoGeom(ValueError):
    """整列人钉没记列图几何底，重切被拒（`row_segment.manual_nogeom: refuse`）。"""


def _mid_xs(mapper: ColumnMapper) -> tuple[list[float], float]:
    """列中线在 1/4、1/2、3/4 高处的页坐标 x，和列图宽（取不到宽就返回 0）。"""
    ow = float(getattr(mapper, "out_w", 0) or 0)
    oh = float(getattr(mapper, "out_h", 0) or 0)
    if ow <= 0 or oh <= 0:
        return [], 0.0
    return [float(mapper.to_page_tl(ow / 2.0, oh * f)[0]) for f in (0.25, 0.5, 0.75)], ow


def _remap_manual(manual: dict[int, list[dict]], geoms: dict[int, dict] | None, wins: PageWindows,
                  page: int | None = None, nogeom: str = "allow", book: str | None = None,
                  repage: str = "allow") -> tuple[dict[int, list[dict]], set[int]]:
    """按钉子写入时记的列图几何底（manager `column_basis.geom`）把钉子换到现行列图（CV0 11-26 批的钉子护栏）。

    - 几何与现行列窗一致（绝大多数）→ 原样，逐字节不变；
    - 不一致 → 经旧／新两个列图映射换算；角点最大位移 > `MANUAL_REMAP_FLAG_PX` 的列返回在 flagged 里（打旗送人核）；
    - 没记几何底的老钉子 → 原样套（同以前），只在 stderr 提示一次（不进产物，免得老钉子所在页全部变样）。
    → (换算后的钉子表, 要打 `manual_cells_remapped` 的列)。"""
    import sys
    if not manual:
        return manual, set()
    geoms = geoms or {}
    page_w = wins.page_size[0]
    out, flagged, nobasis, offwin = dict(manual), set(), [], []
    repaged: list[tuple[int, str]] = []
    for col, spec in manual.items():
        g = geoms.get(col)
        wrec = wins.column(col)
        if g is None:
            nobasis.append(col)
            continue
        if wrec is None:
            continue
        now = _geom_of(wrec, page_w)
        if all(now.get(k) == g.get(k) for k in _GEOM_KEYS):
            continue
        pw_old = int(g.get("page_w") or 0)
        if repage == "refuse" and pw_old and pw_old != int(page_w):
            repaged.append((col, f"页宽 {pw_old}→{int(page_w)}"))
            continue
        try:
            old = ColumnMapper(int(g["page_w"]), _geom_vline(g["left"]), _geom_vline(g["right"]),
                               float(g["top_y"]), float(g["bottom_y"]), ruled=bool(g.get("ruled")))
        except (KeyError, TypeError, ValueError, IndexError):
            nobasis.append(col)
            continue
        new_mapper = ColumnMapper.of(page_w, wrec)
        if repage == "refuse":
            xo, wo = _mid_xs(old)
            xn, wn = _mid_xs(new_mapper)
            if xo and xn and max(wo, wn) > 0:
                sh = max(abs(a - b) for a, b in zip(xo, xn)) / max(wo, wn)
                if sh > MANUAL_SHIFT_MAX_COLS:
                    repaged.append((col, f"列窗页坐标位移 {sh:.2f} 列宽"))
                    continue
        new_spec, worst = _remap_manual_spec(spec, old, new_mapper)
        out[col] = new_spec
        out_w = float(getattr(new_mapper, "out_w", 0) or 0)
        if out_w > 0 and any(not 0.0 <= (float(c["x0"]) + float(c["x1"])) / 2.0 <= out_w for c in new_spec):
            offwin.append(col)
        if worst > MANUAL_REMAP_FLAG_PX:
            flagged.add(col)
            print(f"⚠️ manual-cells p{page}c{col}：列图几何变了，钉子已换算到新列图（最大位移 {worst:.1f}px），送人核",
                  file=sys.stderr)
    if repaged:
        lst = "、".join(f"{book}:{page}:{c}（{why}）" for c, why in sorted(repaged))
        raise ManualPinRepaged(
            f"row_segment 拒切：整列钉写入时的页图／列窗与现行对不上（页图重裁过，或同号列窗在页上挪了超半列）：{lst}（书:页:列）。"
            f"钉子还是旧页图上的，换算会落到别的列；须按新页图迁钉（geom 平移到新图、列号改成新号，参考 CV0 split_remap.py），"
            f"确认钉子仍准、要照旧换算的：册配置 row_segment.manual_repage: allow")
    if offwin:
        lst = "、".join(f"{book}:{page}:{c}" for c in sorted(offwin))
        raise ManualPinOffWindow(
            f"row_segment 拒切：整列钉按列图几何换算到现行列窗后落在列图之外（列线改了、列号错位，钉子还是旧的那一列）：{lst}（书:页:列）。"
            f"先核对册配置 vline_overrides／列数有没有变；列号移位的钉子须按新列号重钉，不要照旧坐标套")
    if nobasis and nogeom == "refuse":
        lst = "、".join(f"{book}:{page}:{c}" for c in sorted(nobasis))
        raise ManualPinNoGeom(
            f"row_segment 拒切：整列钉没记列图几何底（geom），列图变了钉框会在页面上漂（如史記 p2 漂 6–35px）：{lst}（书:页:列）。"
            f"补 geom：scripts/pins_geom_backfill.py（用钉子当时的产物包，不自动补）；确认列窗没变、要照原坐标套：册配置 row_segment.manual_nogeom: allow")
    if nobasis:
        print(f"ℹ️ manual-cells p{page} 列 {sorted(nobasis)}：钉子没记列图几何底，照原坐标套（列图变了不会自动换算；"
              f"manager `guji pipeline seg pins-backfill-geom` 可补）", file=sys.stderr)
    return out, flagged


def pin_sha(pin: list[dict]) -> str:
    """钉子内容指纹（换算前；格号、种类、框逐项参与，按格号排序）。产物列的 `pin_sha` 记的是套用时这份钉子的指纹，
    钉子改了（哪怕只差 1px、哪怕列被换算过）就对不上。"""
    import hashlib
    import json
    rows = sorted(([int(c.get("slot", 0)), str(c.get("sub") or ""), str(c.get("kind") or "char"),
                    *[round(float(c.get(a, 0.0)), 3) for a in ("y0", "y1", "x0", "x1")]] for c in pin))
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:12]


_pin_sha = pin_sha


def _box_ink_ratio(img, x0: float, y0: float, x1: float, y1: float, ink_threshold: int) -> float:
    """格框内墨占比（列图坐标；口径同 `row_boundaries._ink_ratio`：框内灰度 < 阈值的像素 / 框面积）。
    人钉整列格、职名列的格不走 segment_column，格框落定后在这里补算 `CellRec.ink_ratio`（此前一律 0.0）。"""
    if img is None:
        return 0.0
    h, w = img.shape[:2]
    xa, xb = max(0, min(w, int(round(x0)))), max(0, min(w, int(round(x1))))
    ya, yb = max(0, min(h, int(round(y0)))), max(0, min(h, int(round(y1))))
    patch = img[ya:yb, xa:xb]
    if patch.size == 0:
        return 0.0
    return round(float((patch < ink_threshold).sum()) / float(patch.size), 4)



def _apply_thin_strip(pc: PageCells, ctx, p: "RowSegmentParams", page: int, wins: PageWindows) -> PageCells:
    """`thin_strip_fix`：逐列把落在笔画间隙的格线挪到字间隙（`impl/keben/thin_strip`）。关着原样返回。"""
    if not p.thin_strip_fix:
        return pc
    from ..impl.keben import thin_strip
    page_w = wins.page_size[0]
    cols, changed = [], False
    for cc in pc.columns:
        if not cc.ok or not cc.cells:
            cols.append(cc)
            continue
        img = ctx.image("column_image", column_key(page, cc.col))
        if img is not None and img.ndim == 3:
            img = img.mean(axis=2)
        body = [c for c in cc.cells if c.kind == "char" and not c.sub]
        moves, log = thin_strip.shift_boundaries(body, img, p.ink_threshold)
        if not moves:
            cols.append(cc)
            continue
        wrec = wins.column(cc.col)
        mapper = ColumnMapper.of(page_w, wrec) if wrec is not None else None
        cells = []
        for c in cc.cells:
            m = moves.get(c.slot) if (c.kind == "char" and not c.sub) else None
            if m is None:
                cells.append(c)
                continue
            y0, y1, x0, x1 = m
            cells.append(c.model_copy(update=dict(
                y0=y0, y1=y1, x0=x0, x1=x1,
                ink_ratio=_box_ink_ratio(img, x0, y0, x1, y1, p.ink_threshold),
                quad_page=(None if mapper is None else
                           [(round(x, 2), round(y, 2)) for x, y in mapper.quad_tr(x0, y0, x1, y1)]))))
        cols.append(cc.model_copy(update=dict(cells=cells, flags=[*cc.flags, *log])))
        changed = True
    return pc.model_copy(update=dict(columns=cols)) if changed else pc


def _apply_end_absorb(pc: PageCells, ctx, p: "RowSegmentParams", page: int, wins: PageWindows, manual_cols: set) -> PageCells:
    """`end_ink_absorb`：首格上边外／尾格下边外紧邻的连续墨并进格（吸收），或框外是整字时打列旗（`seg.end_absorb`）。关着原样返回。
    只挪首格 y0／尾格 y1，不增减格；骑线格、人钉列、职名列（roster）、抬头格不动。"""
    if not p.end_ink_absorb:
        return pc
    from ..seg import end_absorb as _ea
    page_w = wins.page_size[0]
    cols, changed = [], False
    for cc in pc.columns:
        if (not cc.ok or not cc.cells or cc.col in manual_cols or any(f.startswith(("roster", "manual")) for f in cc.flags)
                or any(f.startswith("straddle") for c_ in cc.cells for f in c_.flags)):
            cols.append(cc)
            continue
        img = ctx.image("column_image", column_key(page, cc.col))
        if img is None:
            cols.append(cc)
            continue
        if img.ndim == 3:
            img = img.mean(axis=2)
        plan = _ea.plan_column(img, cc.cells, cc.period or pc.period)
        if not plan:
            cols.append(cc)
            continue
        wrec = wins.column(cc.col)
        mapper = ColumnMapper.of(page_w, wrec) if wrec is not None else None
        cells, flags = list(cc.cells), list(cc.flags)
        H = img.shape[0]
        for i, end, act, e in plan:
            c = cells[i]
            if act == "overrun":
                flags.append(f"end_overrun:{end}:{c.slot}{c.sub or ''}:{e}")
                continue
            y0, y1 = c.y0, c.y1
            if end == "head":
                y0 = max(0.0, y0 - e - _ea.PAD)
            else:
                y1 = min(float(H), y1 + e + _ea.PAD)
            cells[i] = c.model_copy(update=dict(
                y0=y0, y1=y1, ink_ratio=_box_ink_ratio(img, c.x0, y0, c.x1, y1, p.ink_threshold),
                quad_page=(None if mapper is None else
                           [(round(x, 2), round(y, 2)) for x, y in mapper.quad_tr(c.x0, y0, c.x1, y1)]),
                flags=[*c.flags, "end_absorb"]))
            flags.append(f"end_absorb:{end}:{c.slot}{c.sub or ''}:{e}")
        cols.append(cc.model_copy(update=dict(cells=cells, flags=flags)))
        changed = True
    return pc.model_copy(update=dict(columns=cols)) if changed else pc


def _manual_follow_window(old: list[dict] | None, spec: list[dict], content_x) -> list[dict]:
    """钉子换算到新列窗后，贴着旧列窗边的格跟着窗边走（CV2 2026-12-21，脉经 2:18:2:8b，MJ 报）。

    钉子画在旧列窗里：最外侧的格（夹注左行 b 的左沿、右行 a 的右沿、整宽格的两沿）x 贴着旧窗边。后来 `column_warp.edge_expand` 把窗向外放宽，
    钉子经原图换算后仍停在旧窗边（x0 从 0 变 24），窗边外那截——越过界行的偏旁——不在任何钉格里，字框被钉格拦腰截掉（「以」左半）。
    这里把「钉子写入时 x 最外」（容差 5% 钉子总宽）的格的外沿放到新窗内容边（只外放、不收）；格框到墨还要经 `manual_ink_fit` 收，多放的空白不进产物框。
    `old`＝换算前的钉子（与 `spec` 同序同长），`content_x`＝新列窗内容区的左右沿（列图坐标）。"""
    if not old or not content_x or len(old) != len(spec):
        return spec
    ox0 = min(float(c["x0"]) for c in old)
    ox1 = max(float(c["x1"]) for c in old)
    cx0, cx1 = float(content_x[0]), float(content_x[1])
    out = []
    tol = max(0.5, 0.05 * (ox1 - ox0))                    # 手画的边差几 px（b 行左沿 2.0、个别格 0.0）都算贴着窗边
    for o, n in zip(old, spec):
        x0, x1 = float(n["x0"]), float(n["x1"])
        if float(o["x0"]) - ox0 < tol and x0 > cx0:
            x0 = cx0
        if ox1 - float(o["x1"]) < tol and x1 < cx1:
            x1 = cx1
        out.append({**n, "x0": x0, "x1": x1} if (x0, x1) != (float(n["x0"]), float(n["x1"])) else n)
    return out


def _apply_manual_cells(pc: PageCells, manual: dict[int, list[dict]], gate: GateManifest,
                        wins: PageWindows, grid_n: int = 0, geoms: dict[int, dict] | None = None,
                        img_of=None, ink_threshold: int = 128, nogeom: str = "allow", book: str | None = None,
                        follow_window: bool = False, repage: str = "allow") -> PageCells:
    """人工指定的整列格（`lookup.resolved_manual_cells`）替换算法切出的那一列。

    与职名页同一套下游约定：列级 flags 带 `roster`（闸3 不按版式格数拦、Step4 不按格线裁）加 `manual_cells`，
    `boundaries` 为空；雙行 a/b 同 slot 共 pos，`gap_center` = 两行之间的缝。未过交接闸的列不动。

    `grid_n`（职名页开了 `roster_grid_slots` 时 = 每列格数）：人裁的号是格网号、可以跳号，`n_body_slots` 取格数与
    最大号的大者（同职名分支），最大号超过格数的列打 `roster_slot_overflow`。0（缺省）＝照旧按不同号的个数。

    `img_of(col) -> 列图`（给了就按钉后的格框补算 `ink_ratio`；缺省不给＝0.0，单测用）。"""
    if not manual:
        return pc
    pin_src = manual                                       # 换算前的钉子：指纹按它算（过期判据拿中心库里的钉子比）
    manual, remapped = _remap_manual(manual, geoms, wins, pc.page, nogeom, book, repage) if geoms is not None else (manual, set())
    page_w = wins.page_size[0]
    cols = []
    for cc in pc.columns:
        spec = manual.get(cc.col)
        gc = next((g for g in gate.columns if g.col == cc.col), None)
        if spec is None or gc is None:
            cols.append(cc)
            continue
        spec = _manual_follow_window(pin_src.get(cc.col), spec, gc.content_x) if follow_window and cc.col in remapped else spec
        wrec = wins.column(cc.col)
        mapper = None
        if wrec is not None:
            mapper = ColumnMapper.of(page_w, wrec)
        # 缝按父路径算（2026-12-11 嵌套小注：`ba`／`bb` 用外层左行里嵌套两行之间的缝；一层夹注与單行小注照旧用列缝）
        gaps: dict[str, float] = {}
        for par in {(c.get("sub") or "")[:-1] for c in spec if c.get("sub")} | {""}:
            a_x = [c["x0"] for c in spec if (c.get("sub") or "") == par + "a"]
            b_x = [c["x1"] for c in spec if (c.get("sub") or "") == par + "b"]
            if a_x and b_x:
                gaps[par] = (min(a_x) + max(b_x)) / 2.0
        cells: list[CellRec] = []
        col_im = img_of(cc.col) if img_of is not None else None
        for order, c in enumerate(spec):
            kind = c.get("kind") or "char"
            cells.append(CellRec(
                ink_ratio=_box_ink_ratio(col_im, c["x0"], c["y0"], c["x1"], c["y1"], ink_threshold),
                slot=int(c["slot"]), pos=int(c["slot"]), y0=float(c["y0"]), y1=float(c["y1"]),
                x0=float(c["x0"]), x1=float(c["x1"]), kind=kind, sub=c.get("sub"), order=order,
                gap_center=gaps.get((c.get("sub") or "")[:-1]) if kind.startswith("jiazhu") else None, raised=False,
                flags=["manual"],
                quad_page=(None if mapper is None else
                           [(round(x, 2), round(y, 2))
                            for x, y in mapper.quad_tr(c["x0"], c["y0"], c["x1"], c["y1"])])))
        n_pos = len({c.pos for c in cells})
        over = []
        if grid_n:
            top = max((c.pos for c in cells), default=0)
            n_pos = max(grid_n, top)
            over = ["roster_slot_overflow"] if top > grid_n else []
        cols.append(ColumnCells(
            ok=True, n_body_slots=n_pos, cells=cells, boundaries=[], em=None,
            flags=["roster", "manual_cells", *over, *(["manual_cells_remapped"] if cc.col in remapped else [])], col=cc.col, n_raised=0, period=gate.period,
            ref_w=gate.ref_w, content_x=gc.content_x, border_top=gc.border_top,
            border_bottom=gc.border_bottom, top_slack=0.0, pin_sha=_pin_sha(pin_src[cc.col])))
    return PageCells(page=pc.page, period=pc.period, ref_w=pc.ref_w, columns=cols)


def _ref_declared(book) -> bool:
    prof = getattr(book, "reference_profile", None)
    return bool(prof is not None and prof.declared)


def _ref_has_column(book) -> bool:
    """本册有没有可能是逐列参照的页（未声明＝有，行为照旧）。整册 none／text 时不自动配页。"""
    prof = getattr(book, "reference_profile", None)
    if prof is None or not prof.declared:
        return True
    return prof.default == "column" or any(s.kind == "column" for s in prof.segments)


def _pm_pins(p: "RowSegmentParams") -> str:
    """自动配页用的钉位表：逐列带格位只有 `pins` 档读；逐列无格位各档都读（已钉的页当硬约束）。"""
    return p.page_map_pins if p.page_map == "pins" or p.page_map_ref == "column_text" else ""


def _pm_ref(p: "RowSegmentParams") -> dict | None:
    """自动配页的参照类型（`row_segment_pagemap` 按它分派）；缺省 `column_slots` 给 None，走原路径。"""
    if p.page_map_ref == "column_text":
        return {"kind": "column_text", "file": p.page_map_ref_file, "overrides": p.page_map_overrides,
                **({"expect": True} if p.page_map_expect else {})}
    return None


def _regrow_grid_end(cands, best, scores, junk, img, gc, grid, n_body_col, gate, p, lay, lay_of, seg, score, junkf, in_seal, seal_impl, lkw=None):
    """选中等距格网时看列端：格网之外还有整字的墨就在那端接一格重切（见 `RowSegmentParams.grid_end_regrow`）。
    返回 (best, 新正文格数或 0)；成功时把新候选追加进 cands／junk／scores。"""
    rb, n_rb, t_sb, occ_b, why_b = cands[best]
    bds = sorted(rb.boundaries)
    if len(bds) < 3 or gc.border_bottom is None:
        return best, 0
    top_lim = (gc.border_top or 0.0) + END_FRAME_MARGIN
    bot_lim = gc.border_bottom - END_FRAME_MARGIN
    head = end_ink_rows(img, gc.content_x, top_lim, bds[0], p.ink_threshold) if n_rb == 0 else 0
    tail = end_ink_rows(img, gc.content_x, bds[-1], bot_lim, p.ink_threshold)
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
    junk.append(junkf(r2, occ2, gc.content_x, p.ink_threshold, gate.period, in_seal, seal_impl.GAP_SLOTS_EMPTY))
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
