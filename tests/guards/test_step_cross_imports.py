# -*- coding: utf-8 -*-
"""Step 模块之间不许新增互相 import（`doc/参考/module_map.md`：下游读上游产物走产物仓，**不 import 上游 Step 的代码**）。

只做静态扫描（读 `open_guji_cv/` 的源码、解析 import），不 import 引擎，不碰任何数据。

- 「Step 模块」＝顶层有 `@register_step` 类的模块（步骤与闸，2026-12-07 共 38 个）；
- 顶层 import 与函数内的惰性 import 都算，`from .x import name` 与 `from . import x` 都认；
- 现有的 13 对（2026-12-07 清理 fp3 时扫出）登记在 `ALLOWED`，**只许减不许增**：新增一对会红；
  存量修掉了而没从表里删，也会红（逼着表越来越短）。

为什么要管：Step A import Step B 的代码，B 一改 A 的产物就可能变，而 A 的指纹（Step 模块＋`code_deps`）
未必列了 B——要么白让各书过期，要么漏判过期。共用的代码下沉到 `seg/`、`impl/`、`groups/` 等，
再列进用到它的各步 `code_deps`。注意：下沉会改带指纹的文件，要按 `core/code_equiv.py` 登记等价。
"""

from __future__ import annotations

import ast
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[2] / "open_guji_cv"
PKG = "open_guji_cv"

#: (import 方, 被 import 的 Step 模块)，模块名去掉 `open_guji_cv.` 前缀。只许删、不许加。
ALLOWED: frozenset[tuple[str, str]] = frozenset({
    ("gates.cut_gate", "gates.column_gate"),
    ("gates.cut_gate", "gates.row_segment_gate"),
    ("gates.cut_gate", "steps.column_geometry"),
    ("steps.align_ref", "steps.context_decide"),
    ("steps.cell_shrink", "steps.seed_admit"),
    ("steps.column_crop", "steps.column_warp"),
    ("steps.context_decide", "steps.align_ref"),
    ("steps.group_decision", "steps.cell_state"),
    ("steps.rare_candidates", "steps.align_ref"),
    ("steps.row_segment", "steps.context_decide"),
    # ("steps.row_segment", "steps.glyph_match") / ("steps.row_segment", "steps.seal_detect") 2026-12-28 删：随拆出 row_segment_params／row_segment_seal 搬走（非 Step 模块，依赖仍在）
    # ("steps.seed_admit", "steps.align_ref") 2026-12-15 删：那处 `topk_src_map` 惰性 import 随 `_run_page` 拆分搬进 seed_admit_prep／seed_admit_post（非 Step 模块，依赖仍在）
})


def _modname(path: Path) -> str:
    parts = list(path.relative_to(PKG_ROOT.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _is_step_module(tree: ast.Module) -> bool:
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for d in node.decorator_list:
                f = d.func if isinstance(d, ast.Call) else d
                if (isinstance(f, ast.Name) and f.id == "register_step") or \
                        (isinstance(f, ast.Attribute) and f.attr == "register_step"):
                    return True
    return False


def _imported(mod: str, is_pkg: bool, tree: ast.Module) -> set[str]:
    """本模块（含函数里）import 到的全部模块名与 `模块.名字`（`from x import y` 时 y 可能是子模块）。"""
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = mod.split(".")
                if not is_pkg:
                    base_parts = base_parts[:-1]
                base_parts = base_parts[:len(base_parts) - (node.level - 1)]
                base = ".".join(base_parts + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            out.add(base)
            out.update(f"{base}.{a.name}" for a in node.names)
    return out


def _scan() -> tuple[set[str], set[tuple[str, str]]]:
    trees = {}
    for f in sorted(PKG_ROOT.rglob("*.py")):
        trees[_modname(f)] = (f.name == "__init__.py", ast.parse(f.read_text(encoding="utf-8")))
    steps = {m for m, (_, t) in trees.items() if _is_step_module(t)}
    pairs = set()
    for m in steps:
        is_pkg, t = trees[m]
        for dep in _imported(m, is_pkg, t) & steps:
            if dep != m:
                pairs.add((m[len(PKG) + 1:], dep[len(PKG) + 1:]))
    return steps, pairs


def test_scan_finds_step_modules():
    """扫描口径没坏：认得出 Step 模块（不然下面那条恒绿）。"""
    steps, _ = _scan()
    assert len(steps) >= 30, sorted(steps)
    assert f"{PKG}.steps.row_segment" in steps and f"{PKG}.gates.cut_gate" in steps


def test_no_new_step_cross_imports():
    _, pairs = _scan()
    new = sorted(pairs - ALLOWED)
    assert not new, (
        "Step 模块之间新增了 import（下游读上游产物走产物仓，不 import 上游 Step 代码；"
        "共用代码下沉到 seg/impl/groups 等并列进 code_deps，见本文件模块头）：\n"
        + "\n".join(f"  {a} → {b}" for a, b in new))


def test_allowed_list_has_no_stale_entries():
    _, pairs = _scan()
    stale = sorted(ALLOWED - pairs)
    assert not stale, ("这几对已经不再 import 了，从 ALLOWED 里删掉（只许减不许增）：\n"
                       + "\n".join(f"  {a} → {b}" for a, b in stale))
