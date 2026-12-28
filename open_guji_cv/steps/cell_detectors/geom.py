# -*- coding: utf-8 -*-
"""纯几何／字框探测器（4c `cell_state`）：零 `r.admit`／`seed_admit`／`admit_score` 依赖。

只读 `char_index`、`cells`、`gate_manifest`、`row_segment_gate_manifest`（以及可选 `align_ref`／`glyph_match` 的纯非放行字段）。
"""
from __future__ import annotations

import statistics
from contextvars import ContextVar

from ...core.step import RunContext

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
    roster_cols = {_g(cc, "col") for cc in (cell_cols or []) if "roster" in (_g(cc, "flags") or [])}
    if period and period > 0:
        rw = ref_w if ref_w and ref_w > 0 else None
        for c in char_cols or []:
            if _g(c, "col") in roster_cols:
                continue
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
    bad = {k: w for k, why in seg_box_defects(_g(ci, "columns"), period, ref_w, _g(cells, "columns")).items()
           if (w := [x for x in why if x in on])}
    return bad


# ── 扁条闸（flat_bar，CV4 2026-12-21，字貫册3 单横错放；缺省开、不分书）──────────────────────────────
FLAT_BAR_CHARS = "一二三丁"
FLAT_BAR_THIN_H, FLAT_BAR_END_H, FLAT_BAR_NARROW_W, FLAT_BAR_LONG_AR, FLAT_BAR_MIN_LANE = 0.10, 0.15, 0.6, 9.0, 4
FLAT_BAR_THICK_AR, FLAT_BAR_THICK_INK = 2.5, 0.4
VBAR_CHARS, VBAR_AR = "十卜", 0.3      # 竖条残段：放行字是 十／卜 而字框宽高比 <0.3（十 正常约 1、卜 约 0.5；缺横画／点画只剩一竖）→ 退待审（CV4 12-24）


#: 正常扁字／单画字豁免（U8，QTW 061–120 13/20 假警：一/二/九/其三/其五）：
#: 宽高比落在 (1.6, 3.0] 且框高 ≥ 0.7 × 本列/本侧中位数 → 不是框线残段、也不是半截并格。
NORMAL_FLAT_CHARS = frozenset("一二三九")
NORMAL_FLAT_AR_LO, NORMAL_FLAT_AR_HI = 1.6, 3.0
NORMAL_FLAT_MIN_H_REL = 0.7
ORDINAL_PREV_CHARS = frozenset("其第卷")
ORDINAL_NUM_CHARS = frozenset("一二三四五六七八九十")
ORDINAL_MIN_H_REL = 0.5
ORDINAL_MAX_AR = 4.0


def is_normal_flat_glyph(w: float, h: float, mh: float | None, *,
                         ar_lo: float = NORMAL_FLAT_AR_LO,
                         ar_hi: float = NORMAL_FLAT_AR_HI,
                         min_h_rel: float = NORMAL_FLAT_MIN_H_REL) -> bool:
    """字框几何是否符合正常扁字／单画字（如 一/二/三/九）：宽高比 ∈ (1.6, 3.0] 且框高 ≥ 0.7×中位数。"""
    if w <= 0 or h <= 0 or not mh or mh <= 0:
        return False
    ar = w / h
    return (ar_lo < ar <= ar_hi) and (h / mh >= min_h_rel)


def is_ordinal_char(prev_char: str | None, cur_char: str | None) -> bool:
    """是否序数上下文（如 其三／其五／第X／卷X）。"""
    return bool(prev_char and cur_char and prev_char in ORDINAL_PREV_CHARS and cur_char in ORDINAL_NUM_CHARS)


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
    lane_mh: dict[str, float] = {}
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
                lane_mh[cid] = mh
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
                if is_normal_flat_glyph(w, h, lane_mh.get(cid)):
                    continue
                if h > 0 and w / h > FLAT_BAR_THICK_AR and float(_g(x, "ink_ratio") or 0.0) >= FLAT_BAR_THICK_INK:
                    out[cid] = [*out.get(cid, []), "thick_bar"]
    return out


def vbar_defects(char_cols, ids) -> dict[str, list[str]]:
    """放行字是 十／卜 的格 `ids` 里，字框是竖条的（宽／高 <`VBAR_AR`）→ {格 id: ["vbar"]}。纯函数，`char_index.columns`（或其 dict）。"""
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

#: 一框吞两字闸（CV4 2026-12-24，合框扫 A1 档）：框高 ≥ 本列（去首末格）中位的 1.5 倍、cell_type=char、整理本字空的已放行格不放行（竖向版的「并格」）。
TALL_BOX_RATIO, TALL_BOX_MIN_CELLS = 1.5, 5
#: 局部闸：还要比前侧或后侧 `TALL_BOX_NEAR` 格（不含自己，哪一侧都行）的框高中位数高 ≥`TALL_BOX_LOCAL` 倍。
TALL_BOX_NEAR, TALL_BOX_LOCAL = 3, 1.12


def tall_box_defects(columns, ids, has_ref) -> dict[str, dict]:
    """列（`char_index` 的列视图）里框高 ≥ `TALL_BOX_RATIO`×本列去首末格的中位且 ≥`TALL_BOX_LOCAL`×前侧或后侧 `TALL_BOX_NEAR` 格的中位、cell_type=char、整理本字空（`has_ref(id)` 假）、在 `ids` 里的格
    → {id: {"ratio", "local", "med", "h"}}。列里有框的格不足 `TALL_BOX_MIN_CELLS` 个不判（中位没意义）。"""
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


#: 过小框闸（CV4 2026-12-24，CV2 过小格盘点转来；本列相对口径）
SMALL_BOX_MIN_CELLS = 4
SMALL_BOX_PAIR_EACH, SMALL_BOX_PAIR_SPAN, SMALL_BOX_PAIR_UNEVEN, SMALL_BOX_FLAT_ASPECT, SMALL_BOX_FLAT_REL = 0.85, 1.3, 0.2, 2.0, 1.5
SMALL_BOX_FRAME_H, SMALL_BOX_FRAME_W, SMALL_BOX_SPECK, SMALL_BOX_SLIVER = 0.12, 0.6, 0.25, 0.35
SMALL_BOX_FLAT_CHARS = "一二三九"
_SMALL_BOX_SKIP = frozenset("○〇◯□囗　")


def small_box_defects(columns, ids, ref_of, char_of, all_char_of=None) -> dict[str, dict]:
    """列视图里在 `ids` 内、cell_type=char 的主列格 → {id: {"kind", "h", "w"}}（判据见上）。`ref_of(id)` 取整理本字（无则 None），
    `char_of(id)` 取放行字。放行字不是汉字（空／○／符号）的不判；一二三九 且整理本字同字的不判。纯函数。"""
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
    for cid, why in _small_box_pairs(columns, ids, ref_of, char_of, all_char_of=all_char_of).items():
        out.setdefault(cid, why)
    return out


def _small_box_pairs(columns, ids, ref_of, char_of, all_char_of=None) -> dict[str, dict]:
    """相邻两格合起来是一字（pair）→ {放行格 id: {"kind": "pair", "h", "span"}}。纯函数。"""
    ctx_char = all_char_of if all_char_of is not None else char_of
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
                if not ch:
                    return False
                if ch in SMALL_BOX_FLAT_CHARS and ref_of(cid) == ch:
                    return True
                # U8a: 正常扁字（一/二/三/九）宽高比 (1.6, 3.0] 且框高 ≥ 0.7×中位数
                if ch in NORMAL_FLAT_CHARS and is_normal_flat_glyph(ws[i], hs[i], u):
                    return True
                # U8b: 序数上下文（其三／其五／第X／卷X）且几何正常
                if i > 0 and _g(lane[i], "slot") == _g(lane[i - 1], "slot") + 1:
                    prev_ch = ctx_char(str(_g(lane[i - 1], "id")))
                    if (is_ordinal_char(prev_ch, ch)
                            and hs[i] >= ORDINAL_MIN_H_REL * u
                            and (asp[i] <= ORDINAL_MAX_AR)):
                        return True
                return False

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


#: 纯 `cell_quality_low` 拦截在 `geom_flags` 里允许被强证据豁免的最高相对框高（`h / 列内去首末格中位数`）。
QUALITY_HOLD_MAX_H_RATIO = 1.2


def _is_quality_only_hold(f) -> bool:
    """`CellForeign.hold` 是否仅来自 `cell_quality_low`（无外来墨／框线／列旗／列端／并格拦截）。"""
    if getattr(f, "end_hold", False) or getattr(f, "wide_hold", False):
        return False
    hits = set(getattr(f, "hits", None) or ())
    return hits == {"cell_quality_low"}


def _column_height_ratios(columns) -> dict[str, float]:
    """列视图里每格相对本列（去首末格）框高中位数的比例 `h / med`；列不足 `TALL_BOX_MIN_CELLS` 格时不输出。"""
    out: dict[str, float] = {}
    for col in columns or []:
        ch = [c for c in (_g(col, "chars") or []) if _g(c, "bbox_page")]
        if len(ch) < TALL_BOX_MIN_CELLS:
            continue
        hs = [float(_g(c, "bbox_page")[3]) - float(_g(c, "bbox_page")[1]) for c in ch]
        inner = hs[1:-1] if len(hs) > 4 else hs
        med = statistics.median(inner)
        if med <= 0:
            continue
        for c, h in zip(ch, hs):
            out[str(_g(c, "id"))] = h / med
    return out


# ── 出口闸字框外来墨高置信档／质量分拦截 ────────────────────────────────────────────────────────
def _hold_rec(f) -> dict:
    """拦截格记进 evidence.foreign_ink 的字典；列端带框档（`end_hold`）另带 end_rows，细分写 frame_residue；
    仅由 `cell_quality_low` 促成的拦截另记 `quality_only: True`。"""
    d = {"nb": f.nb, "out": f.out, "hl_rows": f.hl_rows}
    if getattr(f, "end_hold", False):
        d["end_rows"] = getattr(f, "end_rows", None)
        d["end_hold"] = True
    if getattr(f, "wide_hold", False):
        d["wide_hold"] = True
    if _is_quality_only_hold(f):
        d["quality_only"] = True
    return d


#: 准入选列（主切法一遍、备选一遍逐列比待审数）时置 True：备选那遍先不按备选框压 hold，免得备选列因被拦的格多出待审而不被选中。
ALT_HOLD_DEFER: "ContextVar[bool]" = ContextVar("alt_hold_defer", default=False)


def _alt_quality_cols(ctx: RunContext, page: int, man, alt_cols) -> list:
    """这一遍改用备选切法的列（`alt_cols`，AltView 钉的）在出口闸 `alt_quality` 里按 (列, alt_id) 对上的记录；没开 `quality_hold_alt` 就是空。"""
    recs = getattr(man, "alt_quality", None) or []
    if not recs or not alt_cols or ALT_HOLD_DEFER.get():
        return []
    from ...products.alt_id import alt_id_of, want_alt_id
    aid = ctx.alt_id(page) if hasattr(ctx, "alt_id") else None
    return [r for r in recs if r.col in alt_cols and alt_id_of(r) == want_alt_id(aid, r.col)]


def foreign_holds(ctx: RunContext, page: int) -> dict[str, dict]:
    """出口闸字框外来墨**高置信档**（cv `CutGateParams.foreign_hold_nb`，`row_segment_gate_manifest.columns[].cells_foreign[].hold`）
    → {格号: {nb, out, hl_rows[, quality_only]}}。没有出口闸产物、旧产物没有 `cells_foreign`、书层把档关了（`foreign_hold_nb: 0`）都是空。"""
    has = getattr(ctx, "has_product", None)
    if has is None or not has("row_segment_gate_manifest", page):
        return {}
    try:
        man = ctx.product("row_segment_gate_manifest", page)
    except Exception:  # noqa: BLE001 — 读不出当没有，不挡收尾
        return {}
    alt_cols = ctx.alt_cols(page) if hasattr(ctx, "alt_cols") else frozenset()
    out = {f.char_id: _hold_rec(f)
           for col in getattr(man, "columns", None) or [] if getattr(col, "col", None) not in alt_cols
           for f in getattr(col, "cells_foreign", None) or []
           if getattr(f, "hold", False) and f.char_id}
    for ac in _alt_quality_cols(ctx, page, man, alt_cols):
        for f in ac.cells_foreign:
            if getattr(f, "hold", False) and f.char_id:
                out[f.char_id] = _hold_rec(f)
    return out


def quality_hold_heads(ctx: RunContext, page: int) -> dict[str, str]:
    """出口闸字框质量分拦截（`cells_quality[].hold`）→ {格号: 最高分的头（foreign/trunc/merge/split）}。
    `cut_quality_detail` 开时 `_foreign_hold_pass` 用它把待审细分写成 `cut_quality:<头>`。没有产物／备选列同 `foreign_holds`。"""
    has = getattr(ctx, "has_product", None)
    if has is None or not has("row_segment_gate_manifest", page):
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


def page_geom_flags(ctx: RunContext, page: int, match=None, ref=None) -> dict[str, list[str]]:
    """无条件探测本页纯物理／几何旗标（绝不读 `r.admit`）→ {格 id: [旗标…]}。

    包含：`flat_bar`、`vbar`、`scratch_suspect`、`tall_box`、`small_box`、`foreign_hold`、
    以及纯 `cell_quality_low` 拦截细分旗 `quality_hold_only`、`quality_hold_normal_h`。"""
    flags: dict[str, set[str]] = {}

    def _add(cid: str, name: str) -> None:
        flags.setdefault(str(cid), set()).add(name)

    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        ci = None

    h_ratios: dict[str, float] = {}
    if ci is not None:
        cols = _view_columns(ctx, page, ci)
        h_ratios = _column_height_ratios(cols)
        all_ids = {str(_g(x, "id")) for col in cols for x in (_g(col, "chars") or [])
                   if _g(x, "cell_type") == "char"}
        for col in cols:
            for x in (_g(col, "chars") or []):
                if SCRATCH_FLAG in (_g(x, "flags") or []):
                    _add(str(_g(x, "id")), SCRATCH_FLAG)

        ref_map: dict[str, str] = {}
        if ref is not None:
            for x in (_g(ref, "chars") or []):
                ch = _g(x, "align_char")
                if ch:
                    ref_map[str(_g(x, "id"))] = ch
            for x in (_g(ref, "coord") or []):
                ch = _g(x, "ref_char")
                if ch:
                    ref_map[str(_g(x, "id"))] = ch
        ref_ids = set(ref_map)

        char_map: dict[str, str] = {}
        if match is not None:
            for cc in (_g(match, "columns") or []):
                for r in (_g(cc, "chars") or []):
                    cands = _g(r, "candidates") or ()
                    ch = _g(r, "char") or (cands[0][0] if cands else None)
                    if ch:
                        char_map[str(_g(r, "id"))] = str(ch)

        for cid in flat_bar_defects(cols, all_ids, ref_ids=ref_ids):
            _add(cid, "flat_bar")
        for cid in vbar_defects(cols, all_ids):
            _add(cid, "vbar")
        for cid in tall_box_defects(cols, all_ids, lambda i: i in ref_ids):
            _add(cid, "tall_box")
        for cid in small_box_defects(cols, all_ids, ref_map.get, char_map.get):
            _add(cid, "small_box")

    for cid, hrec in foreign_holds(ctx, page).items():
        _add(cid, "foreign_hold")
        if hrec.get("quality_only"):
            _add(cid, "quality_hold_only")
            hr = h_ratios.get(str(cid))
            if hr is not None and hr <= QUALITY_HOLD_MAX_H_RATIO:
                _add(cid, "quality_hold_normal_h")

    return {cid: sorted(fs) for cid, fs in flags.items() if fs}
