# Artifact 登记处——审查页面的 URL、快照与再生方法

本项目的人机协作靠一组发布在 claude.ai 上的交互审查页（Artifact）。
**URL 是持久资产**：用户的书签、页面里的浏览器本地状态都锚在 URL 上，
更新内容必须**重发布到同一 URL**（发布时带 `url` 参数），千万别新开。
本目录存各页的 HTML 快照（可离线看、可回滚）。**真源不是这份 README**——
批次登记已随控制台重构（2026-09-10，`a200e37`）落地：真源是
`review/batches/*.json`（批次表），本档由 `GET /api/batches.md` 从那边
生成（人读用，勿手改条目；生成器见 `open_guji_cv/review/batches.py` 的
`render_registry_markdown`）。要看当下有哪些活跃批次，起控制台走「审查」tab，
或调 `/api/batches.md`。

> 2026-12-04 cv 深度清理 B5：本目录五仓零引用的快照与卡片（char_groups_*_review.html、exclusion_sample_cards、l2_seal_seg/、m5_near_shape/、mojibake_census、research_dossier、s266_*、s279_vol02_recompute/、shape_pair_rerank_cards、cutline_flip_cards）出仓，存进 cv 分支 `archive/repo-cruft-2026-12`；人裁结果（`*_verdicts.jsonl`、`marks/`）与代码在读的一律留。下表提到已出仓的快照，到该分支取。

## 活跃页面（vol01 进库工作流）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **种子审查页**（逐页进库人裁）| https://claude.ai/code/artifact/98d441fc-b27e-482a-a0c0-1cf1f72d170d | `vol01_seed_review.html`（快照已清理） | （2026-10-06 脚本已删，页面为历史快照）`scripts/export_seed_review.py output/vol01 --page 41,…,50`（逗号分隔可多页一批）。当前 41~50 页 131 条待审；**发布一律覆盖同一 URL**（用户 2026-08-26 定，不必再问）|
| **字形库体检**（/glyphdb-audit）| https://claude.ai/code/artifact/a9509695-aaa5-4842-a496-a09e164b5417 | `output/glyphdb_audit/review.html`（随库提交）| `scripts/audit_glyph_db.py run` |
| **对勘复审**（我的定字 × 整理本，可改判/打印）| https://claude.ai/code/artifact/33403492-4d1c-4b32-bb2b-c66e01971684 | `output/vol01/phase9_seed/collation_review.html` | （2026-10-06 脚本已删，页面为历史快照）`scripts/export_collation_review.py output/vol01` |

## 殿本逐列字数金标（doc/design/19，2026-10-19）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **列字数金标人裁**（56 列两源不一致的甲乙裁 + 300 列一致列抽检；**10-19 收口**：裁了 7 张全判 daizhige，用户定其余一律取 daizhige、抽检不做）| https://claude.ai/artifact/7uz9XP9Frcr6FjevoqukWq | 卡 id 与甲乙对应：`research/yolo_release_compare/results/colgold_review_cards.jsonl` | `research/yolo_release_compare/build_colgold_review.py`（要先对卡涉及页跑 Step1）；收回 `.claude/skills/review-artifact/scripts/harvest_verdicts.py`。**重发布一律同一 URL** |

## 研究台账（本轮调研与实测的导览页，2026-09-22）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **生僻字识别研究台账**（管线现状 / 两份调研 / 十六条想法 / 八次实验 / 六条负结果 / 下一步）| https://claude.ai/artifact/3YN5FD5LJvW8hHRHpiopfU | [research_dossier_2026-09-22.html](research_dossier_2026-09-22.html) | 纯静态页，**不是生成的**：内容的正本是设计稿 `structure_aware_recognition_design.md` §13、两份调研与任务卡；数字变了手改这份快照再**重发布到同一 URL** |

## 结构金标（Step5 结构感知，M2 / 任务卡 2026-09-22 T3）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **结构金标裁决台**（原 300 条；改成只出模型与 IDS 表全部拆法都不同的残差，**已裁完**，56 条人裁冻结在 [struct_gold_verdicts.jsonl](struct_gold_verdicts.jsonl)，`struct_gold_residual.py` 报残差 0）| https://claude.ai/artifact/3SiEMRcRxPTv6qtqCNuXfv | `struct_gold_review.html`（快照已清理）；卡片 id 冻结在 [struct_gold_cards.jsonl](struct_gold_cards.jsonl) | `python scripts/struct_gold_residual.py`（模型 vs 表三类 → `struct_gold_residual.json`）→ `python scripts/build_struct_gold_review.py --residual artifacts/struct_gold_residual.json --seed-verdicts artifacts/struct_gold_verdicts.jsonl`（不带 `--residual` 就是原 300 张）；收回 `python .claude/skills/review-artifact/scripts/harvest_verdicts.py <读回的 html> -o verdicts.jsonl`。抽样：oov 200（按 glyphdb/user 分层）/ unseen 70 / 独体 30，各带 `stratum_weight`。**发布覆盖同一 URL** |

## 切分回流（Step3 列尾）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **vol03 列尾版框 A/B**（overview#266：列里残留的下版框线当 Step3 下界，改前/改后 100 列盲评，左右随机）| https://claude.ai/artifact/QQKNgCkHJSW5fUYZPrZNv7 | `s266_tail_frame_review.html`（快照已清理）；A/B 映射冻结在 [s266_tail_frame_cards.jsonl](s266_tail_frame_cards.jsonl)（`a_is` = A 边是 base 还是 new）| `research/s266_tail_frame/`（README）；收回 `harvest_verdicts.py`，按 cards 换算新/旧。**发布覆盖同一 URL** |
| **vol03 小注拆分 A/B**（overview#266 补查：Step3 认下的雙行小注在 Step4 被整格发成正文，改前/改后 18 格盲评）| https://claude.ai/artifact/2DQo7AEHt1EzuDXXYin7oq | `s266_jiazhu_split_review.html`（快照已清理）；A/B 映射 [s266_jiazhu_split_cards.jsonl](s266_jiazhu_split_cards.jsonl) | `research/s266_tail_frame/build_review_jz.py`（先跑 `jz_diff.py`）。**发布覆盖同一 URL** |
| **vol03 Step1 p49 + 105–108 重切 A/B**（overview#266 批次 b：p49 胖峰假竖线修复；105–108 按版心中线重切）| https://claude.ai/artifact/BESuoDAYjHNPyjThXbGShb | `s266_s1_review.html`（快照已清理）；A/B 映射 [s266_s1_cards.jsonl](s266_s1_cards.jsonl)；列号对应 [s266_col_remap_vol03.json](s266_col_remap_vol03.json) | `research/s266_tail_frame/build_review_s1.py`。**发布覆盖同一 URL** |

## 边框判读（Step1）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **下版框存墨判读**（下内框印上了没有）| https://claude.ai/code/artifact/cd2e4252-01ff-46bb-915f-a266f9378a10 | `border_bottom_review.html`（快照已清理） | `python scripts/build_border_bottom_review.py`（默认 vol01 的 24,137,138,141——第一页是印得好的参照）|

**已判：vol01/137、138、141 的下内框都印上了，只是磨得极淡，金标是对的。**
（此前「138 根本没印上」「141 算法本来就对」两条结论作废。）

判据换成两条——绝对墨门槛对糊页太粗暴：
1. **相对本底的局部峰**：本底（内框与外条之间那段白）实测 0.000，金标处
   0.02~0.10 的墨已是本底的 8~39 倍；清楚页 250~450 倍、淡但明确的页
   105~180 倍——是连续衰减谱，不是有无之分。
2. **空间相干性**：真线的墨沿 x 连成长横条，噪点是散点。量「覆盖率+最长连段」
   并跟同页确定空白的对照行比：24（清楚）0.719/188px vs 0.002/2px；
   138 是 0.095/37px vs 0.009/4px；137 是 0.027/25px vs 0.000/0px；
   141 只剩 0.017/17px，下内框基本磨没了。

**算法在这三页反而都是错的**：137/138 咬在末行字的墨上，141 落在外框粗条上。

页面同时给出**版框几何常数**（清楚页实测，px，均值±标准差）：

| 边 | 页数 | 内框线宽 | 外框条宽 | 内心→外条近沿 | 内心→外条外延 |
|---|---|---|---|---|---|
| 上框 | 4 | 6.5 ± 0.1 | 13.0 ± 6.2 | 17.8 ± 1.4 | 30.8 ± 6.8 |
| 下框 | 5 | 5.6 ± 0.5 | 17.2 ± 2.1 | 16.7 ± 0.8 | 33.9 ± 2.1 |
| 竖直 | 5 | 4.6 ± 0.4 | 19.2 ± 1.2 | 20.6 ± 2.7 | 39.8 ± 3.3 |

两条要点：**版框四边不等距**（竖直外延间距比上框大 10.8±4.5px、比下框大
5.9±4.2px）；**外条近沿不可用、只有远沿稳**（外条从内侧磨掉，近沿 +15→+34
漂，远沿只 +33→+45）——拿近沿反推内框会错十几 px，审查页第一版就是这么错的。

## Step1 金标标注（三个裁决台，2026-09-02）

素材共用一次探测（`scripts/export_border_review_cards.py`，60 页正文页，一页
10~40s，各跑一遍太浪费）；页面由 `scripts/build_border_gold_reviews.py` 拼。
卡的 id **冻在** `output/border_review/cards.jsonl` 里，重出一版页面照旧读它——
否则 id 一变，上一轮的裁决就对不上号了。

| 页面 | URL | 卡数 | 判什么 |
|---|---|---|---|
| **界行切分裁决台** | https://claude.ai/code/artifact/12a167f9-b3e1-443a-9702-af89de5a3be1 | 63 | 红虚线是探到的界行，判是不是都落在字缝上。4 档：都在缝上 / 有缝漏切 / 线压在字上 / 拿不准 |
| **抬头有无裁决台** | https://claude.ai/code/artifact/1353ce9a-2a54-4170-bcde-1118b7765893 | 60 | 上版框横带的原图，判有没有抬头。3 档：有 / 没有 / 拿不准 |
| **外框外延裁决台** | https://claude.ai/code/artifact/e8cdb7b4-1057-402b-8e31-aaa8ed966cbc | 108 | 红虚线是算法量的外条最外沿，判位置。5 档：在外沿上 / 偏内 / 偏外 / 没有外框 / 拿不准 |
| **切分裁决台**（格线 A/B 盲裁）**已裁完·判据证伪** | https://claude.ai/code/artifact/89c2a1a1-009f-4178-8bdd-323cddb34684 | 64 | 同一块图两种切法并排（蓝线/黄线），判哪条把整理本那两个字切对了。**结果：ok 52 / moved 6 / overlap 5**，判据准确率 10%，已证伪（见下）。金标已落 touching-cuts；出卡脚本已删，身份对账表留在 `cutline_flip_cards.jsonl` |

各自补的缺口：**界行切分**是文档里记的准确率封顶因素（40 页里 13 页没切对，
Step2/Step3 全部连坐）；**抬头**金标只有 6 页 18 例，`HR_*` 那批形态常数有过拟合
风险；**外框外延**的上框金标口径不统一（外延6/中心3/内沿1），已证实 vol01/14
的 `top_outer_offset` 错了 17px。

**切分裁决台**（2026-09-12）**已裁完，判据证伪**。原假设：库匹配 diff 档带出
候选字后，「某候选上下两格 top1 都命中整理本期望字」可用来自动裁切分——
vol02 1-50 页 145 条待裁里 65 条唯一命中（覆盖 44%），其中 64 条指向
「现役切错了」，64:1 一度像是 `chosen` 规则本身有问题。

**64 条盲裁结果：判据说「现役错」而人认同的只有 6 条，人说现役是对的 52 条，
准确率 6/58 = 10%**，比瞎猜还差且系统性偏向 straight——字形库刻例多为
straight 切出，切法一致就更像，**是数据自证的循环**，与切得对不对无关。
同时确认 `chosen` 规则基本正确（人选中 seam_narrow 50 / straight 4，与现役
分布几乎一致），**别照着 64:1 去改阈值**。详见
`doc/design/row_boundaries_design.md` 的「负结果」一节。

这轮**盲裁的做法救了一次**：若把「算法说现役错了」印在卡上，人多半顺着点，
就会拿到一个假的高准确率，然后把一个本来正确的规则改坏。实测 A 位
chosen 34 / flip 30，128 张图逐像素核验过颜色与标签零串色。

出题上守的几条：**抬头页不叠任何探测结果**（要量的是漏检率，卡上印了机器的判断
人就顺着点，测出来的是机器自己）；卡序打散（固定种子）；每页留「拿不准」一档；
外延页不写偏移量。三页定点自检都过（v3 == v2，裁决嵌得进页里）。

**第一轮已收工（2026-09-02）**：60 页全裁完，`ok` 56 / `extra` 2 / `miss` 2 /
`idk` 0，**正确率 93.3%**。裁决存进
`open-guji-dataset/border-detection/column-split/verdicts_r1.jsonl`。有问题的四页：
vol01/87、vol02/45（线压在字上），vol02/69、vol02/177（有缝漏切）。
第二轮补入用户点名的 vol01/151、11、119（弯折界行一族），共 63 卡，已带着第一轮
裁决重发到同一 URL（**一条没丢**）。

收回：`Artifact action:"read"` 拿到 HTML，喂
`.claude/skills/review-artifact/scripts/harvest_verdicts.py` 出 JSONL。
续裁：`build_border_gold_reviews.py --verdicts 上一轮.jsonl`，**重发到同一 URL**。

## 切分审查（G1/G2 工作流）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **切分朱批·图块流**（紧裁版逐块审）| https://claude.ai/code/artifact/5406db9c-76da-46a6-a3d9-6b55e2965f81 | 图块数据即产物；**朱批真源** [marks/patch_review_marks.json](marks/patch_review_marks.json)（302 条）| `scripts/build_patch_review.py --pages vol01:38,70,88,50 vol02:18,31,41,43,52,67,73,77,89,92,97,108,124,137,153,155,152` + 壳模板 [shells/patch_review_shell.html](shells/patch_review_shell.html)（`__PAGES__`/`__MARKS__` 占位注入）。**HTML 快照不入库**（4.2MB，图块本来就在 output/ 里）。图块为**无损 PNG**（曾用 JPEG q52，整页 13.9MB；产物本是二值图，JPEG 既臃肿又生振铃），页面**自动保存**（停手 20 秒、切标签页各冲一次），朱批不再靠人手点。当前第十四轮 = **只装 vol01:50,60 两页**（用户 2026-08-26「让我看看 50 60 两页切分效果」），512KB、手机上秒开；页级尺子/逐列相位/穿边额度三修后的产物。**朱批不受影响**：`STATE.marks` 是一张按 `book/page:col:idx` 的平表，与页面装了哪几页无关，264 条原样带着、自动保存照写回。换页集前照例做过两件事：读回线上 `marks-data`（与仓库真源逐条相同，用户没有未导出的朱批）、查重切漂移（本轮改动的 8 页里**没有一页带朱批**，无需重键）。要装回 21 页就把上一版的 `--pages` 再跑一遍。

**第十三轮（2026-08-26 晚，截断根治后）**：读回线上 `marks-data` 得 **302 条**
（比仓库真源多 38 条——用户第二轮实审在 vol01/50、60、70 上新点的，
已并入真源）。逐条查漂移：**8 条需重键**，`vol01/27:2:18 → 2:17` 与
`vol01/50 c1` 的 7 条（clip_refit 把该列相位整体重定，首端 margin 变字格，
其后 idx 全体 +1）。按规矩把旧图块与位移后的新图块并排逐个看过：
庫/書/內/朕/欽/定/在/旨 一一对上，**没有一条是猜的**。
另有 6 条（`vol01/50 c5/c7/c9`、`vol01/60 c6/c7/c9` 的 idx 0）**键不变**
——那几格正是这一轮修好的首字，格位没动、只是重新框准了。

**第十四轮（2026-08-26 深夜，用户复审「第50页还有两个小问题」）**：
用户点名 c1:21、c7:21 两格，图块渲染出一条黑杠——不是字，是页级下
边框线卡在这两格的中部（`clip_refit` 挪格之后常见后果），加了
`border_rows` 判据后归空。读回线上 `marks-data` 277 条：27 条是用户
自己清掉的（对应上一轮已修好的列，用户逐格看过确认无误后点掉的）、
2 条新增（`vol01/27:2:18` 与 `vol01/50:7:21`）。`27:2:18` 是上一轮
重键过的 `27:2:17` 在客户端本地存储里弹回了旧键——按同一条已核实的
重键关系（青字位移一格）重套，未改判据；`50:7:21` 正是用户这次点名
的黑杠格，页面重发布后应显示为空白占位，用户下次可自行清标记 |
| 切分朱批·整页叠框（V1，看框位）| https://claude.ai/code/artifact/46681969-bd3f-46fe-915c-0ecd5a376f32 | 数据即产物（2026-08-24 重建轮已刷新）| `scripts/build_seg_review.py --pages vol01:20-39 vol02:1-20 --quality 62` + 壳模板 [shells/seg_review_shell.html](shells/seg_review_shell.html) |

标记经页内「导出」产 `GUJI-SEG-REVIEW` JSONL 回流。

| **页面级快速审阅**（正文页里疑似有问题的页，页型/列行/严重度免标注）| https://claude.ai/code/artifact/7ec62645-d07d-4527-8d59-1ae40658a19d | 数据即产物 | `scripts/build_seg_review.py --pages <书:页,页,…> --scale 0.4 --quality 65 --out …`（`page_severity` 复用 truncation/seam 两把尺子挑页，见脚本 docstring）。当前装的是 2026-08-27 全书扫描出的 22 张**正文**疑似问题页（vol01 87/88/90/107/171/182/183/185/196/205、vol02 3/107/108/119/133/135/141/149/179/180/181/182）——同一次扫描还测出 vol01 87~131 区间一批**职名页**截断偏高，按「只调正文」策略未收进此页，记在 pipeline_handbook 待办。用户已用导出流程反馈 vol02/135、108 共 20 处切错，均落在已知「浓墨粘连」区（见 char_clustering_design.md「与 seam 打架的两页」），等下一轮浓墨粘连专项处理。

**⚠ 重切/重扫之后，朱批也会漂。** 朱批键在 `book/page:col:idx` 上，跟
`char-segmentation/instances` 一样是**会漂的**。2026-08-25 文字带窗口救援
让 vol01/70 整列多出一行，挂在它上面的 11 条朱批全体错位一格。规矩与
金标一致：**先查漂移，再谈数字**——逐条比 bbox 找出最佳位移，再把旧图块
与位移后的新图块并排渲染**逐个看**，确认是同一个字才改键。那一次 9 条
确认重键（紫/香/對/設/冠/粉/署/徵/其），2 条看不出对应关系就摘掉、
等用户在新一批里重标，绝不猜。

真源存在 [marks/patch_review_marks.json](marks/patch_review_marks.json)，
每次发布前**必须先 `Artifact action:"read"` 读回页面里的实时 `marks-data`**
并以它为准——用户可能有还没导出的朱批，直接拿旧文件重发会盖掉。

朱批口径：点一下=切错、两下=无误、三下=存疑、四下=清除。**自检橙边
默认关**（用户 r7「自检太多了我就没消除」），要看点工具栏「自检框」，
状态存在浏览器本地。

### 切分管线重定义（v2 四步）的金标标注页

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **单列矫正·文字带核校**（Step2 金标）| https://claude.ai/code/artifact/59061981-4e03-4378-9b36-019477706df8 | 金标真源 `open-guji-dataset/char-segmentation/column-warp/samples/`；卡片 id 冻在 `output/column_warp_cards.jsonl`（**HTML 快照不入库**，802KB，全是矫正图 data URI，脚本可确定性再生）| `python scripts/build_column_warp_review.py` |

32 列 / 13 页，列从 `border-detection` 那 14 页金标的 VLine/HLine 派生，按
`column_bounds()` 定版约定（上下界取页面右端 x=0 锚点，抬头列改用该列抬头框
`inner_y`）跑 `warp_column`+`denoise_column`。每张卡 = 整列压扁图（横向 1:1）
+ 沿竖直方向的投影曲线，人拖两条线定「文字带」左右边界，再裁决
**分得开 / 分不开 / 拿不准**——「分不开」指界行残墨和字身墨在横向糊在一起，
是矫正没矫正好的直接症状。选列规则是明说的四条难例（倾斜大/梯形大/锚点
偏差大/抬头列）+ 一条平稳列对照，写在 `pick_columns()` 里，**不是挑跑得
好看的**。文字带边界存成 `<id>#band` 的 state 记录，跟裁决一起自动存回页面。

> **重发这一页前必须先 `Artifact action:"read"` 读回来、把裁决和 `#band`
> 导进金标**（`scripts/export_column_warp_gold.py`），否则一次覆盖就把用户
> 还没收割的标注全抹了。跟形近误判裁决台同一条规矩。

**第一轮已收**（2026-08-31）：32 列全部标完、全部判「分得开」，全部动过界。
人标点处的墨占比均值 0.0010 / 最大 0.0097，全落在平坦零区——标注质量很好。
金标已导入 `open-guji-dataset/char-segmentation/column-warp`。

**第二轮已发布待收**（2026-09-02）：追加 11 张新卡（页面筛新页，不动前 32
张的裁决）。起因是 Step2→Step3 交接闸的 L2 阈值只在 2 条 `mixed` 金标上标定
过（都在 vol01/47），筛选办法见下。追加的 11 列按发现的三种新形态分组：
`候选·弯界行`（3 列：11 c1、151 c2/c7——界行本身是弯的，只在列的一端探进
带里，跟原有 47 那种「淡墨糊满整侧」是不同的失效机制）、`候选·夹注列`
（1 列：146 c8——列内混了正文和双行小注，小注字距边缘更近，导致按全列
聚合的投影在夹注那一段margin变窄）、`候选·临界`（4 列：146 c9、151 c1/c5/c9
——两侧最低墨落在 0.008~0.013，正卡在现有 clean 上限 0.0109 和 mixed 下限
0.0136 之间）、`候选·对照(同页)`（2 列：151 c3/c4——同一张"整页左侧偏高"的
页面上表现正常的列，检验是不是页面级污染）、`候选·文字顶边`（1 列：42
c9——没有残留界行，是字身本身没留出零墨边距，整侧持续 0.24~0.31）。

筛选办法：用 `data_full/zongmu/vol01/<page>.png` 当 `regen_step2_columns.py`
的备用源（原 `RAW_ROOT=/home/user/rebuild_src` 这台容器上不存在，已加
fallback，page_size 逐位核对是同一张源图），跑 94 个还没金标的正文页（按
`open-guji-dataset/page-type` 的 `page_type=="body"` 筛，vol01 全书均匀抽 40
+ 剩余 54 全跑），逐列量"两侧外 25% 的最低墨"，挑分数最高的一批，人工目视
复核过图像再收进候选（排除了检测本身出错的页，比如 143——那页只切出 135px
的窄列，`page_ok=False`，L1 已经先挡了，不是"列级判据该不该收"的例子）。

**第二轮已收**（2026-09-02）：11 列全部标完——**8 mixed / 2 clean / 1 idk**。
`export_column_warp_gold.py` 并入金标，现有 43 clean + 11 mixed + 1 idk = 55 列。

> ⚠️ **负结果，L2 那条「两侧最低墨」阈值已被坐实推翻**：扩标之后 clean 上限
> 0.0111 vs mixed 下限 **0.0044**（vol01/151 c4），跟一条 clean 列
> （vol01/141 c1，同样 0.0044）**分数完全一样**——这条单一指标结构上就
> 分不开。原因是它只看两侧外 25% 的墨，而 151 c4 是"弯界行只探进列中段"、
> 不贴边，天生测不到。测试从硬断言改成了 `xfail(strict=True)`（留活证据，
> 别人手滑调阈值让它"看起来又过了"会立刻报警），另加一条
> `test_side_floor_cannot_see_whole_column_contamination` 把这条负结果焊死。
> 详见 `scripts/export_step3_input.py` 和 `tests/scripts/test_export_step3_input.py`。

**第三轮已收（vol02 首次抽样，2026-09-02）**：Step2 刚扩页跑完 vol02 27 页
（见 pipeline_handbook），但 vol02 上一条 Step2 人裁都没有。补标 12 列（按
算法探测线自算的倾斜/梯形/锚点偏差三条难例各挑 3 页 + 3 页对照，跟 vol01
`pick_columns()` 同一个思路，但几何量是从 `output/vol02/step2_columns/`
的算法探测线直接算的——vol02 没有 border-detection 人工金标可用）。结果
**11 clean / 1 mixed**，跟 vol01 的高 clean 率一致，**Step2 在 vol02 上没
跑偏**。唯一的 mixed（vol02/3 c9）用户目视核实：**背景有印章、整列散布
噪点**——这是第四种 mixed 机制（跟"弯界行"/"夹注列"/"文字顶边"都不同，
是外部污染不是版式或矫正问题），而且**再次印证 `side_floor` 看不见这类
污染**（噪点不贴边）。vol02/3 这一页在 L1 也被挡了（c1 列宽 229 对中位数
186，见 pipeline_handbook「Step2 扩页」），一页两处独立信号都指向同一页
有问题，不是巧合。

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **单列矫正·上下版框核校**（Step2 金标·第二部分）| https://claude.ai/code/artifact/2d8ff95c-1773-4f78-ab54-0eb8514fa115 | 卡片 id 冻在 `output/column_border_cards.jsonl`（HTML 快照不入库，302KB，脚本可再生）| `python scripts/build_column_border_review.py` |

64 张卡 = 32 列 × 上下两端。图已清掉两侧界行、只留文字带宽度，并**一律转成
「版框在上、字在下」**（下端的卡是翻过来的）。人拖一条横线定削掉几行，裁决
有间隙 / 粘连 / 没残墨 / 拿不准。削掉的行数存成 `<id>#trim` 的 state 记录。
**同一条重发保护规矩适用。**

⚠ **这一页重建过一次**（Step1 修了 `head_raise` 列号归属，10/32 列的 `top_y`
变了、抬头列的裁剪图整个不一样）。重建前读回确认线上裁决为 0 条，无损失。

**第二轮改版**（用户审了 30 条之后提的三条）：① 修了顺序 bug——文字带改在
**原始矫正图**上定，之前在已抹白的图上定会拿到整幅宽度、把水平投影稀释约 9%；
② 「抬头列」标签按修正后的 `head_raise` 重算（6 列的旧标过期，几何本来就是对的）；
③ **去掉可拖的线，金标只记类别**（用户：「如果确认了属于哪一类，基本很好切分」）。
重建时用 `--carry` 把读回来的 30 条裁决带了过去，一条没丢。改完之后算法分档跟
人裁的一致率 26/28 → **28/28**。

再生要带上一轮的裁决：`python scripts/build_column_border_review.py --carry <读回来的.html>`。

**第三轮换输入**（2026-08-31，Step1 用新算法重算了 Step2 的输入）：两页的列图
都改成读 `output/vol01/step2_columns/`（`detect_borders` 算法边线 + 逐列窗口），
不再从 border-detection 金标现算。
- **文字带页**：对全部 32 条原始标注逐条复核，17 条可迁已带回、15 条清空重标。
  复核要对**全集**跑——有 2 条上一轮失效、这一轮又有效。
- **上下版框页**：23 条裁决**一条都没带**。类别取决于窗口裁到哪，窗口口径正是
  这次改的：新窗口把主版框线放在第 0 行，126 列实测上端「没残墨」从 24 掉到 6、
  下端「粘连」从 2 涨到 42。旧 `none` 是被口径作废的，带过来会污染金标。
  这一页的再生**不要再传 `--carry`**。

**第四轮（两页都标完 + 上游迁移机制）**：文字带 32/32、上下版框 64/64 收齐。
同轮修了用户点出的「标上下边框时还看得到左右墨迹」——不是顺序错，是侧界行
判据漏了「内缩」档（真实界行是弯的、只在列的一端探进带里，整列一个带看不见），
改成分横条 + 补内缩档。**从这一轮起两页的再生都可以放心带 `--carry`**：
`scripts/migrate_column_warp_gold.py` 会逐条判断哪些标注还成立
（文字带看"人标点处墨量还≈0 吗"、上下版框比 `end_fingerprint` 端裁剪图指纹），
把失效的列名喂给 `--drop` 即可。实战：修完界行之后 64 条端裁决留用 61、
文字带 32 条留用 29。

## 归一化（G3 工作流）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **笔宽归一复核台**（撤除笔宽归一，golden 重冻的人工目视门）| https://claude.ai/code/artifact/cd2fee67-fb9d-4519-870a-41413b9c87d3 | `norm_stroke_review.html`（快照已清理） | `scripts/build_norm_stroke_review.py --dataset ../open-guji-dataset/char-normalization` |

改 `normalize_patch` 会让 char-normalization 的 37 张 golden 全部出容差，而那层
按规矩是**人工目视门**（「输出本身就错的绝不冻成 golden」）。本页把
原图 / 现 golden / 新输出 三联并排，裁决经页内「复制裁决」按钮回流。

## 说明页（静态，讲清楚管线怎么运作）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **从版面到字块**（切分层分步算法 + 每步测试集 + 标注去向盘点）| https://claude.ai/code/artifact/2a8475ed-dc47-454c-b1fc-049a89be0b7a | `seg_layer_explainer.html`（快照已清理） | 手写，随管线改动更新 |

## 匹配裁决（G4 工作流）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **形近误判裁决台**（排序倒挂逐例人裁，手机优先，**页面自存**）| https://claude.ai/code/artifact/9e45a22b-da42-4bd5-9486-378fd714a80a | `match_inversion_review.html`（快照已清理）（快照）· 卡集 [match_inversion_cards.jsonl](match_inversion_cards.jsonl) · 裁决 [match_inversion_verdicts.jsonl](match_inversion_verdicts.jsonl) | `scripts/eval_match_pairs.py ../open-guji-dataset/glyph-match/pairs --dump /tmp/pairs.npz` → `scripts/build_match_inversion_review.py --dump /tmp/pairs.npz` |
| **形近对上下文消歧**（n-gram × 大模型 × 字形 × OCR，含已/巳改判复盘）| https://claude.ai/code/artifact/f06d703d-0dab-4950-b130-09c87ae18882 | `confusable_context.html`（快照已清理） · 测试集 `open-guji-dataset/confusable-context` | `scripts/build_confusable_set.py` → `eval_confusable_lm.py` → `score_confusable.py`（静态结果页，重测后手工更新数字）。2026-08-26 二版：首轮「已/巳治不了」是金标被字形污染的假象（4 条按封口字形误判、1 条巳误判超出二元范围实为己），纠正后 n-gram 83% / 大模型 92% 均大胜字形层 67%；`SEMANTIC_MERGED_PAIRS` 已接进 `seeding.py` 生产准入 |

triplets 的 hard 子集是**人裁**出来的（「用户亲眼裁定本例标签没错」才收），
扩集的瓶颈从来不是挖不到候选，是没人过目。本页挖的是 pairs 集里最尖锐的
一种失败形态：对同一实例，最高分的**异字**邻居压过了最高分的**同字**邻居
（202 例 / 5279 个双边齐全的实例）。四个裁决键分别对应四种归宿——
可入集（进 triplets hard）／标注有误（回流标注层）／异体字（归 P0 异体字
关系层）／拿不准（两边都不收）。

**这一页会自己存。** 它声明 `artifact` 能力，裁决改动 6 秒防抖后用 files 形式
把 `index.html` 重发一版（files 形式不重载本视图，用户可以一直点下去），裁决就
嵌在页里的 `#data` 里。收割方式：`Artifact action:"read"` 读回 HTML，取
`#data` 的 `verdicts` 字段。localStorage 是即时兜底，「复制裁决」按钮留着当退路
（顶栏那颗标记会说当前存到哪了：已存／待存／仅存本机／只读）。

> **重发这一页前必须先 read 回来把 verdicts 并进 `match_inversion_verdicts.jsonl`**，
> 否则一次覆盖就把用户没收割的裁决全抹了。

**卡号是稳的。** 裁决按卡号（T000…）记，而挖掘结果会随金标改判、随排除名单变，
所以卡集冻在 `match_inversion_cards.jsonl`：老 anchor 保号，同一实例金标改判过的
刷字头并打「已订正」，不再倒挂的打「已解决」、图块被移出数据集的打「已排除」——
都不删，新冒出来的追加新号。重跑构建脚本不会让任何一条已有裁决错位。

**2026-08-25 第二轮**：数据集清理之后（排除名单 r2）重挖，倒挂率从 202/5279
降到 **82/4335** —— 一半的倒挂本来就是切分损伤造成的。卡集 202 → 220
（新增 18 张），页面默认只显示「待裁」的 **37 张**，那批才是真正的判据失败。

## 标注质量（G4 回流）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **疑似错标裁决台**（反复只跟同一个字相撞的实例，**页面自存**）| https://claude.ai/code/artifact/aa816ec8-3eca-4cb8-a889-87660e92d24a | 卡集 [label_suspect_cards.jsonl](label_suspect_cards.jsonl) | `scripts/eval_match_pairs.py <集> --dump /tmp/pairs.npz` → `scripts/build_label_suspect_review.py --dump /tmp/pairs.npz` |

库匹配的覆盖率天花板是**异字对分数的上尾**（硬约束 precision ≥ 0.999 逼着闸站在
0.9985，只放行 5% 的真同字对）。去看那条尾巴里是什么，签名很齐：**一个实例反复
出现、而且几乎只跟同一个字撞**——那多半不是算法弄混了，是它自己标错了，于是跟
那个字的每个刻例各撞一次，全挤在顶上。`vol02:28:6:12` 标「一」撞「七」5 次纯度
1.0，调原图一看就是个「七」。

留出口径实测：**只修 20 个疑似错标，recall 0.0532 → 0.3131（5.9×）；再加字体
形近护栏到 0.5974（11.2×）**，precision 全程 ≥0.999。改几十条标签就是六倍覆盖率，
这是眼下性价比最高的一件事。

宽口径 71 张（cov≥0.97 撞≥2 次 纯度≥0.8）。最常见：自→目、王→玉、入→人、
朱→未、目→自、末→未、開→間、面→而。

## 图块质量（G1/G4 回流）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **图块出库裁决台**（逐块判能不能用，四层分层，**页面自存**）| https://claude.ai/code/artifact/69cdfc83-3117-496f-8209-265887e963af | `glyph_evict_review.html`（快照已清理）（快照）· 卡集 [glyph_evict_cards.jsonl](glyph_evict_cards.jsonl) | `scripts/build_glyph_evict_review.py` |
| **排除名单复核台**（排除候选按「当初为什么排」分 10 类各抽 10 张，**页面自存**）| https://claude.ai/code/artifact/faf12f8f-4ede-41ce-8b4f-bd7254d003b9 | `exclusion_sample_review.html`（快照已清理）（快照）· 卡集 [exclusion_sample_cards.jsonl](exclusion_sample_cards.jsonl) | `PYTHONPATH=. python scripts/build_exclusion_sample_review.py` |

形近误判裁决台第一轮 132 例里 73 例判「标注有误」，用户看完的结论是**大量图块
本身带残留**（界行线、版框条、邻字整块混入、格线上飘切了半截），标签错只是症状。
但现有 `crop_quality` 判据锚在图块外边界上，拿这 132 例扫只中 35/73，keep 里还
误报 6/57；换了几组新特征（墨框纵横比 / 投影干净缝 / 孤立连通体外扩量）AUC 全在
0.43~0.60——**靶子不对**：`bad` 判的是字头错没错，不是图脏不脏。所以先收一批
逐块的图像质量金标。

候选分四层，**误报率与漏检率必须分开报**：`missed`（判了 bad 但现有判据没旗标的
38 块，判据盲区）/ `flagged`（全池 606 个旗标块分层抽 49）/ `newrule`（只被新规则
命中的 25）/ `control`（全池随机、任何旗标都没有的 40——**没有这层就只能证明判据
说对了什么，证不出它漏了什么**）。页面**不显示**卡片属于哪层、被哪条判据挑出来，
顺序也打乱：显示了就等于提前给答案，那批裁决就没法拿来量漏检率了。

**第一轮结果（151/152，2026-08-25）**：出库 29 / 进测试集 10 / 留着 112。分层读：

| 层 | n | 缺陷率 |
|---|---|---|
| `missed`（定向富集，不可读作率）| 38 | 57.9% |
| `flagged`（全池占 9.96%）| 49 | **26.5%** |
| `newrule` | 24 | 12.5% |
| `control`（全池占 90.04%）| 40 | **2.5%** |

→ **全池缺陷率约 4.9%**（≈298/6086）；现行 `crop_quality` 召回约 54%、
**精确只有约 27%**。所以不做全库自动出库——按这个判据清一遍会误伤四分之三。
候选新规则（墨框宽高比/投影干净缝）12.5% 比对照层高但远不如现行判据，不进。
唯一强到可以按规则批量处理的是**列尾格位**（idx=20：抽到的 6 块里 4 块有缺陷）。
151 条已并入 `open-guji-dataset/char-segmentation/instances`（带 `stratum`
与 `stratum_weight`）。

## 总览

| 页面 | URL | 快照 | 说明 |
|---|---|---|---|
| **字形匹配栈现状** | https://claude.ai/code/artifact/51e7647f-ab90-439a-b36f-5adc6aee084b | `match_stack_status.html`（快照已清理） | 四步链条 / 六个测试集的当前数字 / 卡在人裁那侧的五件事。乱了先看这张 |

数字随基线变，**改完护栏记得重发到同一 URL**；真源是
`doc/design/glyph_match_stack.md` §三 的基线表。

## 分析报告（静态，作决策依据引用）

| 页面 | URL | 快照 | 说明 |
|---|---|---|---|
| 三信號進庫策略 | https://claude.ai/code/artifact/bbea2607-799d-4ab2-a97f-4c35fd485f87 | `signal_policy.html`（快照已清理） | 529 条人审难例的三信号交叉标定（R1~R4 规则的依据）|
| vol01 對勘記 | https://claude.ai/code/artifact/cda67c8c-b5e9-48ac-99cb-f769652d71f4 | `vol01_duikanji.html`（快照已清理） | 三栏对照（原图/我的整理/整理本）|
| 裁边失手体检 | https://claude.ai/code/artifact/717b2081-3e9f-4ea3-818c-50a184abb1b2 | `crop_review.html`（快照已清理） | vol02 抽样 14 页 s3_crop 中间产物：133/135/107 三页裁剪失败残留大片空白，根子在 content_bounds 边框线检测阈值（2026-08-27，浓墨粘连截断专题的新根因线索，待修）|
| 版框线批量检测 | https://claude.ai/code/artifact/7d730326-db8f-4046-bbee-8162950da09d | **HTML 快照不入库**（5.6MB，原始图+裁剪图各 5 页整页图内嵌 base64）| 生成脚本见下；页面现在是**原始扫描 vs s3 裁剪产物**并排对比（2026-08-28 更新，覆盖同一 URL）。5 个样本页跑 `peak_line_search`（半高宽匹配度 + 位置角度联合搜索，见 [peak_line_search.md](../doc/design/peak_line_search.md)）：4/5 页两种输入结果一致或更好——职名页（vol01/90）在原始图上顶/底边框从裁剪产物的退化结果（宽度=1px）恢复正常，说明退化是 s3 裁剪裁掉边框造成的信息丢失；抬头页（vol01/33）顶部边框被抬头小框干扰的问题两边都在，确认是内容结构性问题跟预处理无关；vol02/133 底部边框比 `border_detect.py` 生产算法偏 41px 两边复现一致。裁剪产物版：`scripts/find_border_lines.py --pages vol02/133:9 vol02/135:9 vol01/33:9 vol01/90:9 vol01/171:9 --root <s3裁剪跳过s4增强产物根目录> --report report.html`；原始图对比版用的是内部脚本 `build_raw_vs_crop_report.py`（未入库，调用同一个 `analyze_page`/`draw_overlay` API，原始图源 `rebuild_src/<book>/<page>.tif`）|
| 列内字格纵向边界：算法演进 | https://claude.ai/code/artifact/642f222d-c2e9-4f62-98ca-29d6110f2880 | **HTML 快照不入库**（base64 内嵌列图，多轮重发） | vol02/135 九列从"硬分21等分"(36px/102px) 一路试到最终版弹性DP(候选=波谷+页面共享周期先验+间距比例硬界+首尾padding硬界，均值2.5~4.2px/最大8~21px)，中间十几版尝试(独立最近邻snap漏选、纯DP整段滑格、自估周期偏差等)及各自失败模式的可视化记录。产物代码见 `open_guji_cv/utils/row_boundaries.py`，设计记录见 [row_boundaries_design.md](../doc/design/row_boundaries_design.md)，人工核校金标见 `open-guji-dataset/char-segmentation/row-boundaries`（交互标注工具是这轮探索里第一次用 `claude.use('artifact')` 自存能力做的可拖拽标注页）|
| vol01/33 抬头列人工标注 | https://claude.ai/code/artifact/5c51122c-0573-4956-87de-e9a33419a207 | **HTML 快照不入库**（base64 内嵌 9 列图，交互页会自存） | 给"抬头列放宽DP窗口"这个改动配金标：种子取自当时(未修)算法输出，标注过程中发现抬头列分两种——列4抬头但格数不变、列1/2/3抬头到能多塞一个字（第一版工具按统一21格设计，漏了这种情况，补了一版每列可独立设格数的工具才补全）。生成脚本（未入库）`build_annotate_v33_tool.py`/`build_annotate_v33_tool_v2.py`，同上一行的自存标注页是同一套模板 |
| vol01 新算法逐字框选（十页） | https://claude.ai/code/artifact/6f054ade-34f7-4169-8b81-e5eaf82e0ffd | **HTML 快照不入库**（base64 内嵌 10 页整页图，约 15MB）| `row_boundaries.py` 合并main后的整体效果抽查，vol01 133~142 共10个未进过任何审查工作流的正文页。v1版版框/列线用生产 `phase3_char_grid` 产物；用户指出"列线探测和去斜也该用新算法(`peak_line_search.py`)，更准"——v2版换成竖直界行+上下边框用 `peak_line_search` 逐条线单独找(位置+角度联合搜索)，**每列按自己两条边线的平均斜率单独去斜**(不是全页共享一个shear——同页不同列残余倾角能差到0.008，两千像素高的列头尾错开近20px，共享shear会在偏差大的列上把相邻字连通体判串，v1图上"譜"那列多处两字框成一格的问题根子在此，v2已修，逐列单独调用`CharExtractor.extract_page`纠正)。133/134两页(凡例类短行版式，单列常有大段真空白)仍有已知的长空白区伪框问题(空白区无真实波谷信号，纯合成候选撑可行性)，图上标了提示。生成脚本（未入库）`run_new_algo_pages_v3.py` + `build_new_algo_gallery.py`（v1版`run_new_algo_pages.py`已废弃） |
| Step1边框探测金标标注 | https://claude.ai/code/artifact/9d721dd1-1e8e-4a91-bdea-e874f9daf880 | **HTML 快照不入库**（base64 内嵌 5 页整页图，约 3.3MB，交互页会自存） | 切分管线重定义（[segmentation_v2_pipeline.md](../doc/经验/切分四步-研发记录.md)）Step1的第一批金标：2普通页(vol01/137、138) + 3抬头页(vol01/32、33、49——32/49是这轮新确认的真实抬头页，此前只深入分析过33)。图源用最原始扫描(`rebuild_src`，不用s3裁剪+s4直线增强产物，用户要求不要预处理)。种子取自 `peak_line_search` 自动探测(10条竖直内边框/界行+上下2条水平内边框，按标准像素坐标存两端点方便拖)；新加**外边框**——上下各一条外层、纸边那一侧(偶数页左/奇数页右，版心装订侧没有)一条竖直外边框，跟对应内边框斜率锁定、单手柄只调偏移量(目前没有外边框自动探测，种子是粗猜的起点)；抬头页额外可以加"抬头框"标记(外/内上边框y值)。导出后用 `border_geometry.py` 的 `from_endpoints` 转成新坐标系(右上角原点/从右到左/从1开始)存进金标。生成脚本（未入库）`gen_border_gold_seed.py` + `build_border_gold_tool.py` |
| Step1边框探测金标标注 第二批 | https://claude.ai/code/artifact/2b1f11ee-dfe0-4919-a81b-2b54fbf81f05 | **HTML 快照不入库**（base64 内嵌 6 页整页图，约 4.1MB，交互页会自存） | **已人工核对/保存**，导出进 `open-guji-dataset/border-detection`。新增2个普通页(vol01/24、65) + 4个"曾以为是抬头、核校后不是"的页面(vol01/9、14、142、141——9/14/142的"上諭"字紧贴边框但边框本身是直线没有台阶，不算真抬头，`likely_raised` 已按核校结果改回false；141核校时发现`find_vertical_lines`把同一条竖直线收了两条(x≈1633和1648只差15px)，用户手动挪开，回查代码复现根因见下方bug修复条目)。选页方法：`build_top_contact_sheets.py` 把 vol01 108个body页最上方一条带批量裁图人眼扫过，第二批当时用的判据("边框上方有清晰字迹凸出")不准，第三批已修正 |
| Step1边框探测金标标注 第三批 | https://claude.ai/code/artifact/0159b634-59bb-4ab9-a1cd-d2cf4a24e1be | **HTML 快照不入库**（base64 内嵌 3 页整页图，约 1.9MB，交互页会自存，手柄放大到26px方便拖） | **已人工核对/保存**，导出进 `open-guji-dataset/border-detection`（金标共14页）。第二批抬头候选核校后全军覆没，回看vol01/32、33、49这三个已确认真抬头页发现共同特征：**边框线本身在该列位置有个台阶**(向上凸一截+竖直连接线)，不是"字紧贴边框"。按这个特征重新筛，vol01/26(2抬头列)、47(4抬头列，其中1列2级台阶)、51(3抬头列) 确认有台阶——47/51 是"序/凡例"性质的段落，罗列多个尊称词("聖諭""聖裁""御批""列朝""欽定"等)各自不同高度抬起。14页accuracy eval额外测出47这页 `find_vertical_lines` 10条竖直线系统性偏斜(顶13-39px/底1.5-3.6px)的新失败模式，未修，记在`segmentation_v2_pipeline.md`。脚本（未入库）`gen_border_gold_seed_r3.py` + `build_border_gold_tool_r3.py` + `export_border_gold_r3.py` |
| row-boundaries 金标审阅 | https://claude.ai/code/artifact/e88bd40a-f979-41b4-bf15-db45796fb9b3 | **HTML 快照不入库**（base64 内嵌 18 列裁切图，约 1.4MB，裁决自存） | Step3 定版时对 `char-segmentation/row-boundaries` 金标(vol02/135 九列+vol01/33 九列)做的例行体检：扫等差(连续≥4次间距相等)段落，命中 vol01/33 col2(3段)/col3(1段)。拿 `peak_line_search.find_vertical_lines` 重新配对该页竖线(与金标 left_x/right_x 误差≤2px)、精确射影矫正裁出列图核对——**col2 是"天而永"3字抬头句读到此断开、后面一大段真空白纸，col3 是写满后最后3~4格空白**，等差段是空白区无信号只能均匀撒的正常现象，不是标注错误；但均匀撒的具体位置未经人工核校，可信度跟其余16列不同。审查页默认只显示这2列，供用户确认这个判读、决定要不要在 metadata 里补一条"短列/空白尾"的已知类型。**已人工核对**：用户在页面上把两列都判"占位合理"，结论写回 `row_boundaries_design.md`。生成脚本（未入库）`gen_review_images.py` + `build_row_boundaries_review.py` |
| Step3 截断候选复核 | https://claude.ai/code/artifact/c2597865-a793-4069-b835-3e6721c4ad1d | **HTML 快照不入库**（base64 内嵌 38 条裁切图，约 395KB，裁决自存） | 用户提议的截断判据：字若被切分线截断，切口 1~2px 内必有余墨，不用逐格人工核校精确边界，先自动初筛再人裁。跟老管线 `extractor._boundary_ink_frac`（10%边缘带墨占比）是同一条思路，改成只看**紧贴切分线的 1~2px**（不是 10% 带）。4 列 84 格全扫：`max(top_frac,bot_frac) > 3%` 筛出 30 格候选（45 格边缘干净、9 格阈值以下非零）。抽样核对 5 格里 4 格是真实截断（邻字的撇捺/横画明显切过切分线），判据有效。**v2（用户反馈"上下余墨"含义不清）**：改成按**边**出卡（一格两边都被质疑就拆两张，各判各的，30 格→38 条）+ 三选一：a 正确没切到墨 / b 重叠·唯一切法（两字的墨本来就连着，换哪儿切都躲不开）/ c 不正确·有更好切法（紧挨着还有真正干净的空隙，算法没切在那儿）——比"上/下余墨"更直接地问到"这一刀对不对、能不能修"。生成脚本（未入库）`scan_edge_ink.py`（先出分布）+ `gen_truncation_candidates_v2.py` + `build_truncation_review_v2.py` |
| Step3 格类型试点金标 | https://claude.ai/code/artifact/ee5f2e65-68ed-4ace-a6a7-49e10bee9e8e | **HTML 快照不入库**（base64 内嵌 39 格裁切图，约 117KB，裁决自存） | `row_boundaries.Cell.kind` 此前完全没有独立人工金标——`row-boundaries` 数据集只标了切分点 y 坐标；夹注判据的"准确率"此前只对照过生产 `phase4_chars` 存量输出，不是真金标。这批是**先测标注流程好不好用**的试点（用户 2026-08-31 定：先只标类型、不细到夹注缝的精确 x；先出个位数列）：5 列 39 格，跑 Step1→2→3 真实管线截出物理格图块（不给标注人看算法自己的判断），覆盖短(2格)/中(4格)/长(7格，贴列尾)三种夹注段长度、一个已知的生产漏检段端单字尾(`vol02/19` col9)、一个抬头+句读提前结束的空白尾列(`vol01/33` col2，用跟上一行同一套验证过的射影矫正配对复现)。**已人工核对（2026-09-01）：39/39 全对**——原始四选一(字/空白/抬头/夹注)有 2 格分歧(`vol01/33 col2` 的"天""而"，算法判抬头、人判字)，但那不是标错，是"抬头"塞进 `kind` 枚举本身问岔了：单格裁紧图看不出相对位置，用户当场定案「不需要区分抬头和普通字，它们都是字，按坐标来区分位置」——`CELL_KINDS` 收窄成 char/blank/jiazhu_a/jiazhu_b 四种，`raised` 独立成 `Cell.raised: bool` 字段（纯几何量，跟 y0 比 border_top 算），改完这两格自动对上，不用重标。夹注/空白两类满分(17/17、12/12)。生成脚本（未入库）`build_kind_gold_candidates.py` + `build_kind_gold_label.py` |
| 粘连点金标字对复核 | https://claude.ai/code/artifact/558abc74-ada7-41cc-a886-0229fd3b4380 | **HTML 快照不入库**（`scripts/touch_resolve/out/label_review.html`，59 张卡内嵌 16 级灰缩略图约 374KB，裁决自存） | `touching-cuts` 金标的 `char_above/char_below` 来自整理本对齐，实验一（`scripts/touch_resolve/exp1_*`）发现 41 条识别漏网里约半数是**金标字对与图像不符**（整格错位、整理本与刻本用字不同）。本页把可疑的 49 侧半字 + 10 张对照卡出题：只显示字形与 ≤3 个候选字（金标字、识别 top-1/top-2，**不标来源、顺序打散**）+「都不是」「看不清」。收回：`Artifact action:"read"` → `scripts/touch_resolve/apply_label_verdicts.py read_back.html [--apply]`（先落 workspace `feedback/touch_label_verdicts.jsonl`，再改数据集金标并记 history）。生成脚本 `scripts/touch_resolve/build_label_review.py`（2026-09-13） |

## 历史页面（早期会话，无本地快照，URL 备查）

- 總目卷一（vol01）審查總覽 c82aa38f / 卷二（vol02）0bdcc21f
- vol01 · 頁型 0668c3f7 / 版面 ddab1f03 / 圖塊 fe3a22ce / 認字 1855f6f9
- vol02 · 頁型 d1bae796 / 版面 6ccd3a43 / 圖塊 ddb3e784 / 認字 19d34055
- book9 分步審查 d306fc16、錯判圖譜 ec62393b、並行作業總表 59a120cb、
  四庫總目字勘 2f1913aa（兩冊版 ec914d9a）
  （完整 URL 形如 `https://claude.ai/code/artifact/<uuid>`，uuid 见上）

## 纪律

- **同 URL 重发布**：会话内用同一文件路径重发即可；跨会话发布带
  `url` 参数指向上表 URL。发布前先读回最新存档（页面会自存用户事件），
  别覆盖没收割的裁决。
- **快照更新**：审后流程收尾时把最新导出的 HTML 拷回本目录一并提交
  （体检页与对勘页真源本就在仓库内，不必拷）。
- **事件回收**：所有审查页共用 `GUJI-SEED-EVENT` 前缀三层持久化
  （persist_js.py），从 artifact 存档提取事件行即可回收。
| 北行日錄 库匹配 same 档 vs 校對本 41 例 | https://claude.ai/artifact/2B2id71yUuaneP8hGdUJYR | **HTML 快照不入库**（工作区 `beixingrilu-workspace/review/same_mismatch_review.html`，41 卡 155 张 16 级灰缩略图约 267KB，裁决自存） | 现代链 Step5-a（`norm_stroke=3, exclude_self`，库 `modern:bxrl`）全书 same 档 13,283 里与校對本不一致的 41 个字位。每卡三张图（书上字位 / 库命中样本 / 库里「应为」字样本——后者 41 张只有 1 张有，说明校對本用的那个码在库里几乎没实例、播种时字体 top-1 全给了另一个码）+ SimSun/I.Ming 两个码的标准形 + 校對本三行原文（该字高亮）。四档：同形异码 / 校對本录错 / 匹配错 / 拿不准。**机器 cov 不印在卡上**。收回：`Artifact action:"read"` → `.claude/skills/review-artifact/scripts/harvest_verdicts.py`；卡 id 冻在工作区 `products/bxrl/witness_align/same_mismatch_cards.jsonl`。生成脚本 工作区 `scripts/build_mismatch_review.py`（2026-09-15） |
| 北行日錄 不一致复核 r2（**只取训练段**）| https://claude.ai/artifact/Pn1QogrKMojPhMcgqwAJGJ | `bxrl_same_mismatch_r2.html`（快照已清理）（32 卡 116 图 212KB，裁决自存，定点已验）| **库修好后**重跑的第二轮。第一轮的 5 例「真形近误判」全部消失——根因是库缺字：播种闸走不归一笔宽的老协议、且字体模板的细横被归一化当版框删了（旦变日、宣变亘），见 `doc/参考/modern_print_pipeline.md` §五.4。**取样只从逻辑页 ≥21**：用户 2026-09-15 定 1–20 页为测试集、不做任何人工干预（第一轮的「揚楊」证人字位在逻辑页 13，已从 `config/confusable_human.json` 撤出）。32 例的字对里 10 对的证人码在库里 0 个样本（內/卻/呂/墙/強/戶/搖/澀/稅/衞），是「校對本录错」的硬旁证；`换/換` 两例互为对方的命中样本（同一个字形、证人给了两个码）。四档：校對本录错 / 同形异码 / 匹配错 / 拿不准。**机器 cov 不印在卡上**。收回：`Artifact action:"read"` → `.claude/skills/review-artifact/scripts/harvest_verdicts.py`；卡 id 冻在工作区 `products/bxrl/witness_align/same_mismatch_cards_r2.jsonl`。生成脚本 工作区 `scripts/build_mismatch_review_r2.py`（2026-09-15）|

- **2026-09-20 排除名单复核（bxgb，154 卡）** https://claude.ai/artifact/Ndgyiai5qfC1YtT9nidvrk — `scripts/build_exclusion_recheck_review.py`，卡 id 在 `beixing-guben-workspace/review/batches/exclusion_recheck_20260920_cards.jsonl`；问「红框里现在是不是完整的字」，ok 的撤名单（收回后写 `apply_exclusion_recheck.py`）。

## 借库诊断（overview#86，R 道 2026-09-27）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **全唐文借库对照**（全唐文 × 四庫 vol03 同字字块 / 归一 64² / 库条目并排 + 两书分数表 + 预处理与自举实验）| https://claude.ai/artifact/LDgKH9riAki9tJKPjQyjtN | `qtw_libfail/review.html`（快照已清理） | 见 `research/qtw_libfail/README.md`：`a8_review_data.py` → `build_review.py`；**重发布到同一 URL** |

## 影子放行（Step7 D 道，vol03，2026-09-29，overview#269）

| 页面 | URL | 快照/真源 | 再生 |
|---|---|---|---|
| **vol03 影子≠现字 核对**（已放行格里影子≠现字 87 格 + 待审卡里影子≥0.95 且≠整理本 10 格；卡上不标哪个是影子，左右按 id 哈希打散）| https://claude.ai/artifact/AbZcW34aYjumsvN2V2Z6oU | `vol03_shadow_review.html`（快照已清理）；卡片 id 冻结在 [vol03_shadow_review_cards.jsonl](vol03_shadow_review_cards.jsonl) | `research/shadow_admit/`：`extract_snap.py` → `vol03_eval.py` → `build_vol03_shadow_review.py`（命令见 overview#269 交单评论）；收回 `harvest_verdicts.py`。**发布覆盖同一 URL** |
