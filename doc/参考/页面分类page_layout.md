# 页面分类与版面参数 `page_layout`

用户 2027-01-01 定。设计：<https://claude.ai/artifact/G4keajj21Ri7va25NuTz2e>；改造计划：<https://claude.ai/artifact/56uiJ93numosBbzhBLTgmw>。
代码：`core/page_layout.py`（解析、叠加）、`core/page_layout_compat.py`（旧写法互译、编译、接入）。

## 两层分类

- 页类 `class`：cover、label、colophon、body、custom（取代 uncertain）。缺省 body。cover／label／colophon／custom 缺省不切。
- 预设 `preset`（body 下）：default、blank、roster、toc、table、edict、juanshou、juanti、guanxian；书可在 `page_layout.presets` 里加，可 `extends`。
- 参数：见 `page_layout.PARAMS`（frame、banxin、box、splits、tree、align、cols、pitch、ruled、rows、tiers、fmt、note、marks、taitou、col_kind、cut、layout_table、period_pull，编译开关 table、roster、juanti、guanxian、column_grid）。

## 写法

```yaml
page_layout:
  presets: {jianzi: {extends: default, fmt: mixed, cols: 10, rows: 13}}   # 组层／书层／册层都能写
  default: {frame: single}                                                 # 不许写会编译成按页参数的键
  pages:                                                                   # 只许写在册 yaml／运行覆盖
    "1-2": cover
    "8-10": {preset: table}            # 按表格切：册版式自动换 grid_table
    "11": {preset: table, cut: off}    # 表格页但整页跳过（旧写法 page_kinds.table 的行为）
    "21": {preset: guanxian, roster: "on"}
    "30": {cols: 10, rows: 14, columns: {"1-3": table, "9": banxin}}
```

叠加：代码缺省 → 各层 default（低 → 高）→ 各层 pages 命中本页的条目（层低的先，同层区间宽的先）。每条先套预设再套直接写的参数；映射（note、marks）逐项合并，别的整个替换，列表可写 `{"+": […], "-": […]}`，写 null 清空。块继承页，列继承块。

## 编译成什么

| page_layout | 各步参数 |
|---|---|
| class cover／body（写明的） | border_detect_gate.cover_pages／body_pages |
| table、juanti、guanxian on | border_detect_gate.table_pages／juanti_pages／guanxian_pages |
| table on 且 cut on | 另把册版式换成 grid_table（表格三步随版式开）；一册里表格页要么都切要么都不切 |
| 列级 col_kind: table | column_gate.table_cols；只在册写了 `layout: grid_table` 时按表格切，否则照旧跳过（旧写法的 13 册都是跳过） |
| roster on、layout_table off | row_segment.roster_pages／layout_off_pages |
| period_pull off | column_geometry.juanshou_pages |
| column_grid on | border_detect.column_grid_pages |
| 页级 cols（有格网） | 五步 expected_cols_pages |
| 页级 rows | chars_per_line_pages |
| 列级 col_kind table／roster／banxin／body | column_gate.table_cols／row_segment.roster_cols／border_detect.col_kind_pages |
| 自由版式的 cols、pitch、blocks、splits、tree、align、box、cut off | layout_hints |

旧写法加载时不改写；新旧同页同项不同报错。这些字段都按页进指纹（`core/page_params.py`；layout_hints 见 `engine.PER_PAGE_BOOK_DEPS`），页号写法不影响指纹。

## 查看与核对

- `guji-cv book migrate <册> [--apply]`：把这册旧写法改写成 page_layout；改写前后合并出的各步参数、版式、layout_hints、按页字数逐项比，不同就不写；`--apply` 先留原件 `<册>.yaml.bak-page_layout`、写后读回，不同就还原。yaml 注释会丢。有 layout_hints 的册真写要加 `--fp-migrated`（见下）。
- `guji-cv book show <册> --page N`：这一页每项的值和来自哪层（旧写法也翻过来），有产物时带自动页型（`page_layout.classify`）。
- `python scripts/page_layout_roundtrip.py <书仓>…`：旧写法 → page_layout → 各步参数来回逐字段比。
- `python scripts/page_layout_fp_check.py <书仓>/books/<册>.yaml`：一册改写成 page_layout 后比各步指纹。
- **改写自由版式册的配置前**，先在旧写法下对现有产物跑一次 `guji-cv fp-migrate`，把 manifest 改成新口径并存回（CV0 01-02）：旧口径只认整表原样，改写后没迁过的产物会整册报 block_detect 过期。

## 步里读新参数（第 6 步接口）

fmt、tiers、note、marks、taitou 这类没有旧字段的参数不编译，步自己读：

```python
r = ctx.book.page_layout_at(page)          # 册没写 page_layout → None
fmt = r["fmt"] if r else None              # 也看 r.blocks[i]、r.columns[c]
```

读了哪几项就在该步 `StepSpec.page_layout_keys=("fmt", "note")` 声明：本页（或其块、列）写明了这些项才进按页指纹，没写的页、没写 page_layout 的册指纹逐位不变。现在还没有步声明（怎么用来切分归切分那条线）。

## 还没做

- 分块类参数（blocks、pitch…）在有格网版式里报错。
- 表格三步的开关还是整表进 border_detect_gate 参数：开了表格切的册闸一步会整册重跑一次（正文页产物同字节）。
