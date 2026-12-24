# doc/research：调研、文献、诊断与负结果

一次性的调研、文献综述、诊断记录。多数写于 2026-08 至 10 月，数字与代码路径以写作当日为准，**不代表现行做法**；现行设计在 [../design/](../design/README.md)，踩坑与负结果总账在 [../经验/管线手册-踩坑与负结果.md](../经验/管线手册-踩坑与负结果.md)。M9／M10／M11 三份调研原稿 2026-12-07 已移到 [../archive/research/](../archive/research/)。

## 切分

| 档 | 一句话 |
|---|---|
| [切分现状梳理与新方向-2026-10-19.md](切分现状梳理与新方向-2026-10-19.md) | 截断、粘连、带框线、小注误认四类切分问题的现状梳理与新方向 |
| [step3_error_survey.md](step3_error_survey.md) | Step3 切分错误普查（09-03）：失败的穷尽分类 |
| [step3_segmentation_survey.md](step3_segmentation_survey.md) | 粘连字切分、已知转写强制对齐的文献调研（09-05） |
| [yolo_tool_segmentation_review.md](yolo_tool_segmentation_review.md) | yolo_tool 的 YOLO 切分：算法拆解、四庫实测、参考价值（10-02） |
| [yolo_release_comparison.md](yolo_release_comparison.md) | yolo_tool 切分 release 与 CV 切分对比：各自强弱与合并机会（10-19） |
| [北行日录/](北行日录/README.md) | 北行日錄（现代竖排）工作区建齐与各步问题记录 |

## 识字与字形库

| 档 | 一句话 |
|---|---|
| [glyph_match_research.md](glyph_match_research.md) | 字形匹配算法调研：方法谱系里的位置与四条可走的路（08-25） |
| [g3g4_error_analysis.md](g3g4_error_analysis.md) | G3／G4 误差分析与优化路线（08-23 实测） |
| [glyph_db_expansion_research.md](glyph_db_expansion_research.md) | 字形库扩展：外部开源字形／异体字数据怎么用（08-24） |
| [external_glyph_sources_experiment.md](external_glyph_sources_experiment.md) | 康熙字典＋字统网字形能否提高异体字匹配的实验设计与进度（09-07） |
| [字形演化图片来源-字统网与开源替代-20260907.md](字形演化图片来源-字统网与开源替代-20260907.md) | 字统网 zi.tools 的数据来源与开源替代（09-07，从 overview 迁入） |
| [unencoded_char_sources_survey.md](unencoded_char_sources_survey.md) | Unicode 未收字：字统网的做法、数据来源、我们能拿到什么（09-21） |
| [rare_char_matching_survey.md](rare_char_matching_survey.md) | 生僻字匹配：5a 没有精准匹配之后的盘点、缺口与建议（09-21） |
| [ccr_rare_char_literature_review.md](ccr_rare_char_literature_review.md) | 生僻字扩展与 IDS／笔画结构识别的文献综述（09-21）；论文表在 `lit/` |
| [structure_aware_recognition_design.md](structure_aware_recognition_design.md) | 结构感知识别：把 IDS 拆分接进识别的方案草案与文献地图（09-21） |
| [zero_shot_ccr_survey.md](zero_shot_ccr_survey.md) | 零样本汉字识别（RAN → CCR-CLIP → 后续）六篇论文调研（09-05） |
| [ocr_engine_and_zero_shot.md](ocr_engine_and_zero_shot.md) | OCR 引擎横评＋拆字识别（零样本）研究记录（09-05） |
| [人审找字-以字找字与异体族按图排序.md](人审找字-以字找字与异体族按图排序.md) | 人审找字：以字找字与异体族按图排序的调研与方案（10-19） |
| [外部数据集链接.md](外部数据集链接.md) | 收集到的公开古籍数据集，尚未用上 |
| [字形库/](字形库/README.md) | 字形库现状摸底与任务拆分（09-25 起，01–13 各篇）；另有 [全唐文数据流-唯一真源.md](字形库/全唐文数据流-唯一真源.md) |

## 定字、放行与人审率

| 档 | 一句话 |
|---|---|
| [step5_step6_benchmark.md](step5_step6_benchmark.md) | Step5／Step6 的 benchmark 怎么定义：指标、测试集（09-04） |
| [人审率分析-vol04-09/](人审率分析-vol04-09/README.md) | vol04–09 未放行格的类型与降低办法（10-19） |
| [己已巳日曰日目-送审收口-2026-10-22.md](己已巳日曰日目-送审收口-2026-10-22.md) | 殿本 vol04–10 己已巳、日曰、日目三组仍送审格的原因与收口 |
| [context通道放行页框噪点-vol04-220-4-4-诊断.md](context通道放行页框噪点-vol04-220-4-4-诊断.md) | context 通道把无字页框噪点放行成「一」的诊断（10-17） |
| [夹注格被nonchar闸撤回-vol04-p216-p218-诊断.md](夹注格被nonchar闸撤回-vol04-p216-p218-诊断.md) | 夹注小字被非字闸撤回的诊断（10-17） |
| [遮挡判据误伤清楚字-vol04-p130-诊断.md](遮挡判据误伤清楚字-vol04-p130-诊断.md) | 遮挡判据误伤清楚字的诊断与缺省关的修法（10-17） |

## 工程与杂项

| 档 | 一句话 |
|---|---|
| [pipeline单进程内存诊断-2026-10-17.md](pipeline单进程内存诊断-2026-10-17.md) | pipeline 单进程连跑多步内存一路累积的诊断（10-17） |
| [跑测试的两个坑.md](跑测试的两个坑.md) | 全仓通用的两个跑测试的坑（09-09，根因未定位） |
| [文档说有但代码里没有.md](文档说有但代码里没有.md) | 文档写了、代码里没有的三条防御（09-09，待办） |
| `说明页/` | 几份设计说明的 HTML 版（字形 CNN、字形套、异体策略、粘连与小注、零样本调研） |
