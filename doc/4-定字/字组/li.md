# li 隸𨽾（同义，按刻形拆判）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 隸𨽾；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids family_clf pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
> 处理方式备注：隸𨽾：殿本 IDS 模板判法；全唐文字族 K 类分类器 family_clf 同挂（2026-12-06，隷隸𨽾𨽻𨽹 扩充）
<!-- /登记表块 -->

## 字形差别
殿本两种刻法：
- **隸**：左上 木（柰＝木示），木的撇捺张开；
- **士示**：左上 士（短竖出头、两横）。整理本写 隷（⿰士示隶）或 𨽻，字形库标 𨽾（⿰上示隶），刻法是同一种。码位录哪个由书级 `codepoints` 定（A24 2026-10-26 建议 𨽾 𨽻→隷，待 sheldon 定）。

对照图：项目文件 `a24/全册/任务/07-对照-隸隷𨽾𨽻.png`。

## 怎么判
2026-10-26 起（A24 全册任务 07）从第一批「字频→IDS→库形最近」改为 SHAPE 组：整字 HOG＋岭回归（`ids_online.SPECS["li"]`，48×48，去碎墨），补放与复核改码位（`registry.py` SHAPE_GROUPS）。
- 门槛 0.5。
- `ref_canon`：整理本字、已放行字按书级码位归一后与组员同字就算组里的字（整理本 隷 𨽻 进组；已放行 隷 也复核）；复核时判出 𨽾、放行 隷 算一致。
- `lift_ref_agree`：补放须与整理本同字（归一后）；`review_ref_agree`：已放行字与整理本不是同一刻法、判法又没给出整理本的字 → 降审（`group_flow_ref_dissent`）。整理本 隸／隷 跟刻法走得很准，放行字常被别的通道放错码位。
- 陪衬 `tolerate`：隷𨽻棣練竦款羔。
- 模板库 `config/groups/li/ids_bank.json`：63 册 main 包已放行格（`ALIAS` 把 隷 𨽻 并成 𨽾），每字 ≤110，共 220 格。剔出：整理本 隸、放行成 𨽾（或反过来）的 45 格（码位放错），首轮留出错例看图是 柰 旁放成 𨽾 的 5 格。

## 评测
建库：`research/m7/glyph_expand/build_shape_pair.py li <原图> <工作区> <产物> --write --dataset=…`。
按册留出（220 格，50 册）：不设门槛也 0 错；0.5 给 192。未封顶 360 格时错例最大 0.19（夹注小字），门槛 0.5 有余量。

离线回放 63 册（vol02–99 里任务 07 涉及的册，`replay_groups.py --groups li,mn --redo li,mn --raw <原图> --codepoints 䝉=𫎇,𨽾=隷,𨽻=隷`，2026-10-26）：
- 补放 60（隸 19、士示 41），任务 07 的 li 送审 92 格里放行 64；
- 复核改码位 15（整理本 隸、刻 柰、被放成 𨽾 → 隸）；降审 18（同类错放、夹注小字 HOG 判不稳，按整理本拦下）；照旧 508；
- 新放行与改字逐格看过图：都对。vol55:28:9:21 字块切得扁，像 士示，判 𨽾 0.83，放行。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`）：刻形 28（𨽾 22、隸 6），vol01–10 中心库人裁；这次没用（vol01 无 main 包）。
- 训练集：dataset `char-groups/variant/li/`。

## 现状与待办
- 上线：各册 `group_flow` 本来就有 li（缺省全开）；模板库随发版；**码位待 sheldon 定**后推中心库 `codepoints.yaml`。
- 仍送审：判法弃权（夹注小字多）与降审的错放，约 40 格。
- 2026-10-28（第 1 轮）：同 mn，暂归一兜底生效后送审下降；明细见 `/mnt/project-files/a24/轮次/第1轮/`。

## 2026-12-06 扩充 𨽻𨽹（全唐文，Sheldon 12-05 全书聚类页）
- 全唐文刻形（Sheldon 11-05）：左上 士=隷、上=𨽾、木=隸；𨽻、𨽹 是另外的字，进同组，**样本仅 4＋1，只作弃权／组外护栏，不放字**。
- 登记表：`config/near_groups/shape_pairs.json` 补 隷𨽻 隷𨽹 隸𨽹 𨽹𨽻 𨽹𨽾（src=shape），`type_override.json` 记 near，`handling.json` 给 `li` 和 隷隸𨽾𨽻𨽹 各对挂 `family_clf, pair_clf, group_disc`（`li` 另保留 flow_shape、flow_solver.ids），action 仍 evidence；v2.json 重生。现役护栏、5a.1 分流、第四步 group_flow 不读 src=shape，行为不变。
- 全唐文字族模型走 3b `family_clf`（K 类＋他，`shape_family/1`），书配置写 `family_clf: {path, group: li, sim}`；材料与数在 ai-team domain/CV/CV3/li-隷隸𨽾𨽻𨽹-2026-12-06/。
- `python -m open_guji_cv.groups.ids_retrain li --gold gold.json [--gold-alias 隷=𨽾]`：人裁金标直接注入重训（`gather_gold`），不要求已进放行产物。

