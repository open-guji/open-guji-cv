# 模块地图：包分层、各包职责、依赖方向（2026-10-17）

> 目的：让「谁可以依赖谁」有一张写下来的表，并由 `tests/test_architecture.py` 守住。
> 这是**现状的固化**，不是重构方案：2026-10-17 的分析里，包与包之间向上依赖共 42 条（存量），
> 全部登记在测试的 `ALLOWED_UPWARD` 里，**只许减不许增**。

## 一、分层

层号小的是底层。**低层不许 import 高层**（函数内的惰性 import 也算）；同层互相 import 不限制。

| 层 | 包 | 一句话职责 |
|---|---|---|
| L0 基础 | `errors` `cv_root` `variants` `variant_ledger` `gloss` `detectors` `ocr` `hanzi` `pair_kind` | 领域错误信号；**`cv_root`：cv 仓根唯一出处（`GUJI_CV_ROOT` 环境变量优先，没设用源码所在仓根；config/、models/、fonts/ 一律经它找，不再各处写 `Path(__file__).parents[N]`；模块级常量 import 时取值，环境变量要在进程启动前设）**；异体关系图与本书用字账；单字释义；OCR 检测器与 paddle 子进程 worker；**自建汉字关系库 `hanzi`**（字、关系边、IDS 与部件、形近对，离线 sqlite，只用标准库，见 [design/汉字字形与关系库-总设计.md](../design/汉字字形与关系库-总设计.md)）。**字对关系表 `pair_kind`**（形近字两种关系 V 同义异体／C 纯形近的唯一真源，语义表与关系图加载时都套它）。无内部依赖 |
| L1 设施 | `core` `products` `utils` `formats` `datastore` `strokes` | **Step 引擎**（`Step`／`StepSpec`／`STEPS` 注册表／`Engine`）；**产物仓**（`ProductStore`、`ImageCache`、产物 schema）；通用工具；对外交换格式（guji-page 等）；**中心库**（`datastore`：Postgres 表结构、从 guji-workspace 幂等导入与核对、R2 图片上传，只依赖标准库＋psycopg，不进任何 Step 的 `code_deps`）；**笔画识别 `strokes`**（已知字码时把笔画模板逐笔贴到字块上，出每笔位置、落墨率、独占率；差一笔、量几何两种判据的纯算法，判法外壳在 `groups`；设计见 ai-team `domain/CV/字形领域/笔画识别模块-设计-2026-11-07.md`） |
| L2 算法与产出 | `clustering` `gold` `report` `render` `pagetype_model` `groups` | 字形匹配/聚类/播种（`clustering`，最大，约 2.4 万行）；金标信封与分片仓；Step9 汇总层；叠图与阅读排版；页型模型；**形近字／异体字组 `groups`**（注册表、方法数组、统一流程 `group_flow`；规范与各组卡见 [字组/](../4-定字/字组/README.md)） |
| L3 管线 | `steps` `gates` `shadow` `feedback` | 各 Step 的适配（`import open_guji_cv.steps` 即注册全部 Step）；挂在 Step 上的闸；影子放行闸；裁定事件与路由（`EventLog`） |
| L4 应用 | `eval` `review` `snap` `ops` `exp` `jobs` | 评测；审阅批次与卡片；快照导入；发布/部署运维；A/B 实验框架；**任务库**（`jobs`：重跑／评测任务交到 Neon `jobs` schema、执行方领单跑单，只依赖 `datastore`，见 [design/重跑任务库.md](../design/重跑任务库.md)）。意见池（`opinions`，M11）以及 `guji source`／`cellvotes`／`freeze` 的命令层 2026-11-02、`exp`／`snap`／`events`／`eval`／`check`／`collate` 等 15 条命令层 2026-11-04 已搬到 guji-manager。**2026-11-04 拆分 P2 第四批**：cv 里已没有别的模块依赖的 manager 一侧代码整批搬去 guji-manager（同路径，`guji_manager.review.cards` 等）：`review`（只留 `verdict_view`）、`feedback` 生产侧（harvest、step8、cell_review、web_votes…）、`eval`（只留 rulers、colgeom、round_check）、`exp`（只留 compare、labels、stats）、`formats`、`render`（只留 overlay）、`snap`、`ops` 大部分（留 `guji pipeline` 要用的 prep、preflight、rerun_stale 等）、`report.html／run／progress`、`gold.transfer`、`datastore` 的 backup／spreads／verify／source_xform，以及命令 close-check、db、store、recheck、promote、corpus、glyph-db、model、font 等。**P3（同日）**：任务库执行方与 `guji job`（`jobs` 的 runner、cli、board…）搬去 guji-manager，cv 留 spec、store、jobsdb。**P4（同日）**：`ops` 只剩 model_blobs，`render`、`review`、`exp` 整包搬走，`guji rerun／pagekinds／cache／product／products／perf` 搬走；`guji pipeline`／`status` 的 manager 行为改成钩子（`core/hooks.py`，manager 经入口点 `guji.hooks` 登记）；`preflight.py` 归 pipeline |
| L5 控制台 | `console` | FastAPI 后端（`console/routers/*`）＋无构建前端，`guji console` 启动 |
| L6 命令行 | `cli_v2` `cli_products` `cli_perf` | `guji` 命令（pipeline / step / status / close-check / recheck / cache / collate / gold / eval …） |
| L7 入口 | `__main__` | `python -m open_guji_cv` |

（总说明见 [切分代码结构.md](切分代码结构.md)）**切分的两个包（2026-10-30，Sheldon 定，设计见 Claude Doc《切分模块化：共用原语库＋每套书自管切分》）**：`seg`（L1）放共用原语——只看图量东西的纯函数，参数写在签名上，**只加不改**，不许 import `books`；`books`（L2）下一套书一个子目录（`siku_zongmu` 殿本四庫總目、`shiji_wyg` 史記文淵閣本、`zengguang_youxue` 增廣幼學須知、`beixing` 北行日錄），页型怎么认、参数还是函数由这套书自己定，**套书之间不互相 import**。册 yaml 的 `seg_set:` 指定归属（`core/seg_set.py` 登记，不写按管线推）；产物指纹按套书算（`OVERRIDES`：这套书覆盖了哪些缺省实现，Step 壳按它选模块、指纹也按它换模块）。步骤 id 与产物格式不变。守卫在 `tests/test_architecture.py`。旧路径对照：`utils/border_geometry` 拆成 `seg/frame_types`＋`seg/polyline`＋`impl/keben/border`，`utils/peak_line_search` 拆成 `seg/lines`＋`seg/grid`，`utils/column_projection` 拆成 `seg/warp`＋`seg/profile`＋`impl/keben/column`，`utils/column_triage` → `impl/keben/column_triage`，`utils/locate_gutter` → `seg/locate_gutter`（指纹靠 `core/code_equiv.SPLITS` 保持不变）。每套书一份样页单 `books/<套书>/samples.yaml`；改切分代码的 PR 先 `python scripts/seg_samples.py affected` 看牵动哪几套，再 `submit` 往任务库交改前／改后对比单（或 `local` 本机跑），变了的页要看图判对错。

## 二、各层之间的「接口」是什么

互相不必知道对方内部，只通过下面这些已有的口子说话：

| 口子 | 位置 | 谁提供 / 谁用 |
|---|---|---|
| Step 注册表 | `core.step.STEPS`、`@register_step`、`StepSpec` | `steps/*` 提供；`core.engine` 和 CLI 按名字调度，不直接 import 具体 Step |
| 产物仓 | `products.store.ProductStore`、`products.kinds.*`（schema） | 所有 Step 读写产物只走它；下游读上游产物也走它，**不 import 上游 Step 的代码** |
| 图像缓存 | `products.cache.ImageCache` | 列图、字块的读写 |
| 裁定事件 | `feedback.events.EventLog`（只追加、带批次与序号、消费幂等） | 审阅/控制台写事件；`feedback.consumers` 消费 |
| 金标 | `gold.store.GoldStore`、`gold.item` 统一信封 | 评测与建集读写 |
| 控制台 HTTP | `console/routers/*`（`/api/...`） | 前端与外部审查页调用；路由层不放业务逻辑，业务在下层 |
| 命令行 | `guji ...`、`python -m open_guji_cv` | 前台用控制台，后台用 `guji` 命令（见 `console_manual.md`） |

## 三、已知的向上依赖（存量，42 条）

按「谁依赖了谁」归类，全部登记在 `tests/test_architecture.py::ALLOWED_UPWARD`：

| 类别 | 条数 | 例 | 想修的话 |
|---|---|---|---|
| `utils`/`products` → `clustering` | 10 | `utils.binarized → clustering.normalize`、`font_calibrate*`、`seed_witness` | `clustering.normalize`／`canonical` 本质是底层图像工具，应下沉；**动它会让各册产物判过期**，要等统一窗口 |
| `core` → `steps`/`clustering`/`review` | 6 | `core.step` 为指纹／可选消费者查 `steps.*` | 改成由 `steps` 向 `core` 注册 |
| `report` → `eval`/`feedback`/`review` | 6 | `report.progress`、`report.collate` | 汇总层依赖应用层，把共用函数下沉 |
| `gold` → `feedback`/`steps` | 5 | `gold.transfer`、`gold.v2_align` | 同上 |
| `clustering` → `steps`/`console` | 3 | `clustering.rare_panel`、`glyph_selfcheck` | 调用方把依赖当参数传进来 |
| 其他 | 9 | `utils.calibrate → steps`、`review.cards → console`、`render.overlay → gates.query`、`formats.guji_page_cv → report.slots`、`feedback.* → eval/review`、`gates → eval` | 逐条看 |

另有一对**同层环**，守卫测试看不到：`ops` ↔ `snap`。

## 四、改之前先看

- **产物指纹**：Step 模块和它声明的 `code_deps` 一改，各书产物判过期（`core.engine.code_hash`）。
  下沉 `clustering.normalize` 之类被 Step 依赖的文件，就是在让各册重算——别在 GUJI-525 上线、窗口甲核对这类节点前做。
  不在任何 `code_deps` 里的文件（评测、控制台、脚本用的模块）可以放心动。
- **新增顶层包**：先在 `tests/test_architecture.py` 的 `LAYER` 和本文第一节登记，否则测试会红。
- **修掉一条存量**：同时从 `ALLOWED_UPWARD` 里删掉它，否则测试会提示「存量已修掉」。
- **别用新的惰性 import 绕环**：守卫连函数内的 import 也看。

## 五、2026-10-17 清理记录

- 删 `steps/_v1_bridge.py` 与 `tests/test_v1_bridge.py`：v1 `CharInstance` 桥（阶段 B0），无任何 src 引用，只有它自己的测试在用。
- 根目录 `HANDOFF_S2/S3/Z_jys/Z_ry.md` 归档到 `doc/archive/handoffs/`。
- 删 `steps/step6_signals.py`（X1 实验空壳 54 行，无注册、无调用方、不在任何 `code_deps`）。X1 完整代码在存档分支 `archive/pre-compress-2026-10` 的 `2401bb5a`，结论与取回办法见 `design/16-各步决策改学习模型-盘点.md` 末尾。
- **没删、留给后面**：vulture 扫出的约 30 个未引用函数（如 `GlyphKnnSource`、`scrub_nonchar`、`synth.make_dataset`、`reflow_page`、`measure_book_*`）。
  Step 类、路由处理函数是装饰器注册，不是死代码，别按 vulture 的结果删。

## 六、后续

- **pipeline / manager 拆分（2026-10-27 起，2026-11-04 完成）**：本仓只剩 pipeline，manager 一侧（工作区、中心库、R2、任务库、审阅、评测、整理命令等）都在 [guji-manager](https://github.com/open-guji/guji-manager)。归属见 `tests/test_architecture.py` 的 `PIPELINE_PKGS`，设计与经过见 [design/拆分-pipeline与manager.md](../design/拆分-pipeline与manager.md)。守卫：pipeline 不许 import manager（存量 0 条）；manager 要用 cv 的名字一律经 `manager_api`，控制台经 `guji_manager.console_api`。

- 剩余的包级向上依赖怎么分批清理：[design/模块化后续计划（待Mila定）.md](../design/模块化后续计划（待Mila定）.md)（**待 Mila 定，未执行**）。
- 形近字／异体字组：规范、总表与各组卡在 [字组/](../4-定字/字组/README.md)。
