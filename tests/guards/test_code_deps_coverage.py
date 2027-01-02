# -*- coding: utf-8 -*-
"""Step 指纹覆盖守卫：Step 模块 import 的本仓模块要么在 `code_deps` 里，要么在下面登记了为什么不进。

`core/engine.py::code_hash` 只哈希 Step 自己的模块与 `spec.code_deps` 里**手列**的模块，不顺着 import 走。
Step 模块 import 了一个算法模块却没列进 `code_deps`，那个模块改了算法，各册产物照报「新鲜」、不重算——
指纹漏判，比多判过期更难发现（10-23 A20 普查时存量 11 个 Step 共 39 处）。

本测试只看 Step 模块自己的 import（含函数里的惰性 import），不看 `code_deps` 模块再往下 import 的东西。
新加的 import 必须二选一：
- 影响产物 → 列进 `code_deps`（本步 `code_hash` 随之变，各册这一步判过期，按 L 级写进 PR）；
- 不影响产物（只读路径、算库指纹、读图）→ 登进 `NOT_IN_FP`，写一句理由。

`EXISTING_GAPS` 是存量：多半影响产物，但现在补进 `code_deps` 会让那一步各册整体过期。
约定**搭车补**：哪一步下次本来就要改算法（`code_hash` 本来就要变）时，顺手把它的存量补进 `code_deps`
并从这里删掉，不额外多一次全量重跑。表只许减不许加。
"""
from __future__ import annotations

import ast
import importlib
import importlib.util
import inspect
import sys
from pathlib import Path

import open_guji_cv.steps  # noqa: F401  —— 注册全部 Step
from open_guji_cv.core.step import STEPS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from code_deps_registry import EXISTING_GAPS, NOT_IN_FP, PENDING_CV, SPLIT_PARTS  # noqa: E402

#: 框架层，进指纹的是 Step 本身对它们的用法，不单列。`open_guji_cv.cv_root` 只给仓根路径（cv #2263，GUJI_CV_ROOT），
#: 读到的 config／models 文件内容另有参数或 sha 进指纹，不按模块列（列进 NOT_IN_FP 会在 cv 未合前因「已不 import」红）
_FRAMEWORK = ("open_guji_cv.core", "open_guji_cv.products", "guji_manager.formats", "open_guji_cv.errors",
              "open_guji_cv.cv_root")

def _imports(mod_name: str) -> set[str]:
    """模块 import 的本仓模块；Step 拆出去的零件（`SPLIT_PARTS`）的 import 并进来。"""
    parts = SPLIT_PARTS.get(mod_name, ())
    return set().union(_own_imports(mod_name), *(_own_imports(p) for p in parts)) - {mod_name}


def _own_imports(mod_name: str) -> set[str]:
    mod = importlib.import_module(mod_name)
    path = Path(inspect.getsourcefile(mod))
    pkg = mod_name if path.name == "__init__.py" else mod_name.rpartition(".")[0]
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names if a.name.startswith("open_guji_cv")}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = pkg.split(".")
                base = ".".join(parts[:len(parts) - node.level + 1] + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            if not base.startswith("open_guji_cv"):
                continue
            for a in node.names:                 # `from ..steps import align_ref` 这种拿的是子模块
                sub = f"{base}.{a.name}"
                out.add(sub if _is_pkg(base) and importlib.util.find_spec(sub) else base)
    return {m for m in out if m != mod_name and not m.startswith(_FRAMEWORK) and m != "open_guji_cv"}


def _is_pkg(name: str) -> bool:
    try:
        spec = importlib.util.find_spec(name)
    except ModuleNotFoundError:
        return False
    return bool(spec and spec.submodule_search_locations)


def _gaps() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for st in STEPS.values():
        m = type(st).__module__
        if not m.startswith("open_guji_cv."):    # 别的测试往 STEPS 里注册的假 Step（全量跑时才在）
            continue
        miss = {i for i in _imports(m) - set(st.spec.code_deps) if (m, i) not in NOT_IN_FP}
        if miss:
            out.setdefault(m, set()).update(miss)
    return out


def test_step_imports_are_fingerprinted_or_explained():
    new = {m: sorted(miss - EXISTING_GAPS.get(m, set())) for m, miss in _gaps().items()}
    new = {m: v for m, v in new.items() if v}
    assert not new, ("这些 Step import 的模块既不在 code_deps 也没登记理由（改了它产物照报新鲜）：\n"
                     + "\n".join(f"  {m}: {v}" for m, v in sorted(new.items())))


def test_existing_gaps_only_shrink():
    """补进 code_deps 或删了 import 之后，把对应条目从 EXISTING_GAPS 删掉，免得表里留死条目。"""
    cur = _gaps()
    stale = {m: sorted(v - cur.get(m, set())) for m, v in EXISTING_GAPS.items()}
    stale = {m: v for m, v in stale.items() if v}
    assert not stale, f"EXISTING_GAPS 里这些已经不缺了，删掉：{stale}"


def test_not_in_fp_entries_are_live():
    for (m, i), why in NOT_IN_FP.items():
        assert why.strip()
        if (m, i) in PENDING_CV and i not in _imports(m):
            print(f"⚠ 跳过 {m} → {i}：登在 PENDING_CV（{PENDING_CV[(m, i)]}），当前 cv 里还没有；cv 发版后请删这条登记")
            continue
        assert i in _imports(m), f"{m} 已不 import {i}，删掉这条 NOT_IN_FP"


def test_split_parts_are_in_code_deps():
    deps = {type(st).__module__: set(st.spec.code_deps) for st in STEPS.values()}
    for m, parts in SPLIT_PARTS.items():
        assert set(parts) <= deps[m], f"{m} 拆出去的零件没进 code_deps：{set(parts) - deps[m]}"
