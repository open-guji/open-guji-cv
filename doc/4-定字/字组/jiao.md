# jiao 教敎（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 敎教；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
教 敎：左部 孝 的写法（耂／爻），差在左上角。

## 怎么判
方法数组：`freq → ids`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/jiao/` 下 ids_bank.json
- 模板库：敎25／教68（char-groups/variant/jiao/labels.jsonl）

字频→通用 IDS（切左右、判别叶子在左部）。

## 试过的和负结果
整字、U-Net 切部件、自动缝三法 0 错覆盖都 ≤8%；左上角取框 HOG（sheldon 调框）87 对／6 弃／0 错；10-22 改通用判法 92 对／1 弃／0 错（门槛 0.03）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 39、文意 0、切线 37、部件 0，其中中心库 30；多来源 28 条，其中来源之间结论不同（被更正过）0 条。
- `variant/jiao/labels.jsonl` 93 格（教 68／敎 25，含 vol01 四格 教→敎 更正）。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 178 格，放行率 98.3%，送审 3；进组流程 0 格，组判率 —；有人裁的已放行格 2，与人裁不一致 0。
- 维持。
