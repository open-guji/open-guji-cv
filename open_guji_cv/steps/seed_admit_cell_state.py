"""C1 进库准入（`seed_admit`）的「格况」判定（第四步 4c `cell_state`）：这一格有没有字、被印章／墨点／切坏／符号占了没有。

判完怎么放行仍由收尾（`seed_admit.SeedAdmitStep`）定。CV4 整理 P1a（2026-11-28）从 seed_admit.py、seed_admit_lanes.py **原样搬来，不改行为**。
"""

from __future__ import annotations

from contextvars import ContextVar

from ..core.step import RunContext
from ..products.kinds.recog import PageAlignRef
from ..products.kinds.recog import PageMatch
from ..utils.gap import is_gap
from .decide import _opt
from .seed_admit_common import _LANE_HARD, _pinned_char
from ..core.table_cols import is_table_col
from .seed_admit_common import _demote
from .seed_admit_params import SeedAdmitParams
import re



_JIAZHU_UNEVEN_RE = re.compile(r"jiazhu_uneven:(\d+)-(\d+)")


def jiazhu_uneven_spans(ctx: RunContext, page: int) -> dict[int, list[tuple[int, int]]]:
    """列旗 `jiazhu_uneven:<首格>-<末格>` → {列: [(首格, 末格)…]}（只读 Step3 字格的列旗，不看放行状态；4c `cell_state` 的证据）。
    备选格网（alt_columns）的列旗一并认；一列有多份备选（`alt_k`）时按 (列, alt_id) 分开认：只认这一遍钉住的那份（`AltView.alt_id`，
    没钉＝a1），a2／a3 的列旗不连带 a1。读不到字格或没有这面列旗就是空表。"""
    cells = _opt(ctx, "cells", page)
    if cells is None:
        return {}
    spans: dict[int, list[tuple[int, int]]] = {}
    pinned = ctx.alt_id(page) if hasattr(ctx, "alt_id") else None
    from ..products.alt_id import alt_id_of, want_alt_id
    alts = [c for c in (getattr(cells, "alt_columns", None) or []) if alt_id_of(c) == want_alt_id(pinned, c.col)]
    for cc in list(cells.columns) + alts:
        for fl in cc.flags or []:
            m = _JIAZHU_UNEVEN_RE.match(fl)
            if m:
                spans.setdefault(cc.col, []).append((int(m.group(1)), int(m.group(2))))
    return spans


def _jiazhu_uneven_pass(ctx: RunContext, page: int, out: list, mmap: dict | None = None,
                        amap: dict | None = None, coord: dict | None = None,
                        spans: dict[int, list[tuple[int, int]]] | None = None) -> int:
    """雙行小注分法不均闸（只降级）。→ 降级格数。

    Step3 雙行小注逐步切（书级钩子 `impl/keben/jiazhu_step`，史記书仓覆盖）按整理本分法切、两行分法不是 ⌈N/2⌉／⌊N/2⌋ 的段，
    列旗记 `jiazhu_uneven:<首格>-<末格>`；段内的夹注格（sub a／b）送审，doubt 码 `jiazhu_uneven`、
    `evidence.seg_kind=jiazhu_uneven`（待审归 seg_defect，细分 jiazhu_uneven，review/reasons.py，A31 11-04 定）。
    已放行、且放行字＝字形库首选＝整理本字（三者一致，图上有字形证据）的格不降（第 10 轮整列送审 8 列 276 格、其中 210 格三者一致，11-04 收窄）。
    没有这面列旗（开关关、别的书）时什么都不做。备选格网（alt_columns）的列旗一并认：换了列的格也送审。人裁不动。
    `spans`：4c `cell_state` 产物里存的列旗（`jiazhu_uneven_spans` 的结果；2026-11-28 起必给，不再现算）。"""
    if spans is None:
        raise ValueError("_jiazhu_uneven_pass 必给 spans（4c cell_state 产物）")
    if not spans:
        return 0
    n = 0
    for col in out:
        sp = spans.get(col.col)
        if not sp:
            continue
        for rec in col.chars or []:
            if rec.sub not in ("a", "b") or not any(a <= rec.slot <= b for a, b in sp):
                continue
            if rec.provenance == "human" or rec.channel == "human":
                continue
            if rec.admit and _jiazhu_three_agree(rec, (mmap or {}).get(rec.id), amap or {}, coord or {}):
                continue                      # 放行字＝库首选＝整理本字：图上有字形证据说这格切对了，不降（第 10 轮 8 列 210 格，11-04）
            if "jiazhu_uneven" not in (rec.doubts or []):
                rec.doubts = list(rec.doubts or []) + ["jiazhu_uneven"]
            rec.evidence = {**(rec.evidence or {}), "seg_kind": "jiazhu_uneven"}
            if rec.admit:
                _demote(rec, "jiazhu_uneven")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    return n


def _jiazhu_three_agree(rec, m, amap: dict, coord: dict) -> bool:
    """放行字、字形库首选、整理本字（现役对位，没有就坐标对位）三者相同。"""
    top = (m.candidates[0][0] if m is not None and m.candidates else None)
    ref = (amap.get(rec.id) or (None, None))[0] or coord.get(rec.id)
    return bool(rec.char) and top == rec.char and ref == rec.char


_LIB_CHANNELS = ("match_", "dual", "iron")


def _symbol_review_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list, mmap: dict,
                        human_shapes: dict) -> int:
    """特殊符号送审（只降级，放在各补放遍之后、human_unbound 之前）。→ 降级格数。见 `SeedAdmitParams.symbol_review`。"""
    from collections import Counter

    from .align_ref import topk_src_map
    from ..hanzi.symbols import is_symbol
    rtop = topk_src_map(ctx, page, 1, getattr(p, "read_3c", False))
    n_human = Counter(c for c in human_shapes.values() if is_symbol(c))
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.provenance == "human" or rec.channel == "human":
                continue
            m = mmap.get(rec.id)
            lib_top = getattr(m, "char", None) if m is not None else None
            rare_top = (rtop.get(rec.id) or [None])[0]
            hint = [c for c in (rec.char, lib_top, rare_top) if c and is_symbol(c)]
            if not hint:
                continue
            ch_ = rec.channel or ""
            if rec.admit and rec.char and is_symbol(rec.char):
                down = not (ch_.startswith(_LIB_CHANNELS) and n_human[rec.char] >= p.symbol_min_human)
            else:
                down = rec.admit and ch_.startswith("context")
            if down:
                _demote(rec, "symbol_review")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
            if not rec.admit:
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["symbol"]))
                rec.evidence = {**(rec.evidence or {}), "symbol": hint[0]}
    if n:
        ctx.log(f"seed_admit p{page}: 特殊符号送审 {n} 格（doubt symbol）")
    return n


#: 盖章空栏判空不碰的强通道（context 不在内：vol04 p220 那个经 context 误放行的「一」要能改掉）
_SEAL_STRONG = frozenset({"match_ref", "match_solo", "witness3", "match_margin", "iron"})


def _seal_blank_flip(out: list, seal: dict, coord: dict) -> int:
    """盖章空栏判空的格级保险（`seal_blank_page`，道 B 规格 overview#493）。→ 从放行挪走的格数。

    `seal` 是 `occlusion.page_seal_blank` 的候选格（印框内、重叠够）。候选格同时满足下列三条才挪：
    ①坐标对位无字（缺失或空串；`〓` 占位算有字）；②未被强通道放行（`_SEAL_STRONG`）；③非人裁、非排除、
    不是已被密度遮挡闸（`occluded`）管着的格。挪法：`admit=False`、`char=None`、doubts 记 `occluded`、
    evidence 记 `occluded.via=coord_blank、ref_blank=True`——与 `_review_lanes_pass` 的 coord_blank 分支接上。
    只改格、不改别的；不做任何判空，判非字由 lane 的 `lane_seal` 来做。"""
    if not seal:
        return 0
    demoted = 0
    for col in out:
        for rec in col.chars or []:
            hit = seal.get((col.col, rec.slot, rec.sub or ""))
            if hit is None or rec.channel == "human" or rec.provenance == "human":
                continue
            doubts = set(rec.doubts or [])
            if "excluded" in doubts or "occluded" in doubts:
                continue
            if rec.admit and rec.channel in _SEAL_STRONG:
                continue
            if coord.get(rec.id):                # 坐标对位有字（非空串）：不是空栏
                continue
            if rec.admit:
                demoted += 1
            _demote(rec, "seal_blank_flip")
            rec.admit, rec.channel, rec.char, rec.provenance = False, None, None, ""
            rec.doubts = sorted(doubts | {"occluded"})
            rec.evidence = {**(rec.evidence or {}),
                            "occluded": {"via": "coord_blank", "ref_blank": True,
                                         "seal_blank": hit["seal_score"], "overlap": hit["overlap"]}}
    return demoted


#: 1：`follow_ref` 表里有整理本形、本格字不是表里那一形时，仍按参校本取异体（cv#1438）。



def header_formula_lines(ctx: RunContext, page: int, p: "SeedAdmitParams") -> dict[int, str]:
    """题列（列旗 `header_ref:<整理本行>`）整行是套语的列 → {列: 整理本行}（读 Step3 列旗，不看放行状态；4c `cell_state` 的证据）。"""
    cells = _opt(ctx, "cells", page)
    if cells is None:
        return {}
    formula = re.compile(p.lane_header_formula_re)
    lines: dict[int, str] = {}
    for cc in cells.columns:
        # 列端有格被判成框线／碎墨记空（layout_frame_junk）＝这一列格位与字对不上，数字数靠不住
        if any(fl.startswith("layout_frame_junk") for fl in cc.flags or []):
            continue
        for fl in cc.flags or []:
            if fl.startswith("header_ref:") and formula.fullmatch(fl[len("header_ref:"):]):
                lines[cc.col] = fl[len("header_ref:"):]
    return lines


def _header_formula_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list,
                         lines: dict[int, str]) -> int:
    """`lane_header_formula`：题列（列旗 `header_ref:<整理本行>`）整行是套语、字格数＝字数 → 未放行的格按整理本行逐字放行。→ 放行格数。
    `lines`：4c `cell_state` 产物里存的题列（`header_formula_lines` 的结果）；必给，不再现算。"""
    n = 0
    for col in out:
        line = lines.get(col.col)
        if not line:
            continue
        recs = [r for r in (col.chars or []) if "excluded" not in (r.doubts or []) or r.char]
        try:
            recs.sort(key=lambda r: int(str(r.id).split(":")[3].rstrip("ab")))
        except (IndexError, ValueError):
            continue
        if len(recs) != len(line):
            continue
        # 已放行的格与整理本行同位字不一致：个别格是机器放错（一/二、九/十 近形，目錄页题列常见），按整理本改；
        # 超过三分之一不一致＝整列错位（字数碰巧相等），整列不动。人裁的格不碰。
        conflicts = sum(1 for r, ch in zip(recs, line)
                        if r.admit and r.char and r.char != ch and r.channel != "human" and r.provenance != "human")
        if conflicts * 3 > len(recs):
            continue
        for rec, ch in zip(recs, line):
            if rec.channel == "human" or rec.provenance == "human" or (rec.admit and rec.char == ch):
                continue
            ev = rec.evidence or {}
            prev_char, prev_admit = rec.char, rec.admit
            rec.admit, rec.channel, rec.provenance, rec.char = True, "header_formula", "align", ch
            rec.evidence = {**ev, "lane": {"lane": "header_formula", "line": line, "prev_admit": prev_admit,
                                           "prev_doubts": list(rec.doubts or []), "prev_char": prev_char},
                            "no_glyph_lib": True}
            rec.doubts = ["lane_header_formula"]
            n += 1 if not prev_admit else 0
    return n


def _occluded(ctx: RunContext, page: int, match: PageMatch, p: "SeedAdmitParams",
              amap: dict) -> dict[str, tuple[float, str | None, str]]:
    """本页被印章／大片污损遮住的格 → {字位 id: (密度, 默认字, 默认字来源)}。

    来源：`coord`（坐标对位的整理本字）/ `coord_blank`（坐标对位说是空格位，默认字 None）/
    `align`（现役对位字）/ `none`。读不到 Step3 字格或原图就当没有遮挡（返回空表）。"""
    from .occlusion import page_occluded
    hit = page_occluded(ctx, page, p)
    if not hit:
        return {}
    ref: PageAlignRef | None = _opt(ctx, "align_ref", page)
    coord = {c.id: c.ref_char for c in (ref.coord if ref else [])}
    past = set()
    if ref is not None:
        from .align_ref_coord import COORD_PAST_LEAF
        past = {int(k) for k, v in ref.coord_fallback.items() if v == COORD_PAST_LEAF}
    if p.occluded_ref_empty_blank and ref is not None:
        past |= {int(k) for k, v in ref.coord_fallback.items() if v == "整理本行为空"}
    manual = _manual_seal_cells(ctx, page) if p.occluded_manual_seal_blank else set()
    out: dict[str, tuple[float, str | None, str]] = {}
    for cc in match.columns:
        # 整理本这半叶没有这一列、现役对位也没给这一列任何字 → 整理本说这儿没字
        # （`occluded_seal_align_yield`：印纹上被现役对位硬配的字不算）
        blank_col = cc.col in past and not any(
            r.id in amap and not (p.occluded_seal_align_yield and (cc.col, r.slot, r.sub or "") in hit)
            for r in cc.chars)
        for r in cc.chars:
            dens = hit.get((cc.col, r.slot, r.sub or ""))
            if dens is None:
                continue
            seal_blank = (r.id not in coord
                          and ((blank_col and p.occluded_seal_align_yield)
                               or (cc.col, r.slot, r.sub or "") in manual)
                          and not _lib_reads_char(r, p.occluded_seal_keep_cov))
            if seal_blank:
                # 整理本说这儿没字／人定印框：印纹上的现役对位字不作默认字
                out[r.id] = (dens, None, "coord_blank")
            elif r.id in coord and is_gap(coord[r.id]):
                # 逐列本里没有码表的 PUA 生僻字占位：知道这儿有字、不知道是哪个
                out[r.id] = (dens, None, "coord_pua")
            elif r.id in coord:
                ch = coord[r.id]
                out[r.id] = (dens, ch or None, "coord" if ch else "coord_blank")
            elif r.id in amap:
                out[r.id] = (dens, amap[r.id][0], "align")
            elif blank_col:
                out[r.id] = (dens, None, "coord_blank")
            else:
                out[r.id] = (dens, None, "none")
    return out


def _lib_reads_char(r, keep_cov: float) -> bool:
    """库认得出这一格（判 same，或判 unsure 且首位相似度 ≥ `keep_cov`）：印压真字，不按印纹判空。"""
    if r.verdict == "same":
        return True
    top = max((float(c[1]) for c in (r.candidates or [])), default=float(r.cov or 0.0))
    return r.verdict == "unsure" and top >= keep_cov


def _manual_seal_cells(ctx: RunContext, page: int) -> set[tuple[int, int, str]]:
    """人定印框（`seals` 产物里 `source="manual"` 的印）压着的格 {(col, slot, sub)}；重叠门槛同遮挡判据
    （大印 `OCC_SEAL_OVERLAP`、小印 `OCC_CRISP_OVERLAP`）。没有 `seals` 产物或 Step3 字格就是空集。"""
    from .occlusion import OCC_CRISP_OVERLAP, OCC_SEAL_OVERLAP, seal_overlap_cells
    has = getattr(ctx, "has_product", None)
    if has is None or not has("seals", page):
        return set()
    seals = [s for s in ctx.product("seals", page).seals if s.source == "manual"]
    cells = _opt(ctx, "cells", page) if seals else None
    if cells is None:
        return set()
    return (set(seal_overlap_cells(cells, seals, "stain", OCC_SEAL_OVERLAP))
            | set(seal_overlap_cells(cells, seals, "crisp", OCC_CRISP_OVERLAP)))


_SRB_FROM_MAX_GAP = 0.03   # symbol_ref_blank_from：○ 与库首位（口囗□日四）的 cov 差上限（SJ 17/40/41 册实测 0.003–0.02）


def _coord_dup_as_blank(out: list, amap: dict, coord: dict) -> dict:
    """`symbol_coord_dup`：坐标对位只是兜底、给了字，但**锚定对位没给这一格任何字，且这个字恰是同列同行（同 sub）相邻格锚定对位字**——
    说明这一格是印本多出来的字位（○ 圈号、整理本不录），坐标兜底顺着往后数、借了下一格的字（汉书 36–53 的「○宋祁曰」：○ 的坐标字是「宋」，
    而下一格「宋」锚定对位就是「宋」）。这种格把坐标字当空格位（`""`），交给 `symbol_ref_blank`／`symbol_shape` 去认圈。
    只改给符号通道看的这份坐标表，不动别处；返回新字典。"""
    res = dict(coord)
    for col in out:
        rows: dict = {}
        for rec in col.chars or []:
            rows.setdefault(rec.sub or "", []).append(rec)
        for recs in rows.values():
            recs.sort(key=lambda r: r.slot)
            for i, rec in enumerate(recs):
                ref = coord.get(rec.id)
                if not ref or (amap.get(rec.id) or (None,))[0]:
                    continue
                near = {(amap.get(recs[j].id) or (None,))[0] for j in (i - 1, i + 1) if 0 <= j < len(recs)}
                if ref in near:
                    res[rec.id] = ""
    return res


def _symbol_ref_blank_pass(p: "SeedAdmitParams", out: list, mmap: dict, coord: dict) -> int:
    """符号字块遇整理本空格位（`symbol_ref_blank`）：库首位是册里点名的符号、cov 够、对位说此位是空格 → 放行为该符号（升）。
    → 新放行格数。放在 `symbol_review` 之后，把它降下去的那批圈号接回来。"""
    syms = frozenset(p.symbol_ref_blank)
    frm = frozenset(p.symbol_ref_blank_from)
    n = 0
    for col in out:
        col_cov = sum(1 for r in col.chars or [] if coord.get(r.id) is not None) if p.symbol_ref_gap else 0
        for rec in col.chars or []:
            if rec.provenance == "human" or rec.channel == "human":
                continue
            ds = {d for d in (rec.doubts or []) if isinstance(d, str)}
            if "occluded" in ds or "excluded" in ds or (rec.evidence or {}).get("occluded"):
                continue
            c0 = coord.get(rec.id)
            gap = c0 is None and p.symbol_ref_gap and col_cov >= p.symbol_ref_gap_min_col
            if c0 != "" and not gap:
                continue
            from_ok = bool(rec.char) and rec.char not in syms and rec.char in frm
            if rec.char and rec.char not in syms and not from_ok:
                continue
            m = mmap.get(rec.id)
            cands = list(getattr(m, "candidates", None) or [])
            thr = p.symbol_ref_gap_cov if gap else p.symbol_ref_blank_cov
            if from_ok:
                # `symbol_ref_blank_from`：本格字被误判成 口囗□日四（圈号 ○ 的图），库首位也是它、○ 在库前三名、cov 够、与首位差不超过 _SRB_FROM_MAX_GAP
                top3 = cands[:3]
                if not top3 or top3[0][0] not in frm or float(top3[0][1]) < thr - _SRB_FROM_MAX_GAP:
                    continue
                hit = next(((c, float(v)) for c, v in top3 if c in syms and float(v) >= thr and float(top3[0][1]) - float(v) <= _SRB_FROM_MAX_GAP), None)
                if hit is None:
                    continue
                sym, cov = hit
            else:
                if not cands or cands[0][0] not in syms or float(cands[0][1]) < thr:
                    continue
                sym, cov = cands[0][0], float(cands[0][1])
            _demote(rec, "symbol_ref_blank")
            ev = dict(rec.evidence or {})
            ev["lane"] = {"lane": "symbol_ref_blank", "lib": sym, "cov": round(cov, 4),
                          "prev_doubts": list(rec.doubts or []), **({"via": "gap"} if gap else {}),
                          **({"from": rec.char} if from_ok else {})}
            ev.pop("symbol", None)
            rec.evidence = ev
            rec.admit, rec.channel, rec.provenance, rec.char = True, "symbol_ref_blank", "match", sym
            rec.doubts = ["lane_symbol_ref_blank"]
            n += 1
    return n


# ── 符号圈通道（`symbol_shape`，CV4 2026-12-01；判形原型 WYG ai-team 全书整理/汉书/圈判形/circle_shape.py）──
_CIRCLE_ASPECT = (0.70, 1.45)      # 墨外框宽高比
_CIRCLE_BAND = 0.30                # 环带 [r(1-BAND), r(1+BAND)]
_CIRCLE_MIN_INK = 150              # 墨点数下限
_CIRCLE_MIN_SIDE = 20              # 字块短边下限（像素）
_CIRCLE_SECTORS = 36               # 环带角度分格数


def _round95(ys, xs) -> float:
    """墨点协方差白化（消掉椭圆）后，外缘（p95）半径 / 中位半径：圈≈1.0–1.24，方形口≥1.277（史記 28 个方形口、300 个放行 ○ 实测，12-09）。"""
    import numpy as np
    p = np.c_[xs - xs.mean(), ys - ys.mean()].astype(float)
    w, v = np.linalg.eigh(np.cov(p.T))
    if w.min() <= 1e-9:
        return 9.0
    q = p @ (v @ np.diag(w ** -0.5) @ v.T).T
    d = np.hypot(q[:, 0], q[:, 1])
    return float(np.percentile(d, 95) / max(float(np.median(d)), 1e-9))


_CIRCLE_CORNER_MAX = 0.03          # 方圆判据②：墨在外框四角（归一化半径 >1.15）的占比上限；圈≈0（实测最大 0.019），理想方框 0.25–0.33


def _corner_frac(ys, xs) -> float:
    """墨点落在墨外框四角（外框归一化后到中心距离 >1.15）的比例：圆圈≈0，方框的角有墨。"""
    import numpy as np
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    u = (xs - (x0 + x1) / 2) / max((x1 - x0) / 2, 1)
    v = (ys - (y0 + y1) / 2) / max((y1 - y0) / 2, 1)
    return float((np.hypot(u, v) > 1.15).mean())


def circle_shape(ink, *, in_band_min: float = 0.90, center_max: float = 0.02,
                 ring_cov: float = 0.97, broken_cov: float = 0.72, round_max: float = 0.0) -> tuple[str, dict]:
    """格内二值墨（True=墨，二维 numpy）→ ("ring" 闭合圈 | "broken_ring" 断口圈 | "other", 特征)。只用几何，不看字形库、不看整理本字。

    ①墨外框宽高比 0.70–1.45；②以墨质心为圆心、墨到圆心的平均半径 r 为准，环带 [0.7r,1.3r] 内的墨占全部墨 ≥ `in_band_min`（圈外无别的字或大块噪点）；
    ③圆心附近（< 0.45r）墨占比 ≤ `center_max`（空心）；④环带内 36 个角格有墨的占比 cov：≥ `ring_cov` ring，≥ `broken_cov` broken_ring。
    `round_max`>0（方圆判据）时：闭合圈要白化外缘半径比 < round_max；断口圈仍须 in_band≥0.90、center≤0.02（放宽粗圈只给闭合圈）。"""
    import numpy as np
    h, w = ink.shape
    f: dict = {"w": int(w), "h": int(h)}
    tot = int(ink.sum())
    if min(h, w) < _CIRCLE_MIN_SIDE or tot < _CIRCLE_MIN_INK:
        return "other", f
    ys, xs = np.nonzero(ink)
    asp = (xs.max() - xs.min() + 1) / (ys.max() - ys.min() + 1)
    f["aspect"] = round(float(asp), 3)
    cy, cx = ys.mean(), xs.mean()
    d = np.hypot(ys - cy, xs - cx)
    r = float(d.mean())
    f["r"] = round(r, 1)
    sel = (d >= r * (1 - _CIRCLE_BAND)) & (d <= r * (1 + _CIRCLE_BAND))
    in_band = float(sel.mean())
    center = float((d < r * 0.45).mean())
    ang = (np.arctan2(ys - cy, xs - cx) + np.pi) / (2 * np.pi)
    cov = len(set((ang[sel] * _CIRCLE_SECTORS).astype(int).tolist())) / _CIRCLE_SECTORS
    f.update(in_band=round(in_band, 3), center=round(center, 3), cov=round(cov, 3))
    if not (_CIRCLE_ASPECT[0] <= asp <= _CIRCLE_ASPECT[1]) or in_band < in_band_min or center > center_max:
        return "other", f
    if cov >= ring_cov:
        if round_max > 0:                      # 只查闭合圈：断口弧白化后质心偏、比值本就大，不能用
            f["round95"] = round(_round95(ys, xs), 3)
            f["corner"] = round(_corner_frac(ys, xs), 3)
            if f["round95"] >= round_max or f["corner"] > _CIRCLE_CORNER_MAX:
                return "other", f              # 方形（口）：白化后外缘半径比圆大，或四角有墨（理想方框 round95 反而只有 1.25）
        return "ring", f
    if cov >= broken_cov:
        if round_max > 0 and (in_band < 0.90 or center > 0.02):
            return "other", f                  # 放宽粗圈（in_band／center 调低）只给闭合圈；断口弧仍按严格口径（殿本整格裁图里的杂墨会过松门）
        return "broken_ring", f
    return "other", f


def _patch_ink(img):
    """字块灰度图 → 二值墨（True=墨）；暗底的块反相。"""
    import numpy as np
    g = np.asarray(img)
    if g.ndim == 3:
        g = g[..., :3].mean(axis=2)
    ink = g < 128
    return ~ink if ink.mean() > 0.5 else ink


def _symbol_shape_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list, amap: dict, coord: dict,
                       patch_missing: dict) -> int:
    """符号圈通道（`symbol_shape`，缺省关、按书开）：整理本此位**没字（缺／空格位）或就是**名单里的符号（目前只有 ○，汉书整理本的 ○ 在对位里常是空格位）、
    格自己也往符号上靠（库／放行字是 ○，或是 `symbol_shape_from` 里的口囗□日曰四〇◯，或有 symbol 提示——`symbol_review` 写的 `evidence.symbol`，即 5-b 按图首位是符号；
    参校位缺（ref_gap）、库首位是 巴／說 这类不在名单里的字时就靠这条，前提是册配置 `font.charset.symbols: true` 让 5-b 字表收符号；或开 `symbol_shape_gap`，参校位无字时不要求这一条、判形独立作证）、字块判形为闭合圈（或断口圈）→ 放行为该符号，
    通道 `symbol_shape`，不走库匹配（库对 ○ 的近邻口／日／曰总是 unsure）。排在 `symbol_review`／`symbol_ref_blank` 之后，故不会被前者降回去。
    不碰人裁格、不碰 occluded／excluded 格。已放行成别字的格（整理本是 ○、图是圈）也改放 ○，原放行记在 `evidence.demoted_from`。
    → 净新增放行格数（原已放行的格改字不计）。"""
    from .seed_admit_common import PatchUnavailable, _page_patch
    syms = frozenset(p.symbol_shape)
    frm = frozenset(p.symbol_shape_from)
    allow_broken = bool(p.symbol_shape_broken)
    kw = dict(in_band_min=p.symbol_shape_in_band, center_max=p.symbol_shape_center_max,
              ring_cov=p.symbol_shape_ring_cov, broken_cov=p.symbol_shape_broken_cov,
              round_max=p.symbol_shape_round_max)
    n = 0
    for col in out:
        for rec in col.chars or []:
            if rec.provenance == "human" or rec.channel == "human":
                continue
            ref = (amap.get(rec.id) or (None,))[0] or coord.get(rec.id)
            if ref and ref not in syms:
                continue                       # 整理本此位是别的字：不碰（真圈也不改，留人审）
            sym = ref if ref in syms else (rec.char if rec.char in syms else (rec.evidence or {}).get("symbol"))
            gap_ok = bool(getattr(p, "symbol_shape_gap", False)) and not ref      # 参校位无字：不要求格往符号上靠，由判形独立作证
            if sym not in syms and not (rec.char and rec.char in frm) and not gap_ok:
                continue                       # 格自己也没往符号上靠（不是 ○、不是 口囗□日曰四〇◯、无 symbol 提示）
            sym = sym if sym in syms else next(iter(syms))
            ds = {d for d in (rec.doubts or []) if isinstance(d, str)}
            if "occluded" in ds or "excluded" in ds or (rec.evidence or {}).get("occluded"):
                continue
            if rec.admit and rec.char == sym:
                continue
            try:
                img = _page_patch(ctx, page, col.col, rec.slot, rec.sub)
            except PatchUnavailable:
                if p.patch_missing != "skip":
                    raise
                patch_missing.setdefault(rec.id, []).append("symbol_shape")
                continue
            label, feat = circle_shape(_patch_ink(img), **kw)
            if label != "ring" and not (allow_broken and label == "broken_ring"):
                continue
            was = rec.admit
            _demote(rec, "symbol_shape")
            ev = dict(rec.evidence or {})
            ev["symbol_shape"] = {"sym": sym, "shape": label, "prev": rec.char, "prev_doubts": list(rec.doubts or []),
                                  **{k: feat[k] for k in ("aspect", "in_band", "center", "cov") if k in feat}}
            ev.pop("symbol", None)
            rec.evidence = ev
            rec.admit, rec.channel, rec.provenance, rec.char = True, "symbol_shape", "match", sym
            rec.doubts = []
            if not was:
                n += 1
    return n


#: 圈形守卫放过的字（真字形可能判成圈的方环字＋圈号本身；CV3 12-23 名单）：放行字在这里面的格不碰。
RING_GUARD_KEEP = frozenset("○〇◯口囗□日曰四")


def _ring_guard_pass(ctx: RunContext, page: int, p: "SeedAdmitParams", out: list, amap: dict, coord: dict,
                     mmap: dict, patch_missing: dict) -> tuple[int, int]:
    """圈形守卫（2026-12-23 CV4，汉书圆圈 ○ 被字形库里标成「宋」的圆圈刻例放成「宋」，247 格；恒开、不进参数）：
    非人裁、已放行、放行字不在 `RING_GUARD_KEEP` 的格，字块图判为圈（`utils.symbol_guard.classify_symbol`＝ring，断弧也算）时不许当字放行：
    ①整理本此位无字（缺／空格位）或就是符号 → 改放 ○（通道 `symbol_shape`，`evidence.ring_guard.via` 记 ref_empty／ref_symbol）；
    ②整理本此位有别的字 r：下一格（同列同半格、格号+1）的最终字或库首位恰是 r ＝ 参校字错开一格 → 改放 ○（via=ref_shift）；
    ③其余（参校字没落到下一格）→ 退待审（doubt `symbol`，同 `symbol_review`），不改字。
    不碰人裁、occluded／excluded 格。→ (新增放行格数——改放的格原本已放行，不计；退待审格数)。"""
    from ..utils.symbol_guard import RING, classify_symbol
    from .seed_admit_common import PatchUnavailable, _page_patch
    n_back = n_skip = 0
    for col in out:
        by_pos = {(r.slot, r.sub or ""): r for r in (col.chars or [])}
        for rec in col.chars or []:
            if not rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            if not rec.char or rec.char in RING_GUARD_KEEP:
                continue
            ds = {d for d in (rec.doubts or []) if isinstance(d, str)}
            if "occluded" in ds or "excluded" in ds or (rec.evidence or {}).get("occluded"):
                continue
            try:
                img = _page_patch(ctx, page, col.col, rec.slot, rec.sub)
            except PatchUnavailable:             # 守卫只处理圈格：读不到字块不停页、也不记 patch_missing（要字块的别的遍自会按 patch_missing 处理），只在页尾打一行日志
                n_skip += 1
                continue
            kind, feat = classify_symbol(img)
            if kind != RING:
                continue
            ref = (amap.get(rec.id) or (None,))[0] or coord.get(rec.id)
            if ref and (ref in RING_GUARD_KEEP and ref not in "○〇◯"):
                continue                       # 整理本此位是口囗日曰四：圈形像这些字，留给原放行判
            prev = rec.char
            if not ref or is_gap(ref) or ref in "○〇◯":
                via = "ref_empty" if not ref or is_gap(ref) else "ref_symbol"
            else:
                nxt = by_pos.get((rec.slot + 1, rec.sub or ""))
                nm = mmap.get(nxt.id) if nxt is not None else None
                nxt_chars = {c for c in (getattr(nxt, "char", None), getattr(nm, "char", None)) if c}
                via = "ref_shift" if ref in nxt_chars else None
            _demote(rec, "ring_guard")
            ev = dict(rec.evidence or {})
            ring = {"via": via or "hold", "prev": prev, "ref": ref,
                    **{k: round(float(v), 3) for k, v in feat.items()}}
            if via:
                ev["symbol_shape"] = {"sym": "○", "shape": "ring", "prev": prev}
                ev["ring_guard"] = ring
                rec.evidence = ev
                rec.admit, rec.channel, rec.provenance, rec.char = True, "symbol_shape", "match", "○"
                rec.doubts = []
            else:
                ev["ring_guard"] = ring
                ev["symbol"] = "○"
                rec.evidence = ev
                rec.admit, rec.channel, rec.provenance = False, None, ""
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["symbol"]))
                n_back += 1
    if n_skip and hasattr(ctx, "log"):
        ctx.log(f"seed_admit p{page}: 圈形守卫 {n_skip} 格读不到字块、没判")
    return 0, n_back


def _blank_ink_pass(p: "SeedAdmitParams", out: list, mmap: dict, coord: dict, conflict: frozenset, vmap) -> int:
    """`blank_ink_nonchar`：整理本空格位上有墨、库认不出的格判非字放行。→ 放行格数。只升不降。"""
    n = 0
    for col in out:
        recs = col.chars or []
        ref_n = agree = 0
        for rec in recs:
            ch = coord.get(rec.id)
            if not ch or is_gap(ch):
                continue
            ref_n += 1
            m = mmap.get(rec.id)
            top = (m.candidates[0][0] if m and m.candidates else None) or rec.char
            agree += int(bool(top) and vmap.semantic(top) == vmap.semantic(ch))
        if agree < p.blank_ink_col_min_agree or agree < p.blank_ink_col_min_frac * ref_n:
            continue
        for rec in recs:
            doubts = set(rec.doubts or [])
            if (rec.admit or rec.channel == "human" or rec.provenance == "human" or "excluded" in doubts
                    or "occluded" in doubts or doubts & _LANE_HARD):
                continue
            if coord.get(rec.id, None) != "" or rec.id in conflict:
                continue
            m = mmap.get(rec.id)
            if m is None:
                continue
            top = m.candidates[0] if m.candidates else None
            cov = float(top[1]) if top else 0.0
            if m.verdict == "same" or cov >= p.blank_ink_max_cov:
                continue
            ev = rec.evidence or {}
            rec.admit, rec.channel, rec.provenance, rec.char = True, "blank_ink", "blank_ink", None
            rec.evidence = {**ev, "lane": {"lane": "blank_ink", "nonchar": True, "ref_blank": True,
                                           "verdict": m.verdict, "lib": top[0] if top else None,
                                           "cov": round(cov, 4), "prev_doubts": sorted(doubts)},
                            "no_glyph_lib": True}
            rec.doubts = ["blank_ink"]
            n += 1
    return n


# ── 字框几何闸 `seg_box_check`（CV2，2026-11-27，朱楓林集 MBJ 报）────────────────────────────────
#: 判据（单位：格高 period、页参考列宽 ref_w；双行小注半格只查过高）。MBJ 01 册 13,676 框实测（实验记录
#: 2026-11-27-网站标注与字框检查.md）：命中 15 框，13 框本来就在待审单里，自动放行里 2 框看图都是真错
#: （3:4:7 碎格放行成「一」、25:2:6「其二」劈成三框）。
SEG_BOX_FRAME_H, SEG_BOX_FRAME_W = 0.12, 0.6     # frame_line：扁长一条——框线／界行残段


SEG_BOX_SPECK = 0.25                             # speck：高、宽都小于它——墨点


SEG_BOX_SPLIT_H, SEG_BOX_SPLIT_W = 0.62, 0.85    # split_pair：半截字（高 [0.12, 0.62)、宽 <0.85）……


SEG_BOX_SPLIT_NB, SEG_BOX_SPLIT_SUM = 0.9, 1.25  # ……邻框也不满一格（<0.9），两框合起来 <1.25 格——一字劈两框


SEG_BOX_TALL = 1.6                               # tall：一框高过 1.6 格——两字并一框或污渍


SEG_BOX_SLIVER = 0.35                            # sliver：Step3 格高 <0.35 格（同 row_segment_gate.sliver_ratio，L4 碎格）


#: 判据 → `evidence.seg_kind`（guji-manager review/reasons.SEG_KINDS 认的细分；不在表里的只记 `evidence.seg_box`）。
SEG_BOX_KIND = {"frame_line": "frame_residue", "tall": "merged", "split_pair": "clipped"}


SEG_BOX_CRITERIA = ("sliver", "frame_line", "speck", "split_pair", "tall")


def _g(x, k, d=None):
    return x.get(k, d) if isinstance(x, dict) else getattr(x, k, d)


def seg_box_defects(char_cols, period: float | None, ref_w: float | None,
                    cell_cols=None) -> dict[str, list[str]]:
    """字框几何不合理的格 → {格 id: [判据…]}。纯函数，产物（`char_index.columns`、`cells.columns`）或其 dict 都收。

    `char_cols` 逐列逐字框（`cell_type == "char"`）按格高 `period`、参考列宽 `ref_w` 判 frame_line／speck／split_pair／tall；
    `cell_cols`（Step3 `cells.columns`，可缺）补 sliver：格高 < `SEG_BOX_SLIVER`×本列 period 的正文格（职名列、小字格不查）。"""
    out: dict[str, list[str]] = {}
    if period and period > 0:
        rw = ref_w if ref_w and ref_w > 0 else None
        for c in char_cols or []:
            chars = [x for x in (_g(c, "chars") or []) if _g(x, "cell_type") == "char"]
            main = [x for x in chars if not _g(x, "sub")]
            for x in chars:
                h = float(_g(x, "height") or 0.0) / period
                w = (float(_g(x, "width") or 0.0) / rw) if rw else None
                why: list[str] = []
                if h > SEG_BOX_TALL:
                    why.append("tall")
                if not _g(x, "sub") and w is not None:
                    if h < SEG_BOX_FRAME_H and w >= SEG_BOX_FRAME_W:
                        why.append("frame_line")
                    elif h < SEG_BOX_SPECK and w < SEG_BOX_SPECK:
                        why.append("speck")
                    if SEG_BOX_FRAME_H <= h < SEG_BOX_SPLIT_H and w < SEG_BOX_SPLIT_W:
                        j = next((i for i, y in enumerate(main) if y is x), -1)
                        for k in (j - 1, j + 1):
                            if j < 0 or not 0 <= k < len(main):
                                continue
                            y = main[k]
                            bx, by = _g(x, "bbox_page"), _g(y, "bbox_page")
                            if not bx or not by or float(_g(y, "height") or 0.0) / period >= SEG_BOX_SPLIT_NB:
                                continue
                            if (max(bx[3], by[3]) - min(bx[1], by[1])) / period < SEG_BOX_SPLIT_SUM:
                                why.append("split_pair")
                                break
                if why:
                    out.setdefault(str(_g(x, "id")), []).extend(why)
    if cell_cols:
        ids = {(_g(c, "col"), _g(x, "slot")): str(_g(x, "id")) for c in (char_cols or [])
               for x in (_g(c, "chars") or []) if _g(x, "cell_type") == "char" and not _g(x, "sub")}
        for cc in cell_cols:
            per = _g(cc, "period") or 0
            if not _g(cc, "ok") or per <= 0 or "roster" in (_g(cc, "flags") or []):
                continue
            for cell in _g(cc, "cells") or []:
                if _g(cell, "sub"):
                    continue
                if (float(_g(cell, "y1")) - float(_g(cell, "y0"))) < SEG_BOX_SLIVER * per:
                    cid = ids.get((_g(cc, "col"), _g(cell, "slot")))
                    if cid and "sliver" not in out.get(cid, []):
                        out.setdefault(cid, []).append("sliver")
    return out


def seg_box_bad(ctx: RunContext, page: int, kinds=SEG_BOX_CRITERIA) -> dict[str, list[str]]:
    """字框几何不合理的格 {格 id: [判据…]}（只读 char_index、gate_manifest、cells，不看放行状态；4c `cell_state` 的证据）。"""
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return {}
    gate = cells = None
    for kind in ("gate_manifest", "cells"):
        try:
            v = ctx.product(kind, page)
        except Exception:                 # noqa: BLE001 —— 缺了照样判能判的
            v = None
        if kind == "gate_manifest":
            gate = v
        else:
            cells = v
    period, ref_w = _g(gate, "period"), _g(gate, "ref_w")
    if not period:
        pers = sorted(float(_g(cc, "period")) for cc in (_g(cells, "columns") or []) if _g(cc, "period"))
        period = pers[len(pers) // 2] if pers else None
    if not ref_w:
        ws = sorted(float(_g(x, "width") or 0) for c in _g(ci, "columns") or [] for x in _g(c, "chars") or []
                    if _g(x, "cell_type") == "char" and not _g(x, "sub"))
        ref_w = ws[len(ws) // 2] if ws else None
    on = set(kinds)
    bad = {k: w for k, why in seg_box_defects(_g(ci, "columns"), period, ref_w,
                                              _g(cells, "columns") if "sliver" in on else None).items()
           if (w := [x for x in why if x in on])}
    return bad


def _seg_box_pass(ctx: RunContext, page: int, out: list, kinds,
                  bad: dict[str, list[str]]) -> int:
    """字框几何闸（只降级，`SeedAdmitParams.seg_box_check`）。→ 降级格数。碎格、框线扁条、墨点、一字劈两框、过高框一律送审：
    doubt 码 `seg_defect`（待审原因归 seg_defect），`evidence.seg_box` 记判据、能对上 SEG_KINDS 的写 `evidence.seg_kind`。人裁不动。
    `bad`：4c `cell_state` 产物里存的判据（`seg_box_bad` 的结果）；必给，不再现算。"""
    if not bad:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why or rec.provenance == "human" or rec.channel == "human":
                continue
            ev = {**(rec.evidence or {}), "seg_box": list(why)}
            kind = next((SEG_BOX_KIND[w] for w in why if w in SEG_BOX_KIND), None)
            if kind:
                ev["seg_kind"] = kind
            rec.evidence = ev
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect"]))
            if rec.admit:
                _demote(rec, "seg_box_check")
                hits.append(f"{rec.id}「{rec.char}」{'/'.join(why)}")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 字框几何闸 {len(hits)} 格退回待审（doubt seg_defect）：{'；'.join(hits)}")
    return n



# ── 扁条闸（flat_bar，CV4 2026-12-21，字貫册3 单横错放；缺省开、不分书）──────────────────────────────
#: 放行字是单横类（一二三丁）、而它的字框形状像框线／界栏／书名线残段而不像这个字 → 退回待审。依据：字貫册2/3/4/10 AI 逐格判读
#: 419 格（坏 206／真字 201）加殿本 3 册、史記 2 册、全唐文／汉书／三国志各 1 册放行的 3,758 格一二三丁，判据全部是**相对本列同侧
#: 格的比值**（不用绝对像素、不用墨比——墨比各书差一倍，不通用）：
#:   thin       框高 <0.10×本侧格高中位数（真一的笔画厚度比 ≥0.11，殿本 99% 分位外也只有 1/914）；
#:   lane_end   本侧列端（首／末格）且框高 <0.15×中位数（列端扁条＝框顶／框底线）；
#:   narrow     框宽 <0.6×本侧格宽中位数（残段）；
#:   long_bar   宽高比 >9（通栏长线；真一最大约 8.5）。
#: 回放：字貫坏格拦 148/206，真字误拦 1/201；其余五本 3,758 格误拦 13（0.35%）。本侧不足 4 格的不判（中位数不稳）。
FLAT_BAR_CHARS = "一二三丁"
FLAT_BAR_THIN_H, FLAT_BAR_END_H, FLAT_BAR_NARROW_W, FLAT_BAR_LONG_AR, FLAT_BAR_MIN_LANE = 0.10, 0.15, 0.6, 9.0, 4
#: thick_bar（CV4 2026-12-22，001 无整理本字的 context 放行 233 格看图：22 格页下缘黑条／边线被放成「一」，全错；同书无整理本字的 group_flow／match_solo 又有 10 格同型，全错）：只判**没有整理本字（文字对位／坐标对位都没有）的放行**格（非人裁的任何通道）——这类格没有整理本背书。宽高比 >2.5 且墨比 ≥0.4：真「一」（字形／整理本通道放行的 3,333 格）
#: 宽高比中位数 4.6、墨比 95% 分位 0.40（≥0.4 仅 6%），黑条墨比中位数 0.52（18/21 ≥0.4）。有整理本字的格不判（整理本同意的「一」是真的）。
FLAT_BAR_THICK_AR, FLAT_BAR_THICK_INK = 2.5, 0.4
VBAR_CHARS, VBAR_AR = "十卜", 0.3      # 竖条残段：放行字是 十／卜 而字框宽高比 <0.3（十 正常约 1、卜 约 0.5；缺横画／点画只剩一竖）→ 退待审（CV4 12-24）


def flat_bar_defects(char_cols, ids, thick_ids=frozenset(), ref_ids=frozenset()) -> dict[str, list[str]]:
    """放行字是单横类的格 `ids`（格号集合）里，字框像框线残段的 → {格 id: [判据…]}。纯函数，`char_index.columns`（或其 dict）。
    `thick_ids`＝其中「文意通道放行且无整理本字」的格，另判 thick_bar（宽扁且墨浓的黑条）。
    `ref_ids`＝有整理本字（文字对位／坐标对位）的格：夹注半格（有 sub）且有整理本字的，**不判 lane_end**——夹注行首的小「一」
    （「一作…」）高度本来就低于 0.15×本侧中位数，列端判据对它没有判别力（CV4 12-24：全唐文 53 格夹注行首格逐个看图全是真「一」；
    001 框渣全是主列格）。其余判据（thin／narrow／long_bar／thick_bar）照判；主列照拦。"""
    out: dict[str, list[str]] = {}
    want = set(ids)
    if not want:
        return out
    for c in char_cols or []:
        lanes: dict[str, list] = {}
        for x in _g(c, "chars") or []:
            if _g(x, "cell_type") == "char" and _g(x, "bbox_page"):
                lanes.setdefault(_g(x, "sub") or "", []).append(x)
        for lane in lanes.values():
            if len(lane) < FLAT_BAR_MIN_LANE or not any(str(_g(x, "id")) in want for x in lane):
                continue
            lane = sorted(lane, key=lambda x: _g(x, "bbox_page")[1])
            hs = sorted(float(_g(x, "height") or 0.0) for x in lane)
            ws = sorted(float(_g(x, "width") or 0.0) for x in lane)
            mh, mw = hs[len(hs) // 2], ws[len(ws) // 2]
            if mh <= 0 or mw <= 0:
                continue
            for i, x in enumerate(lane):
                cid = str(_g(x, "id"))
                if cid not in want:
                    continue
                h, w = float(_g(x, "height") or 0.0), float(_g(x, "width") or 0.0)
                why: list[str] = []
                if h / mh < FLAT_BAR_THIN_H:
                    why.append("thin")
                elif (i == 0 or i == len(lane) - 1) and h / mh < FLAT_BAR_END_H and not (_g(x, "sub") and cid in ref_ids):
                    why.append("lane_end")
                if w / mw < FLAT_BAR_NARROW_W:
                    why.append("narrow")
                if h > 0 and w / h > FLAT_BAR_LONG_AR:
                    why.append("long_bar")
                if why:
                    out[cid] = why
    for c in char_cols or []:                    # thick_bar 只看自己的宽高比与墨比，不要本侧中位数：列里几乎全是夹注（本侧不足 4 格）也判（001:65:4:25）
        for x in _g(c, "chars") or []:
            cid = str(_g(x, "id"))
            if cid in thick_ids and cid in want and _g(x, "cell_type") == "char" and not _g(x, "sub"):
                h, w = float(_g(x, "height") or 0.0), float(_g(x, "width") or 0.0)
                if h > 0 and w / h > FLAT_BAR_THICK_AR and float(_g(x, "ink_ratio") or 0.0) >= FLAT_BAR_THICK_INK:
                    out[cid] = [*out.get(cid, []), "thick_bar"]
    return out


def vbar_defects(char_cols, ids) -> dict[str, list[str]]:
    """放行字是 十／卜 的格 `ids` 里，字框是竖条的（宽／高 <`VBAR_AR`）→ {格 id: ["vbar"]}。纯函数，`char_index.columns`（或其 dict）。
    十 的横画、卜 的点画不在框里，框内只剩一竖：多半是别的字的一笔、版框线或墨渣（CV4 12-24，全上古文／全唐文／三国志／汉书回放，
    另 31 格逐格看图：23 格是别字的一笔或框线，6 格字对但框只包住竖画，2 格拿不准）。只看自己的宽高比，不用本侧中位数。"""
    out: dict[str, list[str]] = {}
    want = set(ids)
    if not want:
        return out
    for c in char_cols or []:
        for x in _g(c, "chars") or []:
            cid = str(_g(x, "id"))
            if cid in want and _g(x, "cell_type") == "char":
                h, w = float(_g(x, "height") or 0.0), float(_g(x, "width") or 0.0)
                if h > 0 and w / h < VBAR_AR:
                    out[cid] = ["vbar"]
    return out


def _flat_bar_pass(ctx: RunContext, page: int, out: list, chars: str = FLAT_BAR_CHARS) -> int:
    """扁条闸（只降级，`SeedAdmitParams.flat_bar_veto`，缺省开）。→ 降级格数。已放行、非人裁、放行字在 `chars`（一二三丁）里、
    字框形状像框线残段（`flat_bar_defects`）的格退回待审：doubt `seg_defect`＋`flat_bar`（待审原因归 seg_defect，细分 frame_residue），
    `evidence.flat_bar` 记判据。没放行的格不碰。读不到 char_index 就当没有、不挡收尾。"""
    cand = {rec.id for col in out for rec in (col.chars or [])
            if rec.admit and rec.char and rec.char in chars and rec.provenance != "human" and rec.channel != "human"}
    vcand = {rec.id for col in out for rec in (col.chars or [])
             if rec.admit and rec.char and rec.char in VBAR_CHARS and rec.provenance != "human" and rec.channel != "human"}
    if not cand and not vcand:
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    thick = {rec.id for col in out for rec in (col.chars or []) if rec.id in cand and rec.channel}     # 非人裁的任何通道（cand 已排除人裁）：无整理本字的放行都没有对位背书
    have: set[str] = set()                # 有整理本字（文字对位／坐标对位）的格：thick_bar 不判、夹注半格不判 lane_end
    if cand:
        try:
            ar = ctx.product("align_ref", page)
            have = {str(_g(x, "id")) for k in ("chars", "coord") for x in (_g(ar, k) or [])}
        except Exception:                 # noqa: BLE001 — 读不到对位就不判 thick_bar，lane_end 照拦
            thick = set()
        else:
            thick -= have
    bad = flat_bar_defects(_g(ci, "columns"), cand, thick, have) if cand else {}
    bad.update(vbar_defects(_g(ci, "columns"), vcand))
    if not bad:
        return 0
    cand = cand | vcand
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why or rec.id not in cand:
                continue
            rec.evidence = {**(rec.evidence or {}), "flat_bar": list(why), "seg_kind": "frame_residue"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "flat_bar"]))
            _demote(rec, "flat_bar")
            hits.append(f"{rec.id}「{rec.char}」{'/'.join(why)}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 扁条闸 {len(hits)} 格退回待审（doubt seg_defect／flat_bar）：{'；'.join(hits)}")
    return n


#: 孤立「一」放行（`lone_yi_juan`，CV4 2026-12-25，CV0 转 SGW：全上古文 001 目录页印刷「一」153 格被判 seg_defect／clipped 送审）。
#: 印刷「一」是又长又扁的框，长宽比天生 <0.35，目录页又没有整理本，所以撞「碎片格」规则（frag）；放不出去的真原因是形近护栏
#: （一与丨二三在形近表，库里 cov≈1.000 照样 never_match／conflict）。框形、框距、像素留白都分不开「真一」和「别字的一笔」（土／士／豪的横画、二的上下横），
#: 分得开的是上下文：真「一」后面紧跟「卷」（一卷），而别字的一笔后面跟着字的另一半。
#: 001 回放：目录页「一＋下接卷」未放行 101 格，逐格对原图 101 格全是整字「一」；39 格切坏碎片（别字一笔、竖线、并框、夹注半截）0 格下接卷。
LONE_YI_NEXT = "卷"
LONE_YI_COV = 0.99
LONE_YI_MIN_AR, LONE_YI_MAX_INK = 2.5, 0.4
LONE_YI_PREV_REL, LONE_YI_PREV_ASPECT = 0.6, 0.35       # 上一格不得是碎片：边长 ≥0.6×本列中位数、窄边/宽边 ≥0.35（同 frag）
LONE_YI_SOFT = ("库 unsure", "上下文 margin 不足", "护栏:conflict", "护栏:never_match")     # 只许这几类疑问（别的疑问不放）


def lone_yi_juan_ids(out, char_cols) -> dict[str, dict]:
    """未放行、机器读「一」的正文整格，字框是孤立扁条（`flat_bar_defects` 不判、宽高比 ≥2.5、墨比 <0.4、没有标记）、库 cov ≥0.99、
    疑问只有库 unsure／上下文 margin 不足／形近护栏、本列下一格读「卷」、上一格（若有）是正常字框（不是扁条也不是碎片）→ {格 id: 证据}。
    纯函数：`out`＝`PageAdmit.columns`，`char_cols`＝`char_index.columns`（或其 dict）。"""
    geo: dict[str, dict] = {}
    for c in char_cols or []:
        for x in _g(c, "chars") or []:
            w, h = float(_g(x, "width") or 0.0), float(_g(x, "height") or 0.0)
            if w > 0 and h > 0:
                geo[str(_g(x, "id"))] = {"w": w, "h": h, "ink": float(_g(x, "ink_ratio") or 0.0), "type": _g(x, "cell_type"),
                                         "flags": list(_g(x, "flags") or [])}
    res: dict[str, dict] = {}
    for col in out or []:
        lane = [r for r in (col.chars or []) if not r.sub and (r.id or "")[-1:] not in ("a", "b")]
        sizes = sorted((geo[r.id]["w"] * geo[r.id]["h"]) ** .5 for r in lane if r.id in geo and geo[r.id]["type"] == "char")
        med = sizes[len(sizes) // 2] if len(sizes) >= 3 else None
        for k, r in enumerate(lane):
            if r.admit or r.char != "一" or r.provenance == "human" or r.channel == "human" or k + 1 >= len(lane):
                continue
            nx = lane[k + 1]
            g = geo.get(r.id)
            if nx.char != LONE_YI_NEXT or not g or g["type"] != "char" or g["flags"]:
                continue
            if g["w"] / g["h"] < LONE_YI_MIN_AR or g["ink"] >= LONE_YI_MAX_INK:
                continue
            ds = [d for d in (r.doubts or []) if isinstance(d, str)]
            if any(not d.startswith(LONE_YI_SOFT) for d in ds):
                continue
            cov = (r.evidence or {}).get("cov")
            if cov is None or float(cov) < LONE_YI_COV:
                continue
            if k > 0:
                pg = geo.get(lane[k - 1].id)
                if not pg or pg["type"] != "char" or pg["w"] / pg["h"] >= LONE_YI_MIN_AR:
                    continue
                if min(pg["w"], pg["h"]) / max(pg["w"], pg["h"]) < LONE_YI_PREV_ASPECT:
                    continue
                if med is not None and (pg["w"] * pg["h"]) ** .5 < LONE_YI_PREV_REL * med:
                    continue
            res[r.id] = {"next": nx.char, "ar": round(g["w"] / g["h"], 2), "ink": round(g["ink"], 3), "cov": round(float(cov), 4)}
    if not res:
        return res
    bad = flat_bar_defects(char_cols, set(res))
    return {i: v for i, v in res.items() if i not in bad}


def _lone_yi_juan_pass(ctx: RunContext, page: int, out: list) -> int:
    """孤立「一」放行（升，`SeedAdmitParams.lone_yi_juan`，缺省开）。→ 放行格数。只碰未放行、非人裁的格（`lone_yi_juan_ids` 的条件）；
    放行后照常过后面的降级闸（扁条／过小框／细长竖条／一框吞两字等）。通道 `lone_yi`，`evidence.lone_yi` 记 {next, ar, ink, cov}。
    读不到 char_index 就当没有。"""
    if not any(r.char == "一" and not r.admit for col in out for r in (col.chars or [])):
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    hits = lone_yi_juan_ids(out, _g(ci, "columns"))
    if not hits:
        return 0
    n = 0
    for col in out:
        for rec in col.chars or []:
            ev = hits.get(rec.id)
            if ev is None:
                continue
            rec.evidence = {**(rec.evidence or {}), "lone_yi": {**ev, "prev_doubts": list(rec.doubts or [])}}
            rec.admit, rec.channel, rec.provenance, rec.doubts = True, "lone_yi", "lone_yi", ["lane_lone_yi"]
            n += 1
    ctx.log(f"seed_admit p{page}: 孤立「一」放行 {n} 格（下接「{LONE_YI_NEXT}」）：{'、'.join(sorted(hits))}")
    return n


def _view_columns(ctx: RunContext, page: int, ci) -> list:
    """收尾用的列视图：选了备选切法的列（`ctx.alt_cols`，按 (列, alt_id) 取）读 `alt_columns` 里对应那份，其余列读主切 `columns`。
    备选格号与主切重复，只读主切会把主切的旗／框高算到备选格上。收尾若跑在 `AltView` 下（备选那遍），`char_index` 已经把备选列换进
    `columns`、`alt_columns` 清空，这时原样读 `columns`（找不到备选份就不换，不丢列）。"""
    alt = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    cols = list(_g(ci, "columns") or [])
    if not alt:
        return cols
    ids = getattr(alt, "ids", None) or {}
    pick = {_g(c, "col"): c for c in (_g(ci, "alt_columns") or []) if _g(c, "col") in alt
            and (_g(c, "alt_id") or "a1") == (ids.get(_g(c, "col")) or "a1")}
    return [pick.get(_g(c, "col"), c) for c in cols]


#: 细长竖条留框旗（cell_shrink 打，v0.12.24 起不再记空；`cell_traits` 只给待审提示分、放行闸原来不读）。
SCRATCH_FLAG = "scratch_suspect"


def _scratch_pin_exempt(rec) -> bool:
    """用户裁定的人裁钉才豁免：通道／来源是 human 且 `evidence.pin_level == "human"`（AI 钉＝level=ai、级别未知的库 human 都不算，CV0 12-24 定）。"""
    if rec.channel != "human" and rec.provenance != "human":
        return False
    return (rec.evidence or {}).get("pin_level") == "human"


def _scratch_suspect_pass(ctx: RunContext, page: int, out: list) -> int:
    """细长竖条旗闸（只降级，恒开、不分书，CV4 2026-12-24，CV0 定）：cell_shrink 给格打了 `scratch_suspect`（整格／夹注半格里只剩
    细长竖条，可能是字的半边或界栏残段，不记空、留框）的**已放行格**一律退回待审——放行成字（十、卜、丨…）或放行成非字（空／○）都退，
    只有用户裁定的人裁钉（`evidence.pin_level == "human"`）不动。doubt `seg_defect`＋`scratch_suspect`（待审原因归 seg_defect，不新增原因码），
    `evidence.scratch_suspect` 记 True。没放行的格不碰。读不到 char_index 就当没有、不挡收尾（旗在 char_index 各列 chars 的 flags 里；选了备选切法的列读 alt_columns 同位置）。→ 降级格数。"""
    cand = {rec.id for col in out for rec in (col.chars or []) if rec.admit and not _scratch_pin_exempt(rec)}
    if not cand:
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    flagged = {str(_g(c, "id")) for col in _view_columns(ctx, page, ci) for c in (_g(col, "chars") or [])
               if SCRATCH_FLAG in (_g(c, "flags") or [])}
    hit_ids = cand & flagged
    if not hit_ids:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            if rec.id not in hit_ids:
                continue
            rec.evidence = {**(rec.evidence or {}), "scratch_suspect": True, "seg_kind": "frame_residue"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", SCRATCH_FLAG]))
            _demote(rec, SCRATCH_FLAG)
            hits.append(f"{rec.id}「{rec.char if rec.char is not None else '非字'}」")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 竖条旗闸 {len(hits)} 格退回待审（doubt seg_defect／scratch_suspect）：{'；'.join(hits)}")
    return n


#: 一框吞两字闸（CV4 2026-12-24，合框扫 A1 档）：框高 ≥ 本列（去首末格）中位的 1.5 倍、cell_type=char、整理本字空的已放行格不放行（竖向版的「并格」）。
TALL_BOX_RATIO, TALL_BOX_MIN_CELLS = 1.5, 5
#: 局部闸：还要比前侧或后侧 `TALL_BOX_NEAR` 格（不含自己，哪一侧都行）的框高中位数高 ≥`TALL_BOX_LOCAL` 倍——整串大字（全上古文 001 卷题页「鮑照集十卷」那种大字题）
#: 本列中位数被下面的小字拉低，单看列中位会误中，但它不比邻格高。回放：脉经 2／5 的 A1 放行格 17 格局部比 ≥1.15（全拦），全上古文 001 误中 7 格里 5 格 ≤1.10（不再拦）。
TALL_BOX_NEAR, TALL_BOX_LOCAL = 3, 1.12


def tall_box_defects(columns, ids, has_ref) -> dict[str, dict]:
    """列（`char_index` 的列视图）里框高 ≥ `TALL_BOX_RATIO`×本列去首末格的中位且 ≥`TALL_BOX_LOCAL`×前侧或后侧 `TALL_BOX_NEAR` 格的中位、cell_type=char、整理本字空（`has_ref(id)` 假）、在 `ids` 里的格
    → {id: {"ratio", "med", "h"}}。列里有框的格不足 `TALL_BOX_MIN_CELLS` 个不判（中位没意义）。与合框扫 stageA 同口径（该扫描 A1 档精确率约 7 成、放行格约 9 成是吞两字）。"""
    import statistics
    out: dict[str, dict] = {}
    for col in columns or []:
        ch = [c for c in (_g(col, "chars") or []) if _g(c, "bbox_page")]
        if len(ch) < TALL_BOX_MIN_CELLS:
            continue
        hs = [float(_g(c, "bbox_page")[3]) - float(_g(c, "bbox_page")[1]) for c in ch]
        inner = hs[1:-1] if len(hs) > 4 else hs
        med = statistics.median(inner)
        if med <= 0:
            continue
        for k, (c, h) in enumerate(zip(ch, hs)):
            cid = str(_g(c, "id"))
            if cid in ids and _g(c, "cell_type") == "char" and h / med >= TALL_BOX_RATIO and not has_ref(cid):
                sides = [hs[max(0, k - TALL_BOX_NEAR):k], hs[k + 1:k + 1 + TALL_BOX_NEAR]]
                loc = max((h / statistics.median(sd) for sd in sides if sd), default=0.0)     # 任一侧邻格明显矮就算（连着几个高框时中间的也拦得住）
                if loc >= TALL_BOX_LOCAL:
                    out[cid] = {"ratio": round(h / med, 2), "local": round(loc, 2), "med": round(med, 1), "h": round(h, 1)}
    return out


def _tall_box_pass(ctx: RunContext, page: int, out: list) -> int:
    """一框吞两字闸（只降级，恒开、不分书，CV4 2026-12-24，CV0 经「写定字数据驱动报告」线程令）：已放行、框高 ≥ 本列中位 1.5 倍、cell_type=char、
    整理本字空的格退回待审（doubt `seg_defect`＋`tall_box`，不新增原因码；`evidence.tall_box` 记比值）。用户裁定的人裁钉（`evidence.pin_level == "human"`）不动。
    整理本字读不到（align_ref 缺）就不判；备选切法的列按备选列的框高与备选对位（`alt_draft.coord`）判。→ 降级格数。"""
    cand = {rec.id for col in out for rec in (col.chars or []) if rec.admit and not _scratch_pin_exempt(rec)}
    if not cand:
        return 0
    try:
        ci = ctx.product("char_index", page)
        ar = ctx.product("align_ref", page)
    except Exception:                     # noqa: BLE001
        return 0
    alt = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    ref = {str(_g(x, "id")) for x in (_g(ar, "chars") or []) if _g(x, "align_char")}
    ref |= {str(_g(x, "id")) for x in (_g(ar, "coord") or []) if _g(x, "ref_char")}
    alt_ref = {str(_g(x, "id")) for x in (_g(_g(ar, "alt_draft") or {}, "coord") or []) if _g(x, "ref_char")} if alt else set()
    cols = _view_columns(ctx, page, ci)
    main_cols = [c for c in cols if _g(c, "col") not in alt]
    alt_cols = [c for c in cols if _g(c, "col") in alt]
    bad = tall_box_defects(main_cols, cand, lambda i: i in ref)
    bad.update(tall_box_defects(alt_cols, cand, lambda i: i in alt_ref or i in ref))
    if not bad:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why:
                continue
            rec.evidence = {**(rec.evidence or {}), "tall_box": why, "seg_kind": "merged"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "tall_box"]))
            _demote(rec, "tall_box")
            hits.append(f"{rec.id}「{rec.char if rec.char is not None else '非字'}」×{why['ratio']}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 合框闸 {len(hits)} 格退回待审（doubt seg_defect／tall_box）：{'；'.join(hits)}")
    return n


#: 过小框闸（CV4 2026-12-24，CV2 过小格盘点转来；`seg_box_check` 的 sliver／frame_line／speck 三条改成**本列相对**口径后缺省开）：
#: 单位不用页 period，用**本车道（主列／夹注 a／b 各算）框高中位数** u（车道不足 `SMALL_BOX_MIN_CELLS` 格不判）——题名列整列挤小的页
#: （史記 01:40:4 學士事 列，框高都只有页 period 的 0.55）不再被整列判碎。判据（主列格，宽按本页主列框宽中位数 rw）：
#:   frame_line  h < 0.12u 且 w ≥ 0.6rw（扁长一条：框线／界行残段）；speck  h < 0.25u 且 w < 0.25rw（墨点）；sliver  h < 0.35u（碎框）。
#: 豁免：放行字是 一二三 且整理本字（文字对位／坐标对位）也是它——真「一」框本来就扁，整理本背书的 1000 多格看图全是真字（cell_shrink 注释里
#: 「一」被 frame_line 误当框线的老问题）；没有整理本字的 一二三 不豁免（页边框线碎框放成「一」的错放全在这一类，CV2 看图约 9 成真错）。
#: pair（CV2 12-24 加；split_pair 并入它）：同车道（主列／夹注 a／b 各算）相邻槽号两格各 ≤ 0.85u、合占高 ≤ 1.3u＝一个字劈成两格
#: （康熙 04:91:3「爲」夹注半格劈开）。三道保险（史記 01:42:6:34、01:42:7:30 的「三」「等」两个字挤在一起、分两格是对的）：
#:   ① 本车道矮格（≤ 0.85u）占 ≥ 20%＝格高本来就不匀（序文页、一二三成串），整道不判；
#:   ② 一横的字（宽高比 ≥ 2 且 ≥ 本车道中位 1.5 倍）不进对；
#:   ③ 两格放行字都与整理本字同字（且是两个不同的字）＝整理本背书是两个字，不判；一二三＋整理本同字的格同上豁免。
SMALL_BOX_MIN_CELLS = 4
SMALL_BOX_PAIR_EACH, SMALL_BOX_PAIR_SPAN, SMALL_BOX_PAIR_UNEVEN, SMALL_BOX_FLAT_ASPECT, SMALL_BOX_FLAT_REL = 0.85, 1.3, 0.2, 2.0, 1.5
SMALL_BOX_FRAME_H, SMALL_BOX_FRAME_W, SMALL_BOX_SPECK, SMALL_BOX_SLIVER = 0.12, 0.6, 0.25, 0.35
SMALL_BOX_FLAT_CHARS = "一二三"
_SMALL_BOX_SKIP = frozenset("○〇◯□囗　")


def small_box_defects(columns, ids, ref_of, char_of) -> dict[str, dict]:
    """列视图里在 `ids` 内、cell_type=char 的主列格 → {id: {"kind", "h", "w"}}（判据见上）。`ref_of(id)` 取整理本字（无则 None），
    `char_of(id)` 取放行字。放行字不是汉字（空／○／符号）的不判；一二三 且整理本字同字的不判。纯函数。"""
    import statistics
    boxes = [_g(c, "bbox_page") for col in columns or [] for c in (_g(col, "chars") or [])
             if _g(c, "cell_type") == "char" and not _g(c, "sub") and _g(c, "bbox_page")]
    ws = sorted(float(b[2]) - float(b[0]) for b in boxes)
    rw = ws[len(ws) // 2] if ws else 0.0
    out: dict[str, dict] = {}
    if rw <= 0:
        return out
    for col in columns or []:
        main = [c for c in (_g(col, "chars") or []) if _g(c, "cell_type") == "char" and not _g(c, "sub") and _g(c, "bbox_page")]
        if len(main) < SMALL_BOX_MIN_CELLS:
            continue
        hs = [float(_g(c, "bbox_page")[3]) - float(_g(c, "bbox_page")[1]) for c in main]
        u = statistics.median(hs)
        if u <= 0:
            continue
        for c, h in zip(main, hs):
            cid = str(_g(c, "id"))
            ch = char_of(cid) if cid in ids else None
            if not ch or ch in _SMALL_BOX_SKIP or ord(ch[0]) < 0x3400:
                continue
            b = _g(c, "bbox_page")
            hu, wr = h / u, (float(b[2]) - float(b[0])) / rw
            kind = ("frame_line" if hu < SMALL_BOX_FRAME_H and wr >= SMALL_BOX_FRAME_W else
                    "speck" if hu < SMALL_BOX_SPECK and wr < SMALL_BOX_SPECK else
                    "sliver" if hu < SMALL_BOX_SLIVER else None)
            if kind is None or (ch in SMALL_BOX_FLAT_CHARS and ref_of(cid) == ch):
                continue
            out[cid] = {"kind": kind, "h": round(hu, 3), "w": round(wr, 3)}
    for cid, why in _small_box_pairs(columns, ids, ref_of, char_of).items():
        out.setdefault(cid, why)
    return out


def _small_box_pairs(columns, ids, ref_of, char_of) -> dict[str, dict]:
    """相邻两格合起来是一字（pair，判据与三道保险见上）→ {放行格 id: {"kind": "pair", "h", "w"}}。纯函数。"""
    import statistics
    out: dict[str, dict] = {}
    for col in columns or []:
        lanes: dict[str, list] = {}
        for c in _g(col, "chars") or []:
            if _g(c, "cell_type") == "char" and _g(c, "bbox_page") and (_g(c, "slot") or 0) > 0:
                lanes.setdefault(_g(c, "sub") or "", []).append(c)
        for lane in lanes.values():
            if len(lane) < SMALL_BOX_MIN_CELLS:
                continue
            lane.sort(key=lambda c: _g(c, "slot"))
            bx = [_g(c, "bbox_page") for c in lane]
            hs = [float(b[3]) - float(b[1]) for b in bx]
            ws = [float(b[2]) - float(b[0]) for b in bx]
            u = statistics.median(hs)
            if u <= 0 or sum(1 for h in hs if h <= SMALL_BOX_PAIR_EACH * u) >= SMALL_BOX_PAIR_UNEVEN * len(lane):
                continue
            asp = [w / h if h > 0 else 0.0 for w, h in zip(ws, hs)]
            ma = statistics.median(asp)
            flat = [a >= SMALL_BOX_FLAT_ASPECT and a >= SMALL_BOX_FLAT_REL * ma for a in asp]

            def exempt(i):
                cid = str(_g(lane[i], "id"))
                ch = char_of(cid) if cid in ids else None
                return bool(ch) and ch in SMALL_BOX_FLAT_CHARS and ref_of(cid) == ch

            for i in range(len(lane) - 1):
                a, b = lane[i], lane[i + 1]
                if _g(b, "slot") != _g(a, "slot") + 1 or flat[i] or flat[i + 1]:
                    continue
                if hs[i] > SMALL_BOX_PAIR_EACH * u or hs[i + 1] > SMALL_BOX_PAIR_EACH * u:
                    continue
                span = max(float(bx[i][3]), float(bx[i + 1][3])) - min(float(bx[i][1]), float(bx[i + 1][1]))
                if span > SMALL_BOX_PAIR_SPAN * u or exempt(i) or exempt(i + 1):
                    continue
                ia, ib = str(_g(a, "id")), str(_g(b, "id"))
                ca = char_of(ia) if ia in ids else None
                cb = char_of(ib) if ib in ids else None
                if ca and cb and ca != cb and ref_of(ia) == ca and ref_of(ib) == cb:
                    continue                      # 整理本背书的是两个不同的字：分两格是对的（三／等）
                for cid, k in ((ia, i), (ib, i + 1)):
                    if cid in ids:
                        out.setdefault(cid, {"kind": "pair", "h": round(hs[k] / u, 3), "span": round(span / u, 3)})
    return out


def _small_box_pass(ctx: RunContext, page: int, out: list) -> int:
    """过小框闸（只降级，恒开、不分书，CV4 2026-12-24，CV2 盘点转来）：已放行、框在本列相对口径下过小（frame_line／speck／sliver，见 `small_box_defects`）、
    且不是「一二三＋整理本字同字」的格退回待审：doubt `seg_defect`＋`small_box`（待审原因仍归 seg_defect，不新增原因码），`evidence.small_box` 记判据与比值、
    `evidence.seg_kind=frame_residue`。用户裁定的人裁钉（`evidence.pin_level == "human"`）不动。读不到 char_index 当没有；备选切法的列按备选对位判。→ 降级格数。"""
    cand = {rec.id: rec.char for col in out for rec in (col.chars or []) if rec.admit and rec.char and not _scratch_pin_exempt(rec)
            and rec.channel != "lone_yi"}      # lone_yi（孤立「一」下接「卷」）自带上下文证据，印刷「一」天生扁薄，不按过小框判
    if not cand:
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    try:
        ar = ctx.product("align_ref", page)
    except Exception:                     # noqa: BLE001
        ar = None
    alt = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    ref = {str(_g(x, "id")): _g(x, "align_char") for x in (_g(ar, "chars") or []) if _g(x, "align_char")}
    ref.update({str(_g(x, "id")): _g(x, "ref_char") for x in (_g(ar, "coord") or []) if _g(x, "ref_char")})
    alt_ref = {str(_g(x, "id")): _g(x, "ref_char") for x in (_g(_g(ar, "alt_draft") or {}, "coord") or []) if _g(x, "ref_char")} if alt else {}
    cols = _view_columns(ctx, page, ci)
    main_cols = [c for c in cols if _g(c, "col") not in alt]
    alt_cols = [c for c in cols if _g(c, "col") in alt]
    bad = small_box_defects(main_cols, cand, ref.get, cand.get)
    bad.update(small_box_defects(alt_cols, cand, lambda i: alt_ref.get(i) or ref.get(i), cand.get))
    if not bad:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why:
                continue
            rec.evidence = {**(rec.evidence or {}), "small_box": why, "seg_kind": "frame_residue"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "small_box"]))
            _demote(rec, "small_box")
            hits.append(f"{rec.id}「{rec.char}」{why['kind']}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 过小框闸 {len(hits)} 格退回待审（doubt seg_defect／small_box）：{'；'.join(hits)}")
    return n


#: 整段等长补配错位闸（`replace_run`，CV4 2026-12-25，CV0 令：纳兰词 172:6 回退）：对位里一整段 replace（等长空档按位置一一对应，册级补丁 align_gap_patch
#: 或 replace_max_len 放大后出现）默认「一格一字」。这段里有框被切碎（过小）／并格（过高），或有格的 3a 读字很有把握（cov≥0.95）却等于**邻格**的整理本字，
#: 就说明格与字不是一一对的，整段位置错开一两格——靠整理本位置放行的格（p_ref／context／ref_lib／ref_ctx）退回待审。
#: 不动：match_ref（机器自己读出同字）、人裁钉、夹注半格、run 外的格。
REPLACE_RUN_MIN = 3
REPLACE_RUN_CHANNELS = frozenset({"p_ref", "context", "ref_lib", "ref_ctx"})
REPLACE_RUN_SMALL, REPLACE_RUN_TALL, REPLACE_RUN_SHIFT_COV, REPLACE_RUN_SHIFT_SPAN = 0.5, 1.6, 0.95, 3


def replace_run_defects(columns, ar_chars, top1) -> dict[str, dict]:
    """主列（无 sub）里连续 replace 段（≥`REPLACE_RUN_MIN` 格、slot 连续）是否「格字不一一对」→ {格 id: {"why", "run": [ids]}}（段内**所有**格，由调用方挑放行格降）。
    `columns`：列视图（bbox_page）；`ar_chars`：align_ref.chars；`top1(id)`→(字, cov) 或 None（3a 首选）。纯函数。"""
    import statistics
    ops = {str(_g(x, "id")): (_g(x, "align_op"), _g(x, "align_char")) for x in ar_chars or []}
    out: dict[str, dict] = {}
    for col in columns or []:
        main = [c for c in (_g(col, "chars") or []) if not _g(c, "sub") and (_g(c, "slot") or 0) > 0 and _g(c, "bbox_page")]
        main.sort(key=lambda c: _g(c, "slot"))
        if len(main) < SMALL_BOX_MIN_CELLS:
            continue
        hs = [float(_g(c, "bbox_page")[3]) - float(_g(c, "bbox_page")[1]) for c in main]
        u = statistics.median(hs)
        if u <= 0:
            continue
        i = 0
        while i < len(main):
            cid = str(_g(main[i], "id"))
            if ops.get(cid, (None,))[0] != "replace":
                i += 1
                continue
            j = i
            while (j + 1 < len(main) and ops.get(str(_g(main[j + 1], "id")), (None,))[0] == "replace"
                   and _g(main[j + 1], "slot") == _g(main[j], "slot") + 1):
                j += 1
            run = list(range(i, j + 1))
            i = j + 1
            if len(run) < REPLACE_RUN_MIN:
                continue
            ids = [str(_g(main[k], "id")) for k in run]
            why = None
            for k in run:
                r = hs[k] / u
                if (r < REPLACE_RUN_SMALL and (ops[str(_g(main[k], "id"))][1] or "") in SMALL_BOX_FLAT_CHARS + "".join(_SMALL_BOX_SKIP)):
                    continue                      # 整理本字本来就是扁的（一二三）或非字（○□）：框扁是对的
                if r < REPLACE_RUN_SMALL or r > REPLACE_RUN_TALL:
                    why = {"kind": "geom", "cell": str(_g(main[k], "id")), "h": round(r, 2)}
                    break
            if why is None:
                refs = {k: ops[str(_g(main[k], "id"))][1] for k in run}
                for k in run:
                    t = top1(str(_g(main[k], "id")))
                    if not t or not t[0] or (t[1] or 0) < REPLACE_RUN_SHIFT_COV or t[0] == refs[k]:
                        continue
                    for k2 in run:
                        if k2 != k and abs(k2 - k) <= REPLACE_RUN_SHIFT_SPAN and refs[k2] == t[0]:
                            why = {"kind": "shift", "cell": str(_g(main[k], "id")), "char": t[0], "ref_at": str(_g(main[k2], "id"))}
                            break
                    if why:
                        break
            if why:
                for cid in ids:
                    out[cid] = {**why, "run": ids}
    return out


def _replace_run_pass(ctx: RunContext, page: int, out: list) -> int:
    """整段等长补配错位闸（只降级，恒开、不分书，CV4 2026-12-25，CV0 令，判据见 `replace_run_defects`）：段里靠整理本位置放行的格（`REPLACE_RUN_CHANNELS`，
    人裁钉／夹注半格除外）退回待审：doubt `seg_defect`＋`replace_run`（待审原因仍归 seg_defect，不新增原因码），`evidence.replace_run` 记判据与段。→ 降级格数。"""
    cand = {rec.id for col in out for rec in (col.chars or []) if rec.admit and rec.channel in REPLACE_RUN_CHANNELS
            and not _scratch_pin_exempt(rec) and not (rec.sub if hasattr(rec, "sub") else None)}
    if not cand:
        return 0
    try:
        ar = ctx.product("align_ref", page)
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    chars = _g(ar, "chars") or []
    if not any(_g(x, "align_op") == "replace" for x in chars):
        return 0
    try:
        gm = ctx.product("glyph_match", page)
    except Exception:                     # noqa: BLE001
        gm = None
    tops: dict[str, tuple] = {}
    for col in _g(gm, "columns") or []:
        for x in _g(col, "chars") or []:
            cs = _g(x, "candidates") or []
            if cs:
                tops[str(_g(x, "id"))] = (cs[0][0], cs[0][1])
    bad = replace_run_defects(_view_columns(ctx, page, ci), chars, tops.get)
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            why = bad.get(rec.id)
            if not why or rec.id not in cand:
                continue
            rec.evidence = {**(rec.evidence or {}), "replace_run": why}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "replace_run"]))
            _demote(rec, "replace_run")
            hits.append(f"{rec.id}「{rec.char}」{why['kind']}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 整段补配错位闸 {len(hits)} 格退回待审（doubt seg_defect／replace_run）：{'；'.join(hits)}")
    return n


#: 无整理本字的「一二三」闸（`noref_bar`，CV4 2026-12-25，CV0 定）：整理本没有这一位（match_solo／group_flow／context／seal／coord_fallback／iron 放行）时，
#: 放行字是 一二三 的格不放（单横类字形里只剩几道横，框切坏、残笔、空白、框线都长这样，没有第二证据分不开）。两路盲看抽样（Sonnet 5.5＋Opus，9 本）：
#: 「一」100 格里两路都读整字的 58、两路都读非整字的 25（残笔 9／空白或线 10／多字 5／看不清 1）、分歧 16；「二三」99 格里确认错 10（残笔 6／空白或线 2／看不清 1／数错横画 1）、分歧 14。
NOREF_BAR_CHARS = "一二三"


def _noref_bar_pass(ctx: RunContext, page: int, out: list) -> int:
    """无整理本字的「一二三」闸（只降级，恒开、不分书，CV4 2026-12-25，CV0 定）：已放行、放行字是 一／二／三、align_ref 这一位没有整理本字
    （chars 与 coord、备选对位都没有同字的；整理本字与放行字不同的也算没背书）的格退回待审：doubt `seg_defect`＋`no_ref_bar`（待审原因仍归 seg_defect，不新增原因码），
    `evidence.no_ref_bar` 记放行字。豁免：`lone_yi` 通道（孤立「一」下接「卷」，自带上下文证据）、用户裁定的人裁钉（`pin_level == "human"`）。
    整理本这一位是同字的格不判（整理本同意的「一」是真字）。读不到 align_ref 当没有整理本——不在这里放行任何一格，只可能多退。→ 降级格数。"""
    cand = [rec for col in out for rec in (col.chars or [])
            if rec.admit and rec.char and rec.char in NOREF_BAR_CHARS and rec.channel != "lone_yi" and not _scratch_pin_exempt(rec)]
    if not cand:
        return 0
    try:
        ar = ctx.product("align_ref", page)
    except Exception:                     # noqa: BLE001
        ar = None
    ref: dict[str, set] = {}
    for x in _g(ar, "chars") or []:
        if _g(x, "align_char"):
            ref.setdefault(str(_g(x, "id")), set()).add(_g(x, "align_char"))
    for x in list(_g(ar, "coord") or []) + list(_g(_g(ar, "alt_draft") or {}, "coord") or []):
        if _g(x, "ref_char"):
            ref.setdefault(str(_g(x, "id")), set()).add(_g(x, "ref_char"))
    hits: list[str] = []
    for rec in cand:
        if rec.char in ref.get(rec.id, ()):       # 整理本这一位同字（逐字对位或页钉坐标）：真字，不判
            continue
        rec.evidence = {**(rec.evidence or {}), "no_ref_bar": {"char": rec.char, "channel": rec.channel}, "seg_kind": "bar_unbacked"}
        rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "no_ref_bar"]))
        _demote(rec, "noref_bar")
        hits.append(f"{rec.id}「{rec.char}」{rec.channel}")
        rec.admit, rec.channel, rec.provenance = False, None, ""
    if hits:
        ctx.log(f"seed_admit p{page}: 无整理本字一二三闸 {len(hits)} 格退回待审（doubt seg_defect／no_ref_bar）：{'；'.join(hits)}")
    return len(hits)


def near_agree_pass(ctx: RunContext, page: int, out: list, p: SeedAdmitParams) -> int:
    """3b 近字组量形结论冲突闸（只降级，`SeedAdmitParams.near_agree_veto`，缺省开）。→ 降级格数。已放行、非人裁的格，放行字 c 在 3b `glyph_near`
    某近字组（`near_agree_groups`，缺省 ts＝土士）的候选里（`sims`），而该组**量形解法**（`near_agree_solvers`，缺省 bars＝上下横长比，
    只认 `agree`）的结论是另一个字 X（语义不同，异体不算）→ 退回待审：doubt `near_agree_conflict`（待审原因落 near_form_guard），
    `evidence.near_agree={group, char, solver, score, method}`。成因：库首位在近字组里只差零点零几（饱和后是噪声）、再叠上参校字，两路「互证」放了，
    3b 的量形结论却没人理（001:166:1:7 图是士、放成土）。不认 `ids`（结构码）解法：全册 13 个包里它与放行字冲突 400 余格，抽看的 ts／ss 都是 3b 错
    （土／十 放对）；ss_bars 对 十 也常说士。只认主切法列（3b 只算主切法）；读不到 3b 当没有；人裁不动。只收紧，不增加放行。"""
    cand = {rec.id: rec for col in out for rec in (col.chars or [])
            if rec.admit and rec.char and not _pinned_char(rec) and rec.channel}
    if not cand:
        return 0
    pn = _opt(ctx, "glyph_near", page)
    if pn is None:
        return 0
    alt = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    skip = {rec.id for col in out if col.col in alt for rec in (col.chars or [])}
    from ..clustering.variants import VariantMap
    sem = VariantMap.load(p.variants or None).semantic
    groups, solvers = set(p.near_agree_groups), set(p.near_agree_solvers)
    n = 0
    hits: list[str] = []
    for cn in getattr(pn, "columns", None) or []:
        for nr in cn.chars or []:
            rec = cand.get(nr.id)
            if rec is None or rec.id in skip or not rec.admit or nr.group not in groups:
                continue
            for mo in nr.methods or []:
                ev = mo.evidence or {}
                if "error" in ev or rec.char not in (mo.sims or {}):          # 放行字不在这个组的候选里：不是同组另一个字
                    continue
                hit = next((s for s in (ev.get("solvers") or []) if len(s) >= 4 and s[3] == "agree" and s[0] in solvers and s[1]
                            and s[1] != rec.char and sem(s[1]) != sem(rec.char)), None)
                if hit is None:
                    continue
                _demote(rec, "near_agree")
                rec.evidence = {**(rec.evidence or {}), "near_agree": {"group": nr.group, "char": hit[1], "solver": hit[0], "score": hit[2], "method": mo.method}}
                rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["near_agree_conflict"]))
                hits.append(f"{rec.id}「{rec.char}」≠3b {nr.group}.{hit[0]}:{hit[1]}")
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
                break
    if hits:
        ctx.log(f"seed_admit p{page}: 3b 近字组量形冲突闸 {len(hits)} 格退回待审（doubt near_agree_conflict）：{'；'.join(hits)}")
    return n


def _hold_rec(f) -> dict:
    """拦截格记进 evidence.foreign_ink 的字典；列端带框档（`end_hold`）另带 end_rows，细分写 frame_residue。"""
    d = {"nb": f.nb, "out": f.out, "hl_rows": f.hl_rows}
    if getattr(f, "end_hold", False):
        d["end_rows"] = getattr(f, "end_rows", None)
        d["end_hold"] = True
    if getattr(f, "wide_hold", False):
        d["wide_hold"] = True
    return d


def foreign_holds(ctx: RunContext, page: int) -> dict[str, dict]:
    """出口闸字框外来墨**高置信档**（cv `CutGateParams.foreign_hold_nb`，`row_segment_gate_manifest.columns[].cells_foreign[].hold`）
    → {格号: {nb, out, hl_rows}}。没有出口闸产物、旧产物没有 `cells_foreign`、书层把档关了（`foreign_hold_nb: 0`）都是空。"""
    if not ctx.has_product("row_segment_gate_manifest", page):
        return {}
    try:
        man = ctx.product("row_segment_gate_manifest", page)
    except Exception:  # noqa: BLE001 — 读不出当没有，不挡收尾
        return {}
    # 备选遍（AltView）里换成备选切法的列：hold 是主切法格上量的，格号虽同、框不同，不能压到备选格上
    alt_cols = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    out = {f.char_id: _hold_rec(f)
           for col in getattr(man, "columns", None) or [] if getattr(col, "col", None) not in alt_cols
           for f in getattr(col, "cells_foreign", None) or []
           if getattr(f, "hold", False) and f.char_id}
    for ac in _alt_quality_cols(ctx, page, man, alt_cols):      # 备选列：按备选框量的拦截（cut_gate.quality_hold_alt）
        for f in ac.cells_foreign:
            if getattr(f, "hold", False) and f.char_id:
                out[f.char_id] = _hold_rec(f)
    return out


#: 准入选列（主切法一遍、备选一遍逐列比待审数）时置 True：备选那遍先不按备选框压 hold，免得备选列因被拦的格多出待审而不被选中、
#: 回落到错位的主切法框（后汉书 25:62:7，12-09）。选定后对选中的备选列另补一遍（`alt_hold_pass`）。
ALT_HOLD_DEFER: "ContextVar[bool]" = ContextVar("alt_hold_defer", default=False)


def alt_hold_pass(ctx: RunContext, page: int, res, amap: dict, detail: bool) -> int:
    """选定备选列后（`amap`＝{列: alt_id}）按出口闸 `alt_quality` 把这些列上被拦的格降回待审；→ 降级格数。人裁不动。"""
    if not amap or not ctx.has_product("row_segment_gate_manifest", page):
        return 0
    try:
        man = ctx.product("row_segment_gate_manifest", page)
    except Exception:  # noqa: BLE001
        return 0
    from ..products.alt_id import alt_id_of, want_alt_id
    recs = [r for r in (getattr(man, "alt_quality", None) or []) if r.col in amap and alt_id_of(r) == want_alt_id(amap, r.col)]
    holds = {f.char_id: _hold_rec(f)
             for r in recs for f in r.cells_foreign if getattr(f, "hold", False) and f.char_id}
    if not holds:
        return 0
    heads = ("foreign", "trunc", "merge", "split")
    qh = {q.char_id: max(heads, key=lambda h: float(getattr(q, h, 0.0) or 0.0))
          for r in recs for q in r.cells_quality if getattr(q, "hold", False) and q.char_id} if detail else None
    return _foreign_hold_pass(ctx, page, res.columns, holds, qh)


#: 备选列无对位字格的非 ref 通道（CV4 2026-12-22，脉经备选列 20 格看图：明确错 4、存疑 4、对 12；其余通道本就靠对位字或字形背书）。
ALT_NOREF_CHANNELS = frozenset({"iron", "match_solo", "coord_fallback", "group_flow", "context"})


def table_hold_pass(ctx: RunContext, page: int, res) -> int:
    """表格页格（列号 ≥100000，`core.table_cols`）一律不自动放行：表格格没有整理本行可对（`align_ref` 不对位它们），
    不看整理本的通道（iron／match_solo／group_flow／context…）在表格里没有「读序连续」这个前提，宁可送审。
    已放行、非人裁的退回待审（`evidence.table_hold`＝放行时的通道，不加疑问码；待审原因由 `char_decide_reasons` 按
    无整理本页（`ref_by_design`）落）。人裁不动。→ 降级格数。正文列没有这个列号，逐字节不变。"""
    n = 0
    for col in res.columns:
        if not is_table_col(col.col):
            continue
        for rec in col.chars or []:
            if not rec.admit or rec.provenance == "human" or rec.channel == "human":
                continue
            _demote(rec, "table_hold")
            rec.evidence = {**(rec.evidence or {}), "table_hold": rec.channel}
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if n:
        ctx.log(f"seed_admit p{page}: 表格格不放行，{n} 格退回待审（evidence.table_hold）")
    return n


def alt_noref_pass(ctx: RunContext, page: int, res, ref, channels=ALT_NOREF_CHANNELS) -> int:
    """备选列无对位字闸（`SeedAdmitParams.alt_noref_hold`，缺省开）。→ 降级格数。选定的备选列（`res.alt_cols`）里已放行、非人裁、
    走 `channels`（不看整理本的通道：iron／match_solo／coord_fallback／group_flow／context）放的格，若备选那份对位（`ref`＝备选视图的
    align_ref）在这一格没有对位字（文字对位与坐标对位都没有），退回待审：doubt `seg_defect`，`evidence.alt_noref`＝放行时的通道，
    `evidence.seg_kind`＝`alt_noref`。依据：备选劈字后 difflib 局部错位，邻格没对位，只剩这些不看整理本的通道在放
    （脉经 4:40:3:5a 土＝吐的半个、4:40:3:6 卜＝下、5:46:3:1a 一、6:39:4:4 會＝两字并格）。
    本页没有参照（`ref_kind` 为 none／没有对位记录）不判；人裁不动。"""
    amap = set(_alt_col_ids(res))
    if not amap or ref is None or getattr(ref, "ref_kind", "") == "none":
        return 0
    have = {r.id for r in (getattr(ref, "chars", None) or []) if getattr(r, "align_char", None)}
    have |= {r.id for r in (getattr(ref, "coord", None) or []) if getattr(r, "ref_char", None)}
    if not have:
        return 0
    n = 0
    hits: list[str] = []
    for col in res.columns:
        if col.col not in amap:
            continue
        for rec in col.chars or []:
            if (not rec.admit or rec.id in have or rec.channel not in channels
                    or rec.provenance == "human" or rec.channel == "human" or "excluded" in (rec.evidence or {})):
                continue
            _demote(rec, "alt_noref")
            rec.evidence = {**(rec.evidence or {}), "alt_noref": rec.channel, "seg_kind": "alt_noref"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect"]))
            hits.append(f"{rec.id}「{rec.char}」{rec.channel}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 备选列无对位字闸 {len(hits)} 格退回待审（doubt seg_defect／alt_noref）：{'；'.join(hits)}")
    return n


def _alt_col_ids(res):
    from ..products.alt_id import alt_cols_map
    return alt_cols_map(getattr(res, "alt_cols", None)).keys()


def _alt_quality_cols(ctx: RunContext, page: int, man, alt_cols) -> list:
    """这一遍改用备选切法的列（`alt_cols`，AltView 钉的）在出口闸 `alt_quality` 里按 (列, alt_id) 对上的记录；没开 `quality_hold_alt` 就是空。"""
    recs = getattr(man, "alt_quality", None) or []
    if not recs or not alt_cols or ALT_HOLD_DEFER.get():
        return []
    from ..products.alt_id import alt_id_of, want_alt_id
    aid = ctx.alt_id(page) if hasattr(ctx, "alt_id") else None
    return [r for r in recs if r.col in alt_cols and alt_id_of(r) == want_alt_id(aid, r.col)]


def quality_hold_heads(ctx: RunContext, page: int) -> dict[str, str]:
    """出口闸字框质量分拦截（`cells_quality[].hold`）→ {格号: 最高分的头（foreign/trunc/merge/split）}。
    `cut_quality_detail` 开时 `_foreign_hold_pass` 用它把待审细分写成 `cut_quality:<头>`。没有产物／备选列同 `foreign_holds`。"""
    if not ctx.has_product("row_segment_gate_manifest", page):
        return {}
    try:
        man = ctx.product("row_segment_gate_manifest", page)
    except Exception:  # noqa: BLE001
        return {}
    alt_cols = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    heads = ("foreign", "trunc", "merge", "split")
    out: dict[str, str] = {}
    for col in getattr(man, "columns", None) or []:
        if getattr(col, "col", None) in alt_cols:
            continue
        for q in getattr(col, "cells_quality", None) or []:
            if getattr(q, "hold", False) and q.char_id:
                out[q.char_id] = max(heads, key=lambda h: float(getattr(q, h, 0.0) or 0.0))
    for ac in _alt_quality_cols(ctx, page, man, alt_cols):
        for q in ac.cells_quality:
            if getattr(q, "hold", False) and q.char_id:
                out[q.char_id] = max(heads, key=lambda h: float(getattr(q, h, 0.0) or 0.0))
    return out


def _foreign_hold_pass(ctx: RunContext, page: int, out: list, holds: dict[str, dict],
                       q_heads: dict[str, str] | None = None, keep: frozenset = frozenset()) -> int:
    """字框外来墨高置信闸（只降级；CV0 2026-11-30，Sheldon 定「高置信时拦下」）。→ 降级格数。
    出口闸标了 `hold` 的格（字框里带进上下邻字一大截）送审：doubt 码 `seg_defect`（待审原因归 seg_defect），
    `evidence.seg_kind`＝bleed（`q_heads` 给了且该格是质量分拦截的，写 `cut_quality:<头>`，CV4 12-08 SGW 要按原因统计），`evidence.foreign_ink` 记分。人裁不动。开关在 cut_gate（`foreign_hold_nb`，书层写 0 关）。"""
    if not holds:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            f = holds.get(rec.id)
            if f is None or rec.provenance == "human" or rec.channel == "human":
                continue
            if rec.id in keep and rec.admit:   # `hold_keep_ref_agree`：机器＝参校且库首位高分，不降（记 evidence，不加 doubt）；keep 是前面算的，中途已被别的闸降掉的格照旧走下面（留 seg_defect 记号）
                rec.evidence = {**(rec.evidence or {}), "foreign_ink": f, "hold_kept": "foreign_hold"}
                continue
            kind = (f"cut_quality:{q_heads[rec.id]}" if q_heads and rec.id in q_heads
                    else "frame_residue" if f.get("end_hold") else "merged" if f.get("wide_hold") else "bleed")
            rec.evidence = {**(rec.evidence or {}), "foreign_ink": f, "seg_kind": kind}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect"]))
            if rec.admit:
                _demote(rec, "foreign_hold")
                hits.append(f"{rec.id}「{rec.char}」" + (f"列端框线 {f['end_rows']} 行" if f.get("end_hold") else "宽扁并格" if f.get("wide_hold") else f"nb {f['nb']:.2f}"))
                rec.admit, rec.channel, rec.provenance = False, None, ""
                n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 字框外来墨高置信 {len(hits)} 格退回待审（doubt seg_defect）：{'；'.join(hits)}")
    return n

#: 墨点格与同列（横向有重叠的）非墨点字框纵向相距不到这么多×本页字宽中位数，就当切坏的半字（朱楓林集 53:5:8「夫」上一竖贴着下半，-10px；
#: 孤立墨点 ≥44px，两个相邻墨点 25:9:8/9 互不算）
SPECK_HALF_GAP = 0.2


def _speck_halves(char_cols) -> set[str]:
    """`ink_speck` 格里贴着同列别的字的（`SPECK_HALF_GAP`）：切坏的半字。→ 格 id 集合。"""
    ws = sorted(float(_g(x, "width") or 0) for c in char_cols for x in (_g(c, "chars") or [])
                if _g(x, "cell_type") == "char" and not _g(x, "sub"))
    if not ws:
        return set()
    lim = SPECK_HALF_GAP * ws[len(ws) // 2]
    out: set[str] = set()
    for c in char_cols:
        xs = [x for x in (_g(c, "chars") or []) if _g(x, "cell_type") == "char" and not _g(x, "sub") and _g(x, "bbox_page")]
        for x in xs:
            if "ink_speck" not in (_g(x, "flags") or []):
                continue
            b = _g(x, "bbox_page")
            for y in xs:
                if y is x or "ink_speck" in (_g(y, "flags") or []):
                    continue
                yb = _g(y, "bbox_page")
                if min(b[2], yb[2]) - max(b[0], yb[0]) > 0 and max(yb[1] - b[3], b[1] - yb[3]) < lim:
                    out.add(str(_g(x, "id")))
                    break
    return out


# ── 格级墨迹记号 `ink_marks`（CV2，2026-11-28，朱楓林集 MBJ 报）────────────────────────────────────
def ink_mark_facts(ctx: RunContext, page: int) -> tuple[dict[str, set[str]], set[str]] | None:
    """格旗 → ({格 id: 旗集}, 贴着同列别字的墨点格集合 `speck_half`)；读不到 `char_index` 返回 None。不看放行状态；4c `cell_state` 的证据。"""
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return None
    flags = {str(_g(x, "id")): set(_g(x, "flags") or []) for c in (_g(ci, "columns") or []) for x in (_g(c, "chars") or [])}
    return flags, _speck_halves(_g(ci, "columns") or [])


def _ink_mark_pass(ctx: RunContext, page: int, out: list, amap: dict,
                   facts: tuple[dict[str, set[str]], set[str]] | None) -> int:
    """`SeedAdmitParams.ink_marks`：读 Step4 格旗 `ink_seal`／`ink_speck`（`cell_shrink.ink_marks`）。→ 放行格数净增（可负）。

    「对位无字」＝逐字对位（`amap`，align_ref）里这格没有参校本字。印（旗 `ink_seal` 或已判 `occluded`）：对位无字 → 非字放行
    （通道 seal，同 `_review_lanes_pass` coord_blank 那支的写法）；有字 → 送审 occluded。墨点（旗 `ink_speck`）：对位无字 → 非字放行
    （通道 blank_ink，同 `_blank_ink_pass`）；有字 → 送审 seg_defect。人裁、排除名单上的格不动。
    `facts`：4c `cell_state` 产物里存的格旗（`ink_mark_facts` 的结果）；必给（None＝本页没有格旗），不再现算。"""
    if facts is None:
        return 0
    flags, half = facts
    n = 0
    for col in out:
        for rec in col.chars or []:
            fl = flags.get(rec.id, set())
            doubts = set(rec.doubts or [])
            if rec.provenance == "human" or rec.channel == "human" or "excluded" in doubts:
                continue
            seal = "ink_seal" in fl or "occluded" in doubts
            speck = "ink_speck" in fl and not seal
            if not (seal or speck):
                continue
            ref = (amap.get(rec.id) or (None,))[0]
            ev = rec.evidence or {}
            if speck and rec.id in half:
                ev = {**ev, "speck_half": True}       # 贴着同列别的字：多是切坏的半字，不判非字
            if not ref and not (speck and rec.id in half):
                if rec.admit and rec.char is None and rec.channel in ("seal", "blank_ink"):
                    continue
                was = rec.admit
                lane, via = ("seal", "ink_seal") if seal else ("blank_ink", "ink_speck")
                rec.admit, rec.channel, rec.provenance, rec.char = True, lane, lane, None
                rec.evidence = {**ev, "lane": {"lane": lane, "via": via, "nonchar": True, "ref_blank": True,
                                               "prev_doubts": sorted(doubts)}, "no_glyph_lib": True}
                rec.doubts = ["lane_seal" if seal else "blank_ink"]
                n += 0 if was else 1
                continue
            if seal:
                if "occluded" in doubts and not rec.admit:
                    continue
                if rec.admit:
                    _demote(rec, "ink_marks")
                    n -= 1
                rec.admit, rec.channel, rec.provenance, rec.char = False, None, "", ref
                rec.evidence = {**ev, "occluded": ev.get("occluded") or {"via": "ink_seal"}}
                rec.doubts = sorted(doubts | {"occluded"})
            else:
                rec.evidence = {**ev, "seg_box": sorted(set(ev.get("seg_box") or []) | {"ink_speck"})}
                rec.doubts = list(dict.fromkeys([*(rec.doubts or []), "seg_defect"]))
                if rec.admit:
                    _demote(rec, "ink_marks")
                    rec.admit, rec.channel, rec.provenance = False, None, ""
                    n -= 1
    if n:
        ctx.log(f"seed_admit p{page}: 墨迹记号 放行净增 {n} 格")
    return n


# 证据计分（CV0 12-23）：alt_hold_pass 在本模块里直接调本遍，包上后外来墨这一步记在 foreign_hold 名下（不并进 alt_hold），
# 二期放开 alt_hold 不会连外来墨一起放（CV4 12-23 复核提醒）。
from . import admit_score as _score  # noqa: E402

_foreign_hold_pass = _score.traced("foreign_hold", _foreign_hold_pass)
