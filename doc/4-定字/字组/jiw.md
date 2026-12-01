# jiw 既旣（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 既旣；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`freq`（combine=first）。
<!-- /登记表块 -->

## 字形差别
既 旣：左下。

## 怎么判
方法数组：`freq`（注册在 `groups/registry.py` 的 `GROUPS`）。


只看字频。

## 试过的和负结果
—

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 45、文意 0、切线 0、部件 0，其中中心库 37；多来源 36 条，其中来源之间结论不同（被更正过）0 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-25（GUJI-719 异体组重判，A24）：殿本只一种刻法，全是 旣——字形库刻例与 vol04–20 已放行格看图都是 旣，人裁也全录 旣。
  定为**照录刻形**（不算归一，同 即卽、歷厯）：工作区 `config/codepoints.yaml` 加 `既: 旣`；字形库里机器入库（align 为主）标成 既 的刻例改标 旣
  （清单 `research/char_groups/variants_719/README.md`）。两项都等成批上线时「推」。
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 327 格，放行率 99.4%，送审 2；进组流程 0 格，组判率 —；有人裁的已放行格 2，与人裁不一致 0。
- 维持。
