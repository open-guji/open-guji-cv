# zhen 鎭鎮（同义；与 鍾愼 等形近）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 鎭鎮；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
鎭 鎮：右上 匕／十。工作区 codepoints `鎮: 鎭`（sheldon 10-24 定暂归一）。
难点是同旁的形近字：库在 鎭 与 鍾 愼 鏤 錢 銷 鈿 … 之间 cov 差 0.01 内，整理本作 鎭 的格库首位常是它们。

## 怎么判
方法数组：整字 HOG＋岭回归一对多（`ids_online.SPECS["zhen"]`，48×48），SHAPE 组（`registry._NEAR_FAMILY`）。
- 模板库：两码位并成一类 鎭，陪衬 鍾愼慎鏡鏤銷續錢鈿鑽錄鉤鉞銀鍵 进库（判成它们＝弃权）；vol02–99 main 包已放行格：鎭 87，陪衬 共 804。
- 门槛 0.5；补放须与整理本同字；库首位是陪衬也按整理本进入。只补放。

## 评测
按册留出：陪衬判成 鎭 的最高 0.30（鍾 vol96:114:2:4）、0.21（鑽），门槛 0.5 给 鎭 84／87，0 错。
离线回放 82 册：进组 18，补放 14（都是本任务送审格），逐格看图都是 鎭；弃权 4。

## 试过的和负结果
—

## 人工数据
训练集 dataset `char-groups/variant/zhen/`。

## 现状与待办
- 上线：各册 `group_flow` 加 zhen。
