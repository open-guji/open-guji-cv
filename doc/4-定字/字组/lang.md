# lang 郎郞（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 郎郞；类型 **同义**（`variant`）；归 `CODEPOINT_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`codepoint`（combine=first）。
<!-- /登记表块 -->

## 字形差别
郎 郞：左下 良 的末笔。A24 10-25 看 vol04–20 已放行 郎 35／郞 88 刻形一样，定**暂归一**到 郞（README 第二节，codepoints `郎: 郞`）。

## 怎么判
方法数组：`codepoint`（`CODEPOINT_GROUPS`）。入口 `ref_top_enter`；码位法给字要库首位 cov ≥ 0.91。

## 试过的和负结果
- vol44:213:9:12（褪墨页，邻格都没放行）库首位 郞 只 0.901、字块看不清，分差内没有组外字，按普通入口也会补放；为此给码位法加了 cov 下限 0.91
  （`FlowConfig.codepoint_min_cov`），全册回放里码位组补放的格没有别的低于 0.92。

## 人工数据
—（不训练）

## 现状与待办
- 2026-10-26（A24 全册任务 04）：送审 6 格，离线回放补放 4（看图都是 郞），vol44:213:9:12 弃权；库首位是 卽／耶 的 2 格仍送审。
- 上线：各册 `group_flow` 加 lang。
