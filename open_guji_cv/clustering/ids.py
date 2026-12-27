"""全局字符实例 ID：{book}:{page}:{col}:{idx}

- page 是页面文件 stem（拆分半页后如 "1_right"），不允许包含 ":"
- col  是 Phase 2 列编号（从右到左，1 起）
- idx  是 Phase 3 cell 的 index（char 与 empty 共享的编号序列）

(page, col, idx) 的排序即阅读顺序：col 升序 = 从右到左，idx 升序 = 从上到下。
"""

from __future__ import annotations

import re
from typing import NamedTuple

_SEP = ":"


class CharId(NamedTuple):
    book: str
    page: str
    col: int
    idx: int

    def __str__(self) -> str:
        return make_id(self.book, self.page, self.col, self.idx)


def make_id(book: str, page: str, col: int, idx: int) -> str:
    for part in (book, page):
        if _SEP in part:
            raise ValueError(f"ID 组成部分不允许包含 '{_SEP}': {part!r}")
    return f"{book}{_SEP}{page}{_SEP}{col}{_SEP}{idx}"


def parse_id(s: str) -> CharId:
    parts = s.split(_SEP)
    if len(parts) != 4:
        raise ValueError(f"非法字符实例 ID: {s!r}")
    book, page, col, idx = parts
    return CharId(book, page, int(col), int(idx))


_NUM_RE = re.compile(r"\d+")


def _page_sort_key(page: str) -> tuple:
    """页面 stem 排序：优先按其中最后一个数字，再按字面。

    "2" < "10"；"1_right" < "1_left"（同页时保持字面序——右半页文件名
    由 s5_split 产出为 _right/_left，字面序恰好 right < left 不成立，
    因此对 _left/_right 后缀做显式排序：right(阅读在前) < left）。
    """
    nums = _NUM_RE.findall(page)
    num = int(nums[-1]) if nums else -1
    # 筒子页阅读顺序：右半页在前
    if page.endswith("_right"):
        side = 0
    elif page.endswith("_left"):
        side = 1
    else:
        side = 0
    return (num, side, page)


def reading_order_key(cid: CharId, col_rank: dict[int, int] | None = None) -> tuple:
    """阅读顺序排序键：页 → 列（从右到左=编号升序）→ 列内从上到下。

    半文半表页传 ``col_rank``（该页 ``page_col_rank`` 的结果）按版面位置排；不传＝按列号（旧行为，
    正文页与纯表格页够用，结果逐位不变）。"""
    col = cid.col if col_rank is None else col_rank.get(cid.col, cid.col)
    return (_page_sort_key(cid.page), col, cid.idx)


# ── 表格页列号（≥1000000）与半文半表页读序 ─────────────────────────────
from ..core.table_cols import TABLE_COL_BASE, is_table_col, strip_at, table_band_key, table_col_parts  # noqa: E402,F401


def order_columns(cols, col_x=None, strip_x=None) -> list[int]:
    """一页内的列按阅读顺序排（右→左；表内 竖栏→横栏→短行）。

    半文半表页的先后按版面位置定、不按列号大小（table_cells.md）：正文列用 ``col_x[col]``、
    表格的竖栏用 ``strip_x[竖栏键]``（`core.table_cols.table_band_key`：块×100＋表格行），都是页上横向位置（右上原点 x_tr，小＝靠右＝先读，如列框右沿）。
    没有表格列的页（所有正文页）一律按列号升序，与旧行为逐位相同，不看坐标。
    有表格列但缺坐标时退回「正文列在前、表格列在后」（旧行为），不报错；调用方要按位置排就传坐标。
    """
    cols = list(cols)
    if not any(is_table_col(c) for c in cols):
        return sorted(cols)
    col_x, strip_x = col_x or {}, strip_x or {}

    def pos(c: int):
        if is_table_col(c):
            return strip_x.get(table_band_key(c))
        return col_x.get(c)

    if any(pos(c) is None for c in cols):
        return sorted(cols)          # 缺坐标：数值序＝正文在前（旧行为）
    return sorted(cols, key=lambda c: (pos(c), c))


def page_col_rank(cols, col_x=None, strip_x=None) -> dict[int, int]:
    """一页的列 → 读序名次（0 起）；传给 ``reading_order_key(cid, col_rank)``。"""
    return {c: i for i, c in enumerate(order_columns(cols, col_x, strip_x))}


def strip_x_from_grid(table_grid: dict) -> dict[int, float]:
    """table_grid 产物 → {竖栏键: 带右沿 x_tr}（右上原点，小＝靠右；键＝块×100＋表格行，见 `core.table_cols`）。
    右沿＝两条竖线 a 的较小者（a 是竖线在 yc 处的 x_tr）。正文带不是表格的竖栏，不收。"""
    vl = table_grid.get("vlines") or []
    out: dict[int, float] = {}
    for s in table_grid.get("strips") or []:
        if s.get("kind") == "body":
            continue
        ia, ib = s.get("ia"), s.get("ib")
        if ia is not None and ib is not None and 0 <= ia < len(vl) and 0 <= ib < len(vl):
            tab, row = strip_at(s)
            out[tab * 100 + row] = float(min(vl[ia]["a"], vl[ib]["a"]))
    return out
