"""退役参数登记表（core/retired_params.py）：读配置校验、指纹补键、表自查。"""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from open_guji_cv.core import retired_params as rp
from open_guji_cv.core.engine import param_parts, params_hash


def test_real_table_is_consistent():
    """真表：步存在、字段已删、版本对得上（该步版本一升，名下退役项必须删）。"""
    import open_guji_cv.steps  # noqa: F401 —— 注册 Step
    assert rp.problems() == []


class _New(BaseModel):
    a: int = 1


class _Old(BaseModel):
    """退役前：多一个取缺省值也进 dump 的字段。"""
    a: int = 1
    flag: bool = True


def _patch(monkeypatch, **entries):
    monkeypatch.setattr(rp, "RETIRED", dict(entries))
    monkeypatch.setattr(rp, "_TYPE_TO_STEP", {_New: "demo"})


def test_empty_table_is_noop(monkeypatch):
    monkeypatch.setattr(rp, "RETIRED", {})
    layer = {"x": {"flag": False}}
    assert rp.check_layer(layer, "w") is layer
    assert params_hash(_Old()) == params_hash(_Old())


def test_hash_unchanged_after_retire(monkeypatch):
    before = params_hash(_Old())
    _patch(monkeypatch, **{"demo.flag": rp.Retired(True, "always", "1", "0.12.19", "测试")})
    assert params_hash(_New()) == before
    assert param_parts(_New()) == param_parts(_Old())


def test_never_entries_add_nothing(monkeypatch):
    _patch(monkeypatch, **{"demo.flag": rp.Retired(True, "never", "1", "0.12.19", "测试")})
    assert params_hash(_New()) != params_hash(_Old())
    assert rp.hash_extra("demo") == {}


def test_check_layer_drops_same_value(monkeypatch):
    _patch(monkeypatch, **{"demo.flag": rp.Retired(True, "always", "1", "0.12.19", "测试")})
    layer = {"demo": {"flag": True, "a": 2}, "other": {"flag": False}}
    out = rp.check_layer(layer, "册 yaml")
    assert out == {"demo": {"a": 2}, "other": {"flag": False}}
    assert layer["demo"] == {"flag": True, "a": 2}       # 不改入参


def test_check_layer_rejects_other_value(monkeypatch):
    _patch(monkeypatch, **{"demo.flag": rp.Retired(True, "always", "1", "0.12.19", "测试")})
    with pytest.raises(rp.RetiredParamError, match=r"demo\.flag.*0\.12\.19.*False"):
        rp.check_layer({"demo": {"flag": False}}, "册 yaml")


def test_null_is_allowed(monkeypatch):
    """写 null＝去掉下层的值，等于没写，放过。"""
    _patch(monkeypatch, **{"demo.flag": rp.Retired(True, "always", "1", "0.12.19", "测试")})
    assert rp.check_layer({"demo": {"flag": None}}, "w") == {"demo": {}}


def test_problems_catches_resurrection_and_version(monkeypatch):
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.step import STEPS
    sid = "border_detect"
    field = next(iter(STEPS[sid].spec.params.model_fields))
    monkeypatch.setattr(rp, "RETIRED", {
        f"{sid}.{field}": rp.Retired(True, "never", STEPS[sid].spec.version, "x", "y"),
        f"{sid}.zz_gone": rp.Retired(True, "never", "0.0-旧", "x", "y"),
        f"{sid}.zz_bad": rp.Retired(True, "sometimes", STEPS[sid].spec.version, "x", "y"),
        "no_such_step.k": rp.Retired(True, "never", "1", "x", "y"),
    })
    msgs = "\n".join(rp.problems())
    assert "不许复活" in msgs and "删掉这一项" in msgs and "always／never" in msgs and "没有步骤" in msgs


def test_page_switch_ignores_retired_value_with_warning(tmp_path, monkeypatch, caplog):
    """页级开关表的旧行带退役键、值和固定值不同：忽略并提示页号；同一行里别的键照常生效。书配置层仍然报错。"""
    import json

    from open_guji_cv.core import page_switch
    _patch(monkeypatch, **{"demo.flag": rp.Retired(True, "never", "1.0", "0.0.0", "t")})
    f = tmp_path / "s.jsonl"
    f.write_text("\n".join(json.dumps(r) for r in [
        {"book": "1", "step": "demo", "pages": [3], "set": {"flag": False}},
        {"book": "1", "step": "demo", "pages": [4], "set": {"flag": False, "a": 2}}]), encoding="utf-8")
    assert page_switch.load(str(f), "1") == {"demo": {4: {"a": 2}}}
    assert "demo.flag=False" in caplog.text and "[3]" in caplog.text
    with pytest.raises(rp.RetiredParamError):
        rp.check_layer({"demo": {"flag": False}}, "书层")
