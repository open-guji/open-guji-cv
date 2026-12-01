# kui 夔䕫（同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 䕫夔；类型 **同义**（`variant`）；归 `CODEPOINT_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 关、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`codepoint`（combine=first）。
<!-- /登记表块 -->

## 字形差别
夔 上作 䒑、䕫 上作 艹。殿本只有一种刻法：顶横上左一竖、右一点或短竖，刻工有时把右边那点也刻成竖，看起来近 艹。
整理本多写 䕫（vol13 洪咨䕫 等），也有写 夔、虁、蘷 的；字形库首位都是 夔。

## 怎么判
方法数组：`codepoint`（注册在 `groups/registry.py` 的 `CODEPOINT_GROUPS`）。

码位归一（工作区 codepoints 夔→䕫，sheldon 2026-10-25 定「更像䕫」）。

## 试过的和负结果
2026-10-24 按 IDS 逐格看 vol04–20 刻例 18 格，顶部写法连续变化，分不出两类，不做字形判。
整理本作 虁（vol07:48:6:18）、蘷（vol10:24:2:12）的两格刻法相同，但这两个码位不进本组（IDS 另多一层，不是同一对），仍送人审。

## 人工数据
- 人裁刻形：vol01:68:2:11、vol01:75:3:4 录 夔（归一后算 䕫）。

## 现状与待办
- 2026-10-25 离线回放（同 huo）：补放 12（vol09 1、vol13 8、vol19 2、vol20 2，全部整理本作 䕫），改字 2（已放行 夔 落到 䕫）；库形常把 囊蘗𢑱憂 等繁复字排在分差内，组里 `tolerate` 放它们进入，补放须与整理本同字（`lift_ref_agree`）。仍送审：整理本作 虁／蘷 的 2 格。
- 未上线：成批上线时 工作区 codepoints.yaml 加 `夔: 䕫`，册 yaml group_flow 加 kui。
- 2026-10-25 vol21–50 首跑（A24「压低 vol21–50 形近字组送审」）：16 格送审是入口被紧咬的组外字拦下（库形把 𮑮襄𠮓變雙凌 排在分差内），
  `tolerate` 补上这几个字。离线回放 vol21–50 这 10 格都进了组（回放没配工作区 codepoints，所以码位法弃权；线上已有 `夔: 䕫`，坐标对位都是 䕫，会补放）。
- 2026-10-26（A24 全册任务 04）：开 `ref_top_enter` 后，分差内的 聽 臺 蔓 葉 繫 等不必再逐个登记陪衬。全册 main 包送审 39 格，离线回放补放 33，
  看图都是 䕫；库首位是 囊 𮑮 藝 的 6 格仍送审。
