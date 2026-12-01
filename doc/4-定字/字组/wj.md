# wj 問間（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 問間；类型 **不同义**（`near`）；归 `GROUPS`；共用成员 men。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 开、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ctx→ids`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
問 間 门里 口／日。

## 怎么判
方法数组：`[ctx_rule → llm] ＋ composite(crop(0.25, 1.0, 0.25, 1.0) → hog)`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核降审
- 配置：`config/groups/wj/` 下 ids_bank.json prompt.md rules.yaml
- 模板库：問78／間141（dataset char-groups labels/unified.jsonl 人裁（kind=shape）＋殿本 vol04–10 已放行格（放行字当标签，每册每字 ≤20））

文意为主；整字 HOG（右下框）当第二路。間＝其間、間有、年間；問＝詢問、學問。

## 试过的和负结果
L1 规则「其間」在 vol11–20 有 17 次和整理本冲突，cv#489 收紧。整字 HOG：人裁 29/37、放行同 225 异 0。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 48、文意 0、切线 0、部件 0，其中中心库 48；多来源 37 条，其中来源之间结论不同（被更正过）0 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 896 格，放行率 95.9%，送审 37；进组流程 771 格，组判率 67.4%；有人裁的已放行格 30，与人裁不一致 0。
- 2026-10-25 A24 残留送审清理（铺开 #9）：wj-問答 去 請、加前后例外；wj-其間 左邻去 人山；否决左字类收紧。v0.5.12 上「字形第二路误降 問」没复现（字形路只降 1 格 12:120:6:8，图是 間，降得对）；問 相关送审是 2 条规则错（133:7:7、215:6:5，已修）加整理本错。约 16 格送审属 門族 men（cv#518）。回放送审 14→12，0 错。
