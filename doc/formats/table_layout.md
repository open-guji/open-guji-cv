# 表格页的表、线与单元格 `table_layout`（页级，2026-12-27 起）

一页里有几块表、各多少行列、线和单元格在哪。步骤 `table_chars` 产，由第 1 步的 `table_grid`（[table_grid.md](table_grid.md)）换写法而来，不另看图；代码 `impl/table/layout.py`，模型 `products/kinds/table_layout.py`。`table_chars` 缺省关，不在任何缺省管线。

表格行＝竖栏，从右往左数；表格列＝横栏，从上往下数。都从 1 数，**空格也占号**。坐标是右上原点（`x_tr = W−1−x`）。

```
{ page, image_size: [宽, 高],
  tables: [ { tab,                       # 本页第几块表，右→左
              box: [x0, y0, x1, y1],     # 外接框
              size: [表格行数, 表格列数],
              strips: [ { row, kind, tiers,          # 第几竖栏；table＝有横线，band＝整条当一格；分成几格
                          sides: [{a, b, yc, seen}, …],            # 右、左两条边线：x_tr = a + b·(y − yc)
                          hlines: [{a, b, xc, xr, score, interp}, …] } ],   # 内部横线，自上而下：y = a + b·(x_tr − xc)
              cells: [ { at: [表格行, 表格列], quad, kind, weak } ] } ] }
```

| 字段 | 意思 |
|---|---|
| `sides[].seen` | `false`＝图上没有这条线，按版框或点名范围补的 |
| `hlines[].score` | 本竖栏里沿线有墨的比例，0–1 |
| `hlines[].interp` | 本竖栏里没看清，按整页的线推的位置 |
| `cells[].quad` | 四角：右上、左上、左下、右下；线是斜的，不是正矩形 |
| `cells[].weak` | 上沿或下沿的线看得不清 |

- 没有表时只写 `page`。
- 同一块里各竖栏的横线条数相同；`band` 竖栏只有一格，`at` 写第 1 横栏，实际跨满全高。
- 格内短行、空行、合并格还没有做，等做的时候再加字段，现在不留空位。
- 列号怎么由 `tab`、`at` 编出来，见 [table_cells.md](table_cells.md) §2。
