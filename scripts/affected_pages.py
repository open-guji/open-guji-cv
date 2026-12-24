"""批 D 定点重放：各项修复的「受影响页」检测器（CV2，2026-12-17，GUJI-792）。

输出逐册的页级开关表草稿 `{步: {开关: [页…]}}`（CV0 的页级开关机制定格式后再转），**保证是超集**（宁多勿漏）：
未列出的页，新代码开着该开关与关着产物必然逐字节相同。命中页由 WYG 页级重跑（`guji pipeline step --pages …`）。

    python scripts/affected_pages.py <册> [--pages 1-50] [--items seam_band,patch_line,no_table,roster] [--out 文件.json]
    python scripts/affected_pages.py --kinds-diff <旧册yaml> <新册yaml> [--out 文件.json]     # 页型声明差（page_kinds／banxin_cols／layout_off 等）

环境：`GUJI_WORKSPACE`＝册所在工作区、`GUJI_PRODUCTS_DIR`＝要扫的产物根（用已有的 main 包）、`GUJI_CACHE_DIR`＝缓存根。只读、不写产物。

各项判法（为什么是超集）：
- `cut_gate.seam_band_erase`：对原图在字框上下范围内跑与 cut_gate 同一个 `_seam_band_clean`（纯函数，只看原图与 char_index 字框），
  有通栏黑缝行的页才命中；没命中的页开关前后灰度逐像素相同，cut_gate 输入相同。
- `cell_shrink.patch_line_erase`：对现有 char_patch 逐格跑 `patch_line_mask`，有可擦块的页命中。擦线在 frame_detect／frame_strip 之前，
  旧 char_patch 是擦线「之后」的下游结果（可能已被 frame_strip 去掉了一部分碎渣），所以按旧块判是**近似超集**——召回要靠整册新旧对比校（见说明）。
- `row_segment.no_table_raise_guard`：只对没有格位表的列起作用＝`layout_off_pages` 页与 page_pins 里没有该页的页；这些页整页命中（超集）。
- `row_segment.roster_title_dp`：只对职名页起作用＝页型 roster（`roster_pages`）；这些页整页命中（超集）。
- `row_segment.short_cell_retry`（T4）：读**关着开关时的** row_segment 旧产物（`cells`），任一列满足「n_body_slots>2、格数＝n、框高<n−0.2 个字高、
  只有 char／blank 格且 char 过半、无抬头、仍有矮格（<0.6 个字高的非夹注、非抬头格；char 或 blank 都算，因触发时的 char 矮格终产物里可能已被记空）」就命中。开关开着时的触发条件是这些的子集
  （另有无表／无人裁／无钉子等只会让它更少触发），所以是超集；未命中页不进那段代码、产物逐字节相同。**必须读关着开关产出的旧产物**，
  不能读已开开关的新产物（新产物里矮格已被修掉）。
- `column_band.stroke_guard_inner_ink`（T2）：对每页每列的 column_raw 跑 `band_and_strip` 两遍（护笔关／开 0.10），列图任一像素不同的页命中
  （精确，不只是超集；只量 column_band 一步，不依赖 row_segment）。慢（要材料化每页 column_raw）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def _pages(spec: str | None, avail: list[int]) -> list[int]:
    if not spec:
        return avail
    from open_guji_cv.core.book import _expand_pages
    want = set(_expand_pages([spec]))
    return [p for p in avail if p in want]


def _all_pages(ctx) -> list[int]:
    try:
        ent = ctx.store.manifest(ctx.book.id, ctx.producer("char_index").spec.id)
        if not ent.all():
            raise KeyError("char_index 空")
    except Exception:                                   # 包里没有 char_index（只存到切字）时按 row_segment 的页
        ent = ctx.store.manifest(ctx.book.id, ctx.producer("cells").spec.id)
    return sorted(int(k[1:]) for k, e in ent.all().items() if k.startswith("p") and k[1:].isdigit() and e.status == "ok")


def seam_band(ctx, pages: list[int]) -> list[int]:
    from open_guji_cv.gates.cut_gate import CutGateParams, _seam_band_clean
    p = CutGateParams(seam_band_erase=True)
    hit = []
    for pg in pages:
        try:
            chars = ctx.product("char_index", pg)
            gray = ctx.raw_page(pg)
        except Exception:
            continue
        if gray is None or getattr(gray, "ndim", 0) != 2:
            continue
        if _seam_band_clean(gray, chars, p) is not gray:
            hit.append(pg)
    return hit


def patch_line(ctx, book: str, pages: list[int]) -> list[int]:
    from open_guji_cv.eval.seg_screen_run import _img
    from open_guji_cv.seg.patch_line import PatchLineEraseParams, patch_line_mask
    # thin=0：检测器只看终产物字块（框线之后），逐格粗细判据对不上擦线前的图；放宽成超集（实测汉书35 召回 119/119）
    P = PatchLineEraseParams(thin=0)
    hit = []
    for pg in pages:
        try:
            ci = ctx.product("char_index", pg)
        except Exception:
            continue
        done = False
        for col in list(ci.columns) + list(getattr(ci, "alt_columns", None) or []):
            for c in col.chars:
                if not c.patch_key:
                    continue
                im = _img(ctx, book, "char_patch", c.patch_key)
                if im is not None and patch_line_mask(im, P).any():
                    done = True
                    break
            if done:
                break
        if done:
            hit.append(pg)
    return hit


def short_cell(ctx, pages: list[int]) -> list[int]:
    SLACK, FRAG = 0.2, 0.6          # = row_segment.SHORT_RETRY_ROWS_SLACK／RAISE_GUARD_FRAG
    hit = []
    for pg in pages:
        try:
            cells = ctx.product("cells", pg)
        except Exception:
            continue
        for c in cells.columns:
            cs = list(c.cells)
            n = getattr(c, "n_body_slots", 0) or 0
            if not getattr(c, "ok", True) or n <= 2 or not c.period or not c.border_bottom or len(cs) != n or getattr(c, "n_raised", 0):
                continue
            if any(x.kind not in ("char", "blank") for x in cs) or 2 * sum(1 for x in cs if x.kind == "char") < len(cs):
                continue
            if (float(c.border_bottom) - max(0.0, float(c.border_top or 0.0))) / float(c.period) >= n - SLACK:
                continue
            if any(not x.sub and not x.raised and (x.y1 - x.y0) < FRAG * float(c.period) for x in cs):    # 含 blank：触发时是 char 的矮格，终产物里可能被后一道记空（003:126:12）
                hit.append(pg)
                break
    return hit


def inner_ink(ctx, pages: list[int]) -> list[int]:
    import copy
    import numpy as np
    from PIL import Image
    from open_guji_cv.core.spec import column_key
    from open_guji_cv.steps.column_band import ColumnBandStep, band_and_strip
    P0 = ctx.params_for(ColumnBandStep())
    if not P0.stroke_guard:
        return []                    # 册没开 stroke_guard，护笔不起作用
    P0 = copy.copy(P0)
    P0.stroke_guard_inner_ink = 0.0
    P1 = copy.copy(P0)
    P1.stroke_guard_inner_ink = 0.10
    hit = []
    for pg in pages:
        try:
            wins = ctx.product("column_windows", pg).columns
        except Exception:
            continue
        for w in wins:
            try:
                raw = np.array(Image.open(ctx.materialize("column_raw", column_key(pg, w.col))).convert("L"))
            except Exception:
                continue
            if not np.array_equal(band_and_strip(P0, w, raw)[2], band_and_strip(P1, w, raw)[2]):
                hit.append(pg)
                break
    return hit


def _book_row_params(ctx) -> dict:
    return (ctx.book.params or {}).get("row_segment") or {}


def no_table(ctx, pages: list[int]) -> list[int]:
    """`no_table_raise_guard` 只管「本列没有格位表行」（row_segment 里 `lay is None`）的列。按册参数还原 row_segment 用的格位表，
    读旧 row_segment 产物里本页有哪些列，任一列在表里没行（含整页被 layout_off_pages 摘掉、表缺这页、列号不在表里）、且旧产物里这列带抬头（n_raised > 册参数 n_raised，守卫只在闸给了抬头时才动）就命中。
    表读不到（没配 layout_prior 也没配参校）＝每列都无表，全页命中。旧版只看 layout_off_pages／pins 页，漏掉「表里有这页但缺某几列」
    的页（后汉书25、三国志14 整册对比 25/34、47/50 页漏，12-17）。"""
    from open_guji_cv.steps.row_segment import RowSegmentStep, _layout_row, _pm_pins, _pm_ref, _ref_has_column, load_layout
    P = ctx.params_for(RowSegmentStep())
    if P.page_map != "off" and not _ref_has_column(ctx.book):
        layout = {}
    elif P.page_map != "off":
        from open_guji_cv.steps.row_segment_pagemap import layout_for
        layout = layout_for(ctx, P.page_map, _pm_pins(P), _pm_ref(P))
    else:
        layout = load_layout(P.layout_prior, ctx.book.id) if P.layout_prior else {}
    if P.layout_off_pages and layout:
        off = {int(x) for x in P.layout_off_pages}
        layout = {k: v for k, v in layout.items() if k[0] not in off}
    hit = []
    for pg in pages:
        try:
            cols = [(c.col, getattr(c, "n_raised", 0) or 0) for c in ctx.product("cells", pg).columns]
        except Exception:
            hit.append(pg)                       # 旧产物读不到：宁多勿漏
            continue
        # 守卫只在「无表列且闸给了抬头（n_raised_col > P.n_raised）」时才起作用；旧产物（守卫关）里 n_raised 就是闸给的
        if any(nr > P.n_raised and _layout_row(layout, pg, c, P.layout_gap_cols_empty, P.layout_tail_empty) is None for c, nr in cols):
            hit.append(pg)
    return hit


def roster(ctx, pages: list[int]) -> list[int]:
    """roster_title_dp 的受影响页（实际作用在卷端题名列 `_header_columns`，12-17 CV0 更正）：
    ①整页职名页 `roster_pages`；②按列标的 `roster_cols` 页；③开了整理本重切（`roster_ref_corpus`／`roster_ref_pins`）的册，
    整理本里认得出题名列（`header_cols(refs, loose=True)` 非空）的页。三者取并集（超集）。"""
    from open_guji_cv.core.book import _expand_pages
    rp = _book_row_params(ctx)
    hit = set(_expand_pages(list(rp.get("roster_pages") or [])))
    for k in (rp.get("roster_cols") or {}):
        hit |= set(_expand_pages([k]))
    if rp.get("roster_ref_corpus") and rp.get("roster_ref_pins"):
        try:
            import importlib, inspect
            from open_guji_cv.core.seg_set import resolve
            from open_guji_cv.core.workspace import corpus_path
            mod = importlib.import_module(resolve(ctx.book, "open_guji_cv.impl.keben.roster_segment"))
            hc = getattr(mod, "header_cols", None)
            if hc is not None:
                kw = {"loose": True} if "loose" in inspect.signature(hc).parameters else {}
                if rp.get("roster_title_anchor"):
                    kw["anchor"] = rp["roster_title_anchor"]
                for pg in pages:
                    refs = mod.page_ref_lines(corpus_path(rp["roster_ref_corpus"]), corpus_path(rp["roster_ref_pins"]), ctx.book.id, pg)
                    if hc(refs or {}, **kw):
                        hit.add(pg)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ 整理本题名列扫描失败（{e}），roster 只按 roster_pages／roster_cols", file=sys.stderr)
    return [p for p in pages if p in hit]


def _pinned_pages(ctx):
    """page_map: pins 的册：本册逐列格位表里有行的页集合（与 row_segment 同一函数）；没配 pins 返回 None（此时 no_table 只看 layout_off_pages）。"""
    rp = _book_row_params(ctx)
    if rp.get("page_map") != "pins":
        return None
    try:
        from open_guji_cv.steps.row_segment_pagemap import layout_for
        return {int(k[0]) for k in layout_for(ctx, "pins", rp.get("page_map_pins", "page_pins.jsonl"))}
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 读 pins 格位表失败（{e}），no_table 只按 layout_off_pages", file=sys.stderr)
        return None


def _declared(yaml_path: str) -> dict[str, set]:
    """册 yaml 里声明的页型／列型 → `{"步.参数": {页 或 (页,列)…}}`（page_kinds 与老写法都折进 params 再读，值逐位相同的转写不产生差）。"""
    import yaml
    from open_guji_cv.core import page_kinds as PK
    from open_guji_cv.core.book import _expand_pages
    doc = yaml.safe_load(open(yaml_path, encoding="utf-8")) or {}
    layer = PK.fold_layer(os.path.basename(yaml_path), {k: v for k, v in doc.items() if k in ("params", "page_kinds")})
    params = layer.get("params") or {}
    out: dict[str, set] = {}
    for kind, (sid, field) in PK.KIND_PARAM.items():
        v = (params.get(sid) or {}).get(field)
        if v:
            out[f"{sid}.{field}"] = set(_expand_pages(list(v)))
    for kind, (sid, field) in PK.COL_KINDS.items():
        v = (params.get(sid) or {}).get(field)
        if v:
            out[f"{sid}.{field}"] = {(int(p), int(c)) for p, cs in dict(v).items() for c in (cs if kind != PK.BANXIN_COLS else dict(cs))}
    return out


def kinds_diff(old_yaml: str, new_yaml: str) -> dict[str, dict[str, list[int]]]:
    """页型声明差：新旧册 yaml 之间任一页型／列型声明有增有减的页（对称差）。判法：声明的页型改变的页，下游（border_detect_gate／row_segment／seed_admit）
    对它的处理变了，整页命中；两处写法不同但值相同的转写（如 layout_off_pages 老写法→page_kinds.layout_off）没有差，不命中。"""
    o, n = _declared(old_yaml), _declared(new_yaml)
    out: dict[str, dict[str, list[int]]] = {}
    for key in sorted(set(o) | set(n)):
        diff = o.get(key, set()) ^ n.get(key, set())
        if diff:
            pages = sorted({d if isinstance(d, int) else d[0] for d in diff})
            sid, field = key.split(".", 1)
            out.setdefault(sid, {})[field] = pages
    return out


#: 开关 → 页级开关表里 `set` 的值（核心 `core/page_switch.py` 的 jsonl：{"book","step","pages","set","why"}）
SET_VALUES = {
    ("cut_gate", "seam_band_erase"): True,
    ("cell_shrink", "patch_line_erase"): {},
    ("row_segment", "no_table_raise_guard"): True,
    ("row_segment", "roster_title_dp"): True,
    ("row_segment", "short_cell_retry"): True,
    ("column_band", "stroke_guard_inner_ink"): 0.10,
}


def _compress(pages: list[int]) -> list:
    """升序页号 → `[3, "10-14", 20]`（连续 ≥3 页写区间）。"""
    out, i = [], 0
    ps = sorted(set(pages))
    while i < len(ps):
        j = i
        while j + 1 < len(ps) and ps[j + 1] == ps[j] + 1:
            j += 1
        out.extend([ps[i]] if j - i < 2 else [f"{ps[i]}-{ps[j]}"] if j > i else [ps[i]])
        if 0 < j - i < 2:
            out.append(ps[j])
        i = j + 1
    return out


def noop_switches(ctx, switches: dict) -> set:
    """页级开关里「叠上去参数不变」的 (步, 开关)：该开关现在已是缺省开（或本册已写成同值），写成页行毫无作用，
    只会让那些页多一个按页指纹 token、白白判过期（`core/page_switch.token`）。开关清理 12-23 CV2：
    patch_line_erase 11-30 改缺省开后检测器仍写 `{}` 行（汉书／后汉书／三国志 80 册），照此过滤不再长出来。"""
    from open_guji_cv.core.page_switch import apply
    from open_guji_cv.core.step import STEPS
    out = set()
    for step, d in switches.items():
        st = STEPS.get(step)
        if st is None:
            continue
        for sw in d:
            if (step, sw) not in SET_VALUES:
                continue
            try:
                base = ctx.params_for(st)
                if apply(base, {sw: SET_VALUES[(step, sw)]}, step, 0) == base:
                    out.add((step, sw))
            except Exception:
                continue          # 取不到参数／叠不上去就照写（保持旧行为）
    return out


def to_jsonl_lines(book_id: str, switches: dict, why: str, skip: set = frozenset()) -> list[str]:
    """检测器结果 → 页级开关表的行（一个步骤一个开关一行；没有命中页的开关不写行；`skip` 里的 (步, 开关) 是无效行，不写）。"""
    lines = []
    for step, d in switches.items():
        for sw, pages in d.items():
            if not pages or (step, sw) not in SET_VALUES or (step, sw) in skip:
                continue
            lines.append(json.dumps({"book": str(book_id), "step": step, "pages": _compress(pages),
                                     "set": {sw: SET_VALUES[(step, sw)]}, "why": f"{sw} 检测器 {why}"}, ensure_ascii=False))
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("book", nargs="?")
    ap.add_argument("--kinds-diff", nargs=2, metavar=("旧册yaml", "新册yaml"), help="页型声明差：只比两份册 yaml，不读产物")
    ap.add_argument("--pages")
    ap.add_argument("--items", default="seam_band,patch_line,no_table,roster,short_cell,inner_ink")
    ap.add_argument("--out")
    ap.add_argument("--jsonl", help="同时写页级开关表 jsonl（核心 core/page_switch.py 格式，放册 corpus 下，书配置写 page_switches: <相对路径>）")
    ap.add_argument("--why", default="affected_pages.py v1", help="写进 jsonl why 的检测器名与版本")
    a = ap.parse_args(argv)
    if a.kinds_diff:
        res = kinds_diff(*a.kinds_diff)
        txt = json.dumps({"kinds_diff": res}, ensure_ascii=False, indent=1)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(txt)
        print(json.dumps({k: {s_: len(v) for s_, v in d.items()} for k, d in res.items()}, ensure_ascii=False))
        return 0
    if not a.book:
        ap.error("要给册号，或用 --kinds-diff")
    import open_guji_cv.products.kinds  # noqa: F401
    from open_guji_cv.eval.seg_screen_run import _engine
    eng = _engine(a.book)
    ctx = eng.ctx
    pages = _pages(a.pages, _all_pages(ctx))
    items = [x.strip() for x in a.items.split(",") if x.strip()]
    sw: dict[str, dict[str, list[int]]] = {}
    if "seam_band" in items:
        sw.setdefault("cut_gate", {})["seam_band_erase"] = seam_band(ctx, pages)
    if "patch_line" in items:
        sw.setdefault("cell_shrink", {})["patch_line_erase"] = patch_line(ctx, a.book, pages)
    if "no_table" in items:
        sw.setdefault("row_segment", {})["no_table_raise_guard"] = no_table(ctx, pages)
    if "roster" in items:
        sw.setdefault("row_segment", {})["roster_title_dp"] = roster(ctx, pages)
    if "short_cell" in items:
        sw.setdefault("row_segment", {})["short_cell_retry"] = short_cell(ctx, pages)
    if "inner_ink" in items:
        sw.setdefault("column_band", {})["stroke_guard_inner_ink"] = inner_ink(ctx, pages)
    if a.jsonl:
        skip = noop_switches(ctx, sw)
        if skip:
            print("不写页行（叠上去参数不变＝本册已是该值）：", sorted(skip))
        open(a.jsonl, "w", encoding="utf-8").write("\n".join(to_jsonl_lines(a.book, sw, a.why, skip)) + "\n")
    out = {"book": a.book, "n_pages_scanned": len(pages), "switches": sw}
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(txt)
    print(json.dumps({k: {s: len(v) for s, v in d.items()} for k, d in sw.items()}, ensure_ascii=False), f"scanned={len(pages)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
