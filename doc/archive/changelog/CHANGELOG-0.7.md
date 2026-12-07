# Changelog 0.7.x（归档）

> 本文件是仓根 `CHANGELOG.md` 中 0.7.x 各版本段的原样归档（2026-12-07 按 MINOR 拆出，条目未改）；现行版本见仓根 [CHANGELOG.md](../../../CHANGELOG.md)。

## [0.7.115] - 2026-11-27

史記线 PATCH（SJ 请，GUJI-777）＝v0.7.112＋dev #1953 移植：seed_admit 书级 `symbol_ref_blank_from`（圈号 ○ 被误判成 口囗□日四、整理本此位空、库前三含 ○ 且 cov 与首位差 ≤ 0.03 时放行为 ○；缺省空＝关，关时不进参数 dump）。**不含** v0.7.113／v0.7.114 的 #1921、#1923、boundary_net（那两版的整书重算已取消，本版直接接 v0.7.112）。
指纹变更：只 seed_admit 代码变，钉 v0.7.112／v0.7.103 的册改钉本版后从 seed_admit 起过期；SJ 只对 17/40/41 册相关页做页级 seed_admit 回放，不整册重跑。本线 2 条老红（test_default_group_flow_has_no_codepoint_groups、test_p_ref_coord_takes_coord_ref_only_when_no_text_label）v0.7.112 上同样红，非本版。

## [0.7.114] - 2026-11-26

史記线 PATCH＝v0.7.113＋#1918 移植（boundary_net、layout_off_tol）。dev 已有，本节只记账。

## [0.7.113] - 2026-11-26

史記线 PATCH＝v0.7.112＋#1921＋#1923 移植（codepoint_no_exempt）。dev 已有这两项，本节只记账。

## [0.7.112] - 2026-11-25

史記 patch 线：v0.7.107 ＋ `scripts/zhengli/proof_cycle.py`、`scripts/zhengli/zl.py` 的 char 导出也改走 guji-manager 导出器（v0.7.107 只改了 republish；auto_cycle／proof_cycle 出的导出不带 u，book-text local_check 报「旧版已有 u，新版把 u 全丢了」，`guji swap book-text` 用同一份导出推标点也报 u 对不上——殿本 vol04，11-25）。只改脚本，23 步指纹与 v0.7.107 全同，钉旧版的册不用改钉。要 guji-manager ≥ 0.6.21。（CV0 u T1）

## [0.7.111] - 2026-11-25

全唐文 patch 线：v0.7.109 ＋ `scripts/zhengli/proof_cycle.py`、`scripts/zhengli/zl.py` 的 char 导出也改走 guji-manager 导出器（v0.7.109 只改了 republish；auto_cycle／proof_cycle 出的导出不带 u，book-text local_check 报「旧版已有 u，新版把 u 全丢了」，`guji swap book-text` 用同一份导出推标点也报 u 对不上——殿本 vol04，11-25）。只改脚本，23 步指纹与 v0.7.109 全同，钉旧版的册不用改钉。要 guji-manager ≥ 0.6.21。（CV0 u T1）

## [0.7.110] - 2026-11-25

殿本 patch 线：v0.7.108 ＋ `scripts/zhengli/proof_cycle.py`、`scripts/zhengli/zl.py` 的 char 导出也改走 guji-manager 导出器（v0.7.108 只改了 republish；auto_cycle／proof_cycle 出的导出不带 u，book-text local_check 报「旧版已有 u，新版把 u 全丢了」，`guji swap book-text` 用同一份导出推标点也报 u 对不上——殿本 vol04，11-25）。只改脚本，23 步指纹与 v0.7.108 全同，钉旧版的册不用改钉。要 guji-manager ≥ 0.6.21。（CV0 u T1）

## [0.7.109] - 2026-11-25

全唐文 patch 线：v0.7.104 ＋ 只改 `scripts/zhengli/republish.py`（同史記线 v0.7.107；不进任何 Step 的 code_hash，23 步指纹与 v0.7.104 全同，不用登 code_equiv，册 yaml 钉 v0.7.104 的不用改钉）。① 出单导出改走 guji-manager 的 `guji_manager.output.guji_format_export`（同 dev），册有字格身份账时 char 每格带 `u`（v0.6），推 book-text 时 local_check 不再报标点／专名 u 对不上；没装 manager 才退回本线 `scripts/export_guji_format.py`。要 guji-manager ≥ 0.6.20。② 移植 dev 067f2229：出单后 `db sync` 缺省不推字形库（GUJI_DB_NO_GLYPH）。（CV0 u T1，11-25）

## [0.7.108] - 2026-11-25

殿本 patch 线：v0.7.106 ＋ 只改 `scripts/zhengli/republish.py`（同史記线 v0.7.107；不进任何 Step 的 code_hash，23 步指纹与 v0.7.106 全同，不用登 code_equiv，册 yaml 钉 v0.7.106 的不用改钉）。① 出单导出改走 guji-manager 的 `guji_manager.output.guji_format_export`（同 dev），册有字格身份账时 char 每格带 `u`（v0.6），推 book-text 时 local_check 不再报标点／专名 u 对不上；没装 manager 才退回本线 `scripts/export_guji_format.py`。要 guji-manager ≥ 0.6.20。② 移植 dev 067f2229：出单后 `db sync` 缺省不推字形库（GUJI_DB_NO_GLYPH）。（CV0 u T1，11-25）

## [0.7.107] - 2026-11-25

史記 patch 线：v0.7.103 ＋ 只改 `scripts/zhengli/republish.py`（不进任何 Step 的 code_hash，23 步指纹与 v0.7.103 全同，不用登 code_equiv）。① 出单导出改走 guji-manager 的 `guji_manager.output.guji_format_export`（同 dev），册有字格身份账时 char 每格带 `u`（v0.6），推 book-text 时 local_check 不再报标点／专名 u 对不上；没装 manager 才退回本线 `scripts/export_guji_format.py`。要 guji-manager ≥ 0.6.20（导出器配老 cv 不崩、带 u 的 char 保持 v0.6）。② 移植 dev 067f2229：出单后 `db sync` 缺省不推字形库（GUJI_DB_NO_GLYPH）。史記 012 实跑：012-r1 1 格 → 012-r2 3 格，book-text 0.1.1→0.1.2。（CV0 u T1，11-25）

## [0.7.106] - 2026-11-25

殿本 patch 线：v0.7.105 ＋ dev #1868（CV1，border_detect 书级开关 `head_raise_fit`：抬头列认下后校内框高度、量上外框跳过抬头列；缺省关、关时不进参数 dump）。只带 border_detect／impl.keben.border 的改动，eval/ 与文档不带。**对 v0.7.105 实测（check_fp_change）23 步指纹全不变**：本线哈希已登 code_equiv（vol28 12 页 border_detect＋gate 逐字节同）。不开 `head_raise_fit` 的册不过期；开了的册按参数指纹从 border_detect 起过期。（CV0，ZM 11-25 定）

## [0.7.105] - 2026-11-25

殿本 patch 线：v0.7.102 ＋ dev #1864（冷缓存再生列图护栏：column_warp.render 再生尺寸≠产物 warped_size 报错、cell_shrink 内框线记忆带产物戳、core/step 册配置漂移拒绝现算；只动 render 路径，按本线哈希登记 code_equiv）＋ dev #1863（group_flow：一二复核整理本＝放行字时不按两路图像改字）。含 #1848＋#1856（ruling_by_u，v0.7.102 已带）；#1813／#1820／#1838 在 v0.7.97–0.7.99 已有，#1862 已关（#1864 的子集）。**对 v0.7.99 实测（check_fp_change）23 步只有 seed_admit 指纹变**：border_detect 到 read 不变，指纹变更：seed_admit 起过期（殿本开 ruling_by_u 后统一重跑）。`ruling_anchor_loose` 参数名与去键规则同 v0.7.99，已开它的册参数 dump 不变。（CV0，ZM／CV1 11-25 定）

## [0.7.104] - 2026-11-25

全唐文 patch 线：v0.7.101 ＋ 移植 dev #1848＋#1856（书级开关 `seed_admit.ruling_by_u`：窗口键没中时按字格永久编号 u 查裁定，读身份账 `<feedback>/uid/<册>.jsonl`，只收 high、前后 2 字至少一侧相同、裁定字在库候选或＝整理本字；字组在线问前查缓存也按 u 后备，版本须完全相同）。缺省关、关时不进参数 dump。本线没有格锚点／版本等价接入（seed_admit 只加 u 档）；`feedback/rulings.py` 取殿本线 v0.7.102 全文，`RulingLog.append` 写前校验在本线缺省不开。**23 步 code_hash 只有 seed_admit 变**，未登记 code_equiv：u 项目 11-25 起各书开 `ruling_by_u`，seed_admit 起重放。底库不变。（CV0，u 项目 T3；Sheldon 11-25「尽快完成转换」）

## [0.7.103] - 2026-11-25

史記 patch 线：v0.7.98 ＋ 移植 dev #1848＋#1856（书级开关 `seed_admit.ruling_by_u`：窗口键没中时按字格永久编号 u 查裁定，读身份账 `<feedback>/uid/<册>.jsonl`，只收 high、前后 2 字至少一侧相同、裁定字在库候选或＝整理本字；字组在线问前查缓存也按 u 后备，版本须完全相同）。缺省关、关时不进参数 dump。本线没有格锚点／版本等价接入（seed_admit 只加 u 档）；`feedback/rulings.py` 取殿本线 v0.7.102 全文，`RulingLog.append` 写前校验在本线缺省不开。**23 步 code_hash 只有 seed_admit 变**，未登记 code_equiv：u 项目 11-25 起各书开 `ruling_by_u`，seed_admit 起重放。底库不变。（CV0，u 项目 T3；Sheldon 11-25「尽快完成转换」）

## [0.7.102] - 2026-11-25

殿本 patch 线：v0.7.99 ＋ dev #1848（书级开关 `seed_admit.ruling_by_u`：窗口键、锚点都没中时按字格永久编号 u 查裁定，读身份账 `<feedback>/uid/<册>.jsonl`，护栏同宽松档；缺省关、关时不进参数 dump）＋ dev #1856（字组在线问前查缓存也按 u 后备，版本须完全相同）。本线没有 `seed_admit_params.py`，开关写在 `steps/seed_admit.py`。**23 步 code_hash 只有 seed_admit 变**，未登记 code_equiv：u 项目 11-25 起各书开 `ruling_by_u`，参数 dump 本来就变，seed_admit 起重放。（CV0，u 项目 T3；Sheldon 11-25「尽快完成转换」）

## [0.7.101] - 2026-11-25

全唐文 patch 线：v0.7.100 ＋ #1852（pair_clf 核对 sim_model），内容已在 dev，本条仅记发版（CV0）。23 步 code_hash 不变；全唐文（开 stages）glyph_match 起过期。换 glyph_sim_qtw_v2 要等 pair_clf 在 v2 嵌入上重训后一起换。

## [0.7.100] - 2026-11-25

全唐文 patch 线：v0.7.93 ＋ #1849（模型表 `glyph_sim_qtw_v2`），内容已在 dev，本条仅记发版（CV0）。23 步 code_hash 与 v0.7.93 全同；全唐文书配置改 `sim_model.path: models/glyph_sim_qtw_v2/model.pt` 后 glyph_match 起过期。

## [0.7.99] - 2026-11-24

殿本 patch 线：v0.7.97 ＋ 裁定键三件＋#1838，内容已在 dev，本条仅记发版（ZM）。

## [0.7.97] - 2026-11-24

殿本 patch 线：v0.7.95 ＋ #1813 ＋ #1820（框型规则、inner_pull），内容已在 dev，本条仅记发版（ZM）。

## [0.7.96] - 2026-11-24

史記 patch 线：v0.7.88 ＋ 5a 相似度模型（供史記切 `glyph_sim_shiji`，Sheldon 11-23 定直接切）。本线基于 v0.7.62，原本没有 `sim_model` 代码，光加模型表行用不上，所以一并移植：
- dev #1394／#1466：`glyph_match.sim_model` 开关（缺省关）与 `clustering/sim_cnn.py`（照 v0.7.90／dev 原样，含 calib.json 与 `fuse: mean`）。glyph_match 代码哈希登 code_equiv（与 dev 同一条，本线旧哈希规范值也是 fe823292），**23 步 code_hash 与 v0.7.88 全同**；不开 `sim_model` 的册产物不变。
- 模型表：#1823 `glyph_sim_shiji` 两行，并补 `glyph_sim_base_v1` 两行（#1631）与 `glyph_sim`（全唐文）两行，`model_pack.KINDS` 与 provenance 同步。
- **不含** #1771（never_group 8 对）与新底库 b34：底库升版要用户点头，本版底库仍 b31。
- 用法：史記册 yaml `params: {glyph_match: {sim_model: {path: models/glyph_sim_shiji/model.pt, fuse: mean}}}`，开了的册 glyph_match 起过期。

## [0.7.95] - 2026-11-23

殿本 patch 线：v0.7.94 ＋ dev #1814（seed_admit 书级开关 `ref_lib_5b_veto`／`ref_lib_5b_veto_lead`，缺省关）。「整理本＝库首位」放行（`ref_lib`）的格，5-b 首位是别的汉字、分 ≥ 门槛、领先 ≥ 门槛（缺省 0.02）→ 退回人审（doubt `ref_lib_5b_veto`），只降级。供殿本带它重跑 5a A/B（CV3 11-23）。本线 seed_admit 还没拆出 `seed_admit_params`，按本线结构手工移植（去键照 `_drop_off_rare` 原写法）。**开关关着时产物不变**：seed_admit 代码哈希 d2026a75→340e78ad 已登 code_equiv，其余各步 code_hash 与 v0.7.94 相同，底库 b29 不变。

## [0.7.94] - 2026-11-23

- 发版说明（殿本 patch 线，ZM 11-23，PATCH）：v0.7.90 ＋ 模型表补回 `glyph_sim_base_v1`（model_pack KINDS、model-registry 两行、provenance，照 v0.7.89），供殿本 5a 新相似度 A/B 的 C 臂从 R2 取模型。各步 code_hash 与 v0.7.90 相同，底库 b29。

## [0.7.93] - 2026-11-21

- 发版说明（全唐文 patch 线，形近字线 11-21，PATCH）：v0.7.92 ＋ #1778（seed_admit 书级 `group_flow_hou_shape_late`，5c vis_ruling 后补跑 hou_shape，缺省关）；dev 已含 #1778。

## [0.7.92] - 2026-11-21

- 发版说明（dev 线，A31 11-21，PATCH；全唐文切分线用）：dev eb000256（含 #1771／#1774 never_group 新登记 15 对、#1775 印框格记空）。Step 指纹对 v0.7.89（全唐文 patch 线）只 seed_admit 变（实算 23 步）。**配底库 b32**（＝b31 的 never_group.json、variants.tsv 换 dev 版，新增 config/groups/wu/rules.yaml），钉老底库的册要 `guji corpus pin` 改钉。
- PATCH：seed_admit 加书级 `occluded_manual_seal_blank`／`occluded_seal_align_yield`／`occluded_seal_keep_cov`（缺省关、关时不进参数 dump；#1775，QTW 切分线 11-21）：人定印框（`seal_detect.overrides`）压着、没有坐标对位字的遮挡格记 coord_blank 由 R5 判非字；past_leaf／行为空判整列时不算印纹上硬配的现役对位字；库判 same 或 unsure 首位 ≥ 0.93 的格不判空（印压真字）。全唐文 046–060 清单 47 格全判空（含 8 格印纹被放成 一／二／和），057 p90 待审 5→1。登记 code_equiv（057 12 页逐字节同）。
- PATCH：`seed_admit` 5c `_vis_ruling_pass` 给本遍窗口里的待审格记 `evidence.vis_ctx`（`left`／`right`／`ref`，即终审裁定键的窗口与整理本对位字）。产物是整遍跑完的状态，后面 consensus_lib 等遍放行、stroke_veto 等遍降审的邻格让从产物重算的窗口与 5c 不同，裁定键对不上（A33 11-20，全唐文 001–030 26 格 6 格失效，例 027:59:4:7）；manager 写键、`rulings-hits` 补键直接用这个（guji-manager #761，旧产物 manager 按 5c 时状态推断）。放行判定不变，只多一个 evidence 键。**`seed_admit.py` 改了，第 7 步代码哈希变、各书 seed_admit 起产物判过期**（产物多了键，不能登 code_equiv）。
- 册 yaml 新字段 `gaps:` 记缺页（Sheldon 11-18 定：只按图片页号记，不另立书上页号）：每条 `after_page`／`what`／`kind`（原书缺／未拍）／`est_chars`／`evidence`，`load_gaps` 校验，只许写在册 yaml。`guji export format` 有缺页的章另写 `NNN.gaps.json`（`guji-gaps/0.1`，lines.md、char.json 不动），`guji export md` 在缺处单起一行〔原书此处缺…〕。没有 Step 读它、不进任何 Step 的 `code_deps`，各书指纹不变。格式 `doc/formats/缺页.md`。
- PATCH：`column_warp.det_warp` 缺省改开、`row_segment.cut_judge` 缺省改 `unet_f64`（A22 切分开关收敛 11-13 定，A20 11-18 转）。殿本、史記、全唐文早已显式写，`params_hash` 不变（code_equiv 已登）；没写的脉经 6 册、北行 column_warp 起过期。要旧行为写 `det_warp: false`／`cut_judge: unet`。`scripts/seg_harness.py` 认 `unet_f64`。
- PATCH：字形库体检加「清边不变式」（OCR 研究 Project，Sheldon 11-17 要求防再犯）：`glyph_selfcheck.clean_invariant(库)` 逐例看库图（已清过边的 canonical）在匹配前再清一遍还删不删墨，删 ≥3% 记违例，占比 ≥0.2% 报警；`run_selfcheck` 开头先跑并打印，结果进 summary 的 `clean_invariant`。只读库，两三分钟。#1617 修复前全唐文 1.16% 违例、殿本史記 0，修复后三套书都是 0。不进任何 Step 的 `code_deps`，产物指纹不变。`doc/经验/管线手册-踩坑与负结果.md` 第 4 节记这条坑和三条规矩。

- 模型库登记 5a 相似度 CNN 的跨书通用底座 `models/glyph_sim_base_v1/`（殿本、史記、全唐文三书合训 59,116 例；OCR 研究 Project 11-17，Sheldon：模型应该放到模型库里）：`core/model_pack.KINDS` 加种类 `glyph_sim_base`（global），模型表与出处表同步，权重与校准表已传 R2。校准表是通用保守包络（`scripts/fit_glyph_sim_calib.py` 的 `--work`／`--cnn` 可给多次，逐点取 cov 最小）。不动任何 Step 与 `sim_cnn.py`，各书产物指纹不变；还没有书的配置指向它。用法见 guji-manager `doc/参考/5a相似度模型.md`。

- 绑定（`feedback/bindings.py`）加迁移补锚闸（A31 11-17，ZM 第一册线报）：补锚档 `source=backfill:migrated` 的行（cellvotes rebase 迁移事件无框，取 r9c 包同编号格的框）与上一版锚（`target.anchor.migrated_from.id`）落到的现格不同 → `review`（`why=migrated_prev_differs`）。原来 IoU 1.0 判 valid，人裁静默落进邻格。不进任何 Step 的 `code_deps`，产物指纹不变；只有带这类补锚行的页（现只殿本）绑定缓存重算。

## [0.7.90] - 2026-11-21

- 发版说明（殿本 patch 线，ZM 11-21，PATCH）：v0.7.86 ＋ #1763 seed_admit 5c 记 `evidence.vis_ctx`。只 seed_admit 指纹变（d14c7e84→61687d88），底库 b29 不变，不登 code_equiv。**不含** v0.7.87／0.7.88／0.7.89 与 dev 其他改动。

## [0.7.89] - 2026-11-21

- 发版说明（全唐文·形近字线 11-21，PATCH）：v0.7.87 ＋ #1768 `groups.hou_shape` 支持 `hou_shape/2`（小卷积网判 候／𠋫，046–053 刻工第二竖偏长、几何阈值分不开；按册 5 折留出 Sheldon 标签 t=0.98 覆盖 193/222 错 1，疑点选错）。hou_shape/1 分支不变（本线 groups.hou_shape 不在 seed_admit code_deps，不用登 code_equiv），**各步代码指纹与 v0.7.87 相同**；全唐文中心库换 `config/groups/hou_shape.json`（schema hou_shape/2）后 seed_admit 按参数指纹过期。底库不变。**不含** v0.7.86／v0.7.88 与 dev 其他改动。

## [0.7.87] - 2026-11-20

- 发版说明（全唐文·形近字线 11-20，PATCH）：v0.7.85 ＋ #1763 seed_admit 5c 给待审格记 `evidence.vis_ctx`（终审裁定键窗口 left/right/ref），manager ≥0.4.79 的 `rulings-hits --rekey` 直接用它补键（全唐文码位归一在 seed_admit 末尾改放行字，产物终态推不回 5c 窗口）。**seed_admit 代码哈希变、产物多一个键，不登 code_equiv**：钉本版后 seed_admit 起判过期（有意）。底库不变。**不含** v0.7.86（殿本 patch 线）与 dev 其他改动。

## [0.7.85] - 2026-11-20

- 发版说明（全唐文·形近字线 11-20，PATCH）：v0.7.82 ＋ #1755 seed_admit 书级整理本字别名 `group_flow_ref_alias`（Sheldon 11-20 定「整理本 間 不挡本书刻的 閒，照刻形记閒」；全唐文书配置写 `{間: 閒}`）。字组流程开头把整理本字与坐标对位字按别名表换成本书刻的字，避免 ids 判閒、整理本 間 时的 ref_dissent。缺省空、不进参数 dump；seed_admit、groups.flow 已登 code_equiv（本线哈希，链 a834dd3e→d84d3546、d17a46a7→e83a839b）。**对 v0.7.82 各 Step 产物不判过期**；全唐文推书配置后 seed_admit 按参数指纹过期（有意）。底库不变。**不含** v0.7.83/v0.7.84（殿本、史記 patch 线）与 v0.7.82 之后 dev 其他改动。

## [0.7.84] - 2026-11-20

史記 patch 线：v0.7.80 + #1746（A24，ry 入口 `ref_top_extra`）。SJ v0.2 整书重跑用；配底库 b31 不变。**不含** dev 线及殿本 patch 线（v0.7.81–0.7.83）其他改动。

- PATCH：字组 ry（日曰）补放入口加 `FlowSpec.ref_top_extra`（只 ry 设 回囘）：库首位与整理本／坐标对位字同在日曰、分差 0.03 内的组外字都落在 回囘 里才进组，其余组外字照拦（目 仍留给 joint）。起因：史記 g27 补库把「回」刻例 2→20，44 格曰因「回」进分差窗口、组流程入口不进全落待审。SJ 15 册沙盒回放：救回 36/44、同页无掉回、新增放行抽 10 格全对；A22 回测殿本 0 变、全唐文 1 格（字同）。
- **Step 指纹对 v0.7.80**（实算）：只 `seed_admit` 变（be5aa272→c289e2ab），其余 22 步不变。语料文件未动，底库仍 b31。不登 code_equiv（注册表改动，行为变）。重跑起点：已在 v0.7.80 上跑到底的册从 seed_admit 起。

## [0.7.82] - 2026-11-20

- 发版说明（全唐文·形近字线 11-20，**dev 快照 patch**，PATCH；全唐文 d2/d3 实际跑的是 dev 42e5d7d6，v0.7.81 基于 v0.7.74 缺 #1727 lane_lib_veto_pairs 等，作废勿用）：直接取 dev a90cc10f，即 dev 42e5d7d6 + #1734 witness3 `lane_shape_first`（缺省关）＋ #1729 seed_admit 候𠋫 书级刻形判法 `group_flow_hou_shape`（没配 json 不跑），两项都已登 code_equiv（#1735/#1736、#1737，链式 3e10a081→182de6ff→d84d3546）。**对 dev 42e5d7d6 各 Step 产物不判过期**；全唐文推 `config/groups/hou_shape.json` 后 seed_admit 按参数指纹整体过期（有意）。底库不变。

## [0.7.81] - 2026-11-20

- **作废，勿用**（底子错：全唐文实跑 dev 42e5d7d6，本版缺 #1727 等；改用 v0.7.82）。
- 发版说明（全唐文·形近字线 11-20，**全唐文 patch 线**，PATCH；用户 11-20 定各书自发 patch 版）：v0.7.74 + #1729（seed_admit 候𠋫 书级刻形判法 `group_flow_hou_shape`，`groups/hou_shape.py`；cherry-pick f249d335，path_params 冲突手解：本线只加 `group_flow_hou_shape`），不含 v0.7.74 之后 dev 上的其他改动。#1737 的 code_equiv 登记是 dev 线哈希，本线不适用、未带。**Step 指纹对 v0.7.74 只有 `seed_admit` 变**（91ee5d84→06b1760b，未登 code_equiv：没跑产物比对；全唐文随后推 `config/groups/hou_shape.json`，seed_admit 本来就要整体重落），下游随之过期。底库不变（b30）。

## [0.7.80] - 2026-11-20

史記 patch 线：v0.7.62 + #1586 + #1627 + #1673 + #1676 + #1677（前置 #1502、#1505），配**底库 b31**（＝b28＋两份异体文件）。SJ v0.2 整书重跑用（A31 11-20）。**不含** dev 线及殿本 patch 线其他改动（#1506／#1508 读不到人工指定改报错、#1678 variants.tsv、#1679 等都不带）。

- PATCH：异体边补 16 对兄弟异体（#1586，`config/variants/local_edges.json`、`variants.json`，与 dev 逐字节同）。底库文件变：钉 b28 的册须改钉 **b31**，否则起跑被语料校验拒绝。
- PATCH：人裁作废与重绑（与 dev 上 `feedback/bindings.py` 逐字节同；`lookup.py` 只差 #1506／#1508 的读失败报错）：
  - #1502 `stale_human_marks` 字形库读不到时仍读 `stale_verdicts.tsv`；#1505 `rebind_library_shapes` 尊重作废标记（误锚人裁重绑后不再落到别的格）。
  - #1627 迁移补锚闸：`backfill:migrated` 补锚与上一版锚落格不同 → `review`（旧格号人裁不再静默挂到邻格；史記没有这类补锚行）。
  - #1673 库内审阅改标重进的人裁刻例照常采信；#1676 撤库／改标的撤下标记只作废被撤刻例原字的人裁（史記没有库内审阅标记）。
  - #1677 `seed_admit` 的 `code_deps` 加 `feedback.lookup`、`feedback.bindings`。
- **Step 指纹对 v0.7.62**（实算）：只 `seed_admit` 变（ec92cec7→be5aa272），其余 22 步不变；另因底库换号，读语料的步随钉子过期。不登 code_equiv。

## [0.7.79] - 2026-11-20

- 发版说明（A31 11-20，**殿本 patch 线**，PATCH；ZM 第一册线要，vol01 87–130 重跑前）：v0.7.78 + #1731（`roster_grid_slots` 跟进：人裁整列格 `n_body_slots` 取 max(格数, 最大号)、超格数打 `roster_slot_overflow`；`grid_slots` 段内两行同空的号收掉、密雙行第二段起号顺延；新逻辑只在开关开着时走），**不含** dev 线其他改动。code_equiv：row_segment、roster_segment 按本线哈希重登（`_ROSTER_GRID_MANUAL_0779`，old 取 v0.7.77 本线哈希），**关着时 Step 指纹对 v0.7.78（＝v0.7.77）全不变**；开了 `roster_grid_slots` 的册 row_segment 按此过期。底库不变（b29）。tag 在 main 合并提交；dev 以 `-s ours` 合回、树不变（#1731 已在 dev）。

## [0.7.78] - 2026-11-20

- 发版说明（A31 11-20，**殿本 patch 线**，PATCH；ZM 第一册线要，vol01 职名页 87–130 格号空格占号）：v0.7.77 + #1726（row_segment 书级开关 `roster_grid_slots`：职名分支切出的字按格网位置编号，列首、字间空格占号；缺省关、不进参数 dump；`impl/keben/roster_segment.grid_slots`），只带这一项，**不含** dev 上 #1726 依赖的 `roster_cols`／`chen_fallback` 及 dev 线其他改动（含 #1678，故不触发 variants.tsv 的 CorpusDrift）。code_equiv：row_segment、roster_segment 按本线哈希重登（`_ROSTER_GRID_0778`；dev 上证据为殿本 vol01 8 页对 dev、87–130 关着对 main 包逐字节同，本线未另跑产物比对），**关着时 Step 指纹对 v0.7.77 全不变**；开了的册 row_segment 参数指纹变，从 row_segment 起重跑。底库不变（b29）。tag 在 main 合并提交；dev 以 `-s ours` 合回、树不变（#1726 已在 dev）。

## [0.7.77] - 2026-11-19

- 发版说明（A31 11-19，**殿本 patch 线**，PATCH；ZM vol20 116:6:15 有图形人裁仍留单）：v0.7.76 + #1722（`scripts/zhengli/pending_route.py` 出单扣格：图形票／认不出的字票落成的 `confirm v=figure` 人裁算已裁，类别 `figure`；`deciding` 不变；republish 票账同口径），**不含** dev 线其他改动。只改编排脚本，不进 code_deps，**Step 指纹对 v0.7.76（＝v0.7.70）全不变**；底库不变（b29）。tag 在 main 合并提交；dev 以 `-s ours` 合回、树不变（#1722 已在 dev）。

## [0.7.76] - 2026-11-19

- 发版说明（A31 11-19，**殿本 patch 线**，PATCH；ZM vol20 116:6:15 图形票台账记未落）：v0.7.75 + #1703（`scripts/zhengli/republish.py` 票账：网站图形票／认不出的字票落成的 `confirm v=figure` 人裁算已落；vision 来源不算；cherry-pick cd93723e，测试只带本条），**不含** dev 线其他改动。只改编排脚本，不进 code_deps，**Step 指纹对 v0.7.75（＝v0.7.70）全不变**；底库不变（b29）。tag 在 main 合并提交；dev 以 `-s ours` 合回、树不变（#1703 已在 dev）。

## [0.7.75] - 2026-11-19

- 发版说明（A31 11-19，**殿本 patch 线**，PATCH；ZM 报 vol20 换单 020-r13→r14 出单门拦 5 格 overturn_empty）：v0.7.70 + #1715（`scripts/zhengli/proof_cycle.py`：新导出里机器没认出的 □（`lacuna` 无 `guess_c`）与 〓／▣ 占位算「机器无字」，旧字是现行人裁就留人裁字、不复审；排除名单判残的 □、图片格、无法识别字、原刻残带推测字仍算推翻人裁，复审说明写「□（判残）」等，出单门不拦；退回成字时去掉阙文／组字标记），**不含** dev 线其他改动。只改编排脚本，不进 code_deps，**Step 指纹对 v0.7.70 全不变**；底库不变（b29）。tag 在 main 合并提交；dev 以 `-s ours` 合回、树不变（#1715 已在 dev）。

## [0.7.74] - 2026-11-19

- 发版说明（A31 11-19，**dev 线 patch**，PATCH；全唐文·总览请求，Sheldon 已批全唐文开）：v0.7.73 + #1701（5-b 库字档 `font.charset.lib_chars`：本书字形库人裁过、5-b 给不出来的字另开一档进候选；缺省关；cherry-pick eef4214），不含 v0.7.73 之后 dev 上的其他改动（#1684 stroke_evidence 等）。code_equiv：cnn_candidates 照 #1701 原登记；rare_panel 按本线哈希重登（本线未另跑产物比对，dev 上证据为全唐文 010 全册逐字节同）。**Step 指纹对 v0.7.73 全不变**；开了 `lib_chars` 的册 rare_candidates 指纹多带库内容指纹，按此过期。底库不变（b30）。

## [0.7.73] - 2026-11-19

- 发版说明（A31 11-19，**dev 线 patch**，PATCH；全唐文·形近字线请求）：v0.7.72 + #1707（seed_admit 书级开关 `lane_lib_veto`：witness3／coord_fallback 两条补放通道遇字形库首位 cov ≥ 阈值且不同字、非异体 → 送审；缺省 0＝关、不进参数 dump；cherry-pick 304d4b6，无冲突），不含 v0.7.72 之后 dev 上的其他改动。Step 指纹对 v0.7.72 只有 `seed_admit` 变（未登 code_equiv：没跑产物比对；开开关的书按参数指纹本来要重跑 seed_admit），下游随之过期。底库不变（b30）。

## [0.7.72] - 2026-11-19

- 发版说明（A20 11-19，**dev 线 patch**，PATCH；A23 请求，史記、殿本用三书合训底座跑 5a 新相似度 A/B）：v0.7.71 + #1631（模型表登记 `glyph_sim_base_v1`；cherry-pick 78c29c0b），**不含** v0.7.71 之后 dev 上的其他改动。不动任何 Step，各步 `code_hash` 不变；不配新底库。tag 在 main 合并提交（PR #1704）；dev 以 `-s ours` 合回、只加本节。

## [0.7.71] - 2026-11-18

- 发版说明（A31 11-18，**dev 线 patch**，PATCH；全唐文·形近字线请求）：v0.7.68（已含 #1655、#1658、#1665）+ #1586（16 对兄弟异体边）+ #1673／#1676（库内审阅改标／撤库不再连现行人裁一起作废）+ #1677（seed_admit code_deps 加 feedback.lookup、feedback.bindings）+ #1679（回库前核验 BackfillProbe，manager 用，不进指纹）+ #1678（variants.tsv 加 𦫵→升）＋语料表补登 variants.tsv（#1678 漏跑 guji corpus registry，新 sha 已传 R2）。不含 v0.7.68 之后 dev 上的其他改动（row_segment 1.53／1.54、#1664 adopt_rel、#1670／#1680 border_detect、#1671 5a.3 pair、#1650 等）。**Step 指纹对 v0.7.68**：`seed_admit` 变（#1673、#1677 加 code_deps；dev 线所有册 seed_admit 判过期），其余步不变。**配底库 b30**（＝b29 + variants.tsv；b29＝b27 + #1586 两份异体文件），钉 b27 的册要 `guji corpus pin` 改钉 b30，否则新版 cv 拒跑。

## [0.7.69] - 2026-11-18

- 发版说明（A31 11-18，殿本 patch 线，ZM 要）：v0.7.67 + #1586（关系图补 16 对兄弟异体边：`config/variants/local_edges.json` 加 16 条 `local:keben`、`variants.json` 同步加标签；三书人裁 5b 补边清单 A 档，Sheldon 11-16 人审定），PATCH，**不含** dev 线（v0.7.65／66／68）与史記线其他改动。只动数据不动代码；`seed_admit` 读关系层判「有无直接异体边」，含这 32 字的格（殿本约 40 格）结果可能变。语料表重登（两份异体文件＋补登 `sb/rules.yaml`，sha 与 b27 一致）。**配底库 b29**（＝b27 换这两份异体文件），钉 b27 的册在本版上报 CorpusDrift，要改钉后从 `seed_admit` 起重跑。

## [0.7.68] - 2026-11-18

- 发版说明（A31 11-18，**dev 线 patch**，PATCH）：v0.7.66 + #1665（`eval/seg_screen` 加两条墨账：清界行抹笔 `erased`、字框外丢墨 `bbox_drop`，全唐文 R033／R038 复盘；cherry-pick 613f201），不含 v0.7.66 之后 dev 上的其他改动（#1661 row_segment 1.53、#1664 adopt_rel 等）。只读产物与缓存，**不进任何 Step 指纹**，对 v0.7.66 产物全部仍新鲜。要配 guji-manager #667（seg check 处置「cv丢笔」）。底库不变（b27）。

## [0.7.70] - 2026-11-18

- 发版说明（ZM 11-18，殿本 patch 线）：v0.7.69 + #1655 + #1672（row_segment 1.54 列端表空格居格中粗横「一」不记空），PATCH，**不含** dev 线其他改动。tag 在 main 合并提交（PR #1674）；dev 以 `-s ours` 合回、树不变（#1655、#1672 已在 dev 上）。

## [0.7.67] - 2026-11-18

- 发版说明（ZM 11-18，殿本 patch 线）：v0.7.64 + #1661（row_segment 1.53 细横「一」不记空白），PATCH，**不含** dev 线（v0.7.65／66）与史記线其他改动。tag 在 main 合并提交（PR #1662）；dev 以 `-s ours` 合回、树不变（#1661 已在 dev 上）。

## [0.7.66] - 2026-11-18

- 发版说明（A31 11-18，**dev 线 patch**，PATCH）：v0.7.65 + #1658（全唐文切分丢笔两个书级开关 `column_warp.inner_bar_span`、`cell_shrink.long_rule_outer_only`，台账 R033／R038；缺省关、不进参数哈希；cherry-pick 33d1991），不含 v0.7.65 之后 dev 上的其他改动。code_equiv 照 #1658 登 5 条（column_warp、seg.profile、impl.keben.column、cell_shrink、clustering.extractor）：这 5 个模块改前在 v0.7.65 与 dev 30febf9 逐字节同，本线登记后经换算与 v0.7.65 相同，**Step 指纹对 v0.7.65 不变**，开关不开的册不过期；开了开关的册按参数指纹从 column_warp 起重跑。底库不变（b27）。

## [0.7.65] - 2026-11-18

- 发版说明（A31 11-18，**dev 线 patch**，PATCH）：v0.7.60 + #1655（seed_admit 书级开关 `vis_ruling_ctx_subclasses`：文意终审裁定 ctx-m1 在 Z／N 之外再收哪些子类，缺省空、空时不进参数 dump、行为不变；cherry-pick eef87fb），不含 v0.7.60 之后 dev 上的其他改动。给全唐文形近字线（子类 `A`）。Step 指纹对 v0.7.60 只有 `seed_admit` 变（未登等价：没跑产物比对；开开关的书按参数指纹本来也要重跑 seed_admit），下游随之过期；底库不变（b27）。全量测试与 v0.7.60 失败清单一致（57 条，多为缺 guji-manager；另 3 条 corpus registry／group_flow 缺省名单／p_ref 在 dev 合 #1655 前就败）。

## [0.7.64] - 2026-11-18

- 发版说明（ZM 11-18，殿本 patch 线）：v0.7.58 + #1652（row_segment 1.52 叠横画数字二三不当框线），PATCH，**不含** dev 线与史記线其他改动。tag 在 main 合并提交（PR #1653）；dev 以 `-s ours` 合回、树不变（#1652 已在 dev 上）。

## [0.7.62] - 2026-11-18

- 发版说明（A31 11-18，史記 patch 线，r80 用）：v0.7.61 + #1617 + #1635（清边），PATCH，不含 dev 线其他改动。normalize.py 与 dev 同；不登 code_equiv（史記 glyph_match 起过期）。tag 在 main 68ea912（#1644）。

## [0.7.61] - 2026-11-17

- 发版说明（A31 11-17，史記 patch 线，r79 用）：v0.7.59 + #1638（dev 10ebd48 cherry-pick），PATCH，**不含** dev 线其他改动。冲突手解：`segment_column` 只加 `cut_glyph_line`；code_equiv 按本线重算登 `_GLYPH_LINE_0761`（row_segment a57cd50d→cb32ff35、row_boundaries 8055bbc3→158f4327）。tag 在 main 7781c20（#1639）。

## [0.7.59] - 2026-11-17

- 发版说明（A31 11-17，史記 patch 线，r78 用）：v0.7.57 + #1632（dev c4415f9 cherry-pick），PATCH，**不含** dev 线其他改动。冲突手解：`segment_column` 只加三个开关（本线无 grid_adjust 等钩子）；开关登记表按本线补三行；code_equiv 按本线重算登 `_R78_0759`（row_segment 6ba5531b→a57cd50d、row_boundaries 02c5d8e0→8055bbc3）。tag 在 main ff2ff30（#1633）。

## [0.7.57] - 2026-11-17

- 发版说明（A31 11-17，SJ 史記 patch 线，r77 用）：v0.7.55 + #1624（dev 2e1b5b0 cherry-pick），PATCH，**不含** dev 线 v0.7.56 的其他改动（#1610、#1617 等）。冲突手解：`segment_column` 只加 `cut_free_seam`（本线无 grid_adjust 等钩子）；开关登记表按本线补一行；code_equiv 按本线重算登 `_FREE_SEAM_0757`（row_segment a931bd1d→6ba5531b、row_boundaries fbb1d8d6→02c5d8e0）。版本号不叫 0.7.56：那号已发 dev 线（全唐文用）。
- 新书级参数 `row_segment.cut_free_seam`（缺省 0＝关、不进参数哈希；史記 r77 切分清零，A22 11-17）：选中切线仍劈开单字大小连通块、且墨大半在上格时，在 ±这么多格内找零墨（或穿墨减半）折线改选，上字戈钩／长捺／竖尾整块归上字。史記 42 册 82 页与 cut_gap_guard 0.08 同开：实际切坏线 72→54、新劈 0、格号不变。关时与 v0.7.55 等价（登 code_equiv）。建议值 0.35。

## [0.7.56] - 2026-11-17

- 发版说明（A31 11-17，**dev 线**，PATCH）：dev 头 `46836b7`＝v0.7.53 + #1610（stages.route.table 按数据目录解析，书级形近字组表）＋#1618（daizhige 对 row_segment 等价登记）＋#1617（归一化清边细线护栏）。**Step 指纹对 v0.7.53**：`glyph_match` 变（#1617 改 `clustering/normalize`，未登等价，产物会变），下游随之过期；`row_segment` 也变——#1618 把 daizhige 换回 #1604 前的哈希，v0.7.42／v0.7.49／v0.7.51 出的 row_segment 因此不过期，但 **v0.7.53 出的 row_segment 反而判「代码或版本变了」**（产物逐字节同；status code_ok 下正式版当新鲜）。#1610 的 glyph_stages 不在 code_deps，开 stages 的册靠 stages_sha。**底库不变**：对 b27 逐文件一致。

- PATCH：归一化清边的细线规则不再删本字的细笔画（OCR 研究 Project，Sheldon 11-17 定修）：`clustering/normalize.remove_edge_specks` 规则 2 加相对笔宽护栏，候选线粗细不超过本图块笔宽（`stroke_width_px`）的 `LINE_STROKE_RATIO`＝0.6 倍才当界行／版框删。旧的绝对上限按图块短边 4.5% 算，全唐文 200px 的字块上涨到 8～9px（256 画布上 11.5px），把 6～9px 粗的忄竖、底横、顶横、亻都删了：入库存图删一遍（库图残，字形库自检查出 569 例），匹配前归一再删一遍（州 成 川、伽 成 加）。全唐文全库 3.9 万例现格重裁：归一图变 3.09%，字体模板首位＝库标 89.94%→91.66%，569 例名单里首位回到库标 157→561；殿本两册、史記一册真实字块 1 万格只 1 格变。规则 3 的面积上限抽成 `PAD_DEBRIS_AREA_RATIO`（值不变），另留实验旋钮 `PAD_DEBRIS_INNER_AREA_RATIO`（缺省不开）。**缺省输出变**：`normalize` 在 `glyph_match` 的 `code_deps` 里，各书 5a 及下游判过期；库的派生归一图要重算，库图本身残的要从现格重入。原理、数字、上线步骤见 guji-manager `doc/参考/字形图清边与归一.md`。
- PATCH：code_equiv 登记 utils/daizhige（#1604 〓→▣）对 row_segment 行为等价，史記 v0.7.51→v0.7.54 row_segment 不过期（A22）
- PATCH：`glyph_match.stages.route.table` 给相对路径时按数据目录、工作区、仓根的顺序找（书自己的形近字组表随中心库走），找不到报错而不是悄悄退回仓里的大表。只动 `steps/glyph_stages.py`（不在 `code_deps`），各 Step `code_hash` 不变；已开 `stages` 的全唐文 `stages_sha` 变一次（还没有带 `stages` 的产物）。背景：全唐文七册实测，仓里按 CNN 近度建的核心表拦 21.8% 的 same 格、只对上 198 个自信错里的 21 个；按实际出错字对建的书级表留一册验证拦 3.7%、对上 129 个（`doc/design/形近字组-5a分流与第7步对接.md` 第七节）。

## [0.7.53] - 2026-11-17

- 发版说明（A31 11-17，**dev 线**，PATCH）：dev 头 `4b90c3b`（含 `32a7764` #1589＋#1609 5a 分段 `glyph_match.stages`，全唐文要）。上一版 dev 线是 v0.7.42，本版并进其后 dev 上全部改动：#1573/#1576/#1580/#1583/#1590/#1594/#1601/#1606（缺省关或已登记等价）、#1587（row_segment 1.51，各书一律生效）、#1604（整理本占位符 〓／▣ 区分）、#1588/#1599/#1600/#1605（只动 manager 侧或脚本）及下面各条。**Step 指纹对 v0.7.42 变了的四步**（实算，经 code_equiv 换算后）：`column_gate`、`row_segment`（#1587 改 `impl/keben/row_boundaries`＋row_segment 升 1.51；#1604 改 `utils/daizhige`）、`align_ref`、`seed_admit`（#1604 改 `align_ref_coord`、新增依赖 `utils/gap`；#1601 改 `groups/flow`）——v0.7.42 及更早的产物这四步起过期，等于从 column_gate 起重跑；`glyph_match` 指纹不变（`_STAGES_1116` 已登记），开 `stages` 的册靠参数过期。**底库不变**：`check_base_corpus` 对 b27 一致（对最新 b28 多出 wu/rules.yaml，b28 是史記 patch 线的，dev 线书别钉 b28），钉 b27 的册不用改钉。

- PATCH：`glyph_match.stages` 的 5a.1 weak_knn 格：带进候选的对手不再排到首位字前面（对手分是纯 CNN 分，候选里是融合分，直接比会把对手顶成库首位；全唐文 020 整册对比发现 碑→裨、遽→蘧）。只动 `steps/glyph_stages.py`，没开 `stages` 的书不受影响。设计文档第六节补整册对比：29688 格，放行 29664→29662，放行字 0 变。

- PATCH：5a 分段接进第 5 步（Sheldon 11-16 定结构）：`glyph_match` 新参数 `stages`（缺省关，不进参数 dump），`steps/glyph_stages.py` 在判决层之后跑 5a.1 分流（same 降 unsure，落法并进匹配器现有护栏：落表 `never_match`＋对家进候选，近邻不一致 `conflict`＋对手进候选；来由记 `stage.route`，第 7 步与 manager 待审原因不用改）与 5a.2 形近字组字形方法（证据落 `MatchRec.stage`；书级 `final` 名单里的组才在这一步定字，缺省空＝全部待审）。相关模块不进 `code_deps`，开着的书靠 `stages_sha` 判过期；`glyph_match.py` 的改动登记等价（`_STAGES_1116`）。开关登记表、设计文档第三节已更新。

- PATCH：形近字组表与分流规则（OCR 研究 Project，Sheldon 11-16 定方向）：`config/near_groups.json`（全唐文、史記、殿本字形库挖的极近字对，并上手工、人裁、字体表与库内异体对，572 对／920 字，核心 369 对）、`clustering/near_route.py`（读表、近邻一致度、分流规则：首位字落表送审，近邻一致度不满送审）、`scripts/build_near_groups.py`（`mine`／`merge`）、`groups/shape_stage.py`（5a.2：按注册字组里只吃字块图的方法出字形判定）。表里每对标了所在的注册字组。**没接进匹配器**：新模块不在任何 Step 的 `code_deps` 里，各书指纹不变、缺省输出不变。
- PATCH：row_segment 书级参数 `cut_gap_guard`（缺省 0＝关，不进参数 dump）：切点选定后，选中那条不在白缝里、候选池里另有干净落在白缝里的，改用白走廊最宽的那条（`chosen_by="gap"`）。史記写本 U-Net 把上字底横、下字头判给扁字（畫/一、靈/七），Step4 照切线分墨 一→二；史記 25 页＋58 页改 11 个切点，看图 9 对 2 持平。关时殿本 vol30、全唐文 020、史記 09 row_segment 逐字节同，code_equiv `_GAP_GUARD_1117`。`scripts/code_equiv.py check` 基线检出链接本机 models/（A22，SJ r76，11-17）。

- PATCH：`scripts/seg_pins_check.py` 加第 1b 节钉子列几何：压墨（钉子格线劈字，判据同 seg check `cut_through`，过 U-Net 裁判，强／中档算问题）与一格跨两字（`eval/seg_screen.two_glyphs`：格高 ≥1.2 倍字高、格里墨分两段各 ≥0.3 倍，或墨跨 ≥1.1 倍且断开）；`--geo-hint-only` 降成提示。只改检查工具，不动 Step 指纹（A22，SJ r76 切分审计，11-17）。

- PATCH：seed_admit 书级减法参数 `group_flow_exclude`（如 `[shi]`）：从 `group_flow`（缺省全部 flow 组）减掉点名的组，免得书配置抄全名单；缺省空不进参数 dump。殿本 vol28 16 页 seed_admit 逐字节同，code_equiv `_GF_EXCLUDE_1116`（A22，史記 勢𫝑，A24 定方案①，11-16）。

- PATCH：`scripts/train_glyph_sim_cnn.py` 支持几本书合训 5a 相似度 CNN（`--db` 给多次，同码位跨书合一类；`--per-book-classes` 按书分类）、`--resume` 按轮存档续训、`--limit` 每书限例数、`--threads`；单书用法与结果不变。`scripts/eval_sim_bench.py` 加 `cnn` 子命令（`--model <权重> --name <分数名>`）给一份 CNN 权重出逐对分。只动 scripts，不改 Step 指纹。实验结论见 ai-team `跨书通用底座-2026-11-16.md`，用法见 guji-manager `doc/参考/5a相似度模型.md`（OCR 研究 Project，11-16）。

- PATCH：`table_cols` 正文只剩一列的页（史記 11:193）周期门槛下限改 1，不再整页拒（估不出走 period_prior 兜底）；文档写清列号是图上右起（产物 quad 右上原点）；A20 两处小毛病（常量位置、冲突报错打全 dict）。殿本、全唐文、北行 column_gate 逐字节同，code_equiv `_TABLE_COLS_ONE_1116`（A22，SJ 11-16 实测）。

- PATCH：半文半表页按列标表格 `page_kinds.table_cols: {页: [列号…]}`（GUJI-772，SJ 台账 R030，A20 定方案；A22）：翻成 `column_gate.table_cols`（缺省空不进 dump），点名列拒收（拒因 `table_column`，GateLevel L0t），不进列宽中位与页级周期、门槛扣表格列数，Step3 出 ok=False、闸3 拒因同名，不进待审单；其余列照正文切。殿本 vol28、全唐文 020 各 16 页、北行 8 页两道闸逐字节同，code_equiv `_TABLE_COLS_1116`。

- PATCH（数据）：`config/variants/local_edges.json` 补 16 条兄弟异体无向边（㕘／叅、𡚁／獘、𢑱／彛、𥪡／䜿、嵗／𡻕、𨽻／隷、𥗤／𡕎、滙／𣾀、𠫊／㕔、𨚫／却、𦊨／𦊕、𩛻／䬤、藳／藁、駵／𩤃、𫾻／敭、𣢾／款），`variants.json` 同步加这 16 对的 `local:keben` 标签（按 build_variants 3.5 的逻辑只补这 16 对，没有重拉上游）。来源：候选召回线三书人裁 5b 冻结集，清单在 ai-team `domain/CV/字形领域/大字符集候选召回-2026-11-15/关系库补边清单-2026-11-16/`，Sheldon 11-16 人审定补 A 档。**hanzi 核心包没有重建**（`config/hanzi/` 现版只含 1 条 local:keben，11-06 加的 14 条也不在里面），`HanziDB.family()` 要等重建后才看得到。共用异体表变了，各书用到关系图的步指纹是否变未测。

- PATCH：seed_admit 书级参数 `semantic_extra`（「异体=正字,…」，缺省空不进 dump；A22，史記 r71）：叠在 VariantMap 之上补语义对，只管语义层、放行字照旧是刻形。史記 圗 不在 `variants.auto.tsv` 里，异体护栏认不出 圗、`variant_rank` 调不到，8 格照整理本放成 圖；史記配 `semantic_extra: 圗=圖` 即可。没改共用异体表（那样各书 seed_admit 指纹都变、钉语料的册要改钉）。殿本 vol28、全唐文 020 各 16 页 seed_admit 逐字节同，code_equiv `_SEM_EXTRA_1116`。

- PATCH：seed_admit `follow_ref` 变体遍跳过书级钩子 `variant_rank` 按刻形放的格（史記 r71：来 14 格、圗 8 格被改回整理本 來／圖；SJ 11-16，A22）。钩子缺省 None 时没有这种格：殿本 vol28、全唐文 020 各 16 页 seed_admit 逐字节同，code_equiv `_FR_KEEP_VR_1116`。

- PATCH：seed_admit 异体护栏书级钩子 `follow_ref_hooks.variant_rank`（史記，Sheldon 11-15 定 圗兾凢来 不并码位归一、改流水线放行；SJ 请求，A22）：三通道本要以 `cand_variant` 拦、`variant_norm` 也不放时再问书仓一次，钩子拿到异体在现字（名次 0）与库前 topk 名的名次，返回与放行字语义同的字就放，证据记 `lane.variant_rank=hook`、`variant_from`、`variant_ranks`。缺省 None 不调：殿本 vol28 16 页、全唐文 020 16 页 seed_admit 逐字节同，code_equiv 已登记 `_VR_HOOK_1116`、指纹不变。史記书仓覆盖了 follow_ref_hooks，照常过期；史記走 patch 线的话要把本改动 cherry-pick 到 patch 线并按本线哈希补登。

## [0.7.49] - 2026-11-16

- 发版说明（ZM 11-16，殿本 patch 线）：v0.7.42 + #1587（row_segment 1.51 闭口方框字不当框线），PATCH。基于 v0.7.42，不含 v0.7.43–48 与 dev 上其他改动；tag 在 main 合并提交（PR #1597）；dev 以 `-s ours` 合回、树不变（#1587 已在 dev 上）。

## [0.7.46] - 2026-11-16

- 发版说明（A31 11-16，SJ 史記 patch 线）：v0.7.45 + #1583（status 过期原因分出「语料钉变了」），PATCH；不改 Step 指纹，无 code_equiv 登记。tag 在 main d73f7e4。dev 上 #1583 已在 `## [未发版]`。

## [0.7.45] - 2026-11-16

- 发版说明（A31 11-16，SJ 史記 patch 线）：v0.7.44 + #1580 移植（A22 分支 a22/semantic-extra-0744 9d9f43b），PATCH，不含 dev 线 v0.7.40／v0.7.42。tag 在 main 合并提交（PR #1581）；dev 以 `-s ours` 合回、树不变，只追加 code_equiv 本线哈希登记 `_SEM_EXTRA_0744`（seed_admit be2ed592→ffceeab9）。

## [0.7.44] - 2026-11-16

- 发版说明（A31 11-16，SJ 史記 patch 线）：v0.7.43 + #1576（A22 移植分支 f5f1a97），PATCH，不含 dev 线 v0.7.40／v0.7.42。tag 在 main 合并提交（PR #1577）；dev 以 `-s ours` 合回、树不变，只追加 code_equiv 本线哈希登记 `_FR_KEEP_VR_0743`（seed_admit 1f3cc925→be2ed592）。

## [0.7.43] - 2026-11-16

- 发版说明（A31 11-16，SJ 史記 patch 线）：v0.7.41 + #1573（`follow_ref_hooks.variant_rank` 钩子），PATCH，不含 dev 线 v0.7.40／v0.7.42。tag 在 main 合并提交（PR #1574）；dev 以 `-s ours` 合回、树不变，只追加 code_equiv 本线哈希登记 `_VR_HOOK_0743`（seed_admit 1f3cc925→ebd54cc7、follow_ref_hooks a73e9aaf→76f1e160）。

## [0.7.42] - 2026-11-15

- 发版说明（A31 11-15，dev 线）：dev 头 `0cb4065`＝v0.7.40 + #1565（`sb-否決-卜-史記` 补 4 条），PATCH。只改 `config/groups/sb/rules.yaml`，代码指纹与 v0.7.40 同。**钉 corpus 的册（殿本、全唐文）改钉前别升含 #1558 的版本（v0.7.40 起）**：先改钉底库 **b27**（Ops 出，rev 1011430；＝b24／b25 只改 sb/rules.yaml，含 #1558＋#1565；**不是 b26**，b26 是史記 patch 线的底库），`guji corpus pin --same-output-as <旧总号> --note '<证据>'`（配 manager ≥0.4.50），五步不过期；还钉 b24/b25 的册在本版上报 CorpusDrift。证据：A22/A24 回测 #1558 殿本五份整理本 0 变化、全唐文 kanripo 23530 处 0 变化；#1565 殿本、全唐文 0 变化。史記两次共 23 处卜判十→弃权。史記走 patch 线 v0.7.41。
## [0.7.40] - 2026-11-15

- 发版说明（A31 11-15，dev 线）：dev 头 `ea45a81`，基于 v0.7.37，PATCH。带 #1561（语料等价登记 `same_output_as`，殿本／全唐文改钉 b25 要用）、#1558（sb 组 `sb-否決-卜-史記`）、#1553（part_shape，缺省关）、#1554（variant_norm，缺省 None，已登等价）、#1557、#1551／#1552（只动 eval）。代码指纹：seed_admit、follow_ref_hooks 经 code_equiv 与 v0.7.37 同；**但** `config/groups/sb/rules.yaml` 变了：钉了 corpus 的册（殿本、全唐文）起跑报 CorpusDrift 拒跑，须改钉底库 b25（Ops 已出，与 b24 只差这一个文件），各册 `guji corpus pin --same-output-as <旧总号> --note '<证据>'`（要 manager ≥0.4.50）则五步不过期；没钉 corpus 又用 sb 组的册 seed_admit 过期。史記走 patch 线（v0.7.38／v0.7.39 见下），本版不给史記。
- PATCH：sb 组手写否决 `sb-否決-卜-史記`（A24 11-15，史記 r68，#1558）：史記卜组 21 格人读为卜被 sb-十-r1/l1 误判十，加具体上下文否决、整格弃权。**下次 dev 线发版须知（A22 11-15 更正，取代原「指纹会变、被判过期」的说法）**：code_equiv 登记不了 `config/groups/sb/rules.yaml`（它走数据路进指纹）。殿本、全唐文都钉了 corpus，发版后起跑前 `require_pin_clean` 会因 rules.yaml 与所钉底库清单不符报 **CorpusDrift 拒跑**。处理顺序：①发 dev 线新版 cv（带 #1561）＋ manager（带 #584）；②出新底库，**只含 sb/rules.yaml 这一处差异**，不夹带别的；③各册（殿本十册、全唐文各册）单独 `guji corpus pin` 改钉，加 `--same-output-as <旧总号> --note '<回测证据>'`，读语料的五步（glyph_match、rare_candidates、context_decide、align_ref、seed_admit）就都不过期。证据：A22/A24 回测殿本五份整理本 0 变化、全唐文 kanripo 23530 处 0 变化，最好再补一册几页 seed_admit 逐字节对比。改钉前这两本书在新版上跑不了。没钉 corpus 又用 sb 组的册（若有）仍会因 group_flow_fingerprint 变而过期。史記不登等价、照常过期。史記 patch 线已单独发 v0.7.39（= v0.7.38 + #1558 + #1557）。
- PATCH：seed_admit 异体护栏书级钩子 `follow_ref_hooks.variant_norm`（史記 r68，SJ／A24 11-15，A22）：三通道 `cand_variant` 拦前最后问书仓一次，返回与放行字语义同的字就放（本书已归一的异体）。缺省 None 不调，殿本 vol28 16 页 seed_admit 逐字节同，code_equiv 已登记、指纹不变。
- PATCH：语料等价登记（A22 11-15，答 A31「sb/rules.yaml 这类规则文件改动能否登记等价」）：`corpus_pin.append_pin(..., same_output_as=M)`（manager `guji corpus pin --same-output-as M`）让册的新总号沿用总号 M 的语料指纹，读语料的五步不判过期；按册登记（钉子账是每册的），note 必须写证据，登记时记下两版清单差异条目、取指纹时再核，对不上报错。不登记的册行为不变，现有指纹逐位不变。
- PATCH：`scripts/check_code_equiv_monotonic.py` 改为执行 code_equiv.py 取 ENTRIES（原正则只认单引号写法，漏读 194 条，A31 11-15 报的 cut_select／seam 三条断链是误报）；补抄 v0.7.24／v0.7.28 两条 align_ref 中间哈希（A22 11-15）。不动指纹。
- PATCH：seg check 加字内落缝检查 `inner_gap`（史記 R002，A22 11-14）：格线挨着对不上参校字且没放行的格、落在字内窄白缝，旁边另有宽得多的字缝（宮的两口之间、主／言的点与身之间）。只动 eval（`seg_screen`、`seg_screen_run`），不进 code_deps，产物与指纹不变；manager 记 GAP 结构旗。
- PATCH：`inner_gap` 加同段窄缝线 `chain`、报页坐标（SJ 11-15）：从报出的线往上下连着落在窄缝（或正落在本线该挪去的缝）的线一并列出；seg check 挪线建议给页 y（列窗每轮可能变）。只动 eval，产物不变。

## [0.7.39] - 2026-11-15

- 发版说明（A31 11-15，SJ 史記 patch 线）：v0.7.38 + #1558（sb 组手写否决 `sb-否決-卜-史記`）+ #1557（code_equiv 只增检查修读登记，只动检查脚本与登记、不动产物），PATCH，**不含** #1432/#1437、#1467 及 dev 上其他改动（v0.7.34–v0.7.37 是 dev 线，本线不带）。#1558 原样 cherry-pick dev 8475e60，只改 `config/groups/sb/rules.yaml` 一行，进 `seed_admit.group_flow_fingerprint`，用 sb 组的册 seed_admit 指纹会变；**不登 code_equiv**（对史記是真实行为变化）。#1557 本线原无 `scripts/check_code_equiv_monotonic.py`，整份取 dev 版；登记只追加 A22 那两条 align_ref 中间哈希（本线 align_ref 哈希 a2bc661c 不在其中，不改本线任何指纹）。
- PATCH：sb 组手写否决 `sb-否決-卜-史記`（A24 11-15，史記 r68）：史記卜组 21 格人读为卜（以卜有求、卜有憂、周公卜三龜等）被 sb-十-r1/l1 误判十，加具体上下文否决、整格弃权。A22/A24 回测：殿本五份整理本 0 变化，全唐文 kanripo 23530 处 0 变化，史記 daizhige 仅 21 处卜由「判十」改「弃权」。
- PATCH：`scripts/check_code_equiv_monotonic.py` 改为执行 code_equiv.py 取 ENTRIES（原正则只认单引号写法漏读登记，cut_select／seam 三条断链是误报）；补抄 v0.7.24／v0.7.28 两条 align_ref 中间哈希（A22 11-15，#1557）。不动指纹。

## [0.7.38] - 2026-11-15

- 发版说明（A31 11-15，SJ 史記 patch 线）：v0.7.33 + #1554（seed_admit 异体护栏书级钩子 `follow_ref_hooks.variant_norm`），PATCH，**不含** #1432/#1437 及 dev 上其他改动（v0.7.34–v0.7.37 是 dev 线，本线不带）。原样 cherry-pick，code_equiv 登记 seed_admit、follow_ref_hooks 两行（哈希按本线重算，逐字节同证据是 dev 上殿本 vol28 16 页）。
- PATCH：seed_admit 异体护栏书级钩子 `follow_ref_hooks.variant_norm`（史記 r68，SJ／A24 11-15，A22）：三通道 `cand_variant` 拦前最后问书仓一次，返回与放行字语义同的字就放（本书已归一的异体）。缺省 None 不调，殿本 vol28 16 页 seed_admit 逐字节同，code_equiv 已登记、指纹不变。

## [0.7.37] - 2026-11-14

- 发版说明（A31 11-14，全唐文 QTW 要）：dev 头 `61fd9ed`，基于 v0.7.36，PATCH。主要为带上 #1548（wu_shape 收紧，替掉 v0.7.36 里 #1540 的库前 3 名补放）；另含 #1545（seg check 格高离群，只动 eval）、#1546＋#1547（互相抵消）、#1544／#1527（doc）。史記 patch 线不带这些。

- PATCH：seed_admit `group_flow_wu_shape`（嗚鳴书级刻形判法）只判本格字（库首位）是 嗚鳴 的格，去掉 #1540 的「字形库前 3 名有嗚鳴也补放」（全唐文 t1 实测这样放进的 21 格全是 鴨鵝鳩塢 等右边是鳥／烏的别字，3 格错成鳴）。开关缺省关，不开的书产物与指纹不变；全唐文 020 f5 包 20 页 code_equiv 逐字节相同已登记（#1548）。
- PATCH：seg check `cell_size`（格高离群）在格贴墨切的列（roster：职名、卷端题署）里，矮格离上下字一个字距、上下留白不窄、邻格高正常时当整字扁字不报（史記 r61 闸误报 35:15:8 等 5 列「史記卷一百N」的「一」，台账 R019）。只动 eval，产物与指纹不变。史記 r61 01/35/40/42 矮格 135→60（去掉的看图全是整字），人钉尺子没丢真错，殿本 99 册只少 vol01:87:6 一格误报。

## [0.7.36] - 2026-11-14

- 发版说明（A31 11-14，全唐文 QTW 要）：dev 头 `cbd4fa8`，基于 v0.7.35，PATCH。含 dev 上已合未发的 #1534（row_hooks `jiazhu_pair_ok`、`jiazhu_heads` 传 ruler）、#1535／#1536／#1537／#1538（seg check：align_drift 及收紧、CHECKS 补登记、劈字弱档）、#1539／#1540（wu_shape 嗚鳴书级刻形判法及护栏）、#1541（row_hooks `edge_frame_only`）。row_hooks 两钩缺省不调，殿本 fixture 产物与指纹不变，code_equiv 已登记；seg check 只动 eval。全量测试 54 失败＋3 错，与 v0.7.35 基线逐条相同（缺 guji-manager）。史記 patch 线不带这些。

- PATCH：Step3 行切分书级钩子 `row_hooks` 加 `edge_frame_only(gray, spans, content_x, border_top, border_bottom, period, ink_threshold)`：补认「列端格里只有版框线」，与 P5 缺省判据（`seg/profile.frame_only_edge_cells`）取并集，照样记空、打 frame_line（全唐文台账 R018：none 页空列首格把上框粗条＋细线切成「一／幸／士」，粗条离 border_top 远过 0.2 格高，或这列没有 border_top）。缺省 None 不调，殿本、史記产物和指纹不变；row_segment、row_hooks 登 code_equiv。

- PATCH：seg check 劈字 `cut_through` 加弱档（A22 11-14，SJ 看图「劈字中多是笔画相触」）：中档里挪不到 `CUT_WEAK_MOVE`＝0.33 格高的记「弱」，manager 只当提示。史記 r59 20/37/41/42 整册：中档 67 条里 49 条变弱，有劈字旗（强／中）的列 71→30；r59 之后人钉的 77 列召回不变（41:76:2、41:87:7 只有中档，挪 0.35／0.39 格高，仍是中；弱档里的 37:152:3 另有对位串错）。只动 eval，不影响产物。
- PATCH：修 #1535 漏登记：`align_drift` 没进 `seg_screen_run.CHECKS`，有对位串错报出的册 `guji seg check` 直接 KeyError（A22 11-14）；加测试守卫 rows 用到的检查名都要登记。
- PATCH：seg check 新检查 align_drift「对位串错·疑整列错位」（史記台账 R017，A22 11-14）：一列里连续 ≥3 格对不上参校字（至少一格没放行）、劈（列中没配到参校字的格挨着没放行的对不上格）、或没放行且对不上的格 ≥3；只读 seed_admit／align_ref／glyph_match，不加步骤、不进产物指纹。史記 r59 切分线钉的 33 列报 23 列，全书非钉子列报 172 列；殿本 4 册报 3 列。
- PATCH：seg check 对位串错 `align_drift` 按 SJ 切分线抽看收紧（A22 11-14，史記 R017）：散在单格对不上不再报，要劈（n 挨 b）、连续两格没放行对不上且全列 ≥3、或连续 ≥5 格对不上；考證列（○／考證）不查；同页报出 ≥3 列的 value 加 `page`（整页的事，manager 降成提示）。r59 172→87 列（结构 75），切分线 23 列全留；殿本 4 册 3→1。只动 eval，不影响产物。

## [0.7.35] - 2026-11-13

- 发版说明（A31 11-13，全唐文 QTW 要）：dev 头 `c57b7968`，基于 v0.7.34，PATCH。只多 #1531（`group_flow_ruling_first` 在线模式 `GUJI_LLM_ONLINE=1` 时不先查，只给只读裁定库用；补复核按裁定改字的测试）。缺省关，code_equiv 已登记，没开名单的册产物不过期。

- PATCH：seg check 新增 `block_tall`（殿本 vol06 147:3:3「也」，ZM 11-13）：cell_shrink 字块高 ≥ 本格 row_segment 格高 1.35 倍（且多 24px 以上）的格单独报（列末格不查）。cell_size／page_pitch 只比格线高度，格线对而字块连上贯穿长竖线时都不报；原先只有 `Lv` 被归「公用清格」漏掉。殿本 vol06–10 现行包扫出 06:147:3:3（格高 128、字块 427）、07:133:7:3（印章压空列）、07:5:2:1（1.36）。只读工具，不进产物指纹。

- PATCH：新增 `scripts/orphan_rulings.py` 孤儿人裁普查（ZM 11-13）：human_chars 的「N 条页表 rev 不符不采信」把旧代迁移事件、有现行孪生的原始事件、**迁移时对不到新格的原始事件**混在一起；脚本只列最后一类（换源前的定字人裁、没有现行代孪生），按册出 TSV 交册线复核。仅维护脚本，不进产物指纹。

- PATCH：seg check 格高／夹注宽离群按参校字证实豁免（史記台账 R011／R013，A22 11-13）：`eval/seg_screen` 的 cell_size、page_pitch、half_width 离群格，参校字落在字形匹配前 3 名、邻格无反证的不报，记 `geo_ref_ok` 表；Step3 挪过格位表的列不豁免。只读工具，不进产物指纹。

- PATCH：换单落票核对两种票都读（ZM 11-13，第五册 005-r13 的 25 票漏落）：`republish.old_rev_votes` 原先只读按单版记的票（`?rev=`），且没令牌又没快照时静默当 0 票；现在同时读按单版票和按条目票（`?items=1`，换成现行格号），读不到来源就停。换单门 `votes_gate`、`proof_cycle`、`text_release` 都经它。脚本改动，不进产物指纹。

- PATCH：wu 嗚鳴 规则修正（QTW 回测 130 格，A31 11-13）：ming-禽獸聲、ming-器聲 加 `(?![呼乎咽哉])`，「蕭瑟鳴呼」「之鶴鳴呼」不再与 wu-嗚呼 冲突，判嗚。只改 `config/groups/wu/rules.yaml`（底库文件，要出新底库）。

- PATCH：字组 wu 嗚鳴（全唐文 QTW 经 Ops 转，A31 11-13）：本书嗚的刻形与库里鳴的刻例看图分不出，按文意定（L1 规则→L2 表→L3 裁定库，未决的问进 llm_queue），补放＋复核，文意 strong 才改字。**放进 `registry.OPT_IN_GROUPS`，需点名才开**（册配置 `group_flow` 写缺省名单＋`wu`），没点名的册产物逐字节不变，code_equiv 已登记 `groups.registry`。新增底库登记文件 `config/groups/wu/rules.yaml`（corpus-registry），钉了语料总号的册要配新底库后再钉。顺带修 `test_codepoint_groups_flow_only` 漏算 OPT_IN_GROUPS（zw 起就红）。
- PATCH：恢复 #1488 误删的 code_equiv 登记（align_ref f235b50d、align_ref_coord 9de0c6ed、row_segment 6dde638e、row_segment_pagemap a71017d1 四条），补入 v0.7.17 线的 row_segment fb60a8eb；新增 `scripts/check_code_equiv_monotonic.py`（登记链只增不减检查），版本号规矩加一条。只动登记表与脚本，不改任何 Step，产物指纹不变（A31 11-13）。

- strokes 加 `ink_gap`（沿两点连线量落墨比例与最长断口，「笔画接不接」）、`ClassStats.max_z`／`llr_decide(max_z=)`（离哪一类都远就弃权）；L1 纯算法，不被 Step 引用，不动指纹。全唐文已放行 日曰／己已巳／千干 6,450 格按册留出，见 ai-team 笔画识别-研究 扩组2（A23 11-13）。
- PATCH：重跑后覆盖逻辑清查（ZM 11-13，只动 scripts/zhengli，不进任何 Step 指纹）：①`proof_cycle.human_chars_of` 改调 `feedback.lookup.human_chars`（过绑定表，对沙箱产物算），换图源后失效的老人裁不再被当成「被机器推翻」（殿本 vol03／05／08／09／18／20 线上单有 14 条这类假复审）；机器推翻人裁的复审行第 4 列带上旧人裁的字（出单门归一比对、网站「已有判断」靠它）。②`republish.py` 加 `sheet_gate`：push 前跑 guji-manager `review.sheet_audit`，机器无字当推翻人裁、失效旧人裁当被推翻、码位归一后同字、锚点格混进判字单、重复格都拦（`--ack-sheet-audit "<原因>"` 放行）；prep 把体检写进差异单。③锚点类待审格（A01/A02）随 manager 改放待审单旁表 `anchor_cells[]`，不进判字用的 `cells[]`。需 guji-manager ≥ 0.4.46。

- PATCH：align_ref `coord_dp` 加书级参数 `coord_dp_skip_cost`（缺省 0 不进 dump）：每次跳过扣分＋整理本字在前几名候选里记 0.5 分，不再为一处载体字吻合把整列整理本字错开一格（史記 r53 33:101:5、35:84:2、37:194:3 错放）。align_ref、align_ref_coord 的 code_hash 变，已登记 code_equiv（关着时指纹值不变）（A22 11-13）。
- PATCH：row_segment 的 pins 档格位表指纹与夹注参照指纹只算本册钉位点名的 daizhige 源文件（史記 0244.jsonl 入库不让 01–17 册过期；#1463）。row_segment、row_segment_pagemap 的 code_hash 变，已登记 code_equiv（指纹值不变）。
- 切分筛查加 page_pitch（正文格高对本页中位：整列偏 >10%、单格 ≥1.5／≤0.6 倍）、half_width（夹注半格宽对本册中位 0.7–1.4、同号 a/b 宽差 >30%），只读产物、不进指纹（A22 11-12）。
- scripts/seg_fork_drift.py 加 `--ws <书仓>`：比书仓 code/ 覆盖模块与 cv 缺省实现（分叉点取书仓文件首次提交时刻），整份同缺省时提示可去掉覆盖。

## [0.7.34] - 2026-11-13

- 发版说明（A31 11-13，全唐文 QTW 要）：dev 头 `e1b1505d` 的正式版（dev 线，接 v0.7.31；v0.7.32／33 是史記 patch 线不在这条链上），PATCH。含 #1526（seed_admit 书级 `group_flow_ruling_first`：名单里的字组文意先查对话裁定库，缺省空＝关，不进参数 dump；全唐文 book_defaults 加 `group_flow_ruling_first: [jys]` 才开）、#1517（follow_ref 钩子 rival_skip，缺省不调）、#1523（align_ref `coord_legacy_line_guard`，缺省关）及 seg check／脚本类改动。缺省关的新开关都已登记 code_equiv，没点名的册产物不过期。底库文件没变（相对 v0.7.31），不用配新底库。

- PATCH：align_ref 书级开关 `coord_legacy_line_guard`（缺省关，A22 11-13，史記 r60 37:2:6）：参校本一列缺字时现役 difflib 按整页字流把图上多出的字配到别行同字、下一列整段错配，坐标对位被冲突闸整列退回。开了以后列↔行已定的列里，现役 equal 字不在本列整理本行里的格不当现役证据，坐标给了字的改坐标字。关时殿本 vol60、史記 37 全册逐字节同（code_equiv 已登记）。

- PATCH：seed_admit `follow_ref` 加书级钩子 `impl/keben/follow_ref_hooks.rival_skip`（缺省 None 不调）：书仓覆盖后，算领先差时指定的字不当对手（史記同族第三形 吴呉吳、嵗歳歲，SJ 请求、A24 定规则，实现进史記书仓 code/）；钩子经 `facts(a, b)` 拿关系层事实；被排除的字记 `lane.rival_skip`。cv 不加开关。code_equiv 已登记，殿本 vol28 16 页逐字节同，seed_admit code_hash 不变（A22 11-13）。
- PATCH：重生成 `doc/4-定字/字组/字组总表.md`（wu 嗚鳴 那行我手写过，和注册表生成的对不上，manager 的比对测试红了）。只改文档（A31 11-13）。

## [0.7.31] - 2026-11-13

- 发版说明（A31 11-13，全唐文 QTW 要）：基于 v0.7.30，只多 #1512（wu 规则修正，只改底库文件 `config/groups/wu/rules.yaml`）。PATCH。**要配新底库（b24）后再 `guji corpus pin`。**

## [0.7.30] - 2026-11-13

- 发版说明（A31 11-13，全唐文 QTW 要）：dev 头 `018f9d57` 的正式版（基于 v0.7.29，只多 #1508 lookup 分片不存在不报错、#1509 字组 wu 嗚鳴），PATCH。**wu 需点名才开**（册配置 `group_flow` 写缺省名单＋`wu`），没点名的册产物逐字节不变，code_equiv 已登记 `groups.registry`。**新增底库登记文件 `config/groups/wu/rules.yaml`，钉了语料总号的册在 v0.7.30 上起跑前要配新底库后再 `guji corpus pin`。**

- PATCH：`lookup._shard_items` 分片文件还不存在（FileNotFoundError）按「没有人工指定」返回空表，不报错；只有真读坏了才报（接 #1506，manager CI `test_resolved_cuts_empty_when_store_unavailable` 暴露）。（ZM，11-13）

## [0.7.29] - 2026-11-13

- 发版说明（A31 11-13，覆盖逻辑线／各书要）：dev 头 `f509b605` 的正式版，PATCH，**含 #1467**（row_segment 1.50 大印印边墨，row_segment 起判过期）、#1505（字形库重绑尊重作废标记，改产物、不登等价）、#1503／#1504／#1506（republish 出单前查原图、bind_check 用正式 book_bindings、lookup 读不到分片／绑定表时报错，`GUJI_LOOKUP_LENIENT=1` 可回退），以及 snap_cut／cut_through／stroke_veto 等 dev 上已合的其余改动（均缺省关）。不是史記 patch 线（史記钉 v0.7.18），钉不钉由各书自己定。

- PATCH（改产物）：`feedback/lookup.py` 读人工指定分片（抬头/列数/夹注单列/粘连列切线）和 `human_chars` 的绑定表时，读不到不再悄悄退回空表／按格号，改为报错（`GUJI_LOOKUP_LENIENT=1` 可退回旧行为并打警告）。此前这些静默回退会让人的指定在重跑里悄悄失效、之后又冒出来。（ZM，11-13）

- PATCH（改产物）：`rebind_library_shapes`（字形库人裁重绑）尊重作废标记：字形库 `human_stale_*`／`stale_verdicts.tsv` 撤下之后没有再裁的格，库里那份不再顶上。此前重绑只看该格号最新事件的锚，误锚的人裁（vol01 182:9:15a「宅」）撤下后仍会在重绑时落回去。（ZM，11-13）
- PATCH：republish `bind_check`（出单时“人裁绑定：N 条 {…}”那行，也是 id_mismatch／unbound 的来源）改用正式的 `book_bindings`（带字块图缓存／现切、字形库、补锚档），不再用几何口径的 `compute_page(cache=_NoCache)`——后者没图可比，没有框的老人裁一律判 unanchored（vol04 报 631 绑不上，实际 570 valid；补上 109 条 cellvotes rebase 迁移事件的框后 679 valid）。（ZM，11-13）

- PATCH：republish from-pack/issue 出单前查原图在不在（`need_source_images`）：人裁绑定要现切字块图比像不像，原图没拉时 vol04 682 条只绑上 51（拉了原图后 570），老人裁被静默判成 unanchored。现在没原图直接停并提示 `guji source pull`。读者侧冒烟的 HEAD 请求带 Referer（data.openguji.com 图防盗链，无 Referer 一律 403，云端容器里必误报）。（ZM，11-13）

- PATCH：seg check `cut_through` 的「挪得开」从降到原位 1/10 放到 1/4（`CUT_KEEP` 0.1→0.25，A22 11-13）。史記人裁格框尺子（37 册 116 列，去掉人裁重切 1,855 条格线；人挪过且原线劈字 58 条）：报出 23→33 条，报出的里头人也挪过的 86%→81%。顺带量了 U-Net 裁判：58 条里认人线 46（门槛 0）→54（0.05），#1496 的护栏门槛有独立佐证。只读产物，不进指纹。
- PATCH：snap_cut 整字护栏门槛 `seg.cut_select.MOVE_TOL` 0→0.05（A22 11-13）：史記 42 册 9 页 snap_cut 原拦下 15 条，Sheldon 看图修钩尖笔尾的 9 条该放（一致率只掉 0.002–0.043：武丁、殷本、屬爵、以争、釐、善、義、江夏…），挪进字内白缝的 6 条该拦（掉 0.055–0.18：之×2、帝辛、忠、魯、之士）。放到 0.05 后多放行 8 条、之士照拦。snap_cut 关（殿本、全唐文）逐字节不变，cut_select code_hash 变，已登记 code_equiv。
- PATCH：seg check `cut_through` 的 U-Net 裁判门槛从「挪后一致率比原位高 0.02」改成「掉不超过 0.09」（Sheldon 11-13 看史記 42 册 16 条：挪坏 5 条一致率都掉 ≥0.105，挪好 11 条多数只掉 0.01–0.08）：史記 9 页 3→9 条全对、挪坏的全拦；殿本 vol30 1→5 条。只读产物，不进指纹。
- PATCH：`guji seg check` 加 F6 `cut_through`（格线劈字，A22 11-13，Sheldon 同意并进；量法出自 SJ 史記 r54）：相邻两格分界按连通块量切割量（Step3 选了折线按折线量），≥0.025 格高² 且 ±0.4 格内能挪到原位 1/10 以下，再过 U-Net 归属裁判（挪后一致率比原位高 0.02）才报，一条线一行、value 强｜中；没 torch／权重不跑、summary 注明。殿本 vol30 全册不过裁判 33 条看图几乎全是两字相粘处格线本来对（最省墨处在字内白缝），过裁判剩 1 条；史記 42 册 9 页 16→3 条都真劈字；长钩尖伸进下格裁判也判归下格，查不出。只读产物，不进指纹。
- PATCH：snap_cut 整字护栏（防横点字劈开，A22 11-13）：snap_cut 开着时格线的每个去处先过 U-Net 归属裁判（新原语 `seg/cut_select.move_keeps_glyphs`：看上下两格整个窗口，挪后一致率不低于原位才许挪），不再挪进「一二三」「辛」「思」「魯」「爵」这类字的上下部件之间的白缝。史記 42 册 9 页 snap_cut=0.4：原挪 67 条里 15 条挪进字内白缝，护栏拦下 14 条（剩 1 条是相邻格线后挪造成的次序差），放行的都落在字缝。snap_cut 关（殿本、全唐文）逐字节不变，row_boundaries、cut_select 的 code_hash 变，已登记 code_equiv。
- PATCH：seed_admit 加笔画反向护栏 `stroke_veto`（书级模型路径，缺省空＝关、不进参数 dump、行为不变；新模块 `groups/stroke_veto`，用 #1474 的笔画识别）：已放行非人裁格，放行字在 己／已巳、千／干 组里而笔画判出另一类 → 降审，doubt `stroke_veto`（全唐文形近字线 11-13：扩组2 001–030 放行错 24 格笔画全判对）。
- PATCH：row_segment 书级参数 `snap_cut`（格高倍数，缺省 0＝关、不进参数哈希；GUJI-771，史記 r54 格线劈字，A22 11-13）：格线定下后，仍劈着字的内部格线按墨块切割量（`seg/seam.cut_cost_profile`／`cut_cost_sides`，新原语）在 ±snap_cut 格内挪到切割量最小处，只往被劈小截那边挪；去处护栏 `snap_gap_ok` 留给字内白缝判据。史記 42 册 14 页 snap_cut=0.4：强档劈字 49→0、中档 247→122；37 册 12 页 45→8；格号不变。row_segment、row_boundaries、seg.seam 的 code_hash 变，已登记 code_equiv（关时逐字节同）。
- PATCH：row_segment 1.50 表说整列空的列记空认大印印边墨（`_in_seal(stain_ink=True)`）：格与大印框重叠不到一半、但格里 ≥70% 的墨（按连通块）落在印框里也记空；有字的列、丢字、挑格网仍按框重叠。史記 r53 印边压相邻空列碎格（SJ 11-13）。row_segment code_hash 变（不能登记等价）：史記 42 册 78 个大印页 6 页变（5 页假字格改空、1 页空列格线挪）；殿本 15 册 23 个大印页逐字节同；全唐文 005–011 无大印。

## [0.7.27] - 2026-11-13

- 发版说明（A31 11-13）：v0.7.26 + #1496，PATCH，不含 #1432/#1437、也不含 #1495（依赖 #1494 的 cut_through）。dev 已含 #1496，本条仅补记发版。

## [0.7.26] - 2026-11-13

- 发版说明（A31 11-13）：v0.7.25 + #1492，PATCH，不含 #1432/#1437（史記 patch 线用）。dev 已含该改动，本条仅补记发版。

## [0.7.25] - 2026-11-13

- 发版说明（A31 11-13）：v0.7.18 + #1467 + #1490，PATCH，不含 #1432/#1437（史記 patch 线用）。dev 已含这些改动，本条仅补记发版。

## [0.7.24] - 2026-11-13

- 发版说明（A31 11-13）：v0.7.23 + #1474 + #1487 + seed_admit code_equiv 登记，PATCH，不含 #1463/#1465–#1468。dev 已含 #1474/#1487，本条补记发版；code_equiv 登记（stroke_veto 缺省关，seed_admit 代码指纹 ≡ v0.7.23）同步进 dev。

## [0.7.28] - 2026-11-13

- 发版说明（A31 11-13，ZM 殿本线）：v0.7.23 + #1497，PATCH，**不含** v0.7.24–27（史記线，含 #1467）与 dev 上的 #1432/#1437。
- `coord_conflict_drop_bad` 丢掉的冲突格，现役对位记录里的字改成坐标字（op 记 replace）：待审单的参校字显示坐标字，不再显示现役配错的字（殿本 vol05 1:4:1 周／撰）；现役字与库首选不再互证。开关关着行为不变。

## [0.7.23] - 2026-11-13

- 发版说明（A31 11-13，ZM 殿本 vol05 p1 列 4）：v0.7.22 + 下面一条，PATCH。
- `coord_conflict_drop_bad` 加稀疏列例外：同列现役 equal 只有冲突这一格、没有全同格、现役字不是邻格坐标字时，也只丢该格（原口径要全同格 ≥3）。开关关着行为不变。

## [0.7.22] - 2026-11-13

- PATCH：重跑后覆盖逻辑清查（ZM 11-13，只动 scripts/zhengli，不进任何 Step 指纹）：①`proof_cycle.human_chars_of` 改调 `feedback.lookup.human_chars`（过绑定表，对沙箱产物算），换图源后失效的老人裁不再被当成「被机器推翻」（殿本 vol03／05／08／09／18／20 线上单有 14 条这类假复审）；机器推翻人裁的复审行第 4 列带上旧人裁的字（出单门归一比对、网站「已有判断」靠它）。②`republish.py` 加 `sheet_gate`：push 前跑 guji-manager `review.sheet_audit`，机器无字当推翻人裁、失效旧人裁当被推翻、码位归一后同字、锚点格混进判字单、重复格都拦（`--ack-sheet-audit "<原因>"` 放行）；prep 把体检写进差异单。③锚点类待审格（A01/A02）随 manager 改放待审单旁表 `anchor_cells[]`，不进判字用的 `cells[]`。需 guji-manager ≥ 0.4.46。

## [0.7.21] - 2026-11-13

- 发版说明（A31 11-13，ZM 殿本 vol05 对位冲突整列退回）：v0.7.20 + #1478，PATCH，不含 dev 上的 #1463/#1465–#1468 及 dp_skip_cost。
- align_ref 加缺省关的书级开关 `coord_conflict_drop_bad`：「与现役对位冲突」的列，同列现役 equal 与坐标全同格 ≥3 且不少于冲突格数、冲突格没有整列错位迹象时，只丢冲突格、列照用（比 `coord_conflict_pair_only` 宽，不限 2 格、可相邻）。开关关着行为不变。

## [0.7.20] - 2026-11-13

- 发版说明（A31 11-13，ZM 殿本 vol01 001-r18）：v0.7.19 + 下面一条，PATCH，不含 dev 上的 #1463/#1465–#1468。dev 上同一修复为 #1476。
- `republish.py from-pack` 的 `bind_check` 和 `pending_route` 的「扣已裁」先剔除被后来人裁 `payload.overrides` 推翻的旧人裁：旧裁绑到别格（iou 低）或 unanchored 时，不再把新裁已生效的格误判成 id_mismatch 塞进 keep.txt、留在单上。只动 scripts/zhengli，不改 Step，code_hash 不变。

## [0.7.19] - 2026-11-13

- 发版说明（A31 11-13）：v0.7.16 + #1470，PATCH，不含 #1463/#1465/#1466/#1467/#1468。dev 已含该修复，本条仅补记发版。

## [0.7.18] - 2026-11-13

- 发版说明（A31 11-13）：v0.7.17 + #1468，PATCH，不含 #1432/#1437（史記 patch 线用）。dev 已含该修复，本条仅补记发版。

## [0.7.17] - 2026-11-12

- 发版说明（A31 11-12）：v0.7.15 + #1463，PATCH，不含 #1432/#1437（史記钉 v0.7.15 线用）。dev 已含该修复，本条仅补记发版。

## [0.7.16] - 2026-11-12

- 发版说明（A31 11-12）：v0.7.14 的后继，PATCH。v0.7.14 漏登 seed_admit code_equiv（#1452 改了 seed_admit 代码），已补（v0.7.14 与本版两条登记，A22 在史記 01 册 23 页验）；另含 #1456 `solo_coord_dissent`（缺省关）。含 #1432（alt_cut 备选格全同不出），钉本版的书若开着 alt_cut，row_segment 会过期。史記整书线钉 v0.7.15（v0.7.13 + #1452 + #1456，不含 #1432）。
## [0.7.14] - 2026-11-12

- 发版说明（A31 11-12）：dev 上 v0.7.13 之后的全部改动，PATCH；含 seed_admit `vis_ruling_half`（缺省关）。
## [0.7.15] - 2026-11-12

- 发版说明（A31 11-12，SJ 史記整书线要）：基于 v0.7.13，只多 #1452 `vis_ruling_half` 与 #1456 `solo_coord_dissent`（均缺省关、不进 dump），**不含 #1432／#1437**（史記开着 alt_cut，#1432 会让 row_segment 过期）。PATCH。seed_admit 的 code_hash 变化，缺省关的书已登记 code_equiv（史記 9 页逐字节相同），缺省关的书 seed_admit 不过期。
- seed_admit `vis_ruling_half`（书级，缺省关、不进 dump；A31 11-12，SJ 史記）：`group_flow_llm_skip_half` 开着时，有放行型看图裁定的夹注半格也能放行（裁定 cell＝当前格号、字＝整理本字、无 clipped／frame_residue／jiazhu_*／split_* 疑点；evidence.half=True）。金标 3 格 0 错。PATCH。
- 切分筛查新判据 `eval/seg_screen.odd_cell_heights`（表 `cell_size`）：一列里格高 ≥1.7 倍中位（多半两字并一格）或 ≤0.5 倍（一字拆两格）。在殿本 vol01 旧包（11-09）上量召回时发现：ZM 11-12 钉的职名页并格四列格高都是中位的 1.8–1.9 倍，原有判据只靠成串 FOR 抓到；整册 1724 列只有 6 列命中。不进指纹。
- `eval/seg_screen_run`：钉子列按产物的 `manual_cells` 旗认（产物早于钉子的列照普通列查），新表 `pin_stale` 列出「有 active 钉子、本页产物没用上」的列（要从 row_segment 重跑）。不进指纹。
- 切分筛查并进史記快筛的格级判据（`guji seg check` 用，《切分三方向》第 2 步）：`eval/seg_screen` 加 `ink_ledger`／`ledger_flags`（FOR、Lh、Lv）、`end_frame_hits`（Fend）、`patch_edge_lines`（Fpatch）、`jiazhu_wide`（JZW）、`pin_slots_diff`（钉子列只比格号）、`layout_slots_diff`（版式对格号，同数判过）；跑法搬进 `eval/seg_screen_run.py`（`scripts/seg_screen.py` 变薄壳，多出 cell_flags／pin_slots／layout_slots 三张表，缓存缺图现算）。原语 `seg/rules` 加 `vertical_rule_mask`／`horizontal_rule_mask`。殿本 vol01 6 页非钉子列格级 flags 与 SJ `tools/seg_check/seg_detect.py` 逐格相同。不进指纹，产物不变。
- 新原语 `seg/rules.py`：`long_rule_mask`／`strip_long_rules` 剥长直线（界行竖 200px、版框横线 0.85 列宽且至少 40px，参数在签名上）。史記 patch_clean、史記快筛、`eval/seg_screen` 原先各抄一份；`eval/seg_screen.strip_long_lines` 改调它（逐像素同，有单测）。不进任何 Step 指纹，产物不变。
- 切分人定覆盖统一读取入口 `feedback/seg_overrides.SegOverrides`（列级 manual-cells／抬头／column-slots／cuts／pins／solo／forced 一处读，`blocks_layout` 定哪些屏蔽格位表），row_segment 改用；row_segment 新书级钩子 `impl/keben/row_hooks`（`grid_adjust`／`jiazhu_heads`／`half_a_left`，缺省 None），全唐文可不再复制整份 row_boundaries。code_equiv 已登记（殿本 vol01 11 页、vol28 10 页逐字节同），**各书产物不过期**。
- row_segment `alt_cut` 备选与主切法有字格（框、种类、半边）全同、只差空格框或格号的不再出（SJ r43 09:194:5 闸判抬头一格、表是 0，备选格号 -1..14 被 seed_admit 选中、整列格号减一）。开了 `alt_cut` 的书参数 dump 加 `alt_cut_rev`，**只有史記 row_segment 起过期**；关着的书 code_equiv 已登记（殿本 vol28 15 页、全唐文 001 13 页逐字节同），殿本、全唐文不过期。
- strokes `ClassStats` 加各类自己的标准差（`sds`）与似然比判 `llr_decide`：两类散布差很多（木 紧、本 散）时合并方差会判错；全唐文已放行 15,477 格按册留出（别册放行格学类分布），木本 不一致 23→5、人入 29→6、未末 25→0。不被 Step 引用，产物不变。
- 5a 精验可选度量学习 CNN（`glyph_match.sim_model`，缺省关；A23，Sheldon 11-10 同意接进 pipeline 按书测）：新模块 `clustering/sim_cnn.py`（`SimNet`、`CnnVerifier`，整库嵌入算一次，逐对分＝余弦），训练脚本 `scripts/train_glyph_sim_cnn.py`。全唐文端到端（同一 kNN 粗排与护栏）首位命中 99.41→99.74%、精度 99.9% 下 same 放行 74.3→78.7%、每格 28→14 ms。关着时 `sim_model`／`sim_model_sha` 不进参数 dump，glyph_match 代码等价已登记（keben 3 页逐字节相同），**各书产物不过期**；开着时权重 sha256＋sim_cnn 代码哈希进参数指纹。开了要按书重标 `consensus_cov`／`consensus_margin`、`font_tier.cov`。
- 模型表登记全唐文 5a 相似度 CNN `models/glyph_sim_qtw/model.pt`（新种类 `glyph_sim`，owner 全唐文 995ejelvk0，消费者 glyph_match；已传 R2，sha 289fdf56…；Sheldon 11-12 同意）。出处进 `config/model-provenance.json`。只是登记，不开开关、不改 Step，各书产物不过期。
- 5a 相似度 CNN 分数校准与平均分（`glyph_match.sim_model` 仍缺省关）：权重旁 `calib.json`（`sim-calib/1`，`scripts/fit_glyph_sim_calib.py` 按同等误配率拟合）把 CNN 分映射到 cov 尺度，seed_admit／align_ref 约 30 个 cov 门槛不用逐个重标；`fuse: mean` 再与覆盖分取平均。全唐文 006 册 A/B：只用 CNN 送审 31→28 但库外字被认成形近字（廬→盧、樹→榭）约 4 格；fuse mean 送审 31→22、新放行 9 格看图无明确错。训练脚本加 `--init`／`--lr`（库小的书拿别书权重起步微调）。模型表登记 `models/glyph_sim_qtw/calib.json`。sim_cnn 不进 code_deps，**各书产物不过期**。

## [0.7.13] - 2026-11-12

- 发版说明（A31 11-12，SJ 整书线要）：基于 v0.7.12，只多 `scripts/code_equiv.py` 的 PYTHONPATH 追加（#1442）。PATCH。只动脚本，不碰 Step，`code_hash` 不变，各书产物不过期。
- PATCH（A31 11-12）：`scripts/code_equiv.py` 起子进程时 PYTHONPATH 改为「被比检出放最前、原有 PYTHONPATH 追加在后」，不再整个覆盖（原先 guji_manager 靠 PYTHONPATH 指向源码检出装的找不到）。只动脚本、不碰 Step，code_hash 不变。

## [0.7.12] - 2026-11-12

- 发版说明（A24 11-12，SJ 要）：基于 v0.7.11，只多 #1438（`follow_ref` 表项不再接管 `follow_ref_variants` 路径）。PATCH。史記 r45 给 follow_ref 追加 嵗=歳 后，嵗 的格 ids 判 歲，原来靠 variants 改回整理本 嵗，表里有了 嵗 这一项后表路接管、只认 歳，歲 就留下来了。修：整理本形在表里、本格字不是表里那一形时，只要开了 `follow_ref_variants` 且同义异体，仍按参校本取异体改回整理本形。**受影响面：开了 `follow_ref_variants` 且 `follow_ref` 表非空的书（目前只有史記），seed_admit 起过期，要从 seed_admit 重跑（影响不止 嵗：表里每个整理本形此后都会走 variants，带出此前不改的同义异体改字，史記 r47 实测 吳→呉 6 格，看图与整理本均是呉）；其它书 dump 不变，`code_equiv` 已登记 seed_admit（按代码论证，未做逐页比对），不过期。** `seed_admit` 参数 dump 对这类书加 `follow_ref_variants_rev: 1`。不含 dev 上的 #1394、#1429–#1437。无底库变更。

## [0.7.11] - 2026-11-12

- 发版说明（A31 11-12，SJ 要）：基于 v0.7.10，只多 #1413（字组 zw 丈文：文意规则＋参校本同字才放行），**但 zw 改成需点名才开**：放进新表 `registry.OPT_IN_GROUPS`，不进 `GROUPS`（否则会改 `glyph_match` 弱命中等全书行为）、不进缺省 `group_flow`（`generic_flow_names` 不含）。没点名 zw 的册产物逐字节不变，`code_equiv` 已登记 `groups.registry`（SJ 11-12 在史記 03/09/02 各 7 页上证 seed_admit 在 zw 未点名时逐字节相同），殿本、全唐文不会因此过期。要用 zw 的书（史記）在册配置 `group_flow` 里显式写缺省名单＋zw。不含 dev 上的 #1394、#1429–#1431。**注意：#1413 新增底库登记文件 `config/groups/zw/rules.yaml`（corpus-registry），钉了语料总号的册在 v0.7.11 上起跑前要配新底库 b<M+1>（`guji corpus build-base`，需写令牌）后再 `guji corpus pin`。底库 b22 已由 Ops 出（比 b21 只多 config/groups/zw/rules.yaml）。**

## [0.7.10] - 2026-11-12

- 发版说明（A31 11-12，SJ 要）：基于 v0.7.9，只多 coord_ref_hint（GUJI-767 第二步，#1426，不含 dev 上的 #1413 字组 zw 规则与 #1394）。PATCH。缺省关，各书产物不过期、不用重跑。
- PATCH（A31 11-12，GUJI-767 第二步）：align_ref 加通用开关 `coord_ref_hint`（缺省关、不进参数 dump；要 `coord_dp` 开着）：`coord_dp`／`coord_dp_flat` 对位得出但无字形证据所以不进 `coord` 的整理本字，记进 `PageAlignRef.ref_hint`（{格 id→整理本字}，空不落盘），只供点校当候选，不是放行证据，`coord`／`chars`／放行结果都不变。史記 r42 圈号邻字 A9 45 格（整理本有字而字形库误读）用。align_ref、align_ref_coord 的 code_hash 变，code_equiv 已登记（SJ 11-12 在史記 03/09/02 各 7 页上证关着时逐字节相同）。

## [0.7.9] - 2026-11-12

- 发版说明（A31 11-12，SJ 要）：基于 v0.7.8，只多 #1421（不含 dev 上的 #1413 字组 zw 规则）。PATCH。缺省关，各书产物不过期、不用重跑；史記 r4x 要开才用 `coord_relaxed`＋`coord_circle_ext`。
- PATCH（A31 11-12，GUJI-767）：align_ref 加通用开关 `coord_circle_ext`（缺省关、关时逻辑不变、不进参数 dump，要 `coord_relaxed` 开着）：圈号「○」认定放宽到字形库前 3 名、夹注 a/b 全圈号的整格算圈号格、`coord_dp`／`coord_dp_flat` 跳过圈号格并补记空格位、有圈号而几何拟不上时按格号配。史記 r41 因 ○ 对位错开的 56 列用。align_ref、align_ref_coord 的 code_hash 变，两条 code_equiv 已登记（SJ 11-12 在史記 03/09/02 各 7 页上证关着时逐字节相同）。小圆环形状判据待 A22 出原语。

## [0.7.8] - 2026-11-11

- 发版说明（A31 11-11，QTW 要）：基于 v0.7.7，只多 #1418（不含 dev 上的 #1413 字组 zw 规则，它会改识别结果，留下一版）。PATCH。缺省关，各书产物不过期、不用重跑；全唐文 016–030 要开才钉。
- seed_admit 书级开关 `consensus_lib_cov`，缺省关、关时逐字节不变、不进参数 dump，code_equiv 已登记：5a 共识升档判 same、库字就是库首位、cov ≥ 本值、无护栏／硬疑问、不是 己已巳 的仍待审格，放库字（通道 `consensus_lib`，不入字形库）。`consensus_fallback` 把库字≠整理本字的共识 same 退回 unsure 后，这批格常卡在准入。全唐文 f4 016–030 这类 88 格，cov≥0.97 的 78 格看图 0 错；同门槛普通 unsure 错率 35%，所以只认共识升档。排在各补放通道与 near_knn_gap 之后，形近字组判留审的格不碰。本机开 0.97 实跑 016–030 放 81 格：55 格整理本是别字（剌/刺、寖/寢 等）、23 格无整理本字，看图 79 对、1 存疑；唯一错格（028:29:7:12 百→白）和一/二 组的黑条格已由这两条闸挡掉。字形线 11-11。
## [0.7.7] - 2026-11-11

- 发版说明（A31 11-11，A22 要）：基于 v0.7.6，只多 #1414（不含 dev 上的 #1413 字组 zw 规则）。PATCH。code_hash 不变、各书产物不过期、不用重跑。只影响缓存再生，史記本机旧缓存要清。
- 不经 Engine 直接建的 RunContext（`guji cache get／warm`、控制台、审阅卡）补上书仓 `code/defaults.yaml` 套书缺省参数层，再生的列图、字块与跑步时一致（#1414，A22；SJ r39 03:177:8:21b「約」丢糸旁）。PATCH，23 步 code_hash 不变，各书产物不过期。

## [0.7.6] - 2026-11-11

- 发版说明（A31 11-11，SJ 要）：基于 v0.7.5，只多 #1410。PATCH。
- cell_shrink：`manual_ink_fit` 不抹本格跨框笔画（#1410，SJ）。只有开了 manual_ink_fit 的书（史記）cell_shrink 起过期；殿本、全唐文已登 code_equiv `_MF_1111`，不过期。

## [0.7.5] - 2026-11-10

- 发版说明（A31 11-10，史記 GUJI-750 要）：基于 v0.7.4 + #1403–#1406、#1408。PATCH。
- seg_pins_check（#1403–#1406，SJ）：沙箱失败判不通过、补锚按旧绑定位置取框、缺切点裁判权重或字形库拒跑；沙箱模式也认 `--base-items` 当基线；老失锚不计入结论；补锚草稿已有锚行的事件原地替换（出 `anchors_merged.jsonl`），第四节补锚档 (event,key) 重复判不通过。只动 scripts/ 与 feedback/pins_check.py。
- cell_shrink 加书级钩子「发前清格」（#1408，impl/keben/patch_clean，缺省不清；SJ 要，史記书仓 k4 需 cv ≥0.7.5）。
- cell_shrink 人工定框列加书级开关 `manual_ink_fit`（#1405，A22，缺省关、关时逐字节不变，不进 dump；code_equiv 已登记）。

## [0.7.4] - 2026-11-10

- 出单门：复审格旧人裁与现行字套码位归一后相同就不上单（#1397，ZM；pending_route --codepoints，republish 传本册表）。只动 scripts/，不改 Step code_hash。PATCH。

- auto_cycle 加 `--ack-unlanded-votes <原因>`，透传给 proof_cycle apply → republish issue（ZM 提，ai-team 字的等价与归一审视陷阱 4；`guji swap run` 同名参数透传到这里）。只动 `scripts/zhengli/`，PATCH。

- republish.py 三处文案「文本线升 minor」改 patch（纯文案，用户 11-10 定小改动一律 patch；ZM 提）。L0。

- 格号变动单一路径收尾（ZM 11-10）：republish 遇「格号没变但有增删字」也走格级对照表（`swap.booktext`），不再退出叫人推 a32 分支等 A33；auto_cycle 的 book-text 失败结论改叫 `guard-stop`，提示切坏交切分线、锚点交 A33、修好后 `guji swap book-text --sheet`。只动 `scripts/zhengli/`，PATCH。
- rerun_prep.sh 切到 cv 版本后先从 R2 取回 models/、fonts/、底库语料大文件（PATCH，A30 11-10；SJ r32 的 #1833/#1835/#1839 三单 prep 在「模板索引」段失败）：v0.7 起 cv 仓不带这些文件，从 v0.6.x 切过来时检出把它们删了，`pull-rare-index` 算出的 checkpoint 指纹是 `nockpt`，对不上已发布的向量包（`d2ce8bab0fd0`）。调 `ensure_repo_models()` 取回后指纹为 d2ce8bab0fd0，对得上。只改准备脚本，不动产物、指纹（L0）。
- strokes 差一笔「学门槛」：`verify_learned`（多出那一笔的独占率、落墨率按本书两字刻例类中心判）、`extra_feats`、`bad_fit`。多出那一笔与别的笔交叉的组（木本、目自、十士）固定门槛弃权太多，殿本库留一 木本 弃权 99→2。不被 Step 引用，产物不变。

## [0.7.3] - 2026-11-10

- 发版说明（A31 11-10，QTW 要）：基于 v0.7.2，只多 #1388。PATCH。

- seed_admit 两个书级开关，缺省关、关时逐字节不变、不进参数 dump，code_equiv 已登记：`group_flow_pair_shape_nm_5b`（匹配器护栏 never_match 的待审格，5-b 首位落在两字对里也交 `group_flow_pair_shapes` 刻形判；全唐文 001–003 目录页 王 50 格看图全对，5-b 首位是土的那格挡掉）、`solo_cal_5b_canon`（solo_cal 5-b 档按本书码位表归一后比，5-b 给 慎、库给 愼 算一致；愼 5、吕 2 格）。形近字线 11-10。

## [0.7.2] - 2026-11-10

- 发版说明（A31 11-10）：从 dev 9b5aa9f（#1381）切，只含 #1381，不含之后的 #1383。PATCH；只动 `scripts/zhengli/`，无 code_hash 变化、无需登记 code_equiv。需配套 guji-manager ≥ 0.4.37（`swap.booktext`）。

- republish：book-text 遇增删格／改号改调 guji-manager `swap.booktext`（按新旧 cord 框的格级对照表判字、挪标点专名、守卫），swap run 不再因增删格报 need-A33；proof_cycle 格号变了时不按格号退回「推翻人裁」；换文文本线升 patch（ZM 11-10）。

## [0.7.1] - 2026-11-10

- 发版说明（A20 11-10，SJ 要）：从 dev f666f3d 切，只多 #1378（书级代码第 4 步代码等价，row_segment 指纹回到 v0.6.39，v0.7.0 判的 row_segment 过期撤销）。
- PATCH 登记书级代码第 4 步（#1375）的代码等价：`row_segment`、`impl/keben/row_boundaries`、`impl/keben/jiazhu_step` 进 ENTRIES，新 code_dep `seal_ink` 进 SPLITS（缺省实现合回 jiazhu_step；史記书仓 k2 的 jiazhu_step＋seal_ink 合回 k1 那一项）。殿本／北行／幼學／全唐文与史記（配书仓 k2）的 row_segment `code_hash` 与 v0.6.39 逐位相同，**v0.7.0 起判的 row_segment 过期撤销**。证据：SJ 11-10 史記 02、05 册 10 页产物逐字节相同；缺省钩子分支是删开关后的原路径。

## [0.7.0] - 2026-11-10

- **MINOR**（用户 11-04、11-09 定）书级代码系列收尾＋模型文件搬出 git，见 RELEASES.md v0.7.0。从 dev 1bb3d44 切。
- 书级代码第 4 步（cv #1375，Sheldon 11-10 选「先搬自成一块的，其余留着」）：`row_segment` 删开关 `seal_inkcut`／`seal_gap_slots_empty`／`jiazhu_free_split`／`jiazhu_step_split`，改成书级钩子 `impl/keben/seal_ink`（新）、`impl/keben/jiazhu_step.free_split`（缺省什么都不做），实现搬进史記书仓 `code/`（k2，书仓 PR #1）。书配置写 true 而工作区 `code/` 没覆盖对应钩子就拒跑（`row_segment._RETIRED`）。`row_segment`（及 `row_boundaries`、`jiazhu_step`、`seal_ink`）`code_hash` 变：**各书 row_segment 起过期**（殿本等切法逐字不变）。其余单书开关冻结留 cv（`doc/design/书级代码.md`）。
- 模型文件搬出 git（用户 11-04 定，`doc/design/模型系统.md` 4.2 第 1 条）：`models/` 下 11 个文件 `git rm --cached`、`.gitignore` 忽略 `models/**`（留 README）。真源 R2，按 `config/model-registry.json` 取回：`guji model fetch`、`guji pipeline` 起跑前、测试开跑前、`install_release.py` 装完都自动取（**执行方要有 `GUJI_DATA_TOKEN` 或 `_READ`**，首跑约下 50 MB）。删前核过：表里 87 项 R2 全有，取回与原文件逐字节相同。模型内容不变，不影响指纹。
