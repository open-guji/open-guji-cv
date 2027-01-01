# 4 定字（decide）

原九步的 Step5-d、Step6–7。先把整理本对到字格上，再把第三步的字形证据、整理本和上下文合起来，给每格定字，再判自动放行还是落人审。人审在 guji-manager（第二步 2b–2d、第四步）。

| 位置 | 步骤 id | 产出 |
|---|---|---|
| 4a 参照对位 | `align_ref` | 整理本（参校文本）与字格逐字对位，给每格整理本说的字（要语料；不读字块图，2026-11-22 起从 3 识字移来） |
| 4b 上下文 | `context_decide`、[`context_layered`](上下文意见.md)、`context_rank` | 按前后文给候选排序：`context_decide` 门槛化给首选（要语料），`context_rank` 填空重排（缺省关） |
| 4c 格况 | `cell_state`（缺省开，收尾必需上游；2026-11-28） | 这一格有没有要定的字：有字／空白／遮挡／印章／切坏／非字 |
| 4d 字组 | `group_decision`（缺省开，收尾必需上游；只出原料、不定字） | 已登记字组里的格：入口归属、3b 看图判法快照、字框宽高比，供收尾合证据 |
| 收尾 | `char_decide`（旧名 `seed_admit`，新旧名并认，见 [pending_reason.md](pending_reason.md)） | 每格最后判断：自动放行（带通道）或落人审（带待审原因）；进库走裁定事件 |
| 按需候选 | `glyph_candidate_late` | 3c 按需候选（2026-12-21，CV3）：放在 `char_decide` 之后，只给「未放行＋放行通道不在强通道名单」的格（规则 `post_decide_v2`，强通道＝match_ref）算 3c，页头 `trigger` 记触发集合，判缺走 `PageCand.expects`；缺省开（2026-12-23 转正），走按需还是全格由 `route_3c` 判，见 [3-识字/子步.md](../3-识字/子步.md)。方案与约定见 ai-team `domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md` |
| 候选合并 | `glyph_final` | 把按需 3c 并进收尾：同一个 `merge_cell` 重合触发格，产物同收尾（带 `evidence.c`／`cand_src`）；缺省开，随按需 3c |
| 表格读序和注 | `table_order`（只有 `grid_table` 版式放） | 认出字以后，表格每格重定读序、分正文和注，只记要改的格（`table_order`）；见 [表格处理](../design/表格处理-CV1到4步.md) 第五节 |
| gate | `decide_gate` | **只检测、不判断**（2026-11-28）：读第四步全部产物，每页出检测清单（`fail`／`flag` 两级）；不改任何格、不挡别的步骤、不进任何步骤的指纹。挂在 `char_decide` 出口，永远最后跑；检测项见 [decide_gate.md](decide_gate.md) |

- **子步、收尾与 gate 的划分（2026-11-28 用户定）**、与现有代码的对应、分期：[子步.md](子步.md)。4c、4d 已是独立 Step 且缺省开（2026-11-28 Sheldon 定，收尾必需上游）、gate 缺省关；验收按 [../验收标准.md](../验收标准.md)。
- 字史放行通道（参校缺字格，机器规则；`match_char_track`）：[字史放行.md](字史放行.md)。
- AI 判「不对」否决（`confirm v=not_a_char level=ai` → 退回待审，X02）：[AI否决读口.md](AI否决读口.md)。
- 扁条闸（放行字是 一二三丁而字框像框线残段 → 送审，缺省开）：[扁条闸.md](扁条闸.md)。
- 孤立「一」放行（印刷「一」下接「卷」→ 放行，缺省开）：[孤立一放行.md](孤立一放行.md)。
- 无整理本字的「一二三」闸（放行字是一二三而整理本这一位没有同字 → 送审，恒开）：[无整理本字一二三闸.md](无整理本字一二三闸.md)。
- 文意缓存读口（`seed_admit.wenyi_read`，缺省关）与留人审口径：[文意缓存读口.md](文意缓存读口.md)。
- 各步的输入输出、参数缺省值：[步骤与产物.md](步骤与产物.md)（从代码生成）。
- 产物字段口径：[产物字段.md](产物字段.md)；按书基线（子步指标、gate、开关回放）：[基线-2026-11-28.md](基线-2026-11-28.md)。
- 待审原因的取值：[../design/待审原因PendingReason.md](../design/待审原因PendingReason.md)。
- 本大步的工具命令：`guji-cv decide variants`（本书用字账）。
- 影子闸、第七步回放评测：[shadow_gate.md](shadow_gate.md)、[step7_replay_eval.md](step7_replay_eval.md)。
- witness3 通道（三证人同源只算一票）：[witness3通道.md](witness3通道.md)。
- 看图判裁定（`vis_ruling`）的窗口键：[看图判裁定窗口键.md](看图判裁定窗口键.md)。
- 字组复核／补放里几路解法给不同字（Z02 `group_conflict`）：[字组/判法打架.md](字组/判法打架.md)；长尾文意组 L3 在线＋二审小组推广：[字组/长尾文意组-L3在线推广.md](字组/长尾文意组-L3在线推广.md)。
- 形近字组：[字组/](字组/README.md)；设计见 [形近字组-5a分流与第7步对接](../design/形近字组-5a分流与第7步对接.md)、[形近字组-按对分类器](../design/形近字组-按对分类器.md)、[variant_strategy](../design/variant_strategy.md)。
- 字格永久编号 u（裁定按 u 查、书级 `seed_admit.ruling_by_u`、人裁绑定与字形库键）：[../参考/字格永久编号u.md](../参考/字格永久编号u.md)。
- 相关设计：[14-准确率优先-Step6与Step7重设计](../design/14-准确率优先-Step6与Step7重设计.md)、[降人审漏斗-管线侧对照](../design/降人审漏斗-管线侧对照.md)、[15-人裁锚定与重切后重绑定](../design/15-人裁锚定与重切后重绑定.md)。

原第 8 步（裁定事件回流、入库）和第 9 步（排版输出）已移到 guji-manager：入库归它的第二步 `pipeline`，排版输出归第五步 `output`（`guji output export md|format|wikisource|reflow`、`guji output collation-report`）。第 9 步的代码（导出、对勘、体检表）在 cv v0.9.0 整个搬进 manager `guji_manager/output/`；cv 只留字位流 `report/slots.py` 和整理本 `report/witness.py`，`feedback/` 留作库函数给 manager 调。

## `seed_admit` 的代码分块（2026-11-28 起，P1a，纯搬家、指纹不变）

设计见 ai-team `domain/CV/A24/第四步定字-子步重构设计-2026-11-28.md`。步骤 id、产物、参数都没动；原先一个 7,500 行的 `seed_admit` 按位置拆成下面这些文件，`seed_admit.py` 只剩 `SeedAdmitStep`（主循环与后处理遍的次序，**改次序＝改产物**）并 re-export 全部旧名字。

| 文件 | 内容 | 对应设计里的位置 |
|---|---|---|
| `decide.py` | `ref_of(ctx, page)` 合并读口（`{格: {ref, via: text\|coord\|pin, op}}`）、`text_refs`／`coord_refs`（`seed_admit._align`／`_coord_refs` 只是它的包装）、`_opt` | 4a 读口 |
| `seed_admit_cell_state.py` | 遮挡、印章空白、墨点、字框几何（`seg_box_check`）、夹注不齐、符号、表头公式 | 4c 格况 |
| `seed_admit_groups.py` | group_flow、看图判裁定、日曰己已巳按文意定字（旧称折叠组）、近形 p、人裁字形表；`_flow_config`（字组流程配置，收尾与 4d 共用）、`_entry_config`（4d 出入口归属用） | 4d 字组 |
| `seed_admit_pick.py` | 选刻形、铁证、独证、文意异议、码位表、书级钩子取数 | 收尾·定字 |
| `seed_admit_lanes.py` | 整理本／无参照放行通道与降审护栏各遍 | 收尾·放行 |
| `seed_admit_veto.py` | `shadow_veto`、follow_ref 否决、witness3 近邻否决 | 收尾·否决 |
| `seed_admit_reasons.py` | 疑问码 `doubts`、上下文／乱码护栏 | 收尾·原因 |
| `seed_admit_altcut.py` | 备选切法挑列（`alt_select=admit`） | 挑切法 |
| `seed_admit_page_params.py` | 无参照页换参数、参校本准确度分档 | 按页参数 |
| `seed_admit_shapes.py`、`seed_admit_common.py`、`seed_admit_params.py` | 字形判官各遍、共用小工具、参数类（此前已拆） | 4d／共用 |

- 指纹：新模块都在 `seed_admit` 的 `code_deps` 里，`code_equiv.SPLITS` 把它们合回原来的 `seed_admit`／`seed_admit_lanes` 两项，各书各步指纹不变。
- 测试里换函数：各遍搬走后，调用方在哪个模块就查哪个模块的全局名，用 `tests/helpers.py` 的 `patch_seed_admit(monkeypatch, "名字", 值)` 在各模块里一起换。
- **收尾步改名 `seed_admit`→`char_decide`（2026-11-28）**：分两版发，本版只是兼容读口，产物仍写 `seed_admit`；新旧名读法、迁移命令、`pending_reason` 字段与 cv 将来直写的原因集合见 [pending_reason.md](pending_reason.md)。
- **4c、4d、收尾的产物字段**：见 [产物字段.md](产物字段.md)（2026-11-28）。

## 4d `group_decision`（2026-11-28 起，P3c；同日起缺省开）

Step `group_decision`，产物 kind `group_decision`（`products/kinds/group_decision.py`，numeric 一页一份）。**只出原料、不出决定**：

| 字段 | 内容 | 收尾读不读 |
|---|---|---|
| `cells[].lift` | 字组入口归属（待审口径）`[组 id, lift\|joint]` | 读（`ran` 里有 `entry`；只给仍是待审口径＝没放行、非人裁、非字组通道的格用，已放行格的复核入口读最终放行字，仍现算） |
| `near[<方法>]` | 3b `glyph_near` 看图判法原样结论快照（键形同 `_near_from_3b`／`_near_by_model_from_3b`） | 读（`ran` 里有 `near:<方法>` 才读） |
| `wh`、`cells[].aspect` | 字框宽高、按组宽高比（现 ry）；只是证据，窄宽判与门槛在收尾 | 读（`fold_aspect`：`aspect` 优先，没有按 `wh` 现算比值） |
| `handling` | 按组处理方式定稿快照（登记表缺省＋书级 `params.group_decision.handling` 覆盖，`resolved` 进指纹） | `handling_read` 开才读（缺省关）：按各组 action／context／aspect／methods 选证据（4d 缺省开）|

不做：补放／改字／降审、字组文意各层、裁定缓存、`vis_ruling`（读邻格放行状态，窗口键随前面各遍变）。`vis_ruling` 及其后各遍次序、`ask`、`evidence.vis_ctx`、`evidence.group` 位置不动。**缺省开（`params.group_decision.enabled`），是收尾必需上游**。

### 4c、4d 缺省开与收尾内联现算的删除（2026-11-28，Sheldon 定）
`cell_state.enabled`、`group_decision.enabled` 缺省 `true`，`char_decide` 的 `consumes` 含 `cell_state`、`group_decision`；原参数 `cell_state_read` 取消（一律读产物）。**删掉**的内联现算（只为「4c／4d 没跑」准备的）：
- 4c 六个探测器（遮挡、盖章空栏、字框几何、墨迹格旗、夹注不齐、题列套语）收尾里的现算；`_jiazhu_uneven_pass`／`_header_formula_pass`／`_seg_box_pass`／`_ink_mark_pass` 必须给 4c 的原值。
- 4d 字框宽高的 `char_index` 现算（`_fold_pass` 的 `wh`／`aspect` 只读 4d 产物）。
- 缺 4c／4d 产物、或 4c 产物缺收尾开着的探测器：直接报错，不静默退回。

**保留**（不是「4c／4d 没跑」才用）：已放行格的字组复核入口（读放行状态，4d 只预算待审口径）、看图判法在 3b 没跑／备选切法列／模型指纹不一致时的本地现算（`_near_from_3b`／`_near_by_model_from_3b`）。
**指纹变更**：第四步从 `cell_state` 起各书过期（只重算第四步，结果应不变）。

## 2026-12 以来收尾的变化（CV4，12-15 补；现状梳理全文见 ai-team `domain/CV/CV4/第四步定字收尾-现状梳理-2026-12-15.md`）

- **种子口径（12-14，GM3 定口径 A）**：冷启动种子（`cold_start_char_card`）不算人裁，`char_decide` 标 `provenance=seed`、`channel=seed`；AI 文意高置信≠种子字挂待审（doubt `seed_wenyi_conflict`→`ruling_conflict`）；页头 `n_seed` 单列。
- **人裁读口（12-12/13）**：单字决定搬 `text_decision`，confirm 读写走 EventLog；`human_by_u`／`human_u_prefer` 口径见 [../参考/字格永久编号u.md](../参考/字格永久编号u.md)。
- **AI 放行闸（12-13）**：`ctx_release_gate`／`groups/release_gate` 同口径——strong 按高置信放，非 strong 按中置信要证据，`diff_hold` 全置信度拦；机器≠参校字不得盲二选一放行，见 [参校不同字放行规矩.md](参校不同字放行规矩.md)。
- **新增／收紧的遍**：`ref_hint_dissent`（12-15，正文格 ref_hint 与参校类放行字不一致不放）、`edge_pair_follow_ref`（12-12，缺省开）、`char_decide_reasons` 同步 manager 校准（C01、并格判据、L01 折叠同字异码位）。
- **4a 补位**：`align_ref.page_fill`／`title_whole_match`／`anchor_neighbor`（缺省关，见 [步骤与产物.md](步骤与产物.md)）；逐列本整页错一列单独记原因。
- **评测口径（12-14）**：decide-bench 按本书码位表规范化金标字与产物字再比；旧基线（含 [基线-2026-11-28.md](基线-2026-11-28.md)）不可直比。
- **放行标准与证据口径**（12-16 Sheldon 定：翻转格全点、合并证据 ≤0.2%、按通道 ≥30 格零错）：[放行标准.md](放行标准.md)。
- **声明式策略引擎（`v0.12.56` 起缺省 `engine` 模式；2026-12-31 PR #3086 升级为 5 层正交架构）**：`admit_policy.DEFAULT_MODE = "engine"`（支持 `GUJI_ADMIT_POLICY_MODE=compat|engine_tight` 秒级回退），含 `L0`–`L4` 分层裁决、默认开启的 **L2 清晰视觉身份**（`clear_vis_var` / `clear_vis_gap`；`clear_vis_diff` 保持 `PROBE_ONLY` 扩样，7 书 22 册 67 万金标格实测零语义错）、`decision_trace` / `policy_audit` 查准遥测、`#3046` 过期 `trail` 风险清理与 `ref_lib_diff`、`#3061` 混合通道 `+` 支持与强 `ref_lib` `coord_conflict` 豁免，详见 [策略引擎.md](策略引擎.md)。
- **仍未做**：收尾置信度（`子步.md` P4）；通道总表；按通道的放行抽查金标；轨 C `clear_vis_diff` 扩样至 `≥30` 格零错后再议转正；可训练评分器 `v3-char` 硬闸试点条件见 [策略引擎.md](策略引擎.md)。
