# -*- coding: utf-8 -*-
"""Step7 圈号 ○ 遇整理本空格位（`symbol_ref_blank`，通道 `symbol_ref_blank`）。直接测 `_symbol_ref_blank_pass`，数据自造。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from tests.helpers import seed_admit_consts, split_seed_admit_consts
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _symbol_ref_blank_pass

B = "tbook:1"


def _run(cells, lib, coord, **params):
    params, consts = split_seed_admit_consts(params)
    with seed_admit_consts(**consts):
        return _run_p(SeedAdmitParams(db_path="x", symbol_ref_blank="○", **params), cells, lib, coord)


def _run_p(p, cells, lib, coord):
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=c.get("admit", False), char=c.get("char"),
                     doubts=list(c.get("doubts", [])), channel=c.get("channel"),
                     provenance=c.get("provenance", ""), evidence=c.get("evidence") or {})
            for s, c in cells.items()]
    mm = {f"{B}:1:{s}": NS(char=None, candidates=v, verdict="unsure", guard=None) for s, v in lib.items()}
    n = _symbol_ref_blank_pass(p, [ColumnAdmit(col=1, chars=recs)], mm, {f"{B}:1:{s}": c for s, c in coord.items()})
    return n, {r.slot: r for r in recs}


def test_admits_circle_on_blank_ref():
    n, r = _run({1: {"char": "○", "doubts": ["symbol"], "evidence": {"symbol": "○"}}},
                {1: [("○", 0.99), ("口", 0.9)]}, {1: ""})
    assert n == 1
    assert (r[1].admit, r[1].channel, r[1].char, r[1].provenance) == (True, "symbol_ref_blank", "○", "match")
    assert r[1].doubts == ["lane_symbol_ref_blank"] and "symbol" not in r[1].evidence


def test_demoted_symbol_records_demoted_from():
    n, r = _run({1: {"admit": True, "char": "○", "channel": "match_solo"}}, {1: [("○", 0.99)]}, {1: ""})
    assert n == 1 and r[1].evidence["demoted_from"] == {"channel": "match_solo", "by": "symbol_ref_blank"}


def test_leaves_alone():
    cells = {1: {"char": "○"}, 2: {"char": "○"}, 3: {"char": "○", "doubts": ["occluded"]},
             4: {"char": "○", "evidence": {"occluded": {"via": "coord"}}}, 5: {"char": "口"},
             6: {"char": "○", "admit": True, "channel": "human", "provenance": "human"}, 7: {"char": "○"}}
    lib = {i: [("○", 0.99)] for i in cells}
    lib[2] = [("○", 0.95)]       # cov 不够
    lib[5] = [("○", 0.99)]       # 机器字不是名单里的符号
    n, r = _run(cells, lib, {1: "日", 2: "", 3: "", 4: "", 5: "", 6: "", 7: None} | {})  # 1 整理本有字；7 对位没给
    assert n == 0 and not any(x.admit for k, x in r.items() if k != 6)


def test_on_by_default_off_when_emptied():
    d = SeedAdmitParams(db_path="x").model_dump()          # 2026-12-08 Sheldon 定：缺省开，所有书默认放 ○
    assert d["symbol_ref_blank"] == "○" and d["symbol_ref_blank_from"] == "口囗□日四" and d["symbol_ref_blank_cov"] == 0.97
    off = SeedAdmitParams(db_path="x", symbol_ref_blank="").model_dump()      # 设空串＝关，不进 dump
    assert "symbol_ref_blank" not in off and "symbol_ref_blank_from" not in off


# —— symbol_ref_blank_from（GUJI-777，史記 17/40/41 册 ○ 被判口）——

def test_from_admits_circle_misread_as_kou():
    kw = dict(symbol_ref_blank_from="口囗□日四")
    n, r = _run({1: {"char": "口"}}, {1: [("口", 0.975), ("○", 0.970), ("日", 0.9)]}, {1: ""}, **kw)
    assert n == 1 and (r[1].admit, r[1].channel, r[1].char) == (True, "symbol_ref_blank", "○")
    assert r[1].evidence["lane"]["from"] == "口"


def test_from_default_on_and_guards():
    cells, lib = {1: {"char": "口"}}, {1: [("口", 0.975), ("○", 0.970)]}
    assert _run(cells, lib, {1: ""})[0] == 1                                          # 缺省开
    assert _run(cells, lib, {1: ""}, symbol_ref_blank_from="")[0] == 0                # 设空＝关
    kw = dict(symbol_ref_blank_from="口囗□日四")
    assert _run(cells, lib, {1: "口"}, **kw)[0] == 0                                  # 整理本此位有字
    assert _run(cells, {1: [("口", 0.975), ("日", 0.9), ("四", 0.89), ("○", 0.97)]}, {1: ""}, **kw)[0] == 0   # ○ 不在前三
    assert _run(cells, {1: [("口", 0.995), ("○", 0.96)]}, {1: ""}, **kw)[0] == 0      # 差超 0.03／cov 不够
    assert _run({1: {"char": "白"}}, lib, {1: ""}, **kw)[0] == 0                      # 本格字不在集合
    assert _run({1: {"char": "口", "provenance": "human"}}, lib, {1: ""}, **kw)[0] == 0   # 人裁不动
