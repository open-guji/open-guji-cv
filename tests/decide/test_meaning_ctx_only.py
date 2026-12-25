"""字形分不开、含义不同的字对（日曰、干千）不凭库匹配／整理本放行 `meaning_ctx_only`（CV4 2026-12-25，CV0 令）：
只留文意（context）、字组流程（group_flow）、人裁；且只退证据站不稳的格（无整理本字／对位非 equal／库反对／库近平分）；
只放→审、不改字；开关缺省关；字对由 config/dicts/meaning_only_pairs.tsv 驱动。"""
from types import SimpleNamespace as NS

from open_guji_cv.steps.admit_risks import MEANING_ONLY_GAP, MEANING_ONLY_KEEP, meaning_ctx_only_pass, meaning_only_pairs
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(**kw):
    d = dict(id="c1", admit=True, channel="match_ref", provenance="match", char="干", doubts=[], evidence={})
    d.update(kw)
    return NS(**d)


def _gm(cands):
    return {"columns": [{"chars": [{"id": "c1", "candidates": cands}]}]}


def _al(char="干", op="equal"):
    return {"chars": [{"id": "c1", "align_char": char, "align_op": op}]} if char else {"chars": []}


def _res(rec):
    return NS(columns=[NS(chars=[rec])])


TIE = [["干", 0.9984], ["千", 0.9911], ["于", 0.96]]       # 脉经 1:24:11:13：差 .0073
CLEAR = [["干", 0.999], ["千", 0.95], ["于", 0.9]]


def test_default_off_and_table():
    p = SeedAdmitParams()
    assert p.meaning_ctx_only is False and p.meaning_ctx_only_gap == MEANING_ONLY_GAP == 0.008
    assert frozenset("日曰") in meaning_only_pairs() and frozenset("干千") in meaning_only_pairs()


def test_mai_jing_cases_are_held():
    for cands in (TIE, [["干", 0.9985], ["千", 0.9963], ["手", 0.868]]):       # 1:24:11:13、1:22:3:18a：三方同错
        r = _rec()
        assert meaning_ctx_only_pass(_res(r), _gm(cands), _al()) == 1
        assert (r.admit, r.channel, r.char) == (False, None, "干") and "pure_meaning_pair" in r.doubts
        assert r.evidence["meaning_only"]["why"] == "lib_tie" and r.evidence["demoted_from"]["channel"] == "match_ref"


def test_stable_clear_cells_pass():
    for ch in ("match_ref", "ref_lib", "witness3", "rare_ref"):
        r = _rec(channel=ch)
        assert meaning_ctx_only_pass(_res(r), _gm(CLEAR), _al()) == 0 and r.admit
    # 对手字不在库前三、整理本也是本字：不牵涉
    r = _rec()
    assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["于", 0.9], ["平", 0.8], ["千", 0.5]]), _al()) == 0


def test_unstable_evidence_demotes():
    cases = {
        "no_ref": (_gm(CLEAR), _al(None)),                                   # 只靠库
        "ref_unstable": (_gm(CLEAR), _al("干", "replace")),                  # 对位非 equal
        "lib_opposes": (_gm([["千", 0.999], ["干", 0.95]]), _al("干")),      # 库首位是对手字
    }
    for why, (gm, al) in cases.items():
        r = _rec(channel="witness3")
        assert meaning_ctx_only_pass(_res(r), gm, al) == 1, why
        assert r.evidence["meaning_only"] == {"pair": "千干", "channel": "witness3", "why": why}
    # 近平分界：<gap 退，≥gap 不退，gap=1 全退
    r = _rec(); assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["千", 0.9805]]), _al()) == 0
    r = _rec(); assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["千", 0.9805]]), _al(), gap=1.0) == 1


def test_keep_channels_and_humans():
    for ch in sorted(MEANING_ONLY_KEEP):
        r = _rec(channel=ch)
        assert meaning_ctx_only_pass(_res(r), _gm(TIE), _al()) == 0 and r.admit
    for r in (_rec(provenance="human"), _rec(provenance="seed"), _rec(doubts=["excluded"]), _rec(admit=False)):
        before = (r.admit, r.channel)
        assert meaning_ctx_only_pass(_res(r), _gm(TIE), _al()) == 0 and (r.admit, r.channel) == before


def test_custom_pairs_and_ledger_ref():
    r = _rec(char="己")
    assert meaning_ctx_only_pass(_res(r), _gm([["己", 0.99], ["已", 0.989]]), _al("己"), pairs=[frozenset("己已")]) == 1
    assert meaning_ctx_only_pass(_res(_rec(char="己")), _gm([["己", 0.99], ["已", 0.989]]), _al("己"), pairs=[]) == 0
    # 没有对位产物、证据账里有整理本字时按账里的
    r = _rec(char="日", evidence={"ledger": {"ref": ["曰", "replace"]}})
    assert meaning_ctx_only_pass(_res(r), _gm([["日", 0.99]]), None) == 1 and r.evidence["meaning_only"]["why"] == "ref_unstable"
