# xun 巡廵（同义，按刻形拆判）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 巡廵；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`；共用成员 chuo。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
走之 辶（巡）／廴（廵）。殿本两形都有，整理本与字形库的码位常与刻形不符，原先是组外异体对送审（全册任务 01）。

## 怎么判
方法数组：整字 HOG＋岭回归（`ids_online.SPECS["xun"]`，48×48，去碎墨），SHAPE 组，补放与复核改码位（`registry.py` SHAPE_GROUPS）。
- 门槛 0.5。
- 模板库 `config/groups/xun/ids_bank.json`：104 格（巡57 廵47）。

## 人工数据
标签不来自放行字（放行字跟整理本走，两形混放）：两形放行格与送审格各抽样，HOG 两类聚类，看图对上刻形，去掉低把握 15%（A24 10-26）。
训练集 dataset `char-groups/variant/xun/`。

## 评测
建库：`research/m7/glyph_expand/build_shape_pair.py xun <原图> <数据目录> <产物> --labels=<表> --write --dataset=…`。
按册留出：0.5 给 103/104，0 错。

离线回放 vol02–99（不含 vol05 vol06；`replay_groups.py --raw`，2026-10-26）：补放 1、改码位 39（巡→廵 36、廵→巡 3）。改动逐格看过图。

## 现状与待办
- sheldon 10-26 在定码位页把这一对选为「留人审」＝建组按刻形分。
- 上线：殿本各册 `group_flow` 加 xun；模板库随发版。
