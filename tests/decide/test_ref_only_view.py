"""ref_only_hold：库命中只靠 ref_only 刻例的字不当放行依据（CV4 2026-12-23）。
不变式：只能把格从放变审，不改字、不新放行、不动冲突与候选。"""
import itertools
import random

from helpers import page_match
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit_lanes import _REF_ONLY_FREE_CHANNELS, _ref_only_hold_pass
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams

BOOK, PAGE = "tbook", 1


def _mm(recs):
    m = page_match(PAGE, BOOK, recs=recs)
    return {r.id: r for r in m.columns[0].chars}


def _adm(slot, char, channel, admit=True, prov="auto"):
    return AdmitRec(id=f"{BOOK}:{PAGE}:1:{slot}", slot=slot, char=char, admit=admit, channel=channel if admit else None,
                    provenance=prov if admit else "", doubts=[], evidence={})


def _run(adm, recs, **kw):
    p = SeedAdmitParams(**kw)
    out = [ColumnAdmit(col=1, chars=adm)]
    n = _ref_only_hold_pass(p, out, _mm(recs))
    return n, out[0].chars


def _rec(slot, top, cands, ro, verdict="same"):
    return dict(slot=slot, verdict=verdict, char=top if verdict == "same" else None, matched_id="g" if verdict == "same" else None,
                cov=cands[0][1], candidates=cands, cand_ref_only=ro)


def test_case1_top_is_ref_only_and_equals_ref():          # 甲＝整理本
    n, ch = _run([_adm(1, "為", "match_ref")], [_rec(1, "為", [("為", .95), ("爲", .94)], ["為"])])
    assert n == 1 and not ch[0].admit and "ref_simplified" in ch[0].doubts
    assert ch[0].evidence["ref_simplified"]["via"] == "ref_only"


def test_case2_ref_only_top_replaces_ref_via_match_replace():   # 甲≠整理本乙，match_replace 用甲换乙
    n, ch = _run([_adm(1, "甲", "match_replace")], [_rec(1, "甲", [("甲", .95), ("乙", .94)], ["甲"])])
    assert n == 1 and not ch[0].admit


def test_case3_ref_only_top_replaces_ref_via_witness3():
    n, ch = _run([_adm(1, "甲", "witness3")], [_rec(1, None, [("甲", .95), ("乙", .94)], ["甲"], verdict="unsure")])
    assert n == 1 and not ch[0].admit


def test_case4_no_ref_lib_solo_release_of_ref_only_char():     # 本格没有整理本字，库单独放行 ref_only 字
    n, ch = _run([_adm(1, "甲", "match_solo")], [_rec(1, "甲", [("甲", .95)], ["甲"])])
    assert n == 1 and not ch[0].admit


def test_unaffected_cases():
    # 放行字不是 ref_only 字（独立证据的另一字）、人裁、免疫通道、没有 cand_ref_only、关开关：都不动
    recs = [_rec(1, "乙", [("乙", .95), ("甲", .94)], ["甲"]), _rec(2, "甲", [("甲", .9)], ["甲"]), _rec(3, "甲", [("甲", .9)], ["甲"]),
            dict(slot=4, verdict="same", char="甲", matched_id="g", cov=.9, candidates=[("甲", .9)]), _rec(5, "甲", [("甲", .9)], ["甲"])]
    adm = [_adm(1, "乙", "match_ref"), _adm(2, "甲", "human", prov="human"), _adm(3, "甲", "iron"), _adm(4, "甲", "match_ref"), _adm(5, "甲", "match_ref")]
    n, ch = _run(adm, recs)
    assert n == 1 and [c.admit for c in ch] == [True, True, True, True, False]     # 只有 5（match_ref 放 ref_only 字）退审
    n, ch = _run([_adm(5, "甲", "match_ref")], [_rec(5, "甲", [("甲", .9)], ["甲"])], ref_only_hold=False)
    assert n == 0 and ch[0].admit


def test_property_never_new_admit_never_char_change():
    rnd = random.Random(7)
    chans = ["match_ref", "match_replace", "witness3", "rare_ref", "ref_lib", "match_solo", "context", "iron", "group_flow"]
    for _ in range(300):
        recs, adm = [], []
        for slot in range(1, 8):
            a, b = rnd.sample("甲乙丙丁", 2)
            cands = [(a, .95), (b, .94)]
            ro = rnd.choice([[], [a], [b], [a, b]])
            top = rnd.choice([a, None])
            recs.append(_rec(slot, top, cands, ro, verdict="same" if top else "unsure"))
            admit = rnd.random() < .7
            adm.append(_adm(slot, rnd.choice([a, b]), rnd.choice(chans), admit=admit))
        before = [(c.admit, c.char) for c in adm]
        cands_before = [list(m.candidates) for m in _mm(recs).values()]
        n, ch = _run(adm, recs)
        after = [(c.admit, c.char) for c in ch]
        assert all(not (a and not b) for (a, _), (b, _) in zip(after, before))              # 审→放：0
        assert all(c0 == c1 for (a, c0), (b, c1) in zip(after, before) if a)               # 放行字不变
        assert before.__len__() == after.__len__() and sum(b[0] for b in before) - sum(a[0] for a in after) == n
        assert [list(m.candidates) for m in _mm(recs).values()] == cands_before            # 候选不动
        assert _REF_ONLY_FREE_CHANNELS
