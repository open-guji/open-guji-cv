# -*- coding: utf-8 -*-
"""形近字组登记表（config/near_groups/）进底库清单与钉子校验（2026-12-22）。

旧底库（清单里没有这些条目）只提示不拒跑；新底库登记了就严格比对；CorpusDrift 报错写明该钉哪个底库号。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from open_guji_cv.core import corpus_pin as CP


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    for name in ("_SHA_CACHE", "_TOKEN_CACHE", "_CHECKED", "_CLEAN"):
        monkeypatch.setattr(CP, name, {})
    monkeypatch.setattr(CP, "_WARNED", set())
    monkeypatch.delenv(CP.DRIFT_ENV, raising=False)


def _ws(tmp_path: Path) -> Path:
    ws = tmp_path / "ws"
    (ws / "corpus").mkdir(parents=True)
    (ws / "corpus" / "001.txt").write_text("天地玄黃\n", encoding="utf-8")
    return ws


def _manifest(ws: Path, items: list[dict]) -> None:
    p = CP.manifest_path(ws, 1)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 1, "items": items}), encoding="utf-8")


def _ws_items(ws: Path) -> list[dict]:
    return [i for i in CP.collect(ws) if i["root"] == "ws"]


def test_near_groups_are_corpus_items_and_steps_registered():
    paths = {i["path"] for i in CP.collect(Path("/nonexistent-ws")) if i["root"] == "repo"}
    for name in ("v2", "shape_pairs", "type_override", "handling", "wenyi", "registry"):
        assert f"config/near_groups/{name}.json" in paths
    assert {"group_decision", "glyph_near", "glyph_analyzer"} <= CP.CORPUS_STEPS and "glyph_agree" not in CP.CORPUS_STEPS
    assert "cell_state" not in CP.CORPUS_STEPS      # 核过：cell_state 不读登记表


def test_old_manifest_without_near_groups_only_warns(tmp_path, capsys):
    ws = _ws(tmp_path)
    _manifest(ws, _ws_items(ws))                    # 旧清单：没有任何 near_groups 条目
    CP.require_pin_clean(ws, 1)                     # 不拒跑
    err = capsys.readouterr().err
    assert "没有形近字组登记表" in err


def test_manifest_with_near_groups_is_strict(tmp_path):
    ws = _ws(tmp_path)
    bad = {"group": "near_groups", "root": "repo", "path": "config/near_groups/v2.json", "size": 1, "sha256": "0" * 64}
    _manifest(ws, _ws_items(ws) + [bad])
    with pytest.raises(CP.CorpusDrift, match="near_groups/v2.json"):
        CP.require_pin_clean(ws, 1)


def test_which_base_hint_names_matching_base(tmp_path, monkeypatch):
    ws = _ws(tmp_path)
    have = [i for i in CP.collect(ws, cached=True) if i["root"] == "repo"]
    man = tmp_path / "b50.json"
    man.write_text(json.dumps({"items": have}), encoding="utf-8")
    old = tmp_path / "b42.json"
    old.write_text(json.dumps({"items": [i for i in have if not i["path"].startswith(CP.NEAR_GROUPS_PREFIX)]}),
                   encoding="utf-8")
    monkeypatch.setattr(CP, "base_versions", lambda w: [42, 50])
    monkeypatch.setattr(CP, "base_manifest_path", lambda w, v: {42: old, 50: man}[v])
    assert "b50" in CP._which_base_hint(ws, {})
    monkeypatch.setattr(CP, "base_versions", lambda w: [42])
    assert CP._which_base_hint(ws, {}) == ""        # 只有缺登记表的旧底库：没有可钉的号，不乱指
