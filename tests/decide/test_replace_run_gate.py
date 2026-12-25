# -*- coding: utf-8 -*-
"""整段等长补配错位闸（CV4 2026-12-25，CV0 令：纳兰词 172:6）：对位里连续 replace 段（册级补丁 align_gap_patch／replace_max_len 放大后出现，默认一格一字）
里有碎框／并格，或有格 3a 读字很有把握却等于邻格的整理本字 → 段内靠整理本位置放行的格（p_ref／context／ref_lib／ref_ctx）退待审。
match_ref、人裁钉、段外格、短段（<3）、整理本字本来就扁（一二三）的不动。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import _replace_run_pass, replace_run_defects


def _col(heights, col=1, x0=100.0, w=40.0, h0=100.0):
    chars, y = [], h0
    for k, h in enumerate(heights, 1):
        chars.append({"id": f"1:1:{col}:{k}", "cell_type": "char", "slot": k, "bbox_page": [x0, y, x0 + w, y + h]})
        y += h + 4
    return {"col": col, "chars": chars}


def _ar(ops, chars):
    """ops：{格号: op}；chars：{格号: 整理本字}"""
    return {"chars": [{"id": f"1:1:1:{k}", "align_op": op, "align_char": chars.get(k, "天")} for k, op in ops.items()]}


def _ctx(col, ar, gm=None):
    prods = {"char_index": {"columns": [col]}, "align_ref": ar, "glyph_match": gm or {"columns": []}}
    return NS(product=lambda kind, page: prods[kind], log=lambda m: None)


def _rec(k, ch, channel="p_ref", admit=True, ev=None):
    return NS(id=f"1:1:1:{k}", char=ch, admit=admit, provenance="match", channel=channel, evidence=dict(ev or {}), doubts=[], sub=None)


H = [40] * 12
EQ = {k: "equal" for k in range(1, 13)}


def _go(hs, ops, refs, recs, gm=None):
    col = _col(hs)
    n = _replace_run_pass(_ctx(col, _ar(ops, refs), gm), 1, [NS(chars=recs)])
    return n, recs


def _run_ops(first, last):
    return {**EQ, **{k: "replace" for k in range(first, last + 1)}}


def test_small_box_in_replace_run_demotes_ref_driven_cells():
    """172:6：一个字劈成两格（框过小），整段 7 对 7 按位置补配 → 段里 p_ref／context 放行的格退待审，match_ref 不动。"""
    hs = list(H); hs[1] = 12                           # 第 2 格 0.3 倍
    refs = {k: "字甲乙丙丁戊己庚"[k - 1] for k in range(1, 9)}
    recs = [_rec(3, "丙"), _rec(4, "丁", channel="context"), _rec(5, "戊", channel="match_ref"), _rec(6, "己"), _rec(9, "甲", channel="p_ref")]
    n, _ = _go(hs, _run_ops(1, 7), refs, recs)
    assert n == 3
    assert [r.admit for r in recs] == [False, False, True, False, True]          # 3、4、6 降；5 match_ref 不动；9 在段外不动
    r = recs[0]
    assert r.doubts == ["seg_defect", "replace_run"] and r.channel is None and r.evidence["replace_run"]["kind"] == "geom"
    assert r.evidence["demoted_from"] == {"channel": "p_ref", "by": "replace_run"}


def test_shift_evidence_demotes_even_when_boxes_look_normal():
    """框都正常，但格 4 的 3a 首选「天」cov 0.99，而「天」是邻格 3 的整理本字 → 位置错开，整段 p_ref 退待审。"""
    refs = {1: "已", 2: "慣", 3: "天", 4: "涯", 5: "莫", 6: "浪", 7: "愁"}
    gm = {"columns": [{"chars": [{"id": "1:1:1:4", "candidates": [["天", 0.99], ["美", 0.8]]}]}]}
    recs = [_rec(3, "天"), _rec(7, "愁", channel="context")]
    n, _ = _go(H, _run_ops(1, 7), refs, recs, gm)
    assert n == 2 and all(not r.admit for r in recs) and recs[0].evidence["replace_run"]["kind"] == "shift"


def test_normal_replace_run_untouched():
    """没有碎框／并格、读字也和整理本位置不矛盾：照常放行（册级补丁补配的正常段不受影响）。"""
    refs = {k: "甲乙丙丁戊己庚"[k - 1] for k in range(1, 8)}
    gm = {"columns": [{"chars": [{"id": "1:1:1:4", "candidates": [["丁", 0.99]]}]}]}
    recs = [_rec(3, "丙"), _rec(4, "丁", channel="context")]
    n, _ = _go(H, _run_ops(1, 7), refs, recs, gm)
    assert n == 0 and all(r.admit for r in recs)


def test_flat_ref_char_in_run_is_exempt():
    """整理本字是「一」的格本来就扁（暈／一／衫，纳兰词 48:2）：不算碎框。"""
    hs = list(H); hs[3] = 3
    refs = {1: "暈", 2: "衫", 3: "甲", 4: "一", 5: "乙"}
    recs = [_rec(3, "甲")]
    n, _ = _go(hs, _run_ops(2, 5), refs, recs)
    assert n == 0 and recs[0].admit


def test_short_run_untouched_and_human_pin_exempt():
    hs = list(H); hs[1] = 12
    refs = {k: "甲" for k in range(1, 8)}
    recs = [_rec(2, "甲")]
    assert _go(hs, _run_ops(1, 2), refs, recs)[0] == 0             # 段长 2 < 3：本来就是单字补配，不动
    recs = [_rec(3, "甲", channel="human", ev={"pin_level": "human"})]
    recs[0].provenance = "human"
    assert _go(hs, _run_ops(1, 7), refs, recs)[0] == 0


def test_pure_function_gap_breaks_run():
    """段要 slot 连续、都是 replace：中间隔一个 equal 就是两段，各自不足 3 格不判。"""
    hs = list(H); hs[0] = 12
    ops = {**EQ, 1: "replace", 2: "replace", 3: "equal", 4: "replace", 5: "replace"}
    assert replace_run_defects([_col(hs)], _ar(ops, {}), lambda i: None) == {}
