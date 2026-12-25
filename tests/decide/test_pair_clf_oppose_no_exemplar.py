"""全唐文误字成因两道新闸（CV4 2026-12-25，CV0 令做成开关）：3b 终判档反对放行字 `pair_clf_oppose`、
放行字本书无刻例而库首位另是一字 `no_exemplar`。只放→审、不改字、不动人裁；开关缺省关。"""
from types import SimpleNamespace as NS

from open_guji_cv.steps.admit_risks import no_exemplar_pass, pair_clf_oppose_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _rec(**kw):
    d = dict(id="c1", admit=True, channel="witness3", provenance="match", char="官", doubts=[], evidence={})
    d.update(kw)
    return NS(**d)


def _gm(cands, pair=None):
    c = {"id": "c1", "candidates": cands}
    if pair is not None:
        c["stage"] = {"pair": pair}
    return {"columns": [{"chars": [c]}]}


def _res(rec):
    return NS(columns=[NS(chars=[rec])])


PAIR = [{"pair": "官宫", "tier": 3, "lean": "宫", "p": 0.88}]


def test_switches_default_off():
    p = SeedAdmitParams()
    assert p.pair_clf_oppose is False and p.no_exemplar is False


def test_pair_oppose_demotes_any_channel():
    for ch in ("witness3", "rare_ref", "group_flow", "match_solo", "context"):
        r = _rec(channel=ch)
        assert pair_clf_oppose_pass(_res(r), _gm([["宫", 0.99], ["官", 0.98]], PAIR)) == 1
        assert (r.admit, r.channel, r.char) == (False, None, "官") and "pair_clf_oppose" in r.doubts
        assert r.evidence["pair_clf_oppose"]["lean"] == "宫" and r.evidence["demoted_from"]["channel"] == ch


def test_pair_oppose_keeps():
    cands = [["宫", 0.99]]
    cases = [
        (_rec(), [{**PAIR[0], "tier": 2}]),                 # 不是终判档
        (_rec(), [{**PAIR[0], "tier": "context"}]),        # tier 是字符串
        (_rec(), [{**PAIR[0], "lean": "官"}]),              # 倾向的就是放行字
        (_rec(), [{**PAIR[0], "pair": "宫宮"}]),            # 对里没有放行字
        (_rec(channel="human"), PAIR),
        (_rec(provenance="human"), PAIR),
        (_rec(channel="pair_clf"), PAIR),                   # 分类器自己的放行
        (_rec(channel="vis_ruling"), PAIR),
        (_rec(provenance="seed"), PAIR),
        (_rec(doubts=["excluded"]), PAIR),
        (_rec(admit=False), PAIR),
    ]
    for rec, pair in cases:
        before = (rec.admit, rec.channel, list(rec.doubts))
        assert pair_clf_oppose_pass(_res(rec), _gm(cands, pair)) == 0
        assert (rec.admit, rec.channel, list(rec.doubts)) == before


def test_pair_oppose_no_stage_is_noop():
    r = _rec()
    assert pair_clf_oppose_pass(_res(r), _gm([["宫", 0.99]])) == 0 and r.admit
    assert pair_clf_oppose_pass(_res(r), None) == 0 and r.admit


def test_no_exemplar_demotes():
    r = _rec(char="葈", channel="rare_ref")
    assert no_exemplar_pass(_res(r), _gm([["𦯧", 0.942], ["藁", 0.91]]), {"𦯧": 3, "葈": 0, "藁": 5}) == 1
    assert (r.admit, r.channel, r.char) == (False, None, "葈") and "no_exemplar" in r.doubts
    assert r.evidence["no_exemplar"] == {"lib": "𦯧", "cov": 0.942}


def test_no_exemplar_keeps():
    counts = {"𦯧": 3, "御": 0, "銜": 9, "葈": 0}
    cands = [["𦯧", 0.942], ["藁", 0.91]]
    cases = [
        (_rec(char="葈"), _gm([["葈", 0.97], ["𦯧", 0.95]]), counts),    # 放行字就是库首位
        (_rec(char="葈"), _gm([["𦯧", 0.95], ["葈", 0.90]]), counts),    # 放行字在候选里
        (_rec(char="葈"), _gm([["𦯧", 0.85]]), counts),                  # 库首位把握不够
        (_rec(char="葈"), _gm(cands), {**counts, "葈": 2}),              # 本书有刻例
        (_rec(char="葈"), _gm(cands), {}),                               # 字形库读不到：不拦
        (_rec(char="葈"), _gm(cands), None),
        (_rec(char="葈"), _gm([]), counts),                              # 没有候选
        (_rec(char="葈", channel="human"), _gm(cands), counts),
        (_rec(char="葈", channel="vis_ruling"), _gm(cands), counts),
        (_rec(char="葈", provenance="seed"), _gm(cands), counts),
        (_rec(char="葈", doubts=["excluded"]), _gm(cands), counts),
    ]
    for rec, gm, cnt in cases:
        assert no_exemplar_pass(_res(rec), gm, cnt) == 0 and rec.admit and rec.char == "葈"


def test_no_exemplar_absent_branch():
    # 候选缺席支：不看刻例数；只在 absent_cov>0 时生效
    r = _rec(char="御", channel="witness3")
    gm = _gm([["銜", 0.9618], ["街", 0.9519]])
    assert no_exemplar_pass(_res(r), gm, {"御": 40, "銜": 9}) == 0 and r.admit      # 有刻例、只开刻例支：不拦
    assert no_exemplar_pass(_res(r), gm, None, absent_cov=0.97) == 0 and r.admit    # 首位把握不够
    assert no_exemplar_pass(_res(r), gm, None, absent_cov=0.94) == 1 and not r.admit
    r2 = _rec(char="官")
    assert no_exemplar_pass(_res(r2), _gm([["官", 0.99]]), None, absent_cov=0.94) == 0   # 放行字就是首位
    r3 = _rec(char="御")
    assert no_exemplar_pass(_res(r3), _gm([["銜", 0.99], ["御", 0.9]]), None, absent_cov=0.94) == 0   # 在候选里
