# 表格页字框 `table_cells`（草稿，CV2 2026-12-22，待 CV0／CV3／CV4／A30 定稿；步骤未接）

输入是 CV1 的 `table_grid`（见 `table_grid.md`），输出是每个表格页「格内切出的字框」。**本期只有算法模块 `open_guji_cv/impl/table/table_cut.py`，没有接任何步骤、没有改任何现有产物；缺省关，产物与指纹逐字节不变。**

## 1. 为什么单独一种页级产物
汉书是 grid 版式，layout 按书而不按页选；表页没有「列」，进不了 column_warp→…→row_segment／cell_shrink。cells、column_windows、column_image 各只有一个产出者。所以第一期不硬塞进 cells 链，而是自成一页级产物，下游（识别、回库）接法待 CV0 定。

## 2. 产物字段（kind `table_cells`，页级，缺省不出）
```
table_cells: {
  v: 1, image_size: [W,H],
  cells: [ { strip, r, kind:"cell"|"band", quad, weak,
             row,                       # 本带内「有字格」序号（从 1），无字格为 0
             chars: [ { key(tkey), col_id, slot_id, box, order, col, seq, touch, cross, fp } … ] } … ]
}
```
- **坐标右上原点**（`x_tr = W−1−x`），`box=[x0,y0,x1,y1]` 半开，同 `quad_page`。
- **下游字号仍是「页:列:序」全整数**（cv 里很多处写死 split(":") 和 int(第3、4段)：clustering/ids.py parse_id、feedback/anchor.py、eval/decide_bench/guards_check.py，manager closeout/anchors.py、opinions/schema.py、opinions/rules.py、swap/booktext.py 等，改不起）。编码：`col = 100000 + 带×10000 + 行×100 + 格内列序`，`slot = 列内自上而下序`。带 0–8、行 1–99、格内列 1–99，超了 `table_col_id` 直接抛错，不静默错号；正文列号远小于 100000，不撞。行＝本带内「有字格」序号，不取 `cells.r`，线位小变、空格多一条少一条假线不动号。
- **`tkey`**（展示用，不进下游）：`t带.行-列.序`，例 `t0.3-2.1`＝带0、第3个有字格、格内右起第2短列、列内第1字。代码里字段名 `key`。u 靠 `fp` 迁，不要求字号永不变。
- **读序**：带（右→左）→ 格（自上而下）→ 格内短列（右→左）→ 列内（自上而下）。`order` 是格内读序。
- **`fp`**：字块中心相对整页的归一化坐标（x,y∈[0,1]，右上原点前的左上归一化，见代码 `fp`），供 manager 迁 u。是否按带左上归一化由 CV0 定。
- **`touch`**：笔画贴着格边（可能被线劈开或沾线残段）；**`cross`**：被格线劈成两块、已并回一字（放在较大那块所在格）。两者都给 CV1 对账弱线、给人审排序用。

## 3. 算法要点与阈值
像素量均记为参考页宽 1788（汉书文渊阁扫描）下的 px，按 `W/1788` 缩放（折合半页宽 894：字间横向空档 5px≈0.56%、整格内长线 150px≈16.8%、格边带 14px≈1.6%）。不读 CV1 的 `ink` 字段。见 `table_cut.py` 的 `TableCutParams`。
- 假线有害、漏线几乎无害：CV2 自己在格内去长≥150px、厚<11px 的横竖线，所以线检偏查准即可。
- 只有 `page_kinds` 说是表的页、且 `table_grid` 里 `kind:"table"` 的带才切；`body` 带走原正文流程。

## 4. 已验证（目测叠图，无金标）
汉书 05–11、史記 12 共 37 页（CV1 json-1222b）：有字格字框基本对、空格不出字、格线不成「一」。已知弱点：大字与师古曰小注粘连、字压多条假线时劈字（汉书 10:36 属 CV1 把正文页判成表）。叠图在 `/mnt/project-files/cv2-table-cut-1222/`，报告在 ai-team `domain/CV/A22/表册页格内切字-2026-12-22/`。

## 5. 与下游的接法（CV3、CV4 评估后，待 CV0 定）
- **第一期只出 B（页级产物），缺省关，不接下游。**
- 接下游时用 **C 的适配器**（CV3）：把 `table_cells` 转成 PageChars（`col_id`／`slot_id` 取整数）并写进 char_patch 缓存，3a–3e、收尾、第四步不改；`table_cells` 当真源。
- **适配器只喂识别这几步；对位（align_ref）和放行（char_decide）认出表页就跳过、字一律送人审、不放行**（CV4：align_ref 以列为单位，表页本来整页判不出，换包一律拦；表页对整理本要另做按读序的对位，不在这期）。这是 CV3 想要的小改动与 CV4 想要的不误配之间的折中。
- 字块必须复用 cell_shrink 的字块生成与归一化，不自己裁（否则字形库相似度口径不一致）。格线贴字：只在 `touch=true` 那一侧的窄边带里清线；`cross=true` 的缝不清（框内横线可能是笔画）；「修复清边误删字的横画」修好前表格字块先不清边（问 CV3 那条线现状）。
- 标记：`touch` 当 3d cell_traits 的先验和待审排序因子、不直接降档；`cross` 当 merged 证据；字小在 chars 里写 `small` 标记，只作排序和审阅提示，不进放行、先不动 3a 阈值。
- 适配器的 id 方案先发 CV3、CV4 核。

## 6. 待审字数与省人工办法
见下节估算（按全部表页实跑字框数）。

## 7. 待 CV0 定
1. 下游接法按 §5（B 先行＋C 适配器＋对位放行跳过）。
2. `fp` 口径与 manager 迁 u；史記 12 两行小注是否要 a/b 标记。
3. 缺省开的页范围（只让 `page_kinds.table` 点名页过期）。
