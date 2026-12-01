# liang 兩雨（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 兩雨；类型 **不同义**（`near`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
<!-- /登记表块 -->

2026-10-24 新建（A24「强化于千子干等形近判别」）。

## 字形差别
兩 ⿵冂从、雨 ⿵冂⺀（框里四点）。殿本框相同，只差框内笔画。

## 怎么判
文意：L1（挖出 5 条、手写 2 条：「◎[江淮浙廣漢宋]」→兩、「風◎」→雨），弃权查 L2 表（haiku 建、Opus＋Sonnet 复核）。补放＋复核（只降审）。放在 `SHAPE_GROUPS`。

## 试过的和负结果
无。

## 人工数据
本轮文意标注见 dataset `char-groups/variant/liang/labels.jsonl`。整理本 vol05:104:5:5a「兩江總督」误作 雨。

## 现状与待办
- 2026-10-24 回放：vol11–20 送审 5 → 3；放行 2 格看图读上下文都对（兩江總督、烏兩字）。
- 还送审的 3 格是页首上下文太短或字形说解（「收於上【?】㸃類」），三个模型都不是 high。
- 复核没查出错放；vol18:35:4:7a「三卷【雨】惟馬裕家藏本」（应是 兩淮）L1 规则还没覆盖，现放 雨，是错放，留给人审更正。
