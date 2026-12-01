# mi 宻密（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 宻密；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
宻、密 ⿳宀必山：差别在中部。殿本刻法：
- 宻：中部是 㐅 形交叉（一长撇从左上斜贯到右下），两侧不带点；
- 密：中部是 必，左右各带一点。

两形殿本都常见（vol04–20 已放行 宻 40、密 75），整理本与台账给的码位常与刻形不符。

## 怎么判
方法数组：`hog`（`groups/registry.py` 的 `SHAPE_GROUPS`，与 尙尚、蓋葢、䟦跋 同一套）。
- 整字 48×48，岭回归 λ=1（`ids_online.SPECS["mi"]`）。
- 复核改字（`review_fix`）：已放行格判出另一形就按刻形改码位；补放给字。只在 seed_admit.group_flow 点名时生效。
- 门槛 0.5：按册留出不设门槛也 0 错（106 格），0.5 时给字 99/106、0 错。

## 试过的和负结果
- 放行字当标签的首轮：3 格 密→宻 判错，看图 2 格是标签错（vol17:139:4:15、vol17:70:4:21 放行成 密、刻形 㐅），1 格墨重看不清（vol20:104:3:6，偏 㐅），都剔出模板，之后 0 错。
- 取中段框（y 0.2–0.8）不比整字好，不用。

## 人工数据
- 模板＝殿本 vol04–20 已放行格（每册每字 ≤12，放行字当标签，去掉看图确认码位错的格）＋人裁刻形 4 格（宻2／密2）。
- 训练集：dataset `char-groups/variant/mi/`（labels.jsonl 109 行，含看图结论 3 行；crops/；split.json 按册）。建库 `research/m7/glyph_expand/build_shape_pair.py mi … --write --dataset=…`。

## 现状与待办
- 2026-10-24 离线回放（vol04–20 现有产物，字块用 bbox_page 从原图切，同建库）：进组 112 格（复核 111、补放 1）；改码位 3（vol17:70:4:21、vol17:139:4:15、vol20:104:3:6，密→宻，看图都是 㐅）；补放 1（vol19:129:5:4 → 密，整理本作 宻，看图中部带两点，是 密）；弃权 1（vol20:261:1:10，不降审）；其余照旧。
- vol17:73:4:17（整理本 密，库 審 0.932／宻 0.930）进不了组：分差内有组外的 審，仍送人审。
- 未上线：等 A24 成批上线时加进册 yaml 的 group_flow（dataset `char-groups/待上线.md`）。
