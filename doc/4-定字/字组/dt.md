# dt 大太（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 大太；类型 **不同义**（`near`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_shape flow_shape flow_solver.ids pair_clf group_disc**；文意 开、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ctx→ids`（combine=agree）。
> 处理方式备注：大太：全唐文 pair_shape/2（cv #2015）；5a.2 字组看图判法 flow_shape（结构拆分 A4）
<!-- /登记表块 -->

## 字形差别
大 太 差一点。

## 怎么判
方法数组：`[ctx_rule → llm]`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核降审
- 配置：`config/groups/dt/` 下 prompt.md rules.yaml

只按文意。太只收官名帝号类；大史／太史等两可词弃权。

## 试过的和负结果
整字 HOG：差一小点，留出覆盖太低，不上。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 47、文意 2、切线 0、部件 0，其中中心库 47；多来源 21 条，其中来源之间结论不同（被更正过）0 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 3054 格，放行率 99.8%，送审 7；进组流程 3021 格，组判率 38.9%；有人裁的已放行格 16，与人裁不一致 5。
- 10-24 v0 状态表里 5 格「不一致」（人裁 㫖、抵 对放行 大），是格号对不上（人裁格号在重切后漂了），要查锚点。
