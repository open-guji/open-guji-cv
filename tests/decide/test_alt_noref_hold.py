"""备选列无对位字闸 `alt_noref_pass`（CV4 2026-12-22）：备选列里不看整理本的通道放的、备选对位没有字的格退回待审。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import alt_noref_pass


def _rec(i, ch="土", admit=True, channel="iron", prov="lib", ev=None):
    return NS(id=f"b:1:5:{i}", char=ch, admit=admit, channel=channel, provenance=prov, evidence=dict(ev or {}), doubts=[])


def _ref(have_chars=(), have_coord=(), kind="text"):
    return NS(ref_kind=kind, chars=[NS(id=f"b:1:5:{i}", align_char="x") for i in have_chars],
              coord=[NS(id=f"b:1:5:{i}", ref_char="y") for i in have_coord])


def _res(recs, col=5, alt_cols=(5,)):
    return NS(columns=[NS(col=col, chars=recs)], alt_cols=list(alt_cols))


CTX = NS(log=lambda m: None)


def test_demotes_noref_channels_in_alt_col():
    a, b, c, d = _rec("1a"), _rec("2", channel="match_solo"), _rec("3", channel="context"), _rec("4", channel="group_flow")
    res = _res([a, b, c, d])
    assert alt_noref_pass(CTX, 1, res, _ref(have_chars=["9"])) == 4
    for r in (a, b, c, d):
        assert not r.admit and r.channel is None and "seg_defect" in r.doubts
        assert r.evidence["seg_kind"] == "alt_noref" and r.evidence["demoted_from"]["by"] == "alt_noref"
    assert a.evidence["alt_noref"] == "iron"


def test_keeps_cells_with_ref_char_text_or_coord():
    a, b = _rec("1"), _rec("2")
    assert alt_noref_pass(CTX, 1, _res([a, b]), _ref(have_chars=["1"], have_coord=["2"])) == 0
    assert a.admit and b.admit


def test_keeps_ref_channels_human_and_excluded():
    ref = _rec("1", channel="match_ref")
    hum = _rec("2", channel="iron", prov="human", ev={"pin_level": "human"})
    hum2 = _rec("3", channel="human", ev={"pin_level": "human"})
    exc = _rec("4", ev={"excluded": 1})
    assert alt_noref_pass(CTX, 1, _res([ref, hum, hum2, exc]), _ref(have_chars=["9"])) == 0
    assert all(r.admit for r in (ref, hum, hum2, exc))


def test_only_alt_cols_and_not_pending():
    a = _rec("1")
    p = _rec("2", admit=False, channel=None)
    assert alt_noref_pass(CTX, 1, _res([a], col=5, alt_cols=(6,)), _ref(have_chars=["9"])) == 0 and a.admit
    assert alt_noref_pass(CTX, 1, _res([p]), _ref(have_chars=["9"])) == 0


def test_no_reference_page_not_judged():
    a = _rec("1")
    assert alt_noref_pass(CTX, 1, _res([a]), _ref(kind="none")) == 0
    assert alt_noref_pass(CTX, 1, _res([a]), _ref()) == 0          # 备选对位一个字都没有：整页没参照
    assert alt_noref_pass(CTX, 1, _res([a]), None) == 0 and a.admit


def test_new_shape_alt_cols_map():
    a = _rec("1")
    res = _res([a])
    res.alt_cols = {5: "a2"}
    assert alt_noref_pass(CTX, 1, res, _ref(have_chars=["9"])) == 1
