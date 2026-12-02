# jys 己已巳（不同义）

<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->
> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 己已巳；类型 **不同义**（`near`）；归 `GROUPS`。
> 3b 看图方法 `handling.methods`：**—（不做字形区分）**；文意 开、宽高 关、action `evidence`、门槛 —。
> 第四步 group_flow 方法数组：`ctx`（combine=agree）。
> 处理方式备注：己已巳：Sheldon 11-27 定只做文意、不做任何字形区分；不配看图方法（cv #2024 给的 stroke_veto 对 jys 的证据去掉），目标值（CV4 11-28）
<!-- /登记表块 -->

## 字形差别
殿本 己 已 巳 基本同形（封口与否刻工不守），字形分不开。

## 怎么判
方法数组：`[ctx_rule → llm]`（注册在 `groups/registry.py` 的 `GROUPS`）。
- 复核与门：复核改字；弃权也降审；相邻成对 己巳；陪衬 巴
- 配置：`config/groups/jys/` 下 prompt.md rules.yaml；L2 表在中心库 `config/groups/l2/jys.json`

只按文意（sheldon 10-17：形近字组不看刻字像谁，一律按文意）。L1 规则含旧 `ji_yi_si_clf` 规则；弃权查 L2 表。相邻两格都在组里给「己巳」（干支）。已放行的格没有文意证据也降审（`review_abstain`），复核时文意给别的字直接改字（`review_fix`）。巴是库形陪衬。

**L2 表怎么建**（2026-10-24 起）：haiku 跑一遍（`research/m7/ctx/l2_make_book.py`，只收 conf=high），再用 Opus＋Sonnet 复核（`groups/l2_panel.py`、`research/m7/ctx/l2_panel_book.py`）：
- Opus 以 high 反对表里已给的字 → 否决（弃权）；
- haiku 不是 high 的格，Opus high 且 Sonnet 给同一个字（置信不限）、haiku 也没以 high 给过别的字 → 补字；
- 补字和否决的格都记下 Opus 的理由（`note`），作文意判断的备注。
复核口径放宽（Sonnet high＋Opus mid、三家 mid 一致）在金标上只有十来格难例，证据不够，没上。

**门槛**：金标（vol01–10 强真值 215 格）按册留出 0 错，给字 205/215。4 格争议金标 sheldon 10-24 定为「己」（`research/m7/ctx/l2_results/review_semantic_overrides.jsonl`），改前按旧金标是 2 错（vol03 两格）。

## 叠字护栏 `group_flow_pair_same_skip`（2026-12-02）
`FlowSpec.pair=("己","巳")`：读序紧挨的两格都进 jys → 一律前格己、后格巳（干支），不跑方法。叠字「不能已已」「己己」也被套成己巳（全唐文 001–060 共 6 处）。
书级开关 `group_flow_pair_same_skip`（缺省关）：两格进组前读到的字（3a 首位／整理本对位字／放行字）有一路相同就不套，走文意复核（弃权降审）。
副作用：真干支「己巳」若两格都读成同字（刻本混刻、整理本巳巳）也会降审，不会翻错；全唐文 001–060 里 3 处（016:43、041:192、043:158）。

## 试过的和负结果
- 首轮强真值 217 格：现行规则路 64% 给字全对；L1→L2（opus∧sonnet）95.9% 给字 1 错。改正金标后 L1→haiku 172/183 全对，Wilson 下界 0.978。
- Gemini 几乎不弃权、错的也标 high，不用。
- 《總目》校对本里己已巳互讹严重（「巳著」744 次），不能拿它挖规则。
- 2026-10-24 Opus（新版）单独 high：金标 194/215，错 1（vol03:109:6:5，争议格）。不能只信一个模型的 high：表里也有 haiku high 判错的（vol15:123:7:18「附入【己】見」haiku 判已），所以加了否决。
- 2026-10-24 **L1 规则册外回测**（规则是从 vol01–10 挖的，第一次拿 vol11–20 测）：vol04–20 共 8 格错，都是复核时把对的字改错。已改：
  - 前后都是天干（「卜乙丁【己】辛癸」）不判巳；
  - JI_PREV 删 律、由（「古律【已】亡」「艱苦之由【已】得」），加 恭（「恭【己】無爲」）；
  - 地支或「至」后接前／後（「自子至【巳】前」）不判已；
  - 「某字下脫／衍」（「悅己者容【己】下脫者字」）不判；
  - 「而◎」只在句末判「而已」（后面是 矣也乎哉耳焉、□ 或窗口尽头）。「爲十翼而【己】又翼孔子」「不杖衰而【己】與之無服」这类句子交给 L2。这一条与 sheldon 10-17 的意见（「而已」大多确定）有出入，2026-10-24 他已同意。
  - 改后册外 0 错。详见 dataset `char-groups/variant/jys/eval.md`。

## 人工数据
- 汇总（dataset `char-groups/labels/unified.jsonl`，2026-10-24 重建）：刻形 153、文意 104、切线 0、部件 0，其中中心库 153；多来源 32 条，其中来源之间结论不同（被更正过）8 条。
- 数据集 `jys/items.jsonl`（A_human 186／B_vision 40／C_weak 31）；复审页 `review/jys_*`、`ctx_r1/r2`；中心库人裁刻形。按文意口径的更正在 cv `research/m7/ctx/l2_results/review_semantic_overrides.jsonl`。
- 2026-10-24 本轮：dataset `char-groups/variant/jys/`，内容如下。
  - 批跑原件：Opus 1,356 格，Sonnet 221 格，haiku 106 格。
  - 新表 `l2/jys.json`。
  - 本线程的文意标注 70 条（`by=claude-a24-jys`）：回放里改了结论的格逐格读过上下文，写了依据。
- **争议金标 4 格**：原人裁作「已」，Opus、Sonnet、维基文库本都是「己」；sheldon 10-24 定为「己」：
  - vol03:109:6:5「諸儒之論及【?】論」：10-01 人裁判己，10-17 改判已；
  - vol09:187:8:11「上編甲之【?】」；
  - vol03:46:8:8「厚於治己而【?】無不修」；
  - vol02:86:7:20「同乎人而【?】不以富爲累」。

## 现状与待办
- 2026-10-24 本机 vol04–20 产物（各册版本不一，vol11–20 尚未按 10-24 修复重落）：出现 1379 格，放行率 83.5%，送审 227；进组流程 1359 格，组判率 83.9%；有人裁的已放行格 73，与人裁不一致 0。
- 2026-10-24 回放：现产物里 vol11–20 有 843 格进组。
  - 送审：现产物 191 格；用中心库现表重落是 90 格；用新规则＋新表是 **45** 格。
  - 给字错（参照：Opus high＋金标）：7 → 0。
  - vol04–10：送审 42 → 40，错 2 → 0。
- 剩下的 45 格大致三类：三个模型都没把握（约 25 格）；页首、页尾上下文太短（约 8 格）；整理本是组外字，如 邑、包、邕。
- 待办：
  - 上线时把中心库 `config/groups/l2/jys.json` 换成 dataset 的新表（要「推」），中心库这 4 格争议格的人裁仍作「已」，同一次改成「己」；登记在 `char-groups/待上线.md`；
  - 页首、页尾的格，建批时可以把相邻页的字接进窗口给模型看，表键不变；
  - 新书没有 L2 表，而「而◎」收窄后会多送审一些。
- 2026-10-25 vol21–50 首跑补表（A24「压低 vol21–50 形近字组送审」）：首跑 jys／ry／rm 送审大半是 L2 表缺格。给这 30 册的进组格补批跑
  haiku＋opus（ry、jys 再加 sonnet 复核分歧格），合进表（ver 加 `+v2150`，表内注记 `panel_vol21_50`）：
  haiku 与 opus 同字且都 high ＝ strong；其余新格须 opus 同字才给字，否则 `abstain:strong_dissent`；三家都判「其他」＝ `abstain:other`（日曰目联判用）。
  离线回放 vol21–50 三组送审 1,181 → 253（jys 678→77、ry 476→149、rm 27→27）；非 strong 的新放行 199 格逐条读过。
  新表与批跑原始结果在 dataset `char-groups/variant/{jys,ry}/l2/`（`vol21_50/`），上线随「推」替换中心库 `config/groups/l2/`。
