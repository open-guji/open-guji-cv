"""row_segment `alt_cut`（第 7 轮，史记）：备选切法的产物字段、字块键、下游视图。

- 没有备选列时，四种产物不落 `alt_columns`／`alt_cols` 字段（产物逐字节与开关加之前相同）；
- `with_alt` 只换点名的列；
- 备选字块键与主切法不撞，`split_alt_key` 拆得回去；
- cell_shrink 给备选列出带 `alt` 的键，缓存清掉后按备选格网再生得出来；
- `products.alt_view`：只有 align_ref 挑中的列才换键、换视图，5b/6 丢掉这些列。
"""

from __future__ import annotations

import json

import pytest
import numpy as np

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类与步骤
from helpers import make_book, run_keben_chain


def _cells_with_alt(cells):
    """主切法格网拷一份当第一个有格的列的备选格网（格框整体下移 3px，字块会不同）。"""
    from open_guji_cv.products.kinds.cells import CellRec
    c1 = next(c for c in cells.columns if c.ok and len(c.cells) > 3)
    moved = c1.model_copy(update={"cells": [
        CellRec(**{**b.model_dump(), "y0": b.y0 + 30, "y1": b.y1 + 30}) for b in c1.cells]})
    return cells.model_copy(update={"alt_columns": [moved]})


def test_empty_alt_fields_not_serialized():
    from open_guji_cv.products.kinds.cells import PageCells
    from open_guji_cv.products.kinds.chars import PageChars
    from open_guji_cv.products.kinds.recog import PageAlignRef, PageMatch
    for obj in (PageCells(page=1, period=None, ref_w=None, columns=[]), PageChars(page=1, columns=[]),
                PageMatch(page=1, db_fingerprint="x"), PageAlignRef(page=1)):
        d = obj.model_dump()
        assert "alt_columns" not in d and "alt_cols" not in d, type(obj).__name__
        assert "alt_" not in obj.model_dump_json()


def test_alt_key_roundtrip():
    from open_guji_cv.core.spec import alt_cell_key, cell_key, split_alt_key
    k = alt_cell_key(12, 3, 5)
    assert k == cell_key(12, 3, 5) + "alt"
    assert split_alt_key(k + "a") == (cell_key(12, 3, 5), True, "a")
    assert split_alt_key(k) == (cell_key(12, 3, 5), True, "")
    assert split_alt_key(cell_key(12, 3, 5) + "b") == (cell_key(12, 3, 5), False, "b")
    assert split_alt_key(alt_cell_key(1, 4, -1) + "b") == ("p0001c04s-1", True, "b")


def test_alt_patch_key_only_chosen_cols():
    from open_guji_cv.products.alt_view import alt_patch_key
    assert alt_patch_key("p0099c04s12a", {4}) == "p0099c04s12alta"
    assert alt_patch_key("p0099c04s-1b", {4}) == "p0099c04s-1altb"
    assert alt_patch_key("p0099c05s12a", {4}) == "p0099c05s12a"
    assert alt_patch_key("p0099c04s12", frozenset()) == "p0099c04s12"


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_cell_shrink_alt_columns_keys_and_render(tmp_path, monkeypatch):
    book = make_book(expected_cols=4, chars_per_line=21)
    ctx, out = run_keben_chain(tmp_path, monkeypatch, book=book, through="row_segment_gate", h=2000,
                               n_cols=4, w=500, period=100, col_n_chars={4: 3, 3: 7, 2: 12, 1: 5})
    cells = _cells_with_alt(out["cells"])
    ctx.store.write(book.id, "row_segment", "p0001", {"cells": cells})
    from open_guji_cv.core.step import STEPS
    res = STEPS["cell_shrink"].run_page(ctx, 1)
    chars = res["char_index"]
    assert [c.col for c in chars.alt_columns] == [cells.alt_columns[0].col]
    alt_keys = [r.patch_key for r in chars.alt_columns[0].chars if r.patch_key]
    main_keys = {r.patch_key for c in chars.columns for r in c.chars if r.patch_key}
    assert alt_keys and all("alt" in k for k in alt_keys)
    assert not set(alt_keys) & main_keys
    ctx.store.write(book.id, "cell_shrink", "p0001", res)
    # 缓存删掉后，备选键按备选格网再生得出来，图与主切法同号格不同
    k = alt_keys[0]
    img = STEPS["cell_shrink"].render(ctx, "char_patch", k)
    assert img is not None
    from open_guji_cv.core.spec import split_alt_key
    main_k = split_alt_key(k)[0] + split_alt_key(k)[2]
    main_img = STEPS["cell_shrink"].render(ctx, "char_patch", main_k)
    a, b = np.asarray(img), np.asarray(main_img)
    assert a.shape != b.shape or not np.array_equal(a, b)
    # 落盘的产物里有 alt_columns；去掉它就是主切法那份
    raw = json.loads(ctx.store.path(book.id, "cell_shrink", "p0001").read_text(encoding="utf-8"))
    assert raw["char_index"].get("alt_columns")


def test_alt_view_product_and_image(tmp_path):
    from open_guji_cv.products.alt_view import AltView
    from open_guji_cv.products.kinds.recog import (ColumnDecision, ColumnMatch, MatchRec,
                                                   PageAlignRef, PageDecision, PageMatch)

    def col(c, ch):
        return ColumnMatch(col=c, ok=True, chars=[MatchRec(id=f"b:1:{c}:1", slot=1, verdict="same", char=ch)])

    match = PageMatch(page=1, db_fingerprint="x", columns=[col(1, "甲"), col(2, "乙")],
                      alt_columns=[col(2, "丙")])
    dec = PageDecision(page=1, strategy="t", columns=[ColumnDecision(col=1, ok=True), ColumnDecision(col=2, ok=True)])
    prods = {"glyph_match": match, "context_decision": dec, "align_ref": PageAlignRef(page=1, alt_cols=[2])}
    seen = []

    class Ctx:
        def product(self, kind, page):
            return prods[kind]

        def image(self, kind, key):
            seen.append(key)
            return key

    av = AltView(Ctx())
    m = av.product("glyph_match", 1)
    assert [c.chars[0].char for c in m.columns] == ["甲", "丙"] and not m.alt_columns
    assert [c.col for c in av.product("context_decision", 1).columns] == [1]
    assert av.image("char_patch", "p0001c02s1") == "p0001c02s1alt"
    assert av.image("char_patch", "p0001c01s1") == "p0001c01s1"
    # 没挑中：原样
    prods["align_ref"] = PageAlignRef(page=1)
    av2 = AltView(Ctx())
    assert [c.chars[0].char for c in av2.product("glyph_match", 1).columns] == ["甲", "乙"]


def test_resolve_patch_key_reads_align_ref(tmp_path):
    from open_guji_cv.products.alt_view import read_view, resolve_patch_key
    from open_guji_cv.products.kinds.recog import PageAlignRef
    from open_guji_cv.products.store import ProductStore
    st = ProductStore(tmp_path / "products")
    assert resolve_patch_key("b", "p0003c02s4a", st) == "p0003c02s4a"
    st.write("b", "align_ref", "p0003", {"align_ref": PageAlignRef(page=3, alt_cols=[2])})
    assert resolve_patch_key("b", "p0003c02s4a", st) == "p0003c02s4alta"
    assert resolve_patch_key("b", "p0003c01s4a", st) == "p0003c01s4a"
    assert read_view(st, "b", "align_ref", "p0003", "align_ref").alt_cols == [2]


def test_shifted_counts_neighbour_slot_matches():
    """备选格网错一格：机器字整段等于参校本邻格字 → `_shifted` 数得出来；对齐的列数 0。"""
    from open_guji_cv.products.kinds.recog import CoordRec, PageAlignRef
    from open_guji_cv.steps.align_ref import _shifted
    ref = "邑括地志云杜陵"
    recs = [CoordRec(id=f"b:1:8:{i + 1}a", col=8, slot=i + 1, sub="a", ref_char=ch) for i, ch in enumerate(ref)]
    res = PageAlignRef(page=1, coord=recs)
    ok = {f"b:1:8:{i + 1}a": ch for i, ch in enumerate(ref)}
    shifted = {f"b:1:8:{i + 2}a": ch for i, ch in enumerate(ref[:-1])}   # 机器第 n 格＝参校本第 n−1 格
    assert _shifted(res, ok.get, 8) == 0
    assert _shifted(res, shifted.get, 8) == len(ref) - 1


def test_admit_mode_pick_and_merge():
    """alt_select="admit"：两遍准入逐列比，只换待审少 ≥2、背书不少、冲突不多的列；页计数按列差补。"""
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, CoordRec, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit import _merge_admit, _pick_alt_cols

    def col(c, n_ok, n_rev, ch="甲"):
        recs = [AdmitRec(id=f"b:1:{c}:{i + 1}", slot=i + 1, admit=True, channel="match_ref", char=ch) for i in range(n_ok)]
        recs += [AdmitRec(id=f"b:1:{c}:{n_ok + i + 1}", slot=n_ok + i + 1) for i in range(n_rev)]
        return ColumnAdmit(col=c, chars=recs)
    main = PageAdmit(page=1, n_auto=8, n_review=12, columns=[col(1, 4, 6), col(2, 4, 6)])
    alt = PageAdmit(page=1, n_auto=13, n_review=7, columns=[col(1, 9, 1), col(2, 5, 5)])
    ref = PageAlignRef(page=1, coord=[CoordRec(id="b:1:1:1", col=1, slot=1, ref_char="甲")])
    chosen = _pick_alt_cols([1, 2], main, alt, ref, ref, None, None)
    assert chosen == [1]                          # 第 2 列只少 1 格，不换
    tr: list = []                                 # trace 只写日志用：结果不变，每个候选列一条（列, 结局, 主遍待审, 备选遍待审）
    assert _pick_alt_cols([1, 2], main, alt, ref, ref, None, None, trace=tr) == chosen
    assert tr == [(1, "pick", 6, 1), (2, "gain", 6, 5)]
    m = _merge_admit(main, alt, chosen)
    assert (m.n_auto, m.n_review, m.alt_cols) == (13, 7, [1])
    assert m.column(1).chars[8].admit and len(m.column(2).chars) == 10
    assert "alt_cols" not in PageAdmit(page=1).model_dump()
    # 备选那遍冲突多了（放行字≠坐标字）：不换
    alt_bad = PageAdmit(page=1, columns=[col(1, 9, 1, ch="乙"), col(2, 5, 5)])
    assert _pick_alt_cols([1], main, alt_bad, ref, ref, None, None) == []
    # 备选那遍放行全靠整理本（witnesses_coord），背书格变少：不换（用户 11-04 定 B）
    weak = col(1, 9, 1)
    for r in weak.chars[:9]:
        r.channel = "witnesses_coord"
    assert _pick_alt_cols([1], main, PageAdmit(page=1, columns=[weak, col(2, 5, 5)]), ref, ref, None, None) == []
    # alt_backed_gain：待审只少 1 格、背书多 ≥1 也换（缺省 0 不换；脉经 01 10:2）
    assert _pick_alt_cols([2], main, alt, ref, ref, None, None, backed_gain=1) == [2]
    assert _pick_alt_cols([2], main, alt, ref, ref, None, None, backed_gain=2) == []
    assert _pick_alt_cols([2], main, PageAdmit(page=1, columns=[col(2, 4, 5)]), ref, ref, None, None, backed_gain=1) == []


def test_admit_mode_p_ref_is_ordinary_admit_in_stats():
    """`_col_stats` 不再把 p_ref 格按待审算（1.79：开 p_ref 时选列改用不跑 p_ref 的两遍，见 `_NO_P_REF`）。"""
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit import _NO_P_REF, _col_stats
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, channel="p_ref", char="乙"), AdmitRec(id="b:1:1:2", slot=2)]
    assert _col_stats(PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)]), 1, PageAlignRef(page=1)) == (1, 0, 0)
    assert _NO_P_REF.get() is False


def test_admit_mode_first_cell_guard():
    """备选首个正文整字格墨高超过其余中位数 1.6 倍：不换（只拦）。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit import _first_cell_tall

    def chars(h0):
        hs = [h0] + [40] * 6
        rs = [NS(sub=None, slot=i + 1, patch_key=f"k{i}", bbox_page=[0, 0, 30, h]) for i, h in enumerate(hs)]
        return NS(columns=[NS(col=1, chars=rs)])
    assert _first_cell_tall(chars(70), 1) and not _first_cell_tall(chars(60), 1)
    assert not _first_cell_tall(chars(70), 2) and not _first_cell_tall(None, 1)


def test_admit_mode_views_and_offline_cols(tmp_path):
    from open_guji_cv.products.alt_view import alt_cols_of, alt_override, with_alt_ref
    from open_guji_cv.products.kinds.recog import AltDraft, CoordRec, PageAdmit, PageAlignRef
    from open_guji_cv.products.store import ProductStore
    ref = PageAlignRef(page=3, coord=[CoordRec(id="b:3:2:1", col=2, slot=1, ref_char="甲")], alt_cand=[2],
                       alt_draft=AltDraft(coord=[CoordRec(id="b:3:2:1", col=2, slot=1, ref_char="乙")], coord_cols=[2]))
    v = with_alt_ref(ref, {2})
    assert [r.ref_char for r in v.coord] == ["乙"] and v.alt_cols == [2] and ref.alt_cols == []
    assert with_alt_ref(ref, set()) is ref
    st = ProductStore(tmp_path / "products")
    st.write("b", "align_ref", "p0003", {"align_ref": ref})
    assert alt_cols_of("b", 3, st) == frozenset()          # 候选不算换列
    st.write("b", "seed_admit", "p0003", {"seed_admit": PageAdmit(page=3, alt_cols=[2])})
    assert alt_cols_of("b", 3, st) == frozenset({2})       # 先读 seed_admit
    with alt_override("b", 3, ()):
        assert alt_cols_of("b", 3, st) == frozenset()      # 准入时钉住的列优先


def test_admit_mode_require_matched():
    """alt_require_matched：备选格网多出没有坐标字的格（02:106:7 的多切大字格）→ 不换；关时照旧换；备选没坐标字的格更少 → 照换。"""
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, CoordRec, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit import _pick_alt_cols

    def col(n_ok, n_rev):
        recs = [AdmitRec(id=f"b:1:7:{i + 1}", slot=i + 1, admit=True, channel="match_ref", char="甲") for i in range(n_ok)]
        recs += [AdmitRec(id=f"b:1:7:{n_ok + i + 1}", slot=n_ok + i + 1) for i in range(n_rev)]
        return ColumnAdmit(col=7, chars=recs)

    def coord(n):
        return PageAlignRef(page=1, coord=[CoordRec(id=f"b:1:7:{i + 1}", col=7, slot=i + 1, ref_char="甲") for i in range(n)])
    main = PageAdmit(page=1, columns=[col(8, 3)])      # 11 格全有坐标字
    alt = PageAdmit(page=1, columns=[col(8, 1)])       # 9 格，坐标字只给 8 格 → 多 1 格没有
    assert _pick_alt_cols([7], main, alt, coord(11), coord(8), None, None) == [7]
    assert _pick_alt_cols([7], main, alt, coord(11), coord(8), None, None, require_matched=True) == []
    # 主切法反而有 4 格没坐标字、备选更少：照换
    assert _pick_alt_cols([7], main, alt, coord(7), coord(8), None, None, require_matched=True) == [7]



def test_alt_same_ink_cells_ignores_blank_and_slot():
    """备选只差空格框和格号（史記 r43 09:194:5：闸判抬头一格，格号 -1..14 对主切法 1..15）→ 不出备选。"""
    from open_guji_cv.products.kinds.cells import CellRec
    from open_guji_cv.steps.row_segment import _alt_same_ink_cells

    def cell(slot, y0, kind="char"):
        return CellRec(slot=slot, pos=slot, y0=y0, y1=y0 + 90, x0=0, x1=80, kind=kind, sub="", order=slot,
                       ink_ratio=0.1)
    main = [cell(i, 100 * i) for i in range(1, 15)] + [cell(15, 1500, "blank")]
    shifted = [cell(i - 2, 100 * i) for i in range(1, 15)] + [cell(13, 1500, "blank"), cell(14, 1560, "blank")]
    assert _alt_same_ink_cells(main, shifted)
    moved = [cell(i, 100 * i + (5 if i == 7 else 0)) for i in range(1, 15)] + [cell(15, 1500, "blank")]
    assert not _alt_same_ink_cells(main, moved)
    became_blank = [cell(i, 100 * i, "blank" if i == 14 else "char") for i in range(1, 16)]
    assert not _alt_same_ink_cells(main, became_blank)


def test_alt_cut_rev_only_in_dump_when_on():
    from open_guji_cv.steps.row_segment import ALT_CUT_REV, RowSegmentParams
    assert "alt_cut_rev" not in RowSegmentParams().model_dump()
    assert RowSegmentParams(alt_cut=True).model_dump()["alt_cut_rev"] == ALT_CUT_REV


# ── 不分行参照（text）页按列挑备选、alt_nojz（2026-11-19 脉经，GUJI-774）──────────────────────

def test_text_mode_pick_by_equal_count_and_admit_rate():
    """ref_kind="text"：没有坐标字。备选那份 equal 多 ≥2、待审不多就换（半字也放行，只比待审挑不出）；
    放行率比主切法低 5 个点以上不换（整列真小注换成大字格，格少待审也少）。"""
    from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit import _pick_alt_cols

    def col(n_ok, n_rev):
        recs = [AdmitRec(id=f"b:1:3:{i + 1}", slot=i + 1, admit=True, channel="match_ref", char="甲") for i in range(n_ok)]
        recs += [AdmitRec(id=f"b:1:3:{n_ok + i + 1}", slot=n_ok + i + 1) for i in range(n_rev)]
        return ColumnAdmit(col=3, chars=recs)

    def ref(n_eq):
        return PageAlignRef(page=1, ref_kind="text", chars=[
            AlignRec(id=f"b:1:3:{i + 1}", col=3, slot=i + 1, align_char="甲", align_op="equal") for i in range(n_eq)])
    main = PageAdmit(page=1, columns=[col(19, 3)])     # 大字劈成半字照样放行：待审 3
    alt = PageAdmit(page=1, columns=[col(18, 2)])      # 待审只少 1，按待审不换
    assert _pick_alt_cols([3], main, alt, PageAlignRef(page=1), PageAlignRef(page=1), None, None) == []
    assert _pick_alt_cols([3], main, alt, ref(11), ref(15), None, None) == [3]
    assert _pick_alt_cols([3], main, alt, ref(14), ref(15), None, None) == []        # equal 只多 1
    # 放行率掉了（13/40 → 0/20）：哪条路都不换
    main2, alt2 = PageAdmit(page=1, columns=[col(13, 27)]), PageAdmit(page=1, columns=[col(0, 20)])
    assert _pick_alt_cols([3], main2, alt2, ref(5), ref(9), None, None) == []


def test_model_alt_picked_by_ref_equal_only():
    """模型切的备选列：和整理本逐字相合多的赢，一样多时没对上的格少的赢，再一样用像素算法；
    相合不到三分之一不换；不看待审数。不是模型来源的列照旧走原来的门槛。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit_altcut import _pick_alt_cols, model_alt_cols

    def adm(n):
        return PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[AdmitRec(id=f"b:1:3:{i + 1}", slot=i + 1) for i in range(n)])])

    def ref(n_eq):
        return PageAlignRef(page=1, ref_kind="text", chars=[
            AlignRec(id=f"b:1:3:{i + 1}", col=3, slot=i + 1, align_char="甲", align_op="equal") for i in range(n_eq)])

    def pick(n, e, na, ea, model=(3,)):
        return _pick_alt_cols([3], adm(n), adm(na), ref(e), ref(ea), None, None, model_cols={c: [] for c in model})
    assert pick(20, 19, 21, 20) == [3]           # 漏一字：相合只多 1 也换
    assert pick(20, 19, 21, 20, model=()) == []  # 旧备选照旧：只多 1 不换
    assert pick(20, 18, 19, 18) == [3]           # 多一空格：相合一样，没对上的少
    assert pick(20, 18, 20, 18) == []            # 全一样：用像素算法
    assert pick(21, 21, 20, 19) == []            # 模型并了字
    assert pick(7, 2, 12, 3) == []               # 只对上 3/12：整理本作不了证
    assert pick(5, 0, 0, 0) == []                # 模型那份没有格
    cells = NS(columns=[], alt_columns=[NS(col=3, origin="model", alt_id=None), NS(col=4, origin="table", alt_id="a1"),
                            NS(col=5, origin="model", alt_id="a2"), NS(col=6)])
    assert model_alt_cols(cells) == {3: []} and model_alt_cols(cells, "a2") == {5: []} and model_alt_cols(None) == {}


def test_model_alt_picked_by_coord_lib_hits():
    """坐标对位的页（备选草稿只有坐标字）：两份都数「坐标字＝字形库首位」的格；没给 glyph_match 就作不了证，不换。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColumnAdmit, CoordRec, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit_altcut import _pick_alt_cols

    ids = [f"b:1:3:{i + 1}" for i in range(30)]

    def adm(n):
        return PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[AdmitRec(id=ids[i], slot=i + 1) for i in range(n)])])

    def ref(n, eq=0):
        return PageAlignRef(page=1, coord=[CoordRec(id=ids[i], col=3, slot=i + 1, ref_char="甲", row=float(i)) for i in range(n)],
                            chars=[AlignRec(id=ids[i], col=3, slot=i + 1, align_char="甲", align_op="equal") for i in range(eq)])

    def lib(n, hit):
        return NS(columns=[NS(col=3, chars=[NS(id=ids[i], candidates=[("甲" if i < hit else "乙", 0.9)]) for i in range(n)]
                           + [NS(id="b:1:3:99", candidates=[])])])

    def pick(n, e, na, ea, eq=0, libs=True):
        return _pick_alt_cols([3], adm(n), adm(na), ref(n, eq), ref(na), None, None, model_cols={3: []},
                              **({"libs": (lib(n, e), lib(na, ea))} if libs else {}))
    assert pick(19, 17, 20, 19) == [3]             # 漏一字
    assert pick(19, 17, 20, 19, eq=19) == [3]      # 主切法那份有逐字对齐、备选没有：两份都按坐标字数，不拿两把尺比
    assert pick(20, 18, 20, 18) == [] and pick(21, 20, 20, 18) == []
    assert pick(20, 2, 21, 5) == []                # 不到三分之一
    assert pick(19, 17, 20, 19, libs=False) == []

    # 现行有墨的格，模型那份没有格盖住：不换（整理本没有的字，漏了不扣分）
    def boxes(ys):
        return NS(columns=[NS(col=3, chars=[NS(id=ids[i], slot=i + 1, sub=None, cell_type="char", ink_ratio=0.2, bbox_page=[0, y, 50, y + 40])
                                            for i, y in enumerate(ys)])])
    tr = []
    full, short = [50 * i for i in range(20)], [50 * i for i in range(1, 20)]
    args = ([3], adm(20), adm(19), ref(20), ref(19))
    kw = dict(model_cols={3: []}, libs=(lib(20, 17), lib(19, 19)))
    assert _pick_alt_cols(*args, boxes(full), boxes(short), trace=tr, **kw) == [] and tr[0][1] == "model_dropped:b:1:3:1"
    assert _pick_alt_cols(*args, boxes(full), boxes([*full, 1000]), **kw) == [3]
    tr = []                                        # 两份切的是同一批字（一对一框重合过半，边线差几像素）：不换
    assert _pick_alt_cols(*args, boxes(full), boxes([y + 8 for y in full]), trace=tr, **kw) == [] and tr[0][1] == "model_same"


def test_stroke_alt_passes_same_cut_only_on_its_own_cells():
    """只把一道横改归邻格的备选：框几乎不变，不算「没变化」；但多认对的得是框变了的格，原来相合的一个不许少。没标记的列照旧。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit_altcut import _pick_alt_cols, stroke_alt_cols, stroke_ref_cols

    ids = [f"b:1:3:{i}" for i in range(1, 7)]
    adm = PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[AdmitRec(id=i, slot=n) for n, i in enumerate(ids, 1)])])

    def ref(slots):
        return PageAlignRef(page=1, ref_kind="text", chars=[
            AlignRec(id=ids[i - 1], col=3, slot=i, align_char="甲", align_op="equal") for i in slots])

    def chars(**top):
        return NS(columns=[NS(col=3, chars=[NS(id=i, slot=n, sub=None, cell_type="char", ink_ratio=0.2,
                                               bbox_page=[0, 50 * n + top.get(f"s{n}", 0), 50, 50 * n + 40]) for n, i in enumerate(ids, 1)])])

    def pick(eq_main, eq_alt, stroke={3: {"3", "4"}}, said=None):
        tr = []
        got = _pick_alt_cols([3], adm, adm, ref(eq_main), ref(eq_alt), chars(), chars(s4=-8), model_cols={3: []}, trace=tr,
                             stroke_cols=stroke, stroke_refs={3: said})
        return got or tr[0][1]
    assert pick([1, 2, 3], [1, 2, 3, 4]) == [3]
    assert pick([1, 2, 3], [1, 2, 3, 4], stroke={}) == "model_same"
    assert pick([1, 2, 3], [1, 2, 3, 5]) == "stroke_no_gain"          # 多认对的那格没挪过界线
    assert pick([1, 2, 3], [1, 2, 4, 5]) == "stroke_no_gain"          # 原来相合的丢了一个

    # 一个字也没多认对，但出表时按整理本字比过：本遍对位还是那个字就换；对位变了、或原来相合的丢了，不换
    assert pick([1, 2, 3], [1, 2, 3], said={"2": "甲", "3": "甲"}) == [3]
    assert pick([1, 2, 3], [1, 2, 3], said={"2": "甲", "3": "乙"}) == pick([1, 2, 3], [1, 2, 3]) == "model_ref"
    assert pick([1, 2, 3], [1, 2], said={"2": "甲", "3": "甲"}) == "model_ref"
    assert stroke_ref_cols(NS(alt_columns=[NS(col=3, alt_id=None, flags=["stroke_move：…", "stroke_ref：2=之,3b=乘"]),
                                           NS(col=4, alt_id=None, flags=["stroke_move：…"])])) == {3: {"2": "之", "3b": "乘"}}

    def cell(slot, y0, y1, sub=None):
        return NS(slot=slot, sub=sub, y0=y0, y1=y1, seam_top=None, seam_bottom=None)
    cells = NS(columns=[NS(col=3, cells=[cell(1, 0, 9), cell(2, 9, 20), cell(3, 20, 30, "b")])],
               alt_columns=[NS(col=3, alt_id=None, flags=["stroke_move：…"], cells=[cell(1, 0, 9), cell(2, 9, 18), cell(3, 18, 30, "b")]),
                            NS(col=4, alt_id=None, flags=["alt_cells：…"]), NS(col=5)])
    assert stroke_alt_cols(cells) == {3: {"2", "3b"}} and stroke_alt_cols(cells, "a2") == {} and stroke_alt_cols(None) == {}


def test_stroke_alt_keeps_main_result_on_unmoved_cells():
    """换上只挪一道横的备选后，没挪过界线的格照抄主切法那遍（备选那遍少读几样证据，会白白退审），挪过的格用备选那遍。"""
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    from open_guji_cv.steps.seed_admit_altcut import keep_unmoved

    def adm(*rows):
        return PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[AdmitRec(id=f"b:1:3:{n}", slot=n, char=ch, admit=ok)
                                                                    for n, (ch, ok) in enumerate(rows, 1)])])
    main, res = adm(("等", True), ("品", True), ("三", True)), adm(("等", False), ("高", False), ("三", True))
    assert keep_unmoved(res, main, {3: {"2"}}) == 1
    assert [(r.char, r.admit) for r in res.columns[0].chars] == [("等", True), ("高", False), ("三", True)]
    res.columns[0].chars[0].admit = False
    assert main.columns[0].chars[0].admit                         # 抄的是副本，后面降审不连累主切法那遍
    other = adm(("等", False), ("高", False), ("三", True))
    assert keep_unmoved(other, main, {4: {"2"}}) == 0 and not other.columns[0].chars[0].admit


def test_model_alt_text_page_keeps_matched_ink_and_one_to_one():
    """逐字对齐的页：已和整理本相合的有墨格不许漏（列尾「一」），没对上的框线渣照漏；现行一字一格全对上时，模型不许多出没对上的格。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit_altcut import _pick_alt_cols

    def pick(main, alt, boxes=(None, None)):
        """`main`／`alt`：每格的 align_op（None＝没对上）。"""
        def adm(ops):
            return PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[AdmitRec(id=f"b:1:3:{i}", slot=i) for i in range(1, len(ops) + 1)])])

        def ref(ops):
            return PageAlignRef(page=1, ref_kind="text", chars=[
                AlignRec(id=f"b:1:3:{i}", col=3, slot=i, align_char="甲", align_op=op) for i, op in enumerate(ops, 1) if op])
        tr = []
        got = _pick_alt_cols([3], adm(main), adm(alt), ref(main), ref(alt), *boxes, model_cols={3: []}, trace=tr)
        return got or tr[0][1]

    def chars(n):
        return NS(columns=[NS(col=3, chars=[NS(id=f"b:1:3:{i}", slot=i, sub=None, cell_type="char", ink_ratio=0.2,
                                               bbox_page=[0, 50 * i, 50, 50 * i + 40]) for i in range(1, n + 1)])])
    E, R = "equal", "replace"
    assert pick([E, R, R, E], [E, E, R], (chars(4), chars(3))) == "model_dropped:b:1:3:4"
    assert pick([E, R, R, None], [E, E, R], (chars(4), chars(3))) == [3]
    gap = chars(4)                                                          # 夹在中间的墨（两行小注的头一对）没对上也不许漏
    gap.columns[0].chars = [r for i, r in enumerate(gap.columns[0].chars) if i != 1]
    assert pick([E, None, R, R], [E, E, E], (chars(4), gap)) == "model_dropped:b:1:3:2"
    assert pick([E, R, E], [E, E, None, E]) == "model_loose:b:1:3:3"        # 一字劈两格，别处碰巧多认对一个
    assert pick([E, None, E], [E, E, None, E]) == [3]                       # 现行自己就有没对上的格，不受这道限制
    assert pick([E, R, E], [E, E, E]) == [3]


def test_model_alt_text_page_never_counts_coord():
    """不分行参照的页，备选那一列一个字都没对上时，也不改按坐标字数。"""
    from open_guji_cv.products.kinds.recog import PageAlignRef
    from open_guji_cv.steps.seed_admit_altcut import _by_coord
    assert _by_coord(PageAlignRef(page=1), 3) is True and _by_coord(PageAlignRef(page=1, ref_kind="text"), 3) is False


def test_model_alt_never_swallows_matched_pair():
    """现行已相合的两个字，模型并成一格（列尾「者一」）：两份相合一样多、模型格少也不换；并掉的是没相合的残墨格照换。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit_altcut import _pick_alt_cols

    def adm(n):
        return PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[AdmitRec(id=f"b:1:3:{i + 1}", slot=i + 1) for i in range(n)])])

    def ref(slots):
        return PageAlignRef(page=1, ref_kind="text", chars=[
            AlignRec(id=f"b:1:3:{i}", col=3, slot=i, align_char="甲", align_op="equal") for i in slots])

    def chars(spans):
        return NS(columns=[NS(col=3, chars=[NS(id=f"b:1:3:{i + 1}", slot=i + 1, sub=None, cell_type="char", ink_ratio=0.2, bbox_page=[0, y0, 50, y1])
                                            for i, (y0, y1) in enumerate(spans)])])
    main, alt = chars([(0, 40), (50, 90), (100, 140), (150, 158)]), chars([(0, 40), (50, 90), (100, 158)])
    tr = []
    assert _pick_alt_cols([3], adm(4), adm(3), ref([2, 3, 4]), ref([1, 2, 3]), main, alt, model_cols={3: []}, trace=tr) == []
    assert tr[0][1] == "model_swallowed:b:1:3:3,b:1:3:4"
    assert _pick_alt_cols([3], adm(4), adm(3), ref([1, 2, 3]), ref([1, 2, 3]), main, alt, model_cols={3: []}) == [3]


def test_model_alt_cell_on_blank_blocks_column():
    """模型在现行切法判为空白的地方出了字格（多半压着下版框，墨量过线）：整列不换；尾部空位没出格、只擦到一点边的不算。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps.seed_admit_altcut import _pick_alt_cols, model_alt_cols

    def cell(slot, y0, y1, kind="char", sub=None):
        return NS(slot=slot, y0=y0, y1=y1, kind=kind, sub=sub)

    main = NS(col=3, cells=[cell(1, 0, 100), cell(2, 100, 200, "blank"), cell(3, 200, 300, "blank")])

    def hits(*cells):
        return model_alt_cols(NS(columns=[main], alt_columns=[NS(col=3, origin="model", alt_id=None, cells=list(cells))]))[3]
    assert hits(cell(1, 0, 104)) == []                                        # 正常列尾空位：模型不出格
    assert hits(cell(1, 0, 104), cell(2, 104, 150, "blank")) == []            # 自己也判空白
    assert hits(cell(1, 0, 100), cell(2, 150, 250)) == ["2"]                  # 横跨两个空白格
    assert hits(cell(1, 0, 60), cell(2, 60, 145, "jiazhu_a", "a")) == ["2a"]
    assert hits(cell(1, 0, 60), cell(2, 60, 130)) == []                       # 只有 30/70 在空白上
    assert _pick_alt_cols([3], PageAdmit(page=1), PageAdmit(page=1), None, None, None, None, model_cols={3: ["2"]}) == []


def test_model_alt_keeps_human_and_ink():
    """模型切法换列的护栏：主切法的人裁格在备选里要有框重合、同是人裁、同字的格，丢一个就不换；字格里没墨也不换。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit_altcut import _pick_alt_cols

    def adm(ids, ch="human", char="甲"):
        return PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[
            AdmitRec(id=f"b:1:3:{i}", slot=i, admit=i in ids, channel=ch if i in ids else None,
                     provenance=ch if i in ids else "", char=char if i in ids else None) for i in range(1, 6)])])

    def chars(dy=0):
        return NS(columns=[NS(col=3, chars=[NS(id=f"b:1:3:{i}", slot=i, sub=None, patch_key="k", bbox_page=(0, i * 100 + dy, 90, i * 100 + 90 + dy))
                                            for i in range(1, 6)])])

    def ref(n):
        return PageAlignRef(page=1, ref_kind="text", chars=[
            AlignRec(id=f"b:1:3:{i + 1}", col=3, slot=i + 1, align_char="甲", align_op="equal") for i in range(n)])

    def pick(main, alt, ca, tr=None):
        return _pick_alt_cols([3], main, alt, ref(3), ref(5), chars(), ca, model_cols={3: []}, trace=tr)
    assert pick(adm({2}), adm({2}), chars(10)) == [3]                       # 人裁原样落住
    tr = []
    assert pick(adm({2}), adm({2}), chars(60), tr) == [] and tr[0][1] == "model_human_lost:b:1:3:2"   # 框对不上
    assert pick(adm({2}), adm({3}), chars(0)) == []                         # 那格不再是人裁
    assert pick(adm({2}), adm({2}, char="乙"), chars(0)) == []              # 字变了
    assert pick(adm({2}), adm({2}, ch="match_ref"), chars(0)) == []         # 来源不再是人裁
    assert pick(adm({2}), adm({2}), None) == []                             # 取不到框，不换
    assert pick(adm({2}, ch="match_ref"), adm(set()), None) == [3]          # 没有人裁格，不受这道限制

    # 模型说是字、框里没墨的格：整列不换；标成 blank 的空格不算
    from open_guji_cv.steps.cell_shrink import MIN_INK_RATIO
    from open_guji_cv.steps.row_segment import MIN_INK_RATIO as ROW_MIN_INK_RATIO
    from open_guji_cv.steps.seed_admit_altcut import MODEL_BLANK_INK
    assert MODEL_BLANK_INK == ROW_MIN_INK_RATIO == MIN_INK_RATIO
    for kind, ink, want in (("char", 0.0, []), ("char", 0.03, [3]), ("blank", 0.0, [3])):
        ca = chars()
        ca.columns[0].chars[4].cell_type, ca.columns[0].chars[4].ink_ratio = kind, ink
        assert pick(adm(set()), adm(set()), ca) == want


def _marked(slots, col=3):
    """`{格号: (y0, 排除标记或 None, 放行字或 None)}` → (PageAdmit, char_index)。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    recs = [AdmitRec(id=f"b:1:{col}:{i}", slot=i, admit=bool(ch), channel="match_ref" if ch else None, provenance="align" if ch else "",
                     char=ch, doubts=["excluded"] if m else [], evidence={"excluded": m, "human_char": "丙"} if m else {})
            for i, (_, m, ch) in slots.items()]
    boxes = [NS(id=f"b:1:{col}:{i}", slot=i, sub=None, cell_type="char", bbox_page=(0, y, 90, y + 90)) for i, (y, _, _) in slots.items()]
    n = sum(r.admit for r in recs)
    ex = sum("excluded" in r.evidence for r in recs)
    return (PageAdmit(page=1, n_auto=n, n_excluded=ex, n_review=len(recs) - n - ex, columns=[ColumnAdmit(col=col, chars=recs)]),
            NS(columns=[NS(col=col, chars=boxes)]))


def test_model_alt_keeps_nochar_rulings_but_not_seg_defect():
    """人判非字／图形的格换切法后要原样落住；非字许新切法在那里不出字格；切坏不挡换列。"""
    from open_guji_cv.steps.seed_admit_altcut import _human_lost

    def lost(mark, alt):
        (m, cm), (a, ca) = _marked({1: (0, None, "甲"), 2: (100, mark, None)}), _marked(alt)
        return _human_lost(m, a, 3, cm, ca)
    same, gone, moved = {2: (105, "human:not_a_char", None)}, {1: (0, None, "甲")}, {2: (105, None, "乙")}
    assert lost("human:not_a_char", same) == lost("human:not_a_char", gone) == []
    assert lost("human:not_a_char", moved) == ["b:1:3:2"]                   # 那里又切出一个字格，非字裁定丢了
    assert lost("human:figure", gone) == lost("human:figure", moved) == ["b:1:3:2"]
    assert lost("human:figure", {5: (105, "human:figure", None)}) == []     # 格号变了、裁定跟着框走
    assert lost("human:seg_defect", moved) == lost("human:seg_defect", gone) == lost("gate:crop_defect", moved) == []


def test_model_marks_follow_the_box():
    """换列后切坏标记接到相交的新格送审、带上人给的字；只因格号相同挂上的排除放回待审；框没变的照旧排除；机器闸标的不搬。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seed_admit_altcut import model_marks_pass
    ctx = NS(log=lambda m: None)
    main, cm = _marked({1: (0, "human:seg_defect", None), 2: (100, "human:seg_defect", None), 3: (200, "gate:crop_defect", None)})
    # 1 框没变；原 2 的框现在是新 3（放行「乙」）；新 2 框在别处、只是格号相同；原 3（机器标）的框现在是新 4
    res, ca = _marked({1: (2, "human:seg_defect", None), 2: (400, "human:seg_defect", None), 3: (110, None, "乙"), 4: (200, None, "丁")})
    assert model_marks_pass(ctx, 1, res, {4}, main, cm, ca) == (0, 0)       # 没换的列不动
    assert model_marks_pass(ctx, 1, res, {3}, main, cm, ca) == (1, 1)
    r = {x.slot: x for x in res.columns[0].chars}
    assert r[1].evidence["excluded"] == "human:seg_defect" and "recut_mark" not in r[1].evidence
    assert r[2].evidence == {"mark_by_key_only": "human:seg_defect"} and r[2].doubts == ["seg_defect"] and not r[2].admit
    assert r[3].evidence["recut_mark"] == [{"id": "b:1:3:2", "excluded": "human:seg_defect", "human_char": "丙"}]
    assert not r[3].admit and r[3].evidence["demoted_from"] == {"channel": "match_ref", "by": "recut_mark"} and r[3].char == "乙"
    assert r[4].admit
    # 原框那里没有相交的新格：接到最近的格，不静默丢掉
    res, ca = _marked({1: (2, "human:seg_defect", None), 5: (300, None, "戊")})
    assert model_marks_pass(ctx, 1, res, {3}, main, cm, ca) == (1, 0)
    assert res.columns[0].chars[1].evidence["recut_mark"][0]["id"] == "b:1:3:2"


def test_model_ref_only_needs_unchanged_box_or_human_exemplar(tmp_path):
    """换过的模型切法列：框没变且主切法也放行同字的留；框变了的只认来源为人裁、不是本格自己的命中刻例，其余退回待审，
    待审原因落已有的码（不是 unknown）。人裁不动，没换的列不动。"""
    import json
    import sqlite3
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    from open_guji_cv.steps import char_decide_reasons as CR
    from open_guji_cv.steps.seed_admit_altcut import model_ref_only_pass

    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT, evidence TEXT)")
        c.executemany("INSERT INTO admissions VALUES (?,?,?)", [
            ("b:9:1:1", "human", json.dumps({"level": "human"})), ("b:9:1:2", "auto", None),
            ("b:9:1:3", "human", json.dumps({"level": "ai"})), ("b:9:1:4", "human", None)])

    def rec(i, ch="match_ref", char="甲"):
        return AdmitRec(id=f"b:1:3:{i}", slot=i, admit=True, channel=ch, provenance="human" if ch == "human" else "align", char=char)

    def chars(ys):
        return NS(columns=[NS(col=3, chars=[NS(slot=i, sub=None, bbox_page=(0, y, 90, y + 90)) for i, y in ys.items()])])
    # 1 人裁；2 框没变；3 框没变但主切法放的是别的字；4–9 框变了：刻例来源 human／auto／ai／没记 level／本格自己／没命中
    res = PageAdmit(page=1, n_auto=9, n_review=0, columns=[ColumnAdmit(col=3, chars=[rec(1, "human")] + [rec(i) for i in range(2, 10)])])
    main = PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[rec(5), rec(6, char="乙")])])
    hit = {4: "b:9:1:1", 5: "b:9:1:2", 6: "b:9:1:3", 7: "b:9:1:4", 8: "b:1:3:8", 9: None}
    gm = NS(columns=[NS(col=3, chars=[NS(id=f"b:1:3:{i}", char="甲" if m else None, matched_id=m) for i, m in hit.items()])])
    args = (gm, main, chars({5: 200, 6: 300}), chars({i: i * 100 + (40 if i > 3 else 2) for i in range(1, 10)}), str(db))
    ctx = NS(log=lambda m: None)
    assert model_ref_only_pass(ctx, 1, res, {4}, *args) == 0
    # 只挪了一道横的列：同一格主切法已放行同一个字的（5）不退审，放的是别的字的（6）照退
    stroke = res.model_copy(deep=True)
    assert model_ref_only_pass(ctx, 1, stroke, {3}, *args, stroke_cols={3: {"5", "6"}}) == 5
    assert [r.slot for r in stroke.columns[0].chars if r.admit] == [1, 2, 4, 5]
    assert model_ref_only_pass(ctx, 1, res, {3}, *args) == 6
    got = {r.slot: r for r in res.columns[0].chars}
    assert [i for i, r in got.items() if r.admit] == [1, 2, 4]
    assert [got[i].evidence["model_ref_only"]["lib_origin"] for i in (3, 5, 6, 7, 8, 9)] == [None, "auto", "ai", "unknown", "self", None]
    r = got[9]
    assert r.evidence["demoted_from"] == {"channel": "match_ref", "by": "model_ref_only"} and r.doubts == ["seg_defect"]

    def why(cands):
        cell = CR.Cell(id=r.id, char=r.char, ref="甲", ref_op="equal", cands=cands, doubts=r.doubts, evidence=r.evidence)
        ctx = CR.build_context([cell])
        return CR.classify(cell, ctx), CR.lib_unrecognized_kind(cell, ctx)
    # 都是 manager 原因表已有的码，不会落 unknown：库首位也是这个字、分够高 → L04（细分 doubt_blocked），否则 → S04 seg_defect
    assert why([("甲", 0.98)]) == ("lib_unrecognized", "doubt_blocked")
    assert why([("乙", 0.9)])[0] == why([("甲", 0.9)])[0] == "seg_defect"
    assert {"lib_unrecognized", "seg_defect"} <= set(CR.reason_names())


def test_alt_text_ok_and_merge_alt_text_chars():
    from types import SimpleNamespace as NS
    from open_guji_cv.products.alt_view import with_alt_ref
    from open_guji_cv.products.kinds.recog import AlignRec, AltDraft, PageAlignRef
    from open_guji_cv.steps.align_ref import _alt_text_ok
    hi, lo = NS(cov=0.99, cand_variants=[]), NS(cov=0.5, cand_variants=[])
    assert _alt_text_ok([hi] * 20 + [lo] * 2, [hi] * 18 + [lo] * 2)       # 0.909 → 0.90：差不到 5 个点
    assert not _alt_text_ok([hi] * 20, [hi] * 10 + [lo] * 10)
    assert not _alt_text_ok([], [hi])
    rec = lambda c, s, ch: AlignRec(id=f"b:1:{c}:{s}", col=c, slot=s, align_char=ch, align_op="equal")  # noqa: E731
    ref = PageAlignRef(page=1, ref_kind="text", chars=[rec(1, 1, "甲"), rec(2, 1, "乙")], alt_cand=[2],
                       alt_draft=AltDraft(chars=[rec(2, 1, "丙"), rec(2, 2, "丁")]))
    v = with_alt_ref(ref, {2})
    assert [(r.col, r.align_char) for r in v.chars] == [(1, "甲"), (2, "丙"), (2, "丁")]
    assert "chars" not in AltDraft().model_dump()                            # 坐标页草稿不落 chars


def test_alt_nojz_param_off_by_default_not_in_dump():
    from open_guji_cv.steps.row_segment import RowSegmentParams
    assert "alt_nojz" not in RowSegmentParams(cut_judge="rule").model_dump()
    assert RowSegmentParams(cut_judge="rule", alt_nojz=True).model_dump()["alt_nojz"] is True


# ── 备选格线表 alt_cuts、备选列的上下文裁决（2026-11-20 脉经，GUJI-774）──────────────────────
def test_alt_cuts_param_off_by_default_and_fingerprint(tmp_path):
    from open_guji_cv.steps.row_segment import RowSegmentParams
    d = RowSegmentParams(cut_judge="rule").model_dump()
    assert "alt_cuts" not in d and "alt_cuts_fingerprint" not in d
    t = tmp_path / "cuts.jsonl"
    t.write_text('{"vol": "01", "page": 7, "col": 7, "cuts": [0, 10, 20], "col_h": 20}\n', encoding="utf-8")
    on = RowSegmentParams(cut_judge="rule", alt_cuts=str(t)).model_dump()
    assert on["alt_cuts"] == str(t) and len(on["alt_cuts_fingerprint"]) == 16
    import pytest
    with pytest.raises(ValueError):
        RowSegmentParams(cut_judge="rule", alt_cuts=str(tmp_path / "missing.jsonl"))


def test_context_decision_alt_columns_view():
    from open_guji_cv.products.alt_view import view
    from open_guji_cv.products.kinds.recog import ColumnDecision, DecisionRec, PageDecision
    from open_guji_cv.steps.context_decide import ContextDecideParams

    def col(c, ch):
        return ColumnDecision(col=c, ok=True, chars=[DecisionRec(id=f"b:1:{c}:1", slot=1, char=ch, source="context")])
    old = PageDecision(page=1, columns=[col(1, "甲"), col(2, "乙")])
    assert "alt_columns" not in old.model_dump()
    assert [c.col for c in view(old, "context_decision", {2}).columns] == [1]          # 没有备选裁决：照旧丢
    new = PageDecision(page=1, columns=[col(1, "甲"), col(2, "乙")], alt_columns=[col(2, "丙"), col(1, "丁")])
    v = view(new, "context_decision", {2})
    assert [(c.col, c.chars[0].char) for c in v.columns] == [(1, "甲"), (2, "丙")]      # 只换点名的列
    assert view(new, "context_decision", set()) is new
    assert "alt_columns" not in ContextDecideParams().model_dump()     # 缺省开（12-21）：缺省不进 dump
    assert ContextDecideParams(alt_columns=False).model_dump()["alt_columns"] is False


def test_yolo_alt_cuts_clean_and_cuts():
    import importlib.util
    from pathlib import Path
    from open_guji_cv.impl.keben.yolo_tool_infer import Box
    spec = importlib.util.spec_from_file_location("yac", Path(__file__).parents[2] / "scripts" / "yolo_alt_cuts.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    bx = lambda y0, y1, conf=0.9: Box(10, y0, 90, y1, conf, "ch")
    raw = [bx(100 * i + 5, 100 * i + 95) for i in range(5)]
    raw += [bx(205, 240), bx(500, 545), bx(548, 590)]     # 「書」下半另框、一个高字劈成上下两框
    raw += [bx(990, 1000)]                                 # 版框线碎点
    got = m.clean(raw)
    assert len(got) == 6 and got[-1][1] == 500 and got[-1][3] == 590
    cuts = m.column_cuts(got, 8, 900)
    assert len(cuts) == 9 and cuts[0] == 0.0 and cuts[-1] == 900.0
    assert cuts[1] == 100.0                                # 两框之间
    assert m.column_cuts(got, 5, 900) is None              # 框多于格数
    lead = m.column_cuts([[10, 300, 90, 390], [10, 400, 90, 490]], 6, 900)   # 低三格起头
    top = 300 - 0.1 * 90 * 1.05                            # 首字上缘让 0.1 个字高
    assert lead[:4] == [0.0, round(top / 3, 1), round(2 * top / 3, 1), round(top, 1)]


def _inherit_fixture():
    """备选那遍丢了整理本对位证据、全落待审的格：框没变且主切法 match_ref 放行同字的沿用放行（一份正文列、一份夹注 a/b）。
    返回 (res, 其余实参, 备选库匹配记录表 lib)；每格都有库匹配记录（首位＝本字）。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit

    def rec(i, sub=None, ch="match_ref", char="甲", admit=True, prov="align"):
        return AdmitRec(id=f"b:1:3:{i}{sub or ''}", slot=i, sub=sub, admit=admit, channel=ch if admit else None,
                        provenance=prov if admit else "", char=char)

    def chars(boxes):
        return NS(columns=[NS(col=3, chars=[NS(slot=i, sub=sub, bbox_page=b) for (i, sub), b in boxes.items()])])
    box = lambda y, x=0: (x, y, x + 90, y + 90)          # noqa: E731
    # 主切法：1 match_ref／2 match_solo／3 match_ref 乙／4 match_ref／5 match_ref／6 夹注 a match_ref／6 夹注 b match_ref
    main = PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[
        rec(1), rec(2, ch="match_solo"), rec(3, char="乙"), rec(4), rec(5), rec(6, "a"), rec(6, "b", char="乙")])])
    mb = {(1, None): box(0), (2, None): box(100), (3, None): box(200), (4, None): box(300), (5, None): box(400),
          (6, "a"): box(500, 100), (6, "b"): box(500, 0)}
    # 备选：1 同框同字→沿用；2 主切法走的是 match_solo→不沿用；3 主切法放行的是别的字；4 框挪了半格（IoU<0.85）；
    # 5 库命中的刻例就是本格自己（自证）；6a 夹注同框同字→沿用；6b 夹注框没变、字却不同
    res = PageAdmit(page=1, n_auto=0, n_review=7, columns=[ColumnAdmit(col=3, chars=[
        rec(1, admit=False), rec(2, admit=False), rec(3, admit=False), rec(4, admit=False), rec(5, admit=False),
        rec(6, "a", admit=False), rec(6, "b", admit=False, char="丙")])])
    ab = dict(mb)
    ab[(4, None)] = box(345)
    lib = {r.id: NS(id=r.id, char=r.char, matched_id=None, cand_id=("b:1:3:5" if r.slot == 5 else f"k:9:9:{r.slot}{r.sub or ''}"),
                    candidates=[(r.char, 0.99), ("丁", 0.5)]) for r in res.columns[0].chars}
    gm = NS(columns=[NS(col=3, chars=list(lib.values()))])
    return res, [gm, main, chars(mb), chars(ab), None], lib


def test_model_ref_only_inherits_main_admit_when_box_and_char_unchanged():
    """alt_cells_first 缺省开的配套（CV4 复核条件）：只沿用主切法 match_ref 放行、同字、框重合 ≥ ALT_INHERIT_IOU 的格；
    match_solo／coord_fallback、字不同、框挪了、本格自证的刻例都不沿用；夹注 a/b 格同样按（slot, sub）找框。记 evidence.inherit_main。
    只在备选格表顶掉了本列算法备选的列（`inherit_cols`）沿用：本来就用着模型备选的列一格不新放。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seed_admit_altcut import model_ref_only_pass
    res, args, _lib = _inherit_fixture()
    ctx = NS(log=lambda m: None)
    assert model_ref_only_pass(ctx, 1, res, {3}, *args) == 0                     # 没给 inherit_cols：不沿用
    assert not any(r.admit for r in res.columns[0].chars)
    assert model_ref_only_pass(ctx, 1, res, {3}, *args, inherit_cols={3}) == -2   # 净降级＝−沿用格数
    got = {(r.slot, r.sub): r for r in res.columns[0].chars}
    assert [k for k, r in got.items() if r.admit] == [(1, None), (6, "a")]
    assert got[(1, None)].evidence["inherit_main"] == {"id": "b:1:3:1", "channel": "match_ref"}
    assert got[(6, "a")].evidence["inherit_main"] == {"id": "b:1:3:6a", "channel": "match_ref"}
    assert got[(1, None)].channel == "match_ref" and got[(1, None)].provenance == "align"
    for k in ((2, None), (3, None), (4, None), (5, None), (6, "b")):
        assert not got[k].admit and "inherit_main" not in got[k].evidence


def test_inherit_unsafe_reasons_are_general_conditions():
    """沿用前的拦是通用条件、不按格号开名单；查不到值（没有库匹配记录／候选）当没查到、不当没问题（CV0 12-26）。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec
    from open_guji_cv.steps.seed_admit_altcut import ALT_INHERIT_MIN_GAP, _inherit_unsafe

    def r(char="甲", ev=None, i=1):
        return AdmitRec(id=f"b:1:3:{i}", slot=i, admit=False, char=char, evidence=ev or {})
    mr = lambda ev=None: AdmitRec(id="b:1:3:9", slot=9, admit=True, channel="match_ref", char="甲", evidence=ev or {})   # noqa: E731
    lib = lambda cands, cid="k:9:9:1", mid=None: NS(matched_id=mid, cand_id=cid, candidates=cands)   # noqa: E731
    ok = lib([("甲", 0.99), ("丁", 0.5)])
    assert _inherit_unsafe(ok, r(), mr()) is None
    assert _inherit_unsafe(None, r(), mr()) == "no_lib"                                  # 没有库匹配记录
    assert _inherit_unsafe(lib([]), r(), mr()) == "top1"                                 # 没有候选
    assert _inherit_unsafe(lib([("傅", 0.9886), ("傳", 0.9878)]), r("傳"), mr()) == "top1"      # 库首位不是本字（05:172:1:13 那种）
    assert _inherit_unsafe(lib([("逺", 0.9), ("遠", 0.8)]), r("逺"), mr()) == "variant_pair"
    # 近似对分差：直接用 m.candidates 算（evidence.ref_only_probe 此时还没写）；次位（不要求在 pair_kind 表里）与首位差 < 门槛就挡
    near = lambda gap, sec="太": lib([("大", 0.99), (sec, 0.99 - gap)])   # noqa: E731
    assert _inherit_unsafe(near(ALT_INHERIT_MIN_GAP - 0.001), r("大"), mr()) == "near_gap"            # 大／太 是 C 对、差 0.004
    assert _inherit_unsafe(near(ALT_INHERIT_MIN_GAP + 0.001), r("大"), mr()) is None
    assert _inherit_unsafe(near(0.001, "丁"), r("大"), mr()) == "near_gap"            # 次位不在对照表里也挡（曰／日、天／夭 都不在表里，差 0.002／0.005）
    assert _inherit_unsafe(near(0.02, "丁"), r("大"), mr()) is None
    # 带上一个与 candidates 矛盾的 evidence.ref_only_probe 不影响（不读它）
    assert _inherit_unsafe(near(0.02), r("大", ev={"ref_only_probe": {"gap": 0.0}}), mr()) is None
    # 自证：按库首位候选刻例号 cand_id 查；没有 cand_id 再用 matched_id；两个都没有＝没查到、不沿用
    assert _inherit_unsafe(lib([("甲", 0.9)], cid="b:1:3:1"), r(i=1), mr()) == "self"        # 备选格号自证
    assert _inherit_unsafe(lib([("甲", 0.9)], cid="b:1:3:9"), r(i=1), mr()) == "self"        # 主切法那格的刻例就是它
    assert _inherit_unsafe(lib([("甲", 0.9)], cid=None, mid="b:1:3:1"), r(i=1), mr()) == "self"   # 无 cand_id 退到 matched_id
    assert _inherit_unsafe(lib([("甲", 0.9)], cid=None, mid=None), r(i=1), mr()) == "no_self_check"   # 都没有：没查到
    # 字组：备选那遍或主切法那格任一为 review 就挡
    grp = {"group": {"decision": "review"}}
    assert _inherit_unsafe(ok, r(ev=grp), mr()) == "group_review"
    assert _inherit_unsafe(ok, r(ev=grp), mr(grp)) == "group_review"
    assert _inherit_unsafe(ok, r(), mr(grp)) == "group_review"


def test_model_ref_only_inherit_blocked_by_missing_self_proof_and_near_pair_gap():
    """CV4 12-26 要的「真会挡」：库首位刻例号和命中刻例号都没有＝没查到、不沿用；库次位是形近对且分差 < 门槛不沿用；字组任一方 review 不沿用。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seed_admit_altcut import ALT_INHERIT_MIN_GAP, model_ref_only_pass
    res, (gm, main, mc, ac, db), lib = _inherit_fixture()
    for r in main.columns[0].chars:                      # 主切法与备选都换成「大」，库次位用 C 对「太」
        r.char = "大"
    for r in res.columns[0].chars:
        r.char = "大"
    for k in lib.values():
        k.char, k.candidates = "大", [("大", 0.99), ("太", 0.99 - 2 * ALT_INHERIT_MIN_GAP)]
    got = {(r.slot, r.sub): r for r in res.columns[0].chars}
    lib["b:1:3:1"].cand_id = None                                              # 1：没有任何刻例号
    lib["b:1:3:4"].candidates = [("大", 0.99), ("太", 0.99 - ALT_INHERIT_MIN_GAP / 2)]   # 4：分差不够（但框挪了、本来就不沿用，换 6a）
    lib["b:1:3:6a"].candidates = [("大", 0.99), ("太", 0.99 - ALT_INHERIT_MIN_GAP / 2)]  # 6a：分差不够
    got[(2, None)].channel = None
    ctx = NS(log=lambda m: None)
    model_ref_only_pass(ctx, 1, res, {3}, gm, main, mc, ac, db, inherit_cols={3})
    assert not got[(1, None)].admit and not got[(6, "a")].admit                # 没查到自证／分差不够：留待审
    lib["b:1:3:1"].cand_id = "k:9:9:1"
    lib["b:1:3:6a"].candidates = [("大", 0.99), ("太", 0.5)]
    model_ref_only_pass(ctx, 1, res, {3}, gm, main, mc, ac, db, inherit_cols={3})
    assert got[(1, None)].admit and got[(6, "a")].admit                        # 条件解除后照沿用
    for r in res.columns[0].chars:
        r.admit, r.channel, r.provenance, r.evidence = False, None, "", {}
    got[(1, None)].evidence = {"group": {"decision": "review"}}                # 备选那遍字组 review
    next(r for r in main.columns[0].chars if r.slot == 6 and r.sub == "a").evidence = {"group": {"decision": "review"}}   # 主切法那格 review
    model_ref_only_pass(ctx, 1, res, {3}, gm, main, mc, ac, db, inherit_cols={3})
    assert not got[(1, None)].admit and not got[(6, "a")].admit


def test_model_ref_only_inherit_skips_synonym_variant_pair_and_human_and_excluded():
    """库候选第二位与本格字是同义异体对（逺／遠）不沿用；人裁、已标排除、切坏（seg_kind）的格不动。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seed_admit_altcut import model_ref_only_pass
    res, (gm, main, mc, ac, db), lib = _inherit_fixture()
    for r, ch in zip(main.columns[0].chars, "逺逺逺逺逺乙乙"):
        r.char = ch
    for r, ch in zip(res.columns[0].chars, "逺逺逺逺逺丙丙"):
        r.char = ch
    for k, c in zip(lib.values(), "逺逺逺逺逺丙丙"):
        k.char, k.candidates = c, [(c, 0.9), ("遠" if k.id.endswith(":1") else "丁", 0.8)]
    got = res.columns[0].chars
    got[2].channel, got[2].provenance = "human", "human"                    # 人裁（待审态的人裁也不动）
    got[3].evidence = {"excluded": "human:seg_defect"}
    got[4].evidence = {"seg_kind": "model_ref_only"}
    ctx = NS(log=lambda m: None)
    model_ref_only_pass(ctx, 1, res, {3}, gm, main, mc, ac, db, inherit_cols={3})
    adm = {r.slot: r.admit for r in res.columns[0].chars if r.sub is None}
    assert adm == {1: False, 2: False, 3: False, 4: False, 5: False}         # 1 异体对；2 主切法 match_solo；3 人裁；4 排除；5 切坏
    got[2].channel, got[2].provenance = None, ""                            # 把第 3 格改回非人裁：它本该沿用
    model_ref_only_pass(ctx, 1, res, {3}, gm, main, mc, ac, db, inherit_cols={3})
    assert res.columns[0].chars[2].admit and res.columns[0].chars[2].evidence["inherit_main"]["id"] == "b:1:3:3"


def test_alt_cells_first_trail_replays_inherit():
    """沿用放行记进 trail（'+'），按规则表重放后结果不变（untracked 0）。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps import admit_score as S
    from open_guji_cv.steps import seed_admit as SA
    from open_guji_cv.steps.admit_rules import rules_for
    res, args, _lib = _inherit_fixture()
    ctx = NS(log=lambda m: None)
    S.mark_base([res.columns[0]])
    SA.model_ref_only_pass(ctx, 1, res, {3}, *args, inherit_cols={3})
    got = {(r.slot, r.sub): r for r in res.columns[0].chars}
    assert got[(1, None)].evidence[S.TRAIL][-1][:2] == ["model_ref_only", "+"]
    rules = rules_for()
    n = S.final_gate(res.columns[0].chars, rules, identity=S.all_hold(rules))
    assert n["untracked"] == 0


# ── 整列写定的备选格 alt_cells（2026-11-20 脉经 01，GUJI-774）──────────────────────────────
def test_alt_cells_first_on_by_default_not_in_dump():
    """2026-12-26 改缺省开（CV0／CV4 定，与 model_ref_only_pass 沿用主切法放行同发）：缺省开、开着不进 dump（params_hash 不变），写 false 才进。"""
    from open_guji_cv.steps.row_segment import RowSegmentParams
    assert RowSegmentParams(cut_judge="rule").alt_cells_first is True
    assert "alt_cells_first" not in RowSegmentParams(cut_judge="rule").model_dump()
    assert RowSegmentParams(cut_judge="rule", alt_cells_first=False).model_dump()["alt_cells_first"] is False


def test_alt_text_ok_count_slack():
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.align_ref import AlignRefParams, _alt_text_ok
    hi, lo = NS(cov=0.99, cand_variants=[]), NS(cov=0.5, cand_variants=[])
    main, alt = [hi] * 12 + [lo] * 11, [hi] * 12 + [lo] * 17      # 01 30:7：主 12/23、备选 12/29
    assert not _alt_text_ok(main, alt)                             # 按占比：0.41 < 0.52 - 0.05
    assert _alt_text_ok(main, alt, 1) and _alt_text_ok(main, [hi] * 11 + [lo] * 18, 1)
    assert not _alt_text_ok(main, [hi] * 10 + [lo] * 19, 1)
    assert "alt_text_count_slack" not in AlignRefParams().model_dump()
    assert AlignRefParams(alt_text_count_slack=1).model_dump()["alt_text_count_slack"] == 1


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_row_segment_alt_cells_table(tmp_path, monkeypatch):
    """表里带 cells 的行 → 这列多出一份整列写定的备选（带 alt_cells 标记，夹注 a/b 照写）；col_h 对不上不出。"""
    from open_guji_cv.core.spec import column_key
    from open_guji_cv.core.step import STEPS, RunContext
    from open_guji_cv.steps.row_segment import ALT_CELLS_FLAG, RowSegmentParams
    book = make_book(expected_cols=4, chars_per_line=21)
    ctx, out = run_keben_chain(tmp_path, monkeypatch, book=book, through="row_segment", h=2000,
                               n_cols=4, w=500, period=100, col_n_chars={4: 3, 3: 7, 2: 12, 1: 5})
    col = next(c for c in out["cells"].columns if c.ok and len(c.cells) > 3)
    h = ctx.image("column_image", column_key(1, col.col)).shape[0]
    x0, x1 = col.content_x
    xm = (x0 + x1) / 2
    cells = [{"slot": 1, "sub": None, "kind": "char", "x0": x0, "x1": x1, "y0": 0, "y1": 150},
             {"slot": 2, "sub": "a", "kind": "jiazhu_a", "x0": xm, "x1": x1, "y0": 150, "y1": 220},
             {"slot": 2, "sub": "b", "kind": "jiazhu_b", "x0": x0, "x1": xm, "y0": 150, "y1": 220},
             {"slot": 3, "sub": None, "kind": "char", "x0": x0, "x1": x1, "y0": 220, "y1": 400}]

    def run(col_h, **kw):
        t = tmp_path / f"cells_{col_h}.jsonl"
        t.write_text(json.dumps({"vol": book.id, "page": 1, "col": col.col, "col_h": col_h, "cells": cells, **kw}) + "\n",
                     encoding="utf-8")
        p = RowSegmentParams(cut_judge="rule", alt_cuts=str(t))
        c2 = RunContext(ctx.book, ctx.store, ctx.cache, params={"row_segment": p}, log=lambda s: None)
        return STEPS["row_segment"].run_page(c2, 1)["cells"]

    got = run(h)
    alt = [c for c in got.alt_columns if c.col == col.col]
    assert len(alt) == 1 and ALT_CELLS_FLAG in alt[0].flags
    assert [(x.slot, x.sub) for x in alt[0].cells] == [(1, None), (2, "a"), (2, "b"), (3, None)]
    assert [c.cells for c in got.columns] == [c.cells for c in out["cells"].columns]     # 主切法不动
    assert not [c for c in run(h + 50).alt_columns if c.col == col.col]                 # 列图高变了不套
    assert alt[0].origin is None and "origin" not in alt[0].model_dump()                # 旧表行不写来源，产物不变
    m = [c for c in run(h, src="model:g4").alt_columns if c.col == col.col]
    assert [c.origin for c in m] == ["model"] and m[0].cells == alt[0].cells             # 模型出的表行记来源


def test_alt_note_region_pick():
    """seed_admit.alt_note_region：备选把主切法并成大字的小注劈开了，小注范围外不更差就换（脉经 01 40:3「即穴也太淵」）。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit import ALT_ADMIT_MIN_GAIN, _pick_alt_cols, _note_spans

    def rec(s, sub, ok, ch="甲"):
        return AdmitRec(id=f"b:1:1:{s}{sub or ''}", slot=s, sub=sub, admit=ok, char=ch if ok else None,
                        channel="match_ref" if ok else None)

    def ch(s, sub, y0, y1):
        return NS(slot=s, sub=sub, bbox_page=(0, y0, 10, y1), patch_key="k")
    # 主切法：1–3 大字放行，4、5 是并成大字的小注（待审）
    main = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec(1, None, 1), rec(2, None, 1), rec(3, None, 1),
                                                                rec(4, None, 0), rec(5, None, 0)])])
    cm = NS(columns=[NS(col=1, chars=[ch(s, None, 100 * s - 100, 100 * s) for s in range(1, 6)])])
    # 备选：1–3 同，4a/4b/5a/5b 小注，待审 3 格（比主切法多 1）
    alt = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec(1, None, 1), rec(2, None, 1), rec(3, None, 1),
                                                               rec(4, "a", 1, "乙"), rec(4, "b", 0), rec(5, "a", 0),
                                                               rec(5, "b", 0)])])
    ca = NS(columns=[NS(col=1, chars=[ch(s, None, 100 * s - 100, 100 * s) for s in range(1, 4)]
                        + [ch(4, "a", 300, 400), ch(4, "b", 300, 400), ch(5, "a", 400, 500), ch(5, "b", 400, 500)])])
    ref = PageAlignRef(page=1)
    assert ALT_ADMIT_MIN_GAIN >= 1
    assert _note_spans(ca, 1) == [(300, 500)]
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca) == []                     # 缺省关：待审多了不换
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca, note_region=True) == [1]
    # 主切法在小注范围里放出了备选没放的字：不换
    main.columns[0].chars[3] = rec(4, None, 1, "丙")
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca, note_region=True) == []
    main.columns[0].chars[3] = rec(4, None, 0)
    # 小注范围外备选待审多了：不换
    alt.columns[0].chars[2] = rec(3, None, 0)
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca, note_region=True) == []
    alt.columns[0].chars[2] = rec(3, None, 1)
    # 主切法这里本来就认出了小注：照常比，不走这条
    cm.columns[0].chars[3] = ch(4, "a", 300, 400)
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca, note_region=True) == []


def test_alt_note_region_param_off_by_default_not_in_dump():
    from open_guji_cv.steps.seed_admit import SeedAdmitParams
    assert "alt_note_region" not in SeedAdmitParams().model_dump()
    assert SeedAdmitParams(alt_note_region=True).model_dump()["alt_note_region"] is True


def test_alt_big_region_pick():
    """alt_note_region 反方向：主切法把大字劈成 a/b、备选同处一个放行的大字格（脉经 01 41:1「脉」→「永」「月」）。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit import _pick_alt_cols

    def rec(s, sub, ok, ch="甲"):
        return AdmitRec(id=f"b:1:1:{s}{sub or ''}", slot=s, sub=sub, admit=ok, char=ch if ok else None,
                        channel="match_ref" if ok else None)

    def ch(s, sub, y0, y1):
        return NS(slot=s, sub=sub, bbox_page=(0, y0, 10, y1), patch_key="k")
    main = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec(1, None, 1), rec(2, "a", 1, "永"), rec(2, "b", 1, "月"),
                                                                rec(3, None, 1)])])
    cm = NS(columns=[NS(col=1, chars=[ch(1, None, 0, 100), ch(2, "a", 100, 200), ch(2, "b", 105, 195),
                                      ch(3, None, 200, 300)])])
    alt = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec(1, None, 1), rec(2, None, 1, "脉"), rec(3, None, 1)])])
    ca = NS(columns=[NS(col=1, chars=[ch(1, None, 0, 100), ch(2, None, 100, 200), ch(3, None, 200, 300)])])
    ref = PageAlignRef(page=1)
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca) == []
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca, note_region=True) == [1]
    alt.columns[0].chars[1] = rec(2, None, 0)                    # 备选那个大字没放行：不换
    assert _pick_alt_cols([1], main, alt, ref, ref, cm, ca, note_region=True) == []


# ── YOLO 整列格表的小注两侧拆并（CV2 2026-11-29，脉经第 2 册 25:4／25:5）──────────────────────────────
def _yac_cells():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("yacells", Path(__file__).parents[2] / "scripts" / "yolo_alt_cells.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_fix_note_sides_merges_fragment_and_splits_tall():
    import numpy as np
    m = _yac_cells()
    img = np.full((1000, 100), 255, np.uint8)
    for k in range(6):                                  # 两侧各 6 个小字，字高 80，格高 100
        img[100 * k + 110:100 * k + 190, 55:95] = 0     # a 侧（右）
        img[100 * k + 110:100 * k + 190, 5:45] = 0      # b 侧（左）
    big = {"slot": 1, "sub": None, "kind": "char", "x0": 0.0, "x1": 100.0, "y0": 0.0, "y1": 100.0}
    a_ys = [100, 200, 300, 400, 500, 600, 700]
    b_ys = [100, 200, 250, 300, 500, 600, 700]          # b：第 2 字被 YOLO 劈成两块；第 4、5 字框成一块
    cells = [big]
    cells += [{"slot": 2 + j, "sub": "a", "kind": "jiazhu_a", "x0": 50.0, "x1": 100.0, "y0": float(y0), "y1": float(y1)}
              for j, (y0, y1) in enumerate(zip(a_ys, a_ys[1:]))]
    cells += [{"slot": 2 + j, "sub": "b", "kind": "jiazhu_b", "x0": 0.0, "x1": 50.0, "y0": float(y0), "y1": float(y1)}
              for j, (y0, y1) in enumerate(zip(b_ys, b_ys[1:]))]
    cells.append({"slot": 8, "sub": None, "kind": "char", "x0": 0.0, "x1": 100.0, "y0": 700.0, "y1": 800.0})
    got = m.fix_note_sides(cells, img)
    b = [(c["y0"], c["y1"]) for c in got if c["sub"] == "b"]
    assert len(b) == 6 and b[1] == (200.0, 300.0)
    assert 390 <= b[2][1] <= 410 and b[3][0] == b[2][1]   # 拆在两字之间的白行
    assert [c["slot"] for c in got if c["sub"] is None] == [1, 8]
    assert m.fix_note_sides([big], img) == [big]         # 没有小注的列原样


def test_fix_note_sides_keeps_real_short_char_and_blank_tail():
    import numpy as np
    m = _yac_cells()
    med = 100.0
    prof = np.zeros(1000)
    prof[110:190] = 10
    prof[220:230] = 10                                  # 「一」：扁，自成一格（格高 50），跟上下字之间有白
    prof[310:390] = 10
    assert m._regularize([100, 200, 250, 400], prof, med) == [100, 200, 250, 400]   # 并哪边墨都超一字高
    prof3 = np.zeros(1000)
    prof3[110:150] = 10
    prof3[160:190] = 10                                 # 一个字被劈成 100–150、150–200 两块
    assert m._regularize([100, 150, 200, 300], prof3, med) == [100, 200, 300]
    prof2 = np.zeros(1000)
    prof2[110:190] = 10                                 # 一字＋下面一大段空白：不拆
    assert m._regularize([100, 300], prof2, med) == [100, 300]


def test_drop_tail_fragment_beyond_frame():
    import numpy as np
    m = _yac_cells()
    img = np.full((1000, 100), 255, np.uint8)
    img[810:890, 10:90] = 0                              # 第 9 格的字
    img[950:990, 10:90] = 0                              # 版框下沿（930）以下的碎墨
    cells = [{"slot": k + 1, "sub": None, "kind": "char", "x0": 0.0, "x1": 100.0,
              "y0": 100.0 * k, "y1": 100.0 * (k + 1)} for k in range(9)]
    tail = {"slot": 10, "sub": None, "kind": "char", "x0": 0.0, "x1": 100.0, "y0": 900.0, "y1": 950.0}
    got = m.drop_tail_fragment(cells + [tail], 930.0, 100.0, img)
    assert got == cells                                  # 框内没墨、越出下沿、矮：丢
    img[902:928, 10:90] = 0                              # 框内有一截墨（真字的下半）：不丢
    tail2 = {**tail, "y0": 900.0, "y1": 950.0}
    assert m.drop_tail_fragment(cells + [tail2], 930.0, 100.0, img)[-1] == tail2   # 并进去超 1.3 字距：留着
    short = cells[:-1] + [{**cells[-1], "y0": 830.0}]
    got = m.drop_tail_fragment(short + [tail2], 930.0, 100.0, img)
    assert len(got) == 9 and (got[-1]["y0"], got[-1]["y1"]) == (830.0, 950.0)     # 能并就并
    tall = {**tail, "y1": 1000.0}                        # 不矮（≥0.6 字距）：不动
    assert m.drop_tail_fragment(cells + [tall], 930.0, 100.0, img)[-1] == tall
    inside = {**tail, "y1": 925.0}                       # 没越出下沿：不动
    assert m.drop_tail_fragment(cells + [inside], 930.0, 100.0, img)[-1] == inside
    assert m.drop_tail_fragment(cells, None, 100.0, img) == cells


def test_drop_empty_cells_big_and_note():
    import numpy as np
    m = _yac_cells()
    img = np.full((600, 100), 255, np.uint8)
    img[110:190, 10:90] = 0                              # 1 号大字
    img[310:390, 10:90] = 0                              # 3 号大字；2 号（200–300）空
    img[410:440, 55:95] = 0                              # 小注 a 侧两字
    img[460:490, 55:95] = 0
    img[410:440, 5:45] = 0                               # b 侧一字，第二格空
    big = lambda s, y0, y1: {"slot": s, "sub": None, "kind": "char", "x0": 0.0, "x1": 100.0, "y0": y0, "y1": y1}
    note = lambda s, sub, y0, y1: {"slot": s, "sub": sub, "kind": "jiazhu_" + sub,
                                   "x0": 50.0 if sub == "a" else 0.0, "x1": 100.0 if sub == "a" else 50.0,
                                   "y0": y0, "y1": y1}
    cells = [big(1, 100.0, 200.0), big(2, 200.0, 300.0), big(3, 300.0, 400.0),
             note(4, "a", 400.0, 450.0), note(5, "a", 450.0, 500.0), note(4, "b", 400.0, 450.0), note(5, "b", 450.0, 500.0)]
    got = m.drop_empty_cells(cells, img)
    bigs = [(c["slot"], c["y0"], c["y1"]) for c in got if c["sub"] is None]
    assert bigs == [(1, 100.0, 250.0), (2, 250.0, 400.0)]          # 空格平分给上下邻格，格号重排
    b = [(c["slot"], c["y0"], c["y1"]) for c in got if c["sub"] == "b"]
    assert b == [(3, 400.0, 500.0)]                                # b 侧空格并进同侧上一格
    assert [c["slot"] for c in got if c["sub"] == "a"] == [3, 4]
    img2 = img.copy()
    img2[200:300] = 255
    img2[285:299, 52:98] = 0                                       # 对侧伸过来的笔画（过半在格外）不算本格的墨
    assert m._ink_rows(img2 < 128, note(5, "b", 290.0, 330.0), 0, 100) == 0
    ok = [big(1, 100.0, 200.0), big(2, 300.0, 400.0)]
    assert m.drop_empty_cells(ok, img) == ok


def test_snap_big_bounds_moves_off_protruding_stroke_only():
    import numpy as np
    m = _yac_cells()
    img = np.full((500, 100), 255, np.uint8)
    img[110:205, 30:70] = 0                              # 1 号字的竖笔伸过界（200）5 行
    img[215:290, 20:80] = 0                              # 2 号字
    img[310:340, 10:90] = 0                              # 3 号「三」：三横，中间有白缝
    img[350:360, 10:90] = 0
    img[370:395, 10:90] = 0
    img[405:490, 20:80] = 0
    cells = [{"slot": k + 1, "sub": None, "kind": "char", "x0": 0.0, "x1": 100.0,
              "y0": float(y0), "y1": float(y1)} for k, (y0, y1) in enumerate([(100, 200), (200, 300), (300, 400), (400, 500)])]
    got = m.snap_big_bounds(cells, img)
    assert got[0]["y1"] == got[1]["y0"] and 205 <= got[0]["y1"] <= 215   # 挪到伸出的笔画下面
    assert got[2]["y1"] == 400.0 and got[1]["y1"] == 300.0                 # 界在白缝里：不动
    img[396:404, 40:45] = 0                              # 「三」末横与下字相连、两边各半：不动
    img[392:408, 40:45] = 0
    got = m.snap_big_bounds(cells, img)
    assert got[2]["y1"] == 400.0


def test_seed_admit_no_cand_pins_alt_cols_not_disk(tmp_path, monkeypatch):
    """CV3 12-02（脉经 2:37:1:3）：没有候选列的页，步内读人裁绑定（page_state→alt_cols_of）按 align_ref 定的列算，
    不读磁盘上一轮 char_decide 留下的 alt_cols——否则同一事件步内步外绑定不同、结果取决于上一轮磁盘状态。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.products.alt_view import alt_cols_of
    from open_guji_cv.products.kinds.recog import PageAdmit, PageAlignRef
    from open_guji_cv.products.store import ProductStore
    from open_guji_cv.steps import seed_admit as SA
    st = ProductStore(tmp_path / "products")
    st.write("b", "seed_admit", "p0003", {"seed_admit": PageAdmit(page=3, alt_cols=[2])})     # 上一轮磁盘上的陈旧备选列
    assert alt_cols_of("b", 3, st) == frozenset({2})
    seen = {}

    class Ctx:
        book = NS(id="b")

        def product(self, kind, page):
            return PageAlignRef(page=page)           # 本步上游：没有候选列、没挑列

        def params_for(self, step):
            return NS(alt_pick_k=0)

    def fake_run_page(self, ctx, page):
        seen["cols"] = alt_cols_of("b", 3, st)
        return {SA.ADMIT_STEP_ACTIVE: PageAdmit(page=page)}
    monkeypatch.setattr(SA.SeedAdmitStep, "_run_page", fake_run_page)
    SA.SeedAdmitStep()._run_page_alt(Ctx(), 3)
    assert seen["cols"] == frozenset()               # 步内：钉住 align_ref 的列（空），不读磁盘上的 {2}
    assert alt_cols_of("b", 3, st) == frozenset({2})  # 钉住只在这一页这一遍里


def test_alt_select_skip_held_new_gate_cannot_flip_column():
    """`alt_select_skip_held`：收紧闸退下来的待审格（demoted_from.by／lane_skip.why 在名单里）不算待审，
    新闸只放→审、不会因主切法多一格待审把整列翻去备选（脉经1 1:48:8:13 疾→喉：待审 5→4 的差被一格 variant_emb 凑成 2）。"""
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, CoordRec, PageAdmit, PageAlignRef
    from open_guji_cv.steps.seed_admit import SeedAdmitParams, _pick_alt_cols
    from open_guji_cv.steps.seed_admit_altcut import tighten_held

    def col(c, n_ok, n_rev, held=None):
        recs = [AdmitRec(id=f"b:1:{c}:{i + 1}", slot=i + 1, admit=True, channel="match_ref", char="甲") for i in range(n_ok)]
        for i in range(n_rev):
            r = AdmitRec(id=f"b:1:{c}:{n_ok + i + 1}", slot=n_ok + i + 1)
            if held and i < held[0]:
                r.evidence = held[1]
            recs.append(r)
        return ColumnAdmit(col=c, chars=recs)
    ref = PageAlignRef(page=1, coord=[CoordRec(id="b:1:1:1", col=1, slot=1, ref_char="甲")])
    alt = PageAdmit(page=1, columns=[col(1, 9, 1)])
    ev_skip = {"lane_skip": {"lane": "rare_ref", "why": "variant_emb"}}
    ev_dem = {"demoted_from": {"channel": "match_ref", "by": "variant_tie"}}
    plain = PageAdmit(page=1, columns=[col(1, 7, 3)])                      # 主 3 待审、备选 1：差 2 → 本来就换
    assert _pick_alt_cols([1], plain, alt, ref, ref, None, None) == [1]
    main1 = PageAdmit(page=1, columns=[col(1, 8, 2)])                      # 主 2 待审：差 1，不换
    assert _pick_alt_cols([1], main1, alt, ref, ref, None, None) == []
    for ev in (ev_skip, ev_dem):                                           # 其中 1 格是收紧闸退的：差 2，缺省（不跳过）会翻列
        m = PageAdmit(page=1, columns=[col(1, 7, 3, held=(1, ev))])
        assert _pick_alt_cols([1], m, alt, ref, ref, None, None) == [1]
        assert _pick_alt_cols([1], m, alt, ref, ref, None, None, skip_held=True) == []     # 跳过：主 2 待审，差 1，不翻
    # 名单外的 lane_skip／降级遍照常算待审
    other = PageAdmit(page=1, columns=[col(1, 7, 3, held=(3, {"lane_skip": {"lane": "seal", "why": "page_shift"}}))])
    assert _pick_alt_cols([1], other, alt, ref, ref, None, None, skip_held=True) == [1]
    r = AdmitRec(id="x", slot=1, evidence=ev_skip)
    assert tighten_held(r) and not tighten_held(AdmitRec(id="x", slot=1, admit=True, evidence=ev_skip))
    assert "alt_select_skip_held" not in SeedAdmitParams.model_fields
    assert "alt_select_skip_held" not in SeedAdmitParams().model_dump()
    assert SeedAdmitParams(alt_select_skip_held=True).model_dump() == SeedAdmitParams().model_dump()
    with pytest.raises(ValueError, match="退役"):
        SeedAdmitParams(alt_select_skip_held=False)


def test_merged_lost_counts_ref_backed_merges():
    """主切一格罩住备选两个上下叠着、且配上参照字的格，才记丢字；整理本字数没多、左右两半都不记。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.seed_admit_altcut import _merged_lost

    def chars(*boxes):
        return NS(columns=[NS(col=1, chars=[NS(id=i, bbox_page=list(b)) for i, b in boxes])])

    def ref(**ops):
        return NS(chars=[NS(id=i, col=1, align_op=op, align_char="字") for i, op in ops.items()])

    main = chars(("m", (0, 0, 100, 200)))
    stacked = chars(("a", (0, 0, 100, 100)), ("b", (0, 100, 100, 200)))
    side = chars(("a", (50, 0, 100, 200)), ("b", (0, 0, 50, 200)))
    both = ref(a="equal", b="replace")
    assert _merged_lost(main, stacked, ref(m="replace"), both, 1) == 1
    assert _merged_lost(main, stacked, ref(m="equal"), ref(a="equal", b="replace"), 1) == 0
    assert _merged_lost(main, side, ref(m="replace"), both, 1) == 0
    assert _merged_lost(main, stacked, ref(m="replace"), ref(a="equal", b="insert"), 1) == 0
