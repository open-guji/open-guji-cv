"""3b＋整理本同指一形、放行字相反的格退待审（归类表 B14）。"""
from types import SimpleNamespace as NS

from open_guji_cv.steps.admit_risks import pair_opposite_pass


def _rec(**kw):
    d = dict(id="c1", admit=True, channel="match_replace", provenance="match", char="祗", doubts=[], evidence={})
    d.update(kw)
    return NS(**d)


def _run(rec, *, tier=3, lean="祇"):
    res = NS(columns=[NS(chars=[rec])])
    align = {"chars": [{"id": "c1", "align_char": "祇"}]}
    gm = {"columns": [{"chars": [{"id": "c1", "candidates": [["祗", 0.99], ["祇", 0.98]],
                                  "stage": {"pair": [{"pair": "祇祗", "tier": tier, "lean": lean, "p": 0.99}]}}]}]}
    return pair_opposite_pass(res, align, gm)


def test_demote():
    r = _rec()
    assert _run(r) == 1
    assert (r.admit, r.channel, r.char) == (False, None, "祗") and "pair_clf_opposite" in r.doubts


def test_keep():
    for rec, kw in ((_rec(), {"tier": 2}), (_rec(), {"tier": "context"}), (_rec(), {"lean": "祗"}),
                    (_rec(channel="human"), {}), (_rec(channel="iron"), {}), (_rec(char="祇"), {})):
        assert _run(rec, **kw) == 0 and rec.admit
