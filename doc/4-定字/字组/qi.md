# qi 奇竒（同义，按刻形拆判）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 奇竒；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
奇 ⿱大可：上部 大（撇向左下出头）；竒 ⿱立可：上部 立（点横、平顶）。殿本 vol51–99 两形都有、混在同一册里。
字形库 竒 刻例少，常把它排成 青音 → 首跑 V 类送审 20 格；放行字跟整理本走，放行成 奇 的格里有刻 竒 的。

## 怎么判
方法数组：整字 HOG＋岭回归（`ids_online.SPECS["qi"]`，48×48，去碎墨），SHAPE 组，补放与复核改码位。
- 门槛 1.0。
- 陪衬 `tolerate`：青音靑苛司可；音苛司 进模板库（判成它们＝弃权）。`ref_enter`、`lift_ref_agree` 同 pai。
- 模板库 `config/groups/qi/ids_bank.json`：vol51–99 已放行格每册每字 ≤12、每字 ≤160（陪衬 司音 放行格多），共 658 格（奇 155、竒 170，陪衬 333）。

## 评测
按册留出：首轮错例看图，放行成 奇、刻 竒 的 11 格改标，放行成 苛、刻 竒 的 1 格改标，放行成 竒、刻 奇 的 3 格改标；看不清的 3 格剔出
（`build_shape_pair.PLAN["qi"]`）。改标后成员之间错例 margin ≤0.07；陪衬 苛（只 13 格）判成 竒 最高 0.91 → 门槛 1.0，**0 错**，给 奇 120、竒 145。

离线回放 vol51–99：补放 17（竒 15、奇 2）、复核改字 13（奇→竒 11、竒→奇 2，就是上面改标的格）、复核照旧 546、弃权 59；仍送审 8。
改动逐格看过图。

## 现状与待办
- 上线：vol51–99 各册 `group_flow` 加 qi；模板库随发版。
- 2026-11-01（第 2 轮，`ref_margin=0.15`，只对 竒）：g18-r1 包里 40 格整理本作 竒、HOG 第一名也是 竒但 margin 不到 2.0（门槛为陪衬 苛 定的），看图 40 格全是 竒；开 `ref_margin` 后转放行。
