"""witness3_lib_guard：见证字与库首位不是同一个字（语义不同、不同在同义组）→ 送审。"""
from open_guji_cv.steps.seed_admit_lanes import _lib_other_word
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
from open_guji_cv.clustering.variants import VariantMap


def _sem():
    return VariantMap.load(None).semantic


def test_other_word_pairs_flagged():
    sem = _sem()
    for ref, lib in [("笭", "答"), ("兔", "鬼"), ("矒", "髧"), ("梁", "粱")]:
        assert _lib_other_word(lib, ref, sem), (ref, lib)


def test_true_variants_pass():
    sem = _sem()
    for ref, lib in [("歲", "歳"), ("望", "朢"), ("澗", "㵎"), ("幷", "并")]:
        assert not _lib_other_word(lib, ref, sem), (ref, lib)


def test_param_default_off_and_hash_neutral():
    p = SeedAdmitParams()
    assert p.witness3_lib_guard is False
    assert "witness3_lib_guard" not in p.model_dump(context={"hash": True})


def test_flow_group_pairs_exempt():
    sem = _sem()
    for ref, lib in [("曰", "日"), ("本", "木"), ("日", "目"), ("諭", "論"), ("過", "遇"), ("括", "栝"), ("失", "夫")]:
        assert not _lib_other_word(lib, ref, sem), (ref, lib)
