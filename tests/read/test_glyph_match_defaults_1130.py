"""2026-11-30 3a 缺省改动（CV3 重测，Sheldon 11-30「开关改缺省照常发 PATCH」）：kNN 每字限额＋共识升档转成三书书级值、
near_shape 缺省开。守两件事：新缺省值；显式写旧缺省值的册参数指纹与改缺省前逐位相同（关着逐字节不变）。"""
from open_guji_cv.core.engine import params_hash
from open_guji_cv.steps.glyph_match import GlyphMatchParams

OLD = dict(knn_k=10, knn_per_char=0, knn_per_char_top=0, consensus_cov=0.99, consensus_margin=0.03,
           consensus_min_confirmed=3, near_shape=None)
NEW = dict(knn_k=15, knn_per_char=3, knn_per_char_top=10, consensus_cov=0.95, consensus_margin=0.05,
           consensus_min_confirmed=1, near_shape=True)


def _p(**kw):
    return GlyphMatchParams(db_path="x.db", db_fingerprint="fp", borrow_fingerprint="", **kw)


def test_new_defaults():
    p = _p()
    assert {k: getattr(p, k) for k in NEW} == NEW


def test_explicit_old_defaults_hash_like_before():
    """改缺省前的缺省参数 dump（knn_per_char／near_shape 不进 dump，knn_k 等照常进）：显式写旧值的册与它逐位相同。"""
    d = _p(**OLD).model_dump(mode="json", context={"hash": True})
    assert "near_shape" not in d and "knn_per_char" not in d and "knn_per_char_top" not in d
    assert (d["knn_k"], d["consensus_cov"], d["consensus_margin"], d["consensus_min_confirmed"]) == (10, 0.99, 0.03, 3)
    assert params_hash(_p(**OLD)) == params_hash(_p(**{**OLD, "near_shape": False}))


def test_three_books_values_hash_only_near_shape_moves():
    """殿本／史記／全唐文写死的值：kNN／共识这几键与改缺省前同，只多 near_shape（缺省开，产物判过期）。"""
    books = {k: v for k, v in NEW.items() if k != "near_shape"}
    a = _p(**books, near_shape=False).model_dump(mode="json", context={"hash": True})
    b = _p(**books).model_dump(mode="json", context={"hash": True})
    assert {k: v for k, v in b.items() if k != "near_shape"} == a and b["near_shape"] is True


def test_roundtrip_keeps_explicit_off():
    p = _p(**OLD)
    q = type(p)(**p.model_dump())
    assert {k: getattr(q, k) for k in OLD} == OLD


def test_shape_pair_rerank_retired():
    """2026-11-30 删：写 false 照读、写 true 报错；dump 补回固定 false，参数指纹与删前同。"""
    import pytest
    assert _p(shape_pair_rerank=False).model_dump(context={"hash": True})["shape_pair_rerank"] is False
    assert params_hash(_p(shape_pair_rerank=False)) == params_hash(_p())
    with pytest.raises(ValueError):
        _p(shape_pair_rerank=True)
    q = _p()
    assert type(q)(**q.model_dump()).model_dump() == q.model_dump()
