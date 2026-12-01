# qik 啓啟（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 啓啟；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
啓 啟：结构不同（户攵在上口在下／启在左攵在右）。

## 怎么判
方法数组：`freq → hog`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/qik/` 下 ids_bank.json
- 模板库：啓24／啟74（char-groups/variant/qik/labels.jsonl）

字频→整字像素。

## 试过的和负结果
24 格全对；10-22 加 R2 产物对位文字 74 格（标 auto），98 格按册留出 97 对／1 弃／0 错。投影特征无稳定规律。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 98、文意 0、切线 0、部件 0，其中中心库 23；多来源 23 条，其中来源之间结论不同（被更正过）0 条。
- 人裁 啓 只有 8 例、两册；其余是对位文字不是人裁。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 206 格，放行率 100.0%，送审 0；进组流程 0 格，组判率 —；有人裁的已放行格 72，与人裁不一致 0。
- 补采 啓。
