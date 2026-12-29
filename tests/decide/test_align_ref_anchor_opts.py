"""AlignRefParams 新锚定参数（通配符、异体归一、放宽合簇半径、退级 n-gram）单测。"""
from open_guji_cv.steps.align_ref import (AlignRefParams, _anchor_runtime,
                                          _corpus_text_with_wildcard)


def test_anchor_opts_default_hidden_in_dump(tmp_path):
    f = tmp_path / "c.txt"
    f.write_text("天地玄黃宇宙洪荒", encoding="utf-8")
    d = AlignRefParams(corpus=str(f)).model_dump()
    for k in ("anchor_pool_radius", "anchor_wildcard", "anchor_fold_variants",
              "anchor_fallback_gram", "anchor_min_vote_frac", "anchor_min_dominance"):
        assert k not in d
    d2 = AlignRefParams(
        corpus=str(f),
        anchor_pool_radius=24,
        anchor_wildcard="〓",
        anchor_fold_variants=True,
        anchor_fallback_gram=6,
    ).model_dump()
    assert d2["anchor_pool_radius"] == 24
    assert d2["anchor_wildcard"] == "〓"
    assert d2["anchor_fold_variants"] is True
    assert d2["anchor_fallback_gram"] == 6


def test_corpus_text_with_wildcard_keeps_placeholder_only(tmp_path):
    f = tmp_path / "c.txt"
    f.write_text("天地，玄黃！〓宇宙□洪荒\n", encoding="utf-8")
    assert _corpus_text_with_wildcard(str(f), "〓") == "天地玄黃〓宇宙洪荒"


def test_anchor_runtime_builds_fallback_index(tmp_path):
    f = tmp_path / "c.txt"
    f.write_text("天地玄黃宇宙洪荒日月〓昃辰宿列張寒來暑往", encoding="utf-8")
    p = AlignRefParams(
        corpus=str(f),
        anchor_pool_radius=24,
        anchor_wildcard="〓",
        anchor_fold_variants=True,
        anchor_fallback_gram=6,
    )
    text, idx, kw = _anchor_runtime(p)
    assert "〓" in text
    assert kw["pool_radius"] == 24
    assert kw["wildcard"] == "〓"
    assert kw["fallback_grams"] == (6,)
    assert 6 in kw["fallback_indexes"]
    assert kw["variant_map"]
