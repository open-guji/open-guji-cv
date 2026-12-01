# sz 宋朱未（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 宋未朱；类型 **不同义**（`near`）；归 `GROUPS`；共用成员 wm。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
宋 朱 未：上部宀／撇横／横。

## 怎么判
方法数组：`hog`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：陪衬 末
- 配置：`config/groups/sz/` 下 ids_bank.json
- 模板库：宋100／未100／末100／朱100（殿本 vol04–10 seed_admit 放行格（channel=match_ref、无疑问））
- 与 wm 共用成员

一对多整字 HOG；末 当陪衬。与 wm 共用「未」。只补放。

## 试过的和负结果
先试文意路：已放行格里文意与放行字不一致 21 格，看图全是文意判错（两字常都说得通），弃用。整字：320 对／0 错／80 弃（门槛 1.0）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 49、文意 10、切线 0、部件 0，其中中心库 48；多来源 32 条，其中来源之间结论不同（被更正过）2 条。
- 模板＝放行格，非人裁；sheldon 10-22 复审 49 格在 `review/long-tail-1021`。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 3740 格，放行率 99.8%，送审 6；进组流程 27 格，组判率 51.9%；有人裁的已放行格 26，与人裁不一致 1。
- 维持。
