# cp_feng4b 奉𫯠（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 奉𫯠；类型 **同义**（`variant`）；归 `CODEPOINT_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`codepoint`（combine=first）。
<!-- /登记表块 -->

## 字形差别
奉𫯠：同一个字的不同写法，sheldon 已在工作区 `config/codepoints.yaml` 定「𫯠→奉」（暂归一，见 README 第二节「已有码位归一登记」里「组外异体对 45 对」一行；2026-10-26 全册任务 01 的定码位页）。

## 怎么判
方法数组：`codepoint`（`CODEPOINT_GROUPS`）。入口 `ref_top_enter`：库首位与整理本（缺位时坐标对位）字同在 奉𫯠 里就进；码位法给字要库首位 cov ≥ 0.91。
给字 = 册配置 `codepoints` 定的 寄。只补放，不复核。

## 试过的和负结果
—

## 人工数据
—（不训练）

## 现状与待办
- 2026-10-31（A24 第 3 轮「为已定码位异体对建组」）：codepoints 早定（𫯠→奉）、r5 产物里仍有 V 类送审，没建组。离线回放（93 册 r5 产物）补放、逐格看图 0 错。
- 上线：随 cv 发版；字组缺省全开，不用改册配置。
