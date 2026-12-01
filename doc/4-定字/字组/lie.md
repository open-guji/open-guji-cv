# lie 獵𤢪（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 獵𤢪；类型 **同义**（`variant`）；归 `CODEPOINT_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`codepoint`（combine=first）。
<!-- /登记表块 -->

## 字形差别
两字 IDS 都是 ⿰犭巤（𤢪 只在台湾字源里中间作 冈）。殿本只有一种刻法；整理本全部作 獵，字形库首位是 𤢪（人裁 vol01:66:4:13 录 𤢪）。

## 怎么判
方法数组：`codepoint`（注册在 `groups/registry.py` 的 `CODEPOINT_GROUPS`）。

码位归一（工作区 codepoints 獵→𤢪，sheldon 2026-10-25 定「都是 𤢪」）。

## 试过的和负结果
IDS 相同，刻形无从分，不做字形判。

## 人工数据
- 人裁刻形：vol01:66:4:13 𤢪。

## 现状与待办
- 2026-10-25 离线回放（同 huo）：补放 5（vol14 2、vol15 1、vol20 2，都是码位判等后库首位与整理本同字放行，本组没出手），改字 4（已放行 獵 落到 𤢪）。仍送审：vol16:182:2:15（遮挡）。
- 未上线：成批上线时 工作区 codepoints.yaml 加 `獵: 𤢪`，册 yaml group_flow 加 lie。
