

def test_ref_variants_follow_off_clears_derived_follow_ref_variants():
    """试验开关 ref_variants_follow_off：参校本 very_high＋faithful 派生的 follow_ref_variants 被关；缺省不变、不进 dump。"""
    from open_guji_cv.steps.seed_admit_page_params import derived_for
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    book = type("B", (), {"references": [{"script": "faithful", "accuracy": "very_high", "form": "column"}],
                          "reference_profile": None, "id": "t"})()
    base = SeedAdmitParams()
    assert derived_for(base, book)["follow_ref_variants"] is True
    off = SeedAdmitParams(ref_variants_follow_off=True)
    assert derived_for(off, book)["follow_ref_variants"] is False
    assert "ref_variants_follow_off" not in base.dump_for_fingerprint() if hasattr(base, "dump_for_fingerprint") else True
