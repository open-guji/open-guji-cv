# xb 心必（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 心必；类型 **不同义**（`near`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
心 必：必 多一撇贯穿。

## 怎么判
方法数组：`hog`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/xb/` 下 ids_bank.json
- 模板库：心172／必217（殿本 vol04–10 seed_admit 放行格（channel=match_ref、无疑问））

整字 HOG。只补放。

## 试过的和负结果
文意路弃用；整字门槛 0.2 时 388 对／0 错／1 弃（取 0.4）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 7、文意 0、切线 0、部件 0，其中中心库 7；多来源 2 条，其中来源之间结论不同（被更正过）0 条。
- 模板＝放行格，非人裁。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 987 格，放行率 99.6%，送审 4；进组流程 1 格，组判率 100.0%；有人裁的已放行格 0，与人裁不一致 0。
- 维持。
