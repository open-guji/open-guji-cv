# zhi 旨㫖（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 㫖旨；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids→top1`（combine=first）。
<!-- /登记表块 -->

## 字形差别
旨 ⿱匕日、㫖 ⿱上日：上部 匕／上（多一横）。殿本多作 㫖。

## 怎么判
方法数组：`freq → hog → custom:top1`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/zhi/` 下 ids_bank.json
- 模板库：㫖283／旨70（char-groups/variant/zhi/labels.jsonl）

字频→整字 HOG（32×32，λ=0.3）→库形最近。

## 试过的和负结果
模板取 R2 产物对位文字，18 个标旨的被 sheldon 更正为 㫖；更正前按册留出 22 错，更正后 353 对／0 错。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 372、文意 0、切线 0、部件 0，其中中心库 22；多来源 8 条，其中来源之间结论不同（被更正过）1 条。
- `variant/zhi`（labels 353 格，㫖 283／旨 70）。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 652 格，放行率 98.2%，送审 12；进组流程 72 格，组判率 100.0%；有人裁的已放行格 317，与人裁不一致 13。
- 10-24 v0 状态表：vol04–06 有 13 格人裁 㫖、旧产物放行 旨（context、match_solo），要看新产物是否已修。
- 2026-10-24 查出 24 格刻 㫖 放成 旨（match_solo 17、context 4、match_ref 3），看图确认。起因：别的通道放行的格不进组复核。修法：复核只跑 IDS（`SHAPE_REVIEW`），判出另一形就降审；回放 vol04–20 降审 24 格。
