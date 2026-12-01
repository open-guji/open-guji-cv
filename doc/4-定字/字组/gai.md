# gai 蓋葢（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 葢蓋；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
蓋 葢：草头下 去皿／大皿（殿本多作 葢）；盖 无草头。

## 怎么判
方法数组：`hog`（注册在 `groups/registry.py` 的 `SHAPE_GROUPS`）。
- 复核与门：复核改字
- 配置：`config/groups/gai/` 下 ids_bank.json
- 模板库：葢203／蓋172（殿本已放行格（每册每字 ≤12，放行字当标签，去掉看图确认码位错的格）＋人裁刻形＋看图补的格）

整字 HOG（只分 蓋葢）。补放与复核改码位。

## 试过的和负结果
加 盖 做第三类失败（盖 只 11 格、多在 vol17），去掉 盖 后 0 错；盖 留人审。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 9、文意 0、切线 0、部件 0，其中中心库 9；多来源 3 条，其中来源之间结论不同（被更正过）0 条。
- 同 shang。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 1061 格，放行率 99.0%，送审 11；进组流程 0 格，组判率 —；有人裁的已放行格 0，与人裁不一致 0。
- 盖 样本够了再评。
