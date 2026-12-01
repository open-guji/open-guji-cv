# suan 算𮅕（同义，按刻形拆判）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 算𮅕；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
算 ⿱𥫗⿱目廾：下部 廾（两竖）；𮅕 ⿱𥫗狊：下部 大（长撇长捺）。殿本 𮅕 集中在 vol49「算學」各条，vol44、vol48、vol50 也有。
字形库没有 𮅕，库多把它排成 莫（也有 㝠箕集篇負簋），整理本作 𮅕 → 首跑 V 类送审。vol49 多页现役对位缺格，只有坐标对位字。

## 怎么判
方法数组：整字 HOG＋岭回归（`ids_online.SPECS["suan"]`，48×48，λ=1，去碎墨），SHAPE 组，补放与复核改码位。
- 门槛 0.5。
- 陪衬：莫㝠箕集𡚁篇奧負簋窠纂𢑴簣冀其雙（莫㝠箕集篇 进模板库，判成它们＝弃权）。
- `ref_enter`：库首位是陪衬（莫）、整理本（缺对位时用坐标对位字）在组里 → 也进组补放；补放须与整理本同字（`lift_ref_agree`）。
- 模板库 `config/groups/suan/ids_bank.json`：990 格（算 50、𮅕 40，陪衬 900）。

## 评测
按册留出（只看判成成员的格）：门槛 0.5 **0 错**（给 算 50、𮅕 2：𮅕 几乎全在 vol49，留出 vol49 时样本太少，多弃权）；
按页留出门槛 0.5 0 错（给 算 50、𮅕 37）。

离线回放 vol21–50：补放 87（全是 𮅕，其中不在训练集的 47 格逐格看图都是 𮅕）、改字 1（vol50:207:1:3 算→𮅕，看图下部是 大）、复核照旧 198。

## 现状与待办
- 上线：vol21–50 各册 `group_flow` 加 suan；模板库随发版。
- 2026-11-01（第 2 轮，`ref_margin=0.1`）：vol49 的 𮅕 45 格送审（库首位 莫，整理本只有坐标对位 𮅕，HOG margin 0.10–0.94 不到 0.95）。`FlowSpec.ref_margin`：第一名是少见形 𮅕、与整理本字（缺位时坐标对位）同字、margin ≥0.1 → 放。vol49 回放（原图裁块，与线上字块略有出入）45 格补放 40（35 格经此放行），看图全是 𮅕；剩 5 格 margin <0.1 或判成陪衬。
