# cuan 竄𥨥（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 竄𥨥；类型 **同义**（`variant`）；归 `CODEPOINT_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`codepoint`（combine=first）。
<!-- /登记表块 -->

## 字形差别
竄 𥨥：穴 下 鼠／𥨥 的写法。殿本只一种刻法（vol21–50 整理本作 竄 送审 21 格，与已放行 竄 96、𥨥 2 格看图同一刻法；对照图 `a24/vol21-50/对照-竄𥨥.png`）。

## 怎么判
方法数组：`codepoint`（`CODEPOINT_GROUPS`）。工作区 codepoints `竄: 𥨥`（sheldon 10-25 定**暂归一**）。
入口 `ref_top_enter`（库首位与整理本字同组即进，分差内的 實竇寛窠竊廬 等不拦）；码位法给字要库首位 cov ≥ 0.91。

## 试过的和负结果
—

## 人工数据
—（不训练）

## 现状与待办
- 2026-10-26（A24 全册任务 04）：全册 main 包送审 14 格（整理本 竄、库首位 𥨥，cov 0.93–0.98）。离线回放 82 册补放 14，看图都是同一刻法；
  另 1 格坐标对位是组外字（`coord_dissent`）留人审。
- 上线：各册 `group_flow` 加 cuan。
