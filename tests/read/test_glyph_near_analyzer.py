"""第三步重构（2026-11-27）：3b `glyph_near`、收尾 `glyph_analyzer`、大步收尾 `finals:`、`StepSpec.enabled_by`。

全部自造数据：小 CNN 用随机权重现造（只测管道通不通、格式对不对，不测准不准）。
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from open_guji_cv.core.pipeline import expand_finals, list_pipelines, load_pipeline
from open_guji_cv.steps.glyph_analyzer import merge_cell
from open_guji_cv.steps.glyph_near import trigger_group

from helpers import make_book, make_ctx, page_chars, page_match, run_steps, write_product

GONG = {"chars": ["宫", "宮", "官"], "fold": {"宮": "宫"}, "trigger": "close", "delta": 0.03}


# ── 触发 ─────────────────────────────────────────────────────────────

def test_trigger_close_needs_rival_in_delta():
    g = {"gong": GONG}
    assert trigger_group([("宫", 0.90), ("官", 0.88)], "宫", g) == ("gong", "close")
    assert trigger_group([("宫", 0.90), ("官", 0.80)], "宫", g) is None          # 分差超 δ
    assert trigger_group([("宫", 0.90), ("宮", 0.895)], "宫", g) is None        # 异体不分，不算对手
    assert trigger_group([("言", 0.90), ("官", 0.895)], "言", g) is None        # 首位不在组里


def test_trigger_member_and_same_verdict_without_candidates():
    g = {"gong": {**GONG, "trigger": "member"}}
    assert trigger_group([("官", 0.9)], "官", g) == ("gong", "member")
    assert trigger_group([], "宮", g) == ("gong", "member")                     # same 档没有候选，看 char
    assert trigger_group([], None, g) is None


# ── 收尾合并 ─────────────────────────────────────────────────────────

class _Cal:
    merge = {"宮": "宫"}

    def calibrate(self, sims):
        return {"宫": 0.9, "官": 0.1}


def _match_rec(**kw):
    return page_match(recs=[{"slot": 1, "verdict": "unsure", **kw}]).columns[0].chars[0]


def _near_rec(sims):
    from open_guji_cv.products.kinds.read import NearMethodOut, NearRec
    return NearRec(id="tbook:1:1:1", slot=1, group="gong", trigger="close",
                   methods=[NearMethodOut(method="cnn_small:gong", sims=sims)])


def test_merge_cell_without_near_keeps_3a_order_p_none():
    r = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89), ("言", 0.5)]), None, {}, 2, "elastic")
    assert [c.char for c in r.cands] == ["官", "宫"]
    assert all(c.p is None for c in r.cands) and r.p_src == "" and r.p_map == {}
    assert r.cands[0].evidence == {"a": {"sim": 0.9, "algo": "elastic"}}


def test_merge_cell_with_near_calibrated_p_and_variant():
    rec = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]),
                     _near_rec({"官": 0.2, "宫": 0.8, "宮": 0.8}), {"cnn_small:gong": _Cal()}, 5, "elastic")
    by = {c.char: c for c in rec.cands}
    assert [c.char for c in rec.cands][:2] == ["宫", "官"]                      # 按 p 降序
    assert by["宫"].p == 0.9 and by["官"].p == 0.1
    assert by["宮"].p is None and by["宮"].evidence["b"]["same_as"] == "宫"     # 异体不另算概率
    assert sum(c.p for c in rec.cands if c.p is not None) == pytest.approx(1.0)
    assert by["宫"].evidence["b"] == {"cnn_small:gong": 0.8}
    assert rec.p_src == "near:cnn_small:gong"


def test_merge_cell_uncalibrated_method_gives_evidence_only():
    rec = merge_cell(_match_rec(candidates=[("官", 0.9)]), _near_rec({"官": 0.3, "宫": 0.7}), {}, 5, "elastic")
    assert all(c.p is None for c in rec.cands) and rec.p_src == ""
    assert {c.char for c in rec.cands} == {"官", "宫"}


class _CalTagged(_Cal):
    def __init__(self, **tag):
        self.calib = {"format": "near-calib/1", "knots": {}, **tag}


def test_merge_cell_versioned_formal_calib_tags_p_src():
    rec = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]), _near_rec({"官": 0.2, "宫": 0.8}),
                     {"cnn_small:gong": _CalTagged(version="v2")}, 5, "elastic")
    assert rec.p_src == "near:cnn_small:gong@v2"
    assert rec.near["gong"]["p_src"] == "near:cnn_small:gong@v2" and rec.near["gong"]["p"] == {"宫": 0.9, "官": 0.1}
    assert {c.char: c.p for c in rec.cands}["宫"] == 0.9


def test_merge_cell_temporary_calib_only_p_tmp():
    """临时校准表（`temporary: true`）只给排序展示：不进 cands[].p／p_src／near.p，只写 p_tmp；候选次序不变。"""
    rec = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]), _near_rec({"官": 0.2, "宫": 0.8}),
                     {"cnn_small:gong": _CalTagged(version="tmp-1", temporary=True)}, 5, "elastic")
    assert all(c.p is None for c in rec.cands) and rec.p_src == ""
    assert [c.char for c in rec.cands] == ["官", "宫"]
    g = rec.near["gong"]
    assert "p" not in g and "p_src" not in g
    assert g["p_tmp"] == {"宫": 0.9, "官": 0.1} and g["p_tmp_src"] == "near:cnn_small:gong@tmp-1~tmp"
    assert all("p_tmp" not in c.evidence.get("b", {}) for c in rec.cands)      # b 只放原始分（B3 口径）


def test_merge_cell_formal_calib_beats_temporary_in_group():
    from open_guji_cv.products.kinds.read import NearMethodOut, NearRec
    nr = NearRec(id="tbook:1:1:1", slot=1, group="gong", trigger="close",
                 methods=[NearMethodOut(method="a:gong", sims={"官": 0.2, "宫": 0.8}),
                          NearMethodOut(method="b:gong", sims={"官": 0.3, "宫": 0.7})])
    rec = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]), nr,
                     {"a:gong": _CalTagged(temporary=True, version="t"), "b:gong": _Cal()}, 5, "elastic")
    assert rec.p_src == "near:b:gong" and "p_tmp" not in rec.near["gong"]



def test_merge_cell_oog_scales_by_top_bucket():
    """P4 `oog_norm`：校准表带 `in_rate` 时 p 乘它；3a 候选首位在表能分的字里用 r_top，不在用 r_off；关着原样。"""
    cal = {"cnn_small:gong": _CalTagged(version="v1", in_rate={"r": 0.8, "r_top": 0.95, "r_off": 0.1})}
    near = _near_rec({"官": 0.2, "宫": 0.8})
    off = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]), near, cal, 5, "elastic", oog=False)
    assert off.near["gong"]["p"] == {"宫": 0.9, "官": 0.1}
    top = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]), near, cal, 5, "elastic", oog=True)
    assert top.near["gong"]["p"] == {"宫": 0.855, "官": 0.095}
    away = merge_cell(_match_rec(candidates=[("言", 0.9), ("宫", 0.89)]), near, cal, 5, "elastic", oog=True)
    assert away.near["gong"]["p"] == {"宫": 0.09, "官": 0.01}
    plain = merge_cell(_match_rec(candidates=[("言", 0.9)]), near, {"cnn_small:gong": _CalTagged(in_rate=0.5)},
                       5, "elastic", oog=True)
    assert plain.near["gong"]["p"] == {"宫": 0.45, "官": 0.05}


def test_oog_norm_retired_and_hash_unchanged():
    """开关清理 12-23：oog_norm／alt_columns／cand_src／carve／topk 退役成常量；写同值的配置照读，指纹与退役前相同。"""
    from open_guji_cv.core.retired_params import RETIRED, check_layer
    from open_guji_cv.steps.glyph_analyzer import GlyphAnalyzerParams
    for k in ("oog_norm", "alt_columns", "cand_src", "carve", "topk"):
        assert k not in GlyphAnalyzerParams.model_fields and f"glyph_analyzer.{k}" in RETIRED
    assert check_layer({"glyph_analyzer": {"oog_norm": True, "topk": 5}}, "测试") == {"glyph_analyzer": {}}


def test_merge_cell_default_oog_no_in_rate_unchanged():
    """表里没有 in_rate（11-28 线上的表都没有）：缺省开也与关着逐字段相同。"""
    near = _near_rec({"官": 0.2, "宫": 0.8})
    cal = {"cnn_small:gong": _CalTagged(version="v1")}
    on = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]), near, cal, 5, "elastic")
    off = merge_cell(_match_rec(candidates=[("官", 0.9), ("宫", 0.89)]), near, cal, 5, "elastic", oog=False)
    assert on.model_dump_json() == off.model_dump_json()

# ── 管线：收尾、缺省关 ────────────────────────────────────────────────

@pytest.mark.parametrize("pid", list_pipelines())
def test_read_final_is_last_of_read_stage(pid):
    pl = load_pipeline(pid)
    if pl.stages["read"]:
        assert pl.final_of("read") == "glyph_analyzer" == pl.stages["read"][-1]
    else:
        assert pl.final_of("read") is None


def test_final_not_last_rejected():
    sk = {"stages": {"read": ["a", "b"]}, "finals": {"read": "a"}}
    with pytest.raises(ValueError, match="最后一步"):
        expand_finals(sk, {"read": ["a", "b"]})


def test_new_steps_off_by_default(tmp_path):
    from open_guji_cv.core.engine import Engine
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore

    pl = load_pipeline("keben_body_v2")

    def enabled(book):
        e = Engine(book, pl, store=ProductStore(tmp_path / "p"), cache=ImageCache(tmp_path / "c"), log=lambda s: None)
        return e._enabled(pl.steps)

    off = enabled(make_book())      # 2026-12-05 起收尾缺省开；3b 在夹具关掉通用组后 groups 空＝不跑
    assert "glyph_near" not in off and "glyph_analyzer" in off and "glyph_match" in off
    off2 = enabled(make_book(params={"glyph_analyzer": {"enabled": False}}))
    assert "glyph_analyzer" not in off2 and "glyph_near" not in off2


# ── 端到端：随机小 CNN ────────────────────────────────────────────────

@pytest.fixture
def tiny_model(tmp_path):
    torch = pytest.importorskip("torch")
    from open_guji_cv.groups.near_methods import _small_net
    d = tmp_path / "glyph_near_gong"
    d.mkdir()
    torch.manual_seed(0)
    for k in range(2):
        torch.save(_small_net()(2).state_dict(), d / f"fold{k}.pt")
    (d / "model.json").write_text(json.dumps({"format": "near-cnn/1", "classes": ["官", "宫"], "merge": {"宮": "宫"},
                                              "folds": ["fold0.pt", "fold1.pt"], "fold_by": "vol_mod"}), encoding="utf-8")
    (d / "calib.json").write_text(json.dumps({"format": "near-calib/1", "knots": {"宫": [[0, 1], [0.1, 0.9]]}}),
                                  encoding="utf-8")
    return d


def test_glyph_near_and_analyzer_end_to_end(tmp_path, tiny_model):
    from open_guji_cv.groups.near_methods import load_method


    groups = {"gong": {**GONG, "methods": {"cnn_small": str(tiny_model)}}}
    book = make_book("vol07", params={"glyph_near": {"groups": groups}, "glyph_analyzer": {"enabled": True}})
    img = np.full((400, 300), 255, np.uint8)
    img[50:120, 200:260] = 0
    ctx = make_ctx(tmp_path, book, raw={1: img})
    write_product(ctx, "glyph_match", 1, glyph_match=page_match(book="vol07", recs=[
        {"slot": 1, "verdict": "unsure", "candidates": [("宫", 0.90), ("官", 0.89)]},
        {"slot": 2, "verdict": "same", "char": "言", "cov": 0.95}]))
    write_product(ctx, "cell_shrink", 1, char_index=page_chars(book="vol07", recs=[
        {"slot": 1, "bbox_page": (30.0, 40.0, 110.0, 130.0)}, {"slot": 2, "bbox_page": (30.0, 140.0, 110.0, 230.0)}]))

    out = run_steps(ctx, 1, ["glyph_near", "glyph_analyzer"])
    near = {k: v[0] for k, v in out["glyph_near"].by_id_all().items()}
    assert list(near) == ["vol07:1:1:1"]                                        # 只有触发的格
    mo = near["vol07:1:1:1"].methods[0]
    assert mo.method == "cnn_small:gong" and mo.evidence == {"fold": "fold1"}  # 册号 7 % 2 折
    assert mo.sims["宮"] == mo.sims["宫"] and mo.sims["宫"] + mo.sims["官"] == pytest.approx(1, abs=1e-3)
    assert out["glyph_near"].methods_sha.startswith("gong:cnn_small=")

    fin = out["glyph_analyzer"].by_id()
    a, b = fin["vol07:1:1:1"], fin["vol07:1:1:2"]
    assert a.p_src == "near:cnn_small:gong"
    want = load_method("cnn_small", str(tiny_model)).calibrate(mo.sims)
    assert {c.char: c.p for c in a.cands if c.p is not None} == want
    assert b.cands[0].char == "言" and b.cands[0].p is None and b.p_src == ""


def test_p_other_only_serialized_when_set():
    """B3 定稿：`p_other`（都不对的概率）现在恒 None、不落盘；给了才写。"""
    from open_guji_cv.products.kinds.read import FinalRec
    assert "p_other" not in FinalRec(id="b:1:1:1", slot=1).model_dump(mode="json")
    r = FinalRec(id="b:1:1:1", slot=1, p_other=0.05)
    assert r.model_dump(mode="json")["p_other"] == 0.05
    assert FinalRec.model_validate_json(r.model_dump_json()).p_other == 0.05


@pytest.mark.real_near_universal
def test_universal_default_groups():
    """2026-12-05：`glyph_near.universal` 缺省开，登记表里带 flow_shape 的注册组自动挂；书里同 id 的组盖掉通用的；`universal: false` 全关。"""
    from open_guji_cv.steps.glyph_near import GlyphNearParams
    p = GlyphNearParams()
    assert len(p.groups) >= 70 and p.methods_sha
    assert all(set(v["methods"]) == {"flow_shape"} and v["trigger"] == "cands" for v in p.groups.values())
    mine = {"rr": {"ref": "rr", "trigger": "cands", "methods": {"rr_shape": "config/groups/rr_shape.json"}}}
    q = GlyphNearParams(groups=mine)
    assert list(q.groups["rr"]["methods"]) == ["rr_shape"] and len(q.groups) == len(p.groups)
    z = GlyphNearParams(universal=False)
    assert z.groups == {} and z.methods_sha == ""
