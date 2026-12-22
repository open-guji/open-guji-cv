"""护栏四书配置参数：缺省不进指纹，开了才进；set_body_line_keep 每页重置。"""
from open_guji_cv.clustering import normalize as N
from open_guji_cv.core.engine import params_hash
from open_guji_cv.steps.glyph_match import GlyphMatchParams


def test_edge_body_keep_default_not_in_fingerprint():
    base = GlyphMatchParams(db_fingerprint="x")
    assert "edge_body_keep" not in base.model_dump(mode="json", context={"hash": True})
    assert "edge_body_keep" not in base.model_dump()
    on = GlyphMatchParams(db_fingerprint="x", edge_body_keep=[0.7, 1.2, 2.0])
    assert params_hash(on) != params_hash(base)
    assert on.model_dump()["edge_body_keep"] == [0.7, 1.2, 2.0]
    assert params_hash(GlyphMatchParams(db_fingerprint="x", edge_body_keep=None)) == params_hash(base)


def test_set_body_line_keep_resets_between_books():
    try:
        N.set_body_line_keep([0.7, 1.2, 2.0])
        assert N.BODY_LINE_KEEP == (0.7, 1.2, 2.0)
        N.set_body_line_keep(None)
        assert N.BODY_LINE_KEEP == N._ENV_BODY_LINE_KEEP
    finally:
        N.set_body_line_keep(None)
