"""表格页整数列号的编码、拆解与判断；core 层，clustering／impl／steps 共用，不依赖 impl。

编码（同 guji-format char v0.9，doc/formats/table_cells.md §2）：`块×1000000 + 表格行×10000 + 表格列×100 + 短行`，四个数都从 1 数。
表格行＝竖栏（右→左），表格列＝横栏（上→下），短行＝格内一竖行字（右→左）。空格也占号：号只看格在表里的位置，不看有没有字。
正文列号是 1、2、3…，不到 `TABLE_COL_BASE`。"""
TABLE_COL_BASE = 1_000_000


def is_table_col(col: int) -> bool:
    return col >= TABLE_COL_BASE


def table_col_id(tab: int, row: int, tier: int, line: int) -> int:
    """（块，表格行，表格列，短行）→ 列号。块只有一位、其余两位，溢出会撞号，直接报错而不是静默错号。"""
    if not (1 <= tab <= 9 and 1 <= row <= 99 and 1 <= tier <= 99 and 1 <= line <= 99):
        raise ValueError(f"表格列号溢出：块{tab} 表格行{row} 表格列{tier} 短行{line}")
    return tab * TABLE_COL_BASE + row * 10_000 + tier * 100 + line


def table_col_parts(col: int) -> tuple[int, int, int, int]:
    """表格列号 → (块, 表格行, 表格列, 短行)。"""
    if not is_table_col(col):
        raise ValueError(f"不是表格列号: {col}")
    return col // TABLE_COL_BASE, col // 10_000 % 100, col // 100 % 100, col % 100


def table_band_key(col: int) -> int:
    """表格列号 → 竖栏键 `块×100 + 表格行`（`PageChars.strip_x` 的键）。"""
    return col // 10_000


def strip_at(strip: dict) -> tuple[int, int]:
    """table_grid 的一条带 → (块, 表格行)。没写 `tab`／`row` 的（12-27 以前的产物）当一块表、按带号数。"""
    return int(strip.get("tab") or 1), int(strip.get("row") or int(strip["i"]) + 1)
