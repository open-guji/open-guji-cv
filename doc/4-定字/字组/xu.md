# xu 叙敘（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 叙敘；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
叙 敘：右部 又／攵。

## 怎么判
方法数组：`freq → ids`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/xu/` 下 ids_bank.json
- 模板库：叙11／敘19（char-groups/variant/xu/labels.jsonl）

字频→通用 IDS（`ids_generic`：由 IDS 导出切法，先验折线切左右、取右部，最近邻）。

## 试过的和负结果
旧窗口法取上 40% 是错的（sheldon 10-21 指出）。U-Net 切左右：墨迹归段 0.992（自动缝 0.965），0 错覆盖 87%；10-22 改通用判法，按册 5 折不设门槛 0 错。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 31、文意 0、切线 30、部件 0，其中中心库 27；多来源 26 条，其中来源之间结论不同（被更正过）0 条。
- `variant/xu/labels.jsonl` 30 格人标切线（叙 11／敘 19）。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 92 格，放行率 97.8%，送审 2；进组流程 4 格，组判率 75.0%；有人裁的已放行格 1，与人裁不一致 0。
- 维持。
