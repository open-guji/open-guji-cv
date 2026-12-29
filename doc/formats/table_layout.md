# 表格页的表、线与单元格 `table_layout`（页级，2026-12-27 起）

一页里有几块表、各多少行列、线和单元格在哪、每格有几条短行。步骤 `table_chars` 产：线和单元格由第 1 步的 `table_grid`（[table_grid.md](table_grid.md)）换写法而来，短行由格内切字（`impl/table/table_cut.py`）给；代码 `impl/table/layout.py`，模型 `products/kinds/table_layout.py`。`table_chars` 缺省关，不在任何缺省管线。

表格行＝竖栏，从右往左数；表格列＝横栏，从上往下数。都从 1 数，**空格也占号**。坐标是右上原点（`x_tr = W−1−x`）。

```
{ page, image_size: [宽, 高],
  tables: [ { tab,                       # 本页第几块表，右→左
              box: [x0, y0, x1, y1],     # 外接框
              size: [表格行数, 表格列数],
              em,                        # 正文字身，像素
              strips: [ { row, kind, tiers,          # 第几竖栏；table＝有横线，band＝整条当一格；分成几格
                          sides: [{a, b, yc, seen}, …],            # 右、左两条边线：x_tr = a + b·(y − yc)
                          hlines: [{a, b, xc, xr, score, interp}, …],   # 内部横线，自上而下：y = a + b·(x_tr − xc)
                          pitch, stops: [短行号, …] } ],     # 行距（像素）；空行以后重新起头的短行号
              cells: [ { at: [表格行, 表格列], quad, kind, weak, gap_solo,
                         lines: [{line, n, kind, note_from?, seg?, dir?}, …] } ] } ] }
```

| 字段 | 意思 |
|---|---|
| `sides[].seen` | `false`＝图上没有这条线，按版框或点名范围补的 |
| `hlines[].score` | 本竖栏里沿线有墨的比例，0–1 |
| `hlines[].interp` | 本竖栏里没看清，按整页的线推的位置 |
| `cells[].quad` | 四角：右上、左上、左下、右下；线是斜的，不是正矩形 |
| `cells[].weak` | 上沿或下沿的线看得不清 |
| `lines[].line` | 短行号，从右往左，从 1；**空行也占号**，与七位列号末两位相同 |
| `lines[].n` | 字数；`0`＝空行。空行只记在这里，不进 `table_char_index`、`char_index` |
| `lines[].kind` | `main` 正文、`note` 注、`mixed` 一行里正文转注、`blank` 空行 |
| `lines[].note_from` | 只有 `mixed` 写：从第几个字起是注，从 1 |
| `lines[].seg` | 格内第几段，1 不写。`2`＝竖栏正中间的大字（侯者年表的年数、侯名），和两边小字不连读；对应 guji-format 字格的 `seg` |
| `lines[].dir` | `h`＝这一行横写，从右到左，`n` 是这一横行的字数；竖写不写。同一格里横写的行与别的短行不成一套，不参加空行编号 |
| `strips[].stops` | 标点层照它插制表符；没有空行是 `[]` |
| `cells[].gap_solo` | 有几处隔得像空行、但同栏没有别的格作证，没当空行，待人看；一般是 0 |

居中大字的短行号（2026-12-28 起，判官切法 `table_chars.judge`）：自成 `seg` 2，比同段小字高的排在前面，否则排在后面；短行号就是切字时排的读序；认出字以后要改的格记在 `table_order`（步骤 `table_order`，缺省关），短行号不变。旧切法（`judge` 写空）：中间这一条是空出来的，照位置排（「七年／正月／己酉／六／莊侯／吕馬／童元／年」，「六」是第 4 条）；小字从它上面或下面横穿过去的，排在最后。一格里小字分上下几排、各排横写的，每排一条 `dir: "h"` 的短行。

例：「周公／旦／（空三行）／初封／武王／弟」写成 8 条短行，`n` 依次 2、1、0、0、0、2、2、1，那一栏的 `stops` 是 `[6]`。没有字的格 `lines` 是 `[]`；最后一行后面的空白不记。

- 没有表时只写 `page`。
- 同一块里各竖栏的横线条数相同；`band` 竖栏只有一格，`at` 写第 1 横栏，实际跨满全高。
- 合并格还没有做，等做的时候再加字段，现在不留空位。
- 列号怎么由 `tab`、`at` 编出来，见 [table_cells.md](table_cells.md) §2。
