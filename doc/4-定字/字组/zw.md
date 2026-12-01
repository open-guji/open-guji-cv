# zw 丈文（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 丈文；类型 **不同义**（`near`）；归 `OPT_IN_GROUPS`。
> 3b 看图方法 `handling.methods`：**pair_clf group_disc**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
<!-- /登记表块 -->

## 字形差别
手写本（史記文淵閣寫本）里 丈＝大＋右上一点、文＝一点一横＋乂，两字笔形近，库里个别带小点的文刻例与丈 cov 咬得很紧（vol08:40:3:20b：文 0.9969、丈 0.9855，参校本作丈）。

## 怎么判
方法数组：`[ctx_rule → llm]`（注册在 `groups/registry.py` 的 `GROUPS`）。配置：`config/groups/zw/` 下 `rules.yaml`、`prompt.md`。
- 文意：L1 规则（丈：数词＋丈＋尺／餘／許、丈尺、丈夫人、方丈瀛／壺；文：文＋章字獻集學史帝王公宗…、天文人文古文…）；弃权查 L2 表。
- **参校本同字才放行**（SJ 11-11 要求）：补放 `lift_ref_agree`（方法给的字须与整理本同字，不同或缺位留人审）；复核 `review_ref_agree`（放行字与整理本不同、方法又没给出整理本字 → 降审，不改字）。
- 不硬拦 `NEVER_MATCH(丈,文)`：会拦掉 r36 五册文 450 格、丈 27 格。

## 试过的和负结果
- 度量类规则「数词＋丈」不收：「二文王」「三文公」「十文」（钱）同样成词，回测 15 文 vs 10 丈。
- 「諸／之＋文」不收：「諸文侯」「之丈…」；侯 不收。

## 人工数据
- 史記库里 丈 3 例（人裁，10-31 batch char-review-sj-r1 里原有 3 例被标成文、图上实为丈，g15 已改回丈；本次核图：丈 3 例均为丈）、文 12 例（4 人裁、8 auto），逐例看图均为文。
- 参校本（align_ref）：史記 01–10 册 r36 包 丈 57、文 749，放行字与参校本字 806 格零冲突（rules.yaml 里 5 条规则在这 806 个上下文回测零冲突，2026-11-11）。

## 现状与待办
- r38 包（01、03–10 册，02 册包未出）：放行字为 丈／文 且与参校本不同的格仅 1 个——08:40:3:20b（match_solo 放 文，cov 0.9969，参校本 丈）；新组复核会把它降审，其余 656 格不动。
- 上线：默认缺省 `generic_flow_names` 含 zw；史記册配置若显式写了 group_flow，要加 zw（史記现无显式 group_flow，随缺省）。殿本等显式写全集的书不受影响。
- 没做按册留出 0 错的字形判法：丈文刻形差一点，史記目前样本（丈 3、文 12）不足训；本组只做「文意＋参校本同意」。

## 需点名才开（A31 2026-11-12，v0.7.11）

zw 放在 `registry.OPT_IN_GROUPS`，**不进 `GROUPS`、不进缺省 `group_flow`**：没在册配置 `group_flow` 里点名 zw 的书，产物逐字节不变（`GROUPS` 成员会改 `glyph_match` 弱命中、`glyph_rules`、`seed_admit.rare_ref_coord`，所以不放进去）。
要用的书：`group_flow` 写成「缺省名单＋`zw`」，如 `group_flow: [*generic_flow_names, zw]`（展开成显式列表）。
