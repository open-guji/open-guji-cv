"""period_prior_tol_kinds（2026-12-17，CV0 定 period_prior 118 扉页方案）：按页型决定要不要回落书级先验。"""
from open_guji_cv.core.page_kinds import period_tol_applies
from open_guji_cv.gates.column_gate import ColumnGateParams
from open_guji_cv.steps.column_geometry import ColumnGeometryParams


def test_none_means_all_pages():
    for pt in ("body", "cover", "table", None):
        assert period_tol_applies(None, pt, [], 3)


def test_body_only():
    assert period_tol_applies(["body"], "body", [], 3)
    assert not period_tol_applies(["body"], "cover", [], 3)
    assert not period_tol_applies(["body"], "table", [], 3)


def test_roster_page_is_roster_kind():
    assert not period_tol_applies(["body"], "body", [3, 4], 3)      # 点名职名页：不回拉
    assert period_tol_applies(["body", "roster"], "body", [3, 4], 3)
    assert period_tol_applies(["body"], "body", [3, 4], 5)


def test_off_is_dump_identical():
    for cls in (ColumnGateParams, ColumnGeometryParams):
        d0 = cls().model_dump()
        assert "period_prior_tol_kinds" not in d0
        d1 = cls(period_prior_tol_kinds=["body"]).model_dump()
        assert d1["period_prior_tol_kinds"] == ["body"]


def test_roster_pages_enter_page_fingerprint_only_when_on():
    """row_segment.roster_pages 是别的步的参数：开着 period_prior_tol_kinds 时按页进指纹（只名单内的页），关着不写键。"""
    from types import SimpleNamespace
    from open_guji_cv.core.engine import period_kind_token
    book = SimpleNamespace(params={"row_segment": {"roster_pages": ["3-4"]}})
    off = ColumnGeometryParams()
    on = ColumnGeometryParams(period_prior_tol_kinds=["body"])
    assert period_kind_token(off, book, 3) is None
    assert period_kind_token(on, book, 3) == "roster"
    assert period_kind_token(on, book, 5) is None
    assert period_kind_token(on, SimpleNamespace(params={}), 3) is None
    assert period_kind_token(None, book, 3) is None
