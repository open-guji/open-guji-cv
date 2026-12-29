"""C1 进库准入（`seed_admit`）的备选切法挑列：主切法与备选切法两套都准入后按列挑一份（`alt_select=admit`）。

CV4 整理 P1a（2026-11-28）从 seed_admit.py **原样搬来，不改行为**。
"""

from __future__ import annotations

from ..products.alt_id import alt_col, alt_cols_map, alt_id_of, want_alt_id
from ..products.kinds.recog import PageAdmit
from contextvars import ContextVar



#: alt_cut 准入后定列（`AlignRefParams.alt_select="admit"`，2026-11-04，A22 评审过）
ALT_ADMIT_MIN_GAIN = 2        # 备选那遍这一列待审格至少少这么多


ALT_CV_MIN_CELLS = 6          # 正文整字格不到这么多的列不比墨高一致性


ALT_CV_RATIO = 1.2            # 备选那份墨高变异系数 ≤ 主切法 × 这个


ALT_CV_MAX = 0.35             # 且 ≤ 这个


ALT_CV_RATIO_STRONG = 1.5     # 备选整列明显更好（待审少 ≥ ALT_CV_STRONG_GAIN、背书不少、冲突不多、对上整理本的字不少）时放宽到这个
ALT_CV_STRONG_GAIN = 2


#: 换列要不要求「有字形背书的放行格不比主切法少」。125 页 A/B（11-04）：要求时待审 740→734，不要求 740→695；
#: 不要求时多放的 55 格看图 51 对（多走 coord_fallback/witnesses_coord，半色调、褪色页为主）。
#: 用户 11-04 定要求（B）：换列不让整理本当主证据。
ALT_REQUIRE_BACKED = True


#: 首格切坏守卫（只拦、不放）：备选那份首个正文整字格墨高 > 本列其余正文整字格墨高中位数 × 这个，就不换（03:65:7 一类）
ALT_FIRST_CELL_MAX = 1.6


#: 有字形背书的放行通道（只凭整理本＋证人的 witnesses_coord、follow_ref 不算）
_BACKED = frozenset({"match_ref", "match_solo", "match_solo_ocr", "match_solo_5b", "match_num_run", "match_solo_adapt", "match_solo_cal", "match_lead_5b", "iron", "seal", "group_flow", "ref_lib_coord"})


#: 选列那两遍准入不跑 `p_ref`（换列不让整理本当主证据）：p_ref 在后面几条跟整理本的通道之前把待审格取整理本字，
#: 两遍放得不对称，选列就跟着变（史記 r19 离线开 p_ref：06:26:1 主切法一格两字「陳索」、备选格网切对，开 p_ref 后不换；
#: 1.77 把 p_ref 格按待审算又多换了几列，因为这些格不开 p_ref 时由后面的通道放）。SJ 11-08。
_NO_P_REF: "ContextVar[bool]" = ContextVar("seed_admit_no_p_ref", default=False)


#: 备选试算里排除失效名单对不上 u 的列（`exclusion_lift.lifted_on_page` 的 ``unadoptable``）：这些列不换用备选。
#: None＝不是试算（主切法、align_ref 已定列的那遍），对不上照旧停页。
_LIFT_UNADOPTABLE: "ContextVar[set | None]" = ContextVar("seed_admit_alt_lift_unadoptable", default=None)


#: `alt_select_skip_held`：选列比待审数时，不把「收紧闸退下来的格」算待审（这类格是放→审，不是切坏）。
#: 否则任何新增的只退待审闸都会改变主切法的待审数，间接触发「备选少至少 2 个待审就换备选列」，造成换字或审→放（脉经1 1:48:8:13 疾→喉）。
_SKIP_HELD: "ContextVar[bool]" = ContextVar("seed_admit_alt_skip_held", default=False)

_HELD_DEMOTED_BY = frozenset({"variant_tie", "iron_near_pair", "ref_diff_hold"})
_HELD_LANE_SKIP_WHY = frozenset({"variant_emb", "weak_variant", "near_pair"})


def tighten_held(r) -> bool:
    """待审格是不是收紧闸退的：降级遍 `evidence.demoted_from.by` 在收紧闸名单里，或通道前拦下的 `evidence.lane_skip.why` 在名单里。"""
    if r.admit:
        return False
    ev = r.evidence or {}
    d = ev.get("demoted_from")
    if isinstance(d, dict) and d.get("by") in _HELD_DEMOTED_BY:
        return True
    ls = ev.get("lane_skip")
    return isinstance(ls, dict) and ls.get("why") in _HELD_LANE_SKIP_WHY


def _held(r) -> bool:
    return _SKIP_HELD.get() and tighten_held(r)


def _opt_product(ctx, kind: str, page: int):
    try:
        return ctx.product(kind, page)
    except Exception:                          # noqa: BLE001
        return None


def _col_stats(adm: PageAdmit, col: int, ref) -> tuple[int, int, int]:
    """一列的（待审格数、有字形背书的放行格数、与坐标字冲突的放行格数）。"""
    c = adm.column(col)
    coord = {(r.slot, r.sub or ""): r.ref_char for r in (getattr(ref, "coord", None) or []) if r.col == col}
    review = backed = conflict = 0
    for r in (c.chars if c else []):
        if r.admit:
            via = (r.evidence.get("lane") or {}).get("via") if isinstance(r.evidence.get("lane"), dict) else None
            if r.channel in _BACKED or (r.channel == "coord_fallback" and via == "lib_coord_primary"):
                backed += 1
            rc = coord.get((r.slot, r.sub or ""))
            if rc and r.char and r.char != rc:
                conflict += 1
        elif "excluded" not in r.evidence and not _held(r):
            review += 1
    return review, backed, conflict


def _ink_cv(chars, col: int) -> tuple[float | None, int]:
    """一列正文整字格（不含夹注半格、抬头格、空格）的墨高变异系数与格数。"""
    import statistics
    cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
    hs = [r.bbox_page[3] - r.bbox_page[1] for r in (cc.chars if cc else [])
          if not getattr(r, "sub", None) and getattr(r, "slot", 0) >= 1 and getattr(r, "patch_key", None)
          and getattr(r, "bbox_page", None)]
    if len(hs) < ALT_CV_MIN_CELLS:
        return None, len(hs)
    m = statistics.fmean(hs)
    return (statistics.pstdev(hs) / m if m else None), len(hs)


def _first_cell_tall(chars, col: int) -> bool:
    """备选那份这一列首个正文整字格墨高是否超过其余正文整字格中位数的 `ALT_FIRST_CELL_MAX` 倍（其余不到 3 格不判）。"""
    import statistics
    cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
    rs = sorted((r for r in (cc.chars if cc else [])
                 if not getattr(r, "sub", None) and getattr(r, "slot", 0) >= 1 and getattr(r, "patch_key", None)
                 and getattr(r, "bbox_page", None)), key=lambda r: r.slot)
    if len(rs) < 4:
        return False
    hs = [r.bbox_page[3] - r.bbox_page[1] for r in rs]
    med = statistics.median(hs[1:])
    return med > 0 and hs[0] > ALT_FIRST_CELL_MAX * med


def _unmatched(adm: PageAdmit, col: int, ref) -> int:
    """一列里没有坐标对位字的格数（不含排除格）：坐标对位字在 `ref.coord` 里按格 id 查。"""
    have = {r.id for r in (getattr(ref, "coord", None) or []) if r.col == col}
    c = adm.column(col)
    return sum(1 for r in (c.chars if c else []) if r.id not in have and "excluded" not in r.evidence)


ALT_TEXT_EQ_GAIN = 2         # 不分行参照页：备选那份这一列与参照文字 equal 的字至少多这么多


ALT_TEXT_RATE_SLACK = 0.05   # 不分行参照页：备选那份这一列放行率比主切法低这么多以内


def _admit_rate(adm: PageAdmit, col: int) -> float:
    """一列放行格占非排除格的比例。"""
    c = adm.column(col)
    rs = [r for r in (c.chars if c else []) if "excluded" not in r.evidence]
    return sum(1 for r in rs if r.admit or _held(r)) / len(rs) if rs else 0.0


def _eq_count(ref, col: int) -> int:
    """一列里对齐到参照文字、且是 equal 段的字数（`align_ref.chars`）。"""
    return sum(1 for r in (getattr(ref, "chars", None) or []) if r.col == col and r.align_op == "equal")


def _x_share(a, b) -> float:
    """两框横向重叠占较窄那个的比例。"""
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) / max(1.0, min(a[2] - a[0], b[2] - b[0]))


def _merged_lost(chars_main, chars_alt, ref_main, ref_alt, col: int) -> int:
    """主切法这一列把几个字并进一格、丢掉的字数（有参照文字作证的）。

    主切一个字格纵向罩住备选两个以上上下叠着的字格，这几格在备选那份里都配上了参照字、至少一个是 equal，
    且备选整列 equal 的字比主切法多——每组记（格数 − 1）。待审数看不见丢掉的字（脉经 3:14:9「日中」、
    5:46:6「爲未」并成一格，两遍待审数一样）。整理本缺字、合文、夹注左右两半不会同时满足这几条。"""
    if _eq_count(ref_alt, col) <= _eq_count(ref_main, col):
        return 0
    op = {r.id: r.align_op for r in (getattr(ref_alt, "chars", None) or [])
          if r.col == col and getattr(r, "align_char", None) and r.align_op in ("equal", "replace")}

    def boxes(chars):
        cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
        return [r for r in (cc.chars if cc else []) if getattr(r, "bbox_page", None)]
    alts = boxes(chars_alt)
    lost = 0
    for m in boxes(chars_main):
        b = m.bbox_page
        group = sorted((a for a in alts
                        if b[1] < (a.bbox_page[1] + a.bbox_page[3]) / 2 < b[3] and _x_share(a.bbox_page, b) > 0.5),
                       key=lambda a: a.bbox_page[1])
        if (len(group) >= 2 and all(a.id in op for a in group) and any(op[a.id] == "equal" for a in group)
                and any(_x_share(x.bbox_page, y.bbox_page) > 0.5 for x, y in zip(group, group[1:]))):
            lost += len(group) - 1
    return lost


#: 模型切的备选列（`ColumnCells.origin == "model"`）：至少这么大比例的格和整理本逐字相合，整理本才算能作证
ALT_MODEL_EQ_SHARE = 1 / 3


def model_alt_cols(cells, alt_id=None) -> dict[int, list[str]]:
    """备选那份是整列切分模型切的列（`origin == "model"`）→ 那列里落在现行空白格上的字格（格号，见 `_on_blank`）；取不到格就是空。"""
    main = {c.col: c for c in (getattr(cells, "columns", None) or [])}
    out = {}
    for c in getattr(cells, "alt_columns", None) or []:
        if getattr(c, "origin", None) == "model" and alt_id_of(c) == want_alt_id(alt_id, c.col):    # 一列多份时只认这一遍用的那份
            out[c.col] = _on_blank(main.get(c.col), c)
    return out


def swap_alt_cols(cells, alt_id=None) -> set[int]:
    """备选那份是备选格表（模型切线）整列格、且**顶掉了本列已有的算法备选**的列（row_segment `ALT_CELLS_SWAP_FLAG`，`alt_cells_first` 起作用的那种）。"""
    from .row_segment import ALT_CELLS_SWAP_FLAG
    return {c.col for c in (getattr(cells, "alt_columns", None) or []) if getattr(c, "origin", None) == "model"
            and any(str(f).startswith("alt_cells_swap") for f in (c.flags or [])) and alt_id_of(c) == want_alt_id(alt_id, c.col)}


def stroke_alt_cols(cells, alt_id=None) -> dict[int, set[str]]:
    """备选那份是「照抄主切法、只把一道横改归邻格」的列（row_segment `ALT_STROKE_FLAG`）→ 挪过界线的格号（`3`、`12b`）。
    按格界认，不按裁出来的字框：框末几道修整只走主切法，格界没动的格两边字框也可能差几个像素。"""
    main = {c.col: c for c in getattr(cells, "columns", None) or []}
    out = {}
    for c in getattr(cells, "alt_columns", None) or []:
        if alt_id_of(c) == want_alt_id(alt_id, c.col) and any(str(f).startswith("stroke_move") for f in getattr(c, "flags", None) or []):
            was = {(x.slot, x.sub): (x.y0, x.y1, x.seam_top, x.seam_bottom) for x in (main[c.col].cells if c.col in main else ())}
            out[c.col] = {f"{x.slot}{x.sub or ''}" for x in c.cells if was.get((x.slot, x.sub)) != (x.y0, x.y1, x.seam_top, x.seam_bottom)}
    return out


def stroke_more_cols(cells, ref, read: dict) -> dict[str, list[int]]:
    """笔画归属的备选里排在 a2 起、`read`（书开了 `alt_pick_k` ＋ `alt_pick_swap` 已会读的 {份: 列}）没包括的列：{份: [列]}。
    只收 align_ref 出了草稿的（`alt_more`）。书没开挑路时也读它们：不然本来就给每列另出一份备选的书，笔画归属永远轮不到。"""
    out = {}
    for aid, mo in (getattr(ref, "alt_more", None) or {}).items():
        mine = stroke_alt_cols(cells, aid)
        cols = [c for c in mo.cand if c in mine and c not in read.get(aid, ())]
        if cols:
            out[aid] = cols
    return out


def stroke_ref_cols(cells, alt_id=None) -> dict[int, dict[str, str]]:
    """同上，出表时挪过的每一格都按整理本字比过「像不像」的列（row_segment `ALT_STROKE_REF`）→ {格号: 那个字}。"""
    out = {}
    for c in getattr(cells, "alt_columns", None) or []:
        for f in getattr(c, "flags", None) or []:
            if alt_id_of(c) == want_alt_id(alt_id, c.col) and str(f).startswith("stroke_ref："):
                out[c.col] = dict(x.split("=", 1) for x in str(f).split("：", 1)[1].split(","))
    return out


def _stroke_ref_ok(said: dict[str, str] | None, ref_main, col: int, hits_main: set[str], hits_alt: set[str]) -> bool:
    """字没多认对一个、但挪过的格改后更像整理本那个字：出表时比的字，本遍对位给同一格配的还是它，且原来相合的一个不少。
    少一横的字常常照样认对，数相合的字看不出差别，靠这条。"""
    if not said or not hits_main <= hits_alt:
        return False
    now = {f"{r.slot}{r.sub or ''}": r.align_char for r in getattr(ref_main, "chars", None) or [] if r.col == col}
    return all(now.get(k) == ch for k, ch in said.items())


def _stroke_gain(moved: set[str], hits_main: set[str], hits_alt: set[str]) -> bool:
    """只挪了一道横的备选：挪过界线的格里至少多一个和整理本相合，且原来相合的一个不少。
    别的格相合与否变了是对位、识字的起伏，不是切法的，不作数。"""
    return hits_main <= hits_alt and any(i.rsplit(":", 1)[-1] in moved for i in hits_alt - hits_main)


def _stroke_ruling_kept(r, moved: set[str], said: dict[str, str] | None) -> bool:
    """只挪一道横的列：主切法这格的人裁换过去还在不在（`keep_unmoved` 会照抄）。没挪过的格在；挪过的格，裁的字正是出表时比的整理本字也在——
    格还是那一格，只是把少的那道横补回来（后漢書 17:5:8:18 裁「三」，主切法缺顶横，补上后框高了一截，裁定按框对不上）。"""
    key = f"{r.slot}{r.sub or ''}"
    return key not in moved or bool(r.char) and (said or {}).get(key) == r.char


def keep_unmoved(res: PageAdmit, main: PageAdmit, cols: dict[int, set[str]], refs: dict[int, dict[str, str]] | None = None) -> int:
    """选中了「只挪一道横」的备选的列（`cols`：列 → 挪过界线的格号）：没挪过的格照抄主切法那遍的结果。切法没给它添证据也没减证据，
    而备选那遍少读几样（生僻字候选等），会把原来放行的邻格白白退回待审。就地改 `res`，→ 放行数的变化。
    挪过的格只照抄人裁（`refs`＝`stroke_ref_cols`，见 `_stroke_ruling_kept`），备选那遍自己认到人裁的不动。"""
    d = 0
    for col in res.columns:
        cm = main.column(col.col)
        if col.col not in cols or cm is None:
            continue
        was = {r.id: r for r in cm.chars}
        for i, r in enumerate(col.chars):
            m = was.get(r.id)
            if m is not None and (f"{r.slot}{r.sub or ''}" not in cols[col.col] or m.admit and _is_human(m) and not _is_human(r)
                                  and _stroke_ruling_kept(m, cols[col.col], (refs or {}).get(col.col))):
                d += int(m.admit) - int(r.admit)
                cloned = m.model_copy(deep=True)            # 后面还有几道会就地改放行，不能连主切法那遍一起改
                from . import admit_score as _score
                _score.rebind_base(m, cloned)
                col.chars[i] = cloned
    return d


def _on_blank(main_col, alt_col) -> list[str]:
    """模型出的字格里，高度一半以上落在主切法判为空白（`kind == "blank"`）的地方的格号。空白用的是现行那条线
    （row_segment 的 `min_ink_ratio` ＋ 压着版框的 `frame_line`），不另立阈值：只看墨量拦不住压着下版框的空格（全上古文 002:81:6）。"""
    blanks = [(b.y0, b.y1) for b in (getattr(main_col, "cells", None) or []) if b.kind == "blank"]
    return [f"{c.slot}{c.sub or ''}" for c in (getattr(alt_col, "cells", None) or []) if c.kind != "blank"
            and 2 * sum(max(0.0, min(c.y1, y1) - max(c.y0, y0)) for y0, y1 in blanks) >= c.y1 - c.y0 > 0]


def _coord_lib_hits(ref, col: int, gm) -> set[str]:
    """一列里坐标对位字（`align_ref.coord`）正好是字形库首位候选的格 id。"""
    want = {r.id: r.ref_char for r in (getattr(ref, "coord", None) or []) if r.col == col and r.ref_char}
    return {m.id for c in (getattr(gm, "columns", None) or []) if c.col == col for m in (getattr(c, "chars", None) or [])
            if m.id in want and getattr(m, "candidates", None) and m.candidates[0][0] == want[m.id]}


def _ref_hits(ref, col: int, gm, by_coord: bool) -> set[str]:
    """裁模型切法时算「和整理本相合」的格 id：逐字对齐的页数 equal，坐标对位的页数「坐标字＝字形库首位」。"""
    if by_coord:
        return _coord_lib_hits(ref, col, gm)
    return {r.id for r in (getattr(ref, "chars", None) or []) if r.col == col and r.align_op == "equal"}


def _by_coord(ref_alt, col: int) -> bool:
    """坐标对位的页：备选草稿这一列没有逐字对齐，只有坐标字。不分行参照（`ref_kind == "text"`）的页没有坐标字，永远不算。"""
    return getattr(ref_alt, "ref_kind", None) != "text" and not any(r.col == col for r in (getattr(ref_alt, "chars", None) or []))


#: 整理本列字数签名（`PageAlignRef.col_ref_len`）可信来源；其余（退回原因、空说明等）一律不参评。
_TRUSTED_REF_LEN_SRCS = frozenset({"coord", "coord_dp", "coord_pair", "col_short", "col_empty"})


def _is_full_ref_sig(crl) -> bool:
    """`ColRefLen` 是否具备完整的 `(n_c, n_a, n_b)` 结构签名（L1 优先判据前置条件）。"""
    return (crl is not None
            and getattr(crl, "n_c", None) is not None
            and getattr(crl, "n_a", None) is not None
            and getattr(crl, "n_b", None) is not None)


def _lookup_crl(col_ref_lens, col: int):
    if not col_ref_lens:
        return None
    crl = col_ref_lens.get(str(col))
    return crl if crl is not None else col_ref_lens.get(col)


def _sig_eligible_crl(col: int, ref_main, ref_alt=None, col_ref_lens=None):
    """取该列可用于结构签名比对的可信 `ColRefLen`；参照缺失、来源不可信、整页行偏移或主备 `line` 不一致时返回 None。"""
    src_map = col_ref_lens if col_ref_lens is not None else (getattr(ref_main, "col_ref_len", None) or {})
    crl = _lookup_crl(src_map, col)
    if crl is None or getattr(crl, "n", None) is None or getattr(crl, "src", "") not in _TRUSTED_REF_LEN_SRCS:
        return None
    if "行偏移" in (getattr(ref_main, "coord_note", "") or ""):
        return None
    crl_alt = _lookup_crl(getattr(ref_alt, "col_ref_len", None), col) if ref_alt is not None else None
    if (crl_alt is not None and getattr(crl_alt, "src", "") in _TRUSTED_REF_LEN_SRCS
            and getattr(crl_alt, "line", None) is not None and getattr(crl, "line", None) is not None
            and crl_alt.line != crl.line):
        return None
    return crl


def _count_sig_items(items) -> tuple[int, int, int]:
    """按 `(n_c, n_a, n_b)` 计数非排除、非 blank 的格；`sub=='a'` 或 `kind=='jiazhu_solo'` 计入 `n_a`。"""
    n_c = n_a = n_b = 0
    for r in items:
        if "excluded" in (getattr(r, "evidence", None) or {}):
            continue
        kind = getattr(r, "kind", None)
        if kind == "blank":
            continue
        sub = getattr(r, "sub", None)
        if sub == "a" or kind == "jiazhu_solo":
            n_a += 1
        elif sub == "b":
            n_b += 1
        else:
            n_c += 1
    return n_c, n_a, n_b


def _sig_dist_from_counts(n_c: int, n_a: int, n_b: int, crl) -> tuple[int, int, int]:
    """由 `(n_c, n_a, n_b)` 与 `ColRefLen` 算 `(d_tot, d_c + d_side, d_side)`；(0, 0, 0)＝完全吻合。"""
    n_tot = n_c + n_a + n_b
    d_tot = abs(n_tot - crl.n)
    d_c = 0 if crl.n_c is None else abs(n_c - crl.n_c)
    d_a = 0 if crl.n_a is None else abs(n_a - crl.n_a)
    d_b = 0 if crl.n_b is None else abs(n_b - crl.n_b)
    d_side = d_a + d_b
    return (d_tot, d_c + d_side, d_side)


def _alt_sig_dist(adm: PageAdmit, col: int, aid: str, cells, crl) -> tuple[int, int, int]:
    """备选 `(col, aid)` 相对 `crl` 的结构失配三元组：优先用 `cells` 中对应备选列的 `CellRec`（含 `blank`/`jiazhu_solo` 分类，
    并扣除 `adm` 中标记 `excluded` 的同格位），取不到备选列时退回 `adm.column(col).chars`。"""
    c = adm.column(col)
    ac = alt_col(getattr(cells, "alt_columns", None), col, aid) if cells is not None else None
    ac_cells = getattr(ac, "cells", None) if ac is not None else None
    if ac_cells:
        ex_keys = {
            (getattr(r, "slot", None), getattr(r, "sub", None) or "")
            for r in (c.chars if c else ())
            if "excluded" in (getattr(r, "evidence", None) or {})
        }
        items = ([x for x in ac_cells if (getattr(x, "slot", None), getattr(x, "sub", None) or "") not in ex_keys]
                 if ex_keys else ac_cells)
    else:
        items = c.chars if c else ()
    return _sig_dist_from_counts(*_count_sig_items(items), crl)


def _ref_sig_dist(adm: PageAdmit, col: int, ref_main, ref_alt=None) -> tuple[int, int, int] | None:
    """本列格结构与整理本 `col_ref_len` 签名（n, n_c, n_a, n_b）的单调失配三元组 `(d_tot, d_c + d_side, d_side)`；
    (0, 0, 0)＝完全吻合。参照缺失、来源不可信、整页行偏移或主备 `line` 不一致时返回 None（退回旧判据）。"""
    crl = _sig_eligible_crl(col, ref_main, ref_alt)
    if crl is None:
        return None
    c = adm.column(col)
    return _sig_dist_from_counts(*_count_sig_items(c.chars if c else ()), crl)


def _model_col_wins(main: PageAdmit, alt: PageAdmit, col: int, ref_main, ref_alt, lib_main=None, lib_alt=None) -> bool:
    """两路切法（像素算法、整列切分模型）一处裁决：和整理本逐字相合（`align_op == equal`）的字多的赢；一样多时，
    若 `ref_main.col_ref_len` 有可信结构签名则比结构失配距离（小的赢），否则或再一样时没对上的格少的赢；还一样就用像素算法。
    模型那份相合的不到 `ALT_MODEL_EQ_SHARE` 时整理本作不了证，不换。
    坐标对位的页（备选草稿只有坐标字、没有逐字对齐，后汉书）两份都改数「坐标字＝字形库首位」的格（`lib_*` 是两份的 glyph_match）：
    坐标字只看格的位置，切错了照样有字，要字形库认出来是同一个字才算相合。
    不看待审数、墨高、首格高：那几道门槛是给只会劈字并字的旧备选设的，「只漏一字」「只多一空格」过不了
    （全上古文 001、脉经 1、2 共 46 列离线试算：旧门槛换 11 列、错换 1；本规则换 30 列、没有把切对的换成切错的）。"""
    def score(adm, ref, lib):
        c = adm.column(col)
        n = sum(1 for r in (c.chars if c else []) if "excluded" not in r.evidence)
        e = len(_ref_hits(ref, col, lib, by_coord))
        return e, e - n, n
    by_coord = _by_coord(ref_alt, col)
    em, dm, _ = score(main, ref_main, lib_main)
    ea, da, na = score(alt, ref_alt, lib_alt)
    if na <= 0 or ea < ALT_MODEL_EQ_SHARE * na:
        return False
    if ea == em:
        sm = _ref_sig_dist(main, col, ref_main, ref_alt)
        sa = _ref_sig_dist(alt, col, ref_main, ref_alt)
        if sm is not None and sa is not None:
            crl = (getattr(ref_main, "col_ref_len", None) or {}).get(str(col))
            if _is_full_ref_sig(crl):
                # 完整 (n_c, n_a, n_b) 在手时 L1 距离 >= d_tot，先比 L1 可在侧别反转且两边各差 1 字时救回完整备选（如三史 7/7 side_flip 列）
                return (ea, -sa[1], -sa[0], -sa[2], da) > (em, -sm[1], -sm[0], -sm[2], dm)
            return (ea, -sa[0], -sa[1], -sa[2], da) > (em, -sm[0], -sm[1], -sm[2], dm)
    return (ea, da) > (em, dm)


#: 主切法人裁格与备选格算「同一格」的框重合
MODEL_HUMAN_IOU = 0.5


#: 模型那份的字格墨占比低于这个＝没墨的格。就是全管线的空格判定线 `min_ink_ratio`（row_segment、cell_shrink 同值），不另起阈值
MODEL_BLANK_INK = 0.01


def _phantom_cells(chars_alt, col: int) -> list[str]:
    """模型切法里没有墨的字格（切在空白上，脉经 01:54:6 夹注下方多出两格）。列尾空位、文中空格不会误中：那些要么是
    `blank` 格（不是字格），要么模型根本不出格；这里只看说自己是字、框里却没墨的格（字块图上量的 `ink_ratio`）。"""
    cc = next((c for c in (getattr(chars_alt, "columns", None) or []) if c.col == col), None)
    return [r.id for r in (cc.chars if cc else []) if getattr(r, "cell_type", None) == "char"
            and getattr(r, "ink_ratio", None) is not None and r.ink_ratio < MODEL_BLANK_INK]


def _dropped_cells(chars_main, chars_alt, col: int) -> list[str]:
    """主切法有墨的字格里，一半以上高度没有被模型那份的字格（合起来）盖住的格 id：换过去这块墨就没人认了。"""
    def rows(chars):
        cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
        return [(r.id, r.bbox_page[1], r.bbox_page[3]) for r in (cc.chars if cc else [])
                if getattr(r, "cell_type", None) == "char" and getattr(r, "bbox_page", None)
                and (getattr(r, "ink_ratio", None) is None or r.ink_ratio >= MODEL_BLANK_INK)]
    spans: list[list[float]] = []
    for _i, y0, y1 in sorted(rows(chars_alt), key=lambda r: r[1]):
        if spans and y0 <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], y1)
        else:
            spans.append([y0, y1])
    return [i for i, y0, y1 in rows(chars_main) if 2 * sum(max(0.0, min(y1, b) - max(y0, a)) for a, b in spans) < y1 - y0]


def _between(chars_main, chars_alt, col: int) -> set[str]:
    """主切法里上面、下面都还有模型字格的格 id（中线在模型头尾两个字格之间）。"""
    a, b = ([(r.id, r.bbox_page[1], r.bbox_page[3]) for c in (getattr(ch, "columns", None) or []) if c.col == col for r in c.chars
             if getattr(r, "cell_type", None) == "char" and getattr(r, "bbox_page", None)] for ch in (chars_main, chars_alt))
    if not b:
        return set()
    top, bot = min(y1 for _i, _y, y1 in b), max(y0 for _i, y0, _y in b)
    return {i for i, y0, y1 in a if top < (y0 + y1) / 2 < bot}


def _same_cut(chars_main, chars_alt, col: int) -> bool:
    """两份切法这一列切的是同一批字：字格一样多，且每格都有自己那一格框重合 ≥ `MODEL_HUMAN_IOU`（一对一，不看格号）。
    边线差几个像素不算两种切法，换过去只会让框变了的格重新退审。取不到框当不一样。"""
    a, b = ([r.bbox_page for c in (getattr(ch, "columns", None) or []) if c.col == col for r in c.chars
             if getattr(r, "cell_type", None) == "char" and getattr(r, "bbox_page", None)] for ch in (chars_main, chars_alt))
    if not a or len(a) != len(b):
        return False
    hit = [[j for j, y in enumerate(b) if _iou(x, y) >= MODEL_HUMAN_IOU] for x in a]
    return all(len(h) == 1 for h in hit) and len({h[0] for h in hit}) == len(b)


def _loose_cells(main: PageAdmit, alt: PageAdmit, col: int, ref_main, ref_alt) -> list[str]:
    """现行这一列每个字格都对上了整理本的一个字（一字一格，`equal`／`replace` 都算），模型那份反而有没对上的字格 → 那些格 id：
    多出来的是劈开的字或版框线（全上古文 008:72:1 府劈两格、008:89:13 与 008:167:7 压着下版框），别处多认对一个字也不该换。
    现行自己就有没对上的格时不管（那正是要换的列）。"""
    def loose(adm, ref):
        ok = {r.id for r in (getattr(ref, "chars", None) or []) if r.col == col and r.align_op in ("equal", "replace")}
        c = adm.column(col)
        ids = [r.id for r in (c.chars if c else []) if "excluded" not in r.evidence]
        return ids, [i for i in ids if i not in ok]
    ids, open_main = loose(main, ref_main)
    return [] if not ids or open_main else loose(alt, ref_alt)[1]


def _swallowed_cells(chars_main, chars_alt, col: int, hits: set[str]) -> list[str]:
    """模型把现行已和整理本相合的两个字格并进同一格的（现行格 id）：并掉一个对的字，别处多对一个就会打平，再按「格少的赢」换错
    （全上古文 020:155:12 列尾「者一」）。格框一半以上落在模型那一格里才算并进去。"""
    def rows(chars):
        cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
        return [r for r in (cc.chars if cc else []) if getattr(r, "cell_type", None) == "char" and getattr(r, "bbox_page", None)]

    def inside(b, a) -> bool:
        w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
        return w > 0 and h > 0 and 2 * w * h >= (b[2] - b[0]) * (b[3] - b[1])
    ms = [r for r in rows(chars_main) if r.id in hits]
    out = []
    for r in rows(chars_alt):
        got = [m.id for m in ms if inside(m.bbox_page, r.bbox_page)]
        if len(got) > 1:
            out += got
    return out


def _is_human(r) -> bool:
    return r.provenance == "human" or r.channel == "human"


def _boxes(chars, col: int) -> dict:
    cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
    return {(r.slot, getattr(r, "sub", None) or ""): r.bbox_page for r in (cc.chars if cc else []) if getattr(r, "bbox_page", None)}


def _iou(a, b) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h)


#: 人对「这格是什么」下的裁定里不带字的几种（排除名单 reason）：换切法后要原样落住。切坏／裁坏不在内：那是请重切的，见 `model_marks_pass`
_NOCHAR_MARKS = frozenset({"not_a_char", "figure", "damaged", "unrec"})


def _mark(r) -> tuple[str, str]:
    """排除名单上的格 → (来源, 理由)；不在名单上给两个空串。"""
    origin, _, reason = str((r.evidence or {}).get("excluded") or "").partition(":")
    return origin, reason


def _is_nochar(r) -> bool:
    origin, reason = _mark(r)
    return origin == "human" and reason in _NOCHAR_MARKS


def _human_lost(main: PageAdmit, alt: PageAdmit, col: int, chars_main, chars_alt) -> list[str]:
    """换成模型切法会丢的人裁格（主切法那份的格 id）：备选那列里要有框重合 ≥ `MODEL_HUMAN_IOU` 的格，且那格也是人裁放行、字相同；
    人判非字／图形／残损／认不出的格，要有框重合的格带同一条裁定，「非字」另许备选在那里根本不出字格（裁定已经兑现）。
    取不到框就当丢了（不换）。"""
    cm, ca = main.column(col), alt.column(col)
    rows = cm.chars if cm else []
    hs = [r for r in rows if r.admit and r.char and _is_human(r)]
    marks = [r for r in rows if _is_nochar(r)]
    if not hs and not marks:
        return []

    bm, ba = _boxes(chars_main, col), _boxes(chars_alt, col)
    alts = [(ba[k], r) for r in (ca.chars if ca else []) if (k := (r.slot, r.sub or "")) in ba]
    out = []
    for r in hs:
        b = bm.get((r.slot, r.sub or ""))
        if b is None or not any(_iou(b, b2) >= MODEL_HUMAN_IOU and r2.admit and _is_human(r2) and r2.char == r.char
                                for b2, r2 in alts):
            out.append(r.id)
    chars = [r.bbox_page for c in (getattr(chars_alt, "columns", None) or []) if c.col == col for r in c.chars
             if getattr(r, "bbox_page", None) and getattr(r, "cell_type", "char") == "char"]
    for r in marks:
        b = bm.get((r.slot, r.sub or ""))
        if b is not None and (any(_iou(b, b2) >= MODEL_HUMAN_IOU and _mark(r2) == _mark(r) for b2, r2 in alts)
                              or (_mark(r)[1] == "not_a_char" and not any(_overlap(b, b2) >= MODEL_HUMAN_IOU for b2 in chars))):
            continue
        out.append(r.id)
    return out


def _overlap(a, b) -> float:
    """两框相交占较小那框的比例。"""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))


def model_marks_pass(ctx, page: int, res: PageAdmit, cols, main: PageAdmit, chars_main, chars_alt) -> tuple[int, int]:
    """选定模型切法的列（`cols`）里，把排除名单上按格号记的标记接到新格上。→ (放行降为待审的格数, 从排除放回待审的格数)。
    ①主切法里人标过切坏／裁坏的格：本来就是请重切的，不挡换列；换后与它相交最多的新格（没有相交的取最近的）送待审复核，
      `evidence.recut_mark` 记原格号、理由和人当时给的字，不静默丢掉。新格已是人裁的不动。
    ②新切法的格只因**格号相同**挂上排除标记、框却对不上原来那格（重合 < `ALT_INHERIT_IOU`，非字类 < `MODEL_HUMAN_IOU`）：
      标记说的不是它，放回待审，免得好字被静默排除。"""
    from ..products.alt_inherit import ALT_INHERIT_IOU
    from .seed_admit_common import _demote
    n_demoted = n_back = 0
    notes = []

    def review(r):
        nonlocal n_demoted
        if r.admit:
            _demote(r, "recut_mark")
            r.admit, r.channel, r.provenance = False, None, ""
            n_demoted += 1
        r.doubts = list(dict.fromkeys(list(r.doubts or []) + ["seg_defect"]))

    for col in res.columns:
        if col.col not in cols:
            continue
        bm, ba = _boxes(chars_main, col.col), _boxes(chars_alt, col.col)
        cm = main.column(col.col)
        old = [r for r in (cm.chars if cm else []) if _mark(r)[1]]
        new = [(ba[k], r) for r in (col.chars or []) if (k := (r.slot, r.sub or "")) in ba]
        for b, r in new:
            m = _mark(r)
            if not m[1]:
                continue
            need = MODEL_HUMAN_IOU if m[1] in _NOCHAR_MARKS else ALT_INHERIT_IOU
            if any(_mark(o) == m and (k := (o.slot, o.sub or "")) in bm and _iou(b, bm[k]) >= need for o in old):
                continue
            r.evidence = {**{k: v for k, v in r.evidence.items() if k not in ("excluded", "damaged", "guess", "human_char")},
                          "mark_by_key_only": ":".join(m)}
            r.doubts = [d for d in r.doubts or [] if d != "excluded"]
            r.char = None
            review(r)
            n_back += 1
            notes.append(f"{r.id} 只是格号相同（{':'.join(m)}），放回待审")
        for o in old:
            b = bm.get((o.slot, o.sub or ""))
            if _mark(o)[0] == "gate" or _mark(o)[1] in _NOCHAR_MARKS or b is None or not new:   # 机器闸标的随新框重判，不搬
                continue
            settled = lambda r: _is_human(r) or "excluded" in (r.evidence or {})  # noqa: E731  已有人裁，或框没变、标记照旧挂着
            over, hit = max(((_overlap(b, b2), r) for b2, r in new), key=lambda x: x[0])
            if over <= 0:
                hit = min(((abs(b[1] + b[3] - b2[1] - b2[3]), i, r) for i, (b2, r) in enumerate(new) if not settled(r)), default=(0, 0, None))[2]
            if hit is None or settled(hit):
                if hit is None:
                    notes.append(f"{o.id}（{':'.join(_mark(o))}）新切法里没有可接的格")
                continue
            rec = {"id": o.id, "excluded": ":".join(_mark(o))}
            if hc := (o.evidence or {}).get("human_char"):
                rec["human_char"] = hc
            hit.evidence = {**(hit.evidence or {}), "recut_mark": [*(hit.evidence or {}).get("recut_mark", []), rec]}
            review(hit)
            notes.append(f"{o.id}（{rec['excluded']}）→ {hit.id}")
    if notes:
        ctx.log(f"seed_admit p{page}: 模型切法列上的切坏／排除标记 {len(notes)} 处接到新格送审：{'；'.join(notes)}")
    return n_demoted, n_back


#: 沿用主切法放行时，库里本字与候选第二位的分差下限（不要求次位在 `pair_kind` 表里）：小于它两字难分，留待审（CV0 12-26 定「近似对分差够」）。
#: **0.005 是暂定值，依据康熙那边量的 `ref_only_probe` `<0.005` 档，没在三国志、后汉书上量过**（CV4 12-26）；换书量过再改。
ALT_INHERIT_MIN_GAP = 0.005


def _inherit_unsafe(m, r, mr=None) -> str | None:
    """`model_ref_only_pass` 沿用主切法放行前的拦：返回拦下的原因，None＝可沿用。**查不到值一律当「没查到」、不当「没问题」**（CV0 12-26）。
    ①备选那遍没有这一格的库匹配记录（`m` 为 None）：没查到；
    ②自证：库首位候选的刻例号（`cand_id`，没有再用 `matched_id`）就是本格自己（备选格号与主切法那格 `mr.id` 都比，口径同 `_is_self`）；
      两个刻例号都没有＝没查到（`no_self_check`），不沿用；
    ③库候选首位不是本字（傳／傅这类）：没查到首位就当没查到；
    ④库候选第二位与本字是同义异体对（`pair_kind`＝V）：两字难分；第二位（任何字，**不要求在 `pair_kind` 表里**：曰／日、天／夭 不在表里）与首位的分差小于
      `ALT_INHERIT_MIN_GAP`：难分。**分差直接用 `m.candidates` 算**（`evidence.ref_only_probe` 要到后面的 `ref_only_form_pass` 才写，这里读不到）；
    ⑤字组裁决：备选那遍或主切法那格任一为 review 就不沿用。"""
    if m is None:
        return "no_lib"
    from ..pair_kind import V, pair_kind
    from .admit_risks import _top_cand_id
    from .char_decide_reasons import _is_self
    cid = _top_cand_id({"cand_id": getattr(m, "cand_id", None), "cand_ids": None}) or getattr(m, "matched_id", None)
    if not cid:
        return "no_self_check"
    if _is_self(r.id, cid) or (mr is not None and _is_self(mr.id, cid)):
        return "self"
    cands = getattr(m, "candidates", None) or []
    if not cands or cands[0][0] != r.char:
        return "top1"
    if len(cands) > 1 and cands[1][0] != r.char:
        if pair_kind(r.char, cands[1][0]) == V:
            return "variant_pair"
        if float(cands[0][1]) - float(cands[1][1]) < ALT_INHERIT_MIN_GAP:
            return "near_gap"          # 不要求次位在 pair_kind 表里：曰／日、天／夭 不在表里，差 0.0021、0.0046（三国志 05:74:2:3、后汉书／史 11:101:4:3）
    for rec in (r, mr):
        if ((getattr(rec, "evidence", None) or {}).get("group") or {}).get("decision") == "review":
            return "group_review"
    return None


def model_ref_only_pass(ctx, page: int, res: PageAdmit, cols, gm_alt, main: PageAdmit, chars_main, chars_alt, glyph_db=None,
                        stroke_cols=(), inherit_cols=()) -> int:
    """选定模型切法的列（`cols`）里，放行没有独立证据的格退回待审。→ 净降级格数（下面「沿用」的格记负）。
    选列看的就是和整理本相合多少，换过来的格再凭整理本放行，是拿同一份证据用两次。算有独立证据的两种：
    ①**框没变**（主切法有框重合 ≥ `ALT_INHERIT_IOU` 的格，且那格在主切法里也放行了同一个字）：不换列它照样放行，换列没给它添证据；
    ②框变了，但字形库命中的刻例（`gm_alt` 的 `matched_id`）就是这个字、来源是人裁、不是本格自己（来源口径 `glyph_signals.origin_of`；
    auto／ai／voided／unknown、没有命中刻例的都不算）。人裁不动。
    只挪了一道横的列（`stroke_cols`）格号没动、是同一格：①不看框，主切法同一格已放行同一个字就算（不会多放行一格）。
    反向（2026-12-26，`alt_cells_first` 缺省开的配套）：备选那遍丢了整理本对位证据、整格落待审的，**框没变**（重合 ≥ `ALT_INHERIT_IOU`）且主切法
    以 `match_ref` 放行同一个字，沿用主切法的放行（`evidence.inherit_main`＝{id, channel}）；主切法走 match_solo／coord_fallback、库命中的刻例是本格自己
    （自证）、库候选第二位与本格字是同义异体对（`pair_kind`＝V，见 `_inherit_unsafe`）的不沿用；人裁、已排除、切坏的不动。
    退回的格同 `alt_noref_pass`：doubt `seg_defect`、`evidence.seg_kind`＝`model_ref_only`；待审原因落已有的码：
    字、整理本、库首位三者一致且分够高的落 lib_unrecognized（细分 doubt_blocked），其余落 seg_defect。"""
    from ..products.alt_inherit import ALT_INHERIT_IOU
    from .char_decide_reasons import _is_self, _origins_for
    from .seed_admit_common import _demote
    lib = {m.id: m for c in (getattr(gm_alt, "columns", None) or []) if c.col in cols for m in (getattr(c, "chars", None) or [])}
    org = _origins_for(glyph_db, {m.matched_id for m in lib.values() if getattr(m, "matched_id", None)})
    hits = []
    n_promoted = 0
    for col in res.columns:
        if col.col not in cols:
            continue
        bm, ba = _boxes(chars_main, col.col), _boxes(chars_alt, col.col)
        cm = main.column(col.col)
        same = [(bm[k], r.char) for r in (cm.chars if cm else []) if r.admit and r.char and (k := (r.slot, r.sub or "")) in bm]
        mrec = [(bm[k], r) for r in (cm.chars if cm else []) if r.admit and r.char and (k := (r.slot, r.sub or "")) in bm]
        for r in col.chars or []:
            if not r.admit and r.char and not _is_human(r) and "excluded" not in (r.evidence or {}) and not (r.evidence or {}).get("seg_kind"):
                if col.col not in inherit_cols:
                    continue                 # 只在「备选格表顶掉了本列算法备选」的列沿用（ALT_CELLS_SWAP_FLAG）；本来就用着模型备选的列不新放
                # 框没变（重合 ≥ ALT_INHERIT_IOU）、主切法放行了同一个字：换列没改这一格，备选那遍丢了整理本对位证据才没放，沿用主切法的放行
                box = ba.get((r.slot, r.sub or ""))
                mr = next((m for b, m in mrec if box is not None and m.char == r.char and m.channel == "match_ref"
                           and _iou(box, b) >= ALT_INHERIT_IOU), None)
                if mr is not None and _inherit_unsafe(lib.get(r.id), r, mr) is None:
                    r.admit, r.channel, r.provenance = True, mr.channel, mr.provenance
                    r.doubts = list(mr.doubts or [])
                    r.evidence = {**(r.evidence or {}), "inherit_main": {"id": mr.id, "channel": mr.channel}}
                    n_promoted += 1
                continue
            if not r.admit or _is_human(r) or "excluded" in (r.evidence or {}):
                continue
            if col.col in stroke_cols and (was := next((x for x in (cm.chars if cm else []) if x.id == r.id), None)) and was.admit and was.char == r.char:
                continue
            box = ba.get((r.slot, r.sub or ""))
            if box is not None and any(ch == r.char and _iou(box, b) >= ALT_INHERIT_IOU for b, ch in same):
                continue
            m = lib.get(r.id)
            mid = getattr(m, "matched_id", None)
            origin = None if not mid else "self" if _is_self(r.id, mid) else org.get(mid, "unknown")
            if origin == "human" and m.char == r.char:
                continue
            _demote(r, "model_ref_only")
            r.evidence = {**(r.evidence or {}), "model_ref_only": {"channel": r.channel, "lib_origin": origin}, "seg_kind": "model_ref_only"}
            r.doubts = list(dict.fromkeys(list(r.doubts or []) + ["seg_defect"]))
            hits.append(f"{r.id}「{r.char}」{r.channel}")
            r.admit, r.channel, r.provenance = False, None, ""
    if hits:
        ctx.log(f"seed_admit p{page}: 模型切法列框变了又没有独立证据的 {len(hits)} 格退回待审：{'；'.join(hits)}")
    if n_promoted:
        ctx.log(f"seed_admit p{page}: 模型切法列框没变、主切法放行同一个字的 {n_promoted} 格沿用放行")
    return len(hits) - n_promoted


def _note_spans(chars, col: int) -> list[tuple[float, float]]:
    """一列雙行小注格（有 sub 的格）的页内 y 范围，按格号并成一段段。"""
    cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
    ys = sorted((r.bbox_page[1], r.bbox_page[3]) for r in (cc.chars if cc else [])
                if getattr(r, "sub", None) and getattr(r, "bbox_page", None))
    out: list[list[float]] = []
    for y0, y1 in ys:
        if out and y0 <= out[-1][1]:
            out[-1][1] = max(out[-1][1], y1)
        else:
            out.append([y0, y1])
    return [(a, b) for a, b in out]


def _note_region_ok(main: PageAdmit, alt: PageAdmit, col: int, ref_main, ref_alt, chars_main, chars_alt) -> bool:
    """`alt_note_region`：备选有小注格、主切法在小注范围里放行的字备选也放行，小注范围外待审不多、冲突不多。"""
    spans = _note_spans(chars_alt, col)
    if not spans:
        return False

    def inside(chars, rec_ok):
        cc = next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
        keys = set()
        for r in (cc.chars if cc else []):
            bb = getattr(r, "bbox_page", None)
            if bb and rec_ok(r) and any(a <= (bb[1] + bb[3]) / 2 <= b for a, b in spans):
                keys.add((r.slot, getattr(r, "sub", None) or ""))
        return keys
    in_main = inside(chars_main, lambda r: True)
    if any(sub for _s, sub in in_main):  # 主切法在这里已认出小注：不是「并成大字」那种错，照常比
        return False
    in_alt = inside(chars_alt, lambda r: getattr(r, "sub", None))
    cm, ca = main.column(col), alt.column(col)
    if not in_main or cm is None or ca is None:
        return False
    from collections import Counter
    got_m = Counter(r.char for r in cm.chars if r.admit and (r.slot, r.sub or "") in in_main)
    got_a = Counter(r.char for r in ca.chars if r.admit and (r.slot, r.sub or "") in in_alt)
    if got_m - got_a:                    # 主切法在小注范围里放出的字，备选那份也得放出来
        return False

    return _outside_not_worse(main, alt, col, ref_main, ref_alt, in_main, in_alt)


def _outside_not_worse(main: PageAdmit, alt: PageAdmit, col: int, ref_main, ref_alt, in_main, in_alt) -> bool:
    """两遍各去掉换切的那段格，其余格备选那遍待审不多、与坐标字冲突不多。"""
    def outside(adm, ref, skip):
        coord = {(r.slot, r.sub or ""): r.ref_char for r in (getattr(ref, "coord", None) or []) if r.col == col}
        rv = cf = 0
        for r in adm.column(col).chars:
            if (r.slot, r.sub or "") in skip or "excluded" in r.evidence:
                continue
            if not r.admit:
                rv += 0 if _held(r) else 1
            elif coord.get((r.slot, r.sub or "")) and r.char != coord[(r.slot, r.sub or "")]:
                cf += 1
        return rv, cf
    rm, km = outside(main, ref_main, in_main)
    ra, ka = outside(alt, ref_alt, in_alt)
    return ra <= rm and ka <= km


def _big_region_ok(main: PageAdmit, alt: PageAdmit, col: int, ref_main, ref_alt, chars_main, chars_alt) -> bool:
    """`alt_note_region` 反方向：主切法把一个大字劈成了 a/b 小注（左右结构的「脉」劈成「永」「月」，两半常常也是字、照样放行），
    备选同一处是一个大字格。备选那些大字格全放行、其余格不更差，就换（脉经 01 41:1、39:6）。"""
    def cols(chars):
        return next((c for c in (getattr(chars, "columns", None) or []) if c.col == col), None)
    cm_, ca_ = cols(chars_main), cols(chars_alt)
    cm, ca = main.column(col), alt.column(col)
    if cm_ is None or ca_ is None or cm is None or ca is None:
        return False
    pairs: dict[int, list] = {}
    for r in cm_.chars:
        if getattr(r, "sub", None) and getattr(r, "bbox_page", None):
            pairs.setdefault(r.slot, []).append(r)
    bigs = [r for r in ca_.chars if not getattr(r, "sub", None) and getattr(r, "bbox_page", None) and r.slot >= 1]
    in_main, in_alt = set(), set()
    for slot, rs in pairs.items():
        if {getattr(r, "sub", None) for r in rs} != {"a", "b"}:
            continue
        y0, y1 = min(r.bbox_page[1] for r in rs), max(r.bbox_page[3] for r in rs)
        for b in bigs:
            ov = min(y1, b.bbox_page[3]) - max(y0, b.bbox_page[1])
            if ov > 0.7 * (y1 - y0) and ov > 0.7 * (b.bbox_page[3] - b.bbox_page[1]):
                in_main |= {(slot, r.sub) for r in rs}
                in_alt.add((b.slot, ""))
    if not in_alt:
        return False
    if not all(r.admit for r in ca.chars if (r.slot, r.sub or "") in in_alt):
        return False
    return _outside_not_worse(main, alt, col, ref_main, ref_alt, in_main, in_alt)


def _same_box_conflicts(main: PageAdmit, alt: PageAdmit, col: int, same_ids) -> int:
    """`alt_inherit_rare` 的护栏：两遍里框重合的同号格（同一个字）都放行、字却不同的格数。
    备选那份的框同一个字却放出另一个字（切在邻字的笔画上，如 18:1:14 在→任），整列不换。"""
    cm, ca = main.column(col), alt.column(col)
    if cm is None or ca is None:
        return 0
    m = {r.id: r for r in cm.chars if r.admit and r.char}
    return sum(1 for r in ca.chars if r.id in same_ids and r.admit and r.char and r.id in m and m[r.id].char != r.char)


#: `alt_slot_guard`：备选格号比主切法同位置格号**大**的格至少这么多、且错位从列头开始（最小的错位格号 ≤ `ALT_SHIFT_HEAD`），
#: 才算整列错位（备选列头多出一格——版框上沿墨——后面格号整体后挪）。脉经第 2 册 cv0.10.5 错放包：23:10 36 格、
#: 14:7、23:6、24:3 都是从第 2 格起错位；列中段才开始错位的（备选把一个字劈成两格或并两字：75:3、69:5 备选读对，
#: 21:9、10:6 表本身不对，由修表解决）不拦。偏小（备选少切头部格）、少量偏移也不拦。
ALT_SHIFT_MIN = 10


ALT_SHIFT_HEAD = 2


def shifted_alt_cols(cells, cols, overlap_min: float = 0.5, shift_min: int = ALT_SHIFT_MIN,
                     head_max: int = ALT_SHIFT_HEAD, alt_id=None) -> set[int]:
    """`alt_slot_guard`：备选列头多出一格、整列格号后挪的列。
    按页内一维 y 位置把备选格与主切法格配对（重叠 ≥ 较矮那格的 `overlap_min`）；备选格号（slot，不看 a/b）**大于**配到的主切法最小格号、
    且不在配到的格号里的格有 ≥ `shift_min` 个，并且这些错位格里最小的备选格号 ≤ `head_max`（错位从列头开始），这一列算错位：
    整列 id 与主切法对不上，match_ref 照 id 放行（脉经 2:23:10）。主切法一格、备选并排 a/b 小注（同 slot）不算；
    备选格号偏小、少量偏移、列中段才开始的错位（备选劈字／并字，格号只在局部后挪）不算。
    `alt_id`（一个串或 `{列: alt_id}`，缺省 a1）：一列多份备选（`alt_k`）时只看这一份，a2／a3 的错位不连带 a1（按 (列, alt_id) 分开认）。
    模型切的备选列（`origin == "model"`）不查：它的 glyph_match／align_ref 按自己的格重算、id 自洽，格号后挪正是因为现行列头
    多切或漏切（后汉书 22:223:1、全上古文 020:39:13）；换列时另有 `_human_lost`、`model_ref_only_pass` 两道（CV4 12-23）。
    `cells`＝`PageCells`；取不到格就返回空（不拦）。"""
    if cells is None:
        return set()
    main = {c.col: c for c in (getattr(cells, "columns", None) or [])}
    out: set[int] = set()
    for ac in getattr(cells, "alt_columns", None) or []:
        if ac.col not in cols or ac.col not in main or alt_id_of(ac) != want_alt_id(alt_id, ac.col):
            continue
        if getattr(ac, "origin", None) == "model":
            continue
        ms = [(float(x.y0), float(x.y1), x.slot) for x in main[ac.col].cells
              if getattr(x, "y0", None) is not None and getattr(x, "y1", None) is not None]
        bad: list[int] = []
        for a in ac.cells:
            if getattr(a, "y0", None) is None or getattr(a, "y1", None) is None:
                continue
            a0, a1 = float(a.y0), float(a.y1)
            slots = sorted({sl for m0, m1, sl in ms
                            if min(a1, m1) - max(a0, m0) >= overlap_min * min(a1 - a0, m1 - m0) > 0})
            if slots and a.slot not in slots and a.slot > slots[0]:
                bad.append(a.slot)
        if len(bad) >= shift_min and min(bad) <= head_max:
            out.add(ac.col)
    return out


def _pick_alt_cols(cand, main: PageAdmit, alt: PageAdmit, ref_main, ref_alt, chars_main, chars_alt,
                   require_matched: bool = False, backed_gain: int = 0, note_region: bool = False,
                   same_ids=None, trace: "list | None" = None, skip_held: bool = False,
                   model_cols=None, libs=(None, None), stroke_cols=None, stroke_refs=None) -> list[int]:
    """逐列比两遍准入（错格闸已在 align_ref 剔过候选）：待审少 ≥ `ALT_ADMIT_MIN_GAIN`；与坐标字冲突的放行格不多；
    正文整字格墨高一致（够 `ALT_CV_MIN_CELLS` 格才比）；`ALT_REQUIRE_BACKED` 时有字形背书的放行格也不能少；
    备选首格不能过高（`ALT_FIRST_CELL_MAX`）。
    `model_cols` 里的列（模型切的备选）不走上面这些门槛，只按 `_model_col_wins` 裁；两份切的是同一批字就不换（`_same_cut`）；且不许在现行空白处出字格（`_on_blank`）、
    不许有没墨的字格（`_phantom_cells`）、
    人裁格一个都不许丢（`_human_lost`）。不许把现行已相合的两个字并成一格（`_swallowed_cells`）；
    不许漏掉现行有墨的格（`_dropped_cells`：坐标对位的页一格都不许漏，逐字对齐的页管已和整理本相合的字、和夹在模型字格中间的墨）；
    现行一字一格全对上时，不许多出没对上的格（`_loose_cells`）；
    `libs`＝主切法、备选两份的 glyph_match，只给这种页裁模型列用。
    `stroke_cols`＝模型列里只挪了一道横的（`stroke_alt_cols`，列 → 挪过的格号）：框几乎不变，不过 `_same_cut`，改过 `_stroke_gain`；
    `stroke_refs`＝其中出表时按整理本字比过的（`stroke_ref_cols`），没多认对字也可以凭 `_stroke_ref_ok` 换。
    `trace`（只给日志用，不影响结果）：传一个 list 就逐列追加 (列, 结局, 主遍待审, 备选遍待审)，结局是 pick／哪一道门槛拦下。"""
    tok = _SKIP_HELD.set(bool(skip_held))
    try:
        return _pick_alt_cols_inner(cand, main, alt, ref_main, ref_alt, chars_main, chars_alt, require_matched,
                                    backed_gain, note_region, same_ids, trace, model_cols, libs, stroke_cols, stroke_refs)
    finally:
        _SKIP_HELD.reset(tok)


def _pick_alt_cols_inner(cand, main, alt, ref_main, ref_alt, chars_main, chars_alt, require_matched, backed_gain,
                         note_region, same_ids, trace, model_cols=None, libs=(None, None), stroke_cols=None, stroke_refs=None) -> list[int]:
    out = []

    def _t(col, why):
        if trace is not None:
            trace.append((col, why, _col_stats(main, col, ref_main)[0], _col_stats(alt, col, ref_alt)[0]))
    model_cols = model_cols or {}
    for col in cand:
        if col in model_cols:
            win = _model_col_wins(main, alt, col, ref_main, ref_alt, *libs)
            why = "pick:model" if win else "model_ref"
            if col in (stroke_cols or {}):
                hits = [_ref_hits(r, col, lib, _by_coord(ref_alt, col)) for r, lib in zip((ref_main, ref_alt), libs)]
                if win and not _stroke_gain(stroke_cols[col], *hits):
                    win, why = False, "stroke_no_gain"
                if not win and _stroke_ref_ok((stroke_refs or {}).get(col), ref_main, col, *hits):
                    win, why = True, "pick:stroke_ref"
            elif win and _same_cut(chars_main, chars_alt, col):
                win, why = False, "model_same"                       # 切的是同一批字，整理本多认对的那个是识字的起伏，不是切法的
            if win and (bad := model_cols[col] or _phantom_cells(chars_alt, col)):
                win, why = False, f"model_phantom:{','.join(bad)}"
            if win and (bad := _dropped_cells(chars_main, chars_alt, col)):
                # 坐标对位的页：整理本没有的字，漏了也不扣分（后汉书 22:133:7 列首「如」），漏一格就不换；
                # 逐字对齐的页：现行多出的框线渣本来就该漏，只管已和整理本相合的字（全上古文 008:168:13 列尾「一」），
                # 和夹在模型字格中间的墨（020:27:4 两行小注的头一对「引□」）：框线渣只在列两端
                if not _by_coord(ref_alt, col):
                    keep = _ref_hits(ref_main, col, None, False) | _between(chars_main, chars_alt, col)
                    bad = [i for i in bad if i in keep]
                if bad:
                    win, why = False, f"model_dropped:{','.join(bad)}"
            if win and not _by_coord(ref_alt, col) and (bad := _loose_cells(main, alt, col, ref_main, ref_alt)):
                win, why = False, f"model_loose:{','.join(bad)}"
            if win and (bad := _swallowed_cells(chars_main, chars_alt, col, _ref_hits(ref_main, col, libs[0], _by_coord(ref_alt, col)))):
                win, why = False, f"model_swallowed:{','.join(bad)}"
            bad = _human_lost(main, alt, col, chars_main, chars_alt) if win else []
            if bad and col in (stroke_cols or {}):
                kept = {r.id for r in main.column(col).chars if _stroke_ruling_kept(r, stroke_cols[col], (stroke_refs or {}).get(col))}
                bad = [i for i in bad if i not in kept]
            if bad:
                win, why = False, f"model_human_lost:{','.join(bad)}"
            _t(col, why)
            if win:
                out.append(col)
            continue
        if same_ids and _same_box_conflicts(main, alt, col, same_ids):
            _t(col, "same_box")
            continue                      # alt_inherit_rare 开时：框重合的同号格放行字不一致，不换
        if note_region and (_note_region_ok(main, alt, col, ref_main, ref_alt, chars_main, chars_alt)
                            or _big_region_ok(main, alt, col, ref_main, ref_alt, chars_main, chars_alt)):
            _t(col, "pick:region")
            out.append(col)
            continue
        rm, bm, km = _col_stats(main, col, ref_main)
        ra, ba, ka = _col_stats(alt, col, ref_alt)
        cv_a, _ = _ink_cv(chars_alt, col)
        cv_m, _ = _ink_cv(chars_main, col)
        by_text = False
        if getattr(ref_main, "ref_kind", None) == "text":
            # 不分行参照页（没有坐标字）：放行率不能降（02 24:2 整列真小注换成大字格，格少了待审也少，放行率 13/40→0/20）；
            # 备选那份这一列与参照文字逐字相合（equal）的多出 ALT_TEXT_EQ_GAIN、待审不多，也换——大字被劈成小注时半字
            # 常常也是字、照样放行（「肺」→「月」「巿」），只比待审数挑不出来（脉经 02 31:3 待审 3→2）
            if _admit_rate(alt, col) < _admit_rate(main, col) - ALT_TEXT_RATE_SLACK:
                _t(col, "rate")
                continue
            em, ea = _eq_count(ref_main, col), _eq_count(ref_alt, col)
            by_text = ea >= em + ALT_TEXT_EQ_GAIN and ra <= rm and ka <= km
        # 待审只少 1 格时，字形背书多出 backed_gain 也换（缺省 0 关）
        by_backed = backed_gain > 0 and ra <= rm - 1 and ba >= bm + backed_gain and ka <= km
        # 主切法并格丢了字（参照文字作证）：备选待审不多、背书与冲突不输就换，不再要求待审少 2 格、墨高一致
        by_merge = ra <= rm and ba >= bm and ka <= km and _merged_lost(chars_main, chars_alt, ref_main, ref_alt, col) > 0
        if not by_text and not by_backed and not by_merge and not (
                ra <= rm - ALT_ADMIT_MIN_GAIN and (ba >= bm or not ALT_REQUIRE_BACKED) and ka <= km):
            _t(col, "gain")
            continue
        if not by_merge and cv_a is not None and cv_m is not None and (cv_a > cv_m * ALT_CV_RATIO or cv_a > ALT_CV_MAX):
            # 墨高变异只在两种切法读字差不多时有用：备选整列待审少很多、背书与冲突都不输、对上整理本的字也不少，就放宽
            strong = (ra <= rm - ALT_CV_STRONG_GAIN and ba >= bm and ka <= km
                      and _eq_count(ref_alt, col) >= _eq_count(ref_main, col))
            if not (strong and cv_a <= cv_m * ALT_CV_RATIO_STRONG and cv_a <= ALT_CV_MAX):
                _t(col, "ink_cv")
                continue
        if _first_cell_tall(chars_alt, col):
            _t(col, "first_tall")
            continue
        if require_matched and _unmatched(alt, col, ref_alt) > _unmatched(main, col, ref_main):
            _t(col, "unmatched")
            continue
        _t(col, "pick:merge" if by_merge else "pick")
        out.append(col)
    return out


def _merge_admit(main: PageAdmit, alt, chosen) -> PageAdmit:
    """主切法那遍为底，`chosen` 列换成备选那遍的；页计数按列差补。
    `alt` 是备选那遍的 `PageAdmit`，或一列多份备选时的 `{alt_id: PageAdmit}`；`chosen` 是 `[列]`（都用 a1）或 `{列: alt_id}`。
    全 a1 时 `alt_cols` 落成 `[列]`，与单份备选逐字节相同。"""
    if not chosen:
        return main
    amap = alt_cols_map(chosen)
    alts = alt if isinstance(alt, dict) else {"a1": alt}
    ch = set(amap)

    def cnt(adm, col):
        c = adm.column(col)
        rs = c.chars if c else []
        ex = sum(1 for r in rs if "excluded" in r.evidence)
        au = sum(1 for r in rs if r.admit)
        return au, len(rs) - au - ex, ex
    n_auto, n_review, n_ex = main.n_auto, main.n_review, main.n_excluded
    for col in ch:
        a1, r1, e1 = cnt(main, col)
        a2, r2, e2 = cnt(alts[amap[col]], col)
        n_auto += a2 - a1
        n_review += r2 - r1
        n_ex += e2 - e1
    cols = [alts[amap[c.col]].column(c.col) if c.col in ch and alts[amap[c.col]].column(c.col) is not None else c
            for c in main.columns]
    multi = any(v != "a1" for v in amap.values())
    return PageAdmit(page=main.page, n_auto=n_auto, n_review=n_review, n_excluded=n_ex,
                     columns=cols, alt_cols=(dict(sorted(amap.items())) if multi else sorted(ch)))


def best_alt_per_col(
    options: dict,
    main: PageAdmit,
    ref_main,
    skip_held: bool = False,
    libs_by_id: dict | None = None,
    cells=None,
    col_ref_lens: dict | None = None,
) -> dict:
    """一列多份备选挑路（`alt_pick_k`）：`options` ＝ {列: [(alt_id, 备选那遍选列用的 PageAdmit, 备选那份 align_ref)]}，都是已过
    `_pick_alt_cols` 门槛的份。统一裁决顺序 → {列: alt_id}：
    1. 若传入 `cells` 且 `col_ref_lens` 对该列有完整 `(n_c, n_a, n_b)` 可信签名（无行偏移／行号漂移）：先比 L1（`d_c + d_side`）、
       再比总字数差 `d_tot`、再比 `d_side`（复用 `_ref_sig_dist` 口径）；
    2. 若本列任一候选有整理本命中（`_ref_hits` 非零：逐字对齐数 equal，坐标对位配合 `libs_by_id` 数「坐标字＝字形库首位」）：
       命中多者优先；全为 0 时跳过本级，保持旧排序；
    3. 兜底平局：(待审少, 字形背书多, 备选序号小)（与旧版逐一相同）。
    只传旧 3 元组且不传额外参数时，完整保留旧行为。"""
    out = {}
    tok = _SKIP_HELD.set(bool(skip_held))
    try:
        for col, opts in options.items():
            if not opts:
                continue
            dists: list[tuple[int, int, int]] | None = None
            if cells is not None and col_ref_lens is not None:
                cand_dists: list[tuple[int, int, int]] = []
                ok = True
                for aid, adm, ref in opts:
                    crl = _sig_eligible_crl(col, ref_main, ref, col_ref_lens)
                    if not _is_full_ref_sig(crl):
                        ok = False
                        break
                    cand_dists.append(_alt_sig_dist(adm, col, aid, cells, crl))
                if ok:
                    dists = cand_dists

            hits_list = [
                len(_ref_hits(ref, col, libs_by_id.get(aid) if libs_by_id else None, _by_coord(ref, col)))
                for aid, _adm, ref in opts
            ]
            use_hits = any(h > 0 for h in hits_list)

            def key(i):
                aid, adm, ref = opts[i]
                r, b, _k = _col_stats(adm, col, ref)
                idx = int(aid[1:]) if aid[1:].isdigit() else 0
                parts = []
                if dists is not None:
                    d = dists[i]
                    parts.extend((d[1], d[0], d[2]))
                if use_hits:
                    parts.append(-hits_list[i])
                parts.extend((r, -b, idx))
                return tuple(parts)

            out[col] = opts[min(range(len(opts)), key=key)][0]
    finally:
        _SKIP_HELD.reset(tok)
    return out


def summarize_alt_winners(res: PageAdmit, cells) -> dict:
    """只读统计本页备选池规模与各来源胜出列数（供日志／SCADA 遥测使用，不改产物）。

    返回 ``{origin: count, ..., "pool_total_alts": int, "pool_cols": int}``；
    备选列缺失 ``origin``（如旧单备选产物）时记为 ``"unknown"``。"""
    alts = list(getattr(cells, "alt_columns", None) or ())
    out: dict[str, int] = {
        "pool_total_alts": len(alts),
        "pool_cols": len({c.col for c in alts}),
    }
    for col, aid in alt_cols_map(getattr(res, "alt_cols", None)).items():
        ac = alt_col(alts, col, aid)
        origin = (getattr(ac, "origin", None) if ac is not None else None) or "unknown"
        out[origin] = out.get(origin, 0) + 1
    return out

