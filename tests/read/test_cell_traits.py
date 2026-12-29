"""3d `cell_traits`（2026-11-28）：各键子判据（纯函数）、步骤端到端、收尾 `traits`、缺省关、骨架位置。全部自造数据。"""
from __future__ import annotations

import json

import numpy as np

from open_guji_cv.clustering import cell_traits as T
from open_guji_cv.core.anchor import to_cv
from open_guji_cv.core.pipeline import load_pipeline
from open_guji_cv.products.kinds.read import FinalRec, TraitRec
from open_guji_cv.steps.cell_traits import CellTraitsParams
from open_guji_cv.steps.glyph_analyzer import merge_cell

from helpers import make_book, make_ctx, page_chars, page_match, run_steps, write_product


def _patch(h=40, w=40, rows=(4, 36), cols=(8, 32)):
    p = np.full((h, w), 255, np.uint8)
    p[rows[0]:rows[1], cols[0]:cols[1]] = 0
    return p


def _score(p, **kw):
    return T.score_cell(p, T.patch_shape(p), **kw)


# ── 各键子判据 ───────────────────────────────────────────────────────

def test_clean_char_scores_low_everywhere():
    s, ev = _score(_patch(), end=None, height=40, period=40, merge_base=40, page_ink_med=768, conf3a=1.0)
    assert set(s) == set(T.KEYS) and max(s.values()) < 0.5
    assert ev["flags"] == [] and set(ev["cut"]) >= {"end", "rh", "seam_ink", "sub"}


def test_merged_valley_two_blobs():
    p = np.full((90, 40), 255, np.uint8)
    p[5:40, 8:32] = 0
    p[50:85, 8:32] = 0
    s, ev = _score(p, height=90, period=45, merge_base=45)
    assert s["merged"] >= 0.5 and ev["merged"]["valley"] and ev["merged"]["sub"]["valley"] == s["merged"]
    s1, _ = _score(_patch(), height=40, period=45, merge_base=45)
    assert s1["merged"] == 0.0


def test_border_end_debris_only_at_column_end():
    p = _patch(rows=(2, 30), cols=(10, 30))
    p[36:38, :] = 0                                   # 字脚下一截和字身分开的细框线
    s, ev = _score(p, end="bottom")
    assert s["border"] >= 0.5 and ev["border"]["debris"] > T.FRAME_DEBRIS
    s_mid, _ = _score(p, end=None)
    assert s_mid["border"] < 0.5                      # 列中格不看端区框线样


def test_residue_detached_blob_but_not_own_top_stroke():
    p = np.full((100, 60), 255, np.uint8)
    p[25:80, 15:45] = 0                                # 字身
    p[92:99, 36:47] = 0                                # 字脚下隔开的一小团（邻字残笔）
    s, ev = _score(p)
    assert s["residue"] >= 0.5 and ev["residue"]["blob"] > T.EDGE_BLOB_INK
    q = np.full((100, 60), 255, np.uint8)
    q[2:8, 18:42] = 0                                  # 「元」的顶横：扁、落在字身左右范围内
    q[30:95, 10:28] = 0                                # 字身分成两块
    q[30:95, 34:50] = 0
    s2, ev2 = _score(q)
    assert s2["residue"] == 0.0 and ev2["residue"]["edge_blob"] > 0   # extractor 的 edge_blob 会算它


def test_residue_touch_switch_moves_isolated_speck_to_stain_evidence():
    """书级开关 residue_touch（金标 v1，Sheldon 11-29）：不贴字块上下边的孤立墨点是污点，不算 residue，记进 stain 证据 speck；
    关时（缺省）旧口径逐位不变。"""
    p = np.full((100, 60), 255, np.uint8)
    p[25:75, 15:45] = 0                                # 字身
    p[88:96, 30:44] = 0                                # 字脚下隔开、不贴下边的一小团
    s0, ev0 = _score(p)
    assert s0["residue"] >= 0.5 and "speck" not in ev0["stain"]
    s1, ev1 = T.score_cell(p, T.patch_shape(p, True), residue_touch=True)
    assert s1["residue"] == 0.0 and ev1["residue"]["blob"] == 0.0 and ev1["stain"]["speck"] > T.EDGE_BLOB_INK
    q = np.full((100, 60), 255, np.uint8)
    q[25:80, 15:45] = 0
    q[92:100, 36:47] = 0                               # 贴着下边的一小团（切进来的邻字残笔）照算
    s2, _ = T.score_cell(q, T.patch_shape(q, True), residue_touch=True)
    assert s2["residue"] >= 0.5
    s3, _ = T.score_cell(_patch(), T.patch_shape(_patch(), True), flags=["edge_blob"], residue_touch=True)
    assert s3["residue"] == T.EDGE_BLOB_FLAG_TOUCH


def test_cut_same_char_shorter_at_end_only():
    p = _patch(rows=(4, 20))                           # 墨高 16
    ref = (32.0, 40.0, 5, 24.0)                        # 同字墨高中位 32
    s, ev = _score(p, end="bottom", ref=ref, period=40)
    assert s["cut"] >= 0.5 and ev["cut"]["rh"] == 0.5 and ev["cut"]["n_ref"] == 5
    s_mid, ev_mid = _score(p, end=None, ref=ref, period=40)
    assert s_mid["cut"] == 0.0 and ev_mid["cut"]["rh"] == 0.5    # 列中只记证据
    s_ok, _ = _score(_patch(rows=(4, 36)), end="bottom", ref=ref, period=40)
    assert s_ok["cut"] == 0.0


def test_cut_seam_ink_skipped_on_seal_page():
    s, _ = _score(_patch(), seam_ink=45)
    assert s["cut"] >= 0.5
    s2, ev2 = _score(_patch(), seam_ink=45, stain_page=True)
    assert s2["cut"] == 0.0 and ev2["cut"]["seam_skipped"] == "seal"


def test_flags_map_to_keys():
    s, ev = _score(_patch(), flags=["rule_bar", "edge_blob", "boundary_ink", "jiazhu"])
    assert s["border"] == 0.9 and s["residue"] == 0.7 and s["cut"] == 0.25
    assert ev["flags"] == ["rule_bar", "edge_blob", "boundary_ink", "jiazhu"]


def test_blank_small_ink_discounted_by_3a():
    p = _patch(rows=(18, 22), cols=(18, 22))           # 一个小墨点
    s, _ = _score(p, page_ink_med=768, conf3a=0.0)
    assert s["blank"] >= 0.5
    s2, _ = _score(p, page_ink_med=768, conf3a=1.0)
    assert s2["blank"] == 0.0


def test_stain_density_and_seal_overlap():
    from open_guji_cv.products.kinds.seals import Seal
    g = np.full((200, 200), 255, np.uint8)
    for y in range(60, 140, 8):
        for x in range(60, 140, 8):
            g[y:y + 3, x:x + 3] = 0
    dots = T.medium_dots(g)
    W = g.shape[1]
    box = (W - 1 - 120.0, 80.0, W - 1 - 80.0, 120.0)   # 右上原点：cv 里 x 80..120
    assert to_cv(box, W)[0] == 80
    d = T.dot_density(dots, box, g.shape)
    s, _ = _score(_patch(), density=d)
    assert s["stain"] >= 0.5
    far = (W - 1 - 40.0, 0.0, W - 1 - 10.0, 30.0)
    assert T.dot_density(dots, far, g.shape) < T.OCC_DENSITY
    ov = T.seal_overlap(box, [Seal(kind="stain", bbox=(0, 0, 200, 200), score=9.0, source="density")])
    assert ov == {"stain": 1.0, "crisp": 0.0}


def test_same_char_refs_min_ref():
    items = [("之", False, 30, 40, 25)] * 3 + [("也", False, 30, 40, 25)] * 2
    refs = T.same_char_refs(items, 3)
    assert set(refs) == {("之", False)} and refs[("之", False)][2] == 3


# ── 收尾 ─────────────────────────────────────────────────────────────

def test_final_rec_traits_dropped_when_empty():
    assert "traits" not in json.loads(FinalRec(id="x", slot=1).model_dump_json())
    assert json.loads(FinalRec(id="x", slot=1, traits={"cut": 0.1}).model_dump_json())["traits"] == {"cut": 0.1}


def test_merge_cell_puts_raw_scores_in_traits_not_p_map():
    m = page_match(recs=[{"slot": 1, "verdict": "unsure", "candidates": [("甲", 0.9)]}]).columns[0].chars[0]
    r = merge_cell(m, None, {}, 5, "elastic", traits_rec=TraitRec(id=m.id, slot=1, scores={"cut": 0.7, "border": 0.1}))
    assert r.traits == {"cut": 0.7, "border": 0.1} and r.p_map == {} and r.p_src == ""


# ── 管线 ─────────────────────────────────────────────────────────────

def test_default_on_and_in_read_stage_before_final(tmp_path):
    from open_guji_cv.core.engine import Engine
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore

    from open_guji_cv.core.retired_params import RETIRED
    assert "enabled" not in CellTraitsParams.model_fields and RETIRED["cell_traits.enabled"].value is True   # 2026-12-09 起缺省开，12-23 退役成恒开
    pl = load_pipeline("keben_body_v2")
    read = pl.stages["read"]
    assert read.index("glyph_candidate") < read.index("cell_traits") < read.index("glyph_analyzer") == len(read) - 1
    e = Engine(make_book(), pl, store=ProductStore(tmp_path / "p"), cache=ImageCache(tmp_path / "c"), log=lambda s: None)
    assert "cell_traits" in e._enabled(pl.steps)


def test_step_end_to_end_and_analyzer_traits(tmp_path):
    book = make_book("tbook", params={"cell_traits": {"enabled": True}, "glyph_analyzer": {"enabled": True}})
    W, H = 300, 420
    img = np.full((H, W), 255, np.uint8)
    boxes = {s: (30.0, 10.0 + 50 * (s - 1), 70.0, 50.0 + 50 * (s - 1)) for s in range(1, 8)}
    # 第 4 格四周撒一片中等墨点（印泥斑点）
    x0, y0, x1, y1 = to_cv(boxes[4], W)
    for y in range(y0 - 15, y1 + 15, 7):
        for x in range(x0 - 15, x1 + 15, 7):
            img[y:y + 3, x:x + 3] = 0
    ctx = make_ctx(tmp_path, book, raw={1: img})
    write_product(ctx, "cell_shrink", 1, char_index=page_chars(recs=[
        {"slot": s, "bbox_page": boxes[s], "bbox_col": (0.0, 40.0 * (s - 1), 40.0, 40.0 * s), "height": 40.0,
         "patch_key": f"p0001c01s{s}"} for s in range(1, 8)]))
    write_product(ctx, "glyph_match", 1, glyph_match=page_match(recs=[
        {"slot": s, "verdict": "same", "char": "之", "cov": 0.95} for s in range(1, 8)]))
    for s in range(1, 8):
        ctx.cache.put("tbook", "char_patch", f"p0001c01s{s}", _patch(rows=(4, 20) if s == 7 else (4, 36)))

    out = run_steps(ctx, 1, ["cell_traits", "glyph_analyzer"])
    tr = out["cell_traits"]
    assert tr.model == "cell-traits/0"
    by = tr.by_id()
    assert list(by) == [f"tbook:1:1:{s}" for s in range(1, 8)]
    assert by["tbook:1:1:7"].scores["cut"] >= 0.5                       # 列尾比同字矮一截
    assert by["tbook:1:1:7"].evidence["cut"]["end"] == "bottom" and by["tbook:1:1:7"].evidence["cut"]["ref_char"] == "之"
    assert by["tbook:1:1:1"].scores["cut"] == 0.0 and by["tbook:1:1:1"].evidence["cut"]["end"] == "top"
    assert by["tbook:1:1:4"].scores["stain"] >= 0.5 > by["tbook:1:1:1"].scores["stain"]
    fin = out["glyph_analyzer"].by_id()
    assert fin["tbook:1:1:7"].traits == by["tbook:1:1:7"].scores and fin["tbook:1:1:7"].p_map == {}


def test_residue_touch_param_only_in_dump_when_on():
    from open_guji_cv.core.engine import params_hash
    off, on = CellTraitsParams(), CellTraitsParams(residue_touch=True)
    assert "residue_touch" not in off.model_dump(mode="json", context={"hash": True})
    assert on.model_dump(mode="json", context={"hash": True})["residue_touch"] is True
    assert params_hash(CellTraitsParams(residue_touch=False)) == params_hash(off) != params_hash(on)


def test_cellq_scores_and_unrated():
    """3d 取 cellq 头分（Sheldon 12-07）：已评取头分、已评而不在清单＝<keep 记 0、未评保持自己的分；默认参数不进 dump。"""
    from open_guji_cv.products.kinds.row_segment_gate import (
        CellQuality, CellRef, RowSegmentGateColumn, RowSegmentGateManifest)
    from open_guji_cv.steps.cell_traits import CellTraitsParams, _cellq_by_col, apply_cellq
    col = RowSegmentGateColumn(col=1, admitted=True, quality_model="cellq_v2:ab", quality_skipped=[CellRef(slot=3)],
                               cells_quality=[CellQuality(slot=2, foreign=.1, trunc=.8, merge=.2, split=.4)])
    qcol = _cellq_by_col(RowSegmentGateManifest(page=1, admitted=True, columns=[col]))[1]
    got = {}
    for slot in (1, 2, 3):
        s, e = {"cut": .1, "merged": .2}, {}
        apply_cellq(s, e, qcol, slot, None, .3)
        got[slot] = (s, e["cellq"]["state"])
    assert got[2] == ({"cut": .8, "merged": .2, "split": .4, "foreign": .1}, "scored")
    assert got[1] == ({"cut": 0.0, "merged": 0.0, "split": 0.0, "foreign": 0.0}, "below_keep")
    assert got[3] == ({"cut": .1, "merged": .2}, "unrated")
    s, e = {"cut": .1}, {}
    apply_cellq(s, e, None, 1, None, .3)
    assert s == {"cut": .1} and e["cellq"]["state"] == "unrated"
    d = CellTraitsParams().model_dump()
    from open_guji_cv.steps.cell_traits import CELLQ_KEEP
    assert CELLQ_KEEP == 0.3 and d["p_bands"]["src"] == "gold-random/v1"
    assert not {"cellq", "cellq_keep", "p_map", "alt_columns", "enabled", "same_min_ref", "same_margin", "residue_touch"} & set(d)   # 12-23/12-27 退役成恒开／常量


def test_band_p():
    """分带校准表：已评格按 max 四头分落带写 defect／foreign 的 p；未评、keep 太大分不出 s0／s1 时不写。"""
    from open_guji_cv.steps.cell_traits import CellTraitsParams, band_p
    bands = {"edges": [0.05, 0.3, 0.7], "defect": [0.006, 0.033, 0.071, 0.39], "foreign": [0.006, 0.025, 0.026, 0.19]}
    sc = lambda **k: {"cellq": {"src": "cellq", "state": "scored", "foreign": 0, "trunc": 0, "merge": 0, "split": 0, **k}}
    assert band_p(sc(trunc=0.9), bands, 0.05) == {"defect": 0.39, "foreign": 0.19}
    assert band_p(sc(foreign=0.1), bands, 0.05) == {"defect": 0.033, "foreign": 0.025}
    assert band_p({"cellq": {"src": "cellq", "state": "below_keep"}}, bands, 0.05) == {"defect": 0.006, "foreign": 0.006}
    assert band_p({"cellq": {"src": "cellq", "state": "below_keep"}}, bands, 0.3) == {}
    assert band_p({"cellq": {"src": "own", "state": "unrated"}}, bands, 0.05) == {}
    assert band_p(sc(trunc=0.9), None, 0.05) == {}
    assert CellTraitsParams(p_bands=None).model_dump()["p_bands"] is None


def test_cellq_reads_manifest_quality_keep():
    from open_guji_cv.steps.cell_traits import _cellq_by_col
    from open_guji_cv.products.kinds.row_segment_gate import RowSegmentGateColumn, RowSegmentGateManifest
    mk = lambda **kw: RowSegmentGateManifest(page=1, admitted=True, columns=[RowSegmentGateColumn(col=1, admitted=True, quality_model="cellq_v2:ab", **kw)])
    assert _cellq_by_col(mk(quality_keep=0.05))[1]["keep"] == 0.05
    assert _cellq_by_col(mk())[1]["keep"] is None      # 旧产物没记：回落 CellTraitsParams.cellq_keep
