# qy 青靑（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 靑青；类型 **同义**（`variant`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`freq`（combine=first）。
<!-- /登记表块 -->

## 字形差别
青 靑：下部 月／円。

## 怎么判
方法数组：`freq`（注册在 `groups/registry.py` 的 `GROUPS`）。


只看字频。

## 试过的和负结果
—

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 19、文意 0、切线 0、部件 0，其中中心库 11；多来源 10 条，其中来源之间结论不同（被更正过）0 条。
- 人裁主要是中心库里 vol01–10 的刻形 confirm 事件，没有专门的标注批。

## 现状与待办
- 2026-10-25（GUJI-719 异体组重判，A24）：殿本只一种刻法，全是 靑——字形库刻例与 vol04–20 已放行格看图都是 靑，人裁也全录 靑。
  定为**照录刻形**（不算归一，同 即卽、歷厯）：工作区 `config/codepoints.yaml` 加 `青: 靑`；字形库里机器入库（align 为主）标成 青 的刻例改标 靑
  （清单 `research/char_groups/variants_719/README.md`）。两项都等成批上线时「推」。
- 同次查出两格错放（不是本组判错，是整理本错、证人通道照放）：vol20:72:9:12「陶宗儀青史會要」刻 書（書史會要），vol16:67:6:17「不以一青掩也」刻 眚。
  另 vol04:211:3:6「多青」、vol14:226:4:5「肆大青」两格送审，刻的也是 眚。
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 69 格，放行率 95.7%，送审 3；进组流程 2 格，组判率 0.0%；有人裁的已放行格 1，与人裁不一致 0。
- 维持。
