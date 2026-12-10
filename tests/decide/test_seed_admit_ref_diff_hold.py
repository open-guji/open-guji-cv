# -*- coding: utf-8 -*-
"""`ref_diff_hold_channels`（CV4 2026-12-10，QTW 机器≠参校金标回测）：机器首选≠整理地字且非同组时，列名通道降审。直接测遍函数。"""
from __future__ import annotations

from types import SimpleNamespace

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit import SeedAdmitParams
from open_guji_cv.steps.seed_admit_lanes import _ref_diff_hold_pass

CID = "t:1:1:1"
VMAP = SimpleNamespace(semantic=lambda c: {"宮": "宫"}.get(c, c))


def _out(char, channel="witness3", prov="align"):
    return [ColumnAdmit(col=1, chars=[AdmitRec(id=CID, slot=1, admit=True, channel=channel, char=char, provenance=prov)])]


def _run(out, *, top, ref, op="replace", chans=("witness3",), coord=None):
    p = SeedAdmitParams(ref_diff_hold_channels=chans)
    mm = {CID: SimpleNamespace(candidates=[(top, 0.97)], char=top)}
    am = {CID: (ref, op)} if ref is not None else {}
    return _ref_diff_hold_pass(p, out, mm, am, coord or {}, VMAP)


def test_default_empty_does_nothing():
    out = _out("地")
    assert _run(out, top="天", ref="地", chans=()) == 0 and out[0].chars[0].admit


def test_blind_pick_demoted_with_reason_codes():
    out = _out("地")
    assert _run(out, top="天", ref="地") == 1
    r = out[0].chars[0]
    assert not r.admit and r.channel is None
    assert {"ref_diff_hold", "replace_align"} <= set(r.doubts)
    assert r.evidence["ref_diff_hold"] == {"channel": "witness3", "char": "地", "machine": "天", "ref": "地"}
    assert r.evidence["demoted_from"]["by"] == "ref_diff_hold"


def test_exempt_cases():
    assert _run(_out("地"), top="地", ref="地") == 0                          # 机器＝参校
    assert _run(_out("宮"), top="宫", ref="宮") == 0                          # 同义异体
    assert _run(_out("日"), top="曰", ref="日") == 0                          # 纯文意组
    assert _run(_out("地"), top="天", ref="地", chans=("coord_fallback",)) == 0   # 通道不在名单
    assert _run(_out("地"), top="天", ref="地", op="equal") == 0              # 非 replace 段
    assert _run(_out("地", prov="human", channel="human"), top="天", ref="地", chans=("human",)) == 0   # 人裁不动


def test_coord_ref_used_when_no_text_ref():
    out = _out("地", channel="coord_fallback")
    assert _run(out, top="天", ref=None, chans=("coord_fallback",), coord={CID: "地"}) == 1
