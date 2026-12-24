# Changelog 0.5.x（归档）

> 本文件是仓根 `CHANGELOG.md` 中 0.5.x 各版本段的原样归档（2026-12-07 按 MINOR 拆出，条目未改）；现行版本见仓根 [CHANGELOG.md](../../../CHANGELOG.md)。

## [0.5.32] - 2026-10-28

PATCH。含控制台拆成独立包 guji-console（C0–C3）、keben_free 第七轮、A24 码位组与字组送审若干（见下）。

- **控制台拆成独立包 `guji-console`**（Sheldon 10-28，设计 `doc/design/拆分-控制台独立成包与上网站.md`，C0–C3）：`open_guji_cv/console/` 连提交历史搬进 open-guji/guji-console，cv 里删掉；控制台只经门面 `open_guji_cv.console_api` 读 cv，消费事件、导金标、迁载体、漂移检查、跑评测改调命令行；写人裁事件的逻辑挪到 `review/event_write.py`（`guji cellvotes write` 也用它）；`guji gold drift` 加 `--json`。**要用控制台就另装**：`uv pip install -e ../guji-console`（同一个环境），装上后 `guji console` / `guji runs` 由它经入口点提供，参数不变；`.[console]` extra 留成空的。37 个控制台测试文件（253 条）随包搬走。不动任何 Step 的 `code_hash`（L0）。PATCH。
- 自由版式 `keben_free` 第七轮切字（Sheldon 10-28「先实现十几页」「考虑识别软件辅助」）：新可选步 `line_ocr`（逐列送 PaddleOCR 读文本行，产物 `free_ocr_lines`）；`cell_cut` 1.4 有识别行时按行定区（大字行／并排小注行）、按读出的字数切，漏掉的段落与没有识别行的列走规则；混排栏（认出了大字、但大字行不到一半）按字形认大字（`segment_mixed`）。`.[cpu]`／`.[gpu]` 的 paddleocr 下限提到 3.2。只有 keben_free 管线用（yxat 一册）。
- 倚𠋣 麓𪋤 邃𮟏 冥㝠𡨋 隱隠𨼆 码位组（A24 第 1 轮，sheldon 10-28 定 倚/麓/邃/㝠/隠）：新 cp_yi3 cp_lu4 cp_sui4 cp_yin3b，cp_ming2 成员加 𡨋 并改给 㝠；撤 yin 刻形组（隱𨼆 刻形差别暂不拆）。99 册回放补放 112 格看图 0 错。
- 按刻形拆判的异体对组（shang ba sang xian yin … 共 31 个）与 dian 开 `ref_top_enter`（A24 压低组外异体对送审第 1 轮，10-28）：库首位与整理本同在组里就进，分差内的组外字不再挡入口；给字仍由整字 HOG 判。vol01–99 回放新进 100 格，逐格看图 0 错。只动 `registry`。
- 字块图像＋文意 L4（A24 第 2 轮，2026-11-01，门辶于千子干）：新 `groups/vis_llm`、`FlowSpec.vis`（zy yz men wj guanm chuo yh xuan 开）、`seed_admit.group_flow_vis`（缺省开；用 group_flow_llm_model，没密钥不问）。字组流程没放成或要降审的格，把原图字块连同前后文问一次大模型；高置信、是组员且有证人（整理本／坐标对位、文意 L3／L1、字形 ids）同字才放或不降审，整理本在组里说了另一字时不越过。`group_flow_llm_groups` 缺省加 yz wj yh。殿本 vol20–99 的 276 格回放送审 276→173，逐格看图 0 明确错；留出 360 已放行格 high 307 格同放行字，不同的 4 格里 3 个是 間／閒。`seed_admit` 与 flow 代码变，开 `group_flow` 的册判过期。PATCH。
- 第 1 轮压低字组送审（A24，2026-10-28）：men／chuo 加文意第二路（`FlowSpec.lift_ref_missing_ctx`，整理本与坐标对位都缺时 ctx 给字可补放，有参照不越过）并新增 `config/groups/{men,chuo}/{prompt.md,rules.yaml}`；`seed_admit.group_flow_llm_groups` 缺省加 zy xz rr guan men chuo。vol07–99 离线回放九组送审 815→约 391。`seed_admit` 与 flow 代码变，开 `group_flow` 的册判过期。PATCH。
## [0.5.31] - 2026-10-28

PATCH。含遮挡卡 seed_admit 1.25/1.26（异体优先于印章、印框内背景干净格不算遮挡）、align_ref 2.3、row_segment 1.40/1.41、border_detect 1.12 弯列、字组暂归一与码位组、keben_free 第二至四轮等（见下）。

- 修 #731 的 `cp_shu4`（述𫐠）与 `chuo`（辶族）共用「述」却没互相声明 `overlaps`，`test_members_of_different_groups_do_not_overlap` 挂；补上互相声明、重生成字组总表。PATCH。
- 规则 A 坐标对位那支放宽 `near_form`（A24「复盘形近护栏 N 类」，10-28）：整理本字（坐标对位字）在库里刻例 ≤2、BMP 字、不在册 `codepoints` 里、5-b 首位逐字等于它、库候选里没有 cov ≥0.96 的对手（cov ≥0.80 的候选也不是它的异体）时，`near_form` 疑问不再拦 `rare_ref`（库前三名里的形近字只是最像的邻居，不是真对手）。`never_match`／`conflict` 护栏与其余硬疑问照拦。开关 `seed_admit.rare_ref_nf`（缺省开，`rare_ref_nf_max_n`／`rare_ref_nf_cov` 调门槛），放行格 `evidence.rare_ref.near_form_relaxed`。依据：5,980 条人裁金标上符合条件的坐标对位格 83 格 0 错；95 册 N 类 536 格所在页真回放（seed_admit 重跑）新放行 59 格，逐格看图无错放。`seed_admit` 的 `code_hash` 变，各册 `seed_admit` 及下游判过期。PATCH。
- 字组 `cek` 策䇿（码位组，暂归一到 䇿，登记 `PROVISIONAL`）：策→䇿 是 sheldon 10-26 定的暂归一，但库里 策／䇿 cov 并列（< same 档 0.996）、文意 margin≈0，整理本字归一成 䇿 又不在任何字组，全册 244 格送审（分类 V）。册配置 `group_flow` 加 `cek` 后库首位与整理本同在组里就放行，字落 䇿。只动 `groups/registry.py`，不动 Step。MINOR。
- 36 个 `cp_*` 码位组（A24 压低组外异体对送审第 1 轮，10-28）：sheldon 在 `config/codepoints.yaml` 早定了用哪个字（寄𭔃 急𢚩 耶𫆀 尋㝷 黎𥠖 寶寳 泰㤗 步歩 …）、但没建码位组的异体对，流水线见「库首位与整理本是异体对」一律送审。加 `CODEPOINT_GROUPS`／`PROVISIONAL` 各 36 行，各册 `group_flow` 加了才生效；vol01–99 main 包回放补放 268 格，逐格看图 0 错。只动 `registry`，不动 Step。
- 自由版式 `keben_free` 第六轮（Sheldon 审 yxat p13、p15「要保持均匀」）：`column_trace` 1.8 接断口的竖线图只用来认界栏、排网格用原图；认界栏量拟成的中线踩线（不量弯路），无界栏的密排正文不再被认成有界栏；劈墨罚 3→2。只有 keben_free 管线用（yxat 一册）。
- 自由版式 `keben_free` 第五轮（Sheldon 审 yxat 9–42 页）：`column_trace` 1.7 界栏逐条顺着竖线像素找（各条斜得不一样也跟得上），按界栏切只躲压线的字；劈开墨块的罚 1→3。`block_detect` 1.9 细框线不再往里找内框、版心线让 4→1px。只有 keben_free 管线用（yxat 一册）。
- 标 main 之后的插件钩子：`guji products pack promote`／`pack push --main` 标完 main，调入口点组 `guji.post_promote` 的函数 `(book, label, ws)`；manager 用它自动重出线上待审单（取代 2 小时轮询定时任务）。不动 Step。PATCH。
- 自由版式 `keben_free` 第四轮（Sheldon 审 yxat 9–40 页）：`block_detect` 1.8 双线框取细内框、框线改折线、人标分栏线一起拉成水平（分段 Coons）；`column_trace` 1.6 认虚线界栏、有界栏的块切线顺着界栏走，走缝离字留空（笔画旁 4px 有代价、小墨点便宜），变缝幅度 0.08→0.15 列距。只有 keben_free 管线用（yxat 一册）。
- 自由版式 `keben_free` 第三轮（Sheldon 审 yxat 17–36 页）：`block_detect` 1.7 按框线把页面拉正（框四边量内沿拟二次曲线、Coons 曲面片映成矩形，产物加 `warp`，三种产物坐标都在拉正后的图上），同一条线的重叠段也连起来；`column_trace` 1.5 列宽罚 1→4（空缝之间按均匀挑）；`cell_cut` 1.3 在拉正后的图上切。只有 keben_free 管线用（yxat 一册）。
- 自由版式 `keben_free` 往下自审 yxat 17–36 页：`block_detect` 1.6 框线吸到框线墨带内沿（粗框线、双线框不再吃掉贴框的标题列），块边离内沿 12→2px；首尾相接的断线段连成一条再找框（弯框线认不出时不再退到纸边）。只有 keben_free 管线用（yxat 一册）。
- `border_detect` 1.12：三段折线拟合加一道验收——拟出的折线沿线 ±12px 的墨密度比直线高出 0.08 以上就判折点被字的竖笔勾走，这条线退回直线（单边判：真弯页上是直线压字，不受影响）。新图源（siku-qiefen-v2）界行淡而断，整页 w80 中位 40+ 全进折线，A31 整列待审清单里 vol70 p77、vol59 p58、vol24 p67、vol40 p34 九条线中段齐刷刷平移 45–88px 压进字里，整列认字错。vol70／vol59 全册 Step1–3 对比：变 17 页，看图全是改好或持平（列格位不变、只是格框回到字上），vol59 p1 版心列底多一个空格。`border_detect` 的 `code_hash` 变，下游判过期。PATCH。
- 自由版式 `keben_free` 第二轮（Sheldon 审 yxat 9–16 页）：`block_detect` 1.5 上下两块在分隔线处相接（`split_pad` 0）；`cell_cut` 1.2 列上下两端的长横墨不当字；`column_trace` 1.4 正文网格切线先数劈开几个墨块、再取空白正中，列宽放宽到 0.6–1.5、罚 4→1，竖线贯穿块高 80% 才当界行（撤第一轮的 σ 抹平）。只有 keben_free 管线用（yxat 一册）。
- 拆分 M4（10-27）：`scripts/rerun_prep.sh`、`guji_jobs start` 开工时检测本会话有没有装 guji-manager，没装就提示装法（私有仓，快照里没有）；只提示不拦。不动 Step。PATCH。
- 自由版式 `keben_free` 找列（Sheldon 审 yxat 9–16 页）：`column_trace` 1.3 等宽网格两端贴块边（版框内沿、版心线，不留窄条）、切线代价按 0.12 列距抹平（切在列间空白正中，不落进小注两行间）；人标 `align`（`block_detect` 1.4 记进 `BlockRec.align`）同组的块共用一套列线。只有 keben_free 管线用（yxat 一册）。
- 同义字组暂归一兜底（sheldon 10-27，A24）：同义组方法拆不开写法、与整理本说法不一而本要留人审／降审的格，库形与整理本（复核时已放行字）都认是这个字，就放成这组最常见的字形，`evidence.group.decision` 记 `provisional`，可筛出来再拆（`groups.flow.is_provisional`、`registry.PROVISIONAL`；开关 `seed_admit.group_flow_provisional` 缺省开）。不同义组不兜底，组里意思不同的字（識）、陪衬不算同一个字。vol07–99 离线回放：同义组送审 676→212，兜底 464 格看图字都认对。`guji groups status` 加「暂归一兜底」列；建模板脚本剔除兜底格。`seed_admit` 参数与 `code_hash` 变，开 `group_flow` 的册判过期。PATCH。
- 拆分 M4 地基（10-27）：`guji` 支持插件命令——入口点组 `guji.commands`（装了 guji-manager 即并入它的子命令；本仓自带同名命令优先）。只改 `cli_v2`，不动 Step，19 步 `code_hash` 不变。PATCH。
- 拆分 M3b（10-27）：`clustering.seeding` 去掉对 `datastore.packs` 的 import（LM 缓存取法改走 `core.derived`，`guji` 入口注册）。`seed_admit` 的 `code_hash` 会变，已登记代码等价（`core/code_equiv.py`）：vol04 40 页逐字节相同，指纹仍与改前一致，产物不过期。pipeline→manager 反向依赖剩 5 条。PATCH。
- 拆分 M3a（10-27）：pipeline 一侧对 manager 一侧的反向依赖由 12 条清到 6 条。`discover_workspaces` 搬进 `core/workspace`；`parse_cells_spec` 搬进 `core/book`；`is_exp_branch` 搬进 `core/workspace`；`PULL_MARK` 归 `ProductStore`；派生缓存取法抽成 `core/derived`（本机 `GUJI_DERIVED_DIR` 优先，其次入口注册的取法），`font_pack.push_packs` 挪到 `ops/derived_push`。行为不变，19 步 `code_hash` 与 dev 逐一相同。PATCH。
- 自由版式 `keben_free` 加「有界栏但不规律的正文」（人标块 `ruled: true`，yxat 99–102 下栏；#712 起初叫 `kind: table`，已改名）：`column_trace` 1.2 这类块列数不给死、列宽放宽到 0.5–1.2 倍列距，每列按横界栏记 `breaks`；`cell_cut` 1.1 在横界栏处断开切字、界栏的墨不当字，`free_cells` 加 `rule_seg`。只有 keben_free 管线用（yxat 一册），其他块逐字节不变。
- `align_ref` 坐标对位不再因「孤立弱冲突」整列退回（A31 vol15 p50 列 7／9：整列 24 格成 □，正确的「有」「程」恰是坐标字）。同列现役 equal 与坐标字不合处只有一格、现役 equal 段长 ≤2、坐标字非空、不是邻格错位、同列至少 5 格 equal 全同时，列照用；冲突格仍记进 `coord_conflict_ids`，`seed_admit` 照旧不放它的 match_ref。vol03／14／15 全册回放：新保留 6 列（vol03 2、vol15 4），vol14 不变，原先退回的错位列仍退回。`align_ref.py` 的 `code_hash` 变，各册 `align_ref` 及下游判过期。PATCH。

## [0.5.30] - 2026-10-27

PATCH（GUJI-748 换图源后漏切的抬头字，#706）。**从 v0.5.29（main）加 #706 切出，不含 dev 上的 #701 align_ref、#702 cell_shrink 1.21**：51–99 册正在用 v0.5.28 整册重跑，本版 22 步 `code_hash` 与 v0.5.29 逐一相同（实算；#706 改的 `border_detect`、`row_segment` 已登记代码等价），不让它们过期；#701 #702 随下一版发。

- 人裁逐列抬头覆盖（#706）：中心库 `char-segmentation/head-raise-columns` 的 active 裁决 `{raised: yes|no, n_raised}` 现在有步骤读了。`border_detect` 给 Step1 漏认抬头框的列补框（同页有抬头框取同高，没有按一格高；判 no 的去掉认错的框），`row_segment` 该列抬头级数听裁决、表和闸不再改（line_index 列旗 `head_raise_verdict`）。裁决不进指纹，写裁决 → `guji db sync` → `--from border_detect --pages …` 重跑该页生效（runbook 整理一册书）。没有裁决的页逐字节不变（border_detect vol23 172 页、row_segment vol23 46 页），登记 `code_equiv`。PATCH。

## [0.5.29] - 2026-10-27

PATCH（GUJI-748 换图源后旧格号数据，#703）。**从 v0.5.28（main）加 #703 切出，不含 dev 上的 #701 align_ref、#702 cell_shrink 1.21**：51–99 册正在用 v0.5.28 整册重跑，本版 22 步 `code_hash` 与 v0.5.28 逐一相同（实算），不让它们过期；#701 #702 随下一版发。

- 换图源后旧格号数据的三处读口（GUJI-748，殿本 siku-qiefen-v2 页号重编）：① 换单门 `republish.votes_gate` 认出换源前出的旧单（单子的 `source_rev`／`--old-source-rev`，老单按 `routed_as_of` 早于 2026-10-26），旧格号的票经 ~q 迁移事件的 `migrated_from` 或格级对照表（push／issue 新参数 `--cells`）对到新格再看落没落，对不上的（表里没有／删／IoU 低）列为「无法对位」、写 `旧单票无法对位.tsv`、不拦；`pending_list.py` 出单起记 `source_rev`。② 看图结论：换源前的（锚里没有 rev）本来就不采信，补回归测试；`guji events import-vision` 加 `--source-rev`，换过源的册不给就整批报错（不再抛异常），不自动按产物盖 rev。③ `guji gold rebuild`：换源前事件照旧不重放、输出加 `dropped_by_source_rev`；新页表事件落到与 stale 旧条目同号的格时另立新条目，不拿旧条目的 expected／input／source_events 打底（金标 `Anchor` 加可选 `source_rev`）。都不在任何 `code_deps`，各步 `code_hash` 不变。PATCH。

## [0.5.28] - 2026-10-27

PATCH（GUJI-748 换图源：#693 Step1 push_bottom_to_bar 右界越界整页失败修复、#696 导出裁出图框；另含 keben_free 自由版式 #686 #692 #694，缺省关）。

- `scripts/export_guji_format.py` 导出时把略出图边的字框／格框裁到图内（殿本 vol59 p58 贴边一格外沿出图 47px，「字框出图」检查不过，republish 整册出单被拦）；整个在图外的不动、照旧报。不在任何 `code_deps`。PATCH。
- 换源新图两处修补（GUJI-748）：① Step1 `push_bottom_to_bar` 右界截到图内（vol23 p10、vol37 p74 右界线外推出图，`IndexError` 整页失败）；只在原先越界报错的页上生效，`border_geometry` 登记代码等价（vol20 新图 94 页逐字节相同），各步 `code_hash` 不变。② 引擎：上游某页最近一次跑失败时，盘上那份是更早一轮的旧产物，原先下游照样读它接着跑（vol23 p10 新图拿旧图版框切出 74 格），现在按缺失处理、下游判 blocked；`core/engine.py` 不进指纹。PATCH。

## [0.5.27] - 2026-10-26

PATCH（GUJI-748 换图源缺格页：#683 Step1 网格模式按界行反推版框 `grid_lattice_fallback`；另含 #682 印章页切分（Step1 列距救援、印章定位 1.3）、#686 自由版式管线 keben_free（新三步，独立管线、不影响 keben_body_v2）、#679 #684 #685 #687 字组规则、拆分 M0–M2 #677 #678 #680、#674 PDF 源件、#681 任务库连库断线重排）。相对 v0.5.26，`border_detect`、`row_segment`、`cell_shrink`、`seal_detect`、`seed_admit` 五步 `code_hash` 变（合前实算），新增 `block_detect`、`column_trace`、`cell_cut`；其余步不变。字组文件变了：换用本版重跑的册要按 CorpusDrift 出全局层新底库、改钉 `corpus`。rc 上全量测试：失败 32 条与 v0.5.26 上逐条相同（本机环境类，无新增）。

- Step1 网格模式按界行反推版框（GUJI-748，殿本换源 vol12 p139）：`border_detect` 加参数 `grid_lattice_fallback`（缺省关，不进参数 dump，只管 `column_grid_pages` 点名页）。版框那条线不在候选池里（右版框贴图边被边窗里的界行顶掉、左边带进邻叶版心）时，网格模式原先选不出版框对、退回截断，与自由模式逐条相同只出 8 列；开了改按已探到的细界行拟等距网格、在图内框出 `expected_cols` 列再逐槽验线（`peak_line_search.lattice_frame_pair`，窗口并列就不猜）。p139 开后 9 列各 21 格、159 字、三道闸都过。缺省产物逐字节不变，`steps.border_detect`、`border_geometry`、`peak_line_search` 登记代码等价。
- 拆分 M2（10-27）：`guji pipeline` 开跑前备输入（钉版字形库、Step5-b 模板索引）和整册跑完自动存包的代码从 `cli_v2` 挪进 `ops/prep.py`；`guji pipeline` 加 `--no-prep`，缺省行为不变。不在任何 `code_deps`，19 步 `code_hash` 不变。PATCH。
- 拆分 M1（10-27）：新 `open_guji_cv/api.py`（pipeline 公开面，只转发）、`core/contract.py`（`CONTRACT_VERSION=1`）、`doc/参考/契约.md`；`guji version [--json]`；manifest 条目加可选字段 `contract_version`、`manager_version`（不进指纹，老条目为 None）。19 步 `code_hash` 合前实算与 dev 逐一相同。PATCH。
- 拆分 M0（10-27）：`tests/test_architecture.py` 给每个包标 pipeline／manager 一侧，新增守卫「pipeline 不许 import manager」（存量 12 条登记）。只改测试与文档，PATCH。
- 设计文档 `doc/design/拆分-pipeline与manager.md`（10-27）：把 cv 拆成 pipeline 本体和 pipeline manager 的边界、契约与分步迁移方案。只加文档，不动代码，PATCH。
- 新开一部书（《增廣幼學須知鰲頭雜字大全》哈佛本，10-26）：`guji source commons` 收 PDF 源件（`pdfimages` 原样抽每页嵌入图，不重压）；`--splits auto` 与新子命令 `guji source spreads <源件>` 对开图按书脊折痕自动出拆页表（天头地脚里找折痕，附核对图）；新 `guji db init -w <工作区>`：中心库里还没有的工作区，把册 yaml 等挪进数据目录、记 rev 0，之后 `guji db push` 整批进库（原先新工作区没法进库）。不动 Step。

## [0.5.26] - 2026-10-26

PATCH（GUJI-748 换图源：#664 source pull 删页表外残留原图、#666 prep 删页表外旧页产物、#670 抬头框探测按图尺度缩放 `head_raise_scale`；另含 #661 印章遮挡格放行、#665 #667 #668 #669 字组规则）。`seed_admit`、`align_ref` 的 `code_hash` 变（#661）；Step1 等价登记，产物不因 #670 过期。

- Step1 抬头框探测按图尺度缩放（GUJI-748）：`border_detect` 加参数 `head_raise_scale`（缺省 1.0，不进参数 dump），把 `border_geometry` 里 HR_* 长度常数（旧图上量的绝对像素）按册缩放比换算。殿本换 siku-qiefen-v2（约 0.70 倍）后粗外框半高宽落进细线／粗条两档之间、内框离主上边框够不上 `HR_DIST_MIN`，抬头框整片认不出（vol07 新 p43 五列抬头全丢）。换源的册在 yaml 写 `params: {border_detect: {head_raise_scale: <缩放比>}}`（与 `bottom_gap` 同一个比）。缺省值产物逐字节不变，`border_geometry`、`steps.border_detect` 登记代码等价。
- `scripts/rerun_prep.sh`（GUJI-748）：钉了页表版的册，产物目录里页表外的旧页产物（`p<页号>*`）一并删掉。worker 上留着旧图源多出的页（vol53 旧 183 页、新 182 页）会被 Step3 配页当正文页读而停在 183.png。
- `guji source pull`（GUJI-748）：钉了页表版（`source_rev`）的册，原图目录里页表外的 `<页号>.png` 是旧图源残留，拉完删掉（vol04 新页表 218 页，worker 上残留旧 219–221.png 被当正文跑）。`scripts/rerun_prep.sh` 同步加这一步，旧 tag 跑单也生效。
### Changed
- 印章遮挡格放行（A32，sheldon 10-26 定规则 1–4）：`seed_admit` 1.24、`align_ref` 2.2，两步 `code_hash` 变。只在册开 `lane_seal` 时生效。
  - R5 `lane_seal_via` 缺省改 `coord,align`（align 定位的默认字也放）；题列拦截词只留「書總目／四庫全書」，正文里带「總目」的列不再误拦。
  - 新 `lane_seal_title_formula`：整列连起来正好是「欽定四庫全書總目卷N」的卷端题列按坐标字直接放，`巻` 一律录作 `卷`（`lane_seal_title_norm`，本项目新规矩，不跟整理本）。
  - 新护栏 `lane_seal_lib_veto`（0.95）：库首位 cov≥0.95 且与默认字不同、又不是异体对 → 送审；`lane_seal_shift_guard`：整页印章格默认字与库首位系统性错一格 → 整页 R5 不放。
  - `align_ref.coord_neighbor`（缺省开）：逐列本整页定不了位置时借后一页（再前一页）的位置推本页半叶头，供印章页出坐标字。
  - 108 页印章页回放见 PR 正文。

- `guji cellvotes migrate --bind <旧 main 绑定 JSON>`（GUJI-748）：按旧 main 的**绑定格**查格级表（rebound 的原始 key 偏一格，vol04 有 7 条落到邻格），旧 main 上没认上格的不迁、列「旧绑定失效」；改绑后与同格更晚人裁重合算被盖掉、不列冲突；数据目录里已迁过的 `~q` 事件不再迁。迁出的事件 `migrated_from` 另记 `bound`。
- 四庫 vol04 换 siku-qiefen-v2 图源（GUJI-748）：`split_table_siku.json` 去掉 vol04 旧图合扫拆页 4 行（新图一页一图），`meta_vol04.json` 快照说明改为新图源。
- `scripts/rerun_prep.sh` 人裁自检：换图源的册（yaml 钉了 `source_rev`）本机产物的页表 rev 不符时按「还没有切分产物」跳过绑定自检（GUJI-748；vol04 首跑 #255 在执行机旧图产物上认新页号人裁，报 26 条认不出而失败）。不动 Step。

## [0.5.25] - 2026-10-26

PATCH（#654 换图源后旧页号事件不采信；#652 qa_pick）。无 Step 的 `code_hash` 变。

### Added
- 换图源（GUJI-748，设计 `doc/design/殿本换图源-siku-qiefen-v2.md` §六）：册 yaml 写了 `source_rev` 的册（已换图源），指向页的人裁事件锚里 `anchor.source_rev` 相符才采信，旧页号事件一律不采信（不看 ts）；`glyph_audit` 与不指向页的事件豁免，没切的册行为不变。统一读口 `core/event_files.py`，`EventLog` 读缺省过判据、维护日志读原样；写入拒写、`guji db push` 拒收新的旧 rev 事件（提示走 `guji cellvotes migrate`）；`guji db status` 与落票脚本打印不采信条数；原先直接扫事件文件的 11 处改走统一读口，测试禁止别处再直接扫。

- `scripts/zhengli/qa_pick.py` 默认配额加 `follow_ref=10`（v0.5.24 新放行通道），免得质检样本漏掉它（没列的通道不挑）。PATCH，不动 Step。

## [0.5.24] - 2026-10-26

PATCH（#648 修 `--override` 起不来；字组 #647 等）。

### Fixed
- `--override` 运行覆盖的原文写进 manifest 时 `ManifestEntry` 没有 `config_overrides` 字段，带 `--override` 的任何一步都报 TypeError 起不来（v0.5.23 的 #634 漏了；没带 `--override` 的跑法不受影响）：补字段与测试。PATCH，无 Step 的 `code_hash` 变。

## [0.5.23] - 2026-10-26

PATCH（#634 #637 册配置分层与运行覆盖；字组与人裁 #623 #624 #625 #626 #627 #629 #630 #638 #640；换图源工具 #636 #639）。seed_admit 的 `code_hash` 变（字组）。**新版起支持册配置分层：A31 把册 yaml 迁成「基础配置＋瘦身册」后，更旧的版本读这些册会静默丢掉基础配置，须改钉本版或更新。**

- rc 修复：核心依赖补 `ruamel.yaml`（`guji book split` 要用，#634 漏声明，干净环境装完一跑就 ModuleNotFoundError）；重生成 `doc/4-定字/字组/字组总表.md`（#640 改 xz 后没重生成）。

### Added
- 字组 象彖𧰼（xz，全册任务 08）：𧰼 模板换成人裁表（象 129／𧰼 178，含 sheldon 10-26 标注页 173 格），门槛 1.0→0.3、λ=3；组里加 `lift_ref_agree`（字形与整理本同字才补放）。按册留出一致格 0 错。xz 本来就在各册 `group_flow` 里，重落即生效。30 册离线回放：送审 147 补放 93（全 𧰼），复核降审 63（多为 𧰼 被放成 象）。文意 L2 表补格在中心库（xz-l2-2），要另推。seed_admit 的 `code_hash` 变。
- 册配置分层与运行覆盖（PATCH，设计 `doc/design/册配置分层与运行覆盖.md`）：工作区基础配置 `config/book_defaults.yaml`（册 yaml 只写各自不同的，合并结果与拆前逐字段相同；没有基础配置时行为不变）；`guji pipeline/step/status --override JSON` 运行覆盖（内存里叠在册 yaml 上，不改文件、不推库，原文记进产物 manifest `config_overrides`）；`guji book show <册> --effective` 看生效配置与来源层；`guji book split --books vol51-vol99 [--apply]` 把一组册的共用部分抽成基础配置（逐册强校验）；任务库 `book_overrides` 放开到 BookSpec 字段（`guji_jobs submit --override`），执行方改传 `--override`；`rerun_prep.sh` 读生效值。**注意：旧版本不认基础配置，册 yaml 迁成瘦身形式前，所有跑这些册的会话都要先升到含本改动的版本。** 无 Step 的 `code_hash` 变（对 vol50、vol51 实测 `guji status` 与 dev 逐行相同）。
### Fixed
- `--params` 显式传默认值（如 `shadow_veto:false`）会被册 yaml `params:` 静默改回：`_with_book_params` 改按「调用方有没有显式传」判，不再比是否等于默认值。
- 字组（全册任务 04「码位已定仍送审」）：码位组新入口 `FlowSpec.ref_top_enter`（库首位与整理本／坐标对位字同组就进，分差内的组外字不拦；出岀 除外），码位法给字要库首位 cov ≥ 0.91（`FlowConfig.codepoint_min_cov`）；新码位组 lei 類𩔖、cuan 竄𥨥、lang 郎郞；新 SHAPE 组 xiang 鄉鄕｜卿、weim 微㣲｜徵徴徹、zhen 鎭鎮｜鍾愼…，bie 別别 由码位组改成整字 HOG（別｜刖則所冊），两码位并一类、形近字当陪衬进库，ref_enter＋lift_ref_agree，按册留出判成本组字 0 错。册 yaml `group_flow` 不点名 lei cuan lang xiang weim zhen 就不生效（bie 已点名，改判法即生效）。82 册离线回放：任务 04 送审 288 格补放 235，另补放 8，逐格看图 0 错。seed_admit 的 `code_hash` 变。

## [0.5.22] - 2026-10-26

PATCH（#612 #614 #616 #619 #621 字组与人裁，#606 #611 #613 #615 #617 工具）。seed_admit、glyphdb_admit 的 `code_hash` 变。

- yh 文意规则 還鄉 补 鄕：中心库码位 鄉→鄕（暂归一）后整理本／放行字作 鄕，原规则只认 鄉。

- proof_cycle apply 加 `--ack-unlanded-votes <原因>`：旧单有票没法落成人裁（如图形格）时，原样交给 republish issue 放行换单。
### Fixed
- 字形库人裁以最后一票为准（`glyphdb_admit`，sheldon 10-26 定）：按人裁时间 `ts`（`replay_key`）处理，库里这一格已是更晚的人裁时旧票不再覆盖（此前按消费顺序覆盖，补消费积压时旧票压掉新票：vol04:143:9:16 改判 由 后被 10-22 的 山 盖回，全库 7 格）；更晚的人裁判切坏／非字／破损（`seg_defect`、`not_a_char`、`damaged`，含 `kind=not_a_char`）时撤掉这一格更早的人裁刻例（此前一直留着，全库 16 格）。新刻例证据记 `ts`；路由表 `not_a_char` 加 `glyphdb_admit` 去处。结果多两个计数 `superseded`、`withdrawn`。
- seed_admit 放行字落册码位（`codepoint_semantic` 最后一遍）：这对字已有按刻形拆判的字组（`registry.SHAPE_GROUPS`，同族的不算）时，人裁的刻形、该组判出的刻形照录，不再按工作区 `codepoints` 改回。修 變𠮓：工作区 變→𠮓 把人裁 變（vol04:197:7:3，A32 10-25 报）和 bian 组判出的 變 全改回 𠮓，bian 组上线后线上一格 變 都没有（v0.5.17 产物 vol04–20 有 74 格组判 變 被改回）。判 𠮓、组弃权、组外的格照旧归一；宮→宫（guan 族内）等其余码位不变。seed_admit 的 `code_hash` 变（PATCH）。
- 任务库看板写不上时不再沉默：原因打到执行方日志并写进 `jobs.worker.note`（`guji job workers` 显示）。

### Added
- 字组：新 SHAPE 组 pai 派𣲖（右边 𠂢 有横／无横）、qi 奇竒（上部 大／立）、sui 歲嵗（上部 止／山）：模板＝vol51–99 已放行格，首轮按册留出错例看图改标；门槛 0.5／1.0／0.5 按册留出 0 错；ref_enter＋lift_ref_agree。册 yaml `group_flow` 不点名就不生效。vol51–99 离线回放补放 74、改码位 14，三组送审 89→16。seed_admit 的 `code_hash` 变。
- 字组：新 SHAPE 组 shi 勢𫝑（左上 坴／幸）、fa 發𤼵（右下 殳／矢），标签全是 sheldon 在标注页逐格过的；按册留出门槛 0.5 均 0 错。模板库在 `config/groups/{shi,fa}/ids_bank.json`，册 yaml `group_flow` 不点名就不生效。vol21–50 离线回放：补放 𤼵31 𫝑64 勢3、改码位 發→𤼵 77、勢→𫝑 15。seed_admit 的 `code_hash` 变。
- 字组 shi、fa 补 vol51–99 标注（勢𫝑 144 格、發𤼵 159 格）进模板库；fa 门槛 0.5→0.9（按册留出 660 格 0 错），shi 310 格门槛 0.5 仍 0 错。vol51–99 样本外回放：补放 79、改码位 81，逐格看图。seed_admit 的 `code_hash` 变。
- 任务库看板：`guji job board`（执行方领单、收尾、心跳时自动写）把在跑、排队、最近结束的任务整理成一张表，写进中心库 `progress.metric`（栏目 `jobs`），网站后台「文本整理 → 重跑任务」显示：配置、状态、阶段、开始时间、已跑多久、预计完成（同类已成功任务耗时中位数）、结果包。不动任何 Step，`code_hash` 不变。

- cellvotes：网站精校页新增 `damaged`（破损、阙字）档，映射成 `confirm v=damaged guess=<字>`（录阙字方框 □，票上带的字当「最像的字」）；页面单选组各项与档的对应写进 web_votes 模块说明。

## [0.5.21] - 2026-10-25

PATCH（#605 字组）。seed_admit 的 `code_hash` 变（`groups/` 注册表、流程、字形判法表）。

- 字组：新 SHAPE 组 yin 隱𨼆、suan 算𮅕、guanm 闗關（与 men 共用 關），模板库在 `config/groups/<组>/ids_bank.json`；新 `FlowSpec.ref_enter`（库首位是陪衬、整理本或坐标对位字在组里也进组补放，先于库首位字的组）；kui 陪衬补 𮑮襄𠮓變雙凌。册 yaml `group_flow` 不点名就不生效。vol21–50 离线回放补放 𮅕87 𨼆28 闗13、改码位 9（PATCH）。
- proof_cycle apply 加 `--reuse-products <目录>`：引擎换版本后产物已自己从头跑好，沙箱直接用它，不取出单版包、不重跑 seed_admit；发布用的 cv 版本取引擎的 tag。

## [0.5.20] - 2026-10-25

PATCH（#595 Step1 1.10 列距救援：出带列两边线吸到淡界行；#599 印章定位 1.2：窄密度区按小印取模板位置，不再套整页大印正方形）。Step1、印章定位的 `code_hash` 变。

- 印章定位 1.2：只有宽 ≥ 0.75×版框宽的密度区才按大印套版框正方形；窄的（卷末小印印得淡、碎墨成区）在区里找模板位置按小印记，分数 < 0.2 就不算印；小印覆盖门槛 0.6→0.5。修 v0.5.17 首跑卷末页小印被当整页大印、大半页正文判成遮挡（vol35 p173 42 格、vol31 p213、vol36 p110、vol46 p225、vol49 p196、vol50 p102），vol44 p237 漏测的卷末印测出；另有卷末页小印已认出、又多套了一个整页大印的 6 页（vol28 p102/p193、vol34 p153、vol38 p88、vol40 p174、vol48 p35）去掉假大印，vol46 p95、vol47 p7/p47/p63/p87 页角碎墨的假大印去掉。vol21–50 有印或疑印的 764 页前后对比只这 18 页变，卷首大印一页没动。印章定位的 `code_hash` 变（PATCH），输出格式不变。
- Step1 1.10 列距救援：前几路都不成时加第 4 路 `snap_lines`，把出带列两边的线吸到附近的淡界行细峰上、没有界行就吸到字间空白中点，列宽进带才收；网格模式线数比自由模式多（自由模式漏线）也照收。修 v0.5.17 首跑界行极淡的 5 页：vol24 p69、vol29 p28、vol37 p76、vol45 p54、vol48 p121（此前整列丢字或两列并一列）。vol11–50 的 100 页样本另有 4 页（vol30 p78、vol31 p159、vol35 p43、vol49 p128）线在列间空白里挪了 2–11px，看图都对；vol13 p46 不动。Step1 的 `code_hash` 变（PATCH）。

## [0.5.19] - 2026-10-25

PATCH（#593 Step3 自动配页，缺省关的新设置）。Step3（`row_segment`）的 `code_hash` 变：版本 1.39、`code_deps` 加 `steps/row_segment_pagemap`、`utils/page_align`、`utils/daizhige`；缺省 `page_map: off` 时参数与输出不变。

### Added
- Step3 自动配页 `row_segment.page_map: off|loose|strict`（Sheldon 10-25 定殿本 vol51 起不再离线补格位表）：开着时 Step3 开跑前读全册 Step2 列窗口与原图，每页 9×23 格墨量指纹与 daizhige 全书半叶对齐（带状粗找多候选 → 单调 DP → 局部重排 → 回填），得出页→半叶与格位表，存 Step3 产物目录 `_page_map.json` 复用，代替 `layout_prior` 的离线表；`strict` 整册配不上（正文页没配准超过 max(2, 3%) 或有字页平均得分 < 0.95）就拦。钉页 `corpus/daizhige/page_pins.jsonl`。新钩子 `Step.prepare`（引擎分发页前主进程调）、`Step.book_params`（按册填参数）。殿本 vol11/13/14/16/17/19/20/21 自动表与中心库人核表逐格一致，vol51 整册跑通（PATCH）。

## [0.5.18] - 2026-10-25

PATCH（#589 Step1 列距救援不甩出贴版框的真列，殿本 vol40 p14、vol46 p118、p148 丢整列正文；#587 新册首跑自动标 main；#586 出单版产物包记对 cv；#588 看板）。Step1 的 `code_hash` 变。

- Step1 1.9 列距救援：新加第 0 路「出带的窄外列、外侧半列宽内有版框残段 → 外框线吸到版框」（`snap_outer_to_frame`），并且任何一路都不许把贴版框的旧外列甩出新网（`drops_framed_col`）。修 v0.5.17 首跑 vol40 p14、vol46 p118/p148：版心条在版框外，fuse 外推进版心、整网平移一列，框里的真列整列丢掉、版心被当成一列（A31 报的「无整理本对位」成片页）。vol11–50 触发救援的 100 页样本只这 3 页变。Step1 的 `code_hash` 变（PATCH）。
- `guji products pack push`：这册还没有 main 指针（新册首跑）时存包后自动标 main，不用加 `--main`（sheldon 10-25 定：新册的第一个包只能是 main）。只在正式库、装的是正式版 cv 时自动；实验分支、dev／rc 版只提示不标。任务库 `push` 步走同一条命令，自动生效。只在 `cli_products.py`，不动任何 Step（PATCH）。

### Added
- 字组看板：`group_progress` 每个字组写一张卡（`group.<组>`，送审格＋出现、放行率、组判率），`guji groups status --progress <套书 id>` 出完报告顺手写网站后台 yiti／xingjin 两栏（Neon 正式库）。只是看板数据，`code_hash` 不变。

## [0.5.17] - 2026-10-25

PATCH（A24 字组成批上线第二批的代码部分：#552 suo 组与 719 库标研究；#555 變𠮓 改刻形组；#556 尙尚 恢复复核改字；#558 宮宫 暂归一登记；#570 字组状态写后台看板；另含 #563 #572 Step1 列距救援 fuse、任务库与进度上报若干）。新组要在册配置 `group_flow` 点名才生效；`groups/registry.py`、`groups/flow.py`、Step1 的 `code_hash` 变。

### Changed
- 出单版产物包记对 cv：`republish.py issue --engine <worktree>` 用重跑的那份 cv（`engine_run.py`＋PYTHONPATH）存 `rev-<rev>` 包，`proof_cycle apply` 自动传 `--engine`，`--cv-commit` 也改记引擎的提交。此前包里记的是本仓 dev（册006 rev-006-r5 记成 7b40f6e），下一轮 apply 核引擎对不上（A32，PATCH）。
- `proof_cycle plan --recheck-extra <tsv>`：把别处发现的疑点（如重标时看出的字错）并进本轮复审清单，同格以它为准，可带旧人裁 id 让网站写明「已有判断」（A32，PATCH）。
- 字组：新建取框组 suo 瑣𤨏（GUJI-719，#552）；bian 變𠮓 改成刻形组（下半 HOG，只给 變，#555）；尙尚 恢复复核改字（vol16 两格放大看是 尙，#540 的「只降不改」撤回，#556）；宮宫 登记为暂归一到 宫（#558）。

### Added
- `python -m open_guji_cv.eval.group_progress`：`guji groups status` 的 json 写网站后台「文本整理」的 yiti／xingjin 两栏（缺省只打印，`--write` 写库，#570）；`guji groups status --prev` 出送审分类与增减（#553）。

### Fixed
- 任务库：执行方同一会话接第二张单（准备带 `--reset`）时 `db pull --force --no-rebuild` 不建 glyph.db；上一次准备在拉库前就失败的会话里 glyph.db 从没建过，建钉版库报 `no such table: sources`（#3–#6）。`--reset` 改成照常重建。
- 任务库：准备脚本的「语料校验」也认 `GUJI_CORPUS_DRIFT=warn`（之前单上写了放行，准备阶段还是拦下，#1 vol07 因此失败）。常驻执行方两张单之间每 10 分钟看一次 dev 上 jobs 模块、准备脚本、启动器有没有更新，有就空闲时退出，线程重新 start 换上新代码。
- 任务库：`retry` 过的单再也领不到（领单序号按已清零的次数算，撞 `UNIQUE (job_id, n)`，又被当成「同册被抢」悄悄吞掉）；现在序号接着历来最大的排，只有同册互斥的冲突才换一条，别的冲突照常报错。
- 任务库：环境类失败（如会话没挂 guji-workspace 私仓）退回排队后冷却 5×次数 分钟（新列 `run_after`，schema v3，`GUJI_JOBS_BACKOFF_MIN` 可调），并优先让别的执行方领；之前同一个坏会话几秒内把 3 次机会用完。执行方领单前自检能否读 guji-workspace，读不了就只报到不领单（`workers` 列出原因），挂上后自动开始领。`workers` 的「跑完」改称「领过」。

### Added
- 任务库常驻执行方：新表 `jobs.worker`（执行方名字、会话、空闲／在跑哪条、最近报到），`guji job workers` 列在线执行方，`ls` 表头带在线数；执行方空闲每 30 秒报到、在跑每分钟心跳。`GUJI_JOBS_LEASE_MIN` 可调租约（测试用）。文档加常驻执行方线程的开法。

### Added
- 重跑任务库 `guji job`（云端 `guji_jobs`）：重跑、A/B、评测交到 Neon 中心库 `jobs` schema（job／attempt／event／result 四表），同配置按指纹只跑一次；执行方 `FOR UPDATE SKIP LOCKED` 领单、租约心跳，准备→铺底→人裁检查→跑→对比→存包一口气跑完，每步进展与结果（包标签、R2 位置）记库。见 `doc/design/重跑任务库.md`。`scripts/rerun_prep.sh` 加 `--reset`（同一会话接第二张单时先还原本机册配置）。
- `guji source commons-pack`：页表里修过的页（拆页、转正、换图）合进 Commons 根，出回传用的新版 DjVu，逐页解码核对；`guji source commons --reroot`：传完重登记，页序与页图字节不变（设计稿 §十三）。

## [0.5.16] - 2026-10-25

PATCH（A24 字组成批上线第一批的余下部分：#532 #537 #540 #545；#538 #544 起跑自检与人裁绑定；#539 意见池；#536 #542 #543 #546 #547 字组文档）。新组要在册配置 `group_flow` 点名才生效；`seed_admit`、`groups/flow.py`、`groups/registry.py` 的 `code_hash` 变。

### Fixed
- 只重跑 seed_admit（基线包没有 `cache/`）时老人裁静默丢：绑定要拿字形库存图比现格字块图，缓存没有就判 unanchored（殿本 vol10 78/146）。现在缺字块图就现切；切不出来报错（`GUJI_ALLOW_LOST_HUMAN=1` 放行）；`human_chars` 读工作区事件而目录不存在时报错（`GUJI_ALLOW_NO_EVENTS=1` 放行）。绑定缓存版本 7→8。`scripts/rerun_prep.sh` 末尾加人裁自检、写 `~/.guji_env`（GUJI_WORKSPACE）。
- 起跑自检：跑 seed_admit 时字形库有人裁、事件目录却不在（数据目录没指对）就拒跑。此前只在事件里的人裁会被机器通道悄悄放行顶掉（殿本 vol06／vol10 沙箱重跑实测 88／68 格）。

### Changed
- 字组残留送审清理（A24 10-25，铺开 #9）：sb ly mb wj em rr 的 L1 规则拿整部整理本逐处回测修订；rr 随机森林 `rr_img` 改为复核弱票（新 `FlowSpec.review_weak`）；徵徴 复核按刻形改字、门槛单独定（新 `FlowSpec.review_fix_margin`，zheng 0.70）；`seed_admit` 影子闸不再降「同义组已按刻形定的码位」和「形近组补放时整字 HOG 过门槛给的字」（vol16:42:4:3 傳 被降审后又被坐标兜底放成傅）。殿本 vol06–20 离线回放：这几组组内送审 182→133（zheng 35→13、rr 33→21、mb 61→53…），变了的格逐格看图 0 错。`groups/flow.py`、`seed_admit` 的 `code_hash` 变，缺省开。研究脚本在 `research/char_groups/residual_1025/`。
- 字组：码位组 huo 獲𫉬、kui 夔䕫、lie 獵𤢪（殿本每对只一种刻法，码位 sheldon 10-25 定，#532）；一二 yr 加数横第二路 `yr_bars`，整字 HOG 不许单独补放，新 `FlowSpec.lift_ref_veto`（#537）；尙尚 复核只降不改（vol16 两格刻 尚 被改成 尙，#540 #541）。
- 字组文档：码位归一分「真归一」「暂归一（可分待拆，只限同义）」两类并补标已有条目（#542 #543 #546 #547）；登记 寃𡨚（#536）。

## [0.5.15] - 2026-10-24
PATCH（#522 seed_admit 1.23 iron_coord_guard；#528 ref_lib_diff 不放行、ref_prefer 等缺省开；#527 #529 #530 #531 #520 字组；#515 重跑提速；#523 guji source commons；#521 #524 控制台插图块）。缺省输出只把少量放行挪到待审、不改字，不属「多数册值得重跑」的核心升级，按 PATCH。`shadow_veto` 从此缺省开，执行方要装 `.[shadow]`（用发版附件装时 `--extras shadow`），否则起跑前自检拒跑 seed_admit；#533 补了 8 条没装 sklearn 就红的老测试。

### Added
- seed_admit 1.23：铁证与坐标对位字互证 `iron_coord_guard`（缺省开，A31 cv v0.5.12 错放 vol07:30:4:8 水→木，cv#522）：现役对位字被库分歧过滤掉时，铁证字与坐标对位字语义不同、又无直接异体边 → 落审（`iron_vs_coord`）；殿本 17 册 main 包回放命中 14 格（宫/官 ×10 等），看图 13 错 1 难分。`ref_lib_diff`（#528）进 `_LANE_HARD`，待审补放通道不再按整理本字放回。版本号连同 #528 一起记 1.23。只会把放行挪到待审，不改字。
- `guji source commons`：以 Wikimedia Commons 上的 DjVu 为原图的根（10-24 用户定，设计稿第十二节）：核 Commons sha1、存 R2 镜像、`ddjvu` 原尺寸解页、发布页表；会话连不上 Commons 时 `--djvu` 配 `--commons-json` 用别处下好的文件。四庫總目 99 册全部登记（vol01–20 补记根，页图不变）。只在 `datastore/` 与 CLI，`code_hash` 不变（PATCH）。
- `groups.ctx_l2.add_verify`：逐格细读复核补进 L2 表（细读与表字不同 → `disagree:verify` 弃权；表里低把握而细读 high → 用细读的字；至少两遍都 high 同字才 strong）。L2 答案留痕加 `runs`（几遍给了这个字）。日曰／日目 vol11–20 细读 197 格与新表在 dataset `char-groups/variant/ry/`，随成批上线替换中心库表（A24）。

### Changed
- 字组补放与坐标对位互证（`group_flow_lift_ref_guard` 同一开关下）：没有现役对位时，坐标对位是**组内另一个字**而给字的只有单遍文意表（不 strong、不是 L1、不到两遍同字、别的方法也没同字）→ 不补放（`group_flow_coord_dissent`）；补放留审时文意（本组或共字组）给了与整理本不同的字另记 `group_flow_ctx_contra`，进 `_LANE_HARD`，witness3、坐标兜底等补放遍不按整理本字放回。殿本 vol11–20 回放：挡下单遍 haiku 读反的 3 格错放和 2 格被 witness3 放错的格；`ctx_contra` 对全部字组（vol04–20 现有产物）还挡下 witness3／rare_ref 按整理本放的 4 个错字（木族「與此本皆合」等应为本），多留审 1 格（間問）（A24）。`seed_admit` 与 `groups/flow.py` 的 `code_hash` 变，缺省开。
- `config/groups/ry/rules.yaml`、`rm/rules.yaml` 修订（vol11–20 全部日曰目格回测）：rm 规则去掉曰进得来的词组（子、名、題等，原 `rm-目` 334 次命中错 194 次）；ry 加否決「分子目」「◎註曰」「◎月／◎本」，`ry-日鈔書名` 放宽到所有日鈔／日抄，`ry-干支日` 除「乙卯自序」，`ry-ext-r1-日` 除「故曰干祿」（A24）。

## [0.5.14] - 2026-10-24

PATCH（#447 发版自动附带执行包，本版用来首次验证 release workflow；#512–#519 字组与 db sync 改进）。

### Added
- PATCH：发版自动附带 Python 执行包（#447；新增 `.github/workflows/release.yml`、`scripts/build_release_assets.py`、`scripts/install_release.py`）：推 tag 时 wheel ＋ 资源包（`models/`、`config/`、`formats/`、`precleaned/`，Sheldon 10-24 定过渡期随 CV 包；字体、语料不进）＋ `install_release.py` ＋ 校验和自动挂到 GitHub Release，执行方不必克隆整仓。wheel 补上控制台前端 dist 与 `ops/baseline_tests.json`。不改 `open_guji_cv/` 的 Python 代码，各步 `code_hash` 不变。
- `guji db sync` 顺带落库：拉完合完对还没落进字形库的人裁只跑 `glyphdb_admit`、`glyph_audit` 两个消费者，逐条记账（报错的留着下次再试），落了再推；`--no-admit` 或 `GUJI_AUTO_ADMIT=0` 关。起因是批量写进中心库的人裁事件没人落库（10-22 起积压 967 条）；字形库更新的分工（落库、出快照、改钉）见 `doc/参考/受控重跑.md` 第六节。只在 `feedback/`、CLI，不动任何 Step（PATCH）。

### Changed
- seed_admit 四个开关改缺省开（2026-10-24 sheldon 定「确定该做的 feature 一律缺省开，别逐册开、过一阵又忘了其他册」）：`context_guard_ref_prefer`、`rare_ref`、`symbol_review`、`shadow_veto`（`shadow_conf` 缺省 0.97→0.8，殿本册配置一律是 0.8）。殿本 vol06–10 漏开 ref_prefer，vol06 v0.5.12 重跑 111:3:16 商→而（整理本「應時商確」）就是这条该拦的；在新包上开它另拦下旧错 130:5:9 于→子（「興國于氏」），多送审 3 格「入」（整理本作人）。殿本其余册 yaml 本来都开着，行为不变；别的书（北行日錄、全唐文等）从此也开，`shadow_veto` 要装 `.[shadow]`（起跑前自检会点名）。`seed_admit` 的 `code_hash` 不变、`params_hash` 变。
- `guji db sync`：字形库（`output/glyph_store/`）本地和库里都改了、本地又有库里没有的新人裁事件时不再整次停下：取库里的字形库、重建 glyph.db，删掉这些事件在字形库消费者（`consumed/glyph*.jsonl`）里的记账，在库里的字形库上重新消费一遍再推。本地字形库改了却没有新事件的照旧报冲突。省掉册 005 精校 10-23 三次手工 `pull --force`＋重写票（A32 复盘改进 1；只在 `datastore/`、CLI，不动 Step，PATCH）。
- `guji freeze register` 加 `--repo <cv 检出>`：产物是旧版 cv 跑的就指那个版本的 worktree，登记的 cv 版本与提交取自那里；检出认不出版本号（没拉 tag，记成 `dev+g…`）时计划报问题、不许执行，提示 `git fetch --tags`（A32 复盘改进 2；只在 `ops/`、CLI，PATCH）。
- close-check 1a 分开报过期原因：manifest 新记参数逐字段短哈希 `param_parts`（不进指纹，产物与 `code_hash` 都不变），`status` 的「参数变了」点名字段；只因共享输入（语料、证人、格位表、字组与异体表、借来的字形库等，`close_check.SHARED_PARAMS`）被别处更新而过期的页，1a（含冻结册）单列一句、不算失败；本册自己的变动照旧失败，两类都列。改动前跑的老产物分不出字段，照旧判失败（A32 复盘改进 3，标准 I；PATCH）。

### Fixed
- seed_admit `ref_lib_diff_guard`（缺省开，A24）：`relax_ref_agree` 的 `ref_lib` 分支在库判 `diff` 时不放行，记 doubt `ref_lib_diff`、退回人审。vol06 v0.5.12 重跑 149:3:3 图是「也」（框带版框竖线），整理本对位与库 top1 都给「十」、库判 diff（cov 0.83），旧版照放成「十」。vol06 新包 ref_lib 放行 13 格里只拦这 1 格，vol04–10 旧包 0 格。`seed_admit` 的 `code_hash` 变，各册只需重落 seed_admit。

## [0.5.13] - 2026-10-24

PATCH（#452 seed_admit 删准入三闸：`code_hash` 变、缺省参数下产物不变；#509 `guji recheck --glyph-diff`；#507 精校出单走 book-text dev）。

### Added
- `guji recheck <册> --glyph-diff <旧号|旧库>`：换字形库版本后只点名判决可能变的格（kNN 邻域差分：新旧库的 HOG 前 k 邻居、命中条目、共识门槛、近形对刻例），`--list` 逐格列理由，`--params` 指沙箱库。殿本 vol08 实测点名 6.7%（按字点名 32%），点名格重算＋其余照搬与整册全算 10,681 格逐字节相同（`doc/参考/受控重跑.md` 第五节）。只在 `ops/`、CLI，不动任何 Step，`code_hash` 不变（PATCH）。

### Removed
- seed_admit 1.22：删准入三闸 `runt_cell_review`（矮格转人审，含 `runt_ratio`、`runt_min_ink`）、`oversplit_gate`（过切提示，含 `oversplit_*`）、`nonchar_gate`（非字过滤，含 `nonchar_flags`、`nonchar_strokes`、`nonchar_jiazhu_ignore_rule_bar`）。三闸缺省都关，A/B 在 vol05、vol09 上单开逐格不变，vol04、05、09 触发条件 0 命中（[报告](doc/exp/准入三闸-vol05-vol09-报告.md)，cv#450；Sheldon 10-23 定删）。`seed_admit` 的 `code_hash` 变，各书该步判过期；缺省参数下产物不变。vol04 册 yaml 原开着 `nonchar_gate`，删后该键被忽略（实测 0 格），该步重算一次即可，键要另在中心库删掉。

### Changed
- 精校出单的 book-text 改走 dev（book-text 10-24 新规矩，open-guji/book-text#235；#507）：`republish.py` 的 `bump_book_text` 先切到最新 dev，升版后跑 `local_check.py --dev`、不重建 `index/texts`，提交并推 dev（别人先推了就 rebase 再推），不再开分支和 PR；`proof_cycle apply` 导出前先切 dev，原第 6 步「推分支、开草稿 PR」去掉。CHANGES 的 PR 列写 `#TBD`，由 book-text 每日合并换号（A32，PATCH）。

## [0.5.12] - 2026-10-23

PATCH（殿本 vol11–20 统一重落要钉：并进 #504）。

### Fixed
- 异体组按刻形复核（#504，A24 异体线）：13 个异体组对已放行格只跑字形方法复核，判出另一形就降审、不改字（修 旨→㫖 24 格等错放）；`guji groups status` 标疑格号漂移。`seed_admit` 的 `code_deps`（`groups/registry.py`、`flow.py`）变，各册 seed_admit 判过期；vol11–20 回放送审约 +85 格，不新增放行。

### Added
- 字组规范化（#503）：`doc/4-定字/字组/`（规范、总表、68 张组卡）＋ `guji groups status`，删旧 M7 文档。

### Changed
- `republish issue`（#500）：等发布认准 run、冒烟多等，冒烟没过不挡文本 PR。发布脚本，不进任何 Step。

## [0.5.11] - 2026-10-23

PATCH（殿本 vol11–20 统一重落要钉：0.5.10 之后只差 #498）。

### Changed
- 码位归一可放工作区级 `config/codepoints.yaml`（#498，Sheldon 10-24 定「归一放字形库这一层」）：`load_book` 先读与 `books/` 同级的该文件，再叠册 yaml 的 `codepoints:`（册里写的逐条覆盖）；没有这个文件行为不变。合并后的值经 `seed_admit` 的 `book_deps` 进指纹，加文件的工作区 seed_admit 判过期。

## [0.5.10] - 2026-10-23

PATCH（A30 要钉正式 tag 跑殿本 vol11–19；Sheldon 10-24 定带上 #471 及之后合进 dev 的改动，仍按 PATCH 发）。

### Fixed
- `proof_cycle apply` 用钉住的旧引擎重跑时经 `scripts/zhengli/engine_run.py` 起，读中心库事件跳过旧引擎不认的新种类（如 #485 的 `inverted_band`），并禁止 compact；重跑加 `--stop-on-error`，有一页失败就停，不再带着失败的产物接着导出出单（A32，册006 实跑 seed_admit 150 页全败后仍往下走）。发布脚本，不进任何 Step（PATCH）。
- 5a 简体参考字兜底（#486，A23，PATCH）：`match_replace` 系通道的参考字落在人工审定的纯简体清单（`config/dicts/simplified_refs.txt`，104 字）里、库 top 是其正字时，取库里的正字，不再把整理本混入的简体（贯/牵 等）放进产物。`clustering.seeding` 在 `seed_admit` 的 `code_deps` 里，`seed_admit` 的 `code_hash` 变，各册只需重落 seed_admit；输出会变，不能登记 `code_equiv`。清单文件本身不进指纹，以后改清单不会让产物判过期。
- seed_admit／align_ref 坐标冲突守卫（常开，无开关，A23）：`align_ref` 产物新增 `coord_conflict_ids`（坐标字≠现役 equal 字的格，全记）；match_ref 不放这些格、落人审（doubt `coord_conflict`）。起因：殿本 vol14 cv0.5.9 的 60:1:5 拱→撰、103:2:7（双行小注两字被切一格）放成「中」。vol14 两版回放每版约多送审 8 格。`seed_admit`、`align_ref` 的 code_hash 变，各册缺省输出会变；冻结册只登记不重跑。
- 生僻字面板（`rare_panel` 单格／批量入口）找不到识别权重文件时报 `CnnCheckpointMissing`，不再悄悄返回少 CNN／embedding 两路的候选（A23；wheel 安装后引擎仓根错位的同款坑）。只管文件缺席，没装 torch 仍由起跑前自检报；`GUJI_ALLOW_MISSING_DEPS=1` 放行。不在任何 Step 的 `code_deps` 里，`code_hash` 不变。
- 字形库体检（`glyph_audit`）撤库（evict）或改字（relabel）一个人裁入库的刻例时，同时把该格此前的人裁事件记进 `lists/stale_verdicts.tsv` 作废；撤下之后新裁的照常生效，机器入库的刻例不动（A23，GUJI-719 第 4 项）。此前撤库不留标记，旧人裁事件会让该格被误放行。不在任何 Step 的 `code_deps` 里。
- seed_admit `rare_ref`（两遍）也认 `lane_keep_ref_review`（A24）：被 `ctx_guard_ref`／`group_flow_ref_dissent`／`group_flow_coord_dissent` 拦下的格不再由 rare_ref 按整理本字放回（vol18:115:6:3 刻「本」、整理本与 5-b 作「木」，旧版放成「木」）。开了 rare_ref 的册参数 dump 多出该键，`code_hash` 变，各册只需重落 seed_admit。
- seed_admit `lane_keep_ref_review`（缺省开，A24）：被 `ctx_guard_ref`（ref_prefer）、`group_flow_ref_dissent`／`group_flow_coord_dissent` 拦下的格，不再由待审补放通道（witness3／coord_fallback／seal）按整理本字放回。vol20 实跑放回的格里改错 5 格（諸→諧、其→萁、本→木 等）：证人与整理本同为文渊阁系，与殿本刻字不同时照样一致。`seed_admit` 的 `code_hash` 变，各册只需重落 seed_admit。

### Added
- 图片格与插图块（GUJI-740，设计 book-text `docs/design/2026-10-图片格与插图设计.md` §五，格式 guji-format spec 09）：人裁 `confirm v=figure`（`alt` 说明）＝「这格是图形，不是字」，进排除名单（理由 `figure`），Step7 照排除格处理（不进库、不出卡），字位流占位出 □；网站精校票 `choice=figure`（带 `alt`）经 `guji cellvotes` 落成这一条。新 kind `figure_region`（控制台页级插图框，key `figure:<册>:<页>`）不配消费者。Step9 char-cord 导出用到图的册写 char v0.3（格 `fig`、图列 `kind: figure`）、cord v0.2（`marks.figure`）、新文件 `NNN.fig.json`（fig v0.1）与 `fig/NNN/<图 id>.png|webp`（按框外扩 2px 从页图裁，工作区原图 sha 对得上用它，否则取 R2 页图）；`--prev-fig` 沿用旧图 id、保留重绘图。没用到图的册导出逐字节不变。只动 `feedback/`、`report/slots`、`formats/`、导出脚本，不在任何 Step 的 `code_deps` 里，`code_hash` 不变；有图片格人裁的册 seed_admit 照常因名单变化过期（L0）。
- `scripts/zhengli/text_release.py`（M10 复盘第 6、7 项，A32）：`pin` 在冲 1.0 开始时记下册 yaml、语料版本与语料包、参照本、逐列格位表、字组配置、glyph_pin、产物包与引擎提交的指纹（数据目录 `feedback/lists/release/<册>.pin.json`，随 db sync 进中心库）；`check-pin` 分「本册输入变」（退出码 1）与「共享输入被别处更新」（2，冻结时记一笔不算失败）；`run` 按 1.0 标准顺序一次跑完输入锁、G0 票账、G1 待审与看不出 ≤2%、G3 close-check（钉住的引擎）、读者侧冒烟、冻结前能核的出口项，全过停在「请用户点头」。只读脚本，不进任何 Step（PATCH）。
- `proof_cycle.py`（M10 复盘第 4 项，A32）：重跑缺省全册 seed_admit（只跑有票的页会漏早有人裁的格）；`plan --engine <worktree>` 让重跑用出单版 cv、工具用本仓，核引擎的 HEAD 而非本仓；`plan --pack` 给没存 rev 包的老单指定包；导出后与 book-text 现文逐格比，人裁改字进文本、机器改判（无票变字）退回旧字并进下一张单的复审清单；出单换成 `republish.py issue`（只发这一章、等发布、冒烟）；新增只读 `status`（线上单投完没有，退出码 0＝可以落票），给定时任务用。发布脚本，不进任何 Step（PATCH）。
- 精校复审出单与网站推翻旧人裁（M10 复盘第 1、3、5 项，A32）：`republish.py prep/from-pack --recheck <清单>` 把指定格（人裁过的、已放行的都行）放回待审单，每格带 `recheck`、`note`（网站卡片头上常显的一句说明）、`prior`（已有人裁的字和 id），pending_route 不扣它们，现行切分里没有的列进差异单；`guji audit alt --extra` 给这些格也算相似字。`guji cellvotes draft` 另出 `recheck.tsv`（推翻旧裁、意见不一致、说无字又给字、格位变了四类挂起，可直接交 `--recheck`）；复审单上写明了旧裁、投票人投了不同的字，按有意推翻照写（payload `overrides`），出单后又来新裁的照旧挂起。新增 `republish.py issue`：出单、两道门、传图、推库、只发这一章（kaiyuanguji-web#584 的 `only`，网站没有就退回全站）、等网站发布、读者侧冒烟一条命令做完。发布脚本与 CLI，不进任何 Step，`code_hash` 不变（PATCH）。
- `guji opinions auto revert|finish-revert`（GUJI-734）：撤销已发布的修订批。在 book-text 开 `auto/revert-…` 分支把原批的格退回（A／B 整格还原，B′ 删格并把 cord 框放回、标点实体锚点跟回），文本线再升 patch，CHANGES 写明撤销了哪批、哪些意见、理由；现文已被后来改过则拒绝。合并后意见记 `reverted`、原批标 `reverted`、格谱系补撤销行，网站状态回到「还要再看」。只在意见池与 CLI，不动任何 Step（PATCH）。
- `guji source pull|show|list|check|ia|register|replace`：原图（源件 → 页图 → 页表）存 R2 正式桶，云会话一条命令取原图（`doc/design/古籍图片全流程-源件页图管线与IIIF.md`）。殿本 vol01–20、北行日錄、全唐文 v006–v010 已登记，与现用原图逐字节相同；`register --src-file` 登记 PDF、DjVu 等非 IA 源件。只在 `datastore/` 与 CLI，不动任何 Step，`code_hash` 不变（PATCH）。

### Changed
- 未发布版本跑管线正规化（A20，2026-10-23 sheldon 提）：① 不在 tag 上时 `cv_version` 改记 `0.5.10.dev12+g<12 位 hash>`（原 `0.5.9+12`，不带 hash、会撞号），浅克隆取不到 tag 记 `dev+g<hash>`（原记空、钉版册因此一律被拦）；② 钉版／冻结册在中心库实验分支（`GUJI_DATA_BRANCH=exp/*`，产物隔离）上跑自动放行；正式目录上 `--allow-cv-mismatch` 须带 `--why "<理由>"`；放行理由记进 manifest 新字段 `cv_override`；③ 非正式版 cv 出的产物包不能在正式库标 main（`--why` 例外）。只动 `core/cv_version.py`、`cli_v2.py`、`cli_products.py`、`datastore/packs.py`、`products/manifest.py`，都不在任何 Step 的 `code_deps`，各步 `code_hash` 不变，老产物不过期（L0）。见 `doc/版本号规矩.md` 第五节。
- Step0 invert_detect 1.2（Sheldon 10-23 审 vol11–20 候选）：建议修法改成新规则 `inverted_poly`（多边形，按黑区实际形状圈：可台阶、可分段，修时不再现量），vol11 p40 范围太大、vol13 p85/86、vol14 p87 略偏、vol17 p126 台阶被抹平都贴合了；下边框按位置排（黑条下方是空白地脚就不报，与页顶外框对称），vol16 p80/p104、vol20 p168 不再送审。`utils/preclean` 加 `inverted_poly` 与通用 `rule_mask`。`invert_detect` 的 `code_hash` 变，各册只需重落 Step0 候选；已在 yaml 登记的反色页不受影响。
- 删 `glyph_match.near_shape.allow_guarded`（A20／用户 10-24 定）：匹配器已判护栏（never_match／conflict）的格近形决胜一律不升档；书 yaml 里的旧键读进来被忽略。`glyph_match` 的 `code_hash` 变，vol02（唯一开着它的册）的 glyph_match 需重算一次。
- 放行开关缺省开（2026-10-23 sheldon 定「没问题的 feature 一律缺省开，开关只为方便 A/B」）：`seed_admit.context_guard_diff`、`context_guard_ref_blank`、`lane_witness3`、`lane_coord` 改缺省开，`group_flow` 缺省＝注册表里全部声明了 flow 的字组（书 yaml 写 `[]` 才关），书级 `iron_gate` 缺省开。殿本 20 册 yaml 本来都开着，行为不变；`seed_admit` 参数 dump 变，各册放行判过期。
- Step1 border_detect 1.6：列距救援 `pitch_rescue`（缺省开，`utils/pitch_rescue`）。自由模式列网里有列 < 0.7×中位列宽时（多挑一条假竖线把一列劈成两窄列、外侧一整列落在网外、字悄悄丢掉），先网格模式重探，选不出版框对再去掉劈线、在有字的一侧补外框；新网干净才接受，没触发的页逐字节不变。殿本 vol11–20 九页里修好 8 页（vol13 p75、vol14 p103/186、vol16 p120、vol19 p29/86、vol20 p68/113），vol16 p8 密排夹注页留人工。`border_detect` 的 `code_hash` 变，全书 Step1 起判过期。
- Step1 列距救援收紧到实测列宽带（Sheldon 10-23：殿本列宽极一致，按分布严格限）：殿本 vol04–20 共 2,969 页，内列宽／页中位 99.9% 在 0.907–1.088，最外两列 0.84–1.26。触发改为「有列出带」（内列 ±10%、外列 0.85–1.3），新列网也须全在带内；另加「列宽合格的列两边的界行不许动」，防网格把印好的真界行挪进空白（vol13 p46）。vol11–20 触发 31 页、改 8 页（原 7 页列网错位＋vol11 p55 右框线更贴界行），vol04–10 不变。

### Fixed
- `ops/col_gate.py`（A20，A24 报）：读原图改走 `utils.image_io.imread`，不再直接调 `cv2.imread`（Windows 非 ASCII 路径会静默读空；`test_image_io_guard` 在 dev 上因此失败）。缺原图照旧跳过。不进任何 Step，`code_hash` 不变（L0）。
- `scripts/dzg_import.py`（A20，A24 报）：daizhige 源用缅甸字母（U+1001 起，登记在每条 `glyphs`）当缺字图占位码，原先只转 PUA，233 处原样进了 `siku_daizhige.txt`、成了坐标对位的整理本字。现在与映不上的 PUA 同记 `〓`；新增 `fix-glyph-codes` 就地修已有整理本（一字换一字）。已据此出殿本语料 v18（中心库 rev 94678）。脚本不进任何 Step，`code_hash` 不变（L0）；换钉 v18 的册语料指纹变。
- `scripts/zhengli/republish.py add-sprites`（A20，A31 报）：核坐标时把 `img.s` 文件名也一起比了。线上单已是哈希名（`p0001.<sha8>.webp`，册 006–010 先前补过主雪碧图、只缺相似字图），重建出来是 `p0001.webp`，于是 105 格坐标全对也整单被拒。现在比之前去掉内容哈希，页名不同照样拒。发布脚本，不进任何 Step，`code_hash` 不变（L0）。

### Fixed（rc 上修）
- `guji db sync`／`pull` 读的过程中有人往同一工作区推新行（如 `admissions.jsonl` 追加）时，不再报「库里有超出 n_lines 的行」退出，而是重读（原来只在读完后核 rev，读到一半的不一致直接抛）；没有新写入的不一致照旧报错。10-23 A30 sync 殿本撞上（与 dev／v0.5.9 无关，同一段代码，换时间重试就过）。只动 `datastore/workcopy.py`，各步 `code_hash` 不变。

### Added
- 指纹覆盖守卫 `tests/test_code_deps_coverage.py`（A20）：`code_hash` 只认 Step 模块与手列的 `code_deps`，不顺 import 走；普查出 11 个 Step 共 39 处「import 了算法模块却没进指纹」（seed_admit 15 处，含 `shadow.*`、`feedback.mojibake`、`clustering.confusable`、`steps.align_ref`/`context_decide`）。现登记为存量、约定搭车补（该步下次本来就改算法时顺手补进 `code_deps`），新增 import 不登记就测试失败。只加测试，不碰任何 Step，`code_hash` 不变（L0）。
- `guji opinions auto`（M11，GUJI-735 起步；MINOR 级新命令，不碰任何 Step，`code_hash` 不变）：修订流程自动化调和器。`decide`（`to_user` 的意见按 `rules.json` 的 `auto.decide` 自动结案，`decided.by=policy:auto-v1`；刷票、用户亲裁、版本漂移、C 类、看不清、置信不足的留着）、`prepare`（每章聚一批，book-text 里建 `auto/<书>-<章>-<日期>` 分支，套 `revise`、升版本、跑 `local_check`、提交一次，失败不留半成品）、`finish-pr`（CHANGES 的 `#TBD` 换 PR 号）、`finish-merged`（记 `applied`、格谱系、度量、`publish-status`）、`digest`（汇总）。意见池新增 `releases.jsonl`、`lineage.jsonl`、`metrics.jsonl`（只追加）；日志新增 kind `batched`／`pr_opened`／`published`／`reverted`／`policy_applied`，只有 `reverted` 改状态。`rules.json` 升 version 2，加 `auto` 段；合并进 book-text main 缺省不自动（`auto.merge.enabled=false`）。设计见 book-text `docs/design/2026-10-修订流程自动化设计.md`。

### Fixed
- 续跑加固（#454，A20）：manifest 追加写被杀留下半行时，读表跳过坏行（该页按没记过、重跑补），下一次追加先补换行，不再整册起不来；跑批锁冲突报错在同机时标注持有者 pid「在运行／已不在（锁可能被子进程握着）」。不碰任何 Step，`code_hash` 不变（L0）。
- seed_admit 放行护栏七条（A24，殿本 vol11/14/15 用 v0.5.9 重跑后逐格核出的错放；新开关缺省开，`seed_admit` 与 `groups/flow.py` 的 `code_hash` 变）：
  ① `context_variant_form_guard`：Step6 margin 按语义合并算，參㕘叅、簒/篡 等异体各占一半也报 margin 1.0，context 在异体里抓阄（vol14 235:7:4 两版一次 㕘 一次 叅）；放行字在 ranked 里有语义同字的对手、库形又分不开 → 落审（doubt `context_variant_form`）。
  ② `iron_ctx_guard`：铁证字与上下文第一名（概率 ≥0.5）语义不同、两字在库里近平手（差 <0.005）→ 落审（`iron_vs_ctx`；vol11 12:2:14 官→宫）。
  ③ `match_tie_guard`：库判非 same、库前两名语义不同且 cov 差 <0.003 时 match_ref／match_replace／match_margin 不放行（`match_tie`）：对位载体取库 top1，近平手时「库与整理本一致」是自证（vol14 60:1:5 拱→撰）。**缺省关**：vol16–20 离线回放每册多送审 160–400 格（日曰、人八等库近平手而整理本给对），只多拦 2 格。
  ⑤ `context_lib_dissent_gap`（0.03，`context_lib_dissent_cov` 0.93）：库 top1 与 context 字语义不同，context 字在库里落后 ≥0.03 或不在库候选（top1 cov ≥0.93）→ 落审（`context_lib_dissent`；vol14 𣏌→相、㳫→書、牽→事）。原 `context_guard_diff` 只拦库判 diff，这几格库判都是 unsure。
  ④ `group_flow_lift_ref_guard`：字组补放时只有文意给字、整理本字是组内另一字 → 不补放（`group_flow_ref_dissent`；vol15 118:4:15 面→而）；共字组联合判（日曰目）不受此限。
  ⑦ 同一开关下加坐标对位拦补放：现役对位缺格、坐标对位（`align_ref.coord`）是组外另一字 → 不补放（`group_flow_coord_dissent`；vol18 107:6:7 叔→叙、vol16 109:6:21 樊→彝）。坐标对位字只用来拦，不参与判字。
  ⑥ `context_page_end_review`：本页读序最后一格不走 context 放行（`context_page_end`）。对位只收两头被 equal 夹住的 replace，页末格常拿不到整理本字，没人拦 context：v0.5.7→v0.5.9 放行字变率页末格 1.94%／1.67%（vol12／vol14），其余格 0.07%／0.05%。每册约多送审 2–5 格；根治在对位侧，另查。

## [0.5.9] - 2026-10-22

PATCH（Sheldon 10-23 定发，为殿本 vol11–20 带格位表全体重跑）。

### Fixed
- Step3 row_segment 1.37（PATCH）：`layout_prior` 开着、表在、表里却没有本册时直接报错，不再悄悄当关。殿本 vol11–20 首跑就是册配置写了关、表里也没这 10 册，对表逐格全对只有 94.7%（vol04–10 带表 100%）。同时中心库补了 vol11–20 的页映射与格位表（rev 93491，15,825 列），册配置改回开。`row_segment` 的 `code_hash` 变了，缺省输出不变（有表的册逐字节相同）。
- `guji opinions publish-status`（GUJI-714 后续，PATCH）：① 上次发过、这次算不出状态的 target（意见重开、改判成不写的状态）写一行 `state:"open"`，网站 proofing-sync 据此撤回 KV 里的旧状态（原来旧状态一直留着，实时页与 COS 清单不一致）；② 人裁驳回又没写公开理由、判定为原文不误的，回复用模板句「此处原文作「甲」，暂不改」（原来读者只看到「未采纳」）；③ 撤销过 dup 的意见照常带回复（原来只要有过 dup 记录就不回）。不碰任何 Step，`code_hash` 不变。

## [0.5.8] - 2026-10-22

PATCH（sheldon 10-22 定发）。主要内容：Step0 反色带候选 `invert_detect`、切分 `row_segment` 1.36、字框收缩 `cell_shrink` 1.19–1.20、外框线回直线 `border_detect` 1.5、文意组加字形第二路（cv#429，新增 12 个组模板库 rr ts ly wj zh yh yt js em fc yr xz）、厯歴／呂吕／徵徴 判法调整、己已巳／日曰 收口、影子复核按册码位归一（v0.5.7 漏带）。相对 v0.5.7，`border_detect`、`border_detect_gate`、`column_warp`、`column_gate`、`row_segment`、`cell_shrink`、`seed_admit` 七步 `code_hash` 变，另新增 `invert_detect`，**各书 Step1 起全部判过期**；其余 11 步不变。新组 weiw shan di qin 要在册配置 `group_flow` 点名；组模板库变了，配套出全局层新底库、各册改钉。rc 上全量测试：3851 过、66 跳过、1 条报错；报错的是一条测试守卫，已修（装了 psycopg 而没给测试库时，`test_datastore_expbranch` 一条用例报错而不是跳过，只改测试）。

### Fixed
- seed_admit 影子复核 `shadow_veto` 比字按册 `codepoints` 归一（d54fe0fc）：別别、晚晩、出岀 不再被误降。v0.5.7 切 rc 时没带上，本版补发。`seed_admit` 的 `code_hash` 变。
- Step3 row_segment 1.36：字内空隙里的格线不再把字头、点留在上一格（人审截断「良」的点、「晉」的头、「其」的脚、「二」的上横）。干净格线两侧有一格格高偏离 period 超过 15% 也过一次 U-Net 探针（vol02 1,800 条，原来只有一高一矮的 6 条）；探针分歧 ≥100、扩池补来的候选（U-Net 引导缝 / 按格高找的缝）与 U-Net 分歧 ≤30px 时直接改选，不再只记候选交人：粘连切点要穿墨 ≤20px，原本干净的格线只换成同样不穿墨的缝（换成穿笔画的缝会把上字底横的一截切给下格，「一」就成了「二」）。vol02 改 40 处、vol05 改 76 处，看图都是修好或持平；Step3 时长略增。
- Step4 cell_shrink 1.19：列端粗版框不再带进字块（重跑 v0.5.7 时害了认字）。`strip_frame_line` 两处放宽：线跟字之间隔着白行、线外到下一道线只有框的毛边和连墨的，双边框内外两道一起剥（vol05 p92「乾」）；厚过 0.12 格但墨铺满 ≥80% 的线行段算粗版框，贴着字也剥（vol06 p149「者」、vol08 p59「尚」）。vol05 全册只改「乾」和一格框渣、vol09 全册 0 格变化。框线只剩贴着字的碎段的（vol06「將」「而」、vol09「講」）还没修。
- Step4 cell_shrink 1.20：双边框内框贴着字脚、两头没到窗边的，不再带进字块（vol06 p112「而」）。全页框线线位原来只在版框往内 0.4 格里找，内框离版框可到半格，找不着；改为找到 0.8 格，并记下每道线的线厚。列端格里跨度 ≥0.8 窗宽的实线，中线落在线位上、厚度跟那道线差不过 2 行，就当框线剥。字的底笔碰巧压在线位上的厚度、跨度对不上（「士」的底横 0.7 窗宽、「是」的捺脚只有 1 行）。vol05 改 17 格、vol09 改 41 格，看图都是剥掉框线或框渣，「燧」辶的捺尾跟框线连成一片，随框剥掉一截。「將」那列框线跟邻列对不上、「講」是虚线贴字，还没修。
- Step1 外框线也按横带证据回直线（`border_detect` 1.5，`border_geometry.snap_verticals_to_evidence`）：原来「折点只许在有界行支撑的横带偏离直线」只管内部界行，首尾两条外框线没人管。vol08 p2（卷首大印页）左外框下半段印得淡，三段折线被第 9 列字的竖笔吸进 42px，s15–21 七个字只罩住右半。外框线现在只认两种证据：线就压着的框线（偏 <8px）原位，否则回直线位（直线已挑过细内框）；不用文字缝、不往远处的粗外条挪；内部界行先定、外框线最后按定下来的邻线过间距护栏，内部界行与改前逐位相同。vol04/08/09 三册 555 页里 34 页的外框线动了，Step3–4 新旧对比：对格位表逐格全对 279/279 列不变，字框横向变了的 13 列看图都是变好或持平（vol08 p2 c9 罩全，vol04 p178 c1、p63 c1、p91 c1、vol08 p12 c1 甩掉框线渣）。各书 Step1 起判过期。
- 导出 cord 时同一格号的两个 blank 格只发一个 mark：夹注 a／b 两半都被 Step3 记空（`layout_frame_junk`）后同一格号有两个 blank、blank 没有 sub，mark id 撞，`guji export`／`republish.py from-pack` 在页检查报「id 重复」（v0.5.7 重跑 vol05 p3 第 4 列 slot 11、12）。只改导出，不动任何 Step，`code_hash` 不变；Step3 产物里的重复 blank 留着无害。

### Added
- R6 整页／整列丢字检查 `ops/col_gate`（GUJI-661）：读 Step3 与原图，报「整列没切出」与「单字墨段没被字格接住」，抹掉版框折角与污渍后再判。`scripts/zhengli/col_gate.py` 单跑，`collect_exit.py` 加 R6 项（`exit_report.py` 有数才判）。只报告，不改产物，不动任何 Step。殿本 v0.5.7 包 vol04–10 误报每册 0–12 处；自造缺陷召回：整列格记空 100%、整列没切出约 85%、整列错位 0.6 格约 65–73%；真书历史案例（vol03 57:1 等）云端没有当时的旧产物，未能复现。
- `feedback/exclusion_check.stale_by_binding` + `scripts/zhengli/stale_exclusions.py`：列出人裁排除名单里裁决锚点与当前切图对不上的格（只报告；GUJI-659／623）。
- 粗校出口 R4 异常表可写成 JSON（GUJI-666，`scripts/zhengli/collect_exit.py` 的 `load_anomaly`）：`{"rows": [{n, text, cause, concl, pages?, cols?}]}`，`pages`／`cols` 给了就不再从「现象」里抠 pN colM；格式错报具体位置（JSON 报行列和 `rows[i]`，md 报第几行），不再是整表悄悄 FAIL 或悄悄少读几行。老 md 表照读。体检结果带字形库指纹那一半早由 GUJI-710 做掉。
- `guji pipeline`／`guji step` 起跑前自检依赖（GUJI-654，`ops/preflight.py`）：这次要跑的步骤用得上的东西本机缺了就拒跑（退出码 2）并点名——Step3 切点裁判（`cut_judge=unet`）和 Step5-b 要 torch 与权重，册配置开了 `shadow_veto` 的 Step7 要 joblib／scikit-learn。以前这些都是悄悄退回旧办法或整页失败（10-21 vol08 缺 joblib，seed_admit 69 页全失败，pipeline 仍返回 0）。`--allow-missing-deps` 或 `GUJI_ALLOW_MISSING_DEPS=1` 放行。不动任何 Step 与 code_deps。
- 待审单雪碧图改成「文件名带内容哈希、真源进 R2」（GUJI-675，方案 B）：`scripts/zhengli/sprite_pub.py`——`republish.py prep` 把图改名 `<原名>.<sha8>.webp`、单子顶层写 `sprites[]`，`push` 先把图按 sha256 传进 R2 main 桶（`datastore/r2.py` 认 `webp` 后缀）再写单子；新增 `republish.py add-sprites` 给线上旧单补图（重建后逐格核坐标，一格对不上就不动）。网站 proofing-sync 读 `sprites[]` 发到 COS（kaiyuanguji-web 同步改）。不动任何 Step 与 code_deps。
- Step0 反色带候选 `invert_detect`（Sheldon 10-22 定「自动认＋送审，人点头才修」）：排在 Step1 之前，判据是「长横黑条里界行翻成白缝、带外接着是黑界行」，产物 `inverted` 列出每页候选黑条、翻白界行道数和建议修法（一条 `preclean:` 规则，量不到上下沿就退成矩形）。只送审、不自动修：殿本十册原图上已登记的 15 处全中，另报 13 页，Sheldon 看过都是粗外框或封面。已登记 `preclean:` 的页读修好的图，不再报。控制台卡片和点头后自动修在下一个 PR。
- 反色带送审与点头才修：控制台 Step0 页加「反色带候选」卡，一页一张，原图与照建议修法修后的预览并排，点「是／否」落 `inverted_band` 事件（问题 `invert_detect.page.is_inverted`，裁决表 `preprocess/inverted-band`）。点「是」的页 Step0 照规则修，修好的图放派生缓存 `<cache>/precleaned/<book>/<页>_<规则哈希>.png`，`effective_raw_path` 读它，原图 sha 变、各步自然判过期；人审放行不再过墨量闸。点「否」的页不再出卡（勾「含已否」可改判）。书 yaml `preclean:` 登记的页照旧以登记为准。接口 `/api/invert-review/cards`、`/api/invert-review/preview`。
- 反色带候选 `invert_detect` 1.1：先排掉不在正文里的黑条（Sheldon 10-22 嫌 1.0 误报多）。黑条不足 12 行（上框粗线）、上方是空白天头（页顶外框）、上下是满纸花纹（封面、书衣）都不报。殿本十册 1,707 页：已登记 15 处全中，误报 13 页降到 2 页（vol06 p40、vol08 p67，抬头格下的粗横线，与已登记的 vol02 p136 几何上分不开）。阈值在同一批十册上定，没有留出验证。
- 复查已登记反色带：vol05 p22、vol07 p78、vol09 p174/p175 四页修完还留着黑块（登记的横向范围漏了一截，vol07 p78 左两格的带上沿是台阶形），中心库 yaml 补全规则（vol07 p78 左两格改用矩形），`precleaned/` 四张图重生成。修后再跑 `invert_detect` 不报，逐页看图核对干净。四页 Step1 起判过期。
- 特殊符号进字符候选集（Sheldon 10-21 定，设计 `doc/design/特殊符号进字符候选集-设计.md`）：人定的符号（○□△⊙ 等，`hanzi.symbols` 登记过的）能进字形库，`glyphdb_admit` 与 `glyph_ledger` 不再把非汉字码位一律拒收；相似字按图认符号（模板余弦 ≥ 0.93 且高过本格最像的字才并入）；5-b 字表开关 `font.charset.symbols`、seed_admit `symbol_review`（放行成符号的格退回人审，除非本书同一符号已有 3 条以上人裁）；送审原因显示「可能是符号」。没开开关的册产物逐字节不变。（#362、#377、#384）
- 从产物包出待审单时，相似字现切字块图、一格没出就报错、`republish.py add-alt [--replace]` 原地补。（#362）
- 日曰分歧复核（sheldon 10-22，重跑后 4–10 册 39 格组流与库分歧，长上下文读原典逐格定字）：日曰 18 格里 10 格是文意表（L2）错杀或错放，根因是表只取 haiku、Sonnet high 异议不起作用（5 格 Sonnet 5/5 对）。新 `scripts/l2_apply_dissent.py` 离线改表（Sonnet high 异字→以 Sonnet 为准），不动 Step 代码、`code_hash` 不变；抽样 8 页：6 格由降审回到放行且字对，其余不变。新表（另加长上下文判定 3 格 vol07:73、vol09:40、vol10:109）sheldon 10-22 说「推」，已推中心库＝书库语料 v15（base b4，册钉还没改到 v15）；项目文件 `jys-ry-rm-1022/round4/ry.json`。

### Changed
- 厯歴 `lih` 改取下半框 HOG（`ids_online.SPECS`：size 48、`region=(0,1,0.5,1)`、门槛 0.25；模板库同一 122 格重建）：按册留出 119 对/3 弃/0 错（原 92/122）。区域在同批数据上选，偏乐观。经验总结与逐组评估见 `doc/design/M7-切分识别经验推广.md`。PATCH；只影响点名了 lih 的册，重跑归 M8。
- 呂吕 `lv` 门槛 0.5→0.3、徵徴 `zheng` 0.6→0.45（sheldon 10-22 同意）：判别台复核（`research/m7/bench/check_prod.py`）发现两组各有 1 格在线上门槛之上判「错」，sheldon 看图确认是原人裁错（vol02:125:8:4 实为吕、vol01:70:7:10 实为徴；数据集与中心库已更正）。更正后按册留一：呂吕 68 对/2 弃/0 错（原 62），徵徴 49 对/26 弃/0 错（原 38，错例最大 0.336）。与上一条合计 PATCH；只有 `seed_admit` 的 `code_hash` 变（相对 dev：8a8925fc0ffbd21a→72120ef3f1a81eec）。
- 文意组加字形第二路（sheldon 10-22「能不能再进一步优化算法」）：入人八 土士 論諭 問間 曾會 遺還 圓圖 甲申 而面 傅傳 一二 共 11 组，方法数组在文意之后加整字／取框 HOG（`registry.GLYPH2`、`ids_online.SPECS` 同名行，模板库 `config/groups/<组>/ids_bank.json`）。文意弃权时字形可单独补放，两路都给字须一致，复核时字形给了别的字就降审。新的 `IdsSpec.clean`（`ids_whole.clean_patch` 去邻格碎墨）与 `aspect`（宽高比不合弃权）；模板＝人裁格＋vol04–10 已放行格（每册每字 ≤20），字块都是线上同款 char_patch；门槛＝按册留一人裁 0 错且已放行格异议 ≤0.2%，最低 0.4。象彖𧰼 的「象族」形判（象／𧰼）用左半中段 HOG，只在很像象时给象，𧰼 不足 20 例永不自动给。vol04–10 抽样 106 页对 dev：补放 10 格（逐格读上下文，1 格组外字判错，甲申门槛 0.4→0.5 后挡住）、降审 1 格（文意对、字形误报）。大太 未末 王玉 目自 千干 十卜 戊戌戍 木本 不上。`seed_admit` 的 `code_hash` 05f5830d581fee12→f035a1fe19ee8836；新模板库进下一版语料（`repo:` 文件），重跑归 M8。
- 己已巳／日曰 第三轮收口（sheldon 10-22；`doc/research/己已巳日曰日目-送审收口-2026-10-22.md`「第三轮」节）：① 己已巳 `pair`：读序紧挨的两格都进了组 → 前「己」后「巳」（干支，總目参考文本两两相邻 37 处全是己巳），不跑方法；② `ctx_l2.add_review` 放宽：主模型 low/mid/「其他」都可，复核模型 high 的组内字就收，主模型有一遍 high 给了别的字则不收（己已巳 179 格标注上 9 格全对）；③ 日曰 `review_fix_strong`：L2 表答案 strong（`ctx_l2.add_confirm`：另跑一遍 haiku 和 Sonnet 都 high 同字）且字形没明显反对时，复核改掉别的通道按整理本放的字，否则照旧降审（日曰 98 格标注上 haiku＋Sonnet 都 high 同字 66 格错 1）；④ 影子闸不降字组按文意定的字——影子只是挑了同组另一个字时（原来改成曰后被影子降、又被坐标兜底按整理本放回日）。抽样 261 页对 dev：新放行／改字 13 格，逐格核 0 错、0 降审；三组送审（不含遮挡）69→56，其中 strong 标记与放宽复核要新 L2 表推中心库后才生效。PATCH；只有 `seed_admit` 的 `code_hash` 变（cb2434a4a4c41d6e→8a8925fc0ffbd21a）。

## [0.5.7] - 2026-10-21

PATCH（Sheldon 10-22 定发，vol04–10 重跑用）。相对 v0.5.6，`cell_shrink`（1.17）、`row_segment`（1.35）、`seed_admit`（1.21，`code_hash` 85052303fa79a800→bff8f652ceae4de9）三步 `code_hash` 变，**各书 Step3 起判过期**；其余 15 步不变。新增 `qin`／`shan`／`weiw` 三个字组模板库，要在册配置 `group_flow` 点名才生效。

### Added
- 字形判法扩面（sheldon 10-22，#393 方法数组之后）：衛衞 `weiw`、刪删 `shan`、扺抵 `di` 三个异体对上线取框 HOG＋岭回归（`ids_online.SPECS`，`registry` 配 `config/groups/<组>/ids_bank.json`）。模板＝数据集 `labels/unified.jsonl` 里 sheldon 人裁刻形与 `variant/*/crops` 字块（衛41／衞14、刪111／删5、抵90／扺10）；按册留出 0 错：衛衞 37／55 对、刪删 97／116、扺抵 78／100，次形（衞／删／扺）几乎都弃权送人审，不会被放成主形。只补放，需在册配置 group_flow 点名，重跑归 M8。`ids_online` 与 `registry` 变，`seed_admit` 的 `code_hash` 变。建库与评测脚本 `research/m7/glyph_expand/`。
- 禽會俞命舍（`qin`）整字字形组：曾會㑹 里被点「其他」的 14 格多为禽。整字 HOG 一对多，模板＝殿本 vol04–10 放行格（每类 ≤60，曾合愈进库但非组员）＋禽 11 格（sheldon 10-22 已确认），按册留出成员格 150 对／19 弃／0 错（门槛 0.5）。单独成表 `registry.SHAPE_GROUPS`（只进 `FLOW_GROUPS`，不进 `GROUPS`：成员有命舍會 等常用字，进了会改 glyph_match／rare_ref_coord 的全局行为）；`ids_online` 改查 `FLOW_GROUPS`；与 zh 共用「會」（互相声明 overlaps）。需在册配置 group_flow 点名。

### Changed
- 字框收缩 `cell_shrink` 1.18：归属图（`partition_strip`）里跨格界、又不算小部件的连通体，整块归**墨多**的那格（1.17 归伸得深的那格）。vol05 p163 c9「上」断开的底横左段带个钩伸过格界，墨大半在「上」，1.17 却整块分给了「下」（Sheldon 看图指出）。vol05/09 对 1.17 只改这一对格。
- 字框收缩 `cell_shrink` 1.17：整列先算一张归属图，每个墨像素至多归一格（`extractor.partition_strip`）。规则有三条：跨 Step3 折线、或两边都伸过 0.1 格的连通体按格界切开；高不过 0.25 格的小部件整块归离它近的字；其余整块归伸得深的那格。图块只留本格的墨，替掉原先按格界外扩 8% 裁块后的三道逐块清理（`drop_pad_only_components`、`drop_neighbor_parts`、`clip_unions_at_line`，已删）。vol05/09 对 1.16 改 75 格：多为去掉压在格边的邻字碎笔，另有本字越界的笔画补回来（「學」的子钩、「丹」的底横、列末「隱」原先只裁到上半）。
- 字框收缩 `cell_shrink` 1.16：两字粘成一块、跨格界两边都伸过 0.1 格的连通体，按格界切开，各格只留界内的半边（`extractor.clip_unions_at_line`）。原先图块按格界外扩 8% 裁、跨界部件整块保留，两格各带走邻字一截（「家」的竖钩连「之」的点、「左」的底横连「字」的宀）。vol05/09 改 1199/1570 格，多为去掉邻字连过来的笔画，本字越界的笔尖会被切掉几像素。
- 己已巳／日曰／日目 送审收口（`doc/research/己已巳日曰日目-送审收口-2026-10-22.md`）：① 文意 L2 表键容许远处漂移——目标字两侧各 3 字内逐字相同、远处至多差 2 个字位仍用表里的答案（`group_flow_l2_drift`，缺省 2；建表后重跑邻格放行字会变，约 40 格因此整条对不上）；② 共字组联合判——分差内候选单组装不下、装得下「组＋共字组」（日曰目三字紧咬）时也进流程，主组定字后共字组须同意或明说「其他」且 high（`group_flow_joint`，缺省开；目仍是真竞争者，不当陪衬）；③ 己已巳前一字也是族字（干支「己巳」第二字）时不查 L2 表。殿本 vol04–10 抽样 141 页对 dev：新放行 39、复核降审 1，逐格核 0 错；三组送审（不含遮挡）139→101，其中约 20 格靠补跑的 haiku 表，表推中心库后才生效。PATCH；只有 `seed_admit` 的 `code_hash` 变（85052303fa79a800→57ce247a18aaf27c）。
- 己已巳／日曰 第二轮收口（同一文档「第二轮」节）：① L2 表键比对时，本格窗口是「□」而表键有字的位不算差（坐标兜底等组流之后的补放遍会把邻格放进来，按成品建表时有字、组流时是 □；vol09:251「祭統曰春祭曰礿」6 格因此对不上，还漏掉 2 格放错的日）；② L1 规则 `jys-年號己巳`：年號末字＋己（或已／巳）＋◎ → 巳（参考文本 23 处 22 处是巳，另一处是语料讹字）；③ `ctx_l2.add_review`：建表时第二个模型复核，主模型同字只是置信不够、复核模型同字且 high 才收（sheldon 10-22 定；己已巳 104 格人工标注上 0 错），跑批仍只查表。抽样 250 页对 dev：新放行 32、降审 2（都是放错的日），逐格核 0 错；三组送审（不含遮挡）99→69，其中 23 格靠 Sonnet 复核后的 jys 表，表推中心库后才生效。PATCH；只有 `seed_admit` 的 `code_hash` 变（相对合并时的 dev：eeee3347742102a0→bff8f652ceae4de9）。
- 切分与印章三个开关改缺省开，不再逐册设（Sheldon 10-22 定）：`row_segment.layout_prior` 缺省读 `corpus/daizhige/layout_slots.jsonl`，本工作区没有这张表（没有逐列本的书）就当关、不报错；书 yaml 写了别的路径而表不存在照旧报错，写空串＝关。`seed_admit.seal_blank_page`、`lane_seal` 缺省开（殿本十册原本就逐册开着）。殿本 vol01–03 从此也走逐列格位约束：vol02／vol03 p4–40 从原图重跑 Step1–4，逐格全对 329→330、319→330（各 333 列），没有回退列。各册 yaml 里这几行变成多余，留着无害。vol01–03 的 Step3 起参数哈希变，判过期。
- vol07 p44（御製序首叶）抬头框整格被翻成实心黑条，登记 `inverted_rect` 预清理，`precleaned/vol07/44.png` 进仓；原来 Step1 抬头闸量不到第 7 列，「玉」整字丢出列图。配合中心库格位表覆盖（第 1、5、8、9 列出格抬一格，第 6 列从第 1 格起，daizhige 记错），这一页 36/36 列逐格全对。

## [0.5.6] - 2026-10-21

PATCH（sheldon 10-22 定发）。主要内容：印章系统化 1–4 期（新增 Step0 `seal_detect`，切分与遮挡格改读印章定位）、字框收缩 `cell_shrink` 1.10–1.15、字组判法重构成方法数组并新增五个码位归一组、旨㫖整字判法上线、啓啟与教敎模板库重建。相对 v0.5.5，`row_segment`、`cell_shrink`、`seed_admit` 三步 `code_hash` 变，另新增 `seal_detect`，**各书 Step0／Step3 起判过期**；其余 14 步不变。新组（zy sy sz gm xb zhi 及码位归一组 nei bie chu juan wan）要在册配置 `group_flow` 点名才生效；组模板库变了，配套出全局层新底库、各册改钉。rc 上全量测试：3786 过、39 跳过。

### Added
- Step0 印章定位 `seal_detect`（印章系统化第 1 期，用户 10-22 定）：排在 Step1 之前，只读原图，产物 `seals` 列出每页每方印的类别（`stain` 大印＝卷首叶、卷端页的斑驳藏书印；`crisp` 小印＝卷末「乾隆御覽之寶」）、规范空间外框、分数、来源。大印按 150 px 网格的中等墨点密度认（峰值 ≥ 20、近方形，排掉 p2 书签条）；小印用印章模板整页找，分数取「模板笔画处有墨比例 − 空白处有墨比例」，印压正文时也认得出（vol09 p265 原来认不出）。书级 `params.seal_detect.overrides` 可人核整页覆盖。殿本十册 1,707 页认出 26 页（大印 13、小印 13），我逐页看图没发现误报（待 Sheldon 核图定为标准）。这一期只新增产物，别的步还不读它，各书已有产物不过期（新步自己要算一遍）。设计见 Claude Doc「印章系统化设计」。
- 旨㫖（`zhi`）上线整字判法（`groups/ids_online` SPECS、`registry` 配 `config/groups/zhi`）：整字 HOG＋岭回归，模板来自 R2 整册产物对位文字（353 格，sheldon 更正 18 个旨→㫖），按册 5 折留出 margin 0.5 → 348 对／5 弃／0 错。`zhi` 需在册配置 group_flow 点名才生效，重跑归 M8。

### Changed
- 字组判法重构成**方法数组**（sheldon 10-22 定，`groups/methods.py`）：每组在 `FlowSpec.methods` 里登记一串方法，依次试，`combine=first` 遇放行即停、`agree` 全跑须一致；每个方法输出放行字或待定，带 0–1 置信度与留痕。八类：码位归一 `codepoint`（新；配新组 內内 nei、別别 bie、出岀 chu、卷巻 juan、晚晩 wan，单独成表 `CODEPOINT_GROUPS`、不进 `GROUPS`，glyph_match／rare_ref_coord 的全局字组集合不变，要在册配置 `group_flow` 点名才生效）、字频 `freq`、上下文固定匹配 `ctx_rule`、LLM 答案表 `llm`（两者合成子数组 `ctx`）、整字 HOG＋岭回归 `hog`、IDS 部件 `ids`、复合 `composite`（取框→方法，教敎、徵徴）、自定义函数 `custom`（量横、日曰宽高比、入人八分类器、库形最近）。算法与留痕名不变：殿本 vol04 共 65 页、56 组全开，seed_admit 产物与改前逐字节相同；再加五个码位归一组，65 页 9,688 格逐格不变（这批格已被 #372 的码位判等放行）。`seed_admit` 的 `code_hash` 变（`code_deps` 加 `groups.methods`，`flow`／`registry` 改写），其余步不变。
- 字框收缩 `cell_shrink` 1.15：1.13 挪走的跨格界部件，伸进本格超过 0.1 格的不再挪（`NEIGHBOR_PART_DEPTH`）。伸得深的多半是两字粘成一块，整块挪走挖掉了本字的笔画（vol09「兵」「標」「諸」、vol05「荃」「字」「後」，Sheldon 看图指出）。
- 小印压着的字也算遮挡格（印章系统化第 4 期，用户 10-22 定）：`occlusion.page_occluded` 在大印之外，加与小印框重叠 ≥ 0.3 的格，除去盖章空栏候选（格里的墨全在印笔画上）。这些格同大印：Step4 打 `seal_region` 旗，seed_admit 默认整理本字、审核卡归「印章遮挡」组，定字入库闸不建字形库。殿本 10 页小印页：新增 59 格，全在印压字的 vol09 p68／p162／p265、vol10 p87／p175（各 16／5／17／10／10）和 vol07 p134（1 格）；印落在空白处的 4 页不变。PATCH；`cell_shrink` 1.14、`seed_admit` 1.20。
- 字框收缩 `cell_shrink` 1.13：跨格界的连通体若不高于一字、墨至少六成二在格界外、离格外的墨不比格内的远，算邻字越界的笔画，从本格抹掉（`extractor.drop_neighbor_parts`；在上下各多一格的列条里找部件，Step3 选了折线的那条格界不查）。原先跨界的部件两格都留，一格多笔、一格缺笔（「上/下」「宜/賓」「聖/經」）。vol05/09 改 30/34 格，逐张看过，改坏 1 格（vol05 p122 c3「字」丢宀）。
- 切分 `row_segment` 1.34（印章系统化第 3 期）：大印压着列首的列（列首格一半以上在 `seals` 的大印框里）直接取逐列格位表的等距格网（抬头听表、格线就近落缝），不再在几张候选格网里按坏格挑。印泥斑点连着字，劈字、穿字都量不准：闸把列首斑点当抬头字（vol04 p3 c2/c3、vol05 p3 c3、vol10 p88 c1），DP 为躲斑点把格挤歪（vol07 p2 c1、vol09 p70 c1），字整列错一格而格号集合照样对得上。评测 `structcmp` 加「对位」口径（同页同格号的字格高度应一致，偏半格以上记错位），`flipcmp` 一并报，卷端页缺省在内。殿本七册 20 页印章页重跑：大印页错位列 12 → 0，逐格、字数两口径修好 0、改坏 0。PATCH；`row_segment` 的 `code_hash` 变。
- 遮挡格与盖章空栏改读印章定位 `seals`（印章系统化第 2 期之二）：`occlusion.page_occluded`（seed_admit `occluded_gate`、字形库入库闸、Step4 `seal_region` 旗共用的唯一入口）改为「与大印框重叠 ≥ 一半的格」，不再按格算墨点密度；`page_seal_blank` 改用小印框和它的笔画覆盖区（`seal_detect.stroke_mask`），不再在 (830,330) 窗口里找模板。修了两处旧坐标错：旧判据把右上原点的格框直接套在左上原点的原图上，量到的是左右镜像的位置，印正好在页中间才没出事。殿本十页大印页：遮挡格 1,226 → 1,290，新增的非空格 62 个（vol08 p2 印淡，旧判据只认出半方，占 57 格），减少 24 格（印框外的边角）。十页小印页：盖章空栏候选里的非空格减少 9 个（vol09 p162 c4、vol10 p87 c3/c4，都是压在印下的真字「文淵閣著錄」等，旧路径因坐标镜像误入候选），vol07 p134 多 2 个、少 1 个。没有 `seals` 产物的旧产物照旧走原判据。PATCH；`cell_shrink` 1.12、`seed_admit` 1.19，新读 `seals`，`code_hash` 变；`row_segment` 补登记 `seal_detect` 为代码依赖。
- 切分 `row_segment` 1.33（印章系统化第 2 期之一）：列端表空格「落在印里就记空」改读印章定位 `seals` 产物，删掉 `_seal_box`（窗口模板找印）和 `_empty_zone_seal`（表空段墨团）。大印按框量（格与印框重叠 ≥ 一半）；小印按笔画量：格里 ≥ 70% 的墨属于压着印笔画覆盖区的连通块（`_in_seal`），印边只压住一列一小半也认得出。顺带修好旧坐标错：原印框是左上原点、格是右上原点，卷末印正好在页中线附近才一直没出事。殿本七册 20 页印章页 Step3–4 重跑，与 dev 逐列对比：修好 0、改坏 0。PATCH；`row_segment` 的 `code_hash` 变，并新读 `seals`。
- 印章定位 `seal_detect` 1.1：大印外框改按版框定——紧贴版框上边与右边、边长＝版框宽（九列）的正方形（Sheldon 10-22 给的规律），不再用墨点密度区的外接框（偏大）；密度只判有没有大印。这一步因此挪到 `border_detect` 之后（读 `borders`），读不到版框才退回密度框。殿本 13 页大印逐页看图都贴合。小印不变。
- 啓啟（`qik`）整字模板库用 dataset 98 格重建（原 24 格＋R2 整册产物里对位文字与整字判法一致的 74 格）：按册留出门槛 0.5 → 97 对／1 弃／0 错（原 17／7／0）。qik 的 group_flow 指纹变。
- 中心库令牌缺省用读令牌：没设 `GUJI_DATA_TOKEN` 而有 `GUJI_DATA_TOKEN_READ` 时，`import open_guji_cv` 就把前者设成后者（云端 Default 环境只放 `_READ`／`_PROD`／`_EXP`，sheldon 10-21）。拉库、取 R2 字体包／产物包／语言模型不用再手动 export；推送照旧要显式设正式或实验令牌。不碰任何 Step，`code_hash` 不变。
- 字框收缩 `cell_shrink` 1.11：列端框线按全页线位认淡线。同一页各列的框线离版框一样远，先拿全页的实线定线位（`extractor.page_frame_line_offsets`，至少 3 列落在同一处），线位上下 0.04 格高内覆盖 0.1、跨度 0.6、断成至少 3 段的行也算线行——印得淡、断成虚点的框线单看一格认不出（覆盖 0.1–0.6、两头缺点）。压在线位上的字底横是一整笔（列尾「土」「士」），不剥。vol05／vol09 比 1.10 多改 161／248 格，逐格看图改坏 0，格的类型不变。PATCH；`cell_shrink` 版本与 `code_hash` 变，各书 Step4 起判过期。
- 字框收缩 `cell_shrink` 1.10：贴着版框的列尾格、列首格，把格里横贯内容窗口的版框细线（双边框的内框，印得细、常断成虚线）连同线外抹白（`extractor.strip_frame_line`）。原来 `strip_frame_debris`、`carve_end_edge` 剥不掉，殿本列尾字约一成带着一道横线进字块。线只在离格外沿 0.4 格高内找；线外还有成片墨的（「其」「兵」底横下的两点）是字自己的横，跳过；列首格要求线和字之间隔着白行；夹注格不剥。vol05／vol09 改 145／229 格，逐格看图改坏 0，格的类型不变。PATCH；`cell_shrink` 版本与 `code_hash` 变，各书 Step4 起判过期。
- 书级 `codepoints:` 并进 seed_admit 的语义判等（`codepoint_semantic`，缺省开；关掉回旧行为）：巻→卷、别→別、岀→出、晩→晚、內→内 在 `context_vs_ref`、`replace_align`、`match_replace` 等一切「语义同字」比较里按同一个字算，放行字最后落册指定码位；`group_flow` 文意 L2 表的键按码位归一再比（否则邻格新放行会让组内格误降）。起因：此前 `vmap` 不认这些码位对，整理本排异体、刻本与文意都对的格全被 `context_vs_ref` 拦下（殿本 vol04–10 送审里这类 217 格：卷巻 178、別别 33、出岀 4、晚晩 2）。没配 `codepoints` 的册产物不变；参数指纹不变（缺省值不进 dump）。PATCH；`seed_admit` 的 `code_hash` 变（合入 dev 时 5335145caae3→a4f8dc68effc），别的 Step 不变。抽样重跑这类格所在 140 页：新放行 216，降级 0，仍送审 1（被遮挡）。

## [0.5.5] - 2026-10-21

PATCH（Sheldon 10-21 定发）。glyph_match 的 `batch_knn`、`font_tier` 改为缺省开（vol06：glyph_match 959 s → 349 s，送审 142 → 143，两边都放行而字不同的 0 格）。相对 v0.5.4，8 步 `code_hash` 变：`border_detect`、`border_detect_gate`、`column_warp`、`column_gate`、`row_segment`、`cell_shrink`、`glyph_match`、`seed_admit`，**各书 Step1 起全部判过期**；其余 9 步不变。rc 上全量测试：3755 过、9 跳过；修了 8 条随 #366 进来、在有 CNN checkpoint 的机器上失败的测试（#370，只改测试）。

### Changed
- **glyph_match 两个提速开关改为缺省开**（用户 10-21 定，PATCH）：`batch_knn`（整页合批算近邻）与 `font_tier`（分级查库：先查刻本库，命中弱再查整库）。两个都开时两档都合批：刻本库那档每格都查，整库那档按 64 格一块惰性算，块里有命中弱的格才算，两档共用一份查询特征。显式写 `false` 关回去，关时不进参数 dump，参数指纹与 v0.5.4 的缺省相同。**会改产物**：glyph_match 参数指纹与 `code_hash`（4b3ff0e181cdc99d → a0b27c7c2fdaae05，其余 16 步不变）都变，各书 Step5-a 起判过期，下一次重跑整册重算。单开时的证据见 `doc/开关登记表.md`（batch_knn：vol06 1282 s → 367 s、送审 222 → 222；font_tier：粗校基准新增错放 0、送审 413 → 414）；两个同开（vol06 150 页，同一份上游，4 核云端，特征缓存热）：glyph_match 959 s → 349 s，从 glyph_match 到 seed_admit 1048 s → 431 s；`guji products diff` 送审 142 → 143（人审率 0.60% → 0.61%），放行转送审 2 格、送审转放行 1 格，**两边都放行而字不同的 0 格**。另修：库是空的（新书刻本库还没有字）时合批的矩阵乘出错、整页失败，改为逐格判。
- 切分 `row_segment` 1.32：印框的第二个来源——相邻列的表空段（表首字之上、末字之下，整列空的列就是整列）在同一高度都有像字的墨，就把这一团墨的外接框当印框（`_empty_zone_seal`），列端表空格落在里面的记空。补上模板认不出的空心印和模板框没盖住的印边。`_in_seal` 改收印框列表。PATCH；`row_segment` 的 `code_hash` 变。殿本修好 vol09 p68 c5/c6、p265 c4/c5/c6，vol05 p188 c7（另 p3 三列），vol09／05／06 全册改坏 0。
- 格位表 `scripts/dzg_layout.py`：读同目录 `layout_overrides.jsonl`（看原图核过的列，写要改的 slots/notes/half/raised 加 `why`），盖在 daizhige 推出的行上，重生成不丢；评测 `research/dzg_struct_prior/structcmp.py` 的参照同样按它改。首批 4 列（殿本 vol04 p11 c1/c4/c5、p79 c7：daizhige 起始格错一格、漏抬头、把「○」当空格）。代码不动，表变 → 用到这几页的 `row_segment` 产物过期。vol04 第 4 页起错列 3 → 1（另 2 列原来就切对了，错在参照）。
- 闸2 `column_gate` 1.12：页级周期估值偏离书级 `period_prior` 超过 `period_prior_tol`（缺省 10%，0 = 关）时回落先验，记 flag `period_fallback`。殿本正文页估值都在先验 ±5% 内；卷末大印、整页空白的页会被带偏（vol04 p127/128/220 估 89–95，vol05 p188 102，vol09 p69/162/163/224/225 79–127，先验 114–115），Step3 拿错的格高切，抬头格数、格网整列错位。修好 vol04 p127 c3（整列格线错半格）、vol09 p162 c3，表上改坏 0；其余页估值没偏，产物不变。没配 `period_prior` 的书不受影响。PATCH；`column_gate` 的 `code_hash` 与参数指纹变，各书 Step2 闸起判过期。
- 切分 `row_segment` 1.31：列端表空格记空（`_blank_frame_junk`）不再只看字格和單行小注格，被切成雙行小注半格（jiazhu_a/b）的印章墨也记空。PATCH；`row_segment` 的 `code_hash` 变。殿本修好 vol10 p175 c5、vol09 p265 c7，vol09、vol10 全册改坏 0（vol10 第 4 页起已无错列）。
- 切分 `row_segment` 1.30：格位表说只有一半有字（`half`）、判据又认成單行小注的格，按夹注半格发 `jiazhu_a`／`jiazhu_b`（缝取小注左缘，只发墨多的一半），不再发 `jiazhu_solo`。管列里没有雙行段时小写靠右的「臣」之类（1.26 只管列里有雙行段的）。`row_boundaries.segment_column` 的 `half_notes` 参数行为扩大，不传仍不变。PATCH；`row_segment` 与 `column_gate` 的 `code_hash` 变。殿本修好 vol04 p110 c1、vol07 p29 c9，两册全册改坏 0。
- 切分 `row_segment` 1.29：列端表空格里墨只是一两道竖线的格记空（有墨的像素列不到内容宽的 20%，`VLINE_COLS`；印框的边、界行残段）。PATCH；`row_segment` 的 `code_hash` 变。殿本 vol04／05 修好 vol04 p127 c7，改坏 0。
- 教敎（`groups/ids_online`，`jiao`）改用整字左上角一块（左 0–55%、上 0–46%）做 HOG＋岭回归：按册 5 折留出 93 格，门槛 0.4 → 87 对／6 弃／0 错（此前整字／U-Net／自动缝给字格 0 错覆盖 ≤8%）。`config/groups/jiao/ids_bank.json` 用 dataset 93 格重建（教 68／敎 25，含 vol01 四格教→敎更正）。jiao 的 group_flow 指纹变，seed_admit code_hash 变。记录见 `doc/research/形近字组实验记录.md`。

### Added
- `glyph_match.font_tier`（缺省关，GUJI-726）：分级查库，每格先只查刻本库；命中弱才查含字体域的整库，那一格与关着时相同。命中强＝判 same 或「unsure、首选 cov ≥ 0.98、比次优异字高 ≥ 0.03」，且首选字不是字组成员、没有形近对手。vol06 glyph_match 770 s → 606 s、vol05 1022 s → 770 s；粗校基准新增错放 0、送审 413 → 414。会改产物，开不开由 M9 定；关时产物与参数指纹不变（代码等价登记）。
- `guji cellvotes draft|write`（`feedback/web_votes.py`、`cli_cellvotes.py`）：网站精校页投票直接转人裁事件草稿。取票（数据目录快照／`--from-kv` 管理读／文件）→ 去测试票、同格同来源留最新 → 六档映射（与 ai-team `web_opinions.py` 同口径）→ 对正式库最新人裁（一致的跳过、要推翻的挂起）→ 对格位（现行 `cell_shrink` 对出单版 book-text `cord.json`，列被重切过的挂起）→ 「无字」缺省挂起；`write` 走控制台同一条写入路径（带锚、消费、按草稿内容判重）。殿本 vol04 004-r3 的 31 票回放：可写 19、格位对不上 6、无字 6，与 10-21 手工核对一致。不动 Step 模块，各书产物不过期。

### Fixed
- `guji pipeline` 每步一个子进程（`--isolate-steps`，多步时缺省）跑完后，父进程读 manifest 数失败页，有失败页就不自动存包、在 stderr 列出来（原来子进程里有页失败照样返回 0，父进程当全过：10-21 基线重跑 vol08 seed_admit 69 页全失败仍自动存了包）。返回码与单进程连跑一致（不加 `--stop-on-error` 仍是 0）。不动 Step 模块。

## [0.5.4] - 2026-10-20

PATCH（Sheldon 10-21 定发，vol04–10 基线重跑用）。`border_detect`（1.3）、`row_segment`（1.26、1.27）、`column_gate` 与形近字组 `group_flow` 的 `code_hash` 变，**各书 Step1 起全部判过期**。#345 改了 `config/groups/{jue,lih,qik,xu}/ids_bank.json`、新增 `xu/unet.npz`，配套语料库出全局层 b4，殿本 vol04–10 钉子账升 n=12、册 yaml 改钉 `corpus: 12`（v0.5.4 配 `corpus: 11` 会 CorpusDrift 拒跑）。
验收（rc 上）：全量测试 3709 过、14 跳过；修了 1 条随 #345 过时的测试（`test_repo_by_form_banks_load`：整字组不再要求 `by_form`）。

### Changed
- 边框探测 `border_detect` 1.4：抬头框加字凸出判据（`border_geometry._raised_text_top`，`detect_head_raise(text_rule=True)` 缺省开）。有的抬头框只印了粗外框、没有内细线，有的连顶线都没有，横线判据找不到，抬头字落在列图外。现在前面都没认下的列，主上边框上方 [btop−130, btop−45] 一段先去掉整段有墨的竖条（墙线），再按行看：像字的行（墨占比 0.1~0.6）占四成以上，并且至少一侧界行外 70px 内有墙线（覆盖 ≥ 0.5），就算抬头，inner_y 取抬头字上沿往上 8px。墙线这一道挡「上諭」那种字紧贴笔直版框的页。殿本 vol04／06／07 全部 506 页，只有预期的 6 列变（vol04 p65 c8、p84 c5、p11 c5，vol06 p58 c6，vol07 p46 c7、p77 c2）。Step1–4 重跑修好 4 列（vol04 p65 c8、p84 c5，vol06 p58 c6，vol07 p77 c2），改坏 0。PATCH；`border_detect` 的 `code_hash` 变，各书 Step1 起判过期。
- 切分 `row_segment` 1.28：印框记空挪进候选格网打分之前，跟框线碎墨一起「先记空再打分」（`_blank_frame_junk` 加 `in_seal` 判据；原来选完格网才记空的 `_blank_seal_cells` 删掉）。印框里列端表空格是單行小注格的也记空。印框查找抽成 `occlusion.find_seal_box`（`seal_blank_cells` 照用，输出不变）。PATCH；`row_segment` 与 `seed_admit`（`code_deps` 含 `occlusion`）的 `code_hash` 变。殿本 vol04／05／09 对旧产物修好 13 列、改坏 0（vol04 p130 页首噪点 5 列、p35、p191、p3 五列，vol09 p68 c7；对比基线里有些页不是最新代码出的，修好数偏高）。
- 形近字 IDS 路按组换法（`groups/ids_online`、`ids_unet`）：叙敘 用左右向 U-Net 一条折线切线（`config/groups/xu/unet.npz`，留出册覆盖 33%→87%）；絕絶、厯歴、啓啟 改整字岭回归；冊册 踢出 IDS 路（SPECS 删 `ce`）；教敎 不变。实验记录见 `doc/research/形近字组实验记录.md`。xu/jue/lih/qik 的 group_flow 指纹变。

### Fixed
- `glyphdb_admit` 取图前查绑定（规范 §9 F-10）：补消费积压时重切后格号顺移的按现格取字块，绑定判不该采信的不进库（计 `unbound`）。实时消费不受影响；不在任何 Step 的 `code_deps` 里，各书产物不过期。

### Added
- 字形库按版本钉（GUJI-727，设计 `doc/design/字形库按版本钉-细设计.md`）：`guji glyph-db snapshot` 出只读快照 g<N>（清单随 `config/` 进中心库、一个号只写一次，文本随 push 按 sha 进 R2），册 yaml `glyph_pin: N` 有快照时本册读字形库的步改用 `output/glyph-g<N>.db`、字形库指纹换成快照内容哈希；`pin-build`／`pin-list`／`pin-verify`／`snapshot-upload`，`db pull/sync` 与 `pipeline` 起跑前自动建库。没钉的册、钉了号没快照的册行为与指纹逐位不变；**17 步 `code_hash` 全部不变**。
- `scripts/zhengli/republish.py from-pack`：取别人跑好的产物包直接重发待审单，不重跑任何 Step——拉库、取包、按锚框核人裁绑定（包后新到的、按格号扣会扣错的、绑不上的都列进差异单「人裁合并」）、导出（文本版本读 book-text 线上值，单子头记包的 cv 版本）、prep，vol05 实测一条命令 4 分钟。`push --book-text` 顺带把同一次导出拷进 book-text、文本线升 minor、本地校验后提交到新分支；收尾提示请网站总管按顺序手动跑文本与待审单两段发布（每日定时里待审单比文本早 20 分钟）。不在任何 `code_deps` 里，各书产物不过期。
  - 后续修两处（vol04–10 实跑发现）：from-pack 自己设 `GUJI_WORKSPACE`（之前没设时人裁绑定读到 0 条）；原格号上有人裁、但人裁绑到别处或绑不上的格不再被 `pending_route` 按格号扣掉（新参数 `--keep`），照旧留在单上。
- `feedback/migrate_dedupe.py`：删整轮重发的人裁事件副本（规范 §9 M-3，原 O-8），记账、补锚档、金标 `source_events` 跟着改，带核对与 `gold rebuild` 比对；10-21 已写中心库（殿本 3,638 条、北行 76 条）。不动 Step 模块，各书产物不过期。

### Changed
- `guji pipeline` 整册（`--pages all`）从头跑到尾、没有失败页时，**缺省自动把产物打包存进 R2**（`products pack push`，标签 `<版本三段>-full`，不标 main；sheldon 10-21：免得忘）。`--no-pack` 或 `GUJI_AUTO_PACK=0` 关；没设 `GUJI_DATA_TOKEN`、存失败只提醒，不改返回码。不碰任何 Step，`code_hash` 不变。
- 边框探测 `border_detect` 1.3：抬头框向邻列延伸（`utils.border_geometry._extend_head_raise`，`detect_head_raise(extend=True)` 缺省开）。已认下的抬头列，邻列在同一高度（±18px）有淡一些的细锐线（墨占比 ≥ 0.12，够不上原来的 0.35）、线下有抬头字的墨（≥ 一半行）就并进同一个抬头块，再照旧过墙线判据。管内边框印得淡、被抬头字压着的列：原来这一列按普通列取窗，抬头字整个落在列图外。PATCH；`border_detect` 的 `code_hash` 变，**各书 Step1 起全部判过期**（Sheldon 10-21：过期不是顾虑），只有抬头框变了的页输出变。殿本 vol04／07／09 全部 621 页里 4 页的抬头框变了，Step1–4 重跑修好 4 列（vol04 p9 c8、vol07 p44 c8、vol09 p109 c5/c6），改坏 0（vol09 p106 c7 并进抬头块，切分不变）。
- 切分 `row_segment` 1.27：印框记空门槛 NCC 0.35 → 0.30（非印页实测最高 0.282；这里只动表说该空的列端格）。vol10 p175 修好 2 列；vol10、vol07 全册改坏 0。
- 切分 `row_segment` 1.26：`layout_prior` 加两处。格位表说只有一半有字的夹注格（`half`，如「無巡卷撫數採進」里的行内空格、段尾奇数字），列里有雙行段时按段缝（各段格缝的中位数）拆、只发墨多的那一半（`row_boundaries.segment_column` 新参数 `half_notes`，缺省 None 不变）。PATCH；`row_segment` 与 `column_gate`（`code_deps` 含 `utils.row_boundaries`，闸不传这个参数、输出不变）的 `code_hash` 变。殿本对 1.25：vol06 第 9/32/37/63 页、vol08 p46 修好 5 列，vol05 全册修好 3 列、改坏 0，vol09 全册不变。
  - 印框记空：模板（`config/seal_templates/`，「乾隆御覽之寶」）命中的印框里、表说该空的列端格记空（`steps.occlusion.seal_blank_cells`，NCC ≥ 0.35、重叠 ≥ 一半；进 `code_deps`）。管篆文刻得清楚、墨连成笔画的大印，碎墨判据认不出这种。vol05 p188、vol06 p149、vol09 p162、vol10 p87 修好 9 列；vol05、vol10 全册改坏 0。
- 跑批、冷启动再提速（GUJI-647 后续，PATCH；**17 步 `code_hash` 全部不变、产物逐字节不变**，改的都是引擎、登记表与不在任何 `code_deps` 里的模块）：
  - 页级并行新登记 6 步（`core/parallel.py`）：`column_warp`、`border_detect_gate`、`column_gate`、`row_segment_gate`、`align_ref`、`context_decide`（后两步 `warm_first`）。vol06 150 页串行／4 进程：8 步产物逐页 sha 相同，`column_raw`／`column_image` 各 1332 张列图逐张相同。`context_decide` 开了 `enable_online_llm` 时退回串行（新字段 `ParallelAudit.serial_when`）。
  - 跑一步期间每步参数只构造一次（`Engine._run_one_step` 与 `RunContext._params_memo`，并行 worker 每进程一次）：参数构造时要对 glyph.db 算人裁、库指纹，原来逐页在指纹、落盘、run_page 里各算一遍，vol06 seed_admit 主进程 600 多次。seed_admit 整册 185 s → 79 s，150 页产物与 manifest（指纹、参数哈希、上游）逐项相同。
  - `glyph-db rebuild` 补放人裁：遮挡查询（`feedback.consumers._occluded_lookup`）在一次 `glyphdb_admit` 里按册只解析一次 seed_admit 参数（原来逐页解析，补放 1180 条人裁、711 页占 95%）：补放 139 s → 25 s（剖析下），14 张表、补放报告、消费记账逐项相同。
  - `fold_compat`（`utils/cjk_compat`）只换正则扫到的兼容区段字符：整部语料有一个兼容字时原来逐字进 Python，align_ref 起跑折语料 4.5 s → 0.05 s，2 万条随机串与两部整理本逐字相同。
  - `guji db pull`：重建 glyph.db 的派生表示按 CPU 数多进程（同 `glyph-db rebuild`，原来单进程）；取图（R2）与向库要文本行同时跑；读令牌先问 `whoami`，不再白打一个注定存不上的快照包（约 9 s）。
  - 冷启动端到端第二轮（vol06 150 页，空数据目录、空图缓存、空缓存、空产物，4 核云端）：`db pull` 211 s（上轮图缓存是热的）→ 166 s（图全冷），`glyph-db rebuild` 133 s → 55 s，Step0–7 2028 s → 1878 s（seed_admit 185 → 99、column_warp 62 → 21、三道闸合计 62 → 35），close-check 35 s；合计约 41 分 → 36 分。

## [0.5.3] - 2026-10-20

PATCH（Sheldon 10-21 定发）。`row_segment`（1.23 → 1.25，新增 `code_deps` `utils.row_grid`）与 `column_gate`（`code_deps` 含 `utils.row_boundaries`，只加了缺省不走的格网入口，闸的输出不变）的 `code_hash` 变，各册 column_gate 与 Step3 起判过期；只有开了 `layout_prior`、命中格位表的页（殿本 vol04–10）输出变，别的书逐字节不变。

### Changed
- 切分 `row_segment` 1.25：`layout_prior` 列端表空格里的墨大多连不成笔画（落在面积 > 150 像素连通块里的不到 75%：印章的印泥斑点、篆文残笔）也记空。PATCH；`row_segment` 的 `code_hash` 变，各册 Step3 起判过期。殿本 vol04–10 全部页 10,620 列对 1.24 逐格 99.03% → 99.51%，修好 51 列、改坏 0（第 4 页起 99.33% → 99.55%，修好 23）；修的是各册首叶（p2/p3 藏书印）和卷端大印（vol04 p130、vol09 p70/p164、vol10 p88）。
- 切分 `row_segment` 1.24：逐列格位约束 `layout_prior` 加三处（只作用于命中格位表的页；开关关着、或没有表的书逐字节不变）。PATCH；`row_segment` 的 `code_hash` 变（新增 `code_deps` `utils.row_grid`，`utils.row_boundaries` 加了不跑 DP 的格网入口），各册 Step3 起判过期。殿本 vol04–10（第 4 页起 10,521 列）对 1.23 逐格 99.03% → 99.33%，修好 32 列、改坏 0；穿字格线七册合计 6061 → 5941。
  - 等距格网（`utils/row_grid`，用户 10-21：殿本正文每列严格 21 格、格高相近）作候选格网：格号按行墨投影的周期相位排，格线在 ±0.2 格内就近落缝。修列首印章、墨损处 DP 多切一格、整列格号错位（vol04 p6 c2、p8 c2/c4/c8，vol06 p33 c4）。
  - 各候选格网先把列端表空格里不像字的墨记空，再打分。
  - 不像字加「越过界行」（印章、墨污：墨伸到列的左右边上）；一页最后一列表行之后的列按整列空处理（卷末印章空列）。

## [0.5.2] - 2026-10-21

PATCH（sheldon 10-21 定发）。相对 v0.5.1 只有 `seed_admit` 的 `code_hash` 变（c1cc30263b355ed5 → e3566f98f5046f0d），其余 16 步不变。配套语料库（分层版本 P3 起）：全局层 b3（含 #332 的彝组模板库与 U-Net 权重）＋殿本书库 v10，十册钉子账 n=11、册 yaml 改钉 `corpus: 11`，`group_flow` 点名 `lv`、`zheng`（中心库 corpus-base rev 34273、siku-zongmu rev 34313）。**v0.5.1 配 `corpus: 9` 会因 `yi_560/ids_bank.json` 与 v9 清单不符被起跑校验拒跑**，各册重跑请用 v0.5.2。
验收（rc 上）：殿本 vol05–07 共 141 页 seed_admit，对 v0.5.1＋语料库 v9，送审 205 → 205、逐格无变化；全量测试 3695 过、38 跳过，1 失败 1 错误在 dev 上同样存在（`test_pagetype_model::test_model_roundtrip_and_gate_abstain`、`test_datastore_expbranch` 缺 PG）。

### Changed
- 彝组 `yi_560` 改走 U-Net 切三段（#332，`groups/ids_unet.py`，纯 numpy 推理，权重 `config/groups/yi_560/unet.npz` 1.0 MB；窗口法退为后备），模板库按 U-Net 切分重建。按册留出（超参也只在训练册选）82 格：79 对／2 弃权／1 错，窗口法同口径错 5。`seed_admit` 的 `code_hash` 变（38f5371fe3279014）。

### Fixed
- 中心库不再收人裁写锁 `*.write.lock`（空文件，曾被推进殿本、北行的 `files` 表，10-21 已从库里删掉）。

### Added
- 粗校基准（M9 D6-5，GUJI-669）：`open_guji_cv/exp/rough_bench.py`、`scripts/rough_bench.py build`（冻结页＋标签进测试集仓 `rough-bench/`）、`scripts/eval_rough_bench.py`（登记为 `guji eval run rough_bench`）。在各册 main 快照上用 `guji exp` 重跑 seed_admit（或从 `--from` 起），报正文送审率和有标签格的错放；有变体时**新增错放必须为 0**。人裁按绑定表对到快照切分，看图结论只收现行字＝当时显示字的格。不碰任何 Step，`code_hash` 不变。
- `scripts/zhengli/wave_report.py`（M9 D6-6，GUJI-670）：一波各册待审格按主成因码汇总，出成因分布、派单（按交给谁，列最常见的字对／字组码）、与上一波比的增减、粗校基准结果、下一波目标（`wave.json` + `wave.md`，贴 Jira）。只读产物。

### Changed
- 人裁事件规范 §9 F-6／F-7／F-8（原 O-1／O-6／O-7）：`guji db sync` 合并同批次撞号时本地新行顺延重编、本地记账等引用跟着改；`guji db import` 导完自动对导入的事件 route（`--no-route` 关）；`guji events lint` 新增 `W-unconsumed`；刻例库升格记账改写到 `feedback/promote.jsonl`，`migrate_v1` 能把旧的挪过去。不动任何 Step 的 code_hash。
- `guji exp`：`pages` 可以按册给（`{vol05: [3, 9], …}`）；`human_events` 标签读 `feedback/events/` 下全部文件、按 `target.book` 筛（原来只读 `<册>-*.jsonl`，H 道 `H-M7-…` 这类批名的人裁全漏了，vol04–10 只认出 1 条）；金标标签认 `expected.wrong`（只知道不是哪些字）。

## [0.5.1] - 2026-10-21

PATCH（sheldon 10-21 定发）。相对 v0.5.0，17 步 `code_hash` 全部不变（rc 上与 v0.5.0 逐步比对）。

### Added
- 语料库分层版本（#317，PATCH；**缺省不影响现有册**：没有钉子账的册，`corpus: N` 与指纹 `corpus-vN` 逐位不变，17 步 `code_hash` 不变）：语料库分全局（底库 b）／整套书（书库 v）／册 三层各一个整数版本；`guji corpus pin [--dev]`、`release`、`build/verify --vol`、`upload/fetch`；册有钉子账后指纹取清单内容哈希、不含版本号；册 yaml `corpus_dev: true` 开发中跳过清单校验（带它的册配置不许 `db push`）；≥1MB 的文本文件清单标 `store: r2`，内容按哈希存 R2。提示词模板占位符渲染 `groups/prompt_template.py`（不动 `ctx_l2`）。设计与 P3 迁移步骤见 `doc/design/语料库分层版本.md`。
- glyph_match 开关 `batch_knn`（GUJI-647 第 7 项，PATCH；**缺省关**，关着时产物与参数指纹逐字节不变）：一页的格每 64 个做一次「查询 × 整库」矩阵乘，库矩阵每 64 格才读一遍。库含字体域（17.4 万条、1.2 GB）时逐格算卡在内存带宽，vol06 全册 glyph_match 1282 s → 367 s。**会改产物**：浮点末位不同，vol06 23,517 格判决、字、cov 全同，8 格候选排序变；`guji products diff` 送审 222 → 222、变了的列 0。开不开按 M9 波次窗口定：书级 `params: {glyph_match: {batch_knn: true}}`。
- `guji audit changes <册> --base <上一基线产物根>`（M9 D5，GUJI-664）：列出新放行、放行字变了的格（`放行变化.md／json`）；zl.py 设 `ZL_BASE_PRODUCTS` 后这些格进联系页，看图闸要每格都有结论才过。联系页另存单格图与 `tiles.json`。
- `scripts/zhengli/vision_ask.py`（GUJI-665）：联系页每格交外部视觉模型看，`merge` 两家一致才算、不一致记看不清，`score` 对参照计分。智谱免费模型在 vol06 上误判太多（负结果，见 `doc/research/M9-粗校调研/E-…`），不默认接入。
- `guji audit reasons <册>`（M9 D6，GUJI-668）：每个待审格打一个主成因码（`review/causes.py`：A1–A9 切分／对位、B 码位异体、C 形近字组、D 遮挡、E 与整理本冲突、F 库缺字、G 对齐改字、H 库＝整理本仍被拦、I 证据不足），出 `reasons.json`／`reasons.md`（按码写交给谁）。`republish.py` 把码并进待审单的 `cause`、台账记 `reasons.cause`；`cls` 不动。vol06 175 格里「证据不足」8%。只读产物，不碰任何 Step。

### Changed
- 冷启动、内存、出口检查提速（GUJI-647，PATCH；**17 步 `code_hash` 全部不变**：`glyph_match`、`match`、`seeding` 的改动在 vol06 30 页、库含字体域时与改前逐字节相同，已登记代码等价）：
  - 字体域预建件（`clustering/font_pack.py`）：`glyph-db import-font` 先找同一套字体文件、字表、渲染代码出过的字体域（本机 `cache/fontdb/` 或 R2 `derived/fontdb/`，读令牌就够），整表拷进 glyph.db，与逐字渲染逐列相同、字体域指纹相同。两套 15.5 万字：渲染 12.6 分钟 → 拷表 43 秒（加下载约 1.8 GB）。从 R2 取来的包导完即删。推送手动：`glyph-db font-pack-push`（正式令牌）。`--no-pack` 强制渲染。
  - R2 通道（`datastore.packs.push_file`／`fetch_file`）改流式、可选 gzip，取时 8 段并发（实测单路 11 MB/s、8 路 44 MB/s）；旧 manifest 照认。
  - glyph_match 匹配器特征按内容缓存（`seeding._matcher_arrays`，`cache/glyph_feats/`）：字体域进库后库有 17.4 万条，每个进程建匹配器原要约 2 分钟（逐条解 PNG、算 HOG），命中缓存 2.4 秒；整库特征矩阵只存一份（原来列表一份、堆起来又一份），建库峰值 4.5 GB → 2.1 GB，命中时走 mmap、多进程共享页缓存。`GUJI_MATCHER_FEAT_CACHE=0` 关。
  - glyph_match 登记 `warm_first`：主进程建一次匹配器，fork 后共享。改前 dev 上库含字体域时 `--jobs 4` 四个 worker 各建一份（各约 3.5 GB），被 OOM 杀。
  - `guji pipeline` 跑多步时缺省每步一个子进程（`--isolate-steps`；`--no-isolate-steps` 退回单进程，`--json` 时不隔离）：vol06 单进程连跑到 seed_admit 主进程 3.5 GB，隔离后 seed_admit 1.95 GB、context_decide 1.48 GB。
  - 页级并行的内存登记：glyph_match 3.6 → 1.5 GB（warm_first 与特征缓存之后 worker 不再自建匹配器；vol06 冷启动主进程峰值 2.2 GB、主进程加 4 个 worker 合计 PSS 2.6 GB；按 3.6 算 13 GB 的容器只开得出 2 个进程），seed_admit 3.0 → 2.0 GB（实测主进程 1.95 GB、4 进程合计 PSS 3.3 GB）。
  - `glyph-db rebuild` 派生表示（归一、骨架、HOG）多进程算（`--jobs`，缺省 CPU 数），主进程按原顺序写库，14 张表与单进程逐行相同：殿本 1.85 万例 163 s → 38 s，整条命令连补放人裁 265 s → 133 s。`import-font` 的 `--jobs` 缺省仍是 1。
  - `close-check` 1a／`guji status`：一次 `status()` 里每步的参数只构造一次（构造时要对 glyph.db 算库指纹，库含字体域时 3 GB；原来逐页逐步现算）。vol06 close-check 粗校档 126 s → 31.5 s，各项结论逐行相同。
  - `guji cache verify`／`close-check` 1b：戳与现行产物对得上的页免查（引擎重跑一页先清再写、读时戳不对整页作废，这类缓存一定是这一代切的）。vol06 150 页 1.4 秒（原约 5 分钟）；`--full` 照旧全查。

### Fixed
- **seed_admit 并行时影子模型极慢（#255 引入，0.4.9、0.5.0 受影响）**：开了 `shadow_veto` 的册（vol05、vol09 等），影子模型（scikit-learn HistGradientBoosting）predict 用 sklearn 自带的 OpenMP，主进程暖机时按核数建好线程池，fork 出的 4 个 worker 各开 4 线程、16 线程抢 4 核，每页从几秒拖到约 700 s（vol09 实测）。worker 里用 threadpoolctl 把已加载的 OpenMP 运行库压到每 worker 线程数；vol09 20 页 4 进程 63 s、串行 102 s，产物逐页相同。产物从来不受影响，只是慢。
- 缓存页戳会把老缓存「洗白」（GUJI-647）：一页没戳、目录里却有记戳机制之前的老图时，惰性补一张新图（或 `cache warm` 收尾补戳）会给整页记上戳，`cache verify` 从此跳过它。现在这类页不记戳，留给内容校验。
- `--isolate-steps` 下某一步崩了（异常、护栏拒跑）父进程照样接着跑下游、最后返回 0；现在停在那一步、返回它的返回码。控制台取消工单（只 terminate 父进程）时把 SIGTERM 转给正在跑的那一步，不留孤儿接着写产物。

## [0.5.0] - 2026-10-20

MINOR（sheldon 10-20 定发 v0.5.0）。相对 v0.4.9 只有 `row_segment`（d5f4ceedcfbd2d06 → 89ea9a967e3dd407）、`cell_shrink`（17162d9e3ed6047f → f9206af1e771f0e5）、`seed_admit`（3337e7b0b2dc43ec → c1cc30263b355ed5）的 `code_hash` 变，其余 14 步不变；各册 Step3 起判过期。rc 上全量测试 3632 过、32 跳过，2 条失败在 v0.4.9 上同样失败（`test_cut_select::test_ckpt_fingerprint_empty_for_missing_file` 缺检查点，`test_datastore_workcopy::test_corpus_adopt_push_and_pull`）。

### Added
- 人裁事件规范 v1（#300，GUJI 人裁事件格式调研）：`doc/formats/人裁事件规范.md` 与 `formats/guji_feedback_event_v1.schema.json`；`guji events lint -w <工作区>` 按规范只读体检。全部「后到覆盖」统一按 `replay_key=(ts, batch, seq)`（`gold rebuild`、`route_and_consume`、`EventLog.resolve/pending`、`label_batches`、`vision` 重建、复核冲突、事件列表此前按批次名序，殿本 351 个单位、北行 11 个两种顺序取到的最终裁决不同，下次 `gold rebuild` 会按时间序改正）；`EventTarget` 从 key 补全空的 `book/page/col/slot`；`resolve(kinds=, unit=)`；控制台写入把秒级 `client_ts` 归一毫秒。PATCH；不在任何 Step 的 `code_deps` 里，17 步 `code_hash` 不变。
- 人裁事件历史遗留迁成现行格式（#321）：`python -m open_guji_cv.feedback.migrate_v1 --ws <工作区> [--apply]`（撞号／错文件、旧 id、空 target 字段、秒级 client_ts、`product_key` 两种形状；连带改 consumed、金标 `source_events`、补锚档；核对重放顺序与 `gold rebuild` 不变）；`datastore.importer.import_scans(only_paths=)` 只差分点名的文件。锚里切分产物的 sha 改写进 `anchor.cells_sha`，`product_key` 只留 `{step, key, fingerprint}`；lint 新增 `E-key-empty`、`E-product-key`，`E-id-shape`／`E-batch-file`／`E-client-ts-sec` 升为错误。中心库 10-21 已迁（殿本 import 118、北行 import 119）。PATCH；17 步 `code_hash` 不变。
- `scripts/check_release_tags.py`：发版后核对每个发进 main 的版本都有 `vX.Y.Z` tag、且 tag 在 main 主线的发版合并提交上（用户 10-20 定「打了 tag 才算发完」，写进 `doc/版本号规矩.md` 第三节第 5、9、10 条）。PATCH；不碰任何 Step，`code_hash` 不变。
- 字组：呂吕、徵徴 走在线 IDS 的「整字岭回归」判法（`groups/ids_whole.py`，`ids_online.IdsSpec.whole`；组 id lv、zheng）。按字分类（`by_form`）切缝比不了这两对（呂吕 差在中间连笔，徵徴 差在字中上部细节），改整字裁外框归一后二类岭回归（呂吕 取像素，徵徴 取字块中上部 HOG），判别值不够弃权。模板＝殿本 vol01–10 人裁事件格，建库与按册留一评测 `research/m7/lane1/build_whole_bank.py`。按册留一：徵徴 |d|≥0.6 → 38 对／37 弃权／0 错；呂吕 |d|≥0.5 → 62 对／8 弃权／0 错（vol07:4:4:21 按 sheldon 复看更正为呂）。PATCH；只有 seed_admit 的 `code_hash` 变（d277e5d75f708d82 → d8e0c8279a4419c2）。要在册配置 `group_flow` 点名才生效，字频表／册配置由收口线程改。

### Changed
- 切分 `row_segment` 1.23、`cell_shrink` 1.9：逐列格位约束 `layout_prior` 三处结构化改动（只作用于命中格位表的列；开关关着、或没有表的书逐字节不变）。PATCH；只有 row_segment（d5f4ceedcfbd2d06 → 89ea9a967e3dd407）、cell_shrink（17162d9e3ed6047f → f9206af1e771f0e5）的 `code_hash` 变，各册 Step3 起判过期。殿本 vol04–10（第 4 页起 10,521 列，对 v0.4.9 现行 main）逐格 98.79% → 99.03%，修好 27 列、改坏 1 列（vol09 p162 c3 卷末小计列，看图新切法更好，金标口径多一格）。
  - 候选格网统一打分：表格网、闸抬头格网（抬头级数表与闸不一致时）、无先验格网（前两者都劈了字、且不看表切出的字比表少时）按「坏格数＝劈开的字＋违表的格 → 劈字数 → 穿字格线」取最小。新增劈字判据 `_split_chars`（一个连通体被格线劈成两段、两段各占三成以上）。修 vol06 p94 c6 列首「二」被单切一格后丢失、vol07 p44 c8「年」被劈。
  - 列端框线残渣记空的范围从「物理首／末格」放宽到「表的首字之前、末字之后那一段表空格」，判据不变（首字上方隔一格的碎墨、斜笔残迹）。
  - Step3 给表认下的字格记 `layout_char`；Step4 列端渣格闸遇到这种格、且格里有成笔的墨时不判渣（列尾「一」被判 tail_junk，vol05–10 共 16 列）。白纸照样判空。
- 请审单（`guji audit sheet`）第 4 节按已导入的看图结论自动填「看图判错、人还没裁」的格，新增第 5 节「看不清」；原来要会话手工追加。不碰任何 Step，`code_hash` 不变（M9，GUJI-653）。
- `scripts/zhengli/zl.py`（M9 基线跑 vol06 整册后，GUJI-653／654）：新增 `db`（拉中心库）、`pending`（待审单草稿，只给 2c 核数、不上线）两步；书 yaml 改从数据目录 `books/` 找；稀疏克隆按 `<书目录>/data_full/<丛编>/<册>/` 取本册原图；BrokenProcessPool 归「疑似内存不足」，前台、后台都减半并行续跑；缓存只在校验报错时 `--fix`；导出不再缺省 `--text-version 0.1.0`，要 `ZL_TEXT_VERSION`；`close` 改跑粗校档 `--tier rough`，出 R1–R5 报告、2d 列交代草稿，剩下的活写 NEXT.md。`collect_exit.py` 加 `--close-check-json` 复用已跑的体检（省一遍约 5 分钟）。
- 新增 `scripts/zhengli/republish.py`（GUJI-680 第一步）：一册重跑后重发待审单。`prep` 按现行产物出新单（audit alt → pending_list → pending_route 扣已人裁 → 雪碧图），rev 按线上单自动加一，出差异单（去掉的格按「人裁过／机器放行了／格号没了」分，列出旧 rev 上的网站精校票）；`push --yes` 才写进数据目录并记台账，`--sync` 再推中心库。不碰任何 Step。

### Fixed
- 语料库清单不再收字组 `config/groups/*/prompt.md`（只给离线 L2 拼消息，Step 不读）；老清单里登记了的也跳过核对。此前改提示词（cc6f455f）会让钉了 corpus 的册在 glyph_match 起跑前报 CorpusDrift 拒跑（M9 基线跑 vol06 撞上，GUJI-636；PATCH，各步 code_hash 不变）。
- 并行限流按容器内存算：可用内存取 /proc/meminfo 与 cgroup 上限（减去已用、不算页缓存）中小的；glyph_match 单进程登记从 1 GB 改为 3.6 GB（导了字体域后 vol06 实测 3.4–3.7 GB，原登记让 4 进程在 14.3 GB 容器里被 OOM 杀）。只改进程数，产物与 code_hash 不变（M9 基线，GUJI-636）。
