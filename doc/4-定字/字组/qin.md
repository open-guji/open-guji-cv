# qin 禽會俞命舍（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 俞命會禽舍；类型 **不同义**（`near`）；归 `SHAPE_GROUPS`；共用成员 zh。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
禽 會 俞 命 舍：都是 人 字头，下部不同；库形常把 禽 当 會。

## 怎么判
方法数组：`hog`（注册在 `groups/registry.py` 的 `SHAPE_GROUPS`）。
- 复核与门：陪衬 合含愈
- 配置：`config/groups/qin/` 下 ids_bank.json
- 模板库：俞13／合60／命60／愈28／曾37／會60／禽11／舍25（殿本 vol04–10 seed_admit 放行字（禽：witness3 放行＋看图预填，待确认），每类 ≤60）
- 与 zh 共用成员

一对多整字 HOG（48×48）；曾 合 愈 进库但不是组员，判成它们＝弃权。會 与 zh 共用，入口按分差内候选选组。只补放。

## 试过的和负结果
按册留出：成员格 150 对／19 弃／0 错（0 错门槛 0.18，取 0.5）。含 与 舍 在放行里混用，不进库。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 80、文意 0、切线 0、部件 0，其中中心库 27；多来源 15 条，其中来源之间结论不同（被更正过）1 条。
- 模板＝殿本 vol04–10 放行格＋禽 11（sheldon 10-22 确认，`variant/glyph_expand_1022`）。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 713 格，放行率 98.5%，送审 11；进组流程 0 格，组判率 —；有人裁的已放行格 59，与人裁不一致 0。
- 维持。
