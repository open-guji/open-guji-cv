# RELEASES

本文件只记 **MINOR** 版的 release note（Added／Changed／Fixed／Removed，每条一行，写明哪几步 `code_hash` 变了）；PATCH 只进 [`CHANGELOG.md`](CHANGELOG.md)。
发版流程按 [`doc/版本号规矩.md`](doc/版本号规矩.md) 第三、四节：PR 投 `dev`，发版时从 dev 切 `rc/vX.Y.Z` 测试，测完用 merge commit 合进 `main`，在 main 的合并提交上打 `vX.Y.Z`，再跑 `python scripts/check_release_tags.py` 核对。

---

## v0.10.0

对比 `v0.9.20`。2026-11-29 发，tag 打在 main 的合并提交 `2a67f35`（PR #2211，`rc/v0.10.0`）上。以下据 tag 说明与 CHANGELOG `[0.10.0]` 一节提炼，逐条细节见 CHANGELOG。

### Added
- 写本组共用切分实现 `impl/wenben`（原史記书仓 `code/` 六模块收回 cv），书／组配置写 `seg_impl: wenben` 打开；查找顺序书仓 `code/` ＞ 共用实现 ＞ 缺省。
- 册配置加组层：生效顺序＝代码缺省 < 组 < 书 < 册 < 运行覆盖；配置键归层登记 `core/config_keys.py`。
- 新步 `free_to_cells`（2d′ 自由版式转标准字格）；三条链并成唯一默认链 `guji_default`，原三条链成为它的版式 `layout: grid｜free｜print`。
- 书级开关 `follow_ref_skip_simplified`、`group_flow_review_img_need`（均缺省关）。

### Changed
- 4c `cell_state`、4d `group_decision` 缺省改开，`char_decide` 以二者为必需上游。
- 照录异体细化（`follow_ref_variants`：日本新字体规则、`script: faithful` 参校本 mid 档也照录等）。
- tag 说明另列 frame_declared，CHANGELOG 未单列此名；其余见 CHANGELOG `[0.10.0]`。

### Fixed
- 见 CHANGELOG `[0.10.0]`。

### Removed
- 收尾里只为「4c／4d 没跑」准备的内联现算与参数 `cell_state_read`；其余见 CHANGELOG。

影响清单（tag 说明）：column_geometry、row_segment、char_decide、cell_state、group_decision、glyph_near、glyph_vis、glyph_analyzer、free_to_cells（新步）、column_gate、row_segment_gate、decide_gate 起过期；出过 v0.1 的册不重跑。

## v0.9.0

对比 `v0.8.0`。用户 11-22 定九步并四大步，11-23 说「可以发新版」。tag 经 ai-team 中转站打在 main 的发版合并提交上。

### Changed
- 九步并成四大步：1 版面 `layout`（原 Step0–2）、2 切字 `cut`（Step3–4）、3 识字 `read`（Step5）、4 定字 `decide`（Step6–7）。骨架 `_skeleton.yaml` 加 `stages:`；`guji-cv pipeline --from/--to` 可写大步名。步骤 id、产物、指纹都不变。
- cv 自己的命令行入口 `guji-cv`（＝`python -m open_guji_cv`）只有 cv 的命令；大步工具可带前缀（`guji-cv layout preclean`、`guji-cv read rare`、`guji-cv decide variants`）。`guji` 是 guji-manager 的总入口，`guji pipeline <命令>` 经 route 钩子转到 cv。
- doc 按四大步重整（入口 `doc/README.md`，各大步 `步骤与产物.md` 由 `scripts/gen_stage_docs.py` 从代码生成）；Wiki 按四大步重排。

### Removed
- 原 Step9 排版输出的代码整个搬进 guji-manager（`guji output export md|format|wikisource|reflow`、`guji output collation-report`）：删 `report/` 的 collate 等 6 个模块、7 个导出／对勘脚本、`guji export`。原 Step8 入库归 manager 第二步。
- `guji fp-migrate`（连 `products/fp_migrate.py`）、`guji import-pdf`（manager `source commons` 已收 PDF）。

影响：23 步 `code_hash` 与 v0.8.0 相同，各书产物不过期、不用重跑。底库仍是 b33（`config/` 未变）。要用排版输出须装 guji-manager v0.6.0 起。Wiki 已按 v0.9 重改。

## v0.8.0

对比 `v0.7.0`。用户 11-21 定升 MINOR（本版起新任务用 v0.8）。v0.7.1–v0.7.93 的 PATCH 明细见 CHANGELOG 各节，这里按主题归并。tag 经 ai-team 中转站打在 main 的发版合并提交上。

### Added
- 5a 形近字对：按书分类器 `groups/pair_clf.py`（5a.3）、笔画证据 `clustering/stroke_evidence.py`（5-b，缺省关）、库字档 `font.charset.lib_chars`（缺省关）、按刻形改字两件、相似度底座 `glyph_sim_base_v1`、`hou_shape` 小卷积网、字组登记（never_group、sb 组手写否决、zw/ry 等）。
- seed_admit 书级开关一批（都缺省关、不进参数哈希）：`group_flow_hou_shape_late`、`group_flow_ref_alias`、`lane_shape_first`、`alt_note_region`、`alt_backed_gain`、`vis_ruling_half`、`vis_ruling_ctx_*`；5c 给待审格记 `evidence.vis_ctx`；语料等价登记 `same_output_as`。
- row_segment／border_detect 书级开关：`alt_cuts`、`alt_nojz`、`roster_grid_slots`、`cut_repair`、`cut_free_seam`、`jiazhu_cc_min`、`head_raise_notch`、`column_warp.inner_b…`，页型表 `no_ref`／`roster_cols`，`jiazhu_step.row_split`。
- `guji seg check` 页级检查 `gutter_ink`，`eval/seg_screen` 两条墨账；PUA 码表共享层读取侧（`pua_table_pin`）；书级钩子 `follow_ref_hooks.variant_rank` 等；五 patch 线（史記、殿本、全唐文）用的各档发版说明。

### Changed
- row_segment 1.50–1.54（印边墨、闭口方框字、叠横画数字、细横「一」、列端空格「一」不当框线／空白）；出单门：复审格旧人裁与现行字归一后相同不上单；重跑后覆盖逻辑清查；`status` 过期原因分出「语料钉变了」。
- 异体边补 16 对兄弟异体；字对关系表 回/迴 定为纯形近。
- 网站票读中心库 D1 的相关口径（manager v0.5.0 配套；cv 侧只动 `scripts/zhengli`，不进 Step 指纹）。

### Removed
- 作废版本：v0.7.81（底子错，用 v0.7.82）。

影响：本版新增项都**缺省关**，各书不重跑不变；开了才改识别结果的是 5a/5b/seed_admit 新开关与 row_segment 1.50–1.54。逐步的 `code_hash` 变化见各 PATCH 节；跑哪册要不要重跑，仍以 `guji status` 的过期判断为准。

**配底库 b33**（`check_base_corpus.py` 与 b33 一致，65 个文件；比 b32 多 `config/dicts/variants.pairkind.tsv`，已用 `guji corpus build-base` 建好）。钉旧底库的册要改钉 b33，否则起跑被语料校验拒绝。Wiki 已按 v0.8 重改。

## v0.7.0

对比 `v0.6.39`。用户 11-09 定升 MINOR：书级代码搬出 cv（四库字母整数版本号）、模型文件搬出 git。tag 经 ai-team 中转站打在 main 的发版合并提交上。

### Added
- 书级代码（v0.6.31 起分步进来，本版收尾）：各书工作区仓 `code/` 挂成 `guji_book.<name>`（`core/book_code.py`），有自己的整数版本号 `k<N>`（`code/releases/k<N>.json`，tag 走中转站），书配置 `code: N` 钉版本、工作副本不符拒跑；四库简写 `pin: c31-g19-m2-k3`、产物包标签 `cv0.7.0-c…-g…-m…-k…`；`guji code`（guji-manager ≥0.4.30）；公开面 `open_guji_cv.book_api`。
- 书级钩子模块：`impl/keben/seal_ink`（新）、`impl/keben/jiazhu_step.free_split`，缺省什么都不做，书仓覆盖就生效。

### Changed
- 三条版式的缺省实现改名 `books/siku_zongmu|beixing|zengguang_youxue` → `impl/keben|modern|free`；书 `code/` 为空也能跑（全走缺省实现）。
- 史記、全唐文的专属代码搬进各自书仓 `code/`（k1；史記 k2 待合）：**跑这两部书的工作区必须是带 `code/` 的书仓**。
- 模型文件不再进 git：真源 R2，按 `config/model-registry.json` 自动取回（要 `GUJI_DATA_TOKEN` 或 `_READ`）。

### Removed
- `open_guji_cv/books/` 整包；`seg_set` 的 `shiji_wyg`／`quantangwen` 登记（改由书仓 `code.yaml` 的 name 认）。
- `row_segment` 开关 `seal_inkcut`、`seal_gap_slots_empty`、`jiazhu_free_split`、`jiazhu_step_split`（搬进史記书仓；写 true 而没有书级代码接手就拒跑）。

影响：对 v0.6.39 有 `code_hash` 变化的只有 **row_segment**（模块 `steps/row_segment`、`impl/keben/row_boundaries`、`impl/keben/jiazhu_step`、新 `impl/keben/seal_ink`）：各书 row_segment 起判过期；殿本、北行、幼學、全唐文切法逐字不变（缺省钩子什么都不做、代码只搬家），史記要换 k2 后重跑。用户 11-09 定「不怕过期」，殿本随第 8 轮重跑消化。底库：`check_base_corpus.py` 与 b21 一致，不配新底库。Wiki 已按 v0.7 重改。全量测试见发版 PR。

## v0.6.0

对比 `v0.5.32`。用户 2026-10-31 定升 MINOR：切分代码模块化（共用原语库 `seg/`、各套书自管 `books/`）和一批功能拆分出去。tag 经 ai-team 中转站打在 main 的发版合并提交上。

### Added
- 切分模块化 M2–M4：共用原语库 `seg/`（lines、grid、polyline、frame_types、seam、cut_select、warp、profile …）、每套书自管的 `books/<套书>/`（殿本 siku_zongmu、史記 shiji_wyg、增廣幼學 zengguang_youxue、北行日錄 beixing）、套书登记 `core/seg_set.py`、每套书的样页单 `samples.yaml` 与 `scripts/seg_samples.py` 改前改后对比。
- 任务库按书 ID 区分：`jobs.job.book_id`、`guji_jobs submit/ls --book-id`；网站「重跑任务」表多「书 ID」列；`spec.WS_REPOS` 登记「书 ID → 工作区仓」。
- 精校前移：存包查纯净性、出单图源门、任务库按字形库差分增量重算（A2–A4）。
- `align_ref` 近簇合并 `anchor_merge_gap`、replace 段长上限 `replace_max_len`（按册开，缺省关）；页钉位 `page_pins`；keben_free 第八轮块格式 `fmt`。

### Changed
- 控制台拆成独立包 `guji-console`、manager 部分拆出（用 `guji.commands` 插件命令并入）。
- 殿本四庫總目工作区迁到独立仓 `guji-workspace/96mid1ogzk-si-ku-zong-mu`（仓根即工作区）；执行方按册所属的书取工作区。
- 同册互斥锁改成（书 ID，册号）：不同书的 vol01 可以并跑。

### Fixed
- 执行方：加列后老连接计划失效自动重连；连续 3 单环境类失败暂停领单；`seg_samples --base` 取提交而不是 tag 对象；`rerun_prep.sh` 按工作区 `.central.json` 找册 yaml。
- 史記前三册职名页、卷端标题按整理本字数切，列端字不再被当框线抹掉。
- 纯净性 `describe` 下沉到 `datastore`，修架构守卫。

### Removed
- 控制台代码（`open_guji_cv/console/`，随 guji-console 搬走）。

影响：`guji release check HEAD --against v0.5.32` 静态比对，**没有任何 Step 的 `code_hash` 变**（模块化各步登记「指纹逐位不变」）。组合验收：切分样页 v0.5.32 对 rc/v0.6.0 逐页比，殿本 vol04／08／16／40／46／48 与北行古本 bxgb 共 7 册、比对产物页 1,174 页，cells／text／state／geom 全部 0 列变化。**未比**：史記与增廣幼學（工作区不在旧总仓，没来得及按新仓提单）、北行日錄（本机跑）、vol01（已冻结，当前代码拒跑）、vol06（册 yaml 的 seed_admit 参数比旧版新，旧版 cv 校验不过）。全量测试 4268 过；`test_frame_pin::test_real_page_tight_boxes_do_not_clip_char_tops` 在已发的 v0.5.32 上就红，非本版引入。

## v0.5.0

对比 `v0.4.9`。用户 2026-10-20 定升 MINOR：切分 `layout_prior` 改了命中格位表各册的缺省输出，值得重跑。tag 经 ai-team 中转站打在 main 的发版合并提交上（annotated）。

### Added
- 字组呂吕、徵徴走在线 IDS 整字岭回归（`groups/ids_whole.py`）；要在册配置 `group_flow` 点名才生效。
- 人裁事件规范 v1 与 `guji events lint`；人裁历史遗留一次规整工具 `feedback.migrate_v1`（中心库殿本、北行已迁）。
- `scripts/check_release_tags.py`：核对每个发进 main 的版本都有 tag。

### Changed
- 切分 `row_segment` 1.23、`cell_shrink` 1.9：`layout_prior` 候选格网统一打分、列端表空格段记空、表认字格不判渣。殿本 vol04–10（第 4 页起 10,521 列）逐格 98.79% → 99.03%，修好 27 列、改坏 1 列。没有格位表的书逐字节不变。
- 人裁「后到覆盖」一律按 `(ts, batch, seq)`：`gold rebuild` 等此前按批次名序的地方改为时间序。锚里切分产物 sha 改记 `anchor.cells_sha`。
- 请审单自动填看图判错格；`zl.py` 新增 `db`、`pending`；`republish.py` 重发待审单。

### Fixed
- 语料库清单不再收字组提示词，改提示词不再让钉 corpus 的册 CorpusDrift 拒跑。
- 并行限流按容器内存算，glyph_match 单进程登记 3.6 GB（修 4 进程 OOM）。

### Removed
- 无。

影响：`row_segment`（d5f4ceedcfbd2d06 → 89ea9a967e3dd407）、`cell_shrink`（17162d9e3ed6047f → f9206af1e771f0e5）、`seed_admit`（3337e7b0b2dc43ec → c1cc30263b355ed5）三步 `code_hash` 变，其余 14 步不变；没冻结的册 Step3 起重算。组合验收：本版改缺省输出的只有 `layout_prior` 一项（单项 A/B 见 #322，即上面的 vol04–10 数字）；呂吕／徵徴要点名才开，人裁事件的改动不在任何 Step 的 `code_deps` 里，所以没有另做全关对全开的组合 A/B。全量测试 3632 过（2 条失败在 v0.4.9 上同样失败）。

## v0.4.0

对比 `v0.3.5`（`34035c10`）。用户 2026-10-19 同意升 MINOR：609 改指纹，没冻结的册重算一次。只此一项，不涉及判决逻辑，组合 A/B 不适用（见下「影响」）。tag 由 Deploy 在 main 上打（annotated）。

### Added
- `clustering/glyph_fp.py`：字形库内容指纹（人裁通道、字体域）。`glyph-db import-font` 在库里新表 `font_manifests` 记字体文件与字表的 sha256（不导出进账本）。

### Changed
- `seed_admit.human_fingerprint` 改取人裁通道真正读到的 `(实例 id, 字头)` 的哈希：glyph.db 从中心库重建、rowid 重排时不再白白过期（GUJI-609）。
- `rare_candidates` 新参数 `db_font_fingerprint`：库里带不带字体域、导的哪版字体进指纹。

### Fixed
- 无（中心库导出漏推近似字标记已在 v0.3.5 修）。

### Removed
- 无。

影响：`seed_admit`（f0f2713200ae880e → 50bdd1fb5f0bcbd1）、`rare_candidates`（ac757fe8b73ba312 → 4168770d80cbde67）两步 `code_hash` 与参数指纹变，其余 15 步不变。没冻结的册这两步及下游重算一次，**判决不变**（改的只是参数里的指纹字符串，`run_page` 一行没动；`_human_shapes` 换成同一条查询的常量）；冻结册按快照比，不受影响。全量测试 3204 过（除 `test_cut_select.py::test_ckpt_fingerprint_empty_for_missing_file`，缺检查点的环境问题，base 上同样失败）。

## v0.3.0

对比 `v0.2.1`（`d5c84d8b`）。`v0.3.0-rc.1` 只作集成起点；用户 2026-10-18 定免做组合 A/B，`rc/v0.3.0` 合 main 后直接在 main 上打正式 `v0.3.0`（annotated，Owen 打）；规矩见 `doc/版本号规矩.md`。

### Added
- M7 形近字优化算法库 `open_guji_cv/groups/`：IDS 路（彝六字形）与上下文路（日曰／己已巳／入人八），含注册表 `solvers`、`config/groups/<组>/`。
- 粗校出口一键取数 `scripts/zhengli/collect_exit.py`；`guji close-check --tier rough|final`；`guji pipeline --isolate-steps`；`scripts/relanding/`。

### Changed
- `seed_admit` 新增 M7 接线开关 `m7_groups`／`m7_l2_tables`（缺省关，关时不进产物指纹）：己已巳／日曰／入人八的上下文判别（规则先行、答案表补位）按注册表策略升降放行。vol04 单项 A/B：组外 33899 格逐格不变，己已巳 3 格送审→放行无错放，入人八 1 格放行→送审（GUJI-563）。
- `border_detect` 新增 `merge_narrow_pair`（缺省关）：窄对合并，去掉把大字列劈成窄条的伪竖线；vol04 全书只在 p80、p217 触发（GUJI-572）。

### Fixed
- `guji snap import` 认 `GUJI_PRODUCTS_DIR`；导出把看图判错未裁的放行格记 `review: pending`。

### Removed
- 无。

影响清单：`border_detect`、`border_detect_gate`、`column_gate`、`seed_admit` 4 步 `code_hash` 相对 `v0.2.1` 变化，其余 15 步不变（两个 Step 的新参数缺省关、关时不进参数 dump；各册产物是否过期以 `guji status` 为准）。全量测试：除 `test_cut_select.py::test_ckpt_fingerprint_empty_for_missing_file`（缺检查点的环境问题，base 上同样失败）外全过。

## v0.2.0

对比 `cv-v0.1.0`（`26657f84`）。tag 为 `v0.2.0`（annotated），由 Owen 在 main 上打；规矩见 `doc/版本号规矩.md`。

### Added
- guji-proof 0.2 审阅字段模块 `open_guji_cv/review/proof_fields.py`。
- 统一字组接口 `open_guji_cv/groups/` 与统一评测 `open_guji_cv/eval/groups.py`（尚未被任何 Step 引用）。
- 字组参数守卫 `tests/guards/test_group_params_guard.py`：不许再往 `SeedAdmitParams` 加新的字组参数。
- 包分层守卫 `tests/guards/test_architecture.py` 与 `doc/参考/module_map.md`。

### Changed
- 版本号规矩改为 `vX.Y.Z` tag、按 PR 滚动升版（`doc/版本号规矩.md`）。

### Fixed
- 无。

### Removed
- 旧 exe 发布流水线 `release.yml`（移至 `doc/archive/release.yml.legacy`）。
- 死代码：`steps/step6_signals.py`、v1 桥。

Step 的 `code_hash` 相对 `cv-v0.1.0` 无变化（19 步逐位相同）。

---

## 旧版（cv-2026.09.26-*）

> 下面两节是 2026-09 的旧发布流程（`production` 分支、`guji release check`／`guji deploy check`、测试基线文件），该流程已退役，现行流程见文件头。原样保留作历史记录。

### cv-2026.09.26-base

- 提交：`dc77c84`
- `production` 分支从这里建出来，只建分支＋打 tag，**未部署**（overview
  任务书-K-发布与部署.md §一·5）。服务器上线时的运维卡从这个提交开始装。
- 这是第一版，`open_guji_cv/ops/baseline_tests.json` 还不存在——下面
  `cv-2026.09.26-2` 是第一次写基线。

### cv-2026.09.26-2

- 提交：`ffae613`（对比 `cv-2026.09.26-base`）

#### 改动摘要

- K 道·发布与部署 ①：guji release check / guji deploy check（overview 任务书-K-发布与部署.md §一·1-2）

#### 影响清单（指纹变了的步，读代码比对，未跑管线，只作报告不作硬门槛）

- 无（本轮改动不影响任何 Step 的指纹）

#### 全量测试（唯一硬门槛：不许比上一版多失败/多跳过）

- 首次发布，没有基线——以下是当前失败/跳过，不作硬门槛，已用 `--write-baseline`
  定为下一版基线（`open_guji_cv/ops/baseline_tests.json`）：11 个失败、19 个
  跳过，均为环境缺项（`torch`/GPU OCR 未装）与已知的 s2t/字体候选问题，与本轮
  改动无关——本轮改动前后这两个集合逐字节相同（K 道 done 单有对比记录）。

#### 回滚目标

- `cv-2026.09.26-base`
