"""切分筛查的跑法（A22，2026-11-12 从 `scripts/seg_screen.py` 搬进包里，`guji seg check` 与脚本共用）。

只读本机产物与列图／字块缓存，各书通用；判据都在 `eval/seg_screen.py`。不改产物、不进指纹。

`screen_book` 一册出一组 {检查名: [(book, page, col, value, note)]}：
- 页／列级（F4、F7、F8，2026-11-10）：edge_ink、orphan、edge_frame_only、colnet_page、frame_margin、layout_col_shift、
  layout_fallback、pitch_free_ignored、seal_blank；
- 格级（SJ 史記快筛，2026-11-12 并进来）：cell_flags（FOR／Lh／Lv／Fend／Fpatch／JZW，一格一行，value＝flags）；
- 列级对格号：pin_slots（钉子列 cell_shrink 格号≠钉子）、layout_slots（非钉子列对格位表：「同数」判过只计数，异数要看）；
- cell_size：一列里格高离群（≥1.7 倍中位多半两字并一格、≤0.5 倍多半一字拆两格），按列一行；
- page_pitch（2026-11-12）：正文格高对本页中位（整列偏 >10%，或单格 ≥1.5／≤0.6 倍），职名列不查；value＝列中位比；
- half_width（2026-11-12）：夹注半格宽对本册半格宽中位出 0.7–1.4 倍，或同号 a/b 宽差 >30%；
- cut_through（F6，2026-11-13）：格线劈字，相邻两格分界按连通块量切割量、±0.4 格内挪得开且 U-Net 裁判认挪后更对才报（没 torch 不跑，summary 注明），一条线一行，value＝强｜中｜弱（弱＝挪不到 1/3 格高，manager 当提示）；
- geo_ref_ok（2026-11-13，史記 R011／R013；block_tall 12-29 三史接上）：cell_size／page_pitch／half_width／block_tall 离群、但参校字落在字形匹配前 3 名且上下邻格无反证的格
  （整列偏则本列有参校字的格 ≥85% 证实），不进这几张表，只记在这里备查——写本扁字、大字、夹注一行偏宽是字形本来如此；
  `ref_check=False` 关掉豁免（照旧全报）；
- block_tall（2026-11-13）：cell_shrink 字块高 ≥ 本格 row_segment 格高 1.35 倍（且多 24px 以上），字块连上了格外的墨（长竖线、印章、邻字）；
  列末格不查，一格一行，value＝倍数；
- align_drift（2026-11-14，史記 R017；当天按 SJ 抽看收紧）：对位串错·疑整列错位——没配到参校字的格挨着没放行的对不上格（劈）、
  连续 ≥2 格没放行且对不上、或连续 ≥5 格对不上；考證列不查；一页报出 ≥3 列的 value 加 `page`（整页的事，降成提示）；
  value＝split／pair／run（＋page），note＝格态串（O 对上、B 对不上、R 生僻字通道、N 没配到参校字，小写＝没放行）；钉子列不查；
- inner_gap（2026-11-14，史記 R002）：字内落缝——格线挨着对不上参校字且没放行的格（b／n），落在窄白缝里，旁边 0.15–0.55 格高
  另有宽得多的白缝（字间缝），一条线一行，value＝`上|下`，note＝缝宽、宽缝挪多少、格态；钉子列也查（切分线旧钉子也犯过，manager 记「已钉·复核」）；
- erased（2026-11-18，全唐文 R033）：column_raw 有、column_image 没了的墨，离列图两边都远、又不是贯穿多格的竖线（清界行把字笔当界行抹了，
  「十」剩「亠」）；一块一行，value＝像素；没有 column_raw 缓存的列不查；
- bbox_drop（2026-11-18，全唐文 R038）：字所在那几行里、所有字框外的成块墨（字框收墨丢了偏旁：单字成列「制」的刂；整字判成半格「使」的亻），
  value＝那一行的格号；
- gutter_ink（2026-11-18，A22 统一优化 U6，脉经 GUJI-774）：网格模式（书级 `column_grid` 或 `border_detect.column_grid_pages` 点名页）的页，
  内竖线穿字分（`steps/border_detect.gutter_ink_score`）> `seg_screen.GUTTER_INK_WARN`（0.5）＝插值补线整片漂进字里、斜穿字身；
  一页一行，col 记 `-`（整页的事），value＝穿字分，note 说开没开 `grid_free_fallback`。只报，不改切分；
- tail_frame（2026-12-29，三史）：末格只框住下版框线（产物记空、带 `frame_line`）、其余格全满，格位表却说末格有字——少分了一格，
  丢了列首字或两字并一格（三史 66 列看图全错，其余检查多半看不见）；一列一行，value＝末格格号；钉子列不查；
- pin_stale：中心库有 active 钉子、本页产物却没用上（产物早于钉子，要从 row_segment 重跑）。

钉子列（产物带 `manual_cells` 旗）只比格号、不跑墨账与端外墨（SJ 第 5 条）；有钉子而产物没用上的列照普通列查；职名列不跑端外墨。`skip` 点名的页整页不查（书配置
`seg_check.skip_pages`，由 `guji seg check` 读）。
"""
from __future__ import annotations

import functools
import sys

CHECKS = ("edge_ink", "orphan", "edge_frame_only", "colnet_page", "frame_margin", "layout_col_shift", "layout_fallback",
          "pitch_free_ignored", "cell_flags", "cell_size", "page_pitch", "half_width", "pin_slots", "pin_stale", "layout_slots", "seal_blank",
          "cut_through", "geo_ref_ok", "block_tall", "align_drift", "inner_gap", "erased", "bbox_drop", "gutter_ink", "tail_frame")


#: cover_tpl 题列里「漏切head」墨量占字格墨中位低于此值＝列首斑点，不报（真丢一个首字的墨量≈1）
COVER_HEAD_MAX_RATIO = 0.6


def _engine(book: str):
    from ..core.book import load_book
    from ..core.engine import Engine
    from ..core.pipeline import default_pipeline_id, load_pipeline
    bk = load_book(book)
    return Engine(bk, load_pipeline(default_pipeline_id(bk)), log=lambda s: None)


_PINS_FAILED: set[str] = set()      # 读 manual-cells 失败的册，screen_book 据此在 counts 记 pins_read_failed


def _pins(book: str) -> dict[tuple[int, int], list]:
    from ..feedback.lookup import resolved_manual_cells
    try:
        return {(int(p), int(c)): v for (p, c), v in resolved_manual_cells(book).items()}
    except Exception as e:  # noqa: BLE001
        _PINS_FAILED.add(book)
        print(f"⚠️ {book}：读 manual-cells 失败（{e}），钉子列按普通列查", file=sys.stderr)
        return {}


def _page_y(geom, y: float) -> str:
    """列图行号 → 「页 y≈…／列图 …」：列窗每轮可能不同，钉子按页坐标对（SJ 11-15）；取不到几何只给列图 y。"""
    if geom is None:
        return f"列图 y≈{y:.0f}"
    return f"页 y≈{geom.row_to_page(float(y))[1]:.0f}／列图 {y:.0f}"


def _chain_note(geom, chain: list[dict]) -> str:
    if not chain:
        return ""
    return "；同段窄缝线 " + "、".join(f"{c['slot_above']}|{c['slot_below']}@{_page_y(geom, c['y'])}" for c in chain)


def _img(ctx, book: str, kind: str, key: str):
    """缓存图（灰度）：缓存里没有就现算（同 `guji cache get`），算不出返回 None。"""
    import cv2

    from ..utils.image_io import imread
    p = ctx.cache.get(book, kind, key)
    if p is None:
        try:
            p = ctx.materialize(kind, key)
        except Exception:  # noqa: BLE001
            return None
    try:
        return None if p is None else imread(str(p), cv2.IMREAD_GRAYSCALE)   # 不直接 cv2.imread：Windows 非 ASCII 路径会静默 None
    except FileNotFoundError:
        return None


def _empty_end_short(cc, o: dict, empty: set | None) -> bool:
    """偏短（short）的格是这一列 row_segment 的物理末格、cell_shrink 已判 empty → True（列末残线，不是拆格）。"""
    if o.get("kind") != "short" or not empty or (o["slot"], o["sub"]) not in empty:
        return False
    cells = [c for c in cc.cells if c.kind != "blank"]
    last = max(cells, key=lambda c: c.y0, default=None)
    return last is not None and (last.slot, last.sub) == (o["slot"], o["sub"])


def screen_book(book: str, pages: set[int] | None, seal_blank: bool, rows: dict[str, list], counts: dict,
                skip: set[int] | None = None, cell_checks: bool = True, ref_check: bool = True,
                final_cuts: bool = True) -> None:
    """`final_cuts`（缺省开）：row_segment／cell_shrink／glyph_match 读「收尾实际选用的切法」——改用备选切法（`alt_cols`）的列
    取备选那份（同 `alt_view.read_view`），不然筛查只看主切、会把备选已拆对的并格报成错（脉经 5 册首跑，12-07）。
    没收尾（无 char_decide／align_ref 的 alt_cols）的包 `alt_cols` 为空，读到的与主切逐字相同。"""
    import open_guji_cv.products.kinds  # noqa: F401
    from ..products.final_read import read_final_store
    from ..core.spec import column_key, page_key
    from ..steps.row_segment import RowSegmentStep, load_layout
    from . import colgeom, seg_screen as ss

    for k in CHECKS:
        rows.setdefault(k, [])
    eng = _engine(book)
    ctx, store = eng.ctx, eng.store
    from ..products.alt_view import read_view

    def rd(step_id: str, key: str, kind_id: str):
        return read_view(store, book, step_id, key, kind_id) if final_cuts else store.read(book, step_id, key, kind_id)
    rs = ctx.params_for(RowSegmentStep())
    layout = {}
    c = counts.setdefault(book, {k: 0 for k in CHECKS} | {"pages": 0, "layout_same_count": 0, "no_column_image": 0})
    if getattr(rs, "layout_prior", ""):
        try:
            layout = load_layout(rs.layout_prior, book)
        except FileNotFoundError as e:
            c["layout_prior_missing"] = 1     # 上层（manager seg check）据此报错：册配置点了格位表却读不到，版式对格号整项没查
            print(f"⚠️ {book}：{e}，跳过 ②b／F7／版式对格号", file=sys.stderr)
    _PINS_FAILED.discard(book)
    pins = _pins(book)
    if book in _PINS_FAILED:
        c["pins_read_failed"] = 1
    skip = skip or set()
    keys = sorted(p.stem for p in store.step_dir(book, "row_segment").glob("p[0-9]*.json"))
    from ..seg.cut_select import get_judge
    judge = get_judge(scale=getattr(rs, "cut_judge_scale", 1.0))                                            # cut_through 要 U-Net 归属裁判，没装 torch／权重就不跑这项
    if judge is None:
        c["cut_through_off"] = 1
        print(f"⚠️ {book}：没有 U-Net 归属裁判（torch／权重），cut_through 不跑", file=sys.stderr)
    from ..steps.border_detect import BorderDetectStep, _expand_pages
    bd = ctx.params_for(BorderDetectStep())
    grid_pages = set(_expand_pages(bd.column_grid_pages)) if bd.column_grid_pages else set()
    margins = {}
    halves = []                                                    # 本册夹注半格宽中位要全册算，先过一遍
    for key in keys:
        pc = rd("row_segment", key, "cells")
        if pc is not None and int(key[1:]) not in skip:
            halves += [w for cc in pc.columns if cc.ok and "roster" not in cc.flags for _s, _b, w in ss.half_widths(cc)]
    half_med = sorted(halves)[len(halves) // 2] if len(halves) >= 10 else None
    for key in keys:
        page = int(key[1:])
        b = store.read(book, "border_detect", key, "borders")      # 中位要全册算，先于 --pages 过滤
        if b is not None:
            margins[page] = ss.frame_margins(b)
        if (pages and page not in pages) or page in skip:
            continue
        cells = rd("row_segment", key, "cells")
        if cells is None:
            continue
        c["pages"] += 1
        gate = store.read(book, "column_gate", page_key(page), "gate_manifest")
        # 网格穿字只看正文页（闸收了过半的列）：书衣、空白页的版心墨是纸纹／界行本身，分数没意义（脉经 02 p2/p34/p77）
        if b is not None and gate is not None and (ctx.book.column_grid or page in grid_pages) \
                and sum(c_.admitted for c_ in gate.columns) >= max(1, len(gate.columns) / 2):
            score = _gutter_ink(ctx, b, page, bd.ink_threshold)
            if score is not None and score > ss.GUTTER_INK_WARN:
                rows["gutter_ink"].append((book, page, "-", round(score, 2),
                                           "网格线穿字" + ("（本册配置开了 grid_free_fallback）" if bd.grid_free_fallback
                                                         else "（没开 grid_free_fallback）")))
                c["gutter_ink"] += 1
        if gate is not None:
            for hit in ss.colnet_page(gate):
                rows["colnet_page"].append((book, page, hit["col"], hit["ratio"], f"带宽 {hit['width']}px"))
            c["colnet_page"] += bool(ss.colnet_page(gate))
        fb = ss.layout_fallback_cols(cells)
        if fb:
            rows["layout_fallback"].append((book, page, ",".join(map(str, fb)), len(fb), "格位表回退几何切的列"))
            c["layout_fallback"] += 1
        # edge_frame_only 只报 cell_shrink 后还判字（cell_type != empty）的格：判 empty 的下游无害（QTW 11-10 验收）
        ci = rd("cell_shrink", key, "char_index")
        shrink_char = None if ci is None else {(cc_.col, ch.slot) for cc_ in ci.columns for ch in cc_.chars
                                               if ch.cell_type != "empty"}
        chars_by_col = {} if ci is None else {cc_.col: [ch for ch in cc_.chars if ch.cell_type == "char"]
                                              for cc_ in ci.columns if cc_.ok}
        all_by_col = {} if ci is None else {cc_.col: [ch for ch in cc_.chars if ch.bbox_col] for cc_ in ci.columns if cc_.ok}
        # 列末残格：row_segment 的末格只剩一点版框虚线（<0.4 格高），cell_shrink 已判 empty（tail_junk）——下游无害，不当「格偏短」报
        # （GUJI-792：frame_edge_rules 把粗条旁的字格与残线切开后，三国志13 93:7 末格 36px 被 cell_size／page_pitch 报短）
        empty_end = {} if ci is None else {cc_.col: {(ch.slot, ch.sub) for ch in cc_.chars if ch.cell_type == "empty"}
                                           for cc_ in ci.columns if cc_.ok}
        wins = store.read(book, "column_warp", key, "column_windows") if cell_checks else None
        win_by_col = {} if wins is None else {w.col: w for w in wins.columns}
        lay_page = {col: r for (pg, col), r in layout.items() if pg == page}
        pitch = ss.page_pitch(cells)
        glyph_p, aref_p = rd("glyph_match", key, "glyph_match"), store.read(book, "align_ref", key, "align_ref")
        conf = ss.ref_confirmed(glyph_p, aref_p) if ref_check else {}
        adm_p = read_final_store(store, book, key)      # char_decide／seed_admit 新旧目录都认
        adm_by_col = {} if adm_p is None or aref_p is None else {a.col: a for a in adm_p.columns}
        ref_p, glyph_top = ss.page_ref_glyph(aref_p, glyph_p) if adm_by_col else ({}, {})

        shifted = {cc.col for cc in cells.columns if any(str(f).startswith("layout_shift") for f in cc.flags)}
        _ref_ok = functools.partial(_geo_ref_ok, conf, shifted)
        _exempt = functools.partial(_geo_exempt, rows, c, book, page)
        sh = ss.layout_col_shift(cells, lay_page)
        if sh:
            rows["layout_col_shift"].append((book, page, "", sh["shift"],
                                             f"不挪对上 {sh['match0']}/{sh['cols']}，挪后 {sh['match']}"))
            c["layout_col_shift"] += 1
        drift_page: list[list] = []
        for cc in cells.columns:
            if not cc.ok:
                continue
            chars = chars_by_col.get(cc.col) or []
            have = {ch.id.split(":")[3] for ch in chars}
            pinned = "manual_cells" in cc.flags
            if (page, cc.col) in pins and not pinned:
                rows["pin_stale"].append((book, page, cc.col, "", "有钉子、产物没用上：从 row_segment 重跑本页"))
                c["pin_stale"] += 1
            if ci is not None and pinned and (page, cc.col) in pins:
                msg = ss.pin_slots_diff(have, pins[(page, cc.col)])
                if msg:
                    rows["pin_slots"].append((book, page, cc.col, "", msg))
                    c["pin_slots"] += 1
            elif ci is not None and cc.col in lay_page and have:
                d = ss.layout_slots_diff(have, lay_page[cc.col])
                if d == "同数":
                    c["layout_same_count"] += 1
                elif d:
                    rows["layout_slots"].append((book, page, cc.col, "", d))
                    c["layout_slots"] += 1
            if ss.pitch_free_ignored(cc, lay_page.get(cc.col)):
                rows["pitch_free_ignored"].append((book, page, cc.col, "", "表写 pitch: free，选中挤格补线格网"))
                c["pitch_free_ignored"] += 1
            tail_slot = None if pinned or "roster" in cc.flags else ss.tail_frame_short(cc, lay_page.get(cc.col))
            if tail_slot is not None:
                rows["tail_frame"].append((book, page, cc.col, tail_slot, "末格只有版框线、其余全满，整理本说末格有字：丢列首字或两字并一格"))
                c["tail_frame"] += 1
            st = ss.cell_states(adm_by_col[cc.col], ref_p, glyph_top) if cc.col in adm_by_col else ""
            cover = "cover_tpl" in cc.flags     # 卷首页题列（P0-D cover_tpl_dp）：一字一格按字形模板落，列尾常有版心／印章噪点、参校本卷首叶与本页题署不同，漏切tail 与对位串错两项不查（汉书38:2:2、40:2:1 P1）
            if not cover and not pinned and st and not ss.jiazhu_ref_mismatch(adm_by_col[cc.col], st):   # 对位串错只读产物，不要列图；钉子列只比格号；夹注整体对不上参校（参校无师古注）不算串错
                sd = ss.drift_states(adm_by_col[cc.col], st)      # 印盖着没放行的格不当证据
                dr = ss.align_drift(sd, "".join(x.char or "" for x in adm_by_col[cc.col].chars),
                                    heights=ss.cell_heights(adm_by_col[cc.col], cc))
                if dr:
                    drift_page.append([book, page, cc.col, ",".join(dr), sd])
            gray = _img(ctx, book, "column_image", column_key(page, cc.col))
            if gray is None:
                c["no_column_image"] += 1     # 没有列图：下面全部看图类检查（半格宽／格高离群／劈字／漏切块…）整列跳过，必须让上层知道（全唐文 12-10 漏查并格）
                continue
            boxes = [ch.bbox_col for ch in chars]
            raw = _img(ctx, book, "column_raw", column_key(page, cc.col))
            if raw is not None:           # 清界行吃掉字笔（R033）：抹掉的墨下游谁也看不见，只有对 column_raw 才量得出
                for o in ss.erased_strokes(raw, gray):
                    rows["erased"].append((book, page, cc.col, o["ink"], f"bbox {o['bbox']}"))
                    c["erased"] += 1
            for o in ss.bbox_drop(gray, [(f"{ch.slot}{ch.sub or ''}", ch.bbox_col) for ch in all_by_col.get(cc.col) or []]):
                rows["bbox_drop"].append((book, page, cc.col, o["slot"], f"墨 {o['ink']}px bbox {o['bbox']}"))
                c["bbox_drop"] += 1
            if boxes:                     # 漏切块：人定字框、职名列也查（墨不在任何字格里与怎么切无关）
                for o in ss.orphan_ink(gray, boxes):
                    if cover and (o["where"] == "tail" or (o["where"] == "head" and o["ratio"] < COVER_HEAD_MAX_RATIO)):
                        continue          # 题列尾噪点不算漏切（见上 cover）；列首的印泥／污点斑（墨量不到一个字的 0.6）同理，真丢首字墨量≈一整字（汉书 42:2:2 head 斑 0.35）
                    rows["orphan"].append((book, page, cc.col, o["ratio"],
                                           f"{o['where']} 墨 {o['ink']}px bbox {o['bbox']}"))
                    c["orphan"] += 1
            if st and ("roster" not in cc.flags or pinned):  # 职名列（非钉子）格贴墨走 roster，字缝口径不同，不查
                sst = ss.slot_states(adm_by_col[cc.col], st, ref_p)
                hits = ss.inner_gap(gray, cc, sst)       # 字内落缝：钉子列也查（R002 切分线旧钉子也落进字内白缝）
                geom = colgeom.current_geom(store, book, page, cc.col) if hits else None
                for t in hits:
                    rows["inner_gap"].append((book, page, cc.col, f"{t['slot_above']}|{t['slot_below']}",
                                              f"缝 {t['gap']}px，{t['move']:+d}px 处有 {t['alt_gap']}px 宽缝"
                                              f"（线挪到{_page_y(geom, t['y'] + t['move'])}）{_chain_note(geom, t['chain'])}，格态 "
                                              f"{sst.get(t['slot_above'], '')}/{sst.get(t['slot_below'], '')}"))
                    c["inner_gap"] += 1
            if pinned:
                continue                  # 钉子列只比格号（SJ 第 5 条）
            last = max(cc.cells, key=lambda x: (x.slot, x.sub or ""), default=None)
            hmap = {(x.slot, x.sub): x.y1 - x.y0 for x in cc.cells}
            for ch in chars:
                if "cover_tpl" in cc.flags:
                    break                 # 卷首页题列（P0-D cover_tpl_dp）格线按字形模板 DP 落在字缝里，大字笔画相连（唐／正）时字块高于格高是字形本来如此，不报
                if last is not None and (ch.slot, ch.sub) == (last.slot, last.sub):
                    continue              # 列末字格吃下面的空格位，字块照样收墨
                r = ss.block_tall(ch.height, hmap.get((ch.slot, ch.sub), 0.0))
                if r and _ref_ok(cc.col, {"slot": ch.slot, "sub": ch.sub}):
                    _exempt(cc.col, "block_tall", [{"slot": ch.slot, "sub": ch.sub, "ratio": r}])
                    continue              # 参校字证实且邻格无反证：格线压过了长笔、字块收全了，不是并格（三史 12-29）
                if r:
                    rows["block_tall"].append((book, page, cc.col, r,
                                               f"{ch.slot}{ch.sub or ''} 字块高 {ch.height:.0f}px 格高 "
                                               f"{hmap[(ch.slot, ch.sub)]:.0f}px {','.join(ch.flags)}".strip()))
                    c["block_tall"] += 1
            odd = ss.odd_cell_heights(cc)
            odd = [o for o in odd if not _empty_end_short(cc, o, empty_end.get(cc.col))]
            _exempt(cc.col, "cell_size", [o for o in odd if _ref_ok(cc.col, o)])
            odd = [o for o in odd if not _ref_ok(cc.col, o)]
            if odd:
                rows["cell_size"].append((book, page, cc.col, ",".join(sorted({o["kind"] for o in odd})),
                                          " ".join(f"{o['slot']}{o['sub'] or ''}×{o['ratio']}" for o in odd)))
                c["cell_size"] += 1
            if pitch and "roster" not in cc.flags:
                po = ss.pitch_outliers(cc, pitch)
                if po and po["cells"]:
                    po["cells"] = [o for o in po["cells"] if not _empty_end_short(cc, o, empty_end.get(cc.col))]
                    if not po["cells"] and abs(po["col_ratio"] - 1) <= ss.PITCH_COL_DEV:
                        po = None
                if po and po["cells"]:
                    clean = ss.clean_cut_short_cells(gray, cc, po["cells"])      # 偏短但上下切线都没劈字（密排窄行）：不是拆格
                    if clean:
                        c["page_pitch_clean_cut"] = c.get("page_pitch_clean_cut", 0) + len(clean)      # 记一笔，不进 rows（这些格不是参校字证实，不记 geo_ref_ok）
                        po["cells"] = [o for o in po["cells"] if (o["slot"], o["sub"]) not in clean]
                        if not po["cells"] and abs(po["col_ratio"] - 1) <= ss.PITCH_COL_DEV:
                            po = None
                if po and conf:
                    _exempt(cc.col, "page_pitch", [o for o in po["cells"] if _ref_ok(cc.col, o)])
                    po["cells"] = [o for o in po["cells"] if not _ref_ok(cc.col, o)]
                    if not po["cells"] and (abs(po["col_ratio"] - 1) <= ss.PITCH_COL_DEV
                                             or (cc.col not in shifted and ss.ref_ok_col(conf, cc.col))):
                        if abs(po["col_ratio"] - 1) > ss.PITCH_COL_DEV:
                            _exempt(cc.col, "page_pitch", [{"slot": "列", "sub": "", "ratio": po["col_ratio"]}])
                        po = None
                if po:
                    rows["page_pitch"].append((book, page, cc.col, po["col_ratio"],
                                               " ".join(f"{o['slot']}{o['sub'] or ''}×{o['ratio']}" for o in po["cells"])
                                               + f" 本页格高 {pitch:.0f}px"))
                    c["page_pitch"] += 1
            if half_med and "roster" not in cc.flags:
                ho = ss.half_width_outliers(cc, half_med)
                _exempt(cc.col, "half_width", [o for o in ho if _ref_ok(cc.col, o)])
                ho = [o for o in ho if not _ref_ok(cc.col, o)]
                if ho:
                    rows["half_width"].append((book, page, cc.col, len(ho), " ".join(
                        f"{o['slot']}{o['sub']}" + (f"×{o['ratio']}" if "ratio" in o else f" 差{o['asym']}") for o in ho)
                        + f" 本册半格宽 {half_med:.0f}px"))
                    c["half_width"] += 1
            if judge is not None and "roster" not in cc.flags:
                for t in ss.cut_through(gray, cc, judge=judge):
                    rows["cut_through"].append((book, page, cc.col, t["level"],
                                                f"{t['slot_above']}|{t['slot_below']} 切割量 {t['cost']}px，挪 {t['move']:+d}px 可降到 {t['best']}px"
                                                + (f"，裁判 {t['agree'][0]:.2f}→{t['agree'][1]:.2f} 分歧 {t['agree'][2]}→{t['agree'][3]}px" if t["agree"] else "")))
                    c["cut_through"] += 1
            if cell_checks and chars:
                _cell_flags(book, page, cc.col, gray, chars, win_by_col.get(cc.col), ctx, rows, c)
            if "roster" in cc.flags:
                continue                  # 职名列不按格网查端外墨
            for slot in ss.edge_frame_only(gray, cc):
                if shrink_char is not None and (cc.col, slot) not in shrink_char:
                    continue
                rows["edge_frame_only"].append((book, page, cc.col, slot, "端格里只有版框线"))
                c["edge_frame_only"] += 1
            e = ss.edge_ink(gray, cc)
            if e:
                rows["edge_ink"].append((book, page, cc.col, max(e["top"], e["bottom"]),
                                         f"上 {e['top']} 行、下 {e['bottom']} 行有墨（格高 {e['period']}）"))
                c["edge_ink"] += 1
        for r in drift_page:              # 一页报出好几列＝整页的事（透印、版式、整页没对上），降成提示
            if len(drift_page) >= ss.DRIFT_PAGE:
                r[3] += ",page"
            rows["align_drift"].append(tuple(r))
            c["align_drift"] += 1
        if seal_blank:
            from ..steps.occlusion import page_seal_blank
            from ..steps.seed_admit import SeedAdmitStep
            for (col, slot, sub), info in sorted(page_seal_blank(ctx, page, ctx.params_for(SeedAdmitStep())).items()):
                rows["seal_blank"].append((book, page, col, f"{slot}{sub}", str(info)[:80]))
                c["seal_blank"] += 1
    for h in ss.margin_outliers(margins):
        if (pages and h["page"] not in pages) or h["page"] in skip:
            continue
        rows["frame_margin"].append((book, h["page"], h["side"], h["dev"],
                                     f"外框到页边 {h['dist']}px，同奇偶页中位 {h['median']}px"))
        c["frame_margin"] += 1


def _gutter_ink(ctx, borders, page: int, ink_threshold: int) -> float | None:
    """网格穿字分（`border_detect.gutter_ink_score`）；读不到原页就 None。"""
    from ..steps.border_detect import gutter_ink_score
    try:
        gray = ctx.raw_page(page)
    except Exception:  # noqa: BLE001
        return None
    return None if gray is None else gutter_ink_score(borders.to_result(), gray, ink_threshold)


def _geo_ref_ok(conf: dict, shifted: set, col: int, o: dict) -> bool:
    """格高／半格宽离群的一格能不能按参校字豁免。Step3 挪过格位表的列（layout_shift）不豁免：卷首题署列这类（史記 37:2:6 人钉过）。"""
    from . import seg_screen as ss
    return bool(conf) and col not in shifted and ss.ref_ok_cell(conf, col, int(o["slot"]), o["sub"])


def _geo_exempt(rows, c, book, page, col, kind, hits) -> None:
    for o in hits:
        rows["geo_ref_ok"].append((book, page, col, kind, f"{o['slot']}{o['sub'] or ''}×{o.get('ratio', o.get('asym'))}"))
        c["geo_ref_ok"] += 1


def _cell_flags(book, page, col, gray, chars, win, ctx, rows, c) -> None:
    """格级 flags（SJ `seg_detect`）：FOR／Lh／Lv（墨账）、Fend（列端版框）、Fpatch／Lv（字块边线）、JZW（夹注并格）。"""
    from . import seg_screen as ss
    led = ss.ink_ledger(gray, [(ch.id, ch.bbox_col, ch.slot, ch.sub) for ch in chars])
    h = gray.shape[0]
    fe = {}
    if win is not None:
        fe = ss.end_frame_hits(gray, [ch.bbox_col for ch in chars], win.border_top_in_column or 0.0,
                               h if win.border_bottom_in_column is None else win.border_bottom_in_column)
    col_w = float(win.warped_size[0]) if win is not None else float(gray.shape[1])
    for k, ch in enumerate(chars):
        fl: list[str] = []
        if ch.patch_key:
            patch = _img(ctx, book, "char_patch", ch.patch_key)
            if patch is not None:
                el = ss.patch_edge_lines(patch)
                if "top" in el or "bot" in el:
                    fl.append("Fpatch")
                if "left" in el or "right" in el:
                    fl.append("Lv")
        if k in fe:
            fl.append("Fend")
        r = led.get(ch.id)
        if r is not None:
            fl += [f for f in ss.ledger_flags(r) if f not in fl]
        if ss.jiazhu_wide(ch.bbox_col, col_w, ch.sub):
            fl.append("JZW")
        if fl:
            note = "" if r is None else f"fr {r['fr']:.3f} foreign {r['foreign']} cut {r['cut']}"
            rows["cell_flags"].append((book, page, col, ",".join(fl), f"{ch.id.split(':')[3]} {note}".strip()))
            c["cell_flags"] += 1


def write_report(rows: dict[str, list], counts: dict, out, seal_blank: bool = False) -> str:
    from pathlib import Path
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for k, rs in rows.items():
        if k == "seal_blank" and not seal_blank:
            continue
        with open(out / f"{k}.tsv", "w", encoding="utf-8") as f:
            f.write("book\tpage\tcol\tvalue\tnote\n")
            f.writelines("\t".join(map(str, r)) + "\n" for r in rs)
    hdr = ["册", "页数", *[k for k in CHECKS if k != "seal_blank" or seal_blank]]
    lines = ["# 切分筛查", "", "| " + " | ".join(hdr) + " |", "|" + " --- |" * len(hdr)]
    for b, c in counts.items():
        lines.append("| " + " | ".join([b, str(c["pages"]), *[str(c[k]) for k in hdr[2:]]]) + " |")
    same = sum(c.get("layout_same_count", 0) for c in counts.values())
    lines += ["", "edge_ink、pitch_free_ignored、cell_size、page_pitch、half_width、pin_slots、pin_stale、layout_slots 按列计；colnet_page、frame_margin、layout_col_shift、"
              "layout_fallback 按页计；edge_frame_only、cell_flags、block_tall、seal_blank 按格计；orphan 按块计；cut_through、inner_gap 按格线计。"
              f"版式对格号「同数」（只编号不同，判过）{same} 列，只计数不出行。"]
    noimg = {b: c["no_column_image"] for b, c in counts.items() if c.get("no_column_image")}
    if noimg:
        lines += ["", "没有列图缓存、看图类检查整列跳过的列数：" + "、".join(f"{b} {n}" for b, n in noimg.items())
                  + "。先 `guji cache warm`（补 column_image／column_raw）再重跑，否则这些列的漏切／并格／劈字没查。"]
    off = [b for b, c in counts.items() if c.get("cut_through_off")]
    if off:
        lines += ["", f"cut_through 没跑（缺 U-Net 归属裁判：torch／权重）：{'、'.join(off)}。"]
    for key, msg in (("layout_prior_missing", "册配置的格位表读不到，版式对格号／格位回退整项没查"),
                     ("pins_read_failed", "读 manual-cells 失败，钉子列按普通列查")):
        bad = [b for b, c in counts.items() if c.get(key)]
        if bad:
            lines += ["", f"{msg}：{'、'.join(bad)}。"]
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    return text
