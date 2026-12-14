"""2026-12-02 3a 缺省改动（CV3，CV0／Sheldon 11-30「开关改缺省照常发 PATCH」）：`glyph_match.sim_model` 缺省开通用底座
`glyph_sim_base_v1`＋`fuse: mean`。守四件事：新缺省值；关（`false`／`None`／`{}`）的参数指纹与改缺省前逐位相同；
普通 dump 保留显式关（重建参数不落回缺省）；配置层写 `false` 关得掉、写 `null` 是「去掉这一层」会落回缺省。
对真书的质量断言不进测试（殿本 02、北行 1 的 A/B 在 ai-team `domain/CV/CV3/识字开关重测-2026-11-30/`）。"""
import pytest

from open_guji_cv.core.engine import params_hash
from open_guji_cv.steps.glyph_match import DEFAULT_SIM_MODEL, GlyphMatchParams

pytest.importorskip("torch")
pytestmark = pytest.mark.real_sim_default


def _p(**kw):
    return GlyphMatchParams(db_path="x.db", db_fingerprint="fp", borrow_fingerprint="", **kw)


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_new_default_is_general_base_with_fuse_mean():
    p = _p()
    assert p.sim_model == {"path": "models/glyph_sim_base_v1/model.pt", "fuse": "mean"} == DEFAULT_SIM_MODEL
    assert p.sim_model_sha, "缺省开时要填权重＋sim_cnn 代码哈希（进参数指纹，换权重产物判过期）"
    d = p.model_dump(mode="json", context={"hash": True})
    assert d["sim_model"] == DEFAULT_SIM_MODEL and d["sim_model_sha"] == p.sim_model_sha


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.parametrize("off", [False, None, {}, ""])
def test_off_hashes_like_before_the_change(off):
    """关着：算指纹时 `sim_model`／`sim_model_sha` 去键，其余键与缺省开时的 dump 逐项相同——即改缺省前缺省（关）的 dump。"""
    p = _p(sim_model=off)
    assert not p.sim_model and p.sim_model_sha == ""
    d = p.model_dump(mode="json", context={"hash": True})
    assert "sim_model" not in d and "sim_model_sha" not in d
    on = _p().model_dump(mode="json", context={"hash": True})
    assert d == {k: v for k, v in on.items() if k not in ("sim_model", "sim_model_sha")}
    assert params_hash(p) == params_hash(_p(sim_model=False))
    assert params_hash(p) != params_hash(_p())


def test_roundtrip_keeps_explicit_off():
    p = _p(sim_model=False)
    d = p.model_dump()
    assert d["sim_model"] is False and "sim_model_sha" not in d
    q = type(p)(**d)
    assert not q.sim_model and params_hash(q) == params_hash(p)


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_explicit_other_model_unchanged():
    """书自己写了模型（全唐文、史記、脉经……）：不受缺省影响，指纹照旧。"""
    cfg = {"path": "models/glyph_sim_qtw_v2/model.pt", "fuse": "mean"}
    p = _p(sim_model=cfg)
    assert p.sim_model == cfg
    assert p.model_dump(mode="json", context={"hash": True})["sim_model"] == cfg


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
def test_spec_params_false_off_missing_default():
    """没写＝缺省开；写 false＝关。（配置层合并 `core.pipeline.resolve_params` 写 null＝去掉下层值、回缺省，所以册配置要关只能写 false。）"""
    from open_guji_cv.core.step import STEPS
    import open_guji_cv.steps  # noqa: F401
    mk = lambda kv: STEPS["glyph_match"].spec.params(db_path="x.db", db_fingerprint="fp", borrow_fingerprint="", **kv)
    assert not mk({"sim_model": False}).sim_model
    assert mk({}).sim_model == DEFAULT_SIM_MODEL


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.parametrize("marked", [True])
def test_fixture_turns_default_off_for_other_tests(marked):
    """没打 real_sim_default 的测试里缺省是关（合成书测试没有权重）：这里手动验夹具的开关，生产里 `_SIM_DEFAULT_ON` 恒 True。"""
    from open_guji_cv.steps import glyph_match as gm
    assert gm._SIM_DEFAULT_ON is True and _p().sim_model == DEFAULT_SIM_MODEL
    old = gm._SIM_DEFAULT_ON
    try:
        gm._SIM_DEFAULT_ON = False
        p = _p()
        assert p.sim_model is False and p.sim_model_sha == ""
    finally:
        gm._SIM_DEFAULT_ON = old
