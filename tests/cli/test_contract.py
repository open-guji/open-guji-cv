# -*- coding: utf-8 -*-
"""pipeline / manager 契约（doc/参考/契约.md）：版本信息、manifest 新字段不进指纹。"""
import json

import pytest

from open_guji_cv import api
from open_guji_cv.core import cv_version as cvv
from open_guji_cv.core.contract import CONTRACT_VERSION, MANAGER_VERSION_ENV
from open_guji_cv.products.manifest import ManifestEntry


def test_version_info_shape():
    info = api.version_info()
    assert info["contract_version"] == CONTRACT_VERSION
    assert "char_decide" in info["steps"] and len(info["steps"]) >= 19


def test_manifest_fields_carry_contract_and_manager(monkeypatch):
    monkeypatch.setenv(MANAGER_VERSION_ENV, "m0.1.0")
    f = cvv.manifest_fields()
    assert f["contract_version"] == CONTRACT_VERSION and f["manager_version"] == "m0.1.0"
    monkeypatch.delenv(MANAGER_VERSION_ENV)
    import importlib.metadata as md
    monkeypatch.setattr(md, "version", lambda n: (_ for _ in ()).throw(md.PackageNotFoundError(n)))
    assert cvv.manifest_fields()["manager_version"] is None          # 没装 manager
    monkeypatch.setattr(md, "version", lambda n: "0.4.31")
    assert cvv.manifest_fields()["manager_version"] == "m0.4.31"     # env 没设：取已装版本


def test_old_manifest_line_without_new_fields_loads(tmp_path):
    from open_guji_cv.products.manifest import Manifest
    p = tmp_path / "_manifest.jsonl"
    p.write_text(json.dumps({"key": "p1", "fingerprint": "f"}) + "\n", encoding="utf-8")
    e = Manifest(p).get("p1")
    assert isinstance(e, ManifestEntry) and e.contract_version is None and e.manager_version is None


def test_cli_version_json(capsys):
    from open_guji_cv.cli_v2 import main
    main(["version", "--json"])
    assert json.loads(capsys.readouterr().out)["contract_version"] == CONTRACT_VERSION


def test_derived_fetch_prefers_local_dir_then_fetcher(tmp_path, monkeypatch):
    from open_guji_cv.core import derived
    src = tmp_path / "d" / "lm"
    src.mkdir(parents=True)
    (src / "x.json").write_text("{}")
    monkeypatch.setenv(derived.DIR_ENV, str(tmp_path / "d"))
    dest = tmp_path / "out" / "x.json"
    assert derived.fetch_derived("lm", "x.json", dest) and dest.read_text() == "{}"
    monkeypatch.delenv(derived.DIR_ENV)
    calls = []
    monkeypatch.setattr(derived, "FETCHER", lambda k, n, d: calls.append((k, n)) or True)
    assert derived.fetch_derived("lm", "y.json", tmp_path / "y") and calls == [("lm", "y.json")]
    monkeypatch.setattr(derived, "FETCHER", None)
    assert not derived.fetch_derived("lm", "z.json", tmp_path / "z")


def test_plugin_commands_merge_and_builtin_wins(monkeypatch):
    import argparse
    import types
    from open_guji_cv import cli_v2
    calls = []

    def add_new(sub):
        sub.add_parser("zz-plugin-cmd")

    def add_dup(sub):                      # 本仓自带 pipeline：不应被登记
        raise AssertionError("builtin 命令不该被插件覆盖")
    mod = types.SimpleNamespace(COMMANDS={"zz-plugin-cmd": (add_new, lambda a: calls.append(1)),
                                          "pipeline": (add_dup, lambda a: None)})
    ep = types.SimpleNamespace(name="t", load=lambda: mod)
    monkeypatch.setattr("importlib.metadata.entry_points", lambda group=None: [ep])
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("pipeline")
    try:
        assert cli_v2.load_plugin_commands(sub) == ["zz-plugin-cmd"]
        assert cli_v2.COMMANDS_V2["zz-plugin-cmd"] is not None
    finally:
        cli_v2.COMMANDS_V2.pop("zz-plugin-cmd", None)


def test_moved_command_hint(monkeypatch):
    """不认识的命令：没装 manager 时给装法（通用提示，不再逐条登记）；认识的命令不拦；
    装了 manager 而命令不认识（多半打错字）交给 argparse；`guji-cv` 提示改用总入口 `guji`。"""
    from open_guji_cv import cli_v2
    monkeypatch.setattr(cli_v2, "_PLUGIN_ADDED", set())
    assert "guji-manager" in cli_v2.moved_command_hint(["demo", "-w", "x", "--a"], {"pipeline": 1})
    assert cli_v2.moved_command_hint(["demo"], {"demo": 1}) is None
    assert cli_v2.moved_command_hint(["pipeline"], {"pipeline": 1}) is None
    assert cli_v2.moved_command_hint([], {}) is None
    assert "`guji demo" in cli_v2.moved_command_hint(["demo"], {"pipeline": 1}, prog="guji-cv")
    monkeypatch.setattr(cli_v2, "_PLUGIN_ADDED", {"recheck"})
    assert cli_v2.moved_command_hint(["demo"], {"pipeline": 1}) is None
    with pytest.raises(SystemExit) as e:
        cli_v2.main(["demo"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        cli_v2.cv_main(["demo"])
    assert e.value.code == 2


def test_plugin_commands_survive_second_parser_build(monkeypatch):
    """同一进程第二次建 parser（测试、控制台）时，上回由插件登记的命令照样登记，不被当成 cv 自带而略过。"""
    import argparse
    import types

    from open_guji_cv import cli_v2

    def add(sub):
        sub.add_parser("demo-plugin-cmd")
    mod = types.ModuleType("fake_plugin_commands")
    mod.COMMANDS = {"demo-plugin-cmd": (add, lambda a: None)}
    ep = types.SimpleNamespace(name="fake", load=lambda: mod)
    monkeypatch.setattr("importlib.metadata.entry_points", lambda group: [ep])
    monkeypatch.setattr(cli_v2, "_PLUGIN_ADDED", set())
    monkeypatch.setattr(cli_v2, "COMMANDS_V2", dict(cli_v2.COMMANDS_V2))
    for _ in range(2):
        sub = argparse.ArgumentParser().add_subparsers(dest="command")
        assert cli_v2.load_plugin_commands(sub) == ["demo-plugin-cmd"]
        assert "demo-plugin-cmd" in sub.choices

def test_stale_manager_plugin_is_ignored(monkeypatch):
    """旧版 manager（带着早先复制的过期副本）提供已搬走的命令时不认，提示更新。"""
    import types

    from open_guji_cv import cli_v2
    monkeypatch.setitem(cli_v2.MIN_MANAGER_VERSION, "demo", "0.2.0")
    pkg = types.ModuleType("fake_mgr")
    pkg.__version__ = "0.1.9"
    monkeypatch.setitem(__import__("sys").modules, "fake_mgr", pkg)
    mod = types.ModuleType("fake_mgr.commands")
    assert cli_v2._plugin_too_old(mod, "demo")
    pkg.__version__ = "0.2.0"
    assert not cli_v2._plugin_too_old(mod, "demo")
    assert not cli_v2._plugin_too_old(mod, "not-moved")
    monkeypatch.setattr(cli_v2, "_PLUGIN_ADDED", {"other"})
    assert "版本低于 0.2.0" in cli_v2.moved_command_hint(["demo"], {})
