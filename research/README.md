# research/：实验与一次性研究（不是生产代码）

> 2026-10-06 cv 大清理（overview#413）建立：把散在 `scripts/experiments/` 与根目录 `experiments/` 的实验收到一处。
> **这里的脚本不保证还能跑**：它们是当时某个问题的复现台、评测框架或数据核账。结论在各目录 README 或 overview 对应卡里。
> 生产代码不得 import 这里的东西；要复用，先把那段逻辑搬进 `open_guji_cv/` 并补测试。
> 2026-12-04 cv 深度清理 B5：五仓零引用的实验目录（含原表里的 borrow_cnn_first、l2_seal_seg、muse_*、qtw_booklib、relax_margin、ri_yue、s279_vol02_recompute、step6_dict_ai、stroke_disc，以及 review_lanes、switch_audit、dzg_struct_prior、colend_eval）出仓，全部存进 cv 分支 `archive/repo-cruft-2026-12`；`touch_resolve`、`cutline_eval` 挪到 `scripts/`。总表：ai-team `domain/CV/规划/cv深度清理-B5出仓总表-2026-12-04.md`。

| 目录 | 时间 | 内容 |
|---|---|---|
| `a24/` | 11-03～06 | A24 研究脚本：整理本缺字按源文本取字与私用码一码一字（`pua_src/`）、私用码映射真字候选表与码表导出（`pua_table/`）、字组格 kNN 重放（`r4/`）、Z02 字组基线（`z02/`） |
| `char_groups/` | 10-06 | 字组测试集（己已巳/日曰/入人八）建集、现行产物基线、语料搭配统计（overview#437，G0）；数据在 dataset `char-groups/` |
| `free_layout/` | — | 自由版式管线（`keben_free`）产物叠图脚本：块、列缝、字框按种类着色（只读产物） |
| `garble_guard/` | — | overview#427（C1）：`seed_admit._garble_guard` 在快照上重放量拦截／误拦；卷末大印方框探测原型（负结果）。`replay.py` import 的 `seed_admit._rare_run_ids` 已不存在（`_garble_guard` 也挪到 `seed_admit_reasons.py`、签名已变），脚本跑不了，留作出处 |
| `m7/` | 10 月 | M7 形近字组与 IDS 拆字：字组普查与频率、切线／竖切审查页、U-Net 横切＋kNN 端到端评测、金标盘点等 |
| `near_form/` | — | overview#428（N1）：形近字组（己已巳／日曰／入人八）各通道首选字错率、上下文表与否决规则评测 |
| `pivot_family/` | 10-19 | 人审「以字找字」：近似字 → 异体族按字块图排序 vs 现役全表检索 vs 不排序（结论见 doc/research/人审找字-以字找字与异体族按图排序.md） |
| `qtw_solo_replace/` | 09-28 | 已删（2026-12-07 清理，见 git 历史）：几套 seed_admit 书级参数产物对比（overview#155），含 v006/v007 真值 jsonl |
| `s266_tail_frame/` | 09-29 | 已删（2026-12-07 清理，见 git 历史）：vol03 列尾下版框线复现台与 A/B 审查页（overview#266） |
| `scripts_oneoff/` | 10-06 | 从 `scripts/` 挪来的一次性脚本：修数据（evict、relabel、backfill、rebind、repair）、迁移（migrate_*）、审计（audit_*）、一次性评测与 A/B（eval_*、*_ab）。2026-12-07 清理：删 8 个零引用的（eval_beixing_real_proto、eval_gate2_columns、eval_seen_test_single_proto、eval_t4_gates、evict_vol01_48_2_neg1、migrate_soft_params、relabel_vol03_7_8_17、retighten_crop_exclusions，见 git 历史），又从 `scripts/` 挪来 8 个（audit_iron_*、audit_ji_yi_si_0927、backfill_anchors、relabel_vol01_48_2_neg1、migrate_manifest_eol、migrate_corpus_layers、migrate_old_gold） |
| `cutline_eval/out/` | 10-11 | `scripts/cutline_eval/` 各脚本的评测输出（报告 json、叠图、矮格复核包与人裁结果），2026-12-07 从 scripts 挪来；说明见 `scripts/cutline_eval/README.md` |
| `y1_admit/` | 10-06 | overview#454（Y1）：Step7 放行规则批量优化的沙箱重放与结论（README），vol04／vol05 金标与人裁 |
| `yolo_tool_probe/` | 10-02 | yolo_tool 的 YOLO 模型在四庫 vol03 上的探针（F1） |
| `yolo_release_compare/` | 10-19 | yolo_tool 切分 release（殿本全书 16,516 页）与 CV 同图对比、列字数先验实验 |

**生产模型的出处**（代码 docstring 引用这里）：

| 目录 | 内容 |
|---|---|
| `../scripts/touch_resolve/`（12-04 挪去 scripts/；`seg/cut_select.py` 里一处属性 docstring（`JUDGE_MARGIN` 的说明）仍写旧路径：属性 docstring 进 row_segment 指纹，故留着） | 切点判官 U-Net 的训练与验证（`seg/cut_select.py` 用的模型） |
| `metric_loss/` | 字形 CNN `glyph_cnn_r5` 的训练（`clustering/cnn_candidates.py` 用的模型） |
| `shadow_admit/` | 影子放行模型（梯度提升树）训练、评估与审卡导出（`review/shadow.py`，已迁 guji-manager `guji_manager/review/shadow.py`） |
| `pagetype_model/` | 页型判别模型（`gates/border_detect_gate.py`） |
| `replace_gate/` | Step5-d `replace` 段采信闸的数据与训练 |
| `context_guard/` | context 通道护栏的标定 |
| `rare_downstream/` | 生僻字候选下游消费的沙箱实测（`steps/align_ref.py`） |
| `align_anchor_recall/` | 整理本锚定召回诊断（`steps/align_ref.py`） |
| `qtw_libfail/` | 全唐文库缺字诊断（`review/borrow_first.py`，已迁 guji-manager `guji_manager/review/borrow_first.py`） |
| `seal_nolib/` | 印章遮挡格不进库（`find_and_evict.py`；原引用它的测试已删） |
| `verdict_drift_check.py` | 人裁入库图块与现图块的漂移核查（`feedback/lookup.py`） |
