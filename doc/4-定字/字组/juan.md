# juan 卷巻（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 卷巻；类型 **同义**（`variant`）；归 `CODEPOINT_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`codepoint`（combine=first）。
<!-- /登记表块 -->

## 字形差别
卷 巻：上部。

## 怎么判
方法数组：`codepoint`（注册在 `groups/registry.py` 的 `CODEPOINT_GROUPS`）。


码位归一（巻→卷）。

## 试过的和负结果
10-19 巻形确认页只存了「完成」，逐格点选没存下来。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 47、文意 0、切线 0、部件 0，其中中心库 39；多来源 4 条，其中来源之间结论不同（被更正过）1 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 3768 格，放行率 99.3%，送审 25；进组流程 0 格，组判率 —；有人裁的已放行格 0，与人裁不一致 0。
- v0 送审 25 格，看原因。
