# benchmark 登记表

每个小步一行，标准见 [验收标准.md](验收标准.md) S11、S12、B4。各线负责填自己的行、改了就更新；「住处」不是 cv `eval/` 或 manager 评测器的，算待搬（S11）。
2026-11-28 CV0 按审查时的现状起表，空格＝没有。2 切字各行 11-28 由 CV2 更新（脚本搬进 cv `eval/`，用法见 [2-切字/README.md](2-切字/README.md)「benchmark」）；同日接进统一接口 `guji bench`（cv `eval/benches/cut*.py`），史記跑通、数与基线逐项相同。旧切分集里跑不起的 page_crop、crop_margin、left_cut、right_cut、row_boundaries 与 border-detection/column-split 登记 deprecated（`eval/benches/cut_legacy.py`）。

**切字 bench 要装 torch**（2026-11-29 CV2）：`row_segment` 的切点裁判（`cut_judge=unet`）没 torch 会悄悄退回旧规则。11-28 发的切字基线是在没装 torch 的会话里跑的（当时 bench 带 `--allow-missing-deps`），比生产低（史記 cut-2d 列全对 0.819，装了 torch 0.877），作废重发；起切字 bench 不再放行缺依赖，缺 torch 直接报 failed。

**共用测试页集**（2026-11-30 CV0，`eval/testset.py`）：唯一权威 open-guji-dataset `testsets/<书>/pages.yaml`。金标 `bench.json`／`bench.next.json` 写 `pages_ref`（`testsets/<书>/pages.yaml@<版本>`）和 `pages_sha`，用 `python -m open_guji_cv.eval.testset stamp <金标目录> --dataset <仓根> --ref …` 生成（连 `vols` 一起写）。bench 跑前框架核对：页单 sha 不符、版本不符、金标里有页表没有的页、冻结包（`res.frozen` 的 `manifest.json`）缺页、页图 sha 不符，一律 failed（缺页不走缺样本率容忍）。没写 `pages_ref` 的旧金标照旧放行。`stamp` 只换每册的 `pages`，册里其他字段（source、pack、pack_label、page_image_sha256…）原样保留；页表里 `cut_split: none` 的页（只冻结、不计分，如汉书、朱楓林集供 cut-frame 用的难例页）写进 bench.json `frozen_only`，照样进缺页检查，但切字打分（`cut_bench.score_dir`）跳过，各 bench 用 `testset.scored(meta, 册, 页)` 判。

**冻结包与书层配置**（2026-12-01 CV0，`bench.frozen_config_drift`）：`needs` 含 `config` 的 bench 若给了 `res.frozen`，框架逐册逐步只看书层（含本次 `--params`）显式写的键，与冻结包索引 `sources.<册>.param_parts`（打包时逐字段参数短哈希）比，变了的记 `env.frozen_config_drift`＝{册: [步…]}；cv 缺省变了不算。打包时没记 param_parts 的旧包不报。只记不判；护栏总表见到它归「书层换钉·需重冻」，由切字线按现行书层重冻。

**回退旧产物**（2026-12-02 CV0）：本步没出产物、打分读了快照里的旧产物顶替时，请在 metrics 报 `fallback_cells`＝这类格数；>0 可信门判 failed（分数不是被评版本的）。

**人裁泄漏**（2026-12-01 CV0）：用人裁当金标的 bench，若被评产物里的格也走了人裁来源（admit:human、vis_ruling 读到人判裁定等），请在 metrics 报 `human_leak`＝这类格数；>0 可信门判 failed。要么关人裁从上游重跑，要么打分时剔掉这些格（剔掉数另报，不计 human_leak）。

**可信门**（2026-11-30 CV0，`eval/bench.py` `trust_check`，所有 bench 统一）：有结论的结果（ok／regressed）再过三条，任一不过改判 **failed**（护栏按不过算），原因写进 `reason`、明细写进 `result.json` 的 `trust`：① 主指标没出数（登记表写了 `primary_none_ok` 理由的除外，如 cut-gate、decide-gate 在金标没有坏样本时检出率无定义）；② 0 个样本且主指标没数；③ 缺样本率超过 `max_missing`（缺省 5%；取 `metrics.missing_rate`，没有就按 `missing / n`）。缺页一律不崩：切字 `cut_bench.score_dir` 遇缺 `row_segment` 产物的页，该页金标列照样进分母、记错、记 `missing`。起因：v0.10.9 护栏汉书 cut-2e-frame 246 格全缺、iou90 0.0 仍判 ok，cut-2d 缺 p0006 直接崩。各 bench 报缺样本请用 `missing`（整数，与 n 同口径）或 `missing_rate`。

**按书真实配置跑**（2026-11-30 CV0 定，所有 bench）：bench 用到的 Step 参数一律取这册书生产里实际生效的那份——经 `guji-cv pipeline` 跑的自然如此；直接调内部函数或包 `scripts/eval_*.py` 的，用 `ctx.real_params(<Step>, <册>)` 取（同生产 `resolve_params`：Step 默认＜套书缺省＜册配置＜`--params`），再传给脚本，**不许在脚本里写死缺省值**。要量非生产组合（A/B）走 `--params`，结果里如实记参数。起因：v0.10.9 `read-3a-e2e` 写死 knn_k=10、per_char=0（生产 15／3），殿本 novel 误放误报变坏。

**切字 bench 的参数来源盘点**（2026-11-30 CV2，按上条原则查 `cut-*` 全部）：
- 经 `guji-cv pipeline <链> <册> --from cut --to cut` 跑的（`cut-2d`、`cut-gate`、`cut-2e-frame`、`cut-2e-ink`、`cut-2b-band`、`cut-rulers`、`cut-lattice`、`cut-vol`）：Step 参数全走生产的 `resolve_params`（书层、册层、组配置），bench 没有写死的算法参数。链缺省 `guji_default`，按册的版式展开，同生产。
- `cut-2e-denoise` 原来不读书配置（不给 `--params` 就当开关关着），已改成逐册 `ctx.real_params("cell_shrink", 册).speck_clean`；书没开的仍是什么都不擦。
- 仍与生产不同、属 bench 设计的（结果 `env` 里都有记录）：① 第一步产物取各册 **main 指针的产物包**（`env.products`），切字用被测 cv 现跑，包若是旧版第一步，量的是「旧第一步＋新切字」；② 书仓 `code/` 取书仓远端 main、漂移只警告（`GUJI_CODE_DRIFT=warn`），册钉的 cv 与被测 cv 不同只警告（`env.pin_warnings`）；③ 不带人裁、不在线问大模型。书换钉、去 `code/`、换组配置后要把新包标 main、书仓合进 main，bench 才和生产一致（v0.10.9 护栏汉书：书仓旧 `code/` 的函数签名与新 cv 不合，row_segment 每页失败）。
- **人定切分的列单独分层**（CV0 2026-11-30 定）：bench 量算法、不带人裁，这条不改；但生产里有人定切分的列（中心库 `feedback/verdicts/char-segmentation/` 下 manual-cells、column-slots、touching-cuts、solo-notes、head-raise-columns 的 active 条目，按 册:页:列）在 `cut-2d`、`cut-gate` 里单独报 `metrics.by_pinned`（`cut-2d`：free／pinned 各自的列数、列全对、字数全对；`cut-gate`：人钉列数、坏列数、闸命中数），**不进主指标、检出率／误报率和翻转护栏**（逐样本带 `pinned`、`cmp_skip`）。这些列在生产里听人的，算法切得对不对不代表生产效果。要模拟生产整册效果（带人定切分跑）的对照另开一臂并标明，不和主指标混。
- **汉书 cut-bench 金标是银标**（CV2 2026-12-01，CV0 同意）：dataset `char-segmentation/cut-bench/hanshu`（02、26 两册 230 列）＝2026-11-29 在旧主包（cv0.7.114 第一步）上的切字产物，人只按整列看过好坏（`label_origin: checked`，count 级），没逐线核。在生成它的上游上重跑接近 1（0.9957），那是自己对自己，不是准确率；换上游就掉（cv0.10.7 主包 0.930，书层关 `border_detect.vline_track` 后 0.965，基线按 0.965）。掉的列里有金标线穿字、新切法反而对的（关 vline_track 后剩 8 列中 4 列）。**以后汉书换上游或 cut-2d 掉分：先把与金标不一致的列抽出来看图、量线上压墨，分成金标错／真变坏／两可，再谈改算法**；切字稳不稳用扰动一致性（`cut-2a-perturb`）量，不用对银标的列全对量。26:10:3、26:119:4、26:95:8、26:6:1、26:151:8 五列在逐线人核，核完出金标补丁版。记录 ai-team `domain/CV/A22/汉书格网取舍-2026-12-01/`。
- **全唐文重切**：#2287 把 `cell_shrink.ink_trim` 改成缺省开，全唐文定的是关。全唐文书层写上 `ink_trim: false` 之前，拿含 #2287 的 cv 跑全唐文的切字 bench 或重切，要带 `--params '{"cell_shrink":{"ink_trim":false}}'`（写 false，不是 null：null 是删键、回落缺省开），否则量的不是全唐文在用的配置。
- **`cut-2d` 的 `lost_cols`**（整列跟丢列数，CV0 2026-12-01 定、CV2 定口径，护栏 max）：一列里劈字格（预测格线落在金标字中间，离字上下沿 >15%）或错切格（金标格 y 没配上预测格）占该列金标格数一半以上，或劈字 ≥10，取先到者；只数计分的自由列（人定列、缺页不数）；`metrics.lost_list` 列出列号。平均数盖不住 046:79:1 这类灾难列（开竖线跟踪后整列格线逐格切进字里，劈字 0→37，列全对只差 1 列），以后改第一步的开关（`vline_track` 等）都看它。门＝当前基线值（缺省 0，`guard_overrides` 按书改）：全唐文 4（046:87:2 名下小字卷次，053:28:5／053:128:3／058:115:1 格位表与书影不合）；其余书基线 GM2 跑后补。
- **`cut-2d` 按册出分**（CV0 2026-12-03 定）：`metrics.by_vol` 每册报 `n`、`col_exact`、`lost_cols`、`lost_list`，总分照出（两册书层配置不同时，如脉经 1 老钉不开判官、2 开，总分不代表任何一册；各册自己的配置由 `ctx.real_kv(step, 册)` 逐册读，管线也是逐册起跑）。`guard_overrides` 可按册写：`{"by_vol": {"1": {"lost_cols": 4}}}`，总门＝各册门之和（没写的册用护栏缺省 0），各册的门判好写进 `metrics.by_vol[册].guards`（`[{metric, dir, limit, value, status}]`，没按册写门的书无此键），任一越线都 regressed；脉经现为 `{"by_vol": {"1": {"lost_cols": 4}}}`；旧写法 `{"lost_cols": 4}`（只管总数）不变。
- 打分口径是常数、不是算法参数：紧框容差 `tol` 2px、`cut-2e-ink` 带渣容差 6px、列全对口径 v2、`cut-lattice` 的 split。
- 缺页缺步：切字跑完缺 `row_segment`／`cell_shrink` 产物的页连同日志头几条失败原因记进 `env.cut_missing`；各 bench 报 `metrics.missing`（与 n 同口径：`cut-rulers` 是页，紧框类是格，`cut-2d`／`cut-gate` 是列），判 failed 归可信门。

**切字主指标与护栏方向**（2026-12-01 CV2，CV0 来信要补，护栏自动升基线要用；以 `eval/benches/cut*.py` 的 `primary`／`Guard` 为准）：「好方向」＝主指标往哪边走算变好；护栏列是代码里登记的绝对护栏（`flip_worse`＝对→错翻转数，所有切字 bench 都设 max 0）。

| bench | 主指标 | 好方向 | 代码里的绝对护栏 |
|---|---|---|---|
| `cut-2d` | `col_exact`（列全对率） | 越大越好 | `flip_worse` max 0、`lost_cols` max 0 |
| `cut-gate` | `any_recall`（坏列检出率） | 越大越好 | `flip_worse` max 0；金标无坏列时无定义（`primary_none_ok`） |
| `cut-gate-cell` | `recall`（评测份坏格检出率） | 越大越好（同看 `false_alarm` 越小越好） | `flip_worse` max 0；评测份里没有坏格时无定义（`primary_none_ok`） |
| `cut-alt-cover` | `cover`（备选覆盖） | 越大越好 | `flip_worse` max 0；主切法没切错的列时无定义 |
| `cut-lattice` | `lines_ok` | 越大越好 | `flip_worse` max 0 |
| `cut-lattice-cover` | `cover` | 越大越好 | `flip_worse` max 0、`cand_mult` max（候选倍数上限 `LATTICE_MAX_MULT`） |
| `cut-2e-frame`、`cut-2e-ink` | `iou90` | 越大越好 | `iou90` min（`IOU_FLOOR` 按 bench 登记的最低门槛）、`flip_worse` max 0 |
| `cut-2b-band` | `erase`（抹笔格数） | **越小越好** | `erase` max 0、`flip_worse` max 0 |
| `cut-lr-frame` | `frame`（字框左右边带界行／版框竖线的格数，1px 也算） | **越小越好** | `cut` max 0、`flip_worse` max 0 |
| `cut-2e-denoise` | `擦净率` | 越大越好 | `切笔格` max 0、`flip_worse` max 0 |
| `cut-2a-perturb` | `keep`（扰动后仍对的好列比例） | 越大越好 | 无绝对护栏（`worse` 是变坏列数，越小越好） |
| `cut-vol` | `clean`（整册无坏列比例，无金标） | 越大越好 | `flip_worse` max 0 |
| `cut-rulers` | `R2`（格线穿字比例，无金标） | **越小越好**（R1 过闸率则越大越好；R3、R4 方向未核） | `flip_worse` max 0 |

- iou 类最低门槛（`BenchSpec.guards`，绝对下限，只挡明显坏了；细的回退看翻转清单）：`cut-2e-frame` iou90 ≥0.6、`cut-2e-ink` iou90 ≥0.8（11-30 各书基线最低：殿本 0.72、史記 0.90）。

| 小步 | Step id | bench id | 负责 | bench（命令或脚本） | 住处 | 主指标 | 护栏（必须为 0／不增） | 测试集（dataset 分片） | 覆盖的书 | 基线报告 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1a 页面预检 | `page_survey`、`invert_detect` | `page-survey`、`page-type`、`unsupported-layout` | CV1 | `guji bench run page-survey --book <书id>`（尺寸判据；旧口径 `python -m open_guji_cv.eval.survey_bench`；页型 `page-type` 11-28 起原生：殿本读 `expected.json` 现跑 `classify_page_type`，史記、全唐文、脈經、汉书 11-30 起读 `page-type/items.jsonl`（dataset #164，130 页，带原图 sha256，不符的页不评）现跑第一大步、量正式闸 `border_detect_gate` 给的页型；版式未支持闸 `unsupported-layout` 只有殿本金标；反色带暂无） | cv `eval/` | 异常页召回、精确率、形态对率 | 正常页判异常（false_alarm）=0 | page-survey（种子，rule 快照，待人核）；page-type（殿本 460 页＋非殿本 130 页） | 殿本、史記、全唐文、脈經（样本尺寸表） | [doc/1-版面/基线报告.md](1-版面/基线报告.md) 第三节 |
| 1b 版框界行 | `border_detect`（`line_detect`、`block_detect`） | `layout`、`bottom-border`、`page-geometry` | CV1 | `guji bench run layout --book <书id>`（按书；下版框 `bottom-border`、版面几何 `page-geometry` 也原生了，金标 11-29 已配准到现行图；四套书分表用 `python -m open_guji_cv.eval.layout_bench --series-report`） | cv `eval/` | 框线、界行误差（>5／10／20px 条数）；列数；页型 | 正文页判成非正文 | layout（79 页）、border-detection | 殿本 47 页、史記 40（原 11＋11-29 用户标的 29 页，专挑 `outer_bar`／`vline_track` 开关前后竖线差大的页，含 2 页表格页 skip，dataset #141；标注页另有约 20 页未标）、全唐文 10、脈經 11 | [doc/1-版面/基线报告.md](1-版面/基线报告.md) |
| 1c 印章 | `seal_detect` | `seal-box` | CV1 | `guji bench run seal-box --book <书id>`（无人核金标报 no_gold；旧口径 `eval.seal_bench`） | cv `eval/` | 印章召回／精确率@IoU、IoU 中位、类别对率 | 印章漏认压字 | seal-box（人核金标，dataset `seal-box/`，README 有来源） | **基线（CV1 11-30，见 ai-team `domain/CV/印章护栏汉书脈經查因-2026-11-30.md`）**：汉书 7/7（金标 15 页＝7 页有印共 7 方＋8 页无印；须钉 cv≥0.10.2＋wenyuange@5，`unified` 开；钉 cv0.9.16＋wenyuange@1 关着只有 3/7，不算退化）。脈經 seal-box **整项移出护栏**（CV0 11-30 定）：召回 0/26 和 extra_seals=2（#18720，dataset 6ccf621）都登记为已知、不追（用户 11-29 定脈經印章不再追）。分母：n=16 页＝6 页有印（mj01:3 一方，mj01:5／mj03:5／mj04:3／mj05:5／mj06:5 各 5 方，共 26 方）＋10 页无印，全是 Sheldon 亲点的页，未点的页不在金标里。多出的 2 个框：结果记录只存合计、不存分页，具体落页未核；本地抽验 mj01:3（有印页）旧路径出一个版框宽大印框，对不上金标小印框，大概率是其中一个；另一个可能是 README 记过的 mj01:1 大印误报，未证实。。**按书门槛（CV0 12-01，dev acd9695 含 #2372 实测，各留一档余量）**：史記改比例 recall≥0.975（80 印金标实测 0.9875＝missed 1）、overreach_rate≤0.3925（31/79＝0.3924，指标取 4 位；实测 0.3797＝79 框压 30；unified 模板框比人核框宽 100–130px 的框口径）；汉书 recall≥0.857（实测 1.0）、overreach_rate≤0.572（实测 0.4286＝7 框压 3）；个数门槛对这两本放开，金标分母变了也可比；换金标判「金标变化·待重标」。**全唐文留在 seal-box**：检出器认不出卷末淡印（生产靠书级 seal overrides 手补卷末空页印，清 overrides 后 0/92 是真漏），登记已知缺陷（改进项「卷末淡印检测」，见 [已知问题](1-版面/已知问题.md)），recall 只记录不设限，修好再标；实门是 extra_seals＝0、overreach_seals＝0。史記、全唐文书级 seal_detect.overrides（人核框）由 bench 现跑自动清空（`seal_run_params`，CV0 11-30 定；不靠交单带 --params），量的是检测器真实能力；旧写法「史記、全唐文清空 overrides 后 1.0」是错的，已删，基线数以上面按书门槛为准 | [doc/1-版面/基线报告.md](1-版面/基线报告.md) 第四节 |
| 2a 拉直 | `column_warp`（现代 `column_crop`、自由版式 `column_trace`） | `cut-2d` | CV2 | `guji bench run cut-2d --book <书>`（经 2d 量；底层 `eval.cut_bench`） | cv `eval/` | 列全对 | 好列改坏（`--against` 对→错翻转） | char-segmentation/cut-bench | 史記、全唐文、殿本、脉经（各 35–40 页）、汉书（30 页 239 列，dataset 1.1.0）；缺朱楓林集 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2b 字带左右边 | `column_band` | `cut-2b-band` | CV2 | `guji bench run cut-2b-band --book <书>`（底层 `eval.cut_ink band`） | cv `eval/` | 字带余量（中位、p10） | 抹墨格 | char-segmentation/band-ink（v0.1，金标由人核格界＋连通域推出）；殿本旧集 text-band、side-rule | 史記、全唐文各 30 列（band-ink）；殿本（旧集） | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2c 列端字 | `column_end` | `cut-2e-frame` | CV2 | `guji bench run cut-2e-frame --book <书>`（底层 `eval.cut_frame`＋cut-frame） | cv `eval/` | IoU@0.9 | 切笔；新带渣 | char-segmentation/cut-frame、frame-end-crop | 史記、全唐文各 60 列；殿本 451 格（frame-end-crop） | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2 列几何、出口闸 | `column_geometry`、`cut_gate` | `cut-gate` | CV2 | `guji bench run cut-gate --book <书>`（底层 `eval.cut_bench gate`） | cv `eval/` | 检出率、误报率（拦 `block`／拦或可疑旗 `suspect`／拦或旗 `any` 三档，按判据分报；`suspect` 不计说明性的 `cut_touching`、`cut_improvable`，12-03 起看报警量以它为准：这两条旗在脉经 695 列、史記 275 列上九成好列都带，带旗列坏列率与全体持平，条数门槛分不开好坏） | | char-segmentation/cut-bench（真值＝2d 列全对） | 史記、全唐文、汉书已量；殿本、脉经可跑未量 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2d 备选覆盖（A 层） | `row_segment` | `cut-alt-cover` | CV2 | `guji bench run cut-alt-cover --book <书>`（底层 `eval.cut_bench.alt_cover`） | cv `eval/` | 覆盖＝主切法错的列里备选含一份列全对切法的比例（目标 ≥0.9）；另报好列带备选数、按来源命中、候选倍数、oracle 列全对。没有错列时主指标为空（`primary_none_ok`） | | char-segmentation/cut-bench（同 `cut-2d`，口径 v2） | 史記 0.032（1/31）、脉经册 1 0.327（17/52），12-01 临时 | — |
| 2d 逐线候选覆盖（A 层） | `row_segment` | `cut-lattice-cover` | CV2 | `guji bench run cut-lattice-cover --book <书> [--arg split=tune\|blind\|all]`（底层 `eval.benches.cut_parts.lattice_cover`） | cv `eval/` | 覆盖＝现役切错的列里每条金标线 ±0.15 字高内都有 `lattice` 候选的列占比（目标 ≥0.9）；另报线级覆盖、候选倍数（护栏 ≤4）、好列倍数。书没开 `row_segment.lattice` 时现算（`source: offline`） | | cut-lattice（同 `cut-lattice`） | 史記 0.938（30/32）、脉经册 1 0.886（31/35）、全唐文 053 1.0（20/20）、殿本 01 0.7（7/10），12-01 临时（split=all） | — |
| 2a 线位扰动体检 | `column_warp`→`row_segment` | `cut-2a-perturb` | CV2 | `guji bench run cut-2a-perturb --book <书>`（heavy；冻结同 `cut-2d`，把 `border_detect` 的界行、上下框线各随机挪几 px 后只重跑切字，逐臂与不扰动那遍比；`--arg arms=v1,v2,hs2`，臂名 v／vs＝界行随机／同向挪、h／hs＝上下框随机／对向挪，后跟像素数；臂名带 `@hold` 的另把不扰动那遍的页级周期记账给 `column_geometry.period_hold`；`--arg seed=`） | cv `eval/benches/cut_perturb.py`（打分同 `cut-2d` 口径 v2，含人钉列） | 保持率 keep＝不扰动时列全对的列在各臂里仍全对的比例；另报对→错、错→对、线动 >5px 的列占比 `moved_rate`、周期变了的页数、两臂以上都变坏的列 `worse_repeat` | 无（体检，不设护栏） | char-segmentation/cut-bench（同 `cut-2d`） | 史記 42 册 270 列（人钉列不计）v1、hs2 两臂共 540 样本，12-01 正式：keep 0.9773、对→错 12、线动 >5px 112、周期变了的页 17；带记账 keep_hold 0.9867、对→错 7、线动 86（离线 310 列含人钉：v1 59→36、v2 85→64、hs2 113→96）；脉经册 1（631 列，仅 v1 臂，12-01 正式）：keep 0.9934、对→错 4、线动 68、周期变了的页 11；带记账 keep_hold 0.9951、对→错 3、线动 54（脉经本来稳，收益小） | — |
| 2 出口闸·格级检测 | `cut_gate`（`foreign_ink`、`cell_quality`） | `cut-gate-cell` | CV2 | `guji bench run cut-gate-cell --book <书>`（不重跑切分：读冻结的「标注时切分结果」＋原图页，直接调 `cut_gate.foreign_flags`／`quality_flags`；参数取这本书的真实配置，A/B 用 `--params '{"cut_gate":{"seam_mask":true,"cell_quality":"cellq_v1"}}'`；原图页 sha 对不上记缺页） | cv `eval/` | 坏格检出率 `recall`（同报好格误报率 `false_alarm`、查准 `precision`、拦截档 `hold`；按来源 `by_tier`、类型 `by_kind`、规则旗 `by_signal`、模型头 `by_head` 分报；主指标只算评测份，训练见过的册在 `by_split.train` 另报） | 对→错翻转（`--against`） | char-segmentation/cut-gate-cells 0.1.0（人点的格＋人钉列挖出的错格与干净格，连标注时的切分结果一起冻结） | 史記（1243 评测格）、全唐文（325）、脉经（9）；汉书、殿本、朱楓林集待补 | 样本是难例挖掘与人钉列，不是整册随机样本：查准只在同一份样本上前后比，整册报警量看 `cut-vol`。旧的两份量法（ai-team `字框怀疑分-2026-11-30/scripts/`、`eval_nopin.py`）留作训练与挖掘工具，不再当登记口径 |
| 2 出口闸·字框质量模型（列级旧口径，12-02 起只作历史） | `cut_gate`（`cell_quality`，缺省关） | （并入 `cut-gate-cell`） | CV2 | — | ai-team | 坏列的召回与查准（真值只用不带人钉的自动切分产物） | 人钉列**不能**当正例 | cut-bench 金标 | 史記 42、全唐文 053、脉经 1 | 12-01 更正（cellq_v1，「一格最大分 ≥0.5」）：史記 42 报 56 对 22（召回 22/39、查准 0.39）、全唐文 053 报 14 对 13（13/26、0.93）、脉经 1 报 50 对 22（22/31、0.44）；规则旗召回 1.00／0.50／0.87、查准 0.18／0.15／0.11；页多数被格模型训练取过干净格，偏乐观。11-30 记的列级判官数字（报 107 对 94 等）作废：正例是人钉列，评测包里已按钉切好。格级留出人标 90 格（大错 22）AUC 0.876 |
| 2d 字间切分 | `row_segment` | `cut-2d` `cut-rulers` `cut-lattice` | CV2 | `guji bench run cut-2d --book <书>`；逐线 `guji bench run cut-lattice --book <书>`（底层 dataset `cut-lattice/score.py`，缺省只量 tune，`--arg split=blind` 只在定稿前跑）；体检 `guji bench run cut-rulers`（R1–R4，无金标） | cv `eval/`；dataset cut-lattice | 列字数全对、列全对、格 F1 | 好列改坏 | char-segmentation/cut-bench（random／hard 分报）、cut-lattice、char-segmentation/book-columns | 殿本、史記、全唐文、脉经、汉书（cut-bench）；缺朱楓林集 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md)（史記、全唐文）；殿本、脉经见 ai-team `A22/cut-bench/基线-2026-11-23.md` |
| 2e 字框左右边带框 | `column_band`、`cell_shrink` | `cut-lr-frame` | CV2 | `guji bench run cut-lr-frame --book <书>`（`eval/benches/cut_lr.py`：按像素量预测框里有没有长竖线列，参数按页宽比例；切笔＝人看过的框里被收掉的非线墨） | cv `eval/` | 带框格数 `frame` | 切笔 `cut` | char-segmentation/cut-lr-frame（0.2.0，Sheldon 12-02 人判 190 格：frame 55、clean 135） | 六书 bench 页 | ai-team domain/CV/A22/左右边框带入-bench与算法原型-2026-12-02.md |
| 2e 字框压缩 | `cell_shrink` | `cut-2e-ink` | CV2 | `guji bench run cut-2e-ink --book <书>`（底层 `eval.cut_frame --junk-tol 6`＋shrink-ink） | cv `eval/` | IoU@0.9 | 字身墨被切（切笔） | char-segmentation/shrink-ink（列中，v0.1）、cut-frame（列端） | 史記、全唐文各约 150 格（列中）＋各 60 列（列端）；殿本老分片 instances 等跑不起 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2e 字格去噪 | `cell_shrink`（`speck_clean`） | `cut-2e-denoise` | CV2 | `guji bench run cut-2e-denoise --book <书>`（只拿冻结字块跑 `speck_clean_mask`，秒级；参数取这册书的真实配置，书没开就不擦；A/B 用 `--params '{"cell_shrink":{"speck_clean":{}}}'`） | cv `eval/` | 擦净率（人认可干净的格里，被测参数把人看过的污点都擦了、没多擦） | 切笔格（人判擦到笔画的格又碰到笔画）=0；新擦未审格单报、进翻转清单看图 | char-segmentation/denoise 1.0.0（五书难例 196 格：Sheldon 人审 49＋CV2 银标 147，dataset #204） | 史記、殿本、汉书、全唐文、朱楓林集（脉经未收） | 11-30 关着发基线（擦净率 0）。开缺省档：史記、全唐文 擦净率 1.0、变坏 0；殿本 1、汉书 3、朱楓林集 1 格切笔 |
| 2 切字整册体检 | 第二步全部小步＋`cut_gate` | `cut-vol` | CV2 | `guji bench run cut-vol --book <书> --vol <册>`（heavy，整册冻结第一步产物、只跑切字；建议 `--job`） | cv `eval/` | 干净列率（闸没拦没旗） | 好列变被旗（`--against`） | 无金标（体检）；另报与产物包现役一致率、R1–R4 | 任何有产物包的书 | — |
| 3a 字形库匹配 | `glyph_match` | `read-3a-advset` `read-3a-damaged` `read-3a-pairs` `read-normalize` `read-3a-e2e` `read-3a-openset` `read-3a-nearform` `read-3a-sim` | CV3 | `guji bench run read-3a-advset／read-3a-damaged／read-3a-pairs／read-normalize --book <书>`（套 `@read-3a`）；要字形库的 `read-3a-e2e`（三书）、`read-3a-nearform`、`read-3a-sim`（只全唐文）也是原生 bench，needs glyph_lib，框架按分片里最常见那册的 glyph_pin 建库（`--vol` 可指定、`--arg db=` 可盖），cost light（执行机实跑 4.5–6 分钟）；`guji eval guard` | cv `eval/benches/read.py`（包 `scripts/eval_*.py`） | same 精度、库外拒识、首位命中、对家误认 | 库外字误认 same；残损误放；nearform 对家误认；`guards/read.yaml` 17 条 | glyph-match/advset-*、damaged-*、nearform-qtw；guards/read.yaml | 殿本、史記、全唐文 | ai-team `A23/识字benchmark-2026-11-23/`（未钉库／模型 sha，缺口） |
| 3b 形近字组 | `glyph_near` | `read-3b-near` | CV3 | `guji bench run read-3b-near --book <书>`（套 `@near`；`scripts/eval_near.py`；冻结 `scripts/build_near_bench.py`） | cv `eval/benches/read.py` | 组内判对率、弃权率、触发量、覆盖率、方法一致率、ECE、每格耗时 | 组内误判（非弃权错判） | glyph-near/bench3b（三书 test＋fit 各一册，钉产物包标签与模型 sha256）；正式金标 char-groups/gold/<组> 标注暂停 | 殿本、史記、全唐文 | dataset `glyph-near/bench3b/baseline.json`；ai-team `CV/CV3/3b-bench-2026-11-28/` |
| （旧）生僻字候选 | `rare_candidates` | `read-rare` `read-rare-firstseen` | CV3 | `guji bench run read-rare／read-rare-firstseen --book <书>`（套 `@read-rare`；老框架套名 `@read-3b` 11-28 改 `@read-rare`，旧名留别名） | cv `eval/benches/read.py` | unseen 前 10（全唐文首次字头格：emb 前 10） | `guards/read.yaml` 4 条 | char-clustering/samples/004–007 的 rare.jsonl | 殿本、史記、全唐文 | |
| 3c 按图候选 | `glyph_candidate` | `read-3c-cands` | CV3 | `guji bench run read-3c-cands --book <书>`（实现 `eval/cands_bench.py`；旧 `guji eval run cands`、`scripts/eval_cands.py` 仍可用） | manager（已登记） | 甲层难格召回@1／10／30／50 | | char-candidates（甲层难格、乙层待审卡） | 殿本、史記、全唐文 | dataset `char-candidates/baseline.json` |
| 3d 其他特征 | `cell_traits` | `read-3d-traits` | CV3 | `guji bench run read-3d-traits --book <书>`（只拿冻结字块图跑 `clustering.cell_traits.score_cell`，不要整页产物） | cv `eval/benches/read.py` | 待审卡人裁是字的格里有键 ≥0.5 的比例（`卡·误报率`）；殿本列端 border 检出／误报、cut 检出（参照口径） | 翻转清单变坏为 0 | 殿本 `char-segmentation/frame-end-crop`（677 块：干净／带框／切笔，人点）；三书 `char-candidates` 乙层人裁非字格（切坏→cut、插图／非字→blank）与是字的格当负例。**单格卡图只看图，cut、blank 量不出（检出 0），要整页产物或人标**，已列进「要用户标的」 | 殿本、史記、全唐文 | 本表下「第三步 L7 基线（11-28）」 |
| 3 识字整册体检 | `glyph_match`、`cell_traits` | `read-3a-vol` `read-3d-vol` | CV3 | `guji bench run read-3a-vol｜read-3d-vol --book <书> --vol <册>`（heavy，整册冻结产物包、沙箱里只重跑这一步；建议 `--job`；`--arg max_pages=N` 冒烟） | cv `eval/benches/read_vol.py` | 3a：same 里与参校字不符的比例（`same·参校不符率`，疑似错上界）；3d：放行格里有键 ≥0.5 的比例（`放行格 亮格率`，误报上界） | 翻转清单变坏为 0（3a：新多出的 same≠参校字格；3d：新亮的格） | 无金标（体检）；参校字取产物包 `align_ref` 坐标对位字，放行取产物包 `seed_admit`；另报三档分布、与产物包现役 3a 一致率、3d 各键每万格与分位数 | 任何有产物包的书 | 本表下「识字整册体检基线（11-30）」 |
| 3 识字实页端到端 | `glyph_match` | `read-3a-page` | CV3 | `guji bench run read-3a-page --book <书> --vol <测试册>`（heavy；冻结产物包切字、只重跑 3a；`--arg cut=rerun` 本机 cv 从切字重跑并带人定切分，`--arg lib=current` 不留出；`--arg pages=…` 冒烟） | cv `eval/benches/read_page.py`，折叠口径 `eval/char_fold.py` | 首位命中（`首位`，严格码位，只算 human＋agree 档、库内有的字） | 翻转清单变坏为 0（首位由对变错的格，键 `册:u<u>`） | dataset `char-segmentation/cut-bench/<短名>/chars.jsonl`（与 cut-2d 同页单；`hold` 档不计分）；缺省 `lib=heldout`＝库里删掉本册刻例；另报 same 覆盖／精度／错格、前五、库外误认 same、框数不对、按切线越界与库内例数分层、文意组折叠参考列 | 史記 42、全唐文 053（11-30）；其余册待补金标 | ai-team `domain/CV/CV3/Q9-实页识字bench-2026-11-30/第一期结果.md` |
| 3 离线 `3-lib-selfcheck` 字形库自检 | `glyph_match`（用库的步；自检本身不是 Step） | `lib-selfcheck` | CV3 | `guji bench run lib-selfcheck --book <书>`（heavy；`--arg refs=<别的书 glyph.db,…>` 加跨书库参照，`--arg det=loo｜vote｜font｜combo`，`--arg seeds=0,1`） | cv `eval/benches/lib_selfcheck.py`、算法与注入 `clustering/lib_selfcheck.py` | `recall`：往库里注入四类已知错（邻格换标、形近字、异体码、半字图，各 0.4%，按本字例数分层），送审数＝注入数时查出的比例；另报各算法、按错类、按本字例数 | 无（先攒基线） | 无金标（注入集，按种子可复现） | 任何有字形库的书 | 本表下「字形库自检基线」 |
| 3e 看图大模型 | `glyph_vis` | `read-3e-vis` | CV3 | `guji bench run read-3e-vis --book <书> [--arg vis_root=<feedback>/vis_glyph --arg models=…]`（3b bench 冻结册上按缺省参数算 3e 触发；**不问模型**，答案缺省读冻结的 `glyph-near/bench3b/vis3e/answers.jsonl`，本机缓存只补冻结里没有的格） | cv `eval/benches/read.py`（`scripts/eval_near.py --vis-rows`） | 触发格（每千格触发、按记号）；最小测试集 50 格的真字在候选里、答对率 | 翻转清单变坏为 0 | `glyph-near/bench3b` test 册里触发了的、有标签的格，按 id 取前 50（人裁优先，其次放行字 silver）；104 格答案已冻进分片 `vis3e/answers.jsonl`（11-28 问一遍，id／img_sha／prompt_sha／候选四样对上才认），改了触发或候选要重问的格报「待问」，离线问法 `llm_queue vis-export／vis-import` | 殿本、史記、全唐文（bench3b 里与缺省可问组相交的只有 men、yh、zy） | 同上 |
| 识字收尾 | `glyph_analyzer` | `read-final` | CV3 | `guji bench run read-final --book <书>`（产线 `merge_cell` 汇总冻结的 3a＋现场 3c；p 那一路过 `scripts/eval_near.py --final-rows`） | cv `eval/benches/read.py` | 未定格（待审卡回放，金标人裁）前 1／3／10；收尾 p 的 ECE（整步口径与组内口径分报） | 翻转清单变坏为 0 | `char-candidates` 乙层（发卡时冻结的 3a 库前 5，无泄漏）＋甲层难格（只 3c）；ECE 用 `glyph-near/bench3b` test 册（silver 标签）。**正式校准表只有殿本宫官，史記、全唐文只有临时表（只排序展示、不放行），定向金标暂停，ECE 只能如实报临时表** | 殿本、史記、全唐文 | 同上 |
| 4a 参照对位 | `align_ref` | `decide` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标（`run` 一键） | cv `eval/decide_bench/` | 错位格数 | 好列被换坏 | decide-bench/small、large（金标按原图框锚定）；**shiji-multi v1**（史記 02／03／18，2,453 格，按 u 锚＋页图 sha，含 GM4 u-only 436 人裁回归；dataset #193，11-30） | 殿本 vol01／vol02／vol04、史記 01–03、18、全唐文 004／005／008、脉经 01 | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 3.5 形近字放行规则（N01） | `near_form_guard` | `near-form-admit` | GM3 | `guji bench run near-form-admit --book <书id>`（cv `eval/benches/near_form_admit.py`） | cv `eval/benches/` | 主规则放错数、放行格数、错率、0 错 95% 上界 | 翻转变坏为 0（无绝对线：殿本、全唐文现有规则都有错） | near-form-guard/<书id>/gold.tsv（人裁 1,905 格；殿本目录名 siku-zongmu） | 殿本、史記、全唐文 | |
| 4b 上下文 | `context_decide`、`context_rank` | `llm-context` `confusable-lm` `context-correction` `context-guard` `decide-4b-ctx` `decide-rank` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标；`guji bench run llm-context｜confusable-lm｜context-correction`（文意三项，殿本 vol01 一册；llm-context 缺省只读裁定缓存，钉 sha256）；候选线脚本；`guji bench run decide-4b-ctx --book <书>`（context_rank 重排与补字，CV3）；`guji bench run decide-rank --book 988g3f0wsu`（context_rank 首选对金标 `b4_rank_top1`，CV4，史記三册，4 路并行≈50 分钟；基线 11-30：top1 79.5%、只看图 76.6%、可救层救回 44.1%、伤害率 3.0%） | cv `eval/decide_bench/` | 前 1／前 3、伤害率 | 伤害率不增 | decide-bench/small、large、context-rank；context-correction、confusable-context、char-candidates | 殿本为主 | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 4c 格况 | `cell_state` | `decide` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标（4c 漏字，现从 evidence 反推；4c 独立产物接上后读 cell-state 金标） | cv `eval/decide_bench/` | 各状态精确率、召回率 | 有字判无字（漏字）为 0 | decide-bench/cell-state（char＋non_char，按书子目录，v0.1.0 起步） | 史記 03、全唐文 004、殿本 vol01（non_char 只有殿本）；缺 seal／occluded／seg_bad 金标，标注暂停（11-28） | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 4d 字组 | `group_decision` | `decide` `decide-groups` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标；**d4 证据一致**：`guji bench run decide --book <书id> --arg d4=compare`（`trace` 只追踪占比）；**decide-groups 缺省只跑组内格最多的 25 页（≈9 分钟，抽样），`--arg pages=all` 全跑（史記、全唐文 2 小时级）**；**字组 benchmark**：`guji bench run decide-groups --book <书id> [--arg set=small｜large｜all]` | cv `eval/decide_bench/`（`d4_evidence.py`、`d4_trace/`、`group_score.py`）、`eval/benches/decide_groups.py` | 判定率；d4 现役对参照逐格一致率、本地现算占比、证据缺失率；组内首选对率、弃权率 | 判定格错字为 0；组内放错字（`decide-groups` 的 `wrong_admit`）为 0；d4 逐格不一致格数 0 | decide-bench/small、large；char-groups/labels/unified.jsonl（现成人裁，**不新增金标**；定向金标扩殿本、史記暂缓：Sheldon 11-28 标注暂停） | d4：殿本、史記 03、全唐文 004、**全唐文 031／046（`--arg set=qtw-new --arg d4=compare`，分片 `d4_3b_config.json` 配 3b 方法；11-30 现役读 3b 148/157、本地现算 9＝3b 没触发，逐格差异 0／56,131，放错字 0）**；字组：殿本（unified 只有殿本册），史記、全唐文无同格式人裁（`no_gold`；它们的字组数据在 glyph-near/bench3b、char-groups/<组>/） | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md)；ai-team `A24/decide-bench/d4证据一致与字组benchmark-基线-2026-11-28.md` |
| 定字收尾 | `char_decide` | `decide` | CV4 | `python -m open_guji_cv.eval.decide_bench.run`（冻结层）、`python -m open_guji_cv.eval.decide_bench.dyn`（动态层）、`python -m open_guji_cv.eval.decide_bench.score`（打分＋`--against` 翻转清单）；`guji bench run decide --arg set=rough`（粗校基准，原 `scripts/eval_rough_bench.py`，旧入口留作别名）| cv `eval/decide_bench/` | 放行率、拦住·首选对率 | 放错字为 0；翻转清单变坏格为 0 | decide-bench small（9,422）／large（11,355）；**`--arg set=qtw-new`＝全唐文新册 031、046（cv 0.9.4）人裁金标 100 格，只跑有金标的页，11-30 起步**；动态层沿用 small＋large；rough-bench（196 页／972 格，只有殿本 vol04–10，`wrong_admit`＝新增错放）；**脉经第 1 册 `decide-bench/maijing` v1.0.0（1,520 格，从 book-human 人裁冻结，dataset #319；decide／decide-gate／decide-groups 对脉经缺省用它，12-02）**；**汉书册02、26＋朱楓林集册1 `decide-bench/new-books-1201` v1（380 格分层难例，非随机，不当错误率：人裁 124＋9 待标、ai 文意 76、银标 171；dataset #245）** | 殿本 vol01／vol02／vol04、史記 01–03、全唐文 004／005／008／**031／046（qtw-new：放错字 0，放行率 0.99，n=100，11-30）**、脉经 01；按书报分 | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 定字 gate | `decide_gate` | `decide-gate` `decide-guards` | CV4 | `python -m open_guji_cv.eval.decide_bench.gate_bench` | cv `eval/decide_bench/` | 检出率、误报率 | fail 数不增 | 事故回归例（gate-cases/shiji-incidents 41 格）；decide-bench 产物盖回；`guards_check --human decide-bench/shiji-multi/v1/human_by_cell.tsv`（史記 02／03／18 人裁被改要 0） | 殿本、史記（guards_check） | ai-team `A24/decide-bench/gate-bench-2026-11-28.md`；**decide-guards**（读现成产物包，事故回归例＋人裁被改＋跨机一致＋页错误，参数 human／u_map／carve_pairs／other，11-29；回归例读 dataset `decide-bench/gate-cases/*.jsonl` 里 `book` 等于本书的行：史記 shiji-incidents、**脉经 1 mj-incidents（11-30，千→干 等 3 格放错字＋8 格放对对照，类别 wrong_admit_*／keep_admit）**；脉经例所在页另固定进 decide／decide-groups 抽样，不再被缺省抽样漏掉）；**全唐文 031／046：11-30 加 `decide-bench/gate-cases/qtw-newvol-human.jsonl`（100 格人裁，wrong_admit_human＝不放成别的字）；基线 cases_bad 0、页错误 0、人裁被改 0（56,131 格）**；**11-30 加按通道放行抽查精度 `qtw-newvol-audit.jsonl`（211 行；`channel_audit`／`audit_*` 指标，送审格单列、放行点错 7 格 known_exception）** |

「bench id」列是 `guji bench run <id>` 的 id（`guji bench list` 同名）；一行可对多个，多行可共用一个（`decide` 同时出 4a／4c／4d／收尾的子步指标）。已登记 deprecated、不进本表的：`column-split`、`crop_margin`、`left_cut`、`page_crop`、`right_cut`、`row_boundaries`；第三步（CV3，11-28 试跑后）`match_triplets`、`match_pairs`、`guard_ceiling`、`db_match`、`db_match_books`、`rare_char`、`zero_shot`、`zero_shot_fusion`、`oov`、`degradation`、`struct_rerank`、`struct_heads`（原因见 `guji bench list`）。`tests/test_bench_framework.py` 守着：凡登记且未 deprecated 的 bench 都要在本列出现。

**定字类 bench 的人裁口径（CV4 2026-12-01，核查见 ai-team `domain/CV/CV4/定字评测人裁污染核查-2026-12-01.md`）**：
- 评测口径层（`decide_bench/eval_block.py`）统一关两处：`use_human_verdicts=false`、`seed_admit.vis_ruling_skip_human=true`（人判裁定不读）；`decide`／`decide-gate`／`decide-groups` 的 metrics 报 `human_leak`（金标格上被评产物走人裁来源的格数，应 0）。
- **`decide-guards` 与 `shiji-multi` 的护栏路径只当护栏、不当精度**：它们读含人裁的现成 main 产物，事故回归例「放行字＝人裁字」在含人裁产物上必然成立；准确率只引 decide 冻结层（关人裁重跑）的数。
- 已知仍不独立：字形库近邻刻例（同批人裁入库的邻格）、cell-state 的 non_char 金标与排除名单同源；12-01 之前人判的裁定记成 actor=model，评测认不出（等 GM2 回填 level）。涉及形近字线（宫官、己已巳、日曰、符号圈）的 3b／定字精度对外注「可能含人裁泄漏」。

## 口径变更

| 日期 | bench | 变更 | 前 → 后 |
|---|---|---|---|
| 2026-12-02 | `decide`、`decide-gate`、`decide-groups`（CV3；CV0 同意） | **异体判定改严格码位**：「放成异体」只认生产异体图（`variants.are_variants`），不再并入 `config/hanzi/core/edges.tsv` 的宽松异体（charcomp:rt 展示用异体、zi:link 等）；这类格记「放错字」，计入 `wrong_admit`，`decide` 另报 `wrong_admit_loose_variant`（其中只靠 edges 的子集）。只改 eval，不进 Step 指纹。起因：脉经定字集 21 格「放成异体」里 4 格（胃/胄、太/大、榖/穀×2）只靠 edges。基线 GM2 在 v0.10.18 后重标 | score_rev：decide 3→4、decide-groups 3→4、decide-gate 4→5 |
| 2026-12-01 | `decide`、`decide-gate`、`decide-groups`（CV4；CV0 定） | **主分只算没被裁定覆盖的金标格**：起跑前按本次读到的裁定库拍快照（`decide_bench/ruling_cover.py`，不做静态排除清单），每个金标格按同格号／同 u／待审格看图判窗口键判 `covered`（人判／model／没覆盖，人判优先；缺快照＝unknown 不剔）；覆盖档在 metrics `by_covered` 单报（格数、人判／model、覆盖档 outcome、覆盖档放错字），覆盖格带 `cmp_skip` 不进翻转护栏。`human_leak` 仍按人判来源计、不分档。score.py 加 `--cover 工作区id=快照`。**不可与旧口径的数直比**，下一版按新口径重标基线 | 主分格数少 GM2 T1 对账的覆盖格（small 39／large 75／qtw-new 37／shiji-multi 14，当时静态数）；qtw-new 的人判覆盖 5 格（`wang-sheldon-20261127` 回填 level 后更多） |
| 2026-11-29 | `cut-2d` | 列全对口径 v2（CV0 定，`metrics.scoring`）：格只比 y（左右重叠过半、整格／半格同类才配对，上下 IoU ≥0.75），x 偏差单报 `x_iou_mean`、不进主指标与护栏；雙行小注半宽格上下沿 ≤0.25×本列中位字高也算对；冻结金标不动；旧口径留作 `col_exact_strict`；`cut-gate` 真值仍按旧口径。四书基线重发、旧基线作废 | 有 torch 新基线（旧口径）：史記 42 0.8903（0.8774）、全唐文 053 0.891（0.891）、殿本 vol01 0.967（0.958）、脉经 1 0.8833（0.8833）、汉书 26／02 0.9957（0.9957）；旧 cut-2d 结果已 void |
| 2026-12-01 | `read-3b-near` | 刻例库方法（`book_knn:*`、`near_knn:_guard`）只当护栏（CV0 定：库含 test 册与已放行格、不记来源，结构性泄漏）：`准确率`／`判对`／`判出` 不再算它们，`组内误判` 照数；新报 `只当护栏的方法`、`test_in_lib`（字块图原样在库里的格数，下限）。见 `doc/3-识字/3b整体benchmark.md` | 准确率含刻例库方法 → 不含 |
| 2026-11-29 | `read-3b-near` | near_knn（`_guard` 伪组）判字口径缺省由 `vote` 改为 `settle`（CV0 定；cv #2161 引入参数、本次改缺省）。`vote`＝3a 各字近邻票份额最高的字、不弃权，但 near_knn 在 3b 只出量，产线第四步会过门槛后才判；`settle`＝照第四步拿 3a 前两字调 `near_knn_settle`，skip 字组弃权。旧口径用 `--params '{"near_knn_pick":"vote"}'`。三书基线已重发 | 全唐文 046：组内误判 308／4123、判出准确率 92.16% → 18、98.98%（near_knn:_guard 判出 3148 错 297 → 判出 985 错 7）；史記 05：0（388 判出，100%）不变；殿本 vol04：1（143 判出，99.30%）不变（两书没挂 near_knn） |
| 2026-11-30 | `read-3a-e2e` `read-3a-advset` `read-3a-damaged` `read-3a-nearform` `read-3a-sim` `read-3c-cands` `read-3d-traits` `read-3e-vis` `read-final` | 按书的真实配置跑（CV0 定，见下「按书配置」一节）：算法参数从书层＋册层配置解析（`eval/book_cfg.py`），不再在 bench 里写死 | e2e：写死 knn_k=10、不限额、不带 sim_model、不套 stages、共识只按 cov／分差／人裁数手算 → 这本书的 glyph_match 全套参数，判决走产线 `glyph_rules.decide`＋`stages`；advset／damaged／nearform／sim：按书写死模型表（全唐文 glyph_sim_qtw，殿本史記覆盖分）→ 读书配置 `glyph_match.sim_model`（全唐文现役 qtw_v2、史記 glyph_sim_shiji）。**旧基线不可比，要重出** |

## 按书配置（CV0，2026-11-30）

**用字形库的读字 bench 记库号与 sha**（CV0 2026-12-01）：`read-3a-e2e`、`read-3a-openset`、`read-3a-nearform`、`read-3a-sim`、`lib-selfcheck` 在结果 `env.glyph_lib` 记 `{pin, sha, file, src[, by_vol]}`：`pin`＝库号 N（g<N>；`null`＝没钉、用现行 `glyph.db`，或 `--arg db=` 盖的），`sha`＝库文件 sha256 前 16 位，`src`＝`res`（manager 在 `res["glyph_lib"]={pin, db[, by_vol]}` 传的，manager #1514）／`env.glyph_pin`（老 manager：按 `env.glyph_pin` 在工作区找）／`arg`／`GUJI_GLYPH_DB`。基线注记里的库号以它为准。

**bench 一律按书的真实配置跑**：算法参数（门槛、k、模型、开关）读书层和册层配置，不在脚本里写死。入口 `open_guji_cv/eval/book_cfg.py`：`ctx_kv(ctx, "<step>")` 给这本书该 Step 显式写出来的参数（解析与 `guji pipeline` 同一份），bench 只填资源（字形库路径、输出目录）。登记项 `needs` 要带 `config`；结果里记 `config_src`（`book:<书>/<册>`／`step-default`／`arg:…`）。缺省取这次跑的第一册的配置，`--arg cfg_vol=<册>` 点名。A/B 的运行覆盖叠在书配置之上。

确实不按书配置量的，在这里登记理由：

| bench | 不按书配置的地方 | 理由 |
|---|---|---|
| `read-3b-near` | 组与方法用 `glyph-near/bench3b/bench.json` 里冻结的表，不读书的 `glyph_near` | 量的是「方法」本身（准入用）：三书里只有殿本开了 gong 一组，按书配置跑史記、全唐文没有样本。`read-3e-vis`、`read-final` 的 3b 那一路沿用同一份冻结表 |
| `read-3a-pairs` | 操作点在脚本里扫（`--cov-high`、`MISS_WMAX`） | 量判据曲线、挑操作点，不是量某本书的现役门槛 |
| `read-normalize` | 归一化 golden，无算法参数 | 回归门 |
| `read-3d-traits` | 判「亮」的 0.5 | 是量法（原始分 0.5≈现行门槛），不是书参数；`residue_touch` 读书配置 |
| `read-3c-cands` | `extra_min_sim`、`sim_mode` | 4b 补字的量法旋钮，产线没有对应的 Step 参数；`topk`／`fam_*`／`w` 读书配置 |
| `read-rare` `read-rare-firstseen` | `--k 10` | 旧步，量法 |
| `read-3a-vol` `read-3d-vol` | — | 本来就走 `guji-cv pipeline`，读沙箱里冻结的书配置 |
| `read-3a-page` | 字形库缺省删掉本册刻例（`lib=heldout`；`v2:`／`v1:`／裸键、册旧名都删，借来的别书刻例不动） | 测试册不能拿自己的刻例认自己；`lib=current` 即现役库。其余走 `guji-cv pipeline`，读沙箱里冻结的书配置 |

## 第三步 L7 基线（CV3，2026-11-28）

cv `cv3/l7-read` 分支在云端会话直接调 `bench.execute` 跑（中心库数据是 11-25 那份；manager 不经手，不涉 #1288 人裁泄漏），用时单书 3 秒～约 4 分钟。

| bench | 指标 | 殿本 | 史記 | 全唐文 |
|---|---|---|---|---|
| `read-final` | 未定格 n／前 1／前 3／前 10 | 905／35.7／71.3／90.2 | 81／45.7／59.3／75.3 | 773／73.2／91.6／97.4 |
| | 对照：只看 3a 库前 5 的前 1／前 5 | 34.0／69.0 | 45.7／63.0 | 51.2／66.9 |
| | 收尾正式 p：覆盖格、ECE 整步／组内 | 80，0.032／0.013（宫官正式表） | 0（无正式表） | 0（无正式表） |
| | 临时表 p_tmp：覆盖格、ECE 整步／组内 | 0 | 494，0.209／0.002 | 978，0.372／0.016 |
| `read-3d-traits` | 卡·误报率（人裁是字、有键 ≥0.5） | 1.44（905 格） | 8.64（81） | 0（773） |
| | 卡·cut／blank 检出 | 0／0（48／144 格） | 0（9） | 0／0（33／4） |
| | 殿本列端 border 检出／误报，cut 检出／误报（参照） | 75.6／6.4，65.1／2.4（677 块） | — | — |
| `read-3e-vis` | 触发格（每千格）、按记号 | 396（11.5），near_abstain 379、a_margin 115 | 4（0.2） | 179（6.0），near_abstain 170、a_margin 56 |
| | 最小测试集 n（人裁）、真字在候选里 | 50（35），64.0 | 4（0），100 | 50（0），98.0 |
| | 答对率（11-28 在线问一遍，claude-opus-5-5 low，答案在本机看图缓存）；其中高置信答对 | 36.0；16／27 | 75.0；3／3 | 80.0；24／24 |

读法：
- **整步 ECE 比组内大得多**：3b 的校准表只在组内两三个字之间归一，真字在组外（史記 81 格「兵」触发 zy、临时表给「矣」0.99）时照样给高 p。
  所以收尾的 p 只在真字落在组内时可信；第四步拿 p 放行前要另有「真字在组内」的把握（现在第四步只认正式表，临时表不放行）。
- 未定格前 1 大于「只看 3a」的格：卡上没冻结 3a 库前 5 的格，收尾的首位来自 3c。
- 3d 在单格卡图上只看图，cut（要切线穿墨、同字参照）、blank（要 3a 置信与页上墨量）都亮不起来，这一路只能量误报；检出要整页产物上跑或人标。
- 3e 殿本最小测试集里真字在候选里只有 64%（men 组的格真字多在组外）。11-28 Sheldon 同意在线问一遍这 104 格：真字不在候选的 18 格，模型一格也没答「其他」，全挑了个候选，其中 11 格还是高置信；真字在候选里的 32 格答对 18。全唐文在候选里的 49 格答对 40，高置信 24 格全对。men 组候选有 30 来个字，偏多。答案已冻进 dataset（#129），缺省就读，不用再给 vis_root；三书重算 104 格全来自冻结、答对率不变。

## 统一接口（CV0，2026-11-28 起）

各 bench 收进一个登记表 `open_guji_cv/eval/bench.py`（`BenchSpec`／`BenchCtx`／`BenchResult`），实现放 `eval/benches/<名>.py`；命令走 guji-manager `guji bench list|fetch|run|ab|guard|show`，资源由 manager 按书备齐。结果目录 `bench-results/<bench>/<书>/<时间>/`（`result.json` schema 1、`items.jsonl`、`report.md`），status 只有 ok／regressed／skipped／no_gold，跑崩记 failed。已接：`cut-2d`（2d 行、CV2）、`decide`（定字收尾行、CV4）、`read-3c-cands`（3c 行）、`decide-4b-ctx`（4b 行 context_rank，CV3）；其余各行由负责线 P1 接，接完把 bench id 写进本表「bench id」列。分派与接入验收见 ai-team `domain/CV/规范/bench统一接口-2026-11-28.md`。

## 第四步脚本说明（CV4，2026-11-28）

`open_guji_cv/eval/decide_bench/` 的四个脚本都是命令行入口，`python -m open_guji_cv.eval.decide_bench.<名> --help` 看参数；金标在 open-guji-dataset `decide-bench/`。

- **主指标**：`wrong_admit`（放错字，**必须为 0**）、`variant_admit`、`admit_rate`、`review_top1_ok`；`score` 另按书出 4a／4b／4c／4d 子步指标和每格「错因位置」。4c 格况另报 `c4_state_char_recall`／`c4_state_nonchar_recall`／`c4_state_nonchar_precision`（本次 `cell_state` 产物对 decide-bench/cell-state 金标；char 之外的状态都算判无字；金标 non_char 多是人标 not_text／排除名单，算法本就不判，召回低属正常，要看的是 char 召回和 `c4_state_missed_char_ids`）。另报 `b4_lm_ran_rate`／`b4_lm_missing_cells`（context_rank 填空模型的覆盖率，只作信息）：`b4_context_precision` 读 context_decide（n-gram＋裁定缓存），与 SIKU-BERT 无关；模型本身用 `decide-rank`（`b4_rank_top1`／`b4_rank_harm`／`b4_rank_top1_fixable`，金标 dataset `decide-bench/context-rank`，史記，2026-11-30 起）量。
- **按书报分**：所有输出按书分行（册号跨书重名时用 `工作区id/册`）。
- **翻转清单**：`score --against <上次结果>` 出好转／变坏／其它；`run --params` 出 B 对 A 的翻转。变坏格数 0 才自合。
- **干净环境**：`run` 要备好工作区（册配置、书仓 `code/`、模型、钉版字形库、原图），见 dataset `decide-bench/README.md`；`score`、`gate_bench` 只读产物目录。`tests/test_decide_bench_eval.py` 守脚本能起、cell-state 构建可重复。
- **cell-state 分片**：`build_cell_state` 从 small 与 instances 已有人裁生成，不新增标注。

## 字形库自检基线（lib-selfcheck，2026-12-01 CV3）

注入四类各 0.4%（按本字例数分层），两粒种子取平均，送审数＝注入数时查出的比例。参照库＝另两本书加汉书；带字体模板。种子间极差不到 1 个点。
主算法 `pair`（12-01 加）＝`combo` 加「同组字的字体模板差」；按错类、按本字例数两组列是 `pair` 的。

| 书 | 刻例 | 注入 | pair | combo | loo | vote | font | 邻格换标 | 形近字 | 异体码 | 半字图 | 本字 1 例 | 2 例 | 3–9 例 | 10+ 例 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 史記 988g3f0wsu | 69,384 | 1,109 | 0.832 | 0.776 | 0.672 | 0.655 | 0.764 | 0.995 | 0.830 | 0.574 | 0.930 | 0.796 | 0.726 | 0.774 | 0.896 |
| 全唐文 995ejelvk0 | 76,223 | 1,216 | 0.859 | 0.791 | 0.710 | 0.689 | 0.749 | 1.000 | 0.865 | 0.630 | 0.941 | 0.832 | 0.770 | 0.887 | 0.869 |
| 殿本 siku-zongmu | 51,753 | 829 | 0.761 | 0.729 | 0.626 | 0.567 | 0.663 | 0.990 | 0.816 | 0.432 | 0.804 | 0.667 | 0.612 | 0.759 | 0.869 |

库是 11-28 拉的各书现行库（未钉 g 版）；殿本本机副本是册改名前的。向量第一次要现嵌（每库约 13 分钟），之后读缓存，三四分钟一本。
注入用的同组字取自 `config/near_groups/v2.json`，表变了注入集跟着变（11-30 首版基线 combo 史記 0.779／全唐文 0.803／殿本 0.726，与本表差在这里）。
