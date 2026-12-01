# yz 予子（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 予子；类型 **不同义**（`near`）；归 `SHAPE_GROUPS`；共用成员 zy。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
<!-- /登记表块 -->

2026-10-24 新建（A24「强化于千子干等形近判别」）。

## 字形差别
予 ⿱龴亅（顶上横折＋撇点）、子 ⿱乛了。殿本两字只差顶上一笔，库常排到分差 0.003 以内。

## 怎么判
方法数组：`[ctx_rule → llm]`。L1 规则（`config/groups/yz/rules.yaml`：从已放行格挖的 子 词组 69 条、手写 2 条：孔孟程…國◎→子、◎奪→予），弃权查 L2 表（haiku 建、Opus＋Sonnet 复核）。补放＋复核（只降审）。
与 于千子干 zy 共用「子」（`overlaps`）：分差内有 予 的格归本组。放在 `SHAPE_GROUPS`（不进 `GROUPS`，免得 予 改了 glyph_match 弱命中）。

## 试过的和负结果
「賜◎→予」不收：vol14:152:5:9「八邑賜【子】産」是人名 子産。

## 人工数据
本轮文意标注见 dataset `char-groups/variant/yz/labels.jsonl`。予 已放行只 21 格，挖不出 予 的词组。

## 现状与待办
- 2026-10-24 回放：vol11–20 送审 3 → 1（「稱責爲貸【予】」，三个模型不一致）；放行 2 格看图读上下文都对（敎國子、抑揚予奪）。
- 「賜予可邀」「人皆曰予知」这类分差内没有 予 的格进不了本组（进 zy 后文意判「其他」送审）；要靠 予 进库形候选。
