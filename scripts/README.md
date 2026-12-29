# scripts/：散脚本索引

> 2026-10-06 cv 大清理（overview#413）生成。**整理一册书请走 `guji` 子命令和 [doc/archive/runbook/整理一册书.md](../doc/archive/runbook/整理一册书.md)**；
> 这里的脚本参数约定互不统一，除了下面「runbook 点名」的几个，日常整理不要直接调。
> 实验和一次性研究在 [../research/](../research/)。
> 新增脚本时在本文件对应分组加一行；一次性脚本用完请放进 `research/<题目>/`，不要留在这里。
> 2026-12-07 清理：`audit_iron_evidence`、`audit_iron_recheck_0927`、`audit_ji_yi_si_0927`、`backfill_anchors`、`relabel_vol01_48_2_neg1`、`migrate_manifest_eol`、`migrate_corpus_layers`、`migrate_old_gold` 挪到 [`../research/scripts_oneoff/`](../research/scripts_oneoff/)；`cutline_eval/` 的评测输出挪到 `../research/cutline_eval/out/`。

## 整理一册书会用到的（runbook 点名）

- `check_pages_json_boxes.py`：pages.json 抽字核对（A2 验收，F3 overview#398）：抽 N 个格，把框画回原图，出一张对照图 + 对位量。
- `zhengli/`：整理一册书的执行脚本（`zl.py`、出口报告、待审单、台账等）2026-12-04 已整目录搬进 guji-manager `tools/zhengli/`（cv 深度清理 B7），12-18 删掉这里的转发壳，一律用 manager 那份。
- `relanding/`：重落后核对（`manifest_cmp.py` 比 params_hash／指纹，`relanding_diff.py` 比放行差异与红线格，`products_snapshot.py` 留快照；用法见其 README）。

## 评测（`guji eval run` 调用或手动跑；对真书数据的质量量法，不是测试）（58）

- `eval_align_replace_gate.py`：Step5-d `replace` 段采信闸评测：长度闸（现役） vs 代价闸（emb 余弦 ⊕ IDS/异体关系）。
- `eval_char_drop.py`：丢字普查：单字墨段有没有被**字格**接住（char-segmentation/char-drop）。
- `eval_char_ocr.py`：char-ocr 评测：在冻结图块上量各引擎的 top1 / top5 / 异体字子集。
- `eval_column_warp.py`：拿 column-warp 金标量 Step2（单列矫正 + 界行清除）的准确度。
- `eval_confusable_lm.py`：形近对消歧的 n-gram 语言模型臂。
- `eval_confusable_recall.py`：校准形近对表（overview#128）：拿实测混淆对量召回，报表大小/门槛。**只读**——
- `eval_context_correction.py`：context-correction 评测：在冻结候选上量「通用 LM 低权重 + 本书 LM 高权重」。
- `eval_context_guard.py`：context 通道护栏（`seed_admit.context_guard_*`，overview#333）的评测。
- `eval_crop_margin.py`：s3 裁边残留：裁剪之后图像四边还剩多少空白纸边（char-segmentation/crop-margin）。
- `eval_db_match.py`：字形库匹配基准（glyph_db_first_design.md §5：库匹配是 G4 的新位置）。
- `eval_degradation.py`：固定退化协议（任务卡 2026-09-22 T5③）：同一批真刻例，加一组**固定**扰动，分因素报各路的稳定性。
- `eval_font_fallback.py`：字体字形当「兜底候选源」值不值：在真实待审字位上量。
- `eval_frame_residue.py`：Step2 版框残留：按 `column_border_trim` 自己的判档（a/b/c/d/e）分桶计数，
- `eval_frame_strip.py`：评测列端格「去框后」的干净度（char-segmentation/frame-strip）。
- `eval_seg_health.py`：切分体检（回退监控）：一册或几册产物上算两级全自动指标——一级列网劈列、对格位表错列、对整理本文字错位、挤格列；二级字墨截断／邻字侵入超 4% 的格。新跑一批和上一批比，数明显变多就是回退（殿本 vol06–20 v0.5.12 基准见脚本头）。
- `eval_geometry.py`：版面几何 benchmark（v2 链口径）：界行有没有被列框圈进去 + 列带里界行还歪多少。
- `eval_guard_ceiling.py`：覆盖率天花板：硬约束 precision ≥ 0.999 下，闸能开多低、recall 有多少。
- `eval_instance_quality.py`：评测管线对切分缺陷的自检能力（char-segmentation/instances）。
- `eval_jiazhu_tail.py`：夹注段端收编回归（char-segmentation/jiazhu-tail）。
- `eval_llm_context.py`：跑 llm_context 评测集：真调用（有 key）或 --mock（没 key 也能跑通全链路）。
- `eval_match_pairs.py`：匹配判据的**操作点**基准（glyph-match/pairs）。
- `eval_match_triplets.py`：匹配三元组基准：同字形必须比形近异字更匹配。
- `eval_normalize.py`：归一化 golden 回归门（open-guji-dataset/char-normalization）。
- `eval_oov.py`：类外评测：金标字在 CNN `classes` **之外**时，各候选源能给出什么。
- `eval_oracle_llm.py`：接生产评测：`oracle_llm` 策略（外部 LLM 答案表）vs 纯 `gated_ngram` 基线。
- `eval_pagetype.py`：页型判别 benchmark。
- `eval_rare_char.py`：量 `rare-char` 集上的候选召回：现状 vs 加了字体模板之后。
- `eval_recrop.py`：review_recrop 分片回归：**切分算法自己**的框 vs 人工拖框金标。
- `eval_row_boundaries.py`：Step3 格线位置 vs 人工金标：逐像素误差（char-segmentation/row-boundaries）。
- `eval_seam.py`：切缝墨率：格线是不是切在字上（char-segmentation/seam）。
- `eval_side_rule.py`：评测侧边界行残余剥离（char-segmentation/side-rule）。
- `eval_step7_replay.py`：Step7（seed_admit）放行判定 · 裁定事件回放评测（只读，不写任何事件 / 产物 / 库）。
- `eval_struct_heads.py`：Step A（结构头 + 槽位部件头）的验收：在 oov_bench 上量三件事。
- `eval_struct_rerank.py`：M0 零训练结构重排的验收：在 oov_bench 上量「开 / 关」的 top-1 / top-5 / top-10。
- `eval_t4_variant.py`：T4 变体形模板：在四庫「shape≠reading」异体分歧冻结子集上报 GW 开关前后的 top-1/5/10。
- `eval_text_band.py`：文字带窗口够不够装下一整列（char-segmentation/text-band）。
- `eval_touching_cuts.py`：粘连格线：现役 Step3 切点 vs 人工理想切点（char-segmentation/touching-cuts）。
- `eval_truncation.py`：字身截断率：格线切进字身多深（char-segmentation/truncation）。
- `eval_zero_shot.py`：零样本识别评测：字形库 unseen 档上，比较「整字 HOG 检索」与「拆字重排」。
- `eval_zero_shot_fusion.py`：零样本正面对比：HOG 字体检索 vs CNN 分类 vs 两者融合。同一批样本、同一字表。
- `eval_advset.py`：3a 子基准 A2「库外拒识」：库外形近字对抗集上，匹配层把库里没有的字判成 same 的比例。
- `eval_cands.py`：识字候选 benchmark 命令行壳（实现在 `open_guji_cv/eval/cands_bench.py`）。
- `eval_column_counts.py`：逐列字数（char-segmentation/column-counts）：切分产物每列切出几个字，对不对得上金标。
- `eval_fold.py`：评测里「图上分不开」的字组折叠（被别的 eval_ 脚本 import 的辅助模块，没有命令行）。
- `eval_font_family.py`：字体族实测：一本书的人裁刻例当查询，在另一本书的人裁库里做 5a，看「借库」能借到多少。
- `eval_match_bench.py`：5a 字形比对基准（match_bench）：新图 × 字形库，按难例分档，另加受控扰动。
- `eval_match_pool.py`：3a 固定候选池分片的通用评测：首位命中、放行、误放，按查询类别分报。
- `eval_near.py`：3b 形近字组整体 benchmark（CV3，2026-11-28）。
- `eval_nearform.py`：3a 子基准 A6「形近字组」：人裁过的形近字对格上，库匹配首位是不是对家字。
- `eval_ref_verify.py`：5b「验证整理本字」评测（长期规划 4.1）。
- `eval_rough_bench.py`：粗校基准（M9 D6-5，GUJI-669）：在冻结的页与标签上量「人审率变化」和「错放数」。
- `eval_sim_bench.py`：5a 逐对相似度基准（sim_bench）：只量「查询图 × 库刻例」的相似度函数本身；候选算法在 `sim_algos.py`。
- `eval_stroke_evidence.py`：量 5b 笔画证据（`font.stroke_evidence`）开关前后的候选名次，按层报首位、前 5、前 k 命中与改对改错。
- `sim_algos.py`：5a 逐对相似度的候选算法（只给 `eval_sim_bench.py` 用，不进包）。
- `analyze_match_gate.py`：5a 置信闸离线分析：在 `eval_match_bench.py --rows` 的逐查询结果上比较生产 same 档、全局闸与按形近表分类的两套闸。
- `check_layout_drop.py`：防丢字检查：格位表（整理本）认作有字的格，到 Step4（cell_shrink）不见了或判成空格的，逐格列出。
- `w5_demoted_diff.py`：W5 验收脚本（GUJI-49）：比「基线 seed_admit 产物」与「W5 分支同参数产物」。
- `cutline_eval/`：A 批切线金标 × 现行 Step3 评测与矮格探针（`eval_cutlines.py`、`valley_probe.py`、`runt_cells.py`、`build_fixture_cuts.py` 等；见其 README；输出在 `../research/cutline_eval/out/`）。

## 构建数据集、审查页、字表、对照表（63）

- `build_book_variants.py`：本书用字账：从产物 + 字形库 + 整理本语料派生 ``config/variants/books/<edition>.json``。
- `build_border_gold_reviews.py`：Step1 的三个金标标注页（列探测 / 抬头 / 外框外延）。
- `build_char_ocr_gold.py`：建 `char-ocr` 金标分片：单字 OCR 的验收集（换引擎时的尺子）。
- `build_char_review.py`：按字复核页：把指定几个字的**全部**字位排成一页，大图 + 上下文，**当场就能改**。
- `build_charset.py`：字表标准：把「字体 cmap ↔ Unicode」与 Unihan 异体字关系固化成两份表。
- `build_clustering_dataset.py`：生成保守聚类 purity 数据集（open-guji-dataset/char-clustering）。
- `build_column_border_review.py`：Step2 上下版框残墨的金标标注页（`char-segmentation/column-warp` 的第二部分）。
- `build_column_warp_review.py`：Step2（单列射影变换 + 去噪 + 界行清除）金标标注页。
- `build_confusable_families.py`：从**字体字形**建形近家族全对表（1214 字 × 全对 = 736k 对，4 分钟）。
- `build_confusable_pairs.py`：从 IDS 拆分生成「形近对表」（overview#128，2026-09-28）。
- `build_confusable_set.py`：形近对上下文消歧测试集：从已积累的裁决里抽出形近家族字位。
- `build_near_groups.py`：形近字组表 `config/near_groups.json`：从各书字形库挖极近字对（`mine`），并上手工、人裁、字体表与库内异体对（`merge`）；读表与分流规则在 `clustering/near_route.py`。
- `build_near_groups_v2.py`：形近字组登记表 `config/near_groups/v2.json`（`near_groups/2`）：注册字组表＋手工／人裁／字体表＋`near_groups.json` 合成，`--check` 比对；书级版本加 `--pair-clf`、`--glyph-near`。见 doc/3-识字/形近字组登记表.md。
- `build_context_correction_dataset.py`：构建 context-correction 测试集：冻结候选 + 逐槽位金标，按页存、按列组织。
- `build_context_correction_v2.py`：context-correction v2：在 v1 冻结候选上重标「金标可达性」，剔掉构造痕迹口径。
- `build_exclusion_recheck_review.py`：排除名单复核页：名单上每个格，用**现在**的图块问人「还切坏吗」。
- `build_gloss.py`：构建单字速查释义表 config/gloss/gloss.json。
- `build_glyph_bench.py`：从字形库建「拆字识别」基准集：seen / unseen 两档，附 IDS。
- `build_glyph_evict_review.py`：图块出库裁决台：逐块判「这块图能不能用」，人裁定出全库清理的判据。
- `build_glyphwiki_catalog.py`：建 GlyphWiki 变体形目录：dump → 「关联字 ∈ 字表、非别名」的字形 → kage 渲染 64² 二值图。
- `build_label_suspect_review.py`：疑似错标裁决台：一个实例反复只跟同一个字撞，多半是它自己标错了。
- `build_llm_context_evalset.py`：从 context-correction 金标里挖「外部 LLM 有机会赢」的题。
- `build_match_inversion_review.py`：形近误判裁决台：把「异字邻居压过同字邻居」的排序倒挂挖出来做成审查页。
- `build_match_pairs_dataset.py`：构建匹配**阈值标定**集（glyph-match/pairs）。
- `build_match_triplets_shard.py`：从字形库体检的人裁结果构建匹配三元组金标（glyph-match/triplets）。
- `build_normalization_dataset.py`：生成归一化 golden 回归集（open-guji-dataset/char-normalization）。
- `build_note_lexicon.py`：版本注词表：从整理本语料派生 ``config/jiazhu/version_notes.json``。
- `build_ocr_carrier.py`：生成 OCR 对齐载体：逐图块 RapidOCR top-1 + s2t → carrier jsonl。
- `build_oov_bench.py`：建**类外评测集**：金标字落在 CNN `classes` 之外的真刻例。
- `build_patch_review.py`：生成「切分朱批 V2」数据：按列排布的**最终图块流**。
- `build_rare_char_set.py`：建 `rare-char` 测试集：生僻字候选召回的验收集。
- `build_recrop_shard.py`：把审查页的人工重切回流成 char-segmentation/instances 的切分金标。
- `build_seg_cases.py`：生成「格内净化」benchmark 样本（label_origin=synth）。
- `build_seg_review.py`：生成「切分审查」工件的数据：整页叠框图 + 格位点击区 JSON。
- `build_semantic_variants.py`：语义层派生：从关系层 + 本书用字账生成 ``config/dicts/variants.auto.tsv``。
- `build_side_rule_shard.py`：从产物里挖「侧边界行残余」测试集分片（char-segmentation/side-rule）。
- `build_struct_gold_review.py`：结构金标裁决台（任务卡 2026-09-22 T3 / 设计稿 M2）：300 条真刻例，人裁「IDS 拆法与图上写法符不符」。
- `build_variants.py`：P0 异体字关系层：把三个公开数据源合并成「字 ↔ 异体字」无向关系表。
- `build_book_human_shards.py`：从三本书的中心库人裁冻结 5a/5b 金标分片（A23「修评测链」）。
- `build_hanzi_db.py`：构建 hanzi 库、发布、上传 R2、跑验收（总设计 §7、B7）。
- `build_near_bench.py`：冻结 3b 形近字组整体 benchmark 的一册（CV3，2026-11-28）。
- `build_newchar_review.py`：新字快速确认：待审格里「整理本字的字头完全不在字形库」的格出带图确认页，点完批量写人裁事件、落库。
- `build_pair_clf.py`：建一本书的形近字对分类器（5a.3，`groups.pair_clf`），每跑完一批册重建一次。
- `build_pair_kind.py`：生成 `config/dicts/variants.pairkind.tsv`（字对关系表，见 `open_guji_cv/pair_kind.py`）。
- `build_rare_char_mbj.py`：建朱楓林集生僻字金标 `rare-char/mbj-98y6h42f41`（CV3，2026-11-30）。
- `build_std_ids.py`：规范 IDS 表 v1 的一次性导入（2026-12-04 定口径，CV3）。
- `rough_bench.py`：粗校基准建库（M9 D6-5，GUJI-669）：从快照＋中心库人裁／看图结论冻结一版 `rough-bench/`。
- `char_review_sheet.py`：按字归并的快速审阅表（史记文渊阁冷启动，GUJI-750）；模板 `char_review_sheet.tpl.html`、`char_review_grid.tpl.html`（`--grid`）。
- `pull_char_review.py`：把快审页后台存的结果（db 集合 review）合并成 `ingest_char_review.py` 吃的 JSON。
- `ingest_char_review.py`：把快审表（`char_review_sheet.py --grid`）导出的结果写成人审 confirm 事件并落库（GUJI-750）。
- `dzg_layout.py`：daizhige 逐列本 → 逐列格位表（`row_segment.layout_prior` 读的那张）。
- `shiji_dzg_layout.py`：史記文淵閣本：daizhige 源记录 + 页钉位 → 逐列格位表与页对照。
- `dzg_placeholders.py`：整理本占位符区分：现网 `siku_daizhige.txt` 里的 〓 就地改写，并出侧表。
- `make_page_pins.py`：生成 `align_ref` 的页钉位表 `page_pins.jsonl`（史记文渊阁，GUJI-750）。
- `ref_col_slots.py`：逐列字数表（row_segment `col_slots`）：拿上一遍产物的识字候选与参校本对位，反推每列实际字数。
- `yolo_alt_cuts.py`：yolo_tool 单字模型在列图上框字 → 备选格线表（`row_segment.alt_cuts` 读的那张）。
- `yolo_alt_cells.py`：yolo_tool 框字 + 小注分类器 → 整列备选格表（`row_segment.alt_cuts`，行里带 `cells`）。
- `read_alt_cells.py`：认字重分笔画 → 整列备选格表（隔白的横画归上字还是下字）；`lost` 点收框丢掉的一横。见 `doc/2-切字/笔画归属.md`。
- `alt_table_anchor.py`：给老备选表（`row_segment.alt_cuts`）补版框锚点 `border_bottom`。
- `period_hold.py`：从一册现成的 `column_geometry` 产物出页级 period 记账表（`column_geometry.period_hold`）。
- `zi_fetch.py`：按清单针对性地查字统网，攒进本机缓存（总设计 B4）；一次一字、≥3 秒间隔，只存派生事实。
- `l2_apply_dissent.py`：L2 表异议改表：主模型给了字、复核模型以 high 给了组内另一个字 → 以复核模型为准。
- `rekey_vis1_to_glyph_vis.py`：一次性：把第四步 L4 的旧看图缓存（`vis1:` 裁定）转成第三步 `glyph_vis` 的 `vis_glyph` 记录（`legacy=true`），供 A/B。

## 导出（格式、审查材料、金标）（5）

- `export_border_review_cards.py`：为 Step1 的三个金标标注页一次性备料（探测跑一遍，出三种卡片素材）。
- `export_column_warp_gold.py`：把「单列矫正·文字带核校」标注页里的人裁结果导成 column-warp 金标。
- `export_confusable_prompt.py`：把形近对消歧集导成**不含答案**的题面，供大模型（或人）盲测。
- `export_step3_input.py`：把 Step2 已经处理好、且**过了金标**的列推给 Step3 当输入。
- `export_train_bundle.py`：把本机才有的训练/评测数据打成一个包，给没有工作区的机器（云端会话）用。

## 字形库维护（13）

- `glyph_codepoint_census.py`：码位习惯普查：内/內 这类「同字两码」在库、人裁、OCR、整理本里各用哪个（字形库 11，只读）。
- `glyph_codepoint_review_select.py`：按形区分四对（强/強、却/卻、回/囘、并/幷，字形库 11 §〇）的逐例复核——**选样**这一半。
- `glyph_codepoint_unify.py`：书级码位统一：把库、人裁裁决里「书级指定」对（字形库 11 §〇：别/別、内/內
- `glyph_crosscheck.py`：字形库 × 工作区记录 对账：库里的刻例，与这一格现在的裁决、排除名单、管线决定、字块图是否还对得上。
- `glyph_near_forms_sync.py`：体检里人判「形近 / 异体」的字对 → 形近字人裁表 `config/confusable_human.json`（任务书 H §四·5）。
- `glyph_rekey_drift.py`：重切之后，把库里「id 已指到别的字」的刻例挪回它现在所在的格（字形库 08，2026-09-26）。
- `glyph_triage.py`：字形库机器分诊（2026-09-25）：OCR + CNN 两路独立识别 + 整理本对齐字，对照库里定的字。
- `glyph_triage_sheet.py`：分诊结果出联系表：每卡一格 = 本例 | 本书对手 | 字体(定的字) | 字体(OCR1) | 字体(CNN1)，下注文字。
- `glyph_v1_map.py`：四庫 v1 旧管线刻例 → 现在的格：按形状找，不再按「格号 = idx+1」猜（字形库 08，2026-09-26）。
- `glyph_v1_rekey.py`：四庫 v1 旧刻例 → 现格号：按 `glyph_v1_map.py` 的形状对照表，一次性改 instance_id（字形库 12 / 任务书 H §二）。
- `char_cov_profile.py`：本书字形库的「字自比／互比」字表（全唐文书仓 `admit_lanes.py` 的 solo_adapt 用，schema `char_cov_profile/1`）。
- `codepoints_audit.py`：码位归一表入表审（A24，2026-11-10）。
- `train_glyph_sim_cnn.py`：训 5a 精验用的度量学习 CNN（`clustering.sim_cnn.SimNet`），权重给 `glyph_match.sim_model` 用。

## 金标与数据迁移（一次性，留作出处）（7）

- `migrate_column_warp_gold.py`：上游改了 Step1 之后，把 column-warp 金标**能迁的自动迁、不能迁的挑出来**。
- `migrate_font_fingerprint_keys.py`：把用「字体 mtime」算出来的旧 `emb_*.npz` 按新 key（字体内容）改名，不重建。
- `migrate_labels_after_resegment.py`：重切分之后把旧裁决平移到新字位，避免重复校对。
- `migrate_page_kinds.py`：册 yaml 老的页型参数（body_pages／table_pages／roster_pages）改写成 `page_kinds`，缺省干跑、每册核逐步 params_hash 不变、不推库（2026-11-04；逻辑在 guji-manager 的 guji_manager/ops/page_kinds_migrate.py，要装 manager）。
- `regold_bottom_border.py`：殿本下版框金标按口径重配：只改落在粗框条里的端点（CV1，2026-11-29）。
- `remap_gold.py`：金标重映射：整册重跑后格几何变了，按格框 IoU 把金标搬到新格号。
- `pins_geom_backfill.py`：给没记列图几何底的整列钉补 `input.column_basis.geom`；缺省只列清单，`--write` 才写。

## 审计（一次性核查）（5）

- `audit_glyph_consistency.py`：字形库自洽审计：放行错了，库自己把它揪出来。
- `audit_glyph_db.py`：刻本字形库体检：形离群 + 竞争字 + OCR 异议 → 审查页人裁。
- `openset_shadow_report.py`：open_set 整册影子报告（会降／误降／救回／净收益，缺笔形类逐对），开 enforce 之前看（B6，2026-12-05）。
- `openset_lib_probe.py`：open_set 库内探针：没有整册产物时用字形库人裁实例找批量误降（避讳缺笔形、偏旁形），列出该补边的对。
- `check_h_decisions.py`：看图判读文件校验：检查 `index_batchNN.json` 与 `decisions_batchNN.json` 是否对得上。

## 标定（9）

- `calibrate_admission.py`：准入规则标定：用全部历史人裁回放，找「本可自动确认」的空间。
- `calibrate_elastic.py`：elastic 判据的刻度标定：把原始分搬回 coverage 的数值刻度上。
- `calibrate_margin.py`：context-margin 准入阈标定（glyph_db_first_design.md §3：context provenance）。
- `calibrate_variant_form.py`：「义定形未定」定形阈值标定（`clustering/variant_form.py` 的五个常数）。
- `calibrate_lib_witness.py`：L2 图一致证人「库前五 ≥ t」按书标定。
- `fit_fuse_score.py`：拟合收尾统一概率打分表 `fuse-score/1`（`clustering/fuse_score.py`）。
- `fit_glyph_sim_calib.py`：给 5a 相似度 CNN 拟合分数校准表 `calib.json`。
- `fit_near_calib_gold.py`：3b 形近字组：用 dataset 冻结的定向金标出正式校准表，并对照临时表 A/B。
- `fold_aspect_dist.py`：fold_aspect 阈值标定：按本书已放行格统计一对形近字的字块宽/高分布，给出书级阈值建议。

## 测量（9）

- `measure_context_ink_gate.py`：D 铁证复核（2026-09-27）第 3 步：context 通道空白弃权闸的阈值要从全书墨量分布
- `measure_frame_geometry.py`：版框几何常数实测：内框线宽 / 外框条宽 / 内外框间距，按边分开统计。
- `measure_gutter_straightness.py`：界行「直不直」的指标：把整条界行往 x 轴投影，看峰有多高、多窄。
- `measure_llm_online_accuracy.py`：CLI 封装：`open_guji_cv.eval.llm_online_accuracy.compute_report` 的
- `code_equiv.py`：代码等价登记——旧 commit 与工作区在同一批页上各跑一遍某步、逐页比 sha，全同才出登记行（`core/code_equiv.py`）。
- `parallel_equivalence.py`：串行与并行（`--jobs N`）跑出的两个产物目录逐步逐页比 sha256；`core/parallel.py` 登记新步前的验收。
- `alt_pages_count.py`：统计各册现行 main 包里带备选列（alt_cols 非空）的页数。
- `cellq_scan.py`：离线扫描字框质量分（`gates/cell_quality.py`），不跑 Step、不写产物。
- `foreign_scan.py`：离线扫描字框外来墨（`gates/cell_foreign.py`），不跑 Step、不写产物。

## 发版、CI 与环境（19）

- `build_release_assets.py`：打发版附件：wheel＋资源包（models/、config/、formats/、precleaned/）＋ `install_release.py` ＋ SHA256SUMS。
- `install_release.py`：装发版附件（只用标准库＋pip）：wheel 装进当前 Python，资源包解到 open_guji_cv 的上一级目录。
- `check_base_corpus.py`：发版前核对：引擎仓里属于语料底库的文件与中心库最新底库登记的是否一致。
- `check_code_equiv_monotonic.py`：code_equiv 登记「只增不减」检查：对给定参照版本都不能丢链。
- `check_near_conflicts.py`：形近字几张表（字对关系表、永不并组表、登记表 v2、类型人定覆盖、混用字表）互相打架的清单；`--write` 重写快照 `doc/3-识字/near_conflicts.json` 与文档数量，`--check` 比对，`--hanzi <仓>` 另列与 hanzi 仓小表的差异。
- `check_fp_change.py`：发版／合并前查哪几步的代码指纹变了，变了却没写明就挡（CI `fp-change`）。2026-12-22 起按版式各算一遍（殿本 keben、文渊阁 wenben、自由、现代、抄本；`--profiles`、`--book`），不再对 wenben 覆盖盲。
- `release_reports.py`：发版时自动附的两份报告（只提醒、不拦 tag；每天最多一次，基线缺省＝上次跑过三册回归的 tag，不在同一条线上的补丁支不跑）：`submit [--base <tag>] --head <rc>` 切字或定字指纹变了才交三册回归两臂（`open_guji_cv/eval/regress3.py`），并查史記／脉经／殿本／全唐文 decide 族新鲜度；`collect <单号…>` 取包按位置比，出放行字变／审→放／人裁丢失三个数（CV0，2026-12-22）。
- `check_rc_target.py`：合 PR 之前核对目标分支对不对（`doc/版本号规矩.md` 第三节）。
- `premerge_check.py`：合 PR 前一条命令跑齐依赖、目标分支、指纹变化、守卫、全套（`--quick` 只到守卫），末尾输出可贴 PR「验证」节。
- `switch_audit.py`：开关×册生效审计（只读）——逐册列与 Step 缺省不同的生效参数、册配置里没人认的旧键（`UNKNOWN`，退出码 1）；发版前与改缺省 PR 合前对大书各跑一次。
- `check_release_tags.py`：发版之后核对每个发进 main 的版本都有 tag，且打在发版合并提交上。
- `check_test_env.py`：跑 cv 全套前查本机依赖。
- `manager_suite_summary.py`：manager-suite 作业的结果摘要：读 pytest junit，把红的测试分类写进 GitHub 作业摘要。
- `gen_stage_docs.py`：从代码生成四大步的「步骤、产物、参数」速查（`doc/<N>-<大步>/步骤与产物.md`）。
- `bootstrap_cloud.sh`：全新云端容器一条命令把 cv 环境装到「自检通过」（GUJI-476）。
- `ensure_manager.sh`：云端会话缺 guji-manager 时当场克隆安装、每 10 分钟最多拉一次 main（执行机脚本，别动）。
- `rerun_prep.sh`：云端新会话一条命令备好一册重跑（执行机脚本，别动）。
- `guji_jobs.sh`：任务库命令外壳（同 `guji job …`，实现在 guji-manager；执行机脚本，别动）。
- `longrun.sh`：长跑任务的断点续跑包装（GUJI-508；见 `doc/参考/longrun.md`）；`jobs/` 放它的 job 脚本（如 `narrow_pair_2b.job.sh`）。
- `longrun_fresh_check.py`：longrun 的验证帮手：读 `guji status --json`，要求给定各步每页都 fresh。
- `longrun_sandbox_ws.sh`：建沙箱工作区（软链指向真工作区只读部分），跑长任务不往真工作区写。
- `quick_bench.sh`：快循环基准：只在金标涉及的页子集上重跑 chars 并评测（旧 chars 阶段时代）。
- `run_pipeline.sh`：旧全流程（segment → chars → cluster → label）两册并行、逐阶段计时（旧管线时代）。

## 切分工具（9）

- `cut_recheck.py`：出标注页／试读页之前的切分复核清单与 1 倍格图（离线，不跑 Step、不写产物）。
- `seg_fork_drift.py`：套书分叉副本漂移检查（三套书切分可共用盘点）。
- `seg_move.py`：切分模块化的「搬家」工具：模块原样搬进 `open_guji_cv/books/<套书>/`，改 import，算出指纹不变所需登记行。
- `seg_pins_check.py`：推格级钉子（manual-cells）前的预检（逻辑在 `feedback/pins_check.py`）。
- `seg_pins_retire.py`：钉子退役报告：哪些格级钉子算法不带钉子也已经能切对。
- `seg_samples.py`：切分样页对比：改了哪套书的切分，就在那套书的样页上跑改前改后两版逐页比产物。
- `seg_screen.py`：切分筛查：只读本机产物与列图，列出要看图的列与页。
- `equiv_synth_alt_columns.py`：合成页逐字节对照：同一批输入在旧／新代码下跑 3b／3c／3d／收尾，打印各产物 sha256。
- `touch_resolve/`：粘连切点「先认后切」实验与切点判官 U-Net 的训练、验证（`seg/cut_select.py` 用的模型；见其 README）。

## 其他（71）

- `_review_shell.py`：人裁审查页的公共壳：设计令牌 + 状态/自存/复制/进度那一套。
- `_v2_step4.py`：M1 道 C 组共用件：评测读**现行 v2 链**（Step1→Step4 cell_shrink）的产物。
- `ablate_elastic.py`：弹性判据的旋钮消融：在 triplets 上扫 block / local / max_shift / scales / tau。
- `add_inversion_triplets.py`：把形近误判裁决台的人裁结果并进 glyph-match/triplets 的 hard 子集。
- `add_labelconf_triplets.py`：把「疑似错标裁决台」裁出来的 67 条**确认没标错**收进 triplets。
- `apply_crop_exclusions.py`：按排除名单把已进库的坏图块撤库。
- `apply_exclusion_recheck.py`：按复核裁决撤排除名单（配 build_exclusion_recheck_review.py）。
- `bench_font_glyphs.py`：字体字形 vs 刻本字形：分来源的匹配力实测。
- `book_lib_auto.py`：机器高可信格进书级库（`source: auto`），与人裁刻例分开记、可整批撤回（H 道，2026-09-27 全唐文 #64）。
- `book_lib_sync.py`：书级字形库增量回收：裁定事件 → 本书自有库（H 道，2026-09-27 全唐文 #64 起）。**可重复跑、幂等**。
- `canonicalize_glyph_db.py`：把 GlyphDB（output/glyph.db）里的实例真源统一成 canonical 格式。
- `canonicalize_glyph_store.py`：把 glyph_store/patches/ 一次性迁移到 canonical 统一格式。
- `check_grid_offpage.py`：普查：行网格是否跑出页面（跑出去的格必然装不下字，还会挤歪真字）。
- `check_pages_json_boxes.py`：pages.json 抽字核对（A2 验收，F3 overview#398）：抽 N 个格，把框画回原图，出一张对照图 + 对位量。
- `check_stale_human.py`：查「切分改动后过期的人裁字位」——人裁钉住的那一格已经不是当初看的那一格。
- `column_warp_v2.py`：column-warp 金标 ↔ 现行 v2 链（keben_body_v2 / column_warp Step）的对接层（M1·A 道，2026-09-30）。
- `compact_glyph_db.py`：提交前压库：丢掉可重算的派生缓存 + VACUUM。
- `correct_admission.py`：改判已入库人裁字位的**释读**——不碰字形，不是重新裁决图块。
- `demo_norm_layer.py`：规范层（norm）方案演示：共享归一表 + 页上逐位例外 → 三档阅读文本（只读，不改输入）。
- `diff_grid.py`：比两份 phase3 网格目录：骑线比 + 每列格线位移 + 复切列清单。
- `dzg_import.py`：daizhige 逐列整理本导入（overview#195 P 道）。
- `evict_v1_conflict_human_reading_errors.py`：v1 重键 `conflict_human` 里「v1 把字形记成了读法」的例子：撤 v1 实例（不动人裁）。
- `find_border_lines.py`：投影峰匹配找版框线：批量跑竖直界行/边框 + 上下边框，画到图上，出报告页。
- `freeze_bottom_offset_gold.py`：把 `border-detection/bottom-offset` 的 68 条人工金标转成**绝对页面坐标**并冻结。
- `harvest_shadow_review.py`：把「影子≠现字」审查页（Artifact）上的人裁收回来，写成裁定事件。幂等。
- `ia_download_zongmu.py`：下载武英殿刻本《钦定四库全书总目》全套扫描（Internet Archive）。全书 99 册两段编号，`--vols 11-20` 按册号选，缺省取 `_tif.zip`（与现有原图逐像素一致）。
- `kage_render_glyphwiki.py`：把 GlyphWiki 的 KAGE 字形离线渲染成位图——给「Unicode 未收字」造模板的原型。
- `kangxi_crossval.py`：康熙字典字頭切圖的交叉驗證：把「可能標錯的字」全部挑出來人審。
- `kangxi_headwords.py`：康熙字典（CADAL 12 冊 DjVu，中華書局影印同文書局本）字頭切圖。
- `make_sample_store.py`：从真字形库抽一个小样本库，留在引擎仓供测试。
- `mine_hard_triplets.py`：从字形库挖新的匹配三元组（hard / nearmiss），直接补进 glyph-match/triplets。
- `mojibake_census.py`：H 道乱码普查（2026-09-27）：全库扫 `feedback/events/*.jsonl`，找出 `shape`／
- `pagetype_model_train.py`：训练页型「正文/非正文」闸模型（P1 道）。
- `patch_identity.py`：字块金标 ↔ 现行 v2 链（cell_shrink）的对接与「人当时看的图块还在不在」判据（M1·A 道，2026-09-30）。
- `prepare_corpus.py`：语料预处理：外部古文语料 → 可直接训 n-gram 的单文件（可选简→繁）。
- `probe_struct_heads.py`：Step A′：冻结现役 CNN 主干，只在它的 256-d embedding 上训结构头 + 槽位部件头（线性探针 / 小 MLP）。
- `reconcile_lines_anchors.py`：锚点对账（F3，overview#398）：CV 产物 → guji-page → lines.md，再数 lines.md 推锚点，与 CV 格 id 逐位比。
- `regen_step2_columns.py`：用 Step 1 的新结果重算 Step 2 的输入（单列矫正图）。
- `rekey_instances.py`：切分层重建后的金标重键（(col,idx) 按格位面积重叠映射到新网格）。
- `rekey_triplets_by_patch.py`：三元组集按**自带的图**重键到当前管线（不借外部映射表）。
- `remap_cutline_gold.py`：切线金标按列窗几何**精确重映射**：旧列图行号 → 页面坐标 → 新列图行号。
- `render_guji_page_overlay.py`：guji-page 校验图：把字框画回一张图（本页图、源叶、缩放档都行），并量一下对没对准。
- `render_self_assess.py`：把自评样本渲染成判读表：〔语境图（红框=紧裁框）｜成品图块〕。
- `repair_seed_queue.py`：种子队列体检 + 修复：唯一性、幽灵行、上下文错位。
- `replay_recrops.py`：把数据集里的人工重切框重新贴回产物（整册重跑之后必跑）。
- `report_intrusions.py`：版面线侵入全书扫描 → 回流上游（G2 行列识别 / G3 字符网格）的证据报告。
- `research_split_scan.py`：调查脚本：全册扫描 _split_touching 的工作面（P2 #12 曲线切分前置量面）。
- `reshift_cutline_gold.py`：切线金标坐标整体平移：Step2 列窗上界变了，把金标搬到当前坐标系。
- `resync_human_verdicts.py`：把字形库里的人裁记录对齐到**最新**裁定事件：改判被幂等闸挡住的，撤旧进新。
- `round_check.py`：一轮审阅的体检（命令行外壳）。判据与阈值在 guji-manager `guji_manager/eval/round_check.py`。
- `run_llm_context_eval.py`：一条命令：出题 → 调外部大模型 API → 算分 → 出报告。
- `sample_live.py`：无偏 rand 抽样 + **现场提取**（不依赖 phase4 产物，免整册重建）。
- `sample_self_assess.py`：分层抽样出「切分正确率」判读样本（无偏 rand 层 + 定向富集层）。
- `scan_inverted_bands.py`：扫一册书，找可能的反色带（Step0 预清理的候选页）。
- `scan_step2_corpus.py`：全语料跑一遍 Step2，把每一列的诊断量收成一张表——扩金标和改算法都要先有这个。
- `seg_harness.py`：Step3 切分离线复现台：不重跑管线，直接在金标列上量任何改动。
- `shadow_gate_eval.py`：影子放行闸的离线评估：对一份已落盘的 seed_admit 产物，统计「若开 shadow_veto 会降级哪些格」。
- `shadow_gate_train.py`：训练影子放行闸的模型文件（带元数据 + 指纹）。
- `siku_volume_extract.py`：四庫總目整册标点层（A4）＋实体层（A5）流水线。逻辑在 guji-manager `guji_manager/render/siku_extract.py`。
- `stat_verdict_evidence.py`：只读统计：各书现有裁定事件里带 anchor / bbox / 图像指纹 / 产物版本的比例。
- `struct_gold_residual.py`：结构金标：把 300 张卡按「模型预测 vs IDS 表全部拆法」分三类，只把真有分歧的留给人裁。
- `survey_review_queue.py`：人审队列普查：谁在队列里、为什么、哪路信号对、哪条新通道能吃掉多少。
- `test_vol02_extract.py`：四库总目第二册 (vol02) 标点、分段与实体链接抽取测试脚本。
- `track_review_rate.py`：人审率台账：每册每次重跑记一行，用来 track「审得越多、后面越省」到底有多快。
- `train_font_cnn.py`：**单字体** CNN：一套字体一个模型，用时多模型各出候选再比较。
- `train_boundary_net.py`：字间界线判官（`row_segment.boundary_net`）出样本、训练、留出册验证；银标＝本书已跑完的 row_segment 产物（见 doc/2-切字/字间判官.md）。
- `train_jiazhu_net.py`：小注格类型分类器（`row_segment.jiazhu_net`）出样本、训练；银标＝各书产物包里已放行的格（见 doc/2-切字/小注格分类器.md）。
- `train_glyph_cnn.py`：拆字识别 v2：学到的特征。小 CNN + 部件多标签辅助头 + 字体合成补类。
- `upload_wikisource.py`：把 `guji output export wikisource`（guji-manager）出的逐页 wikitext 上传到 zh.wikisource `Page:` 页。
- `verify_cloud_glyphdb.py`：云端字形库重建通道体检（Step5a-库验通道，2026-09-09）。
- `verify_gold_migration.py`：校验金标迁移无损：items.jsonl 读出来的，与评测脚本从旧文件读的**逐条相同**。
