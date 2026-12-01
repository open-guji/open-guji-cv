# ts 土士（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 土士；类型 **不同义**（`near`）；归 `GROUPS`；共用成员 ss。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids flow_solver.bars pair_clf group_disc**；文意 开、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ctx→bars→ids`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
土 上短下长、士 上长下短。

## 怎么判
方法数组：`[ctx_rule → llm] ＋ custom:bars ＋ composite(crop(0.0, 0.5, 0.0, 1.0) → hog)`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 配置：`config/groups/ts/` 下 ids_bank.json prompt.md rules.yaml
- 模板库：土12／士151（dataset char-groups labels/unified.jsonl 人裁（kind=shape）＋殿本 vol04–10 已放行格（放行字当标签，每册每字 ≤20））

文意为主；文意弃权时量横与左半整字 HOG，给字须一致。

## 试过的和负结果
量横：强真值 18/18、AUC 1.0，与文意几乎一致。量错的都是横画缺损或断裂（vol07:115:9:21 上横缺损）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 36、文意 17、切线 0、部件 0，其中中心库 36；多来源 25 条，其中来源之间结论不同（被更正过）0 条。
- 复审 49 格（三组共页）；整字 HOG 人裁 17/29、放行同 409 异 0。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 998 格，放行率 99.0%，送审 10；进组流程 16 格，组判率 62.5%；有人裁的已放行格 37，与人裁不一致 2。
- 维持。

## 第 3 轮（2026-11-03）：清晰量横先于整理本
sheldon 11-03 定：量横清晰时先于整理本；横线断续不确定的按文意。实现 `flow.CLEAR_OVER["ts"]=("bars", 0.12)`：量横比 |比值−1| ≥ 0.12（≥1.12 土、≤0.88 士）时直接给字，先于 ids（整字 HOG，留出只 17/29，弱）与整理本；文意给了另一个字则照旧送审。
已放行格里 士 放在比值 ≥1.05 的 5 格看图都是 土（vol47:72:4:16 比值 1.22 等），复核会降审；放行 土 的格比值都 ≥1.05，没有反例。r2 包回放：补放 14（12 土、2 士→土），其余 6 格比值不清晰仍送审。
