# -*- coding: utf-8 -*-
"""`symbol_coord_dup`（P0-K）：坐标兜底字＝相邻格锚定对位字的无锚格，对符号通道当空格位。数据自造。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps import seed_admit_cell_state as scs
from open_guji_cv.steps.seed_admit import SeedAdmitParams

B = "tbook:1"


def _col(chars, sub="b"):
    return ColumnAdmit(col=1, chars=[
        AdmitRec(id=f"{B}:1:{s}{sub}", slot=s, sub=sub, admit=False, char=c, doubts=["near_form"], provenance="", evidence={})
        for s, c in chars.items()])


def test_dup_of_next_anchored_char_becomes_blank():
    """19 字(锚定)、20 ○(无锚定，坐标说宋)、21 宋(锚定宋)：20 的坐标字是 21 的锚定字 → 空格位。"""
    col = _col({19: "字", 20: "○", 21: "宋"})
    amap = {f"{B}:1:19b": ("字", "equal"), f"{B}:1:21b": ("宋", "equal")}
    coord = {f"{B}:1:19b": "字", f"{B}:1:20b": "宋"}
    got = scs._coord_dup_as_blank([col], amap, coord)
    assert got[f"{B}:1:20b"] == "" and got[f"{B}:1:19b"] == "字"
    assert coord[f"{B}:1:20b"] == "宋"                       # 不改入参


def test_not_dup_or_anchored_untouched():
    col = _col({19: "字", 20: "○", 21: "曰"})
    amap = {f"{B}:1:19b": ("字", "equal"), f"{B}:1:21b": ("曰", "equal")}
    coord = {f"{B}:1:20b": "宋"}                              # 坐标字与相邻锚定字都不同：真对位说是宋，不碰
    assert scs._coord_dup_as_blank([col], amap, coord)[f"{B}:1:20b"] == "宋"
    amap[f"{B}:1:20b"] = ("宋", "replace")                    # 本格有锚定对位字：不碰
    coord = {f"{B}:1:20b": "宋", f"{B}:1:21b": "宋"}
    assert scs._coord_dup_as_blank([col], amap, coord)[f"{B}:1:20b"] == "宋"


def test_other_sub_row_not_neighbor():
    """相邻只看同列同行（sub）：另一半（a）同槽位的锚定字不算。"""
    a = _col({20: "宋"}, sub="a")
    b = _col({20: "○"}, sub="b")
    cc = ColumnAdmit(col=1, chars=a.chars + b.chars)
    amap = {f"{B}:1:20a": ("宋", "equal")}
    coord = {f"{B}:1:20b": "宋"}
    assert scs._coord_dup_as_blank([cc], amap, coord)[f"{B}:1:20b"] == "宋"


def test_symbol_ref_blank_admits_after_dup_as_blank():
    col = _col({19: "字", 20: "○", 21: "宋"})
    col.chars[1].doubts = ["symbol", "iron_vs_coord"]
    amap = {f"{B}:1:19b": ("字", "equal"), f"{B}:1:21b": ("宋", "equal")}
    coord = {f"{B}:1:19b": "字", f"{B}:1:20b": "宋"}
    p = SeedAdmitParams(db_path="x")
    mmap = {f"{B}:1:20b": NS(candidates=[("○", 0.998), ("口", 0.7)])}
    assert scs._symbol_ref_blank_pass(p, [col], mmap, coord) == 0                 # 坐标字非空：不放
    assert scs._symbol_ref_blank_pass(p, [col], mmap, scs._coord_dup_as_blank([col], amap, coord)) == 1
    r = col.chars[1]
    assert (r.admit, r.channel, r.char) == (True, "symbol_ref_blank", "○")


def test_param_retired_always_on():
    """2026-12-23 起固定行为（CV4，CV0 同意）：字段已删；老配置写 true 照读，写 false 报错。"""
    import pytest
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    assert "symbol_coord_dup" not in SeedAdmitParams.model_fields
    assert "symbol_coord_dup" not in SeedAdmitParams(db_path="x").model_dump()
    SeedAdmitParams(db_path="x", symbol_coord_dup=True)          # 照读（wenyuange@26 书层还写着 true）
    with pytest.raises(Exception):
        SeedAdmitParams(db_path="x", symbol_coord_dup=False)


# ---- 端到端：两种版式各一册的冻结小样（数据自造，缺省参数、不开任何开关；2026-12-23 CV0 要求）----

def _page_cols(spec):
    """spec: {列号: {槽位: (字, doubts)}} → (cols, amap, coord)；amap/coord 由 spec 里的第三、四项给。"""
    cols, amap, coord = [], {}, {}
    for cno, cells in spec.items():
        recs = []
        for s, (ch, doubts, anchor, cref) in cells.items():
            rid = f"{B}:{cno}:{s}b"
            recs.append(AdmitRec(id=rid, slot=s, sub="b", admit=False, char=ch, doubts=doubts, provenance="", evidence={}))
            if anchor:
                amap[rid] = (anchor, "equal")
            if cref is not None:
                coord[rid] = cref
        cols.append(ColumnAdmit(col=cno, chars=recs))
    return cols, amap, coord


def _run_symbol_path(spec):
    """缺省参数下走 seed_admit_post 里那一段：坐标字当空格位 → symbol_ref_blank 通道；返回被放行的格 id。"""
    cols, amap, coord = _page_cols(spec)
    p = SeedAdmitParams(db_path="x")                                 # 全缺省：字段已删，行为固定
    assert p.symbol_ref_blank or p.symbol_shape                      # 缺省下这条路是通的（post 里的前置条件）
    mmap = {r.id: NS(candidates=[("○", 0.998), ("口", 0.7)]) for c in cols for r in c.chars}
    coord2 = scs._coord_dup_as_blank(cols, amap, coord)
    n = scs._symbol_ref_blank_pass(p, cols, mmap, coord2)
    return n, sorted(r.id for c in cols for r in c.chars if r.admit)


SYM = ["symbol", "iron_vs_coord"]


def test_e2e_hanshu_style_ring_cells_flip():
    """汉书版式（印的圈占格、坐标借了相邻格的锚定字）：圈格应放行为 ○，有锚定字的正文格一格不动。"""
    spec = {
        1: {1: ("字", ["near_form"], "字", "字"), 2: ("○", SYM, None, "宋"), 3: ("宋", ["near_form"], "宋", "宋"),
            4: ("文", ["near_form"], "文", "文"), 5: ("○", SYM, None, "章"), 6: ("章", ["near_form"], "章", "章")},
        2: {1: ("甲", ["near_form"], "甲", "甲"), 2: ("○", SYM, None, "乙"), 3: ("乙", ["near_form"], "乙", "乙")},
    }
    n, flipped = _run_symbol_path(spec)
    assert n == 3 and flipped == [f"{B}:1:2b", f"{B}:1:5b", f"{B}:2:2b"]


def test_e2e_maijing_style_zero_flips():
    """脉经／康熙版式（正文为主、坐标字与相邻锚定字不重复，或本格自己有锚定字）：应 0 翻转。"""
    spec = {
        1: {1: ("字", ["near_form"], "字", "字"), 2: ("曰", SYM, None, "日"), 3: ("宋", ["near_form"], "宋", "宋"),
            4: ("文", SYM, "文", "文"), 5: ("章", SYM, "章", "文")},        # 4／5 本格有锚定字：不碰；2 坐标字≠邻格锚定字：不碰
        2: {1: ("甲", ["near_form"], "甲", "甲"), 2: ("乙", ["near_form"], "乙", "乙")},
    }
    n, flipped = _run_symbol_path(spec)
    assert n == 0 and flipped == []
