# -*- coding: utf-8 -*-
"""格位的子列（`sub`）口径：唯一一处定义（2026-12-11，CV0，doc/design/夹注嵌套小注坐标.md）。

子列是 0–2 个 `a`／`b` 字母，从外往里：`a`／`b` 是双行夹注的右／左行；`ba` 是外层左行里再夹的双行小注的右行。
解析格位的正则一律拼 `SUB_RE`，不要再各写一份 `[ab]?`。判左右取**最后一个**字母（`lane_of`），判在哪一层看长度（`depth`）。
"""
from __future__ import annotations

import re

#: 子列的正则片段（不带分组）：空、`a`、`b`、`aa`、`ab`、`ba`、`bb`。
SUB_RE = "[ab]{0,2}"
#: 子列最多几层（正文→夹注→嵌套小注）。真遇到第三层再改这里和 SUB_RE。
MAX_DEPTH = 2


#: 格号末段（`5`、`-1`、`5b`、`5ba`）：数字＋子列。
SLOT_TAIL_RE = re.compile(rf"(-?\d+)({SUB_RE})")


def split_slot(tail: str | None) -> tuple[int, str] | None:
    """格号末段拆成 `(数字, 子列)`：`"5ba"` → `(5, "ba")`，`"5"` → `(5, "")`；认不出返回 None。

    各处别再写 `tail[-1] in "ab"` / `rstrip("ab")` 之类单字母口径（嵌套小注 `ba`／`bb` 会被拆成 `5b`＋`a`）。
    """
    m = SLOT_TAIL_RE.fullmatch(tail or "")
    return (int(m.group(1)), m.group(2)) if m else None


def depth(sub: str | None) -> int:
    """0＝正文（或單行小注），1＝夹注，2＝夹注里的嵌套小注。"""
    return len(sub or "")


def lane_of(sub: str | None) -> str:
    """最里一层的左右：`"a"`、`"b"`，正文为 `""`。"""
    return (sub or "")[-1:]


def parent_of(sub: str | None) -> str:
    """外一层的子列：`"ba"` → `"b"`，`"a"` → `""`。"""
    return (sub or "")[:-1]


def valid_sub(sub: str | None) -> bool:
    s = sub or ""
    return len(s) <= MAX_DEPTH and all(ch in "ab" for ch in s)


def jiazhu_kind(sub: str | None) -> str | None:
    """有子列的格该是哪种 kind（按最里一层）；没有子列返回 None。"""
    ln = lane_of(sub)
    return {"a": "jiazhu_a", "b": "jiazhu_b"}.get(ln)
