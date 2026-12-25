# Changelog

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号规矩见 `doc/版本号规矩.md`。
本文件记录**全部**版本（含 PATCH）；动代码的 PR 投 `dev`，在 `## [未发版]

- PATCH（CV4 12-25；不改产物，指纹无变化）：打包漏文件复查（GM2 提醒 manager wheel 漏 config）：cv 的资源包按 `git ls-files config models formats precleaned` 打，必需数据文件都在；新增测试 `tests/scripts/test_release_assets_complete.py` 锁住这份清单；读字对表时连 `config/` 目录都没有（只装了 wheel 没装资源包）原来悄悄当空表（异体拦、同义异体合并全失效），改为抛 FileNotFoundError 并提示装资源包（有 config/ 只缺这张表仍当空）。
- PATCH（CV4 12-25，QTW 看图 320 格转来；**指纹变更：char_decide、cell_state、group_decision 起过期**，已出 v0.1 的册不重跑；只收紧、无新开关／原因码）：seal 通道（`_review_lanes_pass`）遇「字只来自整理本坐标位置（`via=coord`、无逐字对位）、且本页 `align_ref.coord_conflict_ids` ≥20 格」不放，`evidence.lane_skip.why=coord_conflict_page`，格留待审。全唐文 104:106:8 四格纯章被写出「宜其窒惕」；扫全唐文 320 格＋殿本 38/43/18 册 324 格＋文渊阁 三国志 09/14/15、后汉书 01/02/03/10 无逐字对位章格，只拦这 4 格、其余 0 误拦。**不用**「无逐字对位就退」（殿本页 7／序页 ≥60 格看图是真字）与「库 diff＋cov<0.85」（殿本 13 格真字）。
- PATCH（12-25，用户令找长期方案；**指纹变更：无**，不改主切法、没有新开关）：新增 `seg/stroke_owner.py` 与 `scripts/read_alt_cells.py`。「一二三户音高畫」这类字隔白的横画、点归上字还是下字，改看「归过去两边还是不是字」：格数不变、各种归法认一遍，出整列备选表（`src: model:stroke-owner-v1`），第四步按整理本挑；`lost` 点收框时当渣扔掉的一横。脉经金标列对的格 524→531、无一列变少；数字与局限见 `doc/2-切字/笔画归属.md`。四书 cut-bench 未跑（中心库取不到）。
- PATCH（分层语料模型线 2026-12-24，EXE1 问出，随 v0.12.24；**指纹变更：无已发布步骤**，只动未发版的 `context_layered`）：新机器起跑前自动取回 4b 索引后，同一进程仍记着 `ctx_ngram@missing`；改成缺的时候不缓存。
- PATCH（分层语料模型线 2026-12-24，CV0 发版要求，随 v0.12.24；**指纹变更：char_decide、cell_state、group_decision 起过期**，与下两条同轮）：`char_decide.ctx_oppose` 暂时缺省关，等网站和 manager 认这个疑问码后再请用户打开；`context_layered` 照记意见。关着时定字结果不变。
- MINOR（分层语料模型线 2026-12-24，用户在决定卡上选「记录和拦错一起上」；**指纹变更：char_decide、cell_state、group_decision 起过期**（代码哈希＋新上游 `context_layered`；v0.12.21 里这三步本来就要过期，赶同一轮），缺省开）：第四步新增 4b `context_layered`，给登记形近字组的每一格记「同样的左右邻字，全库别的书里写哪个字、把握多大」；收尾新增风险遍 `ctx_oppose`，上下文把握 ≥0.99 选了同组另一字、且两字 3a 字形分差 ≤0.01 的放行格退回待审（只放→审、不改字、不动人裁）。70 册识别稿回放退回 84 格（每册约 1.2），看图真错 45、没错 33、存疑 6。新模型 `models/ctx_ngram_v1/index.npz`（47 MB，已传 R2，`guji model fetch` 自动取）。关法：书层 `context_layered.enabled: false` 或 `char_decide.ctx_oppose: false`。见 `doc/4-定字/上下文意见.md`。

## [0.12.33] - 2026-12-24

**指纹变更（对 v0.12.32）：column_geometry、row_segment、cell_shrink、column_gate（职名列不用网点斑块印；切点改选，北行日錄 27:8 一格）；glyph_match、glyph_near（3a 摘自证再按图摘）；char_decide、cell_state、group_decision（随 glyph_match 下游）起过期。** 官衔页／卷题页页型（juanti／guanxian）、column_grid 页型：border_detect、border_detect_gate、special_page 已登记 code_equiv（001 前 30 页、汉书05 17 页逐字节相同），点名页才重算，别的页不变。已出 v0.1 的册不重跑。分层语料模型线（`context_layered`）本版不带；#2929 进 v0.12.34。

- PATCH（CV2 12-24，**指纹变更：row_segment 起过期**；已出 v0.1 的册不重跑）：row_segment 职名列路径（`_run_roster` 的「落在印里的字丢掉」）不再用网点斑块印（seal_detect.halftone 的 crisp／density／无模板印）。v0.12.15 起 halftone 缺省开，脉经 6:5 一方淡印压着第 2 列整列职名字，网点印框 [227,2300,627,2800] 盖住整列，职名路径按框重叠≥0.5 丢格（25→20，缺「聞檢院上護」）；≤v0.12.14 没有这路印，职名页本就不靠它。只影响职名列路径，其它路径与网点印照旧。（曾试把 halftone 的大连通块占比上限 0.65→0.6：6:5 为 0.633 可挡，但全上古文 001 p44 的真印也在 0.6–0.65 间被挡，放弃。）
- PATCH（CV1 12-24，开关清理·合并①，CV0 定等 v0.12.21 发后合；指纹逐位不变，不让产物过期）：退役 `border_detect_gate.expected_cols`（全库 1,340 册都没设，None＝取书级 `expected_cols`），闸只读页表或书级；写了值会报错，指纹里补回原值 None（`core/retired_params.py` always）。`retired_check` 本机 4 个工作区 174 册 5046 步次 params_hash 不同 0 处。`expected_cols_pages` 各步各存一份的统一要碰 `core/book.py`／CV2 的列几何与闸，不在本 PR。
- PATCH（CV2 2026-12-24；**指纹变更：column_geometry、row_segment、cell_shrink、column_gate 起过期**，只有命中的切点产物会变，已出 v0.1 的册不重跑）：第二步切字，上字的点脚不再被划给下面的「一」。直线格线本来没压到墨、上下有一格只有一道矮横（墨高 ≤0.3 格）时，扩池来的折线若让这格不再是矮横、所在白缝又比直线的窄，就不换（U-Net 常把「寒」的两点分给下面的「一」）。不加开关。修 v0.12.31 已知变差的北行日錄 27:8。对比 v0.12.31（到 cell_shrink 的格名、类型、字框、折线）：北行日錄 54 页只变 27:8 一列；纳兰词 57 页、三国志 05 与后汉书 05 会走到这条规则的 17＋21 页逐格不变。纳兰词 5:7、67:8、67:9 与北行日錄 33:19 是格线本身落进字里，不归这条规则，用整列钉。
- PATCH（CV3 12-24，CV0 定，随 v0.12.33；**指纹变更：glyph_match 起过期**，对所有书缺省开）：3a 摘自证除按 u／格号外**再按图摘**——相似度前 5 里归一图与本格近乎逐像素相同（整图相等或差异像素 ≤1%）的**机器／AI 来的**刻例（`glyph_signals.origin_of` ∈ auto／ai）也摘掉，错绑到别格的刻例不再给图所属的格自证；用户点过的同图刻例不摘（日志与 `GUJI_IMG_SELF_DUMP` 列出，给 GM2 改绑）。回放对照 `GUJI_IMG_SELF=0` 关（仅对照）。脉经册 2 78 页 1.5 万格、殿本册 01 10 页 1,547 格 char_decide 0 格不同。
- PATCH（GM2／CV1 12-24；指纹逐位不变，已登记 code_equiv）：页型 `juanti`（卷题页）、`guanxian`（官衔页）与 `column_grid`（#2882）：`page_kinds`→`border_detect_gate` 点名按正文出字，`detectors/special_page` 探测器（官衔页三种形态：双叶拼／衔名叶／书名叶）、`guanxian_layout` 自动列窗、书名叶逐字框 `title_leaf_boxes`；`juanti_pages`／`guanxian_pages` 登记为按页参数，点名的页才过期重算（GUJI-872）。`ops/page_kinds_migrate.py` 的 `KIND_SINCE` 对应 None 改 "0.12.33"。

## [0.12.32] - 2026-12-24

**指纹变更（对 v0.12.31）：char_decide、cell_state、group_decision 起过期（五对同属 near 的登记异体进异体拦，只含放行字是 賓賔 宫宮 塡填 宼寇 候𠉀 之一、库首位是另一形的格；㸔看 被𬒳 踳蹖 进异体拦）；已出 v0.1 的册不重跑。** 分层语料模型线（`context_layered`）、页型 juanti／guanxian（d455251f3，border_detect 指纹变且未登记 code_equiv）本版不带。

- PATCH（CV4 12-24，CV0 定、CV3 登的 V 行；**指纹变更：char_decide、cell_state、group_decision 起过期**（`check_fp_change` 实测；已出 v0.1 的册不重跑），只含放行字是 賓賔 宫宮 塡填 宼寇 候𠉀 之一、库首位是另一形的格，各套多退待审 ≤0.04%、只退不放）：这五对 V 行同属 near 组，`is_variant_pair` 按设计 near 优先、异体拦看不到；新增白名单 `NEAR_VARIANT_HOLD_PAIRS` 与 `is_variant_hold_pair`，只给 `_variant_tie_pass`、`variant_partners`（异体拦各路）用，`is_variant_pair` 总规则不动、五对都不在码位归一表里。
- PATCH（CV3 12-24，#2924；语料登记文件）：登记表来源 8——`variants.pairkind.tsv` 的 V 行进 v2.json 候选（以前只当证据），㸔看、被𬒳、踳蹖 三对生效进异体拦；登记 彙彚、卽即；`tests/groups/test_pair_kind.py` 加「登记表只增不减」。各套重放（CV4）只退不放，最高 0.0024%。
- PATCH（CV3 12-24，#2928；不动产物）：`scripts/build_pair_kind.py --check` 改为只读、重写不丢表里已有的行；`variants.pairkind.tsv` 补 帔被、休庥（C，never_group 里有）。
- PATCH（形近字组线 12-24；缺省关、产物逐字节同、名单空，不放任何格）：`seed_admit.pair_clf_admit`——异体字对分类器按「字对×书」过关清单放行待审格的接法；缺清单拒跑；code_equiv 已登记。

## [0.12.31] - 2026-12-24

**指纹变更（对 v0.12.30）：column_geometry、row_segment、cell_shrink、column_gate 起过期（只有格距小于 110px 的书产物会变）；align_ref、char_decide、cell_state、group_decision 起过期（所有册：`small_box` 闸、原／厡 登记）。`ref2_fill_gaps` 缺省开只影响配了备用参校本的书。已出 v0.1 的册不因此重跑。**

- PATCH（CV4 12-24；用户 12-24 13:44 PST 定默认打开；**指纹变更：align_ref、cell_state、group_decision、char_decide、decide_gate 等 align_ref 下游，只含册配置里配了备用参校本的书（朱楓林集、脉经）；其余书无**）：`align_ref.ref2_fill_gaps` 缺省改**开**（备用参校本补空，见 12-24 PATCH 行）；没有备用参校本的书参数哈希不变，已出 v0.1 的册不重跑；写 false 可关。
- PATCH（CV4 12-24，CV0 20:26Z 要求；**指纹变更：align_ref 起过期**，只含放行字有 原／厡 的格，影响面见下，按册重跑才生效）：登记 原／厡 为同义异体（pairkind V＋登记表 shape_pairs 单对组，hydzd、twedu 两家字典）。防脉经册6 6:41:2:15b「原」在 ref2_fill_gaps 缺省开（#2914）后漏放。影响面：三国志2册、后汉书2册、汉书1册、史記2册现行包放行格重放 `_variant_tie_pass`，新增退审 0 格（厡 在各书字形库刻例 0 枚，书文里 原 共占各书约 0.04–0.06% 的格，是上界）。另：#2915 登的 133 对里有 23 对不在登记表 v2 的候选字对里（隙隟 駢騈 壻婿 恥耻 䧏降 烽𤇺 袒𥘵 暴𭧂 激𰜹 棘𣗥 裕𥙿 夔虁 笑𥬒 氣𰚾 休𫹎 旨𭥍 仇𬽦 畝𤱔 滿𫞜 䪺頓 誔誕 㭑株 冝宜），`is_variant_pair`／`variant_partners` 看不到、异体拦不生效（含 宜／冝），一并补进 shape_pairs 单对组；賓賔 宫宮 塡填 宼寇 候𠉀 五对同属 near 组，按「near 优先」设计仍不算异体，没动。
- PATCH（CV4 12-24，CV2 过小格盘点转来；**指纹变更：char_decide、cell_state、group_decision 起过期**，无新开关／疑问码）：`small_box` 闸——已放行格、框高相对**本列车道中位数**过小（frame_line：高<0.12 且宽≥0.6 页框宽中位；speck：高<0.25 且宽<0.25；sliver：高<0.35）→ 退回待审，疑问码 `seg_defect`＋`small_box`、`evidence.seg_kind=frame_residue`；放行字是一二三且整理本字同字的不判，非汉字不判，用户级人裁钉不动。不用页 period（题名列整列挤小会整列判碎），**相邻对 pair（CV2 12-24 并入）**：同车道相邻槽号两格各 ≤0.85 中位、合占 ≤1.3 中位＝一字劈两格（康熙 04:91:3「爲」），保险三道：车道矮格占 ≥20%（格高不匀）不判、一横的字（宽高比 ≥2 且 ≥本车道中位 1.5 倍）不进对、两格放行字都与整理本同字且是两个不同字不判（史記「三」「等」分两格是对的）；split_pair 不并（命中多为本来就矮的上／大／夫／八）。恒开、不分书。回放（19 册 57.7 万放行格）76 格转待审，加 pair 后 17 册本机回放多 1 格（康熙 04:91:3:23a「爲」）、另 023:57:12:10 1 格，其中全上古 61、康熙 03／04 共 5（含「二」被劈）、三国志 7、汉书 3；汉书 12／40／41、三国志 09／14／15、脉经 2／3、全唐文 105／024、史記 03 零命中；看图精确率约 9 成。
- PATCH（CV2 2026-12-24；**指纹变更：column_geometry、row_segment、cell_shrink、column_gate 起过期**，格距 ≥110px 的册产物逐字节不变，已出 v0.1 的册不重跑）：两字相碰时折线缝的走廊半宽（窄 ±20、宽 ±40、引导 ±45）按格距缩放。这三个数是按字高约 110px 的刻本标定的死像素，纳兰词格距只有 48px，缝会走进下一个字的身子（字框一高一矮）。格距小于 110px 时乘「格距 ÷ 110」，不加开关。
  - 已知变差（发版时比切线）：纳兰词 57 页 17 列变好、3 列变差（格线本身偏的列）；北行日錄抽 8 页 1 格变好（車／轍）、1 格变差（第 27 页第 8 列「寒／一」，寒的下点被分给「一」）；康熙字典 16 页（含夹注页）、朱楓林集册1 6 页无可见变化。变差处交 CV2 看下方是「一」这类矮字的缝能否改走直线，进下一版。纳兰词重切后先看那 3 列，需要就补钉。
- PATCH（CV4 12-24；语料登记文件，指纹影响随 `check_fp_change`）：`never_group` 加 帔／被、庥／休（释义不同，防经同义异体行连成一组）。（#2917）
- PATCH（CV2 2026-12-24，CV0 定，撤销 #2912；**指纹变更：column_band、cut_gate 起过期**，已出 v0.1 的册不因此重跑）：撤掉 v0.12.27 起的 `side_cut` 浮线判据，回到 v0.12.25 的切法。#2912 先后带出两处副作用：①朱楓林集册2 第 9 列整字被判夹注 a 半格（v0.12.27／28 里 7 页 27 格；文字带仍是整窗，字偏窗口一侧被當成單行小注）；②修它的 #2918 把文字带收窄后，三国志14 的 84:9（8 格高度缩小、「日」char→empty）与 55:4（整列槽号 −1，页级量随带宽变）又出变化。三国志14／12、868 副本固定 v0.12.25 不受影响。朱楓林集册2 第 9 列等粗边框列改用整列钉，浮线样本进考题；重做时要比到 cell_shrink 的格名、sub、type、槽号。
- PATCH（人裁读口，#2919）：用户点过的字（含字卡种子）不再被后来的 AI 钉改成同义异体的另一形。

## [0.12.30] - 2026-12-24

**指纹变更（对 v0.12.29）：column_band、cut_gate 起过期（回到 v0.12.25 的切法与指纹）。v0.12.27–v0.12.29 跑的候选包用本版重跑，不拿旧包换。已出 v0.1 的册不重跑。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（CV4 12-24；语料登记文件，指纹无变化）：`never_group` 加 帔／被、庥／休（释义不同，防经同义异体行连成一组）。（#2917）
- PATCH（CV2 2026-12-24，CV0 定，撤销 #2912；**指纹变更：column_band、cut_gate 起过期**，已出 v0.1 的册不因此重跑）：撤掉 v0.12.27 起的 `side_cut` 浮线判据，回到 v0.12.25 的切法。#2912 先后带出两处副作用：①朱楓林集册2 第 9 列整字被判夹注 a 半格（v0.12.27／28 里 7 页 27 格；文字带仍是整窗，字偏窗口一侧被當成單行小注）；②修它的 #2918 把文字带收窄后，三国志14 的 84:9（8 格高度缩小、「日」char→empty）与 55:4（整列槽号 −1，页级量随带宽变）又出变化。三国志14／12、868 副本固定 v0.12.25 不受影响。朱楓林集册2 第 9 列等粗边框列改用整列钉，浮线样本进考题；重做时要比到 cell_shrink 的格名、sub、type、槽号。

## [0.12.29] - 2026-12-24

**指纹变更（对 v0.12.28）：align_ref、char_decide、cell_state、group_decision 起过期（所有册）。同义异体登记让各套书放行格多退待审 ≤0.05%。已出 v0.1 的册不重跑。** 脉经册6 重放从本版起。分层语料模型线（`context_layered`）本版不带。

- PATCH（CV3／CV4 12-24，CV0 定；**指纹变更：align_ref、char_decide、cell_state、group_decision 起过期（所有册）**；实际多退待审各套书 ≤0.05%）：同义异体登记批 133 行进 `variants.pairkind.tsv`（冝／宜、棃／梨、襃／褒等；不含 厡／原、即／𭅺；隐／隱 行未登，但经 隐–隠–隱 仍算异体），重建 `near_groups/v2.json`；V 对改用并查集合并（一字多伙伴不再互相盖掉）。（#2915）

## [0.12.28] - 2026-12-24

**指纹变更（对 v0.12.27）：align_ref、char_decide、cell_state、group_decision 起过期（代码变，所有册）；实际产物只变配了备用参校本的书（朱楓林集、脉经）：备用本补来的字遇异体伴字退待审，#2910 朱楓林集册2 p35 由放行回待审 16 格。`ref2_fill_gaps` 缺省关。已出 v0.1 的册不重跑。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（CV4 12-24，朱楓林集册2 p62:4：主参校本整句缺、备用本有；**指纹变更：无**——新参数 `ref2_fill_gaps` 缺省关，不进参数哈希）：`align_ref` 新增 `ref2_fill_gaps`：主参校本整页锚上了，但有格没有对位字时，用备用参校本重锚本页、只给这些格补字（`AlignRec.src="ref2"`）；备用本整页要锚上且两本在共有格上同字率 ≥0.9。只多给参校字，放行照旧要库证据；另：备用参校本补来的字（src=ref2）经 match_ref 放行时，字有登记异体伴字（吳／吴、既／旣）一律退待审（variant_tie，只收紧，挂在 ref_conv_hold 下，不进参数哈希）。

## [0.12.27] - 2026-12-24

**指纹变更（对 v0.12.26）：column_band、cut_gate、align_ref、char_decide、cell_state、group_decision 起过期（代码变，所有册）；实际产物只变有浮线边列、配了备用参校本、或有字卡种子被打回过的地方。已出 v0.1 的册不因此重跑。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（EXE1 12-24，CV0 审；**指纹变更：char_decide、cell_state、group_decision 起过期（代码哈希，所有册）**；产物实际只变有字卡种子被打回过的格，现有包里只朱楓林集 32 格）：字卡页点过的种子（`provenance="seed"`）不再被影子闸、字组、异体／简体并列、整理本分歧等「字对不对」的遍打回待审；框／切分类闸与 AI 压种子不变。（#2911）
- PATCH（CV2 12-24，朱楓林集册2 对位漏 15 列的边列框线；**指纹变更：column_band 起各步过期（side_cut.py 是代码依赖）；已出 v0.1 的册不因此重跑**）：`seg/side_cut.py` 的框线判据 `side_rule_inner_edge` 原只认贴窗口缘的框线，窗口比别列宽、粗版框离缘 45–65px 时线被当字留下、框进字框（册2 第 9 列字框宽 140 对 100）；现在缘上没线时，若白边后陡起一条峰值≥0.6 的粗线（宽≤列宽 15%）就按框线切。不加开关、不加参数；册2 的 11 列字框宽恢复，其余书逐列比对只变去浮线的列（见 PR）。
- PATCH（CV4 12-24，朱楓林集册2 p35：OCR 稿漏半叶、第二本参校本 SimpleLits 有；**指纹变更：align_ref、char_decide、cell_state、group_decision 起过期，只含册里配了备用参校本（`references[1:]` 非 `use: fill`）的册——目前朱楓林集、脉经；单本参校册逐字节不变**，不加书级开关、各书缺省生效）：主参校本整页 8-gram 锚不上（没页钉位、低票／合并／邻页兜底都没救回）时，按 `references` 顺序换下一本重锚，采信闸不变，另要 equal 字≥载体串 50%；产出 `AlignRec.src="ref2"`、`anchor_via="ref2"`，备用本的字同转繁字位一样不能单独定字形（要库首位同意才放，`ref_simplified` via=ref2）。验证：朱楓林集册2 80 页只 p35 变、两本都锚上的 78 页字一致率≥0.907；脉经册1／册6 两本都锚上 86 页一致率≥0.76，锚错页（册1 p11，equal 0.17）被闸挡掉。详见 ai-team CV4/备用参校本重锚-1224/

## [0.12.26] - 2026-12-24

**指纹变更（对 v0.12.25）：只有写了 `faint_binarize` 的册整册过期；没写的册指纹不变。** 分层语料模型线（`context_layered`）本版不带。

- MINOR（CV1 12-24，CV0 定、CV2 审；**指纹变更：没写 `faint_binarize` 的册无；写了的册整册过期**（`ctx.raw_page` 读图变了，border_detect 起全部步骤），目标下一版（CV0 定 v0.12.26））：新册配置 `faint_binarize: [页号…]`／`faint_binarize_thr`（缺省 185）：点名页（如全上古文 023 的 29 页灰度淡印图，淡墨落在灰度 128–200，按 <128 算墨时字被判空）在 `raw_page` 读图（旋转后）按灰度<阈值转黑白，只换读进来的图、页图文件不动；没写的册和没点名的页产物逐字节不变（名单空时指纹无此键），写了 `ink` 的册不能再写它（报错）；写错格式（非列表、非整数元素、页号<1）一律报错不静默变空。`utils/faint_ink.py` 的像素判法只是扫描工具，不在读图时自动用。

## [0.12.25] - 2026-12-24

**写了两点列线（`vline_overrides` 里 `[x_top, x_bottom]`）的册要钉 cv v0.12.25 以上，旧版读到会参数校验报错。** 分层语料模型线（`context_layered`）本版不带。

**指纹变更（对 v0.12.24）：cell_shrink、align_ref、char_decide、cell_state、group_decision 起过期。**

- PATCH（CV2 12-24，CV0 定 B：#2903 之后 title_bar 再收一笔；**指纹变更：cell_shrink 起过期**，不加开关）：`cell_shrink` 里 title_bar 命中（單行小注整格只剩书名框上沿形的扁块）不再记空：留框、仍记 char，打旗 `scratch_suspect` 进待审（不再打 `scratch_only`，该旗不再产出）。起因：全上古 024:108:6:2 是「三」的末笔，与书名框上沿同形，被置空丢字。真书名框上沿留框后由整理本对位／人裁兜底。全库 title_bar 命中数见 PR 说明。
- MINOR（CV1 12-24，CV0 定；**指纹变更：无**，已登 code_equiv，001 前 30 页 border_detect 逐字节相同，目标 v0.12.25）：`border_detect.vline_overrides` 的元素可写成 `[x_top, x_bottom]`（x 从页右缘量，y 取本页上、下版框线 `top.y_at(0)`／`bottom.y_at(0)`），斜率由两点直接算、不借邻线；单个数写法逐位不变、可混用。起因：漏列页旧线倾斜本来就错，借斜率会让下半列偏三十多像素（全上古 023:17）。**旧版 cv 读到两点写法会参数校验报错（拒读，不会读错）**，写了两点的册配置要钉 cv ≥ 带这项的版。
- PATCH（CV4 12-24，CV0 审 #2899 提的：`circle_sub_line` 重建夹注段时把整理本行中间的空位压掉；**指纹变更：align_ref 起过期（与 #2899 同在 v0.12.24 内，没有新增的过期）**，无新开关）：夹注段里有圈号时，整理本 a／b 两行原来按「非空字」重排，没圈号的那一行（或圈号行自己）中间若有空位，后面的字会往前挪一格、a/b 两行错开；现在只去尾部补位、中间空位原样保留（`_row_keep_gaps`），字位数核对连中间空位一起算。解析器（光盘版、逐列本、`left_solo_line` 压平）产不出行中间有空位的夹注，汉书 8 册（15/26/38/40/41/42/45/46）进圈号补位的约 1670 个夹注段中间空位 0 段，汉书 41、45 对位逐页逐字节不变（217/143 页），所以只是加固；单测 2 条（旧代码下失败）。
- PATCH（CV2 12-24，CV0 定：#2902 之后 scratch_empty 再收一笔；**指纹变更：cell_shrink、cell_traits 起过期**，不加开关）：细长竖条（整格／夹注半格）一律不再记空，命中就留框（char）、打旗 `scratch_suspect` 进待审，去掉 #2902「一道直线记空」的例外（界栏线与字的残笔分不干净）；`scratch_only` 只剩单行小注整格书名框上沿（title_bar）一条路径，全上古 024:108:6:2「三」末笔走的就是这条（实跑确认），不在本改动内，title_bar 要不要同样改由 CV0 定。
- PATCH（CV2 12-24，CV0 定「blank_column_bars 缺省关」；**指纹变更：row_segment 起过期**（代码哈希，CI fp-change 实测 a4ffb06d→2068a6ed；缺省关不进 dump，`params_hash` 与此前缺省开逐位相同，参数哈希没变）；**行为变更：整列判空的条件回到不去竖条**，出过 v0.1 的册只标过期、不重跑）：`row_segment.blank_column_bars` 缺省 True→False。归因（同 cv 8962bfc、整册到 row_segment、8 册×基线／关）：开着丢真孤字 5 处（新唐书12 164:5「數」、133:3「燄」，脉经5 58:11「不」，汉书 38:59:2「谷」，全唐文 009「戶」），关掉多出的假框 20 个（后汉书02 6、三国志13 7、新唐书12 4、脉经5 1、史記42 4，全是列线／版框残墨），旧包验证它们都被 cell_shrink／定字拦下、不进书文。要重认的册不必再写 false；要开的册书层写 true。等全唐文046、全上古文023 的 bars-off 结果再合。
- PATCH（CV4 12-24，脉经 5:34:9；**指纹变更：char_decide、cell_state、group_decision 三步起过期（seed_admit_altcut 代码）**，没有新开关、没有新参数）：备选切法选列（`_pick_alt_cols`）的「墨高变异」门槛在备选整列明显更好时放宽。起因：人钉框的备选格表（脉经 YOLO 备选）开了 `cell_shrink.manual_ink_fit`（12-03 起缺省开）后框贴墨、各格框高差变大，墨高变异系数比旧框高，5:34:9 备选 0.154 对主切 0.114×1.2 被否，整列退回主切法（把夹注「一作」并成一格），读字错位、20 多格不放行；旧包第 34 页是 cv 0.10.35 产的（没有 manual_ink_fit），所以新包看着「变了」。新规：备选待审比主切少 ≥2、背书不少、冲突不多、对上整理本的字（`align_op=equal`）不少时，倍数 1.2→1.5（`ALT_CV_RATIO_STRONG`，仍受 0.35 绝对上限），其余列照旧 1.2。回放：脉经 5 全 58 页（旧包上游＋现行贴墨框）52 页有备选候选列，只有 5:34:9 一列改选，5 格（以嚏一痛作）回到旧包的字；脉经 2 前 44 页（另一批人钉框备选列）只有 2:16:7 改选（列头「其廣德大爲」不再排到列尾，「舊顛」回到「在巔」），汉书 38 129 页、三国志 01 100 页逐格不变。试过「改量备选格表原始框高」，比现状差（旧包选了的列被拒 2 列对 1 列、58 列结论变），没采用。
- PATCH（CV4 12-24，CV0 定：scratch_suspect 带标放行一律送审；**指纹变更：char_decide、cell_state、group_decision 起过期**（`seed_admit_cell_state`／`admit_gate` 代码），没有新开关、没有新参数、没有新疑问码）：cell_shrink 自 v0.12.24 起把细长竖条留框并打旗 `scratch_suspect`（备选列读 `alt_columns` 里同位置的旗），但放行闸原来不读它，带旗的框可能被直接放行。现在已放行、带旗的格（用户裁定的人裁钉 `evidence.pin_level=human` 除外，AI 钉／级别缺失的不豁免）退回待审，疑问码 `seg_defect`＋`scratch_suspect`、`evidence.seg_kind=frame_residue`。恒开、不分书。冻结包里没有该旗（汉书 41／脉经 2 回放 0 格翻转）。
- PATCH（CV4 12-24，CV0 令：合框扫 A1 档「一框吞两字」；**指纹变更：同上，char_decide、cell_state、group_decision 起过期**，无新开关／疑问码）：`tall_box` 闸——已放行格、`cell_type=char`、框高 ≥1.5×本列（去首末格、≥5 格）中位数且 ≥1.12×前侧或后侧各 3 格的中位数（任一侧矮就算）、整理本字空（`align_ref` 文字对位与坐标对位都没有）→ 退回待审，疑问码 `seg_defect`＋`tall_box`、`evidence.seg_kind=merged`；用户级人裁钉不动。和原 `seg_box_check` 的 `tall`（>1.6×页 period，不看整理本，缺省关）并存：后者在 A1 放行格上只拦 7/18，且史記卷首大字题会误中，本闸按整理本字空收紧。恒开、不分书。回放（A1 放行格，各册现行包）：脉经 2/3/4/5/6 共 56 格拦 54（漏 2：一格该包不是高框，一格框高比 1.4979 差 0.002），三国志 01 的 10 格拦 8（漏的 2 格是列首连着的高框）；汉书 38／40／41／45、史記 03 共约 13.5 万放行格 0 翻转；全上古文 001（31,837 放行格）翻转 4（看图都是卷题页大字题里的单字，误拦）。

## [0.12.24] - 2026-12-24

**指纹变更（对 v0.12.23）：row_segment、cell_shrink、cell_traits、glyph_candidate_late、align_ref、char_decide、cell_state、group_decision 起过期。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（CV4 12-24，#2899；**指纹变更：align_ref 起过期**）：夹注一行圈号一行字时整理本在圈号位补空位，后一格的字不再落到圈上（汉书 41:10:6 差一格）。随 `coord_circle_ext`，无新开关。

- PATCH（CV2 12-24，CV0 定：#2902 之后 scratch_empty 再收一笔；**指纹变更：cell_shrink、cell_traits 起过期**，不加开关）：细长竖条（整格／夹注半格）一律不再记空，命中就留框（char）、打旗 `scratch_suspect` 进待审，去掉 #2902「一道直线记空」的例外（界栏线与字的残笔分不干净）；`scratch_only` 只剩单行小注整格书名框上沿（title_bar）一条路径，全上古 024:108:6:2「三」末笔走的就是这条（实跑确认），不在本改动内，title_bar 要不要同样改由 CV0 定。
- PATCH（CV2 12-24，CV0 定「blank_column_bars 缺省关」；**指纹变更：row_segment 起过期**（代码哈希，CI fp-change 实测 a4ffb06d→2068a6ed；缺省关不进 dump，`params_hash` 与此前缺省开逐位相同，参数哈希没变）；**行为变更：整列判空的条件回到不去竖条**，出过 v0.1 的册只标过期、不重跑）：`row_segment.blank_column_bars` 缺省 True→False。归因（同 cv 8962bfc、整册到 row_segment、8 册×基线／关）：开着丢真孤字 5 处（新唐书12 164:5「數」、133:3「燄」，脉经5 58:11「不」，汉书 38:59:2「谷」，全唐文 009「戶」），关掉多出的假框 20 个（后汉书02 6、三国志13 7、新唐书12 4、脉经5 1、史記42 4，全是列线／版框残墨），旧包验证它们都被 cell_shrink／定字拦下、不进书文。要重认的册不必再写 false；要开的册书层写 true。等全唐文046、全上古文023 的 bars-off 结果再合。
- PATCH（CV4 12-24，脉经 5:34:9；**指纹变更：char_decide、cell_state、group_decision 三步起过期（seed_admit_altcut 代码）**，没有新开关、没有新参数）：备选切法选列（`_pick_alt_cols`）的「墨高变异」门槛在备选整列明显更好时放宽。起因：人钉框的备选格表（脉经 YOLO 备选）开了 `cell_shrink.manual_ink_fit`（12-03 起缺省开）后框贴墨、各格框高差变大，墨高变异系数比旧框高，5:34:9 备选 0.154 对主切 0.114×1.2 被否，整列退回主切法（把夹注「一作」并成一格），读字错位、20 多格不放行；旧包第 34 页是 cv 0.10.35 产的（没有 manual_ink_fit），所以新包看着「变了」。新规：备选待审比主切少 ≥2、背书不少、冲突不多、对上整理本的字（`align_op=equal`）不少时，倍数 1.2→1.5（`ALT_CV_RATIO_STRONG`，仍受 0.35 绝对上限），其余列照旧 1.2。回放：脉经 5 全 58 页（旧包上游＋现行贴墨框）52 页有备选候选列，只有 5:34:9 一列改选，5 格（以嚏一痛作）回到旧包的字；脉经 2 前 44 页（另一批人钉框备选列）只有 2:16:7 改选（列头「其廣德大爲」不再排到列尾，「舊顛」回到「在巔」），汉书 38 129 页、三国志 01 100 页逐格不变。试过「改量备选格表原始框高」，比现状差（旧包选了的列被拒 2 列对 1 列、58 列结论变），没采用。
- PATCH（CV4 12-24，MBJ D-MBJ1 朱楓林集册 2 判停「整列没对上」；**指纹变更：align_ref 起过期**，排 v0.12.23，CV0 切版）：`align_ref.gap_hint` 页首／页尾缺口也给参校字提示。原先只给「两个实锚之间」的等长缺口，页边整列（右缘第 1 列、左缘末列）读成乱字时两头都没有锚，整列没有对位字、落 seg_page_unaligned 判停；现在页首缺口载体格数＝窗口首锚前字数、页尾缺口载体格数＝最后一个锚到参校块（语料一行）末的字数才给（`window_block_ends` 用 `ref_lines` 行界；锚正好收在行末时取下一行，对应末列单列成一行的页），只写 `ref_hint`＋`cell_ref_kind=gap`，不写 `chars`、不单独放行，待审原因按 ref_gap（参校有字、没对进链）、不再报 S01／S02。无新开关。页首尾位置只有一侧锚，不如两锚之间稳：机器字≠提示字、且库首位分≥0.94 的页首尾格不给提示（`EDGE_CONF_MAX`，机器有高把握时信机器；册 2 真错放 6 格库首位分都≤0.93）。回放：朱楓林集册 2 新增提示 214 格／21 页（原判停名单 16 页中 12 页页边列现在都有参校提示；但其中 10 页的页边列框宽异常——列宽中位/他列 p6 0.54、p42 0.61、p56 0.48 框只罩半个字，p3/5/9/34/39/51/55/70 为 1.33–1.48 框含边线——是 CV2 的切分缺陷，提示只是不再让它们落 S01 判停之外多给一个点校候选，不修切分；只有 p19、p69 是纯对位问题；p5、p20 是边列漏切一格、p60 只是列内 4 格 replace，交 CV2），原自动放行转待审 6 格（看图 3 格确是错放：議→義、勿→余、磯→幾；另 3 格切框含边线）、没有任何格因新提示变成放行；汉书 38 册 15 格／5 页、三国志 01 册 26 格／7 页、康熙 03 册 1 格／1 页、全上古文 001 册 0 格，三册里原已放行的格（17 格）都与提示一致、一格不转待审，全量测试通过。
- PATCH（CV1／CV0 12-24；**指纹变更：无**，缺省开不进 dump）：`border_detect.head_raise_notch` 从退役常量恢复成参数，缺省仍开，书层／页层写 false 可关。起因：汉书 47:20 上框被它下移压到列首字。
- PATCH（CV2 12-24，v0.12.17 起缺省开的 `cell_shrink.scratch_empty` 判据收紧，**不加开关**；**指纹变更：cell_shrink、cell_traits 起过期**）：细长竖条不再一律记空。只有「一道直线」（墨 ≥92% 落在一条竖带里、外接框宽 ≤2.2 笔粗、逐行宽最大 ≤2.05 倍中位）才记空、旗 `scratch_only`（界栏线、点线）；带分叉／撇／点的留框（char）、打旗 `scratch_suspect`，经 `cell_traits`（blank 0.6）和 `instance_quality` 疑似层进待审。起因：脉経 2:23:5:12b「中」左半（竖＋腰撇＋点）v0.12.17 起被判划痕置空。正例：868 范围 180 页 v0.12.23 命中 13 格里 11 格界栏线／点线仍置空，3 格转待审；全上古 024 八页 39 格里 8 格字笔（大字拆半格的竖笔）转待审。title_bar（單行小注整格书名框上沿）不动。
- PATCH（CV0 12-24；**指纹变更：无**，缺省开不进 dump）：`border_detect.bottom_lock_reslope` 从退役常量恢复成参数，缺省仍开，写 false 可关。起因：开关两臂对照里新唐书 12:156 开着下框线被拧斜（没丢字）。
- PATCH（CV3 12-24，3c `font_rerank` 加 `font_rerank_keep_top1`，缺省关；**指纹变更：glyph_candidate_late 起过期**（代码哈希：按需步的沿用键表加了本键；缺省关时产物不变）；`glyph_candidate` 无变更，缺省关时不进指纹，`code_equiv` 汉书01、朱楓林集1 各 6 页 glyph_candidate 逐字节同）：开着时 `font_rerank` 重排不动原首位，只重排其余，且分不超过原首位原分；用于消掉 `font_rerank=max` 唯一的代价（首位被换掉）。bench `read-3c-cands` 认 `font_rerank_keep_top1`。
- PATCH（CV3 12-24，开关清理批 4；**指纹变更：无**，`check_fp_change` 0 步变，退役键补回原值 true、全库 1365 册 × 39510 步次 params_hash 0 差）：`glyph_match.exclude_self`（恒摘自己）、`batch_knn`（恒整页合批）退役成常量，登记在 `core/retired_params.py`；册配置写 true 照常读（丢掉），写别的值报错。`code_equiv`：汉书01、朱楓林集1 各 6 页逐字节同。
- PATCH（CV2 12-24，开关清理·切字第七批，**指纹变更：无**——缺省开本来不进 dump，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv（刻本全唐文 053＋抄本后汉书 05 各 20 页）；CV0 同意）：`cut_gate.jiazhu_lone`／`jiazhu_lone_roster` 收成固定开（代码常量），退役键 2 个；写 false 的配置或运行覆盖会报错「这个键已退役，删掉这一行即可」（全库各册写的都是 true、近 7000 单交单没有带它的）。
- PATCH（CV2 12-24，开关清理·切字第六批，**指纹变更：无**——缺省 360 本来不进 dump、`head_extend_rev` 一直带，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv（刻本全唐文 053＋抄本后汉书 05 各 20 页）；WYG 同意）：`column_warp.head_extend` 收成代码常量 `HEAD_EXTEND = 360.0`，退役键 1 个（`core/retired_params.py`，写 360 照读、写别的值报错）。
- PATCH（CV0 12-23，开关清理·定字第一批；**指纹变更：有，align_ref 起过期（代码哈希），合前按逐字节比对结果登 code_equiv**）：align_ref 八个固定开的开关退役并删掉关的分支：agree_as_unsure、alt_more、coord_neighbor、coord_ref_hint、edge_noref、gap_hint、gap_noref、lib_gate。书层写 true 照读不报错，写 false 报错（core/retired_params.py）。
- PATCH（CV4 12-24，CV0 定排 **v0.12.22**，不进 v0.12.21；全唐文 27 册 `lane_end` 拦了 89 格「一」，其中 53 格是夹注 a／b 半格列首「一作…」的真「一」；**指纹变更：char_decide、cell_state、group_decision 起过期（代码哈希：`seed_admit_cell_state` 的一横扁条闸）；没有新开关**）：`flat_bar` 的 `lane_end`（列首／列尾格 h/mh<0.15）对**夹注半格（sub=a／b）且有整理本字**的格不再判；主列照拦，thin／narrow／long_bar／thick_bar 不动，整理本读失败时仍按 lane_end 拦。回放：新旧代码对比全库当前 ★ 包（全唐文 27、后汉书 32、汉书 53、史記 19 册＋全上古文 001／023／024，汉书 0 变），拦截只少不多（新增拦 0），放开的 58 格（全唐文 50、全上古文 6、后汉书 1、史記 1）1 倍原图逐格看过全是真「一」；全上古文 001 框渣 24 格拦截不变；CV2 提的汉书 3 个窄横条（23:4:7:3b、35:115:8:19b、35:11:2:19a）本来被 thin／narrow 拦，仍拦。同时登记主列 2 格真错（全唐文 094:112:9:19、060:92:9:19 印章上边框）已交书线。测试：`tests/decide/test_flat_bar.py`。证据：ai-team `domain/CV/CV4/一横放行回放-1224/`。
- PATCH（CV4 12-24，CV0／协调者定排 **v0.12.22**；**指纹变更：char_decide、cell_state、group_decision 起过期（代码哈希：`seed_admit_cell_state` 的扁条闸）；没有新开关**，并进 `flat_bar_veto`）：扁条闸加竖条判据 `vbar`——放行字是 十／卜、非人裁、字框宽高比 <0.3（只剩一竖）→ 退待审（疑问码 `flat_bar`，`evidence.flat_bar=["vbar"]`）。全库当前★包只读回放 42 格：必拦 11 格里 10 格拦住（1 格人裁不动）；其余 31 格逐格 1 倍原图看过（23＋6＋2＝31），23 格是别字一笔／版框线／墨渣（真错），6 格字对框只包竖画、退审一次，2 格拿不准。上、丶、亅、丨不动。测试 `tests/decide/test_vbar.py`；明细 `doc/4-定字/扁条闸.md`、ai-team `domain/CV/CV4/竖条判据-1224/`。
- PATCH（同义异体守卫 PR #2893 c5296067e，12-24，随 **v0.12.24**；**指纹变更：char_decide、cell_state、group_decision 起过期**（`check_fp_change` c5296067e~1→c5296067e：default、keben 版式都是这三步）；没有新开关）：`char_decide.variant_tie_gap` 缺省改 1.0——放行字＝整理本字≠库首位、互为异体、库没判 same 的格一律退待审（疑问 `variant_tie`），所有通道；书层 `follow_ref`／`ref_carved_pairs`／codepoints 同码对豁免，出过 v0.1 的册不重跑。（CHANGELOG 条目 12-24 CV4 补记：原提交只在提交说明写了「随 v0.12.24」，漏登这一行。）
- PATCH（CV0 12-24；**指纹变更：无**，只动 `eval/`）：`read-3a-e2e` 多记一项「错 same·全部格」。原「same 错格／精度」不含 hard_pair 与体检标记格，史記 near_shape 回放因此漏报 1 格新错（汇总 0→0）。
- PATCH（CV0 12-23；**指纹变更：无**，只动 `eval/`）：`read-final` 的 `--params` 只收它真读的键（`glyph_analyzer.topk`、`glyph_candidate.topk／fam_top／fam_after`）；`enabled`、`font_rerank` 等传了两臂会一样，现在直接 failed。

## [0.12.23] - 2026-12-24

- **范围**：只收切分修复（协调者定）。守卫 #2893、font_rerank #2892、#2895、竖条闸、revgate、开关清理、context_layered 排 v0.12.24。
- **指纹变更（对 v0.12.22）：cell_shrink、cell_traits 起过期**；版框、列、格不过期。
- PATCH（CV2 12-24，#2897）：列尾夹注格被 `layout_char` 放行后，拆 a/b 不再套「半格孤『一』」放行名单（名单为空会把两半都跳过、退成整格空框＋`lost_patch`，字丢；例三国志 14:112:3:21a/b）。
- PATCH（CV1／CV0 12-24，#2896；**指纹变更：无**）：`border_detect.head_raise_notch` 从退役常量恢复成参数，缺省仍开，书层／页层写 false 可关（汉书 47:20 上框被它下移压到列首字）。

## [0.12.22] - 2026-12-24

- **指纹变更（对 v0.12.21）：只有 border_detect 起过期**（row_segment 的修复登记为等价）。
- **发版要注意**：
  - **不要用本版批量重切或重认已出版的书**（丢框三处开关的全字格扫描还没出来）。
  - 023：书层写 `params.border_detect.bend_outlier_px: 0`，与升版本同一次提交；钉的 cv 低于 0.12.22 的册不能写（旧版抛 RetiredParamError）。
  - 汉书 47 册 p20 天头字：册配置写 `hline_hints: {20: {top: 140}}`。
- **已知问题**：汉书 36:62:2、38:59:2 仍会丢框（v0.12.21 起已有），用整列钉补；001 的 74 页要书层 `vline_overrides`。

- PATCH（CV2 12-24，修 v0.12.17 起的回归：脉经 2:69、3:18 整页 `ValueError: grid_bounds 要 21 条格线，给了 22`；**指纹变更：row_segment 起，代码哈希；产物仅在原来整页失败的列上变（原来出不了结果），其余逐字节不变，待 CV0 定是否登 code_equiv**）：`boundary_net_mixed` 缺省开（9acb93a70）后，字间判官在试切结果上挪线，试切格线比 `n_body+n_raised+1` 多（夹注拆格等）时原样当 `grid_bounds` 重切而抛错；现在条数对不上就不挪线（`row_segment._bnet_bounds_fit`，＝v0.12.16 缺省关时的结果）。不加开关。
- PATCH（12-24，CV1，**版面**，**指纹变更：border_detect 起过期**，仅 column_grid 书实际变）：①`border_detect.col_ink_recenter` 缺省改回 0（关；写 0.07 才开）；②离群折线护栏 `bend_outlier_px` 从退役常量恢复成参数（缺省 36 开，不进 dump；缺省 dump 与 v0.12.20 相比只少 col_ink_recenter_rev），只在全上古文 023 册层写 0 关（008、020 的线靠它，不写套书层）。原因：v0.12.17 起缺省开的重定和 v0.12.20 的护栏在全上古文 023 的 20 个重定页里让 17 页夹注大减、p10 首列、p55 末列整列丢（重定把边列收窄成版心；护栏把夹注列的线退回直线位），两处都关与 v0.12.16 逐项相同（CV2 四臂表，ai-team domain/CV/A22/全上古文023重定20页三臂对照-1224/）。脈經 5:46 等靠护栏的书不变（脈經 01/1/5 册 yaml 各写 `column_grid: true`（册层），汉书 52 册、全上古文也是，所以不按网格书一刀切）。023 p4 原线被出口闸拒，要书线钉线；001 p74 若退步同样钉线。

## [0.12.21] - 2026-12-23

- **组成**：rc＝dev cb0de1154 再摘 1cf80f70c、5c1f43fbd、82e4961e0、a98823117、4b846add6、5e4bf8ca0、74aedca9a。不带 context_layered（07927e590）与 v0.12.22 的开关清理等。底库 b47（与 b46 逐文件相同）。中心库 rev 3459505（GM2 补标 420 条之后；刻例在中心库表里，跑单读现值，这个号是本版验收用的刻例快照）。
- **指纹变更（对 v0.12.20）：glyph_match、glyph_near、char_decide、cell_state、group_decision、border_detect_gate、decide_gate 起过期**；另有开着 `col_ink_recenter`／`row_segment` 相关项，见各条。
- **升级要做的**：
  - 钉底库的书改钉 b47（否则 CorpusDrift）；执行机配 guji-manager ≥0.8.129（字块缓存按书分目录；待核 0 字页写结果不再失败）。
  - **从旧包换版一律带 `--force`**（旧包没记图摘要，只改图的改动仍可能整页沿用旧结果）。
  - 全上古文、史記、殿本重切前，先在现行 main 包上 `guji uid anchor-fill <册> --ai --write` 补框并推库。
- **已知问题**：**夹注多的书先别用 v0.12.17–21 从切分起重跑**（v0.12.17 的 `col_ink_recenter` 缺省 0.07 与 `bend_outlier_px` 护栏会切坏部分夹注，例：全上古文 023:10）。修复排下一个 PATCH。
- **已知问题（发版后补记）**：脉经册 2、册 3 用 v0.12.17 起的版本从切分起重跑，有页整页报错（`row_segment`：grid_bounds 格线条数不对，例册 2 p69、3:18）；等 v0.12.22。

- PATCH（CV0 12-23，CV2 报；**指纹变更：无**；随 v0.12.21）：只改图的重算——上游记着图摘要、下游旧条目没记的页判过期重算。此前按「未知」跳过，旧包换版不带 `--force` 时会整页沿用旧结果（全唐文 020 抽 30 页有 22 页不同、定字差 20 格）。上游图本身没重写过的页仍按旧样跳过，所以**从旧包换版一律带 `--force`**。
- PATCH（CV0 12-23；**指纹变更：无**；随 v0.12.21）：图像缓存——带页戳读时没戳的图不认、当场重算（本实例自己刚写的照认）；清整页缓存时连这页的戳一起摘。执行机多张单共用缓存根、按册号分目录，单被杀或页失败留下的别书字图原先会被当本书的读走。
- PATCH（CV0 12-23；**指纹变更：有，char_decide、decide_gate 起过期**；没有新开关）：无框的 **AI 钉**（level=ai）不再拿图兜底——没有 u 时只剩旧格号，同号现格多半是邻字、图像又像会误判通过（全上古文 001–003 认错 12 格）。比不了的回待审（绑定行 `why=ai_no_image`，裁于现行切分之后的照旧按号用）。补过 `~u` 抄件的无框无 u AI 原件整条不再用（绑定表与 `human_chars` 都跳过），同一裁定只按 `~u` 生效（抄件的 u 在账里查不到、本页没账时也回待审，不按抄来的旧格号比图）。人裁（含会员票）与带框的钉不变。测试：tests/feedback/test_ai_pin_no_image_fallback.py。
- PATCH（CV0 12-24，CV2 报；**指纹变更：无**（`check_fp_change` 为准）；随 v0.12.21）：格级复用（glyph_match、rare_candidates）要求字块图摘要两边都记着且相同，旧基底没记摘要的页整页重算——框没动、只清了界行的格不再照搬旧识字结果。`--force`／任务单缺省本来就不复用。
- PATCH（证据计分线 12-23，PR #2870，CV0 发版前补记；**指纹变更：有，从识字起过期**，以 `check_fp_change` 为准；随 v0.12.21）：①A8：库刻例 `evidence.level=ai` 的不当人裁（人裁通道、共识计数、近形决胜、借库、铁证匹配器），`level` 缺失照旧按人裁；②来源事件真撤掉的刻例不当人裁（页表 rev 不符、格号迁移一类 stale 仍算）；③影子升档：AI 判或已撤刻例不能放行，但按旧口径会升 same 的格照查 stages 路由、`open_set`、`guard_pairs`，只拦不放；④`align`／`match`／`context` 老刻例来路标签归 `auto`（只改标签）；⑤收尾闸 `pair_clf_opposite`（B14，缺省开）：库首位替换了整理本字，而 3b 终判档与整理本同指另一形 → 退审。
- PATCH（CV0 12-23，协调者定；**指纹变更：无**，只动 `eval/`）：`guji bench run` 收到这个 bench 用不上或不认识的 `--params` 键直接 `failed`，不再静默忽略（以前两臂会一样、看着像「无差」）。每个 bench 在 `BenchSpec.params` 声明自己认的键，缺省不收。
- 修：并行 worker 同时判到一页字块缓存过期时一起删图，后删的 `FileNotFoundError`、整页记失败（`products/cache.py`；v0.12.20 同样代码）。
- PATCH（CV1 12-24，CV0 定 v0.12.21；**指纹变更：border_detect 起过期**，只对开着 `col_ink_recenter`（缺省开）的册，`INK_CENTER_REV` 6→7，出过 v0.1 的册不重跑）：`seg.ink_center` 给重定加护栏——重定前内界行沿线「有墨」占比（中位数）≥ `COVER_OK_MIN`＝0.45（旧线本来就贴着真界行，哪怕中段有断口）就整页不重定，不按书开关。缺陷例脈經 1:36（界行中段 40–55% 断口，重定把 11 条内界行整体挪 26–40px 离开真界行，沿线墨覆盖 0.64→0.16；v0.12.17 缺省开 0.07 起）。影响面：本机脈經 01 册 66 页只有 p36 一页受影响（恢复）；全上古文 023 要重定的 19 页（重定前该值 ≤0.34）护栏后与原重定逐位同、收益全在；全上古文 003 前 60 页、CV2 抽样 390 页本就 0 变（护栏只会少动不会多动）。
- PATCH（CV4 12-23，全上古文 008／020 换包核对：`ref_lib`／`context` 放库里的异体字、整理本才是刻的字——霍→靃、眾→衆、壽→夀、隱→隠、歷→厯，两册能判的 20 格全错；**指纹变更：有，char_decide、cell_state、group_decision 起过期（代码哈希），无新开关**）：放行字≠整理本字、两字语义同（异体）、库判不是 same，且通道是 `ref_lib` 或 `context` → 退待审，疑问码 `ref_lib_variant_unsure`（待审原因并进 `ref_lib_variant` 那组异体原因，补放通道 edge_pair／follow_ref 不放回，进 `_LANE_HARD`）。库判 same 的异体放行、match_ref／match_replace 放整理本字本身都不变。本机旧包（后汉书、汉书 4 册、康熙 03 04、脉经 6 册、三国志）同条件共 26 格／约 46 万放行。原先「可信双向边／margin 过线照放」的 4 条测试改成库判 same 才放，库判 unsure 的补了反例。测试：tests/decide/test_seed_admit_ref_lib_variant_unsure.py。
- PATCH（CV1 12-23，全唐文 062:189／024:154／032:68 三页卷末短页丢正文、全上古文 001–024 约 32 页同类；**指纹变更：border_detect_gate 起过期（页型判定变了，随 v0.12.21，CV0 定；出过 v0.1 的册不整册重跑，用页级补跑）**；没有新开关）：`border_detect_gate` 页型判 label／cover 时，原先只在「完整等宽栏格且每条界行从上到下一半行有墨」才救回按正文走；只有 2–3 列字的短页界行淡而断，过不了这道覆盖门槛，整页被跳过、字全丢。加一条判据 `_long_rule_grid`：探出的竖线（列数仍须等于版式列数）里，原图上附近有 ≥ 版框高×0.2 竖向连续墨段的 ≥6 条，或 ≥0.1 倍的 ≥10 条，就按正文走，flag `page_type_grid`（文字注明是长竖线救回）。书签、书衣、职名页是一条竖长带，数不到这么多条；插值补的线、框线残留在原图上没有墨段，不算数。验证：正例 21 页（全上古文 18＋全唐文 3）全救回，反例 93 页（后汉书 37 label、脈經 35、三国志 19、全上古文 2，看图核过书签／书衣／职名）只多放行 3 页，都是有界行没字的空栏框页或卷题页（按「有界行＝正文」放行无害）；真跑闸：全唐文 062:189、024:154、全上古文 003:51/67、023:156 由 label 改判 body 并过闸。受影响页（会改判）：全唐文 062:189／024:154／032:68、全上古文 001–024 约 32 页、朱楓林集 2:80；离线另有会放行的空栏框页脈經 1:36、全上古文 007:93（放行无害）、三国志 06:176（真卷题页，本来就被 `_full_grid` 救回）；全上古文 001:15 数到 5 条、不放行。**其余页产物逐字节不变，只显示指纹过期；出过 v0.1 的册不整册重跑。** 阈值余量很小（全唐文 032:68 刚好 6 条、全上古文 023:156 靠 0.1 档 12≥10），样本小，上新架构前用全库 label／cover 页再验。数据与脚本见 ai-team `domain/CV/A21/短页判label-1223/`。
- PATCH（CV0 12-23，GM4 提、用户在决定卡上选「照 12-05 落字」；**指纹变更：无**（`check_fp_change` 为准）；随 v0.12.21）：网站「切坏」一类票带的字怎么算（`core.voters.seg_vote_char`，与 manager d4cc48a8 同口径）：页面默认给的字（`pick_src` machine／preselect）不算；用户本人点选的（cand／alt／custom／symbol）照落，与页面现字不同也落；别人的票、没有 `pick_src` 的旧票仍按「与现字不同不落」。本人＝本人匿名号或票上角色 admin；取代 f24571a43 的口径。同格仍取最新的裁定。
- PATCH（CV3 12-24，汉书圆圈标「宋」的刻例拿走识字首位；**指纹变更：glyph_match、char_decide、decide_gate 起过期**（`seeding` 在 `seed_admit` 的 code_deps 里；glyph_match 因 `db_fingerprint` 并入标记集合而变），与 cv3/self-cell-by-u 同版）：3a 建匹配器时跳过准入证据 `evidence.gold_pending=true` 的刻例（金标待更正：字或图有疑、等人重看；人裁事件和准入行留着，去标记即恢复）。限制：借库装载不装别书 admissions，借进来的别书刻例打标无效；标记集合并进 `db_fingerprint`（有标记时追加 `|gp=`，无标记逐位不变），无标记的库 `db_fingerprint` 值不变。
- PATCH（CV2 12-23，全上古文 001 目录页「西漢文紀二十四卷」的「二」「三」被切成 2–3 个单横格、每格读成「一」；**指纹变更：row_segment 起过期（代码哈希，`impl/keben/roster_segment` 在 row_segment 的 code_deps 里，check_fp_change 逐版式确认：default／keben／free／print／plain 都变，wenben 不变）——所有不走 `seg_impl: wenben` 的册（全上古文、全唐文、殿本、康熙、脉经、纳兰词等，不管有没有职名页）row_segment 起都过期，史記、汉书、后汉书、三国志（文渊阁组，独立副本）不变；出过 v0.1 的册只是显示过期、不重跑；产物逐字节不变的页不改；没有新开关**）：职名页分支 `_merge_frags` 原来只认上下碎块（间隙 < 0.35em），「二」两横间空 0.3–0.5em 并不上。新增横画带并字：两侧都是横画带（带高 ≤ 0.3em、宽 ≥ 0.4em）、间隙 < 0.6em、并后总高 ≤ 1.0em、最多 3 横才并；真「一一」「一二」相邻（横间隙 ≥ 0.7em）够不着。回放：全上古文 001 职名页 p22–41＋p28/29/31 共 31 处、004/012/003 共 28 处、康熙04 p7 1 处，合并后全部看图是真「二」「三」，没有误并，其余列逐格不变（阈值只靠全上古文加康熙一处回放撑着，真「一二」相邻样本仅 001:29:5 一处；考题：「二二」「二三」相邻新旧都并错；全唐文、殿本、脉经没做图上回放，打 rc 时各取一页含「二」「三」的职名页重切看图）。单测 `tests/impl/test_roster_segment.py` +4。文渊阁组的同型靠整理本的 `roster_frag_fix`，本改动不碰。
- PATCH（CV4 12-23，汉书圆圈 ○ 被字形库里圆圈「宋」刻例放成「宋」，A20 清单 247 格；**指纹变更：char_decide、cell_state、group_decision 起过期（随 v0.12.21，CV0 定；代码哈希：seed_admit 新增 `_ring_guard_pass` 与 `utils/symbol_guard` 进 code_deps）；没有新开关、恒开**）：定字收尾新增圈形守卫（紧跟 `symbol_shape`）：已放行、非人裁、放行字不在 `○〇◯口囗□日曰四` 的格，字块图判为圈（CV3 `utils/symbol_guard.classify_symbol`＝ring，断弧也算）时不再当字放行——整理本此位无字或是符号→改放 ○（通道 `symbol_shape`，`evidence.ring_guard.via` ref_empty／ref_symbol）；整理本字落在圆圈格而下一格（同列同半格）的最终字或库首位恰是它（参校错开一格）→改放 ○（ref_shift）；其余退待审（doubt `symbol`，hold）。不碰人裁、occluded／excluded 格；字块读不到只跳过。汉书 38–42 离线回放翻转 241 格（逐格看图全是圆圈或断弧；清单外 1 格 41:3:6:20b 圆圈放成劉），全唐文 024 整册 50155 格翻转 0。证据：ai-team domain/CV/CV4/圆圈检测-汉书-1223/。
- PATCH（CV0 12-23，CV2 报；**指纹变更：无**，新旧产物一页不过期）：只改图、数值不变的上游改动（如 `column_band.side_cut_keep_blobs`）原先传不到读图的下游。产图步（column_warp／column_crop／column_band／column_end／free_to_cells／cell_shrink／table_chars）现在把每页图的内容摘要记进 manifest，读图步记下读到的那份，两边都有且不同才判过期（「上游图变了」）；旧条目没记按未知、不过期，所以本版之前的产物遇到只改图的改动仍要 `--force`。缓存页戳与字块链指纹同时带上图摘要；格级复用在上游图变了时不复用。
- PATCH（CV0 12-23；**指纹变更：char_decide 起过期**；没有新开关）：定字时任何 AI 批次都不再压过人裁，包括原放行名单（`confirm-recheck-*`、`confirm-ya-*`、`r65-diff` 等）和 `payload.override_human`。口径：本人裁定＞已确认读者票＞AI；用户看过并批准的 AI 改字写 `level=human`，按时间取最新（`glyph_codepoint_unify` 照此记）。冷启动字卡种子不算对格的人裁，仍可被 AI 压。中心库新旧代码对照只变 28 格（全唐文 27、史記 02 册 1）。配 manager land-web 同改。出过 v0.1 的册不重跑。

## [0.12.20] - 2026-12-23

- **组成**：rc＝dev 04be1e9f，**撤回 f24571a43**（切分档票带字口径，仍等用户在 GM4 卡上点；dev 上保留）。底库 b46。配 manager ≥0.8.112。
- **指纹变更：cell_shrink、cell_traits、glyph_match、glyph_near、glyph_candidate、glyph_candidate_late、glyph_final、table_pre、char_decide、cell_state、group_decision 起过期**（对 v0.12.19；横画误剥修复、清边保顶横、开关清理、按需 3c 转正合计只过期一轮）。
- 开关清理：163 个退役键（`core/retired_params.py`，写了同值的配置照读、生效值不变）。
- PATCH（CV3 审、GM2 修；指纹 0 步变）：从中间步起跑、铺底包的单不再被底包预检误判「底包过期」整册拦下（`base_check` 切片含 from_step 之前全部步）。
- 已知局限：表格页「未触发」分支没有实跑覆盖（汉书10 table_pre 7 页 535 格两臂 0 差）。
- 已知问题（v0.12.17 起就有，本版未修）：`column_geometry.col_ink_recenter` 缺省 0.07（7cde98d25）会把个别本来对的竖线重定坏，已知脉经 1:36；9 册 390 页开关对照竖线零变化，字貫、殿本、史記15 等未量。护栏进 v0.12.21。
- 升级要做的：钉底库的书改钉 b46（否则 CorpusDrift）；配 guji-manager ≥0.8.112。
- PATCH（CV2 12-23，CV0 指出的缺口：模型切法换列时人打的「非字」「切坏」标记；**没有模型切法的册产物逐字节不变，登 code_equiv；没有新开关**）：①人判非字／图形／残损／认不出的格算进 `_human_lost` 护栏：换过去要有框重合 ≥0.5 的格带同一条裁定，「非字」另许新切法在那里不出字格；落不住的整列不换。②人标切坏／裁坏的格不挡换列（本来就是请重切的）；换后由 `model_marks_pass` 把标记接到相交最多的新格（没有相交的取最近的），送待审，`evidence.recut_mark` 记原格号、理由和人当时给的字；机器闸（`gate:`）标的随新框重判、不搬；框没变的照旧排除。③新切法的格只因格号相同挂上排除标记、框对不上的，放回待审（`evidence.mark_by_key_only`），免得好字被静默排除。④逐字对齐的页补两道只收紧的护栏（全上古文 008 重切 350 列、换 35 列，看图错 4 列，加后 4 列都不换、其余 31 列照换；020 换的 9 列照换）：已和整理本相合的有墨格，模型没盖住的不换（`model_dropped`，008:168:13 列尾「一」）；现行一字一格全对上、模型却多出没对上的格的不换（`model_loose`，008:72:1「府」劈两格、008:89:13 与 008:167:7 压着下版框）。⑤两份切的是同一批字（字格一样多、一对一框重合过半）就不换（`model_same`）：008 有 19 列只差边线几个像素，换过去框变了的格要重新退审，放行反而少 20 格；加后 008 只换 12 列。⑥④的「不许漏」再管夹在模型字格中间的有墨格，不管它对没对上整理本（框线渣只在列两端）：020:27:4 两行小注的头一对「引□」模型没出格、换过去就没人认了。
- PATCH（CV2 12-23，全上古文 020 换包核对时发现；**没有同时写两个键的册产物逐字节不变，登 code_equiv；没有新开关**）：册声明 `reference_profile: {default: text}` 时，`align_ref.anchor_neighbor`（锚不住的页借邻页外推）一直不生效：邻页只要声明了参照形态就跳过。改成只跳过无参照（`none`）的邻页。020:14 整页 230 字重新对上整理本。
- PATCH（CV0 12-23；**指纹变更：无**）：撤回 `block_detect.banxin_pick`／`banxin_grid_tol` 的退役（2847）：字貫册1 当天起整册写 `banxin_pick: grid`，删了会让该册跑不起来。参数和 grid 分支按原样恢复。
- MINOR（CV3 12-23，CV0 同意转正；**指纹变更：有**，从识字起过期，搭 v0.12.20；第三步产物 glyph_candidate／glyph_analyzer／glyph_final 不逐字节同、不登 code_equiv，第四步各步产物逐字节不变）：3c 按需触发转正——`glyph_candidate_late`、`glyph_final` 缺省开，全格 `glyph_candidate` 缺省关（二选一，预检拦）；备选列（定字挑中的备选切法）同样按需。四册（朱楓林集1、汉书10、三国志08、后汉书05）沙箱两臂 char_decide 放行／字／通道逐格全同。**`read_3c` 不删**（脉经 2–6 在用，MJ 核完 283 格 rare_ref 放行只错 1 格）；走哪条路由代码推出（`glyph_candidate.route_3c`，CV4 定的三条，按序）：①`glyph_analyzer` 关着→不跑按需、全格照书配置（史記／殿本／四庫總目 141 册现状不变）；②`read_3c` 开着→全格（脉经 2–6，参数与指纹不变）；③其余→按需，书配置旧的 `glyph_candidate.enabled`（全唐文 248 册、康熙 40 册等明写 true 的）当退役键，`font_rerank`／`ocr_fuse` 等算法键由按需步骤原样沿用。不用改任何册配置。出过 v0.1 的册不重跑。
- PATCH（CV2 12-23，列首列尾字的横画被当内框细线剥掉；**指纹变更：cell_shrink、cell_traits 起过期（代码哈希）；`bar_rules` 加了 `is_even_rule`，识字用到它的五步 glyph_match／glyph_near／glyph_candidate／glyph_candidate_late／table_pre 也随文件哈希再变一次（和 #2861 同版，识字只重跑一轮；`is_stroke_bar`、`strip_frame_debris` 都没改）；没有新开关**）：`jiazhu_strip_rules` 按「全页半格线位」剥线（`strip_jiazhu_half_line`、`strip_inner_frame_band`），线位只要两列对上就算，同页两列列首都是「不」「天」「百」就凑得出一道假线位，字的横画被抹（全上古文 020 整册剥 51 处、47 处是字画：「三」读成「二」、列尾「二」读成「一」还放行）。文渊阁组层早就开着，其余书 v0.12.17 起随缺省打开。改：认出的横条先问共用判据 `clustering/bar_rules`——线行（含线外）里还有字的墨（线自己的碎截、贴窗边的竖框不算），或 `is_stroke_bar` 说是字画，就不剥；粗细匀且断成三截以上、或离字身 ≥0.1 格高且两头不鼓的是框线（新增 `is_even_rule`），照剥。实测（整册逐处看图）：020 的 47 处字画全不剥；后汉书 16／22／24、史記 02（63 页）／42（20 页）、三国志 05（40 页）的真框线照剥，只 1 处（后汉书 16:51:4 列首，拐角墨块连着）留下。双行小字没按半格分开的格，横条整条在中缝一侧时只跟那一侧的字身比（康熙 03:14:7「一兩」的「兩」顶横）。`bar_rules` 补进 cell_shrink 的 `code_deps`。
- PATCH（CV2 12-23，列端框渣剥离再收紧；**指纹变更：cell_shrink 起过期（代码哈希），无新开关；`bar_rules` 在 glyph 五步的 code_deps 里，同批已过期**）：`bar_rules.is_stroke_bar` 加可选参数 `w_hi`（缺省 2.0，清边调用不变）；`strip_frame_debris` 传 `DEBRIS_STROKE_W_HI=3.0`。全上古文 020:47:6:1b「不」的顶横（53×12px，高 0.058 格高）被抹：「字身」是最大连通块，写本里常只是字的一段（这里是 23px 宽的竖画块），横条比它宽 2.3 倍，过不了 2.0 的宽度上限。放到 3.0 后顶横保留；贯穿图块两头的线仍剥。同批样本（后汉书08、三国志03、汉书02、史記01、康熙03 的最外格调用，共约 340 块真框渣）宽度上限放到 2.5／3.0／4.0／不限，被误留的真框渣 0 块，唯一翻转的是这条顶横。020:93:7:1 查过：`strip_frame_debris` 被调用但一块没抹（不是它造成的）。测试 tests/clustering/test_strip_debris_outermost.py 加 1 条。

- PATCH（CV3 12-23，清边护栏四「靠身顶横保留」写死、无开关；**指纹变更：glyph_match／glyph_near／glyph_candidate／glyph_candidate_late／table_pre 起过期（代码哈希，normalize.py、bar_rules.py 在其 code_deps）**，目标与 cell_shrink 过期的 v0.12.20 同版）：`normalize.remove_edge_specks` 规则 2 要删的上半部横线，若形状像字画（`bar_rules.is_stroke_bar`，h_min=0.02：与字身 x 重叠≥0.7、宽 0.4–2 倍字身、没有左右两头都碰边）且与字身的竖向缝≤3 笔宽，就保留（细顶横被当界行删，正→止、氏→氐、不→个、示→不的根）。缝上限由康熙 03（18 页）＋04（9 页）3a 实跑定：1.2 笔宽→3 笔宽多对 5 格、丢对 0，不限缝丢对 3。殿本、史記、全唐文、三国志约 1.8 万抽样字块 0 变化；库侧康熙约 135 条刻例图要重算（GM2 走 glyph_refresh）。无开关、不进参数。`bar_rules` 补进 glyph_match／glyph_near／glyph_candidate／glyph_candidate_late／table_pre 的 `code_deps`（normalize 惰性 import 它，改阈值要判过期），新增守卫 `tests/guards/test_normalize_bar_rules_deps.py`。
- PATCH（CV1 12-23，开关清理·「缺省值进指纹」一组第一部分，**指纹变更：无**——退役键按 `always` 登记，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv）：退役 `page_survey.ratio_high／ratio_low`（收成常量）、`invert_detect.min_flipped`（收成常量）、`border_detect.expected_cols／pitch_rescue／head_raise_fit／inner_pull`（固定原值）；全库 172 册 4988 步次 retired_check 0 差（含页级开关表）。同组的 seal_detect.min_peak／min_cover／min_score／stain_fit 与 border_detect_gate 5 个是测试／功能杠杆，暂留。
- PATCH（CV4 12-23，删开关第二批：context_decide 两个恒开布尔；**指纹变更：无**，已登 code_equiv）：`ContextDecideParams` 删 `agree_as_unsure`、`open_set_ref`（原缺省 true，1365 册没改过，取缺省时本就不进 dump），两个键进 `RETIRED`（never）；分支恒开，`optional_consumes_when` 去掉 align_ref 那条（本就恒读）。

- PATCH（CV4 12-23，删开关第一批：decide_gate；**指纹变更：仅 decide_gate 自己（只检测、无 Step 读它；已登 code_equiv：三国志01 11 页 char_decide＋decide_gate 逐字节同），产物不变**）：`DecideGateParams` 删 `shift_run_min`／`unanchored_min`／`rare_freq_max`／`partner_freq_min`（原值 3／3／5／20 改模块常量）、`check_group`（缺省关，G9 `group_without_4d` 检测连同 `gate_bench --group` 一并删）、`check_invariants`（缺省开，恒开）；六个键进 `RETIRED`，册里写原值照读、写别值报错，params_hash 全库 972 册 28113 步次 0 差（`scripts/retired_check.py`）。
- PATCH（CV4 12-23，删开关：symbol_coord_dup 固定为所有书的行为（CV0 同意）；**指纹变更：char_decide 起过期（随统一重跑／v0.12.20），改字格数：汉书 16/36/51/40 共 69 格待审→放行○，别格 0，康熙03、脉经1 全册 0**）：汉书 36–53 的「○宋祁曰」：圈是整理本没有的插入位，坐标兜底借了下一格的「宋」，圈号进 ref_final_diff 待审；`symbol_coord_dup` 删字段、恒开（老配置写 true 照读、写 false 报错，wenyuange@26 书层的 true 下一版去掉）。只影响 `symbol_ref_blank`／`symbol_shape` 两条通道看到的坐标表，它们仍要库首位○且 cov≥0.97／字块判形为圈。依据 ai-team domain/CV/CV4/汉书圈格错配-1223/。

- PATCH（CV1 12-23，开关清理·「缺省值进指纹」一组第一部分，**指纹变更：无**——退役键按 `always` 登记，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv）：退役 `page_survey.ratio_high／ratio_low`（收成常量）、`invert_detect.min_flipped`（收成常量）、`border_detect.expected_cols／pitch_rescue／head_raise_fit／inner_pull`（固定原值）；全库 172 册 4988 步次 retired_check 0 差（含页级开关表）。第二部分：`seal_detect.min_peak／min_cover／min_score` 收成常量，`border_detect_gate.bend_w80_max_gate／grid_overrides_skip／grid_line_cover／no_frame_skip` 固定原值；留 `stain_fit`（写本卷首污迹框贴墨点，汉书类适用）、`page_survey_block`（双叶横拼／多叶合扫书要拦才开）、`page_survey.whitelist`（人核确认的异常页白名单）。
- PATCH（CV4 12-23，分不开字对表；**书层 `char_decide.tie_pairs` 缺省空＝整条规则不生效、不进参数 dump／指纹，已登 code_equiv：空表两臂逐字节相同（#31223/31224 朱楓林集1、#31225/31226 康熙03）；没有新开关**）：证据计分新规则 `lib_tie_pair`（`admit_risks.tie_pair_pass`，RISKS 条目 HOLD，traced）：放行字＝整理本字＝库首位、库首位与次位是表里登记的一对（不分方向）、首位−次位（未取整）<0.02、通道看整理本的放行格退待审，疑问码 `lib_tie_pair`，`evidence.lib_tie_pair={pair,gap,ref,basis}`；人裁、种子格、excluded、已出版放行格不动。待审原因 V03（manager 0.8.112）。表由人登记（康熙只启用 㑹會），生成与判法见 ai-team `domain/CV/CV4/分不开字对表-1223/`。
- PATCH（CV1 12-23，开关清理第一批·seal_detect，**指纹变更：无**——缺省不进 dump、全库生效值＝缺省，产物逐字节同，已登 code_equiv）：`seal_detect` 退役 `halftone`（固定开，去分支）与 `big_seal_min_score／min_cover／width／top` 四个读了不用的阈值；登记在 `core/retired_params.py`（`never`）。`unified`（显式写 true 的书进指纹）、`big_seal` 别名、`stain_fit` 不动。
- PATCH（CV1 12-23，开关清理第一批，**指纹变更：无**——生效值全库＝缺省、缺省不进 dump，`border_detect` 产物逐字节同，已登 code_equiv）：`border_detect` 退役 13 个开关（grid_lattice_fallback、grid_text_fit、grid_pitch_auto、edge_text_wide、head_raise_notch、bottom_lock_reslope、edge_half_col、edge_half_first、top_snap_bar、head_raise_clip、vline_override_robust_slope、bend_outlier_px、bottom_open_edge）：开的固定为开，关着的（grid_pitch_auto、edge_half_first、`fix_edge_half_first`）连分支删，bend_outlier_px 成常量；登记在 `core/retired_params.py`（`never`）。
- PATCH（CV1 12-23，开关清理第一批，**指纹变更：无**——生效值全库＝缺省、缺省不进 dump，`border_detect` 产物逐字节同，已登 code_equiv）：`border_detect` 退役 12 个开关（grid_lattice_fallback、grid_text_fit、grid_pitch_auto、edge_text_wide、head_raise_notch、bottom_lock_reslope、edge_half_col、top_snap_bar、head_raise_clip、vline_override_robust_slope、bend_outlier_px、bottom_open_edge）：开的固定为开，关着的（grid_pitch_auto）连分支删，bend_outlier_px 成常量；登记在 `core/retired_params.py`（`never`）。
- PATCH（CV0 12-23，开关清理第一批；**指纹变更：无；产物不变，已登 code_equiv**）：`block_detect` 23 个全库 25 册没人改过的字段收成模块常量（`banxin_pick=grid` 分支删；`rectify`／`rectify_splits`／`frame_snap` 固定开），登退役键表。留 `banxin`、`banxin_max`。

- PATCH（CV2 12-23，列端框渣剥离误抹字的部件；**指纹变更：cell_shrink 起过期（代码哈希）；没有新开关**）：`extractor.strip_frame_debris` 三处改：①只对最外一格调用（列首格只看上沿、列尾格只看下沿、单格列两边；原来列首尾各两格、上下沿都看，倒数第二格的下沿是邻字）；②判据由「墨量≤120px（写死像素）或高≤0.05 格高」改为「**薄**：高 < `DEBRIS_THIN_H`（0.06 格高）」，与字身有缝、在格界外侧 0.18 格高带内的才剥；与字身 x 重叠≥0.7（分母取横条宽与字身宽的较小者，顶横比字身宽也算）、宽 0.4–2.0 倍字身宽、高≥0.04 格高（`h_min`，清边处由调用处传 0.02）、没有左右两头都碰到图块边（贯穿）的横条按字画留（新模块 `clustering/bar_rules.py`，CV3 的 `remove_edge_specks` 可共用）；③去掉 `DEBRIS_AREA`／`DEBRIS_H`。`inner_frame_only` 分支（`DEBRIS_LINE_REACH`／`DEBRIS_LINE_MAX_H`）语义不变，只加 side。依据：纳兰词 01:16:1:18「誌」口心、01:54:7:2／166:8:2「二」下横、01:119:5:6「舞」灬被抹（Qing 统计 736/28,861 格、159 页），重放这 4 页 24 处旧抹除全是字的部件（無的灬、悲的心、高的口、誌的口心），新规则 0 处；康熙03 抽样 12 页 89 处旧抹除，新规则留下 97% 被抹的墨量（言顶横、韻／七／讀的横、與的中点等 77/89 处部分获救）；史記01／后汉书08／三国志03／汉书02 共 124 处旧抹除，123 处是真框渣（≤0.07 格高的薄屑，新规则照剥），1 处误抹（汉书02 30:3「詣」言顶点）获救。已知代价：康熙八角书名框贴最外格的斜角碎块（高≥0.06 格高）现在留着，归 `cell_shrink.frame_strip` 管。测试 tests/clustering/test_strip_debris_outermost.py，tests/cut/test_frame_residue.py 一条随缺省更新（缺省也只剥薄片）。

- PATCH（CV4 12-23，3c 按需触发转正前置，CV0 定；**指纹变更：table_pre 起过期（代码哈希），只影响手动跑过 table_pre 的试点册（table_pre 不在任何缺省管线）；其余步指纹不变**）：①`table_pre` 按需 3c 的书（`glyph_candidate_late.enabled`）改读 `glyph_candidate_late`（c3）＋`glyph_final`（候选与分）；缺任一产物、或触发集合里的格没有 3c 记录，直接 ValueError，不再静默把 `glyph_candidate` 读不到当成「3c 首位≠收尾」给每个表格格打 C2；没触发的格 `c3={"ch": None, "not_triggered": True}`，不打 C2，`pass_v3`／`pass_v4` 一律 False；全格 3c 的书缺 `glyph_candidate` 同样报错。②`products/alt_view.ALT_OWN_KINDS` 加 `glyph_candidate_late`、`glyph_final`（备选列将来读到的是备选版，不是主切法同号 id 的记录；眼下没有备选列消费者，行为不变）。测试：tests/decide/test_table_pre.py 加 3 条、tests/products/test_alt_columns_read.py 加 1 条。

- PATCH（CV0 12-23，开关清理；**指纹变更：无**）：新增退役键表 `core/retired_params.py`：删掉的开关固定原值后，写同值的配置照读、写别值报错，`params_hash`／`param_parts` 按登记值补回退役键，逐位不变；读配置三处（合层、pipeline、页级开关表）都过校验。`scripts/retired_check.py` 逐册核对。表此刻为空时产物、指纹与旧版一致。
- PATCH（CV0 12-23；**指纹变更：无**，只报不改过闸结果）：页表版本闸丢掉、又没有别的行顶着的人裁不再不吭声。新模块 `core/dropped_rulings.py`；`guji-cv pipeline` 收尾打 `⚠ [dropped_rulings]`，跑批报告 `to_dict()["dropped_rulings"]`＝`{count, items}`（仅非空时出现），给出口质检看。
- PATCH（CV2 12-23，切字新架构第四步补坐标对位的书、加两道只收紧的护栏、模型列去掉格号错位护栏；**没有模型切法的册产物逐字节不变，已登 code_equiv；没有新开关**）：①后汉书这类整理本按行列位置对字的书，备选草稿只有坐标字、没有逐字对齐，模型切的备选列原来一列也换不了。现在这种页两份切法都改数「坐标字＝字形库首位候选」的格，其余规则不变（多的赢；一样多时没对上的格少的赢；再一样用像素算法；模型那份不到三分之一不换）。②坐标对位的页，现行有墨的字格，模型那份的字格合起来没盖住一半高度的，整列不换（`model_dropped`；整理本没有的字漏了不扣分，后汉书 22:133:7 列首「如」）。③现行已和整理本相合的两个字，模型并成一格的，整列不换（`model_swallowed`；全上古文 020:155:12 列尾「者一」，v0.12.18 会换错）。④格号错位护栏 `alt_slot_guard` 不再查模型切的备选列（CV4 12-23 定：模型列的 id 自洽，格号后挪正是现行列头多切或漏切；后汉书 22:223:1、全上古文 020:39:13 两列模型对却被剔），旧来源的备选照旧。⑤不分行参照（`ref_kind: text`）的页永远不按坐标字数。验证见 ai-team `domain/CV/A22/重新规划切分-1222/裁决换列-1222/坐标对位试算/` 与 `全上古020版框-1223/`。
- PATCH（CV0 12-23；**指纹变更：无**，只报不改过闸结果）：页表版本闸丢掉、又没有别的行顶着的人裁不再不吭声。新模块 `core/dropped_rulings.py`；`guji-cv pipeline` 收尾打 `⚠ [dropped_rulings]`，跑批报告 `to_dict()["dropped_rulings"]`＝`{count: 悬空条数, covered: 有顶替条数, items}`（两数都 0 时不出现），给出口质检看。
- PATCH（CV3 12-23；**指纹变更：无**——`glyph_candidate_late`／`glyph_final` 缺省关）：按需 3c 支持备选切法列：定字挑中的备选列（`PageAdmit.alt_cols`）里同规则触发的格进 `trigger.alt_ids`，用 `with_alt` 备选字块算 3c 写进 `PageCand.alt_columns`，`glyph_final` 对这些格用同一 `merge_cell` 重合；预检不再因 `row_segment.alt_cut` 拒按需 3c（该提示曾写成「警告」实为拒绝，12-23 先改成「拒绝」再随本条去掉）。单测用假上下文，没有真换备选列的册验过，两臂逐格对比待全上古文 008／020 换包（退出条件，期限 2027-01-06）。

- 底包预检（CV2 12-23，GM2 要；只读新函数，**不动步骤、不改指纹**）：`open_guji_cv/base_check.py` `stale_upstream(book, base_root, from_step, pages, check_size)` 与 `scripts/check_base_pack.py`；指纹比对复用 `Engine.status`，尺寸核用 `column_warp` 现算窗口＋`ColumnMapper` 对 `warped_size`（不渲染）。真包上试：全唐文 001 fix15-base 包相对现行 cv，p117 col1 354×4672→4761、p51:5 4736→4754 报出；用现行 cv 自己跑出的产物预检全新鲜（无误报）。接口见 doc/参考/跨板块接口.md 第十四节。
- PATCH（CV2 12-22，切字新架构第四步「两路结果、一处裁决」；**没有模型切法的册产物逐字节不变，已登 code_equiv；没有新开关**）：①`row_segment.alt_cuts` 表行带 `src: model:<版本>`（`guji seg model-cuts --alt-table` 出）时，那份备选列记 `origin: model`；不带的照旧。②定字挑备选列时，`origin: model` 的列只按「和整理本逐字相合多的赢；一样多时没对上的格少的赢；再一样用像素算法；模型那份相合不到三分之一不换」裁（`seed_admit_altcut._model_col_wins`），不走待审数、墨高、首格高那几道旧门槛；旧来源的备选照旧。验证：全上古文 001 与脉经 1 各 19 页真跑，43 列里换 30 列，与离线试算逐列一致。③同一处的三道护栏（只收紧，不是开关）：主切法的人裁格在模型那份里要有框重合 ≥0.5、同是人裁、同字的格，丢一个就整列不换；模型在现行判为空白的地方出了字格、或字格里没墨（沿用 `min_ink_ratio`），整列不换；换过的列里，框没变（重合 ≥0.85）且主切法也放行同字的格沿用原放行，框变了的格要有来源为人裁、不是本格自己的命中刻例（`glyph_signals.origin_of`），否则退回待审（`evidence.model_ref_only`，待审原因落 seg_defect 或 lib_unrecognized；三册 32 列里 69 格）。脉经 1:54:6、全上古文 002:81:6 两列原本会换错，已拦下。

- PATCH（CV2 12-22，切分合并版核对；**指纹变更：row_segment 起过期（代码哈希）**）：`row_segment.jiazhu_dense_rows`（雙行小注密排分行）退回**缺省关**，与 v0.12.15 相同；密排小注的书在书层写 `true`。dev 头开／关两臂：史記 42:93:4 夹注「神農／凡八」由 25 字格多切成 26、线压字；朱楓林集 01:9:6 刻工名由 17 格变 19 格。12-21 那批其余开关在这两本书上变坏 0：史記 cut-2d 0.9515→0.9627（好转来自 `boundary_net_mixed`），朱楓林集 cut-2d、cut-2e-frame 两臂相同。

- PATCH（CV2 12-22，切分合并版核对；**指纹变更：column_geometry 起过期（代码哈希）**）：`column_geometry.col_kind_relax`（版心兜底整宽路）退回**缺省关**，与 v0.12.15 相同；开写 `true`。反例：dev 头跑朱楓林集 cut-2d，01:76:1「之至謹奉箋稱賀以聞」（贴边、列宽 1.12 倍、9 字真正文）被判成版心，整列 0 格，关掉后 9 字全切出。全上古文 007 此前也因它误杀 94 列。三国志 03 135/151/167/197 这类整宽版心要认的，书层写 true。**说明（12-23 协调者定）：用户 12-21 决策卡选的是缺省开，本版因朱楓林集 01:76:1 整列丢 9 字暂缓（已发的 v0.12.12／15／16 也都是关，本版不新增影响）；CV1 查完其他书后，下一版改缺省开，只在出问题的书书层写 false。**


- PATCH（12-22，CV2，**指纹变更：column_band 起过期（side_cut_keep_blobs 回缺省关）、row_segment 起过期（夹注切割代价回关）**；v0.12.15 带出的 6d788f3 两项缺省开撤回）：①`column_band.side_cut_keep_blobs` 缺省改回 `False`（41f945647 曾改 True，不进参数 dump，值为关）；②`row_segment` 新键 `jiazhu_cut_cost`（缺省 0＝关，不进参数 dump；>0 即夹注沿竖缝分左右后叠连通块切割代价，权重 `cut_w`；原先 41f945647 无开关硬写 0.25），竖缝 `find_vertical_seam` 保留。依据：康熙03 整册三臂（v0.12.15 缺省／关 side_cut_keep_blobs／关 cut_cost，同上游，按字块归属拆分的切笔检查 `domain/CV/A22/切笔检查-康熙03-1222/cutcheck.py`）：side_cut_keep_blobs 开比关＝23:8（古文圭头两格线错位，「文」下半被切）、59:3:17a（「韻」顶被切）2 处变坏、45:3:24 1 处变好；cut_cost 开比关＝59:3 1 处变坏、49:1:22a/23a 1 处变好；后汉书09:50:2:20b「滅」（切线 2178→2251 落进字中白缝，框顶被削）也是它；后汉书09 1488 列、三国志03 1734 列只见这 1 例退步。关着＝v0.12.11 的切线。
- PATCH（CV4 12-23，用户 12-22「不区分简繁、按形近字组」；协调者要求转繁只用于对位）：**转繁出来的字要有字形这一路证据**。`references[].script` 开了转繁（缺省关，见上）的册，对位产物里被转繁转出来的字位标 `AlignRec.conv`（`label_page(conv_mask=…)` 按 1:1 逐位比转繁副本与原文，未转的册不落盘，旧产物逐字节不变）；新增 `seed_admit.ref_conv_hold`（缺省**开**，写 false 才进参数 dump）：标了 conv 的位，已放行、非人裁、放行字＝整理本字而字形库首位不是它、通道不是 `rare_ref` → 退回待审（doubt `ref_simplified`，R05，`evidence.ref_simplified.via=conv`）。`match_ref`（库首位同）、`rare_ref`（5-b 首位同）、`match_replace`／`group_flow` 取库形的格不受影响。未开转繁的册该开关不生效。全上古文 024 p30–90 实测：开转繁无闸 审→放 3159、放→审 102；带闸 审→放 3128、放→审 111，闸拦 40 格（其中转繁前本是待审 31）。**指纹变更：align_ref／cell_state／group_decision／char_decide 模块改动已登 code_equiv**（024 繁体本 10 页逐字节同，转繁缺省关时各册产物不变）。测试 tests/utils/test_ref_script.py。
- PATCH（CV2 12-22，row_segment 整列人钉护栏补漏；**新增参数 `manual_repage`（缺省 refuse，等于缺省不进 dump）；指纹变更：row_segment 起过期**）：汉书 23 p6、13 p33 拆页（中缝／外侧框扩边）后页图重裁，钉子记的页宽（`geom.page_w`）和现行页宽不同，钉子的页坐标和现行页图不在一个坐标系；换算把钉子平移约一列宽，又恰好落回同号列窗内，`ManualPinOffWindow` 判不出，人工裁定落到错字上（只打 `manual_cells_remapped` 旗）。现在：钉子 `page_w` ≠ 现行页宽，或钉子写入时的列窗与现行同号列窗在页坐标里列中线横向差超过 0.5 个列宽（1/4、1/2、3/4 高处取最大），一律拒切（`ManualPinRepaged`，是 `ManualPinOffWindow` 子类，报错列出 书:页:列与原因）；须按新页图迁钉（geom 平移到新图、列号改过去）。迁好的钉 `page_w` 与现行一致，照常过。要照旧换算：册配置 `row_segment.manual_repage: allow`。全量核：9 个工作区 2115 条有效钉，1698 条能与★main 列窗比（其余 417 条没记 geom，本来就拒），**1695 条照常通过、0 条误拦**，3 条被拦的（三国志 13:82:5、13:106:3，全上古 001:118:3）本来就是钉子与★main 列窗差一整列、旧护栏同样拦；汉书 23 p5／p6／p7、13 p33 的钉页宽（1926／1970／1922／1664）与新页宽（2124／1774／2118／1683）都对不上，全拦。
- **评测工具**：`cut_bench run` 改分批（每批 30 页，`GUJI_CUTBENCH_BATCH`）、pipeline 进程数封顶（min(4、核数、可用内存/1.5GB)，`GUJI_CUTBENCH_JOBS` 可指定）、子进程输出写 `<out>/logs/` 不留内存；此前 `--jobs` 缺省＝核数，多核执行机上整册并行吃满内存。脉经册1 59 页新旧产物逐页字节相同（仅 _manifest 时间戳不同），不动产线步骤。
- PATCH（12-23，CV1，**指纹变更：column_geometry 起过期（代码依赖）**，缺省关时产物同旧）：`col_kind_strip`（缺省关；12-23 当日由开改回，待黑口册补验）：`seg/col_kind.label_strip` 认「版心条当列」——最外两个列位（每侧）的列图里贯通粗黑条占宽≥0.1、抹条后字墨最长连续段<0.6 列高（只剩页码小字），认成版心（col_kind=banxin，拒因 non_body_column），不再切成「弹性 DP 无解」。全上古文 023 十列（p15/33/35/51/123/125/141/147/149/153）、001 两列（p137/175）无解→版心条；023 贴黑口条的真正文列（p23:1、28:13、22:5、47:1、52:1）与脈經册 1（68 页）、全唐文 002（60 页）、全上古文 003（28 页）0 新增误中；p15 第 4 列因页级周期少算假列 41→42 格。条整个落在窗外的（023 p167:13、173:13）不认。测试 tests/seg/test_label_strip.py。

- PATCH（CV2 12-22，row_segment `_layout_cuts` 页坐标锚；**指纹变更：row_segment 起过期（代码哈希）；表行不带 `cuts_page` 时行为与旧代码逐位相同，所以对没补字段的表（现在所有表）产物不变**）：长期计划第五节「页坐标顶锚」的实现，替换 cfed15a0d 的抬头列特例（不并存）。格位表行可选带 `cuts_page`（各条格线在页上的 y，列中线处）和 `top_y`（定线时列窗顶，参考），用 `scripts/layout_table_anchor.py` 按出表时那遍 column_warp 产物回填；套用时按现在的列窗（`ColumnMapper`）把页 y 二分换回列图 y，列窗顶变（head_extend 上提）、底变（bottom_bar_reslope）、左右线斜率变（射影矫正使列图 y 与页 y 非线性，纯平移会差 20–70px）都吸收；换算与表里原值差 <1px 时直接用原值（几何没变＝逐字节同）；线跑出列图、不再严格自上而下、格号装不下仍不套（旗 `layout_cuts_stale`，闸给列旗）。全唐文 120 行 cuts 回填后：口径 A（对照包旧 border_detect）001 的 56 页 503/504 列逐字节同（p51:5 与 cfed15a0d 逐格同）；口径 B（从 border_detect 重算）120 行全部套上，含 001 p51:5、156:7 与 002 p33:9、007 p7:4、010 p35:1、010 p99:1、012 p99:1，001 的 91 行格顶页 y 对旧几何偏差>3px 的由 75/88 降到 4/91；史記 01 六页（有 layout_prior 无 cuts）与旧码逐字节同。表要补字段才生效，补完的 120 行见 ai-team A22/全唐文001-p51丢聖-layout_cuts-1222/layout_cuts_page-回填120行.jsonl。

- **border_detect.edge_text_wide 转缺省开（CV1 2026-12-22，规划线定；指纹变更：从 border_detect 起产物判过期，实际只有三国志漏线页 10:165 等会变；关着写 false 才进参数 dump）**：判据是 3a66904e8 的「只在旧判据救不了的页上再试」，窗墨坐标已按 fc9c04941 修正。对照：三国志 10/13/14 共 616 页只 3 页变（7→8 线，对界行）、汉书 12/13/21/23 共 366 页与后汉书 29/30 共 362 页逐页同，殿本／史記／全唐文／脈經金标 layout 逐位同。

- PATCH（CV4 12-23，登记表 shape_pairs 补 1 个单对组：死／𭮀（三史金标 后汉书 25:129:8:21，用户看整列图判刻 𭮀、整理本死；字组候选箱/三史-1223）：只进 v2 给 3b／证据，不启用放行、不改指纹；v2 判成 near（关系库 dict.class=related，variant 边弱），类型覆盖归 Sheldon 的 type_override，未动；总表、corpus-registry 同笔）。
- PATCH（CV4 12-23，异体对体检第二批：「单源偏弱 164 对」按放行格排序的前 30 对逐对查字典出处，结果 same 19／partial 9／unverified 2（出处与逐对结论见 ai-team domain/CV/CV4/异体对体检-1223/）。**字对关系表 11 对改 C（CV4判）**：部分义通用 節莭、倡唱、祖袓、儋擔、克𠑽、㧾總、洛𠗂、儗擬、仿彷；查不实 㫪春、助𦔳——关系图里这些对的异体边随之删除（C 双向删），不再当同字放行的依据（收紧）；config 数据不进代码指纹，v2、corpus-registry 同笔重登）。
- PATCH（CV4 12-23，异体对体检第一批：对「A31 初判单源 15 对＋一字多义 32 对」共 47 对逐对查字典出处，结果 same 36／partial 6／unverified 5（出处与逐对结论见 ai-team domain/CV/CV4/异体对体检-1223/）。**字对关系表 9 对由 V／无行 改 C（CV4判）**：部分义通用 着著、冡冢、厎底、巂雟、乾漧；查不实 濂濓、妄𡚶、閻𨶒、耶𫆀——关系图里这 9 对的异体边随之删除（C 双向删），不再当同字放行的依据（收紧）；橆無（173 格样本）、傳𫝊（452 格，SJ 三组高清看图在进行）体量大，暂不动，分批；config 数据不进代码指纹，corpus-registry、总表同笔重登）。

- PATCH（CV4 12-23，字对关系表 `variants.pairkind.tsv` 改一行：潁／頴 由 V（A31 初判，只有 hydzd 单源）改 C（CV4判）：頴 是穎的异体，潁 是水名，不同字；关系图里 潁–頴 的异体边随之删除（C 双向删），v2 里 p:潁頴 派生为 near，穎頴 异体、穎潁 近形不变；来由 CV0 查出 KX 提的康熙04 131:1:16a；config 数据不进代码指纹；corpus-registry、总表同笔重登；抽到的 史記02／康熙03、04 包里没有靠这条边放行的格）。

- PATCH（CV4 12-23，登记表 shape_pairs 补 5 个单对组：僅仅、襪袜、僕仆、𡘋竝、偋𠌸（康熙04 KX 看图，字组候选箱/康熙-1223）；只进 v2.json 给 3b／证据，**不进 FLOW_GROUPS、不改任何放行、不改指纹**（config JSON 不进代码指纹）；仆僕 按 local:never（D #178）派生为 near，𡘋竝、偋𠌸 字典单源，派生 near，类型可再覆盖；corpus-registry 同笔重登）。

- PATCH（CV4 12-22，再登记 2 个形近异义字对进 `OPT_IN_GROUPS`：nf_wanjiu 九丸（原单对组 p:丸九，并入）、nf_yangeng 堰堩；与上一条同批、同样的指纹变更（DATA_SHA）与「只收紧、不放宽」；来由：康熙03 KX 看图，字形库首位＝整理本字两路一致放行的格里错放 九→丸、爲→為（两路不独立），堰堩 不在登记表）。

- PATCH（CV4 12-22，登记 5 个形近异义字对进 `OPT_IN_GROUPS`：nf_zhizheng 止正、nf_shidi 氏氐、nf_xiaxia 暇瑕、nf_yanyan 言唁、nf_wuniao 烏鳥；**指纹变更：align_ref、char_decide、group_decision、glyph_near、decide_gate 起各书产物判过期（DATA_SHA 在 registry.py）；行为只收紧、不放宽**——组 `FlowSpec(())` 无判法、需点名才开，不进缺省 group_flow，但 `FLOW_GROUPS` 是「两字同在字组」类检查的全集（p_ref_admit 的整理本字／机器字在字组不放、seed_admit_common 同组字对等），所以整理本或机器字是 止正氏氐暇瑕言唁烏鳥 这几个字的格会比以前更容易留待审，不会多放行；来由：康熙04 夹注半格二证落字（KX、GM4，GUJI-817），manager 放行闸按 `FLOW_GROUPS` 里 kind=near_form 的成员认组友，只在 shape_pairs／p:单对组里不算。烏鳥 原是单对组 p:烏鳥，现并入 nf_wuniao）。

- 表格格位置互核 `impl/table/cell_position_check.py`（原 cell_identity，12-22 按 GM2 核对改名：4px 位置键不稳，不是身份，身份用 u 账；`match_positions` 只做新旧切分的位置互核）；纯函数，未接任何步骤，指纹不变。
- **table_cut sig 加 mh／mw（CV2 2026-12-23；只读信号、不改框；指纹变更：table_chars 起过期——该步缺省关、不在缺省管线）**：`sig.mh=[上邻,下邻]`、`sig.mw=[右邻,左邻]`＝与同列／同行紧邻框合并后的外接高／宽 ÷ 同列／同行中位高／宽（CV4 C12 候选，对所有字生效）。新唐書12／24 上分辨力弱，见 doc/formats/table_cells.md §2b。

- **table_cut.hl_min_gap（缺省 6.0＝开，CV2 2026-12-23；指纹变更：table_chars 起过期——该步缺省关、不在缺省管线）**：新唐書24册（列式表）CV4 看图切坏 182 格、105 页里 103 页是 band（声明表页线检没找到 table 带，整带当窗口）。根因：band 带里 CV1 检出的 hl 在密排字列里是假横线（一带 40+ 条、间距约 20px，字高约 90px），`_erase_hl` 把「线上下各 3px 没墨」的横画（一、二、口的横、日的中画…）当线抹掉，字被劈成两三框。判据：band 带 hl 相邻间距中位数 < 半页宽 6%（≈54px，小于一个字身；史記 band 真虚线行距 92–164px，新唐書假线 15–40px）整带不抹，不够 4 条线不判。24 册切坏格关抹线后 140/182 个框变了，抽 30 格看图多数变整字；史記 09/11 的 8 个声明 band 页只 11:127 一页变 1 框；新唐書12 band 页 11:191 vs 236 框（抹线版把字劈碎）。`hl_min_gap=0` 回旧行为。测试 tests/cut/test_table_cut.py。

- **table_cut.nest（缺省开，CV2 2026-12-22；指纹变更：table_chars 起过期——该步缺省关、不在缺省管线）**：同格里面积 ≥80% 落在另一个更大框内的小框是同一字的残片（汉书10 抽样看到「二／三」横画被重复出了一框），并进大框。汉书10 全册 142 页 11,888→11,848 框（嵌套 40 处，0.3%）。

- PATCH（CV2 12-22，row_segment_gate；**指纹变更：row_segment_gate 起过期（代码哈希），只多一条列旗，不改 admitted**）：格位表配了人定格线（`cuts`）却没套上的列（row_segment 列旗 `layout_cuts_stale…`）在闸里给列旗「layout_cuts_stale：…待人核列首末格」，不拦。全唐文 001 p51:5 丢「聖」那种退回 DP 重切的列，此前只在 row_segment 列旗里、闸和控制台看不到。本机用 dev 头对全唐文 29 行表重放：002 p33:9、007 p7:4、010 p35:1、010 p99:1、012 p99:1 五页在 dev 头上 stale（下框变了 8–31px，v0.12.12 与 v0.12.15 都套得上；002 p33:9 由 17 格变 22 格、012 p99:1 由 23 格变 22 格），闸旗能报出这类。

- PATCH（CV2 12-22，cell_shrink 列端渣格闸 `is_end_cell_junk`；**指纹变更：cell_shrink 起过期（代码哈希），不进 code_equiv（产物会变）；只影响「夹注列尾半格里的孤「一」」**，无新开关、无阈值改动，走 `tail_one_abs` 缺省开路径）：康熙字典03 的 12:5:24、19:4:24 是夹注半格里的小「一」（宽 0.43–0.49 墙距、偏列中 0.25 墙距），整格口径的孤「一」逃生口（宽 ≥0.45 且 ≤0.8、居中 ≤0.1、高 ≥12px）永远够不到，被当列端渣判空（KX 确认两格都是真「一」）。改：列尾格带夹注缝位置（`jiazhu_cx`，整列过半格有缝时非夹注尾格也用列中位数）给 `half_gap`，`one_abs` 时再按**所在半格**宽 Wh 量一遍同一组判据（宽 ≥0.45 Wh、高门槛按 190px 墙距折成相对量、居半格中、离端 ≥8px、实心、横着；断成两截的横并块后量；半格里还有不进这组的块＝上下叠着的笔画／污渍则不算）。回归：康熙03 p12／p19 重放两格变 char，字头「一」03:11:4:2 仍 char；SGW 24 册、全唐文 120 册夹注列尾 85 列（页，列）重放，junk→char 翻转 50 格逐个看图全是横「一」（笔画带尾锋），框线渣／污渍翻转 0、反向 0（先有 1 格污渍团 SGW 013:101:14 误翻，已靠「半格里有不进组的块就不算」排除）。只靠半格口径放行的列尾格，拆 a/b 时只发放行的那半（`half_one_sides`；全唐文 039:114:3:22、040:139:9:22 左半是 7–9px 高的框线虚线碎屑，不挡会多出一个 22b 字格）。单测 tests/clustering/test_tail_one_abs.py。

- PATCH（CV2 12-22，row_segment `_layout_cuts`；**指纹变更：row_segment 起过期（代码哈希），只改「格线表行的列图只在顶端变高」的抬头列**）：全唐文 001 p51 第 5 列在 rc 丢首格抬头字「聖」：`column_warp.head_extend` 缺省开后抬头列图顶端多提 18px（4736→4754，上框页坐标不动），格线表（`qtw_layout.jsonl` 的 `cuts`＋`col_h`）按设计在列图高差 >4px 时不套（`layout_cuts_stale`），退回 DP 22 格、首格变「祖」、「聖」被切掉。修：抬头列（`raised`）列图比表高 5…360px 时当作只是顶端上提，格线整体下移同样的 px 再套（打旗「layout_cuts：格线按表（列图顶端上提 Npx，格线下移）」）；列图变矮、高出更多、非抬头列仍不套，旧行为不变。本机重放 p51:5 回到 23 格、首格含「聖」；单测 tests/cut/test_layout_cuts.py。四书三史里用格线表的只有全唐文（120 行带 cuts），stale 只有这一页。
- **新 Step `table_pre`：表格格放行前筛证据（CV4 2026-12-22，汉书表格页试点；缺省关、不在任何缺省管线、只出证据不放行；指纹变更：table_pre（新步，无→新值，不在任何缺省管线、关着无产物，既有各步指纹 0 变））**：`steps/table_pre.py`＋`impl/table/table_pre.py`＋产物 `table_pre`（`products/kinds/table_pre.py`）。对每个表格格（列号≥100000）给候选字、分、领先差、来源通道、是否过 v3 全部条件（仅参考）与**全部**弃权码（C1 低分、C2 3a≠3c、C3 一两笔字、C4 形近文意组、C5 线残、C6 规律不过、C7 框外墨、C8 邻框、C10 合并识别）。条件逐位对应 ai-team `domain/CV/CV4/汉书表通道条件-v1-冻结-2026-12-22.md`（v2 冻结＋C10，脚本 sha 前缀 5c3757f41626602b），B1 30 页上与冻结脚本通道逐格一致（682／682）。不碰 `table_hold_pass`：表格格仍一律退回待审，`params.table_pre.enabled` 缺省 false 不进 dump。

- **`col_kind_pages` 点名版心列推库前保险 `col_kind_guard`（CV2 2026-12-22，CV0 令；纯函数＋脚本，不进管线，指纹不变）**：新 `open_guji_cv/core/col_kind_guard.py`、`scripts/check_col_kind_pages.py`。点名的那列在**现包**（点名之前的产物）里有 ≥5 个已放行字、或有人裁事件（事件 level≠ai；AI 文意放行不拦）、或一个字格都没有（多为弹性 DP 无解，无证据）→ 退出码 3、列出那些字；逐页写理由（`--reasons`）才放行，放行记录仍列出。阈值依据三国志 ★main 包实测：CV1/CV0 已核对的 17 页点名列已放行字 0–4（最大 4，余量只有 1）全过；原图整页没有版心的 15 页误点第 1 列全拦（6 页有 21–42 个已放行字，9 页 0 格）。fixture `tests/core/fixtures/col_kind_guard_pages.json`，测试 `tests/core/test_col_kind_guard.py`。运行时告警在 guji-manager `col_leak.banxin_decl_text`（指标 BANXIN_DECL_TEXT_COLS，warn-only）。
- PATCH（CV2 12-22，对 `column_end.inset_char_veto` 的修正；**指纹变更：column_end 起过期（`impl.keben.column` 代码哈希），只影响下端 d 档被否决的列**）：下端要离端点 ≥0.22 带宽（`INSET_CHAR_BLANK_W_BOTTOM`）才认作字、不削；上端仍 0.10。脉经第1册 7 列下端内缩框线黑块（离端点 22~32 行，厚 13~29、跨度 0.2~0.65）被当字留下，带进末格（1:44:10:20 底边多 44px、22:5:20 多 26px，另 10:4、14:5、15:10、47:2、53:1）；修后 7 列回到 v0.12.12 的下端削法，真「一」离端点 ≥51 行照旧保留（后汉书 01:168:7 单测）。
- **decide-bench 打分标自匹配 `self_match`（CV4 2026-12-22；只改评测、不碰产线与指纹）**：金标格在交付包 glyph_match 里 `matched_id` 是自己（按物理坐标，册名数字按数值，旧册名 02＝2，不靠册 aliases）→ 结果行加 `self_match`，报表加「自匹配 N 格、放对率 a/b → 去自匹配 c/d」一行（只标不剔，主表照旧）。判断函数 `eval/physical_cell.is_self_match`。同图不同键（要 sha）不管。脉经 2–6 册交付包 2508 格自匹配的背景见 physical_cell 模块头。

- **column_band.rule_keep_blobs 转缺省开（CV2 2026-12-22；指纹变更：column_band 起产物判过期，没写键的书参数指纹不变、靠代码哈希过期）**：六套书（001、脉经4、全唐文054、汉书20、康熙殿本04、三国志10、史記02、后汉书06／08）抽样开关对照，变化格 1 倍看图并用 cut-lr-frame 像素量法查，界行带入 0、增减格 2（康熙 141:4 大字「節」被劈两格合回一格；史記 131:5 一条 5px 碎条格消失）；唯一轻微变差：三国志 10:15:6:1 噪点页左缘多框进 21px 斑点（不是界行）。写 `params.column_band.rule_keep_blobs: false` 退回旧行为。001 书层不用写键。

- **border_detect 加页旗 `col_missing_beside_banxin`；edge_text_wide 窗墨坐标修正（CV1 2026-12-22；指纹变更：border_detect 起产物判过期，旗只在命中页的第 1 列位 flags 多一条，线与列型不改；edge_text_wide 缺省关，不影响缺省产物）**：①三国志 17 页（13:38、13:49、14:111、18:29 等）版心条占了 8 个列窗之一、对侧最外线外还有约 200px 宽的真字列没进窗：判据「最外一窗中段/上段字墨比 <0.6（像版心）＋对侧余宽 0.55–1.1 倍列距、字墨 ≥0.7 倍窗墨中位」命中时加旗（只加旗：三国志抽样 20 真例命中 14、358 随机页误报 9；几何补窗待版心判据可靠后另做）。②`pitch_rescue`／`column_types.column_ink` 的 x 是产物坐标（右上原点），此前 edge_text_wide 的窗墨算在镜像窗上，改 `column_ink_xnew`；10:165、13:82、14:27、汉书 23:4 复测结果不变。

- **table_cut：呂类上下两环并字 `stack`（缺省开）、偏旁并回 `halves`（缺省关）、字框「可能切半」信号 `sig`（CV2 2026-12-22；指纹变更：table_chars 起过期——该步缺省关、不在任何缺省管线，只开了 `table_chars` 的册／页受影响；关着开关逐字节不变）**：CV4／CV3 报表格大字被切成 2–3 框（汉书 08:120、08:86、11:60、09:85 呂等）。①`stack`：上下两个扁块且两块各自最大封闭孔≥0.14×框面积才并（呂、昌）；B1 60 页纯几何并 117 处约九成是错并，加孔判据后只并 4 处（全是呂）、误并 0。②`halves`：左右偏旁／顶上小部件并回，B1 精度约 86–90%（错并毁两个真字），缺省关。③`sig`（`TableCutParams.signals` 缺省开，只读不改框，`table_cells` 字框多可选字段 `sig`）：gap_h/gap_v/hr_row/hr_col/edge/out，见 doc/formats/table_cells.md 2b。
- PATCH（12-22，CV1，**指纹变更：border_detect 起过期**，仅网格模式且右端点是字带的页实变；返工：只换右端点）：`seg/grid.band_end_outer_rule`：版框对右端点是又宽又弱的字带（半高宽 > 4×细线宽上限、分 <70）、且它外侧 0.3–1.3 列距内有分 ≥120 的细线、换过去隐含列距仍在容差内时，**只把右端点换成那条细线，内部槽位仍按原版框对排，换端点放在补验／文本拟合之后**（首版连内部线一起平移，CV2 核出 001 p76 无印线、列网整体右移 24–87px、第 8/10/11 列丢字，已撤）。001 p8 右缘 3398 → 真框 3521，第 1 列字中心偏窗中心 0.17→0.05、格数 24→25；p76 内部线与旧版逐位相同、各列格数不变；001 14 个右端宽弱带页其余不动；脈經 5 册 60 页 0 变。常量 BAND_END_WIDTH_X／BAND_END_MAX_SCORE／BAND_END_RULE_SCORE。测试 tests/seg/test_frame_pair_band_end.py。

- **column_geometry：无墨空栏页、册没配 period_prior 时用版框格距兜底，不整页拒收（CV2 2026-12-22；指纹变更：column_geometry 起各书产物判过期，实际只「页上没有一列够长的墨段、册又没配 period_prior」的空栏页产物变）**：后汉书 09 p53（界行齐全、栏内无字）在 6d788f3 把不足自相关窗口的短列剔出周期估计后，页上没有可用列 → period_fallback 整页拒收、8 列 0 格（页级未过 L1），旧包是 8 列×21 空格。现在 `estimate_shared_period` 抛错且册没配 period_prior 时，用版框高÷每列字数（各列相差 <10%、≥3 列）当周期、打旗「period_fallback…版框格距…无墨空栏页」；给不出格距仍拒收；配了 period_prior 的册不变。不新增开关（空栏页兜底是缺省行为）。
- **column_band.rule_keep_blobs（缺省关，CV2 2026-12-22；关着逐字节不变、code_equiv 已登）**：`strip_column_rules` 按 240 行横条抹界行，贴边档遇到字笔一路伸到列图边（没有界行）时把边上那截连字笔一起抹白，`cell_shrink` 再收在被抹处——全上古文 001 夹注 a 半右缘／b 半左缘被削（CV3 清单 B 组，001:65:6:1a「大」、52:11:1a「黃」等）。开了：抹完在整列图找跨抹白边界的连通墨块（高 ≤12% 列高、宽 ≤60% 列宽、留下部分 ≥ 一半、被抹面积够大）把被抹那一角还回去，整块在被抹区但离留下的墨很近的字笔断截也还；界行连字的高块、版框带、邻列伸来的半个字不还。001 抽 34 页 37577 格变 42 格、无增减格（B 组 a 半 6 格修好 4 格，96:5:19a、65:4:2a 没动），后汉书 06／08 抽 25／24 页变 1／2 格（±6px）。书层写 `params.column_band.rule_keep_blobs: true` 启用；全书缺省开待 001 以外的册再验。

- **border_detect.edge_text_wide 退回缺省关（CV1 2026-12-22，指纹变更：border_detect 起产物判过期，回到不含该开关生效的产物）**：29534a1c3 转缺省开让汉书 23:4（原本探对、8 列）退成 col1 并窗 406＋多出边列 138（CV2 逐版二分）。修判据（开关只能让页变好）并扩大对照前缺省关。

- **border_detect 加页旗 `col_wide_unsplit`（CV1 2026-12-22；指纹变更：border_detect 起产物判过期，只窗宽>1.8 倍中位的 body 列所在页的 line_index 多一条旗，列型不改）**：`edge_text_wide` 让并窗的宽 edge 列变 body 后，补线没成功的页（汉书 23:6）原先靠 edge 旗被 CUT.UNCOVERED_EDGE_COLS 监控，现改由此旗标出。旗文「col_wide_unsplit：列窗宽 Npx 是本页中位 Mpx 的 K 倍，疑漏界行并窗」。三国志 10/13/14、汉书 12/13/21 全册每册 0–1 页会报（卷首题叶/封面）。

- PATCH（CV2 12-22，修 blank_column_bars 误删真字；**指纹：与原 blank_column_bars 同（row_segment 起，缺省开不进 dump）**，只让原来误判空的列不再判空）：`blank_column_bars` 的「高 ≥1.2 字宽且填充 <0.3」一支加宽度上限 `BLANK_BAR_TALL_W`＝0.45 字宽（只删窄条）。史記 01 p110、p126 第 3 列只有「犀首」「灌夫」两字，笔画连成一块（宽 0.58–0.86 字宽、高 1.2–1.4 字宽、填充 0.18–0.28），被当虚线框边删掉整列判空、kind 变 blank（v0.12.15 rc 对 v0.12.12 丢真字，二分到 f39ce17a0）。复核：史記 01 两页重放与 v0.12.12 逐格一致；汉书 27:119:6 仍判空（blank_column 旗）；后汉书 02:70 col5/6、04:48 col1/2/4/5/6/7 仍判空。回归用例 `tests/cut/test_row_segment_blank_column.py::test_blank_column_bars_keeps_wide_sparse_glyph_pair`。
- PATCH（12-22，CV4，全书生效，**指纹变更：align_ref 起过期**，有「载体格数＝参校窗口字数」缺口的册 `ref_hint` 变多；放行与字不变）：`align_ref.gap_hint` 缺省开（缺省不进参数 dump、写 false 才进）。difflib 两段 ≥4 字 equal（`gap_anchor_min`）之间、载体格数＝参校窗口字数（≤80 格）的缺口区，格与参校字按位置一一对应，写 `ref_hint`＋`cell_ref_kind=diff` 作点校候选；**不写 `chars`／`coord`**（位置推断不是读字证据，match_ref／witness3 读不到），已有对位字／提示的格不动，参校占位〓□与连续「口」不给，页首尾（单侧有锚）不给。起因：001 S01 里「读字太差、difflib replace 段超 replace_max_len 没进对位，但两侧锚清楚、参校长度＝格数」的一类（约 302 格）。回放（A=关／B=开，同产物）：001 38 页 9643 格新增 258 条提示（S01/S02 格 199），char_decide 0 格变，看图约 88–93% 是参校本此位字（错多在 p120 c6、p62:6:6 异文）；脉经 4 全册 86 页 15796 格新增 88 条、char_decide 0 变（待审 75 条里多为 匈／胸 等异体异文）；后汉书 05 103 页（坐标对位）0 条、对位逐字节同。同批试过 `page_fill: 2`：001 语料是整篇不分行，补不出字（0 变），不用。

- **border_detect.edge_text_wide（缺省开，CV1 2026-12-22；指纹变更：border_detect 起各书产物判过期，实际只三国志 10:165 等宽 edge 窗并两列的页产物变）**：最外列位宽 >1.8 倍中位被判 edge 而里头其实是漏了一条界行、并成一窗的两列正文（三国志 10:165、13:82、14:27、汉书 23:6，下游整列 0 格）：开了以后窗内字墨（扣粗黑竖条）≥ 其余列中位 0.7 倍就不判 edge，列宽检查／列距救援照常补线；真页缘空边仍判 edge。此前缺省关的提交（0192ee931）已登 code_equiv；本提交转缺省开不登 code_equiv。新增 `column_types.column_ink`、`classify_columns(col_ink=)`。
- 评测工具（12-22，CV4，不碰产线、不改指纹）：新增 `eval/physical_cell.py`，给「金标格 → 字形库里同一物理格的实例号集合」，识字（read-3a-e2e）与定字（decide-bench）评测排除自己共用：按坐标（`v2:`／`v1:`／裸号三种写法，册名数字按数值 `02`＝`2`＝`vol02`，不靠 aliases，v1 idx 坐标 ±2 容差、两边精确则格号差必须 0）、按 u（`u_of`／`inst_u`）、按同图 sha（`sha_of`／`inst_sha`）取并集。起因：脉经 2–6 册字形库实例是旧册名、册 yaml 无 aliases，产线匹配摘不掉自己，评测放对率虚高上限约 4%。脉经、殿本两种版式用例见 tests/eval/test_physical_cell.py。

- PATCH（12-22，CV4，**收紧批**，全书生效，**指纹变更：char_decide（seed_admit 代码）过期**，只收紧放→审）：`seed_admit.context_hint_dissent` 缺省开（缺省不进参数 dump、写 false 才进）。文意（context）通道放行的字与 `align_ref.ref_hint`（含 gap_hint 按位置给的参校字）语义不同 → 不放，记 doubt `ref_hint_dissent`（已有码，硬疑问），含夹注半格。起因：001:102:2:10b 放成「又」图是「反」（无整理本字，文意通道 ctx_margin 1.0 放行）。回放：001 38 页 9643 格恰好 10 格放→审（看图全是放错：又／反、立／泣、竹／財、吳／誤、么／公、赴／越、手／年、亦／赤、十／北、言／譜），审→放 0、字变 0；脉经 4 全册 15790 格 0 变。
- PATCH（12-22，CV4，**放宽、单列一批**，**缺省关**（CV0 定：96 格核对页用户点完零错再定开不开）：`align_ref.fixed_lines`（缺省关，关时不进参数 dump，写 true 才进）卷首固定署名行当对位参照：`config/dicts/fixed_lines.txt` 列固定文字（现只有全上古文每卷首「烏程嚴可均校輯」），某列列首 len(句) 个正文格读字与它按位置对上 ≥4 个且这几格没有对位字 → 写成对位字（op 对上 equal／对不上 replace，`src=fixed_line`），跟整理本的通道照常过库形验证；不转无整理本、不多放文意通道。起因：这行参校本没有、读字又差（烏读成鳥／焉／馬、輯读成輻／韓），001 只能靠逐页写 none_cols。回放：001（44/74/122/150）、002（2/56/110/142）、004（16/40/60/80/106/122/142）3 册 14 行 98 格，审→放 84＋字变 12、放→审 0，变的全是署名行格，看图 96 格全对；其余页 0 变。另扁条闸 `thick_bar` 扩到「无整理本字的任何非人裁通道」（001 另有 group_flow／match_solo 10 格黑条放成「一」全错，他书 0 格）。
- PATCH（12-22，CV4，**收紧批**，全书生效，**指纹变更：char_decide（seed_admit 代码）过期**，只收紧放→审）：扁条闸 `flat_bar_veto`（缺省开，不新增开关）加判据 `thick_bar`：文意（context）通道放行、无整理本字（文字对位／坐标对位都没有）、放行字是 一二三丁、宽高比 >2.5 且墨比 ≥0.4 的黑条 → 退回待审（`seg_defect`／`flat_bar`，同扁条闸）。起因：001 无整理本字的 context 放行 233 格看图，22 格页下缘黑条／边线被放成「一」（全错）。依据：真「一」（字形／整理本通道 3,333 格）宽高比中位数 4.6、墨比 ≥0.4 仅 6%，黑条墨比中位数 0.52；有整理本字的格不判。离线：001 拦 18/22（余 4 格是「土」形块／噪声块／断续线），他书包 context 放行的 一二三丁 8 格拦 3，放→审外 0 变。（thick_bar 不要本侧 4 格中位数，列里几乎全是夹注也判；001 重跑包 37 页回放 A→B 审→放 0。）（先试过单独的 context_max_wide 宽扁闸，因真「一」本来就扁而改并入扁条闸，已撤。）
- PATCH（12-22，CV4，**收紧批**，全书生效，**指纹变更：char_decide（seed_admit 代码）过期**，只收紧放→审，CV3 核 001 g13→g14 存疑格）：`seed_admit.near_agree_veto` 缺省开（缺省不进参数 dump），放行字与 3b 近字组「量形解法」结论冲突退待审：已放行、非人裁、放行字在 `near_agree_groups`（缺省 ts＝土士）的 3b 候选里，而该组量形解法 `near_agree_solvers`（缺省 bars＝上下横长比）`agree` 给了同组另一个字（语义不同）→ 退回待审，疑问码 `near_agree_conflict`（待审原因落 near_form_guard；manager `reasons._near_form` 同批认）。依据：001 g14 放行格里 3b 结论与放行字冲突 12 格，看图只有 166:1:7（图是士放成土，bars 士 0.17）真错；134:11:12 是切并格（归切分）；其余是 3b `ids`／`ss_bars` 说错（土、十放对：001/002/004 ts 土 8 格、ss 十 8 格、康熙03 十 2 格都放对）。所以**不认 ids 解法**（13 个包里它与放行字冲突 400 余格，几乎全是 3b 错或异体 微㣲／會㑹／象𧰼）、不扩到 ss。13 个包（001/002/004、康熙03、后汉书01/05、汉书13/23、脉经2–6）按此规则只命中 166:1:7 一格；001 g14 包 15 页回放放→审 1（就是它）、审→放 0。只收紧，人裁不动。

- PATCH（12-22，CV4，全书生效，**并入 gap_hint 同批**）：`gap_hint` 加读序护栏 `align_ref_fuzzy.broken_jiazhu_cols`：缺口区碰到「夹注连段被一个整格从中间打断」的列整段不给提示（读序按段内先 a 后 b，被打断后前后两段 a／b 交错，参校的 a 半列文字会填到 b 半列的格上）。起因：001:120:6 第 16 位一格夹注被切成整格（CV2 已钉待重切），14 格提示整段错位（图读「揚以辟之勤大命」，提示给「案銘文拜稽首曰」）。001 38 页提示 258→227（p120 c5–6 的 30 格＋62:7:25 去掉，CV3 归因 W 类 15 格里 14 格去掉；另 1 格 62:6:6 是参校本异文「予有言，有視水見形」，图作「人」，提示本来就是参校字，保留）。

- PATCH（12-22，CV4，全书生效，**并入 gap_hint 同批**；**只改待审原因，放行与字不变**；配 manager 同批改 `reasons.Cell.gap_fill`）：`gap_hint` 命中的格 `cell_ref_kind` 记 `gap`（新增取值），`char_decide_reasons.Cell.gap_fill` 认它：参校有字、只是没对进链，不报整页／整列没对上（S01／S02），落 ref_gap，不新增原因码。条件：本格不是夹注半格且列内前后各一格不是夹注、本格与前后格无半截／宽扁／溢墨旗、本列无切分疑问（seg_defect／jiazhu_uneven／seg_kind 细分）；备选切法列不认（`_align_for_seed` 丢这些列的 cell_ref_kind）。字仍只作点校候选，永不当放行证据。001 38 页 S01/S02 199 个有提示的格里 41 格符合条件（多数在夹注列或邻夹注／有 frag 旗，仍报 S01）改落 ref_gap，看图切分对约 40/41；放行与字 0 变。

- PATCH（12-22，CV4，全书生效，**指纹变更：align_ref 起过期**，并入上一条 gap_hint 同批；**只改待审原因，放行与字不变**）：`align_ref.gap_noref` 缺省开（不进 dump、写 false 才进）。difflib 两个 ≥4 字 equal 锚之间、载体格数 ≥4、参校窗口字数 ≤ 格数/3（`gap_noref_ratio`）的缺口区，一列有 ≥3/4 的格落在里面 → 该列并进 `none_cols`（与册配置列级 none 同口径，cv `char_decide_reasons`／manager 按设计无参照，落 `ref_none_solo`，不再 S01／S02）。典型：署名行「烏程嚴可均校輯」「林億等類次」，参校本没有。不写 chars／coord／ref_hint，seed_admit 不读 none_cols。回放：001 38 页只 p74 第 2 列（6 格 S01→ref_none_solo），脉经 4 全册只 p3 第 2 列（「朝散大夫…林億等類次」，看图是署名行，对），后汉书 05 103 页 0 列；放行／字 0 变。

- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**）：`seed_admit.alt_select_skip_held` 缺省开（缺省不进参数 dump、写 false 才进）。备选切法选列（`seed_admit_altcut`，「备选少至少 2 个待审就换列」）数待审时，不计入收紧闸退下的格：`evidence.demoted_from.by` 是 variant_tie／iron_near_pair／ref_diff_hold，或 `evidence.lane_skip.why` 是 variant_emb／weak_variant／near_pair。起因：任何「只退待审」的新闸都会让主切法多几个待审，间接触发换列、换字、审→放（脉经1 1:48:8:13 疾→喉就是这样来的）。本机回放（A1＝dev 头，A2＝加本规则）：脉经1 65 页翻列 2 列、放→审 2 格、字变 0、审→放 0；汉书 40 193 页与史記 03 可回放的 8 页规则开关逐格相同。alt_noref 与 rare_ref_wenyi_hold 无标记，不在名单里。

- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**）：`seed_admit.variant_lane_weak_hold` 缺省开（缺省不进参数 dump、写 false 才进）。按整理本放行异体对的两路（`edge_pair`、`follow_ref_variants`）遇「库 unsure＋上下文 margin 不足＋replace_align」三条同时在时不放，退待审（只写 `evidence.lane_skip={why:weak_variant}`，不加疑问码）。起因：脉经1 1:48:8:13 金标疾、放成喉（异体边 喉/㗋 在 config/hanzi/core/edges.tsv，与三笔登记表无关）；`rare_ref_variant_hold`（69a59570b）让第 8 列主切法多一格待审，选列改选备选列，备选列该格 cov 0.9715 过 edge_pair 门槛 0.92（主列 0.912 过不了），该路径本身证据不足。本机重放该格退回待审。

- PATCH（12-22，CV4，**收紧批**，全书生效）：`seed_admit.alt_noref_hold` 缺省开（缺省不进参数 dump、写 false 才进）。选定的备选列里，已放行、非人裁、走不看整理本的通道（iron／match_solo／coord_fallback／group_flow／context）的格，若备选对位（文字对位与坐标对位）在这一格没有字 → 退回待审（doubt `seg_defect`、`evidence.seg_kind=alt_noref`、`evidence.alt_noref=<放行时通道>`，待审原因归 seg_defect，不新增码）；本页没有参照不判。依据：脉经备选列放行格看图，无对位字的非 ref 通道放行 20 格里明确错 4（4:40:3:5a 土、4:40:3:6 卜、5:46:3:1a 一、6:39:4:4 會）、存疑 4、对 12；他书 33 册备选列 7 格（后汉书05:213:2 夜漏刻 3 格看图对）；370 列 7,286 放行格里共 27 格（0.37%），审→放 0、字变 0。报告 ai-team `domain/CV/CV4/备选切法选列调查-1222/`。seed_admit／char_decide 指纹变（有备选列的册输出会变，其余册产物逐字节同）。

- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**；纯收紧，只会放→审）：`seed_admit.near_pair_noref_hold` 缺省开（写 false 才进 dump）：已放行、**通道 iron**、非人裁、放行字属 `iron_near_pair_pairs`（氏氐、木本、正止、末未）且这格**没有整理本对位字**的格退回待审（`_near_pair_noref_pass`；疑问码 `iron_near_pair`、`evidence.iron_near_pair.noref=true`，原因沿用 near_form_guard，没有新原因码；CV0 18:44Z 定只管 iron）。起因：康熙宋体细横被入库清边吃掉，库里正／氐／本当主，iron 无整理本时放错。康熙03/04 iron 命中 14 格（03:37:2:19a、39:5:9a、51:2:6b；04:31:7:19a、41:1:17a、41:8:17b、54:7:8a、57:1:10a、85:6:18b、86:1:9a、97:8:21a、98:5:20a、125:8:21a、129:2:4a）原图加整列文意核全是错放；context／match_solo 命中 9 格全放对（含 03:43:1:17a 止），故不管。根因在入库清边（`normalize.remove_edge_specks` 规则2 删细横约 1.7%、row_segment 格上沿压低 2–4px），两处改好后须重量这道闸还需不需要。
- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：human_chars 读口，各步读人裁处随之变；只放回被机器作废的格人裁**）：库内审阅改标（`stale_verdicts.tsv` 的 `glyph_audit relabel`）若是**机器规则改标**（事件 payload.source 以 `auto_rule` 结尾，或批次以 `selfcheck-`／`H-auto-` 开头，事后被回填成 human），不再作废该格用户原来的人裁（`feedback.lookup._voided`／`human_chars`，CV0 12-22 16:55Z；史記06:63:2:8「所」、02:61:1:8a「沌」，库被机器改成半格图的「戸」「屯」）；用户自己在控制台改标、撤库（evict）照旧作废。放回后这格的库刻例若与人裁字不同，走上一条的冲突规则（机器库例摘掉，人裁照放）。**放回前再核一道**（`seed_admit_prep.restore_unsupported`，SJ 17:06Z，史記01:70:6:3 人裁「郎」绑错了位、图和原句都是「部」）：放回的格人裁字要与现格整理本对位字一致，或与库首位一致且相邻两三格的整理本对位字里没有这个字；对不上就不放回、退待审（`human_unbound`，status `restore_unsupported:no_agree|neighbor_has_it`，`other`＝整理本字或库首位）。`human_chars` 多一个可选出参 `restored`。**用户改标与格人裁冲突不自动选一边**（CV0 12-22 16:55Z，史記01:26:6:17a 東／束、03:7:1:10a 瑜／踰、02:99:3:19b 蕝／絶；改刻例标签说「这张图是哪个字」，格人裁说「这一格录哪个字」，形近字下可以不同）：格人裁被用户的库内改标作废、之后这格没有更晚的有效人裁 → 退待审（`human_unbound`，status `lib_conflict:user_relabel`，`other`＝改标的新字），库快照里有没有这条改标都一样（`human_chars` 的 `voided` 记录多 `via`／`new`）；库里同时有另一个真人字且同图时 `lib_event_conflicts` 也一样退待审，不再取库字人裁字与改标字按**本册码位表**（`book.canonical_char`，不看异体表）归一后相同的不算冲突（QTW 18:18Z：全唐文 鎭／鎮、絶／絕、凜／凛、彚／彙、旣／既 13 格，不退待审；用户定过两码位都保留的 𨼆／隠、嵗／歲 不在码位表，照样退待审）。（取代 12-22 上午「真人更晚改标取最新」，全唐文104:50:1:21 訝 因此也多一次人点）。
- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**；可能换字，量到的见下）：人裁与字形库人裁刻例冲突的处理，规则按 CV0 13:50Z、QTW 13:59Z 定。字不同按**本册码位表归一后**比（巿＝市、朢＝望 不算冲突）。①**格上有效的人裁与库字不同**：库刻例图对不上本格（相似度<0.9，见③）或库刻例是机器规则改标（来路批次 `selfcheck-`／`H-auto-` 开头，如 selfcheck-1128:auto_rule 回填成 human）→ 库那条摘掉，格人裁照放，只进冲突清单；库刻例是**同图的真人裁**→ 比先后（库 evidence.ts／入库时刻 对 格人裁时刻）：库更晚取库字照放（史記01:32:2:9：格人裁「告」10-28，用户 11-30 看图改「竣」，图是竣）、库更早格人裁照放、分不出先后 → 退待审（`human_unbound`／`ruling_conflict`，status `lib_conflict:same_image_unordered`，`other`＝库字）。②**格人裁已被库的撤下／改标标记作废、库里另有人裁字**：库刻例是真人裁（同图、更晚的改标，如全唐文104:50:1:21 用户 11-17 看图改 訏→訝）→ 取最新，库字照放；库刻例其实是机器规则改标 → 退待审（`lib_conflict:stale_voided`）。manager 已核不校验 status 枚举。纯函数 `seed_admit_prep.lib_event_conflicts`；`feedback.lookup.human_chars` 多两个可选出参 `voided`／`human_at`，`bindings.rebind_library_shapes` 多可选出参 `origin`。③**库人裁刻例须与现格同图才当本格人裁**（`seed_admit.human_lib_cell_check`，缺省开；`human_lib_cell_sim` 缺省 0.9）：库里存的图（instances.patch_png）对现格字块 elastic 相似度 <0.9 的，不当本格人裁，只当普通刻例参与匹配（查不了——缺字块／库里没图——照旧）。起因：库里按格号存的人裁刻例，重切／绑定表顺移后可能指到别的字（全唐文004:175:7:7 刺 被顺移到 7:9，实为鄭；殿本01:87:5:2、史記03 九格）。回放（干净 dev 基线对改后，同产物、同库）：全唐文004 5 页约 960 格仅 175:7:9 一格变（原放「刺」human→放「鄭」match_ref，看图鄭对）；全唐文007:81 175 格 0 变；史記03 6 页 1367 格 0 变；殿本01 p87/88 476 格 0 变。关：`params.seed_admit.human_lib_cell_check: false` 回③旧行为（①②无开关）。

- PATCH（12-22，CV4，全书生效，**无指纹变更**）：4b 泛古籍语料缺失硬预检。`corpus/external/*.txt`（按 sha 存 R2，登记表 config/corpus-registry.json）缺了或内容与登记表不符时，`guji-cv step/pipeline` 起跑前拒跑（退出码 2，`--allow-missing-deps` 不放行，只认 `GUJI_ALLOW_NO_CTX_LM=1`）；`_deps.json` 记 `corpus`。此前 `context_decide` 缺语料不报错，n-gram 语言模型只剩本册整理本，产物照出；册钉了语料库的由 `require_pin_clean` 拦，**没钉的册、`GUJI_CORPUS_DRIFT=warn` 的回放拦不住**（史記16 回放基线缺语料，量出一格假的 审→放）。只查缺省语料目录，测试自带小语料不受影响。
- PATCH（12-22，CV4，**收紧批**，全书生效）：`seed_admit.alt_slot_guard` 缺省开（备选列头多出一格、整列格号后挪的列不挑备选；缺省不进参数 dump、写 false 才进）。回放：三国志01 p46／156／216、脉经4 p60、脉经5 p21 共 5 页（同代码开关关／开、字形库非空）全部 0 翻转；静态：脉经1–6、三国志01 里护栏不会摘掉已挑中的列。char_decide 指纹变。

- PATCH（12-22，CV1，**版面批**，**指纹变更：border_detect 起过期**，仅 `column_grid` 书／走折线的书实际变）：①网格模式 `fat_edge` 选项仍按窄搜漏检数挑，选定后才用 `verify_slots(wide_tol_frac)` 补验强印线（避免 003 p19/p23 左框移位）；补验强印线只在窄搜缺槽 ≥40% 内部槽时做（`WIDE_RULE_MIN_MISS_FRAC`；只缺一两槽的页补验会把已对上的线换到旁边弱线，脈經 p35 偏 23px、p14 偏 12px，已回原样；001 p45/22/34 保留；脈經金标 mj03:16 第 4–6 线补验后顶端偏 14px 也因此回原样）；②新参数 `border_detect.bend_outlier_px`（缺省 36，0＝关，缺省值不进参数 dump）：折线某内线某折点相对同页中位位移多出 >36px 且那段无连续印线（沿线墨覆盖 <0.55）时退回同页位移（`seg/polyline.fix_bend_outliers`，在 col_ink_recenter 之后、人钉／非正文页不动）。修脈經 5:46 右三线页顶偏 44–51px；全上古文 001 p74 左缘同源，023 p132/p146 等真印线不动。回归：001 变 15 页（仅离群页）、p137 不动；023 抽 6 页 0 变。测试 tests/seg/test_bend_outlier.py。

- PATCH（12-22，CV2，**归 v0.12.15**，赶不上 rc 放 v0.12.16；**指纹变更：row_segment 起过期**，开着 cover_tpl_dp 的册）：`row_segment.cover_tpl_cols` 缺省 4→5（卷首叶前 5 列做字形模板 DP；第 5 列是篇名行，如「淮南衡山濟北王傳第十四」「谷永杜鄴傳第五十五」，原来按格网切会把相邻字并格、笔画粘格）。汉书 p2 九册（07 28 36 38 40 41 42 44 45）：28/36/38/40/42/44/45 的第 5 列由并格改成一字一格，07、41 的第 5 列 DP 不用、不变；后汉书 8 册标题页 12437 列 13 列变，逐张看图 0 变坏（20:3:5、26:141:5、25:103:5 等变好）；汉书 8 册 14 个卷首页（含整理本第 5 列超 12 字的长行页 01:20、35:122/184、11:2、22:2、36:62、41:88）与三国志 15 个卷首页 cols=4 对 5 抽样看图无变坏（03:7:5「董卓李傕郭汜袁紹子譚尚」一字一格）。em 取「cover_tpl_cols 以后的列」的中位格高，列数变了会让前几列的 em 微变（36:62:2 变好）。44:2:3、45:2:3 职名行字距很大，模板窗长不够，不在此列。`


- PATCH（12-22，CV3，表格页适配器接线，**缺省关**；产物另记 `table_src`（原图文件 sha256、代码指纹／版本、参数，供补丁包不带字块时按同一输入重画）；指纹变更：table_chars（新步，无→新值，不在任何缺省管线、关着无产物，既有各步指纹 0 变））：新 Step `table_chars`（`steps/table_chars.py`，不在任何缺省管线；`params.table_chars.enabled` 缺省 false 不进 dump）读 `border_detect_gate` 的 `table_grid`，产 `table_char_index`（PageChars）与 `table_char_patch`；`RunContext` 统一读口：管线里有该步时 `product("char_index")` 并入合成列并写 `col_x`／`strip_x`，`image("char_patch")` 表格键转 `table_char_patch`；`Pipeline.upstream` 把它算读 `char_index` 各步的上游。管线里没有该步＝读口一行不动。
- PATCH（12-22 CV2，改 6d788f3 里的 boundary_net 部分）：**`row_segment.boundary_net` 全局缺省退回关**（6d788f3 曾设为 `boundary_net_shiji_v1`、`boundary_net_swap` 缺省 1）。证据：朱楓林集（刻本）cut-2d 149 列，不开 col_exact 0.9664、缺省开 0.9597（好转 0、变坏 1）；脉经册 1（原本没开）缺省开变坏 3 格（1:40:12、1:50:4、1:53:10）。6d788f3 的目标线门槛 0.5 另把脉经册 2–6 旧规则里 39 次低分（0.23–0.43）挪线丢了，数据监控线看图：变坏 17 列里 15 列是这一类。做法：①`boundary_net` 缺省 ""、`boundary_net_swap` 缺省 0；②门槛变参数：`boundary_net_pmin`（缺省 0＝6d788f3 之前旧规则）、`boundary_net_swap_padd`（缺省 0.3）；③试过薄格防护（挪线后某格新高 <0.55×period 且缩 >30% 就退回）：只修脉经 1:53:10，却在后汉书 05 第 100–159 页 7 列退回了高分（0.8–0.96）的挪线，已不采用；④文渊阁写本组层写 `boundary_net: boundary_net_shiji_v1`、`boundary_net_swap: 1`、`boundary_net_pmin: 0.5`、`boundary_net_swap_padd: 0.5`＝6d788f3 现行；已自己开了 boundary_net 的书（脉经册 2–6、史記）照旧用旧规则。**指纹变更：row_segment 起过期（与 6d788f3 同批，随统一重跑）**；缺省关的书 row_segment 指纹回到 6d788f3 之前的 boundary_net 口径。

- PATCH（12-22，CV2，仅脚本、不动 Step、不影响指纹）：`scripts/shiji_dzg_layout.py` 生成格位表时在表旁写 `layout_slots.meta.json`（各册页钉位内容指纹 `pins_sha`），guji-manager 交单预检据此拦「页钉位改了而格位表没重生成」（汉书 23 p5–7、三国志 66 页 `row_offset` 事故）；单测 `tests/cut/test_shiji_dzg_layout_meta.py`。

- 题名列噪点格重建（`roster_segment._noise_cell_refit`，随 `roster_title_dp`，PATCH）：字数上限 6–9 放到 12（「趙尹韓張兩王列傳第四十六」）；带在去斑图上找、格界回原墨定，只补被去斑削矮（<中位高 0.8 倍）的带、补后不超过 1.1 倍中位高，整字高的带不动。汉书 41:2:5 十/六分格；后汉书 8 册 12437 列 A/B 逐格同；**指纹变更：row_segment 起过期（文渊阁 wenben 册，题名列噪点格重建）**——seg_impl=wenben 的册 row_segment 依赖含 `impl/wenben/roster_segment.py`，随版本带出（`check_fp_change` 不带 book 看不到，CV0 补 keben/wenben 双算）；殿本、全唐文（keben）指纹不变。
- PATCH（12-22 CV2）：`estimate_shared_period` 短列过滤加护栏。6d788f3 起只留长列（跨度≥180px）估页级周期；与旧口径（所有跨度≥20px 的列取中位数）相差不超过 5%（`PERIOD_FILTER_MIN_DIFF`）的页沿用旧口径，崩塌（>5%，如史記 42:2 的 96.5、汉书 13:89 的 70）仍只用长列。起因：后汉书 05 p176 旧口径 121、只留长列得 123，版框 2512÷123＝20.4 行落在 `effective_body_slots` 的边（20.45）上，整页 8 列各少一格（第 7 列「部」「日」并格）；本册整册 232 页只此类 3 页两口径不同、相差均 <2%。**指纹变更：column_geometry 起过期（与 6d788f3 同批，随统一重跑）**；对 6d788f3 之前的包，周期只在崩塌页上与旧代码不同。测试 `tests/cut/test_wenyuange_seg_opt.py::test_estimate_shared_period_small_gap_keeps_old_median`。
- 题名列噪点格重建（`roster_segment._noise_cell_refit`，随 `roster_title_dp`，PATCH，**归 v0.12.15**，CV0 12-22 定；v0.12.14 三史补丁线不带切分改动）：字数上限 6–9 放到 12（「趙尹韓張兩王列傳第四十六」）；带在去斑图上找、格界回原墨定，只补被去斑削矮（<中位高 0.8 倍）的带、补后不超过 1.1 倍中位高，整字高的带不动。汉书 41:2:5 十/六分格；后汉书 8 册 12437 列 A/B 逐格同；**指纹变更：row_segment 起过期（文渊阁 wenben 册，题名列噪点格重建）**——seg_impl=wenben 的册 row_segment 依赖含 `impl/wenben/roster_segment.py`，随版本带出（`check_fp_change` 不带 book 看不到，CV0 补 keben/wenben 双算）；殿本、全唐文（keben）指纹不变。

- PATCH（12-22，CV3，**指纹无变更**）：`PageChars` 加可选页级 `col_x`/`strip_x`（半文半表页列位置，约定见 `doc/formats/table_cells.md` 5a），空不落盘、正文页产物逐字节不变；适配器写入尚未做。

- char_decide 人裁通道格的 `evidence.pin_level`（2026-12-22，CV4）：`human`＝人裁、`ai`＝AI 钉（level=ai，如「AI文意多数放行」批，康熙03 12 格曾被当人裁）、`library`＝字只来自字形库 provenance='human' 记录、事件里没有这格，**级别未知**（`glyphdb_admit` 人裁与 level=ai 的钉都写 human，机器自动补的 `auto`／lib_backfill 不是）；`channel`／`provenance` 仍记 human 不动。`feedback.lookup.human_chars` 返回值改为 dict 子类 `PinTexts`（内容不变，多一个 `.levels`）。**指纹变更：char_decide 及下游起过期（产物多了 evidence 键，不能走 code_equiv）；与一次本来就让 char_decide 过期的版本同发，归「收紧批」；manager 五处读 human 通道的消费者要先改按事件 level 查（GM2）**。分支 `claude/pin-level-evidence`，未并 dev。

- 删开关 `context_decide.consensus_as_unsure`、`align_ref.coord_consensus_not_same`，行为固化为默认（2026-12-22，CV3，Sheldon 12-21「开关缺省开」令；12-05 已缺省开，中心库 books／files 里没有书写 false，史記／殿本／全唐文／文渊阁组的 book_defaults 仍写 true，被忽略无害，各书可顺手删）。**指纹变更：context_decide、align_ref 起过期（参数 dump 少了这个键；行为与缺省开时逐字节相同，出过 v0.1 的册不重跑）**，随 v0.12.11。

- 识字开关缺省开（2026-12-21，Sheldon「开关缺省开」扫描，CV3）：`glyph_analyzer.cand_src`、四步 `alt_columns`（`glyph_near`／`glyph_candidate`／`cell_traits`／`glyph_analyzer`，四个要同开，缺一整列不出备选版）。缺省不进参数 dump，写 `false` 才进。`cand_src` 只加证据（`evidence.cand_src`、`n_ex`），`carve` 为空不并候选，没有字形库时不写 `n_ex`；`alt_columns` 在上游 `row_segment.alt_cut`（缺省关）没出备选列时产物逐位不变。**指纹变更：glyph_near、glyph_candidate、cell_traits、glyph_analyzer 及下游起过期（缺省开改了参数 dump；出过 v0.1 的册不重跑）**。不开并把原因写进开关注释：`glyph_ocr.enabled`（要外部模型，全唐文 061 起暂停，只康熙字典开）、`glyph_vis.enabled／guard／accept_legacy`（调大模型、放行类须过降人审框架；accept_legacy 只供 A/B）、`rare_candidates.struct_rerank`（要 struct_probe 检查点、效果未量）。`cell_traits.residue_touch` 本次未动。

- PATCH（12-23，用户定；**指纹变更：无**，`wenyi.json` 不进任何 Step 指纹）：混用字组登记表加 `p:天夭`（mixed、global）：天、夭刻形太像，所有书只按文意判，不按字形分。`handling.json` 没动，3b 仍出证据。

- PATCH（CV0 12-23，总管定）：`border_detect.bottom_bar_reslope` 改回**缺省关**、关时不进参数 dump（与 v0.12.16 同口径）。A21 查出 v0.12.17 缺省开时全上古文 001（去 p34 后 175 页）有 5 页 12 列的末字被切：p23 列 2/3/4/9、p29 列 3/8/9、p32 列 3/4/6、p36 列 13、p38 列 2，原因是下框上提压进末字；汉书13、脉经5 0 页变。丢正文不留在缺省里，确有好处的书在书层或按页写 true（全上古文 page_switches 已有 4 页显式开，005:30 的显式关现为冗余）。**指纹变更：border_detect 起过期**（代码哈希变；用 v0.12.17 切过的册重切时 border_detect 起重算）。

- 补记 v0.12.17 已知问题（12-23，保住人裁线查因，修复 220d32978 随 v0.12.18）：冷启动种子格（provenance=seed）被 follow_ref 当成可改的格，种子字形换成了整理本的异体（朱楓林集 1 徤→健、柰→奈、宫→宮×2）。有冷启动字卡又开 follow_ref 的册，验收时按 `evidence.follow_ref` 且 `channel=seed` 筛一遍，命中的等 v0.12.18，不按 v0.12.17 换包。

- 更正 v0.12.17 说明（12-23 协调者定）：`column_geometry.col_kind_relax` **旧架构里不再开**（不是「下一版缺省开」）。用户 12-22 定切字先落地新架构、v0.12.17 是旧架构最后一版切分改动，晚于 12-21 选缺省开，以后者为准；朱楓林集 01:76:1（整宽路宽/中位约 1.10 阈值边界误判）与判据边界已作样本交新架构（CV2）。

## [0.12.19] - 2026-12-23（换页图补锚绑定；三史重跑版）
- **组成**：rc＝dev bef34a68d，**撤回 f24571a43**（切分档票带字口径，等用户在 GM4 卡上点；rc 上 revert，dev 上保留）。
- **指纹变更：char_decide、glyph_candidate_late、glyph_final 起过期**（中间各步随上游过期）。
- **换页图补锚**（97e302fc6＋bef34a68d，char_decide 起）：`backfill:pageshift`／`shift:revs` 补锚优先于事件自带框，并与按 u 找到的格互核；只在现行页表 rev 与锚里 source_rev 相同时生效。配 manager ≥0.8.111（anchor-shift 写补锚档、单子带 shift_revs）。**三史换图后重跑须用本版。** 已知：册 yaml 钉了 source_rev 的，RevGate 先按旧 rev 丢事件，补锚轮不到生效（三史未钉，不受影响）。
- **3c 按需支持备选切法列**（b64a214b1）：glyph_candidate_late／glyph_final 支持 alt_ids，预检不再拒 alt_cut。
- **评测与金标**（不动产物）：金标采集认 `evidence.not_gold`（4d8f7ed24）；评测留一按物理格摘除（0fab6ec90）。
- **底库 b45**（同 v0.12.18）。**manager** ≥0.8.111（三史重跑）。
- **不带**：f24571a43；开关清理的删除（未合进 dev 的批）。
- **已知问题（v0.12.18、v0.12.19）**：模型切法换列（`alt_cuts` 表行带 `src: model:`）会把已和整理本相合的两个字并成一格（全上古文 020:155:12 列尾「者一」）。现无书开；**v0.12.20 前任何书不要用模型切法正式换包**。

## [0.12.18] - 2026-12-23（证据计分一二期＋v0.12.17 两个已知问题修复）
- **组成**：rc＝dev a93532aa3（12-23 固定点，含 PR #2844 证据计分一期、#2845 二期）。
- **指纹变更：border_detect 起过期**（自身变的 6 步：border_detect、glyph_match、char_decide、cell_state、group_decision、decide_gate；中间各步随上游过期）。对 v0.12.17 切过的册：border_detect 起整链重算。出过 v0.1 的册照旧只标过期、不重跑。
- **底库 b45**（＝b44＋config/near_groups/v2.json、shape_pairs.json，dev 6d40c32ef 死𭮀单对组；repo_commit 90f340fe9）。钉语料的册先 `guji corpus pin --vol <册> --global-ver 45 --book-ver <书库号>`，交单 book_overrides corpus: 新号。
- **manager**：≥0.8.108；三史重跑另要 ≥0.8.110（uid advance 只跳过平移页，执行机记 partial）。
- **修 v0.12.17 已知问题**：①`border_detect.bottom_bar_reslope` 改回缺省关（436e66d24；全上古文 001 五页 12 列末字被下框切掉）；②冷启动种子格不再被 follow_ref 换成整理本字（220d32978；朱楓林集1 徤→健、柰→奈、宫→宮×2；CV4 统计三史、史記、全唐文命中 0）。
- **证据计分一期**（#2844，char_decide 起过期）：放行改按证据计分；漢書、朱楓林集1、新唐书12、后汉书09、史記13 等两臂逐格 0 差异约 8.9 万格（朱楓林集1 border_detect 起 13,654 格 0 差）。
- **证据计分二期**（#2845，含 CV3 cand_id，glyph_match 起过期；border_detect、align_ref 已登 code_equiv）：只会放→审、不会审→放；U1 只管登记异体对。退审数：漢書40 3、脉经2 56、史記24 260（0.62%）、三国志09 0、后汉书09 0、全唐文063 20、康熙03 315、康熙04 ≥502；人裁格两臂 0 变。全表 ai-team domain/CV/CV0/证据计分-二期回放-1223/README.md。
- **其他**：己已巳规则（41dbc9f37：成無己／陳無己／字無己 判己，年号＋己＋◎ 弃权）；fd389e596 `border_detect.split_offset_flag` 拆页切偏页旗改显式配置、缺省关（只文渊阁组层开，发版后 CV1 发 wenyuange@27）；532476749／0f4054b31 只带 u 的网站票按 u 绑格、匿名号自确认仍算读者票；618db6f24／96646285b 决定行格位须为整数；54a768c96 等模型切法列护栏（无模型切法的册逐字节不变，已登 code_equiv）；58e237e70 底包预检（只读）。
- **不带**：开关清理的删除；replace_form 改法（康熙04 B 臂在量，下一版）。
- **已知问题**：执行机收尾前补身份账遇换图平移页，manager <0.8.110 会整册不入账、带 u 无框的钉在切分变了的页上绑丢（汉书12 12:20:8:15）。

## [0.12.17] - 2026-12-23（切分合并版：旧架构最后一版带切分改动）
- **组成**：rc＝dev 84709c94c（12-23 固定点）＋合入 v0.12.16（main fd95ba054）＋点名摘入 c2133c6d9（测试缺 torch 跳过）、e37df1f68（没钉语料的册按步带活表哈希）。84709c94c 之后进 dev 的其余提交不带。清单与带／不带理由：ai-team domain/CV/CV0/切分合并版-dev不能发清单-1223/。
- **指纹变更：seal_detect 起整链过期**（25 步：seal_detect、border_detect、column_warp、column_band、column_end、column_geometry、row_segment、cell_shrink、context_decide、align_ref、char_decide、cell_state、group_decision、glyph_near、cell_traits、column_crop、各闸；新增 glyph_candidate_late、glyph_final、table_pre、table_chars 四步，缺省不跑）。出过 v0.1 的册不重跑；其余册升这版从 seal_detect 起重跑。
- **没钉语料的册**（e37df1f68，取代 fa8a88201 写法）：读语料的步把用到的语料表哈希带进指纹，这些册升版后从该步起过期；已钉语料、corpus_dev 的册指纹口径不变。已知影响：全唐文 121–248（无包）、字貫 993dm79nup 24 册（无 main 包）、98y6h42f41 册 3–5；只查了 9 本书，**各书线请自查没钉语料的册**。
- **align_ref.carrier_fn**（CV4 f6be73edb，GUJI-800，协调者 12-23 03:00Z 定随这版过期、不登 code_equiv）：共识升档的 same 不当锚定载体，走候选首位。align_ref 起过期（这版本来 seal_detect 起整链过期，无额外代价）；零差异证据：殿本 vol02 全册、全唐文 005／史記 01 各 14 页关掉共识升档后 4a 产物逐页相同（CV4 本机对照，见该提交说明）。
- **证据只有记录器等价的降闸**（CV4 C-1／C-2 搬家 f4747e3d0 等）：jiazhu_uneven、seg_box、near_pair_noref、group_flow_variant_weak、near_agree 五道样本里没触发，只有记录器等价证据。
- **丢票留痕**：这版起 char_decide/_revgate_dropped.json 在丢 0 条时也写（n=0）。KX／manager 判「丢票 0」改看「文件在且 n=0」。
- **v0.12.15 切过的册**：换到这一版（v0.12.16 的补锚、来源被撤闸都在）。
- **已知问题（这版不修）**：抬头字丢格（layout_raise_gate，殿本 23:119:7「太」，v0.11.37 起就有）；字貫 vol01:113 ocr_ruled 两列并一格（只字貫书层开）；col_kind_strip 缺省关不带缺省开（样本交新架构）。
- **已知问题：册 yaml 的 `expected_cols_pages` 比实际列数多写时会多出穿字竖线**（b13feb329 网格模式补验强印线，v0.12.15/16 没有）：新代码把线对到真印线后，多出的一槽插进字中间。例：全上古文 001 p22、p34 实际 13 列写成 14，p34 多一条 x≈1320–1352 的线；改成 13 即消失（CV1 12-23 核）。**各书线升这一版重跑前，先核自己声明过 `expected_cols_pages` 的页**（同一页的 border_detect、column_geometry、border_detect_gate 三处都要对）。声明正确的页没见此问题。
- **已知问题：真漏整列的页本版仍带不回来**（CV2 12-23 用 rc 抽测三国志、后汉书漏列页，一页都没救回；ai-team domain/CV/A22/漏列页抽测-rc0.12.17-1223/）。漏列页仍要书线写 `vline_overrides`，三史统一重跑前先备好（WYG）。汉书 `pitch_rescue_drop` 等新开关缺省关，不改变这一点。
- **配套**：底库 b44（切 rc 后出，各钉语料的册要改钉）；manager ≥0.8.104。
- 以下「0.12.17 明细」是 dev 上 v0.12.16 之前积累的逐条记录（其中已随 v0.12.14／v0.12.15 发出的条目照旧保留，以上面组成为准）。

### 0.12.17 明细
- **v0.12.15 已知问题补记（12-22 20:25Z，CV2 查因，协调者定不挡）**：41f945647 夹注切割代价项把切线挪进字中部，后汉书 09:50:2:20b「滅」框顶被削；后汉书 09＋三国志 03 共 3,222 列只此 1 列真退步。修法进版面批（CV2）：加「新线不许挪进字内」守卫，后汉书 09、三国志 03、史記 01 两臂回归。后汉书 09 落册前这一列由后汉书线手钉。

- PATCH（12-22，CV3，表格页大列号读口，**指纹无变更**）：`core/spec.py` 单位键与 `products/alt_view.py` 补丁键的列号放宽到 2–6 位（可解析 `p0012c110105s3`）；表格列号常量与拆解放 `core/table_cols.py`（`TABLE_COL_BASE`、`is_table_col`、`table_col_parts`），`clustering/ids.py` 再导出，`table_cut` 改从 core 取；`reading_order_key(cid, col_rank=None)` 加可选名次，`page_col_rank/order_columns` 按版面位置排半文半表页；无表格列的页逐位同旧。

- PATCH（12-22，CV4，**收紧批**，全书生效，收紧；同版还有 `feedback.anchor` 的 `page_sha`（f7b684a9，加字段、判定零变化，manager 要同版））：**4b `context_decide` 上下文为空不再当上下文证据放行**。`gated_ngram` 策略下，同列前文没有已定字（列首、前文都弃权）或决策没用上上下文（`used_context` 假）时，margin 只来自先验，原来照样挂 `source=context` 去走 char_decide 的 context 通道（康熙03 全册 127 格这样，1 格因此放行）；现在弃权（`source=prior`、`char=None`），并在 `DecisionRec` 上留可选字段 `abstain="ctx_empty"`（没有时不落盘）。不新增待审原因码；`oracle_llm`／`prior` 策略不动。起因：GM3 12-22 报「夹注格取不到上下文、空上下文下 AI 文意仍放行」，cv 侧排查（4b/context_rank/ctx_fill/wenyi.context/final_ctx 按格号在本页产物里取上下文，不存在按书文取不到的问题；唯一同型漏洞是本条）。context_decide 指纹变。**12-22 补修**：弃权只管本格、仍按原口径进同列前文（初版连前文链一起断，史記16 回放出 16:90:1:17 曰→日 审→放，后面格丢了真上下文使 hard_pair 护栏失效）。

- PATCH（CV3 12-22，3c 按需触发；**指纹变更：无**（新增两步 glyph_candidate_late／glyph_final 缺省关；context_rank 挪位后产物逐字节不变，已登记 code_equiv，不过期）——旧产物 trigger 为 None 不落盘，其余步指纹不变）：新 kind／步 `glyph_candidate_late`（定字 char_decide 之后只给「未放行＋走弱通道」的格算 3c，产物 `PageCand.trigger={rule,ids,alt_ids,n_cells}`，判缺一律走 `PageCand.expects()`）与 `glyph_final`（按需 3c 并进收尾，同一 merge_cell 重合，产物同 FinalRec）；`context_rank` 挪到 glyph_final 之后（可选上游多了 glyph_final／glyph_candidate_late，产物不在时不进指纹；朱楓林集1 p40–43、脉经2 p1–30 新旧产物逐字节同，已登记 code_equiv），按需书读合并结果，没触发的格记 `why=not_triggered`；触发规则缺省 `post_decide_v2`（反向名单：未放行＋放行通道不在强通道只有 match_ref 的格；v1 弱通道正名单仍可选）；`glyph_final` 带过收尾的 alt_columns；预检 `check_hard` 加按需 3c 冲突（含 alt_cut 同开警告）（与全格二选一、read_3c／fuzzy_replace 拒稀疏、analyzer／final 要同开）。朱楓林集 1 四页重放：触发 7.7%，触发格与全格 3c 逐格相同。方案与口径见 ai-team domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md。
- PATCH（CV3 12-22，3c 按需触发；**指纹变更：无**——两个新步缺省关、旧产物 trigger 为 None 不落盘；`context_rank` 只多两个缺席时不进指纹的可选上游）：新 kind／步 `glyph_candidate_late`（定字 char_decide 之后只给「未放行＋走弱通道」的格算 3c，产物 `PageCand.trigger={rule,ids,alt_ids,n_cells}`，判缺一律走 `PageCand.expects()`）与 `glyph_final`（按需 3c 并进收尾，同一 merge_cell 重合，产物同 FinalRec）；`context_rank` 挪到 glyph_final 之后（**指纹变更：context_rank 起过期**——可选上游多了 glyph_final／glyph_candidate_late，产物不在时不进指纹，已有 context_rank 产物的册只因代码依赖变而判过期，出过 v0.1 的册不重跑），按需书读合并结果，没触发的格记 `why=not_triggered`；触发规则缺省 `post_decide_v2`（反向名单：未放行＋放行通道不在强通道 match_ref/ref_lib/ref_lib_coord/follow_ref 的格；v1 弱通道正名单仍可选）；`glyph_final` 带过收尾的 alt_columns；预检 `check_hard` 加按需 3c 冲突（含 alt_cut 同开警告）（与全格二选一、read_3c／fuzzy_replace 拒稀疏、analyzer／final 要同开）。朱楓林集 1 四页重放：触发 7.7%，触发格与全格 3c 逐格相同。方案与口径见 ai-team domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md。
- PATCH（CV3 12-22，3c 按需触发；**指纹变更：无**——两个新步缺省关、旧产物 trigger 为 None 不落盘；`context_rank` 只多两个缺席时不进指纹的可选上游）：新 kind／步 `glyph_candidate_late`（定字 char_decide 之后只给「未放行＋走弱通道」的格算 3c，产物 `PageCand.trigger={rule,ids,alt_ids,n_cells}`，判缺一律走 `PageCand.expects()`）与 `glyph_final`（按需 3c 并进收尾，同一 merge_cell 重合，产物同 FinalRec）；`context_rank` 挪到 glyph_final 之后，按需书读合并结果，没触发的格记 `why=not_triggered`；预检 `check_hard` 加按需 3c 冲突（与全格二选一、read_3c／fuzzy_replace 拒稀疏、analyzer／final 要同开）。朱楓林集 1 四页重放：触发 7.7%，触发格与全格 3c 逐格相同。方案与口径见 ai-team domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md。
- PATCH（CV4 12-22，三国志 己已巳错放 29 格，对所有书生效；**指纹变更：char_decide 起过期（`utils/ji_yi_si_clf` 代码哈希、`config/groups/jys/rules.yaml`），jys 组 L1 规则改动；只会放→审或改成对的字，翻转清单见 ai-team `domain/CV/CV4/三国志己已巳错放成因-2026-12-22/`**；应随 v0.12.13，不进 v0.12.12）：①「前天干→巳」加干支合法性——天干＋巳只有 乙丁辛癸 成干支；「戊己校尉／戊己土」戊＋◎ 判己；甲丙庚壬＋◎ 只排除巳、不判己；②删规则 `jys-已+不有稱先屬在言引別别編全入改`（三国志放 57 错 6）；③「已經类」去掉 故／非（放 162 错 3，全是 已+故／非）。三国志 1112 格已放行己已巳回放：放→审 67（约 17 是错放，约 50 是对的已+有／在被连带退回，靠 L2／near-wenyi 接）、换字 10（戊己 巳→己 9 格＋11:147:5:16 巳→已，全对）；汉书 10／30 册 2＋4、后汉书 05／20 册 2＋1、史記 03 册 2、全唐文 031 册 4 放→审。
- PATCH（CV4 12-22，CV2／GM2 来信，随 v0.12.14；**指纹变更：align_ref 起过期（页产物多键，旧键逐字节同，不登 code_equiv）；下游只有 cell_state、group_decision、seed_admit（本来就随 v0.12.16 过期），开了 open_set_ref／ref_guard 的册 4b 也会重算**）：`PageAlignRef.col_ref_len`——整理本每列字数 `{列号:{n,n_c,n_a,n_b,line,skip_before,src}}`，给 GM2 换包拦截（列尾字被削时看出整理本该有几个字；格数＜n 必拦）和 CV2 整列漏切监控（`skip_before`＝相邻两列间整理本跳过的字位数）。n 为 null＝不知道，圈号列／夹注猜切 a、b 写 null，没键＝判不出。后汉书 01 实测 1368 列有键、1342 列 n＝格数、7 列格数＜n（真短列）；汉书 05 的 153 列 n 全＝格数。字段见 doc/参考/跨板块接口.md 第十三节。
- PATCH（CV4 12-22，CV2／GM2 来信，随 v0.12.15（主线下一版；三史补丁 v0.12.14 不带）；**指纹变更：align_ref 起过期（页产物多键，旧键逐字节同，不登 code_equiv）；下游只有 cell_state、group_decision、seed_admit（本来就随 v0.12.16 过期），开了 open_set_ref／ref_guard 的册 4b 也会重算**）：`PageAlignRef.col_ref_len`——整理本每列字数 `{列号:{n,n_c,n_a,n_b,line,skip_before,src}}`，给 GM2 换包拦截（列尾字被削时看出整理本该有几个字；格数＜n 必拦）和 CV2 整列漏切监控（`skip_before`＝相邻两列间整理本跳过的字位数）。n 为 null＝不知道，圈号列／夹注猜切 a、b 写 null，没键＝判不出。后汉书 01 实测 1368 列有键、1342 列 n＝格数、7 列格数＜n（真短列）；汉书 05 的 153 列 n 全＝格数。另给一格都没有的列写 `src="col_empty"`＋整理本该有的字数（整列漏切监控读它：汉书 18 p86 第 1 列 21 字、第 4 列「飛也」2 字，23 p6 左缘列，12／13 册成对拆列都报得出；整页错一列、整页没坐标对位的页读不到）。字段见 doc/参考/跨板块接口.md 第十三节。
- PATCH（CV4 12-22，CV2 来信，**归 v0.12.15**，与 col_ref_len 同批；**指纹变更：无——align_ref／coord／fill 已登 code_equiv（脉经5＋后汉书05 各 6 页逐字节同，底库 b43，不带 DRIFT）；CV0 12-22 定放下一批「按页参数」，不进 v0.12.15**）：嵌套小注（两字母子列，如 `18aa`/`18ab`，脉经 5:56:3）不再让 align_ref 整页崩：`align_ref._slot_of/_sub_of`、`align_ref_fill._slot/_sub` 改走 `align_ref_coord.cell_slot_sub`（口径同 `utils.cellkey.split_slot`，自带一份是为了不给 align_ref 新增 code_deps）；坐标对位 `column_units` 遇嵌套子列整列放弃、走文字对位。单字母格号行为不变：脉经 5（6 页）、后汉书 05（6 页，含坐标对位）旧/新 align_ref 产物逐字节同。第四步其余只认单字母的地方（`feedback/lookup.py` 强制夹注读口、`clustering/rare_panel.py`、`glyph_vis.skip_half`、`seed_admit_cell_state` 夹注不匀判）未动，见 ai-team domain/CV/A24 嵌套小注审计。
- PATCH（12-22 CV2，随 `blank_column_bars` 缺省开，不加开关）：`row_segment` 整列内容窗本无字墨（`_blank_column`）而弹性 DP 有解、却出了非空格时，改出空栏格网（列旗 `blank_column`）。成因：页周期对了（`period_frame_check`、卷题叶页不再因旧 col_kind_pages 整页跳过）后 DP 有解，版框下沿残墨成了一格（后汉书 02:70:5/6、74:1/5/6、130:6，04:48:5/6，20:2:4/5；01:184:2/4）。后汉书 02 全册、01 全册有／无本改对照只动这些空栏误格（02 变 6 列、01 变 2 列，均 1→0 格），列尾「一」不动。会改产物（指纹随 row_segment 变）。

- PATCH（CV1 12-22，汉书整列漏切；**缺省关，缺省逐字节同，已登 code_equiv**：汉书 12 册 6 页含 p6/12/30/44 逐字节同）：新增 `border_detect.pitch_rescue_drop`（缺省 0＝关，不进参数 dump）。列距救援按原线数拟不出时，再少 1..N 条线重拟（外列带放宽到 1.6 倍列距、合格旧线容差 14px）。动因：夹注页两行小字的中缝被当界行探出，一整列劈成两个半列、线数虚多，按原线数怎么拟都进不了列宽带，切字兜底判「假竖线劈开的半列」整列 0 格（汉书 12 册 6/12/14/30/38/44/46、13 册 24/26/32 页，WYG／CV2 清单）；开 2 后这 10 页列线全拟对（9→7–8 列、列宽都在 0.9–1.1 倍内，右缘外列 1.45 倍照收）。**只许去掉「劈半列的中缝」**（`only_split_seams`：被去掉的旧线必须是内线、两侧半列都窄过 0.8 倍列距、两宽之和 0.8–1.2 倍列距）：先前的版本会把汉书 12 p40 末尾 70px 书口条并进邻列、丢掉一整列正文，已修。开的话列数会变少、列号移位，人钉列级切分按列号认的书要先核。
- 路径→sha 表（`guji corpus/model/font registry`）重写时，旧表登记而本机缺文件的条目原样保留并报 `RegistryMissingFiles`，不再静默少写（12-22 a275e8c69 漏掉殆知阁两条，17e72e7fb 补回）；真要删传 `drop_missing=True`。不进指纹。

- PATCH（CV1 12-22，汉书整列漏切；**缺省关，缺省逐字节同，已登 code_equiv**：汉书 12 册 6 页含 p6/12/30/44 逐字节同）：新增 `border_detect.pitch_rescue_drop`（缺省 0＝关，不进参数 dump）。列距救援按原线数拟不出时，再少 1..N 条线重拟（外列带放宽到 1.6 倍列距、合格旧线容差 14px）。动因：夹注页两行小字的中缝被当界行探出，一整列劈成两个半列、线数虚多，按原线数怎么拟都进不了列宽带，切字兜底判「假竖线劈开的半列」整列 0 格（汉书 12 册 6/12/14/30/38/44/46、13 册 24/26/32 页，WYG／CV2 清单）；开 2 后这 10 页列线全拟对（9→7–8 列、列宽都在 0.9–1.1 倍内，右缘外列 1.45 倍照收）。**只许去掉出带列之间的假线**（`only_split_seams`：被去掉的旧线必须是内线，且两侧旧列宽都出了内列带——劈半列的中缝两侧都窄、假线挑在两宽列之间两侧都偏宽；两侧有一列合格就不收）：先前的版本会把汉书 12 p40 末尾 70px 书口条并进邻列、丢掉一整列正文，已修。**最外一格没有字墨（扣掉粗框条后）就不凑列**：三国志 13:58、18:30 实有 7 列、第 8 格是外框边距，现在拟出 7 列。开的话列数会变少、列号移位，人钉列级切分按列号认的书要先核。
- PATCH（CV2 12-22，文渊阁续攻第 2 项；缺省不用，缺省逐字节同，已登 code_equiv：后汉书 08 八页 row_segment 逐字节同，指纹不变）：字间界线判官支持两通道（灰度反相＋跨线连通块提示，`boundary_net.patch2`／`cross_hint`；权重第一层输入通道数决定走哪条，v1 不变），新权重 `models/boundary_net_wyg_v2`（后汉书／汉书／三国志生产切分当银标跨册训，金标页全排除；`scripts/train_boundary_net.py` 加多源 `--src`、墨上负样本、`--exclude`）。**结论：不建议开**——金标列逐线 AUC v1 0.845→v2 0.853，但后汉书 cut-bench 四册 483 金标列用 row_segment 重切：v2@p=0.05 翻 42 列、金标对得上的 +4／−6；p=0.25 更差（01／02 册翻 12 列 +1／−3，v1 自己翻 4 列）。所以 `boundary_net_p` 不提到 0.20–0.35，缺省仍 shiji_v1／0.05。未做「逐线 bnet_score 落产物」：改 row_segment 产物形状要先通知 CV3／CV4／A30／CV0，而 cut_gate 的列判官已自己按格线算界线分，没有收益就不动格式。
- 网格模式补验强印线（`seg/grid.verify_slots(wide_tol_frac)`，随 `grid_text_fit`，border_detect 起过期，2026-12-22，CV1）：版框对两端等分出的槽与真印线逐槽错开（累计 >槽容差）时，窄搜全验不上、整页退成插值（全上古文 001 p45 左半淡虚线界行 score 590–890，插值线离印线 17–100px；目录页 p22/p34 插值线落在字列中间）。现从已验线按局部列距往开口段逐槽找强印线（分数 ≥8×min_score、不与已有线挤在 0.6 列距内，找不到就停）。001 全册 176 页变 23 页（p45 103px、p22 205px、p34 160px、p8 71px 等），线上平均墨覆盖 23 页均不降（p45 0.18→0.66、p22 0.52→0.79），看图 p22/p34/p45/p75/p76/p88 线落到印线上；p74/p118/p137 不动。

- PATCH（CV1 12-22，汉书整列漏切；**缺省关，缺省逐字节同，已登 code_equiv**：汉书 12 册 6 页含 p6/12/30/44 逐字节同）：新增 `border_detect.pitch_rescue_drop`（缺省 0＝关，不进参数 dump）。列距救援按原线数拟不出时，再少 1..N 条线重拟（外列带放宽到 1.6 倍列距、合格旧线容差 14px）。动因：夹注页两行小字的中缝被当界行探出，一整列劈成两个半列、线数虚多，按原线数怎么拟都进不了列宽带，切字兜底判「假竖线劈开的半列」整列 0 格（汉书 12 册 6/12/14/30/38/44/46、13 册 24/26/32 页，WYG／CV2 清单）；开 2 后这 10 页列线全拟对（9→7–8 列、列宽都在 0.9–1.1 倍内，右缘外列 1.45 倍照收）。开的话列数会变少、列号移位，人钉列级切分按列号认的书要先核。

- PATCH（CV2 12-22，Sheldon 12-21「文渊阁切分框架」续攻第 1 项；缺省关，缺省逐字节同，已登 code_equiv：后汉书 08／09 共 10 页 cut_gate 产物逐字节同，指纹不变）：文渊阁列级怀疑分 `models/cellq_v2/col_wenyuange.json`（`quality_calib: wenyuange` 才用）。**特征 COL_FEATS_W 6 维**：按格线四边形框（不是紧框）过 cellq_v2 的 top1／t_max／s_max，加 `boundary_net_shiji_v1` 在相邻两格之间那条线上的最低分与低分线数，加线上墨占比；`gates/cell_quality.py` 的 `w_features`／`score_cols_w`（训练与 cut_gate 同一份），`cut_gate._w_wrong`。`col_score`＝1−切错概率（先验 4% 校过；1115 列分组 CV 外推：p≥0.10 报 171 对 93〔召回 72%、查准 54%；其中 cut-bench 页报 55 对 20、召回 20/28〕，p≥0.30 报 69 对 46〔查准 67%〕；金标里坏列占 12%，cut-bench 页只 3%，查准随之降），`col_quality_low` 仍按 `quality_col_flag` 0.15。要装 `boundary_net_shiji_v1` 权重；缺了报错。训练：`scripts/fit_col_wenyuange.py`（1115 列／129 坏：后汉书 cut-bench＋hhs-colcheck-1215＋colcheck-1216-17 文渊阁份；分组 5 折 CV AUC 0.89，cut-bench 页 0.90；cb 外训练→cb 页测 0.875）。**未做到文档 §5-1 的「90% 召回下查准 31%→≥75%」**：列级分类上限 AUC≈0.89，坏列在 cut-bench 页只占 3%，90% 召回时查准约 9%（见 ai-team domain/CV/A22/文渊阁切分质量模型-2026-12-22/）。文渊阁组层待 CV0 写 `cut_gate.quality_calib: wenyuange`（最低 cv＝带本条的版本）。

- PATCH（CV4 12-22，**收紧批**；**指纹变更：char_decide 及下游过期**——`seed_admit_*` 代码与参数变，缺省开的新开关不进参数 dump，不登 code_equiv；纯收紧，只会放→审）：① `seed_admit.iron_near_pair_gate` 缺省开：iron 通道放行字与同格近形候选（氏氐、木本、正止、末未四对）库匹配分差 <0.005 且整理本对位字≠放行字 → 退待审（doubt `iron_near_pair`、`evidence.iron_near_pair={partner,gap,ref}`、原因沿用 near_form_guard，**没有新原因码**）；文意站放行字这边则放回（4b `source=context` 的真文意 margin≥0.10，或字组解 ctx 强证据 pick=放行字；库判同 db_same 不算文意）。日曰、予子、己已巳 不进闸。起因：康熙03 库 seed 刻例笔画被框裁，4 格 iron 近形对错放（正／止、氐／氏、本／木）。回放（有字形库）：康熙03 6 页 2108 格 放→审 3（37:2:19a 正、39:5:9a 氐、51:2:6b 本，全是真错）、审→放 0、换字 0；殿本 49 册 6 页 1024 格、殿本 64 册 3 页 475 格、史記 16 册 8 页 1947 格、汉书 34 册 5 页 1014 格 全部不变（样本少，这几页是此前被拦格所在页，现行代码下已改走字组／文意，闸不再触发；不推比例）。② 评测停下：`eval/decide_bench/env_check` 查字形库索引缺／空（不认 `GUJI_ALLOW_MISSING_GLYPH_DB`）；`preflight` 把 `glyph_db` 现状写进 `<产物根>/<册>/_deps.json`；`pack_flip` 两臂库缺／空／刻例数不同退出 2（`--allow-lib-diff` 放行，只提醒）。起因：库缺时 iron／库匹配悄悄不触发，同日两次「通道没触发却报 0 翻转」。
- PATCH（CV4 12-22，**收紧批**，全书生效；**指纹变更：char_decide 及下游过期**——`seed_admit_*` 代码变，缺省值不进参数 dump，不登 code_equiv；只会放→审）：① `seed_admit.iron_ordinal_hold` 缺省开（写 false 才进 dump）：iron 通道放行的 干／千，同列前一格是 第／卷，或放行字是 干 且同列紧邻前／后一格是 一至九（千不管数字：三千、千二百是对的）→ 退待审（doubt `iron_near_pair`、`evidence.iron_near_pair.ordinal=True`、原因沿用 near_form_guard，没有新原因码）；不看整理本、不看文意（「第十」「卷十」固定搭配）。起因：脉经1 第十二～十五 4 格原图是「十」，rc 臂字形库新增 干 刻例后 iron 成对判别选了干（1:12:2:11、3:10、4:11、5:11）。离线重放（全唐文 15 册、汉书 10/13/17/30、后汉书 05/20/31、脉经 v1–v6、史記03 等已有包的 iron 放行格 117＋脉经 rc/base 55；三国志无本机包）：序数位拦 6 格——脉经 4 格（原图十）＋全唐文 040:203:4:13（二＋干）、099:96:7:17（五＋干），原图都是千／十、6/6 是真错放，误退 0；各包里全通道的 干 近 第卷／数字 格只有这 6 格；② `seed_admit.iron_pair_gap`（`_iron_near_pair_pass(any_gap=…)`）把近平手闸推广到任何字对（候选里另一字 cov≥0.99 且差<该值），**缺省 0＝关**：重放 18 格新增转审，看图 11 格（千干 8、文丈、天夭、大太）全是放对的、0 错，不开；脉经 v3 攴／支 7 格无原图未核。有错放证据再按对开。
- PATCH（CV4 12-22，全书生效；**指纹变更：char_decide 起过期**，缺省值不进参数 dump；只会放→审）：`seed_admit.group_flow_variant_weak_margin` 缺省 0.10（0 关）：`group_flow` 放行的格，放行字在字组里有登记异体伴字、整理本对位字≠放行字（含无对位）、且撑放行字的解法（ids 笔画解）margin 全 <0.10 → 退待审（doubt `iron_near_pair`、`evidence.iron_near_pair.weak_group=True`、原因沿用 near_form_guard，无新原因码）。起因：脉经1 1:5:6:12 原图刻「敘」，字组 xu（叙敘）ids 解分差仅 0.044，被 group_flow 放成「叙」（v0.12.12 是待审敘；rc 现头 41f945647 的 side_cut_keep_blobs 使格框多带回笔尖后字形分变）。重放：本机已有包 group_flow 异体放行 438 格，拦 4 格（全唐文 092:160:3:9、111:41:4:11、脉经 6:23:12:13、脉经1 1:5:6:12），别的撑字 margin 都 ≥0.10；rc 现头脉经1 p5/p12/p34 复跑：叙、十→干 都不再放。回归：tests/decide/test_group_flow_variant_weak.py。
  回归：tests/decide/test_iron_pair_any.py（11 条）。
- PATCH（CV3 12-22，CV0 来信：给形近字组登记表加版本；随 v0.12.16 与收紧版、新底库同出，不赶 v0.12.14；**指纹变更：钉了语料的册，group_decision、glyph_agree、glyph_near、glyph_analyzer 起过期一次（整步多带 `corpus-<清单哈希>`；没钉语料的册不变），出过 v0.1 的册不重跑**）：①`config/near_groups/*.json`（v2、shape_pairs、type_override、handling、wenyi、registry）进底库清单（`corpus_pin.ITEMS` 组 `near_groups`，`config/corpus-registry.json` 同步重生），改表就要出新底库号；②读登记表的步补进 `CORPUS_STEPS`（cell_state 核过不读，不列）；③旧底库（b42 及以前，清单里没有登记表）遇到登记表文件只提示、不拒跑；新底库登记了就严格比对；④`CorpusDrift` 报错里写明装着的 cv 对应哪个底库号（「先 guji corpus pin --global-ver NN」）。**升这版要同时钉新底库 bNN**；登记表内容冻结到 v0.12.16，之后改表攒着随新底库号一起出。没钉语料的书仍读活表（不受清单约束）；读钉住的旧快照暂不做。manager 读同一张表的地方待 GM2、GM3 对齐。
- PATCH（CV1 12-22，CV2 报全上古文 001 右缘第 1 列窗偏右；**指纹变更：border_detect 起过期**，seg.grid／seg.lines 在 code_deps；只有开着 `fat_edge` 的册（全上古文套书层）产物会变，其余册逐字节不变但仍判过期；不登 code_equiv 因 001 等会变）：`fat_edge` 两处收紧——①`refit_fat_edge` 候选分数 < 40 的宽带（字带／弱候选，001 p154 右缘宽 142 分 10 倾角 −0.035）不改倾角；②网格选槽的「挪到内缘」只试离页边 ≤ 0.17×页宽的候选（001 p76 右缘 b 离页边 882px＝正文字带，被挪内缘 59px）。001 抽样 38 页偏移均 0.0303→约 0.027，p76/p154 回到关 fat_edge 的值，p161 col13 等 fat_edge 收益页不变；p8 因同类坏候选从「误挪内缘反而更好」回到关的值（0.044→0.061，根因是版框对选了字带，待另修）。试过「并列取内缘」（p120 0.078→0.039）但追加 17 页均值变坏（0.0303→0.0397，p137 0.029→0.142），不采用。

- PATCH（CV2 12-22，GM2 换包丢「一」；**指纹变更：column_end 起过期（`impl.keben.column` 代码哈希；缺省开的新开关不进参数 dump）**，不登 code_equiv）：`column_end.inset_char_veto` 缺省开——上下端 d 档（内缩线）否决：离端点 >0.10 带宽、厚 ≥0.06 带宽、跨度 <0.75 带宽、峰 <0.8 的一段墨认作字的单画，不当版框整段削掉。根因：文渊阁组层 `top_layers: 1` 后窗口顶落在内框线上，列首「一」「二」「三」离窗口顶 40–80 行，旧 d 档（`inset_look`=70 行内、厚 ≤30 行、峰 ≥0.15）当内缩版框削掉，后汉书 01:168:7「各一等」换包后成「各等等」、182:6「十一月」成「十月月」（列首一笔没了，下一格补成重复字）；同类还有首笔被削的死、元、鹿、辰、立。后汉书 01/02/05/32 四册全册 column_end 开／关对比：只翻 19 列上端（01:2、02:11、05:4、32:2），逐列看图全是字，重切后 7 列补回丢格、12 列补回首笔，格数其余不变；真框（峰 ≥0.82、跨度 ≥0.88，60+ 端口）与下端全不动；汉书 02 全册 1552 列 0 变。书层写 `column_end: {inset_char_veto: false}` 回旧行为。**不能按页混用（12-22 读 guji-manager `ops/pack_purity.py`、`datastore/packs.py` 核）**：存包纯净性按严格口径（`code_ok=False`）数「代码或版本变了」的页，本项是缺省开的代码改动、没有页级开关能把别页钉回旧行为，按页重放后没重放的页在 column_end 起各步全判代码过期，包记 `purity.code_mixed`，`pack promote --main` 拦（只能 `--why` 硬标，不要）。所以后汉书 01/02/05/32 与三国志 01 要用含本提交的版本（v0.12.15）**整册从 column_end 起重放**再存包标 main；按页重放只可当预览（不落库）。

- MINOR（12-21 文渊阁切分系统性优化，**全部修复缺省开、全局生效**；六书 `cut-bench` 285 列基准验证：总 L1 `85.61%→91.58%`、L2 `76.84%→84.56%`〔**+22 变好 / 0 变坏**〕、split `376→154`〔**-59.0%**〕、lost `18→11`；殿本／全唐文／朱楓林集零回归，脉经 L2 `75.00%→87.50%`〔+6/-0〕，汉书 L2 `63.29%→79.75%`〔+13/-0〕，史記 L2 `69.81%→75.47%`〔+3/-0〕）：
  - **指纹变更（CV0 12-22 06:0xZ 补记，CV2 核）：fc01bc8→6d788f3 有 7 步指纹变——column_warp、column_band、column_geometry、row_segment、cell_shrink、column_gate、cut_gate，未登 code_equiv；用这一版的册从 column_warp 起过期。** 本笔来源未确认、标 MINOR，等用户定是否进版；在那之前发版线不带它，dev 头上 05:14Z 之后的切分对照都混有这 7 项。
  1. **页级周期短列防护 + `column_geometry.period_frame_check` 缺省开（0.12）**：`estimate_shared_period` 过滤不足自相关窗口（`< lag_lo + 20`）的短列，优先取跨度 `≥ max(2*lag_lo, lag_hi+20)` 的长列；`column_geometry` 在计算 `n_raised_hint` 之前先以非抬头正文列版框字距中位数对账（≥3 列一致且向下偏离 >12% 时纠正），消除稀疏卷首页整页假 `n_raised_hint=2`。
  2. **`row_segment.no_table_raise_guard` 缺省开 + 切线总墨量平局判据**：无表列在非台阶抬头（`border_top<=1`）且矮碎格与劈字打平时，若不抬头版内部切线总墨量至少低 0.08 列宽则取不抬头版，消除微偏周期导致的正常列假 `n_raised_hint=1`（同时 100% 保护殿本真抬头列）。
  3. **正文末格纯白底边裁剪**：`segment_column` 分类后仅对 `bar_y is None` 且高 `>1.30×period` 的正文整字（`char`）末格，回收 `column_end` 抹除下双线版框留下的纯白边至 `max(y0+period, y_end+max(6, 0.08×period))`（不动夹注与末字笔画；vol02 196 条内部切线金标 0 变）。
  4. **`boundary_net` 目标线置信度护栏（`P_NEW_MIN=0.50`、`SWAP_P_ADD=0.50`）并缺省开**：目标候选线判官分须 ≥0.50 才允许挪线，彻底消除跨字体粗墨刻本误挪（朱楓林集／脉经 0 回归），`boundary_net="boundary_net_shiji_v1"`／`boundary_net_mixed=True`／`boundary_net_swap=1` 缺省开（缺 torch 或权重时自动降级为关）。
  5. **双行夹注 2D 竖缝与连通块切割代价**：`seg.seam` 新增 `find_vertical_seam`，`fit_row_cuts` 新增可选 `cut_cost`/`cut_w`；`jiazhu_rows` 沿 2D 竖向折缝隔离左右两行墨投影并叠加归一化 `cut_cost_profile`。
  6. **已验证零回归开关统一缺省开**：`column_warp.head_extend=360.0`、`column_band.side_cut_keep_blobs=True`、`row_segment.{period_frame_check=0.12, tall_cell_veto=1.55, short_cell_veto=0.55, short_cell_retry=True, end_ink_absorb=True, thin_strip_fix=True, forced_jz_net_veto=True, jiazhu_wide_guard=True, jiazhu_seam_snap=0.10}`、`cell_shrink.{patch_line_erase={}, jiazhu_tail_whole=True, jiazhu_empty_half=True}`、`cut_gate.seam_band_erase=True`（并保留页首尾 3%/12px 边缘避免遮蔽 `cell_end_frame`）。
  7. **`cut_gate` / `cell_quality` 特征扩展**：新增 `COL_FEATS_V2` / `col_feats_v2`（补齐夹注半格高统计、相邻正文格高非对称度 `adj_h_asym_max`、首尾格高与夹注占比），`load_calib`／`col_wrong_p` 同时兼容 v1/v2 系数表；332 列文渊阁人工金标纯几何 5 折 AUC `0.5779→0.5909`。测试：`tests/cut/test_wenyuange_seg_opt.py`。

- row_segment `dp_fail_ink_cut`（缺省开）：弹性 DP 无解的短列（墨段≤8、墨占列高≤60%）按墨迹分格，不再整列 0 格；列旗 `dp_fail_ink_cut`，需人核。后汉书 09:36:4、09:37:7、11:165:6、26:103:6、29:5:6 救回。指纹变更：row_segment 起过期。
- PATCH（CV1 12-22，用户 12-21 令；CV0 定并入 v0.12.17；**指纹变更：border_detect 起过期**，出过 v0.1 的册不重跑）：`border_detect.col_ink_recenter` 改**缺省开 0.07**（含 rev 6 判据：旧线斜率大体一致只有个别离群时不整页重定；非 body 页不触发；`INK_CENTER_REV`＝6；关写 0；缺省值不进参数 dump，开着时 dump 带 `col_ink_recenter_rev`）。只在网格模式（column_grid）执行：全上古文淡界行页触发（023 目标 21 页偏移 0.114→0.068，001 p137 变好，003 p25 修后不动）；脉經、殿本、康熙字典、朱楓林集 0 页触发，三国志（grid: free）、史記、全唐文非网格不执行。书层没有写过 col_ink_recenter 的书（已查 SGW 001/002/003/023/024 等）。

- PATCH（12-22，CV2，**归 v0.12.15**，CV0 12-22 定；题名列两处，对所有书生效；**指纹变更：row_segment 起过期**（文渊阁 wenben 册：row_segment 依赖含 `impl/wenben/roster_segment.py`，随 12afaff6 同列）；②另使开着 cover_tpl_dp 的册过期）：①`roster_title_dp` 的题名列（整理本一整段 6–9 字）里有噪点格（印泥／污点切出的格，去斑后一点墨也没有）占着名额、真字被挤并时，按去斑后的墨带重建块再凑成字数（`_noise_cell_refit`；每块有墨、格高离群不比原来多才用，没有噪点格的列不碰）。汉书 07:2:3「漢蘭臺令史班固撰」列首三块斑点各成一格、史班固撰并格 → 8 字 8 格；后汉书 8 册标题页 492 列逐格同、救回 20:63:3、26:141:3 变好、0 变坏。②`cover_tpl_dp` 加 `cover_tpl_max_bar`（缺省 8，0＝不查）：列里有高于 8 字身、宽不到 0.5 字身的竖条连通块（版框黑条，`tpl_dp.thin_bar`）就不用 DP（三国志 08:9:1，6 个窗压在黑条上，条高 16 字身，好列最高 3.12（汉书 40:2:1 窄印泥条）；`tpl_dp.REV` 3→4，开着 cover_tpl_dp 的册判过期）。三国志 67 个卷首页 536 列只有 08:9:1 变，汉书 53 册卷首页 34 列 cover_tpl 抽看无误切。试过「窗外有成片墨就退回旧切法」守卫：后汉书 08:3:1、03:127:1 这类好列窗外有 0.13–0.19 字身² 的印泥大块，会把对的 DP 退成错的旧切法，已撤。

- PATCH（CV1 12-22，补 bottom_bar_reslope 竖线验证；**指纹变更：border_detect 起过期**，bottom_bar_reslope 缺省开的册本来就过期，不额外过期；关着它的册产物逐字节不变）：`bottom_bar_reslope` 原先把挪过的下框交给追墨／折线拟合，竖线被带偏（全上古文 001 有 38 页竖线与关开关时差 >3px，最大 39px，p80 第 5 条贴到「民之所欲」字边）。现在追墨拟合仍用没经 reslope 的下框，reslope 只挪下框本身（`impl/keben/border.py` 的 `bottom_bend`）。001 这 38 页竖线与关开关逐位相同、下框与原 reslope 结果相同。

- PATCH（CV2 12-22，对所有书生效；**指纹变更：column_geometry 起过期**，只加页旗不改切分）：整页被 column_geometry 拒、而列窗墨占比中位 ≥0.03（不是空页）时，页旗 `page_rejected_with_ink` 点明「整页 0 格但原图有墨」及拒因，并按列内通栏横线道数（median ≥3）区分「疑表页（登记 page_kinds.table）」与「界行探偏」（汉书未登记表页 15 页：13 页认出疑表页，14:141 界行探偏）（汉书 14:141、三国志 13:58／18:30：界行探偏、列宽异常列占多数，页级先验定不出，此前整页 0 格无告警）。回退算法（均匀列距拟合）属 border_detect，另议。
- PATCH（CV1 12-22，SGW 看图 003 p25 判 recenter 变差；**指纹变更：border_detect 起过期**，只对开着 `col_ink_recenter` 的册＋触发页，`INK_CENTER_REV` 5→6）：`seg.ink_center` 加判据——内界行里斜率与页中位斜率相差 ≤0.01 的占比 >0.8（旧线大体一致、只有个别离群；003 p25 14 条里 3 条离群）且列宽没出带时不整页重定。全上古文 023 的 21 个目标页逐位同 rev 5（竖线 0 变），001 p137 仍重定，003 p25 不再动。001、003 全册按缺省只各有 1 页满足 recenter 触发，SGW 报的 001 70 页／003 39 页竖线差不是 recenter（CV1 本机复现不了，来源待查）。

- PATCH（CV2 12-22，对所有书生效；**指纹变更：row_segment 起过期**，缺省开 `blank_column_bars`，写 false 关）：空栏列判空先去掉细长竖条连通墨（界行残段、虚线框边，宽 ≤0.13 字宽且高 ≥0.6 字宽，或高 ≥1.2 字宽且笔画填充 <0.3），去竖条后判空的列即使弹性 DP 有解也出空格网（列旗 `blank_column`，去掉 `layout_frame_junk` 旗）；此前这类列中间的竖线被表认成字、cell_shrink 切成字块出待审卡（汉书 27:119:6，汉书01线）。
- PATCH（CV1 12-22，CV0 要求；**指纹变更：border_detect 起过期**，同 bottom_bar_reslope 缺省开那条）：`bottom_bar_reslope` 不动册配置 `page_kinds.cover` 点名的书衣／封面／空叶页（全上古文 002 p1、p168 曾被挪 164px；005 p1 5696→5859 回到关着的值）。

- PATCH（CV4 12-22，三国志 己已巳错放 29 格，对所有书生效；**指纹变更：char_decide 起过期（`utils/ji_yi_si_clf` 代码哈希、`config/groups/jys/rules.yaml`），jys 组 L1 规则改动；只会放→审或改成对的字，翻转清单见 ai-team `domain/CV/CV4/三国志己已巳错放成因-2026-12-22/`**；应随 v0.12.13，不进 v0.12.12）：①「前天干→巳」加干支合法性——天干＋巳只有 乙丁辛癸 成干支；「戊己校尉／戊己土」戊＋◎ 判己；甲丙庚壬＋◎ 只排除巳、不判己；②删规则 `jys-已+不有稱先屬在言引別别編全入改`（三国志放 57 错 6）；③「已經类」去掉 故／非（放 162 错 3，全是 已+故／非）。④「至人無己」例外（全唐文 QTW 查出 1–120 册该规则放 222 格错 19，另「無＋已」业已类 1 错）。回归样例加入全唐文 18 格（`tests/decide/test_jys_1222_qtw.py`）。⑤书名《庚巳編》例外（殿本总目 ZM 查出 2 格，庚＋巳在书名里是对的）。同日补：重生成 config/corpus-registry.json（改 jys rules.yaml 必须重跑 `guji corpus registry`）。三国志 1112 格已放行己已巳回放：放→审 67（约 17 是错放，约 50 是对的已+有／在被连带退回，靠 L2／near-wenyi 接）、换字 10（戊己 巳→己 9 格＋11:147:5:16 巳→已，全对）；汉书 10／30 册 2＋4、后汉书 05／20 册 2＋1、史記 03 册 2、全唐文 031 册 4 放→审。
- PATCH（CV4 12-22，对所有书生效；列旗不出时逐字节不变，已登 code_equiv（相对 _agree 修法之后的状态），指纹随上一条 align_ref 起过期）：左行单行小注参照压平——`align_ref` 读到列旗 `jiazhu_left_solo:<首格>-<末格>`（row_segment 出，CV2）的列，把整理本里与该段对应的夹注（字数与旗段格数相差 ≤max(2,20%)）按读序压平成「a 空、b 为字」的单元（`align_ref_coord.left_solo_line`），格这边只有 b、一格一字，几何对位和 `coord_dp` 就能逐字配上；不压平时光盘版没有 `|` 的小注被劈成前半右行、后半左行，b 格会拿到左半的字。没有旗不动。证据：后汉书（文渊阁）06 全册 198 页、殿本 04 夹注最密 12 页 align_ref 逐字节相同。
- PATCH（CV4 12-22，对所有书生效；**指纹变更：align_ref 起过期（本版 align_ref 本来就因其它改动过期，不多一次重算）。后汉书 7 册、殿本 4 册、汉书 3 册共 14 册 align_ref 实测与 5184d53 逐字节同，但新分支在真书上确会触发（每册 2–32 次），其余册与字貫未验，故不登 code_equiv**）：`align_ref_coord._agree`／`_dp_score` 整理本 a 空（guji-markdown 左行单行小注新写法 `<|字…>`，右行空）时不再给 a 侧「空＝空」白送一分。起因：没有 a 的格单元 carrier a="" 与 ref.a="" 相等记吻合，整列只有 b 的 N 个单元白得 N 分，凑够 `COORD_DP_MIN_AGREE`／`MIN_FRAC` 会让错位的坐标对位被认。`parse_lines` 对 `<|…>` 本来解析正确，未改。证据：后汉书（文渊阁）06 全册 198 页、殿本 04 夹注最密 12 页 align_ref 对 5184d53 逐字节相同（对位变化 0 格）；新写法整理本出现后语料变，该册 align_ref 本来就会过期。
- PATCH（12-22，CV2，**只改轮检侧 eval/seg_screen_run.py，不碰产物、不动任何步指纹**）：cover_tpl 题列的「漏切head」也放宽（与 c5e2b636 对 tail 的放宽同口径）：墨量占字格墨中位 <0.6 的列首斑点（印泥／污点）不报，真丢首字墨量≈一整字仍报。汉书 42:2:2（p2「前漢書卷八十」6 字一格一字切对，列首 [110,36,177,131] 是 1179px 的斑点，ratio 0.35）被 v0.12.11 轮检误挡。

- PATCH（CV4 12-22，对所有书生效；现行各册产物逐字节不变，已登 code_equiv，指纹不变）：`align_ref_coord._agree`／`_dp_score` 整理本 a 空（guji-markdown 左行单行小注新写法 `<|字…>`，右行空）时不再给 a 侧「空＝空」白送一分。起因：没有 a 的格单元 carrier a="" 与 ref.a="" 相等记吻合，整列只有 b 的 N 个单元白得 N 分，凑够 `COORD_DP_MIN_AGREE`／`MIN_FRAC` 会让错位的坐标对位被认。`parse_lines` 对 `<|…>` 本来解析正确，未改。证据：后汉书（文渊阁）06 全册 198 页、殿本 04 夹注最密 12 页 align_ref 对 5184d53 逐字节相同（对位变化 0 格）；新写法整理本出现后语料变，该册 align_ref 本来就会过期。
- PATCH（用户 12-21 令：缺依赖／算不出就报错停下，对所有书生效；CV4，全唐文 040:93 人裁臯落在 1:20 便、2:10 婢；**指纹：`feedback/bindings.py` 在 seed_admit 的 code_deps 里，代码哈希会变；行为只在原本静默出错的路径上变，正常路径逐字节同，发版前要登 code_equiv（需 seed_admit 真书逐字节核对，未做）或随下一次本来就带指纹变更的版本发**）：`bindings.rebind_library_shapes` 绑定表算不出来时原来 `except Exception: return shapes`，字形库人裁（按入库时旧格号）原样落格，整页列网顺移过的页就落到别的字上；与 `lookup.human_chars` 对齐，缺省抛 `RuntimeError`，`GUJI_LOOKUP_LENIENT=1` 才退回旧格号并告警。测试 `tests/feedback/test_rebind_library_fail_closed.py`。
- PATCH（12-22，CV2，**指纹变更：无**——`feedback/lookup.py` 不在任何步骤指纹内，code_equiv 检出「代码没变」）：`resolved_forced_main` 的 key 解析削掉全部末尾 a/b（嵌套小注两字母子列 `18aa`／`18ab` 归到整格 18）。此前只削一个字母，剩 `18a` 过不了 isdigit，被静默丢弃（CV4 嵌套小注审计 12-22）。`jiazhu_as_main` 通道仍不收带子格的 key（原行为）。
- PATCH（12-22，CV2，左行单行小注方案 A；**需 guji-manager ≥0.8.70**；**指纹变更：无**——缺省关逐字节同，已登 code_equiv）：`row_segment.jiazhu_left_solo`（bool，缺省 false，不进参数 dump）：夹注段里连续 ≥4 格只有左行（b 半）有字（b 半最大连通墨 ≥250px、a 半无字或墨占格比 <0.08）时，摘掉这些格的假 a 格（只有污点的宽 a 格）、只发 b 格，并在该列 `cells.columns[i].flags` 写 `jiazhu_left_solo:<首格>-<末格>`（格号闭区间，一段一条，字符串精确不带尾巴）；有人钉的列不动。产物形状不变。开着且 `jiazhu_pair_wide_aspect`>0（组 wenyuange@25 是 1.5）时，表说半格、墨又全在左 60% 以内的格不再被当整宽字摘成 char（否则左行小字被打成整宽 char、段断开、旗出不来；GM2 12-22 复现）。首个样本后汉书06 p53 列5＝`jiazhu_left_solo:9-18`（假 12a 已去，cell_shrink 字框正常）。单测 `tests/cut/test_row_segment_left_solo.py`。**开旗换包的册交接顺序**（GM4 12-22）：换包落账（uid advance 真退役，lineage why=`jiazhu_left_solo`）→ 对每个退役 u 用 `guji pending withdraw` 撤掉其 open 待审条目（否则网站留孤儿卡，remap 不动退役 u）→ 再发站；清单取 GM2 的 uid advance 报告，脚本由 GM4 写在 manager。GM2 12-22 补验后汉书06 p53 通过（只退 u12614、round_check n_lost=0）。缺省关的理由：先等 GM2 核首个真包、CV4 在册10／三史 45 列 A/B，再按「通用修复缺省开」转开。
- PATCH（12-22，CV2，GUJI-793 夹注「字框外丢墨」类；**指纹变更：无**——缺省 0＝关逐字节同，已登 code_equiv）：`row_segment.jiazhu_tail_widen`（×列距，缺省 0＝关，建议 0.3，不进参数 dump）：夹注段尾单字（`adopt_run_tails` 收成只发 a 半的格）的 a 格按邻格量到的缝切，字越过缝往左伸的那截留在框外（「恭」「餘」「南」「地」）。开了以后 a 格左缘放宽到连着的墨边（通宽横线不算墨、越过缝的墨不到 40px 的点子不放宽），缝跟着挪（同 one_half）。汉书20 整册 32332 格动 18 格、目视全对；后汉书06 整册 0 动。实现 `jiazhu_split.tail_left_edge`。

- PATCH（12-22，CV2，GUJI-793 三史夹注未决 JZN 清单；**指纹变更：无**——只在 `jiazhu_seam_prior` 开时变，缺省 0＝关逐字节同，已登 code_equiv）：`row_segment.jiazhu_seam_prior`（×列距，缺省 0＝关，建议 0.1，不进参数 dump）：同列夹注的缝应落在差不多的位置；某格的缝离本列中位缝太远、原缝本身压墨（墨行占比 ≥8%）、中位缝旁有更干净的缝（≤12% 且不到原缝 0.6 倍、两侧墨量不失衡）时，把缝挪过去。管的是缝落进左右结构字的部首缝、字被劈成一宽一窄两格（「隆於」「秋長」「承讓」，a/b 宽比 ≈0.4）；原缝干净的窄字｜宽字不动（JZN 清单约 9 成是这种，缝本来对）。后汉书06 整册 47273 格只动 5 对、全部目视变对。实现 `jiazhu_split.seam_prior_snap`（与 KX 的 `jiazhu_seam_snap` 不同：那个管补进段的格，这个管已有缝的格）。

- PATCH（12-22，CV4，CV0 定与 witness3 易混对收紧同版发；**指纹变更：char_decide 起过期（`seed_admit_lanes`／`seed_admit_post`／参数源码；与 witness3 收紧同批，同一次重算）**，受影响面＝`rare_ref` 放行里「整理本字是文意组字、库首位不是它」的格，重算后这些格转待审走 3a）：`seed_admit.rare_ref_wenyi_hold`（缺省开，全书通用；写 false 才进 dump）。规则 A `rare_ref` 主支与坐标支：整理本字是文意组字（日曰、千干、未末、戍戌、汨汩、冑胄；己已巳由 `_JYS` 另管）而库首位不是它时不放，留待审。依据：6 部书本地存档 rare_ref 放行 13,731 格里这类格 268 格（后汉书 194、三国志 50、汉书 14、史記 5、全唐文 4、脉经 1），三路文意盲判现放行字与文意不同 10 格（3.7%）、人名两读 6 格；不同的 10 格全是库首位为第三字（目→日 应曰、戊→戍 应戌、泗→汨 应汩）；整理本与 5-b 都按刻形，对文意组不是独立证据。**翻转清单**（本地存档回放，只应有放→审）：268 格，字对 目日 97、回曰 49、目曰 25、田曰 19、干千 14、戊戍 10 …；清单 ai-team domain/CV/CV4/收紧版提交清单-1222.md 同目录 rare_ref文意组翻转-268格.tsv。`rare_ref_sparse` 少刻例支本来就不放字组字。只降级（放→审），不新增放行。测试 `test_rare_ref_wenyi_hold_pure`、`test_rare_ref_wenyi_hold_param_default_on_and_not_in_dump`。
- PATCH（12-22，CV4，CV3 报三国志人点 witness3 在易混对上 8 格错 2；**指纹变更：char_decide 起过期（`seed_admit_lanes`／`seed_admit_pick` 代码哈希、缺省开的新参数）**，受影响面＝witness3 放行里命中易混对的格，各书 char_decide 重算后这些格转待审）：`seed_admit.witness3_near_pair_hold`（缺省开，全书通用；写 false 才进 dump）＋`witness3_near_pair_cov`（0.97）。`lane_witness3` 要把库首位改成整理本字时，若两字是形近易混对（语义不同、无直接异体边、同在 `confusable.partners()`／铁证追加表或同属某 `type=near` 字组）且库首位 cov ≥ 0.97 → 不放，记 doubt `witness3_near_pair`、`evidence.lane_skip.why=near_pair`。起因：16:177:4:3b 图上夫、放了失；08:36:6:4 图上戸、放了尸，库首位 cov 0.9966／0.9973 都对；整理本＋坐标＋证人（常同源）三路同字不是独立证据，cov／文意 margin 分不开对错。回放 52 册 16,380 格 witness3：2,785 格（17%，含日曰 930）命中。测试 `tests/decide/test_seed_admit_lanes.py::test_witness3_near_pair_hold_*`；文档 `doc/开关登记表.md`。 **12-22 补判后按字对收紧**：五个可判格≥19、文意判零错且抽看图全一致的字对（艮良 玉王 司同 十千 大太）不退回（`_WITNESS3_NEAR_PAIR_EXEMPT`，常量，不进指纹参数）；全量补判 2,738 格，文意与图都判错约 2%（日曰 1.4%、晝畫 20%、戌戍 19%），其余字对照退。

- PATCH（CV1 12-22，MJ 脈經金标二分；**指纹变更：border_detect 起过期**）：`border_detect.snap_revert_straight` 改回缺省关（归康熙字典书层写 true）：脈經 4:30 左数第 6 条真折线被退回直线、偏差 6.76→10.30px，单关它 line_ok 回 0.7821。

- PATCH（CV1 12-22，**CV0 12-22 改回缺省关**）：`border_detect.col_ink_recenter`（网格模式界行按字墨重定）缺省关（0），开写 0.07（开着 dump 带 `col_ink_recenter_rev`＝5）。曾改缺省开，SGW 12-22 看图全上古文 003 p25 变差（第 12 条界行 3308→3357 穿字心），CV1 确认是本开关改坏、要改判据；修好、001／003 分层抽样无变坏页后再转缺省开。要用的页／书在书层写 `params: {border_detect: {col_ink_recenter: 0.07}}`。

- PATCH（CV1 12-21，layout 金标拆因，MJ 本机 layout_bench；**指纹变更：border_detect 起过期**）：`border_detect.edge_half_first` 改回缺省关（归三国志套书层写 true）。14 开关全关＝v0.11.33 逐指标相同，默认全开脈經 0.7692／extra 3／n_cols_acc 0.429；单关 edge_half_first 后 extra 回 0、n_cols_acc 回 0.857（脈經 3:16、6:50、4:30 被多补页图右缘外一条线，列数 12→13）。下框 bottom_p95 0.0140→0.0218 与剩下 1 条线待查（疑两个 bottom_* 叠加）。

- PATCH（CV1 12-21，layout 金标拆因；**指纹变更：border_detect 起过期**，同 edge_half_col 缺省开那条）：`edge_half_col` 判据收紧——末列＋末线到页图边的和上限 1.05→0.9 倍列距（`EH_SUM_HI`）。汉书金标 hs02:71、hs26:21 的真末线被挪到页图边、偏 91px（和 0.98／0.91 倍），收紧后不动；原动因页 12:20/22/28/36 和为 0.77–0.88 仍在带内。收紧后汉书 20 页金标与十四个开关全关逐指标相同（recall@.05 0.988，>5px 4 页）。脈經等其它书见 MJ 任务库 #30147–#30161。

- char_decide 产物加证据键 `evidence.tie_gap`（2026-12-22，CV4，CV3 read_admit 要；目标 v0.12.16；**只加证据、判定零变化**）：`match_ref_tie_gap` 路径（tie_to_ref 把整理本字提到库首位）的格记原库首位，其余格没有这个键。**指纹变更：char_decide 起过期**（同版其他 char_decide 过期改动搭车，别单独让各册重跑）。
- 异体对不换整理本形，所有通道通用（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 真包复核 rc 0356986：三国志 16:173:1:5b 美羙、16:166:6:7b 策䇿、后汉书 懷懐 壞壊 等仍放整理本形，通道 witness3／ref_lib／match_replace；CV3 分段抽样 witness3 每段分差放错都约一半；**指纹变更：char_decide 起过期**）：`seed_admit` 新参数 `variant_tie_gap`（缺省 0.003；0＝关；≥1＝不限分差、含整理本字掉出候选；小数＝只拦整理本字在候选里且落后首位 ≤ 该值的）与 witness3 通道专用 `variant_tie_gap_witness3`（缺省 1.0＝不限），缺省值不进参数 dump。整步后新遍 `_variant_tie_pass`（不分通道）：已放行（非人裁、非 group_flow）的字等于整理本形／坐标形，库 verdict 非 same，库首位与它是同一异体组（`is_variant_pair`：near_registry type=variant 或注册表 kind=variant，不含 near 组与文意组）→ 退待审（doubt `variant_tie`，evidence.variant_tie 记通道与分差）；书级已定的不动（`ref_carved_pairs`、`follow_ref` 里的对，书层 `codepoints` 同码）。**登记表外的异体对没拦**（v2 异体组没登记的对不在内，补登记后代码不用改）。tie_to_ref 已标 guard=variant_tie 的格若被后补放的车道（印章 seal 等）绕过收尾拦截放行，同遍补拦（三国志16 16:123:6:13 為→爲「放行且换字」）。另一向 `variant_tie_top_gap`（缺省 0＝关）：放行字就是库首位、第二名是它的异体且近平分也退待审（汉书 17:133:2:8 禄祿）。match_replace 等其余通道的门槛待 CV3 看图抽样后定（只改参数数）。测试 tests/decide/test_tie_variant_pair.py。
- 异体对不当同组（2026-12-22，CV4，CV3 全唐文 063 小测：`match_ref_tie_gap`／`lib_gate_near` 把库首位的刻形换成整理本字，眞→真、𠕋→冊 等丢刻形；三国志 741／汉书 1,408／后汉书 71 格签名命中，抽样 20 格里取整理本字 9 错 11 对）：`seed_admit_pick.tie_to_ref` 与 `align_ref._same_group_near` 判同组只认形近（near）类，异体（variant）对不算；`tie_to_ref` 遇「库首位与整理本字互为异体、cov 差≤gap」不再让位，改标 `guard=variant_tie`（非 KNOWN_GUARDS，下游当硬护栏），收尾 `seed_admit_cell` 在所有通道之后把它退待审（`doubts` 记 `variant_tie`，人裁不动；待审原因落 near_form_guard 兜底）——两边都不自动放，不取库首位、不取整理本字。两开关本身仍只在组层／书层开了才生效，关时逐字节不变；已开的册放→审，无审→放。**指纹变更：align_ref 起过期**（出过 v0.1 的册重算时一并改正）。测试 `tests/decide/test_tie_variant_pair.py`（眞真、𠕋冊、歲嵗、淸清 等异体对＋整页回放对照）。

- PATCH（CV1 12-21，修 1d3a05b3 引入的 test_roster_segment 两条红与全上古文窄边误杀）：①整宽路（`col_kind_relax`，缺省开）不再问宽度 0.95–1.10 倍中位的列（正文列的正常宽度；合成页／密墨本贴边正文列峰也 0.9–1.0）；②窄边**宽松路**拆成新参数 `column_geometry.col_kind_relax_narrow`，**缺省关**（原随 `col_kind_relax` 一起开）：全上古文 007:43/145 真正文窄边列峰差 0.22，与新唐书淡鱼尾真版心 0.24 分不开，开了整列 cells=0。要认淡鱼尾窄版心的书（新唐书 12）套书层写 true。007 的 14 页复验：43/145 回正文，35/39（真版心）、37/85 仍认版心；三国志03 135/151/167/197 整宽版心仍认。**指纹变更：column_geometry 起过期（col_kind_guess 开着的册，只会少认列）。**
- PATCH（用户 12-21 令：缺省关的开关基本都改缺省开，CV2 扫描 66 个；**指纹变更：cut_gate、cell_shrink、row_segment 起过期**，不登 code_equiv，各书随下一次整册重跑）：27 个改**缺省开**，关写 `…: false`，开着不进参数 dump：`cut_gate` 4（`jiazhu_lone`、`jiazhu_lone_roster`、`seam_band_erase`、`quality_hold_alt`）；`cell_shrink` 10（`jiazhu_end_halves`、`jiazhu_strip_rules`、`jiazhu_keep_residue`、`jiazhu_tail_whole`、`jiazhu_empty_half`、`frame_line_grow`、`inner_frame_fit2`、`inner_frame_snap`、`partition_head_keep`、`scratch_empty`）；`row_segment` 13（`roster_title_dp`＋`_guard`、`header_ref_flag`、`no_table_raise_guard`、`jiazhu_dense_rows`、`thin_strip_fix`、`end_ink_absorb`、`short_cell_retry`、`boundary_net_mixed`、`straight_seam_ink`、`jiazhu_wide_guard`、`slots_frame_period`、`forced_jz_net_veto`）。套书 `segment_column` 没有对应参数（`jiazhu_dense_rows`／`straight_seam_ink`／`forced_jz_net_veto`）或没有 `jiazhu_net` 时，书层没显式写就当关（同 `cut_repair`），不报错；`quality_hold_alt` 没显式写、没装 torch 时仍降级为未评。`free`／`plain`／`modern` 三套 impl 缺省把 cell_shrink 的夹注／划痕／字头／框线生长类开关钉 false（无金标，不顺带动基线）。**测出反例、不缺省开并在字段注释写了适用范围**：`dash_blank`（殿本 01:179:6）、`nested_note_split`（全唐文 053:104:7）、`inner_frame_clip_pad`（殿本，写本有益，留文渊阁组层）、`inner_frame_only`（全唐文 053:146:7 首格框带进墨点）、`inner_frame_keep_cross`／`inner_frame_local`／`end_frame_refit`（全唐文 cut-2e-frame 变坏）、`bracket_vline_cut`（只康熙字典）；其余 30 余个是只适用一类书／要书仓钩子／放行类（备选通道、lattice）／free 版式等，原因逐项见 ai-team `domain/CV/A21/开关缺省开扫描-1221/CV2.tsv`。端到端：殿本 cut-2d／tb／lr／gate／2e-frame 变坏 0；汉书 02/26 cut-2e-frame 好转 0 变坏 0；全上古文010 残页 19/79/117/137/178 新旧 row_segment／cell_shrink 逐格零差异；全唐文 053 cut-2e-frame 剩 3 格差异：146:7 首格＝inner_frame_only（已退回），75:2 首格 2.8px、99:4 尾格 8px 与本批开关无关（关掉全部开关仍在，是重算差）。
- PATCH（汉书01线 12-21，只改筛查口径、不进指纹、产物逐字节不变）：`eval/seg_screen_run` 的 block_tall（字块过高）不再查带 `cover_tpl` 旗的列（卷首页题列，P0-D cover_tpl_dp）。该列格线按字形模板 DP 落在字缝，大字笔画相连（汉书06 p2 第 4 列「唐／正」）时 cell_shrink 字块比格高 1.38 倍是字形本来如此；旧口径让 seg_gate 把它当「回退 1 列」拦住整册落册（汉书06 P1 试点 #30080）。叠框图核：格线都在字缝。
- PATCH（CV4 12-21，字貫册3 单横错放，GUJI-792；**缺省开、不分书；指纹变更：char_decide 起过期**，出过 v0.1 的册不重跑）：`seed_admit.flat_bar_veto`（缺省 true，缺省不进 dump，关写 false）扁条闸——放行字是 一二三丁、非人裁、字框像框线残段（框高 <0.10×本侧中位数 thin／本侧列端且 <0.15× lane_end／框宽 <0.6× narrow／宽高比 >9 long_bar，全是相对比值，本侧不足 4 格不判）→ 退回待审，doubt `seg_defect`＋`flat_bar`（待审原因 S04，细分 frame_residue）。回放：字貫 419 格 AI 判读拦坏格 147/206、误拦真字 1/201；殿本／汉书／全唐文／史記／三国志／后汉书放行的 7,301 格一二三丁拦 29（0.40%，误拦上界）。见 `doc/4-定字/扁条闸.md`。
- PATCH（CV2 12-21，补 P0-B 遗漏；column_warp 关着时指纹无变化、已登 code_equiv）：`seg.head_extend` 加 `HEAD_EXTEND_REV`，`column_warp.head_extend` 开着时参数 dump 多带 `head_extend_rev`，之后改上提判据升这个号即让开了的书判过期（同 `END_ABSORB_REV`）；缺省关时 dump 不变。开着 head_extend 的册升版后 column_warp 判过期一次。

- PATCH（用户 12-21 令：缺省关的开关基本都改缺省开）：版面线 `border_detect` 的 9 个开关改**缺省开**，关写 `…: false`，缺省不进参数 dump：`head_raise_notch`、`bottom_lock_reslope`、`top_edge_reslope`、`edge_half_first`、`top_snap_bar`、`head_raise_clip`、`vline_override_robust_slope`、`snap_revert_straight`、`bottom_open_edge`。依据：汉书12 81 页逐个单开 A/B，这 9 个各 0 页变（都是形态门控的边角修复，不满足形态的页不走）。**指纹变更：border_detect 起过期（各书，只有满足各自形态的页产物会变）。** 暂不开的版面开关见下条。
- 暂不改缺省开的版面开关（有反例／版式专用，CV1 12-21 扫描）：`crop_fix`（汉书12 开后 17/81 页变且会改列号，人钉须迁，书层按页定）、`edge_strip`（汉书12 12/81 页变，脉经页边书口条专用，未看图）、`fat_edge`（汉书12 1 页变、全上古文 001 全册 74/176 页线变，未审）、`grid_half_rules`／`grid_text_fit`／`grid_pitch_auto`／`grid_outer_fix`／`grid_lattice_fallback`（只在网格模式生效，汉书非网格 0 页变但网格书殿本／全上古文未全册 A/B，开了会改它们的线）。需要用户或书线定。
- PATCH（用户 12-21 令：修复开关不许缺省关，决策卡选「两个都缺省开」）：`column_geometry.col_kind_relax` 与 `border_detect.bottom_bar_reslope` 改**缺省开**，关写 `…: false`，缺省不进参数 dump。已知风险（用户知情）：relax 曾使全上古文 007 等密墨本贴边正文列误判版心整列 cells=0（94 列，其中部分是真版心）；reslope 在 005 全册 164 页有 43 页下框变动未逐页审，005:30 已知变差（SGW 判）。需关的页/书写 `false`。**指纹变更：column_geometry、border_detect 起过期（各书）。**
- PATCH（用户 12-21 令：修复开关不许缺省关）：`border_detect.edge_half_col`（页缘半列）改**缺省开**，关写 `edge_half_col: false`（只在末线沿线墨不连续、末列≤0.8倍列距、末列＋页图边余白∈[0.7,1.05]倍时把末线挪到页图边）。实测：汉书12 81页只动 12:20/22/28/36（与人核≤1px）、13册只动 13:18、全上古文010 180页 0页变。**指纹变更：border_detect 起过期（各书，只有满足形态的页产物会变）；缺省不进参数 dump。**

## [0.12.16] - 2026-12-22

- **补锚小版（CV0 12-22 发，基线 v0.12.15，只带五笔＋一道检查）**：修 v0.12.15「已知问题①」——带 u、锚里没有 source_rev 或 rev 与册 yaml 不符的网站票被页表 rev 闸（RevGate）丢掉（康熙 03 #30766／#30778 各丢 178／185 条）。
- **摘入 CV4 分支 cv4-patch-anchor-1222 三笔**：cfc0f7196（网站读者票按身份账现行版查 u 现格补页表 rev）、d26d55da0（补锚不再限网站读者票：人裁级、带 u、锚无 source_rev 的事件都补）、8c1132b33（册名折叠与补锚叠加：u 现行版恰落另一格且册写 source_rev 时按 u 走）；加 dev 7de3dd41b（排除页上 u 经身份账核过仍在票写的格号才补，殿本 01 册 87–129 页；u 已移的不补、没带 u 的网站票按册列格号报出）。
- **摘入 814704744（CV0 线 12-22）**：char_decide 里字形库 provenance=human 刻例，写它的事件已作废（u_void）或钉已删时不再当人裁（康熙 03 KX 撤的 12-10 AI 确认约 56–65 格，库刻例没撤，照旧走 human 通道）；同格之后另有人裁的仍由事件那一路采信。`GUJI_VOIDS=0` 关。
- **新检查**：`feedback.lookup` 页表 rev 闸丢事件时 stderr 醒目报一次「⚠⚠ 人裁可能丢失：<册> 有 N 条…」；`GUJI_REVGATE_STRICT=1` 直接报错，正式出包、发版机用。只报不改产物。
- **摘入 CV4 47e3e50a8「来源被撤且字变→待审」**：字形库刻例的来源事件已作废／钉已删（含撤库后来路改名 human_revoked_<日期> 的行、已作废 AI 级事件所指格），而本次放行字≠被撤字的格退回待审（借撤库重审闸 evict_review→X06）；放行字＝被撤字、人裁格不拦。康熙 03 六页真页：爲→為、乘→乗、堰→堩、九→丸 4 格进待审，其余 0 变。
- **摘入 CV2 0039398ca（撤回 6d788f3 两项缺省开）**：`column_band.side_cut_keep_blobs` 回缺省关；`row_segment.jiazhu_cut_cost` 补键、缺省 0＝关（康熙 03 23:8、59:3:17a「韻」、后汉书 09 50:2:20b「滅」切坏；三臂 A/B 无净收益）。写 true／0.25 退回 v0.12.15 行为。
- **字形库来路 human_revoked_* 不算人裁**：摘入报告线 b2a0da24a，`clustering.glyph_ledger._prov_class` 把 human_revoked_* 归 "revoked"、不并回 human（原来 startswith("human") 把撤库刻例照当人裁）；全仓其余判来路的都是 `== "human"`，本就不认 human_revoked。不在识字路径上，指纹 0 变。
- **摘入报告线 65a018928（补锚漏同 id 副本）**：同一事件 id 既在 `events/` 又在 `decisions/` 时，两个合并读口以 events/ 那份为准，它没走补锚、锚里没 source_rev 被页表闸丢（康熙 03 #30900 余下 7 条，全是补收批 H-sheldon-1218-npmiss03）；现在 events/ 那份带上决定读口补的锚和跟 u 改的格号（`decision_rows.stamped_target`），身份账查不到 u 的照旧不读。
- **页表闸丢事件留痕**：丢掉的本册人裁级事件 id 写进 `products/<册>/char_decide/_revgate_dropped.json`（随产物包走，只进内部产物、不进指纹；没丢就删掉旧文件）。
- **指纹变更：column_band 起过期**（column_band、column_geometry、row_segment、column_gate（现代链）、char_decide、cell_state、group_decision 自身指纹变；中间各步随上游过期）。**v0.12.15 切过的册要换到这一版**；已出 v0.1 的册照旧只标过期、不重跑。底库 b43 不变；manager ≥0.8.100（交单读决定表要它，旧版会丢改名册的人裁）。
- **已知问题（字形库数据，不是本版代码）**：康熙字形库里 5 个自动入库的「為」刻例原图都是「爲」（CV3 12-23）。本版撤库来源判据生效后，康熙 03 验收单 #30938 有 6 格刻「爲」的被放成「為」（13:4:6b、16:7:2b、16:7:6b、18:1:18b、35:1:12b、59:4:21b），v0.12.15 时这几格在待审；另有 5 格「爲」由放行转待审（变好）。**康熙 03 正式单要等这 5 个刻例撤库、出新字形库钉版之后再跑**；康熙 04 已换包，站上的「為」要按图核。
- **升版须知**：殿本多认的 5 条旧票（4 条重切前）等 ZM 看图后再升；康熙 04 暂不升（重跑会多放 20 格㑹，等 GM3 定异体对 AI 文意钉口径）；康熙 03 整册从 column_band 起重放（GM4 交，等 CV2 确认 cell_shrink 无变化；KX 手钉 03:12:5、03:19:4 等要重核绑定），换包前 7 条被页表闸丢的人裁要有结论、4 格字变待审要告 KX。

## [0.12.15] - 2026-12-22

- **序数位闸 `seed_admit.iron_ordinal_hold`（CV4，缺省开，只收紧）**：只摘 dev 66e01aa0d＋161aefa18 的序数位部分（独立成 `_iron_ordinal_pass`；dev 上的 iron 近形对窄闸 942caaab3 与任意字对推广不带，随收紧批）。iron 放 干／千 且前一格是 第／卷，或放 干 且紧邻一至九 → 退待审（疑问码 iron_near_pair，原因 near_form_guard）。字形库新进「干」刻例后脉经1 4 格十→干、全唐文 040:203:4:13、099:96:7:17 千→干，现有包 6/6 全错、误退 0。指纹变更：char_decide 起过期。
- **摘入 b58e6f2a0（CV4，只收紧，指纹 0 步变）**：册名折叠读进来的旧票，按身份账现行版核 u：u 仍在原格才当人裁，无 u 或 u 已挪走的不认名、挂待审。修脉经 1:14:9:16b 这类「册名错位的旧会员票被认回、压过后来的改正」的人裁字变；规则后不认名的格脉经 4、汉书 3、史記 1，由各书线挂网站待审。

- **撤回登记表三笔（CV0 12-22 17:1xZ，协调者定）**：A321（e934400aa）、C1 會㑹（5c7881a0d）、B200（2515e2110）从本版撤出，config/near_groups/* 回到 v0.12.12。它们随收紧批再量一次。脉经 1 目录页「十」被 iron 放成「干」（1:12:2:11、1:12:4:11、1:12:3:10、1:12:5:11）的成因待定（与字形库新进的「干」刻例有关，正在验），不是这三笔；本版由序数位闸拦下（见上条）。下文修复批说明里关于登记表三笔的话以此条为准。

- **摘入 b9a1942d9（CV2，row_segment 起过期）**：row_segment.blank_column_bars「高且空心」一支加宽度上限 0.45 字宽。rc b30bdf5 上史記 01 p110、p126 第 3 列「犀首」「灌夫」两字的连笔块被当成框边删掉，整列判空、丢 4 字；修后与 v0.12.12 逐格一致。汉书 27:119:6、后汉书 02:70、04:48 等真空栏仍判空。

- **摘入 24d6ffdf9（CV2，column_geometry 起过期，实际只变空栏页）**：无墨空栏页、册没配 period_prior 时，用版框高÷每列字数当周期兜底，不再整页拒收（后汉书 09 p53 在 rc b30bdf5 上 period_fallback 整页 0 格，v0.12.12 是 8 列×21 空格；09:154、11:158 同）。给不出格距仍拒收；配了 period_prior 的册不变。

- **修复批（CV0 12-22 发版）**：从 v0.12.12 摘 84 笔（rc/v0.12.15，组装分支 work/fix-v0.12.15 头 a5c031f27）。三史补丁线 v0.12.14 不在主线，本版不含它的 CHANGELOG 段，但登记表三笔（A321、C1 會㑹、B200）内容逐行同、v2.json sha 7e29689f 同。
- **指纹变更：13 步过期**（对 v0.12.12，最终头 check_fp_change；撤登记表三笔后 glyph_near、decide_gate 不再变）：切字 column_warp、column_band、column_end、column_geometry、row_segment、cell_shrink、column_crop、column_gate、cut_gate；定字 align_ref、char_decide、cell_state、group_decision。border_detect 已登 code_equiv（後漢書31 九页逐字节同），不过期。出过 v0.1 的册不重跑、只标过期。
- **底库 b43**（＝b42＋config/groups/jys/rules.yaml，repo_commit a5c031f27）。钉语料的册升版先 `guji corpus pin --vol <册> --global-ver 43`。
- **manager**：配 manager ≥0.8.88。
- **殿本升版前置**：ZM 先推 `config/volume_fold_hold.jsonl`（14 行，都带 before），没有这个文件时，殿本读错位册名的人裁会报 FoldHoldMissing 并停下，不会悄悄换成通行字。
- **人裁读口兜底**（新）：网站人裁册名位数与本册不一致的（001／01 类），按数值认到本册；只认人裁，认名的条数分册计数报出；名单里点名的格（异体对等）不换字。
- **切分**：CV2 切字修复（含 6d788f3 改正版；boundary_net 全局仍为关；文渊阁写本组层和脉经书层这次都不新加键，后汉书四册、朱楓林集量下来没有净好）。CV2 已确认的证据：後漢書05 472 列。空栏列防护（7c0844b0，本版摘为 b9a76bb68）：CV2 四册对照共 10 列变化，都是空栏列里的误格被去掉，没有真字消失；脉经 0 变。
- **发版对照（CV0，最终头 64889f278，切分包沿用 ac93bd5a3／三史 ba477c13a，fp 证明识字以前逐字节同）**：脉经1、史記01、全唐文001 对 v0.12.12，后汉书09、三国志03 对 P1 包；人裁字 0 变（三国志03 p198、后汉书09 37:1 的人裁随 u 挪格、字不变）；十→干 0；l2_unavailable 各包 0；CV2 看过三史「有字→空」40 格，无孤立竖笔误删。康熙03 只作版式对照、不升本版，结果另补。未做 rc 对照的册「有字→空」是残余风险，升版的册都要看一遍。
- **已知问题（本版新）**：⑴**格位表人定格线（cuts）列图高变了就不套**：上游改了上框，列图高差 >4px 时 row_segment 按设计不套旧线（flags `layout_cuts_stale`），退回 DP 可能切丢抬头字。全唐文001 p51 第 5 列丢了列首「聖」；四书三史里只有全唐文用 cuts（001 共 56 页，只此 1 页）。**带 cuts 的册升本版前先查 stale 列，在新列图上重定格线；全唐文重定前不升；带 cuts 的书没扫过之前一律不升。**「配了格线表没套上就整页退待审」的保险随下一版。⑵脉经1 1:14:9:16b 会员票「摇」被认作人裁（原图非摇，网站复审中，脉经1 不升本版）；1:5:6:12 group_flow 放「叙」（原图「敘」，叙 0.9411／敘 0.9327；_variant_tie_pass 不管 group_flow），由 MJ 写 AI 裁定，通用修法随收紧批。⑶殿本 read-3a-e2e 误放 5（上限 2），v0.12.12 上就有；殿本书层开 3a 共识收紧两参数（min_confirmed=2、lead=0.01）后重测。⑷`column_end.inset_char_veto` 把列尾下框线黑块当字留下（脉经1 7 列末格，字未变、无错放），修复 954de15c2 随下一版（column_end 起过期）；三史 30 册重切、脉经第 1 册总方案等下一版。
- **已知问题**：①带 u、没有 source_rev 的网站票会被 RevGate 丢（康熙 193 条、殿本 35 条）。修复已在 dev（950eeaf8e），随下一批「按页参数」发出。②殿本 98:67:9:21 用户判「𭔃」，暂留在名单里（放出来会撞上异体归一表的硬检查）。③脉经切分有 5 列变坏：1:53:10、2:42:2（这两列已挂待审）、2:18:1、1:5:6、5:44:12。根因还没定位到单个提交。脉经金标总体好转 9 处、变坏 5 处。脉经升这一版前，MJ 先看这 5 列，坏的用整列钉保住，钉好之前脉经不升。

## [0.12.13] - 2026-12-22

- **只给前四史（三国志、汉书、后汉书）用的补丁版：内容＝v0.12.3＋下面四笔，不含 v0.12.4–v0.12.12 的任何改动；号比 v0.12.12 大但功能少，别的书不要钉。** **只有现钉 v0.12.3 的前四史册能升本版；已钉 v0.12.4 及以后的册（含前四史里用 v0.12.4+ 跑过任一步的册）不能升，会丢 `align_ref.edge_noref` 和 20 个定字缺省开，这类册等 v0.12.14。** **配 manager ≥0.8.80**（含 2e963f42：待审原因 `variant_tie` 归「异体字」、待审卡带原因和候选；低于它的 manager 把 variant_tie 记成 unknown 并挡 4a 出口）。执行机 manager 没到 0.8.80 之前，三史不派 v0.12.13 的单。 **验收与代价**（12-22）：CV3 真包整步复核 101 格（rc c4ccdd58）：把握高的放错 39/39 退回待审；放对的 53 格无一改错，但其中 49 格也退回待审（退回的格里很多本来就对）；仍放的只有汉书 17:133:2:8 祿禄（上条「缺省不拦」类）。三国志 16 整册：待审→放行 0、放行字变 0，放行→待审 152 格（146 格同字 variant_tie）。三史全量新增待审另算（CV4），落册前由用户定审量。 按版本号比大小的检查（manager config_lint L4「要 cv ≥X」、bench 对照版）会误判它含 v0.12.4–12，以 git 祖先为准。前四史下一步最高可升 dev 线 v0.12.15；通用修复版是 v0.12.14。
- **没修完，仍可能放错**：异体对（库首位与整理本字同属已登记异体组）在 witness3 通道不论分差一律退待审；match_replace 等其他通道只退分差 ≤0.003 的，**分差 >0.003 的已登记异体对仍可能按整理本形放错**；登记表外的字对（如 匃匈）不拦；祿禄 这类放的就是库首位、次位同组的缺省不拦。三史恢复落册另由用户定。
- 验收时的登记表：`config/near_groups/v2.json` sha256 前 16 位 3cc1cbcfd7f2187f（与 v0.12.3 相同，`config/near_groups`、`config/variants` 均未改）；发版后表变了以此比对。
- **指纹对 v0.12.3：align_ref、char_decide、cell_state、group_decision 起过期；切分各步不变**（人裁格不动）；**语料不变，原钉照用（不用换底库）**。组层／书层开了 `match_ref_tie_gap`／`align_ref.lib_gate_near` 的册（三国志、汉书全册，后汉书 01/20/31 与 P1 新包）从 align_ref 起重算，只会放→审或改成对的字。出过 v0.1 的册不重跑，单格改。己已巳规则收紧（改 jys/rules.yaml，要新底库）不在本版，随 v0.12.14。

- 文意组排除（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 三国志 tiegap-ab 文意判：16:107:2:9 千→干 放错、02:53:3:5b 同类）：`align_ref._same_group_near`（`lib_gate_near` 判同组）与 `seed_admit_pick.tie_to_ref`（`match_ref_tie_gap`）判「同字组」时，两字同属 `groups.wenyi` 文意组（千干、日曰、未末、己已巳 等）一律不算同组——文意组按上下文判，不凭库平分／库饱和让位给整理本。这两个开关本身仍缺省关（关时逐字节不变）；**指纹变更：align_ref 起过期**（`code_deps` 补登 `groups.wenyi`，不登 code_equiv）。测试 `test_lib_gate_near_excludes_wenyi_group_pairs`、`test_tie_to_ref_excludes_wenyi_group_pairs`；原 lib_gate_near 测试千干对改用大／太（非文意组）。
- 异体对不换整理本形，所有通道通用（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 真包复核 rc 0356986：三国志 16:173:1:5b 美羙、16:166:6:7b 策䇿、后汉书 懷懐 壞壊 等仍放整理本形，通道 witness3／ref_lib／match_replace；CV3 分段抽样 witness3 每段分差放错都约一半；**指纹变更：char_decide 起过期**）：`seed_admit` 新参数 `variant_tie_gap`（缺省 0.003；0＝关；≥1＝不限分差、含整理本字掉出候选；小数＝只拦整理本字在候选里且落后首位 ≤ 该值的）与 witness3 通道专用 `variant_tie_gap_witness3`（缺省 1.0＝不限），缺省值不进参数 dump。整步后新遍 `_variant_tie_pass`（不分通道）：已放行（非人裁、非 group_flow）的字等于整理本形／坐标形，库 verdict 非 same，库首位与它是同一异体组（`is_variant_pair`：near_registry type=variant 或注册表 kind=variant，不含 near 组与文意组）→ 退待审（doubt `variant_tie`，evidence.variant_tie 记通道与分差）；书级已定的不动（`ref_carved_pairs`、`follow_ref` 里的对，书层 `codepoints` 同码）。**登记表外的异体对没拦**（v2 异体组没登记的对不在内，补登记后代码不用改）。tie_to_ref 已标 guard=variant_tie 的格若被后补放的车道（印章 seal 等）绕过收尾拦截放行，同遍补拦（三国志16 16:123:6:13 為→爲「放行且换字」）。另一向 `variant_tie_top_gap`（缺省 0＝关）：放行字就是库首位、第二名是它的异体且近平分也退待审（汉书 17:133:2:8 禄祿）。match_replace 等其余通道的门槛待 CV3 看图抽样后定（只改参数数）。测试 tests/decide/test_tie_variant_pair.py。
- 异体对不当同组（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 全唐文 063 小测：`match_ref_tie_gap`／`lib_gate_near` 把库首位的刻形换成整理本字，眞→真、𠕋→冊 等丢刻形；三国志 741／汉书 1,408／后汉书 71 格签名命中，抽样 20 格里取整理本字 9 错 11 对）：`seed_admit_pick.tie_to_ref` 与 `align_ref._same_group_near` 判同组只认形近（near）类，异体（variant）对不算；`tie_to_ref` 遇「库首位与整理本字互为异体、cov 差≤gap」不再让位，改标 `guard=variant_tie`（非 KNOWN_GUARDS，下游当硬护栏），收尾 `seed_admit_cell` 在所有通道之后把它退待审（`doubts` 记 `variant_tie`，人裁不动；待审原因落 near_form_guard 兜底）——两边都不自动放，不取库首位、不取整理本字。两开关本身仍只在组层／书层开了才生效，关时逐字节不变；已开的册放→审，无审→放。**指纹变更：align_ref 起过期**（出过 v0.1 的册重算时一并改正）。测试 `tests/decide/test_tie_variant_pair.py`（眞真、𠕋冊、歲嵗、淸清 等异体对＋整页回放对照）。
- PATCH（12-22，汉书02线）：`seg_screen_run` 卷首题列（`cover_tpl` 旗）不查「漏切tail」与「对位串错」：cover_tpl_dp 一字一格切对了，列尾版心／印章噪点被报漏切、参校本卷首叶不同被报串错，整册 P1 轮检误挡（汉书38:2:2、40:2:1）；非题列检出不变。筛查属 eval，不进步骤指纹。

## [0.12.12] - 2026-12-22

- **升钉须知（CV0 12-22 发版）**：①**产物变大**：备选列（alt_columns 四步缺省开）进产物后，脉经2 两页 3b 46→78KB、3d 346→646KB、收尾 515→1118KB（备选列不存在的页不变）；执行机磁盘／上传量请留余量。②**人裁绑定没验全**：`seed_admit.solo_self_exemplar` 等改动会让列从备选列换回主列，格号随之移位；CV4 在脉经、史記、殿本按位置对齐比审→放 0、放行字变 0，换列又带人裁 0 列；**全唐文、三国志等文渊阁册没扫，真绑定也没在真人裁册上验成**。升这一版的册跑完后，先对一遍 prep 吃进的人裁条数（与升钉前比），少了先别落册、报 CV0。③**三史（汉书、后汉书、三国志）不升这一版**，留 v0.12.13（前四史补丁线）。④`border_detect.col_ink_recenter` 发前改回缺省关（见下）。
- 本版从 v0.12.11 摘 46 笔（rc/v0.12.12），合各线缺省开一批。**指纹变更：seal_detect 起过期（18 步：seal_detect、border_detect、row_segment、cell_shrink、glyph_near、glyph_ocr、glyph_candidate、rare_candidates、cell_traits、glyph_vis、glyph_analyzer、context_decide、align_ref、char_decide、cell_state、group_decision、decide_gate、context_rank）**；出过 v0.1 的册不重跑、只标过期；其余各书升钉后从 seal_detect 起重跑（按内容哈希，只有真变的页往下重算）。row_segment／cell_shrink 变是因 halftone 改了 seal_detect（在它们的 code_deps 里）。定字缺省开最终 **20 个**（alt_inherit_rare、alt_require_matched、alt_slot_guard 与 14 个对位放宽类仍缺省关；以下条目里「23 个」以此为准）。**严格模式**（缺依赖报错停）四笔整组：执行机须 manager ≥0.8.66（自检构造编码器、缺分片自动取回）。识字 @read：advset／damaged／pairs 前后对照见下，e2e 等**在补**。**注意（CV3 12-22 更正）**：`match_ref_tie_gap`（wenyuange 组 v22 起）、`lib_gate_near`（v24 起）已在组层打开，ae2ee444「判同组排除文意组」对引用 wenyuange@25 的三部书（后汉书、三国志、汉书）**会真的改变结果**（其余文渊阁书钉 @11、史記钉 @9，没开这两个开关，不受影响）：千干、日曰、未末、己已巳、戍戌、汨汩、冑胄等文意组靠这两个开关放行的格转回待审（不是「关着就不变」）。不含：版面批其余（edge_half_col、col_kind_relax、bottom_bar_reslope、9 个 border_detect 开关等，等下框归因）、CV2 切字 31 开关（v0.12.13）、witness3_near_pair_hold（v0.12.13）、3c 按需（单独发）。
- 删开关 `context_decide.consensus_as_unsure`、`align_ref.coord_consensus_not_same`，行为固化为默认（2026-12-22，CV3，Sheldon 12-21「开关缺省开」令；12-05 已缺省开，中心库 books／files 里没有书写 false，史記／殿本／全唐文／文渊阁组的 book_defaults 仍写 true，被忽略无害，各书可顺手删）。**指纹变更：context_decide、align_ref 起过期（参数 dump 少了这个键；行为与缺省开时逐字节相同，出过 v0.1 的册不重跑）**，随 v0.12.11。
- 识字开关缺省开（2026-12-21，Sheldon「开关缺省开」扫描，CV3）：`glyph_analyzer.cand_src`、四步 `alt_columns`（`glyph_near`／`glyph_candidate`／`cell_traits`／`glyph_analyzer`，四个要同开，缺一整列不出备选版）。缺省不进参数 dump，写 `false` 才进。`cand_src` 只加证据（`evidence.cand_src`、`n_ex`），`carve` 为空不并候选，没有字形库时不写 `n_ex`；`alt_columns` 在上游 `row_segment.alt_cut`（缺省关）没出备选列时产物逐位不变。**指纹变更：glyph_near、glyph_candidate、cell_traits、glyph_analyzer 及下游起过期（缺省开改了参数 dump；出过 v0.1 的册不重跑）**。不开并把原因写进开关注释：`glyph_ocr.enabled`（要外部模型，全唐文 061 起暂停，只康熙字典开）、`glyph_vis.enabled／guard／accept_legacy`（调大模型、放行类须过降人审框架；accept_legacy 只供 A/B）、`rare_candidates.struct_rerank`（要 struct_probe 检查点、效果未量）。`cell_traits.residue_touch` 本次未动。
- PATCH（CV1 12-22，只改评测、不动产物、不影响指纹）：`layout_metrics.page_metrics` 金标 `frame.<上|下>.kind=none`（封面、空白页）的页不再计该边框线位置偏差（`top`/`bottom` 为 None），只计框型（frame_kind）。脈經 mj01:4 封面金标下框 none、预测判 none 是对的，却被量成 242px，造成 bottom_open_edge 开着时 bottom_frame_p95 0.0140→0.0218 的假退步；全唐文 qtw060:93 同类（金标四边 none）。**旧 layout bench 的 top/bottom_frame_p95 数与此后不可直接比。**
- PATCH（CV4 12-22，审 CV3「3c 按需挪到定字后」方案时查出；**指纹变更：align_ref 代码改动，`fuzzy_replace` 关着的册产物逐字节不变**）：`align_ref._fuzzy_fill` 取 3c 候选原先是不声明的隐藏依赖（`_opt(ctx,"glyph_candidate")`，不看 `read_3c`、不进指纹）。现在 `fuzzy_replace` 开着就把 `glyph_candidate` 声明进 `optional_consumes_when`（`fuzzy_3c_on`，进指纹、要排在 3c 之后）；读到 `trigger` 不为空的稀疏 3c（按需 3c，CV3 约定）直接报错，不当「没候选」静默跳过。`fuzzy_replace` 缺省关（09c79fc），只有开它的册（康熙字典）受影响。
- PATCH（CV1 12-22，**发前改回缺省关**）：`border_detect.col_ink_recenter`（网格模式界行按字墨重定）仍缺省关（0），本版只带 CV1 判据修订（开着时 dump 带 `col_ink_recenter_rev`＝5）。rc 里一度改缺省开 0.07，SGW 12-22 看图全上古文 003 p25 变差（第 12 条界行 3308→3357 穿字心），CV1 正逐线复核 001／003；001、003 分层抽样无变坏页后另版转缺省开。要用的页／书在书层写 `params: {border_detect: {col_ink_recenter: 0.07}}`（全上古文由 SGW 按页开）。
- PATCH（用户 12-21 令：缺依赖直接报错停下，对所有书生效；CV4）：①`context_rank` 填空模型加载不了（缺 torch／transformers／权重）→ 整页失败（新 `errors.MissingDependency`），不再悄悄全记 `ran=False, why=no_lm`；**指纹变更：context_rank 起过期（现网中心库书层配置里无书开着 `context_rank.enabled`，无产物变；开着的本地册随下次重跑）**；②`guji pipeline`／`step` 起跑前新增「硬缺依赖」预检（`preflight.check_hard`）：开着 context_rank 而 4b 模型加载不了、书层挂了文意 L2 小头而编码器加载不了（`ctx_l2` 原会整批悄悄弃权 `abstain:no_encoder`）→ 退出码 2，**`--allow-missing-deps` 放不过去**，只认 `GUJI_ALLOW_NO_CTX_LM=1`；书层把开关关掉不算缺依赖；文意 L2 编码器预检会把 `GUJI_CTX_ENCODER_DIR` 自动指向 R2 safetensors 分片拼出的目录（与官方仓权重逐位同；官方仓只有旧 .bin，torch≥2.6 读不了，此前这类环境里 ctx_l2 整批悄悄弃权，汉书／后汉书／三国志／史記／全唐文／四庫總目挂了 L2 小头的书受影响）；③manager 现算候选前置条件 `cands_prereq_missing`（`eval.benches.read.rare_index_missing`）并上 4b 模型，缺了 `guji pending cands` 报错退出、`land`／`pending add` 不现算（原来出 `by` 带 noctx 的图像序候选）；④decide-bench 环境检查补查 transformers；⑤预检通过后设 `GUJI_CV_L2_STRICT=1`（子进程继承；跑到一半 L2 编码器掉线直接抛，不再悄悄弃权），并写 `<产物根>/<册>/_deps.json`（4b 与每个 L2 头的状态、torch／transformers 版本、编码器目录，排障用；preflight／cli_v2 不进指纹）。根因实测（12-22）：官方 bb25260d 只有 pytorch_model.bin，torch≥2.6 默认 weights_only 读它报 UnpicklingError；在我机器上 transformers 5.24／5.27 都如此，缓存里即使有官方仓 PR 的 safetensors 快照（63a5aed2）也照读 .bin 而失败，所以与 transformers 版本无关；哪些机器中招取决于本机 HF 缓存里是否只有 .bin 与 torch 组合（GM2 扫 468 册：只出现在 12-19 至 12-21 部分 torch 2.16 机器，不是所有 2.16 机器一刀切）；.bin、官方仓 PR 的 safetensors（63a5aed2）、R2 分片三者逐张量比对**逐位相同**，所以换权重来源不产生产物差异。起因：云端缺 transformers，汉书／后汉书／三国志／康熙字典／全唐文／脉经约 4.4 万条待审候选 noctx、无人察觉（补跑册清单见 CV4 回报）。
- PATCH（CV1 12-21，用户令；**指纹变更：seal_detect 起过期**，出过 v0.1 的册不重跑；只有真检出新印的页产物会变）：`seal_detect.halftone` 改缺省开（关写 false，缺省开不进参数 dump）。网点斑块印（印色淡被扫成网点）：全上古文 002+012 全册 5 方全真、0 误报；010 前 40 页新检 1 方（010:40，叠图核过为真）；新唐书12、三国志03、汉书12 前 40 页 0 变；史記／脈經／殿本没原图数据未扫（殿本 vol35 p173 卷末淡印这类窄密度区以后也会记一方 crisp）。同日 grid_pitch_auto、grid_outer_fix 看了 010 的 6 页变化页叠图，差别在 12–73px 以内、肉眼分不出好坏，保持缺省关。
- PATCH（用户 12-21 令：缺省关的开关基本都改缺省开，也适用于定字；CV4；**指纹变更：align_ref／context_decide／group_decision／char_decide／decide_gate／cell_state 起过期**（cell_state 只因共用 seed_admit 参数源码，其产物对缺省不变；各书册配置没写过这些开关的，缺省改开后行为才变），出过 v0.1 的册不重跑，**不登 code_equiv**）：定字 20 个缺省关开关改**缺省开**（关写 `x: false`，缺省不进参数 dump；dump 去键规则同步反转）。decide_gate：`check_invariants`；align_ref：`coord_ref_hint`、`alt_more`；context_decide：`alt_columns`、`open_set_ref`；group_decision：`alt_columns`；char_decide：`handling_read`、`group_flow_pair_shape_veto`、`group_flow_llm_skip_half`、`group_flow_hou_shape_late`、`group_flow_ref_pair_coord`、`group_flow_pair_same_skip`、`witness3_knn_veto`、`cut_quality_detail`、`fold_ctx_strong`、`fold_ruling_first`、`ref_ctx_lib_dissent`、`replace_form_edge_exclude`、`follow_ref_skip_simplified`、`lane_coord_blind_guard`。证据：decide-bench small 全开对照，放错字不增、金标 0 变坏；其中证据够的 23 个缺省开，另 17 个暂缺省关（对位放宽类 14 个＋`alt_inherit_rare`＋备选换列护栏 `alt_require_matched`／`alt_slot_guard`）**暂缺省关**，待翻转格人点／第二种版式补证据（CV0 12-21 定）；另 51 个不改（留套书／书层 29、不能开 19、派生 3），原因写在各开关注释的「适用范围」，全表见 `doc/4-定字/开关缺省开处置-2026-12-21.md`。manager 注意：`decide_gate.check_invariants` 缺省开后产物多 4 项检测，待审细分 `cut_quality:<头>` 缺省开。
- 文意组排除（2026-12-22，CV4，CV3 三国志 tiegap-ab 文意判：16:107:2:9 千→干 放错、02:53:3:5b 同类）：`align_ref._same_group_near`（`lib_gate_near` 判同组）与 `seed_admit_pick.tie_to_ref`（`match_ref_tie_gap`）判「同字组」时，两字同属 `groups.wenyi` 文意组（千干、日曰、未末、己已巳 等）一律不算同组——文意组按上下文判，不凭库平分／库饱和让位给整理本。这两个开关本身仍缺省关（关时逐字节不变）；**指纹变更：align_ref 起过期**（`code_deps` 补登 `groups.wenyi`，不登 code_equiv）。测试 `test_lib_gate_near_excludes_wenyi_group_pairs`、`test_tie_to_ref_excludes_wenyi_group_pairs`；原 lib_gate_near 测试千干对改用大／太（非文意组）。
- PATCH（CV1 12-21，用户令修复开关不许缺省关；**指纹变更：border_detect 起过期**，出过 v0.1 的册不重跑）：`border_detect.grid_lattice_fallback`、`border_detect.grid_text_fit` 改缺省开（关写 false，缺省开不进参数 dump）。两个都只在网格模式的兜底情形生效（点名网格页选不出版框对／开口段没界行可验），4 本书（全上古文010、新唐书12、三国志03、汉书12）单开 A/B 0 页变；全上古文 001 书层早已开 grid_text_fit。同日测完不改缺省的：crop_fix（新唐书12 23/185 页变列号，归文渊阁套书层）、edge_strip（脉经）、fat_edge（全上古文）、grid_half_rules（010 39/180 页变坏，归殿本）、grid_pitch_auto、grid_outer_fix（010 各 3 页变，未定）。
- PATCH（用户 12-21 令：每个修复对所有书生效；CV4，全上古文 001 整页未对位）：`align_ref.edge_noref`（缺省**开**，关写 `edge_noref: false`，缺省不进参数 dump）——卷首尾落在参校本覆盖范围之外的页（本页 8-gram 一个 n-gram 都没命中、无对位字／坐标字，整册本页一侧一页也锚不上而另一侧有页锚得上）自动认定为无参照：`PageAlignRef.ref_kind="none"`、note「本页无参照（卷首尾，参校本不含）；…」，下游（cv 待审原因、manager）与册配置 `reference_profile: none` 同口径，S01／S02／R02 改落 `ref_none_solo`。只改标注，字与放行不变。起因：全上古文 001 p1–43（敘／凡例／職名／總目／目錄，参校本从卷一 p44 起）记成 S01 3169／S02 1561 格切分类，被误当正文页未对位；不是锚点参数问题。001 全册 align_ref A/B：p1–43＋176 共 44 页转 none，p44–175 逐字节不变；抽 15 页 3130 格 char_decide A/B：字、放行 0 变，1409 格转 ref_none_solo。16 个现网包（全唐文 001/031/060/120、殿本 01/04/13/50/90、史記 01/04、脉经 01、汉书 01/10/45、三国志 01/10、后汉书 01/30、全上古文 002/003/005/007/012、北行）只改封面空叶、卷首目錄（全上古文 012 p2–20）、卷末短叶，范围内的页一概不动。指纹：align_ref 重算（产物只在这类页变），下游按内容哈希只动这些页。
- PATCH（**指纹变更**：`seed_admit` 代码哈希变＋放行行为变，缺省开；用户 12-21 令「修复要在所有书里生效」、CV0 并入 v0.12.9；CV4，查四庫總目 decide wrong_admit）：`seed_admit.solo_self_exemplar` 改**缺省开**并修 bug。match_solo 系放行时，库判 same 所凭的刻例就在本页本列（册／页／列同、格号不论）→ 不放行、落人审（doubt `solo_self_exemplar`）。**bug**：`_same_column_exemplar` 原来按字面比册段，格号 `01:88:6:9b` 对不上刻例 `v2:vol01:88:6:6b`，开了也不触发；现剥 `vol` 前缀与前导 0 再比。起因：殿本 01:88:6:9b 管→總（字形库 g24 里刻例图是「管」却标「總」）。证据（只收紧，翻转方向只有放行→送审）：dev 上重放，殿本 01（1093 格 decide）solo 通道放行 19 格、同列刻例命中 8 格（7 格对、1 格错＝88:6:9b），wrong_admit 1→0；脉经第 1 册（1520 格）solo 放行 376 格、同列刻例 0 格，无变化；全唐文、史記随后补。写 `solo_self_exemplar: false` 的册仍关；缺省值不进参数指纹。端到端用例：`tests/decide/test_seed_admit_solo_self_exemplar.py`（殿本 `01:`／`vol01:` 版式、通用版式各一）。台账：ai-team `domain/CV/CV4/定字事故台账/`。

## [0.12.11] - 2026-12-22

- 本版从 v0.12.10 摘：CV2 lost_bar 五笔（eb8edd1a、3437b339、7449c13c、b8d231b6、a1012067）＋be7c6d2b（脉经 19 格四个缺省关开关）、GM4 6291fbb7（circle_recall 只收框住恰一个大字格的圈）、汉书02线 c5e2b636（seg_screen 评测）。**指纹变更：cell_shrink 起过期**（lost_bar 缺省开；各书只有字框边带横条＋界行的格会变产物；出过 v0.1 的册不重跑）。column_warp、row_segment 代码变但缺省逐字节同（rc 上後漢書 31 九页重登 code_equiv）。
- PATCH（CV2，用户 12-21 令修复开关不许缺省关；MJ 验证）：`cell_shrink.side_rule_trim.lost_bar` 缺省 **2.0＝开**（写 0 关，缺省不进 dump）：收界行的保护里，块在框内的形状贴上/下沿、跨度≤0.3 框高的横条（版框上下横条咬进框沿）不算丢墨，同一条界行上断开的细竖段也不算丢墨，界行就能收掉。起因脉经 1:47:4:head:1。证据（a1012067 上重跑）：脉经 cut-2e-frame 0.9167→0.9444；cut-lr-frame 六书 frame 0、cut 只两格已登记（史記 42:2:2:2、朱楓林集 mbj 那格）；整册开/关：朱楓林集册1 113 页 0 页变，全上古文010 180 页 4 格变（都收掉框内界行、看图 4/4 变好），p170:10:3 与关着一致。
- PATCH（CV2／MJ 脉经 19 格，缺省关，按页开）：`column_warp.edge_expand_flat_bar`、`row_segment.manual_follow_window`、`cell_shrink.manual_fit_clamp`、`cell_shrink.side_rule_trim.max_comp_w`。edge_expand_flat_bar 0.25、max_comp_w 0.02 待 cut-bench 对照（#30235–#30264）变坏 0 再议缺省开；manual_fit_clamp 有伤笔风险，保持按页开。
- PATCH（GM4）：`frame_detect.circle_recall` 二遍圈只收框住恰好一个大字格的（v0.12.10 版在夹注小字上出大量假圈，**v0.12.10 上不要开**）；康熙03 整册试跑圈 112→135、旧圈不丢、新增 23 个 19 真 4 假（假圈读不出或分数 ≤0.52，须进待审）。缺省关、code_equiv 已登。
- PATCH（12-22，汉书02线）：`seg_screen_run` 卷首题列（`cover_tpl` 旗）不查「漏切tail」与「对位串错」：cover_tpl_dp 一字一格切对了，列尾版心／印章噪点被报漏切、参校本卷首叶不同被报串错，整册 P1 轮检误挡（汉书38:2:2、40:2:1）；非题列检出不变。筛查属 eval，不进步骤指纹。

## [0.12.10] - 2026-12-22

- 本版从 v0.12.9 只摘 GM4 59091edd＋0a85587b：`cell_shrink.frame_detect.circle_recall`（圈二遍：拉直列图上细淡偏心的圈，康熙第3册 58:5:11；缺省关，不进参数 dump）。code_equiv 已登（康熙册03 五页逐字节同；rc 上 old 改挂主线类）。**指纹对 v0.12.9 0 步变**，升钉不过期；书层开了的册 cell_shrink 起重算。

## [0.12.9] - 2026-12-22

- 本版从 v0.12.8 摘：c0ba5a5d recall_x_tol（KX）、284ee9e3／2e21d1d6／e1b83947／6f85bd2b（CV2 跨列框）、bc5ccc47（CV4 decide-groups score_rev 6，发后 GM2 重标 decide-groups 基线）。指纹对 v0.12.8 0 步变，升钉不过期。
- PATCH（KX 12-21，康熙字典 p55 右上「制」单字框漏检；**指纹变更：无**——新开关缺省 0、关时不进 dump，code_equiv 已登记（04 的 5 页逐字节同 origin/dev））：`cell_shrink.frame_detect.recall_x_tol`（缺省 0＝不放宽，需同时开 `recall`）：二遍把框左右边的搜索窗从 ±12 放宽到这个值（参考列宽 190 下的 px）。根因：框的左边相对半行中线偏 +18px（单字框窄于半行），首遍与二遍都在 ±12 窗外。取 20 时在第 4 册 70 列抓拍上 10 列多出 1 个短框（真框约五成：制、孫、韻 等；其余是大字笔画被当框边，限于 `weak`，只在抹线时动细墨），旧框一个不少（有 1 个旧框左边平移 3px）。新增框都标 `weak`，标注层不收。
- PATCH（CV2 12-21／22，KX 康熙字典跨列书名框；**指纹变更：无**——开关缺省关、关时不进 dump；cell_shrink／frame_detect 已登 code_equiv：康熙册04 七页、脉经册6 四页（CV2），rc 上 CV0 後漢書 31 九页复核）：`cell_shrink.frame_detect.seam_open`（开口量＋补找开口片＋页级 fid 链接，in_frame 加 fid/part/parts/cont/top_open/bottom_open/orec）、`recall_dash`（找虚线框，标 weak＋dash，单格虚线框不收）；老框 group 保号（康熙册03 全册 88 页旧格 group 0 变）；新增 `pgedge` 字段标开口在本页边缘、接上一页或下一页的框，跨页配对由 manager 做；cont 不落待审原因，cv 只记事实。开 seam_open 要 manager ≥0.8.59（按 fid 合框），执行机与导出标注层机器都要满足；weak 框只进 cord fr 供网站抹线，不进标注层。
- PATCH（只改评测，不碰 Step，指纹无变化；CV4 12-22，殿本 decide-groups wrong_admit=1 的成因）：`decide-groups` 吃 decide 打分行时，`canon_flip` 记了「按本书码位表算同字」的格（殿本 01:2:5:11 策→䇿），组分类仍按字面比、记成放错字，与 decide（score_rev 6）口径不一致。`group_score.anchored_inputs` 对 canon_flip 且 decide 判放对／拦住·首选对的格，产物字改记为金标字；日曰、己已巳等 FOLD 同字没有 canon_flip，不改写。decide-groups `score_rev` 5→6（殿本 n=171：wrong_admit 1→0，其余不变；不可与旧值直比，需重标基线）。测试 `tests/eval/test_group_anchored_canon.py`。

## [0.12.8] - 2026-12-21

- 本版从 v0.12.7 只带不改产物的几笔：89693959 glyph_candidate 登记页级并行（core/parallel.py，三国志 14 共 87 页串行与 4 进程产物逐页同，260→66 s）；9d4df082 字形库嵌入按行缓存（与整库现算逐位相同，用户 12-21 同意性能提升）、9b689cde 候选字前置检查认 emb_pack、482c1d97 指纹覆盖守卫与登记表搬回 cv、0edbbc6d／83c4f9b0 切笔护栏登记。指纹对 v0.12.7 0 步变。

## [0.12.7] - 2026-12-21

- PATCH（CV2 12-21，字貫用）：`column_trace.grid_snap_gap`（缺省关＝None，不进参数 dump）——网格列内部切线挪到 ±reach 列距内最空的缝；另把 `column_span`／`seam_rows` 拆到 `impl/free/free_span.py`，line_ocr 改依赖它，以后改 free_cells.py 不再让 OCR 过期。
- 指纹：对 v0.12.6 0 步变。line_ocr／column_trace／cell_cut／free_to_cells 已登 code_equiv（CV2 字貫册10 真 PaddleOCR 10 页逐字节同，CV4 复核）；ColumnTraceParams 缺省 params_hash 仍为 3a3d97d3。书层写 `params.column_trace.grid_snap_gap: 0.2` 才生效（开了的册 column_trace 起过期）。

## [0.12.6] - 2026-12-21

- PATCH（CV4 12-21，字貫册3 单横错放，GUJI-792；**缺省开、不分书；指纹变更：char_decide 起过期**，出过 v0.1 的册不重跑）：`seed_admit.flat_bar_veto`（缺省 true，缺省不进 dump，关写 false）扁条闸——放行字是 一二三丁、非人裁、字框像框线残段（框高 <0.10×本侧中位数 thin／本侧列端且 <0.15× lane_end／框宽 <0.6× narrow／宽高比 >9 long_bar，全是相对比值，本侧不足 4 格不判）→ 退回待审，doubt `seg_defect`＋`flat_bar`（待审原因 S04，细分 frame_residue）。回放：字貫 419 格 AI 判读拦坏格 147/206、误拦真字 1/201；殿本／汉书／全唐文／史記／三国志／后汉书放行的 7,301 格一二三丁拦 29（0.40%，误拦上界）。见 `doc/4-定字/扁条闸.md`。
- PATCH（CV4 12-21，字貫册3 单横错放，GUJI-792；**指纹变更：char_decide 起过期**，code_equiv 待登）：**AI 判「不对」否决读口**。`confirm v=not_a_char level=ai`（actor=model，shape＝被否字）不再被忽略：`lookup.human_chars(ai_veto=…)` 记下同格最新的 AI 否决（过绑定表；人裁钉／人跳过／人判无字在先的不理，之后的钉／人裁盖过它），`seed_admit._ai_veto_pass`（在人跳过闸之后）把机器放行的格退回待审、doubt `vision_flag`（待审原因 X02）＋`ai_not_a_char`，`evidence.ai_not_a_char` 挂事件／被否字／理由。不当人裁、不进排除名单；无此类事件时产物逐字节不变。manager 须让 crop_exclude／gold_add／glyphdb_admit 撤票跳过 level≠human 的 not_a_char。见 `doc/4-定字/AI否决读口.md`。
- 本版从 v0.12.5 带这两笔（5a99c6ef AI 否决读口、328413d2 扁条闸 seed_admit.flat_bar_veto）。扁条闸按 11-30 开关缺省规矩缺省开：字貫（自由版式）419 格回放＋殿本／汉书／全唐文／史記／三国志／后汉书（刻本 grid）7,301 格回放，误拦上界 0.40%；个别书在书层写 flat_bar_veto: false 关。AI 否决读口在没有 AI not_a_char 事件时产物不变，配 manager ≥0.8.50（撤票跳过 level≠human）。
- 指纹变更：char_decide 起过期（char_decide、cell_state、group_decision），出过 v0.1 的册不重跑。

## [0.12.5] - 2026-12-21

- PATCH（用户 12-21 令：每个修复对所有书生效；CV4，全上古文 024 整理本全简体）：**整理本简体→繁体统一处理**（新 `utils/ref_script.py`，**缺省关**〔12-23 改：用户 12-22 14:48 定不区分简繁、按形近字组，先转繁再当证据与之相反；要开写 `references[].script: auto`〕）。凡按册配置 `references[].file` 取整理本的地方（align_ref、证人 `report.witness`、`page_map_ref_file` 逐列文本、补缺本）统一走 `reference_path()`：整理本汉字里「真简体字」（`config/dicts/ref_s2t.tsv`，2471 字，`scripts/gen_ref_s2t.py` 由 OpenCC 单字表去掉繁体里本来就是正字的字〔于后丑咸占叶…〕生成）占比 ≥2.5% 才整本按表 1:1 转繁（长度、偏移不变），转后副本放临时目录、不写语料库；不够就原路径原样返回——**简体占比低的整理本路径、内容、指纹全不变**。实测 165 份整理本仅全上古文 023（3.3%）／024（23.5%）／081（4.3%）／096（6.3%）超阈，其余 ≤1.43%。024 p30–90 对位覆盖 76.9→92.0%、放行 64.4→82.5%、放行字里简体 1322→55。逃生口：环境变量 `GUJI_REF_SCRIPT=off`，或 `references[]` 条目写 `script: off`（不转）／`script: trad`（强制转）。**指纹变更：简体占比超阈的册 align_ref 起过期**（语料指纹随转繁副本变，本就该重算）；其余册 align_ref／row_segment／char_decide 模块变动已登 code_equiv（024 繁体本 align_ref 10 页、char_decide 5 页逐字节同）。测试 tests/utils/test_ref_script.py。全上古文册不必再手工转繁整理本。
- 本版只从 v0.12.4 带转繁这一笔（b4c5c261）；align_ref 对 v0.12.4 逐字节等价已登 code_equiv（CV4，024 繁体本 10 页），简体占比不超阈的书指纹 0 变。**全上古文 024 等册重跑后新放行的约 3200 格没有验收，口径等用户定，落册（land）前先别落。**

## [0.12.4] - 2026-12-21

- PATCH（CV2 12-21，字貫册10 盲标验收用，ZG 要）：`cell_cut.em_ac`（缺省关）小注字距用行墨量自相关估，不用墨宽×1.08；`cell_cut.seam_vr`（缺省关）中缝很空又很高的「大字区」当两线小注块、不当大字头。册10 盲标 80 列：em_ac 并格 49→22／48→37；seam_vr 假字头列 12→3、小注漏格 60→17／73→41，代价 4 个真字头区误拒。缺省关时产物逐字节不变。
- 指纹变更：free 版式 line_ocr 起过期（line_ocr 的 code_deps 含 impl.free.free_cells，跟着变；cell_cut 参数类加字段；产物在缺省关时不变，未登 code_equiv）。grid 版式不经这几步，不受影响。
- 只从 v0.12.3 带这两笔（22b70df6、39aae0b3）；dev 上缺省开那批、AI 否决读口、转繁、lib_emb_cache 未带，另发。

## [0.12.3] - 2026-12-21

- PATCH（汉书01线 12-21，1738fee7；只改筛查口径、不进指纹、产物逐字节不变）：`eval/seg_screen_run` 的 block_tall（字块过高）不再查带 `cover_tpl` 旗的列（卷首页题列，P0-D cover_tpl_dp），免得 seg_gate 把字形本来相连的题列当「回退 1 列」拦住整册落册（汉书06 P1 试点 #30080）。
- 只从 v0.12.2 带这一笔；dev 上缺省开那批（edge_half_col、col_kind_relax、bottom_bar_reslope、border_detect 九开关、edge_noref、flat_bar_veto、转繁）、AI 否决读口、lib_emb_cache 未带，等 P1 后另发。

## [0.12.2] - 2026-12-21

- cell_cut.flat_keep（CV2 c1976ba7，缺省空＝产物逐字节不变）：按格人定被标线的格不是线（取消 flat）或仍当线（drop，rule_seg=-2，flat_blank 下配好再丢）；free_to_cells 认 rule_seg=-2。字貫手钉 9 格用。
- 指纹变更：cell_cut、free_to_cells 起过期（参数类加字段；缺省空时产物不变，刻本链产物不变，不登 code_equiv）。
- 只从 v0.12.1 带这一笔；dev 上 edge_half_col／col_kind_relax／bottom_bar_reslope／border_detect 九开关缺省开、edge_noref、lib_emb_cache、AI 否决读口、flat_bar_veto 等未带，另发。

## [0.12.1] - 2026-12-21

- PATCH：补登 code_equiv（seg.patch_line / cell_shrink、row_segment 对 v0.11.42 逐字节等价），避免未用新开关的书被判 cell_shrink/row_segment 过期。无算法改动。

## [0.12.0] - 2026-12-21

> 发版说明（WYG 复盘线，P0 前移修复收口；从 dev 6cd1e858 切，用户 12-20 令 P0/P1 全开；配底库 b42、manager ≥0.8.47）。
> - **指纹变更：row_segment、cell_shrink 起过期（check_fp_change v0.11.42→HEAD：row_segment、cell_shrink 两步；column_warp、seed_admit 五模块的改动已登 code_equiv 等价）**，来源见下面各条；全部新开关缺省关，缺省关的册产物逐字节同，已用真页登 code_equiv（P0验证记录.md 逐项）。唯一例外：`patch_line_erase.keep_ring` 缺省开，只对开着 patch_line_erase 的册有变（汉书 47:54 一格），按真变化。
> - 要生效的开关由配置组 wenyuange@25 打开：column_warp.head_extend 360、row_segment.end_ink_absorb、row_segment.cover_tpl_dp、char_decide.symbol_coord_dup。
> - 未带 dev 上 d85ddd1a（edge_half_col 缺省开）、1d3a05b3（col_kind_relax／bottom_bar_reslope 缺省开）：这两项会改所有书的缺省产物，归 CV0 另发版。


- MINOR（12-21，WYG 汉书02线 P0-K）：`char_decide(seed_admit).symbol_coord_dup`（缺省关，不进 dump）——符号通道（`symbol_ref_blank`／`symbol_shape`）把「无锚定对位字、坐标兜底字非空、且这个字恰是同列同行（同 sub）相邻格（±1）的锚定对位字」的格当空格位。起因：汉书 36–53 约 708 格 ○ 圈号（库首位 ○ cov 0.98–0.99）进 `ref_final_diff` 待审——整理本不录 ○，锚定对位对 ○ 无字（插入位），坐标兜底顺着往后数、借了下一格的字（「○宋祁曰」里 ○ 的坐标字是「宋」，下一格「宋」锚定对位就是「宋」），`symbol_ref_blank` 要求坐标位是空格、`symbol_shape` 遇整理本此位是别的字一律不碰，两条都不认。**不是 patch_line_erase 造成**（P0验证记录 P0-A）。45 册 130 个「宋」坐标字全是相邻锚定字的重复（01–35 每册 0–7 个：校语「宋祁」在列传才密）。实现 `_coord_dup_as_blank`（只改给符号通道看的坐标表）、参数 `symbol_coord_dup`、开关登记表一行；测试 `tests/decide/test_symbol_coord_dup.py`（5 条）。本机真页（汉书 45 册 p3/98/101/131，开／关同代码 A/B）：12 个目标格＋45:3:5:20b 共 13 格由待审变放行 ○（通道 symbol_ref_blank），四页其余格逐格不变。**指纹变更：char_decide 起过期（只对开了该开关的书；关着逐字节同，code_equiv 见下）**；组层 @25 开，随 P1 整册重放。
- `row_segment.cover_tpl_dp`（缺省关，WYG P0-D，2026-12-21，三国志线）：**卷首页题列字形模板 DP 入步**。卷首叶（参校本某列整列以「欽定四庫全書」开头；`cover_tpl_head` 可改）前 `cover_tpl_cols`（4）列，在「压着印框」或「格网切格数≠参校字数／格高越出 0.5–1.6em」时，按参校字串在字形库（`roster_glyph_db` 刻例）里取模板，在列 y 轴上做 DP（窗数＝字数，`impl/wenben/tpl_dp`），落成整列格（列旗 `cover_tpl`，人钉照旧优先）。页型自动认，不再手工 `seg pin --ys`。守卫写进代码：格网切对且无印泥的列不动；DP 窗内墨跨度/字数 >1.3em 的稀疏列不用；平均窗代价 ≤0.85、单字 ≤0.95；邻列字串在本列墨上对得更好（低 0.03 以上）＝参校本错一列；格网切的格在同一把尺子上代价不比 DP 高 0.05 以上就不动（干净页如 14:55 格网已紧，DP 只会把格铺满），不用（整页错一列页，如三国志 18:29）；首尾格高夹到 1.4em（防 TALL）。参数 `cover_tpl_*`（全缺省值不进参数 dump）；开着时 `roster_glyph_db`／指纹自动填。**指纹变更：row_segment 起过期**（改了 row_segment 模块源码；缺省关的册产物逐字节同，但未跑 code_equiv——要真页数据，随统一整册重放前的发版一并登记。开着 `cover_tpl_dp` 时 `cover_tpl_rev`（tpl_dp.REV）进参数 dump，tpl_dp 不进 code_deps——keben 步 code_deps 不许含 impl.wenben）。**后补守卫（REV 3，后汉书线回验 138 页 520 列后）**：空窗闸（窗内笔画块墨量 <0.02em² 的窗＝DP 落空白处，不用）与两端残字闸（≥8 字列首窗之上/末窗之下仍有笔画墨占比 >`cover_tpl_max_out`=0.25，不用，防漏掉列首/列尾字，如 21:159:4、20:63:3）。三国志 88 列回归：用 64、其余格网保留。测试 tests/impl/test_tpl_dp.py。**未发版，等 P0 全部合进 dev 后一次切版**。回归：三国志 24 页卷首页，数字见 ai-team `P0验证记录.md`。

- `cell_shrink.patch_line_erase.keep_ring`（缺省开，WYG 12-20 复盘 P0-1）：整块墨是个圈（○ 圈号，断成上下弧也算；外接框近圆、墨 ≥80% 在椭圆环带、圈心空）就一点不擦。起因：汉书 21／29／36–53 地理志 ○ 被 patch_line 当版框线抹掉上弧，参校兜底成「宋」（汉书02线实测约 700 格）。**指纹变更：cell_shrink 起过期**（seg.patch_line 是 code_dep；缺省关 patch_line_erase 的册产物逐字节同，真页 code_equiv 见句末）。参数 `keep_ring/ring_aspect/ring_band/ring_hole`，开 patch_line_erase 的册参数 dump 会多这几项。测试 tests/seg/test_patch_line.py。**未发版，等 P0 全部合进 dev 后一次切版**（避免三书页级重放混版本）。 **code_equiv 真页（汉书 12-21，对 v0.11.41）**：patch_line_erase 未开的册（10）cell_shrink 6 页逐字节同；开着的册（45 册 7 页擦过线渣的页、21 册 ○ 页、47 册 6 页）45／21 逐字节同，47 p54 一格不同（keep_ring 让该格不再被擦，`patch_line_erased` 旗少一条）→ **指纹变更：真变化（对开着 patch_line_erase 的册）**。
- MINOR（12-21，WYG 汉书02线 P0-B）：`column_warp.head_extend`（缺省关，关时不进 dump；>0 为至多上提的页图 px，建议 360）——抬头列窗口上界只在抬头框线心上开 `head_pad`(30)，两级抬头／夹注抬头的首字整个落在窗口之上，列图里没有、row_segment 切不出格（后汉书 24:11:2 整页 7 列、30:91:2／5、30:92:6，后汉书线 12-21 回归「必过」4 例）。开了：窗口上界之上、紧贴上界处有墨就一路向上量连续墨（遇版框横带停、空行超 60 行（约半个字距）停），上界提到最远墨上方 8 行；只对抬头列、只上提。实现 `seg/head_extend.py`（不进 code_deps），测试 `tests/seg/test_head_extend.py`。本机真页：后汉书 24:11 七列、30:91:2、30:91:5、30:92:6 首字全部进格；24 册其余 5 个有抬头列的页（3/7/8/12/23）上界、格数逐列不变。同时 `end_ink_absorb` 修一处假旗：列里有抬头格时不查首格上边外（那是抬头字，已是格；30:91:2 原来被打 `end_overrun:head`），`END_ABSORB_REV` 1→2。**指纹变更：column_warp 起过期（只对开了该开关的书；关着逐字节同）**；组层 @25 开，随 P1 整册重放（抬头列窗口一动，下游整页重切）。
- MINOR（12-21，WYG 汉书02线 P0-B）：`row_segment.end_ink_absorb`（缺省关，不进参数 dump；开时 dump 带 `end_ink_absorb_rev`）——列首格上边外／列尾格下边外紧邻的连续墨 e ≥ 0.4×格高且延框后格高 ≤ 1.25 个字距 → 框边外延 e+3（吸收，夹注末格 a／b 各自量，夹注上限按夹注格高）；延框会超 1.25 个字距（框外是整字＝漏格）只打列旗 `end_overrun:head|tail:<格>:<e>`，不动框。人钉列、职名列、骑线列不经此处。实现 `seg/end_absorb.py`（不进 code_deps，同 thin_strip），测试 `tests/seg/test_end_absorb.py`。判据取自汉书 30 列、后汉书 68 列、三国志 52 列手钉；汉书 20:92:5 去钉后本机重跑，吸收结果与手钉 y1 逐像素一致（2461），09:78:6、13:23:4、18:67:6 只打旗，22:188、37:55、47:73 吸收。**指纹变更：row_segment 起过期（只对开了该开关的书；关着逐字节同）**；组层 @25 开，随 P1 整册重放。**真页回归（后汉书线 12-21，68 列）**：单端截字吸收 13/13 与手钉一致；整字落在列窗口之上的列不是本开关能管的，见 `column_warp.head_extend`。

## [0.11.42] - 2026-12-21

> 发版说明（CV0）：PATCH，从 v0.11.41 切＋cherry-pick CV2 e17f54d7、e3bbe5a8。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 free_to_cells 起过期**（幼學、字貫；两项缺省关，代码改了按真变化）。刻本链 0 步变。
> - `free_to_cells.pair_best`（缺省关）：框线标记时在「配好再丢／先丢再配」里挑格位界单调、两线行重叠多的。
> - `free_to_cells.flat_blank`（缺省关）：cell_cut 标的框线不丢、留在格位里记 blank。字貫册 3/4 重切用。
> - 未带 dev 上 e85be10b（row_segment.end_ink_absorb）、a16913b2（patch_line_erase keep_ring）：刻本链 row_segment／cell_shrink 指纹变、未登 code_equiv，待作者补登后随下一版。


## [0.11.41] - 2026-12-21

> 发版说明（CV2）：PATCH，从 v0.11.40 切、只带两个纯评测提交，**指纹不变**（check_fp_change --base v0.11.40：0 步变）。起因：GM2 12-21，脉經册 1 cut-2d 整册单反复失联，改页段跑再合并。

### 新增
- 评测：cut-2d 加 `--arg pages=起-止,页`（只跑这些页的金标列，页段单用于定位执行机失联；不当基线）。GM2 12-21：脉經册 1 整册单三次失联。
- 评测：cut-2d 结果 `metrics.parts` 带原始计数；`python -m open_guji_cv.eval.benches.cut merge <页段结果目录…> --out <目录>`（`cut.merge_results`）把各页段结果合成整册结果，重算 col_exact／cell_F1／by_vol 等（只吃本版起跑的页段，页段不许重叠）。

## [0.11.40] - 2026-12-21

> 发版说明（CV0）：PATCH，从 dev 6af6bbfe 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 cell_cut 起过期**（幼學、字貫；CV2 6af6bbfe `cell_cut.end_line_w` 缺省关，代码改了按真变化）。刻本链 0 步变。
> - `cell_cut.end_line_w`（CV2，缺省关）：小注线首／尾格又宽又扁的横条＝版框顶／底线，标 rule_seg=-1 配格位后丢（字貫册 3）。
> - 形近字组登记 丙／内（康熙字典，只登记 evidence）；评测护栏 primary_drop、result.json primary.dir（已随 v0.11.39）。

## [0.11.39] - 2026-12-20

> 发版说明（CV2）：PATCH，从 v0.11.38 切、只带两个纯评测提交，**指纹不变**（check_fp_change --base v0.11.38：0 步变）。起因：SCADA 12-20 复盘第 4 项，脉經 layout line_ok_rate 0.859→0.7821 被护栏判 ok。

### 新增
- 评测护栏：`BenchSpec.primary_dir`／`primary_tol`——设了且带 `--against` 时，主指标比上版退步超过容忍度（`max(primary_tol 缺省 0.02, 1/n)`）追加护栏 `primary_drop`，越线 regressed（SCADA 复盘第 4 项：脉經 layout line_ok_rate 0.859→0.7821 曾判 ok）。已给 layout、page-survey、cut-2d、cut-gate、cut-2e-frame、cut-2e-ink 设 `min`。dataset `guards/*.yaml` 的行可省 `limit`、写 `baseline`＋`margin`（下限＝baseline−margin）。只改评测判定，不动任何 Step 产物。
- `result.json` 的 `primary` 多一个 `dir`（min／max，spec 设了才写），manager 用它判「未对照」（有 dir 且 against 为空）。

## [0.11.38] - 2026-12-20

> 发版说明（CV2）：PATCH，从 v0.11.37 切、只带一个纯评测提交，**指纹不变**（check_fp_change --base v0.11.37：0 步变）。

- **eval（纯评测）**：切字类 bench（cut-2d／cut-gate／cut-rulers／cut-alt-cover，`cut.py`／`cut_warp.py`／`cut_perturb.py`）的 pred/ws 拷贝里，只读的字形库 `glyph*.db` 也走硬链接（`linkcopy.CUT_READONLY_SUFFIXES`；row_segment 的 roster_glyph 只 SELECT 不写库）。v0.11.34 只链了原图，脉经 bench 每份 pred 仍整拷三个约 700MB 的库而 ENOSPC（GM2/MJ 12-20）。读字类 bench（read_page 等会改库）不动。CV2 2026-12-20。

## [0.11.37] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 62e958a8 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 cell_cut、free_to_cells 起过期**（幼學、字貫；CV2 62e958a8，缺省关逐字节同但代码改了，按真变化）。刻本链 0 步变。
> - `cell_cut.flat_fix` 框顶线改标 `rule_seg=-1`，`free_to_cells` 配好 a/b 格位后再丢（修 ZG 报真「一」误丢 3 格）。**v0.11.36 的 `free_to_cells.pair_by_rows` 已删**（被此取代；书层写了的话删掉那行，留着也只是被忽略）。

## [0.11.36] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 86bad3f9 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 free_to_cells 起过期**（幼學、字貫；CV2 86bad3f9 `free_to_cells.pair_by_rows` 缺省关，代码改了按真变化处理）。刻本链 0 步变。
> - `free_to_cells.pair_by_rows`（CV2，缺省关）：夹注 a/b 两线按行重叠配格位，不再按序号配（补 flat_fix 丢线后 a/b 错位）。字貫与 flat_fix 一起开。

## [0.11.35] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 942ef031 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 cell_cut 起过期**（幼學、字貫；CV2 942ef031 `cell_cut.flat_fix` 缺省关，代码改了按真变化处理）。刻本链 0 步变。
> - `cell_cut.flat_fix`（CV2，缺省关）：小注线上紧贴字顶的细横条（书名框顶边线）丢弃，被拆笔画的扁格（「三」拆成「一＋二」）并格。字貫升钉后写 `params.cell_cut: {flat_fix: true}` 重切。
> - `border_detect.bottom_bar_reslope`（CV1，缺省关，全上古文 005:30／001:123／009:24）：下框按粗条上沿重拟倾角；指纹不变。
> - 另：页缘半列诊断脚本、rerun_prep.sh 支持非 root 执行机。

## [0.11.34] - 2026-12-20

> 发版说明（CV2）：PATCH，从 v0.11.33 切、只带 bench 拷贝硬链接这一个提交（dev 上其余未发版改动不带）。纯评测改动，**指纹不变**（check_fp_change --base v0.11.33 应 0 步变）。

- **eval（纯评测，PATCH，指纹不变）**：bench 拷冻结工作区／借库改硬链接优先（新 `eval/linkcopy.py`：原图按后缀、`.borrowed` 全部走 `os.link`，跨盘或不支持退回 copy2；products 等会被管线重写的文件仍实拷）。修脉经 bench 在执行机 ENOSPC（pred/ws 整份拷含 data_full、借库 .borrowed 一次十几到二十 GB；GM2/MJ 12-20）。涉及 cut-2d／cut-rulers 等共用的 `cut.py`、`cut_warp.py`、`cut_perturb.py`、`cut_vol.py`、`read_vol.py`、`read_page.py` 与 `cut_bench.freeze/…` 拷原图。CV2 2026-12-20。

## [0.11.33] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 197f5dab 切。配底库 b42、manager ≥0.8.23（KX fill_second_opinion 配 manager dev b4b2dc0，随下个 manager 版）。
> - **指纹变更：column_geometry 起过期**（CV1 082f28c9 col_kind 窄边严路，真变化无开关；只影响开 col_kind_guess 的册、只会少认版心列）。
> - **指纹变更：free 版式 column_trace 起过期**（幼學、字貫；CV2 69a55f1a、197f5dab grid_fixed_tol 只字貫开；总管定按真变化，不登 code_equiv）。
> - align_ref.fill_second_opinion（KX，GUJI-797，缺省关，已登 code_equiv）。

- PATCH（12-20，KX 康熙字典第 3 册，GUJI-797；**指纹变更：无**（缺省关时产物逐字节同，align_ref／align_ref_fill 已登 code_equiv，03 册 8 页））：新参数 `align_ref.fill_second_opinion`（缺省关、不进参数 dump，须 `page_fill: 3`）——主参校本有字的格，`use: fill` 补缺本读法字面不同就写进 `PageAlignRef.ref_fill` 当点校候选（`align_ref_fill.second_opinion`）；不动 `chars`／`coord`／`ref_hint`／`cell_ref_kind`，放行集合不变。见 `doc/开关登记表.md`；测试 `tests/decide/test_align_ref_fill.py`（6 条）。

- PATCH（新开关 `border_detect.bottom_bar_reslope`，缺省关、不进 dump；CV1 12-20）：下框落在几十 px 厚的粗黑条上时联合搜索倾角几乎不定（±0.03 内峰值只差 1%），半高宽评分取到极端倾角，线一头切进条里，条落进列内成末格（全上古文 005:30：slope 0.031，真条约 0.0125）。开了就沿线 ±160px 取「条上沿」按竖条拟 Theil-Sen 直线，倾角差 ≥0.008，或倾角没差但线落在条里（比条上沿低 ≥12px，001:123 线在 65px 条中腰）才换；线截距取内点条沿里最靠上的一条（条沿弯时不压进条、也不比最近的沿高出弯曲量以外，009:24 中位截距在边列比条沿高 52px，改后 13px）。005 全册 164 页开后 43 页下框有变（多为 double→single，p30 改成 slope 0.0125/y 5830），**只有 005:30 看过图，整册开前请 SGW 抽查**。关着产物不变：010 册 180 页逐页一致，已登 code_equiv（steps.border_detect、impl.keben.border）。
## [0.11.32] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 0a961e35 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：column_geometry 起过期**（CV1 定：col_kind_relax 在 v0.11.18–31 正式版写死开，现缺省关，认真变化；align_ref 指纹另变（fuzzy_replace 缺省关）也在其下游，一并算过期）。border_detect 已登 code_equiv 不变。
> - **指纹变更：free 版式 cell_cut 起过期**（CV2 298ace57 free/mixed 大字头拼字候选等，只影响幼學、字貫；总管定按真变化，不登 code_equiv）。
> - 需要保留版心放宽的页，各书用 `page_switches`（step: column_geometry, set {col_kind_relax: true}）按页重开：新唐书12 p33/147/161/169/179（CV1 12-20 按工作区配置逐页实测 185 页；原「约 11 页」清单是裸册配置结果、作废）；三国志03 p135/151/167/197、汉书13:60 为裸册配置结果、**未复核**。组层不写该开关。
> - 修全上古文（SGW）密墨本 94 列整列误杀；另带 edge_half_first（三国志 T5）、align_ref.fuzzy_replace（KX）、frame_detect 人钉列找框（#2832）、row_segment 压印题名列路由（汉书 p2）、seg.ring_read（#2828 已随 v0.11.30）、夹注并排两小字判据、形近字组（康熙 13 对、冇有）等。

- PATCH（CV1 12-20）：`seg/col_kind` 窄边严路在 0.80–0.85 倍档（c60fd4b 放宽出来的）要再比同页正文列中位高 ≥0.25（`FISHTAIL_MARGIN_MID`）才认版心，全上古文 011:110 col1（0.846 倍、卷题大字笔画峰 0.99、正文中位 0.80）不再误判；汉书12:37（0.80 倍真版心）复验仍认。≤0.80 倍窄边与其余档不变。**指纹变更：col_kind_guess 开着的册 column_geometry 起过期（只会少认 0.80–0.85 档里峰差不足的列）。**
- PATCH（新参数 `column_geometry.col_kind_relax`，缺省关、不进参数 dump，缺省产物同 c60fd4b；CV1 12-20，修 0900de28 在全上古文密墨本误杀正文列）：12-16 的版心兜底两路放宽（窄边鱼尾 ≥0.72 且高 0.20、整宽贴边列峰 ≥0.93 且高 0.25）在密墨本里贴边正文列峰也 0.9–1.0，SGW 007 等 94 列整列 cells=0（007:145:13 是真正文列）。现改为 `col_kind_relax` 开关（缺省关，列线与 col_kind 回到 c60fd4b 行为），**文渊阁套书缺省写开**（新唐书 12 约 11 页窄边、三国志 03 共 4 页整宽版心，汉书 0 误报）；放宽路量峰前先抹掉贯通粗竖条（`fishtail_peak(debar=0.5)`）。split 0.75／版心窄边 0.85 倍（c60fd4b）不变。007 的 14 个误杀样例页缺省复验全回基线。**指纹变更：column_geometry 代码哈希变、产物对 0900de28 之后重跑的册有变，对 c60fd4b 逐字节同；开关写开的册 column_geometry 起过期。**
  - **更正（CV1 12-20，按 CV0）**：套书/组层不写 `col_kind_relax`（组层一开 22 本书整册从 column_geometry 过期）；受益页（新唐书12 约11页、三国志03 4页、汉书13:60）用 `page_switches`（step: column_geometry, set {col_kind_relax: true}）按页开。v0.11.18–31 正式版里放宽写死开，本条走 (a)：认真变化，**指纹变更：column_geometry 起过期**，受影响页按 page_switches 开回 relax 与 main 对齐，不登 code_equiv。

- PATCH（12-19，WYG 三国志线 T5「页缘半列」；**指纹变更：无**（缺省关时产物逐字节同，CV0 後漢書 31 九页登 code_equiv））：`border_detect` 新开关 `edge_half_first`（缺省关，不进参数 dump，按页开用 `page_switches` step=border_detect）与 `impl/keben/crop_fix.fix_edge_half_first`——页图右缘把首列裁成半列、探出的 `expected_cols` 列实为「整列＋版心侧一条」时，在页图右边补一条线、版心侧末列标 `kind=banxin`，首列得到格网、整页列与整理本行对齐（三国志 12:47、13:179 一类「整页错一列」页，此前只能靠 `row_offset` 挪整理本行，首列半列仍无格）。判据：线数恰为 expected_cols+1、其余列宽匀、首线离页图右边 0.55–1.0 倍列距且余白条有字墨（去掉占条高 ≥45% 的粗外框竖线后墨占比 ≥3%）、末列宽 0.7–1.35 倍列距；不符逐位不变。⚠️ 版心在页图右侧的页，余白条里是版心字、形态相同，几何分不开——只能按页开（用 `align_ref` coord_note「整页错一列」清单与几何判据取交集，看叠框图确认）。测试 `tests/impl/test_crop_fix.py`（4 条）。
- PATCH（12-19，KX 康熙字典第 4 册 ref_gap，缺省关、关时产物逐字节不变；新开关缺省关按惯例走 PATCH）：`align_ref.fuzzy_replace`——difflib 缺口区内按格候选／异体／形近字组逐字再配（新模块 `steps/align_ref_fuzzy.py`，`code_deps` 登记），参校字在本格候选里的进 `chars`（`src=fuzzy`），其余只记 `ref_hint`；见 `doc/开关登记表.md`。

- PATCH（12-19，后汉书线 T3，不进指纹：新增纯函数模块、不接任何 Step）：新增 `seg/jiazhu_pair.py`——夹注与大字交界「大字格里其实是并排两小字」的几何判据 R1（`pair_in_cell`／`candidates_in_column`，只当候选，左右结构大字会误报，须看叠框图再 `guji seg pin --kind 槽=jiazhu` 钉）；测试 `tests/seg/test_jiazhu_pair.py`（7 条）。后汉书 32 册扫出 24 候选、21 真错，已钉。

- PATCH（删过渡件，不进指纹；清理 B7 收尾，CV0 2026-12-18，GM2 查过执行机脚本、各书仓、book-text、网站、guji-agent 都不再引用旧路径）：删 `scripts/zhengli/` 转发壳（12-04 搬 guji-manager `tools/zhengli/` 时留的，约定两周后删）；`feedback/pending_cells.py` 模块 docstring 与 scripts／tests README、module_map 改指 manager 路径。manager swap 回退 cv 路径的那段由 GM2 在 guji-manager dev 393feac 去掉。
- PATCH（12-18，CV2，汉书 p2 20 字注行「唐正議大夫行…顔師古注」错相；**指纹变更：row_segment 起过期，缺省关时产物逐字节同，code_equiv 已登记**）：`row_segment._header_columns`——`roster_title_dp` 开着、没写 `roster_seal_despeckle` 时，压在印泥区里的题名列不再一刀切踢出 roster 路由（印泥 stain 框盖满整页，汉书 13/11/21/02 的注行每列都算「压印」，只能走格网切成 18/19 格错相）：整理本字数已知、格网切出的格数≠字数的压印列，按去印点 k=3 试切（`_sealed_title_trial`；去印点后的格数／格高／印边残点闸照旧，不过就退回格网）；格数本来＝字数的列不动。无新开关，按列型识别。汉书 p2 五册：21/02/11 注行 18–19→20 格，seg_defect 2→0／2→0／1→0。

## [0.11.31] - 2026-12-20

> 发版说明（KX）：PATCH，从 v0.11.30 cherry-pick #2832（118a89c）一项，不带 dev 上别的提交。**指纹：对 v0.11.30 0 步变**，各书不用重跑；`cell_shrink.frame_detect` 新增 `manual_cols`／`recall`／`geometry` 三个开关缺省关。

- PATCH（12-20，KX 康熙字典第 4 册书名框漏检与校对页框线；**指纹变更：无**——三个新开关缺省关、关时不进 dump、产物逐字节同，code_equiv 已登记（04 的 5 页逐字节同 origin/dev））：`cell_shrink.frame_detect` 新增三个开关——①`manual_cols`：人钉列（`manual_cells`，走 `_roster_crops`）以前完全绕开整列找框（04 约 35 列，框线残留、伤字），开了也过整列找框抹线（框外格不动，只对框内格抹，框首框尾跑兜底）；②`recall`：二遍放宽中缝判据（`recall_mid_cov` 0.8／`recall_mid_cov_loose` 0.7／`recall_loose_other_cov` 0.75）补找细淡、虚线框，只收与首遍框不重叠的，只增不减，新增的框 `Frame.weak=True`、`in_frame["weak"]=True`（误报率比首遍高，标注层不收）；③`geometry`：`in_frame` 带框几何——书名框 `poly`（八角 8 点，页面右上原点）、圈 `circ`＝[圆心x, 圆心y, 半径]，供 manager 写进 cord `cells[].fr`、校对页抹框线。第 4 册整册 A/B（manual_cols＋recall）：框内格 8872→9680（+808，抽看约 8 成是真框、其余是不影响字块的误标）、无减少。文档：`doc/开关登记表.md`。

## [0.11.30] - 2026-12-18

> 发版说明（KX）：PATCH，从 v0.11.29 cherry-pick #2828（3efe9381）一项，不带 dev 上别的提交。**指纹：对 v0.11.29 0 步变**，各书不用重跑；`cell_shrink.frame_detect.ring_read` 缺省关。第 3 册书层升钉到本版后写 `params.cell_shrink.frame_detect: {ring_read: true}` 再重跑有圈的页（叠写圈导成 char v0.8 叠格 .1/.2，配 manager ≥ #2285）。

- PATCH（12-18，KX，康熙字典殿本字头圈里的数字、叠写十一…十九被认成 士／亯／𠙐；**指纹变更：无**——`cell_shrink.frame_detect.ring_read` 缺省关、关时不进 dump，第 3 册 8 页 cell_shrink 与 dev 逐字节同，code_equiv 已登记）：新增 `seg.ring_read`（圈内封闭词表读字，含「十」压个位数的叠写；模板 `seg/ring_templates.npz`、生成脚本 `scripts/build_ring_templates.py`）与开关 `frame_detect.ring_read`，圈格 `in_frame["ring"]` 记 {text, value, score, margin, alts, split（叠写时上下字分界占块高比例）}；配 guji-format#40（叠格 `.1/.2`、annotation 层）。第 3 册 112 圈读出 110，叠写 12 个中 2 个八／九读反（真值在备选）。

## [0.11.29] - 2026-12-17

> 发版说明（CV0）：PATCH，从 dev 2df572ba 切。配底库 b42、manager ≥0.8.23。
> - **指纹：对 v0.11.28 0 步变**，各书不用重跑；要用 row_offset 的册（汉书23 p5/p6/p7）在钉位表填 row_offset 后从 row_segment 重跑该页。
> - 页钉位 `row_offset`（GM1，汉书23）；row_segment 高／矮格否决「不更坏」守卫（CV2，缺省关，批 D 三国志回退）；near_groups v2 收全唐文 8 对异体区分（QTW：疎踈、節莭改 variant，眾衆入 shape_pairs；near_groups 不进指纹，用新区分对要 --force 从 char_decide 重跑）。

- PATCH（12-17，CV2，GUJI-792 批 D 三国志 06/11 轮检回退；**指纹变更：无**——只在 `tall_cell_veto`／`short_cell_veto` 开时变，缺省关逐字节同，已登 code_equiv）：`row_segment` 高格／矮格否决换成无先验格网时，若中选格网最高格不到 2 格距（多半只是末格多吞了下版框黑条，不是吞了整字），要求无先验格网的劈字＋坏格、穿字不多于原格网才换；≥2 格距（汉书13:33:2 末格 2.8）照旧换。三国志 11 页 46:7（原多切 2 格劈字、3 处穿字）、35:1、61:7 及 06 页 104:8、131:6 回到基线；11:46:6 仍换。另：06 p9／p2／p130 是书衣卷题页，`period_frame_check` 把它们硬切成 21 格，属页型（cover）问题，不进开关表。

- PATCH（12-17，GM1，规划线「汉书23 p5/p6/p7 识别列与整理本半叶错行」）：页钉位表 `page_pins.jsonl` 每行新增可选整数 `row_offset`（缺省 0，正负行）：本页第 c 列对整理本「半叶头后第 c−1+row_offset 行」，行区间整体挪、可跨邻半叶。`align_ref` 的现役对位窗口起点、坐标对位 `_pin_map`、`page_fill` 半叶区间、逐列无格位自动配页（`row_segment_coltext.shifted_lines`）都认；daizhige 版 `pins` 档（`build_from_pins`）与离线脚本 `scripts/shiji_dzg_layout.py` 同按「列号＋offset」跨半叶／记录取列（`shifted_pin_rows`）。汉书23 p5/p6/p7 用真包实测应填 +1／+1／+1（p6 页首空列，偏 2 行要填 1；对位映射 7/7、6/6 列相似度正常）。无 `row_offset` 的钉位逐字节同。**指纹变更：无**（align_ref／align_ref_fill 由 GM1 汉书23 40 页、row_segment_pagemap 由 CV0 後漢書 31 九页登 code_equiv，逐字节同）。

## [0.11.28] - 2026-12-17

> 发版说明（CV2）：PATCH，从 v0.11.27 切 dev 头（9d6fff21）。含批 D 的两项缺省关 row_segment 开关：`period_frame_check`（页周期×格数对账，建议 0.2）、`short_cell_veto`（矮格硬否决，建议 0.6），按页开靠页级开关表（逐册表见 ai-team domain/CV/A22/列尾版框带-GUJI-792-1215/批D页级开关表-1217/）。**指纹变更：无**（`check_fp_change --base v0.11.27`：0 步变，两键缺省关、不进 dump，产物逐字节同，已登 code_equiv）。不含：夹注缝落字 `jiazhu_seam_snap`（v0.11.29）。

- PATCH（12-17，CV2，批 B 格高①）：`row_segment.period_frame_check`（相对差，缺省 0＝关，建议 0.2，不进参数 dump、产物逐字节不变）：本页各列「版框高÷n_body_slots」的中位数与页周期差超过它、且各列该值一致（极差 <10%）时，页周期改用中位数（汉书13 p89 稀疏页周期锁 70、实 121.8）。指纹：row_segment 变，待 code_equiv。

- PATCH（12-17，CV2，批 B 格高②下界）：`row_segment.short_cell_veto`（格距倍数，缺省 0＝关，建议 0.6，不进参数 dump、产物逐字节不变）：中选格网里有列内（非首尾）正文大字格矮过它×格距、而无先验格网矮格更少时改取无先验格网（与 `tall_cell_veto` 同一处）。汉书13 p2 c4 验过（3.05 倍高格＋0.55 矮格 → 正常）。指纹：row_segment 变，待 code_equiv。

## [0.11.27] - 2026-12-17

> 发版说明（CV2）：PATCH，从 v0.11.26 切 dev 头（60b79c82）。批 D 的真改产物项全部缺省关：`row_segment.tall_cell_veto`、`cut_gate.ring_flag_min`／`cells_ring`（夹注线），按页开靠页级开关表。CV4 的 `decide_gate`（不变量检测缺省关、依赖锚）、`char_decide` 等价登记（以 v0.11.25 为基线）、KX 的 `align_ref.page_fill: 3`（缺省关）、`seed_admit.symbol_shape_gap`（缺省关）、CV4 影子闸缺依赖不再静默弃权（7926f892）同随本版。**指纹变更：decide_gate 对 v0.11.24–26 过期，对 v0.11.23 不过期；其余步对 v0.11.26 指纹不变**（以 `check_fp_change --base v0.11.26` 为准）。不含：short_cell_veto、period_frame_check、夹注缝落字（后续 PATCH）。
>
> **环境要求（CV4）**：7926f892 之后影子闸缺依赖（pandas）会直接报错拒跑、不再静默弃权；各云端会话和执行机的 venv 都要装 `.[shadow]`（pandas、scikit-learn==1.9.1）。
>
> 核对（CV2）：row_segment 在汉书35 10 页对 v0.11.26 逐字节相同；row_segment、column_gate 的规范指纹回到 v0.11.23 的值（v0.11.26 因 layout_off 页型、juanshou 软参数未登 code_equiv 而与之不同，本版补登），decide_gate 回到 v0.11.23 的 c2089c9a。

- PATCH（12-17，CV4，MJ 查出脉经第 2 册 12:6:11 并→井 错放的真因；**指纹变更：无**——`shadow/gate`、`preflight` 不在任何步骤的 code_deps，依赖齐全的机器产物逐字节不变）：影子闸缺依赖不再静默弃权。此前 `ShadowGate.judge`／`promote_judge` 把任何异常都当「单格信号异常→弃权」，本机没装 `.[shadow]`（缺 pandas）时 `scores` 抛 ModuleNotFoundError，整册每格都 `abstain:error`，`shadow_veto` 形同没开、产物里看不出来（脉经 2 的 seg1217、hum48 两轮都没跑影子，12:6:11 井 context 放行、20:6:18b／23:1:14a 通道变了）。现在 `ImportError` 直接抛（该页 char_decide 失败、报出来），其余异常照旧弃权；`preflight` 的 shadow_veto 依赖检查补上 pandas（原只查 joblib／sklearn，起跑前就拒）。测试 `tests/decide/test_shadow_gate.py::test_missing_dependency_raises_not_abstains`。

- PATCH（12-17，CV4，CV0 提：362e99ab3 补 cellkey 依赖让 decide_gate 指纹 c2089c9a→002de39c、没登记；**指纹变更：无**）：`decide_gate` 在汉书册 35 的 27 页上对 v0.11.23 逐字节同（`scripts/code_equiv.py check --gate decide_gate`），登记 `gates.decide_gate`／`utils.cellkey` 两条 ENTRIES，并在 `SPLITS` 以 decide_gate 自己为锚登「新加 code_dep utils.cellkey＋clustering.seeding」，decide_gate 指纹回到 v0.11.23 的 c2089c9a。之后这几块任一真改了照常过期。
- PATCH（12-17，CV4，QTW 全唐文 063 job 预检报「char_decide: 与 seed_admit: 同时写了」；**指纹变更：无**，只改覆盖叠加的读法）：`merge_override_env`（`--override` 叠在已有 `GUJI_BOOK_OVERRIDE` 上）两边用的收尾步键名不同（一边 `seed_admit`、一边 `char_decide`）时先各自并成 `char_decide` 再叠（同名不动），原先一边旧键、一边新键会叠出同一层两个键。同一边自己两个键都写仍报错。测试 `tests/core/test_override_admit_key_fold.py`。
- PATCH（12-17，KX 康熙字典第 3 册，用户令「圆圈统一处理」；**指纹变更：无**——`seed_admit.symbol_shape_gap` 缺省关、关时不进参数 dump、产物逐字节不变，开着的册 char_decide 起过期）：`symbol_shape_gap`（书级，缺省 False）：`symbol_shape` 再放宽到「参校位无字（无对位条目或空格位）」——不再要求格往符号上靠（放行字／库首位在 `symbol_shape_from`、或 5-b symbol 提示），由判形（环带、方圆、空心）独立作证，放行为 ○。起因：第 3 册 14 格清楚的圈，参校（四库抄本）此位缺、库首位是 巴／說／爲／白／向 等零散字，`symbol_shape_from` 逐字追加追不完（12-10 试过，14 格全对）。整理本此位有别的字、圈里有字（圈增／圈二）、图不是圈、人裁、occluded／excluded 照旧不放。书层写 `params.char_decide.symbol_shape_gap: true`。测试 `tests/decide/test_seed_admit_symbol_shape.py`。
- PATCH（12-17，CV4，复盘 P0-2；**指纹变更：无**，只加评测工具）：`eval/decide_bench/pack_flip.py`（`python -m open_guji_cv.eval.decide_bench.pack_flip --old … --new …`）：同一批书旧、新收尾产物逐格比，只报翻转（新放行／放行字变／丢放行／人裁变化），按「种类×新通道」分层抽样，`--max-changed`／`--max-new-admit` 超限返回 1。文档 `doc/4-定字/人口层回放.md`，测试 `tests/decide/test_pack_flip.py`。
- PATCH（12-17，CV4，复盘 P0-3「不变量扫描进 decide_gate」；**指纹变更：仅 decide_gate 自己（只检测、无 Step 读它），别的步不变**）：`decide_gate` 新增 4 项单格不变量检测（**参数 `check_invariants`，缺省关、关时不进参数 dump、产物逐字节不变**，CV0 12-17 提醒 decide_gate 指纹变会让批 D 混版，故改成缺省关，开了写进整套配置）：`review_without_reason`（flag，送审无原因码）、`provenance_inconsistent`（fail，通道与来源标记矛盾／种子被当人裁）、`simplified_strong_admit`（flag，放行字是强简体字）、`slot_key_unparseable`（flag，格号不能按 cellkey 解析）。`clustering.seeding` 补进 decide_gate 的 code_deps（manager-suite `test_step_imports_are_fingerprinted_or_explained`，cv dev fa5b5552 引入的红），decide_gate 产物本来就因新检测项过期，不登 code_equiv。不读别的产物、不改任何格、不加参数（`DecideGateParams` 不变，各册 params_hash 不变）。测试 `tests/decide/test_decide_gate.py`。
- PATCH（12-17，KX 线，康熙字典第 3 册 ref_gap；**指纹变更：无**（缺省关，`page_fill` 非 3 时行为与产物逐字节不变；`align_ref` 代码哈希变，同 `page_fill` 加入时））：`align_ref.page_fill: 3`＝补缺本文字流——册配置 `references[]` 里 `use: fill` 的补缺本（形态 text，不分行）对本页没有参校字的格按页读法补字（`align_ref_fill.fill_witness`：8-gram 锚定＋difflib 归一层；邻格门槛同 `page_fill: 2`；读法与机器字不等的还要左右紧邻两格相同；读到私用码／缺字占位不补）。等字进 `chars`（`src=page_fill:<label>`），不等的只记 `ref_hint`／`cell_ref_kind`，不进放行。KX 第 3 册本机整册重放（同代码、同库，基线 vs 开 `page_fill: 3` 配光盘版补缺本）：待审 196→170，新放 26 格全是 match_ref，看图全对，无一格变差、无改字。设计见 `doc/design/多参校本补缺字.md` 第二节。
- PATCH（12-17，CV4，合并草稿 #2714，GM4 北行日錄：库重跑放行改字 28 格错 3，髮→鬚、圍→圉、席→蓆）：`seed_admit.ref_unsure_min_cov`（书级，缺省 0＝关、关时不进参数 dump、产物逐字节不变）：`match_ref`／`ref_lib` 放行的格，库判非 same 且首位 cov 低于该值 → 不放，doubt `ref_unsure_cov`，落人审（也进 follow_ref 等补放通道的硬疑问名单）。北行推荐 0.98（全拦 3 错、误拦 4 格改送审），由 GM4 定开。**指纹变更：seed_admit（char_decide）代码哈希变，范围同 v0.11.19–22，待 code_equiv 登记**（缺省关）。测试 `tests/decide/test_seed_admit_mj_guards_1202.py`。

- PATCH（12-17，CV2，批 B 格高③）：`row_segment.tall_cell_veto`（格距倍数，缺省 0＝关，建议 1.5，不进参数 dump、产物逐字节不变）：表格先验选出的格网里有正文大字格高过它×格距、而无先验格网没有时改取无先验格网（汉书 13:33:2 表写 12 字、图上 14 字，末格吞三字高 345）。汉书13 抽 12 页只翻 33:2。指纹：row_segment 变，待 code_equiv。

## [0.11.26] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.25 切＋cherry-pick cf5cc009（CV4，`core/decision_rows` 读口：MJ 迁册名的 ~mv 行读出以专列为准，脉经 64 行／48 条人裁原先被册前缀筛掉没生效）、cf2a8f25（CV2，页型 `juanshou` 卷首题名页，`period_prior_tol_kinds` 开着时不回拉）及其前置 c1b4453b（页型 `layout_off`，值与老写法逐位相同）。**指纹：刻本链 0 步变**（column_geometry 已登 code_equiv；juanshou 是软参数、按页进指纹）；**指纹变更：column_gate（只现代链用）起过期**，未登 code_equiv。decision_rows 修复让读到的人裁变多：脉经相关册重跑 char_decide 才生效。**底库仍 b42**。

- PATCH（12-17，CV2，GM1-B 问：三国志 06/13/14 去页后剩 85 页「版式表与实际不符、关表更好」要个页型名；**指纹变更：无**（`core/page_kinds.py` 不在任何 Step 的 code_deps，翻出的 `row_segment.layout_off_pages` 值与老写法逐位相同））：`page_kinds` 新页型 `layout_off: [页号…]`（无表页，页号写法同 body／table，如 `"8-20"`），翻成 `row_segment.layout_off_pages`（展开成升序整数）；这些页纯几何切，配合组层 `row_segment.no_table_raise_guard` 一起生效。老写法 `layout_off_pages` 照旧能用、不报错。测试 `tests/core/test_banxin_cols.py`。
- PATCH（12-17，CV2，CV0 定汉书 02:2 卷首题名页；**指纹变更：无**——新页型 `juanshou` 缺省空，`column_geometry` 已登 code_equiv 对 dev 127816b0 后汉书18 12 页逐字节相同）：页型 `page_kinds.juanshou`（卷首题名页：大字题名＋撰人官衔＋正文，切法同正文）→ `column_geometry`／`column_gate.juanshou_pages`（**软参数**：不进 params_hash，`engine.period_kind_token` 在 `period_prior_tol_kinds` 开着时给点名页 `juanshou` 按页进指纹）；`period_tol_applies` 认 juanshou：写 `[body]` 时卷首页不回拉书级先验。测试 `tests/core/test_period_tol_kinds.py`。
- PATCH（12-17，CV4，脉经 2:72:11:19 人裁穀 没生效的根因；**指纹变更：无**——只改事件读口，各步产物代码哈希不变，但读到的人裁变多，脉经第 2 册 char_decide 需局部重算）：`core/decision_rows.row_to_event_dict`：`extra.migrated_from` 的行（MJ 12-16 按 u 迁册名的 `~mv` 行，脉经 64 行，其中人裁 confirm 48）只改了表的 book／cell_key 专列，信封 `_ev.target` 仍是旧册名旧格号（`02:72:11:19`），读口照信封还原，`human_chars` 的册前缀筛（`key.startswith('2:')`）把它们全部筛掉，人裁等于没读。现在迁过的行 target.book／key（及纯数字格号的 page／col／slot）以专列为准；没迁的行信封原样。测试 `tests/feedback/test_text_decision.py::test_migrated_row_uses_columns_not_envelope`。

## [0.11.25] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.24 切＋cherry-pick：d91315f9／040a68bd／5b778c06（T2 `stroke_guard_inner_ink`、T4 `short_cell_retry` 改回缺省关，真改产物的项按页由页级开关表开）、c9d0d3b6（#2823 页级开关表 `page_switches`）、`scripts/affected_pages.py` 系列（0d2f8a28／2a8f5952／3d305622／8b1f84ae）、6209b5e9（rerun_prep）、127816b0／2f4dfadc（`period_prior_tol_kinds`，缺省关）、94896aeb／b7634faf（`seed_admit.ref_simplified_veto_chars`，书级追加简体字，缺省空；MJ 脉经 万）。dev 上其余未发改动（page_fill 3、symbol_shape_gap、decide_gate 不变量、tall_cell_veto、layout_off 等）不带。
> **指纹变更**：①**column_band、row_segment 起过期**——T2/T4 改回缺省关，产物回到 v0.11.23（v0.11.23 及以前跑的册对得上已登记的 code_equiv，不过期；只有按 v0.11.24 跑过的册过期）；②**char_decide 起过期**（seed_admit_lanes 动了，缺省空逐字节同，但晉書 02 代证册钉底库 b38、在现 cv 上跑不了，没登 code_equiv；范围同 v0.11.19–24）；③**column_gate（只现代链用）**代码变、未登记，现代链册过期。**底库仍 b42**。批 D 整批重放仍等 CV2 格高三项那一版，本版不用于整批重放。

- PATCH（12-17，CV2，CV0 12-17 定「真改产物的项缺省关、按页由页级开关表打开」，GUJI-792 评论 14847）：**撤回 v0.11.24 里的两项缺省开**：`column_band.stroke_guard_inner_ink` 缺省改回 0（关，开时 0.10；原 a5acdc34 的缺省改动整条撤销）、`row_segment.short_cell_retry` 缺省改回 `False`（开时进参数 dump；`row_segment` 版本号回 1.59）。关着与 v0.11.23 逐字节同，**指纹变更：无**（column_band、row_segment 对 v0.11.23 指纹相同；汉书35 10 页 row_segment 对 v0.11.23 逐字节同，code_equiv 已登）——**用 v0.11.24 跑过 column_band／row_segment 的页，升到本版后按「指纹变」重跑**（v0.11.24 刚发、批 D 没开跑，预计无册受影响）。新增脚本 `scripts/affected_pages.py`（批 D 受影响页检测器：seam_band_erase、patch_line_erase、无表页、职名页）。
- PATCH（12-17，CV0，GUJI-792 按页定点重放；**指纹变更：无**，check_fp_change 0 步变）：新增**页级开关表**（`core/page_switch.py`）。书配置写 `page_switches: <corpus 下 jsonl>`（一行 `{"book","step","pages","set","why"}`，检测器生成），表里列的页这一步跑时参数叠上 `set`，按页 token 进这一页的指纹，没列的页指纹逐位不变、照旧新鲜；条目记 `page_switch`（不进指纹），`stale_reason` 报「页级开关变了」（manager pack_purity 不当混版本），格级复用见 token 变了不复用。各步 `run_page` 在注册处包一层（同 `_cpl_page_view`），不改步代码。配了文件读不到报错；字段不认识跑这页时报错。测试 `tests/core/test_page_switch.py`。
- PATCH（12-17，CV2，CV0 定 period_prior 118 扉页方案；**指纹变更：无**——`period_prior_tol_kinds` 缺省 None、关时不进参数 dump，`column_geometry` 已登 code_equiv 对 3d305622 后汉书18 12 页逐字节相同）：`column_geometry`／`column_gate` 加 `period_prior_tol_kinds`（缺省 null＝照旧所有页过 `period_prior_tol`）：写 `[body]` 只对页型 body 的页回落书级先验，封面／表格／职名页（点名 `row_segment.roster_pages` 的页记 roster，页型取 `border_detect_gate` 产物）照估页级周期，不加例外页表。写 118 的书同写 `[body]`；⚠ 改 `roster_pages` 后本步不自动过期。`period_prior` 在 column_geometry book_deps 里，书层写它整册该步过期，应与该书下次整册重跑一起做。`core/page_kinds.period_tol_applies`；测试 `tests/core/test_period_tol_kinds.py`、`test_column_gate_period_prior.py::test_tol_kinds_body_only`。
- PATCH（12-17，CV4，MJ 报脉经 2:28:8:4a 参校简体「万」被 match_margin 照录、原图萬；**指纹变更：seed_admit（char_decide）代码哈希变（seed_admit_lanes 动了），范围同 v0.11.19–23；缺省行为逐字节不变，可登 code_equiv 免过期**）：`seed_admit.ref_simplified_veto_chars`（书级追加字，缺省空）：在强简体清单之外给本书追加简体字，如脉经 `("万",)`。万 在殿本等书刻本常见，不进全局清单。

## [0.11.24] - 2026-12-17

> 发版说明（CV2，批 B）：PATCH，从 dev 切（v0.11.23 之后）。**指纹变更：column_band 起（T2 护笔缺省 0.10）、row_segment 起（T4 短格重试缺省开）过期**，另有 CV3／CV4 已声明的 glyph_candidate／char_decide 系；出过 v0.1 的册只标过期、不自动重跑，整批重放随批 D。其余新开关（`cell_shrink.patch_line_erase`、`cut_gate.seam_band_erase`、`row_segment.no_table_raise_guard`、`row_segment.roster_title_dp`）缺省关、逐字节不变（code_equiv 已登，后汉书18 12 页、汉书35 10 页对 v0.11.23 逐字节同），按 wenyuange@21 在组层开（升 @21 随批 D，须先满足 CV4 的 uid advance＋pack_cmp lost=0）。`page_kinds.banxin_cols` 是新页型写法（後漢書 18 册第 8 列版心）。**未含**：格高三项（页周期×格数校验、格高硬否决、表格网格不吞多字）、夹注缝落字、列型 `col_kind` 设计，随后续 PATCH。

- PATCH（12-17，CV2／三国志线，GUJI-792 批 B T4，密排 24 行页矮格劈字）：`row_segment.short_cell_retry`（**缺省开**，row_segment 1.60）：框高装不下 n 格的无表正文列终切后仍有矮格，改按 n−1（−2）格重切；几乎全 blank 的列不重试。9 册 120 候选页开／关对照 74 列变、矮格 99→5、变坏 0（cut-bench 翻转 0）。关回：`row_segment.short_cell_retry: false`。**指纹变更：row_segment 起过期**（出过 v0.1 的册只标过期不重跑）。
- PATCH（12-17，CV2／三国志线，GUJI-792 批 B T2 丢笔护笔）：`column_band.stroke_guard_inner_ink` **缺省 0.10**（原缺省 0＝关；窄条内侧紧挨字身且非贯通线的不当界行抹；宽 ≤11px 的窄条不进护笔）。6 套书 579 列只变 2 列、看图均为真笔画恢复；全上古文清界行抹笔 95 列里救回 9/19。关回：`column_band.stroke_guard_inner_ink: 0`。**指纹变更：column_band 起过期**（出过 v0.1 的册只标过期不重跑）。
- PATCH（12-17，CV2，CV0／WYG 批 A 盘点缺口：後漢書 18 册等的 `col_kind_pages` 第 8 列版心要改成页型／列型写法；**指纹变更：无**（`core/page_kinds.py` 不在任何 Step 的 code_deps，翻出的参数值与老写法逐位相同））：册 yaml `page_kinds` 新增 `banxin_cols: {页: [列号…]}`（列号图上右起 1 起，同 `table_cols`／`roster_cols`），翻成 `border_detect.col_kind_pages` 的 `{页: {列号: banxin}}`；与老写法并存时值一样不算冲突、不一样报错；同列不许既 banxin_cols 又 table_cols／roster_cols。老写法 `col_kind_pages` 照旧能用，不报错。测试 `tests/core/test_banxin_cols.py`。

- PATCH（12-17，CV0，WYG 请：前四史 period_prior 统一 118；**指纹变更：无**，只改配置分层规矩）：`period_prior` 许写书层 `config/book_defaults.yaml`（新 `BOOK_LEVEL_MEASURED`），册层仍可覆盖；组层仍禁（`FORBIDDEN_IN_GROUP` 显式并入 `MEASURED_KEYS`：像素单位随图源分辨率变，写了 `column_gate.period_prior_tol` 对全部页生效）。`book_split` 不自动上提实测先验。各书写书层前要按书 A/B（含原来没配 period_prior 的册）。测试 `test_period_prior_allowed_in_defaults_not_group`。

- PATCH（12-17，CV0，GM2 报；**指纹变更：char_decide 起过期**，同 v0.11.19–22）：`ref_simplified_veto` 把格上下文的整理本字 `evidence.ref.char` 也算整理本字——现役对位为空、只有它的格原先不过闸（史記 30 u7051 装 漏网）。新增测试 `test_ref_char_from_cell_context_counts`。

- PATCH（12-17，CV4，GM2 报 v0.11.22 回归：史記 08 u21030、20 u22263 删 在 0.11.20 退审、0.11.22 直接放行；**指纹变更：seed_admit（char_decide）代码哈希变，范围同 v0.11.19–22**）：`_ref_simplified_pass` 的码位折叠条件 `canon(库首位)==canon(字)` 在库首位就是字本身时恒真、整道闸被跳过；改为库首位是另一个字（`top != ch`）才按码位折叠。补回归测试（书配了不含该字的 codepoints 时 删／装／单／劲 照拦）。

- PATCH（12-17，CV2，T3 带框线，用户 12-16 定在 char_patch 层切框线；**指纹变更：无**（缺省关，关时不进参数 dump；cell_shrink／extractor／seal_detect／cut_gate／cell_foreign／row_segment 已登 code_equiv，后汉书18 12 页、汉书35 10 页对 v0.11.23 逐字节同；新 code_dep seg.patch_line 以 frame_detect 为锚登 SPLITS））：`cell_shrink.patch_line_erase`（缺省关，`{}` 开；新模块 `seg/patch_line.py`）：字块里与字身不连通、贴上／下边的扁平细条抹白，只改 `char_patch`，连着笔画的、整块一条横的（「一」）不动。量法：三国志14、后汉书18／25 ~1750 个列端格上 seg_screen 的 Fend 几乎全是字自己的横笔，真带线进字块只 0.3–0.4%，多为边上几像素碎屑；加「不比笔画粗」判据（彊、醫里脱开的细横不误擦）后，每 9 页抽 1 页全部字块：三国志14 4386 格改 1、后汉书18 3463 格改 3、后汉书25 3878 格改 1、汉书35 4399 格改 40（最多擦掉 8.6% 墨像素；看图全是上下边的版框残线／邻字笔尖碎屑，字身不动）。测试 `tests/seg/test_patch_line.py`。 开着时真擦了像素的格加 char_index 格旗 `patch_line_erased`（只记不拦，char_decide／seed_admit 不读；关着不出现；CV4 12-17 要求）。

- PATCH（12-17，CV1，CV2 转来全上古文 002:88、012:2 列尾网点藏印）：`seal_detect.halftone`（缺省 false＝关，不进参数 dump，产物逐字节不变）：只数版框内中等墨点的 100px 密度块（峰值≥18、宽高 0.12–0.45 版框宽、墨多半在大连通块里的正文块排除），记一方 `crisp`（source=density、无 template，下游按框重叠量，不触发整页大印标记）。全上古文 002（168 页）＋012（179 页）实扫只出 5 方且全是真印（002:2/28/88、012:2/178），0 误报。要用的书在书层写 `seal_detect: {halftone: true}`。

- PATCH（12-17，CV2，GUJI-787）：`cut_gate.ring_flag_min`（缺省 0＝关，不进参数 dump，产物逐字节不变）：页图逐格量框外一圈墨占比 ≥ 值 → 格旗/列旗 `cell_ring_high`，`cells_foreign` 记 `ring`（只记命中格）；开着时每列另记 `cells_ring`（[[格号,子列,环墨],…]，每个量过的字格一条，新增可选产物键，已知会 CV3/CV4/A30/CV0）。指纹：cut_gate 变，待 code_equiv。

- PATCH（12-17，CV4，补登 12-16 cellkey 子列口径改动漏登的依赖；**指纹变更：decide_gate 起过期，与 12-16 那条同一批，未发版前并入**）：`decide_gate` 的 code_deps 补 `open_guji_cv.utils.cellkey`（该闸 12-16 起 import 它，manager `test_step_imports_are_fingerprinted_or_explained` 因此红）。

- PATCH（12-17，CV2，汉书 35 p64／p184 第 3 列职名行「漢蘭臺令史班固撰」题名 DP 不起作用；**随 `row_segment.roster_title_dp`，缺省关逐字节不变；指纹：impl/wenben/roster_segment 不在 row_segment 指纹依赖里，指纹不变——已开 roster_title_dp 的册要显式重放 row_segment 才见效**）：字间距不匀的职名行有三处坏法，都修了。①等分版与按块凑版二选一时（块数比字数多 1），等分版有格高离群（臺劈两格、固撰并一格）而按块凑版没有，就用按块凑版（原来要求切线落字腰条数差 2 以上才换）。②DP 的匀高先验不认这种行：新切法比现切法格高离群（各按自己的中位，0.4–1.6 倍）更多就不换（原来会把对的改回错的）。③整理本说是 6–9 字整列普通字、列里却被认成 jiazhu_a/b 小块（蘭被劈成四块）时，按墨的几何带重建成 char 块再走原流程；块数正好 n 就当切对。汉书 35 p64／p184 第 3 列都成 8 字 8 格、最高约 1.3 倍中位（原 219／232 高、臺劈两格）。后汉书 8 册 1600 列对照（roster_title_dp 开，同代码前后）：15 列有变、格高离群 10→2、没有变坏、其余逐格相同。

- PATCH（12-17，CV2，WYG 报后汉书 18/22/23/24/30/31 整页拼接缝横穿各列、缝处格被字框质量模型拦成 seg_defect；**指纹变更：无**（`cut_gate.seam_band_erase` 缺省关，关时三键不进参数 dump、产物逐字节同））：`cut_gate.seam_band_erase`（缺省关）＋`seam_band_frac`（0.7）／`seam_band_pad`（1）：量字框前把整页通栏横向黑带（行上 4%～96% 页宽墨占比 ≥0.7，并进与它相隔 ≤8 行、占比 ≥0.3 的残缺行；只看所有字框上下范围之内，版框上下横线不动）从灰度图抹白，字框质量模型与外来墨自检共用。后汉书 18 册 35 页 hold 12→1，其余 36/59/177/178 页 hold 9→6、5→0、6→0、3→0，另在没列入清单的 146 页 2→0；34 页对照抽样只这 5 页有变、无新增拦截。测试 `tests/gates/test_seam_band.py`。
- PATCH（12-16，CV3；**指纹变更：无**，glyph_ledger 不在任何 Step 的 code_deps）：`clustering/glyph_ledger` 刻例回读按格号取字块，子列改用 `utils/cellkey.split_slot`（嵌套小注 ba／bb 不再拆成 `5b`＋`a`）。`clustering/rare_panel.py` 同类写法（审阅面板取格）暂不动——它是 `rare_candidates` 的 code_dep，改了全书 rare_candidates 过期，待下次本就要改它时一起改。
- PATCH（12-16，CV4，CV2 查出 cv 53bfc84 两字母子列口径后第四步还有三处按单字母切；**指纹变更：seed_admit（char_decide）、cell_state、group_decision、decide_gate 起过期**，行为只在嵌套键 `5ba`／`5bb` 上变，各册随统一重跑、出过 v0.1 的册只标过期不重跑；已知嵌套键只有脉经 2:17:1 的 6 格（均未放行），其余键解析逐位同）：`utils/cellkey.split_slot` 新增；`decide_gate.ref_shift` 的参校本对位表键（`5ba` 原被拆成 `5b`＋`a` 而漏检）、`seed_admit_pick._iron_decide.raw_of` 取对照刻例字块图（`7ba` 原被剥成 `7`＋`a`，取到外层右行的图）、`seed_admit_groups` 文意读序列表 sub（`ba` 原记 `a`）三处改用；测试 `tests/decide/test_nested_sub_keys_1216.py`（修前 3 条红）。
- PATCH（12-16，CV3，脉经 2:17 嵌套小注 p0017c01s5ba/bb/6ba/6bb/7ba/7bb 取不到字块图；**指纹变更：无**（只有原本报「非法单位键」的嵌套键行为变了，其余键解析逐位同））：`core.spec.parse_alt_key` 主切法键只剥最后一个字母当子列，双层夹注 `…s5ba` 的基键成了 `…s5b`，`parse_key` 不认、`guji cache warm` 整页报 ValueError；改成剥 0–2 个 a／b（与 `utils/cellkey.SUB_RE` 同口径）。
- PATCH（12-16，CV3；**指纹变更：无**，模型 LM_REV 不变、`ctx_siku` 不挂消费者）：4b 填空 SikuRoBERTa（官方仓只有旧 `pytorch_model.bin`，torch ≥2.16 `weights_only` 读不了、`context_rank` 全记 `ran=False`——脉经、汉书线踩到）转 safetensors 存 `models/ctx_siku_v1/`（36 MB 分片、R2 已传、`guji model fetch` 取回，权重逐位同、掩码位 logits 差 0.0）；`ctx_fill.CtxLM` 有本地分片就拼到 `models/.cache/ctx_siku_v1/` 读，没有再联网取官方仓。
- MINOR 倾向（12-16，CV3，Sheldon 定「所有书都要跑 3c」；**指纹变更：glyph_candidate 缺省开，3c 起及收尾 glyph_analyzer 等读它的步过期，出过 v0.1 的册只标过期不重跑**）：`glyph_candidate.enabled` 缺省 `false`→`true`；放行路径不变（`seed_admit.read_3c` 仍缺省关）；缺 r5 权重／向量包时预检拒跑。配法与按书选 `font_rerank` 见 `doc/3-识字/候选字开关与缺省.md` 开头。
- PATCH（12-16，CV2，GUJI-792，三国志14 去表页 p72/136/34 等「负槽位头格」：闸给抬头 1 格、21 字列被多切一格并劈字）：row_segment 新参 `no_table_raise_guard`（缺省关、不进 dump，关时指纹逐位不变）——无表列按抬头版与不抬头版各切一遍，抬头版矮碎格／劈字更多、不抬头版挤字不更多且首格上方无成片墨时取不抬头版，打旗 `no_table_raise_off`。三国志14 全册 218 页无表重放对表开产物：表页 1389 列与表开一致 845→921、变坏 0；去表页 332 列对 ★main 237→251。开了才指纹变（row_segment 起过期），要书层 `params.row_segment.no_table_raise_guard: true`。
- PATCH（12-16，CV3，WYG 三国志 02:20:8 整列对位落到参校本错误段落、match_ref／match_solo 照放；**指纹变更：seed_admit**，新参数缺省空、不进 dump，各册产物判过期、不重跑）：新书级参数 `seed_admit.hold_cols`（缺省空＝关）——列表项 `"册:页:列"`（如 `"02:20:8"`），整列所有机器放行格在所有遍之后退回待审（doubt `evict_review`、`evidence.evict_review.event="param:hold_cols"`、待审原因归 seg_defect，不新增原因码；人裁过的格不拦，人再裁定字照常采信）。
- PATCH（12-16，CV2，GUJI-792，全上古文 007:7:5 列尾「一」仍判渣；**指纹变更：无**（extractor 常量，只影响开 `tail_one_abs` 的书；已登 code_equiv，后汉书18 12 页 cell_shrink 对 v0.11.23 逐字节同）)：孤「一」绝对量逃生口加一档偏薄的——高 12–13px（原下限 14）且实心（填充 ≥0.5，原 0.25）放行；007:7:5 一横高 13px 差 1px 被判渣。007 全册重放只翻这一格，断续灰痕（填充低）仍判渣。

## [0.11.23] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.22 切＋cherry-pick a120e707（CV4，修 v0.11.22 回归：简体字闸码位折叠只在库首位≠放行字时才算同码；v0.11.22 下史記 08 u21030、20 u22263 删 直接放行，GM2 报）。**用 v0.11.22 跑过的册要用本版重跑 char_decide。** **指纹变更：char_decide 起过期**（同 v0.11.19–22 范围）；出过 v0.1 的册不整册重跑。**底库仍 b42**。另带 1f3cd394（CV0）：闸也认格上下文整理本字 `evidence.ref.char`（史記 30 u7051 装 现役对位为空，原先漏网）。

- PATCH（12-17，CV4，GM2 报 v0.11.22 回归：史記 08 u21030、20 u22263 删 在 0.11.20 退审、0.11.22 直接放行；**指纹变更：seed_admit（char_decide）代码哈希变，范围同 v0.11.19–22**）：`_ref_simplified_pass` 的码位折叠条件 `canon(库首位)==canon(字)` 在库首位就是字本身时恒真、整道闸被跳过；改为库首位是另一个字（`top != ch`）才按码位折叠。补回归测试（书配了不含该字的 codepoints 时 删／装／单／劲 照拦）。

- PATCH（12-17，CV0，GM2 报；**指纹变更：char_decide 起过期**，同 v0.11.19–22）：`ref_simplified_veto` 把格上下文的整理本字 `evidence.ref.char` 也算整理本字——现役对位为空、只有它的格原先不过闸（史記 30 u7051 装 漏网）。新增测试 `test_ref_char_from_cell_context_counts`。

## [0.11.22] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.21 切＋cherry-pick 3fa27261（CV4，简体字闸先按书层 `codepoints` 折叠，殿本 删→刪 不再误退审）。**指纹变更：char_decide 起过期**（与 v0.11.19／20 同范围，cell_state、group_decision、decide_gate 随之）；出过 v0.1 的册不整册重跑。**底库仍 b42**。配套 manager 放行闸改动（dev a96b2793）随下个 manager 版本。

- PATCH（12-17，CV4，CV3／ZM 殿本 删→刪：书层 codepoints 删→刪，简体字闸不应退审；**指纹变更：seed_admit（char_decide）代码哈希变，同 v0.11.19／20 一批过期范围；只影响配了 codepoints 的书且放行字在强简体清单里**）：`_ref_simplified_pass` 加 `canon`（`book.canonical_char`，仅书配了 codepoints 时传）——放行字被码位表统一到别的码位，或库首位与放行字经码位表同码，闸不动（收尾落码位照常改成书定的码位）。

## [0.11.21] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.20 切＋cherry-pick b6e4cee0（#2819 `align_ref.page_fill: 2` 整半叶文字流对位）、3bd65539（#2820 page_fill: 2 参校串去半角 ASCII），GUJI-794，均缺省关。**指纹变更：无**（align_ref、align_ref_fill 已登 code_equiv）。**底库仍 b42**。配 manager ≥0.8.23。

- PATCH（12-17，CV0，GUJI-794 全唐文对位类待审：坐标整列退回的列多半是整理本分行与书影不一致，`page_fill` 按列挑行配不上）：`align_ref.page_fill: 2` 整半叶文字流对位（CV2 原型）——本页全部格按阅读顺序对半叶逐列本做半全局对齐，邻格严格相同 ≥`flow_min_same`（3）才收、整半叶相同格不到参校字数一半整页不认；输出同 `page_fill: 1`（等字进 chars `src=page_flow`，不等只记 ref_hint＋`cell_ref_kind=diff`，〓/□ 记 blank、脱字记 missing），不单独构成放行。**缺省关，指纹不变（L0）**：align_ref／align_ref_fill code_equiv 登记（全唐文 068 58 页逐字节同）。开法：书层 `params.align_ref.page_fill: 2`。
- PATCH（12-17，CV4，脉经 2:29:2:13a／4:36:11:4b 简体「实」被写进文本，GM2 全库扫出 186 格现代简体，史汉后三国参校本是殆知阁简体语料；**指纹变更：seed_admit（char_decide）代码哈希与参数集变，char_decide 起 cell_state、group_decision、decide_gate 过期，各册只标过期、出过 v0.1 的册不整册重跑，发版后各书线只对这些格局部重算再落**；**缺省开**，各版式效果一致，端到端用例刻本／写本各一册）：`seed_admit.ref_simplified_veto`（缺省开，写 false 才进 dump）——所有通道共用的最后一道闸，已放行、非人裁、放行字＝整理本字且在强简体字清单（新 `config/dicts/simplified_strong.txt`，126 字，与 A23 的 `simplified_refs.txt` 分开）：库判 same 且首位＝它（刻形本就是简俗写，脉经粮、热）不动；库首位是对应繁体且没判 diff 换繁体、保持放行（`evidence.ref_simplified.via=lib_swap`）；其余退回待审，疑问码 `ref_simplified`，新待审原因 R05 `ref_simplified`（priority 54，manager 同步：枚举／yaml／RULES／`release_gate` 硬拦）。52 册回放（178 万放行格）：GM2 D 类放行格 111/113 命中，全库共动 223 格（换繁体 42、退待审 181）；况 强 决 冲 种 等刻本通行俗写不在清单（首版泛清单会误拦 800+ 格，已弃）。
- PATCH（12-17，CV0，GUJI-794 CV2 A/B 发现 089:39:9:22 的 ref_hint 是半角 z）：`align_ref.page_fill: 2` 参校串去掉半角 ASCII 字符。**缺省关，指纹不变（L0）**：align_ref_fill code_equiv 登记（全唐文 068 58 页逐字节同）。

## [0.11.20] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.19 切＋cherry-pick 46cd2fd4（CV4，简体字闸 `ref_simplified_veto` 去掉「库 same 且首位＝它→不动」豁免；GM2 报汉书 17:118:6:8a 奂、35:45:5:1 惨 在 v0.11.19 下漏拦，字形库被 auto_backfill 污染）。**指纹变更：char_decide 起过期**（与 v0.11.19 同范围，cell_state、group_decision、decide_gate 随之）；出过 v0.1 的册不整册重跑。**底库仍 b42**。配 manager ≥0.8.23。

- PATCH（12-17，CV4，GM2 报汉书 17:118:6:8a 奂、35:45:5:1 惨 v0.11.19 局部重算后没被拦；**指纹变更：seed_admit（char_decide）代码哈希变，与 v0.11.19 同一批过期范围，只含已用 v0.11.19 重算的册**）：`ref_simplified_veto` 去掉「库判 same 且首位＝放行字就不动」的豁免——字形库被 auto_backfill 回填污染，库首位本就是简体、same 靠不住；现在强简体字放行格库首位＝它自己时一律退回待审（刻形本就是简俗写的脉经粮、热也送审让人看图）。52 册回放比豁免版只多 5 格（瓮 侣 蜕 match_ref）。

## [0.11.19] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.18 切＋cherry-pick 3727ca25、16743aed、49f44525（CV4 简体字闸 `seed_admit.ref_simplified_veto`，**缺省开**，刻本／写本各一册端到端；52 册回放 D 类 111/113 命中、正常书多送审 10 格无错改）。**指纹变更：char_decide 起过期**（cell_state、group_decision、decide_gate 随之）；出过 v0.1 的册不整册重跑，各书线只对相关格局部重算。新增 `config/dicts/simplified_strong.txt`（不进底库，**底库仍 b42**）。配 manager ≥0.8.23（R05 ref_simplified、release_gate 简繁硬拦、待审首选字不抄简体，GM2 发）。不带 dev 上其他未发改动（含 0e936f67 glyph_candidate 缺省开）。

- PATCH（12-17，CV4，脉经 2:29:2:13a／4:36:11:4b 简体「实」被写进文本，GM2 全库扫出 186 格现代简体，史汉后三国参校本是殆知阁简体语料；**指纹变更：seed_admit（char_decide）代码哈希与参数集变，char_decide 起 cell_state、group_decision、decide_gate 过期，各册只标过期、出过 v0.1 的册不整册重跑，发版后各书线只对这些格局部重算再落**；**缺省开**，各版式效果一致，端到端用例刻本／写本各一册）：`seed_admit.ref_simplified_veto`（缺省开，写 false 才进 dump）——所有通道共用的最后一道闸，已放行、非人裁、放行字＝整理本字且在强简体字清单（新 `config/dicts/simplified_strong.txt`，126 字，与 A23 的 `simplified_refs.txt` 分开）：库判 same 且首位＝它（刻形本就是简俗写，脉经粮、热）不动；库首位是对应繁体且没判 diff 换繁体、保持放行（`evidence.ref_simplified.via=lib_swap`）；其余退回待审，疑问码 `ref_simplified`，新待审原因 R05 `ref_simplified`（priority 54，manager 同步：枚举／yaml／RULES／`release_gate` 硬拦）。52 册回放（178 万放行格）：GM2 D 类放行格 111/113 命中，全库共动 223 格（换繁体 42、退待审 181）；况 强 决 冲 种 等刻本通行俗写不在清单（首版泛清单会误拦 800+ 格，已弃）。

## [0.11.18] - 2026-12-16

> 发版说明（CV2）：PATCH，从 dev 切（v0.11.17 之后：col_kind 版心放宽、border_detect.bottom_open_edge、near_groups 字对）。语料底库仍 b42（check_base_corpus 核实无变）。**指纹变更：column_geometry 起过期**（CV1 col_kind 版心放宽，产物有变，col_kind_guess 缺省开的册只标过期不重跑）。

- PATCH（新册级参数 `border_detect.bottom_open_edge`，缺省关、不进参数 dump，缺省逐字节不变；CV2 12-16，GUJI-792，新唐书 12 p30 大字被拆夹注半格）：图在下边被截断、字排到图底、没有下框条的页，border_detect 会把字密度峰当下框（p30 认在 2321、图高 2707），每列丢末 2–3 字，21 格格位表整体错位 1–2 格。开着时若下框线之下界行竖线（占墨≥0.75 整列）≥3 簇一直通到图底，就把下框挪到图底（水平线、离底 4px）；真有下框的页不动。新唐书 12 册 185 页命中 20 页（22 23 30 31 60 61 70 71 78 79 111 118 142 143 150 151 164 165 174 175），与格位表对不上的格 21→5、丢字格约 200→约 60；汉书 22 约 6 页（WYG 扫出）。**指纹变更：无**（border_detect、impl.keben.border 代码哈希变，已登记 code_equiv，新唐书 12 册 8 页关着逐字节相同）；书层写 `params.border_detect.bottom_open_edge: true` 才生效。`forced_jz_net_veto` 对这类页无收益（A/B 78 页翻 2 列都变差），别开。记录见 ai-team `domain/CV/A22/新唐书12-下边截断页下框-2026-12-16/`。
- PATCH（CV1 12-16，GM1-B 抽查「版心当末列」：新唐书 12:164、三国志 03:135/151/167/197）：`seg/col_kind` 版心兜底再放宽两路——①窄边（≤0.85 倍）列鱼尾判据放宽到峰值 ≥0.72 且比同页正文列中位高 ≥0.20（新唐书版心鱼尾淡，列图里峰值 0.79）；②版心被格网拉成正常整宽（0.85–1.5 倍）的贴边列，原来不问鱼尾，现在要 峰值 ≥0.93 且比同页正文列高 ≥0.25 才认（三国志峰值 0.99–1.0、正文列 0.6）。新唐书 12 册 185 页新增命中约 11 页窄边版心，三国志 03 册 220 页新增 4 页整宽版心（135/151/167/197）、窄边 1 页，汉书 12/13/21/32 约 430 页仅新增 13:60（看图是版心），整宽路汉书 0 误报。未覆盖：三国志 03:136/152/168（无版心／别因，另查）。**指纹变更：column_geometry 代码哈希变、产物有变（不登 code_equiv）；col_kind_guess 缺省开的册 column_geometry 起过期（已出 v0.1 的册只标过期不重跑）。**

## [0.11.17] - 2026-12-16


- PATCH（12-16，CV3，三国志 06 回库后王／主、大／太 cov 饱和抢首位转待审；**指纹变更：无**，新参数缺省关、code_equiv 已登记）：新书级参数 `seed_admit.match_ref_tie_gap`（缺省 0 关、不进 dump；推荐 0.003）——整理本字落在库首位 gap 以内、且与首位同属形近字组登记表一个组时，把整理本字提到候选首位、护栏 conflict 摘掉，后面各通道照常认「库首位＝整理本字」；`align_ref.lib_gate_near` 开着时同组判定并认登记表（含 p: 单立字对，如 主／王、宇／字）。06 复现 8 格救回 7（日／曰 走文意组另议）。开到文渊阁组配置前先跑 decide-bench。
- PATCH（12-16，CV0，WYG v0.11.15 整册重切后 33 格 AI 钉掉绑；**指纹变更：seed_admit（char_decide）代码哈希变**（`feedback.bindings`），char_decide 起 cell_state、group_decision、decide_gate 过期；产物只在「有只带 u、无框无补锚档的 AI 钉，且切分在钉写下之后换过」的格上变：这些钉原先判 unanchored 丢掉，现在按 u 找回现格）：**只带 u 的 AI 钉也按 u 找格**。u 只说「在哪一格」，与谁裁的无关；12-02 口径（#2483，脉经 2:26:12:18「鼠」）把「谁说了算」和「在哪」绑在一起，让 level=ai 的钉一律走时间戳老路径——裁于现行切分起始之前就 unanchored，一次整册重切全掉（GM4 已出 `guji uid anchor-fill --ai` 数据面补救）。现 `bindings.compute_page`：`events.event_level`＝ai、无框、无补锚档、账里查得到 u 现格 → `anchor="u"`、`u_who="pin"` 绑现格；级别规则不变（`lookup.human_chars`：AI 不压人裁、同现格更晚的人跳过／无字人裁盖过 AI 钉，2:26:12:18 仍不放「鼠」，有回归测试）。带框的 AI 钉照旧按框绑、不受 `u_prefer`；不在白名单的 anon 与其余非人裁照旧不按 u 绑。注意：身份账只收标过 main／本机跑完入账的切分，重切那一轮跑 seed_admit 时账里还没有新切分，u 查不到照旧走老路径；入账后再放 seed_admit 才找得回（人裁同理）。
- PATCH（12-16，CV2，GUJI-792，新唐书12 110:2「相」、174:2「度」版框带记空后丢放行（27 页 +6 送审）；**指纹变更：cell_shrink 起过期**）：`cell_shrink.blank_frame_keep`（缺省开，关着只在算指纹时去键）——row_segment 记空的版框带格（`kind=blank`＋旗 `frame_line`）仍作为一格交给 extractor 占位、取完块只丢这一格的实例。根因不在对位：整格拿掉后 extractor 分区缺一格，① 列首真字地盘上伸、整条黑带被收进字框（「相」框顶 123→56px，字形库读成「百」）；② 夹注列末对取半边要从相邻格图块拼的画布上取，带格不在画布少一截，末对 a/b 发不出（105:8「疾」丢放行）。占位后与记空前逐位一致。A/B 见 ai-team `domain/CV/A22/列尾版框带-GUJI-792-1215/`。
- PATCH（12-16，CV2，GUJI-792，三国志 manual-cells 第 2 行 `11:34:5` 整行作废、钉子一直没生效；**指纹变更：无**）：`gold.item.HistoryEntry.ts` 缺省空串——history 某条缺 `ts`（该行 history[2] 手写成 `{change: moved, why: …}`）不再让整行 GoldItem 校验失败；写入口（`touch`）仍填时间戳，`check_manual_cells` 照旧把缺 ts 报成问题（要从源头补）。该列钉子随下次 row_segment 重放生效。

## [0.11.16] - 2026-12-16

> 发版说明（CV2）：PATCH，从 dev 270d9323 切（v0.11.15 之后只有 `cut_gate.seal_no_hold`，缺省关）。语料底库仍 b42（无变）。**指纹变更：cut_gate 代码哈希变，已登记 code_equiv，缺省关逐字节同；后汉书书层写 `cut_gate.seal_no_hold: true` 才生效。**

- PATCH（新书级参数 `cut_gate.seal_no_hold`，缺省关、不进参数 dump，缺省逐字节不变；CV2 12-16，后汉书题名页大方印）：开着时带 `seal_region` 旗的格（大印／小印压着）不记字框质量拦截（`cells_quality.hold`／`cells_foreign.hold` 不置，分与旗照记）、也不记邻字墨拦截；这些格仍走遮挡档（有整理本字的 lane_seal 放行、没有的留 occluded_no_ref）。起因：印泥碎墨让 cellq 分虚高，印压题名页整页 23–32 格被拦成待审 seg_defect/bleed，看图框都对。后汉书 03:7/127、05:161、09:9、13:173、16:59 五页开关前后：seg_defect 23–32→0–2，新放行 6–25 格全经 lane_seal、字与整理本一致，没有反向。指纹：cut_gate 代码哈希变、已登记 code_equiv，缺省关逐字节同；后汉书书层写 `cut_gate.seal_no_hold: true` 才生效。

## [0.11.15] - 2026-12-15

> 发版说明（CV2）：PATCH，从 dev 2059678d 切（v0.11.14 之后的全部 dev 提交：GUJI-792 列尾版框带 frame_edge_rules／end_band_clamp／断「一」并块，另含 dev 上他线的 perf、清理、char_track、near_groups、datastore 来源头）。**指纹变更：row_segment 起过期**（frame_edge_rules、end_band_clamp 缺省开，行为变）、**cell_shrink 起过期**（extractor 并块）。

- PATCH（12-15，CV2，GUJI-792「列尾版框带被切成末格」；**指纹变更：row_segment 起过期**（代码哈希变，行为变：版框带格由字格改记空），新参数 `row_segment.frame_edge_rules` 缺省开、不进参数 dump，写 false 回旧判据）：列端格「只有版框线」判空（`seg/profile.frame_only_edge_cells`）原来只认墨全贴在 border_bottom／border_top 0.2 格高以内；三国志文渊阁本下版框是虚线内框＋两道粗条＋外细线、没格位表的页（`layout_off_pages`）border_bottom 落在最外，整块框带被切成第 22 格当字（册 13 Lh 列 77、末格 seg_defect 61 列，后汉书 25 p33／p62 整页每列多一格）。加形状判据：格里（或紧贴格外）有粗条（近乎实心、厚≥0.1 period）作锚，条外面的行算框，条里侧只认紧贴粗条的薄线段（粗条／细线／虚线），余下的墨≤0.035 且无≥0.4 行墨的行才记空；雙行小注两行字行行跨整窗但连续成片，不当线。首格同理（上版框带）。三国志13 离线扫 1611 列：新认 末格 100、首格 40，抽看全是版框带；32 页新旧两臂重跑 row_segment→cell_shrink：193 个框带格不再进 char_index，cut_gate 单格坏框旗 col_quality_low 52→14、cell_end_frame 5→0，不进闸列不变；后汉书 25 新认 末格 12 格抽看全是框带。见 ai-team domain/CV/A22/列尾版框带-GUJI-792-1215/。
- PATCH（12-16，CV2，GUJI-792 / SGW 全上古文 T8；**指纹变更：row_segment 起过期**（代码哈希变，行为变），新参数 `row_segment.end_band_clamp`，缺省开、不进参数 dump，False 关）：列端有字的格若格线越进版框粗条里（border_bottom 落在最外，行切线画在黑边带中），把线夹到粗条内缘（`seg/profile.end_band_edge`；粗条锚同 frame_edge_rules，厚 0.1–0.6 period，条前至少留 0.5 period 给字）。全上古文 005 30 页：100 格线被夹，33 个末字框因格内不再含带而收紧到贴墨（无 char↔empty 翻转）；010 30 页 77 线夹、无翻转；010 p22/p28/p96 上 SGW 标的 12 个「贴页底黑边末字被 cell_shrink 判 empty（tail_junk）」全救回（格里不再含整条黑边）。row_segment 版本 1.59。
- PATCH（12-16，CV2，GUJI-792 / SGW；**指纹变更：cell_shrink 起过期**（extractor 代码哈希变，行为变），无新参数，仅 `cell_shrink.tail_one_abs`（缺省开）路径）：列端渣格闸的孤「一」绝对量逃生口，把竖向重叠、横向相邻（≤0.12 墙距）的连通体并成一块再判——刻本横笔中间一道细白缝把「一」断成两截时，每截都不到 0.45 墙距而被判 junk（全上古文 011:61:1、135:1、007:7:5 末字「一」丢字）。三国志13 全册 6577 个端格逐格比旧新判据：零变化。


## [0.11.14] - 2026-12-15

> 发版说明（CV2）：PATCH，从 dev 切（v0.11.13 之后的 col_kind_pages、edge_half_col、col_kind 放宽、CV3 char_decide／稀见异体对）。**配底库 b42**（`config/dicts/variants.pairkind.tsv` 改过，CV3 登记稀见异体对）：钉 b41 的册在本版会被对版预检拒跑，要 `guji corpus pin` 改钉；要继续用 b41 的留在 v0.11.13。**指纹变更：column_geometry（col_kind）、char_decide 系，其余缺省关逐字节同，见各条。**

- PATCH（新册级参数 `border_detect.col_kind_pages`，缺省空、不进参数 dump，缺省逐字节不变；CV1 12-15，v0.12 页缘半版心）：人核钉 `{页: {列号: banxin}}`，钉到的列 line_index.kind=banxin、下游按版心不切。汉书 32:228 验证。指纹：border_detect 代码哈希变、已登记 code_equiv。

- PATCH（CV1 12-15，v0.12 ①，汉书 12:28/36/37、21 册 7 页 col_kind 兜底漏认）：`seg/col_kind` 判据放宽——split 单列上限 0.70→0.75（假竖线不在列正中，劈成 0.3＋0.7 倍的认不出）、版心窄边 0.80→0.85 倍（12:37 版心 0.81 倍；仍须有鱼尾）。汉书 12 册 81 页新旧对比只翻 12:6/28/36/37 的 col_kind，13 册 89 页不变，21 册 113 页翻 7 页（21:9/11/18/20/21/39/55，看图确认是夹注双列被假线劈开）。**指纹变更：column_geometry 代码哈希变、产物有变（不登 code_equiv）；col_kind_guess 缺省开的册 column_geometry 起过期（出过 v0.1 的册只标过期不重跑）。**

- PATCH（新书级参数 `border_detect.edge_half_col`，缺省关、不进参数 dump，缺省逐字节不变；CV1 12-15，v0.12 ⑥ 页缘半列，汉书 12:20/22/28/36）：最左列被页图裁成半列时，列距救援凑的末线落在字身中间，改把末线挪到页图边（末线沿线墨不连续、末列＋余白≥0.7 倍列距、非版心窄边才动）。12 册 81 页只动 4 页，对人核线≤1px。指纹：border_detect／crop_fix 代码哈希变、已登记 code_equiv，关着逐字节不变。

- PATCH（12-15，CV3，汉书整册重标查放行字退步；指纹：char_decide(seed_admit) 变，书里 `align_ref.coord_ref_hint` 开着（文渊阁组）的册 28:104:3:15 跼→躅、29:96:8:15 筐篋互换两格改落人审，别的册逐格不变但步骤过期）：`seed_admit.ref_hint_dissent`（缺省开，不进指纹 dump）：正文格有 `align_ref.ref_hint`（coord_dp 配出、无字形证据不进 coord 的整理本字），match_ref／ref_lib／ref_ctx 放的字与它语义不同 → 不放，doubt `ref_hint_dissent`（硬疑问）。起因：库里同页邻格的 躅 刻例把 跼 顶成 躅，现役 ngram 取最左 equal，match_ref 不看 ref_hint。汉书 28／29 两册整册只波及这 2 格。夹注半格提示常错位不查。写 false 回旧行为。

## [0.11.13] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.12 切＋cherry-pick 15e1c5d1、80f6d1e5（题名 DP 按列生效）。不带 dev 上的 CV3 稀见异体对（变体表）改动，故**语料总号不变**（仍 base b41／5），后汉书线 pin 此版不会撞对版预检。**指纹变更：row_segment 代码哈希变，已登记 code_equiv，缺省关逐字节同。**

- PATCH（12-15，CV2，「题名 DP 按列生效」，P0；指纹：row_segment、impl/wenben/roster_segment 代码哈希变，**缺省关（`roster_title_dp` 不开）逐字节不变**，已登记 code_equiv）：`row_segment.roster_title_dp` 开着时题名列按列生效，不再靠 `page_kinds.roster` 整页声明（那样整页只切题名、丢正文）。①`header_cols(loose=True)`：除卷题锚点后的链，另认卷末「<书名>卷N考證」题列、篇名后接题材的行（「志第一律歴上」「列傳第六十六循吏」）、不跟在卷题后的单独篇名行；新认的列只在格网切格数≠整理本字数、且职名分支切出的格数＝字数时才换（后汉书 8 册 495 题名列里格网切格数对的本来就好，不动）。②题名列切出的格数≠整理本字数时，重切一次不丢「落在印里的块」——印章定位框过大（03:127 的 stain 印框 1628×1628 盖住整个题名区）会把整列题名当印文丢光，重切后恰好＝字数才采用。后汉书 01/03/08/09/13/20/25/26 册 8 册 495 题名列两臂对比：16 列救回（15 列 0 格或缺格→＝字数，卷末考證 2 列 11/10 格→9），0 列变坏，其余逐格同；仍不对 7 列（印压 4 列要 `roster_seal_despeckle`、09:54:8 列没过闸、20:63:3／20:158:8 列底框线残段多出格）。

## [0.11.12] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.11 切＋cherry-pick 8e05a0cb。**指纹变更：无**（只改 `eval/seg_screen_run.py` 检查）。

- PATCH（12-15，CV2，v0.11.11 的 seg check 试闸 #26949 报 KeyError 'page_pitch_clean_cut'）：偏短格被干净切缝豁免时的计数 `page_pitch_clean_cut` 用 `+=` 写进只预建 CHECKS 键的 counts，第一次豁免就 KeyError、seg check 整册崩。改为 `c.get(…, 0) + n`；新增测试 `test_page_pitch_clean_cut_counter_is_created`（修前红、修后绿）。v0.11.11 带这个坑，seg check 请钉 v0.11.12；manager 不用改（只用 `.get` 读 counts）。

## [0.11.11] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.10 切＋cherry-pick c1ad3e6（汉书列尾「劉｜○」veto）、4c83b8a（border_detect.fat_edge）、4436953（render_book_drift）、68f7c5d（seg_screen 检查）。**指纹变更：border_detect（缺省关）、row_segment（c1ad3e6，列尾并排小字不再被 veto 并回整格）代码哈希变，均已登记 code_equiv；render_book_drift、seg_screen 不碰产物**。含 v0.11.10。

- PATCH（新书级参数 `border_detect.fat_edge`，缺省关、不进参数 dump，缺省逐字节不变；CV1 12-15，全上古文 001 p161 页边列贴黑边带列线偏斜）：页边版框线落在粗外条上时倾角由噪声定（p161：0.0172 对细界行 ~0.004），列窗列底偏 70px 削字；开了改用细界行中位倾角，网格模式再对「条中心／内缘」两种排槽各验一遍取验上多的。001 全册 A/B：176 页 74 页有线变动、插值线条数多数持平或减少；指纹变更：border_detect 代码已登 code_equiv（001 十页关时逐字节同）。

- PATCH（12-15，CV2，全上古文 0.11.3 轮检 seg_screen 假回退；指纹：不变，只改 `eval/seg_screen.py`／`seg_screen_run.py` 检查，不碰产物，L0）：①`orphan_ink` 先抹下框／上框黑边（`_strip_edge_bars`：字框之外、末端在列图端 150px 内的实心黑条，行宽用没剥线的原墨量；另排列端宽 ≥0.45 列高 ≤70 的残条），SGW 标的 25 列 30 块漏切 → 0，005／009 各随机 100 页对照被摘的块全是整宽黑条、没吞到字；②`clean_cut_short_cells`：`pitch_outliers` 报的偏短格上下两条格线切割量都 < `CUT_MID`×格高² 的（密排窄行一字一格、线在字间）不当拆格报，计数 `page_pitch_clean_cut`，一字拆两格的劈字线仍报。清界行抹笔（③）不改：看图 12 块真假在几何上分不开。新增测试 `test_orphan_strips_tall_bottom_bar_below_last_box`／`test_clean_cut_short_cells_exempts_only_clean_cuts`。

- PATCH（12-15，CV2，汉书列尾「劉｜○」被 veto 并回整格；指纹：row_segment 代码哈希变、已登记 code_equiv，关着 `forced_jz_net_veto` 的册逐字节不变）：`forced_jz_net_veto` 开着时，列尾**最后一格**若形状是并排两个小字（墨框宽高比 ≥ 1.2、中缝几乎全白〔中段最细处墨÷墨高 ≤ 0.03〕，不要求占满格）就不否决强拆，照表拆成 a/b 半格——此前分类器把它判大字（0.94–0.95）而整格并回（22:5:1、24:37:6，WYG 报）。只管列尾一格，中间格与整块大字仍照旧否决。`jiazhu_split.wide_pair_like` 加 `min_h`/`min_fill`/`max_waist` 三个可选参数（缺省与原来相同）。

- PATCH（12-15，CV2，后汉书框型重放后 roundcheck「N 列没有列图」；指纹：不变，改的是 `core/step.py` 的 `render_book_drift`，不碰任何步骤模块，L0）：`render_book_drift`（冷缓存再生列图前拦「产物按旧册配置跑」）对 `column_end` 的 `outer_gap` 加豁免：产物时与现在的剥层（`strip_layers` 写了的边用它，否则跟 `frame_layers`）都 <2 时，`outer_gap` 不进 `trim_ends`（`layer_gap` 只给第二道线剥法用），补写／改它不改列图像素，不拦；剥层 ≥2 或 `frame_layers` 自己变了照拦。起因：后汉书 01／04／09 在册 yaml 补写 `outer_gap`（框型四项）后，★main 对照包（manifest 记 `outer_gap={}`）冷缓存再生被护栏拒，`seg_screen_run._img` 把 `StaleRenderError` 吞成 None 计成「没有列图」，收轮 seg check 全挡。本机复现：09 ★main 页 20–24 40 列全无图，修后 0；候选包一侧本来正常。新增测试 `test_outer_gap_alone_inert_when_strip_layers_below_two`／`test_outer_gap_still_guarded_when_two_layers`。

## [0.11.10] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.9 切＋cherry-pick 印压题名列闸。**指纹变更：row_segment 起过期，已登记 code_equiv（缺省逐字节同）**。

- PATCH（12-15，CV2，汉书12 p2 印压题名列）：`roster_seal_despeckle`>0 且 `roster_title_dp` 开时，6–9 字的印压题名列的「格高 0.4–1.6 字身」闸改按本列格高中位量；缺省不变。

## [0.11.9] - 2026-12-15

> 发版说明（CV3）：PATCH，从 v0.11.8 切＋cherry-pick 5f6610b1（3c `font_rerank` 修池与出分）。**指纹变更：glyph_candidate 起过期**（只对开着 `font_rerank` 的册产物才变，缺省关逐字节同；全唐文已按 v0.11.8 的 font_rerank 出的候选，要按新口径重刷待审格）。**改动的语料文件：无；底库仍 b41**。配 manager ≥0.8.x。无缺省改动，不需要书层旧值。

- PATCH（12-15，CV3，QTW 刷新线反馈）：`font_rerank_k` 缺省 30→60（全唐文 300 格金标 前3 +0.6、前10 +0.7，100 不比 60 好）；前 K 名每字的分改取 max(自己的 r5 余弦, 逐字体最大分)，输出次序与分一致——v0.11.8 是分值置换后再还原各字原余弦，前 K 内分不单调，manager 出卡再按 evidence.c.sim 排会把重排抵消。去掉 `permute_head`，加 `overlay_head`。

## [0.11.8] - 2026-12-15

> 发版说明（CV3）：PATCH，从 v0.11.7 切＋cherry-pick 4e486dd4、bb44fd2d（3c `glyph_candidate.font_rerank`，缺省关）。**指纹变更：glyph_candidate 起过期**（新增参数、code_deps 补 `clustering.font_candidates`／`clustering.synth`；缺省关时产物逐字节不变，已开 3c 的册——脉经 2、朱楓林集 1 等——显示过期，不重跑，随下次统一重跑）。**改动的语料文件：无；底库仍 b41**（不改底库）。配 manager ≥0.8.x。用法：书配置 `glyph_candidate: {enabled: true, font_rerank: max}`，要先 `guji font fetch`（8 个字体档要齐）；全唐文金标首位 69.0→83.9、前3 88.1→96.1，史記无增益所以按书开；康熙体（TypeLand）授权待定，可用 `font_rerank_fonts: "iming,jigmo,genmin"` 去掉。无缺省改动，不需要书层旧值。

- PATCH（12-15，CV3）：3c `glyph_candidate` 加可选 `font_rerank: max`（缺省关、不进指纹）：前 `font_rerank_k`（30）名对 8 个字体档各算余弦、取最大重排，只改前 K 的次序，不改召回，分仍是各字自己的 r5 余弦；`font_rerank_fonts` 可选字体子集。code_deps 补 `font_candidates`、`synth`。

## [0.11.7] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.6 切＋cherry-pick 本版两条改动（cut_gate 新旗、row_segment.roster_title_dp，均缺省关）。指纹变更：无（关着逐字节同，已登记 code_equiv，后汉书 09 册 8 页）。

- PATCH（12-15，CV2）：`row_segment.roster_title_dp`（缺省关，不进 dump）：题名列（走职名分支、整理本单段普通字、6–9 字）块高偏离字形期望（后汉书册09「書」被劈成聿｜日、百官志第二十六、欽定四庫全書）时，按整理本字数全列 DP 重切（切线行墨低＋块高偏离期望平方罚，一二三期望矮），代价低 15% 且紧框后有变才用。册09 p111、135 开后 3 列题名列全部修好，其余页不变。书层写 `params.row_segment.roster_title_dp: true`（页要在 page_kinds.roster 里）。
- PATCH（12-15，CV2）：出口闸 `cut_gate` 加两条书级旗（Sheldon 经 WYG 后汉书标注页第1批）：`jiazhu_seam_off`（夹注 a／b 中缝偏离字带中线中位 > 比例）、`height_dev_lo`／`height_dev_hi`（正文字格高 ÷ 列内中位出区间旗 `cell_height_dev`，`height_dev_min_n` 5）。缺省 0＝关、关时不进参数 dump，只加旗不拦。后汉书两批金标上格高 [0.69,1.45] 命中错列 9/39，中缝偏中线 0.08 起无命中，不建议开 jiazhu_seam_off。

## [0.11.6] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.5 切＋cherry-pick 58e2acd5、134fa014（cell_shrink.jiazhu_empty_half，缺省关）。指纹变更：无（关着逐字节同，已登记 code_equiv）。

- PATCH（12-15，CV2，三国志 13:186:4 UidMissing）：重新加回 `cell_shrink.jiazhu_empty_half`（缺省关，关时逐字节不变，已登记 code_equiv）：Step3 认下的夹注格（含抬头格 -1a/-1b）两半墨都不够时，照 Step3 半边号发空格，不再留不带 a/b 的整格实例（land 按 -1 查字格身份账找不到）。此前 1099b469 加了又被 c9f35f92 撤，这次附复现：三国志 13 p186 c4 slot -1 版框线残墨。

## [0.11.5] - 2026-12-15

> 发版说明（CV3，CV0 定）：PATCH，从 v0.11.4 切＋cherry-pick 2249632f、26e0c4f8（模型表登记文渊阁组共用按对分类器 `pair_clf_wyg`，group/wenyuange，只当证据）。不改任何 Step 代码，产物指纹不变；配 manager ≥0.8.x，底库仍 b40。起因：文渊阁组配置 `stages.pair.model` 已指 `models/pair_clf_wyg/pair_clf.json`，v0.11.4 模型表里没有这一行，後汉书等全册重跑在 prep 报 GlyphMatchParams 找不到模型。pair_clf.json（sha 2c1bb7e9…、388,470 字节）已在 R2，`guji model fetch` 取回核对一致。以后组配置挂新模型前先发版。

- PATCH（只加模型表行；Agent 线 12-15）：登记 `pair_clf_wyg`（`core/model_pack.py` Kind、`config/model-registry.json`、`config/model-provenance.json`）。

## [0.11.4] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.3 切＋cherry-pick 80611c38（row_segment.layout_off_pages，缺省关）。指纹变更：无（关着逐字节同，已登记 code_equiv）。

- PATCH（12-15，CV2）：新增 `row_segment.layout_off_pages`（缺省空＝关，关时不进哈希、逐字节不变，已登记 code_equiv）：按页关逐列格位表，列出的页纯几何切（汉书 13／11、06 整册去表有的页变好、有的变差，要按页挑）。

## [0.11.3] - 2026-12-15

- PATCH（新书级参数 `border_detect.fat_edge`，缺省关、不进参数 dump，缺省逐字节不变；CV1 12-15，全上古文 001 p161 页边列贴黑边带列线偏斜）：页边版框线落在粗外条上时倾角由噪声定（p161：0.0172 对细界行 ~0.004），列窗列底偏 70px 削字；开了改用细界行中位倾角，网格模式再对「条中心／内缘」两种排槽各验一遍取验上多的。001 全册 A/B：176 页 74 页有线变动、插值线条数多数持平或减少；指纹变更：border_detect 代码已登 code_equiv（001 十页关时逐字节同）。
- PATCH（12-14，CV2，汉书升档 12:4:8、15:26:1 整列错位一格）：`row_segment` 逐步切（`jiazhu_step.apply`）后加碎条守卫 `_step_guard`——仅 `forced_jz_net_veto` 开着时生效：整理本说有夹注、图上却是大字（或夹注行数对不上）时，逐步切把几格压进一两格高，切出格高不到 0.55 格的碎条、其后格号整体错位；出现切前没有的碎条就退回切前（旗 `jiazhu_step_sliver`）。夹注行格高实测 0.83–1.16 格（汉书 12/13/15/32/35/05 册 26902 个 a 半格），守卫只动 12:4:8、15:26:1、15:121:1 三列。`forced_jz_net_veto` 关时逐字节不变（已登记 code_equiv）。
- PATCH（两个新书级参数，缺省关、不进参数 dump，缺省逐字节不变；CV2 12-14 全上古文）`row_segment.slots_frame_period`：`uniform: false` 的列按版框高÷格数当周期（题署小字列 34 字格高畸形）；`row_segment.head_frag_fold`：首格只有一小截字头时把首条内线抬到字头之上（005:86:7 空首格被当字格）。

- PATCH（书级参数，缺省空表、不进参数 dump，缺省逐字节不变；CV2 12-15 全上古文题署列）`row_segment.slots_scale`：`uniform: false` 列按格数查表给逐格目标高度倍数，DP 间距项换成 lam·(g/P−倍数)²，倍数<1 的扁字格（「一、二」）下界随之放宽。17 列盲标留一法（半强度）：内部切点偏差<45px 12→13、无变差；全强度会让个别列变差，不建议。

## [0.11.2] - 2026-12-14

> 发版说明（CV0）：PATCH，从 v0.11.1 切＋cherry-pick 04f5d51f、5a298b05、36a8dbd3、297d4f37、dda609cd。只动 bench、安装脚本与 Wiki，**指纹对 v0.11.1 0 步变**，各书不用升。底库仍 b40。为 v0.11 护栏重跑。

- 修（v0.11.0 护栏 cut-lattice-cover 全书 FileNotFoundError）：切字 bench 的子进程把 `GUJI_CACHE_DIR` 钉到冻结工作区 `pred/ws/cache`。执行机给每张单设了共用缓存目录（manager jobs runner 12-09 起），管线把列图写到那里，打分读 `pred/ws/cache` 找不到，还可能串用别的单的旧缓存。
- 修（CV4）：decide-rank 补册清单，非史記书报 no_gold，不再因取不到语料崩。
- read-rare 缺索引提示补 `guji font fetch`（CV3）。
- install_release：不再用 cv 入口跑 corpus fetch（是 manager 命令），改提示装 manager 后 `guji corpus fetch`。
- Wiki 按 v0.11 整体重改（随本版进 main 同步）。

## [0.11.1] - 2026-12-14

> 发版说明（CV0）：PATCH，从 v0.11.0 切＋cherry-pick a5eab9a（align_ref 整页错一列）。配 manager v0.8.x 不变。
> - **指纹变更：align_ref 起过期**（align_ref、cell_state、char_decide 三步哈希变，后两步是因为引用 align_ref_coord 模块；代码变；只有整页错列的页产物变，正常页逐字节同，L1，已出包不用重跑、不必升钉）。底库仍 b40。

- 修（后汉书册 30 p53/p58/p18/p114 等约 250 格误记 seg_defect／seg_page_unaligned）：逐列本按半叶头定位（页钉位／邻页／逐列本定位）后新查 `leaf_col_shift`：每列在半叶对应行的上一行／本行／下一行里挑明显最像的一行投票，±1 票 ≥3 且占投票列 ≥0.8 → 判「整页错一列」，整页不配坐标字，所有列退回新原因 `COORD_COL_SHIFT`「页图与整理本半叶错一列（疑拆页偏移）」，coord_note 写明方向与票数。根因是半叶拆页偏了一列（一侧裁掉整理本一整列、另一侧多出空列），不是夹注混排；该页要重拆，不按错位硬配。后汉书 32 册扫出 18 页；p18 原先按错行配出的几列坐标字一并撤掉。

## [0.11.0] - 2026-12-14

> 发版说明（Web，Sheldon 令「cv manager 都升一次 minor」）：MINOR，从 dev 切，**需 manager v0.8.0 同期**（册名统一）。含本版新加的：读口不采信 events/ 里 confirm 旧镜像（text_decision 切换收尾）。其余见下各条。
> - **指纹变更：row_segment、align_ref、char_decide、cell_state、group_decision、glyph_near、glyph_vis、glyph_analyzer、decide_gate 起过期**（随 dev 上攒的改动：册名统一、组层带模型、row_segment／char_decide 等；不登 code_equiv）。出过 v0.1 的册不重跑，只标过期。底库仍 b40。

- PATCH（12-14，Web，text_decision 切换收尾）：有 `decisions/` 的数据目录里，`EventLog.read`／`read_cached` 与 `core.event_files.iter_event_records` 不再采信 `events/*.jsonl` 里的 `kind=confirm` 行（events 表旧行镜像，含 text_decision 已删的 6,905 行）；`raw=True` 不动，没切的目录不变。
- PATCH（12-14，QTW 4a 试跑，问题清单 #2）：`guji --version`／`-V` 等同 `guji version`（原来 argparse 报「unrecognized arguments」）。只改入口 cli_v2，不碰 Step，产物不变。
- MINOR（12-13，Agent，GUJI-789 册名统一标准，用户 12-12 定不再向后兼容，**需 manager 同期**）：读事件不再把旧册名换成新名——中心库里北行、朱楓林集、脉经、殿本事件的旧册名已一次改写成新名（manager `ops.rename_volume --events`），`iter_event_records`／`EventLog` 删掉旧名换名，`volume_alias` 删 `alias_event_dict`。没删的：字形库实例 id 不透明、还带旧册名，`lookup`／`match` 仍用 `alias_map`／`rename_key`。12-13 用户点头后一并删了切分格位表/钉位表读取（`row_segment`、`row_segment_pagemap`）的旧名兼容：这两个是 Step 模块，**各书 row_segment 起指纹判过期（只改表读取，产物内容不变，不必重跑）**。
- MINOR（12-12，Agent，待办 #38）：组层带模型——`config/groups/*` 下的模型文件（pair_clf、book_prompt、l2／l2model、book_knn、各 *_shape、near_knn 等）本书数据目录没有时，回落到所属配置组的只读副本（`borrowed_root('group-<组>')` 下同名路径），书里有则盖过组里的；新 `book_config.group_data_root／data_roots`。没入组或组里没文件时行为与旧逻辑逐值相同。**限制**：`glyph_near.groups.*.methods` 组层仍禁写（挂法仍要写进书里）；组副本里的文件内容不随 `group-<组>@N` 版本钉住（靠各步指纹里的表内容哈希）。glyph_stages 合算哈希已按构造登记等价；其余 seed_admit_groups／near_methods／prompt_template 等模块指纹变了，发版时要按 code_equiv 流程确认或接受各书重算。
- PATCH（12-12，Agent，待办 #11）：`seg_screen_run.screen_book` 的 counts 新增 `layout_prior_missing`（册配置点了格位表却读不到）、`pins_read_failed`（读 manual-cells 失败），summary 同步注明，manager `seg check` 据此报错不再静默。只加计数，产物不变。

## [0.10.73] - 2026-12-14

> 发版说明（CV0）：PATCH，从 v0.10.72 切＋cherry-pick 126698e9（char_decide 页头计数重算）、4a14baf5（CV2 row_segment.forced_jz_net_veto，缺省关）。
> - **指纹变更：char_decide 起过期**（char_decide、cell_state、group_decision；修页头计数的行为改变，不登 code_equiv）。出过 v0.1 的册不重跑。底库仍 b40。汉书书层开 `params.row_segment.forced_jz_net_veto: true` 的册 row_segment 起按参数变重跑。

- 修（汉书 28 p56、29 p36／p43）：char_decide 页头 n_auto／n_review 收尾时按各格最终放没放行重数（n_excluded 不动）。此前 3a 看图放行的页页头多算 1 个放行、少算 1 个待审，总数不变。
- PATCH（12-14，CV2，汉书 23 p5–7 正文大字被误切成夹注半格）：新增 `row_segment.forced_jz_net_veto`（缺省关，关时不进参数哈希、逐字节不变，已登记 code_equiv）：格位表（daizhige）说夹注、单格判据量不出缝、`jiazhu_net` 判大字 ≥0.9 的格不走强制拆夹注。根因是 daizhige 格位表在页缘半列没认出的页上整体错一列。汉书 23 整册 A/B：只动 p5–7 的 14 列（看图全修对）、其余零变化；02/26/06/01 隔页抽样共 4983 列只 3 列变、全是修对。配 manager `guji seg pin --whole`（夹注 a/b 并回整格）。

## [0.10.72] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.71 切＋cherry-pick 19a25df7、8a83ea52（groups/release_gate 按用户 12-13 定的 3a 新口径：高置信即放含 ref_gap，中置信≥1、低置信≥2 证据，diff_hold 全置信度拦；ctx_release_gate strong 按高置信放、非 strong 按中置信要证据）。配 manager 含 587d2336 的版本。另带 f89e95ac＋872efd8d＋cf12bdfa（wenyi.json：千干 global mixed 进 A 档，用户 12-12 特批；戍戌进混用组，用户 12-13 定）。
> - **指纹变更：glyph_analyzer 起过期**（glyph_analyzer、char_decide；用户定口径，计划内）。出过 v0.1 的册不重跑。底库仍 b40。

- 混用字组登记表（`config/near_groups/wenyi.json`）加 `qg` 千干：global mixed（先全唐文，12-12 推广所有书），sheldon 12-12 特批进 A 档；只配置，不改代码。

## [0.10.71] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.70 切＋cherry-pick 99fd413c（CV2 column_warp.edge_expand_min，缺省 0 关；脉经 GUJI-788 书层开 edge_expand 0.03＋edge_expand_min 0.012）。
> - **指纹：对 v0.10.70 0 步变**（code_equiv 已登，脉经册 2、4 多页逐字节同）。底库仍 b40。书层开的册 column_warp 起按参数变重跑。

- PATCH（12-13，CV2，脉经 GUJI-788）：`column_warp.edge_expand_min`（缺省 0＝沿用 0.003，关着逐字节同）：外扩只对越界量够大的列做。脉经 5 册 22 页 A/B：25 列有变，多为左偏旁／夹注子列被窗沿切掉的格变整（荆、損、5:46 虫蛀页夹注），个别 2:18:3 小退；建议脉经书层 `edge_expand: 0.03` + `edge_expand_min: 0.012`，不开 `side_cut_keep_blobs`（会把「重」劈两格）。指纹变更：column_warp 起（代码变，已登 code_equiv 待证据）。

## [0.10.70] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.69 切＋cherry-pick 07cf5786（CV2 row_segment.roster_dense_refit **缺省开**：题名列粘连带匀切把「書」劈成上下两框时按整理本字数全列 DP 重切）、3fb0b25a＋0464a3a8（roster_em／roster_cols 疏排题名列，缺省关）。
> - **改缺省把关（CV0）**：后汉书 03 p2、06:175:2 修好（看图确认）；史記 02 写本 14 个 roster 页 32 列开关两臂逐格 y0/y1 相同；晉書 02 九页正文 row_segment 逐字节同。
> - **指纹变更：row_segment 起过期**（行为改变，不登 code_equiv）。出过 v0.1 的册不重跑；要修题名列的册从 row_segment 起局部重跑。底库仍 b40。

## [0.10.69] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.68 切＋只加 code_equiv 两行登记，代码与 v0.10.68 相同。
> - **指纹：`char_decide`、`decide_gate` 回到 v0.10.67 的值**（`check_fp_change --base v0.10.67` 0 步变）。从 v0.10.67 或更早升上来的册不因 text_decision 切换过期；在 v0.10.68 上跑过这两步的册，升到本版后这两步按指纹再判一次过期（产物逐字节同，重跑结果不变）。
- PATCH（12-13，CV0）：`core/code_equiv_entries.jsonl` 登 `feedback.lookup`、`feedback.events`。证据：汉书册 32 22 页（含该册全部 19 个有人裁定字的页）char_decide、decide_gate 对 v0.10.67 逐字节同；读 db pull 后新布局（confirm 只在 `decisions/`）同样逐字节同，拿掉 `decisions/` 的对照组这 19 页全变。

## [0.10.68] - 2026-12-13

> 发版说明（Web）：PATCH，从 v0.10.67 切＋cherry-pick CV0 的 text_decision 提交（d6202f4f、15460cc0、4a74fbdc、77eaa191、7fff8710、9ce56f23、77d8b560），**不带** dev 上 07cf5786 roster_dense_refit 等 row_segment 改动、组层带模型（MINOR）、wenyi.json 改动。
> - **指纹变更：`char_decide`、`decide_gate` 起过期**（text_decision 切换：这两步新增 `core.decision_rows` 依赖；读取结果与旧路径逐行等价、已用 324,500 行全量往返对照 events.raw 0 差异，但未能在云端用真书逐字节证产物同，故未登 code_equiv，随统一重跑；12-16 前 CV0 可补登记）。其余步指纹不变。
- PATCH（12-12，CV0，单字决定搬中心库 text_decision，配 Worker v0.1.30 与 manager v0.7.152）：新增 `core/decision_rows.py`（text_decision 行⇄events 事件字典，`_ev` 信封原样还原）、`core/event_files.py` 并读 `decisions/<册>.jsonl`（`db pull` 落）与 `events/`（同 id 不重复）；`EventLog.append` 在已有 `decisions/` 的数据目录把 confirm 写进 `decisions/pending/<批>.jsonl`（db push 由 manager 提交到 Worker）；`WorkerSource.submit_decisions` 批量；CV4 脚本读 confirm 改走 EventLog。数据目录里没有 `decisions/`（没 db pull 过）时行为不变。

## [0.10.67] - 2026-12-12

> 发版说明（CV0）：PATCH，从 v0.10.66 切＋cherry-pick 7a93a151（QTW：is_ref_missing 补 ⬤▲，Kanripo 全库符号普查 ■ 1461、⬤ 852、▲ 714 处都是缺字标记）。紧跟 v0.10.66，受影响的册直接升到本版一起重跑。
> - **指纹变更：align_ref 起过期**（同 v0.10.66）。出过 v0.1 的册不重跑。底库仍 b40。

## [0.10.66] - 2026-12-12

> 发版说明（CV0）：PATCH，从 v0.10.65 切＋cherry-pick a49ee128（QTW：彻底修 Kanripo □ 当真参校字，参校缺字判据收成 utils/gap.is_ref_missing，GAP_CHARS 加 □）、de82c9e2（seg_screen_run 缺列图计数键）。
> - **指纹变更：align_ref 起过期**（align_ref、context_decide、cell_state、group_decision、char_decide；作者原写 cell_state 起，实测 align_ref、context_decide 也变）。用 Kanripo 参校的册受影响要重跑；出过 v0.1 的册不重跑。底库仍 b40。
> - 不带 dev 上 roster 题名列重切（07cf5786 缺省开等，待两版式证据）。

- **PATCH（QTW 12-12，彻底修 Kanripo □ 当真参校字；动 seed_admit 依赖的 utils/gap、decide，cell_state／char_decide 起过期）**：参校缺字判据收成唯一入口 `utils/gap.is_ref_missing`（〓▣**□**、■ 等方块、缅甸文占位、私用区码）；`GAP_CHARS` 加 □，`is_gap("□")` 为真；`char_decide_reasons.ref_missing`、`align_ref._is_lacuna` 改走它；`decide._ref_placeholder_norm` 现在文本对位（`text_refs`）与坐标对位（`coord_refs`）都过，■／私用码→〓、缅甸文→▣。此前 12-11 修复只补了待审原因标签，seed_admit 放行通道（用 `is_gap`）仍把 □ 当真参校字。出过 v0.1 的册不重跑，走局部重跑或 relabel。

## [0.10.65] - 2026-12-12

> 发版说明（CV0）：PATCH，从 v0.10.64 切＋cherry-pick cd7a3386、43414f11（CV4：edge_pair_follow_ref 缺省开，修脉经刻形糓被 edge_pair 按字频放成穀）。
> - **改缺省把关（CV0）**：只在 follow_ref_variants 开（照录参校本）的书生效；脉经 2–6 册 edge_pair 48 格中 25 格改放整理本形（輙輒、癎癇、糓穀、荅答、癃𤸇等），AI 看图均＝整理本形（鼔鼓 1 格存疑挂待审）；史記写本、全唐文、殿本 0 变（离线复算）。
> - **指纹变更：cell_state 起过期**（cell_state、group_decision、char_decide）。出过 v0.1 的册不重跑；脉经已出 v0.1 的 4 格走人裁或局部重跑。底库仍 b40。
> - 不带 dev 上 07cf5786 roster_dense_refit（缺省开，待两版式证据）等 row_segment 改动。

- **PATCH（CV4 12-12）char_decide `edge_pair_follow_ref`（缺省开、不进参数 dump；seed_admit_lanes 改了，char_decide 起过期）**：照录参校本异体的书（`follow_ref_variants` 开），`edge_pair` 暂归一放整理本字、不按字频换成另一形；简体／新字体仍按字频。脉经 v0.10.61 重标后 3:46:12:12、4:9:1:3、4:56:6:11、4:66:10:8 刻形糓被放成穀（edge_pair 取高频形）。出过 v0.1 的册不重跑，要改正的格走裁定或局部重跑。脉经 2–6 册包复算 25 格 edge_pair 由字频形改整理本形，史記四册 0 格，全唐文／殿本 0 变。

## [0.10.64] - 2026-12-12

> 发版说明（CV0）：PATCH，从 dev ddf77ae2 切（QTW 要）。带 ddf77ae2（CV3 形近字组登记表：全唐文 ref_ocr_diff 区分对 玉玊 褎裦 謺曡 陁㢮 鶱騫 迴𮞉＋毌母 睢雎，重生 near_groups/v2）、99cb90b9（𠎝𠍴𠌤 三对 shape_pairs）、796708b0（cut_gate.edge_ink_min 旗 cell_edge_ink，缺省关）、19ab5734（cut-2d 登记三国志、後汉书金标）。
> - **指纹：对 v0.10.63 0 步变**；底库仍 b40。near_groups/v2 不进指纹，要用新区分对的册（如全唐文）glyph_near 起带 --force 重跑。

## [0.10.63] - 2026-12-11

> 发版说明（CV0）：PATCH，从 dev 895871c7 切（不带其后 99cb90b9 near_groups 全唐文三对，随下版）。
> - **夹注嵌套小注坐标（Sheldon 12-11）**：格号后子列路径可写 0–2 个字母（`6ba`＝外层左行里嵌套小注的右行），读序递归，人钉 manual_cells 可钉两层；自动切分不变。规矩见 `doc/design/夹注嵌套小注坐标.md`；配 guji-format char v0.7／cord v0.3、manager 随后 PATCH。代码等价：keben 冻结页 1–3 raw→cell_shrink 63 产物逐字节同，已登 code_equiv。
> - 8c67a776（QTW）：ref_missing 认 □（Kanripo 阙字占位），归 ref_lacuna。
> - 945b48f6／4368574c：char_decide、extractor 性能（逐位不变，code_equiv 已登）。
> - **指纹变更：只 char_decide 过期**（8c67a776 待审原因口径，计划内；出过 v0.1 的册不重跑）。底库仍 b40。

## [0.10.62] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.61 切＋cherry-pick db853bee＋ae6a5da4＋0a5bafc2（CV4：机器≠参校不盲二选一放行，`seed_admit.ref_diff_blind_hold` **缺省开**；参校本质量档 ref_quality_tier 缺省 very_high＝旧行为）、c3a76f26＋de7f7375（frame_detect 兜底收窄，缺省关，CV2 康熙 03 全 88 页登 code_equiv）。
> - **改缺省把关（CV0）**：两版式 decide small 前后对比——全唐文刻本两臂逐项相同（n=5354，human_leak 0）；史記写本关臂 #24646／开臂 #24645 质量指标逐项相同（n=2935，wrong_admit 0，human_leak 0）。殿本无金标未比。分级 L1（放行闸只收紧不放宽，已出 v0.1 的册不重跑）。
> - **指纹变更：glyph_analyzer 起过期**（glyph_analyzer、cell_state、group_decision、char_decide；release_gate 签名与缺省改变，计划内）。底库仍 b40。

- PATCH（12-10，CV4，Sheldon 令：全唐文「机器字≠参校字」金标回测经验推广全书）：①`seed_admit.ref_diff_blind_hold`（**缺省开**、缺省值不进参数 dump）：AI 放行闸（`ruling_release_gate`、`ctx_release_gate`）的 B 档遇「机器首选≠整理本字、不同义、不同组」时，AI 字只是二者之一＝盲二选一，不放、留人审（`release_gate_hold`，原因 ref_ocr_diff）；同组（形近字组、日曰己已巳千干）与同义异体不受影响。`groups.release_gate.release_gate／ctx_release_gate` 加 `diff_hold` 参数（缺省 False，manager 共用同签名不受影响）。②`seed_admit.ref_diff_hold_channels`（缺省空＝不动、不进 dump）：书级列出的放行通道在机器≠整理本且非同组时降回待审，doubt `ref_diff_hold`＋`replace_align`。说明与通道盘点见 `doc/4-定字/参校不同字放行规矩.md`。已出过 v0.1 的册不重跑。

## [0.10.61] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.60 切＋cherry-pick a09b2c43（CV4 L01 同字异码位折叠，`manager_api.variants_of`，配 manager 随后的 PATCH）、2968e00c＋8dab754a（end_rule_trim.ext_top 横带骑边／并集补认，缺省关）、18dbcde8＋e1c6fb34（CV3 字对关系表：榖穀 C→V、补 𬒳被 V、㸔看 V，重生 near_groups/v2）。**配底库 b40**：钉 b39 及更早的册先 `guji corpus pin` 改钉 b40。
> - **指纹变更：只 char_decide 过期**（L01 待审原因口径，计划内；出过 v0.1 的册不重跑，走重标）。ext_top 两笔晉書 02 九页 cell_shrink＋cut_gate 逐字节同，已登 code_equiv。用 pairkind 的册语料判过期（v0.1 不重跑）。
> - 不含 db853bee／ae6a5da4（待第二种版式用例）。

## [0.10.60] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.59 切＋cherry-pick dev 上 9 笔；**配底库 b39**（31f47a77 改了底库常量 NEVER_MATCH_FAMILIES）：钉 b38 的册在本版起跑会被拒，各执行线程先 `guji corpus pin` 改钉 b39。
> - **指纹变更：glyph_near 起过期**（glyph_near、align_ref、cell_state、group_decision、char_decide、decide_gate；13 对禁配＋待审原因校准，计划内）。出过 v0.1 的册不重跑，要见效的书走重标。cell_shrink、cut_gate 三个新开关缺省关，晉書 02 九页逐字节同，已登 code_equiv。
> - 带：31f47a77 形近字组手工否决新增 13 对（袷祫、户戶、褎裦等）；b2588826＋d98e8c2e＋3efa70b8 待审原因校准与 manager 同步（C01 stage_missing、P01 细分写 pending_reason_kind，ref_corpus 已撤；配 manager 含 593fa7f8 的版本）；0ac07ced＋0e15ec03 align_ref 页级补位（缺省关）；c81648d0 cut_gate.wide_pair_hold、7cffbf68 quality_hold_ring_min、a2327d79 end_rule_trim.ext_top（均缺省关）。
> - **不含** db853bee（ref_diff_blind_hold 缺省开，待第二种版式用例）及依赖它的 ae6a5da4。

- PATCH（12-11，Agent，Sheldon 令）：`char_decide_reasons` 与 manager 待审原因校准同步（见 guji-manager 0.7.x changelog 片段 pending-reason-calibrate-1211）：①刻例数读不到、带 lib_miss 的格落新码 C01 `stage_missing`（owner CV4，进 `FINAL_PENDING_REASONS`，detail `glyph_db:<参校字>`），不再落 lib_unrecognized；②并格判据收紧为宽高比 (1.6, 3.0] 且框高 ≥0.7×本页同类格中位数；③机器字＝参校字＝库首位且分 ≥0.95 的格不归 seg_defect；④lib_miss＋replace_align 的读坏格归 ref_ocr_diff；⑤evict_review 判为 X06 `evict_recheck`（owner CV3，cv 不写）。`ops/pending_reasons.json` 重新导出。会让 seed_admit 产物指纹变化（pending_reason 字段内容变），各书要重标才见效。

## [0.10.59] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.58 切＋cherry-pick CV3 53611513 与去读口兜底四笔；**不含** dev 上 31f47a77（改底库常量 NEVER_MATCH_FAMILIES，要出 b39，另发）、db853bee（ref_diff_blind_hold 缺省开，待两版式用例）、ae6a5da4、align_ref 页级补位。配 manager 含去读口兜底（GM2 gm2/drop-level-fallback-1211）的版本，中心库 events.level 同日迁移。
> - **指纹：对 v0.10.58 0 步变**（char_decide_reasons、feedback.events 已登 code_equiv，晉書 02 九页逐字节同）；底库仍 b38。
- PATCH（CV3）：预检——字形库真源有刻例而 glyph.db 缺失／0 字节／无刻例时拒跑；收尾读不到库时打日志。
- PATCH（GM2 方案，CV0）：**去读口兜底**：`event_level` 对没写 `payload.level` 的事件不再按 actor 推人裁，只有人授意批表算 human，其余 None；note 三类在认 level 之后给 None。中心库只读核 0 行变（缺 level 而算 human 的 236 条全在批表）。测试夹具用 `tests/helpers.make_event_h` 补 level。

## [0.10.58] - 2026-12-10

> 发版说明（CV0）：PATCH，从 dev 切，QTW／GM2 要（待审原因标签修正）。配 manager 含 287a0fa（R04）的 PATCH。
> - **指纹变更：只 char_decide 起过期**（char_decide_reasons 是它的 code_dep）；重算只改待审原因标签（pending_reason／detail），不改放行与录文。各书从 char_decide 起重标由 GM2 安排；出过 v0.1 的册是否重标按 GM2／Book 口径。
- PATCH（QTW 12-10）：收尾待审原因对齐 manager T27：并格（宽高比>1.6）先判 seg_defect，符号格先于碎片判，align none_cols 列算无参照；库刻例数读不到时不再标 lib_missing（改 lib_unrecognized），真 0 例才 lib_missing。
- PATCH（Sheldon 12-10 同意）：待审原因副本加 R04 `ref_none_solo`（无参校本·单证据），收尾直接写。

## [0.10.57] - 2026-12-10

> 发版说明（CV0）：PATCH，从 dev 切；指纹对 v0.10.56 0 步变（c3c0246d 已登 code_equiv）。各书不用升，用 `row_segment.jiazhu_pair_wide_aspect` 的书（全唐文）升。
- PATCH（CV2）：`jiazhu_pair_wide_aspect` 拆并排两字时，中缝须几乎全白，笔画相连的宽单字不拆（QTW 115:62:7「遺」误拆）；缺省关逐字节不变。
- PATCH（殿本）：uid_cover 认册看 target.book／key、payload.cell、文件名册号（别册裁定不再拦本册）。

## [0.10.56] - 2026-12-10

> 发版说明（CV0）：PATCH，从 dev bfe82e2e 切（含 v0.10.55 补丁线合回的内容）。配底库 b38、manager 当前 dev。
> - **指纹变更：只 cut_gate 起过期**（新旗 cell_end_frame、cell_aspect_ring、cell_wide_pair 进产物）；其余改动全是缺省关的开关，column_geometry、row_segment、cell_shrink、char_decide 在晉書 02 九页对 v0.10.54 逐字节同，已登记 code_equiv。出过 v0.1 的册只标过期，不重跑。

- PATCH（12-10，CV2，QTW 夹注并格）：`row_segment.jiazhu_pair_wide_aspect`（缺省关、不进 dump）＋cut_gate 新旗 `cell_aspect_ring`／`cell_wide_pair`（只打旗，随 cut_gate 一起过期）。
- PATCH（12-10，CV2）：`cell_shrink.frame_detect`（缺省关）整列找八角书名框／圈并抹线，开时 char_index 每格多可选 `in_frame`；只殿本书层开。
- PATCH（12-10，QTW／Book T31）：`seed_admit.hold_keep_ref_agree`（缺省 0 关）：机器＝参校且库首位字＝放行字、cov ≥ 阈值的格，字框外来墨闸不降回待审；撤库闸的同类豁免拆成独立开关（Sheldon 11-09 撤库重审规矩，开前要他点头）。
- PATCH（12-10，CV3 GUJI-784 T14）：符号自动放行缺省名单改由 `config/symbol_admit.tsv` 派生，缺省值逐字相同。
- **指纹变更（cut_gate 起过期，flag 只记不拦；CV2 12-10，Sheldon 看到全唐文 054 册 p171／p178 夹注列尾「一」框带着下版框线）**：出口闸新格旗 `cell_end_frame`（`cut_gate.end_frame_rows`，缺省 1＝开，写 0 关，缺省值不进参数 dump）：列首格上沿／尾格下沿，框里从列端边连进来的版框线 ≥1 行记旗＋`cells_foreign[].end_rows`，量法抽成 `seg.end_rule.end_frame_rows`，与 `cut-tb-frame` 尺子、`cell_shrink.end_rule_trim` 同一把（`cut-tb-frame` 数不变）。为什么：原有规则旗（cell_frame_ink／cell_frame_line）看框外的墨与穿出框两边的横线，在 054 册 cv0.9.4 旧包的 278 个带框列端格上只抓到 109（39%），夹注半格宽的框尤其漏；新旗在同一批上抓到 277。**这不是修切分**：带框的字框要靠 `end_rule_trim`（v0.10.32 起缺省开）重切才掉；书层钉在 cv 0.9.4／0.10.15 的册（全唐文 031–060、121–248）没有它。
- **新参数 `cut_gate.end_frame_hold_rows`（缺省 0＝关，不进参数 dump；CV2 12-10，CV0 同意全唐文书层试用）**：开了（如写 1）则带 `cell_end_frame` 且框线行数 ≥ 该值的列端格，char_decide 降回待审（`seg_defect`，细分 `frame_residue`，人裁格不动），与 `foreign_hold_nb` 同一条 hold 路；缺省关逐字节不变，已登记 code_equiv（cut_gate、seed_admit_cell_state，全唐文 054 八页）。书层只写 QTW、1–2 周后核查准（<0.8 撤）。
- PATCH（12-10，CV0，Book T24）：**配置组层可写 `codepoints:`**（几部书共用的码位归一，如汉书组 别→別、晩→晚、屛→屏、巻→卷）；垫在书级码位最底下：组 < `config/codepoints.yaml` < 基础配置 < 册 yaml < 运行覆盖，逐条覆盖。组里没写时逐位不变，0 步指纹变（L0）。
- PATCH（12-10，CV0，CV1 复盘要）：bench 预设组 `@layout-change`（第一步产物变更护栏：版面各 bench＋`cut-2d`、`cut-gate`＋新 bench `layout-dianben-sha` 殿本 border_detect 与 main 包逐字节同）；`guji bench run @layout-change --book <书> --job`。只动 eval，不动步骤指纹。
- **3d 读每列 manifest 的 `quality_keep`**（CV2 144dee0 起 cut_gate 记；旧产物无此键回落 `cellq_keep`）；指纹已登记 code_equiv，不过期（CV3）

## [0.10.52] - 2026-12-09

> 发版说明（CV0）：PATCH，从 v0.10.51 切，只 cherry-pick dev aa76c1aa（#2793）；**不含** dev 0137c995（col_kind 兜底，作者写明随下一个本来就让 column_geometry 过期的版本带）。配底库 b38、manager ≥0.7.108。
> - **指纹变更：只 cell_traits 一步过期**（L1：3d 是旁路产物，定字链不读它）。出过 v0.1 的册显示过期、不重跑；之后各书 process 时格子带上 cell-trait（Sheldon 12-09 要）。
> - 3d `cell_traits` 缺省全开（CV3）：`enabled`、`cellq`、`p_map` 缺省 true，`p_bands` 缺省 gold-random v1 分带表，`cellq_keep` 0.3。关＝书配置 `cell_traits.enabled: false`。
> - 没装 torch 或书里没开 `cut_gate.cell_quality` 时不拒跑：cellq 路记「未评」，回落 3d 自己的分。
> - 用例：刻本 晉書第 2 册 9 页每页 0.3–1.5 s（CV0），刻本夹具 3 页每页 0.06–0.09 s（CV3）；写本真书云端无产物未跑，沿用 11-30 基线（亮灯 0.4–2.2%），有产物的线跑 read-3d-vol 有异常 CV3 回退缺省。

- MINOR 倾向（指纹变更：cell_traits 起过期（check_fp_change 只此一步）；缺省改动，Sheldon 12-09 定，CV3）：3d `cell_traits` 缺省开（`enabled`、`cellq`、`p_map` 缺省 true，`p_bands` 缺省＝gold-random v1 分带表，`cellq_keep` 缺省 0.3 与 `cut_gate.quality_keep` 一致）。后面各书跑 process 时每格带 `cell_traits`（cut／border／residue／stain／merged／blank 原始分，已开 cut_gate `cell_quality` 的书另有 `split`／`foreign` 与 `defect`／`foreign` 的整册口径 p）。出过 v0.1 的册显示过期，不重跑。关＝书配置 `cell_traits.enabled: false`。
- **指纹变更（cut_gate 起过期；CV2 2026-12-09，Sheldon 令「设置全面打开，格子尽量多带 cell-trait」，CV3 要）**：出口闸字框质量打分缺省开。`cut_gate.cell_quality` 缺省 `cellq_v2`、`seam_mask` 缺省开、`quality_keep` 缺省 0.3→0.05（3d 才有整册口径的 p：<0.05 与 0.05–0.3 分得开）；每列 manifest 新键 `quality_keep`（打分时的值，有 `quality_model` 才落，3d 读它免两处配置对不上）。**不多拦格**：配置没写 `cell_quality`（用缺省）且没写 `quality_hold_cell` 时，拦截档缺省 0＝只打分不拦；配置显式写了 `cell_quality` 的书（文渊阁组、史記、脉经 2 等）`quality_hold_cell` 仍缺省 0.9，拦截行为同前。要关打分写 `cut_gate: {cell_quality: ""}`。`quality_sum` 仍只加 ≥0.3 的格。开着要 torch 与 `cellq_v2` 权重（`guji model fetch`），缺了整页失败（preflight 会拒跑，旧书需 `--allow-missing-deps` 才放行）。出过 v0.1 的册只标过期，不重跑。

## [0.10.51] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev cce399ef 切。配底库 b38、manager ≥0.7.108。
> - **指纹变更：cell_state、group_decision、char_decide 起过期**（seed_admit 参数缺省变）。**各书 seed_admit 参数变→显示过期，不重跑、不 rerun --stale**；出过 v0.1 的册照旧不重跑。
> - `seed_admit.symbol_shape` 缺省开 ○（CV3，GUJI-784，Sheldon 12-09 定）：粗圈放宽＋方圆判据，**只放 ○，其他符号仍送审；通道闸不变**。
>   端到端（缺省前后同参数 decide-bench，CV4 跑）：史記（写本，small 2935，#23330／#23337）、全唐文（刻本，small 5354＋qtw-new 264）outcomes 全同，wrong_admit 0、human_leak 0、翻转 0；影子数据 史記 358／汉书 2455／脉经 1373／全唐文 2117 真字口囗回日曰四判圈 0。脉经、殿本 01 补测由 CV4 跟，有异常走下个 PATCH 回退。材料 ai-team domain/CV/CV3/符号放行通用化-2026-12-09/现状盘点-v0.md 十八节。

## [0.10.50] - 2026-12-09

> 发版说明（CV0）：PATCH，从 v0.10.49 切，只 cherry-pick dev 4a4fae69；**不含** dev 9f6d732c（seed_admit 符号放行缺省开，等两版式端到端用例齐了另发）。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.49 0 步变**（缺省关时逐字节同；CV0 在晉書第 2 册 9 页补证 char_decide）。没开 quality_hold_alt 的书不用升。
> - `cut_gate.quality_hold_alt` 修回归（CV2）：选列时不压备选 hold，选定备选列后再补压。开了的书（wenyuange@13／@14）升这版后重跑。

## [0.10.49] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev b6d4947b 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.48 0 步变**（code_equiv 已登；row_segment 由 CV0 在晉書第 2 册 9 页补证）。**各书不用升。**
> - 新开关 `border_detect.snap_revert_straight`（KX，缺省关）：重定位候选几乎就是直线却被压线护栏拒掉时整条改用直线。
> - `cell_shrink.scratch_empty` 判据校准（CV2，缺省关）：半格只记细长竖条、整格只记撑满整格的扁条，一／二／○ 不再误记空（KX 报 47 格）。
> - `row_segment.thin_strip_fix` 开着时 `thin_strip_rev` 进参数 dump（CV2），以后改细条判据只让开了的书过期。

## [0.10.48] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev 96ca4753 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.47 0 步变**（缺省关，code_equiv 已登：汉书 01 10 页逐字节同）。**各书不用升。**
> - 新开关 `row_segment.thin_strip_fix`（CV2）：笔画分离字（二、三）被切出的细条挪格线并回。
> - 新开关 `cut_gate.jiazhu_lone_roster`（CV2）：雙行小注名单被切成单格时提示。均为汉书 01 书线报的切错。
> - big_head v8（KX）：短字头下方紧贴居中点群时并入（三点字头不劈半）；只开了 big_head 的康熙过期。

## [0.10.47] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev 125529db 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.46 0 步变**（缺省关，code_equiv 已登：史記 42＋汉书 02 逐字节同）。**各书不用升。**
> - 新开关 `cell_shrink.partition_head_keep`（CV2，缺省关）；`scratch_empty` 扩到整格细墨格（书名框上沿，殿本第3册 37:2）。殿本书层开后由 KX 跑第3册 A/B。

## [0.10.46] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev 71a629d5 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.45 0 步变**（两开关都缺省关，code_equiv 已登：史記 42＋汉书 02 逐字节同）。**各书不用升。**
> - 新开关 `cell_shrink.scratch_empty`（CV2，KX 报）：夹注半格细划痕记空；缺省关，殿本／康熙书层开。
> - 新开关 `cell_shrink.rebinarize`（CV2）：2e 读二值列图，缺省关。

## [0.10.45] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev b826896f 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.44 0 步变**（新开关都缺省关，已登 code_equiv；CV0 另在晉書第 2 册 9 页复核 char_decide 逐字节同）。**各书不用升。**
> - 新开关 `cut_gate.quality_hold_alt`（CV2，后汉书要）：备选切法列按备选框量质量分并拦，补后汉书 18 格里 8 格备选列漏拦；进组前由 CV2／WYG 先量 4 册备选列误报，按规矩带两版式用例再定。
> - `symbol_shape`（CV3，GUJI-784）：round_max 开时放宽粗圈只给闭合圈，断口弧仍按严格口径。
> - `cell_traits.p_bands` 分带校准表（缺省空，#2792）。

- PATCH（指纹 0 变，已登记 code_equiv；CV3 12-09）：3d `cell_traits.p_bands`（缺省空）——开 `p_map`＋`cellq` 时按分带表给 `defect`／`foreign` 写整册口径的 p（gold-random v1），`evidence.calibrated_keys`／`p_src`；缺省产物逐字节不变。
## [0.10.44] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev dade3a49 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.43 0 步变**（三条新开关都缺省关、已登 code_equiv：cell_shrink、char_decide 在晉書第 2 册 9 页逐字节同，align_ref 在全上古文 001／004 逐字节同）。**各书不用升。**
> - `cell_shrink.inner_frame_clip_pad`（CV2）：外扩只裁 padding、不裁压线笔画墨；CV2 建议之后 wenyuange 组开（改组配置另按规矩带两版式端到端用例）。
> - 新开关 `align_ref.anchor_neighbor`（CV4，SGW 要）：未锚定页借邻页外推，按书开；报告 ai-team domain/CV/A24/anchor-neighbor-1209/。
> - `seed_admit.symbol_shape_round_max`（CV3，GUJI-784）：方圆判据，方形口不当圈。

## [0.10.43] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev 85b0eb54 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.42 0 步变**（border_detect 改动已登 code_equiv：全上古文 001 8 页、晉書第 2 册 9 页 grid_pitch_auto 关时逐字节同）。big_head v7 只改 seg/big_head.py，只让开了 big_head 的康熙字典过期。**各书不用升。**
> - big_head v7（KX）：中缝两半大字（丽、門）、斜笔大字（乀）、带点大字（亠）。
> - 新开关（缺省关）：`border_detect.grid_pitch_auto`——网格模式按页实测列距，col_pitch 当先验（CV2）。

## [0.10.42] - 2026-12-09

> 发版说明（CV0，SGW 要）：PATCH，从 dev a093ea29 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.41 0 步变**（border_detect 代码改动已登 code_equiv：全上古文 001 8 页、晉書第 2 册 9 页 grid_text_fit 关时逐字节同）。**各书不用升**；全上古文按书层开 grid_text_fit 重跑。
> - 新开关（缺省关）：`border_detect.grid_text_fit`——无界行页格网开口段按文字投影谷重拟（CV2，SGW 全上古文）。
> - 其它：职名页判据跨书量表文档。

## [0.10.41] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev d7deeb36 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.40 0 步变**（row_segment 代码改动已登 code_equiv，晉書第 2 册 9 页 big_head 关时逐字节同）。只有开了 `row_segment.big_head` 的书（康熙字典）因 `BIG_HEAD_REV` 5→6 从 row_segment 起过期。**其他各书不用升。**
> - big_head v6：字头大字末笔长钩被认成 jiazhu_solo 时也并进大字（康熙 v03 p21「丏」等 7 列）。

- PATCH（`big_head` 开着的书；BIG_HEAD_REV 5→6，只让开了 `row_segment.big_head` 的书判过期；KX 12-09）：字头大字最下一笔（长竖钩）伸进下一格、被认成單行小注 `jiazhu_solo`（只占半宽）时，不并进大字，大字被切成上下两个框（sheldon 看整页发现，康熙字典 v03 p21 第 1 列「丏」）。现在 `_merge_big_heads` 把与大字区间重叠的 `jiazhu_solo` 格也算可并格。康熙字典 v03 整册 88 页只有 7 列（18/2、21/1、30/6、41/5、42/2、45/8、59/7）变，都是大字复原成一框、没有别处变动。

## [0.10.40] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev 8ef77fb0 切。配底库 b38（不变）、manager ≥0.7.108。
> - **指纹变更（3 步，check_fp_change 对 v0.10.39）**：char_decide、cell_state、group_decision 起过期——#2782 圈号○按符号放行（symbol_ref_blank／_from）改**缺省开**，所有书默认放（Sheldon 12-08）。出过 v0.1 的册显示过期属正常，不重跑。
> - **不过期**（code_equiv 已登，按书真实配置两本以上逐字节同）：cell_shrink（#2770 #2784 frame_strip 抹灰边、断开框，缺省关；殿本 01、全唐文 031、晉書 02）、row_segment（#2785 jiazhu_seam_snap，缺省关；康熙 v03 88 页、晉書 02）、cell_traits（#2767 #2789 cellq／p_map，缺省关；#2790）、glyph_match（#2764 整库嵌入盘缓存，冷启动全唐文 124 s→0.5 s）、column_warp（#2780 rebinarize，缺省关）。
> - **性能**：#2764 3a 嵌入盘缓存；#2777 读人裁每页 1.7→0.3 s；#2778 cut_gate、context_rank、glyph_near 按页并行；#2779 context_rank 拼批前向；#2776 decide-bench 起跑预检。
> - 新开关（缺省关）：`row_segment.jiazhu_seam_snap`、`column_warp.rebinarize`（KX 康熙字典书层开）。
> - 其它：#2667 page-type-special bench、#2771 seg_screen、#2772 premerge_check、#2773 switch_audit、#2774、#2775、#2781、#2783、#2786–#2788 拆分收尾第四批等（以 git log 为准）。
> - 规矩：12-08 起 cv、manager 不开 PR，直接 commit 推 dev（Sheldon）。

- PATCH（缺省关、指纹 0 变，code_equiv 登记；KX 12-09）：`row_segment.jiazhu_seam_snap`（缺省 0＝关）——夹注段里量不出缝、补进段的格（分类器 second_opinion／段端收编取墨中点缝）缝吸到上下 ±3 格量到的缝中位数（`jiazhu_split.snap_seams`）。康熙字典 v03：右行已空、左行一个字的格被中点缝劈成两半（速审 41 格）；34 页开 0.1 变 66 格，35 个人标错格全复原。同一开关下，段端紧挨着、两小字中间夹着书名框竖边量不出缝的格也并进段（`jiazhu_split.rule_split_cells`，13:5:1「丁｜子」）。
- PATCH（只加文档，指纹 0 变；12-09）：新增 `doc/参考/待删模块清单.md`：已搬 guji-manager、cv 里等下个 MINOR 再删的模块、删时要一并处理的测试与脚本。
- PATCH（只标注与 manager_api 改名单，指纹 0 变；12-09）：拆分收尾第四批——`feedback/llm_queue`（待裁清单）、`feedback/vis_queue`（看图待判）、`feedback/cell_image`（按格号取格图）在 guji-manager 有了自带一份（manager #2176），cv 这三份头部标注「下个 MINOR 删」；`manager_api` 删 `crop_cell`、`to_tl_box`、`llm_questions_of_page` 三个旧名，补 manager 搬走的代码仍要用的 cv 内部名字。
- PATCH（新增公开入口，不在任何 Step `code_deps` 里，指纹 0 变；12-09）：新模块 `ops/vis_ask.py`（`patch_for_ask`）：第三步 `glyph_vis` 离线 ask 取字块图的公开口，给 guji-manager 的看图待判队列用（它搬走 `feedback/vis_queue` 后不再碰 Step 私有名 `GlyphVisStep._patch`）。
- 新增（纯评测，不动 Step 与指纹；GM2 12-05 代 CV1）：原生 bench `page-type-special`（写本特殊版式页：表页／目录职名页召回＋未点名页判特殊页数），`eval/benches/layout.py`，复用 #2616 `detectors/special_page`；金标 dataset `page-type-silver/hanshu`（银标）；bench登记表加一行。
- PATCH（同步副本；GM2 12-09）：待审原因副本 `ops/pending_reasons.json` 补 manager #2174 新加的 `symbol_cell`（L06 符号格，owner GM2，不归第四步写），修 `test_pending_reason_enum` 对账红（各 PR 的 cv-tests 都红）。

- PATCH（指纹变更：cell_traits 起过期；3d 缺省关、没有书开着，实际无册受影响；CV3 12-08，#2767）：3d `cell_traits` 加缺省关的 `cellq`（cut／merged／split 取出口闸 cellq 头分，读 `row_segment_gate_manifest`；`cellq_keep`；证据 `evidence.cellq.state`＝scored／below_keep／unrated；新键 `split`）与 `p_map`（每格 `evidence.p_map`，校准前＝原始分，`calibrated=False`）；只在开时进参数指纹，新增可选字段、旧产物读回不变。

- PATCH（纯工具，指纹 0 变；CV0 12-08 优化清单第 4 项）：`scripts/switch_audit.py` 开关×册生效审计（只读），版本号规矩加「改缺省的版本切 rc 前对大书跑一次」。
- PATCH（纯工具，指纹 0 变；CV0 12-08 优化清单）：`scripts/premerge_check.py`——合 PR 前一条命令跑齐依赖、目标分支、指纹变化、守卫、全套，输出可贴 PR；PR 模板加一项。

## [0.10.39] - 2026-12-08

> 发版说明（KX，CV0 同意）：PATCH，从 dev fa430a10 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹：对 v0.10.38 0 步变**（#2753 新加 code_dep seg.frame_strip 走 SPLITS 合回，#2754、#2755 已登 code_equiv；殿本康熙字典第 3 册 29 页、晉書第 2 册 9 页 cell_shrink 逐字节同）。**各书不用升**，这版只为康熙字典第 3 册。
> - 新增缺省关开关（只康熙字典殿本开）：`cell_shrink.frame_strip`（#2753，CV2，字块里与字分离的圆圈、八角／圆角框片剥除）、`cell_shrink.bracket_vline_cut`（#2754，KX，书名框长竖边切格前抹白）。
> - 其它：#2756 special_page 加 classify_zhiming 职名页判据（page_features 加 gap 键，旧键不变，不进指纹，CV1）；#2749 #2752 #2757–#2763 #2765 #2766 等（注释、登记、预检、守卫、工具；以 git log 为准）。

- PATCH（指纹对 v0.10.38 不变；KX 12-08，CV0 定）：cell_shrink 新加的 code_dep `seg.frame_strip`（#2753）走 `code_equiv.SPLITS` 合回（同键旧项 94585c＋patch_clean 早已合不上，换掉并留注释），code_deps 去掉重复的 frame_strip，ENTRIES 登 cell_shrink 对 v0.10.38 逐字节同（殿本康熙字典第 3 册 29 页）。
- PATCH（缺省输出不变；CV2 12-08）：`cell_shrink.frame_strip` 书层开关（缺省关）——字块里与字分离的圆圈、八角／圆角框片剥除（`seg.frame_strip`），保护囗、門外框；康熙字典殿本开。

- PATCH（纯测试，指纹 0 变；CV0 12-08）：守卫 `tests/guards/test_param_code_hash_pins.py` 钉死 `clustering/sim_cnn.py` 的代码哈希——它不在 code_deps、却经 `sim_fingerprint` 直接进 glyph_match 参数指纹，改了让开 sim_model 的书整书过期而 check_fp_change／code_equiv 都查不出（#2764 险些合入）。
- PATCH（纯工具，指纹 0 变；CV0 12-08 优化清单第 6 项）：`scripts/code_equiv.py check` 在设了 `GUJI_CORPUS_DRIFT` 的环境里拒出登记证据（#2715 曾被打回），并提醒先 `guji db pull` 用册当前 yaml（#2659 用升钉前旧 yaml）。
- PATCH（指纹 0 变；CV0 12-08 优化清单第 5、9 项）：`guji pipeline／step` 预检——`GUJI_GLYPH_DB` 显式指向不存在的文件且要跑 glyph_match／char_decide 时拒跑（沙箱空库放行 0，`GUJI_ALLOW_MISSING_GLYPH_DB=1` 放行）；`--params` 整段替换字典字段时在 stderr 点名被丢的下层子键（行为不变）。
- PATCH（缺省输出不变；KX 12-08）：`cell_shrink.bracket_vline_cut` 书层开关（缺省关、不进参数 dump）——书名框〔廣韻〕的细长竖边（≥1.3 格高）切格前在条带上抹白（`extractor.bracket_vline_mask`）。KX 第 3 册字块外缘带竖线 4318→2240 格，8 格被竖线劈开的字复原为整字。cell_shrink／extractor 改动已登记代码等价（关时逐字节同）。

## [0.10.38] - 2026-12-08

> 发版说明（CV0）：PATCH，从 dev e320745b 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹：对 v0.10.37 0 步变**（#2743 的 row_segment 改动、#2748 均已登 code_equiv，CV4 复核）。用 v0.10.36／v0.10.37 出的产物照样有效。
> - **#2743 row_segment**：列窗口越出列图宽、段底越界不再报错（只修会崩的路径，正常页逐字节同）。
> - **#2745＋#2748 row_segment 并行内存预算**：单 worker 登记 4.0→1.5 GB（16GB／4 核机从 2 进程提到 3 进程左右）；取值顺序 书层 `params.row_segment.mem_gb`（path_params，不进指纹）＞环境变量 `GUJI_PARALLEL_MEM_GB_ROW_SEGMENT`／`GUJI_PARALLEL_MEM_GB`＞缺省 1.5。**大页书（全唐文约 4 GB）请在书层写 `params.row_segment.mem_gb: 4` 并登进开关登记表**，否则可能 OOM。
> - 其它：#2741、#2746 拆分收尾第二、三批（只标注与 manager_api 改名单）；#2744 权限规则。

- PATCH（只标注与 manager_api 改名单，指纹 0 变；12-08）：拆分收尾第三批——`clustering/audit`、`glyph_ledger`、`glyph_selfcheck` 在 guji-manager 有了自带一份（manager #2141），cv 这三份头部标注「下个 MINOR 删」；`manager_api` 删 `crosscheck`、`clustering_glyph_selfcheck`、`evict_shadow_duplicates`、`label_mismatches`、`repair_glyph_heads`、`semantic_disagreements`、`library_summary`、`connect_ro`、`edition_problems`、`evict_instance`、`V1_TWIN_COV`、`v1_twin_ids` 十二个旧名，补 manager 搬走的代码仍要用的十几个 cv 内部名字。
- PATCH（只标注与 manager_api 改名单，指纹 0 变；12-08）：拆分收尾第二批——`clustering/ids_lookup`、`clustering/variant_sources`（含联网取字统网的 `ZiCache`）、`utils/bootstrap` 在 guji-manager 有了自带一份（manager #2136），cv 这三份头部标注「下个 MINOR 删」；`manager_api` 删 `ZiCache`、`family_pool`、`encoded_match`、`has_products`、`ensure_products` 五个旧名，补 `ids_struct_load_table`、`ids_struct_tokenize`、`HanziDB` 三个 manager 搬走的代码仍要用的名字。

## [0.10.37] - 2026-12-07

> 发版说明（KX，CV0 同意）：PATCH，从 dev af096153 切。配底库 b38（不变，check_base_corpus 通过）、manager ≥0.7.98。
> - **指纹变更（1 步，check_fp_change 对 v0.10.36）**：cell_shrink 起过期——只影响开着 `manual_ink_fit`（有人钉收墨格）的册（#2732，`MANUAL_INK_FIT_REV` 2→3）；其余册不过期。
> - 新增缺省关开关：`border_detect.grid_half_rules`（#2739）、`row_segment.big_head` v5（#2738），暂只给康熙字典开，别的书暂不准开（需按版式 A/B）。
> - #2725：自由字体与 daizhige 语料已出 git，按 sha 从 R2 取回（起跑／测试前自动 fetch，需读令牌 `GUJI_DATA_TOKEN`）。
- PATCH（缺省输出不变；KX 12-07）：网格模式加书级开关 `border_detect.grid_half_rules`（缺省关、不进参数 dump）——每列正中还有一条细界行的书（康熙字典殿本）选版框对按半列距数支持、两端只取细线，修整页列线错位（版心字条当一列，v03 约 1/10 页、v20 约 1/4 页）。KX v03 金标大列边对上率 92.0%→99.6%。
- **PATCH（指纹变更：cut_gate 起；只多字段、判断不变，缺省口径不变；CV2 12-07，CV3 3d cell_traits 复用头分）**：出口闸字框质量模型加三处加性输出——①参数 `cut_gate.quality_keep`（缺省 0.3＝历来口径，缺省不进参数 dump；调低如 0.05 多记低分格进 `cells_quality`，旗、拦截、`quality_sum` 不变）；②每列 `quality_model`（`<models 目录名>:<权重 sha 前 8 位>`，仅开着 `cell_quality` 时落盘）：有它而 `cells_quality` 没有某格＝四头分都低于 quality_keep；③每列 `quality_skipped`（没打分的人钉格 `{slot, sub}`，空不落盘）＝「未评」。`cell_quality` 关着的书产物逐字节不变；开着的书（文渊阁组）因多 `quality_model` 起过期（出过 v0.1 的册只标过期不重跑）。
- PATCH（只加守卫、正常页逐字节同，code_equiv 已登记 row_segment／cell_shrink；CV2 12-07，WYG 汉书 01 p61）：整列人钉按列图几何换算后格中心落在列图之外（改 `vline_overrides` 致列号左移，钉子仍按旧列号存）→ row_segment 抛 `ManualPinOffWindow` 拒切；cell_shrink 字框反框（x1<x0／y1<y0）抛 ValueError，不再把 [200,271,195,400] 这种框交下游。
- PATCH（缺省输出不变；KX 12-07）：字头大字 `big_head` v5（`BIG_HEAD_REV` 4→5，只影响开了 `params.row_segment.big_head` 的书）——`pair_runs` 兜底对短窗口放宽：收跨中缝的瘦高字（丨亅乀）与一头整宽空白、字整个落在一格里的字头（一二亠云）；拦版框线、偏心墨、多行小注。KX 金标 v03（454 格）对 361→372，召回 79.5%→81.9%，准 92.3%→91.6%。row_segment 改动已登记代码等价（big_head 关时逐字节同）。
- **PATCH（指纹变更：cell_shrink 起，仅开着 `manual_ink_fit` 的书；CV2 12-07，MJ 脉经 6:31:2:20、3:43:5:20）**：人钉收墨格（`_roster_crops` 的 `manual_ink_fit` 路径）产物 `bbox_page`／宽高改取**贴墨框**（外扩 padding 之前），不再含 padding；字块 `char_patch` 仍带 padding、框外抹白、一字节不变。原来外扩框会把钉框外的版框黑带框进 `bbox_page`，cv 内按 bbox_page 回原图裁的（`glyph_near` raw、标注页／待审出图、网站红框）随之带入。`MANUAL_INK_FIT_REV` 2→3（只让开了的书过期）。未开的书／非人钉格逐字节不变。
- PATCH（只改文档，不进指纹；CV2 12-07）：开关登记表更正——`cut_gate.foreign_hold_nb: 0.3` 不是可删的缺省（cv 缺省 0.0），史記书层要保留；文渊阁组 wenyuange 已发注释更正版。
- PATCH（只改文档，不进指纹；CV2 12-07）：开关登记表 `cut_gate.cell_quality` 行记文渊阁组 wenyuange@9（中心库已发）：组层开 `cell_quality: cellq_v2`、`seam_mask`、`quality_hold_cell: 0`，只打旗不拦。

- **PATCH（缺省关、不改指纹；GM1，KX 金标召回反馈）**：`seg/big_head.pair_runs` 兜底：探测漏掉的笔画少、不横跨中缝的字头（乚、丿、一、二、亥…），在连着的整宽 char 格里按「跨中缝墨块宽≥窗宽 40%、高/宽≤1.6、总高≤2.5 格」DP 配对并格。`BIG_HEAD_REV` 升 4。康熙字典 v03 对 KX 私有金标（本地评，不入库）：召回 70%→81%，精度 91%→85%（金标自身漏标的真头会算误）。
- **PATCH（缺省关、不改指纹；GM1，KX 抽样 4 个错）**：`seg/big_head.detect_heads` 再收紧：①段两头紧挨着的居中单行小字（大字下的「古」「文」）按白缝（≥4 行全白）切块、窄块（中间 70% 里字身宽 <50% 窗宽）去掉，整段都是窄块的整段丢；②高/宽 >1.6（上下叠的小字、整页小字的括线框页）丢。`BIG_HEAD_REV` 升 3。康熙字典 v03 整册并 344 个（原型 392；v2 为 372，多出的主要是居中小注与 60 页小字框误并），随机抽 60 个看图 59 个对（错的是「禮／冬」）。
- **PATCH（缺省关、不改指纹；GM1，KX 整册对账反馈）**：`row_segment.big_head` 改法：v1「两两配对相邻整宽格」在康熙字典 v03 整册并 498 个、抽 50 对 38（把两行小注、印章空格并成大字，字头不落格网时框偏半格），改成先整列探测大字（笔画横跨中缝、去书名括线、去居中小字，KX 原型 `head_detect_cc`）再对到格，新格上下沿按墨定、被压到的邻格让位。整册 v03 并 372 个（原型 392），随机抽 50 个看图 49 个对。`big_head_max_rows` 缺省 2.2（指连通块高上限）、`big_head_min_w` 缺省 0.55；`BIG_HEAD_REV` 升 2（只让开了的册判过期）；`eval/seg_screen` 并格豁免不变。
- **PATCH（缺省关、不改指纹；GM1，KX 康熙字典需求，sheldon 12-07 定本线自主做）**：切分支持字典字头大字——新原语 `seg/big_head`（相邻两个整宽 char 格并起来墨占满窗宽、高宽比近方、总高 ≤ 2.5 格高、墨跨过中间格线时并成一格），`row_segment.big_head` 书级开关（缺省关，不进参数哈希；`big_head_max_rows`、`big_head_min_w` 两个阈值）。并出的格 kind=char、格号取上一格、格旗 `big_head`、列旗 `big_head+N`，cell_shrink 把旗带到字块；`eval/seg_screen.odd_cell_heights` 对带旗的格不报并格、不进中位。code_equiv 已登 row_segment、cell_shrink（康熙字典 03 册 5 页逐字节同）。样页：988mhdsvsz 册 03 p50（8 个字头大字）、p80（17 个）叠图全并对，cut_gate 全过。
- **PATCH（不改指纹；拆分收尾第一批，用户 12-07 批准）**：`manager_api` 删 16 个 guji-manager／console 都不用的名字（`ADMIT_KIND`、`ADMIT_STEPS`、`LEGACY_ADMIT_STEP`、`NEW_ADMIT_STEP`、`PACK_DIR`、`RefProfile`、`book_groups`、`core_lib_pins`、`crop_cell_by_key`、`key_of_u`、`load_reference_profile`、`read_final`、`ref_profile_lint`、`same_admit_step`、`seed_admit_clf_ctx`、`wenyi_mixed_pairs_for`；底下的模块与函数都还在，旧 manager 经兜底表照样取得到），删 `tests/core/test_ref_profile.py`、`tests/groups/test_near_wenyi.py` 里对应断言；新登记 `patch_key`、`anchor_resolved`、`utils_daizhige`、`utils_ji_yi_si_clf`、`utils_near_form_ctx`、`utils_rr_clf`（manager 自带的搬家模块要用）。只有 manager 用的 `utils/radicals`、`feedback/decide_events`、`clustering/backfill_probe`、`feedback/pending_cells`、`groups/backends`、`utils/pua_lookup` 已在 guji-manager 有自带一份（同日 manager PR），cv 这份**这次不删**、模块头标「已搬，下个 MINOR 删」：旧 manager 经 `_cv` 兜底直接 import 它们，而 `MIN_MANAGER_VERSION` 只按命令名拦，拦不住散在 land／cards／eval groups／lib_backfill／reasons 里的调用（后两处缺模块是静默降级）。
- **PATCH（评测工具，不进指纹）**：`eval/seg_screen_run.screen_book` 新参数 `final_cuts`（缺省开）、`scripts/seg_screen.py --main-cuts`：切分筛查读收尾实际选用的切法（改用备选 `alt_cols` 的列取备选那份，`alt_view.read_view`），不再只看主切——此前备选已拆对的并格会被报成错（脉经第 5 册首跑，MJ 12-07）。无收尾包读到的与主切相同。脉经第 5 册本机 cell_flags 388→350。

## [0.10.36] - 2026-12-07

> 发版说明（CV0）：PATCH，从 dev 6b2eb282 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹变更（5 步，check_fp_change 对 v0.10.35）**：seal_detect、row_segment、cell_shrink、char_decide、cell_state 起过期——#2708 `seal_detect.stain_fit` 缺省改回 false。**各书吃新缺省 false；确有证据要贴污迹的书在书层写 `true` 并在开关登记表写理由，不要为保指纹写 true。** 出过 v0.1 的册显示过期属正常，不重跑。
> - **unrec 读口**（#2710，GM4）：读口认 `v=unrec`（无法识别字，第一期）；char_decide、decide_gate 逐字节等价，code_equiv 已登（#2715，CV4 复核），不过期。库里还没有 unrec 事件。
> - **glyph_stages 合算键**并入 ids_whole／ids_parts／ids_segment（#2702，CV3）：只扩依赖，code_equiv 换算到旧值，不过期。
> - **3 收尾 glyph_analyzer** 加 cand_src／carve／n_ex（#2703，缺省关，逐字节同，code_equiv 已登）。
> - **cut_bench 分层计分**（#2707）：ai 级列不进主分，单报 `by_actor.ai`；汉书 01 切分基线从本版起换算，GM2 重交汉书 cut 单。
> - 其它：#2706 decide-groups 每组 gold_n／status 与 lib=heldout 指标；#2709 形近字组加 嵗𡻕、歲𡻕；#2701 check_test_env 把 guji_manager 列必需件；#2713 开关登记表记北行书层关 inner_frame_cut。

- PATCH（不改缺省、不改指纹；GM4 12-06，用户定「认不出」拆出来）：读口认 `payload.v="unrec"`（无法识别字，从 `figure`＋`unk` 拆出的新写法）：`lookup.NOCHAR_VERDICTS`、`human_chars`（同图片格：先前定的字作废）、`glyph_ledger` 体检、`events.STRICT_PROVENANCE_VERBS`（新写法同样要来源三字段）加 `unrec`。库里还没有 `unrec` 事件，旧事件读回不变；写口在 manager 第二期改。

- PATCH（改缺省，改指纹；CV2 12-06，CV0／总管定）：`seal_detect.stain_fit` 缺省改回**关**（11-30 起曾缺省开）。史記 19／23／25／29 册 p2 开着时大印框缩 70–120px，最左最右列出印章通道、读字乱；关后框与老包逐位相同。仍进参数 dump：写 `false` 的册（殿本）指纹不变；没写键的册 seal_detect 起指纹变（v0.1 册只标过期不重跑）；**各书吃新缺省 false，确有证据要贴污迹的书在书层写 `true` 并在登记表写明理由**。指纹变更：seal_detect 起过期（随缺省改动）。
- PATCH（只动评测打分，不进指纹；GM1，sheldon 12-06 定）：`eval/cut_bench` 分层计分：金标列 `review[]` 里有 `actor_level: ai` 且没有人看过的（体检包回收的 ai 级列，col_exact 循环≈1），**不再进主分**，单独报 `by_actor.ai`（score 命令多打一行）；`score --include-ai` 并回主分。影响：汉书 01（dataset 1.8.0）的 ai 级列不再计入主分与出口闸 `gate_metrics`，基线数会变，重标请 GM2。

## [0.10.35] - 2026-12-06

> 发版说明（CV0）：PATCH，从 dev 77bddfa0 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹变更（2 步，check_fp_change 对 v0.10.34）**：context_decide、align_ref 起过期——#2685 带的 `consensus_as_unsure`、`coord_consensus_not_same` 转缺省开（开关审计项 2）。出过 v0.1 的册显示过期属正常，不重跑、不 `rerun --stale`；要关在书层写 false。
> - **glyph_near 内存修复**（#2685＋#2697）：IDS 模板库缓存钉住旧库、每页涨 35–40 MB，汉书 02、后汉书 02/25/10 被 OOM 杀掉；lru 16→96、两份缓存加 256 条上限。产物逐字节相同（code_equiv 已登、CV4 复核：史記 01、全唐文 061 抽页），不过期。
> - **册名按数值认收进 cv 一处**（#2700）：`core.volume_alias` 新增 `same_number`、`match_number`、`resolve_volume`（02≡2≡002；带字母、102 对 02 不合并；不唯一不猜）。GM2 随后让 manager 交单核册名、events route 册目录兜底改调这里。
> - **命令行**（#2698）：`guji-cv pipeline／step` 开跑总打「页：--pages … → N 页（全册 M 页）」；`status` 表头写明页选择，缺省 dev_set 不足全册时提示 `--pages all`。
> - **切分**：#2696 `row_segment.manual_nogeom` 整列钉缺 geom 时拒切，附补 geom 工具。
> - 其它：#2694 隷隸𨽾 形近组扩 𨽻𨽹；全唐文刻形字对表同步 manager 4 对；开关登记表记史記书层关 stain_fit。
> - 验证：rc 头 cv 全套（装 torch）6198 过、0 红、5 跳（另一轮 1 条偶发红，重跑两轮不复现）；manager dev d843e381 配本 rc 全套 3915 过、0 红；check_base_corpus 与 b38 一致。
- PATCH（只加函数与测试，不进指纹；总管派，CV0 12-06）：「纯数字册名按数值认」（`02`≡`2`≡`002`；带字母的、`102` 与 `02` 不合并）收进 `core/volume_alias.py` 作唯一实现：`same_number`、`match_number`（不唯一给 None 不猜）、`resolve_volume(名, [(现名, 旧名们)])`（现名→旧名→按数值）。manager 的交单核册名、events route 册目录兜底（#1865）随后改调这里（GM2）。
- PATCH（只动命令行输出，不进指纹；GM2 转，CV0 12-06）：`guji-cv pipeline／step` 开跑时总在标准输出打一行「页：--pages <选择> → N 页（全册 M 页）」，给了 --pages 也打（没给时原有的 dev_set 警告照旧）；`guji-cv status` 表头写明页选择与全册页数，缺省 dev_set 不足全册时提示加 `--pages all`。

- PATCH（行为变更，不改产物、不进指纹 dump；CV2 12-06，CV0 派）：`row_segment.manual_nogeom`（缺省 `refuse`）——整列钉没记列图几何底（`column_basis.geom`）时，重切拒切本页（`ManualPinNoGeom`，报错列出 书:页:列），不再照原坐标套；`allow` 回旧行为。新增 `scripts/pins_geom_backfill.py`（缺省只列无 geom 钉清单，给钉子当时的产物根才算补什么，`--write` 才写，不自动补）。起因：史記 19／23／25／29 册 p2 的 7 条老钉重切后在页面上漂 6–35px。**升级后凡页上有无 geom 钉的册重切会报拒切**：先补 geom 或书层写 `row_segment.manual_nogeom: allow`。

## [0.10.34] - 2026-12-06

> 发版说明（CV0）：PATCH，**改缺省合并版**（开关审计），从 dev 25b1169a 切。**配底库 b38**（#2678 variants 补 𢎞↔弘、𤣥↔玄、𤣩↔玉 三条 keben 边）：钉了老底库的册在本版起跑会被拒，执行线程 `guji corpus pin --global-ver 38` 改钉。配 manager ≥0.7.98。
> - **指纹变更（7 步，check_fp_change 对 v0.10.33）**：column_band（#2690 inner_bar_span＋stroke_guard 0.35 缺省开）、row_segment（#2689 jiazhu_rows 缺省开）、char_decide／cell_state／group_decision（#2684 ruling_by_u 缺省开、#2691 fold_lib_top_in_group 缺省开、#2680 ref_ctx_carved_review_gap 0.02）、glyph_near／glyph_analyzer（#2683 3b 通用组 79 个 flow_shape 组缺省开、收尾 glyph_analyzer 缺省开，对所有书出新产物）。**出过 v0.1 的册升级后从这些步起显示过期属正常，不重跑、不 `rerun --stale`**。要关：`glyph_near.universal: false`、`glyph_analyzer.enabled: false`；其余开关书层写回旧值。
> - **preflight**（#2676）：册配置还是旧浮点路径（`det_warp: false` 或 `cut_judge: unet`）时，本机 OpenCV 主版本不是 5 就拒跑（#1098 跨机切线不一致根因）。**殿本 vol01–05 的 yaml 还是旧行为，执行机是 OpenCV 4 的先升 opencv 5.0**。
> - **字码**：#2678 open_set 补三条关系边（史記回放 decide 0 变化）＋整册影子报告；#2681 near 组 p:巿市（不 admit）。
> - **缺省关的新开关**：#2654 `ref_ctx_carved_gap`、#2655 `lane_witness3_carved_gap`、#2680 书级 `ref_carved_pairs`（全唐文 061 起书层开）、`cell_shrink.jiazhu_tail_whole`、#2682 `row_segment.roster_seal_despeckle_near`。
> - **评测与工具**：#2677 decide bench `--params` 点名起跑步上游时报错、read-3a-vol 无参校字记 metrics；#2686 cut-gate-cell 金标补汉书／朱楓林集／殿本；#2688 bench cut-2a-warp；#2670 heldout 单测；#2675 seg_pins_check 缺上游报「未检」；#2673 rerun_prep.sh `--ws-repo` 必给；#2679 `scripts/check_test_env.py`（跑全套前查 torch 等依赖）。
> - 验证：dev 25b1169a cv 全套（装 torch）6189 过、0 红、5 跳；manager dev 00dc208c 配本 rc 全套 3752 过、0 红、7 跳；底库 b38 已在 rc 提交 d21aaeee 上出，check_base_corpus 一致。
- PATCH（只加 bench、测试与文档，不进任何 Step 指纹；CV2 12-05）：新 bench `cut-2a-warp`（2a 单列拉直直接指标，无新标注：金标字格 y 范围内量窗口对字轴的漂移、窗宽渐变、偏移，占窗宽比例；`eval/benches/cut_warp.py`，阈值临时）；`period_hold` 五书 A/B 结论登记进开关登记表（脉经 1、史記 42、全唐文 053、汉书 02／26、殿本 01，线动列平均少约三成、无一变坏）。
- PATCH（只加评测登记，不动 Step、不进指纹；CV2 12-05）：`cut-gate-cell` 的金标登记补汉书（988g89tszv）、朱楓林集（98y6h42f41）、殿本（96mid1ogzk）三本，配 dataset cut-gate-cells 0.7.0（open-guji-dataset #380）。汉书与史記同组（文渊阁本）合计看。
- PATCH（改缺省开，改指纹；CV0 12-05 开关审计）：`char_decide.ruling_by_u` 缺省改开——殿本、全唐文、史記、脉经、北行书层早已开着，汉书、文淵閣其余 21 部史书、朱楓林集、幼學漏开，人裁重切后按 u 找不回。书层写 `false` 关回旧行为；写过 true 的册指纹不变，没写的册 char_decide 起过期。
- PATCH（缺省关，不进指纹 dump；CV2 12-05）：`cell_shrink.jiazhu_tail_whole`——段尾单字（左行空）的雙行小注格拆 a/b 时，跨中缝连通体整块归右行（extractor `_jiazhu_sides(tail_whole)`）。史記 15:105:4:14a「色」字身宽出右行半格，左边 20% 被切在框外。
- PATCH（缺省空，不进指纹 dump；CV2 12-05）：`row_segment.roster_seal_despeckle_near`（`{页: {列: 比例}}`）——去印点时「离主干多近算字」的半径按页按列点名，缺省 0.15。史記 19／23／25／29 册 p2 第 3 列「漢」「撰」右半细笔画离主干超 0.15 列宽被当印泥抹掉、框只剩左半（SJ 手钉的右沿被削格），点名 0.3 恢复；整书统一放大会撑大噪点框，不做统一值。
- PATCH（只加脚本、测试表头与文档，不进指纹；Book 反馈 B9，CV0 2026-12-05）：新增 `scripts/check_test_env.py`，跑全套前查 torch／joblib／sklearn／scipy／cv2，缺必需件退出码 1 并提示装哪个 extra（缺 torch 时切分静默走旧规则，全套出假红）；`tests/conftest.py` 在 pytest 表头打一行检查结果；`doc/版本号规矩.md` 发版步骤加「先查依赖」，第四节写明云端会话改不了 GitHub Release 页（403）。

- PATCH（指纹变更：`variants.json` 补三条 local:keben 边 → `variant_graph_fingerprint` 变，开着 lib_gate／open_set 的册相关步判过期，出过 v0.1 的册不重跑只标过期；CV3 12-05，Book 反馈 B6）：补关系边 𢎞↔弘、𤣥↔玄（避讳缺笔形）、𤣩↔玉（偏旁形），open_set 不再把库里收的缺笔形整批当库外反证（史記字形库探针 𢎞 3/3、玉 4/4 被降）；新增 `scripts/openset_shadow_report.py`（整册影子：会降／误降／救回／净收益）与 `scripts/openset_lib_probe.py`（无产物时用字形库人裁实例探批量误降，列出该补边的对）；glyph_openset 模块头加「开 enforce 之前」三步。
- PATCH（12-05，GM2，Book 反馈清单 A8）：`scripts/seg_pins_check.py` 沙箱重跑有步失败（含上游缺失被拦）或某钉子列 cell_shrink 没出产物时，结论写「缺上游、未检」并以 2 退出，不再给「可以推」。仅脚本，不进任何 Step 指纹。
## [0.10.33] - 2026-12-05

> 发版说明（CV0）：PATCH，从 dev 692b29d9 切。**配套 manager ≥ 0.7.98**（#1874 推包／重算闸／实验快照跳过 `_` 开头的册级目录，配 #2669）。
> - **指纹变更（4 步，check_fp_change 对 v0.10.32）**：cell_shrink、cell_state、char_decide、group_decision 起过期。来源：#2591 `cell_shrink.own_ink_trim` 缺省开（框只留本格自己的墨，框收紧、定字不变）、#2607 `RulingStore.put` 按 release_tier 判 admit_ok、#2644 decide_gate 待核边统计、#2659 备选遍不套主切法出口闸 hold（脉经 2:46:6 备选列丢失；脉经2 真书配置下 36 个带备选页里 13 页产物不同）。#2659 原登记的 code_equiv 已由 #2668 撤回（原核对没吃到脉经2 册层 cellq_v2＋hold 0.9），所以开了 hold 的册备选页会正常过期重算。**出过 v0.1 的册升级后这几步显示过期属正常，不重跑、不 `rerun --stale`；备选列待审的变化统一走裁定收。**
> - **定字目录合并**（#2669）：老册 `char_decide/` 与 `seed_admit/` 并存时，`guji-cv decide migrate-name <册> --dry-run` 先看，去掉 `--dry-run` 正式合（逐页新的为准，旧独有页迁入，旧目录残余挪 `<册>/_seed_admit_pre_merge/` 留档），再用 `status` 核对。要配上面那版 manager，免得残余目录被打进包。
> - **人裁**：#2664 manual-cells 认 `kind=jiazhu_solo`（單行小注；脉经 2:6:1 等钉子要它）；#2666 网站匿名号 网站匿名号甲 进按 u 绑人裁白名单（用户本人）。
> - **关系库**：#2643 同步到 hanzi-7fcd02e3926b（字表新边按字书核后只带 2427 条；CV4 核三册错放 0）。
> - **缺省关的新开关**（书层开，开前自己 A/B）：#2661 `cell_shrink.jiazhu_keep_residue`、#2652 align_ref 页边段放宽、#2650 `column_band.stroke_guard_narrow_reach`；#2602 `pure_meaning_pairs` 缺省关（千干纯文意字对不自动放）。
> - **评测**：#2653 decide bench `lib=heldout` 修相对 import（GM2 之前交的 heldout 单要重交）、#2656 bench 去掉缺省 `GUJI_CORPUS_DRIFT=warn`（设了 warn 的结果可信门判 failed）、uid_gone_ruled 只认本册裁定、decide bench 可从 glyph_ocr 起评；#2616 写本特殊版式页探测模块与 bench（不进 Step）。
> - **清理**（B1–B8、S1–S2b，均 0 步变）：测试按四大步分目录、cv 全套进 CI（cv-tests）、code_equiv 登记行搬进 `core/code_equiv_entries.jsonl`、scripts/zhengli 搬 manager 等。
> - 不在本版：#2654（等 CV3 核 code_equiv）、#2641（draft）。
> - 验证：rc 头 cv 全套 6076 过、0 红、43 跳（dev 692b29d9，与 rc 只差版本号与 CHANGELOG）；manager dev 45934bae 配本 rc 全套 3701 过、0 红、8 跳。
- PATCH（指纹不变，`feedback.events` 登 code_equiv；GM2 12-05，用户经 CV0 定）：按 u 绑格人裁白名单 `U_BIND_ANON_ALLOW` 加网站匿名投票号 `网站匿名号甲`（用户本人）。中心库 12-05 实查 by=该号 17 条（史記 7、殿本 6、全唐文 3、脉经 1），17 格各一条，账里 u 现格都与事件格号相同，不改任何格的字；史記 15 册 10 页（含投票的 5、103、198）char_decide＋decide_gate 逐字节同。
- PATCH（只动人裁格式检查，不在 Step 路径上；GM2 12-04，MJ 要）：manual-cells 认 `kind=jiazhu_solo`（單行小注，sub 空；`MANUAL_CELL_KINDS` 加它）。以前钉單行小注只能借 `jiazhu_a` 的壳（脉经 2:6:1 第 8 格「木」）。row_segment 套钉子本来就照 kind 原样套，下游（cell_shrink、manager 出文本 `jiazhu_solo` 分支）早认这一类，不用改。配 manager `seg pin --kind N=solo`。
- 修复（纯评测，不动 Step 与指纹；GM2 12-04）：decide bench `lib=heldout` 里 `from ..core import workspace` 少一个点（解析成 open_guji_cv.eval.core），#2653 起执行机整跑崩 ModuleNotFoundError（#22071–22073）；改 `from ...core`，加 `tests/eval/test_bench_relative_imports.py` 静态扫 eval/benches 下所有相对 import 都能解析。

- **改指纹（seed_admit／char_decide 起过期，有意改动；CV4 2026-12-05，总管令，MJ 脉经 2:46:6 报；12-05 撤回 code_equiv 登记，CV0 指出脉经 2 现行 2.yaml 已开 cellq_v2＋hold 0.9，原核对用的是升钉前旧 yaml 且上游产物无 hold）**：`seed_admit` 备选遍（`AltView`）读出口闸 `cells_foreign[].hold` 时，换成备选切法的列不再套主切法的 hold（`foreign_holds` 跳过 `ctx.alt_cols(page)` 里的列）。原因：hold 按格号记、量在主切法的格框上，备选列格号相同框不同，开 `cut_gate.cell_quality: cellq_v2` 且 `quality_hold_cell>0`（缺省 0.9）后，主切法里被判 hold 的格（脉经 46:6:4「爲」、46:6:5「下」，主切把「下」劈成两格）把备选切法里**切对**的同号格也压回待审，备选遍待审 0→2，换列条件 `ALT_ADMIT_MIN_GAIN=2` 过不了，整列退回主切法、列错一格。修后 46:6 备选遍待审 0、选上。影响面：只有出口闸产出 hold 的册（`quality_hold_cell>0` 或书层开 `foreign_hold_nb`，后者缺省 0 关；史記书层 `foreign_hold_nb: 0.3` 也会走）且该页有换备选的列。覆盖面（`scripts/alt_pages_count.py`，12-05）：全唐文 001–060 现行包带备选列的页 0，史記 42 册只有 02 p98 一页（补丁前后逐字节同）。脉经 2 现行 2.yaml（cellq_v2＋seam_mask＋hold 0.9）从切字起 36 个带备选页补丁前后 13 页不同、待审 253→237。指纹过期属正常；出过 v0.1 的册走裁定、不重跑。不登 code_equiv。单测 `tests/gates/test_cell_foreign.py::test_foreign_holds_skip_alt_cut_columns`。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 cell_shrink 参数哈希去键、产物逐字节同；CV2 2026-12-04）：`cell_shrink.jiazhu_keep_residue`，列中（非首尾）的雙行小注格不跑界行残条剥离（`strip_rule_residue`），保住与字身分离的偏旁（史記 28:38:8:15a「則」的「刂」被抹、字框只剩「貝」）。cut-2e-frame 史記 42、汉书 02/26、脉经 1 变坏 0。

- **改指纹（只 `decide_gate` 一步，缺省自动；放行判定与检测项 0 变；CV4 2026-12-04，总管令、CV0 经；配 #2643 关系库重提，排 v0.10.33）**：`decide_gate` 加只读统计 `metrics.pending_edge_cells`／`pending_edge_n`——哪格的机器首选（glyph_match 字，缺则首位候选）与整理本字（坐标对位优先）恰好是待核边（`config/hanzi/pending/zibiao_pending_edges.tsv`，CV3 核字书时移出主边表、「碰到再核」的 local:zibiao 新边，列 a、b、rel、类别、处置）一对，就记 id／两字／放行与否／放行字／类别。不改任何 fail／flag、不改放行；表不在（本分支没有）＝无此统计、也不进参数指纹。`DecideGateParams.pending_edges` 自动填表摘要，表变了本步产物才过期。A/B：全唐文 004、殿本 04、史記 03 现 main 包共 653 页，新旧代码的检测项、passed、其余 metrics 逐页相同。
- PATCH（只动文档与测试注释，不进指纹；清理 B8，CV0 2026-12-04）：`doc/参考/module_map.md` 按现状重写（分层表、层间口子、存量向上依赖 7 条及修法、两类哈希与自由区、指纹区顺手清单、仓里其余目录）；`.claude/CLAUDE.md` 全套耗时与测试目录／CI 说明更新；`tests/guards/test_architecture.py` 的 `LAYER` 注释对齐现状；`scripts/README.md` 两处指向已搬 manager 的模块改路径；本节合并时重复进来的条目与标题去重（#2625 那条以 0.10.32 节为准）。
- PATCH（纯评测，不碰 Step、指纹不变；CV4 2026-12-04，总管令）：decide bench 加起点参数 `--arg from=<步骤>`／`from_b=<步骤>`（缺省空＝分片起点 align_ref 不变；`from_b` 只在带 params 的 B 臂生效），可从 `glyph_ocr` 起评 3f 外部 OCR 与 `ocr_fuse`；`run.py` 对没打开的可选步骤（如 glyph_vis 缺 glyph_near）的「上游缺失」不再判变体失败（`env_check.optional_off_steps`，只看 `--params`）。本次只加起点，不改测试集、不改缺省。
- 清理 S2b（12-04，CV0）：人裁写锁 `feedback/lock.py` 挪到 `core/feedback_lock.py`（只用标准库，同 `core/runlock`），消 `gold.store -> feedback.lock` 向上依赖（`ALLOWED_UPWARD` 8→7）；旧路径留转发供 manager `_cv` 名字表与脚本用，`manager_api` 改指新路径。不改产物、不改指纹。
- 清理 B7（12-04，CV0，GM2 接，**须 guji-manager #1823 先合**）：`scripts/zhengli/` 整理脚本整目录搬进 guji-manager `tools/zhengli/`，测试同搬（14 个 `test_zhengli_*`、`test_backfill_event_reason`、`test_source_switch_old_data`（manager `from_cv` 已有）、wave_report 读 bench 一条）；这里只剩同名转发壳（`_forward.py` 到 manager 检出找同名脚本照原参数跑，约 12-18 删），`ensure_manager.py` 删（只有 zl 开工调它，manager 已装）。`scripts/rerun_prep.sh`、`ensure_manager.sh`、`guji_jobs.sh` 不动。不改产物、不改指纹。
- PATCH（登记数据化，不进指纹；清理 S1，CV0 2026-12-04）：`core/code_equiv.py` 的 890 条 `ENTRIES` 从 Python 字面量原样搬进包内数据文件 `core/code_equiv_entries.jsonl`（一行一条 {module, new, old, evidence}，证据串展开；随 package-data 打包，文件缺了直接报错）；模块从 5147 行剩 ~420 行（MOVED／FORKED／SPLITS 照留）。逐条比对 ENTRIES、_TABLE、MOVED／FORKED／SPLITS 与搬家前完全相同，`check_fp_change` 0 步变。`scripts/code_equiv.py check／composite` 改为直接打印 jsonl 登记行；**以后新登记追加到 jsonl 末尾**，`tests/test_code_equiv.py` 新守卫挡住在 .py 里再写 `Equiv(...)`。
- PATCH（删过渡件，不进指纹；清理 B6，CV0 2026-12-04）：删掉控制台门面的转发 `open_guji_cv/console_api.py`（拆分 P6 留的，注释写明控制台换完 import 后删；guji-console 现行代码已全部用 `guji_manager.console_api`，org 内无别处引用；manager 侧对它的比对测试先在 guji-manager #1815 去掉）。`tests/test_architecture.py` 去掉 `LAYER`／`SIDE_OVERRIDE` 里的 console_api 与转发测试。
- PATCH（架构清理，不进指纹；清理 B6，CV0 2026-12-04）：现代印刷书播种用的五个模块 `witness_align`、`witness_align_stream`、`seed_witness`、`font_calibrate`、`font_calibrate_direct` 从 `utils/`（L1）原样搬到 `clustering/`（L2，它们本来就用聚类的归一化、特征、字体字形）；只改 import 路径，命令 `guji-cv witness-align／witness-align-stream／calibrate-font／seed-witness` 不变。`ALLOWED_UPWARD` 少 9 条（utils → clustering）。
- PATCH（只动测试与文档里的测试路径，不进指纹；清理 B3，CV0 2026-12-04）：`tests/` 下 589 个平铺测试按被测代码分进一层子目录——步骤测试按四大步 `layout/ cut/ read/ decide/`，其余按包（`core/ groups/ clustering/ impl/ feedback/ …`），另 `scripts/`（脚本测试）、`e2e/`（从冻结原图真跑的慢用例，自动带新标记 `e2e`，快测 `-m "not e2e"`）、`guards/`（仓库守卫）；索引 `tests/README.md`。只 `git mv` 与修 `Path(__file__)` 深度、`from tests.test_x` 改 `from test_x`，条数前后同为 6136；conftest 把各子目录放进 sys.path；`guards/test_suite_hygiene.py` 加「测试文件名全仓唯一」（挡）与「不在一层子目录」（先提示）。测试里 63 处非 cv 的未用 import 删掉。代码与文档里引用的 `tests/test_*.py` 路径同步改（只改注释与文档，code_only_text 逐个核过不变；CHANGELOG、doc/archive、config、code_equiv 证据不动）。
- 清理 B5（12-04，CV0；汇 CV1–3、GM2 意见＋五仓扫引用，总表 ai-team `domain/CV/规划/cv深度清理-B5出仓总表-2026-12-04.md`）：零引用或负责线点名的 `scripts/_from_overview/`、`artifacts/` 13 项、`research/` 14 个目录、`output/ocr_summary.md`、6 个散脚本出仓，存进分支 `archive/repo-cruft-2026-12`；人裁结果（`*_verdicts.jsonl`、`marks/`、`qtw_solo_replace` 真值）与有引用的一律留；`research/touch_resolve`、`cutline_eval` 挪到 `scripts/`（CV2 定，留重训能力），`y1_admit/remap_gold.py` 挪成 `scripts/remap_gold.py`、y1_admit 其余脚本出仓（金标／标注数据留，`doc/exp` 按路径读），引用处（`config/model-provenance.json`、文档、测试 docstring）同步改。不改产物、不改指纹。
## [未发版]



## [0.12.34] - 2026-12-24

**指纹变更（对 v0.12.33）：align_ref、context_decide、char_decide、cell_state、group_decision 起过期（夹注读序、seal 通道收紧）。夹注读序改前改后在史記、康熙、朱楓林集各 3 页实跑，定字与整理本对位逐格相同。已出 v0.1 的册不重跑。** 分层语料模型线（`context_layered`）、#2929 本版不带。

- PATCH（CV4）：打包复查：缺 `config/` 目录时字对表报错，不再当空表；加资源包必需文件测试。指纹变更：无。
- PATCH（书线登记，CV0 改组 id）：混用字组登记 士土（只限殿本）。指纹变更：无；形近组文件变了，随版出新底库。

## [0.12.33] - 2026-12-24

**指纹变更（对 v0.12.32）：column_geometry、row_segment、cell_shrink、column_gate（职名列不用网点斑块印；切点改选，北行日錄 27:8 一格）；glyph_match、glyph_near（3a 摘自证再按图摘）；char_decide、cell_state、group_decision（随 glyph_match 下游）起过期。** 官衔页／卷题页页型（juanti／guanxian）、column_grid 页型：border_detect、border_detect_gate、special_page 已登记 code_equiv（001 前 30 页、汉书05 17 页逐字节相同），点名页才重算，别的页不变。已出 v0.1 的册不重跑。分层语料模型线（`context_layered`）本版不带；#2929 进 v0.12.34。

- PATCH（CV2 12-24，**指纹变更：row_segment 起过期**；已出 v0.1 的册不重跑）：row_segment 职名列路径（`_run_roster` 的「落在印里的字丢掉」）不再用网点斑块印（seal_detect.halftone 的 crisp／density／无模板印）。v0.12.15 起 halftone 缺省开，脉经 6:5 一方淡印压着第 2 列整列职名字，网点印框 [227,2300,627,2800] 盖住整列，职名路径按框重叠≥0.5 丢格（25→20，缺「聞檢院上護」）；≤v0.12.14 没有这路印，职名页本就不靠它。只影响职名列路径，其它路径与网点印照旧。（曾试把 halftone 的大连通块占比上限 0.65→0.6：6:5 为 0.633 可挡，但全上古文 001 p44 的真印也在 0.6–0.65 间被挡，放弃。）
- PATCH（CV1 12-24，开关清理·合并①，CV0 定等 v0.12.21 发后合；指纹逐位不变，不让产物过期）：退役 `border_detect_gate.expected_cols`（全库 1,340 册都没设，None＝取书级 `expected_cols`），闸只读页表或书级；写了值会报错，指纹里补回原值 None（`core/retired_params.py` always）。`retired_check` 本机 4 个工作区 174 册 5046 步次 params_hash 不同 0 处。`expected_cols_pages` 各步各存一份的统一要碰 `core/book.py`／CV2 的列几何与闸，不在本 PR。
- PATCH（CV2 2026-12-24；**指纹变更：column_geometry、row_segment、cell_shrink、column_gate 起过期**，只有命中的切点产物会变，已出 v0.1 的册不重跑）：第二步切字，上字的点脚不再被划给下面的「一」。直线格线本来没压到墨、上下有一格只有一道矮横（墨高 ≤0.3 格）时，扩池来的折线若让这格不再是矮横、所在白缝又比直线的窄，就不换（U-Net 常把「寒」的两点分给下面的「一」）。不加开关。修 v0.12.31 已知变差的北行日錄 27:8。对比 v0.12.31（到 cell_shrink 的格名、类型、字框、折线）：北行日錄 54 页只变 27:8 一列；纳兰词 57 页、三国志 05 与后汉书 05 会走到这条规则的 17＋21 页逐格不变。纳兰词 5:7、67:8、67:9 与北行日錄 33:19 是格线本身落进字里，不归这条规则，用整列钉。
- PATCH（CV3 12-24，CV0 定，随 v0.12.33；**指纹变更：glyph_match 起过期**，对所有书缺省开）：3a 摘自证除按 u／格号外**再按图摘**——相似度前 5 里归一图与本格近乎逐像素相同（整图相等或差异像素 ≤1%）的**机器／AI 来的**刻例（`glyph_signals.origin_of` ∈ auto／ai）也摘掉，错绑到别格的刻例不再给图所属的格自证；用户点过的同图刻例不摘（日志与 `GUJI_IMG_SELF_DUMP` 列出，给 GM2 改绑）。回放对照 `GUJI_IMG_SELF=0` 关（仅对照）。脉经册 2 78 页 1.5 万格、殿本册 01 10 页 1,547 格 char_decide 0 格不同。
- PATCH（GM2／CV1 12-24；指纹逐位不变，已登记 code_equiv）：页型 `juanti`（卷题页）、`guanxian`（官衔页）与 `column_grid`（#2882）：`page_kinds`→`border_detect_gate` 点名按正文出字，`detectors/special_page` 探测器（官衔页三种形态：双叶拼／衔名叶／书名叶）、`guanxian_layout` 自动列窗、书名叶逐字框 `title_leaf_boxes`；`juanti_pages`／`guanxian_pages` 登记为按页参数，点名的页才过期重算（GUJI-872）。`ops/page_kinds_migrate.py` 的 `KIND_SINCE` 对应 None 改 "0.12.33"。

## [0.12.32] - 2026-12-24

**指纹变更（对 v0.12.31）：char_decide、cell_state、group_decision 起过期（五对同属 near 的登记异体进异体拦，只含放行字是 賓賔 宫宮 塡填 宼寇 候𠉀 之一、库首位是另一形的格；㸔看 被𬒳 踳蹖 进异体拦）；已出 v0.1 的册不重跑。** 分层语料模型线（`context_layered`）、页型 juanti／guanxian（d455251f3，border_detect 指纹变且未登记 code_equiv）本版不带。

- PATCH（CV4 12-24，CV0 定、CV3 登的 V 行；**指纹变更：char_decide、cell_state、group_decision 起过期**（`check_fp_change` 实测；已出 v0.1 的册不重跑），只含放行字是 賓賔 宫宮 塡填 宼寇 候𠉀 之一、库首位是另一形的格，各套多退待审 ≤0.04%、只退不放）：这五对 V 行同属 near 组，`is_variant_pair` 按设计 near 优先、异体拦看不到；新增白名单 `NEAR_VARIANT_HOLD_PAIRS` 与 `is_variant_hold_pair`，只给 `_variant_tie_pass`、`variant_partners`（异体拦各路）用，`is_variant_pair` 总规则不动、五对都不在码位归一表里。
- PATCH（CV3 12-24，#2924；语料登记文件）：登记表来源 8——`variants.pairkind.tsv` 的 V 行进 v2.json 候选（以前只当证据），㸔看、被𬒳、踳蹖 三对生效进异体拦；登记 彙彚、卽即；`tests/groups/test_pair_kind.py` 加「登记表只增不减」。各套重放（CV4）只退不放，最高 0.0024%。
- PATCH（CV3 12-24，#2928；不动产物）：`scripts/build_pair_kind.py --check` 改为只读、重写不丢表里已有的行；`variants.pairkind.tsv` 补 帔被、休庥（C，never_group 里有）。
- PATCH（形近字组线 12-24；缺省关、产物逐字节同、名单空，不放任何格）：`seed_admit.pair_clf_admit`——异体字对分类器按「字对×书」过关清单放行待审格的接法；缺清单拒跑；code_equiv 已登记。

## [0.12.31] - 2026-12-24

**指纹变更（对 v0.12.30）：column_geometry、row_segment、cell_shrink、column_gate 起过期（只有格距小于 110px 的书产物会变）；align_ref、char_decide、cell_state、group_decision 起过期（所有册：`small_box` 闸、原／厡 登记）。`ref2_fill_gaps` 缺省开只影响配了备用参校本的书。已出 v0.1 的册不因此重跑。**

- PATCH（CV4 12-24；用户 12-24 13:44 PST 定默认打开；**指纹变更：align_ref、cell_state、group_decision、char_decide、decide_gate 等 align_ref 下游，只含册配置里配了备用参校本的书（朱楓林集、脉经）；其余书无**）：`align_ref.ref2_fill_gaps` 缺省改**开**（备用参校本补空，见 12-24 PATCH 行）；没有备用参校本的书参数哈希不变，已出 v0.1 的册不重跑；写 false 可关。
- PATCH（CV4 12-24，CV0 20:26Z 要求；**指纹变更：align_ref 起过期**，只含放行字有 原／厡 的格，影响面见下，按册重跑才生效）：登记 原／厡 为同义异体（pairkind V＋登记表 shape_pairs 单对组，hydzd、twedu 两家字典）。防脉经册6 6:41:2:15b「原」在 ref2_fill_gaps 缺省开（#2914）后漏放。影响面：三国志2册、后汉书2册、汉书1册、史記2册现行包放行格重放 `_variant_tie_pass`，新增退审 0 格（厡 在各书字形库刻例 0 枚，书文里 原 共占各书约 0.04–0.06% 的格，是上界）。另：#2915 登的 133 对里有 23 对不在登记表 v2 的候选字对里（隙隟 駢騈 壻婿 恥耻 䧏降 烽𤇺 袒𥘵 暴𭧂 激𰜹 棘𣗥 裕𥙿 夔虁 笑𥬒 氣𰚾 休𫹎 旨𭥍 仇𬽦 畝𤱔 滿𫞜 䪺頓 誔誕 㭑株 冝宜），`is_variant_pair`／`variant_partners` 看不到、异体拦不生效（含 宜／冝），一并补进 shape_pairs 单对组；賓賔 宫宮 塡填 宼寇 候𠉀 五对同属 near 组，按「near 优先」设计仍不算异体，没动。
- PATCH（CV4 12-24，CV2 过小格盘点转来；**指纹变更：char_decide、cell_state、group_decision 起过期**，无新开关／疑问码）：`small_box` 闸——已放行格、框高相对**本列车道中位数**过小（frame_line：高<0.12 且宽≥0.6 页框宽中位；speck：高<0.25 且宽<0.25；sliver：高<0.35）→ 退回待审，疑问码 `seg_defect`＋`small_box`、`evidence.seg_kind=frame_residue`；放行字是一二三且整理本字同字的不判，非汉字不判，用户级人裁钉不动。不用页 period（题名列整列挤小会整列判碎），**相邻对 pair（CV2 12-24 并入）**：同车道相邻槽号两格各 ≤0.85 中位、合占 ≤1.3 中位＝一字劈两格（康熙 04:91:3「爲」），保险三道：车道矮格占 ≥20%（格高不匀）不判、一横的字（宽高比 ≥2 且 ≥本车道中位 1.5 倍）不进对、两格放行字都与整理本同字且是两个不同字不判（史記「三」「等」分两格是对的）；split_pair 不并（命中多为本来就矮的上／大／夫／八）。恒开、不分书。回放（19 册 57.7 万放行格）76 格转待审，加 pair 后 17 册本机回放多 1 格（康熙 04:91:3:23a「爲」）、另 023:57:12:10 1 格，其中全上古 61、康熙 03／04 共 5（含「二」被劈）、三国志 7、汉书 3；汉书 12／40／41、三国志 09／14／15、脉经 2／3、全唐文 105／024、史記 03 零命中；看图精确率约 9 成。
- PATCH（CV2 2026-12-24；**指纹变更：column_geometry、row_segment、cell_shrink、column_gate 起过期**，格距 ≥110px 的册产物逐字节不变，已出 v0.1 的册不重跑）：两字相碰时折线缝的走廊半宽（窄 ±20、宽 ±40、引导 ±45）按格距缩放。这三个数是按字高约 110px 的刻本标定的死像素，纳兰词格距只有 48px，缝会走进下一个字的身子（字框一高一矮）。格距小于 110px 时乘「格距 ÷ 110」，不加开关。
  - 已知变差（发版时比切线）：纳兰词 57 页 17 列变好、3 列变差（格线本身偏的列）；北行日錄抽 8 页 1 格变好（車／轍）、1 格变差（第 27 页第 8 列「寒／一」，寒的下点被分给「一」）；康熙字典 16 页（含夹注页）、朱楓林集册1 6 页无可见变化。变差处交 CV2 看下方是「一」这类矮字的缝能否改走直线，进下一版。纳兰词重切后先看那 3 列，需要就补钉。
- PATCH（CV4 12-24；语料登记文件，指纹影响随 `check_fp_change`）：`never_group` 加 帔／被、庥／休（释义不同，防经同义异体行连成一组）。（#2917）
- PATCH（CV2 2026-12-24，CV0 定，撤销 #2912；**指纹变更：column_band、cut_gate 起过期**，已出 v0.1 的册不因此重跑）：撤掉 v0.12.27 起的 `side_cut` 浮线判据，回到 v0.12.25 的切法。#2912 先后带出两处副作用：①朱楓林集册2 第 9 列整字被判夹注 a 半格（v0.12.27／28 里 7 页 27 格；文字带仍是整窗，字偏窗口一侧被當成單行小注）；②修它的 #2918 把文字带收窄后，三国志14 的 84:9（8 格高度缩小、「日」char→empty）与 55:4（整列槽号 −1，页级量随带宽变）又出变化。三国志14／12、868 副本固定 v0.12.25 不受影响。朱楓林集册2 第 9 列等粗边框列改用整列钉，浮线样本进考题；重做时要比到 cell_shrink 的格名、sub、type、槽号。
- PATCH（人裁读口，#2919）：用户点过的字（含字卡种子）不再被后来的 AI 钉改成同义异体的另一形。

## [0.12.30] - 2026-12-24

**指纹变更（对 v0.12.29）：column_band、cut_gate 起过期（回到 v0.12.25 的切法与指纹）。v0.12.27–v0.12.29 跑的候选包用本版重跑，不拿旧包换。已出 v0.1 的册不重跑。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（CV4 12-24；语料登记文件，指纹无变化）：`never_group` 加 帔／被、庥／休（释义不同，防经同义异体行连成一组）。（#2917）
- PATCH（CV2 2026-12-24，CV0 定，撤销 #2912；**指纹变更：column_band、cut_gate 起过期**，已出 v0.1 的册不因此重跑）：撤掉 v0.12.27 起的 `side_cut` 浮线判据，回到 v0.12.25 的切法。#2912 先后带出两处副作用：①朱楓林集册2 第 9 列整字被判夹注 a 半格（v0.12.27／28 里 7 页 27 格；文字带仍是整窗，字偏窗口一侧被當成單行小注）；②修它的 #2918 把文字带收窄后，三国志14 的 84:9（8 格高度缩小、「日」char→empty）与 55:4（整列槽号 −1，页级量随带宽变）又出变化。三国志14／12、868 副本固定 v0.12.25 不受影响。朱楓林集册2 第 9 列等粗边框列改用整列钉，浮线样本进考题；重做时要比到 cell_shrink 的格名、sub、type、槽号。

## [0.12.29] - 2026-12-24

**指纹变更（对 v0.12.28）：align_ref、char_decide、cell_state、group_decision 起过期（所有册）。同义异体登记让各套书放行格多退待审 ≤0.05%。已出 v0.1 的册不重跑。** 脉经册6 重放从本版起。分层语料模型线（`context_layered`）本版不带。

- PATCH（CV3／CV4 12-24，CV0 定；**指纹变更：align_ref、char_decide、cell_state、group_decision 起过期（所有册）**；实际多退待审各套书 ≤0.05%）：同义异体登记批 133 行进 `variants.pairkind.tsv`（冝／宜、棃／梨、襃／褒等；不含 厡／原、即／𭅺；隐／隱 行未登，但经 隐–隠–隱 仍算异体），重建 `near_groups/v2.json`；V 对改用并查集合并（一字多伙伴不再互相盖掉）。（#2915）

## [0.12.28] - 2026-12-24

**指纹变更（对 v0.12.27）：align_ref、char_decide、cell_state、group_decision 起过期（代码变，所有册）；实际产物只变配了备用参校本的书（朱楓林集、脉经）：备用本补来的字遇异体伴字退待审，#2910 朱楓林集册2 p35 由放行回待审 16 格。`ref2_fill_gaps` 缺省关。已出 v0.1 的册不重跑。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（CV4 12-24，朱楓林集册2 p62:4：主参校本整句缺、备用本有；**指纹变更：无**——新参数 `ref2_fill_gaps` 缺省关，不进参数哈希）：`align_ref` 新增 `ref2_fill_gaps`：主参校本整页锚上了，但有格没有对位字时，用备用参校本重锚本页、只给这些格补字（`AlignRec.src="ref2"`）；备用本整页要锚上且两本在共有格上同字率 ≥0.9。只多给参校字，放行照旧要库证据；另：备用参校本补来的字（src=ref2）经 match_ref 放行时，字有登记异体伴字（吳／吴、既／旣）一律退待审（variant_tie，只收紧，挂在 ref_conv_hold 下，不进参数哈希）。

## [0.12.27] - 2026-12-24

**指纹变更（对 v0.12.26）：column_band、cut_gate、align_ref、char_decide、cell_state、group_decision 起过期（代码变，所有册）；实际产物只变有浮线边列、配了备用参校本、或有字卡种子被打回过的地方。已出 v0.1 的册不因此重跑。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（EXE1 12-24，CV0 审；**指纹变更：char_decide、cell_state、group_decision 起过期（代码哈希，所有册）**；产物实际只变有字卡种子被打回过的格，现有包里只朱楓林集 32 格）：字卡页点过的种子（`provenance="seed"`）不再被影子闸、字组、异体／简体并列、整理本分歧等「字对不对」的遍打回待审；框／切分类闸与 AI 压种子不变。（#2911）
- PATCH（CV2 12-24，朱楓林集册2 对位漏 15 列的边列框线；**指纹变更：column_band 起各步过期（side_cut.py 是代码依赖）；已出 v0.1 的册不因此重跑**）：`seg/side_cut.py` 的框线判据 `side_rule_inner_edge` 原只认贴窗口缘的框线，窗口比别列宽、粗版框离缘 45–65px 时线被当字留下、框进字框（册2 第 9 列字框宽 140 对 100）；现在缘上没线时，若白边后陡起一条峰值≥0.6 的粗线（宽≤列宽 15%）就按框线切。不加开关、不加参数；册2 的 11 列字框宽恢复，其余书逐列比对只变去浮线的列（见 PR）。
- PATCH（CV4 12-24，朱楓林集册2 p35：OCR 稿漏半叶、第二本参校本 SimpleLits 有；**指纹变更：align_ref、char_decide、cell_state、group_decision 起过期，只含册里配了备用参校本（`references[1:]` 非 `use: fill`）的册——目前朱楓林集、脉经；单本参校册逐字节不变**，不加书级开关、各书缺省生效）：主参校本整页 8-gram 锚不上（没页钉位、低票／合并／邻页兜底都没救回）时，按 `references` 顺序换下一本重锚，采信闸不变，另要 equal 字≥载体串 50%；产出 `AlignRec.src="ref2"`、`anchor_via="ref2"`，备用本的字同转繁字位一样不能单独定字形（要库首位同意才放，`ref_simplified` via=ref2）。验证：朱楓林集册2 80 页只 p35 变、两本都锚上的 78 页字一致率≥0.907；脉经册1／册6 两本都锚上 86 页一致率≥0.76，锚错页（册1 p11，equal 0.17）被闸挡掉。详见 ai-team CV4/备用参校本重锚-1224/

## [0.12.26] - 2026-12-24

**指纹变更（对 v0.12.25）：只有写了 `faint_binarize` 的册整册过期；没写的册指纹不变。** 分层语料模型线（`context_layered`）本版不带。

- MINOR（CV1 12-24，CV0 定、CV2 审；**指纹变更：没写 `faint_binarize` 的册无；写了的册整册过期**（`ctx.raw_page` 读图变了，border_detect 起全部步骤），目标下一版（CV0 定 v0.12.26））：新册配置 `faint_binarize: [页号…]`／`faint_binarize_thr`（缺省 185）：点名页（如全上古文 023 的 29 页灰度淡印图，淡墨落在灰度 128–200，按 <128 算墨时字被判空）在 `raw_page` 读图（旋转后）按灰度<阈值转黑白，只换读进来的图、页图文件不动；没写的册和没点名的页产物逐字节不变（名单空时指纹无此键），写了 `ink` 的册不能再写它（报错）；写错格式（非列表、非整数元素、页号<1）一律报错不静默变空。`utils/faint_ink.py` 的像素判法只是扫描工具，不在读图时自动用。

## [0.12.25] - 2026-12-24

**写了两点列线（`vline_overrides` 里 `[x_top, x_bottom]`）的册要钉 cv v0.12.25 以上，旧版读到会参数校验报错。** 分层语料模型线（`context_layered`）本版不带。

**指纹变更（对 v0.12.24）：cell_shrink、align_ref、char_decide、cell_state、group_decision 起过期。**

- PATCH（CV2 12-24，CV0 定 B：#2903 之后 title_bar 再收一笔；**指纹变更：cell_shrink 起过期**，不加开关）：`cell_shrink` 里 title_bar 命中（單行小注整格只剩书名框上沿形的扁块）不再记空：留框、仍记 char，打旗 `scratch_suspect` 进待审（不再打 `scratch_only`，该旗不再产出）。起因：全上古 024:108:6:2 是「三」的末笔，与书名框上沿同形，被置空丢字。真书名框上沿留框后由整理本对位／人裁兜底。全库 title_bar 命中数见 PR 说明。
- MINOR（CV1 12-24，CV0 定；**指纹变更：无**，已登 code_equiv，001 前 30 页 border_detect 逐字节相同，目标 v0.12.25）：`border_detect.vline_overrides` 的元素可写成 `[x_top, x_bottom]`（x 从页右缘量，y 取本页上、下版框线 `top.y_at(0)`／`bottom.y_at(0)`），斜率由两点直接算、不借邻线；单个数写法逐位不变、可混用。起因：漏列页旧线倾斜本来就错，借斜率会让下半列偏三十多像素（全上古 023:17）。**旧版 cv 读到两点写法会参数校验报错（拒读，不会读错）**，写了两点的册配置要钉 cv ≥ 带这项的版。
- PATCH（CV4 12-24，CV0 审 #2899 提的：`circle_sub_line` 重建夹注段时把整理本行中间的空位压掉；**指纹变更：align_ref 起过期（与 #2899 同在 v0.12.24 内，没有新增的过期）**，无新开关）：夹注段里有圈号时，整理本 a／b 两行原来按「非空字」重排，没圈号的那一行（或圈号行自己）中间若有空位，后面的字会往前挪一格、a/b 两行错开；现在只去尾部补位、中间空位原样保留（`_row_keep_gaps`），字位数核对连中间空位一起算。解析器（光盘版、逐列本、`left_solo_line` 压平）产不出行中间有空位的夹注，汉书 8 册（15/26/38/40/41/42/45/46）进圈号补位的约 1670 个夹注段中间空位 0 段，汉书 41、45 对位逐页逐字节不变（217/143 页），所以只是加固；单测 2 条（旧代码下失败）。
- PATCH（CV2 12-24，CV0 定：#2902 之后 scratch_empty 再收一笔；**指纹变更：cell_shrink、cell_traits 起过期**，不加开关）：细长竖条（整格／夹注半格）一律不再记空，命中就留框（char）、打旗 `scratch_suspect` 进待审，去掉 #2902「一道直线记空」的例外（界栏线与字的残笔分不干净）；`scratch_only` 只剩单行小注整格书名框上沿（title_bar）一条路径，全上古 024:108:6:2「三」末笔走的就是这条（实跑确认），不在本改动内，title_bar 要不要同样改由 CV0 定。
- PATCH（CV2 12-24，CV0 定「blank_column_bars 缺省关」；**指纹变更：row_segment 起过期**（代码哈希，CI fp-change 实测 a4ffb06d→2068a6ed；缺省关不进 dump，`params_hash` 与此前缺省开逐位相同，参数哈希没变）；**行为变更：整列判空的条件回到不去竖条**，出过 v0.1 的册只标过期、不重跑）：`row_segment.blank_column_bars` 缺省 True→False。归因（同 cv 8962bfc、整册到 row_segment、8 册×基线／关）：开着丢真孤字 5 处（新唐书12 164:5「數」、133:3「燄」，脉经5 58:11「不」，汉书 38:59:2「谷」，全唐文 009「戶」），关掉多出的假框 20 个（后汉书02 6、三国志13 7、新唐书12 4、脉经5 1、史記42 4，全是列线／版框残墨），旧包验证它们都被 cell_shrink／定字拦下、不进书文。要重认的册不必再写 false；要开的册书层写 true。等全唐文046、全上古文023 的 bars-off 结果再合。
- PATCH（CV4 12-24，脉经 5:34:9；**指纹变更：char_decide、cell_state、group_decision 三步起过期（seed_admit_altcut 代码）**，没有新开关、没有新参数）：备选切法选列（`_pick_alt_cols`）的「墨高变异」门槛在备选整列明显更好时放宽。起因：人钉框的备选格表（脉经 YOLO 备选）开了 `cell_shrink.manual_ink_fit`（12-03 起缺省开）后框贴墨、各格框高差变大，墨高变异系数比旧框高，5:34:9 备选 0.154 对主切 0.114×1.2 被否，整列退回主切法（把夹注「一作」并成一格），读字错位、20 多格不放行；旧包第 34 页是 cv 0.10.35 产的（没有 manual_ink_fit），所以新包看着「变了」。新规：备选待审比主切少 ≥2、背书不少、冲突不多、对上整理本的字（`align_op=equal`）不少时，倍数 1.2→1.5（`ALT_CV_RATIO_STRONG`，仍受 0.35 绝对上限），其余列照旧 1.2。回放：脉经 5 全 58 页（旧包上游＋现行贴墨框）52 页有备选候选列，只有 5:34:9 一列改选，5 格（以嚏一痛作）回到旧包的字；脉经 2 前 44 页（另一批人钉框备选列）只有 2:16:7 改选（列头「其廣德大爲」不再排到列尾，「舊顛」回到「在巔」），汉书 38 129 页、三国志 01 100 页逐格不变。试过「改量备选格表原始框高」，比现状差（旧包选了的列被拒 2 列对 1 列、58 列结论变），没采用。
- PATCH（CV4 12-24，CV0 定：scratch_suspect 带标放行一律送审；**指纹变更：char_decide、cell_state、group_decision 起过期**（`seed_admit_cell_state`／`admit_gate` 代码），没有新开关、没有新参数、没有新疑问码）：cell_shrink 自 v0.12.24 起把细长竖条留框并打旗 `scratch_suspect`（备选列读 `alt_columns` 里同位置的旗），但放行闸原来不读它，带旗的框可能被直接放行。现在已放行、带旗的格（用户裁定的人裁钉 `evidence.pin_level=human` 除外，AI 钉／级别缺失的不豁免）退回待审，疑问码 `seg_defect`＋`scratch_suspect`、`evidence.seg_kind=frame_residue`。恒开、不分书。冻结包里没有该旗（汉书 41／脉经 2 回放 0 格翻转）。
- PATCH（CV4 12-24，CV0 令：合框扫 A1 档「一框吞两字」；**指纹变更：同上，char_decide、cell_state、group_decision 起过期**，无新开关／疑问码）：`tall_box` 闸——已放行格、`cell_type=char`、框高 ≥1.5×本列（去首末格、≥5 格）中位数且 ≥1.12×前侧或后侧各 3 格的中位数（任一侧矮就算）、整理本字空（`align_ref` 文字对位与坐标对位都没有）→ 退回待审，疑问码 `seg_defect`＋`tall_box`、`evidence.seg_kind=merged`；用户级人裁钉不动。和原 `seg_box_check` 的 `tall`（>1.6×页 period，不看整理本，缺省关）并存：后者在 A1 放行格上只拦 7/18，且史記卷首大字题会误中，本闸按整理本字空收紧。恒开、不分书。回放（A1 放行格，各册现行包）：脉经 2/3/4/5/6 共 56 格拦 54（漏 2：一格该包不是高框，一格框高比 1.4979 差 0.002），三国志 01 的 10 格拦 8（漏的 2 格是列首连着的高框）；汉书 38／40／41／45、史記 03 共约 13.5 万放行格 0 翻转；全上古文 001（31,837 放行格）翻转 4（看图都是卷题页大字题里的单字，误拦）。

## [0.12.24] - 2026-12-24

**指纹变更（对 v0.12.23）：row_segment、cell_shrink、cell_traits、glyph_candidate_late、align_ref、char_decide、cell_state、group_decision 起过期。** 分层语料模型线（`context_layered`）本版不带。

- PATCH（CV4 12-24，#2899；**指纹变更：align_ref 起过期**）：夹注一行圈号一行字时整理本在圈号位补空位，后一格的字不再落到圈上（汉书 41:10:6 差一格）。随 `coord_circle_ext`，无新开关。

- PATCH（CV2 12-24，CV0 定：#2902 之后 scratch_empty 再收一笔；**指纹变更：cell_shrink、cell_traits 起过期**，不加开关）：细长竖条（整格／夹注半格）一律不再记空，命中就留框（char）、打旗 `scratch_suspect` 进待审，去掉 #2902「一道直线记空」的例外（界栏线与字的残笔分不干净）；`scratch_only` 只剩单行小注整格书名框上沿（title_bar）一条路径，全上古 024:108:6:2「三」末笔走的就是这条（实跑确认），不在本改动内，title_bar 要不要同样改由 CV0 定。
- PATCH（CV2 12-24，CV0 定「blank_column_bars 缺省关」；**指纹变更：row_segment 起过期**（代码哈希，CI fp-change 实测 a4ffb06d→2068a6ed；缺省关不进 dump，`params_hash` 与此前缺省开逐位相同，参数哈希没变）；**行为变更：整列判空的条件回到不去竖条**，出过 v0.1 的册只标过期、不重跑）：`row_segment.blank_column_bars` 缺省 True→False。归因（同 cv 8962bfc、整册到 row_segment、8 册×基线／关）：开着丢真孤字 5 处（新唐书12 164:5「數」、133:3「燄」，脉经5 58:11「不」，汉书 38:59:2「谷」，全唐文 009「戶」），关掉多出的假框 20 个（后汉书02 6、三国志13 7、新唐书12 4、脉经5 1、史記42 4，全是列线／版框残墨），旧包验证它们都被 cell_shrink／定字拦下、不进书文。要重认的册不必再写 false；要开的册书层写 true。等全唐文046、全上古文023 的 bars-off 结果再合。
- PATCH（CV4 12-24，脉经 5:34:9；**指纹变更：char_decide、cell_state、group_decision 三步起过期（seed_admit_altcut 代码）**，没有新开关、没有新参数）：备选切法选列（`_pick_alt_cols`）的「墨高变异」门槛在备选整列明显更好时放宽。起因：人钉框的备选格表（脉经 YOLO 备选）开了 `cell_shrink.manual_ink_fit`（12-03 起缺省开）后框贴墨、各格框高差变大，墨高变异系数比旧框高，5:34:9 备选 0.154 对主切 0.114×1.2 被否，整列退回主切法（把夹注「一作」并成一格），读字错位、20 多格不放行；旧包第 34 页是 cv 0.10.35 产的（没有 manual_ink_fit），所以新包看着「变了」。新规：备选待审比主切少 ≥2、背书不少、冲突不多、对上整理本的字（`align_op=equal`）不少时，倍数 1.2→1.5（`ALT_CV_RATIO_STRONG`，仍受 0.35 绝对上限），其余列照旧 1.2。回放：脉经 5 全 58 页（旧包上游＋现行贴墨框）52 页有备选候选列，只有 5:34:9 一列改选，5 格（以嚏一痛作）回到旧包的字；脉经 2 前 44 页（另一批人钉框备选列）只有 2:16:7 改选（列头「其廣德大爲」不再排到列尾，「舊顛」回到「在巔」），汉书 38 129 页、三国志 01 100 页逐格不变。试过「改量备选格表原始框高」，比现状差（旧包选了的列被拒 2 列对 1 列、58 列结论变），没采用。
- PATCH（CV4 12-24，MBJ D-MBJ1 朱楓林集册 2 判停「整列没对上」；**指纹变更：align_ref 起过期**，排 v0.12.23，CV0 切版）：`align_ref.gap_hint` 页首／页尾缺口也给参校字提示。原先只给「两个实锚之间」的等长缺口，页边整列（右缘第 1 列、左缘末列）读成乱字时两头都没有锚，整列没有对位字、落 seg_page_unaligned 判停；现在页首缺口载体格数＝窗口首锚前字数、页尾缺口载体格数＝最后一个锚到参校块（语料一行）末的字数才给（`window_block_ends` 用 `ref_lines` 行界；锚正好收在行末时取下一行，对应末列单列成一行的页），只写 `ref_hint`＋`cell_ref_kind=gap`，不写 `chars`、不单独放行，待审原因按 ref_gap（参校有字、没对进链）、不再报 S01／S02。无新开关。页首尾位置只有一侧锚，不如两锚之间稳：机器字≠提示字、且库首位分≥0.94 的页首尾格不给提示（`EDGE_CONF_MAX`，机器有高把握时信机器；册 2 真错放 6 格库首位分都≤0.93）。回放：朱楓林集册 2 新增提示 214 格／21 页（原判停名单 16 页中 12 页页边列现在都有参校提示；但其中 10 页的页边列框宽异常——列宽中位/他列 p6 0.54、p42 0.61、p56 0.48 框只罩半个字，p3/5/9/34/39/51/55/70 为 1.33–1.48 框含边线——是 CV2 的切分缺陷，提示只是不再让它们落 S01 判停之外多给一个点校候选，不修切分；只有 p19、p69 是纯对位问题；p5、p20 是边列漏切一格、p60 只是列内 4 格 replace，交 CV2），原自动放行转待审 6 格（看图 3 格确是错放：議→義、勿→余、磯→幾；另 3 格切框含边线）、没有任何格因新提示变成放行；汉书 38 册 15 格／5 页、三国志 01 册 26 格／7 页、康熙 03 册 1 格／1 页、全上古文 001 册 0 格，三册里原已放行的格（17 格）都与提示一致、一格不转待审，全量测试通过。
- PATCH（CV1／CV0 12-24；**指纹变更：无**，缺省开不进 dump）：`border_detect.head_raise_notch` 从退役常量恢复成参数，缺省仍开，书层／页层写 false 可关。起因：汉书 47:20 上框被它下移压到列首字。
- PATCH（CV2 12-24，v0.12.17 起缺省开的 `cell_shrink.scratch_empty` 判据收紧，**不加开关**；**指纹变更：cell_shrink、cell_traits 起过期**）：细长竖条不再一律记空。只有「一道直线」（墨 ≥92% 落在一条竖带里、外接框宽 ≤2.2 笔粗、逐行宽最大 ≤2.05 倍中位）才记空、旗 `scratch_only`（界栏线、点线）；带分叉／撇／点的留框（char）、打旗 `scratch_suspect`，经 `cell_traits`（blank 0.6）和 `instance_quality` 疑似层进待审。起因：脉経 2:23:5:12b「中」左半（竖＋腰撇＋点）v0.12.17 起被判划痕置空。正例：868 范围 180 页 v0.12.23 命中 13 格里 11 格界栏线／点线仍置空，3 格转待审；全上古 024 八页 39 格里 8 格字笔（大字拆半格的竖笔）转待审。title_bar（單行小注整格书名框上沿）不动。
- PATCH（CV0 12-24；**指纹变更：无**，缺省开不进 dump）：`border_detect.bottom_lock_reslope` 从退役常量恢复成参数，缺省仍开，写 false 可关。起因：开关两臂对照里新唐书 12:156 开着下框线被拧斜（没丢字）。
- PATCH（CV3 12-24，3c `font_rerank` 加 `font_rerank_keep_top1`，缺省关；**指纹变更：glyph_candidate_late 起过期**（代码哈希：按需步的沿用键表加了本键；缺省关时产物不变）；`glyph_candidate` 无变更，缺省关时不进指纹，`code_equiv` 汉书01、朱楓林集1 各 6 页 glyph_candidate 逐字节同）：开着时 `font_rerank` 重排不动原首位，只重排其余，且分不超过原首位原分；用于消掉 `font_rerank=max` 唯一的代价（首位被换掉）。bench `read-3c-cands` 认 `font_rerank_keep_top1`。
- PATCH（CV3 12-24，开关清理批 4；**指纹变更：无**，`check_fp_change` 0 步变，退役键补回原值 true、全库 1365 册 × 39510 步次 params_hash 0 差）：`glyph_match.exclude_self`（恒摘自己）、`batch_knn`（恒整页合批）退役成常量，登记在 `core/retired_params.py`；册配置写 true 照常读（丢掉），写别的值报错。`code_equiv`：汉书01、朱楓林集1 各 6 页逐字节同。
- PATCH（CV2 12-24，开关清理·切字第七批，**指纹变更：无**——缺省开本来不进 dump，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv（刻本全唐文 053＋抄本后汉书 05 各 20 页）；CV0 同意）：`cut_gate.jiazhu_lone`／`jiazhu_lone_roster` 收成固定开（代码常量），退役键 2 个；写 false 的配置或运行覆盖会报错「这个键已退役，删掉这一行即可」（全库各册写的都是 true、近 7000 单交单没有带它的）。
- PATCH（CV2 12-24，开关清理·切字第六批，**指纹变更：无**——缺省 360 本来不进 dump、`head_extend_rev` 一直带，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv（刻本全唐文 053＋抄本后汉书 05 各 20 页）；WYG 同意）：`column_warp.head_extend` 收成代码常量 `HEAD_EXTEND = 360.0`，退役键 1 个（`core/retired_params.py`，写 360 照读、写别的值报错）。
- PATCH（CV0 12-23，开关清理·定字第一批；**指纹变更：有，align_ref 起过期（代码哈希），合前按逐字节比对结果登 code_equiv**）：align_ref 八个固定开的开关退役并删掉关的分支：agree_as_unsure、alt_more、coord_neighbor、coord_ref_hint、edge_noref、gap_hint、gap_noref、lib_gate。书层写 true 照读不报错，写 false 报错（core/retired_params.py）。
- PATCH（CV4 12-24，CV0 定排 **v0.12.22**，不进 v0.12.21；全唐文 27 册 `lane_end` 拦了 89 格「一」，其中 53 格是夹注 a／b 半格列首「一作…」的真「一」；**指纹变更：char_decide、cell_state、group_decision 起过期（代码哈希：`seed_admit_cell_state` 的一横扁条闸）；没有新开关**）：`flat_bar` 的 `lane_end`（列首／列尾格 h/mh<0.15）对**夹注半格（sub=a／b）且有整理本字**的格不再判；主列照拦，thin／narrow／long_bar／thick_bar 不动，整理本读失败时仍按 lane_end 拦。回放：新旧代码对比全库当前 ★ 包（全唐文 27、后汉书 32、汉书 53、史記 19 册＋全上古文 001／023／024，汉书 0 变），拦截只少不多（新增拦 0），放开的 58 格（全唐文 50、全上古文 6、后汉书 1、史記 1）1 倍原图逐格看过全是真「一」；全上古文 001 框渣 24 格拦截不变；CV2 提的汉书 3 个窄横条（23:4:7:3b、35:115:8:19b、35:11:2:19a）本来被 thin／narrow 拦，仍拦。同时登记主列 2 格真错（全唐文 094:112:9:19、060:92:9:19 印章上边框）已交书线。测试：`tests/decide/test_flat_bar.py`。证据：ai-team `domain/CV/CV4/一横放行回放-1224/`。
- PATCH（CV4 12-24，CV0／协调者定排 **v0.12.22**；**指纹变更：char_decide、cell_state、group_decision 起过期（代码哈希：`seed_admit_cell_state` 的扁条闸）；没有新开关**，并进 `flat_bar_veto`）：扁条闸加竖条判据 `vbar`——放行字是 十／卜、非人裁、字框宽高比 <0.3（只剩一竖）→ 退待审（疑问码 `flat_bar`，`evidence.flat_bar=["vbar"]`）。全库当前★包只读回放 42 格：必拦 11 格里 10 格拦住（1 格人裁不动）；其余 31 格逐格 1 倍原图看过（23＋6＋2＝31），23 格是别字一笔／版框线／墨渣（真错），6 格字对框只包竖画、退审一次，2 格拿不准。上、丶、亅、丨不动。测试 `tests/decide/test_vbar.py`；明细 `doc/4-定字/扁条闸.md`、ai-team `domain/CV/CV4/竖条判据-1224/`。
- PATCH（同义异体守卫 PR #2893 c5296067e，12-24，随 **v0.12.24**；**指纹变更：char_decide、cell_state、group_decision 起过期**（`check_fp_change` c5296067e~1→c5296067e：default、keben 版式都是这三步）；没有新开关）：`char_decide.variant_tie_gap` 缺省改 1.0——放行字＝整理本字≠库首位、互为异体、库没判 same 的格一律退待审（疑问 `variant_tie`），所有通道；书层 `follow_ref`／`ref_carved_pairs`／codepoints 同码对豁免，出过 v0.1 的册不重跑。（CHANGELOG 条目 12-24 CV4 补记：原提交只在提交说明写了「随 v0.12.24」，漏登这一行。）
- PATCH（CV0 12-24；**指纹变更：无**，只动 `eval/`）：`read-3a-e2e` 多记一项「错 same·全部格」。原「same 错格／精度」不含 hard_pair 与体检标记格，史記 near_shape 回放因此漏报 1 格新错（汇总 0→0）。
- PATCH（CV0 12-23；**指纹变更：无**，只动 `eval/`）：`read-final` 的 `--params` 只收它真读的键（`glyph_analyzer.topk`、`glyph_candidate.topk／fam_top／fam_after`）；`enabled`、`font_rerank` 等传了两臂会一样，现在直接 failed。

## [0.12.23] - 2026-12-24

- **范围**：只收切分修复（协调者定）。守卫 #2893、font_rerank #2892、#2895、竖条闸、revgate、开关清理、context_layered 排 v0.12.24。
- **指纹变更（对 v0.12.22）：cell_shrink、cell_traits 起过期**；版框、列、格不过期。
- PATCH（CV2 12-24，#2897）：列尾夹注格被 `layout_char` 放行后，拆 a/b 不再套「半格孤『一』」放行名单（名单为空会把两半都跳过、退成整格空框＋`lost_patch`，字丢；例三国志 14:112:3:21a/b）。
- PATCH（CV1／CV0 12-24，#2896；**指纹变更：无**）：`border_detect.head_raise_notch` 从退役常量恢复成参数，缺省仍开，书层／页层写 false 可关（汉书 47:20 上框被它下移压到列首字）。

## [0.12.22] - 2026-12-24

- **指纹变更（对 v0.12.21）：只有 border_detect 起过期**（row_segment 的修复登记为等价）。
- **发版要注意**：
  - **不要用本版批量重切或重认已出版的书**（丢框三处开关的全字格扫描还没出来）。
  - 023：书层写 `params.border_detect.bend_outlier_px: 0`，与升版本同一次提交；钉的 cv 低于 0.12.22 的册不能写（旧版抛 RetiredParamError）。
  - 汉书 47 册 p20 天头字：册配置写 `hline_hints: {20: {top: 140}}`。
- **已知问题**：汉书 36:62:2、38:59:2 仍会丢框（v0.12.21 起已有），用整列钉补；001 的 74 页要书层 `vline_overrides`。

- PATCH（CV2 12-24，修 v0.12.17 起的回归：脉经 2:69、3:18 整页 `ValueError: grid_bounds 要 21 条格线，给了 22`；**指纹变更：row_segment 起，代码哈希；产物仅在原来整页失败的列上变（原来出不了结果），其余逐字节不变，待 CV0 定是否登 code_equiv**）：`boundary_net_mixed` 缺省开（9acb93a70）后，字间判官在试切结果上挪线，试切格线比 `n_body+n_raised+1` 多（夹注拆格等）时原样当 `grid_bounds` 重切而抛错；现在条数对不上就不挪线（`row_segment._bnet_bounds_fit`，＝v0.12.16 缺省关时的结果）。不加开关。
- PATCH（12-24，CV1，**版面**，**指纹变更：border_detect 起过期**，仅 column_grid 书实际变）：①`border_detect.col_ink_recenter` 缺省改回 0（关；写 0.07 才开）；②离群折线护栏 `bend_outlier_px` 从退役常量恢复成参数（缺省 36 开，不进 dump；缺省 dump 与 v0.12.20 相比只少 col_ink_recenter_rev），只在全上古文 023 册层写 0 关（008、020 的线靠它，不写套书层）。原因：v0.12.17 起缺省开的重定和 v0.12.20 的护栏在全上古文 023 的 20 个重定页里让 17 页夹注大减、p10 首列、p55 末列整列丢（重定把边列收窄成版心；护栏把夹注列的线退回直线位），两处都关与 v0.12.16 逐项相同（CV2 四臂表，ai-team domain/CV/A22/全上古文023重定20页三臂对照-1224/）。脈經 5:46 等靠护栏的书不变（脈經 01/1/5 册 yaml 各写 `column_grid: true`（册层），汉书 52 册、全上古文也是，所以不按网格书一刀切）。023 p4 原线被出口闸拒，要书线钉线；001 p74 若退步同样钉线。

## [0.12.21] - 2026-12-23

- **组成**：rc＝dev cb0de1154 再摘 1cf80f70c、5c1f43fbd、82e4961e0、a98823117、4b846add6、5e4bf8ca0、74aedca9a。不带 context_layered（07927e590）与 v0.12.22 的开关清理等。底库 b47（与 b46 逐文件相同）。中心库 rev 3459505（GM2 补标 420 条之后；刻例在中心库表里，跑单读现值，这个号是本版验收用的刻例快照）。
- **指纹变更（对 v0.12.20）：glyph_match、glyph_near、char_decide、cell_state、group_decision、border_detect_gate、decide_gate 起过期**；另有开着 `col_ink_recenter`／`row_segment` 相关项，见各条。
- **升级要做的**：
  - 钉底库的书改钉 b47（否则 CorpusDrift）；执行机配 guji-manager ≥0.8.129（字块缓存按书分目录；待核 0 字页写结果不再失败）。
  - **从旧包换版一律带 `--force`**（旧包没记图摘要，只改图的改动仍可能整页沿用旧结果）。
  - 全上古文、史記、殿本重切前，先在现行 main 包上 `guji uid anchor-fill <册> --ai --write` 补框并推库。
- **已知问题**：**夹注多的书先别用 v0.12.17–21 从切分起重跑**（v0.12.17 的 `col_ink_recenter` 缺省 0.07 与 `bend_outlier_px` 护栏会切坏部分夹注，例：全上古文 023:10）。修复排下一个 PATCH。
- **已知问题（发版后补记）**：脉经册 2、册 3 用 v0.12.17 起的版本从切分起重跑，有页整页报错（`row_segment`：grid_bounds 格线条数不对，例册 2 p69、3:18）；等 v0.12.22。

- PATCH（CV0 12-23，CV2 报；**指纹变更：无**；随 v0.12.21）：只改图的重算——上游记着图摘要、下游旧条目没记的页判过期重算。此前按「未知」跳过，旧包换版不带 `--force` 时会整页沿用旧结果（全唐文 020 抽 30 页有 22 页不同、定字差 20 格）。上游图本身没重写过的页仍按旧样跳过，所以**从旧包换版一律带 `--force`**。
- PATCH（CV0 12-23；**指纹变更：无**；随 v0.12.21）：图像缓存——带页戳读时没戳的图不认、当场重算（本实例自己刚写的照认）；清整页缓存时连这页的戳一起摘。执行机多张单共用缓存根、按册号分目录，单被杀或页失败留下的别书字图原先会被当本书的读走。
- PATCH（CV0 12-23；**指纹变更：有，char_decide、decide_gate 起过期**；没有新开关）：无框的 **AI 钉**（level=ai）不再拿图兜底——没有 u 时只剩旧格号，同号现格多半是邻字、图像又像会误判通过（全上古文 001–003 认错 12 格）。比不了的回待审（绑定行 `why=ai_no_image`，裁于现行切分之后的照旧按号用）。补过 `~u` 抄件的无框无 u AI 原件整条不再用（绑定表与 `human_chars` 都跳过），同一裁定只按 `~u` 生效（抄件的 u 在账里查不到、本页没账时也回待审，不按抄来的旧格号比图）。人裁（含会员票）与带框的钉不变。测试：tests/feedback/test_ai_pin_no_image_fallback.py。
- PATCH（CV0 12-24，CV2 报；**指纹变更：无**（`check_fp_change` 为准）；随 v0.12.21）：格级复用（glyph_match、rare_candidates）要求字块图摘要两边都记着且相同，旧基底没记摘要的页整页重算——框没动、只清了界行的格不再照搬旧识字结果。`--force`／任务单缺省本来就不复用。
- PATCH（证据计分线 12-23，PR #2870，CV0 发版前补记；**指纹变更：有，从识字起过期**，以 `check_fp_change` 为准；随 v0.12.21）：①A8：库刻例 `evidence.level=ai` 的不当人裁（人裁通道、共识计数、近形决胜、借库、铁证匹配器），`level` 缺失照旧按人裁；②来源事件真撤掉的刻例不当人裁（页表 rev 不符、格号迁移一类 stale 仍算）；③影子升档：AI 判或已撤刻例不能放行，但按旧口径会升 same 的格照查 stages 路由、`open_set`、`guard_pairs`，只拦不放；④`align`／`match`／`context` 老刻例来路标签归 `auto`（只改标签）；⑤收尾闸 `pair_clf_opposite`（B14，缺省开）：库首位替换了整理本字，而 3b 终判档与整理本同指另一形 → 退审。
- PATCH（CV0 12-23，协调者定；**指纹变更：无**，只动 `eval/`）：`guji bench run` 收到这个 bench 用不上或不认识的 `--params` 键直接 `failed`，不再静默忽略（以前两臂会一样、看着像「无差」）。每个 bench 在 `BenchSpec.params` 声明自己认的键，缺省不收。
- 修：并行 worker 同时判到一页字块缓存过期时一起删图，后删的 `FileNotFoundError`、整页记失败（`products/cache.py`；v0.12.20 同样代码）。
- PATCH（CV1 12-24，CV0 定 v0.12.21；**指纹变更：border_detect 起过期**，只对开着 `col_ink_recenter`（缺省开）的册，`INK_CENTER_REV` 6→7，出过 v0.1 的册不重跑）：`seg.ink_center` 给重定加护栏——重定前内界行沿线「有墨」占比（中位数）≥ `COVER_OK_MIN`＝0.45（旧线本来就贴着真界行，哪怕中段有断口）就整页不重定，不按书开关。缺陷例脈經 1:36（界行中段 40–55% 断口，重定把 11 条内界行整体挪 26–40px 离开真界行，沿线墨覆盖 0.64→0.16；v0.12.17 缺省开 0.07 起）。影响面：本机脈經 01 册 66 页只有 p36 一页受影响（恢复）；全上古文 023 要重定的 19 页（重定前该值 ≤0.34）护栏后与原重定逐位同、收益全在；全上古文 003 前 60 页、CV2 抽样 390 页本就 0 变（护栏只会少动不会多动）。
- PATCH（CV4 12-23，全上古文 008／020 换包核对：`ref_lib`／`context` 放库里的异体字、整理本才是刻的字——霍→靃、眾→衆、壽→夀、隱→隠、歷→厯，两册能判的 20 格全错；**指纹变更：有，char_decide、cell_state、group_decision 起过期（代码哈希），无新开关**）：放行字≠整理本字、两字语义同（异体）、库判不是 same，且通道是 `ref_lib` 或 `context` → 退待审，疑问码 `ref_lib_variant_unsure`（待审原因并进 `ref_lib_variant` 那组异体原因，补放通道 edge_pair／follow_ref 不放回，进 `_LANE_HARD`）。库判 same 的异体放行、match_ref／match_replace 放整理本字本身都不变。本机旧包（后汉书、汉书 4 册、康熙 03 04、脉经 6 册、三国志）同条件共 26 格／约 46 万放行。原先「可信双向边／margin 过线照放」的 4 条测试改成库判 same 才放，库判 unsure 的补了反例。测试：tests/decide/test_seed_admit_ref_lib_variant_unsure.py。
- PATCH（CV1 12-23，全唐文 062:189／024:154／032:68 三页卷末短页丢正文、全上古文 001–024 约 32 页同类；**指纹变更：border_detect_gate 起过期（页型判定变了，随 v0.12.21，CV0 定；出过 v0.1 的册不整册重跑，用页级补跑）**；没有新开关）：`border_detect_gate` 页型判 label／cover 时，原先只在「完整等宽栏格且每条界行从上到下一半行有墨」才救回按正文走；只有 2–3 列字的短页界行淡而断，过不了这道覆盖门槛，整页被跳过、字全丢。加一条判据 `_long_rule_grid`：探出的竖线（列数仍须等于版式列数）里，原图上附近有 ≥ 版框高×0.2 竖向连续墨段的 ≥6 条，或 ≥0.1 倍的 ≥10 条，就按正文走，flag `page_type_grid`（文字注明是长竖线救回）。书签、书衣、职名页是一条竖长带，数不到这么多条；插值补的线、框线残留在原图上没有墨段，不算数。验证：正例 21 页（全上古文 18＋全唐文 3）全救回，反例 93 页（后汉书 37 label、脈經 35、三国志 19、全上古文 2，看图核过书签／书衣／职名）只多放行 3 页，都是有界行没字的空栏框页或卷题页（按「有界行＝正文」放行无害）；真跑闸：全唐文 062:189、024:154、全上古文 003:51/67、023:156 由 label 改判 body 并过闸。受影响页（会改判）：全唐文 062:189／024:154／032:68、全上古文 001–024 约 32 页、朱楓林集 2:80；离线另有会放行的空栏框页脈經 1:36、全上古文 007:93（放行无害）、三国志 06:176（真卷题页，本来就被 `_full_grid` 救回）；全上古文 001:15 数到 5 条、不放行。**其余页产物逐字节不变，只显示指纹过期；出过 v0.1 的册不整册重跑。** 阈值余量很小（全唐文 032:68 刚好 6 条、全上古文 023:156 靠 0.1 档 12≥10），样本小，上新架构前用全库 label／cover 页再验。数据与脚本见 ai-team `domain/CV/A21/短页判label-1223/`。
- PATCH（CV0 12-23，GM4 提、用户在决定卡上选「照 12-05 落字」；**指纹变更：无**（`check_fp_change` 为准）；随 v0.12.21）：网站「切坏」一类票带的字怎么算（`core.voters.seg_vote_char`，与 manager d4cc48a8 同口径）：页面默认给的字（`pick_src` machine／preselect）不算；用户本人点选的（cand／alt／custom／symbol）照落，与页面现字不同也落；别人的票、没有 `pick_src` 的旧票仍按「与现字不同不落」。本人＝本人匿名号或票上角色 admin；取代 f24571a43 的口径。同格仍取最新的裁定。
- PATCH（CV3 12-24，汉书圆圈标「宋」的刻例拿走识字首位；**指纹变更：glyph_match、char_decide、decide_gate 起过期**（`seeding` 在 `seed_admit` 的 code_deps 里；glyph_match 因 `db_fingerprint` 并入标记集合而变），与 cv3/self-cell-by-u 同版）：3a 建匹配器时跳过准入证据 `evidence.gold_pending=true` 的刻例（金标待更正：字或图有疑、等人重看；人裁事件和准入行留着，去标记即恢复）。限制：借库装载不装别书 admissions，借进来的别书刻例打标无效；标记集合并进 `db_fingerprint`（有标记时追加 `|gp=`，无标记逐位不变），无标记的库 `db_fingerprint` 值不变。
- PATCH（CV2 12-23，全上古文 001 目录页「西漢文紀二十四卷」的「二」「三」被切成 2–3 个单横格、每格读成「一」；**指纹变更：row_segment 起过期（代码哈希，`impl/keben/roster_segment` 在 row_segment 的 code_deps 里，check_fp_change 逐版式确认：default／keben／free／print／plain 都变，wenben 不变）——所有不走 `seg_impl: wenben` 的册（全上古文、全唐文、殿本、康熙、脉经、纳兰词等，不管有没有职名页）row_segment 起都过期，史記、汉书、后汉书、三国志（文渊阁组，独立副本）不变；出过 v0.1 的册只是显示过期、不重跑；产物逐字节不变的页不改；没有新开关**）：职名页分支 `_merge_frags` 原来只认上下碎块（间隙 < 0.35em），「二」两横间空 0.3–0.5em 并不上。新增横画带并字：两侧都是横画带（带高 ≤ 0.3em、宽 ≥ 0.4em）、间隙 < 0.6em、并后总高 ≤ 1.0em、最多 3 横才并；真「一一」「一二」相邻（横间隙 ≥ 0.7em）够不着。回放：全上古文 001 职名页 p22–41＋p28/29/31 共 31 处、004/012/003 共 28 处、康熙04 p7 1 处，合并后全部看图是真「二」「三」，没有误并，其余列逐格不变（阈值只靠全上古文加康熙一处回放撑着，真「一二」相邻样本仅 001:29:5 一处；考题：「二二」「二三」相邻新旧都并错；全唐文、殿本、脉经没做图上回放，打 rc 时各取一页含「二」「三」的职名页重切看图）。单测 `tests/impl/test_roster_segment.py` +4。文渊阁组的同型靠整理本的 `roster_frag_fix`，本改动不碰。
- PATCH（CV4 12-23，汉书圆圈 ○ 被字形库里圆圈「宋」刻例放成「宋」，A20 清单 247 格；**指纹变更：char_decide、cell_state、group_decision 起过期（随 v0.12.21，CV0 定；代码哈希：seed_admit 新增 `_ring_guard_pass` 与 `utils/symbol_guard` 进 code_deps）；没有新开关、恒开**）：定字收尾新增圈形守卫（紧跟 `symbol_shape`）：已放行、非人裁、放行字不在 `○〇◯口囗□日曰四` 的格，字块图判为圈（CV3 `utils/symbol_guard.classify_symbol`＝ring，断弧也算）时不再当字放行——整理本此位无字或是符号→改放 ○（通道 `symbol_shape`，`evidence.ring_guard.via` ref_empty／ref_symbol）；整理本字落在圆圈格而下一格（同列同半格）的最终字或库首位恰是它（参校错开一格）→改放 ○（ref_shift）；其余退待审（doubt `symbol`，hold）。不碰人裁、occluded／excluded 格；字块读不到只跳过。汉书 38–42 离线回放翻转 241 格（逐格看图全是圆圈或断弧；清单外 1 格 41:3:6:20b 圆圈放成劉），全唐文 024 整册 50155 格翻转 0。证据：ai-team domain/CV/CV4/圆圈检测-汉书-1223/。
- PATCH（CV0 12-23，CV2 报；**指纹变更：无**，新旧产物一页不过期）：只改图、数值不变的上游改动（如 `column_band.side_cut_keep_blobs`）原先传不到读图的下游。产图步（column_warp／column_crop／column_band／column_end／free_to_cells／cell_shrink／table_chars）现在把每页图的内容摘要记进 manifest，读图步记下读到的那份，两边都有且不同才判过期（「上游图变了」）；旧条目没记按未知、不过期，所以本版之前的产物遇到只改图的改动仍要 `--force`。缓存页戳与字块链指纹同时带上图摘要；格级复用在上游图变了时不复用。
- PATCH（CV0 12-23；**指纹变更：char_decide 起过期**；没有新开关）：定字时任何 AI 批次都不再压过人裁，包括原放行名单（`confirm-recheck-*`、`confirm-ya-*`、`r65-diff` 等）和 `payload.override_human`。口径：本人裁定＞已确认读者票＞AI；用户看过并批准的 AI 改字写 `level=human`，按时间取最新（`glyph_codepoint_unify` 照此记）。冷启动字卡种子不算对格的人裁，仍可被 AI 压。中心库新旧代码对照只变 28 格（全唐文 27、史記 02 册 1）。配 manager land-web 同改。出过 v0.1 的册不重跑。

## [0.12.20] - 2026-12-23

- **组成**：rc＝dev 04be1e9f，**撤回 f24571a43**（切分档票带字口径，仍等用户在 GM4 卡上点；dev 上保留）。底库 b46。配 manager ≥0.8.112。
- **指纹变更：cell_shrink、cell_traits、glyph_match、glyph_near、glyph_candidate、glyph_candidate_late、glyph_final、table_pre、char_decide、cell_state、group_decision 起过期**（对 v0.12.19；横画误剥修复、清边保顶横、开关清理、按需 3c 转正合计只过期一轮）。
- 开关清理：163 个退役键（`core/retired_params.py`，写了同值的配置照读、生效值不变）。
- PATCH（CV3 审、GM2 修；指纹 0 步变）：从中间步起跑、铺底包的单不再被底包预检误判「底包过期」整册拦下（`base_check` 切片含 from_step 之前全部步）。
- 已知局限：表格页「未触发」分支没有实跑覆盖（汉书10 table_pre 7 页 535 格两臂 0 差）。
- 已知问题（v0.12.17 起就有，本版未修）：`column_geometry.col_ink_recenter` 缺省 0.07（7cde98d25）会把个别本来对的竖线重定坏，已知脉经 1:36；9 册 390 页开关对照竖线零变化，字貫、殿本、史記15 等未量。护栏进 v0.12.21。
- 升级要做的：钉底库的书改钉 b46（否则 CorpusDrift）；配 guji-manager ≥0.8.112。
- PATCH（CV2 12-23，CV0 指出的缺口：模型切法换列时人打的「非字」「切坏」标记；**没有模型切法的册产物逐字节不变，登 code_equiv；没有新开关**）：①人判非字／图形／残损／认不出的格算进 `_human_lost` 护栏：换过去要有框重合 ≥0.5 的格带同一条裁定，「非字」另许新切法在那里不出字格；落不住的整列不换。②人标切坏／裁坏的格不挡换列（本来就是请重切的）；换后由 `model_marks_pass` 把标记接到相交最多的新格（没有相交的取最近的），送待审，`evidence.recut_mark` 记原格号、理由和人当时给的字；机器闸（`gate:`）标的随新框重判、不搬；框没变的照旧排除。③新切法的格只因格号相同挂上排除标记、框对不上的，放回待审（`evidence.mark_by_key_only`），免得好字被静默排除。④逐字对齐的页补两道只收紧的护栏（全上古文 008 重切 350 列、换 35 列，看图错 4 列，加后 4 列都不换、其余 31 列照换；020 换的 9 列照换）：已和整理本相合的有墨格，模型没盖住的不换（`model_dropped`，008:168:13 列尾「一」）；现行一字一格全对上、模型却多出没对上的格的不换（`model_loose`，008:72:1「府」劈两格、008:89:13 与 008:167:7 压着下版框）。⑤两份切的是同一批字（字格一样多、一对一框重合过半）就不换（`model_same`）：008 有 19 列只差边线几个像素，换过去框变了的格要重新退审，放行反而少 20 格；加后 008 只换 12 列。⑥④的「不许漏」再管夹在模型字格中间的有墨格，不管它对没对上整理本（框线渣只在列两端）：020:27:4 两行小注的头一对「引□」模型没出格、换过去就没人认了。
- PATCH（CV2 12-23，全上古文 020 换包核对时发现；**没有同时写两个键的册产物逐字节不变，登 code_equiv；没有新开关**）：册声明 `reference_profile: {default: text}` 时，`align_ref.anchor_neighbor`（锚不住的页借邻页外推）一直不生效：邻页只要声明了参照形态就跳过。改成只跳过无参照（`none`）的邻页。020:14 整页 230 字重新对上整理本。
- PATCH（CV0 12-23；**指纹变更：无**）：撤回 `block_detect.banxin_pick`／`banxin_grid_tol` 的退役（2847）：字貫册1 当天起整册写 `banxin_pick: grid`，删了会让该册跑不起来。参数和 grid 分支按原样恢复。
- MINOR（CV3 12-23，CV0 同意转正；**指纹变更：有**，从识字起过期，搭 v0.12.20；第三步产物 glyph_candidate／glyph_analyzer／glyph_final 不逐字节同、不登 code_equiv，第四步各步产物逐字节不变）：3c 按需触发转正——`glyph_candidate_late`、`glyph_final` 缺省开，全格 `glyph_candidate` 缺省关（二选一，预检拦）；备选列（定字挑中的备选切法）同样按需。四册（朱楓林集1、汉书10、三国志08、后汉书05）沙箱两臂 char_decide 放行／字／通道逐格全同。**`read_3c` 不删**（脉经 2–6 在用，MJ 核完 283 格 rare_ref 放行只错 1 格）；走哪条路由代码推出（`glyph_candidate.route_3c`，CV4 定的三条，按序）：①`glyph_analyzer` 关着→不跑按需、全格照书配置（史記／殿本／四庫總目 141 册现状不变）；②`read_3c` 开着→全格（脉经 2–6，参数与指纹不变）；③其余→按需，书配置旧的 `glyph_candidate.enabled`（全唐文 248 册、康熙 40 册等明写 true 的）当退役键，`font_rerank`／`ocr_fuse` 等算法键由按需步骤原样沿用。不用改任何册配置。出过 v0.1 的册不重跑。
- PATCH（CV2 12-23，列首列尾字的横画被当内框细线剥掉；**指纹变更：cell_shrink、cell_traits 起过期（代码哈希）；`bar_rules` 加了 `is_even_rule`，识字用到它的五步 glyph_match／glyph_near／glyph_candidate／glyph_candidate_late／table_pre 也随文件哈希再变一次（和 #2861 同版，识字只重跑一轮；`is_stroke_bar`、`strip_frame_debris` 都没改）；没有新开关**）：`jiazhu_strip_rules` 按「全页半格线位」剥线（`strip_jiazhu_half_line`、`strip_inner_frame_band`），线位只要两列对上就算，同页两列列首都是「不」「天」「百」就凑得出一道假线位，字的横画被抹（全上古文 020 整册剥 51 处、47 处是字画：「三」读成「二」、列尾「二」读成「一」还放行）。文渊阁组层早就开着，其余书 v0.12.17 起随缺省打开。改：认出的横条先问共用判据 `clustering/bar_rules`——线行（含线外）里还有字的墨（线自己的碎截、贴窗边的竖框不算），或 `is_stroke_bar` 说是字画，就不剥；粗细匀且断成三截以上、或离字身 ≥0.1 格高且两头不鼓的是框线（新增 `is_even_rule`），照剥。实测（整册逐处看图）：020 的 47 处字画全不剥；后汉书 16／22／24、史記 02（63 页）／42（20 页）、三国志 05（40 页）的真框线照剥，只 1 处（后汉书 16:51:4 列首，拐角墨块连着）留下。双行小字没按半格分开的格，横条整条在中缝一侧时只跟那一侧的字身比（康熙 03:14:7「一兩」的「兩」顶横）。`bar_rules` 补进 cell_shrink 的 `code_deps`。
- PATCH（CV2 12-23，列端框渣剥离再收紧；**指纹变更：cell_shrink 起过期（代码哈希），无新开关；`bar_rules` 在 glyph 五步的 code_deps 里，同批已过期**）：`bar_rules.is_stroke_bar` 加可选参数 `w_hi`（缺省 2.0，清边调用不变）；`strip_frame_debris` 传 `DEBRIS_STROKE_W_HI=3.0`。全上古文 020:47:6:1b「不」的顶横（53×12px，高 0.058 格高）被抹：「字身」是最大连通块，写本里常只是字的一段（这里是 23px 宽的竖画块），横条比它宽 2.3 倍，过不了 2.0 的宽度上限。放到 3.0 后顶横保留；贯穿图块两头的线仍剥。同批样本（后汉书08、三国志03、汉书02、史記01、康熙03 的最外格调用，共约 340 块真框渣）宽度上限放到 2.5／3.0／4.0／不限，被误留的真框渣 0 块，唯一翻转的是这条顶横。020:93:7:1 查过：`strip_frame_debris` 被调用但一块没抹（不是它造成的）。测试 tests/clustering/test_strip_debris_outermost.py 加 1 条。

- PATCH（CV3 12-23，清边护栏四「靠身顶横保留」写死、无开关；**指纹变更：glyph_match／glyph_near／glyph_candidate／glyph_candidate_late／table_pre 起过期（代码哈希，normalize.py、bar_rules.py 在其 code_deps）**，目标与 cell_shrink 过期的 v0.12.20 同版）：`normalize.remove_edge_specks` 规则 2 要删的上半部横线，若形状像字画（`bar_rules.is_stroke_bar`，h_min=0.02：与字身 x 重叠≥0.7、宽 0.4–2 倍字身、没有左右两头都碰边）且与字身的竖向缝≤3 笔宽，就保留（细顶横被当界行删，正→止、氏→氐、不→个、示→不的根）。缝上限由康熙 03（18 页）＋04（9 页）3a 实跑定：1.2 笔宽→3 笔宽多对 5 格、丢对 0，不限缝丢对 3。殿本、史記、全唐文、三国志约 1.8 万抽样字块 0 变化；库侧康熙约 135 条刻例图要重算（GM2 走 glyph_refresh）。无开关、不进参数。`bar_rules` 补进 glyph_match／glyph_near／glyph_candidate／glyph_candidate_late／table_pre 的 `code_deps`（normalize 惰性 import 它，改阈值要判过期），新增守卫 `tests/guards/test_normalize_bar_rules_deps.py`。
- PATCH（CV1 12-23，开关清理·「缺省值进指纹」一组第一部分，**指纹变更：无**——退役键按 `always` 登记，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv）：退役 `page_survey.ratio_high／ratio_low`（收成常量）、`invert_detect.min_flipped`（收成常量）、`border_detect.expected_cols／pitch_rescue／head_raise_fit／inner_pull`（固定原值）；全库 172 册 4988 步次 retired_check 0 差（含页级开关表）。同组的 seal_detect.min_peak／min_cover／min_score／stain_fit 与 border_detect_gate 5 个是测试／功能杠杆，暂留。
- PATCH（CV4 12-23，删开关第二批：context_decide 两个恒开布尔；**指纹变更：无**，已登 code_equiv）：`ContextDecideParams` 删 `agree_as_unsure`、`open_set_ref`（原缺省 true，1365 册没改过，取缺省时本就不进 dump），两个键进 `RETIRED`（never）；分支恒开，`optional_consumes_when` 去掉 align_ref 那条（本就恒读）。

- PATCH（CV4 12-23，删开关第一批：decide_gate；**指纹变更：仅 decide_gate 自己（只检测、无 Step 读它；已登 code_equiv：三国志01 11 页 char_decide＋decide_gate 逐字节同），产物不变**）：`DecideGateParams` 删 `shift_run_min`／`unanchored_min`／`rare_freq_max`／`partner_freq_min`（原值 3／3／5／20 改模块常量）、`check_group`（缺省关，G9 `group_without_4d` 检测连同 `gate_bench --group` 一并删）、`check_invariants`（缺省开，恒开）；六个键进 `RETIRED`，册里写原值照读、写别值报错，params_hash 全库 972 册 28113 步次 0 差（`scripts/retired_check.py`）。
- PATCH（CV4 12-23，删开关：symbol_coord_dup 固定为所有书的行为（CV0 同意）；**指纹变更：char_decide 起过期（随统一重跑／v0.12.20），改字格数：汉书 16/36/51/40 共 69 格待审→放行○，别格 0，康熙03、脉经1 全册 0**）：汉书 36–53 的「○宋祁曰」：圈是整理本没有的插入位，坐标兜底借了下一格的「宋」，圈号进 ref_final_diff 待审；`symbol_coord_dup` 删字段、恒开（老配置写 true 照读、写 false 报错，wenyuange@26 书层的 true 下一版去掉）。只影响 `symbol_ref_blank`／`symbol_shape` 两条通道看到的坐标表，它们仍要库首位○且 cov≥0.97／字块判形为圈。依据 ai-team domain/CV/CV4/汉书圈格错配-1223/。

- PATCH（CV1 12-23，开关清理·「缺省值进指纹」一组第一部分，**指纹变更：无**——退役键按 `always` 登记，`params_hash` 逐位不变，产物逐字节同，已登 code_equiv）：退役 `page_survey.ratio_high／ratio_low`（收成常量）、`invert_detect.min_flipped`（收成常量）、`border_detect.expected_cols／pitch_rescue／head_raise_fit／inner_pull`（固定原值）；全库 172 册 4988 步次 retired_check 0 差（含页级开关表）。第二部分：`seal_detect.min_peak／min_cover／min_score` 收成常量，`border_detect_gate.bend_w80_max_gate／grid_overrides_skip／grid_line_cover／no_frame_skip` 固定原值；留 `stain_fit`（写本卷首污迹框贴墨点，汉书类适用）、`page_survey_block`（双叶横拼／多叶合扫书要拦才开）、`page_survey.whitelist`（人核确认的异常页白名单）。
- PATCH（CV4 12-23，分不开字对表；**书层 `char_decide.tie_pairs` 缺省空＝整条规则不生效、不进参数 dump／指纹，已登 code_equiv：空表两臂逐字节相同（#31223/31224 朱楓林集1、#31225/31226 康熙03）；没有新开关**）：证据计分新规则 `lib_tie_pair`（`admit_risks.tie_pair_pass`，RISKS 条目 HOLD，traced）：放行字＝整理本字＝库首位、库首位与次位是表里登记的一对（不分方向）、首位−次位（未取整）<0.02、通道看整理本的放行格退待审，疑问码 `lib_tie_pair`，`evidence.lib_tie_pair={pair,gap,ref,basis}`；人裁、种子格、excluded、已出版放行格不动。待审原因 V03（manager 0.8.112）。表由人登记（康熙只启用 㑹會），生成与判法见 ai-team `domain/CV/CV4/分不开字对表-1223/`。
- PATCH（CV1 12-23，开关清理第一批·seal_detect，**指纹变更：无**——缺省不进 dump、全库生效值＝缺省，产物逐字节同，已登 code_equiv）：`seal_detect` 退役 `halftone`（固定开，去分支）与 `big_seal_min_score／min_cover／width／top` 四个读了不用的阈值；登记在 `core/retired_params.py`（`never`）。`unified`（显式写 true 的书进指纹）、`big_seal` 别名、`stain_fit` 不动。
- PATCH（CV1 12-23，开关清理第一批，**指纹变更：无**——生效值全库＝缺省、缺省不进 dump，`border_detect` 产物逐字节同，已登 code_equiv）：`border_detect` 退役 13 个开关（grid_lattice_fallback、grid_text_fit、grid_pitch_auto、edge_text_wide、head_raise_notch、bottom_lock_reslope、edge_half_col、edge_half_first、top_snap_bar、head_raise_clip、vline_override_robust_slope、bend_outlier_px、bottom_open_edge）：开的固定为开，关着的（grid_pitch_auto、edge_half_first、`fix_edge_half_first`）连分支删，bend_outlier_px 成常量；登记在 `core/retired_params.py`（`never`）。
- PATCH（CV1 12-23，开关清理第一批，**指纹变更：无**——生效值全库＝缺省、缺省不进 dump，`border_detect` 产物逐字节同，已登 code_equiv）：`border_detect` 退役 12 个开关（grid_lattice_fallback、grid_text_fit、grid_pitch_auto、edge_text_wide、head_raise_notch、bottom_lock_reslope、edge_half_col、top_snap_bar、head_raise_clip、vline_override_robust_slope、bend_outlier_px、bottom_open_edge）：开的固定为开，关着的（grid_pitch_auto）连分支删，bend_outlier_px 成常量；登记在 `core/retired_params.py`（`never`）。
- PATCH（CV0 12-23，开关清理第一批；**指纹变更：无；产物不变，已登 code_equiv**）：`block_detect` 23 个全库 25 册没人改过的字段收成模块常量（`banxin_pick=grid` 分支删；`rectify`／`rectify_splits`／`frame_snap` 固定开），登退役键表。留 `banxin`、`banxin_max`。

- PATCH（CV2 12-23，列端框渣剥离误抹字的部件；**指纹变更：cell_shrink 起过期（代码哈希）；没有新开关**）：`extractor.strip_frame_debris` 三处改：①只对最外一格调用（列首格只看上沿、列尾格只看下沿、单格列两边；原来列首尾各两格、上下沿都看，倒数第二格的下沿是邻字）；②判据由「墨量≤120px（写死像素）或高≤0.05 格高」改为「**薄**：高 < `DEBRIS_THIN_H`（0.06 格高）」，与字身有缝、在格界外侧 0.18 格高带内的才剥；与字身 x 重叠≥0.7（分母取横条宽与字身宽的较小者，顶横比字身宽也算）、宽 0.4–2.0 倍字身宽、高≥0.04 格高（`h_min`，清边处由调用处传 0.02）、没有左右两头都碰到图块边（贯穿）的横条按字画留（新模块 `clustering/bar_rules.py`，CV3 的 `remove_edge_specks` 可共用）；③去掉 `DEBRIS_AREA`／`DEBRIS_H`。`inner_frame_only` 分支（`DEBRIS_LINE_REACH`／`DEBRIS_LINE_MAX_H`）语义不变，只加 side。依据：纳兰词 01:16:1:18「誌」口心、01:54:7:2／166:8:2「二」下横、01:119:5:6「舞」灬被抹（Qing 统计 736/28,861 格、159 页），重放这 4 页 24 处旧抹除全是字的部件（無的灬、悲的心、高的口、誌的口心），新规则 0 处；康熙03 抽样 12 页 89 处旧抹除，新规则留下 97% 被抹的墨量（言顶横、韻／七／讀的横、與的中点等 77/89 处部分获救）；史記01／后汉书08／三国志03／汉书02 共 124 处旧抹除，123 处是真框渣（≤0.07 格高的薄屑，新规则照剥），1 处误抹（汉书02 30:3「詣」言顶点）获救。已知代价：康熙八角书名框贴最外格的斜角碎块（高≥0.06 格高）现在留着，归 `cell_shrink.frame_strip` 管。测试 tests/clustering/test_strip_debris_outermost.py，tests/cut/test_frame_residue.py 一条随缺省更新（缺省也只剥薄片）。

- PATCH（CV4 12-23，3c 按需触发转正前置，CV0 定；**指纹变更：table_pre 起过期（代码哈希），只影响手动跑过 table_pre 的试点册（table_pre 不在任何缺省管线）；其余步指纹不变**）：①`table_pre` 按需 3c 的书（`glyph_candidate_late.enabled`）改读 `glyph_candidate_late`（c3）＋`glyph_final`（候选与分）；缺任一产物、或触发集合里的格没有 3c 记录，直接 ValueError，不再静默把 `glyph_candidate` 读不到当成「3c 首位≠收尾」给每个表格格打 C2；没触发的格 `c3={"ch": None, "not_triggered": True}`，不打 C2，`pass_v3`／`pass_v4` 一律 False；全格 3c 的书缺 `glyph_candidate` 同样报错。②`products/alt_view.ALT_OWN_KINDS` 加 `glyph_candidate_late`、`glyph_final`（备选列将来读到的是备选版，不是主切法同号 id 的记录；眼下没有备选列消费者，行为不变）。测试：tests/decide/test_table_pre.py 加 3 条、tests/products/test_alt_columns_read.py 加 1 条。

- PATCH（CV0 12-23，开关清理；**指纹变更：无**）：新增退役键表 `core/retired_params.py`：删掉的开关固定原值后，写同值的配置照读、写别值报错，`params_hash`／`param_parts` 按登记值补回退役键，逐位不变；读配置三处（合层、pipeline、页级开关表）都过校验。`scripts/retired_check.py` 逐册核对。表此刻为空时产物、指纹与旧版一致。
- PATCH（CV0 12-23；**指纹变更：无**，只报不改过闸结果）：页表版本闸丢掉、又没有别的行顶着的人裁不再不吭声。新模块 `core/dropped_rulings.py`；`guji-cv pipeline` 收尾打 `⚠ [dropped_rulings]`，跑批报告 `to_dict()["dropped_rulings"]`＝`{count, items}`（仅非空时出现），给出口质检看。
- PATCH（CV2 12-23，切字新架构第四步补坐标对位的书、加两道只收紧的护栏、模型列去掉格号错位护栏；**没有模型切法的册产物逐字节不变，已登 code_equiv；没有新开关**）：①后汉书这类整理本按行列位置对字的书，备选草稿只有坐标字、没有逐字对齐，模型切的备选列原来一列也换不了。现在这种页两份切法都改数「坐标字＝字形库首位候选」的格，其余规则不变（多的赢；一样多时没对上的格少的赢；再一样用像素算法；模型那份不到三分之一不换）。②坐标对位的页，现行有墨的字格，模型那份的字格合起来没盖住一半高度的，整列不换（`model_dropped`；整理本没有的字漏了不扣分，后汉书 22:133:7 列首「如」）。③现行已和整理本相合的两个字，模型并成一格的，整列不换（`model_swallowed`；全上古文 020:155:12 列尾「者一」，v0.12.18 会换错）。④格号错位护栏 `alt_slot_guard` 不再查模型切的备选列（CV4 12-23 定：模型列的 id 自洽，格号后挪正是现行列头多切或漏切；后汉书 22:223:1、全上古文 020:39:13 两列模型对却被剔），旧来源的备选照旧。⑤不分行参照（`ref_kind: text`）的页永远不按坐标字数。验证见 ai-team `domain/CV/A22/重新规划切分-1222/裁决换列-1222/坐标对位试算/` 与 `全上古020版框-1223/`。
- PATCH（CV0 12-23；**指纹变更：无**，只报不改过闸结果）：页表版本闸丢掉、又没有别的行顶着的人裁不再不吭声。新模块 `core/dropped_rulings.py`；`guji-cv pipeline` 收尾打 `⚠ [dropped_rulings]`，跑批报告 `to_dict()["dropped_rulings"]`＝`{count: 悬空条数, covered: 有顶替条数, items}`（两数都 0 时不出现），给出口质检看。
- PATCH（CV3 12-23；**指纹变更：无**——`glyph_candidate_late`／`glyph_final` 缺省关）：按需 3c 支持备选切法列：定字挑中的备选列（`PageAdmit.alt_cols`）里同规则触发的格进 `trigger.alt_ids`，用 `with_alt` 备选字块算 3c 写进 `PageCand.alt_columns`，`glyph_final` 对这些格用同一 `merge_cell` 重合；预检不再因 `row_segment.alt_cut` 拒按需 3c（该提示曾写成「警告」实为拒绝，12-23 先改成「拒绝」再随本条去掉）。单测用假上下文，没有真换备选列的册验过，两臂逐格对比待全上古文 008／020 换包（退出条件，期限 2027-01-06）。

- 底包预检（CV2 12-23，GM2 要；只读新函数，**不动步骤、不改指纹**）：`open_guji_cv/base_check.py` `stale_upstream(book, base_root, from_step, pages, check_size)` 与 `scripts/check_base_pack.py`；指纹比对复用 `Engine.status`，尺寸核用 `column_warp` 现算窗口＋`ColumnMapper` 对 `warped_size`（不渲染）。真包上试：全唐文 001 fix15-base 包相对现行 cv，p117 col1 354×4672→4761、p51:5 4736→4754 报出；用现行 cv 自己跑出的产物预检全新鲜（无误报）。接口见 doc/参考/跨板块接口.md 第十四节。
- PATCH（CV2 12-22，切字新架构第四步「两路结果、一处裁决」；**没有模型切法的册产物逐字节不变，已登 code_equiv；没有新开关**）：①`row_segment.alt_cuts` 表行带 `src: model:<版本>`（`guji seg model-cuts --alt-table` 出）时，那份备选列记 `origin: model`；不带的照旧。②定字挑备选列时，`origin: model` 的列只按「和整理本逐字相合多的赢；一样多时没对上的格少的赢；再一样用像素算法；模型那份相合不到三分之一不换」裁（`seed_admit_altcut._model_col_wins`），不走待审数、墨高、首格高那几道旧门槛；旧来源的备选照旧。验证：全上古文 001 与脉经 1 各 19 页真跑，43 列里换 30 列，与离线试算逐列一致。③同一处的三道护栏（只收紧，不是开关）：主切法的人裁格在模型那份里要有框重合 ≥0.5、同是人裁、同字的格，丢一个就整列不换；模型在现行判为空白的地方出了字格、或字格里没墨（沿用 `min_ink_ratio`），整列不换；换过的列里，框没变（重合 ≥0.85）且主切法也放行同字的格沿用原放行，框变了的格要有来源为人裁、不是本格自己的命中刻例（`glyph_signals.origin_of`），否则退回待审（`evidence.model_ref_only`，待审原因落 seg_defect 或 lib_unrecognized；三册 32 列里 69 格）。脉经 1:54:6、全上古文 002:81:6 两列原本会换错，已拦下。

- PATCH（CV2 12-22，切分合并版核对；**指纹变更：row_segment 起过期（代码哈希）**）：`row_segment.jiazhu_dense_rows`（雙行小注密排分行）退回**缺省关**，与 v0.12.15 相同；密排小注的书在书层写 `true`。dev 头开／关两臂：史記 42:93:4 夹注「神農／凡八」由 25 字格多切成 26、线压字；朱楓林集 01:9:6 刻工名由 17 格变 19 格。12-21 那批其余开关在这两本书上变坏 0：史記 cut-2d 0.9515→0.9627（好转来自 `boundary_net_mixed`），朱楓林集 cut-2d、cut-2e-frame 两臂相同。

- PATCH（CV2 12-22，切分合并版核对；**指纹变更：column_geometry 起过期（代码哈希）**）：`column_geometry.col_kind_relax`（版心兜底整宽路）退回**缺省关**，与 v0.12.15 相同；开写 `true`。反例：dev 头跑朱楓林集 cut-2d，01:76:1「之至謹奉箋稱賀以聞」（贴边、列宽 1.12 倍、9 字真正文）被判成版心，整列 0 格，关掉后 9 字全切出。全上古文 007 此前也因它误杀 94 列。三国志 03 135/151/167/197 这类整宽版心要认的，书层写 true。**说明（12-23 协调者定）：用户 12-21 决策卡选的是缺省开，本版因朱楓林集 01:76:1 整列丢 9 字暂缓（已发的 v0.12.12／15／16 也都是关，本版不新增影响）；CV1 查完其他书后，下一版改缺省开，只在出问题的书书层写 false。**


- PATCH（12-22，CV2，**指纹变更：column_band 起过期（side_cut_keep_blobs 回缺省关）、row_segment 起过期（夹注切割代价回关）**；v0.12.15 带出的 6d788f3 两项缺省开撤回）：①`column_band.side_cut_keep_blobs` 缺省改回 `False`（41f945647 曾改 True，不进参数 dump，值为关）；②`row_segment` 新键 `jiazhu_cut_cost`（缺省 0＝关，不进参数 dump；>0 即夹注沿竖缝分左右后叠连通块切割代价，权重 `cut_w`；原先 41f945647 无开关硬写 0.25），竖缝 `find_vertical_seam` 保留。依据：康熙03 整册三臂（v0.12.15 缺省／关 side_cut_keep_blobs／关 cut_cost，同上游，按字块归属拆分的切笔检查 `domain/CV/A22/切笔检查-康熙03-1222/cutcheck.py`）：side_cut_keep_blobs 开比关＝23:8（古文圭头两格线错位，「文」下半被切）、59:3:17a（「韻」顶被切）2 处变坏、45:3:24 1 处变好；cut_cost 开比关＝59:3 1 处变坏、49:1:22a/23a 1 处变好；后汉书09:50:2:20b「滅」（切线 2178→2251 落进字中白缝，框顶被削）也是它；后汉书09 1488 列、三国志03 1734 列只见这 1 例退步。关着＝v0.12.11 的切线。
- PATCH（CV4 12-23，用户 12-22「不区分简繁、按形近字组」；协调者要求转繁只用于对位）：**转繁出来的字要有字形这一路证据**。`references[].script` 开了转繁（缺省关，见上）的册，对位产物里被转繁转出来的字位标 `AlignRec.conv`（`label_page(conv_mask=…)` 按 1:1 逐位比转繁副本与原文，未转的册不落盘，旧产物逐字节不变）；新增 `seed_admit.ref_conv_hold`（缺省**开**，写 false 才进参数 dump）：标了 conv 的位，已放行、非人裁、放行字＝整理本字而字形库首位不是它、通道不是 `rare_ref` → 退回待审（doubt `ref_simplified`，R05，`evidence.ref_simplified.via=conv`）。`match_ref`（库首位同）、`rare_ref`（5-b 首位同）、`match_replace`／`group_flow` 取库形的格不受影响。未开转繁的册该开关不生效。全上古文 024 p30–90 实测：开转繁无闸 审→放 3159、放→审 102；带闸 审→放 3128、放→审 111，闸拦 40 格（其中转繁前本是待审 31）。**指纹变更：align_ref／cell_state／group_decision／char_decide 模块改动已登 code_equiv**（024 繁体本 10 页逐字节同，转繁缺省关时各册产物不变）。测试 tests/utils/test_ref_script.py。
- PATCH（CV2 12-22，row_segment 整列人钉护栏补漏；**新增参数 `manual_repage`（缺省 refuse，等于缺省不进 dump）；指纹变更：row_segment 起过期**）：汉书 23 p6、13 p33 拆页（中缝／外侧框扩边）后页图重裁，钉子记的页宽（`geom.page_w`）和现行页宽不同，钉子的页坐标和现行页图不在一个坐标系；换算把钉子平移约一列宽，又恰好落回同号列窗内，`ManualPinOffWindow` 判不出，人工裁定落到错字上（只打 `manual_cells_remapped` 旗）。现在：钉子 `page_w` ≠ 现行页宽，或钉子写入时的列窗与现行同号列窗在页坐标里列中线横向差超过 0.5 个列宽（1/4、1/2、3/4 高处取最大），一律拒切（`ManualPinRepaged`，是 `ManualPinOffWindow` 子类，报错列出 书:页:列与原因）；须按新页图迁钉（geom 平移到新图、列号改过去）。迁好的钉 `page_w` 与现行一致，照常过。要照旧换算：册配置 `row_segment.manual_repage: allow`。全量核：9 个工作区 2115 条有效钉，1698 条能与★main 列窗比（其余 417 条没记 geom，本来就拒），**1695 条照常通过、0 条误拦**，3 条被拦的（三国志 13:82:5、13:106:3，全上古 001:118:3）本来就是钉子与★main 列窗差一整列、旧护栏同样拦；汉书 23 p5／p6／p7、13 p33 的钉页宽（1926／1970／1922／1664）与新页宽（2124／1774／2118／1683）都对不上，全拦。
- **评测工具**：`cut_bench run` 改分批（每批 30 页，`GUJI_CUTBENCH_BATCH`）、pipeline 进程数封顶（min(4、核数、可用内存/1.5GB)，`GUJI_CUTBENCH_JOBS` 可指定）、子进程输出写 `<out>/logs/` 不留内存；此前 `--jobs` 缺省＝核数，多核执行机上整册并行吃满内存。脉经册1 59 页新旧产物逐页字节相同（仅 _manifest 时间戳不同），不动产线步骤。
- PATCH（12-23，CV1，**指纹变更：column_geometry 起过期（代码依赖）**，缺省关时产物同旧）：`col_kind_strip`（缺省关；12-23 当日由开改回，待黑口册补验）：`seg/col_kind.label_strip` 认「版心条当列」——最外两个列位（每侧）的列图里贯通粗黑条占宽≥0.1、抹条后字墨最长连续段<0.6 列高（只剩页码小字），认成版心（col_kind=banxin，拒因 non_body_column），不再切成「弹性 DP 无解」。全上古文 023 十列（p15/33/35/51/123/125/141/147/149/153）、001 两列（p137/175）无解→版心条；023 贴黑口条的真正文列（p23:1、28:13、22:5、47:1、52:1）与脈經册 1（68 页）、全唐文 002（60 页）、全上古文 003（28 页）0 新增误中；p15 第 4 列因页级周期少算假列 41→42 格。条整个落在窗外的（023 p167:13、173:13）不认。测试 tests/seg/test_label_strip.py。

- PATCH（CV2 12-22，row_segment `_layout_cuts` 页坐标锚；**指纹变更：row_segment 起过期（代码哈希）；表行不带 `cuts_page` 时行为与旧代码逐位相同，所以对没补字段的表（现在所有表）产物不变**）：长期计划第五节「页坐标顶锚」的实现，替换 cfed15a0d 的抬头列特例（不并存）。格位表行可选带 `cuts_page`（各条格线在页上的 y，列中线处）和 `top_y`（定线时列窗顶，参考），用 `scripts/layout_table_anchor.py` 按出表时那遍 column_warp 产物回填；套用时按现在的列窗（`ColumnMapper`）把页 y 二分换回列图 y，列窗顶变（head_extend 上提）、底变（bottom_bar_reslope）、左右线斜率变（射影矫正使列图 y 与页 y 非线性，纯平移会差 20–70px）都吸收；换算与表里原值差 <1px 时直接用原值（几何没变＝逐字节同）；线跑出列图、不再严格自上而下、格号装不下仍不套（旗 `layout_cuts_stale`，闸给列旗）。全唐文 120 行 cuts 回填后：口径 A（对照包旧 border_detect）001 的 56 页 503/504 列逐字节同（p51:5 与 cfed15a0d 逐格同）；口径 B（从 border_detect 重算）120 行全部套上，含 001 p51:5、156:7 与 002 p33:9、007 p7:4、010 p35:1、010 p99:1、012 p99:1，001 的 91 行格顶页 y 对旧几何偏差>3px 的由 75/88 降到 4/91；史記 01 六页（有 layout_prior 无 cuts）与旧码逐字节同。表要补字段才生效，补完的 120 行见 ai-team A22/全唐文001-p51丢聖-layout_cuts-1222/layout_cuts_page-回填120行.jsonl。

- **border_detect.edge_text_wide 转缺省开（CV1 2026-12-22，规划线定；指纹变更：从 border_detect 起产物判过期，实际只有三国志漏线页 10:165 等会变；关着写 false 才进参数 dump）**：判据是 3a66904e8 的「只在旧判据救不了的页上再试」，窗墨坐标已按 fc9c04941 修正。对照：三国志 10/13/14 共 616 页只 3 页变（7→8 线，对界行）、汉书 12/13/21/23 共 366 页与后汉书 29/30 共 362 页逐页同，殿本／史記／全唐文／脈經金标 layout 逐位同。

- PATCH（CV4 12-23，登记表 shape_pairs 补 1 个单对组：死／𭮀（三史金标 后汉书 25:129:8:21，用户看整列图判刻 𭮀、整理本死；字组候选箱/三史-1223）：只进 v2 给 3b／证据，不启用放行、不改指纹；v2 判成 near（关系库 dict.class=related，variant 边弱），类型覆盖归 Sheldon 的 type_override，未动；总表、corpus-registry 同笔）。
- PATCH（CV4 12-23，异体对体检第二批：「单源偏弱 164 对」按放行格排序的前 30 对逐对查字典出处，结果 same 19／partial 9／unverified 2（出处与逐对结论见 ai-team domain/CV/CV4/异体对体检-1223/）。**字对关系表 11 对改 C（CV4判）**：部分义通用 節莭、倡唱、祖袓、儋擔、克𠑽、㧾總、洛𠗂、儗擬、仿彷；查不实 㫪春、助𦔳——关系图里这些对的异体边随之删除（C 双向删），不再当同字放行的依据（收紧）；config 数据不进代码指纹，v2、corpus-registry 同笔重登）。
- PATCH（CV4 12-23，异体对体检第一批：对「A31 初判单源 15 对＋一字多义 32 对」共 47 对逐对查字典出处，结果 same 36／partial 6／unverified 5（出处与逐对结论见 ai-team domain/CV/CV4/异体对体检-1223/）。**字对关系表 9 对由 V／无行 改 C（CV4判）**：部分义通用 着著、冡冢、厎底、巂雟、乾漧；查不实 濂濓、妄𡚶、閻𨶒、耶𫆀——关系图里这 9 对的异体边随之删除（C 双向删），不再当同字放行的依据（收紧）；橆無（173 格样本）、傳𫝊（452 格，SJ 三组高清看图在进行）体量大，暂不动，分批；config 数据不进代码指纹，corpus-registry、总表同笔重登）。

- PATCH（CV4 12-23，字对关系表 `variants.pairkind.tsv` 改一行：潁／頴 由 V（A31 初判，只有 hydzd 单源）改 C（CV4判）：頴 是穎的异体，潁 是水名，不同字；关系图里 潁–頴 的异体边随之删除（C 双向删），v2 里 p:潁頴 派生为 near，穎頴 异体、穎潁 近形不变；来由 CV0 查出 KX 提的康熙04 131:1:16a；config 数据不进代码指纹；corpus-registry、总表同笔重登；抽到的 史記02／康熙03、04 包里没有靠这条边放行的格）。

- PATCH（CV4 12-23，登记表 shape_pairs 补 5 个单对组：僅仅、襪袜、僕仆、𡘋竝、偋𠌸（康熙04 KX 看图，字组候选箱/康熙-1223）；只进 v2.json 给 3b／证据，**不进 FLOW_GROUPS、不改任何放行、不改指纹**（config JSON 不进代码指纹）；仆僕 按 local:never（D #178）派生为 near，𡘋竝、偋𠌸 字典单源，派生 near，类型可再覆盖；corpus-registry 同笔重登）。

- PATCH（CV4 12-22，再登记 2 个形近异义字对进 `OPT_IN_GROUPS`：nf_wanjiu 九丸（原单对组 p:丸九，并入）、nf_yangeng 堰堩；与上一条同批、同样的指纹变更（DATA_SHA）与「只收紧、不放宽」；来由：康熙03 KX 看图，字形库首位＝整理本字两路一致放行的格里错放 九→丸、爲→為（两路不独立），堰堩 不在登记表）。

- PATCH（CV4 12-22，登记 5 个形近异义字对进 `OPT_IN_GROUPS`：nf_zhizheng 止正、nf_shidi 氏氐、nf_xiaxia 暇瑕、nf_yanyan 言唁、nf_wuniao 烏鳥；**指纹变更：align_ref、char_decide、group_decision、glyph_near、decide_gate 起各书产物判过期（DATA_SHA 在 registry.py）；行为只收紧、不放宽**——组 `FlowSpec(())` 无判法、需点名才开，不进缺省 group_flow，但 `FLOW_GROUPS` 是「两字同在字组」类检查的全集（p_ref_admit 的整理本字／机器字在字组不放、seed_admit_common 同组字对等），所以整理本或机器字是 止正氏氐暇瑕言唁烏鳥 这几个字的格会比以前更容易留待审，不会多放行；来由：康熙04 夹注半格二证落字（KX、GM4，GUJI-817），manager 放行闸按 `FLOW_GROUPS` 里 kind=near_form 的成员认组友，只在 shape_pairs／p:单对组里不算。烏鳥 原是单对组 p:烏鳥，现并入 nf_wuniao）。

- 表格格位置互核 `impl/table/cell_position_check.py`（原 cell_identity，12-22 按 GM2 核对改名：4px 位置键不稳，不是身份，身份用 u 账；`match_positions` 只做新旧切分的位置互核）；纯函数，未接任何步骤，指纹不变。
- **table_cut sig 加 mh／mw（CV2 2026-12-23；只读信号、不改框；指纹变更：table_chars 起过期——该步缺省关、不在缺省管线）**：`sig.mh=[上邻,下邻]`、`sig.mw=[右邻,左邻]`＝与同列／同行紧邻框合并后的外接高／宽 ÷ 同列／同行中位高／宽（CV4 C12 候选，对所有字生效）。新唐書12／24 上分辨力弱，见 doc/formats/table_cells.md §2b。

- **table_cut.hl_min_gap（缺省 6.0＝开，CV2 2026-12-23；指纹变更：table_chars 起过期——该步缺省关、不在缺省管线）**：新唐書24册（列式表）CV4 看图切坏 182 格、105 页里 103 页是 band（声明表页线检没找到 table 带，整带当窗口）。根因：band 带里 CV1 检出的 hl 在密排字列里是假横线（一带 40+ 条、间距约 20px，字高约 90px），`_erase_hl` 把「线上下各 3px 没墨」的横画（一、二、口的横、日的中画…）当线抹掉，字被劈成两三框。判据：band 带 hl 相邻间距中位数 < 半页宽 6%（≈54px，小于一个字身；史記 band 真虚线行距 92–164px，新唐書假线 15–40px）整带不抹，不够 4 条线不判。24 册切坏格关抹线后 140/182 个框变了，抽 30 格看图多数变整字；史記 09/11 的 8 个声明 band 页只 11:127 一页变 1 框；新唐書12 band 页 11:191 vs 236 框（抹线版把字劈碎）。`hl_min_gap=0` 回旧行为。测试 tests/cut/test_table_cut.py。

- **table_cut.nest（缺省开，CV2 2026-12-22；指纹变更：table_chars 起过期——该步缺省关、不在缺省管线）**：同格里面积 ≥80% 落在另一个更大框内的小框是同一字的残片（汉书10 抽样看到「二／三」横画被重复出了一框），并进大框。汉书10 全册 142 页 11,888→11,848 框（嵌套 40 处，0.3%）。

- PATCH（CV2 12-22，row_segment_gate；**指纹变更：row_segment_gate 起过期（代码哈希），只多一条列旗，不改 admitted**）：格位表配了人定格线（`cuts`）却没套上的列（row_segment 列旗 `layout_cuts_stale…`）在闸里给列旗「layout_cuts_stale：…待人核列首末格」，不拦。全唐文 001 p51:5 丢「聖」那种退回 DP 重切的列，此前只在 row_segment 列旗里、闸和控制台看不到。本机用 dev 头对全唐文 29 行表重放：002 p33:9、007 p7:4、010 p35:1、010 p99:1、012 p99:1 五页在 dev 头上 stale（下框变了 8–31px，v0.12.12 与 v0.12.15 都套得上；002 p33:9 由 17 格变 22 格、012 p99:1 由 23 格变 22 格），闸旗能报出这类。

- PATCH（CV2 12-22，cell_shrink 列端渣格闸 `is_end_cell_junk`；**指纹变更：cell_shrink 起过期（代码哈希），不进 code_equiv（产物会变）；只影响「夹注列尾半格里的孤「一」」**，无新开关、无阈值改动，走 `tail_one_abs` 缺省开路径）：康熙字典03 的 12:5:24、19:4:24 是夹注半格里的小「一」（宽 0.43–0.49 墙距、偏列中 0.25 墙距），整格口径的孤「一」逃生口（宽 ≥0.45 且 ≤0.8、居中 ≤0.1、高 ≥12px）永远够不到，被当列端渣判空（KX 确认两格都是真「一」）。改：列尾格带夹注缝位置（`jiazhu_cx`，整列过半格有缝时非夹注尾格也用列中位数）给 `half_gap`，`one_abs` 时再按**所在半格**宽 Wh 量一遍同一组判据（宽 ≥0.45 Wh、高门槛按 190px 墙距折成相对量、居半格中、离端 ≥8px、实心、横着；断成两截的横并块后量；半格里还有不进这组的块＝上下叠着的笔画／污渍则不算）。回归：康熙03 p12／p19 重放两格变 char，字头「一」03:11:4:2 仍 char；SGW 24 册、全唐文 120 册夹注列尾 85 列（页，列）重放，junk→char 翻转 50 格逐个看图全是横「一」（笔画带尾锋），框线渣／污渍翻转 0、反向 0（先有 1 格污渍团 SGW 013:101:14 误翻，已靠「半格里有不进组的块就不算」排除）。只靠半格口径放行的列尾格，拆 a/b 时只发放行的那半（`half_one_sides`；全唐文 039:114:3:22、040:139:9:22 左半是 7–9px 高的框线虚线碎屑，不挡会多出一个 22b 字格）。单测 tests/clustering/test_tail_one_abs.py。

- PATCH（CV2 12-22，row_segment `_layout_cuts`；**指纹变更：row_segment 起过期（代码哈希），只改「格线表行的列图只在顶端变高」的抬头列**）：全唐文 001 p51 第 5 列在 rc 丢首格抬头字「聖」：`column_warp.head_extend` 缺省开后抬头列图顶端多提 18px（4736→4754，上框页坐标不动），格线表（`qtw_layout.jsonl` 的 `cuts`＋`col_h`）按设计在列图高差 >4px 时不套（`layout_cuts_stale`），退回 DP 22 格、首格变「祖」、「聖」被切掉。修：抬头列（`raised`）列图比表高 5…360px 时当作只是顶端上提，格线整体下移同样的 px 再套（打旗「layout_cuts：格线按表（列图顶端上提 Npx，格线下移）」）；列图变矮、高出更多、非抬头列仍不套，旧行为不变。本机重放 p51:5 回到 23 格、首格含「聖」；单测 tests/cut/test_layout_cuts.py。四书三史里用格线表的只有全唐文（120 行带 cuts），stale 只有这一页。
- **新 Step `table_pre`：表格格放行前筛证据（CV4 2026-12-22，汉书表格页试点；缺省关、不在任何缺省管线、只出证据不放行；指纹变更：table_pre（新步，无→新值，不在任何缺省管线、关着无产物，既有各步指纹 0 变））**：`steps/table_pre.py`＋`impl/table/table_pre.py`＋产物 `table_pre`（`products/kinds/table_pre.py`）。对每个表格格（列号≥100000）给候选字、分、领先差、来源通道、是否过 v3 全部条件（仅参考）与**全部**弃权码（C1 低分、C2 3a≠3c、C3 一两笔字、C4 形近文意组、C5 线残、C6 规律不过、C7 框外墨、C8 邻框、C10 合并识别）。条件逐位对应 ai-team `domain/CV/CV4/汉书表通道条件-v1-冻结-2026-12-22.md`（v2 冻结＋C10，脚本 sha 前缀 5c3757f41626602b），B1 30 页上与冻结脚本通道逐格一致（682／682）。不碰 `table_hold_pass`：表格格仍一律退回待审，`params.table_pre.enabled` 缺省 false 不进 dump。

- **`col_kind_pages` 点名版心列推库前保险 `col_kind_guard`（CV2 2026-12-22，CV0 令；纯函数＋脚本，不进管线，指纹不变）**：新 `open_guji_cv/core/col_kind_guard.py`、`scripts/check_col_kind_pages.py`。点名的那列在**现包**（点名之前的产物）里有 ≥5 个已放行字、或有人裁事件（事件 level≠ai；AI 文意放行不拦）、或一个字格都没有（多为弹性 DP 无解，无证据）→ 退出码 3、列出那些字；逐页写理由（`--reasons`）才放行，放行记录仍列出。阈值依据三国志 ★main 包实测：CV1/CV0 已核对的 17 页点名列已放行字 0–4（最大 4，余量只有 1）全过；原图整页没有版心的 15 页误点第 1 列全拦（6 页有 21–42 个已放行字，9 页 0 格）。fixture `tests/core/fixtures/col_kind_guard_pages.json`，测试 `tests/core/test_col_kind_guard.py`。运行时告警在 guji-manager `col_leak.banxin_decl_text`（指标 BANXIN_DECL_TEXT_COLS，warn-only）。
- PATCH（CV2 12-22，对 `column_end.inset_char_veto` 的修正；**指纹变更：column_end 起过期（`impl.keben.column` 代码哈希），只影响下端 d 档被否决的列**）：下端要离端点 ≥0.22 带宽（`INSET_CHAR_BLANK_W_BOTTOM`）才认作字、不削；上端仍 0.10。脉经第1册 7 列下端内缩框线黑块（离端点 22~32 行，厚 13~29、跨度 0.2~0.65）被当字留下，带进末格（1:44:10:20 底边多 44px、22:5:20 多 26px，另 10:4、14:5、15:10、47:2、53:1）；修后 7 列回到 v0.12.12 的下端削法，真「一」离端点 ≥51 行照旧保留（后汉书 01:168:7 单测）。
- **decide-bench 打分标自匹配 `self_match`（CV4 2026-12-22；只改评测、不碰产线与指纹）**：金标格在交付包 glyph_match 里 `matched_id` 是自己（按物理坐标，册名数字按数值，旧册名 02＝2，不靠册 aliases）→ 结果行加 `self_match`，报表加「自匹配 N 格、放对率 a/b → 去自匹配 c/d」一行（只标不剔，主表照旧）。判断函数 `eval/physical_cell.is_self_match`。同图不同键（要 sha）不管。脉经 2–6 册交付包 2508 格自匹配的背景见 physical_cell 模块头。

- **column_band.rule_keep_blobs 转缺省开（CV2 2026-12-22；指纹变更：column_band 起产物判过期，没写键的书参数指纹不变、靠代码哈希过期）**：六套书（001、脉经4、全唐文054、汉书20、康熙殿本04、三国志10、史記02、后汉书06／08）抽样开关对照，变化格 1 倍看图并用 cut-lr-frame 像素量法查，界行带入 0、增减格 2（康熙 141:4 大字「節」被劈两格合回一格；史記 131:5 一条 5px 碎条格消失）；唯一轻微变差：三国志 10:15:6:1 噪点页左缘多框进 21px 斑点（不是界行）。写 `params.column_band.rule_keep_blobs: false` 退回旧行为。001 书层不用写键。

- **border_detect 加页旗 `col_missing_beside_banxin`；edge_text_wide 窗墨坐标修正（CV1 2026-12-22；指纹变更：border_detect 起产物判过期，旗只在命中页的第 1 列位 flags 多一条，线与列型不改；edge_text_wide 缺省关，不影响缺省产物）**：①三国志 17 页（13:38、13:49、14:111、18:29 等）版心条占了 8 个列窗之一、对侧最外线外还有约 200px 宽的真字列没进窗：判据「最外一窗中段/上段字墨比 <0.6（像版心）＋对侧余宽 0.55–1.1 倍列距、字墨 ≥0.7 倍窗墨中位」命中时加旗（只加旗：三国志抽样 20 真例命中 14、358 随机页误报 9；几何补窗待版心判据可靠后另做）。②`pitch_rescue`／`column_types.column_ink` 的 x 是产物坐标（右上原点），此前 edge_text_wide 的窗墨算在镜像窗上，改 `column_ink_xnew`；10:165、13:82、14:27、汉书 23:4 复测结果不变。

- **table_cut：呂类上下两环并字 `stack`（缺省开）、偏旁并回 `halves`（缺省关）、字框「可能切半」信号 `sig`（CV2 2026-12-22；指纹变更：table_chars 起过期——该步缺省关、不在任何缺省管线，只开了 `table_chars` 的册／页受影响；关着开关逐字节不变）**：CV4／CV3 报表格大字被切成 2–3 框（汉书 08:120、08:86、11:60、09:85 呂等）。①`stack`：上下两个扁块且两块各自最大封闭孔≥0.14×框面积才并（呂、昌）；B1 60 页纯几何并 117 处约九成是错并，加孔判据后只并 4 处（全是呂）、误并 0。②`halves`：左右偏旁／顶上小部件并回，B1 精度约 86–90%（错并毁两个真字），缺省关。③`sig`（`TableCutParams.signals` 缺省开，只读不改框，`table_cells` 字框多可选字段 `sig`）：gap_h/gap_v/hr_row/hr_col/edge/out，见 doc/formats/table_cells.md 2b。
- PATCH（12-22，CV1，**指纹变更：border_detect 起过期**，仅网格模式且右端点是字带的页实变；返工：只换右端点）：`seg/grid.band_end_outer_rule`：版框对右端点是又宽又弱的字带（半高宽 > 4×细线宽上限、分 <70）、且它外侧 0.3–1.3 列距内有分 ≥120 的细线、换过去隐含列距仍在容差内时，**只把右端点换成那条细线，内部槽位仍按原版框对排，换端点放在补验／文本拟合之后**（首版连内部线一起平移，CV2 核出 001 p76 无印线、列网整体右移 24–87px、第 8/10/11 列丢字，已撤）。001 p8 右缘 3398 → 真框 3521，第 1 列字中心偏窗中心 0.17→0.05、格数 24→25；p76 内部线与旧版逐位相同、各列格数不变；001 14 个右端宽弱带页其余不动；脈經 5 册 60 页 0 变。常量 BAND_END_WIDTH_X／BAND_END_MAX_SCORE／BAND_END_RULE_SCORE。测试 tests/seg/test_frame_pair_band_end.py。

- **column_geometry：无墨空栏页、册没配 period_prior 时用版框格距兜底，不整页拒收（CV2 2026-12-22；指纹变更：column_geometry 起各书产物判过期，实际只「页上没有一列够长的墨段、册又没配 period_prior」的空栏页产物变）**：后汉书 09 p53（界行齐全、栏内无字）在 6d788f3 把不足自相关窗口的短列剔出周期估计后，页上没有可用列 → period_fallback 整页拒收、8 列 0 格（页级未过 L1），旧包是 8 列×21 空格。现在 `estimate_shared_period` 抛错且册没配 period_prior 时，用版框高÷每列字数（各列相差 <10%、≥3 列）当周期、打旗「period_fallback…版框格距…无墨空栏页」；给不出格距仍拒收；配了 period_prior 的册不变。不新增开关（空栏页兜底是缺省行为）。
- **column_band.rule_keep_blobs（缺省关，CV2 2026-12-22；关着逐字节不变、code_equiv 已登）**：`strip_column_rules` 按 240 行横条抹界行，贴边档遇到字笔一路伸到列图边（没有界行）时把边上那截连字笔一起抹白，`cell_shrink` 再收在被抹处——全上古文 001 夹注 a 半右缘／b 半左缘被削（CV3 清单 B 组，001:65:6:1a「大」、52:11:1a「黃」等）。开了：抹完在整列图找跨抹白边界的连通墨块（高 ≤12% 列高、宽 ≤60% 列宽、留下部分 ≥ 一半、被抹面积够大）把被抹那一角还回去，整块在被抹区但离留下的墨很近的字笔断截也还；界行连字的高块、版框带、邻列伸来的半个字不还。001 抽 34 页 37577 格变 42 格、无增减格（B 组 a 半 6 格修好 4 格，96:5:19a、65:4:2a 没动），后汉书 06／08 抽 25／24 页变 1／2 格（±6px）。书层写 `params.column_band.rule_keep_blobs: true` 启用；全书缺省开待 001 以外的册再验。

- **border_detect.edge_text_wide 退回缺省关（CV1 2026-12-22，指纹变更：border_detect 起产物判过期，回到不含该开关生效的产物）**：29534a1c3 转缺省开让汉书 23:4（原本探对、8 列）退成 col1 并窗 406＋多出边列 138（CV2 逐版二分）。修判据（开关只能让页变好）并扩大对照前缺省关。

- **border_detect 加页旗 `col_wide_unsplit`（CV1 2026-12-22；指纹变更：border_detect 起产物判过期，只窗宽>1.8 倍中位的 body 列所在页的 line_index 多一条旗，列型不改）**：`edge_text_wide` 让并窗的宽 edge 列变 body 后，补线没成功的页（汉书 23:6）原先靠 edge 旗被 CUT.UNCOVERED_EDGE_COLS 监控，现改由此旗标出。旗文「col_wide_unsplit：列窗宽 Npx 是本页中位 Mpx 的 K 倍，疑漏界行并窗」。三国志 10/13/14、汉书 12/13/21 全册每册 0–1 页会报（卷首题叶/封面）。

- PATCH（CV2 12-22，修 blank_column_bars 误删真字；**指纹：与原 blank_column_bars 同（row_segment 起，缺省开不进 dump）**，只让原来误判空的列不再判空）：`blank_column_bars` 的「高 ≥1.2 字宽且填充 <0.3」一支加宽度上限 `BLANK_BAR_TALL_W`＝0.45 字宽（只删窄条）。史記 01 p110、p126 第 3 列只有「犀首」「灌夫」两字，笔画连成一块（宽 0.58–0.86 字宽、高 1.2–1.4 字宽、填充 0.18–0.28），被当虚线框边删掉整列判空、kind 变 blank（v0.12.15 rc 对 v0.12.12 丢真字，二分到 f39ce17a0）。复核：史記 01 两页重放与 v0.12.12 逐格一致；汉书 27:119:6 仍判空（blank_column 旗）；后汉书 02:70 col5/6、04:48 col1/2/4/5/6/7 仍判空。回归用例 `tests/cut/test_row_segment_blank_column.py::test_blank_column_bars_keeps_wide_sparse_glyph_pair`。
- PATCH（12-22，CV4，全书生效，**指纹变更：align_ref 起过期**，有「载体格数＝参校窗口字数」缺口的册 `ref_hint` 变多；放行与字不变）：`align_ref.gap_hint` 缺省开（缺省不进参数 dump、写 false 才进）。difflib 两段 ≥4 字 equal（`gap_anchor_min`）之间、载体格数＝参校窗口字数（≤80 格）的缺口区，格与参校字按位置一一对应，写 `ref_hint`＋`cell_ref_kind=diff` 作点校候选；**不写 `chars`／`coord`**（位置推断不是读字证据，match_ref／witness3 读不到），已有对位字／提示的格不动，参校占位〓□与连续「口」不给，页首尾（单侧有锚）不给。起因：001 S01 里「读字太差、difflib replace 段超 replace_max_len 没进对位，但两侧锚清楚、参校长度＝格数」的一类（约 302 格）。回放（A=关／B=开，同产物）：001 38 页 9643 格新增 258 条提示（S01/S02 格 199），char_decide 0 格变，看图约 88–93% 是参校本此位字（错多在 p120 c6、p62:6:6 异文）；脉经 4 全册 86 页 15796 格新增 88 条、char_decide 0 变（待审 75 条里多为 匈／胸 等异体异文）；后汉书 05 103 页（坐标对位）0 条、对位逐字节同。同批试过 `page_fill: 2`：001 语料是整篇不分行，补不出字（0 变），不用。

- **border_detect.edge_text_wide（缺省开，CV1 2026-12-22；指纹变更：border_detect 起各书产物判过期，实际只三国志 10:165 等宽 edge 窗并两列的页产物变）**：最外列位宽 >1.8 倍中位被判 edge 而里头其实是漏了一条界行、并成一窗的两列正文（三国志 10:165、13:82、14:27、汉书 23:6，下游整列 0 格）：开了以后窗内字墨（扣粗黑竖条）≥ 其余列中位 0.7 倍就不判 edge，列宽检查／列距救援照常补线；真页缘空边仍判 edge。此前缺省关的提交（0192ee931）已登 code_equiv；本提交转缺省开不登 code_equiv。新增 `column_types.column_ink`、`classify_columns(col_ink=)`。
- 评测工具（12-22，CV4，不碰产线、不改指纹）：新增 `eval/physical_cell.py`，给「金标格 → 字形库里同一物理格的实例号集合」，识字（read-3a-e2e）与定字（decide-bench）评测排除自己共用：按坐标（`v2:`／`v1:`／裸号三种写法，册名数字按数值 `02`＝`2`＝`vol02`，不靠 aliases，v1 idx 坐标 ±2 容差、两边精确则格号差必须 0）、按 u（`u_of`／`inst_u`）、按同图 sha（`sha_of`／`inst_sha`）取并集。起因：脉经 2–6 册字形库实例是旧册名、册 yaml 无 aliases，产线匹配摘不掉自己，评测放对率虚高上限约 4%。脉经、殿本两种版式用例见 tests/eval/test_physical_cell.py。

- PATCH（12-22，CV4，**收紧批**，全书生效，**指纹变更：char_decide（seed_admit 代码）过期**，只收紧放→审）：`seed_admit.context_hint_dissent` 缺省开（缺省不进参数 dump、写 false 才进）。文意（context）通道放行的字与 `align_ref.ref_hint`（含 gap_hint 按位置给的参校字）语义不同 → 不放，记 doubt `ref_hint_dissent`（已有码，硬疑问），含夹注半格。起因：001:102:2:10b 放成「又」图是「反」（无整理本字，文意通道 ctx_margin 1.0 放行）。回放：001 38 页 9643 格恰好 10 格放→审（看图全是放错：又／反、立／泣、竹／財、吳／誤、么／公、赴／越、手／年、亦／赤、十／北、言／譜），审→放 0、字变 0；脉经 4 全册 15790 格 0 变。
- PATCH（12-22，CV4，**放宽、单列一批**，**缺省关**（CV0 定：96 格核对页用户点完零错再定开不开）：`align_ref.fixed_lines`（缺省关，关时不进参数 dump，写 true 才进）卷首固定署名行当对位参照：`config/dicts/fixed_lines.txt` 列固定文字（现只有全上古文每卷首「烏程嚴可均校輯」），某列列首 len(句) 个正文格读字与它按位置对上 ≥4 个且这几格没有对位字 → 写成对位字（op 对上 equal／对不上 replace，`src=fixed_line`），跟整理本的通道照常过库形验证；不转无整理本、不多放文意通道。起因：这行参校本没有、读字又差（烏读成鳥／焉／馬、輯读成輻／韓），001 只能靠逐页写 none_cols。回放：001（44/74/122/150）、002（2/56/110/142）、004（16/40/60/80/106/122/142）3 册 14 行 98 格，审→放 84＋字变 12、放→审 0，变的全是署名行格，看图 96 格全对；其余页 0 变。另扁条闸 `thick_bar` 扩到「无整理本字的任何非人裁通道」（001 另有 group_flow／match_solo 10 格黑条放成「一」全错，他书 0 格）。
- PATCH（12-22，CV4，**收紧批**，全书生效，**指纹变更：char_decide（seed_admit 代码）过期**，只收紧放→审）：扁条闸 `flat_bar_veto`（缺省开，不新增开关）加判据 `thick_bar`：文意（context）通道放行、无整理本字（文字对位／坐标对位都没有）、放行字是 一二三丁、宽高比 >2.5 且墨比 ≥0.4 的黑条 → 退回待审（`seg_defect`／`flat_bar`，同扁条闸）。起因：001 无整理本字的 context 放行 233 格看图，22 格页下缘黑条／边线被放成「一」（全错）。依据：真「一」（字形／整理本通道 3,333 格）宽高比中位数 4.6、墨比 ≥0.4 仅 6%，黑条墨比中位数 0.52；有整理本字的格不判。离线：001 拦 18/22（余 4 格是「土」形块／噪声块／断续线），他书包 context 放行的 一二三丁 8 格拦 3，放→审外 0 变。（thick_bar 不要本侧 4 格中位数，列里几乎全是夹注也判；001 重跑包 37 页回放 A→B 审→放 0。）（先试过单独的 context_max_wide 宽扁闸，因真「一」本来就扁而改并入扁条闸，已撤。）
- PATCH（12-22，CV4，**收紧批**，全书生效，**指纹变更：char_decide（seed_admit 代码）过期**，只收紧放→审，CV3 核 001 g13→g14 存疑格）：`seed_admit.near_agree_veto` 缺省开（缺省不进参数 dump），放行字与 3b 近字组「量形解法」结论冲突退待审：已放行、非人裁、放行字在 `near_agree_groups`（缺省 ts＝土士）的 3b 候选里，而该组量形解法 `near_agree_solvers`（缺省 bars＝上下横长比）`agree` 给了同组另一个字（语义不同）→ 退回待审，疑问码 `near_agree_conflict`（待审原因落 near_form_guard；manager `reasons._near_form` 同批认）。依据：001 g14 放行格里 3b 结论与放行字冲突 12 格，看图只有 166:1:7（图是士放成土，bars 士 0.17）真错；134:11:12 是切并格（归切分）；其余是 3b `ids`／`ss_bars` 说错（土、十放对：001/002/004 ts 土 8 格、ss 十 8 格、康熙03 十 2 格都放对）。所以**不认 ids 解法**（13 个包里它与放行字冲突 400 余格，几乎全是 3b 错或异体 微㣲／會㑹／象𧰼）、不扩到 ss。13 个包（001/002/004、康熙03、后汉书01/05、汉书13/23、脉经2–6）按此规则只命中 166:1:7 一格；001 g14 包 15 页回放放→审 1（就是它）、审→放 0。只收紧，人裁不动。

- PATCH（12-22，CV4，全书生效，**并入 gap_hint 同批**）：`gap_hint` 加读序护栏 `align_ref_fuzzy.broken_jiazhu_cols`：缺口区碰到「夹注连段被一个整格从中间打断」的列整段不给提示（读序按段内先 a 后 b，被打断后前后两段 a／b 交错，参校的 a 半列文字会填到 b 半列的格上）。起因：001:120:6 第 16 位一格夹注被切成整格（CV2 已钉待重切），14 格提示整段错位（图读「揚以辟之勤大命」，提示给「案銘文拜稽首曰」）。001 38 页提示 258→227（p120 c5–6 的 30 格＋62:7:25 去掉，CV3 归因 W 类 15 格里 14 格去掉；另 1 格 62:6:6 是参校本异文「予有言，有視水見形」，图作「人」，提示本来就是参校字，保留）。

- PATCH（12-22，CV4，全书生效，**并入 gap_hint 同批**；**只改待审原因，放行与字不变**；配 manager 同批改 `reasons.Cell.gap_fill`）：`gap_hint` 命中的格 `cell_ref_kind` 记 `gap`（新增取值），`char_decide_reasons.Cell.gap_fill` 认它：参校有字、只是没对进链，不报整页／整列没对上（S01／S02），落 ref_gap，不新增原因码。条件：本格不是夹注半格且列内前后各一格不是夹注、本格与前后格无半截／宽扁／溢墨旗、本列无切分疑问（seg_defect／jiazhu_uneven／seg_kind 细分）；备选切法列不认（`_align_for_seed` 丢这些列的 cell_ref_kind）。字仍只作点校候选，永不当放行证据。001 38 页 S01/S02 199 个有提示的格里 41 格符合条件（多数在夹注列或邻夹注／有 frag 旗，仍报 S01）改落 ref_gap，看图切分对约 40/41；放行与字 0 变。

- PATCH（12-22，CV4，全书生效，**指纹变更：align_ref 起过期**，并入上一条 gap_hint 同批；**只改待审原因，放行与字不变**）：`align_ref.gap_noref` 缺省开（不进 dump、写 false 才进）。difflib 两个 ≥4 字 equal 锚之间、载体格数 ≥4、参校窗口字数 ≤ 格数/3（`gap_noref_ratio`）的缺口区，一列有 ≥3/4 的格落在里面 → 该列并进 `none_cols`（与册配置列级 none 同口径，cv `char_decide_reasons`／manager 按设计无参照，落 `ref_none_solo`，不再 S01／S02）。典型：署名行「烏程嚴可均校輯」「林億等類次」，参校本没有。不写 chars／coord／ref_hint，seed_admit 不读 none_cols。回放：001 38 页只 p74 第 2 列（6 格 S01→ref_none_solo），脉经 4 全册只 p3 第 2 列（「朝散大夫…林億等類次」，看图是署名行，对），后汉书 05 103 页 0 列；放行／字 0 变。

- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**）：`seed_admit.alt_select_skip_held` 缺省开（缺省不进参数 dump、写 false 才进）。备选切法选列（`seed_admit_altcut`，「备选少至少 2 个待审就换列」）数待审时，不计入收紧闸退下的格：`evidence.demoted_from.by` 是 variant_tie／iron_near_pair／ref_diff_hold，或 `evidence.lane_skip.why` 是 variant_emb／weak_variant／near_pair。起因：任何「只退待审」的新闸都会让主切法多几个待审，间接触发换列、换字、审→放（脉经1 1:48:8:13 疾→喉就是这样来的）。本机回放（A1＝dev 头，A2＝加本规则）：脉经1 65 页翻列 2 列、放→审 2 格、字变 0、审→放 0；汉书 40 193 页与史記 03 可回放的 8 页规则开关逐格相同。alt_noref 与 rare_ref_wenyi_hold 无标记，不在名单里。

- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**）：`seed_admit.variant_lane_weak_hold` 缺省开（缺省不进参数 dump、写 false 才进）。按整理本放行异体对的两路（`edge_pair`、`follow_ref_variants`）遇「库 unsure＋上下文 margin 不足＋replace_align」三条同时在时不放，退待审（只写 `evidence.lane_skip={why:weak_variant}`，不加疑问码）。起因：脉经1 1:48:8:13 金标疾、放成喉（异体边 喉/㗋 在 config/hanzi/core/edges.tsv，与三笔登记表无关）；`rare_ref_variant_hold`（69a59570b）让第 8 列主切法多一格待审，选列改选备选列，备选列该格 cov 0.9715 过 edge_pair 门槛 0.92（主列 0.912 过不了），该路径本身证据不足。本机重放该格退回待审。

- PATCH（12-22，CV4，**收紧批**，全书生效）：`seed_admit.alt_noref_hold` 缺省开（缺省不进参数 dump、写 false 才进）。选定的备选列里，已放行、非人裁、走不看整理本的通道（iron／match_solo／coord_fallback／group_flow／context）的格，若备选对位（文字对位与坐标对位）在这一格没有字 → 退回待审（doubt `seg_defect`、`evidence.seg_kind=alt_noref`、`evidence.alt_noref=<放行时通道>`，待审原因归 seg_defect，不新增码）；本页没有参照不判。依据：脉经备选列放行格看图，无对位字的非 ref 通道放行 20 格里明确错 4（4:40:3:5a 土、4:40:3:6 卜、5:46:3:1a 一、6:39:4:4 會）、存疑 4、对 12；他书 33 册备选列 7 格（后汉书05:213:2 夜漏刻 3 格看图对）；370 列 7,286 放行格里共 27 格（0.37%），审→放 0、字变 0。报告 ai-team `domain/CV/CV4/备选切法选列调查-1222/`。seed_admit／char_decide 指纹变（有备选列的册输出会变，其余册产物逐字节同）。

- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**；纯收紧，只会放→审）：`seed_admit.near_pair_noref_hold` 缺省开（写 false 才进 dump）：已放行、**通道 iron**、非人裁、放行字属 `iron_near_pair_pairs`（氏氐、木本、正止、末未）且这格**没有整理本对位字**的格退回待审（`_near_pair_noref_pass`；疑问码 `iron_near_pair`、`evidence.iron_near_pair.noref=true`，原因沿用 near_form_guard，没有新原因码；CV0 18:44Z 定只管 iron）。起因：康熙宋体细横被入库清边吃掉，库里正／氐／本当主，iron 无整理本时放错。康熙03/04 iron 命中 14 格（03:37:2:19a、39:5:9a、51:2:6b；04:31:7:19a、41:1:17a、41:8:17b、54:7:8a、57:1:10a、85:6:18b、86:1:9a、97:8:21a、98:5:20a、125:8:21a、129:2:4a）原图加整列文意核全是错放；context／match_solo 命中 9 格全放对（含 03:43:1:17a 止），故不管。根因在入库清边（`normalize.remove_edge_specks` 规则2 删细横约 1.7%、row_segment 格上沿压低 2–4px），两处改好后须重量这道闸还需不需要。
- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：human_chars 读口，各步读人裁处随之变；只放回被机器作废的格人裁**）：库内审阅改标（`stale_verdicts.tsv` 的 `glyph_audit relabel`）若是**机器规则改标**（事件 payload.source 以 `auto_rule` 结尾，或批次以 `selfcheck-`／`H-auto-` 开头，事后被回填成 human），不再作废该格用户原来的人裁（`feedback.lookup._voided`／`human_chars`，CV0 12-22 16:55Z；史記06:63:2:8「所」、02:61:1:8a「沌」，库被机器改成半格图的「戸」「屯」）；用户自己在控制台改标、撤库（evict）照旧作废。放回后这格的库刻例若与人裁字不同，走上一条的冲突规则（机器库例摘掉，人裁照放）。**放回前再核一道**（`seed_admit_prep.restore_unsupported`，SJ 17:06Z，史記01:70:6:3 人裁「郎」绑错了位、图和原句都是「部」）：放回的格人裁字要与现格整理本对位字一致，或与库首位一致且相邻两三格的整理本对位字里没有这个字；对不上就不放回、退待审（`human_unbound`，status `restore_unsupported:no_agree|neighbor_has_it`，`other`＝整理本字或库首位）。`human_chars` 多一个可选出参 `restored`。**用户改标与格人裁冲突不自动选一边**（CV0 12-22 16:55Z，史記01:26:6:17a 東／束、03:7:1:10a 瑜／踰、02:99:3:19b 蕝／絶；改刻例标签说「这张图是哪个字」，格人裁说「这一格录哪个字」，形近字下可以不同）：格人裁被用户的库内改标作废、之后这格没有更晚的有效人裁 → 退待审（`human_unbound`，status `lib_conflict:user_relabel`，`other`＝改标的新字），库快照里有没有这条改标都一样（`human_chars` 的 `voided` 记录多 `via`／`new`）；库里同时有另一个真人字且同图时 `lib_event_conflicts` 也一样退待审，不再取库字人裁字与改标字按**本册码位表**（`book.canonical_char`，不看异体表）归一后相同的不算冲突（QTW 18:18Z：全唐文 鎭／鎮、絶／絕、凜／凛、彚／彙、旣／既 13 格，不退待审；用户定过两码位都保留的 𨼆／隠、嵗／歲 不在码位表，照样退待审）。（取代 12-22 上午「真人更晚改标取最新」，全唐文104:50:1:21 訝 因此也多一次人点）。
- PATCH（12-22，CV4，**收紧批**，全书生效；**指纹变更：char_decide（seed_admit 代码）过期**；可能换字，量到的见下）：人裁与字形库人裁刻例冲突的处理，规则按 CV0 13:50Z、QTW 13:59Z 定。字不同按**本册码位表归一后**比（巿＝市、朢＝望 不算冲突）。①**格上有效的人裁与库字不同**：库刻例图对不上本格（相似度<0.9，见③）或库刻例是机器规则改标（来路批次 `selfcheck-`／`H-auto-` 开头，如 selfcheck-1128:auto_rule 回填成 human）→ 库那条摘掉，格人裁照放，只进冲突清单；库刻例是**同图的真人裁**→ 比先后（库 evidence.ts／入库时刻 对 格人裁时刻）：库更晚取库字照放（史記01:32:2:9：格人裁「告」10-28，用户 11-30 看图改「竣」，图是竣）、库更早格人裁照放、分不出先后 → 退待审（`human_unbound`／`ruling_conflict`，status `lib_conflict:same_image_unordered`，`other`＝库字）。②**格人裁已被库的撤下／改标标记作废、库里另有人裁字**：库刻例是真人裁（同图、更晚的改标，如全唐文104:50:1:21 用户 11-17 看图改 訏→訝）→ 取最新，库字照放；库刻例其实是机器规则改标 → 退待审（`lib_conflict:stale_voided`）。manager 已核不校验 status 枚举。纯函数 `seed_admit_prep.lib_event_conflicts`；`feedback.lookup.human_chars` 多两个可选出参 `voided`／`human_at`，`bindings.rebind_library_shapes` 多可选出参 `origin`。③**库人裁刻例须与现格同图才当本格人裁**（`seed_admit.human_lib_cell_check`，缺省开；`human_lib_cell_sim` 缺省 0.9）：库里存的图（instances.patch_png）对现格字块 elastic 相似度 <0.9 的，不当本格人裁，只当普通刻例参与匹配（查不了——缺字块／库里没图——照旧）。起因：库里按格号存的人裁刻例，重切／绑定表顺移后可能指到别的字（全唐文004:175:7:7 刺 被顺移到 7:9，实为鄭；殿本01:87:5:2、史記03 九格）。回放（干净 dev 基线对改后，同产物、同库）：全唐文004 5 页约 960 格仅 175:7:9 一格变（原放「刺」human→放「鄭」match_ref，看图鄭对）；全唐文007:81 175 格 0 变；史記03 6 页 1367 格 0 变；殿本01 p87/88 476 格 0 变。关：`params.seed_admit.human_lib_cell_check: false` 回③旧行为（①②无开关）。

- PATCH（12-22，CV4，全书生效，**无指纹变更**）：4b 泛古籍语料缺失硬预检。`corpus/external/*.txt`（按 sha 存 R2，登记表 config/corpus-registry.json）缺了或内容与登记表不符时，`guji-cv step/pipeline` 起跑前拒跑（退出码 2，`--allow-missing-deps` 不放行，只认 `GUJI_ALLOW_NO_CTX_LM=1`）；`_deps.json` 记 `corpus`。此前 `context_decide` 缺语料不报错，n-gram 语言模型只剩本册整理本，产物照出；册钉了语料库的由 `require_pin_clean` 拦，**没钉的册、`GUJI_CORPUS_DRIFT=warn` 的回放拦不住**（史記16 回放基线缺语料，量出一格假的 审→放）。只查缺省语料目录，测试自带小语料不受影响。
- PATCH（12-22，CV4，**收紧批**，全书生效）：`seed_admit.alt_slot_guard` 缺省开（备选列头多出一格、整列格号后挪的列不挑备选；缺省不进参数 dump、写 false 才进）。回放：三国志01 p46／156／216、脉经4 p60、脉经5 p21 共 5 页（同代码开关关／开、字形库非空）全部 0 翻转；静态：脉经1–6、三国志01 里护栏不会摘掉已挑中的列。char_decide 指纹变。

- PATCH（12-22，CV1，**版面批**，**指纹变更：border_detect 起过期**，仅 `column_grid` 书／走折线的书实际变）：①网格模式 `fat_edge` 选项仍按窄搜漏检数挑，选定后才用 `verify_slots(wide_tol_frac)` 补验强印线（避免 003 p19/p23 左框移位）；补验强印线只在窄搜缺槽 ≥40% 内部槽时做（`WIDE_RULE_MIN_MISS_FRAC`；只缺一两槽的页补验会把已对上的线换到旁边弱线，脈經 p35 偏 23px、p14 偏 12px，已回原样；001 p45/22/34 保留；脈經金标 mj03:16 第 4–6 线补验后顶端偏 14px 也因此回原样）；②新参数 `border_detect.bend_outlier_px`（缺省 36，0＝关，缺省值不进参数 dump）：折线某内线某折点相对同页中位位移多出 >36px 且那段无连续印线（沿线墨覆盖 <0.55）时退回同页位移（`seg/polyline.fix_bend_outliers`，在 col_ink_recenter 之后、人钉／非正文页不动）。修脈經 5:46 右三线页顶偏 44–51px；全上古文 001 p74 左缘同源，023 p132/p146 等真印线不动。回归：001 变 15 页（仅离群页）、p137 不动；023 抽 6 页 0 变。测试 tests/seg/test_bend_outlier.py。

- PATCH（12-22，CV2，**归 v0.12.15**，赶不上 rc 放 v0.12.16；**指纹变更：row_segment 起过期**，开着 cover_tpl_dp 的册）：`row_segment.cover_tpl_cols` 缺省 4→5（卷首叶前 5 列做字形模板 DP；第 5 列是篇名行，如「淮南衡山濟北王傳第十四」「谷永杜鄴傳第五十五」，原来按格网切会把相邻字并格、笔画粘格）。汉书 p2 九册（07 28 36 38 40 41 42 44 45）：28/36/38/40/42/44/45 的第 5 列由并格改成一字一格，07、41 的第 5 列 DP 不用、不变；后汉书 8 册标题页 12437 列 13 列变，逐张看图 0 变坏（20:3:5、26:141:5、25:103:5 等变好）；汉书 8 册 14 个卷首页（含整理本第 5 列超 12 字的长行页 01:20、35:122/184、11:2、22:2、36:62、41:88）与三国志 15 个卷首页 cols=4 对 5 抽样看图无变坏（03:7:5「董卓李傕郭汜袁紹子譚尚」一字一格）。em 取「cover_tpl_cols 以后的列」的中位格高，列数变了会让前几列的 em 微变（36:62:2 变好）。44:2:3、45:2:3 职名行字距很大，模板窗长不够，不在此列。`


- PATCH（12-22，CV3，表格页适配器接线，**缺省关**；产物另记 `table_src`（原图文件 sha256、代码指纹／版本、参数，供补丁包不带字块时按同一输入重画）；指纹变更：table_chars（新步，无→新值，不在任何缺省管线、关着无产物，既有各步指纹 0 变））：新 Step `table_chars`（`steps/table_chars.py`，不在任何缺省管线；`params.table_chars.enabled` 缺省 false 不进 dump）读 `border_detect_gate` 的 `table_grid`，产 `table_char_index`（PageChars）与 `table_char_patch`；`RunContext` 统一读口：管线里有该步时 `product("char_index")` 并入合成列并写 `col_x`／`strip_x`，`image("char_patch")` 表格键转 `table_char_patch`；`Pipeline.upstream` 把它算读 `char_index` 各步的上游。管线里没有该步＝读口一行不动。
- PATCH（12-22 CV2，改 6d788f3 里的 boundary_net 部分）：**`row_segment.boundary_net` 全局缺省退回关**（6d788f3 曾设为 `boundary_net_shiji_v1`、`boundary_net_swap` 缺省 1）。证据：朱楓林集（刻本）cut-2d 149 列，不开 col_exact 0.9664、缺省开 0.9597（好转 0、变坏 1）；脉经册 1（原本没开）缺省开变坏 3 格（1:40:12、1:50:4、1:53:10）。6d788f3 的目标线门槛 0.5 另把脉经册 2–6 旧规则里 39 次低分（0.23–0.43）挪线丢了，数据监控线看图：变坏 17 列里 15 列是这一类。做法：①`boundary_net` 缺省 ""、`boundary_net_swap` 缺省 0；②门槛变参数：`boundary_net_pmin`（缺省 0＝6d788f3 之前旧规则）、`boundary_net_swap_padd`（缺省 0.3）；③试过薄格防护（挪线后某格新高 <0.55×period 且缩 >30% 就退回）：只修脉经 1:53:10，却在后汉书 05 第 100–159 页 7 列退回了高分（0.8–0.96）的挪线，已不采用；④文渊阁写本组层写 `boundary_net: boundary_net_shiji_v1`、`boundary_net_swap: 1`、`boundary_net_pmin: 0.5`、`boundary_net_swap_padd: 0.5`＝6d788f3 现行；已自己开了 boundary_net 的书（脉经册 2–6、史記）照旧用旧规则。**指纹变更：row_segment 起过期（与 6d788f3 同批，随统一重跑）**；缺省关的书 row_segment 指纹回到 6d788f3 之前的 boundary_net 口径。

- PATCH（12-22，CV2，仅脚本、不动 Step、不影响指纹）：`scripts/shiji_dzg_layout.py` 生成格位表时在表旁写 `layout_slots.meta.json`（各册页钉位内容指纹 `pins_sha`），guji-manager 交单预检据此拦「页钉位改了而格位表没重生成」（汉书 23 p5–7、三国志 66 页 `row_offset` 事故）；单测 `tests/cut/test_shiji_dzg_layout_meta.py`。

- 题名列噪点格重建（`roster_segment._noise_cell_refit`，随 `roster_title_dp`，PATCH）：字数上限 6–9 放到 12（「趙尹韓張兩王列傳第四十六」）；带在去斑图上找、格界回原墨定，只补被去斑削矮（<中位高 0.8 倍）的带、补后不超过 1.1 倍中位高，整字高的带不动。汉书 41:2:5 十/六分格；后汉书 8 册 12437 列 A/B 逐格同；**指纹变更：row_segment 起过期（文渊阁 wenben 册，题名列噪点格重建）**——seg_impl=wenben 的册 row_segment 依赖含 `impl/wenben/roster_segment.py`，随版本带出（`check_fp_change` 不带 book 看不到，CV0 补 keben/wenben 双算）；殿本、全唐文（keben）指纹不变。
- PATCH（12-22 CV2）：`estimate_shared_period` 短列过滤加护栏。6d788f3 起只留长列（跨度≥180px）估页级周期；与旧口径（所有跨度≥20px 的列取中位数）相差不超过 5%（`PERIOD_FILTER_MIN_DIFF`）的页沿用旧口径，崩塌（>5%，如史記 42:2 的 96.5、汉书 13:89 的 70）仍只用长列。起因：后汉书 05 p176 旧口径 121、只留长列得 123，版框 2512÷123＝20.4 行落在 `effective_body_slots` 的边（20.45）上，整页 8 列各少一格（第 7 列「部」「日」并格）；本册整册 232 页只此类 3 页两口径不同、相差均 <2%。**指纹变更：column_geometry 起过期（与 6d788f3 同批，随统一重跑）**；对 6d788f3 之前的包，周期只在崩塌页上与旧代码不同。测试 `tests/cut/test_wenyuange_seg_opt.py::test_estimate_shared_period_small_gap_keeps_old_median`。
- 题名列噪点格重建（`roster_segment._noise_cell_refit`，随 `roster_title_dp`，PATCH，**归 v0.12.15**，CV0 12-22 定；v0.12.14 三史补丁线不带切分改动）：字数上限 6–9 放到 12（「趙尹韓張兩王列傳第四十六」）；带在去斑图上找、格界回原墨定，只补被去斑削矮（<中位高 0.8 倍）的带、补后不超过 1.1 倍中位高，整字高的带不动。汉书 41:2:5 十/六分格；后汉书 8 册 12437 列 A/B 逐格同；**指纹变更：row_segment 起过期（文渊阁 wenben 册，题名列噪点格重建）**——seg_impl=wenben 的册 row_segment 依赖含 `impl/wenben/roster_segment.py`，随版本带出（`check_fp_change` 不带 book 看不到，CV0 补 keben/wenben 双算）；殿本、全唐文（keben）指纹不变。

- PATCH（12-22，CV3，**指纹无变更**）：`PageChars` 加可选页级 `col_x`/`strip_x`（半文半表页列位置，约定见 `doc/formats/table_cells.md` 5a），空不落盘、正文页产物逐字节不变；适配器写入尚未做。

- char_decide 人裁通道格的 `evidence.pin_level`（2026-12-22，CV4）：`human`＝人裁、`ai`＝AI 钉（level=ai，如「AI文意多数放行」批，康熙03 12 格曾被当人裁）、`library`＝字只来自字形库 provenance='human' 记录、事件里没有这格，**级别未知**（`glyphdb_admit` 人裁与 level=ai 的钉都写 human，机器自动补的 `auto`／lib_backfill 不是）；`channel`／`provenance` 仍记 human 不动。`feedback.lookup.human_chars` 返回值改为 dict 子类 `PinTexts`（内容不变，多一个 `.levels`）。**指纹变更：char_decide 及下游起过期（产物多了 evidence 键，不能走 code_equiv）；与一次本来就让 char_decide 过期的版本同发，归「收紧批」；manager 五处读 human 通道的消费者要先改按事件 level 查（GM2）**。分支 `claude/pin-level-evidence`，未并 dev。

- 删开关 `context_decide.consensus_as_unsure`、`align_ref.coord_consensus_not_same`，行为固化为默认（2026-12-22，CV3，Sheldon 12-21「开关缺省开」令；12-05 已缺省开，中心库 books／files 里没有书写 false，史記／殿本／全唐文／文渊阁组的 book_defaults 仍写 true，被忽略无害，各书可顺手删）。**指纹变更：context_decide、align_ref 起过期（参数 dump 少了这个键；行为与缺省开时逐字节相同，出过 v0.1 的册不重跑）**，随 v0.12.11。

- 识字开关缺省开（2026-12-21，Sheldon「开关缺省开」扫描，CV3）：`glyph_analyzer.cand_src`、四步 `alt_columns`（`glyph_near`／`glyph_candidate`／`cell_traits`／`glyph_analyzer`，四个要同开，缺一整列不出备选版）。缺省不进参数 dump，写 `false` 才进。`cand_src` 只加证据（`evidence.cand_src`、`n_ex`），`carve` 为空不并候选，没有字形库时不写 `n_ex`；`alt_columns` 在上游 `row_segment.alt_cut`（缺省关）没出备选列时产物逐位不变。**指纹变更：glyph_near、glyph_candidate、cell_traits、glyph_analyzer 及下游起过期（缺省开改了参数 dump；出过 v0.1 的册不重跑）**。不开并把原因写进开关注释：`glyph_ocr.enabled`（要外部模型，全唐文 061 起暂停，只康熙字典开）、`glyph_vis.enabled／guard／accept_legacy`（调大模型、放行类须过降人审框架；accept_legacy 只供 A/B）、`rare_candidates.struct_rerank`（要 struct_probe 检查点、效果未量）。`cell_traits.residue_touch` 本次未动。

- PATCH（12-23，用户定；**指纹变更：无**，`wenyi.json` 不进任何 Step 指纹）：混用字组登记表加 `p:天夭`（mixed、global）：天、夭刻形太像，所有书只按文意判，不按字形分。`handling.json` 没动，3b 仍出证据。

- PATCH（CV0 12-23，总管定）：`border_detect.bottom_bar_reslope` 改回**缺省关**、关时不进参数 dump（与 v0.12.16 同口径）。A21 查出 v0.12.17 缺省开时全上古文 001（去 p34 后 175 页）有 5 页 12 列的末字被切：p23 列 2/3/4/9、p29 列 3/8/9、p32 列 3/4/6、p36 列 13、p38 列 2，原因是下框上提压进末字；汉书13、脉经5 0 页变。丢正文不留在缺省里，确有好处的书在书层或按页写 true（全上古文 page_switches 已有 4 页显式开，005:30 的显式关现为冗余）。**指纹变更：border_detect 起过期**（代码哈希变；用 v0.12.17 切过的册重切时 border_detect 起重算）。

- 补记 v0.12.17 已知问题（12-23，保住人裁线查因，修复 220d32978 随 v0.12.18）：冷启动种子格（provenance=seed）被 follow_ref 当成可改的格，种子字形换成了整理本的异体（朱楓林集 1 徤→健、柰→奈、宫→宮×2）。有冷启动字卡又开 follow_ref 的册，验收时按 `evidence.follow_ref` 且 `channel=seed` 筛一遍，命中的等 v0.12.18，不按 v0.12.17 换包。

- 更正 v0.12.17 说明（12-23 协调者定）：`column_geometry.col_kind_relax` **旧架构里不再开**（不是「下一版缺省开」）。用户 12-22 定切字先落地新架构、v0.12.17 是旧架构最后一版切分改动，晚于 12-21 选缺省开，以后者为准；朱楓林集 01:76:1（整宽路宽/中位约 1.10 阈值边界误判）与判据边界已作样本交新架构（CV2）。

## [0.12.19] - 2026-12-23（换页图补锚绑定；三史重跑版）
- **组成**：rc＝dev bef34a68d，**撤回 f24571a43**（切分档票带字口径，等用户在 GM4 卡上点；rc 上 revert，dev 上保留）。
- **指纹变更：char_decide、glyph_candidate_late、glyph_final 起过期**（中间各步随上游过期）。
- **换页图补锚**（97e302fc6＋bef34a68d，char_decide 起）：`backfill:pageshift`／`shift:revs` 补锚优先于事件自带框，并与按 u 找到的格互核；只在现行页表 rev 与锚里 source_rev 相同时生效。配 manager ≥0.8.111（anchor-shift 写补锚档、单子带 shift_revs）。**三史换图后重跑须用本版。** 已知：册 yaml 钉了 source_rev 的，RevGate 先按旧 rev 丢事件，补锚轮不到生效（三史未钉，不受影响）。
- **3c 按需支持备选切法列**（b64a214b1）：glyph_candidate_late／glyph_final 支持 alt_ids，预检不再拒 alt_cut。
- **评测与金标**（不动产物）：金标采集认 `evidence.not_gold`（4d8f7ed24）；评测留一按物理格摘除（0fab6ec90）。
- **底库 b45**（同 v0.12.18）。**manager** ≥0.8.111（三史重跑）。
- **不带**：f24571a43；开关清理的删除（未合进 dev 的批）。
- **已知问题（v0.12.18、v0.12.19）**：模型切法换列（`alt_cuts` 表行带 `src: model:`）会把已和整理本相合的两个字并成一格（全上古文 020:155:12 列尾「者一」）。现无书开；**v0.12.20 前任何书不要用模型切法正式换包**。

## [0.12.18] - 2026-12-23（证据计分一二期＋v0.12.17 两个已知问题修复）
- **组成**：rc＝dev a93532aa3（12-23 固定点，含 PR #2844 证据计分一期、#2845 二期）。
- **指纹变更：border_detect 起过期**（自身变的 6 步：border_detect、glyph_match、char_decide、cell_state、group_decision、decide_gate；中间各步随上游过期）。对 v0.12.17 切过的册：border_detect 起整链重算。出过 v0.1 的册照旧只标过期、不重跑。
- **底库 b45**（＝b44＋config/near_groups/v2.json、shape_pairs.json，dev 6d40c32ef 死𭮀单对组；repo_commit 90f340fe9）。钉语料的册先 `guji corpus pin --vol <册> --global-ver 45 --book-ver <书库号>`，交单 book_overrides corpus: 新号。
- **manager**：≥0.8.108；三史重跑另要 ≥0.8.110（uid advance 只跳过平移页，执行机记 partial）。
- **修 v0.12.17 已知问题**：①`border_detect.bottom_bar_reslope` 改回缺省关（436e66d24；全上古文 001 五页 12 列末字被下框切掉）；②冷启动种子格不再被 follow_ref 换成整理本字（220d32978；朱楓林集1 徤→健、柰→奈、宫→宮×2；CV4 统计三史、史記、全唐文命中 0）。
- **证据计分一期**（#2844，char_decide 起过期）：放行改按证据计分；漢書、朱楓林集1、新唐书12、后汉书09、史記13 等两臂逐格 0 差异约 8.9 万格（朱楓林集1 border_detect 起 13,654 格 0 差）。
- **证据计分二期**（#2845，含 CV3 cand_id，glyph_match 起过期；border_detect、align_ref 已登 code_equiv）：只会放→审、不会审→放；U1 只管登记异体对。退审数：漢書40 3、脉经2 56、史記24 260（0.62%）、三国志09 0、后汉书09 0、全唐文063 20、康熙03 315、康熙04 ≥502；人裁格两臂 0 变。全表 ai-team domain/CV/CV0/证据计分-二期回放-1223/README.md。
- **其他**：己已巳规则（41dbc9f37：成無己／陳無己／字無己 判己，年号＋己＋◎ 弃权）；fd389e596 `border_detect.split_offset_flag` 拆页切偏页旗改显式配置、缺省关（只文渊阁组层开，发版后 CV1 发 wenyuange@27）；532476749／0f4054b31 只带 u 的网站票按 u 绑格、匿名号自确认仍算读者票；618db6f24／96646285b 决定行格位须为整数；54a768c96 等模型切法列护栏（无模型切法的册逐字节不变，已登 code_equiv）；58e237e70 底包预检（只读）。
- **不带**：开关清理的删除；replace_form 改法（康熙04 B 臂在量，下一版）。
- **已知问题**：执行机收尾前补身份账遇换图平移页，manager <0.8.110 会整册不入账、带 u 无框的钉在切分变了的页上绑丢（汉书12 12:20:8:15）。

## [0.12.17] - 2026-12-23（切分合并版：旧架构最后一版带切分改动）
- **组成**：rc＝dev 84709c94c（12-23 固定点）＋合入 v0.12.16（main fd95ba054）＋点名摘入 c2133c6d9（测试缺 torch 跳过）、e37df1f68（没钉语料的册按步带活表哈希）。84709c94c 之后进 dev 的其余提交不带。清单与带／不带理由：ai-team domain/CV/CV0/切分合并版-dev不能发清单-1223/。
- **指纹变更：seal_detect 起整链过期**（25 步：seal_detect、border_detect、column_warp、column_band、column_end、column_geometry、row_segment、cell_shrink、context_decide、align_ref、char_decide、cell_state、group_decision、glyph_near、cell_traits、column_crop、各闸；新增 glyph_candidate_late、glyph_final、table_pre、table_chars 四步，缺省不跑）。出过 v0.1 的册不重跑；其余册升这版从 seal_detect 起重跑。
- **没钉语料的册**（e37df1f68，取代 fa8a88201 写法）：读语料的步把用到的语料表哈希带进指纹，这些册升版后从该步起过期；已钉语料、corpus_dev 的册指纹口径不变。已知影响：全唐文 121–248（无包）、字貫 993dm79nup 24 册（无 main 包）、98y6h42f41 册 3–5；只查了 9 本书，**各书线请自查没钉语料的册**。
- **align_ref.carrier_fn**（CV4 f6be73edb，GUJI-800，协调者 12-23 03:00Z 定随这版过期、不登 code_equiv）：共识升档的 same 不当锚定载体，走候选首位。align_ref 起过期（这版本来 seal_detect 起整链过期，无额外代价）；零差异证据：殿本 vol02 全册、全唐文 005／史記 01 各 14 页关掉共识升档后 4a 产物逐页相同（CV4 本机对照，见该提交说明）。
- **证据只有记录器等价的降闸**（CV4 C-1／C-2 搬家 f4747e3d0 等）：jiazhu_uneven、seg_box、near_pair_noref、group_flow_variant_weak、near_agree 五道样本里没触发，只有记录器等价证据。
- **丢票留痕**：这版起 char_decide/_revgate_dropped.json 在丢 0 条时也写（n=0）。KX／manager 判「丢票 0」改看「文件在且 n=0」。
- **v0.12.15 切过的册**：换到这一版（v0.12.16 的补锚、来源被撤闸都在）。
- **已知问题（这版不修）**：抬头字丢格（layout_raise_gate，殿本 23:119:7「太」，v0.11.37 起就有）；字貫 vol01:113 ocr_ruled 两列并一格（只字貫书层开）；col_kind_strip 缺省关不带缺省开（样本交新架构）。
- **已知问题：册 yaml 的 `expected_cols_pages` 比实际列数多写时会多出穿字竖线**（b13feb329 网格模式补验强印线，v0.12.15/16 没有）：新代码把线对到真印线后，多出的一槽插进字中间。例：全上古文 001 p22、p34 实际 13 列写成 14，p34 多一条 x≈1320–1352 的线；改成 13 即消失（CV1 12-23 核）。**各书线升这一版重跑前，先核自己声明过 `expected_cols_pages` 的页**（同一页的 border_detect、column_geometry、border_detect_gate 三处都要对）。声明正确的页没见此问题。
- **已知问题：真漏整列的页本版仍带不回来**（CV2 12-23 用 rc 抽测三国志、后汉书漏列页，一页都没救回；ai-team domain/CV/A22/漏列页抽测-rc0.12.17-1223/）。漏列页仍要书线写 `vline_overrides`，三史统一重跑前先备好（WYG）。汉书 `pitch_rescue_drop` 等新开关缺省关，不改变这一点。
- **配套**：底库 b44（切 rc 后出，各钉语料的册要改钉）；manager ≥0.8.104。
- 以下「0.12.17 明细」是 dev 上 v0.12.16 之前积累的逐条记录（其中已随 v0.12.14／v0.12.15 发出的条目照旧保留，以上面组成为准）。

### 0.12.17 明细
- **v0.12.15 已知问题补记（12-22 20:25Z，CV2 查因，协调者定不挡）**：41f945647 夹注切割代价项把切线挪进字中部，后汉书 09:50:2:20b「滅」框顶被削；后汉书 09＋三国志 03 共 3,222 列只此 1 列真退步。修法进版面批（CV2）：加「新线不许挪进字内」守卫，后汉书 09、三国志 03、史記 01 两臂回归。后汉书 09 落册前这一列由后汉书线手钉。

- PATCH（12-22，CV3，表格页大列号读口，**指纹无变更**）：`core/spec.py` 单位键与 `products/alt_view.py` 补丁键的列号放宽到 2–6 位（可解析 `p0012c110105s3`）；表格列号常量与拆解放 `core/table_cols.py`（`TABLE_COL_BASE`、`is_table_col`、`table_col_parts`），`clustering/ids.py` 再导出，`table_cut` 改从 core 取；`reading_order_key(cid, col_rank=None)` 加可选名次，`page_col_rank/order_columns` 按版面位置排半文半表页；无表格列的页逐位同旧。

- PATCH（12-22，CV4，**收紧批**，全书生效，收紧；同版还有 `feedback.anchor` 的 `page_sha`（f7b684a9，加字段、判定零变化，manager 要同版））：**4b `context_decide` 上下文为空不再当上下文证据放行**。`gated_ngram` 策略下，同列前文没有已定字（列首、前文都弃权）或决策没用上上下文（`used_context` 假）时，margin 只来自先验，原来照样挂 `source=context` 去走 char_decide 的 context 通道（康熙03 全册 127 格这样，1 格因此放行）；现在弃权（`source=prior`、`char=None`），并在 `DecisionRec` 上留可选字段 `abstain="ctx_empty"`（没有时不落盘）。不新增待审原因码；`oracle_llm`／`prior` 策略不动。起因：GM3 12-22 报「夹注格取不到上下文、空上下文下 AI 文意仍放行」，cv 侧排查（4b/context_rank/ctx_fill/wenyi.context/final_ctx 按格号在本页产物里取上下文，不存在按书文取不到的问题；唯一同型漏洞是本条）。context_decide 指纹变。**12-22 补修**：弃权只管本格、仍按原口径进同列前文（初版连前文链一起断，史記16 回放出 16:90:1:17 曰→日 审→放，后面格丢了真上下文使 hard_pair 护栏失效）。

- PATCH（CV3 12-22，3c 按需触发；**指纹变更：无**（新增两步 glyph_candidate_late／glyph_final 缺省关；context_rank 挪位后产物逐字节不变，已登记 code_equiv，不过期）——旧产物 trigger 为 None 不落盘，其余步指纹不变）：新 kind／步 `glyph_candidate_late`（定字 char_decide 之后只给「未放行＋走弱通道」的格算 3c，产物 `PageCand.trigger={rule,ids,alt_ids,n_cells}`，判缺一律走 `PageCand.expects()`）与 `glyph_final`（按需 3c 并进收尾，同一 merge_cell 重合，产物同 FinalRec）；`context_rank` 挪到 glyph_final 之后（可选上游多了 glyph_final／glyph_candidate_late，产物不在时不进指纹；朱楓林集1 p40–43、脉经2 p1–30 新旧产物逐字节同，已登记 code_equiv），按需书读合并结果，没触发的格记 `why=not_triggered`；触发规则缺省 `post_decide_v2`（反向名单：未放行＋放行通道不在强通道只有 match_ref 的格；v1 弱通道正名单仍可选）；`glyph_final` 带过收尾的 alt_columns；预检 `check_hard` 加按需 3c 冲突（含 alt_cut 同开警告）（与全格二选一、read_3c／fuzzy_replace 拒稀疏、analyzer／final 要同开）。朱楓林集 1 四页重放：触发 7.7%，触发格与全格 3c 逐格相同。方案与口径见 ai-team domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md。
- PATCH（CV3 12-22，3c 按需触发；**指纹变更：无**——两个新步缺省关、旧产物 trigger 为 None 不落盘；`context_rank` 只多两个缺席时不进指纹的可选上游）：新 kind／步 `glyph_candidate_late`（定字 char_decide 之后只给「未放行＋走弱通道」的格算 3c，产物 `PageCand.trigger={rule,ids,alt_ids,n_cells}`，判缺一律走 `PageCand.expects()`）与 `glyph_final`（按需 3c 并进收尾，同一 merge_cell 重合，产物同 FinalRec）；`context_rank` 挪到 glyph_final 之后（**指纹变更：context_rank 起过期**——可选上游多了 glyph_final／glyph_candidate_late，产物不在时不进指纹，已有 context_rank 产物的册只因代码依赖变而判过期，出过 v0.1 的册不重跑），按需书读合并结果，没触发的格记 `why=not_triggered`；触发规则缺省 `post_decide_v2`（反向名单：未放行＋放行通道不在强通道 match_ref/ref_lib/ref_lib_coord/follow_ref 的格；v1 弱通道正名单仍可选）；`glyph_final` 带过收尾的 alt_columns；预检 `check_hard` 加按需 3c 冲突（含 alt_cut 同开警告）（与全格二选一、read_3c／fuzzy_replace 拒稀疏、analyzer／final 要同开）。朱楓林集 1 四页重放：触发 7.7%，触发格与全格 3c 逐格相同。方案与口径见 ai-team domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md。
- PATCH（CV3 12-22，3c 按需触发；**指纹变更：无**——两个新步缺省关、旧产物 trigger 为 None 不落盘；`context_rank` 只多两个缺席时不进指纹的可选上游）：新 kind／步 `glyph_candidate_late`（定字 char_decide 之后只给「未放行＋走弱通道」的格算 3c，产物 `PageCand.trigger={rule,ids,alt_ids,n_cells}`，判缺一律走 `PageCand.expects()`）与 `glyph_final`（按需 3c 并进收尾，同一 merge_cell 重合，产物同 FinalRec）；`context_rank` 挪到 glyph_final 之后，按需书读合并结果，没触发的格记 `why=not_triggered`；预检 `check_hard` 加按需 3c 冲突（与全格二选一、read_3c／fuzzy_replace 拒稀疏、analyzer／final 要同开）。朱楓林集 1 四页重放：触发 7.7%，触发格与全格 3c 逐格相同。方案与口径见 ai-team domain/CV/CV3/3c按需触发-2026-12-21/3c规则.md。
- PATCH（CV4 12-22，三国志 己已巳错放 29 格，对所有书生效；**指纹变更：char_decide 起过期（`utils/ji_yi_si_clf` 代码哈希、`config/groups/jys/rules.yaml`），jys 组 L1 规则改动；只会放→审或改成对的字，翻转清单见 ai-team `domain/CV/CV4/三国志己已巳错放成因-2026-12-22/`**；应随 v0.12.13，不进 v0.12.12）：①「前天干→巳」加干支合法性——天干＋巳只有 乙丁辛癸 成干支；「戊己校尉／戊己土」戊＋◎ 判己；甲丙庚壬＋◎ 只排除巳、不判己；②删规则 `jys-已+不有稱先屬在言引別别編全入改`（三国志放 57 错 6）；③「已經类」去掉 故／非（放 162 错 3，全是 已+故／非）。三国志 1112 格已放行己已巳回放：放→审 67（约 17 是错放，约 50 是对的已+有／在被连带退回，靠 L2／near-wenyi 接）、换字 10（戊己 巳→己 9 格＋11:147:5:16 巳→已，全对）；汉书 10／30 册 2＋4、后汉书 05／20 册 2＋1、史記 03 册 2、全唐文 031 册 4 放→审。
- PATCH（CV4 12-22，CV2／GM2 来信，随 v0.12.14；**指纹变更：align_ref 起过期（页产物多键，旧键逐字节同，不登 code_equiv）；下游只有 cell_state、group_decision、seed_admit（本来就随 v0.12.16 过期），开了 open_set_ref／ref_guard 的册 4b 也会重算**）：`PageAlignRef.col_ref_len`——整理本每列字数 `{列号:{n,n_c,n_a,n_b,line,skip_before,src}}`，给 GM2 换包拦截（列尾字被削时看出整理本该有几个字；格数＜n 必拦）和 CV2 整列漏切监控（`skip_before`＝相邻两列间整理本跳过的字位数）。n 为 null＝不知道，圈号列／夹注猜切 a、b 写 null，没键＝判不出。后汉书 01 实测 1368 列有键、1342 列 n＝格数、7 列格数＜n（真短列）；汉书 05 的 153 列 n 全＝格数。字段见 doc/参考/跨板块接口.md 第十三节。
- PATCH（CV4 12-22，CV2／GM2 来信，随 v0.12.15（主线下一版；三史补丁 v0.12.14 不带）；**指纹变更：align_ref 起过期（页产物多键，旧键逐字节同，不登 code_equiv）；下游只有 cell_state、group_decision、seed_admit（本来就随 v0.12.16 过期），开了 open_set_ref／ref_guard 的册 4b 也会重算**）：`PageAlignRef.col_ref_len`——整理本每列字数 `{列号:{n,n_c,n_a,n_b,line,skip_before,src}}`，给 GM2 换包拦截（列尾字被削时看出整理本该有几个字；格数＜n 必拦）和 CV2 整列漏切监控（`skip_before`＝相邻两列间整理本跳过的字位数）。n 为 null＝不知道，圈号列／夹注猜切 a、b 写 null，没键＝判不出。后汉书 01 实测 1368 列有键、1342 列 n＝格数、7 列格数＜n（真短列）；汉书 05 的 153 列 n 全＝格数。另给一格都没有的列写 `src="col_empty"`＋整理本该有的字数（整列漏切监控读它：汉书 18 p86 第 1 列 21 字、第 4 列「飛也」2 字，23 p6 左缘列，12／13 册成对拆列都报得出；整页错一列、整页没坐标对位的页读不到）。字段见 doc/参考/跨板块接口.md 第十三节。
- PATCH（CV4 12-22，CV2 来信，**归 v0.12.15**，与 col_ref_len 同批；**指纹变更：无——align_ref／coord／fill 已登 code_equiv（脉经5＋后汉书05 各 6 页逐字节同，底库 b43，不带 DRIFT）；CV0 12-22 定放下一批「按页参数」，不进 v0.12.15**）：嵌套小注（两字母子列，如 `18aa`/`18ab`，脉经 5:56:3）不再让 align_ref 整页崩：`align_ref._slot_of/_sub_of`、`align_ref_fill._slot/_sub` 改走 `align_ref_coord.cell_slot_sub`（口径同 `utils.cellkey.split_slot`，自带一份是为了不给 align_ref 新增 code_deps）；坐标对位 `column_units` 遇嵌套子列整列放弃、走文字对位。单字母格号行为不变：脉经 5（6 页）、后汉书 05（6 页，含坐标对位）旧/新 align_ref 产物逐字节同。第四步其余只认单字母的地方（`feedback/lookup.py` 强制夹注读口、`clustering/rare_panel.py`、`glyph_vis.skip_half`、`seed_admit_cell_state` 夹注不匀判）未动，见 ai-team domain/CV/A24 嵌套小注审计。
- PATCH（12-22 CV2，随 `blank_column_bars` 缺省开，不加开关）：`row_segment` 整列内容窗本无字墨（`_blank_column`）而弹性 DP 有解、却出了非空格时，改出空栏格网（列旗 `blank_column`）。成因：页周期对了（`period_frame_check`、卷题叶页不再因旧 col_kind_pages 整页跳过）后 DP 有解，版框下沿残墨成了一格（后汉书 02:70:5/6、74:1/5/6、130:6，04:48:5/6，20:2:4/5；01:184:2/4）。后汉书 02 全册、01 全册有／无本改对照只动这些空栏误格（02 变 6 列、01 变 2 列，均 1→0 格），列尾「一」不动。会改产物（指纹随 row_segment 变）。

- PATCH（CV1 12-22，汉书整列漏切；**缺省关，缺省逐字节同，已登 code_equiv**：汉书 12 册 6 页含 p6/12/30/44 逐字节同）：新增 `border_detect.pitch_rescue_drop`（缺省 0＝关，不进参数 dump）。列距救援按原线数拟不出时，再少 1..N 条线重拟（外列带放宽到 1.6 倍列距、合格旧线容差 14px）。动因：夹注页两行小字的中缝被当界行探出，一整列劈成两个半列、线数虚多，按原线数怎么拟都进不了列宽带，切字兜底判「假竖线劈开的半列」整列 0 格（汉书 12 册 6/12/14/30/38/44/46、13 册 24/26/32 页，WYG／CV2 清单）；开 2 后这 10 页列线全拟对（9→7–8 列、列宽都在 0.9–1.1 倍内，右缘外列 1.45 倍照收）。**只许去掉「劈半列的中缝」**（`only_split_seams`：被去掉的旧线必须是内线、两侧半列都窄过 0.8 倍列距、两宽之和 0.8–1.2 倍列距）：先前的版本会把汉书 12 p40 末尾 70px 书口条并进邻列、丢掉一整列正文，已修。开的话列数会变少、列号移位，人钉列级切分按列号认的书要先核。
- 路径→sha 表（`guji corpus/model/font registry`）重写时，旧表登记而本机缺文件的条目原样保留并报 `RegistryMissingFiles`，不再静默少写（12-22 a275e8c69 漏掉殆知阁两条，17e72e7fb 补回）；真要删传 `drop_missing=True`。不进指纹。

- PATCH（CV1 12-22，汉书整列漏切；**缺省关，缺省逐字节同，已登 code_equiv**：汉书 12 册 6 页含 p6/12/30/44 逐字节同）：新增 `border_detect.pitch_rescue_drop`（缺省 0＝关，不进参数 dump）。列距救援按原线数拟不出时，再少 1..N 条线重拟（外列带放宽到 1.6 倍列距、合格旧线容差 14px）。动因：夹注页两行小字的中缝被当界行探出，一整列劈成两个半列、线数虚多，按原线数怎么拟都进不了列宽带，切字兜底判「假竖线劈开的半列」整列 0 格（汉书 12 册 6/12/14/30/38/44/46、13 册 24/26/32 页，WYG／CV2 清单）；开 2 后这 10 页列线全拟对（9→7–8 列、列宽都在 0.9–1.1 倍内，右缘外列 1.45 倍照收）。**只许去掉出带列之间的假线**（`only_split_seams`：被去掉的旧线必须是内线，且两侧旧列宽都出了内列带——劈半列的中缝两侧都窄、假线挑在两宽列之间两侧都偏宽；两侧有一列合格就不收）：先前的版本会把汉书 12 p40 末尾 70px 书口条并进邻列、丢掉一整列正文，已修。**最外一格没有字墨（扣掉粗框条后）就不凑列**：三国志 13:58、18:30 实有 7 列、第 8 格是外框边距，现在拟出 7 列。开的话列数会变少、列号移位，人钉列级切分按列号认的书要先核。
- PATCH（CV2 12-22，文渊阁续攻第 2 项；缺省不用，缺省逐字节同，已登 code_equiv：后汉书 08 八页 row_segment 逐字节同，指纹不变）：字间界线判官支持两通道（灰度反相＋跨线连通块提示，`boundary_net.patch2`／`cross_hint`；权重第一层输入通道数决定走哪条，v1 不变），新权重 `models/boundary_net_wyg_v2`（后汉书／汉书／三国志生产切分当银标跨册训，金标页全排除；`scripts/train_boundary_net.py` 加多源 `--src`、墨上负样本、`--exclude`）。**结论：不建议开**——金标列逐线 AUC v1 0.845→v2 0.853，但后汉书 cut-bench 四册 483 金标列用 row_segment 重切：v2@p=0.05 翻 42 列、金标对得上的 +4／−6；p=0.25 更差（01／02 册翻 12 列 +1／−3，v1 自己翻 4 列）。所以 `boundary_net_p` 不提到 0.20–0.35，缺省仍 shiji_v1／0.05。未做「逐线 bnet_score 落产物」：改 row_segment 产物形状要先通知 CV3／CV4／A30／CV0，而 cut_gate 的列判官已自己按格线算界线分，没有收益就不动格式。
- 网格模式补验强印线（`seg/grid.verify_slots(wide_tol_frac)`，随 `grid_text_fit`，border_detect 起过期，2026-12-22，CV1）：版框对两端等分出的槽与真印线逐槽错开（累计 >槽容差）时，窄搜全验不上、整页退成插值（全上古文 001 p45 左半淡虚线界行 score 590–890，插值线离印线 17–100px；目录页 p22/p34 插值线落在字列中间）。现从已验线按局部列距往开口段逐槽找强印线（分数 ≥8×min_score、不与已有线挤在 0.6 列距内，找不到就停）。001 全册 176 页变 23 页（p45 103px、p22 205px、p34 160px、p8 71px 等），线上平均墨覆盖 23 页均不降（p45 0.18→0.66、p22 0.52→0.79），看图 p22/p34/p45/p75/p76/p88 线落到印线上；p74/p118/p137 不动。

- PATCH（CV1 12-22，汉书整列漏切；**缺省关，缺省逐字节同，已登 code_equiv**：汉书 12 册 6 页含 p6/12/30/44 逐字节同）：新增 `border_detect.pitch_rescue_drop`（缺省 0＝关，不进参数 dump）。列距救援按原线数拟不出时，再少 1..N 条线重拟（外列带放宽到 1.6 倍列距、合格旧线容差 14px）。动因：夹注页两行小字的中缝被当界行探出，一整列劈成两个半列、线数虚多，按原线数怎么拟都进不了列宽带，切字兜底判「假竖线劈开的半列」整列 0 格（汉书 12 册 6/12/14/30/38/44/46、13 册 24/26/32 页，WYG／CV2 清单）；开 2 后这 10 页列线全拟对（9→7–8 列、列宽都在 0.9–1.1 倍内，右缘外列 1.45 倍照收）。开的话列数会变少、列号移位，人钉列级切分按列号认的书要先核。

- PATCH（CV2 12-22，Sheldon 12-21「文渊阁切分框架」续攻第 1 项；缺省关，缺省逐字节同，已登 code_equiv：后汉书 08／09 共 10 页 cut_gate 产物逐字节同，指纹不变）：文渊阁列级怀疑分 `models/cellq_v2/col_wenyuange.json`（`quality_calib: wenyuange` 才用）。**特征 COL_FEATS_W 6 维**：按格线四边形框（不是紧框）过 cellq_v2 的 top1／t_max／s_max，加 `boundary_net_shiji_v1` 在相邻两格之间那条线上的最低分与低分线数，加线上墨占比；`gates/cell_quality.py` 的 `w_features`／`score_cols_w`（训练与 cut_gate 同一份），`cut_gate._w_wrong`。`col_score`＝1−切错概率（先验 4% 校过；1115 列分组 CV 外推：p≥0.10 报 171 对 93〔召回 72%、查准 54%；其中 cut-bench 页报 55 对 20、召回 20/28〕，p≥0.30 报 69 对 46〔查准 67%〕；金标里坏列占 12%，cut-bench 页只 3%，查准随之降），`col_quality_low` 仍按 `quality_col_flag` 0.15。要装 `boundary_net_shiji_v1` 权重；缺了报错。训练：`scripts/fit_col_wenyuange.py`（1115 列／129 坏：后汉书 cut-bench＋hhs-colcheck-1215＋colcheck-1216-17 文渊阁份；分组 5 折 CV AUC 0.89，cut-bench 页 0.90；cb 外训练→cb 页测 0.875）。**未做到文档 §5-1 的「90% 召回下查准 31%→≥75%」**：列级分类上限 AUC≈0.89，坏列在 cut-bench 页只占 3%，90% 召回时查准约 9%（见 ai-team domain/CV/A22/文渊阁切分质量模型-2026-12-22/）。文渊阁组层待 CV0 写 `cut_gate.quality_calib: wenyuange`（最低 cv＝带本条的版本）。

- PATCH（CV4 12-22，**收紧批**；**指纹变更：char_decide 及下游过期**——`seed_admit_*` 代码与参数变，缺省开的新开关不进参数 dump，不登 code_equiv；纯收紧，只会放→审）：① `seed_admit.iron_near_pair_gate` 缺省开：iron 通道放行字与同格近形候选（氏氐、木本、正止、末未四对）库匹配分差 <0.005 且整理本对位字≠放行字 → 退待审（doubt `iron_near_pair`、`evidence.iron_near_pair={partner,gap,ref}`、原因沿用 near_form_guard，**没有新原因码**）；文意站放行字这边则放回（4b `source=context` 的真文意 margin≥0.10，或字组解 ctx 强证据 pick=放行字；库判同 db_same 不算文意）。日曰、予子、己已巳 不进闸。起因：康熙03 库 seed 刻例笔画被框裁，4 格 iron 近形对错放（正／止、氐／氏、本／木）。回放（有字形库）：康熙03 6 页 2108 格 放→审 3（37:2:19a 正、39:5:9a 氐、51:2:6b 本，全是真错）、审→放 0、换字 0；殿本 49 册 6 页 1024 格、殿本 64 册 3 页 475 格、史記 16 册 8 页 1947 格、汉书 34 册 5 页 1014 格 全部不变（样本少，这几页是此前被拦格所在页，现行代码下已改走字组／文意，闸不再触发；不推比例）。② 评测停下：`eval/decide_bench/env_check` 查字形库索引缺／空（不认 `GUJI_ALLOW_MISSING_GLYPH_DB`）；`preflight` 把 `glyph_db` 现状写进 `<产物根>/<册>/_deps.json`；`pack_flip` 两臂库缺／空／刻例数不同退出 2（`--allow-lib-diff` 放行，只提醒）。起因：库缺时 iron／库匹配悄悄不触发，同日两次「通道没触发却报 0 翻转」。
- PATCH（CV4 12-22，**收紧批**，全书生效；**指纹变更：char_decide 及下游过期**——`seed_admit_*` 代码变，缺省值不进参数 dump，不登 code_equiv；只会放→审）：① `seed_admit.iron_ordinal_hold` 缺省开（写 false 才进 dump）：iron 通道放行的 干／千，同列前一格是 第／卷，或放行字是 干 且同列紧邻前／后一格是 一至九（千不管数字：三千、千二百是对的）→ 退待审（doubt `iron_near_pair`、`evidence.iron_near_pair.ordinal=True`、原因沿用 near_form_guard，没有新原因码）；不看整理本、不看文意（「第十」「卷十」固定搭配）。起因：脉经1 第十二～十五 4 格原图是「十」，rc 臂字形库新增 干 刻例后 iron 成对判别选了干（1:12:2:11、3:10、4:11、5:11）。离线重放（全唐文 15 册、汉书 10/13/17/30、后汉书 05/20/31、脉经 v1–v6、史記03 等已有包的 iron 放行格 117＋脉经 rc/base 55；三国志无本机包）：序数位拦 6 格——脉经 4 格（原图十）＋全唐文 040:203:4:13（二＋干）、099:96:7:17（五＋干），原图都是千／十、6/6 是真错放，误退 0；各包里全通道的 干 近 第卷／数字 格只有这 6 格；② `seed_admit.iron_pair_gap`（`_iron_near_pair_pass(any_gap=…)`）把近平手闸推广到任何字对（候选里另一字 cov≥0.99 且差<该值），**缺省 0＝关**：重放 18 格新增转审，看图 11 格（千干 8、文丈、天夭、大太）全是放对的、0 错，不开；脉经 v3 攴／支 7 格无原图未核。有错放证据再按对开。
- PATCH（CV4 12-22，全书生效；**指纹变更：char_decide 起过期**，缺省值不进参数 dump；只会放→审）：`seed_admit.group_flow_variant_weak_margin` 缺省 0.10（0 关）：`group_flow` 放行的格，放行字在字组里有登记异体伴字、整理本对位字≠放行字（含无对位）、且撑放行字的解法（ids 笔画解）margin 全 <0.10 → 退待审（doubt `iron_near_pair`、`evidence.iron_near_pair.weak_group=True`、原因沿用 near_form_guard，无新原因码）。起因：脉经1 1:5:6:12 原图刻「敘」，字组 xu（叙敘）ids 解分差仅 0.044，被 group_flow 放成「叙」（v0.12.12 是待审敘；rc 现头 41f945647 的 side_cut_keep_blobs 使格框多带回笔尖后字形分变）。重放：本机已有包 group_flow 异体放行 438 格，拦 4 格（全唐文 092:160:3:9、111:41:4:11、脉经 6:23:12:13、脉经1 1:5:6:12），别的撑字 margin 都 ≥0.10；rc 现头脉经1 p5/p12/p34 复跑：叙、十→干 都不再放。回归：tests/decide/test_group_flow_variant_weak.py。
  回归：tests/decide/test_iron_pair_any.py（11 条）。
- PATCH（CV3 12-22，CV0 来信：给形近字组登记表加版本；随 v0.12.16 与收紧版、新底库同出，不赶 v0.12.14；**指纹变更：钉了语料的册，group_decision、glyph_agree、glyph_near、glyph_analyzer 起过期一次（整步多带 `corpus-<清单哈希>`；没钉语料的册不变），出过 v0.1 的册不重跑**）：①`config/near_groups/*.json`（v2、shape_pairs、type_override、handling、wenyi、registry）进底库清单（`corpus_pin.ITEMS` 组 `near_groups`，`config/corpus-registry.json` 同步重生），改表就要出新底库号；②读登记表的步补进 `CORPUS_STEPS`（cell_state 核过不读，不列）；③旧底库（b42 及以前，清单里没有登记表）遇到登记表文件只提示、不拒跑；新底库登记了就严格比对；④`CorpusDrift` 报错里写明装着的 cv 对应哪个底库号（「先 guji corpus pin --global-ver NN」）。**升这版要同时钉新底库 bNN**；登记表内容冻结到 v0.12.16，之后改表攒着随新底库号一起出。没钉语料的书仍读活表（不受清单约束）；读钉住的旧快照暂不做。manager 读同一张表的地方待 GM2、GM3 对齐。
- PATCH（CV1 12-22，CV2 报全上古文 001 右缘第 1 列窗偏右；**指纹变更：border_detect 起过期**，seg.grid／seg.lines 在 code_deps；只有开着 `fat_edge` 的册（全上古文套书层）产物会变，其余册逐字节不变但仍判过期；不登 code_equiv 因 001 等会变）：`fat_edge` 两处收紧——①`refit_fat_edge` 候选分数 < 40 的宽带（字带／弱候选，001 p154 右缘宽 142 分 10 倾角 −0.035）不改倾角；②网格选槽的「挪到内缘」只试离页边 ≤ 0.17×页宽的候选（001 p76 右缘 b 离页边 882px＝正文字带，被挪内缘 59px）。001 抽样 38 页偏移均 0.0303→约 0.027，p76/p154 回到关 fat_edge 的值，p161 col13 等 fat_edge 收益页不变；p8 因同类坏候选从「误挪内缘反而更好」回到关的值（0.044→0.061，根因是版框对选了字带，待另修）。试过「并列取内缘」（p120 0.078→0.039）但追加 17 页均值变坏（0.0303→0.0397，p137 0.029→0.142），不采用。

- PATCH（CV2 12-22，GM2 换包丢「一」；**指纹变更：column_end 起过期（`impl.keben.column` 代码哈希；缺省开的新开关不进参数 dump）**，不登 code_equiv）：`column_end.inset_char_veto` 缺省开——上下端 d 档（内缩线）否决：离端点 >0.10 带宽、厚 ≥0.06 带宽、跨度 <0.75 带宽、峰 <0.8 的一段墨认作字的单画，不当版框整段削掉。根因：文渊阁组层 `top_layers: 1` 后窗口顶落在内框线上，列首「一」「二」「三」离窗口顶 40–80 行，旧 d 档（`inset_look`=70 行内、厚 ≤30 行、峰 ≥0.15）当内缩版框削掉，后汉书 01:168:7「各一等」换包后成「各等等」、182:6「十一月」成「十月月」（列首一笔没了，下一格补成重复字）；同类还有首笔被削的死、元、鹿、辰、立。后汉书 01/02/05/32 四册全册 column_end 开／关对比：只翻 19 列上端（01:2、02:11、05:4、32:2），逐列看图全是字，重切后 7 列补回丢格、12 列补回首笔，格数其余不变；真框（峰 ≥0.82、跨度 ≥0.88，60+ 端口）与下端全不动；汉书 02 全册 1552 列 0 变。书层写 `column_end: {inset_char_veto: false}` 回旧行为。**不能按页混用（12-22 读 guji-manager `ops/pack_purity.py`、`datastore/packs.py` 核）**：存包纯净性按严格口径（`code_ok=False`）数「代码或版本变了」的页，本项是缺省开的代码改动、没有页级开关能把别页钉回旧行为，按页重放后没重放的页在 column_end 起各步全判代码过期，包记 `purity.code_mixed`，`pack promote --main` 拦（只能 `--why` 硬标，不要）。所以后汉书 01/02/05/32 与三国志 01 要用含本提交的版本（v0.12.15）**整册从 column_end 起重放**再存包标 main；按页重放只可当预览（不落库）。

- MINOR（12-21 文渊阁切分系统性优化，**全部修复缺省开、全局生效**；六书 `cut-bench` 285 列基准验证：总 L1 `85.61%→91.58%`、L2 `76.84%→84.56%`〔**+22 变好 / 0 变坏**〕、split `376→154`〔**-59.0%**〕、lost `18→11`；殿本／全唐文／朱楓林集零回归，脉经 L2 `75.00%→87.50%`〔+6/-0〕，汉书 L2 `63.29%→79.75%`〔+13/-0〕，史記 L2 `69.81%→75.47%`〔+3/-0〕）：
  - **指纹变更（CV0 12-22 06:0xZ 补记，CV2 核）：fc01bc8→6d788f3 有 7 步指纹变——column_warp、column_band、column_geometry、row_segment、cell_shrink、column_gate、cut_gate，未登 code_equiv；用这一版的册从 column_warp 起过期。** 本笔来源未确认、标 MINOR，等用户定是否进版；在那之前发版线不带它，dev 头上 05:14Z 之后的切分对照都混有这 7 项。
  1. **页级周期短列防护 + `column_geometry.period_frame_check` 缺省开（0.12）**：`estimate_shared_period` 过滤不足自相关窗口（`< lag_lo + 20`）的短列，优先取跨度 `≥ max(2*lag_lo, lag_hi+20)` 的长列；`column_geometry` 在计算 `n_raised_hint` 之前先以非抬头正文列版框字距中位数对账（≥3 列一致且向下偏离 >12% 时纠正），消除稀疏卷首页整页假 `n_raised_hint=2`。
  2. **`row_segment.no_table_raise_guard` 缺省开 + 切线总墨量平局判据**：无表列在非台阶抬头（`border_top<=1`）且矮碎格与劈字打平时，若不抬头版内部切线总墨量至少低 0.08 列宽则取不抬头版，消除微偏周期导致的正常列假 `n_raised_hint=1`（同时 100% 保护殿本真抬头列）。
  3. **正文末格纯白底边裁剪**：`segment_column` 分类后仅对 `bar_y is None` 且高 `>1.30×period` 的正文整字（`char`）末格，回收 `column_end` 抹除下双线版框留下的纯白边至 `max(y0+period, y_end+max(6, 0.08×period))`（不动夹注与末字笔画；vol02 196 条内部切线金标 0 变）。
  4. **`boundary_net` 目标线置信度护栏（`P_NEW_MIN=0.50`、`SWAP_P_ADD=0.50`）并缺省开**：目标候选线判官分须 ≥0.50 才允许挪线，彻底消除跨字体粗墨刻本误挪（朱楓林集／脉经 0 回归），`boundary_net="boundary_net_shiji_v1"`／`boundary_net_mixed=True`／`boundary_net_swap=1` 缺省开（缺 torch 或权重时自动降级为关）。
  5. **双行夹注 2D 竖缝与连通块切割代价**：`seg.seam` 新增 `find_vertical_seam`，`fit_row_cuts` 新增可选 `cut_cost`/`cut_w`；`jiazhu_rows` 沿 2D 竖向折缝隔离左右两行墨投影并叠加归一化 `cut_cost_profile`。
  6. **已验证零回归开关统一缺省开**：`column_warp.head_extend=360.0`、`column_band.side_cut_keep_blobs=True`、`row_segment.{period_frame_check=0.12, tall_cell_veto=1.55, short_cell_veto=0.55, short_cell_retry=True, end_ink_absorb=True, thin_strip_fix=True, forced_jz_net_veto=True, jiazhu_wide_guard=True, jiazhu_seam_snap=0.10}`、`cell_shrink.{patch_line_erase={}, jiazhu_tail_whole=True, jiazhu_empty_half=True}`、`cut_gate.seam_band_erase=True`（并保留页首尾 3%/12px 边缘避免遮蔽 `cell_end_frame`）。
  7. **`cut_gate` / `cell_quality` 特征扩展**：新增 `COL_FEATS_V2` / `col_feats_v2`（补齐夹注半格高统计、相邻正文格高非对称度 `adj_h_asym_max`、首尾格高与夹注占比），`load_calib`／`col_wrong_p` 同时兼容 v1/v2 系数表；332 列文渊阁人工金标纯几何 5 折 AUC `0.5779→0.5909`。测试：`tests/cut/test_wenyuange_seg_opt.py`。

- row_segment `dp_fail_ink_cut`（缺省开）：弹性 DP 无解的短列（墨段≤8、墨占列高≤60%）按墨迹分格，不再整列 0 格；列旗 `dp_fail_ink_cut`，需人核。后汉书 09:36:4、09:37:7、11:165:6、26:103:6、29:5:6 救回。指纹变更：row_segment 起过期。
- PATCH（CV1 12-22，用户 12-21 令；CV0 定并入 v0.12.17；**指纹变更：border_detect 起过期**，出过 v0.1 的册不重跑）：`border_detect.col_ink_recenter` 改**缺省开 0.07**（含 rev 6 判据：旧线斜率大体一致只有个别离群时不整页重定；非 body 页不触发；`INK_CENTER_REV`＝6；关写 0；缺省值不进参数 dump，开着时 dump 带 `col_ink_recenter_rev`）。只在网格模式（column_grid）执行：全上古文淡界行页触发（023 目标 21 页偏移 0.114→0.068，001 p137 变好，003 p25 修后不动）；脉經、殿本、康熙字典、朱楓林集 0 页触发，三国志（grid: free）、史記、全唐文非网格不执行。书层没有写过 col_ink_recenter 的书（已查 SGW 001/002/003/023/024 等）。

- PATCH（12-22，CV2，**归 v0.12.15**，CV0 12-22 定；题名列两处，对所有书生效；**指纹变更：row_segment 起过期**（文渊阁 wenben 册：row_segment 依赖含 `impl/wenben/roster_segment.py`，随 12afaff6 同列）；②另使开着 cover_tpl_dp 的册过期）：①`roster_title_dp` 的题名列（整理本一整段 6–9 字）里有噪点格（印泥／污点切出的格，去斑后一点墨也没有）占着名额、真字被挤并时，按去斑后的墨带重建块再凑成字数（`_noise_cell_refit`；每块有墨、格高离群不比原来多才用，没有噪点格的列不碰）。汉书 07:2:3「漢蘭臺令史班固撰」列首三块斑点各成一格、史班固撰并格 → 8 字 8 格；后汉书 8 册标题页 492 列逐格同、救回 20:63:3、26:141:3 变好、0 变坏。②`cover_tpl_dp` 加 `cover_tpl_max_bar`（缺省 8，0＝不查）：列里有高于 8 字身、宽不到 0.5 字身的竖条连通块（版框黑条，`tpl_dp.thin_bar`）就不用 DP（三国志 08:9:1，6 个窗压在黑条上，条高 16 字身，好列最高 3.12（汉书 40:2:1 窄印泥条）；`tpl_dp.REV` 3→4，开着 cover_tpl_dp 的册判过期）。三国志 67 个卷首页 536 列只有 08:9:1 变，汉书 53 册卷首页 34 列 cover_tpl 抽看无误切。试过「窗外有成片墨就退回旧切法」守卫：后汉书 08:3:1、03:127:1 这类好列窗外有 0.13–0.19 字身² 的印泥大块，会把对的 DP 退成错的旧切法，已撤。

- PATCH（CV1 12-22，补 bottom_bar_reslope 竖线验证；**指纹变更：border_detect 起过期**，bottom_bar_reslope 缺省开的册本来就过期，不额外过期；关着它的册产物逐字节不变）：`bottom_bar_reslope` 原先把挪过的下框交给追墨／折线拟合，竖线被带偏（全上古文 001 有 38 页竖线与关开关时差 >3px，最大 39px，p80 第 5 条贴到「民之所欲」字边）。现在追墨拟合仍用没经 reslope 的下框，reslope 只挪下框本身（`impl/keben/border.py` 的 `bottom_bend`）。001 这 38 页竖线与关开关逐位相同、下框与原 reslope 结果相同。

- PATCH（CV2 12-22，对所有书生效；**指纹变更：column_geometry 起过期**，只加页旗不改切分）：整页被 column_geometry 拒、而列窗墨占比中位 ≥0.03（不是空页）时，页旗 `page_rejected_with_ink` 点明「整页 0 格但原图有墨」及拒因，并按列内通栏横线道数（median ≥3）区分「疑表页（登记 page_kinds.table）」与「界行探偏」（汉书未登记表页 15 页：13 页认出疑表页，14:141 界行探偏）（汉书 14:141、三国志 13:58／18:30：界行探偏、列宽异常列占多数，页级先验定不出，此前整页 0 格无告警）。回退算法（均匀列距拟合）属 border_detect，另议。
- PATCH（CV1 12-22，SGW 看图 003 p25 判 recenter 变差；**指纹变更：border_detect 起过期**，只对开着 `col_ink_recenter` 的册＋触发页，`INK_CENTER_REV` 5→6）：`seg.ink_center` 加判据——内界行里斜率与页中位斜率相差 ≤0.01 的占比 >0.8（旧线大体一致、只有个别离群；003 p25 14 条里 3 条离群）且列宽没出带时不整页重定。全上古文 023 的 21 个目标页逐位同 rev 5（竖线 0 变），001 p137 仍重定，003 p25 不再动。001、003 全册按缺省只各有 1 页满足 recenter 触发，SGW 报的 001 70 页／003 39 页竖线差不是 recenter（CV1 本机复现不了，来源待查）。

- PATCH（CV2 12-22，对所有书生效；**指纹变更：row_segment 起过期**，缺省开 `blank_column_bars`，写 false 关）：空栏列判空先去掉细长竖条连通墨（界行残段、虚线框边，宽 ≤0.13 字宽且高 ≥0.6 字宽，或高 ≥1.2 字宽且笔画填充 <0.3），去竖条后判空的列即使弹性 DP 有解也出空格网（列旗 `blank_column`，去掉 `layout_frame_junk` 旗）；此前这类列中间的竖线被表认成字、cell_shrink 切成字块出待审卡（汉书 27:119:6，汉书01线）。
- PATCH（CV1 12-22，CV0 要求；**指纹变更：border_detect 起过期**，同 bottom_bar_reslope 缺省开那条）：`bottom_bar_reslope` 不动册配置 `page_kinds.cover` 点名的书衣／封面／空叶页（全上古文 002 p1、p168 曾被挪 164px；005 p1 5696→5859 回到关着的值）。

- PATCH（CV4 12-22，三国志 己已巳错放 29 格，对所有书生效；**指纹变更：char_decide 起过期（`utils/ji_yi_si_clf` 代码哈希、`config/groups/jys/rules.yaml`），jys 组 L1 规则改动；只会放→审或改成对的字，翻转清单见 ai-team `domain/CV/CV4/三国志己已巳错放成因-2026-12-22/`**；应随 v0.12.13，不进 v0.12.12）：①「前天干→巳」加干支合法性——天干＋巳只有 乙丁辛癸 成干支；「戊己校尉／戊己土」戊＋◎ 判己；甲丙庚壬＋◎ 只排除巳、不判己；②删规则 `jys-已+不有稱先屬在言引別别編全入改`（三国志放 57 错 6）；③「已經类」去掉 故／非（放 162 错 3，全是 已+故／非）。④「至人無己」例外（全唐文 QTW 查出 1–120 册该规则放 222 格错 19，另「無＋已」业已类 1 错）。回归样例加入全唐文 18 格（`tests/decide/test_jys_1222_qtw.py`）。⑤书名《庚巳編》例外（殿本总目 ZM 查出 2 格，庚＋巳在书名里是对的）。同日补：重生成 config/corpus-registry.json（改 jys rules.yaml 必须重跑 `guji corpus registry`）。三国志 1112 格已放行己已巳回放：放→审 67（约 17 是错放，约 50 是对的已+有／在被连带退回，靠 L2／near-wenyi 接）、换字 10（戊己 巳→己 9 格＋11:147:5:16 巳→已，全对）；汉书 10／30 册 2＋4、后汉书 05／20 册 2＋1、史記 03 册 2、全唐文 031 册 4 放→审。
- PATCH（CV4 12-22，对所有书生效；列旗不出时逐字节不变，已登 code_equiv（相对 _agree 修法之后的状态），指纹随上一条 align_ref 起过期）：左行单行小注参照压平——`align_ref` 读到列旗 `jiazhu_left_solo:<首格>-<末格>`（row_segment 出，CV2）的列，把整理本里与该段对应的夹注（字数与旗段格数相差 ≤max(2,20%)）按读序压平成「a 空、b 为字」的单元（`align_ref_coord.left_solo_line`），格这边只有 b、一格一字，几何对位和 `coord_dp` 就能逐字配上；不压平时光盘版没有 `|` 的小注被劈成前半右行、后半左行，b 格会拿到左半的字。没有旗不动。证据：后汉书（文渊阁）06 全册 198 页、殿本 04 夹注最密 12 页 align_ref 逐字节相同。
- PATCH（CV4 12-22，对所有书生效；**指纹变更：align_ref 起过期（本版 align_ref 本来就因其它改动过期，不多一次重算）。后汉书 7 册、殿本 4 册、汉书 3 册共 14 册 align_ref 实测与 5184d53 逐字节同，但新分支在真书上确会触发（每册 2–32 次），其余册与字貫未验，故不登 code_equiv**）：`align_ref_coord._agree`／`_dp_score` 整理本 a 空（guji-markdown 左行单行小注新写法 `<|字…>`，右行空）时不再给 a 侧「空＝空」白送一分。起因：没有 a 的格单元 carrier a="" 与 ref.a="" 相等记吻合，整列只有 b 的 N 个单元白得 N 分，凑够 `COORD_DP_MIN_AGREE`／`MIN_FRAC` 会让错位的坐标对位被认。`parse_lines` 对 `<|…>` 本来解析正确，未改。证据：后汉书（文渊阁）06 全册 198 页、殿本 04 夹注最密 12 页 align_ref 对 5184d53 逐字节相同（对位变化 0 格）；新写法整理本出现后语料变，该册 align_ref 本来就会过期。
- PATCH（12-22，CV2，**只改轮检侧 eval/seg_screen_run.py，不碰产物、不动任何步指纹**）：cover_tpl 题列的「漏切head」也放宽（与 c5e2b636 对 tail 的放宽同口径）：墨量占字格墨中位 <0.6 的列首斑点（印泥／污点）不报，真丢首字墨量≈一整字仍报。汉书 42:2:2（p2「前漢書卷八十」6 字一格一字切对，列首 [110,36,177,131] 是 1179px 的斑点，ratio 0.35）被 v0.12.11 轮检误挡。

- PATCH（CV4 12-22，对所有书生效；现行各册产物逐字节不变，已登 code_equiv，指纹不变）：`align_ref_coord._agree`／`_dp_score` 整理本 a 空（guji-markdown 左行单行小注新写法 `<|字…>`，右行空）时不再给 a 侧「空＝空」白送一分。起因：没有 a 的格单元 carrier a="" 与 ref.a="" 相等记吻合，整列只有 b 的 N 个单元白得 N 分，凑够 `COORD_DP_MIN_AGREE`／`MIN_FRAC` 会让错位的坐标对位被认。`parse_lines` 对 `<|…>` 本来解析正确，未改。证据：后汉书（文渊阁）06 全册 198 页、殿本 04 夹注最密 12 页 align_ref 对 5184d53 逐字节相同（对位变化 0 格）；新写法整理本出现后语料变，该册 align_ref 本来就会过期。
- PATCH（用户 12-21 令：缺依赖／算不出就报错停下，对所有书生效；CV4，全唐文 040:93 人裁臯落在 1:20 便、2:10 婢；**指纹：`feedback/bindings.py` 在 seed_admit 的 code_deps 里，代码哈希会变；行为只在原本静默出错的路径上变，正常路径逐字节同，发版前要登 code_equiv（需 seed_admit 真书逐字节核对，未做）或随下一次本来就带指纹变更的版本发**）：`bindings.rebind_library_shapes` 绑定表算不出来时原来 `except Exception: return shapes`，字形库人裁（按入库时旧格号）原样落格，整页列网顺移过的页就落到别的字上；与 `lookup.human_chars` 对齐，缺省抛 `RuntimeError`，`GUJI_LOOKUP_LENIENT=1` 才退回旧格号并告警。测试 `tests/feedback/test_rebind_library_fail_closed.py`。
- PATCH（12-22，CV2，**指纹变更：无**——`feedback/lookup.py` 不在任何步骤指纹内，code_equiv 检出「代码没变」）：`resolved_forced_main` 的 key 解析削掉全部末尾 a/b（嵌套小注两字母子列 `18aa`／`18ab` 归到整格 18）。此前只削一个字母，剩 `18a` 过不了 isdigit，被静默丢弃（CV4 嵌套小注审计 12-22）。`jiazhu_as_main` 通道仍不收带子格的 key（原行为）。
- PATCH（12-22，CV2，左行单行小注方案 A；**需 guji-manager ≥0.8.70**；**指纹变更：无**——缺省关逐字节同，已登 code_equiv）：`row_segment.jiazhu_left_solo`（bool，缺省 false，不进参数 dump）：夹注段里连续 ≥4 格只有左行（b 半）有字（b 半最大连通墨 ≥250px、a 半无字或墨占格比 <0.08）时，摘掉这些格的假 a 格（只有污点的宽 a 格）、只发 b 格，并在该列 `cells.columns[i].flags` 写 `jiazhu_left_solo:<首格>-<末格>`（格号闭区间，一段一条，字符串精确不带尾巴）；有人钉的列不动。产物形状不变。开着且 `jiazhu_pair_wide_aspect`>0（组 wenyuange@25 是 1.5）时，表说半格、墨又全在左 60% 以内的格不再被当整宽字摘成 char（否则左行小字被打成整宽 char、段断开、旗出不来；GM2 12-22 复现）。首个样本后汉书06 p53 列5＝`jiazhu_left_solo:9-18`（假 12a 已去，cell_shrink 字框正常）。单测 `tests/cut/test_row_segment_left_solo.py`。**开旗换包的册交接顺序**（GM4 12-22）：换包落账（uid advance 真退役，lineage why=`jiazhu_left_solo`）→ 对每个退役 u 用 `guji pending withdraw` 撤掉其 open 待审条目（否则网站留孤儿卡，remap 不动退役 u）→ 再发站；清单取 GM2 的 uid advance 报告，脚本由 GM4 写在 manager。GM2 12-22 补验后汉书06 p53 通过（只退 u12614、round_check n_lost=0）。缺省关的理由：先等 GM2 核首个真包、CV4 在册10／三史 45 列 A/B，再按「通用修复缺省开」转开。
- PATCH（12-22，CV2，GUJI-793 夹注「字框外丢墨」类；**指纹变更：无**——缺省 0＝关逐字节同，已登 code_equiv）：`row_segment.jiazhu_tail_widen`（×列距，缺省 0＝关，建议 0.3，不进参数 dump）：夹注段尾单字（`adopt_run_tails` 收成只发 a 半的格）的 a 格按邻格量到的缝切，字越过缝往左伸的那截留在框外（「恭」「餘」「南」「地」）。开了以后 a 格左缘放宽到连着的墨边（通宽横线不算墨、越过缝的墨不到 40px 的点子不放宽），缝跟着挪（同 one_half）。汉书20 整册 32332 格动 18 格、目视全对；后汉书06 整册 0 动。实现 `jiazhu_split.tail_left_edge`。

- PATCH（12-22，CV2，GUJI-793 三史夹注未决 JZN 清单；**指纹变更：无**——只在 `jiazhu_seam_prior` 开时变，缺省 0＝关逐字节同，已登 code_equiv）：`row_segment.jiazhu_seam_prior`（×列距，缺省 0＝关，建议 0.1，不进参数 dump）：同列夹注的缝应落在差不多的位置；某格的缝离本列中位缝太远、原缝本身压墨（墨行占比 ≥8%）、中位缝旁有更干净的缝（≤12% 且不到原缝 0.6 倍、两侧墨量不失衡）时，把缝挪过去。管的是缝落进左右结构字的部首缝、字被劈成一宽一窄两格（「隆於」「秋長」「承讓」，a/b 宽比 ≈0.4）；原缝干净的窄字｜宽字不动（JZN 清单约 9 成是这种，缝本来对）。后汉书06 整册 47273 格只动 5 对、全部目视变对。实现 `jiazhu_split.seam_prior_snap`（与 KX 的 `jiazhu_seam_snap` 不同：那个管补进段的格，这个管已有缝的格）。

- PATCH（12-22，CV4，CV0 定与 witness3 易混对收紧同版发；**指纹变更：char_decide 起过期（`seed_admit_lanes`／`seed_admit_post`／参数源码；与 witness3 收紧同批，同一次重算）**，受影响面＝`rare_ref` 放行里「整理本字是文意组字、库首位不是它」的格，重算后这些格转待审走 3a）：`seed_admit.rare_ref_wenyi_hold`（缺省开，全书通用；写 false 才进 dump）。规则 A `rare_ref` 主支与坐标支：整理本字是文意组字（日曰、千干、未末、戍戌、汨汩、冑胄；己已巳由 `_JYS` 另管）而库首位不是它时不放，留待审。依据：6 部书本地存档 rare_ref 放行 13,731 格里这类格 268 格（后汉书 194、三国志 50、汉书 14、史記 5、全唐文 4、脉经 1），三路文意盲判现放行字与文意不同 10 格（3.7%）、人名两读 6 格；不同的 10 格全是库首位为第三字（目→日 应曰、戊→戍 应戌、泗→汨 应汩）；整理本与 5-b 都按刻形，对文意组不是独立证据。**翻转清单**（本地存档回放，只应有放→审）：268 格，字对 目日 97、回曰 49、目曰 25、田曰 19、干千 14、戊戍 10 …；清单 ai-team domain/CV/CV4/收紧版提交清单-1222.md 同目录 rare_ref文意组翻转-268格.tsv。`rare_ref_sparse` 少刻例支本来就不放字组字。只降级（放→审），不新增放行。测试 `test_rare_ref_wenyi_hold_pure`、`test_rare_ref_wenyi_hold_param_default_on_and_not_in_dump`。
- PATCH（12-22，CV4，CV3 报三国志人点 witness3 在易混对上 8 格错 2；**指纹变更：char_decide 起过期（`seed_admit_lanes`／`seed_admit_pick` 代码哈希、缺省开的新参数）**，受影响面＝witness3 放行里命中易混对的格，各书 char_decide 重算后这些格转待审）：`seed_admit.witness3_near_pair_hold`（缺省开，全书通用；写 false 才进 dump）＋`witness3_near_pair_cov`（0.97）。`lane_witness3` 要把库首位改成整理本字时，若两字是形近易混对（语义不同、无直接异体边、同在 `confusable.partners()`／铁证追加表或同属某 `type=near` 字组）且库首位 cov ≥ 0.97 → 不放，记 doubt `witness3_near_pair`、`evidence.lane_skip.why=near_pair`。起因：16:177:4:3b 图上夫、放了失；08:36:6:4 图上戸、放了尸，库首位 cov 0.9966／0.9973 都对；整理本＋坐标＋证人（常同源）三路同字不是独立证据，cov／文意 margin 分不开对错。回放 52 册 16,380 格 witness3：2,785 格（17%，含日曰 930）命中。测试 `tests/decide/test_seed_admit_lanes.py::test_witness3_near_pair_hold_*`；文档 `doc/开关登记表.md`。 **12-22 补判后按字对收紧**：五个可判格≥19、文意判零错且抽看图全一致的字对（艮良 玉王 司同 十千 大太）不退回（`_WITNESS3_NEAR_PAIR_EXEMPT`，常量，不进指纹参数）；全量补判 2,738 格，文意与图都判错约 2%（日曰 1.4%、晝畫 20%、戌戍 19%），其余字对照退。

- PATCH（CV1 12-22，MJ 脈經金标二分；**指纹变更：border_detect 起过期**）：`border_detect.snap_revert_straight` 改回缺省关（归康熙字典书层写 true）：脈經 4:30 左数第 6 条真折线被退回直线、偏差 6.76→10.30px，单关它 line_ok 回 0.7821。

- PATCH（CV1 12-22，**CV0 12-22 改回缺省关**）：`border_detect.col_ink_recenter`（网格模式界行按字墨重定）缺省关（0），开写 0.07（开着 dump 带 `col_ink_recenter_rev`＝5）。曾改缺省开，SGW 12-22 看图全上古文 003 p25 变差（第 12 条界行 3308→3357 穿字心），CV1 确认是本开关改坏、要改判据；修好、001／003 分层抽样无变坏页后再转缺省开。要用的页／书在书层写 `params: {border_detect: {col_ink_recenter: 0.07}}`。

- PATCH（CV1 12-21，layout 金标拆因，MJ 本机 layout_bench；**指纹变更：border_detect 起过期**）：`border_detect.edge_half_first` 改回缺省关（归三国志套书层写 true）。14 开关全关＝v0.11.33 逐指标相同，默认全开脈經 0.7692／extra 3／n_cols_acc 0.429；单关 edge_half_first 后 extra 回 0、n_cols_acc 回 0.857（脈經 3:16、6:50、4:30 被多补页图右缘外一条线，列数 12→13）。下框 bottom_p95 0.0140→0.0218 与剩下 1 条线待查（疑两个 bottom_* 叠加）。

- PATCH（CV1 12-21，layout 金标拆因；**指纹变更：border_detect 起过期**，同 edge_half_col 缺省开那条）：`edge_half_col` 判据收紧——末列＋末线到页图边的和上限 1.05→0.9 倍列距（`EH_SUM_HI`）。汉书金标 hs02:71、hs26:21 的真末线被挪到页图边、偏 91px（和 0.98／0.91 倍），收紧后不动；原动因页 12:20/22/28/36 和为 0.77–0.88 仍在带内。收紧后汉书 20 页金标与十四个开关全关逐指标相同（recall@.05 0.988，>5px 4 页）。脈經等其它书见 MJ 任务库 #30147–#30161。

- char_decide 产物加证据键 `evidence.tie_gap`（2026-12-22，CV4，CV3 read_admit 要；目标 v0.12.16；**只加证据、判定零变化**）：`match_ref_tie_gap` 路径（tie_to_ref 把整理本字提到库首位）的格记原库首位，其余格没有这个键。**指纹变更：char_decide 起过期**（同版其他 char_decide 过期改动搭车，别单独让各册重跑）。
- 异体对不换整理本形，所有通道通用（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 真包复核 rc 0356986：三国志 16:173:1:5b 美羙、16:166:6:7b 策䇿、后汉书 懷懐 壞壊 等仍放整理本形，通道 witness3／ref_lib／match_replace；CV3 分段抽样 witness3 每段分差放错都约一半；**指纹变更：char_decide 起过期**）：`seed_admit` 新参数 `variant_tie_gap`（缺省 0.003；0＝关；≥1＝不限分差、含整理本字掉出候选；小数＝只拦整理本字在候选里且落后首位 ≤ 该值的）与 witness3 通道专用 `variant_tie_gap_witness3`（缺省 1.0＝不限），缺省值不进参数 dump。整步后新遍 `_variant_tie_pass`（不分通道）：已放行（非人裁、非 group_flow）的字等于整理本形／坐标形，库 verdict 非 same，库首位与它是同一异体组（`is_variant_pair`：near_registry type=variant 或注册表 kind=variant，不含 near 组与文意组）→ 退待审（doubt `variant_tie`，evidence.variant_tie 记通道与分差）；书级已定的不动（`ref_carved_pairs`、`follow_ref` 里的对，书层 `codepoints` 同码）。**登记表外的异体对没拦**（v2 异体组没登记的对不在内，补登记后代码不用改）。tie_to_ref 已标 guard=variant_tie 的格若被后补放的车道（印章 seal 等）绕过收尾拦截放行，同遍补拦（三国志16 16:123:6:13 為→爲「放行且换字」）。另一向 `variant_tie_top_gap`（缺省 0＝关）：放行字就是库首位、第二名是它的异体且近平分也退待审（汉书 17:133:2:8 禄祿）。match_replace 等其余通道的门槛待 CV3 看图抽样后定（只改参数数）。测试 tests/decide/test_tie_variant_pair.py。
- 异体对不当同组（2026-12-22，CV4，CV3 全唐文 063 小测：`match_ref_tie_gap`／`lib_gate_near` 把库首位的刻形换成整理本字，眞→真、𠕋→冊 等丢刻形；三国志 741／汉书 1,408／后汉书 71 格签名命中，抽样 20 格里取整理本字 9 错 11 对）：`seed_admit_pick.tie_to_ref` 与 `align_ref._same_group_near` 判同组只认形近（near）类，异体（variant）对不算；`tie_to_ref` 遇「库首位与整理本字互为异体、cov 差≤gap」不再让位，改标 `guard=variant_tie`（非 KNOWN_GUARDS，下游当硬护栏），收尾 `seed_admit_cell` 在所有通道之后把它退待审（`doubts` 记 `variant_tie`，人裁不动；待审原因落 near_form_guard 兜底）——两边都不自动放，不取库首位、不取整理本字。两开关本身仍只在组层／书层开了才生效，关时逐字节不变；已开的册放→审，无审→放。**指纹变更：align_ref 起过期**（出过 v0.1 的册重算时一并改正）。测试 `tests/decide/test_tie_variant_pair.py`（眞真、𠕋冊、歲嵗、淸清 等异体对＋整页回放对照）。

- PATCH（CV1 12-21，修 1d3a05b3 引入的 test_roster_segment 两条红与全上古文窄边误杀）：①整宽路（`col_kind_relax`，缺省开）不再问宽度 0.95–1.10 倍中位的列（正文列的正常宽度；合成页／密墨本贴边正文列峰也 0.9–1.0）；②窄边**宽松路**拆成新参数 `column_geometry.col_kind_relax_narrow`，**缺省关**（原随 `col_kind_relax` 一起开）：全上古文 007:43/145 真正文窄边列峰差 0.22，与新唐书淡鱼尾真版心 0.24 分不开，开了整列 cells=0。要认淡鱼尾窄版心的书（新唐书 12）套书层写 true。007 的 14 页复验：43/145 回正文，35/39（真版心）、37/85 仍认版心；三国志03 135/151/167/197 整宽版心仍认。**指纹变更：column_geometry 起过期（col_kind_guess 开着的册，只会少认列）。**
- PATCH（用户 12-21 令：缺省关的开关基本都改缺省开，CV2 扫描 66 个；**指纹变更：cut_gate、cell_shrink、row_segment 起过期**，不登 code_equiv，各书随下一次整册重跑）：27 个改**缺省开**，关写 `…: false`，开着不进参数 dump：`cut_gate` 4（`jiazhu_lone`、`jiazhu_lone_roster`、`seam_band_erase`、`quality_hold_alt`）；`cell_shrink` 10（`jiazhu_end_halves`、`jiazhu_strip_rules`、`jiazhu_keep_residue`、`jiazhu_tail_whole`、`jiazhu_empty_half`、`frame_line_grow`、`inner_frame_fit2`、`inner_frame_snap`、`partition_head_keep`、`scratch_empty`）；`row_segment` 13（`roster_title_dp`＋`_guard`、`header_ref_flag`、`no_table_raise_guard`、`jiazhu_dense_rows`、`thin_strip_fix`、`end_ink_absorb`、`short_cell_retry`、`boundary_net_mixed`、`straight_seam_ink`、`jiazhu_wide_guard`、`slots_frame_period`、`forced_jz_net_veto`）。套书 `segment_column` 没有对应参数（`jiazhu_dense_rows`／`straight_seam_ink`／`forced_jz_net_veto`）或没有 `jiazhu_net` 时，书层没显式写就当关（同 `cut_repair`），不报错；`quality_hold_alt` 没显式写、没装 torch 时仍降级为未评。`free`／`plain`／`modern` 三套 impl 缺省把 cell_shrink 的夹注／划痕／字头／框线生长类开关钉 false（无金标，不顺带动基线）。**测出反例、不缺省开并在字段注释写了适用范围**：`dash_blank`（殿本 01:179:6）、`nested_note_split`（全唐文 053:104:7）、`inner_frame_clip_pad`（殿本，写本有益，留文渊阁组层）、`inner_frame_only`（全唐文 053:146:7 首格框带进墨点）、`inner_frame_keep_cross`／`inner_frame_local`／`end_frame_refit`（全唐文 cut-2e-frame 变坏）、`bracket_vline_cut`（只康熙字典）；其余 30 余个是只适用一类书／要书仓钩子／放行类（备选通道、lattice）／free 版式等，原因逐项见 ai-team `domain/CV/A21/开关缺省开扫描-1221/CV2.tsv`。端到端：殿本 cut-2d／tb／lr／gate／2e-frame 变坏 0；汉书 02/26 cut-2e-frame 好转 0 变坏 0；全上古文010 残页 19/79/117/137/178 新旧 row_segment／cell_shrink 逐格零差异；全唐文 053 cut-2e-frame 剩 3 格差异：146:7 首格＝inner_frame_only（已退回），75:2 首格 2.8px、99:4 尾格 8px 与本批开关无关（关掉全部开关仍在，是重算差）。
- PATCH（汉书01线 12-21，只改筛查口径、不进指纹、产物逐字节不变）：`eval/seg_screen_run` 的 block_tall（字块过高）不再查带 `cover_tpl` 旗的列（卷首页题列，P0-D cover_tpl_dp）。该列格线按字形模板 DP 落在字缝，大字笔画相连（汉书06 p2 第 4 列「唐／正」）时 cell_shrink 字块比格高 1.38 倍是字形本来如此；旧口径让 seg_gate 把它当「回退 1 列」拦住整册落册（汉书06 P1 试点 #30080）。叠框图核：格线都在字缝。
- PATCH（CV4 12-21，字貫册3 单横错放，GUJI-792；**缺省开、不分书；指纹变更：char_decide 起过期**，出过 v0.1 的册不重跑）：`seed_admit.flat_bar_veto`（缺省 true，缺省不进 dump，关写 false）扁条闸——放行字是 一二三丁、非人裁、字框像框线残段（框高 <0.10×本侧中位数 thin／本侧列端且 <0.15× lane_end／框宽 <0.6× narrow／宽高比 >9 long_bar，全是相对比值，本侧不足 4 格不判）→ 退回待审，doubt `seg_defect`＋`flat_bar`（待审原因 S04，细分 frame_residue）。回放：字貫 419 格 AI 判读拦坏格 147/206、误拦真字 1/201；殿本／汉书／全唐文／史記／三国志／后汉书放行的 7,301 格一二三丁拦 29（0.40%，误拦上界）。见 `doc/4-定字/扁条闸.md`。
- PATCH（CV2 12-21，补 P0-B 遗漏；column_warp 关着时指纹无变化、已登 code_equiv）：`seg.head_extend` 加 `HEAD_EXTEND_REV`，`column_warp.head_extend` 开着时参数 dump 多带 `head_extend_rev`，之后改上提判据升这个号即让开了的书判过期（同 `END_ABSORB_REV`）；缺省关时 dump 不变。开着 head_extend 的册升版后 column_warp 判过期一次。

- PATCH（用户 12-21 令：缺省关的开关基本都改缺省开）：版面线 `border_detect` 的 9 个开关改**缺省开**，关写 `…: false`，缺省不进参数 dump：`head_raise_notch`、`bottom_lock_reslope`、`top_edge_reslope`、`edge_half_first`、`top_snap_bar`、`head_raise_clip`、`vline_override_robust_slope`、`snap_revert_straight`、`bottom_open_edge`。依据：汉书12 81 页逐个单开 A/B，这 9 个各 0 页变（都是形态门控的边角修复，不满足形态的页不走）。**指纹变更：border_detect 起过期（各书，只有满足各自形态的页产物会变）。** 暂不开的版面开关见下条。
- 暂不改缺省开的版面开关（有反例／版式专用，CV1 12-21 扫描）：`crop_fix`（汉书12 开后 17/81 页变且会改列号，人钉须迁，书层按页定）、`edge_strip`（汉书12 12/81 页变，脉经页边书口条专用，未看图）、`fat_edge`（汉书12 1 页变、全上古文 001 全册 74/176 页线变，未审）、`grid_half_rules`／`grid_text_fit`／`grid_pitch_auto`／`grid_outer_fix`／`grid_lattice_fallback`（只在网格模式生效，汉书非网格 0 页变但网格书殿本／全上古文未全册 A/B，开了会改它们的线）。需要用户或书线定。
- PATCH（用户 12-21 令：修复开关不许缺省关，决策卡选「两个都缺省开」）：`column_geometry.col_kind_relax` 与 `border_detect.bottom_bar_reslope` 改**缺省开**，关写 `…: false`，缺省不进参数 dump。已知风险（用户知情）：relax 曾使全上古文 007 等密墨本贴边正文列误判版心整列 cells=0（94 列，其中部分是真版心）；reslope 在 005 全册 164 页有 43 页下框变动未逐页审，005:30 已知变差（SGW 判）。需关的页/书写 `false`。**指纹变更：column_geometry、border_detect 起过期（各书）。**
- PATCH（用户 12-21 令：修复开关不许缺省关）：`border_detect.edge_half_col`（页缘半列）改**缺省开**，关写 `edge_half_col: false`（只在末线沿线墨不连续、末列≤0.8倍列距、末列＋页图边余白∈[0.7,1.05]倍时把末线挪到页图边）。实测：汉书12 81页只动 12:20/22/28/36（与人核≤1px）、13册只动 13:18、全上古文010 180页 0页变。**指纹变更：border_detect 起过期（各书，只有满足形态的页产物会变）；缺省不进参数 dump。**

## [0.12.16] - 2026-12-22

- **补锚小版（CV0 12-22 发，基线 v0.12.15，只带五笔＋一道检查）**：修 v0.12.15「已知问题①」——带 u、锚里没有 source_rev 或 rev 与册 yaml 不符的网站票被页表 rev 闸（RevGate）丢掉（康熙 03 #30766／#30778 各丢 178／185 条）。
- **摘入 CV4 分支 cv4-patch-anchor-1222 三笔**：cfc0f7196（网站读者票按身份账现行版查 u 现格补页表 rev）、d26d55da0（补锚不再限网站读者票：人裁级、带 u、锚无 source_rev 的事件都补）、8c1132b33（册名折叠与补锚叠加：u 现行版恰落另一格且册写 source_rev 时按 u 走）；加 dev 7de3dd41b（排除页上 u 经身份账核过仍在票写的格号才补，殿本 01 册 87–129 页；u 已移的不补、没带 u 的网站票按册列格号报出）。
- **摘入 814704744（CV0 线 12-22）**：char_decide 里字形库 provenance=human 刻例，写它的事件已作废（u_void）或钉已删时不再当人裁（康熙 03 KX 撤的 12-10 AI 确认约 56–65 格，库刻例没撤，照旧走 human 通道）；同格之后另有人裁的仍由事件那一路采信。`GUJI_VOIDS=0` 关。
- **新检查**：`feedback.lookup` 页表 rev 闸丢事件时 stderr 醒目报一次「⚠⚠ 人裁可能丢失：<册> 有 N 条…」；`GUJI_REVGATE_STRICT=1` 直接报错，正式出包、发版机用。只报不改产物。
- **摘入 CV4 47e3e50a8「来源被撤且字变→待审」**：字形库刻例的来源事件已作废／钉已删（含撤库后来路改名 human_revoked_<日期> 的行、已作废 AI 级事件所指格），而本次放行字≠被撤字的格退回待审（借撤库重审闸 evict_review→X06）；放行字＝被撤字、人裁格不拦。康熙 03 六页真页：爲→為、乘→乗、堰→堩、九→丸 4 格进待审，其余 0 变。
- **摘入 CV2 0039398ca（撤回 6d788f3 两项缺省开）**：`column_band.side_cut_keep_blobs` 回缺省关；`row_segment.jiazhu_cut_cost` 补键、缺省 0＝关（康熙 03 23:8、59:3:17a「韻」、后汉书 09 50:2:20b「滅」切坏；三臂 A/B 无净收益）。写 true／0.25 退回 v0.12.15 行为。
- **字形库来路 human_revoked_* 不算人裁**：摘入报告线 b2a0da24a，`clustering.glyph_ledger._prov_class` 把 human_revoked_* 归 "revoked"、不并回 human（原来 startswith("human") 把撤库刻例照当人裁）；全仓其余判来路的都是 `== "human"`，本就不认 human_revoked。不在识字路径上，指纹 0 变。
- **摘入报告线 65a018928（补锚漏同 id 副本）**：同一事件 id 既在 `events/` 又在 `decisions/` 时，两个合并读口以 events/ 那份为准，它没走补锚、锚里没 source_rev 被页表闸丢（康熙 03 #30900 余下 7 条，全是补收批 H-sheldon-1218-npmiss03）；现在 events/ 那份带上决定读口补的锚和跟 u 改的格号（`decision_rows.stamped_target`），身份账查不到 u 的照旧不读。
- **页表闸丢事件留痕**：丢掉的本册人裁级事件 id 写进 `products/<册>/char_decide/_revgate_dropped.json`（随产物包走，只进内部产物、不进指纹；没丢就删掉旧文件）。
- **指纹变更：column_band 起过期**（column_band、column_geometry、row_segment、column_gate（现代链）、char_decide、cell_state、group_decision 自身指纹变；中间各步随上游过期）。**v0.12.15 切过的册要换到这一版**；已出 v0.1 的册照旧只标过期、不重跑。底库 b43 不变；manager ≥0.8.100（交单读决定表要它，旧版会丢改名册的人裁）。
- **已知问题（字形库数据，不是本版代码）**：康熙字形库里 5 个自动入库的「為」刻例原图都是「爲」（CV3 12-23）。本版撤库来源判据生效后，康熙 03 验收单 #30938 有 6 格刻「爲」的被放成「為」（13:4:6b、16:7:2b、16:7:6b、18:1:18b、35:1:12b、59:4:21b），v0.12.15 时这几格在待审；另有 5 格「爲」由放行转待审（变好）。**康熙 03 正式单要等这 5 个刻例撤库、出新字形库钉版之后再跑**；康熙 04 已换包，站上的「為」要按图核。
- **升版须知**：殿本多认的 5 条旧票（4 条重切前）等 ZM 看图后再升；康熙 04 暂不升（重跑会多放 20 格㑹，等 GM3 定异体对 AI 文意钉口径）；康熙 03 整册从 column_band 起重放（GM4 交，等 CV2 确认 cell_shrink 无变化；KX 手钉 03:12:5、03:19:4 等要重核绑定），换包前 7 条被页表闸丢的人裁要有结论、4 格字变待审要告 KX。

## [0.12.15] - 2026-12-22

- **序数位闸 `seed_admit.iron_ordinal_hold`（CV4，缺省开，只收紧）**：只摘 dev 66e01aa0d＋161aefa18 的序数位部分（独立成 `_iron_ordinal_pass`；dev 上的 iron 近形对窄闸 942caaab3 与任意字对推广不带，随收紧批）。iron 放 干／千 且前一格是 第／卷，或放 干 且紧邻一至九 → 退待审（疑问码 iron_near_pair，原因 near_form_guard）。字形库新进「干」刻例后脉经1 4 格十→干、全唐文 040:203:4:13、099:96:7:17 千→干，现有包 6/6 全错、误退 0。指纹变更：char_decide 起过期。
- **摘入 b58e6f2a0（CV4，只收紧，指纹 0 步变）**：册名折叠读进来的旧票，按身份账现行版核 u：u 仍在原格才当人裁，无 u 或 u 已挪走的不认名、挂待审。修脉经 1:14:9:16b 这类「册名错位的旧会员票被认回、压过后来的改正」的人裁字变；规则后不认名的格脉经 4、汉书 3、史記 1，由各书线挂网站待审。

- **撤回登记表三笔（CV0 12-22 17:1xZ，协调者定）**：A321（e934400aa）、C1 會㑹（5c7881a0d）、B200（2515e2110）从本版撤出，config/near_groups/* 回到 v0.12.12。它们随收紧批再量一次。脉经 1 目录页「十」被 iron 放成「干」（1:12:2:11、1:12:4:11、1:12:3:10、1:12:5:11）的成因待定（与字形库新进的「干」刻例有关，正在验），不是这三笔；本版由序数位闸拦下（见上条）。下文修复批说明里关于登记表三笔的话以此条为准。

- **摘入 b9a1942d9（CV2，row_segment 起过期）**：row_segment.blank_column_bars「高且空心」一支加宽度上限 0.45 字宽。rc b30bdf5 上史記 01 p110、p126 第 3 列「犀首」「灌夫」两字的连笔块被当成框边删掉，整列判空、丢 4 字；修后与 v0.12.12 逐格一致。汉书 27:119:6、后汉书 02:70、04:48 等真空栏仍判空。

- **摘入 24d6ffdf9（CV2，column_geometry 起过期，实际只变空栏页）**：无墨空栏页、册没配 period_prior 时，用版框高÷每列字数当周期兜底，不再整页拒收（后汉书 09 p53 在 rc b30bdf5 上 period_fallback 整页 0 格，v0.12.12 是 8 列×21 空格；09:154、11:158 同）。给不出格距仍拒收；配了 period_prior 的册不变。

- **修复批（CV0 12-22 发版）**：从 v0.12.12 摘 84 笔（rc/v0.12.15，组装分支 work/fix-v0.12.15 头 a5c031f27）。三史补丁线 v0.12.14 不在主线，本版不含它的 CHANGELOG 段，但登记表三笔（A321、C1 會㑹、B200）内容逐行同、v2.json sha 7e29689f 同。
- **指纹变更：13 步过期**（对 v0.12.12，最终头 check_fp_change；撤登记表三笔后 glyph_near、decide_gate 不再变）：切字 column_warp、column_band、column_end、column_geometry、row_segment、cell_shrink、column_crop、column_gate、cut_gate；定字 align_ref、char_decide、cell_state、group_decision。border_detect 已登 code_equiv（後漢書31 九页逐字节同），不过期。出过 v0.1 的册不重跑、只标过期。
- **底库 b43**（＝b42＋config/groups/jys/rules.yaml，repo_commit a5c031f27）。钉语料的册升版先 `guji corpus pin --vol <册> --global-ver 43`。
- **manager**：配 manager ≥0.8.88。
- **殿本升版前置**：ZM 先推 `config/volume_fold_hold.jsonl`（14 行，都带 before），没有这个文件时，殿本读错位册名的人裁会报 FoldHoldMissing 并停下，不会悄悄换成通行字。
- **人裁读口兜底**（新）：网站人裁册名位数与本册不一致的（001／01 类），按数值认到本册；只认人裁，认名的条数分册计数报出；名单里点名的格（异体对等）不换字。
- **切分**：CV2 切字修复（含 6d788f3 改正版；boundary_net 全局仍为关；文渊阁写本组层和脉经书层这次都不新加键，后汉书四册、朱楓林集量下来没有净好）。CV2 已确认的证据：後漢書05 472 列。空栏列防护（7c0844b0，本版摘为 b9a76bb68）：CV2 四册对照共 10 列变化，都是空栏列里的误格被去掉，没有真字消失；脉经 0 变。
- **发版对照（CV0，最终头 64889f278，切分包沿用 ac93bd5a3／三史 ba477c13a，fp 证明识字以前逐字节同）**：脉经1、史記01、全唐文001 对 v0.12.12，后汉书09、三国志03 对 P1 包；人裁字 0 变（三国志03 p198、后汉书09 37:1 的人裁随 u 挪格、字不变）；十→干 0；l2_unavailable 各包 0；CV2 看过三史「有字→空」40 格，无孤立竖笔误删。康熙03 只作版式对照、不升本版，结果另补。未做 rc 对照的册「有字→空」是残余风险，升版的册都要看一遍。
- **已知问题（本版新）**：⑴**格位表人定格线（cuts）列图高变了就不套**：上游改了上框，列图高差 >4px 时 row_segment 按设计不套旧线（flags `layout_cuts_stale`），退回 DP 可能切丢抬头字。全唐文001 p51 第 5 列丢了列首「聖」；四书三史里只有全唐文用 cuts（001 共 56 页，只此 1 页）。**带 cuts 的册升本版前先查 stale 列，在新列图上重定格线；全唐文重定前不升；带 cuts 的书没扫过之前一律不升。**「配了格线表没套上就整页退待审」的保险随下一版。⑵脉经1 1:14:9:16b 会员票「摇」被认作人裁（原图非摇，网站复审中，脉经1 不升本版）；1:5:6:12 group_flow 放「叙」（原图「敘」，叙 0.9411／敘 0.9327；_variant_tie_pass 不管 group_flow），由 MJ 写 AI 裁定，通用修法随收紧批。⑶殿本 read-3a-e2e 误放 5（上限 2），v0.12.12 上就有；殿本书层开 3a 共识收紧两参数（min_confirmed=2、lead=0.01）后重测。⑷`column_end.inset_char_veto` 把列尾下框线黑块当字留下（脉经1 7 列末格，字未变、无错放），修复 954de15c2 随下一版（column_end 起过期）；三史 30 册重切、脉经第 1 册总方案等下一版。
- **已知问题**：①带 u、没有 source_rev 的网站票会被 RevGate 丢（康熙 193 条、殿本 35 条）。修复已在 dev（950eeaf8e），随下一批「按页参数」发出。②殿本 98:67:9:21 用户判「𭔃」，暂留在名单里（放出来会撞上异体归一表的硬检查）。③脉经切分有 5 列变坏：1:53:10、2:42:2（这两列已挂待审）、2:18:1、1:5:6、5:44:12。根因还没定位到单个提交。脉经金标总体好转 9 处、变坏 5 处。脉经升这一版前，MJ 先看这 5 列，坏的用整列钉保住，钉好之前脉经不升。

## [0.12.13] - 2026-12-22

- **只给前四史（三国志、汉书、后汉书）用的补丁版：内容＝v0.12.3＋下面四笔，不含 v0.12.4–v0.12.12 的任何改动；号比 v0.12.12 大但功能少，别的书不要钉。** **只有现钉 v0.12.3 的前四史册能升本版；已钉 v0.12.4 及以后的册（含前四史里用 v0.12.4+ 跑过任一步的册）不能升，会丢 `align_ref.edge_noref` 和 20 个定字缺省开，这类册等 v0.12.14。** **配 manager ≥0.8.80**（含 2e963f42：待审原因 `variant_tie` 归「异体字」、待审卡带原因和候选；低于它的 manager 把 variant_tie 记成 unknown 并挡 4a 出口）。执行机 manager 没到 0.8.80 之前，三史不派 v0.12.13 的单。 **验收与代价**（12-22）：CV3 真包整步复核 101 格（rc c4ccdd58）：把握高的放错 39/39 退回待审；放对的 53 格无一改错，但其中 49 格也退回待审（退回的格里很多本来就对）；仍放的只有汉书 17:133:2:8 祿禄（上条「缺省不拦」类）。三国志 16 整册：待审→放行 0、放行字变 0，放行→待审 152 格（146 格同字 variant_tie）。三史全量新增待审另算（CV4），落册前由用户定审量。 按版本号比大小的检查（manager config_lint L4「要 cv ≥X」、bench 对照版）会误判它含 v0.12.4–12，以 git 祖先为准。前四史下一步最高可升 dev 线 v0.12.15；通用修复版是 v0.12.14。
- **没修完，仍可能放错**：异体对（库首位与整理本字同属已登记异体组）在 witness3 通道不论分差一律退待审；match_replace 等其他通道只退分差 ≤0.003 的，**分差 >0.003 的已登记异体对仍可能按整理本形放错**；登记表外的字对（如 匃匈）不拦；祿禄 这类放的就是库首位、次位同组的缺省不拦。三史恢复落册另由用户定。
- 验收时的登记表：`config/near_groups/v2.json` sha256 前 16 位 3cc1cbcfd7f2187f（与 v0.12.3 相同，`config/near_groups`、`config/variants` 均未改）；发版后表变了以此比对。
- **指纹对 v0.12.3：align_ref、char_decide、cell_state、group_decision 起过期；切分各步不变**（人裁格不动）；**语料不变，原钉照用（不用换底库）**。组层／书层开了 `match_ref_tie_gap`／`align_ref.lib_gate_near` 的册（三国志、汉书全册，后汉书 01/20/31 与 P1 新包）从 align_ref 起重算，只会放→审或改成对的字。出过 v0.1 的册不重跑，单格改。己已巳规则收紧（改 jys/rules.yaml，要新底库）不在本版，随 v0.12.14。

- 文意组排除（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 三国志 tiegap-ab 文意判：16:107:2:9 千→干 放错、02:53:3:5b 同类）：`align_ref._same_group_near`（`lib_gate_near` 判同组）与 `seed_admit_pick.tie_to_ref`（`match_ref_tie_gap`）判「同字组」时，两字同属 `groups.wenyi` 文意组（千干、日曰、未末、己已巳 等）一律不算同组——文意组按上下文判，不凭库平分／库饱和让位给整理本。这两个开关本身仍缺省关（关时逐字节不变）；**指纹变更：align_ref 起过期**（`code_deps` 补登 `groups.wenyi`，不登 code_equiv）。测试 `test_lib_gate_near_excludes_wenyi_group_pairs`、`test_tie_to_ref_excludes_wenyi_group_pairs`；原 lib_gate_near 测试千干对改用大／太（非文意组）。
- 异体对不换整理本形，所有通道通用（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 真包复核 rc 0356986：三国志 16:173:1:5b 美羙、16:166:6:7b 策䇿、后汉书 懷懐 壞壊 等仍放整理本形，通道 witness3／ref_lib／match_replace；CV3 分段抽样 witness3 每段分差放错都约一半；**指纹变更：char_decide 起过期**）：`seed_admit` 新参数 `variant_tie_gap`（缺省 0.003；0＝关；≥1＝不限分差、含整理本字掉出候选；小数＝只拦整理本字在候选里且落后首位 ≤ 该值的）与 witness3 通道专用 `variant_tie_gap_witness3`（缺省 1.0＝不限），缺省值不进参数 dump。整步后新遍 `_variant_tie_pass`（不分通道）：已放行（非人裁、非 group_flow）的字等于整理本形／坐标形，库 verdict 非 same，库首位与它是同一异体组（`is_variant_pair`：near_registry type=variant 或注册表 kind=variant，不含 near 组与文意组）→ 退待审（doubt `variant_tie`，evidence.variant_tie 记通道与分差）；书级已定的不动（`ref_carved_pairs`、`follow_ref` 里的对，书层 `codepoints` 同码）。**登记表外的异体对没拦**（v2 异体组没登记的对不在内，补登记后代码不用改）。tie_to_ref 已标 guard=variant_tie 的格若被后补放的车道（印章 seal 等）绕过收尾拦截放行，同遍补拦（三国志16 16:123:6:13 為→爲「放行且换字」）。另一向 `variant_tie_top_gap`（缺省 0＝关）：放行字就是库首位、第二名是它的异体且近平分也退待审（汉书 17:133:2:8 禄祿）。match_replace 等其余通道的门槛待 CV3 看图抽样后定（只改参数数）。测试 tests/decide/test_tie_variant_pair.py。
- 异体对不当同组（2026-12-22，CV4，v0.12.3 补丁线 v0.12.13 用；CV3 全唐文 063 小测：`match_ref_tie_gap`／`lib_gate_near` 把库首位的刻形换成整理本字，眞→真、𠕋→冊 等丢刻形；三国志 741／汉书 1,408／后汉书 71 格签名命中，抽样 20 格里取整理本字 9 错 11 对）：`seed_admit_pick.tie_to_ref` 与 `align_ref._same_group_near` 判同组只认形近（near）类，异体（variant）对不算；`tie_to_ref` 遇「库首位与整理本字互为异体、cov 差≤gap」不再让位，改标 `guard=variant_tie`（非 KNOWN_GUARDS，下游当硬护栏），收尾 `seed_admit_cell` 在所有通道之后把它退待审（`doubts` 记 `variant_tie`，人裁不动；待审原因落 near_form_guard 兜底）——两边都不自动放，不取库首位、不取整理本字。两开关本身仍只在组层／书层开了才生效，关时逐字节不变；已开的册放→审，无审→放。**指纹变更：align_ref 起过期**（出过 v0.1 的册重算时一并改正）。测试 `tests/decide/test_tie_variant_pair.py`（眞真、𠕋冊、歲嵗、淸清 等异体对＋整页回放对照）。
- PATCH（12-22，汉书02线）：`seg_screen_run` 卷首题列（`cover_tpl` 旗）不查「漏切tail」与「对位串错」：cover_tpl_dp 一字一格切对了，列尾版心／印章噪点被报漏切、参校本卷首叶不同被报串错，整册 P1 轮检误挡（汉书38:2:2、40:2:1）；非题列检出不变。筛查属 eval，不进步骤指纹。

## [0.12.12] - 2026-12-22

- **升钉须知（CV0 12-22 发版）**：①**产物变大**：备选列（alt_columns 四步缺省开）进产物后，脉经2 两页 3b 46→78KB、3d 346→646KB、收尾 515→1118KB（备选列不存在的页不变）；执行机磁盘／上传量请留余量。②**人裁绑定没验全**：`seed_admit.solo_self_exemplar` 等改动会让列从备选列换回主列，格号随之移位；CV4 在脉经、史記、殿本按位置对齐比审→放 0、放行字变 0，换列又带人裁 0 列；**全唐文、三国志等文渊阁册没扫，真绑定也没在真人裁册上验成**。升这一版的册跑完后，先对一遍 prep 吃进的人裁条数（与升钉前比），少了先别落册、报 CV0。③**三史（汉书、后汉书、三国志）不升这一版**，留 v0.12.13（前四史补丁线）。④`border_detect.col_ink_recenter` 发前改回缺省关（见下）。
- 本版从 v0.12.11 摘 46 笔（rc/v0.12.12），合各线缺省开一批。**指纹变更：seal_detect 起过期（18 步：seal_detect、border_detect、row_segment、cell_shrink、glyph_near、glyph_ocr、glyph_candidate、rare_candidates、cell_traits、glyph_vis、glyph_analyzer、context_decide、align_ref、char_decide、cell_state、group_decision、decide_gate、context_rank）**；出过 v0.1 的册不重跑、只标过期；其余各书升钉后从 seal_detect 起重跑（按内容哈希，只有真变的页往下重算）。row_segment／cell_shrink 变是因 halftone 改了 seal_detect（在它们的 code_deps 里）。定字缺省开最终 **20 个**（alt_inherit_rare、alt_require_matched、alt_slot_guard 与 14 个对位放宽类仍缺省关；以下条目里「23 个」以此为准）。**严格模式**（缺依赖报错停）四笔整组：执行机须 manager ≥0.8.66（自检构造编码器、缺分片自动取回）。识字 @read：advset／damaged／pairs 前后对照见下，e2e 等**在补**。**注意（CV3 12-22 更正）**：`match_ref_tie_gap`（wenyuange 组 v22 起）、`lib_gate_near`（v24 起）已在组层打开，ae2ee444「判同组排除文意组」对引用 wenyuange@25 的三部书（后汉书、三国志、汉书）**会真的改变结果**（其余文渊阁书钉 @11、史記钉 @9，没开这两个开关，不受影响）：千干、日曰、未末、己已巳、戍戌、汨汩、冑胄等文意组靠这两个开关放行的格转回待审（不是「关着就不变」）。不含：版面批其余（edge_half_col、col_kind_relax、bottom_bar_reslope、9 个 border_detect 开关等，等下框归因）、CV2 切字 31 开关（v0.12.13）、witness3_near_pair_hold（v0.12.13）、3c 按需（单独发）。
- 删开关 `context_decide.consensus_as_unsure`、`align_ref.coord_consensus_not_same`，行为固化为默认（2026-12-22，CV3，Sheldon 12-21「开关缺省开」令；12-05 已缺省开，中心库 books／files 里没有书写 false，史記／殿本／全唐文／文渊阁组的 book_defaults 仍写 true，被忽略无害，各书可顺手删）。**指纹变更：context_decide、align_ref 起过期（参数 dump 少了这个键；行为与缺省开时逐字节相同，出过 v0.1 的册不重跑）**，随 v0.12.11。
- 识字开关缺省开（2026-12-21，Sheldon「开关缺省开」扫描，CV3）：`glyph_analyzer.cand_src`、四步 `alt_columns`（`glyph_near`／`glyph_candidate`／`cell_traits`／`glyph_analyzer`，四个要同开，缺一整列不出备选版）。缺省不进参数 dump，写 `false` 才进。`cand_src` 只加证据（`evidence.cand_src`、`n_ex`），`carve` 为空不并候选，没有字形库时不写 `n_ex`；`alt_columns` 在上游 `row_segment.alt_cut`（缺省关）没出备选列时产物逐位不变。**指纹变更：glyph_near、glyph_candidate、cell_traits、glyph_analyzer 及下游起过期（缺省开改了参数 dump；出过 v0.1 的册不重跑）**。不开并把原因写进开关注释：`glyph_ocr.enabled`（要外部模型，全唐文 061 起暂停，只康熙字典开）、`glyph_vis.enabled／guard／accept_legacy`（调大模型、放行类须过降人审框架；accept_legacy 只供 A/B）、`rare_candidates.struct_rerank`（要 struct_probe 检查点、效果未量）。`cell_traits.residue_touch` 本次未动。
- PATCH（CV1 12-22，只改评测、不动产物、不影响指纹）：`layout_metrics.page_metrics` 金标 `frame.<上|下>.kind=none`（封面、空白页）的页不再计该边框线位置偏差（`top`/`bottom` 为 None），只计框型（frame_kind）。脈經 mj01:4 封面金标下框 none、预测判 none 是对的，却被量成 242px，造成 bottom_open_edge 开着时 bottom_frame_p95 0.0140→0.0218 的假退步；全唐文 qtw060:93 同类（金标四边 none）。**旧 layout bench 的 top/bottom_frame_p95 数与此后不可直接比。**
- PATCH（CV4 12-22，审 CV3「3c 按需挪到定字后」方案时查出；**指纹变更：align_ref 代码改动，`fuzzy_replace` 关着的册产物逐字节不变**）：`align_ref._fuzzy_fill` 取 3c 候选原先是不声明的隐藏依赖（`_opt(ctx,"glyph_candidate")`，不看 `read_3c`、不进指纹）。现在 `fuzzy_replace` 开着就把 `glyph_candidate` 声明进 `optional_consumes_when`（`fuzzy_3c_on`，进指纹、要排在 3c 之后）；读到 `trigger` 不为空的稀疏 3c（按需 3c，CV3 约定）直接报错，不当「没候选」静默跳过。`fuzzy_replace` 缺省关（09c79fc），只有开它的册（康熙字典）受影响。
- PATCH（CV1 12-22，**发前改回缺省关**）：`border_detect.col_ink_recenter`（网格模式界行按字墨重定）仍缺省关（0），本版只带 CV1 判据修订（开着时 dump 带 `col_ink_recenter_rev`＝5）。rc 里一度改缺省开 0.07，SGW 12-22 看图全上古文 003 p25 变差（第 12 条界行 3308→3357 穿字心），CV1 正逐线复核 001／003；001、003 分层抽样无变坏页后另版转缺省开。要用的页／书在书层写 `params: {border_detect: {col_ink_recenter: 0.07}}`（全上古文由 SGW 按页开）。
- PATCH（用户 12-21 令：缺依赖直接报错停下，对所有书生效；CV4）：①`context_rank` 填空模型加载不了（缺 torch／transformers／权重）→ 整页失败（新 `errors.MissingDependency`），不再悄悄全记 `ran=False, why=no_lm`；**指纹变更：context_rank 起过期（现网中心库书层配置里无书开着 `context_rank.enabled`，无产物变；开着的本地册随下次重跑）**；②`guji pipeline`／`step` 起跑前新增「硬缺依赖」预检（`preflight.check_hard`）：开着 context_rank 而 4b 模型加载不了、书层挂了文意 L2 小头而编码器加载不了（`ctx_l2` 原会整批悄悄弃权 `abstain:no_encoder`）→ 退出码 2，**`--allow-missing-deps` 放不过去**，只认 `GUJI_ALLOW_NO_CTX_LM=1`；书层把开关关掉不算缺依赖；文意 L2 编码器预检会把 `GUJI_CTX_ENCODER_DIR` 自动指向 R2 safetensors 分片拼出的目录（与官方仓权重逐位同；官方仓只有旧 .bin，torch≥2.6 读不了，此前这类环境里 ctx_l2 整批悄悄弃权，汉书／后汉书／三国志／史記／全唐文／四庫總目挂了 L2 小头的书受影响）；③manager 现算候选前置条件 `cands_prereq_missing`（`eval.benches.read.rare_index_missing`）并上 4b 模型，缺了 `guji pending cands` 报错退出、`land`／`pending add` 不现算（原来出 `by` 带 noctx 的图像序候选）；④decide-bench 环境检查补查 transformers；⑤预检通过后设 `GUJI_CV_L2_STRICT=1`（子进程继承；跑到一半 L2 编码器掉线直接抛，不再悄悄弃权），并写 `<产物根>/<册>/_deps.json`（4b 与每个 L2 头的状态、torch／transformers 版本、编码器目录，排障用；preflight／cli_v2 不进指纹）。根因实测（12-22）：官方 bb25260d 只有 pytorch_model.bin，torch≥2.6 默认 weights_only 读它报 UnpicklingError；在我机器上 transformers 5.24／5.27 都如此，缓存里即使有官方仓 PR 的 safetensors 快照（63a5aed2）也照读 .bin 而失败，所以与 transformers 版本无关；哪些机器中招取决于本机 HF 缓存里是否只有 .bin 与 torch 组合（GM2 扫 468 册：只出现在 12-19 至 12-21 部分 torch 2.16 机器，不是所有 2.16 机器一刀切）；.bin、官方仓 PR 的 safetensors（63a5aed2）、R2 分片三者逐张量比对**逐位相同**，所以换权重来源不产生产物差异。起因：云端缺 transformers，汉书／后汉书／三国志／康熙字典／全唐文／脉经约 4.4 万条待审候选 noctx、无人察觉（补跑册清单见 CV4 回报）。
- PATCH（CV1 12-21，用户令；**指纹变更：seal_detect 起过期**，出过 v0.1 的册不重跑；只有真检出新印的页产物会变）：`seal_detect.halftone` 改缺省开（关写 false，缺省开不进参数 dump）。网点斑块印（印色淡被扫成网点）：全上古文 002+012 全册 5 方全真、0 误报；010 前 40 页新检 1 方（010:40，叠图核过为真）；新唐书12、三国志03、汉书12 前 40 页 0 变；史記／脈經／殿本没原图数据未扫（殿本 vol35 p173 卷末淡印这类窄密度区以后也会记一方 crisp）。同日 grid_pitch_auto、grid_outer_fix 看了 010 的 6 页变化页叠图，差别在 12–73px 以内、肉眼分不出好坏，保持缺省关。
- PATCH（用户 12-21 令：缺省关的开关基本都改缺省开，也适用于定字；CV4；**指纹变更：align_ref／context_decide／group_decision／char_decide／decide_gate／cell_state 起过期**（cell_state 只因共用 seed_admit 参数源码，其产物对缺省不变；各书册配置没写过这些开关的，缺省改开后行为才变），出过 v0.1 的册不重跑，**不登 code_equiv**）：定字 20 个缺省关开关改**缺省开**（关写 `x: false`，缺省不进参数 dump；dump 去键规则同步反转）。decide_gate：`check_invariants`；align_ref：`coord_ref_hint`、`alt_more`；context_decide：`alt_columns`、`open_set_ref`；group_decision：`alt_columns`；char_decide：`handling_read`、`group_flow_pair_shape_veto`、`group_flow_llm_skip_half`、`group_flow_hou_shape_late`、`group_flow_ref_pair_coord`、`group_flow_pair_same_skip`、`witness3_knn_veto`、`cut_quality_detail`、`fold_ctx_strong`、`fold_ruling_first`、`ref_ctx_lib_dissent`、`replace_form_edge_exclude`、`follow_ref_skip_simplified`、`lane_coord_blind_guard`。证据：decide-bench small 全开对照，放错字不增、金标 0 变坏；其中证据够的 23 个缺省开，另 17 个暂缺省关（对位放宽类 14 个＋`alt_inherit_rare`＋备选换列护栏 `alt_require_matched`／`alt_slot_guard`）**暂缺省关**，待翻转格人点／第二种版式补证据（CV0 12-21 定）；另 51 个不改（留套书／书层 29、不能开 19、派生 3），原因写在各开关注释的「适用范围」，全表见 `doc/4-定字/开关缺省开处置-2026-12-21.md`。manager 注意：`decide_gate.check_invariants` 缺省开后产物多 4 项检测，待审细分 `cut_quality:<头>` 缺省开。
- 文意组排除（2026-12-22，CV4，CV3 三国志 tiegap-ab 文意判：16:107:2:9 千→干 放错、02:53:3:5b 同类）：`align_ref._same_group_near`（`lib_gate_near` 判同组）与 `seed_admit_pick.tie_to_ref`（`match_ref_tie_gap`）判「同字组」时，两字同属 `groups.wenyi` 文意组（千干、日曰、未末、己已巳 等）一律不算同组——文意组按上下文判，不凭库平分／库饱和让位给整理本。这两个开关本身仍缺省关（关时逐字节不变）；**指纹变更：align_ref 起过期**（`code_deps` 补登 `groups.wenyi`，不登 code_equiv）。测试 `test_lib_gate_near_excludes_wenyi_group_pairs`、`test_tie_to_ref_excludes_wenyi_group_pairs`；原 lib_gate_near 测试千干对改用大／太（非文意组）。
- PATCH（CV1 12-21，用户令修复开关不许缺省关；**指纹变更：border_detect 起过期**，出过 v0.1 的册不重跑）：`border_detect.grid_lattice_fallback`、`border_detect.grid_text_fit` 改缺省开（关写 false，缺省开不进参数 dump）。两个都只在网格模式的兜底情形生效（点名网格页选不出版框对／开口段没界行可验），4 本书（全上古文010、新唐书12、三国志03、汉书12）单开 A/B 0 页变；全上古文 001 书层早已开 grid_text_fit。同日测完不改缺省的：crop_fix（新唐书12 23/185 页变列号，归文渊阁套书层）、edge_strip（脉经）、fat_edge（全上古文）、grid_half_rules（010 39/180 页变坏，归殿本）、grid_pitch_auto、grid_outer_fix（010 各 3 页变，未定）。
- PATCH（用户 12-21 令：每个修复对所有书生效；CV4，全上古文 001 整页未对位）：`align_ref.edge_noref`（缺省**开**，关写 `edge_noref: false`，缺省不进参数 dump）——卷首尾落在参校本覆盖范围之外的页（本页 8-gram 一个 n-gram 都没命中、无对位字／坐标字，整册本页一侧一页也锚不上而另一侧有页锚得上）自动认定为无参照：`PageAlignRef.ref_kind="none"`、note「本页无参照（卷首尾，参校本不含）；…」，下游（cv 待审原因、manager）与册配置 `reference_profile: none` 同口径，S01／S02／R02 改落 `ref_none_solo`。只改标注，字与放行不变。起因：全上古文 001 p1–43（敘／凡例／職名／總目／目錄，参校本从卷一 p44 起）记成 S01 3169／S02 1561 格切分类，被误当正文页未对位；不是锚点参数问题。001 全册 align_ref A/B：p1–43＋176 共 44 页转 none，p44–175 逐字节不变；抽 15 页 3130 格 char_decide A/B：字、放行 0 变，1409 格转 ref_none_solo。16 个现网包（全唐文 001/031/060/120、殿本 01/04/13/50/90、史記 01/04、脉经 01、汉书 01/10/45、三国志 01/10、后汉书 01/30、全上古文 002/003/005/007/012、北行）只改封面空叶、卷首目錄（全上古文 012 p2–20）、卷末短叶，范围内的页一概不动。指纹：align_ref 重算（产物只在这类页变），下游按内容哈希只动这些页。
- PATCH（**指纹变更**：`seed_admit` 代码哈希变＋放行行为变，缺省开；用户 12-21 令「修复要在所有书里生效」、CV0 并入 v0.12.9；CV4，查四庫總目 decide wrong_admit）：`seed_admit.solo_self_exemplar` 改**缺省开**并修 bug。match_solo 系放行时，库判 same 所凭的刻例就在本页本列（册／页／列同、格号不论）→ 不放行、落人审（doubt `solo_self_exemplar`）。**bug**：`_same_column_exemplar` 原来按字面比册段，格号 `01:88:6:9b` 对不上刻例 `v2:vol01:88:6:6b`，开了也不触发；现剥 `vol` 前缀与前导 0 再比。起因：殿本 01:88:6:9b 管→總（字形库 g24 里刻例图是「管」却标「總」）。证据（只收紧，翻转方向只有放行→送审）：dev 上重放，殿本 01（1093 格 decide）solo 通道放行 19 格、同列刻例命中 8 格（7 格对、1 格错＝88:6:9b），wrong_admit 1→0；脉经第 1 册（1520 格）solo 放行 376 格、同列刻例 0 格，无变化；全唐文、史記随后补。写 `solo_self_exemplar: false` 的册仍关；缺省值不进参数指纹。端到端用例：`tests/decide/test_seed_admit_solo_self_exemplar.py`（殿本 `01:`／`vol01:` 版式、通用版式各一）。台账：ai-team `domain/CV/CV4/定字事故台账/`。

## [0.12.11] - 2026-12-22

- 本版从 v0.12.10 摘：CV2 lost_bar 五笔（eb8edd1a、3437b339、7449c13c、b8d231b6、a1012067）＋be7c6d2b（脉经 19 格四个缺省关开关）、GM4 6291fbb7（circle_recall 只收框住恰一个大字格的圈）、汉书02线 c5e2b636（seg_screen 评测）。**指纹变更：cell_shrink 起过期**（lost_bar 缺省开；各书只有字框边带横条＋界行的格会变产物；出过 v0.1 的册不重跑）。column_warp、row_segment 代码变但缺省逐字节同（rc 上後漢書 31 九页重登 code_equiv）。
- PATCH（CV2，用户 12-21 令修复开关不许缺省关；MJ 验证）：`cell_shrink.side_rule_trim.lost_bar` 缺省 **2.0＝开**（写 0 关，缺省不进 dump）：收界行的保护里，块在框内的形状贴上/下沿、跨度≤0.3 框高的横条（版框上下横条咬进框沿）不算丢墨，同一条界行上断开的细竖段也不算丢墨，界行就能收掉。起因脉经 1:47:4:head:1。证据（a1012067 上重跑）：脉经 cut-2e-frame 0.9167→0.9444；cut-lr-frame 六书 frame 0、cut 只两格已登记（史記 42:2:2:2、朱楓林集 mbj 那格）；整册开/关：朱楓林集册1 113 页 0 页变，全上古文010 180 页 4 格变（都收掉框内界行、看图 4/4 变好），p170:10:3 与关着一致。
- PATCH（CV2／MJ 脉经 19 格，缺省关，按页开）：`column_warp.edge_expand_flat_bar`、`row_segment.manual_follow_window`、`cell_shrink.manual_fit_clamp`、`cell_shrink.side_rule_trim.max_comp_w`。edge_expand_flat_bar 0.25、max_comp_w 0.02 待 cut-bench 对照（#30235–#30264）变坏 0 再议缺省开；manual_fit_clamp 有伤笔风险，保持按页开。
- PATCH（GM4）：`frame_detect.circle_recall` 二遍圈只收框住恰好一个大字格的（v0.12.10 版在夹注小字上出大量假圈，**v0.12.10 上不要开**）；康熙03 整册试跑圈 112→135、旧圈不丢、新增 23 个 19 真 4 假（假圈读不出或分数 ≤0.52，须进待审）。缺省关、code_equiv 已登。
- PATCH（12-22，汉书02线）：`seg_screen_run` 卷首题列（`cover_tpl` 旗）不查「漏切tail」与「对位串错」：cover_tpl_dp 一字一格切对了，列尾版心／印章噪点被报漏切、参校本卷首叶不同被报串错，整册 P1 轮检误挡（汉书38:2:2、40:2:1）；非题列检出不变。筛查属 eval，不进步骤指纹。

## [0.12.10] - 2026-12-22

- 本版从 v0.12.9 只摘 GM4 59091edd＋0a85587b：`cell_shrink.frame_detect.circle_recall`（圈二遍：拉直列图上细淡偏心的圈，康熙第3册 58:5:11；缺省关，不进参数 dump）。code_equiv 已登（康熙册03 五页逐字节同；rc 上 old 改挂主线类）。**指纹对 v0.12.9 0 步变**，升钉不过期；书层开了的册 cell_shrink 起重算。

## [0.12.9] - 2026-12-22

- 本版从 v0.12.8 摘：c0ba5a5d recall_x_tol（KX）、284ee9e3／2e21d1d6／e1b83947／6f85bd2b（CV2 跨列框）、bc5ccc47（CV4 decide-groups score_rev 6，发后 GM2 重标 decide-groups 基线）。指纹对 v0.12.8 0 步变，升钉不过期。
- PATCH（KX 12-21，康熙字典 p55 右上「制」单字框漏检；**指纹变更：无**——新开关缺省 0、关时不进 dump，code_equiv 已登记（04 的 5 页逐字节同 origin/dev））：`cell_shrink.frame_detect.recall_x_tol`（缺省 0＝不放宽，需同时开 `recall`）：二遍把框左右边的搜索窗从 ±12 放宽到这个值（参考列宽 190 下的 px）。根因：框的左边相对半行中线偏 +18px（单字框窄于半行），首遍与二遍都在 ±12 窗外。取 20 时在第 4 册 70 列抓拍上 10 列多出 1 个短框（真框约五成：制、孫、韻 等；其余是大字笔画被当框边，限于 `weak`，只在抹线时动细墨），旧框一个不少（有 1 个旧框左边平移 3px）。新增框都标 `weak`，标注层不收。
- PATCH（CV2 12-21／22，KX 康熙字典跨列书名框；**指纹变更：无**——开关缺省关、关时不进 dump；cell_shrink／frame_detect 已登 code_equiv：康熙册04 七页、脉经册6 四页（CV2），rc 上 CV0 後漢書 31 九页复核）：`cell_shrink.frame_detect.seam_open`（开口量＋补找开口片＋页级 fid 链接，in_frame 加 fid/part/parts/cont/top_open/bottom_open/orec）、`recall_dash`（找虚线框，标 weak＋dash，单格虚线框不收）；老框 group 保号（康熙册03 全册 88 页旧格 group 0 变）；新增 `pgedge` 字段标开口在本页边缘、接上一页或下一页的框，跨页配对由 manager 做；cont 不落待审原因，cv 只记事实。开 seam_open 要 manager ≥0.8.59（按 fid 合框），执行机与导出标注层机器都要满足；weak 框只进 cord fr 供网站抹线，不进标注层。
- PATCH（只改评测，不碰 Step，指纹无变化；CV4 12-22，殿本 decide-groups wrong_admit=1 的成因）：`decide-groups` 吃 decide 打分行时，`canon_flip` 记了「按本书码位表算同字」的格（殿本 01:2:5:11 策→䇿），组分类仍按字面比、记成放错字，与 decide（score_rev 6）口径不一致。`group_score.anchored_inputs` 对 canon_flip 且 decide 判放对／拦住·首选对的格，产物字改记为金标字；日曰、己已巳等 FOLD 同字没有 canon_flip，不改写。decide-groups `score_rev` 5→6（殿本 n=171：wrong_admit 1→0，其余不变；不可与旧值直比，需重标基线）。测试 `tests/eval/test_group_anchored_canon.py`。

## [0.12.8] - 2026-12-21

- 本版从 v0.12.7 只带不改产物的几笔：89693959 glyph_candidate 登记页级并行（core/parallel.py，三国志 14 共 87 页串行与 4 进程产物逐页同，260→66 s）；9d4df082 字形库嵌入按行缓存（与整库现算逐位相同，用户 12-21 同意性能提升）、9b689cde 候选字前置检查认 emb_pack、482c1d97 指纹覆盖守卫与登记表搬回 cv、0edbbc6d／83c4f9b0 切笔护栏登记。指纹对 v0.12.7 0 步变。

## [0.12.7] - 2026-12-21

- PATCH（CV2 12-21，字貫用）：`column_trace.grid_snap_gap`（缺省关＝None，不进参数 dump）——网格列内部切线挪到 ±reach 列距内最空的缝；另把 `column_span`／`seam_rows` 拆到 `impl/free/free_span.py`，line_ocr 改依赖它，以后改 free_cells.py 不再让 OCR 过期。
- 指纹：对 v0.12.6 0 步变。line_ocr／column_trace／cell_cut／free_to_cells 已登 code_equiv（CV2 字貫册10 真 PaddleOCR 10 页逐字节同，CV4 复核）；ColumnTraceParams 缺省 params_hash 仍为 3a3d97d3。书层写 `params.column_trace.grid_snap_gap: 0.2` 才生效（开了的册 column_trace 起过期）。

## [0.12.6] - 2026-12-21

- PATCH（CV4 12-21，字貫册3 单横错放，GUJI-792；**缺省开、不分书；指纹变更：char_decide 起过期**，出过 v0.1 的册不重跑）：`seed_admit.flat_bar_veto`（缺省 true，缺省不进 dump，关写 false）扁条闸——放行字是 一二三丁、非人裁、字框像框线残段（框高 <0.10×本侧中位数 thin／本侧列端且 <0.15× lane_end／框宽 <0.6× narrow／宽高比 >9 long_bar，全是相对比值，本侧不足 4 格不判）→ 退回待审，doubt `seg_defect`＋`flat_bar`（待审原因 S04，细分 frame_residue）。回放：字貫 419 格 AI 判读拦坏格 147/206、误拦真字 1/201；殿本／汉书／全唐文／史記／三国志／后汉书放行的 7,301 格一二三丁拦 29（0.40%，误拦上界）。见 `doc/4-定字/扁条闸.md`。
- PATCH（CV4 12-21，字貫册3 单横错放，GUJI-792；**指纹变更：char_decide 起过期**，code_equiv 待登）：**AI 判「不对」否决读口**。`confirm v=not_a_char level=ai`（actor=model，shape＝被否字）不再被忽略：`lookup.human_chars(ai_veto=…)` 记下同格最新的 AI 否决（过绑定表；人裁钉／人跳过／人判无字在先的不理，之后的钉／人裁盖过它），`seed_admit._ai_veto_pass`（在人跳过闸之后）把机器放行的格退回待审、doubt `vision_flag`（待审原因 X02）＋`ai_not_a_char`，`evidence.ai_not_a_char` 挂事件／被否字／理由。不当人裁、不进排除名单；无此类事件时产物逐字节不变。manager 须让 crop_exclude／gold_add／glyphdb_admit 撤票跳过 level≠human 的 not_a_char。见 `doc/4-定字/AI否决读口.md`。
- 本版从 v0.12.5 带这两笔（5a99c6ef AI 否决读口、328413d2 扁条闸 seed_admit.flat_bar_veto）。扁条闸按 11-30 开关缺省规矩缺省开：字貫（自由版式）419 格回放＋殿本／汉书／全唐文／史記／三国志／后汉书（刻本 grid）7,301 格回放，误拦上界 0.40%；个别书在书层写 flat_bar_veto: false 关。AI 否决读口在没有 AI not_a_char 事件时产物不变，配 manager ≥0.8.50（撤票跳过 level≠human）。
- 指纹变更：char_decide 起过期（char_decide、cell_state、group_decision），出过 v0.1 的册不重跑。

## [0.12.5] - 2026-12-21

- PATCH（用户 12-21 令：每个修复对所有书生效；CV4，全上古文 024 整理本全简体）：**整理本简体→繁体统一处理**（新 `utils/ref_script.py`，**缺省关**〔12-23 改：用户 12-22 14:48 定不区分简繁、按形近字组，先转繁再当证据与之相反；要开写 `references[].script: auto`〕）。凡按册配置 `references[].file` 取整理本的地方（align_ref、证人 `report.witness`、`page_map_ref_file` 逐列文本、补缺本）统一走 `reference_path()`：整理本汉字里「真简体字」（`config/dicts/ref_s2t.tsv`，2471 字，`scripts/gen_ref_s2t.py` 由 OpenCC 单字表去掉繁体里本来就是正字的字〔于后丑咸占叶…〕生成）占比 ≥2.5% 才整本按表 1:1 转繁（长度、偏移不变），转后副本放临时目录、不写语料库；不够就原路径原样返回——**简体占比低的整理本路径、内容、指纹全不变**。实测 165 份整理本仅全上古文 023（3.3%）／024（23.5%）／081（4.3%）／096（6.3%）超阈，其余 ≤1.43%。024 p30–90 对位覆盖 76.9→92.0%、放行 64.4→82.5%、放行字里简体 1322→55。逃生口：环境变量 `GUJI_REF_SCRIPT=off`，或 `references[]` 条目写 `script: off`（不转）／`script: trad`（强制转）。**指纹变更：简体占比超阈的册 align_ref 起过期**（语料指纹随转繁副本变，本就该重算）；其余册 align_ref／row_segment／char_decide 模块变动已登 code_equiv（024 繁体本 align_ref 10 页、char_decide 5 页逐字节同）。测试 tests/utils/test_ref_script.py。全上古文册不必再手工转繁整理本。
- 本版只从 v0.12.4 带转繁这一笔（b4c5c261）；align_ref 对 v0.12.4 逐字节等价已登 code_equiv（CV4，024 繁体本 10 页），简体占比不超阈的书指纹 0 变。**全上古文 024 等册重跑后新放行的约 3200 格没有验收，口径等用户定，落册（land）前先别落。**

## [0.12.4] - 2026-12-21

- PATCH（CV2 12-21，字貫册10 盲标验收用，ZG 要）：`cell_cut.em_ac`（缺省关）小注字距用行墨量自相关估，不用墨宽×1.08；`cell_cut.seam_vr`（缺省关）中缝很空又很高的「大字区」当两线小注块、不当大字头。册10 盲标 80 列：em_ac 并格 49→22／48→37；seam_vr 假字头列 12→3、小注漏格 60→17／73→41，代价 4 个真字头区误拒。缺省关时产物逐字节不变。
- 指纹变更：free 版式 line_ocr 起过期（line_ocr 的 code_deps 含 impl.free.free_cells，跟着变；cell_cut 参数类加字段；产物在缺省关时不变，未登 code_equiv）。grid 版式不经这几步，不受影响。
- 只从 v0.12.3 带这两笔（22b70df6、39aae0b3）；dev 上缺省开那批、AI 否决读口、转繁、lib_emb_cache 未带，另发。

## [0.12.3] - 2026-12-21

- PATCH（汉书01线 12-21，1738fee7；只改筛查口径、不进指纹、产物逐字节不变）：`eval/seg_screen_run` 的 block_tall（字块过高）不再查带 `cover_tpl` 旗的列（卷首页题列，P0-D cover_tpl_dp），免得 seg_gate 把字形本来相连的题列当「回退 1 列」拦住整册落册（汉书06 P1 试点 #30080）。
- 只从 v0.12.2 带这一笔；dev 上缺省开那批（edge_half_col、col_kind_relax、bottom_bar_reslope、border_detect 九开关、edge_noref、flat_bar_veto、转繁）、AI 否决读口、lib_emb_cache 未带，等 P1 后另发。

## [0.12.2] - 2026-12-21

- cell_cut.flat_keep（CV2 c1976ba7，缺省空＝产物逐字节不变）：按格人定被标线的格不是线（取消 flat）或仍当线（drop，rule_seg=-2，flat_blank 下配好再丢）；free_to_cells 认 rule_seg=-2。字貫手钉 9 格用。
- 指纹变更：cell_cut、free_to_cells 起过期（参数类加字段；缺省空时产物不变，刻本链产物不变，不登 code_equiv）。
- 只从 v0.12.1 带这一笔；dev 上 edge_half_col／col_kind_relax／bottom_bar_reslope／border_detect 九开关缺省开、edge_noref、lib_emb_cache、AI 否决读口、flat_bar_veto 等未带，另发。

## [0.12.1] - 2026-12-21

- PATCH：补登 code_equiv（seg.patch_line / cell_shrink、row_segment 对 v0.11.42 逐字节等价），避免未用新开关的书被判 cell_shrink/row_segment 过期。无算法改动。

## [0.12.0] - 2026-12-21

> 发版说明（WYG 复盘线，P0 前移修复收口；从 dev 6cd1e858 切，用户 12-20 令 P0/P1 全开；配底库 b42、manager ≥0.8.47）。
> - **指纹变更：row_segment、cell_shrink 起过期（check_fp_change v0.11.42→HEAD：row_segment、cell_shrink 两步；column_warp、seed_admit 五模块的改动已登 code_equiv 等价）**，来源见下面各条；全部新开关缺省关，缺省关的册产物逐字节同，已用真页登 code_equiv（P0验证记录.md 逐项）。唯一例外：`patch_line_erase.keep_ring` 缺省开，只对开着 patch_line_erase 的册有变（汉书 47:54 一格），按真变化。
> - 要生效的开关由配置组 wenyuange@25 打开：column_warp.head_extend 360、row_segment.end_ink_absorb、row_segment.cover_tpl_dp、char_decide.symbol_coord_dup。
> - 未带 dev 上 d85ddd1a（edge_half_col 缺省开）、1d3a05b3（col_kind_relax／bottom_bar_reslope 缺省开）：这两项会改所有书的缺省产物，归 CV0 另发版。


- MINOR（12-21，WYG 汉书02线 P0-K）：`char_decide(seed_admit).symbol_coord_dup`（缺省关，不进 dump）——符号通道（`symbol_ref_blank`／`symbol_shape`）把「无锚定对位字、坐标兜底字非空、且这个字恰是同列同行（同 sub）相邻格（±1）的锚定对位字」的格当空格位。起因：汉书 36–53 约 708 格 ○ 圈号（库首位 ○ cov 0.98–0.99）进 `ref_final_diff` 待审——整理本不录 ○，锚定对位对 ○ 无字（插入位），坐标兜底顺着往后数、借了下一格的字（「○宋祁曰」里 ○ 的坐标字是「宋」，下一格「宋」锚定对位就是「宋」），`symbol_ref_blank` 要求坐标位是空格、`symbol_shape` 遇整理本此位是别的字一律不碰，两条都不认。**不是 patch_line_erase 造成**（P0验证记录 P0-A）。45 册 130 个「宋」坐标字全是相邻锚定字的重复（01–35 每册 0–7 个：校语「宋祁」在列传才密）。实现 `_coord_dup_as_blank`（只改给符号通道看的坐标表）、参数 `symbol_coord_dup`、开关登记表一行；测试 `tests/decide/test_symbol_coord_dup.py`（5 条）。本机真页（汉书 45 册 p3/98/101/131，开／关同代码 A/B）：12 个目标格＋45:3:5:20b 共 13 格由待审变放行 ○（通道 symbol_ref_blank），四页其余格逐格不变。**指纹变更：char_decide 起过期（只对开了该开关的书；关着逐字节同，code_equiv 见下）**；组层 @25 开，随 P1 整册重放。
- `row_segment.cover_tpl_dp`（缺省关，WYG P0-D，2026-12-21，三国志线）：**卷首页题列字形模板 DP 入步**。卷首叶（参校本某列整列以「欽定四庫全書」开头；`cover_tpl_head` 可改）前 `cover_tpl_cols`（4）列，在「压着印框」或「格网切格数≠参校字数／格高越出 0.5–1.6em」时，按参校字串在字形库（`roster_glyph_db` 刻例）里取模板，在列 y 轴上做 DP（窗数＝字数，`impl/wenben/tpl_dp`），落成整列格（列旗 `cover_tpl`，人钉照旧优先）。页型自动认，不再手工 `seg pin --ys`。守卫写进代码：格网切对且无印泥的列不动；DP 窗内墨跨度/字数 >1.3em 的稀疏列不用；平均窗代价 ≤0.85、单字 ≤0.95；邻列字串在本列墨上对得更好（低 0.03 以上）＝参校本错一列；格网切的格在同一把尺子上代价不比 DP 高 0.05 以上就不动（干净页如 14:55 格网已紧，DP 只会把格铺满），不用（整页错一列页，如三国志 18:29）；首尾格高夹到 1.4em（防 TALL）。参数 `cover_tpl_*`（全缺省值不进参数 dump）；开着时 `roster_glyph_db`／指纹自动填。**指纹变更：row_segment 起过期**（改了 row_segment 模块源码；缺省关的册产物逐字节同，但未跑 code_equiv——要真页数据，随统一整册重放前的发版一并登记。开着 `cover_tpl_dp` 时 `cover_tpl_rev`（tpl_dp.REV）进参数 dump，tpl_dp 不进 code_deps——keben 步 code_deps 不许含 impl.wenben）。**后补守卫（REV 3，后汉书线回验 138 页 520 列后）**：空窗闸（窗内笔画块墨量 <0.02em² 的窗＝DP 落空白处，不用）与两端残字闸（≥8 字列首窗之上/末窗之下仍有笔画墨占比 >`cover_tpl_max_out`=0.25，不用，防漏掉列首/列尾字，如 21:159:4、20:63:3）。三国志 88 列回归：用 64、其余格网保留。测试 tests/impl/test_tpl_dp.py。**未发版，等 P0 全部合进 dev 后一次切版**。回归：三国志 24 页卷首页，数字见 ai-team `P0验证记录.md`。

- `cell_shrink.patch_line_erase.keep_ring`（缺省开，WYG 12-20 复盘 P0-1）：整块墨是个圈（○ 圈号，断成上下弧也算；外接框近圆、墨 ≥80% 在椭圆环带、圈心空）就一点不擦。起因：汉书 21／29／36–53 地理志 ○ 被 patch_line 当版框线抹掉上弧，参校兜底成「宋」（汉书02线实测约 700 格）。**指纹变更：cell_shrink 起过期**（seg.patch_line 是 code_dep；缺省关 patch_line_erase 的册产物逐字节同，真页 code_equiv 见句末）。参数 `keep_ring/ring_aspect/ring_band/ring_hole`，开 patch_line_erase 的册参数 dump 会多这几项。测试 tests/seg/test_patch_line.py。**未发版，等 P0 全部合进 dev 后一次切版**（避免三书页级重放混版本）。 **code_equiv 真页（汉书 12-21，对 v0.11.41）**：patch_line_erase 未开的册（10）cell_shrink 6 页逐字节同；开着的册（45 册 7 页擦过线渣的页、21 册 ○ 页、47 册 6 页）45／21 逐字节同，47 p54 一格不同（keep_ring 让该格不再被擦，`patch_line_erased` 旗少一条）→ **指纹变更：真变化（对开着 patch_line_erase 的册）**。
- MINOR（12-21，WYG 汉书02线 P0-B）：`column_warp.head_extend`（缺省关，关时不进 dump；>0 为至多上提的页图 px，建议 360）——抬头列窗口上界只在抬头框线心上开 `head_pad`(30)，两级抬头／夹注抬头的首字整个落在窗口之上，列图里没有、row_segment 切不出格（后汉书 24:11:2 整页 7 列、30:91:2／5、30:92:6，后汉书线 12-21 回归「必过」4 例）。开了：窗口上界之上、紧贴上界处有墨就一路向上量连续墨（遇版框横带停、空行超 60 行（约半个字距）停），上界提到最远墨上方 8 行；只对抬头列、只上提。实现 `seg/head_extend.py`（不进 code_deps），测试 `tests/seg/test_head_extend.py`。本机真页：后汉书 24:11 七列、30:91:2、30:91:5、30:92:6 首字全部进格；24 册其余 5 个有抬头列的页（3/7/8/12/23）上界、格数逐列不变。同时 `end_ink_absorb` 修一处假旗：列里有抬头格时不查首格上边外（那是抬头字，已是格；30:91:2 原来被打 `end_overrun:head`），`END_ABSORB_REV` 1→2。**指纹变更：column_warp 起过期（只对开了该开关的书；关着逐字节同）**；组层 @25 开，随 P1 整册重放（抬头列窗口一动，下游整页重切）。
- MINOR（12-21，WYG 汉书02线 P0-B）：`row_segment.end_ink_absorb`（缺省关，不进参数 dump；开时 dump 带 `end_ink_absorb_rev`）——列首格上边外／列尾格下边外紧邻的连续墨 e ≥ 0.4×格高且延框后格高 ≤ 1.25 个字距 → 框边外延 e+3（吸收，夹注末格 a／b 各自量，夹注上限按夹注格高）；延框会超 1.25 个字距（框外是整字＝漏格）只打列旗 `end_overrun:head|tail:<格>:<e>`，不动框。人钉列、职名列、骑线列不经此处。实现 `seg/end_absorb.py`（不进 code_deps，同 thin_strip），测试 `tests/seg/test_end_absorb.py`。判据取自汉书 30 列、后汉书 68 列、三国志 52 列手钉；汉书 20:92:5 去钉后本机重跑，吸收结果与手钉 y1 逐像素一致（2461），09:78:6、13:23:4、18:67:6 只打旗，22:188、37:55、47:73 吸收。**指纹变更：row_segment 起过期（只对开了该开关的书；关着逐字节同）**；组层 @25 开，随 P1 整册重放。**真页回归（后汉书线 12-21，68 列）**：单端截字吸收 13/13 与手钉一致；整字落在列窗口之上的列不是本开关能管的，见 `column_warp.head_extend`。

## [0.11.42] - 2026-12-21

> 发版说明（CV0）：PATCH，从 v0.11.41 切＋cherry-pick CV2 e17f54d7、e3bbe5a8。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 free_to_cells 起过期**（幼學、字貫；两项缺省关，代码改了按真变化）。刻本链 0 步变。
> - `free_to_cells.pair_best`（缺省关）：框线标记时在「配好再丢／先丢再配」里挑格位界单调、两线行重叠多的。
> - `free_to_cells.flat_blank`（缺省关）：cell_cut 标的框线不丢、留在格位里记 blank。字貫册 3/4 重切用。
> - 未带 dev 上 e85be10b（row_segment.end_ink_absorb）、a16913b2（patch_line_erase keep_ring）：刻本链 row_segment／cell_shrink 指纹变、未登 code_equiv，待作者补登后随下一版。


## [0.11.41] - 2026-12-21

> 发版说明（CV2）：PATCH，从 v0.11.40 切、只带两个纯评测提交，**指纹不变**（check_fp_change --base v0.11.40：0 步变）。起因：GM2 12-21，脉經册 1 cut-2d 整册单反复失联，改页段跑再合并。

### 新增
- 评测：cut-2d 加 `--arg pages=起-止,页`（只跑这些页的金标列，页段单用于定位执行机失联；不当基线）。GM2 12-21：脉經册 1 整册单三次失联。
- 评测：cut-2d 结果 `metrics.parts` 带原始计数；`python -m open_guji_cv.eval.benches.cut merge <页段结果目录…> --out <目录>`（`cut.merge_results`）把各页段结果合成整册结果，重算 col_exact／cell_F1／by_vol 等（只吃本版起跑的页段，页段不许重叠）。

## [0.11.40] - 2026-12-21

> 发版说明（CV0）：PATCH，从 dev 6af6bbfe 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 cell_cut 起过期**（幼學、字貫；CV2 6af6bbfe `cell_cut.end_line_w` 缺省关，代码改了按真变化）。刻本链 0 步变。
> - `cell_cut.end_line_w`（CV2，缺省关）：小注线首／尾格又宽又扁的横条＝版框顶／底线，标 rule_seg=-1 配格位后丢（字貫册 3）。
> - 形近字组登记 丙／内（康熙字典，只登记 evidence）；评测护栏 primary_drop、result.json primary.dir（已随 v0.11.39）。

## [0.11.39] - 2026-12-20

> 发版说明（CV2）：PATCH，从 v0.11.38 切、只带两个纯评测提交，**指纹不变**（check_fp_change --base v0.11.38：0 步变）。起因：SCADA 12-20 复盘第 4 项，脉經 layout line_ok_rate 0.859→0.7821 被护栏判 ok。

### 新增
- 评测护栏：`BenchSpec.primary_dir`／`primary_tol`——设了且带 `--against` 时，主指标比上版退步超过容忍度（`max(primary_tol 缺省 0.02, 1/n)`）追加护栏 `primary_drop`，越线 regressed（SCADA 复盘第 4 项：脉經 layout line_ok_rate 0.859→0.7821 曾判 ok）。已给 layout、page-survey、cut-2d、cut-gate、cut-2e-frame、cut-2e-ink 设 `min`。dataset `guards/*.yaml` 的行可省 `limit`、写 `baseline`＋`margin`（下限＝baseline−margin）。只改评测判定，不动任何 Step 产物。
- `result.json` 的 `primary` 多一个 `dir`（min／max，spec 设了才写），manager 用它判「未对照」（有 dir 且 against 为空）。

## [0.11.38] - 2026-12-20

> 发版说明（CV2）：PATCH，从 v0.11.37 切、只带一个纯评测提交，**指纹不变**（check_fp_change --base v0.11.37：0 步变）。

- **eval（纯评测）**：切字类 bench（cut-2d／cut-gate／cut-rulers／cut-alt-cover，`cut.py`／`cut_warp.py`／`cut_perturb.py`）的 pred/ws 拷贝里，只读的字形库 `glyph*.db` 也走硬链接（`linkcopy.CUT_READONLY_SUFFIXES`；row_segment 的 roster_glyph 只 SELECT 不写库）。v0.11.34 只链了原图，脉经 bench 每份 pred 仍整拷三个约 700MB 的库而 ENOSPC（GM2/MJ 12-20）。读字类 bench（read_page 等会改库）不动。CV2 2026-12-20。

## [0.11.37] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 62e958a8 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 cell_cut、free_to_cells 起过期**（幼學、字貫；CV2 62e958a8，缺省关逐字节同但代码改了，按真变化）。刻本链 0 步变。
> - `cell_cut.flat_fix` 框顶线改标 `rule_seg=-1`，`free_to_cells` 配好 a/b 格位后再丢（修 ZG 报真「一」误丢 3 格）。**v0.11.36 的 `free_to_cells.pair_by_rows` 已删**（被此取代；书层写了的话删掉那行，留着也只是被忽略）。

## [0.11.36] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 86bad3f9 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 free_to_cells 起过期**（幼學、字貫；CV2 86bad3f9 `free_to_cells.pair_by_rows` 缺省关，代码改了按真变化处理）。刻本链 0 步变。
> - `free_to_cells.pair_by_rows`（CV2，缺省关）：夹注 a/b 两线按行重叠配格位，不再按序号配（补 flat_fix 丢线后 a/b 错位）。字貫与 flat_fix 一起开。

## [0.11.35] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 942ef031 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：free 版式 cell_cut 起过期**（幼學、字貫；CV2 942ef031 `cell_cut.flat_fix` 缺省关，代码改了按真变化处理）。刻本链 0 步变。
> - `cell_cut.flat_fix`（CV2，缺省关）：小注线上紧贴字顶的细横条（书名框顶边线）丢弃，被拆笔画的扁格（「三」拆成「一＋二」）并格。字貫升钉后写 `params.cell_cut: {flat_fix: true}` 重切。
> - `border_detect.bottom_bar_reslope`（CV1，缺省关，全上古文 005:30／001:123／009:24）：下框按粗条上沿重拟倾角；指纹不变。
> - 另：页缘半列诊断脚本、rerun_prep.sh 支持非 root 执行机。

## [0.11.34] - 2026-12-20

> 发版说明（CV2）：PATCH，从 v0.11.33 切、只带 bench 拷贝硬链接这一个提交（dev 上其余未发版改动不带）。纯评测改动，**指纹不变**（check_fp_change --base v0.11.33 应 0 步变）。

- **eval（纯评测，PATCH，指纹不变）**：bench 拷冻结工作区／借库改硬链接优先（新 `eval/linkcopy.py`：原图按后缀、`.borrowed` 全部走 `os.link`，跨盘或不支持退回 copy2；products 等会被管线重写的文件仍实拷）。修脉经 bench 在执行机 ENOSPC（pred/ws 整份拷含 data_full、借库 .borrowed 一次十几到二十 GB；GM2/MJ 12-20）。涉及 cut-2d／cut-rulers 等共用的 `cut.py`、`cut_warp.py`、`cut_perturb.py`、`cut_vol.py`、`read_vol.py`、`read_page.py` 与 `cut_bench.freeze/…` 拷原图。CV2 2026-12-20。

## [0.11.33] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 197f5dab 切。配底库 b42、manager ≥0.8.23（KX fill_second_opinion 配 manager dev b4b2dc0，随下个 manager 版）。
> - **指纹变更：column_geometry 起过期**（CV1 082f28c9 col_kind 窄边严路，真变化无开关；只影响开 col_kind_guess 的册、只会少认版心列）。
> - **指纹变更：free 版式 column_trace 起过期**（幼學、字貫；CV2 69a55f1a、197f5dab grid_fixed_tol 只字貫开；总管定按真变化，不登 code_equiv）。
> - align_ref.fill_second_opinion（KX，GUJI-797，缺省关，已登 code_equiv）。

- PATCH（12-20，KX 康熙字典第 3 册，GUJI-797；**指纹变更：无**（缺省关时产物逐字节同，align_ref／align_ref_fill 已登 code_equiv，03 册 8 页））：新参数 `align_ref.fill_second_opinion`（缺省关、不进参数 dump，须 `page_fill: 3`）——主参校本有字的格，`use: fill` 补缺本读法字面不同就写进 `PageAlignRef.ref_fill` 当点校候选（`align_ref_fill.second_opinion`）；不动 `chars`／`coord`／`ref_hint`／`cell_ref_kind`，放行集合不变。见 `doc/开关登记表.md`；测试 `tests/decide/test_align_ref_fill.py`（6 条）。

- PATCH（新开关 `border_detect.bottom_bar_reslope`，缺省关、不进 dump；CV1 12-20）：下框落在几十 px 厚的粗黑条上时联合搜索倾角几乎不定（±0.03 内峰值只差 1%），半高宽评分取到极端倾角，线一头切进条里，条落进列内成末格（全上古文 005:30：slope 0.031，真条约 0.0125）。开了就沿线 ±160px 取「条上沿」按竖条拟 Theil-Sen 直线，倾角差 ≥0.008，或倾角没差但线落在条里（比条上沿低 ≥12px，001:123 线在 65px 条中腰）才换；线截距取内点条沿里最靠上的一条（条沿弯时不压进条、也不比最近的沿高出弯曲量以外，009:24 中位截距在边列比条沿高 52px，改后 13px）。005 全册 164 页开后 43 页下框有变（多为 double→single，p30 改成 slope 0.0125/y 5830），**只有 005:30 看过图，整册开前请 SGW 抽查**。关着产物不变：010 册 180 页逐页一致，已登 code_equiv（steps.border_detect、impl.keben.border）。
## [0.11.32] - 2026-12-20

> 发版说明（CV0）：PATCH，从 dev 0a961e35 切。配底库 b42、manager ≥0.8.23。
> - **指纹变更：column_geometry 起过期**（CV1 定：col_kind_relax 在 v0.11.18–31 正式版写死开，现缺省关，认真变化；align_ref 指纹另变（fuzzy_replace 缺省关）也在其下游，一并算过期）。border_detect 已登 code_equiv 不变。
> - **指纹变更：free 版式 cell_cut 起过期**（CV2 298ace57 free/mixed 大字头拼字候选等，只影响幼學、字貫；总管定按真变化，不登 code_equiv）。
> - 需要保留版心放宽的页，各书用 `page_switches`（step: column_geometry, set {col_kind_relax: true}）按页重开：新唐书12 p33/147/161/169/179（CV1 12-20 按工作区配置逐页实测 185 页；原「约 11 页」清单是裸册配置结果、作废）；三国志03 p135/151/167/197、汉书13:60 为裸册配置结果、**未复核**。组层不写该开关。
> - 修全上古文（SGW）密墨本 94 列整列误杀；另带 edge_half_first（三国志 T5）、align_ref.fuzzy_replace（KX）、frame_detect 人钉列找框（#2832）、row_segment 压印题名列路由（汉书 p2）、seg.ring_read（#2828 已随 v0.11.30）、夹注并排两小字判据、形近字组（康熙 13 对、冇有）等。

- PATCH（CV1 12-20）：`seg/col_kind` 窄边严路在 0.80–0.85 倍档（c60fd4b 放宽出来的）要再比同页正文列中位高 ≥0.25（`FISHTAIL_MARGIN_MID`）才认版心，全上古文 011:110 col1（0.846 倍、卷题大字笔画峰 0.99、正文中位 0.80）不再误判；汉书12:37（0.80 倍真版心）复验仍认。≤0.80 倍窄边与其余档不变。**指纹变更：col_kind_guess 开着的册 column_geometry 起过期（只会少认 0.80–0.85 档里峰差不足的列）。**
- PATCH（新参数 `column_geometry.col_kind_relax`，缺省关、不进参数 dump，缺省产物同 c60fd4b；CV1 12-20，修 0900de28 在全上古文密墨本误杀正文列）：12-16 的版心兜底两路放宽（窄边鱼尾 ≥0.72 且高 0.20、整宽贴边列峰 ≥0.93 且高 0.25）在密墨本里贴边正文列峰也 0.9–1.0，SGW 007 等 94 列整列 cells=0（007:145:13 是真正文列）。现改为 `col_kind_relax` 开关（缺省关，列线与 col_kind 回到 c60fd4b 行为），**文渊阁套书缺省写开**（新唐书 12 约 11 页窄边、三国志 03 共 4 页整宽版心，汉书 0 误报）；放宽路量峰前先抹掉贯通粗竖条（`fishtail_peak(debar=0.5)`）。split 0.75／版心窄边 0.85 倍（c60fd4b）不变。007 的 14 个误杀样例页缺省复验全回基线。**指纹变更：column_geometry 代码哈希变、产物对 0900de28 之后重跑的册有变，对 c60fd4b 逐字节同；开关写开的册 column_geometry 起过期。**
  - **更正（CV1 12-20，按 CV0）**：套书/组层不写 `col_kind_relax`（组层一开 22 本书整册从 column_geometry 过期）；受益页（新唐书12 约11页、三国志03 4页、汉书13:60）用 `page_switches`（step: column_geometry, set {col_kind_relax: true}）按页开。v0.11.18–31 正式版里放宽写死开，本条走 (a)：认真变化，**指纹变更：column_geometry 起过期**，受影响页按 page_switches 开回 relax 与 main 对齐，不登 code_equiv。

- PATCH（12-19，WYG 三国志线 T5「页缘半列」；**指纹变更：无**（缺省关时产物逐字节同，CV0 後漢書 31 九页登 code_equiv））：`border_detect` 新开关 `edge_half_first`（缺省关，不进参数 dump，按页开用 `page_switches` step=border_detect）与 `impl/keben/crop_fix.fix_edge_half_first`——页图右缘把首列裁成半列、探出的 `expected_cols` 列实为「整列＋版心侧一条」时，在页图右边补一条线、版心侧末列标 `kind=banxin`，首列得到格网、整页列与整理本行对齐（三国志 12:47、13:179 一类「整页错一列」页，此前只能靠 `row_offset` 挪整理本行，首列半列仍无格）。判据：线数恰为 expected_cols+1、其余列宽匀、首线离页图右边 0.55–1.0 倍列距且余白条有字墨（去掉占条高 ≥45% 的粗外框竖线后墨占比 ≥3%）、末列宽 0.7–1.35 倍列距；不符逐位不变。⚠️ 版心在页图右侧的页，余白条里是版心字、形态相同，几何分不开——只能按页开（用 `align_ref` coord_note「整页错一列」清单与几何判据取交集，看叠框图确认）。测试 `tests/impl/test_crop_fix.py`（4 条）。
- PATCH（12-19，KX 康熙字典第 4 册 ref_gap，缺省关、关时产物逐字节不变；新开关缺省关按惯例走 PATCH）：`align_ref.fuzzy_replace`——difflib 缺口区内按格候选／异体／形近字组逐字再配（新模块 `steps/align_ref_fuzzy.py`，`code_deps` 登记），参校字在本格候选里的进 `chars`（`src=fuzzy`），其余只记 `ref_hint`；见 `doc/开关登记表.md`。

- PATCH（12-19，后汉书线 T3，不进指纹：新增纯函数模块、不接任何 Step）：新增 `seg/jiazhu_pair.py`——夹注与大字交界「大字格里其实是并排两小字」的几何判据 R1（`pair_in_cell`／`candidates_in_column`，只当候选，左右结构大字会误报，须看叠框图再 `guji seg pin --kind 槽=jiazhu` 钉）；测试 `tests/seg/test_jiazhu_pair.py`（7 条）。后汉书 32 册扫出 24 候选、21 真错，已钉。

- PATCH（删过渡件，不进指纹；清理 B7 收尾，CV0 2026-12-18，GM2 查过执行机脚本、各书仓、book-text、网站、guji-agent 都不再引用旧路径）：删 `scripts/zhengli/` 转发壳（12-04 搬 guji-manager `tools/zhengli/` 时留的，约定两周后删）；`feedback/pending_cells.py` 模块 docstring 与 scripts／tests README、module_map 改指 manager 路径。manager swap 回退 cv 路径的那段由 GM2 在 guji-manager dev 393feac 去掉。
- PATCH（12-18，CV2，汉书 p2 20 字注行「唐正議大夫行…顔師古注」错相；**指纹变更：row_segment 起过期，缺省关时产物逐字节同，code_equiv 已登记**）：`row_segment._header_columns`——`roster_title_dp` 开着、没写 `roster_seal_despeckle` 时，压在印泥区里的题名列不再一刀切踢出 roster 路由（印泥 stain 框盖满整页，汉书 13/11/21/02 的注行每列都算「压印」，只能走格网切成 18/19 格错相）：整理本字数已知、格网切出的格数≠字数的压印列，按去印点 k=3 试切（`_sealed_title_trial`；去印点后的格数／格高／印边残点闸照旧，不过就退回格网）；格数本来＝字数的列不动。无新开关，按列型识别。汉书 p2 五册：21/02/11 注行 18–19→20 格，seg_defect 2→0／2→0／1→0。

## [0.11.31] - 2026-12-20

> 发版说明（KX）：PATCH，从 v0.11.30 cherry-pick #2832（118a89c）一项，不带 dev 上别的提交。**指纹：对 v0.11.30 0 步变**，各书不用重跑；`cell_shrink.frame_detect` 新增 `manual_cols`／`recall`／`geometry` 三个开关缺省关。

- PATCH（12-20，KX 康熙字典第 4 册书名框漏检与校对页框线；**指纹变更：无**——三个新开关缺省关、关时不进 dump、产物逐字节同，code_equiv 已登记（04 的 5 页逐字节同 origin/dev））：`cell_shrink.frame_detect` 新增三个开关——①`manual_cols`：人钉列（`manual_cells`，走 `_roster_crops`）以前完全绕开整列找框（04 约 35 列，框线残留、伤字），开了也过整列找框抹线（框外格不动，只对框内格抹，框首框尾跑兜底）；②`recall`：二遍放宽中缝判据（`recall_mid_cov` 0.8／`recall_mid_cov_loose` 0.7／`recall_loose_other_cov` 0.75）补找细淡、虚线框，只收与首遍框不重叠的，只增不减，新增的框 `Frame.weak=True`、`in_frame["weak"]=True`（误报率比首遍高，标注层不收）；③`geometry`：`in_frame` 带框几何——书名框 `poly`（八角 8 点，页面右上原点）、圈 `circ`＝[圆心x, 圆心y, 半径]，供 manager 写进 cord `cells[].fr`、校对页抹框线。第 4 册整册 A/B（manual_cols＋recall）：框内格 8872→9680（+808，抽看约 8 成是真框、其余是不影响字块的误标）、无减少。文档：`doc/开关登记表.md`。

## [0.11.30] - 2026-12-18

> 发版说明（KX）：PATCH，从 v0.11.29 cherry-pick #2828（3efe9381）一项，不带 dev 上别的提交。**指纹：对 v0.11.29 0 步变**，各书不用重跑；`cell_shrink.frame_detect.ring_read` 缺省关。第 3 册书层升钉到本版后写 `params.cell_shrink.frame_detect: {ring_read: true}` 再重跑有圈的页（叠写圈导成 char v0.8 叠格 .1/.2，配 manager ≥ #2285）。

- PATCH（12-18，KX，康熙字典殿本字头圈里的数字、叠写十一…十九被认成 士／亯／𠙐；**指纹变更：无**——`cell_shrink.frame_detect.ring_read` 缺省关、关时不进 dump，第 3 册 8 页 cell_shrink 与 dev 逐字节同，code_equiv 已登记）：新增 `seg.ring_read`（圈内封闭词表读字，含「十」压个位数的叠写；模板 `seg/ring_templates.npz`、生成脚本 `scripts/build_ring_templates.py`）与开关 `frame_detect.ring_read`，圈格 `in_frame["ring"]` 记 {text, value, score, margin, alts, split（叠写时上下字分界占块高比例）}；配 guji-format#40（叠格 `.1/.2`、annotation 层）。第 3 册 112 圈读出 110，叠写 12 个中 2 个八／九读反（真值在备选）。

## [0.11.29] - 2026-12-17

> 发版说明（CV0）：PATCH，从 dev 2df572ba 切。配底库 b42、manager ≥0.8.23。
> - **指纹：对 v0.11.28 0 步变**，各书不用重跑；要用 row_offset 的册（汉书23 p5/p6/p7）在钉位表填 row_offset 后从 row_segment 重跑该页。
> - 页钉位 `row_offset`（GM1，汉书23）；row_segment 高／矮格否决「不更坏」守卫（CV2，缺省关，批 D 三国志回退）；near_groups v2 收全唐文 8 对异体区分（QTW：疎踈、節莭改 variant，眾衆入 shape_pairs；near_groups 不进指纹，用新区分对要 --force 从 char_decide 重跑）。

- PATCH（12-17，CV2，GUJI-792 批 D 三国志 06/11 轮检回退；**指纹变更：无**——只在 `tall_cell_veto`／`short_cell_veto` 开时变，缺省关逐字节同，已登 code_equiv）：`row_segment` 高格／矮格否决换成无先验格网时，若中选格网最高格不到 2 格距（多半只是末格多吞了下版框黑条，不是吞了整字），要求无先验格网的劈字＋坏格、穿字不多于原格网才换；≥2 格距（汉书13:33:2 末格 2.8）照旧换。三国志 11 页 46:7（原多切 2 格劈字、3 处穿字）、35:1、61:7 及 06 页 104:8、131:6 回到基线；11:46:6 仍换。另：06 p9／p2／p130 是书衣卷题页，`period_frame_check` 把它们硬切成 21 格，属页型（cover）问题，不进开关表。

- PATCH（12-17，GM1，规划线「汉书23 p5/p6/p7 识别列与整理本半叶错行」）：页钉位表 `page_pins.jsonl` 每行新增可选整数 `row_offset`（缺省 0，正负行）：本页第 c 列对整理本「半叶头后第 c−1+row_offset 行」，行区间整体挪、可跨邻半叶。`align_ref` 的现役对位窗口起点、坐标对位 `_pin_map`、`page_fill` 半叶区间、逐列无格位自动配页（`row_segment_coltext.shifted_lines`）都认；daizhige 版 `pins` 档（`build_from_pins`）与离线脚本 `scripts/shiji_dzg_layout.py` 同按「列号＋offset」跨半叶／记录取列（`shifted_pin_rows`）。汉书23 p5/p6/p7 用真包实测应填 +1／+1／+1（p6 页首空列，偏 2 行要填 1；对位映射 7/7、6/6 列相似度正常）。无 `row_offset` 的钉位逐字节同。**指纹变更：无**（align_ref／align_ref_fill 由 GM1 汉书23 40 页、row_segment_pagemap 由 CV0 後漢書 31 九页登 code_equiv，逐字节同）。

## [0.11.28] - 2026-12-17

> 发版说明（CV2）：PATCH，从 v0.11.27 切 dev 头（9d6fff21）。含批 D 的两项缺省关 row_segment 开关：`period_frame_check`（页周期×格数对账，建议 0.2）、`short_cell_veto`（矮格硬否决，建议 0.6），按页开靠页级开关表（逐册表见 ai-team domain/CV/A22/列尾版框带-GUJI-792-1215/批D页级开关表-1217/）。**指纹变更：无**（`check_fp_change --base v0.11.27`：0 步变，两键缺省关、不进 dump，产物逐字节同，已登 code_equiv）。不含：夹注缝落字 `jiazhu_seam_snap`（v0.11.29）。

- PATCH（12-17，CV2，批 B 格高①）：`row_segment.period_frame_check`（相对差，缺省 0＝关，建议 0.2，不进参数 dump、产物逐字节不变）：本页各列「版框高÷n_body_slots」的中位数与页周期差超过它、且各列该值一致（极差 <10%）时，页周期改用中位数（汉书13 p89 稀疏页周期锁 70、实 121.8）。指纹：row_segment 变，待 code_equiv。

- PATCH（12-17，CV2，批 B 格高②下界）：`row_segment.short_cell_veto`（格距倍数，缺省 0＝关，建议 0.6，不进参数 dump、产物逐字节不变）：中选格网里有列内（非首尾）正文大字格矮过它×格距、而无先验格网矮格更少时改取无先验格网（与 `tall_cell_veto` 同一处）。汉书13 p2 c4 验过（3.05 倍高格＋0.55 矮格 → 正常）。指纹：row_segment 变，待 code_equiv。

## [0.11.27] - 2026-12-17

> 发版说明（CV2）：PATCH，从 v0.11.26 切 dev 头（60b79c82）。批 D 的真改产物项全部缺省关：`row_segment.tall_cell_veto`、`cut_gate.ring_flag_min`／`cells_ring`（夹注线），按页开靠页级开关表。CV4 的 `decide_gate`（不变量检测缺省关、依赖锚）、`char_decide` 等价登记（以 v0.11.25 为基线）、KX 的 `align_ref.page_fill: 3`（缺省关）、`seed_admit.symbol_shape_gap`（缺省关）、CV4 影子闸缺依赖不再静默弃权（7926f892）同随本版。**指纹变更：decide_gate 对 v0.11.24–26 过期，对 v0.11.23 不过期；其余步对 v0.11.26 指纹不变**（以 `check_fp_change --base v0.11.26` 为准）。不含：short_cell_veto、period_frame_check、夹注缝落字（后续 PATCH）。
>
> **环境要求（CV4）**：7926f892 之后影子闸缺依赖（pandas）会直接报错拒跑、不再静默弃权；各云端会话和执行机的 venv 都要装 `.[shadow]`（pandas、scikit-learn==1.9.1）。
>
> 核对（CV2）：row_segment 在汉书35 10 页对 v0.11.26 逐字节相同；row_segment、column_gate 的规范指纹回到 v0.11.23 的值（v0.11.26 因 layout_off 页型、juanshou 软参数未登 code_equiv 而与之不同，本版补登），decide_gate 回到 v0.11.23 的 c2089c9a。

- PATCH（12-17，CV4，MJ 查出脉经第 2 册 12:6:11 并→井 错放的真因；**指纹变更：无**——`shadow/gate`、`preflight` 不在任何步骤的 code_deps，依赖齐全的机器产物逐字节不变）：影子闸缺依赖不再静默弃权。此前 `ShadowGate.judge`／`promote_judge` 把任何异常都当「单格信号异常→弃权」，本机没装 `.[shadow]`（缺 pandas）时 `scores` 抛 ModuleNotFoundError，整册每格都 `abstain:error`，`shadow_veto` 形同没开、产物里看不出来（脉经 2 的 seg1217、hum48 两轮都没跑影子，12:6:11 井 context 放行、20:6:18b／23:1:14a 通道变了）。现在 `ImportError` 直接抛（该页 char_decide 失败、报出来），其余异常照旧弃权；`preflight` 的 shadow_veto 依赖检查补上 pandas（原只查 joblib／sklearn，起跑前就拒）。测试 `tests/decide/test_shadow_gate.py::test_missing_dependency_raises_not_abstains`。

- PATCH（12-17，CV4，CV0 提：362e99ab3 补 cellkey 依赖让 decide_gate 指纹 c2089c9a→002de39c、没登记；**指纹变更：无**）：`decide_gate` 在汉书册 35 的 27 页上对 v0.11.23 逐字节同（`scripts/code_equiv.py check --gate decide_gate`），登记 `gates.decide_gate`／`utils.cellkey` 两条 ENTRIES，并在 `SPLITS` 以 decide_gate 自己为锚登「新加 code_dep utils.cellkey＋clustering.seeding」，decide_gate 指纹回到 v0.11.23 的 c2089c9a。之后这几块任一真改了照常过期。
- PATCH（12-17，CV4，QTW 全唐文 063 job 预检报「char_decide: 与 seed_admit: 同时写了」；**指纹变更：无**，只改覆盖叠加的读法）：`merge_override_env`（`--override` 叠在已有 `GUJI_BOOK_OVERRIDE` 上）两边用的收尾步键名不同（一边 `seed_admit`、一边 `char_decide`）时先各自并成 `char_decide` 再叠（同名不动），原先一边旧键、一边新键会叠出同一层两个键。同一边自己两个键都写仍报错。测试 `tests/core/test_override_admit_key_fold.py`。
- PATCH（12-17，KX 康熙字典第 3 册，用户令「圆圈统一处理」；**指纹变更：无**——`seed_admit.symbol_shape_gap` 缺省关、关时不进参数 dump、产物逐字节不变，开着的册 char_decide 起过期）：`symbol_shape_gap`（书级，缺省 False）：`symbol_shape` 再放宽到「参校位无字（无对位条目或空格位）」——不再要求格往符号上靠（放行字／库首位在 `symbol_shape_from`、或 5-b symbol 提示），由判形（环带、方圆、空心）独立作证，放行为 ○。起因：第 3 册 14 格清楚的圈，参校（四库抄本）此位缺、库首位是 巴／說／爲／白／向 等零散字，`symbol_shape_from` 逐字追加追不完（12-10 试过，14 格全对）。整理本此位有别的字、圈里有字（圈增／圈二）、图不是圈、人裁、occluded／excluded 照旧不放。书层写 `params.char_decide.symbol_shape_gap: true`。测试 `tests/decide/test_seed_admit_symbol_shape.py`。
- PATCH（12-17，CV4，复盘 P0-2；**指纹变更：无**，只加评测工具）：`eval/decide_bench/pack_flip.py`（`python -m open_guji_cv.eval.decide_bench.pack_flip --old … --new …`）：同一批书旧、新收尾产物逐格比，只报翻转（新放行／放行字变／丢放行／人裁变化），按「种类×新通道」分层抽样，`--max-changed`／`--max-new-admit` 超限返回 1。文档 `doc/4-定字/人口层回放.md`，测试 `tests/decide/test_pack_flip.py`。
- PATCH（12-17，CV4，复盘 P0-3「不变量扫描进 decide_gate」；**指纹变更：仅 decide_gate 自己（只检测、无 Step 读它），别的步不变**）：`decide_gate` 新增 4 项单格不变量检测（**参数 `check_invariants`，缺省关、关时不进参数 dump、产物逐字节不变**，CV0 12-17 提醒 decide_gate 指纹变会让批 D 混版，故改成缺省关，开了写进整套配置）：`review_without_reason`（flag，送审无原因码）、`provenance_inconsistent`（fail，通道与来源标记矛盾／种子被当人裁）、`simplified_strong_admit`（flag，放行字是强简体字）、`slot_key_unparseable`（flag，格号不能按 cellkey 解析）。`clustering.seeding` 补进 decide_gate 的 code_deps（manager-suite `test_step_imports_are_fingerprinted_or_explained`，cv dev fa5b5552 引入的红），decide_gate 产物本来就因新检测项过期，不登 code_equiv。不读别的产物、不改任何格、不加参数（`DecideGateParams` 不变，各册 params_hash 不变）。测试 `tests/decide/test_decide_gate.py`。
- PATCH（12-17，KX 线，康熙字典第 3 册 ref_gap；**指纹变更：无**（缺省关，`page_fill` 非 3 时行为与产物逐字节不变；`align_ref` 代码哈希变，同 `page_fill` 加入时））：`align_ref.page_fill: 3`＝补缺本文字流——册配置 `references[]` 里 `use: fill` 的补缺本（形态 text，不分行）对本页没有参校字的格按页读法补字（`align_ref_fill.fill_witness`：8-gram 锚定＋difflib 归一层；邻格门槛同 `page_fill: 2`；读法与机器字不等的还要左右紧邻两格相同；读到私用码／缺字占位不补）。等字进 `chars`（`src=page_fill:<label>`），不等的只记 `ref_hint`／`cell_ref_kind`，不进放行。KX 第 3 册本机整册重放（同代码、同库，基线 vs 开 `page_fill: 3` 配光盘版补缺本）：待审 196→170，新放 26 格全是 match_ref，看图全对，无一格变差、无改字。设计见 `doc/design/多参校本补缺字.md` 第二节。
- PATCH（12-17，CV4，合并草稿 #2714，GM4 北行日錄：库重跑放行改字 28 格错 3，髮→鬚、圍→圉、席→蓆）：`seed_admit.ref_unsure_min_cov`（书级，缺省 0＝关、关时不进参数 dump、产物逐字节不变）：`match_ref`／`ref_lib` 放行的格，库判非 same 且首位 cov 低于该值 → 不放，doubt `ref_unsure_cov`，落人审（也进 follow_ref 等补放通道的硬疑问名单）。北行推荐 0.98（全拦 3 错、误拦 4 格改送审），由 GM4 定开。**指纹变更：seed_admit（char_decide）代码哈希变，范围同 v0.11.19–22，待 code_equiv 登记**（缺省关）。测试 `tests/decide/test_seed_admit_mj_guards_1202.py`。

- PATCH（12-17，CV2，批 B 格高③）：`row_segment.tall_cell_veto`（格距倍数，缺省 0＝关，建议 1.5，不进参数 dump、产物逐字节不变）：表格先验选出的格网里有正文大字格高过它×格距、而无先验格网没有时改取无先验格网（汉书 13:33:2 表写 12 字、图上 14 字，末格吞三字高 345）。汉书13 抽 12 页只翻 33:2。指纹：row_segment 变，待 code_equiv。

## [0.11.26] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.25 切＋cherry-pick cf5cc009（CV4，`core/decision_rows` 读口：MJ 迁册名的 ~mv 行读出以专列为准，脉经 64 行／48 条人裁原先被册前缀筛掉没生效）、cf2a8f25（CV2，页型 `juanshou` 卷首题名页，`period_prior_tol_kinds` 开着时不回拉）及其前置 c1b4453b（页型 `layout_off`，值与老写法逐位相同）。**指纹：刻本链 0 步变**（column_geometry 已登 code_equiv；juanshou 是软参数、按页进指纹）；**指纹变更：column_gate（只现代链用）起过期**，未登 code_equiv。decision_rows 修复让读到的人裁变多：脉经相关册重跑 char_decide 才生效。**底库仍 b42**。

- PATCH（12-17，CV2，GM1-B 问：三国志 06/13/14 去页后剩 85 页「版式表与实际不符、关表更好」要个页型名；**指纹变更：无**（`core/page_kinds.py` 不在任何 Step 的 code_deps，翻出的 `row_segment.layout_off_pages` 值与老写法逐位相同））：`page_kinds` 新页型 `layout_off: [页号…]`（无表页，页号写法同 body／table，如 `"8-20"`），翻成 `row_segment.layout_off_pages`（展开成升序整数）；这些页纯几何切，配合组层 `row_segment.no_table_raise_guard` 一起生效。老写法 `layout_off_pages` 照旧能用、不报错。测试 `tests/core/test_banxin_cols.py`。
- PATCH（12-17，CV2，CV0 定汉书 02:2 卷首题名页；**指纹变更：无**——新页型 `juanshou` 缺省空，`column_geometry` 已登 code_equiv 对 dev 127816b0 后汉书18 12 页逐字节相同）：页型 `page_kinds.juanshou`（卷首题名页：大字题名＋撰人官衔＋正文，切法同正文）→ `column_geometry`／`column_gate.juanshou_pages`（**软参数**：不进 params_hash，`engine.period_kind_token` 在 `period_prior_tol_kinds` 开着时给点名页 `juanshou` 按页进指纹）；`period_tol_applies` 认 juanshou：写 `[body]` 时卷首页不回拉书级先验。测试 `tests/core/test_period_tol_kinds.py`。
- PATCH（12-17，CV4，脉经 2:72:11:19 人裁穀 没生效的根因；**指纹变更：无**——只改事件读口，各步产物代码哈希不变，但读到的人裁变多，脉经第 2 册 char_decide 需局部重算）：`core/decision_rows.row_to_event_dict`：`extra.migrated_from` 的行（MJ 12-16 按 u 迁册名的 `~mv` 行，脉经 64 行，其中人裁 confirm 48）只改了表的 book／cell_key 专列，信封 `_ev.target` 仍是旧册名旧格号（`02:72:11:19`），读口照信封还原，`human_chars` 的册前缀筛（`key.startswith('2:')`）把它们全部筛掉，人裁等于没读。现在迁过的行 target.book／key（及纯数字格号的 page／col／slot）以专列为准；没迁的行信封原样。测试 `tests/feedback/test_text_decision.py::test_migrated_row_uses_columns_not_envelope`。

## [0.11.25] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.24 切＋cherry-pick：d91315f9／040a68bd／5b778c06（T2 `stroke_guard_inner_ink`、T4 `short_cell_retry` 改回缺省关，真改产物的项按页由页级开关表开）、c9d0d3b6（#2823 页级开关表 `page_switches`）、`scripts/affected_pages.py` 系列（0d2f8a28／2a8f5952／3d305622／8b1f84ae）、6209b5e9（rerun_prep）、127816b0／2f4dfadc（`period_prior_tol_kinds`，缺省关）、94896aeb／b7634faf（`seed_admit.ref_simplified_veto_chars`，书级追加简体字，缺省空；MJ 脉经 万）。dev 上其余未发改动（page_fill 3、symbol_shape_gap、decide_gate 不变量、tall_cell_veto、layout_off 等）不带。
> **指纹变更**：①**column_band、row_segment 起过期**——T2/T4 改回缺省关，产物回到 v0.11.23（v0.11.23 及以前跑的册对得上已登记的 code_equiv，不过期；只有按 v0.11.24 跑过的册过期）；②**char_decide 起过期**（seed_admit_lanes 动了，缺省空逐字节同，但晉書 02 代证册钉底库 b38、在现 cv 上跑不了，没登 code_equiv；范围同 v0.11.19–24）；③**column_gate（只现代链用）**代码变、未登记，现代链册过期。**底库仍 b42**。批 D 整批重放仍等 CV2 格高三项那一版，本版不用于整批重放。

- PATCH（12-17，CV2，CV0 12-17 定「真改产物的项缺省关、按页由页级开关表打开」，GUJI-792 评论 14847）：**撤回 v0.11.24 里的两项缺省开**：`column_band.stroke_guard_inner_ink` 缺省改回 0（关，开时 0.10；原 a5acdc34 的缺省改动整条撤销）、`row_segment.short_cell_retry` 缺省改回 `False`（开时进参数 dump；`row_segment` 版本号回 1.59）。关着与 v0.11.23 逐字节同，**指纹变更：无**（column_band、row_segment 对 v0.11.23 指纹相同；汉书35 10 页 row_segment 对 v0.11.23 逐字节同，code_equiv 已登）——**用 v0.11.24 跑过 column_band／row_segment 的页，升到本版后按「指纹变」重跑**（v0.11.24 刚发、批 D 没开跑，预计无册受影响）。新增脚本 `scripts/affected_pages.py`（批 D 受影响页检测器：seam_band_erase、patch_line_erase、无表页、职名页）。
- PATCH（12-17，CV0，GUJI-792 按页定点重放；**指纹变更：无**，check_fp_change 0 步变）：新增**页级开关表**（`core/page_switch.py`）。书配置写 `page_switches: <corpus 下 jsonl>`（一行 `{"book","step","pages","set","why"}`，检测器生成），表里列的页这一步跑时参数叠上 `set`，按页 token 进这一页的指纹，没列的页指纹逐位不变、照旧新鲜；条目记 `page_switch`（不进指纹），`stale_reason` 报「页级开关变了」（manager pack_purity 不当混版本），格级复用见 token 变了不复用。各步 `run_page` 在注册处包一层（同 `_cpl_page_view`），不改步代码。配了文件读不到报错；字段不认识跑这页时报错。测试 `tests/core/test_page_switch.py`。
- PATCH（12-17，CV2，CV0 定 period_prior 118 扉页方案；**指纹变更：无**——`period_prior_tol_kinds` 缺省 None、关时不进参数 dump，`column_geometry` 已登 code_equiv 对 3d305622 后汉书18 12 页逐字节相同）：`column_geometry`／`column_gate` 加 `period_prior_tol_kinds`（缺省 null＝照旧所有页过 `period_prior_tol`）：写 `[body]` 只对页型 body 的页回落书级先验，封面／表格／职名页（点名 `row_segment.roster_pages` 的页记 roster，页型取 `border_detect_gate` 产物）照估页级周期，不加例外页表。写 118 的书同写 `[body]`；⚠ 改 `roster_pages` 后本步不自动过期。`period_prior` 在 column_geometry book_deps 里，书层写它整册该步过期，应与该书下次整册重跑一起做。`core/page_kinds.period_tol_applies`；测试 `tests/core/test_period_tol_kinds.py`、`test_column_gate_period_prior.py::test_tol_kinds_body_only`。
- PATCH（12-17，CV4，MJ 报脉经 2:28:8:4a 参校简体「万」被 match_margin 照录、原图萬；**指纹变更：seed_admit（char_decide）代码哈希变（seed_admit_lanes 动了），范围同 v0.11.19–23；缺省行为逐字节不变，可登 code_equiv 免过期**）：`seed_admit.ref_simplified_veto_chars`（书级追加字，缺省空）：在强简体清单之外给本书追加简体字，如脉经 `("万",)`。万 在殿本等书刻本常见，不进全局清单。

## [0.11.24] - 2026-12-17

> 发版说明（CV2，批 B）：PATCH，从 dev 切（v0.11.23 之后）。**指纹变更：column_band 起（T2 护笔缺省 0.10）、row_segment 起（T4 短格重试缺省开）过期**，另有 CV3／CV4 已声明的 glyph_candidate／char_decide 系；出过 v0.1 的册只标过期、不自动重跑，整批重放随批 D。其余新开关（`cell_shrink.patch_line_erase`、`cut_gate.seam_band_erase`、`row_segment.no_table_raise_guard`、`row_segment.roster_title_dp`）缺省关、逐字节不变（code_equiv 已登，后汉书18 12 页、汉书35 10 页对 v0.11.23 逐字节同），按 wenyuange@21 在组层开（升 @21 随批 D，须先满足 CV4 的 uid advance＋pack_cmp lost=0）。`page_kinds.banxin_cols` 是新页型写法（後漢書 18 册第 8 列版心）。**未含**：格高三项（页周期×格数校验、格高硬否决、表格网格不吞多字）、夹注缝落字、列型 `col_kind` 设计，随后续 PATCH。

- PATCH（12-17，CV2／三国志线，GUJI-792 批 B T4，密排 24 行页矮格劈字）：`row_segment.short_cell_retry`（**缺省开**，row_segment 1.60）：框高装不下 n 格的无表正文列终切后仍有矮格，改按 n−1（−2）格重切；几乎全 blank 的列不重试。9 册 120 候选页开／关对照 74 列变、矮格 99→5、变坏 0（cut-bench 翻转 0）。关回：`row_segment.short_cell_retry: false`。**指纹变更：row_segment 起过期**（出过 v0.1 的册只标过期不重跑）。
- PATCH（12-17，CV2／三国志线，GUJI-792 批 B T2 丢笔护笔）：`column_band.stroke_guard_inner_ink` **缺省 0.10**（原缺省 0＝关；窄条内侧紧挨字身且非贯通线的不当界行抹；宽 ≤11px 的窄条不进护笔）。6 套书 579 列只变 2 列、看图均为真笔画恢复；全上古文清界行抹笔 95 列里救回 9/19。关回：`column_band.stroke_guard_inner_ink: 0`。**指纹变更：column_band 起过期**（出过 v0.1 的册只标过期不重跑）。
- PATCH（12-17，CV2，CV0／WYG 批 A 盘点缺口：後漢書 18 册等的 `col_kind_pages` 第 8 列版心要改成页型／列型写法；**指纹变更：无**（`core/page_kinds.py` 不在任何 Step 的 code_deps，翻出的参数值与老写法逐位相同））：册 yaml `page_kinds` 新增 `banxin_cols: {页: [列号…]}`（列号图上右起 1 起，同 `table_cols`／`roster_cols`），翻成 `border_detect.col_kind_pages` 的 `{页: {列号: banxin}}`；与老写法并存时值一样不算冲突、不一样报错；同列不许既 banxin_cols 又 table_cols／roster_cols。老写法 `col_kind_pages` 照旧能用，不报错。测试 `tests/core/test_banxin_cols.py`。

- PATCH（12-17，CV0，WYG 请：前四史 period_prior 统一 118；**指纹变更：无**，只改配置分层规矩）：`period_prior` 许写书层 `config/book_defaults.yaml`（新 `BOOK_LEVEL_MEASURED`），册层仍可覆盖；组层仍禁（`FORBIDDEN_IN_GROUP` 显式并入 `MEASURED_KEYS`：像素单位随图源分辨率变，写了 `column_gate.period_prior_tol` 对全部页生效）。`book_split` 不自动上提实测先验。各书写书层前要按书 A/B（含原来没配 period_prior 的册）。测试 `test_period_prior_allowed_in_defaults_not_group`。

- PATCH（12-17，CV0，GM2 报；**指纹变更：char_decide 起过期**，同 v0.11.19–22）：`ref_simplified_veto` 把格上下文的整理本字 `evidence.ref.char` 也算整理本字——现役对位为空、只有它的格原先不过闸（史記 30 u7051 装 漏网）。新增测试 `test_ref_char_from_cell_context_counts`。

- PATCH（12-17，CV4，GM2 报 v0.11.22 回归：史記 08 u21030、20 u22263 删 在 0.11.20 退审、0.11.22 直接放行；**指纹变更：seed_admit（char_decide）代码哈希变，范围同 v0.11.19–22**）：`_ref_simplified_pass` 的码位折叠条件 `canon(库首位)==canon(字)` 在库首位就是字本身时恒真、整道闸被跳过；改为库首位是另一个字（`top != ch`）才按码位折叠。补回归测试（书配了不含该字的 codepoints 时 删／装／单／劲 照拦）。

- PATCH（12-17，CV2，T3 带框线，用户 12-16 定在 char_patch 层切框线；**指纹变更：无**（缺省关，关时不进参数 dump；cell_shrink／extractor／seal_detect／cut_gate／cell_foreign／row_segment 已登 code_equiv，后汉书18 12 页、汉书35 10 页对 v0.11.23 逐字节同；新 code_dep seg.patch_line 以 frame_detect 为锚登 SPLITS））：`cell_shrink.patch_line_erase`（缺省关，`{}` 开；新模块 `seg/patch_line.py`）：字块里与字身不连通、贴上／下边的扁平细条抹白，只改 `char_patch`，连着笔画的、整块一条横的（「一」）不动。量法：三国志14、后汉书18／25 ~1750 个列端格上 seg_screen 的 Fend 几乎全是字自己的横笔，真带线进字块只 0.3–0.4%，多为边上几像素碎屑；加「不比笔画粗」判据（彊、醫里脱开的细横不误擦）后，每 9 页抽 1 页全部字块：三国志14 4386 格改 1、后汉书18 3463 格改 3、后汉书25 3878 格改 1、汉书35 4399 格改 40（最多擦掉 8.6% 墨像素；看图全是上下边的版框残线／邻字笔尖碎屑，字身不动）。测试 `tests/seg/test_patch_line.py`。 开着时真擦了像素的格加 char_index 格旗 `patch_line_erased`（只记不拦，char_decide／seed_admit 不读；关着不出现；CV4 12-17 要求）。

- PATCH（12-17，CV1，CV2 转来全上古文 002:88、012:2 列尾网点藏印）：`seal_detect.halftone`（缺省 false＝关，不进参数 dump，产物逐字节不变）：只数版框内中等墨点的 100px 密度块（峰值≥18、宽高 0.12–0.45 版框宽、墨多半在大连通块里的正文块排除），记一方 `crisp`（source=density、无 template，下游按框重叠量，不触发整页大印标记）。全上古文 002（168 页）＋012（179 页）实扫只出 5 方且全是真印（002:2/28/88、012:2/178），0 误报。要用的书在书层写 `seal_detect: {halftone: true}`。

- PATCH（12-17，CV2，GUJI-787）：`cut_gate.ring_flag_min`（缺省 0＝关，不进参数 dump，产物逐字节不变）：页图逐格量框外一圈墨占比 ≥ 值 → 格旗/列旗 `cell_ring_high`，`cells_foreign` 记 `ring`（只记命中格）；开着时每列另记 `cells_ring`（[[格号,子列,环墨],…]，每个量过的字格一条，新增可选产物键，已知会 CV3/CV4/A30/CV0）。指纹：cut_gate 变，待 code_equiv。

- PATCH（12-17，CV4，补登 12-16 cellkey 子列口径改动漏登的依赖；**指纹变更：decide_gate 起过期，与 12-16 那条同一批，未发版前并入**）：`decide_gate` 的 code_deps 补 `open_guji_cv.utils.cellkey`（该闸 12-16 起 import 它，manager `test_step_imports_are_fingerprinted_or_explained` 因此红）。

- PATCH（12-17，CV2，汉书 35 p64／p184 第 3 列职名行「漢蘭臺令史班固撰」题名 DP 不起作用；**随 `row_segment.roster_title_dp`，缺省关逐字节不变；指纹：impl/wenben/roster_segment 不在 row_segment 指纹依赖里，指纹不变——已开 roster_title_dp 的册要显式重放 row_segment 才见效**）：字间距不匀的职名行有三处坏法，都修了。①等分版与按块凑版二选一时（块数比字数多 1），等分版有格高离群（臺劈两格、固撰并一格）而按块凑版没有，就用按块凑版（原来要求切线落字腰条数差 2 以上才换）。②DP 的匀高先验不认这种行：新切法比现切法格高离群（各按自己的中位，0.4–1.6 倍）更多就不换（原来会把对的改回错的）。③整理本说是 6–9 字整列普通字、列里却被认成 jiazhu_a/b 小块（蘭被劈成四块）时，按墨的几何带重建成 char 块再走原流程；块数正好 n 就当切对。汉书 35 p64／p184 第 3 列都成 8 字 8 格、最高约 1.3 倍中位（原 219／232 高、臺劈两格）。后汉书 8 册 1600 列对照（roster_title_dp 开，同代码前后）：15 列有变、格高离群 10→2、没有变坏、其余逐格相同。

- PATCH（12-17，CV2，WYG 报后汉书 18/22/23/24/30/31 整页拼接缝横穿各列、缝处格被字框质量模型拦成 seg_defect；**指纹变更：无**（`cut_gate.seam_band_erase` 缺省关，关时三键不进参数 dump、产物逐字节同））：`cut_gate.seam_band_erase`（缺省关）＋`seam_band_frac`（0.7）／`seam_band_pad`（1）：量字框前把整页通栏横向黑带（行上 4%～96% 页宽墨占比 ≥0.7，并进与它相隔 ≤8 行、占比 ≥0.3 的残缺行；只看所有字框上下范围之内，版框上下横线不动）从灰度图抹白，字框质量模型与外来墨自检共用。后汉书 18 册 35 页 hold 12→1，其余 36/59/177/178 页 hold 9→6、5→0、6→0、3→0，另在没列入清单的 146 页 2→0；34 页对照抽样只这 5 页有变、无新增拦截。测试 `tests/gates/test_seam_band.py`。
- PATCH（12-16，CV3；**指纹变更：无**，glyph_ledger 不在任何 Step 的 code_deps）：`clustering/glyph_ledger` 刻例回读按格号取字块，子列改用 `utils/cellkey.split_slot`（嵌套小注 ba／bb 不再拆成 `5b`＋`a`）。`clustering/rare_panel.py` 同类写法（审阅面板取格）暂不动——它是 `rare_candidates` 的 code_dep，改了全书 rare_candidates 过期，待下次本就要改它时一起改。
- PATCH（12-16，CV4，CV2 查出 cv 53bfc84 两字母子列口径后第四步还有三处按单字母切；**指纹变更：seed_admit（char_decide）、cell_state、group_decision、decide_gate 起过期**，行为只在嵌套键 `5ba`／`5bb` 上变，各册随统一重跑、出过 v0.1 的册只标过期不重跑；已知嵌套键只有脉经 2:17:1 的 6 格（均未放行），其余键解析逐位同）：`utils/cellkey.split_slot` 新增；`decide_gate.ref_shift` 的参校本对位表键（`5ba` 原被拆成 `5b`＋`a` 而漏检）、`seed_admit_pick._iron_decide.raw_of` 取对照刻例字块图（`7ba` 原被剥成 `7`＋`a`，取到外层右行的图）、`seed_admit_groups` 文意读序列表 sub（`ba` 原记 `a`）三处改用；测试 `tests/decide/test_nested_sub_keys_1216.py`（修前 3 条红）。
- PATCH（12-16，CV3，脉经 2:17 嵌套小注 p0017c01s5ba/bb/6ba/6bb/7ba/7bb 取不到字块图；**指纹变更：无**（只有原本报「非法单位键」的嵌套键行为变了，其余键解析逐位同））：`core.spec.parse_alt_key` 主切法键只剥最后一个字母当子列，双层夹注 `…s5ba` 的基键成了 `…s5b`，`parse_key` 不认、`guji cache warm` 整页报 ValueError；改成剥 0–2 个 a／b（与 `utils/cellkey.SUB_RE` 同口径）。
- PATCH（12-16，CV3；**指纹变更：无**，模型 LM_REV 不变、`ctx_siku` 不挂消费者）：4b 填空 SikuRoBERTa（官方仓只有旧 `pytorch_model.bin`，torch ≥2.16 `weights_only` 读不了、`context_rank` 全记 `ran=False`——脉经、汉书线踩到）转 safetensors 存 `models/ctx_siku_v1/`（36 MB 分片、R2 已传、`guji model fetch` 取回，权重逐位同、掩码位 logits 差 0.0）；`ctx_fill.CtxLM` 有本地分片就拼到 `models/.cache/ctx_siku_v1/` 读，没有再联网取官方仓。
- MINOR 倾向（12-16，CV3，Sheldon 定「所有书都要跑 3c」；**指纹变更：glyph_candidate 缺省开，3c 起及收尾 glyph_analyzer 等读它的步过期，出过 v0.1 的册只标过期不重跑**）：`glyph_candidate.enabled` 缺省 `false`→`true`；放行路径不变（`seed_admit.read_3c` 仍缺省关）；缺 r5 权重／向量包时预检拒跑。配法与按书选 `font_rerank` 见 `doc/3-识字/候选字开关与缺省.md` 开头。
- PATCH（12-16，CV2，GUJI-792，三国志14 去表页 p72/136/34 等「负槽位头格」：闸给抬头 1 格、21 字列被多切一格并劈字）：row_segment 新参 `no_table_raise_guard`（缺省关、不进 dump，关时指纹逐位不变）——无表列按抬头版与不抬头版各切一遍，抬头版矮碎格／劈字更多、不抬头版挤字不更多且首格上方无成片墨时取不抬头版，打旗 `no_table_raise_off`。三国志14 全册 218 页无表重放对表开产物：表页 1389 列与表开一致 845→921、变坏 0；去表页 332 列对 ★main 237→251。开了才指纹变（row_segment 起过期），要书层 `params.row_segment.no_table_raise_guard: true`。
- PATCH（12-16，CV3，WYG 三国志 02:20:8 整列对位落到参校本错误段落、match_ref／match_solo 照放；**指纹变更：seed_admit**，新参数缺省空、不进 dump，各册产物判过期、不重跑）：新书级参数 `seed_admit.hold_cols`（缺省空＝关）——列表项 `"册:页:列"`（如 `"02:20:8"`），整列所有机器放行格在所有遍之后退回待审（doubt `evict_review`、`evidence.evict_review.event="param:hold_cols"`、待审原因归 seg_defect，不新增原因码；人裁过的格不拦，人再裁定字照常采信）。
- PATCH（12-16，CV2，GUJI-792，全上古文 007:7:5 列尾「一」仍判渣；**指纹变更：无**（extractor 常量，只影响开 `tail_one_abs` 的书；已登 code_equiv，后汉书18 12 页 cell_shrink 对 v0.11.23 逐字节同）)：孤「一」绝对量逃生口加一档偏薄的——高 12–13px（原下限 14）且实心（填充 ≥0.5，原 0.25）放行；007:7:5 一横高 13px 差 1px 被判渣。007 全册重放只翻这一格，断续灰痕（填充低）仍判渣。

## [0.11.23] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.22 切＋cherry-pick a120e707（CV4，修 v0.11.22 回归：简体字闸码位折叠只在库首位≠放行字时才算同码；v0.11.22 下史記 08 u21030、20 u22263 删 直接放行，GM2 报）。**用 v0.11.22 跑过的册要用本版重跑 char_decide。** **指纹变更：char_decide 起过期**（同 v0.11.19–22 范围）；出过 v0.1 的册不整册重跑。**底库仍 b42**。另带 1f3cd394（CV0）：闸也认格上下文整理本字 `evidence.ref.char`（史記 30 u7051 装 现役对位为空，原先漏网）。

- PATCH（12-17，CV4，GM2 报 v0.11.22 回归：史記 08 u21030、20 u22263 删 在 0.11.20 退审、0.11.22 直接放行；**指纹变更：seed_admit（char_decide）代码哈希变，范围同 v0.11.19–22**）：`_ref_simplified_pass` 的码位折叠条件 `canon(库首位)==canon(字)` 在库首位就是字本身时恒真、整道闸被跳过；改为库首位是另一个字（`top != ch`）才按码位折叠。补回归测试（书配了不含该字的 codepoints 时 删／装／单／劲 照拦）。

- PATCH（12-17，CV0，GM2 报；**指纹变更：char_decide 起过期**，同 v0.11.19–22）：`ref_simplified_veto` 把格上下文的整理本字 `evidence.ref.char` 也算整理本字——现役对位为空、只有它的格原先不过闸（史記 30 u7051 装 漏网）。新增测试 `test_ref_char_from_cell_context_counts`。

## [0.11.22] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.21 切＋cherry-pick 3fa27261（CV4，简体字闸先按书层 `codepoints` 折叠，殿本 删→刪 不再误退审）。**指纹变更：char_decide 起过期**（与 v0.11.19／20 同范围，cell_state、group_decision、decide_gate 随之）；出过 v0.1 的册不整册重跑。**底库仍 b42**。配套 manager 放行闸改动（dev a96b2793）随下个 manager 版本。

- PATCH（12-17，CV4，CV3／ZM 殿本 删→刪：书层 codepoints 删→刪，简体字闸不应退审；**指纹变更：seed_admit（char_decide）代码哈希变，同 v0.11.19／20 一批过期范围；只影响配了 codepoints 的书且放行字在强简体清单里**）：`_ref_simplified_pass` 加 `canon`（`book.canonical_char`，仅书配了 codepoints 时传）——放行字被码位表统一到别的码位，或库首位与放行字经码位表同码，闸不动（收尾落码位照常改成书定的码位）。

## [0.11.21] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.20 切＋cherry-pick b6e4cee0（#2819 `align_ref.page_fill: 2` 整半叶文字流对位）、3bd65539（#2820 page_fill: 2 参校串去半角 ASCII），GUJI-794，均缺省关。**指纹变更：无**（align_ref、align_ref_fill 已登 code_equiv）。**底库仍 b42**。配 manager ≥0.8.23。

- PATCH（12-17，CV0，GUJI-794 全唐文对位类待审：坐标整列退回的列多半是整理本分行与书影不一致，`page_fill` 按列挑行配不上）：`align_ref.page_fill: 2` 整半叶文字流对位（CV2 原型）——本页全部格按阅读顺序对半叶逐列本做半全局对齐，邻格严格相同 ≥`flow_min_same`（3）才收、整半叶相同格不到参校字数一半整页不认；输出同 `page_fill: 1`（等字进 chars `src=page_flow`，不等只记 ref_hint＋`cell_ref_kind=diff`，〓/□ 记 blank、脱字记 missing），不单独构成放行。**缺省关，指纹不变（L0）**：align_ref／align_ref_fill code_equiv 登记（全唐文 068 58 页逐字节同）。开法：书层 `params.align_ref.page_fill: 2`。
- PATCH（12-17，CV4，脉经 2:29:2:13a／4:36:11:4b 简体「实」被写进文本，GM2 全库扫出 186 格现代简体，史汉后三国参校本是殆知阁简体语料；**指纹变更：seed_admit（char_decide）代码哈希与参数集变，char_decide 起 cell_state、group_decision、decide_gate 过期，各册只标过期、出过 v0.1 的册不整册重跑，发版后各书线只对这些格局部重算再落**；**缺省开**，各版式效果一致，端到端用例刻本／写本各一册）：`seed_admit.ref_simplified_veto`（缺省开，写 false 才进 dump）——所有通道共用的最后一道闸，已放行、非人裁、放行字＝整理本字且在强简体字清单（新 `config/dicts/simplified_strong.txt`，126 字，与 A23 的 `simplified_refs.txt` 分开）：库判 same 且首位＝它（刻形本就是简俗写，脉经粮、热）不动；库首位是对应繁体且没判 diff 换繁体、保持放行（`evidence.ref_simplified.via=lib_swap`）；其余退回待审，疑问码 `ref_simplified`，新待审原因 R05 `ref_simplified`（priority 54，manager 同步：枚举／yaml／RULES／`release_gate` 硬拦）。52 册回放（178 万放行格）：GM2 D 类放行格 111/113 命中，全库共动 223 格（换繁体 42、退待审 181）；况 强 决 冲 种 等刻本通行俗写不在清单（首版泛清单会误拦 800+ 格，已弃）。
- PATCH（12-17，CV0，GUJI-794 CV2 A/B 发现 089:39:9:22 的 ref_hint 是半角 z）：`align_ref.page_fill: 2` 参校串去掉半角 ASCII 字符。**缺省关，指纹不变（L0）**：align_ref_fill code_equiv 登记（全唐文 068 58 页逐字节同）。

## [0.11.20] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.19 切＋cherry-pick 46cd2fd4（CV4，简体字闸 `ref_simplified_veto` 去掉「库 same 且首位＝它→不动」豁免；GM2 报汉书 17:118:6:8a 奂、35:45:5:1 惨 在 v0.11.19 下漏拦，字形库被 auto_backfill 污染）。**指纹变更：char_decide 起过期**（与 v0.11.19 同范围，cell_state、group_decision、decide_gate 随之）；出过 v0.1 的册不整册重跑。**底库仍 b42**。配 manager ≥0.8.23。

- PATCH（12-17，CV4，GM2 报汉书 17:118:6:8a 奂、35:45:5:1 惨 v0.11.19 局部重算后没被拦；**指纹变更：seed_admit（char_decide）代码哈希变，与 v0.11.19 同一批过期范围，只含已用 v0.11.19 重算的册**）：`ref_simplified_veto` 去掉「库判 same 且首位＝放行字就不动」的豁免——字形库被 auto_backfill 回填污染，库首位本就是简体、same 靠不住；现在强简体字放行格库首位＝它自己时一律退回待审（刻形本就是简俗写的脉经粮、热也送审让人看图）。52 册回放比豁免版只多 5 格（瓮 侣 蜕 match_ref）。

## [0.11.19] - 2026-12-17

> 发版说明（CV0）：PATCH，从 v0.11.18 切＋cherry-pick 3727ca25、16743aed、49f44525（CV4 简体字闸 `seed_admit.ref_simplified_veto`，**缺省开**，刻本／写本各一册端到端；52 册回放 D 类 111/113 命中、正常书多送审 10 格无错改）。**指纹变更：char_decide 起过期**（cell_state、group_decision、decide_gate 随之）；出过 v0.1 的册不整册重跑，各书线只对相关格局部重算。新增 `config/dicts/simplified_strong.txt`（不进底库，**底库仍 b42**）。配 manager ≥0.8.23（R05 ref_simplified、release_gate 简繁硬拦、待审首选字不抄简体，GM2 发）。不带 dev 上其他未发改动（含 0e936f67 glyph_candidate 缺省开）。

- PATCH（12-17，CV4，脉经 2:29:2:13a／4:36:11:4b 简体「实」被写进文本，GM2 全库扫出 186 格现代简体，史汉后三国参校本是殆知阁简体语料；**指纹变更：seed_admit（char_decide）代码哈希与参数集变，char_decide 起 cell_state、group_decision、decide_gate 过期，各册只标过期、出过 v0.1 的册不整册重跑，发版后各书线只对这些格局部重算再落**；**缺省开**，各版式效果一致，端到端用例刻本／写本各一册）：`seed_admit.ref_simplified_veto`（缺省开，写 false 才进 dump）——所有通道共用的最后一道闸，已放行、非人裁、放行字＝整理本字且在强简体字清单（新 `config/dicts/simplified_strong.txt`，126 字，与 A23 的 `simplified_refs.txt` 分开）：库判 same 且首位＝它（刻形本就是简俗写，脉经粮、热）不动；库首位是对应繁体且没判 diff 换繁体、保持放行（`evidence.ref_simplified.via=lib_swap`）；其余退回待审，疑问码 `ref_simplified`，新待审原因 R05 `ref_simplified`（priority 54，manager 同步：枚举／yaml／RULES／`release_gate` 硬拦）。52 册回放（178 万放行格）：GM2 D 类放行格 111/113 命中，全库共动 223 格（换繁体 42、退待审 181）；况 强 决 冲 种 等刻本通行俗写不在清单（首版泛清单会误拦 800+ 格，已弃）。

## [0.11.18] - 2026-12-16

> 发版说明（CV2）：PATCH，从 dev 切（v0.11.17 之后：col_kind 版心放宽、border_detect.bottom_open_edge、near_groups 字对）。语料底库仍 b42（check_base_corpus 核实无变）。**指纹变更：column_geometry 起过期**（CV1 col_kind 版心放宽，产物有变，col_kind_guess 缺省开的册只标过期不重跑）。

- PATCH（新册级参数 `border_detect.bottom_open_edge`，缺省关、不进参数 dump，缺省逐字节不变；CV2 12-16，GUJI-792，新唐书 12 p30 大字被拆夹注半格）：图在下边被截断、字排到图底、没有下框条的页，border_detect 会把字密度峰当下框（p30 认在 2321、图高 2707），每列丢末 2–3 字，21 格格位表整体错位 1–2 格。开着时若下框线之下界行竖线（占墨≥0.75 整列）≥3 簇一直通到图底，就把下框挪到图底（水平线、离底 4px）；真有下框的页不动。新唐书 12 册 185 页命中 20 页（22 23 30 31 60 61 70 71 78 79 111 118 142 143 150 151 164 165 174 175），与格位表对不上的格 21→5、丢字格约 200→约 60；汉书 22 约 6 页（WYG 扫出）。**指纹变更：无**（border_detect、impl.keben.border 代码哈希变，已登记 code_equiv，新唐书 12 册 8 页关着逐字节相同）；书层写 `params.border_detect.bottom_open_edge: true` 才生效。`forced_jz_net_veto` 对这类页无收益（A/B 78 页翻 2 列都变差），别开。记录见 ai-team `domain/CV/A22/新唐书12-下边截断页下框-2026-12-16/`。
- PATCH（CV1 12-16，GM1-B 抽查「版心当末列」：新唐书 12:164、三国志 03:135/151/167/197）：`seg/col_kind` 版心兜底再放宽两路——①窄边（≤0.85 倍）列鱼尾判据放宽到峰值 ≥0.72 且比同页正文列中位高 ≥0.20（新唐书版心鱼尾淡，列图里峰值 0.79）；②版心被格网拉成正常整宽（0.85–1.5 倍）的贴边列，原来不问鱼尾，现在要 峰值 ≥0.93 且比同页正文列高 ≥0.25 才认（三国志峰值 0.99–1.0、正文列 0.6）。新唐书 12 册 185 页新增命中约 11 页窄边版心，三国志 03 册 220 页新增 4 页整宽版心（135/151/167/197）、窄边 1 页，汉书 12/13/21/32 约 430 页仅新增 13:60（看图是版心），整宽路汉书 0 误报。未覆盖：三国志 03:136/152/168（无版心／别因，另查）。**指纹变更：column_geometry 代码哈希变、产物有变（不登 code_equiv）；col_kind_guess 缺省开的册 column_geometry 起过期（已出 v0.1 的册只标过期不重跑）。**

## [0.11.17] - 2026-12-16


- PATCH（12-16，CV3，三国志 06 回库后王／主、大／太 cov 饱和抢首位转待审；**指纹变更：无**，新参数缺省关、code_equiv 已登记）：新书级参数 `seed_admit.match_ref_tie_gap`（缺省 0 关、不进 dump；推荐 0.003）——整理本字落在库首位 gap 以内、且与首位同属形近字组登记表一个组时，把整理本字提到候选首位、护栏 conflict 摘掉，后面各通道照常认「库首位＝整理本字」；`align_ref.lib_gate_near` 开着时同组判定并认登记表（含 p: 单立字对，如 主／王、宇／字）。06 复现 8 格救回 7（日／曰 走文意组另议）。开到文渊阁组配置前先跑 decide-bench。
- PATCH（12-16，CV0，WYG v0.11.15 整册重切后 33 格 AI 钉掉绑；**指纹变更：seed_admit（char_decide）代码哈希变**（`feedback.bindings`），char_decide 起 cell_state、group_decision、decide_gate 过期；产物只在「有只带 u、无框无补锚档的 AI 钉，且切分在钉写下之后换过」的格上变：这些钉原先判 unanchored 丢掉，现在按 u 找回现格）：**只带 u 的 AI 钉也按 u 找格**。u 只说「在哪一格」，与谁裁的无关；12-02 口径（#2483，脉经 2:26:12:18「鼠」）把「谁说了算」和「在哪」绑在一起，让 level=ai 的钉一律走时间戳老路径——裁于现行切分起始之前就 unanchored，一次整册重切全掉（GM4 已出 `guji uid anchor-fill --ai` 数据面补救）。现 `bindings.compute_page`：`events.event_level`＝ai、无框、无补锚档、账里查得到 u 现格 → `anchor="u"`、`u_who="pin"` 绑现格；级别规则不变（`lookup.human_chars`：AI 不压人裁、同现格更晚的人跳过／无字人裁盖过 AI 钉，2:26:12:18 仍不放「鼠」，有回归测试）。带框的 AI 钉照旧按框绑、不受 `u_prefer`；不在白名单的 anon 与其余非人裁照旧不按 u 绑。注意：身份账只收标过 main／本机跑完入账的切分，重切那一轮跑 seed_admit 时账里还没有新切分，u 查不到照旧走老路径；入账后再放 seed_admit 才找得回（人裁同理）。
- PATCH（12-16，CV2，GUJI-792，新唐书12 110:2「相」、174:2「度」版框带记空后丢放行（27 页 +6 送审）；**指纹变更：cell_shrink 起过期**）：`cell_shrink.blank_frame_keep`（缺省开，关着只在算指纹时去键）——row_segment 记空的版框带格（`kind=blank`＋旗 `frame_line`）仍作为一格交给 extractor 占位、取完块只丢这一格的实例。根因不在对位：整格拿掉后 extractor 分区缺一格，① 列首真字地盘上伸、整条黑带被收进字框（「相」框顶 123→56px，字形库读成「百」）；② 夹注列末对取半边要从相邻格图块拼的画布上取，带格不在画布少一截，末对 a/b 发不出（105:8「疾」丢放行）。占位后与记空前逐位一致。A/B 见 ai-team `domain/CV/A22/列尾版框带-GUJI-792-1215/`。
- PATCH（12-16，CV2，GUJI-792，三国志 manual-cells 第 2 行 `11:34:5` 整行作废、钉子一直没生效；**指纹变更：无**）：`gold.item.HistoryEntry.ts` 缺省空串——history 某条缺 `ts`（该行 history[2] 手写成 `{change: moved, why: …}`）不再让整行 GoldItem 校验失败；写入口（`touch`）仍填时间戳，`check_manual_cells` 照旧把缺 ts 报成问题（要从源头补）。该列钉子随下次 row_segment 重放生效。

## [0.11.16] - 2026-12-16

> 发版说明（CV2）：PATCH，从 dev 270d9323 切（v0.11.15 之后只有 `cut_gate.seal_no_hold`，缺省关）。语料底库仍 b42（无变）。**指纹变更：cut_gate 代码哈希变，已登记 code_equiv，缺省关逐字节同；后汉书书层写 `cut_gate.seal_no_hold: true` 才生效。**

- PATCH（新书级参数 `cut_gate.seal_no_hold`，缺省关、不进参数 dump，缺省逐字节不变；CV2 12-16，后汉书题名页大方印）：开着时带 `seal_region` 旗的格（大印／小印压着）不记字框质量拦截（`cells_quality.hold`／`cells_foreign.hold` 不置，分与旗照记）、也不记邻字墨拦截；这些格仍走遮挡档（有整理本字的 lane_seal 放行、没有的留 occluded_no_ref）。起因：印泥碎墨让 cellq 分虚高，印压题名页整页 23–32 格被拦成待审 seg_defect/bleed，看图框都对。后汉书 03:7/127、05:161、09:9、13:173、16:59 五页开关前后：seg_defect 23–32→0–2，新放行 6–25 格全经 lane_seal、字与整理本一致，没有反向。指纹：cut_gate 代码哈希变、已登记 code_equiv，缺省关逐字节同；后汉书书层写 `cut_gate.seal_no_hold: true` 才生效。

## [0.11.15] - 2026-12-15

> 发版说明（CV2）：PATCH，从 dev 2059678d 切（v0.11.14 之后的全部 dev 提交：GUJI-792 列尾版框带 frame_edge_rules／end_band_clamp／断「一」并块，另含 dev 上他线的 perf、清理、char_track、near_groups、datastore 来源头）。**指纹变更：row_segment 起过期**（frame_edge_rules、end_band_clamp 缺省开，行为变）、**cell_shrink 起过期**（extractor 并块）。

- PATCH（12-15，CV2，GUJI-792「列尾版框带被切成末格」；**指纹变更：row_segment 起过期**（代码哈希变，行为变：版框带格由字格改记空），新参数 `row_segment.frame_edge_rules` 缺省开、不进参数 dump，写 false 回旧判据）：列端格「只有版框线」判空（`seg/profile.frame_only_edge_cells`）原来只认墨全贴在 border_bottom／border_top 0.2 格高以内；三国志文渊阁本下版框是虚线内框＋两道粗条＋外细线、没格位表的页（`layout_off_pages`）border_bottom 落在最外，整块框带被切成第 22 格当字（册 13 Lh 列 77、末格 seg_defect 61 列，后汉书 25 p33／p62 整页每列多一格）。加形状判据：格里（或紧贴格外）有粗条（近乎实心、厚≥0.1 period）作锚，条外面的行算框，条里侧只认紧贴粗条的薄线段（粗条／细线／虚线），余下的墨≤0.035 且无≥0.4 行墨的行才记空；雙行小注两行字行行跨整窗但连续成片，不当线。首格同理（上版框带）。三国志13 离线扫 1611 列：新认 末格 100、首格 40，抽看全是版框带；32 页新旧两臂重跑 row_segment→cell_shrink：193 个框带格不再进 char_index，cut_gate 单格坏框旗 col_quality_low 52→14、cell_end_frame 5→0，不进闸列不变；后汉书 25 新认 末格 12 格抽看全是框带。见 ai-team domain/CV/A22/列尾版框带-GUJI-792-1215/。
- PATCH（12-16，CV2，GUJI-792 / SGW 全上古文 T8；**指纹变更：row_segment 起过期**（代码哈希变，行为变），新参数 `row_segment.end_band_clamp`，缺省开、不进参数 dump，False 关）：列端有字的格若格线越进版框粗条里（border_bottom 落在最外，行切线画在黑边带中），把线夹到粗条内缘（`seg/profile.end_band_edge`；粗条锚同 frame_edge_rules，厚 0.1–0.6 period，条前至少留 0.5 period 给字）。全上古文 005 30 页：100 格线被夹，33 个末字框因格内不再含带而收紧到贴墨（无 char↔empty 翻转）；010 30 页 77 线夹、无翻转；010 p22/p28/p96 上 SGW 标的 12 个「贴页底黑边末字被 cell_shrink 判 empty（tail_junk）」全救回（格里不再含整条黑边）。row_segment 版本 1.59。
- PATCH（12-16，CV2，GUJI-792 / SGW；**指纹变更：cell_shrink 起过期**（extractor 代码哈希变，行为变），无新参数，仅 `cell_shrink.tail_one_abs`（缺省开）路径）：列端渣格闸的孤「一」绝对量逃生口，把竖向重叠、横向相邻（≤0.12 墙距）的连通体并成一块再判——刻本横笔中间一道细白缝把「一」断成两截时，每截都不到 0.45 墙距而被判 junk（全上古文 011:61:1、135:1、007:7:5 末字「一」丢字）。三国志13 全册 6577 个端格逐格比旧新判据：零变化。


## [0.11.14] - 2026-12-15

> 发版说明（CV2）：PATCH，从 dev 切（v0.11.13 之后的 col_kind_pages、edge_half_col、col_kind 放宽、CV3 char_decide／稀见异体对）。**配底库 b42**（`config/dicts/variants.pairkind.tsv` 改过，CV3 登记稀见异体对）：钉 b41 的册在本版会被对版预检拒跑，要 `guji corpus pin` 改钉；要继续用 b41 的留在 v0.11.13。**指纹变更：column_geometry（col_kind）、char_decide 系，其余缺省关逐字节同，见各条。**

- PATCH（新册级参数 `border_detect.col_kind_pages`，缺省空、不进参数 dump，缺省逐字节不变；CV1 12-15，v0.12 页缘半版心）：人核钉 `{页: {列号: banxin}}`，钉到的列 line_index.kind=banxin、下游按版心不切。汉书 32:228 验证。指纹：border_detect 代码哈希变、已登记 code_equiv。

- PATCH（CV1 12-15，v0.12 ①，汉书 12:28/36/37、21 册 7 页 col_kind 兜底漏认）：`seg/col_kind` 判据放宽——split 单列上限 0.70→0.75（假竖线不在列正中，劈成 0.3＋0.7 倍的认不出）、版心窄边 0.80→0.85 倍（12:37 版心 0.81 倍；仍须有鱼尾）。汉书 12 册 81 页新旧对比只翻 12:6/28/36/37 的 col_kind，13 册 89 页不变，21 册 113 页翻 7 页（21:9/11/18/20/21/39/55，看图确认是夹注双列被假线劈开）。**指纹变更：column_geometry 代码哈希变、产物有变（不登 code_equiv）；col_kind_guess 缺省开的册 column_geometry 起过期（出过 v0.1 的册只标过期不重跑）。**

- PATCH（新书级参数 `border_detect.edge_half_col`，缺省关、不进参数 dump，缺省逐字节不变；CV1 12-15，v0.12 ⑥ 页缘半列，汉书 12:20/22/28/36）：最左列被页图裁成半列时，列距救援凑的末线落在字身中间，改把末线挪到页图边（末线沿线墨不连续、末列＋余白≥0.7 倍列距、非版心窄边才动）。12 册 81 页只动 4 页，对人核线≤1px。指纹：border_detect／crop_fix 代码哈希变、已登记 code_equiv，关着逐字节不变。

- PATCH（12-15，CV3，汉书整册重标查放行字退步；指纹：char_decide(seed_admit) 变，书里 `align_ref.coord_ref_hint` 开着（文渊阁组）的册 28:104:3:15 跼→躅、29:96:8:15 筐篋互换两格改落人审，别的册逐格不变但步骤过期）：`seed_admit.ref_hint_dissent`（缺省开，不进指纹 dump）：正文格有 `align_ref.ref_hint`（coord_dp 配出、无字形证据不进 coord 的整理本字），match_ref／ref_lib／ref_ctx 放的字与它语义不同 → 不放，doubt `ref_hint_dissent`（硬疑问）。起因：库里同页邻格的 躅 刻例把 跼 顶成 躅，现役 ngram 取最左 equal，match_ref 不看 ref_hint。汉书 28／29 两册整册只波及这 2 格。夹注半格提示常错位不查。写 false 回旧行为。

## [0.11.13] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.12 切＋cherry-pick 15e1c5d1、80f6d1e5（题名 DP 按列生效）。不带 dev 上的 CV3 稀见异体对（变体表）改动，故**语料总号不变**（仍 base b41／5），后汉书线 pin 此版不会撞对版预检。**指纹变更：row_segment 代码哈希变，已登记 code_equiv，缺省关逐字节同。**

- PATCH（12-15，CV2，「题名 DP 按列生效」，P0；指纹：row_segment、impl/wenben/roster_segment 代码哈希变，**缺省关（`roster_title_dp` 不开）逐字节不变**，已登记 code_equiv）：`row_segment.roster_title_dp` 开着时题名列按列生效，不再靠 `page_kinds.roster` 整页声明（那样整页只切题名、丢正文）。①`header_cols(loose=True)`：除卷题锚点后的链，另认卷末「<书名>卷N考證」题列、篇名后接题材的行（「志第一律歴上」「列傳第六十六循吏」）、不跟在卷题后的单独篇名行；新认的列只在格网切格数≠整理本字数、且职名分支切出的格数＝字数时才换（后汉书 8 册 495 题名列里格网切格数对的本来就好，不动）。②题名列切出的格数≠整理本字数时，重切一次不丢「落在印里的块」——印章定位框过大（03:127 的 stain 印框 1628×1628 盖住整个题名区）会把整列题名当印文丢光，重切后恰好＝字数才采用。后汉书 01/03/08/09/13/20/25/26 册 8 册 495 题名列两臂对比：16 列救回（15 列 0 格或缺格→＝字数，卷末考證 2 列 11/10 格→9），0 列变坏，其余逐格同；仍不对 7 列（印压 4 列要 `roster_seal_despeckle`、09:54:8 列没过闸、20:63:3／20:158:8 列底框线残段多出格）。

## [0.11.12] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.11 切＋cherry-pick 8e05a0cb。**指纹变更：无**（只改 `eval/seg_screen_run.py` 检查）。

- PATCH（12-15，CV2，v0.11.11 的 seg check 试闸 #26949 报 KeyError 'page_pitch_clean_cut'）：偏短格被干净切缝豁免时的计数 `page_pitch_clean_cut` 用 `+=` 写进只预建 CHECKS 键的 counts，第一次豁免就 KeyError、seg check 整册崩。改为 `c.get(…, 0) + n`；新增测试 `test_page_pitch_clean_cut_counter_is_created`（修前红、修后绿）。v0.11.11 带这个坑，seg check 请钉 v0.11.12；manager 不用改（只用 `.get` 读 counts）。

## [0.11.11] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.10 切＋cherry-pick c1ad3e6（汉书列尾「劉｜○」veto）、4c83b8a（border_detect.fat_edge）、4436953（render_book_drift）、68f7c5d（seg_screen 检查）。**指纹变更：border_detect（缺省关）、row_segment（c1ad3e6，列尾并排小字不再被 veto 并回整格）代码哈希变，均已登记 code_equiv；render_book_drift、seg_screen 不碰产物**。含 v0.11.10。

- PATCH（新书级参数 `border_detect.fat_edge`，缺省关、不进参数 dump，缺省逐字节不变；CV1 12-15，全上古文 001 p161 页边列贴黑边带列线偏斜）：页边版框线落在粗外条上时倾角由噪声定（p161：0.0172 对细界行 ~0.004），列窗列底偏 70px 削字；开了改用细界行中位倾角，网格模式再对「条中心／内缘」两种排槽各验一遍取验上多的。001 全册 A/B：176 页 74 页有线变动、插值线条数多数持平或减少；指纹变更：border_detect 代码已登 code_equiv（001 十页关时逐字节同）。

- PATCH（12-15，CV2，全上古文 0.11.3 轮检 seg_screen 假回退；指纹：不变，只改 `eval/seg_screen.py`／`seg_screen_run.py` 检查，不碰产物，L0）：①`orphan_ink` 先抹下框／上框黑边（`_strip_edge_bars`：字框之外、末端在列图端 150px 内的实心黑条，行宽用没剥线的原墨量；另排列端宽 ≥0.45 列高 ≤70 的残条），SGW 标的 25 列 30 块漏切 → 0，005／009 各随机 100 页对照被摘的块全是整宽黑条、没吞到字；②`clean_cut_short_cells`：`pitch_outliers` 报的偏短格上下两条格线切割量都 < `CUT_MID`×格高² 的（密排窄行一字一格、线在字间）不当拆格报，计数 `page_pitch_clean_cut`，一字拆两格的劈字线仍报。清界行抹笔（③）不改：看图 12 块真假在几何上分不开。新增测试 `test_orphan_strips_tall_bottom_bar_below_last_box`／`test_clean_cut_short_cells_exempts_only_clean_cuts`。

- PATCH（12-15，CV2，汉书列尾「劉｜○」被 veto 并回整格；指纹：row_segment 代码哈希变、已登记 code_equiv，关着 `forced_jz_net_veto` 的册逐字节不变）：`forced_jz_net_veto` 开着时，列尾**最后一格**若形状是并排两个小字（墨框宽高比 ≥ 1.2、中缝几乎全白〔中段最细处墨÷墨高 ≤ 0.03〕，不要求占满格）就不否决强拆，照表拆成 a/b 半格——此前分类器把它判大字（0.94–0.95）而整格并回（22:5:1、24:37:6，WYG 报）。只管列尾一格，中间格与整块大字仍照旧否决。`jiazhu_split.wide_pair_like` 加 `min_h`/`min_fill`/`max_waist` 三个可选参数（缺省与原来相同）。

- PATCH（12-15，CV2，后汉书框型重放后 roundcheck「N 列没有列图」；指纹：不变，改的是 `core/step.py` 的 `render_book_drift`，不碰任何步骤模块，L0）：`render_book_drift`（冷缓存再生列图前拦「产物按旧册配置跑」）对 `column_end` 的 `outer_gap` 加豁免：产物时与现在的剥层（`strip_layers` 写了的边用它，否则跟 `frame_layers`）都 <2 时，`outer_gap` 不进 `trim_ends`（`layer_gap` 只给第二道线剥法用），补写／改它不改列图像素，不拦；剥层 ≥2 或 `frame_layers` 自己变了照拦。起因：后汉书 01／04／09 在册 yaml 补写 `outer_gap`（框型四项）后，★main 对照包（manifest 记 `outer_gap={}`）冷缓存再生被护栏拒，`seg_screen_run._img` 把 `StaleRenderError` 吞成 None 计成「没有列图」，收轮 seg check 全挡。本机复现：09 ★main 页 20–24 40 列全无图，修后 0；候选包一侧本来正常。新增测试 `test_outer_gap_alone_inert_when_strip_layers_below_two`／`test_outer_gap_still_guarded_when_two_layers`。

## [0.11.10] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.9 切＋cherry-pick 印压题名列闸。**指纹变更：row_segment 起过期，已登记 code_equiv（缺省逐字节同）**。

- PATCH（12-15，CV2，汉书12 p2 印压题名列）：`roster_seal_despeckle`>0 且 `roster_title_dp` 开时，6–9 字的印压题名列的「格高 0.4–1.6 字身」闸改按本列格高中位量；缺省不变。

## [0.11.9] - 2026-12-15

> 发版说明（CV3）：PATCH，从 v0.11.8 切＋cherry-pick 5f6610b1（3c `font_rerank` 修池与出分）。**指纹变更：glyph_candidate 起过期**（只对开着 `font_rerank` 的册产物才变，缺省关逐字节同；全唐文已按 v0.11.8 的 font_rerank 出的候选，要按新口径重刷待审格）。**改动的语料文件：无；底库仍 b41**。配 manager ≥0.8.x。无缺省改动，不需要书层旧值。

- PATCH（12-15，CV3，QTW 刷新线反馈）：`font_rerank_k` 缺省 30→60（全唐文 300 格金标 前3 +0.6、前10 +0.7，100 不比 60 好）；前 K 名每字的分改取 max(自己的 r5 余弦, 逐字体最大分)，输出次序与分一致——v0.11.8 是分值置换后再还原各字原余弦，前 K 内分不单调，manager 出卡再按 evidence.c.sim 排会把重排抵消。去掉 `permute_head`，加 `overlay_head`。

## [0.11.8] - 2026-12-15

> 发版说明（CV3）：PATCH，从 v0.11.7 切＋cherry-pick 4e486dd4、bb44fd2d（3c `glyph_candidate.font_rerank`，缺省关）。**指纹变更：glyph_candidate 起过期**（新增参数、code_deps 补 `clustering.font_candidates`／`clustering.synth`；缺省关时产物逐字节不变，已开 3c 的册——脉经 2、朱楓林集 1 等——显示过期，不重跑，随下次统一重跑）。**改动的语料文件：无；底库仍 b41**（不改底库）。配 manager ≥0.8.x。用法：书配置 `glyph_candidate: {enabled: true, font_rerank: max}`，要先 `guji font fetch`（8 个字体档要齐）；全唐文金标首位 69.0→83.9、前3 88.1→96.1，史記无增益所以按书开；康熙体（TypeLand）授权待定，可用 `font_rerank_fonts: "iming,jigmo,genmin"` 去掉。无缺省改动，不需要书层旧值。

- PATCH（12-15，CV3）：3c `glyph_candidate` 加可选 `font_rerank: max`（缺省关、不进指纹）：前 `font_rerank_k`（30）名对 8 个字体档各算余弦、取最大重排，只改前 K 的次序，不改召回，分仍是各字自己的 r5 余弦；`font_rerank_fonts` 可选字体子集。code_deps 补 `font_candidates`、`synth`。

## [0.11.7] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.6 切＋cherry-pick 本版两条改动（cut_gate 新旗、row_segment.roster_title_dp，均缺省关）。指纹变更：无（关着逐字节同，已登记 code_equiv，后汉书 09 册 8 页）。

- PATCH（12-15，CV2）：`row_segment.roster_title_dp`（缺省关，不进 dump）：题名列（走职名分支、整理本单段普通字、6–9 字）块高偏离字形期望（后汉书册09「書」被劈成聿｜日、百官志第二十六、欽定四庫全書）时，按整理本字数全列 DP 重切（切线行墨低＋块高偏离期望平方罚，一二三期望矮），代价低 15% 且紧框后有变才用。册09 p111、135 开后 3 列题名列全部修好，其余页不变。书层写 `params.row_segment.roster_title_dp: true`（页要在 page_kinds.roster 里）。
- PATCH（12-15，CV2）：出口闸 `cut_gate` 加两条书级旗（Sheldon 经 WYG 后汉书标注页第1批）：`jiazhu_seam_off`（夹注 a／b 中缝偏离字带中线中位 > 比例）、`height_dev_lo`／`height_dev_hi`（正文字格高 ÷ 列内中位出区间旗 `cell_height_dev`，`height_dev_min_n` 5）。缺省 0＝关、关时不进参数 dump，只加旗不拦。后汉书两批金标上格高 [0.69,1.45] 命中错列 9/39，中缝偏中线 0.08 起无命中，不建议开 jiazhu_seam_off。

## [0.11.6] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.5 切＋cherry-pick 58e2acd5、134fa014（cell_shrink.jiazhu_empty_half，缺省关）。指纹变更：无（关着逐字节同，已登记 code_equiv）。

- PATCH（12-15，CV2，三国志 13:186:4 UidMissing）：重新加回 `cell_shrink.jiazhu_empty_half`（缺省关，关时逐字节不变，已登记 code_equiv）：Step3 认下的夹注格（含抬头格 -1a/-1b）两半墨都不够时，照 Step3 半边号发空格，不再留不带 a/b 的整格实例（land 按 -1 查字格身份账找不到）。此前 1099b469 加了又被 c9f35f92 撤，这次附复现：三国志 13 p186 c4 slot -1 版框线残墨。

## [0.11.5] - 2026-12-15

> 发版说明（CV3，CV0 定）：PATCH，从 v0.11.4 切＋cherry-pick 2249632f、26e0c4f8（模型表登记文渊阁组共用按对分类器 `pair_clf_wyg`，group/wenyuange，只当证据）。不改任何 Step 代码，产物指纹不变；配 manager ≥0.8.x，底库仍 b40。起因：文渊阁组配置 `stages.pair.model` 已指 `models/pair_clf_wyg/pair_clf.json`，v0.11.4 模型表里没有这一行，後汉书等全册重跑在 prep 报 GlyphMatchParams 找不到模型。pair_clf.json（sha 2c1bb7e9…、388,470 字节）已在 R2，`guji model fetch` 取回核对一致。以后组配置挂新模型前先发版。

- PATCH（只加模型表行；Agent 线 12-15）：登记 `pair_clf_wyg`（`core/model_pack.py` Kind、`config/model-registry.json`、`config/model-provenance.json`）。

## [0.11.4] - 2026-12-15

> 发版说明（CV2）：PATCH，从 v0.11.3 切＋cherry-pick 80611c38（row_segment.layout_off_pages，缺省关）。指纹变更：无（关着逐字节同，已登记 code_equiv）。

- PATCH（12-15，CV2）：新增 `row_segment.layout_off_pages`（缺省空＝关，关时不进哈希、逐字节不变，已登记 code_equiv）：按页关逐列格位表，列出的页纯几何切（汉书 13／11、06 整册去表有的页变好、有的变差，要按页挑）。

## [0.11.3] - 2026-12-15

- PATCH（新书级参数 `border_detect.fat_edge`，缺省关、不进参数 dump，缺省逐字节不变；CV1 12-15，全上古文 001 p161 页边列贴黑边带列线偏斜）：页边版框线落在粗外条上时倾角由噪声定（p161：0.0172 对细界行 ~0.004），列窗列底偏 70px 削字；开了改用细界行中位倾角，网格模式再对「条中心／内缘」两种排槽各验一遍取验上多的。001 全册 A/B：176 页 74 页有线变动、插值线条数多数持平或减少；指纹变更：border_detect 代码已登 code_equiv（001 十页关时逐字节同）。
- PATCH（12-14，CV2，汉书升档 12:4:8、15:26:1 整列错位一格）：`row_segment` 逐步切（`jiazhu_step.apply`）后加碎条守卫 `_step_guard`——仅 `forced_jz_net_veto` 开着时生效：整理本说有夹注、图上却是大字（或夹注行数对不上）时，逐步切把几格压进一两格高，切出格高不到 0.55 格的碎条、其后格号整体错位；出现切前没有的碎条就退回切前（旗 `jiazhu_step_sliver`）。夹注行格高实测 0.83–1.16 格（汉书 12/13/15/32/35/05 册 26902 个 a 半格），守卫只动 12:4:8、15:26:1、15:121:1 三列。`forced_jz_net_veto` 关时逐字节不变（已登记 code_equiv）。
- PATCH（两个新书级参数，缺省关、不进参数 dump，缺省逐字节不变；CV2 12-14 全上古文）`row_segment.slots_frame_period`：`uniform: false` 的列按版框高÷格数当周期（题署小字列 34 字格高畸形）；`row_segment.head_frag_fold`：首格只有一小截字头时把首条内线抬到字头之上（005:86:7 空首格被当字格）。

- PATCH（书级参数，缺省空表、不进参数 dump，缺省逐字节不变；CV2 12-15 全上古文题署列）`row_segment.slots_scale`：`uniform: false` 列按格数查表给逐格目标高度倍数，DP 间距项换成 lam·(g/P−倍数)²，倍数<1 的扁字格（「一、二」）下界随之放宽。17 列盲标留一法（半强度）：内部切点偏差<45px 12→13、无变差；全强度会让个别列变差，不建议。

## [0.11.2] - 2026-12-14

> 发版说明（CV0）：PATCH，从 v0.11.1 切＋cherry-pick 04f5d51f、5a298b05、36a8dbd3、297d4f37、dda609cd。只动 bench、安装脚本与 Wiki，**指纹对 v0.11.1 0 步变**，各书不用升。底库仍 b40。为 v0.11 护栏重跑。

- 修（v0.11.0 护栏 cut-lattice-cover 全书 FileNotFoundError）：切字 bench 的子进程把 `GUJI_CACHE_DIR` 钉到冻结工作区 `pred/ws/cache`。执行机给每张单设了共用缓存目录（manager jobs runner 12-09 起），管线把列图写到那里，打分读 `pred/ws/cache` 找不到，还可能串用别的单的旧缓存。
- 修（CV4）：decide-rank 补册清单，非史記书报 no_gold，不再因取不到语料崩。
- read-rare 缺索引提示补 `guji font fetch`（CV3）。
- install_release：不再用 cv 入口跑 corpus fetch（是 manager 命令），改提示装 manager 后 `guji corpus fetch`。
- Wiki 按 v0.11 整体重改（随本版进 main 同步）。

## [0.11.1] - 2026-12-14

> 发版说明（CV0）：PATCH，从 v0.11.0 切＋cherry-pick a5eab9a（align_ref 整页错一列）。配 manager v0.8.x 不变。
> - **指纹变更：align_ref 起过期**（align_ref、cell_state、char_decide 三步哈希变，后两步是因为引用 align_ref_coord 模块；代码变；只有整页错列的页产物变，正常页逐字节同，L1，已出包不用重跑、不必升钉）。底库仍 b40。

- 修（后汉书册 30 p53/p58/p18/p114 等约 250 格误记 seg_defect／seg_page_unaligned）：逐列本按半叶头定位（页钉位／邻页／逐列本定位）后新查 `leaf_col_shift`：每列在半叶对应行的上一行／本行／下一行里挑明显最像的一行投票，±1 票 ≥3 且占投票列 ≥0.8 → 判「整页错一列」，整页不配坐标字，所有列退回新原因 `COORD_COL_SHIFT`「页图与整理本半叶错一列（疑拆页偏移）」，coord_note 写明方向与票数。根因是半叶拆页偏了一列（一侧裁掉整理本一整列、另一侧多出空列），不是夹注混排；该页要重拆，不按错位硬配。后汉书 32 册扫出 18 页；p18 原先按错行配出的几列坐标字一并撤掉。

## [0.11.0] - 2026-12-14

> 发版说明（Web，Sheldon 令「cv manager 都升一次 minor」）：MINOR，从 dev 切，**需 manager v0.8.0 同期**（册名统一）。含本版新加的：读口不采信 events/ 里 confirm 旧镜像（text_decision 切换收尾）。其余见下各条。
> - **指纹变更：row_segment、align_ref、char_decide、cell_state、group_decision、glyph_near、glyph_vis、glyph_analyzer、decide_gate 起过期**（随 dev 上攒的改动：册名统一、组层带模型、row_segment／char_decide 等；不登 code_equiv）。出过 v0.1 的册不重跑，只标过期。底库仍 b40。

- PATCH（12-14，Web，text_decision 切换收尾）：有 `decisions/` 的数据目录里，`EventLog.read`／`read_cached` 与 `core.event_files.iter_event_records` 不再采信 `events/*.jsonl` 里的 `kind=confirm` 行（events 表旧行镜像，含 text_decision 已删的 6,905 行）；`raw=True` 不动，没切的目录不变。
- PATCH（12-14，QTW 4a 试跑，问题清单 #2）：`guji --version`／`-V` 等同 `guji version`（原来 argparse 报「unrecognized arguments」）。只改入口 cli_v2，不碰 Step，产物不变。
- MINOR（12-13，Agent，GUJI-789 册名统一标准，用户 12-12 定不再向后兼容，**需 manager 同期**）：读事件不再把旧册名换成新名——中心库里北行、朱楓林集、脉经、殿本事件的旧册名已一次改写成新名（manager `ops.rename_volume --events`），`iter_event_records`／`EventLog` 删掉旧名换名，`volume_alias` 删 `alias_event_dict`。没删的：字形库实例 id 不透明、还带旧册名，`lookup`／`match` 仍用 `alias_map`／`rename_key`。12-13 用户点头后一并删了切分格位表/钉位表读取（`row_segment`、`row_segment_pagemap`）的旧名兼容：这两个是 Step 模块，**各书 row_segment 起指纹判过期（只改表读取，产物内容不变，不必重跑）**。
- MINOR（12-12，Agent，待办 #38）：组层带模型——`config/groups/*` 下的模型文件（pair_clf、book_prompt、l2／l2model、book_knn、各 *_shape、near_knn 等）本书数据目录没有时，回落到所属配置组的只读副本（`borrowed_root('group-<组>')` 下同名路径），书里有则盖过组里的；新 `book_config.group_data_root／data_roots`。没入组或组里没文件时行为与旧逻辑逐值相同。**限制**：`glyph_near.groups.*.methods` 组层仍禁写（挂法仍要写进书里）；组副本里的文件内容不随 `group-<组>@N` 版本钉住（靠各步指纹里的表内容哈希）。glyph_stages 合算哈希已按构造登记等价；其余 seed_admit_groups／near_methods／prompt_template 等模块指纹变了，发版时要按 code_equiv 流程确认或接受各书重算。
- PATCH（12-12，Agent，待办 #11）：`seg_screen_run.screen_book` 的 counts 新增 `layout_prior_missing`（册配置点了格位表却读不到）、`pins_read_failed`（读 manual-cells 失败），summary 同步注明，manager `seg check` 据此报错不再静默。只加计数，产物不变。

## [0.10.73] - 2026-12-14

> 发版说明（CV0）：PATCH，从 v0.10.72 切＋cherry-pick 126698e9（char_decide 页头计数重算）、4a14baf5（CV2 row_segment.forced_jz_net_veto，缺省关）。
> - **指纹变更：char_decide 起过期**（char_decide、cell_state、group_decision；修页头计数的行为改变，不登 code_equiv）。出过 v0.1 的册不重跑。底库仍 b40。汉书书层开 `params.row_segment.forced_jz_net_veto: true` 的册 row_segment 起按参数变重跑。

- 修（汉书 28 p56、29 p36／p43）：char_decide 页头 n_auto／n_review 收尾时按各格最终放没放行重数（n_excluded 不动）。此前 3a 看图放行的页页头多算 1 个放行、少算 1 个待审，总数不变。
- PATCH（12-14，CV2，汉书 23 p5–7 正文大字被误切成夹注半格）：新增 `row_segment.forced_jz_net_veto`（缺省关，关时不进参数哈希、逐字节不变，已登记 code_equiv）：格位表（daizhige）说夹注、单格判据量不出缝、`jiazhu_net` 判大字 ≥0.9 的格不走强制拆夹注。根因是 daizhige 格位表在页缘半列没认出的页上整体错一列。汉书 23 整册 A/B：只动 p5–7 的 14 列（看图全修对）、其余零变化；02/26/06/01 隔页抽样共 4983 列只 3 列变、全是修对。配 manager `guji seg pin --whole`（夹注 a/b 并回整格）。

## [0.10.72] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.71 切＋cherry-pick 19a25df7、8a83ea52（groups/release_gate 按用户 12-13 定的 3a 新口径：高置信即放含 ref_gap，中置信≥1、低置信≥2 证据，diff_hold 全置信度拦；ctx_release_gate strong 按高置信放、非 strong 按中置信要证据）。配 manager 含 587d2336 的版本。另带 f89e95ac＋872efd8d＋cf12bdfa（wenyi.json：千干 global mixed 进 A 档，用户 12-12 特批；戍戌进混用组，用户 12-13 定）。
> - **指纹变更：glyph_analyzer 起过期**（glyph_analyzer、char_decide；用户定口径，计划内）。出过 v0.1 的册不重跑。底库仍 b40。

- 混用字组登记表（`config/near_groups/wenyi.json`）加 `qg` 千干：global mixed（先全唐文，12-12 推广所有书），sheldon 12-12 特批进 A 档；只配置，不改代码。

## [0.10.71] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.70 切＋cherry-pick 99fd413c（CV2 column_warp.edge_expand_min，缺省 0 关；脉经 GUJI-788 书层开 edge_expand 0.03＋edge_expand_min 0.012）。
> - **指纹：对 v0.10.70 0 步变**（code_equiv 已登，脉经册 2、4 多页逐字节同）。底库仍 b40。书层开的册 column_warp 起按参数变重跑。

- PATCH（12-13，CV2，脉经 GUJI-788）：`column_warp.edge_expand_min`（缺省 0＝沿用 0.003，关着逐字节同）：外扩只对越界量够大的列做。脉经 5 册 22 页 A/B：25 列有变，多为左偏旁／夹注子列被窗沿切掉的格变整（荆、損、5:46 虫蛀页夹注），个别 2:18:3 小退；建议脉经书层 `edge_expand: 0.03` + `edge_expand_min: 0.012`，不开 `side_cut_keep_blobs`（会把「重」劈两格）。指纹变更：column_warp 起（代码变，已登 code_equiv 待证据）。

## [0.10.70] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.69 切＋cherry-pick 07cf5786（CV2 row_segment.roster_dense_refit **缺省开**：题名列粘连带匀切把「書」劈成上下两框时按整理本字数全列 DP 重切）、3fb0b25a＋0464a3a8（roster_em／roster_cols 疏排题名列，缺省关）。
> - **改缺省把关（CV0）**：后汉书 03 p2、06:175:2 修好（看图确认）；史記 02 写本 14 个 roster 页 32 列开关两臂逐格 y0/y1 相同；晉書 02 九页正文 row_segment 逐字节同。
> - **指纹变更：row_segment 起过期**（行为改变，不登 code_equiv）。出过 v0.1 的册不重跑；要修题名列的册从 row_segment 起局部重跑。底库仍 b40。

## [0.10.69] - 2026-12-13

> 发版说明（CV0）：PATCH，从 v0.10.68 切＋只加 code_equiv 两行登记，代码与 v0.10.68 相同。
> - **指纹：`char_decide`、`decide_gate` 回到 v0.10.67 的值**（`check_fp_change --base v0.10.67` 0 步变）。从 v0.10.67 或更早升上来的册不因 text_decision 切换过期；在 v0.10.68 上跑过这两步的册，升到本版后这两步按指纹再判一次过期（产物逐字节同，重跑结果不变）。
- PATCH（12-13，CV0）：`core/code_equiv_entries.jsonl` 登 `feedback.lookup`、`feedback.events`。证据：汉书册 32 22 页（含该册全部 19 个有人裁定字的页）char_decide、decide_gate 对 v0.10.67 逐字节同；读 db pull 后新布局（confirm 只在 `decisions/`）同样逐字节同，拿掉 `decisions/` 的对照组这 19 页全变。

## [0.10.68] - 2026-12-13

> 发版说明（Web）：PATCH，从 v0.10.67 切＋cherry-pick CV0 的 text_decision 提交（d6202f4f、15460cc0、4a74fbdc、77eaa191、7fff8710、9ce56f23、77d8b560），**不带** dev 上 07cf5786 roster_dense_refit 等 row_segment 改动、组层带模型（MINOR）、wenyi.json 改动。
> - **指纹变更：`char_decide`、`decide_gate` 起过期**（text_decision 切换：这两步新增 `core.decision_rows` 依赖；读取结果与旧路径逐行等价、已用 324,500 行全量往返对照 events.raw 0 差异，但未能在云端用真书逐字节证产物同，故未登 code_equiv，随统一重跑；12-16 前 CV0 可补登记）。其余步指纹不变。
- PATCH（12-12，CV0，单字决定搬中心库 text_decision，配 Worker v0.1.30 与 manager v0.7.152）：新增 `core/decision_rows.py`（text_decision 行⇄events 事件字典，`_ev` 信封原样还原）、`core/event_files.py` 并读 `decisions/<册>.jsonl`（`db pull` 落）与 `events/`（同 id 不重复）；`EventLog.append` 在已有 `decisions/` 的数据目录把 confirm 写进 `decisions/pending/<批>.jsonl`（db push 由 manager 提交到 Worker）；`WorkerSource.submit_decisions` 批量；CV4 脚本读 confirm 改走 EventLog。数据目录里没有 `decisions/`（没 db pull 过）时行为不变。

## [0.10.67] - 2026-12-12

> 发版说明（CV0）：PATCH，从 v0.10.66 切＋cherry-pick 7a93a151（QTW：is_ref_missing 补 ⬤▲，Kanripo 全库符号普查 ■ 1461、⬤ 852、▲ 714 处都是缺字标记）。紧跟 v0.10.66，受影响的册直接升到本版一起重跑。
> - **指纹变更：align_ref 起过期**（同 v0.10.66）。出过 v0.1 的册不重跑。底库仍 b40。

## [0.10.66] - 2026-12-12

> 发版说明（CV0）：PATCH，从 v0.10.65 切＋cherry-pick a49ee128（QTW：彻底修 Kanripo □ 当真参校字，参校缺字判据收成 utils/gap.is_ref_missing，GAP_CHARS 加 □）、de82c9e2（seg_screen_run 缺列图计数键）。
> - **指纹变更：align_ref 起过期**（align_ref、context_decide、cell_state、group_decision、char_decide；作者原写 cell_state 起，实测 align_ref、context_decide 也变）。用 Kanripo 参校的册受影响要重跑；出过 v0.1 的册不重跑。底库仍 b40。
> - 不带 dev 上 roster 题名列重切（07cf5786 缺省开等，待两版式证据）。

- **PATCH（QTW 12-12，彻底修 Kanripo □ 当真参校字；动 seed_admit 依赖的 utils/gap、decide，cell_state／char_decide 起过期）**：参校缺字判据收成唯一入口 `utils/gap.is_ref_missing`（〓▣**□**、■ 等方块、缅甸文占位、私用区码）；`GAP_CHARS` 加 □，`is_gap("□")` 为真；`char_decide_reasons.ref_missing`、`align_ref._is_lacuna` 改走它；`decide._ref_placeholder_norm` 现在文本对位（`text_refs`）与坐标对位（`coord_refs`）都过，■／私用码→〓、缅甸文→▣。此前 12-11 修复只补了待审原因标签，seed_admit 放行通道（用 `is_gap`）仍把 □ 当真参校字。出过 v0.1 的册不重跑，走局部重跑或 relabel。

## [0.10.65] - 2026-12-12

> 发版说明（CV0）：PATCH，从 v0.10.64 切＋cherry-pick cd7a3386、43414f11（CV4：edge_pair_follow_ref 缺省开，修脉经刻形糓被 edge_pair 按字频放成穀）。
> - **改缺省把关（CV0）**：只在 follow_ref_variants 开（照录参校本）的书生效；脉经 2–6 册 edge_pair 48 格中 25 格改放整理本形（輙輒、癎癇、糓穀、荅答、癃𤸇等），AI 看图均＝整理本形（鼔鼓 1 格存疑挂待审）；史記写本、全唐文、殿本 0 变（离线复算）。
> - **指纹变更：cell_state 起过期**（cell_state、group_decision、char_decide）。出过 v0.1 的册不重跑；脉经已出 v0.1 的 4 格走人裁或局部重跑。底库仍 b40。
> - 不带 dev 上 07cf5786 roster_dense_refit（缺省开，待两版式证据）等 row_segment 改动。

- **PATCH（CV4 12-12）char_decide `edge_pair_follow_ref`（缺省开、不进参数 dump；seed_admit_lanes 改了，char_decide 起过期）**：照录参校本异体的书（`follow_ref_variants` 开），`edge_pair` 暂归一放整理本字、不按字频换成另一形；简体／新字体仍按字频。脉经 v0.10.61 重标后 3:46:12:12、4:9:1:3、4:56:6:11、4:66:10:8 刻形糓被放成穀（edge_pair 取高频形）。出过 v0.1 的册不重跑，要改正的格走裁定或局部重跑。脉经 2–6 册包复算 25 格 edge_pair 由字频形改整理本形，史記四册 0 格，全唐文／殿本 0 变。

## [0.10.64] - 2026-12-12

> 发版说明（CV0）：PATCH，从 dev ddf77ae2 切（QTW 要）。带 ddf77ae2（CV3 形近字组登记表：全唐文 ref_ocr_diff 区分对 玉玊 褎裦 謺曡 陁㢮 鶱騫 迴𮞉＋毌母 睢雎，重生 near_groups/v2）、99cb90b9（𠎝𠍴𠌤 三对 shape_pairs）、796708b0（cut_gate.edge_ink_min 旗 cell_edge_ink，缺省关）、19ab5734（cut-2d 登记三国志、後汉书金标）。
> - **指纹：对 v0.10.63 0 步变**；底库仍 b40。near_groups/v2 不进指纹，要用新区分对的册（如全唐文）glyph_near 起带 --force 重跑。

## [0.10.63] - 2026-12-11

> 发版说明（CV0）：PATCH，从 dev 895871c7 切（不带其后 99cb90b9 near_groups 全唐文三对，随下版）。
> - **夹注嵌套小注坐标（Sheldon 12-11）**：格号后子列路径可写 0–2 个字母（`6ba`＝外层左行里嵌套小注的右行），读序递归，人钉 manual_cells 可钉两层；自动切分不变。规矩见 `doc/design/夹注嵌套小注坐标.md`；配 guji-format char v0.7／cord v0.3、manager 随后 PATCH。代码等价：keben 冻结页 1–3 raw→cell_shrink 63 产物逐字节同，已登 code_equiv。
> - 8c67a776（QTW）：ref_missing 认 □（Kanripo 阙字占位），归 ref_lacuna。
> - 945b48f6／4368574c：char_decide、extractor 性能（逐位不变，code_equiv 已登）。
> - **指纹变更：只 char_decide 过期**（8c67a776 待审原因口径，计划内；出过 v0.1 的册不重跑）。底库仍 b40。

## [0.10.62] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.61 切＋cherry-pick db853bee＋ae6a5da4＋0a5bafc2（CV4：机器≠参校不盲二选一放行，`seed_admit.ref_diff_blind_hold` **缺省开**；参校本质量档 ref_quality_tier 缺省 very_high＝旧行为）、c3a76f26＋de7f7375（frame_detect 兜底收窄，缺省关，CV2 康熙 03 全 88 页登 code_equiv）。
> - **改缺省把关（CV0）**：两版式 decide small 前后对比——全唐文刻本两臂逐项相同（n=5354，human_leak 0）；史記写本关臂 #24646／开臂 #24645 质量指标逐项相同（n=2935，wrong_admit 0，human_leak 0）。殿本无金标未比。分级 L1（放行闸只收紧不放宽，已出 v0.1 的册不重跑）。
> - **指纹变更：glyph_analyzer 起过期**（glyph_analyzer、cell_state、group_decision、char_decide；release_gate 签名与缺省改变，计划内）。底库仍 b40。

- PATCH（12-10，CV4，Sheldon 令：全唐文「机器字≠参校字」金标回测经验推广全书）：①`seed_admit.ref_diff_blind_hold`（**缺省开**、缺省值不进参数 dump）：AI 放行闸（`ruling_release_gate`、`ctx_release_gate`）的 B 档遇「机器首选≠整理本字、不同义、不同组」时，AI 字只是二者之一＝盲二选一，不放、留人审（`release_gate_hold`，原因 ref_ocr_diff）；同组（形近字组、日曰己已巳千干）与同义异体不受影响。`groups.release_gate.release_gate／ctx_release_gate` 加 `diff_hold` 参数（缺省 False，manager 共用同签名不受影响）。②`seed_admit.ref_diff_hold_channels`（缺省空＝不动、不进 dump）：书级列出的放行通道在机器≠整理本且非同组时降回待审，doubt `ref_diff_hold`＋`replace_align`。说明与通道盘点见 `doc/4-定字/参校不同字放行规矩.md`。已出过 v0.1 的册不重跑。

## [0.10.61] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.60 切＋cherry-pick a09b2c43（CV4 L01 同字异码位折叠，`manager_api.variants_of`，配 manager 随后的 PATCH）、2968e00c＋8dab754a（end_rule_trim.ext_top 横带骑边／并集补认，缺省关）、18dbcde8＋e1c6fb34（CV3 字对关系表：榖穀 C→V、补 𬒳被 V、㸔看 V，重生 near_groups/v2）。**配底库 b40**：钉 b39 及更早的册先 `guji corpus pin` 改钉 b40。
> - **指纹变更：只 char_decide 过期**（L01 待审原因口径，计划内；出过 v0.1 的册不重跑，走重标）。ext_top 两笔晉書 02 九页 cell_shrink＋cut_gate 逐字节同，已登 code_equiv。用 pairkind 的册语料判过期（v0.1 不重跑）。
> - 不含 db853bee／ae6a5da4（待第二种版式用例）。

## [0.10.60] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.59 切＋cherry-pick dev 上 9 笔；**配底库 b39**（31f47a77 改了底库常量 NEVER_MATCH_FAMILIES）：钉 b38 的册在本版起跑会被拒，各执行线程先 `guji corpus pin` 改钉 b39。
> - **指纹变更：glyph_near 起过期**（glyph_near、align_ref、cell_state、group_decision、char_decide、decide_gate；13 对禁配＋待审原因校准，计划内）。出过 v0.1 的册不重跑，要见效的书走重标。cell_shrink、cut_gate 三个新开关缺省关，晉書 02 九页逐字节同，已登 code_equiv。
> - 带：31f47a77 形近字组手工否决新增 13 对（袷祫、户戶、褎裦等）；b2588826＋d98e8c2e＋3efa70b8 待审原因校准与 manager 同步（C01 stage_missing、P01 细分写 pending_reason_kind，ref_corpus 已撤；配 manager 含 593fa7f8 的版本）；0ac07ced＋0e15ec03 align_ref 页级补位（缺省关）；c81648d0 cut_gate.wide_pair_hold、7cffbf68 quality_hold_ring_min、a2327d79 end_rule_trim.ext_top（均缺省关）。
> - **不含** db853bee（ref_diff_blind_hold 缺省开，待第二种版式用例）及依赖它的 ae6a5da4。

- PATCH（12-11，Agent，Sheldon 令）：`char_decide_reasons` 与 manager 待审原因校准同步（见 guji-manager 0.7.x changelog 片段 pending-reason-calibrate-1211）：①刻例数读不到、带 lib_miss 的格落新码 C01 `stage_missing`（owner CV4，进 `FINAL_PENDING_REASONS`，detail `glyph_db:<参校字>`），不再落 lib_unrecognized；②并格判据收紧为宽高比 (1.6, 3.0] 且框高 ≥0.7×本页同类格中位数；③机器字＝参校字＝库首位且分 ≥0.95 的格不归 seg_defect；④lib_miss＋replace_align 的读坏格归 ref_ocr_diff；⑤evict_review 判为 X06 `evict_recheck`（owner CV3，cv 不写）。`ops/pending_reasons.json` 重新导出。会让 seed_admit 产物指纹变化（pending_reason 字段内容变），各书要重标才见效。

## [0.10.59] - 2026-12-11

> 发版说明（CV0）：PATCH，从 v0.10.58 切＋cherry-pick CV3 53611513 与去读口兜底四笔；**不含** dev 上 31f47a77（改底库常量 NEVER_MATCH_FAMILIES，要出 b39，另发）、db853bee（ref_diff_blind_hold 缺省开，待两版式用例）、ae6a5da4、align_ref 页级补位。配 manager 含去读口兜底（GM2 gm2/drop-level-fallback-1211）的版本，中心库 events.level 同日迁移。
> - **指纹：对 v0.10.58 0 步变**（char_decide_reasons、feedback.events 已登 code_equiv，晉書 02 九页逐字节同）；底库仍 b38。
- PATCH（CV3）：预检——字形库真源有刻例而 glyph.db 缺失／0 字节／无刻例时拒跑；收尾读不到库时打日志。
- PATCH（GM2 方案，CV0）：**去读口兜底**：`event_level` 对没写 `payload.level` 的事件不再按 actor 推人裁，只有人授意批表算 human，其余 None；note 三类在认 level 之后给 None。中心库只读核 0 行变（缺 level 而算 human 的 236 条全在批表）。测试夹具用 `tests/helpers.make_event_h` 补 level。

## [0.10.58] - 2026-12-10

> 发版说明（CV0）：PATCH，从 dev 切，QTW／GM2 要（待审原因标签修正）。配 manager 含 287a0fa（R04）的 PATCH。
> - **指纹变更：只 char_decide 起过期**（char_decide_reasons 是它的 code_dep）；重算只改待审原因标签（pending_reason／detail），不改放行与录文。各书从 char_decide 起重标由 GM2 安排；出过 v0.1 的册是否重标按 GM2／Book 口径。
- PATCH（QTW 12-10）：收尾待审原因对齐 manager T27：并格（宽高比>1.6）先判 seg_defect，符号格先于碎片判，align none_cols 列算无参照；库刻例数读不到时不再标 lib_missing（改 lib_unrecognized），真 0 例才 lib_missing。
- PATCH（Sheldon 12-10 同意）：待审原因副本加 R04 `ref_none_solo`（无参校本·单证据），收尾直接写。

## [0.10.57] - 2026-12-10

> 发版说明（CV0）：PATCH，从 dev 切；指纹对 v0.10.56 0 步变（c3c0246d 已登 code_equiv）。各书不用升，用 `row_segment.jiazhu_pair_wide_aspect` 的书（全唐文）升。
- PATCH（CV2）：`jiazhu_pair_wide_aspect` 拆并排两字时，中缝须几乎全白，笔画相连的宽单字不拆（QTW 115:62:7「遺」误拆）；缺省关逐字节不变。
- PATCH（殿本）：uid_cover 认册看 target.book／key、payload.cell、文件名册号（别册裁定不再拦本册）。

## [0.10.56] - 2026-12-10

> 发版说明（CV0）：PATCH，从 dev bfe82e2e 切（含 v0.10.55 补丁线合回的内容）。配底库 b38、manager 当前 dev。
> - **指纹变更：只 cut_gate 起过期**（新旗 cell_end_frame、cell_aspect_ring、cell_wide_pair 进产物）；其余改动全是缺省关的开关，column_geometry、row_segment、cell_shrink、char_decide 在晉書 02 九页对 v0.10.54 逐字节同，已登记 code_equiv。出过 v0.1 的册只标过期，不重跑。

- PATCH（12-10，CV2，QTW 夹注并格）：`row_segment.jiazhu_pair_wide_aspect`（缺省关、不进 dump）＋cut_gate 新旗 `cell_aspect_ring`／`cell_wide_pair`（只打旗，随 cut_gate 一起过期）。
- PATCH（12-10，CV2）：`cell_shrink.frame_detect`（缺省关）整列找八角书名框／圈并抹线，开时 char_index 每格多可选 `in_frame`；只殿本书层开。
- PATCH（12-10，QTW／Book T31）：`seed_admit.hold_keep_ref_agree`（缺省 0 关）：机器＝参校且库首位字＝放行字、cov ≥ 阈值的格，字框外来墨闸不降回待审；撤库闸的同类豁免拆成独立开关（Sheldon 11-09 撤库重审规矩，开前要他点头）。
- PATCH（12-10，CV3 GUJI-784 T14）：符号自动放行缺省名单改由 `config/symbol_admit.tsv` 派生，缺省值逐字相同。
- **指纹变更（cut_gate 起过期，flag 只记不拦；CV2 12-10，Sheldon 看到全唐文 054 册 p171／p178 夹注列尾「一」框带着下版框线）**：出口闸新格旗 `cell_end_frame`（`cut_gate.end_frame_rows`，缺省 1＝开，写 0 关，缺省值不进参数 dump）：列首格上沿／尾格下沿，框里从列端边连进来的版框线 ≥1 行记旗＋`cells_foreign[].end_rows`，量法抽成 `seg.end_rule.end_frame_rows`，与 `cut-tb-frame` 尺子、`cell_shrink.end_rule_trim` 同一把（`cut-tb-frame` 数不变）。为什么：原有规则旗（cell_frame_ink／cell_frame_line）看框外的墨与穿出框两边的横线，在 054 册 cv0.9.4 旧包的 278 个带框列端格上只抓到 109（39%），夹注半格宽的框尤其漏；新旗在同一批上抓到 277。**这不是修切分**：带框的字框要靠 `end_rule_trim`（v0.10.32 起缺省开）重切才掉；书层钉在 cv 0.9.4／0.10.15 的册（全唐文 031–060、121–248）没有它。
- **新参数 `cut_gate.end_frame_hold_rows`（缺省 0＝关，不进参数 dump；CV2 12-10，CV0 同意全唐文书层试用）**：开了（如写 1）则带 `cell_end_frame` 且框线行数 ≥ 该值的列端格，char_decide 降回待审（`seg_defect`，细分 `frame_residue`，人裁格不动），与 `foreign_hold_nb` 同一条 hold 路；缺省关逐字节不变，已登记 code_equiv（cut_gate、seed_admit_cell_state，全唐文 054 八页）。书层只写 QTW、1–2 周后核查准（<0.8 撤）。
- PATCH（12-10，CV0，Book T24）：**配置组层可写 `codepoints:`**（几部书共用的码位归一，如汉书组 别→別、晩→晚、屛→屏、巻→卷）；垫在书级码位最底下：组 < `config/codepoints.yaml` < 基础配置 < 册 yaml < 运行覆盖，逐条覆盖。组里没写时逐位不变，0 步指纹变（L0）。
- PATCH（12-10，CV0，CV1 复盘要）：bench 预设组 `@layout-change`（第一步产物变更护栏：版面各 bench＋`cut-2d`、`cut-gate`＋新 bench `layout-dianben-sha` 殿本 border_detect 与 main 包逐字节同）；`guji bench run @layout-change --book <书> --job`。只动 eval，不动步骤指纹。
- **3d 读每列 manifest 的 `quality_keep`**（CV2 144dee0 起 cut_gate 记；旧产物无此键回落 `cellq_keep`）；指纹已登记 code_equiv，不过期（CV3）

## [0.10.52] - 2026-12-09

> 发版说明（CV0）：PATCH，从 v0.10.51 切，只 cherry-pick dev aa76c1aa（#2793）；**不含** dev 0137c995（col_kind 兜底，作者写明随下一个本来就让 column_geometry 过期的版本带）。配底库 b38、manager ≥0.7.108。
> - **指纹变更：只 cell_traits 一步过期**（L1：3d 是旁路产物，定字链不读它）。出过 v0.1 的册显示过期、不重跑；之后各书 process 时格子带上 cell-trait（Sheldon 12-09 要）。
> - 3d `cell_traits` 缺省全开（CV3）：`enabled`、`cellq`、`p_map` 缺省 true，`p_bands` 缺省 gold-random v1 分带表，`cellq_keep` 0.3。关＝书配置 `cell_traits.enabled: false`。
> - 没装 torch 或书里没开 `cut_gate.cell_quality` 时不拒跑：cellq 路记「未评」，回落 3d 自己的分。
> - 用例：刻本 晉書第 2 册 9 页每页 0.3–1.5 s（CV0），刻本夹具 3 页每页 0.06–0.09 s（CV3）；写本真书云端无产物未跑，沿用 11-30 基线（亮灯 0.4–2.2%），有产物的线跑 read-3d-vol 有异常 CV3 回退缺省。

- MINOR 倾向（指纹变更：cell_traits 起过期（check_fp_change 只此一步）；缺省改动，Sheldon 12-09 定，CV3）：3d `cell_traits` 缺省开（`enabled`、`cellq`、`p_map` 缺省 true，`p_bands` 缺省＝gold-random v1 分带表，`cellq_keep` 缺省 0.3 与 `cut_gate.quality_keep` 一致）。后面各书跑 process 时每格带 `cell_traits`（cut／border／residue／stain／merged／blank 原始分，已开 cut_gate `cell_quality` 的书另有 `split`／`foreign` 与 `defect`／`foreign` 的整册口径 p）。出过 v0.1 的册显示过期，不重跑。关＝书配置 `cell_traits.enabled: false`。
- **指纹变更（cut_gate 起过期；CV2 2026-12-09，Sheldon 令「设置全面打开，格子尽量多带 cell-trait」，CV3 要）**：出口闸字框质量打分缺省开。`cut_gate.cell_quality` 缺省 `cellq_v2`、`seam_mask` 缺省开、`quality_keep` 缺省 0.3→0.05（3d 才有整册口径的 p：<0.05 与 0.05–0.3 分得开）；每列 manifest 新键 `quality_keep`（打分时的值，有 `quality_model` 才落，3d 读它免两处配置对不上）。**不多拦格**：配置没写 `cell_quality`（用缺省）且没写 `quality_hold_cell` 时，拦截档缺省 0＝只打分不拦；配置显式写了 `cell_quality` 的书（文渊阁组、史記、脉经 2 等）`quality_hold_cell` 仍缺省 0.9，拦截行为同前。要关打分写 `cut_gate: {cell_quality: ""}`。`quality_sum` 仍只加 ≥0.3 的格。开着要 torch 与 `cellq_v2` 权重（`guji model fetch`），缺了整页失败（preflight 会拒跑，旧书需 `--allow-missing-deps` 才放行）。出过 v0.1 的册只标过期，不重跑。

## [0.10.51] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev cce399ef 切。配底库 b38、manager ≥0.7.108。
> - **指纹变更：cell_state、group_decision、char_decide 起过期**（seed_admit 参数缺省变）。**各书 seed_admit 参数变→显示过期，不重跑、不 rerun --stale**；出过 v0.1 的册照旧不重跑。
> - `seed_admit.symbol_shape` 缺省开 ○（CV3，GUJI-784，Sheldon 12-09 定）：粗圈放宽＋方圆判据，**只放 ○，其他符号仍送审；通道闸不变**。
>   端到端（缺省前后同参数 decide-bench，CV4 跑）：史記（写本，small 2935，#23330／#23337）、全唐文（刻本，small 5354＋qtw-new 264）outcomes 全同，wrong_admit 0、human_leak 0、翻转 0；影子数据 史記 358／汉书 2455／脉经 1373／全唐文 2117 真字口囗回日曰四判圈 0。脉经、殿本 01 补测由 CV4 跟，有异常走下个 PATCH 回退。材料 ai-team domain/CV/CV3/符号放行通用化-2026-12-09/现状盘点-v0.md 十八节。

## [0.10.50] - 2026-12-09

> 发版说明（CV0）：PATCH，从 v0.10.49 切，只 cherry-pick dev 4a4fae69；**不含** dev 9f6d732c（seed_admit 符号放行缺省开，等两版式端到端用例齐了另发）。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.49 0 步变**（缺省关时逐字节同；CV0 在晉書第 2 册 9 页补证 char_decide）。没开 quality_hold_alt 的书不用升。
> - `cut_gate.quality_hold_alt` 修回归（CV2）：选列时不压备选 hold，选定备选列后再补压。开了的书（wenyuange@13／@14）升这版后重跑。

## [0.10.49] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev b6d4947b 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.48 0 步变**（code_equiv 已登；row_segment 由 CV0 在晉書第 2 册 9 页补证）。**各书不用升。**
> - 新开关 `border_detect.snap_revert_straight`（KX，缺省关）：重定位候选几乎就是直线却被压线护栏拒掉时整条改用直线。
> - `cell_shrink.scratch_empty` 判据校准（CV2，缺省关）：半格只记细长竖条、整格只记撑满整格的扁条，一／二／○ 不再误记空（KX 报 47 格）。
> - `row_segment.thin_strip_fix` 开着时 `thin_strip_rev` 进参数 dump（CV2），以后改细条判据只让开了的书过期。

## [0.10.48] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev 96ca4753 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.47 0 步变**（缺省关，code_equiv 已登：汉书 01 10 页逐字节同）。**各书不用升。**
> - 新开关 `row_segment.thin_strip_fix`（CV2）：笔画分离字（二、三）被切出的细条挪格线并回。
> - 新开关 `cut_gate.jiazhu_lone_roster`（CV2）：雙行小注名单被切成单格时提示。均为汉书 01 书线报的切错。
> - big_head v8（KX）：短字头下方紧贴居中点群时并入（三点字头不劈半）；只开了 big_head 的康熙过期。

## [0.10.47] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev 125529db 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.46 0 步变**（缺省关，code_equiv 已登：史記 42＋汉书 02 逐字节同）。**各书不用升。**
> - 新开关 `cell_shrink.partition_head_keep`（CV2，缺省关）；`scratch_empty` 扩到整格细墨格（书名框上沿，殿本第3册 37:2）。殿本书层开后由 KX 跑第3册 A/B。

## [0.10.46] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev 71a629d5 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.45 0 步变**（两开关都缺省关，code_equiv 已登：史記 42＋汉书 02 逐字节同）。**各书不用升。**
> - 新开关 `cell_shrink.scratch_empty`（CV2，KX 报）：夹注半格细划痕记空；缺省关，殿本／康熙书层开。
> - 新开关 `cell_shrink.rebinarize`（CV2）：2e 读二值列图，缺省关。

## [0.10.45] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev b826896f 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.44 0 步变**（新开关都缺省关，已登 code_equiv；CV0 另在晉書第 2 册 9 页复核 char_decide 逐字节同）。**各书不用升。**
> - 新开关 `cut_gate.quality_hold_alt`（CV2，后汉书要）：备选切法列按备选框量质量分并拦，补后汉书 18 格里 8 格备选列漏拦；进组前由 CV2／WYG 先量 4 册备选列误报，按规矩带两版式用例再定。
> - `symbol_shape`（CV3，GUJI-784）：round_max 开时放宽粗圈只给闭合圈，断口弧仍按严格口径。
> - `cell_traits.p_bands` 分带校准表（缺省空，#2792）。

- PATCH（指纹 0 变，已登记 code_equiv；CV3 12-09）：3d `cell_traits.p_bands`（缺省空）——开 `p_map`＋`cellq` 时按分带表给 `defect`／`foreign` 写整册口径的 p（gold-random v1），`evidence.calibrated_keys`／`p_src`；缺省产物逐字节不变。
## [0.10.44] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev dade3a49 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.43 0 步变**（三条新开关都缺省关、已登 code_equiv：cell_shrink、char_decide 在晉書第 2 册 9 页逐字节同，align_ref 在全上古文 001／004 逐字节同）。**各书不用升。**
> - `cell_shrink.inner_frame_clip_pad`（CV2）：外扩只裁 padding、不裁压线笔画墨；CV2 建议之后 wenyuange 组开（改组配置另按规矩带两版式端到端用例）。
> - 新开关 `align_ref.anchor_neighbor`（CV4，SGW 要）：未锚定页借邻页外推，按书开；报告 ai-team domain/CV/A24/anchor-neighbor-1209/。
> - `seed_admit.symbol_shape_round_max`（CV3，GUJI-784）：方圆判据，方形口不当圈。

## [0.10.43] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev 85b0eb54 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.42 0 步变**（border_detect 改动已登 code_equiv：全上古文 001 8 页、晉書第 2 册 9 页 grid_pitch_auto 关时逐字节同）。big_head v7 只改 seg/big_head.py，只让开了 big_head 的康熙字典过期。**各书不用升。**
> - big_head v7（KX）：中缝两半大字（丽、門）、斜笔大字（乀）、带点大字（亠）。
> - 新开关（缺省关）：`border_detect.grid_pitch_auto`——网格模式按页实测列距，col_pitch 当先验（CV2）。

## [0.10.42] - 2026-12-09

> 发版说明（CV0，SGW 要）：PATCH，从 dev a093ea29 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.41 0 步变**（border_detect 代码改动已登 code_equiv：全上古文 001 8 页、晉書第 2 册 9 页 grid_text_fit 关时逐字节同）。**各书不用升**；全上古文按书层开 grid_text_fit 重跑。
> - 新开关（缺省关）：`border_detect.grid_text_fit`——无界行页格网开口段按文字投影谷重拟（CV2，SGW 全上古文）。
> - 其它：职名页判据跨书量表文档。

## [0.10.41] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev d7deeb36 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.40 0 步变**（row_segment 代码改动已登 code_equiv，晉書第 2 册 9 页 big_head 关时逐字节同）。只有开了 `row_segment.big_head` 的书（康熙字典）因 `BIG_HEAD_REV` 5→6 从 row_segment 起过期。**其他各书不用升。**
> - big_head v6：字头大字末笔长钩被认成 jiazhu_solo 时也并进大字（康熙 v03 p21「丏」等 7 列）。

- PATCH（`big_head` 开着的书；BIG_HEAD_REV 5→6，只让开了 `row_segment.big_head` 的书判过期；KX 12-09）：字头大字最下一笔（长竖钩）伸进下一格、被认成單行小注 `jiazhu_solo`（只占半宽）时，不并进大字，大字被切成上下两个框（sheldon 看整页发现，康熙字典 v03 p21 第 1 列「丏」）。现在 `_merge_big_heads` 把与大字区间重叠的 `jiazhu_solo` 格也算可并格。康熙字典 v03 整册 88 页只有 7 列（18/2、21/1、30/6、41/5、42/2、45/8、59/7）变，都是大字复原成一框、没有别处变动。

## [0.10.40] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev 8ef77fb0 切。配底库 b38（不变）、manager ≥0.7.108。
> - **指纹变更（3 步，check_fp_change 对 v0.10.39）**：char_decide、cell_state、group_decision 起过期——#2782 圈号○按符号放行（symbol_ref_blank／_from）改**缺省开**，所有书默认放（Sheldon 12-08）。出过 v0.1 的册显示过期属正常，不重跑。
> - **不过期**（code_equiv 已登，按书真实配置两本以上逐字节同）：cell_shrink（#2770 #2784 frame_strip 抹灰边、断开框，缺省关；殿本 01、全唐文 031、晉書 02）、row_segment（#2785 jiazhu_seam_snap，缺省关；康熙 v03 88 页、晉書 02）、cell_traits（#2767 #2789 cellq／p_map，缺省关；#2790）、glyph_match（#2764 整库嵌入盘缓存，冷启动全唐文 124 s→0.5 s）、column_warp（#2780 rebinarize，缺省关）。
> - **性能**：#2764 3a 嵌入盘缓存；#2777 读人裁每页 1.7→0.3 s；#2778 cut_gate、context_rank、glyph_near 按页并行；#2779 context_rank 拼批前向；#2776 decide-bench 起跑预检。
> - 新开关（缺省关）：`row_segment.jiazhu_seam_snap`、`column_warp.rebinarize`（KX 康熙字典书层开）。
> - 其它：#2667 page-type-special bench、#2771 seg_screen、#2772 premerge_check、#2773 switch_audit、#2774、#2775、#2781、#2783、#2786–#2788 拆分收尾第四批等（以 git log 为准）。
> - 规矩：12-08 起 cv、manager 不开 PR，直接 commit 推 dev（Sheldon）。

- PATCH（缺省关、指纹 0 变，code_equiv 登记；KX 12-09）：`row_segment.jiazhu_seam_snap`（缺省 0＝关）——夹注段里量不出缝、补进段的格（分类器 second_opinion／段端收编取墨中点缝）缝吸到上下 ±3 格量到的缝中位数（`jiazhu_split.snap_seams`）。康熙字典 v03：右行已空、左行一个字的格被中点缝劈成两半（速审 41 格）；34 页开 0.1 变 66 格，35 个人标错格全复原。同一开关下，段端紧挨着、两小字中间夹着书名框竖边量不出缝的格也并进段（`jiazhu_split.rule_split_cells`，13:5:1「丁｜子」）。
- PATCH（只加文档，指纹 0 变；12-09）：新增 `doc/参考/待删模块清单.md`：已搬 guji-manager、cv 里等下个 MINOR 再删的模块、删时要一并处理的测试与脚本。
- PATCH（只标注与 manager_api 改名单，指纹 0 变；12-09）：拆分收尾第四批——`feedback/llm_queue`（待裁清单）、`feedback/vis_queue`（看图待判）、`feedback/cell_image`（按格号取格图）在 guji-manager 有了自带一份（manager #2176），cv 这三份头部标注「下个 MINOR 删」；`manager_api` 删 `crop_cell`、`to_tl_box`、`llm_questions_of_page` 三个旧名，补 manager 搬走的代码仍要用的 cv 内部名字。
- PATCH（新增公开入口，不在任何 Step `code_deps` 里，指纹 0 变；12-09）：新模块 `ops/vis_ask.py`（`patch_for_ask`）：第三步 `glyph_vis` 离线 ask 取字块图的公开口，给 guji-manager 的看图待判队列用（它搬走 `feedback/vis_queue` 后不再碰 Step 私有名 `GlyphVisStep._patch`）。
- 新增（纯评测，不动 Step 与指纹；GM2 12-05 代 CV1）：原生 bench `page-type-special`（写本特殊版式页：表页／目录职名页召回＋未点名页判特殊页数），`eval/benches/layout.py`，复用 #2616 `detectors/special_page`；金标 dataset `page-type-silver/hanshu`（银标）；bench登记表加一行。
- PATCH（同步副本；GM2 12-09）：待审原因副本 `ops/pending_reasons.json` 补 manager #2174 新加的 `symbol_cell`（L06 符号格，owner GM2，不归第四步写），修 `test_pending_reason_enum` 对账红（各 PR 的 cv-tests 都红）。

- PATCH（指纹变更：cell_traits 起过期；3d 缺省关、没有书开着，实际无册受影响；CV3 12-08，#2767）：3d `cell_traits` 加缺省关的 `cellq`（cut／merged／split 取出口闸 cellq 头分，读 `row_segment_gate_manifest`；`cellq_keep`；证据 `evidence.cellq.state`＝scored／below_keep／unrated；新键 `split`）与 `p_map`（每格 `evidence.p_map`，校准前＝原始分，`calibrated=False`）；只在开时进参数指纹，新增可选字段、旧产物读回不变。

- PATCH（纯工具，指纹 0 变；CV0 12-08 优化清单第 4 项）：`scripts/switch_audit.py` 开关×册生效审计（只读），版本号规矩加「改缺省的版本切 rc 前对大书跑一次」。
- PATCH（纯工具，指纹 0 变；CV0 12-08 优化清单）：`scripts/premerge_check.py`——合 PR 前一条命令跑齐依赖、目标分支、指纹变化、守卫、全套，输出可贴 PR；PR 模板加一项。

## [0.10.39] - 2026-12-08

> 发版说明（KX，CV0 同意）：PATCH，从 dev fa430a10 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹：对 v0.10.38 0 步变**（#2753 新加 code_dep seg.frame_strip 走 SPLITS 合回，#2754、#2755 已登 code_equiv；殿本康熙字典第 3 册 29 页、晉書第 2 册 9 页 cell_shrink 逐字节同）。**各书不用升**，这版只为康熙字典第 3 册。
> - 新增缺省关开关（只康熙字典殿本开）：`cell_shrink.frame_strip`（#2753，CV2，字块里与字分离的圆圈、八角／圆角框片剥除）、`cell_shrink.bracket_vline_cut`（#2754，KX，书名框长竖边切格前抹白）。
> - 其它：#2756 special_page 加 classify_zhiming 职名页判据（page_features 加 gap 键，旧键不变，不进指纹，CV1）；#2749 #2752 #2757–#2763 #2765 #2766 等（注释、登记、预检、守卫、工具；以 git log 为准）。

- PATCH（指纹对 v0.10.38 不变；KX 12-08，CV0 定）：cell_shrink 新加的 code_dep `seg.frame_strip`（#2753）走 `code_equiv.SPLITS` 合回（同键旧项 94585c＋patch_clean 早已合不上，换掉并留注释），code_deps 去掉重复的 frame_strip，ENTRIES 登 cell_shrink 对 v0.10.38 逐字节同（殿本康熙字典第 3 册 29 页）。
- PATCH（缺省输出不变；CV2 12-08）：`cell_shrink.frame_strip` 书层开关（缺省关）——字块里与字分离的圆圈、八角／圆角框片剥除（`seg.frame_strip`），保护囗、門外框；康熙字典殿本开。

- PATCH（纯测试，指纹 0 变；CV0 12-08）：守卫 `tests/guards/test_param_code_hash_pins.py` 钉死 `clustering/sim_cnn.py` 的代码哈希——它不在 code_deps、却经 `sim_fingerprint` 直接进 glyph_match 参数指纹，改了让开 sim_model 的书整书过期而 check_fp_change／code_equiv 都查不出（#2764 险些合入）。
- PATCH（纯工具，指纹 0 变；CV0 12-08 优化清单第 6 项）：`scripts/code_equiv.py check` 在设了 `GUJI_CORPUS_DRIFT` 的环境里拒出登记证据（#2715 曾被打回），并提醒先 `guji db pull` 用册当前 yaml（#2659 用升钉前旧 yaml）。
- PATCH（指纹 0 变；CV0 12-08 优化清单第 5、9 项）：`guji pipeline／step` 预检——`GUJI_GLYPH_DB` 显式指向不存在的文件且要跑 glyph_match／char_decide 时拒跑（沙箱空库放行 0，`GUJI_ALLOW_MISSING_GLYPH_DB=1` 放行）；`--params` 整段替换字典字段时在 stderr 点名被丢的下层子键（行为不变）。
- PATCH（缺省输出不变；KX 12-08）：`cell_shrink.bracket_vline_cut` 书层开关（缺省关、不进参数 dump）——书名框〔廣韻〕的细长竖边（≥1.3 格高）切格前在条带上抹白（`extractor.bracket_vline_mask`）。KX 第 3 册字块外缘带竖线 4318→2240 格，8 格被竖线劈开的字复原为整字。cell_shrink／extractor 改动已登记代码等价（关时逐字节同）。

## [0.10.38] - 2026-12-08

> 发版说明（CV0）：PATCH，从 dev e320745b 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹：对 v0.10.37 0 步变**（#2743 的 row_segment 改动、#2748 均已登 code_equiv，CV4 复核）。用 v0.10.36／v0.10.37 出的产物照样有效。
> - **#2743 row_segment**：列窗口越出列图宽、段底越界不再报错（只修会崩的路径，正常页逐字节同）。
> - **#2745＋#2748 row_segment 并行内存预算**：单 worker 登记 4.0→1.5 GB（16GB／4 核机从 2 进程提到 3 进程左右）；取值顺序 书层 `params.row_segment.mem_gb`（path_params，不进指纹）＞环境变量 `GUJI_PARALLEL_MEM_GB_ROW_SEGMENT`／`GUJI_PARALLEL_MEM_GB`＞缺省 1.5。**大页书（全唐文约 4 GB）请在书层写 `params.row_segment.mem_gb: 4` 并登进开关登记表**，否则可能 OOM。
> - 其它：#2741、#2746 拆分收尾第二、三批（只标注与 manager_api 改名单）；#2744 权限规则。

- PATCH（只标注与 manager_api 改名单，指纹 0 变；12-08）：拆分收尾第三批——`clustering/audit`、`glyph_ledger`、`glyph_selfcheck` 在 guji-manager 有了自带一份（manager #2141），cv 这三份头部标注「下个 MINOR 删」；`manager_api` 删 `crosscheck`、`clustering_glyph_selfcheck`、`evict_shadow_duplicates`、`label_mismatches`、`repair_glyph_heads`、`semantic_disagreements`、`library_summary`、`connect_ro`、`edition_problems`、`evict_instance`、`V1_TWIN_COV`、`v1_twin_ids` 十二个旧名，补 manager 搬走的代码仍要用的十几个 cv 内部名字。
- PATCH（只标注与 manager_api 改名单，指纹 0 变；12-08）：拆分收尾第二批——`clustering/ids_lookup`、`clustering/variant_sources`（含联网取字统网的 `ZiCache`）、`utils/bootstrap` 在 guji-manager 有了自带一份（manager #2136），cv 这三份头部标注「下个 MINOR 删」；`manager_api` 删 `ZiCache`、`family_pool`、`encoded_match`、`has_products`、`ensure_products` 五个旧名，补 `ids_struct_load_table`、`ids_struct_tokenize`、`HanziDB` 三个 manager 搬走的代码仍要用的名字。

## [0.10.37] - 2026-12-07

> 发版说明（KX，CV0 同意）：PATCH，从 dev af096153 切。配底库 b38（不变，check_base_corpus 通过）、manager ≥0.7.98。
> - **指纹变更（1 步，check_fp_change 对 v0.10.36）**：cell_shrink 起过期——只影响开着 `manual_ink_fit`（有人钉收墨格）的册（#2732，`MANUAL_INK_FIT_REV` 2→3）；其余册不过期。
> - 新增缺省关开关：`border_detect.grid_half_rules`（#2739）、`row_segment.big_head` v5（#2738），暂只给康熙字典开，别的书暂不准开（需按版式 A/B）。
> - #2725：自由字体与 daizhige 语料已出 git，按 sha 从 R2 取回（起跑／测试前自动 fetch，需读令牌 `GUJI_DATA_TOKEN`）。
- PATCH（缺省输出不变；KX 12-07）：网格模式加书级开关 `border_detect.grid_half_rules`（缺省关、不进参数 dump）——每列正中还有一条细界行的书（康熙字典殿本）选版框对按半列距数支持、两端只取细线，修整页列线错位（版心字条当一列，v03 约 1/10 页、v20 约 1/4 页）。KX v03 金标大列边对上率 92.0%→99.6%。
- **PATCH（指纹变更：cut_gate 起；只多字段、判断不变，缺省口径不变；CV2 12-07，CV3 3d cell_traits 复用头分）**：出口闸字框质量模型加三处加性输出——①参数 `cut_gate.quality_keep`（缺省 0.3＝历来口径，缺省不进参数 dump；调低如 0.05 多记低分格进 `cells_quality`，旗、拦截、`quality_sum` 不变）；②每列 `quality_model`（`<models 目录名>:<权重 sha 前 8 位>`，仅开着 `cell_quality` 时落盘）：有它而 `cells_quality` 没有某格＝四头分都低于 quality_keep；③每列 `quality_skipped`（没打分的人钉格 `{slot, sub}`，空不落盘）＝「未评」。`cell_quality` 关着的书产物逐字节不变；开着的书（文渊阁组）因多 `quality_model` 起过期（出过 v0.1 的册只标过期不重跑）。
- PATCH（只加守卫、正常页逐字节同，code_equiv 已登记 row_segment／cell_shrink；CV2 12-07，WYG 汉书 01 p61）：整列人钉按列图几何换算后格中心落在列图之外（改 `vline_overrides` 致列号左移，钉子仍按旧列号存）→ row_segment 抛 `ManualPinOffWindow` 拒切；cell_shrink 字框反框（x1<x0／y1<y0）抛 ValueError，不再把 [200,271,195,400] 这种框交下游。
- PATCH（缺省输出不变；KX 12-07）：字头大字 `big_head` v5（`BIG_HEAD_REV` 4→5，只影响开了 `params.row_segment.big_head` 的书）——`pair_runs` 兜底对短窗口放宽：收跨中缝的瘦高字（丨亅乀）与一头整宽空白、字整个落在一格里的字头（一二亠云）；拦版框线、偏心墨、多行小注。KX 金标 v03（454 格）对 361→372，召回 79.5%→81.9%，准 92.3%→91.6%。row_segment 改动已登记代码等价（big_head 关时逐字节同）。
- **PATCH（指纹变更：cell_shrink 起，仅开着 `manual_ink_fit` 的书；CV2 12-07，MJ 脉经 6:31:2:20、3:43:5:20）**：人钉收墨格（`_roster_crops` 的 `manual_ink_fit` 路径）产物 `bbox_page`／宽高改取**贴墨框**（外扩 padding 之前），不再含 padding；字块 `char_patch` 仍带 padding、框外抹白、一字节不变。原来外扩框会把钉框外的版框黑带框进 `bbox_page`，cv 内按 bbox_page 回原图裁的（`glyph_near` raw、标注页／待审出图、网站红框）随之带入。`MANUAL_INK_FIT_REV` 2→3（只让开了的书过期）。未开的书／非人钉格逐字节不变。
- PATCH（只改文档，不进指纹；CV2 12-07）：开关登记表更正——`cut_gate.foreign_hold_nb: 0.3` 不是可删的缺省（cv 缺省 0.0），史記书层要保留；文渊阁组 wenyuange 已发注释更正版。
- PATCH（只改文档，不进指纹；CV2 12-07）：开关登记表 `cut_gate.cell_quality` 行记文渊阁组 wenyuange@9（中心库已发）：组层开 `cell_quality: cellq_v2`、`seam_mask`、`quality_hold_cell: 0`，只打旗不拦。

- **PATCH（缺省关、不改指纹；GM1，KX 金标召回反馈）**：`seg/big_head.pair_runs` 兜底：探测漏掉的笔画少、不横跨中缝的字头（乚、丿、一、二、亥…），在连着的整宽 char 格里按「跨中缝墨块宽≥窗宽 40%、高/宽≤1.6、总高≤2.5 格」DP 配对并格。`BIG_HEAD_REV` 升 4。康熙字典 v03 对 KX 私有金标（本地评，不入库）：召回 70%→81%，精度 91%→85%（金标自身漏标的真头会算误）。
- **PATCH（缺省关、不改指纹；GM1，KX 抽样 4 个错）**：`seg/big_head.detect_heads` 再收紧：①段两头紧挨着的居中单行小字（大字下的「古」「文」）按白缝（≥4 行全白）切块、窄块（中间 70% 里字身宽 <50% 窗宽）去掉，整段都是窄块的整段丢；②高/宽 >1.6（上下叠的小字、整页小字的括线框页）丢。`BIG_HEAD_REV` 升 3。康熙字典 v03 整册并 344 个（原型 392；v2 为 372，多出的主要是居中小注与 60 页小字框误并），随机抽 60 个看图 59 个对（错的是「禮／冬」）。
- **PATCH（缺省关、不改指纹；GM1，KX 整册对账反馈）**：`row_segment.big_head` 改法：v1「两两配对相邻整宽格」在康熙字典 v03 整册并 498 个、抽 50 对 38（把两行小注、印章空格并成大字，字头不落格网时框偏半格），改成先整列探测大字（笔画横跨中缝、去书名括线、去居中小字，KX 原型 `head_detect_cc`）再对到格，新格上下沿按墨定、被压到的邻格让位。整册 v03 并 372 个（原型 392），随机抽 50 个看图 49 个对。`big_head_max_rows` 缺省 2.2（指连通块高上限）、`big_head_min_w` 缺省 0.55；`BIG_HEAD_REV` 升 2（只让开了的册判过期）；`eval/seg_screen` 并格豁免不变。
- **PATCH（缺省关、不改指纹；GM1，KX 康熙字典需求，sheldon 12-07 定本线自主做）**：切分支持字典字头大字——新原语 `seg/big_head`（相邻两个整宽 char 格并起来墨占满窗宽、高宽比近方、总高 ≤ 2.5 格高、墨跨过中间格线时并成一格），`row_segment.big_head` 书级开关（缺省关，不进参数哈希；`big_head_max_rows`、`big_head_min_w` 两个阈值）。并出的格 kind=char、格号取上一格、格旗 `big_head`、列旗 `big_head+N`，cell_shrink 把旗带到字块；`eval/seg_screen.odd_cell_heights` 对带旗的格不报并格、不进中位。code_equiv 已登 row_segment、cell_shrink（康熙字典 03 册 5 页逐字节同）。样页：988mhdsvsz 册 03 p50（8 个字头大字）、p80（17 个）叠图全并对，cut_gate 全过。
- **PATCH（不改指纹；拆分收尾第一批，用户 12-07 批准）**：`manager_api` 删 16 个 guji-manager／console 都不用的名字（`ADMIT_KIND`、`ADMIT_STEPS`、`LEGACY_ADMIT_STEP`、`NEW_ADMIT_STEP`、`PACK_DIR`、`RefProfile`、`book_groups`、`core_lib_pins`、`crop_cell_by_key`、`key_of_u`、`load_reference_profile`、`read_final`、`ref_profile_lint`、`same_admit_step`、`seed_admit_clf_ctx`、`wenyi_mixed_pairs_for`；底下的模块与函数都还在，旧 manager 经兜底表照样取得到），删 `tests/core/test_ref_profile.py`、`tests/groups/test_near_wenyi.py` 里对应断言；新登记 `patch_key`、`anchor_resolved`、`utils_daizhige`、`utils_ji_yi_si_clf`、`utils_near_form_ctx`、`utils_rr_clf`（manager 自带的搬家模块要用）。只有 manager 用的 `utils/radicals`、`feedback/decide_events`、`clustering/backfill_probe`、`feedback/pending_cells`、`groups/backends`、`utils/pua_lookup` 已在 guji-manager 有自带一份（同日 manager PR），cv 这份**这次不删**、模块头标「已搬，下个 MINOR 删」：旧 manager 经 `_cv` 兜底直接 import 它们，而 `MIN_MANAGER_VERSION` 只按命令名拦，拦不住散在 land／cards／eval groups／lib_backfill／reasons 里的调用（后两处缺模块是静默降级）。
- **PATCH（评测工具，不进指纹）**：`eval/seg_screen_run.screen_book` 新参数 `final_cuts`（缺省开）、`scripts/seg_screen.py --main-cuts`：切分筛查读收尾实际选用的切法（改用备选 `alt_cols` 的列取备选那份，`alt_view.read_view`），不再只看主切——此前备选已拆对的并格会被报成错（脉经第 5 册首跑，MJ 12-07）。无收尾包读到的与主切相同。脉经第 5 册本机 cell_flags 388→350。

## [0.10.36] - 2026-12-07

> 发版说明（CV0）：PATCH，从 dev 6b2eb282 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹变更（5 步，check_fp_change 对 v0.10.35）**：seal_detect、row_segment、cell_shrink、char_decide、cell_state 起过期——#2708 `seal_detect.stain_fit` 缺省改回 false。**各书吃新缺省 false；确有证据要贴污迹的书在书层写 `true` 并在开关登记表写理由，不要为保指纹写 true。** 出过 v0.1 的册显示过期属正常，不重跑。
> - **unrec 读口**（#2710，GM4）：读口认 `v=unrec`（无法识别字，第一期）；char_decide、decide_gate 逐字节等价，code_equiv 已登（#2715，CV4 复核），不过期。库里还没有 unrec 事件。
> - **glyph_stages 合算键**并入 ids_whole／ids_parts／ids_segment（#2702，CV3）：只扩依赖，code_equiv 换算到旧值，不过期。
> - **3 收尾 glyph_analyzer** 加 cand_src／carve／n_ex（#2703，缺省关，逐字节同，code_equiv 已登）。
> - **cut_bench 分层计分**（#2707）：ai 级列不进主分，单报 `by_actor.ai`；汉书 01 切分基线从本版起换算，GM2 重交汉书 cut 单。
> - 其它：#2706 decide-groups 每组 gold_n／status 与 lib=heldout 指标；#2709 形近字组加 嵗𡻕、歲𡻕；#2701 check_test_env 把 guji_manager 列必需件；#2713 开关登记表记北行书层关 inner_frame_cut。

- PATCH（不改缺省、不改指纹；GM4 12-06，用户定「认不出」拆出来）：读口认 `payload.v="unrec"`（无法识别字，从 `figure`＋`unk` 拆出的新写法）：`lookup.NOCHAR_VERDICTS`、`human_chars`（同图片格：先前定的字作废）、`glyph_ledger` 体检、`events.STRICT_PROVENANCE_VERBS`（新写法同样要来源三字段）加 `unrec`。库里还没有 `unrec` 事件，旧事件读回不变；写口在 manager 第二期改。

- PATCH（改缺省，改指纹；CV2 12-06，CV0／总管定）：`seal_detect.stain_fit` 缺省改回**关**（11-30 起曾缺省开）。史記 19／23／25／29 册 p2 开着时大印框缩 70–120px，最左最右列出印章通道、读字乱；关后框与老包逐位相同。仍进参数 dump：写 `false` 的册（殿本）指纹不变；没写键的册 seal_detect 起指纹变（v0.1 册只标过期不重跑）；**各书吃新缺省 false，确有证据要贴污迹的书在书层写 `true` 并在登记表写明理由**。指纹变更：seal_detect 起过期（随缺省改动）。
- PATCH（只动评测打分，不进指纹；GM1，sheldon 12-06 定）：`eval/cut_bench` 分层计分：金标列 `review[]` 里有 `actor_level: ai` 且没有人看过的（体检包回收的 ai 级列，col_exact 循环≈1），**不再进主分**，单独报 `by_actor.ai`（score 命令多打一行）；`score --include-ai` 并回主分。影响：汉书 01（dataset 1.8.0）的 ai 级列不再计入主分与出口闸 `gate_metrics`，基线数会变，重标请 GM2。

## [0.10.35] - 2026-12-06

> 发版说明（CV0）：PATCH，从 dev 77bddfa0 切。配底库 b38（不变）、manager ≥0.7.98。
> - **指纹变更（2 步，check_fp_change 对 v0.10.34）**：context_decide、align_ref 起过期——#2685 带的 `consensus_as_unsure`、`coord_consensus_not_same` 转缺省开（开关审计项 2）。出过 v0.1 的册显示过期属正常，不重跑、不 `rerun --stale`；要关在书层写 false。
> - **glyph_near 内存修复**（#2685＋#2697）：IDS 模板库缓存钉住旧库、每页涨 35–40 MB，汉书 02、后汉书 02/25/10 被 OOM 杀掉；lru 16→96、两份缓存加 256 条上限。产物逐字节相同（code_equiv 已登、CV4 复核：史記 01、全唐文 061 抽页），不过期。
> - **册名按数值认收进 cv 一处**（#2700）：`core.volume_alias` 新增 `same_number`、`match_number`、`resolve_volume`（02≡2≡002；带字母、102 对 02 不合并；不唯一不猜）。GM2 随后让 manager 交单核册名、events route 册目录兜底改调这里。
> - **命令行**（#2698）：`guji-cv pipeline／step` 开跑总打「页：--pages … → N 页（全册 M 页）」；`status` 表头写明页选择，缺省 dev_set 不足全册时提示 `--pages all`。
> - **切分**：#2696 `row_segment.manual_nogeom` 整列钉缺 geom 时拒切，附补 geom 工具。
> - 其它：#2694 隷隸𨽾 形近组扩 𨽻𨽹；全唐文刻形字对表同步 manager 4 对；开关登记表记史記书层关 stain_fit。
> - 验证：rc 头 cv 全套（装 torch）6198 过、0 红、5 跳（另一轮 1 条偶发红，重跑两轮不复现）；manager dev d843e381 配本 rc 全套 3915 过、0 红；check_base_corpus 与 b38 一致。
- PATCH（只加函数与测试，不进指纹；总管派，CV0 12-06）：「纯数字册名按数值认」（`02`≡`2`≡`002`；带字母的、`102` 与 `02` 不合并）收进 `core/volume_alias.py` 作唯一实现：`same_number`、`match_number`（不唯一给 None 不猜）、`resolve_volume(名, [(现名, 旧名们)])`（现名→旧名→按数值）。manager 的交单核册名、events route 册目录兜底（#1865）随后改调这里（GM2）。
- PATCH（只动命令行输出，不进指纹；GM2 转，CV0 12-06）：`guji-cv pipeline／step` 开跑时总在标准输出打一行「页：--pages <选择> → N 页（全册 M 页）」，给了 --pages 也打（没给时原有的 dev_set 警告照旧）；`guji-cv status` 表头写明页选择与全册页数，缺省 dev_set 不足全册时提示加 `--pages all`。

- PATCH（行为变更，不改产物、不进指纹 dump；CV2 12-06，CV0 派）：`row_segment.manual_nogeom`（缺省 `refuse`）——整列钉没记列图几何底（`column_basis.geom`）时，重切拒切本页（`ManualPinNoGeom`，报错列出 书:页:列），不再照原坐标套；`allow` 回旧行为。新增 `scripts/pins_geom_backfill.py`（缺省只列无 geom 钉清单，给钉子当时的产物根才算补什么，`--write` 才写，不自动补）。起因：史記 19／23／25／29 册 p2 的 7 条老钉重切后在页面上漂 6–35px。**升级后凡页上有无 geom 钉的册重切会报拒切**：先补 geom 或书层写 `row_segment.manual_nogeom: allow`。

## [0.10.34] - 2026-12-06

> 发版说明（CV0）：PATCH，**改缺省合并版**（开关审计），从 dev 25b1169a 切。**配底库 b38**（#2678 variants 补 𢎞↔弘、𤣥↔玄、𤣩↔玉 三条 keben 边）：钉了老底库的册在本版起跑会被拒，执行线程 `guji corpus pin --global-ver 38` 改钉。配 manager ≥0.7.98。
> - **指纹变更（7 步，check_fp_change 对 v0.10.33）**：column_band（#2690 inner_bar_span＋stroke_guard 0.35 缺省开）、row_segment（#2689 jiazhu_rows 缺省开）、char_decide／cell_state／group_decision（#2684 ruling_by_u 缺省开、#2691 fold_lib_top_in_group 缺省开、#2680 ref_ctx_carved_review_gap 0.02）、glyph_near／glyph_analyzer（#2683 3b 通用组 79 个 flow_shape 组缺省开、收尾 glyph_analyzer 缺省开，对所有书出新产物）。**出过 v0.1 的册升级后从这些步起显示过期属正常，不重跑、不 `rerun --stale`**。要关：`glyph_near.universal: false`、`glyph_analyzer.enabled: false`；其余开关书层写回旧值。
> - **preflight**（#2676）：册配置还是旧浮点路径（`det_warp: false` 或 `cut_judge: unet`）时，本机 OpenCV 主版本不是 5 就拒跑（#1098 跨机切线不一致根因）。**殿本 vol01–05 的 yaml 还是旧行为，执行机是 OpenCV 4 的先升 opencv 5.0**。
> - **字码**：#2678 open_set 补三条关系边（史記回放 decide 0 变化）＋整册影子报告；#2681 near 组 p:巿市（不 admit）。
> - **缺省关的新开关**：#2654 `ref_ctx_carved_gap`、#2655 `lane_witness3_carved_gap`、#2680 书级 `ref_carved_pairs`（全唐文 061 起书层开）、`cell_shrink.jiazhu_tail_whole`、#2682 `row_segment.roster_seal_despeckle_near`。
> - **评测与工具**：#2677 decide bench `--params` 点名起跑步上游时报错、read-3a-vol 无参校字记 metrics；#2686 cut-gate-cell 金标补汉书／朱楓林集／殿本；#2688 bench cut-2a-warp；#2670 heldout 单测；#2675 seg_pins_check 缺上游报「未检」；#2673 rerun_prep.sh `--ws-repo` 必给；#2679 `scripts/check_test_env.py`（跑全套前查 torch 等依赖）。
> - 验证：dev 25b1169a cv 全套（装 torch）6189 过、0 红、5 跳；manager dev 00dc208c 配本 rc 全套 3752 过、0 红、7 跳；底库 b38 已在 rc 提交 d21aaeee 上出，check_base_corpus 一致。
- PATCH（只加 bench、测试与文档，不进任何 Step 指纹；CV2 12-05）：新 bench `cut-2a-warp`（2a 单列拉直直接指标，无新标注：金标字格 y 范围内量窗口对字轴的漂移、窗宽渐变、偏移，占窗宽比例；`eval/benches/cut_warp.py`，阈值临时）；`period_hold` 五书 A/B 结论登记进开关登记表（脉经 1、史記 42、全唐文 053、汉书 02／26、殿本 01，线动列平均少约三成、无一变坏）。
- PATCH（只加评测登记，不动 Step、不进指纹；CV2 12-05）：`cut-gate-cell` 的金标登记补汉书（988g89tszv）、朱楓林集（98y6h42f41）、殿本（96mid1ogzk）三本，配 dataset cut-gate-cells 0.7.0（open-guji-dataset #380）。汉书与史記同组（文渊阁本）合计看。
- PATCH（改缺省开，改指纹；CV0 12-05 开关审计）：`char_decide.ruling_by_u` 缺省改开——殿本、全唐文、史記、脉经、北行书层早已开着，汉书、文淵閣其余 21 部史书、朱楓林集、幼學漏开，人裁重切后按 u 找不回。书层写 `false` 关回旧行为；写过 true 的册指纹不变，没写的册 char_decide 起过期。
- PATCH（缺省关，不进指纹 dump；CV2 12-05）：`cell_shrink.jiazhu_tail_whole`——段尾单字（左行空）的雙行小注格拆 a/b 时，跨中缝连通体整块归右行（extractor `_jiazhu_sides(tail_whole)`）。史記 15:105:4:14a「色」字身宽出右行半格，左边 20% 被切在框外。
- PATCH（缺省空，不进指纹 dump；CV2 12-05）：`row_segment.roster_seal_despeckle_near`（`{页: {列: 比例}}`）——去印点时「离主干多近算字」的半径按页按列点名，缺省 0.15。史記 19／23／25／29 册 p2 第 3 列「漢」「撰」右半细笔画离主干超 0.15 列宽被当印泥抹掉、框只剩左半（SJ 手钉的右沿被削格），点名 0.3 恢复；整书统一放大会撑大噪点框，不做统一值。
- PATCH（只加脚本、测试表头与文档，不进指纹；Book 反馈 B9，CV0 2026-12-05）：新增 `scripts/check_test_env.py`，跑全套前查 torch／joblib／sklearn／scipy／cv2，缺必需件退出码 1 并提示装哪个 extra（缺 torch 时切分静默走旧规则，全套出假红）；`tests/conftest.py` 在 pytest 表头打一行检查结果；`doc/版本号规矩.md` 发版步骤加「先查依赖」，第四节写明云端会话改不了 GitHub Release 页（403）。

- PATCH（指纹变更：`variants.json` 补三条 local:keben 边 → `variant_graph_fingerprint` 变，开着 lib_gate／open_set 的册相关步判过期，出过 v0.1 的册不重跑只标过期；CV3 12-05，Book 反馈 B6）：补关系边 𢎞↔弘、𤣥↔玄（避讳缺笔形）、𤣩↔玉（偏旁形），open_set 不再把库里收的缺笔形整批当库外反证（史記字形库探针 𢎞 3/3、玉 4/4 被降）；新增 `scripts/openset_shadow_report.py`（整册影子：会降／误降／救回／净收益）与 `scripts/openset_lib_probe.py`（无产物时用字形库人裁实例探批量误降，列出该补边的对）；glyph_openset 模块头加「开 enforce 之前」三步。
- PATCH（12-05，GM2，Book 反馈清单 A8）：`scripts/seg_pins_check.py` 沙箱重跑有步失败（含上游缺失被拦）或某钉子列 cell_shrink 没出产物时，结论写「缺上游、未检」并以 2 退出，不再给「可以推」。仅脚本，不进任何 Step 指纹。
## [0.10.33] - 2026-12-05

> 发版说明（CV0）：PATCH，从 dev 692b29d9 切。**配套 manager ≥ 0.7.98**（#1874 推包／重算闸／实验快照跳过 `_` 开头的册级目录，配 #2669）。
> - **指纹变更（4 步，check_fp_change 对 v0.10.32）**：cell_shrink、cell_state、char_decide、group_decision 起过期。来源：#2591 `cell_shrink.own_ink_trim` 缺省开（框只留本格自己的墨，框收紧、定字不变）、#2607 `RulingStore.put` 按 release_tier 判 admit_ok、#2644 decide_gate 待核边统计、#2659 备选遍不套主切法出口闸 hold（脉经 2:46:6 备选列丢失；脉经2 真书配置下 36 个带备选页里 13 页产物不同）。#2659 原登记的 code_equiv 已由 #2668 撤回（原核对没吃到脉经2 册层 cellq_v2＋hold 0.9），所以开了 hold 的册备选页会正常过期重算。**出过 v0.1 的册升级后这几步显示过期属正常，不重跑、不 `rerun --stale`；备选列待审的变化统一走裁定收。**
> - **定字目录合并**（#2669）：老册 `char_decide/` 与 `seed_admit/` 并存时，`guji-cv decide migrate-name <册> --dry-run` 先看，去掉 `--dry-run` 正式合（逐页新的为准，旧独有页迁入，旧目录残余挪 `<册>/_seed_admit_pre_merge/` 留档），再用 `status` 核对。要配上面那版 manager，免得残余目录被打进包。
> - **人裁**：#2664 manual-cells 认 `kind=jiazhu_solo`（單行小注；脉经 2:6:1 等钉子要它）；#2666 网站匿名号 网站匿名号甲 进按 u 绑人裁白名单（用户本人）。
> - **关系库**：#2643 同步到 hanzi-7fcd02e3926b（字表新边按字书核后只带 2427 条；CV4 核三册错放 0）。
> - **缺省关的新开关**（书层开，开前自己 A/B）：#2661 `cell_shrink.jiazhu_keep_residue`、#2652 align_ref 页边段放宽、#2650 `column_band.stroke_guard_narrow_reach`；#2602 `pure_meaning_pairs` 缺省关（千干纯文意字对不自动放）。
> - **评测**：#2653 decide bench `lib=heldout` 修相对 import（GM2 之前交的 heldout 单要重交）、#2656 bench 去掉缺省 `GUJI_CORPUS_DRIFT=warn`（设了 warn 的结果可信门判 failed）、uid_gone_ruled 只认本册裁定、decide bench 可从 glyph_ocr 起评；#2616 写本特殊版式页探测模块与 bench（不进 Step）。
> - **清理**（B1–B8、S1–S2b，均 0 步变）：测试按四大步分目录、cv 全套进 CI（cv-tests）、code_equiv 登记行搬进 `core/code_equiv_entries.jsonl`、scripts/zhengli 搬 manager 等。
> - 不在本版：#2654（等 CV3 核 code_equiv）、#2641（draft）。
> - 验证：rc 头 cv 全套 6076 过、0 红、43 跳（dev 692b29d9，与 rc 只差版本号与 CHANGELOG）；manager dev 45934bae 配本 rc 全套 3701 过、0 红、8 跳。
- PATCH（指纹不变，`feedback.events` 登 code_equiv；GM2 12-05，用户经 CV0 定）：按 u 绑格人裁白名单 `U_BIND_ANON_ALLOW` 加网站匿名投票号 `网站匿名号甲`（用户本人）。中心库 12-05 实查 by=该号 17 条（史記 7、殿本 6、全唐文 3、脉经 1），17 格各一条，账里 u 现格都与事件格号相同，不改任何格的字；史記 15 册 10 页（含投票的 5、103、198）char_decide＋decide_gate 逐字节同。
- PATCH（只动人裁格式检查，不在 Step 路径上；GM2 12-04，MJ 要）：manual-cells 认 `kind=jiazhu_solo`（單行小注，sub 空；`MANUAL_CELL_KINDS` 加它）。以前钉單行小注只能借 `jiazhu_a` 的壳（脉经 2:6:1 第 8 格「木」）。row_segment 套钉子本来就照 kind 原样套，下游（cell_shrink、manager 出文本 `jiazhu_solo` 分支）早认这一类，不用改。配 manager `seg pin --kind N=solo`。
- 修复（纯评测，不动 Step 与指纹；GM2 12-04）：decide bench `lib=heldout` 里 `from ..core import workspace` 少一个点（解析成 open_guji_cv.eval.core），#2653 起执行机整跑崩 ModuleNotFoundError（#22071–22073）；改 `from ...core`，加 `tests/eval/test_bench_relative_imports.py` 静态扫 eval/benches 下所有相对 import 都能解析。

- **改指纹（seed_admit／char_decide 起过期，有意改动；CV4 2026-12-05，总管令，MJ 脉经 2:46:6 报；12-05 撤回 code_equiv 登记，CV0 指出脉经 2 现行 2.yaml 已开 cellq_v2＋hold 0.9，原核对用的是升钉前旧 yaml 且上游产物无 hold）**：`seed_admit` 备选遍（`AltView`）读出口闸 `cells_foreign[].hold` 时，换成备选切法的列不再套主切法的 hold（`foreign_holds` 跳过 `ctx.alt_cols(page)` 里的列）。原因：hold 按格号记、量在主切法的格框上，备选列格号相同框不同，开 `cut_gate.cell_quality: cellq_v2` 且 `quality_hold_cell>0`（缺省 0.9）后，主切法里被判 hold 的格（脉经 46:6:4「爲」、46:6:5「下」，主切把「下」劈成两格）把备选切法里**切对**的同号格也压回待审，备选遍待审 0→2，换列条件 `ALT_ADMIT_MIN_GAIN=2` 过不了，整列退回主切法、列错一格。修后 46:6 备选遍待审 0、选上。影响面：只有出口闸产出 hold 的册（`quality_hold_cell>0` 或书层开 `foreign_hold_nb`，后者缺省 0 关；史記书层 `foreign_hold_nb: 0.3` 也会走）且该页有换备选的列。覆盖面（`scripts/alt_pages_count.py`，12-05）：全唐文 001–060 现行包带备选列的页 0，史記 42 册只有 02 p98 一页（补丁前后逐字节同）。脉经 2 现行 2.yaml（cellq_v2＋seam_mask＋hold 0.9）从切字起 36 个带备选页补丁前后 13 页不同、待审 253→237。指纹过期属正常；出过 v0.1 的册走裁定、不重跑。不登 code_equiv。单测 `tests/gates/test_cell_foreign.py::test_foreign_holds_skip_alt_cut_columns`。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 cell_shrink 参数哈希去键、产物逐字节同；CV2 2026-12-04）：`cell_shrink.jiazhu_keep_residue`，列中（非首尾）的雙行小注格不跑界行残条剥离（`strip_rule_residue`），保住与字身分离的偏旁（史記 28:38:8:15a「則」的「刂」被抹、字框只剩「貝」）。cut-2e-frame 史記 42、汉书 02/26、脉经 1 变坏 0。

- **改指纹（只 `decide_gate` 一步，缺省自动；放行判定与检测项 0 变；CV4 2026-12-04，总管令、CV0 经；配 #2643 关系库重提，排 v0.10.33）**：`decide_gate` 加只读统计 `metrics.pending_edge_cells`／`pending_edge_n`——哪格的机器首选（glyph_match 字，缺则首位候选）与整理本字（坐标对位优先）恰好是待核边（`config/hanzi/pending/zibiao_pending_edges.tsv`，CV3 核字书时移出主边表、「碰到再核」的 local:zibiao 新边，列 a、b、rel、类别、处置）一对，就记 id／两字／放行与否／放行字／类别。不改任何 fail／flag、不改放行；表不在（本分支没有）＝无此统计、也不进参数指纹。`DecideGateParams.pending_edges` 自动填表摘要，表变了本步产物才过期。A/B：全唐文 004、殿本 04、史記 03 现 main 包共 653 页，新旧代码的检测项、passed、其余 metrics 逐页相同。
- PATCH（只动文档与测试注释，不进指纹；清理 B8，CV0 2026-12-04）：`doc/参考/module_map.md` 按现状重写（分层表、层间口子、存量向上依赖 7 条及修法、两类哈希与自由区、指纹区顺手清单、仓里其余目录）；`.claude/CLAUDE.md` 全套耗时与测试目录／CI 说明更新；`tests/guards/test_architecture.py` 的 `LAYER` 注释对齐现状；`scripts/README.md` 两处指向已搬 manager 的模块改路径；本节合并时重复进来的条目与标题去重（#2625 那条以 0.10.32 节为准）。
- PATCH（纯评测，不碰 Step、指纹不变；CV4 2026-12-04，总管令）：decide bench 加起点参数 `--arg from=<步骤>`／`from_b=<步骤>`（缺省空＝分片起点 align_ref 不变；`from_b` 只在带 params 的 B 臂生效），可从 `glyph_ocr` 起评 3f 外部 OCR 与 `ocr_fuse`；`run.py` 对没打开的可选步骤（如 glyph_vis 缺 glyph_near）的「上游缺失」不再判变体失败（`env_check.optional_off_steps`，只看 `--params`）。本次只加起点，不改测试集、不改缺省。
- 清理 S2b（12-04，CV0）：人裁写锁 `feedback/lock.py` 挪到 `core/feedback_lock.py`（只用标准库，同 `core/runlock`），消 `gold.store -> feedback.lock` 向上依赖（`ALLOWED_UPWARD` 8→7）；旧路径留转发供 manager `_cv` 名字表与脚本用，`manager_api` 改指新路径。不改产物、不改指纹。
- 清理 B7（12-04，CV0，GM2 接，**须 guji-manager #1823 先合**）：`scripts/zhengli/` 整理脚本整目录搬进 guji-manager `tools/zhengli/`，测试同搬（14 个 `test_zhengli_*`、`test_backfill_event_reason`、`test_source_switch_old_data`（manager `from_cv` 已有）、wave_report 读 bench 一条）；这里只剩同名转发壳（`_forward.py` 到 manager 检出找同名脚本照原参数跑，约 12-18 删），`ensure_manager.py` 删（只有 zl 开工调它，manager 已装）。`scripts/rerun_prep.sh`、`ensure_manager.sh`、`guji_jobs.sh` 不动。不改产物、不改指纹。
- PATCH（登记数据化，不进指纹；清理 S1，CV0 2026-12-04）：`core/code_equiv.py` 的 890 条 `ENTRIES` 从 Python 字面量原样搬进包内数据文件 `core/code_equiv_entries.jsonl`（一行一条 {module, new, old, evidence}，证据串展开；随 package-data 打包，文件缺了直接报错）；模块从 5147 行剩 ~420 行（MOVED／FORKED／SPLITS 照留）。逐条比对 ENTRIES、_TABLE、MOVED／FORKED／SPLITS 与搬家前完全相同，`check_fp_change` 0 步变。`scripts/code_equiv.py check／composite` 改为直接打印 jsonl 登记行；**以后新登记追加到 jsonl 末尾**，`tests/test_code_equiv.py` 新守卫挡住在 .py 里再写 `Equiv(...)`。
- PATCH（删过渡件，不进指纹；清理 B6，CV0 2026-12-04）：删掉控制台门面的转发 `open_guji_cv/console_api.py`（拆分 P6 留的，注释写明控制台换完 import 后删；guji-console 现行代码已全部用 `guji_manager.console_api`，org 内无别处引用；manager 侧对它的比对测试先在 guji-manager #1815 去掉）。`tests/test_architecture.py` 去掉 `LAYER`／`SIDE_OVERRIDE` 里的 console_api 与转发测试。
- PATCH（架构清理，不进指纹；清理 B6，CV0 2026-12-04）：现代印刷书播种用的五个模块 `witness_align`、`witness_align_stream`、`seed_witness`、`font_calibrate`、`font_calibrate_direct` 从 `utils/`（L1）原样搬到 `clustering/`（L2，它们本来就用聚类的归一化、特征、字体字形）；只改 import 路径，命令 `guji-cv witness-align／witness-align-stream／calibrate-font／seed-witness` 不变。`ALLOWED_UPWARD` 少 9 条（utils → clustering）。
- PATCH（只动测试与文档里的测试路径，不进指纹；清理 B3，CV0 2026-12-04）：`tests/` 下 589 个平铺测试按被测代码分进一层子目录——步骤测试按四大步 `layout/ cut/ read/ decide/`，其余按包（`core/ groups/ clustering/ impl/ feedback/ …`），另 `scripts/`（脚本测试）、`e2e/`（从冻结原图真跑的慢用例，自动带新标记 `e2e`，快测 `-m "not e2e"`）、`guards/`（仓库守卫）；索引 `tests/README.md`。只 `git mv` 与修 `Path(__file__)` 深度、`from tests.test_x` 改 `from test_x`，条数前后同为 6136；conftest 把各子目录放进 sys.path；`guards/test_suite_hygiene.py` 加「测试文件名全仓唯一」（挡）与「不在一层子目录」（先提示）。测试里 63 处非 cv 的未用 import 删掉。代码与文档里引用的 `tests/test_*.py` 路径同步改（只改注释与文档，code_only_text 逐个核过不变；CHANGELOG、doc/archive、config、code_equiv 证据不动）。
- 清理 B5（12-04，CV0；汇 CV1–3、GM2 意见＋五仓扫引用，总表 ai-team `domain/CV/规划/cv深度清理-B5出仓总表-2026-12-04.md`）：零引用或负责线点名的 `scripts/_from_overview/`、`artifacts/` 13 项、`research/` 14 个目录、`output/ocr_summary.md`、6 个散脚本出仓，存进分支 `archive/repo-cruft-2026-12`；人裁结果（`*_verdicts.jsonl`、`marks/`、`qtw_solo_replace` 真值）与有引用的一律留；`research/touch_resolve`、`cutline_eval` 挪到 `scripts/`（CV2 定，留重训能力），`y1_admit/remap_gold.py` 挪成 `scripts/remap_gold.py`、y1_admit 其余脚本出仓（金标／标注数据留，`doc/exp` 按路径读），引用处（`config/model-provenance.json`、文档、测试 docstring）同步改。不改产物、不改指纹。
## [未发版]

- PATCH（CV0 12-25，KX 报；**指纹变更：align_ref 起过期**（context_decide／context_rank／context_layered／seed_admit／char_decide 同源），只有「双行两边同处留白」的列读序会变）：`utils/jiazhu_order` 夹注段只在正文格处断开，空槽不再断段（原来读成右上→左上→右下→左下）。已出版书文 355 个文件回放：105 列读序会变（康熙 29、史記 41、後漢書类 23、其余 12）；抽查目录、郡国、世系等列，新读序对得上原书次序。切分、格号、u 不动。行内单格（一侧留白只剩一字、没标 a/b）本版不处理。已出版的书文由各书线看图后自己改。
## [0.10.54] - 2026-12-09

> 发版说明（CV0，KX 要）：PATCH，从 dev dab4e01e 切。配底库 b38、manager ≥0.7.108。
> - **指纹：对 v0.10.53 0 步变**。big_head v9 只让开了 big_head 的康熙过期（BIG_HEAD_REV=9）。**各书不用升。**
> - big_head v9（KX）：字头上半落进夹注 a/b 半格时也能并（中缝被大字笔画横穿才认）；v04 整册 3 列变、全好，v03 0 变。
> - `cut_bench.pinned_exact`＋`scripts/pinned_exact.py`（CV2）：出 v0.1 硬闸②按带钉生产产物量钉列，纯评测。

## [0.10.53] - 2026-12-09

> 发版说明（CV0）：PATCH，从 dev a77bc91c 切。配底库 b38、manager ≥0.7.108。
> - **指纹变更：cut_gate 起按产物变处理**（L2；版面、列、cell_shrink 不变；下游 Step 代码指纹不变，只读 hold，hold 不变）。出过 v0.1 的册只标过期、不重跑。
> - `cut_gate.cell_quality` 缺省开 `cellq_v2` 打分（CV2）：`seam_mask` 缺省开、`quality_keep` 缺省 0.05，每列 manifest 记 `quality_keep`（3d cell_traits 改读它）。**不多拦格**：没写 cell_quality／quality_hold_cell 的书拦截档缺省 0＝只打分；显式写了 cell_quality 的书（文渊阁组、史記、脉经 2）hold 不变，只是 cells_quality 变长。写 `cell_quality: ""` 可关。
> - 缺 torch／权重：只打分不拦的配置降级为「未评」并打 warning，不整页失败；会拦的配置照旧报错。
> - 端到端：CV2 刻本全唐文 055、写本史記 42 各 5 页，拦截格 0→0、admitted 列全同，cell_quality_low 旗有增减；cut_gate 每页中位 1.1→4.2 s（全唐文）、0.5→3.5 s（史記）。CV0 晉書第 2 册 9 页（wenyuange@11）从 cell_shrink 跑到 char_decide：除 cut_gate 外各步页产物逐字节同，char_decide／decide_gate 不变。
> - 新开关 `column_geometry.fishtail_relative`（CV1，缺省关，朱楓林集书层开）：鱼尾须比同页正文列最浓块高 0.10 才认，修粗笔画书右缘正文列被判版心。

- PATCH（指纹 0 变；CV3 12-09，CV0 急件）：`core/code_equiv_entries.jsonl` 登记 `steps.cell_traits`（#2767 cellq／p_map、#2789 foreign，三个参数缺省关）≡ v0.10.39 代码，3d 不因这两处过期；证据是 keben 冻结样页 1–3（435 格）逐字节相同。
- PATCH（指纹变更：cell_traits 起过期；3d 缺省关、没有书开着，无册受影响；CV3 12-09）：3d `cellq` 开时已评格另出 `foreign` 键（cellq 带入邻字头分）；其余不变。
- PATCH（纯评测，不碰 Step，指纹不变；CV0 2026-12-04，总管定）：bench 不再缺省设 `GUJI_CORPUS_DRIFT=warn`（decide-rank、align-ref、read-3a/3d-vol、decide-bench run／dyn 五处），钉住的语料与当前文件不符照生产报 CorpusDrift；起跑环境里仍设了 warn 的，可信门第 8 条判 failed（`env.corpus_drift_warn`）。dev 上遇 CorpusDrift 走中心库 exp/ 分支或改钉。
- PATCH（架构清理，不进指纹；清理 S2，CV0 2026-12-04）：`core/step.py` 参数链里要读步骤模块的五环（`_with_book_corpus`、`_with_book_real_proto`、`_with_witness_fingerprint`、`_with_fill_fingerprint`、`_with_book_gw`）原样搬到 `steps/params_hooks.py`，`import open_guji_cv.steps` 时用 `core.step.register_param_hook` 登记回去；`core.step` 里同名函数改为按名转调（steps/align_ref 照旧从那儿取），没登记时原样返回。函数体 AST 与搬家前相同、`params_for` 顺序不变，`check_fp_change` 0 步变；`ALLOWED_UPWARD` 少 4 条（core.step → steps.align_ref／context_decide／rare_candidates、clustering.cnn_candidates）。
- 清理 B3b（12-04，CV0）：测试里未用的名字 import 删 33 处（ruff F401；只删类与函数名，`import open_guji_cv.steps…` 这类靠副作用注册、测改名兼容的模块 import 一律留）；`test_wenben_follow_ref_rival` 里被同名覆盖、从来不跑的一份重复删掉（两份断言相同）。测试数不变（6132）。
- **PATCH，指纹不变（code_equiv 登记，缺省关）；CV0 2026-12-04**：`align_ref` 加两开关 `replace_edge_relax`（页首／页末 replace 段放宽，须库证据佐证）、`lib_gate_near`（库证据闸不丢字组内的对），起因全唐文 031–060 空参照 2504 格；新 bench `align-ref`（空参照比例＋种子格参照字对错，dataset `align-ref/995ejelvk0/seeds.tsv`）。
- PATCH（只加测试与修两处评测读口，不进指纹；清理 B4b，CV0 2026-12-04）：给不进指纹的「自由区」补测试（覆盖率 74.2%→约 80%）——语料钉子分层、中心库客户端（假 Worker）、decide-bench 编排与 gate 量法、Step0 分页、`book`／`status` 命令、版面标注包、切分筛查跑法（冻结样页真跑）、识字候选 bench（r5／填空打桩）、字形库体检整跑、字身墨分片 build／band、cut-bench 四条子命令、第一步老评测四个 bench、read-final／read-3d-traits、IDS 本书重训整跑。补测时查出 `page-geometry` bench（`eval/benches/layout_legacy.score_geometry`）与对照脚本 `scripts/eval_geometry.py` 读刻本链产物必崩：五小步拆分（11-25）后字带在 2b `column_bands`、`column_windows.band` 为空，`_column_interval_fn` 拿 None 当字带；改为按列从 `column_bands` 取字带，缺就记「缺 column_bands」跳过该页。
- PATCH（只加测试，不进指纹；清理 B4，CV0 2026-12-04）：补关键口径的测试——`tests/eval/test_decide_bench_score_outcomes.py`（decide-bench 打分每格结果：己已巳／日曰组内算对、生产异体图算放成异体、edges.tsv 宽松边仍算放错字并记 loose_variant、拦住两档、人裁泄漏三种来源、册号位数归一、--against 翻转、错因位置 4d／4b／上游3／收尾）、`tests/cut/test_row_segment_pagemap_cache.py`（自动配页 strict 门槛边界、缓存键复用与坏缓存重算、缓存结果照过 strict、没声明跳过页时指纹逐位不变、钉位档两种报错）、`tests/groups/test_textlayer_ref.py`（图源文本层取字：缺字格取字、去离群仿射、±3 页取最像、配不上返回空、指纹）。
- PATCH（只动测试与 CI，不进指纹；清理 B2，CV0 2026-12-04，Sheldon 定「不加密钥，只跑不取 R2 的测试」）：新 CI `cv 测试`（`.github/workflows/cv-tests.yml`）：PR 投 dev 时装 cv[dev,shadow]＋manager dev、不装 torch，跑 `pytest tests -m "not manual and not needs_r2"`，先不设必过。新标记 `needs_r2`：要 R2 上钉死的模型文件的 43 条测试（影子模型、rr_clf、glyph_cnn、真跑 guji pipeline），本机有令牌照跑。`tests/conftest.py` 取模型失败（没令牌时抛 SystemExit）不再让整个 pytest 崩掉。
- PATCH（清理 B1，不进指纹、37 步 code_hash 与 dev 逐位相同；CV0 2026-12-04，Sheldon 定深度清理）：删 `core.engine` 只给已删命令 fp-migrate 用的老指纹公式（`code_hash` 去掉 `legacy` 参数）；修 `eval/decide_bench/dyn.py` 漏 import `eval_block`（原先一跑就 NameError）；删自由区未用 import／死赋值与 8 个无调用方函数（`ocr_bench.build_goldset`、`synth.make_dataset`／`fragmentation`、`cut_tb_frame.human_agreement`、`feedback.lock.book_feedback_lock`、`clustering.feedback.append_event`、`hanzi.families.family_of`、`steps.decide_final.has_final`；`hanzi.slices.drop_baseline` 本也无调用方，但 #2625 起 `hanzi/slices.py` 进了 decide_gate 指纹，留着不动）；pytest `testpaths=tests`；并掉一条同名覆盖、从未运行的测试。方案见 ai-team `domain/CV/规划/cv深度清理方案-2026-12-04.md`。
- PATCH（指纹变更：cell_shrink（2e）起过期，有意改动；CV2 2026-12-03，Sheldon 线）：`cell_shrink.own_ink_trim` 缺省开，框里的连通墨按整块判归属，高≥0.12 格高、质心落在本格之外、整块大半在框外的（邻字拖过来的笔画，含被框截成薄片的）抹掉再收框，只收被抹的墨探出的几边，只收不放；书层写关＝与改缺省前逐位相同。cut-2e-frame 五本变坏 0。
- **改指纹（seed_admit 起过期，`feedback.rulings` 在 code_deps；`RulingStore.put` 只多了可选参数，老调用方行为不变；CV4 2026-12-04，CV0 要求；随 #2593／#2597 同批 PATCH）**：`RulingStore.put(admit_ok=True)` 的校验改按档位（#2597 的「凡模型判的都要第二证据」比规则严）。新增可选参数 `machine`（机器首选）、`ref`（整理本字，空串＝无字）：给了任一个，模型判的 `admit_ok=True` 按 `release_tier` 判——B（＝机器首选或整理本字）、A（纯文意组）放，不要第二证据；G 须有看图证据（版本 vis-o1／src-1 或 `ev` 含 vision）否则写 False＋`admit_hold=tier_G_no_vision`；C 写 False＋`tier_C`；「其他」写 False＋`other`；payload 多记 `tier`、`machine`、`ref`。两个都没给：沿用 #2597 口径（须第二证据，缺则 `no_second_evidence`）。人判不校验。manager 写裁定的现有路径（`ctx_ruling` 直接拼 payload、自带 `admit_gate`；`ruling_hits._put_keep_level` 换键不传 `admit_ok`）都不受影响。

## [0.10.32] - 2026-12-04

> 发版说明（CV0）：PATCH，**改指纹的合并版**（从 dev 8d85a448 切）。配套 manager 下一版（含 #1682 bench 两段走、#1767 splits/ 检出），`decide lib=heldout` 与 decide bench 两段走须两边一起升。
> - **指纹变更（13 步，check_fp_change 对 v0.10.31）**：column_warp、column_band、column_end、column_geometry、column_crop、column_gate、row_segment、cell_shrink、cell_state、group_decision、char_decide、decide_gate 起过期，另新增 glyph_ocr。实际上**各书从切字段起整段重跑**；出过 v0.1 的册照规矩不重跑。升钉后首跑旧产物没有 pin_sha，要加 `--force`。
> - **AI 放行闸下沉 cv**（#2593 #2597 #2605）：vis_ruling 与文意通道（fold ctx、ctx_llm、ctx_l3、二审）都过放行闸，与 manager release_gate 同名同参（含 GM3 第 10 节：AI 推翻机器首选只认看图第二证据）。G、C 档降回待审，不多放。「整理本无字」的 src-1／B99 类裁定一律不放，留网站人审。`RulingStore.put` 对模型判的 admit_ok 一律要第二证据，B/A 档暂按更严口径，文意通道覆盖率略降，下一版放回（#2607）。全唐文书配置要加 `ruling_carve_pairs: 全唐文`。史記 03、脉经 01 A/B 两臂逐字节同；降档效果看殿本 release_bench。
> - **切分改缺省**：#2599 `column_end.e_fringe_max` 缺省 4（书层 `e_fringe_max: null` 关）、jiazhu_net 孤格右半不收单行小注邻格（殿本书层 `jiazhu_net: ""` 可撤，ZM 升钉时定）；#2544 end_rule_trim、#2562 side_rule_trim、#2569 manual_ink_fit 缺省开；#2555 manual-cells 墨比重算；#2564 roster_frag_fix（写本组 row_segment 过期）。脉经 47:4 那格按 #2599 A/B 已不复现，CV2 另线在跟。
> - **缺省关的新开关**（书层开，开前自己 A/B）：#2594 `column_warp.edge_expand`、`column_band.side_cut_keep_blobs`（史記 02:28/02:44 CV2 逐格验收前先别开，全唐文 061 起也先不开）；#2595 出口闸 side 截半新量法（误报 51→1，开了要自己重跑 cut_gate）；#2598 head_raise_clip；#2601 嵌套小注并格（脉经开）；#2582 jiazhu_dense_rows；#2581 hold_col_flags；#2592 3b family_clf；#2610 pair final_pairs。
> - **3f glyph_ocr（#2614 #2620，缺省关）**：开 3f 的执行机要装 onnxruntime（`pip install -e .[onnx]`）并 `guji model fetch`（模型已上 R2，A2 批）；证据键 `evidence.glyph_ocr={rank,s}`；3c `glyph_candidate.ocr_fuse` 缺省 0（建议 0.01）。全唐文等 decide-bench 放错 0 后由 QTW 开。
> - 评测：decide bench 两段走（#2576 #2580），一次多重放 char_decide（脉经约 8 分钟）；`lib=heldout`（#2600 #2606 #2628）需 manager 含 #1767。汉书 cut-lr-frame 不可信（缺 23% 样本），左右框金标待补。史記 03 p36 两臂挑的 alt 列不同，CV3 在查。
> - 其它：#2589/#2590 manual-cells 认 kind=blank；#2611–#2613 混用字组 v2；#2627 规范 IDS 表 v1；#2622 待审单不再出单格图。#2623 关系库同步已撤回（#2635），与 #2625 一起 v0.10.33 再带。
> - 不在本版：#2591 own_ink_trim、#2607、#2641、#2643、#2644 → v0.10.33。
> - 跑 cv 全套要装 shadow extra（joblib、sklearn），缺了 26 条红是环境问题。

- 文档（12-04，CV4）：新增 `doc/4-定字/witness3通道.md`，写明 witness3「三证人同源只算一票」与史記／殿本回放数据；纯文档，不动代码、不动指纹。
- **改指纹（只 `decide_gate` 一步；缺省自动；CV0 2026-12-04，总管令；#2625 已合进 v0.10.32，关系库同步 #2623 已撤回，所以本版摘要等于基线、参数 dump 不变，指纹不变）**：`DecideGateParams` 加自动填字段 `hanzi`＝`hanzi.slices.variant_digest()`（`gates/decide_gate._edge_variants` 读的单字 variant 边那一片），与接入基线 `BASELINE_VARIANT` 相同不进参数指纹，库这一片变了才进、本步产物才过期。起因：#2623 关系库同步后单字异体对摘要 `var-da1103c2acd6`→`var-30dadace7dd1`（新增 2,828 对异体边，含生僻扩展区字），gate 读口变了而指纹没跟（#2623 条目「未覆盖」那句）。影响面：decide_gate 是只检测、产物不被任何步骤读（模块头第 2 条），所以只让各书的 `decide_gate` 产物判过期，别的步骤与产物逐字节不变；`rare_codepoint` 等旗可能略多。fp-check 比 code_hash 看不出参数指纹的变化（0 步变），变化在参数 dump 里。
- 文档（12-04，u 迁移清扫）：`doc/参考/字格永久编号u.md` 去掉「没装 manager 才退回 cv 自带 `scripts/export_guji_format.py`」的旧说法（该脚本已不在仓里）；只改文档，指纹不变。

- PATCH（关系库同步到 hanzi-ddd48186044c（发布号 2026.12.1，上一版 hanzi-6793f7864c8f）；数据与读口护栏，不改任何 Step；`hanzi/db.py` 在 glyph_candidate 的 `code_deps` 里，已登 code_equiv（改的 `export_variants_json` 包内无调用方），fp-check 0 步变；hanzi 拆仓线 H1，Sheldon 12-04 同意同步）：`config/hanzi/` 换成新版（核心包 edges／forms／sources、清单、versions；部件包与形近对表不变）。新版＝旧版＋45 条小表积压边（30 条刻本实证、15 条永不并组）＋项目组字表 `local:zibiao`（核后 37,135 条边：异体 32,940、简繁 4,195；134 条未收字形进 forms）。**字表新边按字书核过（CV3 12-04，用户令）**：#2623 原带的 37,909 条里，别的来源没支持的 3,202 条（汉典机核）——2,427 条字书支持或同指，留并在 note 列写依据；774 条汉典查无依据或缺字头（含 噌/噲、奼/𠇔 两对明显误连，待下次动语料版本时记进 `never_group.json`；这次不动该文件，免得钉了语料 v14 的册撞 CorpusDrift），移出边表，单放 `config/hanzi/pending/zibiao_pending_edges.tsv`（待核边，不进读取、放行闸读不到，哪本书放行碰到了再核）；頋/𩒒 真异体补留；杞/𣏌 按用户 12-04 定保留。字表**只当证据**：不进 `SOURCE_FAMILY`、不参与「几家字典确证」，读口 `export_variants_json` 不导出（`schema.LOCAL_DATA`，与 hanzi 仓同一处护栏）。影响面（用 D1 现读册配置核过）：简繁摘要不变；异体族摘要变（`fam-35386c2ef497`→`fam-b52bcaa245bc`，443 个字的族不同）、单字异体对摘要变（`var-da1103c2acd6`→`var-30dadace7dd1`）——开着 `glyph_candidate`／`context_rank`／`fuse` 的册才会因此过期，现有只有脉经 2、朱楓林集 1 开着 glyph_candidate，二者都钉在 cv 0.10.27，跟 dev 的册没有读这两片的，**0 册过期**。**未覆盖**：`gates/decide_gate._edge_variants` 读的是全部单字 variant 边（新增 2,828 对，含 𨧾𨨭 这类生僻扩展区字），该检测只出旗不判字、不进指纹，`rare_codepoint` 旗可能略多（待 CV0 定要不要进指纹）。同时重跑 `scripts/build_near_groups_v2.py`：1 对 near→variant，`dict` 类 same +3／related −1／none −2（现役读口取值不变，测试守着）。测试 `tests/test_hanzi_slices.py` 里「读到基线」那半改成换掉读口造出来，并加一条断言现版已越过异体族基线。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 glyph_candidate／glyph_analyzer 产物逐字节同、37 步 code_hash 与 dev 逐位相同，已登 code_equiv，新 code_dep `clustering.uni_ocr` 经 SPLITS 合回；CV3 2026-12-04，Sheldon 定）：新小步 3f `glyph_ocr`（外部单字 OCR，fang718 PP-OCRv6 Unicode 模型，模型表 kind `glyph_ocr_unicode`，R2 分 4 片；许可登在 `config/model-provenance.json`），每格存前 50；3c `glyph_candidate.ocr_fuse`（λ，建议 0.01）并进候选重排；收尾 `glyph_analyzer` 读到就加 `evidence.glyph_ocr`（12-04 由 `u` 改名，免与字格永久编号 u、待审格 `ocr` 撞名）。extra `onnx` 加 onnxruntime。全唐文 char-candidates 3c 首位 72.9→78.4。
- PATCH（不进指纹；GM 2026-12-04，Sheldon 定「同意清掉」；与 guji-manager #1792 配套）：待审单不再出单格图／同字例／相似字字形图。`feedback.pending_cells.pending_cells` 不再产 `img`／`sprites`（`images`／`out_dir`／`max_side` 形参保留但忽略；`--no-images` 参数删）；manager_api 导出 `patch_reader`（格号→字块图文件，看图对照图现切用）；`release_support.smoke` 不再查单上引用的图；删 `scripts/zhengli/{sprite_build,alt_build,ex_build}.py` 及其测试。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 glyph_candidate／glyph_analyzer 产物逐字节同、37 步 code_hash 与 dev 逐位相同，已登 code_equiv，新 code_dep `clustering.uni_ocr` 经 SPLITS 合回；CV3 2026-12-04，Sheldon 定）：新小步 3f `glyph_ocr`（外部单字 OCR，fang718 PP-OCRv6 Unicode 模型，模型表 kind `glyph_ocr_unicode`，R2 分 4 片；许可登在 `config/model-provenance.json`），每格存前 50；3c `glyph_candidate.ocr_fuse`（λ，建议 0.01）并进候选重排；收尾 `glyph_analyzer` 读到就加 `evidence.u`。extra `onnx` 加 onnxruntime。全唐文 char-candidates 3c 首位 72.9→78.4。
- PATCH（只加读口，wenyi 不进指纹；GM2 2026-12-04，混用字组 v2 第 3 步 cv 部分）：`groups.wenyi.wenyi_groups_for(book, series=None, vol=None)`——按层级取组（global 都要、series／book／vol 要对上），再按 series→book→vol 套 `overrides`（低层盖高层，`drop` 撤销）；`mixed_pairs_for` 出这本书的放行 A 档字对（wenyi_kind=mixed 组内两两），`no_page_chars_for` 出不出人工看图页的字。系列由调用方从书配置读，cv 不认书名到系列。manager_api 加 `wenyi_groups_for`、`wenyi_mixed_pairs_for`（manager 先补 `_FALLBACK`（guji-manager #1776 已合），cv 后合：manager 守卫允许兜底表比 cv 门面多，反过来 cv 的 manager-suite 红）。不改 handling.json、FLOW_GROUPS、`release_gate.CONTEXT_PAIRS_DEFAULT`。
- PATCH（只动不进指纹的登记表与读口，指纹不变；GM2 2026-12-04，混用字组 v2 第 2 步，sheldon 定、Book 派）：`config/near_groups/wenyi.json` 升格为混用字组登记表（`wenyi/2`）——每组加 `wenyi_kind`（mixed 混用只按文意、只有它进 A 档／partial 偶尔可分；CV3 审：不叫 kind 免得和 registry 混）、`layer`（global／series／book／vol）、`human_page`（与 wenyi_kind 独立）、可选 `parent`；顶层 `overrides` 低层盖高层，只盖本表的键、不改 handling.json。取值：己已巳、日曰 global mixed；未末 global partial、`human_page:false`；新组 `wushu` 戍戌 series=wenyuange（parent wxs，戊不在内）；全唐文日曰覆盖成 partial。日曰 aspect 不在本表，照旧开着（handling.json）。`groups.wenyi` 加校验与 `entries()`／`overrides()`；旧读口 `groups()`／`chars()`／`no_human_groups()` **只出 layer=global**，所以旧 manager 读新 cv 结果与改前相同（jys、ry、wm），文渊阁戍戌不会当全书生效。按书取用的 `wenyi_groups_for(book)` 在第 3 步。
- PATCH（纯搬家，指纹不变——registry 已登 code_equiv，fp-check 0 步变；GM2 2026-12-04，混用字组 v2 第 8 节，sheldon 定、Book 派）：库匹配否决对去重，`config/near_groups/hand.json` 删除，20 对并进注册字组表 `registry.json`——16 对挂在所属注册组的新键 `veto_pairs`（jys 3、ry、rr、wm、ly、dt、wj、zh、yh、xz、yt、em、hou、chuo 各 1；一对只登一次），4 对单立对 廣贋 夬夫 匕七 揀棟 放顶层 `veto_pair_groups`（id 同 v2.json 的 `p:` 组；不进 FLOW_GROUPS，免得改字组流程分流），案底 note 原样带过去。`confusable.hand_pairs()` 改读这里（按码位序）；`NEVER_MATCH_FAMILIES` 与原 20 对逐对相等、manager 底库清单 `_never_match_hash` 同值，v2.json 重生成只有 `_doc` 一句变。
- 新功能（**缺省空**，书层才开；PATCH；指纹不变——没写名单的书 37 步 code_hash 与 dev 逐位相同，已登 code_equiv；CV3 2026-12-04，Sheldon 12-03 采纳）：`glyph_match.stages.pair.final_pairs` 人定终判对名单（如 `["寇𡨥"]`；空＝现行：final 开着时所有档 3 的对都能定字；写了即视同 final 开着，只有名单内的档 3 对能定字）
- 测试修复（只改 config 登记，不动 Step，指纹不变；CV4 2026-12-04，CV0 报）：#2593 合 dev 后 `test_config_registry` 红（`config/carve_pairs/` 未登记）。`config/registry.yaml` 登记 `carve_pairs/`。（vis_ruling 三条测试红已由 #2597 修。）
- **改指纹（seed_admit 起过期；缺省开；CV4 2026-12-04，总管令；叠在 #2593 之上，同随 #2593 单独发 PATCH）**：文意放行通道也过放行闸。①折叠组 `fold_ctx_vias`（`fold.via=ctx`）与字组流程里只靠文意大模型（`ctx_l3`／`ctx_llm`／二审小组）给字的补放，按新函数 `release_gate.ctx_release_gate` 判档——B（等于机器首选或整理本字）、A（纯文意组）放；strong 的 G 须有看图路（文意通道上没有，实际＝拦）；非 strong（mid、单遍）只限 A／B 档；C 不放。被拦：折叠组记 `evidence.release_gate_hold`（`via=fold_ctx`）、字组流程待审原因 `group_flow_release_gate`（trail 记 `release_gate`）。书级开关 `ctx_release_gate`（缺省开，不进参数 dump；关＝回闸前口径，只用于复现旧包），刻形字对表沿用 `ruling_carve_pairs`。L1 规则、L2 小头、成对字位置判法、别的非文意解法也给同字的格不拦。②`RulingStore.put` 新增 `admit_ok`／`ev`：模型判的写 `admit_ok=True` 前校验第二证据（看图路版本 vis-o1／src-1，或 `ev` 含 vision／search），缺则写 False 并记 `admit_hold=no_second_evidence`；人判不校验；不给这两个参数时 payload 逐字节同。
- **改指纹（seed_admit 起过期；缺省开；CV4 2026-12-03，总管令、GM3 审口径；不随 v0.10.32，单独发 PATCH）**：AI 放行闸下沉 cv（`groups/release_gate.py`：`second_evidence`／`release_tier`／`release_gate`，与 manager `collect.py` 同名同参，manager 可改共用），`vis_ruling` 通道命中裁定后过闸——AI 字等于机器首选或整理本字（B）、纯文意组己已巳日曰（A）放；形近组内但与二者都不同（G）须有看图路（vis-o1／src-1）或检索出处；组外（C）、非 high、`ab`／`conf_ab` 两路不一致不放，记 `evidence.release_gate_hold`。书级开关 `ruling_release_gate`（缺省开，不进参数 dump，只用于复现旧包）。通道 `fold_ctx_vias`、L3 mid／非 strong 另在后续 PR。书级 `ruling_carve_pairs`（缺省空；全唐文设 `全唐文`，`config/carve_pairs/全唐文.tsv` 是 manager 表的拷贝，测试断言两边相等；A 档不受它拦）；纯文意组并入千干（随 manager #1715）。G 档「推翻机器首选」子类（整理本无字或＝机器首选、AI 字≠机器首选）第二证据只认看图路，检索出处不够（GM3 AI放行规则第 10 节，与 manager #1715 同步）。单测 `tests/test_release_gate.py`。
- PATCH（纯评测注释，不碰 Step，指纹不变；CV2 2026-12-04，CV0 批）：`cut-2d` 脉经册 1 `lost_cols` 登记（4 列）加注——1:18:12（`jiazhu_dense_rows`，人钉优先）、1:56:3（`col_slots` 册 1 表）有修法、待册 1 升钉时一起写（整册 A/B 丢列 4→2、好转 5 变坏 0）；1:37:2 生产带字形库是对的、bench 没带 `glyph_lib` 记丢；1:52:10 暂无修法。登记数不变。
- **改指纹（seed_admit 起过期；缺省开；CV4 2026-12-03，总管令、GM3 审口径；随 v0.10.32）**：AI 放行闸下沉 cv（`groups/release_gate.py`：`second_evidence`／`release_tier`／`release_gate`，与 manager `collect.py` 同名同参，manager 可改共用），`vis_ruling` 通道命中裁定后过闸——AI 字等于机器首选或整理本字（B）、纯文意组己已巳日曰（A）放；形近组内但与二者都不同（G）须有看图路（vis-o1／src-1）或检索出处；组外（C）、非 high、`ab`／`conf_ab` 两路不一致不放，记 `evidence.release_gate_hold`。书级开关 `ruling_release_gate`（缺省开，不进参数 dump，只用于复现旧包）。通道 `fold_ctx_vias`、L3 mid／非 strong 另在后续 PR。书级 `ruling_carve_pairs`（缺省空；全唐文设 `全唐文`，`config/carve_pairs/全唐文.tsv` 是 manager 表的拷贝，测试断言两边相等；A 档不受它拦）；纯文意组并入千干（随 manager #1715）。G 档「推翻机器首选」子类（整理本无字或＝机器首选、AI 字≠机器首选）第二证据只认看图路，检索出处不够（GM3 AI放行规则第 10 节，与 manager #1715 同步）。单测 `tests/test_release_gate.py`。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 border_detect 产物逐字节同，已登 code_equiv；CV1 2026-12-04，ZM vol38 p66 问）：`border_detect.head_raise_clip`——丢掉内框落在页图顶之外（`inner_y<0`）的抬头框并打列旗 `head_raise_clipped`；殿本 38 p66 人裁抬头（6–8 列，按旧上框裁）在 `hline_hints.top=75` 之后推出页外，开了抬头框清空，人裁数据不动。
- PATCH（只加日志，产物逐字节不变；`seed_admit` 本就在 #2555 起过期之内；CV3 12-04）：一列多份备选（`alt_pick_k`）时，a2 起每份也写『alt_cut 选列明细 a<N>』日志（列,结局,主遍待审,备选遍待审），与 a1 同口径。
- PATCH（**缺省关的开关改量法**；指纹不变——`side_clip_min` 关着时 cut_gate 产物逐字节同，已登 code_equiv；开着它的册 `cells_foreign[].side` 与列旗 `cell_side_clip` 会变，要重跑 cut_gate 才是新口径；CV2 2026-12-04，Book 扫 v0.1 册、CV0 派）：出口闸 `cell_side_clip`（字框左右沿切在字里）压误报。Book 用第一版扫史記 42 册、全唐文 60 册、脉经册 1 的现行主包命中 81 格，1 倍逐格看图真截半 30 格，其余是上下版框横线被吃进框、界行或版框擦边、邻列笔画相接、鱼尾黑块。`cell_foreign.side_clip` 先扣掉这几样：框里框外都近乎通栏的横线行、斜或断续的细竖线（`_thin_lines`：细而长）、落在别的字框里的墨（新参数 `others`＝本页别列的框，`cut_gate.foreign_flags` 与 `scripts/foreign_scan.py` 传进去）、抖动成网点的黑块（改看方窗墨占比）。81 格里真 30 格全留、误报 51 → 1（剩的 1 格是带进下格字顶，也是真错），所在 59 页 12404 格没有新冒出来的；殿本 16 册 35 → 33 格（两条列旗不变）、脉经第 2 册 16 → 7 格，44.6 万格 0 新增。标签进 dataset `cut-gate-cells` 0.6.0（#361）。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 column_warp／column_band 产物逐字节同，待登 code_equiv；CV2 2026-12-03，CV0 派）：殿本雙行小注右行字被列窗右沿切半、切点落进字笔缝里（检测线程 12-03 查出约 18 格，钉不了）。`column_warp.edge_expand`（半页宽比例，建议 0.03；新模块 `seg.edge_expand`，外扩时另读可选上游 `seals` 避开印章）与 `column_band.side_cut_keep_blobs`（`seg.side_cut.keep_blob_cut`）。
- 新功能（**缺省关**，登记表不挂、书层才开；PATCH；指纹不变——没配它的书 37 步 code_hash 与 dev 逐位相同，已登 code_equiv；CV3 2026-12-03，CV4 同意先写 evidence-only）：3b 方法 `family_clf`（QTW 寇／𡨥／冠 字族 K 类＋「他」类分类器，`shape_family/1` 模型文件；只出证据 `{cls,p,p_other,give,char?}`，不定字不放行）
- PATCH（修错；指纹不变——只动格式检查，不在 Step 路径上，已按构造登 code_equiv；代码 #2589，CV2 2026-12-03 补文档与登记，GM2 报）：manual-cells 格式检查 `check_manual_cells` 认 `kind=blank`（空位钉，manager #1671；`MANUAL_CELL_KINDS` 加 `blank`）。以前全唐文 9 条空位钉过不了格式检查，`guji seg pin` 起稿自这类钉子会被拒写。row_segment 套钉子本来就照 kind 原样套，cell_shrink 对 blank 格记 empty、不裁图块（#2565），两头不用改。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 cut_gate 产物逐字节同，已登 code_equiv；CV2 2026-12-03，ZM 报、CV0 批）：`cut_gate.side_clip_min`（0＝关，建议 0.3）＋`side_clip_cells`（3）出口闸列旗 `cell_side_clip`——字框左右沿切在字里、框外还留着半个字（列窗斜了或切点太靠里；殿本 43 册 p1 第 9 列，旧闸与现有规则都量不到）。逐格量框左／右沿外侧与压沿笔画连着的墨÷框内墨（`cell_foreign.side_clip`），过阈值的格记 `cells_foreign[].side` 与 hits `cell_side_clip`，同列够 3 格加列旗；只记旗不拦，人钉的格、大印下的格不量。殿本 16 册旧包 41.7 万格命中 35 格、看图 34 格真截半，列旗 2 列都是真错。离线扫描 `scripts/foreign_scan.py` 同口径加 `side` 列与 `--side-min`／`--side-cells`（只读现行包，不重跑）；`cut-gate-cell` 的规则旗表加 `cell_side_clip`。单测 `tests/test_cell_foreign.py`。
- PATCH（纯评测，不碰 Step，指纹不变；CV2 2026-12-03，CV0 定）：`cut-gate-cell` 把「并或劈后像单字」的坏格（labels `kinds` 带 `char_like`，图上看不出错、靠字层兜底）单列：另报不含这类的 `recall_visible`／`visible`，`by_kind.char_like` 照出；`char_like_reviewed`＝金标 `bench.json` 记这本书逐格看过没有。主指标 `recall` 仍数全部坏格，基线不动。配套 dataset cut-gate-cells 0.5.1（脉经 11 格）：脉经开 cellq_v2 总检出 42/54、不含这类 37/43。
- 新功能（**缺省关**，书层开；PATCH；指纹不变——关着时 row_segment 产物逐字节同，已登 code_equiv；CV2 2026-12-03，CV0 批）：`row_segment.jiazhu_dense_rows`（要 `jiazhu_rows`）雙行小注密排分行做进共用代码 `impl/keben/jiazhu_split.dense_rows`，开着时取代脉经书仓钩子 `jiazhu_step.row_split`。一段两行一起判：按大字格数切得规整（切线不压墨、格高都在均高 ±12% 内）＝与大字同距，照旧；不同距的行才在密排字距（大字格距 0.5–0.9）对应的字数里挑代价最小的，另一行跟着按密排切（字数 ±1）；只占 1 个大字格的段不接。起因：原钩子只在「另切」的字数里挑，没有「照旧」这个候选，正常小注被多切（脉经册 1 p18 c12 跟丢、p54 c6「三」劈开、p12 c12 多出空格；人核过的 8 列错 7 列）。脉经册 1、2 去人钉 A/B（cut-bench 金标 780 列，对照原钩子）：跟丢 12→10 列，劈字 327→301 格，字数对的列 731→737，整列全对 682→684（好转 1:15:5、1:54:6、2:22:3；1:18:12、1:32:6 不再跟丢，1:12:12 劈字 6→0；2:67:12 记为变差是金标照抄了原钩子多切的格线，新切法「一」在整格里也对）；金标外 27 页只变 1 列（2:63:4 原钩子多切出一个空格，新切法对）。密排行里带「一曰」这类扁字的仍会并字（1:13:5、1:13:8、1:13:11），要人钉。脉经书层开不开、何时开由 MJ／CV0 按书层 A/B 定，出过 v0.1 的册不重跑。
- PATCH（只加日志，产物逐字节不变；`seed_admit` 本就在 #2555 起过期之内，不登 code_equiv 或随 v0.10.32 合；CV3 12-03，CV4 同意）：`seed_admit` 选备选列时加一行日志『alt_cut 选列明细』，逐候选列记结局（pick／gain／ink_cv／first_tall／rate／unmatched／same_box）与主遍、备选遍待审数，`_pick_alt_cols(trace=)`；同代码同输入两遍选列不同（史記 03 p36 第4列）时先看这一行。
- PATCH（修错；指纹变更：cell_shrink（2e）起过期，建议并进 v0.10.30 与 #2555 等改指纹的版本同批，不单发；CV4 2026-12-03，GM2 报）：职名列／人钉整列（`roster` 路径 `_roster_crops`）里 Step3 或人钉成 `kind=blank` 的格，不再裁图块、记 `cell_type=empty`（以前一律记 char 并裁图，版框／印迹被下游认成字：全唐文 040:86:9:1 出「卜」，054:84:9、057:90:9、060:195:9 同；030:92:2:1–3 疑同源）。已出 v0.1 的册不重跑，靠 manager 侧 swap 时 blank 位兜底。
- PATCH（新开关，缺省关、关时不进参数 dump，产物逐字节不变，cut_gate 登记 code_equiv；CV0 12-03）：`cut_gate.hold_col_flags`——列旗前缀命中的列（如脉经书级钩子 row_split 的 `jiazhu_row_split+N`，人核 8 列错 7 列）正文字格全记 hold，定字收尾降回待审 seg_defect；人钉格不拦。脉经建议书层写 `hold_col_flags: jiazhu_row_split`。
- PATCH（纯评测，不碰 Step，指纹不变；GM2 2026-12-03，CV0／CV4 定）：decide-bench 身份账两段走：环境变量 `GUJI_BENCH_UID_ADVANCE=1`（manager 只在 bench 一次性副本上设）时，`run.py` 先用现行代码跑 exp，再 `guji uid advance <册> --products <这份产物>` 进副本身份账（不 db sync），只重放收尾步再打分；advance 前后对账写 `uid_gone-<名字>.json`。decide／decide-gate／decide-groups 的 metrics 出 `uid_gone_ruled`（旧 u 接不上又挂人裁／AI 裁定／钉子的格数）、`uid_gone_ruled_cells`、`uid_gone_cells`、`uid_new_cells`；可信门第 7 条 `uid_gone_ruled`>0 判 failed（不分 strict）。decide-gate、decide-groups 也出 `uid_gap_pages`／`uid_gap_strict`（groups 读各金标集子目录）。没设变量行为不变。取代同日方案 A（#2576 只对快照 advance：现行代码选的备选列与快照不同，只补快照不够）。
- PATCH（修错，纯评测，不碰 Step，指纹不变；CV4 2026-12-03，GM2 报）：decide bench `strict_uid` 不再传给 run.py：v0.10.29 实跑殿本／脉经 6 项 bench 因 run.py 一见账缺口就退出码 2 整跑崩、出不了 `uid_gap_pages`。现 run.py 缺口只提醒＋写 `uid_gaps-*.json`，bench 照常评分并记 `metrics.uid_gap_pages`，`strict_uid` 只让可信门判 failed；独立跑 run.py 带 `--strict-uid` 改为评完分才退出码 2。

- PATCH（修错，不碰 Step，指纹不变；CV4 2026-12-03，SJ 报）：`cell_image.cell_boxes`／`char_boxes` 的同列上下文框只留与本格纵向间距≤ctx 个本格高的（列尾格后追加了别处的框时，「下邻」曾串到列顶，ctx 条图被拉成整列）。
- PATCH（不碰 Step，指纹不变；CV4 2026-12-03，协调者／CV2 提）：`feedback/cell_image.crop_cell_by_key` 加 `box='cell'|'char'`：缺省 `cell`（cells 产物 `quad_page`，旧行为）；`char`＝`char_index` 的字框 `bbox_page`（新增 `char_boxes`，同样 W−1−x 镜像），出标注页画框一律传 `box='char'`（Book 12-03 定）。
- PATCH（指纹变更：column_end、row_segment 起过期；CV2 2026-12-04，Sheldon 经 CV0 定）：①`row_segment.jiazhu_net` 孤格右半规则加 `lone_veto`：紧挨單行小注 `jiazhu_solo` 的上下邻格不当孤格收成右半（殿本 01:161:6、162:7、182:1 三列变坏的根因），殿本 cut-2d 开 v3 vs 关 好转 0、变坏 0（col_exact 0.9969 两臂同），殿本书层 `jiazhu_net: ""` 可撤；只影响有 solo 的版式，其余书不变。②`column_end.e_fringe_max` 缺省改 4（写 null＝关，关着只在算指纹时去键）：cut-2e-frame 前后对比（开 e_fringe_max=4 vs 现缺省）脉经 1 好转 1、变坏 0（原 47:4 变坏在当前 dev 不复现），殿本 0/0、全唐文 053 0/0，史記、汉书 12-03 已测 0/0，朱楓林集书层原就是 4。
- PATCH（纯工具，不碰 Step，指纹不变；CV2 2026-12-03，总协调定规矩、CV0 批）：新脚本 `scripts/cut_recheck.py`——出标注页／试读页之前的切分复核清单与 1 倍格图（带上下邻格）。进清单：点名要出页的格（`--ids`）、`char_decide` 没放行的格、自动格字框质量模型分 ≥0.9、**人钉格按钉的框（收到框内墨迹）过同一个模型** ≥0.95（出口闸对人钉格不打分，这里补上；不能用最终 `bbox_page`，人定框的裁图框外扩、相邻相叠）。起因：脉经第 2 册试读页 Sheldon 点的 6 格全真错，4 格在 3 个人钉列、1 格界线落在字内空档（线上无墨，只有读字报得出）。脉经第 2 册 pins5 包 15,550 格：不点名时进清单 411 格（没放行 337、人钉格 60、自动格 43，有重叠；A 档 63），6 格中 5 格在内（余下 18:10:1a 邻格 0.88，差一点到 0.9）；人钉 60 格人看真错 15 格 10 列、15 格是列端钉框带版框线。用法见 Wiki「2-切字·出标注页之前」。

- PATCH（纯工具，不碰 Step，指纹不变；CV2 2026-12-03，MJ 实战反馈）：`scripts/cut_recheck.py` 没有模型时也能排序——新增 `h`／`h_why` 两栏（numpy 就够）：出口闸产物里本格或上下邻格的 `cell_foreign_ink` 旗、界线上有墨穿过、格内墨高偏离格距，三项归一后取最大；本页没有模型分（`--net ""`）时没放行／点名的格 `h` ≥ `--h-min`（0.7）排 A。清单缺省先档位再分数从高到低排（`--sort page` 回页序）。脉经第 2 册没放行的 337 格：无模型 A 档 66 格含 Sheldon 点的 5 格中的 4 格（模型 A 档 63 格也是 4 格），整册 30 秒。人钉格的筛查仍只有模型能做，脚本头写清了依赖（torch 与权重只有 `cellq`／`pin` 两项要）。
- PATCH（**缺省开**；指纹变更：cell_shrink 起过期，书层写 `manual_ink_fit: false` 的书不变；CV2 2026-12-03，Sheldon 定）：`cell_shrink.manual_ink_fit` 缺省改开（只作用于人钉定框列）。关时只在算指纹时去键（同 #2287 做法）。A/B（全唐文 053、朱楓林集、脉经册 1、汉书 02／26）cut-2e-frame／cut-2e-ink／cut-2d 好转 0、变坏 0；史記、脉经、全唐文原本书层已开。`inner_frame_cross_stop` 同批量过：全唐文 cut-2e-frame 变坏 3、史記变坏 11，不转缺省（过程见 ai-team `domain/CV/A22/切字缺省开-cross_stop与manual_ink_fit-2026-12-02/`）。
- 新功能（**缺省开**；PATCH；指纹变更：cell_shrink 起过期——各书列首／列尾带框线的格框变）：`cell_shrink.end_rule_trim`（新模块 `seg.end_rule`）列首格上沿、列尾格下沿剥掉框里的版框横线行（1px 也算，Sheldon 12-02 定），原紧框左右被线撑开的一并收回到字墨；穿线笔画护栏；印章、骑线格不动；长度阈值按半页宽比例。新 bench `cut-tb-frame`（`eval.cut_tb_frame`：列端格带框格数，按像素量）。书层写 `end_rule_trim: false` 关。A/B 见 PR（CV2）。
- PATCH（指纹变更：cell_shrink 起过期；缺省输出变，附 A/B；CV2 线，Sheldon 12-02 定）：cell_shrink 新开关 `side_rule_trim` 缺省开——字框左右边带进的界行／版框竖线（从框边连续伸出框外 ≥0.25 框高、线宽 ≤ 页宽 0.74%）收到线内沿再贴墨，只动 `bbox_page`／宽，字块不变，旗 `side_rule_trim`；像素阈值按页宽比例。新 bench `cut-lr-frame`（金标 dataset char-segmentation/cut-lr-frame 0.2.0，Sheldon 人判 190 格，1px 也算带框）。
- PATCH（指纹变更：column_end、cell_shrink 起过期，朱楓林集除外——书层原本就开；CV2）：列端粘框三开关缺省开 `column_end.b_margin`、`cell_shrink.frame_band_dense`、`cell_shrink.frame_line_tail_all`（#2213 起书级）。脉经、史記、汉书、朱楓林集 cut-2e-frame／2e-ink／2d／alt-cover 前后对比变坏 0；`column_end.e_fringe_max` 仍缺省不限、只留朱楓林集书层（脉经开它 cut-2e-frame 变坏 1 格 47:4 列首）。关着（书层写 false）只在算指纹时去键、与改缺省前逐位相同。
- PATCH（指纹变更：row_segment 起过期；#2555，Sheldon 线）：row_segment 1.56，人钉整列格（manual_cells）与职名列的格按落定的格框补算 `ink_ratio`（原落默认 0.0，GM4 报全唐文 030 b9 第 92 页）。不在 v0.10.29，留到下一个改指纹的版本。

## [0.10.31] - 2026-12-03

> 发版说明（CV0）：PATCH，只动评测与出页工具，**指纹不变**，各书不用改钉。从 v0.10.30 切、cherry-pick #2570 #2573 #2574 #2575 #2576；dev 上改指纹的 #2555 #2544 #2569 #2572 不在本版，另出合并版。
> - #2575 修 #2557/#2558：带 `strict_uid` 时 decide bench 不再整跑崩；照常评分并记 `metrics.uid_gap_pages`，`strict_uid` 只让可信门判 failed。GM2 用本版重标崩掉的 6 张单。
> - #2576 decide-bench：`GUJI_BENCH_UID_ADVANCE=1` 时快照切分先补进副本身份账（只写 bench 一次性副本账、不进中心账；manager #1682 在 bench 副本上设）。
> - #2573 `crop_cell_by_key` 加 `box='cell'|'char'`（缺省 cell 不变）；出标注页画框一律传 `box='char'`。
> - #2574 同列上下文框按纵向距离过滤（修列尾格的下邻串到列顶）；SJ 列尾格请重新取图。
> - #2570 新脚本 `scripts/cut_recheck.py`：出标注页前的切分复核清单与 1 倍格图，用法见 Wiki「2-切字·出标注页之前」。
- PATCH（纯评测，不碰 Step，指纹不变；GM2 2026-12-03，CV0 定方案 A）：decide-bench `run.py` 取回冻结快照后，环境变量 `GUJI_BENCH_UID_ADVANCE=1` 时先 `guji uid advance <册> --products <快照>` 把快照切分补进副本身份账（manager 只在 bench 一次性副本上设，不 db sync、不进中心账），再跑 exp；之后身份账覆盖检查仍报的页才是真缺口。没设变量行为不变。
- PATCH（修错，纯评测，不碰 Step，指纹不变；CV4 2026-12-03，GM2 报）：decide bench `strict_uid` 不再传给 run.py：v0.10.29 实跑殿本／脉经 6 项 bench 因 run.py 一见账缺口就退出码 2 整跑崩、出不了 `uid_gap_pages`。现 run.py 缺口只提醒＋写 `uid_gaps-*.json`，bench 照常评分并记 `metrics.uid_gap_pages`，`strict_uid` 只让可信门判 failed；独立跑 run.py 带 `--strict-uid` 改为评完分才退出码 2。
- PATCH（修错，不碰 Step，指纹不变；CV4 2026-12-03，SJ 报）：`cell_image.cell_boxes`／`char_boxes` 的同列上下文框只留与本格纵向间距≤ctx 个本格高的（列尾格后追加了别处的框时，「下邻」曾串到列顶，ctx 条图被拉成整列）。
- PATCH（不碰 Step，指纹不变；CV4 2026-12-03，协调者／CV2 提）：`feedback/cell_image.crop_cell_by_key` 加 `box='cell'|'char'`：缺省 `cell`（cells 产物 `quad_page`，旧行为）；`char`＝`char_index` 的字框 `bbox_page`（新增 `char_boxes`，同样 W−1−x 镜像），出标注页画框一律传 `box='char'`（Book 12-03 定）。
- PATCH（纯工具，不碰 Step，指纹不变；CV2 2026-12-03，总协调定规矩、CV0 批）：新脚本 `scripts/cut_recheck.py`——出标注页／试读页之前的切分复核清单与 1 倍格图（带上下邻格）。进清单：点名要出页的格（`--ids`）、`char_decide` 没放行的格、自动格字框质量模型分 ≥0.9、**人钉格按钉的框（收到框内墨迹）过同一个模型** ≥0.95（出口闸对人钉格不打分，这里补上；不能用最终 `bbox_page`，人定框的裁图框外扩、相邻相叠）。起因：脉经第 2 册试读页 Sheldon 点的 6 格全真错，4 格在 3 个人钉列、1 格界线落在字内空档（线上无墨，只有读字报得出）。脉经第 2 册 pins5 包 15,550 格：不点名时进清单 411 格（没放行 337、人钉格 60、自动格 43，有重叠；A 档 63），6 格中 5 格在内（余下 18:10:1a 邻格 0.88，差一点到 0.9）；人钉 60 格人看真错 15 格 10 列、15 格是列端钉框带版框线。用法见 Wiki「2-切字·出标注页之前」。

## [0.10.30] - 2026-12-03

> 发版说明（CV0）：PATCH，只动评测，**指纹不变**，各书不用改钉。从 v0.10.29 切、cherry-pick #2563 #2566（dev 上改指纹的 #2555 不在本版）。
> - #2566 cut-gate bench 真值改按最终产物算，`score_rev` 升 2，旧口径留 `*_rs` 副指标；配 dataset cut-bench 1.7.2（#348）。GM2 用本版重标，带 `--strict-uid`。
> - #2563 cut-gate bench 多报一档 suspect（不计说明性的粘连／可改善旗）。

- PATCH（纯评测，不碰 Step，指纹不变；CV2 2026-12-03，CV0 定）：`cut-gate` 真值改按最终产物算（`score_rev` 2，不可与旧值直比）：`row_segment` 的格里 `cell_shrink` 判成空格的不算字，剩下的格再对金标；金标是字而产物清空记丢字坏列、留在分母（`dropped`）。旧口径留副指标 `*_rs`。起因：脉经逐格核对，6 列只因列尾框线／污点被 row_segment 记成字而算坏，最终产物其实对。框级错（字框长进邻字、被切）仍归 `cut-gate-cell`：cut-bench 紧框没跟线位订正，直线格线表达不了字间交错，试算史記坏列 9→103，不能用。配 dataset cut-bench 1.7.2（#348）一起重标。
- PATCH（纯评测，不碰 Step，指纹不变；CV2 2026-12-03）：`cut-gate` 多报一档 `suspect`（`suspect_recall`／`suspect_false_alarm`／`suspect_precision`，逐列 `suspect`）：拦，或带说明性旗 `cut_touching`、`cut_improvable` 以外的任一旗。起因：脉经 695 列、史記 275 列上九成好列带这两条旗，带旗列的坏列率与全体持平（脉经粘连 ≥1 条 5.8% 对全体 5.6%），条数门槛 `touching_min`／`improvable_min` 怎么取都分不开好坏列，「拦或旗」一档因此没有分辨力（好列被旗 0.88／0.90）；不计它们后脉经检出 20/38、好列被旗 0.20，史記 7/9、0.37。主指标 `any_recall` 与护栏不动，基线不用重标。
- 【PATCH，row_segment 指纹（只开了开关的书）】`row_segment.roster_frag_fix`（缺省开，12-03 总管定；只对配了 `roster_pages` 且给了整理本的写本组书起作用）：题署列块数碰巧等于整理本字数、实则碎块并字（『二』『三』被劈、并『十』）时按块高下限并碎块再补块数；没写键的书指纹不变；汉书 01 册 24 页 A/B 19 列变、变坏 0。

## [0.10.29] - 2026-12-03

> 发版说明（CV0）：PATCH，只动评测与文档，**指纹不变**，各书不用改钉。从 v0.10.28 tag 切、cherry-pick #2556 #2557 #2558 #2559；dev 上的 #2555（row_segment 1.56，人钉整列格补 ink_ratio，row_segment 起过期）不在本版，避免刚升钉 v0.10.27 的书又整链过期，留到下一个改指纹的版本一起发。
> - #2557 #2558 decide-bench `--strict-uid`：重放后核身份账覆盖现行切分，结果加 `metrics.uid_gap_pages`，可信门第 6 条只在 strict 时判；基线重标统一带 `--strict-uid`。
> - #2559 cut-2d `by_vol` 与总分同口径（人定列不进分母），另报 `pinned_columns`。
> - #2556 exp_framework：从切分步起跑的 A/B，两臂重放 char_decide 前先 `guji uid advance`。

- PATCH（纯评测，不碰 Step，指纹不变；CV4 2026-12-03，GM2 提）：decide bench 接 `--arg strict_uid`（转 run.py `--strict-uid`），score 把身份账缺口页数记进 `metrics.uid_gap_pages`（＋`uid_gap_strict`），可信门第 6 条：strict 且缺口>0 判 failed；没带 strict 只记不判。
- PATCH（纯评测，不碰 Step，指纹不变；CV4 2026-12-03，CV0 要求）：decide-bench 新增 `uid_cover`：重放后核身份账有没有覆盖现行切分（`UidLedger.miss_reason`／`alt_sibling`），没覆盖的页提醒并写 `uid_gaps-<名字>.json`，`--strict-uid` 退出码 2；防试跑产物不进账时带 u 的无框人裁悄悄丢、看着像「少放行」。
- PATCH（只改文档）：`doc/参考/exp_framework.md` 已知限制补一条：从切分步起跑的开关 A/B，两臂重放 char_decide 前都要先 `guji uid advance`，否则带 u 的人裁悄悄丢（CV2 12-03）。

## [0.10.28] - 2026-12-03

> 发版说明（CV0）：PATCH，只修评测。带 #2551：decide-bench 缺件拒跑不再查 read-rare 的 unicode-cjk-ab 索引（v0.10.27 decide 重标 12 单被误拦）。**指纹不变**，各书产物不过期；已钉 v0.10.27 的不必改钉，跑 decide-bench 的执行机用 v0.10.28。

- PATCH（纯评测，不碰 Step，指纹不变；CV0 12-03，GM2 报）：decide-bench 缺件拒跑（#2526）不再查 read-rare 的 unicode-cjk-ab 向量索引，只查 torch、joblib／sklearn、CNN 权重。3c 用的是按书字表的索引，不是那一份；v0.10.27 decide 基线重标 12 单因此全被误拦，而同机 3c 照常全过。索引真缺时 3c 整步失败，仍由 `variant_problems` 判变体失败、不往下评。

## [0.10.27] - 2026-12-03

> 发版说明（CV0）：PATCH。带 #2532 #2528 #2537 #2539 #2545 #2546 #2547 #2548。
> - **指纹变更：row_segment 起过期**（#2537；另 #2546 cut_gate 起、#2532／#2528 char_decide 起，都在 row_segment 下游）。已钉的书升钉后从 row_segment 起过期；**出过 v0.1 的册只标过期、不重跑**。
> - uid 账 @alt「A＋D」：CV3 的 D（#2532，seed_admit 无候选列页按 align_ref 定的列绑人裁）＋CV4 #2528（查账/入账 @alt 口径不一致报 why=ledger_sha_mismatch，只读探针）。D 的 A/B 四书逐字节一致（脉经 1 册 68 页、殿本 04 43 页、史記 20 42 页、全唐文 004 42 页，GM2）。
> - #2537 三开关改缺省开：`row_segment.page_map_expect`、`row_segment.grid_end_regrow`（60）、`cut_gate.end_ink_rows`（60，只记旗）。全唐文 64 页好转 15 变坏 0；史記写本 42 册 40 页开关两臂 border_detect→cut_gate 逐字节 0 差；**殿本书层已关**（`grid_end_regrow: 0`、`cut_gate.end_ink_rows: 0`，ZM，rev 2034727）。CHANGELOG 原写 MINOR，按 11-30「改缺省照常发 PATCH」改为 PATCH。
> - #2546 出口闸两条新旗 `cell_nonchar_ink`、`cell_overlap`（缺省开、只记不拦，不动放行）。
> - #2539 #2545 #2547 #2548 只动评测与登记表。底库仍 b37。#2544 end_rule_trim 不在本版。

- PATCH（指纹变更：cut_gate 起过期，只多旗、不动拦；CV2，QTW 12-02 报的四类漏检里的两类）：出口闸加两条缺省开的旗。①格级 `cell_nonchar_ink`（`nonchar_thick_max` 0.005、`nonchar_stroke_pct` 0.12，随 `foreign_ink`）：字框里的墨经页宽 0.12% 的方核腐蚀后剩不到 0.5%——印章残墨、折痕、污点被当成字，或格里没墨；`cells_foreign[].thick` 记比值。全唐文 031–060 钉子证实不是字的 27 格报 25（留出册 9/9，原规则 0、cellq_v2 2），好格 0/1223；脉经 2、汉书、史記 3 万格只报 3 格折痕。②列级 `cell_overlap`（`overlap_ratio` 0.1）：同道相邻两格上下重叠超过 0.1×格距（人定切分两格的框叠了）；7.8 万列只报 2 列。两条写 0 关，缺省值不进参数 dump。`cut-gate-cell` 的 `by_signal` 加 `cell_nonchar_ink`；全唐文评测份检出 12/30→21/30、误报 13 不变。

- PATCH（改 `steps/seed_admit.py`，**char_decide 起判过期**；与 CV4 #2528 同一个 PATCH 发）：没有候选备选列的页，步内读人裁绑定（`feedback.bindings.page_state`→`alt_cols_of`）改按 align_ref 已定的列算 `cells_sha`（`alt_override` 钉住），不再读磁盘上一轮 char_decide 留下的 `alt_cols`。起因：脉经 2:37:1:3「兩」等 13 格人裁在新包步内查不到字格身份账（`@alt` 后缀与账不一致）→ 退回按框绑 → review；同一事件步内步外绑定不同、还取决于上一轮磁盘状态。史記 20 八页（6,16,…,76）char_decide 与 origin/dev 逐字节相同（`scripts/code_equiv.py check --step char_decide --always`，只作证据、不登记）；测试 `tests/test_alt_cut.py::test_seed_admit_no_cand_pins_alt_cols_not_disk`。账侧（advance 登记 base／@alt 两三份）由 GM2 manager 做，两边都到位 13 格才全绑回。

- PATCH（只读探针，缺省不改任何绑定；指纹变更：char_decide 起过期——bindings.py／rulings.py 在 char_decide 的 code_deps 里，绑定行多一个 why；建议与 CV3 的 D 同一个 PATCH 一起过期；CV4 2026-12-03，总管定）：`by_u` 开着、页上有带 `anchor.u` 的事件却查不到字格身份账，且账里有这页「只差 `@alt` 后缀」的另一份状态（`UidLedger.alt_sibling`）时，绑定行记 `why=ledger_sha_mismatch`＋`ledger_sha_sibling`，别静默退回按框绑（脉经 2 的 37:1:3 等 13 格：步内 cells_sha 无后缀、账是定字后 `@alt10` 入的）。只报不改，status／bound 不变，已有 why 的行不动。

- PATCH（12-02，GM2，纯评测）：cut-2d `guard_overrides` 加脉经 99k3i35yww lost_cols 4（册 1 四列真跟丢，CV2 看图确认，出处 #21853；回收条件写在 cut.py 注释）。不动产物。

- PATCH（指纹变更：row_segment、cut_gate 起过期；CV2 Q9，Sheldon 12-02「开关尽量都直接开」）：`row_segment.page_map_expect`、`row_segment.grid_end_regrow`（60）、`cut_gate.end_ink_rows`（60）改缺省开（开着不进参数 dump，写 false／0 才进）。证据：全唐文 64 页 bench 开比关好转 15 变坏 0（page_map_expect 12＋END_GAP 3）；grid_end_regrow 只动两列（真漏字）；其余书逐字节待 GM2 cut-2d 核。出过 v0.1 的册只标过期不重跑。

## [0.10.26] - 2026-12-02

> 发版说明（CV0）：PATCH，**两个开关改缺省开**（11-30「各版式效果一致的直接缺省开、个别书在书层关」）。带 #2533 #2534 #2535 #2536 #2538 #2540 #2541。
> - **指纹变更：column_geometry 起过期**（column_geometry、row_segment 及全部下游）。已钉的书升钉后**整链过期**；**出过 v0.1 的册只标过期、不重跑**。
> - #2533 列类型兜底 `col_kind_guess`／`col_kind_route` 缺省开（关：`col_kind_guess: false`）。两版式端到端：史記 42 册 15 页、殿本 01 册 30 页，row_segment／cell_shrink 0 页不同（column_geometry／cut_gate 只多写 col_kind、col_kind_src 两键）；汉书写本 7 列命中均为人确认的非正文列。
> - #2534 `row_segment.jiazhu_net` 缺省开（jiazhu_net_v3）。脉经、全唐文、汉书、史記、朱楓林集变坏 0；**殿本 01 变坏 3/323 列（jiazhu_solo 邻格被孤格半格规则改成 jiazhu_a，殿本特有版式），殿本书层已关**（`jiazhu_net: ""`，ZM，rev 2034557）。
> - #2536 row_segment_coltext：`page_map_expect` 开着时段头尾连续无墨格不出行（END_GAP）。
> - #2538 模型表登记 cellq_v2（缺省不变）；**书层开了 `cell_quality` 的册从 cut_gate 起过期**。建议 SJ、QTW 书层开 `{cell_quality: cellq_v2, seam_mask: true}`（只打标记不拦），其他书暂不开。
> - #2535 新 bench cut-gate-cell（只动评测）；#2540 #2541 开关登记表。
> - uid 账 @alt「A＋D」（CV3 的 D＋CV4 #2528）不在本版，随 v0.10.27。底库仍 b37。

- PATCH（只动 `page_map_expect` 开着的路径，缺省关逐字节不变；CV2 Q9）：`row_segment_coltext.choose` 在 `page_map_expect` 开着时，段头或尾连续 ≥2 格无墨而参照说墨该多，就不出这一行、让该列走几何切（硬出行会把上面的字劈开凑数）。全唐文 cut-bench 64 页 `page_map_expect`＋`body_slots_tol 1.0` 开：好转 053:28:5、053:128:3、058:115:1，变坏 0，`lost_cols` 3→0。

- PATCH（只登记模型，不动 Step，缺省不变、指纹不变；CV2 2026-12-02）：模型表登记 `cellq_v2`（字框质量模型第二版：只用非测试册、加人钉列挖出的真实错格、按折线抠墨后的字块训；配 `cut_gate.seam_mask: true` 用）。`cut-gate-cell` 留出册：史記坏格检出 23/74→67/74、好格误报 36→38/1169；全唐文 12/21→21/21、误报不变。`cut_gate.cell_quality` 缺省仍空，哪本书开写在书层。

- PATCH（改缺省，缺省输出变；CV2 Q3，CV0 12-02 定）：`row_segment.jiazhu_net` 缺省 `jiazhu_net_v3`（小注格分类器当雙行小注段判据第二意见）转开；写 `""` 关。cut-2d 开 vs 关变坏均 0：脉经 1+2 册好转 13、全唐文 12 册好转 11、汉书 0/0、史記 0/0、朱楓林集 0/0；殿本待 ZM 跑，出数前书层关。影响：第二步 `row_segment` 起（cell_shrink 及以后）判过期（出过 v0.1 的册只标过期不重跑），L2。套书 segment_column 没有该参数的书缺省当关。

- PATCH（只加评测，不动 Step，指纹不变；CV2 2026-12-02，Sheldon 定）：新 bench `cut-gate-cell`——出口闸格级检测（字框外来墨规则、字框质量模型）的检出率、误报率、查准。金标 dataset `char-segmentation/cut-gate-cells`（人判过对错的格，连标注时的切分结果一起冻结），bench 不重跑切分，直接在冻结的框上调 `cut_gate.foreign_flags`／`quality_flags`，参数取书的真实配置；切分以后怎么改，这份数只反映检测本身。登记表两条「待接」换成它。

- PATCH（纯评测，不碰 Step，指纹不变；CV2 12-02）：`eval/col_kind_bench.py`——非正文列金标（dataset `char-segmentation/col-kind`）对产物：版心／劈列认出率、负例误报、认出却还切出字框（人钉列不计）；`python -m open_guji_cv.eval.col_kind_bench --items … --products …`。汉书 6 页现 7/7、误报 0、被切出 0。

- PATCH（**缺省开**；指纹变更：column_geometry 起过期，出过 v0.1 的册不重跑只标过期；CV2 12-02，Sheldon 定尽量缺省开）：`column_geometry.col_kind_guess`＋`col_kind_route` 缺省开——第一步没判出类型的版心列位、假竖线劈开的半列，第二步兜底认出、同版心一路不切；六册 9025 列命中 7 列，全是人确认的非正文列、正文列误报 0。关回：书层或册层写 `col_kind_guess: false`（关时逐字节同旧）。拒因文字「non_body_column：第一步没判出类型」不变。

## [0.10.25] - 2026-12-02

> 发版说明（CV0）：PATCH。带 #2526 #2527 #2529。**指纹不变**，升钉不判过期，不改产物。
> - #2526 decide-bench 缺件拒跑、全页失败判失败、收尾缺页记 missing；#2527 可信门 fallback_cells>0 判 failed（只动评测）。
> - #2529 CLI：没给 `--pages` 只跑 dev_set 时开跑前提示页数；`--force` 帮助写明只管已选的页。
> - uid 账 @alt「A＋D」（CV3 的 D＋CV4 #2528）不在本版，过四书 A/B 后进 v0.10.26。
> - 底库仍 b37。

- PATCH（CLI 提示，不碰 Step，指纹不变；GM2 2026-12-02）：`guji step`／`guji pipeline` 没给 `--pages` 时照旧只跑 dev_set，但开跑前在 stderr 提示「只跑 dev_set N 页（全册 M 页）；整册加 --pages all」；`--force` 帮助写明只管已选的页。起因：MJ 脉经第 2 册 `step char_decide --force` 不带 --pages 只重跑了 4 页。
- PATCH（纯评测，不碰 Step，指纹不变；CV0 2026-12-02）：可信门加第 5 条——`metrics.fallback_cells` > 0（本步没出产物、读了快照旧产物顶替）判 failed。补上 #2526 只标 fallback 不拦的口子。
- PATCH（纯评测，不碰 Step，指纹不变；CV4 2026-12-02，CV0 定）：decide-bench 缺件拒跑、全页失败判失败、收尾缺页记 missing。`decide_bench/env_check.py`：run.py／dyn.py 起跑查 torch／joblib／CNN 权重／全字表向量索引，缺了退出码 2（`--allow-missing-deps`／`GUJI_ALLOW_MISSING_DEPS=1` 放行）；exp 跑完逐变体查，某步全页失败或 char_decide 缺／空整个变体判失败；score／gate_bench 在 char_decide 目录在而页空时报错，只有变体里根本没有这一步才读 seed_admit 并标 fallback（metrics.fallback_cells）；decide-gate 缺页的金标格记 missing 进缺样本率（新增 Guard missing_rate≤1%），decide-groups 缺格记 missing。decide／decide-gate／decide-groups 的 score_rev 各 +1（5／6／5），**不可与旧值直比**。起因：脉经缺 torch 重放 3c 全失败、下游没写，score 退读快照旧 seed_admit，human_leak 1474/1520。

## [0.10.24] - 2026-12-02

> 发版说明（CV0）：PATCH。带 #2522（CV4）。**指纹不变**，升钉不判过期。
> - `crop_cell_by_key` 自己注册 cells：独立脚本里直接调用不用先 import `open_guji_cv.steps`（v0.10.23 里会报错）。各线改用 crop_cell 请直接升 0.10.24。
> - 底库仍 b37。

## [0.10.23] - 2026-12-02

> 发版说明（CV0）：PATCH。带 #2514 #2517 #2519。**指纹不变**（与 v0.10.22 比 0 步变），升钉不判过期，不改任何产物。
> - #2514（CV4）按格号取格图统一入口 `crop_cell`＋取图口径文档；#2519 补殿本 01/02/03/05 实测（quad 全是右上原点，取图一律 x→W−1−x）。各线取图脚本请改用 `crop_cell`。
> - #2517（CV3）lib_selfcheck 标简体独有字，建议字不再默认给简体（离线）。
> - 底库仍 b37。

## [0.10.22] - 2026-12-02

> 发版说明（CV0）：PATCH。带 #2515（CV4）。**指纹不变**（与 v0.10.21 比 0 步变），升钉不判过期。
> - 页表 rev 闸认兼容 rev：册 yaml 可选 `source_rev_compat`（列表）＋ `source_rev_compat_exclude_pages`（排除页），缺省不变。殿本 01、04、13、14、18 五册由 ZM 写 compat，**与改钉 ≥0.10.22 同一次推库**（旧版 cv 不认）。配 manager ≥v0.7.85（#1630 迁移侧；#1636 已登 _FALLBACK）。
> - 底库仍 b37。

- 事件读口页表 rev 闸认兼容 rev（CV0 12-02 定，殿本重新收单前置）：册 yaml 可选 `source_rev_compat`（殿本写 `[3, 4]`），`RevGate.admits` 采信锚里 rev ∈ `{source_rev} ∪ source_rev_compat`，锚里没有 rev 的照旧不采信；没有该字段行为不变。另可写 `source_rev_compat_exclude_pages`（页号或「起-止」，殿本 01 册 87–129 页错位旧人裁用；写坏了兼容整份不开）。新接口 `core.event_files.book_source_rev_compat`／`book_source_rev_compat_exclude_pages`（均登进 manager_api）、`RevGate.sig`；`EventLog._gate_cached` 按 (rev, compat) 判是否重判。`feedback.events` 在 decide_gate 的 `code_deps` 里，已按 code_equiv 登记（无 compat 时逐字节同），指纹不变。PATCH。

## [0.10.21] - 2026-12-02

> 发版说明（CV0）：PATCH。带 #2509 #2510 #2511。**指纹不变**（与 v0.10.20 比 0 步变），升钉不判过期。
> - #2509（CV2）column_band 清界行丢笔护栏 `stroke_guard_rows`／narrow／first_valley，缺省关；殿本书层开 `{stroke_guard: 0.35, stroke_guard_rows: 0.5}`（ZM 写，须与改钉 ≥0.10.21 同次推库，旧版 cv 不认）。殿本 85 册关时逐字节同，A/B 变坏 0。
> - #2511（CV4）seed_admit `group_flow_pair_same_skip`：「不能已已」叠字不翻成干支，缺省关；全唐文可在书层开（QTW 定，同样须与改钉同次推库）。
> - #2510 manager_api 登记 `ai_may_override_human`（manager v0.7.83 撤排除用）。
> - 底库仍 b37。

- PATCH（不进步骤指纹；GM2）：`manager_api` 登记 `ai_may_override_human`（manager `feedback/consumers.py` 撤排除用，manager #1613／#1617）。

## [0.10.20] - 2026-12-02

> 发版说明（CV0）：PATCH。带 #2494 #2502 #2478 #2504 #2505 #2506。
> - **指纹变更：column_geometry 起过期**（column_geometry、row_segment、column_gate 及下游；#2494 cut_blob_settle 高字小截归回，五书冻结页 A/B cut-2d 逐位相同；#2502 删死开关 grid_end_fit）。**decide_gate 起过期**（#2478 史記改记 AI 迁移第一步）。**判过期不等于要重跑：出过 v0.1 的册只标过期、不重跑。**
> - #2505／#2506 seed_admit 书级词条字表 `ref_error_table`（缺省空）＋子开关 `ref_error_table_autofix`（缺省关，关时表内错字只送审）。空表逐字节不变（GM2 全唐文 009 四步 180 页核过）；写本真书端到端待 CV3 出候选后补。
> - #2504 lib_selfcheck 跳过已裁 ok／near_form 的刻例（离线，不进指纹）。
> - 不带 #2489（等用户定）。底库仍 b37。

- **`ref_error_table` 加子开关 `ref_error_table_autofix`**（PATCH，缺省关、关时不进参数 dump；CV4，CV0 12-02 定，接 #2505）：缺省表内错字一律只送审（doubt `ref_error_table`），**不自动改字**；书层显式开 `ref_error_table_autofix` 后，库首位已是表里真字的格才改放真字（`evidence.ref_error_table.via=lib`）。库 same 认错字本身的格两种都不动。#2505 里「库首位是真字就改放」的行为现在要开这个子开关才有。指纹：seed_admit_lanes／seed_admit_params 代码哈希变（登 code_equiv，缺省与关表时逐字节不变）；开表的册本来就从 char_decide 起过期，子开关不另过期。
- **seed_admit 加书级参数 `ref_error_table`（词条级字表）**（PATCH，缺省空＝不生效、空时不进参数 dump；CV4，全唐文 矒→髠）：整理本系统性错字按字登记 `{错字: 真字}`，**只拦表里的字**。条件：本格已放行、非人裁，放行字是表里的错字，且这字来自整理本（现役／坐标对位的整理本字就是它）。处理：库首位已是表里真字 → 改放真字（`evidence.ref_error_table.via=lib`，保持放行）；库 same 且首位就是错字本身 → 图证认它，不动；其余退回待审（doubt `ref_error_table`、`evidence.ref_error_table.via=none`，记 `demoted_from`）。后处理最后一遍，在人裁绑丢闸之前；L2＝3a／3b 不动，char_decide 起过期，只含开表的册（缺省空表的册指纹不变，已登 code_equiv 三条，待 GM2 核 0 步变）。第一条 `矒→髠`（髠 U+9AE0，不是整理本原有的 髡 U+9AE1）。目的：替代精度仅约 12% 的 witness3 放行护栏（#2503，不缺省开）。待补：CV3 按「册、整理本字、真字、格号例」补候选。
- PATCH（12-02，GM2，用户 11:21Z 点卡定）：`events.LEVEL_BATCH_OVERRIDES` 加 `SJ-cmp-1201-`、`SJ-歸一-1127`、`SJ-tail-1201-` 改判 ai，与 manager、中心库同表。指纹变更：decide_gate 起过期（code_deps 含 feedback.events）。

- PATCH：删死开关 `row_segment.grid_end_fit` 及 `fit_grid_end`（无书在用；关时逐字节不变，已登 code_equiv）。

## [0.10.19] - 2026-12-02

> 发版说明（CV0）：PATCH，赶修史記两格。带 #2497（CV4）、#2498／#2499（只改文档）。
> - **指纹变更：char_decide 起过期**（char_decide、cell_state、group_decision、decide_gate）。产物只在 human_by_u 开着、且无字人裁（figure／not_a_char）格号变了的格上变；史記 22:83:7:9a（u17072）、38:51:3:21a（u11161）两页重算核对。出过 v0.1 的册不重跑。
> - 更正 v0.10.18：要关通用相似度模型的书（殿本），`sim_model: false` 须与改钉 ≥0.10.18 同一次推库写，旧版 cv 不认 false。
> - 底库仍 b37。

- PATCH（**修 bug、进指纹**：`seed_admit`（char_decide）与 `feedback.lookup` 改，char_decide 起 cell_state、group_decision、decide_gate 过期；产物只在 human_by_u 开、无字人裁格号变了的格上变；CV4 12-02，史記 22:83:7:9a、38:51:3:21a）：**无字人裁（`v=figure`／`not_a_char`）也按 u 绑**。此前 `human_chars` 处理 figure 只按 `target.key` 弹旧字，不走绑定：用户点「认不出」的 figure 只带 u，格号一变就挂不上，更早的 SJ-wiki-1130 字照旧绑丢、格挂 `human_unbound`（pending ref_lacuna）。现与 skip 同口径（`events.is_user_ruling`）：按 u 找现格，之前的钉（人裁或 AI 钉）作废、之后的 AI 钉压不过；同格更早的绑丢人裁不再记丢；新出参 `human_chars(nochar=…)`。`seed_admit` 对格号变了的无字人裁格按人判图形／非字出（`doubts=["excluded"]`、`evidence.excluded="human:figure|not_a_char"`、`evidence.human_nochar`），与排除名单命中时一致；原编号即现格号的照旧由排除名单处理，结果不变。

## [0.10.18] - 2026-12-02

> 发版说明（CV0）：PATCH。带 #2482 #2487 #2491 #2492 #2493。
> - **指纹变更：glyph_match 起过期**（glyph_match、char_decide、cell_state、group_decision 四步指纹变；#2492 改了 glyph_match 代码，所有书都从 3a 起判过期，出过 v0.1 的册不重跑）。
> - **#2492 识字通用相似度模型缺省开**（glyph_sim_base_v1＋fuse mean）：没写 `sim_model` 的书（北行、幼學）改走通用模型，**执行机要装 torch**（服务器跑这些书先确认）。关法写 `params: {glyph_match: {sim_model: false}}`，写 null 关不掉。**更正（12-02 10:46Z）**：殿本书层的 false 已撤回——0.10.17 及更早的 cv 不认 `sim_model: false`（只收 dict／str，报 ValidationError），书层要**和改钉 ≥0.10.18 同一次推库**一起写，不能先写。殿本改钉时不写就会对殿本生效新缺省。北行 1 册 54 页 same 5373→6177，另有 645 格 same→unsure 进待审（不改字），待审量会增加。
> - **#2493 铁证护栏 iron_cp_tie 缺省开**：同码位组平局不放行、落审（史記 03:177:5:4b 隠／𨼆）。只收紧。
> - #2482 seed_admit 书级参数 ref_simplified_lib（缺省关，MJ 书层开）。
> - #2491 decide-bench 异体改严格码位，score_rev decide 4／groups 4／gate 5，各书 decide 基线由 GM2 重标；#2487 decide 三项护栏对脉经缺省取 decide-bench/maijing。只动 eval。
> - 不带：#2489（is_user_ruling，等用户定）、#2494（cut_blob_settle，待 A/B）。底库仍是 b37，不用改钉。

- PATCH（**改放行、进代码指纹**：`seed_admit`（char_decide）代码改，char_decide 及下游判过期；CV4，史記 03:177:5:4b 隠／𨼆 被 iron 放成 𨼆）：铁证放行新增护栏 `iron_cp_tie`（缺省开，写 `false` 关；缺省值不进参数指纹）——铁证首选与次优异字同在一个码位组（`CODEPOINT_GROUPS`，同刻形两码位，如 隱隠𨼆）、cov 差 < 0.01、册 `codepoints` 又没把两字归一，就不放行、落审（doubt `iron_cp_tie`，`evidence.iron_cp_tie`）。只收紧，不改已放行字。回归例 03:177:5:4b。
- PATCH（改缺省，CV0／Sheldon 11-30「开关改缺省照常发 PATCH」；CV3）：`glyph_match.sim_model` 缺省开通用底座 `{path: models/glyph_sim_base_v1/model.pt, fuse: mean}`。**关＝`sim_model: false`**（配置层写 `null` 是去掉这一层、落回缺省，关不掉；直接建参数对象 `False`／`None`／`{}` 都是关）。关着的参数指纹与改缺省前逐位相同（算指纹时 `sim_model`／`sim_model_sha` 去键，普通 dump 保留显式关，`type(p)(**p.model_dump())` 不落回缺省；`tests/test_glyph_match_sim_default_1202.py`）。影响：没写 `sim_model` 的书 3a 起判过期并改走通用模型——现役只有殿本（书层须写 `sim_model: false`，ZM 改）、北行、幼學；史記／全唐文／脉经／朱楓林集写了书级模型，不受影响，出过 v0.1 的册不重跑。bench（read-3a-advset 等）没写 `sim_model` 的书按 Step 缺省取模型。A/B（`read-3a-vol`）：殿本 02 前 90 页 same 5500→8707、首位对参校 96.53→97.49%、新增约 6 格真错；北行 1（54 页）same 5373→6177（丢 645、增 1449，同格改字 0）、抽 48 格新增 same 47 对（1 格 王→主 存疑）、67 个参校格 A／B 一致。ai-team `domain/CV/CV3/识字开关重测-2026-11-30/`。
- 评测（PATCH，只改 eval，不碰 Step、不进指纹、不登 code_equiv）：decide-bench 异体判定改严格码位——`decide`／`decide-gate`／`decide-groups` 的「放成异体」只认生产异体图（`variants.are_variants`），不再并入 `config/hanzi/core/edges.tsv` 的宽松异体（含 charcomp:rt 展示用异体、zi:link 等；脉经 21 格里 胃/胄、太/大、榖/穀×2 是这类）。这类格记「放错字」，计入 `wrong_admit`，另报 `wrong_admit_loose_variant`（decide，是其中只靠 edges 的子集）。新模块 `eval/decide_bench/variant_judge.py`。`score_rev`：decide 3→4、decide-groups 3→4、decide-gate 4→5（各书 decide 基线由 GM2 在下一轮重标）。CV0 12-02 同意。

- **seed_admit 加书级参数 `ref_simplified_lib`**（PATCH，缺省关、不进参数 dump；CV3，脉经 2:9:1:5b 數被放成数）：开了之后 match_replace／match_ref_weak／match_margin 三通道，整理本字在 `config/dicts/simplified_refs.txt` 且库首位恰是其正字时取库字，证据记 `replaced_form`（src=simplified_refs）。**清单作用范围从 align_ref 扩到 seed_admit 三通道**（CV4 书面同意，前提：只在整理本字在清单、且库首位恰是其正字时取库字；不改底本识别、不进 3a）。指纹：seed_admit、seed_admit_params 代码哈希变，已登 code_equiv（缺省关按构造逐字节不变，待 GM2 核 0 步变）；缺省关的册不过期，MJ 在书层开后 char_decide 起过期（只该册）。
- 评测（PATCH，不碰 Step、不进指纹）：`decide`／`decide-gate`／`decide-groups` 对脉经（99k3i35yww）缺省取 dataset `decide-bench/maijing`（第 1 册 1,520 格，dataset #319），别的书照旧 small；`gate_bench` 改读 `char_decide`（exp 目录里的 `seed_admit/` 是冻结快照带进来的旧产物，之前 decide-gate 实际在测快照）并按备选列换格号（与 score 共用 `decide_bench/alt_remap.py`）。decide、decide-groups 的 score_rev 不变；decide-gate 因改读本次产物 score_rev 3→4（旧基线是快照的数，要重标）。

## [0.10.17] - 2026-12-02

> 发版说明（CV0）：**紧急补丁，修 v0.10.16 的 human_by_u 误绑；各书可恢复升钉（直接升 v0.10.17，跳过 v0.10.16）。**
> - **人裁按 u 绑格只认人裁**（#2483，CV4）：只有 actor=user 且 level 为 human 或缺失（且不在批次覆盖表）的裁定按 u 绑；actor=model、level=ai／machine、actor 缺失都不按 u 绑（照 human_by_u 关时的老路径按框／格号当钉）；`by=anon:…` 只认白名单 anon:sheldon、anon:SJ-3a-1130、anon:SJ-unrec-1130。同格最新一条人裁是 skip 时，旧钉（人裁或 AI 钉）作废、这格退回待审（doubt `human_skip`）。修脉经 2:26:12:18 AI「鼠」被当人裁放行。
> - 指纹变更：char_decide、cell_state、group_decision、decide_gate 起过期（所有书）。出过 v0.1 的册只标过期、不重跑；已升 v0.10.16 的册（脉经 2 等）升 v0.10.17 后从 char_decide 起局部重跑，重跑后再标 main。
> - 底库仍 b37（同 v0.10.16）；从 v0.10.15 及更早升上来的册要一起改钉 `--global-ver 37`。
> - **更正 v0.10.16 说明**：「#2475 脉经第 2 册约 6 格从 seed_admit 起重跑后改取库字形」不成立——v2 seed_admit 没调用 simplified_refs 清单，#2475 实际没生效；修复由 CV3 另出（书级参数、缺省关），随后续版本发。
> - 纯重构／测试：#2484（core 按步登记过期检查 stale_hooks，钉子判据搬到 steps/row_segment_pins，去掉 engine 向上 import；fp 0 步变；钉子回调要在导入 open_guji_cv.steps 后才登记）、#2485（修 v0.10.15/16 遗留的 cv 测试红：human_chars 桩、cut_gate SPLIT_PARTIAL_OK、重生 corpus-registry）。切 rc 前 cv 全套 5833 过 0 败。
> - 发版规矩更新（#2486）：不限发版频率；PATCH 不跑护栏整轮；改开关缺省值的 PR 必须带两种版式各一册的端到端用例；人裁口径如上。

- PATCH（**修 bug、进指纹**：`seed_admit`（char_decide）代码改，所有书 char_decide 及下游（cell_state、group_decision、decide_gate 等）判过期；CV0 12-02 定口径，CV4）：`human_by_u`／`human_u_prefer`（v0.10.16 起缺省开）按 u 绑格**只认人裁**，并让同格更晚的「人跳过」盖过旧条。脉经 2:26:12:18：MJ-ai-1201-look 一条只带 u、actor=model、level=ai 的「鼠」被 u 绑上、走 human 通道放行；用户 12-02 00:11Z 更晚的 skip（actor=user、level=human）在 `human_chars` 里被当「没字」忽略。①人裁＝`feedback.events.is_user_ruling`：actor=user 且 level 为 human 或缺失（不在批次覆盖表）；actor=model 不论 level 一律不算（史記 SJ-歸一-1127 2,131 条误写 level=human）；level=ai／machine 不算；actor 缺失不算；by=anon:… 不算，白名单 `events.U_BIND_ANON_ALLOW` 只收 `anon:SJ-3a-1130`、`anon:SJ-unrec-1130`（Sheldon 12-02 确认是本人票）；SJ-cmp-1201、SJ-wiki-1130（GM2 核实为 SJ 自判）、SJ-ref2/ref2b-1130、SJ-tail-1201、SJ-lac/pua-1129、殿本 by=anon:sheldon 仍不认，要加由 CV0 定。另修 `tests/test_ink_marks_straddle.py` 的 human_chars 桩（加 `**_kw`，v0.10.16 起 seed_admit 传 by_u）；actor 缺失／认不出的（unknown）生产不认，评测口径 #2461 照旧当人判跳过。非人裁事件照 human_by_u 关时的老路径（框／补锚／格号），也不再挂 `rebound_u_mismatch`。②`human_by_u` 开时，同格（绑后现格）最新一条人裁是 `skip` → 之前的钉（人裁或 AI 钉）作废、字形库旧字也让位，该格机器放行的退回待审（新 doubt `human_skip`，evidence 记被盖掉的字），之后人再裁照常采信、之后的 AI 钉压不过。同格多条人裁照旧按时间取最新。③`human_by_u` 写 false 的册：绑定与取字逐字节同旧（skip 规则不生效）。评测口径（#2461 `vis_ruling_skip_human`：level 缺失／unknown 当人判跳过）不变。中心库 12-02 实查带 u 的非人裁钉（v0.10.16 会被 u 绑上的）：殿本 615（zm-ai-confirm-20261201 556、ZM-cmpqc 43 等）、史記 5,481、全唐文 553、脉经 8、朱楓林集 117；殿本 210 格 A/B 绑回的全是 actor=user 人裁，补丁后照样绑回。新增 `tests/test_u_bind_user_ruling.py`（含 2:26:12:18 回归）。

## [0.10.16] - 2026-12-02

> 发版说明（CV0）：
> - **配新底库 b37**：本版改了 `config/variants/variants.json`、`local_edges.json`（#2473 卜↔⺊），底库从 b36 升 b37。钉了 b36 的册在本版上起跑会被硬校验拒跑，升钉时一并 `guji corpus pin --vol <册> --global-ver 37`。
> - **改缺省、进指纹**：`seed_admit.human_by_u`、`human_u_prefer` 缺省 false→true（#2476）。书层／册层没写这两键的册 char_decide、cell_state、group_decision 起过期；写了 false 的指纹不变；殿本书层已写 true，不受影响。史記、全唐文要不要写 false 由书线定（CV4 在做 A/B）。
> - **异体边 卜↔⺊**（#2473）：所有开 `lib_gate` 的书从 align_ref 起过期、char_decide 随之过期；开 `glyph_match.open_set` 的册（全唐文 061 起等）glyph_match 也过期。过期面大，升钉前心里有数。
> - **simplified_refs 加 数 蛰 盖 禄**（#2475）：清单不进指纹、不自动过期；同版本重跑前后产物会不同。脉经第 2 册约 6 格要从 seed_admit 起手动局部重跑；史記、全唐文抽查册无受影响格。
> - **备选表随列图增高平移**（#2474，row_segment 已登 code_equiv）：只影响重生成或补过锚点的脉经备选表，alt_cuts_fingerprint 变，对应册从 row_segment 起过期；其他书没有 alt_cuts。
> - **钉子判过期补全**（#2477、#2479，fp 0 步变）：本页有钉子而产物没用上、钉子格号／框与产物不符、钉子已撤而产物仍带旗，这三种都判该页过期（status 与 run 的跳过判断一致）。之前「加钉子的页一律带 --force 重跑」的临时提醒作废：加、改、撤钉子都会自动判过期。钉子页按页重跑，出过 v0.1 的册也允许，算局部重跑、不算破例（CV0 定）。汉书 01 p88、p89 升钉后会判过期（真改动），照常局部重跑。有钉子的册 status 每页多读两个文件，大册略慢。
> - **脉经（给 MJ，一次重跑完）**：升钉 v0.10.16＋改钉底库 b37 后，第 2 册重生成过备选表的页从 row_segment 起过期（#2474）；#2475 那约 6 格从 seed_admit 起；6 格单格 AI 裁定从 char_decide 起——按最早的起点一次局部重跑即可。
> - 出过 v0.1 的册一律只标过期、不重跑（钉子页按页重跑除外，见上）。
> - 指纹变更：char_decide、cell_state、group_decision 起过期（#2476 缺省改开）；align_ref／char_decide／glyph_match 随 variant_graph_fingerprint 过期（#2473，按书开关）。

- PATCH（**改缺省、进指纹**：`seed_admit` 的 `human_by_u`、`human_u_prefer` 缺省 false→true；CV0 12-02 定，CV4）：人裁绑定认字格永久编号 u，且 u 优先（有框也按 u 绑，框只作旁证，u 与框不一致记 `warn=rebound_u_mismatch`）。依据（ai-team `domain/CV/A24/ab-human-u-1201/`）：殿本 210 格人裁因「图指纹对不上→status=review」被丢；开后 203 格绑回原格、3 格 rebound 到新格号、4 格仍丢（u 账缺册，非本改动），看图抽查 79 格绑错 0、现状丢错 79/79。**指纹**：没写这两项的册 `seed_admit` params_hash 变（dump 里多 `human_by_u: true`、`human_u_prefer: true`）→ `seed_admit` 及下游（`char_decide`／`cell_state`／`group_decision`／`decide_gate` 等读它产物的步）起判过期；书层显式写 `true` 的册指纹与改前相同；书层写 `false` 的册（算指纹时按旧口径去键）指纹与改前**逐位相同**、行为不变。出过 v0.1 的册只标过期、不重跑。史記、全唐文要不要在书层写 `false` 保旧，由各书线定（两书绑定报告 12-01：史記 140 格、全唐文 13 格同类丢人裁，A/B 后补）。身份账没有该 u 的人裁照旧按框绑；没有 `feedback/uid/<册>.jsonl` 的册行为不变。**不影响**评测口径：#2461 `vis_ruling_skip_human` 等 skip_human 口径不读这两项。新增测试 `tests/test_seed_admit_human_by_u_default.py`（缺省开时生效、书层显式 false 时关、指纹口径）。
- PATCH（只改数据清单，不改代码；输出可能变，不让产物过期；CV3 12-01，MJ 定、CV4 同意）：`config/dicts/simplified_refs.txt` 加 数、蛰、盖、禄。脉经 2:9:1:5b 底本是「數」，重切后库匹配分 0.9526→0.9465，从 `match_replace`（`replace_form: lib` 取库形）掉到 `match_margin`，这条通道进库字取整理本字，把整理本混入的简体「数」放成了码位。`ref_admit_char` 只在整理本参校字落在清单里、且 3a 库首位恰是它的语义正字时取库字（数→數、蛰→蟄、禄→祿、盖→葢，按 `variants` 映射表）。**指纹：无变化**（清单文件不进任何步的指纹，#486 起如此），各书产物不会因此判过期；只有之后重落 `seed_admit` 的册、且有整理本简体字走 `match_replace`／`match_ref_weak`／`match_margin` 三通道放行的格才会变，史記 20／30／42、全唐文 014／020／053 的包里没有这样的格，脉经第 2 册约 6 格。蛇不进清单（蛇是正字，虵才是异体）；遠逺、涉渉、昂昻、陷䧟 等整理本异体写法不动，等 MJ 看图。发版说明：脉经重落 seed_admit 后这 6 格码位改为库形。
- PATCH（**改 `config/variants/variants.json`：所有开 `lib_gate` 的书从 align_ref 起判过期，`char_decide` 随 `variant_graph_fingerprint` 过期；开着 `glyph_match.open_set` 的册 glyph_match 也随 `variant_graph_fingerprint` 过期**；已出 v0.1 的册只标过期、不重跑；Sheldon 12-01 22:39Z 同意，CV0 转，CV3 Q2）：异体表补一条手工边 卜↔⺊（`local:keben`，`local_edges.json` 同步）——⺊ 是 卜 的部首形，3a 库外反证把它当库外首位（全唐文 061:136:3:14、004 两格 卜，lead 0.020–0.022）。`VARIANT_GRAPH_BASELINE` 不改，`tests/test_align_ref_variant_graph_fp.py` 现值改 36b39c77552e4a93。

## [0.10.15] - 2026-12-01

> 发版说明（CV0）：
> - **缺省改变、进指纹**：`cut_gate.foreign_hold_nb` 缺省 0.3→0（#2391，字框外来墨只记旗、不拦格）。cut_gate 及下游从 cut_gate 起过期；出过 v0.1 的册只标过期、不重跑。要保持旧行为的书在书层写 `cut_gate.foreign_hold_nb: 0.3`：**史記、全唐文须写 0.3**（照旧拦）；殿本、汉书、朱楓林集、脉经按查准不过，新缺省 0 即可，不写旧值。
> - **decide_gate 指纹变**（#2470，ZM-cmpqc- 批 88 条改判 ai）：各书 decide_gate 标过期，它没有下游；实际行为只影响殿本 01、02 册那 45 格的人裁通道（human_chars 不再当人裁）。出过 v0.1 的册只标过期、不重跑。
> - **新开关（缺省关，关时逐字节不变）**：`row_segment.jiazhu_net`（#2308，写 `jiazhu_net_v3` 开）；`row_segment.grid_end_regrow`＋`cut_gate.end_ink_rows`（#2456，全唐文 031 起新册建议写 60）。全唐文 061–248 钉本版后在册层／书层显式打开二者，从 row_segment 起局部补跑。
> - **评测口径变化**：decide／decide-gate／decide-groups 的 `score_rev`=3（#2449 主分只算未覆盖格、#2459、#2461 跳过来源不明老裁定），基线按新口径重标一次，不能与旧数直比。lib_selfcheck 新增真库自检命令与已裁集（#2370 #2463 #2465 #2468 #2469），缺权重／模板／库空时报错不出清单。
> - 纯重构，产物逐字节不变：#2464（row_segment／cell_shrink 序列化表驱动）、#2393（seed_admit 简繁片摘要，开关关时不进指纹）。
> - 指纹变更：cut_gate 起过期（#2391 foreign_hold_nb 缺省改 0）；decide_gate 起过期（#2470 events.LEVEL_BATCH_OVERRIDES 加 ZM-cmpqc-）。
> - 底库：引擎仓底库文件与 b36 一致，不用出新底库。

- PATCH（缺省关，关时产物逐字节不变，code_equiv 已登；CV2 Q3，#2308）：新书级开关 `row_segment.jiazhu_net`（缺省空＝关；写 `jiazhu_net_v3` 开）：小 CNN 格类型分类器（`impl/keben/jiazhu_net`，权重 `models/jiazhu_net_v3`，已入 R2／模型登记）给雙行小注段判据当第二意见（补漏判 PAIR、否决误判、孤格半格要有最少墨）。cut-2d 开关前后对比：脉经 1+2 册好转 13、变坏 0（22:2 为已修金标）；全唐文 12 册 好转 11、变坏 0；汉书 2 册 0/0；史記 42 册 0/0。
- PATCH（12-01，GM2，用户 12-01 定「降为 AI（按 T1 做法）」）：`events.LEVEL_BATCH_OVERRIDES` 加 `ZM-cmpqc-`（殿本 01／02 册 ZM 会话对校质检写的 88 条，actor=user 没写 level 被推成 human，5 格盖掉了用户更早人裁）改判 ai；与 manager `feedback/levels.py`、中心库 `events.level`（guji-workspace-data `d1/migrations/2026-12-01-events-level-zm-cmpqc.sql`）同表。影响范围：殿本 01、02 册这 45 格的人裁通道（human_chars 不再当人裁）。
- PATCH（只动评测框架，产物与指纹不变；GM2，CV0 12-01 同意）：`BenchSpec.score_rev`（计分口径版本，缺省 1）写进 bench 结果 `env.score_rev`；改计分口径的 PR 要把它 +1，manager 自动升基线见与基线不同就发卡给用户、不自动升。decide／decide-gate／decide-groups 写 3（#2449 主分口径、#2461 skip_human 判据，CV0 定 v0.10.15 这三条按新口径重新 promote）。
- PATCH（产物逐字节不变，code_equiv 登记；CV2 切字开关整理第 3 步）：`RowSegmentParams`／`CellShrinkParams` 的序列化去键（`_drop_off_switches`）改成表驱动，参数 dump 与 `params_hash` 逐字节不变（8000 组随机参数对拍），脉经第 2 册 12 页 cell_shrink、row_segment 产物逐字节相同。
- PATCH（改缺省，缺省输出变；CV0 12-01）：`cut_gate.foreign_hold_nb` 缺省 0.3→0（字框外来墨只记旗、不拦格）。按「只算大错」重算拦截档查准（cut-foreign 0.3.0）：史記 6/7、全唐文 3/3 过 0.5；脉经 2/7、朱楓林集 0/4、殿本 1/36 不过。史記、全唐文书层写 `foreign_hold_nb: 0.3` 照旧拦。cut_gate 及下游指纹变（出过 v0.1 的册只标过期不重跑）；书层原写 0 的（脉经）参数 dump 不再带这键。
- PATCH（缺省关的 `follow_ref_skip_simplified` 才用到；库仍是接入版时 SeedAdmitParams 的 dump／指纹逐位不变，`seed_admit_params` 已登 code_equiv（按构造，diff 只有参数类；GM2 在执行机核过：全唐文 020 的 16 页、殿本 28 的 13 页 char_decide 逐字节相同，开着开关时新旧代码的参数指纹也一位没变），各步指纹 0 变；hanzi 拆仓线 V1b，接 V1a）：`seed_admit.simp_hanzi`——`follow_ref_skip_simplified` 开着时，把简繁对那片库内容（`simp_pairs()` 读的：至少两个简繁来源都给了的 (繁,简) 集合）的摘要放进参数指纹；与接入版基线相同不进指纹，库这一片变了才进、开着这个开关的册才过期。`hanzi.slices.simp_digest`，测试核对口径与 `simp_pairs()` 一致。`decide_gate` 的 variant 对另待 CV0 确认。
- PATCH（缺省关，产物逐字节不变；CV2 Q9，QTW 来信）：`row_segment.grid_end_regrow`（等距格网列端漏字补一格）与 `cut_gate.end_ink_rows`（旗 `cell_end_missing`）。全唐文 031–060 共 29 列版框高 21.0~21.45 格距被判少一格、22 字的列只出 21 格，末（首）字整字没切也不报待审；64 页 bench 开／关只动两列（050:93:2、3，真漏字）。全唐文 031 起新册建议两开关写 60。

## [0.10.14] - 2026-12-01

> 发版说明（CV0）：
> - **缺省开且进指纹**：`border_detect.head_raise_pretrack`（#2408，CV1）缺省 true，缺省进参数 dump——没写键的书 border_detect 起过期；旧值写 `false`（写 false 与没写键的指纹不同）。开着 vline_track 的册抬头页可能多判出抬头；出过 v0.1 的册只标过期、不重跑。殿本换钉时 03:98 已下人裁，其余书按各自 A/B 结论定。
> - **脉经册 2 的新开关（缺省关）**：`border_detect.top_snap_bar`（#2454；册声明 `frame_layers.top: 1` 时上框线落字顶改用上方厚框条，册 2 有 16 页）、`border_detect.vline_override_robust_slope`（全唐文 043:47）、`cut_gate.seam_mask`（#2450，CV2）；打开前 frame_layers.top=1 的书先做 layout＋切字 bench，一致变好才开。
> - **评测口径变化**：decide-bench 主分只算没被裁定覆盖的金标格（#2449），覆盖档 `metrics.by_covered` 单报；`vis_ruling_skip_human`（#2436，缺省关）可让评测不读人判裁定；`frozen_config_drift` 收窄成只比书层显式写的参数（#2446）。基线下一轮按新口径重标，不能与旧数直比。
> - **订正 v0.10.13 的说明**：「脉经册 2 现行包疑似 1 格」已过时——MJ 看图确认那格（2:32:1:18b）无误，现行包确定套错 0；关人裁重跑时确定套错 1 格（35:5:9）。
> - 沿用 v0.10.12／v0.10.13 的缺省开项与旧值总表；`vis_ruling_stable_ctx` 仍暂不准按书开。

- PATCH（新开关，缺省关、关时不进参数 dump，产物逐字节不变，border_detect 登记 code_equiv；CV1 12-01，脈經册 2）：`border_detect.top_snap_bar`——册声明 `frame_layers.top: 1`（单线版式）时，上框线若落在字顶、上方有厚框条（半高宽 ≥10、横墨峰 ≥1000），改用上方的条；修脈經册 2 十六页被判 double、列窗上沿偏低 50–80px 截首笔（51:4、51:7 等）。书层需同时写 `frame_layers.top: 1` 与 `top_snap_bar: true`。
- PATCH（登记补漏，无行为改动；CV1 12-01）：#2454 漏登 `impl.keben.border` 的 code_equiv，补登；border_detect／border_detect_gate／column_end／column_warp 指纹与 #2454 前相同，各书不过期。
- PATCH（新开关，缺省关、关时不进参数 dump，产物逐字节不变，border_detect 登记 code_equiv；CV1 12-01，全唐文 043:47）：`border_detect.vline_override_robust_slope`——`vline_overrides` 人核界行借斜率时，只在斜率不离群（离中位 ≤0.005）的探测线里挑最近的；版心侧误探线斜率 0.0157（邻线 0.0014）时，人核线不再被带歪几十 px。书层写 true 才生效。
- PATCH（缺省关，关着产物逐字节不变、已登记 code_equiv；CV2 12-01）：`cut_gate.seam_mask`——出口闸按实际字块量。带折线的格，`cell_shrink` 交给识字的字块已按缝把另一侧的墨抹白，`bbox_page` 只是抹完后的外接矩形；外来墨自检与字框质量模型照矩形在原图上量，会把折线已经抠掉的邻字再算成带入（史記 42、脉经 1 现行切法约四成的格带折线）。开了以后两处都先按同一条缝把框里另一侧的像素划出去（`cell_foreign.seam_erase`；`foreign_ink` 加 `erase`、`cell_quality.page_inputs` 的列加 `masks`），连通块仍照原图连，所以没抠干净的残笔照样算邻字墨。`cells_foreign` 多一个可选键 `nb_rect`（照矩形量的旧值，只在开关开且该格带折线时落盘）；拦截档改成「照矩形量 ≥ `foreign_hold_nb` 且抹墨后仍 ≥ `foreign_nb_min`」。四本测试册无人钉切法上 `cell_foreign_ink` 旗 史記 158→62、脉经 43→23、朱 13→7、全唐文 11→10，不再报的 126 格里按字块归属量的残笔 ≥0.1 只 3 格；拦截档 史記 6→6、全唐文 3→3、脉经 5→4。缺省开等第四轮人标（按实际字块判）收回后另提。
- PATCH（只改评测，不动 Step；CV4 12-01，CV0 定）：decide-bench 主分只算没被裁定覆盖的金标格——起跑前拍裁定快照（`decide_bench/ruling_cover.py`），每格判 `covered`（人判／model／unknown），`decide`／`decide-gate`／`decide-groups` 的 metrics 加 `by_covered` 覆盖档（不计主分、不进翻转护栏），`human_leak` 仍按人判来源计；score.py 加 `--cover`。主分口径变，不可与旧数直比。

- 评测去人裁泄漏（CV4 12-01，CV0 定；PATCH，缺省关、产物逐字节不变，code_equiv 待 GM2 跑后登记）：①`seed_admit.vis_ruling_skip_human`（缺省关、不进参数 dump）：裁定库里人判裁定（actor=user／level=human）一律不读，窗口键、按 u、文意缓存读口都经 `RulingStore._load` 一并跳过；②`seed_admit.vis_ruling_mark_human`（审计口径，缺省关）：命中人判裁定时 `evidence.vis_ruling.level=human`；③`decide_bench/eval_block.py`：decide-bench 的 run／dyn 统一把评测口径盖成 `use_human_verdicts=false`＋`vis_ruling_skip_human=true`；④`decide`、`decide-gate`、`decide-groups` 的 metrics 加 `human_leak`（金标格上被评产物走人裁来源的格数，应 0，缺数据记 None）。12-01 之前人判的裁定记成 actor=model、无 level，认不出，等 GM2 回填 level。
- PATCH（新开关 `border_detect.head_raise_pretrack`，**缺省开**、缺省进参数 dump（CV0 12-01 口径）、没写键的书起判过期、写 false 的指纹与没写键的不同；指纹变更：border_detect 起过期，开着 vline_track 的册抬头页可能多判出抬头，未出 v0.1 的册重跑，已出 v0.1 的册只标过期不重跑；CV1 12-01）：vline_track 的追踪竖线在上框之上外推，把抬头窗口与「墙线」判据带歪，殿本 03:98 第 7 列抬头被判没（head_raise 1→0）。开着 vline_track 时抬头探测改用追踪前的竖线（`impl/keben/border.detect_borders(head_raise_pretrack=…)`）。书级写 false＝旧行为。新测 `test_head_raise_pretrack_default_on_keeps_fingerprint`。
- PATCH（只改评测框架与冻结包索引，不动 Step；CV0 12-01）：`env.frozen_config_drift` 收窄成只比**书层显式写的参数**——冻结包索引 `sources.<册>.param_parts` 新记打包时逐字段参数短哈希，bench 只对 `ctx.real_kv` 里的键逐字段比；cv 缺省变了不再算（v0.10.12 护栏首版比整份 params_hash，缺省进 dump 的改动让 76 张单全报）。没记 param_parts 的旧冻结包不报，重冻后生效。
- PATCH（只改脚本，不动 Step；CV3）：`scripts/build_pair_clf.py --borrow-config` 改为给来源书的数据目录根，逐册走管线同一份参数合成（`eval.book_cfg.step_kv`：组层／书层／册层）取 `glyph_match.sim_model`，不再自己读 yaml。原先只读 `book_defaults.yaml`，sim 模型写在组层的书（文渊阁本史記、汉书，wenyuange@7）会被判成没配、一律 `sim_mismatch`，借库档建不出来。各册模型不一致当对不上；钉了组而本机没有组配置副本报错；有书级代码的书另给 `--borrow-ws`。

## [0.10.13] - 2026-12-01

> 发版说明（CV0）：
> - **缺省开且进指纹**：`seed_admit.gd_alt_ids_guard`（#2442，CV4）缺省 true——备选列不读 4d 主切法入口归属，修脉经备选格网错位、组判断套到错格（絶/候放错）；`group_decision` 自带 `alt_columns` 时不拦。**从 char_decide 起过期，cell_state、group_decision 跟着变**；旧值写 `false` 退回旧行为。出过 v0.1 的册只标过期、不重跑。CV4 扫描：脉经册 2 现行包疑似 1 格，册 1、汉书 4 册、史記有 4d 产物的 3 册、全唐文 60 册为 0；殿本没扫，请 ZM 自己跑 `domain/CV/CV4/脉经絶放错-2026-12-01/scan_alt_group_flow.py`。
> - 其余为纯评测／文档：#2438（认 train_overlap）、#2433（可信门 human_leak）、#2441（cut-2d lost_cols）、#2443 等，各步指纹 0 变。
> - 沿用 v0.10.12 的缺省开项与旧值总表，仍然有效；`vis_ruling_stable_ctx` 仍暂不准按书开。

- PATCH（只改文档）：开关登记表 `glyph_match.open_set` 行加开启前提——先查库里有无避讳缺笔形（史記 20 整册影子 9 格误降的来由），史記不开，殿本、全唐文可开（CV0 12-01）。

- PATCH（只改评测与研究脚本，不动 Step；CV3，CV0 12-01「按册留出建刻例库」立项第一批）：`research/char_groups/near_knn_train.py train`、`book_knn_train.py` 加 `--testset <dataset>/splits/testset.yaml --book <书id>`（test 册、页的格不进库；book_knn 另加 `--exclude-human`），库文件写可选的 `source` 段（格 id、各册格数、扣了什么；`research/char_groups/lib_source.py`，现役读口不读）。`scripts/eval_near.py`：库带 `source` 时 `test_in_lib` 按 id 数（`test_in_lib_how: ids`，另报 `lib_cells_from_vol`），被评册不在库里且扣了人裁才取消 `guard_only`；不带的库照旧只当护栏。现役库文件没重建，指纹不变。
- PATCH（只加评测指标与护栏，不动任何 Step，各步指纹 0 变；CV2 12-01 Q9）`cut-2d` 加 `lost_cols`（整列跟丢列数：一列里劈字或错切格占一半以上，或劈字 ≥10）与 `lost_list`，护栏 max＝当前基线（缺省 0，全唐文 4），口径见 doc/bench登记表.md。
- PATCH（只改评测，不动 Step；CV3，CV0 12-01 定）：`read-3b-near` 的刻例库方法（`book_knn:*`、`near_knn:_guard`）只当护栏——库是本书已放行格建的、没扣 test 册、不记来源，判对率是结构性泄漏口径。`scripts/eval_near.py` 给这类方法报 `guard_only: true` 与 `test_in_lib`（字块图原样在库里的格数，下限）；`read-3b-near` 的 `准确率`／`判对`／`判出` 不再算它们，`组内误判` 照数，另报 `只当护栏的方法`。按册留出建库另立项。
- PATCH（只改评测框架，不动 Step；CV0 12-01）：可信门加第四条——bench 报 `metrics.human_leak`（被评产物走了人裁来源又在金标里的格数）> 0 判 failed，拿人裁评人裁精度虚高（CV4 定字评测核查：seed_admit vis_ruling 读人判裁定）。没报这个指标的 bench 不受影响。
- 不涉产物（只改评测计分；CV3 12-01，CV0 定）：评测认 dataset 的 `train_overlap` 打标——疑与模型训练例是同一个物理字的格不计分、剔掉数单报（`read-rare`／`rare_*` 的 metrics「剔训练重叠」，`read-3c-cands`、`read-final` 的非字格表「剔训练重叠」）。现在只有殿本甲层 57 格对 r5（004 分片 rare.jsonl 与 char-candidates 甲层，dataset 同日打标）；**殿本 `rare_siku_v2`／`read-rare`、殿本 `read-3c-cands` 甲层基线要按新金标重标**，史記、全唐文不变。

## [0.10.12] - 2026-12-01

> 发版说明（CV0）：
> - **指纹变更**：`border_detect.outer_scale`、`seal_detect.stain_fit` 缺省开，且缺省值进指纹（#2305、#2422）——没写键的书 border_detect／seal_detect 起判过期；出过 v0.1 的册只标过期、不重跑。各书升钉写旧值：殿本 `stain_fit: false`、脉经 `outer_scale: false`（其余按各书线 A/B 结论）。`border_detect.head_raise_pretrack`（#2408）**不在本版**，仍等六书 A/B；它上线时 border_detect 会再过期一次。
> 
> **缺省开项与旧值总表（各书升钉照抄；写 `false`／旧值，不要写 null＝删键）**
> 
> | 开关 | 起始版 | 旧缺省（书层要保旧行为就写这个） | 本版是否新增 | 备注 |
> |---|---|---|---|---|
> | `border_detect.outer_scale`（#2305/#2422） | 0.10.12 | `false` | **是** | 缺省值进指纹：没写键的书 border_detect 起过期；脉经需写 `false`（两张空白页多判双框） |
> | `seal_detect.stain_fit`（#2284/#2422） | 0.10.12 | `false` | **是**（进指纹口径） | 没写键的书 seal_detect 起过期；殿本约定版框正方形，须写 `false` |
> | `row_segment` 折线贴块 `cut_blob_settle`（0.35，并进 `cut_repair`） | 0.10.11 | `0`（或 `cut_repair: false`） | 否 | 从 row_segment 起过期 |
> | `cut_gate.cut_inward_gap_blob` | 0.10.11 | `false`＝#2328 旧判据 | 否 | 缺省 true 不进 dump；cut_gate 过期 |
> | `cut_gate.cut_inward_gap_exempt` | 0.10.10 | `false` | 否 | 空谷豁免，缺省 true 不进 dump |
> | `context_rank.ref_guard` | 0.10.10 | `false` | 否 | 已启用 context_rank 的册从 context_rank 起过期 |
> | `cell_shrink.ink_blob_empty`（#2287） | 0.10.10 | `false` | 否 | 夹注段尾丢字回归已在 0.10.11 修 |
> | `ink_trim`（#2287） | 0.10.10 | 全唐文写 `false` | 否 | 其余书按 A/B 无差 |
> | `end_dash_row`（#2287） | 0.10.10 | 朱楓林集写 `false` | 否 | |
> | `jiazhu_pair_check`（#2287） | 0.10.10 | 史記写 `false` | 否 | |
> | `glyph_match.near_shape`（#2285） | 0.10.9 | `false` | 否 | 殿本（除册 02）、史記、全唐文必写；kNN／共识六键旧值：`knn_k` 10、`knn_per_char` 0、`knn_per_char_top` 0、`consensus_cov` 0.99、`consensus_margin` 0.03、`consensus_min_confirmed` 3（脉经、朱楓林集、漢書、北行、幼學要保旧行为就写）；殿本六键已在 `book_defaults` |
> 
> 出过 v0.1 的册只标过期、不重跑。写旧值指纹不变（算指纹时去键）。
> - **open_set 按书开、缺省关**（#2409、#2415）：缺省不变、各书参数 dump 不变；全唐文新册、殿本要开 enforce 须先把书钉到本版。**按书开需两项一起写**：`glyph_match.open_set: {enforce: true, lead: 0.03}` ＋ `context_decide.open_set_ref: true`；开的册 glyph_match 起过期；史記不开。
> - **`seed_admit.stale_follow_rename`（#2403，缺省关）**：换名作废书级 opt-in；书层写开后从 seed_admit 起过期；殿本等 ZM 按用户批的 133 格核完再开，其余书不开。
> - **`seed_admit.vis_ruling_stable_ctx`（#2375，缺省关，随 0.10.11 已发）暂不准按书开**：回放清单未出（殿本 01、全唐文 004 回放还在跑），三本齐了才解禁。
> - 新开关均缺省关：`glyph_match.guard_pairs`（#2423，缺省空）、group_disc 借库档（#2427/#2428）、align_ref 变体图指纹 `variant_graph_fingerprint`（#2421，0 步过期）。文渊阁组 wenyuange v7 依赖 #2419、#2423，史記、汉书改指 v7 前先知会书主。
> - 人判裁定写成 level=human（#2412，manager 侧 ≥ v0.7.64 配套）；#2402 配 manager #1497。
> - **暂不准开**：`seed_admit.vis_ruling_stable_ctx`（回放清单未齐）；`row_segment.col_slots` 修正已随 v0.10.11 发出，开前先按脉经册 2 的 cut-bench 验证。

- 说明（只改文档；CV4 12-01，CV0 定）：`doc/参考/跨板块接口.md` 第二节记一条前置——第四步真换列（`seed_admit.alt_pick_swap`）的前提是 4c／4d 能按 `alt_id` 出备选；做完之前 `alt_pick_k`／`align_ref.alt_more` 各书不开，也不排 `alt_trigger=all` 加页的影子。
- 不涉产物（只改评测结果的 env，不动 Step、不改指标；CV3 12-01，CV0 派）：用字形库的读字 bench（`read-3a-e2e`、`read-3a-openset`、`read-3a-nearform`、`read-3a-sim`、`lib-selfcheck`）在结果 `env.glyph_lib` 记所用字形库 `{pin, sha, file, src[, by_vol]}`（库号 g<N>、库文件 sha256 前 16 位）；库号优先读 manager 在 `res["glyph_lib"]` 传的（manager #1514），没传退回按 `env.glyph_pin` 找。核基线注记用（史記基线曾错注成 g28）。

- PATCH（只改评测框架，不动 Step；CV0 12-01）：要书配置的 bench 从冻结包起跑时，框架比冻结包索引里上游各步的 `params_hash` 与这本书现行书层配置（`ctx.real_params`）算出的指纹，不符的册与步记进结果 `env.frozen_config_drift`（汉书书层关 `vline_track` 后 after-layout 冻结包仍是开着的版面，cut-2d 0.9478 不是现状）。只记不判 failed，护栏总表归「书层换钉·需重冻」。
- PATCH（align_ref 补关系层指纹；0 步过期；CV0 12-01，hanzi 分块设计 7.6／7.7）：`AlignRefParams.variant_graph_fingerprint` 自动填 `config/variants/variants.json` 的内容指纹（`lib_gate` 开着才填，`lib_gate` 用 `variants.are_variants` 判异体，此前指纹盯不到这份文件）；等于常量 `VARIANT_GRAPH_BASELINE`（补登当时的值）不进参数 dump，各书现在不过期；以后 variants.json 改了，开着 lib_gate 的书从 align_ref 起判过期。code_equiv 已登记。
- PATCH（新开关，缺省关；不写或写 false 时 3b 方法指纹、参数 dump、产物逐字节同前，`near_methods`／`near_methods.group_disc` 已登记 code_equiv（按构造），37 步 code_hash 与 dev 全同；CV3 12-01 Q4 P5，CV0、CV4 同日同意，约定登在 doc/参考/跨板块接口.md 第十二节）：`group_disc` 借库档——书配置方法写法加 `borrow: true`。本书某一形不到 4 例、组内这一对没有可用分类器时，用分类器文件 `borrowed` 段里整对借别的书刻例训的分类器另判一遍，结果只放 `evidence.borrowed`（`tier: "borrowed"`、`from{book, lib, sim_model, set_sha}`、`sims`、`top`、`margin`、`n_pairs`、`vs`）：不进本方法的 `sims`，收尾不出 p、不写 p_src，第四步不拿它放行。「一形 ≥4 例才判」不动，一对不混用两本书的刻例。来源库 sim 模型与本书不同就不借，记 `evidence.borrow_skip: "sim_mismatch"`，不报错；`borrowed` 段里 `tier` 不是 `borrowed` 的对不用。开了以后来源书、库版本、sim 模型、借来刻例集 sha 进 `glyph_near.methods_sha`。`scripts/build_pair_clf.py` 加 `--borrow-labels／--borrow-emb／--borrow-from／--borrow-lib／--borrow-config` 建 `borrowed` 段（刻例只取来源书钉了版本的字形库快照；两书现役 sim 模型以各自书配置为准，脚本读来源书书配置自己算 sha，不同就只记 `borrow_skip`，不收手填、不许重算嵌入来凑）。量法：整对借 99.7–99.8%、本书刻例 99.9%、混用更差（ai-team Q4 README「P5」）。新测试 `tests/test_group_disc_borrowed.py`。
- PATCH（改口径，缺省值进指纹；**指纹变更**：没写键的书 border_detect（outer_scale）／seal_detect（stain_fit）起判过期，出过 v0.1 的册只标过期不重跑；CV0 12-01 定，与 #2408 同版）：`border_detect.outer_scale`（#2305）、`seal_detect.stain_fit` 缺省开不再藏出指纹——缺省 true 进参数 dump，写 false 的书（升钉写旧值：殿本 `stain_fit: false`、脈經 `outer_scale: false`）指纹与没写键的不同；去掉两条对应 code_equiv 登记。发版说明写：outer_scale、stain_fit 缺省开，各书升钉写旧值 false。新测：没写键 hash 与写 false 不同，写 false 的 dump 保留、重建不落回缺省开。
- PATCH（只改评测报表，不动 Step、不改计数；ZM 12-01 要的）：`read-3a-e2e`（`scripts/eval_match_bench.py`）headline 多 `novel_false_same_variant_n`／`_pairs`、`same_err_variant`——误放／错格里认成的字与金标是有据同形异码（渺／𣺌 一类，口径同 read-3a-openset 的 `_is_variant`）的单列，bench 指标多「novel 误放·同形异码」「same 错格·同形异码」；主指标与护栏不变。

- 说明（只改文档；CV0 12-01）：`seed_admit.vis_ruling_stable_ctx`（#2375，已随 v0.10.11 发出，缺省关）**暂不准按书开**——CV4 史記 03 开开关整册回放的翻转清单、ctx_old_char 格数、ctx_hit=old 占比、「原来命中现在没命中」格数还没出，开了旧人裁缓存会读不中；清单出来再解禁。

- 不涉产物（只加模型表行，不改 Step、不改书配置；CV3 12-01，Sheldon 定）：登记 `glyph_sim_wyg`（文渊阁本组共用的 5a 相似度 CNN：史記＋汉书字形库合训，level group、owner wenyuange；model.pt sha fa31c54d…、calib.json c90c4519… 已传 R2）。组配置 wenyuange 指过来后，史記、汉书等文渊阁书下一轮重跑生效。
- PATCH（新开关，缺省空；关着产物逐字节不变、已登记 code_equiv（汉书 01 十页）；CV3 12-01，Sheldon 定文渊阁组补形近对）：`glyph_match.guard_pairs`——组／书级追加形近护栏对（如 `["司可", "奔弃"]`），所有判定之后最终判 same 的字落在某一对里就降 unsure、`guard=never_match`、对家补进候选，同匹配器护栏 1；不改全局形近表（全局一加，各书这些字的 same 都降档）。文渊阁组 v7 拟写四对：司可、奔弃、市帀、睢雎（合训模型在史記 42／汉书 01 的 5 个新错）。
- PATCH（第四步认 3a `guard=open_set`；产物逐字节不变——现网没有 open_set 格，等价登记见 code_equiv；CV4 12-01）：`open_set` 升为已知 guard，格上 guard=open_set 时依赖 3a 字的通道（match_solo、iron、via=agree、group_flow 等）关；参校类通道（match_ref、coord_fallback、rare_ref、follow_ref）照常但放行字须既≠`open_set.claim`、也不是它的直接异体（`variants.are_variants`），否则进人审；邻格上下文只认整理本字、没有当未知（context_decide.open_set_ref，缺省关、关时当未知，开了才读 align_ref）。语义写进 doc/参考/跨板块接口.md 第十一节，单测 tests/test_open_set_guard.py。
- PATCH（`glyph_match.open_set` 仍缺省关，关着产物逐字节不变、code_equiv 已登记；**开着 open_set 的产物指纹变**——现无书开；CV3 Q2 12-01，CV0／CV4 同日定，跨板块接口第十一节）：①降档格 `guard` 由复用 never_match 改成独立值 `"open_set"`（殿本 01 回放：never_match 时铁证通道照放、拦不住；第四步语义见 CV4 #2409）。②被认成的字的异体（`variants.are_variants` 直接边）不当库外反证，证据加 `oos_var`；参数加 `variant_graph_fingerprint`（开着才填）。全唐文 004 整册影子 11 格误降里 10 格（㫖／旨）由此消掉。

## [0.10.11] - 2026-12-01

> 发版说明（CV4 12-01，CV0 定）：**修 v0.10.10 的回归（#2411）**——v0.10.10 起缺省开的 `ink_blob_empty` 把 Step3 夹注段尾单字记空，夹注半格冷缓存再生可能页级失败；修在 #2411（`cell_shrink` 不判夹注格）。有夹注的书（史記、全唐文等）`cell_shrink` 判过期；用 v0.10.10 跑出的夹注格产物别当最终，等本版重跑；绕开办法：书层写 `ink_blob_empty: false`。
> - 本版其余条目见下（以 git log 为准）：标「缺省开／有意改行为」的是行为变更（`clustering/glyph_db`、`context_rank.ref_guard`、`cut_gate` 缺省开项、折线贴块、#2287 的 `ink_trim` false 非 null 等），各书升钉时按各条写旧值；其余多为缺省关的新开关、评测与文档，关着产物逐字节不变。底库是否升号以发版时 `check_base_corpus` 为准。已出 v0.1 的册不重跑，只标过期。

- PATCH（**有意改行为，不登 code_equiv**；修 v0.10.10 带入的回归；CV2 12-01，CV0／GM2 定高优先级）：`cell_shrink.ink_blob_empty`（#2287 起缺省开）不再判 Step3 认下的夹注格。段尾单字（只有 a 半）裁紧后是半格宽的一小块、形状像实心团，被记空后 a 半一起丢，冷缓存逐格再生报 `KeyError 再生不出字块`（史記 03 册 p35／76／84／96 共 5 格 `…s12a`／`…s5a`／`…s15a`／`…s10a`／`…s11a`，铺底包 cv0.10.4.dev7 本地冷缓存复现，修后 4 页 1040 格全能再生）。cv 0.10.10 之前的版本（缺省关）无此问题；书层写 `ink_blob_empty: false` 可绕开。史記等有夹注的书 cell_shrink 产物判过期，只在命中这类格时产物才变。
- PATCH（只影响写了带 `calib` 打分表的沙箱；`glyph_analyzer.fuse` 缺省 None、没有书在产线写它，不写时产物逐字节不变、已登记 code_equiv（殿本 04 册 15 页），各书不过期；CV3 12-01 Q8）：收尾影子键 `fuse` 的保序校准不再改首位字——首位 p 被往下压时其余候选按比例放大，原先个别格会越过首位（史記 42 册 9 格），现在封顶在首位之下，削掉的部分落到 `p_other`。

- PATCH（只加写口的可选参数，缺省不给时裁定事件与 payload 逐字节同；`feedback.rulings` 在 seed_admit 的 code_deps 里，已登记 code_equiv（按构造），37 步 code_hash 与 dev 全同，各书不过期；CV3 12-01，CV0／GM2 定口径）：人判的裁定（快审页点选、人看图核）以后写成人裁——`RulingStore.put(..., human_by=<人名>)`、`python -m open_guji_cv.feedback.llm_queue import … --human-by <人名>`：事件 `actor="user"`、`reviewer=<人名>`，payload `level="human"`、`by=<人名>`；`model` 照旧填来路，不再靠它认人（旧记录里 `model="user-quick-page"`／`"人看图核(形近字线)"` 两类由 GM2 回填）。读口不动。新测试 `tests/test_ruling_human_by.py`。
- PATCH（**有意改行为，不登 code_equiv**；`clustering/glyph_db.py` 不在任何 Step 的 code_deps 里，37 步 code_hash 与 dev 全同，各书产物不过期；CV3 12-01，CV0 交办「闸 b」）：`rebuild_from_store` 装本书范本时跳过悬空范本（真源 `exemplars.jsonl` 里有行、同 id 的实例没装进来，实例行或字块图没了），条数记返回值 `dangling_exemplars`（没有时不带这个键）。起因：殿本 vol04 63 行悬空范本中心库删过，本机重建库又装进去、`export_store` 导出再推回，行就复活。没有悬空行的真源，建出的库与以前逐字节相同（脉经真库新旧代码各建一遍对比）；有悬空行的库范本表少这些行（殿本 75 行），匹配不受影响（这些行本来就取不到图）。新测试 `tests/test_rebuild_dangling_exemplars.py`。
- PATCH（两个新书级参数，缺省不变、不进参数 dump；关着 row_segment 产物逐字节不变、已登记等价（全唐文 053 册 40 页），各步指纹 0 变；CV2 12-01 Q9 全唐文专项）`row_segment.body_slots_tol`（版框高装不装得下整列格数的容差，缺省 0.55＝原写死值；全唐文碑誌「闕N字」页格距估大、被少切一格，书层写 1.0）与 `row_segment.page_map_expect`（column_text 格位表挑段：先遮印框，有墨格数打平时按字位该有的墨量挑，作者名下小字卷次「崔融<一>」不再偏一格或落到卷末印章）。
- PATCH（缺省关的 3c／4b／收尾 fuse 三步多一个自动填的参数；库仍是接入版 hanzi-6793f7864c8f 时三个参数类的 dump／指纹逐位不变，三个 Step 模块 code_equiv 已登（按构造，diff 只有参数类；GM2 12-01 已核：check_fp_change 0 步变，3c／收尾在脉经 1 的 12 页逐字节相同）；hanzi 拆仓线 V1a）：库的「切片指纹」`hanzi/slices.py`——步骤读哪一片库内容、就把那一片的去重有序摘要进自己的参数指纹，不用整库版本号：`glyph_candidate.hanzi`／`context_rank.hanzi`＝异体族那片（variant／variant_partial／z／related 加 distinct 的 (字,字,关系) 集合，`HanziDB.family()` 读的就是它），`glyph_analyzer.fuse_hanzi`＝单字对 variant 边（`fuse_score` 读的，写了 `fuse` 才填）。摘要与接入时基线（库 hanzi-6793f7864c8f 现算值，常量写在代码里，测试守着）相同就不进指纹；库这一片变了才进、读它的步才过期，别的来源标签、简繁、通假、备注、行序变了都不过期。V1b（seed_admit 简繁对、decide_gate）另一个 PR。
- PATCH（新开关，缺省全关：`seed_admit.alt_pick_k` 缺省 0、`align_ref.alt_more` 缺省 false，关着或一列只有一份备选时产物逐字节不变；已登记 code_equiv 见本条 PR；CV4 12-01，跨板块接口第二节）：第四步多备选挑路。`PageAdmit.alt_cols` 可记 `{列: alt_id}`（旧 `[列]` 读作 a1；全 a1 仍落成 `[列]`），读口 `alt_cols_of`／`resolve_patch_key`／`read_view`／`alt_patch_key` 按它取（`products.alt_id.AltCols`、`alt_cols_map`；manager 经这些读口自动跟上）；`align_ref.alt_more` 开着时 a2 起每份备选也出候选列与坐标对位草稿（`PageAlignRef.alt_more`）；`seed_admit.alt_pick_k` ≥1 时备选那遍对 a1…ak 各跑一遍，逐列各份过同一套 `_pick_alt_cols` 门槛（`alt_slot_guard`、`ALT_REQUIRE_BACKED` 原样），每列取待审最少者；`alt_pick_swap` 缺省关＝影子（只记 `PageAdmit.alt_shadow`，换列仍按 a1）。`alt_slot_guard` 错位检查与 4c `jiazhu_uneven` 列旗改按 (列, alt_id) 分开认，a2／a3 不连带 a1。`cell_state`／`group_decision` 的 `with_alt` 加 `alt_id`（备选那份只有 a1，a2 起的列只丢主切法的记录、不借 a1）。新测试 `tests/test_alt_pick_k.py`。
- PATCH（缺省开，CV1 11-30）：`border_detect.outer_scale` 缺省关→开（列距 >220px 的页外框探测按列距放大；列距 ≤220 的殿本、脈經、史記正文逐字节不变）。没写键、写 false 的书指纹不变不过期，显式写 true 的进指纹；脈經书层写 false。影响：全唐文大图页外框（上下框 none→double、外延更贴墨），layout-gold 框型判对 287→289。

- 不涉产物（只加 CI；GM2 12-01，用户要 cv PR 不再请 GM2 手跑 manager 测试、CV0 同意）：新工作流 `manager 测试`（`.github/workflows/manager-suite.yml`）——投 dev 的 PR 动到 open_guji_cv／config／formats／pyproject 时，在 PR 合并提交上配 guji-manager dev 跑 manager 的 cv 核心测试（`pytest --cv-core`，约 2250 条），红了作业摘要按「code_deps 登记缺项／门面缺名／性能钩子／其他回归」分类给修法（`scripts/manager_suite_summary.py`）。可手动触发跑全套或指定 manager 分支。
- PATCH（缺省行为不变：`alt_k` 关着或一列只有一份备选时 cell_shrink／context_decide 产物逐字节不变、已登记等价；CV2 12-01，跨板块接口第二节，接 CV3 #2376）：`cell_shrink` 给 row_segment `alt_k` 的每份备选都出字块（原先只给 a1）。`ColumnChars` 带 `alt_id`（a1 不落这个键），字块键 `alt_cell_key(…, alt_id)`：a1 仍 `…alt`，a2 起 `…alt2`／`…alt3`。4b `context_decide` 的备选列裁决也带 `alt_id`（`ColumnDecision.alt_id`，没有就不落盘）——原先不带，同列几份备选在 `with_alt` 里分不开，第一份的上下文证据会丢。脉经 1 册 8 页开三份备选真书对比：a2／a3 共 137 列 2907 个字块一路出到 3a 库匹配与 4b 裁决；去掉 a2 起的列后各步产物与 dev 逐字节相同，原有 12592 个字块全同，`cell_state`／`group_decision`／`char_decide`／`decide_gate` 逐字节相同。
- PATCH（新开关，缺省空＝关，不进参数 dump；关着 column_geometry 产物逐字节不变、已登记等价（史記 42 册 8 页），各步指纹 0 变；CV2 12-01 Q8）：`column_geometry.period_hold` 页级格高周期记账——估值离记账值 8% 以内沿用记账值，上游线位小改动不再带着周期跳（史記 42 界行挪 1–2px 重切，线动 >5px 的列 59→36、85→64，对→错 4→2、7→6）；`scripts/period_hold.py` 出记账表；新 bench `cut-2a-perturb`（线位扰动体检，heavy，无护栏）。
- PATCH（缺省开、只少拒不多拒；`cut_gate` 代码变，其产物判过期（cut_gate 本版已因 #2335 过期，这条不另添重算），切字各步产物不动；CV2 12-01，ZM 殿本试跑报、CV0 复核定改法）：出口闸 `cut_too_inward` 的空谷豁免改按连通块判（`cut_gate.cut_inward_gap_blob`，缺省 true 不进参数 dump；false＝#2328 的旧判据）——切点与探针之间那一条连同切点里侧 4px 里，每个连通块都是细竖线（界行残段、裂纹，长短不论）、小墨点或版框上的鼓包才豁免；有伸进里侧的字身、或不细不小的独立块（可能是切掉的偏旁）不豁免；不再要求切点里侧整列全空。殿本 03／04／05／16／17 五册 dev 试跑拒的 18 列（ZM 看图 17 列没切到字）放过 13 列，仍拒的 5 列全在卷首污点页，其中 17:1:6 是真切到字（「無」的横画伸过切线）；同批 18 页好列把切点人为往里挪 12–45px 共 1248 次，豁免而切到字身的 0 次（记到的 7 次都是界行残段、裂纹被当成大块）；四书 cut-2e-frame bench 缓存 1183 列本无此拒、不变。
- PATCH（未知 guard 值一律失败就关，已知 never_match／conflict／timeout 行为不变；已登记 code_equiv（GM2 代跑：史記 42 11 页＋北行 1 九页逐字节同；char_decide 第二本书证据待实验分支补）；CV4 12-01，CV0 定）：3a 新增 guard（如 CV3 的 open_set）时，规则 A／follow_ref／follow_ref_seen／rr_shape 补放／铁证都不放行，待审原因落 near_form_guard 兜底，near_knn 照触发；加 tests/test_unknown_guard_fail_closed.py。
- PATCH（新开关，缺省关，不进参数 dump；关着 row_segment 产物逐字节不变、已登记等价（史記 42 册 26 页、脉经 1 册 25 页），各步指纹 0 变；CV2 12-01 Q5 续，跨板块接口第二节）：逐线候选 `row_segment.lattice`（影子键）。开着时每列在 `ColumnCells.lattice` 多出一份候选切线（按轨 main／jiazhu_a／jiazhu_b 的平行数组：y、来源、穿墨量、判官分、最近现役线），另记期望格数 `lattice_n_hint`；候选来源＝现役线、白缝、粘连谷、格距推线、补洞、n±1 格位，上限窗内 4 条、每列 4 倍现役线。只出候选与分、不挑，主链不读（`tests/test_lattice.py` 守卫），挑路证明有效前各书不开。新 bench `cut-lattice-cover`：四书 165 列错列全覆盖 88/97（90.7%）、线级 99.2%，候选错列 3.2 倍、好列 2.7 倍；cells 产物约 +14%。原语 `seg/lattice.py`。
- PATCH（只动评测，不动 Step，产物指纹不变；CV2）：切字 bench（cut-2d 及借它跑法的 cut-gate、cut-alt-cover、cut-2e-frame、cut-2e-ink、cut-2b-band、cut-rulers、cut-lattice）可从按步冻结包起跑：manager 给了 `res["frozen_root"]`（after-layout 解开的根）就从它取第一步产物，包里缺 `border_detect` 的页跳过、不计分，报 `metrics.skipped_pages`／`skipped_pages_list`；没给照旧读产物包。参照用的第二步产物与整册配页仍读产物包。朱楓林集 cut-2d 读包与不读包 165 个产物逐格相同。
- PATCH（未知 guard 值一律失败就关，已知 never_match／conflict／timeout 行为不变；seed_admit／char_decide_reasons／glyph_near 的 code_hash 会变，待 GM2 代跑 code_equiv check 后登记；CV4 12-01，CV0 定）：3a 新增 guard（如 CV3 的 open_set）时，规则 A／follow_ref／follow_ref_seen／rr_shape 补放／铁证都不放行，待审原因落 near_form_guard 兜底，near_knn 照触发；加 tests/test_unknown_guard_fail_closed.py。
- PATCH（修报错，原来跑得过的页产物逐字节不变、已登记 code_equiv（汉书 01 99 页），各书不过期；CV2 12-01 Q12）：`cell_shrink._manual_fit_crop` 遇退化框（人定框宽或高为 0，比如第一步多出版心列位后按列号挂的人钉落到别的列上）报 `UnboundLocalError: foreign`、整页 cell_shrink 失败；`foreign` 提到分支外赋初值，退化框照旧按框本身出裁块。
- PATCH（只动缺省关的 `row_segment.col_slots`；关着 row_segment 产物逐字节不变、已登记等价；CV2）：逐列字数表说多一格、但按表重切多出的一刀没落在叠字格里时，不再直接不套：保留册格数切出的格线，只在叠字格两字之间的缝上补一刀（缝要够空：中段最低行墨 ≤ 本格平均行墨 0.45 倍），旗 `col_slots：…在叠字格的缝上补一刀`；找不到缝仍不套。脉经第 2 册 73:10（「一」「止」）、44:4（「如」「蜘」）补对，逐线与金标一致；表涉及 14 页主切法列全对 9→19／29、对→错 0（金标 dataset cut-bench 1.6.2）。
- PATCH（新开关，缺省关，不进参数 dump；关着 column_geometry／cut_gate 产物逐字节不变，code_equiv 已登（汉书 01 前 110 页），各步指纹 0 变；CV2 12-01 Q12，跨板块接口第六节）：列类型的切字侧兜底。`column_geometry.col_kind_guess`——第一步没判出类型的列位，按两条以上独立证据认 `banxin`（贴边＋列宽 ≥1.5 或 ≤0.8 倍本页中位＋列图里有鱼尾）与 `split`（相邻两个列位各 ≤0.7 倍、合起来 0.8–1.2 倍＝一列被假竖线劈开），每列落 `col_kind`／`col_kind_src`（`layout`＝第一步 `line_index.kind`，`config`＝册配置表格列，`cut`＝本步兜底）；只记、不改切分。兜底认出的列仍被切出字框时 `cut_gate` 记列旗 `nonbody_cut`（整列人钉的不记）。`column_geometry.col_kind_route`——兜底认出的列同第一步判的版心一路，拒因 `non_body_column`、不切。判据 `seg/col_kind.py`。六册（汉书 01／02／26、史記 42、全唐文 053、殿本 01）9025 列：命中 7 列（都在汉书、看图全对），误报 0。
- PATCH（缺省行为不变，只有一份备选时产物逐字节不变、3a／3b／3c／3d／收尾五步已登记 code_equiv（脉经册 1 12 页）；CV3 12-01，跨板块接口第二节）：第三步按 `alt_id` 分键，接 row_segment `alt_k` 一列多份备选。字块键 a1 仍是 `…alt`、a2 起 `…alt2`／`…alt3`（半格 sub 在最后；`core.spec.alt_cell_key(…, alt_id)`、`parse_alt_key`，`split_alt_key` 不变）；`glyph_match`／`glyph_near`／`glyph_candidate`／`cell_traits`／`glyph_analyzer` 对每份备选各跑一遍，产出的备选列带 `alt_id`（没有就不落盘）；`products.alt_view.alt_override(…, alt_id)`、`alt_patch_key(key, cols, alt_id)` 按份取字块。cell_shrink 仍只给 a1 出字块，a2 起由 CV2 另行放开。
- PATCH（只加评测脚本与测试，不动 Step，产物不变；CV2 12-01，CV0 定）：按步冻结包 `eval/frozen_pack.py`（`python -m open_guji_cv.eval.frozen_pack build`）：把各册现行产物包里测试页的第一、二大步产物按指纹打成确定性的 `<指纹>.tar.zst`，另出索引 `<指纹>.json`（manifest＋包体 sha256 与大小）。索引进 dataset `testsets/<书>/frozen/after-<layout|cut>/`，包体按 sha256 走现成的内容寻址上传口进 R2；`fetch` 按索引取包、核 sha、解开。指纹＝包里每个 Step 的 `self_hash` 按 Step 名排序拼起来的 sha256 前 12 位（旁支步变了也变）；`stale_steps` 报哪步过期；after-cut 每页记 `col_img_sha`；`cut_split: none` 的页也进包；缺主干步产物、页图 sha 与页表不符直接报错；非主干步缺页记 `partial_steps`，bench 对这些页记 skipped（`has_step`）。`testset.check_frozen` 认索引目录。格式写进 `doc/参考/跨板块接口.md` 第六节。`[dev]` 加 `zstandard`。
- PATCH（新开关，缺省空＝关，不进参数 dump；关着 seed_admit／cell_state 产物逐字节不变，code_equiv 待 GM2 验后登记；CV4 12-01，判形原型 WYG）：收尾 `char_decide` 符号圈通道 `seed_admit.symbol_shape`——整理本此位没字或就是 `○`（汉书 ○ 在对位里是空格位／无条目）、格自己也往符号上靠（`○`，或 `symbol_shape_from` 口囗□日曰四〇◯）、字块判形为闭合圈／断口圈（`cell_state.circle_shape`，阈值 `symbol_shape_*` 进参数）→ 放行 ○，通道 `symbol_shape`，不走库匹配；排在 `symbol_review`／`symbol_ref_blank` 之后，人裁与 occluded／excluded 格不动。`decide-guards` 的 `channel_audit` 增 `symbol_shape` 行（放错 0 且抽到 ≥100 放行格才 `open_ok`）。起因：汉书 01/02 待审里 ○ 约 28%（200 格）库匹配一律 unsure。开前须汉书回放放错 0。
- PATCH（只动缺省关的 `row_segment.col_slots`；关着 row_segment 产物逐字节不变、已登记等价；CV2）：套逐列字数表加第二道复核——表说多一格时，按表切出来多的那一刀必须落在叠字格（按册格数切时墨高超高的那格）的中段，否则不套、照册格数切，打旗 `col_slots_rejected：…多出的一刀没切在叠字格里`。弹性 DP 只管总格数，可能把刀下在别的字上：脉经第 2 册 73:10（劈「手」、「一止」仍并）、44:4（劈「羹」、「如蜘」仍并）原先格数对了但切得更乱，现在这两列退回册格数；其余 12 列与第 1 册不变。
- 说明（只改文档；CV0 12-01）：`row_segment.col_slots`（#2306、#2320，已随 v0.10.10 发出，缺省关、无册开着）**暂不准开**——#2306 在脉经 2 册 73:10、44:4 两列套表后多出来的那一刀下错位置（CV2 先前报「看图改对」是看错），按 cut-bench 1.6.x 重算：不开表列全对 7 列、#2306 为 14 列但有 1 列由对变错。修复 #2378（第二道复核：多出的一刀必须落在叠字格中段）等 GM2 全套绿后进 dev，随后续版发出后再开。

- PATCH（缺省关，关着产物逐字节不变、已登记 code_equiv；CV4 12-01，CV0 定）：`seed_admit.vis_ruling_stable_ctx`——看图判裁定窗口键改取上游稳定字（`ref_or_3a`，与文意缓存同一处 `wenyi.stable_maps`），过渡期先查新口径、查不中再查旧口径、一格只取先命中的；命中记 `evidence.vis_ruling.ctx_hit`＝new|old，另记 `evidence.vis_ctx_stable`；`RulingStore.put` 加 `ctx_src`（记 `ctx.src`）；`decide-guards` 报 `vis_ctx_hit_new/old/diff`、`vis_ctx_old_share`。给判法看的上下文（`_clf_ctx` 另两处）不动。
- PATCH（新开关，缺省关；关着 glyph_match 产物逐字节不变，code_equiv 登记见本条 PR；CV3 Q2 12-01，接口 CV0／CV4 同日定，跨板块接口第十一节）：`glyph_match.open_set` 3a 库外反证（`steps/glyph_openset`，要 r5 权重与全字表向量包）。判 same 的格落 `MatchRec.open_set＝{model, claim, s_claim, oos, lead}`（r5 全字表上库里没有的字的最高余弦 − 被认成的字的余弦）；`enforce: true` 且 `lead` 超阈（缺省 0.03）的 same 降 unsure，`guard` 暂复用 never_match、`open_set.demoted` 区分，库外首位字补进候选。缺省 `enforce: false` 只落证据。`scripts/eval_match_bench.py`（read-3a-e2e／read-3a-openset）同一套函数。量法 read-3a-openset：阈 0.03 拦非异体库外误认 殿本 89/94、全唐文 86/112、史記 13/24，库内对的 same 误降 2.2%／0／0.6%。
- PATCH（**缺省开**，CV2 12-01，CV0 同意；出过 v0.1 的册不重跑只标过期）：折线贴块 `cut_blob_settle` 0.35 并进 `row_segment.CUT_REPAIR`（`cut_repair` 缺省开的切点修整串最后一道）。只改折线（`seam_top`／`seam_bottom`），格方框、格数、格号不变。影响范围：凡 `cut_repair` 开着且套书 `segment_column` 有这个参数的书，row_segment 参数指纹变、从 row_segment 起过期；书层写 `cut_blob_settle: 0` 或 `cut_repair: false` 关回。证据（各书冻结页，按字块量带入邻字的格／改线数／变坏）：史記 42 85→69／54／0、脉经 1 66→54／43／0、全唐文 053 9→6／9／0、朱楓林集 1 8→8／4／0（带入墨 4196→4035px，3 条变好，1 条字块无变化）、殿本 01 71→70／4／0（79:2 為的钩 414→2px）；五本格方框逐列全同（cut-2d 不动）。记录 ai-team `domain/CV/A22/折线贴块-2026-11-30/`。
- PATCH（新开关，缺省关；关着 glyph_match 产物逐字节不变、已登记 code_equiv，各书不过期；CV3 Q1 12-01）：`glyph_match.agree` 近邻一致度升档与证据（`steps/glyph_agree`，要先开 `sim_model`）。开着时每格落 `MatchRec.agree＝{k, model, cands:{字:{a, nn, n, cnn, cov}}}`（主列与备选列）；unsure 且无护栏、首位分 ≥0.98、领先 ≥0.02、CNN 前 10 近邻全是首位字、首位字不在形近字组登记表的升 same，`via="agree:<一致度>"`（新前缀，跨板块接口第十一节）。`promote: false` 只落证据。实页离线数：史記 42 same 覆盖 20.8→47.6%、全唐文 053 44.8→60.7%，判错不增。第四步先按 unsure 用（#2345），same 覆盖涨不等于放行量涨；带 agree 的格换库后整库任一刻例变就要重算（manager #1451）。
- PATCH（`wenyi_read` 缺省关，关着产物逐字节不变、已登记 code_equiv；CV4 12-01，CV0／CV3／CV4 定）：文意缓存读口的键上下文改用上游稳定字（`wenyi.CTX_SRC`＝`ref_or_3a`，`wenyi.stable_maps` 写方读方同一处），不再用第四步放行中途的字；`evidence.wenyi` 多记 `ctx_src`。同格多套（模型, 提示）并存时按书配置顺序取第一条命中的，后面有 settled 而字不同的不放（`wenyi_seen.state=conflict`）。`feedback.wenyi` 进 `char_decide` 的 code_deps（SPLITS 合回，指纹不变）。配 `wenyi-cache/2`（#2356），旧 /1 缓存读不中、要重导。
- PATCH（缺省行为不变，缺省值不进参数指纹，五步 code_equiv 已登（史記 03）；CV4 12-01，CV0 定合并顺序：manager #1454 → 本 PR → CV3 #2359 agree 本体）：3a 一致度升档 same（`via=agree:<一致度>`）第四步缺省按升档前的 unsure 用——`seed_admit`／`context_decide`／`align_ref` 各加 `agree_as_unsure`（缺省 true；seed_admit 的 4c／4d／收尾共用 `_consensus_fallback`，agree same 一律退 unsure、不看整理本字）；`seed_admit` 加放行通道 `agree_admit`（缺省关、按书开，须配 agree_as_unsure；护栏同 consensus_lib，另要求有整理本字时同字）；`decide-guards` 的 `channel_audit` 增 `agree_admit` 行（放行错 0 且抽到≥150 格才 `open_ok`）。开 agree_admit 前须四书回放放错不增、翻转格全抽看图无错。
- PATCH（缺省行为不变，已登记 code_equiv，各书不过期；GM2 在史記 42 册 11 页验逐字节相同；CV4 12-01，CV0 定，跨板块接口第二节）：备选列读口一律按 (列, alt_id) 取、缺省 a1（新 `products/alt_id.py`，`with_alt` 加可选 `alt_id`），不再按列建字典覆盖；`tests/test_alt_k.py` 守卫名单清空。
- PATCH（新开关，缺省 0＝关；关着 row_segment、cell_shrink 产物逐字节不变、已登记 code_equiv，各书不过期；CV2 12-01，Q5，跨板块接口第二节）：`row_segment.alt_k` 整列多备选——`alt_columns` 一列至多 k 份，每份带 `alt_id`／`origin`／`cut_score`（主切列也带 `cut_score`），出之前过格号一致性自检（列首尾版框墨块当格、小注行把一格劈成两个半格），不过的不出、主切列记 `alt_rejected` 旗；配 `alt_origins`（缺省只 `col_slots`）、`alt_trigger`、`alt_judge`。`PageCells.alt_of(col, alt_id)` 读口；`cell_shrink` 在下游分键前只给 `a1` 出字块。新 bench `cut-alt-cover`（主切法错的列里备选含一份列全对切法的比例；史記 42 现状 1/31、脉经册 1 17/52）。文档 `doc/2-切字/切分多备选.md`「整列多备选」。

- PATCH（新参数，缺省不出；不开时收尾产物逐字节不变；CV3 Q8）：收尾 `glyph_analyzer` 加影子键 `FinalRec.fuse`（统一概率打分器 `fuse-score/1`，`clustering/fuse_score.py`；参数 `glyph_analyzer.fuse` 写打分表路径才出，缺省不出、产物逐字节不变；`cands[].p`／`p_src`／候选次序不变）；拟合脚本 `scripts/fit_fuse_score.py`。要 3a `MatchRec.agree`。
- PATCH（只加日志与报表，不改放行，产物逐字节不变、已登记 code_equiv；CV4 12-01，CV0 定）：按 u 查的读口（`ruling_by_u`、`wenyi_read`）这页有格取不到 u 时，`char_decide` 每页打一行 warning `u_miss <册>:<页> 缺 u N／M 格：<原因>`；`decide-guards` 给 `uid_root` 就报 `u_miss_pages`／`u_miss_cells`（共用 `feedback.rulings.u_miss`、`UidLedger.miss_reason`）。`doc/4-定字/文意缓存读口.md` 写明身份账只收成了 main 的切分，dev 重切的页要先 `guji uid advance` 进本机账。
- PATCH（只改 eval 与文档，不动 Step 与指纹；CV2，CV0 定 11-30）：`cut-2d`、`cut-gate` 把生产里有人定切分的列（manual-cells、column-slots、touching-cuts、solo-notes、head-raise-columns 的 active 裁决）单独分层报 `metrics.by_pinned`、`pinned_columns`，不进主指标、闸的检出率／误报率和翻转清单（bench 仍不带人裁跑）。有人钉列的书主指标分母会变小，基线要重发。登记表写明全唐文在书层写 `ink_trim: false` 之前重切要带 `--params`。
- PATCH（只动 eval 与文档，不动 Step 与指纹，产物不变；CV4 12-01，CV0 定）：`decide-guards` 的 `channel_audit` 把经文意缓存读口放行的格（`evidence.wenyi`）单列为 `wenyi` 通道；`doc/4-定字/文意缓存读口.md` 写明己已巳（jys）的开启条件（缺省不含，按书列、`wenyi` 通道抽查放行错 0 才开）。
- PATCH（缺省关，关着产物逐字节不变、已登记 code_equiv；CV2 12-01，CV0 同意）：`cut_gate.foreign_blob`——按字块归属量的邻字墨 `nb_blob`（`cell_foreign.blob_foreign`：字块图贴回列图得每格自己的墨，列图连通块里本格只占小半、其余归邻格的算带入）并排记进 `cells_foreign[].nb_blob`；矩形量没过、nb_blob ≥ `foreign_nb_min` 的格另记一条 hits＝`cell_foreign_blob`。**影子量，不进拦截、不加列旗**。起因：矩形 nb 在上下字笔画交错时必然套进邻字墨，史記 cut-lattice 冻结页 nb≥0.1 的 143 格里字块真带入只 47 格。CV0 量拦截档查准后再定换不换判据。

- 新 bench（只动评测，不动 Step，各书产物不变；CV3 Q2，12-01）：`read-3a-openset` 库外模拟——`scripts/eval_match_bench.py --openset` 对每个 answerable 格再跑一遍，把金标字整个字头（折叠组）从库里摘掉后重查库重判，判 same 即库外误认；按字头库内刻例数分桶（1–5 长尾单列）、按来路、按是否异体同形报。原型三书基线（现役配置）：殿本 g24 136/2,597、史記 40/2,989、全唐文 123/2,995，八成以上走共识升档。说明见 `doc/bench说明.md`。
- PATCH（新开关，缺省 0＝关；关着 row_segment 产物逐字节不变、已登记等价，各书不过期；CV2 Q6 折线）：`row_segment.cut_blob_settle` 切线贴块——切点修整串最后一道（`row_boundaries._blob_settle`）。直线格线定归属，被直线劈开的小截（面积 ≤35%、上下跨 ≤0.3 格高、宽 ≤0.4 格高）整块归回多的那边，现选切线不符的列逐列挪到上格墨之下、下格墨之上（kind `blob_line`，`chosen_by="blob"`）。治字框微小带入上下邻字（上字戈钩、捺尾、竖尾的一小截）。不挪直线、不改格数、格的方框不变。
- 新增（缺省关；关着产物逐字节不变、code_equiv 已登（史記 03 全册），各书不过期；CV4 12-01，跨板块接口第八节路径①）：收尾 `char_decide` 文意缓存读口 `seed_admit.wenyi_read`——待审格按「册＋u＋本页上下文 sha＋模型＋提示 sha」查 `<feedback>/wenyi/`，只认 `state=settled` 且采样同字，放行沿用 `vis_ruling` 通道、`evidence.wenyi` 留摘要；模型与提示 sha 从书配置 `wenyi_models`／`wenyi_prompt_shas` 读，开时 `wenyi_cache_pin` 进参数 dump。判据见 `doc/4-定字/文意缓存读口.md`。
- cut-bench 冻结（`eval/cut_bench.py freeze`）：逐列参照配页的册，把产物包里整册配页的结果钉进 bench（配上的页钉半叶、没配上的钉 null），册 yaml 的 `page_map: strict` 改 `loose`。只冻结一两页的册不再因整册配页检查报错（全唐文 039 册），冻结页用的先验与生产一致。只动评测代码。
- PATCH（缺省开，CV0 11-30 定；显式写 false 的册指纹不变；CV4）：`context_rank.ref_guard`——参校本字＝图像首位时这一格按纯图像序排（`why=ref_agrees`），不让填空翻。起因：decide-rank 史記三册对照层伤害 18/600 全是「金标＝参校本＝3a 首位＝图像首位」被填空 logp 翻掉。量法：史記三册离线重放伤害 18→0、救回率不变；殿本 01（40 页 393 金标格）好转 11、变坏 0；全唐文 004（30 页 654 格）0／0。`context_rank` 本身缺省关且只排序不放行，不影响放行；已启用 context_rank 的册（没写 ref_guard）从 context_rank 起过期，书层可写 `ref_guard: false` 关回。

- PATCH（只动生成脚本、登记表里现役不读的字段、文档与测试；不动任何 Step 与 `code_deps`，各书指纹与产物不变，`scripts/check_fp_change.py` 0 步变；2026-11-30 Sheldon 同意）：形近字组登记表 `config/near_groups/v2.json` 的单立字对组类型改为**派生**——人定字对表判 V、或关系库里 ≥2 个字典家族认异体、或有刻本实证边 → `variant`，其余 `near`（`type_override.json` 仍是最后一层人定）；原规则「`near_groups.json` 的 src 有 variant」停用。结果：且旦、丹舟、東柬 等 35 对人定纯形近的由 variant 改 near，却卻、強强、潁頴、裦襃 4 对由 near 改 variant，只有一家字典背书或字典无关系的 13 对（専專、嵗歳、㕔𠫊 等）由 variant 改 near、待人定；按类型 near 341、variant 278。每个字对新增派生字段 `dict`（字典与人定怎么说：same 193、one 15、related 39、veto 76、none 249）与 `scope`（为什么像：font 123、ids 262、books 95、hand 9、none 83；`scope_books` 列出只在哪几部书的刻形里近）。数「几家」按来源家族去重（新模块 `open_guji_cv/hanzi/families.py`：Unihan 两个属性算一家，教育部一路算一家）。现役读口取值逐项不变（`tests/test_near_registry.py::test_derived_fields_feed_no_current_reader`）。人定字对表、关系库核心包、字体形近表、IDS 形近对表改了也要重跑 `scripts/build_near_groups_v2.py`。
- PATCH（只动缺省关的 `cut_gate.cell_quality`，关着产物不变；CV0 12-01）：新参数 `quality_hold_heads`（缺省 `foreign,merge,trunc`，缺省值不进参数 dump）——字框质量模型开着时拦截只看这三个头，split 头（笔画简单的字常被判成半个字：殿本「五下上工井卜」、全唐文「二八」）只记分记旗不拦；`cell_quality.score_page` 先过 `unusable()`，缺 torch 报清楚的错。缺省开等 CV2 非测试册重训、按书报查准召回后再定（按版式 A/B 记录见 ai-team `domain/CV/CV0/字框质量模型-按版式AB-2026-12-01/`）。
- PATCH（缺省开、只少拒不多拒；`cut_gate` 代码变，其产物判过期（本版 row_segment、cell_shrink 已因八个开关改缺省而过期，cut_gate 跟着重算，这条不另添重算），切字各步产物不动；CV2 11-30，QTW 复核 #2295 时报）：出口闸 `cut_too_inward` 加空谷豁免（`cut_gate.cut_inward_gap_exempt`，缺省 true、开着不进参数 dump；false＝旧行为）——某一侧切点里侧紧挨着整列高度上全空的谷（≥4px，切线没压着墨），且切点与探针之间那一条没有墨、或只有细长竖线（界行残段：逐行墨宽 95% 分位 ≤ max(6px, 2% 列宽)、上下跨度 ≥ 两成列高）→ 这一侧不算靠里。全唐文 039 现包（cv 0.9.4）#2295 后还剩的两列假拒都清掉：7:4 右（切点在空白里、其外无墨）、165:6 左（其外只有一段斜着的界行残段），看图两列都没切到字。本机五份 bench 缓存（史記 42 两份、全唐文 053、脉经 1、朱楓林集 1，共 1503 列）本来就没有这项拒收，不变；在这些列上把切点人为往里挪 12–80px 共 18036 次：豁免只出现在挪后切点仍在空白里（其外无墨）或其外只有零星噪点（255 次，墨不到 300 像素）、界行残段（1 次，脉经 1 册 60:4）时。

## [0.10.10] - 2026-12-01

> 发版说明（CV0）：#2287 切字八个开关改缺省开。各书升钉到本版时须在书层写旧值（否则产物会变）：**全唐文 `ink_trim: false`、朱楓林集 `end_dash_row: false`、史記 `jiazhu_pair_check: false`**；其余书按 A/B 无差。已出 v0.1 的册不重跑，只标过期。seal-box 的 promote 随本版做（#2317）。
> - **各书升钉须写的旧值（同 v0.10.9 的 #2285，本版仍适用；CV0 12-01 补）**：#2285 把 `glyph_match` 的 `near_shape` 改缺省开（旧缺省关）、kNN／共识六键改新缺省（旧缺省 `knn_k` 10、`knn_per_char` 0、`knn_per_char_top` 0、`consensus_cov` 0.99、`consensus_margin` 0.03、`consensus_min_confirmed` 3；新缺省 15／3／10／0.95／0.05／1）。升钉不写旧值则 3a 产物会变。(a) 殿本（除册 02）、史記、全唐文：书层写 `glyph_match.near_shape: false`（写 false 不是 null，null＝删键、回落缺省开），各书自核书层有没有写；(b) 书层没写 kNN 和共识键的书（脉经、朱楓林集、漢書、北行、幼學）要保旧行为，另写上面六个旧值（`near_shape` 同样写 false）；(c) 殿本六键已在 `book_defaults`，不用补。写旧值指纹不变（算指纹时去键）；出过 v0.1 的册不重跑、只标过期。

- 修复（`cut_gate.cell_quality` 缺省关，关着产物不变；`cut_gate`、`cell_quality` 代码变，cut_gate 本版已过期；CV2 12-01）：①人钉的格（整列人定框 `manual_cells`，或单格带 `manual` 旗）不进字框质量模型——不打分、不旗、不拦（`cut_gate.manual_cell_keys`、`cell_quality.page_inputs` 的 `skip`；`scripts/cellq_scan.py` 同口径、多一列 `manual`）。人钉框不收缩、雙行小注两框重叠，模型普遍给高分：全唐文 046／050／053／054 现行包三头 ≥0.9 的 608 格里 586 格是人钉格；排除后 053 现行包 ≥0.9 为 0 格。②`quality_calib` 缺省由 `keben` 改空（不出 `col_score`）：随 #2307 带的 `keben` 系数表标定有泄漏，不要用。**更正 #2307 的数字**：当时写的「切错概率 ≥0.15 时全唐文报 107 对 94、脉经报 51 对 43、70 对 43」作废——正例取的是人钉列，评测包里这些列已按钉子切好，回归学到的是「认人钉列」（六册 175 个人钉列报 174；没钉的列上已知错 27、报 43、对 7；Book 在全唐文 053 对 cut-bench 金标量到召回 5/14）。按不带钉子的 cut-bench 产物对金标重量（真值＝列全对为假，页多数被格模型训练取过干净格、偏乐观）：「一格最大分 ≥0.5」史記 42 报 56 列对 22（召回 22/39）、全唐文 053 报 14 对 13（13/26）、脉经 1 报 50 对 22（22/31）；现闸规则旗召回 1.00／0.50／0.87、查准 0.18／0.15／0.11；留一书重拟的列级回归不比「一格最大分」好。
- PATCH（只动 bench，不动 Step，各书产物不变；CV3，CV0 11-30 原则）：识字 bench 按书的真实配置跑。`BenchCtx.real_kv`／`config_src` 与 `real_params` 同一份合并（实现 `eval/book_cfg.py`：不建对象、认配置组、vols 为空取第一册、缺模型报模型名）；`read-3a-e2e` 不再写死 knn_k=10／不限额／无 sim_model，判决走产线 `glyph_rules.decide`＋`stages`；`read-3a-advset`／`damaged`／`nearform`／`sim` 的相似度模型读 `glyph_match.sim_model`，不再按书写死；3c／3d／3e／收尾的底子读书配置。**这些 bench 旧基线不可比，护栏基线要重出**（#2313、#2310 并入）。
- PATCH（缺省开，CV0 11-30）：`cell_foreign.foreign_ink` 多出 `own_h`（扣掉外来墨后本字墨行跨度÷框高），`cells_foreign[].own_h` 落盘；cut_gate `foreign_hold_min_own_h`（缺省 0.45）——own_h 低于它的格不进高置信档（「一二三六」扁字撑框、顶笔粘连的误报，殿本 hold 里约 25%）。cut_gate 指纹变（随 #2283／#2288 同版）。
- PATCH（只动缺省关的 `row_segment.col_slots`；关着 row_segment 产物逐字节不变、已登记等价；CV2，按跨板块接口 CV0 11-30 第十三节①）：逐列字数表必须带表头——首行 `{"_table":"col_slots","version":…,"source":{pack_label, cv_version, ref_sha256}}`，`scripts/ref_col_slots.py` 加必填 `--table-version` 并自动写来源；`row_segment` 开表时查表头，缺版本号或来源拒跑，版本号进参数（`col_slots_version`）。表是离线出的书级输入，本步运行时不读第三、四步产物。
- 新增（缺省关；关着产物逐字节不变、code_equiv 已登，各书不过期；CV2 11-30，CV0 定接口）：出口闸字框质量模型 `cut_gate.cell_quality`（填 models 目录名 `cellq_v1` 才开）——`gates/cell_quality.py` 的小 CNN 看字框连同上下文，每格四个分 foreign／trunc／merge／split（带进别的墨、本字被切、吞邻字或并字、半个字），一页一批推理。`row_segment_gate_manifest` 每列多 `cells_quality`（最大分 ≥0.3 的格）、`quality_sum` 与 **`col_score`**（列级判官估的「本列切对」概率，0–1，只用第二步内的特征；影子键，下游先只读不用；系数表 `models/cellq_v1/col_<quality_calib>.json` 按组校准，现有刻本组 `keben`）（关着都不落盘）；旗 `cell_quality_low`（格）／`col_quality_low`（列，切错概率 ≥ `quality_col_flag` 0.15）（不算错）；拦截档 `quality_hold_cell`（0.9）、`quality_hold_col_n`／`quality_hold_col_min` 并进 `cells_foreign[].hold`。权重 `models/cellq_v1/model.pt` 与系数表进模型表（kind `cellq`），两个 sha 进 cut_gate 参数 dump；开着而缺 torch 或权重时起跑自检拒跑、运行时报错。离线扫描 `scripts/cellq_scan.py`（不跑 Step、不动指纹）。留一组交叉验证（正例＝dataset cut-errors 人钉切错列）：切错概率 ≥0.15 时全唐文四册 5601 列报 107 列、其中 94 列人钉过（召回 94/105；规则旗同召回要报 742 列），脉经 1／2 册报 51／70 列、对 43／43（召回 43/45、43/51；规则旗报 148／193 列）。
- PATCH（只改 eval 与文档，不动 Step 与指纹，产物不过期；CV2，CV0 定 11-30，v0.10.9 护栏汉书暴露）：切字 bench ①跑完缺 `row_segment`／`cell_shrink` 产物的页连同日志里头几条失败原因记进结果 `env.cut_missing`，`cut-rulers` 报 `metrics.missing`（没有切字产物的页），判 failed 归框架可信门；②iou 类加最低门槛：`cut-2e-frame` iou90 ≥0.6、`cut-2e-ink` iou90 ≥0.8（原来没门槛，iou 0.0 也判 ok）；③`cut-2e-denoise` 的 `speck_clean` 改读这册书的真实配置（`ctx.real_params`，原来不给 `--params` 一律当关着），脉经没有金标行、不再登记；④bench 登记表加「切字 bench 的参数来源盘点」。
- PATCH（新开关，缺省空＝不变；关着 row_segment 产物逐字节不变、已登记等价，各书不过期；CV2 Q2）：`row_segment.col_slots` 按「逐列字数表」定正文格数——脉经每列实刻 19–22 字、按册格数 20 切会劈字或两字并一格。表由 `scripts/ref_col_slots.py` 拿上一遍产物的识字候选与参校本逐页对位得出（只收纯正文、切满、两头钉住、只有一处增减且紧挨读不上格的列）；套表前图像复核（多一格须在读不上那格附近见到叠字高格，否则 `col_slots_rejected`），表的格数 DP 无解退回册格数（`col_slots_unfit`）。人裁逐列字数、钉子列优先于表。脉经第 2 册首跑包出表 16 列（整册 864 列），表涉及的 17 列人钉列列全对 0→8、0 列变坏；第 1 册金标页零翻转。
- PATCH（改缺省，缺省输出变）：切字八个开关改缺省开（CV2 切字开关盘点，六书按版式 A/B）——`cell_shrink.ink_trim`／`end_dash_row`／`long_rule_outer_only`／`tail_one_abs`／`ink_blob_empty`／`manual_ink_fit_foreign`、`row_segment.cut_repair`／`jiazhu_pair_check`。没写这些键的书 row_segment、cell_shrink 指纹变（判过期，出过 v0.1 的册只标过期不重跑）；书层写关（`false`）指纹与改前逐位相同。书层关：朱楓林集 `end_dash_row: false`、全唐文 `ink_trim: false`（不能写 null：params 里 null 是删键、回落缺省开）。
- PATCH（改产物，指纹变更：seal_detect 起过期——全唐文、脈經；CV1 #2309）：`seal_detect` frame 大印要求密度块贴页顶且近方（去全唐文／脈經误报框）；GM2 整册 A/B 七册只有脈經1 p0001 变
- PATCH（只改命令层与 eval，不动 Step；#2322 #2313 #2316 #2312）：管线某步这批页全失败退出 4（`--strict-pages` 有页失败即退）；bench 可信门（主指标没数、0 样本、缺样本过多判 failed）、识字 bench 按书真实配置跑、共用测试页集跑前核对
- PATCH（只改 bench 现跑，不动 Step，产物不变；CV1 #2317）：seal-box 现跑自动清空书级 `seal_detect.overrides`（护栏量的是算法本身，不被书级补丁带偏）
- PATCH（只加 doc；#2319 #2321）：第二至四步跨板块接口定稿

## [0.10.9] - 2026-11-30

> 发版说明（CV4 主持，CV0 定）：从 dev 整体切 rc，PATCH 线新规（开关改缺省照常发 PATCH）后的第一个缺省开合集。rc 头 3e277a81，GM2 manager 全套 3038 过 0 红；发版护栏 103 张 96 过、7 不过，均已归因、不挡发版（总表 ai-team `domain/GM/GM2/发版护栏/cv-v0.10.9-护栏总表.md`）。
> - **各书过期**：`cut_gate`（#2283、#2288、#2295）各书从 cut_gate 起判过期；`glyph_match`（#2285）、`seed_admit`（#2260）起过期。出过 v0.1 的册不重跑、只标过期。
> - **缺省开**：#2284 `seal_detect.unified`（实线大印不分大小，CV1；没写键的书不进指纹、不过期，史記／汉书已显式写 true）、#2285、#2260、#2253 `row_segment.blank_column_grid`、#2283／#2288／#2295。
> - **新增、缺省关**：#2262 `seed_admit.human_u_prefer`（需同开 `human_by_u`），缺省开另待 MINOR。
> - **#19049 殿本 read-3a-e2e novel 误放 1→13 不是产物变坏**：`scripts/eval_match_bench.py` 写死 kNN10／不限额，共识门槛却取 `GlyphMatchParams` 缺省，#2285 放宽共识后 bench 量的是没有书在跑的混搭。CV3 本机按殿本生产值（`--knn-k 15 --per-char 3 --per-char-top 10`）：novel 误放 1（过门）、same 错 18、same 精度 96.33（门 96.3）；殿本书层不用改。bench 修复（kNN 缺省跟 `GlyphMatchParams`）与基线按新口径重量随下一版。
> - **#19020 朱楓林集 cut-rulers R2 34/9126→37/9202**：#2253 空栏列出空格网，p113 的 5 列 DP 无解，多 76 格，预期变化。
> - 汉书切字 5 张护栏崩是书仓 `code/roster_segment.py` 旧签名与 cv 不配（非回归，v0.10.8 同崩）。
> - **各书升钉须写的旧值（#2285；CV0 12-01 补）**：#2285 把 `glyph_match` 的 `near_shape` 改缺省开（旧缺省关）、kNN／共识六键改新缺省（旧缺省 `knn_k` 10、`knn_per_char` 0、`knn_per_char_top` 0、`consensus_cov` 0.99、`consensus_margin` 0.03、`consensus_min_confirmed` 3；新缺省 15／3／10／0.95／0.05／1）。升钉不写旧值则 3a 产物会变。(a) 殿本（除册 02）、史記、全唐文：书层写 `glyph_match.near_shape: false`（写 false 不是 null，null＝删键、回落缺省开），各书自核书层有没有写；(b) 书层没写 kNN 和共识键的书（脉经、朱楓林集、漢書、北行、幼學）要保旧行为，另写上面六个旧值（`near_shape` 同样写 false）；(c) 殿本六键已在 `book_defaults`，不用补。写旧值指纹不变（算指纹时去键）；出过 v0.1 的册不重跑、只标过期。
> - 本版 rc 的 PR：#2229 #2247 #2250 #2251 #2252 #2253 #2255 #2256 #2257 #2258 #2259 #2260 #2262 #2263 #2264 #2265 #2267 #2269 #2270 #2273 #2274 #2276 #2278 #2279 #2280 #2282 #2283 #2284 #2285 #2286 #2288 #2289 #2290 #2291 #2292 #2294 #2295 #2296 #2297 #2298。
> - 顺延下一版：#2287（切字八项缺省开；全唐文升钉到含它的版本时书层写 `ink_trim: false`，**写 false 不是 null**——null＝删键、回落缺省开）、#2293 stain_fit（合前 ZM 先在殿本书层写 `stain_fit: false`）、#2303 cut_gate own_h、eval_match_bench 修复。

- PATCH（缺省开，用户 11-30 新缺省标准；CV1）：`seal_detect.unified`（统一检出实线大印，原 `big_seal`）缺省关→开。书层写 `unified: false` 可关，关着逐字节同旧版；没写键、写 false 的书不进参数指纹、不判过期，显式写 true 的书（史記、汉书）照旧进指纹。证据：殿本 7 册 1484 页逐页同旧版；史記 100 页翻 40（人核大印页，金标 12/40→40/40）；汉书金标印 3/7→7/7；全唐文、脈經金标页 0 翻转；朱楓林集、北行整册逐格 0 变化。#2284

- PATCH（缺省开、只少拒不多拒，随 cut_gate 本版已有的过期；CV2 11-30，QTW 报）：出口闸 `cut_too_inward` 的探针认双线版框（文武边）的细内线——探针切点之后紧跟一条窄墨脊（宽 ≤6% 列宽、峰 ≥0.05、脊后整列全空）就把探针挪到脊后再比（`cut_gate.cut_inward_inner_rule`，缺省 true、开着不进参数 dump；false＝旧行为）。全唐文 031–060 现包（cv 0.9.4）此项拒 154 列、抽 20 列真错 0，几乎全是贴版框的第 1 列右侧、第 9 列左侧（探针落在粗外框与细内线之间，实际切点在细内线里侧，算成靠里 30–40px）。四书 cut-bench 1183 列：旧拒 1（全唐文 053 p148c9，误报）→ 新拒 0，探针只在 4 列挪动、只会更靠里。
- PATCH（只改命令层，不动 Step 与指纹；CV3）：`MIN_MANAGER_VERSION["recheck"]` 0.3.1→0.7.44。manager 0.7.44 起 `guji recheck --glyph-diff`（`ops/glyph_diff.py`，任务库 job 也经它调）读 `shape_pair_rerank` 改 getattr（manager #1427）；配上本版删了该参数的 cv，旧 manager 会 AttributeError，版本不够就不认这条命令、提示更新。
- PATCH（删开关、参数指纹不变；CV3，CV0 同意）：删 `glyph_match.shape_pair_rerank`（强強/却卻/回囘/并幷 局部决胜；无书开过，11-30 重测史記 42、殿本 02、脉经 1 都 0 格变化）。老配置写 false 照读、写 true 报错；参数 dump 补固定 `shape_pair_rerank: false`，指纹与删前逐位相同（`tests/test_glyph_match_defaults_1130.py`）。glyph_rules 去掉该规则；`clustering.match` 里的实现暂留（动它会让 glyph_near、seed_admit 代码指纹变）。glyph_match.py 代码指纹随之变，与 #2285 同版发不另增过期。
- PATCH（改缺省，Sheldon 11-30「开关改缺省照常发 PATCH」；CV3）：`glyph_match` kNN 每字限额＋共识升档转成殿本／史記／全唐文三书的书级值（`knn_k` 10→15、`knn_per_char` 0→3、`knn_per_char_top` 0→10、`consensus_cov` 0.99→0.95、`consensus_margin` 0.03→0.05、`consensus_min_confirmed` 3→1），`near_shape` 缺省开。显式写旧缺省值的册参数指纹不变（`near_shape: false`／`knn_per_char: 0` 算指纹时去键，`tests/test_glyph_match_defaults_1130.py`）。影响：glyph_match.py 代码变、未登 code_equiv，各册 3a 起判过期（出过 v0.1 的册不重跑、只标过期）；三书 kNN／共识键值同前，只多 near_shape。A/B（`read-3a-vol`）：史記 42 关掉 kNN＋共识 same −171、首位对参校净 −144；脉经 1 加上 same 3067→6915，抽 36 格 1 错；near_shape 殿本 02／史記 42／脉经 1 只增 same、0 真错。ai-team `domain/CV/CV3/识字开关重测-2026-11-30/`。
- PATCH（只改 eval，不动产物、无开关；CV4，CV0 定 11-30）：decide-guards 加「按通道的放行抽查精度」——回归例新类别 `wrong_admit_audit`（放行则字须＝金标）、`audit_bad_char`（点错无正字：不放行或字≠错字），`guards_check.check` 出 `channel_audit`（每通道 抽到／放行对／放行错／已知例外／Wilson 95% 上限，**送审格单列「送审(未放行)」只报首选对率、不并入放行错率**），bench 指标 `audit_admit_n／audit_admit_wrong／audit_admit_wrong_known／audit_review_n／audit_review_top1_rate`，另写 `channel_audit.tsv`。起因：全唐文 031/046 抽查「review 通道错 9/20」实为送审格首选字不对（admit=false），不是放行错；真放行错 191 格 7（rare_ref 2、iron、coord_fallback、consensus_lib、vis_ruling、near_knn 各 1）。回归例 dataset `decide-bench/gate-cases/qtw-newvol-audit.jsonl`。
- PATCH（缺省开，Sheldon 11-30 定；用户 11-30 确认开关改缺省照常发 PATCH；CV2）：出口闸 `cut_gate` 加字框外来墨自检（`gates/cell_foreign.py`，`cut_gate.foreign_ink` 缺省 true）——读 `char_index` 紧框与原图，逐格量框里带进的外来墨，只加格级旗不拦（`row_segment_gate_manifest` 每列另有按格的 `cells_foreign`=[{slot, sub, char_id, bbox_page, nb, out, hl_rows, hits}]，只放过了任一阈值的格，空时不落盘）：`cell_foreign_ink`（邻字墨占框内墨 ≥ `foreign_nb_min` 0.1）、`cell_frame_ink`（版框／界行／污渍墨 ≥ `foreign_out_min` 0.03）、`cell_frame_line`（框上下沿压进穿出框两边的横线 ≥ `frame_line_rows` 3 行）。各书 cut_gate 产物（`row_segment_gate_manifest` 旗）起过期；写 `foreign_ink: false` 的书参数 dump 与旧版相同。2–5 ms/格。人审 186 张标定（史記 nb 17/25、全唐文 8/11 真带邻字；朱楓林集、脉经 out 各 6/10、朱 hl≥3 行 9/14），ai-team `domain/CV/A22/字框怀疑分-2026-11-30/`。
- PATCH（缺省开，CV0 11-30；随上一条同版）：cut_gate `foreign_hold_nb`（缺省 0.3）——字框外来墨高置信档，`cells_foreign[].hold`，定字收尾 char_decide 读它降回待审（doubt seg_defect，细分 bleed；char_decide 加可选上游 `row_segment_gate_manifest`，4c／4d／char_decide 指纹变）。
- PATCH（只改文档；CV4，CV0 定）：开关登记表 `group_flow_dissent_keep`／`_dissent_l1`／`_ref_pair`／`_ref_pair_coord` 四行标「降级待删」（殿本 01 全册带文意编码器 24,396 格 0 变，ai-team `domain/CV/A24/旧开关按组重测-2026-11-30/`）；先不删，下个 MINOR 清理开关时问用户。
- 新增（缺省关；code_equiv 已登（朱楓林集册1 15 页 char_decide 与 decide_gate 逐字节相同），指纹不变；CV4 11-30，CV0 定）：`seed_admit.human_u_prefer`（书级，需同开 `human_by_u`）——带 `anchor.u` 且字格身份账查得到现格的人裁，有框也按 u 绑、框作旁证（bindings 行记 `box_bound`／`box_iou`）；`human_by_u` 开着时按框绑到的格与 u 所指格不同记 `warn=rebound_u_mismatch`（只报不改），decide_gate 新增 G10 检测项（读本页绑定缓存；开着 human_by_u 的书才会多这个 flag）。缺省开（`human_by_u`、`human_u_prefer`）属 MINOR，随下个 MINOR，前提正式站已上线 web v0.2.50。#2262
- PATCH（缺省开，用户 11-30 确认开关改缺省照常发 PATCH；CV4）：seed_admit 两个只会少放的护栏转缺省开——`match_ref_diff_guard: true`（match_ref 库判 diff 不放）、`solo_ctx_veto: 0.5`（match_solo 系上下文第一名反对且概率≥0.5 不放）。显式写旧缺省（false／0）的册行为与指纹不变（同 11-25 口径，`_DUMP_DROP_HASH`）；没写的册 seed_admit 起过期，要重跑。A/B（decide-bench small／large，含文意编码器）：史記 03、全唐文 004、殿本 01、脉经 1 金标 0 翻转、放错字不变；全格对比殿本 01 全册 24,396 格 mrdg 只改 1 格通道、scv 0；全唐文 scv 改 1 格通道、脉经 scv 改 3 格通道、朱楓林集 37 页 scv 少放 1 格（畧）。清单 ai-team `domain/CV/A24/旧开关按组重测-2026-11-30/`。
- PATCH（缺省开，用户 11-30 确认开关改缺省照常发 PATCH；code_equiv 已登、未写键的书指纹不变；CV2，CV0 定）：`row_segment.blank_column_grid` 转缺省开。只在弹性 DP 无解的空栏列起作用；没写、写 false 的书参数哈希同前，不过期；书层显式写 true 的册（有空栏列要重切的）进哈希、照常过期。限制：已有 DP 无解列的旧产物不会自动过期（`guji seg check` 提示，manager #1403）；殿本 99 册 16516 页、史記 3 册、全唐文 3 册现行包无此类列

## [0.10.8] - 2026-11-30

- PATCH（不进步骤指纹；摘自 dev 的 patch 线，CV0 定）：按文意判的字组登记 `config/near_groups/wenyi.json`＋读口 `groups.wenyi`（manager_api 导出），让 manager v0.7.44 的 `--skip-groups` 生效。#2278
- 测试（无档位，不动产物）：`tests/test_bench_gold_vol_alias.py`（#2273 带进）不再写字面工作区名，改用 `ll.BOOK`／`layout.PREFIX` 取殿本 id，`test_suite_hygiene::test_no_paths_outside_this_repo` 转绿。
- PATCH：cell_shrink 加书级开关 `speck_clean`（字格背景污点去噪，只改 char_patch，缺省关，关时逐字节等价已登 code_equiv）；新 bench `cut-2e-denoise`（CV2）。 摘自 dev 的 patch 线（从 main v0.10.7 切，只摘 #2247 与 f40ba3a3；CV0 定）。

## [0.10.7] - 2026-11-30

- PATCH（只改评测，不进任何 Step 指纹；GM2 11-30，CV0 定）：bench 读金标时册名归一——新增 `BenchCtx.vol_of_gold`／`gold_rows`（`eval.bench.vol_mapper`：字面 > 册 yaml `aliases` > 册序数值），layout_legacy（page-type、bottom-border、unsupported-layout、page-geometry）、layout（layout、page-survey、seal-box）、cut_parts（cut-2e-frame／ink、cut-2b-band、cut-lattice）全部经它认册（rc 线没有 cut-2e-denoise）。殿本 vol01→01 改名后金标仍写 vol02，manager 给 vols=02，原来精确比 0 行、报「金标页都没有原图：[]」failed（#18723）。layout_legacy 一行点名册都没取到时报 `no_gold`（manager 护栏对有金标却 no_gold 照样按不过）。

- PATCH（patch 线，从 main v0.10.6 切、只摘 #2269 的 910cdb95＋d3909e9e；code_equiv 已登、指纹不变；CV3，CV0 定）：`groups.near_registry` 书配置 `glyph_near.groups.<组>.ref` 指的组登记表里没有时，改报 `UnknownGroupRef`（仍是 KeyError），写清书、书配置组、ref、登记表路径和改法；`check_methods`／`resolve`／`expand` 三处读口都查。起因 bench read-3b-near／read-3e-vis 在史記上因 bench.json 引用已移出的 `p:之矣` 而崩（数据已由 dataset #201 修）。

## [0.10.6] - 2026-11-30

- PATCH（测试）：`test_group_pages_picks_most_group_cells_deterministically` 补 `_pinned_pages`（#2257）；patch 线从 main v0.10.5 切，只摘 #2255、#2257、#2259、#2263、#2264，不摘 #2253、#2260（MINOR）。
- PATCH（缺省行为不变、code_equiv 已登、指纹不变；CV4 11-30，CV0 定）：新增 `open_guji_cv/cv_root.py::cv_root()`，环境变量 `GUJI_CV_ROOT` 指向 cv 仓根（含 config/、models/、fonts/）；没设时与旧写法同值（源码所在仓根）。58 个文件里各处 `Path(__file__)…parents[N]` 找仓根的写法改调它——服务器上 cv 以包装入、`__file__` 在 site-packages 时用环境变量根修「缺 config」，不再靠软链。模块级常量 import 时取值，变量要在进程启动前设。30 个 code_deps 模块与 glyph_stages 合算键逐一登 code_equiv（朱楓林集册1 15 页 13 步逐字节相同）。
- PATCH（code_equiv 已登、编码器可用时产物逐字节不变；CV4 11-30）：文意 L2 编码器取不到不再悄悄弃权——`ctx_l2` 缺编码器时 extra 记 `l2_unavailable`（CtxOnline 覆盖理由后仍保留，`evidence.group.solvers` 里查得到）；`GUJI_CV_L2_STRICT=1` 直接抛 `EncoderUnavailable`；decide／decide-groups 评测缺省开严格并出 `l2_unavailable`／`l2_ran` 指标（Guard：>0 退步，没配 L2 的书恒 0）。动了 `ctx_l2`、`groups.methods`：seed_admit／char_decide 指纹按登记换回，不过期。
- PATCH（缺省关、code_equiv 已登、指纹不变；CV4 11-30，MJ 看图后收窄）：`seed_admit.alt_slot_guard` 只拦错位从列头开始的列（备选列头多一格幻影格：23:10、14:7、23:6、24:3），列中段劈字／并字（75:3、69:5 备选读对）不拦；10:6、21:9 是表本身的问题，由修表解决。
- PATCH（缺省关、code_equiv 已登、指纹不变；CV4 11-30，CV2 报）：`seed_admit.alt_slot_guard`——备选列格号与主切法同一物理位置错位（按 y 配对、比 slot）的列不挑备选。脉经第 2 册 2:23:10、2:10:6 备选表顶格多一格／小注劈格，整列 id 错一格、match_ref 照放，39 格静默错放；书层先开。

## [0.10.5] - 2026-11-30

- PATCH（缺省关、code_equiv 已登、指纹不变；CV2 #2252）：`column_band.stroke_guard`（窄条像界行才抹，护无界行／点线界行书贴边字竖笔；脉经第 2 册填 0.35）、`row_segment.blank_column_grid`（空栏页弹性 DP 无解时出空格网，脉经第 1 册 p8）
- PATCH（patch 线，从 main v0.10.4 切、只摘 #2251、#2252；CV3）：3a 摘自证认册旧名。`match._cell_parts` 加可选 `amap`，`GlyphMatcher._same_cell_rows` 与 `CnnCandidates._real_index` 按册 yaml `aliases`（`core.volume_alias`）把库里挂旧名的刻例（`vol01:…`、`v2:bxgb:…`）认作改名后的同一册。修册改名后整册自证放行（殿本 01 用 g24 重跑 3a，24396 格里 12644 格命中本格自己）。没写 aliases 的书逐位不变，`clustering.match`、`clustering.cnn_candidates` 已登记 code_equiv，各步指纹不变。

## [0.10.4] - 2026-11-30

- PATCH（缺省空表、code_equiv 已登；CV4 #2241）：`seed_admit.group_flow_provisional_skip` 书级开关，按书关掉字组暂归一（史記填 `[sui]`）；非空进参数 dump／指纹
- PATCH（只改 eval；CV3/CV4 #2238 #2239 #2240）：decide-guards 回归例按书读（脉经 1「千放成干」）、known_exception 单列；cands bench 加书级金标 C 层（朱楓林集生僻字）
- PATCH（文档；#2242–#2246、#2244）：候选字开关与缺省说明、识字开关盘点；新行为缺省策略改为「效果一致缺省开，版式差异大挑样本测过缺省开，个别书书层关」（用户 11-30）
- PATCH（11-30，CV3，CV0 定；指纹不变：只改 `core/parallel.py` 登记表，不在任何 Step 的 code_deps 里，37 个 Step 的 code_hash 逐个同 dev）：`cell_traits`（3d）登记页级并行。漢書 01、史記 42 各 40 页串行／4 进程产物 sha 逐页相同；字块缓存冷时（要重生字块）40 页 1,720 s → 281 s。

## [0.10.3] - 2026-11-30

- PATCH（缺省关、code_equiv 已登、指纹不变；GUJI-778，#2233）：`align_ref` 补缺本接口 `use: fill`，缺字位按上下文找字

## [0.10.2] - 2026-11-30

- PATCH（ink_trim 开着才有的行为变化，缺省关、code_equiv 登记；CV2 11-30）：`cell_shrink.ink_trim` 加 `flat_ratio`（0.25）扁条字不收短边——贴墨后「一」高 16→12px 低于 `seg_box_check` frame_line 阈，朱楓林集 1 册 5 格被退回待审；收框后宽高改按收掉的像素减（原来用页上外接框差，斜列会把格算高、误触 tall）。整册扫 seg_box 新增：朱楓林集 5→0、史記 42 册 1→0、汉书 02 册 7→5（剩 3 格本就是坏切分、2 格「三人」小字对）。
- PATCH（只加 eval，不动 Step、无指纹变化；11-30，CV3）：新 bench `read-3a-vol`、`read-3d-vol`（`eval/benches/read_vol.py`，套 `@read-vol`）——识字整册体检，无金标、heavy、要 `--vol`：仿 `cut-vol` 冻结整册产物包进沙箱，只重跑 `glyph_match`／`cell_traits`（3d 体检强制 `enabled`），3a 报三档分布、same 与参校字不符率、与现役一致率，3d 报各键亮格率（列端／列中、放行／未放行）；逐格翻转清单。
- PATCH（缺省关、code_equiv 登记，指纹不变；CV2 11-30）：row_segment 字间判官两个扩展 `boundary_net_mixed`（带雙行小注列的正文段也重排）、`boundary_net_swap`（换格：去一条判官低分线、在高格里补一条，格数不变）；只在开了 `boundary_net` 的书生效。

## [0.10.1] - 2026-11-29

- PATCH（缺省关，code_equiv 登记）：cell_shrink 新开关 `end_frame_refit`——列首尾字框在原图上贴内框线重收（补回被 2a 削掉的字脚、收回压过线的外扩框、补列窗外的字头点），旗 `end_refit:*`。殿本 cut-2e-frame iou90 0.84→1.0（CV2，11-30）。另 `cut-2e-frame` bench 登记加脉经、殿本。
- MINOR（11-29，CV4；缺省关，指纹不变：cell_state／group_decision 的 steps 与 products.kinds 四个新哈希登 code_equiv，脉经 02 的 37 页两步 `code_equiv.py check` 逐字节同，char_decide 指纹模块没动）：第四步 4c `cell_state`／4d `group_decision` 支持**备选切法列**（row_segment `alt_cut`）：步参数 `alt_columns: bool=False`（只在开时进参数 dump）；开了就把 ctx 换成钉住全部备选列的 `AltView` 另算一遍探测，结果放产物的 `alt`（只含备选列条目、格 id 与主切法同号）＋`alt_ran`，空不落盘；`PageCellState`／`PageGroupDecision` 加 `pick_cols`／`with_alt`，`products/alt_view.ALT_OWN_KINDS` 登记这两种。此前备选列准入读的是主切法同号格的探测值与字组原料（印章／遮挡／切坏、字组入口，框不同的格读错）。脉经 02 的 37 页 A/B（开 read_3c＋三步 alt_columns 为底，再开 4c/4d alt）翻 2 格：6:7:12b「別」group_flow 放行（图是清楚的別）、16:11:1b「而」放行→待审（备选字块图是残笔，之前靠主切法同号格的原料放行）。`doc/4-定字/步骤与产物.md` 重生成。manager 全套：GM2 待跑。
- PATCH（11-30，CV2，Sheldon 经 CV0 定，缺省关）：`row_segment.jiazhu_pair_check`——雙行小注段里左右结构大字（两半通格高、中段无白带、笔画宽≥本列正文大字 0.81）摘出来按整格切（`jiazhu_split.whole_char_cells`）。脉经第 2 册整册主切改对 6 处、0 误判，定字待审不变。row_segment、row_boundaries、jiazhu_split 登 code_equiv（脉经 5 页逐字节同）。
- PATCH：`cell_shrink.ink_trim` 按字形条件浅修字框（框边孤立墨点不算字、边上没墨才收，缺省留 2px；只改 bbox_page），缺省关不进 dump，code_equiv 登记（史記 42、汉书 02/26 逐字节同）；`cut-2e-ink` 登记汉书。
- MINOR（11-30，CV4，Sheldon 经 CV0 定「修 4c 漏检被压格」；缺省关、指纹经 code_equiv 登记）：`seed_admit.occluded_seal_noise_off`（书级，缺省关、关时不进参数 dump，同步进 `cell_state` 的 SEED_FIELDS）：大印框内背景干净的格不再被放过、一律算遮挡。殿本 vol01 小标注集（dataset decide-bench/cell-state 0.2.0，Sheldon 11-29 标）人认「压」的格里机器判 occluded 47/52→52/52（漏的 5 格都是 p1 大印框内噪点密度 1.9–3.8），char_decide 翻转 0，放错字不变；vol01 里受影响的只有 p1 共 10 格。评测：`cell_state_metrics` 读 0.2.0 人标格（按页号＋原图框 IoU 绑格），新增 `c4_h_*` 分层指标。
- PATCH（11-30，CV2；缺省关，指纹不变：column_end／impl.keben.column／cell_shrink／clustering.extractor 四个新哈希登 code_equiv，朱楓林集 13–14 页、汉书 27 页逐字节同 dev）：朱楓林集列首尾字粘版框四个书级开关——2e `cell_shrink.frame_band_dense`、`frame_line_tail_all`，2c `column_end.e_fringe_max`、`b_margin`（只管列首）。朱楓林集 cut-2e-frame（cut-frame 0.5.0）0.810→0.921、切笔 5→0，好转 9、变坏 0（含旧金标错 4 格，dataset #173 已改）。`doc/2-切字/步骤与产物.md` 重生成。manager 全套：GM2 待跑。
- PATCH（只改 eval）：`eval/cut_ink.py` 派生 shrink-ink 金标右上坐标按产物口径 W−1−x（原 W−x，整体偏 1px；CV0 11-30 定，dataset shrink-ink 0.3.1 同步）。
- PATCH（11-30，来源三字段清理，用户定「`level` 以 `by` 身份为准」）：`events.level` 批次覆盖表 `LEVEL_BATCH_OVERRIDES`（SJ-settle-1127／SJ-circle-1127／SJ-lac-1129／SJ-pua-1129 四族 402 条改判 ai）、`is_ai_by`、`provenance()` 的 level=human 时 by 不得是 AI 名的校验、`GUJI_PROVENANCE_STRICT` 严格开关（缺省关，`~u`／`~r` 批次豁免）；`HUMAN_MODEL_BATCHES` 冻结；规范 §4.1 同步。不改产物、不改指纹。
- 补记（文档，不动代码；11-30，清理审计）：下面两条**非等价**行为改动 11-29 已随 **v0.10.0** 发出，当时 CHANGELOG 没记（v0.10.0 的 tag 说明只写了「指纹变更：…char_decide…」）。
  - MINOR 级影响（缺省行为变，`GUJI_PIN_LEVELS=0` 退回）：`feedback/lookup.py human_chars`「**人裁 > AI**」缺省开——同一格已有人裁字，之后写的 AI 钉不覆盖它，除非事件带 `payload.override_human=true`，或批次名在 `feedback/events.AI_OVERRIDE_BATCH_PREFIXES`（`confirm-recheck-`、`confirm-ya-`、`hc-fix-1104-redo`、`r65-diff`、`r18-misanchor-fix-`、`r16-104-8-fix`）或含 `-codepoint-unify-`。按中心库 11-29 实算 104 格「人裁后又被 AI 写成不同字」里 102 格属放行批次，会变的只有史記 `42:34:2:2`（闗变回關）。**没有在真册产物上验证。字形库路径（`seed_admit` 里 `hs or ht`）优先于 `human_chars`，不受这条约束。**
  - PATCH 级影响（`GUJI_VOIDS=0` 退回）：`human_chars` 跳过 `feedback/lists/u_void/*.jsonl` 里现在有效的作废事件（`bindings.voided_event_ids`；`u_unvoid` 撤销、`u_review` 不算）。实际多出来的作废约 172 条，其中 11 格这条作废件是该格唯一的钉，跳过后该格失去人裁字（回落到机器／待审，不会变成旧字）；用户 11-30 定「11 格就丢掉」。
  - 另：`manager_api` 登记 `cands_prereq_missing`（manager `land` 现算候选字前查 CNN 权重与全字表向量索引；旧 cv 没有这个名字时 manager 当缺环境、跳过）。
- PATCH（11-29，CV2；指纹不变：cell_shrink 新哈希登 code_equiv，脉经 2 册 7,13,44 页逐字节同）：`cell_shrink` 加 `manual_ink_fit_foreign`（缺省关、关时不进参数 dump）：开 `manual_ink_fit` 的书，人钉列框内的邻字残笔（框内部分不到三成的连通墨）也抹白、不撑墨框。脉经 2 册钉子 12 页 A/B：待审 92→90，无变坏。
- PATCH：`scripts/yolo_alt_cells.py` 备选表去空格（`drop_empty_cells`）、大字格界按连通体归属挪开（`snap_big_bounds`），`fix --only-empty-snap`；脉经第 2 册第四版表。只改脚本，不动 Step、无指纹变化。
- MINOR（11-29，CV3，CV0 批、CV4 对过接口；缺省关，指纹不变：cell_traits／glyph_near／glyph_candidate／glyph_analyzer 四个新哈希登 code_equiv，合成页逐字节同，真书包补跑待 CV0）：第三步 3b／3c／3d／收尾支持**备选切法列**（row_segment `alt_cut`）：各步参数 `alt_columns: bool=False`（只在开时进参数 dump），`PageNear`／`PageCand`／`PageTraits`／`PageFinal` 加 `alt_columns`（空不落盘）与 `with_alt`，格 id 与主切法同号同 id、字块走备选键；`products/alt_view` 的 `ALT_OWN_KINDS` 登记这四种，备选列读口有备选版就走 `with_alt`（没开的书仍原样）；收尾的备选版要前面各开着的步 `alt_columns` 都开，缺一整页不出备选版。起因：脉经 2 册备选格只有 3a，幾 读成 饑 没有 3c 候选可救。3e `glyph_vis` 暂无备选版。`doc/3-识字/步骤与产物.md` 重生成。manager 全套：GM2 待跑。

## [0.10.0] - 2026-11-29

- MINOR（11-29，CV2，用户定「写本共用切分代码放回 cv」，CV0 分派）：写本组共用切分实现 `impl/wenben`（原史記书仓 `code/` k28 六模块：roster_segment、roster_glyph、jiazhu_step、seal_ink、patch_clean、follow_ref_hooks），书配置／组配置写 `seg_impl: wenben` 打开，查找顺序书仓 `code/` ＞ 共用实现 ＞ 缺省；新参数 `row_segment.roster_title_anchor`（卷题锚点书名，空＝史記写法、不进 dump、组里禁写）。**指纹不变**：row_segment 登记 code_equiv；史記换用后 37 步 code_hash 逐位不变（MOVED），01 册 20 页 2d–2e 逐字节同；不写 seg_impl 的书不变。
- `follow_ref_variants` 新字体规则补反向：本格字是日本新字体（収）、参校本只到 mid 档（没开 `reference_trust`）也不照录（MJ 11-29 看图脉经 1 收 4 格刻本是 収）；high／very_high（史記 隠→隱）照旧。**指纹变更**：char_decide（seed_admit）、cell_state、group_decision 起过期（seed_admit_lanes 改；只有 mid＋faithful 的书输出变，现只有脉经）。
- MINOR（11-29，CV4，MJ 定方案 a，缺省关）：`follow_ref` 异体对路径加书级开关 `follow_ref_skip_simplified`：整理本字是本格字的简体（edges.tsv simp 边、≥2 来源，雖→虽）不照录，字留在 replace_form: lib 放的库形。缺省关、不进参数 dump；`seed_admit_lanes`／`seed_admit_params` 哈希变了，已 code_equiv 登记（脉经 1 16 页逐字节同）。脉经 2 A/B 13 格翻转全是简体换繁体（无→無、蛰→蟄、减→減、挛→攣、虽→雖）。
- MINOR（11-29，CV4，Sheldon／CV0 定缺省关）：字组复核加书级开关 `group_flow_review_img_need`（＋`_channels`、`_abstain`）：对位通道放行的形近组成员字要图像解法同意，否则降审 `group_flow_img_dissent`／`group_flow_img_missing`。缺省空＝关、不进参数 dump；动了 `groups/flow.py`、`seed_admit_groups.py`、`seed_admit_params.py`，seed_admit 指纹会变（需 GM2 全套、code_equiv 另证）。脉经 zy|01:24:11:13 千→干。
- seed_admit `follow_ref_variants`：参校字是日本新字体、本格是它的舊字形时不照录（新表 `config/dicts/jp_shinjitai.tsv`，取自 OpenCC JPVariants，Apache-2.0；CV0 11-29，MJ 看图脉经 𨵿→関 2 格不合刻本）。反向（本格新字体、参校本舊字形，如 収→收）照录。**指纹变更**：seed_admit 起过期（随 #2169 同一版）。脉经 1 A/B #18434 比 #18430：送审 29→29，只回退 1:13:5:17b、1:63:11:10a 两格 関→𨵿。
- PATCH（11-29，CV2；指纹不变：column_warp、column_end 新哈希登 code_equiv，史記 42 7 页逐字节同）：框型声明与切字剥线拆开。`column_warp` 加 `top_layers`、`column_end` 加 `strip_layers`（不填＝跟册 `frame_layers`，不进参数 dump）。史記声明 `frame_layers: {top: 2, bottom: 2}` 时 cut-bench 列全对 276→259；再写 `column_warp.top_layers: 1`＋`column_end.strip_layers: {top: 1, bottom: 1}` 回到 276、翻转 0、cell_shrink 40 页逐字节同（SJ 版面 bench 11-29：上框 2 层列上端下移约 24px、切首字横笔）。L0。
- PATCH（11-29，CV2；指纹不变：cell_shrink 新哈希登 code_equiv，史記 42 7 页逐字节同）：`cell_shrink` 加 `inner_frame_cross_stop`（缺省关、关时不进参数 dump）：开 `inner_frame_keep_cross` 的书，压线笔画只留到线的字侧沿，紧框外扩不越过内框线。汉书 30 页 cut-bench 只动 5 个列尾框（线底→线上沿）、2d 翻转 0；Sheldon 2e 审页判错的「罰」「軍」「師」框底收到线上沿。L0。
- PATCH（11-29，CV2，四期 P4；指纹不变：cut_gate 新哈希登 code_equiv，全唐文 053 7 页逐字节同）：出口闸 `cut_gate` 加三条书级漏检补判据 `tall_cell_ratio`／`jiazhu_lone`／`split_pair_ratio`，缺省关、关时不进参数 dump；开了只加旗不拦（新旗 `cell_tall`、`jiazhu_lone`、`cell_split_pair`）。全唐文 053 cut-gate：检出 0.457→0.771、误报 0.311 不变（好转 11、变坏 0）；殿本 vol01 只开 split_pair：0.643→0.786、变坏 1，只留开关。
- seed_admit 推法：`script: faithful` 的参校本在 **mid** 档也照录异体（`follow_ref_variants`），原来只有 high／very_high（Sheldon 11-29 定，MBJ 朱楓林集复核；CV0）。**指纹变更**：seed_admit 起过期（标 mid＋faithful 的书参数变，现只有脉经；出过 v0.1 不重跑）。脉经 1 A/B #18429／#18430：送审 29→29，放行字变 13 格，全是照参校本取码位的同字异体（凡→凢、収→收、陰→隂、會→㑹、𨵿→関、幅→愊〔愊愊，脉象〕），无语义改字。
- PATCH（11-29，CV2）：`scripts/yolo_alt_cells.py` 加 `drop_tail_fragment`：列尾越出版框下沿（row_segment 的 `border_bottom`）、高不到 0.6 倍字距（`period`）的格，框内墨不到 0.25 倍字距就丢，否则能并进上一格（≤1.3 倍）就并（CV4：脉经 02 25:5 第 21 格 3210–3289 伸出下沿 3264，尾部碎墨多出一格，整列判不如主切法）。`gen`、`fix` 都走；读产物改认 `GUJI_PRODUCTS_DIR`。只动脚本与测试，指纹不变。L0。
- PATCH（11-29，CV2，CV0 定）：`cut-2d` 列全对口径 v2——只比 y（x 单报 `x_iou_mean`），雙行小注半宽格按粗档（≤0.25 字高）算对；旧口径留作 `col_exact_strict`，`cut-gate` 真值仍按旧口径。史記 42 0.8774→0.8903。只动 eval，指纹不变。L0。
- PATCH（11-29，CV3，CV0 定）：`read-3b-near` 缺省口径改 `near_knn_pick=settle`（旧口径 `vote` 用 `--params` 取），三书基线重发；全唐文 046 组内误判 308→18，史記、殿本不变。前后数记 `doc/bench登记表.md`「口径变更」。只动 eval，指纹不变。L0。
- PATCH（11-29，CV3）：`read-3b-near` 加 bench 参数 `near_knn_pick`（`guji bench ab --params '{"near_knn_pick": "settle"}'`，缺省 `vote`＝原口径不变）：`settle` 照第四步判法拿 3a 前两字调 `near_knn_settle` 定档、skip 字组弃权，不再把 near_knn 只出量的格按票最高算判出。全唐文 046：组内误判 308→18（near_knn:_guard 297→7，判出 985 格准确率 99.29%），其余方法逐格不变。只动 eval 脚本，Step 与指纹不变。L0。
- PATCH（11-29，CV4；指纹不变：6 个模块新哈希登 code_equiv，史記 03 small、殿本 vol01 small／vol02＋vol04 large 的 char_decide 逐页逐字节同）：形近字组旧代码清理——删 `group_flow_ref_alias`（`FlowConfig.ref_alias`、`SeedAdmitParams` 字段、`group_decision` 别名折叠，全书无人配）与 `_human_unbound_pass` 之后不可达的 `human_unbound` 判断（lanes、shapes 各两处）；`groups/l2_panel.py` 挪到 `research/m7/ctx/`。判法与参数不动。
- PATCH（11-29，CV3，P4，CV0 派）：3e `glyph_vis` 加参数 `cand_cap: {组: k}`（缺省空＝不截、空时不进参数 dump）：触发组里有登记的组时，送模型的候选只取 3a 前 k 名，不并组字和 3b 方法给的字。冻结答案 ab（`read-3e-vis`，`--params '{"cand_cap": {"men": 5}}'`，答案读 dataset `vis3e/answers-men-top5.jsonl`）：殿本答对率 62→82%（同批 50 格），全唐文 80→78%，只建议殿本开。`eval_near.py --vis-params`、`read-3e-vis` 认 `--params`、冻结答案按格＋候选对上取。缺省参数产物不变，glyph_vis 登 code_equiv，37 步指纹不变。L0。
- PATCH（11-29，CV2）：cut bench（`cut-2d`／`cut-gate`）金标表加汉书 `988g89tszv` → dataset `char-segmentation/cut-bench/hanshu`（dataset #139，cut-bench 1.1.0：册 26、02 共 30 页，Sheldon 整列核 239 列、好 230、9 列 needs_fix 不计分；dev 3a8afab 列全对 96.2%）。只动 eval／文档，指纹不变。L0。
- PATCH（11-29，CV2，MJ／CV4 脉经第 2 册 25:4）：`scripts/yolo_alt_cells.py` 出表时小注两侧按本列小字中位高拆并（`fix_note_sides`：碎块并进邻格、过高格在白行处拆，有墨跨度护栏），加 `fix` 子命令给已有的表补做（不重跑 YOLO）。脉经第 2 册表 847 列改 84 列；32 页从切字跑到定字 A/B：待审 375→373、放行 7611→7617（变好 6:4、11:9、17:9、29:5、60:9，变坏 50:5、74:10、19:11）。只动 scripts／tests，指纹不变；表要各书重生成、换表才过期。L0。
- PATCH（11-29，CV2；指纹不变：cut_gate 新哈希登 code_equiv、新 code_dep `impl.keben.boundary_net` 经 SPLITS 合回，史記 42 7 页逐字节同）：出口闸 `cut_gate` 加写本书级旗档参数 `touching_min`／`improvable_min`／`short_cell_ratio`／`judge_net`（＋`judge_min`），缺省关、关时不进参数 dump、不调模型；开了只动旗不动拦（新旗 `cell_short`、`cut_judge_low`）。模型登记 boundary_net 的读者加 cut_gate。史記 42 cut-gate：精确 0.14→0.33、误报 0.86→0.22、检出 0.97→0.76。
- PATCH（11-29，CV3，CV0 批）：3b 方法的**临时校准表改名** `<去 .json>.calib.tmp.json`（模型目录里 `calib.tmp.json`）。cv ≤0.9.16 只读 `.calib.json` 且不认 `temporary`，会把临时表当正式表写进 `cands[].p`（11-29 中心库两书临时表因此撤下）；改名后旧 cv 读不到。新 cv：`near_methods._load_calib` 没有正式表时读临时表、一律标 temporary（收尾只出 p_tmp）；`_dir_fingerprint` 在临时表存在时把它算进文件模型指纹（目录模型本来就算全部文件）；rr_shape 改用 `_load_calib`；`eval_near.py --fit-calib` 写新名，`--calib-dir` 先找新名再找旧名。没有临时表的书读到的表、方法指纹逐字相同，37 步指纹不变（登 code_equiv）。L0。
- PATCH（11-29，CV3，bench P4）：3b／3e bench 不再认挂在旧格号上的人裁（`eval_near.drift_src`：unified.jsonl 的 `variant:*`、不带 `~q` 的 `central:*`，S12），这些格退回放行字。殿本 vol04 冻结的 3e 测试集 50 格里 18 格是这种（看图核过：图是 明／尚／間，人裁写 一／圖／自），`read-3e-vis` 殿本答对率 36→62（同一批 50 格、同一份冻结答案，挑格按 `pick` 不变）；`read-3b-near` 殿本 gong 77/78→79/80、men 60→63（都 0 错）；全唐文、史記不变。只动 scripts／eval／tests，指纹不变。L0。
- PATCH（11-28，CV3，Sheldon 定）：收尾 `oog_norm` 改**缺省开**（书级写 false 关）；缺省值不进参数 dump，没写它的书 params_hash 不变；`merge_cell` 的 `oog` 缺省也改开，`eval_near.py --final-rows` 缺省开（`--no-oog` 关），`read-final` 缺省开（`--arg oog=0` 关）。线上校准表都还没有 `in_rate`，所以当下产物逐字节不变（3b bench 9,614 格逐格同，登 code_equiv）；之后带 `in_rate` 的表推上去才生效，第四步读 p 时组内之和＜1。L0。
- MINOR（CV4 2026-11-28，Sheldon 当天定 4c／4d 缺省开，验收标准 S6「新小步缺省关」的例外）：**指纹变更：cell_state、group_decision、char_decide 起过期（Sheldon 11-28 定 4c/4d 缺省开）**。`cell_state.enabled`、`group_decision.enabled` 缺省改开，`char_decide` 的 `consumes` 加 `cell_state`、`group_decision`（必需上游，缺产物报错）；删收尾里只为「4c／4d 没跑」准备的内联现算（4c 六探测器现算、4d 字框宽高现算）与参数 `cell_state_read`；3b 看图判法本地兜底、放行格的字组复核入口保留。只重算第四步，结果应不变（史記 03 small、殿本 small／large 逐格相同，见 PR）。测试里 `tests/conftest.py` 自动补两份产物，`@pytest.mark.strict_4cd` 的测缺产物报错。
- PATCH（11-28，CV3）：`read-3a-e2e`、`read-3a-nearform`、`read-3a-sim` cost 改 light（执行机实跑各 4.5–6 分钟，在 10 分钟内，CV0 核）。只动 eval／文档，指纹不变。L0。
- PATCH（11-28，CV3）：修执行机上 `read-final` 跑崩（FileNotFoundError …/005-shiji-human/crops）：`BenchSpec` 加 `gold_extra`（除 gold 外要一并稀疏检出的测试集目录，manager 已认；与 CV2 待合的同一写法），`read-final`（加 glyph-near/bench3b）、`read-3d-traits`（加 char-candidates）、`@cands` 两个 bench 列上 char-clustering 三书人裁分片（004–007，char-candidates 的格图在里面）。不设 GUJI_DATASET_DIR、全新缓存复测 read-final 史記通过。只动 eval／tests，指纹不变。L0。
- PATCH（11-28，CV3）：`read-final` 缺省读测试集冻结的 3b 临时校准表 `glyph-near/bench3b/calib-tmp`（dataset #130，金标未标、属临时校准），执行机上 ECE(临时表) 也算得出；`--arg calib_dir=` 可盖、给空串不用。只动 eval／tests，指纹不变。L0。
- PATCH（11-28，CV3，P4）：收尾 `glyph_analyzer` 加书级参数 `oog_norm`（缺省关、关着不进参数 dump）：校准表带 `in_rate` 时组内 p 乘它、余下留给组外；`in_rate` 由 `scripts/eval_near.py --fit-calib` 拟合，按 3a 候选首位在不在组里分 `r_top`／`r_off`。本机 read-final（临时表）：开后整步 ECE 史記 0.209→0.006、全唐文 0.372→0.012，组内 ECE 0.002→0.006、0.016→0.021。关着时 3b bench 冻结册 9,614 格 FinalRec 与 dev 逐格相同，登 code_equiv，37 步指纹不变。read-final 加 `--arg oog=1`／`calib_dir=`。L0。
- PATCH（11-28，CV3，bench P2）：要字形库的三个识字 bench 接成原生：`read-3a-e2e`（match_bench 三书）、`read-3a-nearform`、`read-3a-sim`（全唐文），needs glyph_lib，库按分片最常见那册的册钉 glyph_pin 取，cost heavy；本机试跑：殿本 e2e 200 格、全唐文 nearform（对家误认 622）与 sim（cnn_qtw auroc 0.9964）跑通。只动 eval／tests，指纹不变。L0。
- PATCH（11-28，CV4，只动 `groups/catalog.py`、文档、`tests/`，不属任何 Step 的 `code_deps`，各书指纹逐位不变）：字组总表改读 `config/near_groups/registry.json`（成员、类型）与登记表 `v2.json` 的 handling（3b 看图方法、文意、宽高、action、门槛），不再读 `groups/registry.py`；各组卡标题下加生成的「登记表块」；README／方法论去掉「看图方法在第四步现算」等过时说法、类型只写 variant／near；`tests/test_groups_catalog.py` 守总表与卡块和真源一致。
- PATCH（11-28，CV3，4d 清理，CV4 提议）：3b 加 `flow_solver.<解法>`（ids、bars、yr_bars、ss_bars、rr_img）——第四步 group_flow 主数组里只看图的解法原样包成 3b 方法，evidence＝4d trail 那一行去掉 solver（不增不删），指纹用 `groups.flow_solver.solver_fingerprint`（与 CV4 读口共用）；登记表各组缺省 `handling.methods` 加上本组有的 `flow_solver.*`（重生 v2.json）。zy_strokes（要整理本对位字）、ry_shape（日曰不做字形）不搬。没书配它时产物不变，37 步指纹逐位不变（code_equiv＋SPLITS 登记）。L0。
- PATCH（11-28，CV0）：修页级并行卡死——fork 出的 worker 里 OpenMP 一律压到 1 线程（`engine._pin_threads`）。主进程暖机页已用 sklearn 自带 libgomp 跑过影子模型，子进程再开多线程 GOMP_parallel 会永远等（殿本 rough vol04 卡 2 小时，py-spy 见 TreePredictor.predict → GOMP_parallel、CPU 0%；4 核 jobs=2 时 n=2 才撞上）。BLAS 线程数不变，结果不变，只是影子模型在 worker 里单线程。
- PATCH（11-28，CV3，CV0 要求 S11 可复现）：`read-3e-vis` 答对率缺省读 dataset 冻结答案 `glyph-near/bench3b/vis3e/answers.jsonl`（格 id、img_sha、prompt_sha、候选都对上才认），`vis_root`＋`models` 只补冻结里没有的格；指标加「答案来自冻结／缓存」。三书 104 格全来自冻结，答对率 36／75／80 不变。只动 eval／tests，指纹不变。L0。
- PATCH（11-28，CV3，CV0 追问）：`scripts/eval_advset.py` 的 CNN 分每对只算一遍（cnn／cnn+fuse 两路共用，原来每对算三遍），全唐文 advset 1376 秒→60 秒，结果 JSON 逐字节相同；`read-3a-advset` 的 cost 改回 light。只动 scripts／eval，指纹不变。L0。
- PATCH（11-28，CV3，四大步验收 L7）：第三步 bench 加 `read-final`（识字收尾整步：待审卡回放未定格前 1／3／10、收尾 p 的 ECE 整步与组内分报）、`read-3d-traits`（3d 最小测试集：殿本列端尺子＋三书待审卡人裁非字格）、`read-3e-vis`（3e 缺省参数触发量＋最小测试集 50 格，不问模型、答案只读缓存）；`scripts/eval_near.py` 加 `--final-rows`、`--vis-rows`。识字各产物字段、参数补 `#:` 注释（说明覆盖 127／127、60／60，重生 `doc/3-识字/步骤与产物.md`）；注释不进 code_hash，37 步指纹逐位不变。L0。
- PATCH（只动 `eval/`、`tests/`，不属任何 Step 的 code_deps，各书指纹逐位不变；CV3 2026-11-28）：修 dev 上 `test_suite_hygiene::test_no_paths_outside_this_repo` 红（`tests/test_cands_bench.py` 出现工作区名 siku-zongmu，#2113 带入，我没跑全 hygiene）；`read-3c-cands`／`decide-4b-ctx` 殿本改认书 id `96mid1ogzk`（与 cut-2d、decide 一致；原先写成工作区名，`--book 96mid1ogzk` 会 no_gold）。
- PATCH（只动 `eval/`、`tests/`，不属任何 Step 的 code_deps，各书指纹逐位不变；CV3 2026-11-28）：`read-3c-cands`／`decide-4b-ctx` 吃 `--params`（`guji bench ab` 的 B 组）：topk／fam_top／fam_after（3c）、w／extra_min_sim／ctx_noise（4b），缺省＝产线值，不改任何缺省；结果里的融合权重按实际用的值记。
- PATCH（L0，只加行尾注释，37 个 Step code_hash 前后逐个一致；CV2 2026-11-28，验收标准 S3）：切字产物字段说明补齐——`products/kinds/{columns,gate,cells,chars,free_layout}.py` 123 个字段加注释，`free_to_cells` 两个参数加注释；2 切字 步骤与产物.md 参数 180／180、产物字段 215／215，1 版面产物字段顺带 115／115。
- PATCH（11-28，CV3，结构拆分 A5，CV4 审过）：字组数据（185 组）搬进 `config/near_groups/registry.json` 作人维护的真源，`groups/registry.py` 只留 id → FlowSpec 四张表、`load_groups()` 按 `order` 组装，对外名字与类型不变；`DATA_SHA` 核数据，`code_equiv` 登记合算，36 步指纹逐位不变；FlowSpec 成员字段 ⊆ 本组成员守卫（例外仅 `flow._EXTRA_SAME_WRITING`）。只支持检出安装。L0。
- PATCH（11-28，CV0，bench 框架，CV3 提议）：dataset `guards/*.yaml` 的按书护栏挪进 `eval/bench.py`（`dataset_guards`、`apply_dataset_guards`），`execute` 跑完自动判、只判一次，`benches/read.py` 留名字兼容；`BenchSpec.cost` 可按书写 `{书id: "heavy", "default": "light"}`，取用走 `cost_of(书)`（read-3a-advset 只全唐文算 heavy）。manager `guji bench list／guard` 需配合改用 `cost_of`。
- PATCH（11-28，CV3，bench 统一接口 P1 第二批）：`eval/benches/read.py` 加 `read-3a-pairs`（匹配判据操作点，三书 pairs-*）、`read-normalize`（归一化回归门）；老评测器 match_triplets、match_pairs、guard_ceiling、db_match、db_match_books 与 5b 研究集 rare_char、zero_shot、zero_shot_fusion、oov、degradation、struct_rerank、struct_heads 逐个试跑后登 deprecated（理由见 `guji bench list`）。`eval_match_pairs.py` 加 `--rows`。指纹不变。L0。

- PATCH（11-28，CV3，bench 统一接口 P1）：第三步识字 bench 接统一接口 `eval/benches/read.py`：`read-3a-advset`、`read-3a-damaged`、`read-3b-near`、`read-rare`、`read-rare-firstseen`（包现成 `scripts/eval_*.py`，护栏按 `bench`＋`ws` 读 dataset `guards/read.yaml`）；`eval_near.py`、`eval_oov.py` 加 `--rows`。不动 Step 代码，指纹不变。L0。
- PATCH（L0，指纹不变：只动 eval/bench.py，不属任何 Step 的 code_deps；GM2 2026-11-28，bench 统一接口 P1）：资源种类 `NEEDS` 加 `bench5b`（5b 评测集 `cache/glyph_bench`、`oov_bench`），由 guji-manager 取资源层按钉死 sha 从冻结包解（原 manager `eval/bench_bundle`）；CV3 把 oov／degradation／zero_shot 接成原生 bench 时写 `needs=("bench5b", …)`，路径在 `ctx.res["bench5b"]`。
- PATCH（只动 `eval/`、`scripts/`、`doc/`，不属任何 Step 的 code_deps，各书指纹逐位不变；CV3 2026-11-28）：候选字线接统一 bench 接口——新增原生 bench `read-3c-cands`（3c 甲层难格召回@1/10/30/50）与 `decide-4b-ctx`（4b 重排串联首位、融合增益、伤害率、补字），`guji bench run <id> --book <书>`；实现从 `scripts/eval_cands.py` 搬进 `eval/cands_bench.py`（脚本留作命令行壳，输出与旧版逐字节相同，`guji eval run @cands` 照用）；`doc/bench登记表.md` 3c／4b 两行填 bench id；`tests/test_cands_bench.py` 守打分口径。
- PATCH（L0，指纹不变：只动 eval/，不属任何 Step 的 code_deps；CV2 2026-11-28，bench 统一接口 P1）：切字各小步接进 `guji bench`——`eval/benches/cut_parts.py` 登记 `cut-gate`（出口闸检出／误报）、`cut-2e-frame`、`cut-2e-ink`（2e 紧框）、`cut-2b-band`（2b 字带抹墨，护栏 erase＝0）、`cut-rulers`（R1–R4 体检）；`cut_legacy.py` 把跑不起的旧集与 column-split 登记 deprecated；cut-2d 殿本书 id 改正为 96mid1ogzk，`cut.run_env` 抽出公用；`cut_bench.gate_metrics` 加逐列 `cols`；`eval/rulers.measure` 列级闸读不到 column_gate 时读 cut_gate（三链合一后 R1–R4 全是 None）。史記上各 bench 数与 11-28 基线逐项相同。
- PATCH（L0；CV0 11-28，CV2／CV4 审 bench 样板后）：`apply_guards` 翻转类护栏（`flip_*`）不带 `--against` 时记 `n/a`，不再显示 unverified；`compare` 跳过任一边带 `cmp_skip` 的样本，decide 的缺格带它（dyn 层切分变了的格不算变坏，由 missing_rate 管）。
- PATCH（L0，指纹逐位不变：新模块不属任何 Step 的 code_deps；CV0 2026-11-28，Sheldon 定「每个 benchmark 统一接口、命令接进 guji-manager」）：**benchmark 统一接口** `eval/bench.py`：登记项 `BenchSpec`（金标可写约定分片、书级或册级显式表；needs 资源种类；主指标、护栏、套名）、上下文 `BenchCtx`（manager 填资源路径）、结果 `BenchResult`（schema 1，status ok／regressed／skipped／no_gold，跑崩记 failed）、`execute`（run→score→`--against` 翻转清单→护栏）、`write_result`（result.json／items.jsonl／report.md）。两个样板 `eval/benches/cut.py`（`cut-2d`，包 `cut_bench` freeze／pipeline／score_dir，管线缺省 `guji_default`）、`eval/benches/decide.py`（`decide`，包 `decide_bench.run`，护栏放错字 0）。命令在 guji-manager `guji bench`。新测 `tests/test_bench_framework.py`。
- PATCH（L0，指纹逐位不变：新模块与登记文件不属任何 Step 的 code_deps；CV0 2026-11-28，四大步整改 X5／X7）：**配置键归层登记** `core/config_keys.py`：顶层键与 `<step>.<field>` 各登允许层、推荐层（组／书／册／运行），把 `book_config` 里分散的身份、实测、组禁写规矩一并登记，测试守着两边不打架；`sim_model`＋`pair_clf` 登为必须同层的一组。一期只提示不拦：`guji-cv book show` 新增「归层提示」一节（写在不推荐的层、配套键不同层），另给「同一键同一值写在 ≥ 90% 册里，可收进书或组」的收敛提示（`--json` 带 `layer_warnings`／`converge_hints`）。**cv `config/` 文件登记** `config/registry.yaml`：每个文件或目录一条，写来源（通用／来自书／应归组／历史／待查）、读它的代码、负责线、待办；守卫 `tests/test_config_registry.py` 保证 config/ 下没有没登的文件。新测 `tests/test_config_keys.py`。
- PATCH（L0，各书指纹逐位不变：不写 `groups:` 的书生效配置与合并前逐字节相同；改动只在 `core/book_config.py`，不属任何 Step 的 code_deps；CV0 2026-11-28，Sheldon 定加组层）：册配置加**组层**，生效顺序＝代码缺省 < 组 < 书（基础配置）< 册 < 运行覆盖。书在 `book_defaults.yaml` 写 `groups: {config: wyg@1, glyph: [wyg], corpus: […], model: […]}`（`groups:` 只许书层；配置组恰好一个；其余三系统只登记），组配置读中心库只读工作区 `group-<组>` 的 `config/group/v<版>.yaml`（`borrowed_root`，钉了而副本缺报错）。组里禁写身份、图源、实测先验、书身份与钉子、`references`、`codepoints`、`src_w`、`cos_iou_min`，以及 `params.*` 下的 `follow_ref`／`follow_ref_seen`／`pua_rules`／`page_pins`／`coord_title_formula`／`layout_prior`／`roster_ref_*`、`group_decision.handling.*.methods`。`book show --effective` 来源层显示「组 wyg@1」。给 manager 的读口：`book_config.effective_book_dict`（册）、新 `effective_defaults`（书级＝组∪基础配置）、`book_groups`（解析 `groups:`）。旧 cv（实测 0.7.98／0.7.112／0.7.115）读到 `groups:` 静默忽略，所以入组时书里与组同值的键要等升到含本条的 cv 再删。设计 `doc/design/配置组层.md`，新测 `tests/test_book_group_layer.py`。
- PATCH（L0，各书指纹逐位不变；CV0 2026-11-28，Sheldon 定「三链合成一条默认链」）：`keben_body_v2`、`keben_free`、`modern_body` 三条链并成唯一一条 `guji_default`（`pipelines/guji_default.yaml`），原来的三条链成了它的三个**版式** `layout: grid｜free｜print`，只换 1b–2b 槽位里的步骤。册配置新字段 `layout:`（不进指纹）；不写按旧 `pipeline:`、`seg_set:`、书仓 `code.yaml` 的 `base:`、`edition: modern` 推，缺省 grid（`core/seg_set.layout_of`）。三个旧 id 永久当别名（`guji pipeline keben_body_v2 …`、任务库旧单照跑），也可写 `guji_default@free`；`guji_default` 不带版式时按册推。`default_pipeline_id` 改返回 `guji_default@<版式>`，`Pipeline` 加 `layout`／`ref`，`list_pipelines` 每个版式列一条，run 记录与耗时统计加 `layout` 字段。步骤 id、产物、参数层都不动：`tests/test_guji_default.py` 核旧 id 与新引用加载出的步骤、参数、每步指纹自身部分逐位相同。设计 https://claude.ai/artifact/99ihHT9o84MSKtB59YDWMp ；自由版式接 2c 以后（free_to_cells）是第二期，交 CV2。
- PATCH（CV2，四大步验收 L4／L5／L10）：切字 benchmark 搬进 `eval/`（`cut_bench` freeze／run／score／gate、`cut_frame`、`cut_ink`）；`cut_bench gate` 量出口闸检出率、误报率；row_segment、cell_shrink 等 7 个切字 Step 显示名改 2a／2d／2e，只改 title、登 code_equiv，产物与指纹不变。
- PATCH（grid、print 各书 L0：所有已有步骤指纹逐位不变，脚本对 dev 核 grid／print／free 三种册配置每步 `_self_payload` 相同；自由版式幼學 L1：新增 2d′ 以后全部产物；CV2 2026-11-28，默认链第二期）：新步 `free_to_cells`（2d′ 自由版式转标准字格），`guji_default@free` 的 cells 槽改成 `cell_cut`→`free_to_cells`，recognition 槽改用骨架缺省（2e `cell_shrink` 至收尾）。它把 `free_columns`＋`free_cells` 换成标准 `cells`（大字、单行小注各一格位，双行小注右左两行第 i 字配成 a／b，读序照 free）、`column_image`（弯缝逐行平移拉直，与 `cell_cut` 同一套，取自拉正后的页）、`column_windows`（新可选字段 `free_map`，只在非空时落盘；`ColumnMapper.of` 见它走新 `FreeColumnMapper`，经 `layout_blocks.warp` 反算回原图）。套书 `zengguang_youxue` 新缺省 `impl/free/defaults.yaml` 关 `cell_shrink` 的 `frame_guard`／`inner_frame_cut`／`inner_frame_profile`／`seal_flag` 与 `char_decide.occluded_gate`（自由版式没有印章定位，退回的墨点密度判据把密排小注当印）。幼學 yxat 126 页实跑到 char_decide 全通，报告见 PR。文档 `doc/2-切字/自由版式转标准字格.md`；新测 `tests/test_free_to_cells.py`。

> 以下 2 段「未发版」是 0.7 时期遗留在旧版本段之间的，按原相对顺序原样保留在主文件。

## [未发版]

- PATCH：删死开关 `row_segment.grid_end_fit` 及 `fit_grid_end`（无书在用；关时逐字节不变，已登 code_equiv）。

- PATCH：`guji status` 过期原因分出「语料钉变了」（SJ v0.1 预检 11-16，A31）：读语料的步（glyph_match、rare_candidates、align_ref、context_decide、seed_admit 等 `CORPUS_STEPS`）只因册的 `corpus:` 改钉而过期时，原来报「代码或版本变了」，现在报「语料钉变了：corpus 6→8（代码未变）」；代码也变了报「代码或版本变了；语料钉也变了：…」。新条目在 manifest 记 `corpus_pin`／`corpus`（不进指纹）；老条目没记就拿 `self_hash` 逐个旧总号试。只改原因文案，过期判定、`code_ok` 不变（语料变化不算「只是代码变了」）；不改任何 Step 指纹。

## [未发版]

- PATCH：删死开关 `row_segment.grid_end_fit` 及 `fit_grid_end`（无书在用；关时逐字节不变，已登 code_equiv）。

- PATCH：Step3 行切分书级钩子 `row_hooks` 加 `jiazhu_pair_ok(patch, ink_threshold, forced)`（判一格是不是真并排两字；人指认小注格与段内格各查一次，判否就不拆），`jiazhu_heads` 多传 `ruler`（全唐文 k8 撤掉 row_boundaries／jiazhu_split 整文件 fork 用）。缺省 None 不调，殿本、史記产物和指纹不变；row_segment、row_boundaries、row_hooks 登 code_equiv，全唐文另登两项 SPLITS，各册 row_segment 指纹不变。
- PATCH：删没书开、关时不进参数 dump 的切分开关（A22 开关收敛 L0 批，A20 11-14 定）：`border_detect.merge_narrow_pair`、`border_detect_gate.pagetype_model`（含 path、fingerprint）、`column_gate.period_edge_fallback`、`row_segment.colgold_prior`／`colgold_fingerprint`、`row_segment.yolo_merge`（含 `yolo_*` 六个）及只在开着时走的代码。四个模块登 code_equiv（殿本 vol01 13 页逐字节同），各书产物不过期。册配置里还写着这些键的会被静默忽略（没有书写）。`pagetype_model` 包、`impl/keben/column_pair_merge`、`yolo_tool_infer` 模块留着（闸认旗、研究脚本还用，且在 code_deps 里）。关时也进 dump 的另一批（page_survey_block、hint_ignore_dash、narrow_reject、dash_blank 等）随统一重跑轮删。
