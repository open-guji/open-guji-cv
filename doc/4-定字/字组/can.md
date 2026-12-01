# can 參㕘叅（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 㕘參叅；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
三字上半同为 厽人，最下一小块 彡／小／㣺。

## 怎么判
方法数组：`freq → ids`（2026-10-26 起；注册在 `groups/registry.py` 的 `GROUPS`，复核可改码位 `review_fix`）。
- 配置：`config/groups/can/` 下 ids_bank.json（两刀部件）、whole_bank.json（整字 HOG）、ids_override.tsv
- 模板：dataset `variant/can/labels.jsonl` ＋ `claude_labels_1026.jsonl`（630 格），參 封顶 80 例；建库 `research/m7/glyph_expand/build_can_dual.py <原图根> <数据目录> <产物根> <标注表> <char_patch 目录> --cap=80 --size=32 --write`。

刻形区别（逐格看出来的）：最下块 彡＝參；钩右边（捺之下）只有一笔＝㕘；一点一撇两笔＝叅。
- 字频：只有殿本前几册有表，vol21+ 一律 `abstain:no_table`，不是坏了；早先 vol21+ 大量 disagree 是旧 IDS 库只有 2 个 叅 模板、把 叅 判成 㕘。
- IDS：两刀（第一刀 prior 0.52 切出 厽，第二刀 `sub_prior` 0.45 去掉 人）取最下块，与 小／彡／𠇍 部件模板比最近邻，margin ≥0.04。
- 双判（`IdsSpec.dual`）：再用整字 HOG（`whole_bank.json`）判一次，margin ≥0.55 且两者给同一字才给，否则弃权（`dual_low_margin`／`dual_disagree`）。
- 去掉 top1 兜底：字形库首位偏 㕘（㕘 位错得多；叅 首位 98% 对），不能兜底。

## 试过的和负结果
74 格留一：一刀 67 对／7 弃／0 错；两刀（只比最下块）71 对但 2 错（叅→㕘），叅样本太少不用。U-Net 对照（88 格按册 5 折）与自动缝只差 2 格，保持自动缝。自动缝与人标线墨迹吻合 97.7%。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 98、文意 0、切线 88、部件 0，其中中心库 21；多来源 11 条，其中来源之间结论不同（被更正过）1 条。
- `variant/can/labels.jsonl` 91 格（參 35／㕘 37／叅 2，带人确认切线）。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 366 格，放行率 94.8%，送审 19；进组流程 86 格，组判率 94.2%；有人裁的已放行格 70，与人裁不一致 3。
- ~~叅 攒够 8 例再评两刀~~（10-26 已做，见下）。
- 2026-10-26 A24 全册任务 06（压低參㕘叅送审）：补标 630 格后两刀＋整字双判，按册留出 702 格 IDS≥0.03 且整字≥0.4 起 0 错，取 0.04／0.55 给 503（叅273／㕘155／參75）。97 册（不含 vol06）离线回放：补放 163、复核改码位 18（多为 㕘→叅，另有 參）、降审 0；任务表 202 格送审→27（10 格双判不一致仍送审，17 格走异体替换通道不进组）。变了的格对照标签 0 错，原标「看不清」的 15 格与未标 3 格逐格看图，都与判法一致（vol75:59:3:10、3:16 墨糊，倾向 叅）。
- 2026-10-25 A24 残留送审清理（铺开 #9）：组按刻形给了 㕘、整理本作 叅 的格被影子闸按整理本降审（vol06–20 共 15 格，图上底部是 小，组是对的）→ `seed_admit` 影子闸对同义组已定码位豁免。
- 2026-10-28（第 1 轮）：同 mn，暂归一兜底生效后送审下降（可拆首选 叅）；明细见 `/mnt/project-files/a24/轮次/第1轮/`。
- 2026-11-01（第 2 轮 G 类，A24）：暂归一兜底不再一律放 參。`Provisional.slot_to/fams`：兜底时按 IDS 最近的取块分族（彡＝參，小／𠇍＝叅），整理本字（缺位用坐标对位）必须同族才放，缺位时取块分差 ≥0.07；族不一致（整理本說參、取块說小）不兜底、留人审。93 册回放（`--redo can`）：兜底 20 格里 19 格 參→叅（逐格看图都是 叅，下部是小不是彡），1 格（vol24:68:9:8，图是 參、取块误判）由 參 转人审。整理本是 叅 时取块从不判彡（406 格 0 例）。

## 第 3 轮（2026-11-03）：兜底归成整理本
sheldon 11-03 定：这组拆不开的格，兜底放成整理本字。`Provisional.follow_ref`：库首位与整理本（缺位用坐标对位字）同属这一族、cov 够，就放成整理本字，不看分差内别的候选；`can` 须同族（參／叅㕘）。原有的 IDS 分族兜底先试，不成再走这条。r2 包回放：can 补放 19（叅），ba 补放 7（跋，含 2 格看图像 䟦，按 sheldon 归整理本），dian 补放 10（𭶑 8、點 1、𭶑 1）。证据 decision=provisional，可筛出再拆。

## 2026-11-04 第 4 轮：影子闸不再降 follow_ref 组（A24）
r3 待审 can 15＋ba 7 格里 20 格是同一个套路：库首位（㕘／䟦）经 ref_lib 放行，字组复核只回 keep，影子闸（`shadow_gate_v1`）挑的正是整理本字（叅／跋）→ 降审。sheldon 11-03 定「拆不开兜底放成整理本字」，而 follow_ref 只在补放（lift）里生效，复核格没走到。
改在影子闸里：挑的字＝现役对位整理本字、放行字在同一族（can 參／叅㕘 分族）、组在 `Provisional.follow_ref`（can ba dian）→ 改成整理本字，证据 `group.decision=provisional`、`follow_ref_veto`，不降审（`seed_admit._follow_ref_veto`）。
回放 22 格：20 格改放（can 叅 13、ba 跋 7），余 2 格不变；产物里可按 `evidence.follow_ref_veto` 筛出再拆。
