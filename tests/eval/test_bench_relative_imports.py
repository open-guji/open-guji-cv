"""评测 bench 模块里函数内的相对 import 都要能解析（cv #2653 `from ..core` 少一个点，执行机 lib=heldout 整跑崩 ModuleNotFoundError，GM2 12-04 #22071）。

函数体里的延迟 import 只在走到那条路时才报错，单测不一定覆盖到；这里静态扫一遍，逐个 import 一下目标模块。"""
from __future__ import annotations

import ast
import importlib
from pathlib import Path

import open_guji_cv

PKG = Path(open_guji_cv.__file__).resolve().parent


def _relative_targets(path: Path, modname: str):
    pkg = modname.rsplit(".", 1)[0]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level:
            base = pkg.rsplit(".", node.level - 1)[0] if node.level > 1 else pkg
            yield node.lineno, (f"{base}.{node.module}" if node.module else base), [a.name for a in node.names]


def test_eval_benches_relative_imports_resolve():
    bad = []
    for path in sorted((PKG / "eval" / "benches").glob("*.py")):
        modname = "open_guji_cv.eval.benches." + path.stem
        for line, target, names in _relative_targets(path, modname):
            try:
                mod = importlib.import_module(target)
            except ModuleNotFoundError as e:
                bad.append(f"{path.name}:{line} {target}（{e}）")
                continue
            for n in names:
                if n != "*" and not hasattr(mod, n):
                    try:
                        importlib.import_module(f"{target}.{n}")
                    except ModuleNotFoundError:
                        bad.append(f"{path.name}:{line} {target}.{n}")
    assert not bad, "相对 import 解析不了：\n" + "\n".join(bad)
