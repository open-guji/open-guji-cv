# zhun 凖準（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 凖準；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
凖 ⿱⿰冫隹十、準 ⿱淮十：差别只在左旁。殿本刻法：
- 凖：左旁一点＋一笔长提，提笔斜穿到右边的 隹 下；
- 準：左旁三笔（两点＋提）竖排，提短、不穿。

两形殿本都常见（vol04–20 已放行 凖 23、準 28），整理本与台账给的码位常与刻形不符。

## 怎么判
方法数组：`hog`（`groups/registry.py` 的 `SHAPE_GROUPS`，与 尙尚、蓋葢、䟦跋 同一套）。
- 判别区只取左半（x 0–0.5），48×48，岭回归 λ=1（`ids_online.SPECS["zhun"]`）。
- 复核改字（`review_fix`）：已放行格判出另一形就按刻形改码位；补放给字。只在 seed_admit.group_flow 点名时生效。
- 门槛 0.5：按册留出不设门槛也 0 错（48 格），0.5 时给字 33/48、0 错。

## 试过的和负结果
- 整字 32/48：放行字当标签时首轮各有 3–5 格错，看图都是标签错（放行成 準、刻形是 冫），剔掉后整字 32 仍有 1 格在 0.27 判错；只取左半 48 起 0 错。
- 2026-10-24 首轮看图剔出：vol05:177:6:17、vol20:100:1:6（放行成 準，刻形 冫）；vol17:92:1:8（中间一笔看不清）。

## 人工数据
- 模板＝殿本 vol04–20 已放行格（每册每字 ≤12，放行字当标签，去掉看图确认码位错的格）＋人裁刻形 6 格（凖4／準2）。
- 训练集：dataset `char-groups/variant/zhun/`（labels.jsonl 50 行，含看图结论 2 行；crops/；split.json 按册）。建库 `research/m7/glyph_expand/build_shape_pair.py zhun … --write --dataset=…`。

## 现状与待办
- 2026-10-24 离线回放（vol04–20 现有产物，字块用 bbox_page 从原图切，同建库）：进组 45 格（都是复核），改码位 1（vol20:100:1:6 準→凖，看图对，整理本也作 凖），弃权 1（vol17:92:1:8，不降审），其余照旧。
- 未上线：等 A24 成批上线时加进册 yaml 的 group_flow（dataset `char-groups/待上线.md`）。
