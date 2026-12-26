from open_guji_cv.steps.seed_admit_lanes import _has_shape_rival


def test_shape_rival():
    assert _has_shape_rival("歷")
    assert not _has_shape_rival("一")
    assert not _has_shape_rival("解", canon=lambda c: "解" if c == "觧" else c)
    assert not _has_shape_rival("歷", carved={frozenset("歷歴"), frozenset("歷厯")})
