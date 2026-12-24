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


def test_juanshou_kind():
    assert not period_tol_applies(["body"], "body", [], 2, [2])         # 卷首题名页：不回拉
    assert period_tol_applies(["body"], "body", [], 3, [2])
    assert period_tol_applies(["body", "juanshou"], "body", [], 2, [2])
    assert not period_tol_applies(["body"], "body", [2], 2, [2])        # 同页 roster 优先，仍不回拉


def test_juanshou_page_kinds_translation_and_fingerprint():
    from open_guji_cv.core import page_kinds as PK
    from open_guji_cv.core.engine import params_hash, period_kind_token
    assert PK.to_params({"juanshou": [2, "10-11"]}) == {"column_geometry": {"juanshou_pages": [2, "10-11"]}}
    from open_guji_cv.steps.column_geometry import ColumnGeometryStep
    step = ColumnGeometryStep()
    base = ColumnGeometryParams(period_prior_tol_kinds=["body"])
    withj = ColumnGeometryParams(period_prior_tol_kinds=["body"], juanshou_pages=[2])
    sp = step.spec.soft_params
    assert params_hash(base, sp, step.spec.path_params) == params_hash(withj, sp, step.spec.path_params)   # 软参数：不动整步 params_hash

    class _B:
        params = {}
    assert period_kind_token(withj, _B(), 2) == "juanshou"
    assert period_kind_token(withj, _B(), 3) is None
    assert period_kind_token(ColumnGeometryParams(juanshou_pages=[2]), _B(), 2) is None   # 开关没开：不进指纹
