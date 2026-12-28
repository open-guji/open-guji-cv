"""第四步按读序排「列」的唯一入口（表格页列号 ≥1000000 之后，不能再直接 `sorted(cols, key=col)`）。

没有表格列的页（所有正文页）＝按列号升序，与旧写法逐位相同；有表格列（半文半表页）时按
`clustering.ids.page_col_rank` 的版面位置序排，调用方能给坐标（`col_x`／`strip_x`，右上原点 x_tr）就传，
不给退回「正文列在前、表格列在后」（旧行为）。"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Iterable

from .ids import page_col_rank
from ..core.table_cols import is_table_col


#: 本页的列位置（`PageChars.col_x`／`strip_x`，doc/formats/table_cells.md 5a）：(正文列号→x_tr, 竖栏键→x_tr)；
#: 页级入口（`page_pos`）设、`sort_cols`／`last_col` 没传坐标时读。没设（正文页、纯表格页、没有字段）＝None，行为同旧。
_PAGE_POS: ContextVar[tuple[dict[int, float], dict[int, float]] | None] = ContextVar("col_order_page_pos", default=None)


def pos_of(page_chars: Any) -> tuple[dict[int, float], dict[int, float]] | None:
    """`PageChars`（`char_index`，或 None）→ (col_x, strip_x)，键转 int；两个都空（字段缺失）返回 None。"""
    if page_chars is None:
        return None
    cx = {int(k): float(v) for k, v in (getattr(page_chars, "col_x", None) or {}).items()}
    sx = {int(k): float(v) for k, v in (getattr(page_chars, "strip_x", None) or {}).items()}
    return (cx, sx) if (cx or sx) else None


@contextmanager
def page_pos(page_chars: Any):
    """这一页里的 `sort_cols`／`last_col` 按 `page_chars` 的列位置排半文半表页；没有字段不改任何行为。"""
    pos = pos_of(page_chars)
    if pos is None:
        yield
        return
    tok = _PAGE_POS.set(pos)
    try:
        yield
    finally:
        _PAGE_POS.reset(tok)


def _coords(col_x, strip_x):
    if col_x is None and strip_x is None:
        pos = _PAGE_POS.get()
        if pos is not None:
            return pos
    return col_x, strip_x


def _num(c: Any) -> int:
    return c["col"] if isinstance(c, dict) else c.col


def sort_cols(cols: Iterable[Any], key: Callable[[Any], int] = _num, col_x=None, strip_x=None) -> list:
    """列对象（有 `.col` 或 `["col"]`，或 `key` 取列号）→ 读序列表（稳定排序）。"""
    cols = list(cols)
    if not any(is_table_col(key(c)) for c in cols):
        return sorted(cols, key=key)
    col_x, strip_x = _coords(col_x, strip_x)
    rk = page_col_rank([key(c) for c in cols], col_x, strip_x)
    return sorted(cols, key=lambda c: rk[key(c)])


def last_col(cols: Iterable[Any], key: Callable[[Any], int] = _num, col_x=None, strip_x=None):
    """读序最后一列（无列返回 None）；没有表格列时与 `max(cols, key=列号)` 同一个对象。"""
    cols = list(cols)
    if not cols:
        return None
    if not any(is_table_col(key(c)) for c in cols):
        return max(cols, key=key)
    return sort_cols(cols, key, col_x, strip_x)[-1]
