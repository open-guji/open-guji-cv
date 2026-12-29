"""不认的参数键停跑（core/unknown_params.py）。"""
from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401 —— 注册 Step
from open_guji_cv.core import unknown_params as up


def test_unknown_key_is_listed_with_layer():
    bad = up.unknown_keys([("册配置", {"char_decide": {"ruling_by_uu": True}, "row_segment": {"nope": 1}})])
    assert bad == [("册配置", "char_decide", "ruling_by_uu"), ("册配置", "row_segment", "nope")]


def test_known_retired_alias_and_null_pass():
    layer = {
        "align_ref": {"coord_consensus_not_same": True},            # 公共退役表
        "char_decide": {"human_by_u": True, "fold_ctx_strong": True},   # 收尾步自己的退役表
        "seal_detect": {"big_seal": True, "big_seal_top": 1},
        "glyph_match": {"shape_pair_rerank": False},
        "context_decide": {"gone_long_ago": None},                  # null 不算
    }
    assert up.unknown_keys([("x", layer)]) == []


def test_old_seed_admit_and_column_gate_spelling_pass():
    layer = {"seed_admit": {"human_by_u": True},
             "column_warp": {"tight_rule_band": 1},
             "column_gate": {"table_cols": [1]}}
    assert up.unknown_keys([("x", layer)]) == []


def test_unregistered_step_is_left_alone():
    assert up.unknown_keys([("x", {"no_such_step": {"a": 1}})]) == []


def test_check_raises_and_warn_mode(monkeypatch):
    layers = [("册配置", {"char_decide": {"ruling_by_uu": True}})]
    monkeypatch.delenv("GUJI_UNKNOWN_PARAMS", raising=False)
    with pytest.raises(up.UnknownParamError, match="char_decide.ruling_by_uu（册配置）"):
        up.check(layers, "b1")
    monkeypatch.setenv("GUJI_UNKNOWN_PARAMS", "warn")
    up.check(layers, "b1")


def test_external_keys_pass_and_dead_keys_only_warn(caplog):
    layer = {"char_decide": {"in_name_ok_words": ["千金"], "group_flow_ref_alias": {"間": "閒"}}}
    assert up.unknown_keys([("册配置", layer)]) == []
    up._WARNED.clear()
    up.check([("册配置", layer)], "b1")
    assert "group_flow_ref_alias" in caplog.text and "in_name_ok_words" not in caplog.text
