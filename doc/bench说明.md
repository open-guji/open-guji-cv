# bench 说明

后台 [open-guji.com/admin/bench](https://open-guji.com/admin/bench) 每个 bench 名旁的「?」点「详细文档」就跳到这里对应的一节（标题＝bench id）。
每个 bench 的登记信息（命令、金标分片、覆盖的书、基线报告）以 [bench登记表.md](bench登记表.md) 为准；验收口径见 [验收标准.md](验收标准.md)。
新 bench 上线：这里加一节，并在 open-guji-site `src/app/admin/bench/benchInfo.ts` 加一行简短说明。

读数小提示：格子显示的是**基线**（`guji bench … --publish --baseline` 标的那次），没有基线时显示最新一次 ok／regressed。绿＝ok，红＝regressed（护栏变坏或比基线差），灰＝skipped／no_gold 等。

# 1 版面

步骤文档：[doc/1-版面/](1-版面/README.md)；基线：[1-版面/基线报告.md](1-版面/基线报告.md)

## bottom-border

**登记名**：1b 下版框位置（单侧口径，宁下勿上）

- **量什么**：1b 下版框：版框下边线找得准不准。只有殿本有金标（187 页，11-29 已配准到现行页表图）。
- **主指标**：oneside_ok_rate＝下框线单侧误差在容差内的页占比。（越高越好）
- **护栏**（变坏就判 regressed）：`above_pages`、`flip_worse`
- **涉及的 Step**：`border_detect`
- **负责**：CV1；**耗时档**：light
- **怎么跑**：`guji bench run bottom-border --book <书id>`（加 `--publish` 写中心库；`guji bench show bottom-border --book <书id> --history` 看历次）

## layout

**登记名**：1b 版框界行（界行偏差、框、列数、页型）

- **量什么**：1b 版框与界行：找版框四边和每条竖界行的位置；金标 79 页（殿本、总目、脈經、全唐文、史記），史記另在补 50 页。页型、列数、框型另报分项，不进主指标。
- **主指标**：line_ok_rate＝界行偏差在容差内（≤5px）的比例。（越高越好）
- **护栏**（变坏就判 regressed）：`wrong_skip`、`flip_worse`
- **涉及的 Step**：`border_detect`、`border_detect_gate`
- **负责**：CV1；**耗时档**：light
- **怎么跑**：`guji bench run layout --book <书id>`（加 `--publish` 写中心库；`guji bench show layout --book <书id> --history` 看历次）

## page-geometry

**登记名**：1b 版面几何（界行不进列带）

- **量什么**：1b 版面几何：界行有没有误进列带、列宽是否整齐。只有殿本有金标（39 页，11-29 已配准到现行图）。
- **主指标**：clean_rate＝几何上完全干净的页占比。（越高越好）
- **涉及的 Step**：`border_detect`、`column_warp`
- **负责**：CV1；**耗时档**：light
- **怎么跑**：`guji bench run page-geometry --book <书id>`（加 `--publish` 写中心库；`guji bench show page-geometry --book <书id> --history` 看历次）

## page-survey

**登记名**：1a 页面预检（尺寸异常页）

- **量什么**：1a 页面预检：按尺寸找出异常页（拉页、残页等；反色页暂无金标，不在这条里量）。金标是算法快照、待人核，各书一份样本尺寸表。
- **主指标**：agree＝判定与金标一致的页占比。（越高越好）
- **护栏**（变坏就判 regressed）：`false_alarm`、`flip_worse`
- **涉及的 Step**：`page_survey`
- **负责**：CV1；**耗时档**：light
- **怎么跑**：`guji bench run page-survey --book <书id>`（加 `--publish` 写中心库；`guji bench show page-survey --book <书id> --history` 看历次）

## page-type

**登记名**：1a 页型闸门（该切却跳过必须 0）

- **量什么**：1a 页型闸：每页判正文、目录、空白、插图等，决定后面切不切。只有殿本有金标（435 页，页号按格级对照表换到现行页表）。
- **主指标**：policy_accuracy＝页型处理方式判对的比例；护栏：该切的正文页被跳过（lost_pages）必须为 0。（越高越好）
- **护栏**（变坏就判 regressed）：`lost_pages`、`flip_worse`
- **涉及的 Step**：`page_survey`
- **负责**：CV1；**耗时档**：light
- **怎么跑**：`guji bench run page-type --book <书id>`（加 `--publish` 写中心库；`guji bench show page-type --book <书id> --history` 看历次）

## seal-box

**登记名**：1c 印章定位（框 IoU）

- **量什么**：1c 印章定位：印章框找得全不全、准不准。
- **主指标**：recall@iou0.5＝金标印章被框中（IoU≥0.5）的比例。（越高越好）
- **护栏**（变坏就判 regressed）：`missed_seals`、`flip_worse`
- **涉及的 Step**：`seal_detect`
- **负责**：CV1；**耗时档**：light
- **怎么跑**：`guji bench run seal-box --book <书id>`（加 `--publish` 写中心库；`guji bench show seal-box --book <书id> --history` 看历次）

## table-grid

**登记名**：1b 表格页横竖线与单元格

- **量什么**：表格页的横线竖线找得全不全、有没有多，单元格的框和行列号对不对。金标是史記 08 冊 109–112 頁，看图录的，没有逐字校对。
- 金标页当作已点名的表格页跑，不看册配置里 `table_grid` 开没开。半文半表页只比表框以内。
- `img_mismatch` 不为 0，说明用的页图不是金标那张。
- **主指标**：lines_ok_rate＝横竖线不漏不多的页占比，偏差 12 px 以内算对。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`border_detect_gate`
- **负责**：CV1、CV2（12-27 起草，待认领）；**耗时档**：light
- **怎么跑**：`guji bench run table-grid --book 988g3f0wsu`（加 `--publish` 写中心库；`guji bench show table-grid --book 988g3f0wsu --history` 看历次）

## unsupported-layout

**登记名**：1a/2 版式未支持闸（正文误判必须 0）

- **量什么**：1a/2 版式未支持闸：认不了的版式（表格页、插图页）交人，不硬切。
- **主指标**：body_misfire＝正常正文页被误判成「不支持」的页数，必须为 0。（越低越好）
- **护栏**（变坏就判 regressed）：`body_misfire`、`flip_worse`
- **涉及的 Step**：`row_segment_gate`
- **负责**：CV1；**耗时档**：light
- **怎么跑**：`guji bench run unsupported-layout --book <书id>`（加 `--publish` 写中心库；`guji bench show unsupported-layout --book <书id> --history` 看历次）

# 2 切字

步骤文档：[doc/2-切字/](2-切字/README.md)；基线：[2-切字/基线-2026-11-28.md](2-切字/基线-2026-11-28.md)

## cut-2b-band

**登记名**：2b 字带左右边：列中干净字的字身墨有没有被抹（金标 v0.1）

- **量什么**：2b 字带左右边：列的左右边会不会抹掉字身的墨。
- **主指标**：erase＝字身墨被抹掉的格数，应为 0。（越低越好）
- **护栏**（变坏就判 regressed）：`erase`、`flip_worse`
- **涉及的 Step**：`column_band`
- **负责**：CV2；**耗时档**：light
- **怎么跑**：`guji bench run cut-2b-band --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-2b-band --book <书id> --history` 看历次）

## cut-2d

**登记名**：第二步切字整步（列全对〔只比 y，小注粗档〕、字数全对、格 F1）

- **量什么**：2 切字整步：一列切成多少格、格线在哪。
- **主指标**：col_exact＝整列每一格都切对的列占比。（越高越好）
- **口径 v2**（CV0 2026-11-29 定，结果 `metrics.scoring`）：格「切对」只比 y——左右重叠过半、同为整格或同为雙行小注半格的才配对，上下 IoU ≥0.75 算对；
  雙行小注半宽格（jiazhu_a／b）上下沿都离金标 ≤0.25×本列中位字高也算对。左右偏差单报 `x_iou_mean`（配上的格左右 IoU 均值），不进主指标与护栏。
  旧口径（整框 IoU ≥0.75）留作 `col_exact_strict`；v1 基线已作废，新旧两个数都报。`cut-gate` 的真值仍按旧严口径。
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`column_warp`、`column_band`、`column_end`、`row_segment`、`cell_shrink`
- **负责**：CV2；**耗时档**：light
- **怎么跑**：`guji bench run cut-2d --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-2d --book <书id> --history` 看历次）

## cut-2e-frame

**登记名**：2e 字框压缩·列首列尾紧框（不带框线、不切笔；2c 的结果）

- **量什么**：2c/2e 列首列尾紧框：首末格不带框线、不切笔画。
- **主指标**：iou90＝与金标框 IoU≥0.9 的格占比。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`column_end`、`cell_shrink`
- **负责**：CV2；**耗时档**：light
- **怎么跑**：`guji bench run cut-2e-frame --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-2e-frame --book <书id> --history` 看历次）

## cut-2e-ink

**登记名**：2e 字框压缩·列中干净字紧框（切笔／带渣，金标 v0.1 由人核格界＋连通域推出）

- **量什么**：2e 列中字框压缩：字框贴着字身，不切笔、不带渣。
- **主指标**：iou90＝与金标框 IoU≥0.9 的格占比。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`cell_shrink`
- **负责**：CV2；**耗时档**：light
- **怎么跑**：`guji bench run cut-2e-ink --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-2e-ink --book <书id> --history` 看历次）

## cut-gate

**登记名**：2 切字出口闸 cut_gate：坏列检出率、好列误报率（真值＝2d 列全对）

- **量什么**：2 切字出口闸：切坏的列能不能被拦下或打旗交人。
- **主指标**：any_recall＝真坏列被拦或被旗的比例（越高越能兜住错）。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`cut_gate`
- **负责**：CV2；**耗时档**：light
- **怎么跑**：`guji bench run cut-gate --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-gate --book <书id> --history` 看历次）

## cut-lattice

**登记名**：2d 字间逐线：cut-lattice 金标切线对上几条（错列修回／好列保住；--arg split=tune|blind|all）

- **量什么**：2d 字间逐线：写本难列的备选切线对不对。
- **主指标**：lines_ok＝金标切线对上的比例。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`row_segment`
- **负责**：CV2；**耗时档**：light
- **怎么跑**：`guji bench run cut-lattice --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-lattice --book <书id> --history` 看历次）

## cut-rulers

**登记名**：切字体检四把尺子 R1–R4（R2 格线穿字、R3 首格上残墨、R4 紧框切字；无金标）

- **量什么**：2 切字体检四把尺子（无金标）：格线穿字、首格残墨、紧框切字等。
- **主指标**：R2＝格线穿过字身的平均程度，越小越好。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`column_warp`、`column_band`、`column_end`、`row_segment`、`cell_shrink`
- **负责**：CV2；**耗时档**：light
- **怎么跑**：`guji bench run cut-rulers --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-rulers --book <书id> --history` 看历次）

## cut-vol

**登记名**：切字整册体检（无金标）：闸放行率、旗率、与产物包现役一致率、R1–R4；要 --vol

- **量什么**：2 切字整册体检（无金标）：整册的闸放行率、旗率、和现役产物的一致率。
- **主指标**：clean＝整列干净（没被闸拦、没打旗）的列占比。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`column_warp`、`column_band`、`column_end`、`row_segment`、`cell_shrink`、`cut_gate`
- **负责**：CV2；**耗时档**：heavy
- **怎么跑**：`guji bench run cut-vol --book <书id>`（加 `--publish` 写中心库；`guji bench show cut-vol --book <书id> --history` 看历次）

## table-cut

**登记名**：2d 表格单元格内切字（短行、空行、字框）

- **量什么**：一个单元格里切成几条短行、每行几个字、字框准不准。格内空行也算一行（`blank_recall`、`blank_extra`）；`kind_ok` 是正文、注按字判对的比例。
- 跑两遍：喂标准格框（主指标，只量切字）；喂实际线检的格框（指标名带 `e2e_`，两步连着量）。
- `cell_boxes_ok`：一格的字框一个不多、一个不少、都对得上；`cell_read_ok`：再加上读序也对。横写一行 n 个字当作 n 条各一字的短行。
- 金标里没核上的格（`skip`）不计分。计分页分调参（tune）、验收（test）两组，另报 `test_` 前缀；`--arg split=test` 只跑验收页，`--arg judge=` 换判官模型、写空走旧切法。
- `cell_lines_ok_noblank` 不计空行，`empty_dirty` 是空格里切出了字的格数。
- **主指标**：cell_lines_ok＝各短行字数从右到左全对的格占比，只数有字的格。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`table_chars`
- **负责**：CV1、CV2（12-27 起草，待认领）；**耗时档**：light
- **怎么跑**：`guji bench run table-cut --book 988g3f0wsu`（加 `--publish` 写中心库；`guji bench show table-cut --book 988g3f0wsu --history` 看历次）

# 3 识字

步骤文档：[doc/3-识字/](3-识字/README.md)；基线：[3-识字/README.md](3-识字/README.md)

## near-form-admit

**登记名**：N01 形近字放行规则基准（放行格数、放错数、错率、0 错 95% 上界）

- **量什么**：形近字放行规则：形近字自动放行时放错了多少。
- **主指标**：wrong_admit＝放错的格数，必须为 0。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`near_form_guard`
- **负责**：CV3/GM3；**耗时档**：light
- **怎么跑**：`guji bench run near-form-admit --book <书id>`（加 `--publish` 写中心库；`guji bench show near-form-admit --book <书id> --history` 看历次）

## read-3a-advset

**登记名**：3a 库外拒识（库里没有的字被判 same，形近层题数）

- **量什么**：3a 库外拒识：库里没有的字会不会被错判成同字。
- **主指标**：形近误认＝被误判同字的题数。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3a-advset --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3a-advset --book <书id> --history` 看历次）

## read-3a-damaged

**登记名**：3a 真实残损格（误放、首位、放行，分残笔／细笔／对照）

- **量什么**：3a 残损格：残笔、细笔的格误放了多少。
- **主指标**：误放＝错放行的格数。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3a-damaged --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3a-damaged --book <书id> --history` 看历次）

## read-3a-e2e

**登记名**：3a 端到端比对（三书人裁冻结分片×本书册钉字形库，留一；answerable／novel 分报，另加受控扰动）

- **量什么**：3a 字形库匹配端到端：拿人裁过的格去库里比，判「同字」准不准。
- **主指标**：same 精度＝判「同字」的格里真同字的比例。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3a-e2e --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3a-e2e --book <书id> --history` 看历次）

## read-3a-openset

**登记名**：3a 库外模拟（三书人裁冻结分片；把金标字整个字头从库里摘掉后重查库重判，判 same 即库外误认）

- **量什么**：3a 库外字拒识：假如库里没有这个字，这一格会不会被别的字认走。自然的库外格每书只有几十到几百格，这里把每个有同字刻例的格都变成一次「库外」（摘掉字头后重新查库重判），过完整匹配器与判决层（护栏、共识升档、近形升档都在）。
- **主指标**：库外误认＝摘掉字头后仍判 same 的格数，不含异体同形（异体字表里有据的同形异码，如 刋刊、別别，相似度分不开，归库口径，单报「异体同形误认」）。（越低越好）
- **怎么读**：「长尾误认／长尾 n」是字头在库里只有 1–5 例的格，现实里真会库外的是这些字；高频字（而、之、已）被摘掉是人造情形，量的是匹配器遇到这类字时的底线。「来路」分匹配器直判与共识升档。开 `stages` 的书各小步自己查库的地方不受摘字头影响，略偏乐观。
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：殿本 light，史記、全唐文 heavy
- **怎么跑**：`guji bench run read-3a-openset --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3a-openset --book <书id> --history` 看历次）

## read-3a-nearform

**登记名**：3a 形近字组·全唐文（118 对、三轮人裁；生产嵌入对全库近邻，量首位是对家字）

- **量什么**：3a 形近字组（全唐文 118 对）：首位会不会是形近的对家字。
- **主指标**：对家误认＝首位被认成对家字的次数。（越低越好）
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3a-nearform --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3a-nearform --book <书id> --history` 看历次）

## read-3a-pairs

**登记名**：3a 匹配判据操作点（knn 对群精度／召回、P≥0.999 下最大召回；random、形近层误放）

- **量什么**：3a 匹配判据操作点：近邻判同字的精度与召回。
- **主指标**：knn 精度＝判同的对里真同字的比例。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3a-pairs --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3a-pairs --book <书id> --history` 看历次）

## read-3a-sim

**登记名**：3a 逐对相似度·全唐文（固定候选池、只换相似度函数：生产覆盖分、τ3、融合、CNN）

- **量什么**：3a 逐对相似度：只换相似度函数，看能不能分开同字与不同字。
- **主指标**：AUROC＝区分能力，1 最好。（越高越好）
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3a-sim --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3a-sim --book <书id> --history` 看历次）

## read-3b-near

**登记名**：3b 形近字组整体（组内误判、判对、弃权、覆盖、ECE、耗时）

- **量什么**：3b 形近字组判别：组内（如 己已巳、日曰）判哪个字。
- **主指标**：组内误判＝判错的格数，越少越好。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`、`缺模型`
- **涉及的 Step**：`glyph_near`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3b-near --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3b-near --book <书id> --history` 看历次）

## read-3c-cands

**登记名**：第三步 3c 按图给候选（甲层难格召回 @1/10/30/50）

- **量什么**：3c 按图给候选：难格的真字有没有进候选前 N。
- **主指标**：recall_at_10＝真字在候选前 10 的比例（%）。（越高越好）
- **护栏**（变坏就判 regressed）：`recall_at_10`、`recall_at_50`
- **涉及的 Step**：`glyph_candidate`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3c-cands --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3c-cands --book <书id> --history` 看历次）

## read-3d-traits

**登记名**：3d 其他特征 cell_traits（最小测试集：殿本列端尺子＋三书待审卡人裁非字格；原始分 ≥0.5 的检出／误报）

- **量什么**：3d 其他特征：非字格（印、残、空）检出与误报。
- **主指标**：卡·误报率＝把字误报成非字的比例。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`cell_traits`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3d-traits --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3d-traits --book <书id> --history` 看历次）

## read-3e-vis

**登记名**：3e 看图大模型 glyph_vis（缺省参数下的触发量；最小测试集 50 格的候选覆盖与答对率，答案缺省读冻结的 vis3e/answers.jsonl）

- **量什么**：3e 看图大模型：难格问大模型，候选覆盖与答对率。
- **主指标**：触发格＝送去问模型的格数（看成本）。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`glyph_vis`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-3e-vis --book <书id>`（加 `--publish` 写中心库；`guji bench show read-3e-vis --book <书id> --history` 看历次）

## read-final

**登记名**：识字收尾 glyph_analyzer 整步（未定格前 1／前 10、p 的 ECE）

- **量什么**：识字收尾：汇总 3a–3e 给每格排候选并给概率 p。
- **主指标**：未定格前10＝还没定的格里，真字在前 10 的比例（%）。（越高越好）
- **护栏**（变坏就判 regressed）：`flip_worse`
- **涉及的 Step**：`glyph_analyzer`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-final --book <书id>`（加 `--publish` 写中心库；`guji bench show read-final --book <书id> --history` 看历次）

## read-normalize

**登记名**：字块归一化（normalize_patch）golden 回归门：失败样本数、已知缺陷层有没有变

- **量什么**：字块归一化回归门：归一化改了有没有把已知样本弄坏。
- **主指标**：回归门失败＝失败样本数，应为 0。（越低越好）
- **护栏**（变坏就判 regressed）：`flip_worse`、`已知缺陷层变了`
- **涉及的 Step**：`glyph_match`
- **负责**：CV3；**耗时档**：light
- **怎么跑**：`guji bench run read-normalize --book <书id>`（加 `--publish` 写中心库；`guji bench show read-normalize --book <书id> --history` 看历次）

# 4 定字

步骤文档：[doc/4-定字/](4-定字/README.md)；基线：[4-定字/基线-2026-11-28.md](4-定字/基线-2026-11-28.md)

## confusable-lm

**登记名**：形近对消歧 n-gram 臂（真难档准确率）

- **量什么**：易混字语言模型：形近难格靠语言模型挑字的准确率。
- **主指标**：acc_hard＝难格挑对的比例。（越高越好）
- **涉及的 Step**：`context_decide`
- **负责**：CV4；**耗时档**：heavy
- **怎么跑**：`guji bench run confusable-lm --book <书id>`（加 `--publish` 写中心库；`guji bench show confusable-lm --book <书id> --history` 看历次）

## context-guard

**登记名**：context 通道护栏（基线对变体：拦对／误拦／漏拦、待审率代价；A/B 工具，无金标）

- **量什么**：4 定字 context 通道护栏：改动前后对比，上下文通道该拦的拦住没有、有没有误拦（A/B 工具，无金标）。
- **主指标**：blocked_right＝拦对的格数。（越高越好）
- **护栏**（变坏就判 regressed）：`blocked_right`
- **涉及的 Step**：`context_decide`
- **负责**：CV4；**耗时档**：light
- **怎么跑**：`guji bench run context-guard --book <书id>`（加 `--publish` 写中心库；`guji bench show context-guard --book <书id> --history` 看历次）

## context-correction

**登记名**：冻结候选上的 LM 上下文纠正（top1 增益、有害翻转率）

- **量什么**：上下文纠错：用整理本／语言模型纠正首位。
- **主指标**：top1_gain＝纠正后首位对率提升了多少。（越高越好）
- **护栏**（变坏就判 regressed）：`glyph_layer_immutable`
- **涉及的 Step**：`context_decide`
- **负责**：CV4；**耗时档**：heavy
- **怎么跑**：`guji bench run context-correction --book <书id>`（加 `--publish` 写中心库；`guji bench show context-correction --book <书id> --history` 看历次）

## decide

**登记名**：第四步定字收尾（放错字必须 0、放行率、人审首选对率）

- **量什么**：4 定字收尾：哪些格自动放行、哪些交人审。
- **主指标**：wrong_admit＝自动放行却放错的格数，必须为 0（另看放行率）。（越低越好）
- **策略引擎查准指标（`#3046` 起）**：产物含 `evidence.decision_trace` 时，`metrics` 额外输出扁平计数 `policy_traced`、`policy_agree`、`policy_1_to_0`、`policy_0_to_1`、`policy_1_to_0_reason`、`policy_0_to_1_reason`；`extra["policy_audit"]` 输出按原因 × outcome 查准矩阵（`1_to_0_by_reason_outcome`、`0_to_1_by_reason_outcome`），`score.py` 终端打印 `【策略引擎】` 汇总表。详见 [4-定字/策略引擎.md](4-定字/策略引擎.md)。
- **护栏**（变坏就判 regressed）：`wrong_admit`、`missing_rate`、`flip_worse`
- **涉及的 Step**：`align_ref`、`context_decide`、`cell_state`、`group_decision`、`char_decide`
- **负责**：CV4；**耗时档**：heavy
- **怎么跑**：`guji bench run decide --book <书id>`（加 `--publish` 写中心库；`guji bench show decide --book <书id> --history` 看历次）

## decide-4b-ctx

**登记名**：第四步 4b 按上下文重排与补字（串联首位、融合增益、伤害率）

- **量什么**：4b 按上下文重排与补字：用前后文把真字排到首位。
- **主指标**：chain_top1＝串联后首位就是真字的比例（%）。（越高越好）
- **护栏**（变坏就判 regressed）：`chain_top1`、`gain_top1`、`harm_rate`
- **涉及的 Step**：`context_rank`
- **负责**：CV4；**耗时档**：heavy
- **怎么跑**：`guji bench run decide-4b-ctx --book <书id>`（加 `--publish` 写中心库；`guji bench show decide-4b-ctx --book <书id> --history` 看历次）

## decide-gate

**登记名**：decide_gate 检测（放错字检出率、放对误报率）

- **量什么**：4 定字出口闸：放错的字能不能被检出。
- **主指标**：detect_rate＝放错字被检出的比例（金标里没放错时为空）。（越高越好）
- **护栏**（变坏就判 regressed）：`false_alarm_rate`
- **涉及的 Step**：`decide_gate`
- **负责**：CV4；**耗时档**：heavy
- **怎么跑**：`guji bench run decide-gate --book <书id>`（加 `--publish` 写中心库；`guji bench show decide-gate --book <书id> --history` 看历次）

## decide-groups

**登记名**：形近字组 benchmark（组内首选对率、弃权率、放错字必须 0；按书按组）

- **量什么**：4d 形近字组定字：按组看首选对率、弃权率。
- **主指标**：wrong_admit＝组内放错的格数，必须为 0。（越低越好）
- **护栏**（变坏就判 regressed）：`wrong_admit`、`flip_worse`
- **涉及的 Step**：`group_decision`、`char_decide`
- **负责**：CV4；**耗时档**：heavy
- **怎么跑**：`guji bench run decide-groups --book <书id>`（加 `--publish` 写中心库；`guji bench show decide-groups --book <书id> --history` 看历次）

## llm-context

**登记名**：外部大模型在 ngram 判错槽位上的救回率（缺省只读裁定缓存，不联网）

- **量什么**：外部大模型按上下文救回 ngram 判错的槽位。
- **主指标**：llm_accuracy＝大模型救对的比例。（越高越好）
- **护栏**（变坏就判 regressed）：`cache_miss_rate`
- **涉及的 Step**：`context_decide`
- **负责**：CV4；**耗时档**：light
- **怎么跑**：`guji bench run llm-context --book <书id>`（加 `--publish` 写中心库；`guji bench show llm-context --book <书id> --history` 看历次）
