# rm 日目（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 日目；类型 **不同义**（`near`）；归 `GROUPS`；共用成员 ry mz。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
日 目 差中间一横。

## 怎么判
方法数组：`[ctx_rule → llm]`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核降审
- 配置：`config/groups/rm/` 下 prompt.md rules.yaml
- 与 ry mz 共用成员

只按文意；与 ry 共用「日」、与 mz 共用「目」。目＝書目、總目；日＝終日、每日、日月。

联合判（`flow.decide_joint`）里 ry 说日时 rm 也须说日，ry 说曰时 rm 须明说「其他」。所以 rm 的规则不能只看日目两字：
「曰」进得来的词组都不收（A24 10-24）。

## 试过的和负结果
L1 规则零冲突（vol01–10）；无字形第二路。
- 2026-10-24 vol11–20 回测：`rm-目` 334 次命中错 194 次（大多是曰：子曰、名曰、題曰比子目、名目、題目多 7 倍），
  `rm-日` 90 次错 34 次（今曰、是曰、他目、數目、「十九目久無傳本」）。规则写的时候只想着日目，没想到三字联合。
  修订后 `rm-目` 84 次错 4 次、`rm-日` 47 次错 5 次，错的全是曰格（联合判里 ry 要说曰、rm 说目／日就留审，不会错放）。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 56、文意 22、切线 0、部件 0，其中中心库 56；多来源 26 条，其中来源之间结论不同（被更正过）3 条。
- 中心库人裁刻形 72 条、文意 22 条。
- 2026-10-24 A24 逐格细读 vol11–20 197 格（与 ry 同一批，`char-groups/variant/ry/labels.jsonl`），rm 表据此补票：读成日→日、目→目、曰或别的字→其他。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 1074 格，放行率 84.4%，送审 168；进组流程 545 格，组判率 42.0%；有人裁的已放行格 15，与人裁不一致 1。
- 送审偏多（v0：168 格），组判率低（545 格进组只 229 格给字），主要是文意表缺；等 v19／新表。
- 2026-10-24 回放（见 ry 卡）：vol11–20 rm 送审 14 → 11，0 错。新表 `rm-l2-1+v1024` 等成批上线。
- 2026-10-25 vol21–50 首跑补表（A24「压低 vol21–50 形近字组送审」）：首跑 jys／ry／rm 送审大半是 L2 表缺格。给这 30 册的进组格补批跑
  haiku＋opus（ry、jys 再加 sonnet 复核分歧格），合进表（ver 加 `+v2150`，表内注记 `panel_vol21_50`）：
  haiku 与 opus 同字且都 high ＝ strong；其余新格须 opus 同字才给字，否则 `abstain:strong_dissent`；三家都判「其他」＝ `abstain:other`（日曰目联判用）。
  离线回放 vol21–50 三组送审 1,181 → 253（jys 678→77、ry 476→149、rm 27→27）；非 strong 的新放行 199 格逐条读过。
  新表与批跑原始结果在 dataset `char-groups/variant/{jys,ry}/l2/`（`vol21_50/`），上线随「推」替换中心库 `config/groups/l2/`。
- 2026-10-26 vol02–50 残留（A24，见 ry 卡同日条）：曰格因库分差内没有曰（cov 0）进了 rm、rm 说「其他」的，改交 ry 联判（`handoff`）；
  rm 表随三字联读补票（读成曰或别的字 → 其他），ver `+v1026`。
