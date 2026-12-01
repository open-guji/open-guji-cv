# guanm 闗關（同义，按刻形拆判）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 闗關；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`；共用成员 men。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
關 門内 丱（两腿长垂）；闗 門内下部 灬（四点）。殿本两形都有，闗 vol31–50 散见。
字形库 闗 只有少数刻例，常把它排成 闡間閱閣 → 首跑 V 类送审；放行成 關 的格里也有刻 闗 的。

## 怎么判
方法数组：整字 HOG＋岭回归（`ids_online.SPECS["guanm"]`，48×48），SHAPE 组，补放与复核改码位。
- 门槛 0.5。
- 陪衬：闡間閱閣聞闌閩開閑問闚闢（闡間閱閣聞開 进模板库，判成它们＝弃权）。
- 与门族 men 共用 關（`overlaps`）：men 只补放不复核，已放行的 關 由 guanm 复核。
- `ref_enter`：库首位是陪衬（闡間…，本是 men 的成员）、整理本作 闗 → 先进 guanm，不让 men 抢走。
- 模板库 `config/groups/guanm/ids_bank.json`：1,754 格（關 216、闗 42，陪衬 1,496）。

## 评测
按册留出：判成成员（闗關）的错例 margin 最大 0.44（闗→關），门槛 0.5 **0 错**，给 關 195、闗 12。
首轮错例看图改标：放行成 關、刻 闗 的 6 格。

离线回放 vol21–50：补放 13（闗）、改字 5（關→闗，都是改标的格）、复核照旧 234、弃权 12；仍送审 2。

## 现状与待办
- 上线：vol21–50 各册 `group_flow` 加 guanm（排在 men 后）；模板库随发版。
- 2026-10-26（全册任务 03）：模板扩到 vol02–99 试过：vol51–99 放行成 關 的格里混着刻 闗 的（guanm 还没上这些册），按册留出 關→闗 高把握错 1.0–1.7，模板不干净，不改。等 vol51–99 上了 guanm、重落后再重建。
