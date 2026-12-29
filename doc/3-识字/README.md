# 3 识字（read）

原九步的 Step5-a、5-b。**只从字块图取证**：两路各自给每格证据，互不投票，交给 [4 定字](../4-定字/README.md) 裁决。整理本对位（原 5-d `align_ref`）不读字块图，2026-11-22 起归 4 定字（Sheldon 定）。

| 小步 | 步骤 id | 产出 |
|---|---|---|
| 3a 字形库匹配 | `glyph_match` | 每格在本书字形库里的 same／unsure／diff 三档判决与逐实例证据（指纹带库版本） |
| 3b 形近字组分析 | `glyph_near` | 触发了形近字组的格，按书配置挂的看图方法（`groups/near_methods/`，十一种）给组内各字一个分＋证据；不定字（v0.10.34 起 79 个通用组缺省挂上，`universal: false` 关） |
| 3c 按图候选 | `glyph_candidate` | r5 向量全字表前 50＋异体族展开（缺省开，12-16；配法见[候选字开关与缺省](候选字开关与缺省.md)） |
| 3f 外部单字 OCR | `glyph_ocr` | fang718 Unicode 单字 OCR（PP-OCRv6，101,997 类）每格前 50 个 [字, 分]（缺省关，要 extra `onnx` 与模型 `glyph_ocr_unicode`）；3c 开 `ocr_fuse` 时并进候选重排，收尾见到它就给候选加 `evidence.glyph_ocr`、缺首位时补一条。只出证据，不定字。量法见 `clustering/uni_ocr.py` 模块头 |
| （旧）生僻字候选 | `rare_candidates` | 字体模板＋CNN 的融合候选；退役中（结构拆分 A7），读口改读 3c |
| 3d 字块图其他特征 | `cell_traits` | 每格 cut／border／residue／stain／merged／blank 原始分（v0.10.52 起缺省开；判法见 `clustering/cell_traits.py` 模块头）；收尾 `glyph_analyzer` 放进 `traits` |
| 3e 看图大模型（条件） | `glyph_vis` | 3a／3b 不够好的少数格只看字块图问大模型「刻形像哪个候选」（缺省关；`model` 空只读缓存、没命中出 ask）；缓存 `<feedback>/vis_glyph/`（kind `vis_glyph`，不是人裁、不算钉）；结论进收尾 `vis`／`evidence.v`，不出 p。触发、参数、缓存键见 `steps/glyph_vis.py` 模块头 |
| 收尾 | `glyph_analyzer` | 汇总成每格一条 `FinalRec`（候选＋p＋证据、`p_map`、`near`、`vis`、`traits`），第四步只读它（v0.10.34 起缺省开） |

- **各子步做什么、不做什么、开关、bench、测试集、已知缺口，整步验收表**：[子步.md](子步.md)。
- 收尾产物字段与口径（定稿）：[收尾产物.md](收尾产物.md)。
- 字形库自检（离线模块 `3-lib-selfcheck`，命令、依赖、检测算法、评测）：[库自检.md](库自检.md)。
- 3b 触发、十一个看图方法、证据与指纹约定：[形近字组分析-3b.md](形近字组分析-3b.md)。
- 候选字相关的开关（缺省、哪些书开了、何时开何时关，3c 为什么缺省关）：[候选字开关与缺省.md](候选字开关与缺省.md)。
- 各步的输入输出、参数缺省值：[步骤与产物.md](步骤与产物.md)（从代码生成）。
- 形近字组登记表（八处来源合一的 `near_groups/2`、schema、读口）：[形近字组登记表.md](形近字组登记表.md)；各表互相冲突的清单：[near_conflicts.json](near_conflicts.json)（`scripts/check_near_conflicts.py` 生成）。
- 形近字对分类器的给字门槛（建模时逐层设置、运行时按对覆盖）：[形近字对给字门槛.md](形近字对给字门槛.md)。
- 3b 形近字组整体 benchmark（触发量、覆盖率、方法间一致率、ECE、耗时、指纹）与临时校准表：[3b整体benchmark.md](3b整体benchmark.md)。
- 文意缓存（己已巳、日曰、未末等大模型按文意判的结果，证据缓存、不是裁定）：格式与 schema 版本见 [文意缓存.md](文意缓存.md)。
- 3e 离线 ask（不调模型服务、只写本机）：`python -m open_guji_cv.feedback.llm_queue vis-export <册…> -w <工作区> --out <目录>` 把 pending 的 ask 去重、跳过已答，落出题图 PNG（与在线送模型同口径）＋`manifest.jsonl`＋`prompt.md`；对话判完 `vis-import <答案.jsonl> --name <名>` 核对后写 `vis_glyph` 缓存（`model=session:<名>`，书配置 `accept_models` 要列上），再从 `glyph_vis` 起 `--force` 重跑。见 `feedback/vis_queue.py` 模块头。
- 本大步的工具命令：`guji-cv read rare`（生僻字单查、批量）；现代排印本播种用 `calibrate-font`、`witness-align`、`witness-align-stream`、`seed-witness`。
- 字形库、语料、模型的版本钉法：[../design/字形库按版本钉-细设计.md](../design/字形库按版本钉-细设计.md)、[../design/语料库分层版本.md](../design/语料库分层版本.md)、[../design/模型系统.md](../design/模型系统.md)。
- 相关设计：[glyph_match_stack](../design/glyph_match_stack.md)、[5b-库字档](../design/5b-库字档.md)、[5b-笔画证据](../design/5b-笔画证据.md)、[特殊符号进字符候选集](../design/特殊符号进字符候选集-设计.md)、[Step5-7 操作一览](../archive/design/Step5-7-操作一览.md)。

数据定义（指标键、progress_metric section、bench 结果指标名统一）：[数据定义.md](数据定义.md)
