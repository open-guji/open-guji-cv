# sang 䘮喪（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 䘮喪；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
䘮 ⿱⿻土从…、喪 ⿱⿻土吅…：差别在中部。殿本刻法：
- 䘮：中部是 从（两个「人」，交叉向下撇捺）；
- 喪：中部是 吅（两个「口」）。

两形殿本都常见（vol04–20 已放行 䘮 36、喪 210），整理本 䘮喪 混用，放行跟整理本走时有刻 䘮 被放成 喪 的（vol12 4 格）。

## 怎么判
方法数组：`hog`（`groups/registry.py` 的 `SHAPE_GROUPS`，与 尙尚、蓋葢、䟦跋、凖準、宻密 同一套）。
- 整字 48×48，岭回归 λ=1（`ids_online.SPECS["sang"]`）。
- 复核改字（`review_fix`）：已放行格判出另一形就按刻形改码位；补放给字。只在 seed_admit.group_flow 点名时生效。
- 门槛 0.5：按册留出 110 格（喪77／䘮33）不设门槛也 0 错，0.5 时给字 104/110、0 错。

## 试过的和负结果
- 放行字当标签的首轮（105 格）：3 个错例，看图 2 格是标签错（vol12:147:2:8、vol12:145:6:12 放行成 喪、刻 䘮），改标；vol13:88:2:20 是真 喪、把握 0.05，在门槛下。之后 0 错。
- 同一轮也试了 㣲微（中下 口／几，见 README 第六节）：分不开，不建组。

## 人工数据
- 模板＝殿本 vol04–20 已放行格（每册每字 ≤12，放行字当标签）＋看图改标 2 格＋ vol11–20 送审格看图 5 格（䘮 vol11:11:4:10、vol13:18:9:11、vol13:19:2:19、vol17:91:1:9；喪 vol16:82:3:7）。字块是线上同款 char_patch（`--char-patch`）。
- 人裁：中心库只有 䘮1／喪1（vol02，原图未取，没进模板）。
- 训练集：dataset `char-groups/variant/sang/`（labels.jsonl 110 行；crops/；split.json 按册）。建库 `research/m7/glyph_expand/build_shape_pair.py sang … --char-patch --write --dataset=…`。

## 现状与待办
- 2026-10-25 离线回放（vol04–20 现有产物：vol11–15、18–20 用 v0.5.12 重落，vol16–17 用 invert12，vol04–10 各册现役包；`research/m7/glyph_expand/replay_pair.py`）：进组 248 格（复核 246、补放 2）。
  - 改码位 4（喪→䘮：vol12:95:4:19、vol12:145:6:12、vol12:147:1:19、vol12:147:2:8），看图都是中部 从；
  - 补放 2（vol16:82:3:7 → 喪，vol17:91:1:9 → 䘮），看图都对；
  - 其余 242 格照旧（䘮36／喪206）。
- vol11–20 还送审的 䘮 格：vol11:11:4:10、vol13:18:9:11、vol13:19:2:19 库候选里有组外的 棗 裘 表 紧咬，进不了组，仍人审。
- 未上线：等 A24 成批上线时加进册 yaml 的 group_flow（dataset `char-groups/待上线.md`）。
- 2026-11-01（第 2 轮，`ref_margin=0.5`，只对 䘮）：整理本作 䘮、HOG 第一名 䘮、margin 0.79–1.21（门槛 1.25）的 6 格看图全是 䘮，转放行。
