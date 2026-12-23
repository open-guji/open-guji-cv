"""第三步各小步支持备选切法列（row_segment `alt_cut`，步参数 `alt_columns`，2026-11-29，CV3／CV4）。

数据全在测试里造（rr_shape 模型同 `test_glyph_near_rr_shape.py`）：同一页主切法一列、备选一列，格 id 同号同 id，
字块键备选的带 `alt`；验证：缺省关指纹与产物不变、开了备选列另放 `alt_columns`、`with_alt`／`AltView` 读备选、收尾用同一套备选输入合成。
"""
from __future__ import annotations

import numpy as np

from open_guji_cv.products.alt_view import ALT_OWN_KINDS, view
from open_guji_cv.products.kinds.chars import ColumnChars, PageChars
from open_guji_cv.products.kinds.read import (ColumnCand, ColumnFinal, ColumnNear, ColumnTraits, PageCand,
                                              PageFinal, PageNear, PageTraits, TraitRec)
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec, PageMatch
from open_guji_cv.steps.cell_traits import CellTraitsParams
from open_guji_cv.steps.glyph_analyzer import GlyphAnalyzerParams
from open_guji_cv.steps.glyph_candidate import GlyphCandidateParams
from open_guji_cv.steps.glyph_near import GlyphNearParams

from helpers import make_book, make_ctx, page_chars, page_match, run_steps, write_product
from test_glyph_near_rr_shape import model_file  # noqa: F401
from test_rr_shape import ba, ren, ru


# ── 参数：缺省关不进指纹 ──────────────────────────────────────────────

def test_alt_columns_param_only_in_dump_when_on():
    from open_guji_cv.core.engine import params_hash
    assert "alt_columns" not in CellTraitsParams.model_fields      # 12-23 退役成恒开（core/retired_params.py）
    for cls in (GlyphCandidateParams, GlyphAnalyzerParams, GlyphNearParams):
        on, off = cls(), cls(alt_columns=False)    # 2026-12-21 起缺省开
        assert "alt_columns" not in on.model_dump(mode="json", context={"hash": True})
        assert off.model_dump(mode="json", context={"hash": True})["alt_columns"] is False
        assert params_hash(off) != params_hash(on)
        assert params_hash(cls(alt_columns=True)) == params_hash(on)


# ── 产物：空不落盘、with_alt ─────────────────────────────────────────

def _tr(cid, v):
    return TraitRec(id=cid, slot=int(cid.rsplit(":", 1)[1]), scores={"cut": v})


def test_page_products_drop_empty_alt_and_with_alt_swaps_and_drops():
    mk = {
        "cand": (PageCand, ColumnCand), "near": (PageNear, ColumnNear), "traits": (PageTraits, ColumnTraits),
        "final": (PageFinal, ColumnFinal)}
    for name, (page_cls, col_cls) in mk.items():
        assert "alt_columns" not in page_cls(page=1).model_dump(mode="json"), name           # 空表不落盘
        pg = page_cls(page=1, columns=[col_cls(col=1), col_cls(col=2), col_cls(col=3)], alt_columns=[col_cls(col=1)])
        assert "alt_columns" in pg.model_dump(mode="json")
        v = pg.with_alt({1, 2})
        assert [c.col for c in v.columns] == [1, 3] and v.alt_columns == [], name           # 2 号列没有备选版：丢掉，不留主切法
        assert pg.with_alt(set()) is pg
        assert type(pg).model_validate_json(pg.model_dump_json()) == pg


def test_alt_view_reads_alt_when_present_and_leaves_main_otherwise():
    main = PageTraits(page=1, columns=[ColumnTraits(col=1, chars=[_tr("b:1:1:1", 0.1)])])
    alt = main.model_copy(update={"alt_columns": [ColumnTraits(col=1, chars=[_tr("b:1:1:1", 0.9)])]})
    assert "cell_traits" in ALT_OWN_KINDS
    assert view(alt, "cell_traits", {1}).by_id()["b:1:1:1"].scores["cut"] == 0.9
    assert view(main, "cell_traits", {1}) is main                      # 没开备选：原样（与加备选之前一致）
    # 跑过备选那遍但备选没有任何记录（如 3b 备选里没有触发格）：备选列读到的是「没有」，不退回主切法同号 id
    ran = main.model_copy(update={"alt_ran": True})
    assert view(ran, "cell_traits", {1}).columns == [] and view(ran, "cell_traits", set()) is ran


def test_alt_view_covers_on_demand_3c_products():
    """按需 3c 的 glyph_candidate_late／glyph_final 也要在 ALT_OWN_KINDS 里（CV4 12-23）：不然备选列读到的是主切法同号 id 的记录
    （读错格、不报错）。跑过备选那遍但没有备选记录＝读到「没有」。"""
    from open_guji_cv.products.kinds.read import CandRec, FinalRec
    assert {"glyph_candidate_late", "glyph_final"} <= ALT_OWN_KINDS
    main = PageFinal(page=1, columns=[ColumnFinal(col=1, chars=[FinalRec(id="b:1:1:1", slot=1)])])
    alt = main.model_copy(update={"alt_columns": [ColumnFinal(col=1, chars=[FinalRec(id="b:1:1:1", slot=1, p_map={"cut": 0.9})])]})
    assert view(alt, "glyph_final", {1}).by_id()["b:1:1:1"].p_map == {"cut": 0.9}
    assert view(main, "glyph_final", {1}) is main                       # 没开备选：原样
    late = PageCand(page=1, columns=[ColumnCand(col=1, chars=[CandRec(id="b:1:1:1", slot=1, cands=[["甲", 0.5]])])],
                    alt_columns=[ColumnCand(col=1, chars=[CandRec(id="b:1:1:1", slot=1, cands=[["乙", 0.6]])])])
    assert view(late, "glyph_candidate_late", {1}).by_id()["b:1:1:1"].cands == [["乙", 0.6]]
    ran = late.model_copy(update={"alt_columns": [], "alt_ran": True})
    assert view(ran, "glyph_candidate_late", {1}).columns == []         # 备选没有触发格：「没有」，不退回主切法同号 id


# ── 步：3d 3b 收尾 备选列 ─────────────────────────────────────────────

def _alt_chars(page: int = 1, n: int = 3):
    """备选切法的字块表：同号同 id，字块键带 alt，框与主切法不同。"""
    from open_guji_cv.products.kinds.chars import CharRec
    recs = [CharRec(id=f"tbook:{page}:1:{s}", slot=s, pos=s, idx=s - 1, cell_type="char", bbox_col=(0.0, 0.0, 0.0, 0.0),
                    bbox_page=(30.0, 20.0 + 50 * s, 70.0, 60.0 + 50 * s), patch_key=f"p{page:04d}c01s{s}alt")
            for s in range(1, n + 1)]
    return recs


def test_3d_3b_and_final_alt_columns_end_to_end(tmp_path, model_file):
    groups = {"rr": {"ref": "rr", "trigger": "cands", "methods": {"rr_shape": str(model_file)}}}
    params = {"glyph_near": {"groups": groups, "alt_columns": True},
              "cell_traits": {"enabled": True, "alt_columns": True},
              "glyph_analyzer": {"enabled": True, "alt_columns": True}}
    book = make_book("tbook", params=params)
    ctx = make_ctx(tmp_path, book, raw={1: np.full((400, 300), 255, np.uint8)})
    main_imgs = {1: ba(), 2: ren(), 3: ru()}
    alt_imgs = {1: ru(), 2: ba(), 3: ren()}                           # 备选格网框了别的字：同 id 不同图
    main_chars = page_chars(recs=[{"slot": s, "bbox_page": (30.0, 10.0 + 50 * s, 70.0, 50.0 + 50 * s),
                                   "patch_key": f"p0001c01s{s}"} for s in (1, 2, 3)])
    chars = PageChars(page=1, columns=main_chars.columns, alt_columns=[ColumnChars(col=1, ok=True, chars=_alt_chars())])
    match = page_match(recs=[{"slot": s, "verdict": "unsure", "candidates": [("人", 0.90), ("八", 0.89)]} for s in (1, 2, 3)])
    amatch = PageMatch(page=1, db_fingerprint="testdb", columns=match.columns, alt_columns=[ColumnMatch(col=1, ok=True, chars=[
        MatchRec(id=f"tbook:1:1:{s}", slot=s, verdict="unsure", candidates=[("八", 0.90), ("入", 0.89)]) for s in (1, 2, 3)])])
    write_product(ctx, "glyph_match", 1, glyph_match=amatch)
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    for s in (1, 2, 3):
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}", main_imgs[s])
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}alt", alt_imgs[s])

    out = run_steps(ctx, 1, ["glyph_near", "cell_traits", "glyph_analyzer"])
    near, traits, fin = out["glyph_near"], out["cell_traits"], out["glyph_analyzer"]
    # 主切法那份与没开备选时一样、备选另放
    assert all(x.alt_ran for x in (near, traits, fin)) and "alt_ran" in near.model_dump(mode="json")
    assert [c.col for c in near.columns] == [1] and [c.col for c in near.alt_columns] == [1]
    main_ev = {r.id: r.methods[0].evidence for r in near.columns[0].chars}
    alt_ev = {r.id: r.methods[0].evidence for r in near.alt_columns[0].chars}
    assert set(main_ev) == set(alt_ev) == {f"tbook:1:1:{s}" for s in (1, 2, 3)}
    assert main_ev["tbook:1:1:1"] != alt_ev["tbook:1:1:1"]             # 同 id、按各自字块图判，不复用主切法的
    assert [r.id for r in traits.alt_columns[0].chars] == [f"tbook:1:1:{s}" for s in (1, 2, 3)]
    # 收尾：主切法 columns 用主切法输入，备选 alt_columns 用备选输入
    fm, fa = fin.by_id(), {r.id: r for r in fin.alt_columns[0].chars}
    assert set(fa) == set(fm)
    assert [c.char for c in fa["tbook:1:1:1"].cands[:2]] == ["八", "入"] and [c.char for c in fm["tbook:1:1:1"].cands[:2]] == ["人", "八"]
    assert fa["tbook:1:1:1"].near["rr"]["methods"]["rr_shape"]["char"] == alt_ev["tbook:1:1:1"]["char"]
    assert fa["tbook:1:1:1"].traits == traits.alt_columns[0].chars[0].scores
    # AltView 视图：备选列读备选那份
    swapped = fin.with_alt({1})
    assert {r.id: r for r in swapped.columns[0].chars}["tbook:1:1:1"].near == fa["tbook:1:1:1"].near


def test_final_alt_needs_every_enabled_upstream_alt_on(tmp_path, model_file):
    """收尾开了备选，但 3b 开着而它的 alt_columns 没开：整页不出备选版（不退回读主切法）。"""
    groups = {"rr": {"ref": "rr", "trigger": "cands", "methods": {"rr_shape": str(model_file)}}}
    book = make_book("tbook", params={"glyph_near": {"groups": groups, "alt_columns": False}, "glyph_analyzer": {"enabled": True, "alt_columns": True}})
    ctx = make_ctx(tmp_path, book, raw={1: np.full((400, 300), 255, np.uint8)})
    main_chars = page_chars(recs=[{"slot": 1, "bbox_page": (30.0, 60.0, 70.0, 100.0), "patch_key": "p0001c01s1"}])
    chars = PageChars(page=1, columns=main_chars.columns, alt_columns=[ColumnChars(col=1, ok=True, chars=_alt_chars(n=1))])
    match = page_match(recs=[{"slot": 1, "verdict": "unsure", "candidates": [("人", 0.9), ("八", 0.89)]}])
    match = match.model_copy(update={"alt_columns": [ColumnMatch(col=1, ok=True, chars=[
        MatchRec(id="tbook:1:1:1", slot=1, verdict="unsure", candidates=[("八", 0.9), ("人", 0.89)])])]})
    write_product(ctx, "glyph_match", 1, glyph_match=match)
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    ctx.cache.put("tbook", "char_patch", "p0001c01s1", ba())
    ctx.cache.put("tbook", "char_patch", "p0001c01s1alt", ren())
    out = run_steps(ctx, 1, ["glyph_near", "cell_traits", "glyph_analyzer"])
    assert out["glyph_near"].alt_columns == [] and out["glyph_analyzer"].alt_columns == []


def test_defaults_off_products_have_no_alt_key(tmp_path, model_file):
    groups = {"rr": {"ref": "rr", "trigger": "cands", "methods": {"rr_shape": str(model_file)}}}
    book = make_book("tbook", params={"glyph_near": {"groups": groups, "alt_columns": False}, "glyph_analyzer": {"enabled": True, "alt_columns": False}})   # 缺省已开，这里显式关
    ctx = make_ctx(tmp_path, book, raw={1: np.full((400, 300), 255, np.uint8)})
    main_chars = page_chars(recs=[{"slot": 1, "bbox_page": (30.0, 60.0, 70.0, 100.0), "patch_key": "p0001c01s1"}])
    chars = PageChars(page=1, columns=main_chars.columns, alt_columns=[ColumnChars(col=1, ok=True, chars=_alt_chars(n=1))])
    write_product(ctx, "glyph_match", 1, glyph_match=page_match(recs=[{"slot": 1, "verdict": "unsure", "candidates": [("人", 0.9), ("八", 0.89)]}]))
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    ctx.cache.put("tbook", "char_patch", "p0001c01s1", ba())
    out = run_steps(ctx, 1, ["glyph_near", "cell_traits", "glyph_analyzer"])
    for k in ("glyph_near", "glyph_analyzer"):
        assert "alt_columns" not in out[k].model_dump(mode="json") and "alt_ran" not in out[k].model_dump(mode="json"), k


def _ink_at(kind: str):
    im = np.full((60, 60), 255, np.uint8)
    if kind == "line":
        im[28:32, 10:50] = 0
    else:
        im[10:50, 10:50] = 0
    return im


def test_3c_alt_columns_use_alt_patches_with_fake_embedder(tmp_path, monkeypatch):
    """3c：备选列另跑一遍、读备选字块图；向量网络与字表用替身（不要 torch／字表包）。"""
    from open_guji_cv.steps import glyph_candidate as GC

    seen = []

    class FakeCnn:
        available = True

        def embed(self, imgs):
            seen.append(len(imgs))
            # 细线（墨少）→ [1,0]（甲）；实心块（墨多）→ [0,1]（乙）
            return np.stack([np.array([1.0, 0.0] if float(im.astype(float).sum()) < 1000 else [0.0, 1.0], np.float32)
                             for im in imgs])

    chars_t = ["甲", "乙"]
    mat = np.array([[1.0, 0.0], [0.0, 1.0]], np.float32)
    monkeypatch.setattr(GC, "_PACK", {"cnn": FakeCnn(), "mat": mat, "chars": chars_t, "index": {"甲": 0, "乙": 1},
                                      "family": lambda c: []})
    book = make_book("tbook", params={"glyph_candidate": {"enabled": True, "model": "fake", "alt_columns": True}})
    ctx = make_ctx(tmp_path, book, raw={1: np.full((400, 300), 255, np.uint8)})
    main_chars = page_chars(recs=[{"slot": s, "bbox_page": (30.0, 10.0 + 50 * s, 70.0, 50.0 + 50 * s),
                                   "patch_key": f"p0001c01s{s}"} for s in (1, 2)])
    chars = PageChars(page=1, columns=main_chars.columns, alt_columns=[ColumnChars(col=1, ok=True, chars=_alt_chars(n=2))])
    write_product(ctx, "cell_shrink", 1, char_index=chars)
    for s in (1, 2):
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}", _ink_at("block"))      # 主：实心块 → 乙
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}alt", _ink_at("line"))     # 备选：细线 → 甲
    out = run_steps(ctx, 1, ["glyph_candidate"])["glyph_candidate"]
    assert seen == [2, 2]                                                    # 主切法一批、备选一批
    top = lambda recs: {r.id: r.cands[0][0] for r in recs}                    # noqa: E731
    assert top(out.columns[0].chars) == {"tbook:1:1:1": "乙", "tbook:1:1:2": "乙"}
    assert top(out.alt_columns[0].chars) == {"tbook:1:1:1": "甲", "tbook:1:1:2": "甲"}
    assert out.with_alt({1}).by_id()["tbook:1:1:1"].cands[0][0] == "甲"
