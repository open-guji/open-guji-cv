# feng 逄逢（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 逄逢；类型 **不同义**（`near`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
<!-- /登记表块 -->

2026-10-26 新建（A24「组外异体对未定码位」，全册任务 01 的「不同字」对）。

## 字形差别
逄 ⿺辶夅、逢 ⿺辶夆。殿本 逢 的刻形与库里的 逄 一样：库里标 逄 的刻例大多是 逢，所以库常把 逢 排成 逄（vol28–99 有 70 多格是 match_replace 按整理本改回 逢 才放行的）。

## 怎么判
文意：L1 手写 5 条（`[遭恭幸罕每相適]◎`、`[竒奇]◎`、`◎[吉辰迎]`→逢；`◎[蒙𫎇萌]`、`◎姓|姓氏之◎`→逄），弃权查 L2 表（haiku、Opus、Sonnet 三遍；三遍都 high 同字＝strong）。
补放，也复核；复核时文意 strong 才改字、才不跟整理本（`review_fix_strong`、`strong_over_ref`，同 日曰）。陪衬：進違達運逸通遙遜途遥迄遲逕迤遴蓬𨒪（`tolerate_ref_agree`）。放在 `SHAPE_GROUPS`。

## 试过的和负结果
- L1 回测（vol02–99 已放行格 × 整理本对位字）：冲突 7 格，逐格读过都是整理本错字（「遭逄危亂」「恭逄我皇上」「遭逄世難」），不改规则。

## 人工数据
- 无人裁（vol20 辨 逄逢 的字书条 2 格是人裁，作 逄，对）。L2 表与批跑原始结果：dataset `char-groups/variant/feng/`。

## 现状与待办
- 2026-10-26 回放 vol02–99（除 vol06）现有产物：补放 7（逄→逢：遭逢兵亂、偶然逢、翁逢春 等）；复核改字 8（ref_lib／match_ref 放成 逄 的「孫奇逢」「劉逢源」「恭逢聖祖」「遭逢離亂」，有 4 格整理本也作 逄）；降审 5（「王逢原」「希逢善本」「蕭穎士逢一老人」，表里不 strong）。读上下文全对。
- 还送审：vol20:147:1:19「逢龍一作【】古本作蓬」、vol41:90:8:6「駁文【】門卽逄𫎇」两格三个模型不一致，留人审。
