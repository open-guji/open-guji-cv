# -*- coding: utf-8 -*-
"""`ref_simplified_lib`（CV3 2026-12-02，脉经 2:9:1:5b）：整理本混入的纯简体字（清单 `simplified_refs.txt`）、库首位是其正字时放库字。
v1 `seeding.ref_admit_char` 的规则，v2 选字一直不经它，清单（#2475）因此没生效；这里把它接进 v2 的三条整理本通道。摆法照抄 test_seed_admit_ref_lib_coord_dissent。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import AlignRec, PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL, SLOT = "tbook", 1, 1, 15
CID = f"{BOOK}:{PAGE}:{COL}:{SLOT}"


def _run(tmp_path, monkeypatch, *, cands, align_char, params=None, verdict="unsure"):
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict=verdict, cov=cands[0][1], wmax=19.3, candidates=cands)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=align_char, align_op="replace")], coord=[]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "group_flow": ("jys",), "admit_rules": {"ref_only_form": "pass"}, **(params or {})})   # 只量通道本身；二期「整理本不能单独证明字形」另见 test_admit_score
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


def test_margin_channel_swaps_to_library_form_when_on(tmp_path, monkeypatch):
    """脉经 2:9:1:5b：库只有一个候选「數」cov 0.9465（<0.95 走 match_margin），整理本「数」。"""
    kw = dict(cands=[("數", 0.9465)], align_char="数")
    OFF = {"ref_simplified_veto": False, "variant_tie_gap": 0.003}                                       # 12-17 简体字闸缺省开，这些用例测的是「闸关」时的旧行为
    r = _run(tmp_path, monkeypatch, **kw, params=OFF)
    assert r.admit and r.channel == "match_margin" and r.char == "数"          # 缺省关：老行为不变
    r = _run(tmp_path, monkeypatch, **kw, params={"ref_simplified_lib": True, **OFF})
    assert r.admit and r.channel == "match_margin" and r.char == "數"
    assert r.evidence["replaced_form"] == {"from": "数", "to": "數", "src": "simplified_refs"}
    assert "replaced_form" not in _run(tmp_path, monkeypatch, **kw, params=OFF).evidence                 # 缺省关：不记


def test_mj_vol2_six_cells(tmp_path, monkeypatch):
    """脉经第 2 册 6 格（cv0.10.14 包里 match_margin 放简体的格；库首位与 cov 取自该包 glyph_match）：开了都放库字。"""
    cells = [("2:9:1:5b", "數", "数", 0.9465), ("2:6:9:9a", "數", "数", 0.947), ("2:23:2:18b", "數", "数", 0.9464),
             ("2:28:11:16b", "蟄", "蛰", 0.9467), ("2:28:12:1b", "蟄", "蛰", 0.8489), ("2:35:2:7", "祿", "禄", 0.9428)]
    for cid, top, ref, cov in cells:
        r = _run(tmp_path, monkeypatch, cands=[(top, cov)], align_char=ref, params={"ref_simplified_lib": True})
        assert r.admit and r.channel == "match_margin" and r.char == top, (cid, r.channel, r.char)
        assert _run(tmp_path, monkeypatch, cands=[(top, cov)], align_char=ref, params={"ref_simplified_veto": False}).char == ref, cid


def test_replace_channel_and_other_listed_chars(tmp_path, monkeypatch):
    for simp, trad in (("数", "數"), ("蛰", "蟄"), ("禄", "祿")):
        r = _run(tmp_path, monkeypatch, cands=[(trad, 0.97), ("別", 0.90)], align_char=simp, params={"ref_simplified_lib": True})
        assert r.admit and r.channel == "match_replace" and r.char == trad, (simp, r.channel, r.char)


def test_counterexamples_untouched(tmp_path, monkeypatch):
    on = {"ref_simplified_lib": True, "ref_simplified_veto": False}
    # 底本真刻简俗写：库首位就是简体本身，不动
    r = _run(tmp_path, monkeypatch, cands=[("数", 0.9465), ("數", 0.90)], align_char="数", params=on)
    assert r.char == "数"
    # 库首位是别的字（与整理本语义不同）：规则本身不换（走不到放行的格不进 _run，直接问规则）
    from open_guji_cv.clustering.seeding import ref_admit_char
    from open_guji_cv.clustering.variants import VariantMap
    assert ref_admit_char("数", [("別", 0.9465)], VariantMap.load()) == "数"
    # 不在清单的整理本字（尙：刻本通行形）：不动
    r = _run(tmp_path, monkeypatch, cands=[("尚", 0.97), ("別", 0.90)], align_char="尙", params=on)
    assert not r.admit or r.char == "尙"
    # 蛇是正字不是简体，不在清单
    r = _run(tmp_path, monkeypatch, cands=[("虵", 0.97), ("別", 0.90)], align_char="蛇", params=on)
    assert not r.admit or r.char == "蛇"


def test_param_not_in_dump_when_off():
    d = SeedAdmitParams().model_dump(mode="json", context={"hash": True})
    assert "ref_simplified_lib" not in d
    assert SeedAdmitParams(ref_simplified_lib=True).model_dump()["ref_simplified_lib"] is True
