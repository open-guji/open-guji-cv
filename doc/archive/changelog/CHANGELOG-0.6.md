# Changelog 0.6.x（归档）

> 本文件是仓根 `CHANGELOG.md` 中 0.6.x 各版本段的原样归档（2026-12-07 按 MINOR 拆出，条目未改）；现行版本见仓根 [CHANGELOG.md](../../../CHANGELOG.md)。

## [0.6.39] - 2026-11-10

- PATCH（A31 11-10，sheldon 定）`republish.py push／edit-cell／add-alt／add-sprites --sync` 触发网站 proofing-sync 时带 `only=<书>/<章>`（原先 push 等没设 publish_only，整站发布，整站冒烟要好几分钟）。L0（只改发布触发）。

- `human_chars`：人裁因现格字块图拿不到没法认格时，每册 ≤ 20 条默认放行（记 warning，事件不删），超过 20 条才报错拦下；`GUJI_ALLOW_LOST_HUMAN=1` 仍可无上限放行（PATCH，ZM-殿本二册 11-10，sheldon 定）。只改报错路径，产物不变；`lookup.py` 若在某步 `code_deps` 里，该步指纹会变，需要时用 `scripts/code_equiv.py` 登记。

## [0.6.38] - 2026-11-10

- 发版说明（A31 11-10）：从 dev 83bd46b 切，含 #1366（row_segment 1.49：卷端题列起格把框线记空格照旧算上，修 #1357 带来的格号后移，史記 01 p119 c2）。各书从 row_segment 起过期。

## [0.6.37] - 2026-11-10

- 发版说明（A31 11-10）：从 dev 1520d9b 切，含 #1361、#1363（待审条目化：换单逐格对条目、add-cell）、#1362＋#1364（border 越界修复，登等价，不过期）。待审条目要 guji-manager ≥ v0.4.35（旧 manager 照旧整张换单）。

- PATCH（A22 #1362，A31 登等价）`impl/keben/border` 外框采样列越过图宽时去掉（史記09 年表页 border_detect IndexError）；只影响原先崩的页，登 `core/code_equiv`（keben 3 页逐字节相同＋代码论证），各书 border_detect 不过期。

- PATCH（A31 11-10，待审条目化第 2 步）`republish.py add-cell`：单上加一格不换 rev——开待审条目，现行字块图单独出一张 webp（文件名按内容 sha256，传 R2），条目带它、导出时并进 `sprites[]`，网站照旧发布。L0。

- PATCH（A31 11-10，sheldon 定待审条目化）`republish.py push` 换单改为逐格对待审条目（guji-manager `review/pending_items`，`guji pending`）：没变的格条目不动、变了只改字段、新格开条目、不再待审的关掉、人工撤下的不放回；格号与图块指纹（字块图 sha1）都记；导出的整张单每格带 `id`／`ver`（网站按条目记票）。`edit-cell` 有条目时改条目。manager 没有条目模块时照旧整张换。L0。

## [0.6.36] - 2026-11-10

- 发版说明（A31 11-10）：从 dev 7917fa4 切，含 #1354、#1355（edit-cell 单格原地改）、#1356、#1357、#1358（row_segment 1.48 列端框线格记空，各书从 Step3 起重算）。配 guji-manager ≥ v0.4.34。

- 改切分（A22 P5 11-10，#1357）`row_segment` 1.48：列端物理首／末格只有版框线的记空（各书一律），列上打 `edge_frame_only`，格上打 `frame_line`（「不是字」标记，A31 定名，manager resolve 的 `new_not_char` 认它）；软参数 `manual_cells_fingerprint`。**各书从 row_segment 起过期**。同一列别的格 slot、格号、锚不变；book-text 导出时这一格不再出字。
- PATCH（QTW/A22 11-10，#1356、SJ #1354）`seg_screen` 加三项筛查；`seg_pins_retire` 取建钉理由、`keep_for` 的钉子判留。L0。
- PATCH（A31 11-10，sheldon 定「先单格原地改」）`republish.py edit-cell`：线上单单格原地撤下（挪进 `withdrawn[]`）、放回、改说明，不换 rev、不动别的格，已投的票照旧有效；每次操作记 `edits[]`。换单（push）时上一版撤下的格照旧撤下。L0。

## [0.6.35] - 2026-11-10

- 发版说明（A31 11-10）：从 dev d0de2985 切，含 #1333（撤库重审闸）、#1349、#1350（待审格现行有字则 book-text 不动，撤库重审格也保持）。配 guji-manager ≥ v0.4.34。

- PATCH 撤库重审格自动上单（A23，Sheldon 11-09「不论什么版本，撤库就给这格出待审卡，人裁定了再改 book-text」）：`scripts/zhengli/republish.py` prep 读带 `review` 的撤库事件，撤库后没人再裁的格并进复审清单（卡片头显示「撤库重审」），book-text 不因此改字。L0（脚本，不进指纹）。
- PATCH 撤库重审闸 `seed_admit.evict_review`（缺省开，A23，Sheldon 11-09）：库内刻例审阅卡上「撤库」的格（带 `review` 的 `glyph_audit evict` 事件，guji-manager 审阅页出）机器放行一律退回待审（doubt `evict_review`，待审原因 seg_defect）；`feedback/lookup.evict_review_cells`。seed_admit 指纹变；没有这类事件的书产物不变。
- PATCH（A31 11-10，A23 要）`hold_pending_current` 把撤库重审格（`feedback.lookup.evict_review_cells`，cv#1333）也算作待审：现行有字则文本不动，现行是 □ 且无候选也保持 □，人裁定了才改。cv#1333 没并入时自动跳过。L0。

- PATCH（A31 11-10，用户定）`republish.py` 入库前加 `hold_pending_current`：待审格现行 book-text 已有字、首选字不同时文本不动（等人裁定了再改，少改 book-text 提交）；现行是 □／缺格才写首选字。需 guji-manager 含 `apply_pending(current=)` 的版本，旧版跳过并提示。L0。

## [0.6.34] - 2026-11-10

- PATCH（A31 11-10，用户定删 book-text 各书 CHANGES.md）`scripts/zhengli/republish.py` 的 `bump_book_text` 不再传 `--pr TBD`，改收 bump_original 打印的「版本记录」行写进 book-text 提交信息。与 manager、book-text 同名 PR 配套。L0。

- PATCH（A31 11-09，SJ 反映史記 r20 manifest 的 manager_version 为空）`core/contract.manager_version()` 在没设 `GUJI_MANAGER_VERSION` 时取已装 guji-manager 的版本（`m<版本>`，与 manager 子进程口径一致），没装仍为 None。只供审计，不进指纹，L0。

## [0.6.33] - 2026-11-09

- 发版说明（A31 11-09）：从 dev 93e03bc 切，含 #1338、#1339（rerun_prep 修复）、#1340（删 decision_build，book-text 只录首选字）。

- PATCH（A31 11-09，用户定 book-text 只录首选字）删 `scripts/zhengli/decision_build.py` 与其测试；`text_release.py run` 的 G1 改为「线上单待审清零」（不再生成 decision.json、不再算「看不出」占比）；`export_guji_format.py --pending` 提示改为写首选字、不写 pending_reason；runbook E3 注明废弃。待审信息、候选、人裁事件都在 KV。L0（不影响切分／识别产物）。

## [0.6.32] - 2026-11-09

- 发版说明（A31 11-09，A24 要）：从 dev 56f6227 切，含 #1332（seed_admit `textlayer_ref_gap`，缺省关）、#1334（rerun_prep 工作区完整检出）、#1335（#1332 的 code_equiv 登记，殿本 vol04 38 页逐字节相同，seed_admit 指纹不变）。
- 文档（书级代码第 5 步）：`doc/参考/切分代码结构.md` 改成三层（seg／impl 缺省实现／书仓 code/）、各书怎么改自己的切分与出 k<N>；`doc/版本号规矩.md` 加「四库版本号与书级代码」一节；`doc/开关登记表.md`、Wiki「各书一览」换新路径。
- PATCH 书级代码：起跑前比对书仓 `code/` 与 `k<N>` 清单时不算 `*.md`（改 README 不再让钉了 `code: N` 的册拒跑）；设计文档补打 tag 走中转站的用法。L0。
- PATCH 登记 #1332（seed_admit `textlayer_ref_gap`，缺省关）的代码等价：殿本 vol04 新图 38 页与改前逐字节相同，seed_admit 指纹不变（L0）。

## [0.6.31] - 2026-11-09

- 发版说明（A31 11-09，SJ 要）：从 dev 43af102 切，含 #1326–#1328（书级代码 v0.7.0 系列第 1–3 步，L0，各书 code_hash 不变）。史記 r20 切分层钉本版。

- PATCH（v0.7.0 系列第 3 步）史記、全唐文的书级代码搬出 cv：`books/shiji_wyg`（roster_segment、roster_glyph、jiazhu_step、defaults.yaml、samples.yaml）→ 书仓 988g3f0wsu `code/`，`books/quantangwen`（row_boundaries、jiazhu_split、samples.yaml）→ 书仓 995ejelvk0 `code/`，各出 `k1`；相关 6 个测试文件随走（书仓 `code/tests/`）。`seg_set.OVERRIDES` 清空、`SEG_SETS` 去掉 shiji_wyg／quantangwen：**跑这两部书的工作区必须是带 `code/` 的书仓**，没有就报错（不会悄悄走殿本）。等价登记在书仓 `code/equiv.yaml`（moved＋只改 import 的 entries），两部书各步 `code_hash` 与搬前逐位相同（L0）。`scripts/seg_samples.py` 认工作区书仓的样页单。
- PATCH（v0.7.0 系列第 2 步）刻本/现代/自由三条版式的缺省实现改名：`books/siku_zongmu` → `impl/keben`、`books/beixing` → `impl/modern`、`books/zengguang_youxue` → `impl/free`（样页单、defaults.yaml 随走；seg_set 名不变，`seg_set.IMPL_OF`/`set_dir` 对照）。搬家登 `code_equiv.MOVED`、只改 import 的登 ENTRIES（`_MV_IMPL`）：5 套书 × 23 步 `code_hash` 逐位相同（L0）。外部 `from open_guji_cv.books.siku_zongmu…` 要改成 `impl.keben`。
- PATCH（v0.7.0 系列第 1 步）书级代码：各书工作区仓 `code/` 挂成 `guji_book.<name>`（`core/book_code.py`），`seg_set.resolve` 先查书仓覆盖；册配置新键 `code: N`（`k3`）钉书级代码、简写 `pin: c31-g19-m2-k3`（`core/lib_pins.py`）；起跑前钉了 `code:` 的册校验 `code/releases/k<N>.json`；`book_api` 公开面；`guji code` 搬在 guji-manager ≥0.4.30。没有 `code/` 的工作区行为不变：5 套书 × 23 步 `code_hash` 逐位相同（L0）。设计 `doc/design/书级代码.md`。

## [0.6.30] - 2026-11-09

- 发版说明（A31 11-09，QTW 要）：从 dev 11ec58c 切，多 #1322（row_segment `grid_end_fit`）、#1323（seed_admit `solo_cal_allow`／`lead_5b`），都缺省关、关时逐字节不变（code_equiv 已登记），版本号不升。全唐文 001–003 front10 钉本版。

- seed_admit 书级开关 `solo_cal_allow`（字组／形近白名单，库首位＝5-b 首位、cov≥`solo_cal_5b_cov` 才放）和 `lead_5b`（无参照格库与 5-b 不一致、5-b 首位领先明显时放 5-b 首位，通道 `match_lead_5b`）（PATCH，形近字线 11-09，全唐文 001–003 front9 逐格看图定门槛），都缺省关、关时逐字节不变（code_equiv 已登记）。

- row_segment 书级开关 `grid_end_fit`（PATCH，A22 11-09，ZM 派单 vol28 列尾下溢）：等距格网末线顺末字墨推到白段或下版框线上沿（`books/siku_zongmu/row_boundaries.fit_grid_end`），缺省关、关时逐字节不变（code_equiv 已登记）；vol28/89 列尾下溢 8.4%/4.3% → 0.2%。

## [0.6.29] - 2026-11-09

- 发版说明（ZM 11-09）：从 dev 3b1e330 之后切。含 #1317（border_detect 页级覆盖 hline_hints）；0.6.28 的 rc 切在 #1317 之前，不含它，本版补上。0.6.27 误打在 dev 上、0.6.28 缺 #1317，殿本第 9 轮钉 0.6.29。

- border_detect 页级人给上／下版框位置 `hline_hints`（PATCH，A22 11-09，GUJI-758）：册 yaml 写 `params.border_detect.hline_hints: {页: {top: y}}`，线放在人给的 y、倾角按附近粗框条量；殿本第 9 轮上版框认错 10 页（抬头框贴图顶）用。缺省空不进 dump，code_equiv 已登记，没写的页产物不变。

## [0.6.28] - 2026-11-09

- 发版说明（ZM 11-09）：从 dev 449bbbc 切。多 #1315（`ss_count` 一横之下竖画两侧磨残碎墨当士，two_frag，殿本 r8 Z04 十士 12 格；`groups/bars.py` 变，ss_bars 产物过期）、#1311（待审单上排除名单无人看过的格）、#1318（`edge_pair_to`）。**v0.6.27 tag 误打在 dev 提交 3d179a8 上（没走 rc→main，不含 #1311、#1318），不用，本版取代它**；tag 不改不删，按规矩发新 PATCH。

- seed_admit `edge_pair_to`（缺省 `freq`＝旧行为、不进 dump，版本号不升，code_equiv 登记；A24 V01 定案 11-09，sheldon 经 ZM GUJI-756）：`edge_pair` 放哪一形按书定。`lib` 放库首位（刻形，殿本按刻形转写，「同字」只表示这格可以不人审、不写暂归一，evidence `decision: keben`）；`ref` 放整理本字（史記、全唐文按整理本录，`decision: ref`）；`freq` 照旧放字频高的一形（`provisional`）。

## [0.6.26] - 2026-11-08

- 发版：从 dev 6f58b53 切，多 #1309（eval_sim_bench）、#1310、#1312；产物、指纹都不变（L0）。殿本第9轮用（ZM GUJI-758）。
- `republish.py push` 文本推进 book-text dev 后现算锚点类待审原因 A01–A03（PATCH，A31 11-09，方案 8.9，#1312）：写线上单之前调 `guji closeout derive`，以推前的 dev 为 A03 漂移基准，先清后算、幂等，盖掉出单时算的 A01/A02；本章没有标点／专名或没推文本就不跑，失败只警告、不拦推单。`issue`（换单）经 push 一并生效。不动产物、指纹（L0）。
- `republish.py` 出单时现算锚点类待审原因（PATCH，A32 11-09，方案「标 main 后自动收尾」8.9）：新增 `add_anchor_reasons`，给了 `--book-text` 就调 guji-manager `closeout.plan.stamp_pending`，把标点／专名锚点对不上的格写成待审原因 A01 `anchor_miss`／A02 `add_del`（deferred，不出字卡、不算人审率；一格多因主因不变、其余进 `pending_reason_also`）；manager 没有该模块或没给 book-text 就跳过。不动产物、指纹（L0）。

## [0.6.25] - 2026-11-08

- 发版：从 dev f24811b 切，多 #1303（auto_cycle 失败还原工作区）、#1306（solo_cal）；seed_admit 仍 1.82、row_segment 1.47。全唐文 front9 用。
- seed_admit `solo_cal`（＋`solo_cal_tiers`、`solo_cal_skip`、`solo_cal_5b_cov`，缺省关、关时逐字节不变、不进 dump，code_equiv 登记）：无参照格 5a 校准直放，通道 `match_solo_cal`。cov≥.98＋gap≥.03 或 cov≥.95＋gap≥.05；另一档库首位＝5-b 首位且 cov≥0.95。形近表首位、字组、己已巳于干曰日代伐遣遺真、near_form／occluded 等疑问不放。全唐文 front8（中心库 914128）本机实跑放 1,442 格（去 真 后 1,426），抽 80 格看图未见错（形近字线 11-08，Sheldon 定）。

## [0.6.24] - 2026-11-08

- 发版：从 dev 6abb2b8 切，多 #1296、#1297、#1298、#1299（row_segment 1.47）、#1300、#1301、#1302；seed_admit 仍 1.82（新开关都缺省关、code_equiv 登记）。全唐文 front9、殿本第9轮 vol01 职名页用。
- row_segment 1.47：殿本职名页大字雙行整段分栏＋「臣」上限 0.9em，**一律生效、不是开关**（取代刚合的 #1298 里缺省关的 `roster_lr_run`／`roster_side_max`，那两个参数删掉，没有册写过）。整段分栏有护栏：整段分栏的扁块（高 <0.6 宽）比逐带处理多过 2 个就整段不认（全唐文 001 p35 c6 左行 28 字被谷点劈成 46 格，QTW 11-08 报）。雙行段开头右行单独一个窄字（p88 c5/c6/c1 的「太」「太」「經」，Sheldon 11-08 指出）也认 jiazhu_a（`_lead_in_jiazhu`）。殿本只有 vol01 有职名页，87–130 页只有 87、88 两页有雙行列（7 列）；396 列变 12 列、看图全对。row_segment code_hash 变，殿本各册 Step3 下次重跑过期（史記职名页走自己的实现，不变）（A22 11-08）。
- seed_admit 自适应门槛二期（缺省关、关时逐字节不变、不进 dump，code_equiv 登记）：`solo_adapt_near_slack`（＋`solo_adapt_near_gap` 0.03）差本字自比分位不到 slack 的格须领先 ≥near_gap；`solo_adapt_nf_ok` 首位不在形近表／字组时 near_form 疑问不拦（窗口内形近表对手照拦）。全唐文 front8 001–003 在中心库 914091 上本机从 seed_admit 起实跑：solo_adapt 多放 967 格（与离线看图清单一一对上，存疑 1）（形近字线 11-08）。
- seed_admit front7 三档（缺省关、关时逐字节不变、不进 dump，code_equiv 登记）：`num_run_cov_5b`（＋`num_run_gap_5b` 0.02）：5-b 首位作证、原门槛之下的数字格 cov 降档；`solo_adapt_risk_gap`：高危对手落后够多就不拦；`solo_adapt_abstain_ok`（＋`solo_adapt_abstain_skip`）：首位不在字组、只被 group_flow_abstain 挡的格照自适应门槛判。全唐文 front7 001–003 本机从 seed_admit 起实跑：num_run 多放 598、solo_adapt 多放 235（形近字线 11-08）。
- seed_admit `solo_5b_same_cov` 修：书级开 `consensus_fallback` 时无参照格的共识 same 全被退回 unsure，same_cov 一格都认不到；改看退档前的 glyph_match verdict。全唐文 front5 002/003 本机实跑 match_solo_5b 2,035→3,362、1,185→1,825（形近字线 11-08）。
- seed_admit `solo_adapt_pct`（"p10"／"p25"，缺省 None＝关，`solo_adapt_*` 不进 dump，关时逐字节不变，版本号不升、code_equiv 登记）：无参照格按字自适应门槛，通道 `match_solo_adapt`、不入字形库。cov 门槛取该字库内刻例自比分布的百分位（下限 0.94），5-b 首位须就是库首位（不认异体），领先 ≥0.01，窗口内对手是高危字对（库内互比自动算出）或形近表就不放，并比互比上限。字表由新脚本 `scripts/char_cov_profile.py` 出，放中心库 `config/groups/char_cov_profile.json`。全唐文 001–003 待审离线：p10 档放 2,221 格、按字排图全看未见确定错放（存疑 6），p25 档 1,250 格（存疑 2）（形近字线 11-08）。

## [0.6.23] - 2026-11-08

- 发版：从 dev 7a3b278 切，第8轮用。多 #1248、#1290、#1291（seed_admit 1.82）、#1292、#1293。
- groups yr 数横（#1248）：两横时上横连续度 <0.5 弃权（`upper_broken`）；殿本 r7 Z04 yr 36 格里 18 格改弃权；846 个已放行一／二格中真「二」被弃权 2.7%（弃权不放错）。`groups/bars.py` 改了，各书 yr_bars 下游过期（A24 11-08）。
- seed_admit `num_run_juan_cov`（缺省 None＝关，不进 dump）：num_run 开着时，紧挨数字串前面的「卷」（后一格是数字）cov ≥ 这个值也放；`solo_5b_same_cov`（同上）：solo_5b 开着时，库已判 same 的格 cov 门槛降到这个值。全唐文 002／003 front4 看图：「卷」409 格全对；0.95 档 same 格 1,961 格未见错放（1 格 費 存疑）。版本号不升、code_equiv 登记（形近字线 11-08）。
- seed_admit `num_run_cov`／`num_run_gap`（缺省 None＝关，不进 dump，关时产物逐字节不变，版本号不升、code_equiv 登记）：无参照格「数字串里的数字」放行，通道 `match_num_run`、不入字形库。库首位是数字、cov 够、领先够、同列同半格前后至少一格也是数字，护栏只认 never_match／无护栏，疑问只认 near_form、库 unsure／same 被拦、上下文 margin、字组弃权。全唐文 001–003 front3 姓氏韻編卷数小注逐格看图 0.995／0.01 档放 1,730 格、0 错（形近字线 11-08）。
- seed_admit 1.82：规则 A（rare_ref／rare_ref_sparse）不在折叠组待文意的格（`evidence.fold_pending`）里拿整理本字定组内字；折叠组 `fold_ref_char: false` 本来就是不信整理本（殿本 vol41:55:4:19「六日僧道」被放成日，应为曰；r7 殿本 vol20–99 只影响 2 格，另一格 vol64:51:2:10 回待审）（A24 11-08）。
- seed_admit `solo_5b_char_ok`／`solo_5b_human_min`（缺省 None＝关，不进 dump，关时产物逐字节不变）：solo_5b 的字级白名单，库首位字须在名单里或本书人裁刻例 ≥ human_min 才放。全唐文留出检验错放 牟→年（库里 3 条刻例全自动进库）后，改成人看过刻例的字级名单；通用「人裁≥1」闸砍 56% 放行格且挑不出错，不做。

## [0.6.22] - 2026-11-08

- 发版：从 dev 6e8127b 切，只多 #1279（参校本属性 B 块：align_ref／row_segment 按 reference_profile 分支，未声明的册不变；殿本、史記逐字节相同）。全唐文 001–003 钉本版从 align_ref 起重跑。

## [0.6.21] - 2026-11-08

- 发版：从 dev 76fd114 切，只多 #1282（border_detect `top_edge_reslope`，缺省关、逐字节相同）。殿本 vol14 换新图钉这一版开它（p45 上框贴图顶）；其余 vol01–19 仍钉 v0.6.20（两版关开关时产物相同）。

- border_detect `top_edge_reslope` 上框贴图顶时连倾角重找（书级，缺省关、关时不进参数 dump；A22，vol01–19 换新图 11-08）：新图按版框裁、上方只留几十行，抬头框顶、纸边暗条会贴着图顶，联合搜索在图顶截断处拿到窄峰高分、倾角也是假的（vol14 p45 上框落在 y=0、倾角 0.035，真框在 128–146 行），整页抬头列格网偏一格。开关开时上框贴图顶就在 ±0.05 各档倾角里找离开图顶的最好峰。vol14 p45 c1/c3 修后与旧 ★main 对齐。殿本建议与 `bottom_lock_reslope` 一起写进 book_defaults，从 border_detect 起重跑。

## [0.6.20] - 2026-11-08

- 发版：从 dev c074583 切，只含 #1283（seed_admit 撤回 1.81，#1277 改登记 code_equiv）。在 1.81 下算的册钉本版不过期；第8轮门槛写 cv ≥ v0.6.20。

- seed_admit 版本号 1.82 撤回 1.81：#1277 `group_flow_llm_half_groups` 缺省空时逐字节不变，改用 code_equiv 登记（史記 vol02 18 页对 1cefd43a 逐字节相同）。各书在 1.81 下算的 seed_admit 不再因 #1277 过期；已在 v0.6.19（1.82）下重算的册换到本版会再判过期一次（A31 请求，A24 11-08）。

## [0.6.19] - 2026-11-08

- 发版：从 dev 1a9d029 切（seed_admit 1.82），含 #1266–#1278（A22 #1271 colgeom 认 ruled_warp、#1272 下框越界不崩＋bottom_lock_reslope；A20 #1273 参校本属性 A 块；A24 #1268/#1278 solo_5b、#1274 rare_charset、#1277 group_flow_llm_half_groups；#1275/#1276 刻例按来源分列）。殿本 vol01–19 换新图钉这一版。

- solo_5b 接可信刻例与借库（参校本属性 C1/C4，A24，A23 同意的收窄版）：`solo_5b_min_n` 改读 `trusted_keben_counts`（人裁＋有参照互证，借库／solo／来源不明不算）；`match_solo_5b` 放行格带 `evidence.no_glyph_lib`（不自喂，不进字形库）；新书级参数 `solo_5b_borrow_db`（同族书的库，加它的可信刻例，本书自己至少 1 条可信才借，缺省不借），借库放行的格标 `solo_5b.borrowed` 供分层抽检；证据键 `n_lib` 改名 `n_trusted`。seed_admit 不升版本号：solo_5b_cov 缺省关，殿本 vol62 11 页与 dev 逐字节相同，code_equiv 已登记。
- seed_admit 1.82 `group_flow_llm_half_groups`（书级，缺省空、不进参数 dump；A24 11-08）：这几组的夹注半格不受 `group_flow_llm_skip_half` 限制，照样查答案表／裁定库、记 `llm_pending` 问，可经 `feedback/llm_queue` 导出给对话判读。SJ 史記 H01 里 89 格半格（己已巳 45、日曰 44）因 skip_half 没有 L3 问、写不了裁定键；史記建议 `[ry, jys]`。

- seed_admit（版本号不变）新通道 `match_solo_5b`（书级 `solo_5b_cov`／`solo_5b_gap`／`solo_5b_min_n`，缺省关、关时不进 dump、逐字节不变）：无任何整理本对位的格，库首位 cov、领先异语义候选、刻例数都够且 5-b 首位作证才放；形近表、字组、己已巳、硬疑问不放，5-b 为空弃权（全唐文 001/002 总目、韵编，形近字线 11-08，A24 定口径）。
- Step5-b 生僻字候选读书级 `rare_charset`（参校本属性 C 块，A24，A31 11-08 核）：册配置写了 `rare_charset: <语料文件名>` 就用它做候选字表，与参校本脱钩（`kind: none` 的书也有字表；002 此前因没写 references、字表退回四库语料而 rare_candidates 整册为空）；文件不存在记日志退回老路。没写＝照旧 `book_corpus`，行为与指纹逐位不变；写了的册指纹多一个 `rare_charset` 键（只在 `_self_payload` 里按册加，不进 `book_deps`）。
- 参校本属性 B 块：align_ref、row_segment 按册配置 `reference_profile` 逐页分支（A22，A31 11-08 核；设计 ai-team `domain/CV/设计/参校本属性/B-cv对位与切分-A22.md`）。align_ref：`kind: none` 的页不读语料、不锚定、不做坐标对位，note 记「本页无参照（配置）」，产物新字段 `PageAlignRef.ref_kind`（`none`／`text`，column 与未声明为空、不落盘），下游请认字段不认 note；`text` 页照常 8-gram 对位、不做坐标对位（`coord_note`「参照不分列（配置），不做坐标对位」）、也不当别页借位的邻页；有参照的页第一版只支持 `references[0]`，指向别的参校本报错。按页进指纹：`StepSpec.ref_profile_aware`＋`Engine.fingerprint` 只在声明了非 column 的页加 `ref_profile` 键，未声明的册指纹逐位不变。row_segment：写了 `reference_profile` 的册 `layout_prior` 表里缺本册不再整册拦（缺表的页纯几何切，全唐文 003 首跑整册 0 页即此；没写的册照旧拦）；离线格位表有行照用（表是几何先验，与有无参校本无关）；自动配页 `page_map` 不配 none／text 页、strict 正文页计数不算它们，整册没有逐列页就不配页；页表并进 `page_map_fingerprint` 与缓存键（空时不变）；与钉位表钉了半叶的页冲突报错。code_equiv：row_segment 在殿本 vol60（自动配页 strict）与全唐文 001／002／003／006 共 43 页、align_ref 在 vol60 与全唐文 006 共 24 页上与 origin/dev 逐字节相同。全唐文 001–003 的 align_ref 无参照页会过期重跑（产物变了：note＋ref_kind）。
- 册配置加参校本属性 `reference_profile` 与书级 5b 字表 `rare_charset`（参校本属性 A 块，A20，A31 11-08 核）：`core/ref_profile.py` 按页段写 `kind: column|text|none`、段用 `ref:` 指 `references[]`（质量仍只写在 `references[].quality`），写错在读配置时报；基础配置只许写 `default`；`guji book show` 加一节；B 块翻译函数 `ref_none_pages`／`ref_text_pages`、按页指纹钩子 `page_token`；manager_api 导出 `RefProfile` 等。未声明＝每页 column，不进任何步的 `book_deps`、没有步读它，L0、产物不变。设计见 ai-team `domain/CV/设计/参校本属性/A-册配置.md`。
- border_detect 下框越出图底不再整页崩、`bottom_lock_reslope` 下框贴边重找倾角（书级，缺省关、关时不进参数 dump；A22，vol01–19 换新图 11-08）：①`_rule_offset`（界行贴证据）与 column_gate `trim_content_span` 的下框行号夹在图／列图内——新图版框贴图底（加上册 yaml 的 `bottom_gap` 跨页救援把下框挪出图外）时原先 IndexError，那一页 border_detect 或 column_gate 失败，产物目录里留着换图前的旧图残档，下游照读（vol09 p112/202/204/254、vol13 p131、vol15 p116、vol18 p64、vol19 p95 整页切成半宽窄列）；不崩的页逐字节不变。②下框联合搜索锁在搜索带上沿时，原逻辑沿伪影的倾角找非边界峰；伪影倾角可以很斜（vol12 p27 新图 0.047），真框沿斜线采样被拉散，下框停在末三四个字中间。开关开时在 ±0.05 粗扫各档倾角里找非边界峰，分数超过原倾角最好峰 2 倍才换。殿本 99 册新图 16,516 页贴边 37 页、开关只动 18 页，抽看都是下框从斜线／外沿回到内框线。殿本建议 book_defaults 写 `params.border_detect.bottom_lock_reslope: true`，从 border_detect 起重跑。
- 修：`eval/colgeom.ColumnGeom` 认 column_warp `ruled_warp`（A22 11-08）：人拖过的切线（`feedback.lookup.resolved_pins`）与切线金标的页面坐标↔列图行号换算按列窗 `ruled` 走同一算式，签名 `geom_sig` 在 ruled 时多一个键（关时签名不变）。不改这处，开 ruled_warp 的书人钉的格线会按射影落错行（列端最多差约 9% 列高）。不在任何步的指纹里，产物不过期。
- cell_shrink 列尾内框线两个书级开关（都缺省关、关时不进参数 dump；A22，殿本第 7 轮带框重字块，Sheldon 11-08 定修）：`inner_frame_fit2`——下框整宽法也拟不出内线的页再试一次，线厚上限放到 0.11 格高（殿本新图有的内线印到 8–12 行）、线位以上几乎整段是墨的像素列（界行）先剔掉再量半高宽（点线峰只有 0.1–0.2，界行垫的底子就有 0.1），加空段验线；vol95 下框拟不出的 38/220 页补回 16 页。`inner_frame_snap`——抹内线时沿线的形状往字那边再找线的残边行（在线有墨的像素列上 ≥0.6 也有墨），最多 0.035 格高，连着的墨超过上限（压线的字底一横）一行不补；整页拟的线到单列差几行时上半截线贴着字脚留下（vol95 p108「前」、p202「著」）。vol95、vol88 全册开关对比变 296 块：去线渣 272、补回被切的字（vol88 p121「逃」「進」）若干，变差约 5 块（字脚多一小截虚线、一个小点）。殿本 vol20–99 建议两个都写 true，从 cell_shrink 起重跑。
- row_segment `layout_title_fit` 书名列候选格网（书级，缺省关、关时不进参数 dump；A22，殿本第 7 轮复查书名列 11-08）：格位表认出「书名＋段尾双行小注」的列（格连成一段、小注在段尾、书名 ≥2 格、不抬头），按本列墨的起止量字距（页级格高的 0.78–1.12 倍），段里的格线由 DP 落在字缝正中（`_title_gap_cuts`：格高贴近字距、缝越宽越好），段外照页级格高；跟表、表挪一格两张候选各配一张，照常打分（等距格网优先，坏格严格更少才换）。起因：书名列刻得比正文紧，等分格网把书名字劈开、小注错一格（vol88 p129 c9）。vol88、vol32 全册开关对比只动 vol88 p129 c9 一列，改对。殿本 vol20–99 建议写 true（book_defaults），从 row_segment 起重跑。
- seed_admit 1.81 `fold_aspect_ctx_veto` 的组内文意一支（1.78 加的）不认 L1 规则，带概率的（L2 `p`）要到阈值（SJ 史記 06:46:1:9b、06:46:1:13a「李奇曰」被 `ry-ext-r1-日` 误否决；殿本 H01 L1 37 格错 15，A24 11-08）。名单页「日講官」墨迹宽高比 1.16／1.09，在墨迹口径 hi 1.2 下本来就不判，不靠这一支。

## [0.6.18] - 2026-11-08

- 第 8 轮发版：从 dev e9369d3b 切（seed_admit 1.80），含 #1237–#1263（A24 R01/H01/Z01–Z03/V01/N01/P01/D01、A23 笔画法 strokes 与 lane_group_img_veto、SJ #1258/#1262、A20 #1259 书级 bend_w80_med、A22 #1256 bottom_weak_ratio、#1255 rebase 原点换算、#1261 column_warp.ruled_warp 书级开关缺省关）。殿本第 8 轮 book_defaults 写 `params.border_detect.bend_w80_med: 0`（整页三段折线）。

- column_warp `ruled_warp` 列图矫正改「竖向线性、横向逐行按左右线插值」（书级，缺省关、关时不进参数 dump；`ColumnWindowRec.ruled` 关时不写；A22，殿本第 7 轮列首列尾切半根治 11-08）：整列单应把左右界行不平行（版面真实弯曲，列宽上下差 5–10%）当成透视，列图竖向被拉伸 ±9%，row_segment 等距格网偏半格，列首字头、列尾字脚切到格外。开了以后列图第 y 行就是原图线性对应那一行，Step3/Step4 回写用同一套逆映射（`ColumnMapper.of`）。殿本 r7 册 vol49／vol89／vol28：列尾下溢＞0.15 格 4.3%→0.1%／11.1%→4.5%／13.2%→8.3%，列首上溢 2.8%→0／5.6%→0.4%／5.9%→1.2%，穿字或格高不匀列 32→13／76→39／97→57；关时 column_warp、row_segment、cell_shrink 逐字节相同（code_equiv 11-08）。从 column_warp 起重跑。
- seed_admit 1.80 `fold_aspect_ink`（书级，缺省关、不进参数 dump；A24 11-08）：折叠宽高改量墨迹主体（字组字形路 `ry_shape` 的 ratio），不量切分框；没进字组的格不按宽高判。SJ 史記看图：框量 1.1–1.4 的「日」墨迹只有 0.68–0.93。史記 r18 10 册已放行格 0 错阈值：墨迹口径正文 1.2（曰收 80%）、夹注 0.95（收 99%），框口径要 1.42（收 22%）、1.19（收 50%）。

- seed_admit 1.79：`alt_select="admit"` 开 `p_ref_admit` 时，选列另跑两遍**不带 p_ref** 的准入来比（`_NO_P_REF`），产物仍取带 p_ref 的两遍；撤掉 1.77 的「p_ref 放的格按待审算」。r19 包回放（06:26、06:29、03:88，开 p_ref 四键）：1.77 在 06:26 换了 1、4、6、8 列、03:88 换了 1、3 列，而不开 p_ref 只换 06:26:1——p_ref 在后面几条跟整理本的通道之前取字，这些格不开 p_ref 时本由那些通道放，按待审算就多换了列。没开 p_ref 的书不受影响。
- seed_admit 1.78 `fold_aspect_ctx_veto` 开着时也认字组文意解法（`evidence.group` 里 ctx agree）给的另一个字（证据记 `fold_pending.ctx_veto.group_ctx`；SJ 史記 01:45 名单页「日講官」宽高比 1.15／1.08 没有 context_decide 排名，原先只靠 shadow_veto 挡回，A24 11-08）。史記 r18 10 册正文 hi 1.05 时判错的日由 7 格（只用排名否决）降到 4 格；夹注误伤曰不增加。

- seed_admit 1.77：`alt_select="admit"` 换列比较（`_col_stats`）时 `p_ref` 放的格按待审算（`_ALT_AS_REVIEW`）。p_ref 是待审格取整理本字、两遍都放，算放行会把主切法错位列的待审压下去而不换备选格网，切坏的格被整理本字盖住（史記 r19 离线开 p_ref：06:26:1「陳索」一格两字、03:88:4 列尾残块，备选格网切对；SJ 11-08）。没开 p_ref 的书没有这个通道，产物不变。
- seed_admit 1.76 `p_ref_min_cov`（缺省 0.8 开，缺省值不进参数 dump，`None` 关；SJ 史記 r19／A24 11-08）：`p_ref_admit` 不取库判 diff（「库里没有这个字」）或机器字 cov<0.8 的格，挡住切分坏格（一格两字、残块）被整理本字盖住；P01 本身的格（unsure 档 cov≥0.85）不受影响，开着 p_ref 的书（史記）会少放这类格。
- border_detect `bottom_weak_ratio` 下版框弱线护栏（书级，缺省 0 关、关时不进参数 dump；A22，殿本第 7 轮复查 11-08）：`seg/lines._weak_bottom_guard`，`_weak_top_guard` 的镜像——选中的下框线横向墨量不到带里最强横线的该比例、下方 ≥0.021 页高处另有够强的横线，改取最靠页心的那条（只往下挪）。殿本 vol20–99 新图源 13,320 页扫图只动 17 页、看图全是真框（vol22 p147 下框落在倒数第二行字身里、整页每列只切 20 格；vol24 p64、vol34 p37、vol44 p180、vol68 p218、vol79 p196 差 130–340 px）；vol22 全册实跑只动 p41、p147。殿本 vol20–99 建议写 0.3（book_defaults），从 border_detect 起重跑。
- border_detect `bend_w80_med`（书级，缺省 None 取代码常数 `seg/polyline.BEND_W80_MED`＝7、不进参数 dump；A20 11-08，A31 第 8 轮用）：页级界行 w80 中位不到它的页按直线页走，写 0＝整页一律三段折线（书级 `vline_polyline: false` 仍优先）。殿本第 7 轮换 Commons 图源后界行清楚，约一半的页判成直线页，Step2 整列一个单应把列宽上下差变成字距上疏下密，row_segment 等距格网切半列首列尾的字（R02 碰裁边 17%→30%）；vol28 p100–192 强制折线后列尾下溢 13.0%→9.0%、列首上溢 7.8%→1.0%，vol89 列尾 9.7%→2.9%（ai-team `domain/CV/质检/待审原因深挖/R02-第7轮列端切半-A20`）。殿本写法 `params: {border_detect: {bend_w80_med: 0}}`；缺省下 vol28、vol89 全册产物逐字节不变，code_equiv 已登记。
- seed_admit 1.75 `follow_ref_seen_conflict`（书级，缺省关、关时不进参数 dump；A24 N01 第 7 轮复查 11-08）：`follow_ref_seen` 也接「护栏 conflict」格——候选前两名恰是整理本形与 seen 对里的另一形、两字都被判 same（字形相同，只有整理本文意能定），放整理本形。殿本 七／𠤎（《易·震》「不喪匕鬯」文淵閣本作 U+2090E，库里 𠤎 两例图就是七）28 格；用法 `follow_ref_seen: "七=𠤎,𠤎=七"`＋本开关。
- seed_admit 1.74 `lane_group_img_veto`（书级，缺省 None 关、关时不进参数 dump；A23 Z02 第 7 轮复查 11-08）：补放三通道要放的字与字组图像判官（`rr_img`）反对的字不同、判官概率 ≥ 该值 → 不放（doubt `lane_group_img`）。殿本 r7 vol68:160:3:16、vol67:149:9:15 图是「入」、整理本「人」被 witness3 放成人；80 册回放只命中这 2 格。
- seed_admit 1.73 `group_flow_ref_pair`／`group_flow_ref_pair_coord` 不再把共字组搭档的码位解法（`组:codepoint`）当反对票（它只回报码位归一目标，无图像证据；本组自己的 codepoint 仍拦；只对开了这两项的书生效；A24 Z02 r7，殿本 sy 山由出 4 格看图全是山，r7 全册扫描无误放）。
- `seed_admit` 1.72：折叠组 `fold_occluded_lib_max_cov`（书级，缺省关、关时不进参数 dump）：遮挡格库首位在组外但 cov 小于此值（印泥下没有把握的别字）仍按整理本字归组，字待文意（A24 D01 深挖 11-08，殿本 r7 己已巳遮挡 19 格；建议 0.9，需同开 `fold_occluded`、`fold_ref_char: false`）。
- seed_admit 1.71 `p_ref_irregular_gap`（书级，缺省关、关时不进参数 dump；A24 P01 第 8 轮 11-08）：`p_ref_admit` 下，整理本字是异体写法（twedu／local:keben 指认，槪寳囘竒厯…）、机器字与它无直接异体边、库候选里整理本字及其正字的最高 cov 与机器字相差 ≤ 该值 → 取整理本字，不受 `p_ref_max_cov` 约束（相邻／夹注旋钮照旧），整理本字在字组里也放。殿本 r7 P01 275 格放 113，史記 r6 放 23（看图全对），全唐文 0。
- 修：字组 yr（一二）的陪衬字加 `子`（`groups/registry._YR_FLOW.tolerate`；A24 N01 第 7 轮复查 11-08）：一 的字块库里排成「二 1.000、一 1.000、子 0.97–0.98」，子 落在 delta 内又不是组员，格进不了字组、停在待审（护栏 conflict，N01）。殿本 vol48/52 本地重放：目标 12 格全放成「一」（目视全对），同册其余格无变化；入口放宽，给字仍凭数横／文意。产物指纹变，下一轮重跑生效。
- seed_admit 1.70 暂归一兜底放宽 `group_flow_pv_ref_gap`（缺省 0.01 开、`group_flow_pv_ref_cov` 0.95，缺省值不进参数 dump；A24 V01 第 7 轮 11-08）：整理本字（只认现役对位）与库首位都是某组暂归一的写法、首位 cov≥0.95、领先最好的组外候选≥0.01 时，分差内有组外形近字也进组（`flow.entry`）并允许兜底（`_provisional_base`）。第 7 轮殿本 𨽻→𨽾 还剩 20 格被 諫 據 綠 裁 等陪衬紧咬拦在组外（看图都是士示刻法）；三书 V01 现算命中 39 格（li 23、yi_560 7、shan 2、cp_ming2 2、mn 2 等），都是整理本与库首位同字异写。
- seed_admit 1.68 `fold_ctx_vias`／`fold_ctx_strong`（书级，缺省空／关、不进参数 dump；A24 H01 第 7 轮复盘 11-08）：折叠组认字组流程里文意路已给的字（`fold.via=ctx`），次序在文意裁定库之后、整理本字之前。殿本第 7 轮 H01 L3 答案表 strong 68 格与干净会话盲读 high 全同，现 fold_pending 里 106 格可放；L1 规则错得多（37 格错 15），不要进名单。见 `doc/4-定字/字组/折叠组.md`。
- 新增 `open_guji_cv/strokes`（L1）：笔画模板逐笔配准、差一笔／量几何两种判据的纯算法；不被任何 Step 引用，产物不变（研究，接线归 groups，A24）。
- strokes 差一笔收紧（全唐文 4,536 格留出：异判 2→0）：`verify_extra` 缺省 `hi` 0.5→0.75；钉住的笔先填小孔再量（空心点，`pin_fill_holes`）；新增 `pin_search_far`（近处没残墨才放宽找，缺省关，全唐文开 0.2）。不被 Step 引用，产物不变。
- 修：seed_admit `group_flow_pair_shapes` 补放时整理本（或坐标对位）是两字以外的第三个字就不判（全唐文 r16 库首位王、整理本三的格被王玉模型放成王；seed_admit 1.65）。

## [0.6.17] - 2026-11-07

- 第 7 轮冻结版：从 dev 4dc4448 切（seed_admit 1.64），重新带回 #1186（variants 补 14 对异体边，配底库 b21）、#1192、#1196。殿本换 Commons 景印文淵閣本页表（r003/r004）。**史記**书 yaml 要在 `params.seed_admit` 写 `alt_require_matched: true`（#1234）。

- seed_admit 1.64 `alt_require_matched`（书级，缺省关、关时不进参数 dump；A24 史記 r18 02:106:7 深挖 11-07）：`align_ref.alt_select="admit"` 换列时，备选格网这一列里没有坐标对位字的格比主切法多就不换。r18 里 #1191 让主切法那遍的字形背书变少，02:106 第 7 列备选（多一个 `-1` 格、整列后移一格）凭「待审少 2」被换，夹注逐格错位、约 20 格 coord_fallback 错放；r17 同列不换。真换对的列（02:100:5、02:108:6／8）备选没坐标字的格都更少。开关放史記书级配置。
- seed_admit 1.63 `group_flow_lift_shape_ratio`／`group_flow_lift_shape_ratio_jiazhu` 与 `reference_trust_skip`（书级，缺省空、不进参数 dump；SJ 史記 r18，A24 11-07）：`lift_shape_ref` 补放要字形路 ratio 落在书级区间内（日曰：`{ry: {曰: [1.15, 9]}}` 只放明显扁宽的曰，居中格按文意）；`reference_trust` 自动并入的 `lift_shape_ref` 等各项可单独关。史記 r18 lift_shape_ref 71 格曰按 1.15 留 56 格；标定见 `doc/4-定字/字组/ry.md`。

- seed_admit 1.60 `group_flow_ctx_agree`（书级，缺省关、关时不进参数 dump；A24 Z02 11-07 sheldon 定）：`group_flow_dissent_keep`／`group_flow_ref_pair` 里再列入这个名单的组（入人八 rr），放行字还要本组文意（ctx）同意才不降审／才取整理本字。入人八整理本 24 对 3 错、文意 10 对 10 错，「整理本＝文意」9 格 8 对 0 错。

- seed_admit 1.57 `group_flow_dissent_l1`（书级，缺省关、关时不进参数 dump；A24 Z02 按新码重做 11-07）：`group_flow_dissent_keep` 的组里，复核时已放行字＝整理本字、唯一反对的是文意 L1 规则（`ctx:ctx_l1`）而本组 ids 等非文意解法同意放行字 → 不降审，留痕 `dissent_keep`。新 Z02（73 格）里 B2／B2x 9 格放行字全对。

- seed_admit 1.58 字组入口认暂归一的另一写法作整理本字（`groups/flow.entry`；A24 V01 按新码重统计 11-07）：整理本字是本组暂归一 `forms`／`ref_forms` 里的写法（li 的 𨽻、sui 的 𡻕）时不再当组外字挡在门外，照样进组由解法定形、与整理本不一时暂归一兜底。第 6 轮 align_ref 把这些位对上了整理本字（第 5 轮缺位，按坐标对位进组暂归一放成 𨽾／嵗），入口反倒因「整理本字不是组员」不接，殿本 ★main V01 多出 219 格（𨽻 211、𡻕 8）。下一轮重跑生效；

- seed_admit 1.57 `group_flow_pair_shapes`／`group_flow_pair_shape_veto`（书级，缺省空／关、关时不进参数 dump；全唐文 大太／王玉／還遺，sheldon 11-07）：`pair_shape/2` 两字刻形模型＝主笔画紧框 32×32 墨量图＋逻辑回归，另带「本组 vs 组外形近字」判别作护栏；一本书可挂多对，补放规则同 `group_flow_pair_shape`（只补放待审格，给字须＝库首位或整理本字）。`veto` 开时，已放行（非人裁）格刻形以 |分值|≥`veto_thr` 判成另一字 → 降审 `pair_shape_veto`。HOG（`/1`）抓不住太、玉那一点：全唐文按册留出 HOG 错 278／183，墨量图 大太 2,605 给字错 1、王玉 1,904 错 0、還遺 357 错 0；r15 字组打架 10 格全对；查出已放行「王」实为「玉」3 格。训练 `research/char_groups/pair_shape/train_pix.py`。`group_flow_pair_shapes` 的相对路径先在数据目录找（模型随中心库走），再按工作区。`pair_shape/2` 另支持多类护栏（`multi`：两字＋每个组外形近字各一类，最像组外字或领先不足 `thr` 弃权），全唐文按册留出弃权 54→21、错 1→2（2 格都是字框切坏／带界行，且与库首位、整理本都不一，管线里不会放）。

- seed_admit 1.55 书级旋钮 `group_flow_ref_pair_coord`（**缺省关**，关时不进参数 dump、逻辑与改前相同；A24 Z07 差一路确认深挖 11-07）：`group_flow_ref_pair` 里的组联合判卡在「共字组搭档没表态」（`joint`）、现役对位缺这一格时，坐标对位字＝本组解法给的字、**没有任何解法（含搭档、图像路）给别字** → 取它（留痕 `ref_pair_coord`）；夹注半格、〓 不认。殿本 ★main Z07 124 格里命中 41 格（zy 于干子、wm 未、men、yz、zh），看图全对、0 错放；其余 83 格一个不中。要开须在书 yaml 同时开 `group_flow_ref_pair`（含这几组）。

- seed_admit 1.54 卿𨜊（`qing`）暂归一兜底认整理本〓（`registry.PROVISIONAL` 的 `gap` 加 qing，同 yi_560；A24 Z 类梳理 11-07，Sheldon 同意）：殿本整理本把这一刻形录成〓，字频给卿，却被坐标对位闸当「组外字」拦下（★main 现算 235 格，原因码 Z04）。库首位 cov ≥ `provisional_gap_cov`（0.95）、分差内都是卿𨜊时放成卿、记 `provisional`。殿本 10 册抽 30 格看图 30 格都是卿（大理寺卿、荀卿、少卿…），0 错放。下一轮重跑生效。

- 共识升档 same 退回原档（A23，全唐文 r15 待审 125→208）：`context_decide.consensus_as_unsure`、`seed_admit.consensus_fallback`（1.53）、`align_ref.coord_consensus_not_same`（史記 r18 对位丢字），书级、缺省关、不进参数 dump；context_decide／align_ref 代码等价登记。

## [0.6.16] - 2026-11-07

- 第 6 轮冻结版：从 dev d215e7b 切，回退 #1186（variants 补 14 对异体边，要配底库 b20，随第 7 轮再进）。

- seed_admit 1.51 `group_flow_form_open`（缺省开，缺省值不进参数 dump；A24 Z06 深挖 11-06，sheldon 11-07 定）：字组流程不再把 `form_open`（写法待定，原因码 Z06）当硬护栏，由组的刻形解法（li 隸𨽾、sui 歲嵗、yi_560 彝彛彞）定形；解法给字且与整理本字互证才补放，弃权或与整理本不一的仍留 `form_open`。殿本 ★main 99 册现算 Z06 共 5 格，离线试判 5 格全给字、4 格会放行、目视可判 3 格全对；史記、全唐文 0 格。报告 ai-team `domain/CV/质检/待审原因深挖/Z06-写法待定.md`。

- seed_admit 1.50 `p_ref_coord_max_cov`／`p_ref_coord_adjacent`（书级，缺省 `None`／关、关时不进参数 dump；A24 P02）：`p_ref_coord` 放的坐标对位格有自己的 cov 上限（`None`＝沿用 `p_ref_max_cov`）和相邻开关（只看 `p_ref_coord_adjacent`，不随 `p_ref_adjacent`）。原因：殿本 P01 要 `p_ref_adjacent`＋cov 0.95，P02 的切分错位格（vol29 p31 6:17–19，cov<0.95、相邻成片）一开相邻就会被放进去；史記 P01 要 0.97，P02 机器字对的格 cov 低到 0.9458，要 0.94。文本对位格的行为不变。

- seed_admit 1.49 `p_ref_skip_variant`（书级，缺省关、关时不进参数 dump；A24 P01 深挖 11-06）：`p_ref_admit` 不取与机器字有直接异体边的整理本字，留给异体对按刻形定。殿本放开相邻／夹注、cov<0.95 后 p_ref 会碰 L01 格，抽 30 格 14 格是异体对（羨羡、諫諌、緣縁…），其余 16 格整理本对 15。

- seed_admit 1.48 `p_ref_coord`（书级，缺省关、关时不进参数 dump；A24 P02 深挖 11-06）：`p_ref_admit` 对 P02（`ref_final_diff`）也生效——这类格在文本对位 `align_ref.chars` 里没标签（所在段被长度闸／不等长段丢掉），整理本字只在坐标对位里；开后退到坐标对位字（去掉冲突格、〓、空格位），cov 上限／相邻／夹注三个旋钮同样管。殿本线上 P02 看图 61 格：整理本对 53、机器字对 1（cov 0.96）、切分错位 3（相邻成片，被相邻规则拦）、看不清 4。

- seed_admit 1.47 字组复核／补放两个书级旋钮（**缺省全关**，关时不进参数 dump、逻辑与改前相同；A24 Z02 判法打架深挖 11-06，框架见 `doc/4-定字/字组/判法打架.md`）：`group_flow_dissent_keep`（＋`group_flow_dissent_margin`）——复核时已放行字＝整理本字、只有弱图像票（ids margin<1.0、yr_bars）反对不降审；`group_flow_ref_pair`（＋`group_flow_ref_pair_margin`）——补放／联合判卡在字形×文意冲突或共字组搭档没裁定时，整理本字＝本组解法给的字、反对只有图像路则取它。同批收窄 7 条 L1 规则（全册 39.5 万个字组格审计，与整理本冲突 1187→1119，好命中只少 7 个）：`zh-曾經`（前接 附理誤以體統融意 不算）、`yh-遺文`（前接 往旋返召放赦送賜贖 不算）、`yh-還朝`（前接 無補拾所不 不算、往往◎不算）、`yt-圓`（去 形）、`yt-圖`（后接 篇卽即地、前接崔 不算）、`rm-日`（去 每）、`js-申-l1`（后接 月聲子帳午 不算）；`config/corpus-registry.json` 重写。规则文件哈希变了，用到这几组的册 seed_admit 过期一次（第 7 轮重跑时生效）。

- seed_admit 1.46 `p_ref_max_cov`／`p_ref_adjacent`／`p_ref_jiazhu`（书级，缺省全关、关时不进参数 dump；A24 P01 深挖 11-06）：P 类取整理本字（`p_ref_admit`）加三个旋钮——机器字库覆盖率须低于上限、放开同列相邻成片、放开夹注半格。殿本线上 P01 单开 `p_ref_admit` 放 126 格、看图 13 格机器字本来对（cov 都 ≥0.94）；加 cov<0.93 放 31 格零错，再放开相邻＋夹注放 52 格。

- seed_admit 1.45 `rare_ref_coord_group_top`（书级，缺省关、关时不进参数 dump；A24 L05 深挖 11-06）：rare_ref 坐标对位那支，库首位是字组成员、坐标对位字不在任何字组时也放（坐标对位字在组里仍不放）。L05 格里糊墨的库首位多是 刪／冊／衛／王 这类字组成员（吸引子），整理本字与 5-b 首位一致、不在组里。殿本、史記 ★main 离线回放：配 `rare_ref_coord_min_cov` 0.85，L05 238 格放 91（缺省只调 min_cov 放 79），看图全是整理本字；缺省关，行为不变。

- seed_admit 1.44 `follow_ref_variants_gap`／`follow_ref_variants_cov`（书级，缺省 None 行为不变、不进 dump；A24 V01 深挖 11-06）：按参校本取异体（`follow_ref_variants`）的待审格单独放宽领先下限，只对关系层同词异体（`variant_edge(...).is_variant`）、库首位 cov ≥0.93 生效。史記 V01 夹注半格 10 格领先 0.002–0.004，看图字都对；开不开、设多少由书项目定（建议史記 0.002）。

- seed_admit 1.43 `edge_pair_group_seam`（缺省开，A24 V01 深挖 11-06，第 7 轮）：edge_pair 补字组缝——纯异体强边但有一字是字组成员、这一格字组没接的待审格也按 edge_pair 判（形近组领先 ≥0.03，`replace_form: review` 不越过）。三书 ★main 包约 9 格，看图字都对。
- `variants.variant_edge()`／`VariantEdge`（PATCH，A24；V01 深挖 11-06，算进第 7 轮）：放行与归因共用的异体口径（tier、来源、异体来源数、只有通假形近），`edge_pairs.is_auto_pair` 改用它，行为不变（全图 94,392 条边新旧逐条一致）；护栏类仍用 `are_variants`（宁多拦），`edge_pair` 要 ≥2 个异体来源是有意比归因严。manager `reasons.py` 之后改调它。
- 注释（A24 N01 流程梳理，sheldon 11-06）：`seed_admit` 模块头的通道说明重写（旧版只写 match_solo 两条）、`near_form` 疑问在 seed_admit／seeding／confusable 三处写清口径（手工表 20 对；与匹配层护栏 `_PARTNER` 三表并集、待审原因 N01 是三个口径），指向 guji-manager `near_form_guard/流程.md`。只改注释和 docstring，**不改逻辑**；`code_hash` 只认代码，各步指纹不变。
- `seed_admit` 1.41：折叠组（日曰、己已巳）书级参数化（A24 H01 深挖，sheldon 11-06「框架参数化，每本书自己试参数」；**全部缺省关**，关时不进参数 dump、逻辑与改前相同）。`fold_aspect_pairs`（哪组按宽高判、哪个字窄哪个字宽，缺省 `{ry: [日, 曰]}`）；`fold_jiazhu`（夹注 a/b 半格也折叠，半格只按宽高或文意裁定落字、绝不取整理本字；史記 H01 117 格里 94 格是夹注「某某曰」，原先半格一律跳过）；`fold_aspect_jiazhu`（半格单独阈值）；`fold_aspect_ctx_veto`（context_decide 给组内另一个字的概率 ≥ 阈值时宽高结论作废，记进 `fold_pending.ctx_veto`；防切分框不准，如史記 03:43:2:19b「孔安國曰」宽高比 0.68）。`scripts/fold_aspect_dist.py` 改为多册合并、正文／夹注分开、真值取已放行且机器字＝整理本字、按精度推荐阈值、一侧不可分就明说。新文档 `doc/4-定字/字组/折叠组.md`：流程、参数表、每本书怎么标定、三书现状（殿本不开宽高；史記只判曰；全唐文只判日）。seed_admit 版本变，各册 seed_admit 过期，随下一轮统一重跑。
- 补登记漏列的 `code_deps`：`align_ref` 加 `utils.han_ranges`（2.8 起 import）、`seed_admit` 加 `utils.pua_v2_codes`（1.37 起 import），以后改这两个模块对应步会判过期。代码早已在跑，补登记不改行为；`core/code_equiv.SPLITS` 登记合回原来一项，**两步 `code_hash` 不变、不过期**（全部 23 步改前改后实算逐位相同）。缘起 manager CI `test_code_deps_coverage` 在 dev 上红（A23 报）。
- `seed_admit` 1.40：规则 A（rare_ref）加少刻例支 `rare_ref_sparse`（书级，**缺省关**，关时 `rare_ref_sparse*` 不进参数 dump）。参校字（现役对位，缺了用坐标对位字）在本书库里刻例 ≤ `rare_ref_sparse_max_n`（2）、5-b 首位是参校字（参校字是扩展区码位时也认它的异体，`rare_ref_sparse_variant`）、领先同来源组外最好候选 ≥ `rare_ref_sparse_lead`（0.02）时放行，通道 `rare_ref`，evidence `rare_ref.via=sparse／sparse_coord`、`lead`、`n_lib`。硬护栏、字组、group_flow／shadow_veto 疑问、库明确认成别的字一律不放。补的是原 rare_ref 两支漏掉的格（替换段要求、整页没锚、cov<0.90）。缘起 A23 L02 深挖（ai-team `domain/CV/质检/待审原因深挖/L02-刻例太少不一致.md`）：殿本线上单 L02 286 格里 274 格图就是参校字；★main 回放 cv 自己的 5-b 能放约 46 格（领先 0.02）。sheldon 11-06 同意，开不开按书定，随下一轮统一重跑。seed_admit 版本变，各册 seed_admit 过期。
- `align_ref` 2.8：对位字流（`_corpus_text`）、坐标对位行偏移、金标清洗 `align_label.is_han`、`witness-align-stream` 统一按 `utils/han_ranges.py` 认汉字，**收扩展 A、B–J**（原先对位字流只留 U+4E00–9FFF，`is_han` 只到扩展 B）。整理本里的 㣲 𮅕 𮪍 这类扩展区字以前被删掉，整理本少一个字，difflib 在那里断段（A23 诊断 ai-team `domain/CV/质检/待审原因深挖/Z01-对位缺位诊断.md`：殿本 Z01 现役对位缺位 394 格里 109 格因此而起；殿本语料扩展区字约 1.26 万个）。97 册抽 4068 页现役对位 +3653 格，既有标签变 4 格，看图都不是退步（见 PR）。所有书 align_ref 及下游过期，**不进 v0.6.16，排第 7 轮随换图源全套重跑**（A31 11-06 定）。
- `seed_admit` 1.39：书级新开关 `match_ref_diff_guard`（**缺省关**，关时不进参数 dump、产物不过期）。打开后 match_ref（整理本 equal 段与库首选同字）在库判 diff 时不放行，记 doubt `match_ref_diff` 退回人审（并入 `_LANE_HARD`，待审补放不放回）。缘起殿本 vol05 66:9:15：图是「不」，对位滑格给「字」，库首选也是「字」但判 diff，原先 match_ref 没有 cov／verdict 下限照放。70 册 ★main 包里这类放行 177 格（殿本 155、史記 19、全唐文 3）。殿本开不开等 sheldon 点头（A24 11-06）。
- `seed_admit` 1.38：字组入口新开关 `group_flow_coord_outside_skip`（缺省开）。现役对位缺这一格、坐标对位字既不是组员也不是陪衬字（〓、空格位、暂归一写法除外）时不拉进组：组只会在组员里挑字，这类格进组必弃权（Z01）。A24 Z01 深挖（11-06）：殿本第5轮 Z01 527 格里 394 格现役对位缺位；按 ★main 包回放 Z01 −106（多为門辶囗族少见字，原因落回 L01／P02），已放行格不受影响（70 册包里命中 7 格，都是 𭶑，已按暂归一写法排除）。只改原因、不放行。seed_admit 指纹变，随第 6 轮重跑。
- `seed_admit` 1.37 `pua_code_table`（缺省关，殿本开；A24，A31 X01 派单）：按私用码表改放字——格→码对应离线算好存裁定库 `src-2`（按格号取，带整理本对位字核对，`RulingStore.cell_codes`／`put_cell_code`），非人裁放行字≠码表字 → 改放码表字（通道 `code_table`），一码多字（F1001／F1055）标族豁免、族外降审，人裁不动；每页统计 `PageAdmit.n_code_fix`／`n_code_mismatch`（0 不落盘）。新增 `utils/pua_v2_codes`、`config/pua/siku_qiefen_v2_codes.json`、`research/a24/pua_src/build_cell_codes.py`。开关关着时产物逐位不变（参数不进 dump）。

## [0.6.15] - 2026-11-06

- `seed_admit` 折叠组 `fold_occluded`（书级，缺省关）：遮挡格只在整理本字与库首位同在折叠组内时归组；须同写 `fold_ref_char: false`（#1178，A24，D01 深挖）。
- `ref_lib_coord` 疑问白名单加 `context_page_end`（#1179，A23 L04 深挖；殿本 0 命中、史記 3 格）。开了 ref_lib_coord 的书 seed_admit 过期一次。
- `glyph_match` 共识升档口径、形近护栏、same 门槛做成参数（#1174，缺省关、关时逐字节不变）。
- 待审原因 P01/P02 跟 guji-manager #239 改名 `ref_ocr_diff`／`ref_final_diff`（#1175，文档与补标脚本）。
- `seed_admit` 1.36：R5 题列套语容错 `lane_seal_title_tolerance`（书级，缺省 0＝关，关时不进参数 dump；殿本开 1）与 `lane_seal_title_prefix`。整列坐标字前 8 字与「欽定四庫全書總目」至多差 N 字、尾部（卷＋数字）完全符合时仍按套语放，不一致的字位记 `lane_skip.why=title_mismatch` 留人审。殿本 D01 深挖（A32 11-06，A31 定第 6 轮做）：vol77 p119 c1 整理本「錠」误字，其余 10 格可放，錠格留审。seed_admit 代码指纹变，各册 seed_admit 起判过期，随第 6 轮重跑。
- `row_segment` 切点判官（U-Net）结果落盘复用（`seg/cut_select`）：按窗口灰度内容＋墨阈＋判官指纹存执行机本地 `cache/_judge/`（每页约 4 MB），同机重跑同一页不再前向。史記（`cut_judge: unet_f64`）8 页首跑 108 秒、重跑 7 秒；产物逐字节不变、登记 code_equiv，不判过期。`GUJI_JUDGE_CACHE=0` 关。

## [0.6.14] - 2026-11-06

- 史記夹注逐步切 v1.5（`books/shiji_wyg/jiazhu_step`）：逐步切过的夹注行，格线（`boundaries`）跟着贴新切的 a/b 两半（`_step_boundaries`）。此前只换格不动格线，cell_shrink 合成满宽格取旧格线，v1.4 切满到列尾的段第 21 行格线落在字下白里、被列端渣格闸判空，两半的字悄悄丢掉（第 16 轮 6 列 12 字，另有旧有 8 格同因）。全书 738 页重跑到 cell_shrink：丢的 20 格回来，其余格框持平或变好。史記职名页单段列（`roster_segment.refit_column`）几何块只比整理本差 1 字时另按块凑一版，切线压块腰的条数比整列等分少 2 条以上才用（07:2:5 题署列修好；10:2:6、07:2:7 不变；职名页 100 页另有 5 列密排官衔变好）。新增验收脚本 `scripts/check_layout_drop.py`：格位表说有字、Step4 没了或判空的格逐格列出。
- `row_segment` 卷端大印列（`roster_seal_despeckle` 开着、`header_cols` 认得的列）去印点后抹列顶印边残块（`_clear_seal_top_residue`：印上边带里、矮且与下段隔 ≥0.3 列宽，或墨挤在 0.25 列宽竖带里的界行残线），起格跳过整格在首字之上的印泥格。史記 02 p2 c4–c6、04 p2 c4 题署列不再整列错一格；殿本不走，vol12 152 页逐字节相同、登记 code_equiv `_SEAL_TOP`。

## [0.6.13] - 2026-11-06

- `cell_shrink.ink_blob_empty`（书级，缺省关，关时逐字节不变、登记 code_equiv）：墨团闸，格里主体是一块实心圆团（闭运算后最大连通块占墨 ≥90%、长边 ≤0.6 格高、长宽比 ≤2、内切圆半径 ≥0.25 长边）就记空（旗 `ink_blob`）。全唐文 S6：011:68:1:14 墨点被认成字。005/006/007/009/010/011/012 七册全开只命中 2 格（另一格 009:156:9:22 本来就被渣格闸记空），0 误伤；18,469 张真字块半径比最大 0.198，墨团 0.30。
- `row_segment` 自动配页加参照类型 `page_map_ref`（Sheldon 11-06 定按文本类型做）：缺省 `column_slots`（daizhige，行为不变，登记 code_equiv）；`column_text` 接「逐列无格位」的参照（`#@ 半叶头`＋一行一列的逐列文本，如全唐文 Kanripo）——Step3 开跑前按列窗口与原图量各格墨，配页比各列字数、格位按图定，边跑边出格位表，不用先跑 Step1–4 再离线出表（`steps/row_segment_coltext.py`）。`utils/page_align` 抽出 `align_scores` 供各类型共用配页 DP。
- 史記夹注逐步 `jiazhu_step` v1.4：`_better` 在毛病格一样多、格高偏离小 0.15 以上时也换成新切法（第 14 轮 02:104:7「云密」、02:12:6「上洛」、05:48:8「集解」两字并一格，v1.3 只认毛病格变少没换）。只影响史記（seg_set shiji_wyg），row_segment 起判过期。

## [0.6.12] - 2026-11-06

- 史記套书缺省 `books/shiji_wyg/defaults.yaml`：01–10 册逐册同值的 23 个切分开关收到套书一层，`seg_set: shiji_wyg` 的册自动带上（01–10 册生效参数逐项核过不变，指纹不变）。

- `cell_shrink` 1.26：`inner_frame_cut`、`inner_frame_profile` 缺省开（殿本新图源 vol20–99、史記、全唐文全都开着，Sheldon 11-06 定）。没写这两个开关的册 cell_shrink 起结果会变（殿本 vol01–19 钉旧版、换新版前要写 false；北行现代本套书缺省写了 false）；写 false 的册参数 dump 与以前相同。cell_shrink 代码指纹变，各书 cell_shrink 起判过期。

- 切分共用（三套书盘点 11-06）：`scripts/seg_fork_drift.py` 查套书分叉副本是否漏跟原模块的修改；基础配置 `row_segment.layout_prior` 可写 `{book}` 占位、按册展开（展开后与逐册写死相同，指纹不变）。
- `inner_frame_keep_cross` 收窄（A22，SJ 第 13 轮）：压线段宽过列宽 0.12（字底一横）不留，还要往上连 10 行墨才算笔画（线的毛边不算）；新参数 `cell_shrink.inner_frame_cross_max_w`（缺省 0.12，只在 keep_cross 开时进 dump，0＝旧判据）。修列尾字块往下伸到内框线（史記 03:215:8:21「曰」读成「里」）。keep_cross 关的书逐字节不变（code_equiv 已登记）。

## [0.6.11] - 2026-11-05

- 精校换单 `proof_cycle`：机器改字默认按最新结果进文本，不再进复审（sheldon 11-05 定，取代 10-20「未冻结册变字一律进待审」；殿本 r5 换单因此多出 8,019 格复审，六成是 □→字）。只有机器推翻最新人裁的格留人裁的字、进复审。只动脚本，不改指纹。

- `row_segment` 格位表人定格线 `cuts`（＋`col_h`，表里没写这个键的列逐字节不变、登记 code_equiv）：表行给了整列格线（列图 y、格数＋1 条）就照线切，不跑 DP、不比候选格网，列端记空照旧；列图高与 `col_h` 差过 4px、线乱序或装不下表的格号就不套（旗 `layout_cuts_stale`）。全唐文 S1 用它钉住 slots／pitch 钉不住的 6 列（010:35:1「導」寸、011:85:9「一甲」、013:151:9「于」与闕三字小注、014:82:6 列首「大」、006:61:2「高」、010:99:1「卷二十九」）。
- `cell_shrink` `tail_one_abs`（书级，缺省关，关时逐字节不变、登记 code_equiv）：列端渣格闸加孤「一」绝对量逃生口（高 ≥14px、宽 0.45–0.8 墙距、实心、横着、居中 ≤0.1 墙距、不贴图块端，且往里一格是字），按格高算的两道逃生口够不着的列端「一」不再记空。全唐文 005–015 全书捞回 22 格，看图全是真「一」，0 误捞（006:135:5:22、009:103:9:22、012:31:3:1…）。

- `cell_shrink.inner_frame_local` 补（全唐文 S5，只在开关开时生效，关时逐字节不变、登记 code_equiv）：贴线搜索放宽到 ±0.5 格高、整页内线拟不出时种子线兜底（`fit_inner_frame_line(seed_fallback=)`）、列端剥框线只认贴着整页内线的线行（`extractor.INNER_REACH`）。修 009:107 業 腿被截、006:118:9:22 人 尾被剥、010:74 底线漏抹。
- `cell_shrink.inner_frame_local`（书级，缺省关，关时逐字节不变、登记 code_equiv）：整页拟出的内框细线逐小段贴到真线上，内线厚上限随格高放大（`seg.frame_line.localize_inner_line`、`inner_thick_limit`）。全唐文 S4：外框在页边拐弯、内线 5–12 行厚时整页拟合跟不上，列首列尾字块挂线（006:29:2:22、006:121:1:22、010:23:1:22、010:166:9:22、012:58:1:1，与 `inner_frame_profile` 同开全修）；006/010 各 60 页改 69 张字块，全是去掉线头。
- `column_warp.det_warp`、`row_segment.cut_judge: unet_f64`（书级，缺省关，关时逐字节不变、登记 code_equiv）：列射影与切点判官改 numpy／torch 双精度，跨 CPU 指令集逐位一致（S9：执行机与本机 012:99:1 切点不一致，根因是 OpenCV 5 warpPerspective 浮点 SIMD 与 fp32 判官）。全唐文 006/010 各 20 页四种 CPU 设置下产物逐字节相同；与不开比格框变 3 列、看图都切在字缝；整段慢约 35%。
- 史記夹注逐步 v1.3（books/shiji_wyg/jiazhu_step，SJ）：修 v1.2 在格数对的列上误挪的回归（01:60:8、02:37:1、02:56:4/5）。格数对时只按逐行空格判是否重切，不挪段首；新切法须格数更好且匀度不差过 0.05。只影响史記 row_segment 及下游。

## [0.6.10] - 2026-11-05

- cell_shrink 书级开关 `inner_frame_keep_cross`（缺省关，A22）：抹内框细线时，穿过线的笔画留着（写本字脚压线，史記 05 册「義」「軍」「何」「將」）。殿本试开竖画下多挂线头，不开。关着时逐字节不变（code_equiv 已登记）。
- 史記夹注逐步 v1.2（books/shiji_wyg/jiazhu_step，SJ）：分法不均的段图上能证明分法就不送审（旗 `jiazhu_uneven_img`）；段下沿、后段段首、列首抬头格、格数对但位置错、末段到列尾各补判据。只影响史記 row_segment 及下游。

## [0.6.9] - 2026-11-05

- `seed_admit` vis_ruling：裁定字须是汉字（#1135，A24，缺省开，只影响非汉字；汉字区含 Unicode 17 Ext J）；`build_events` 文本层取字只取已分配汉字（#1134）。
- `seed_admit`：参校字非汉字一律不取；`lane_coord_few_stroke` 少笔画名单（#1132，SJ 史記 r12，缺省关）。
- `ids_online` `IdsSpec.refine` 二次细判（#1128，缺省关）。
- `row_segment` `jiazhu_half_a`（全唐文套书，书级，缺省关，关时逐字节不变、登记 code_equiv）：格位表 `half`（只有右半有字）的夹注格一律发 `jiazhu_a`，左缘与缝放宽到压着右半的连通块最左；段尾奇数字居中跨缝时不再被缝劈开或发成左半（012:186:9:11「篇」、013:147:8:21「二」、013:147:9:2a「一」、8a「二」）。全唐文 005–015 有 half 的 34 页 138 格开前后只变这 6 格，无变坏。

## [0.6.8] - 2026-11-05

- `seed_admit` 折叠组改按文意（#1124，A24，缺省关）：新书级键 `fold_ref_char`（false＝不取整理本字，只用本组裁定 via=ruling）、`fold_aspect: [lo, hi]`（日曰按字块宽高比落字，via=aspect）；两样都没有的格留审，记 `evidence.fold_pending`。ref_free 组（己已巳）忽略 `group_flow_abstain_ref_ok`。`scripts/fold_aspect_dist.py` 标定阈值（#1127）。
- republish 出单报告单列待收字（含窗口回查判成的格数，写「最多 N 格」），读不到登记表时提示（#1121、#1122、#1123）；待收字登记表修重复前缀并加格式守卫（#1120）。
- `manager_api` 登记 `PuaIndex`、`resolve_pua_code`（#1126）。
- #1115 的 row_segment code_equiv 由 A22 复核成立（殿本 vol58 34 页、史記 05 32 页逐字节相同）。

## [0.6.7] - 2026-11-05

- `seed_admit` `iron_ex_from_store` 改缺省开（#1114，用户 11-05 定）。
- 待收字（#1115，A24）：`utils/daizhige` 把僻字码原码位带到 `columns.jsonl`（`daizhige:U+XXXX`，文本照旧 〓，row_segment 产物逐字节不变、已登记 code_equiv）；新增 `utils/pua_lookup.resolve_pua_code`（按整理本前后 20 字窗口回查码位，窗口唯一才认）；文档补 R03 `glyph_pending`。
- 私用码点选结果入码表、待收字登记表、F→E 码对照（#1116、#1117，研究数据）。

## [0.6.6] - 2026-11-05

- `seed_admit` `fold_groups`（#1104，A24，缺省关，书级）：折叠组（己已巳 jys、日曰 ry）内待审格整理本字在组里就放整理本字，`channel=fold`，`evidence.fold={group,ref}`。护栏 `fold_ruling_first`、`fold_lib_top_in_group`（#1107，缺省关）。
- `seed_admit` `p_ref_admit`（#1105，A24，缺省关）：P 类机器字≠整理本时取整理本字（孤立格、非半格、非字组），`channel=p_ref`。
- yh 字组 L1：贖還 定為還（#1106，A24）。
- 大太 dt、王玉 wyu、十卜 sb 加 IDS 字形解法声明（#1108，整字 HOG，模板由各书重训；没模板弃权）。
- `seed_admit` `ruling_ref_lead_min_unseen`／`ruling_ref_lead_min_oov`（#1110，缺省关，只进 params_hash）：5b 验证整理本字证人的书级阈值，由 manager final-review（v0.4.6）读。
- `seed_admit` 终审裁定证据（A31，配 manager #184）：ctx-m1 裁定放行的格，`evidence.vis_ruling` 带上裁定的 `via`（`ref_lead`）与 `ref_lead`（层、领先量）；裁定 `gate=ref_lead_fail` 的格留审，证据记 `ref_lead_fail`，供按包统计分放行来源。只动证据，放行结果不变。
- `seed_admit` `fold_coord_ref`（缺省关，只在 `fold_groups` 非空且开时进 dump；关时逐字节不变，登记 code_equiv）：折叠组扩展，现役对位缺时用坐标对位字，没进字组流程的格（如 曰 旁有组外字 田 挡了入口）库首位与整理本字同在某折叠组就按该组折，`evidence.fold.coord`。配 #1107 两道护栏用；全唐文 r13b 估多放日曰 14 格（形近字线 11-05）。

## [0.6.5] - 2026-11-05

- 抬头漏认收尾（2026-11-05，A22）：row_segment 1.46 `layout_raise_box` 改缺省开、重编候选同分优先；border_detect 1.20 上版框弱线护栏（选中线墨量不到最强横线 0.3、上方 ≥0.021 页高另有强线就改取，殿本 16516 页只动 12 页）；column_warp 1.6 `refine_top_by_frame` 否决加例外（上面另有满宽段、中间先白后字墨就照常上提，SJ 史記 02:5）。三步指纹都变，各书 Step1 起过期。border_detect 新参数 `top_weak_ratio`（缺省 0.3）、`top_weak_floor`（缺省不用）：写本（史記）册配置写 0.45／0.25，框条下细虚线、首行字顶齐平的页（SJ 02:5 等 7 页）上框改落到细虚线。
- 依赖：`opencv-python-headless` 由 `>=4.8` 钉到 `>=5.0,<5.1`（cv#1098：4.10 与 5.0 的 row_segment 产物不同，执行机与 uv.lock 已是 5.0.0.93；不改代码与指纹，执行机产物不变；本机装着 4.x 或 `opencv-contrib-python` 4.x 的要重装）（全唐文切分线）。
- `scripts/eval_font_family.py`：字体族实测，三书人裁刻例互为查询与库，量借库能借多少（只动 `scripts/`，不改指纹，A23）。
### Added
- cell_shrink `inner_frame_only`（缺省关）补列端切笔：Step2 当框条削掉的字顶字脚从 column_raw 补回，挨线的首末格条带开到内框线、地盘外伸 0.35 格（只认像笔画的墨块），贴线碎块只剥薄片（没拟出内线的一端也只剥薄片）；关着时逐字节不变（code_equiv 已登记）。
- `seed_admit` 三个缺省关开关（关时逐字节不变，登记 code_equiv）：`group_flow_provisional_to`（书级暂归一字形，组 id→字，须在该组 forms 内；全唐文彝组 yi_560 兜底落 𢑱 → 彝）、`ref_lib_coord_dissent`（坐标对位给实字且与现役对位语义不同时不走 `ref_lib`，硬疑问落审；全唐文 r11 麒→麟、褚→諸、俘→俾）、`replace_form_edge_exclude`（`replace_form: lib` 不换成假边表 `edge_pair_exclude.tsv` 里的另一半，往→住）（形近字线 11-05）。
- `scripts/zhengli/pending_list.py --seg-flags`：读 guji-manager `review/seg_defect --gate` 出的同字对照自检旗表，已放行的切笔格（clipped）改送人审（why `seg_defect`、`src: seg_selfcheck`），已在单上的只加 `seg_kind` 证据；`.meta.json` 指纹对不上现行产物就停。`republish prep` 在跑 pending_list 前按书级表现算旗表（`--no-seg-selfcheck` 关；书没开、manager 太旧都不跑）。只动 `scripts/`，不改指纹，缺省输出不变（两部书都登记为关）（A22 B1③）。
- `scripts/eval_ref_verify.py`：5b「验证整理本字」评测，在三书人裁 5b 冻结集上量 emb 首位且领先 ≥ m 作为证据的放行率与错放率（只动 `scripts/`，不改指纹，A23）。
### Changed（原误记在 0.6.3 下，实为 0.6.3 发版后合入）
- cell_shrink 再生字块提速（2026-11-05，A20）：执行机缓存是空的时下游逐格再生字块，本页 cells 产物与列图改按页记一次（原先每格重读 JSON、重解整列 PNG）。样页每格 7.5 → 3.8 ms，逐像素不变，已登记代码等价。
- seed_admit 加 `iron_ex_from_store`（2026-11-05，A20，缺省关）：铁证判别器的人裁刻例图从字形库取，不读缓存，产物不再随执行机缓存变；开不开待用户看 A/B（`doc/开关登记表.md`）。缺省关时已登记代码等价。
- 图形评测折叠己已巳、日曰（2026-11-05，Sheldon：这两组图上分不开，匹配到组内任一个都算对，不单独统计正确率）：新增 `scripts/eval_fold.py`；`eval_db_match.py`／`eval_match_pairs.py`（缺省折叠，`--no-fold` 回旧口径）／`eval_oov.py`（同）／`calibrate_lib_witness.py` 按组折叠金标与候选。只动 scripts/，各步指纹不变。

## [0.6.4] - 2026-11-05

### Fixed
- 文意留痕 `methods._ctx_out` 只留白名单键，把 #1071 记的待裁问题 `extra.ask` 丢了，`llm_queue export` 恒为 0 问：保留 `ask`（#1080，SJ）。seed_admit 指纹随之变，第5轮殿本从 seed_admit 起重放。

## [0.6.3] - 2026-11-05

### Changed
- 页型老写法改报错（A20 11-13）：册 yaml／基础配置里的 `border_detect_gate.body_pages`／`table_pages`／`row_segment.roster_pages` 读配置时抛 `BookConfigError`（11-04 起警告）；运行覆盖不管；`GUJI_ALLOW_OLD_PAGE_SYNTAX=1` 放行。中心库 391 册已扫过没有在用的；迁移脚本（guji-manager #548）核指纹时自动放行。只改配置读取，不动 Step、`code_hash` 不变。
- seed_admit `iron_ex_from_store` 改缺省开（2026-11-05，用户定）：铁证刻例图一律从字形库取，产物不再随执行机缓存变。**各书 seed_admit 判过期、要重跑**；史記 01 上 3 格待审转放行（都合坐标对位字）。
- 管线缺省不调 Anthropic API（2026-11-05，用户定；#1071、#1072）：文意 L3／二审小组／看图判只读裁定库，没命中弃权 `abstain:llm_pending` 并在产物留下问题；`python -m open_guji_cv.feedback.llm_queue export/import` 导出待裁清单、把对话统一审的答案写回裁定库。`GUJI_LLM_ONLINE=1` 才在线问。
- seed_admit 页头计数：src_code_conflict 降审计入 n_auto/n_review（#1046）。

### Added
- row_segment 书级开关 `layout_raise_box`（2026-11-05，A22，缺省关）：闸认出抬头框而逐列格位表记不抬头（首字顶格）时，加一张表按闸级数重编格号的候选格网，坏格严格更少才选；抬头框要比本页不抬头列高半格。殿本 164 列沙箱 84 列改对。关着时逐字节不变（code_equiv 已登记）。
- 三书人裁金标与 L2 证人标定脚本（2026-11-05，A23 字形领域中期第二项）：`scripts/build_book_human_shards.py` 从中心库人裁冻结 char-clustering 5a 分片＋5b `rare.jsonl`；`scripts/calibrate_lib_witness.py` 按生产口径重放 Step5-a、标定「库前五 ≥ t」证人；`eval_oov.py` 加 `--bench/--items/--no-flagged` 与分层报数。`build_match_pairs_dataset.py` 随机对循环加尝试上限（小书同字对不足时死循环）。只动 scripts/，各步指纹不变。

### Changed
- cell_shrink 书级开关 `inner_frame_profile`（缺省关，要 `inner_frame_cut` 一起开；A22-2，2026-11-05）：小段投票拟不出内框细线的页（殿本新图约两成页，内线磨成点线），按外框拉直的整宽行墨再找（`seg.frame_line._profile_inner`）。列端评测集 frame-end-crop 带框 17→8、切笔不变；开关关着各步指纹不变（code_equiv 登记）。
- 弹性对齐提速（2026-11-05，A20 性能子任务）：`clustering/verify._elastic_align` 的 query 侧取数表按条记忆（库匹配一个 query 连打约 10 个候选），块内位移最优从花式取数改成滑窗最大值。结果逐位不变，已登记代码等价，各书产物不过期。同机微测单次对齐快 10–18%；任务库史記 01 册两单（不同执行机）对齐 2.1 → 1.0 ms／次。
- 拆分 P4 中层（2026-11-04，用户「继续 都做完」）：`guji pipeline`／`status`／启动时的 manager 行为改成钩子（`core/hooks.py`，入口点组 `guji.hooks`，由 guji-manager ≥0.3.3 登记）：开跑前备钉版字形库／模型／语料与 Step5-b 模板索引（prepare）、整册跑完自动存包与没存包提醒（finished）、status 的收尾闸／裁放不一致／看图待审（status）、派生缓存取件器与耗时记录（startup）。没装 manager 时照跑；只有册钉了字形库、模型或语料时 `guji pipeline` 拒跑（退出码 2，`--no-prep` 放行）。`guji rerun`／`pagekinds`／`cache`／`product`／`products`／`perf` 搬去 guji-manager（老版本 manager 给装法、退出码 2）。`ops` 剩下的（除 model_blobs，测试开跑取模型要用）、`render`、`review`、`exp`、`feedback.vision`、`jobs.perf_push`、`cli_products`、`cli_perf` 删除；`ops/preflight.py` 改放 `open_guji_cv/preflight.py`（归 pipeline）。cv 里已不再有 manager 一侧的命令模块（`MANAGER_CLI_MODULES` 为空）。各步指纹不变。

### Fixed
- 插件命令在同一进程第二次建 parser 时（测试、控制台）被当成 cv 自带而漏登：`load_plugin_commands` 记下哪些是插件登记的（`_PLUGIN_ADDED`）。拆分 P2 第三批前置。

### Added
- S 类待审成因归因（A22-3，11-04）：`python -m open_guji_cv.review.seg_causes <册…> --products <产物根> [--pending …] [--known …] [--out 目录]`，只读产物包，把 S01–S04 待审格按包里的事实（钉页、页型、整理本∅、格位对得上、假大印／印章、反色带、页／列未过闸、列网、格少于整理本、错位、格数／格高离群、对位冲突）拆开，出汇总.md／逐页.tsv／逐格.tsv，各书自跑。统计口径仍是 `pending_reason`，不写单、不新增原因；不在任何 Step 的 `code_deps` 里。

### Changed
- 拆分 P3 jobs（2026-11-04）：任务库的执行方与命令（`jobs/` 的 runner、cli、board、notify、exit_trace）搬去 guji-manager（≥0.3.2），cv 留 spec、store、jobsdb。`guji job` 登记 `MOVED_TO_MANAGER`；`scripts/guji_jobs.sh` 改跑 `python -m guji_manager.jobs`，`python -m open_guji_cv.jobs` 留作转发（老执行方空闲换代码时沿用老命令行）。15 个测试文件随之搬走。19 步 `code_hash` 不变。
- 拆分 P2 第四批（2026-11-04，用户「继续 都做完」）：cv 里已没有别的模块依赖的 manager 一侧代码（118 个模块，约 3 万行）搬去 guji-manager（≥0.3.1，同路径 `guji_manager.<原路径>`），cv 删除：`review`（留 verdict_view）、`feedback` 生产侧、`eval`（留 rulers／colgeom／round_check）、`exp`（留 compare／labels／stats）、`formats`、`render`（留 overlay）、`snap`、`ops` 大部分、`report.html／run／progress`、`gold.transfer`、`datastore` 的 backup／spreads／verify／source_xform，及命令 close-check、exit-check、audit、char-diff、db、store、recheck、glyphlib、rekey-cells、promote、corpus、glyph-db、model、font（`MOVED_TO_MANAGER` 给装法）。相应 101 个测试文件搬去 guji-manager `tests/from_cv/`。`console_api` 里指向已搬模块的名字改取 `guji_manager.*`（控制台要装 manager）；`manager_api` 删去已搬的、加 270 个搬走代码仍要用的名字。`scripts/` 里 54 个脚本改从 `guji_manager` import，`scripts/zhengli/` 用到的没装 manager 时先调 `ensure_manager`；测试里 `ensure_manager` 不动本机的包（conftest 设 `GUJI_NO_ENSURE_MANAGER=1`）。`python -m open_guji_cv.review.seg_causes` 等改为 `python -m guji_manager.…`。19 步 `code_hash` 不变。
- 页型表加 `cover`（书衣／封面）页型（A20 11-04，SJ 建议，PATCH）：册 yaml `page_kinds: {cover: [页号]}` → 新参数 `border_detect_gate.cover_pages`，点名页记页型 `cover`、整页跳过（reject `page_type_skip`，flag `page_type_cover`），与自动判出的封面产物同形（网站占位按页型 `cover`）；同页不许同时写 cover 和 body／table；`guji pagekinds` 认「点名封面」。`cover_pages` 缺省空、空时不进参数 dump；border_detect_gate 代码变了，已在 `core/code_equiv.py` 登记（不点名封面的册产物逐字节不变，各册不过期）。
- 拆分 P2 第三批：15 条命令的命令层搬去 guji-manager（≥0.3.0），cv 删除 `cli_exp.py`、`cli_ops.py`、`cli_feedback.py`、`cli_eval.py` 与它们的命令层测试（9 条，含 `guji snap` 4 条），登记 `MOVED_TO_MANAGER`、`MIN_MANAGER_VERSION`。搬走的命令：exp、snap、archive、release、deploy、events、gold、batch、label-batch、eval、check、groups、cards、progress、collate。底下逻辑仍在 cv，`manager_api` 加 73 个名字。命令和参数不变；不碰任何 Step，`code_hash` 不变。
- IDS 模板库挪进模型系统（A24 11-04，Sheldon 同意；PATCH）：`config/groups/*/ids_bank.json`（73 个）和 `can/whole_bank.json` 是从殿本人裁挖出来的，按「从哪里来」归殿本 book 层——`model_pack.KINDS` 加 `ids_bank`、`ids_whole_bank`（含出处），`corpus_pin._not_corpus` 不再把它们算语料（老清单登记过的核对时跳过，钉着语料的册不受影响），`core/model_override` 的运行时换路径加上 `bank_path`、`whole_bank_path`（册钉旧模型号时模板库也走缓存根）。cv 自带的模型表 13→87 项、语料表 136→62 项（重写 `guji model registry`／`corpus registry`，87 个文件早已在 R2）。文件内容不动，`ids_online.fingerprint` 按内容哈希，**seed_admit 指纹不变**；`ids_override.tsv`、`ids_fine.tsv` 是手写规则，仍算语料。**注意**：已钉 `model: 2` 的殿本、史記在 `guji model build` 出 m3 之前，模板库改了不会被起跑校验发现（原先由语料钉号盖着），出新号时一起钉。不碰任何 Step 的 `code_deps`，`code_hash` 不变。
- `seed_admit.group_flow` 缺省改成通用字组，不含码位组 `cp_*`（A24 11-04，多书设计 A3，Sheldon 同意；**不要在下一轮统一重跑之前合**）：`cp_*` 是殿本逐对看图定的码位结论，新书缺省不该带上。新增 `groups.registry.generic_flow_names()`。殿本基础配置显式写了全集（含 `cp_*`），不受影响；但**史記 988g3f0wsu（42 册）、全唐文 995ejelvk0（248 册）的册配置和基础配置都没写 `group_flow`**，一直吃缺省全集——合之前要先把旧缺省全集显式写进它们的 `book_defaults.yaml`（`params.seed_admit.group_flow`，名单见 /mnt/project-files/a24/设计/group_flow-旧缺省全集-2026-11-04.txt），参数 dump 才与旧缺省逐字相同。改了 `steps/seed_admit.py`、`groups/registry.py`，两者都在 seed_admit 的 `code_deps` 里，**所有书 seed_admit 的 code_hash 变**，所以放在一次本来就从 seed_admit 起重跑的轮次里合；其他书（幼學、qtw-draft、北行、增廣等）有没有显式 `group_flow` 还没逐一核。
- 拆分 P2 准备：`scripts/zhengli/zl.py` 开工也先调 `ensure_manager.py`（下一批 `snap`、`events`、`collate` 等命令要搬去 guji-manager）。
- 页型表 `page_kinds`（A20 11-04，管线重组方案 B 第四期，PATCH）：册 yaml 顶层 `page_kinds: {body|table|roster: […]}` 取代散在 `border_detect_gate.body_pages`／`table_pages`、`row_segment.roster_pages` 里的页号，读配置时逐层翻回这三个参数，**值不变、Step 参数指纹不动**（`core/page_kinds.py`；不改任何 Step、不动 `code_hash`，契约只增可选字段）。`page_kinds` 属实测版式，不许写进基础配置；`guji book show --effective` 来源标「（page_kinds）」。新增只读命令 `guji pagekinds <册>`（点名／页型规则判／最后处理三栏对账，疑似误判的跳过页单列）与迁移脚本 `scripts/migrate_page_kinds.py`（干跑，每册核逐步 params_hash 不变，不推库）。老写法读配置时发 `FutureWarning`，**0.7.0 起报错**。
- 分段计时第二轮（A20 11-04）：`cli_perf.PERF_HOOKS` 加匹配器里面（`verify._elastic_align`／`_prepare`／`_elastic_miss`、`HogFeature.extract`）、seed_admit 铁证闸 `_iron_decide`、字组流程 `groups.flow` 各段与影子闸 `ShadowGate.judge`。只改名单，不改 Step 源码，`code_hash` 与产物不变。
- seed_admit 每页读人裁提速（A20 11-04，耗时统计查出 `rebind_library_shapes`＋`human_chars` 每页约 0.6 s）：殿本 vol04 每页 0.95 s → 0.2 s。大头是 `bindings.page_state` 逐页调 `cells_step()`、每次 `load_book` 重读册 yaml，`book_bindings` 一次对全书有人裁的页各调一遍，现在算一次传进去；事件读口记住过闸结果（`EventLog._gate_cached`：问过的各册 `source_rev` 都没变才复用，换图源切 yaml 立刻重判），`book_bindings` 两种分组共用一遍排序。绑定缓存键照旧含备选切法列（`page_state`），没加新的缓存层。改的模块都不在任何 Step 的 `code_deps` 里，`code_hash` 不变；vol04 全册 218 页新旧代码 seed_admit 产物逐字节相同（4 进程，整步墙钟 200 s → 157 s）。

## [0.6.2] - 2026-11-04

第4轮统一重跑用的版本（A31，用户 11-04 定「重跑尽量发新 cv 版本」）。比 v0.6.1 `code_hash` 变了的 Step：**border_detect**（#1010）、**seed_admit**（#999、#1007、#1009 动了它或它的 code_deps）。

### Fixed
- border_detect 1.19：列宽重拟合拟不出时减本页底色重拟，修 vol43 p1 满页霉点漏两条界行、整页未过 L1（A22，#1010）。
- db push/sync：本地字形账本被清空时拒推，防本机空壳清中心库（#1013，11-04 殿本账本被清事故后）。
- feedback：knn_infer 来源（字形近邻推断事件）不当人裁（#1006）。

### Added
- datastore/source_xform：换图源后旧页坐标→新页坐标（#1008）。

### Changed
- 第4轮字组（A24，#999）：于千子干笔画下限放宽、kgc 冦宼㓂按整理本定寇、can/ba 影子闸挑中整理本字时改放、终审上下文抽成 utils/final_ctx.py。
- 文意裁定事件带 `pending_reason`（缺省 unknown；字组问大模型缺省 group_abstain，PUA/GB/降审脚本显式传）（#1007、#1009）。`feedback.rulings` 在 seed_admit 的 code_deps 里。
- 待审原因：史記夹注分法不均 `jiazhu_uneven` 归 seg_defect，细分 jiazhu_uneven（#1012，review 层，不动指纹）。
- 步内分段计时（A20 11-04，Sheldon 选「大头两步加分段计时」）：`cli_perf.PERF_HOOKS` 点名 glyph_match、seed_admit 的各道关与匹配器 `GlyphMatcher._match` 等，`guji step`／`pipeline` 起跑时换成计时薄壳，分段记进 perf 记录并推任务库。不改 Step 源码，`code_hash` 与产物逐字节不变（`tests/test_perf_hooks.py` 拿真匹配器核开壳与不开壳产物相同）。`GUJI_PERF=0` 关。
- `invert_detect`（Step0 反色带）审过登记进 `core/parallel.AUDITED`，`--jobs N` 按页并行（A20 11-04，耗时统计查出串行、并行效率 0.25）。`core/parallel.py` 不进指纹，产物不变：殿本、全唐文、史記、北行共 130 页（含 4 页反色带）串行与 4 进程产物 sha 逐页相同。

## [0.6.1] - 2026-11-03

### Added
- 任务库：一批单全部跑完，自动通知提交人（11-04，sheldon 定）。某人名下没有排队／在跑的单、且有终态单没通知过时，执行方收尾（或空闲时）给 `submitted_by` 发一条汇总（成功／失败／被拦，附单号与简短原因），走中转站 send-to-roster；`jobs.job` 加列 `notified_at`（加列时历史单补成已通知），发送失败不影响单、退回下次再发。新 `jobs/notify.py`。不碰 Step，指纹不变。
- 待审原因规范文档 `doc/design/待审原因PendingReason.md`（A31，11-04）：是什么、真源与取法、29 个取值表、各处数据怎么写（单、卡、事件、裁定、看图、网站、看板、manager、book-text char v0.4）、各仓副本、加改弃用流程、迁移记录。只加文档。
- 语料：cv 自带底库语料表 `config/corpus-registry.json`（`core/corpus_files.py`）＋`guji corpus registry`，`corpus upload|fetch` 不给 `-w` 时按表进出 R2；`guji pipeline` 起跑前、`install_release.py`、测试开跑前缺了自动从 R2 取回原位（为 rc 时语料表搬出 git 做准备，L0）。
- 模型系统：一个环境里两本书钉同一模型的不同版本（`core/model_override.py`，设计 `doc/design/模型系统.md` 4.2 第 4 条）。钉了 `model:` 且 cv 仓里的模型与清单内容不同时，按 sha 摆进 `$GUJI_DATA_HOME/model-cache/…`，运行时把读模型模块的缺省路径改指那里；模块源码不动、`code_hash` 不变，仓里一致的册逐位同前（L0）。
- 历史事件补待审原因（A31，sheldon 11-03 定「回写，推不出写 unknown」）：`scripts/zhengli/backfill_event_reason.py` 给 `feedback/{events,rulings,vision}` 里的 `confirm`、`ctx_ruling`、`vision_check` 加 `pending_reason`（按 group／route／subclass／via／来源推，推不出 `unknown`），按原行写法重写、别的字段不动；缺省试跑，`--write` 在人裁写入锁内写。殿本试跑 65,617 条。不碰任何 Step。
- book-text 的 char 写待审原因（A31，sheldon 11-03 定；guji-format char v0.4 §4.8）：`guji_char_cord.apply_pending` 给待审单上的格写 `pending_reason`、去掉待审格的 `lacuna`／`guess_c`（`lacuna` 只给审过定阙的格），用到就把 `$schema` 升 v0.4；`_tok` 把待审 □ 与阙文同写 `[[]]`，分行稿逐字节不变。`republish.py` 升 book-text 时按同版公众单＋团队单写；`export_guji_format.py --pending` 可在导出时写。不改 Step9，指纹不变。
- 字形第三步：字体档进 R2（A20，11-04）。cv 带字体表 `config/font-registry.json`（11 个文件约 145 MB，已传 R2），新命令 `guji font registry|upload|fetch`，`guji pipeline` 起跑前与 `install_release.py` 装完自动补齐 `fonts/`；商业字体 `fonts/kangxi/` 不进表、不上公开的 R2。文件放回原位，代码与指纹不变。
- 语料底库文件搬出 cv 的准备（A20，11-04；`doc/design/语料库分层版本.md` 末节）：`guji corpus upload --all` 改传钉的清单里引擎仓的全部文件，不论大小，仓里改过的按底库 `repo_commit` 从 git 取当时那一版；`guji corpus fetch` 连引擎仓小文件一起取回原位；`guji pipeline` 起跑前对钉了语料的册自动补取缺的文件。不删文件、不碰 Step，指纹不变。已传殿本、史記钉的两版底库（131 个文件）。
- 模型系统收尾（A20，11-04）：模型卡加出处 `source`（`config/model-provenance.json`：训练脚本、训练数据、联动门槛，不进清单哈希）；字组 IDS U-Net（`config/groups/*/unet.npz`）挪进模型系统（种类 `ids_unet`），`corpus_pin._not_corpus` 不再算它语料，老清单里的条目核对时跳过；影子闸按训练数据改归殿本；cv 模型表扩到 13 个文件；`guji model upload` 不给 -w 传模型表。史記、殿本出 m2 并改钉 `model: 2`。
- 控制台待审卡带待审原因（A31，sheldon 11-03）：`review/cards.py` 出的每张卡加 `pending_reason`／`pending_reason_detail`，与出单同一套判法（`review/reasons.py::stamp_cards`，整页／整列对不上按这批卡自己数，刻例数取工作区 `glyph_db_path()`）；卡片缓存版本升 4、字形库进缓存键。不碰任何 Step。
- 模型系统：cv 自带模型表 `config/model-registry.json`（A20，11-04，为下一版把 `models/` 搬出 git 做准备）。`guji model registry` 重写表、`guji model fetch`（不给 -w）按表从 R2 补齐 `models/`，`guji pipeline` 起跑前自动补，`install_release.py` 装完也补；文件放回原位，代码与指纹不变。
- 补现行待审单的 `pending_reason`（A31，sheldon 11-03：已有数据也改写，推不出写 unknown）：`scripts/zhengli/backfill_pending_reason.py`，每张单取出单那一版的产物包 `rev-<rev>`（没有退回 ★main）用 `review/reasons.py` 判，只加 `pending_reason`／`pending_reason_detail`，别的字段不动；缺省试跑出报告，`--write` 才写回数据目录。殿本 99 张单 18,429 格试跑：全部取到出单版包，unknown 0。不碰任何 Step。
- 出单写待审原因 `pending_reason`（A31，sheldon 11-03 定）：新模块 `review/reasons.py` 按 `pending_reasons.yaml` 的 `priority` 逐条判一格为什么待审（判法搬自 A31 统计分类 v2：复审／改判、切坏、遮挡、整页整列对不上、极难形近、字组五种、整理本缺字／没字、库里没有、乱码闸、异体、形近护栏、刻例太少、改字层、库不认、与整理本不一致），都不中写 `unknown`；`republish.py` 出单时给公开单与团队单每格写 `pending_reason`（必有）与 `pending_reason_detail`，`cause`／`cls` 过渡期照旧双写。读 seed_admit／align_ref／glyph_match 产物、待审单字段与工作区 `output/glyph.db`（刻例数，库不在就不判刻例太少）。殿本 vol20、vol56 实测与 v2 统计分类逐格一致（差异只在改判复审优先、乱码闸先于刻例太少）。yaml 的 priority 按判定顺序重排。不碰任何 Step，`code_hash` 不变。
- 模型系统二期第一步（A20，11-04；设计 `doc/design/模型系统.md` 4.1）：`guji model upload|fetch`，清单里的模型文件按 sha256 进出 R2（键同语料大文件），取回时放回登记位置，所以 Step 代码、`code_hash`、指纹都不变；`guji pipeline` 起跑前对钉了 `model:` 的册自动补取缺的文件（`ops/model_blobs.py`）。已传史記、殿本 m1。
- 待审原因 `PendingReason`（A31，sheldon 11-03 定）：新模块 `review/pending_reason.py`＋配置 `review/pending_reasons.yaml`，全项目唯一真源。一格「为什么还在待审」只写字段 `pending_reason`，值为 29 个英文 enum 名之一（码如 `Z01` 只作分类值）；不确定一律 `unknown`。每个原因配大类、去向（human／llm／algo／deferred）、负责人、网页短名与说明、卡片形态、判定说明、旧码对应。`parse()` 对空值、认不出的给 `UNKNOWN`，`legacy_candidates()` 供迁移旧 `cause`／`cls`，`python -m open_guji_cv.review.pending_reason --json` 导出给别的仓。这是待审原因，不是判定依据（依据仍是 `why[]`）。本 PR 只加定义与守卫，出单写字段在下一个 PR；不碰任何 Step，`code_hash` 不变。
- 模型系统第一期（A20，11-04，Sheldon 定三系统构想；设计 `doc/design/模型系统.md`）：新模块 `core/model_pack.py`＋`guji model ls|build|verify|list`。每个模型文件一张卡（`model/1`：种类、sha256、层、归谁按从哪里来），本书模型总号清单 `config/model-pack/m<N>/manifest.json`（数据目录，随 db push 进中心库）；册 yaml `model: N` 钉住后，读模型的步起跑前校验清单（`GUJI_MODEL_DRIFT=warn` 放行），同时钉了 `corpus:` 的册 `group_flow_fingerprint` 并上模型内容，补上「钉语料的册换 L2 小头／rr_clf／rr_shape／book_knn 不过期」的缺口。opt-in：不写 `model:` 的册指纹逐位不变。任务单 `book_overrides` 认 `model`。
- 提速两处（A20 11-03，耗时统计查出；产物逐字节不变、各册不过期）：①页型判定 `clustering.page_type.page_features` 的长线形核开运算（竖线核长 0.3 页高）换成 `boxFilter` 滑窗计数 `line_open`，与 cv2 原式逐位相同；页级并行的 worker 里 OpenCV 单线程，全唐文原图上这一处每页 3.5 s，`border_detect_gate` 每页约 4.2 s → 0.4 s（殿本小图约 2 倍）。登记 `core/code_equiv.py`。②`seal_detect` 审过登记进 `core/parallel.AUDITED`，`--jobs N` 按页并行（原先串行、并行效率 0.25）；`core/parallel.py` 不进指纹。证据：随机图 14,400 例＋全唐文、殿本、史記、北行 36 页真图 page_features 逐项相同；全唐文 12 页、殿本卷首卷末 24 页（含 5 方印）`border_detect_gate`／`seal_detect` 与 origin/dev、串行与 4 进程产物 sha 逐页相同。
- Wiki 调整（Sheldon 11-03：重点四库总目，捎带全唐文、史記）：加「殿本四庫總目」专页（页型图组、职名页放行、各册落审率），各书一览补全唐文（v006 本地跑 Step1–4 出图），幼學鰲頭压成一小段、删「自由版式」页。只动 `wiki/`。
- 跑批耗时统计（A20，11-03，Sheldon 定；方案 Claude Doc《CV 管线性能统计方案》）：新模块 `core/perf.py`（`span`／`timed`／`count`，不在跑批里时是空操作），引擎 `Engine.run()` 自动给每步每页记计算、算指纹、清缓存、落盘与整步准备的耗时，并行时子进程的分段随结果带回；每次运行写一份 `<产物根>/../perf/<册>/<run_id>.jsonl`（机器规格、cv 版本、任务库单号 `GUJI_JOB_ID`、每步汇总与最慢 20 页），放在产物根外、不进 manifest 与产物包。新增 `guji perf top|show|pages` 读本机记录。`GUJI_PERF=0` 关掉，`GUJI_PERF_DIR` 换目录。`core/engine.py` 不在任何 `code_deps`，`code_hash` 与产物逐位不变（`tests/test_perf.py` 核开关两种跑法产物与指纹相同）。推到美国服务器 jobs 库 `perf` 表等 jobs 客户端切过去再加。
- 跑批耗时推到美国机任务库（A20，11-03）：设了 `JOBSDB_TOKEN` 时每次运行写完自动推 run 一行＋每步一行（含最慢 20 页，约 15 KB）到 `jobs.perf_run`／`jobs.perf_step`（`jobs/perf_push.py`，表幂等自建）；**只推美国机，不推 Neon**。新增 `guji perf top --remote [--by host|cv_version|book]`、`guji perf job <单号>`、`guji perf push`；执行方给子进程带 `GUJI_JOB_ID`，`--isolate-steps` 的各步记录用 `GUJI_PERF_GROUP` 串起来。不碰任何 Step，`code_hash` 不变。
- GitHub Wiki（Sheldon 11-03）：源文件在 `wiki/`（17 页＋侧边栏，以 v0.6.0 为基线，配殿本、史記、北行古本、幼學的真页面截图），出图脚本 `wiki/tools/make_shots.py`＋清单 `shots.yaml`（从产物包画版框、列带、字格、夹注、印章、放行等叠图）；`.github/workflows/wiki-sync.yml` 合进 main 时同步到 Wiki。`doc/版本号规矩.md` 加第八节：每升 MINOR 整体重改 Wiki，算在发版清单里。只加文件，不碰任何 Step，`code_hash` 不变。

### Fixed
- 任务库通知：`notify_submitters` 在库层返回 None 时当「没有到期的」，不再抛 TypeError 让执行循环退出（`test_jobs_runner_refresh`、`test_jobs_worker_conn` 因此挂，rc 修复，A31）。
- seed_admit 指纹补漏：#951 新加的 `groups.pair_shape` 补进 `code_deps`（seed_admit `code_hash` 随之变，本版 seed_admit 本来就改了，不额外多一次重跑），`path_params` 登记表补 `group_flow_pair_shape`（rc 修复，A31）。
- 用字账按书选（A20 11-03，配置分层清理第 5 条）：`seed_admit.edition` 还是缺省（殿本的 `wuyingdian_zongmu`）时按书换键（`core/ledger_edition.py`、`core/step.py::_with_book_ledger`；书 ID 取生效 `book_id`，没写取中心库工作区名），别的书没有自己的账（`config/variants/books/<书 ID>.json`）就是空账；审字卡、组视图同样按书取。**影响**：殿本与认不出书的册参数逐字节不变；史記、全唐文等能认出书 ID 的非殿本册 `seed_admit` 判过期（参数 `edition` 变了），自动放行不再拿殿本的惯刻形、殿本人裁过的转换对当先验。L2：从 seed_admit 起重跑（可与 #911 iron_gate 的重跑并一次）。不碰任何 Step 模块与 `code_deps`，`code_hash` 不变。
- 配置分层清理第二批（A20 11-03，Sheldon「剩下几条都做完」）：①任务库准备（`rerun_prep.sh`）改值走运行覆盖 `GUJI_BOOK_OVERRIDE`，不再 sed 本机册 yaml（旧 tag 不认才退回），执行方把它与 `book_overrides` 合成 `--override` 带进 pipeline；`guji … --override` 叠在环境里已有的覆盖上，不再顶掉。②`guji book show --effective` 列出借来的字形库（`workspace.yaml` 的 `glyph_lib.borrow`）及本机副本 rev、钉版快照里的借库。③推中心库前拦下「生效 `corpus` 在那册钉子账里查不到」的册（多见于写在基础配置里），`resolve_pin` 的报错说清总号每册各编各的。④新增 `scripts/check_base_corpus.py`，`doc/版本号规矩.md` 第三节第 5 条加「底库文件变了要配新底库」。只动工具与推库检查，不碰任何 Step 模块与 `code_deps`，`code_hash` 与产物指纹不变。
- `iron_gate` 缺省值两处对齐（Sheldon 10-23 定缺省开，11-03 确认）：`load_book` 读册配置时没写 `iron_gate` 的按**开**算（原先按关，与 `BookSpec` 缺省 True 不一致）。**影响**：册 yaml 与基础配置都没写的册 `seed_admit` 判过期（`iron_gate` 在 `book_deps`）——11-03 中心库实查：史記 988g3f0wsu 42 册、全唐文 995ejelvk0 236 册（另 12 册已显式开）、qtw-draft 5 册、幼學 yxat 1 册；殿本（基础配置已写 true）、北行（册里已写 true）不受影响。L2：从 seed_admit 起重跑。`code_hash` 不变。
- Step 参数优先级与文档对齐（A20 11-03 配置分层清理）：册配置 `params:`（基础配置 ∪ 册 yaml ∪ `--override`）在 `Engine.__init__` 按字段叠在管线 yaml `params:` 之上、`--params` 之下；以前管线 yaml 写过的字段册配置盖不住（只涉及 `modern_body` 的 `column_gate`、`cell_shrink`、`glyph_match` 三项）。册配置 `params` 里写 `null` 也能去掉管线 yaml 的值。刻本链管线没有 `params:`，殿本、史記等参数指纹逐位不变；现代链只有册配置写了这几项的书会变。`guji book show --effective` 新增 Step 参数逐字段来源（含管线 yaml 层）；`--override` 不许改 `book_id`、`volume`、`volume_width`、`chapter_width`。不碰任何 Step 的 `code_deps`，`code_hash` 不变。
- `guji source pull` 等动作在 dev 上报 invalid choice：拆分 P1a（#880）给 `cli_source` 加的插件表 `COMMANDS` 盖掉了同名的动作表；动作表改名 `ACTIONS`。只影响 dev，未发版。

### Changed
- 拆分 P2 第二批：`guji source`、`guji cellvotes`、`guji freeze` 的命令层（`cli_source.py`、`cli_cellvotes.py`、`cli_freeze.py` 与它们的命令层测试）搬去 guji-manager（≥0.2.0，同日合），cv 删除并登记 `MOVED_TO_MANAGER`、`MIN_MANAGER_VERSION`；底下逻辑（`datastore.sources`、`feedback.web_votes`、`ops.freeze_register` 等）仍在 cv，`manager_api` 加 31 个名字。命令和参数不变。不碰任何 Step，`code_hash` 不变。
- 拆分 P2 准备：整理脚本 auto_cycle、proof_cycle、republish 开工先调 `scripts/zhengli/ensure_manager.py`（云端复用 `ensure_manager.sh` 装／更新 guji-manager main；别的机器没装只提示），为下一批搬走 `guji source`／`cellvotes`／`freeze` 铺路。
- 拆分 P2 第一批：`guji opinions`（`opinions/`、`cli_opinions.py`、`config/opinions/rules.json` 与 `tests/opinions/`）搬去 guji-manager（同日合 guji-manager 对应 PR），cv 删除；`cli_v2.MOVED_TO_MANAGER` 登记，没装 manager 时给装法；新增 `MIN_MANAGER_VERSION`（opinions 要 ≥0.1.0），旧版 manager 里早先复制的过期副本（云端快照种子带着 10-27 的 opinions）不再被认，提示更新。`manager_api` 加 `data_home`、`central_data_dir`、`CentralError`。不碰任何 Step，`code_hash` 不变。
- 拆分 P1b：`cli_v2` 里 24 条 manager 一侧命令原样拆到 5 个模块——`cli_ops`（snap、archive、release、deploy）、`cli_feedback`（events、gold、batch、label-batch）、`cli_eval`（eval、check、groups、cards、progress、collate）、`cli_glyph`（store、recheck、glyphlib、rekey-cells、promote、corpus）、`cli_close`（close-check、exit-check、audit、char-diff），经 `MANAGER_CLI_MODULES` 登记；`cli_v2` 从 3600 行减到约 2000 行。57 个子命令及参数与改前逐一相同。顺带修插件加载：一个模块几条命令共用一个 `add_parser` 时只调一次（原先第二条起 handler 登记不上）。不碰任何 Step，`code_hash` 不变。
- 拆分 P1a：cv 里 manager 一侧的 9 个命令模块（glyph-db、exp、db、products、source、opinions、cellvotes、freeze、job）各加 `COMMANDS` 表（同 guji-manager 插件接口），`cli_v2` 改按 `MANAGER_CLI_MODULES` 名单现 import 登记；57 个子命令及参数与改前逐一相同。以后搬走一个只删名单一项、登记 `MOVED_TO_MANAGER`。不碰任何 Step，`code_hash` 不变。
- 拆分 P0：`cli_v2.MOVED_TO_MANAGER` 登记搬去 guji-manager 的子命令（现为空），本机没装 manager 时 `guji <它>` 给出装法、退出码 2；新增 `scripts/ensure_manager.sh`，`rerun_prep.sh`、`guji_jobs.sh` 开工时把 guji-manager 装好并跟到 main（每 10 分钟最多拉一次，失败只警告），取代原先只提示的 `manager_hint`。不碰任何 Step，`code_hash` 不变。
- 拆分 P0：新增门面 `open_guji_cv/manager_api.py`（同 `console_api` 机制），guji-manager 过渡期用 cv 内部只经这里或 `api`；`test_facade_exports_resolve` 同时核两个门面的名字都取得到。只加文件，不碰任何 Step，`code_hash` 不变。
- 中心库省流量（A31 11-02，Neon 出流量 10-31 一天 48 GB）：`db pull`／`sync` 取整文件表（files：线上单每份约 1.1 MB、字形库清单 3.4 MB）一律按路径、按字节分批（≤8 MB／≤100 个），不再整表 2000 行一页读挂重试；`db pull --exclude <前缀>`／`GUJI_PULL_EXCLUDE`（`run` = `feedback/lists/proofing/`）按需拉取，部分副本记进状态、push／sync 拒绝；`rerun_prep.sh` 缺省 `GUJI_PULL_EXCLUDE=run`；任务看板只取要用的列。不碰任何 Step，`code_hash` 不变（PATCH）。
- 册配置点名表格页 `border_detect_gate.table_pages`（史記年表，Sheldon 11-02 定暂搁置）：点名的页页型记 `table`（新加进 `PAGE_TYPES`／`SKIP_TYPES`），整页 `page_type_skip` 跳过，不切分、不出待审、不进统计；优先于 `body_pages` 与 `grid_overrides_skip`。缺省空、不进参数 dump，各书产物不变。年表以后的做法见 ai-team `domain/CV/新书登记/史记文渊阁/年表方案.md`。
- 书级「大印只认这些页」`seal_detect.stain_pages`（A32，GUJI-637，史記 D 类）：缺省 None＝照旧每页都找、不进参数 dump；殿本 20 页回放产物逐字节不变，已登记 `core/code_equiv.py`，不让各书过期。史記各册真印只在首叶，没印页的纸面底纹被认成大印（01–03 册 115 格误判遮挡），书级配 `[2]` 去掉。
- R5 库否决只在库认得默认字时才算（A32，GUJI-637，vol20–99 r1 遮挡格）：`seed_admit` 1.31 `lane_seal_lib_veto_min_n`（缺省 2），`code_hash` 变（从 seed_admit 起重跑）。默认字在字形库里刻例不到 2 个时，库首位必然是别的近形字，「库反对」不算证据，不再否决。r1 包库否决 177 格里，刻例 ≤1 的 83 格看图 0 错（刻例 2 的 12 格有 1 错、≥10 的 44 格有 6 错，照旧否决）。113 页回放新放 88 格、0 格收回，逐格看图未见错。
- 字形库 edition 一律是书 ID（Sheldon 11-01 定，QTW 转 A23）：`GlyphDB.admit_instance` 在库没声明 `meta.book_edition`、调用方也没点名 `edition_tag` 时抛 `MissingBookEdition`（原先静默按实例 id 前缀 v2／volNN 当 edition）；`glyph-db stats` 加 `edition_problems`，`close-check` 加 8b「字形库 edition 是书 ID」。不改产物指纹。
- 待审成因表 `review/causes.py` 的「交给」标注：A1/A3/A4/A5/A6/A9 不再一律写「切分」，改为「对位（成片时查切分）」，A3 只差 1 格＝挤格才归切分（A22 11-1 反馈：第1轮 538 格里 489 格切分没问题）。只改文字，不改判定，不动产物指纹。
- 卷末印页的空栏不再人审（A32，GUJI-637，vol20–99 r1 遮挡格 443）：`align_ref` 2.5、`seed_admit` 1.29，`code_hash` 变（从 align_ref 起重跑）。卷末页整理本只到「…皆附存目」，后面几列是「乾隆御覽之寶」压着的空栏；邻页／页钉位定位时这些列已过了整理本这半叶的末行，原先记「列行对应不成立」、印里的格 `via=none` 只能人审。
  - `align_ref`：这种列的退回原因改记 `COORD_PAST_LEAF`（「整理本这半叶没有这一列」），其他不变。
  - `seed_admit.occluded_past_leaf_blank`（缺省开）：遮挡格所在列是 `COORD_PAST_LEAF`、且这一列没有现役对位字 → 默认字来源记 `coord_blank`，由 R5 判非字。r1 包 80 册只有 5 页命中（vol21 p225、vol30 p140、vol37 p71、vol39 p176、vol44 p65），回放放 55 格，逐页看图全是印文碎块；其余页逐格不变。
- 异体边表自动暂归一 `seed_admit.edge_pair`（缺省开；A24 10-31，r5 重放 V 类「组外异体对」单格长尾约 360 对，`seed_admit` 1.28，`code_hash` 变）：整理本字与库首位互为「自动对」（`groups/edge_pairs.is_auto_pair`：边表 `edge_tier`=T1 纯异体且 ≥2 个异体来源、不在字组、不在 `config/variants/edge_pair_exclude.tsv`）、库首位 cov≥0.92 领先≥0.005、无护栏的待审格，放两形里已放行字频较高的一形（`config/variants/form_freq.tsv`）。通道 `edge_pair`，证据 `edge_pair.decision=provisional`（暂归一，将来筛出再拆）。只升不降、不碰人裁。r5 包 vol07–99 回放约放 94 格，看图全对；其余单格对多数不是异体（无边或只有 link／通假边），不碰。新增 `groups/edge_pairs.py`、两张表、`tests/test_seed_admit_edge_pair.py`。
- 印章遮挡格再放宽两条（A32，GUJI-637，vol20–99 r3 遮挡 931 格）：`seed_admit` 1.27，`code_hash` 变。只在册开 `lane_seal` 时生效。
  - `lane_seal_lib_veto_second`（缺省开）：默认字正是字形库第二名时库否决不生效。r3 包里库否决 340 格，看图默认字错的约 10 格全在「默认字不在库前二」那一档。
  - `lane_seal_codepoint_variant`（缺省开）：异体护栏遇到本书 `codepoints:` 已归一的异体对（𩔖→類、巻→卷、别→別…）或同在暂归一组 `PROVISIONAL` 的两形，不再拦，放归一后的字。
- `rerun_prep.sh`：迁仓过渡期的退回旧总仓没生效（`t` 包装总返回 0，克隆新仓失败也当成功），改成直接判克隆是否成功。

- `seg_samples.py submit --base <带注释的 tag>` 把 tag 对象的 sha 当提交交单，执行方检出后对不上（「cv 没切对」），改成 `rev-parse <base>^{commit}`（v0.6.0 组合验收时发现）。
- 下版框误取末行字身（border_detect 1.13，A22 查 A31「无整理本对位」10-31）：`seg/lines.find_horizontal_border` 下框次选峰原在 ±60 行窗里量，窗边的峰被截断、半高宽量不全分数虚高，末行字身横排一串时压过真框，整页下框上移一格、每列末字丢掉（vol84 p89、vol85 p94）。改为曲线多采一个窗宽再量；上框不动（抬头页主框靠那个截断分数才选中，另有链路）。vol20–99 共 13,320 页筛：54 页下框下移约一格，逐页看图全改对，其余逐位不变。`border_detect` 及下游判过期。PATCH。

- 列首／列尾格剥框线漏剥写本框线（cell_shrink 1.22，A22 查 SJ 报的史記列首格顶线残留）：`extractor.strip_frame_line` 判「线与字之间隔着白行」原只看紧挨线行的 2 行，毛笔线两边拖着几行毛边，被当成字连着线、整条不剥；剥时也只剥到线行，毛边留在图块边上。改为越过 `FRAME_LINE_EDGE` 行毛边再找白行，碰到白行就连毛边一起剥（碰不到＝字脚压线，照旧只剥到线行）。史記 01／02 册 `patch_qc.has_edge_frame_line` 命中 170→145（列首 98→73）；殿本 vol06、vol30 各 48／52 格变，看图全是剥掉线残、字不受损。`cell_shrink` 及下游判过期。PATCH。

## [0.6.0] - 2026-10-31

MINOR（用户 10-31 定）。含切分模块化（共用原语库 `seg/`、各套书自管 `books/`，M2–M4）、控制台与 manager 拆出、任务库按书 ID 区分与殿本工作区独立成仓、keben_free 第八轮等（见下）。

- 架构：`describe`（纯净性一句话）从 `ops/pack_purity` 下沉到 `datastore/packs.describe_purity`（标 main 要用，`datastore → ops` 的向上依赖让 `test_no_new_upward_imports` 红），`ops.pack_purity.describe` 保留为别名。rc/v0.6.0 上修，同改动合回 dev。
- jobs：执行方连续 3 单环境类失败就暂停领单 30 分钟并在 `workers` 里写原因（10-30 worker-23 的数据令牌坏了，一小时内 23 次 db-pull 500，别的执行方都正常），免得一个坏会话把排队的单的重试次数耗光。
- jobs：任务库加列后老连接报 `cached plan must not change result type` 会让执行方领单崩掉（10-30 加 book_id 时 #1153／#1156），`DB` 遇到这个错误自动重连重试。
- 任务库按书 ID 区分、殿本工作区迁到自己的仓（Sheldon 10-30）：四库总目（96mid1ogzk）的工作区搬进 `guji-workspace/96mid1ogzk-si-ku-zong-mu`（仓根即工作区，3711 个文件与旧仓逐文件核对 0 差异），`spec.WS_REPOS` 登记「书 ID → 仓」，ws_glob 里的书 ID 查得到又没显式给 `ws_repo` 就走它，执行方自检也查这个仓。册号（vol01）每部书都有，`jobs.job` 加 `book_id`（旧行按 ws_glob 补），同册互斥锁改成（书 ID，册号）——不同书的 vol01 能并跑；`guji_jobs submit --book-id`、`ls --book-id`，`ls`／板子多一列书 ID；`ws_repo` 不进指纹。`rerun_prep.sh` 找册 yaml 改按工作区 `.central.json` 的 ws id（原先取数据目录里第一个，多书会话会取错）。迁仓过渡期：会话没挂新仓时，执行方自检放行旧总仓，`rerun_prep.sh` 克隆不了 `--ws-repo` 就退回旧总仓里同一本书的目录。
- 自由版式 `keben_free` 第八轮（Sheldon 10-28 盯 yxat 9、10 页）：`layout_hints` 块与版面树叶子可写格式 `fmt`（plain 每列一行字／mixed 大字夹小注），`block_detect` 1.10 落进产物并给块编号 `label`（版面树按层 1a、1b）；`cell_cut` 1.5 `fmt: plain` 走 `segment_plain`（整列按墨切、块内识别字高作先验），字框加字号 `cid`＝页-块-行-字。只有 keben_free 管线用（yxat 一册）。
