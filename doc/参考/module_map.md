# 模块地图：包分层、各包职责、依赖方向

> 2026-12-04 按现状重写（cv 深度清理 B8；上一版 2026-10-17）。守卫：`tests/guards/test_architecture.py`。
> 本仓只是 pipeline（凡影响识别产物的）；工作区、中心库、R2、任务库、审阅、评测出分、整理脚本都在 [guji-manager](https://github.com/open-guji/guji-manager)。

## 一、分层

层号小的是底层。**低层不许 import 高层**（函数内的惰性 import 也算）；同层互相 import 不限制。新顶层包先在测试的 `LAYER` 和本表登记，否则测试红。

| 层 | 包 | 一句话职责 |
|---|---|---|
| L0 基础 | `errors` `cv_root` `variants` `variant_ledger` `pair_kind` `detectors` `ocr` `hanzi` | 领域错误；**`cv_root`：仓根唯一出处**（`GUJI_CV_ROOT` 优先，config/、models/、fonts/ 一律经它找）；异体关系图与本书用字账；字对关系表（V 同义异体／C 纯形近的唯一真源）；OCR 检测器；自建汉字关系库 `hanzi`（离线 sqlite，只用标准库） |
| L1 设施 | `core` `products` `utils` `datastore` `strokes` `seg` `book_api` | **Step 引擎**（`Step`／`StepSpec`／`STEPS`／`Engine`／指纹 `code_hash`／`code_equiv`）、配置分层、钩子、跑批锁与人裁写锁（`core/feedback_lock`）；**产物仓**（`ProductStore`、`ImageCache`、产物 schema `products/kinds`）；通用工具；取钉版输入的中心库客户端；笔画识别纯算法；**切分共用原语 `seg`**（只看图量东西的纯函数，只加不改）；书仓 `code/` 能用的公开面 |
| L2 算法 | `impl` `clustering` `gold` `report` `pagetype_model` `groups` | 三条版式的缺省实现（`impl/keben`、`modern`、`free`、`wenben`；书仓 `code/` 可覆盖）；字形匹配／聚类／播种；金标信封与分片仓；Step 汇总；页型模型 `pagetype_model`（**离线工具，不进管线**：只有 `scripts/pagetype_model_train.py` 与 `research/pagetype_model/` 用）；形近字／异体字组（注册表、方法、`group_flow`） |
| L3 管线 | `steps` `gates` `shadow` `feedback` | 各 Step（`import open_guji_cv.steps` 即注册全部）；挂在 Step 上的闸；影子放行；Step 读人裁（`lookup`、`bindings`）与事件日志 `EventLog` |
| L4 小应用 | `eval` `ops` `preflight` `base_check` | 闸与 Step 用的量尺（`eval.rulers`、`colgeom`）、decide-bench 等评测框架；取钉版模型（`ops.model_blobs`）；开跑前依赖自检；底包预检（`base_check`，只读） |
| L6 入口 | `cli_v2` `api` `manager_api` | `guji-cv` 命令；pipeline 公开面（manager 只许 import 它）；manager 过渡期用 cv 内部名字的表（`_EXPORTS`，由 `test_manager_api` 守） |
| L7 | `__main__` | `python -m open_guji_cv` |

另有不含 .py 的 `pipelines/`（管线 yaml）。各包规模（2026-12-04）：`steps` 3.0 万行、`clustering` 3.0 万、`core` 1.6 万、`eval` 1.5 万、`impl` 1.5 万、`groups` 1.2 万，其余都在 7 千行以下。

**切分**：`seg`（L1）共用原语不许 import `impl`；`impl/<版式>` 下一个版式一个子目录；各书自管的切分代码在书仓 `code/`（`core/book_code.py` 加载，书之间不互相 import，由 `guji code check` 查）。旧路径对照与样页对比做法见 [切分代码结构.md](切分代码结构.md)。

## 二、层与层之间的口子

| 口子 | 位置 | 谁提供／谁用 |
|---|---|---|
| Step 注册表 | `core.step.STEPS`、`@register_step`、`StepSpec` | `steps/*` 提供；引擎与 CLI 按名字调度，不直接 import 具体 Step |
| Step 参数钩子 | `core.step.register_param_hook`（`steps/params_hooks.py` 登记五个 `_with_*`） | 引擎给 Step 补书级语料、真原型、参校本指纹等参数；core 不再 import steps（S2，12-04） |
| 产物仓 | `products.store.ProductStore`、`products.kinds.*` | 所有 Step 读写产物只走它；下游读上游产物也走它，**不 import 上游 Step 的代码**（存量 13 对 Step 模块互相 import 登记在 `tests/guards/test_step_cross_imports.py` 的 `ALLOWED`，只许减不许增；2026-12-07） |
| 图像缓存 | `products.cache.ImageCache` | 列图、字块 |
| 人裁读取 | `feedback.lookup`、`feedback.bindings`；写锁 `core.feedback_lock` | Step 读人裁；manager 写事件 |
| manager 钩子 | `core/hooks.py`（manager 经入口点 `guji.hooks` 登记） | `guji pipeline`／`status` 的 manager 行为 |
| 对 manager 的名字表 | `api`（公开面）、`manager_api._EXPORTS`（过渡） | manager 只经这两处用 cv；manager 一侧另有 `_cv._FALLBACK` 兜旧版 cv |

## 三、存量向上依赖（7 条，只许减不许增）

全部登记在 `ALLOWED_UPWARD`；修掉一条要同时从表里删掉，否则测试提示「存量已修掉」。

| 依赖 | 为什么还在 | 怎么修 |
|---|---|---|
| `clustering.rare_panel -> steps.align_ref`、`-> steps.glyph_match` | `rare_panel` 进指纹（glyph_near 等），改 import 就过期 | 等这块因功能改动本来要过期时，调用方把依赖当参数传进来 |
| `core.pipeline -> steps` | 解析管线 yaml 要先注册全部 Step | 同 S2：由 `steps` 向 core 登记、或由入口先 import steps |
| `feedback.lookup -> eval.colgeom` | `lookup` 进指纹 | `colgeom` 下沉到 L1（要 `code_equiv` MOVED 登记保指纹） |
| `gates.row_segment_gate -> eval.rulers` | 闸进指纹 | 同上，`rulers` 下沉 |
| `utils.binarized -> clustering.normalize` | `normalize` 是派生缓存键模块，不能动 | 等统一过期窗口再把 `normalize`／`canonical` 下沉 |
| `impl.keben.calibrate -> steps` | 标定工具借 Step 参数 | 把要的参数类挪到 `products/kinds` 或 `core` |

已修掉的：`core.step -> steps.*` 4 条（S2，参数钩子登记）、`utils -> clustering` 9 条（B6，种子／字体标定工具挪进 `clustering`）、`gold.store -> feedback.lock`（S2b，写锁下沉 `core`）、`console_api` 整层（B6 退役）。2026-10-17 时是 42 条。

## 四、改之前先看：两套哈希

1. **产物指纹**：Step 模块和它的 `code_deps` 一改，各书产物就判过期（`core.engine.code_hash`，只认代码：注释与模块／函数 docstring 去掉，**但模块级常量后面的属性 docstring 算代码**——`seg/cut_select.py` 的 `JUDGE_MARGIN` 说明就是这样）。PR 前跑 `scripts/check_fp_change.py --base <分叉点> --head HEAD`（只看已提交的 HEAD）。逐字节不变的改动用 `scripts/code_equiv.py check` 证明，把打印的登记行追加到 `core/code_equiv_entries.jsonl`（MOVED／SPLITS 仍在 `core/code_equiv.py`）。
2. **代码哈希进参数指纹或缓存键**：下面这些模块不在 `code_deps` 里，但按源码算哈希，改了照样让那一步过期或让缓存失效：
   - 进参数指纹（产物过期）：`steps/glyph_stages.py` 的 `STAGES_CODE_MODS`／`PAIR_CODE_MODS`（`clustering.near_route`、`groups.shape_stage`／`methods`／`ids_online`／`registry`、`groups.pair_clf`）、`steps/glyph_agree.py::AGREE_CODE_MODS`、`steps/glyph_openset.py::OPENSET_CODE_MODS`（含 `variants`）、`steps/row_segment_coltext.py`（`row_segment_pagemap` 的 coltext 指纹）、`clustering.sim_cnn`（开着时经 `sim_model_sha`）。
   - 只进缓存键（缓存失效）：`clustering/glyph_db.py::_DERIVED_CACHE_MODULES`（`glyph_db`、`normalize`、`features`、`canonical`）、`clustering/font_pack.py::CODE_MODULES`（另加 `font_glyphs`）、`clustering/seeding.py`（`features`、`lm`）、`clustering/iron_evidence.py`（`normalize`）。
   - 找全：`grep -rn "code_hash_of_module\|_CODE_MODS\|_code_sha" open_guji_cv`。
3. 上面两类之外的代码（评测、命令行、脚本、`manager_api`）叫「自由区」，可以放心动；PR 前仍跑 `check_fp_change` 确认 0 步变。

## 五、指纹区顺手清单（B9，不单为好看去动）

改这些模块的人若本来就要让该步过期，顺手清掉；单为清理去动不值得（每动一处都要 `code_equiv` 登记）：

- 指纹区未用 import 约 42 处、23 个模块（`ruff check open_guji_cv --select F401` 对照 `check_fp_change` 的模块集）。
- 指纹区无调用方的函数 4 个、只被测试调用的生产函数约 308 行（清单见 ai-team `domain/CV/规划/cv深度清理方案-2026-12-04.md` C2）。
- 巨型文件（S4，用 `SPLITS` 保指纹，等 CV2／CV3 排期）：`clustering/extractor.py`、`grid_segment.py`、`steps/row_segment.py`、`impl/keben/row_boundaries.py`、`steps/align_ref.py`。
- 第四步指纹面过宽（S3，`char_decide` 71 个依赖，等 CV3／CV4 点头）。
- 双名读口 `steps/char_decide.py`／`decide_final.py`（按 CV4 定的时间撤）。

## 六、仓里其余目录

| 目录 | 是什么 |
|---|---|
| `config/` | 随仓走的配置（`config/registry.yaml` 登记每个子目录的作用域与读者，`test_config_registry` 守） |
| `models/` | 模型清单；权重真源在 R2，按 `config/model-registry.json` 取回 |
| `scripts/` | 发版与 CI 工具（`check_*`、`code_equiv.py`、`gen_stage_docs.py`）、执行机脚本（`rerun_prep.sh`、`ensure_manager.sh`、`guji_jobs.sh`，别动）、manager 按路径跑的评测脚本（`eval_*.py`）、训练与评测台（`touch_resolve/`、`cutline_eval/`）；整理脚本 `zhengli/` 已搬 manager `tools/zhengli/`（12-18 删了转发壳） |
| `research/` | 生产模型的训练出处与仍被代码／测试读的研究工具；其余实验 12-04 已出仓到 `archive/repo-cruft-2026-12` |
| `artifacts/` | 审查页登记与仍被读的金标、人裁结果 |
| `output/glyph_store/` | 测试用样本字形库 |
| `tests/` | 按被测代码分一层子目录，见 `tests/README.md` |
| `doc/`、`wiki/` | 事实与 schema（doc）、介绍与教程（wiki） |
