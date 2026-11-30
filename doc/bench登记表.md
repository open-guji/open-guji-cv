# benchmark 登记表

每个小步一行，标准见 [验收标准.md](验收标准.md) S11、S12、B4。各线负责填自己的行、改了就更新；「住处」不是 cv `eval/` 或 manager 评测器的，算待搬（S11）。
2026-11-28 CV0 按审查时的现状起表，空格＝没有。2 切字各行 11-28 由 CV2 更新（脚本搬进 cv `eval/`，用法见 [2-切字/README.md](2-切字/README.md)「benchmark」）；同日接进统一接口 `guji bench`（cv `eval/benches/cut*.py`），史記跑通、数与基线逐项相同。旧切分集里跑不起的 page_crop、crop_margin、left_cut、right_cut、row_boundaries 与 border-detection/column-split 登记 deprecated（`eval/benches/cut_legacy.py`）。

**切字 bench 要装 torch**（2026-11-29 CV2）：`row_segment` 的切点裁判（`cut_judge=unet`）没 torch 会悄悄退回旧规则。11-28 发的切字基线是在没装 torch 的会话里跑的（当时 bench 带 `--allow-missing-deps`），比生产低（史記 cut-2d 列全对 0.819，装了 torch 0.877），作废重发；起切字 bench 不再放行缺依赖，缺 torch 直接报 failed。

| 小步 | Step id | bench id | 负责 | bench（命令或脚本） | 住处 | 主指标 | 护栏（必须为 0／不增） | 测试集（dataset 分片） | 覆盖的书 | 基线报告 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1a 页面预检 | `page_survey`、`invert_detect` | `page-survey`、`page-type`、`unsupported-layout` | CV1 | `guji bench run page-survey --book <书id>`（尺寸判据；旧口径 `python -m open_guji_cv.eval.survey_bench`；页型 `page-type`、版式未支持闸 `unsupported-layout` 11-28 起原生，只有殿本金标；反色带暂无） | cv `eval/` | 异常页召回、精确率、形态对率 | 正常页判异常（false_alarm）=0 | page-survey（种子，rule 快照，待人核）；page-type | 殿本、史記、全唐文、脈經（样本尺寸表） | [doc/1-版面/基线报告.md](1-版面/基线报告.md) 第三节 |
| 1b 版框界行 | `border_detect`（`line_detect`、`block_detect`） | `layout`、`bottom-border`、`page-geometry` | CV1 | `guji bench run layout --book <书id>`（按书；下版框 `bottom-border`、版面几何 `page-geometry` 也原生了，金标 11-29 已配准到现行图；四套书分表用 `python -m open_guji_cv.eval.layout_bench --series-report`） | cv `eval/` | 框线、界行误差（>5／10／20px 条数）；列数；页型 | 正文页判成非正文 | layout（79 页）、border-detection | 殿本 47 页、史記 40（原 11＋11-29 用户标的 29 页，专挑 `outer_bar`／`vline_track` 开关前后竖线差大的页，含 2 页表格页 skip，dataset #141；标注页另有约 20 页未标）、全唐文 10、脈經 11 | [doc/1-版面/基线报告.md](1-版面/基线报告.md) |
| 1c 印章 | `seal_detect` | `seal-box` | CV1 | `guji bench run seal-box --book <书id>`（无人核金标报 no_gold；旧口径 `eval.seal_bench`） | cv `eval/` | 印章召回／精确率@IoU、IoU 中位、类别对率 | 印章漏认压字 | seal-box（种子，全是待核底稿，缺人标框） | 殿本 vol01:1、脈經 mj01:3 两页底稿；史記、全唐文无 | [doc/1-版面/基线报告.md](1-版面/基线报告.md) 第四节 |
| 2a 拉直 | `column_warp`（现代 `column_crop`、自由版式 `column_trace`） | `cut-2d` | CV2 | `guji bench run cut-2d --book <书>`（经 2d 量；底层 `eval.cut_bench`） | cv `eval/` | 列全对 | 好列改坏（`--against` 对→错翻转） | char-segmentation/cut-bench | 史記、全唐文、殿本、脉经（各 35–40 页）、汉书（30 页 239 列，dataset 1.1.0）；缺朱楓林集 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2b 字带左右边 | `column_band` | `cut-2b-band` | CV2 | `guji bench run cut-2b-band --book <书>`（底层 `eval.cut_ink band`） | cv `eval/` | 字带余量（中位、p10） | 抹墨格 | char-segmentation/band-ink（v0.1，金标由人核格界＋连通域推出）；殿本旧集 text-band、side-rule | 史記、全唐文各 30 列（band-ink）；殿本（旧集） | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2c 列端字 | `column_end` | `cut-2e-frame` | CV2 | `guji bench run cut-2e-frame --book <书>`（底层 `eval.cut_frame`＋cut-frame） | cv `eval/` | IoU@0.9 | 切笔；新带渣 | char-segmentation/cut-frame、frame-end-crop | 史記、全唐文各 60 列；殿本 451 格（frame-end-crop） | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2 列几何、出口闸 | `column_geometry`、`cut_gate` | `cut-gate` | CV2 | `guji bench run cut-gate --book <书>`（底层 `eval.cut_bench gate`） | cv `eval/` | 检出率、误报率（拦／拦或旗两档，按判据分报） | | char-segmentation/cut-bench（真值＝2d 列全对） | 史記、全唐文、汉书已量；殿本、脉经可跑未量 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2d 字间切分 | `row_segment` | `cut-2d` `cut-rulers` `cut-lattice` | CV2 | `guji bench run cut-2d --book <书>`；逐线 `guji bench run cut-lattice --book <书>`（底层 dataset `cut-lattice/score.py`，缺省只量 tune，`--arg split=blind` 只在定稿前跑）；体检 `guji bench run cut-rulers`（R1–R4，无金标） | cv `eval/`；dataset cut-lattice | 列字数全对、列全对、格 F1 | 好列改坏 | char-segmentation/cut-bench（random／hard 分报）、cut-lattice、char-segmentation/book-columns | 殿本、史記、全唐文、脉经、汉书（cut-bench）；缺朱楓林集 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md)（史記、全唐文）；殿本、脉经见 ai-team `A22/cut-bench/基线-2026-11-23.md` |
| 2e 字框压缩 | `cell_shrink` | `cut-2e-ink` | CV2 | `guji bench run cut-2e-ink --book <书>`（底层 `eval.cut_frame --junk-tol 6`＋shrink-ink） | cv `eval/` | IoU@0.9 | 字身墨被切（切笔） | char-segmentation/shrink-ink（列中，v0.1）、cut-frame（列端） | 史記、全唐文各约 150 格（列中）＋各 60 列（列端）；殿本老分片 instances 等跑不起 | [2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md) |
| 2 切字整册体检 | 第二步全部小步＋`cut_gate` | `cut-vol` | CV2 | `guji bench run cut-vol --book <书> --vol <册>`（heavy，整册冻结第一步产物、只跑切字；建议 `--job`） | cv `eval/` | 干净列率（闸没拦没旗） | 好列变被旗（`--against`） | 无金标（体检）；另报与产物包现役一致率、R1–R4 | 任何有产物包的书 | — |
| 3a 字形库匹配 | `glyph_match` | `read-3a-advset` `read-3a-damaged` `read-3a-pairs` `read-normalize` `read-3a-e2e` `read-3a-nearform` `read-3a-sim` | CV3 | `guji bench run read-3a-advset／read-3a-damaged／read-3a-pairs／read-normalize --book <书>`（套 `@read-3a`）；要字形库的 `read-3a-e2e`（三书）、`read-3a-nearform`、`read-3a-sim`（只全唐文）也是原生 bench，needs glyph_lib，框架按分片里最常见那册的 glyph_pin 建库（`--vol` 可指定、`--arg db=` 可盖），cost light（执行机实跑 4.5–6 分钟）；`guji eval guard` | cv `eval/benches/read.py`（包 `scripts/eval_*.py`） | same 精度、库外拒识、首位命中、对家误认 | 库外字误认 same；残损误放；nearform 对家误认；`guards/read.yaml` 17 条 | glyph-match/advset-*、damaged-*、nearform-qtw；guards/read.yaml | 殿本、史記、全唐文 | ai-team `A23/识字benchmark-2026-11-23/`（未钉库／模型 sha，缺口） |
| 3b 形近字组 | `glyph_near` | `read-3b-near` | CV3 | `guji bench run read-3b-near --book <书>`（套 `@near`；`scripts/eval_near.py`；冻结 `scripts/build_near_bench.py`） | cv `eval/benches/read.py` | 组内判对率、弃权率、触发量、覆盖率、方法一致率、ECE、每格耗时 | 组内误判（非弃权错判） | glyph-near/bench3b（三书 test＋fit 各一册，钉产物包标签与模型 sha256）；正式金标 char-groups/gold/<组> 标注暂停 | 殿本、史記、全唐文 | dataset `glyph-near/bench3b/baseline.json`；ai-team `CV/CV3/3b-bench-2026-11-28/` |
| （旧）生僻字候选 | `rare_candidates` | `read-rare` `read-rare-firstseen` | CV3 | `guji bench run read-rare／read-rare-firstseen --book <书>`（套 `@read-rare`；老框架套名 `@read-3b` 11-28 改 `@read-rare`，旧名留别名） | cv `eval/benches/read.py` | unseen 前 10（全唐文首次字头格：emb 前 10） | `guards/read.yaml` 4 条 | char-clustering/samples/004–007 的 rare.jsonl | 殿本、史記、全唐文 | |
| 3c 按图候选 | `glyph_candidate` | `read-3c-cands` | CV3 | `guji bench run read-3c-cands --book <书>`（实现 `eval/cands_bench.py`；旧 `guji eval run cands`、`scripts/eval_cands.py` 仍可用） | manager（已登记） | 甲层难格召回@1／10／30／50 | | char-candidates（甲层难格、乙层待审卡） | 殿本、史記、全唐文 | dataset `char-candidates/baseline.json` |
| 3d 其他特征 | `cell_traits` | `read-3d-traits` | CV3 | `guji bench run read-3d-traits --book <书>`（只拿冻结字块图跑 `clustering.cell_traits.score_cell`，不要整页产物） | cv `eval/benches/read.py` | 待审卡人裁是字的格里有键 ≥0.5 的比例（`卡·误报率`）；殿本列端 border 检出／误报、cut 检出（参照口径） | 翻转清单变坏为 0 | 殿本 `char-segmentation/frame-end-crop`（677 块：干净／带框／切笔，人点）；三书 `char-candidates` 乙层人裁非字格（切坏→cut、插图／非字→blank）与是字的格当负例。**单格卡图只看图，cut、blank 量不出（检出 0），要整页产物或人标**，已列进「要用户标的」 | 殿本、史記、全唐文 | 本表下「第三步 L7 基线（11-28）」 |
| 3 识字整册体检 | `glyph_match`、`cell_traits` | `read-3a-vol` `read-3d-vol` | CV3 | `guji bench run read-3a-vol｜read-3d-vol --book <书> --vol <册>`（heavy，整册冻结产物包、沙箱里只重跑这一步；建议 `--job`；`--arg max_pages=N` 冒烟） | cv `eval/benches/read_vol.py` | 3a：same 里与参校字不符的比例（`same·参校不符率`，疑似错上界）；3d：放行格里有键 ≥0.5 的比例（`放行格 亮格率`，误报上界） | 翻转清单变坏为 0（3a：新多出的 same≠参校字格；3d：新亮的格） | 无金标（体检）；参校字取产物包 `align_ref` 坐标对位字，放行取产物包 `seed_admit`；另报三档分布、与产物包现役 3a 一致率、3d 各键每万格与分位数 | 任何有产物包的书 | 本表下「识字整册体检基线（11-30）」 |
| 3e 看图大模型 | `glyph_vis` | `read-3e-vis` | CV3 | `guji bench run read-3e-vis --book <书> [--arg vis_root=<feedback>/vis_glyph --arg models=…]`（3b bench 冻结册上按缺省参数算 3e 触发；**不问模型**，答案缺省读冻结的 `glyph-near/bench3b/vis3e/answers.jsonl`，本机缓存只补冻结里没有的格） | cv `eval/benches/read.py`（`scripts/eval_near.py --vis-rows`） | 触发格（每千格触发、按记号）；最小测试集 50 格的真字在候选里、答对率 | 翻转清单变坏为 0 | `glyph-near/bench3b` test 册里触发了的、有标签的格，按 id 取前 50（人裁优先，其次放行字 silver）；104 格答案已冻进分片 `vis3e/answers.jsonl`（11-28 问一遍，id／img_sha／prompt_sha／候选四样对上才认），改了触发或候选要重问的格报「待问」，离线问法 `llm_queue vis-export／vis-import` | 殿本、史記、全唐文（bench3b 里与缺省可问组相交的只有 men、yh、zy） | 同上 |
| 识字收尾 | `glyph_analyzer` | `read-final` | CV3 | `guji bench run read-final --book <书>`（产线 `merge_cell` 汇总冻结的 3a＋现场 3c；p 那一路过 `scripts/eval_near.py --final-rows`） | cv `eval/benches/read.py` | 未定格（待审卡回放，金标人裁）前 1／3／10；收尾 p 的 ECE（整步口径与组内口径分报） | 翻转清单变坏为 0 | `char-candidates` 乙层（发卡时冻结的 3a 库前 5，无泄漏）＋甲层难格（只 3c）；ECE 用 `glyph-near/bench3b` test 册（silver 标签）。**正式校准表只有殿本宫官，史記、全唐文只有临时表（只排序展示、不放行），定向金标暂停，ECE 只能如实报临时表** | 殿本、史記、全唐文 | 同上 |
| 4a 参照对位 | `align_ref` | `decide` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标（`run` 一键） | cv `eval/decide_bench/` | 错位格数 | 好列被换坏 | decide-bench/small、large（金标按原图框锚定） | 殿本 vol01／vol02／vol04、史記 01–03、全唐文 004／005／008、脉经 01 | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 3.5 形近字放行规则（N01） | `near_form_guard` | `near-form-admit` | GM3 | `guji bench run near-form-admit --book <书id>`（cv `eval/benches/near_form_admit.py`） | cv `eval/benches/` | 主规则放错数、放行格数、错率、0 错 95% 上界 | 翻转变坏为 0（无绝对线：殿本、全唐文现有规则都有错） | near-form-guard/<书id>/gold.tsv（人裁 1,905 格；殿本目录名 siku-zongmu） | 殿本、史記、全唐文 | |
| 4b 上下文 | `context_decide`、`context_rank` | `llm-context` `confusable-lm` `context-correction` `context-guard` `decide-4b-ctx` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标；`guji bench run llm-context｜confusable-lm｜context-correction`（文意三项，殿本 vol01 一册；llm-context 缺省只读裁定缓存，钉 sha256）；候选线脚本；`guji bench run decide-4b-ctx --book <书>`（context_rank 重排与补字，CV3） | cv `eval/decide_bench/` | 前 1／前 3、伤害率 | 伤害率不增 | decide-bench/small、large；context-correction、confusable-context、char-candidates | 殿本为主 | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 4c 格况 | `cell_state` | `decide` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标（4c 漏字，现从 evidence 反推；4c 独立产物接上后读 cell-state 金标） | cv `eval/decide_bench/` | 各状态精确率、召回率 | 有字判无字（漏字）为 0 | decide-bench/cell-state（char＋non_char，按书子目录，v0.1.0 起步） | 史記 03、全唐文 004、殿本 vol01（non_char 只有殿本）；缺 seal／occluded／seg_bad 金标，标注暂停（11-28） | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 4d 字组 | `group_decision` | `decide` `decide-groups` | CV4 | `python -m open_guji_cv.eval.decide_bench.score` 子步指标；**d4 证据一致**：`guji bench run decide --book <书id> --arg d4=compare`（`trace` 只追踪占比）；**decide-groups 缺省只跑组内格最多的 25 页（≈9 分钟，抽样），`--arg pages=all` 全跑（史記、全唐文 2 小时级）**；**字组 benchmark**：`guji bench run decide-groups --book <书id> [--arg set=small｜large｜all]` | cv `eval/decide_bench/`（`d4_evidence.py`、`d4_trace/`、`group_score.py`）、`eval/benches/decide_groups.py` | 判定率；d4 现役对参照逐格一致率、本地现算占比、证据缺失率；组内首选对率、弃权率 | 判定格错字为 0；组内放错字（`decide-groups` 的 `wrong_admit`）为 0；d4 逐格不一致格数 0 | decide-bench/small、large；char-groups/labels/unified.jsonl（现成人裁，**不新增金标**；定向金标扩殿本、史記暂缓：Sheldon 11-28 标注暂停） | d4：殿本；字组：殿本（unified 只有殿本册），史記、全唐文无同格式人裁（`no_gold`；它们的字组数据在 glyph-near/bench3b、char-groups/<组>/） | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md)；ai-team `A24/decide-bench/d4证据一致与字组benchmark-基线-2026-11-28.md` |
| 定字收尾 | `char_decide` | `decide` | CV4 | `python -m open_guji_cv.eval.decide_bench.run`（冻结层）、`python -m open_guji_cv.eval.decide_bench.dyn`（动态层）、`python -m open_guji_cv.eval.decide_bench.score`（打分＋`--against` 翻转清单）；`guji bench run decide --arg set=rough`（粗校基准，原 `scripts/eval_rough_bench.py`，旧入口留作别名）| cv `eval/decide_bench/` | 放行率、拦住·首选对率 | 放错字为 0；翻转清单变坏格为 0 | decide-bench small（9,422）／large（11,355）；动态层沿用二者；rough-bench（196 页／972 格，只有殿本 vol04–10，`wrong_admit`＝新增错放） | 殿本 vol01／vol02／vol04、史記 01–03、全唐文 004／005／008、脉经 01；按书报分 | [4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md) |
| 定字 gate | `decide_gate` | `decide-gate` `decide-guards` | CV4 | `python -m open_guji_cv.eval.decide_bench.gate_bench` | cv `eval/decide_bench/` | 检出率、误报率 | fail 数不增 | 事故回归例；decide-bench 产物盖回 | 殿本 | ai-team `A24/decide-bench/gate-bench-2026-11-28.md`；**decide-guards**（读现成产物包，史記事故回归例＋人裁被改＋跨机一致＋页错误，参数 human／u_map／carve_pairs／other，11-29）|

「bench id」列是 `guji bench run <id>` 的 id（`guji bench list` 同名）；一行可对多个，多行可共用一个（`decide` 同时出 4a／4c／4d／收尾的子步指标）。已登记 deprecated、不进本表的：`column-split`、`crop_margin`、`left_cut`、`page_crop`、`right_cut`、`row_boundaries`；第三步（CV3，11-28 试跑后）`match_triplets`、`match_pairs`、`guard_ceiling`、`db_match`、`db_match_books`、`rare_char`、`zero_shot`、`zero_shot_fusion`、`oov`、`degradation`、`struct_rerank`、`struct_heads`（原因见 `guji bench list`）。`tests/test_bench_framework.py` 守着：凡登记且未 deprecated 的 bench 都要在本列出现。

## 口径变更

| 日期 | bench | 变更 | 前 → 后 |
|---|---|---|---|
| 2026-11-29 | `cut-2d` | 列全对口径 v2（CV0 定，`metrics.scoring`）：格只比 y（左右重叠过半、整格／半格同类才配对，上下 IoU ≥0.75），x 偏差单报 `x_iou_mean`、不进主指标与护栏；雙行小注半宽格上下沿 ≤0.25×本列中位字高也算对；冻结金标不动；旧口径留作 `col_exact_strict`；`cut-gate` 真值仍按旧口径。四书基线重发、旧基线作废 | 有 torch 新基线（旧口径）：史記 42 0.8903（0.8774）、全唐文 053 0.891（0.891）、殿本 vol01 0.967（0.958）、脉经 1 0.8833（0.8833）、汉书 26／02 0.9957（0.9957）；旧 cut-2d 结果已 void |
| 2026-11-29 | `read-3b-near` | near_knn（`_guard` 伪组）判字口径缺省由 `vote` 改为 `settle`（CV0 定；cv #2161 引入参数、本次改缺省）。`vote`＝3a 各字近邻票份额最高的字、不弃权，但 near_knn 在 3b 只出量，产线第四步会过门槛后才判；`settle`＝照第四步拿 3a 前两字调 `near_knn_settle`，skip 字组弃权。旧口径用 `--params '{"near_knn_pick":"vote"}'`。三书基线已重发 | 全唐文 046：组内误判 308／4123、判出准确率 92.16% → 18、98.98%（near_knn:_guard 判出 3148 错 297 → 判出 985 错 7）；史記 05：0（388 判出，100%）不变；殿本 vol04：1（143 判出，99.30%）不变（两书没挂 near_knn） |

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

- **主指标**：`wrong_admit`（放错字，**必须为 0**）、`variant_admit`、`admit_rate`、`review_top1_ok`；`score` 另按书出 4a／4b／4c／4d 子步指标和每格「错因位置」。4c 格况另报 `c4_state_char_recall`／`c4_state_nonchar_recall`／`c4_state_nonchar_precision`（本次 `cell_state` 产物对 decide-bench/cell-state 金标；char 之外的状态都算判无字；金标 non_char 多是人标 not_text／排除名单，算法本就不判，召回低属正常，要看的是 char 召回和 `c4_state_missed_char_ids`）。另报 `b4_lm_ran_rate`／`b4_lm_missing_cells`（context_rank 填空模型的覆盖率，只作信息）：`b4_context_precision` 读 context_decide（n-gram＋裁定缓存），与 SIKU-BERT 无关；要量模型本身需另加按 context_rank 首选对金标的指标。
- **按书报分**：所有输出按书分行（册号跨书重名时用 `工作区id/册`）。
- **翻转清单**：`score --against <上次结果>` 出好转／变坏／其它；`run --params` 出 B 对 A 的翻转。变坏格数 0 才自合。
- **干净环境**：`run` 要备好工作区（册配置、书仓 `code/`、模型、钉版字形库、原图），见 dataset `decide-bench/README.md`；`score`、`gate_bench` 只读产物目录。`tests/test_decide_bench_eval.py` 守脚本能起、cell-state 构建可重复。
- **cell-state 分片**：`build_cell_state` 从 small 与 instances 已有人裁生成，不新增标注。

