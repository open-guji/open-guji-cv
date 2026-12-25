# -*- coding: utf-8 -*-
"""字形系统第三步：字体档按 sha256 进出 R2（三系统设计，Sheldon 11-04）。

cv 仓 ``fonts/``（约 194 MB，字形库 ``kind='font'`` 与 5-b 生僻字模板的真源，见 ``fonts/README.md``）
和模型一样改成「cv 只带路径 → sha 表，文件按 sha 从 R2 取回、放回 ``fonts/<路径>``」：读字体的代码、
指纹一概不变。表 ``config/font-registry.json``，``guji font registry|upload|fetch``；``guji pipeline``
起跑前缺了自动补。

**商业字体不进 R2**：``fonts/kangxi/``（TypeLand 康熙字典体）R2 是公开只读的，不能把它放上去，
仍随 cv 仓走（``SKIP``）。
"""
from __future__ import annotations

import json
from pathlib import Path

from .model_pack import REPO_ROOT, _sha256  # noqa: F401  （REPO_ROOT 测试里会换）

REGISTRY = "config/font-registry.json"
FONT_DIR = "fonts"
#: 不进表、不上 R2 的：商业字体整目录；目录说明
SKIP_DIRS = ("fonts/kangxi/",)
SKIP_NAMES = {"README.md"}


def _root() -> Path:
    from . import model_pack
    return model_pack.REPO_ROOT


def repo_items() -> list[dict]:
    """``fonts/`` 下要进表的文件（含各字体的授权文本，随字体一起取回）。"""
    root = _root()
    out = []
    for p in sorted((root / FONT_DIR).rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if p.name in SKIP_NAMES or any(rel.startswith(d) for d in SKIP_DIRS):
            continue
        out.append({"path": rel, "size": p.stat().st_size, "sha256": _sha256(p)})
    return out


def build_registry(*, drop_missing: bool = False) -> dict:
    """按本机文件重写表；旧表登记、本机没有的文件保留旧条目并报 `RegistryMissingFiles`（不静默少写）。"""
    from .model_pack import write_registry
    root = _root()
    return write_registry(root / REGISTRY, "font-registry/1", repo_items(), load_registry(), root,
                          drop_missing=drop_missing)


def load_registry() -> list[dict]:
    p = _root() / REGISTRY
    if not p.is_file():
        return []
    return json.loads(p.read_text(encoding="utf-8")).get("items") or []


def missing() -> list[dict]:
    root = _root()
    return [i for i in load_registry() if not (root / i["path"]).exists()]


def missing_fonts() -> list[str]:
    """表里登记的字体档（不含授权文本）本机缺哪些。"""
    return [i["path"] for i in missing() if i["path"].lower().endswith((".ttf", ".otf"))]


def fonts_problem() -> str | None:
    """缺字体档时给一句人话；齐了返回 None。"""
    gone = missing_fonts()
    if not gone:
        return None
    return (f"缺 {len(gone)} 个字体档（如 {gone[0]}）：生僻字索引会用残缺字体现建、与发布版不一致，"
            f"rare_ref 静默少认字。先跑 `guji font fetch`（要读令牌）")


def require_fonts(n_chars: int) -> None:
    """建／读大字表模板索引前调用（小字表照常）：缺字体档就报错停下，不许悄悄降级（CV0 12-25，康熙 5 格）。
    `GUJI_ALLOW_MISSING_DEPS=1`（等同 `--allow-missing-deps`）放行。"""
    import os

    from ..utils.inline_index import INLINE_LIMIT
    if n_chars <= INLINE_LIMIT or os.environ.get("GUJI_ALLOW_MISSING_DEPS") == "1":
        return
    msg = fonts_problem()
    if msg:
        from ..errors import MissingDependency
        raise MissingDependency(msg)
