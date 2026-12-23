"""表格页整数列号（≥100000）的编码常量与拆解；core 层，clustering／impl／steps 共用，不依赖 impl。

编码：100000 + 带×10000 + 行×100 + 格内列（doc/formats/table_cells.md）；造号在 impl/table/table_cut.table_col_id。"""
TABLE_COL_BASE = 100000


def is_table_col(col: int) -> bool:
    return col >= TABLE_COL_BASE


def table_col_parts(col: int) -> tuple[int, int, int]:
    """表格列号 → (带, 行, 格内列)。"""
    if not is_table_col(col):
        raise ValueError(f"不是表格列号: {col}")
    n = col - TABLE_COL_BASE
    return n // 10000, (n // 100) % 100, n % 100
