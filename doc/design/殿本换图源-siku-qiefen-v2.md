# 殿本《四庫全書總目》换图源：siku-qiefen-v2（设计稿 v4，A31，2026-10-26，GUJI-748）

> **口径提示（2026-11-28）**：本文写于「待审单按 rev／批号整张出、整张换单（`republish.py`／`proof_cycle.py`／`auto_cycle.py`）」的年代，这些做法已退役。现行：待审条目无 rev／批次，每格独立，身份（书,册,u）；`guji land` 按条目对账、网站经 Worker 按章现拼出单（无整张单）；来源由 `level`／`by`／`channel` 三字段说明（裁定事件，见 [裁定事件规范](../formats/裁定事件规范.md)）；口径真源见 guji-manager `doc/数据库/待审条目与裁定事件.md`。下文涉及 rev／整张换单／换单门的段落仅作历史记录。

> 用户 10-26 定：99 册整套换成 open-guji-core/file_archive release `siku-qiefen-v2` 的图，**按新包重编页号**，每册给下游一张「旧页号→新页号」对照表。网站不做旧 `#页:列:格` 深链跳转（用户定，A41 转述）。
> 研究结论（页对应、变换精度、试跑数据）见 Claude 文档 https://claude.ai/artifact/5eEUAkUN72C7uWrMa9KZ1m ；
> 脚本、全套页对应、99 册页级对照表在 ai-team `domain/CV/图源迁移/siku-qiefen-v2/`。
> 本稿说的是**怎么切过去**。顺序见 §八。
>
> 评审吸收记录（PR #632）：
> - v2（A20）：canvas 换命名空间、册 yaml 钉页表 rev、Commons 根作废、#631 证明逐字节不变并发 PATCH、钉子账分批、迁移事件不重复进库、dataset 金标、L3 重定基线。
> - v3（A30）：无 rev 事件一律不采信、去掉 `source_epoch`；切换窗口停写＋重迁＋计数核对；新基线人裁数；新页表 staged 登记；产物包标签；推库分步、请用户确认；撤在跑 attempt。
> - v4（A24、A32、A33、A41）：**格级对照表**作为所有按格寻址数据的唯一来源；**字形库按格改键**（推翻 v2「字形库不迁」）；锚里的页表 rev 取**产物自己的来历**；直接 glob 事件的读口要收拢；迁票流程；book-text 一个 PR 换齐；网站关 Commons／IA 回退、清缓存、同时上线。

## 一、已知事实（研究阶段已核）

- 新包与旧图是同一套书影，**每页之间是一个相似变换**。
  - 缩放 0.66–0.79，中位 0.71；99% 的页旋转小于 1°。
  - 全套 16,366 个正文页都对上了。没对上 14 页，变换可疑 45 页，这些要人看。
- 新包只收正文页，没有书脊、封面、重拍页，也没有拆页。
  - 新包有、旧图没有的页共 151 张：110 张是卷末页，41 张是我们扫描时缺的（其中 vol11 13 张）。
- vol11、vol04 已用新图整册重跑过。
  - 旧格有 99–99.9% 在新图上找到同编号的格，定字 99.7% 一致。这是**结果**，不是迁移规则：迁移一律按格框 IoU 配对（§三）。
  - vol04 的 693 条人裁迁过去后，现有重绑定机制自动绑回 683 条（未绑回 10 条的清单随 vol04 试点记录给出）。
- 新图裁得紧，border_detect 越界，PR #631 修好了；已证旧图上输出逐字节不变（vol05／vol21 共 416 页）。

## 二、标识

| 标识 | 定法 |
|---|---|
| cv 册名 | 不变，仍是 `vol11`。产物包、任务库、网站后台、同步脚本都按册名走。 |
| cv 页号 | 按新包（卷，页）顺序从 1 重编（用户定）。 |
| 页序 seq | 等于新页号补零 4 位，一律纯数字，不带 a–d 后缀，即 **(b)**。网站「格位 key 的页＝cord 的 `page`＝canvas seq」的约定不用动（A41）。`SEQ_RE` 不改。 |
| canvas id 与图路径 | **新旧不同名**：新路径段定为 `qiefen2`，即 `…/iiif/<书>/canvas/<册>/qiefen2/<seq>`，COS 上的图是 `iiif/<书>/<册>/qiefen2/<seq>/full/…`。manifest 地址不变，内容换成新 canvas。旧对象先留着，迁完、核完是否删由 A20 定；删后旧链接 404，不会指到错页。切完仍按册清一次 CDN 缓存（manifest 等同路径对象）。 |
| 页表 | 同一个 `96mid1ogzk/<册>` 出新 rev，以 staged 登记（§四）。 |

旧页在新包里没有对应的，页级对照表标 `retired`（书脊、封面、空白、重拍页），不映射到相邻页；没对上的 14 页给 `null`。

## 三、格级对照表（v4 新增，所有按格寻址数据的唯一来源）

页级对照表只管页号。行、格号在新图上会有 0.1–1% 变动，凡是按 `册:页:列:格` 存的东西都要一张格级表才能机械地迁。

- **文件**：ai-team `domain/CV/图源迁移/siku-qiefen-v2/results/old_new_cells/<册>.tsv`，列为 `旧格 新格 旧字 新字 类别 IoU 说明`。
- **类别**：`同格`（编号未变）、`改号`（对上了但编号变了）、`删`（旧格在新图上没有对应）、`新增`（新格在旧图上没有，含新补页）。
- **配法**：旧格框经页变换 A 变到新图，与新格框按 IoU 一对一配对（不按同编号）。IoU 低于门槛的、落在没对上 14 页与可疑 45 页上的，一律不配，类别记 `删`、说明写原因。
- **新格从哪来**：准备阶段在实验分支上用正式 tag 跑出新切分，据此出表；正式重跑后再用新 main 包重出一遍，两版逐行比对，有差就以新 main 为准、重做下游。
- **旧格从哪来**：缺省是旧 main 包。迁票时旧格必须取**出该单那一版**的 cord／产物包（A32：册004 r3/r5 就曾因拿现行 cord 核旧票错落一格），由同一工具 `--old-cord <版本>` 另出一张。
- **同一张表供给**：迁票（A32）、标点实体重挂（A33）、字形库改键与 L2 答案表、回放集改键（A24）、dataset 金标里按格寻址的部分。两线用同一张表，才不会互相打架。

## 四、防混图：册 yaml 钉页表 rev、新页表以 staged 登记（cv 改动 1，PR #633）

- **新页表一律用 `guji source register --staged` 登记。** `read_table` 不带 rev 时跳过 staged 的 rev；某册只剩 staged 时报错，要求写 `source_rev`。新页表发出去以后，没切的殿本册做 pull 或任务库 prep，拿到的仍是旧图，不必先把 99 册 yaml 都钉一遍。新页表一直保持 staged。
- **册 yaml 加 `source_rev: <N>`。** `guji source pull` 与任务库 prep 都按它取页表。切换时由 A31 写，**切过的册必填**，没切的册不写。
- 新页表的 `raw_dir` 是 `data_full/qiefen/<册>`，不和旧图混在一个目录。

## 五、旧数据怎么处理

| 东西 | 处理 |
|---|---|
| 页表 | 出新 rev（staged），新图原样登记、不重编码（`guji source register --staged --dir --map --src-file`）。源件是每册的新包子集（这几卷的 pages／text／annotation 打一个 zip），网址指向 release 资产。 |
| 图源的根 | **殿本「Commons 为唯一的根」（10-24 定）就此作废**，新根是 file_archive release。vol03/04/07/09 那四份待传 Commons 的修正版 DjVu 不再传。`古籍图片全流程-源件页图管线与IIIF.md` §十二、§十三已加注。 |
| `books/<册>.yaml` | 改 `source_rev`、`raw_dir`；`period_prior`、`bottom_gap` 乘缩放比；去掉按旧页号写的配置（preclean、column_grid_pages、period_prior_pages、roster_pages 等）；`cv_version` 钉含 #631 的正式 tag。**A24 待推的 vol01–20 yaml（码位、params）先推**，再在其上改。 |
| 版式先验 `page_map`／`layout_slots`／`layout_overrides` | 本册各行按新页号重写；新增页按 daizhige 页号补。出新书库版本；**每批切过去的册在 `config/corpus-pack/pins/<册>.json` 记新总号，没切的册继续钉旧号。** |
| 产物包 | 新图整册从 Step1 重跑，工作量按整册从零估。新图包 `--change` 写明页表 rev 和书库号，如 `qiefen-r<N>-c<书库号>`。只有正式 tag 跑出的那一次标 main。**不再为混合版本问题在旧图上重跑**（vol04、06–20 的 0.5.12／0.5.17 混合，由换源重跑一并消掉）；在途的旧图重跑（如 vol07 纯 0.5.17）到切换点前撤掉，或明确只作旧图对照、不标 main。 |
| 产物的页表来历（v4 新增） | `guji source pull` 在 `raw_dir` 写 `_source.json`（`{book, vol, rev}`），流水线把它带进产物的 `_raw_index.json`。旧包没有这一项，即视为旧坐标系。§六 的锚 rev 从这里取。 |
| 裁定事件 | 另写一批新事件，旧事件不删。工具用 A32 的 `guji cellvotes migrate`（#636，只读，输入格级表与旧事件，可带网站票，出 `events.jsonl`、`votes.jsonl`、`id_map.tsv`、`pending.tsv`），取代试算脚本 `migrate_events2.py`（它只换页号、列格照抄，`改号` 格会落错）：<br>• `target.key` 按**格级表**改；锚框按页变换；去掉 `evidence` 指纹。<br>• 格级表里 `删` 的格：事件照迁、只带锚不带格键，靠新切分重绑定，绑不回的进待审单。<br>• 没锚的老裁决，按旧 main 的现行绑定补锚（补锚用的包要核是不是出单那一版）。<br>• 新事件 id 加 `~q`；`anchor.migrated_from` 记旧册页；`anchor.source_rev` 记新页表 rev。 |
| 待审单的票（vol04–10） | 见 §七。 |
| 裁决表 `feedback/verdicts`、`crop_exclusions` | 裁决表由新事件经路由重新生成；`crop_exclusions` 的本册行按格级表改键（对不上的按页变换框）。 |
| 字形库（v4 改：要迁） | 实例 id 是 `v2:` 加格键，`seed_admit._human_shapes` 按它当「这一格的人裁字形」一票定案。页号重编后旧 id 会和新页同号的另一格撞上（A24 评审第 1 条，已核 `feedback/consumers.py`）。所以：<br>• 按格级表改键：对上的改成新格键，`instances`、`exemplars`、`pairs`、`admissions`、`approx_labels` 一并改，并写 `evictions`，让 `glyph_store_sync` 的删除护栏放行。<br>• 对不上的移到不按格寻址的命名空间，**全用 `~` 不用冒号**：`v2~r<旧页表rev>~vol04~3~6~10`（带冒号的尾巴会被 `freq._cell_key`、`glyphlib.cell_key` 读回格键）。本册 v1 刻例对不上格级表，也停放成 `v1~r<旧rev>~…`。<br>• 改键在推迁移事件**之前**，出新字形库版本，切过的批次改 `glyph_pin`。<br>• 迁移事件仍**跳过 glyph 进库**（PR #633），因为改键后的实例就是它们的进库结果，再进一次就重了。<br>• 验收：本册 `_human_shapes` 的键全部落在新包格集合里，且和迁移事件的定字逐格一致。<br>• 执行：A24（工具与改键），A31 给格级表。 |
| 字组数据（A24） | L2 文意答案表（dataset `variant/*/l2`）、回放集（dataset `*/labels.jsonl`、A24 回放 tsv）按格级表改键，`ctx_key` 护栏会自动验一遍。IDS 模板库不受影响。不改的话 L2 会全部弃权，送审量弹回去。 |
| 字组门槛 | 各组门槛在旧图上定。试点 vol11、vol04 时 A24 拿迁移后的人裁格逐组回放，哪组在新图上出现留出错放，那组在批量切换前先弃权。 |
| open-guji-dataset 金标（页型、切线、列端、cases 等） | 按页级表和 A 改页号与坐标（变换前后各换一次右上原点），按格寻址的部分按格级表改键，提 PR。迁完用 `gold/drift.py` 的图像指纹核对。退役页的金标标退役，不映射。**这一步不做的话，下次 `guji gold export` 会按旧页号把旧金标写回裁决表。** |
| 评测基线 | 换源前后不能直接比。AB 记录标出换源时点；跨这个时点的对比，两边都要在新图上重跑。 |
| 任务库 | 切换前用 `guji_jobs ls` 查该册：排队中的撤掉；在跑的 attempt 用 `guji_jobs cancel` 撤，并核对有没有已写进产物包（有就记下包名，不让它当铺底包）。 |
| 基线人裁数 | 新图首跑没有铺底包，单上不写 `human_chars` 自检。首跑标 main 后在新 main 包上算新基线，写进该册以后的需求单和册 yaml 说明。 |
| book-text | 见 §九。 |
| 网站 | 见 §十。 |

## 六、旧事件失效（cv 改动 2）

只对 yaml 写了 `source_rev` 的册（切过的册）生效，没切的册行为不变。

- **判据**：事件锚里的 `anchor.source_rev` 等于本册 yaml 的 `source_rev` 才采信；没有这个字段的一律不采信，不看 ts。迁移事件锚里写了新 rev，照常采信。
- **兼容 rev**（2026-12-02 CV0 定）：册 yaml 可选 `source_rev_compat: [3, 4]`，锚里 rev 落在 `{source_rev} ∪ source_rev_compat` 的都采信；只给换 rev 而页号、列、格恒等的册（殿本 rev3→4→5）用。缺省没有该字段＝判据不变；锚里没有 rev 的照旧不采信。`source_rev_compat_exclude_pages: ["87-129"]` 列出的页只认 `source_rev` 本身（殿本 01 册 87–129 页旧人裁曾错位改号）。
- **锚 rev 取产物自己的来历，不取册 yaml**（A32）：`cell_anchor`／`_product_anchor` 按算锚时读的那份产物的 `_raw_index.json` 里的 `source_rev` 写（§五）。否则用 `--pack` 取旧图包落旧票时，旧坐标会被盖上新 rev 的章，读口放行，静默钉错格。
- **写事件的入口加护栏**：`guji cellvotes write` 与控制台写事件时，切过的册若所依产物的 `source_rev` ≠ 册 yaml 的，**拒写并提示**先走迁移工具；`cellvotes draft` 的 meta 记 `source_rev`。网站不写事件，不用改锚；待审单 `pending.json` 顶层加 `source_rev` 只作标注。
- **`guji db push` 对切过的册拒收无 rev 或旧 rev 的事件**，提示先迁移；`guji db status`／落票命令打印「N 条因页表 rev 不符不采信」，不静默丢。
- **读口收拢**（A24）：现有不少地方直接 glob `feedback/events/*.jsonl`、不经 `EventLog`（含 `groups/freq.py`、`clustering/glyph_ledger.py`、`ops/glyphlib.py`、`eval/round_check.py`、`scripts/zhengli/pending_route.py` 等）。开关打开前，涉及人裁读取的全部改走一个读口，并在 `feedback/lint` 加一条禁止直接 glob。
- **开关次序**：先落票、先推各方待推的事件包 → 再迁移 → 再打开读口判据。开关一开，旧事件（含刚落的）全部失效，只有迁移批次存活。上线前先在 vol04 干跑（只读，对比有效事件数）。
- 实现方：A30、A24。
- **换源后仍按旧格号存着的三类数据（v0.5.29 补，A31 10-27）**：
  - 换单门（`republish.votes_gate`）：线上旧单出在换源前（单子 `source_rev` ≠ 册 yaml，或没记 rev 且 `routed_as_of` 早于 2026-10-26；`--old-source-rev` 可指明）时，旧格号的票先经采信事件锚里的 `migrated_from` 对（换源前已落、迁成 ~q 的），再按 `--cells` 格级对照表对到新格看新格有没有人裁；对得上新格却没人裁的照旧拦并报「旧格→新格」，表里没有／删／IoU 低的记「无法对位」、写 `旧单票无法对位.tsv`、不拦。没给对照表时除 ~q 对上的外一律算未落。`pending_list.py` 起在单子顶层记 `source_rev`（产物 `_source.json`）。
  - 看图结论 `feedback/vision/`：`VisionLog` 走同一判据，换源前的（锚无 rev）不进请审单、不让导出标 `review: pending`；`import-vision` 要 `--source-rev`，不自动按产物盖 rev（老文件重导会把旧格号当新图结论）。
  - `guji gold rebuild`：重放只读采信事件，旧裁决不复活；新页表事件落到与 stale 旧条目同号的格时另立（`consumers.superseded_by_source`），不拿旧条目打底；金标锚记 `source_rev`。

## 七、迁票（vol04–10，A32 定流程）

1. **盘点**（只读）：线上待审单 rev 与格数、该 rev 的票数、已有裁定事件数、冻结状态；**每张在途单的出单版旧格表（`--old-cord`）在这一步就出好**，免得窗口里才发现对不上。盘点表贴 GUJI-748，作计数核对的左端。
2. **停写→落票**：旧单只读（`/api/cellreview` 对旧 rev 返回只读）。每张在途单按**出单那一版**的 cord 或产物包跑 `cellvotes draft`；ready 的落成人裁，held 的（无字、分歧、推翻、格位对不上）单独存清单。
3. **迁**：用该单出单版的格级表（§三 `--old-cord`）迁。IoU 低或落在没对上／可疑页上的票，和 held 清单一起进新待审单（带旧新格截图），不丢、不自动裁。
4. **核对**：人裁数＝迁入＋退役页＋补不出锚，差额逐条列。新图重跑后变了的字一律进待审，人裁优先，不写回文本。
5. **发新单**：从新 main 包出新 rev（延续编号，如 `004-r8`），旧单作废。新单上复审格的 `prior.id` 按 `id_map.tsv` 改成迁移后的事件 id，否则 `web_votes.triage` 会把迁过去的复审格一律挂起。不在新旧两套图上各出一轮单。

## 八、顺序与单册步骤

**册序**：vol11（无票，试流程）→ vol04（有票，验迁票与重挂）→ vol06、vol07 → vol05（视冻结状态）→ 其余。vol06 用户 10-26 定跟其他册一起换，放弃 0.5.7 对照基线（推翻 10-25「留在 0.5.7」）。vol08–10 未定接手方前不动票。

每册步骤（每步的输入与验收）：

1. **准备（本机与实验分支，可撤）**
   - 产出：新页集、`map.json`、页级表、实验分支上正式 tag 跑出的新切分、格级表、新册 yaml、新版式先验行、迁移脚本试跑的事件 jsonl。
   - 验收：页级表覆盖全部旧页；格级表 `删` 类占比 ≤ 1%（超了逐页看）。
2. **发页表与书库号（不影响在跑的册）**
   - 新页表 staged 登记；版式先验、字形库各出新版本号，钉子账只改要切的册。
   - 验收：`guji source show --rev N` 是新图；不带 rev 的 `guji source pull` 仍取旧图。
3. **切换前清场**
   - A24、A32、A33 各自待推的事件包推掉（推前请用户亲口说「推」），使其进迁移批次。
   - book-text：该册 dev 上的改动经每日合并进 main，改字清单 sync 清空；之后该册 dev 冻结，A32、A33 都不推。
   - 任务库撤单（§五）。
4. **切换窗口**
   - 旧单只读、落票（§七 第 2 步）。
   - 严格按这个先后（A24）：① 各方待推包（含 `glyph_audit`）推完，glyph 消费者跑完；② 按格级表改字形库键，出新版本；③ 从中心库最新事件**重跑迁移**，推迁移事件（跳过进库）；④ 打开 §六 读口判据。② 必须在 ③ 之前，否则迁移事件的 key 会先撞上旧实例。
   - 计数核对，对不上不切。
   - 推库直接做（用户 10-26 在决策卡上定：「直接推，出严重问题再问」），遇到程序级严重问题或系统权限拦截才停下问用户。册 yaml 的 `source_rev`、`raw_dir`、`cv_version`、像素参数，钉子账的新书库号与 `glyph_pin`，改键后的字形库，迁移事件，同一次推送生效（否则 corpus verify 报 StaleBase）。
   - 验收：`guji db status` 无残留改动；计数核对表贴 GUJI-748。
5. **重跑、标 main**
   - 用正式 tag 在任务库重跑：不铺底包、单上不写 `human_chars` 自检。
   - 验收：整册失败 0 页；重绑定 valid＋rebound ≥ 97%，其余进待审单；新 main 的切分与格级表一致。
   - 标 main 后算新基线人裁数，写进册 yaml 说明。
6. **重定基线（L3）**：已冻结、已发 book-text 的册违反「放行格只增不改」，按用户 10-26 的决定直接做：登记新冻结基线，对旧放行格出差异单，变了的走文本修订流程，升 minor 后重新冻结；出严重问题再问用户。
7. **下游**：book-text 一个 PR（§九）、网站同时上线（§十）、dataset 金标 PR、新待审单。验收：网站该册翻页、点字定位正确（抽 5 页人看）；A32 抽样有票格与低置信格（少于 200 格）看新旧框是否落在同一字上；drift 核对通过。

## 九、book-text（A33、A32）

- 换源属全册结构变动，**单独开 PR 投 main，不走 dev**；文本、cord、标点、实体放在同一个 PR，main 上不出现锚点与文本对不上的中间态。
- cord 换成新 main 包出的新 cord（新 canvas）；新补页的字补进文本。
- 文本变动与格变动分开报：单格替换走改字清单；增删字、新补页单列，由 A33 重标。
- **正式重挂在新 main 包把迁移人裁绑回之后跑**（§八 第 5 步验收过再通知 A33）。vol04 试算用的是没合人裁的沙箱 char，标点留 42、实体留 28，主要是精校字被机器字盖掉；人裁绑回后这类应基本消失。
- 标点、实体按格级表机械重挂：A33 写重挂工具（book-text `scripts/book-text/`，分支 `a33-remap-anchors`），按新 char 重算 `char_offset`／`span`、核对校验字，对不上的单列交人。验收：F-OV-02 硬错为零，专名文字与新文本逐条一致。重挂工具在 vol04 试点。
- **vol11 不重挂**：标点、专名还没入库，A33 直接在新 char 上重新生成（顺带补上 11 处缺页接缝），和 vol11 的换源合成一步。
- 版本号：标点、实体两线升 minor；文本线按版本号文档定。CHANGES 写「换图源重编页号（GUJI-748），按对照表重挂」。

## 十、网站（A41）

- 书影用 `--source pages`（按册 yaml 钉的 rev 取页表），新路径段 `qiefen2`（§二）。
- 换源册**不挂 Commons／IA 回退图**（`--no-commons`，pages 模式去掉 IA 那一项）：seq 不再等于 IA 叶号，回退图会错页。
- 书影（manifest＋图）、cord、char.json、待审单**同时上线**；web 仓的改动不早于数据包。切完按册清 CDN 缓存。
- 换源册移出 `check_cord_vs_splits.py` 与 `siku-zongmu-splits.json`（新包无拆页）。
- facsimile.ts「第 1 叶是书脊签」等注释由 A41 改。来源一句话：「書影：open-guji-core/file_archive siku-qiefen-v2（切分整理版），2026-10 起替換原掃描」。
- 不做旧深链跳转（用户定）。

## 十一、#631 与 cv 版本

- #631 改了 `border_geometry`，所有书的 `border_detect` code_hash 都会变；已证旧图输出逐字节不变（见 #631），其它书只会多跑一遍 border_detect，按 L0 处理。
- 只有正式版 cv 跑出的包能标 main。#631、#633、§六 的读口与锚 rev 改动一起发一个 PATCH，再在这个 tag 上重跑。试点先用分支在实验分支上跑。

## 十二、分工

| 事 | 谁 |
|---|---|
| 页级／格级对照表、迁移事件、册 yaml、版式先验、`_source.json` 来历、页表登记 | A31 |
| 读口判据、锚 rev、写入护栏、读口收拢、db push 拒收（§六） | A30、A24 |
| 字形库改键、L2 与回放集改键、字组门槛复核 | A24 |
| 迁票、盘点、抽样核框 | A32 |
| 标点实体重挂工具、vol11 重新生成 | A33 |
| 网站书影、回退图、缓存、上线顺序 | A41 |
| 旧 COS 对象删不删 | A20 |
| 切换前经协调者通知 A21–A23（架构和存储位置变了） | A31 |
