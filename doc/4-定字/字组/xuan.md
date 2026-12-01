# xuan 選𨕖（同义，按刻形照录）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 選𨕖；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`；共用成员 chuo。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
選 ⿺辶巽（巽＝巳巳 下 共，两短竖贯下）、𨕖 ⿺辶㢲（巳巳 下 一八，即 丌，巳巳 常斜放）：差别在 巽 的下部。

殿本两形都有：𨕖 集中在 vol39 vol42 vol66 vol86，零星见 vol14–96。字形库没有 𨕖，库首位总给 選（与 遺 遵 連 還 紧咬），
整理本作 𨕖 的格首跑全部送审；整理本也不全照刻形（放行 選 里有 7 格是丌形，整理本作 選）。
sheldon 2026-10-26 定**按刻形照录**（不归一）。

## 怎么判
方法数组：`hog`（`groups/registry.py` 的 `SHAPE_GROUPS`，与 撰𢰅 zhuan 同一类差别）。
- 取右上框 x0.25–1、y0–0.8（同辶族 chuo，避开走之底），48×48，λ=1（`ids_online.SPECS["xuan"]`），门槛 0.35。
- 补放须与整理本同字（`lift_ref_agree`）；整理本作 𨕖、库首位是 選 或辶族别的字 → 先进本组（`ref_enter`＋新开关 `ref_enter_member`），
  陪衬放宽到整个辶族（只放进门，字仍由本组判、须整理本作 𨕖）。整理本作 選 的待审格照旧归 chuo。
- 复核（已放行 選）按刻形改码位（`review_fix`），不看整理本。
- 与 chuo 共用 選（`overlaps`）；册里 group_flow 排在 chuo 后。

## 评测
- 模板：殿本 vol02–99（不含 vol01 vol06）已放行 選（每册每字 ≤12，总 ≤300）＋看图补标 𨕖 42 格：
  整理本作 𨕖 的送审格 35 格（看图都是丌形）、放行成 選 而刻丌形的 7 格（vol14:45:4:17、vol20:240:7:11、vol28:53:6:9、vol31:40:2:7、
  vol86:5:5:17、vol86:7:7:4、vol94:128:5:18）。丌形 選 是拿两类岭回归把 1,278 格放行 選 按册留出排序、看前 48 格挑的。
- 按册留出 339 格（選 297、𨕖 42）：不设门槛只错 1 格（vol37:122:8:14 𨕖→選 0.10）；门槛 0.35 给 選 292、𨕖 35，0 错。

## 现状与待办
- 2026-10-26 离线回放（16 册，原图按框裁）：补放 33（整理本作 𨕖 的送审格，任务 03 的 34 格只剩 vol37:122:8:14 分差不够）；
  复核已放行 選 288 格，改码位 6（上面看图改标的格，vol14:45:4:17 分差不够不动），其余照旧。97 册复核 1,276 格只改这 6 格。
- 迴𮞉（同日 sheldon 也定按刻形照录）：刻形差在框内 口／囘，两形加起来约 25 格，不够每形 20 例，不建组，送人审照录。
- 未上线：殿本各册 group_flow 加 xuan（chuo 后），模板库随发版（dataset `char-groups/待上线.md`）。
- 训练集：dataset `char-groups/variant/xuan/`；建库 `research/m7/glyph_expand/build_shape_pair.py xuan … --write`。
