# dian 點㸃（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 㸃點；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`freq→ids→top1`（combine=first）。
<!-- /登记表块 -->

## 字形差别
點 㸃：黑 的写法。殿本多作 㸃。

## 怎么判
方法数组：`freq → ids → custom:top1`（注册在 `groups/registry.py` 的 `GROUPS`）。


字频→IDS→库形最近。

## 试过的和负结果
无专项训练；码位：工作区 codepoints 已定 點→㸃（pua_rules 里 點=㸃）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 30、文意 0、切线 0、部件 0，其中中心库 30；多来源 23 条，其中来源之间结论不同（被更正过）1 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 85 格，放行率 83.5%，送审 14；进组流程 26 格，组判率 57.7%；有人裁的已放行格 0，与人裁不一致 0。
- vol11–20 送审 10 格，整理本作 〓、无模板库；看缺字规则后剩多少。

## 第 3 轮（2026-11-03）：兜底归成整理本
sheldon 11-03 定：这组拆不开的格，兜底放成整理本字。`Provisional.follow_ref`：库首位与整理本（缺位用坐标对位字）同属这一族、cov 够，就放成整理本字，不看分差内别的候选；`can` 须同族（參／叅㕘）。点 的 𭶑 通过 `ref_forms` 认（不进 forms）。原有的 IDS 分族兜底先试，不成再走这条。r2 包回放：can 补放 19（叅），ba 补放 7（跋，含 2 格看图像 䟦，按 sheldon 归整理本），dian 补放 10（𭶑 8、點 1、𭶑 1）。证据 decision=provisional，可筛出再拆。
