from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_lanes import _one_form_pass


def _rec(ch, channel="match"):
    return NS(id="c", admit=True, char=ch, channel=channel, provenance="", doubts=[], evidence={})


def _run(rec, counts, pairs="梁鿄", canon=None, **kw):
    p = NS(one_form_hold_pairs=pairs, ref_carved_pairs=kw.get("carved", ""), follow_ref=kw.get("follow", ""))
    return _one_form_pass(p, [NS(chars=[rec])], counts, canon)


def test_partner_without_exemplar_is_held():
    r = _rec("梁")
    assert _run(r, {"梁": 5}) == 1
    assert not r.admit and r.doubts == ["variant_tie"]
    assert r.evidence["variant_tie"]["rival"] == "鿄"


def test_works_both_directions():
    r = _rec("鿄")
    assert _run(r, {"鿄": 3}) == 1 and not r.admit


def test_both_forms_have_exemplars_kept():
    r = _rec("梁")
    assert _run(r, {"梁": 5, "鿄": 1}) == 0 and r.admit


def test_group_flow_codepoint_and_no_counts_kept():
    for kw in ({"counts": {"梁": 5}, "rec": _rec("梁", "group_flow")},
               {"counts": {}, "rec": _rec("梁")},
               {"counts": {"梁": 5}, "rec": _rec("梁"), "canon": lambda c: "梁"}):
        r = kw["rec"]
        assert _run(r, kw["counts"], canon=kw.get("canon")) == 0 and r.admit
