# Open Guji CV - 项目说明

## 语言
- 默认使用中文进行交流

## 项目概述
古籍刻本图像 → 逐字结果的引擎，分四大步：**1 版面** `layout`（原 Step0–1，只认位置、判类型）、**2 切字** `cut`（原 Step2–4，含单列拉直；2026-11-22 用户定）、**3 识字** `read`（原 Step5-a/b，只从字块图取证）、**4 定字** `decide`（原 Step5-d 整理本对位、Step6–7；整理本对位 2026-11-22 用户定移来）。原 Step8 入库、Step9 排版输出已移到 guji-manager（第二步 `pipeline`、第五步 `output`）。cv 有自己的命令行入口 `guji-cv`（cv 文档都写它）；`guji` 是 guji-manager 的总入口，manager 通过 `guji pipeline …` 调 cv（2026-11-22 用户定）。
**2026-11-04 起本仓只是 pipeline**（凡影响识别产物的）；工作区、中心库、R2、任务库、审阅、评测、整理命令都在 [guji-manager](https://github.com/open-guji/guji-manager)（`guji_manager`，经入口点并进 `guji` 命令）。改 manager 不用给 pipeline 发版。分界见 `doc/design/拆分-pipeline与manager.md`。
数据集与评测在隔壁仓 `open-guji-dataset`；原图在 `guji-workspace`（git，2026-10-19 起只存原图）；册配置、人裁、台账、字形库在**中心库**（`guji db sync`，见 `doc/参考/datastore.md` 第六节）；产物在各机本地。

## 先看哪份
文档都在仓根 `doc/`，入口 [doc/README.md](../doc/README.md)。分工（2026-11-22 用户定）：**doc 只写事实与 schema、尽量短；介绍、教程、怎么用写 Wiki（仓里 `wiki/`）**。四个大步各一个目录 `doc/1-版面/`…`doc/4-定字/`，其中 `步骤与产物.md` 由 `scripts/gen_stage_docs.py` 从代码生成，改了 Step 或产物定义要重跑（`tests/guards/test_stage_docs.py` 守着）。

| 要做什么 | 读 |
|---|---|
| **整理一册书（从开工到交付）、跑批、人审** | guji-manager 的 `doc/` 与 Wiki（按 start／pipeline／text／feedback／output 五步） |
| 某一大步的步骤、产物、参数 | `doc/1-版面/` … `doc/4-定字/` |
| 开新书、找数据在哪 | [doc/参考/workspace_layout.md](../doc/参考/workspace_layout.md) |
| 看包分层、谁能依赖谁、改动前要注意什么 | [doc/参考/module_map.md](../doc/参考/module_map.md)（守卫：`tests/guards/test_architecture.py`） |
| 改切分代码（各套书自管、原语库、样页对比） | [doc/参考/切分代码结构.md](../doc/参考/切分代码结构.md) |
| 改完切分代码，几分钟内看有没有切坏别的书 | [doc/2-切字/切分快速回归.md](../doc/2-切字/切分快速回归.md)（`python scripts/cut_quick.py run`，推 dev 前跑） |
| 让某页／某列／某格按人说的切（15 种人定切分、优先级） | [doc/2-切字/切分覆盖.md](../doc/2-切字/切分覆盖.md) |
| 改算法之前 | [doc/经验/管线手册-踩坑与负结果.md](../doc/经验/管线手册-踩坑与负结果.md)（踩坑、量法、负结果）、[doc/经验/切分四步-研发记录.md](../doc/经验/切分四步-研发记录.md)（切分四步） |
| 各步的设计与失败案例 | [doc/design/](../doc/design/) |
| 调研、文献、基准、负结果 | [doc/research/](../doc/research/) |
| 格式（guji-page、guji-format、pages.json） | [doc/formats/](../doc/formats/) |
| 开关开不开（A/B 实验、开关登记）| [doc/参考/exp_framework.md](../doc/参考/exp_framework.md)、[doc/开关登记表.md](../doc/开关登记表.md) |
| 产物指纹、过期、跨册新鲜度 | skill `cv-pipeline-ops` |
| 已退役与过期的文档 | [doc/archive/](../doc/archive/)（含旧 CLAUDE.md 的长索引原文） |

## 怎么干活
- **前台用控制台，后台用命令行**：cv 自己的入口 `guji-cv`（大步工具可带前缀，如 `guji-cv layout preclean`）：`guji-cv pipeline <管线> <册>`（`--from/--to` 可写大步名）、`guji-cv step`、`guji-cv status` 在本仓；`close-check` / `recheck` / `cache` / `collate` / `gold` / `eval` / `db` …由 guji-manager 提供，走总入口 `guji`（manager 文档里写 `guji pipeline …`）。
  别直接调 `scripts/` 下的散脚本做书的整理，manager 文档里点名的除外。
- 当前只优化**正文页**；目录、职名、序跋、牌记先不管，指标按正文与非正文分开报。
- 旧的 v1 命令（`python -m open_guji_cv run/extract/preprocess`）已退役，不要在上面加东西。

## 改代码的规矩
- **分支**（2026-10-20 起，`doc/版本号规矩.md` 第三节）：**不开 PR，直接 commit 推 `dev`**（12-08 sheldon 定，取代此前「PR 投 dev」）；发版时从 dev 切 `rc/vX.Y.Z` 测试，rc 只收本版修复（修复合回 dev），测完 rc 用 merge commit 合进 main，**在 main 的合并提交上打 `vX.Y.Z` 才算发完**，打完跑 `python scripts/check_release_tags.py` 核对。main 不直接收 PR。合之前跑 `python scripts/check_rc_target.py <目标分支>`。
- **产物指纹**：Step 模块和它的 `code_deps` 一改，各书产物就判过期。动这些文件前想清楚是否值得让各书重算。
  纯提速、产物逐字节不变的改动，用 `scripts/code_equiv.py check` 证明后把它打印的登记行追加到 `core/code_equiv_entries.jsonl`（MOVED／SPLITS 仍在 `core/code_equiv.py`），不让各书过期（见该模块头）。
- **测试只依赖本仓库、只依赖 `tests/` 下冻结的数据**（例外：cv 表里按 sha 钉死的 R2 文件，模型／字体／底库语料，测试开跑前缺了自动取回，用户 11-04 定）；单元测试自己造数据（`tests/helpers.py`），对真书数据的质量断言归评测（`guji eval run`），不进测试。细则见 `tests/conftest.py` 模块头、`tests/fixtures/README.md`；`tests/guards/test_suite_hygiene.py` 是守卫。
- 跑全量：`.venv/Scripts/python -m pytest tests/ -s -p no:cacheprovider -n auto`（`-s` 必须带；`-n auto` 用 pytest-xdist 按核数并行，随 `[dev]` 装；Windows 下要结果就加 `--junitxml=…` 再解析）。2026-12-04 实测（云端 Linux、装 torch）：约 6140 条，并行 4 分 40 秒。单跑几个文件不用 `-n`，起 worker 反而慢。测试按被测代码分一层子目录（`tests/README.md`）；PR 上 CI 的 `cv-tests` 跑不取 R2 的部分（取 R2 的标 `needs_r2`），`fp-change` 查指纹。
- 新测试要能并行：不往模块级 `os.environ` 写东西不还原、不写进程外的共享路径；要从原图跑 Step1–4 用 `helpers.run_keben_from_raw`（同进程同输入只真跑一次）。
- 装了 torch 才跑的约 7 条，装了 `rapidocr-onnxruntime` 才跑的 3 条，缺件是跳过不是失败。
- 环境类缺件也是跳过（2026-12-12）：R2 文件没取回（没令牌／网络不通）时标 `needs_r2` 的约 120 条跳过；影子模型与本机 scikit-learn 大小版本不符时标 `shadow_model` 的 26 条跳过；收尾打一行「N 条因环境缺件跳过」。发版机、代合前要环境齐全的全套设 `GUJI_TEST_STRICT_ENV=1`，缺件照常失败。新写要读 R2 模型的测试记得标 `needs_r2`。

## 环境
- Python 3.12，用 uv 建 `.venv`：`uv venv .venv --python 3.12 && uv pip install -e ".[torch,dev]"`；整理一册书还要装 manager：`uv pip install -e ../guji-manager`（册钉了字形库／模型／语料时 `guji pipeline` 没 manager 会拒跑）；要控制台再装 `uv pip install -e ../guji-console`（2026-10-28 拆成独立包，`guji console` 由它提供）。
- **装完自检** `python -c "import torch, scipy, cv2"`：缺件不报错，只会悄悄降级。`guji pipeline`／`step` 起跑前会查这次要跑的步骤缺不缺 torch／权重／joblib，缺了拒跑（`--allow-missing-deps` 放行）。
- **重放评测前再自检一次**（2026-12-02）：`python -c "import torch, joblib"` ＋ `guji cache pull-rare-index --charset unicode-cjk-ab`。decide-bench（`decide_bench/run.py`、`dyn.py`，即 decide／decide-gate／decide-groups）起跑就查这些依赖，缺了退出码 2 拒跑（`--allow-missing-deps` 或 `GUJI_ALLOW_MISSING_DEPS=1` 放行，只提醒，不要在出分的机器上用）；exp 跑完任一步全页失败、或收尾 char_decide 一页没有，整个变体判失败不往下评；score 只在变体里根本没有 char_decide 这一步时才读旧 seed_admit（标 fallback），目录在而页空报错（脉经 12-02 缺 torch 重放曾因此 human_leak 1474/1520 而无人察觉）。
- 环境变量：`PYTHONIOENCODING=utf-8`（Windows 必设）、`PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True`、`GUJI_WORKSPACE=<书的工作区>`。
- 带 book 的命令都要 `-w <工作区>`。
- 产物在 `<工作区>/products/<book>/<step>/p0024.json`，列图和字块在 `cache/`，任务记录在 `runs/`。

## 字形库
- 一本书的字形真源在**中心库**，本机副本在数据目录 `$GUJI_DATA_HOME/<分支>/<工作区 id>/output/glyph_store/`（加 `feedback/events/`）；
  工作区里只留 `workspace.yaml` 和标记 `.central.json`。开工 `guji db sync -w <工作区>`（没迁的先 `guji db migrate`），
  审完再 `guji db sync`。SQLite 索引 `output/glyph.db` 在工作区，拉到新字形库时自动重建。
- 本仓 `output/glyph_store/` 是没设 `GUJI_WORKSPACE` 时运行兜底用的样本库（测试不许读 `output/`）；根目录早期遗留的跨书 `glyph_store/` 已于 2026-10-06 删除（可从分支 archive/pre-cleanup-2026-10-06 找回）；字体字形不进 git，由 `fonts/` 确定性重建（见 `fonts/README.md`）；自由字体文件 2026-12-07 起也不进 git，按 sha 存 R2，`guji font fetch` 取回。

## 云服务器（2026-09-30 起搁置）
- 内存额度、systemd 托管控制台等旧说明见 `doc/archive/snap_autoimport.md` 与 overview `机器清单.md`。整理一本书一律在本地做。
