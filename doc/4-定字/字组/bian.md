# bian 變𠮓（同义，按刻形拆判）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 變𠮓；类型 **同义**（`variant`）；归 `SHAPE_GROUPS`。
> 3b 看图方法 `handling.methods`：**flow_shape flow_solver.ids pair_clf group_disc**；文意 关、宽高 关、action `admit`、门槛 —。
> 第四步 group_flow 方法数组：`ids`（combine=first）。
<!-- /登记表块 -->

## 字形差别
變 ⿱䜌攵、𠮓 ⿱䜌又：差别在下部 攵／又。sheldon 10-25 看图：**最大的区别是 攵 左上多一短撇**（又 只有横折＋长捺交叉）。
殿本两形都有：2026-10-25 sheldon 逐格标出 變 107 格，分在 14 册（vol19 40 格最多，vol01、06、07、11、17、18 没有），𠮓 是多数。

## 怎么判
方法数组：整字 HOG＋岭回归（`ids_online.SPECS["bian"]`，取归一字块下半 `region=(0,1,0.5,1)`，48×48，λ=1，去碎墨），
SHAPE 组、补放与复核改码位（`registry.py` SHAPE_GROUPS）。**只给 變**（`give="變"`）：判成 𠮓 弃权，维持工作区码位归一 變→𠮓。
门槛 0.5（判别值绝对值）。模板库 `config/groups/bian/ids_bank.json`（345 格：變 107、𠮓 238）。

## 评测
建库与评测：`research/m7/glyph_expand/build_shape_pair.py bian … --char-patch --labels=<dataset>/char-groups/variant/bian/sheldon_labels.jsonl`。
按册留出 345 格（不设门槛）：
- 判成 變 的格 **0 错**：𠮓 从没被判成 變。
- 判成 𠮓 的有 9 格其实是 變（margin 最高 1.1）。所以 𠮓 不给，判 𠮓 等于不动。
- 门槛 0.5：變 给对 82／107。

离线回放 vol01–20（`replay_pair.py --groups bian`，2026-10-25 本机产物）：复核 697 格，改码位 𠮓→變 84 格，全是 sheldon 标的 變；
维持 𠮓 598 格，全是标的 𠮓；送审格补放 0（1 格判 𠮓、弃权）。

## 试过的和负结果
- 2026-10-25 早先「vol04–20 约 580 格下部全是 又」是 A24 看错了：放大下部也没认出 攵 那一短撇。sheldon 标出后才知道 變 约占 15%。
- 取框与尺寸试了 13 种（下半／左下／中下窗口，48／64／96，λ 0.3–3）：判成 𠮓 的错例始终 7–43 格（都是 變→𠮓），
  判成 變 的错例只在整字 64 时有 1 格（margin 0.0）。下半 48 召回最好，选它。
- 投影切部件（把下部 攵／又 单独切出来）没做：要切线标注，按 sheldon 10-25「暂归一」原则不让他大量标注；整字下半已够 0 错给 變。

## 人工数据
- `dataset char-groups/variant/bian/sheldon_labels.jsonl`（733 行）：
  - 第一批 91 格：历来人裁成 變 的 11 格加机器排的 80 格候选。只点 𠮓，没点的算 變：變 87、𠮓 4。
  - 第二批 77 格：机器拿不准的格。只点 變，没点的算 𠮓，「不清」是别的字：變 20、𠮓 55、别的字 2。
  - 其余 565 格：sheldon 说「剩下的下边都是又」，记 𠮓，但没有逐格点。建库时这部分每册最多收 12 格。
- 历来人裁：vol04 有 8 格人裁本来是 變，A24 10-24 当「只一种刻形」改成 𠮓（中心库 rev 95788，`H-A24-variant-relabel-1024`）。sheldon 10-25 确认这些是 變，要撤回那次更正，等成批上线一起推。

## 现状与待办
- 上线：各册 `group_flow` 加 bian（全部册）；撤回 vol04 8 格人裁更正。工作区 codepoints 的 變→𠮓 **保留**：它管判 𠮓 的格和组外的格。见 dataset `char-groups/待上线.md`。
- 2026-10-25 修：seed_admit 落册码位那一遍原先把组判出的 變 和人裁 變 一律按 變→𠮓 改回（v0.5.17 产物 vol04–20 组判 變 74 格全成 𠮓，人裁 vol04:197:7:3 也被改回）。改为拆判组的刻形与人裁照录（`seed_admit._codepoint_exempt`）。
