# cp_li2 黎𥠖（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 黎𥠖；类型 **同义**（`variant`）；归 `CODEPOINT_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`codepoint`（combine=first）。
<!-- /登记表块 -->

## 字形差别
黎𥠖：同一个字的不同写法，sheldon 已在工作区 `config/codepoints.yaml` 定「𥠖 → 黎」（暂归一，见 README 第二节「已有码位归一登记」里「组外异体对 45 对」一行；2026-10-26 全册任务 01 的定码位页）。

## 怎么判
方法数组：`codepoint`（`CODEPOINT_GROUPS`）。入口 `ref_top_enter`：库首位与整理本（缺位时坐标对位）字同在 黎𥠖 里就进；码位法给字要库首位 cov ≥ 0.91。
给字 = 册配置 `codepoints` 定的 黎。只补放，不复核。

## 试过的和负结果
—

## 人工数据
—（不训练）

## 现状与待办
- 2026-10-28（A24 压低组外异体对送审第 1 轮）：codepoints 早定了，但没建组，流水线见「库首位与整理本是异体对」一律送审。
  vol01–99 main 包离线回放（`replay_groups.py --codepoints`）补放 14 格（其中改字 1 格），逐格看图见 PR。
- 上线：各册 `group_flow` 加 cp_li2（见 dataset `char-groups/待上线.md`）。
- 2026-10-28（第 2 轮）：整理本作 𥠖、刻的是无草头的 黎 形，库首位却是 藜（草头）或 恭 的格 14 个送审（有无草头一眼可分，看图 14/14 都是无草头）。
  加陪衬 藜恭蕪黍蔡察 与 `ref_enter`（库首位是陪衬、整理本在组里就进，补放须与整理本同字）：回放 14 格全部补放为 黎。
