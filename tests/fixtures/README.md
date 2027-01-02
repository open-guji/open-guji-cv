# tests/fixtures —— 冻结的测试数据

这里的东西是**测试的输入常量**，跟代码里的魔数同级。改它等于改所有用到它的
测试的前提，所以：

> **默认不动。** 要新形态就新加一份，别改现有的。

## 为什么要有（2026-09-20）

在这之前，测试直接读三种**活数据**：隔壁测试集仓 `../open-guji-dataset`、
某本书的工作区（`GUJI_WORKSPACE` 下的原图/产物/缓存/字形库）、以及引擎仓里
跟着跑批变的 `output/` `corpus/` `data/`。于是：

- 跑一次批、导一次金标，测试就红——它断言的是「当下产物长什么样」，不是代码行为；
- 换台机器（云端、CI）数据不在，整条 `skip`——94 条静默跳过，绿得毫无意义。

口径改成：**测试只依赖本仓库，且只依赖 `tests/` 下这份冻结数据。**
单元测试自己在测试文件里造数据；确实要真图像的少数集成测试用这里的样本。

## 内容

```
workspace/                 一个最小的工作区（布局同 core/workspace.py 那张图）
  books/keben.yaml         刻本半页，八列二十一字，配着下面三张真页
  books/folio.yaml         筒子页刻本（只有册属性，没配图）
  books/modern.yaml        现代印刷竖排（frame: none，列数由探测给，没配图）
  raw/keben/{1,2,3}.png    **真扫描页**，从 data/book1 复制（四庫全書簡明目錄，
                           黑白、已剪切半页、双层版框有界行、八列二十一字）
  corpus/reference.txt     17 KB 小语料，从 corpus/ 复制
symbol_shape/              「凵」「𠙴」两格真书影二值图（康熙 05:8:2:1、05:73:3:20a，缩到长边 160）：不许判成断口圈 ○
colend/                    列端(Step2 上/下端版框)回归 fixture:vol02 B 批 231 端的整列 1-bit 图 + 冻结档位 + 人判
                           (≈2.5 MB,2026-10-11,Esme;见 colend/README.md)。`cut/test_colend_fixture.py` 钉行为
inner_gap/R002_sj_r64.json  字内落缝（seg check inner_gap）回归：史記 r64 main 18 列的行墨（逐行墨宽，行程编码）、格、格态
                           与该报的格线（240 KB，2026-11-14，A22；史記台账 R002）。`seg/test_seg_screen.py` 钉行为
yolo_tool/001_project_p0.json
                           yolo_tool 真实工程文件（open-guji/yolo_tool `15c5f88`
                           pdfs_demo/diff/001_project.json）的第 0 页，51 KB；
                           guji-manager `tests/from_cv/test_guji_page_yolo.py` 的往返一致性输入（2026-10-02）
cutline/                   Step3 切线回归：vol02 A 批 196 条切线金标涉及的 178 列 1-bit 列图 + manifest
                           (≈2.3 MB,2026-10-11;见 cutline/README.md)。`cut/test_cutline_fixture.py` 钉行为
slot_mask/split_chars.json 殿本 vol04 三列真实行投影与格位（28 KB，2026-10-19）；合成投影复现不出劈字，
                           冻住一维投影。`impl/test_row_boundaries_slot_mask.py` 用
zy/vol28_170_5_7_yu.png    殿本 vol28:170:5:7「于」字块一张（8 KB）；`groups/test_groups_long_tail.py` 的
                           zy 组笔画判法回归
ink_center/                全上古文两张真页（灰度 PNG，≈1.4 MB，2026-12-22，CV1）：001 p137（淡界行、旧线穿字心，col_ink_recenter 触发且变好）、
                           023 p113（疏墨正文页，不触发）。`layout/test_ink_center_pages.py` 开/关各跑 border_detect 钉行为
jiazhu_sgz05/05_41.png     三国志 05 第 41 页真页（文渊阁本，八列、夹注列多；灰度 PNG，192 KB，2026-12-26，CV2；来源中心库页表 rev 取当日）。
                           `cut/test_alt_cells_first_default_e2e.py` 从原图跑 Step1–4（第二种版式），与 keben 样页各一份
pua/glyph_pending_codes.json
                           私用码待收字登记表（5 KB，2026-12-07 从 research/a24/pua_src/ 同名文件 @89941bc 原样复制）；
                           `utils/test_glyph_pending_codes.py` 的格式守卫输入
```

整个目录约 5.8 MB（2026-12-07 量）；2026-12-22 加 `ink_center/` 后约 8.7 MB，守卫上限 8→10 MB。

为什么复制而不是直接指 `data/` 和 `corpus/`：那两个是生产数据，会换批、会
重建；测试数据跟着它们变，就又回到「数据一变测试就红」。复制过来的 `workspace/` 约 0.45 MB，
换来的是这批测试十年不动。

`keben.yaml` 里的 `bottom_gap: 188.0` / `period_prior: 56.0` 是拿这三张图实测的
（`find_horizontal_border` 逐页量下版框，页高减下框 y 取中位；版框内高 ÷ 21 字），
不是抄别的书的——换书必须重标，见 `core/book.py` 对应字段的注释。

## 怎么用

`tests/conftest.py` 里的 fixture，别自己拼路径：

| fixture | 给你什么 |
|---|---|
| `ws` | 一个**可写**的隔离工作区（这份 fixture 复制进 tmp），`GUJI_WORKSPACE` 已指好 |
| `keben_book` | `load_book("keben")` |
| `fixture_page` / `fixture_page_path` | 冻结样页 1 的灰度图 / 路径（**只读**） |

没有 fixture 覆盖到的，就在测试文件里自己造——产物都是 pydantic 模型，
`Borders(...)`、`PageCells(...)` 直接构造，不要去扫 `products/` 看碰巧有什么。

`tests/guards/test_suite_hygiene.py` 会扫测试源码，拦住重新长出来的仓外依赖。
