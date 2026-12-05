

def test_params_upstream_of_start_reported():
    """B7：decide bench 的 --params 点名了起跑步之前的步骤（如 glyph_match，起点 align_ref）要被认出，不静默忽略。"""
    from open_guji_cv.eval.benches.decide import _params_upstream_of_start as f
    assert f({"glyph_match": {"x": 1}}, "align_ref") == ["glyph_match"]
    assert f({"char_decide": {"x": 1}}, "align_ref") == []
    assert f({"glyph_match": {"x": 1}}, "glyph_match") == []      # 起点本身有效
    assert f({}, "align_ref") == []


def test_check_params_reach_raises(tmp_path):
    import pytest, yaml
    from types import SimpleNamespace
    from open_guji_cv.eval.benches.decide import _check_params_reach
    (tmp_path / "bench.yaml").write_text(yaml.safe_dump({"from": "align_ref"}), encoding="utf-8")
    with pytest.raises(ValueError, match="read-3a-vol"):
        _check_params_reach(SimpleNamespace(params={"glyph_match": {"a": 1}}), tmp_path, "")
    _check_params_reach(SimpleNamespace(params={"char_decide": {"a": 1}}), tmp_path, "")
    _check_params_reach(SimpleNamespace(params=None), tmp_path, "")


def test_read_3a_vol_no_ref_not_failed():
    """B7：脉经没有参校字，read-3a-vol 主指标无数不判 failed。"""
    import open_guji_cv.eval.benches  # noqa: F401  注册
    from open_guji_cv.eval.bench import _REGISTRY, BenchResult, trust_check
    spec = _REGISTRY["read-3a-vol"]
    r = BenchResult("read-3a-vol", "b", ["1"], {"无参校字": True}, "same·参校不符率", items=[], n=10)
    assert trust_check(spec, r).status != "failed"
