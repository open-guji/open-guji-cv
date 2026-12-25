"""字形分不开、含义不同的字对（日曰、干千）不凭库匹配／整理本放行 `meaning_ctx_only`（CV4 2026-12-25，CV0 令）：
只留文意（context）、字组流程（group_flow）、人裁；只放→审、不改字；开关缺省关；字对由 config/dicts/meaning_only_pairs.tsv 驱动。"""
from types import SimpleNamespace as NS

from open_guji_cv.steps.admit_risks import MEANING_ONLY_KEEP, meaning_ctx_only_pass, meaning_only_pairs
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(**kw):
    d = dict(id="c1", admit=True, channel="match_ref", provenance="match", char="干", doubts=[],
             evidence={"ledger": {"ref": ["干", "equal"], "lib": ["干", 0.99]}})
    d.update(kw)
    return NS(**d)


def _gm(cands):
    return {"columns": [{"chars": [{"id": "c1", "candidates": cands}]}]}


def _res(rec):
    return NS(columns=[NS(chars=[rec])])


def test_default_off_and_table():
    assert SeedAdmitParams().meaning_ctx_only is False
    assert frozenset("日曰") in meaning_only_pairs() and frozenset("干千") in meaning_only_pairs()


def test_library_channels_demoted():
    for ch in ("match_ref", "match_replace", "ref_lib", "rare_ref", "witness3", "coord_fallback", "match_solo", "iron", "ref_ctx"):
        r = _rec(channel=ch)
        assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["千", 0.98]])) == 1
        assert (r.admit, r.channel, r.char) == (False, None, "干")
        assert "pure_meaning_pair" in r.doubts and r.evidence["meaning_only"] == {"pair": "千干", "channel": ch}
        assert r.evidence["demoted_from"]["channel"] == ch


def test_keep_channels_and_humans():
    for ch in sorted(MEANING_ONLY_KEEP):
        r = _rec(channel=ch)
        assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["千", 0.98]])) == 0 and r.admit
    for r in (_rec(provenance="human"), _rec(provenance="seed"), _rec(doubts=["excluded"]), _rec(admit=False)):
        before = (r.admit, r.channel)
        assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["千", 0.98]])) == 0 and (r.admit, r.channel) == before


def test_only_when_pair_involved():
    # 对手字不在整理本、也不在 3a 前三 → 不牵涉
    r = _rec(evidence={"ledger": {"ref": ["干", "equal"]}})
    assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["于", 0.9], ["平", 0.8], ["千", 0.5]])) == 0
    # 对手字在前三
    r = _rec(evidence={})
    assert meaning_ctx_only_pass(_res(r), _gm([["干", 0.99], ["于", 0.9], ["千", 0.8]])) == 1
    # 对手字是整理本字（库候选里没有）
    r = _rec(char="日", evidence={"ledger": {"ref": ["曰", "replace"]}})
    assert meaning_ctx_only_pass(_res(r), _gm([["日", 0.99]])) == 1
    # 放行字不在任何对里
    r = _rec(char="大")
    assert meaning_ctx_only_pass(_res(r), _gm([["大", 0.99], ["太", 0.98]])) == 0
    # 自定对表
    r = _rec(char="己", evidence={})
    assert meaning_ctx_only_pass(_res(r), _gm([["己", 0.99], ["已", 0.98]]), pairs=[frozenset("己已")]) == 1
    assert meaning_ctx_only_pass(_res(_rec(char="己", evidence={})), _gm([["己", 0.99], ["已", 0.98]]), pairs=[]) == 0
