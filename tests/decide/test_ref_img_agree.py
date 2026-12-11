"""ref_img_agree（书级，缺省关）：关时不进参数 dump；开时带阈值；判据复用 rare_sparse_decide（max_n=0 即不限刻例）。"""
from open_guji_cv.steps.seed_admit_lanes import rare_sparse_decide
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def test_param_dump_off_and_on():
    off = SeedAdmitParams(db_path="x").model_dump()
    assert "ref_img_agree" not in off and "ref_img_agree_lead" not in off
    on = SeedAdmitParams(db_path="x", ref_img_agree=True).model_dump()
    assert on["ref_img_agree"] is True and on["ref_img_agree_lead"] == 0.02 and on["ref_img_agree_lib_cov"] == 0.97


def _decide(cands, ref="蚯", lead=0.03):
    # n_lib=0、max_n=0：刻例数不设限；variant=False：不把参校字的异体当同字
    return rare_sparse_decide(ref=ref, cands=cands, n_lib=0, doubts=[], guard=None, verdict="unsure", lib_char=None,
                              lib_top="蜥", max_n=0, lead_min=lead, variant=False, are_variants=lambda a, b: False)


def test_ref_first_with_lead_admits():
    assert _decide([("蚯", 0.986, "f"), ("蜥", 0.935, "f")]) == ("蚯", 0.051)


def test_ref_not_first_or_thin_lead_abstains():
    assert _decide([("蜥", 0.99, "f"), ("蚯", 0.9, "f")]) is None
    assert _decide([("蚯", 0.95, "f"), ("蜥", 0.94, "f")]) is None


def test_near_form_needs_flag_and_group_guard():
    c = [("逝", 0.98, "f"), ("䢟", 0.94, "f")]
    kw = dict(ref="逝", cands=c, n_lib=0, guard=None, verdict="unsure", lib_char=None, lib_top="近", max_n=0, lead_min=0.03,
              variant=False, are_variants=lambda a, b: False)
    assert rare_sparse_decide(doubts=["near_form"], **kw) is None                      # 缺省仍拦形近
    assert rare_sparse_decide(doubts=["near_form"], allow_near_form=True, **kw) == ("逝", 0.04)
    assert rare_sparse_decide(doubts=["near_form"], allow_near_form=True, group_chars=frozenset("逝"), **kw) is None
