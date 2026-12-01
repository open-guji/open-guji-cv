# wm 未末（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 未末；类型 **不同义**（`near`）；归 `GROUPS`；共用成员 sz。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.bars pair_clf group_disc**；文意 开、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ctx→bars`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
未 末 都是两横，未 上短下长、末 上长下短。

## 怎么判
方法数组：`[ctx_rule → llm] ＋ custom:bars`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/wm/` 下 prompt.md rules.yaml
- 与 sz 共用成员

文意为主；文意弃权时量横（`groups/bars.py`：取最长两横的长度比）。与 sz 共用「未」。

## 试过的和负结果
量横：强真值 24/26，下横常被撇捺穿过，精度不如土士。整字 HOG 留出覆盖太低，不上。vol01–04 A/B：量横净增放行、0 错放。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 44、文意 25、切线 0、部件 0，其中中心库 44；多来源 36 条，其中来源之间结论不同（被更正过）0 条。
- 复审 49 格（三组共页）；量横评测 213 格在 cv `research/m7/bars/`。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 2030 格，放行率 99.8%，送审 4；进组流程 14 格，组判率 42.9%；有人裁的已放行格 49，与人裁不一致 0。
- 维持。
