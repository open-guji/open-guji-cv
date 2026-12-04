"""scripts/zhengli/ 搬进 guji-manager tools/zhengli/ 后只剩转发（2026-12-04，B7）：每个同名脚本都是转发壳。"""
import ast
from pathlib import Path

import pytest

ZL = Path(__file__).resolve().parents[2] / "scripts" / "zhengli"


def _stubs():
    return sorted(p for p in ZL.glob("*.py") if p.name != "_forward.py")


def test_every_script_is_a_forwarder_to_its_own_name():
    assert _stubs()
    for p in _stubs():
        src = p.read_text(encoding="utf-8")
        calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "run"]
        assert [c.args[0].value for c in calls] == [p.stem], p.name
        assert len(src.splitlines()) <= 12, f"{p.name} 只该是转发壳，逻辑写进 guji-manager tools/zhengli/"


def test_forward_target_points_into_manager_tools():
    gm = pytest.importorskip("guji_manager")
    import importlib.util
    spec = importlib.util.spec_from_file_location("zl_forward", ZL / "_forward.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    root = Path(gm.__file__).resolve().parents[1]
    if not (root / "tools" / "zhengli").is_dir():
        pytest.skip("装的 manager 还没有 tools/zhengli（manager 先合 dev）")
    for p in _stubs():
        assert m.target(p.stem) == root / "tools" / "zhengli" / p.name
