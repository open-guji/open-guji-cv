# ly 論諭（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 論諭；类型 **不同义**（`near`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 开、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ctx→ids`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
論 諭 只差右下部件（侖 同、言旁同，差在 口／冂 内），字形细。

## 怎么判
方法数组：`[ctx_rule → llm] ＋ composite(crop(0.25, 0.75, 0.5, 1.0) → hog)`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核降审
- 配置：`config/groups/ly/` 下 ids_bank.json prompt.md rules.yaml
- 模板库：論161／諭19（dataset char-groups labels/unified.jsonl 人裁（kind=shape）＋殿本 vol04–10 已放行格（放行字当标签，每册每字 ≤20））

文意为主（論＝議論；諭＝詔諭、上諭）；整字 HOG（取下半中间框）当第二路。复核只降审不改字。

## 试过的和负结果
整字 HOG：人裁 21/40、放行同 518 异 0（门槛 0.66）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 46、文意 0、切线 0、部件 0，其中中心库 46；多来源 38 条，其中来源之间结论不同（被更正过）1 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 1732 格，放行率 99.3%，送审 12；进组流程 1715 格，组判率 69.7%；有人裁的已放行格 26，与人裁不一致 0。
- 2026-10-25 A24 残留送审清理（铺开 #9）：ly-論語 去 公、ly-諭旨 右边只留 旨葬示、ly-曉諭 去 面 加例外（論祭儀、論告廟、論令尹 原被误判 諭）。整字 HOG 14:133:2:10（諭 判 論 0.80）、19:59:8:1 两格判错，留着降审。回放送审 19→16，0 错。
