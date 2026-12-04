"""共用原语库（2026-10-30，Sheldon 定）：只看图、量东西的纯函数，不认识任何一套书。

规矩：
- 原语的参数一律写在函数签名上（关键字参数带缺省），不读模块级业务魔数；
- **只加不改**：要换行为就加新函数或新关键字参数（缺省保持旧行为）；真要修原语的 bug，
  所有套书的样页都要对比，每个变化点名；
- 每个原语有自造数据的单测；
- 本包不许 import `books`（`tests/guards/test_architecture.py` 守着）。

进这里的标准：两套书以上在用，或明显是通用的看图操作。只有一套书用的留在 `books/<套书>/` 里。
设计见《切分模块化：共用原语库＋每套书自管切分》（Claude Doc）。

## 已有的原语（第 3 步逐组抽进来，一组一个 PR）
- `seam`：最省墨走缝、缝上墨量、缝外抹白；一行字自己的横格线 `fit_row_cuts`（写本雙行小注两行各切）；
- `cut_select`：U-Net 切点裁判与引导缝（自带权重指纹，缺 torch 时退回旧规则）；
- `frame_types`：边框结果的数据类型（右上原点的横线、竖线、抬头框、整页结果）；
- `lines`：投影找峰（半高宽匹配度）、位置＋角度联合搜一条直线、整页找竖线与上下框线（原 `utils/peak_line_search`
  的前半）；
- `grid`：网格模式，列数已知、列距均匀时逐槽验线、缺槽插值（原 `utils/peak_line_search` 的后半，北行日錄与殿本都用）；
- `polyline`：界行按弯度拟直线或三段折线（原 `utils/border_geometry` 的一段）；
- `warp`：单列射影矫正与列窗口；`profile`：列图投影、去噪、找文字带（原 `utils/column_projection` 的两段）；
- `locate_gutter`：找书口（命令行用）；
- `columns`：列宽均匀约束——`ColumnSpec`（各书 `columns:` 配置）、`check_columns`（出带检查）、`fit_columns`（候选线里 DP 挑一串列宽全在带里的线）与墨投影／界行残段／细峰／空白中点证据（2026-11-03，见 doc/design/列宽均匀约束.md）。
- `rules`：剥长直线（界行、版框横线）`strip_long_rules`——写本连笔加贯穿整列的界行，不剥连通块分析全错；
  史記 patch_clean、史記快筛、cv `eval/seg_screen` 原先各抄一份（2026-11-12 A22《切分三方向》第 6 步收进来）。
- `seam.cut_cost_profile`：墨块切割量——水平线放在每一行会把多少连通墨块劈开（较小一截的墨量和）；等距格网补挪格线
  （`row_segment.snap_cut`）与史記「格线切字」检测共用（2026-11-13，A22）。
"""
