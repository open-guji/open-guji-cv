"""按文意判的字组（Sheldon 2026-11-30）：读 `config/near_groups/wenyi.json`。

这些组刻形分不开、人看图也判不了，不进人工看图页，改由大模型按文意判（CV3 统一负责），拿不准的才交人。
manager 出人工页（`review_pages/layering.py`）等下游读这里，不再各写一份字表。

    from open_guji_cv.groups import wenyi
    wenyi.groups()        # {"jys": ("己","已","巳"), "ry": ("日","曰"), "wm": ("未","末")}
    wenyi.chars()         # frozenset("己已巳日曰未末")
    wenyi.is_wenyi("曰")  # True
    wenyi.uncertain("jys")   # "llm_majority"：拿不准也不出人工页，多数票定、低置信
    wenyi.no_human_groups()  # frozenset({"jys"})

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


UNCERTAIN = ("human", "llm_majority")


@lru_cache(maxsize=4)
def _uncertain(path: str) -> dict[str, str]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for g, v in d["groups"].items():
        u = v.get("uncertain", "human")
        if u not in UNCERTAIN:
            raise ValueError(f"wenyi.json 组 {g} 的 uncertain={u!r}，只认 {UNCERTAIN}")
        out[g] = u
    return out


def uncertain(group: str, path: str | Path | None = None) -> str:
    """LLM 拿不准的格去哪：human＝出人工页；llm_majority＝不出人工页，多数票定、低置信、不进金标评测。"""
    return _uncertain(str(path or _path()))[group]


def no_human_groups(path: str | Path | None = None) -> frozenset[str]:
    """拿不准也一律不出人工页的组（Sheldon 11-30：己已巳）。"""
    return frozenset(g for g, u in _uncertain(str(path or _path())).items() if u == "llm_majority")
