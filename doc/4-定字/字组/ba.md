# ba 䟦跋（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 䟦跋；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
䟦 跋：右边 叐（横下作又、无点）／犮（撇上带点）。

## 怎么判
方法数组：`composite(crop(0.5, 1.0, 0.0, 1.0) → hog)`（注册在 `groups/registry.py` 的 `SHAPE_GROUPS`）。
- 复核与门：复核改字
- 配置：`config/groups/ba/` 下 ids_bank.json
- 模板库：䟦46／跋45（殿本已放行格（每册每字 ≤12，放行字当标签，去掉看图确认码位错的格）＋人裁刻形＋看图补的格）

右半整字 HOG（48×48）。补放与复核改码位。

## 试过的和负结果
首轮有错：4 格放行成 跋、刻形是 叐（码位错），剔出后 0 错。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 15、文意 0、切线 0、部件 0，其中中心库 15；多来源 0 条，其中来源之间结论不同（被更正过）0 条。
- 模板另补 vol11–20 送审里看图确认整理本作 䟦、刻形是 䟦 的 31 格。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 101 格，放行率 62.4%，送审 38；进组流程 0 格，组判率 —；有人裁的已放行格 0，与人裁不一致 0。
- v0 放行率 62%（修复未进产物），重落后复看。

## 第 3 轮（2026-11-03）：兜底归成整理本
sheldon 11-03 定：这组拆不开的格，兜底放成整理本字。`Provisional.follow_ref`：库首位与整理本（缺位用坐标对位字）同属这一族、cov 够，就放成整理本字，不看分差内别的候选；`can` 须同族（參／叅㕘）。原有的 IDS 分族兜底先试，不成再走这条。r2 包回放：can 补放 19（叅），ba 补放 7（跋，含 2 格看图像 䟦，按 sheldon 归整理本），dian 补放 10（𭶑 8、點 1、𭶑 1）。证据 decision=provisional，可筛出再拆。
