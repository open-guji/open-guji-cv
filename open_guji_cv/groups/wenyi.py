"""按文意判的字组（Sheldon 2026-11-30）：读 `config/near_groups/wenyi.json`。

这些组刻形分不开、人看图也判不了，不进人工看图页，改由大模型按文意判（CV3 统一负责），拿不准的才交人。
manager 出人工页（`review_pages/layering.py`）等下游读这里，不再各写一份字表。

    from open_guji_cv.groups import wenyi
    wenyi.groups()        # {"jys": ("己","已","巳"), "ry": ("日","曰"), "wm": ("未","末")}
    wenyi.chars()         # frozenset("己已巳日曰未末")
    wenyi.is_wenyi("曰")  # True

本模块与 `wenyi.json` 不在任何 Step 的 `code_deps` 里，改动不让产物过期。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..cv_root import cv_root


def _path() -> Path:
    return cv_root() / "config" / "near_groups" / "wenyi.json"


@lru_cache(maxsize=4)
def _load(path: str) -> dict[str, tuple[str, ...]]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return {g: tuple(v["chars"]) for g, v in d["groups"].items()}


def groups(path: str | Path | None = None) -> dict[str, tuple[str, ...]]:
    """组 id → 成员字。"""
    return dict(_load(str(path or _path())))


def chars(path: str | Path | None = None) -> frozenset[str]:
    """所有按文意判的字。"""
    return frozenset(c for cs in groups(path).values() for c in cs)


def is_wenyi(ch: str, path: str | Path | None = None) -> bool:
    return ch in chars(path)
