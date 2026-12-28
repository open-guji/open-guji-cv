"""U12：形近字组三层继承检查与结构化警告测试（`open_guji_cv.groups.near_registry`）。"""
from __future__ import annotations

import json
import logging

from open_guji_cv.groups import near_registry as NR


def _write_json(path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def _minimal_v2(groups: dict) -> dict:
    return {"format": "near_groups/2", "groups": groups}


def _minimal_wenyi(groups: dict, overrides: list | None = None) -> dict:
    return {"format": "wenyi/2", "groups": groups, "overrides": overrides or []}


def test_real_repo_describe_inheritance_surfaces_known_gaps():
    """实仓检查：无需重依赖即可报出 zhou→xjz 缺 context=true 与 parent 含 pair_clf 的现状；p:天夭 已清掉 pair_clf/group_disc。"""
    rep = NR.describe_inheritance()
    assert rep["layers"]["global"]["status"] == "loaded"
    assert rep["layers"]["global"]["n_groups"] == len(NR.load())
    assert rep["layers"]["book_override"]["status"] == "using_global_default"
    assert rep["layers"]["pair_clf"]["status"] == "missing"

    # 不传 book/ws 时不出 using_global_default 告警
    codes = {w["code"] for w in rep["warnings"]}
    assert "using_global_default" not in codes
    assert "mixed_missing_context" in codes
    assert "mixed_context_only_has_pair_clf" in codes

    missing_ctx = {w["group"]: w["target"] for w in rep["warnings"] if w["code"] == "mixed_missing_context"}
    assert missing_ctx == {"zhou": "xjz"}

    pc_warns = {(w["group"], w["scope"]) for w in rep["warnings"] if w["code"] == "mixed_context_only_has_pair_clf"}
    assert ("p:天夭", "group") not in pc_warns
    assert ("zhou", "parent") in pc_warns
    assert ("qg", "parent") in pc_warns
    assert ("wushu", "parent") in pc_warns


def test_book_without_override_reports_using_global_default_and_logs(caplog):
    """未配置任何覆盖的书必须显式报 using_global_default，不得静默回退。"""
    with caplog.at_level(logging.WARNING, logger=NR.log.name):
        rep = NR.describe_inheritance(book="未配置新书", emit_warnings=True)

    assert rep["layers"]["book_override"]["status"] == "using_global_default"
    ug = [w for w in rep["warnings"] if w["code"] == "using_global_default"]
    assert len(ug) == 1
    assert ug[0]["book"] == "未配置新书"
    assert "using_global_default" in ug[0]["message"]
    assert any("using_global_default" in r.message for r in caplog.records)


def test_book_with_wenyi_overrides_marks_override_present():
    """全唐文（wenyi overrides）与殿本（book 层 ts）均能识别为 override_present。"""
    qtw = NR.describe_inheritance(book="全唐文")
    assert qtw["layers"]["book_override"]["status"] == "override_present"
    assert any(o.get("book") == "全唐文" and o.get("group") == "ry" for o in qtw["layers"]["book_override"]["wenyi_overrides"])
    assert not any(w["code"] == "using_global_default" for w in qtw["warnings"])

    dian = NR.describe_inheritance(book="殿本")
    assert dian["layers"]["book_override"]["status"] == "override_present"
    assert "ts" in dian["layers"]["book_override"]["wenyi_scoped_groups"]
    assert any(w["code"] == "mixed_context_only_has_pair_clf" and w["group"] == "ts" for w in dian["warnings"])


def test_clean_three_layer_workspace_has_zero_warnings(tmp_path):
    """干净的三层工作区（book override + context=true + 无 pair_clf + 混用对已入 context[]）零警告。"""
    ws = tmp_path / "ws"
    _write_json(
        ws / "config" / "near_groups" / "v2.json",
        _minimal_v2({
            "g_mix": {
                "chars": ["甲", "乙"],
                "type": "near",
                "handling": {"methods": [], "context": True, "aspect": False, "action": "evidence", "threshold": None},
            },
            "g_vis": {
                "chars": ["探", "按"],
                "type": "near",
                "handling": {"methods": ["pair_clf"], "context": False, "aspect": False, "action": "evidence", "threshold": None},
            },
        }),
    )
    _write_json(
        ws / "config" / "near_groups" / "wenyi.json",
        _minimal_wenyi({
            "g_mix": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "global", "human_page": False, "uncertain": "human"},
        }),
    )
    _write_json(
        ws / "config" / "groups" / "pair_clf.json",
        {
            "version": 1,
            "sim_model": "abc123def456",
            "pairs": {"按探": {"a": "按", "b": "探", "tier": 2, "w": [0.1], "bias": 0.0}},
            "context": ["甲乙"],
        },
    )

    rep = NR.describe_inheritance(book="测试书", ws=ws, emit_warnings=False)
    assert rep["warnings"] == []
    assert rep["layers"]["book_override"]["status"] == "override_present"
    assert rep["layers"]["book_override"]["ws_registry_path"] == str(ws / "config" / "near_groups" / "v2.json")
    assert rep["layers"]["book_override"]["ws_wenyi_path"] == str(ws / "config" / "near_groups" / "wenyi.json")
    assert rep["layers"]["pair_clf"] == {
        "status": "book_override",
        "scope": "book",
        "path": str(ws / "config" / "groups" / "pair_clf.json"),
        "n_pairs": 1,
        "n_context_pairs": 1,
        "sim_model": "abc123def456",
    }


def test_empty_workspace_warns_using_global_default(tmp_path):
    ws = tmp_path / "empty_ws"
    ws.mkdir()
    warns = NR.check_inheritance_warnings(ws=ws, emit_warnings=False)
    assert any(w["code"] == "using_global_default" for w in warns)


def test_mixed_missing_context_and_override_resolution(tmp_path):
    v2 = _write_json(
        tmp_path / "v2.json",
        _minimal_v2({
            "g_mix": {
                "chars": ["甲", "乙"],
                "type": "near",
                "handling": {"methods": [], "context": False, "aspect": False, "action": "evidence", "threshold": None},
            },
        }),
    )
    wy = _write_json(
        tmp_path / "wenyi.json",
        _minimal_wenyi({
            "g_mix": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "global", "human_page": False},
            "g_gone": {"chars": ["丙", "丁"], "wenyi_kind": "mixed", "layer": "global", "human_page": False},
        }),
    )

    warns = NR.check_inheritance_warnings(path=v2, wenyi_path=wy, emit_warnings=False)
    by_g = {w["group"]: w for w in warns if w["code"] == "mixed_missing_context"}
    assert set(by_g) == {"g_mix", "g_gone"}
    assert by_g["g_mix"]["in_registry"] is True and by_g["g_mix"]["effective_context"] is False
    assert by_g["g_gone"]["in_registry"] is False

    # 显式传入书级 handling_overrides 补开 context=True 后，g_mix 告警消失
    warns2 = NR.check_inheritance_warnings(
        path=v2,
        wenyi_path=wy,
        handling_overrides={"g_mix": {"context": True}},
        emit_warnings=False,
    )
    by_g2 = {w["group"]: w for w in warns2 if w["code"] == "mixed_missing_context"}
    assert set(by_g2) == {"g_gone"}


def test_mixed_pair_clf_model_and_method_warnings(tmp_path):
    ws = tmp_path / "ws"
    _write_json(
        ws / "config" / "near_groups" / "v2.json",
        _minimal_v2({
            "g_mix": {
                "chars": ["甲", "乙"],
                "type": "near",
                "handling": {"methods": ["pair_clf"], "context": True, "aspect": False, "action": "evidence", "threshold": None},
            },
            "g_parent": {
                "chars": ["丙", "丁", "戊"],
                "type": "near",
                "handling": {"methods": ["pair_clf"], "context": True, "aspect": False, "action": "admit", "threshold": None},
            },
        }),
    )
    _write_json(
        ws / "config" / "near_groups" / "wenyi.json",
        _minimal_wenyi({
            "g_mix": {"chars": ["甲", "乙"], "wenyi_kind": "mixed", "layer": "global", "human_page": False},
            "g_sub": {"chars": ["丙", "丁"], "parent": "g_parent", "wenyi_kind": "mixed", "layer": "global", "human_page": False},
        }),
    )
    pc = _write_json(
        ws / "config" / "groups" / "pair_clf.json",
        {
            "version": 1,
            "sim_model": "deadbeef1234",
            "pairs": {
                "甲乙": {"a": "甲", "b": "乙", "tier": 2, "w": [0.1], "bias": 0.0},
                "丙丁": {"a": "丙", "b": "丁", "tier": "context", "w": []},
            },
            "context": [],
        },
    )

    warns = NR.check_inheritance_warnings(book="B", ws=ws, emit_warnings=False)
    hits = [(w["group"], w["scope"], w.get("pair")) for w in warns if w["code"] == "mixed_context_only_has_pair_clf"]
    assert ("g_mix", "group", None) in hits
    assert ("g_sub", "parent", None) in hits
    assert ("g_mix", "pair_clf_model", "".join(sorted(("甲", "乙")))) in hits
    # 丙丁 已是 tier="context"，不报 pair_clf_model 错
    assert ("g_sub", "pair_clf_model", "".join(sorted(("丙", "丁")))) not in hits

    # 把 甲乙 移入 context[] 后 pair_clf_model 告警消失
    _write_json(
        pc,
        {
            "version": 1,
            "sim_model": "deadbeef1234",
            "pairs": {
                "甲乙": {"a": "甲", "b": "乙", "tier": 2, "w": [0.1], "bias": 0.0},
            },
            "context": ["甲乙"],
        },
    )
    warns2 = NR.check_inheritance_warnings(book="B", ws=ws, emit_warnings=False)
    assert not any(w["scope"] == "pair_clf_model" for w in warns2 if w["code"] == "mixed_context_only_has_pair_clf")


def test_describe_inheritance_is_read_only_and_preserves_hot_paths():
    """热路径输出（handling_of / expand_refs / resolve）调用前后完全一致。"""
    before_h = NR.handling_of("jys")
    before_x = NR.handling_of("xjz")
    plain = {"gong": {"chars": ["官", "宫", "宮"], "methods": {"cnn_small": "models/x"}}}
    before_e = NR.expand_refs(plain)
    before_r, before_skip = NR.resolve(plain)

    _ = NR.describe_inheritance(book="全唐文", emit_warnings=False)

    assert NR.handling_of("jys") == before_h
    assert NR.handling_of("xjz") == before_x
    assert NR.expand_refs(plain) is before_e
    after_r, after_skip = NR.resolve(plain)
    assert after_r is before_r and after_skip == before_skip
