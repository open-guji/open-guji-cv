"""第四步多备选挑路（`seed_admit.alt_pick_k`，CV4 2026-12-01，跨板块接口第二节）。

- `PageAdmit.alt_cols` 两种形状：旧 `[列]`（读作 a1）与 `{列: alt_id}`；全 a1 一律落成 `[列]`，单份备选逐字节同旧；
- 读口 `alt_cols_of`／`resolve_patch_key`／`read_view` 按 (列, alt_id) 取，同一列两份／三份各自正确、不互相覆盖；
- `alt_slot_guard` 错位检查与 4c 列旗按 (列, alt_id) 分开认，a2／a3 不连带 a1；
- 新参数缺省关、关时不进参数 dump。
"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类与步骤
from open_guji_cv.products.alt_id import AltCols, alt_cols_map, alt_cols_of_raw, alt_ids_of
from open_guji_cv.products.alt_view import _read_cols, alt_patch_key, draft_for, with_alt_ref
from open_guji_cv.products.kinds.recog import (AdmitRec, AltDraft, AltMore, ColumnAdmit, CoordRec, PageAdmit,
                                               PageAlignRef)
from open_guji_cv.steps.seed_admit_altcut import _merge_admit, best_alt_per_col, shifted_alt_cols


def _dump(pa: PageAdmit) -> dict:
    return json.loads(json.dumps(pa.model_dump(mode="json")))


# ── ① alt_cols 形状 ────────────────────────────────────────────────────────────────────────
def test_alt_cols_shapes_roundtrip():
    assert "alt_cols" not in _dump(PageAdmit(page=1))
    assert _dump(PageAdmit(page=1, alt_cols=[5, 2]))["alt_cols"] == [5, 2]                    # 旧形状原样
    assert _dump(PageAdmit(page=1, alt_cols={5: "a1", 2: "a1"}))["alt_cols"] == [2, 5]        # 全 a1 落成旧形状
    d = _dump(PageAdmit(page=1, alt_cols={5: "a2", 2: "a1", 7: "a3"}))
    assert d["alt_cols"] == {"2": "a1", "5": "a2", "7": "a3"}                                 # 落盘键是串
    back = PageAdmit.model_validate(d)                                                         # 读回键转 int
    assert alt_cols_map(back.alt_cols) == {2: "a1", 5: "a2", 7: "a3"}
    assert alt_cols_map(PageAdmit.model_validate({"page": 1, "alt_cols": [3, 4]}).alt_cols) == {3: "a1", 4: "a1"}
    assert alt_cols_map(None) == {} and alt_cols_map([]) == {}


def test_alt_shadow_not_dumped_when_empty():
    assert "alt_shadow" not in _dump(PageAdmit(page=1))
    assert _dump(PageAdmit(page=1, alt_shadow={3: "a2"}))["alt_shadow"] == {"3": "a2"}


# ── ② 读口 ────────────────────────────────────────────────────────────────────────────────
def test_alt_patch_key_per_col_alt_id():
    cols = alt_cols_of_raw({"2": "a2", "3": "a3", "4": "a1"})
    assert isinstance(cols, AltCols) and alt_ids_of(cols) == {2: "a2", 3: "a3", 4: "a1"}
    assert alt_patch_key("p0001c02s5", cols) == "p0001c02s5alt2"
    assert alt_patch_key("p0001c03s5a", cols) == "p0001c03s5alt3a"
    assert alt_patch_key("p0001c04s5", cols) == "p0001c04s5alt"
    assert alt_patch_key("p0001c09s5", cols) == "p0001c09s5"                                   # 没换的列原样
    # 全 a1（旧形状）：ids 为 None，与旧写法逐一相同
    old = alt_cols_of_raw([2])
    assert alt_ids_of(old) is None and alt_patch_key("p0001c02s5", old) == "p0001c02s5alt"
    assert alt_patch_key("p0001c02s5", frozenset({2})) == "p0001c02s5alt"


def test_read_cols_both_shapes(tmp_path):
    f = tmp_path / "p0001.json"
    f.write_text(json.dumps({"alt_cols": {"3": "a2", "5": "a1"}}), encoding="utf-8")
    got = _read_cols(str(f), 1)
    assert got == frozenset({3, 5}) and got.ids == {3: "a2", 5: "a1"}
    g = tmp_path / "p0002.json"
    g.write_text(json.dumps({"alt_cols": [3, 5]}), encoding="utf-8")
    got = _read_cols(str(g), 1)
    assert got == frozenset({3, 5}) and got.ids == {3: "a1", 5: "a1"} and alt_ids_of(got) is None


def _coord(col, ch):
    return CoordRec(id=f"b:1:{col}:1", col=col, slot=1, ref_char=ch)


def _ref():
    main = [_coord(1, "主"), _coord(2, "主")]
    ref = PageAlignRef(page=1, coord=main, coord_cols=[1, 2], alt_cand=[1, 2],
                       alt_draft=AltDraft(coord=[_coord(1, "甲"), _coord(2, "甲")], coord_cols=[1, 2]),
                       alt_more={"a2": AltMore(cand=[1], draft=AltDraft(coord=[_coord(1, "乙")], coord_cols=[1])),
                                 "a3": AltMore(cand=[1, 2], draft=AltDraft(coord=[_coord(1, "丙"), _coord(2, "丙")],
                                                                           coord_cols=[1, 2]))})
    return ref


def test_with_alt_ref_each_alt_id_own_draft():
    ref = _ref()
    assert draft_for(ref, "a1")[0] == [1, 2] and draft_for(ref, "a2")[0] == [1] and draft_for(ref, "a4") == ([], None)
    chars = lambda r: {c.col: c.ref_char for c in r.coord}  # noqa: E731
    assert chars(with_alt_ref(ref, {1, 2})) == {1: "甲", 2: "甲"}                       # 缺省 a1，与单份同
    assert chars(with_alt_ref(ref, {1, 2}, "a1")) == {1: "甲", 2: "甲"}
    assert chars(with_alt_ref(ref, {1}, "a2")) == {1: "乙", 2: "主"}                     # a2 不被 a1／a3 盖掉
    assert chars(with_alt_ref(ref, {1, 2}, "a3")) == {1: "丙", 2: "丙"}
    mixed = with_alt_ref(ref, {1, 2}, {1: "a2", 2: "a3"})
    assert chars(mixed) == {1: "乙", 2: "丙"} and mixed.alt_cols == [1, 2]
    assert chars(ref) == {1: "主", 2: "主"}                                             # 原对象不被改
    # a2 草稿里没有的列（2 不在 a2 候选里）：留主切法
    assert chars(with_alt_ref(ref, {1, 2}, "a2")) == {1: "乙", 2: "主"}


def test_align_ref_alt_more_not_dumped_when_empty():
    assert "alt_more" not in PageAlignRef(page=1).model_dump(mode="json")
    back = PageAlignRef.model_validate(_ref().model_dump(mode="json"))
    assert set(back.alt_more) == {"a2", "a3"} and back.alt_more["a2"].cand == [1]


# ── ③ 错位检查／列旗按 (列, alt_id) ─────────────────────────────────────────────────────────
def _cell(slot, y0, y1):
    return NS(slot=slot, sub=None, y0=y0, y1=y1)


def _col(n, top=0, h=100):
    return [_cell(i + 1, top + i * h, top + (i + 1) * h) for i in range(n)]


def test_shifted_alt_cols_per_alt_id():
    main = _col(20, top=100)
    good = _col(20, top=100)
    shifted = [_cell(1, 0, 101)] + [_cell(i + 2, 100 + i * 100, 200 + i * 100) for i in range(20)]
    cells = NS(columns=[NS(col=10, cells=main)],
               alt_columns=[NS(col=10, alt_id="a1", cells=good), NS(col=10, alt_id="a2", cells=shifted)])
    assert shifted_alt_cols(cells, {10}) == set()                       # a2 错位不连带 a1
    assert shifted_alt_cols(cells, {10}, alt_id="a1") == set()
    assert shifted_alt_cols(cells, {10}, alt_id="a2") == {10}
    assert shifted_alt_cols(cells, {10}, alt_id={10: "a2"}) == {10}
    assert shifted_alt_cols(cells, {10}, alt_id="a3") == set()
    # 反过来 a1 错位、a2 好：a1 判错位，a2 不判
    cells2 = NS(columns=cells.columns, alt_columns=[NS(col=10, alt_id="a1", cells=shifted),
                                                    NS(col=10, alt_id="a2", cells=good)])
    assert shifted_alt_cols(cells2, {10}) == {10} and shifted_alt_cols(cells2, {10}, alt_id="a2") == set()
    # 没有 alt_id 字段（单份旧产物）读作 a1，与旧写法同
    old = NS(columns=cells.columns, alt_columns=[NS(col=10, cells=shifted)])
    assert shifted_alt_cols(old, {10}) == {10}


def test_jiazhu_uneven_spans_per_alt_id(monkeypatch):
    from open_guji_cv.steps import seed_admit_cell_state as cs
    cells = NS(columns=[NS(col=4, flags=["jiazhu_uneven:1-2"])],
               alt_columns=[NS(col=4, alt_id="a1", flags=["jiazhu_uneven:3-4"]),
                            NS(col=4, alt_id="a2", flags=["jiazhu_uneven:5-6"])])
    monkeypatch.setattr(cs, "_opt", lambda ctx, kind, page: cells)
    assert cs.jiazhu_uneven_spans(None, 1) == {4: [(1, 2), (3, 4)]}     # 没钉：主切法＋a1，a2 的不连带
    ctx2 = NS(alt_id=lambda page: "a2")                                   # AltView 钉住 a2 那一遍
    assert cs.jiazhu_uneven_spans(ctx2, 1) == {4: [(1, 2), (5, 6)]}
    ctx1 = NS(alt_id=lambda page: None)
    assert cs.jiazhu_uneven_spans(ctx1, 1) == {4: [(1, 2), (3, 4)]}


# ── ④ 合并与挑路 ───────────────────────────────────────────────────────────────────────────
def _adm(ch_by_col: dict[int, list[tuple[bool, str]]], page=1) -> PageAdmit:
    cols = []
    for col, items in ch_by_col.items():
        cols.append(ColumnAdmit(col=col, chars=[
            AdmitRec(id=f"b:{page}:{col}:{i + 1}", slot=i + 1, admit=a, char=c) for i, (a, c) in enumerate(items)]))
    n_a = sum(1 for c in cols for r in c.chars if r.admit)
    n_r = sum(1 for c in cols for r in c.chars if not r.admit)
    return PageAdmit(page=page, n_auto=n_a, n_review=n_r, columns=cols)


def test_merge_admit_multi_alt_and_single_unchanged():
    main = _adm({1: [(False, "x")] * 3, 2: [(False, "x")] * 3})
    a1 = _adm({1: [(True, "甲")] * 3, 2: [(True, "甲")] * 3})
    a2 = _adm({1: [(True, "乙")] * 3, 2: [(False, "乙")] * 3})
    one = _merge_admit(main, a1, [1, 2])
    assert one.alt_cols == [1, 2] and one.n_auto == 6 and [c.chars[0].char for c in one.columns] == ["甲", "甲"]
    mix = _merge_admit(main, {"a1": a1, "a2": a2}, {1: "a2", 2: "a1"})
    assert _dump(mix)["alt_cols"] == {"1": "a2", "2": "a1"}
    assert [c.chars[0].char for c in mix.columns] == ["乙", "甲"] and mix.n_auto == 6 and mix.n_review == 0
    allone = _merge_admit(main, {"a1": a1, "a2": a2}, {1: "a1", 2: "a1"})
    assert _dump(allone)["alt_cols"] == [1, 2]                          # 全 a1 仍是旧形状
    assert _merge_admit(main, {"a1": a1}, {}) is main


def test_best_alt_per_col_picks_least_pending_then_lower_id():
    main = _adm({1: [(False, "x")] * 4, 2: [(False, "x")] * 4})
    a1 = _adm({1: [(True, "甲")] * 2 + [(False, "甲")] * 2, 2: [(True, "甲")] * 3 + [(False, "甲")]})
    a2 = _adm({1: [(True, "乙")] * 3 + [(False, "乙")], 2: [(True, "乙")] * 3 + [(False, "乙")]})
    a3 = _adm({1: [(True, "丙")] * 4, 2: [(True, "丙")] * 3 + [(False, "丙")]})
    ref = PageAlignRef(page=1)
    got = best_alt_per_col({1: [("a1", a1, ref), ("a2", a2, ref), ("a3", a3, ref)],
                            2: [("a1", a1, ref), ("a2", a2, ref), ("a3", a3, ref)]}, main, ref)
    assert got == {1: "a3", 2: "a1"}                                    # 待审相同取序号小的
    assert best_alt_per_col({3: [("a1", a1, ref)]}, main, ref) == {3: "a1"}


# ── 参数 ───────────────────────────────────────────────────────────────────────────────────
def test_params_dump_unchanged_when_off():
    from open_guji_cv.steps.align_ref import AlignRefParams
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    d = SeedAdmitParams().model_dump()
    assert "alt_pick_k" not in d and "alt_pick_swap" not in d
    on = SeedAdmitParams(alt_pick_k=3).model_dump()
    assert on["alt_pick_k"] == 3 and on["alt_pick_swap"] is False
    assert "alt_more" not in AlignRefParams().model_dump()     # 缺省开（12-21）：缺省不进 dump
    assert AlignRefParams(alt_more=False).model_dump()["alt_more"] is False
