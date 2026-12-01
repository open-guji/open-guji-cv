# chen 讖識䜟（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 䜟識讖；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids→top1`（combine=first）。
<!-- /登记表块 -->

## 字形差别
讖 識 䜟：右部不同（識 与另两字不同义，䜟 是 讖 的异体）。

## 怎么判
方法数组：`freq → ids → custom:top1`（注册在 `groups/registry.py` 的 `GROUPS`）。


字频→IDS→库形最近。

## 试过的和负结果
无专项训练。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 23、文意 0、切线 0、部件 0，其中中心库 19；多来源 14 条，其中来源之间结论不同（被更正过）0 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-25（GUJI-719，A24）：讖䜟 看图殿本只见一种刻法，人裁 䜟 14、讖 4（讖 4 格都在 vol04 p121–122 一段，疑跟整理本录）；sheldon 10-24 719 裁 vol01:77:4:14 为 䜟。
  要分开得 sheldon 大量标注，定为**暂归一（可分待拆）**到最常见的 䜟：工作区 `config/codepoints.yaml` 加 `讖: 䜟`（等成批上线「推」）。識 是另一个字，不动。
  拆分条件：看图能指认出 讖 刻形、且攒够 20 例。
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 134 格，放行率 99.3%，送审 1；进组流程 9 格，组判率 77.8%；有人裁的已放行格 1，与人裁不一致 1。
- 维持。
