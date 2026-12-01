# mz 目自（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 目自；类型 **不同义**（`near`）；归 `GROUPS`；共用成员 rm。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
目 自 上部一撇。

## 怎么判
方法数组：`[ctx_rule → llm]`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核降审
- 配置：`config/groups/mz/` 下 prompt.md rules.yaml
- 与 rm 共用成员

只按文意。目＝總目、書目、存目；自＝自序、所自。

## 试过的和负结果
L1 规则册外回测 10 条里 6 条有冲突（10-24），有冲突的已在 cv#489 下线；整字 HOG 覆盖太低，不上。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 49、文意 1、切线 0、部件 0，其中中心库 49；多来源 32 条，其中来源之间结论不同（被更正过）0 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 2279 格，放行率 98.3%，送审 39；进组流程 1690 格，组判率 42.7%；有人裁的已放行格 24，与人裁不一致 1。
- 组判率低（v0：1,690 进组 721 给字），等文意表。
