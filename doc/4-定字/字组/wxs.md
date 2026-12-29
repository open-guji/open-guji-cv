# wxs 戊戌戍（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 戊戌戍；类型 **不同义**（`near`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
> 按对：混用字小组 戌戍：只按文意分，看图方法给的字不算数。
<!-- /登记表块 -->

## 字形差别
戊 戌 戍 差在中间一点一横，殿本刻得很小。

## 怎么判
方法数组：`[ctx_rule → llm]`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核降审
- 配置：`config/groups/wxs/` 下 prompt.md rules.yaml

只按文意（L1 规则）。没有可量的几何差，整字 HOG 也不上（戍 不足 8 例，会把戍判成戊／戌）。

## 试过的和负结果
量横不适用；整字 HOG 因戍样本少放弃。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 48、文意 4、切线 0、部件 0，其中中心库 48；多来源 38 条，其中来源之间结论不同（被更正过）1 条。
- 10-17/18 复审 49 格（与 wm、ts 共一页，`review/ext_wmt_verdicts.jsonl`）。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 171 格，放行率 97.7%，送审 4；进组流程 124 格，组判率 89.5%；有人裁的已放行格 27，与人裁不一致 0。
- 样本少，维持。
