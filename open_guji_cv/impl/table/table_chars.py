"""表格页适配器（合成列方案，第二期）：`table_cells` → 识字能读的 `PageChars` 与字块图。

缺省不被任何步骤调用（没接线）；产物与指纹不变。设计与字段约定见 doc/formats/table_cells.md 第 5、5a 节：
- 每个有字的短行合成一列，列号 `col_id`（`core.table_cols`：块、表格行、表格列、短行，全整数；空格也占号），列内自上而下 `slot_id`；
- 字块键 `p{页:04d}c{col_id}s{slot_id}`（同 `core.spec.cell_key`），图块＝原图按 `box`（右上原点）裁出的灰度图，
  写进 `char_patch` 缓存由调用方做（本模块只返回 {键: 图}，不碰缓存）；
- 页级 `strip_x`（键＝块×100＋表格行，值＝带右沿，右上原点）写进 `PageChars.strip_x`；正文列框右沿 `col_x` 由合并方（半文半表页）传入；
- 小注字 `step3_kind`＝`jiazhu_solo`（单行注），正文 `char`；格内空行没有字，不出列，只记在 `table_layout`；
- `touch`／`cross` 进 CharRec.flags（`table_touch`／`table_cross`），弱线格记 `table_weak_cell`。
不清边：格线贴字的清边等「清边误删横画」修好后另做，现在字块是原图裁块，线残留照旧。
"""
from __future__ import annotations

import numpy as np

from ...clustering.ids import strip_x_from_grid
from ...core.anchor import crop_patch
from ...core.spec import cell_key
from ...products.kinds.chars import CharRec, ColumnChars, PageChars
from .pinned import CellPin, apply_pins
from .table_cut import TableCut, TableCutParams, cut_table


def table_page_chars(book_id: str, page: int, gray: np.ndarray, grid: dict | None,
                     p: TableCutParams | None = None, col_x: dict | None = None,
                     pins: dict[tuple[int, int, int], CellPin] | None = None) -> tuple[PageChars, dict[str, np.ndarray], TableCut] | None:
    """整页 → (PageChars 只含表格合成列, {patch_key: 灰度字块图}, 切字结果：短行和空行写 `table_layout` 用)。`grid` 为空或带 error 返回 None（这页照旧整页跳过）。"""
    if not grid or grid.get("error") or not grid.get("strips"):
        return None
    from ..free.free_blocks import ink_mask
    ink = ink_mask(gray)
    cut = cut_table(gray, grid, p, ink=ink)
    H, W = gray.shape[:2]
    if pins:
        apply_pins(cut, pins, W, H)                                   # 人裁钉住的格：切分和字听钉的，重跑不变
    by_col: dict[int, list[CharRec]] = {}
    patches: dict[str, np.ndarray] = {}
    for cell in cut.cells:
        for ch in cell.chars:
            x0, y0, x1, y1 = (float(v) for v in ch.box)
            key = cell_key(page, ch.col_id, ch.slot_id)
            patch = crop_patch(gray, (x0, y0, x1, y1))
            if getattr(patch, "size", 0) == 0:
                continue
            patches[key] = patch
            ix0, ix1 = int(W - 1 - x1), int(W - 1 - x0)               # 右上原点 → 左上原点列范围
            sub = ink[max(0, int(y0)):int(y1), max(0, ix0):ix1 + 1]
            flags = ["table"] + (["table_pin"] if cell.pin else []) + (["table_touch"] if ch.touch else []) + (["table_cross"] if ch.cross else []) \
                + (["table_weak_cell"] if cell.weak else [])
            by_col.setdefault(ch.col_id, []).append(CharRec(
                id=f"{book_id}:{page}:{ch.col_id}:{ch.slot_id}", slot=ch.slot_id, pos=ch.slot_id, idx=ch.slot_id - 1,
                cell_type="char", step3_kind="jiazhu_solo" if ch.note else "char", bbox_col=(x0, y0, x1, y1), bbox_page=(x0, y0, x1, y1),
                ink_ratio=float(sub.mean()) if sub.size else 0.0, height=y1 - y0, width=x1 - x0,
                flags=flags, patch_key=key, sig=getattr(ch, "sig", None)))
    cols = [ColumnChars(col=c, ok=True, n_instances=len(rs), chars=sorted(rs, key=lambda r: r.slot))
            for c, rs in sorted(by_col.items())]
    return PageChars(page=page, columns=cols, col_x={str(k): float(v) for k, v in (col_x or {}).items()},
                     strip_x={str(k): v for k, v in strip_x_from_grid(grid).items()}), patches, cut
