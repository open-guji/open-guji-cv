# -*- coding: utf-8 -*-
"""`match_ref_nm_gap`（脉经 1:24:11:13 干/千）：match_ref 遇 never_match 护栏且库第二名差距太小时只送审，缺省关。"""
from __future__ import annotations

import numpy as np

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, page_match, write_product
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.kinds.recog import AlignRec, PageAlignRef
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL, SLOT = "tbook", 1, 1, 15
CID = f"{BOOK}:{PAGE}:{COL}:{SLOT}"


def _run(tmp_path, monkeypatch, *, cands, guard, params=None):
    from helpers import split_seed_admit_consts
    from open_guji_cv.steps.seed_admit_params import _CONSTANTS
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False, seg_impl="wenben"), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict="unsure", cov=cands[0][1], wmax=1.5, candidates=cands, guard=guard)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=cands[0][0], align_op="equal")], coord=[]))
    merged, consts = split_seed_admit_consts({"shadow_veto": False, "group_flow": ("jys",), "admit_rules": {"ref_only_form": "pass"}, **(params or {})})
    for k, v in consts.items():
        monkeypatch.setitem(_CONSTANTS, k, v)
    ctx.params["char_decide"] = SeedAdmitParams(**merged)   # 只量通道本身；二期「整理本不能单独证明字形」另见 test_admit_score
    (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


def test_default_off_keeps_match_ref(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.9905)], guard="never_match")
    assert r.channel == "match_ref" and r.char == "干"


def test_gap_small_goes_review(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.9905)], guard="never_match",
             params={"match_ref_nm_gap": 0.01})
    assert not r.admit and "match_ref_nm_gap" in r.doubts


def test_gap_large_keeps(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.95)], guard="never_match",
             params={"match_ref_nm_gap": 0.01})
    assert r.channel == "match_ref"


def test_no_guard_keeps(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("干", 0.9983), ("千", 0.9905)], guard=None,
             params={"match_ref_nm_gap": 0.01})
    assert r.channel == "match_ref"


def _run_ctx(tmp_path, monkeypatch, *, cands, align, ctx_char, params=None, guard=None, op="replace", seg="wenben"):
    from helpers import page_decision
    ctx = make_ctx(tmp_path, make_book(BOOK, iron_gate=False, seg_impl=seg), monkeypatch=monkeypatch)
    # 同义异体登记（歲歳 等）后，组内定形（`_image_ranks`）要看本格字块，读不到整页报错；本文件测的是规则，摆一张空白字块。
    ctx.cache.put(BOOK, "char_patch", f"p{PAGE:04d}c{COL:02d}s{SLOT}", np.full((40, 40), 255, np.uint8))
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, verdict="unsure", cov=cands[0][1], wmax=9.0, candidates=cands, guard=guard)]))
    write_product(ctx, "align_ref", PAGE, align_ref=PageAlignRef(
        page=PAGE, anchored=True,
        chars=[AlignRec(id=CID, col=COL, slot=SLOT, align_char=align, align_op=op)], coord=[]))
    write_product(ctx, "context_decide", PAGE, context_decision=page_decision(
        PAGE, BOOK, col=COL, recs=[dict(slot=SLOT, char=ctx_char, margin=0.77, source="context",
                                        ranked=[[ctx_char, 0.89]], used_context=True)]))
    from helpers import seed_admit_consts, split_seed_admit_consts
    merged, consts = split_seed_admit_consts({"shadow_veto": False, "group_flow": ("jys",), "ref_ctx_lib_dissent": False, "admit_rules": {"ref_only_form": "pass"}, **(params or {})})
    with seed_admit_consts(**consts):
        ctx.params["char_decide"] = SeedAdmitParams(**merged)   # 缺省已开（12-21），本文件其余用例要旧行为
        (col,) = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"].columns
    (r,) = col.chars
    return r


def test_ref_ctx_lib_dissent(tmp_path, monkeypatch):
    c = dict(cands=[("大", 0.990), ("太", 0.927)], align="太", ctx_char="太")
    r0 = _run_ctx(tmp_path, monkeypatch, **c)
    r1 = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_lib_dissent": True})
    assert r0.admit and r0.char == "太"                      # 缺省关＝旧行为
    assert not r1.admit and "ref_ctx_lib_dissent" in r1.doubts


def test_context_gap_book(tmp_path, monkeypatch):
    c = dict(cands=[("冐", 0.9889), ("胃", 0.9625)], align="胃", ctx_char="胃")
    r0 = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_lib_dissent": True})
    r1 = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_lib_dissent": True, "context_lib_dissent_gap_book": 0.02})
    assert r0.admit                                           # 差 .026 < 0.03，旧阈拦不到
    assert not r1.admit


def test_nm_gap_also_blocks_context(tmp_path, monkeypatch):
    c = dict(cands=[("干", 0.9983), ("千", 0.9905)], align="干", ctx_char="干", guard="never_match", op="equal")
    r0 = _run_ctx(tmp_path, monkeypatch, **c)
    r = _run_ctx(tmp_path, monkeypatch, **c, params={"match_ref_nm_gap": 0.01})
    assert r0.admit and not r.admit


def test_pure_pair_review_and_default_off(tmp_path, monkeypatch):
    kw = dict(cands=[("千", 0.998), ("干", 0.99)], guard="never_match")
    assert _run(tmp_path, monkeypatch, **kw).channel == "match_ref"
    r = _run(tmp_path, monkeypatch, params={"pure_meaning_pairs": ("千干",)}, **kw)
    assert not r.admit and "pure_meaning_pair" in r.doubts


def test_pure_pair_other_char_keeps(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("大", 0.998), ("干", 0.9)], guard=None,
             params={"pure_meaning_pairs": ("千干",)})
    assert r.channel == "match_ref"


def test_ref_ctx_carved_form_switch_review_keep(tmp_path, monkeypatch):
    """`ref_ctx_carved_gap`（全唐文 昵/眤、遙/遥）：缺省关；开后异体组内取库首位刻形，难分送审，整理本字不在候选不动。"""
    on = {"ref_ctx_carved_gap": 0.02}
    c = dict(cands=[("遥", 0.9838), ("遙", 0.949)], align="遙", ctx_char="遙")
    assert _run_ctx(tmp_path, monkeypatch, **c).char == "遙"                      # 缺省关＝旧行为
    r = _run_ctx(tmp_path, monkeypatch, **c, params=on)
    assert r.admit and r.channel == "ref_ctx" and r.char == "遥"
    c2 = dict(cands=[("昵", 0.9646), ("眤", 0.9614)], align="眤", ctx_char="眤")  # 差 .003 < 0.005
    r2 = _run_ctx(tmp_path, monkeypatch, **c2, params=on)
    assert not r2.admit and "ref_ctx_variant_form" in r2.doubts
    c3 = dict(cands=[("洏", 0.9323), ("而", 0.8721)], align="而", ctx_char="而")  # 库首位 cov<0.97：不动（045:88:4:6 图上是而）
    r3 = _run_ctx(tmp_path, monkeypatch, **c3, params=on)
    assert r3.admit and r3.char == "而"
    c4 = dict(cands=[("歳", 0.99), ("歲", 0.95)], align="歲", ctx_char="歲")      # follow_ref 登记的对：不动
    r4 = _run_ctx(tmp_path, monkeypatch, **c4, params={**on, "follow_ref": "歲=歳,歳=歲"})
    assert r4.admit and r4.char == "歲"


def test_ref_ctx_carved_follow_ref_has_priority(tmp_path, monkeypatch):
    """书层 follow_ref（全唐文五对：獵𤢪 妃𡚱 賛贊 歲歳 敎教，Sheldon 11-01/02 定照参校本）优先：开关开着也不改字（`_ref_ctx_carved` 第一道闸）。"""
    from open_guji_cv.steps.seed_admit_common import _direct_variant_edge
    # 12-25：歲歳 登记成同义异体后对照组走 match_replace、不再经 ref_ctx，补 說説、於扵（对照组现仍走 ref_ctx 改成刻形）保证至少一对对照
    fr = "獵=𤢪,𤢪=獵,妃=𡚱,𡚱=妃,賛=贊,贊=賛,歲=歳,歳=歲,敎=教,教=敎,說=説,説=說,於=扵,扵=於"
    n_edge = 0
    for a, b in ("獵𤢪", "妃𡚱", "賛贊", "歲歳", "敎教", "說説", "於扵"):
        for ref, top in ((a, b), (b, a)):
            c = dict(cands=[(top, 0.99), (ref, 0.95)], align=ref, ctx_char=ref)
            r = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_carved_gap": 0.02, "follow_ref": fr})
            assert r.admit and r.char == ref, (ref, top)
            if _direct_variant_edge(top, ref):          # 对照：没登记 follow_ref 时，走到 ref_ctx 的对会改成刻形
                r0 = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_ctx_carved_gap": 0.02})
                if r0.channel == "ref_ctx":             # 语义字已并的对走 ref_lib 分支，不经本开关
                    n_edge += 1
                    assert r0.char == top, (ref, top)
    assert n_edge >= 1


_PAIRS = "望朢>望,別别>别,遙遥>遥"


def test_carved_pairs_parse_and_pure():
    from open_guji_cv.steps.seed_admit_common import _parse_carved_pairs
    from open_guji_cv.steps.seed_admit_pick import _ref_ctx_carved
    t = _parse_carved_pairs(_PAIRS + ",奥奧>X,甲甲>甲,乙丙>丁,")
    assert t == {frozenset("望朢"): "望", frozenset("別别"): "别", frozenset("遙遥"): "遥"}   # 坏项跳过
    assert _ref_ctx_carved("遙", [("遥", 0.97), ("遙", 0.96)], 0.0, 0.0, None, 0.97, t) == ("switch", "遥")
    assert _ref_ctx_carved("望", [("朢", 0.99), ("望", 0.98)], 0.0, 0.0, None, 0.97, t) == ("keep", None)
    # 表外的对、gap=0 时不动；follow_ref 登记的对优先于表
    assert _ref_ctx_carved("奧", [("奥", 0.99), ("奧", 0.98)], 0.0, 0.0, None, 0.97, t) == ("keep", None)
    assert _ref_ctx_carved("遙", [("遥", 0.97), ("遙", 0.96)], 0.0, 0.0, {"遙": "遥"}, 0.97, t) == ("keep", None)


def test_carved_pairs_default_off_and_review_gap_default(tmp_path, monkeypatch):
    """缺省空＝旧行为、参数 dump 不变；开表后表内对按表取，表外不动；`ref_ctx_carved_review_gap` 缺省 0.02：lead<0.02 送审。"""
    # 刻本（seg=None）一册收尾要给各字组算 IDS 指纹（`ids_online.fingerprint`），十次收尾里反复整文件 sha256
    # 同一批模板库，占了本条九成耗时（约 18 秒）。用例里这些文件不变，按路径记住哈希；断言不受影响。
    import functools
    from open_guji_cv.groups import ids_online
    monkeypatch.setattr(ids_online, "_sha", functools.lru_cache(maxsize=None)(ids_online._sha))
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams as P
    from open_guji_cv.steps.seed_admit_params import _DUMP_DROP
    d = P().model_dump()
    for cond, keys in _DUMP_DROP:
        if cond(P()):
            for k in keys:
                d.pop(k, None)
    assert "ref_carved_pairs" not in d and "ref_ctx_carved_review_gap" not in d       # 关着时不进参数 dump：各册指纹不变
    assert P().ref_ctx_carved_review_gap == 0.02
    for seg in ("wenben", None):                              # 写本、刻本各一册
        c = dict(cands=[("遥", 0.9838), ("遙", 0.949)], align="遙", ctx_char="遙", seg=seg)
        assert _run_ctx(tmp_path, monkeypatch, **c).char == "遙"                              # 缺省关
        r = _run_ctx(tmp_path, monkeypatch, **c, params={"ref_carved_pairs": _PAIRS})
        assert r.admit and r.char == "遥" and r.evidence["replaced_form"]["src"] == "ref_ctx_carved"
        c2 = dict(cands=[("朢", 0.9532), ("望", 0.9516)], align="望", ctx_char="望", seg=seg)
        r2 = _run_ctx(tmp_path, monkeypatch, **c2, params={"ref_carved_pairs": _PAIRS})
        assert r2.admit and r2.char == "望"                                                  # 表字＝整理本字：照放
        c3 = dict(cands=[("奥", 0.9532), ("奧", 0.9516)], align="奧", ctx_char="奧", seg=seg)
        r3 = _run_ctx(tmp_path, monkeypatch, **c3, params={"ref_carved_pairs": _PAIRS, "variant_tie_gap": 0.0})
        assert r3.admit and r3.char == "奧"                                                  # 表外的对不动（关掉 variant_tie 单看字对表）
        r3b = _run_ctx(tmp_path, monkeypatch, **c3, params={"ref_carved_pairs": _PAIRS})
        assert not r3b.admit and "variant_tie" in r3b.doubts                                 # 表外的异体对近平分：variant_tie 缺省退待审（CV4 12-22）
        c4 = dict(cands=[("昵", 0.9746), ("眤", 0.9614)], align="眤", ctx_char="眤", seg=seg)  # 领先 .0132：旧 review_gap 放整理本字
        r4 = _run_ctx(tmp_path, monkeypatch, **c4, params={"ref_ctx_carved_gap": 0.02})
        assert not r4.admit and "ref_ctx_variant_form" in r4.doubts


def test_carved_pairs_any_machine_channel(tmp_path, monkeypatch):
    """表对所有机器通道放行的字生效（全唐文 別/别 多走 group_flow／match_ref，不止 ref_ctx）；人裁不动。"""
    kw = dict(cands=[("别", 0.995), ("別", 0.99)], guard=None)
    r0 = _run(tmp_path, monkeypatch, **kw)
    assert r0.admit and "replaced_form" not in r0.evidence
    r = _run(tmp_path, monkeypatch, params={"ref_carved_pairs": _PAIRS}, **kw)
    if r0.char != "别":
        assert r.admit and r.char == "别" and r.evidence["replaced_form"] == {"from": r0.char, "to": "别", "src": "ref_carved_pairs"}
    else:
        assert r.char == "别"


# ── `ref_unsure_min_cov`（北行 髮→鬚、圍→圉：整理本×库首位在库判 unsure、cov 不高时不放，缺省关）──
def test_ref_unsure_min_cov_default_off(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("鬚", 0.915), ("髮", 0.90)], guard=None)
    assert r.channel == "match_ref" and r.char == "鬚"


def test_ref_unsure_min_cov_blocks_low(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("鬚", 0.915), ("髮", 0.90)], guard=None,
             params={"ref_unsure_min_cov": 0.98})
    assert not r.admit and "ref_unsure_cov" in r.doubts


def test_ref_unsure_min_cov_keeps_high(tmp_path, monkeypatch):
    r = _run(tmp_path, monkeypatch, cands=[("甲", 0.995), ("申", 0.90)], guard=None,
             params={"ref_unsure_min_cov": 0.98})
    assert r.channel == "match_ref"
