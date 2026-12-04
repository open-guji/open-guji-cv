# -*- coding: utf-8 -*-
"""follow_ref_rival（k12）：同族异体不当对手，形近字照旧算。用 cv 的真关系层事实（`_RivalFacts`）。"""
from open_guji_cv.clustering.variants import VariantMap
from open_guji_cv.steps.seed_admit import _RivalFacts

from open_guji_cv.impl.wenben import follow_ref_hooks as m

F = _RivalFacts(VariantMap.load())


def _skip(ref, lib, cands, via="variants"):
    return m.rival_skip(ref=ref, lib=lib, cands=[(c, 0.9) for c in cands], via=via, facts=F)


def test_family_third_form_skipped():
    assert _skip("吳", "吴", ["吴", "呉", "昊"]) == ["呉"]       # 昊 形近、无边，仍算对手
    assert _skip("嵗", "歳", ["歳", "歲", "藏"]) == ["歲"]


def test_table_pairs_too():
    """嵗=歳、吳=吴 在册 yaml 的 follow_ref 表里，走表路（via=None）。"""
    assert _skip("吳", "吴", ["吴", "呉", "昊"], via=None) == ["呉"]
    assert _skip("傳", "𫝊", ["𫝊", "博", "傅"], via=None) is None


def test_family_without_edge_k12():
    """k12：边表缺边但同义、且一头强关系的同族（r62）。"""
    assert _skip("隐", "𨼆", ["𨼆", "隠", "隱"], via=None) == ["隠", "隱"]
    assert _skip("隐", "隠", ["隠", "𨼆"], via=None) == ["𨼆"]
    assert _skip("虗", "虛", ["虛", "虚", "䖍"], via=None) == ["虚"]


def test_lookalikes_and_weak_edges_stay_rivals():
    assert _skip("傳", "𫝊", ["𫝊", "博", "傅"]) is None       # 傅：T2 单来源，不算同族
    assert _skip("教", "敎", ["敎", "赦", "敖"]) is None
    assert _skip("擊", "撃", ["撃", "繫", "摰"]) is None
    assert _skip("悦", "悅", ["悅", "恱"]) is None            # 恱：T2 单来源、不同义
    assert _skip("隐", "隠", ["隠", "聰"]) is None


def test_variant_norm_k13():
    """k13：两形已归一放 canon；库首位是形近不同字不放。"""
    canon = {"眀": "明", "凢": "凡"}.get
    f = lambda c: canon(c, c)
    assert m.variant_norm(lane="witness3", char="眀", form="明", canon=f, lib="明") == "明"
    assert m.variant_norm(lane="witness3", char="眀", form="明", canon=f, lib="朋") is None
    assert m.variant_norm(lane="witness3", char="凡", form="凢", canon=f, lib="几") is None
    assert m.variant_norm(lane="witness3", char="凡", form="凢", canon=f, lib="凡") == "凡"
    assert m.variant_norm(lane="witness3", char="嵗", form="歲", canon=f, lib="歲") is None   # 本表没归一
    assert m.variant_norm(lane="witness3", char="眀", form="明", canon=None, lib="明") is None



def _rank(char, forms, cands=(), lib=None):
    return m.variant_rank(lane="witness3", char=char, forms=tuple(forms), cur=None,
                          cands=tuple((c, 0.9) for c in cands), lib=lib)


def test_variant_rank_writes_carved_form():
    """k17 variant_rank 刻形版（Sheldon 11-16：圗兾凢来 文字层照刻形写）：库里异体排在参校本字前才放，放异体。"""
    assert _rank("冀", [(2, "兾", 0.93)], cands=["翼", "兾", "冀"], lib="翼") == "兾"
    assert _rank("冀", [(2, "兾", 0.93)], cands=["翼", "兾"], lib="翼") == "兾"        # 参校本字不在前几名
    assert _rank("圖", [(3, "圗", 0.95)], cands=["圓", "圖", "圗"], lib="圓") is None  # 参校本字排在异体前：送审
    assert _rank("圖", [(1, "圗", 0.98)], cands=["圗", "圖"], lib="圗") == "圗"        # 库首位就是刻形
    assert _rank("圖", [(0, "圗", None)]) is None                                     # 现字不算证据
    assert _rank("說", [(2, "説", 0.94)], cands=["訛", "説"], lib="訛") is None        # 不在四对里
    assert _rank("凡", [(2, "凢", 0.94)], cands=["几", "凢"], lib="几") is None        # 库首位是形近不同字


def _rank(char, forms, cands=(), cur=None, lib=None):
    return m.variant_rank(lane="witness3", char=char, forms=tuple(forms), cur=cur,
                          cands=tuple((c, 0.9) for c in cands), lib=lib)


def test_variant_rank_writes_carved_form():
    """k17／k27 variant_rank 刻形版：库里异体排在参校本字前才放，放异体。"""
    assert _rank("冀", [(2, "兾", 0.93)], cands=["翼", "兾", "冀"], lib="翼") == "兾"
    assert _rank("冀", [(2, "兾", 0.93)], cands=["翼", "兾"], lib="翼") == "兾"
    assert _rank("圖", [(3, "圗", 0.95)], cands=["圓", "圖", "圗"], lib="圓") is None
    assert _rank("圖", [(1, "圗", 0.98)], cands=["圗", "圖"], lib="圗") == "圗"
    assert _rank("圖", [(0, "圗", None)]) is None
    assert _rank("說", [(2, "説", 0.94)], cands=["訛", "説"], lib="訛") is None
    assert _rank("凡", [(2, "凢", 0.94)], cands=["几", "凢"], lib="几") is None


def test_k27_new_rank_pairs():
    """k27：卷→巻、彊→疆（图为刻形异体）；库首位是形近字则不放。"""
    assert _rank("卷", [(1, "巻", 0.95)], cands=["巻", "卷"], lib="巻") == "巻"
    assert _rank("彊", [(2, "疆", 0.93)], cands=["殭", "疆", "彊"], lib="殭") == "疆"
    assert _rank("卷", [(3, "巻", 0.9)], cands=["券", "卷", "巻"], lib="券") is None   # 卷排在巻前：送审


def test_lai_margin():
    """k23：来/來 写 来 须来分高出 0.02。"""
    cands = [("来", 0.95), ("來", 0.90)]
    assert m.variant_rank(lane="witness3", char="來", forms=((1, "来", 0.95),), cur=None, cands=tuple(cands), lib=None) == "来"
    close = [("来", 0.91), ("來", 0.90)]
    assert m.variant_rank(lane="witness3", char="來", forms=((1, "来", 0.91),), cur=None, cands=tuple(close), lib=None) is None


def test_k27_lookalike_blocks():
    assert _rank("曠", [(1, "壙", 0.9)], cands=["壙", "曠"], lib="壙") is None          # 不在 RANK_PAIRS，常规
    assert m.variant_norm(lane="witness3", char="曠", form="曠", canon=lambda c: c, lib="壙") is None


def test_keep_cur_both_directions():
    """A24 11-20：取消归一后 lane 通道放整理本变体。方向一 cur 变体、char 目标；方向二 char 变体、forms 含目标。"""
    assert _rank("明", [], cur="眀", lib="明") == "眀"                                   # 方向一
    assert _rank("明", [], cur="眀", lib="朋") is None                                   # 形近黑名单
    assert _rank("莭", [(2, "節", 0.9, )], cur="卽", lib="卽") == "莭"                   # 方向二（37:225:5:9）
    assert _rank("莭", [], cur="卽", lib="卽") is None                                   # forms 里没目标字不放
