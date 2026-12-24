"""free 版式（`layout: free`）按列钉字界的读口（格式见 `impl/free/free_pin`）。

钉子和 row_segment 的整列钉同一分片 `char-segmentation/manual-cells`、同样的卡片 id `book:page:col`，区别是 `expected.layout == "free"`；
为了过 `lookup.check_manual_cells` 的通用格式检查，每格另写占位 `x0: 0, x1: 1`（free 版式的横向取列的左右缝，不读 x）。
`cell_cut.col_pins` 开着时 cell_cut 读它；裁决不进指纹，改了钉子要从 cell_cut 重跑涉及页。
"""
from __future__ import annotations

import sys

from ..impl.free.free_pin import check_free_cells
from .lookup import MANUAL_CELLS_SHARD, _manual_items_lenient


def resolved_free_pins(book: str) -> dict[tuple[int, int], list[dict]]:
    """`(page, col) → [{slot, sub, kind, y0, y1}, …]`（页面 y）。格式不对的钉子在 stderr 报一行、这一列不生效（照旧由算法切）。"""
    from ..gold.store import verdict_store
    out: dict[tuple[int, int], list[dict]] = {}
    store = verdict_store()
    try:
        items = store.list(MANUAL_CELLS_SHARD, legacy=False)
    except Exception:  # noqa: BLE001
        items = _manual_items_lenient(store.items_path(MANUAL_CELLS_SHARD))
    grid = 0
    for it in items:
        if it.status != "active" or str(it.anchor.book) != book:
            continue
        if it.expected.get("layout") != "free":
            grid += 1
            continue
        cells = it.expected.get("cells")
        bad = check_free_cells(cells)
        if it.anchor.page is None or it.anchor.col is None or bad:
            print(f"⚠️ free 钉 {it.id}：{'没有页／列' if not bad else '；'.join(bad[:3])}，这一列不生效", file=sys.stderr)
            continue
        out[(it.anchor.page, it.anchor.col)] = cells
    if grid:
        print(f"⚠️ free 钉读口 {book}：跳过 {grid} 条没标 layout=free 的整列钉（列图坐标，free 链不读）", file=sys.stderr)
    return out

