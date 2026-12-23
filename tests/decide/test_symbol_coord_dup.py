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
