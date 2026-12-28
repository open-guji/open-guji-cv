# tsh 塡填愼慎（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 塡填愼慎；类型 **不同义**（`near`）；归 `SHAPE_GROUPS`；共用成员 shen。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
> 按对：组内按对定性不同的：愼慎 同义、塡填 同义。
<!-- /登记表块 -->

## 字形差别
塡（填）＝土＋眞；愼（慎）＝忄＋眞。右半都是 眞，差在左偏旁 土／忄；字形库把 塡 排成 愼 慎（cov 0.95 一档）。
sheldon 10-28：用塡，另外要和慎区分开。

## 怎么判
方法数组：`[ctx_rule → llm → model → llm_online]`（`SHAPE_GROUPS`，只在册 `group_flow` 点名时生效）。
- 两段判：文意定 塡／愼族（塡＝填補、填詞；愼＝謹慎、慎重、慎到），族内 塡填、愼慎 按书级 `codepoints` 归一，归一不到就取库形最近。
- 补放须与整理本（缺位用坐标对位字）同字；库首位与整理本同在组里就进；只补放。与 shen 共用 愼慎（册里 shen 排前）。
- 配置：`config/groups/tsh/` 下 prompt.md rules.yaml；L3 在线缺省开。

## 试过的和负结果
—

## 人工数据
—（不训练）

## 现状与待办
- 2026-10-28 第 2 轮：整理本作 塡 填、库首位 愼 慎 的送审格 14。离线回放见线程报告。
- 待 sheldon／码位线程：`填 → 塡` 要进 `config/codepoints.yaml`（暂无，补放只靠文意与库形最近）。
- 上线：各册 `group_flow` 加 tsh（排在 shen 之后）。
