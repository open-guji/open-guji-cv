# zh 曾會㑹（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 㑹曾會；类型 **不同义**（`near`）；归 `GROUPS`；共用成员 qin。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 开、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ctx→ids`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
曾 會 上部 八／人 加横；㑹 是 會 的异体（中部写法不同）。

## 怎么判
方法数组：`[ctx_rule → llm] ＋ composite(crop(0.25, 1.0, 0.0, 0.5) → hog)`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核降审；两段判 曾｜會㑹
- 配置：`config/groups/zh/` 下 ids_bank.json prompt.md rules.yaml
- 模板库：曾41／會140（dataset char-groups labels/unified.jsonl 人裁（kind=shape）＋殿本 vol04–10 已放行格（放行字当标签，每册每字 ≤20））
- 与 qin 共用成员

两段判：先按文意定 曾／會 族，會族里 會／㑹 再按刻形（字频→IDS→库形最近）。整字 HOG（左上框）只判族。會 与 qin 共用。

## 试过的和负结果
整字 HOG：人裁 104/104、放行同 77 异 0。sheldon 在 曾會㑹 里点「其他」的 14 格多半是 禽，另建 qin 组。L1 规则册外回测 4 条中 3 条有冲突（10-24）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 116、文意 0、切线 0、部件 0，其中中心库 38；多来源 28 条，其中来源之间结论不同（被更正过）1 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 504 格，放行率 96.8%，送审 16；进组流程 491 格，组判率 80.0%；有人裁的已放行格 94，与人裁不一致 1。
- 维持；看两段判在 vol11–20 的效果。
