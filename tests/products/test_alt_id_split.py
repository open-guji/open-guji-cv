"""一列多份备选（row_segment `alt_k`）在第三步按 alt_id 分键（CV3，2026-12-01；跨板块接口第二节）。

字块键：a1 仍是 `…alt`（与只有一份时逐字节同），a2 起 `…alt2`、`…alt3`，半格 sub 在最后。第三步各小步对每份各跑一遍，
产出的备选列带来源列的 `alt_id`；来源没有 `alt_id`（旧产物）时产出不带这个键。数据全在测试里造。"""
from __future__ import annotations

import numpy as np
import pytest

from open_guji_cv.core import spec as S
from open_guji_cv.products.alt_id import alt_groups, carry_alt_id
from open_guji_cv.products.alt_view import AltView, alt_override, alt_patch_key
from open_guji_cv.products.kinds.chars import ColumnChars, PageChars
from open_guji_cv.products.kinds.read import ColumnCand, ColumnFinal, ColumnNear, ColumnTraits
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec, PageMatch

from helpers import make_book, make_ctx, page_chars, page_match, run_steps, write_product
from test_alt_columns_read import _alt_chars, _ink_at
from test_glyph_near_rr_shape import model_file  # noqa: F401
from test_rr_shape import ba, ren, ru


def test_keys():
    assert S.alt_cell_key(12, 3, 5) == S.alt_cell_key(12, 3, 5, "a1") == "p0012c03s5alt"
    assert S.alt_cell_key(12, 3, 5, "a2") == "p0012c03s5alt2" and S.alt_cell_key(12, 3, -1, "a11") == "p0012c03s-1alt11"
    assert S.parse_alt_key("p0012c03s5alta") == ("p0012c03s5", "a1", "a")
    assert S.parse_alt_key("p0012c03s5alt2b") == ("p0012c03s5", "a2", "b")
    assert S.parse_alt_key("p0012c03s5alt13") == ("p0012c03s5", "a13", "")
    assert S.parse_alt_key("p0012c03s5a") == ("p0012c03s5", None, "a") and S.parse_alt_key("p0012c03s5") == ("p0012c03s5", None, "")
    assert S.split_alt_key("p0012c03s5alt3a") == ("p0012c03s5", True, "a") and S.split_alt_key("p0012c03s5b") == ("p0012c03s5", False, "b")
    with pytest.raises(ValueError):
        S.alt_tag("b2")
    assert alt_patch_key("p0012c03s5a", {3}) == "p0012c03s5alta"                       # 缺省 a1：与旧键同
    assert alt_patch_key("p0012c03s5a", {3}, "a2") == "p0012c03s5alt2a"
    assert alt_patch_key("p0012c03s5", {3, 4}, {3: "a3"}) == "p0012c03s5alt3" and alt_patch_key("p0012c04s5", {3, 4}, {3: "a3"}) == "p0012c04s5alt"
    assert alt_patch_key("p0012c05s5", {3}, "a2") == "p0012c05s5"                      # 没换的列原样


def test_groups_and_carry():
    cols = [ColumnChars(col=1, ok=True), ColumnChars(col=1, ok=True, alt_id="a2"), ColumnChars(col=2, ok=True, alt_id="a1"),
            ColumnChars(col=2, ok=True, alt_id="a10")]
    g = alt_groups(cols)
    assert [(a, [c.col for c in cs]) for a, cs in g] == [("a1", [1, 2]), ("a2", [1]), ("a10", [2])]
    assert alt_groups([]) == []
    for cls in (ColumnMatch, ColumnNear, ColumnCand, ColumnTraits, ColumnFinal, ColumnChars):
        kw = {"ok": True} if cls is ColumnChars else {}
        assert "alt_id" not in cls(col=1, **kw).model_dump(mode="json")                # 没有就不落盘
        assert cls(col=1, alt_id="a2", **kw).model_dump(mode="json")["alt_id"] == "a2"
    out = carry_alt_id([ColumnCand(col=1)], [cols[0]])
    assert out[0].alt_id is None and "alt_id" not in out[0].model_dump(mode="json")    # 来源没带：产出逐字节同旧
    assert carry_alt_id([ColumnCand(col=1)], [cols[1]])[0].alt_id == "a2"


def test_alt_view_reads_the_pinned_alt(tmp_path):
    book = make_book("tbook")
    ctx = make_ctx(tmp_path, book, raw={1: np.full((400, 300), 255, np.uint8)})
    ctx.cache.put("tbook", "char_patch", "p0001c01s1alt", _ink_at("line"))
    ctx.cache.put("tbook", "char_patch", "p0001c01s1alt2", _ink_at("block"))
    rec = lambda ch: MatchRec(id="tbook:1:1:1", slot=1, verdict="same", char=ch)       # noqa: E731
    write_product(ctx, "glyph_match", 1, glyph_match=PageMatch(page=1, db_fingerprint="t", columns=[ColumnMatch(col=1, chars=[rec("主")])],
                                                               alt_columns=[ColumnMatch(col=1, chars=[rec("甲")]),
                                                                            ColumnMatch(col=1, chars=[rec("乙")], alt_id="a2")]))
    av = AltView(ctx)
    with alt_override("tbook", 1, {1}):
        assert av.product("glyph_match", 1).columns[0].chars[0].char == "甲"
        assert int(av.image("char_patch", "p0001c01s1").sum()) == int(_ink_at("line").sum())
    with alt_override("tbook", 1, {1}, "a2"):
        assert av.product("glyph_match", 1).columns[0].chars[0].char == "乙"
        assert int(av.image("char_patch", "p0001c01s1").sum()) == int(_ink_at("block").sum())


def _two_alt_chars():
    a1 = _alt_chars()
    a2 = [r.model_copy(update={"patch_key": r.patch_key + "2"}) for r in _alt_chars()]
    return [ColumnChars(col=1, ok=True, chars=a1, alt_id="a1"), ColumnChars(col=1, ok=True, chars=a2, alt_id="a2")]


def test_3b_3d_final_two_alts_of_one_column(tmp_path, model_file):
    groups = {"rr": {"ref": "rr", "trigger": "cands", "methods": {"rr_shape": str(model_file)}}}
    params = {"glyph_near": {"groups": groups, "alt_columns": True}, "cell_traits": {"enabled": True, "alt_columns": True},
              "glyph_analyzer": {"enabled": True, "alt_columns": True}}
    ctx = make_ctx(tmp_path, make_book("tbook", params=params), raw={1: np.full((400, 300), 255, np.uint8)})
    imgs = {"": {1: ba(), 2: ren(), 3: ru()}, "alt": {1: ru(), 2: ba(), 3: ren()}, "alt2": {1: ren(), 2: ru(), 3: ba()}}
    main_chars = page_chars(recs=[{"slot": s, "bbox_page": (30.0, 10.0 + 50 * s, 70.0, 50.0 + 50 * s),
                                   "patch_key": f"p0001c01s{s}"} for s in (1, 2, 3)])
    chars = PageChars(page=1, columns=main_chars.columns, alt_columns=_two_alt_chars())
    match = page_match(recs=[{"slot": s, "verdict": "unsure", "candidates": [("人", 0.90), ("八", 0.89)]} for s in (1, 2, 3)])
    mrecs = lambda a, b: [MatchRec(id=f"tbook:1:1:{s}", slot=s, verdict="unsure", candidates=[(a, 0.90), (b, 0.89)])   # noqa: E731
                          for s in (1, 2, 3)]
    amatch = PageMatch(page=1, db_fingerprint="testdb", columns=match.columns,
                       alt_columns=[ColumnMatch(col=1, chars=mrecs("八", "入"), alt_id="a1"),
                                    ColumnMatch(col=1, chars=mrecs("入", "人"), alt_id="a2")])
    write_product(ctx, "glyph_match", 1, glyph_match=amatch)
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    for tag, by in imgs.items():
        for s, im in by.items():
            ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}{tag}", im)

    out = run_steps(ctx, 1, ["glyph_near", "cell_traits", "glyph_analyzer"])
    near, traits, fin = out["glyph_near"], out["cell_traits"], out["glyph_analyzer"]
    for prod in (near, traits, fin):
        assert [(c.col, c.alt_id) for c in prod.alt_columns] == [(1, "a1"), (1, "a2")]
    ev = lambda col: {r.id: r.methods[0].evidence for r in col.chars}                  # noqa: E731
    e1, e2 = ev(near.alt_columns[0]), ev(near.alt_columns[1])
    assert set(e1) == set(e2) and e1["tbook:1:1:1"] != e2["tbook:1:1:1"]               # 两份各按自己的字块图判
    f1, f2 = ({r.id: r for r in c.chars} for c in fin.alt_columns)
    assert [c.char for c in f1["tbook:1:1:1"].cands[:2]] == ["八", "入"] and [c.char for c in f2["tbook:1:1:1"].cands[:2]] == ["入", "人"]
    assert f2["tbook:1:1:1"].near["rr"]["methods"]["rr_shape"]["char"] == e2["tbook:1:1:1"]["char"]
    assert f2["tbook:1:1:1"].traits == traits.alt_columns[1].chars[0].scores
    assert fin.with_alt({1}, "a2").by_id()["tbook:1:1:1"].near == f2["tbook:1:1:1"].near
    assert fin.with_alt({1}).by_id()["tbook:1:1:1"].near == f1["tbook:1:1:1"].near     # 缺省 a1


def test_3c_two_alts_of_one_column(tmp_path, monkeypatch):
    from open_guji_cv.steps import glyph_candidate as GC

    class FakeCnn:
        available = True

        def embed(self, imgs):
            return np.stack([np.array([1.0, 0.0] if float(im.astype(float).sum()) < 1000 else [0.0, 1.0], np.float32)
                             for im in imgs])

    monkeypatch.setattr(GC, "_PACK", {"cnn": FakeCnn(), "mat": np.array([[1.0, 0.0], [0.0, 1.0]], np.float32),
                                      "chars": ["甲", "乙"], "index": {"甲": 0, "乙": 1}, "family": lambda c: []})
    ctx = make_ctx(tmp_path, make_book("tbook", params={"glyph_candidate": {"enabled": True, "model": "fake", "alt_columns": True}}),
                   raw={1: np.full((400, 300), 255, np.uint8)})
    main_chars = page_chars(recs=[{"slot": s, "bbox_page": (30.0, 10.0 + 50 * s, 70.0, 50.0 + 50 * s),
                                   "patch_key": f"p0001c01s{s}"} for s in (1, 2, 3)])
    write_product(ctx, "cell_shrink", 1, char_index=PageChars(page=1, columns=main_chars.columns, alt_columns=_two_alt_chars()))
    for s in (1, 2, 3):
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}", _ink_at("block"))
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}alt", _ink_at("line"))       # a1：细线 → 甲
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}alt2", _ink_at("block"))     # a2：实心 → 乙
    out = run_steps(ctx, 1, ["glyph_candidate"])["glyph_candidate"]
    assert [(c.col, c.alt_id, c.chars[0].cands[0][0]) for c in out.alt_columns] == [(1, "a1", "甲"), (1, "a2", "乙")]
    assert out.with_alt({1}, "a2").by_id()["tbook:1:1:1"].cands[0][0] == "乙"


def test_parse_alt_key_nested_two_letter_sub():
    """嵌套小注字块键 p0017c01s5ba（脉经 2:17）：子列两个字母整个剥掉，不能只剥最后一个让基键变成 p0017c01s5b（parse_key 不认，整页 warm 报非法单位键）。"""
    from open_guji_cv.core.spec import parse_alt_key, parse_key
    assert parse_alt_key("p0017c01s5ba") == ("p0017c01s5", None, "ba")
    assert parse_alt_key("p0017c01s5bb") == ("p0017c01s5", None, "bb")
    assert parse_alt_key("p0017c01s5a") == ("p0017c01s5", None, "a")
    assert parse_key(parse_alt_key("p0017c01s5ba")[0]) == (17, 1, 5)
