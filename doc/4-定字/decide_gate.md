# 4 定字出口 gate `decide_gate`（只检测，不判断）

2026-11-28 Sheldon 定：**gate 是用来检测的，不是用来判断的**。判断（定字、放行或送审、送审原因）都在收尾步（今天的 `seed_admit`，以后的 `char_decide`）；gate 读第四步全部产物，出一份检测清单。

- 挂在 `seed_admit` 出口（`attach_gate`），永远最后跑，照 `cut_gate` 的样子；不出现在 pipeline yaml 的 `steps:` 里。
- 输入：`seed_admit`（必需）；可选 `align_ref`、`glyph_match`、`context_decision`、`char_index`（缺了对应检测项不做，页级 `metrics.missing` 记下）。
- 输出：产物 `decide_gate`（一页一份，schema `PageDecideGate`）：`passed`（无 fail）、`checks[{name, level: fail|flag, unit: page|col|cell, key, reason, metrics}]`、`metrics{n_cells, n_admit, admit_rate, missing}`。
- 纪律：①不改任何格（字、放行、通道都不动）；②没有任何 Step 读它，也没有 Step 把它列进 `consumes`／`code_deps`，所以别的步骤的指纹不变（`tests/decide/test_decide_gate.py` 守着）；③检测出的问题由人和下游决定怎么办，某类检测稳定后要拦，改收尾步的规则，不在这里拦。
- 谁读：guji-manager 体检（`fail` 汇总）、decide-bench 报告（`ai-team domain/CV/A24/decide-bench/gate_bench.py`）、各书 Project。

## 检测项（首批）

| 级别 | 单位 | 名字 | 看什么 |
|---|---|---|---|
| fail | 列 | `step_error` | 第四步某列报错（整列没出结果） |
| fail | 列 | `ref_shift` | 连续 ≥3 个放行字恰好等于参校本错开一位（±1）的字、而不是本位的字 |
| fail | 格 | `char_not_in_evidence` | 放行字不在候选、参校本字、上下文、证据（字组、刻形、通道留痕）、人裁任何一处出现过 |
| fail | 格 | `admit_blank_cell` | 放行格在切分里是空白（`char_index` 的 `cell_type=empty`／`step3_kind=blank`）；4c `cell_state` 独立后换成它的状态 |
| flag | 页 | `no_align_ref` | 参校本对位产物缺席 |
| flag | 页 | `unanchored_ref_admit` | 参校本没锚上、也没坐标对位，却有 ≥3 格靠参校本／上下文通道放行 |
| flag | 页 | `upstream_error` | 识字或上下文有列报错 |
| flag | 列 | `col_coord_fallback` | 整列坐标对位退回（附原因） |
| flag | 列 | `col_alt_cut` | 这列准入后改用备选切法 |
| flag | 格 | `rare_codepoint` | 放行字≠参校本字，放行字是罕用码位（`form_freq.tsv` 字频 <5），参校本字是它的常用异体形（≥20；边表 variant 或 variants 图） |**；2026-12-24 起含义相同的异体对（pairkind V／语义表同字／注册表 variant 组）不标**：字频表只来自殿本一书，跨书用来说「罕用」没有依据（刊 0／刋 2089、即 0／卽 3435 等 9 组一形为 0，史記用即既青清会被误标），含义相同的异体只能按字形判（GUJI-869）。
| fail | 格 | `human_conflict` | 有带 u 锚的人裁没绑到这格，绑丢的人裁字与放行字不同（有人裁的格终字≠人裁字；2026-11-29 起 fail，原 flag） |
| flag | 格 | `human_conflict_unanchored` | 同上但人裁无 u 锚（`unanchored`，多为错位的旧人裁，不绑是对的）；单列计数，不进护栏 |
| flag | 格 | `human_unbound` | 有一条人裁没绑到这一格（字相同或没带字） |
| flag | 格 | `review_without_reason` | 非人裁送审格既没有 `doubts` 也没有 `pending_reason`（缺原因码；12-17 复盘） |
| fail | 格 | `provenance_inconsistent` | 通道与来源标记自相矛盾：`channel=human` 而 `provenance≠human`、`channel=seed` 而 `provenance≠seed`、冷启动种子带人裁标记（种子不是人裁，GM3 12-14 口径 A） |
| flag | 格 | `simplified_strong_admit` | 非人裁放行字在强简体字清单（`config/dicts/simplified_strong.txt`）；书层码位表折叠的册有合法命中，故只 flag |
| flag | 格 | `slot_key_unparseable` | 格号末段不能按 `utils/cellkey.split_slot` 解析（嵌套小注 `5ba`／`5bb` 之外出现新写法，先在这里露头） |

人裁格（通道 `human`）不做 `ref_shift`、`char_not_in_evidence`、`admit_blank_cell`、`rare_codepoint`。阈值（连续 3 格、字频 5／20）是模块常量，不是参数（2026-12-23 删开关，原值固定，见 `core/retired_params.py`）。

## 量法

`decide-bench/gate_bench.py`：对放错字的检出率（被 fail 或 fail／flag 标出的比例）、对放对格的误报率；按书、按检测项。结果与口径见 ai-team `domain/CV/A24/decide-bench/gate-bench-2026-11-28.md`。

## `carve_pair_admit`（刻形对）为什么缺省关、不放宽（2026-11-29，CV0 定）
`DecideGateParams.carve_pairs` 缺省空。只查「放行字与证据里另一字同属一对」，抓不到证据里没有那字的格（史記 34 u17914：证据只有「解」、格上是「觧」）。
放宽成「放行字是刻形对成员且 verdict≠同」会在史記 03／24／34 命中约 1066 格送审；SJ 从中抽 50 格看图，错 0、存疑 1（24 u34721「凡」，已进待审单），错率 0–2%，低于 5% 的线，故**不放宽**，单格由人审补。
`human_conflict`（有带 u 锚的人裁的格终字≠人裁字）自 cv#2149 起是 fail，decide-gate bench 护栏 `human_conflict_cells` 要 0；无锚旧人裁（`unanchored`）只记 flag `human_conflict_unanchored`，bench 指标 `human_conflict_unanchored_cells` 单列（史記 03 册 212 格，210 个未绑字＝下一格终字，11-29 CV0 定）。
