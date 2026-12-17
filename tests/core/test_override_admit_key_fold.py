"""`--override` 叠在已有 GUJI_BOOK_OVERRIDE 上时，收尾步新旧键先各自并成 char_decide（QTW 063 job 预检，2026-12-17）。"""
import json

import pytest

from open_guji_cv.core.book_config import BookConfigError, merge_override_env


def _merged(monkeypatch, old, new):
    monkeypatch.setenv("GUJI_BOOK_OVERRIDE", json.dumps(old))
    return json.loads(merge_override_env(json.dumps(new)))


def test_old_key_then_new_key_merge_into_one(monkeypatch):
    out = _merged(monkeypatch, {"params": {"seed_admit": {"a": 1, "b": 1}}}, {"params": {"char_decide": {"b": 2}}})
    assert out["params"] == {"char_decide": {"a": 1, "b": 2}}


def test_new_key_then_old_key_merge_into_one(monkeypatch):
    out = _merged(monkeypatch, {"params": {"char_decide": {"a": 1}}}, {"params": {"seed_admit": {"c": 3}}})
    assert out["params"] == {"char_decide": {"a": 1, "c": 3}}


def test_other_steps_untouched(monkeypatch):
    out = _merged(monkeypatch, {"params": {"row_segment": {"x": 1}}}, {"params": {"char_decide": {"a": 1}}})
    assert out["params"] == {"row_segment": {"x": 1}, "char_decide": {"a": 1}}


def test_same_side_both_keys_still_errors(monkeypatch):
    monkeypatch.setenv("GUJI_BOOK_OVERRIDE", json.dumps({"params": {"seed_admit": {"a": 1}}}))
    with pytest.raises(ValueError):
        merge_override_env(json.dumps({"params": {"seed_admit": {"a": 1}, "char_decide": {"a": 1}}}))


def test_same_name_both_sides_left_as_is(monkeypatch):
    """两边用同一个名字时原样保留（不改写成 char_decide），同 manager 侧 test_cli_override_merges_with_env 的期望。"""
    out = _merged(monkeypatch, {"params": {"seed_admit": {"a": 1, "b": 1}}}, {"params": {"seed_admit": {"b": 2}}})
    assert out["params"] == {"seed_admit": {"a": 1, "b": 2}}
