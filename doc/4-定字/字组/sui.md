# sui 歲嵗（同义，按刻形拆判）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 嵗歲；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
歲 ⿱止戌：上部 止；嵗 ⿱山歲省：上部 山（中竖高出）。殿本 vol51–99 两形都有（嵗 集中 vol57、vol63、vol67、vol83、vol90、vol92）。
字形库把 嵗 排成 歲，也常排成 熾康嚴 → 首跑 V 类送审 18 格。

## 怎么判
方法数组：整字 HOG＋岭回归（`ids_online.SPECS["sui"]`，48×48，去碎墨），SHAPE 组，补放与复核改码位。
- 门槛 0.5。
- 陪衬 `tolerate`：熾康嚴巖咸戌戲燬；嚴巖熾 进模板库（判成它们＝弃权）。`ref_enter`、`lift_ref_agree` 同 pai。
- 模板库 `config/groups/sui/ids_bank.json`：vol51–99 已放行格每册每字 ≤12，共 858 格（歲 280、嵗 126，陪衬 452）。

## 评测
按册留出：成员错例只 vol56:48:2:5（放行 歲、判 嵗 0.93，上部墨糊），剔出后 **0.45 起 0 错**，0.5 给 歲 280、嵗 122。

离线回放 vol51–99：补放 12（都是 嵗）、复核改字 1（vol56:48:2:5 歲→嵗，就是剔出的那格，上部偏 山，不确定）、复核照旧 447；送审格全部消掉。

## 现状与待办
- 上线：vol51–99 各册 `group_flow` 加 sui；模板库随发版。
