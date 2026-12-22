"""第四步按读序排「列」的唯一入口（表格页列号 ≥100000 之后，不能再直接 `sorted(cols, key=col)`）。

没有表格列的页（所有正文页）＝按列号升序，与旧写法逐位相同；有表格列（半文半表页）时按
`clustering.ids.page_col_rank` 的版面位置序排，调用方能给坐标（`col_x`／`strip_x`，右上原点 x_tr）就传，
不给退回「正文列在前、表格列在后」（旧行为）。"""
from __future__ import annotations

from typing import Any, Callable, Iterable

from .ids import page_col_rank
from ..core.table_cols import is_table_col


def _num(c: Any) -> int:
    return c["col"] if isinstance(c, dict) else c.col


def sort_cols(cols: Iterable[Any], key: Callable[[Any], int] = _num, col_x=None, strip_x=None) -> list:
    """列对象（有 `.col` 或 `["col"]`，或 `key` 取列号）→ 读序列表（稳定排序）。"""
    cols = list(cols)
    if not any(is_table_col(key(c)) for c in cols):
        return sorted(cols, key=key)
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
