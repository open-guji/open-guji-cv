# kan 刊刋（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 刊刋；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`freq`（combine=first）。
<!-- /登记表块 -->

## 字形差别
刊 刋：右部 刂 前一笔。

## 怎么判
方法数组：`freq`（注册在 `groups/registry.py` 的 `GROUPS`）。


只看字频；码位归一 刊→刋（sheldon 10-24 定统一）。

## 试过的和负结果
整字 HOG 分不开（人裁与放行标签打架）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 54、文意 0、切线 0、部件 0，其中中心库 46；多来源 42 条，其中来源之间结论不同（被更正过）0 条。
- 人裁刻形 54 条（刋 46／刊 0）。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 312 格，放行率 97.8%，送审 7；进组流程 3 格，组判率 100.0%；有人裁的已放行格 0，与人裁不一致 0。
- registry 里仍是字频组，码位已覆盖。
