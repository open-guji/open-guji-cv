# lv 呂吕（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 吕呂；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
呂 吕：中间连笔。

## 怎么判
方法数组：`freq → hog`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/lv/` 下 ids_bank.json
- 模板库：吕48／呂22（）

字频→整字像素岭回归。

## 试过的和负结果
自动缝 by_form 15/0；kNN 85.7%；整字像素岭回归 97%，|d|≥0.3 → 68 对／2 弃／0 错。vol07:4:4:21、vol02:125:8:4 原人裁错，sheldon 看图更正。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 75、文意 0、切线 0、部件 0，其中中心库 73；多来源 70 条，其中来源之间结论不同（被更正过）2 条。
- 中心库人裁 70 格（吕 48／呂 22）；建库 `research/m7/lane1/build_whole_bank.py`。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 403 格，放行率 99.3%，送审 3；进组流程 2 格，组判率 50.0%；有人裁的已放行格 0，与人裁不一致 0。
- 维持。
